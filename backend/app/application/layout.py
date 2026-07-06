"""Deterministic dashboard layout (no LLM needed).

Packs widgets onto a 12-column grid: KPI cards small across the top (4 per row),
larger charts below (2 per row). Pure function of the widget list, so the same
input always yields the same layout.
"""
from __future__ import annotations

from app.domain.dashboard import ChartType, DraftWidget, GridPos, WidgetSpec

_KPI_W, _KPI_H, _KPI_PER_ROW = 3, 2, 4
_CHART_W, _CHART_H, _CHART_PER_ROW = 6, 4, 2


def assign_layout(widgets: list[DraftWidget]) -> list[WidgetSpec]:
    kpis = [w for w in widgets if w.chart_type is ChartType.kpi]
    others = [w for w in widgets if w.chart_type is not ChartType.kpi]
    specs: list[WidgetSpec] = []

    for i, w in enumerate(kpis):
        specs.append(_spec(w, GridPos(
            x=(i % _KPI_PER_ROW) * _KPI_W, y=(i // _KPI_PER_ROW) * _KPI_H,
            w=_KPI_W, h=_KPI_H)))

    kpi_rows = (len(kpis) + _KPI_PER_ROW - 1) // _KPI_PER_ROW
    base_y = kpi_rows * _KPI_H
    for i, w in enumerate(others):
        specs.append(_spec(w, GridPos(
            x=(i % _CHART_PER_ROW) * _CHART_W,
            y=base_y + (i // _CHART_PER_ROW) * _CHART_H,
            w=_CHART_W, h=_CHART_H)))
    return specs


def _spec(w: DraftWidget, grid: GridPos) -> WidgetSpec:
    return WidgetSpec(id=w.id, title=w.title, chart_type=w.chart_type,
                      sql=w.sql, encoding=w.encoding, grid=grid)
