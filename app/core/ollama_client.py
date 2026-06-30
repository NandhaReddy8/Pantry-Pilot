import httpx
import logging
from typing import List, Optional
from app.core.config import settings

logger = logging.getLogger("pantry_pilot.ollama_client")


class OllamaClient:
    def __init__(self, base_url: str = settings.OLLAMA_HOST):
        self.base_url = base_url
        self.timeout = 10.0
        self._available: Optional[bool] = None

    async def is_available(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                self._available = response.status_code == 200
        except Exception:
            self._available = False
        return self._available

    async def get_embedding(self, text: str, model: str = settings.EMBEDDING_MODEL) -> Optional[List[float]]:
        if not await self.is_available():
            return None

        url = f"{self.base_url}/api/embeddings"
        payload = {"model": model, "prompt": text}

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                return data.get("embedding", [])
        except Exception as e:
            logger.error(f"Ollama embedding failed: {e}")
            self._available = False
            return None


ollama_client = OllamaClient()
