import logging
import httpx
from typing import Dict, Any, List
from app.core.config import settings
import os
from app.services.auth_service import token_manager

logger = logging.getLogger("pantry_pilot.swiggy_mcp")

class SwiggyMCPClient:
    """
    Client for interacting with the Swiggy Instamart HTTP MCP Server.
    Uses direct HTTP POST requests with JSON-RPC 2.0 payloads, as required
    by the Swiggy HTTP MCP architecture.
    """
    
    def __init__(self, base_url: str = settings.SWIGGY_INSTAMART_MCP_URL):
        self.base_url = base_url
        self.timeout = 30.0

    def _get_headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream"
        }
        # Monitor expiration and retrieve active token
        status = token_manager.check_token_status()
        if not status["authorized"]:
            logger.warning(f"Swiggy Authentication Warning: {status['message']}")
            
        token = token_manager.get_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    async def list_available_tools(self) -> List[Any]:
        """
        Queries the Swiggy Instamart MCP server to list all registered tools.
        """
        payload = {
            "jsonrpc": "2.0",
            "method": "tools/list",
            "params": {},
            "id": 1
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.base_url,
                    json=payload,
                    headers=self._get_headers()
                )
                if response.status_code == 401:
                    raise RuntimeError("Unauthorized: Please set a valid 'SWIGGY_AUTH_TOKEN' in your .env file.")
                response.raise_for_status()
                data = response.json()
                
                if "error" in data:
                    raise RuntimeError(data["error"].get("message", "Unknown JSON-RPC error"))
                
                return data.get("result", {}).get("tools", [])
        except Exception as e:
            logger.error(f"Failed to list Swiggy MCP tools from {self.base_url}: {e}")
            raise RuntimeError(f"Swiggy MCP Connection Error: {str(e)}")

    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """
        Safely calls a specific tool on the Swiggy Instamart MCP server.
        """
        logger.info(f"Calling Swiggy MCP tool '{tool_name}' with arguments: {arguments}")
        payload = {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments
            },
            "id": 1
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.base_url,
                    json=payload,
                    headers=self._get_headers()
                )
                
                if response.status_code == 401:
                    return {
                        "is_error": True,
                        "content": [{
                            "type": "text", 
                            "text": "Authentication required. Please add a valid 'SWIGGY_AUTH_TOKEN' to your .env file."
                        }]
                    }
                
                response.raise_for_status()
                data = response.json()
                
                if "error" in data:
                    return {
                        "is_error": True,
                        "content": [{"type": "text", "text": data["error"].get("message", "JSON-RPC error")}]
                    }
                
                # Convert standard HTTP MCP tool result into local dictionary schema
                result = data.get("result", {})
                response_data = {
                    "is_error": result.get("isError", False),
                    "content": [],
                    "raw_result": result
                }
                
                for content_item in result.get("content", []):
                    if content_item.get("type") == "text":
                        response_data["content"].append({
                            "type": "text",
                            "text": content_item.get("text", "")
                        })
                    else:
                        response_data["content"].append({
                            "type": "other",
                            "data": str(content_item)
                        })
                return response_data
        except Exception as e:
            logger.error(f"Error executing Swiggy MCP tool '{tool_name}': {e}")
            return {
                "is_error": True,
                "content": [{"type": "text", "text": f"Execution error: {str(e)}"}]
            }

swiggy_im_client = SwiggyMCPClient(settings.SWIGGY_INSTAMART_MCP_URL)
swiggy_food_client = SwiggyMCPClient(settings.SWIGGY_FOOD_MCP_URL)
swiggy_dineout_client = SwiggyMCPClient(settings.SWIGGY_DINEOUT_MCP_URL)

# Alias for backwards compatibility with Instamart-only imports
swiggy_mcp_client = swiggy_im_client
