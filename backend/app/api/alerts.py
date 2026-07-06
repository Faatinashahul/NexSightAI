"""Alerts API.

  POST   /v1/alerts                  create a rule (threshold OR natural language)
  GET    /v1/alerts                  list rules (optionally ?dashboard_id=)
  DELETE /v1/alerts/{id}             remove a rule
  GET    /v1/alerts/status           evaluate rules now (optionally ?dataset_id=&dashboard_id=)

A rule is either a simple threshold (agg/column/op/threshold) or a natural-
language condition ("alert me if noise complaints spike vs last month") — the
latter is turned into a validated boolean query ONCE at creation time via the
same SQL agent used for Ask, so a bad description fails fast with a clear
reason instead of silently failing every time it's evaluated later.

Evaluation itself makes no LLM call either way — no LLM — so the "Recent
Alerts" rail is always live regardless of model quota.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.application.alert_criteria import AlertCriteriaError
from app.config.container import Container, get_container
from app.domain.alert import Agg, Alert, Op

router = APIRouter(prefix="/v1", tags=["alerts"])


def require_org(x_org_id: str | None = Header(default=None)) -> str:
    return x_org_id or "local"


class CreateAlert(BaseModel):
    dataset_id: str
    name: str
    dashboard_id: str | None = None    # None = dataset-wide (shown in AI Assistant)
    agg: Agg = "count"
    column: str | None = None
    op: Op = ">"
    threshold: float = 0.0
    metric_sql: str | None = None
    widget_title: str | None = None
    description: str | None = None     # natural-language condition, e.g.
                                       # "alert me if noise complaints spike vs last month"


@router.post("/alerts")
def create_alert(body: CreateAlert, org_id: str = Depends(require_org),
                 container: Container = Depends(get_container)) -> dict:
    generated_sql = None
    if body.description and not body.metric_sql:
        try:
            generated_sql = container.alert_criteria.build(body.dataset_id, body.description)
        except AlertCriteriaError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    alert = Alert(org_id=org_id, generated_sql=generated_sql, **body.model_dump())
    container.alert_repo.save(alert)
    return alert.model_dump(mode="json")


@router.get("/alerts")
def list_alerts(dashboard_id: str | None = None, org_id: str = Depends(require_org),
                container: Container = Depends(get_container)) -> list[dict]:
    alerts = container.alert_repo.list(org_id)
    if dashboard_id:
        alerts = [a for a in alerts if a.dashboard_id == dashboard_id]
    return [a.model_dump(mode="json") for a in alerts]


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: str, org_id: str = Depends(require_org),
                 container: Container = Depends(get_container)) -> dict:
    container.alert_repo.delete(org_id, alert_id)
    return {"deleted": alert_id}


@router.get("/alerts/status")
def alert_status(dataset_id: str | None = None, dashboard_id: str | None = None,
                 org_id: str = Depends(require_org),
                 container: Container = Depends(get_container)) -> dict:
    statuses = container.alert_agent.evaluate(org_id, dataset_id, dashboard_id)
    return {
        "triggered": sum(1 for s in statuses if s.triggered),
        "alerts": [{"id": s.alert.id, "name": s.alert.name, "dataset_id": s.alert.dataset_id,
                    "dashboard_id": s.alert.dashboard_id,
                    "value": s.value, "triggered": s.triggered, "message": s.message,
                    "op": s.alert.op, "threshold": s.alert.threshold,
                    "widget_title": s.alert.widget_title,
                    "description": s.alert.description} for s in statuses],
    }
