from typing import Dict, Any, Optional
from app.services.swiggy_mcp import swiggy_mcp_client
from app.services.address_service import address_service

class OrderService:
    async def checkout(self, is_user_confirmed: bool, address_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Executes order checkout. Safe-guarded by human confirmation flag.
        """
        if not is_user_confirmed:
            return {
                "is_error": True,
                "content": [{"type": "text", "text": "Checkout blocked: Human confirmation is required."}]
            }

        if not address_id:
            address_id = await address_service.get_default_address_id()
            if not address_id:
                return {
                    "is_error": True,
                    "content": [{"type": "text", "text": "Failed to resolve a default delivery address. Please configure an address first."}]
                }

        return await swiggy_mcp_client.call_tool("checkout", {
            "addressId": address_id
        })

    async def track_order(self, order_id: str, lat: Optional[float] = None, lng: Optional[float] = None) -> Dict[str, Any]:
        """
        Tracks delivery progress for an active order.
        """
        # Default to user's local coordinates (Gachibowli, Hyderabad) if not provided
        if lat is None:
            lat = 17.3843
        if lng is None:
            lng = 78.4583

        return await swiggy_mcp_client.call_tool("track_order", {
            "orderId": order_id,
            "lat": lat,
            "lng": lng
        })

    async def get_orders(self, limit: int = 5) -> Dict[str, Any]:
        """
        Retrieves user historical order lists.
        """
        return await swiggy_mcp_client.call_tool("get_orders", {
            "count": limit
        })

order_service = OrderService()
