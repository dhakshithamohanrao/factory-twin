# Benchmark results

Written by `factory-twin bench`. Do not edit.

## Median average delay per order (min)

| Scenario | Wait for repair | First in, first out | Shortest time first | Earliest due date | Least slack first | Learned policy | Learned policy, best of 100 tries | CP-SAT, least total delay | CP-SAT, protect the worst order | Robust CP-SAT | Oracle (knows the future) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S1: M3 fails for four hours | 164 | 53 | 78 | 70 | 53 | 45 | 43 | 39 | 43 | 39 | 37 |
| S2: M6 fails for two hours | 40 | 46 | 51 | 40 | 40 | 40 | 39 | 39 | 40 | 39 | 38 |
| S3: M3 and M5 fail together | 180 | 92 | 89 | 96 | 88 | 86 | 77 | 72 | 72 | 73 | 69 |
| S4: A rush order arrives at 10:00 | 15 | 20 | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| S5: The M3 repair takes twice as long as announced | 366 | 86 | 139 | 144 | 105 | 96 | 86 | 80 | 88 | 76 | 73 |
| S6: 50 orders on 15 machines, M3 fails | 162 | 56 | 60 | 4 | 1 | 1 | 1 | 2 | 1 | 5 | 1 |
| S7: The M3 repair takes two to seven hours | 225 | 66 | 93 | 99 | 76 | 69 | 60 | 56 | 64 | 54 | 53 |
| S8: M6 fails, but M7 can assemble too | 40 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| S9: The M3 repair takes eight hours, as announced | 366 | 86 | 143 | 147 | 102 | 85 | 83 | 74 | 82 | 74 | 73 |

## S1: M3 fails for four hours

Medians over 20 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 164 | 208 |  | 17% | 0 | 0.0 |
| First in, first out | 53 | 191 | -20 (-41 to -11) | 38% | 12 | 0.0 |
| Shortest time first | 78 | 290 | +80 (+65 to +97) | 50% | 12 | 0.0 |
| Earliest due date | 70 | 128 | -71 (-84 to -59) | 25% | 10 | 0.0 |
| Least slack first | 53 | 108 | -98 (-113 to -90) | 25% | 12 | 0.0 |
| Learned policy | 45 | 97 | -113 (-123 to -106) | 25% | 12 | 0.0 |
| Learned policy, best of 100 tries | 43 | 85 | -121 (-133 to -105) | 25% | 10 | 1.6 |
| CP-SAT, least total delay | 39 | 142 | -69 (-96 to +1) | 33% | 7 | 4.3 |
| CP-SAT, protect the worst order | 43 | 73 | -134 (-140 to -129) | 25% | 8 | 4.0 |
| Robust CP-SAT | 39 | 197 | -5 (-56 to +21) | 33% | 8 | 11.4 |
| Oracle (knows the future) | 37 | 170 | -26 (-79 to -2) | 33% | 6 | 4.3 |

## S2: M6 fails for two hours

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 40 | 69 |  | 17% | 0 | 0.0 |
| First in, first out | 46 | 107 | +31 (+4 to +58) | 25% | 6 | 0.0 |
| Shortest time first | 51 | 214 | +145 (+81 to +198) | 42% | 6 | 0.0 |
| Earliest due date | 40 | 69 | +0 (+0 to +0) | 17% | 6 | 0.0 |
| Least slack first | 40 | 69 | +0 (+0 to +0) | 17% | 6 | 0.0 |
| Learned policy | 40 | 74 | +0 (+0 to +52) | 17% | 6 | 0.0 |
| Learned policy, best of 100 tries | 39 | 117 | +46 (+19 to +52) | 17% | 4 | 0.6 |
| CP-SAT, least total delay | 39 | 118 | +46 (+22 to +105) | 21% | 0 | 0.3 |
| CP-SAT, protect the worst order | 40 | 69 | +0 (+0 to +0) | 21% | 0 | 0.1 |
| Robust CP-SAT | 39 | 118 | +46 (+22 to +62) | 25% | 0 | 8.3 |
| Oracle (knows the future) | 38 | 107 | +41 (+22 to +103) | 29% | 0 | 1.4 |

## S3: M3 and M5 fail together

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 180 | 210 |  | 0% | 0 | 0.0 |
| First in, first out | 92 | 261 | +69 (+30 to +106) | 17% | 12 | 0.0 |
| Shortest time first | 89 | 346 | +133 (+102 to +161) | 29% | 14 | 0.0 |
| Earliest due date | 96 | 153 | -48 (-72 to -36) | 8% | 15 | 0.0 |
| Least slack first | 88 | 131 | -76 (-92 to -46) | 4% | 15 | 0.0 |
| Learned policy | 86 | 133 | -79 (-97 to -61) | 4% | 12 | 0.0 |
| Learned policy, best of 100 tries | 77 | 135 | -78 (-95 to -66) | 4% | 10 | 0.8 |
| CP-SAT, least total delay | 72 | 236 | +24 (-12 to +46) | 17% | 8 | 4.4 |
| CP-SAT, protect the worst order | 72 | 106 | -104 (-119 to -93) | 8% | 8 | 4.2 |
| Robust CP-SAT | 73 | 235 | +17 (-12 to +59) | 17% | 9 | 11.5 |
| Oracle (knows the future) | 69 | 202 | +11 (-36 to +29) | 17% | 9 | 4.3 |

## S4: A rush order arrives at 10:00

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 15 | 194 |  | 92% | 0 | 0.0 |
| First in, first out | 20 | 201 | +13 (-25 to +32) | 73% | 10 | 0.0 |
| Shortest time first | 20 | 144 | -51 (-100 to -14) | 77% | 9 | 0.0 |
| Earliest due date | 0 | 0 | -194 (-201 to -181) | 100% | 10 | 0.0 |
| Least slack first | 0 | 2 | -189 (-198 to -162) | 96% | 9 | 0.0 |
| Learned policy | 0 | 0 | -194 (-205 to -171) | 96% | 11 | 0.0 |
| Learned policy, best of 100 tries | 0 | 0 | -194 (-205 to -181) | 100% | 5 | 0.8 |
| CP-SAT, least total delay | 0 | 0 | -191 (-205 to -178) | 100% | 0 | 0.1 |
| CP-SAT, protect the worst order | 0 | 0 | -191 (-205 to -179) | 100% | 0 | 0.1 |
| Robust CP-SAT | 0 | 0 | -191 (-205 to -181) | 100% | 0 | 0.1 |
| Oracle (knows the future) | 0 | 0 | -194 (-205 to -181) | 100% | 0 | 0.1 |

## S5: The M3 repair takes twice as long as announced

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 366 | 450 |  | 17% | 0 | 0.0 |
| First in, first out | 86 | 269 | -185 (-225 to -152) | 33% | 12 | 0.0 |
| Shortest time first | 139 | 488 | +32 (-10 to +52) | 46% | 14 | 0.0 |
| Earliest due date | 144 | 290 | -158 (-173 to -144) | 25% | 16 | 0.0 |
| Least slack first | 105 | 266 | -187 (-226 to -166) | 25% | 14 | 0.0 |
| Learned policy | 96 | 221 | -212 (-243 to -196) | 25% | 14 | 0.0 |
| Learned policy, best of 100 tries | 86 | 213 | -223 (-243 to -195) | 25% | 12 | 1.3 |
| CP-SAT, least total delay | 80 | 264 | -192 (-208 to -103) | 25% | 9 | 4.3 |
| CP-SAT, protect the worst order | 88 | 212 | -236 (-243 to -206) | 25% | 11 | 2.7 |
| Robust CP-SAT | 76 | 344 | -115 (-157 to -70) | 29% | 10 | 11.5 |
| Oracle (knows the future) | 73 | 345 | -95 (-196 to -65) | 33% | 9 | 5.0 |

## S6: 50 orders on 15 machines, M3 fails

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 162 | 215 |  | 16% | 0 | 0.0 |
| First in, first out | 56 | 363 | +137 (+120 to +173) | 64% | 128 | 0.0 |
| Shortest time first | 60 | 427 | +199 (+173 to +237) | 65% | 123 | 0.1 |
| Earliest due date | 4 | 32 | -181 (-201 to -168) | 66% | 124 | 0.0 |
| Least slack first | 1 | 14 | -198 (-223 to -178) | 89% | 123 | 0.0 |
| Learned policy | 1 | 22 | -196 (-209 to -176) | 88% | 124 | 0.2 |
| Learned policy, best of 100 tries | 1 | 13 | -202 (-220 to -188) | 94% | 120 | 14.0 |
| CP-SAT, least total delay | 2 | 19 | -192 (-217 to -175) | 72% | 74 | 4.2 |
| CP-SAT, protect the worst order | 1 | 10 | -203 (-224 to -187) | 79% | 55 | 4.2 |
| Robust CP-SAT | 5 | 38 | -179 (-197 to -164) | 67% | 126 | 22.6 |
| Oracle (knows the future) | 1 | 18 | -190 (-215 to -180) | 90% | 82 | 4.2 |

## S7: The M3 repair takes two to seven hours

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 225 | 286 |  | 17% | 0 | 0.0 |
| First in, first out | 66 | 217 | -67 (-89 to -9) | 42% | 12 | 0.0 |
| Shortest time first | 93 | 358 | +94 (+74 to +123) | 50% | 11 | 0.0 |
| Earliest due date | 99 | 186 | -87 (-98 to -52) | 25% | 14 | 0.0 |
| Least slack first | 76 | 161 | -103 (-128 to -83) | 25% | 12 | 0.0 |
| Learned policy | 69 | 142 | -135 (-154 to -97) | 25% | 11 | 0.0 |
| Learned policy, best of 100 tries | 60 | 150 | -120 (-151 to -69) | 25% | 10 | 1.5 |
| CP-SAT, least total delay | 56 | 205 | -59 (-107 to -22) | 29% | 8 | 4.6 |
| CP-SAT, protect the worst order | 64 | 137 | -139 (-158 to -78) | 25% | 8 | 2.3 |
| Robust CP-SAT | 54 | 204 | -50 (-105 to -13) | 25% | 9 | 11.4 |
| Oracle (knows the future) | 53 | 224 | -36 (-98 to -20) | 38% | 8 | 5.0 |

## S8: M6 fails, but M7 can assemble too

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 40 | 69 |  | 17% | 0 | 0.0 |
| First in, first out | 2 | 19 | -59 (-75 to -14) | 92% | 12 | 0.0 |
| Shortest time first | 2 | 26 | -43 (-54 to +11) | 92% | 12 | 0.0 |
| Earliest due date | 0 | 0 | -69 (-79 to -59) | 100% | 12 | 0.0 |
| Least slack first | 0 | 0 | -69 (-79 to -59) | 100% | 12 | 0.0 |
| Learned policy | 0 | 0 | -69 (-79 to -59) | 100% | 12 | 0.0 |
| Learned policy, best of 100 tries | 0 | 0 | -69 (-79 to -59) | 100% | 7 | 1.1 |
| CP-SAT, least total delay | 0 | 0 | -69 (-77 to -59) | 100% | 2 | 0.1 |
| CP-SAT, protect the worst order | 0 | 0 | -69 (-77 to -59) | 100% | 2 | 0.1 |
| Robust CP-SAT | 0 | 0 | -69 (-77 to -59) | 100% | 6 | 1.2 |
| Oracle (knows the future) | 0 | 0 | -69 (-79 to -59) | 100% | 2 | 0.1 |

## S9: The M3 repair takes eight hours, as announced

Medians over 10 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 366 | 450 |  | 17% | 0 | 0.0 |
| First in, first out | 86 | 250 | -201 (-220 to -181) | 33% | 13 | 0.0 |
| Shortest time first | 143 | 488 | +32 (-17 to +50) | 46% | 14 | 0.0 |
| Earliest due date | 147 | 282 | -157 (-184 to -148) | 25% | 15 | 0.0 |
| Least slack first | 102 | 216 | -235 (-261 to -213) | 25% | 12 | 0.0 |
| Learned policy | 85 | 189 | -261 (-270 to -237) | 25% | 10 | 0.1 |
| Learned policy, best of 100 tries | 83 | 200 | -245 (-269 to -220) | 25% | 10 | 1.7 |
| CP-SAT, least total delay | 74 | 338 | -100 (-174 to -80) | 25% | 10 | 4.7 |
| CP-SAT, protect the worst order | 82 | 189 | -261 (-270 to -243) | 25% | 8 | 0.9 |
| Robust CP-SAT | 74 | 332 | -111 (-162 to -74) | 25% | 10 | 11.8 |
| Oracle (knows the future) | 73 | 345 | -95 (-196 to -65) | 33% | 9 | 4.8 |
