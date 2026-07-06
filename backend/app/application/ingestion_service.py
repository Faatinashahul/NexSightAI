"""Ingestion use-case: upload -> file storage -> validate -> load into warehouse.

Depends only on ports (FileStorage, AnalyticsWarehouse) and the record repo /
validator. It never imports DuckDB, BigQuery, GCS, or a filesystem — so the same
code runs locally and on GCP; only the injected adapters differ.
"""
from __future__ import annotations

import datetime as dt
import io

import pandas as pd

from app.application.loaders import read_to_dataframe
from app.application.records import IngestionRecordRepository
from app.application.validation import ValidationEngine, coerce_types
from app.domain import LoadRequest, SourceFormat
from app.domain.ingestion import DataSource, IngestionJob, JobStatus, SourceType
from app.ports import AnalyticsWarehouse, FileStorage


class IngestionError(Exception):
    pass


class IngestionService:
    def __init__(self, storage: FileStorage, warehouse: AnalyticsWarehouse,
                 records: IngestionRecordRepository, validator: ValidationEngine):
        self._fs = storage
        self._wh = warehouse
        self._records = records
        self._validator = validator

    def ingest_file(self, *, org_id: str, name: str, source_type: SourceType,
                    filename: str, data: bytes, content_type: str | None = None,
                    replace_source_id: str | None = None,
                    origin: str = "upload", source_url: str | None = None) -> IngestionJob:
        # replace_source_id lets a live/URL source reload into the SAME table
        # (a refresh) instead of creating a new one each time.
        if replace_source_id:
            existing = self._records.get_data_source(org_id, replace_source_id)
            ds = existing or DataSource(org_id=org_id, name=name, type=source_type)
            ds.name, ds.type = name, source_type
        else:
            ds = DataSource(org_id=org_id, name=name, type=source_type)
        ds.origin = origin
        if source_url is not None:
            ds.source_url = source_url
        job = IngestionJob(data_source_id=ds.id, org_id=org_id)
        self._records.save_data_source(ds)
        self._records.save_job(job)

        try:
            # 1. store the raw upload exactly as received
            self._advance(job, JobStatus.storing_raw)
            raw = self._fs.upload(f"raw/{org_id}/{ds.id}/{filename}", data, content_type)
            ds.raw_uri = raw.uri
            self._records.save_data_source(ds)

            # 2. read into a DataFrame
            df = read_to_dataframe(source_type, data)

            # 3. validate schema + data quality
            self._advance(job, JobStatus.validating)
            report, rename = self._validator.validate(df)
            job.report = report
            self._records.save_job(job)
            if not report.passed:
                raise IngestionError("; ".join(i.message for i in report.errors))

            # 4. normalize columns, apply inferred types, stage as parquet, load
            self._advance(job, JobStatus.loading)
            df = df.rename(columns=rename)
            df = coerce_types(df, report.columns)
            staged = self._fs.upload(f"staging/{org_id}/{ds.id}/data.parquet",
                                     self._to_parquet(df), "application/octet-stream")
            result = self._wh.load_data(LoadRequest(
                table=ds.id, source_uri=staged.uri, format=SourceFormat.parquet))

            ds.table = result.table
            ds.row_count = result.row_count
            self._records.save_data_source(ds)
            self._advance(job, JobStatus.completed)
        except Exception as exc:  # noqa: BLE001 — surface any failure on the job
            job.status = JobStatus.failed
            job.error = str(exc)
            job.updated_at = dt.datetime.now(dt.UTC)
            self._records.save_job(job)

        return self._records.get_job(org_id, job.id)

    def register_cloud_file(self, *, org_id: str, name: str, source_uri: str,
                            source_format: SourceFormat) -> IngestionJob:
        """Load a file that already lives in Cloud Storage (gs://...) straight
        into the warehouse, server-side. This is the large-file path: no browser
        upload and no in-memory pandas, so multi-GB files (e.g. 311 data) work.
        BigQuery reads the object directly; the source then shows up in the app.
        """
        ds = DataSource(org_id=org_id, name=name, type=SourceType.csv)
        ds.raw_uri = source_uri
        ds.origin = "cloud"
        ds.source_url = source_uri
        job = IngestionJob(data_source_id=ds.id, org_id=org_id)
        self._records.save_data_source(ds)
        self._records.save_job(job)
        try:
            self._advance(job, JobStatus.loading)
            result = self._wh.load_data(LoadRequest(
                table=ds.id, source_uri=source_uri, format=source_format, replace=True))
            ds.table, ds.row_count = result.table, result.row_count
            self._records.save_data_source(ds)
            self._advance(job, JobStatus.completed)
        except Exception as exc:  # noqa: BLE001
            job.status = JobStatus.failed
            job.error = str(exc)
            job.updated_at = dt.datetime.now(dt.UTC)
            self._records.save_job(job)
        return self._records.get_job(org_id, job.id)

    # --- helpers ---
    @staticmethod
    def _to_parquet(df: pd.DataFrame) -> bytes:
        buf = io.BytesIO()
        df.to_parquet(buf, engine="pyarrow", index=False)
        return buf.getvalue()

    def _advance(self, job: IngestionJob, status: JobStatus) -> None:
        job.status = status
        job.updated_at = dt.datetime.now(dt.UTC)
        self._records.save_job(job)
