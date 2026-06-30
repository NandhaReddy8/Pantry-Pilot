from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.models import PantryItem, PurchaseHistory, ReplenishmentSchedule

router = APIRouter()

@router.get("/pantry")
def get_pantry_items(db: Session = Depends(get_db)):
    try:
        items = db.query(PantryItem).all()
        return {"success": True, "items": [
            {
                "id": item.id,
                "name": item.name,
                "category": item.category,
                "estimated_consumption_cycle_days": item.estimated_consumption_cycle_days,
                "last_purchased_at": item.last_purchased_at.isoformat() if item.last_purchased_at else None,
                "next_replenishment_due": item.next_replenishment_due.isoformat() if item.next_replenishment_due else None,
                "preferred_quantity": item.preferred_quantity,
                "preferred_unit": item.preferred_unit,
                "confidence_score": item.confidence_score,
                "created_at": item.created_at.isoformat() if item.created_at else None
            }
            for item in items
        ]}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.get("/purchases")
def get_purchase_history(db: Session = Depends(get_db)):
    try:
        purchases = db.query(PurchaseHistory).order_by(PurchaseHistory.purchased_at.desc()).all()
        return {"success": True, "purchases": [
            {
                "id": p.id,
                "item_name": p.item_name,
                "quantity": p.quantity,
                "unit": p.unit,
                "price": p.price,
                "source": p.source,
                "purchased_at": p.purchased_at.isoformat() if p.purchased_at else None,
                "metadata_info": p.metadata_info
            }
            for p in purchases
        ]}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.get("/pantry/replenishment")
def get_replenishment_predictions(
    days_ahead: int = Query(default=0, description="Show items due within this many days. 0 = show all items with predictions."),
    db: Session = Depends(get_db)
):
    """
    Returns pantry items with replenishment predictions.
    days_ahead=0 returns ALL items sorted by due date.
    days_ahead>0 filters to only items due within that window.
    """
    try:
        now = datetime.utcnow()

        if days_ahead > 0:
            cutoff = now + timedelta(days=days_ahead)
            items = db.query(PantryItem).filter(
                PantryItem.next_replenishment_due <= cutoff
            ).order_by(PantryItem.next_replenishment_due.asc()).all()
        else:
            items = db.query(PantryItem).filter(
                PantryItem.next_replenishment_due.isnot(None)
            ).order_by(PantryItem.next_replenishment_due.asc()).all()

        results = []
        for item in items:
            days_until_due = (item.next_replenishment_due - now).days if item.next_replenishment_due else 0
            if days_until_due < 0:
                urgency = "overdue"
            elif days_until_due <= 2:
                urgency = "urgent"
            elif days_until_due <= 7:
                urgency = "upcoming"
            else:
                urgency = "good"

            results.append({
                "id": item.id,
                "name": item.name,
                "category": item.category,
                "preferred_quantity": item.preferred_quantity,
                "preferred_unit": item.preferred_unit,
                "estimated_cycle_days": item.estimated_consumption_cycle_days,
                "last_purchased_at": item.last_purchased_at.isoformat() if item.last_purchased_at else None,
                "next_replenishment_due": item.next_replenishment_due.isoformat() if item.next_replenishment_due else None,
                "days_until_due": days_until_due,
                "urgency": urgency
            })

        return {"success": True, "items": results, "days_ahead": days_ahead}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.post("/pantry/sync-orders")
async def sync_from_swiggy_orders(db: Session = Depends(get_db)):
    """
    Imports items from Swiggy past orders into the pantry.
    Calculates replenishment predictions based on order history.
    """
    from app.services.order_service import order_service
    from app.services.prediction_service import prediction_service

    now = datetime.utcnow()
    items_added = 0
    items_updated = 0

    try:
        orders_res = await order_service.get_orders(limit=20)
        if orders_res.get("is_error"):
            return {"success": False, "error": "Failed to fetch Swiggy orders."}

        orders = orders_res.get("raw_result", {}).get("structuredContent", {}).get("orders", [])
        if not orders:
            return {"success": True, "message": "No past orders found on Swiggy.", "items_added": 0}

        for order in orders:
            order_time_str = order.get("orderTime") or order.get("createdAt")
            try:
                order_time = datetime.fromisoformat(order_time_str.replace("Z", "+00:00")).replace(tzinfo=None)
            except Exception:
                order_time = now

            for item in order.get("items", []):
                name = item.get("displayName") or item.get("name")
                if not name:
                    continue
                qty = float(item.get("quantity") or 1.0)
                price = float(item.get("price") or 0.0)

                existing_purchase = db.query(PurchaseHistory).filter(
                    PurchaseHistory.item_name == name,
                    PurchaseHistory.purchased_at == order_time
                ).first()
                if not existing_purchase:
                    db.add(PurchaseHistory(
                        item_name=name,
                        quantity=qty,
                        price=price,
                        source="instamart_order",
                        purchased_at=order_time
                    ))

                category = prediction_service.classify_item(name)
                cycle = prediction_service.get_default_cycle_days(category)

                past_purchases = db.query(PurchaseHistory).filter(
                    PurchaseHistory.item_name == name
                ).order_by(PurchaseHistory.purchased_at.desc()).limit(5).all()

                if len(past_purchases) > 1:
                    intervals = []
                    for i in range(len(past_purchases) - 1):
                        diff = (past_purchases[i].purchased_at - past_purchases[i + 1].purchased_at).days
                        if diff > 0:
                            intervals.append(diff)
                    if intervals:
                        cycle = max(1, min(int(sum(intervals) / len(intervals)), 60))

                last_purchase = order_time
                next_due = last_purchase + timedelta(days=cycle)

                pantry_item = db.query(PantryItem).filter(PantryItem.name == name).first()
                if not pantry_item:
                    pantry_item = PantryItem(
                        name=name,
                        category=category,
                        estimated_consumption_cycle_days=cycle,
                        last_purchased_at=last_purchase,
                        next_replenishment_due=next_due,
                        preferred_quantity=qty,
                        confidence_score=0.8
                    )
                    db.add(pantry_item)
                    items_added += 1
                else:
                    if not pantry_item.last_purchased_at or order_time > pantry_item.last_purchased_at:
                        pantry_item.last_purchased_at = order_time
                        pantry_item.next_replenishment_due = order_time + timedelta(days=cycle)
                        pantry_item.estimated_consumption_cycle_days = cycle
                    items_updated += 1

        db.commit()
        return {
            "success": True,
            "message": f"Synced {len(orders)} orders. Added {items_added} new items, updated {items_updated} existing.",
            "items_added": items_added,
            "items_updated": items_updated,
            "orders_processed": len(orders)
        }
    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}

@router.delete("/pantry/reset")
def reset_pantry_data(db: Session = Depends(get_db)):
    """
    Clears all pantry items, purchase history, and replenishment schedules.
    Gives a fresh start for new data.
    """
    try:
        schedules_deleted = db.query(ReplenishmentSchedule).delete()
        pantry_deleted = db.query(PantryItem).delete()
        purchases_deleted = db.query(PurchaseHistory).delete()
        db.commit()
        return {
            "success": True,
            "deleted": {
                "pantry_items": pantry_deleted,
                "purchase_history": purchases_deleted,
                "replenishment_schedules": schedules_deleted
            }
        }
    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}
