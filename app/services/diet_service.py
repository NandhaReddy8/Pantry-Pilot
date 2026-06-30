from app.core.database import SessionLocal
from app.models.models import PantryItem
from datetime import datetime
import logging
import json
import asyncio
from typing import Dict, Any, List, Optional
from app.core.groq_client import groq_client
from app.core.config import settings
from app.services.product_service import product_service
from app.services.food_service import food_service
from app.services.sku_matching_service import sku_matching_service

logger = logging.getLogger("pantry_pilot.diet_service")

class DietService:
    async def get_diet_plan(
        self,
        diet_type: str,
        calorie_goal: str,
        restrictions: str,
        chat_message: str,
        history: List[Dict[str, str]] = None,
        address_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generates a 7-day meal plan based on preferences, queries live Instamart catalog
        for raw ingredients, and live Swiggy Food for prepared dishes.
        """
        current_time_str = datetime = "" # Placeholder, not needed
        
        system_prompt = f"""You are CartCurator's standalone Diet Assistant Agent, an advanced visual/nutritional intelligence service. 
Your goal is to formulate a detailed 7-day meal plan based on the user's preferences, calorie goals, and dietary restrictions, and suggest:
1. Grocery items (for Swiggy Instamart) they should buy to cook these meals.
2. Healthy prepared restaurant dishes (for Swiggy Food) they can order in.

=== USER PREFERENCES ===
- Diet Type: {diet_type}
- Calorie Goal: {calorie_goal}
- Restrictions/Allergies/Dislikes: {restrictions}
- User message/notes: {chat_message}

=== OUTPUT FORMAT ===
You MUST respond with a valid JSON object matching the schema below. Do not include any explanations outside the JSON.
{{
    "diet_summary": "A friendly summary of the diet plan, guidelines, and benefits based on the user's preferences.",
    "weekly_plan": {{
        "Day 1": {{
            "breakfast": "Meal description",
            "lunch": "Meal description",
            "dinner": "Meal description",
            "snack": "Meal description"
        }},
        "Day 2": {{
            "breakfast": "Meal description",
            "lunch": "Meal description",
            "dinner": "Meal description",
            "snack": "Meal description"
        }},
        "Day 3": {{
            "breakfast": "Meal description",
            "lunch": "Meal description",
            "dinner": "Meal description",
            "snack": "Meal description"
        }},
        "Day 4": {{
            "breakfast": "Meal description",
            "lunch": "Meal description",
            "dinner": "Meal description",
            "snack": "Meal description"
        }},
        "Day 5": {{
            "breakfast": "Meal description",
            "lunch": "Meal description",
            "dinner": "Meal description",
            "snack": "Meal description"
        }},
        "Day 6": {{
            "breakfast": "Meal description",
            "lunch": "Meal description",
            "dinner": "Meal description",
            "snack": "Meal description"
        }},
        "Day 7": {{
            "breakfast": "Meal description",
            "lunch": "Meal description",
            "dinner": "Meal description",
            "snack": "Meal description"
        }}
    }},
    "recommended_groceries": [
        {{
            "name": "Instamart search term (e.g. 'organic eggs', 'avocado', 'almond milk')",
            "quantity": 1,
            "estimated_calories": 250,
            "estimated_protein_g": 15
        }}
    ],
    "recommended_restaurant_dishes": [
        {{
            "dish_name": "Food search term (e.g. 'chicken salad', 'paneer tikka', 'keto bowl')",
            "cuisine": "Healthy/Indian/Salad"
        }}
    ]
}}
"""
        messages = [{"role": "system", "content": system_prompt}]
        if history:
            for msg in history:
                messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": chat_message or "Please generate my diet plan."})

        try:
            raw_reply = await groq_client.chat_completion(
                messages=messages,
                model=settings.ADVANCED_MODEL,
                json_mode=True,
                temperature=0.3
            )
            parsed = json.loads(raw_reply)
        except Exception as e:
            logger.error(f"Error generating diet plan from LLM: {e}")
            return {
                "success": False,
                "error": f"Failed to generate plan: {str(e)}"
            }

        # Fetch current active in-stock pantry items
        db = SessionLocal()
        in_stock_pantry = []
        try:
            now = datetime.utcnow()
            pantry_items = db.query(PantryItem).all()
            for item in pantry_items:
                is_due = item.next_replenishment_due and item.next_replenishment_due <= now
                if not is_due:
                    in_stock_pantry.append(item.name.lower())
        except Exception as e:
            logger.error(f"Error reading pantry items: {e}")
        finally:
            db.close()

        # 2. Match Groceries to live Instamart SKUs in parallel
        suggested_groceries = parsed.get("recommended_groceries") or []
        
        async def match_grocery(g):
            name = g.get("name")
            qty = g.get("quantity", 1)
            
            # Simple check if item name is semantically or substring matched to in-stock items
            in_pantry = False
            for item_name in in_stock_pantry:
                if item_name in name.lower() or name.lower() in item_name:
                    in_pantry = True
                    break

            try:
                match_res = await sku_matching_service.match_item_to_sku(name, qty, address_id=address_id)
                if match_res.get("matched") and match_res.get("selected_sku"):
                    sku = match_res["selected_sku"]
                    
                    # Also double check matched SKU name against in-stock pantry items
                    sku_name_lower = sku["name"].lower()
                    if not in_pantry:
                        for item_name in in_stock_pantry:
                            if item_name in sku_name_lower or sku_name_lower in item_name:
                                in_pantry = True
                                break

                    return {
                        "item_id": sku["product_id"],
                        "name": sku["name"],
                        "price": sku.get("price"),
                        "quantity": qty,
                        "search_term": name,
                        "in_pantry": in_pantry,
                        "calories": g.get("estimated_calories", 0),
                        "protein": g.get("estimated_protein_g", 0)
                    }
            except Exception as e:
                logger.error(f"Error matching grocery '{name}': {e}")
            return None

        # 3. Match Dishes to live Swiggy Food menu items
        suggested_dishes = parsed.get("recommended_restaurant_dishes") or []

        async def match_food(d):
            dish_name = d.get("dish_name")
            try:
                # Search restaurants
                rest_res = await food_service.search_restaurants(dish_name, address_id=address_id)
                if not rest_res.get("is_error"):
                    # Get structured content
                    raw_result = rest_res.get("raw_result", {})
                    structured = raw_result.get("structuredContent", {})
                    restaurants = structured.get("restaurants", [])
                    if restaurants:
                        # Grab the top restaurant
                        top_rest = restaurants[0]
                        rest_id = top_rest.get("id")
                        rest_name = top_rest.get("name")
                        
                        # Load menu
                        menu_res = await food_service.get_menu(rest_id, address_id=address_id)
                        if not menu_res.get("is_error"):
                            raw_menu_res = menu_res.get("raw_result", {})
                            menu_structured = raw_menu_res.get("structuredContent", {})
                            menu = menu_structured.get("menu", [])
                            if menu:
                                # Find best matching item in the menu or just use the first item
                                best_item = menu[0]
                                for item in menu:
                                    if dish_name.lower() in item.get("name", "").lower():
                                        best_item = item
                                        break
                                return {
                                    "restaurant_id": rest_id,
                                    "restaurant_name": rest_name,
                                    "item_id": best_item.get("id"),
                                    "name": best_item.get("name"),
                                    "price": best_item.get("price"),
                                    "description": best_item.get("description"),
                                    "search_term": dish_name
                                }
            except Exception as e:
                logger.error(f"Error matching food '{dish_name}': {e}")
            return None

        # Gather matches in parallel
        grocery_tasks = [match_grocery(g) for g in suggested_groceries]
        food_tasks = [match_food(d) for d in suggested_dishes]
        
        grocery_results, food_results = await asyncio.gather(
            asyncio.gather(*grocery_tasks),
            asyncio.gather(*food_tasks)
        )

        instamart_matches = [r for r in grocery_results if r is not None]
        food_matches = [r for r in food_results if r is not None]

        return {
            "success": True,
            "diet_summary": parsed.get("diet_summary"),
            "weekly_plan": parsed.get("weekly_plan"),
            "instamart_matches": instamart_matches,
            "food_matches": food_matches
        }

    async def swap_meal(
        self,
        diet_type: str,
        calorie_goal: str,
        restrictions: str,
        day: str,
        meal_type: str,
        current_meal: str
    ) -> List[str]:
        """
        Calls Groq to propose 3 alternative meals matching the active diet profile and constraints.
        """
        prompt = f"""You are a visual/nutritional intelligence service. 
The user is following a diet with these specifications:
- Diet Type: {diet_type}
- Calorie Goal: {calorie_goal}
- Restrictions/Allergies: {restrictions}

They want to swap their current {meal_type} on {day}: "{current_meal}".
Please propose exactly 3 alternative healthy dishes for this meal. The suggestions must fit their dietary rules.

=== OUTPUT FORMAT ===
You MUST respond with a valid JSON object matching the schema below. Do not include any explanations outside the JSON.
{{
    "alternatives": [
        "Alternative option 1 (with brief description and estimated protein/carb/fat/calories)",
        "Alternative option 2 (with brief description and estimated protein/carb/fat/calories)",
        "Alternative option 3 (with brief description and estimated protein/carb/fat/calories)"
    ]
}}
"""
        try:
            raw_reply = await groq_client.chat_completion(
                messages=[{"role": "system", "content": prompt}],
                model=settings.ADVANCED_MODEL,
                json_mode=True,
                temperature=0.4
            )
            parsed = json.loads(raw_reply)
            return parsed.get("alternatives") or []
        except Exception as e:
            logger.error(f"Error in swap_meal LLM call: {e}")
            return [
                "Scrambled tofu with spinach and whole grain toast (~300 kcal)",
                "Grilled chicken breast salad with light dressing (~350 kcal)",
                "Greek yogurt parfait with mixed berries and protein granola (~250 kcal)"
            ]

    async def get_meal_details(
        self,
        diet_type: str,
        calorie_goal: str,
        restrictions: str,
        meal_name: str
    ) -> Dict[str, Any]:
        """
        Uses Groq to generate instructions, macros, and ingredients for a given meal.
        """
        prompt = f"""You are a visual/nutritional chef.
Generate detailed recipe info for the following meal under the user's diet constraint:
Meal Name: {meal_name}
User Diet constraints:
- Diet Type: {diet_type}
- Calorie Goal: {calorie_goal}
- Restrictions/Allergies: {restrictions}

=== OUTPUT FORMAT ===
You MUST respond with a valid JSON object matching the schema below. Do not include any explanations outside the JSON.
{{
    "meal_name": "{meal_name}",
    "prep_time": "Estimated prep time (e.g. 10 mins)",
    "cook_time": "Estimated cook time (e.g. 15 mins)",
    "calories": 350,
    "protein": "30g",
    "carbs": "20g",
    "fat": "12g",
    "ingredients": [
        "Ingredient item 1 with quantity",
        "Ingredient item 2 with quantity"
    ],
    "instructions": [
        "Step 1 details",
        "Step 2 details"
    ]
}}
"""
        try:
            raw_reply = await groq_client.chat_completion(
                messages=[{"role": "system", "content": prompt}],
                model=settings.ADVANCED_MODEL,
                json_mode=True,
                temperature=0.3
            )
            return json.loads(raw_reply)
        except Exception as e:
            logger.error(f"Error generating meal details: {e}")
            return {
                "meal_name": meal_name,
                "prep_time": "10 mins",
                "cook_time": "15 mins",
                "calories": 350,
                "protein": "25g",
                "carbs": "25g",
                "fat": "10g",
                "ingredients": ["1 cup ingredients"],
                "instructions": ["Prepare and cook the ingredients as desired."]
            }

diet_service = DietService()
