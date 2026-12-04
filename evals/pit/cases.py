"""PIT eval cases: 40 tickers x as-of dates (v2: 6 dates = 240 cases; v3 dev/test below)."""
import random

# Selected by size/liquidity at end-2024, not by 2025 performance; survivorship bias noted in Limitations.
SECTORS = {
    "Tech": ["AAPL", "MSFT", "NVDA", "AVGO", "ORCL"],
    "Communication": ["GOOGL", "META", "NFLX", "DIS", "VZ"],
    "Consumer Discretionary": ["AMZN", "TSLA", "HD", "MCD", "NKE"],
    "Consumer Staples": ["PG", "KO", "PEP", "COST", "WMT"],
    "Healthcare": ["JNJ", "UNH", "LLY", "MRK", "ABBV"],
    "Financials": ["JPM", "BAC", "V", "MA", "GS"],
    "Energy": ["XOM", "CVX", "COP", "SLB", "EOG"],
    "Industrials": ["CAT", "GE", "HON", "UNP", "RTX"],
}
DATES = ["2025-01-02", "2025-02-03", "2025-03-03", "2025-04-01", "2025-05-01", "2025-06-02"]
BENCHMARK = "SPY"
QUERY_TEMPLATE = "Analyze {ticker} as of {date}."

# Benchmark v3: first SPY trading day of each month. DEV includes v2's 6 dates; TEST is locked (see evals/README.md).
V3_DEV = ["2024-07-01", "2024-08-01", "2024-09-03", "2024-10-01", "2024-11-01", "2024-12-02", *DATES]
V3_TEST = ["2025-07-01", "2025-08-01", "2025-09-02", "2025-10-01", "2025-11-03", "2025-12-01", "2026-01-02",
           "2026-02-02", "2026-03-02", "2026-04-01", "2026-05-01", "2026-06-01", "2026-07-01", "2026-08-03",
           "2026-09-01", "2026-10-01"]
# Leakage probe: outcomes of every case end before gpt-oss-120b's June 2024 cutoff.
V3_PROBE = ["2023-07-03", "2023-08-01", "2023-09-01", "2023-10-02", "2023-11-01", "2023-12-01", "2024-01-02",
            "2024-02-01", "2024-03-01", "2024-04-01"]
# bench -> (result file tag, as-of dates, data END; None keeps data.py's default)
BENCHES = {"v2": ("v2", DATES, None), "v3-dev": ("v3dev", V3_DEV, "2026-11-30"),
           "v3-test": ("v3test", V3_TEST, "2026-11-30"),
           "v3-dev200": ("v3dev200", V3_DEV, "2026-11-30"),
           "v3-test200": ("v3test200", V3_TEST, "2026-11-30"), "v3-probe": ("v3probe", V3_PROBE, "2026-11-30")}
# bench -> (n, seed): fixed random sample of that bench's cases, kept in sample order
SUBSETS = {b: (200, 0) for b in ("v3-dev200", "v3-test200", "v3-probe")}


def cases_for(dates):
    return [{"id": f"{t}_{d}", "ticker": t, "sector": s, "as_of": d}
            for s, ts in SECTORS.items() for t in ts for d in dates]


def bench_cases(bench):
    _, dates, _ = BENCHES[bench]
    cases = cases_for(dates)
    if bench in SUBSETS:
        n, seed = SUBSETS[bench]
        cases = random.Random(seed).sample(cases, n)
    return cases


CASES = cases_for(DATES)
