"""Domain value objects.

These are the vendor-neutral types the ports speak in. Nothing here imports an
infrastructure library — that is what lets a use-case depend on `AnalyticsWarehouse`
without ever knowing whether DuckDB or BigQuery is behind it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ColumnType(str, Enum):
    """Logical column types, normalized across every warehouse adapter."""
    integer = "INTEGER"
    float = "FLOAT"
    boolean = "BOOLEAN"
    string = "STRING"
    date = "DATE"
    timestamp = "TIMESTAMP"


@dataclass(frozen=True)
class ColumnSchema:
    name: str
    type: ColumnType
    nullable: bool = True


@dataclass(frozen=True)
class TableSchema:
    name: str
    columns: list[ColumnSchema]
    row_count: int | None = None


@dataclass(frozen=True)
class QueryResult:
    """Result of a read query. `rows` are plain dicts so no driver type leaks out."""
    columns: list[str]
    rows: list[dict]

    @property
    def row_count(self) -> int:
        return len(self.rows)


@dataclass(frozen=True)
class DryRunResult:
    """Outcome of validating a query without running it (EXPLAIN / BigQuery dry-run)."""
    ok: bool
    error: str | None = None
    estimated_bytes: int | None = None


class SourceFormat(str, Enum):
    parquet = "parquet"
    csv = "csv"


@dataclass(frozen=True)
class LoadRequest:
    """Instruction to load data into a warehouse table.

    `source_uri` is a local path in Phase 1 and a gs:// URI in Phase 2 — the
    business logic builds the same request either way; only the adapter differs.
    """
    table: str
    source_uri: str
    format: SourceFormat = SourceFormat.parquet
    replace: bool = True


@dataclass(frozen=True)
class LoadResult:
    table: str
    row_count: int


@dataclass(frozen=True)
class StoredObject:
    """Reference to a blob in file storage (local path or gs:// URI)."""
    uri: str
    size_bytes: int


@dataclass
class LLMMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    raw: dict = field(default_factory=dict)
