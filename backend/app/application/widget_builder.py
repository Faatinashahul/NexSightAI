"""Widget builder (use-case for the "Add widget" flow).

Takes the explicit fields the user picked (chart type, measures, dimensions, time
column) and builds the SQL deterministically — so the result columns always match
the encoding, which is more reliable than round-tripping known values through an
LLM. The query still passes the warehouse dry-run gate before it's accepted.

Dialect specifics (identifier quoting, DATE_TRUNC argument order) come from the
warehouse port, so this works on DuckDB and BigQuery alike.
"""
from __future__ import annotations

import uuid

from app.domain.catalog import WidgetRequest, catalog_entry
from app.domain.dashboard import ChartType, GridPos, WidgetSpec
from app.ports import AnalyticsWarehouse


class WidgetBuildError(Exception):
    pass


_GRAINS = {"month", "week", "day", "year", "quarter"}


class WidgetBuilder:
    def __init__(self, warehouse: AnalyticsWarehouse):
        self._wh = warehouse

    def build(self, table: str, req: WidgetRequest) -> WidgetSpec:
        self._validate_fields(req)
        sql, encoding = self._compose(table, req)

        dr = self._wh.dry_run(sql)
        if not dr.ok:
            raise WidgetBuildError(f"Generated query was rejected: {dr.error}")

        return WidgetSpec(
            id=f"w_{uuid.uuid4().hex[:8]}",
            title=req.title or self._default_title(req),
            chart_type=req.chart_type, sql=sql, encoding=encoding, grid=GridPos())

    # --- validation against the catalog rules ---

    def _validate_fields(self, req: WidgetRequest) -> None:
        entry = catalog_entry(req.chart_type)
        if not (entry.measures.min <= len(req.measures) <= entry.measures.max):
            raise WidgetBuildError(
                f"{entry.label} needs {entry.measures.min}-{entry.measures.max} measure(s)")
        if not (entry.dimensions.min <= len(req.dimensions) <= entry.dimensions.max):
            raise WidgetBuildError(
                f"{entry.label} needs {entry.dimensions.min}-{entry.dimensions.max} dimension(s)")
        if entry.needs_time and not req.time_column:
            raise WidgetBuildError(f"{entry.label} needs a time column")
        if req.time_grain not in _GRAINS:
            raise WidgetBuildError(f"Unsupported time grain: {req.time_grain}")

    # --- SQL composition ---

    def _compose(self, table: str, req: WidgetRequest) -> tuple[str, dict]:
        t = self._wh.quote_identifier(table)
        ct = req.chart_type

        if ct is ChartType.kpi:
            m = req.measures[0]
            return (f"SELECT SUM({self._q(m)}) AS {self._q(m)} FROM {t}", {"value": m})

        if ct in (ChartType.line, ChartType.area):
            m = req.measures[0]
            period = self._date_trunc(req.time_grain, req.time_column)
            return (f"SELECT {period} AS period, SUM({self._q(m)}) AS {self._q(m)} "
                    f"FROM {t} GROUP BY 1 ORDER BY 1", {"x": "period", "y": m})

        if ct in (ChartType.bar, ChartType.hbar, ChartType.pie, ChartType.donut):
            m, d = req.measures[0], req.dimensions[0]
            return (f"SELECT {self._q(d)}, SUM({self._q(m)}) AS {self._q(m)} "
                    f"FROM {t} GROUP BY {self._q(d)} ORDER BY 2 DESC "
                    f"LIMIT {int(req.limit)}", {"x": d, "y": m})

        if ct is ChartType.scatter:
            x, y = req.measures[0], req.measures[1]
            return (f"SELECT {self._q(x)}, {self._q(y)} FROM {t} "
                    f"LIMIT {int(req.limit) * 25}", {"x": x, "y": y})

        if ct is ChartType.table:
            cols = req.dimensions + req.measures
            select = ", ".join(self._q(c) for c in cols) if cols else "*"
            return (f"SELECT {select} FROM {t} LIMIT {int(req.limit)}", {})

        raise WidgetBuildError(f"Unsupported chart type: {ct}")

    def _date_trunc(self, grain: str, column: str | None) -> str:
        col = self._q(column or "")
        if self._wh.dialect == "bigquery":
            return f"DATE_TRUNC({col}, {grain.upper()})"
        return f"DATE_TRUNC('{grain}', {col})"          # duckdb / ansi

    def _q(self, name: str) -> str:
        return self._wh.quote_identifier(name)

    @staticmethod
    def _default_title(req: WidgetRequest) -> str:
        if req.chart_type is ChartType.kpi and req.measures:
            return f"Total {req.measures[0]}"
        if req.measures and req.dimensions:
            return f"{req.measures[0]} by {req.dimensions[0]}"
        if req.measures and req.time_column:
            return f"{req.measures[0]} over time"
        return req.chart_type.value.title()
