"""QV_LLM_AGENTS: LLM debate overlay in the orchestrator, and fallback to the rule verdict."""
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

import pytest

from finance_mcp.reasoning import orchestrator
from finance_mcp.reasoning.schemas import AgentOutput
from mcp_server.invoke_handlers import multi_agent_analysis as handler

CASE = json.dumps({"stance": "x", "confidence": 0.6, "reasoning": "llm reason", "signals": ["llm signal"]})
VERDICT = json.dumps({"verdict": "BEARISH", "confidence": 0.8, "rationale": "llm rationale"})


async def llm(messages, tools=None, max_tokens=300, tool_choice=None):
    text = VERDICT if "judge" in messages[0]["content"] else CASE
    return NS(choices=[NS(message=NS(content=text, tool_calls=None), finish_reason="stop")], usage=NS(total_tokens=7))


async def broken(*a, **k):
    raise RuntimeError("429")


async def run(chat, ticker="AAPL", confidence=0.5):
    def out(side):
        return AgentOutput(stance=side, reasoning="rule", signals=["Latest quote is 123.45"], confidence=confidence)

    with patch.object(orchestrator, "run_bull_agent", AsyncMock(return_value=out("bull"))), \
            patch.object(orchestrator, "run_bear_agent", AsyncMock(return_value=out("bear"))):
        return await orchestrator.run_multi_agent_analysis("q", ticker=ticker, chat=chat)


async def test_llm_verdict_replaces_rules_and_keeps_shape():
    rules, r = await run(None), await run(llm)
    assert rules["engine"] == "rules" and rules["trace"] == []
    assert set(r) == set(rules) and set(r["judge_verdict"]) == set(rules["judge_verdict"])
    assert r["engine"] == "llm" and r["verdict"] == r["final_verdict"] == r["judge_verdict"]["verdict"] == "SELL"
    assert r["conviction"] == "HIGH" and r["summary"] == "llm rationale" and r["bull_case"]["reasoning"] == "llm reason"
    assert [s["role"] for s in r["trace"]] == ["bull", "bear", "bull_rebuttal", "judge"]
    assert handler._extract_price_from_result(r) == 123.45


async def test_llm_failure_falls_back_to_rule_verdict():
    rules, r = await run(None), await run(broken)
    assert r["engine"] == "rules_fallback" and r["verdict"] == rules["verdict"] and r["summary"] == rules["summary"]


async def test_llm_never_overrides_insufficient_data():
    r = await run(llm, confidence=0.2)
    assert r["verdict"] == "INSUFFICIENT DATA" and r["engine"] == "rules"


@pytest.mark.parametrize("on,key,built", [(False, "k", False), (True, "", False), (True, "k", True)])
def test_flag_controls_llm_client(on, key, built):
    s = NS(qv_llm_agents=on, groq_api_key=key, groq_base_url="https://x.test", groq_model="m")
    with patch.object(handler, "get_settings", lambda: s):
        assert (handler._llm_chat() is not None) == built
