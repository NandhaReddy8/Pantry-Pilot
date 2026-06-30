"""
Swiggy MCP token grabber.
Opens Swiggy OAuth in the browser, catches the callback locally,
exchanges the code SERVER-SIDE (avoids CORS), writes token to .env
"""
import base64, hashlib, http.server, json, os, re, secrets, threading
import urllib.parse, urllib.request, webbrowser
import time
from pathlib import Path

PORT      = 8080                                    # local callback port (registered via DCR)
REDIRECT  = f"http://localhost:{PORT}/callback"
AUTH_URL  = "https://mcp.swiggy.com/auth/authorize"   # confirmed from /.well-known discovery
TOKEN_URL = "https://mcp.swiggy.com/auth/token"       # confirmed from /.well-known discovery
CLIENT_ID = "swiggy-mcp"                              # Swiggy always returns this same client_id
SCOPE     = "mcp:tools mcp:resources mcp:prompts"
ENV_FILE  = Path(__file__).parent / ".env"

# ── PKCE ──────────────────────────────────────────────────────────────────────
verifier  = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
challenge = base64.urlsafe_b64encode(
    hashlib.sha256(verifier.encode()).digest()
).rstrip(b"=").decode()
state = secrets.token_urlsafe(12)

# ── one-shot callback server ───────────────────────────────────────────────────
result = {}

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if "/callback" in self.path:
            result.update(dict(urllib.parse.parse_qsl(
                urllib.parse.urlparse(self.path).query
            )))
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<h2>Login OK - you can close this tab.</h2>")
            threading.Thread(target=self.server.shutdown, daemon=True).start()

srv = http.server.HTTPServer(("localhost", PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

# ── open browser ──────────────────────────────────────────────────────────────
params = urllib.parse.urlencode({
    "response_type":         "code",
    "client_id":             CLIENT_ID,
    "redirect_uri":          REDIRECT,
    "scope":                 SCOPE,
    "code_challenge":        challenge,
    "code_challenge_method": "S256",
    "state":                 state,
})
print(f"Opening browser for Swiggy login...")
webbrowser.open(f"{AUTH_URL}?{params}")
print(f"Waiting for callback on http://localhost:{PORT}/callback ...")
deadline = time.time() + 120
while not result and time.time() < deadline:
    time.sleep(0.5)

if not result:
    print("Timed out. Re-run the script.")
    exit(1)

code = result.get("code")
if not code:
    print(f"Error from server: {result}")
    exit(1)

print(f"Got code. Exchanging server-side (no CORS issues)...")

# ── server-side token exchange ─────────────────────────────────────────────────
body = urllib.parse.urlencode({
    "grant_type":    "authorization_code",
    "code":          code,
    "redirect_uri":  REDIRECT,
    "code_verifier": verifier,
    "client_id":     CLIENT_ID,
}).encode()

req = urllib.request.Request(TOKEN_URL, data=body, headers={
    "Content-Type": "application/x-www-form-urlencoded",
    "Accept":       "application/json",
})
try:
    with urllib.request.urlopen(req, timeout=15) as r:
        token_data = json.loads(r.read())
except urllib.error.HTTPError as e:
    err = e.read().decode()
    print(f"Token exchange failed {e.code}: {err}")
    exit(1)

access_token = token_data.get("access_token", "")
expires_in   = int(token_data.get("expires_in", 0))
expires_at   = int(time.time()) + expires_in if expires_in else 0

if not access_token:
    print(f"No access_token in response: {token_data}")
    exit(1)

print(f"Token: {access_token[:20]}...  expires_in={expires_in}s")

# ── write to .env ─────────────────────────────────────────────────────────────
content = ENV_FILE.read_text(encoding="utf-8-sig") if ENV_FILE.exists() else ""
content = re.sub(r"(?m)^SWIGGY_ACCESS_TOKEN=.*$",
                 f"SWIGGY_ACCESS_TOKEN={access_token}", content)
if "SWIGGY_ACCESS_TOKEN=" not in content:
    content += f"\nSWIGGY_ACCESS_TOKEN={access_token}"
content = re.sub(r"(?m)^SWIGGY_ACCESS_TOKEN_EXPIRES_AT=.*$",
                 f"SWIGGY_ACCESS_TOKEN_EXPIRES_AT={expires_at}", content)
if "SWIGGY_ACCESS_TOKEN_EXPIRES_AT=" not in content:
    content += f"\nSWIGGY_ACCESS_TOKEN_EXPIRES_AT={expires_at}"
ENV_FILE.write_text(content, encoding="utf-8")
print(f"Written to .env")

# ── verify ────────────────────────────────────────────────────────────────────
payload = json.dumps({"jsonrpc":"2.0","method":"tools/list","params":{},"id":1}).encode()
req2 = urllib.request.Request("https://mcp.swiggy.com/im", data=payload, headers={
    "Content-Type":  "application/json",
    "Accept":        "application/json, text/event-stream",
    "Authorization": f"Bearer {access_token}",
})
try:
    with urllib.request.urlopen(req2, timeout=10) as r:
        tools = json.loads(r.read()).get("result", {}).get("tools", [])
        print(f"Connected! {len(tools)} tools: {[t['name'] for t in tools]}")
except Exception as e:
    print(f"Verify failed: {e} — token still written, run test_mcp.py")
