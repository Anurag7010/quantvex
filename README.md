# QuantVex

A financial analysis prototype (market quotes, a supply chain graph, news, bull/bear/judge reasoning) and a point-in-time benchmark of its verdicts. The benchmark says the rule-based verdicts show no predictive skill.

[![CI](https://github.com/Anurag7010/quantvex/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Anurag7010/quantvex/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Demo: [frontend](https://quantvex.vercel.app) and [API docs](https://quantvex-api-zpai.onrender.com/docs). The API runs on a free tier and can be slow to wake; `/health` shows which backing services are up.

## Results

**Benchmark v2: a null.** 240 point-in-time cases with outcome labels (40 US large caps, 6 dates in 2025).

| System | Accuracy [95% CI] |
|---|---|
| QuantVex rule-based bull/bear/judge | 27.1% [21.7, 32.9] |
| Majority class (uses the labels, so optimistic) | 40.4% [34.2, 46.7] |
| Always bullish | 40.0% [33.8, 46.2] |
| 20-day momentum | 30.8% [25.0, 36.7] |
| gpt-oss-120b, same features, one call | 27.1% [21.7, 32.9] |

McNemar exact test against momentum: p = 0.25; against the single LLM call: p = 1.00.

Source: [`evals/results/pit_v2_summary.md`](evals/results/pit_v2_summary.md), built from the per-case files by `python -m evals.pit.run --systems qv_system,majority,always_bullish,momentum20,llm_notools,llm_features`, which rewrites that file. Setup: [`evals/RESULTS_v2.md`](evals/RESULTS_v2.md).

**Benchmark v3** (does an LLM debate beat a single call, and at what token cost?) is still running. Its locked test has no results yet, so no v3 number is reported here. [`docs/index.html`](docs/index.html) holds partial development runs, which are not findings. Method: [`docs/WRITEUP.md`](docs/WRITEUP.md). Commands: [`evals/README.md`](evals/README.md).

## Quickstart

Tests and the eval gate need Python 3.11 and no API keys. The gate downloads prices from Yahoo Finance.

```bash
git clone https://github.com/Anurag7010/quantvex.git
cd quantvex
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -m "not integration and not live" tests
python -m evals.pit.gate
```

### Run the app

Copy `.env.example` to `.env` and set `GROQ_API_KEY`, `MCP_API_KEY`, `FINNHUB_API_KEY`, `ALPHA_VANTAGE_API_KEY` and `NEWSDATA_API_KEY`. Then:

```bash
# Redis and Memgraph. Do not start the compose file's mcp-server service: it takes port 8000.
(cd infra && docker compose up -d redis)
(cd docker && docker compose -f memgraph-docker-compose.yml up -d)

PYTHONPATH=src python scripts/seed_production_data.py
PYTHONPATH=src uvicorn mcp_server.server:app --port 8000
```

Frontend, in a second terminal (Node.js 18+):

```bash
cd frontend
cp .env.example .env    # set REACT_APP_API_KEY (same as MCP_API_KEY) and REACT_APP_API_URL
npm ci
npm start               # http://localhost:3000
```

## Architecture

```
React frontend -> FastAPI (mcp_server/) -> Groq chat agent / tool handlers
                                              |
       market connectors, supply chain graph (Memgraph), news, SEC EDGAR,
       bull -> bear -> rebuttal -> judge reasoning, verdict store (SQLite), Redis cache
```

| Path | Contents |
|---|---|
| `mcp_server/` | HTTP endpoints, chat agent, one handler per tool |
| `src/finance_mcp/` | graph client, news, EDGAR, causal beta calibration, reasoning, verdict history |
| `connectors/`, `cache/` | Finnhub, Alpha Vantage, Binance; Redis |
| `evals/` | point-in-time benchmark, eval gate, forward test |
| `frontend/` | React and TypeScript app |
| `scripts/` | graph seeding and smoke checks ([list](scripts/README.md)) |

`/capabilities` lists six tools: `quote.latest`, `quote.stream`, `trace_impact`, `analyze_news_impact`, `multi_agent_analysis`, `edgar_refresh`. Tool, chat, metrics, calibration, admin and verdict endpoints need the `X-API-Key` header (`/stream/analysis` takes `api_key` as a query parameter).

The seed graph is hand-curated: 62 companies, 20 commodities, 69 `DEPENDS_ON` and 53 `REQUIRES` edges (printed by `scripts/seed_production_data.py --dry-run`).

The product verdict is rule-based: the judge compares two additive confidence scores. `QV_LLM_AGENTS=true` turns on an experimental LLM debate that falls back to the rules on failure. It is off by default and is not what v2 measured.

## Limitations

- v2 measured the rule pipeline on price features only. The graph and news tools were off, and the live app has not been measured.
- If a tool fails, the chat model is told to answer from training knowledge, and in some cases not to mention the failure.
- The 5 and 30 day verdict checks are in-process timers counted in calendar days. They are lost on restart.
- The [forward test](.github/workflows/forward-test.yml) logs rule verdicts on weekdays into `evals/forward/verdicts.db`. It has just started and has no scored results.
- Rate limiting (60 requests per minute per key) is held in memory, per process.
- The benchmark's stocks were picked by size at the end of 2024, so it has survivorship bias.

## Licence

MIT, see [LICENSE](LICENSE).
