"""Run the bull/bear/judge pipeline point-in-time: graph and news off, quote = last close before as_of."""
from __future__ import annotations

import os
import time
from contextlib import ExitStack
from unittest.mock import patch

from evals.pit.data import features
from finance_mcp.reasoning import orchestrator
from finance_mcp.reasoning.bear_agent import run_bear_agent
from finance_mcp.reasoning.bull_agent import run_bull_agent
from finance_mcp.reasoning.judge_agent import run_judge_agent
from finance_mcp.reasoning.schemas import AgentInput

_MODS = ("finance_mcp.reasoning.bull_agent", "finance_mcp.reasoning.bear_agent")


async def run_system(ticker: str, as_of: str) -> dict:
    f = features(ticker, as_of)
    off = {"success": False, "data": None}
    quote = {"success": True, "data": {"price": f["last_close"], "data_source": "pit", "cache_hit": False}}

    async def _off(*a, **k):
        return off

    async def _quote(*a, **k):
        return quote

    agent_input = AgentInput(query=f"Analyze {ticker} as of {as_of}.", ticker=ticker, context={"features": f})
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {"QV_DISABLE_QUERY_PRIOR": "1"}))
        for m in _MODS:
            stack.enter_context(patch(f"{m}.trace_impact", _off))
            stack.enter_context(patch(f"{m}.run_news_pipeline", _off))
            stack.enter_context(patch(f"{m}.get_quote", _quote))
        t0 = time.perf_counter()
        bull = await run_bull_agent(agent_input)
        bear = await run_bear_agent(agent_input, bull_thesis=bull)
        rebuttal = orchestrator._generate_rebuttal(bull, bear)
        judge = run_judge_agent(bull, bear, bull_rebuttal=rebuttal)
        latency_ms = (time.perf_counter() - t0) * 1000
    return {
        "verdict": judge.verdict,
        "bull_confidence": bull.confidence,
        "bear_confidence": bear.confidence,
        "latency_ms": round(latency_ms, 2),
        "features": f,
    }
