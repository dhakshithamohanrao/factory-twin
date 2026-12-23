# Benchmark results

Written by `factory-twin bench`. Do not edit.

## Median average delay per order (min)

| Scenario | Wait for repair | First in, first out | Shortest time first | Earliest due date | Least slack first | Learned policy | Learned policy, best of 100 tries | CP-SAT, least total delay | CP-SAT, protect the worst order | Robust CP-SAT | Oracle (knows the future) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S1: M3 fails for four hours | 171 | 62 | 81 | 76 | 55 | 47 | 43 | 41 | 43 | 42 | 38 |
| S2: M6 fails for two hours | 43 | 51 | 61 | 43 | 43 | 43 | 42 | 42 | 43 | 42 | 42 |
| S3: M3 and M5 fail together | 183 | 96 | 96 | 99 | 78 | 81 | 72 | 70 | 73 | 72 | 65 |
| S4: A rush order arrives at 10:00 | 15 | 27 | 21 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| S5: The M3 repair takes twice as long as announced | 373 | 99 | 156 | 160 | 110 | 95 | 90 | 83 | 90 | 82 | 78 |
| S6: 50 orders on 15 machines, M3 fails | 165 | 57 | 65 | 6 | 1 | 2 | 1 | 2 | 2 | 8 | 1 |
| S7: The M3 repair takes two to seven hours | 189 | 61 | 94 | 83 | 60 | 51 | 50 | 47 | 49 | 45 | 41 |
| S8: M6 fails, but M7 can assemble too | 43 | 4 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| S9: The M3 repair takes eight hours, as announced | 373 | 94 | 156 | 164 | 104 | 89 | 88 | 79 | 88 | 79 | 78 |

## S1: M3 fails for four hours

Medians over 200 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 171 | 216 |  | 17% | 0 | 0.1 |
| First in, first out | 62 | 197 | -23 (-32 to -15) | 33% | 11 | 0.0 |
| Shortest time first | 81 | 300 | +85 (+67 to +101) | 42% | 12 | 0.0 |
| Earliest due date | 76 | 136 | -77 (-81 to -74) | 25% | 13 | 0.1 |
| Least slack first | 55 | 108 | -104 (-107 to -102) | 25% | 13 | 0.1 |
| Learned policy | 47 | 95 | -115 (-121 to -112) | 25% | 12 | 0.0 |
| Learned policy, best of 100 tries | 43 | 99 | -113 (-119 to -110) | 25% | 10 | 1.5 |
| CP-SAT, least total delay | 41 | 172 | -44 (-50 to -33) | 33% | 8 | 4.4 |
| CP-SAT, protect the worst order | 43 | 81 | -130 (-134 to -128) | 25% | 7 | 3.9 |
| Robust CP-SAT | 42 | 184 | -29 (-41 to -18) | 33% | 8 | 11.5 |
| Oracle (knows the future) | 38 | 169 | -45 (-53 to -36) | 33% | 8 | 4.4 |

## S2: M6 fails for two hours

Medians over 50 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 43 | 73 |  | 8% | 0 | 0.0 |
| First in, first out | 51 | 122 | +48 (+39 to +59) | 25% | 7 | 0.0 |
| Shortest time first | 61 | 241 | +171 (+154 to +195) | 42% | 8 | 0.0 |
| Earliest due date | 43 | 73 | +0 (+0 to +0) | 8% | 5 | 0.0 |
| Least slack first | 43 | 73 | +0 (+0 to +0) | 8% | 6 | 0.0 |
| Learned policy | 43 | 76 | +0 (+0 to +0) | 8% | 5 | 0.0 |
| Learned policy, best of 100 tries | 42 | 105 | +38 (+25 to +48) | 17% | 3 | 1.1 |
| CP-SAT, least total delay | 42 | 134 | +67 (+50 to +85) | 17% | 0 | 1.0 |
| CP-SAT, protect the worst order | 43 | 73 | +0 (+0 to +0) | 8% | 0 | 0.1 |
| Robust CP-SAT | 42 | 135 | +68 (+50 to +85) | 17% | 0 | 9.0 |
| Oracle (knows the future) | 42 | 145 | +72 (+54 to +98) | 21% | 0 | 1.8 |

## S3: M3 and M5 fail together

Medians over 50 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 183 | 217 |  | 0% | 0 | 0.0 |
| First in, first out | 96 | 313 | +97 (+79 to +114) | 25% | 12 | 0.1 |
| Shortest time first | 96 | 306 | +93 (+69 to +116) | 33% | 12 | 0.0 |
| Earliest due date | 99 | 161 | -55 (-58 to -52) | 8% | 15 | 0.0 |
| Least slack first | 78 | 130 | -85 (-92 to -75) | 8% | 13 | 0.0 |
| Learned policy | 81 | 125 | -91 (-98 to -79) | 8% | 12 | 0.1 |
| Learned policy, best of 100 tries | 72 | 124 | -89 (-94 to -83) | 8% | 10 | 1.7 |
| CP-SAT, least total delay | 70 | 205 | -18 (-30 to +3) | 17% | 9 | 4.4 |
| CP-SAT, protect the worst order | 73 | 105 | -111 (-114 to -105) | 8% | 8 | 4.2 |
| Robust CP-SAT | 72 | 210 | -1 (-18 to +16) | 17% | 10 | 11.5 |
| Oracle (knows the future) | 65 | 205 | -12 (-22 to +15) | 17% | 9 | 4.6 |

## S4: A rush order arrives at 10:00

Medians over 50 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 15 | 196 |  | 92% | 0 | 0.0 |
| First in, first out | 27 | 201 | +3 (-3 to +12) | 77% | 9 | 0.0 |
| Shortest time first | 21 | 135 | -59 (-70 to -42) | 77% | 10 | 0.0 |
| Earliest due date | 0 | 1 | -189 (-201 to -184) | 96% | 10 | 0.0 |
| Least slack first | 0 | 0 | -191 (-201 to -184) | 100% | 10 | 0.0 |
| Learned policy | 0 | 1 | -192 (-203 to -184) | 92% | 10 | 0.0 |
| Learned policy, best of 100 tries | 0 | 0 | -194 (-203 to -185) | 100% | 6 | 1.5 |
| CP-SAT, least total delay | 0 | 1 | -190 (-202 to -183) | 92% | 0 | 0.1 |
| CP-SAT, protect the worst order | 0 | 1 | -190 (-202 to -183) | 92% | 0 | 0.1 |
| Robust CP-SAT | 0 | 0 | -190 (-202 to -184) | 92% | 0 | 0.1 |
| Oracle (knows the future) | 0 | 0 | -196 (-206 to -190) | 100% | 0 | 0.1 |

## S5: The M3 repair takes twice as long as announced

Medians over 50 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 373 | 457 |  | 17% | 0 | 0.0 |
| First in, first out | 99 | 295 | -157 (-180 to -149) | 33% | 12 | 0.0 |
| Shortest time first | 156 | 455 | +0 (-21 to +26) | 42% | 14 | 0.0 |
| Earliest due date | 160 | 316 | -141 (-147 to -131) | 25% | 14 | 0.0 |
| Least slack first | 110 | 261 | -195 (-208 to -191) | 25% | 14 | 0.0 |
| Learned policy | 95 | 232 | -228 (-237 to -218) | 25% | 12 | 0.0 |
| Learned policy, best of 100 tries | 90 | 224 | -228 (-246 to -216) | 25% | 11 | 1.5 |
| CP-SAT, least total delay | 83 | 297 | -147 (-182 to -124) | 25% | 10 | 4.3 |
| CP-SAT, protect the worst order | 90 | 226 | -230 (-244 to -216) | 25% | 10 | 1.3 |
| Robust CP-SAT | 82 | 320 | -143 (-154 to -119) | 25% | 10 | 11.5 |
| Oracle (knows the future) | 78 | 311 | -142 (-160 to -114) | 33% | 9 | 4.8 |

## S6: 50 orders on 15 machines, M3 fails

Medians over 50 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 165 | 220 |  | 16% | 0 | 0.2 |
| First in, first out | 57 | 363 | +149 (+123 to +159) | 65% | 125 | 0.2 |
| Shortest time first | 65 | 427 | +209 (+195 to +231) | 64% | 126 | 0.2 |
| Earliest due date | 6 | 45 | -175 (-180 to -172) | 66% | 128 | 0.1 |
| Least slack first | 1 | 24 | -196 (-206 to -188) | 83% | 126 | 0.1 |
| Learned policy | 2 | 28 | -194 (-199 to -188) | 78% | 126 | 0.4 |
| Learned policy, best of 100 tries | 1 | 17 | -204 (-211 to -201) | 88% | 122 | 17.7 |
| CP-SAT, least total delay | 2 | 24 | -197 (-201 to -192) | 74% | 68 | 4.1 |
| CP-SAT, protect the worst order | 2 | 17 | -203 (-208 to -197) | 71% | 24 | 4.2 |
| Robust CP-SAT | 8 | 47 | -177 (-182 to -168) | 58% | 124 | 17.1 |
| Oracle (knows the future) | 1 | 19 | -200 (-204 to -192) | 92% | 72 | 4.3 |

## S7: The M3 repair takes two to seven hours

Medians over 50 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 189 | 227 |  | 17% | 0 | 0.0 |
| First in, first out | 61 | 216 | -18 (-52 to +11) | 33% | 11 | 0.0 |
| Shortest time first | 94 | 336 | +96 (+58 to +116) | 50% | 13 | 0.1 |
| Earliest due date | 83 | 145 | -75 (-92 to -52) | 25% | 14 | 0.0 |
| Least slack first | 60 | 136 | -101 (-119 to -79) | 25% | 12 | 0.0 |
| Learned policy | 51 | 114 | -118 (-140 to -82) | 25% | 12 | 0.0 |
| Learned policy, best of 100 tries | 50 | 129 | -108 (-130 to -72) | 25% | 12 | 1.6 |
| CP-SAT, least total delay | 47 | 180 | -53 (-69 to -30) | 33% | 9 | 4.3 |
| CP-SAT, protect the worst order | 49 | 104 | -119 (-136 to -94) | 25% | 8 | 1.1 |
| Robust CP-SAT | 45 | 186 | -44 (-73 to -23) | 33% | 10 | 11.5 |
| Oracle (knows the future) | 41 | 186 | -59 (-80 to -39) | 33% | 8 | 4.5 |

## S8: M6 fails, but M7 can assemble too

Medians over 50 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 43 | 73 |  | 8% | 0 | 0.0 |
| First in, first out | 4 | 33 | -37 (-58 to -20) | 83% | 13 | 0.0 |
| Shortest time first | 4 | 47 | -21 (-40 to +1) | 92% | 14 | 0.0 |
| Earliest due date | 0 | 0 | -73 (-78 to -68) | 100% | 12 | 0.0 |
| Least slack first | 0 | 0 | -73 (-78 to -67) | 100% | 12 | 0.0 |
| Learned policy | 0 | 0 | -73 (-78 to -67) | 100% | 12 | 0.1 |
| Learned policy, best of 100 tries | 0 | 0 | -73 (-78 to -68) | 100% | 8 | 1.1 |
| CP-SAT, least total delay | 0 | 0 | -73 (-78 to -67) | 100% | 3 | 0.1 |
| CP-SAT, protect the worst order | 0 | 0 | -73 (-78 to -67) | 100% | 3 | 0.1 |
| Robust CP-SAT | 0 | 0 | -73 (-77 to -67) | 100% | 6 | 1.6 |
| Oracle (knows the future) | 0 | 0 | -73 (-78 to -68) | 100% | 3 | 0.1 |

## S9: The M3 repair takes eight hours, as announced

Medians over 50 order sets.

| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 373 | 457 |  | 17% | 0 | 0.0 |
| First in, first out | 94 | 298 | -161 (-183 to -150) | 33% | 12 | 0.0 |
| Shortest time first | 156 | 459 | +3 (-13 to +22) | 42% | 14 | 0.0 |
| Earliest due date | 164 | 298 | -160 (-167 to -152) | 25% | 14 | 0.1 |
| Least slack first | 104 | 224 | -232 (-240 to -225) | 25% | 13 | 0.0 |
| Learned policy | 89 | 199 | -254 (-261 to -249) | 25% | 12 | 0.0 |
| Learned policy, best of 100 tries | 88 | 203 | -253 (-260 to -243) | 25% | 11 | 1.6 |
| CP-SAT, least total delay | 79 | 307 | -143 (-155 to -123) | 25% | 9 | 4.8 |
| CP-SAT, protect the worst order | 88 | 194 | -261 (-265 to -255) | 25% | 9 | 1.9 |
| Robust CP-SAT | 79 | 321 | -140 (-156 to -123) | 29% | 10 | 11.8 |
| Oracle (knows the future) | 78 | 311 | -142 (-160 to -114) | 33% | 9 | 4.9 |
