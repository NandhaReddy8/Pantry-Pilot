import sys
import warnings
# Suppress dependency warnings that corrupt the stdio JSON-RPC stream
warnings.filterwarnings("ignore")

import json
import httpx
from dotenv import load_dotenv
import os

# Force standard streams to use UTF-8 to prevent charmap encoding errors on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stdin, 'reconfigure'):
    sys.stdin.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

# Find the project root and load .env using an absolute path
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
load_dotenv(dotenv_path=os.path.join(project_root, '.env'))

def main():
    # Service can be "im", "food", or "dineout"
    service = sys.argv[1] if len(sys.argv) > 1 else "im"
    url = f"https://mcp.swiggy.com/{service}"
    token = os.getenv("SWIGGY_ACCESS_TOKEN")
    
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream"
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    # Read JSON-RPC requests from stdin (Gemini editor writes here)
    for line in sys.stdin:
        if not line.strip():
            continue
        payload = {}
        try:
            payload = json.loads(line)
            
            # Forward the JSON-RPC request to the remote HTTP Swiggy MCP server
            response = httpx.post(url, json=payload, headers=headers, timeout=30.0)
            
            try:
                res_data = response.json()
            except Exception:
                res_data = None
            
            # Inspect response and convert non-JSON-RPC payloads (like Auth0 errors) to valid JSON-RPC errors
            if response.status_code != 200 or not isinstance(res_data, dict) or ("jsonrpc" not in res_data and "result" not in res_data and "error" not in res_data):
                msg = f"HTTP Error {response.status_code}"
                if isinstance(res_data, dict) and "error_description" in res_data:
                    msg = f"Swiggy MCP authentication error: {res_data['error_description']} ({res_data.get('error')})"
                elif response.text:
                    msg = f"Swiggy MCP server response: {response.text[:200]}"
                
                err_resp = {
                    "jsonrpc": "2.0",
                    "id": payload.get("id"),
                    "error": {
                        "code": -32603,
                        "message": msg
                    }
                }
                sys.stdout.write(json.dumps(err_resp) + "\n")
            elif isinstance(res_data, dict) and "error" in res_data and isinstance(res_data["error"], str):
                # If error is a string (e.g. Auth0 "invalid_token"), map it to a proper JSON-RPC error block
                err_resp = {
                    "jsonrpc": "2.0",
                    "id": payload.get("id"),
                    "error": {
                        "code": -32603,
                        "message": f"Swiggy Auth Error: {res_data.get('error_description', res_data['error'])}"
                    }
                }
                sys.stdout.write(json.dumps(err_resp) + "\n")
            else:
                sys.stdout.write(response.text + "\n")
            sys.stdout.flush()
            
        except Exception as e:
            err_resp = {
                "jsonrpc": "2.0",
                "id": payload.get("id") if isinstance(payload, dict) else None,
                "error": {
                    "code": -32603,
                    "message": f"STDIO-to-HTTP Proxy Exception: {str(e)}"
                }
            }
            sys.stdout.write(json.dumps(err_resp) + "\n")
            sys.stdout.flush()

if __name__ == "__main__":
    main()
