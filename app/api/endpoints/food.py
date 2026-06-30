from fastapi import APIRouter, Query, HTTPException
from typing import List, Dict, Any
from pydantic import BaseModel
from app.services.food_service import food_service

router = APIRouter()

class FoodCartItemUpdate(BaseModel):
    item_id: str
    quantity: int

class FoodCheckoutRequest(BaseModel):
    confirmed: bool

@router.get("/restaurants/search")
async def search_restaurants(query: str = Query(..., min_length=1), offset: int = 0, address_id: str = None):
    res = await food_service.search_restaurants(query, offset, address_id)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.get("/restaurant/{restaurant_id}/menu")
async def get_menu(restaurant_id: str, address_id: str = None):
    res = await food_service.get_menu(restaurant_id, address_id)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.get("/cart")
async def get_cart(address_id: str = None):
    res = await food_service.get_cart(address_id)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.post("/cart")
async def update_cart(restaurant_id: str, items: List[FoodCartItemUpdate], address_id: str = None, restaurant_name: str = None):
    items_dict = [item.dict() for item in items]
    res = await food_service.update_cart(restaurant_id, items_dict, address_id, restaurant_name)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.delete("/cart")
async def clear_cart():
    res = await food_service.clear_cart()
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.post("/order/checkout")
async def checkout(request: FoodCheckoutRequest, address_id: str = None):
    res = await food_service.checkout(request.confirmed, address_id)
    if res.get("is_error"):
        raise HTTPException(status_code=400, detail=res)
    return res
