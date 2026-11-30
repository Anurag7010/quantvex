"""Forward test: log one live rule-system verdict per ticker per trading day, then score old ones.

Run after the US close: python -m evals.forward.log_daily
Requires QV_PIT_END set to tomorrow (the workflow does this) so today's close is the last row used.
Verdicts go to evals/forward/verdicts.db via the existing verdict_history store.
"""
from __future__ import annotations

import asyncio
import os
from datetime import date, timedelta
from pathlib import Path

import yfinance as yf

from evals.pit.cases import SECTORS
from evals.pit.system import run_system
from finance_mcp.verdict_history.db import get_connection, initialize_db
from finance_mcp.verdict_history.tracker import (
    _DIRECTIONAL_VERDICTS,
    _is_correct,
    _update_price_sync,
    _write_verdict_sync,
)

DB = str(Path(__file__).parent / "verdicts.db")
TICKERS = [t for ts in SECTORS.values() for t in ts]


async def log_today(today: date, db: str = DB) -> int:
    as_of = (today + timedelta(days=1)).isoformat()
    n = 0
    for t in TICKERS:
        try:
            r = await run_system(t, as_of)
        except Exception as exc:  # noqa: BLE001  one bad ticker must not block the rest
            print(f"{t}: error {exc!r}")
            continue
        if r["features"]["last_date"] != today.isoformat():
            continue  # market closed today (holiday) or data not yet published
        _write_verdict_sync(
            {
                "id": f"{t}_{today.isoformat()}",  # idempotent: reruns the same day are ignored
                "ticker": t,
                "query": f"Analyze {t} as of {as_of}.",
                "verdict": r["verdict"],
                "confidence": round(max(r["bull_confidence"], r["bear_confidence"]), 4),
                "created_at": today.isoformat(),
                "price_at_verdict": r["features"]["last_close"],
            },
            db,
        )
        n += 1
    return n


def closes_after(ticker: str, day: str) -> list[float]:
    start = (date.fromisoformat(day[:10]) + timedelta(days=1)).isoformat()
    df = yf.Ticker(ticker).history(start=start, auto_adjust=True)
    return [float(x) for x in df["Close"].dropna()]


def score_pending(db: str = DB, closes=closes_after) -> int:
    """Fill price_5d/price_30d once 5/30 trading days have closed after the verdict."""
    conn = get_connection(db)
    rows = conn.execute(
        "SELECT id, ticker, verdict, created_at, price_at_verdict, price_5d FROM verdicts "
        "WHERE price_30d IS NULL AND price_at_verdict IS NOT NULL"
    ).fetchall()
    conn.close()
    n = 0
    for vid, t, verdict, created, p0, p5 in rows:
        if verdict not in _DIRECTIONAL_VERDICTS:
            continue  # existing tracker only scores directional calls
        c = closes(t, created)
        if p5 is None and len(c) >= 5:
            _update_price_sync(vid, "correct_5d", c[4], _is_correct(verdict, p0, c[4]), db)
            n += 1
        if len(c) >= 30:
            _update_price_sync(vid, "correct_30d", c[29], _is_correct(verdict, p0, c[29]), db)
            n += 1
    return n


def main() -> None:
    assert os.getenv("QV_PIT_END"), "set QV_PIT_END to tomorrow's date"
    initialize_db(DB)
    today = date.fromisoformat(os.getenv("QV_FORWARD_DAY", date.today().isoformat()))
    print(f"logged {asyncio.run(log_today(today))} verdicts, scored {score_pending()} windows")


if __name__ == "__main__":
    main()
