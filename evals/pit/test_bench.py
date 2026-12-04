import asyncio
import json
import os
import subprocess
import sys

import httpx
import openai
import pytest

from evals import report
from evals.pit import data, gate, run
from evals.pit.cases import BENCHES, CASES, DATES, cases_for


def test_bench_sizes_and_disjoint_split():
    _, dev, _ = BENCHES["v3-dev"]
    _, test, _ = BENCHES["v3-test"]
    assert len(cases_for(dev)) == 480 and len(cases_for(test)) == 640
    assert set(DATES) <= set(dev) and not set(dev) & set(test)
    assert max(dev) < min(test)
    assert cases_for(DATES) == CASES  # v2 unchanged


def test_gate_check():
    base = (0.30, 480, 0)
    assert gate.check(base, (0.285, 480, 0)) is None
    assert "dropped" in gate.check(base, (0.27, 480, 0))
    assert "incomplete" in gate.check(base, (0.40, 480, 3))
    assert "incomplete" in gate.check(base, (0.40, 100, 0))


def test_test_ledger_appends(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    run.log_test_run(["qv_system"])
    run.log_test_run(["majority"])
    rows = [json.loads(x) for x in (tmp_path / "v3_test_ledger.jsonl").read_text().splitlines()]
    assert [r["systems"] for r in rows] == [["qv_system"], ["majority"]]
    assert all(r["sha"] and r["utc"] for r in rows)


def test_dev200_is_fixed_subset_of_dev():
    from evals.pit.cases import bench_cases
    sub, dev = bench_cases("v3-dev200"), bench_cases("v3-dev")
    assert len(sub) == 200 == len({c["id"] for c in sub})
    assert {c["id"] for c in sub} <= {c["id"] for c in dev}
    assert sub == bench_cases("v3-dev200")
    assert BENCHES["v3-dev200"][1:] == BENCHES["v3-dev"][1:]


def test_test200_and_probe_benches():
    from evals.pit.cases import bench_cases
    full = {c["id"] for c in bench_cases("v3-test")}
    sub = bench_cases("v3-test200")
    assert len(sub) == 200 and {c["id"] for c in sub} <= full
    probe = run.read_rows(run.COMMITTED / "pit_v3probe_labels.jsonl")
    assert len(probe) == 200 and max(r["exit_date"] for r in probe.values()) < "2024-06-01"


def test_test_lock(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    monkeypatch.setattr(run, "_git", lambda *a: "" if a[0] == "status" else "tree1")
    run._freeze_check()  # first run: nothing in the ledger
    run.log_test_run(["qv_system"], "v3-test200")
    run._freeze_check()
    monkeypatch.setattr(run, "_git", lambda *a: "" if a[0] == "status" else "tree2")
    with pytest.raises(SystemExit, match="differs"):
        run._freeze_check()
    monkeypatch.setattr(run, "_git", lambda *a: " M src/x.py")
    with pytest.raises(SystemExit, match="uncommitted"):
        run._freeze_check()


def test_test_results_hidden_and_errors_final(monkeypatch, tmp_path, capsys):
    cases = [{"id": "A_1", "ticker": "A", "as_of": "1"}]
    calls = []

    async def boom(case, labels):
        calls.append(1)
        raise RuntimeError("bad output")

    monkeypatch.setattr(run, "RESULTS", tmp_path)
    monkeypatch.setattr(run, "bench_cases", lambda b: cases)
    monkeypatch.setattr(run, "TAG", "v2")
    monkeypatch.setattr(run, "ACTIVE", cases)
    monkeypatch.setattr(run, "_freeze_check", lambda: None)
    monkeypatch.setattr(run, "preload", lambda: None)
    monkeypatch.setattr(run, "log_test_run", lambda *a: None)
    monkeypatch.setattr(run, "ensure_labels", lambda: {"A_1": "HOLD"})
    monkeypatch.setitem(run.SYSTEMS, "qv_system", boom)
    for _ in range(2):
        run.main(["--bench", "v3-test200", "--systems", "qv_system"])
    out = capsys.readouterr().out
    assert calls == [1] and "incomplete" in out and "distribution" not in out
    assert not (tmp_path / "pit_v3test200_summary.md").exists()


def test_infrastructure_failure_writes_no_row(monkeypatch, tmp_path):
    async def down(case, labels):
        raise run.TransientError("503")

    monkeypatch.setattr(run, "RESULTS", tmp_path)
    monkeypatch.setitem(run.SYSTEMS, "qv_system", down)
    with pytest.raises(run.TransientError):
        asyncio.run(run.run_system("qv_system", [{"id": "A", "ticker": "A", "as_of": "1"}], {"A": "HOLD"}, {}))
    assert run.read_rows(tmp_path / "pit_v2_qv_system.jsonl") == {}


@pytest.mark.parametrize("env,expected", [
    ({}, "25 7000"),
    ({"QV_EVAL_RPM": "900", "QV_EVAL_TPM": "240000"}, "900 240000"),
    ({"QV_EVAL_TPM": "100"}, None),  # below one call's estimate: the pacer would hang
])
def test_pacing_limits_come_from_the_environment(env, expected):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("QV_EVAL_")}
    p = subprocess.run([sys.executable, "-c", "from evals.pit import run; print(run.RPM, run.TPM)"],
                       cwd=run.ROOT, env={**clean, **env}, capture_output=True, text=True)
    assert (p.stdout.strip() == expected) if expected else (p.returncode != 0 and "QV_EVAL_TPM" in p.stderr)


def _no_download(ticker):
    raise ConnectionError("offline")


def _test_bench(monkeypatch, tmp_path, cached):
    """main() on v3-test200 with two cases and price files only for `cached`, keyed by the bench END."""
    cases = [{"id": f"{t}_1", "ticker": t, "as_of": "2025-07-01"} for t in ("AAA", "BBB")]
    cache, results = tmp_path / "cache", tmp_path / "results"
    cache.mkdir()
    results.mkdir()
    for t in cached:
        (cache / f"{t}_{BENCHES['v3-test200'][2]}.csv").write_text("Date,Close\n2025-06-30,1.0\n")
    monkeypatch.setattr(data, "CACHE_DIR", cache)
    monkeypatch.setattr(data, "END", data.END)  # main() overwrites it
    monkeypatch.setattr(data.yf, "Ticker", _no_download)
    monkeypatch.setattr(run, "RESULTS", results)
    monkeypatch.setattr(run, "TAG", "v2")
    monkeypatch.setattr(run, "ACTIVE", cases)
    monkeypatch.setattr(run, "bench_cases", lambda b: cases)
    monkeypatch.setattr(run, "_freeze_check", lambda: None)
    monkeypatch.setattr(run, "ensure_labels", lambda: {c["id"]: "HOLD" for c in cases})
    return results


def test_test_bench_loads_all_prices_before_any_row(monkeypatch, tmp_path):
    results = _test_bench(monkeypatch, tmp_path, cached=["AAA", "SPY"])
    with pytest.raises(SystemExit, match="BBB") as e:
        run.main(["--bench", "v3-test200", "--systems", "majority"])
    assert e.value.code  # non-zero exit
    assert list(results.iterdir()) == []  # no result row and no ledger entry


def test_test_bench_reuses_cache_keyed_by_bench_end(monkeypatch, tmp_path):
    results = _test_bench(monkeypatch, tmp_path, cached=["AAA", "BBB", "SPY"])
    run.main(["--bench", "v3-test200", "--systems", "majority"])  # any download would raise
    assert len(run.read_rows(results / "pit_v3test200_majority.jsonl")) == 2


def _status_error(code):
    response = httpx.Response(code, request=httpx.Request("POST", "http://x"))
    cls = {400: openai.BadRequestError, 409: openai.ConflictError}.get(code, openai.APIStatusError)
    return cls("x", response=response, body=None)


@pytest.mark.parametrize("code", [408, 409, 498])
def test_transient_statuses_are_retried_without_a_row(monkeypatch, code):
    async def no_wait(_):
        pass

    monkeypatch.setattr(run.asyncio, "sleep", no_wait)
    calls = []

    async def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise _status_error(code)
        return "ok"

    async def always():
        raise _status_error(code)

    assert asyncio.run(run.with_retry(flaky)) == "ok"
    with pytest.raises(run.TransientError):
        asyncio.run(run.with_retry(always))


def test_bad_request_is_not_retried():
    calls = []

    async def bad():
        calls.append(1)
        raise _status_error(400)

    with pytest.raises(openai.BadRequestError):
        asyncio.run(run.with_retry(bad))
    assert calls == [1]


@pytest.mark.parametrize("tail,kept", [('{"id": "B", "sta', ["A", "C"]),  # unfinished: B is dropped
                                       ('{"id": "B", "status": "ok"}', ["A", "B", "C"])])  # only the newline is missing
def test_truncated_last_line(monkeypatch, tmp_path, tail, kept):
    path = tmp_path / "pit_v2_majority.jsonl"
    path.write_text('{"id": "A", "status": "ok"}\n' + tail)
    assert list(run.read_rows(path)) == kept[:-1]
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    monkeypatch.setattr(run, "TAG", "v2")
    cases = [{"id": i, "ticker": i, "as_of": "1"} for i in ("A", "C")]
    asyncio.run(run.run_system("majority", cases, {"A": "HOLD", "C": "HOLD"}, {}))
    assert list(run.read_rows(path)) == kept
    assert [json.loads(x)["id"] for x in path.read_text().splitlines()] == kept


def test_truncated_ledger_line(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    monkeypatch.setattr(run, "_git", lambda *a: "" if a[0] == "status" else "tree1")
    run.log_test_run(["qv_system"], "v3-test200")
    ledger = tmp_path / "v3_test_ledger.jsonl"
    ledger.write_text(ledger.read_text() + '{"sha": "ab')
    run._freeze_check()
    assert "qv_system" in report.ledger()
    run.log_test_run(["majority"], "v3-test200")
    assert [r["systems"] for r in map(json.loads, ledger.read_text().splitlines())] == [["qv_system"], ["majority"]]


def _streak_run(monkeypatch, tmp_path, system):
    cases = [{"id": f"C{i}", "ticker": "A", "as_of": "1"} for i in range(1, 13)]
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    monkeypatch.setattr(run, "TAG", "v2")
    monkeypatch.setattr(run, "ACTIVE", cases)
    monkeypatch.setattr(run, "bench_cases", lambda b: cases)
    monkeypatch.setattr(run, "_freeze_check", lambda: None)
    monkeypatch.setattr(run, "preload", lambda: None)
    monkeypatch.setattr(run, "log_test_run", lambda *a: None)
    monkeypatch.setattr(run, "ensure_labels", lambda: {c["id"]: "HOLD" for c in cases})
    monkeypatch.setitem(run.SYSTEMS, "qv_system", system)
    run.main(["--bench", "v3-test200", "--systems", "qv_system"])


def test_consecutive_errors_stop_the_run_and_leave_later_cases_unwritten(monkeypatch, tmp_path, capsys):
    path = tmp_path / "pit_v3test200_qv_system.jsonl"
    calls = []

    async def account_error(case, labels):
        calls.append(case["id"])
        raise _status_error(400)

    with pytest.raises(SystemExit) as stop:
        _streak_run(monkeypatch, tmp_path, account_error)
    assert isinstance(stop.value.code, str) and "in a row" in stop.value.code  # a message means exit status 1
    assert "stopped early" not in stop.value.code + capsys.readouterr().out  # that phrase means "just retry"
    assert len(calls) == run.MAX_ERROR_STREAK and list(run.read_rows(path)) == ["C1", "C2", "C3", "C4"]
    first = path.read_text()

    async def fine(case, labels):
        return {"pred": "HOLD", "latency_ms": 0.0}

    _streak_run(monkeypatch, tmp_path, fine)
    rows = run.read_rows(path)
    assert len(rows) == 12 and path.read_text().startswith(first)  # C5 on are drawn; old error rows stay
    assert [r["status"] for r in rows.values()] == ["error"] * 4 + ["ok"] * 8


def test_separated_errors_do_not_stop_the_run(monkeypatch, tmp_path):
    async def mostly_failing(case, labels):  # four errors, one ok, repeated
        if int(case["id"][1:]) % run.MAX_ERROR_STREAK:
            raise _status_error(400)
        return {"pred": "HOLD", "latency_ms": 0.0}

    _streak_run(monkeypatch, tmp_path, mostly_failing)
    assert len(run.read_rows(tmp_path / "pit_v3test200_qv_system.jsonl")) == 12


def test_scattered_errors_do_not_stop_a_resumed_dev_run(monkeypatch, tmp_path):
    cases = [{"id": f"C{i}", "ticker": "A", "as_of": "1"} for i in range(1, 21)]
    labels = {c["id"]: "HOLD" for c in cases}
    bad, quota_at = {"C1", "C3", "C5", "C7", "C9"}, {"C11"}

    async def system(case, labels):
        if case["id"] in bad:
            raise RuntimeError("bad output")
        if case["id"] in quota_at:
            raise run.DailyLimit("tokens per day")
        return {"pred": "HOLD", "latency_ms": 0.0}

    def go(n):
        asyncio.run(run.run_system("qv_system", cases[:n], labels, {}))

    monkeypatch.setattr(run, "RESULTS", tmp_path)
    monkeypatch.setattr(run, "TAG", "v3dev200")
    monkeypatch.setitem(run.SYSTEMS, "qv_system", system)
    with pytest.raises(run.DailyLimit):
        go(12)
    quota_at.clear()
    go(12)  # the five old errors are retried one after another
    path = tmp_path / "pit_v3dev200_qv_system.jsonl"
    assert len(run.read_rows(path)) == 12
    bad.update(c["id"] for c in cases)  # then everything fails: new cases still trip the stop
    with pytest.raises(run.ErrorStreak):
        go(20)
    assert list(run.read_rows(path))[12:] == ["C13", "C14", "C15", "C16"]
