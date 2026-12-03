"""
Multi-Agent Analysis Tool Handler
MCP tool: multi_agent_analysis
"""

from __future__ import annotations

import re
import time
from typing import Optional

from finance_mcp.reasoning.orchestrator import run_multi_agent_analysis
from mcp_server.config import get_settings
from mcp_server.schemas import ToolResponse
from mcp_server.utils.logging import get_logger

logger = get_logger(__name__)

_PRICE_RE = re.compile(r"quote is ([\d.]+)")


def _extract_price_from_result(result: dict) -> Optional[float]:
    """Parse the live price from bull-case signals (set during quote.latest call)."""
    for signal in result.get("bull_case", {}).get("signals", []):
        m = _PRICE_RE.search(signal)
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                pass
    return None


def _llm_chat():
    """Groq chat callable for the LLM debate, or None when QV_LLM_AGENTS is off or no key is set."""
    s = get_settings()
    if not s.qv_llm_agents:
        return None
    if not s.groq_api_key:
        logger.warning("llm_agents_enabled_without_groq_key")
        return None
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=s.groq_api_key, base_url=s.groq_base_url, max_retries=1, timeout=30)

    async def chat(messages, tools=None, max_tokens=300, tool_choice=None):
        kw = {"tools": tools, "tool_choice": tool_choice} if tools else {}
        return await client.chat.completions.create(
            model=s.groq_model, messages=messages, temperature=0,
            extra_body={"reasoning_effort": "low", "max_completion_tokens": max_tokens}, **kw)
    return chat


async def handle_multi_agent_analysis(
    query: str,
    ticker: Optional[str] = None,
    agent_id: Optional[str] = None,
) -> ToolResponse:
    """Run adversarial bull/bear/judge reasoning and return a structured verdict."""
    start_time = time.time()

    if not isinstance(query, str) or not query.strip():
        return ToolResponse(success=False, error="'query' must be a non-empty string.")

    query = query.strip()
    ticker = (ticker or "").strip().upper() or None

    logger.info(
        "multi_agent_analysis_request",
        query=query,
        ticker=ticker,
        agent_id=agent_id,
    )

    try:
        result = await run_multi_agent_analysis(query=query, ticker=ticker, chat=_llm_chat())
        latency_ms = (time.time() - start_time) * 1000

        # Record verdict for accuracy tracking (fire-and-forget; never fails the response)
        try:
            from finance_mcp.verdict_history.tracker import record_verdict
            await record_verdict(
                {
                    "ticker": ticker or result.get("ticker"),
                    "query": query,
                    "verdict": result.get("verdict"),
                    "confidence": result.get("confidence"),
                    "price_at_verdict": _extract_price_from_result(result),
                },
                db_path=get_settings().verdict_db_path,
            )
        except Exception as exc:
            logger.warning("verdict_record_failed", error=str(exc))

        return ToolResponse(
            success=True,
            data=result,
            latency_ms=latency_ms,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("multi_agent_analysis_error", error=str(exc))
        latency_ms = (time.time() - start_time) * 1000
        return ToolResponse(
            success=False,
            error=f"Multi-agent analysis failed: {exc}",
            latency_ms=latency_ms,
        )
