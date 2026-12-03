<div align="center">

# QuantVex

### AI-Powered Financial Intelligence Platform

**Market data · Supply chain graph · News ingestion · Multi-agent reasoning, with an honest benchmark**

[![Live Demo](https://img.shields.io/badge/demo-live-brightgreen?style=flat-square)](https://quantvex.vercel.app)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-4.9-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://typescriptlang.org)
[![Groq](https://img.shields.io/badge/Groq-gpt--oss--120b-F55036?style=flat-square&logo=groq&logoColor=white)](https://groq.com)
[![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

</div>

---

## Benchmark result: a null

> **Benchmark v2 (point-in-time, 240 outcome-labelled cases, 40 tickers, 6 dates in 2025):** the rule-based bull/bear/judge pipeline scored **27.1% accuracy (95% CI 21.7–32.9%)**. The majority-class baseline scores **40.4%** and always-bullish **40.0%**. Against a 20-day momentum rule (30.8%) the McNemar p-value is 0.25, and against gpt-oss-120b given the same features (27.1%) it is 1.00. **There is no demonstrated predictive skill.** Graph and news tools were off in this run, and the majority baseline is optimistic because it uses the label distribution.
>
> Source: `evals/results/pit_v2_summary.md`, built from the per-case files by `python -m evals.pit.run`. Setup and limits: [`evals/RESULTS_v2.md`](evals/RESULTS_v2.md). Method write-up, including the withdrawn v1 claim: [`docs/WRITEUP.md`](docs/WRITEUP.md).

Benchmark v3 (does LLM debate beat a single call, and at what token cost?) is still running. Its locked-test results are not in yet, so no v3 number is reported here.

## Overview

QuantVex is a full-stack prototype that combines market quotes, a supply chain graph, news ingestion and bull/bear/judge reasoning to produce structured market impact analysis. The v2 result above measures only the rule-based pipeline on price features, with graph and news tools off. The live app, with its graph, news and chat agent, has not been measured.

Answers use tool calls where they succeed: live quotes from market APIs, graph traversals over a supply chain knowledge graph, and freshly fetched news. If a tool is unavailable, the chat model may answer from its training knowledge.

```
User query → Groq gpt-oss-120b selects tool → tool executes against live data/graph/news
           → structured result → Groq formats response → frontend renders cards
```

---

## Key Features

**Real-Time Market Data**

- Live stock quotes from Finnhub with Alpha Vantage fallback, fronted by a Redis cache
- Crypto prices via Binance WebSocket and REST API
- Indian market indices (NIFTY 50, SENSEX) and live USD/INR FX rate
- Two-level cache in Redis: quote snapshot + exact-match (SHA-256 key) query cache

**Supply Chain Causality Graph**

- Memgraph knowledge graph seeded with 62 companies, 20 commodities, 69 DEPENDS_ON and 53 REQUIRES edges
- Multi-hop traversal to find all downstream companies exposed to a disruption
- Seed data is hand-curated in `scripts/seed_production_data.py`
- **Causal beta calibration** — OLS-fitted lag models on DEPENDS_ON edges (via yfinance)

**SEC EDGAR Integration**

- Fetches the most recent 10-K filing for any US-listed company
- Groq LLM extracts named supplier/customer relationships from Business and Risk Factors sections
- Writes relationships to the graph as DEPENDS_ON edges tagged `source='EDGAR'`

**Live News Ingestion & Impact Analysis**

- Fetches real-time articles via NewsData.io
- Parses disruption events and writes them into the supply chain graph
- Computes cascade impact: which companies are affected and how far the blast radius extends

**Multi-Agent Investment Reasoning**

- Bull agent, then Bear agent (attacking the bull's weakest claim), each gathering evidence from live tools
- Bull rebuttal round challenges the bear case before the judge evaluates
- Judge agent compares the two confidence scores and emits STRONG BUY / BUY / HOLD / SELL / STRONG SELL / INSUFFICIENT DATA (rule-based; see the benchmark above)
- Structured output renders as visual cards in the frontend
- SSE streaming exposes each reasoning step in real time as it happens
- **Verdict history** — verdicts are stored in SQLite. The 5- and 30-day accuracy check is a known bug (see Multi-Agent Reasoning) and is not working

**AI Chat Interface**

- Groq gpt-oss-120b with strict domain guardrails — finance only, no off-topic answers
- Full conversation history with 20-turn rolling context window
- Tool use is steered by the system prompt; if a tool fails the model may answer from training knowledge

## Live Demo

| Service | URL |
|---|---|
| Frontend | [quantvex.vercel.app](https://quantvex.vercel.app) |
| API (Swagger) | [quantvex-api-zpai.onrender.com/docs](https://quantvex-api-zpai.onrender.com/docs) |
| MCP Manifest | [quantvex-api-zpai.onrender.com/.well-known/mcp](https://quantvex-api-zpai.onrender.com/.well-known/mcp) |

The API is on a free tier and can take about 30 seconds to wake on the first request.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        React Frontend                        │
│   HomePage · ChatPage · DashboardPage · Analysis Cards       │
└────────────────────────┬────────────────────────────────────┘
                         │ HTTPS + X-API-Key
┌────────────────────────▼────────────────────────────────────┐
│                    FastAPI MCP Server (v2.0)                  │
│  /chat · /invoke · /stream/analysis · /health · /verdicts    │
│              Groq gpt-oss-120b Chat Agent                   │
│         Tool routing · Conversation history · Guardrails     │
└──┬──────────────┬───────────────┬──────────────┬────────────┘
   │              │               │              │
   ▼              ▼               ▼              ▼
Market         Supply          News           Multi-Agent
Connectors     Chain Graph     Pipeline       Reasoning
   │              │               │              │
Finnhub        Memgraph       NewsData.io    Bull Agent
Alpha Vantage  (62 companies  EventParser    Bear Agent
Binance WS     20 commodities EventIngestor  Judge Agent
               122 edges)     EDGAR 10-K     Verdict SQLite
   │              │               │              │
   └──────────────┴───────────────┴──────────────┘
                         │
              ┌──────────▼──────────┐
              │  Redis (snapshot +   │
              │   query cache)       │
              └─────────────────────┘
```

---

## Tech Stack

| Layer              | Technology                                                  |
| ------------------ | ----------------------------------------------------------- |
| AI Reasoning       | Groq openai/gpt-oss-120b (function calling)             |
| Backend            | FastAPI 0.104, Python 3.11, Uvicorn                         |
| Supply Chain Graph | Memgraph (Bolt/Cypher, neo4j Python driver)                 |
| Cache              | Redis 7 (quote snapshot, exact-match query cache)           |
| Market Data        | Finnhub REST, Alpha Vantage REST, Binance WebSocket         |
| News               | NewsData.io REST API                                        |
| SEC Filings        | SEC EDGAR REST API (10-K filing extraction)                 |
| Causal Analytics   | yfinance + OLS (scipy/numpy)                                |
| Verdict Tracking   | SQLite                                                      |
| Frontend           | React 19, TypeScript, Tailwind CSS, Framer Motion, Recharts |
| Containerisation   | Docker Compose                                              |

---

## Project Structure

```
quantvex/
├── mcp_server/                 # FastAPI server + Groq chat agent
│   ├── server.py               # All HTTP endpoints
│   ├── chat_agent.py           # Groq gpt-oss-120b agent with tool calling
│   ├── capabilities.json       # MCP tool catalog
│   ├── schemas.py              # Pydantic request/response models
│   ├── config.py               # Env-driven settings (pydantic-settings)
│   └── invoke_handlers/        # One handler per MCP tool
│       ├── quote_latest.py
│       ├── quote_stream.py
│       ├── trace_impact.py
│       ├── news_analysis.py
│       ├── multi_agent_analysis.py
│       ├── edgar_refresh.py    # SEC EDGAR 10-K → graph update
│       └── stream_analysis.py  # SSE streaming handler
│
├── src/finance_mcp/            # Core domain engine
│   ├── graph/
│   │   └── client.py           # GraphClient — Bolt/Cypher, injection-safe, connection-pooled
│   ├── news/                   # News ingestion pipeline
│   │   ├── news_client.py      # NewsData.io adapter
│   │   └── event_parser.py     # Rule-based disruption parser
│   ├── ingestion/              # Graph write layer
│   │   ├── event_ingestor.py   # Writes Event vertices + IMPACTS edges
│   │   └── pipeline.py         # End-to-end orchestration
│   ├── reasoning/              # Multi-agent reasoning
│   │   ├── bull_agent.py       # Upside thesis agent
│   │   ├── bear_agent.py       # Downside thesis agent
│   │   ├── judge_agent.py      # Verdict synthesis
│   │   ├── orchestrator.py     # Sequential bull → bear → rebuttal → judge; optional LLM overlay
│   │   ├── llm_agents.py       # LLM debate (QV_LLM_AGENTS) used by the eval ablation
│   │   └── schemas.py          # Agent I/O contracts
│   ├── edgar/                  # SEC EDGAR integration
│   │   ├── edgar_client.py     # EDGAR HTTP client (CIK lookup + 10-K fetch)
│   │   ├── supplier_extractor.py # Groq LLM relationship extraction
│   │   └── graph_updater.py    # Writes DEPENDS_ON edges to graph
│   ├── causal/                 # Causal beta calibration
│   │   ├── price_fetcher.py    # yfinance price history download
│   │   ├── beta_calculator.py  # OLS lag model
│   │   └── calibrator.py       # Full-graph calibration orchestrator
│   ├── verdict_history/        # Verdict accuracy tracking
│   │   ├── db.py               # SQLite schema + connection helpers
│   │   ├── tracker.py          # record_verdict + async 5d/30d price checks
│   │   └── accuracy.py         # Accuracy stats aggregation
│   └── services/               # Shared business logic
│       ├── quote_service.py
│       ├── graph_service.py
│       └── news_service.py
│
├── connectors/                 # Market data adapters
│   ├── finnhub.py              # REST quote + profile (60 req/min)
│   ├── alpha_vantage.py        # REST quote/intraday (5 req/min)
│   └── binance_ws.py           # Live WebSocket trade stream
│
├── cache/                      # Cache layer
│   ├── redis_client.py         # Snapshot + stream APIs
│   └── qdrant_client.py        # Exact-match Redis query cache (name is historical; Qdrant is no longer used)
│
├── frontend/                   # React application
│   └── src/
│       ├── pages/              # LandingPage · ChatPage · DashboardPage
│       ├── components/
│       │   ├── analysis/       # VerdictCard · BullCaseCard · BearCaseCard
│       │   └── ui/             # AnimatedHero · AnimatedAIChat · FocusRail
│       └── services/api.ts     # Typed Axios API client
│
├── tests/                      # Unit + integration tests
├── scripts/                    # Ops scripts
│   ├── seed_production_data.py # Seeds the company + commodity graph (Bolt)
│   ├── seed_via_http.py        # Seeds graph via HTTP REST (cloud/AuraDB)
│   ├── verify_system.py        # System health verification
│   └── e2e_pipeline.py         # End-to-end smoke test
│
├── infra/                      # Docker Compose (Redis, Qdrant container, MCP server)
└── docker/                     # Memgraph Docker Compose
```

---

## MCP Tools

QuantVex exposes six tools through its Model Context Protocol server:

| Tool                   | Description                                                                               |
| ---------------------- | ----------------------------------------------------------------------------------------- |
| `quote.latest`         | Live stock/crypto price with cache waterfall and provider fallback                        |
| `quote.stream`         | Subscribe to real-time Binance WebSocket price stream                                     |
| `trace_impact`         | Multi-hop supply chain traversal — finds all downstream companies exposed to a disruption |
| `analyze_news_impact`  | Fetch live news → parse events → write to graph → return cascade impact                   |
| `multi_agent_analysis` | Run bull/bear reasoning and return a judge verdict                                        |
| `edgar_refresh`        | Fetch SEC 10-K → extract suppliers via Groq LLM → update graph edges                     |

---

## API Reference

These need the `X-API-Key` header: `/invoke`, `/chat`, `/subscribe`, `/unsubscribe`, `/metrics`, `/calibrate/edges`, `/admin/seed`, `/verdicts/*`. `/stream/analysis` takes the key as an `api_key` query parameter because EventSource cannot send headers. These need no key: `/.well-known/mcp`, `/capabilities`, `/health`, `/subscriptions`, `/market/indices`, `/market/crypto/{symbol}`.

| Method | Endpoint                   | Description                                   |
| ------ | -------------------------- | --------------------------------------------- |
| `GET`  | `/.well-known/mcp`         | MCP discovery metadata                        |
| `GET`  | `/capabilities`            | Full tool catalog with schemas                |
| `POST` | `/invoke`                  | Execute any MCP tool by name                  |
| `POST` | `/chat`                    | Groq gpt-oss-120b conversational interface   |
| `GET`  | `/stream/analysis`         | SSE stream of multi-agent reasoning steps     |
| `POST` | `/subscribe`               | Subscribe to a live price stream              |
| `POST` | `/unsubscribe`             | Cancel a stream subscription                  |
| `GET`  | `/subscriptions`           | List active subscriptions                     |
| `POST` | `/calibrate/edges`         | Trigger background causal beta calibration    |
| `GET`  | `/verdicts/history`        | Verdict history (filterable by ticker)        |
| `GET`  | `/verdicts/accuracy`       | Per-verdict-type accuracy statistics          |
| `GET`  | `/market/indices`          | Live NIFTY 50, SENSEX, USD/INR                |
| `GET`  | `/market/crypto/{symbol}`  | Live crypto quote via Binance                 |
| `GET`  | `/health`                  | Deep health check across all services         |
| `GET`  | `/metrics`                 | Runtime metrics: requests, latency, cache, tokens |

### Example — Invoke a tool

The response below is an illustrative shape, not a recorded result.

```bash
curl -X POST http://localhost:8000/invoke \
  -H "X-API-Key: your-key" \
  -H "Content-Type: application/json" \
  -d '{
    "tool_name": "quote.latest",
    "arguments": { "symbol": "AAPL" }
  }'
```

```json
{
  "success": true,
  "data": {
    "symbol": "AAPL",
    "price": 213.17,
    "inr_price": 17891.45,
    "usd_inr_rate": 83.94,
    "data_source": "FINNHUB",
    "cache_hit": false,
    "latency_ms": 142.3
  }
}
```

### Example — Supply chain trace

```bash
curl -X POST http://localhost:8000/invoke \
  -H "X-API-Key: your-key" \
  -H "Content-Type: application/json" \
  -d '{
    "tool_name": "trace_impact",
    "arguments": { "ticker": "TSMC", "max_hops": 3 }
  }'
```

### Example — EDGAR refresh

```bash
curl -X POST http://localhost:8000/invoke \
  -H "X-API-Key: your-key" \
  -H "Content-Type: application/json" \
  -d '{
    "tool_name": "edgar_refresh",
    "arguments": { "ticker": "AAPL" }
  }'
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- Docker and Docker Compose
- API keys: Groq, Finnhub, Alpha Vantage, NewsData.io

### 1. Clone the repository

```bash
git clone https://github.com/Anurag7010/quantvex.git
cd quantvex
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and fill in all required values:

```env
# Required
GROQ_API_KEY=gsk_...
MCP_API_KEY=your-secret-key

# Market data
FINNHUB_API_KEY=your-finnhub-key
ALPHA_VANTAGE_API_KEY=your-av-key

# News
NEWSDATA_API_KEY=pub_...

# Infrastructure (defaults work with Docker Compose)
REDIS_HOST=localhost
REDIS_PORT=6379
MEMGRAPH_HOST=localhost
MEMGRAPH_PORT=7687

# CORS
ALLOWED_ORIGINS=http://localhost:3000,http://localhost:5173
```

### 3. Start infrastructure

```bash
# Redis only. Do not start the compose file's mcp-server service: it would take port 8000
# and its network cannot reach the separately started Memgraph. Qdrant is not used by the code.
(cd infra && docker-compose up -d redis)

# Memgraph (required for the supply chain graph), Bolt on localhost:7687
(cd docker && docker-compose -f memgraph-docker-compose.yml up -d)
```

Wait ~20 seconds for the services to initialise. The server runs locally in step 7.

### 4. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 5. Seed the supply chain graph

```bash
PYTHONPATH=src python scripts/seed_production_data.py
```

`--dry-run` prints the counts: 62 companies, 20 commodities, 69 DEPENDS_ON edges, 53 REQUIRES edges, 8 historical events and 39 IMPACTS edges.

### 6. Start the MCP server

```bash
PYTHONPATH=src uvicorn mcp_server.server:app --host 0.0.0.0 --port 8000 --reload
```

### 7. Verify system health (in a second terminal, with the server running)

```bash
PYTHONPATH=src python scripts/verify_system.py
```

This checks Memgraph, the seeded graph, `NEWSDATA_API_KEY`, `GROQ_API_KEY` and `GET /health` on port 8000.

### 8. Start the frontend

```bash
cd frontend
cp .env.example .env          # set REACT_APP_API_KEY and REACT_APP_API_URL
npm install
npm start
```

Open [http://localhost:3000](http://localhost:3000).

---

## Supply Chain Graph

The Memgraph knowledge graph holds hand-curated supply chain dependencies between large US-listed companies. Uses Bolt protocol with the standard neo4j Python driver — fully parameterised Cypher queries throughout.

**Graph Schema**

| Vertex Type | Properties                 |
| ----------- | -------------------------- |
| `Company`   | `ticker`, `name`, `sector` |
| `Commodity` | `name`, `category`         |
| `Event`     | `description`, `severity`  |

| Edge Type    | Properties                         | Meaning                                         |
| ------------ | ---------------------------------- | ----------------------------------------------- |
| `DEPENDS_ON` | `weight`, `beta`, `lag_days`, `r_squared` | Company relies on another company as a supplier |
| `REQUIRES`   | `volume`                           | Company consumes a commodity                    |
| `IMPACTS`    | `impact_time`                      | An event affects a company or commodity         |

**Example trace**

A TSMC factory disruption propagates to:

```
TSMC → AAPL (weight: 0.95)
TSMC → NVDA (weight: 0.98)
TSMC → AMD  (weight: 0.95)
TSMC → QCOM (weight: 0.90)
NVDA → MSFT (weight: 0.70) [hop 2]
NVDA → META (weight: 0.80) [hop 2]
NVDA → AMZN (weight: 0.65) [hop 2]
```

---

## Multi-Agent Reasoning

The bull-bear-judge pipeline runs sequentially when a user requests an investment thesis. Its accuracy on point-in-time cases is the v2 result at the top of this file: no demonstrated skill.

```
User: "Give me a full analysis of NVDA"
         │
         ├── Bull Agent
         │   Gathers: live quote, trace_impact evidence
         │   Builds: upside thesis + confidence score
         │
         ├── Bear Agent (attacks the bull's weakest claim)
         │   Gathers: news impact, blast radius
         │   Builds: downside thesis + confidence score
         │
         ├── Bull Rebuttal
         │
         └── Judge Agent
                    Compares confidence gap
                    Produces: verdict + conviction
                    Returns: structured JSON
```

**Verdict scale**

| Verdict             | Condition                                         |
| ------------------- | ------------------------------------------------- |
| `STRONG BUY`        | Bull confidence gap ≥ 15 points, confidence ≥ 45% |
| `BUY`               | Bull confidence gap ≥ 8 points, confidence ≥ 45%  |
| `HOLD`              | Gap < 8 points — genuinely contested              |
| `SELL`              | Bear confidence gap ≥ 8 points                    |
| `STRONG SELL`       | Bear confidence gap ≥ 15 points                   |
| `INSUFFICIENT DATA` | Max confidence < 45%                              |

Verdicts are stored in SQLite (`/verdicts/history`). **Known bug:** the 5- and 30-day accuracy check does not run. `tracker.py` calls the standard-library `logger.info("verdict_recorded", verdict_id=...)`, which raises `TypeError` once INFO logging is enabled (the server's default setup), before the background check is scheduled. The checks are also in-process sleeps that would not survive a restart. `/verdicts/accuracy` therefore has no data to report. The fix is in `src/finance_mcp/`, which is frozen for the current benchmark run.

---

## Causal Beta Calibration

The `/calibrate/edges` endpoint triggers a background job that:

1. Fetches all DEPENDS_ON edges from Memgraph
2. Downloads 2 years of daily close prices via yfinance for each unique ticker
3. Fits OLS regression at lags 1–30 trading days for each supplier–dependent pair
4. Writes `beta`, `lag_days`, and `r_squared` onto each edge

This quantifies _how much_ and _how quickly_ a supplier shock transmits to a downstream company.

---

## Testing

```bash
# Run all tests
pytest tests/ -v

# Unit tests only (no graph/DB required)
pytest tests/ -v -m "not integration"

# With coverage
pytest tests/ --cov=mcp_server --cov=src/finance_mcp --cov-report=term-missing
```

---

## Security

- The tool, chat, metrics, calibration and verdict endpoints require the `X-API-Key` header (401 on a missing or invalid key); see the API Reference for the endpoints that do not
- Rate limiting: 60 requests per 60-second window per API key — returns 429 on breach
- CORS restricted to configured `ALLOWED_ORIGINS` — no wildcard in production
- All graph queries use parameterised Cypher — no string interpolation of user input
- EDGAR URLs are constructed from structured fields (CIK, accession number) — no SSRF surface
- LLM output from EDGAR extraction is JSON-parsed and field-validated before graph write
- Frontend API key loaded from environment variable, never hardcoded

---

## Environment Variables

| Variable                | Required | Description                       |
| ----------------------- | -------- | --------------------------------- |
| `GROQ_API_KEY`          | ✅       | Groq API key (gpt-oss-120b)      |
| `MCP_API_KEY`           | ✅       | Server authentication key         |
| `FINNHUB_API_KEY`       | ✅       | Finnhub market data               |
| `ALPHA_VANTAGE_API_KEY` | ✅       | Alpha Vantage market data         |
| `NEWSDATA_API_KEY`      | ✅       | NewsData.io real-time news        |
| `REDIS_HOST`            | ✅       | Redis hostname                    |
| `REDIS_PORT`            | ✅       | Redis port (default: 6379)        |
| `MEMGRAPH_HOST`         | ✅       | Memgraph hostname                 |
| `MEMGRAPH_PORT`         | ✅       | Memgraph Bolt port (default: 7687)|
| `ALLOWED_ORIGINS`       | ✅       | Comma-separated CORS origins      |
| `VERDICT_DB_PATH`       | ✗        | SQLite path (default: verdicts.db)|

---

## Operational Scripts

| Script                            | Purpose                                                                                          |
| --------------------------------- | ------------------------------------------------------------------------------------------------ |
| `scripts/seed_production_data.py` | Seeds the company/commodity graph. Safe to re-run (idempotent). Supports `--dry-run`.    |
| `scripts/verify_system.py`        | Checks all service connections, graph health, and handler registration.                           |
| `scripts/e2e_pipeline.py`         | Full end-to-end smoke test: news fetch → graph ingest → trace → multi-agent.                     |

---

## Development

### Adding a new MCP tool

1. Add schema entry to `mcp_server/capabilities.json`
2. Implement handler in `mcp_server/invoke_handlers/`
3. Export from `mcp_server/invoke_handlers/__init__.py`
4. Add dispatch branch in `mcp_server/server.py` `/invoke` handler
5. Add function declaration and `_execute_tool` mapping in `mcp_server/chat_agent.py`
6. Add tests in `tests/`

### Adding a new data source

1. Add connector module under `connectors/`
2. Add settings fields in `mcp_server/config.py` and `.env.example`
3. Integrate fallback logic in `mcp_server/invoke_handlers/quote_latest.py`
4. Add normalisation tests in `tests/test_connectors.py`

---

## Performance

No latency or cache-hit figures are published: none are backed by a committed results file. `scripts/benchmark.py` measures quote and trace latency against a running server and writes `scripts/benchmark_results.json` (git-ignored).

---

## Evaluation

The question under test is whether multi-agent debate beats a single LLM call on point-in-time stock calls, and at what token cost.

- **Benchmark v3 (in progress):** pre-registered, with a locked 200-case test that has not been run. [`docs/index.html`](docs/index.html) is generated from the raw result files after each run and currently holds partial development runs only; those are not findings. Method: [`docs/WRITEUP.md`](docs/WRITEUP.md).
- **Benchmark v2:** null result (top of this file), [`evals/RESULTS_v2.md`](evals/RESULTS_v2.md).
- **v1:** withdrawn; the reasons are in [`evals/README.md`](evals/README.md).

`QV_LLM_AGENTS=true` turns on an experimental LLM debate in `multi_agent_analysis`. It is off by default, falls back to the rule-based verdict on any failure, and is not what the benchmark measures.

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

<div align="center">

A prototype, with a published null result on its own verdicts.

</div>
