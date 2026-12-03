import os

import pytest

from evals.pit import system
from finance_mcp.reasoning import bull_agent
from finance_mcp.reasoning.bull_agent import run_bull_agent
from finance_mcp.reasoning.schemas import AgentInput

BASE = {"as_of": "2025-01-02", "last_date": "2024-12-31", "last_close": 100.0, "vol_20d": 0.2}
UP = {**BASE, "ret_20d": 0.05, "ret_60d": 0.10, "dist_52w_high": -0.01}
DOWN = {**BASE, "ret_20d": -0.05, "ret_60d": -0.10, "dist_52w_high": -0.30}
MIXED = {**BASE, "ret_20d": 0.03, "ret_60d": -0.04, "dist_52w_high": -0.10}


@pytest.mark.parametrize("feats,expected", [
    (UP, {"STRONG BUY", "BUY"}),
    (DOWN, {"STRONG SELL", "SELL"}),
    (MIXED, {"HOLD"}),
])
async def test_verdict_follows_features(monkeypatch, feats, expected):
    monkeypatch.setattr(system, "features", lambda t, a: feats)
    out = await system.run_system("AAPL", "2025-01-02")
    assert out["verdict"] in expected, out
    assert "QV_DISABLE_QUERY_PRIOR" not in os.environ  # patch did not leak


async def test_product_path_unchanged(monkeypatch):
    """No env flag, no features: bull confidence equals the value measured on the pre-change code (0.63)."""
    monkeypatch.delenv("QV_DISABLE_QUERY_PRIOR", raising=False)

    async def quote(*a, **k):
        return {"success": True, "data": {"price": 100.0, "data_source": "x", "cache_hit": False}}

    async def off(*a, **k):
        return {"success": False, "data": None}

    monkeypatch.setattr(bull_agent, "get_quote", quote)
    monkeypatch.setattr(bull_agent, "trace_impact", off)
    monkeypatch.setattr(bull_agent, "run_news_pipeline", off)
    out = await run_bull_agent(AgentInput(query="Should I buy AAPL? Strong growth upside.", ticker="AAPL"))
    assert out.confidence == pytest.approx(0.63)
