"""Planner agent (use-case).

Turns a natural-language request + the dataset's semantics into a DashboardPlan:
a set of widget intents (chart type + the question each answers). Intent only —
no SQL, no layout. The SQL agent turns the questions into queries downstream.

Grounded in the semantic layer so it references only real columns; validates the
model's output against the known schema; falls back to a deterministic heuristic
plan when the model is unavailable. Depends only on ports.
"""
from __future__ import annotations

import json
import logging

from app.domain.dashboard import ChartType, DashboardPlan, WidgetIntent
from app.ports import LLMProvider, SemanticStore

log = logging.getLogger(__name__)

PLANNER_SYSTEM = """\
You design an analytical dashboard from a user's goal and a dataset's schema.
Pick 3 to 6 widgets that together answer the goal, using ONLY the columns given.

Choose chart types sensibly:
- "kpi": one headline number (a measure aggregated over everything)
- "line": a measure trended over the time column
- "bar": a measure compared across a dimension
- "pie": composition / share across a small dimension
- "table": a detail listing

For each widget write a short, concrete "question" in plain English that a SQL
generator can answer from these columns (e.g. "total repair cost by ward").

Respond with ONLY this JSON object:
{
  "title": "string",
  "domain": "string",
  "objective": "string",
  "widgets": [
    {"title": "string", "chart_type": "kpi|line|bar|pie|table",
     "question": "string", "measures": ["col"], "dimensions": ["col"],
     "time_grain": "month|week|day|null"}
  ]
}
Use only column names that appear in the schema. Do not invent columns.
"""


class PlannerError(Exception):
    pass


class PlannerAgent:
    def __init__(self, llm: LLMProvider, store: SemanticStore):
        self._llm = llm
        self._store = store

    def plan(self, dataset_id: str, request: str) -> DashboardPlan:
        semantics = self._store.get_semantic(dataset_id)
        if not semantics:
            raise PlannerError("No semantics for this data source — run /understand first")
        try:
            raw = self._llm.generate(_user_prompt(semantics, request),
                                     system=PLANNER_SYSTEM, temperature=0.3, json_mode=True)
            data = _parse_json(raw.text)
            plan = self._build(dataset_id, semantics, data, request)
            if plan.widgets:
                return plan
            log.warning("planner produced no usable widgets; using heuristic")
        except Exception as exc:  # noqa: BLE001
            log.warning("planner LLM failed (%s); using heuristic", exc)
        return self._heuristic(dataset_id, semantics, request)

    def _build(self, dataset_id: str, semantics: dict, data: dict, request: str) -> DashboardPlan:
        known = _all_columns(semantics)
        widgets: list[WidgetIntent] = []
        for w in data.get("widgets", []):
            question = (w.get("question") or "").strip()
            if not question:
                continue
            widgets.append(WidgetIntent(
                title=w.get("title") or question,
                chart_type=_coerce_chart(w.get("chart_type")),
                question=question,
                measures=[m for m in w.get("measures", []) if m in known],
                dimensions=[d for d in w.get("dimensions", []) if d in known],
                time_grain=w.get("time_grain") if w.get("time_grain") not in ("null", None) else None,
            ))
        return DashboardPlan(
            data_source_id=dataset_id,
            title=data.get("title") or request,
            domain=data.get("domain") or semantics.get("domain"),
            objective=data.get("objective"),
            widgets=widgets, source="llm")

    def _heuristic(self, dataset_id: str, semantics: dict, request: str) -> DashboardPlan:
        measures, dimensions, time_col = _roles(semantics)
        widgets: list[WidgetIntent] = []

        for m in measures[:2]:
            widgets.append(WidgetIntent(title=f"Total {m}", chart_type=ChartType.kpi,
                                        question=f"total {m}", measures=[m]))
        if time_col and measures:
            m = measures[0]
            widgets.append(WidgetIntent(
                title=f"{m} over time", chart_type=ChartType.line,
                question=f"{m} by month using {time_col}",
                measures=[m], time_grain="month"))
        for d in dimensions[:2]:
            m = measures[0] if measures else None
            q = f"{m} by {d}" if m else f"count of records by {d}"
            widgets.append(WidgetIntent(
                title=(f"{m} by {d}" if m else f"records by {d}"),
                chart_type=ChartType.bar, question=q,
                measures=[m] if m else [], dimensions=[d]))

        if not widgets:  # no measures/dimensions detected — fall back to a listing
            widgets.append(WidgetIntent(title="Records", chart_type=ChartType.table,
                                        question="list the first 20 rows"))
        return DashboardPlan(
            data_source_id=dataset_id, title=request,
            domain=semantics.get("domain"), objective=request,
            widgets=widgets, source="heuristic")


# --- helpers ---

def _user_prompt(semantics: dict, request: str) -> str:
    from app.application.sql_prompts import build_schema_block
    return f"SCHEMA:\n{build_schema_block(semantics)}\n\nGOAL:\n{request}"


def _all_columns(semantics: dict) -> set[str]:
    return {c["name"] for t in semantics.get("tables", []) for c in t.get("columns", [])}


def _roles(semantics: dict) -> tuple[list[str], list[str], str | None]:
    measures, dimensions, time_col = [], [], None
    for t in semantics.get("tables", []):
        for c in t.get("columns", []):
            role = c.get("role")
            if role == "measure":
                measures.append(c["name"])
            elif role == "dimension":
                dimensions.append(c["name"])
            elif role == "time" and time_col is None:
                time_col = c["name"]
    return measures, dimensions, time_col


def _coerce_chart(value) -> ChartType:
    try:
        return ChartType(value)
    except (ValueError, TypeError):
        return ChartType.bar


def _parse_json(text: str) -> dict:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("```", 2)[1].removeprefix("json").strip()
    return json.loads(t)
