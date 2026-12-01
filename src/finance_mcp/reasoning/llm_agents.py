"""LLM bull / bear / judge agents (structured JSON, optional get_features tool).

Dependencies are injected so this module stays independent of evals/ and of any HTTP client:
- chat(messages, tools, max_tokens) -> OpenAI-shaped response (choices[0].message, usage.total_tokens)
- features_fn(ticker) -> dict of point-in-time features; the caller binds the as-of date.
Invalid model output raises LLMAgentError; it is never mapped to a neutral verdict.
"""
from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Awaitable, Callable

Chat = Callable[..., Awaitable[Any]]
FeaturesFn = Callable[[str], dict]

VERDICTS = ("BULLISH", "NEUTRAL", "BEARISH")
MAX_TOOL_ROUNDS = 2
TASK = ("Question: will the stock beat SPY by more than 2% over the next 30 trading days after the given date? "
        "Use only information available as of that date. ")
_AGENT_SYS = ("You are the {side} analyst in a stock debate. " + TASK +
              "Make the strongest honest {side} case. Reply with only JSON: "
              '{{"stance":"{stance}","confidence":<0-1, strength of the {side} case>,'
              '"reasoning":"<=60 words","signals":["short signal",...]}}')
BULL_SYS = _AGENT_SYS.format(side="bull", stance="bull")
BEAR_SYS = _AGENT_SYS.format(side="bear", stance="bear")
JUDGE_SYS = ("You are the judge of a stock debate. " + TASK +
             "Weigh the bull and bear cases. BULLISH = beats SPY by >2%, BEARISH = trails SPY by >2%, "
             "NEUTRAL = neither. Reply with only JSON: "
             '{"verdict":"BULLISH|NEUTRAL|BEARISH","confidence":<0-1>,"rationale":"<=40 words"}')
TOOL_HINT = "\nYou may call get_features for point-in-time price features (the stock or SPY)."

GET_FEATURES_TOOL = {
    "type": "function",
    "function": {
        "name": "get_features",
        "description": "Point-in-time price features as of the case date: 20d/60d return, 20d volatility, "
                       "distance from 52-week high.",
        "parameters": {"type": "object",
                       "properties": {"ticker": {"type": "string", "description": "The case ticker or SPY"}},
                       "required": ["ticker"]},
    },
}


class LLMAgentError(Exception):
    """Unusable model output. `tokens` = tokens already spent, so callers can still account for them."""

    def __init__(self, msg: str, tokens: int = 0):
        super().__init__(msg)
        self.tokens = tokens


def parse_json(text: str | None) -> dict:
    """First JSON object in text (tolerates code fences and surrounding prose)."""
    s = (text or "").strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    start = s.find("{")
    if start < 0:
        raise ValueError(f"no JSON object in output: {text!r}")
    obj, _ = json.JSONDecoder().raw_decode(s[start:])
    if not isinstance(obj, dict):
        raise ValueError(f"JSON is not an object: {text!r}")
    return obj


def _confidence(v: Any) -> float:
    c = float(v)
    if not 0.0 <= c <= 1.0:
        raise ValueError(f"confidence out of range: {v!r}")
    return c


def _run_tool(call: Any, allowed: set[str], features_fn: FeaturesFn) -> str:
    try:
        if call.function.name != "get_features":
            raise ValueError(f"unknown tool {call.function.name}")
        t = str(json.loads(call.function.arguments or "{}").get("ticker", "")).upper()
        if t not in allowed:
            raise ValueError(f"ticker must be one of {sorted(allowed)}")
        return json.dumps(features_fn(t), separators=(",", ":"), default=str)
    except Exception as e:  # tool errors go back to the model, not up the stack
        return json.dumps({"error": str(e)})


async def chat_with_tools(chat: Chat, system: str, user: str, *, ticker: str,
                          features_fn: FeaturesFn | None = None, max_tokens: int = 300) -> tuple[str, int, int]:
    """Run one model turn, executing get_features calls. Returns (final text, total tokens, tool calls)."""
    messages: list[dict] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    tools = [GET_FEATURES_TOOL] if features_fn else None
    tokens = n_calls = 0
    for _ in range(MAX_TOOL_ROUNDS + 1):
        resp = await chat(messages, tools=tools, max_tokens=max_tokens)
        tokens += getattr(getattr(resp, "usage", None), "total_tokens", 0) or 0
        choice = resp.choices[0]
        msg = choice.message
        calls = getattr(msg, "tool_calls", None) or []
        if not calls:
            if getattr(choice, "finish_reason", None) == "length":
                raise LLMAgentError("output truncated (max tokens)", tokens)
            return msg.content or "", tokens, n_calls
        if not features_fn:
            raise LLMAgentError("tool call without tools enabled", tokens)
        messages.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": [{"id": c.id, "type": "function",
                                         "function": {"name": c.function.name, "arguments": c.function.arguments}}
                                        for c in calls]})
        for c in calls:
            n_calls += 1
            messages.append({"role": "tool", "tool_call_id": c.id,
                             "content": _run_tool(c, {ticker.upper(), "SPY"}, features_fn)})
    raise LLMAgentError(f"still calling tools after {MAX_TOOL_ROUNDS} rounds", tokens)


def _case_msg(ticker: str, as_of: str, tools: bool) -> str:
    return f"Ticker: {ticker}\nDate: {as_of}" + (TOOL_HINT if tools else "")


async def run_side(chat: Chat, side: str, ticker: str, as_of: str,
                   features_fn: FeaturesFn | None = None) -> dict:
    """Bull or bear case: {stance, confidence, reasoning, signals, tokens, tool_calls}."""
    system = BULL_SYS if side == "bull" else BEAR_SYS
    text, tokens, n = await chat_with_tools(chat, system, _case_msg(ticker, as_of, bool(features_fn)),
                                            ticker=ticker, features_fn=features_fn, max_tokens=400)
    try:
        o = parse_json(text)
        signals = o.get("signals") or []
        if not isinstance(signals, list):
            raise ValueError("signals must be a list")
        out = {"stance": side, "confidence": _confidence(o["confidence"]),
               "reasoning": " ".join(str(o.get("reasoning", "")).split()[:60]),
               "signals": [str(s) for s in signals][:6]}
    except (ValueError, KeyError, TypeError) as e:
        raise LLMAgentError(f"{side}: invalid output: {e}", tokens) from e
    return {**out, "tokens": tokens, "tool_calls": n}


async def run_judge(chat: Chat, ticker: str, as_of: str, bull: dict, bear: dict) -> dict:
    """{verdict, confidence, rationale, tokens}. The judge sees only the two cases, no tools."""
    def brief(c: dict) -> str:
        return json.dumps({k: c[k] for k in ("confidence", "reasoning", "signals")}, separators=(",", ":"))

    user = f"Ticker: {ticker}\nDate: {as_of}\nBull: {brief(bull)}\nBear: {brief(bear)}"
    text, tokens, _ = await chat_with_tools(chat, JUDGE_SYS, user, ticker=ticker, max_tokens=300)
    try:
        o = parse_json(text)
        verdict = str(o["verdict"]).strip().upper()
        if verdict not in VERDICTS:
            raise ValueError(f"bad verdict {o['verdict']!r}")
        out = {"verdict": verdict, "confidence": _confidence(o["confidence"]),
               "rationale": str(o.get("rationale", ""))}
    except (ValueError, KeyError, TypeError) as e:
        raise LLMAgentError(f"judge: invalid output: {e}", tokens) from e
    return {**out, "tokens": tokens}


async def run_debate(chat: Chat, ticker: str, as_of: str, features_fn: FeaturesFn | None = None) -> dict:
    """Bull and bear (concurrently), then judge. `tokens` sums every call; errors carry tokens spent so far."""
    res = await asyncio.gather(run_side(chat, "bull", ticker, as_of, features_fn),
                               run_side(chat, "bear", ticker, as_of, features_fn), return_exceptions=True)
    spent = sum(r["tokens"] if isinstance(r, dict) else getattr(r, "tokens", 0) for r in res)
    for r in res:
        if isinstance(r, BaseException):
            if isinstance(r, LLMAgentError):
                raise LLMAgentError(str(r), spent) from r
            raise r
    bull, bear = res
    try:
        judge = await run_judge(chat, ticker, as_of, bull, bear)
    except LLMAgentError as e:
        raise LLMAgentError(str(e), spent + e.tokens) from e
    return {"verdict": judge["verdict"], "confidence": judge["confidence"], "rationale": judge["rationale"],
            "bull": bull, "bear": bear, "tokens": spent + judge["tokens"],
            "tool_calls": bull["tool_calls"] + bear["tool_calls"]}
