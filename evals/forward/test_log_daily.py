import asyncio
from datetime import date

from evals.forward import log_daily
from finance_mcp.verdict_history.db import get_connection, initialize_db


def _rows(db):
    conn = get_connection(db)
    rows = conn.execute("SELECT id, verdict, price_5d, correct_5d, price_30d, correct_30d FROM verdicts").fetchall()
    conn.close()
    return rows


def test_log_skips_non_trading_day_and_is_idempotent(tmp_path, monkeypatch):
    db = str(tmp_path / "v.db")
    initialize_db(db)
    monkeypatch.setattr(log_daily, "TICKERS", ["AAA", "BBB"])

    async def fake_run(t, as_of):
        last = "2026-12-01" if t == "AAA" else "2026-11-30"  # BBB has no row for today
        return {"verdict": "BUY", "bull_confidence": 0.55, "bear_confidence": 0.42,
                "features": {"last_date": last, "last_close": 100.0}}

    monkeypatch.setattr(log_daily, "run_system", fake_run)
    for _ in range(2):
        asyncio.run(log_daily.log_today(date(2026, 12, 1), db))
    assert [r[0] for r in _rows(db)] == ["AAA_2026-12-01"]


def test_score_pending_waits_for_enough_closes(tmp_path):
    db = str(tmp_path / "v.db")
    initialize_db(db)
    conn = get_connection(db)
    conn.executemany(
        "INSERT INTO verdicts (id, ticker, verdict, created_at, price_at_verdict) VALUES (?,?,?,?,?)",
        [("A", "A", "BUY", "2026-01-02", 100.0), ("H", "H", "HOLD", "2026-01-02", 100.0)],
    )
    conn.commit()
    conn.close()

    log_daily.score_pending(db, closes=lambda t, d: [101.0] * 3)
    assert _rows(db)[0][2] is None  # only 3 closes: nothing scored yet

    log_daily.score_pending(db, closes=lambda t, d: [101.0] * 4 + [103.0] + [99.0] * 25)
    a, h = _rows(db)
    assert a[2:] == (103.0, 1, 99.0, 0)  # +3% at day 5 (correct), -1% at day 30 (wrong)
    assert h[2:] == (None, None, None, None)  # HOLD is not scored by the existing tracker
