# PIT v3dev results

git SHA: 13fe408c2a3978ba968d166aaefe2b640eaa3ba0

## Label distribution

| BULLISH | BEARISH | HOLD |
|---|---|---|
| 177 | 197 | 106 |

## Systems

| System | n ok | n error | Accuracy [95% CI] | Macro-F1 [95% CI] | Latency p50 / p95 (ms) | Tokens/case |
|---|---|---|---|---|---|---|
| qv_system | 480 | 0 | 30.4% [26.5%, 34.6%] | 0.303 [0.262, 0.344] | 0 / 0 | - |
| majority | 480 | 0 | 41.0% [36.7%, 45.4%] | 0.194 [0.179, 0.208] | 0 / 0 | - |
| always_bullish | 480 | 0 | 36.9% [32.5%, 41.0%] | 0.180 [0.164, 0.194] | 0 / 0 | - |
| momentum20 | 480 | 0 | 32.1% [27.9%, 36.2%] | 0.305 [0.264, 0.345] | 2 / 3 | - |

## McNemar exact test (paired correctness, cases where both ok)

- qv_system vs momentum20: p = 0.5331 (n = 480)

## Confusion matrices (rows = true, cols = predicted)

### qv_system

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 60 | 55 | 62 |
| BEARISH | 95 | 48 | 54 |
| HOLD | 44 | 24 | 38 |

### majority

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 0 | 177 | 0 |
| BEARISH | 0 | 197 | 0 |
| HOLD | 0 | 106 | 0 |

### always_bullish

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 177 | 0 | 0 |
| BEARISH | 197 | 0 | 0 |
| HOLD | 106 | 0 | 0 |

### momentum20

| true \ pred | BULLISH | BEARISH | HOLD |
|---|---|---|---|
| BULLISH | 58 | 70 | 49 |
| BEARISH | 76 | 73 | 48 |
| HOLD | 36 | 47 | 23 |
