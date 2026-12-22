# Changelog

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
