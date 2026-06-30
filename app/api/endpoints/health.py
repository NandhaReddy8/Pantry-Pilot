from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from qdrant_client import QdrantClient
import httpx
from app.core.database import get_db
from app.core.redis_client import get_redis_client
from app.core.config import settings

router = APIRouter()

@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    health_status = {
        "status": "healthy",
        "services": {
            "postgres": "unknown",
            "redis": "unknown",
            "qdrant": "unknown",
            "ollama": "unknown"
        }
    }
    
    # 1. Test PostgreSQL
    try:
        db.execute(text("SELECT 1"))
        health_status["services"]["postgres"] = "connected"
    except Exception as e:
        health_status["status"] = "unhealthy"
        health_status["services"]["postgres"] = f"error: {str(e)}"
        
    # 2. Test Redis
    try:
        r = get_redis_client()
        r.ping()
        health_status["services"]["redis"] = "connected"
    except Exception as e:
        health_status["status"] = "unhealthy"
        health_status["services"]["redis"] = f"error: {str(e)}"
        
    # 3. Test Qdrant
    try:
        q_client = QdrantClient(host=settings.QDRANT_HOST, port=settings.QDRANT_PORT)
        # Try getting collections to test connectivity
        q_client.get_collections()
        health_status["services"]["qdrant"] = "connected"
    except Exception as e:
        health_status["status"] = "unhealthy"
        health_status["services"]["qdrant"] = f"error: {str(e)}"
        
    # 4. Test Ollama
    try:
        response = httpx.get(f"{settings.OLLAMA_HOST}/api/tags", timeout=2.0)
        if response.status_code == 200:
            health_status["services"]["ollama"] = "connected"
        else:
            health_status["services"]["ollama"] = f"unhealthy status: {response.status_code}"
    except Exception as e:
        # Note: Ollama on host is optional to run, so don't fail overall health status just because Ollama isn't started yet
        health_status["services"]["ollama"] = f"not responding: {str(e)}"

    return health_status
