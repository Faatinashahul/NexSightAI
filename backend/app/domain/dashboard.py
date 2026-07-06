"""Dashboard planning domain types.

A DashboardPlan is INTENT ONLY — what charts to build and the question each one
answers — produced by the planner. A DraftDashboard is the plan after the SQL
agent has turned each question into a validated query (and optionally run it).
Layout grid + persistence come in the next step.
"""
from __future__ import annotations

import uuid
from enum import Enum

from pydantic import BaseModel, Field


class ChartType(str, Enum):
    kpi = "kpi"        # single headline number
    line = "line"     # trend over time
    area = "area"     # trend over time, filled
    bar = "bar"       # compare a measure across a dimension
    hbar = "hbar"     # horizontal bar
    pie = "pie"       # composition / share
    donut = "donut"   # composition / share, ring
    scatter = "scatter"  # measure vs measure
    table = "table"   # detail rows
    decision = "decision"  # AI recommendation card


class WidgetIntent(BaseModel):
    title: str
    chart_type: ChartType
    question: str                       # natural language, fed to the SQL agent
    measures: list[str] = Field(default_factory=list)
    dimensions: list[str] = Field(default_factory=list)
    time_grain: str | None = None       # "month" | "week" | "day"


class DashboardPlan(BaseModel):
    data_source_id: str
    title: str
    domain: str | None = None
    objective: str | None = None
    widgets: list[WidgetIntent]
    source: str = "llm"                 # "llm" | "heuristic"


class DraftWidget(BaseModel):
    id: str = Field(default_factory=lambda: f"w_{uuid.uuid4().hex[:8]}")
    title: str
    chart_type: ChartType
    question: str
    sql: str | None = None
    description: str | None = None
    encoding: dict = Field(default_factory=dict)   # {"x": col, "y": col} hint for rendering
    columns: list[str] | None = None
    rows: list[dict] | None = None                 # preview rows when run=True
    error: str | None = None                       # set if SQL generation failed


class DraftDashboard(BaseModel):
    data_source_id: str
    title: str
    domain: str | None = None
    widgets: list[DraftWidget]


# --- persisted dashboard DSL (the saved, reusable workspace) ------------------

import datetime as _dt   # noqa: E402


class GridPos(BaseModel):
    x: int = 0            # 12-column grid
    y: int = 0
    w: int = 6
    h: int = 4


class WidgetSpec(BaseModel):
    """A persisted widget. Holds the VALIDATED SQL — the runtime replays this
    verbatim, so opening the dashboard never needs the SQL agent or an LLM."""
    id: str
    title: str
    chart_type: ChartType
    sql: str
    encoding: dict = Field(default_factory=dict)
    grid: GridPos = Field(default_factory=GridPos)
    rationale: str | None = None   # "why this widget" — generated at creation
    note: str | None = None        # decision recommendation text (decision widgets)


class Dashboard(BaseModel):
    schema_version: str = "1.0"
    dashboard_id: str = Field(default_factory=lambda: f"dash_{uuid.uuid4().hex[:8]}")
    org_id: str
    data_source_id: str
    title: str
    domain: str | None = None
    widgets: list[WidgetSpec]
    version: int = 1
    created_at: _dt.datetime = Field(default_factory=lambda: _dt.datetime.now(_dt.UTC))
    updated_at: _dt.datetime = Field(default_factory=lambda: _dt.datetime.now(_dt.UTC))


# --- runtime render output (data filled in by replaying saved SQL) -----------

class RenderedWidget(BaseModel):
    id: str
    title: str
    chart_type: ChartType
    encoding: dict
    grid: GridPos
    columns: list[str]
    rows: list[dict]
    rationale: str | None = None
    note: str | None = None


class RenderedDashboard(BaseModel):
    dashboard_id: str
    data_source_id: str
    title: str
    domain: str | None = None
    widgets: list[RenderedWidget]
