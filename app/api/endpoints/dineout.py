from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel
from app.services.dineout_service import dineout_service

router = APIRouter()

class TableBookingRequest(BaseModel):
    restaurant_id: str
    slot_id: str
    item_id: str
    reservation_time: str
    guest_count: int
    confirmed: bool
    lat: float = None
    lng: float = None

@router.get("/restaurants/search")
async def search_restaurants(query: str = Query(..., min_length=1), entity_type: str = None, address_id: str = None, lat: float = None, lng: float = None):
    res = await dineout_service.search_restaurants(query, entity_type, address_id, lat, lng)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.get("/availability")
async def check_availability(restaurant_id: str = Query(...), date: str = Query(...), lat: float = None, lng: float = None):
    res = await dineout_service.get_available_slots(restaurant_id, date, lat, lng)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res

@router.post("/book")
async def book_table(request: TableBookingRequest):
    res = await dineout_service.book_table(
        restaurant_id=request.restaurant_id,
        slot_id=request.slot_id,
        item_id=request.item_id,
        reservation_time=request.reservation_time,
        guest_count=request.guest_count,
        is_user_confirmed=request.confirmed,
        lat=request.lat,
        lng=request.lng
    )
    if res.get("is_error"):
        raise HTTPException(status_code=400, detail=res)
    return res

@router.get("/booking/{order_id}/status")
async def get_booking_status(order_id: str):
    res = await dineout_service.get_booking_status(order_id)
    if res.get("is_error"):
        raise HTTPException(status_code=500, detail=res)
    return res
