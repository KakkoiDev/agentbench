# Making the MLX 3-bit Inkling as good as it can be (and the checklist for any model)

Owner, 2026-12-06: "Use mlx ... Let's just optimize inkling 3bit mlx as much as possible. We will document everything and
reuse it on other models too." The 3-bit matters because it saves ~7-11 GB against the 4-bit and makes the model usable on
smaller Macs. Then: max out every bench, from easiest to hardest.

Order (owner, 2026-12-07): max out the 3-bit MLX first, then run the same checklist on the 4-bit MLX
(VisualInference/Inkling-2-Mini-MLX-4bit, downloaded: models/mlx/inkling-2-mini-mlx-4bit).

## The model

| | MLX 3-bit (this) | Ollama 3-bit (iq3) | 4-bit (nvfp4, Ollama MLX runner) |
|---|---|---|---|
| Source | VisualInference/Inkling-2-Mini-MLX-3bit | ISTA-DASLab GSQ-RCO IQ3_S GGUF | thinkingmachines native |
| Weights | experts 3-bit GPTQ (3.5 bpw), rest 8-bit | all ~3.4 bpw | 4-bit |
| Served at 128k | 11.7 GB idle (see Memory) | 13 GB | 23 GB |
| Prompt reading | 532 tok/s | 203 tok/s | 986 tok/s |
| Writing | 28-30 tok/s | 31 tok/s | 36.5 tok/s |
| agentic v1-v4 | 4/5, 5/5, 5/5, 4/5 | v4 4/5 | 5/5, 5/5, 5/5, 4/5 |
| agentic-v5 (hard) | 5/15 (262/312 tests) | | 7/15 (271/312) |
| agentic-v6 (hardest) | 0/3 (2/110) | 0/3 (2/110) | 0/1 |

Engine: mlx-vlm 0.8.2 (patched, ~/Code/mlx-vlm-inkling), mlx 0.32.5. Served by benches/local_engines.py (`mlxvlm/...`).
Architecture facts that decide what helps: 24 layers, only 4 (5, 11, 17, 23) keep a full KV cache, the other 20 a
1024-token window; MoE with 3-bit experts; a DSpark drafter (`mtp.safetensors`, 0.64 GB) ships in the same folder.

## The checklist (run in this order on any model; each line: what, how, result for Inkling 3-bit MLX)

1. **Window**: serve the full window the harness expects (pi reads the server's limit). `--max-kv-size`/`--max-tokens`
   131072. Done 2026-12-04.
2. **Prefix cache** (agent turns re-send the whole conversation): mlx-vlm APC is off by default. On since 2026-12-06
   (`APC_ENABLED=1`, `benches/general/apc_check.py`): prefill 79.5 s -> 17.7 s on a 5-turn conversation, same answers.
3. **Memory at long prompts** (`benches/general/kv_check.py`):
   - plain server: 12 GB idle, **24 GB at a 16k prompt, 26 GB at 96k**. Most of it is MLX's buffer cache and prefill
     scratch, not the KV cache.
   - quantized KV cache (`--kv-bits 8|4`, TurboQuant 3.5): did not run on Inkling 2 in mlx-vlm 0.8.2 (the model's
     attention reads `k.shape`, the quantized cache returns tuples: HTTP 500). Fixed by `variants/kvq_inkling.py` (cache
     kept quantized, prefix dequantized per layer). Worth ~1-1.5 GB at 96k (4 global layers x 8 KV heads x 128 x 2 x 2
     bytes ~ 16 KB/token); owner: "still a win". RESULT PENDING (queue #28).
   - **prefix cache refused long prompts**: with APC on (default since 2026-12-06), mlx-vlm reserved 2x an estimate of
     the request's cache as if every layer kept the whole prompt, and refused prompts from ~40k tokens ("cannot fit the
     APC prefill memory budget even alone", HTTP 500). `variants/apc_reserve.py` caps the reserve at 4 GB; every Inkling
     MLX server gets it (`local_engines.mlxvlm_variants`). The earlier full-bench runs predate APC-on (no such errors).
   - **smaller prefill step: adopted 2026-12-07** (results/kv-check.json). With the prefix cache on, the default step
     (2048) ran the GPU out of memory from 16k-token prompts (Metal OutOfMemory, HTTP 500): 1/9 recalled.
     `--prefill-step-size 512` (now the default for every Inkling MLX server, `local_engines.mlxvlm_args`):

     | | recall 16k / 48k / 96k | peak GB 16k / 48k / 96k | prompt reading 16k / 48k / 96k | writing | real task |
     |---|---|---|---|---|---|
     | step 2048 (old default) | 1/3, 0/3, 0/3 (OOM) | 24, 25, 25 | 35 s, -, - | 25.4 tok/s | solved, 67 s |
     | **step 512** | 3/3, 3/3, 3/3 | 17, 22, 24 | 33 s, 121 s, 308 s | 26.2 tok/s | solved, 46 s |
     | step 512 + 2 GB buffer cap | 3/3, 3/3, 3/3 | 18, 22, 24 | 33 s, 124 s, 322 s | 26.4 tok/s | solved, 44 s |

     The buffer-cache cap adds nothing on top (and its own run without the smaller step failed to load): not adopted.
4. **Speculative decoding** (`benches/general/spec_check.py`): the bundled DSpark drafter, `--draft-model <same folder>
   --draft-kind dflash --draft-block-size 4|5|8`. Others report a gain on code at short prompts and little or a loss at
   long thinking prompts (acceptance ~2.3/7 at 33k tokens, temperature 1). Result (results/spec-check.json), tok/s:

   | | write t=1 | write t=0 | edit 16k t=1 | edit t=0 | think t=1 | think t=0 | real task |
   |---|---|---|---|---|---|---|---|
   | no drafter | 30.5 | 29.2 | 25.9 | 20.0 | 30.2 | 27.7 | 42 s |
   | block 4 | 26.9 | 35.0 | 36.8 | 24.6 | 30.5 | 32.7 | 30 s |
   | **block 5** | 32.9 | 35.1 | 39.1 | 23.1 | 31.4 | 34.8 | 31 s |
   | block 8 | 33.3 | 25.2 | 31.7 | 18.5 | 33.5 | 26.7 | 54 s |

   Block 5 wins overall (+8% writing, +51% on a long-prompt rewrite, real task 42 -> 31 s, all solved).
   Next: `intuit/Inkling-2-Mini-dspark` (downloaded; retrained drafter, accept 4.36 vs 3.81 on H200) at blocks 4/5 (queue #21).
   Prompt-lookup (n-gram) drafting does not exist in mlx-vlm; it would suit code edits (much copied text).
5. **GPU features**: M6 neural accelerators. MLX #4781 (small-row quantized matmul, helps drafter verification) is in
   0.32.5, which we run. #4802 (int8 path for affine quantized matmul, 1.34-1.52x on 8-bit matmuls) is merged but not
   released, and does not cover the MoE expert kernel (`gather_qmm`): for this model only the 8-bit attention/head
   matmuls in prefill gain, est. <10-15%. Owner: "can't we do it now?": MLX main built from source into a venv clone
   (Xcode 27.2 + its Metal toolchain), compared with 0.32.5: `benches/general/mlx_main.py` (queue #25).
6. **Better 3-bit weights** (quality: the v5 gap 5/15 vs 7/15):
   - Quality check first: `VisualInference/Inkling-2-Mini-MLX-4bit` (16.5 GB download) on the same benches tells whether
     the gap is the 3-bit rounding at all.
   - Our own build with VisualInference's scripts (in the model folder: `extras/scripts` gptq.py, build_variant.py,
     recipes.py): experts 3-bit GPTQ except layers 20-23 at 4-bit (the original's highest-precision experts), ~14.0 GB.
     Needs the native checkpoint (20.2 GB download) and ~22 GB peak with the GPU free.
     Pipeline written 2026-12-07: `benches/general/build_q3mix.py` (queue: `results/bench_queue.py add script
     benches/general/build_q3mix.py`), resumable steps in models/build/q3mix: our own calibration (~58k tokens of
     coding chats from agentbox, Minimaton plan-status Go, pi's docs and Python stdlib, framed with the chat template;
     a 13k-token held-out split), Hessian capture one layer per pass (native 20.2 GB + 3.4 GB of Hessians a layer:
     two layers would pass 26 GB), GPTQ per layer, build_variant -> models/mlx/inkling-2-mini-mlx-q3mix (registered
     as `mlxvlm/inkling-2-mini-mlx-q3mix`), then held-out NLL of q3mix, the published 3-bit and the native ->
     results/q3mix-build.json. Waits for the native download (fails clearly until it is complete).
   - Off the shelf: `hermitdave/Inkling-2-Mini-MLX-RCO-3.5bpw` (13.4 GB, KL 0.052, top-1 89%).
   - Not useful here: mlx-vlm's AWQ and mixed_3_4 recipes skip MoE experts / use plain rounding; mlx-lm DWQ lacks Inkling 2.
7. **Harness** (agentbox): keep-going, thinking budget, ship-then-improve (0.3.1); build mode (explore -> plan -> red ->
   green -> refactor, a judge each step), the code-graph and web tools. Measured by results/build_mode_bench.py (queue #11)
   and the repo-explore bench (with/without graph).
8. **Benches, easiest to hardest** once 1-7 settle: smoke (queue #17), then the full set on this model only.

## Downloads (owner 2026-12-07: "download all")

| What | Size | Why |
|---|---|---|
| intuit/Inkling-2-Mini-dspark | 0.64 GB | better drafter, if step 4 shows a gain |
| VisualInference/Inkling-2-Mini-MLX-4bit | 16.5 GB | is the hard-bench gap the 3-bit rounding? |
| thinkingmachines/Inkling-2-Mini (native) | 20.2 GB | our own 3/4-bit mixed GPTQ build (~14 GB) |
| hermitdave/Inkling-2-Mini-MLX-RCO-3.5bpw | 13.4 GB | an alternative 3.5-bit |

## Log

- 2026-12-07: prefill step 512 adopted for all Inkling MLX servers (fixes long-prompt GPU out-of-memory with the
  prefix cache on); downloads all complete (4-bit, native, RCO, intuit drafter).
- 2026-12-07: drafter block 5 adopted candidate; KV-quant fix; APC long-prompt fix; MLX main build; all four downloads;
  own q3mix GPTQ build pipeline (layers 20-23 4-bit, calibrated on code) being written.
- 2026-12-06: full bench stopped (owner); MLX 3-bit chosen; KV check (quantized KV fails; memory is MLX's cache); spec
  check, memory check, smoke, build-mode bench queued.
