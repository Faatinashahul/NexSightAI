"""Data group: several uploaded sources bundled into one use-case.

Understanding runs across all member tables at once, so the semantic layer can
surface cross-file relationships, and the SQL agent can join across them.
"""
from __future__ import annotations

import datetime as dt
import uuid

from pydantic import BaseModel, Field


class DataGroup(BaseModel):
    id: str = Field(default_factory=lambda: f"grp_{uuid.uuid4().hex[:8]}")
    org_id: str
    name: str
    member_ids: list[str]
    created_at: dt.datetime = Field(default_factory=lambda: dt.datetime.now(dt.UTC))
