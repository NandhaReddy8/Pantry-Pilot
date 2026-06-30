from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
import logging
import re

router = APIRouter()
logger = logging.getLogger("pantry_pilot.api.auth")

@router.get("/callback")
async def oauth_callback(request: Request):
    """
    Captures the OAuth 2.1 redirect code or token from Swiggy's authentication portal
    and automatically writes it to the local .env configuration file.
    """
    params = dict(request.query_params)
    logger.info(f"OAuth Callback received with parameters: {params}")

    code = params.get("code")
    access_token = params.get("access_token")
    
    # Capture whichever authorization parameter is sent by the provider redirect
    token_to_save = access_token or code

    if token_to_save:
        try:
            env_path = ".env"
            with open(env_path, "r") as f:
                content = f.read()

            # Regex replace SWIGGY_ACCESS_TOKEN value
            new_content = re.sub(
                r"SWIGGY_ACCESS_TOKEN=.*",
                f"SWIGGY_ACCESS_TOKEN={token_to_save}",
                content
            )

            with open(env_path, "w") as f:
                f.write(new_content)

            logger.info("Successfully updated SWIGGY_ACCESS_TOKEN in .env file!")
            
            return HTMLResponse(content=f"""
                <html>
                    <body style="font-family: sans-serif; text-align: center; padding-top: 100px; background-color: #f7fafc;">
                        <h1 style="color: #2b6cb0;">Swiggy Auth Success!</h1>
                        <p style="color: #4a5568; font-size: 16px;">The access code/token has been captured and written to your local <code>.env</code> file automatically.</p>
                        <p style="font-size: 13px; color: #718096; background: #edf2f7; display: inline-block; padding: 10px; border-radius: 5px;">
                            Token: <code>{token_to_save[:12]}...{token_to_save[-12:]}</code>
                        </p>
                        <div style="margin-top: 20px;">
                            <button onclick="window.close()" style="background-color: #3182ce; color: white; padding: 10px 20px; border: none; border-radius: 5px; cursor: pointer; font-size: 14px;">Close Tab</button>
                        </div>
                    </body>
                </html>
            """)
        except Exception as e:
            logger.error(f"Failed to write token to .env: {e}")
            return HTMLResponse(content=f"<h1>Error Writing Token</h1><p>{str(e)}</p>")

    return HTMLResponse(content="""
        <html>
            <body style="font-family: sans-serif; text-align: center; padding-top: 100px;">
                <h1 style="color: #e53e3e;">Callback Failed</h1>
                <p>No valid authorization <code>code</code> or <code>access_token</code> was found in the redirect URL parameters.</p>
            </body>
        </html>
    """)
