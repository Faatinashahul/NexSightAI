"""Dashboard editor (use-case for manual + AI-assisted editing).

Works over any dataset — a single source or a group of sources — by resolving
tables through the DatasetService. Add widgets three ways:
- custom:   structured config -> deterministic SQL on a chosen table
- ai:       natural language -> SQL agent (can join across a group)
- decision: a goal -> SQL agent for support + DecisionBuilder recommendation

Every widget gets a "why this widget" rationale at creation. New widgets are
placed at the bottom of the grid. Every mutation re-saves the dashboard as XML.
"""
from __future__ import annotations

import datetime as dt

from app.application.charts import infer_chart
from app.application.dashboard_repository import DashboardRepository
from app.application.dataset_service import DatasetService
from app.application.decision_builder import DecisionBuilder
from app.application.explainer import widget_rationale
from app.application.sql_agent import SqlAgent, SqlGenerationError
from app.application.widget_builder import WidgetBuildError, WidgetBuilder
from app.domain.catalog import WidgetRequest
from app.domain.dashboard import ChartType, Dashboard, GridPos, WidgetSpec
from app.ports import AnalyticsWarehouse


class DashboardEditError(Exception):
    pass


class DashboardEditor:
    def __init__(self, repo: DashboardRepository, builder: WidgetBuilder,
                 datasets: DatasetService, sql_agent: SqlAgent,
                 warehouse: AnalyticsWarehouse, decision_builder: DecisionBuilder):
        self._repo = repo
        self._builder = builder
        self._datasets = datasets
        self._sql = sql_agent
        self._wh = warehouse
        self._decider = decision_builder

    # --- workspace lifecycle ---

    def create_blank(self, org_id: str, dataset_id: str, title: str) -> Dashboard:
        resolved = self._datasets.resolve(org_id, dataset_id)
        dash = Dashboard(org_id=org_id, data_source_id=dataset_id,
                         title=title or "Untitled workspace",
                         domain=resolved.name if resolved else None, widgets=[])
        self._repo.save(dash)
        return dash

    def rename(self, org_id: str, dash_id: str, title: str) -> Dashboard:
        dash = self._load(org_id, dash_id)
        dash.title = title.strip() or dash.title
        self._touch_and_save(dash)
        return dash

    def remove_widget(self, org_id: str, dash_id: str, widget_id: str) -> Dashboard:
        dash = self._load(org_id, dash_id)
        dash.widgets = [w for w in dash.widgets if w.id != widget_id]
        self._touch_and_save(dash)
        return dash

    def update_layout(self, org_id: str, dash_id: str,
                      positions: list[dict]) -> Dashboard:
        """Persist a moved/resized grid — positions is [{id, x, y, w, h}, ...],
        one entry per widget (react-grid-layout sends the whole layout after
        every drag/resize, since compacting can shift other tiles too)."""
        dash = self._load(org_id, dash_id)
        by_id = {p["id"]: p for p in positions if "id" in p}
        for w in dash.widgets:
            p = by_id.get(w.id)
            if p:
                w.grid = GridPos(x=int(p.get("x", w.grid.x)), y=int(p.get("y", w.grid.y)),
                                 w=int(p.get("w", w.grid.w)), h=int(p.get("h", w.grid.h)))
        self._touch_and_save(dash)
        return dash

    # --- the three ways to add a widget ---

    def add_widget(self, org_id: str, dash_id: str, req: WidgetRequest) -> Dashboard:
        dash, tables = self._load_with_tables(org_id, dash_id)
        table = req.table if req.table in tables else tables[0]
        try:
            widget = self._builder.build(table, req)
        except WidgetBuildError as exc:
            raise DashboardEditError(str(exc))
        widget.rationale = widget_rationale(widget.title, widget.chart_type, widget.encoding)
        return self._append(dash, widget)

    def add_ai_widget(self, org_id: str, dash_id: str, request: str,
                      chart_type: ChartType | None = None) -> Dashboard:
        dash, _ = self._load_with_tables(org_id, dash_id)
        try:
            gq = self._sql.generate(dash.data_source_id, request)
        except SqlGenerationError as exc:
            raise DashboardEditError(str(exc))
        result = self._wh.query(gq.sql)
        ct, encoding = infer_chart(chart_type, result.columns, result.rows, hint=request)
        widget = WidgetSpec(
            id=_wid(gq.sql), title=(gq.description or request)[:80],
            chart_type=ct, sql=gq.sql, encoding=encoding,
            rationale=widget_rationale(gq.description or request, ct, encoding))
        return self._append(dash, widget)

    def add_decision_widget(self, org_id: str, dash_id: str, goal: str) -> Dashboard:
        dash, _ = self._load_with_tables(org_id, dash_id)
        try:
            gq = self._sql.generate(dash.data_source_id, goal)
        except SqlGenerationError as exc:
            raise DashboardEditError(f"Couldn't gather data for that decision: {exc}")
        result = self._wh.query(gq.sql)
        note = self._decider.recommend(goal, result.columns, result.rows)
        _, encoding = infer_chart(None, result.columns, result.rows)
        widget = WidgetSpec(
            id=_wid(gq.sql + goal), title=goal[:80], chart_type=ChartType.decision,
            sql=gq.sql, encoding=encoding, note=note,
            rationale="Weighs the supporting data into a single recommended action.")
        return self._append(dash, widget)

    # --- helpers ---

    def _append(self, dash: Dashboard, widget: WidgetSpec) -> Dashboard:
        widget.grid = self._next_grid(dash, widget.chart_type)
        dash.widgets.append(widget)
        self._touch_and_save(dash)
        return dash

    def _load(self, org_id: str, dash_id: str) -> Dashboard:
        dash = self._repo.get(org_id, dash_id)
        if dash is None:
            raise DashboardEditError("Dashboard not found")
        return dash

    def _load_with_tables(self, org_id: str, dash_id: str) -> tuple[Dashboard, list[str]]:
        dash = self._load(org_id, dash_id)
        resolved = self._datasets.resolve(org_id, dash.data_source_id)
        if resolved is None or not resolved.tables:
            raise DashboardEditError("The dashboard's dataset is not loaded")
        return dash, resolved.tables

    @staticmethod
    def _next_grid(dash: Dashboard, chart_type: ChartType) -> GridPos:
        if chart_type is ChartType.kpi:
            w, h = 3, 2
        elif chart_type in (ChartType.table, ChartType.decision):
            w, h = 12, 4
        else:
            w, h = 6, 4
        bottom = max((g.grid.y + g.grid.h for g in dash.widgets), default=0)
        return GridPos(x=0, y=bottom, w=w, h=h)

    def _touch_and_save(self, dash: Dashboard) -> None:
        dash.updated_at = dt.datetime.now(dt.UTC)
        dash.version += 1
        self._repo.save(dash)


def _wid(seed: str = "") -> str:
    import uuid
    return f"w_{uuid.uuid4().hex[:8]}"
