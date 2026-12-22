# Benchmark results

Written by `factory-twin bench`. Do not edit.

## Median average delay per order (min)

| Scenario | Wait for repair | Learned policy, seed 0 | Learned policy, seed 1 | Learned policy, seed 2 | Learned policy, seed 3 | Learned policy, seed 4 |
|---|---:|---:|---:|---:|---:|---:|
| S1: M3 fails for four hours | 164 | 53 | 59 | 59 | 49 | 58 |

## S1: M3 fails for four hours

Medians over 20 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 164 | 208 |  | 17% | 0 | 0.0 |
| Learned policy, seed 0 | 53 | 108 | -103 (-113 to -95) | 25% | 12 | 0.0 |
| Learned policy, seed 1 | 59 | 113 | -96 (-103 to -91) | 25% | 14 | 0.0 |
| Learned policy, seed 2 | 59 | 114 | -99 (-112 to -90) | 25% | 12 | 0.1 |
| Learned policy, seed 3 | 49 | 96 | -113 (-130 to -106) | 25% | 12 | 0.0 |
| Learned policy, seed 4 | 58 | 115 | -99 (-113 to -89) | 25% | 12 | 0.0 |
