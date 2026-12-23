# Robust planning

A technician says the repair takes four hours. It may take two, or seven. The basic optimizer trusts the four hours. The robust optimizer plans for a range of repair times at once.

![Average delay for repair times from two to seven hours](images/robust-planning.png)

The chart shows the price and the gain. When the repair is quick, the robust plan is about 20 minutes worse per order. When it takes seven hours, the robust plan is about 45 minutes better.

## How it works

1. **Range of repair times.** Past repairs of a machine show how far the announced time is usually off. Without any history, the planner assumes a typical error of about 40%. It picks seven equally likely repair times from this range. If the machine is already down for a while, shorter times are ruled out.
2. **One plan for all of them.** The machine and the sequence of every step are decided once, because the shop floor needs one plan. Only the start times differ for each repair time.
3. **Average plus worst case.** The goal is the average delay over all seven times, plus half of the average in the worst 10% (known as conditional value at risk, or CVaR).
4. **Never worse by its own measure.** The search starts from the best of the basic plan and two plans made by a rule. It returns something else only if that is better on this goal.

On small cases, the tests try every possible plan and confirm that the optimizer finds the best one.

## Does it pay off if nobody replans?

Both optimizers plan once, when Machine 3 fails. Each plan then meets the same 200 true repair times between two and seven hours. This is repeated for 20 order sets, and the table shows medians.

| Average delay per order (min) | Basic CP-SAT | Robust CP-SAT | Median change, 95% CI | Robust better |
|---|---:|---:|---:|---:|
| All repair times | 62.2 | 58.2 | -1.9 (-2.9 to +0.3) | 13 of 20 |
| Worst 10% of repairs | 116.4 | 80.2 | -32.0 (-35.8 to -26.2) | 20 of 20 |

The robust plan is much better in the bad cases, and no worse on average.

## Does it still pay off with replanning?

The benchmark is different: every planner may replan when the repair ends or runs late. The table shows the median over all order sets of the average delay per order, in minutes.

| Scenario | Basic CP-SAT | Robust CP-SAT | Median change on the same order set | Robust better |
|---|---:|---:|---:|---:|
| S1: the repair takes four hours, as announced | 39.1 | 39.4 | +0.1 | 6 of 20 |
| S3: two machines fail together | 71.5 | 72.9 | +2.4 | 1 of 10 |
| S5: the repair takes twice as long as announced | 80.3 | 75.6 | -2.8 | 8 of 10 |
| S7: the repair takes two to seven hours | 56.5 | 54.5 | +1.0 | 4 of 10 |

The [final test](results.md) on 50 new order sets confirms it: robust planning wins in S5 (41 of 50 sets, 3 minutes), loses about 2 minutes in S3, and makes no difference in S7.

So replanning removes most of the advantage. The robust plan still helps when the repair takes much longer than announced (S5). In the other scenarios, the two are close, and with two broken machines the robust plan is slightly worse.

## When to use which

- **Robust:** if replanning is hard, for example because material and people are already assigned, or if a very late order is expensive.
- **Basic:** if the plan can change at any time, or if the repair time is well known.

The dashboard shows both, each with its usual and its bad outcome, and a person decides.

## Limits

- The true repair times in the study are spread evenly between two and seven hours. The planner assumes a different shape, so it does not know the true distribution, but it was also not tested on real repair records.
- The robust optimizer needs about 11 seconds on 8 threads, and up to 23 in the factory with 15 machines. The basic one needs about 4.
- Processing times vary by about 10% in the tests, but the optimizer does not plan for that.
- If two machines are down, the planner combines their repair times in seven fixed pairs instead of all combinations.

Repeat the study with `uv run factory-twin uncertainty`.
