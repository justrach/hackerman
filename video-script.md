# Video script

Target 2:50; the limit is 3:00. A plain screen recording with your voice is enough: the judges score the engineering, not the presentation. The shop runs take about 2.5 minutes in all, so speed up or cut the waits.

**Before recording**

- Use a large terminal font, and hide other windows and notifications.
- Don't open `config` or `server/` on screen: they show the server's address and where its key is.
- Start `round/engine.sh` in a hidden tab, and run `. server/connect.sh` in the one you record.
- Use new round names if `first` and `second` already exist.
- Don't run the training live: it took 3 hours 20 minutes. Show its table in `rl/README.md`, under "Training it".

| Time | On screen | Say |
| --- | --- | --- |
| 0:00 | `shop/booking.py`, the line `return observed > 0` | "Two people are looking at the last ticket. Both click buy, and this shop sells it twice. What each buyer saw only exists in the memory of the running process." |
| 0:14 | `POINT=$(projects/bake-shop.sh)`; stop on `"seen": {"A": 1, "B": 1}` | "So I run the shop on Virtax, let both buyers look, and capture the machine right there, memory and disk. Every fork wakes up inside that moment." |
| 0:27 | `python3 round/round.py $POINT first`, then `vx machine list` in a second tab | "Four agents get the same bug, each in its own fork of the live shop, with no network and no credentials. The agents stay on my Mac. A bridge I wrote sends their commands in." |
| 0:42 | The score table | "I don't trust an agent's own machine. Only the patch comes out, and it goes into two new forks, one for each booking order. The control with no patch has to fail." |
| 0:57 | `python3 round/round2.py $POINT first second`, then its table | "Now it forks the winner: the machine and the conversation. Three children remember everything their parent did, and get a harder job: make the database itself refuse to oversell. All three pass." |
| 1:13 | `results/README.md`, the `h1-small` and `d4-test` rows | "It works on real code too. This bug is from one of my own projects. Both of these patches passed their own tests and the project's full suite, and the bug was still there. Fresh forks with hidden checks caught them." |
| 1:31 | `rl/README.md`, "Training it" | "A fork you can reset, and a check that can't be argued with: that's what you need to train a model. So I took a small open one, Qwen3 4B, and gave it 1,440 attempts at small bugs, each in its own fork. The only reward was passing the hidden checks." |
| 1:52 | The table, on the row `19 of 100`, `69 of 100` | "On ten bugs it never trained on, it went from 19 passes in a hundred to 69. It learned to open the right file before editing, and nobody told it to." |
| 2:06 | The two shop rows | "It isn't magic. On the ticket shop it barely moved, 4 of 24 to 5. And when I open the file for it, it does worse than before: 24 of 24 down to 11. Tiny bugs taught it the habit, not how to edit a bigger file." |
| 2:27 | The timing table in the main README | "Building and testing a real project from cold takes about three minutes. A fork of it is ready in about three seconds. That's what makes it cheap to judge everything from scratch, and to train on it." |

If the live run gives different scores, say what's on screen instead: agents vary between runs. The training numbers are from one finished run, so they won't change.

**Running long?** Cut the 0:57 row first. Keep the 2:06 row: 69 of 100 on its own would oversell the result.

## For the form's "What you built" box

> Interleave gives several coding agents the same bug, each in its own Virtax fork of the running project. A point captures the moment that matters, including process memory: two buyers who have both already seen the last ticket. Each patch is judged in new forks that no agent has touched, beside an unpatched control that must fail. The best attempt's machine is then captured and forked again, together with its conversation, for another round.
>
> The same forks and hidden checks also work as a reinforcement learning environment. We trained Qwen3-4B on small bugs, 1,440 attempts, each in its own fork, with passing the hidden checks as the only reward. On ten bugs it never trained on, it went from 19 to 69 passes in 100. On the ticket shop, a different kind of project, it hardly improved (4 to 5 of 24), and it got worse when the right file was already open (24 to 11 of 24).
>
> New for the hackathon: the bridge that ties an agent to one machine, process support for the Fire language, the round runner and judge, and the RL environment with its bugs and training loop.
