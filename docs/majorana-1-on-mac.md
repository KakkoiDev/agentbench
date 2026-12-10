# Majorana-1 on the Mac mini: why it still does not work (2026-12-11)

Majorana-1 (SyzygyResearch) is Inkling-2-Mini packed to 1.716 bits per weight: one 5.71 GB file instead of our 20 GB
NVFP4 Inkling. On 2026-12-10 it did not load anywhere (the public fork had no Inkling support). Syzygy pushed the
update; on 2026-12-11 the owner said "download now, smoke it". It now **loads, but is far too slow to use**: it failed
stage 1 of the model check ([checking-a-model.md](checking-a-model.md)) — "Say OK." took over 2 minutes.

## Short answer

The fork has GPU kernels for Majorana's special operations only on CUDA (NVIDIA), and on Vulkan. On Apple's Metal, 7 of
its 12 operations run on the GPU and **5 run on the CPU**, including, by their names, the expert matmuls
(`EXP_MM`, `EXP_BASIS`) and the dense matmul (`NE_MM`). The fork's own docs say so: "The fast decode path is CUDA ...
Other backends run the codec ops on the CPU." The result on the M6: prompt reading at **0.5 tokens/s**, against
**757 tok/s** for the NVFP4 Inkling in Ollama.

```mermaid
flowchart LR
    W["Majorana-1.gguf<br/>5.71 GB, 1.716 bits/weight<br/>packed code streams"] --> F["llama.cpp-mach fork<br/>(78a537e, built with Metal)"]
    F --> B{"Backend for each<br/>MACH1 operation"}
    B -->|"CUDA (NVIDIA)"| C["all 12 ops + fused kernels<br/>the fast path"]
    B -->|"Vulkan"| V["11 of 12 ops<br/>no fusion, not certified"]
    B -->|"Metal (this Mac)"| M["7 of 12 ops on the GPU"]
    M --> CPU["5 ops on the CPU:<br/>EXP_MM, EXP_BASIS, NE_MM,<br/>EMBED_ROWS, ARGMAX_MASKED"]
    CPU --> R["0.5 tok/s prompt reading<br/>'Say OK.' over 2 min<br/>stage 1: fail"]
    style C fill:#d4edda
    style R fill:#f8d7da
    style CPU fill:#fff3cd
```

## What was done and measured

| Step | Result |
|---|---|
| Build the fork (`cmake -B build -DGGML_METAL=ON -DGGML_METAL_EMBED_LIBRARY=ON`, cmake from nix, no install) | built: `llama-server`, `llama-cli`, `test-backend-ops` |
| Op tests on Metal against the CPU reference (`test-backend-ops -o MACH1_* -b MTL0`) | `RT_MM`, `HEAD_MM`, `EMBED_GATHER`, `DA_MM`, `INT_MM`, `DA_EMBED`, `D4_MM`: **OK**. `EXP_MM`, `EXP_BASIS`, `NE_MM`, `EMBED_ROWS`: **not supported** on Metal |
| Load the model (`-ngl 99 -fa on -c 8192`) | loaded in ~20 s, 6.3 GB resident: the 1.7-bit size holds |
| One short question (17*23) | prompt read at **0.5 tok/s** (12 tokens in 21.8 s); no answer after 4 minutes, stopped. CPU at 200% |
| Model check (`benches/quick_check.py llamacpp/majorana-1`) | **stage 1 fail**: "'Say OK.': too slow: 121.2 s (limit 120 s)", stopped after 6 minutes |

So the weights, the file format and the GPU kernels that exist are fine: the 7 Metal ops give the same results as the
CPU reference. What is missing is GPU code for the other 5.

## Why the CPU operations make it this slow

Every layer of the model mixes operations of both kinds, so the work goes back and forth between GPU and CPU many times
per token. The scheduler splits the graph at each switch; each split waits for the other side to finish.

```mermaid
sequenceDiagram
    participant G as GPU (Metal)
    participant C as CPU
    Note over G,C: one token, one layer (repeated for every layer)
    G->>G: attention parts (RT_MM, DA_MM, ...)
    G->>C: hand over activations
    C->>C: NE_MM (dense matmul, packed weights)
    C->>G: hand back
    G->>G: router, norms
    G->>C: hand over
    C->>C: EXP_BASIS + EXP_MM (the experts: most of the weights)
    C->>G: hand back
    Note over C: CPU decodes 1.7-bit code streams in software:<br/>slow even alone (fork docs: ~3-5x behind<br/>a Q4_K_M model on x86 CPUs)
```

Two things are measured (the unsupported ops, 0.5 tok/s, 200% CPU); two are likely but not measured:

- **The experts are on the CPU.** Inkling is a mixture-of-experts model; the expert weights are most of the file, so the
  bulk of the work runs on the CPU (from the op names and Metal's op list).
- **The CPU path is not using the whole chip**: 200% is two of the M6's 12 cores. The fork's CPU kernels are tuned for
  x86 (AVX-512, AVX2); NEON exists but its speed on Apple chips is not documented.

## The options

```mermaid
flowchart TD
    S["Majorana-1 too slow on Metal"] --> A["1. Vulkan build via MoltenVK<br/>(11 of 12 ops on the GPU)"]
    S --> B["2. Wait for Metal kernels<br/>from Syzygy"]
    S --> C["3. Write the 5 Metal kernels<br/>ourselves"]
    S --> D["4. Unpack to MXFP8<br/>(decode.py materialize)"]
    A --> A1["~1 h: install the Vulkan SDK + glslc,<br/>build, op tests, model check.<br/>MoltenVK translates Vulkan to Metal: overhead,<br/>multi-pass expert matmuls, no fusion.<br/>Speed unknown."]
    B --> B1["no cost; ask on the GGUF repo's<br/>HF discussions; recheck weekly"]
    C --> C1["days: trellis code-stream decoding in<br/>Metal shaders, tested against the CPU reference"]
    D --> D1["~26 GB: bigger than our 20 GB NVFP4 Inkling.<br/>Removes the whole point"]
    style D1 fill:#f8d7da
    style B1 fill:#d4edda
```

**Recommendation:** delete the 5.3 GB download now (keep the Mac lean), keep the 422 MB build to retest
(`~/Code/llama.cpp-mach`: `git pull` and rebuild), and recheck when Syzygy adds Metal kernels (option 2). The Vulkan
try (option 1) costs about an hour for an unknown result; worth it only if the owner wants the 1.7-bit Inkling on this
Mac badly. If a Metal or Vulkan build passes stage 1, the next steps are the rest of the model check and ladder rung 1
against the NVFP4 Inkling.

## Files

- engine entry: `benches/local_engines.py` `llamacpp/majorana-1` (`bin` names the fork's server)
- the check's result: `results/quick-check/llamacpp-majorana-1.json` and the table's Works column
- the fork's backend matrix: `~/Code/llama.cpp-mach/docs/mach1.md` ("Backend support")
