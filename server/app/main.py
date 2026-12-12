"""ClaimDesk backend entry point.

One FastAPI service shared by the customer app (:3000), the ops app (:3001)
and, from Level 2, the judges' check script. Run from server/ with:

    python -m uvicorn app.main:app --port 8000
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session

from app.core.config import settings
from app.db.session import get_engine
from app.routers import admin, claims, garages, health, policies
from app.services.seed import seed_if_empty


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create tables, then seed an empty database from DATA_DIR.

    Seeding is idempotent: a restart with existing data changes nothing, so
    live claim activity survives (verified in server/tests).
    """
    with Session(get_engine()) as session:
        seed_if_empty(session)
    yield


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
