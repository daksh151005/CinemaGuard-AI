"""
CinemaGuard AI — FastAPI entrypoint.

Startup order follows spec section 65: config -> DB -> hardware/AI init
(added in later phases) -> API up. Phase 1 only wires config, DB, logging,
and auth — everything else raises 501 / is intentionally absent until its
own phase, rather than being faked.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, cameras
from app.core.config import get_settings
from app.core.logging_config import get_logger, setup_logging
from app.db.database import init_db
from app.services.camera_service import camera_service

settings = get_settings()
setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("=" * 60)
    logger.info("CinemaGuard AI starting up | env=%s | demo_mode=%s", settings.app_env, settings.demo_mode)
    init_db()
    logger.info("Database initialized (%s)", settings.database_url)
    logger.info("Phase 2 active: auth + cameras. AI/decision/seat/alerts land in later phases.")
    logger.info("=" * 60)
    yield
    logger.info("CinemaGuard AI shutting down")
    camera_service.stop_all()
    logger.info("All active cameras released")


app = FastAPI(
    title="CinemaGuard AI",
    description="Real-Time Edge AI Anti-Piracy Surveillance System for Movie Theatres",
    version="0.1.0-phase1",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(cameras.router)


@app.get("/api/system/status", tags=["system"])
def system_status():
    """Minimal honest status endpoint — expanded in the System Health phase."""
    return {
        "app": "CinemaGuard AI",
        "phase": "Phase 2 — Camera Capture",
        "mode": "DEMO MODE" if settings.demo_mode else "REAL MODE",
        "database": "connected",
    }
