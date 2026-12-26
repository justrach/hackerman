# Interleave

Several coding agents tackle the same bug at once. Each one works in its own Virtax fork of the **running** project, with the same memory, database and half-finished requests. Interleave tests each patch in fresh forks, then forks the best attempt's machine and copies its conversation for another round.

In the demo, two buyers have seen the last ticket. Both click buy and the shop sells it twice. What each buyer saw lives only in the shop process's memory. A Virtax point captures that moment so we can replay it in either purchase order.

[Watch the demo (MP4, 2:38)](https://raw.githubusercontent.com/justrach/hackerman/main/Interleave.mp4) · [Inspect the patches and scores](results/README.md) · [Run it](#run-it)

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

- **A point is the test fixture.** [`bake-shop.sh`](projects/bake-shop.sh) starts the shop, lets buyers A and B look at the last ticket, and captures the machine. Each fork wakes with the shop process already holding `seen = {A: 1, B: 1}`.
- **Fork per attempt, fork per verdict.** [`fork.sh`](server/fork.sh) copies the point's disk and starts a machine from its memory. Each patch gets two new judge forks, so A can book first in one and B in the other. Judge machines are removed afterwards.
- **Judges receive only the patch.** One agent repaired its own live database by hand. Its patch [failed in a fresh fork](results/README.md#what-failed-and-why) because the judge's database never got that repair.
- **A conversation forks with its machine.** The second round captures the best attempt's machine, forks it three times, and gives each child a copy of the parent's chat. Children continue with full history and do not affect each other or the parent.
- **Machines have no network or credentials.** The agents and their logins stay on your computer. Commands and file edits go in through `vx machine exec`.

## What happened

| Round | Passed | Attempt time | Judging time |
| --- | --- | --- | --- |
| [Shop, round 1](results/d5.json) | 4 of 4, best 6/7 checks | 30.4s | 17.8s |
| [Shop, round 2](results/d7.json), children of the best | 3 of 3, all 7/7 | 74.7s | 17.4s |
| [nanoharness](results/d4.json) | 3 of 4, all three 7/7 | 188.7s initial + 153.6s resumed | 104.9s after resuming |

The [shop judge](round/shop.py) requires five checks to pass. Two more checks score whether the database itself rejects negative stock in a new shop and in the running one. The [first winner](results/d5-constraint.patch) protected only new databases. The [second winner](results/d7-small.patch) protected both.

One nanoharness agent paused to ask a question. After it resumed, we judged all four patches again. The table shows that final judging pass. In each recorded round the unpatched control failed as expected.

The [nanoharness](https://github.com/justrach/nanoharness) demo starts just before the project fixed a bug where one slow client froze every other client. In two separate rounds, an agent wrote a patch that passed its own new tests and the project's full `rpc` suite while the freeze was still there. The hidden checks caught both.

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

### Check the winning shop patch locally

With Git and Python 3, run this from the repository root. It tests a temporary copy of the shop. Expect four failures before the fix and all 18 SQLite cases to pass afterwards. Replaying the live buyers from memory takes the full Virtax setup below.

```bash
python3 - <<'PY'
import pathlib, shutil, subprocess, sys, tempfile

with tempfile.TemporaryDirectory() as tmp:
    shop = shutil.copytree("shop", pathlib.Path(tmp) / "shop")
    test = [sys.executable, "test_booking.py"]
    print("Before the patch", flush=True)
    subprocess.run(test, cwd=shop)
    patch = pathlib.Path("results/d7-small.patch").resolve()
    subprocess.run(["git", "apply", str(patch)], cwd=shop, check=True)
    print("After the patch", flush=True)
    subprocess.run(test, cwd=shop, check=True)
PY
```

### Run the agents on Virtax

You need the following for the full demo.

- a Linux server with KVM and kernel 6.17 or newer
- a Mac with Git, the [CodeGraff](https://github.com/justrach/codegraff) app, `graff` logged in, `vx`, `jq`, Python 3.9+ with `websockets` (including `websockets.sync.client`), `pkg-config` and Z3

1. **Install Virtax.** Copy `server/cluster.example.toml` to `server/cluster.toml`, set the address and network interface, and run [`virtax-install`](https://docs.virtax.dev/setup/install/one-server) from `server/`. Block port 7400 from the internet: it has no TLS by default, and these scripts reach it through SSH.
2. **Configure and build.** Set `SERVER` and `ROUND_MODEL` in `config`. Check the paths to the Virtax key file and the CodeGraff binaries.

   ```bash
   cp config.example config   # then fill it in
   bridge/build.sh && python3 bridge/test_bridge.py
   ```

3. **Start the private engine** and leave it running. It keeps its own data and port, away from the CodeGraff app's chats.

   ```bash
   round/engine.sh
   ```

4. **In another terminal, build the shop and run the first round.** Start in the repository root.

   ```bash
   . server/connect.sh
   POINT=$(projects/bake-shop.sh)
   python3 round/round.py "$POINT" first
   ```

5. **Check the control and fork the winner.** Continue only if `first-control` failed and `best` names a passing attempt. Otherwise inspect `attempts/first.json`.

   ```bash
   python3 round/round2.py "$POINT" first second
   ```

   Patches and results go to `attempts/`. Use a new round name each time.

To try the nanoharness bug in the same terminal, capture a separate point.

```bash
NANO_POINT=$(projects/bake-nanoharness.sh)
ROUND_PROJECT=nanoharness python3 round/round.py "$NANO_POINT" nano1
```

| Also useful | Does |
| --- | --- |
| `python3 round/peek.py ROUND` | Shows what each agent is doing |
| `python3 round/resume.py POINT ROUND ATTEMPT...` | Lets failed or unfinished attempts carry on in the same chat and machine |
| `python3 round/rejudge.py POINT ROUND` | Judges saved patches again without running agents |
| `python3 projects/measure.py "$NANO_POINT"` | Repeats the nanoharness build, fork and test timings |

For a different project, prepare its repository and Virtax point, then use [`shop.py`](round/shop.py) as a template for the task, prompt variations and checks. For [standalone RL training](rl/README.md#training-it), run `mkdir -p .nano attempts` first if you skipped the shop demo.

## What is new

We built these pieces during the hackathon.

- The [bridge](bridge/README.md) pairs one chat with one Virtax machine. Its MCP server and `graff` wrapper route the agent's file edits and commands to that machine.
- [`bridge/fire-proc.patch`](bridge/fire-proc.patch) adds the checked process support the bridge needs to the pinned Fire compiler.
- `round/` runs attempts in parallel, judges and ranks patches, and resumes chats with their forked machines.
- `rl/` provides the training loop, 58 bugs with hidden cases, and an environment that can capture and restart agents at individual steps.
- `projects/`, `shop/` and `server/` contain the ticket shop and setup scripts. The nanoharness demo uses an existing bug with [checks adapted from the project's tests](round/nanoharness_hidden.rs).

Interleave builds on [Fire](https://github.com/justrach/firelang), [CodeGraff](https://github.com/justrach/codegraff), [nanoharness](https://github.com/justrach/nanoharness) and [Virtax by boxd](https://github.com/boxd-sh/virtax).

## Limits

- The judge is only as good as its checks. An early version of the nanoharness checks failed a correct patch because it relied on private code, and an early shop task left out a rule that the judge enforced. Both are fixed and [written up](results/README.md).
- The nanoharness checks still call private functions, so a patch that changes their signatures fails even if it works.
- The shop reloads only `booking.py`, so changes to its other files are tested in new databases, not in the running one.
- Attempt machines are kept so a later round can fork them. Remove them yourself with `vx machine remove --disks all`.
- Tried on one server, from one Mac. The bridge builds only on macOS and Linux.

## License

Interleave's original source code is licensed under the [Apache License, Version 2.0](LICENSE).

CodeGraff and nanoharness retain their own licenses. The [third-party notices](THIRD_PARTY_NOTICES.md) identify the Fire and nanoharness material in the patches and adapted tests. That material remains under the [Fire MIT license](licenses/Fire-MIT.txt) and the [modified Harness AGPLv3 license](licenses/nanoharness-LICENSE.txt), respectively.
