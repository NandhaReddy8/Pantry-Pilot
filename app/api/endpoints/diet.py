from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import logging
from app.services.diet_service import diet_service
from app.services.cart_service import cart_service
from app.services.food_service import food_service
from app.core.database import get_db
from app.services.preference_service import preference_service
from sqlalchemy.orm import Session

router = APIRouter()
logger = logging.getLogger("pantry_pilot.api.diet")

class ChatMessage(BaseModel):
    role: str
    content: str

class DietPlanRequest(BaseModel):
    diet_type: str
    calorie_goal: str
    restrictions: str
    message: str
    history: List[ChatMessage] = []
    address_id: Optional[str] = None

class InstamartItem(BaseModel):
    item_id: str
    quantity: int

class FoodItem(BaseModel):
    restaurant_id: str
    restaurant_name: str
    item_id: str
    quantity: int

class DietAddItemsRequest(BaseModel):
    instamart_items: List[InstamartItem] = []
    food_items: List[FoodItem] = []
    address_id: Optional[str] = None

class SwapMealRequest(BaseModel):
    diet_type: str
    calorie_goal: str
    restrictions: str
    day: str
    meal_type: str
    current_meal: str

class MealDetailsRequest(BaseModel):
    diet_type: str
    calorie_goal: str
    restrictions: str
    meal_name: str

class SubstitutionRulesRequest(BaseModel):
    rules: Dict[str, Any]

@router.post("/diet/plan")
async def get_diet_plan(request: DietPlanRequest, db: Session = Depends(get_db)):
    """
    POST /api/v1/diet/plan
    Generates a structured diet plan, matches Instamart items, and Swiggy Food dishes.
    """
    try:
        # Save dietary profile to preferences
        profile_data = {
            "diet_type": request.diet_type,
            "calorie_goal": request.calorie_goal,
            "restrictions": request.restrictions,
            "message": request.message
        }
        preference_service.set_preference(db, "dietary_profile", profile_data)

        history_list = [{"role": msg.role, "content": msg.content} for msg in request.history]
        res = await diet_service.get_diet_plan(
            diet_type=request.diet_type,
            calorie_goal=request.calorie_goal,
            restrictions=request.restrictions,
            chat_message=request.message,
            history=history_list,
            address_id=request.address_id
        )
        if not res.get("success"):
            raise HTTPException(status_code=500, detail=res.get("error", "Failed to generate plan"))
        return res
    except Exception as e:
        logger.error(f"Error in get_diet_plan endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/diet/swap-meal")
async def swap_diet_meal(request: SwapMealRequest):
    """
    POST /api/v1/diet/swap-meal
    Replaces a weekly plan meal item with alternative options.
    """
    try:
        alternatives = await diet_service.swap_meal(
            diet_type=request.diet_type,
            calorie_goal=request.calorie_goal,
            restrictions=request.restrictions,
            day=request.day,
            meal_type=request.meal_type,
            current_meal=request.current_meal
        )
        return {"success": True, "alternatives": alternatives}
    except Exception as e:
        logger.error(f"Error in swap_diet_meal endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/diet/meal-details")
async def get_diet_meal_details(request: MealDetailsRequest):
    """
    POST /api/v1/diet/meal-details
    Fetches instructions, prep time, and macros for a recipe.
    """
    try:
        details = await diet_service.get_meal_details(
            diet_type=request.diet_type,
            calorie_goal=request.calorie_goal,
            restrictions=request.restrictions,
            meal_name=request.meal_name
        )
        return {"success": True, "details": details}
    except Exception as e:
        logger.error(f"Error in get_diet_meal_details endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/diet/preferences")
async def get_diet_preferences(db: Session = Depends(get_db)):
    """
    GET /api/v1/diet/preferences
    Retrieves current dietary profile and substitution preferences.
    """
    try:
        dietary_profile = preference_service.get_preference(db, "dietary_profile")
        substitution_rules = preference_service.get_preference(db, "substitution_rules")
        return {
            "success": True,
            "dietary_profile": dietary_profile or {},
            "substitution_rules": substitution_rules or {}
        }
    except Exception as e:
        logger.error(f"Error getting diet preferences: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/diet/preferences/substitutions")
async def save_diet_substitution_rules(request: SubstitutionRulesRequest, db: Session = Depends(get_db)):
    """
    POST /api/v1/diet/preferences/substitutions
    Saves out-of-stock substitution rules.
    """
    try:
        preference_service.set_preference(db, "substitution_rules", request.rules)
        return {"success": True}
    except Exception as e:
        logger.error(f"Error saving substitution preferences: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/diet/add-items")
async def add_diet_items(request: DietAddItemsRequest):
    """
    POST /api/v1/diet/add-items
    Updates both Swiggy Instamart and Swiggy Food carts.
    """
    results = {
        "instamart_success": False,
        "instamart_error": None,
        "food_success": False,
        "food_error": None
    }

    # 1. Add Instamart groceries
    if request.instamart_items:
        try:
            mapped_im = [{"item_id": item.item_id, "quantity": item.quantity} for item in request.instamart_items]
            im_res = await cart_service.update_cart(mapped_im, address_id=request.address_id)
            if isinstance(im_res, dict) and im_res.get("is_error"):
                content_text = ""
                for c in im_res.get("content", []):
                    if c.get("type") == "text":
                        content_text += c.get("text", "")
                results["instamart_error"] = content_text.strip() or "Failed to add to Instamart cart."
            else:
                results["instamart_success"] = True
        except Exception as e:
            results["instamart_error"] = f"Exception: {str(e)}"

    # 2. Add Swiggy Food dishes
    # Note: Swiggy Food usually only supports items from a single restaurant.
    # We will add dishes from the first requested restaurant.
    if request.food_items:
        try:
            target_restaurant_id = request.food_items[0].restaurant_id
            target_restaurant_name = request.food_items[0].restaurant_name
            mapped_food = [{"menu_item_id": item.item_id, "quantity": item.quantity} for item in request.food_items if item.restaurant_id == target_restaurant_id]
            
            # Update Food Cart
            food_res = await food_service.update_cart(
                restaurant_id=target_restaurant_id,
                items=mapped_food,
                address_id=request.address_id,
                restaurant_name=target_restaurant_name
            )
            if isinstance(food_res, dict) and food_res.get("is_error"):
                content_text = ""
                for c in food_res.get("content", []):
                    if c.get("type") == "text":
                        content_text += c.get("text", "")
                results["food_error"] = content_text.strip() or "Failed to add to food cart."
            else:
                results["food_success"] = True
        except Exception as e:
            results["food_error"] = f"Exception: {str(e)}"

    return results
