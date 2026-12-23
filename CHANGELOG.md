# Changelog

## v1.0.0

- Final test on 600 new shifts with frozen code. When Machine 3 fails for four hours, replanning cuts the median delay per order from 171 to 41 minutes. The optimizer beats all four simple rules on 196 of 200 order sets.
- `docs/results.md` with all results, limits and failed cases.
- `make bench` repeats the final test and writes all tables and the chart.
- 90-second video of the Machine 3 scenario, and a short German README.
- Not done from the original plan: a hosted demo on Azure, and a test in which a newcomer starts the demo from the README.

## v0.6.0

- Agent that reads requests in English and German, plans under these wishes and waits for approval. It uses a free model on the same computer and needs no API key.
- Request box in the dashboard. It shows how a request was understood and how likely each important order is on time.
- 80 test cases with 20 attacks, and a report that includes what went wrong.
- Orders have customers.
- `scripts/record_agent.py` records the agent animation.

## v0.5.0

- Learned planner, trained with reinforcement learning on five seeds. It beats the best simple rule in the main scenario, but not the optimizer.
- `factory-twin train` trains it again and continues after a crash. The trained policies are included and need no PyTorch.
- New scenario S9 with an eight-hour repair, longer than any announced in the training.
- Model card, learning curves and a report that includes what did not work.

## v0.4.0

- Machine passports as Asset Administration Shells replace the machine list. They pass the official compliance check.
- Robust optimizer that plans for seven repair times at once, and a study of when it pays off.
- Passport view and the robust plan in the dashboard.
- "Least slack first" as a fourth simple rule.
- Benchmark shifts are now exactly repeatable. Before, the due dates changed slightly from run to run, so the numbers differ from v0.3.0.
- The benchmark can continue after an interruption.

## v0.3.0

- Factory and twin as separate services, connected over MQTT.
- The twin handles repeated, late and lost messages.
- Repair times learned from past failures, and 100 what-if runs per plan.
- Dashboard with live schedule, plan comparison and approval.
- Docker setup, checked end to end in CI.

## v0.2.0

- CP-SAT replanning with a freeze window, and two goals: least total delay, or protect the worst order.
- Waiting and three dispatching rules as baselines, and an oracle as reference.
- Scenarios S1 to S8, plan validator and benchmark.
- Optimizer checked against brute force on small cases.

## v0.1.0

- Factory simulator with setup times, Weibull failures and lognormal repairs.
- Separate random streams, so every planner faces the same failures.
- Event log, results per run and Gantt chart.
- Checks against queueing theory, and property tests.

## v0.0.1

- Project skeleton, checks and CI.
