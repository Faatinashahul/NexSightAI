"""Analytics agents over a result set.

  POST /v1/analyze/anomalies   flag unusual points in a series
  POST /v1/analyze/forecast    project a series N periods forward

Both take the rows the caller already has (from Ask or a widget), so they add no
extra query cost and no LLM call — they always work, quota or not.
"""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel

from app.application.anomaly import find_anomalies
from app.application.forecast import forecast
from app.config.container import Container, get_container

router = APIRouter(prefix="/v1", tags=["analysis"])


def require_org(x_org_id: str | None = Header(default=None)) -> str:
    return x_org_id or "local"


class SeriesRequest(BaseModel):
    columns: list[str]
    rows: list[dict]
    value_column: str | None = None
    label_column: str | None = None


class ForecastRequest(SeriesRequest):
    periods: int = 3


def _pick_columns(body: SeriesRequest) -> tuple[str, str | None]:
    """Default value = last numeric-ish column, label = first column."""
    value = body.value_column
    if not value and body.rows:
        for c in reversed(body.columns):
            v = body.rows[0].get(c)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                value = c
                break
    value = value or (body.columns[-1] if body.columns else "value")
    label = body.label_column or (body.columns[0] if body.columns else None)
    return value, label


class RootCauseRequest(BaseModel):
    columns: list[str]
    rows: list[dict]
    value_column: str | None = None
    label_column: str | None = None
    dataset_id: str | None = None      # if set, search sibling tables for a driver
    org_id: str | None = None


@router.post("/analyze/anomalies")
def analyze_anomalies(body: SeriesRequest) -> dict:
    value, label = _pick_columns(body)
    report = find_anomalies(body.rows, value, label)
    return {
        "value_column": report.value_column, "baseline": report.baseline,
        "found": report.found, "summary": report.summary,
        "anomalies": [asdict(a) for a in report.anomalies],
    }


@router.post("/analyze/forecast")
def analyze_forecast(body: ForecastRequest) -> dict:
    value, label = _pick_columns(body)
    res = forecast(body.rows, value, label or "", max(1, min(body.periods, 24)))
    return {
        "value_column": res.value_column, "method": res.method, "slope": res.slope,
        "summary": res.summary, "points": [asdict(p) for p in res.points],
    }


@router.post("/datasets/{dataset_id}/analyze/root-cause")
def analyze_root_cause(dataset_id: str, start: str, end: str,
                       value_column: str = "value", direction: str = "high",
                       org_id: str = Depends(require_org),
                       container: Container = Depends(get_container)) -> dict:
    """Given an anomaly window, find the likely driver in sibling tables and a
    recommended action. start/end are ISO dates from the flagged points."""
    from app.api.datasets import _time_column
    tcol = _time_column(container, dataset_id)
    if not tcol:
        return {"found": False, "summary": "This dataset has no time column to trace back.",
                "drivers": [], "recommendation": ""}
    report = container.root_cause.investigate(org_id, dataset_id, tcol, start, end)
    rec = container.recommender.recommend(
        metric=value_column, direction=direction,
        driver_table=report.drivers[0].table if report.drivers else None,
        summary=report.summary)
    return {
        "found": report.found, "summary": report.summary, "recommendation": rec,
        "drivers": [asdict(d) for d in report.drivers],
    }
