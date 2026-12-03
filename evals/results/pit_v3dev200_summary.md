# PIT v3dev200 results

git SHA: 18e142b171a9803b8dd041c46c0e6c8e917cfa1a

## Label distribution

| BULLISH | BEARISH | HOLD |
|---|---|---|
| 63 | 96 | 41 |

## Systems

| System | n ok | n error | Accuracy [95% CI] | Macro-F1 [95% CI] | Latency p50 / p95 (ms) | Tokens/case |
|---|---|---|---|---|---|---|
| qv_system | 200 | 0 | 31.0% [24.5%, 37.5%] | 0.311 [0.246, 0.374] | 0 / 0 | - |
| majority | 200 | 0 | 48.0% [41.0%, 55.0%] | 0.216 [0.194, 0.237] | 0 / 0 | - |
| always_bullish | 200 | 0 | 31.5% [25.0%, 37.5%] | 0.160 [0.133, 0.182] | 0 / 0 | - |
| momentum20 | 200 | 0 | 32.5% [26.0%, 39.0%] | 0.303 [0.238, 0.366] | 2 / 3 | - |
| llm_notools | 20 | 0 | 20.0% [5.0%, 40.0%] | 0.200 [0.037, 0.378] | 461 / 636 | 215 |
| llm_features | 20 | 0 | 10.0% [0.0%, 25.0%] | 0.078 [0.000, 0.167] | 351 / 558 | 305 |
| llm_tools | 20 | 0 | 40.0% [20.0%, 60.0%] | 0.278 [0.130, 0.436] | 1485 / 7587 | 1241 |
| debate_notools | 20 | 0 | 35.0% [15.0%, 55.0%] | 0.335 [0.137, 0.519] | 1438 / 1710 | 1095 |
| debate_tools | 4 | 16 | 25.0% [0.0%, 75.0%] | 0.167 [0.000, 0.333] | 5484 / 14040 | 2018 |

## McNemar exact test (paired correctness, cases where both ok)

- qv_system vs momentum20: p = 0.7798 (n = 200)
- qv_system vs llm_features: p = 1.0000 (n = 20)
- llm_notools vs llm_features: p = 0.6875 (n = 20)
- llm_tools vs llm_features: p = 0.0312 (n = 20)
- debate_notools vs llm_features: p = 0.1250 (n = 20)
- debate_tools vs llm_features: p = 1.0000 (n = 4)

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
| BULLISH | 1 | 0 | 2 |
| BEARISH | 3 | 1 | 9 |
| HOLD | 2 | 0 | 2 |

### llm_features

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 0 | 1 | 2 |
| BEARISH | 3 | 2 | 8 |
| HOLD | 3 | 1 | 0 |

### llm_tools

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 0 | 3 | 0 |
| BEARISH | 3 | 7 | 3 |
| HOLD | 2 | 1 | 1 |

### debate_notools

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 1 | 1 | 1 |
| BEARISH | 5 | 2 | 6 |
| HOLD | 0 | 0 | 4 |

### debate_tools

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 0 | 1 | 0 |
| BEARISH | 0 | 1 | 1 |
| HOLD | 1 | 0 | 0 |
