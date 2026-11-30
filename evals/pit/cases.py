"""PIT eval cases: 40 tickers x 6 as-of dates = 240 cases."""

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

CASES = [
    {"id": f"{t}_{d}", "ticker": t, "sector": s, "as_of": d}
    for s, ts in SECTORS.items()
    for t in ts
    for d in DATES
]
