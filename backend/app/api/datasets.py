"""HTTP API for datasets (source or group), groups, and the assistant.

A dataset id is either a data_source id or a group id; these endpoints accept
both, so the frontend can treat them uniformly.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.application.assistant import AssistantError
from app.application.dashboard_creator import DashboardError
from app.application.dataset_service import DatasetError
from app.application.planner import PlannerError
from app.config.container import Container, get_container

router = APIRouter(prefix="/v1", tags=["datasets"])


def require_org(x_org_id: str | None = Header(default=None)) -> str:
    return x_org_id or "local"


class CreateGroupRequest(BaseModel):
    name: str
    member_ids: list[str]


class CreateRequest(BaseModel):
    request: str
    title: str | None = None


class BlankRequest(BaseModel):
    title: str = "Untitled workspace"


class AskRequest(BaseModel):
    question: str
    start: str | None = None
    end: str | None = None


def _time_column(container: Container, dataset_id: str) -> str | None:
    """First column with the 'time' role, used for the global date filter."""
    sem = container.dataset_service.get_semantics(dataset_id)
    if not sem:
        return None
    for t in sem.get("tables", []):
        for c in t.get("columns", []):
            if c.get("role") == "time":
                return c["name"]
    return None


def _resolve(container: Container, org_id: str, dataset_id: str):
    resolved = container.dataset_service.resolve(org_id, dataset_id)
    if resolved is None or not resolved.tables:
        raise HTTPException(status_code=404, detail="Dataset not found or not loaded")
    return resolved


# --- groups ---

@router.post("/groups", status_code=201)
def create_group(body: CreateGroupRequest, org_id: str = Depends(require_org),
                 container: Container = Depends(get_container)) -> dict:
    try:
        group = container.dataset_service.create_group(org_id, body.name, body.member_ids)
    except DatasetError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return group.model_dump(mode="json")


@router.get("/groups")
def list_groups(org_id: str = Depends(require_org),
                container: Container = Depends(get_container)) -> dict:
    return {"groups": container.group_repo.list(org_id)}


# --- datasets (source or group) ---

@router.get("/datasets")
def list_datasets(org_id: str = Depends(require_org),
                  container: Container = Depends(get_container)) -> dict:
    return {"datasets": container.dataset_service.list_datasets(org_id)}


@router.delete("/datasets/{dataset_id}")
def delete_dataset(dataset_id: str, org_id: str = Depends(require_org),
                   container: Container = Depends(get_container)) -> dict:
    container.dataset_service.delete(org_id, dataset_id)
    return {"deleted": dataset_id}


@router.get("/datasets/{dataset_id}/tables")
def dataset_tables(dataset_id: str, org_id: str = Depends(require_org),
                   container: Container = Depends(get_container)) -> dict:
    resolved = _resolve(container, org_id, dataset_id)
    return resolved.model_dump(mode="json")


@router.post("/datasets/{dataset_id}/understand")
def understand(dataset_id: str, org_id: str = Depends(require_org),
               container: Container = Depends(get_container)) -> dict:
    _resolve(container, org_id, dataset_id)
    try:
        knowledge = container.dataset_service.understand(org_id, dataset_id)
    except DatasetError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return knowledge.model_dump(mode="json")


@router.get("/datasets/{dataset_id}/semantics")
def get_semantics(dataset_id: str, container: Container = Depends(get_container)) -> dict:
    semantics = container.dataset_service.get_semantics(dataset_id)
    if semantics is None:
        raise HTTPException(status_code=404, detail="No semantics yet — call /understand first")
    return semantics


@router.post("/datasets/{dataset_id}/dashboards", status_code=201)
def create_dashboard(dataset_id: str, body: CreateRequest, org_id: str = Depends(require_org),
                     container: Container = Depends(get_container)) -> dict:
    _resolve(container, org_id, dataset_id)
    try:
        dash = container.dashboard_creator.create(org_id, dataset_id, body.request, body.title)
    except (PlannerError, DashboardError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return dash.model_dump(mode="json")


@router.post("/datasets/{dataset_id}/dashboards/blank", status_code=201)
def create_blank(dataset_id: str, body: BlankRequest, org_id: str = Depends(require_org),
                 container: Container = Depends(get_container)) -> dict:
    _resolve(container, org_id, dataset_id)
    dash = container.dashboard_editor.create_blank(org_id, dataset_id, body.title)
    return container.runtime_renderer.open(org_id, dash.dashboard_id).model_dump(mode="json")


@router.post("/datasets/{dataset_id}/ask")
def ask(dataset_id: str, body: AskRequest, org_id: str = Depends(require_org),
        container: Container = Depends(get_container)) -> dict:
    _resolve(container, org_id, dataset_id)
    from app.application.date_filter import DateRange
    dr = DateRange(body.start, body.end)
    tcol = _time_column(container, dataset_id) if dr.active else None
    try:
        return container.assistant.ask(dataset_id, body.question,
                                       date_range=dr, time_column=tcol).model_dump(mode="json")
    except AssistantError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
