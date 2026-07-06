"""Recommendation agent.

Given a detected situation (an anomaly, optionally with a likely driver), suggests
a concrete next action. Heuristic by default so it always works; if an LLM is
present it narrates a sharper, context-aware suggestion.
"""
from __future__ import annotations


class RecommendationAgent:
    def __init__(self, llm=None):
        self._llm = llm

    def recommend(self, *, metric: str, direction: str, driver_table: str | None,
                  summary: str) -> str:
        heuristic = self._heuristic(metric, direction, driver_table)
        if self._llm is None:
            return heuristic
        try:
            prompt = (
                "You are a decision advisor. Given this finding, give ONE short, "
                "concrete recommended action (max 2 sentences). No preamble.\n\n"
                f"Finding: {summary}\nMetric: {metric} moved {direction}."
                + (f"\nLikely driver: activity in the '{driver_table}' table." if driver_table else ""))
            out = self._llm.generate(prompt, temperature=0.2).strip()
            return out or heuristic
        except Exception:      # noqa: BLE001
            return heuristic

    @staticmethod
    def _heuristic(metric: str, direction: str, driver_table: str | None) -> str:
        if driver_table:
            if direction == "high":
                return (f"The rise in {metric} tracks activity in “{driver_table}”. "
                        f"If it's beneficial, repeat what drove “{driver_table}” in that period; "
                        f"if not, investigate “{driver_table}” for the cause.")
            return (f"The drop in {metric} coincides with “{driver_table}”. "
                    f"Check “{driver_table}” for a change (a gap, an outage, a policy shift) "
                    f"that period and address it.")
        if direction == "high":
            return (f"{metric} spiked without an obvious driver in the other tables — "
                    "confirm it's real (not a data glitch), then look for an external cause.")
        return (f"{metric} dropped without an obvious driver — check for missing data or a "
                "process change in that period before acting.")
