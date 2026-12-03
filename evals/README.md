# QuantVex Eval Harness

Directional accuracy benchmark for the multi-agent investment analysis pipeline.

## What it tests

The harness runs 25 realistic investment queries through the full QuantVex
pipeline — bull agent → bear attack → bull rebuttal → judge verdict — and checks
whether the output verdict (`STRONG BUY / BUY / HOLD / SELL / STRONG SELL`) matches
the expected directional label (`bullish / neutral / bearish`).

**Mapping:**

| Verdict         | Direction |
|-----------------|-----------|
| STRONG BUY, BUY | bullish   |
| HOLD            | neutral   |
| SELL, STRONG SELL | bearish |
| INSUFFICIENT DATA | neutral |

### Test case distribution (25 cases, v1)

> **Superseded — see Benchmark v2 ([RESULTS_v2.md](RESULTS_v2.md)).** Why: the query wording leaked labels, errors were scored as correct, and the labels were opinions rather than outcomes. The v1 history below is kept for the record. The runner now scores failed runs as `error` and excludes them from accuracy.

| Category | Count | Examples |
|----------|-------|---------|
| Clearly bullish | 11 | NVDA, MSFT, AAPL, AMZN, GOOGL, META, V, JPM, BRK-B, LLY, CRM |
| Clearly bearish | 8 | INTC, PARA, MPW, PFE, BYND, WBA, DIS, QCOM |
| Contested HOLD | 6 | TSLA, AMD, BABA, PYPL, NFLX, XOM |

## Running

```bash
# Full eval (requires GROQ_API_KEY, live market data)
PYTHONPATH=.:src python evals/run_evals.py

# Fast smoke test (5 cases)
PYTHONPATH=.:src python evals/run_evals.py --limit 5

# Include single-LLM baseline comparison
PYTHONPATH=.:src python evals/run_evals.py --baseline
```

Results are saved to `evals/results/latest.json`.

## Quality gate

The script exits with **code 1** if accuracy falls below **60%**.

This gate enforces a minimum bar above random chance (33% for a 3-class problem).

## Interpreting the baseline

Running with `--baseline` fires each query as a bare Groq LLM call with zero
tools (no live quote, no graph traversal, no news). This measures what the
model achieves from training knowledge alone.

The delta between pipeline accuracy and baseline accuracy quantifies the value
added by real-time tool use.

## Files

| File | Description |
|------|-------------|
| `test_cases.json` | 25 benchmark test cases with expected directions |
| `run_evals.py` | Evaluation runner — imports handlers directly, no HTTP |
| `results/latest.json` | Most recent eval output (overwritten on each run) |

## Benchmark v3 (current)

| Bench | Cases | Use |
|---|---|---|
| `v3-dev200` | 200 of 480 | checking that systems run; not evidence of skill |
| `v3-probe` | 200, all outcomes before June 2024 | leakage probe |
| `v3-test200` | 200 of 640 | locked test, logged in `results/v3_test_ledger.jsonl` |

Same command resumes after the daily Groq quota runs out (from the repo root):

```bash
python -m evals.pit.run --bench v3-dev200 --systems llm_notools,llm_features
python -m evals.pit.run --bench v3-dev200 --limit 100 --systems llm_tools,debate_notools,debate_tools
python -m evals.pit.run --bench v3-probe --systems majority,always_bullish,llm_notools,llm_recall
python -m evals.pit.run --bench v3-dev200 --systems llm_recall
# last, once, after everything in src/ and evals/pit is final:
python -m evals.pit.run --bench v3-test200 --systems qv_system,majority,always_bullish,momentum20,llm_notools,llm_features,llm_tools,debate_notools,debate_tools
```

The first test run fixes a fingerprint of `src/`, `evals/pit/`, `requirements.txt` and the model; a resume with anything
different is refused. Failed cases are final on test and count as wrong. Primary comparison: `debate_tools` vs
`llm_tools` (exact McNemar). Everything else is exploratory. `python -m evals.report` rebuilds the results page.
