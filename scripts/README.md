# Scripts

Manual operational scripts. They are not tests and need running services or API keys.

| Script | Purpose |
|--------|---------|
| `seed_production_data.py` | Seeds the company and commodity graph into Memgraph over Bolt. `--dry-run` prints the counts |
| `seed_via_http.py` | Seeds the same data over the HTTP API, for deployments without direct Bolt access |
| `verify_system.py` | Checks Memgraph, the seeded graph, the news setup, tool handler and chat tool registration, and `GET /health` |
| `e2e_pipeline.py` | Smoke test: news fetch, parse, graph ingest, trace |
| `benchmark.py` | Measures quote and trace latency against a running server |

Run from the repository root:

```bash
PYTHONPATH=src:. python scripts/<name>.py
```
