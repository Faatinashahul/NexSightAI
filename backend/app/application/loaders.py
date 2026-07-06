"""Loaders turn uploaded bytes into a DataFrame for validation and staging.

Handles the tabular formats analysts actually have: CSV, TSV, Excel, Parquet,
and JSON — including *semi-structured* JSON with nested objects and arrays,
which are flattened to dotted columns so messy API payloads load cleanly.
"""
from __future__ import annotations

import io
import json as _json

import pandas as pd

from app.domain.ingestion import SourceType


def read_to_dataframe(source_type: SourceType, data: bytes) -> pd.DataFrame:
    if source_type is SourceType.csv:
        return _read_csv(data, sep=",")
    if source_type is SourceType.tsv:
        return _read_csv(data, sep="\t")
    if source_type is SourceType.excel:
        return pd.read_excel(io.BytesIO(data), sheet_name=0)
    if source_type is SourceType.parquet:
        return pd.read_parquet(io.BytesIO(data))
    if source_type is SourceType.json:
        return _read_json(data)
    raise ValueError(f"Unsupported source type: {source_type}")


def _read_csv(data: bytes, sep: str) -> pd.DataFrame:
    try:
        return pd.read_csv(io.BytesIO(data), sep=sep)
    except UnicodeDecodeError:
        return pd.read_csv(io.BytesIO(data), sep=sep, encoding="latin-1")


def _read_json(data: bytes) -> pd.DataFrame:
    text = data.decode("utf-8", errors="replace").strip()
    records = _extract_records(text)
    # Flatten nested objects to dotted columns; JSON-encode any remaining
    # nested lists so semi-structured data always lands as clean columns.
    df = pd.json_normalize(records, sep=".")
    for col in df.columns:
        if df[col].apply(lambda v: isinstance(v, (list, dict))).any():
            df[col] = df[col].apply(
                lambda v: _json.dumps(v) if isinstance(v, (list, dict)) else v)
    return df


def _extract_records(text: str) -> list:
    """Find the list of records inside common JSON shapes, else newline-JSON."""
    try:
        parsed = _json.loads(text)
    except _json.JSONDecodeError:
        return [_json.loads(line) for line in text.splitlines() if line.strip()]

    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict):
        # a wrapper like {"data": [...]} / {"results": [...]}
        for key in ("data", "records", "rows", "results", "items", "features"):
            if isinstance(parsed.get(key), list):
                return parsed[key]
        return [parsed]  # single object -> one row
    return [{"value": parsed}]
