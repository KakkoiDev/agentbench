# Majorana-1 on the Mac mini: why it still does not work (2026-12-11)

Majorana-1 (SyzygyResearch) is Inkling-2-Mini packed to 1.716 bits per weight: one 5.71 GB file instead of our 20 GB
NVFP4 Inkling. On 2026-12-10 it did not load anywhere (the public fork had no Inkling support). Syzygy pushed the
update; on 2026-12-11 the owner said "download now, smoke it", then "try vulkan build first". It now **loads and answers
correctly, but runs entirely on the CPU at about 0.1-0.5 tokens/s**, on both the Metal and the Vulkan build. It failed
stage 1 of the model check ([checking-a-model.md](checking-a-model.md)) both times: "Say OK." took over 2 minutes.

## Short answer

Majorana's weights are **trellis** code streams, decoded by two operations: `TRELLIS_MM` (every matmul) and
`TRELLIS_GET_ROWS` (the embedding). The fork has kernels for these **only for CUDA (NVIDIA) and the CPU**. Neither
Metal nor Vulkan has them. So llama.cpp keeps the weights in CPU memory (5,290 MB on the CPU, 143 MB on the GPU, even
with "offloaded 49/49 layers") and runs the whole model on the CPU.

The fork's other special operations (`MACH1_*`, for its Mach-1 and Mach-2 models) do have Metal and Vulkan kernels, and
they pass their op tests on this Mac. A first version of this report blamed them; Majorana does not use them.

```mermaid
flowchart LR
    W["Majorana-1.gguf<br/>5.71 GB, 1.716 bits/weight<br/>trellis code streams"] --> F["llama.cpp-mach fork<br/>(78a537e)"]
    F --> T{"Kernels for TRELLIS_MM<br/>and TRELLIS_GET_ROWS?"}
    T -->|"CUDA (NVIDIA)"| C["yes: weights on the GPU<br/>the fast path"]
    T -->|"Metal (this Mac)"| N1["no"]
    T -->|"Vulkan via MoltenVK<br/>(this Mac)"| N2["no"]
    N1 --> CPU["weights stay in CPU memory<br/>(5,290 MB CPU / 143 MB GPU)<br/>every matmul on the CPU"]
    N2 --> CPU
    CPU --> R["0.23 tok/s reading, 0.11 tok/s writing<br/>(9 s per token)<br/>stage 1: fail"]
    style C fill:#d4edda
    style R fill:#f8d7da
    style CPU fill:#fff3cd
```

## What was done and measured

| Step | Result |
|---|---|
| Build with Metal (`-DGGML_METAL=ON -DGGML_METAL_EMBED_LIBRARY=ON`, cmake from nix, nothing installed) | built |
| Build with Vulkan (`-DGGML_VULKAN=ON`; Homebrew's MoltenVK and Vulkan loader; Vulkan headers, SPIR-V headers and `glslc` from nix for the build only) | built; sees "Apple M6 (MoltenVK)" |
| `MACH1_*` op tests against the CPU reference | Metal: 7 of 11 supported, all pass. Vulkan: 11 of 11 pass. **Not used by Majorana.** |
| Trellis kernels in the source (`grep GGML_OP_TRELLIS ggml/src/ggml-*`) | CUDA: 3 files, CPU: 1, **Metal: 0, Vulkan: 0** |
| Load (`-ngl 99 -fa on`) | ~20 s, 6.3 GB; log: "offloaded 49/49 layers", but **CPU model buffer 5,289.65 MiB, Vulkan0 model buffer 143.22 MiB** |
| "The capital of France is" (Vulkan build, 8 tokens) | answers "Paris": the weights and the CPU decoding are right. Reading **0.23 tok/s**, writing **0.11 tok/s**, CPU at 200% |
| Model check, Metal build | stage 1 fail: "'Say OK.': too slow: 121.2 s" |
| Model check, Vulkan build | stage 1 fail: "'Say OK.': too slow: 128.6 s" |

For scale: the NVFP4 Inkling in Ollama reads at 757 tok/s on the same Mac.

## Why "offloaded to GPU" still means CPU

llama.cpp asks each backend, tensor by tensor, whether it can hold and compute that kind of weight. For a trellis
tensor, Metal and Vulkan have no operation that reads it, so the loader puts it in a CPU buffer, and the scheduler runs
each operation where its weights are. Only the small parts (norms, attention bits, the KV cache) land on the GPU.

```mermaid
sequenceDiagram
    participant L as Loader
    participant G as GPU (Metal or Vulkan)
    participant C as CPU
    L->>G: can you run TRELLIS_MM on this tensor?
    G-->>L: no kernel
    L->>C: keep the tensor in CPU memory (5.3 GB)
    Note over G,C: each token, each of 49 layers
    G->>G: small ops (norms, attention parts, KV cache)
    G->>C: activations
    C->>C: TRELLIS_MM: decode 1.7-bit code streams<br/>in software, then multiply (most of the work)
    C->>G: results
    Note over C: CPU at 200%: the decoding is the bottleneck
```

The CPU path is the fork's reference implementation; the fork's docs say its CPU decoding is "usable but slow" and
recommend a GPU.

## Can it be fixed?

Yes, but not with a setting. The slowness has two layers, and only the second is a real fix.

1. **The CPU path is slower than it has to be (hours of work, still unusable).** The trellis CPU kernel
   (`ggml-cpu/ops.cpp`, `ggml_compute_forward_trellis_mm`) is plain scalar C++: it decodes every weight from its code
   stream again on every token, with no NEON SIMD. llama.cpp's default thread count follows the performance cores, and
   this M6 reports 2 (`hw.perflevel0.physicalcpu`): the server ran at 200% CPU. More threads (`-t 10`) and NEON code
   might give several times the speed; from 0.11 tok/s that is still well under 1 tok/s. Not tested (the download was
   deleted); not worth doing for its own sake.
2. **GPU kernels for the two trellis ops (the real fix, days to weeks).** Port `ggml-cuda/trellis.cu` (3,680 lines:
   the decode, the expert matmul, the embedding gather) to Metal, register `TRELLIS_MM` and `TRELLIS_GET_ROWS` in the
   Metal backend so the loader puts the weights on the GPU, and test against the CPU reference with `test-backend-ops`.
   The speed it would reach is unknown: decoding 1.7-bit trellis codes costs GPU compute that a plain 4-bit model does
   not pay.

What a fix would buy: Inkling in about 6 GB instead of 20 GB (the NVFP4 build) or 12-13 GB (MLX 3-bit), room for a
second model or a longer window. What it would not: more quality than the Inkling builds we run today.

```mermaid
flowchart TD
    S["Majorana-1: no trellis kernels<br/>for Metal or Vulkan"] --> A["Ask Syzygy for Metal kernels<br/>(HF discussion on the GGUF repo)"]
    S --> B["Faster CPU path:<br/>-t 10 + NEON decode"]
    S --> C["Port trellis.cu to Metal<br/>(3,680 lines of CUDA)"]
    S --> D["Unpack to MXFP8<br/>(decode.py materialize)"]
    A --> A1["no cost; recheck the fork"]
    B --> B1["hours; maybe several times faster,<br/>still under 1 tok/s"]
    C --> C1["days to weeks; the only route to a<br/>usable speed; speed unknown"]
    D --> D1["~26 GB: bigger than our 20 GB<br/>NVFP4 Inkling; no point"]
    style A1 fill:#d4edda
    style B1 fill:#f8d7da
    style D1 fill:#f8d7da
```

**Recommendation:** ask Syzygy whether Metal trellis kernels are planned (free), and recheck the fork
(`git pull && grep -rl GGML_OP_TRELLIS ggml/src/ggml-metal ggml/src/ggml-vulkan`). Port the kernels ourselves only if
fitting Inkling in 6 GB matters enough to spend days on it. The download is deleted (lean Mac); re-download when a
build has the kernels.

## Files

- engine entries: `benches/local_engines.py` `llamacpp/majorana-1` (Metal build) and `llamacpp/majorana-1-vulkan`
  (Vulkan build, MoltenVK through `VK_ICD_FILENAMES`); a model's `bin` and `env` name its build and environment
- the check's results: `results/quick-check/llamacpp-majorana-1*.json` and the table's Works column
- the fork: `~/Code/llama.cpp-mach` (`build/` Metal, `build-vulkan/` Vulkan); its backend notes: `docs/mach1.md`
