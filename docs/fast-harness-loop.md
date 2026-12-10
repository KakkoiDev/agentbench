# Fast harness loop: from days to hours

Written 2026-12-04, when the owner asked: "is there a way to experiment faster? make the whole process hours instead of
days?" The plan before it ran every first and middle bench on every model for each harness round: 46 jobs, about
19 hours a round, so 4 rounds and a final check took about a week. This loop gets a reviewed round every 1-2 hours on the
contenders. Runner: `results/fast_loop.py`.

## The plan it serves

1. **Smoke**: every planned model is set up right (`results/resume_benches.py --smoke-only`, results in
   `results/smoke-setup.json`): on disk, its window, its server loads, a known answer with thinking off, and 2 GSM8K
   items through pi and agentbox as the benches run them. A model that fails gets no benches until fixed.
2. **Screen**: all models on a small fixed sample. Clear losers stop here.
2b. **Agent ladder** (2026-12-10): `benches/ladder.py MODEL`, 1- to 5-minute agent tasks climbed until a rung is not
   passed, with every failure sorted into harness signals and model quirks (docs/26-recipes.md recipe 5.0). Harness
   fixes are found and checked here in minutes; the hour-long rounds below only confirm them.
3. **Harness rounds**: the contenders (one or two) on the first and middle benches; after each round the failures
   are read and the harness (agentbox; mini's harness for the assistant benches) is fixed. Repeat until a round brings
   nothing.
4. **Confirm**: every model on the full first and middle benches, no caps, with the final harness
   (`resume_benches.py --round=final`): the winner is declared on these numbers, not on the samples.
5. **Long benches** for the winner (agentic-v5, v6, family expert, media, Penpot, music-code).
6. **The model itself** (drift checks, nowait, steering; `docs/inkling-overthinking.md`), pushed as far as it goes.

## The point of a round: change the harness until the models pass

A round is not a measurement; it exists to make the contenders pass (the owner, 2026-12-04: "make sure we are updating
the harness to make the models pass those benches"). After each round, every failed or timed-out item is read and put in
one of three boxes:

- **harness**: tool errors, timeouts, the model stopping or looping, never writing the file, lost context, missing
  skills or prompts. Fixed in agentbox (coding, general) or mini's harness (assistant benches) before the next round.
- **bench**: a wrong spec, test or check. Fixed in the bench (and said so in its history).
- **model**: the model cannot do it with any help tried so far. Kept as a lead for the model phase (step 6).

The next round starts only with the fixes in, and the round's notes say which fix targets which failure. A fix stays only
if its failures pass and nothing that passed fails. The loop ends when a round brings no new harness fix.

Fixes ready for round 1 (from the review of all earlier runs, 2026-12-04): pi waits 30 minutes for a model's first byte
instead of 5 (tasks died with "Request timed out." while a long prompt was read); a first-draft note after 20 tool calls
with nothing written; busy-intervals' spec says non-empty gaps; the French check; and, after the screens, mini bench cases
isolated from each other, an empty reply graded as a failure, /tmp writable in the coding sandbox.

## The automatic loop

Asked for on 2026-12-04: "make a harness auto-improving loop, where we pass the basic tests and then update the harness to
try to increase the score and stop after 2 attempts resulting in same or worse outcome". `results/auto_harness.py`:

1. **a0, the baseline**: the contenders (`--models auto`: the screen's best, and a close second within 5 points) on a
   fixed set, the same every attempt: the 16 dev tasks of agentic-v1..v4 and 20 general-v1 items, through agentbox's
   development copy (branch `auto-harness` of ~/Code/agentbox, reached through PATH, so the installed agentbox is never
   touched). Score = half agentic hidden tests passed, half general items right, averaged over the models.
2. **Improve**: a digest of every failure of the best attempt so far goes to an improver (Claude Code, headless; it may
   read the runs and edit only ~/Code/agentbox, and run its tests). One focused, general change; tasks are never named;
   agentbox's tests must pass; the loop commits it.
3. **Next attempt**: same set. Higher than the best: kept. Same or lower: reverted (git reset to the best), a strike. No
   usable change proposed: a strike too. **Two strikes: stop.**
4. **Held-out check**: the best harness on the four held-out tasks; `results/auto-harness/REPORT.md` lists every attempt,
   its change, its score and the verdict. The best harness becomes an agentbox release only after the confirm step.

## What makes it fast

| Lever | Before | Now | Gain |
|---|---|---|---|
| Models in a harness round | 4 | 1-2 (after screening) | 2-4x |
| Agentic tasks per round | all 20 | failures of the last round + 1 passing per bench | ~3x after round 1 |
| Tasks at once | 1 | 3 (mlx-vlm batches them; on Ollama, set to one request at a time, one task's tests overlap another's model time) | 1.3-2x |
| Time per task | up to the 4 h safety cap | about twice the usual passing time (`CAPS`) | the hour-long overthinking runs end in minutes |
| mini's benches | one request at a time | `--concurrency 3` | ~2x |
| general-v1 | 10 per suite | 5 per suite | 2x |
| Before any run | | past runs' logs read for harness faults | fixes that need no GPU |

### Against overfitting

- **Held-out tasks**: the last task of each agentic bench (bank-transfer, perf-sessions, daily-totals, busy-intervals)
  is never run in a round and never looked at when fixing the harness. `fast_loop.py heldout rN` runs only those, to check
  that a round's gains carry over to tasks the fixes were not made for.
- **Regression task**: each round reruns one task that passed last time (a different one each round), so a fix that
  breaks something shows.
- **The confirm step** runs everything without caps: the sample and the caps only steer the work, they never crown a
  winner.

### What the caps cost

A capped task that would have passed in hour two counts as a failure. That is on purpose: a model that needs an hour of
thinking for a task it usually solves in ten minutes has a harness problem (overthinking), which is what the rounds are
for. The confirm step gives every model its uncapped best result.

### What it does not do

- No hosted model stands in for the local ones: the main failure (overthinking) is specific to the local models.
- The numbers of a single sampled round have wide error bars (`scripts/compare_runs.py`, `docs/23-error-bars.md`); a
  change is kept when it fixes the failures it targets without new ones, and judged for real in the confirm step.
- Speed numbers from parallel runs are not speed results: these benches measure each model's best result.

## Running it

```
cd ~/Code/colibri-poc
nohup .venv/bin/python results/fast_loop.py screen >> results/fast-loop.out 2>&1 &
.venv/bin/python results/fast_loop.py report
nohup .venv/bin/python results/fast_loop.py round r1 --models inkling-2-mini:26b-a5b-iq3,mlxvlm/inkling-2-mini-mlx-3bit >> results/fast-loop.out 2>&1 &
nohup .venv/bin/python results/fast_loop.py heldout r1 --models ... >> results/fast-loop.out 2>&1 &
```

Run names carry the phase (`agentic-v4-<model>-fast-r2`, `family … --tag <model>-fast-r2-hard`), so rounds never
overwrite each other. mini is paused only while a step runs; between steps it answers waiting requests first.

## Time

| Step | Estimate |
|---|---|
| Smoke (6 models) | ~1 h |
| Screen (4 models: 8 agentic tasks, family standard and hard, 20 general items) | ~4 h |
| Harness round 1 (2 models, all 16 dev tasks + assistant benches) | ~3-4 h |
| Rounds 2-4 (failures + regression) | ~1.5-2 h each, plus ~30 min reading failures and fixing between rounds |
| Held-out check | ~1 h |
| Confirm (full, no caps, 4 models) | ~19 h, overnight |

About a day and a half from start to a confirmed winner, against about a week before.
