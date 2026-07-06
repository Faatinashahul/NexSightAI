"""Phase 1 adapter: DuckDB analytics warehouse.

Runs entirely locally against a single .duckdb file. Implements the same
`AnalyticsWarehouse` contract BigQuery will implement in Phase 2, so the SQL
agent and runtime renderer never change when you migrate.
"""
from __future__ import annotations

import duckdb

from app.domain import (
    ColumnSchema,
    ColumnType,
    DryRunResult,
    LoadRequest,
    LoadResult,
    QueryResult,
    SourceFormat,
    TableSchema,
)
from app.ports import AnalyticsWarehouse

# DuckDB type name -> normalized logical type
_TYPE_MAP = {
    "BIGINT": ColumnType.integer, "INTEGER": ColumnType.integer,
    "HUGEINT": ColumnType.integer, "SMALLINT": ColumnType.integer,
    "DOUBLE": ColumnType.float, "FLOAT": ColumnType.float, "DECIMAL": ColumnType.float,
    "BOOLEAN": ColumnType.boolean,
    "DATE": ColumnType.date, "TIMESTAMP": ColumnType.timestamp,
    "TIMESTAMP WITH TIME ZONE": ColumnType.timestamp,
    "VARCHAR": ColumnType.string,
}


class DuckDBWarehouse(AnalyticsWarehouse):
    def __init__(self, db_path: str):
        # check_same_thread off-equivalent: open a fresh connection per call would be
        # safer under threads; for the MVP a single connection is fine.
        self._con = duckdb.connect(db_path)

    @property
    def dialect(self) -> str:
        return "duckdb"

    def query(self, sql: str, params: dict | None = None) -> QueryResult:
        self._assert_read_only(sql)
        rel = self._con.execute(sql, params or {})
        columns = [d[0] for d in rel.description]
        rows = [dict(zip(columns, r)) for r in rel.fetchall()]
        return QueryResult(columns=columns, rows=rows)

    def dry_run(self, sql: str, params: dict | None = None) -> DryRunResult:
        self._assert_read_only(sql)
        try:
            # EXPLAIN plans (and therefore binds) without executing — catches
            # unknown columns/tables, syntax and type errors.
            self._con.execute(f"EXPLAIN {sql}", params or {})
            return DryRunResult(ok=True)
        except Exception as exc:  # noqa: BLE001
            return DryRunResult(ok=False, error=str(exc).splitlines()[0])

    def load_data(self, request: LoadRequest) -> LoadResult:
        reader = ("read_parquet" if request.format is SourceFormat.parquet
                  else "read_csv_auto")
        verb = "CREATE OR REPLACE TABLE" if request.replace else "CREATE TABLE IF NOT EXISTS"
        # source_uri may arrive as a file:// URI from the FileStorage port; DuckDB
        # reads plain local paths, so strip the scheme.
        path = request.source_uri.removeprefix("file://")
        self._con.execute(
            f"{verb} {self._ident(request.table)} AS "
            f"SELECT * FROM {reader}('{path}')")
        n = self._con.execute(
            f"SELECT COUNT(*) FROM {self._ident(request.table)}").fetchone()[0]
        return LoadResult(table=request.table, row_count=int(n))

    def get_schema(self, table: str | None = None) -> list[TableSchema]:
        if table:
            names = [table]
        else:
            names = [r[0] for r in self._con.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'main'").fetchall()]
        out: list[TableSchema] = []
        for name in names:
            cols = self._con.execute(
                "SELECT column_name, data_type, is_nullable "
                "FROM information_schema.columns WHERE table_name = ? "
                "ORDER BY ordinal_position", [name]).fetchall()
            columns = [
                ColumnSchema(
                    name=c[0],
                    type=_TYPE_MAP.get(str(c[1]).upper().split("(")[0], ColumnType.string),
                    nullable=(c[2] == "YES"))
                for c in cols
            ]
            rc = self._con.execute(f"SELECT COUNT(*) FROM {self._ident(name)}").fetchone()[0]
            out.append(TableSchema(name=name, columns=columns, row_count=int(rc)))
        return out

    @staticmethod
    def _assert_read_only(sql: str) -> None:
        head = sql.lstrip().lower()
        if not (head.startswith("select") or head.startswith("with")):
            raise ValueError("Only SELECT/WITH queries are allowed via query()")

    def quote_identifier(self, name: str) -> str:
        return self._ident(name)

    @staticmethod
    def _ident(name: str) -> str:
        if not name.replace("_", "").isalnum():
            raise ValueError(f"Unsafe table identifier: {name!r}")
        return f'"{name}"'
