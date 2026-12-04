# Benchmark v2 — point-in-time, outcome-labelled

**Result: null.** On 240 point-in-time cases, the QuantVex bull/bear/judge pipeline scored **27.1% accuracy (95% CI 21.7–32.9%)**.
That is below the majority-class baseline (40.4%) and the always-bullish baseline (40.0%). It is not distinguishable from
20-day momentum (30.8%, McNemar p = 0.25) or from gpt-oss-120b given the same features (27.1%, p = 1.00).
No system here beats predicting the most common class. Nothing in this benchmark shows that the
pipeline has predictive skill.

Every number below comes from `evals/results/pit_v2_summary.md`, which `python -m evals.pit.run --systems qv_system,majority,always_bullish,momentum20,llm_notools,llm_features` builds from the per-case files
`evals/results/pit_v2_<system>.jsonl` and `pit_v2_labels.jsonl`. This benchmark replaces the v1 claim
("76% vs 68% on 25 queries"); see [README.md](README.md) for why v1 was withdrawn.

## Setup

| | |
|---|---|
| Cases | 40 large-cap US tickers (5 per sector × 8 sectors, `evals/pit/cases.py`) × 6 decision dates = **240** |
| Decision dates | First trading day of Jan–Jun 2025: 2025-01-02, 02-03, 03-03, 04-01, 05-01, 06-02 |
| Query | Fixed neutral template: `"Analyze {TICKER} as of {DATE}."` |
| Data | yfinance daily auto-adjusted closes. For a case dated T, features use only rows **strictly before T**. This is enforced in `evals/pit/data.py` and tested in `evals/pit/test_data.py` |
| Features | last close, 20-day and 60-day return, 20-day annualized volatility, distance from 52-week high |
| LLM | Groq `openai/gpt-oss-120b` (knowledge cutoff June 2024, before every decision date), `reasoning_effort=low`, temperature 0 |

### Labelling rule (committed in `fd4c53d5` before any system was run)

entry = close on the last trading day before T; exit = close on the 30th trading day counting T as day 1.
excess = stock return − SPY return over the same dates.
**BULLISH** if excess > +2%, **BEARISH** if excess < −2%, else **HOLD**. The rule is in `evals/pit/labels.py`.

| BULLISH | BEARISH | HOLD |
|---|---|---|
| 96 | 97 | 47 |

### Systems

| System | What it sees | Description |
|---|---|---|
| `qv_system` | features | QuantVex bull → bear → rebuttal → judge path (`evals/pit/system.py`). Query-framing prior off (`QV_DISABLE_QUERY_PRIOR=1`), **graph tool off, news tool off**, quote tool replaced by the point-in-time close. Confidence comes from the feature rule pre-registered in `bull_agent.py`/`bear_agent.py` (+0.06 / +0.06 / +0.04 on 20d return, 60d return and 52-week-high distance). No LLM call. |
| `majority` | labels | Always predicts the most common label (BEARISH). This is optimistic because it uses the full label distribution. |
| `always_bullish` | nothing | Always BULLISH. |
| `momentum20` | features | Sign of the 20-day return minus SPY's, with the same ±2% band. |
| `llm_notools` | ticker + date | gpt-oss-120b, one call, no tools. |
| `llm_features` | ticker + date + features | gpt-oss-120b, one call, same feature dict as `qv_system`. |

Verdict mapping for `qv_system`: STRONG BUY/BUY → BULLISH, SELL/STRONG SELL → BEARISH, HOLD/INSUFFICIENT DATA → HOLD.
Errored runs are excluded from accuracy and counted. All six systems finished 240/240 with 0 errors.

## Results

95% CIs are percentile bootstraps over cases (10,000 resamples, seed 0).

| System | n ok | n error | Accuracy [95% CI] | Macro-F1 [95% CI] | Latency p50 / p95 (ms) | Tokens/case |
|---|---|---|---|---|---|---|
| qv_system | 240 | 0 | 27.1% [21.7%, 32.9%] | 0.269 [0.212, 0.325] | 0 / 0 | - |
| majority | 240 | 0 | 40.4% [34.2%, 46.7%] | 0.192 [0.170, 0.212] | 0 / 0 | - |
| always_bullish | 240 | 0 | 40.0% [33.8%, 46.2%] | 0.190 [0.168, 0.211] | 0 / 0 | - |
| momentum20 | 240 | 0 | 30.8% [25.0%, 36.7%] | 0.296 [0.237, 0.354] | 3 / 8 | - |
| llm_notools | 240 | 0 | 22.5% [17.5%, 27.9%] | 0.207 [0.158, 0.256] | 460 / 1099 | 215 |
| llm_features | 240 | 0 | 27.1% [21.7%, 32.9%] | 0.255 [0.201, 0.309] | 488 / 826 | 310 |

Latency for the rule-based systems covers compute only; prices are read from the local cache, so it rounds to 0 ms.
LLM latency is Groq round-trip time.

### McNemar exact test (paired correctness, n = 240)

| Comparison | p |
|---|---|
| qv_system vs momentum20 | 0.2529 |
| qv_system vs llm_features | 1.0000 |

### Confusion matrices (rows = true, cols = predicted)

**qv_system**

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 19 | 44 | 33 |
| BEARISH | 40 | 29 | 28 |
| HOLD | 12 | 18 | 17 |

**momentum20**

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 31 | 40 | 25 |
| BEARISH | 41 | 31 | 25 |
| HOLD | 16 | 19 | 12 |

**llm_features**

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 22 | 43 | 31 |
| BEARISH | 35 | 34 | 28 |
| HOLD | 16 | 22 | 9 |

**llm_notools**

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 22 | 2 | 72 |
| BEARISH | 30 | 5 | 62 |
| HOLD | 16 | 4 | 27 |

## Reading the results

- The three feature-driven systems (`qv_system`, `momentum20`, `llm_features`) call true BULLISH cases BEARISH more often than
  BULLISH, and the reverse for true BEARISH cases (see the matrices). On these six dates, recent trend pointed the wrong way more often than the right way.
- `llm_notools` predicts HOLD for 161 of 240 cases. Without data it mostly abstains.
- The pipeline's agents add no accuracy over the plain momentum rule they are built on (p = 0.25), and none over one LLM call
  with the same inputs (p = 1.00).

## Limitations

- **Graph and news tools are off.** This benchmark tests the debate pipeline on price features only. The supply-chain graph
  and NewsData.io have no point-in-time history, so they could not be included without leaking future data.
- **The feature rule was written for this benchmark** (2026-11-30). It was fixed before any run, but it is still a hand-set rule, not a
  learned one.
- **yfinance data.** Adjusted closes, with no point-in-time corporate-action history. Survivorship bias: tickers are large caps chosen at
  end-2024.
- **240 cases, 6 dates.** Cases on the same date share one market regime, so they are not independent, and the bootstrap
  CIs over cases are probably too narrow. Six dates in one half-year is a small sample of market conditions.
- **One horizon** (30 trading days) and one ±2% band.
- **US large caps only.**
- `majority` uses the full label distribution, which flatters it.

## Forward test

`.github/workflows/forward-test.yml` runs on weekdays after the US close on the default branch. It logs one `qv_system` verdict
per ticker into `evals/forward/verdicts.db` through the `verdict_history` store, and scores each directional verdict once 5 and
30 trading days have closed. It uses the store's raw-return rule, which is not SPY-relative, and needs no API keys.
Its first run was a manual one on 2026-12-04, before that day's US session: it logged 0 verdicts and scored 0.
There are no forward results yet.

## Reproduce

```bash
# resumes; with all rows present it makes no API calls. Rewrites evals/results/pit_v2_summary.md and docs/index.html
python -m evals.pit.run --systems qv_system,majority,always_bullish,momentum20,llm_notools,llm_features
python -m pytest evals/pit evals/forward -q   # includes the no-future-data test
```
