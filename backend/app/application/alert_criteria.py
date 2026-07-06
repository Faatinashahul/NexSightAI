"""Turns a natural-language alert condition into a validated query.

Reuses the SQL agent's full machinery (schema grounding, dry-run validation,
dialect-quoting normalization, repair loop) instead of a parallel pipeline —
the only difference is the SHAPE we ask for: exactly one row, one `triggered`
column, so evaluating an alert later is just "run this query, check the
column" regardless of how complex the original English condition was.
"""
from __future__ import annotations

from app.application.sql_agent import SqlAgent, SqlGenerationError


class AlertCriteriaError(Exception):
    pass


class AlertCriteriaAgent:
    def __init__(self, sql_agent: SqlAgent):
        self._sql = sql_agent

    def build(self, dataset_id: str, description: str) -> str:
        """Return a validated SQL query for this condition, or raise with a
        clear reason (so a bad description fails at alert-creation time, not
        silently every time the alert is later evaluated)."""
        request = (
            f'Write a query that checks whether this condition is currently '
            f'true: "{description.strip()}"\n\n'
            'Return EXACTLY one row with EXACTLY one column named `triggered`, '
            'containing 1 if the condition holds right now and 0 otherwise — '
            'use CASE WHEN (...) THEN 1 ELSE 0 END, not the raw metric value. '
            'If the condition compares against a prior period (e.g. "spike '
            'compared to last month"), compute both periods with a CTE or '
            'subquery and compare them in the CASE WHEN.'
        )
        try:
            gq = self._sql.generate(dataset_id, request)
        except SqlGenerationError as exc:
            raise AlertCriteriaError(
                f"Couldn't turn that into a check: {exc}. Try phrasing it "
                f"around a specific column or comparison.")
        except Exception as exc:      # noqa: BLE001 — e.g. LLM/provider failure
            raise AlertCriteriaError(
                f"Couldn't reach the model to build that check: {exc}. Try again shortly.")
        return gq.sql
