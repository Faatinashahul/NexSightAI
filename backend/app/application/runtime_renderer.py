"""Runtime renderer — the deterministic path.

Opening a saved dashboard: load its metadata, run each widget's stored SQL, and
return the data. Note the constructor takes only a warehouse and a repository —
there is NO LLM dependency here, by design. This is what makes opening a
dashboard fast, cheap, and deterministic no matter how many times it happens.
"""
from __future__ import annotations

import datetime as dt

from app.application.dashboard_repository import DashboardRepository
from app.application.date_filter import DateRange, run_with_date_filter
from app.domain.dashboard import RenderedDashboard, RenderedWidget
from app.ports import AnalyticsWarehouse


class DashboardNotFound(Exception):
    pass


def _json_safe(v):
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return str(v)


class RuntimeRenderer:
    def __init__(self, warehouse: AnalyticsWarehouse, repo: DashboardRepository):
        self._wh = warehouse
        self._repo = repo

    def open(self, org_id: str, dashboard_id: str, date_range: DateRange | None = None,
             time_column: str | None = None) -> RenderedDashboard:
        dash = self._repo.get(org_id, dashboard_id)
        if dash is None:
            raise DashboardNotFound(dashboard_id)

        widgets = []
        for w in dash.widgets:
            result = run_with_date_filter(self._wh, w.sql, time_column, date_range)
            widgets.append(RenderedWidget(
                id=w.id, title=w.title, chart_type=w.chart_type,
                encoding=w.encoding, grid=w.grid, columns=result.columns,
                rows=[{k: _json_safe(v) for k, v in r.items()} for r in result.rows],
                rationale=w.rationale, note=w.note))
        return RenderedDashboard(dashboard_id=dash.dashboard_id,
                                 data_source_id=dash.data_source_id, title=dash.title,
                                 domain=dash.domain, widgets=widgets)

    def list(self, org_id: str) -> list[dict]:
        return self._repo.list(org_id)
