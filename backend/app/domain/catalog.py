"""Predefined chart catalog + the structured request the "Add widget" UI sends.

Each catalog entry declares what a chart needs (how many measures, dimensions,
and whether a time column). The frontend uses this to render the right inputs;
the widget builder uses the request to construct SQL deterministically.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.domain.dashboard import ChartType


class FieldRule(BaseModel):
    min: int
    max: int


class CatalogEntry(BaseModel):
    type: ChartType
    label: str
    description: str
    measures: FieldRule
    dimensions: FieldRule
    needs_time: bool = False


CHART_CATALOG: list[CatalogEntry] = [
    CatalogEntry(type=ChartType.kpi, label="KPI", description="A single headline number.",
                 measures=FieldRule(min=1, max=1), dimensions=FieldRule(min=0, max=0)),
    CatalogEntry(type=ChartType.line, label="Line", description="A measure trended over time.",
                 measures=FieldRule(min=1, max=1), dimensions=FieldRule(min=0, max=0), needs_time=True),
    CatalogEntry(type=ChartType.area, label="Area", description="A filled trend over time.",
                 measures=FieldRule(min=1, max=1), dimensions=FieldRule(min=0, max=0), needs_time=True),
    CatalogEntry(type=ChartType.bar, label="Bar", description="A measure across a dimension.",
                 measures=FieldRule(min=1, max=1), dimensions=FieldRule(min=1, max=1)),
    CatalogEntry(type=ChartType.hbar, label="Horizontal bar", description="A ranked measure across a dimension.",
                 measures=FieldRule(min=1, max=1), dimensions=FieldRule(min=1, max=1)),
    CatalogEntry(type=ChartType.pie, label="Pie", description="Share of a measure across a dimension.",
                 measures=FieldRule(min=1, max=1), dimensions=FieldRule(min=1, max=1)),
    CatalogEntry(type=ChartType.donut, label="Donut", description="Share of a measure, ring style.",
                 measures=FieldRule(min=1, max=1), dimensions=FieldRule(min=1, max=1)),
    CatalogEntry(type=ChartType.scatter, label="Scatter", description="One measure against another.",
                 measures=FieldRule(min=2, max=2), dimensions=FieldRule(min=0, max=0)),
    CatalogEntry(type=ChartType.table, label="Table", description="Detail rows.",
                 measures=FieldRule(min=0, max=4), dimensions=FieldRule(min=0, max=4)),
]

_CATALOG_BY_TYPE = {e.type: e for e in CHART_CATALOG}


def catalog_entry(t: ChartType) -> CatalogEntry:
    return _CATALOG_BY_TYPE[t]


class WidgetRequest(BaseModel):
    """Structured "Add widget" input from the UI."""
    chart_type: ChartType
    title: str | None = None
    table: str | None = None           # target table (for grouped datasets)
    measures: list[str] = Field(default_factory=list)
    dimensions: list[str] = Field(default_factory=list)
    time_column: str | None = None
    time_grain: str = "month"          # month | week | day
    limit: int = 20
