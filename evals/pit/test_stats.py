import json
import sys
import types

import numpy as np
import pandas as pd
import pytest

from evals.pit import labels, run, stats

IDX = pd.bdate_range("2023-06-01", "2025-09-30")


def fake_data(monkeypatch, closes):
    """closes: ticker -> pd.Series of Close on IDX."""
    m = types.ModuleType("evals.pit.data")
    m.load_full = lambda t: pd.DataFrame({"Close": closes[t]})
    monkeypatch.setitem(sys.modules, "evals.pit.data", m)


def flat(v=100.0):
    return pd.Series(v, index=IDX)


def with_exit(i, entry=100.0, exit_=100.0):
    """Series whose close is `entry` at IDX[i-1], `exit_` at IDX[i+29], 100 elsewhere (off-by-one probes at 50)."""
    s = flat()
    s.iloc[i - 1], s.iloc[i + 29] = entry, exit_
    s.iloc[i + 28] = s.iloc[i + 30] = 50.0
    return s


CASE = {"id": "X_2025-01-02", "ticker": "X", "as_of": "2025-01-02"}
T0 = int(IDX.searchsorted(pd.Timestamp("2025-01-02")))


@pytest.mark.parametrize("ex,want", [(0.03, "BULLISH"), (-0.03, "BEARISH"), (0.01, "HOLD"), (-0.01, "HOLD")])
def test_label_thresholds_and_entry_exit(monkeypatch, ex, want):
    fake_data(monkeypatch, {"X": with_exit(T0, 100, 100 * (1 + ex)), "SPY": flat()})
    r = labels.label_case(CASE)
    assert r["label"] == want and r["excess_return"] == pytest.approx(ex)
    assert r["entry_date"] == str(IDX[T0 - 1].date()) and r["exit_date"] == str(IDX[T0 + 29].date())


def test_excess_is_relative_to_spy(monkeypatch):
    spy = flat()
    spy.iloc[T0 + 29] = 110.0  # SPY +10%, X flat -> excess -10%
    fake_data(monkeypatch, {"X": flat(), "SPY": spy})
    assert labels.label_case(CASE)["label"] == "BEARISH"


def test_bootstrap_ci_contains_point_and_is_deterministic():
    rng = np.random.default_rng(1)
    t = list(rng.choice(stats.LABELS, 100))
    p = [x if rng.random() < 0.7 else "HOLD" for x in t]
    for m, f in (("accuracy", stats.accuracy), ("macro_f1", stats.macro_f1)):
        lo, hi = stats.bootstrap_ci(t, p, m)
        assert lo <= f(t, p) <= hi
        assert (lo, hi) == stats.bootstrap_ci(t, p, m)


def test_mcnemar_known_table():
    # b=10 (a only right), c=2 (b only right): exact p = 2*(1+12+66)/4096
    a = [True] * 10 + [False] * 2 + [True] * 5
    b = [False] * 10 + [True] * 2 + [True] * 5
    assert stats.mcnemar_p(a, b) == pytest.approx(158 / 4096)


def test_confusion_and_f1():
    t, p = ["BULLISH", "BEARISH", "HOLD", "HOLD"], ["BULLISH", "HOLD", "HOLD", "HOLD"]
    assert stats.confusion(t, p).tolist() == [[1, 0, 0], [0, 0, 1], [0, 0, 2]]
    assert stats.accuracy(t, p) == 0.75
    assert stats.macro_f1(t, p) == pytest.approx((1 + 0 + 0.8) / 3)


def test_run_resume_skips_ok_and_excludes_errors(monkeypatch, tmp_path):
    fake_data(monkeypatch, {"A": flat() * np.linspace(1, 5, len(IDX)), "B": flat() * np.linspace(1, 5, len(IDX)),
                            "SPY": flat()})
    cases = [{"id": f"{t}_2025-01-02", "ticker": t, "sector": "s", "as_of": "2025-01-02"} for t in "AB"]
    cases.append({"id": "C_2025-01-02", "ticker": "A", "sector": "s", "as_of": "2025-02-03"})
    monkeypatch.setattr(run, "CASES", cases)
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    calls = []

    async def stub(case, lab):
        calls.append(case["id"])
        if case["id"] == "B_2025-01-02":
            raise RuntimeError("boom")
        return {"pred": "BULLISH", "latency_ms": 5.0}

    monkeypatch.setitem(run.SYSTEMS, "qv_system", stub)
    out = tmp_path / "pit_v2_qv_system.jsonl"
    out.write_text(json.dumps({"id": "A_2025-01-02", "ticker": "A", "as_of": "2025-01-02", "status": "ok",
                               "pred": "BULLISH", "label": "BULLISH", "latency_ms": 1.0}) + "\n")
    run.main(["--systems", "qv_system"])
    assert calls == ["B_2025-01-02", "C_2025-01-02"]  # ok id skipped
    summary = (tmp_path / "pit_v2_summary.md").read_text()
    assert "| qv_system | 2 | 1 | 100.0%" in summary  # error row counted, excluded from accuracy
    # resume again: the error id is retried, nothing else
    calls.clear()
    run.main(["--systems", "qv_system"])
    assert calls == ["B_2025-01-02"]


def test_clustered_ci_is_wider_when_dates_move_together():
    g = [str(i // 20) for i in range(200)]
    t = ["BULLISH"] * 200
    p = ["BULLISH" if i // 20 % 2 else "HOLD" for i in range(200)]
    lo, hi = stats.bootstrap_ci(t, p)
    clo, chi = stats.bootstrap_ci(t, p, groups=g)
    assert chi - clo > 2 * (hi - lo)


def test_summary_counts_errors_as_wrong(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    monkeypatch.setattr(run, "TAG", "v2")
    base = {"as_of": "d", "label": "HOLD", "latency_ms": 1.0}
    ok, err = {**base, "status": "ok", "pred": "HOLD"}, {**base, "status": "error", "pred": None}
    for n, rows in {"debate_tools": [ok, err], "llm_tools": [ok, ok]}.items():
        (tmp_path / f"pit_v2_{n}.jsonl").write_text("".join(json.dumps({**r, "id": str(i)}) + "\n" for i, r in enumerate(rows)))
    s = run.build_summary()
    assert "| 50.0% |" in s and "debate_tools vs llm_tools" in s and "n = 2, 50.0% vs 100.0%, primary" in s
