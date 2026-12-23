# Model card: learned dispatching policy

| | |
|---|---|
| **What it is** | Five small neural networks (one per random seed) that choose the next job for a free machine |
| **Files** | `src/factory_twin/rl/policies/policy-0.npz` to `policy-4.npz`, about 37 kB each |
| **Which one is used** | The one with the median score of the five on the validation situations, not the best one |
| **Method** | PPO with action masks (sb3-contrib), three million decisions per seed |
| **Training data** | 1,500 simulated situations per level, minus 100 for validation. No real factory data and no personal data |
| **Input and output** | 117 numbers about the waiting orders and the factory. The output is one of up to 12 orders, or "wait" |

## Intended use

Comparing learned planning with rules and optimizers in this simulated factory. It can propose plans in the twin, and a person approves them.

## Not intended for

Real factories without new training and testing. Decisions without the plan checker and without a person.

## Performance

| Average delay per order (min) | Best rule | Learned | Learned, best of 100 tries | CP-SAT | Learned beats the best rule |
|---|---:|---:|---:|---:|---:|
| S1: M3 fails for four hours | 52.6 | 45.5 | 43.5 | 39.1 | 18 of 20 |
| S3: two machines fail together | 87.8 | 85.6 | 77.4 | 71.5 | 5 of 10 |
| S5: the repair takes twice as long as announced | 85.9 | 96.0 | 85.9 | 80.3 | 2 of 10 |
| S7: the repair takes two to seven hours | 65.6 | 68.9 | 60.1 | 56.5 | 7 of 10 |
| S9: the repair takes eight hours, as announced | 85.6 | 84.9 | 83.4 | 73.6 | 6 of 10 |

Medians over 20 order sets for S1 and 10 for the others. The five seeds reach between 45 and 47 minutes in S1. [How it was trained and tested](rl.md)

## Known weaknesses

- It trusts the announced repair time. If a repair takes twice as long, "first in, first out" is better.
- CP-SAT finds better plans in the small factory in every scenario with a long repair.
- It chooses among at most 12 waiting orders at a time.
- It was trained for one factory with six machines.

## How it is kept safe

- Impossible choices are masked, and every plan goes through the same independent checker as the plans of the optimizer.
- The policy never sees the true repair time, in training or in use.
- Training, validation and benchmark use different random seeds.
