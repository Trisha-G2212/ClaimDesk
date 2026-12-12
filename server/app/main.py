"""ClaimDesk backend entry point.

One FastAPI service shared by the customer app (:3000), the ops app (:3001)
and, from Level 2, the judges' check script. Run from server/ with:

    python -m uvicorn app.main:app --port 8000
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routers import health

app = FastAPI(
    title="ClaimDesk API",
    version="0.1.0",
    description="Shared backend for the ClaimDesk customer and operations apps.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
