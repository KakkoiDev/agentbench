# Jeveration: fast image generation — reviewed 2026-12-15

This is the model the user called “jevation.” A real-model smoke now passes
after the Liquid campaign completed. Broader warm-latency and quality benches
remain pending. Never run the image pipeline alongside a text-model campaign.

## Evidence

The authors' release generates a complete 512×512 image through one coordinated
prediction over image codes. It also supports image-to-image and dense prediction.
Their reported 78 ms text-to-image latency is on one NVIDIA H200, not Apple
Silicon. The official inference instructions target Python 3.12 and CUDA, with
additional backbone/tokenizer/text-tower downloads beyond the 6.5 GB task weights.
[Paper](https://arxiv.org/abs/2611.24738),
[official inference repository](https://github.com/Carol-lyh/Jeveration).

There is an **unofficial Apple MLX port**, not a standard mlx-lm or mlx-vlm model.
Its author reports about 0.5 s text-to-image after loading on an M3 Pro, with int8
weights about 6.2 GB and peak memory 7.4 GB. The reported agreement with reference
image codes is 91% on one text-to-image example; this is not a full quality benchmark.
The int4 version is smaller but changes outputs further. Use int8 first as a
quality-oriented local candidate. These are upstream self-reported figures,
not AgentBench measurements. [MLX int8 model card](https://huggingface.co/c2p-cmd/Jeveration-MLX-8bit).

Reviewed code is locally in ignored `engines/jeveration-mlx-port`, commit
`c16e0a899ff0b12cb53145a48e6be6165fb39b21`.
Model revisions inspected via Hub metadata (the int8 bundle was subsequently downloaded):

| Candidate | Revision |
|---|---|
| c2p-cmd/Jeveration-MLX-8bit | `5f8f1a985b73498df4943044ff2261af7fa145ff` |
| c2p-cmd/Jeveration-MLX-4bit | `90cca091e164871e6976872f093988bad825a84e` |
| linlinlinlinsdada/Jeveration | `48c66dceebe76fbfa588072547d5360f8029ee29` |

The MLX generate CLI accepts `--device mlx --weights FOLDER`, prompt(s), seed,
batch size and output directory. It loads one pipeline for multiple prompts and
saves actual PNGs. Its CLI does not report an end-to-end benchmark distribution;
we must instrument loading and fully materialized inference separately.
[Port source](https://github.com/c2p-cmd/jeveration-mlx-port).

## Local experiment to run after the text-model campaign

- Create a separate Python 3.12 environment with the port's pinned requirements;
  leave Agentbox and the benchmark environment untouched. Pin code and model
  revisions above, and store weights in ignored `models/`.
- Acquire `.bench.lock` before loading the pipeline. Start with int8, batch one,
  512×512, fixed prompts and seeds. Record load time separately from two warm-ups
  and at least three measured repeats. Force completion before stopping timers;
  include image decoding, and report PNG writing separately.
- Record memory before loading, MLX peak allocations and process footprint. Do
  not call an MLX allocator counter the entire machine's maximum RAM.
- Save images plus per-stage timings and settings. Evaluate object count, spatial
  relationships, readable text, photorealism and illustration with fixed prompts.
  Blank, non-finite or malformed output is a failed run, not a fast image.
- Compare int4 with the same prompts/seeds and retain both outputs. Quantization
  changes image codes: smaller/faster is not automatically equal quality. Published
  speed on another Mac is an expectation to test, not our scoreboard entry.

A normal chat server cannot simply emit these images: the runtime needs parallel
image-code prediction, its task heads and image decoder. Integration with Agentbox
would be a separate image-generation tool backed by this pipeline.

## Minimaton integration smoke — 2026-12-15

The user requested Jeveration for explicit **quick** image requests. Minimaton
now routes that choice to an isolated per-request MLX process, including when
ComfyUI is stopped, without the extra LLM prompt rewrite. It preserves the choice
when Mini rewrites the subject. There is no silent model fallback. The code and
setup notes are [Minimaton commit dcab733](https://github.com/KakkoiDev/minimaton/commit/dcab733).

A separate Python 3.12 environment and pinned int8 bundle were installed outside
the benchmark environment. The downloaded 6,176,403,392-byte safetensors file
matched SHA-256 `f9b9b53bd0ac0727f498eb3138f86211afd5c4f5c87ec0386617b3c9c7a65c5d`.
The download stalled partway; resuming with Xet disabled completed it. This was
a setup failure, not an inference failure.

One fresh process, under `.bench.lock`, generated a 512×512 PNG for
“a red fox sitting in fresh snow, pine trees, morning sunlight”, seed 42. Visual
inspection matched that scene. End-to-end wall time was **5.44 s**, comprising
2.48 s imports/model load and 2.53 s generation/PNG encoding, plus process overhead.
This is a busy-desktop first-process smoke, not a cold-SSD benchmark, a warm
latency distribution or a broad quality score. The author’s warm 0.5 s claim
has not been reproduced by this per-request integration.

`time -l` measured 7.79 GB peak process memory footprint and 6.84 GB maximum RSS;
MLX peak allocation was 6.76 GB. These counters overlap; do not add them or claim
they measure total-machine RAM. The process exits to release model memory.
The proposed multiple-prompt/repeat and int4 comparisons above remain unrun.

Minimaton validation: full Go suite and vet passed, quick routing tests passed
with the race detector, Python compilation passed, the real adapter emitted a
valid inspected PNG, and the installed app restarted successfully. Fake-runtime
Go tests check routing/errors/cancellation but do not measure generation quality.
