# QuantVex roadmap — agentic / applied AI engineer positioning

**Pitch:** not "AI that picks stocks", but *leak-proof evaluation infrastructure for LLM agents in finance,
used to measure whether multi-agent debate actually helps.* Every claim must come from a script's output file.

## Where we are (2026-12-01)

- Benchmark v2 done: 240 point-in-time cases, null result. qv_system 27.1% [21.7, 32.9] vs majority 40.4%;
  McNemar vs momentum20 p = 0.25. See `evals/RESULTS_v2.md`.
- Feature-driven systems were anti-predictive on v2's 6 dates. **Do not tune on v2**: it is now dev data only.
- Branch `sprint/main` (not pushed). Worktrees `../qv-a1`, `../qv-b1`, `../qv-b2` still exist; remove after review.
- Env: `.venv` (system site-packages + yfinance + statsmodels). `.env` is not readable by Claude; the Groq key works.
- Groq free plan: gpt-oss-120b 200K tokens/day, 8K tokens/min. v2 LLM baselines cost 215 and 310 tokens/case.
- Phase 2 items 5–6 started (branch `sprint/phase2`): `src/finance_mcp/reasoning/llm_agents.py` (LLM bull/bear/judge,
  JSON output, optional point-in-time `get_features` tool, injected chat client; eval-only, not wired into the
  orchestrator). Ablation systems `llm_tools`, `debate_notools`, `debate_tools` in `evals/pit/run.py`. Dev subset
  `--bench v3-dev200` (seed-0 sample of 200 v3-dev cases). Results: `evals/results/pit_v3dev200_summary.md`.
  - Zero-token systems, n = 200: qv_system 31.0% [24.5%, 37.5%], majority 48.0% [41.0%, 55.0%], momentum20 32.5%
    [26.0%, 39.0%]; qv_system vs momentum20 McNemar p = 0.7798.
  - LLM pilot, first 20 cases only (CIs too wide to conclude anything): llm_notools 20.0%, llm_features 10.0%,
    llm_tools 40.0%, debate_notools 35.0%. Tokens/case: 215 / 305 / 1241 / 1095.
  - `debate_tools`: 0 ok / 10 errors — Groq returns HTTP 400 `tool_use_failed` because gpt-oss emits its final JSON
    as a call to a non-existent `json` tool. A prompt instruction did not fix it. Next: run the final bull/bear turn
    without tools after the tool round, or use Groq's `response_format` / a different model, then re-pilot.
  - Full 200 × 5 LLM systems ≈ 200 × (215+305+1241+1095+debate_tools) > 570K tokens ≈ 3+ days of free quota.

## Phase 1 — eval infrastructure — DONE 2026-12-01 (commits ddfc927, 13fe408, 2291148)

v3-dev (zero-token): qv_system 30.4% [26.5, 34.6], majority 41.0%, momentum20 32.1%; McNemar p = 0.53.
v3-test labels frozen and committed, never inspected; ledger empty. Gate: `python -m evals.pit.gate`.

1. **Benchmark v3 dev/test split.** Same 40 tickers, same labelling rule (`labels.py`, unchanged), monthly dates
   (first SPY trading day, already computed):
   - DEV (12 dates, 480 cases, includes v2's 6): 2024-07-01, 08-01, 09-03, 10-01, 11-01, 12-02, 2025-01-02, 02-03, 03-03, 04-01, 05-01, 06-02
   - TEST (16 dates, 640 cases, locked): 2025-07-01, 08-01, 09-02, 10-01, 11-03, 12-01, 2026-01-02, 02-02, 03-02, 04-01, 05-01, 06-01, 07-01, 08-03, 09-01, 10-01
   - Data END for v3 = 2026-11-30 (yfinance has rows to 2026-11-27; Oct-2026 labels are complete).
   Implementation: `--bench v2|v3-dev|v3-test` in `evals/pit/run.py`. Each bench has its own case list and
   results prefix (`pit_v3dev_`, `pit_v3test_`). Set `data.END` per bench (cache filenames are already keyed by END).
   Keep v2 the default so its results reproduce unchanged.
2. **Test-set ledger.** Every `v3-test` run appends {git SHA, systems, UTC time} to `evals/results/v3_test_ledger.jsonl`.
   Record the git SHA in each summary header. Freeze and commit the system before any test run.
3. **CI eval gate.** Workflow on PRs touching `src/finance_mcp/reasoning/**` or `evals/pit/**`: run the zero-token
   systems on v3-dev fresh, post the summary to the job summary, and fail if qv_system dev accuracy drops > 2 pp vs
   the committed results (small `evals/pit/gate.py`). Cache the yfinance CSVs with actions/cache keyed on END.
4. Commit the split + ledger + gate **before** running anything on v3. Then run the zero-token systems on dev.

## Phase 2 — real LLM agents + ablation (≈4–5 days) — the headline result ← start here

5. Replace the additive rule with LLM bull/bear/judge agents (gpt-oss-120b, structured JSON output, tool calls to
   point-in-time `features()`), behind a flag so the rule system stays as a baseline.
6. **Ablation:** single LLM call · single LLM + tools · debate without tools · debate with tools. Report accuracy
   [CI], macro-F1, cost/case (tokens), p50/p95 latency. Develop on a fixed dev subset (~200 cases) to fit quota.
7. **Leakage probe:** does the model "know" outcomes before vs after its June-2024 cutoff? (Compare accuracy and
   confident-recall on pre-cutoff vs post-cutoff dates.)
8. Freeze → one run on v3-test (logged in the ledger) for all systems, including LLM baselines
   (~640 × 2 × ~260 tokens ≈ 330K tokens ≈ 2 days of free quota, or a few dollars on paid Groq).

## Phase 3 — agentic tools that are point-in-time (≈2–3 days)

9. Point-in-time news tool from GDELT (free, timestamped): the agent chooses whether to call it, so tool-use
   decisions become measurable (call rate, accuracy with/without).
10. Optional: point-in-time supply-chain graph from SEC filing dates (10-K as of filing date).

## Phase 4 — visibility (≈2 days)

11. Agent tracing (per-step tokens, latency, tool calls) surfaced in results; public results page on GitHub Pages
    fed by the nightly forward-test cron.
12. Write-up: "I audited my own AI stock picker" (v1 76% claim → v2 null → v3 ablation). 2-minute demo video.
13. Remove unbacked claims: hard-coded 62% coverage badge, "never unverified LLM speculation" copy, any number
    not produced by a script.

## Open items from the sprint

- Forward-test cron only runs once merged to the default branch; it scores raw returns (existing tracker), not
  SPY-excess, so it is not comparable to the benchmark.
- Bootstrap CIs over cases are likely too narrow (same-date cases share a regime); consider a date-clustered
  bootstrap in v3 stats.
