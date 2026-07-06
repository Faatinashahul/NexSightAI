"""Assistant service — ask anything about a dataset.

A question becomes: SQL (via the agent), the resulting rows, a short natural-
language answer that interprets them, and a suggested chart the UI can choose to
render. Works over a single source or a group (joins handled by the SQL agent).
"""
from __future__ import annotations

from pydantic import BaseModel

from app.application.charts import infer_chart, json_safe
from app.application.explainer import WidgetInsight
from app.application.sql_agent import SqlAgent, SqlGenerationError
from app.domain.dashboard import ChartType
from app.ports import AnalyticsWarehouse


class AssistantError(Exception):
    pass


class ChartSuggestion(BaseModel):
    chart_type: ChartType
    encoding: dict


class AssistantAnswer(BaseModel):
    answer: str
    sql: str
    columns: list[str]
    rows: list[dict]
    chart: ChartSuggestion | None = None


class AssistantService:
    def __init__(self, sql_agent: SqlAgent, warehouse: AnalyticsWarehouse,
                 insight: WidgetInsight, preview_limit: int = 200):
        self._sql = sql_agent
        self._wh = warehouse
        self._insight = insight
        self._limit = preview_limit

    def ask(self, dataset_id: str, question: str, date_range=None,
            time_column: str | None = None) -> AssistantAnswer:
        try:
            gq = self._sql.generate(dataset_id, question)
        except SqlGenerationError as exc:
            raise AssistantError(str(exc))

        from app.application.date_filter import apply_date_filter
        filtered = apply_date_filter(gq.sql, time_column, date_range, self._wh.dialect)
        try:
            result = self._wh.query(filtered)
            sql = filtered
        except Exception:      # noqa: BLE001 — time column not in this query; drop the filter
            result = self._wh.query(gq.sql)
            sql = gq.sql
        rows = [{k: json_safe(v) for k, v in r.items()} for r in result.rows[:self._limit]]
        answer = self._insight.describe(question, result.columns, result.rows)

        chart = None
        if result.rows:
            ct, encoding = infer_chart(None, result.columns, result.rows, hint=question)
            # a single scalar reads better as text than a chart
            if not (ct is ChartType.kpi and len(result.rows) == 1):
                chart = ChartSuggestion(chart_type=ct, encoding=encoding)

        return AssistantAnswer(answer=answer, sql=sql, columns=result.columns,
                               rows=rows, chart=chart)
