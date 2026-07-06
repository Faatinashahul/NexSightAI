"""An alert rule: a threshold on a metric that the app checks on demand.

Deterministic by design — the metric is an aggregate over a column, so evaluation
is a single SQL query and a comparison, with no LLM in the loop.
"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, Field

Agg = Literal["count", "sum", "avg", "max", "min"]
Op = Literal[">", ">=", "<", "<=", "=="]


class Alert(BaseModel):
    id: str = Field(default_factory=lambda: f"alert_{uuid.uuid4().hex[:8]}")
    org_id: str
    dataset_id: str
    dashboard_id: str | None = None     # which dashboard this alert belongs to
                                        # (None = dataset-wide, shown everywhere)
    name: str
    agg: Agg = "count"
    column: str | None = None          # None for count(*)
    op: Op = ">"
    threshold: float = 0.0
    metric_sql: str | None = None       # if set, evaluate this widget query instead of agg/column
    widget_title: str | None = None     # which widget this alert watches

    # Natural-language condition (e.g. "alert me if noise complaints spike
    # compared to last month"). When set, `generated_sql` — produced once at
    # creation by the same SQL agent used for Ask — is what actually gets
    # evaluated: a query returning one row with one `triggered` column (1/0).
    # agg/column/op/threshold are unused for this kind of alert.
    description: str | None = None
    generated_sql: str | None = None

    created_at: dt.datetime = Field(default_factory=lambda: dt.datetime.now(dt.UTC))
