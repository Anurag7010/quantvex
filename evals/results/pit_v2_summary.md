# PIT v2 results

## Label distribution

| BULLISH | BEARISH | HOLD |
|---|---|---|
| 96 | 97 | 47 |

## Systems

| System | n ok | n error | Accuracy [95% CI] | Macro-F1 [95% CI] | Latency p50 / p95 (ms) | Tokens/case |
|---|---|---|---|---|---|---|
| qv_system | 240 | 0 | 27.1% [21.7%, 32.9%] | 0.269 [0.212, 0.325] | 0 / 0 | - |
| majority | 240 | 0 | 40.4% [34.2%, 46.7%] | 0.192 [0.170, 0.212] | 0 / 0 | - |
| always_bullish | 240 | 0 | 40.0% [33.8%, 46.2%] | 0.190 [0.168, 0.211] | 0 / 0 | - |
| momentum20 | 240 | 0 | 30.8% [25.0%, 36.7%] | 0.296 [0.237, 0.354] | 3 / 8 | - |
| llm_notools | 240 | 0 | 22.5% [17.5%, 27.9%] | 0.207 [0.158, 0.256] | 460 / 1099 | 215 |
| llm_features | 240 | 0 | 27.1% [21.7%, 32.9%] | 0.255 [0.201, 0.309] | 488 / 826 | 310 |

## McNemar exact test (paired correctness, cases where both ok)

- qv_system vs momentum20: p = 0.2529 (n = 240)
- qv_system vs llm_features: p = 1.0000 (n = 240)

## Confusion matrices (rows = true, cols = predicted)

### qv_system

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 19 | 44 | 33 |
| BEARISH | 40 | 29 | 28 |
| HOLD | 12 | 18 | 17 |

### majority

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 0 | 96 | 0 |
| BEARISH | 0 | 97 | 0 |
| HOLD | 0 | 47 | 0 |

### always_bullish

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 96 | 0 | 0 |
| BEARISH | 97 | 0 | 0 |
| HOLD | 47 | 0 | 0 |

### momentum20

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 31 | 40 | 25 |
| BEARISH | 41 | 31 | 25 |
| HOLD | 16 | 19 | 12 |

### llm_notools

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 22 | 2 | 72 |
| BEARISH | 30 | 5 | 62 |
| HOLD | 16 | 4 | 27 |

### llm_features

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 22 | 43 | 31 |
| BEARISH | 35 | 34 | 28 |
| HOLD | 16 | 22 | 9 |
