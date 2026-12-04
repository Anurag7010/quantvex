# Evaluation

- **v1: withdrawn.** It claimed 76% directional accuracy against 68% for a single LLM call on 25 queries. The query wording
  leaked the labels, errors were scored as correct, and the labels were opinions rather than outcomes. Its runner and cases
  were removed; they remain in git history.
- **v2: a null result.** See [RESULTS_v2.md](RESULTS_v2.md).
- **v3: in progress.** Below.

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

Five errors in a row in one system, among cases not tried before, stop the run with a non-zero exit; the fifth case and
the rest are not written. On test the four error rows written before the stop stay and count as wrong, so find the cause
before restarting.

The first test run fixes a fingerprint of `src/`, `evals/pit/`, `requirements.txt` and the model; a resume with anything
different is refused. Failed cases are final on test and count as wrong. Primary comparison: `debate_tools` vs
`llm_tools` (exact McNemar). Everything else is exploratory. `python -m evals.report` rebuilds the results page.

Request pacing defaults to the Groq free tier. Set `QV_EVAL_RPM` (default 25) and `QV_EVAL_TPM` (default 7000, minimum 600)
in the shell to match another account limit; they are not read from the dotenv file.
