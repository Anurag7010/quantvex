> Superseded 2026-12-03: see ROADMAP.md "Where we are".

# Handoff: Phase 2 LLM agents + ablation (2026-12-01 11:43)
Roadmap: ROADMAP.md Phase 2 (items 5–6)   Branch: sprint/phase2 (off sprint/main)   Pushed: no

## Done (verified)
- ff823007 `v3-dev200` bench: seed-0 sample of 200 v3-dev cases, committed before any run (labels match v3-dev).
- 2ca63e2a `src/finance_mcp/reasoning/llm_agents.py`: LLM bull/bear/judge (gpt-oss-120b, JSON output, optional
  point-in-time `get_features` tool, injected chat client); ablation systems `llm_tools`, `debate_notools`,
  `debate_tools` in `evals/pit/run.py`.
- 18e142b1 results + summary + ROADMAP/CLAUDE.md updates.
- Tests: `.venv/bin/python -m pytest -q -m "not integration and not live"` → 281 passed, 15 skipped, 28 deselected;
  `.venv/bin/python -m pytest -q evals/pit` → 29 passed.
- Results in `evals/results/pit_v3dev200_summary.md`: zero-token systems on all 200 (majority 48.0%, qv_system 31.0%,
  momentum20 32.5%, always_bullish 31.5%); LLM arms 20-case pilot only (llm_notools 20.0%, llm_features 10.0%,
  llm_tools 40.0%, debate_notools 35.0%). n=20 → CIs too wide to conclude anything.

## Uncommitted (on purpose)
- `evals/pit/baselines.py` (`chat()` accepts `tool_choice`), `src/finance_mcp/reasoning/llm_agents.py`
  (`chat_with_tools(..., tools_once=True)` used by `run_side`: first call forced to get_features, later calls no tools),
  `evals/pit/test_llm_agents.py` (tests updated, pass), refreshed `pit_v3dev200_debate_tools.jsonl` + summary.
- This fix moved debate_tools from 0/20 to 4/20 ok. 16 still fail with Groq 400
  "Tool choice is none, but model called a tool". Two fix attempts failed → re-plan, don't try a third variant blindly.

## Exact next action
Fix `debate_tools` in `src/finance_mcp/reasoning/llm_agents.py` `chat_with_tools` (~line 87): after the tool round,
do NOT replay assistant `tool_calls` + `tool` messages. Instead fold the tool results into a fresh plain `user`
message ("Features: {...}. Now answer with the JSON.") and call with no tools. Alternatively try
`response_format={"type": "json_object"}` on the final call. Then:
`.venv/bin/python -m evals.pit.run --bench v3-dev200 --systems debate_tools --limit 20` (runner reruns error rows).

## Remaining
1. Fix debate_tools (above), commit with the other uncommitted changes.
2. Full 200 for LLM arms: projected >570K tokens for 4 systems (~3 days free Groq quota, 200K/day). Runner resumes
   and stops cleanly on DailyLimit; run one system per day or use paid Groq.
3. Wire LLM agents into the orchestrator behind `QV_LLM_AGENTS=1` (not done; product default unchanged).
4. Roadmap item 7 (leakage probe pre/post June-2024 cutoff), item 8 (freeze → one v3-test run, logged in ledger).
5. Remove old worktrees `../qv-a1`, `../qv-b1`, `../qv-b2` after review (still present).

## Decisions (and who made them)
- User: autonomous run; commit locally only, no push; no Co-Authored-By Claude trailers (rule in CLAUDE.md).
- Claude: dev200 kept in random-sample order so `--limit N` is a representative slice.
- Claude: bull/bear run independently; judge sees both, no tools; tool accepts only the case ticker or SPY.
- Claude: llm_tools uses llm_features' system prompt, so the only difference is getting features via the tool.

## Open questions for the user
- 17 older commits on sprint/main (and earlier) carry `Co-Authored-By: Claude Opus 5.5`. Rewrite history to strip
  them (only if unpushed)?
- Spend paid Groq credit to finish the 200-case LLM ablation faster, or spread over ~3 days?

## Gotchas
- gpt-oss on Groq emits its final JSON as a call to a non-existent `json` tool when tools are offered → HTTP 400
  `tool_use_failed`; the `failed_generation` field holds the intended answer.
- Never run `--bench v3-test` until the system is frozen and committed (`_freeze_check` enforces; ledger logs it).
- Don't tune on v2 or v3-dev results seen so far.
- `.env` is loaded by pydantic-settings when run from repo root; never read or print it. macOS has no `timeout`.

## Gate state
pytest main 281 passed · pytest evals/pit 29 passed · ruff clean (per subagent; not re-run after the last edit) · eval gate (`python -m evals.pit.gate`) NOT RUN
