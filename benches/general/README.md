# general-v1: accuracy outside our own tasks

Added on 2026-12-04 to answer one question before changing a model or its harness: does the change cost accuracy
in general, not only on the tasks it was tuned for?

| Suite | Items | What it checks | Graded by |
|---|---|---|---|
| GSM8K (`gsm8k.jsonl`) | 150 | grade-school math word problems | the final number |
| HumanEval+ (`humaneval.jsonl`) | 80 | writing a Python function | HumanEval+'s extra tests, run in a sandbox with no network |
| MMLU-Pro (`mmlu.jsonl`) | 210 (15 per subject, 14 subjects) | knowledge and reasoning, 10 options | the letter |
| IFEval (`ifeval.jsonl`) | 150 | following format instructions | strict checks (`ifeval_checks.py`) |

The samples are fixed (`prepare.py`, seeded), so every model and every variant gets the same items. They come from
openai/gsm8k (MIT), evalplus/humanevalplus (Apache-2.0), TIGER-Lab/MMLU-Pro (MIT) and google/IFEval (Apache-2.0);
the downloaded files stay in `raw/`, which is not in git. IFEval's `language:response_language` has no check here
(it needs a language detector), so prompts using it are not sampled.

## Running it

```bash
.venv/bin/python general_bench.py run --model ollama/inkling-2-mini:26b-a5b-nvfp4 --name baseline --limit 30
.venv/bin/python general_bench.py run --model ollama/inkling-2-mini:26b-a5b-nvfp4 --name rules-off --env PI_KEEP_GOING_RULES=off
.venv/bin/python general_bench.py run --model mlxvlm/inkling-2-mini-mlx-3bit --driver api --name bare
.venv/bin/python general_bench.py report
```

- `--driver pi` (default): each item is one `pi -p` run with agentbox's harness parts for the model, in the coding
  bench's sandbox. This measures what agentbox gives a person, so harness settings can be compared (`--env`,
  `--thinking`, `--harness bare`).
- `--driver api`: the model alone through its OpenAI-style endpoint, for changes to the model itself (another
  quantization, steering, an edited weight), where the harness must stay out of it.
- `--limit N` takes N items spread through each suite (MMLU-Pro is sorted by subject).

`test_general.py` checks the grading with no model: HumanEval+'s reference solutions pass in the sandbox and wrong code
fails, answers are read from typical replies, and each IFEval check accepts a right reply and refuses a wrong one.

## Drift check

`drift_check.py` (MLX builds, run in mlx-vlm's environment) compares a model with a changed version of itself, word by
word, on our own text: Go, Python and JS code, docs, and mini's English, Japanese and French requests. It reports the
loss per token and the KL divergence between the two predictions (0 = no change). It is the most sensitive sign of
collateral damage, and takes minutes. A change is a Python file with `apply(model) -> undo()` (`variants/`;
`variants/identity.py` must give KL 0).

## Held out

A change tuned on some tasks is judged on others:

- **Tuned on:** agentic-v6, the overthink bench's tasks (agentic-v4 calc-evaluator, ics-recurrence, busy-intervals) and
  `--limit` runs of this bench.
- **Judged on:** the full general-v1, agentic-v1, v2, v3 and v5, coding-v2, and mini's benches (mini, family,
  calendar), two runs each; plus the drift check for a change to the model itself.

A change goes into agentbox (or into a model build) only with a measured gain there and no loss beyond run-to-run noise.
