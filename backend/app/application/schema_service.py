"""Schema Understanding agent (use-case).

Pipeline: profile (deterministic) -> LLM interprets (roles, meaning, joins,
domain) -> merge LLM output onto the profiled facts, dropping anything the model
invented -> save via the SemanticStore port. If the LLM is unavailable or returns
unparseable output, falls back to a deterministic heuristic so the step never
hard-fails.

Depends only on ports (AnalyticsWarehouse, LLMProvider, SemanticStore).
"""
from __future__ import annotations

import json
import logging

from app.application.profiler import TableProfiler
from app.application.prompts import SCHEMA_SYSTEM_PROMPT, build_user_payload
from app.domain.profiling import ColumnProfile, TableProfile
from app.domain.semantics import (
    ColumnRole,
    Relationship,
    SemanticColumn,
    SemanticKnowledge,
    SemanticTable,
)
from app.ports import AnalyticsWarehouse, LLMProvider, SemanticStore

log = logging.getLogger(__name__)


class SchemaUnderstandingService:
    def __init__(self, warehouse: AnalyticsWarehouse, llm: LLMProvider,
                 store: SemanticStore, profiler: TableProfiler | None = None):
        self._llm = llm
        self._store = store
        self._profiler = profiler or TableProfiler(warehouse)

    def understand(self, data_source_id: str, table: str) -> SemanticKnowledge:
        """Single-table understanding (one data source == one table for the MVP)."""
        return self.understand_tables(data_source_id, [table])

    def understand_tables(self, dataset_id: str, tables: list[str]) -> SemanticKnowledge:
        profiles = [self._profiler.profile(t) for t in tables]
        knowledge = self._infer(dataset_id, profiles)
        self._store.save_semantic(dataset_id, knowledge.model_dump(mode="json"))
        return knowledge

    # --- inference ---

    def _infer(self, dataset_id: str, profiles: list[TableProfile]) -> SemanticKnowledge:
        try:
            result = self._llm.generate(
                build_user_payload(profiles),
                system=SCHEMA_SYSTEM_PROMPT, temperature=0.1, json_mode=True,
                # A business term per column, across every table, needs real
                # room — a wide real-world table (40+ columns, e.g. open civic
                # data) can otherwise get truncated (or, with models that spend
                # part of the budget on internal reasoning, return no visible
                # text at all) at the default token limit.
                max_tokens=8192)
            data = _parse_json(result.text)
            return self._merge(dataset_id, profiles, data)
        except Exception as exc:  # noqa: BLE001 — degrade, don't fail the step
            log.warning("LLM semantic inference failed (%s); using heuristic", exc)
            return self._heuristic(dataset_id, profiles)

    def _merge(self, dataset_id: str, profiles: list[TableProfile], data: dict) -> SemanticKnowledge:
        llm_tables = {t.get("table"): t for t in data.get("tables", [])}
        sem_tables: list[SemanticTable] = []

        for p in profiles:
            lt = llm_tables.get(p.table, {})
            llm_cols = {c.get("name"): c for c in lt.get("columns", [])}
            cols = []
            for cp in p.columns:
                lc = llm_cols.get(cp.name, {})
                cols.append(SemanticColumn(
                    name=cp.name,
                    data_type=cp.data_type,                 # fact, from profiling
                    role=_coerce_role(lc.get("role"), cp),  # interpretation, validated
                    business_term=lc.get("business_term"),
                    distinct_count=cp.distinct_count,       # fact
                    nullable=cp.null_ratio > 0))            # fact
            real = {c.name for c in p.columns}
            pk = [c for c in lt.get("primary_key", []) if c in real]
            sem_tables.append(SemanticTable(
                table=p.table, primary_key=pk, columns=cols,
                row_count=p.row_count, domain_hint=lt.get("domain_hint")))

        valid = {f"{p.table}.{c.name}" for p in profiles for c in p.columns}
        rels = [
            Relationship(left=r["left"], right=r["right"],
                         kind=r.get("kind", "many_to_one"))
            for r in data.get("relationships", [])
            if r.get("left") in valid and r.get("right") in valid   # drop hallucinations
        ]
        terms = {c.name: c.business_term for t in sem_tables for c in t.columns
                 if c.business_term}
        return SemanticKnowledge(
            data_source_id=dataset_id, domain=data.get("domain"),
            tables=sem_tables, relationships=rels, business_terms=terms, source="llm")

    def _heuristic(self, dataset_id: str, profiles: list[TableProfile]) -> SemanticKnowledge:
        sem_tables = []
        for p in profiles:
            cols = [SemanticColumn(name=cp.name, data_type=cp.data_type,
                                   role=_heuristic_role(cp),
                                   distinct_count=cp.distinct_count,
                                   nullable=cp.null_ratio > 0) for cp in p.columns]
            # a column unique across all rows is a plausible primary key
            pk = next((cp.name for cp in p.columns
                       if cp.distinct_count == p.row_count and p.row_count > 0), None)
            sem_tables.append(SemanticTable(table=p.table, primary_key=[pk] if pk else [],
                                            columns=cols, row_count=p.row_count))
        return SemanticKnowledge(data_source_id=dataset_id, tables=sem_tables,
                                 source="heuristic")


# --- helpers ---

def _parse_json(text: str) -> dict:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("```", 2)[1].removeprefix("json").strip()
    return json.loads(t)


def _coerce_role(value, cp: ColumnProfile) -> ColumnRole:
    try:
        return ColumnRole(value)
    except (ValueError, TypeError):
        return _heuristic_role(cp)


def _heuristic_role(cp: ColumnProfile) -> ColumnRole:
    t = cp.data_type
    if t in ("DATE", "TIMESTAMP"):
        return ColumnRole.time
    if t in ("INTEGER", "FLOAT"):
        if cp.name.lower().endswith("id") or cp.name.lower() == "id":
            return ColumnRole.identifier
        return ColumnRole.measure
    return ColumnRole.dimension
