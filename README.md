# Factory digital twin with an AI planner

A small simulated metal-parts factory, a digital twin that follows it from its events, and planners that repair the schedule when a machine fails.

By **Dhakshitha Mohan Rao**. Work in progress.

![One shift in which machine 3 fails at 10:36](docs/images/first-gantt.png)

*One simulated shift. M3 fails at 10:36, nobody replans, and eight of 12 orders finish late.*

## Is the simulator right?

- With one machine and random arrivals, the average wait is within 5% of the M/M/1 queueing formula.
- Property tests check that no machine does two things at once, and that no order is lost.
- The same seed gives an identical event log.
- Replaying the log gives the twin the same state as the factory.

The physical factory is emulated. There is no real plant behind this project.

## Try it

You need [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run factory-twin simulate --seed 104
uv run pytest
```
