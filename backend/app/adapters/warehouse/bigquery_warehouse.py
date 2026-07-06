"""Phase 2 adapter: BigQuery analytics warehouse.

Same contract as DuckDBWarehouse. Note the only differences are dialect details
the adapter hides: @named params instead of $named, gs:// load URIs, and
INFORMATION_SCHEMA per dataset. The SQL agent stays portable by emitting
standard SQL; anything dialect-specific belongs here, not in the agents.
"""
from __future__ import annotations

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

_TYPE_MAP = {
    "INT64": ColumnType.integer, "FLOAT64": ColumnType.float,
    "NUMERIC": ColumnType.float, "BOOL": ColumnType.boolean,
    "DATE": ColumnType.date, "TIMESTAMP": ColumnType.timestamp,
    "DATETIME": ColumnType.timestamp, "STRING": ColumnType.string,
}


class BigQueryWarehouse(AnalyticsWarehouse):
    def __init__(self, project: str, dataset: str, location: str = "US",
                 max_bytes_billed: int = 2 * 1024 ** 3):
        from google.cloud import bigquery  # lazy
        self._bq = bigquery
        self._client = bigquery.Client(project=project, location=location)
        self._project, self._dataset, self._max_bytes = project, dataset, max_bytes_billed
        # Lets bare table names (e.g. ds_abc) resolve to project.dataset.ds_abc,
        # so the same SQL that works on DuckDB works here unchanged.
        self._default_ds = bigquery.DatasetReference(project, dataset)

    @property
    def dialect(self) -> str:
        return "bigquery"

    def query(self, sql: str, params: dict | None = None) -> QueryResult:
        self._assert_read_only(sql)
        job_params = [self._bq.ScalarQueryParameter(k, "STRING", v)
                      for k, v in (params or {}).items()]
        cfg = self._bq.QueryJobConfig(
            query_parameters=job_params, maximum_bytes_billed=self._max_bytes,
            default_dataset=self._default_ds)
        result = self._client.query(sql, job_config=cfg).result()
        columns = [f.name for f in result.schema]
        rows = [dict(r) for r in result]
        return QueryResult(columns=columns, rows=rows)

    def dry_run(self, sql: str, params: dict | None = None) -> DryRunResult:
        self._assert_read_only(sql)
        try:
            job_params = [self._bq.ScalarQueryParameter(k, "STRING", None)
                          for k in (params or {})]
            cfg = self._bq.QueryJobConfig(dry_run=True, use_query_cache=False,
                                          query_parameters=job_params,
                                          default_dataset=self._default_ds)
            job = self._client.query(sql, job_config=cfg)
            return DryRunResult(ok=True, estimated_bytes=job.total_bytes_processed)
        except Exception as exc:  # noqa: BLE001
            return DryRunResult(ok=False, error=str(exc).splitlines()[0])

    def load_data(self, request: LoadRequest) -> LoadResult:
        fmt = (self._bq.SourceFormat.PARQUET if request.format is SourceFormat.parquet
               else self._bq.SourceFormat.CSV)
        disp = (self._bq.WriteDisposition.WRITE_TRUNCATE if request.replace
                else self._bq.WriteDisposition.WRITE_APPEND)
        table_ref = f"{self._project}.{self._dataset}.{request.table}"
        cfg = self._bq.LoadJobConfig(source_format=fmt, write_disposition=disp,
                                     autodetect=True)
        if request.format is SourceFormat.csv:
            # Real-world CSV headers often contain spaces/parens (e.g. NYC Open
            # Data's "X Coordinate (State Plane)"), which BigQuery's default
            # column-name rules reject. V2 lets it sanitize such names instead
            # of failing the whole load.
            try:
                cfg.column_name_character_map = "V2"
            except (AttributeError, ValueError):
                pass  # older client/table config without this option — best effort
        self._client.load_table_from_uri(request.source_uri, table_ref,
                                         job_config=cfg).result()
        n = self._client.get_table(table_ref).num_rows
        return LoadResult(table=request.table, row_count=int(n))

    def get_schema(self, table: str | None = None) -> list[TableSchema]:
        filt = f"AND table_name = '{table}'" if table else ""
        sql = (f"SELECT table_name, column_name, data_type, is_nullable "
               f"FROM `{self._project}.{self._dataset}`.INFORMATION_SCHEMA.COLUMNS "
               f"WHERE TRUE {filt} ORDER BY table_name, ordinal_position")
        grouped: dict[str, list[ColumnSchema]] = {}
        for r in self._client.query(sql).result():
            grouped.setdefault(r.table_name, []).append(ColumnSchema(
                name=r.column_name,
                type=_TYPE_MAP.get(str(r.data_type).split("(")[0], ColumnType.string),
                nullable=(r.is_nullable == "YES")))
        return [TableSchema(name=t, columns=c) for t, c in grouped.items()]

    @staticmethod
    def _assert_read_only(sql: str) -> None:
        head = sql.lstrip().lower()
        if not (head.startswith("select") or head.startswith("with")):
            raise ValueError("Only SELECT/WITH queries are allowed via query()")

    def quote_identifier(self, name: str) -> str:
        # BigQuery's V2 column-name character map (which we now load CSVs with)
        # preserves "flexible" names as-is — e.g. "Unique Key" or
        # "X Coordinate (State Plane)" stay literal, not sanitized to
        # underscores. Those are valid, backtick-quoted identifiers in
        # BigQuery, so only reject what would actually be unsafe to inline:
        # an empty name, a literal backtick (would break out of the quoting),
        # or control characters.
        if not name or "`" in name or any(ord(ch) < 32 for ch in name):
            raise ValueError(f"Unsafe identifier: {name!r}")
        return f"`{name}`"
