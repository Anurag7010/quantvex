import json

from evals import report
from evals.pit import run
from evals.pit.cases import bench_cases


def put(d, tag, name, ids, **extra):
    base = {"as_of": "2025-01-02", "status": "ok", "pred": "HOLD", "label": "HOLD", "latency_ms": 1.0, "tokens": 7}
    (d / f"pit_{tag}_{name}.jsonl").write_text("".join(json.dumps({"id": i, **base, **extra}) + "\n" for i in ids))


def test_empty_results_render_as_pending(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    html = report.build()
    assert "pending (0 of 200)" in html and "No test run has been started" in html


def test_test_accuracy_hidden_until_complete(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    ids = [c["id"] for c in bench_cases("v3-test200")]
    for n in run.TEST_SYSTEMS:
        put(tmp_path, "v3test200", n, ids)
    put(tmp_path, "v3test200", "debate_tools", ids[:-1])
    assert "%" not in report.test_section() and "199 of 200" in report.test_section()
    put(tmp_path, "v3test200", "debate_tools", ids)
    assert "100.0%" in report.test_section()


def test_model_text_is_escaped_and_errors_are_wrong(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    step = {"role": "<script>", "tokens": 1, "latency_ms": 1, "requested": ["<b>"], "auto_added": []}
    put(tmp_path, "v3dev200", "debate_tools", ["A"], trace=[step])
    html = report.trace()
    assert "<script>" not in html and "<b>" not in html and "&lt;b&gt;" in html
    put(tmp_path, "v3dev200", "debate_tools", list(map(str, range(60))), status="error", pred=None)
    assert "0.0% [0.0%, 0.0%]" in report.ablation("v3dev200", 200)
