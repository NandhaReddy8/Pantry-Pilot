import httpx
import logging
from typing import List, Dict, Any, Optional
from app.core.config import settings

logger = logging.getLogger("pantry_pilot.groq_client")

class GroqClient:
    def __init__(self, api_key: str = settings.GROQ_API_KEY):
        self.api_key = api_key
        self.base_url = "https://api.groq.com/openai/v1"
        self.timeout = 60.0

    def _get_headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        # Read settings dynamically in case key was updated in environment/settings
        api_key = self.api_key or settings.GROQ_API_KEY
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        else:
            logger.warning("No GROQ_API_KEY configured. Groq requests will fail.")
        return headers

    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: str = settings.PRIMARY_MODEL,
        json_mode: bool = False,
        temperature: float = 0.2
    ) -> str:
        """
        Chat completion using Groq Cloud API.
        """
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, json=payload, headers=self._get_headers())
                response.raise_for_status()
                data = response.json()
                return data.get("choices", [{}])[0].get("message", {}).get("content", "")
        except Exception as e:
            logger.error(f"Error during Groq chat completion: {e}")
            raise RuntimeError(f"Groq chat error: {str(e)}")

    async def vision_completion(
        self,
        prompt: str,
        base64_image: str,
        model: str = settings.VISION_MODEL,
        json_mode: bool = False
    ) -> str:
        """
        Processes vision request using Groq Cloud API.
        Image must be in base64 format (passed as a data URL).
        """
        url = f"{self.base_url}/chat/completions"
        
        # Ensure base64 string does not contain metadata prefix
        clean_base64 = base64_image
        if "," in base64_image:
            clean_base64 = base64_image.split(",")[1]

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{clean_base64}"
                        }
                    }
                ]
            }
        ]
        
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.1
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, json=payload, headers=self._get_headers())
                response.raise_for_status()
                data = response.json()
                return data.get("choices", [{}])[0].get("message", {}).get("content", "")
        except Exception as e:
            logger.error(f"Error during Groq vision completion: {e}")
            raise RuntimeError(f"Groq vision error: {str(e)}")

groq_client = GroqClient()
