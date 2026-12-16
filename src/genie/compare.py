"""Result-set comparison for the Genie benchmark (order-insensitive, column-name-insensitive, numeric tolerance).

A benchmark passes when Genie's result has the same number of rows as the expected SQL and every expected row can
be matched (value by value) to a row Genie returned. Genie may add extra columns; fractions vs percentages are
tolerated (0.931 vs 93.1). Tolerance: 0.5 % relative.
"""
from __future__ import annotations

import datetime as dt
import math

import pandas as pd

REL_TOL = 0.005


def normalize(df: pd.DataFrame) -> list[list]:
    rows = []
    for r in df.itertuples(index=False):
        vals = []
        for v in r:
            if v is None or (isinstance(v, float) and math.isnan(v)):
                vals.append("null")
            elif isinstance(v, (dt.date, dt.datetime, pd.Timestamp)):
                vals.append(str(v)[:10])
            elif isinstance(v, bool):
                vals.append(str(v))
            else:
                try:
                    vals.append(float(v))
                except (TypeError, ValueError):
                    vals.append(str(v))
        rows.append(vals)
    return rows


def _num_eq(a: float, b: float) -> bool:
    tol = lambda x: max(1e-6, REL_TOL * abs(x))
    return abs(a - b) <= tol(a) or abs(a * 100 - b) <= tol(a * 100)


def _row_contains(got: list, exp: list) -> bool:
    pool = list(got)
    for v in exp:
        hit = next((i for i, x in enumerate(pool)
                    if (isinstance(v, float) and isinstance(x, float) and _num_eq(v, x)) or (str(v) == str(x))), None)
        if hit is None:
            return False
        pool.pop(hit)
    return True


def results_match(expected: pd.DataFrame, got: pd.DataFrame) -> tuple[bool, str]:
    if len(expected) != len(got):
        return False, f"row count {len(got)} vs expected {len(expected)}"
    e_rows, g_rows = normalize(expected), normalize(got)
    unmatched = [e for e in e_rows if not any(_row_contains(g, e) for g in g_rows)]
    return (not unmatched, "ok" if not unmatched else f"{len(unmatched)} expected rows not found, e.g. {unmatched[0]}")
