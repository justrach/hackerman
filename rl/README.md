# Interleave as an RL environment

For training coding agents on verifiable rewards. The state is a live machine plus the chat so far. The reward comes from hidden checks, run in forks the agent never touched.

```python
env = Env.reset(point)                 # a fork of the running project
env.step('run_command', command='python3 test_booking.py')
here = env.save()                      # memory, disk and messages at this instant
a, b = here.fork(), here.fork()        # two futures of the same moment
a.score()                              # {'reward': 0 or 1, 'score': 0..1, 'checks': {...}}
```

| File | Does |
| --- | --- |
| [`env.py`](env.py) | `reset`, `step`, `save`, `fork`, `score`. Any model can drive it; the tools are the ones the coding agents get |
| [`values.py`](values.py) | Records real CodeGraff agents, then restarts them from each step to see how often that step leads to a pass |
| [`bugs.py`](bugs.py) | 30 small bugs with hidden cases: 20 to train on, 10 held back |
| [`larger.py`](larger.py) | 28 larger ones, about 40 lines each: 20 to train on, 8 held back. Added after the training run below |
| [`bake.py`](bake.py) | Makes a Virtax point for each bug, and proves the judge right on each: no fix earns 0, the reference fix 1 |
| [`train.py`](train.py) | Trains the open model on the hidden checks, and measures it on both sets of bugs |
| [`local.py`](local.py) | Runs an open model on this Mac in the environment, and saves the tokens and log-probabilities a trainer needs |
| [`vx-record`](vx-record) | Captures the machine after every tool call that could change it, before the agent sees the result |
| [`test_env.py`](test_env.py) | Checks the environment on a real server, including that emptying the tests earns nothing |

## Which step won it?

A final score says whether an attempt worked, not where. So go back to each step, restore the machine **and** the chat as they were, let eight agents carry on, and count how many pass.

The task is a harder version of the shop, [`shop_guard.py`](../round/shop_guard.py): the database must also refuse to go below zero, including the one already running. **1 of 8** agents managed it. The other seven failed on the running database only.

| After this step | The attempt that passed | One that failed |
| --- | --- | --- |
| 0. Nothing yet | 1 of 8 | |
| 1. Looked at the files | 0 of 8 | 1 of 8 |
| 2. Ran the tests, looked at the database | 0 of 8 | 0 of 8 |
| **3. Edited `booking.py` and `schema.py`** | **8 of 8** | **0 of 8** |
| 4. Tested the edit | 8 of 8 | 0 of 8 |
| 5. Patched its own live database by hand | | 0 of 8 |

Both agents edited the same two files at the same step. One put the guard in `booking.py`, which the running shop reloads on every sale. The other put it in `schema.py`, which the running shop never reloads. It then added the guard to its own database by hand, saw it working, and finished.

**The edit settles it.** In all 40 restarts from step 3 onwards, the agent left the patch exactly as it was. Before the edit, 2 of 40 restarts passed. So extra attempts are worth spending just before the edit, and none are worth spending after it.

```bash
export ROUND_PROJECT=shop_guard
python3 rl/values.py record $POINT g1 8     # about a minute and a half
python3 rl/values.py branch $POINT g1-6 8   # 5 to 10 minutes; use an attempt of your own
```

Start `round/engine.sh` first. Every number is in [`results/steps.json`](../results/steps.json).

## A model small enough to train

Qwen3-4B, running on a Mac Studio, on the easier shop:

| | Passed |
| --- | --- |
| On its own, thinking off | 1 of 12 |
| On its own, thinking on, 3,000 tokens a turn | 0 of 12 |
| Thinking off, with "read `booking.py`" as a given first step | **24 of 24** |

It can fix the bug. It just does not look first: 10 of 12 attempts never opened the file, and most of those guessed at the code and repeated the same failed edit. That is a habit a reward can teach. With thinking on, 10 of 12 ran out of room in a single turn, 8 of them before their first tool call, so that row says little about the model. These rows allowed 16 tool turns; everything below allows 12.

```bash
uv venv .venv && uv pip install --python .venv/bin/python mlx-lm websockets
export ROUND_PROJECT=shop
.venv/bin/python rl/local.py $POINT base 12
.venv/bin/python rl/local.py $POINT look 12 --read-first booking.py
```

The first run downloads about 8 GB. Results are in [`results/local.json`](../results/local.json).

## Training it

Each round, the model makes 8 attempts at each of 6 bugs, every attempt in its own fork. The reward is 1 if the hidden cases pass in a fresh fork, else 0. Attempts that beat the average for their bug are made more likely, the others less. That is the whole method: no example solutions, no reward for good habits. 30 rounds, 1,440 attempts, 3 hours 20 minutes on one Mac. This run used only the 30 small bugs.

The last round's model was the one to be tested, decided before any testing.

| 12 tool turns | Before | After |
| --- | --- | --- |
| **10 held-back bugs, 10 attempts each** | **19 of 100** | **69 of 100** |
| 20 bugs it trained on, 5 attempts each | 11 of 100 | 63 of 100 |
| Held-back bugs: opened the right file before editing | 31 of 100 | 95 of 100 |
| The ticket shop, a different kind of project | 4 of 24 | 5 of 24 |
| The shop, with `booking.py` already read for it | 24 of 24 | **11 of 24** |

**What it learned.** To look first, which nobody told it to do. That is not all of it: among attempts that looked first, passes went from 14 of 31 to 68 of 95. No passing patch touched the tests.

**What it did not.** The gains were uneven: four held-back bugs went to 10 of 10, but `mask`, `streak` and `query` are still at 1 or 2.

**What got worse.** The shop. The model now opens the file first in 21 of 24 attempts, up from 4, but only 5 of those 21 pass. In the failures we read, it understood the bug, then misquoted the line it wanted to replace or wrote a wrong fix. Training on very small bugs carried the habit over and cost some skill on a larger file. That is why the larger bugs exist. Untrained, the model passes 1 of 80 attempts on the held-back larger ones. No model trained on them has been tested yet: that run was stopped early.

```bash
. server/connect.sh
export ROUND_PROJECT=bugs
python3 rl/bugs.py                                    # checks every bug and its reference fix, on this computer
PYTHONPATH=rl python3 rl/bake.py                      # one point per bug
.venv/bin/python rl/train.py eval before --rolls 10
.venv/bin/python rl/train.py train t1 --iters 30 --bugs 6 --rolls 8
.venv/bin/python rl/train.py eval after --rolls 10 --adapter .nano/adapters/t1
```

`train` now picks from all 40 training bugs, so it will not repeat the run above exactly. It saves every 5 rounds; run the same command again to carry on after a stop. To measure one set only, add `--only small` or `--only larger` to `eval`.

Every round and every bug is in [`results/training.json`](../results/training.json).

## Limits

- One training run, one seed, one small model. The bugs it trained on are a few lines each, and the same author wrote the training and held-back ones, so the held-back score says it learned to fix bugs *like these*.
- The step scores come from one task, two attempts and eight restarts a step. 0 of 8 means unlikely, not impossible.
- A restarted chat gets one extra message, "Carry on.", because the agent needs a turn to answer.
- For the bugs, the expected answers never enter the machine. For the shop, some checks run in the same process as the agent's code, so do not train on it before separating them.
