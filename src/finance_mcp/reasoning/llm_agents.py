"""LLM bull / bear / judge agents (structured JSON, optional get_features tool).

Dependencies are injected so this module stays independent of evals/ and of any HTTP client:
- chat(messages, tools, max_tokens, tool_choice) -> OpenAI-shaped response (choices[0].message, usage.total_tokens)
- features_fn(ticker) -> dict of point-in-time features; the caller binds the as-of date.
Invalid model output raises LLMAgentError; it is never mapped to a neutral verdict.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Awaitable, Callable

Chat = Callable[..., Awaitable[Any]]
FeaturesFn = Callable[[str], dict]

VERDICTS = ("BULLISH", "NEUTRAL", "BEARISH")
SIDE_TOKENS = 400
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
TOOL_HINT = "\nCall get_features for point-in-time price features (the stock and SPY)."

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
    except Exception as e:  # a bad request from the model goes back to the model
        return json.dumps({"error": str(e)})
    # a data failure is not the model's fault: let it raise, never answer from an error message
    return json.dumps(features_fn(t), separators=(",", ":"), default=str)


def _tokens(resp: Any) -> int:
    return getattr(getattr(resp, "usage", None), "total_tokens", 0) or 0


async def ask(chat: Chat, role: str, system: str, user: str, *, trace: list, max_tokens: int = 300) -> str:
    """One call without tools; appends a trace step."""
    t0 = time.perf_counter()
    resp = await chat([{"role": "system", "content": system}, {"role": "user", "content": user}],
                      tools=None, max_tokens=max_tokens)
    trace.append(_step(role, resp, t0))
    choice = resp.choices[0]
    if getattr(choice, "finish_reason", None) == "length":
        raise LLMAgentError(f"{role}: output truncated (max tokens)", spent(trace))
    return choice.message.content or ""


def _step(role: str, resp: Any, t0: float, **extra: Any) -> dict:
    ms = getattr(resp, "latency_ms", None)  # set by clients that pace calls; else wall time
    return {"role": role, "tokens": _tokens(resp),
            "latency_ms": round((time.perf_counter() - t0) * 1000 if ms is None else ms), **extra}


def spent(trace: list) -> int:
    return sum(s["tokens"] for s in trace)


async def lookup(chat: Chat, role: str, system: str, user: str, *, ticker: str, features_fn: FeaturesFn,
                 trace: list) -> str:
    """Forced get_features call; returns the results as text to put in a fresh prompt.

    Results are not replayed as tool messages: without tools offered, gpt-oss then asks for SPY again and Groq
    answers HTTP 400. Any of {ticker, SPY} the model did not request is added, so every agent gets the same facts.
    """
    t0 = time.perf_counter()
    resp = await chat([{"role": "system", "content": system}, {"role": "user", "content": user + TOOL_HINT}],
                      tools=[GET_FEATURES_TOOL], max_tokens=300, tool_choice="required")
    calls = getattr(resp.choices[0].message, "tool_calls", None) or []
    allowed = {ticker.upper(), "SPY"}
    requested = [_requested(c) for c in calls]
    facts = {t: _run_tool(c, allowed, features_fn) for c, t in zip(calls, requested) if t in allowed}
    added = [t for t in (ticker.upper(), "SPY") if t not in facts]
    for t in added:
        facts[t] = json.dumps(features_fn(t), separators=(",", ":"), default=str)
    trace.append(_step(f"{role}_lookup", resp, t0, requested=requested, auto_added=added))
    return "\nFeatures: " + " ".join(f"{t}={facts[t]}" for t in sorted(allowed, key=lambda t: t == "SPY"))


def _requested(call: Any) -> str:
    try:
        if call.function.name != "get_features":
            return f"unknown tool {call.function.name}"
        return str(json.loads(call.function.arguments or "{}").get("ticker", "")).upper()
    except (ValueError, AttributeError):
        return "invalid arguments"


def _case_msg(ticker: str, as_of: str) -> str:
    return f"Ticker: {ticker}\nDate: {as_of}"


def tool_calls(trace: list) -> int:
    return sum(len(s.get("requested", [])) for s in trace)


def _parse_side(side: str, text: str, trace: list) -> dict:
    try:
        o = parse_json(text)
        signals = o.get("signals") or []
        if not isinstance(signals, list):
            raise ValueError("signals must be a list")
        return {"stance": side, "confidence": _confidence(o["confidence"]),
                "reasoning": " ".join(str(o.get("reasoning", "")).split()[:60]),
                "signals": [str(s) for s in signals][:6]}
    except (ValueError, KeyError, TypeError) as e:
        raise LLMAgentError(f"{side}: invalid output: {e}", spent(trace)) from e


def _brief(c: dict) -> str:
    return json.dumps({k: c[k] for k in ("confidence", "reasoning", "signals")}, separators=(",", ":"))


async def run_judge(chat: Chat, ticker: str, as_of: str, bull: dict, bear: dict, rebuttal: dict,
                    trace: list) -> dict:
    """{verdict, confidence, rationale}. The judge sees only the arguments, no features."""
    user = (f"{_case_msg(ticker, as_of)}\nBull: {_brief(bull)}\nBear: {_brief(bear)}"
            f"\nBull rebuttal: {_brief(rebuttal)}")
    text = await ask(chat, "judge", JUDGE_SYS, user, trace=trace)
    try:
        o = parse_json(text)
        verdict = str(o["verdict"]).strip().upper()
        if verdict not in VERDICTS:
            raise ValueError(f"bad verdict {o['verdict']!r}")
        return {"verdict": verdict, "confidence": _confidence(o["confidence"]),
                "rationale": str(o.get("rationale", ""))}
    except (ValueError, KeyError, TypeError) as e:
        raise LLMAgentError(f"judge: invalid output: {e}", spent(trace)) from e


async def run_debate(chat: Chat, ticker: str, as_of: str, features_fn: FeaturesFn | None = None,
                     evidence: str = "") -> dict:
    """Bull -> bear (attacks bull) -> bull rebuttal -> judge. Errors carry the tokens spent so far.

    features_fn: both sides look features up with the tool. evidence: text given to both sides instead.
    """
    trace: list[dict] = []
    case = _case_msg(ticker, as_of) + evidence

    async def facts(role: str, system: str) -> str:
        if not features_fn:
            return ""
        return await lookup(chat, role, system, case, ticker=ticker, features_fn=features_fn, trace=trace)

    bull_facts = await facts("bull", BULL_SYS)
    bull = _parse_side("bull", await ask(chat, "bull", BULL_SYS, case + bull_facts, trace=trace,
                                         max_tokens=SIDE_TOKENS), trace)
    bear_facts = await facts("bear", BEAR_SYS)
    bear = _parse_side("bear", await ask(
        chat, "bear", BEAR_SYS, f"{case}{bear_facts}\nBull case to attack: {_brief(bull)}", trace=trace,
        max_tokens=SIDE_TOKENS), trace)
    rebuttal = _parse_side("bull", await ask(
        chat, "bull_rebuttal", BULL_SYS,
        f"{case}{bull_facts}\nYour case: {_brief(bull)}\nBear attack: {_brief(bear)}\nRebut it or concede.",
        trace=trace, max_tokens=SIDE_TOKENS), trace)
    judge = await run_judge(chat, ticker, as_of, bull, bear, rebuttal, trace)
    return {**judge, "bull": bull, "bear": bear, "rebuttal": rebuttal, "tokens": spent(trace),
            "tool_calls": tool_calls(trace), "trace": trace}
