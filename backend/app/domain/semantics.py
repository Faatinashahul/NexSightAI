"""Semantic knowledge — the AI-derived understanding of a dataset.

Saved through the SemanticStore port (JSON locally, Firestore in the cloud).
Deterministic facts (names, types, cardinality) are filled from profiling;
the LLM contributes only interpretation (role, business meaning, joins, domain).
"""
from __future__ import annotations

import datetime as dt
from enum import Enum

from pydantic import BaseModel, Field


class ColumnRole(str, Enum):
    dimension = "dimension"     # categorical, used to group/filter
    measure = "measure"         # numeric fact, used to aggregate
    time = "time"               # date/timestamp, the time axis
    identifier = "identifier"   # key / id


class SemanticColumn(BaseModel):
    name: str
    data_type: str
    role: ColumnRole
    business_term: str | None = None
    distinct_count: int | None = None
    nullable: bool = True


class SemanticTable(BaseModel):
    table: str
    primary_key: list[str] = Field(default_factory=list)
    columns: list[SemanticColumn]
    row_count: int | None = None
    domain_hint: str | None = None


class Relationship(BaseModel):
    left: str                   # "table.column"
    right: str                  # "table.column"
    kind: str = "many_to_one"


class SemanticKnowledge(BaseModel):
    data_source_id: str
    domain: str | None = None
    tables: list[SemanticTable]
    relationships: list[Relationship] = Field(default_factory=list)
    business_terms: dict[str, str] = Field(default_factory=dict)
    generated_at: dt.datetime = Field(default_factory=lambda: dt.datetime.now(dt.UTC))
    source: str = "llm"         # "llm" | "heuristic" — how it was produced
