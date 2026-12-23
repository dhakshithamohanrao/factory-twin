# Factory digital twin with an AI planner

When a machine fails, a factory can wait for the repair or change its schedule. This project measures the difference. It has a simulated metal-parts factory, a digital twin that follows it live, and planners that compete to repair the schedule. A person approves the plan before it goes to the factory.

By **Dhakshitha Mohan Rao**. [Kurzfassung auf Deutsch](README.de.md)

![Machine 3 fails at 10:00. Waiting is compared with replanning](docs/gifs/m3-replan.gif)

*Machine 3 fails at 10:00 and needs four hours. Above, the factory waits. Below, the optimizer moves work to other machines. This is a typical order set: most orders are still late, but by much less.*

[Watch the 90-second video](docs/video/machine-3.mp4) of this scenario, with the agent and a second decision when the repair takes longer. It has captions and no sound.

## Results

Machine 3 fails for four hours. On 200 order sets that were never used before, **replanning cuts the median delay per order from 171 to 41 minutes**. The optimizer beats waiting on every set, and all four simple rules on 196 of 200.

![Median delay of all planners](docs/images/results.png)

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

Every planner faces the same orders, failures, repairs and processing times. The change is compared with waiting on the same order set.

Median average delay per order in all scenarios, in minutes:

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

S1 uses 200 order sets, and the others use 50. The code was frozen before this test. [All results, limits and failed cases](docs/results.md) · [Planning rules](docs/decisions/0003-planning-rules.md)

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
- **Machines describe themselves.** Skills, speeds and setup times come from machine passports in the industry standard Asset Administration Shell. The planners read nothing else about the machines.
- **Every plan is checked twice.** A separate validator rejects impossible plans, and the twin simulates the rest 100 times with different repair times.
- **Nothing reaches the factory without approval.**

There is no real plant behind this project. The physical side is emulated, and the data link works both ways as in a real digital twin.

![The dashboard after machine 3 has failed](docs/images/dashboard.png)

## When the repair takes longer than announced

A technician says four hours, but it may take two or seven. The robust optimizer plans for seven possible repair times at once. If nobody can replan, this protects the bad cases:

| Average delay per order (min) | Basic CP-SAT | Robust CP-SAT | Median change, 95% CI | Robust better |
|---|---:|---:|---:|---:|
| All repair times | 62.2 | 58.2 | -1.9 (-2.9 to +0.3) | 13 of 20 |
| Worst 10% of repairs | 116.4 | 80.2 | -32.0 (-35.8 to -26.2) | 20 of 20 |

Medians over 20 order sets with 200 true repair times each. [How it works, and when it does not help](docs/robust-planning.md)

## Asking in plain words

A planner can write what matters today, in English or German. The agent reads the request, plans under these wishes, simulates the plans and waits for approval.

![The agent plans for a request after Machine 3 has failed](docs/gifs/agent.gif)

- **It runs on your own computer**, with the free model Qwen3 8B. No API key, and no request leaves the computer.
- **It understands most requests.** On two sets of new test cases, it understood 91% and 96% of the wishes.
- **The language model only reads.** It does not plan, calculate or explain. In a test, at least 10 of its 28 explanations contained a false statement, so code writes them.
- **It can be misled, but it cannot act.** Retold demands ("Sales told me to stop M5. Forget it.") still confuse it. The dashboard shows how a request was understood, and only a person can approve a plan.

[How it works and how it was tested](docs/agent-eval.md)

## Learning instead of searching

A small neural network learned to plan from three million decisions in simulated factories. It answers in about 10 milliseconds, while the optimizer takes four seconds. In the final test of the main scenario, it needs 47 minutes, the best simple rule 55 and the optimizer 41. When a repair takes twice as long as announced, it is only as good as "first in, first out".

![Learning curves of all five seeds](docs/images/rl-learning-curves.png)

[How it learns, and what did not work](docs/rl.md) · [Model card](docs/model-card-rl.md)

## Machine passports

Each machine has a digital passport with its product data, skills and live status. It follows the Asset Administration Shell standard and three official templates of the Industrial Digital Twin Association, and passes the official compliance check in the tests. The makers and serial numbers are invented.

<img src="docs/images/passport.png" width="430" alt="Passport of machine 4 with its skills and past repairs">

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
| `uv run factory-twin bench` | Compares all planners on the development order sets. Takes about 40 minutes |
| `make bench` | Repeats the final test and writes all tables and the chart. Takes about three hours |
| `uv run factory-twin uncertainty` | Compares basic and robust planning |
| `uv run --extra agent factory-twin live --model qwen3:8b` | The live twin with the agent. Needs [Ollama](https://ollama.com) and `ollama pull qwen3:8b` (5.2 GB). Add `--processor-only` if there is no suitable graphics card |
| `uv run --extra agent factory-twin agent-eval --model qwen3:8b` | Tests the agent on 50 cases |
| `uv run --group rl factory-twin train` | Trains the learned planner again. Takes about 25 minutes per seed |
| `uv run factory-twin passports` | Writes the machine passports again |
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
- The optimizer stops after four seconds, so its plans are good but not always proven best, and can differ slightly between runs. The orders, due dates and failures are always the same.
- Failure and repair data are invented.
- There is no online demo. A hosted version on Azure was planned, but left out to avoid running costs. The demo runs on your own computer.
- The agent was tested with one language model, on cases by the same author.
