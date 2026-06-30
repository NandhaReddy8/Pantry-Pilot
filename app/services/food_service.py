from typing import Dict, Any, List, Optional
from app.services.swiggy_mcp import swiggy_food_client
from app.services.address_service import address_service

class FoodService:
    async def search_restaurants(self, query: str, offset: int = 0, address_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Discovers restaurants by cuisine, name, or dish.
        """
        if not address_id:
            address_id = await address_service.get_default_address_id()
            if not address_id:
                return {
                    "is_error": True,
                    "content": [{"type": "text", "text": "Failed to resolve a default delivery address. Please configure an address first."}]
                }

        return await swiggy_food_client.call_tool("search_restaurants", {
            "query": query,
            "addressId": address_id,
            "offset": offset
        })

    async def get_menu(self, restaurant_id: str, address_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Explores complete menu of a restaurant, paginated.
        """
        if not address_id:
            address_id = await address_service.get_default_address_id()
            if not address_id:
                return {
                    "is_error": True,
                    "content": [{"type": "text", "text": "Failed to resolve a default delivery address."}]
                }

        return await swiggy_food_client.call_tool("get_restaurant_menu", {
            "restaurantId": restaurant_id,
            "addressId": address_id
        })

    async def get_cart(self, address_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Retrieves items currently in the food cart.
        """
        if not address_id:
            address_id = await address_service.get_default_address_id()
            if not address_id:
                return {
                    "is_error": True,
                    "content": [{"type": "text", "text": "Failed to resolve a default delivery address."}]
                }

        return await swiggy_food_client.call_tool("get_food_cart", {
            "addressId": address_id
        })

    async def update_cart(self, restaurant_id: str, items: List[Dict[str, Any]], address_id: Optional[str] = None, restaurant_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Adds/modifies items in the food cart.
        Items list schema: [{"menu_item_id": "...", "quantity": int}]
        """
        if not address_id:
            address_id = await address_service.get_default_address_id()
            if not address_id:
                return {
                    "is_error": True,
                    "content": [{"type": "text", "text": "Failed to resolve a default delivery address."}]
                }

        # Map list of items (support both item_id and menu_item_id mapping)
        cart_items = []
        for item in items:
            item_id = item.get("menu_item_id") or item.get("item_id")
            cart_items.append({
                "menu_item_id": item_id,
                "quantity": item.get("quantity")
            })

        args = {
            "restaurantId": restaurant_id,
            "cartItems": cart_items,
            "addressId": address_id
        }
        if restaurant_name:
            args["restaurantName"] = restaurant_name

        return await swiggy_food_client.call_tool("update_food_cart", args)

    async def clear_cart(self) -> Dict[str, Any]:
        """
        Removes all items from the food cart.
        """
        return await swiggy_food_client.call_tool("flush_food_cart", {})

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
                    "content": [{"type": "text", "text": "Failed to resolve a default delivery address."}]
                }

        return await swiggy_food_client.call_tool("place_food_order", {
            "addressId": address_id
        })

food_service = FoodService()
