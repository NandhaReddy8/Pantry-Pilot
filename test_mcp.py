import asyncio
import os
import httpx
from dotenv import load_dotenv

load_dotenv()

async def main():
    url = os.getenv("SWIGGY_INSTAMART_MCP_URL", "https://mcp.swiggy.com/im")
    token = os.getenv("SWIGGY_ACCESS_TOKEN")
    
    print(f"Connecting to Swiggy HTTP MCP Server at: {url}")
    print(f"Auth Token configured: {'Yes (ends with ' + token[-6:] + ')' if token else 'No'}")
    
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream"
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
        
    payload = {
        "jsonrpc": "2.0",
        "method": "tools/list",
        "params": {},
        "id": 1
    }
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            print(f"Response status code: {response.status_code}")
            data = response.json()
            if "error" in data:
                print(f"Server returned error: {data['error']}")
            else:
                tools = data.get("result", {}).get("tools", [])
                print(f"Success! Found {len(tools)} tools:")
                for tool in tools:
                    print(f"- {tool['name']}: {tool.get('description', '')[:60]}...")
    except Exception as e:
        print(f"HTTP request failed: {e}")

if __name__ == "__main__":
    asyncio.run(main())
