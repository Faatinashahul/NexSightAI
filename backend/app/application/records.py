"""Persists ingestion records (jobs, data sources) as JSON through the FileStorage
port. Using an existing port keeps us to the four interfaces for the MVP; a
dedicated metadata store can be introduced later without touching callers.
"""
from __future__ import annotations

from app.domain.ingestion import DataSource, IngestionJob
from app.ports import FileStorage


class IngestionRecordRepository:
    def __init__(self, storage: FileStorage):
        self._fs = storage

    @staticmethod
    def _ds_key(org_id: str, ds_id: str) -> str:
        return f"records/{org_id}/data_sources/{ds_id}.json"

    @staticmethod
    def _ds_index_key(org_id: str) -> str:
        return f"records/{org_id}/data_sources/_index.json"

    @staticmethod
    def _job_key(org_id: str, job_id: str) -> str:
        return f"records/{org_id}/jobs/{job_id}.json"

    def save_data_source(self, ds: DataSource) -> None:
        self._fs.upload(self._ds_key(ds.org_id, ds.id),
                        ds.model_dump_json(indent=2).encode(), "application/json")
        index = self._load_ds_index(ds.org_id)
        index[ds.id] = {"name": ds.name, "type": ds.type.value,
                        "table": ds.table, "row_count": ds.row_count,
                        "origin": ds.origin, "source_url": ds.source_url}
        import json as _json
        self._fs.upload(self._ds_index_key(ds.org_id),
                        _json.dumps(index, indent=2).encode(), "application/json")

    def list_data_sources(self, org_id: str) -> list[dict]:
        index = self._load_ds_index(org_id)
        return [{"id": k, **v} for k, v in index.items()]

    def delete_data_source(self, org_id: str, ds_id: str) -> None:
        import json as _json
        index = self._load_ds_index(org_id)
        index.pop(ds_id, None)
        self._fs.upload(self._ds_index_key(org_id),
                        _json.dumps(index, indent=2).encode(), "application/json")

    def _load_ds_index(self, org_id: str) -> dict:
        import json as _json
        key = self._ds_index_key(org_id)
        if not self._fs.exists(key):
            return {}
        return _json.loads(self._fs.read(key))

    def get_data_source(self, org_id: str, ds_id: str) -> DataSource | None:
        key = self._ds_key(org_id, ds_id)
        if not self._fs.exists(key):
            return None
        return DataSource.model_validate_json(self._fs.read(key))

    def save_job(self, job: IngestionJob) -> None:
        self._fs.upload(self._job_key(job.org_id, job.id),
                        job.model_dump_json(indent=2).encode(), "application/json")

    def get_job(self, org_id: str, job_id: str) -> IngestionJob | None:
        key = self._job_key(org_id, job_id)
        if not self._fs.exists(key):
            return None
        return IngestionJob.model_validate_json(self._fs.read(key))
