"""Ingestion + profiling benchmark — the NVIDIA acceleration evidence.

DIOS's ingestion and profiling are plain pandas, so NVIDIA's cudf.pandas
accelerates them on a GPU with **zero code change**. Run this same script two
ways and compare the timings:

    # CPU baseline
    python benchmark.py path/to/311.csv

    # GPU-accelerated (identical code, cudf.pandas swaps pandas for cuDF)
    python -m cudf.pandas benchmark.py path/to/311.csv

The profiling step mirrors what the schema-understanding stage actually does:
one bounded pass computing per-column distinct counts, null counts, and a
group-by aggregate. That is the workload the GPU speeds up.
"""
from __future__ import annotations

import sys
import time

import pandas as pd


def _profile(df: pd.DataFrame) -> dict:
    """Representative profiling: the same shape of work the understand stage does."""
    stats = {}
    for col in df.columns:
        stats[col] = {
            "distinct": int(df[col].nunique()),
            "nulls": int(df[col].isna().sum()),
        }
    # a group-by aggregate on the first categorical-ish column, if any
    obj_cols = [c for c in df.columns if df[c].dtype == object]
    num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    if obj_cols and num_cols:
        df.groupby(obj_cols[0])[num_cols[0]].sum()
    return stats


def main(path: str) -> None:
    engine = "GPU (cudf.pandas)" if "cudf" in type(pd.DataFrame()).__module__ else "CPU (pandas)"
    print(f"engine: {engine}")

    t0 = time.perf_counter()
    df = pd.read_csv(path)
    t1 = time.perf_counter()
    _profile(df)
    t2 = time.perf_counter()

    rows = len(df)
    print(f"rows:            {rows:,}")
    print(f"read_csv:        {t1 - t0:8.2f} s")
    print(f"profile:         {t2 - t1:8.2f} s")
    print(f"total ingest:    {t2 - t0:8.2f} s")
    if rows:
        print(f"throughput:      {rows / (t2 - t0):,.0f} rows/s")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python benchmark.py <csv_path>   "
              "(prefix with `-m cudf.pandas` for GPU)")
        raise SystemExit(1)
    main(sys.argv[1])
