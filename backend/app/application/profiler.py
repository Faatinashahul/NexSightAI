"""Profiler: computes bounded statistics for a table via the warehouse port.

One aggregate query covers every column (counts, cardinality, ranges) plus a
small LIMIT sample. Standard SQL only; the one dialect detail (identifier
quoting) comes from the warehouse port, so this runs on DuckDB and BigQuery alike.
Crucially: it sends statistics and a tiny sample onward — never the full table.
"""
from __future__ import annotations

import datetime as dt

from app.domain.profiling import ColumnProfile, TableProfile
from app.ports import AnalyticsWarehouse

_NUMERIC_TEMPORAL = {"INTEGER", "FLOAT", "DATE", "TIMESTAMP"}


def _json_safe(v):
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


class TableProfiler:
    def __init__(self, warehouse: AnalyticsWarehouse):
        self._wh = warehouse

    def profile(self, table: str, sample_size: int = 10) -> TableProfile:
        schemas = self._wh.get_schema(table)
        if not schemas:
            raise ValueError(f"Table not found: {table}")
        ts = schemas[0]
        qt = self._wh.quote_identifier(table)

        # single aggregate scan for all columns
        selects = ["COUNT(*) AS __n"]
        for i, col in enumerate(ts.columns):
            qc = self._wh.quote_identifier(col.name)
            selects.append(f"COUNT(DISTINCT {qc}) AS d{i}")
            selects.append(f"COUNT({qc}) AS nn{i}")
            if col.type.value in _NUMERIC_TEMPORAL:
                selects.append(f"MIN({qc}) AS mn{i}")
                selects.append(f"MAX({qc}) AS mx{i}")
        agg = self._wh.query(f"SELECT {', '.join(selects)} FROM {qt}").rows[0]
        n = int(agg.get("__n") or 0)

        # small sample (bounded)
        sample = self._wh.query(f"SELECT * FROM {qt} LIMIT {int(sample_size)}")
        sample_rows = [{k: _json_safe(v) for k, v in r.items()} for r in sample.rows]

        columns: list[ColumnProfile] = []
        for i, col in enumerate(ts.columns):
            non_null = int(agg.get(f"nn{i}") or 0)
            null_count = max(n - non_null, 0)
            distinct = agg.get(f"d{i}")
            columns.append(ColumnProfile(
                name=col.name,
                data_type=col.type.value,
                null_count=null_count,
                null_ratio=round(null_count / n, 4) if n else 0.0,
                distinct_count=int(distinct) if distinct is not None else None,
                min=_fmt(agg.get(f"mn{i}")),
                max=_fmt(agg.get(f"mx{i}")),
                samples=[r[col.name] for r in sample_rows[:5] if col.name in r],
            ))
        return TableProfile(table=table, row_count=n, columns=columns,
                            sample_rows=sample_rows)


def _fmt(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return str(v)
