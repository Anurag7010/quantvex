"""Point-in-time price data for Benchmark v2. Nothing dated on/after as_of may leak into features."""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

# QV_PIT_END lets the forward test (evals/forward) read up to today; the benchmark uses the fixed default.
START, END = "2023-06-01", os.getenv("QV_PIT_END", "2025-09-30")
CACHE_DIR = Path(__file__).parent / "cache"


def load_full(ticker: str) -> pd.DataFrame:
    """Reads future data. Only labels.py may call this directly."""
    path = CACHE_DIR / f"{ticker.upper()}_{END}.csv"
    if path.exists():
        return pd.read_csv(path, index_col=0, parse_dates=True)
    df = yf.Ticker(ticker).history(start=START, end=END, auto_adjust=True)
    if df.empty:
        raise ValueError(f"no price data for {ticker}")
    df.index = pd.DatetimeIndex(df.index.tz_localize(None).normalize())
    df = df.sort_index()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(path)
    return df


def history(ticker: str, as_of: str | date) -> pd.DataFrame:
    df = load_full(ticker)
    return df[df.index < pd.Timestamp(as_of)]


def features(ticker: str, as_of) -> dict:
    h = history(ticker, as_of)
    if len(h) < 253:
        raise ValueError(f"{ticker} has {len(h)} rows before {as_of}; need 253")
    c = h["Close"]
    rets = c.pct_change().iloc[-20:]
    return {
        "as_of": str(as_of),
        "last_date": str(h.index[-1].date()),
        "last_close": round(float(c.iloc[-1]), 4),
        "ret_20d": round(float(c.iloc[-1] / c.iloc[-21] - 1), 4),
        "ret_60d": round(float(c.iloc[-1] / c.iloc[-61] - 1), 4),
        "vol_20d": round(float(rets.std() * np.sqrt(252)), 4),
        "dist_52w_high": round(float(c.iloc[-1] / c.iloc[-252:].max() - 1), 4),
    }
