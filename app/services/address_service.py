from typing import Dict, Any, Optional
from app.services.swiggy_mcp import swiggy_mcp_client

class AddressService:
    async def get_addresses(self) -> Dict[str, Any]:
        """
        Retrieves user saved delivery addresses.
        """
        return await swiggy_mcp_client.call_tool("get_addresses", {})

    async def get_default_address_id(self) -> Optional[str]:
        """
        Retrieves the first available saved address ID as a default fallback.
        """
        try:
            res = await self.get_addresses()
            if not res.get("is_error"):
                raw = res.get("raw_result", {})
                struct_data = raw.get("structuredContent", {})
                addresses = struct_data.get("addresses", [])
                if addresses:
                    return addresses[0].get("id")
        except Exception:
            pass
        return None

address_service = AddressService()
