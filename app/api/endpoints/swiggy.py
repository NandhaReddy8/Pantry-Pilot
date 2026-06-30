from fastapi import APIRouter, Query, HTTPException
from typing import List, Dict, Any
from pydantic import BaseModel
from app.services.address_service import address_service
from app.services.product_service import product_service
from app.services.cart_service import cart_service
from app.services.order_service import order_service

router = APIRouter()

class CartItemUpdate(BaseModel):
    item_id: str
    quantity: int

class CheckoutRequest(BaseModel):
    confirmed: bool

@router.get("/addresses")
async def get_addresses():
    res = await address_service.get_addresses()
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.get("/products/search")
async def search_products(query: str = Query(..., min_length=1), limit: int = 10, address_id: str = None):
    res = await product_service.search_products(query, limit, address_id)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.get("/products/go-to")
async def get_go_to_items(address_id: str = None):
    res = await product_service.get_go_to_items(address_id)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.get("/cart")
async def get_cart():
    res = await cart_service.get_cart()
    if res.get("is_error"):
        content_text = ""
        for item in res.get("content", []):
            if item.get("type") == "text":
                content_text += item.get("text", "")
        if "Cart not found" in content_text or "session expired" in content_text:
            return {"success": True, "items": [], "billBreakdown": {"total": 0}}
        if "store is currently unavailable" in content_text.lower() or "closed" in content_text.lower() or "not serviceable" in content_text.lower() or "out of stock" in content_text.lower():
            return {
                "success": True,
                "items": [],
                "billBreakdown": {"total": 0},
                "store_closed": True,
                "message": f"Instamart service issue: {content_text.strip()}"
            }
        raise HTTPException(status_code=500, detail=res)
    return res

@router.post("/cart")
async def update_cart(items: List[CartItemUpdate], address_id: str = None):
    items_dict = [item.dict() for item in items]
    res = await cart_service.update_cart(items_dict, address_id)
    if res.get("is_error"):
        content_text = ""
        for item in res.get("content", []):
            if item.get("type") == "text":
                content_text += item.get("text", "")
        if "store is currently unavailable" in content_text.lower() or "closed" in content_text.lower() or "not serviceable" in content_text.lower() or "out of stock" in content_text.lower():
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "store_closed",
                    "message": f"Instamart service issue: {content_text.strip()}"
                }
            )
        raise HTTPException(status_code=500, detail=res)
    return res

@router.delete("/cart")
async def clear_cart():
    res = await cart_service.clear_cart()
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.post("/order/checkout")
async def checkout(request: CheckoutRequest, address_id: str = None):
    res = await order_service.checkout(request.confirmed, address_id)
    if res.get("is_error"):
        raise HTTPException(status_code=400, detail=res)
    return res

@router.get("/order/track/{order_id}")
async def track_order(order_id: str, lat: float = None, lng: float = None):
    res = await order_service.track_order(order_id, lat, lng)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.get("/orders")
async def get_orders(limit: int = 5):
    res = await order_service.get_orders(limit)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res
