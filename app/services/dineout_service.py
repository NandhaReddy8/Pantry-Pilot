from typing import Dict, Any, Optional
from app.services.swiggy_mcp import swiggy_dineout_client

class DineoutService:
    async def search_restaurants(self, query: str, entity_type: Optional[str] = None, address_id: Optional[str] = None, lat: Optional[float] = None, lng: Optional[float] = None) -> Dict[str, Any]:
        """
        Swiggy Dineout: Search restaurants for TABLE BOOKING/RESERVATIONS.
        """
        args = {"query": query}
        if entity_type:
            args["entityType"] = entity_type
        if address_id:
            args["addressId"] = address_id
            
        # Default coordinates fallback (Gachibowli, Hyderabad)
        args["latitude"] = lat if lat is not None else 17.3843
        args["longitude"] = lng if lng is not None else 78.4583
        
        return await swiggy_dineout_client.call_tool("search_restaurants_dineout", args)

    async def get_restaurant_details(self, restaurant_id: str, lat: Optional[float] = None, lng: Optional[float] = None) -> Dict[str, Any]:
        """
        Swiggy Dineout: Get details about a specific restaurant for TABLE BOOKING.
        """
        return await swiggy_dineout_client.call_tool("get_restaurant_details", {
            "restaurantId": restaurant_id,
            "latitude": lat if lat is not None else 17.3843,
            "longitude": lng if lng is not None else 78.4583
        })

    async def get_available_slots(self, restaurant_id: str, date: str, lat: Optional[float] = None, lng: Optional[float] = None) -> Dict[str, Any]:
        """
        Swiggy Dineout: Check available time slots for TABLE BOOKING at a restaurant.
        """
        return await swiggy_dineout_client.call_tool("get_available_slots", {
            "restaurantId": restaurant_id,
            "date": date,
            "latitude": lat if lat is not None else 17.3843,
            "longitude": lng if lng is not None else 78.4583
        })

    async def book_table(self, restaurant_id: str, slot_id: str, item_id: str, reservation_time: str, guest_count: int, is_user_confirmed: bool, lat: Optional[float] = None, lng: Optional[float] = None) -> Dict[str, Any]:
        """
        Swiggy Dineout: Book a table at a restaurant for a specific time slot.
        """
        if not is_user_confirmed:
            return {
                "is_error": True,
                "content": [{"type": "text", "text": "Booking blocked: Human confirmation is required."}]
            }
        return await swiggy_dineout_client.call_tool("book_table", {
            "restaurantId": restaurant_id,
            "slotId": slot_id,
            "itemId": item_id,
            "reservationTime": reservation_time,
            "guestCount": guest_count,
            "latitude": lat if lat is not None else 17.3843,
            "longitude": lng if lng is not None else 78.4583
        })

    async def get_booking_status(self, order_id: str) -> Dict[str, Any]:
        """
        Swiggy Dineout: Get booking status and details for a dineout reservation.
        """
        return await swiggy_dineout_client.call_tool("get_booking_status", {
            "orderId": order_id
        })

dineout_service = DineoutService()
