"""HTTP API for dashboard planning and generation.

  POST /v1/data-sources/{id}/dashboards/plan      { "request": "..." }  -> plan only
  POST /v1/data-sources/{id}/dashboards/generate   { "request": "...", "run": true }
        -> plan + a validated SQL query per widget (+ preview rows when run=true)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.application.dashboard_creator import DashboardError
from app.application.dashboard_editor import DashboardEditError
from app.application.planner import PlannerError
from app.application.runtime_renderer import DashboardNotFound
from app.config.container import Container, get_container
from app.domain.catalog import CHART_CATALOG, WidgetRequest

router = APIRouter(prefix="/v1", tags=["dashboards"])


def require_org(x_org_id: str | None = Header(default=None)) -> str:
    return x_org_id or "local"


class PlanRequest(BaseModel):
    request: str


class GenerateRequest(BaseModel):
    request: str
    run: bool = True


class CreateRequest(BaseModel):
    request: str
    title: str | None = None


class BlankRequest(BaseModel):
    title: str = "Untitled workspace"


class AiWidgetRequest(BaseModel):
    request: str
    chart_type: str | None = None


class DecisionWidgetRequest(BaseModel):
    goal: str


class RenameRequest(BaseModel):
    title: str


def _require_loaded(container: Container, org_id: str, ds_id: str):
    ds = container.records.get_data_source(org_id, ds_id)
    if ds is None or not ds.table:
        raise HTTPException(status_code=404, detail="Data source not loaded")
    return ds


@router.post("/data-sources/{ds_id}/dashboards/plan")
def plan(ds_id: str, body: PlanRequest, org_id: str = Depends(require_org),
         container: Container = Depends(get_container)) -> dict:
    _require_loaded(container, org_id, ds_id)
    try:
        return container.planner.plan(ds_id, body.request).model_dump(mode="json")
    except PlannerError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/data-sources/{ds_id}/dashboards/generate")
def generate(ds_id: str, body: GenerateRequest, org_id: str = Depends(require_org),
             container: Container = Depends(get_container)) -> dict:
    _require_loaded(container, org_id, ds_id)
    try:
        draft = container.dashboard_service.generate(ds_id, body.request, run=body.run)
    except PlannerError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return draft.model_dump(mode="json")


@router.post("/data-sources/{ds_id}/dashboards", status_code=201)
def create_dashboard(ds_id: str, body: CreateRequest, org_id: str = Depends(require_org),
                     container: Container = Depends(get_container)) -> dict:
    """AI path, run once: plan -> SQL per widget -> layout -> persist."""
    _require_loaded(container, org_id, ds_id)
    try:
        dash = container.dashboard_creator.create(org_id, ds_id, body.request, body.title)
    except (PlannerError, DashboardError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return dash.model_dump(mode="json")


@router.get("/dashboards")
def list_dashboards(org_id: str = Depends(require_org),
                    container: Container = Depends(get_container)) -> dict:
    return {"dashboards": container.runtime_renderer.list(org_id)}


@router.get("/dashboards/{dashboard_id}")
def open_dashboard(dashboard_id: str, org_id: str = Depends(require_org),
                   start: str | None = None, end: str | None = None,
                   container: Container = Depends(get_container)) -> dict:
    """Deterministic path: load metadata, replay saved SQL, return data. No AI.

    An optional ?start=&end= applies a global date filter to every widget whose
    dataset has a time column — the same widgets, re-scoped to the chosen range.
    """
    from app.application.date_filter import DateRange
    try:
        dr = DateRange(start, end)
        tcol = None
        if dr.active:
            dash = container.runtime_renderer._repo.get(org_id, dashboard_id)
            if dash is not None:
                from app.api.datasets import _time_column
                tcol = _time_column(container, dash.data_source_id)
        rendered = container.runtime_renderer.open(org_id, dashboard_id,
                                                   date_range=dr, time_column=tcol)
    except DashboardNotFound:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    return rendered.model_dump(mode="json")


@router.get("/widgets/catalog")
def widget_catalog() -> dict:
    """Predefined chart types and what each needs — drives the Add widget form."""
    return {"catalog": [e.model_dump(mode="json") for e in CHART_CATALOG]}


@router.post("/data-sources/{ds_id}/dashboards/blank", status_code=201)
def create_blank(ds_id: str, body: BlankRequest, org_id: str = Depends(require_org),
                 container: Container = Depends(get_container)) -> dict:
    _require_loaded(container, org_id, ds_id)
    dash = container.dashboard_editor.create_blank(org_id, ds_id, body.title)
    return container.runtime_renderer.open(org_id, dash.dashboard_id).model_dump(mode="json")


@router.post("/dashboards/{dashboard_id}/widgets")
def add_widget(dashboard_id: str, body: WidgetRequest, org_id: str = Depends(require_org),
               container: Container = Depends(get_container)) -> dict:
    """Add a widget from explicit config: build SQL, validate, append, re-save XML."""
    try:
        container.dashboard_editor.add_widget(org_id, dashboard_id, body)
    except DashboardEditError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return container.runtime_renderer.open(org_id, dashboard_id).model_dump(mode="json")


@router.post("/dashboards/{dashboard_id}/widgets/ai")
def add_ai_widget(dashboard_id: str, body: AiWidgetRequest, org_id: str = Depends(require_org),
                  container: Container = Depends(get_container)) -> dict:
    """Add a widget from natural language: SQL agent -> inferred chart type."""
    from app.domain.dashboard import ChartType
    ct = ChartType(body.chart_type) if body.chart_type else None
    try:
        container.dashboard_editor.add_ai_widget(org_id, dashboard_id, body.request, ct)
    except DashboardEditError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return container.runtime_renderer.open(org_id, dashboard_id).model_dump(mode="json")


@router.post("/dashboards/{dashboard_id}/widgets/decision")
def add_decision_widget(dashboard_id: str, body: DecisionWidgetRequest,
                        org_id: str = Depends(require_org),
                        container: Container = Depends(get_container)) -> dict:
    """Add a decision widget: gather supporting data, then recommend an action."""
    try:
        container.dashboard_editor.add_decision_widget(org_id, dashboard_id, body.goal)
    except DashboardEditError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return container.runtime_renderer.open(org_id, dashboard_id).model_dump(mode="json")


@router.patch("/dashboards/{dashboard_id}")
def rename_dashboard(dashboard_id: str, body: RenameRequest, org_id: str = Depends(require_org),
                     container: Container = Depends(get_container)) -> dict:
    try:
        container.dashboard_editor.rename(org_id, dashboard_id, body.title)
    except DashboardEditError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return container.runtime_renderer.open(org_id, dashboard_id).model_dump(mode="json")


@router.get("/dashboards/{dashboard_id}/widgets/{widget_id}/insight")
def widget_insight(dashboard_id: str, widget_id: str, org_id: str = Depends(require_org),
                   container: Container = Depends(get_container)) -> dict:
    """On-demand: run the widget's SQL and explain what its data shows."""
    dash = container.dashboard_repo.get(org_id, dashboard_id)
    if dash is None:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    widget = next((w for w in dash.widgets if w.id == widget_id), None)
    if widget is None:
        raise HTTPException(status_code=404, detail="Widget not found")
    result = container.warehouse.query(widget.sql)
    text = container.widget_insight.describe(widget.title, result.columns, result.rows)
    return {"insight": text}


@router.delete("/dashboards/{dashboard_id}")
def delete_dashboard(dashboard_id: str, org_id: str = Depends(require_org),
                     container: Container = Depends(get_container)) -> dict:
    container.dashboard_repo.delete(org_id, dashboard_id)
    return {"deleted": dashboard_id}


@router.delete("/dashboards/{dashboard_id}/widgets/{widget_id}")
def remove_widget(dashboard_id: str, widget_id: str, org_id: str = Depends(require_org),
                  container: Container = Depends(get_container)) -> dict:
    try:
        container.dashboard_editor.remove_widget(org_id, dashboard_id, widget_id)
    except DashboardEditError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return container.runtime_renderer.open(org_id, dashboard_id).model_dump(mode="json")


class LayoutRequest(BaseModel):
    positions: list[dict]   # [{id, x, y, w, h}, ...]


@router.patch("/dashboards/{dashboard_id}/layout")
def update_layout(dashboard_id: str, body: LayoutRequest, org_id: str = Depends(require_org),
                  container: Container = Depends(get_container)) -> dict:
    """Move/resize: persist the grid position for every widget in one call, so
    reopening the dashboard keeps the arrangement. No AI, no re-query."""
    try:
        container.dashboard_editor.update_layout(org_id, dashboard_id, body.positions)
    except DashboardEditError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return container.runtime_renderer.open(org_id, dashboard_id).model_dump(mode="json")
