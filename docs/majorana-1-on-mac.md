# Majorana-1 on the Mac mini: from CPU-only to the GPU (2026-12-11)

Majorana-1 (SyzygyResearch) is Inkling-2-Mini packed to 1.716 bits per weight: one 5.71 GB file instead of our 20 GB
NVFP4 Inkling. On the morning of 2026-12-11 it loaded and answered correctly on the Mac mini, but **ran entirely on the
CPU at 0.11 tokens/s** and failed stage 1 of the model check ([checking-a-model.md](checking-a-model.md)). The same day
the owner asked to "make it work on metal": we wrote Metal kernels for its two trellis operations, then made them faster.
It now **runs on the GPU and writes at about 18 tokens/s (160x)**, reads prompts at about 80 tokens/s, and
**passes the whole model check**: 12 of 12 quick tests, recall 3 of 3 (to 33k tokens), the agent task solved, 6 of 7
parallel answers right, 10.2 GB peak. The kernels are on branch `metal-trellis` of our clone of the fork, not yet offered upstream.

The site page (built from the saved logs): `site/reports/majorana-1.html`, by `scripts/majorana_report.py`.

## The cause

Majorana's weights are **trellis** code streams, read by two operations: `TRELLIS_MM` (every matmul) and
`TRELLIS_GET_ROWS` (the embedding). The fork ([SyzygyResearch/llama.cpp-mach](https://github.com/SyzygyResearch/llama.cpp-mach),
78a537e) had kernels for them **only for CUDA (NVIDIA) and the CPU**. llama.cpp asks each backend, tensor by tensor,
whether it can compute that kind of weight; Metal and Vulkan said no, so 5,290 MiB of weights stayed in CPU memory
(143 MiB on the GPU, despite "offloaded 49/49 layers") and every matmul ran in the CPU's scalar reference code on 2
cores. The Vulkan build (MoltenVK) ended in the same place. The fork's other special operations (`MACH1_*`) serve its
Mach-1 and Mach-2 models; Majorana does not use them (a first version of this report blamed them).

```mermaid
flowchart LR
    W["Majorana-1.gguf<br/>1.716 bits/weight<br/>trellis code streams"] --> T{"GPU code for<br/>TRELLIS_MM,<br/>TRELLIS_GET_ROWS?"}
    T -->|"CUDA"| C["yes"]
    T -->|"Metal, Vulkan (before)"| N["no: weights in CPU memory<br/>0.11 tok/s"]
    T -->|"Metal (branch metal-trellis)"| M["yes: 5,433 MiB on the GPU<br/>~18 tok/s"]
    style N fill:#f8d7da
    style M fill:#d4edda
```

## How a trellis matmul works

Read from the CPU reference (`ggml-cpu/ops.cpp`, `ggml_compute_forward_trellis_mm`, 369 lines with its helpers). A
weight matrix is stored as 16x16 tiles. Each tile is a tail-biting bit stream; weight k of the tile is the codebook entry
picked by a hash of the 16 bits starting at bit `k*bits` (HASH kind, 1-4 bits per weight), or one of 4 bytes of a hash
for 4 weights (VHASH kind, 2-10 bits), or plain NVFP4. A per-tile gamma (along anti-diagonal "waves" of tiles, or per
column) scales the tile; some matrices add per-row-group scales. Around the decode sit two rotations: the input is
sign-flipped and Walsh-Hadamard transformed (power-of-two runs, then an order-12 or order-20 Hadamard factor), and the
output gets the same treatment in blocks, then a scale. MoE layers pick each token's experts through `ids`.

```mermaid
flowchart LR
    X["x (one token)"] --> P1["1. signs, Hadamard<br/>(input rotation)"]
    P1 --> P2["2. for each 16x16 tile:<br/>state = 16 bits of the stream<br/>w = codebook[hash(state)] * gamma<br/>z += w * x"]
    P2 --> P3["3. Hadamard in blocks,<br/>signs, scale<br/>(output rotation)"]
    P3 --> Y["y"]
```

## The port (correctness first)

1. **Kernels** (`ggml/src/ggml-metal/kernels/trellis.metal`): the three phases of `TRELLIS_MM` as three Metal kernels
   (input rotation, decode-and-multiply, output rotation), and `TRELLIS_GET_ROWS` (decode, DCT-III across chunks,
   Hadamard within chunks, signs). Wired like the fork's `MACH1_RT_MM`: `supports_op` in `ggml-metal-device.m`, the
   dispatch and the scratch size (`ggml-metal-ops.cpp`, `ggml-metal.cpp`), the library list (an X-macro in
   `ggml-metal-device.m`), the build list (`CMakeLists.txt`), and `GGML_OP_TRELLIS_MM` in the list of ops whose
   allocation may grow (`ggml-backend.cpp`, for the scratch).
2. **Checked against the CPU** with the fork's own op tests: `test-backend-ops -o TRELLIS_MM -b MTL0` compares the Metal
   result with the CPU reference on random code streams, for every kind and rate, dense and MoE, with and without
   row-group and in/out scales. All pass from the first build that ran; we added cases with 16,384 output rows (larger
   than threadgroup memory, like the output head). Now 193/193 and 3/3.
3. **Two bugs the op tests could not see**, found by loading the model: the kernel library was not registered (an
   X-macro list beside the build list), and the model loader probes `supports_op` with a stand-in op that has only its
   first source set; reading the others crashed the server (exit 139). The check now accepts the probe and checks the
   shapes on the real graph ops.
4. **Result:** all 49 layers and 5,433 MiB of weights on the GPU, load in 4 s, "Paris" for "The capital of France is",
   the same greedy text as the CPU path.

## Making it fast

Measured on "The capital of France is" (48 tokens written, greedy) and a 438-token prompt, one step at a time; the logs
are in `results/majorana-1/metal-steps/`.

| Step | Writing (tok/s) | Prompt (tok/s) |
|---|---|---|
| CPU only (before) | 0.11 | 0.23 |
| 1. Metal kernels, one thread per weight | 0.64 | 1.95 (5 tokens) |
| 2. Flash attention off (the fork's Metal flash attention refused this model: 97 graph splits) | 0.68 | 2.04 (5 tokens) |
| 3. Output head on the GPU | 3.47 | 4.01 (5 tokens) |
| 4. Read each 16-bit state with two word loads | 8.66 | 10.8 (5 tokens) |
| 5. Share each decoded weight across 8 prompt tokens, first try | 5.48 | 8.31 |
| 6. Same, with 1-token and 8-token kernels, MoE tokens gathered per expert | 8.63 | 30.1 |
| 7. A simdgroup per tile, 8 weights per lane | **17.8** | **80.8** |
| Ceiling: step 7 with the decode skipped (wrong answers, timing only) | 45.4 | 374 |

What each step taught:

- **Step 2-3: find what still runs on the CPU.** `GGML_SCHED_DEBUG=2` with `--verbose` lists the graph splits and the
  ops in the CPU ones. Flash attention went to the CPU (Metal's flash attention did not take this model's attention);
  with it off, only 3 nodes at the end were left: the output head. Its 200,058 rows did not fit the output kernel's
  threadgroup memory, so `supports_op` refused it and 460M weights per token were decoded on 2 CPU cores. The output
  rotation only mixes rows within blocks of `rot_out`, so it now runs one block at a time and any height fits.
- **Step 4: the obvious waste.** Each weight read its 16-bit state one bit at a time (16 loads); the 16 bits span at
  most two 16-bit words.
- **Step 5-6: prompts.** A prompt token decoded every weight again. Decoding once for 8 tokens helped dense layers but
  not MoE (each token's experts differ), and one kernel for both cases made single tokens pay for 8 tokens' registers.
  Separate 1-token and 8-token kernels fixed writing; a MoE kernel that runs per expert and gathers the tokens routed to
  it fixed prompts. 16 or 32 tokens per decode measured slower than 8.
- **Step 7: latency, not arithmetic.** Timing each phase on the model's own shapes (perf cases in `test-backend-ops`,
  logged during one token) showed the decode-and-multiply at 95% of the time, and trimming instructions (a gamma table,
  16-bit hash multiplies, the codebook in threadgroup memory) gave only 10%. Each thread was walking 144 tiles, one
  dependent chain of loads per tile. Giving a whole tile to a simdgroup, with each lane decoding 8 neighbouring weights
  (8 independent chains that share code words) and the 8 simdgroups splitting the tiles, halved every kernel. NVFP4
  experts had a separate problem: 64-bit integer division per weight, which the GPU emulates; 32-bit offsets made them
  38x faster.

Per token now: about 3.9B weights decoded (MoE gate/up 1.6B, MoE down 0.8B, attention and shared layers 1.0B, the output
head 0.46B), in about 34 ms; everything else (attention, routing, rotations, 11,000 graph nodes) about 22 ms.

## The model check (2026-12-11 13:20, `results/quick-check/llamacpp-majorana-1.json`)

| Check | Before (CPU only) | After (Metal) |
|---|---|---|
| Stage 1: does it work | fail: "Say OK." 121 s | pass: "Say OK." 2.5 s, 17*23 3.1 s, two requests at once both complete |
| Quick tests | not run | 12 of 12 right, median answer 10.4 s |
| Recall (a code hidden in a long prompt) | not run | 3 of 3 (4k, 33k at 20%, 33k at 80%) |
| Reading a prompt | 0.23 tok/s | 81 tok/s at 4k, 69 tok/s at 33k (8 minutes) |
| Writing | 0.11 tok/s | 17.9 tok/s |
| Parallel requests (1 slot, extra requests wait) | not run | 6 of 7 right |
| Agent task (fix code until hidden tests pass) | not run | solved, 4/4 hidden tests, 121 s |
| Memory | | 7.5 GB idle, 10.2 GB peak |

The first run gave the server a 16k context and the two 32k recall prompts were refused (HTTP 400); the engine entry now
serves 36k.

## What is left

- **Prompts** are still 5x under the ceiling. The real fix is a tiled matmul: decode a tile into threadgroup memory once
  and multiply it against many tokens with the GPU's matrix units, for MoE after sorting tokens by expert.
- **Writing** is at 40% of its ceiling (45 tok/s); the rest of the decode cost is code-word loads and the codebook
  gather. The 22 ms outside the decode is the fork's graph (11,000 nodes per token).
- **Flash attention** on Metal refuses this model; off costs little at short context, more at long context.
- **Upstream:** the branch is local (3 commits plus tests). Offering it to SyzygyResearch waits for the owner.

## Files

- the fork with the kernels: `~/Code/llama.cpp-mach`, branch `metal-trellis` (`build/` is the Metal build); kernels in
  `ggml/src/ggml-metal/kernels/trellis.metal`, host code at the end of `ggml-metal-ops.cpp`
- engine entry: `benches/local_engines.py` `llamacpp/majorana-1` (flash attention off, 36k context: the KV cache costs
  about 196 KB a token, so 128k would need about 26 GB); `llamacpp/majorana-1-vulkan` is the Vulkan build, still CPU-only
- the check's results: `results/quick-check/llamacpp-majorana-1.json`
- evidence: `results/majorana-1/` (before: server logs, op tests, the CPU completion; after: `metal-steps/` step logs,
  `metal-trellis-load.log`, `perf-*.txt` kernel timings, `optests-metal-trellis.log`)
