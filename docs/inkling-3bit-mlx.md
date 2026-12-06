# Making the MLX 3-bit Inkling as good as it can be (and the checklist for any model)

Owner, 2026-12-06: "Use mlx ... Let's just optimize inkling 3bit mlx as much as possible. We will document everything and
reuse it on other models too." The 3-bit matters because it saves ~7-11 GB against the 4-bit and makes the model usable on
smaller Macs. Then: max out every bench, from easiest to hardest.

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
   - quantized KV cache (`--kv-bits 8|4`, TurboQuant 3.5): **does not run** on Inkling 2 in mlx-vlm 0.8.2 (the model's
     attention reads `k.shape`, the quantized cache returns tuples: HTTP 500). Worth at most ~1-1.5 GB at 96k (4 global
     layers x 8 KV heads x 128 x 2 x 2 bytes ~ 16 KB/token). Parked; a patch would dequantize on fetch.
   - buffer-cache cap (`variants/cache_limit.py`, 2 GB) and a smaller prefill step (`--prefill-step-size 512`):
     RESULT PENDING (queue #18).
4. **Speculative decoding** (`benches/general/spec_check.py`): the bundled DSpark drafter, `--draft-model <same folder>
   --draft-kind dflash --draft-block-size 4|5|8`. Others report a gain on code at short prompts and little or a loss at
   long thinking prompts (acceptance ~2.3/7 at 33k tokens, temperature 1). Plain build: 30.5 tok/s writing new code
   (t=1), 29.2 (t=0). RESULT PENDING (queue #15).
   Next if it helps: `intuit/Inkling-2-Mini-dspark` (0.64 GB, retrained drafter, accept 4.36 vs 3.81 on H200), needs OK.
   Prompt-lookup (n-gram) drafting does not exist in mlx-vlm; it would suit code edits (much copied text).
5. **GPU features**: M6 neural accelerators. MLX #4781 (small-row quantized matmul, helps drafter verification) is in
   0.32.5, which we run. #4802 (int8 path for affine quantized matmul, 1.34-1.52x on 8-bit matmuls) is merged but not
   released, and does not cover the MoE expert kernel (`gather_qmm`): for this model only the 8-bit attention/head
   matmuls in prefill gain, est. <10-15%. Try when MLX releases it (or build MLX main).
6. **Better 3-bit weights** (quality: the v5 gap 5/15 vs 7/15):
   - Quality check first: `VisualInference/Inkling-2-Mini-MLX-4bit` (16.5 GB download) on the same benches tells whether
     the gap is the 3-bit rounding at all.
   - Our own build with VisualInference's scripts (in the model folder: `extras/scripts` gptq.py, build_variant.py,
     recipes.py): experts 3-bit GPTQ except layers 20-23 at 4-bit (the original's highest-precision experts), ~14.0 GB.
     Needs the native checkpoint (20.2 GB download) and ~22 GB peak with the GPU free.
   - Off the shelf: `hermitdave/Inkling-2-Mini-MLX-RCO-3.5bpw` (13.4 GB, KL 0.052, top-1 89%).
   - Not useful here: mlx-vlm's AWQ and mixed_3_4 recipes skip MoE experts / use plain rounding; mlx-lm DWQ lacks Inkling 2.
7. **Harness** (agentbox): keep-going, thinking budget, ship-then-improve (0.3.1); build mode (explore -> plan -> red ->
   green -> refactor, a judge each step), the code-graph and web tools. Measured by results/build_mode_bench.py (queue #11)
   and the repo-explore bench (with/without graph).
8. **Benches, easiest to hardest** once 1-7 settle: smoke (queue #17), then the full set on this model only.

## Downloads that need the owner's OK

| What | Size | Why |
|---|---|---|
| intuit/Inkling-2-Mini-dspark | 0.64 GB | better drafter, if step 4 shows a gain |
| VisualInference/Inkling-2-Mini-MLX-4bit | 16.5 GB | is the hard-bench gap the 3-bit rounding? |
| thinkingmachines/Inkling-2-Mini (native) | 20.2 GB | our own 3/4-bit mixed GPTQ build (~14 GB) |
| hermitdave/Inkling-2-Mini-MLX-RCO-3.5bpw | 13.4 GB | an alternative 3.5-bit |

## Log

- 2026-12-06: full bench stopped (owner); MLX 3-bit chosen; KV check (quantized KV fails; memory is MLX's cache); spec
  check, memory check, smoke, build-mode bench queued.
