"""Ground-truth labels for the PIT eval (fixed labelling rule).

entry = Close on the last trading day strictly before as_of.
exit  = Close on the 30th trading day counting as_of's trading day as day 1.
excess = (exit/entry - 1) - (SPY exit/entry - 1) over the same dates.
Label "BULLISH" if excess > 0.02, "BEARISH" if excess < -0.02, else "HOLD".

This is the ONLY module that calls data.load_full (it reads future data).
"""
import importlib

import pandas as pd

from evals.pit.cases import BENCHMARK

THRESH = 0.02


def label_case(case: dict, frames: dict | None = None) -> dict:
    d = importlib.import_module("evals.pit.data")  # lazy: data.py is written separately
    frames = {} if frames is None else frames

    def px(t):
        if t not in frames:
            frames[t] = d.load_full(t)["Close"]
        return frames[t]

    s, b = px(case["ticker"]), px(BENCHMARK)
    i = int(s.index.searchsorted(pd.Timestamp(case["as_of"])))  # as_of's trading day (day 1)
    if i < 1 or i + 29 >= len(s):
        raise ValueError(f"not enough history around {case['id']}")
    entry, exit_ = s.index[i - 1], s.index[i + 29]
    excess = float(s[exit_] / s[entry] - b[exit_] / b[entry])  # (s ret) - (b ret)
    label = "BULLISH" if excess > THRESH else "BEARISH" if excess < -THRESH else "HOLD"
    return {"label": label, "excess_return": excess,
            "entry_date": str(entry.date()), "exit_date": str(exit_.date())}
