# TurboQuant assessment — 2026-12-15

Follow-up: [Liquid/Flint campaign, backend failures and provisional results](../docs/experiments/2026-12-15-turboquant-liquid.md). The assessment below preceded that campaign.

Worth testing for long contexts and concurrent requests; **no measured speedup
for our Majorana/Flint setup yet**. No runtime settings or weights changed, and no
GPU benchmark was launched alongside the active Nav agent.

## What it changes

TurboQuant compresses vectors, including the attention KV cache. Random rotation
followed by scalar quantization reduces distortion; a residual QJL stage targets
inner-product bias. The paper reports unchanged quality at 3.5 bits/channel and
small degradation at 2.5 in its experiments. That is an experimental result, not a
universal losslessness guarantee. [Paper](https://arxiv.org/abs/2504.19874)

Google reports at least sixfold KV-memory reduction in its tested configurations.
Its **up to eightfold speedup concerns attention-logit computation on H100**,
comparing 4-bit keys with 32-bit keys. It does not mean eightfold end-to-end token
speed on Apple Silicon. [Google Research](https://research.google/blog/turboquant-redefining-ai-efficiency-with-extreme-compression/)

This compresses KV, not the 1.7-bit Majorana weights. It cannot repair tool JSON,
planning loops or faulty code. It may permit longer contexts or additional
request slots if KV is the limiting allocation.

Total memory is weights + KV + other allocations. Hypothetically, 20 GiB weights
+ 8 GiB fp16 KV + 2 GiB other = 30 GiB. At 3.5 bits instead of 16, the ideal KV
payload becomes 1.75 GiB and total 23.75 GiB: about 21% saved, before metadata and
scratch. **Illustration only**, not a measured Majorana RAM estimate.

## Implementation evidence

| Path reviewed | Evidence and practical consequence |
|---|---|
| [Apple MLX Swift LM](https://github.com/ml-explore/mlx-swift-lm/blob/main/Libraries/MLXLMCommon/Documentation.docc/kv-cache-quantization.md) | Official `.turboQuant(.balanced)` strategy uses Hadamard rotation and a Lloyd-Max codebook. TurboQuant still prefills in fp16 then converts on first decode: decode savings do not guarantee a smaller prefill peak. Rotating caches are not compressible; inspect compatibility status to avoid a no-op. This proves Swift support, not our Agentbox Python integration. |
| [Python MLX LM cache](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/models/cache.py) | Reviewed cache module has ordinary quantized caches; no TurboQuant identifier found. This alone does not prove absence throughout the project. |
| [llama.cpp CLI cache types](https://github.com/ggml-org/llama.cpp/blob/master/common/arg.cpp) | Reviewed main list contains f32/f16/bf16/f8 and conventional q/iq types, not a TurboQuant selector. No evidence for a drop-in flag in our installed patched build. |
| [Metal TQ4 discussion](https://github.com/ggml-org/llama.cpp/discussions/21243) | Experimental implementation discussion; not proof that Agentbox's installed server has a compatible production path. |
| [Raudbjorn fork](https://github.com/Raudbjorn/ggml-llama.cpp) | Explicitly excludes Metal support. Not a Mac drop-in recommendation. |

These are moving main-branch sources reviewed on the date above; pin commits before
an experiment. Agentbox's Majorana launcher uses a patched llama.cpp-mach server,
FlashAttention and DSpark drafting. Compatibility must include draft rollback,
cache reuse and the actual model, not just a successful server startup.

## Experiment to run next

1. Freeze model/tokenizer/build commits, prompts, context, seed and request slots.
   Confirm the backend actually allocated compressed KV and record per-layer bytes.
2. Compare current fp16 with supported q8/q4 first. Add TurboQuant only through a
   verified Metal build, as an explicit variant; keep the installed runtime intact.
3. Test short and long prompts, one and two concurrent requests. Record prefill
   peak and decode peak memory, KV bytes/slot, TTFT, prefill/decode throughput,
   per-request latency (p50/p95), total throughput and draft acceptance.
4. Run AgentBench recovery-v1 and the real Textual repair trial with unchanged
   tests. Record malformed calls, unfinished tasks, output changes and failures;
   compression is lossy even if these cases retain their scores.
5. Run three repeats per setting, one GPU job at a time under `.bench.lock`.
   Retain raw output and rejected settings; use the local-AI collector afterward.

For SSD-bound GLM, cache compression does not reduce expert weight reads directly.
Only additional usable expert-cache space or reduced attention cost could help;
measure the changed bottleneck rather than transferring the H100 headline.
