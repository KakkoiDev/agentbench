# Model playbook: how a new model gets the most out of a 32 GB Mac

Owner, 2026-12-07: "the model release pace is too fast. we don't have the GPU time to complete our benches and harness +
model improvements that a newer, better model is already out." So: every new model goes through the same short gate,
only a model that beats the current leader gets GPU time, and every improvement technique is written down once here with
how to run it on the next model, what it costs, and what it did on the last one.

The detailed accounts behind this page: [inkling-3bit-mlx.md](inkling-3bit-mlx.md) (the MLX checklist, measured),
[inkling-overthinking.md](inkling-overthinking.md) (harness fixes, overthinking), [qwen4-on-32gb.md](qwen4-on-32gb.md)
(memory tricks for a big MoE), [fast-harness-loop.md](fast-harness-loop.md) (harness rounds), [bench-practice.md](bench-practice.md)
(the bench levels), [22-watchlist.md](22-watchlist.md) (engine features to recheck).
Copy-paste recipes for all of it (thinking less, the smoke test, the new-model checklist, agent failures, routing,
the queue, the VM, publishing): [26-recipes.md](26-recipes.md).

## The pipeline (GPU time per model)

| Step | What | GPU time | Tool | Gate to the next step |
|---|---|---|---|---|
| 0. Scout | new models, drafters, quantizations, engine releases (weekly) | none | `scripts/scout.py` ([scout.md](scout.md)) | the owner says which to download |
| 1. **Quick check** ([checking-a-model.md](checking-a-model.md)) | first **does it work** (two short answers within 2 min each, two requests at once: a model that fails stops here in minutes), then smarts (12 graded questions), parallel requests (1/2/4, queued above the server's slots), memory (idle, peak), speed (read 4k/32k, write), 32k recall, one agent task, and what is missing from this page | **~15 min** | `benches/quick_check.py MODEL` | beats or ties the leader in `results/quick-check/README.md` on smarts + agent and fits in memory; or is held for the owner (fewer of our steps than the leader) |
| 2. Setup fixes | the "always do" list below (window, prefix cache, prompt chunks, output cap, thinking map) | ~30 min | `local_engines.py`, Modelfile | the quick check rerun is no worse |
| 3. Screen | 8 coding tasks + family + general sample | 1-3 h | `results/fast_loop.py screen --models M` | within 5 points of the leader |
| 4. Speed and memory techniques | drafter, memory settings, engine choice (below) | 30-60 min each | `benches/general/*_check.py` | adopt only what wins on its own check |
| 5. Harness rounds | fix what the model trips on (tool errors, loops, cut turns) | hours | `results/fast_loop.py round`, `auto_harness.py` | no new fix in a round |
| 6. **App ladder** (extended) | whole apps, easiest to hardest: todo, weather, CLI, REST API, shop; plus a legacy codebase. Milestones per level show where it stops on long tasks, with signs of why | hours (up to ~14 h for a strong model) | `results/app_ladder.py M` ([benches/app-ladder](../benches/app-ladder/tasks.py)) | only the most promising models: the leader, and models held for the owner |
| 7. Full benches | every bench, uncapped, repeats | a day+ | `results/bench_queue.py add full M` | on request only |

Rule of thumb: a model that does not lead after step 1 or 3 stops there, **unless it has had less of our work than the
leader** (owner, 2026-12-07: "In case we're comparing a model that has been heavily optimized already compared to a model
that might be promising but has none of our optimization yet, I want to give it a chance ... you let me decide, and you
tell me exactly what could be improved on that model"). Such a model is **held for the owner**: the quick check's table
(`results/quick-check/README.md`) lists, for every model, which steps of this page are done and exactly what is missing
(window, prefix cache, prompt chunks, thinking map, card sampling, drafter and which drafters exist, quantization and which
better builds exist, MLX build, harness rounds, thinking length), counted from its setup, the scout's findings and the
results folder (`quick_check.gaps`). The owner decides which held models get the missing steps.

## Always do (cheap, measured, apply to every model)

1. **Serve the full window the harness expects.** Ollama's default context is small; a model that "stops early" is often
   a cut window. Ollama: `PARAMETER num_ctx 131072` and `PARAMETER num_batch 128` (a 512 batch at 128k ran out of memory).
   mlx-vlm/mlx-lm: `--max-kv-size` and `--max-tokens` (mlx-vlm caps output at 2048 tokens when the request names none,
   and pi names none). Size the window from the model's own layout: full-attention layers × KV heads × head dim × 2 × 2
   bytes per token (Inkling: 4 full layers, 16 KB/token; Flint 1.1: 14 of 49, ~28 KB/token, 3.7 GB at 128k).
2. **Prefix cache on.** Agent turns resend the whole conversation. mlx-vlm: `APC_ENABLED=1` (Inkling: prefill 79.5 s ->
   17.7 s over 5 turns, same answers). Ollama and llama.cpp reuse the prefix by default.
3. **Read long prompts in small chunks.** mlx-vlm `--prefill-step-size 512`. With the prefix cache on, the default 2048
   ran the GPU out of memory from 16k-token prompts (1/9 recall); at 512: 9/9 at 16k/48k/96k, peak 17/22/24 GB, same
   speed, real task 67 s -> 46 s. Check the prefix cache's own memory estimate too: mlx-vlm refused prompts from ~40k
   tokens until its reserve was capped (`variants/apc_reserve.py`).
4. **Map thinking levels.** pi sends nothing for "thinking off" unless told; Inkling's template then thinks at 0.9.
   Give the provider a level map whose off is `none` (`local_engines.EFFORT_LEVELS`), and check the model actually stops
   thinking with it off.
5. **Use the model's own sampling settings** from its card (Flint: temperature 1.0, top-p 0.95, top-k 20).
6. **Same build, same settings when comparing.** Two builds of one model differ only in the weights (Swift vs base iq3:
   same renderer, parser, window, batch).

## Speed techniques

| Technique | How | Inkling 2 Mini 3-bit result | Verdict and when to try it |
|---|---|---|---|
| Bundled draft head (DSpark/MTP) | mlx-vlm `--draft-model <same folder> --draft-kind dflash --draft-block-size N`; llama.cpp `--spec-type draft-dspark` / `draft-mtp` | block 5: writing +8%, a long-prompt rewrite 25.9 -> 39.1 tok/s, real task 42 -> 31 s; block 8 worse | **adopt at the best block (try 4, 5, 8)**: `benches/general/spec_check.py` |
| Retrained drafter (intuit DSpark) | same flags, other drafter folder | pending (queue #21) | try when a community drafter reports higher acceptance |
| DFlash2 drafter | llama.cpp master `--spec-type draft-dflash2 -md drafter.gguf` (Inkling: incoai's, GGUF by maternion) | pending (queue #33) | look for one with the scout ("dflash" in the drafters table); MLX would need a port (mlx-vlm runs DFlash v1 only) |
| N-gram prompt lookup | llama.cpp `--spec-type ngram-mod` (mlx-vlm has none) | pending (queue #33) | free; suits code edits (much copied text) |
| Engine choice | MLX (mlx-vlm/mlx-lm) vs Ollama/llama.cpp GGUF | MLX read prompts 532 tok/s vs IQ3_S GGUF 203; writing similar (28-31) | **MLX first on Apple Silicon** when a good MLX build exists; GGUF when its quantization is better |
| MLX from main (M6 neural accelerators, #4802) | `benches/general/mlx_main.py` (venv clone, Xcode Metal toolchain) | prompt reading **halved** (488 -> 264 tok/s at 16k), writing +3% | **not adopted**; recheck at the next MLX release ([watchlist](22-watchlist.md)) |
| Engine updates | read the scout's engine table | Ollama 0.40.22-rc0: "speed up Inkling 2 Mini on Metal" | rerun the quick check's speed part after each engine release for the leader |

## Memory techniques

| Technique | How | Result | Verdict |
|---|---|---|---|
| Smaller prompt chunks | `--prefill-step-size 512` | 24-25 GB -> 17-24 GB, fixed long-prompt crashes | **always** (above) |
| Quantized KV cache | mlx-vlm `--kv-bits 8/4`, TurboQuant 3.5 (+ `variants/kvq_inkling.py` for Inkling) | worse: peak up to 27 GB, recall failed at 48k+, writing 26 -> 17.8 / 7 tok/s | **not for a model with few full-attention layers** (little KV to save); maybe for dense models with full attention everywhere |
| Buffer-cache cap | `mx.set_cache_limit` (`variants/cache_limit.py`) | nothing on top of small chunks | not adopted |
| Lower-bit weights | 3-bit vs 4-bit | Inkling 3-bit saves ~7-11 GB, ties 4-bit on agentic v2-v4, 5/15 vs 7/15 on the hardest set | **3-bit is the default for 32 GB** when its quantization is good (next row) |
| Better quantization | GSQ-RCO (ISTA-DASLab), GPTQ with own calibration (`benches/general/build_q3mix.py`), RCO 3.5 bpw | Ollama GSQ-RCO IQ3_S = MLX 3-bit scores; own q3mix build pending | prefer GSQ-RCO / GPTQ builds over plain rounding; calibrate on coding chats |
| Table/experts off the GPU | Qwen4's n-gram table on the CPU side, SSD expert streaming | Qwen4 4-bit fits at 64k (~19.8 GB) | for models just over the limit ([qwen4-on-32gb.md](qwen4-on-32gb.md)) |

## Quality techniques (harness and model)

| Technique | What | Result | Where |
|---|---|---|---|
| keep-going | after a cut-off turn, tell the model to act on what it has, with the last 4k characters of its thinking | stopped restarts from scratch | agentbox 0.3.x |
| Thinking budget | cap how long it thinks per turn | Inkling: the guard cap did worse, kept off | agentbox; check per model |
| Retrained for shorter thinking | e.g. Swift Inkling (-58.6% thinking tokens claimed) | pending (queue #35, #34) | the quick check's "answer tokens" column shows it |
| Build mode | explore -> plan -> red -> green -> refactor, a judge each step | pending (queue #11) | agentbox `build` |
| Code graph tools | graphify: code_explain/query/path | repo-explore: no gain (228 vs 236 of 262 points, slower) | off by default |
| Web tools | web_search, web_fetch in explore/plan | in build mode | agentbox |
| Best-of-N "deep mode" | N attempts at t=0.8, majority patch, else the model votes (RightNow-Mini: SWE-bench Verified 75 -> 92 with 32) | to try | costs N× time; for the hard benches |
| Harness rounds | fix tool errors, loops, missing files per failure | see [fast-harness-loop.md](fast-harness-loop.md) | `results/fast_loop.py round` |

## What we learned to avoid

- Don't trust a model card's or a blog's numbers: the quick check takes 15 minutes.
- Don't change two things at once; each technique has its own check script and its own result file.
- Don't keep a leftover server: a stray process on the port spoiled two runs (`resume_queue.stop_stray_engines`).
- Don't measure speed from parallel runs.
- Don't adopt on one run when the gap is small (repo-explore's 8 points were one run each).

## Files

| File | What |
|---|---|
| `benches/quick_check.py` | the gate (step 1) |
| `benches/local_engines.py` | every engine and model id, with the settings above as defaults |
| `benches/general/kv_check.py`, `spec_check.py`, `dflash2_check.py`, `mlx_main.py`, `apc_check.py` | one check per technique |
| `benches/general/variants/` | changes applied as an MLX model loads |
| `scripts/scout.py`, `docs/scout/` | the weekly scout and its reports |
