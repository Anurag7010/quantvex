import json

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
