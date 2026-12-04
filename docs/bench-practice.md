# How models are benched here

The owner's practice, set on 2026-12-04: "from now on we do quick benches on new models, like it we get to experiment
on many of them" and "now we run a smoke; if requested, we smoke with harness auto-improve; if requested, run full bench
on the best identified models". One command, `agentbench` (bin/agentbench, linked from ~/.local/bin; `agentbench help` is written for people and
LLM agents alike), three levels:

| Level | When | Command | What it runs | Time |
|---|---|---|---|---|
| 1. Smoke | every new model, by default | `agentbench smoke MODEL` | the smoke test, then the quick screen | ~1 h a model |
| 2. Improve | only when asked | `agentbench improve MODEL` or `auto` | the harness auto-improvement loop | ~4-8 h |
| 3. Full | only when asked | `agentbench full MODEL` or `auto` | every bench, uncapped, best mode | ~14 h (MLX) to ~24 h (Ollama) a model |

`auto` = the best model of the screens, and the next one if it is within 5 points. `agentbench status` shows what runs and every result,
`agentbench models` the model ids, `agentbench log` the logs, `agentbench stop` stops the runners safely (mini resumed). Logs: `results/pipeline.out`, and each level's own (`fast-loop.out`, `auto-harness.out`,
`resume-benches.out`).

## The queue

`agentbench smoke/improve/full` add an entry to `results/queue.json`; one worker (`results/bench_queue.py`) runs the
entries in order, one at a time, so two commands can never start together. `agentbench queue` shows the running entry
(how long so far, about how long left, the step and the bench jobs running now; for improve, the attempt, best score and
strikes) and what waits, with estimates. `agentbench cancel ID` removes a waiting entry; `agentbench stop` stops the worker
and the running entry, which waits again first in line; `agentbench start` resumes. An improve run is one entry from its
baseline to its held-out check: nothing else starts in the middle of it.

## 1. Smoke: is it set up right, and is it worth more time?

**Smoke test** (`resume_benches.smoke`, results in `results/smoke-setup.json`): the model is on disk, its window is right,
its server loads (time), it answers a known question with thinking off, and 2 GSM8K items pass through pi and agentbox
as the benches run them; the peak memory is recorded. A model that fails gets no benches until its setup is fixed.

**Quick screen** (`fast_loop.py screen`): the same sample for every model, so models compare: 8 coding tasks (2 of each of
agentic-v1..v4, 3 at a time, thinking time capped), mini's family standard and hard suites, 20 general-v1 items. The
held-out tasks never run here.

The screen answers one question: does this model stick out? Most models stop here. New contenders are scouted every
week (Mondays) and go through this level once their download is approved.

## 2. Improve (on request): make the harness get the most out of it

`auto_harness.py` (details in `docs/fast-harness-loop.md`): a baseline on a fixed set (16 dev coding tasks, 20 general
items), then an improver reads every failure and makes one general harness change, the same set runs again, a gain is
kept, no gain is reverted. Two attempts without a gain: stop. The best harness then runs the held-out tasks. It works on
agentbox's development copy (branch `auto-harness`); the installed agentbox changes only by a release, after level 3
confirms the gain.

Every failure is boxed harness / bench / model: harness causes are what the loop fixes, bench causes are fixed in the
bench, model causes are kept for changing the model itself.

## 3. Full (on request): the real numbers for the best models

`resume_benches.full_jobs`: every bench, no time caps beyond the 4-hour safety limit, best mode (thinking at the model's
highest, agentbox's harness, test-yourself instructions): mini's assistant benches (family standard, hard and expert,
calendar, mini en and lang), agentic-v1..v6, general-v1 complete, and for Ollama models the vision, media, Penpot and
music-code benches. Shortest jobs first. These are the numbers a model is ranked on.

## Rules every level follows

- One GPU job at a time; a runner waits for another to finish (`pipeline.py` checks for running bench runners).
- mini is paused only while a step runs; between steps it answers waiting requests first (up to 30 minutes).
- A finished job is never run again (its marker or result exists), so any level can be stopped and started again.
- Each level and round writes under its own run names (`…-fast-screen`, `…-fast-auto-a2`, `…-full`).
- Downloads of new models need the owner's OK; hosted DeepSeek only off-peak.
- Speed numbers from parallel runs are not speed results: these benches measure each model's best result.
