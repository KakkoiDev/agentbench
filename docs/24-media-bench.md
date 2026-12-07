# Media bench (media-v1): pictures and music to a brief

`benches/media-v1` (2026-11-30) asks a model to make pictures and music with ComfyUI on this Mac, through a small tool
(`comfy.py`), and grades the files: exact things by measurement (names, sizes, length, sound, tempo, seeds in the PNG
metadata) and what a picture shows by yes/no questions to a fixed local vision judge (qwen3-vl 8B instruct,
temperature 0). The same ComfyUI serves DropBox's @image and @music.

## First results (tool 1.0/1.1, Stable Diffusion 1.5 + ACE-Step v1)

| Model | Pictures (4 tasks) | Music (2 tasks) | Total |
|---|---|---|---|
| Inkling 2 Mini (MLX nvfp4, thinking high, agentbox) | 31/31 | 8/11 | 39/42 |
| DeepSeek V4.1 Flash | held: runs on the stricter version (below) | | |

Music lost points on tempo (asked 120 and 80 BPM, measured 65 and 199) and a half-silent 8-second track. The tempo
measure is right on clean click tracks (within 0.5 BPM at 80-140); whether ACE-Step v1 can hold a tempo from a tag
("120 bpm") is being measured separately.

## What the first version missed (fixed in the next one)

A perfect picture score did not mean a good result. The three "same blue mug on a plain white background" shots all
passed, yet none had a white background and they were three different mugs. The grader asked whether a mug was there
and blue, not whether the brief was met. The next version adds:

- **flaw checks**: "does the mug have exactly one handle", "is anything distorted or duplicated", "is there exactly one
  lighthouse";
- **every detail of the brief**: background colour, no text, no people;
- **consistency**: two-picture questions ("is this the same mug in both pictures?");
- **editing**: start from a picture and ask for an instruction edit ("make it night, lights on in the windows", "make
  the car red, nothing else changes"), judged on the change and on the scene staying the same. With Stable Diffusion
  1.5 img2img such edits barely show, so a model with only SD 1.5 cannot score full marks, as it should not.

## Running media models on Apple Silicon: fp8 does not compute

Metal (Apple's GPU API, used by PyTorch's MPS backend that ComfyUI runs on) has no 8-bit float type
(`Float8_e4m3fn`). fp8 checkpoints, common for FLUX and video models and their text encoders, either fail on a Mac or
are converted on load, which saves disk but not time or memory. NVFP4 needs NVIDIA Blackwell. On this Mac prefer
**bf16/fp16 safetensors**, **int8/GGUF** builds that ComfyUI or a custom node can run, or **MLX** ports. M1-M3 chips
lack fast bf16 too: ComfyUI's `--fp16-unet --fp16-vae` helps there. (Sources: research of 2026-11-30, to be checked
on this machine with FLUX.2 klein 4B fp8 vs bf16.)

## Memory: a local model and ComfyUI do not fit together in 32 GB

Inkling (22 GB) plus ACE-Step swapped the Mac to 58 GB of swap and slowed a song from ~4 s to 60-120 s per step.
Tool 1.1 unloads Ollama's models while ComfyUI works (they reload on the next request), and counts only ComfyUI's
working time against its limit. Two jobs that each unload the other's model (a bench using Inkling and a separate
ComfyUI test) thrash: run them one after the other.
