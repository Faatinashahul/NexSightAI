"""The output of the SQL agent: a validated, dialect-native query plus a
plain-English description of what it computes (always surfaced, never hidden).
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class GeneratedQuery(BaseModel):
    sql: str
    description: str
    referenced_tables: list[str] = Field(default_factory=list)
    params: dict[str, str] = Field(default_factory=dict)   # name -> type (for future filters)
