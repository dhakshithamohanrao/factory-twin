# Benchmark results

Written by `factory-twin bench`. Do not edit.

## Median average delay per order (min)

| Scenario | Wait for repair | Learned policy, seed 0 | Learned policy, seed 1 | Learned policy, seed 2 | Learned policy, seed 3 | Learned policy, seed 4 |
|---|---:|---:|---:|---:|---:|---:|
| S1: M3 fails for four hours | 164 | 47 | 47 | 45 | 46 | 46 |

## S1: M3 fails for four hours

Medians over 20 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 164 | 208 |  | 17% | 0 | 0.0 |
| Learned policy, seed 0 | 47 | 92 | -114 (-130 to -107) | 25% | 12 | 0.0 |
| Learned policy, seed 1 | 47 | 96 | -114 (-126 to -103) | 25% | 12 | 0.0 |
| Learned policy, seed 2 | 45 | 97 | -113 (-123 to -106) | 25% | 12 | 0.0 |
| Learned policy, seed 3 | 46 | 88 | -113 (-125 to -102) | 25% | 12 | 0.0 |
| Learned policy, seed 4 | 46 | 92 | -116 (-132 to -109) | 25% | 12 | 0.0 |
