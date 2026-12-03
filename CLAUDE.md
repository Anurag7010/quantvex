# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

**Commits:** never add a `Co-Authored-By: Claude` trailer or any other Claude / Claude Code attribution to commit messages or PR descriptions.

## Project

**QuantVex** — an AI-powered financial intelligence platform. A FastAPI backend exposes an MCP (Model Context Protocol) server backed by a Groq-hosted LLM (default openai/gpt-oss-120b, set via GROQ_MODEL) with tool-calling. The frontend is a React 19/TypeScript app. Infrastructure is Docker Compose.

## Commands

### Backend

```bash
# Activate virtualenv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start the MCP server (dev, with reload)
uvicorn mcp_server.server:app --host 0.0.0.0 --port 8000 --reload

# Run all tests
pytest tests/ -v

# Unit tests only (no live graph/DB required)
pytest tests/ -v -m "not integration"

# Run a single test file
pytest tests/test_mcp_invoke.py -v

# Run with coverage
pytest tests/ --cov=mcp_server --cov=src/finance_mcp --cov-report=term-missing
```

### Frontend

```bash
cd frontend
npm install
npm start        # dev server at http://localhost:3000
npm run build    # production build
```

### Infrastructure

```bash
# Start Redis only; the compose mcp-server service clashes with a local uvicorn on :8000 and cannot reach Memgraph
(cd infra && docker-compose up -d redis)

# Start Memgraph (required for supply chain graph)
cd docker && docker-compose -f memgraph-docker-compose.yml up -d

# Seed the supply chain graph (62 companies, 20 commodities, 69 DEPENDS_ON + 53 REQUIRES edges)
python scripts/seed_production_data.py

# Verify all services are healthy
python scripts/verify_system.py

# Full end-to-end smoke test
python scripts/e2e_pipeline.py
```

## Architecture

### Request Flow

```
React frontend  →  POST /chat or /invoke  →  FastAPI (mcp_server/server.py)
                        ↓                          ↓
                  chat_agent.py             invoke_handlers/
                  (LLM function              one file per tool
                   calling loop)                   ↓
                        └──────────────────→ services + connectors
                                                   ↓
                                     Memgraph / Redis
```

### Key Modules

| Path                               | Role                                                                                                            |
| ---------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| `mcp_server/server.py`             | All HTTP endpoints; auth (`X-API-Key`), rate limiting, CORS                                                     |
| `mcp_server/chat_agent.py`         | Groq-hosted LLM (default openai/gpt-oss-120b, set via GROQ_MODEL) agent with finance domain guardrails and 20-turn history                                                 |
| `mcp_server/capabilities.json`     | MCP tool catalog (schema definitions for all six tools)                                                          |
| `mcp_server/config.py`             | All settings via `pydantic_settings`; loaded from `.env`                                                         |
| `mcp_server/invoke_handlers/`      | One file per MCP tool (`quote_latest`, `quote_stream`, `trace_impact`, `news_analysis`, `multi_agent_analysis`, `edgar_refresh`, `stream_analysis`) |
| `src/finance_mcp/graph/client.py`  | `GraphClient` — parameterised Cypher over Bolt (Memgraph), injection-safe, connection-pooled                     |
| `src/finance_mcp/edgar/`           | EDGAR HTTP client, Groq-hosted LLM supplier extractor, graph updater                                                      |
| `src/finance_mcp/causal/`          | OLS causal beta calibration on DEPENDS_ON edges (yfinance + scipy)                                               |
| `src/finance_mcp/verdict_history/` | SQLite verdict store; the 5d/30d accuracy task is broken (stdlib logger called with kwargs in tracker.py raises TypeError at INFO)                                                            |
| `src/finance_mcp/reasoning/`       | `bull_agent.py`, `bear_agent.py`, `judge_agent.py`, `orchestrator.py` — sequential debate, rule-based verdict; `llm_agents.py` — LLM debate (`QV_LLM_AGENTS`) |
| `src/finance_mcp/news/`            | NewsData.io adapter + rule-based disruption event parser                                                         |
| `src/finance_mcp/ingestion/`       | Writes Event vertices + `IMPACTS` edges into Memgraph                                                            |
| `connectors/`                      | Market data adapters: Finnhub (primary), Alpha Vantage (fallback), Binance WebSocket                            |
| `cache/redis_client.py`            | Hot quote snapshot cache                                                                                        |
| `cache/qdrant_client.py`           | Exact-match Redis query cache (SHA-256 key; the name is historical, Qdrant is unused)                              |
| `frontend/src/services/api.ts`     | Typed Axios API client                                                                                          |

### Data / Cache Waterfall

Quote requests follow: **Redis query cache (exact match) → Redis snapshot → Finnhub REST → Alpha Vantage REST**.

### Multi-Agent Pipeline

`orchestrator.py` runs a sequential debate: bull agent → bear agent (attacking the bull's weakest claim) → bull rebuttal → judge. Each agent calls the same live tools (quote, trace_impact, news). `judge_agent.py` compares confidence scores to emit one of: `STRONG BUY / BUY / HOLD / SELL / STRONG SELL / INSUFFICIENT DATA`. Note: the product verdict is still rule-based (additive confidence scores plus thresholds in `_compute_verdict`). `llm_agents.py` holds the LLM bull → bear → rebuttal → judge debate (JSON output, injected chat client). The eval ablation uses it with a point-in-time `get_features` tool; the app uses it with live evidence when `QV_LLM_AGENTS=true` (default off), falling back to the rule verdict on failure and never overriding `INSUFFICIENT DATA`. The streaming path stays rule-based.

### Graph Schema (Memgraph)

Three vertex types (`Company`, `Commodity`, `Event`) and three edge types (`DEPENDS_ON`, `REQUIRES`, `IMPACTS`). All queries use parameterised Cypher via the neo4j Bolt driver.

## Adding a New MCP Tool

1. Add schema to `mcp_server/capabilities.json`
2. Implement handler in `mcp_server/invoke_handlers/<tool_name>.py`
3. Export from `mcp_server/invoke_handlers/__init__.py`
4. Add dispatch branch in `server.py` `/invoke` handler
5. Add LLM function declaration + `_execute_tool` mapping in `chat_agent.py`
6. Add tests mirroring `tests/test_mcp_invoke.py`

## Key Invariants

- All Memgraph queries must go through `GraphClient._run()` with parameter binding — never string-interpolate Cypher.
- `X-API-Key` is required on `/invoke`, `/chat`, `/subscribe`, `/unsubscribe`, `/metrics`, `/calibrate/edges`, `/admin/seed` and `/verdicts/*`; `/stream/analysis` takes it as an `api_key` query parameter. `/.well-known/mcp`, `/capabilities`, `/health`, `/subscriptions` and `/market/*` need no key.
- Rate limit is 60 requests / 60-second window per API key (enforced in-memory in `server.py`).
- `ALLOWED_ORIGINS` must be set explicitly in production — the server does not allow wildcards.
- The `NEWSDATA_API_KEY` env var is the active news key; `NEWS_API_KEY` is a legacy alias also accepted.
- `src/finance_mcp/graph/queries.py` and `schema.py` have been removed — all Cypher is inline in `client.py` methods.
