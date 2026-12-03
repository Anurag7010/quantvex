# Handoff: Phase 2 + visibility (2026-12-03)

## Update after the 2026-12-03 15:00 session (newer than the text below where they differ)

- Quota run hit the daily limit (exit 0). Committed a28d90fd: llm_tools 100/100 (42.0%; majority on the same 100 cases is 53.0%, so not
  skill), debate_notools 10/100, debate_tools 5/100. **Resume with the same command under "Next action" tomorrow.**
- README now leads with the v2 null result; unsupported claims, demo GIF, CI badge removed; setup steps corrected (e1f8a925, fdf72826).
- Results page shows majority on the same cases and marks p-values exploratory and uncorrected (25a351bc, 0b37c0e9).
- Known bug, not fixed because src/ is frozen: `verdict_history/tracker.py` logging raises TypeError, so 5/30-day checks never schedule.
- Live demo: frontend and API return 200 (cold start ~27 s); `/health` reports degraded (Redis down).
- docs/architecture.md body is outdated; a banner says so (a0554484). "16 of 20" has only note-level evidence (WRITEUP says so).
- Not checked: scripts/verify_system.py after its edit, README docker route end to end, why main CI failed in June, npm install.

Branch `sprint/phase2` (off `sprint/main`), **not pushed**. Replaces `docs/handoffs/2026-12-01-phase2-llm-agents.md`.
Roadmap: `ROADMAP.md`. Run commands: `evals/README.md`. Method: `docs/WRITEUP.md`. Results page: `docs/index.html`.

## Goal

Does multi-agent debate beat a single LLM call on point-in-time stock calls, and at what token cost?
A null result is a valid outcome. Code is done; only the LLM runs on free Groq remain.

## Next action

```bash
.venv/bin/python -m evals.pit.run --bench v3-dev200 --limit 100 --systems llm_tools,debate_notools,debate_tools
```

Run from the repo root, daily, until complete (~470K tokens, 2 to 3 days). It resumes and stops cleanly at the daily limit.
Commit `evals/results` and `docs/index.html` after each run. Then, in order:

1. Probe: `--bench v3-probe --systems majority,always_bullish,llm_notools,llm_recall`
2. Probe comparison: `--bench v3-dev200 --systems llm_recall`
3. Make any last change to `src/` or `evals/pit/`, run the checks below, and commit. **This is the freeze.**
4. Locked test, once (~1.2M tokens, ~6 days; same command daily):
   `--bench v3-test200 --systems qv_system,majority,always_bullish,momentum20,llm_notools,llm_features,llm_tools,debate_notools,debate_tools`
5. Fill in the results section of `docs/WRITEUP.md` from the generated page, then push and enable GitHub Pages.

## Results so far (v3-dev200, 0 errors)

| System | Cases | Accuracy [95% CI] | Tokens/case |
|---|---|---|---|
| majority (hindsight) | 200 | 48.0% [41.0, 55.0] | 0 |
| qv_system (rules) | 200 | 31.0% [24.5, 37.5] | 0 |
| momentum20 | 200 | 32.5% [26.0, 39.0] | 0 |
| llm_notools | 200 | 26.0% [20.0, 32.0] | 219 |
| llm_features | 200 | 31.5% [25.0, 38.0] | 307 |
| llm_tools | 79 of 100 | 43.0% [31.6, 53.2] | 702 |
| debate_notools | 5 of 100 | too few | 1,797 |
| debate_tools | 5 of 100 | too few | 2,971 |
| llm_recall | 5 of 200 | too few | 238 |

- llm_tools' 43.0% is **not skill**: on the same 79 cases, majority gets 54.4% (43 of 79 are BEARISH) and momentum20 35.4%.
  llm_tools also sees SPY, which llm_features does not, so that pair does not isolate tool use.
- The primary comparison (`debate_tools` vs `llm_tools`) has 5 cases, so there is no answer yet.
- v3-probe and v3-test200: labels frozen (636379c9), no system run. Ledger empty. Test label distribution not inspected.

## What was built

| Commit | Content |
|---|---|
| 636379c9 | Fair tool protocol, debate with rebuttal, test lock, probe bench, stats; test200 and probe labels frozen |
| 0d840974, 11b6e819 | `QV_LLM_AGENTS` live flag; then no LLM override of `INSUFFICIENT DATA` |
| 52245b54 | Results page, write-up, latency fix, unbacked claims removed |
| 96dc8e8b | Roadmap, CLAUDE.md and docs handover |
| 6a4edae3 | Dev results from the first day's quota |

- **Agents** (`src/finance_mcp/reasoning/llm_agents.py`): `lookup` (forced `get_features`, harness adds any missing one of
  {ticker, SPY}) then `ask` (fresh prompt, no tools). Debate: bull, bear attack, bull rebuttal, judge. Per-step `trace`.
- **Runner** (`evals/pit/run.py`): pacing and retries per API call. Network, 5xx and rate-limit failures write no row and are
  retried on resume. Bad model output writes an error row: retried on dev, final on test.
- **Stats:** errors = wrong column, McNemar with errors as wrong, date-clustered CI, pre-registered primary pair.
- **Test lock:** clean tree required. The first run fingerprints `src/`, `evals/pit/`, `requirements.txt` and the model; a different
  fingerprint is refused. Summary and page hide test accuracy until all nine systems have all 200 cases.
- **Probe:** `llm_recall`, plus 200 cases whose outcomes end before June 2024.
- **Page** (`evals/report.py`): generated from the raw files after each real run. Accuracy shows only from 50 shared cases.
- **Live app:** `QV_LLM_AGENTS=true`, default off. Feeds rule agents' live signals to the debate. LLM failure gives
  `engine: "rules_fallback"`; no key or no data gives `engine: "rules"`.

## Problems found and fixed

- `debate_tools` failed 16 of 20: in the 12 errors inspected, the model asked for SPY after tools were withdrawn (Groq 400).
  The previous handoff's "phantom json tool" explanation did not match these.
- With data services down, the live LLM debate invented buybacks and institutional buying and said BUY.
- Trace latency included rate-limit waits. It is now API time only; affected smoke rows were deleted and rerun.
- Old-protocol 20-case pilots for the three agent arms were deleted (in git at 18e142b1).

## Verification (2026-12-03)

Main tests 287 passed, 15 skipped; eval tests 40 passed; eval gate PASS (30.4% vs 30.4%); v2 rerun 0 prediction diffs for the
4 zero-token systems; ruff clean; frontend build OK. Only results and docs were committed after these runs.

```bash
.venv/bin/python -m pytest -q -m "not integration and not live" tests
.venv/bin/python -m pytest -q evals/pit
.venv/bin/python -m evals.pit.gate
```

## Not verified

- Live LLM mode with Memgraph and news running. The only live LLM verdict was the faulty one, before the fix; after the fix
  only the no-data path ran live. The broken-key fallback was run before the fix.
- Results page: the phone-width check was done before the final width change, and dark mode was not viewed.
- `eval-gate.yml` on GitHub (branch unpushed). Other README numbers, such as tool latencies, were not audited.

## Rules and decisions

- User: free Groq only; 200-case test; Phase 2 + visibility (no GDELT/EDGAR, no demo video); leave old commit trailers alone.
- User: no Claude attribution in commits (CLAUDE.md). Commits stay local; the user reviews and pushes.
- Never tune on v2, v3-dev or v3-test results. Do not run the full `v3-test` bench.
- Claude: the tool lookup is forced, so the ablation measures debate, not the choice to call a tool.
- Claude: agent arms use 100 dev cases (first 100 of the seeded sample) to fit quota.

## Gotchas

- Groq is not deterministic at temperature 0: 5 `debate_notools` cases scored 40%, then 20%. Treat small gaps as noise.
- Free quota is 200K tokens/day, shared with the app if it uses the same key.
- `docs/index.html` is written by every real run; its source is `evals/report.py`, which is outside the test fingerprint.
- `.env` is loaded by pydantic-settings from the repo root; never read or print it. There is no bare `python`; use `.venv/bin/python`.
- `chat_agent.py` tells the model to answer from training knowledge when a tool fails and not to mention the failure.
  The README now discloses the first part; the behaviour itself was not changed.

## Open items

- Streaming analysis path is still rules only.
- Forward-test cron works only on the default branch and scores raw returns, so it is not comparable with the benchmark.
- Old worktrees `../qv-a1`, `../qv-b1`, `../qv-b2` can be removed after the user's review.
- Phase 3 (point-in-time news) and the demo video are out of scope for this sprint.
