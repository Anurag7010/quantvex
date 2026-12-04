"""Run PIT eval: python -m evals.pit.run [--bench v2|v3-dev|...] [--systems a,b] [--limit N]"""
import argparse
import asyncio
import importlib
import json
import os
import subprocess
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import openai

from evals.pit import baselines, stats
from evals.pit.cases import BENCHES, BENCHMARK, CASES, bench_cases
from evals.pit.labels import label_case
from finance_mcp.reasoning import llm_agents

ROOT = Path(__file__).resolve().parents[2]
RESULTS = COMMITTED = ROOT / "evals" / "results"
LLM = ["llm_notools", "llm_features", "llm_tools", "debate_notools", "debate_tools", "llm_recall"]
# pacing limits come from the shell environment; the defaults fit Groq's free tier
RPM, TPM = int(os.getenv("QV_EVAL_RPM", "25")), int(os.getenv("QV_EVAL_TPM", "7000"))
DAILY_BUDGET = 200_000
TAG, ACTIVE = "v2", CASES  # set by main() from --bench


class DailyLimit(Exception):
    pass


class TransientError(Exception):
    """Infrastructure failure (network, 5xx, rate limit): no row is written, the case is retried on resume."""


MAX_ERROR_STREAK = 5


class ErrorStreak(Exception):
    """Every recent case failed (e.g. an account-level 400 or 402): stop before error rows fill the run."""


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
        pred, tokens, ms, *extra = await _retry_paced(lambda: fn(case))
        return {"pred": pred, "tokens": tokens, "latency_ms": ms, **(extra[0] if extra else {})}
    return run


async def _retry_paced(call):
    """Pace and retry one API call (not one case: a debate makes up to 6)."""
    async def paced():
        slot = await PACER.acquire(CALL_EST)
        r = await call()
        slot[1] = r[1] if isinstance(r, tuple) else llm_agents._tokens(r)
        return r
    return await with_retry(paced)


def _rchat(*a, **k):
    return _retry_paced(lambda: baselines.chat(*a, **k))


def _feats(case):
    d = importlib.import_module("evals.pit.data")
    return lambda t: d.features(t, case["as_of"])  # as-of bound here: the tool is point-in-time


async def _llm_tools(case, labels):
    trace = []
    user = f"Ticker: {case['ticker']}\nDate: {case['as_of']}"
    facts = await llm_agents.lookup(_rchat, "single", baselines.SYSTEM_MSG, user, ticker=case["ticker"],
                                    features_fn=_feats(case), trace=trace)
    text = await llm_agents.ask(_rchat, "single", baselines.SYSTEM_MSG, user + facts, trace=trace)
    try:
        pred = baselines.parse_label(text)
    except ValueError as e:
        raise llm_agents.LLMAgentError(str(e), llm_agents.spent(trace)) from e
    return {"pred": pred, "tokens": llm_agents.spent(trace), "tool_calls": llm_agents.tool_calls(trace),
            "trace": trace, "latency_ms": sum(x["latency_ms"] for x in trace)}


def _debate(tools):
    async def run(case, labels):
        r = await llm_agents.run_debate(_rchat, case["ticker"], case["as_of"], _feats(case) if tools else None)
        return {"pred": {"NEUTRAL": "HOLD"}.get(r["verdict"], r["verdict"]), "tokens": r["tokens"],
                "tool_calls": r["tool_calls"], "confidence": r["confidence"],
                "bull_conf": r["bull"]["confidence"], "bear_conf": r["bear"]["confidence"], "trace": r["trace"],
                "latency_ms": sum(x["latency_ms"] for x in r["trace"])}
    return run


SYSTEMS = {"qv_system": _qv, "majority": _maj, "always_bullish": _bull, "momentum20": _mom,
           "llm_notools": _llm(baselines.llm_notools), "llm_features": _llm(baselines.llm_features),
           "llm_tools": _llm_tools, "debate_notools": _debate(False), "debate_tools": _debate(True),
           "llm_recall": _llm(baselines.llm_recall)}


def read_jsonl(path):
    """Parsed lines. An unfinished last line (killed mid-write) is ignored, so that case runs again."""
    path = Path(path)
    if not path.exists():
        return []
    *lines, tail = path.read_text().split("\n")
    rows = [json.loads(x) for x in lines if x]
    try:
        return rows + ([json.loads(tail)] if tail else [])
    except ValueError:
        return rows


def end_last_line(path):
    """Call before appending: drop an unfinished last line, or terminate a complete one."""
    if not path.exists():
        return
    data = path.read_bytes()
    cut = data.rfind(b"\n") + 1
    if cut == len(data):
        return
    with path.open("r+b") as f:
        try:
            json.loads(data[cut:])
        except ValueError:
            f.truncate(cut)
        else:
            f.seek(0, 2)
            f.write(b"\n")


def read_rows(path):
    """id -> last row for that id."""
    return {r["id"]: r for r in read_jsonl(path)}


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


RETRY_STATUS = {408, 409, 429, 498}  # timeout, conflict, rate limit, Groq flex capacity; and any 5xx


async def with_retry(call):
    for attempt in range(6):
        try:
            return await call()
        except (openai.APIConnectionError, openai.APIStatusError) as e:
            if isinstance(e, openai.APIStatusError) and e.status_code not in RETRY_STATUS and e.status_code < 500:
                raise
            if isinstance(e, openai.RateLimitError) and _is_daily(e):
                raise DailyLimit(str(e))
            if attempt == 5:
                raise TransientError(repr(e)) from e
            try:
                wait = float(e.response.headers.get("retry-after"))
            except (AttributeError, TypeError, ValueError):
                wait = 30.0
            await asyncio.sleep(wait)


PACER, CALL_EST = Pacer(), 600
if RPM < 1 or TPM < CALL_EST:  # otherwise Pacer.acquire waits forever
    raise SystemExit(f"QV_EVAL_RPM must be >= 1 and QV_EVAL_TPM >= {CALL_EST}")


def is_test():
    return TAG.startswith("v3test")


async def run_system(name, cases, labels, state):
    path = RESULTS / f"pit_{TAG}_{name}.jsonl"
    end_last_line(path)
    rows = read_rows(path)
    # on test a failed case is final: retrying could pick a luckier answer
    done = {i for i, r in rows.items() if r["status"] == "ok" or is_test()}
    toks = [r["tokens"] for r in rows.values() if r["status"] == "ok" and r.get("tokens")]
    streak = 0  # new error rows in a row; on test the ones written before a stop stay and count as wrong
    with path.open("a") as f:
        for c in cases:
            if c["id"] in done:
                continue
            row = {"id": c["id"], "ticker": c["ticker"], "as_of": c["as_of"], "label": labels[c["id"]]}
            try:
                row.update(status="ok", **await SYSTEMS[name](c, labels))
            except DailyLimit:
                print(f"{name}: daily token limit reached; resume tomorrow.")
                raise
            except (TransientError, openai.AuthenticationError, openai.PermissionDeniedError, openai.NotFoundError):
                raise  # not the system's fault: no row, resume later
            except Exception as e:
                row.update(status="error", pred=None, error=repr(e), tokens=getattr(e, "tokens", None))
            # a retried error row does not count: resumes run old failures back to back
            streak = streak + 1 if row["status"] == "error" and c["id"] not in rows else 0
            if streak == MAX_ERROR_STREAK:  # this case and the rest are not written, so a resume runs them
                raise ErrorStreak(f"{name}: {streak} errors in a row, last at {c['id']}: {row['error'][:300]}")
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


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True, cwd=ROOT).stdout.strip()


def fingerprint():
    """Identity of the frozen system: committed code trees + model. Results commits do not change it."""
    from mcp_server.config import get_settings

    return {"pit": _git("rev-parse", "HEAD:evals/pit"), "src": _git("rev-parse", "HEAD:src"),
            "requirements": _git("rev-parse", "HEAD:requirements.txt"), "model": get_settings().groq_model}


def _freeze_check():
    """v3-test may only run on a committed system, the same one on every resume; every run is logged."""
    dirty = _git("status", "--porcelain", "--", "src", "evals/pit", "requirements.txt")
    if dirty:
        raise SystemExit(f"v3-test needs a clean, committed system; uncommitted changes:\n{dirty}")
    ledger = RESULTS / "v3_test_ledger.jsonl"
    if ledger.exists():
        rows = read_jsonl(ledger)
        first = next((r for r in rows if r.get("bench", "v3-test").startswith("v3-test")), None)
        if first and first.get("fingerprint") != fingerprint():
            raise SystemExit("v3-test: system differs from the first test run in the ledger; refusing to resume")


def preload():
    """Load every price series before any system runs: on test a fetch failure would become a final error row."""
    data = importlib.import_module("evals.pit.data")
    failed = []
    for t in sorted({c["ticker"] for c in ACTIVE} | {BENCHMARK}):
        try:
            data.history(t, ACTIVE[0]["as_of"])  # fills the cache file keyed by data.END
        except Exception as e:
            failed.append(f"{t}: {e!r}")
    if failed:
        raise SystemExit("price data did not load; nothing was run or written:\n" + "\n".join(failed))


def log_test_run(names, bench="v3-test"):
    ledger = RESULTS / "v3_test_ledger.jsonl"
    end_last_line(ledger)
    with ledger.open("a") as f:
        f.write(json.dumps({"sha": git_sha(), "bench": bench, "systems": names, "fingerprint": fingerprint(),
                            "utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}) + "\n")


# every system that must be complete on test before any test accuracy may be shown
TEST_SYSTEMS = [n for n in SYSTEMS if n != "llm_recall"]


def results_visible():
    return not is_test() or all({c["id"] for c in ACTIVE} <= read_rows(RESULTS / f"pit_{TAG}_{n}.jsonl").keys()
                                for n in TEST_SYSTEMS)


PRIMARY = ("debate_tools", "llm_tools")
PAIRS = [PRIMARY, ("debate_tools", "debate_notools"), ("llm_tools", "llm_notools"), ("llm_tools", "llm_features"),
         ("debate_notools", "llm_notools"), ("qv_system", "momentum20"), ("qv_system", "llm_features")]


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
            table.append(f"| {name} | 0 | {len(rows)} | - | - | 0.0% | - | - | - |")
            continue
        a_lo, a_hi = stats.bootstrap_ci(t, p, "accuracy")
        c_lo, c_hi = stats.bootstrap_ci(t, p, "accuracy", groups=[r["as_of"] for r in good.values()])
        f_lo, f_hi = stats.bootstrap_ci(t, p, "macro_f1")
        strict = sum(r["status"] == "ok" and r["pred"] == r["label"] for r in rows.values()) / len(rows)
        l50, l95 = stats.latency_pcts([r["latency_ms"] for r in good.values()])
        tk = stats.mean_tokens([r.get("tokens") for r in good.values()])
        table.append(f"| {name} | {len(good)} | {len(rows) - len(good)} | {_pct(stats.accuracy(t, p))} "
                     f"[{_pct(a_lo)}, {_pct(a_hi)}] | [{_pct(c_lo)}, {_pct(c_hi)}] | {_pct(strict)} | "
                     f"{stats.macro_f1(t, p):.3f} [{f_lo:.3f}, {f_hi:.3f}] | "
                     f"{l50:.0f} / {l95:.0f} | {'-' if tk is None else f'{tk:.0f}'} |")
    out += ["## Systems", "", "| System | n ok | n error | Accuracy [95% CI] | Date-clustered CI | "
            "Accuracy, errors = wrong | Macro-F1 [95% CI] | Latency p50 / p95 (ms) | Tokens/case |",
            "|---|---|---|---|---|---|---|---|---|", *table, ""]
    out += ["## McNemar exact test (paired; errors count as wrong)", "",
            "Pre-registered primary: debate_tools vs llm_tools. All others are exploratory, uncorrected.", ""]
    for a_, other in PAIRS:
        ra, rb = (read_rows(RESULTS / f"pit_{TAG}_{n}.jsonl") for n in (a_, other))
        ids = sorted(ra.keys() & rb.keys())
        if ids:
            ca, cb = ([r[i]["status"] == "ok" and r[i]["pred"] == r[i]["label"] for i in ids] for r in (ra, rb))
            kind = "primary" if (a_, other) == PRIMARY else "exploratory"
            out.append(f"- {a_} vs {other}: p = {stats.mcnemar_p(ca, cb):.4f} (n = {len(ids)}, {_pct(sum(ca) / len(ids))}"
                       f" vs {_pct(sum(cb) / len(ids))}, {kind})")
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
    if is_test():
        _freeze_check()
        preload()
        log_test_run(names, a.bench)
    labels = ensure_labels()
    if not is_test():
        print("label distribution:", dict(Counter(labels.values())))
    state = {"_llm": [n for n in names if n in LLM]}

    async def go():
        for n in names:
            await run_system(n, cases, labels, state)

    try:
        asyncio.run(go())
    except (DailyLimit, TransientError) as e:
        print(f"stopped early ({type(e).__name__}); rerun the same command to resume")
    except ErrorStreak as e:
        raise SystemExit(f"halted, nothing more written: {e}") from e  # non-zero: find the cause first
    if RESULTS == COMMITTED:  # not for the gate's or a test's temp folder
        importlib.import_module("evals.report").main()
    if not results_visible():
        print("test run incomplete: no summary until every system has every case")
        return
    out = RESULTS / f"pit_{TAG}_summary.md"
    out.write_text(build_summary())
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
