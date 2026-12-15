# Recovery regressions

Two **model coding** tasks distilled from the Nav/Agentbox failures. Both use only
Python's standard library, so a missing Textual installation cannot hide a failure.
This is a framework-style reproduction, not a real Textual integration benchmark.

| Task | Broken / hidden assertions | Reference / hidden assertions | Detects |
|---|---:|---:|---|
| framework-title | 1/9 | 9/9 | Descriptor shadowing causes constructor recursion; keys must actually update rendered state, clamp selection and quit |
| check-barrier | 2/9 | 9/9 | Post-edit check must be the only next action; recording a completed check must not rearm it; persistence preserves retries and baseline |

Validate fixtures without calling a model:

```sh
.venv/bin/python benches/recovery-v1/tasks.py
```

Run a real coding agent when the GPU is free (three repeats before a model claim):

```sh
.venv/bin/python agent_bench.py run --bench recovery-v1 \
  --name flint-high-recovery-r1 --model ollama/flint-1.1:40b-ud-q3_k_xl-agentbox-c32k \
  --thinking high --harness agentbox
.venv/bin/python scripts/collect_local_ai.py
```

## Actual Agentbox controller coverage

```sh
.venv/bin/python harness_recovery_bench.py --agentbox-repo ../agentbox \
  --out results/recovery-controller-r1
.venv/bin/python scripts/collect_local_ai.py
```

Requires Node, Pi on PATH and Agentbox's installed development dependencies. This
runs the original tests in that checkout: no duplicate implementation. Revision,
dirty flag, tracked diff digest, test digests, argv, duration, raw TAP and counts
are retained. A missing Pi (skipped tests), missing TAP totals, timeout or failed
assertion makes the run fail. `AGENTBOX_LIVE_*` overrides are removed so the
scripted suite cannot accidentally launch a real model. No GPU lock is needed.

The five selected files cover continuation restoration, native/tool inventory,
bounded source reads/search, check ordering, durable retry/boundary budgets,
malformed JSON, stale diagnostics, and real Pi provider integration with scripted
responses. **Passing these does not establish that Flint can solve the task.**

For the existing actual Textual + live-provider case, run Agentbox's
`tools/bench-continuation-repair.mjs` separately using a Python with Textual and an
explicit model ID; read that tool's settings first. Serialize it with other GPU
jobs using `.bench.lock`. Do not substitute the simplified framework score for it.

## Validation on 2026-12-15

Agentbox `688a952`: **69/69 controller tests**, zero skipped, 6.31 seconds. The
checkout had only an untracked dependency symlink. Both coding references passed
9/9 assertions; both originals failed. **No live model run in this change**:
the owner already had an active Nav session.

`make test`: 156 tests, three failures, one error, eight skips. The four unrelated
failures also reproduce when the new test module is excluded: unavailable local
GLM installation, absent private completed-quality results (two tests), and a
lock-holder fixture mismatch. These environment-dependent checks are not counted
as a passing full suite. Raw controller artifacts stay in private `results/`.

The required collector was run, but this clean checkout has no historical raw
model results. Its empty-scoreboard regeneration was discarded, preserving the
published results. Controller results are intentionally outside model rankings.
