# Final results

These numbers come from order sets that were not used before: 200 for the main scenario S1, and 50 for each of the other eight. The code and all settings were frozen in version 0.6.0 before the first of them ran. Nothing was changed afterwards.

**Short answer:** when Machine 3 fails for four hours, replanning cuts the median delay per order from 171 to 41 minutes. The optimizer beats waiting on all 200 order sets, and all four simple rules on 196 of them. Even a planner that knows the future gets no lower than 38 minutes.

![Median delay of all planners in S1](images/results.png)

The black lines show 95% confidence intervals of the median.

## The main scenario

<!-- S1 -->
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
<!-- /S1 -->

## All scenarios

Median average delay per order, in minutes:

<!-- all -->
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
<!-- /all -->

## Are the smart planners worth it?

The table compares them with the simple rule that is best in each scenario. This is a hard comparison, because nobody knows in advance which rule that will be. Negative numbers mean less delay than the rule. "Better" and "worse" count order sets.

<!-- rules -->
| Scenario | Best rule | Learned policy | Learned policy, best of 100 tries | CP-SAT, least total delay | Robust CP-SAT |
|---|---|---:|---:|---:|---:|
| S1: M3 fails for four hours | Least slack first | -4.5 min (119 better, 23 worse) | -9.3 min (169 better, 19 worse) | -12.1 min (196 better, 4 worse) | -10.2 min (177 better, 22 worse) |
| S2: M6 fails for two hours | Earliest due date | +0.0 min (7 better, 7 worse) | -1.0 min (40 better, 5 worse) | -1.3 min (38 better, 9 worse) | -1.4 min (41 better, 5 worse) |
| S3: M3 and M5 fail together | Least slack first | -0.6 min (28 better, 20 worse) | -7.1 min (44 better, 5 worse) | -13.2 min (48 better, 2 worse) | -9.5 min (44 better, 6 worse) |
| S4: A rush order arrives at 10:00 | Least slack first | +0.0 min (10 better, 10 worse) | +0.0 min (12 better, 8 worse) | +0.0 min (16 better, 18 worse) | +0.0 min (16 better, 17 worse) |
| S5: The M3 repair takes twice as long as announced | First in, first out | +1.9 min (23 better, 27 worse) | -4.7 min (33 better, 17 worse) | -9.3 min (42 better, 8 worse) | -14.9 min (48 better, 2 worse) |
| S6: 50 orders on 15 machines, M3 fails | Least slack first | +0.3 min (20 better, 28 worse) | -0.4 min (33 better, 14 worse) | +0.4 min (18 better, 30 worse) | +5.2 min (3 better, 47 worse) |
| S7: The M3 repair takes two to seven hours | Least slack first | -7.4 min (33 better, 6 worse) | -10.6 min (42 better, 4 worse) | -13.6 min (44 better, 3 worse) | -15.3 min (43 better, 7 worse) |
| S8: M6 fails, but M7 can assemble too | Earliest due date | +0.0 min (0 better, 3 worse) | +0.0 min (0 better, 3 worse) | +0.0 min (0 better, 7 worse) | +0.0 min (0 better, 5 worse) |
| S9: The M3 repair takes eight hours, as announced | First in, first out | -4.6 min (33 better, 17 worse) | -7.0 min (41 better, 9 worse) | -14.3 min (49 better, 1 worse) | -13.6 min (48 better, 2 worse) |
<!-- /rules -->

- **The optimizer** is clearly better in S1, S3, S5, S7 and S9, where Machine 3 is down for hours. In S2 it saves about one minute.
- **The learned planner** beats the best rule in S1, S7 and S9, and is about even in S3 and S5. With 100 tries, it is ahead in all five. It never matches the optimizer in these scenarios, but it answers in about 10 milliseconds.
- **The robust optimizer** pays off when a repair takes twice as long as announced (S5): it beats the basic optimizer on 41 of 50 order sets, by a median of 3 minutes. In S1 and S3 it is about 2 minutes worse, and in S7 and S9 there is no difference.
- **A simple rule is enough** when little is at stake. In S4 and S8, every planner that looks at due dates avoids nearly all delays.
- **In the larger factory (S6), "least slack first" is as good as the optimizer,** and the robust optimizer is about 5 minutes worse. Four seconds, or about 17 for the robust one, are too short for 50 orders.

## When the optimizer loses

<!-- failed -->
In 4 of 200 order sets of S1, at least one of the four simple rules beats the optimizer. The largest gaps:

| Order set | Optimizer (min) | Best rule on this set (min) | Rule | Oracle (min) |
|---|---:|---:|---|---:|
| 900199 | 32 | 29 | Least slack first | 24 |
| 900112 | 39 | 37 | Least slack first | 35 |
| 900034 | 55 | 53 | Least slack first | 49 |
| 900018 | 57 | 57 | Least slack first | 51 |
<!-- /failed -->

The gaps are small, at most three minutes. Two reasons are likely: the search stops after four seconds, and the optimizer plans with average processing times, while the real ones vary.

A larger weakness is the single worst order. The basic optimizer minimizes the total delay and accepts that one order is very late: 172 minutes in S1. "Protect the worst order" brings that down to 81, for about 2 more minutes on average. Which one is right is a business decision, so the dashboard shows both numbers.

## Limits

- **Everything is simulated.** Orders, failures and repair times are invented. The numbers show how the planners compare in this factory, and not what a real factory would save.
- **One factory layout** with six machines, plus one with 15 machines (S6). The learned planner was trained for the first one only.
- **Time to plan is not counted as lost time.** The robust optimizer needs up to 17 seconds, and the simple rules need almost none.
- **The optimizers have a time limit of four seconds,** so repeated runs can differ slightly. Orders, due dates and failures are identical every time.
- **Setup times** do not depend on the previous part.
- **The agent** has its own [report](agent-eval.md). It is not part of this comparison, because it uses the same optimizers.

## Repeat it

`make bench` runs everything again and writes all tables and the chart. It takes about three hours. `uv run factory-twin results` only writes them again from the [saved data](../experiments/results/final/runs.csv).
