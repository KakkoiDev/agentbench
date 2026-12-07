# Qwen4 35B-A3B on a 32 GB Mac: table off the GPU, then expert pruning (spec, 2026-12-04)

Asked for on 2026-12-04 ("Could we do the pruning ourselves? … Spec out this project and make sure that you have the
latest information"). Status: **spec**. The 4-bit text build (mlx-community, 31.3 GB) is downloading. The research behind
it (expert pruning and merging as of December 2026, with sources) is summarised at the end.

## What the model is made of (read from the 4-bit build's weight headers)

Qwen4 35B-A3B, released 2026-12-03, Apache 2.0, a thinking model.
- **Layers:** 40, three of every four with linear attention.
- **Experts:** each layer has 256 routed experts (top-8) plus one shared expert, with hyper-connections around attention
  and the MLP.
- **Extras:** a per-layer embedding at layer 2 fed by an n-gram table, and one MTP layer.

| Part (4-bit, group 64) | Size | Share |
|---|---|---|
| Routed experts (`switch_mlp`, 40 × 256 × 3 matrices of 2048 × 512) | 18.1 GB | 58% |
| **n-gram table** (`layers.2.ple.ple_embedding.ngram_embedding`, 10,000,339 rows) | **11.5 GB** | 37% |
| Token embeddings and output head (248,320 × 2048, untied) | 0.6 GB | 2% |
| Attention, hyper-connections, norms | 0.9 GB | 3% |
| Shared experts, router | 0.1 GB | <1% |

The n-gram table is looked up, not multiplied: each token reads a few rows. It does not need to be in GPU memory. The
unsloth GGUFs ship it as a separate 11.5 GB file next to every quantization.

## The plan, in order of payoff

### Step 1: the n-gram table off the GPU (biggest win, no quality loss)

**Goal:** run the 4-bit model with the table read from a memory-mapped file on the CPU side: gather the rows a batch
needs, then send only those to the GPU. The GPU then holds about **19.8 GB plus the cache**. The KV cache is small
here: only every 4th layer keeps a full one.

**How:**
- In mlx-vlm/mlx-lm's `qwen4_moe` model, keep `ngram_embedding` as a NumPy memmap (or an MLX CPU array), not a Metal
  buffer.
- Replace its lookup with a CPU gather plus a host-to-GPU copy of the rows.
- Check that the outputs match the stock model's token for token on a few prompts (if the stock model fits at all; else
  compare against the unsloth GGUF in llama.cpp, which keeps the table apart).

**Then measure:** footprint, speed (gather cost per token), and whether a 128k window fits.

**Also check llama.cpp/Ollama:** the GGUF route may already keep the table out of GPU memory. If so, unsloth's
UD-IQ3_XXS needs only ~17 GB on the GPU, and Ollama works with no code of ours.

### Step 2: expert pruning (REAP), only if more room or speed is wanted

**Score**, per layer and routed expert *j*, averaged over the calibration tokens 𝒳ⱼ routed to it:

  Sⱼ = (1/|𝒳ⱼ|) · Σ_{x ∈ 𝒳ⱼ} gⱼ(x) · ‖fⱼ(x)‖₂

- gⱼ(x) is the router weight after top-8 renormalisation (Cerebras' 2026-03-11 fix: mean drop 2.6% → 1.9%).
- fⱼ(x) is the expert's output before gating.
- Prune the lowest Sⱼ, the same count in every layer.
- Never prune the shared expert or its gate. Keep "super experts" (rare, very large activations).
- Tie-break: keep a low-scoring expert that carries a large share of the Japanese or French routing.

**Streaming on 32 GB:**
- Embed the calibration set once.
- Then for each layer: load only that layer, run every sample's hidden states through it, record Sⱼ (hooks on the router
  and `switch_mlp`), keep the outputs as the next layer's input, free the layer.
- Hidden states for 1,536 samples × 4,096 tokens spill to disk in chunks.
- Same idea as REAP's `pruning-layerwise-cli.sh`.

**Calibration**, about 1,536 samples of up to 4,096 tokens, in the real chat template, tool format and thinking mode:

| Share | Content |
|---|---|
| 30% | our agentic coding traces (agentbench runs) plus open tool-use trajectories |
| 10% | function calling |
| 15% | code and code docs (Minimaton, agentbox, ai-core, agentbench) |
| 15% | reasoning: code, math, science |
| 30% | chat: 10% English, 12% Japanese, 8% French (open sets plus mini's requests) |

- Score on assistant tokens the model wrote itself where possible.
- Dedupe against every bench used to judge.
- Why the mix matters: the calibration domain moves the prune mask 4–9× more than resampling does. English-only
  calibration cost a non-English language a median 21 points at 25% pruning.

**Ratios:** 25% (keep 192), then 37.5% (keep 160). 50% (keep 128) is a stretch. REAP's mean coding drop at about 30B is
1.9% at 25% and 6.9% at 50%. Knowledge and multiple-choice drop more, and tool calling degrades at 50%.

**Applying it, with no requantisation:**
- Per layer, slice axis 0 of `switch_mlp.{gate,up,down}_proj.{weight,scales,biases}` and the router's rows, in the same
  order.
- Set `num_experts` to the kept count and keep `num_experts_per_tok` at 8.
- Check whether the router renormalises its top-8 (the config has no `norm_topk_prob`: read the model code).
- Prune the MTP layer the same way, or drop it.
- **Savings:** about 4.5 GB at 25% and 9 GB at 50%, on top of step 1.

**Later, if a ratio hurts:**
- non-uniform per-layer budgets (EvoESAP: up to +19.6% on MATH-500 at 50%);
- or reconstruction-based healing of the survivors with the router frozen (OptEP+EWU).

### Step 3: lower bits for the coldest experts (an alternative to pruning)

The same expert scores rank experts by use: hot ones stay at 4-bit, cold ones go to 3-bit or 2-bit, and the shared
expert and attention stay at 4-bit or more. REAP's own authors find quantising down to 4 bits beats pruning, and that
4-bit + 50% pruning beats 2-bit. Mixed bits per expert need the expert tensor split by bit width, since MLX quantises a
whole `switch_mlp` tensor at one width (unverified). Judged against step 2 at the same size.

## How a result is judged

The same rules as the Inkling work ([inkling-overthinking.md](inkling-overthinking.md)):
- **Our benches:** general-v1 (GSM8K, HumanEval+, MMLU-Pro, IFEval), the agentic coding benches, and mini's suites
  (English, Japanese, French).
- **Format checks:** tool-call validity and format errors.
- **Long context:** a check at 32k–128k (the hybrid attention is untested after pruning).
- **Drift check:** per-language loss against the unpruned model, plus wrong-language replies.
- **Per task, not averages:** pruning failures hide in averages.
- **Baselines:** each ratio against step 1's unpruned 4-bit on the same harness. The calibration set never overlaps a
  judging bench.

## Steps and cost

1. Download (running). Read the `qwen4_moe` model code in mlx-vlm (support added days ago; expect gaps).
2. Step 1: the table off the GPU, equivalence check, footprint and speed. About half a day.
3. Bench step 1's model, the way the Inklings were benched (queued after the Inkling rounds).
4. Calibration set (traces, code, multilingual chat), deduped. Layerwise REAP scoring: a few hours, reading from disk.
5. Prune 25% and 37.5%, then bench both. Then decide: stop, go to 50%, heal, or try step 3.
6. Write up: results in this file. A pruned model is published on Hugging Face only with the owner's OK.

## Risks

- **mlx-vlm's Qwen4 code is days old:** wrong outputs would make every number meaningless. Hence the equivalence check
  in step 1.
- **The CPU gather may cost speed.** 10M rows × 2048 dims at 4-bit, read a few rows per token, should be cheap, but it
  has to be measured.
- **Japanese erosion and knowledge loss from pruning.** Hence the language-balanced calibration and the per-language
  drift check.
- **Thinking-mode token use:** Qwen4 uses about 2.7× its size class's median time per task (Artificial Analysis), which
  is the same overthinking question as Inkling's.

## Research summary (2026-12-04)

| Method | Kind | Result |
|---|---|---|
| REAP (Cerebras, ICLR 2026) | pruning, router weight × output norm | Qwen3-30B code 0.558 → 0.551 (25%) / 0.541 (50%); Qwen3-Coder-480B SWE-bench 0.540 → 0.522 at 50% |
| EAN | pruning, activation norm | close behind REAP |
| Frequency | pruning | collapses at 50% on large models |
| HC-SMoE, M-SMoE | merging | fine on multiple choice, poor at generation |
| REAM (Samsung, 2026) | REAP scores, then merging | "often beats" baselines (no Qwen3.6 numbers) |
| HOPE (2026) | second-order, expert interactions | 50%: up to +6.1% on agentic coding over REAP (no code found) |
| OptEP+EWU (2026) | subset selection plus weight update | Qwen3-30B LiveCodeBench 56.6 vs REAP 52.5 at 50% |
| EvoESAP (2026) | non-uniform per-layer budgets | up to +19.6% MATH-500 at 50% |

**Community prunes:**
- 0xSero Qwen3.5/3.6-28B (REAP 20%; −3.4 MMLU, −3 HumanEval);
- FunPony Qwen3.5-REAP-20B-A3B (50%);
- mkleinegger reapify (pruned on NVFP4 weights directly).

None for Qwen4 yet.

**Tools:**
- CerebrasResearch/reap (PyTorch, with a layerwise script);
- JakeATX/reap-mlx (MLX: collect, run, apply; built for `switch_mlp` models; its apply step is not streamed).

**Sources:**
- REAP: arxiv.org/abs/2510.13999, github.com/CerebrasResearch/reap, cerebras.ai/blog/reap.
- Other methods: HOPE arXiv 2609.18916, OptEP 2610.27123, REAM 2604.04356, EvoESAP 2603.06003, gate renormalisation
  2610.41366.
- Evaluation and calibration: MoEXBench 2608.21693, the Lithuanian calibration study 2611.07654, cross-lingual
  calibration 2610.15578.
- Tools and releases: github.com/JakeATX/reap-mlx; the 0xSero, FunPony, mkleinegger and keithnull releases on Hugging
  Face.

Gathered by a research agent on 2026-12-04. Its unverified points (HOPE's details, REAM's numbers, OptEP's code, MLX
mixed bits per expert) are marked as such here.
