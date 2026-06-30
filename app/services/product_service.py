from typing import Dict, Any, List, Optional
from app.services.swiggy_mcp import swiggy_mcp_client
from app.services.address_service import address_service

class ProductService:
    async def search_products(self, query: str, limit: int = 10, address_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Searches for products by name, category, or brand.
        """
        if not address_id:
            address_id = await address_service.get_default_address_id()
            if not address_id:
                return {
                    "is_error": True,
                    "content": [{"type": "text", "text": "Failed to resolve a default delivery address. Please configure an address first."}]
                }

        return await swiggy_mcp_client.call_tool("search_products", {
            "query": query,
            "limit": limit,
            "addressId": address_id
        })

    async def get_go_to_items(self, address_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Retrieves user's frequent or favorite items.
        """
        if not address_id:
            address_id = await address_service.get_default_address_id()
            if not address_id:
                return {
                    "is_error": True,
                    "content": [{"type": "text", "text": "Failed to resolve a default delivery address. Please configure an address first."}]
                }

        return await swiggy_mcp_client.call_tool("your_go_to_items", {
            "addressId": address_id
        })

product_service = ProductService()
