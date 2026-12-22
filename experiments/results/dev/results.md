# Benchmark results

Written by `factory-twin bench`. Do not edit.

## Median average delay per order (min)

| Scenario | Wait for repair | First in, first out | Shortest time first | Earliest due date | CP-SAT, least total delay | CP-SAT, protect the worst order | Oracle (knows the future) |
|---|---:|---:|---:|---:|---:|---:|---:|
| S1: M3 fails for four hours | 161 | 56 | 71 | 74 | 39 | 40 | 37 |
| S2: M6 fails for two hours | 50 | 53 | 59 | 50 | 47 | 50 | 46 |
| S3: M3 and M5 fail together | 182 | 92 | 86 | 96 | 68 | 73 | 68 |
| S4: A rush order arrives at 10:00 | 14 | 28 | 14 | 0 | 0 | 0 | 0 |
| S5: The M3 repair takes twice as long as announced | 361 | 84 | 123 | 149 | 71 | 70 | 73 |
| S6: 50 orders on 15 machines, M3 fails | 159 | 11 | 57 | 3 | 1 | 1 | 1 |
| S7: The M3 repair takes two to seven hours | 225 | 77 | 89 | 102 | 56 | 58 | 47 |
| S8: M6 fails, but M7 can assemble too | 48 | 5 | 3 | 0 | 0 | 0 | 0 |

## S1: M3 fails for four hours

Medians over 20 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 161 | 208 |  | 17% | 0 | 0.0 |
| First in, first out | 56 | 205 | +11 (-36 to +31) | 42% | 12 | 0.0 |
| Shortest time first | 71 | 287 | +73 (+35 to +107) | 42% | 12 | 0.0 |
| Earliest due date | 74 | 132 | -73 (-85 to -64) | 25% | 12 | 0.0 |
| CP-SAT, least total delay | 39 | 129 | -81 (-94 to -37) | 33% | 7 | 4.3 |
| CP-SAT, protect the worst order | 40 | 75 | -130 (-138 to -119) | 25% | 5 | 0.4 |
| Oracle (knows the future) | 37 | 131 | -69 (-95 to -50) | 33% | 6 | 4.3 |

## S2: M6 fails for two hours

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 50 | 76 |  | 8% | 0 | 0.0 |
| First in, first out | 53 | 124 | +55 (+39 to +71) | 25% | 8 | 0.0 |
| Shortest time first | 59 | 223 | +146 (+113 to +178) | 42% | 7 | 0.0 |
| Earliest due date | 50 | 76 | +0 (+0 to +0) | 8% | 5 | 0.0 |
| CP-SAT, least total delay | 47 | 172 | +107 (+60 to +122) | 8% | 0 | 2.0 |
| CP-SAT, protect the worst order | 50 | 78 | +0 (+0 to +0) | 8% | 0 | 0.0 |
| Oracle (knows the future) | 46 | 162 | +74 (+52 to +110) | 17% | 0 | 2.2 |

## S3: M3 and M5 fail together

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 182 | 214 |  | 0% | 0 | 0.0 |
| First in, first out | 92 | 250 | +34 (+3 to +81) | 21% | 13 | 0.0 |
| Shortest time first | 86 | 325 | +115 (+60 to +191) | 29% | 14 | 0.0 |
| Earliest due date | 96 | 152 | -53 (-72 to -42) | 8% | 12 | 0.0 |
| CP-SAT, least total delay | 68 | 203 | -9 (-34 to +28) | 17% | 8 | 4.4 |
| CP-SAT, protect the worst order | 73 | 101 | -111 (-118 to -107) | 8% | 5 | 4.3 |
| Oracle (knows the future) | 68 | 169 | -44 (-54 to -25) | 17% | 8 | 4.4 |

## S4: A rush order arrives at 10:00

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 14 | 184 |  | 92% | 0 | 0.0 |
| First in, first out | 28 | 204 | +16 (-15 to +38) | 65% | 12 | 0.0 |
| Shortest time first | 14 | 121 | -39 (-113 to -6) | 81% | 8 | 0.0 |
| Earliest due date | 0 | 2 | -179 (-199 to -169) | 92% | 10 | 0.0 |
| CP-SAT, least total delay | 0 | 0 | -182 (-194 to -169) | 96% | 0 | 0.1 |
| CP-SAT, protect the worst order | 0 | 0 | -182 (-194 to -171) | 100% | 0 | 0.1 |
| Oracle (knows the future) | 0 | 0 | -184 (-199 to -172) | 100% | 0 | 0.1 |

## S5: The M3 repair takes twice as long as announced

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 361 | 454 |  | 17% | 0 | 0.0 |
| First in, first out | 84 | 291 | -158 (-193 to -137) | 33% | 12 | 0.0 |
| Shortest time first | 123 | 498 | +37 (-62 to +95) | 33% | 14 | 0.0 |
| Earliest due date | 149 | 327 | -132 (-145 to -113) | 25% | 16 | 0.0 |
| CP-SAT, least total delay | 71 | 286 | -167 (-193 to -154) | 33% | 10 | 4.2 |
| CP-SAT, protect the worst order | 70 | 270 | -193 (-248 to -165) | 29% | 10 | 0.2 |
| Oracle (knows the future) | 73 | 296 | -167 (-187 to -117) | 25% | 8 | 4.8 |

## S6: 50 orders on 15 machines, M3 fails

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 159 | 211 |  | 16% | 0 | 0.0 |
| First in, first out | 11 | 93 | -127 (-143 to +111) | 59% | 118 | 0.0 |
| Shortest time first | 57 | 406 | +179 (+127 to +216) | 64% | 127 | 0.0 |
| Earliest due date | 3 | 34 | -181 (-204 to -150) | 73% | 126 | 0.0 |
| CP-SAT, least total delay | 1 | 19 | -196 (-211 to -181) | 80% | 74 | 4.1 |
| CP-SAT, protect the worst order | 1 | 13 | -206 (-216 to -186) | 78% | 32 | 4.1 |
| Oracle (knows the future) | 1 | 23 | -194 (-215 to -177) | 91% | 80 | 4.1 |

## S7: The M3 repair takes two to seven hours

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 225 | 281 |  | 17% | 0 | 0.0 |
| First in, first out | 77 | 243 | -28 (-71 to -0) | 33% | 12 | 0.0 |
| Shortest time first | 89 | 326 | +70 (-1 to +155) | 46% | 14 | 0.0 |
| Earliest due date | 102 | 202 | -80 (-103 to -61) | 25% | 13 | 0.0 |
| CP-SAT, least total delay | 56 | 178 | -94 (-128 to -31) | 29% | 8 | 4.3 |
| CP-SAT, protect the worst order | 58 | 159 | -118 (-147 to -103) | 29% | 10 | 0.8 |
| Oracle (knows the future) | 47 | 198 | -81 (-116 to -54) | 25% | 7 | 4.5 |

## S8: M6 fails, but M7 can assemble too

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 48 | 76 |  | 8% | 0 | 0.0 |
| First in, first out | 5 | 47 | -26 (-55 to -17) | 83% | 14 | 0.0 |
| Shortest time first | 3 | 32 | -36 (-64 to -6) | 92% | 16 | 0.0 |
| Earliest due date | 0 | 0 | -76 (-80 to -67) | 100% | 13 | 0.0 |
| CP-SAT, least total delay | 0 | 0 | -74 (-82 to -66) | 100% | 3 | 0.1 |
| CP-SAT, protect the worst order | 0 | 0 | -73 (-82 to -66) | 100% | 3 | 0.1 |
| Oracle (knows the future) | 0 | 0 | -76 (-82 to -67) | 100% | 3 | 0.1 |
