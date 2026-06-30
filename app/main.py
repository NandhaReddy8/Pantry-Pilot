from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import os
from app.core.config import settings
from app.core.database import engine, Base
from app.api.endpoints import health, swiggy, receipt, orchestration, food, dineout, auth, pantry, agent, diet

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Household Grocery Intelligence System powered by Swiggy Instamart MCP",
    version="0.1.0"
)


# CORS configurations
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request/Response Logging Middleware
import time
from fastapi import Request
from starlette.concurrency import iterate_in_threadpool

@app.middleware("http")
async def log_request_response_middleware(request: Request, call_next):
    # Log incoming request body safely
    req_body = b""
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type or "text/" in content_type:
        req_body = await request.body()
        async def receive():
            return {"type": "http.request", "body": req_body, "more_body": False}
        request._receive = receive

    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time

    # Log outgoing response body safely
    res_body = b""
    res_content_type = response.headers.get("content-type", "")
    if "application/json" in res_content_type or "text/" in res_content_type:
        res_body_chunks = [chunk async for chunk in response.body_iterator]
        response.body_iterator = iterate_in_threadpool(iter(res_body_chunks))
        res_body = b"".join(res_body_chunks)

    # Print nicely formatted log to the terminal console
    print(f"\n=================== INCOMING REQUEST ===================")
    print(f"[{request.method}] {request.url.path}")
    if req_body:
        print(f"Payload: {req_body.decode('utf-8', errors='ignore')}")
    print(f"=================== OUTGOING RESPONSE ({response.status_code}) ===================")
    if res_body:
        print(f"Response: {res_body.decode('utf-8', errors='ignore')[:1500]}") # limit response print length
    print(f"Duration: {duration:.4f}s")
    print(f"========================================================\n")

    return response

# Include routers
app.include_router(health.router, prefix=settings.API_V1_STR, tags=["System Health"])
app.include_router(swiggy.router, prefix=settings.API_V1_STR, tags=["Swiggy Instamart Services"])
app.include_router(receipt.router, prefix=settings.API_V1_STR, tags=["Receipt Intelligence"])
app.include_router(orchestration.router, prefix=settings.API_V1_STR, tags=["Workflow Orchestration"])
app.include_router(food.router, prefix=settings.API_V1_STR + "/food", tags=["Swiggy Food Services"])
app.include_router(dineout.router, prefix=settings.API_V1_STR + "/dineout", tags=["Swiggy Dineout Services"])
app.include_router(pantry.router, prefix=settings.API_V1_STR, tags=["Pantry & History"])
app.include_router(agent.router, prefix=settings.API_V1_STR, tags=["Conversational Agent"])
app.include_router(diet.router, prefix=settings.API_V1_STR, tags=["Diet Assistant Agent"])
app.include_router(auth.router, tags=["Authentication"])

# Mount static files
os.makedirs("app/static", exist_ok=True)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

@app.get("/")
def read_root():
    return FileResponse("app/static/index.html")
