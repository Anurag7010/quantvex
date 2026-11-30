from __future__ import annotations

import logging
import os
from typing import List

from finance_mcp.reasoning.schemas import AgentInput, AgentOutput
from finance_mcp.services import get_quote, run_news_pipeline, trace_impact

logger = logging.getLogger(__name__)

_NEWS_KEYWORDS = (
    "war",
    "conflict",
    "sanction",
    "disruption",
    "shutdown",
    "shortage",
    "crisis",
    "hike",
    "geopolitical",
    "risk",
    "supply",
    "chain",
    "tariff",
    "recession",
)

# Words that signal the user is asking from a bullish/constructive framing.
# Symmetric counterpart lives in bear_agent._BEAR_QUERY_WORDS.
_BULL_QUERY_WORDS = frozenset(
    {"buy", "bullish", "invest", "long", "upside", "growth",
     "opportunity", "strong", "worth buying", "good investment", "recovery", "momentum"}
)


def _should_run_news(query: str) -> bool:
    query_l = query.lower()
    return any(keyword in query_l for keyword in _NEWS_KEYWORDS)


def _query_bull_prior(query: str) -> float:
    """Return a confidence boost (0–0.20) when the query is framed bullishly.

    Symmetric with bear_agent._query_bear_prior.  Uses query framing as a
    legitimate prior: "Should I buy X?" genuinely asks for upside validation.
    """
    if os.getenv("QV_DISABLE_QUERY_PRIOR") == "1":
        return 0.0
    q = query.lower()
    bull_hits = sum(1 for w in _BULL_QUERY_WORDS if w in q)
    # Bear framing in a bull query context reduces the bull prior.
    from finance_mcp.reasoning.bear_agent import _BEAR_QUERY_WORDS  # noqa: PLC0415
    bear_hits = sum(1 for w in _BEAR_QUERY_WORDS if w in q)
    net = max(0, bull_hits - bear_hits)
    return min(net * 0.10, 0.20)


_QUANTITATIVE_MARKERS = ("quote is", "graph shows", "returned 0", "unavailable", "upstream")
_SPECULATIVE_MARKERS = ("selective", "advantaged", "potential", "could", "may ", "rotation", "demand")


def _identify_weakest_claim(signals: List[str], confidence: float) -> str:
    """Return the most contestable claim for the bear agent to target."""
    if not signals or confidence < 0.5:
        return "Core upside thesis is weakly supported by available data."

    # Prefer speculative/narrative signals as the weakest (most contestable)
    for sig in signals:
        lower = sig.lower()
        if any(m in lower for m in _SPECULATIVE_MARKERS):
            return sig

    # Fall back to last non-quantitative signal (most marginal, least supported)
    for sig in reversed(signals):
        lower = sig.lower()
        if not any(m in lower for m in _QUANTITATIVE_MARKERS):
            return sig

    # Last resort: last signal
    return signals[-1]


async def run_bull_agent(agent_input: AgentInput) -> AgentOutput:
    """Build a constructive (upside) case from MCP tool evidence."""
    ticker = (agent_input.ticker or "").strip().upper() or None

    signals: List[str] = []
    # Base + query-framing prior (symmetric with bear_agent).
    confidence = 0.35 + _query_bull_prior(agent_input.query)

    if ticker:
        try:
            quote_res = await get_quote(ticker)
            if quote_res["success"] and quote_res.get("data"):
                data = quote_res["data"]
                price = data.get("price")
                source = data.get("data_source", "unknown")
                cache_hit = data.get("cache_hit", False)
                signals.append(
                    f"Latest {ticker} quote is {price} (source: {source}, cache={cache_hit})."
                )
                confidence += 0.08  # reduced from 0.12 — having a price is data, not a buy signal
        except Exception as exc:  # noqa: BLE001
            logger.warning("bull_agent quote.latest failed: %s", exc)

        try:
            impact_res = await trace_impact(ticker, hops=2)
            if impact_res["success"] and impact_res.get("data"):
                impacted = impact_res["data"].get("impacted_count", 0)
                if impacted > 0:
                    signals.append(
                        f"Graph shows {impacted} downstream dependents, indicating strategic supply importance."
                    )
                    confidence += 0.12
                else:
                    signals.append(
                        f"Supply chain graph returned 0 dependents for {ticker} — graph may not yet be seeded for this ticker."
                    )
        except Exception as exc:  # noqa: BLE001
            logger.warning("bull_agent trace_impact failed: %s", exc)
            signals.append(f"Supply chain graph unavailable ({type(exc).__name__}); graph-based signals excluded.")

    if _should_run_news(agent_input.query):
        try:
            news_res = await run_news_pipeline(
                query=agent_input.query,
                ticker=ticker,
                limit=5,
                max_hops=2,
            )
            if news_res["success"] and news_res.get("data"):
                events_found = news_res["data"].get("events_found", 0)
                cascade = news_res["data"].get("total_cascade_companies", 0)
                if events_found > 0:
                    signals.append(
                        f"Detected {events_found} disruption signals that can re-price leaders and substitute winners."
                    )
                    confidence += 0.08
                if cascade > 0:
                    signals.append(
                        f"Cascade touches {cascade} companies, creating selective upside for advantaged firms."
                    )
                    confidence += 0.06
        except Exception as exc:  # noqa: BLE001
            logger.warning("bull_agent analyze_news_impact failed: %s", exc)

    # Pre-registered for Benchmark v2 on 2026-11-30; must not be tuned after results are seen.
    f = agent_input.context.get("features")
    if f:
        if f["ret_20d"] > 0:
            confidence += 0.06
            signals.append(f"20-day return is positive ({f['ret_20d']:+.2%}).")
        if f["ret_60d"] > 0:
            confidence += 0.06
            signals.append(f"60-day return is positive ({f['ret_60d']:+.2%}).")
        if f["dist_52w_high"] >= -0.05:
            confidence += 0.04
            signals.append(f"Price is within 5% of its 52-week high ({f['dist_52w_high']:+.2%}).")

    if not signals:
        signals.append("Limited hard signals available; upside case is currently weakly supported.")

    confidence = max(0.0, min(confidence, 0.95))
    weakest_claim = _identify_weakest_claim(signals, confidence)

    label = f"Bull case for {ticker}" if ticker else "Bull case"
    reasoning = f"{label}: " + " ".join(signals)

    return AgentOutput(
        stance="bull",
        reasoning=reasoning,
        signals=signals,
        confidence=confidence,
        metadata={"weakest_claim": weakest_claim},
    )
