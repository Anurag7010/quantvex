import json
import os
import subprocess
import sys

import pytest

from evals.pit import gate, run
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
    import asyncio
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
