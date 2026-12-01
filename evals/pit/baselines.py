"""Baselines. Classes are BULLISH/BEARISH/HOLD."""
import importlib
import json
import re
import time
from collections import Counter

LABELS = ["BULLISH", "BEARISH", "HOLD"]
VERDICT_MAP = {"STRONG BUY": "BULLISH", "BUY": "BULLISH", "SELL": "BEARISH", "STRONG SELL": "BEARISH",
               "HOLD": "HOLD", "INSUFFICIENT DATA": "HOLD"}
_TOKEN_MAP = {"BUY": "BULLISH", "SELL": "BEARISH"}

SYSTEM_MSG = (
    "You are a quantitative equity analyst. Task: predict whether the given US stock will beat SPY "
    "by more than 2% (BULLISH), trail SPY by more than 2% (BEARISH), or neither (HOLD) over the "
    "next 30 trading days, using only information available as of the given date. "
    "Answer with exactly one word: BULLISH, BEARISH or HOLD."
)


def majority(labels):
    """Most common label. Uses the full label distribution: an optimistic in-sample baseline."""
    return Counter(labels).most_common(1)[0][0]


def always_bullish(case=None):
    return "BULLISH"


def momentum20(case):
    d = importlib.import_module("evals.pit.data")
    ex = d.features(case["ticker"], case["as_of"])["ret_20d"] - d.features("SPY", case["as_of"])["ret_20d"]
    return "BULLISH" if ex > 0.02 else "BEARISH" if ex < -0.02 else "HOLD"


_client = None


def parse_label(text):
    m = re.search(r"\b(BULLISH|BEARISH|HOLD|BUY|SELL)\b", (text or "").upper())
    if not m:
        raise ValueError(f"unparseable LLM output: {text!r}")
    return _TOKEN_MAP.get(m.group(1), m.group(1))


def _groq():
    global _client
    from openai import AsyncOpenAI

    from mcp_server.config import get_settings

    s = get_settings()
    if _client is None:  # max_retries=0: run.py owns 429 handling
        _client = AsyncOpenAI(api_key=s.groq_api_key, base_url=s.groq_base_url, max_retries=0)
    return _client, s


async def chat(messages, tools=None, max_tokens=300):
    """Raw chat call with the same settings as _ask; used by the LLM agent systems."""
    client, s = _groq()
    kw = {"tools": tools} if tools else {}
    return await client.chat.completions.create(
        model=s.groq_model, messages=messages, temperature=0,
        extra_body={"reasoning_effort": "low", "max_completion_tokens": max_tokens}, **kw)


async def _ask(user_msg):
    _, s = _groq()
    t0 = time.perf_counter()
    resp = await _client.chat.completions.create(
        model=s.groq_model,
        messages=[{"role": "system", "content": SYSTEM_MSG}, {"role": "user", "content": user_msg}],
        temperature=0,
        extra_body={"reasoning_effort": "low", "max_completion_tokens": 300},
    )
    ms = (time.perf_counter() - t0) * 1000
    return parse_label(resp.choices[0].message.content), resp.usage.total_tokens, ms


async def llm_notools(case):
    return await _ask(f"Ticker: {case['ticker']}\nDate: {case['as_of']}")


async def llm_features(case):
    d = importlib.import_module("evals.pit.data")
    f = json.dumps(d.features(case["ticker"], case["as_of"]), separators=(",", ":"), default=str)
    return await _ask(f"Ticker: {case['ticker']}\nDate: {case['as_of']}\nFeatures: {f}")
