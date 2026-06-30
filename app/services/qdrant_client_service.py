import logging
from typing import List, Dict, Any
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams, PointStruct
from app.core.config import settings
from app.core.ollama_client import ollama_client

logger = logging.getLogger("pantry_pilot.qdrant_service")


class QdrantClientService:
    def __init__(self):
        self.collection_name = "instamart_skus"
        self.vector_size = 768
        try:
            self.client = QdrantClient(host=settings.QDRANT_HOST, port=settings.QDRANT_PORT)
            self._ensure_collection()
            self._available = True
        except Exception as e:
            logger.warning(f"Qdrant not available: {e}")
            self.client = None
            self._available = False

    def _ensure_collection(self):
        try:
            collections = self.client.get_collections().collections
            collection_names = [col.name for col in collections]
            if self.collection_name not in collection_names:
                logger.info(f"Creating Qdrant collection: {self.collection_name}")
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(size=self.vector_size, distance=Distance.COSINE)
                )
        except Exception as e:
            logger.error(f"Error ensuring Qdrant collection: {e}")

    async def upsert_product(self, product_id: str, name: str, metadata: Dict[str, Any]):
        if not self._available:
            return

        embedding = await ollama_client.get_embedding(name)
        if embedding is None:
            return

        try:
            self.client.upsert(
                collection_name=self.collection_name,
                points=[
                    PointStruct(
                        id=self._generate_numeric_id(product_id),
                        vector=embedding,
                        payload={"product_id": product_id, "name": name, **metadata}
                    )
                ]
            )
        except Exception as e:
            logger.error(f"Qdrant upsert failed for {product_id}: {e}")

    async def search_similar_products(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        if not self._available:
            return []

        embedding = await ollama_client.get_embedding(query)
        if embedding is None:
            return []

        try:
            search_result = self.client.query_points(
                collection_name=self.collection_name,
                query=embedding,
                limit=limit
            )
            return [
                {
                    "product_id": hit.payload.get("product_id"),
                    "name": hit.payload.get("name"),
                    "score": hit.score,
                    "payload": hit.payload
                }
                for hit in search_result.points
            ]
        except Exception as e:
            logger.error(f"Qdrant search failed for '{query}': {e}")
            return []

    def _generate_numeric_id(self, string_id: str) -> int:
        import hashlib
        return int(hashlib.md5(string_id.encode()).hexdigest()[:15], 16)


qdrant_service = QdrantClientService()
