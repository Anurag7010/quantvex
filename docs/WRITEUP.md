# I audited my own AI stock picker

**Status: test results pending.** Numbers for v3 live on the [results page](index.html), which is generated from the raw
result files. None are typed here by hand.

## v1: a number I had to withdraw

The first version claimed 76% directional accuracy against 68% for a single LLM call, on 25 queries. The query wording
leaked the labels, errors were scored as correct, and the labels were opinions rather than outcomes. The claim is gone.

## v2: a null result

240 point-in-time cases with outcome labels, frozen before any system ran. The rule-based bull/bear/judge pipeline scored
27.1% [21.7, 32.9], below the majority class (40.4%) and not distinguishable from 20-day momentum (p = 0.25). See
[RESULTS_v2.md](../evals/RESULTS_v2.md).

## v3: does debate help?

Debate is the popular design, so v3 asks only whether it beats a simpler one, and what it costs.

| Arm | What it does |
|---|---|
| Single LLM call | one answer, no data |
| Single LLM, features in prompt | one answer with price features for the stock |
| Single LLM + tool | looks up features for the stock and SPY, then answers |
| Debate, no tools | bull, bear attack, bull rebuttal, judge |
| Debate + tool | the same, with both sides looking features up |

Controls:

- **No future data.** The harness fixes the date; the model can only choose the ticker, and only the case's own or SPY.
- **Same facts.** The tool arms use one protocol. The lookup is forced, and any missing ticker is added by the harness, so this
  measures debate, not the decision to call a tool.
- **Locked test.** 200 cases sampled with a fixed seed. Code and model are fingerprinted at the first run, and results stay
  hidden until every system has answered every case.
- **Errors count as wrong**, and a failed test case is never retried.
- **One primary test:** debate + tool against single LLM + tool. The rest are exploratory.
- **Date-clustered intervals**, because stocks on the same date move together.
- **Leakage probe:** 200 cases whose outcomes predate the model's June 2024 cutoff.

## Two failures worth knowing

- **Tool calls.** `debate_tools` failed on 16 of 20 pilot cases (recorded in the 2026-12-01 handoff note; the raw rows
  of that run are not in git). The model kept asking for SPY after the tool was withdrawn, and the
  API rejected the reply. Results now go into a fresh prompt instead of replayed tool messages.
- **Invented evidence.** With live data services down, the rules said INSUFFICIENT DATA, but the LLM debate made up buybacks
  and institutional buying and said BUY. The app no longer lets the LLM override a no-data verdict.

## Limits

200 test cases detect only large differences. The 40 stocks were picked by size at the end of 2024, so there is survivorship
bias. Arms see prices only. The probe and dev periods differ in market regime. The live app uses different evidence, so
these numbers do not measure it.
