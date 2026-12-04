# Getting the most out of Inkling 2 Mini on a 32 GB Mac

A running account of work on agentbench, agentbox and Minimaton, started 2026-12-03. **Goal:** the best results
Thinking Machines' Inkling 2 Mini (26B total parameters, mixture of experts) can give as a local coding agent and as
mini, Minimaton's assistant. The order: the harness first, then the model itself. A change counts only when it
shows a measured gain on benchmarks it was not tuned on. If an edited model ends up substantially better, it will be
proposed on Hugging Face with links to these benches and the harness.

**Status:** the harness round and the first model round are queued (see [Where it stands](#where-it-stands)); results
will be added below as they land.

## Setup

- **Mac:** Apple M6, 32 GB.
- **pi coding agent:** 1.1.
- **agentbox:** pi in a macOS sandbox, set up per model from bench results ([agentbox](https://github.com/KakkoiDev/agentbox),
  [ai-core](https://github.com/KakkoiDev/ai-core)).
- **The three builds:**

| Build | Runtime | Memory | Reading a prompt | Writing |
|---|---|---|---|---|
| 4-bit NVFP4 (official) | Ollama, MLX runner | 23 GB | 986 tok/s | 36.5 tok/s |
| 3-bit IQ3_S GGUF (ISTA-DASLab, Ollama's Inkling format) | Ollama, llama.cpp | 13 GB | 203 tok/s | 30.6 tok/s |
| 3-bit MLX (VisualInference, GPTQ-style experts, 8-bit attention) | mlx-vlm 0.8.2 | 11.7 GB | 532 tok/s | 28.2 tok/s |

Measured on the same 11.7k-token prompt, all at a 128k-token window.

## What we found and fixed

### 1. The 3-bit's "output limit" was a 32k window

On agentic-v6 the 3-bit solved 0 of 3 tasks: 1 of 32 tests on regex-engine, 1 of 45 on toml-errors, 0 of 33 on cron-dst.
Its turns ended at what looked like the output limit, after about 28k tokens of thinking. In fact Ollama serves GGUF
models at 32,768 tokens unless the model sets `num_ctx`: thinking plus the task filled the window. In one task pi
compacted the conversation mid-task, and later turns had no room left to answer.

**The fix:** `PARAMETER num_ctx 131072` with `PARAMETER num_batch 128`. With the default batch of 512, a 128k window
needed a 15.5 GB compute buffer and spilled onto the CPU. With 128, the buffer is 3.3 GB and the model stays 100% on
the GPU, at the same writing speed and 7% slower prompt reading. The 4-bit (MLX runner, no window set, so pi saw
1M tokens) got the same 128k, so both builds are compared fairly.

### 2. A cut-off turn made the model start over

pi ended a task when a turn stopped at the limit without acting.
- **agentbox 0.3.0:** a part, `keep-going`, follows such a turn with "act on what you have", for every model.
- **0.3.1:** the note also carries the last 4,000 characters of the cut turn's thinking. With a bare note, the model
  re-read the files and thought the same ~100k characters again, three times on regex-engine.

### 3. agentbox ran Inkling without thinking

pi lets a model think only when its config says it can. agentbox's Ollama entries never said so, so `-t high` was
silently ignored, and pictures never reached the model either. The benches set this themselves, so their results stand.
**Fixed in ai-core 0.5.2 / agentbox 0.4.0:** each model's thinking, images and window now come from Ollama.

agentbox 0.4.0 and 0.4.1 also reworked the command line, checked against Claude Code, Codex CLI, Gemini CLI, aider,
opencode, goose and crush:
- short model names (`-m nvfp4`);
- `-c` / `-r` reopen the session on its own model;
- a default model set from a menu (`agentbox use`), and no guessing in scripts;
- thinking defaults to high (the benches' level);
- a one-line summary at start;
- `--sandbox workspace|net|off`;
- `agentbox help [command]`.

### 4. Measuring cleanly

- **Quiet runs:** every bench job waits until nothing else uses the GPU (no ComfyUI job, SuperCollider render or
  other model), then logs how many minutes something else was busy.
- **A run stops only when its harness changes** (the parts and a hash of their code), not on any new agentbox version.
- **mini's benches had run without skills since 2026-11-17.** mini's sandbox reads nothing in the home folder but its
  state folder, so the bench's mini had no skills at all. The bench now copies the skills into its state folder.

  The same check found three skills that never reached mini in production either: calendar, minimaton-code and
  supercollider. Their YAML front matter had `: ` in a plain value, so pi dropped them without a word. Their headers
  are fixed, and a test now checks every skill's header.
- **mlx-vlm's output cap is 2,048 tokens when a request names none, and pi names none.** The bench server is started
  with 131,072, like the Ollama builds' window.
- **"Thinking off" on mlx-vlm:** Inkling's template thinks at effort 0.9 unless told otherwise. The bench's provider now
  sends `reasoning_effort: "none"` for off, which the template turns into effort 0.

## Results so far

| Bench (128k, quiet) | 3-bit GGUF | 4-bit NVFP4 |
|---|---|---|
| mini calendar (13 cases) | 12/13 | 12/13 |
| …with the calendar skill's language fix (the failing case, rerun) | pass | pass |
| agentic-v4 (5 tasks, 52 hidden tests) | 4/5, 51/52, 64 min | 4/5, 51/52, 39 min (overthink bench, budget rule) |
| agentic-v6 (8 tasks) | running | queued |

Both builds failed the same calendar case: asked in French to add yesterday's meeting, they pasted the tool's English
line and never said it was past. **The fix went into the calendar skill:** `cal.py` now flags a past event, and the skill
asks for dates in the person's language.

## Overthinking: what it is made of

We analysed 23 long thinking turns from the 3-bit (1.7M characters). The categories are rough and overlap:

| Content | Share |
|---|---|
| Quoting and re-reading the spec and the tests | ~40% |
| Writing code in its head (never put in a file) | ~19% |
| Tracing examples by hand | ~18% |
| Sentences opening with doubt ("Hmm", "Wait", "Actually") | ~5% of lines; "Hmm" alone 3.6 per 1,000 words |
| Literal repetition | almost none |

It is not looping. It **deliberates instead of experimenting**: work a test run would settle in a second (does this
memo table fit in memory?) takes thousands of characters of thought.

**Already measured** (overthink bench: 4-bit, the 3 agentic-v4 tasks overthinking lost):

| Approach | Result |
|---|---|
| None | 2/3, 24/34 tests |
| Prompt rule "Thinking budget" (~300 words before each action) | 3/3, 34/34 (3 runs) |
| Prompt rule "Ship, then improve" | 3/3, 34/34 (2 runs) |
| Thinking "low" | 2/3 (2 runs) |
| Hard cap that stops the turn at 40k characters (with or without carried thinking or a summary) | 0–1/3 |

The two prompt rules are in agentbox for Inkling. The hard cap failed because aborting a turn throws its thinking away.

## Benchmarks used to judge a change

- **Our own:**
  - agentic-v1 to v6: 43 tasks, about 400 hidden tests;
  - coding-v1 and v2;
  - mini's suites (mini, family, calendar);
  - Penpot, media and music-code.
- **general-v1** (`benches/general`), added to catch accuracy loss outside our tasks: GSM8K (150), HumanEval+ (80, its
  tests run in a sandbox with no network), MMLU-Pro (210, 15 per subject) and IFEval (150, strict checks). There are two
  ways to run it: through pi with agentbox's harness, to compare harness settings; or the model alone, to compare
  changes to the model.
- **Drift check** (`benches/general/drift_check.py`): a changed model against itself, word by word, on our own code,
  docs and mini's requests (loss and KL divergence).
- **Held out:**
  - tuned on agentic-v6 and the overthink tasks;
  - judged on the full general-v1, agentic-v1, v2, v3 and v5, coding-v2 and mini's benches (two runs each), plus the
    drift check;
  - a change ships only with a gain there and no loss beyond run-to-run noise.

## Where it stands

1. **Harness round** (queued after the 3-bit's agentic-v6). The 4-bit runs general-v1 through pi, 30 items per suite, in
   four variants: agentbox's harness at thinking high; without the two prompt rules; at thinking medium; and no harness.
   The winner is then confirmed on the held-out coding benches.
2. **Model round 1** (MLX 3-bit, chained after the harness round):
   - the drift baseline (plus a do-nothing change that must give KL 0);
   - the steering direction, built from the tuning set's thinking (23.6k deliberating against 9.7k executing sentences);
   - two changes, each measured for drift and on general-v1 against the model as it is:
     - **doubt words held back:** "Hmm", "Wait" and "Actually" scored lower, which suppresses them;
     - **steering away from deliberating:** that direction taken out of layer 18's output, outside the model's loop
       over layers 6–17.
3. **Then:** tune the strength, judge on the held-out set, and bake a winning change into the weights.

## Reproducing

Everything is in [agentbench](https://github.com/KakkoiDev/agentbench) (branch `coding-benches`):
- `general_bench.py`, `agent_bench.py`, `dropbox_bench.py`;
- `benches/general/` (samples, checks, drift check, variants, steering builder, variant server);
- `results/*.py` (the queues).
