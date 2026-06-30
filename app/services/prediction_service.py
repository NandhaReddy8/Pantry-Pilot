import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from app.models.models import PantryItem, PurchaseHistory, ReplenishmentSchedule
from app.services.sku_matching_service import sku_matching_service

logger = logging.getLogger("pantry_pilot.prediction_service")

# Common categories matching the user idea document
PERISHABLES = ["milk", "egg", "bread", "fruit", "vegetable", "curd", "paneer", "butter", "coriander", "tomato", "onion", "coke", "beverage", "juice"]
NON_PERISHABLES = ["rice", "atta", "flour", "oil", "sugar", "salt", "dal", "lentils", "spices", "masala", "biscuit", "oreo"]
HOUSEHOLD = ["detergent", "cleaner", "tissue", "paper", "bulb", "led"]
PERSONAL_CARE = ["soap", "shampoo", "toothpaste", "brush", "lotion"]

class PredictionService:
    def classify_item(self, item_name: str) -> str:
        """
        Classifies an item as perishable, non-perishable, household, or personal_care
        to drive replenishment logic.
        """
        name_lower = item_name.lower()
        if any(p in name_lower for p in PERISHABLES):
            return "perishable"
        if any(s in name_lower for s in NON_PERISHABLES):
            return "non_perishable"
        if any(h in name_lower for h in HOUSEHOLD):
            return "household"
        if any(pc in name_lower for pc in PERSONAL_CARE):
            return "personal_care"
        return "non_perishable" # default fallback

    def get_default_cycle_days(self, category: str) -> int:
        """
        Default replenishment frequency in days based on category.
        """
        if category == "perishable":
            return 3  # e.g., milk, bread every 3 days
        elif category == "non_perishable":
            return 30  # e.g., rice every month
        elif category == "household":
            return 45  # e.g., detergent every 1.5 months
        elif category == "personal_care":
            return 60  # e.g., toothpaste every 2 months
        else:
            return 14  # default 2 weeks

    async def update_pantry_memory_and_predict(
        self,
        db: Session,
        matched_items: List[Dict[str, Any]],
        source: str = "receipt"
    ) -> List[Dict[str, Any]]:
        """
        Processes matched items to update purchase history, update pantry memory (PantryItem),
        and predict replenishment cycles / schedules.
        """
        results = []
        now = datetime.utcnow()

        for record in matched_items:
            raw_name = record["raw_name"]
            quantity = record.get("quantity", 1.0)
            price = record.get("price", 0.0)
            sku_info = record.get("sku_info")  # output from match_item_to_sku
            
            # Use matched name if available, else raw name
            normalized_name = raw_name
            if sku_info and sku_info.get("selected_sku"):
                normalized_name = sku_info["selected_sku"]["name"]

            category = self.classify_item(normalized_name)
            
            # 1. Log to PurchaseHistory
            history = PurchaseHistory(
                item_name=normalized_name,
                quantity=quantity,
                price=price,
                source=source,
                purchased_at=now,
                metadata_info={"raw_receipt_name": raw_name}
            )
            db.add(history)

            # 2. Update/Create PantryItem (Pantry Memory)
            pantry_item = db.query(PantryItem).filter(PantryItem.name == normalized_name).first()

            cycle_days = self.get_default_cycle_days(category)

            past_purchases = db.query(PurchaseHistory).filter(
                PurchaseHistory.item_name == normalized_name
            ).order_by(PurchaseHistory.purchased_at.desc()).limit(5).all()

            if len(past_purchases) > 1:
                intervals = []
                for i in range(len(past_purchases) - 1):
                    diff = (past_purchases[i].purchased_at - past_purchases[i+1].purchased_at).days
                    if diff > 0:
                        intervals.append(diff)
                if intervals:
                    cycle_days = int(sum(intervals) / len(intervals))
                    cycle_days = max(1, min(cycle_days, 60))

            next_due = now + timedelta(days=cycle_days)

            if not pantry_item:
                pantry_item = PantryItem(
                    name=normalized_name,
                    category=category,
                    estimated_consumption_cycle_days=cycle_days,
                    last_purchased_at=now,
                    next_replenishment_due=next_due,
                    preferred_quantity=quantity,
                    confidence_score=sku_info.get("confidence", 1.0) if sku_info else 1.0
                )
                db.add(pantry_item)
            else:
                pantry_item.last_purchased_at = now
                pantry_item.next_replenishment_due = next_due
                pantry_item.estimated_consumption_cycle_days = cycle_days
                pantry_item.preferred_quantity = (pantry_item.preferred_quantity + quantity) / 2.0
                pantry_item.updated_at = now

            db.flush()

            # 3. Create or Update ReplenishmentSchedule
            schedule = db.query(ReplenishmentSchedule).filter(
                ReplenishmentSchedule.pantry_item_id == pantry_item.id
            ).first()

            if not schedule:
                schedule = ReplenishmentSchedule(
                    pantry_item_id=pantry_item.id,
                    item_name=normalized_name,
                    frequency_days=cycle_days,
                    next_run_at=next_due,
                    is_active=True
                )
                db.add(schedule)
            else:
                schedule.frequency_days = cycle_days
                schedule.next_run_at = next_due
                schedule.is_active = True

            results.append({
                "item_name": normalized_name,
                "category": category,
                "estimated_cycle_days": cycle_days,
                "next_replenishment_due": next_due.strftime("%Y-%m-%d"),
                "confidence_score": pantry_item.confidence_score if pantry_item.confidence_score else 1.0
            })

        db.commit()

        return results

prediction_service = PredictionService()
