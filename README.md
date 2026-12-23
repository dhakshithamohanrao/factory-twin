# Factory digital twin with an AI planner

When a machine fails, a factory can wait for the repair or change its schedule. This project measures the difference. It has a simulated metal-parts factory, a digital twin that follows it live, and planners that compete to repair the schedule. A person approves the plan before it goes to the factory.

By **Dhakshitha Mohan Rao**. All parts work: the simulator, the optimizers, the live twin, the machine passports, the learned planner and the AI agent. The final test on 200 unseen order sets comes next.

![Machine 3 fails at 10:00. Waiting is compared with replanning](docs/gifs/m3-replan.gif)

*Machine 3 fails at 10:00 and needs four hours. Above, the factory waits. Below, the optimizer moves work to other machines. This is order set 1011, the most typical one: most orders are still late, but by much less.*

## Results so far

Machine 3 fails for four hours. Orders are due one hour after their planned finish. All values are medians over 20 order sets. Replanning cuts the average delay from 164 to 39 minutes, and the optimizer beats all four simple rules on 19 of 20 order sets.

<!-- S1 -->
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
<!-- /S1 -->

Every planner faces the same orders, failures, repairs and processing times. The change is compared with waiting on the same order set.

Median average delay per order in all scenarios, in minutes:

<!-- all -->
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

A small neural network learned to plan from three million decisions in simulated factories. It answers in about 10 milliseconds, while the optimizer takes four seconds. In the main scenario, all five trained versions beat the best simple rule (45 to 47 minutes against 53), but not the optimizer (39). When a repair takes twice as long as announced, "first in, first out" is still better.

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
| `uv run factory-twin bench` | Compares all planners. Takes about 40 minutes |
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
- The agent was tested with one language model, on cases by the same author.
