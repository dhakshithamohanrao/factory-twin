# Reinforcement learning

Can a small neural network learn to plan, instead of searching for a plan every time? It answers in about 10 milliseconds, while the optimizer needs about four seconds. This page tells what worked and what did not.

**Short answer:** it beats every simple rule in the main scenario, but not the optimizer. When a repair takes much longer than announced, it is no better than "first in, first out".

![Learning curves of all five seeds](images/rl-learning-curves.png)

The chart shows 100 short situations that were kept out of the training. Until the first line, there were no failures yet.

## How it works

1. **One small decision at a time.** Whenever a machine becomes free, the policy chooses which of the waiting steps it takes next, or lets it wait. A full plan is the sum of these decisions.
2. **It can only choose what is possible.** Steps that cannot run now are masked, so every plan is valid by design. The independent checker still looks at each one.
3. **What it sees.** For each waiting order: processing time here, the best alternative on another machine, the work left, the time to the due date and the priority. For the factory: the time, the load and how long repairs are expected to take. It never sees the true repair time.
4. **What it is rewarded for.** Each decision costs the lateness that it adds, multiplied by the order's priority. The sum over a plan is exactly the lateness of that plan, which a test confirms.
5. **From easy to hard.** Training starts with four orders and no failure. Then come 12 orders with one failed machine, and at last 8 to 16 orders with different due dates and repairs that take longer than announced.

The method is PPO with action masks. Training takes about 25 minutes per seed on one processor core, for three million decisions. The trained policy needs only NumPy, not PyTorch.

`rl` uses the policy once. `rl-best` also tries 100 random variations of it and keeps the best plan, which takes about half a second.

## Results

**In the [final test](results.md) on new order sets,** the learned planner reaches 47 minutes in S1, the best rule 55 and the optimizer 41. In S5 it is about even with the best rule. The numbers below are the development results that decided this phase.

The training situations never overlap with the order sets of the benchmark.

**Goal of this phase: the median of five seeds beats the best rule in S1.** It does, and so does every single seed. Over 20 order sets, the five policies reach a median delay between 45 and 47 minutes. The best rule ("first in, first out") needs 53, CP-SAT 39.

The table shows the median seed. It was chosen by its score in the validation situations, before the benchmark ran. In S1 it happens to be the best of the five as well: it reaches 45.5, and the median of all five is 46.5. The best rule is a different one in each scenario, which nobody would know in advance.

| Average delay per order (min) | Best rule | Learned | Learned, best of 100 tries | CP-SAT | Learned beats the best rule |
|---|---:|---:|---:|---:|---:|
| S1: M3 fails for four hours | 52.6 | 45.5 | 43.5 | 39.1 | 18 of 20 |
| S3: two machines fail together | 87.8 | 85.6 | 77.4 | 71.5 | 5 of 10 |
| S5: the repair takes twice as long as announced | 85.9 | 96.0 | 85.9 | 80.3 | 2 of 10 |
| S7: the repair takes two to seven hours | 65.6 | 68.9 | 60.1 | 56.5 | 7 of 10 |
| S9: the repair takes eight hours, as announced | 85.6 | 84.9 | 83.4 | 73.6 | 6 of 10 |

- **Repair times longer than in training.** The longest announced repair in the training was five hours. With eight hours (S9), the policy is about as good as the best rule. It does not break down, but its advantage is gone.
- **Repairs that take longer than announced (S5).** Here the policy loses to "first in, first out". It trusts the announced time, and then has to replan again and again.
- **The 15-machine factory (S6).** The policy has never seen it, and does as well as the best rule. With 100 tries, it beats CP-SAT on all 10 order sets, because four seconds are short for a search with 50 orders. The delays are only one to two minutes there.

All planners and scenarios are in the [benchmark results](../experiments/results/dev/results.md), and all five seeds are [here](../experiments/results/rl-seeds/results.md).

## What did not work

- **A plain network.** The first network took all orders as one long list of numbers. It got stuck at copying "most urgent first" and stayed there. The network in use scores each order with the same small network and then compares them, which learns much faster.
- **A first training that looked good and was not.** After one million decisions, all five policies beat every rule on the short validation situations. In full S1 shifts, their median was 58 minutes, and the best rule needs 53. The reason: long repairs were rare in training, and there the policies did little more than copy "least slack first". Now long repairs come up three times as often, training is three times as long, and the learning rate falls towards the end. [Curves and results of the first attempt](../experiments/rl/first-attempt/)
- **The validation score did not show the improvement.** It is about the same after both trainings. Only full shifts showed the difference, so full shifts decide.
- **A leak.** In an early version, one input revealed when a repair would really end. A test now makes sure that two situations with different true repair times look the same to the policy.

## Limits

- The settings were changed after seeing the S1 results of the first attempt. The final test in version 1.0 uses 200 order sets that nobody has looked at.
- The policy was trained for this factory. It runs in others, but it has not learned them.
- It chooses among at most 12 waiting orders at a time, the most urgent ones.
- Training again gives slightly different policies, because of rounding and because a training that crashed continues with other situations.
