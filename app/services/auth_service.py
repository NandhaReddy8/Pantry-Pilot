import time
import logging
from typing import Optional, Dict, Any
from app.core.config import settings

logger = logging.getLogger("pantry_pilot.auth_service")

class SwiggyTokenManager:
    """
    Manages Swiggy OAuth 2.1 Access Tokens, PKCE validation states,
    and handles proactive expiration monitoring.
    """
    def __init__(self):
        self.expiry_threshold_seconds = 300  # Proactively flag expiry 5 minutes before

    def get_token(self) -> Optional[str]:
        """
        Retrieves the active access token from configuration settings.
        """
        if not settings.SWIGGY_ACCESS_TOKEN:
            logger.warning("No SWIGGY_ACCESS_TOKEN configured in the environment (.env).")
            return None
        return settings.SWIGGY_ACCESS_TOKEN

    def get_expires_at(self) -> int:
        """
        Returns the epoch timestamp when the current token expires.
        """
        return settings.SWIGGY_ACCESS_TOKEN_EXPIRES_AT

    def is_expired(self) -> bool:
        """
        Checks if the token has expired or is nearing expiration.
        """
        token = self.get_token()
        if not token:
            return True
            
        expires_at = self.get_expires_at()
        if expires_at == 0:
            # If no expiry is configured, treat as a persistent dev token
            return False
            
        current_time = int(time.time())
        return (expires_at - current_time) < self.expiry_threshold_seconds

    def check_token_status(self) -> Dict[str, Any]:
        """
        Evaluates the current authorization token status and returns diagnostic metadata.
        """
        token = self.get_token()
        if not token:
            return {
                "authorized": False,
                "status": "MISSING_TOKEN",
                "message": "Authentication required. Please set SWIGGY_ACCESS_TOKEN in .env"
            }
            
        if self.is_expired():
            expires_at = self.get_expires_at()
            remaining = expires_at - int(time.time())
            return {
                "authorized": False,
                "status": "EXPIRED_TOKEN",
                "message": f"Token expired or expiring soon (Expires at: {expires_at}, Remaining: {remaining}s). Re-auth required."
            }
            
        return {
            "authorized": True,
            "status": "VALID_TOKEN",
            "message": "Swiggy account access token is active and valid."
        }

token_manager = SwiggyTokenManager()
