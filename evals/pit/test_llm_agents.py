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

    async def __call__(self, messages, tools=None, max_tokens=300, tool_choice=None):
        self.seen.append((messages, tools))
        self.choices = getattr(self, "choices", []) + [tool_choice]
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


def sides(bull="0.7", bear="0.4", judge="neutral", facts=False):
    look = [resp(None, 50, [call("aapl")])] if facts else []
    return FakeChat({"bull": look + [resp(SIDE % ("bull", bull), 100), resp(SIDE % ("bull", "0.6"), 90)],
                     "bear": look[:] + [resp(SIDE % ("bear", bear), 120)], "judge": [resp(JUDGE % judge, 80)]})


def test_debate_order_tokens_and_verdict():
    chat = sides()
    r = go(la.run_debate(chat, "AAPL", "2025-01-02"))
    assert r["verdict"] == "NEUTRAL" and r["tokens"] == 390 and r["tool_calls"] == 0
    assert [t["role"] for t in r["trace"]] == ["bull", "bear", "bull_rebuttal", "judge"]
    assert all(tools is None for _, tools in chat.seen)
    users = [m[1]["content"] for m, _ in chat.seen]
    assert "Bull case to attack" in users[1] and "Bear attack" in users[2] and "Bull rebuttal" in users[3]


def test_tool_protocol_forced_call_then_fresh_prompt_with_spy_added():
    asked = []

    def feats(t):
        asked.append(t)
        return {"ret_20d": 0.01}

    chat = sides(facts=True)
    r = go(la.run_debate(chat, "AAPL", "2025-01-02", feats))
    assert asked == ["AAPL", "SPY"] * 2 and r["tool_calls"] == 2 and r["tokens"] == 490
    assert r["trace"][0]["requested"] == ["AAPL"] and r["trace"][0]["auto_added"] == ["SPY"]
    assert [c for c in chat.choices if c] == ["required", "required"]
    for messages, tools in chat.seen:
        assert len(messages) == 2 and all("tool_calls" not in m for m in messages)  # no replayed tool turns
    assert "SPY={" in chat.seen[1][0][1]["content"] and "SPY={" in chat.seen[4][0][1]["content"]


def test_trace_uses_client_latency_not_pacing_wait():
    r = resp("x")
    r.latency_ms = 12.4

    async def paced(*a, **k):
        await asyncio.sleep(0.05)
        return r

    trace = []
    go(la.ask(paced, "judge", "s", "u", trace=trace))
    assert trace[0]["latency_ms"] == 12


def test_other_tickers_are_refused():
    asked = []
    chat = FakeChat({"judge": [resp(None, 5, [call("MSFT")])]})
    facts = go(la.lookup(chat, "x", "s", "u", ticker="AAPL", trace=[],
                         features_fn=lambda t: asked.append(t) or {"a": 1}))
    assert asked == ["AAPL", "SPY"] and "MSFT" not in facts


def test_data_failure_in_a_requested_tool_call_raises():
    def feats(t):
        if t == "AAPL":  # the ticker the model asked for, not the auto-added one
            raise ConnectionError("no price data")
        return {"a": 1}

    chat = FakeChat({"judge": [resp(None, 5, [call("AAPL")])]})
    with pytest.raises(ConnectionError):
        go(la.lookup(chat, "x", "s", "u", ticker="AAPL", trace=[], features_fn=feats))


@pytest.mark.parametrize("judge", [JUDGE % "BUY", "I think it goes up", '{"verdict":"BULLISH","confidence":3}'])
def test_invalid_judge_output_is_error_not_neutral(judge):
    chat = sides()
    chat.script["judge"] = [resp(judge, 50)]
    with pytest.raises(la.LLMAgentError) as e:
        go(la.run_debate(chat, "AAPL", "2025-01-02"))
    assert e.value.tokens == 360


def test_invalid_side_and_truncation_are_errors():
    with pytest.raises(la.LLMAgentError) as e:
        go(la.run_debate(FakeChat({"bull": [resp("nope", 10)]}), "AAPL", "2025-01-02"))
    assert e.value.tokens == 10
    cut = FakeChat({"bull": [resp('{"stance":', 300, finish="length")]})
    with pytest.raises(la.LLMAgentError, match="truncated"):
        go(la.run_debate(cut, "AAPL", "2025-01-02"))


def test_run_systems_with_fake_chat(monkeypatch):
    monkeypatch.setattr(run, "PACER", run.Pacer())
    monkeypatch.setattr(run.baselines, "chat", sides(facts=True))
    monkeypatch.setattr(run, "_feats", lambda case: lambda t: {"ret_20d": 0.0})
    case = {"ticker": "AAPL", "as_of": "2025-01-02"}
    r = go(run.SYSTEMS["debate_tools"](case, {}))
    assert r["pred"] == "HOLD" and r["tokens"] == 490 and len(r["trace"]) == 6

    async def single(messages, tools=None, max_tokens=300, tool_choice=None):
        return resp(None, 30, [call("SPY")]) if tools else resp("BEARISH", 40)

    monkeypatch.setattr(run.baselines, "chat", single)
    r = go(run.SYSTEMS["llm_tools"](case, {}))
    assert r["pred"] == "BEARISH" and r["tokens"] == 70 and r["tool_calls"] == 1

    async def recall(messages, **k):
        r = resp('{"label":"HOLD","remembers":false,"confidence":0.2}', 40)
        r.latency_ms = 5.0
        return r

    monkeypatch.setattr(run.baselines, "chat", recall)
    r = go(run.SYSTEMS["llm_recall"](case, {}))
    assert r["pred"] == "HOLD" and r["remembers"] is False
