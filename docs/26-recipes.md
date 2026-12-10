# Recipes: thinking less, smoke tests, new models, agents, routing, the VM

Owner, 2026-12-09: "document our thinking reduction strategies, smoke tests, self improving check list for new models,
etc... make it a doc full of useful recipes". Copy-paste commands, what each one measured on our models, and the traps we
fell into. The pipeline and the speed/memory techniques are in [model-playbook.md](model-playbook.md); the thinking
bench's design is in [25-think-less-training-bench.md](25-think-less-training-bench.md). Run everything from
`~/Code/colibri-poc` with `.venv/bin/python`, and anything that uses the GPU through the queue (recipe 7.1).

Contents: 1. [New model checklist](#1-new-model-checklist) · 2. [Smoke test](#2-smoke-test-quick-check) ·
3. [Thinking less](#3-thinking-less) · 4. [Speed for free](#4-speed-without-losing-accuracy) ·
5. [Agent failures](#5-diagnosing-agent-failures) · 6. [Routing](#6-routing-a-request-to-the-right-model) ·
7. [Bench operations](#7-bench-operations) · 8. [AgentBox VM and traces](#8-agentbox-the-vm-and-traces) ·
9. [Publishing](#9-publishing-results) · 10. [Traps](#10-traps-we-fell-into)

---

## 1. New model checklist

The self-improving loop: every step either adds a measured gain to the model's profile or is recorded as "no gain".
One change at a time, on the same items, and a held-out check before anything is called better.

- [ ] **Download only on the owner's "download now".** Note the source repo, quantization and file size.
- [ ] **Register it.** Ollama: a Modelfile with `num_ctx`, `num_batch 128` and the card's sampling. llama.cpp:
      an entry in `benches/local_engines.py` (`path`, `reasoning=True` for thinking models, `ctx`, `args`):
      ```python
      'llamacpp/lfm2.5-8b-a1b': dict(path=str(M / 'gguf/lfm2.5-8b-a1b-q4_k_m.gguf'), reasoning=True, ctx=131072,
                                     args=['-np', '4', '-kvu']),
      ```
      `-np 4 -kvu` gives 4 parallel slots on one shared cache (needed for fan-out, recipe 3.6). Smaller `ctx` if it
      does not fit (TwIL ran out of Metal memory at 4 × full context without `-kvu`).
- [ ] **Card sampling as the server default** when the client sends none (pi sends none): llama.cpp `--temp 0.2` etc.
      in `args`, or a variant entry (`lfm2.5-8b-a1b-t02`). Otherwise llama.cpp samples at its own 0.8.
- [ ] **Smoke:** `benches/quick_check.py MODEL` (recipe 2). Gate: smarts + agent at least the leader's, fits in memory.
- [ ] **Agent ladder, rung 1:** `benches/ladder.py MODEL --to=1` (recipe 5.0, ~5 minutes). The fastest way to see the
      model's quirks and the harness's gaps: every failure is sorted into harness signals and model quirks. Fix the
      harness signals before anything else; a model that cannot pass rung 1 (one-line fixes) cannot do agent work.
- [ ] **Harden:** `benches/harden.py MODEL` (recipe 3.8): the full agent ladder (recipe 5.0), every thinking technique
      the engine allows, then the speed stage, then `profiles/<model>.json` with the most accurate, fastest config.
- [ ] **Climb the ladder** after each harness change: fix what the report puts in the harness box, run the rung again,
      move up a rung only when it is passed (recipe 5.0). Only then spend hours on agentic v1-v4.
- [ ] **Held-out check** of the chosen config against the baseline (recipe 3.9). Not done = not proven.
- [ ] **Agent benches:** `benches/engine_agent.py` on agentic v1-v4 (recipe 5.1). A model can win the reasoning set and
      fail every agent task (LFM: 22/22 tuned on reasoning, 0/20 agent tasks).
- [ ] **Diagnose failures from the run logs** before changing anything (recipe 5.2), then one harness change at a time.
- [ ] **Map it to routing values** it is good at (recipe 6), score the classifier if it is a candidate.
- [ ] **Publish** the numbers (recipe 9) and update the memory/docs with what was learned.

---

## 2. Smoke test (quick check)

```sh
.venv/bin/python results/bench_queue.py add script "benches/quick_check.py llamacpp/lfm2.5-8b-a1b llamacpp/lfm2.5-8b-a1b-t02"
.venv/bin/python benches/quick_check.py MODEL --parallel-only   # only the parallel-work test, on an older check
```

The whole check, stage by stage, with how to read each failure: [checking-a-model.md](checking-a-model.md).

**Stage 1, does it work** (1-6 min): "Say OK." and 17*23 right, each within 2 minutes, then two requests at once both
right. A model that fails stops here, with the reason in the table's Works column (Majorana-1: too slow).

**Stage 2, the quick tests**, ~15 minutes (results: `results/quick-check/<model>.json`, table in its README):

| Part | What | Example (LFM2.5-8B-A1B, t0.2) |
|---|---|---|
| smarts | 12 graded questions: math, logic, 3 Python tasks with hidden tests, a tool call, exact JSON, ja/fr | 10/12 |
| window | a value hidden in 4k and 32k tokens of code, 3 questions | 3/3 |
| speed | read 4k / 32k (tok/s), write ~500 tokens (tok/s) | 2190 / 121.7 |
| memory | the server process once loaded and at peak (GB) | 7.6 peak |
| parallel | 1, 2, 4 requests at once: total tok/s, latency, right answers | 6/7 right |
| agent | agentic-v1 bugfix-inventory through agentbox | not solved |

Read it with care (all found the hard way):
- **Ollama's writing speed is recorded as 5000**: compute it from the coding answers (tokens / seconds) instead.
- **Memory is the server's own process**, not the Mac. Compare runs measured the same way only.
- **A thinking model needs room in short-answer tests.** The recall test gave 60 tokens; llama.cpp templates (Flint)
  ignore `reasoning_effort: none`, the thinking ate the 60 tokens, the answer was empty: Flint 0/3 on llama.cpp vs 3/3 on
  Ollama. Fixed 2026-12-09 (4000 tokens for thinking engine models).
- **The parallel test runs every level**: above what the server takes at once (`-np`, Ollama's setting) the requests
  queue and the table marks the level `q`; only a level that would leave under 2 GB free is skipped (since 2026-12-11;
  before, levels above the server's slots were skipped).
- **The agent part is one 10-minute task and says only solved or not.** For the model's quirks run the ladder's first
  rung too (`benches/ladder.py MODEL --to=1`, recipe 5.0): five 1-minute tasks, ~5 minutes, with a report of what went
  wrong and whose fault it is.

---

## 3. Thinking less

All through **think-proxy** (`benches/think_proxy.py`), an OpenAI-compatible proxy that applies a profile to every
request. Caps, nothink and loop closing need a **llama.cpp** upstream (they continue an assistant turn; Ollama cannot);
sampling, system text, logit bias and fan-out work on any server.

```sh
.venv/bin/python benches/think_proxy.py --upstream http://127.0.0.1:8090/v1 --profile profiles/llamacpp-flint-1.1-q3.json --port 8097 --log run.jsonl
```

Measured on the think-less-v1 dev items (22 per seed; TwIL ran 2 seeds = 44):

| Technique | Profile key | Flint 1.1 Q3 | LFM2.5-8B-A1B | TwIL-8B | Inkling 2 Mini IQ3 |
|---|---|---|---|---|---|
| baseline | | 21/22, 63.6 s | 20/22, 20.4 s | 40/44, 162 s | 20/22, 187 s |
| concise prompt | `system_append` | 19/22, 56.4 s | 21/22, 21.5 s | 42/44, 151 s | 20/22, 117 s |
| cap 4k | `think.cap_tokens: 4000` | **22/22, 31.8 s** | 20/22, 19.2 s | 41/44, 94 s | (stopped) |
| cap 2k | `think.cap_tokens: 2000` | 21/22, 20.3 s | 20/22, 16.7 s | 41/44, 87 s | |
| cap 1k | `think.cap_tokens: 1000` | 20/22, 27.3 s | 19/22, 13.9 s | 41/44, 82 s | |
| no thinking | `think.nothink` | 19/22, 15.3 s | 18/22, 4.5 s | 38/44, 25 s | |
| "Wait" penalty | `logit_bias` | 21/22, 53.9 s | 20/22, 25.4 s | 40/44, 139 s | |
| effort low | `chat_template_kwargs` | | | 37/44, 8 s | |
| fan-out 4, keep 1 | `fanout: {k:4, m:1}` | (1 slot) | **22/22, 12.9 s** | 42/44, 89 s | (1 slot) |
| fan-out + cap 2k | both | | 21/22, 11.1 s | **42/44, 56 s** | |

### 3.1 Cap the thinking (s1-style budget forcing)
`{"think": {"cap_tokens": 4000}}`. When the thinking passes the cap, the proxy stops the stream and sends the request again
with the thinking so far plus a close ("...time to answer.") as an assistant prefill, so the model answers from what it
has. **The template's end tag must be inside the prefilled reasoning** (`think.end_tag`, default `</think>`), or
llama.cpp keeps thinking. Best single technique for Flint (twice as fast, one more right). Try 4k, 2k, 1k.

### 3.2 No thinking
`{"think": {"nothink": true}}`: the assistant turn starts with an empty, closed thinking block. Fastest, always loses 2-4
items on reasoning; fine for chat and classification.

### 3.3 Concise prompt
`{"system_append": "Think efficiently: reason only as much as the task needs, do not re-check steps that are already
settled, do not restate the problem, then give the answer."}`: halves Inkling's thinking at equal accuracy; does little
for models that already think briefly.

### 3.4 Penalize hesitation words
`{"logit_bias": {"Wait": -3, " Wait": -3, " Hmm": -3, " Alternatively": -3}}` (words resolved to token ids on the
upstream). Small effect; never the winner so far.

### 3.5 Template switches
`{"chat_template_kwargs": {"reasoning_effort": "low"}}` (TwIL) or `{"enable_thinking": false}`. Check the template
actually reads it: Flint's ignores `reasoning_effort`.

### 3.6 Fan-out (short-m@k)
`{"fanout": {"k": 4, "m": 1}}`: the same request 4 times at once on 4 slots; the first finished answer wins, the rest
are cancelled. The short answer is usually the right one, and 4 slots write ~1.7× more tokens/s in total than 1 (TwIL
68 vs 27 tok/s; LFM 208 vs 123). Needs `-np 4 -kvu` and memory for 4 caches; run the bench at `--parallel 1` so the 4
branches have the slots. With `m > 1` the answers are voted (tool calls, then the last `Answer:` line, last number, last
line). **LFM's best: 20/22 at 11.8 s on held-out items vs 16/22 at 55 s by default.**

### 3.7 Loop closing
`{"think": {"loop_repeats": 3}}`: the same sentence 3 times in the thinking closes it like a cap.

### 3.8 Let harden.py try them all
```sh
.venv/bin/python results/bench_queue.py add script "benches/harden.py llamacpp/flint-1.1-q3"
.venv/bin/python benches/harden.py MODEL --only=baseline,cap-2k --seeds=2     # a subset, more seeds
```
It smokes the model, runs every config the engine allows (one at a time; a config already run is skipped), then the
**speed stage** (recipe 4), and writes `profiles/<model>.json`: `best`, `serve` (which file/server to run) and
`profile` (what think-proxy loads), plus every config's numbers and the keep-rule verdicts.
Pick rule (owner: "best speed while having best accuracy"): **most items right, then fastest**.

### 3.9 Confirm on held-out items
```sh
.venv/bin/python benches/think_less.py run llamacpp/lfm2.5-8b-a1b --config fanout-k4-m1 --split held --parallel 1 \
  --set '{"sampling":{"temperature":0.2},"fanout":{"k":4,"m":1}}'
.venv/bin/python benches/think_less.py run llamacpp/lfm2.5-8b-a1b --config baseline --split held --set '{"sampling":{"temperature":0.2}}'
.venv/bin/python benches/think_less.py report
```
Keep rule (doc 25): accuracy holds (at most 1 item fewer) and thinking drops 20%+, or accuracy rises. Held-out items are
never used to pick.

---

## 4. Speed without losing accuracy

The speed stage of harden.py reruns the most accurate config **with fan-out** (when the server has 4 slots) and **on
each faster variant** of the same model listed in `SPEED_VARIANTS` (a smaller quant, speculative decoding), same seeds.
A variant that loses an item is not used.

| Model | Variant | Result |
|---|---|---|
| TwIL-8B | IQ3_M file (4.1 GB vs 5.4 GB) with fan-out + cap 2k | 42/44 at 51.5 s: **chosen** (Q4: 55.8 s) |
| Flint 1.1 | n-gram speculative decoding (`--spec-type ngram-mod`) | lost an item (21/22): not used |

---

## 5. Diagnosing agent failures

### 5.0 The agent ladder: minutes per loop instead of hours

Owner, 2026-12-10: "the loops are too long, we need to have faster iterations. make 1 minute tests, see if it works, fix
issues and iterate. when 1 min is ok, make 2 min test, all the way to 5 min tasks", then "i want to have this kind of
model hardening for every new models to detect harness issues and model quirks quickly".

A round of agentic v1-v4 takes 2-4 hours and moves by 0-3 tasks between runs of the same harness (LFM: 0, 3, 0 in a
row), so a fix cannot be judged on one round. The ladder gives a verdict in minutes:

```sh
.venv/bin/python benches/ladder.py MODEL                    # climb rungs 1..5 (2 runs each), stop at the first not passed
.venv/bin/python benches/ladder.py MODEL --to=1             # the smoke: rung 1 only, ~5 minutes
.venv/bin/python benches/ladder.py MODEL --from=2 --to=2 --agentbox ~/Code/agentbox-main/bin/agentbox.mjs   # one rung, a harness checkout
.venv/bin/python benches/ladder.py --report results/ladder-2m-*-0910-*   # read runs already made (no model call)
```

| Rung | Tasks (5 each, `benches/ladder-Nm/tasks.py`) | Limit | A run takes |
|---|---|---|---|
| 1 | one-line fixes with the failing test in sight; one function from a docstring | 60 s | ~2.5 min |
| 2 | two bugs in a file, a feature from a spec, a short parser, a fix across two files, a tie-break | 120 s | ~6 min |
| 3 | an LRU cache, a Roman-numeral converter both ways, a grouped report from CSV text, moving a function to a new module, discount rules that interact | 180 s | ~10 min |
| 4 | an expression evaluator from a grammar, room bookings that must not overlap, undo/redo over a document, text justification, all-or-nothing stock transactions | 240 s | ~15 min |
| 5 | a CSV reader with quoting, a build order with cycle detection, a rounding bug two files below its symptom, a sliding-window rate limiter, a feature across three modules | 300 s | ~20 min |

A rung is passed when **each** of its runs solves at least 4 of 5 (`--need`, `--runs`). Same grading as the agent
benches: hidden tests decide, visible tests guide.

**Reading the report.** Every task's transcript is read and its signals sorted in two boxes (counts, an example each;
also in `results/ladder/<model>.json`):

| Box | Signals | What to do |
|---|---|---|
| harness | wrong path, made-up tool name, bad tool arguments, a test run that hung, blocked by the sandbox, engine error, timed out inside a tool | fix in agentbox (keep-going, small-tools/lt, the sandbox), test-first, then run the rung again |
| model | calls written as text or JSON, calls left in the thinking, ended on JSON, ended without a passing test run, long thinking turns, timed out while thinking or writing a JSON plan, edits that change nothing, cd outside the task folder, visible pass but hidden fail | a quirk: work around it in the model's profile when a rule can (keep-going's LFM rules came from these), otherwise record it as the model's limit |

Then one change at a time, the same rung twice, and up a rung when it is passed. Every rule found this way gets a
regression test in agentbox and a dated line saying which run showed it.

**What it found on LFM2.5-8B-A1B (2026-12-10, one afternoon instead of a week):**
- Rung 1, run 1: 4/5. write-greet: the reply was a JSON plan that never closed (22,675 characters in 60 s). keep-going
  now stops such a reply and asks again. Runs 2 and 3: 5/5 and 5/5.
- Rung 2: 2-3/5 over 8 runs. Found and fixed: lt's syntax check missed `return` outside a function (ast.parse; now
  compile()); old lines left below an edit went unseen (a short file is now shown whole after an edit); edits that
  change nothing (now an error saying so); run_tests had no time limit (a deadlocked test held it 601 s; now 120 s,
  found on agentic-v2). What is left is the model's: about 20 s of thinking per turn at any thinking level (Ollama
  ignores the level for LFM; off and a 20 s cut did no better), and wrong reasoning (10% off 600 "should be 60").

- Rung 3 (twice): 0-1/5. One harness bug (the cd hint missed a `cd` on its own line of a multi-line command), one lt
  change (a replace range running past the end of the file is now cut to the last line); the rest is the model: long
  thinking, timeouts mid-thought, visible pass but hidden fail. Rung 2-3 is LFM's level.

**Inkling 2 Mini NVFP4 on the same harness (2026-12-10, tag l1): 49/50, every rung passed.** 5,5 / 5,5 / 5,5 / 5,4 / 5,5.
No harness signal on any run; 250-1,900 output tokens on most tasks against LFM's 1,500-17,000. The one miss
(ladder-4m stock-transactions) was the task's fault: its text contradicted itself and Inkling spent all 240 s (30k
characters of thinking) reconciling it; the text now has a worked example. A top score says the ladder is too easy for
the model: go to the agentic benches.

**Traps.**
- **Validate each new rung and check its task file.** `tasks.py` validation proves each task can be solved and starts
  broken (ladder-5m's first rounding bug could not happen at 8% tax); `ladder.py` also refuses a rung whose file lacks
  the helpers agent_bench needs, instead of recording a crash as a failed rung.
- **A model's long thinking on one task can be the task's fault.** Read the thinking before blaming the model: an
  instruction that contradicts itself looks like overthinking.
- **Two runs per rung, at least.** Single runs of the same harness differ by a task or two.
- **Ollama may ignore the thinking level.** LFM thought as much at low as at high. Compare the thinking characters
  per turn (`long thinking turn` in the report) before believing a level changed anything.
- **A timeout is not a harness signal by itself.** The report says what the run was doing when it was stopped: inside
  a tool (harness), thinking or writing a JSON plan (model).
- **Short rungs need a free machine.** Run them through the queue or with the queue stopped; a rung is minutes, so a
  model loading for another job doubles it.

### 5.1 Run the agent benches on an engine model
```sh
.venv/bin/python results/bench_queue.py add script "benches/engine_agent.py llamacpp/lfm2.5-8b-a1b-t02 agentic-v1,agentic-v2,agentic-v3,agentic-v4 lfm-t02-r1 --thinking high --mode best --harness agentbox --timeout 900"
```
`agent_bench.py` reaches engine models but does not start them; `engine_agent.py` serves the model, runs the benches,
stops it. Results: `results/agentic-vN-<name>/<task>/result.json` (solved, hidden tests, wall time, tool calls).

### 5.2 Read what happened before changing anything
```sh
python3 - <<'EOF'
import json
for l in open('results/agentic-v1-lfm-base-r1/bugfix-inventory/pi.jsonl'):
    e = json.loads(l); m = e.get('message') or {}
    if e.get('type') == 'message_end' and m.get('role') == 'assistant':
        for c in m['content']:
            print(c['type'], (c.get('text') or c.get('name') or '')[:200], json.dumps(c.get('arguments', ''))[:200])
        print('  stop:', m.get('stopReason'), m.get('errorMessage', ''))
EOF
```
Patterns seen and what they mean:
- **Many runs end in seconds with a "plan"**: check whether the plan is really a **tool call written as text**. LFM
  wrote `{"commands": [{"keystrokes": "ls -la\n"}]}` or `{"analysis": ...}` as its answer (agent-terminal training data);
  pi saw text, took it as the final answer, and the run ended (0 of 20 tasks). Replay the first request to measure it
  (recipe 5.4). Fix: think-proxy's `tools` key (recipe 5.4), not prompt rules (a "call tools, never JSON" rule: 0 of 8).
- **Blocked tool calls**: the model searched outside its folder (`find /Users/...`) and stay-inside blocked it. Tell it
  its working folder explicitly.
- **stopReason "error", errorMessage "terminated"**: the stream was cut (see 8.3), not the model's fault.
- **Same tool call repeated**: compare `input_hash` in the trace (8.4).

### 5.4 Tool calls written as text: measure, then force
Replay the run's first request (`results/<run>/<task>/system-prompt.txt` holds pi's system prompt and the task) 8 times
straight to the server and count native tool calls. LFM2.5 on llama.cpp: 0/8 with pi's prompt, 5/8 with a one-line
system prompt, 1/8 with `tool_choice: "required"` (not enforced for its call syntax). Then serve the agent runs through
think-proxy with a `tools` key:
```json
{"sampling": {"temperature": 0.2},
 "tools": {"call_start": "<|tool_call_start|>[", "call_end": "<|tool_call_end|>", "syntax": "pythonic"}}
```
A JSON answer to a request with tools is asked again on `/completion` with the model's own thinking and the call start
already written; the call it writes (`read(path='a.py')`) is parsed with `ast.literal_eval` into a real tool call. LFM:
7/8 on the replay; a two-task smoke made 7 and 23 tool calls and ended with real summaries. The same key moves thinking
that leaked into the answer (`... </think> answer`) back to the reasoning. Put it under the profile's `agent` key and run
`benches/engine_agent.py MODEL BENCHES NAME --profile profiles/<model>.json ...` (the proxy log lands in the run folder).

### 5.3 Temperature is not the first suspect
LFM at llama.cpp's default 0.8 vs the card's 0.2: agent tasks 0/20 vs 0/20, the same failure (5.4). Check it,
but look at the transcript first.

---

## 6. Routing a request to the right model

mini gives each request one **routing value** (`chat`, `conversation`, `reason`, `long`, `files`, `web`, `media`,
`code`; Minimaton `ROUTING.md`), and Settings maps values to models. Recipes:

```sh
cd ~/Code/minimaton/main && python3 -I mini_route_test.py          # offline: rules and the value -> model map
cd ~/Code/colibri-poc && .venv/bin/python route_values_bench.py --dry-run            # rules only: decided / wrong
.venv/bin/python results/bench_queue.py add script "route_values_bench.py --model llamacpp/lfm2.5-8b-a1b-t02 llamacpp/flint-1.1-q3 ollama/gemma4:e4b-mlx"
```
- Add cases to Minimaton `route_cases.py` as `(value, "rule"|"model", lang, text, extra)`; keep `HOLDOUT` untouched.
- **A rule must never decide a case wrongly** (the test checks every case): the tests caught "remind me what Bob said"
  (a question, not a reminder), "3 painters paint a house" (math, not a picture), "save 20%" (money, not a file).
  Prefer a verb + object rule over a single keyword.
- Rules alone: 34/61 decided, 0 wrong (held out 9/19, 0 wrong); the classifier decides the rest.
- Memory decides switching cost: Flint (~24 GB peak) and LFM (~7.5 GB) do not fit the GPU together (~26.8 GB).

---

## 7. Bench operations

### 7.1 The queue
```sh
.venv/bin/python results/bench_queue.py add script "benches/harden.py MODEL"   # dry run first, then queued
.venv/bin/python results/bench_queue.py list                                    # running, waiting, estimates
.venv/bin/python results/bench_queue.py hold 65 66 67                           # set aside (kept)
.venv/bin/python results/bench_queue.py release 65
.venv/bin/python results/bench_queue.py cancel 65
.venv/bin/python results/bench_queue.py stop                                    # the running entry waits again, first
```
- One entry on the GPU at a time; never start a bench beside it.
- `stop` also stops the model servers the run started (`results/.queue-servers`, since 2026-12-09; before, an orphaned
  llama-server kept 16 GB).
- Estimates are per entry type, not per model: a 26B thinking model's harden took 3-4 h against a 110 min estimate.
- **Never `pkill -x pi`** (it kills mini's pi); stop bench processes by pid. Warn before restarting the queue by day.

### 7.2 A server by hand
```python
import sys; sys.path[:0] = ['benches']
import local_engines as LE
stop = LE.serve('llamacpp/flint-1.1-q3')   # waits for /health; port from LE.ENGINES
...
stop()
```

---

## 8. AgentBox, the VM and traces

### 8.1 Apple Container (the default backend)
```sh
sudo installer -pkg container-1.7.1-installer-signed.pkg -target /    # once, the owner
container system start --enable-kernel-install
agentbox doctor                                                        # "ok Apple Container"
cd ~/Code/agentbox && npm run test:vm                                  # isolation probed from inside a real VM
container builder stop                                                 # the image builder idles with 2 GB otherwise
```
First run builds the runner image (~90 s); a VM then starts in ~5 s. A small task end to end: 8-19 s.

### 8.2 Choosing the backend
`--backend apple-container` (default): local Ollama models, no network, only the workspace and `--allow`/`--allow-read`
folders. `--backend native`: GitHub pushes (host credentials), hosted models (DeepSeek), macOS-only tools. Nested grants
work like native (a project inside a granted Projects folder); writes under a read-only grant are refused. mini passes
the backend explicitly (`DROPBOX_MINI_AGENTBOX_BACKEND=native` keeps everything native).

### 8.3 The relay's late bytes
In a real VM the relay's `.end` marker is visible 160-370 ms before the response's last bytes (virtiofs). The guest
must wait for the announced byte count (`lib/relay-stream.mjs`). Symptom when it does not: every response "terminated",
no tool call ever runs. Mocked tests cannot see it: verify on the Mac.

### 8.4 Traces
```sh
agentbox trace list
agentbox trace summary RUN_ID
```
JSONL under `~/.local/share/agentbox/traces/<run>/`: `launcher-*.jsonl` and `pi-*.jsonl` (guest records imported and
marked `guest_untrusted`). Useful fields: `message_end` (input/output tokens, `stop_reason`, `generation_ms`),
`message_delta.since_request_ms` (time to first token), `tool_call`/`tool_result`/`tool_execution_end` linked by
`call_id` with `duration_ms`, `input_hash` (repeated calls), `agent_before_settle.outcome`. A killed run ends with
`launcher_exit` `signal: SIGTERM` and no `session_shutdown`. Traces stay local: never commit or upload them.
To test tracing without a GPU: a scripted OpenAI-compatible fake model in a temporary `AGENTBOX_HOME` with
`pi/models.json` naming it, and `--no-sandbox` when running inside another sandbox (sandbox-exec cannot nest).

---

## 9. Publishing results

```sh
cd ~/Code/agentbench-flint-lfm   # a worktree of main (Pages deploys from main: site/)
.venv/bin/python scripts/site_flint_lfm.py --results ~/Code/colibri-poc/results
```
Every number on the site is computed from result files by a script, never typed. Mark partial runs and measurements
taken before a test fix. Push to a branch, PR, merge: `.github/workflows/pages.yml` deploys `site/`.
Page: https://kakkoidev.github.io/agentbench/flint-lfm.html

---

## 10. Traps we fell into

| Trap | Symptom | Fix |
|---|---|---|
| Cap or nothink ignored on llama.cpp | the model keeps thinking after the close | put the end tag (`</think>`) inside the prefilled reasoning |
| Prefill on Ollama | garbage output | caps/nothink need llama.cpp |
| `reasoning_effort: none` ignored by the template | short-answer tests empty (recall 0/3) | give thinking models room, or nothink via prefill |
| No sampling from pi | llama.cpp samples at 0.8 | set the card's values as server defaults |
| 4 slots × full context | Metal out of memory | `-kvu` (shared cache) and a smaller `ctx` |
| Orphaned model server after a stop | 16 GB held, next run slow | `bench_queue.py stop` stops noted servers |
| Queue estimates | "~0 min left" for hours | look at the result files' times |
| Self-test false positive | an empty answer passed "no comma" | check every instruction's verdict, not only the absence of a failure |
| A clean exit | looks like success | read `solved` / hidden tests; a VM run with every stream "terminated" still exited 1 cleanly |
| Mocked VM tests green | real VM broke every tool call | `npm run test:vm` and a real task on the Mac |
| Speed measured in parallel | numbers too low | one model, one bench on the GPU |
