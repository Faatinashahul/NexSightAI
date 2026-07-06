"""Port: analytics warehouse.

The ONLY warehouse contract the rest of the system knows about. Agents call
`query(sql)`; they never learn whether DuckDB or BigQuery answered. Adapters:
LocalWarehouse (DuckDB) for Phase 1, BigQueryWarehouse for Phase 2.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain import DryRunResult, LoadRequest, LoadResult, QueryResult, TableSchema


class AnalyticsWarehouse(ABC):
    @property
    @abstractmethod
    def dialect(self) -> str:
        """sqlglot dialect name ("duckdb" | "bigquery"). Lets the SQL agent target
        and the validator parse the active engine's syntax."""

    @abstractmethod
    def query(self, sql: str, params: dict | None = None) -> QueryResult:
        """Execute a read-only SQL query and return rows.

        `params` carries named parameters so adapters can bind them safely
        (DuckDB `$name`, BigQuery `@name`). Adapters must reject non-read SQL.
        """

    @abstractmethod
    def dry_run(self, sql: str, params: dict | None = None) -> DryRunResult:
        """Validate a query WITHOUT running it (DuckDB EXPLAIN / BigQuery dry-run).
        Catches syntax, unknown columns/tables, and type errors cheaply."""

    @abstractmethod
    def load_data(self, request: LoadRequest) -> LoadResult:
        """Load a file (parquet/csv) into a table, returning the final row count."""

    @abstractmethod
    def get_schema(self, table: str | None = None) -> list[TableSchema]:
        """Return schema for one table, or for all tables when `table` is None."""

    @abstractmethod
    def quote_identifier(self, name: str) -> str:
        """Quote a table/column identifier in the warehouse's dialect.

        The one genuine dialect difference profiling/SQL composition needs:
        DuckDB uses double quotes, BigQuery uses backticks. Adapters must reject
        unsafe identifiers.
        """
