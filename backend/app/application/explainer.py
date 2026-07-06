"""Widget explanations.

Two kinds, matching the two icons on each widget:
- rationale ("why this widget"): a cheap, deterministic sentence generated at
  creation time from the chart type and fields. No LLM, no data needed.
- insight ("what the data shows"): computed on demand from the widget's actual
  rows. Uses the LLM when available, with a heuristic fallback so it still says
  something useful offline.
"""
from __future__ import annotations

from app.domain.dashboard import ChartType
from app.ports import LLMProvider

INSIGHT_SYSTEM = (
    "You explain what a single chart's data reveals, in 1-2 plain sentences. "
    "Be concrete and reference the actual numbers. No preamble, no markdown."
)


def widget_rationale(title: str, chart_type: ChartType, encoding: dict) -> str:
    x, y = encoding.get("x"), encoding.get("y")
    ct = chart_type
    if ct is ChartType.kpi:
        return f"Tracks {encoding.get('value', 'a key total')} as a single headline figure to watch."
    if ct in (ChartType.line, ChartType.area):
        return f"Shows how {y} moves over time so you can spot trends and turning points."
    if ct in (ChartType.bar, ChartType.hbar):
        return f"Compares {y} across {x} to surface the biggest and smallest contributors."
    if ct in (ChartType.pie, ChartType.donut):
        return f"Breaks down {y} by {x} to show how the total is composed."
    if ct is ChartType.scatter:
        return f"Plots {x} against {y} to reveal any relationship between them."
    if ct is ChartType.decision:
        return "Summarizes the data into a single recommended course of action."
    return f"Lists the underlying rows behind “{title}” for detail and verification."


class WidgetInsight:
    def __init__(self, llm: LLMProvider):
        self._llm = llm

    def describe(self, title: str, columns: list[str], rows: list[dict]) -> str:
        if not rows:
            return "This widget currently has no data to interpret."
        try:
            return self._llm.generate(
                _insight_prompt(title, columns, rows),
                system=INSIGHT_SYSTEM, temperature=0.3, max_tokens=160).text.strip()
        except Exception:  # noqa: BLE001
            return self._heuristic(columns, rows)

    @staticmethod
    def _heuristic(columns: list[str], rows: list[dict]) -> str:
        if len(columns) >= 2:
            label, value = columns[0], columns[1]
            numeric = [r for r in rows if isinstance(r.get(value), (int, float))]
            if numeric:
                top = max(numeric, key=lambda r: r[value])
                total = sum(r[value] for r in numeric)
                share = f" ({top[value] / total:.0%} of the total)" if total else ""
                return (f"{top[label]} leads on {value} at "
                        f"{top[value]:,}{share}, across {len(rows)} {label} values.")
        first = columns[0] if columns else "value"
        return f"Shows {len(rows)} rows of {first}."


def _insight_prompt(title: str, columns: list[str], rows: list[dict]) -> str:
    preview = rows[:20]
    return (f"Chart: {title}\nColumns: {', '.join(columns)}\n"
            f"Rows (up to 20): {preview}\n\nWhat does this data show?")
