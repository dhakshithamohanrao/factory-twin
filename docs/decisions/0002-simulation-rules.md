# 0002: Simulation rules

**Status:** accepted, December 2026

The blueprint leaves some details open. These are the choices made, and why.

| Topic | Rule | Reason |
|---|---|---|
| Speed | A time factor per machine *and* skill. M2 cuts at 1.25, M4 mills at 1.25 and drills at 1.0 | M4 is slower than M3 at milling, but nothing says it is slower at drilling |
| Setup | A fixed setup before every step, 5 minutes on the reference machines | Keeps the plan model small. Setup that depends on the previous part is not modelled |
| Following a plan | A machine works through its sequence in order, and starts each step as soon as it can | Planned start times are only a forecast when repairs are uncertain |
| Interrupted work | The step and its setup restart from zero. `resume_interrupted: true` keeps the processing already done | Blueprint default |
| Failures | Drawn in calendar time, before the run starts | The plan cannot change when machines fail, so every planner has the same bad luck |
| Processing noise | One random factor per step, whichever machine does it | Same reason |
| Due dates | Planned finish in the first plan plus a fixed slack | Same as the first check in the blueprint |
