"""Dataset service — treats a single source and a group of sources uniformly.

A "dataset id" is either a data_source id or a group id. Everything downstream
(the planner, SQL agent, semantic store) is already keyed by a dataset id, so
this resolver is what lets dashboards, widgets, and the assistant work over a
group exactly as they do over one file.
"""
from __future__ import annotations

from pydantic import BaseModel

from app.application.group_repository import GroupRepository
from app.application.records import IngestionRecordRepository
from app.application.schema_service import SchemaUnderstandingService
from app.domain.group import DataGroup
from app.ports import SemanticStore


class ResolvedDataset(BaseModel):
    id: str
    name: str
    kind: str                      # "source" | "group"
    tables: list[str]
    members: list[dict] = []       # {id, name, table}


class DatasetError(Exception):
    pass


class DatasetService:
    def __init__(self, records: IngestionRecordRepository, groups: GroupRepository,
                 schema: SchemaUnderstandingService, semantics: SemanticStore):
        self._records = records
        self._groups = groups
        self._schema = schema
        self._semantics = semantics

    # --- resolution ---

    def resolve(self, org_id: str, dataset_id: str) -> ResolvedDataset | None:
        group = self._groups.get(org_id, dataset_id)
        if group is not None:
            return self._resolve_group(org_id, group)

        ds = self._records.get_data_source(org_id, dataset_id)
        if ds is not None and ds.table:
            return ResolvedDataset(id=ds.id, name=ds.name, kind="source",
                                   tables=[ds.table],
                                   members=[{"id": ds.id, "name": ds.name, "table": ds.table}])
        return None

    def _resolve_group(self, org_id: str, group: DataGroup) -> ResolvedDataset:
        members, tables = [], []
        for sid in group.member_ids:
            ds = self._records.get_data_source(org_id, sid)
            if ds and ds.table:
                members.append({"id": ds.id, "name": ds.name, "table": ds.table})
                tables.append(ds.table)
        return ResolvedDataset(id=group.id, name=group.name, kind="group",
                               tables=tables, members=members)

    def list_datasets(self, org_id: str) -> list[dict]:
        raw = self._records.list_data_sources(org_id)
        sources = [{**s, "kind": "source"} for s in raw]
        by_id = {s["id"]: s for s in raw}
        groups = []
        for g in self._groups.list(org_id):
            origins = {by_id.get(m, {}).get("origin", "upload") for m in g.get("member_ids", [])}
            live = "url" in origins or "cloud" in origins
            groups.append({"id": g["id"], "name": g["name"], "kind": "group",
                           "member_count": len(g.get("member_ids", [])),
                           "origin": "live" if live else "stored"})
        return sources + groups

    def delete(self, org_id: str, dataset_id: str) -> None:
        """Delete a dataset — a group if it is one, otherwise a loaded source."""
        if self._groups.get(org_id, dataset_id) is not None:
            self._groups.delete(org_id, dataset_id)
        else:
            self._records.delete_data_source(org_id, dataset_id)

    # --- groups ---

    def create_group(self, org_id: str, name: str, member_ids: list[str]) -> DataGroup:
        valid = [sid for sid in member_ids
                 if self._records.get_data_source(org_id, sid) is not None]
        if len(valid) < 1:
            raise DatasetError("A dataset needs at least one loaded file")
        group = DataGroup(org_id=org_id, name=name or "Untitled dataset", member_ids=valid)
        self._groups.save(group)
        return group

    # --- understanding (works for source or group) ---

    def understand(self, org_id: str, dataset_id: str):
        resolved = self.resolve(org_id, dataset_id)
        if resolved is None or not resolved.tables:
            raise DatasetError("Dataset not found or not loaded")
        return self._schema.understand_tables(dataset_id, resolved.tables)

    def get_semantics(self, dataset_id: str) -> dict | None:
        return self._semantics.get_semantic(dataset_id)
