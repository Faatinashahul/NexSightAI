"""HTTP API for schema understanding (the first AI-powered step).

  POST /v1/data-sources/{id}/understand   profile + infer semantics, save, return
  GET  /v1/data-sources/{id}/semantics     fetch stored semantic knowledge

Understanding is invoked explicitly (it costs an LLM call). Opening or previewing
a data source never triggers it — consistent with the runtime rule.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException

from app.config.container import Container, get_container

router = APIRouter(prefix="/v1", tags=["semantics"])


def require_org(x_org_id: str | None = Header(default=None)) -> str:
    return x_org_id or "local"


@router.post("/data-sources/{ds_id}/understand")
def understand(ds_id: str, org_id: str = Depends(require_org),
               container: Container = Depends(get_container)) -> dict:
    ds = container.records.get_data_source(org_id, ds_id)
    if ds is None or not ds.table:
        raise HTTPException(status_code=404, detail="Data source not loaded")
    knowledge = container.schema_service.understand(ds_id, ds.table)
    return knowledge.model_dump(mode="json")


@router.get("/data-sources/{ds_id}/semantics")
def get_semantics(ds_id: str, container: Container = Depends(get_container)) -> dict:
    obj = container.semantic_store.get_semantic(ds_id)
    if obj is None:
        raise HTTPException(status_code=404,
                            detail="No semantics yet — call /understand first")
    return obj
