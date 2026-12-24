# Video script

The finished video runs 2:37; the limit is 3:00. It opens by saying what Interleave is, then follows one bug through four steps, with a bar at the top showing the current one. Training is a separate Part 2.

| Time | On screen | Narration |
| --- | --- | --- |
| 0:00 | Title. Four agents, each in its own copy; their fixes move to clean copies, which turn green | "This is Interleave. Several AI agents try to fix the same bug, each in its own copy of the running program. Then every fix is checked in a clean copy, so I know which ones really work." |
| 0:11 | Step bar: **The bug**. Two buyers, one ticket, sold twice | "First, the bug: this shop has one ticket left. Two buyers open the page, and both see it. Both click buy. And the shop sells the same ticket twice." |
| 0:22 | **1. Save**. The recorded `projects/bake-shop.sh`, then a glass box drops over the shop | "Step one: save the moment. It only goes wrong when both buyers have looked, and neither has paid. Virtax can save a whole running machine, memory and disk, so I save it right there." |
| 0:35 | **2. Copy**. Four forks leave the saved moment, then `vx machine list` | "Step two: copy it. Virtax makes four running copies, called forks, each with both buyers already looking. One AI agent works in each, trying to fix the bug." |
| 0:48 | **3. Check**. Only the code change goes to two new forks, then the `round/round.py` scores | "Step three: check the fixes. An agent could have changed anything on its own machine, so I take only its code change, and try it in two new forks. In one, buyer A pays first. In the other, buyer B. And a fork with no fix has to fail. All four fixes pass." |
| 1:09 | **4. Go again**. Three forks of the best machine, then the `round/round2.py` scores | "Step four: go again from the best one. I fork its machine and copy its conversation, so three new agents start where it stopped. Their job is harder: make the database itself refuse to oversell. All three pass." |
| 1:25 | **Part 2** title, then all 1,440 tries: one column a round, green for a pass | "That's the main idea, and the same setup can also train a model. Each try gets a clean start, and a score from tests the model never sees. Training makes the tries that passed more likely. A small open model got 1,440 tries at small bugs. Green means it passed." |
| 1:45 | 19 of 100 against 69 of 100 | "Then, ten small bugs it had never seen. Before training, it passed 19 tries out of 100. After, 69. That is a single run. It learned to open the right file before editing, and nobody told it to." |
| 2:00 | 4 and 5 of 24 on its own; 24 and 11 of 24 with the file already open | "But here is the catch. On the ticket shop, a bigger program, it barely moved: 4 passes out of 24, then 5. And with the right file already open, it got worse: from 24 down to 11. So it isn't ready for bigger programs yet." |
| 2:18 | 187 seconds against 2.7, to scale, then the title | "All of this works because copies are cheap. Building and testing a real project from scratch takes 187 seconds. Forking the built machine takes 2.7. That's Interleave: let many agents try, and trust only what passes in a copy nobody touched." |

The terminal text is from a real recorded run with the waits cut. The training numbers are from one finished run. Keep the ticket shop scene: 69 of 100 on its own would oversell the result.

## For the form's "What you built" box

> Interleave gives several coding agents the same bug, each in its own Virtax fork of the running project. A point captures the moment that matters, including process memory: two buyers who have both already seen the last ticket. Each patch is judged in new forks that no agent has touched, beside an unpatched control that must fail. The best attempt's machine is then captured and forked again, together with its conversation, for another round.
>
> The same forks and hidden checks also work as a reinforcement learning environment. We trained Qwen3-4B on small bugs, 1,440 attempts, each in its own fork, with passing the hidden checks as the only reward. On ten bugs it never trained on, it went from 19 to 69 passes in 100. On the ticket shop, a different kind of project, it hardly improved (4 to 5 of 24), and it got worse when the right file was already open (24 to 11 of 24).
>
> New for the hackathon: the bridge that ties an agent to one machine, process support for the Fire language, the round runner and judge, and the RL environment with its bugs and training loop.
