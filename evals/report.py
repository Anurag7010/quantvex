"""Static results page: python -m evals.report  ->  docs/index.html

Every number is computed from evals/results/*.jsonl. Missing results show as pending. Locked-test results stay hidden
until every system has answered every test case.
"""
import json
from html import escape
from pathlib import Path

from evals.pit import run, stats
from evals.pit.cases import bench_cases

OUT = run.ROOT / "docs" / "index.html"
LLM_ARMS = ["llm_notools", "llm_features", "llm_tools", "debate_notools", "debate_tools"]
RULES = ["qv_system", "momentum20", "always_bullish", "majority"]
NAMES = {"llm_notools": "Single LLM call", "llm_features": "Single LLM, features in prompt",
         "llm_tools": "Single LLM + tool", "debate_notools": "Debate, no tools", "debate_tools": "Debate + tool",
         "qv_system": "Rule-based debate", "momentum20": "20-day momentum", "always_bullish": "Always bullish",
         "majority": "Majority class (hindsight)"}
MIN_N = 50  # fewer shared cases than this say nothing, so accuracy stays pending
CSS = """
:root{--bg:#f7f8f6;--ink:#17211d;--dim:#59655f;--line:#d5dbd7;--accent:#0b6b50;--soft:#9ccab9}
@media(prefers-color-scheme:dark){:root{--bg:#111714;--ink:#e6ece8;--dim:#9aa7a0;--line:#2c3631;--accent:#5fc9a3;--soft:#2f6652}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,sans-serif}
main{max-width:76rem;margin:0 auto;padding:2.5rem 1rem 4rem}h1{font-size:2rem;line-height:1.15;margin:0 0 .6rem}
h2{font-size:1.2rem;margin:2.6rem 0 .5rem}p{max-width:42rem;margin:.5rem 0}.dim{color:var(--dim)}a{color:var(--accent)}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:.92rem}
th,td{padding:.5rem .7rem;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{color:var(--dim);font-weight:600}svg{width:9rem;height:1.1rem;display:block}
code{font-size:.88em}"""


def rows(tag, name):
    return run.read_rows(run.RESULTS / f"pit_{tag}_{name}.jsonl")


def right(r):
    return r["status"] == "ok" and r["pred"] == r["label"]


def pct(x):
    return f"{100 * x:.1f}%"


def table(head, body):
    def cells(tag, xs):
        return "<tr>" + "".join(f"<{tag}>{x}</{tag}>" for x in xs) + "</tr>"
    return f'<div class="scroll"><table>{cells("th", head)}{"".join(cells("td", b) for b in body)}</table></div>'


def ci_bar(acc, lo, hi):
    return (f'<svg viewBox="0 0 100 12" preserveAspectRatio="none" role="img" aria-label="{pct(acc)}, '
            f'95% CI {pct(lo)} to {pct(hi)}"><rect x="{100 * lo:.1f}" y="3" width="{100 * (hi - lo):.1f}" height="6" '
            f'fill="var(--soft)"/><rect x="{100 * acc - .8:.1f}" width="1.6" height="12" fill="var(--accent)"/></svg>')


def ablation(tag, total):
    """One row per system, all scored on the cases that every started LLM arm has answered."""
    data = {n: rows(tag, n) for n in LLM_ARMS + RULES}
    started = [d for n, d in data.items() if n in LLM_ARMS and d]
    shared = set.intersection(*(set(d) for d in started)) if started else set(data["qv_system"])
    body = []
    for n, d in data.items():
        ids = sorted(shared & d.keys())
        done = f"{len(d)} of {total}"
        if len(ids) < MIN_N:
            body.append([NAMES[n], f"pending ({done})", "", "", "", "", ""])
            continue
        rs = [d[i] for i in ids]
        acc = sum(map(right, rs)) / len(rs)
        # errors are scored as a wrong label so the CI matches the errors-as-wrong accuracy
        preds = [r["pred"] if r["status"] == "ok" else next(x for x in stats.LABELS if x != r["label"]) for r in rs]
        lo, hi = stats.bootstrap_ci([r["label"] for r in rs], preds, groups=[r["as_of"] for r in rs])
        ok = [r for r in rs if r["status"] == "ok"]
        tk = stats.mean_tokens([r.get("tokens") for r in ok])
        p50, p95 = stats.latency_pcts([r["latency_ms"] for r in ok]) if ok else (0, 0)
        body.append([NAMES[n], f"{pct(acc)} [{pct(lo)}, {pct(hi)}]", ci_bar(acc, lo, hi), str(len(rs) - len(ok)),
                     "0" if tk is None else f"{tk:,.0f}", f"{p50:,.0f} / {p95:,.0f}", done])
    return (f'<p class="dim">Pending until {MIN_N} shared cases. Accuracy is on the {len(shared)} cases every started LLM arm has answered, errors counted as '
            "wrong. Intervals are 95%, resampling whole dates.</p>" + table(
                ["System", "Accuracy [CI]", "0–100%", "Errors", "Tokens/case", "Latency p50 / p95 ms", "Run so far"], body))


def mcnemar(tag):
    out, maj = [], rows(tag, "majority")
    for a, b in run.PAIRS:
        ra, rb = rows(tag, a), rows(tag, b)
        ids = sorted(ra.keys() & rb.keys())
        if len(ids) >= MIN_N:
            ca, cb = [right(ra[i]) for i in ids], [right(rb[i]) for i in ids]
            out.append([f"{NAMES[a]} vs {NAMES[b]}", "primary" if (a, b) == run.PRIMARY else "exploratory",
                        f"{pct(sum(ca) / len(ids))} vs {pct(sum(cb) / len(ids))}", str(len(ids)),
                        pct(sum(right(maj[i]) for i in ids) / len(ids)), f"{stats.mcnemar_p(ca, cb):.3f}"])
    return table(["Paired comparison", "Status", "Accuracy", "n", "Majority, same cases", "McNemar p"], out) if out else "<p>Pending.</p>"


def probe():
    body = []
    for period, tag in (("Before cutoff (2023-07 to 2024-04)", "v3probe"), ("After cutoff (v3-dev200)", "v3dev200")):
        rec, plain, maj = rows(tag, "llm_recall"), rows(tag, "llm_notools"), rows(tag, "majority")
        ids = rec.keys() & plain.keys() & maj.keys()
        if len(ids) < MIN_N:
            body.append([period, "pending", "", "", "", "", ""])
            continue
        known = [rec[i] for i in ids if rec[i].get("remembers")]
        acc = [sum(right(d[i]) for i in ids) / len(ids) for d in (plain, maj, rec)]
        body.append([period, str(len(ids)), *map(pct, acc), f"{len(known)} ({pct(len(known) / len(ids))})",
                     pct(sum(map(right, known)) / len(known)) if known else "none claimed"])
    return table(["Period", "n", "Single LLM call", "Majority", "Recall prompt", "Claims to remember",
                  "Accuracy when it claims"], body)


def trace():
    for n in ("debate_tools", "debate_notools", "llm_tools"):
        for r in rows("v3dev200", n).values():
            if r["status"] == "ok" and r.get("trace"):
                body = [[escape(str(s["role"])), f'{s["tokens"]:,}', f'{s["latency_ms"]:,}',
                         escape(", ".join(s.get("requested", []))), escape(", ".join(s.get("auto_added", [])))]
                        for s in r["trace"]]
                return (f'<p class="dim">{NAMES[n]}, case <code>{escape(r["id"])}</code>: predicted {escape(r["pred"])}, '
                        f'actual {escape(r["label"])}.</p>'
                        + table(["Step", "Tokens", "Latency ms", "Model asked for", "Added by harness"], body))
    return "<p>Pending.</p>"


def test_section():
    ids = {c["id"] for c in bench_cases("v3-test200")}
    counts = {n: len(ids & rows("v3test200", n).keys()) for n in run.TEST_SYSTEMS}
    if all(v == len(ids) for v in counts.values()):
        return ablation("v3test200", len(ids)) + mcnemar("v3test200")
    return ("<p>Results stay hidden until every system has answered every case, so nothing can be adjusted along the "
            "way.</p>" + table(["System", "Cases answered"], [[NAMES[n], f"{v} of {len(ids)}"] for n, v in counts.items()]))


def ledger():
    p = run.RESULTS / "v3_test_ledger.jsonl"
    if not p.exists():
        return "<p>No test run has been started.</p>"
    body = [[escape(r["utc"]), f'<code>{escape(r["sha"][:8])}</code>', escape(", ".join(r["systems"]))]
            for r in map(json.loads, p.read_text().splitlines())]
    return table(["Time (UTC)", "Commit", "Systems"], body)


def build():
    n_dev, n_test = len(bench_cases("v3-dev200")), len(bench_cases("v3-test200"))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>QuantVex evaluation</title><style>{CSS}</style></head>
<body><main><h1>Does multi-agent debate beat one LLM call?</h1>
<p>QuantVex tests LLM agents on point-in-time stock calls: will a stock beat or trail SPY by more than 2% over 30 trading
days? Agents only see data from before each date. Built from the raw result files in
<a href="https://github.com/Anurag7010/quantvex/tree/main/evals/results">evals/results</a>.</p>
<h2>Development set ({n_dev} cases)</h2><p class="dim">Used to check that systems run. Not evidence of skill.</p>
{ablation("v3dev200", n_dev)}<h2>Paired tests, development set</h2><p class="dim">All exploratory and uncorrected for multiple comparisons; read a p-value as a hint, not a finding.</p>{mcnemar("v3dev200")}
<h2>Locked test ({n_test} cases)</h2>{test_section()}<h2>Test ledger</h2>{ledger()}
<h2>Leakage probe</h2><p>Does the model remember outcomes from before its June 2024 training cutoff? The two periods also
differ in market conditions, so a gap is a hint, not proof.</p>{probe()}
<h2>One debate, step by step</h2>{trace()}
<h2>Limits</h2><p>40 large US stocks chosen by size at the end of 2024, so there is survivorship bias. With {n_test} test
cases only large differences are detectable. Tool and debate arms see prices only, not news or supply chains. These numbers
do not measure the live app, which uses different evidence.</p></main></body></html>
"""


def main():
    Path(OUT).write_text(build())
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
