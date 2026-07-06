"""Deterministic profiling results — computed by the warehouse, never by the LLM.

These are the bounded statistics (counts, cardinality, ranges, a tiny sample)
that get sent to the model. Full table data never leaves the warehouse.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class ColumnProfile(BaseModel):
    name: str
    data_type: str                 # normalized logical type from the warehouse
    null_count: int
    null_ratio: float
    distinct_count: int | None = None
    min: str | None = None         # stringified for JSON safety (dates, etc.)
    max: str | None = None
    samples: list = Field(default_factory=list)


class TableProfile(BaseModel):
    table: str
    row_count: int
    columns: list[ColumnProfile]
    sample_rows: list[dict] = Field(default_factory=list)
