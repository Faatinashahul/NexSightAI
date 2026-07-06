"""Root-cause agent.

When a metric spikes in a window, this hunts for *why* by scanning the dataset's
OTHER tables for activity unusually concentrated in that same window — e.g. a
sales spike in March lines up with a burst of rows in a `discounts` table.

For each table it auto-detects a date column, then compares the table's row count
inside the window against what you'd expect if its rows were spread evenly across
the *dataset's overall active period*. A big "lift" is a candidate driver.

Deterministic (SQL + arithmetic), so it works without the model.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from app.domain.models import ColumnType

_DATE_TYPES = {ColumnType.date, ColumnType.timestamp}


@dataclass
class Driver:
    table: str
    lift: float
    period_count: int
    detail: str


@dataclass
class RootCauseReport:
    drivers: list[Driver] = field(default_factory=list)
    summary: str = ""

    @property
    def found(self) -> bool:
        return bool(self.drivers)


def _to_date(v) -> dt.date | None:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, str):
        try:
            return dt.date.fromisoformat(v[:10])
        except ValueError:
            return None
    return None


class RootCauseAgent:
    def __init__(self, warehouse, dataset_service):
        self._wh = warehouse
        self._ds = dataset_service

    def investigate(self, org_id: str, dataset_id: str, start: str, end: str,
                    exclude_table: str | None = None, min_lift: float = 1.5,
                    time_column: str | None = None) -> RootCauseReport:  # time_column ignored (auto-detected)
        resolved = self._ds.resolve(org_id, dataset_id)
        report = RootCauseReport()
        if resolved is None:
            report.summary = "No related tables to check."
            return report

        s, e = _to_date(start), _to_date(end)
        if s is None or e is None:
            report.summary = "The anomaly window isn't a date range, so there's nothing to trace."
            return report

        # date column per table + the dataset-wide active period
        table_dates: dict[str, tuple[str, dt.date, dt.date, int]] = {}
        g_lo = g_hi = None
        for table in resolved.tables:
            info = self._date_span(table)
            if info is None:
                continue
            tcol, lo, hi, total = info
            table_dates[table] = (tcol, lo, hi, total)
            g_lo = lo if g_lo is None else min(g_lo, lo)
            g_hi = hi if g_hi is None else max(g_hi, hi)

        if g_lo is None or g_hi is None:
            report.summary = "No dated tables to trace back through."
            return report
        global_days = (g_hi - g_lo).days + 1
        window_days = (e - s).days + 1
        if global_days <= 0 or window_days <= 0:
            return report

        for table, (tcol, lo, hi, total) in table_dates.items():
            if exclude_table and table == exclude_table:
                continue
            period = self._count_in(table, tcol, s, e)
            expected = total * (window_days / global_days)
            if expected <= 0:
                continue
            lift = round(period / expected, 1)
            if lift >= min_lift and period > 0:
                report.drivers.append(Driver(
                    table=table, lift=lift, period_count=period,
                    detail=f"{period} rows in the window vs ~{round(expected)} expected"))

        report.drivers.sort(key=lambda d: d.lift, reverse=True)
        if report.drivers:
            top = report.drivers[0]
            report.summary = (
                f"The change lines up with a burst of activity in “{top.table}” — "
                f"about {top.lift}× its usual level in this window. That's the most likely driver.")
        else:
            report.summary = ("Nothing in the other tables spikes in this window — "
                              "the change looks internal to this metric.")
        return report

    def _date_span(self, table: str):
        schema = self._wh.get_schema(table)
        cols = [c for s in schema for c in s.columns]
        date_col = next((c.name for c in cols if c.type in _DATE_TYPES), None)
        if date_col is None:
            return None
        qt, qc = self._wh.quote_identifier(table), self._wh.quote_identifier(date_col)
        try:
            r = self._wh.query(
                f"SELECT COUNT(*) AS total, MIN({qc}) AS lo, MAX({qc}) AS hi FROM {qt}").rows[0]
            lo, hi, total = _to_date(r["lo"]), _to_date(r["hi"]), int(r["total"] or 0)
            if lo is None or hi is None or total == 0:
                return None
            return date_col, lo, hi, total
        except Exception:      # noqa: BLE001
            return None

    def _count_in(self, table: str, tcol: str, s: dt.date, e: dt.date) -> int:
        qt, qc = self._wh.quote_identifier(table), self._wh.quote_identifier(tcol)
        try:
            return int(self._wh.query(
                f"SELECT COUNT(*) AS n FROM {qt} "
                f"WHERE {qc} BETWEEN '{s.isoformat()}' AND '{e.isoformat()}'").rows[0]["n"] or 0)
        except Exception:      # noqa: BLE001
            return 0
