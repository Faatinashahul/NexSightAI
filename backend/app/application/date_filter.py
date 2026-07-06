"""Global date filter — injects a time-range predicate into a query at RUN time.

The widget/question stays a single reusable definition; the date range is a
parameter added as `WHERE <time_col> BETWEEN start AND end` right before the
query runs. So one "visits per doctor" widget answers 2025-26, then 2026-27,
without ever being redefined. Applied only when the dataset has a time column.
"""
from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp


@dataclass
class DateRange:
    start: str | None = None      # ISO date, e.g. "2025-01-01"
    end: str | None = None        # ISO date, inclusive-ish upper bound

    @property
    def active(self) -> bool:
        return bool(self.start or self.end)


def apply_date_filter(sql: str, time_column: str | None, dr: DateRange | None,
                      dialect: str = "duckdb") -> str:
    """Return sql with the date range ANDed onto the main query's WHERE.

    Safe by construction: if there's no time column, no range, or the SQL can't
    be parsed/rewritten, the original SQL is returned unchanged.
    """
    if not time_column or dr is None or not dr.active:
        return sql
    try:
        tree = sqlglot.parse_one(sql, read=dialect)
        select = tree if isinstance(tree, exp.Select) else tree.find(exp.Select)
        if select is None:
            return sql
        col = exp.column(time_column)
        conds = []
        if dr.start:
            conds.append(exp.GTE(this=col.copy(), expression=exp.Literal.string(dr.start)))
        if dr.end:
            conds.append(exp.LTE(this=col.copy(), expression=exp.Literal.string(dr.end)))
        cond = conds[0] if len(conds) == 1 else exp.and_(*conds)
        select.where(cond, append=True, copy=False)
        return select.sql(dialect=dialect)
    except Exception:      # noqa: BLE001 — never let filtering break a query
        return sql


def run_with_date_filter(warehouse, sql: str, time_column: str | None,
                         dr: "DateRange | None"):
    """Run sql with the date range applied, but only where it makes sense.

    If the widget's tables don't contain the time column, the filtered query
    fails to bind — so we fall back to the original, unfiltered query. This lets
    a global date range apply to time-based widgets and be ignored by the rest.
    """
    filtered = apply_date_filter(sql, time_column, dr, getattr(warehouse, "dialect", "duckdb"))
    if filtered == sql:
        return warehouse.query(sql)
    try:
        return warehouse.query(filtered)
    except Exception:      # noqa: BLE001 — time column not in this widget; skip the filter
        return warehouse.query(sql)
