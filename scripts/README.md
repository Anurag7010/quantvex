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

`seed_via_http.py` needs the target instance and its password (`--user` defaults to `neo4j`):

```bash
PYTHONPATH=src:. python scripts/seed_via_http.py \
    --uri neo4j+s://<instance-id>.databases.neo4j.io --password "$NEO4J_PASSWORD"
```
