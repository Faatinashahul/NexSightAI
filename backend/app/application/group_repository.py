"""Persistence for data groups, via the FileStorage port (JSON + an index)."""
from __future__ import annotations

import json

from app.domain.group import DataGroup
from app.ports import FileStorage


class GroupRepository:
    def __init__(self, storage: FileStorage):
        self._fs = storage

    @staticmethod
    def _key(org_id: str, group_id: str) -> str:
        return f"records/{org_id}/groups/{group_id}.json"

    @staticmethod
    def _index_key(org_id: str) -> str:
        return f"records/{org_id}/groups/_index.json"

    def save(self, group: DataGroup) -> None:
        self._fs.upload(self._key(group.org_id, group.id),
                        group.model_dump_json(indent=2).encode(), "application/json")
        index = self._load_index(group.org_id)
        index[group.id] = {"name": group.name, "member_ids": group.member_ids}
        self._fs.upload(self._index_key(group.org_id),
                        json.dumps(index, indent=2).encode(), "application/json")

    def get(self, org_id: str, group_id: str) -> DataGroup | None:
        key = self._key(org_id, group_id)
        if not self._fs.exists(key):
            return None
        return DataGroup.model_validate_json(self._fs.read(key))

    def list(self, org_id: str) -> list[dict]:
        return [{"id": k, **v} for k, v in self._load_index(org_id).items()]

    def delete(self, org_id: str, group_id: str) -> None:
        index = self._load_index(org_id)
        index.pop(group_id, None)
        self._fs.upload(self._index_key(org_id),
                        json.dumps(index, indent=2).encode(), "application/json")

    def _load_index(self, org_id: str) -> dict:
        key = self._index_key(org_id)
        if not self._fs.exists(key):
            return {}
        return json.loads(self._fs.read(key))
