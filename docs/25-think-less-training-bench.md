# 25. Think less, stay right: the training bench

2026-12-08. Owner: "lets plan 100 fast benches with all the techniques you can come up with to reduce thinking without
lowering precision" and "all those techniques and harness improvements, for speed and capability, should be hardened
in a training bench to give a nice boost to all new models we test."

## Why

Flint 1.1 is accurate but thinks far more than its tasks need:

- **Family-hard:** 68k characters of thinking on h-car, 53k on h-categories, under 500 on h-contacts.
- **genui-v1:** about 10,000 tokens of reasoning for a UI whose code is about 500 tokens.
- **Its template has no thinking switch.** The generation prompt is `<|assistant|>` and the model opens `<think>` by
  itself, so Ollama's `think:false` changes nothing.
- **Its sampling is temperature 1**, which is high for a reasoning model.

At 58 tokens/s, every 1,000 tokens of thinking costs 17 s.

## What the training bench is

A stage every new model goes through after its quick check (`benches/quick_check.py`), before the slow benches.

It runs the model through a library of techniques on a fast mixed suite, keeps the ones that cut thinking without
costing accuracy, confirms the winners on held-out tasks, and writes them into the model's profile. From then on, the
harness serves the model with its profile: agentbox, mini, and the bench runs alike.

The library grows:

- A technique that worked for two or more models joins the **default profile**, which every new model starts from.
- So each new model starts with the boost and only re-tests the settings that are model-specific, such as caps and
  biases.

```
quick_check ──> training bench ──> profile (model) ──> smoke / screen / full benches ──> Minimaton
                   │  1. baseline (2 seeds)
                   │  2. default profile (what worked before)
                   │  3. each technique alone, swept
                   │  4. winners combined
                   │  5. held-out confirmation
                   └─ writes profiles/<model>.json + the report
```

### The fast suite ("think-less-v1"), about 12 minutes a run

Built from tasks we already grade, with known correct answers and graders that self-test (as genui-v1 now does):

| part | items | from | why |
|---|---|---|---|
| arithmetic and word problems | 8 | quick_check smarts + family sums (budget-total, x-expenses) | where Flint thinks 70k characters for a sum |
| code with hidden tests | 6 | quick_check Python + agentic-v1 small tasks | precision is exact; a cut that breaks code shows at once |
| family tool tasks (mini) | 6 | family standard + 2 family-hard steps | tool use, files, "ask first" |
| UI | 4 | genui-v1 (html, openui) | output-heavy, thinking-heavy |
| instructions | 4 | ifeval items | following format rules |
| held out | 8 | the same kinds, never used for picking | the final check only |

Every run records the following, with no thinking hidden in a total:

- pass rate;
- thinking characters and tokens;
- answer tokens;
- tool calls;
- out-of-budget count;
- wall time;
- the setup record (`bench_env`).

Each configuration runs with 2 seeds.

### The rule for keeping a technique

A technique is kept when:

- **Accuracy holds:** the pass rate on the dev items drops by at most 1 item, summed over both seeds.
- **Thinking falls:** thinking is down by at least 20%, or the change is a pure accuracy gain.
- **It holds out:** the same is true on the held-out items.

"Without lowering precision" is checked, not assumed.

## The pieces to build first (before run 1)

1. **think-proxy.** An OpenAI-compatible proxy between pi or mini and the model server, on Ollama, llama.cpp and mlx-vlm
   alike. Most techniques live here, server-agnostic:
   - **Thinking cap with a forced close:** at N thinking tokens it stops the stream, appends "…time to answer.</think>"
     and continues raw (s1-style budget forcing). Ollama has no budget of its own, so this is the only way to cap
     Flint there.
   - **Loop detector:** a paragraph repeated three or more times closes thinking.
   - **Convergence exit (DEER-lite):** every K tokens it asks for a trial answer from the cached prefix. Two equal
     trials end thinking.
   - **NoThinking prefill:** the assistant turn starts with an empty `<think></think>`, for Flint's template, which
     cannot turn thinking off.
   - **Per-model settings** come from the profile.
2. **The think-less-v1 suite** and its runner, with a grader self-test and a `--dry-run`, as for genui-v1.
3. **agentbox profile hooks.** keep-going already reads per-model profiles. Add:
   - a tool-call budget ("2 calls left");
   - forced drafting at turn 2;
   - plan-then-act;
   - the python-for-arithmetic rule.
4. **llama.cpp serving of Flint.** `llamacpp/flint-1.1-q3` already exists. It brings `--reasoning-budget`, a logit
   bias (NoWait), control vectors, and a draft model for speed.

## The 100 runs

About 12 minutes each, so about 20 hours: three nights of queue. Flint first (the model with the most to gain), then
Inkling 2 mini to test transfer.

| # | group | runs | what | expected |
|---|---|---|---|---|
| 1 | baselines | 6 | Flint on Ollama and on llama.cpp, Inkling on Ollama; 2 seeds each | the bar every run is judged against |
| 2 | sampling | 6 | temperature 0.6 / 0.8 / 1.0 × top-p 0.95 (vendor-style values) | the fixed sampling baseline; T=1 likely lengthens thinking |
| 3 | prompt | 8 | concise rule, budget statement (1.5k / 4k), Chain of Draft, 3 short exemplars from our own transcripts | small, cheap gains; they stack with the rest |
| 4 | compute, don't think | 4 | "sums and counts: python, never by hand" + a calc tool, with and without check-sums | the expense-sum failures go; accuracy up |
| 5 | thinking cap (proxy) | 10 | cap 1k / 2k / 4k / 8k tokens × 2 close messages; per-part caps (code higher) | the largest single cut; tight caps hurt code |
| 6 | thinking cap (llama.cpp) | 4 | `--reasoning-budget` 2k / 4k with and without `--reasoning-budget-message` | the same through the server; checks the proxy |
| 7 | NoThinking + verify | 8 | empty-think prefill; answer checked by tool (tests, python) and escalated to full thinking when the check fails; escalation rate logged | 2–5× less on easy items, misses caught by the check |
| 8 | loop detector | 4 | first replayed offline on saved transcripts (no GPU), then live at 2 thresholds | removes the long tails (h-car) at no accuracy risk |
| 9 | convergence exit | 6 | DEER-lite with K = 512 / 1024 tokens, 2 or 3 equal trials | 19–80% cuts in the papers |
| 10 | NoWait | 6 | logit bias −2 / −5 on "Wait", "Hmm", "Alternatively" (llama.cpp) | 27–51% in the paper; a counter-paper says to keep it mild |
| 11 | agent limits | 8 | tool-call budget 4 / 6, forced draft at turn 2, plan-then-act, "no hidden tests" | fewer of the 7–12 calls per small task |
| 12 | control vector | 6 | `llama-cvector-generator` from concise and rambling traces; scale 0.3 / 0.6 / 1.0 | the only model-level option without training; high variance |
| 13 | combinations | 10 | the winners of 3–12, two and three at a time | where the total gain comes from |
| 14 | held-out confirmation | 6 | the best 3 combinations, 2 seeds, held-out items only | proof the gains are not tuned to the dev items |
| 15 | transfer | 8 | Flint's winning profile on Inkling 2 mini (Ollama and mlx-vlm), and the default profile on the next new model | what joins the default profile |
| | **total** | **100** | | |

Speculative decoding (a draft model, or n-gram as in `llamacpp/flint-1.1-q3-ngram`) does not change what the model
writes, only how fast. It is measured once on the winning profile as a speed add-on, not as a thinking technique.

Left out for now, because they need training data or fp16 weights:

- model merges (long-to-short);
- hidden-state probes;
- weight edits (ThinkEdit).

They are worth revisiting if the cheap techniques stall.

## What comes out

- `profiles/<model>.json`, read by think-proxy and agentbox, and applied to that model everywhere. For example:

  ```json
  {"sampling": {"temperature": 0.6, "top_p": 0.95},
   "think": {"cap_tokens": 4000, "close": "…time to answer.", "loop_detector": 3, "converge_every": 1024},
   "agent": {"tool_budget": 6, "draft_after": 2, "rules": ["python-for-math", "no-hidden-tests"]},
   "nothink_first": {"parts": ["ui", "instructions"], "verify": true}}
  ```

- `profiles/default.json`: the techniques that won on two or more models; every new model starts from it.
- A report per model: before and after on dev and held-out, thinking cut, accuracy change, wall time, and the setup
  record. It goes into the lab app beside quick_check.

## Order of work

1. Build think-proxy, the think-less-v1 suite and the profile hooks. Dry runs and grader self-tests pass before
   anything is queued.
2. Night 1: groups 1–6 and 8 (offline first).
3. Night 2: groups 7, 9–12.
4. Night 3: groups 13–15. Write the profiles, then run the slow benches once on Flint with its profile to confirm in
   full.

Sources for the techniques: s1 (budget forcing), DEER (convergence exit), NoWait, NoThinking, Chain of Draft,
ThoughtTerminator, SEAL (control vectors), short-m@k; see the research notes of 2026-12-08 for links and figures.

## Status, 2026-12-08 evening

Built: think-proxy (`benches/think_proxy.py`, with short-m@k fan-out), the think-less-v1 runner (`benches/think_less.py`),
the parallel-work test in the quick check, and `benches/harden.py`: smoke plus quick hardening for one model (dev items,
1 seed; baseline, concise, and on llama.cpp cap-4k, nothink, nowait, fan-out), writing `profiles/<model>.json`.
Every model we have is queued through it (#60–#72). Combinations and held-out confirmation come after.

Learned on TwIL-8B: llama.cpp leaves a pre-filled `<think>` open, so the close must carry `</think>`; one request
decodes at ~27 tok/s on the M6 (a dense 8B reads all 5.3 GB a token), four at once at 68 tok/s in total.
