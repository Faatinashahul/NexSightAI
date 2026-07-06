"""FastAPI application entrypoint.

Run locally:  uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.dashboards import router as dashboards_router
from app.api.datasets import router as datasets_router
from app.api.alerts import router as alerts_router
from app.api.analysis import router as analysis_router
from app.api.ingestion import router as ingestion_router
from app.api.semantics import router as semantics_router
from app.api.sql import router as sql_router
from app.config.container import get_container

app = FastAPI(title="DIOS — Decision Intelligence Platform", version="0.1.0")

# Allow the local Next.js dev server to call the API directly (the frontend also
# proxies through /api, so this is belt-and-suspenders for local development).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(ingestion_router)
app.include_router(semantics_router)
app.include_router(sql_router)
app.include_router(dashboards_router)
app.include_router(datasets_router)
app.include_router(analysis_router)
app.include_router(alerts_router)


@app.get("/healthz")
def healthz() -> dict:
    env = get_container().settings.env
    return {"status": "ok", "env": env}
