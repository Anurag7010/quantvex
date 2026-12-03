# PIT v3dev200 results

git SHA: f0c9bca8f3b319612dd4638ab7e660a09176d11b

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
| llm_notools | 200 | 0 | 26.0% [20.0%, 32.0%] | [21.4%, 30.3%] | 26.0% | 0.241 [0.188, 0.294] | 458 / 732 | 219 |
| llm_features | 200 | 0 | 31.5% [25.0%, 38.0%] | [24.4%, 38.9%] | 31.5% | 0.311 [0.245, 0.373] | 482 / 823 | 307 |
| llm_tools | 100 | 0 | 42.0% [32.0%, 52.0%] | [29.6%, 58.1%] | 42.0% | 0.349 [0.252, 0.445] | 1010 / 1278 | 702 |
| debate_notools | 10 | 0 | 20.0% [0.0%, 50.0%] | [0.0%, 36.4%] | 20.0% | 0.190 [0.000, 0.333] | 2394 / 2756 | 1803 |
| debate_tools | 5 | 0 | 60.0% [20.0%, 100.0%] | [25.0%, 100.0%] | 60.0% | 0.250 [0.111, 0.333] | 3495 / 4456 | 2971 |
| llm_recall | 5 | 0 | 0.0% [0.0%, 0.0%] | [0.0%, 0.0%] | 0.0% | 0.000 [0.000, 0.000] | 499 / 552 | 238 |

## McNemar exact test (paired; errors count as wrong)

Pre-registered primary: debate_tools vs llm_tools. All others are exploratory, uncorrected.

- debate_tools vs llm_tools: p = 1.0000 (n = 5, 60.0% vs 60.0%, primary)
- debate_tools vs debate_notools: p = 0.6250 (n = 5, 60.0% vs 20.0%, exploratory)
- llm_tools vs llm_notools: p = 0.0045 (n = 100, 42.0% vs 22.0%, exploratory)
- llm_tools vs llm_features: p = 0.0357 (n = 100, 42.0% vs 30.0%, exploratory)
- debate_notools vs llm_notools: p = 1.0000 (n = 10, 20.0% vs 20.0%, exploratory)
- qv_system vs momentum20: p = 0.7798 (n = 200, 31.0% vs 32.5%, exploratory)
- qv_system vs llm_features: p = 1.0000 (n = 200, 31.0% vs 31.5%, exploratory)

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
| BULLISH | 24 | 0 | 39 |
| BEARISH | 25 | 2 | 69 |
| HOLD | 12 | 3 | 26 |

### llm_features

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 23 | 14 | 26 |
| BEARISH | 35 | 26 | 35 |
| HOLD | 12 | 15 | 14 |

### llm_tools

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 13 | 18 | 3 |
| BEARISH | 19 | 27 | 7 |
| HOLD | 4 | 7 | 2 |

### debate_notools

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 2 | 0 | 0 |
| BEARISH | 1 | 0 | 5 |
| HOLD | 2 | 0 | 0 |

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
