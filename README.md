# Interleave

Several coding agents try the same fix at once. Each one works in its own Virtax fork of the **running** project: same memory, same database, same half-finished requests. Every patch is then judged in forks no agent has touched, and the best attempt's machine and conversation can be forked again for another round.

It started from one bug. Two buyers have both seen the last ticket, and both get sold it. What each buyer saw exists only in the shop process's memory, so a copy of the files cannot reproduce that moment. A Virtax point can, as often as you like.

```mermaid
flowchart LR
  S["Running project"] -->|capture| P(("Point"))
  P -->|fork| A1["Attempt 1"]
  P -->|fork| A2["Attempt 2"]
  P -->|fork| A3["Attempt N"]
  A1 & A2 & A3 -->|patch only| J["Fresh judge forks"]
  P -->|"fork, twice per patch"| J
  J -->|"best: capture machine, copy chat"| R["Next round"]
```

## How it uses Virtax

- **A point is the test fixture.** [`bake-shop.sh`](projects/bake-shop.sh) starts the shop, lets buyers A and B look at the last ticket, and captures the machine. Each fork wakes with process 1 already holding `seen = {A: 1, B: 1}`.
- **Fork per attempt, fork per verdict.** [`fork.sh`](server/fork.sh) copies the point's disk and starts a machine from its memory. Each patch gets two new judge forks, so A can book first in one and B in the other. Judge machines are removed afterwards.
- **An attempt cannot leak into its verdict.** Only a git patch leaves the attempt's machine. An agent that repairs its own live database by hand still fails, because the judge's database never got that repair. This happened: see [results](results/README.md).
- **A conversation forks with its machine.** The second round captures the best attempt's machine, forks it three times, and gives each child a copy of the parent's chat. Children continue with full history and do not affect each other or the parent.
- **Machines have no network or credentials.** The agents and their logins stay on your computer. Commands and file edits go in through `vx machine exec`.

## What happened

| Round | Passed | Attempts took | Judging took |
| --- | --- | --- | --- |
| Shop, round 1: four new attempts | 4 of 4, best 6/7 checks | 30s | 18s |
| Shop, round 2: three children of the best | 3 of 3, all 7/7 | 75s | 17s |
| nanoharness bug: four new attempts | 3 of 4, all three 7/7 | 3m 9s | 72s |

The fourth nanoharness agent first stopped to ask a question. It finished later, so its time is not in that row.

In every round an unpatched control is judged beside the attempts and has to fail.

The nanoharness rounds use a real bug from [another project](https://github.com/justrach/nanoharness), taken from just before its fix: one slow client froze every other client. In two rounds, one of the four agents wrote a patch that passed its own new tests and the project's full `rpc` suite while the freeze was still there. The hidden checks caught both.

| nanoharness, on the same server | Median | Runs |
| --- | --- | --- |
| Build and run its tests from cold | 187s | 186, 187, 188 |
| Fork the built machine, until it is ready | 2.7s | 3.4, 2.7, 2.7, 2.7, 2.7 |
| Run the same tests in that fork | 6.8s | 6.8, 6.8, 6.9, 7.0, 6.8 |

[All results](results/README.md), including the rounds that went badly.

## As an RL environment

The same pieces work for training coding agents on verifiable rewards: a fork is the reset, and the hidden checks are the reward. Because a machine and its chat can be forked together **halfway through an attempt**, you can also score each step, not just the result.

On a harder version of the shop, 1 of 8 agents passed. Restarting eight agents from each step of that attempt showed why: up to the edit almost none pass, and right after it all of them do.

| Restarted after | Passed |
| --- | --- |
| Looking at the files | 0 of 8 |
| Running the tests | 0 of 8 |
| **The edit** | **8 of 8** |

We then trained a small open model, Qwen3-4B, on a Mac, with the hidden checks as its only reward. Every attempt ran in its own fork.

| | Before | After |
| --- | --- | --- |
| 10 bugs it never trained on | 19 of 100 | **69 of 100** |
| The ticket shop, a different kind of project | 4 of 24 | 5 of 24 |

It learned to open the right file before editing, which nobody told it to do. It also got worse at one part of the shop. [How it works, what failed, and the limits](rl/README.md).

## Run it

You need:

- a Linux server with KVM and kernel 6.17 or newer
- a Mac with the CodeGraff app, `graff` logged in, `vx`, `jq`, Python 3 with `websockets`, `pkg-config` and Z3

1. **Install Virtax.** Copy `server/cluster.example.toml` to `server/cluster.toml`, set the address and network interface, and run [`virtax-install`](https://docs.virtax.dev/setup/install/one-server) from `server/`. Block port 7400 from the internet: it has no TLS by default, and these scripts reach it through SSH.
2. **Configure and build.**

   ```bash
   cp config.example config   # then fill it in
   bridge/build.sh && python3 bridge/test_bridge.py
   ```

3. **Start the private engine** and leave it running. It keeps its own data and port, away from the CodeGraff app's chats.

   ```bash
   round/engine.sh
   ```

4. **In another terminal, build the shop and run two rounds.**

   ```bash
   . server/connect.sh
   POINT=$(projects/bake-shop.sh)
   python3 round/round.py $POINT first
   python3 round/round2.py $POINT first second
   ```

   Patches and results go to `attempts/`. Use a new round name each time.

For the nanoharness bug, run `projects/bake-nanoharness.sh` for the point, then put `ROUND_PROJECT=nanoharness` in front of `round.py`.

| Also useful | Does |
| --- | --- |
| `round/peek.py ROUND` | Shows what each agent is doing |
| `round/resume.py POINT ROUND ATTEMPT...` | Lets failed or unfinished attempts carry on in the same chat and machine |
| `round/rejudge.py POINT ROUND` | Judges saved patches again without running agents |
| `projects/measure.py POINT` | Repeats the timings above |

To try your own project, add one Python file to `round/` with the task, the prompt variations and a `check` function. [`shop.py`](round/shop.py) is 40 lines.

## What is new

Made during the hackathon:

- [`bridge/`](bridge/README.md), about 550 lines of Fire: an MCP server and `graff` wrapper that tie one chat to one Virtax machine and remove its access to the host
- [`bridge/fire-proc.patch`](bridge/fire-proc.patch): checked process support for the Fire language, which the bridge needed. Not yet part of Fire
- `round/`: running attempts in parallel, judging, ranking, forking a chat with its machine, resuming
- `rl/`: the RL environment, capturing agents step by step, restarting them from any step, 58 bugs with hidden cases, and the training loop
- `projects/`, `shop/` and `server/`: both demo projects, their hidden checks and the setup scripts

Made earlier by the same author and used here: [Fire](https://github.com/justrach/firelang), [CodeGraff](https://github.com/justrach/codegraff) and [nanoharness](https://github.com/justrach/nanoharness), which opens and tracks the chats. Virtax is by [boxd](https://github.com/boxd-sh/virtax).

## Limits

- The judge is only as good as its checks. An early version of the nanoharness checks failed a correct patch because it relied on private code, and an early shop task left out a rule that the judge enforced. Both are fixed and [written up](results/README.md).
- The nanoharness checks still call private functions, so a patch that changes their signatures fails even if it works.
- The shop reloads only `booking.py`, so changes to its other files are tested in new databases, not in the running one.
- Attempt machines are kept so a later round can fork them. Remove them yourself with `vx machine remove --disks all`.
- Tried on one server, from one Mac. The bridge builds only on macOS and Linux.
