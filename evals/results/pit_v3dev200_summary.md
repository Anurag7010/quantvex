# PIT v3dev200 results

git SHA: 52245b5404d3d4a36b15ba973c47e70e466ae6e6

## Label distribution

| BULLISH | BEARISH | HOLD |
|---|---|---|
| 63 | 96 | 41 |

## Systems

| System | n ok | n error | Accuracy [95% CI] | Date-clustered CI | Accuracy, errors = wrong | Macro-F1 [95% CI] | Latency p50 / p95 (ms) | Tokens/case |
|---|---|---|---|---|---|---|---|---|
| qv_system | 200 | 0 | 31.0% [24.5%, 37.5%] | [25.1%, 36.6%] | 31.0% | 0.311 [0.246, 0.374] | 0 / 0 | - |
| majority | 200 | 0 | 48.0% [41.0%, 55.0%] | [42.1%, 54.4%] | 48.0% | 0.216 [0.194, 0.237] | 0 / 0 | - |
| always_bullish | 200 | 0 | 31.5% [25.0%, 37.5%] | [24.7%, 38.6%] | 31.5% | 0.160 [0.133, 0.182] | 0 / 0 | - |
| momentum20 | 200 | 0 | 32.5% [26.0%, 39.0%] | [23.5%, 42.6%] | 32.5% | 0.303 [0.238, 0.366] | 2 / 3 | - |
| llm_notools | 141 | 0 | 26.2% [19.1%, 33.3%] | [21.6%, 31.2%] | 26.2% | 0.249 [0.185, 0.312] | 455 / 674 | 219 |
| llm_features | 20 | 0 | 10.0% [0.0%, 25.0%] | [0.0%, 21.8%] | 10.0% | 0.078 [0.000, 0.167] | 351 / 558 | 305 |
| llm_tools | 5 | 0 | 60.0% [20.0%, 100.0%] | [25.0%, 100.0%] | 60.0% | 0.250 [0.111, 0.333] | 892 / 961 | 699 |
| debate_notools | 5 | 0 | 20.0% [0.0%, 60.0%] | [0.0%, 75.0%] | 20.0% | 0.222 [0.000, 0.333] | 2486 / 2826 | 1797 |
| debate_tools | 5 | 0 | 60.0% [20.0%, 100.0%] | [25.0%, 100.0%] | 60.0% | 0.250 [0.111, 0.333] | 3495 / 4456 | 2971 |
| llm_recall | 5 | 0 | 0.0% [0.0%, 0.0%] | [0.0%, 0.0%] | 0.0% | 0.000 [0.000, 0.000] | 499 / 552 | 238 |

## McNemar exact test (paired; errors count as wrong)

Pre-registered primary: debate_tools vs llm_tools. All others are exploratory, uncorrected.

- debate_tools vs llm_tools: p = 1.0000 (n = 5, 60.0% vs 60.0%, primary)
- debate_tools vs debate_notools: p = 0.6250 (n = 5, 60.0% vs 20.0%, exploratory)
- llm_tools vs llm_notools: p = 0.2500 (n = 5, 60.0% vs 0.0%, exploratory)
- llm_tools vs llm_features: p = 1.0000 (n = 5, 60.0% vs 40.0%, exploratory)
- debate_notools vs llm_notools: p = 1.0000 (n = 5, 20.0% vs 0.0%, exploratory)
- qv_system vs momentum20: p = 0.7798 (n = 200, 31.0% vs 32.5%, exploratory)
- qv_system vs llm_features: p = 1.0000 (n = 20, 15.0% vs 10.0%, exploratory)

## Confusion matrices (rows = true, cols = predicted)

### qv_system

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 24 | 21 | 18 |
| BEARISH | 46 | 21 | 29 |
| HOLD | 14 | 10 | 17 |

### majority

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 0 | 63 | 0 |
| BEARISH | 0 | 96 | 0 |
| HOLD | 0 | 41 | 0 |

### always_bullish

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 63 | 0 | 0 |
| BEARISH | 96 | 0 | 0 |
| HOLD | 41 | 0 | 0 |

### momentum20

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 20 | 27 | 16 |
| BEARISH | 40 | 36 | 20 |
| HOLD | 12 | 20 | 9 |

### llm_notools

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 20 | 0 | 28 |
| BEARISH | 15 | 2 | 51 |
| HOLD | 8 | 2 | 15 |

### llm_features

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 0 | 1 | 2 |
| BEARISH | 3 | 2 | 8 |
| HOLD | 3 | 1 | 0 |

### llm_tools

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 0 | 1 | 0 |
| BEARISH | 1 | 3 | 0 |
| HOLD | 0 | 0 | 0 |

### debate_notools

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 1 | 0 | 0 |
| BEARISH | 1 | 0 | 3 |
| HOLD | 0 | 0 | 0 |

### debate_tools

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 0 | 1 | 0 |
| BEARISH | 1 | 3 | 0 |
| HOLD | 0 | 0 | 0 |

### llm_recall

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 0 | 0 | 1 |
| BEARISH | 0 | 0 | 4 |
| HOLD | 0 | 0 | 0 |
