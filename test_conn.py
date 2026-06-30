import sys
from qdrant_client import QdrantClient
import redis
from sqlalchemy import create_engine, text

def test_connections():
    print("Testing connections...")
    
    # 1. Postgres
    try:
        engine = create_engine("postgresql://pantry_user:pantry_password@localhost:5432/pantry_pilot")
        with engine.connect() as conn:
            res = conn.execute(text("SELECT 1")).fetchone()
            print(f"[Postgres] Success: {res}")
    except Exception as e:
        print(f"[Postgres] Failed: {e}")
        
    # 2. Redis
    try:
        r = redis.Redis(host="localhost", port=6379, decode_responses=True)
        print(f"[Redis] Success: ping -> {r.ping()}")
    except Exception as e:
        print(f"[Redis] Failed: {e}")
        
    # 3. Qdrant
    try:
        q = QdrantClient(host="localhost", port=6333)
        print(f"[Qdrant] Success: collections -> {q.get_collections()}")
    except Exception as e:
        print(f"[Qdrant] Failed: {e}")

if __name__ == "__main__":
    test_connections()
