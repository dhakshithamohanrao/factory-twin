# 0003: Planning rules

**Status:** accepted, December 2026

| Topic | Rule | Reason |
|---|---|---|
| Goal of CP-SAT | Minutes late × priority, plus 0.05 per minute of total finishing time, plus 2 per step moved to another machine | A move should pay off by at least two minutes |
| Second goal | `cpsat-worst` adds 10 per minute of the latest order | Least total delay can leave one order very late |
| Freeze window | Steps that start in the next 15 minutes keep their machine and time, unless they wait for a failed machine | The shop floor is already preparing them. Applies to every planner |
| Starting point | The better of the old plan and the earliest-due-date rule | The optimizer can then never return something worse than both, by its own estimate |
| Time limit | 4 seconds on 8 threads | Keeps replanning under the 5-second target |
| First plan of a shift | Limited by the amount of search work, not by time | The due dates follow from it, so it must be the same on every run |
| Overdue repair | Expect it to take a quarter of the time so far longer, at least 15 minutes | Nobody has a better estimate until the technician gives one |
| When to replan | Failure, end of repair, rush order, overdue repair | Same moments for every planner |
| Checking | A separate validator checks every plan and shares no scheduling code with the planners | A mistake in the planner should not hide itself |

## What this means for the results

- The optimizer stops at the time limit, so its plans can differ slightly between computers. The simulator itself is exactly repeatable.
- The benchmark does not count the seconds a planner needs as lost production time.
- The oracle also has a time limit. It is a strong reference, not a proven best result.
- The seeds from 900000 are held out for the final benchmark, and are not used during development.
