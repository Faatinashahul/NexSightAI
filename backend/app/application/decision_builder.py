"""Decision builder.

Turns a decision goal plus the supporting data into a short recommendation that
the decision widget displays. LLM when available, with a deterministic heuristic
(pick the leading option by the main measure) as the fallback.
"""
from __future__ import annotations

from app.ports import LLMProvider

DECISION_SYSTEM = (
    "You are a decision advisor. Given a goal and supporting data, give ONE clear "
    "recommendation in 1-2 sentences, citing the numbers that justify it. "
    "Be decisive. No preamble, no markdown."
)


class DecisionBuilder:
    def __init__(self, llm: LLMProvider):
        self._llm = llm

    def recommend(self, goal: str, columns: list[str], rows: list[dict]) -> str:
        if not rows:
            return "Not enough data to make a recommendation yet."
        try:
            return self._llm.generate(
                _prompt(goal, columns, rows),
                system=DECISION_SYSTEM, temperature=0.3, max_tokens=200).text.strip()
        except Exception:  # noqa: BLE001
            return self._heuristic(goal, columns, rows)

    @staticmethod
    def _heuristic(goal: str, columns: list[str], rows: list[dict]) -> str:
        if len(columns) >= 2:
            label, value = columns[0], columns[1]
            numeric = [r for r in rows if isinstance(r.get(value), (int, float))]
            if numeric:
                top = max(numeric, key=lambda r: r[value])
                total = sum(r[value] for r in numeric)
                share = f", about {top[value] / total:.0%} of the total" if total else ""
                return (f"Prioritize {top[label]}: it has the highest {value} "
                        f"at {top[value]:,}{share}. Focus resources there first.")
        return f"Based on the available data, start with the top result for: {goal}."


def _prompt(goal: str, columns: list[str], rows: list[dict]) -> str:
    return (f"Goal: {goal}\nColumns: {', '.join(columns)}\n"
            f"Supporting data (up to 20 rows): {rows[:20]}\n\nYour recommendation:")
