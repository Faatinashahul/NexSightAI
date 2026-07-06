"""Dashboard creation use-case (the AI path, run ONCE).

Generates a draft (planner + SQL agent), keeps only widgets with valid SQL, lays
them out on the grid, and persists the result. After this returns, the dashboard
is a self-contained metadata document — every widget carries its own validated
SQL, so it never needs the AI stack again.
"""
from __future__ import annotations

from app.application.dashboard_repository import DashboardRepository
from app.application.dashboard_service import DashboardDraftService
from app.application.layout import assign_layout
from app.domain.dashboard import Dashboard


class DashboardError(Exception):
    pass


class DashboardCreator:
    def __init__(self, drafts: DashboardDraftService, repo: DashboardRepository):
        self._drafts = drafts
        self._repo = repo

    def create(self, org_id: str, dataset_id: str, request: str,
               title: str | None = None) -> Dashboard:
        # run=False: we only need each widget's validated SQL, not preview data
        draft = self._drafts.generate(dataset_id, request, run=False)
        valid = [w for w in draft.widgets if w.sql and not w.error]
        if not valid:
            raise DashboardError("No widgets could be generated for this request")

        dashboard = Dashboard(
            org_id=org_id, data_source_id=dataset_id,
            title=title or draft.title, domain=draft.domain,
            widgets=assign_layout(valid))
        self._repo.save(dashboard)
        return dashboard
