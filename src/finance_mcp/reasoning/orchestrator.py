from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any, Dict

from finance_mcp.reasoning.bear_agent import run_bear_agent
from finance_mcp.reasoning.bull_agent import run_bull_agent
from finance_mcp.reasoning.judge_agent import run_judge_agent
from finance_mcp.reasoning.llm_agents import Chat, run_debate
from finance_mcp.reasoning.schemas import AgentInput, AgentOutput

logger = logging.getLogger(__name__)

_TICKER_RE = re.compile(r"\b[A-Z]{1,5}(?:USDT)?\b")
_COMMON_WORDS = {
    "WHAT",
    "WILL",
    "HAPPEN",
    "IF",
    "THE",
    "AND",
    "WITH",
    "IMPACT",
    "ON",
    "IS",
    "TO",
    "OF",
    "DUE",
}


def _extract_ticker(query: str) -> str | None:
    for match in _TICKER_RE.findall(query.upper()):
        if match not in _COMMON_WORDS and len(match) > 1:
            return match
    return None


def _fallback_case(stance: str, error: Exception | str) -> AgentOutput:
    msg = str(error)
    return AgentOutput(
        stance=stance,
        reasoning=f"{stance.title()} agent unavailable; fallback mode active ({msg}).",
        signals=[f"{stance.title()} agent fallback triggered."],
        confidence=0.2,
    )


def _generate_rebuttal(bull_case: AgentOutput, bear_case: AgentOutput) -> str:
    """Generate a brief bull rebuttal to the bear's targeted attack (≤50 tokens)."""
    attack_target = bear_case.metadata.get("attack_target")
    if not attack_target:
        return "Bull thesis stands; no specific claim was targeted."
    if bull_case.confidence >= bear_case.confidence * 0.85:
        return (
            f"Bull maintains: the concern about '{attack_target}' "
            "is acknowledged but does not invalidate the core supply-chain thesis."
        )
    return (
        f"Bull concedes '{attack_target}' is less certain than stated. "
        "The thesis relies on the remaining supporting signals."
    )


_LLM_VERDICT = {"BULLISH": "BUY", "NEUTRAL": "HOLD", "BEARISH": "SELL"}


def _conviction(confidence: float) -> str:
    return "HIGH" if confidence >= 0.7 else "MODERATE" if confidence >= 0.5 else "LOW"


async def _llm_overlay(chat: Chat, ticker: str, bull_case: AgentOutput, bear_case: AgentOutput) -> Dict[str, Any]:
    """LLM debate over the live evidence the rule agents gathered; returns the response fields it replaces."""
    signals = dict.fromkeys(x[:220] for x in bull_case.signals + bear_case.signals)
    evidence = ("\nUse only the evidence below; do not add facts from memory. If it is thin, lower your confidence."
                "\nEvidence:\n- " + "\n- ".join(signals))
    d = await run_debate(chat, ticker, date.today().isoformat(), evidence=evidence)
    bull, bear, confidence = d["bull"], d["bear"], d["confidence"]
    verdict, pct = _LLM_VERDICT[d["verdict"]], round(confidence * 100, 1)
    common = {"verdict": verdict, "conviction": _conviction(confidence), "composite_confidence": pct,
              "confidence_gap": round(abs(bull["confidence"] - bear["confidence"]) * 100, 1),
              "summary": d["rationale"], "time_horizon": "30 trading days",
              "key_drivers": {"bull_drivers": bull["signals"], "bear_drivers": bear["signals"]}}
    return {**common, "final_verdict": verdict, "confidence": confidence, "bull_rebuttal": d["rebuttal"]["reasoning"],
            "bull": bull, "bear": bear, "trace": d["trace"], "judge": common}


async def run_multi_agent_analysis(query: str, ticker: str | None = None, chat: Chat | None = None) -> Dict[str, Any]:
    """Run sequential adversarial debate (bull → bear attack → bull rebuttal → judge).

    chat: optional LLM client. With it, LLM agents debate the same live evidence; on any failure the rule verdict stands.
    """
    resolved_ticker = (ticker or "").strip().upper() or _extract_ticker(query)
    agent_input = AgentInput(query=query, ticker=resolved_ticker)

    # Step 1: Bull builds thesis with weakest_claim in metadata
    try:
        bull_case = await run_bull_agent(agent_input)
    except Exception as exc:
        logger.error("bull_agent_failed", exc_info=exc)
        bull_case = _fallback_case("bull", exc)

    # Step 2: Bear attacks bull's weakest claim specifically
    try:
        bear_case = await run_bear_agent(agent_input, bull_thesis=bull_case)
    except Exception as exc:
        logger.error("bear_agent_failed", exc_info=exc)
        bear_case = _fallback_case("bear", exc)

    # Step 3: Bull rebuttal (brief; maintains or concedes weakest claim)
    bull_rebuttal = _generate_rebuttal(bull_case, bear_case)

    # Step 4: Judge evaluates full transcript
    judge = run_judge_agent(bull_case, bear_case, bull_rebuttal=bull_rebuttal)

    result = {
        "query": query,
        "ticker": resolved_ticker,
        "engine": "rules",
        "trace": [],
        "bull_case": {
            "reasoning": bull_case.reasoning,
            "signals": bull_case.signals,
            "confidence": bull_case.confidence,
            "weakest_claim": bull_case.metadata.get("weakest_claim"),
        },
        "bear_case": {
            "reasoning": bear_case.reasoning,
            "signals": bear_case.signals,
            "confidence": bear_case.confidence,
            "attack_target": bear_case.metadata.get("attack_target"),
        },
        "bull_rebuttal": bull_rebuttal,
        "judge_verdict": judge.model_dump(),
        "final_verdict": judge.verdict,
        "verdict": judge.verdict,
        "conviction": judge.conviction,
        "confidence": judge.composite_confidence / 100.0,
        "composite_confidence": judge.composite_confidence,
        "confidence_gap": judge.confidence_gap,
        "summary": judge.summary,
        "key_drivers": judge.key_drivers,
        "time_horizon": judge.time_horizon,
        "generated_at": judge.generated_at,
    }
    # no live evidence: an LLM would fill the gap with invented facts, so INSUFFICIENT DATA stands
    if chat and resolved_ticker and judge.verdict != "INSUFFICIENT DATA":
        try:
            llm = await _llm_overlay(chat, resolved_ticker, bull_case, bear_case)
        except Exception as exc:  # LLM output, network or quota: the rule verdict is still valid
            logger.warning("llm_debate_failed_using_rules", exc_info=exc)
            result["engine"] = "rules_fallback"
            return result
        for side in ("bull", "bear"):
            case = llm.pop(side)
            result[f"{side}_case"].update(reasoning=case["reasoning"], confidence=case["confidence"])
        result["judge_verdict"].update(
            llm.pop("judge"), bull_confidence=round(result["bull_case"]["confidence"] * 100, 1),
            bear_confidence=round(result["bear_case"]["confidence"] * 100, 1))
        result.update(llm, engine="llm")
    return result
