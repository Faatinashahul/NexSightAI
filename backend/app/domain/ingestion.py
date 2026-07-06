"""Ingestion domain models — records the ingestion use-case produces.

Pure domain: depends on pydantic only, never on infrastructure.
"""
from __future__ import annotations

import datetime as dt
import uuid
from enum import Enum

from pydantic import BaseModel, Field


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class SourceType(str, Enum):
    csv = "csv"
    tsv = "tsv"
    json = "json"
    parquet = "parquet"
    excel = "excel"

    @classmethod
    def from_filename(cls, filename: str) -> "SourceType":
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        return {
            "csv": cls.csv, "tsv": cls.tsv, "txt": cls.csv,
            "json": cls.json, "ndjson": cls.json,
            "parquet": cls.parquet, "pq": cls.parquet,
            "xlsx": cls.excel, "xls": cls.excel, "xlsm": cls.excel,
        }.get(ext, cls.csv)


class JobStatus(str, Enum):
    pending = "pending"
    storing_raw = "storing_raw"
    validating = "validating"
    loading = "loading"
    completed = "completed"
    failed = "failed"


class Severity(str, Enum):
    info = "info"
    warning = "warning"
    error = "error"


class ValidationIssue(BaseModel):
    severity: Severity
    code: str
    message: str
    column: str | None = None


class ColumnInfo(BaseModel):
    source_name: str
    name: str
    inferred_type: str
    null_count: int
    null_ratio: float


class ValidationReport(BaseModel):
    passed: bool
    row_count: int
    column_count: int
    columns: list[ColumnInfo] = []
    issues: list[ValidationIssue] = []

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity is Severity.error]


class DataSource(BaseModel):
    id: str = Field(default_factory=lambda: _id("ds"))
    org_id: str
    name: str
    type: SourceType
    raw_uri: str | None = None          # where the original file lives (file:// or gs://)
    table: str | None = None            # warehouse table it was loaded into
    row_count: int | None = None
    origin: str = "upload"              # "upload" | "url" | "cloud"
    source_url: str | None = None       # for live/url sources: refresh re-fetches this
    created_at: dt.datetime = Field(default_factory=_now)


class IngestionJob(BaseModel):
    id: str = Field(default_factory=lambda: _id("job"))
    data_source_id: str
    org_id: str
    status: JobStatus = JobStatus.pending
    report: ValidationReport | None = None
    error: str | None = None
    created_at: dt.datetime = Field(default_factory=_now)
    updated_at: dt.datetime = Field(default_factory=_now)
