"""Persistence for saved dashboards, via the FileStorage port.

One JSON document per dashboard, plus a small per-org index so dashboards can be
listed (FileStorage has no native listing). Namespaced by org for tenancy.
"""
from __future__ import annotations

import json

from app.application.dashboard_xml import from_xml, to_xml
from app.domain.dashboard import Dashboard
from app.ports import FileStorage


class DashboardRepository:
    def __init__(self, storage: FileStorage):
        self._fs = storage

    @staticmethod
    def _key(org_id: str, dash_id: str) -> str:
        return f"records/{org_id}/dashboards/{dash_id}.xml"

    @staticmethod
    def _index_key(org_id: str) -> str:
        return f"records/{org_id}/dashboards/_index.json"

    def save(self, dash: Dashboard) -> None:
        self._fs.upload(self._key(dash.org_id, dash.dashboard_id),
                        to_xml(dash).encode(), "application/xml")
        index = self._load_index(dash.org_id)
        index[dash.dashboard_id] = {"title": dash.title, "domain": dash.domain,
                                    "data_source_id": dash.data_source_id,
                                    "updated_at": dash.updated_at.isoformat()}
        self._fs.upload(self._index_key(dash.org_id),
                        json.dumps(index, indent=2).encode(), "application/json")

    def get(self, org_id: str, dash_id: str) -> Dashboard | None:
        key = self._key(org_id, dash_id)
        if not self._fs.exists(key):
            return None
        return from_xml(self._fs.read(key).decode())

    def list(self, org_id: str) -> list[dict]:
        index = self._load_index(org_id)
        return [{"dashboard_id": k, **v} for k, v in index.items()]

    def delete(self, org_id: str, dash_id: str) -> None:
        index = self._load_index(org_id)
        index.pop(dash_id, None)
        self._fs.upload(self._index_key(org_id),
                        json.dumps(index, indent=2).encode(), "application/json")

    def _load_index(self, org_id: str) -> dict:
        key = self._index_key(org_id)
        if not self._fs.exists(key):
            return {}
        return json.loads(self._fs.read(key))
