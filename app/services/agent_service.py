import logging
import json
from datetime import datetime
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.core.groq_client import groq_client
from app.core.config import settings
from app.models.models import PantryItem, PurchaseHistory, ReplenishmentSchedule
from app.services.preference_service import preference_service

logger = logging.getLogger("pantry_pilot.agent_service")

class AgentService:
    def _get_pantry_context(self, db: Session) -> str:
        items = db.query(PantryItem).all()
        if not items:
            return "No items currently registered in the pantry inventory."
        
        lines = []
        now = datetime.utcnow()
        for idx, item in enumerate(items, 1):
            status = "In stock"
            if item.next_replenishment_due and item.next_replenishment_due <= now:
                status = "OUT OF STOCK / DUE FOR REPLENISHMENT"
            elif item.next_replenishment_due:
                days_left = (item.next_replenishment_due - now).days
                if days_left <= 2:
                    status = f"Running out soon (approx. {days_left} days remaining)"
                else:
                    status = f"Good (approx. {days_left} days remaining)"

            due_str = item.next_replenishment_due.strftime("%Y-%m-%d") if item.next_replenishment_due else "Not scheduled"
            last_purchased = item.last_purchased_at.strftime("%Y-%m-%d") if item.last_purchased_at else "Never"
            
            lines.append(
                f"{idx}. {item.name} | Category: {item.category} | "
                f"Status: {status} | Cycle: {item.estimated_consumption_cycle_days} days | "
                f"Last Purchased: {last_purchased} | Next Replenishment Due: {due_str} | "
                f"Preferred Qty: {item.preferred_quantity} {item.preferred_unit or 'units'}"
            )
        return "\n".join(lines)

    def _get_purchase_history_context(self, db: Session) -> str:
        history = db.query(PurchaseHistory).order_by(PurchaseHistory.purchased_at.desc()).limit(20).all()
        if not history:
            return "No purchase logs recorded yet."
        
        lines = []
        for idx, h in enumerate(history, 1):
            date_str = h.purchased_at.strftime("%Y-%m-%d %H:%M")
            lines.append(
                f"{idx}. {h.item_name} | Qty: {h.quantity} {h.unit or ''} | "
                f"Price: ₹{h.price or 0} | Source: {h.source} | Date: {date_str}"
            )
        return "\n".join(lines)

    async def _seed_mock_data(self, db: Session):
        from datetime import timedelta
        from app.services.order_service import order_service
        from app.services.address_service import address_service
        from app.services.swiggy_mcp import swiggy_mcp_client
        
        now = datetime.utcnow()
        logger.info("Auto-seeding: Querying user past orders from Swiggy...")
        
        has_seeded = False
        
        try:
            # 1. Fetch user past orders (request up to 20 orders)
            orders_res = await order_service.get_orders(limit=20)
            if not orders_res.get("is_error"):
                orders = orders_res.get("raw_result", {}).get("structuredContent", {}).get("orders", [])
                if orders:
                    logger.info(f"Auto-seeding: Found {len(orders)} past orders in Swiggy account.")
                    for order in orders:
                        order_time_str = order.get("orderTime") or order.get("createdAt")
                        if order_time_str:
                            try:
                                order_time = datetime.fromisoformat(order_time_str.replace("Z", "+00:00"))
                            except Exception:
                                order_time = now
                        else:
                            order_time = now
                            
                        items = order.get("items", [])
                        for item in items:
                            name = item.get("displayName") or item.get("name")
                            if not name:
                                continue
                            qty = float(item.get("quantity") or 1.0)
                            price = float(item.get("price") or 0.0)
                            
                            # Log to Purchase History
                            history = PurchaseHistory(
                                item_name=name,
                                quantity=qty,
                                price=price,
                                source="instamart_order",
                                purchased_at=order_time
                            )
                            db.add(history)
                            
                            # Add/Update PantryItem
                            pantry_item = db.query(PantryItem).filter(PantryItem.name == name).first()
                            if not pantry_item:
                                from app.services.prediction_service import prediction_service
                                category = prediction_service.classify_item(name)
                                cycle = prediction_service.get_default_cycle_days(category)
                                pantry_item = PantryItem(
                                    name=name,
                                    category=category,
                                    estimated_consumption_cycle_days=cycle,
                                    last_purchased_at=order_time,
                                    next_replenishment_due=order_time + timedelta(days=cycle),
                                    preferred_quantity=qty
                                )
                                db.add(pantry_item)
                    db.commit()
                    has_seeded = True
        except Exception as e:
            logger.error(f"Error fetching orders for auto-seeder: {e}")
            
        # 2. Fallback to Go To Items if no orders were found
        if not has_seeded:
            try:
                logger.info("Auto-seeding: No past orders found. Querying user 'your_go_to_items'...")
                addr_id = await address_service.get_default_address_id()
                if addr_id:
                    goto_res = await swiggy_mcp_client.call_tool("your_go_to_items", {"addressId": addr_id})
                    if not goto_res.get("is_error"):
                        products = goto_res.get("raw_result", {}).get("structuredContent", {}).get("products", [])
                        if products:
                            logger.info(f"Auto-seeding: Found {len(products)} go-to items. Seeding timeline...")
                            for idx, prod in enumerate(products):
                                name = prod.get("displayName") or prod.get("name")
                                if not name:
                                    continue
                                
                                variations = prod.get("variations", [])
                                price = 0.0
                                if variations:
                                    var_price = variations[0].get("price", {})
                                    price = float(var_price.get("offerPrice") or var_price.get("mrp") or 0.0)
                                    
                                cycle = 7 + (idx * 5)
                                date1 = now - timedelta(days=cycle + 2)
                                date2 = now - timedelta(days=2)
                                
                                h1 = PurchaseHistory(item_name=name, quantity=1, price=price, source="instamart_order", purchased_at=date1)
                                h2 = PurchaseHistory(item_name=name, quantity=1, price=price, source="instamart_order", purchased_at=date2)
                                db.add_all([h1, h2])
                                
                                from app.services.prediction_service import prediction_service
                                category = prediction_service.classify_item(name)
                                cycle = prediction_service.get_default_cycle_days(category)
                                
                                pantry_item = PantryItem(
                                    name=name,
                                    category=category,
                                    estimated_consumption_cycle_days=cycle,
                                    last_purchased_at=date2,
                                    next_replenishment_due=date2 + timedelta(days=cycle),
                                    preferred_quantity=1.0
                                )
                                db.add(pantry_item)
                            db.commit()
                            has_seeded = True
            except Exception as e:
                logger.error(f"Error fetching go-to items for auto-seeder: {e}")
                
        # 3. Last fallback: Seed nothing, just log a warning
        if not has_seeded:
            logger.warning("Auto-seeding: Swiggy API calls returned nothing, and no fallback mock data is seeded.")

    async def get_response(self, user_message: str, history: List[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        Builds the context from PostgreSQL and invokes the Groq LLM (ADVANCED_MODEL)
        to answer the query. Returns a dictionary with the textual response and
        potential structured actions (e.g., items to add to the cart).
        """
        db = SessionLocal()
        try:
            if db.query(PantryItem).count() == 0:
                await self._seed_mock_data(db)
            pantry_context = self._get_pantry_context(db)
            history_context = self._get_purchase_history_context(db)
            dietary_profile = preference_service.get_preference(db, "dietary_profile")
        finally:
            db.close()

        current_time_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")

        diet_context = ""
        if dietary_profile:
            diet_context = f"""
=== ACTIVE DIETARY GOALS & PREFERENCES ===
- Diet Type: {dietary_profile.get('diet_type', 'N/A')}
- Calorie Goal: {dietary_profile.get('calorie_goal', 'N/A')}
- Restrictions/Allergies: {dietary_profile.get('restrictions', 'N/A')}
- User Notes/Message: {dietary_profile.get('message', '')}

CRITICAL: Please ensure all grocery/cart items suggested fit this diet preference. For example:
- If High-Protein: recommend high-protein variants (e.g. Greek yogurt instead of plain yogurt, high-protein milk, egg whites, lean meats, nuts).
- If Keto: recommend high-fat, low-carb options (e.g. butter, avocados, heavy cream, leafy greens, meats) and avoid sugar or high-carb items.
- If Vegan: strictly avoid all dairy, eggs, meat, honey, or other animal products.
- If Vegetarian: strictly avoid meat, fish, poultry.
- Respect any indicated allergies or restrictions.
"""

        system_prompt = f"""You are CartCurator's Grocery Autopilot Agent, an advanced conversational intelligence designed to help users manage their pantry, predict replenishment needs, analyze spending habits, and curate shopping plans.

Current Time: {current_time_str}

=== USER PANTRY STATE ===
{pantry_context}

=== RECENT USER PURCHASE HISTORY ===
{history_context}
{diet_context}

=== INSTRUCTIONS ===
1. Analyze the pantry state and purchase history to provide highly accurate, contextual, and personalized answers.
2. If the user asks about what is running out, what to buy this weekend, or next week/month, refer directly to the Status, Next Replenishment Due date, and estimated Cycle.
3. Do NOT automatically add items to the `items_to_add` array when you first identify that they are running out or due. Instead, list the recommended items in the response text and ask the user for permission to add them to their cart (e.g. "Would you like me to add these items to your Instamart cart?"). ONLY add items to the `items_to_add` array once the user explicitly responds with a confirmation, approval, or permission to add them (e.g. "yes", "please add them", "do it").
4. Keep the text output warm, conversational, professional, and formatted in clean Markdown (use bullet points, bolding, etc.).

=== OUTPUT FORMAT ===
You MUST respond with a valid JSON object matching the schema below. Do not include any explanation outside the JSON.
{{
    "response": "Your natural language message to the user, formatted in Markdown.",
    "items_to_add": [
        {{
            "name": "Exact canonical product name from pantry or a sensible search term",
            "quantity": 1
        }}
    ],
    "suggested_questions": [
        "A list of 2 to 4 contextual follow-up questions the user might want to ask next based on this response and current state"
    ]
}}
"""

        messages = [{"role": "system", "content": system_prompt}]
        if history:
            for msg in history:
                messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": user_message})

        try:
            raw_reply = await groq_client.chat_completion(
                messages=messages,
                model=settings.ADVANCED_MODEL,
                json_mode=True,
                temperature=0.4
            )
            # Parse response safely
            parsed = json.loads(raw_reply)
            return {
                "response": parsed.get("response", "I'm sorry, I encountered an issue processing your request."),
                "items_to_add": parsed.get("items_to_add", []),
                "suggested_questions": parsed.get("suggested_questions", [])
            }
        except Exception as e:
            logger.error(f"Error calling groq agent: {e}")
            return {
                "response": "Hello! I am having trouble fetching the reasoning response from my server right now. Please verify your settings or try again.",
                "items_to_add": [],
                "suggested_questions": []
            }

agent_service = AgentService()
