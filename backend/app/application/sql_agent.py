"""SQL agent (use-case).

generate -> validate -> (on failure) repair -> retry. Validation is layered:
  1. read-only prefix check
  2. structural parse (sqlglot): exactly one statement, no DML/DDL, and every
     referenced table is in the allowlist for this dataset (tenancy/safety)
  3. dry-run on the warehouse (EXPLAIN / BigQuery dry-run): catches unknown
     columns, type errors, bad joins — without running or costing anything
On any failure the exact problem is fed back to the model and it retries up to
`max_repairs` times. Depends only on ports.
"""
from __future__ import annotations

import json
import logging

import sqlglot
from sqlglot import exp

from app.application.sql_prompts import (
    SQL_SYSTEM_PROMPT,
    _quote_rule_for,
    build_repair_prompt,
    build_user_prompt,
)
from app.domain.query import GeneratedQuery
from app.ports import AnalyticsWarehouse, LLMProvider, SemanticStore

log = logging.getLogger(__name__)

_FORBIDDEN = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter)


class SqlGenerationError(Exception):
    pass


class SqlAgent:
    def __init__(self, warehouse: AnalyticsWarehouse, llm: LLMProvider,
                 store: SemanticStore, max_repairs: int = 2):
        self._wh = warehouse
        self._llm = llm
        self._store = store
        self._max_repairs = max_repairs

    def generate(self, dataset_id: str, request: str) -> GeneratedQuery:
        semantics = self._store.get_semantic(dataset_id)
        if not semantics:
            raise SqlGenerationError("No semantics for this data source — run /understand first")
        allowed = {t["table"] for t in semantics.get("tables", [])}

        system = SQL_SYSTEM_PROMPT.format(
            dialect=self._wh.dialect, quote_rule=_quote_rule_for(self._wh.dialect))
        user = build_user_prompt(semantics, request)
        prompt = user
        problem: str | None = None

        for _ in range(self._max_repairs + 1):
            raw = self._llm.generate(prompt, system=system, temperature=0.0, json_mode=True)
            gq, parse_err = _parse(raw.text)
            if not parse_err:
                gq.sql = _normalize_quoting(gq.sql, self._wh.dialect)
            if parse_err:
                problem = parse_err
            else:
                problem = self._validate(gq, allowed)
                if problem is None:
                    gq.referenced_tables = sorted(_tables(gq.sql, self._wh.dialect))
                    return gq
            prompt = build_repair_prompt(user, gq.sql if gq else "", problem,
                                         quote_rule=_quote_rule_for(self._wh.dialect))

        raise SqlGenerationError(problem or "Could not produce a valid query")

    def _validate(self, gq: GeneratedQuery, allowed: set[str]) -> str | None:
        head = gq.sql.lstrip().lower()
        if not (head.startswith("select") or head.startswith("with")):
            return "Only a single read-only SELECT/WITH statement is allowed."

        # structural: parse + no DML/DDL + table allowlist
        try:
            statements = sqlglot.parse(gq.sql, read=self._wh.dialect)
        except Exception as exc:  # noqa: BLE001
            return f"SQL did not parse: {exc}"
        if len(statements) != 1 or statements[0] is None:
            return "Provide exactly one SQL statement."
        stmt = statements[0]
        if any(stmt.find(kind) for kind in _FORBIDDEN):
            return "Only read-only queries are allowed."
        referenced = {t.name for t in stmt.find_all(exp.Table)}
        unknown = referenced - allowed
        if unknown:
            return (f"Query references tables not in this dataset: {sorted(unknown)}. "
                    f"Allowed: {sorted(allowed)}.")

        # dry-run: authoritative check for columns / types / syntax
        dr = self._wh.dry_run(gq.sql)
        if not dr.ok:
            return f"The database rejected the query: {dr.error}"
        return None


def _normalize_quoting(sql: str, dialect: str) -> str:
    """Re-render the model's SQL through the target dialect's own printer.

    Models occasionally quote an identifier or ALIAS in the wrong style for
    the dialect (e.g. AS "Created Date" for BigQuery, which is a genuine
    syntax error there — an alias must be an identifier, not a string
    literal). Rather than rely purely on the model following instructions,
    parse-then-reprint deterministically normalizes identifier/alias quoting
    to what the dialect actually accepts, while leaving real string literals
    (e.g. WHERE status = 'Open') untouched. If the SQL doesn't parse, the
    original text is returned unchanged and the normal validation/repair
    path reports the real problem.
    """
    try:
        tree = sqlglot.parse_one(sql, read=dialect)
        return tree.sql(dialect=dialect)
    except Exception:      # noqa: BLE001 — let validation surface the real error
        return sql


def _parse(text: str) -> tuple[GeneratedQuery | None, str | None]:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("```", 2)[1].removeprefix("json").strip()
    try:
        data = json.loads(t)
        sql = data["sql"].strip().rstrip(";")
        return GeneratedQuery(sql=sql, description=data.get("description", ""),
                              params=data.get("params", {}) or {}), None
    except Exception as exc:  # noqa: BLE001
        return None, f"Output was not valid JSON with an 'sql' field: {exc}"


def _tables(sql: str, dialect: str) -> set[str]:
    return {t.name for t in sqlglot.parse_one(sql, read=dialect).find_all(exp.Table)}
