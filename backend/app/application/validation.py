"""Validation engine (business logic, no infrastructure).

Operates on an in-memory DataFrame, returns a ValidationReport plus the
BigQuery/DuckDB-safe column renaming the loader applies before staging.
"""
from __future__ import annotations

import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

from app.domain.ingestion import (
    ColumnInfo,
    Severity,
    ValidationIssue,
    ValidationReport,
)

_INVALID = re.compile(r"[^0-9a-zA-Z_]")


def normalize_column(name: str, used: set[str]) -> str:
    """Return a warehouse-safe, unique column name (works for DuckDB and BigQuery)."""
    cleaned = _INVALID.sub("_", str(name).strip()).strip("_").lower()
    cleaned = re.sub(r"_+", "_", cleaned) or "col"
    if cleaned[0].isdigit():
        cleaned = f"_{cleaned}"
    candidate, n = cleaned, 1
    while candidate in used:
        candidate, n = f"{cleaned}_{n}", n + 1
    used.add(candidate)
    return candidate


def _infer_type(series: pd.Series) -> str:
    if ptypes.is_bool_dtype(series):
        return "BOOLEAN"
    if ptypes.is_integer_dtype(series):
        return "INTEGER"
    if ptypes.is_float_dtype(series):
        return "FLOAT"
    if ptypes.is_datetime64_any_dtype(series):
        return "TIMESTAMP"
    non_null = series.dropna()
    is_textual = ptypes.is_object_dtype(series) or ptypes.is_string_dtype(series)
    if not non_null.empty and is_textual:
        sample = non_null.sample(min(len(non_null), 1000), random_state=0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce", utc=False)
        if parsed.notna().mean() > 0.95:
            return "DATE" if (parsed.dt.normalize() == parsed).all() else "TIMESTAMP"
    return "STRING"


class ValidationEngine:
    def __init__(self, null_ratio_warn: float = 0.5, duplicate_row_warn: float = 0.01):
        self._null_warn = null_ratio_warn
        self._dup_warn = duplicate_row_warn

    def validate(self, df: pd.DataFrame) -> tuple[ValidationReport, dict[str, str]]:
        issues: list[ValidationIssue] = []
        rows, cols = int(df.shape[0]), int(df.shape[1])

        if rows == 0:
            issues.append(ValidationIssue(severity=Severity.error, code="empty_data",
                                          message="The source contains no rows."))
        if cols == 0:
            issues.append(ValidationIssue(severity=Severity.error, code="no_columns",
                                          message="The source contains no columns."))
        if rows == 0 or cols == 0:
            return ValidationReport(passed=False, row_count=rows,
                                    column_count=cols, issues=issues), {}

        used: set[str] = set()
        rename: dict[str, str] = {}
        infos: list[ColumnInfo] = []

        for original in df.columns:
            norm = normalize_column(original, used)
            rename[original] = norm

            if str(original).strip() == "" or str(original).lower().startswith("unnamed"):
                issues.append(ValidationIssue(
                    severity=Severity.warning, code="unnamed_column", column=norm,
                    message=f"Column '{original}' had no usable header; renamed to '{norm}'."))

            s = df[original]
            null_count = int(s.isna().sum())
            null_ratio = round(null_count / rows, 4)

            if null_ratio == 1.0:
                issues.append(ValidationIssue(severity=Severity.warning, code="all_null",
                              column=norm, message=f"Column '{norm}' is entirely null."))
            elif null_ratio >= self._null_warn:
                issues.append(ValidationIssue(severity=Severity.warning, code="high_null",
                              column=norm, message=f"Column '{norm}' is {null_ratio:.0%} null."))

            infos.append(ColumnInfo(source_name=str(original), name=norm,
                                    inferred_type=_infer_type(s),
                                    null_count=null_count, null_ratio=null_ratio))

        dup = int(df.duplicated().sum())
        if dup and dup / rows >= self._dup_warn:
            issues.append(ValidationIssue(severity=Severity.warning, code="duplicate_rows",
                          message=f"{dup} duplicate rows ({dup / rows:.1%} of total)."))

        passed = not any(i.severity is Severity.error for i in issues)
        return ValidationReport(passed=passed, row_count=rows, column_count=cols,
                                columns=infos, issues=issues), rename


def coerce_types(df: pd.DataFrame, columns) -> pd.DataFrame:
    """Cast columns to their inferred logical types before staging.

    Without this, dates parsed from CSV land in the warehouse as strings and
    time-based SQL (DATE_TRUNC, range filters) breaks. Operates on already-renamed
    columns (matching ColumnInfo.name).
    """
    for ci in columns:
        if ci.name not in df.columns:
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                if ci.inferred_type == "DATE":
                    df[ci.name] = pd.to_datetime(df[ci.name], errors="coerce").dt.date
                elif ci.inferred_type == "TIMESTAMP":
                    df[ci.name] = pd.to_datetime(df[ci.name], errors="coerce")
                elif ci.inferred_type == "INTEGER":
                    df[ci.name] = pd.to_numeric(df[ci.name], errors="coerce").astype("Int64")
                elif ci.inferred_type == "FLOAT":
                    df[ci.name] = pd.to_numeric(df[ci.name], errors="coerce")
        except Exception:  # noqa: BLE001 — keep the original column if a cast fails
            pass
    return df
