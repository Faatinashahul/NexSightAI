"""Small shared helpers used by widget building and the assistant."""
from __future__ import annotations

import datetime as dt

from app.domain.dashboard import ChartType


def json_safe(v):
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return str(v)


_TIME_HINTS = ("trend", "over time", "by month", "by day", "by week", "by year",
               "timeline", "monthly", "daily", "weekly", "growth")
_SHARE_HINTS = ("share", "composition", "proportion", "percentage", "percent",
                "breakdown", "split", "distribution of", "make up")
_REL_HINTS = ("correlat", "relationship", " vs ", "versus", "scatter", "against")


def _is_time_name(name: str) -> bool:
    n = name.lower()
    return any(k in n for k in ("date", "month", "period", "time", "year", "day", "week", "quarter"))


def _numeric_col(rows: list[dict], col: str) -> bool:
    for r in rows:
        v = r.get(col)
        if v is not None:
            return isinstance(v, (int, float)) and not isinstance(v, bool)
    return False


def infer_chart(requested: ChartType | None, columns: list[str], rows: list[dict],
                hint: str = "") -> tuple[ChartType, dict]:
    """Pick a chart type + encoding from a query's result shape and the request.

    The hint (the user's question) nudges toward line for trends, pie/donut for
    shares, and scatter for relationships, so the chart matches what was asked.
    """
    if not columns:
        return ChartType.table, {}

    if requested and requested is not ChartType.decision:
        if requested is ChartType.kpi:
            return requested, {"value": columns[0]}
        if len(columns) >= 2:
            return requested, {"x": columns[0], "y": columns[1]}
        return requested, {"value": columns[0]}

    h = (hint or "").lower()

    if len(columns) == 1:
        return (ChartType.kpi, {"value": columns[0]}) if len(rows) <= 1 \
            else (ChartType.table, {})

    if len(columns) == 2:
        x, y = columns[0], columns[1]
        enc = {"x": x, "y": y}
        if _is_time_name(x) or any(k in h for k in _TIME_HINTS):
            return ChartType.line, enc
        if any(k in h for k in _REL_HINTS) and _numeric_col(rows, x) and _numeric_col(rows, y):
            return ChartType.scatter, enc
        if any(k in h for k in _SHARE_HINTS) and len(rows) <= 12:
            return ChartType.donut, enc
        if len(rows) > 18:                    # many categories read better horizontally
            return ChartType.hbar, enc
        return ChartType.bar, enc

    return ChartType.table, {}
