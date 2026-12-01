import asyncio
import json
from types import SimpleNamespace as NS

import pytest

from evals.pit import run
from finance_mcp.reasoning import llm_agents as la


def resp(content=None, tokens=10, calls=None, finish="stop"):
    msg = NS(content=content, tool_calls=calls)
    return NS(choices=[NS(message=msg, finish_reason=finish)], usage=NS(total_tokens=tokens))


def call(ticker, cid="c1"):
    return NS(id=cid, function=NS(name="get_features", arguments=json.dumps({"ticker": ticker})))


class FakeChat:
    """Replies by system prompt role; `script` maps role -> list of responses (popped in order)."""

    def __init__(self, script):
        self.script, self.seen = script, []

    async def __call__(self, messages, tools=None, max_tokens=300):
        self.seen.append((messages, tools))
        sys = messages[0]["content"]
        role = "bull" if "bull analyst" in sys else "bear" if "bear analyst" in sys else "judge"
        return self.script[role].pop(0)


SIDE = '{"stance":"%s","confidence":%s,"reasoning":"r","signals":["s"]}'
JUDGE = '```json\n{"verdict":"%s","confidence":0.6,"rationale":"x"}\n```'


def go(coro):
    return asyncio.run(coro)


def test_parse_json_tolerates_fences_and_prose():
    assert la.parse_json('Sure:\n```json\n{"a": 1}\n```') == {"a": 1}
    assert la.parse_json('{"a": {"b": 2}} trailing') == {"a": {"b": 2}}
    for bad in ("", "no json", "[1, 2]", '{"a": '):
        with pytest.raises(ValueError):
            la.parse_json(bad)


def test_debate_sums_tokens_and_maps_verdict():
    chat = FakeChat({"bull": [resp(SIDE % ("bull", 0.7), 100)], "bear": [resp(SIDE % ("bear", 0.4), 120)],
                     "judge": [resp(JUDGE % "neutral", 80)]})
    r = go(la.run_debate(chat, "AAPL", "2025-01-02"))
    assert r["verdict"] == "NEUTRAL" and r["tokens"] == 300 and r["tool_calls"] == 0
    assert r["bull"]["confidence"] == 0.7 and r["bear"]["confidence"] == 0.4
    assert all(tools is None for _, tools in chat.seen)
    judge_user = chat.seen[-1][0][1]["content"]
    assert "Bull:" in judge_user and "Bear:" in judge_user


def test_tool_call_loop_executes_point_in_time_tool():
    asked = []

    def feats(t):
        asked.append(t)
        return {"ret_20d": 0.01}

    chat = FakeChat({"bull": [resp(None, 50, [call("aapl"), call("SPY", "c2")]), resp(SIDE % ("bull", 0.5), 60)],
                     "bear": [resp(None, 40, [call("MSFT")]), resp(SIDE % ("bear", 0.5), 30)],
                     "judge": [resp(JUDGE % "BULLISH", 20)]})
    r = go(la.run_debate(chat, "AAPL", "2025-01-02", feats))
    assert r["verdict"] == "BULLISH" and r["tokens"] == 200 and r["tool_calls"] == 3
    assert asked == ["AAPL", "SPY"]  # MSFT is refused: only the case ticker or SPY
    bear_msgs = [m for m, _ in chat.seen if "bear analyst" in m[0]["content"]][-1]
    assert "error" in json.loads(bear_msgs[-1]["content"])
    assert bear_msgs[-2]["tool_calls"][0]["function"]["name"] == "get_features"


@pytest.mark.parametrize("judge", [JUDGE % "BUY", "I think it goes up", '{"verdict":"BULLISH","confidence":3}'])
def test_invalid_judge_output_is_error_not_neutral(judge):
    chat = FakeChat({"bull": [resp(SIDE % ("bull", 0.7), 100)], "bear": [resp(SIDE % ("bear", 0.4), 100)],
                     "judge": [resp(judge, 50)]})
    with pytest.raises(la.LLMAgentError) as e:
        go(la.run_debate(chat, "AAPL", "2025-01-02"))
    assert e.value.tokens == 250


def test_invalid_side_and_runaway_tools_and_truncation_are_errors():
    chat = FakeChat({"bull": [resp("nope", 10)], "bear": [resp(SIDE % ("bear", 0.4), 15)]})
    with pytest.raises(la.LLMAgentError) as e:
        go(la.run_debate(chat, "AAPL", "2025-01-02"))
    assert e.value.tokens == 25
    loop = FakeChat({"bull": [resp(None, 5, [call("AAPL")]) for _ in range(5)]})
    with pytest.raises(la.LLMAgentError, match="still calling tools") as e:
        go(la.run_side(loop, "bull", "AAPL", "2025-01-02", lambda t: {}))
    assert e.value.tokens == 5 * (la.MAX_TOOL_ROUNDS + 1)
    cut = FakeChat({"bull": [resp('{"stance":', 300, finish="length")]})
    with pytest.raises(la.LLMAgentError, match="truncated"):
        go(la.run_side(cut, "bull", "AAPL", "2025-01-02"))


def test_run_systems_with_fake_chat(monkeypatch):
    chat = FakeChat({"bull": [resp(None, 10, [call("AAPL")]), resp(SIDE % ("bull", 0.7), 10)],
                     "bear": [resp(SIDE % ("bear", 0.2), 10)], "judge": [resp(JUDGE % "NEUTRAL", 10)]})
    monkeypatch.setattr(run.baselines, "chat", chat)
    monkeypatch.setattr(run, "_feats", lambda case: lambda t: {"ret_20d": 0.0})
    case = {"ticker": "AAPL", "as_of": "2025-01-02"}
    r = go(run.SYSTEMS["debate_tools"](case, {}))
    assert r["pred"] == "HOLD" and r["tokens"] == 40 and r["tool_calls"] == 1

    async def single(messages, tools=None, max_tokens=300):
        if messages[-1]["role"] == "user":
            return resp(None, 30, [call("SPY")])
        return resp("BEARISH", 40)

    monkeypatch.setattr(run.baselines, "chat", single)
    r = go(run.SYSTEMS["llm_tools"](case, {}))
    assert r["pred"] == "BEARISH" and r["tokens"] == 70 and r["tool_calls"] == 1
