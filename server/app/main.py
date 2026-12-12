"""ClaimDesk backend entry point.

One FastAPI service shared by the customer app (:3000), the ops app (:3001)
and, from Level 2, the judges' check script. Run from server/ with:

    python -m uvicorn app.main:app --port 8000
"""
from contextlib import asynccontextmanager
import asyncio
import logging
from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session

from app.core.config import settings
from app.db.session import get_engine
from app.routers import admin, agent, claims, garages, health, policies, summary
from app.services.seed import seed_if_empty
from app.services.sla import run_sla

logger = logging.getLogger("uvicorn.error")


async def _sla_scheduler() -> None:
    """B5 scheduled execution: the SAME deterministic run_sla the on-demand
    endpoint uses, driven by the wall clock on an interval. Exists only when
    SLA_SCHEDULER_ENABLED is set (config.py), so tests stay deterministic."""
    while True:
        await asyncio.sleep(settings.sla_scheduler_seconds)
        try:
            with Session(get_engine()) as session:
                actions = run_sla(
                    session, datetime.now().isoformat(timespec="seconds")
                )
            if actions:
                logger.info("SLA scheduler actions: %s", actions)
        except Exception:  # one bad run must not kill the loop
            logger.exception("SLA scheduler run failed")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create tables, then seed an empty database from DATA_DIR.

    Seeding is idempotent: a restart with existing data changes nothing, so
    live claim activity survives (verified in server/tests).
    """
    with Session(get_engine()) as session:
        seed_if_empty(session)
    scheduler = asyncio.create_task(_sla_scheduler()) if settings.sla_scheduler_enabled else None
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.cancel()


app = FastAPI(
    title="ClaimDesk API",
    version="0.1.0",
    description="Shared backend for the ClaimDesk customer and operations apps.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(admin.router)
app.include_router(policies.router)
app.include_router(garages.router)
app.include_router(claims.router)
app.include_router(summary.router)
app.include_router(agent.router)
