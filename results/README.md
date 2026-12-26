# Results

Every round is here, including the bad ones. Each has a JSON file, plus a patch for every attempt that changed something. "Passed" means every required check held in two fresh forks. A and B are two different models; the setup does not depend on which one you use.

| Round | Task | Model | Passed | Best | Notes |
| --- | --- | --- | --- | --- | --- |
| [r1](r1.json) | Shop, first round | A | 2 of 4 | [r1-plain](r1-plain.patch) | One failed on a rule the task did not state, one on the live sale |
| [r2](r2.json) | Second round from `r1-plain`, plus one retry | A | 3 of 3, and the retry | [r2-small](r2-small.patch) | |
| [n1](n1.json) | nanoharness | A | 1 of 4 | [n1-plain](n1-plain.patch) | 12 to 15 minutes a turn; three got a second turn |
| [h1](h1.json) | nanoharness | B | 3 of 4 | [h1-review](h1-review.patch) | `h1-small` passed its own tests with the freeze still there |
| [d1](d1.json) | Shop, first round | B | 0 of 4 | none | All four broke the unstated rule |
| [d2](d2.json) | Shop, with the rule stated | B | 4 of 4 | [d2-constraint](d2-constraint.patch) | |
| [d3](d3.json) | Second round from `d2-constraint` | B | 3 of 3 | [d3-small](d3-small.patch) | |
| [d4](d4.json) | nanoharness | B | 3 of 4 | [d4-small](d4-small.patch) | `d4-test` passed its own tests with the freeze still there |
| [d5](d5.json) | Shop, with the final prompt | B | 4 of 4 | [d5-constraint](d5-constraint.patch) | |
| [d6](d6.json) | Second round from `d5-constraint` | B | 2 of 3 | [d6-open](d6-open.patch) | One child never started because of a bug in the runner |
| [d7](d7.json), [d8](d8.json) | The same round, twice, after fixing that bug | B | 3 of 3 each | [d7-small](d7-small.patch), [d8-small](d8-small.patch) | |
| [steps](steps.json) | Harder shop, restarted from each step | B | 1 of 8 | [g1-6](g1-6.patch) | [Written up here](../rl/README.md). [g1-1](g1-1.patch) is the failed attempt |

[training.json](training.json) has the before and after scores of the model we trained, and every round of training. [Written up here](../rl/README.md#training-it).

The main README shows d5, d7 and d4. These are a few attempts on one or two bugs, so they are not a comparison of the models.

## What failed, and why

**Repairing the live database by hand.** In r1, `constraint` added a rule to stop stock going below zero, and also applied it to its own running database. In its machine everything worked. The patch alone sold the ticket twice, because the judge's running database never got the rule. Told what happened, the same agent fixed it in [`r1-constraint+`](<r1-constraint+.patch>).

**Passing every visible test.** `h1-small` and `d4-test` dealt with a full reply queue but left the host waiting on the stuck client's own queue. Both passed their own new tests and the crate's full suite. The hidden checks flood a stuck client and see whether anyone else still gets an answer.

## Mistakes in the setup, now fixed

- **An unstated rule.** The shop judge refuses a sale to a buyer who saw no tickets, as the original code does. The task did not mention it, which failed one attempt in r1 and all four in d1. The task now states it.
- **A judge that knew too much.** The first nanoharness checks built a private struct by hand and failed `n1-plain`, a correct fix. They now test behaviour only. No fix scores 4 of 7, a fix that silently drops the message 5 of 7, and the project's own fix 7 of 7. `n1` was judged again with the new checks.
- **Questions nobody answered.** Two agents stopped to ask whether to edit the machine's copy or the local one. The runner now answers that question, and the prompt says it up front. Both agents finished once answered; their times start from the answer.
- **A race in the second round.** The runner could message a copied chat before nanoharness had registered it. It now waits.

The nanoharness patches and adapted tests carry the [modified Harness AGPLv3 license](../licenses/nanoharness-LICENSE.txt). The [third-party notices](../THIRD_PARTY_NOTICES.md#nanoharness) identify the affected files and upstream revisions.
