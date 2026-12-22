# Factory digital twin with an AI planner

When a machine fails, a factory can wait for the repair or change its schedule. This project measures the difference. It has a simulated metal-parts factory, a digital twin that follows it live, and planners that compete to repair the schedule. A person approves the plan before it goes to the factory.

By **Dhakshitha Mohan Rao**. Work in progress: the simulator, the optimizer and the live twin work. Machine passports, robust planning, reinforcement learning and the AI agent come next.

![Machine 3 fails at 10:00. Waiting is compared with replanning](docs/gifs/m3-replan.gif)

*Machine 3 fails at 10:00 and needs four hours. Above, the factory waits. Below, the optimizer moves work to other machines. This is order set 1005, the most typical one: most orders are still late, but by much less.*

## Results so far

Machine 3 fails for four hours. Orders are due one hour after their planned finish. All values are medians over 20 order sets. Replanning cuts the average delay from 161 to 39 minutes, and the optimizer beats the best simple rule on every order set.

<!-- S1 -->
| Planner | Average delay (min) | Worst order (min) | Change in worst order, 95% CI | On time | Moved steps | Slowest replan (s) |
|---|---:|---:|---:|---:|---:|---:|
| Wait for repair | 161 | 208 |  | 17% | 0 | 0.0 |
| First in, first out | 56 | 205 | +11 (-36 to +31) | 42% | 12 | 0.0 |
| Shortest time first | 71 | 287 | +73 (+35 to +107) | 42% | 12 | 0.0 |
| Earliest due date | 74 | 132 | -73 (-85 to -64) | 25% | 12 | 0.0 |
| CP-SAT, least total delay | 39 | 129 | -81 (-94 to -37) | 33% | 7 | 4.3 |
| CP-SAT, protect the worst order | 40 | 75 | -130 (-138 to -119) | 25% | 5 | 0.4 |
| Oracle (knows the future) | 37 | 131 | -69 (-95 to -50) | 33% | 6 | 4.3 |
<!-- /S1 -->

Every planner faces the same orders, failures, repairs and processing times. The change is compared with waiting on the same order set.

Median average delay per order in all scenarios, in minutes:

<!-- all -->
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
<!-- /all -->

S1 uses 20 order sets, and the others use 10. These are development results. The final ones will use 200 order sets that are held out until then. [All results](experiments/results/dev/results.md) · [Planning rules](docs/decisions/0003-planning-rules.md)

## How it works

```mermaid
flowchart LR
    F["Factory emulator"] -- "events (MQTT)" --> S["State sync"]
    S --> T["Digital twin"]
    T --> P["Planners"]
    P --> V["Validator"]
    V --> W["100 what-if runs"]
    W --> D["Dashboard"]
    D -- "approved plan (MQTT)" --> F
    S --> DB[("PostgreSQL")]
```

- **The factory and the twin are separate programs.** The twin knows only what the events say. It handles repeated, late and lost messages.
- **The true repair time stays secret.** The twin sees the technician's estimate, and learns from past repairs how far to trust it.
- **Every plan is checked twice.** A separate validator rejects impossible plans, and the twin simulates the rest 100 times with different repair times.
- **Nothing reaches the factory without approval.**

There is no real plant behind this project. The physical side is emulated, and the data link works both ways as in a real digital twin.

![The dashboard after machine 3 has failed](docs/images/dashboard.png)

## Try it

With Docker:

```
docker compose up --build
```

Without Docker, you need [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/):

```
cd dashboard
npm ci
npm run build
cd ..
uv run factory-twin live
```

Then open http://localhost:8000 and break a machine. The clock runs at two factory minutes per second, and slows down while a decision is open.

Other commands:

| Command | What it does |
|---|---|
| `uv run factory-twin demo` | Draws the Machine 3 charts and animation |
| `uv run factory-twin bench` | Compares all planners. Takes about 15 minutes |
| `uv run factory-twin simulate --seed 104` | Runs one shift with random failures |
| `uv run pytest` | Runs the tests |

## Is the simulator right?

- With one machine and random arrivals, the average wait is within 5% of the M/M/1 queueing formula.
- Property tests check that no machine does two things at once, and that no order is lost.
- The same seed gives an identical event log.
- On small cases, the optimizer finds the same best cost as trying every possible plan.
- After more than 1,000 events with repeated, late and lost messages, the twin has the same state as the factory.

## Limits

- The setup time does not depend on the previous part.
- The benchmark does not count the seconds a planner needs as lost production time.
- The optimizer stops after four seconds, so its plans are good but not always proven best, and can differ slightly between computers.
- Failure and repair data are invented.
