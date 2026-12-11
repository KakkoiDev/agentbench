# Checking a model: does it work, then the quick tests

Owner, 2026-12-11: "make sure our way of checking models: does it work, then quick tests (including, does it handle
parallel requests). i want to make sure we document this well."

Every new model, build or engine goes through the same check before it gets any longer GPU time. One command runs it:

```sh
cd ~/Code/colibri-poc
.venv/bin/python benches/quick_check.py MODEL            # MODEL: an Ollama tag (lfm2.5:8b-a1b) or an engine id (llamacpp/majorana-1)
.venv/bin/python benches/quick_check.py report           # rebuild the table from every result so far
.venv/bin/python results/bench_queue.py add script "benches/quick_check.py MODEL"   # as a queue job, when benches are running
```

Run one model at a time on the GPU: never during a ladder or bench run (the speed numbers would be wrong and both runs
slower). Results: `results/quick-check/<model>.json`, the table in `results/quick-check/README.md`.

## The order

| Stage | Question | Time | Stops the check when |
|---|---|---|---|
| 0. Load | does the server start and load the weights? | seconds to minutes | the server does not start, or no answer within 15 min |
| **1. Works** | does it answer, right, in usable time, also with two requests at once? | 1-6 min | any part fails: the reason goes in the table, nothing else runs |
| **2. Quick tests** | how smart, how fast, how much memory, how long a window, parallel work, one agent task | ~15 min | never: every part is recorded |
| 3. After the check | the ladder's first rung, then the screen ([model-playbook.md](model-playbook.md)) | 5 min, then hours | the model does not beat or tie the leader |

### Stage 1: does it work

Three requests, each with a **2-minute wall-clock limit** (`WORKS_LIMIT_S`):

1. "Say OK." – any answer.
2. "What is 17*23? Answer with the number only." – must end in 391.
3. Two word problems **sent at the same time** – both must come back complete, ending in "Answer: <number>". How many
   are right is recorded, not required: that is smarts, measured in stage 2.

Each request gets 4000 tokens of room: a model that thinks or shows its working first must not be cut off. The full
answer is graded (the table keeps only its last 80 characters).

Why it exists: Majorana-1 on the llama.cpp-mach fork loaded fine, then read prompts at 0.5 tok/s. Without this stage the
check would have gone straight into 32k-token prompts and spent hours before failing. With it: stopped after 6 minutes,
reason "'Say OK.': too slow: 121.2 s (limit 120 s)".

What a failure looks like in the table's **Works** column:

| Works | Meaning | What to do |
|---|---|---|
| `yes` | passed stage 1 | read the rest of the row |
| `no: 'Say OK.': too slow` | an answer took over 2 min | check the server log: CPU fallback (ops not on the GPU), wrong `-ngl`, swap |
| `no: ... wrong answer` | answered, but wrong | template or tokenizer broken (garbage text), or quantized too far |
| `no: ... no answer` | empty answer | the thinking used all the room, or the template drops the answer: check `reasoning_content` |
| `no: two requests at once: ...` | fine alone, broken together | the server crashes, hangs or mixes up answers under load: do not serve it to mini |
| `-` | checked before 2026-12-11, when this stage did not exist | rerun if it matters |

### Stage 2: the quick tests

| Part | What | Recorded as |
|---|---|---|
| memory | the server process once loaded (idle) and its peak over the whole check | GB |
| speed | prompt reading at ~4k and ~32k tokens (fresh prompts), writing a ~500-token answer, thinking off | tok/s |
| window | a value hidden in ~4k and ~32k tokens of real code (3 questions) | 0-3 |
| smarts | 12 auto-graded questions at the model's own sampling: arithmetic and word problems, letter counting, 3 Python tasks run against hidden tests in a sandbox, a tool call, exact JSON, Japanese and French | 0-12, plus seconds and tokens per answer |
| parallel | 1, 2 and 4 different word problems at once, thinking off | total writing tok/s, seconds per request, answers right |
| agent | one real coding task (agentic-v1 bugfix-inventory) through agentbox, thinking high, 10 min | solved or not |

`--long` adds a ~96k-token prompt (memory and reading speed near the full window).

**Parallel requests.** The question is "does it serve several requests right", and then "does it get faster". Each level
runs even when it is above what the server takes at once (llama.cpp `-np`, Ollama's `OLLAMA_NUM_PARALLEL`, mlx servers
1): the extra requests wait their turn, and the table marks that level `q` (queued). So:

- `118 / 150 / 210 (7/7 right)`: the server works on several at once, total speed goes up.
- `118 / 60 q / 30 q (7/7 right)`: one at a time, every answer still right; total speed stays near one stream's.
- fewer right than sent, or errors: it breaks under load, even when stage 1 passed.

A level is skipped only when it would leave under 2 GB free on the Mac (`FREE_FLOOR_GB`), and the table says so. How
many requests a model should serve at once on this Mac: [19-model-concurrency.md](19-model-concurrency.md) and
`scripts/ollama-fit.py` (parallel requests follow memory).

## Adding a model that is not in Ollama

Add it to `benches/local_engines.py` `MODELS` under its engine. A model that needs another build of the engine names
that build's server with `bin`:

```python
'llamacpp/majorana-1': dict(path=str(Path.home() / 'models/majorana-1/Majorana-1.gguf'), reasoning=True,
                            bin=str(Path.home() / 'Code/llama.cpp-mach/build/bin/llama-server'), args=['--temp', '1.0']),
```

`reasoning=True` for a thinking model. The engine's port, window and flags come from `ENGINES`; `-np N` in `args` sets
how many requests it takes at once.

## Reading the table

- Compare models measured the same way: same engine and settings, or the difference is the setup, not the model.
- Ollama's writing speed shows 5000 on some older rows: not a real number; compute it from the answers (tokens /
  seconds) instead.
- Memory is the server's own process, not the whole Mac.
- The agent column is one task: run the ladder's first rung for the model's quirks (`benches/ladder.py MODEL --to=1`).
- A model behind the leader but with fewer of our improvements is **held for the owner**, with what is missing listed
  under the table ([model-playbook.md](model-playbook.md)).

## Tests

`tests/test_quick_check_gate.py` (run: `.venv/bin/python -m unittest tests.test_quick_check_gate`): stage 1 passes a
working model and fails, with the reason, a wrong answer, an empty answer, a server error, a slow answer (stopping at
the first), two requests that break when they overlap; long working is graded on the whole answer; parallel levels
above the server's slots run queued; a model that fails stage 1 never reaches the slow tests.

## Examples (2026-12-11)

| Model | Works | Why |
|---|---|---|
| llamacpp/majorana-1 (llama.cpp-mach, Metal and Vulkan builds) | no | "Say OK." over 2 minutes on both: its trellis weights have kernels only for CUDA and the CPU, so 5.3 GB of weights stay on the CPU (0.23 tok/s reading, 0.11 writing) |
| lfm2.5:8b-a1b (Ollama) | yes | each answer about 1 s; two at once in 6.5 s, both right. Then 9/12 smarts, 3/3 recall, parallel 115.5 / 119.6 q / 118.5 q tok/s (5/7 right: the Ollama daemon serves one request at a time, so total speed stays flat) |

Full write-up of the Majorana-1 case: [majorana-1-on-mac.md](majorana-1-on-mac.md).

Fixes the first real runs found (2026-12-11), each with a test: the two-at-once requests had only 200 tokens and the grade
read the first 80 characters (LFM's working was cut); stage 1 asked for right word-problem answers, which is smarts, not
"does it work" (now: complete answers; how many are right is recorded); the recall test gave Ollama models 60 tokens, so
LFM answered empty (0/3; 3/3 with room).
