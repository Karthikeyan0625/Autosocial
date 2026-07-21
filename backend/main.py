# ═══════════════════════════════════════════════════════════════
# backend/main.py
# ═══════════════════════════════════════════════════════════════
import logging
logging.basicConfig(level=logging.INFO)
logging.getLogger('apscheduler').setLevel(logging.DEBUG)
from contextlib import asynccontextmanager
import os

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.config import settings
from backend.database import Base, engine
from backend.routers import auth, posts, analytics, social_accounts, internal


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Try to create tables, but don't crash if DB is unavailable
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:
        import logging
        logger = logging.getLogger(__name__)
        logger.warning(f"Database initialization skipped (connection unavailable): {exc}")
    from backend.services.scheduler_service import start_scheduler, shutdown_scheduler
    start_scheduler()
    yield
    shutdown_scheduler()


app = FastAPI(
    title="AutoSocial AI API",
    description="AI-powered social media automation platform API",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"

# FIX: tags are declared inside each router's APIRouter() definition;
# do NOT pass tags= here again or they appear duplicated in the OpenAPI docs.
app.include_router(auth.router,            prefix=f"{API_PREFIX}/auth")
app.include_router(posts.router,           prefix=f"{API_PREFIX}/posts")
# analytics router declares its own prefix="/analytics" internally,
# so mounting at /api/v1 gives /api/v1/analytics/...
app.include_router(analytics.router,       prefix=f"{API_PREFIX}")
app.include_router(social_accounts.router, prefix=f"{API_PREFIX}")
app.include_router(internal.router,        prefix=f"{API_PREFIX}/internal")

os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/static/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")


@app.get("/")
async def root():
    return {
        "service": "AutoSocial AI",
        "version": "1.0.0",
        "status":  "running",
        "docs":    "/api/docs",
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "AutoSocial AI"}


if __name__ == "__main__":
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
