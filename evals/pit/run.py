"""Run PIT eval: python -m evals.pit.run [--bench v2|v3-dev|v3-test] [--systems a,b] [--limit N]"""
import argparse
import asyncio
import importlib
import json
import subprocess
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import openai

from evals.pit import baselines, stats
from evals.pit.cases import BENCHES, CASES, bench_cases
from evals.pit.labels import label_case
from finance_mcp.reasoning import llm_agents

RESULTS = Path(__file__).resolve().parents[1] / "results"
LLM = ["llm_notools", "llm_features", "llm_tools", "debate_notools", "debate_tools"]
RPM, TPM, DAILY_BUDGET = 25, 7000, 200_000
TAG, ACTIVE = "v2", CASES  # set by main() from --bench


class DailyLimit(Exception):
    pass


async def _qv(case, labels):
    r = await importlib.import_module("evals.pit.system").run_system(case["ticker"], case["as_of"])
    return {"pred": baselines.VERDICT_MAP[r["verdict"]], "raw_verdict": r["verdict"], "latency_ms": r["latency_ms"]}


async def _maj(case, labels):
    return {"pred": baselines.majority(list(labels.values())), "latency_ms": 0.0}


async def _bull(case, labels):
    return {"pred": baselines.always_bullish(case), "latency_ms": 0.0}


async def _mom(case, labels):
    t0 = time.perf_counter()
    return {"pred": baselines.momentum20(case), "latency_ms": (time.perf_counter() - t0) * 1000}


def _llm(fn):
    async def run(case, labels):
        pred, tokens, ms = await fn(case)
        return {"pred": pred, "tokens": tokens, "latency_ms": ms}
    return run


def _rchat(*a, **k):
    """Groq chat with per-call 429 handling, so a multi-call system does not redo finished calls."""
    return with_retry(lambda: baselines.chat(*a, **k))


def _feats(case):
    d = importlib.import_module("evals.pit.data")
    return lambda t: d.features(t, case["as_of"])  # as-of bound here: the tool is point-in-time


async def _llm_tools(case, labels):
    t0 = time.perf_counter()
    text, tokens, n = await llm_agents.chat_with_tools(
        _rchat, baselines.SYSTEM_MSG, f"Ticker: {case['ticker']}\nDate: {case['as_of']}" + llm_agents.TOOL_HINT,
        ticker=case["ticker"], features_fn=_feats(case))
    try:
        pred = baselines.parse_label(text)
    except ValueError as e:
        raise llm_agents.LLMAgentError(str(e), tokens) from e
    return {"pred": pred, "tokens": tokens, "tool_calls": n, "latency_ms": (time.perf_counter() - t0) * 1000}


def _debate(tools):
    async def run(case, labels):
        t0 = time.perf_counter()
        r = await llm_agents.run_debate(_rchat, case["ticker"], case["as_of"], _feats(case) if tools else None)
        return {"pred": {"NEUTRAL": "HOLD"}.get(r["verdict"], r["verdict"]), "tokens": r["tokens"],
                "tool_calls": r["tool_calls"], "confidence": r["confidence"],
                "bull_conf": r["bull"]["confidence"], "bear_conf": r["bear"]["confidence"],
                "latency_ms": (time.perf_counter() - t0) * 1000}
    return run


SYSTEMS = {"qv_system": _qv, "majority": _maj, "always_bullish": _bull, "momentum20": _mom,
           "llm_notools": _llm(baselines.llm_notools), "llm_features": _llm(baselines.llm_features),
           "llm_tools": _llm_tools, "debate_notools": _debate(False), "debate_tools": _debate(True)}


def read_rows(path):
    """id -> last row for that id."""
    path = Path(path)
    if not path.exists():
        return {}
    return {r["id"]: r for r in map(json.loads, path.read_text().splitlines()) if r}


def ensure_labels():
    path = RESULTS / f"pit_{TAG}_labels.jsonl"
    have = read_rows(path)
    if all(c["id"] in have for c in ACTIVE):
        return {i: r["label"] for i, r in have.items()}
    frames, rows = {}, []
    for c in ACTIVE:
        rows.append({"id": c["id"], "ticker": c["ticker"], "as_of": c["as_of"], **label_case(c, frames)})
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return {r["id"]: r["label"] for r in rows}


class Pacer:
    """Rolling 60s window: at most RPM requests and TPM tokens (estimated, then actual)."""

    def __init__(self):
        self.w = []

    async def acquire(self, est):
        while True:
            now = time.monotonic()
            self.w = [e for e in self.w if now - e[0] < 60]
            if len(self.w) < RPM and sum(e[1] for e in self.w) + est <= TPM:
                e = [now, est]
                self.w.append(e)
                return e
            await asyncio.sleep(1)


def _is_daily(exc):
    m = str(exc)
    return "per day" in m.lower() or "(TPD)" in m or "(RPD)" in m


async def with_retry(call):
    for attempt in range(6):
        try:
            return await call()
        except openai.RateLimitError as e:
            if _is_daily(e):
                raise DailyLimit(str(e))
            if attempt == 5:
                raise
            try:
                wait = float(e.response.headers.get("retry-after"))
            except (TypeError, ValueError):
                wait = 30.0
            await asyncio.sleep(wait)


async def run_system(name, cases, labels, state):
    path = RESULTS / f"pit_{TAG}_{name}.jsonl"
    done = {i for i, r in read_rows(path).items() if r["status"] == "ok"}
    toks = [r["tokens"] for r in read_rows(path).values() if r["status"] == "ok" and r.get("tokens")]
    pacer = Pacer() if name in LLM else None
    with path.open("a") as f:
        for c in cases:
            if c["id"] in done:
                continue
            row = {"id": c["id"], "ticker": c["ticker"], "as_of": c["as_of"], "label": labels[c["id"]]}
            slot = await pacer.acquire(sum(toks) / len(toks) if toks else 500) if pacer else None
            try:
                row.update(status="ok", **await with_retry(lambda: SYSTEMS[name](c, labels)))
                if slot:
                    slot[1] = row.get("tokens", slot[1])
            except DailyLimit:
                print(f"{name}: daily token limit reached; resume tomorrow.")
                raise
            except Exception as e:
                row.update(status="error", pred=None, error=repr(e), tokens=getattr(e, "tokens", None))
            f.write(json.dumps(row) + "\n")
            f.flush()
            if name in LLM and row["status"] == "ok":
                toks.append(row["tokens"])
                if len(toks) == 10:
                    _project(name, toks, state)


def _project(name, toks, state):
    m = sum(toks) / len(toks)
    state[name] = m
    print(f"{name}: mean {m:.0f} tokens/case, projected {m * len(ACTIVE):.0f} total "
          f"({100 * m * len(ACTIVE) / DAILY_BUDGET:.0f}% of {DAILY_BUDGET // 1000}K/day budget)")
    if all(n in state for n in state["_llm"]) and len(state["_llm"]) > 1:
        tot = sum(state[n] for n in state["_llm"]) * len(ACTIVE)
        print(f"combined: projected {tot:.0f} total ({100 * tot / DAILY_BUDGET:.0f}% of {DAILY_BUDGET // 1000}K/day budget)")


def git_sha():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _freeze_check():
    """v3-test may only run on a committed system; every run is logged in the ledger."""
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "evals/pit"],
                           capture_output=True, text=True, check=True).stdout.strip()
    if dirty:
        raise SystemExit(f"v3-test needs a clean, committed system; uncommitted changes:\n{dirty}")


def log_test_run(names):
    with (RESULTS / "v3_test_ledger.jsonl").open("a") as f:
        f.write(json.dumps({"sha": git_sha(), "systems": names,
                            "utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}) + "\n")


def _pct(x):
    return f"{100 * x:.1f}%"


def build_summary():
    lab = read_rows(RESULTS / f"pit_{TAG}_labels.jsonl")
    dist = Counter(r["label"] for r in lab.values())
    out = [f"# PIT {TAG} results", "", f"git SHA: {git_sha()}", "", "## Label distribution", "",
           "| " + " | ".join(stats.LABELS) + " |", "|---|---|---|",
           "| " + " | ".join(str(dist[lab]) for lab in stats.LABELS) + " |", ""]
    ok, table = {}, []
    for name in SYSTEMS:
        rows = read_rows(RESULTS / f"pit_{TAG}_{name}.jsonl")
        if not rows:
            continue
        good = {i: r for i, r in rows.items() if r["status"] == "ok"}
        ok[name] = good
        t, p = [r["label"] for r in good.values()], [r["pred"] for r in good.values()]
        if not good:
            table.append(f"| {name} | 0 | {len(rows)} | - | - | - | - |")
            continue
        a_lo, a_hi = stats.bootstrap_ci(t, p, "accuracy")
        f_lo, f_hi = stats.bootstrap_ci(t, p, "macro_f1")
        l50, l95 = stats.latency_pcts([r["latency_ms"] for r in good.values()])
        tk = stats.mean_tokens([r.get("tokens") for r in good.values()])
        table.append(f"| {name} | {len(good)} | {len(rows) - len(good)} | {_pct(stats.accuracy(t, p))} "
                     f"[{_pct(a_lo)}, {_pct(a_hi)}] | {stats.macro_f1(t, p):.3f} [{f_lo:.3f}, {f_hi:.3f}] | "
                     f"{l50:.0f} / {l95:.0f} | {'-' if tk is None else f'{tk:.0f}'} |")
    out += ["## Systems", "", "| System | n ok | n error | Accuracy [95% CI] | Macro-F1 [95% CI] | "
            "Latency p50 / p95 (ms) | Tokens/case |", "|---|---|---|---|---|---|---|", *table, ""]
    out += ["## McNemar exact test (paired correctness, cases where both ok)", ""]
    pairs = [("qv_system", "momentum20"), ("qv_system", "llm_features")] + [
        (n, "llm_features") for n in ("llm_notools", "llm_tools", "debate_notools", "debate_tools")]
    for a_, other in pairs:
        if a_ in ok and other in ok:
            ids = sorted(ok[a_].keys() & ok[other].keys())
            if not ids:
                continue
            ca = [ok[a_][i]["pred"] == ok[a_][i]["label"] for i in ids]
            cb = [ok[other][i]["pred"] == ok[other][i]["label"] for i in ids]
            out.append(f"- {a_} vs {other}: p = {stats.mcnemar_p(ca, cb):.4f} (n = {len(ids)})")
    out += ["", "## Confusion matrices (rows = true, cols = predicted)"]
    for name, good in ok.items():
        if not good:
            continue
        cm = stats.confusion([r["label"] for r in good.values()], [r["pred"] for r in good.values()])
        out += ["", f"### {name}", "", "| true \\ pred | " + " | ".join(stats.LABELS) + " |", "|---|---|---|---|"]
        out += [f"| {lab} | " + " | ".join(str(int(x)) for x in cm[i]) + " |" for i, lab in enumerate(stats.LABELS)]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", default="v2", choices=list(BENCHES))
    ap.add_argument("--systems", default=",".join(SYSTEMS))
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    names = a.systems.split(",")
    bad = [n for n in names if n not in SYSTEMS]
    if bad:
        ap.error(f"unknown systems: {bad}")
    global TAG, ACTIVE
    TAG, _, end = BENCHES[a.bench]
    ACTIVE = CASES if a.bench == "v2" else bench_cases(a.bench)
    if end:
        importlib.import_module("evals.pit.data").END = end  # cache files are keyed by END
    cases = ACTIVE[: a.limit] if a.limit else ACTIVE
    RESULTS.mkdir(parents=True, exist_ok=True)
    if a.bench == "v3-test":
        _freeze_check()
        log_test_run(names)
    labels = ensure_labels()
    print("label distribution:", dict(Counter(labels.values())))
    state = {"_llm": [n for n in names if n in LLM]}

    async def go():
        for n in names:
            await run_system(n, cases, labels, state)

    try:
        asyncio.run(go())
    except DailyLimit:
        pass
    out = RESULTS / f"pit_{TAG}_summary.md"
    out.write_text(build_summary())
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
