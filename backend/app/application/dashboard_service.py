"""Dashboard draft service (use-case).

Orchestrates: planner -> for each widget, run its question through the SQL agent
-> optionally execute for a preview -> assemble a DraftDashboard. A widget whose
SQL can't be generated fails in isolation (its `error` is set); the rest of the
dashboard still comes back. Depends only on other use-cases + the warehouse port.
"""
from __future__ import annotations

import datetime as dt

from app.application.planner import PlannerAgent
from app.application.sql_agent import SqlAgent, SqlGenerationError
from app.domain.dashboard import DraftDashboard, DraftWidget, WidgetIntent
from app.ports import AnalyticsWarehouse


def _json_safe(v):
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return str(v)


class DashboardDraftService:
    def __init__(self, planner: PlannerAgent, sql_agent: SqlAgent,
                 warehouse: AnalyticsWarehouse, preview_limit: int = 50):
        self._planner = planner
        self._sql = sql_agent
        self._wh = warehouse
        self._limit = preview_limit

    def generate(self, dataset_id: str, request: str, run: bool = True) -> DraftDashboard:
        plan = self._planner.plan(dataset_id, request)
        widgets = [self._build_widget(dataset_id, wi, run) for wi in plan.widgets]
        return DraftDashboard(data_source_id=dataset_id, title=plan.title,
                              domain=plan.domain, widgets=widgets)

    def _build_widget(self, dataset_id: str, wi: WidgetIntent, run: bool) -> DraftWidget:
        widget = DraftWidget(title=wi.title, chart_type=wi.chart_type, question=wi.question)
        try:
            gq = self._sql.generate(dataset_id, wi.question)
        except SqlGenerationError as exc:
            widget.error = str(exc)
            return widget

        widget.sql = gq.sql
        widget.description = gq.description
        if run:
            result = self._wh.query(gq.sql)
            widget.columns = result.columns
            widget.rows = [{k: _json_safe(v) for k, v in r.items()}
                           for r in result.rows[:self._limit]]
            widget.encoding = _encoding(result.columns)
        return widget


def _encoding(columns: list[str]) -> dict:
    """Light rendering hint: first column is the axis/label, second is the value."""
    if not columns:
        return {}
    if len(columns) == 1:
        return {"value": columns[0]}
    return {"x": columns[0], "y": columns[1]}
