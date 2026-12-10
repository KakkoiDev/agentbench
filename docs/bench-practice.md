# How models are benched here

The owner's practice, set on 2026-12-04: "from now on we do quick benches on new models, like it we get to experiment
on many of them" and "now we run a smoke; if requested, we smoke with harness auto-improve; if requested, run full bench
on the best identified models". One command, `agentbench` (bin/agentbench, linked from ~/.local/bin; `agentbench help` is written for people and
LLM agents alike), three levels:

| Level | When | Command | What it runs | Time |
|---|---|---|---|---|
| 1. Smoke | every new model, by default | `agentbench smoke MODEL` | the smoke test, the setup smoke of every bench, then the quick screen | ~1.5-2.5 h a model |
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

## 0. Quick check: the gate every new model goes through first (2026-12-07)

`benches/quick_check.py MODEL` (~15 min, a queue script job): 12 graded questions, memory, speed, 32k recall and one agent
task; the table is `results/quick-check/README.md`. Only a model that beats the leader there goes on to the levels below.
Why and what comes next: [model-playbook.md](model-playbook.md); where candidates come from: [scout.md](scout.md).

## Extended: the app ladder (2026-12-07), only for the most promising models

`results/app_ladder.py MODEL`: whole apps of increasing difficulty (benches/app-ladder: todo 20 tests, weather 24, CLI 21,
REST API 27, shop 36, legacy codebase 21), each with milestones, to see where a model stops on long tasks and why (timed
out, stopped early, never started the app, few tool calls, overthinking). Stops after two weak levels in a row. Results:
results/app-ladder/README.md.

## 1. Smoke: is it set up right, and is it worth more time?

**Smoke test** (`resume_benches.smoke`, results in `results/smoke-setup.json`): the model is on disk, its window is right,
its server loads (time), it answers a known question with thinking off, and 2 GSM8K items pass through pi and agentbox
as the benches run them; the peak memory is recorded. A model that fails gets no benches until its setup is fixed.

**Setup smoke** (`results/bench_smoke.py`, results in `results/bench-smoke.json`; the owner, 2026-12-06: "I want to have
the smoke bench fully run on every new model before we start any other benches, so we know if something is missing and
we can fix it"): every bench of the full bench that the screen does not run (family expert, calendar, mini en and lang,
agentic-v5/v6, and for Ollama models vision, music-code, media, Penpot) runs one short case, 10 minutes at most. It checks
the setup, not the model: a wrong answer still counts as set up; a crash or error (a server down, a missing setting,
tool or port) does not. The calendar case adds an event through the calendar skill, the case that would have caught the
skill-settings bug of 2026-12-04 before a night of benches. `agentbench status` lists what is broken.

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

- Nothing longer starts on a model before its smoke has fully run: `improve` and `full` first run the smoke of any model
  not smoked yet (and `full` the setup smoke of every bench); a model whose smoke fails is skipped, the others go on.
- A bench whose setup smoke failed is skipped for that model in the full bench (the rest run) until it is fixed and
  smoked again.
- A failure never stops the line: a failed job is followed by the next; after a failed job the model is checked again
  (the smoke test), and if it no longer answers, the rest of its jobs wait for the next run while the other models'
  jobs go on. A failed queue entry is followed by the next entry.

- One GPU job at a time; a runner waits for another to finish (`pipeline.py` checks for running bench runners).
- mini is paused only while a step runs; between steps it answers waiting requests first (up to 30 minutes).
- A finished job is never run again (its marker or result exists), so any level can be stopped and started again.
- Each level and round writes under its own run names (`…-fast-screen`, `…-fast-auto-a2`, `…-full`).
- Downloads of new models need the owner's OK; hosted DeepSeek only off-peak.
- Speed numbers from parallel runs are not speed results: these benches measure each model's best result.
