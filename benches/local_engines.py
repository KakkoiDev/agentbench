"""Local model servers other than Ollama (mlx-lm, MTPLX, oMLX, SlotStream, ds4), for the benches.

Each serves an OpenAI-compatible API on 127.0.0.1. `add_providers(models_json)` adds one pi provider
per engine to a bench's private pi config, so a bench can run `--model mlxlm/<id>` like
`--model ollama/<id>`. `serve(model)` starts the right server for one of MODELS, waits until it
answers, and returns a function that stops it; the bench queue (results/resume_queue.py) wraps a
model's benches in it, so only one big model is in memory at a time.
"""
import json, os, re, signal, subprocess, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE_SERVERS = Path(__file__).resolve().parents[1] / 'results/.queue-servers'
LOGS = ROOT / 'results' / 'engine-logs'

E = ROOT / 'engines'
OFFLINE = {'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1'}

def mlxvlm_variants(m):
    """The changes applied as an mlx-vlm model loads: fixes every Inkling build gets, then the model's own variants.
    2026-12-07: variants/apc_reserve.py (the prefix cache refused prompts from ~40k tokens on Inkling 2)."""
    fixes = ['benches/general/variants/apc_reserve.py'] if 'inkling' in Path(m['path']).name and os.environ.get('MLXVLM_APC', '1') == '1' else []
    return fixes + list(m.get('variants', []))


def mlxvlm_args(m):
    """The model's server flags, with the defaults every Inkling build gets. 2026-12-07 (results/kv-check.json): with the
    prefix cache on, mlx-vlm's default prefill step (2048) ran out of GPU memory from 16k-token prompts (Metal
    kIOGPUCommandBufferCallbackErrorOutOfMemory, HTTP 500; 1/9 recalled); --prefill-step-size 512: 9/9 at 16k/48k/96k,
    peak 17/22/24 GB, same prompt-reading speed, decode 25.4 -> 26.2 tok/s."""
    args = list(m.get('args', []))
    if 'inkling' in Path(m['path']).name and '--prefill-step-size' not in args:
        args += ['--prefill-step-size', '512']
    return args


ENGINES = {   # engine -> port, the command that serves one model, and its environment and working folder
    # mlx-lm resolves a request's "model" as a path or a Hub repo: run it from models/mlx and name the model by its folder
    'mlxlm': dict(port=8091, cwd=ROOT / 'models/mlx', cmd=lambda m: [str(ROOT / '.venv/bin/python'), '-m', 'mlx_lm', 'server', '--model',
                                                                     Path(m['path']).name, '--host', '127.0.0.1', '--port', '8091'] + m.get('args', []), env=OFFLINE),
    # MTPLX (engines/mtplx, reviewed 2026-11-20): logs off, session cache and HOME kept in engines/mtplx/state, API key even on loopback;
    # never `mtplx max`, `--fan-mode max` or `start pi`. Issue #691 strips trailing newlines from tool-call arguments (affects coding).
    'mtplx': dict(port=8092, key_file=E / 'mtplx/state/api-key',
                  cmd=lambda m: [str(E / 'mtplx/.venv/bin/mtplx'), 'serve', '--model', m['path'], '--host', '127.0.0.1', '--port', '8092',
                                 '--api-key-file', str(E / 'mtplx/state/api-key'), '--model-id', m['id'], '--depth', str(m.get('depth', 3)),
                                 '--ssd-session-cache-dir', str(E / 'mtplx/state/session-bank'), '--ssd-session-cache-max-size', '20GB',
                                 '--fan-mode', 'default'] + (['--memory-limit', m['memory']] if m.get('memory') else []),
                  env=dict(OFFLINE, HOME=str(E / 'mtplx/state'), MTPLX_REQUEST_LOG_JSONL='off', MTPLX_FLIGHT_RECORDER='off',
                           MTPLX_SSD_SESSION_CACHE_DIR=str(E / 'mtplx/state/session-bank'))),
    # oMLX 0.8.0 (engines/omlx, release wheel, reviewed): headless, base path in engines/omlx/state, run from there (not the source
    # tree, which would shadow the installed package); distributed inference stays off; never its admin-UI benchmark (uploads results).
    'omlx': dict(port=8093, cwd=E / 'omlx/state',
                 cmd=lambda m: [str(E / 'omlx/.venv/bin/omlx'), 'serve', '--headless', '--model-dir', str(ROOT / 'models/omlx'),
                                '--base-path', str(E / 'omlx/state'), '--host', '127.0.0.1', '--port', '8093', '--no-hf-cache',
                                '--max-concurrent-requests', '2', '--memory-guard', 'balanced'],
                 env=OFFLINE),
    # SlotStream 0.2.30 (engines/slotstream-release, checksum and attestation verified): binds 127.0.0.1 only; --model means no
    # download and no hash check; writes logs under ~/.slotstream. Never install.sh or `launch pi`.
    'slotstream': dict(port=8094, cmd=lambda m: [str(E / 'slotstream-release/bin/slotstream'), 'serve', '--model', m['path'],
                                                 '--port', '8094']),   # auto plan: --memory-gb 26 hit insufficient_memory
    # ds4 (engines/ds4, built from source, reviewed): SSD streaming for models far larger than RAM; binds 127.0.0.1.
    # llama.cpp built from master (~/Code/llama.cpp-dflash2/src, 56354d9 2026-12-06, Metal; reviewed build, no network: built
    # without curl). 2026-12-07 (owner: apply the DFlash2 drafter technique to Inkling 2): PR #33073 (merged 2026-11-26) runs
    # incoai/Inkling-2-Mini-DFlash2 as --spec-type draft-dflash2; also has n-gram (prompt-lookup) drafting, which mlx-vlm lacks.
    # Serves the same GGUF files Ollama has (models/gguf/ links into ~/models/ollama/blobs). benches/general/dflash2_check.py
    # bin: a model that needs another build (Majorana-1: Syzygy's llama.cpp-mach fork, ~/Code/llama.cpp-mach, Metal, no curl)
    'llamacpp': dict(port=8099, cmd=lambda m: [m.get('bin') or str(Path.home() / 'Code/llama.cpp-dflash2/src/build/bin/llama-server'), '-m', m['path'],
                                               '-c', str(m.get('ctx', 131072)), '-ngl', '99', '-fa', 'on', '--jinja', '-np', '1',
                                               '--host', '127.0.0.1', '--port', '8099'] + m.get('args', [])),
    'ds4': dict(port=8095, cwd=E / 'ds4', cmd=lambda m: [str(E / 'ds4/ds4-server'), '-m', m['path'], '--ssd-streaming', '--ctx', str(m.get('ctx', 16384)),
                                          '--ssd-streaming-cache-experts', m.get('cache', '14GB'), '--host', '127.0.0.1', '--port', '8095'],
                # GLM's default memory reserve is a flat 32 GiB (sized for 128 GB+ hosts), so on 32 GB its guard budget is 0:
                # reserve 8 GiB for macOS and the benches instead (GLM-5.3-Flash with SSD streaming needs about 5.3 GiB)
                env={'DS4_GLM_MEMORY_GUARD_RESERVE_GB': '8'}),
    # mlx-vlm 0.8.2 from the Neywa-Labs fork (~/Code/mlx-vlm-inkling, its own venv; Inkling 2 code and server reviewed 2026-12-04:
    # no network or shell use outside the multi-machine cluster features, which are not loaded here). Serves the MLX 3-bit Inkling
    # (VisualInference/Inkling-2-Mini-MLX-3bit). Run from models/mlx and name the model by its folder, as mlx-lm. Its default
    # output cap is 2048 tokens when a request names none (pi names none), so 131072 like the Ollama builds' window (2026-12-04).
    # A model with 'variants' runs through benches/general/serve_variant.py: the change is applied as the model loads.
    # 'python': another venv (2026-12-07: .venv-mlxmain, MLX built from main for the M6 int8 path, benches/general/mlx_main.py)
    'mlxvlm': dict(port=8098, cwd=ROOT / 'models/mlx', cmd=lambda m: [m.get('python') or str(Path.home() / 'Code/mlx-vlm-inkling/.venv/bin/python')]
                   + ([str(ROOT / 'benches/general/serve_variant.py'), *[x for v in mlxvlm_variants(m) for x in ('--variant', str(ROOT / v))], '--']
                      if mlxvlm_variants(m) else ['-m', 'mlx_vlm.server'])
                   + ['--model', Path(m['path']).name, '--host', '127.0.0.1', '--port', '8098',
                      '--max-tokens', str(m.get('ctx', 131072)), '--max-kv-size', str(m.get('ctx', 131072))] + mlxvlm_args(m),
                   # prefix caching (2026-12-05): off by default in mlx-vlm, so every agent turn re-read the whole conversation
                   # (cached_tokens=0; Ollama reused ~17k tokens a task). on by default since 2026-12-06 (results/apc-check.json: same answers, prefill 79.5 s -> 17.7 s), in memory, no disk tier; MLXVLM_APC=0 turns it off
                   env=dict(OFFLINE, **({'APC_ENABLED': '1', 'APC_DISK_ENABLED': '0'} if os.environ.get('MLXVLM_APC', '1') == '1' else {}))),
    # Inkling 2 Mini with its experts streamed from the SSD (benches/expert-stream/serve.py, the mlx-lm Inkling 2 port's venv).
    'stream': dict(port=8097, cmd=lambda m: [str(Path.home() / 'Code/mlx-lm-inkling2/.venv/bin/python'),
                                             str(ROOT / 'benches/expert-stream/serve.py'), '--port', '8097',
                                             '--model-id', m['id']] + m['args'], env=OFFLINE),
}

M = ROOT / 'models'
# model id (as benches name it: <engine>/<id>) -> where its files are, whether it reasons, engine-specific settings
MODELS = {
    # 2026-11-29: its agentic run hit a Metal out-of-memory (17 GB of weights plus mlx-lm's prompt cache of several
    # conversations), after which the server answered every request 404. Keep only the current conversation's cache.
    # 2026-12-04: the 3-bit Inkling on MLX (13.5 GB; experts 3-bit GPTQ-style, attention/embeddings/vision 8-bit), to compare
    # with the Ollama builds (IQ3_S GGUF reads prompts ~5x slower than MLX on the M6). Window 131072 like them.
    'mlxvlm/inkling-2-mini-mlx-3bit': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit'), reasoning=True, ctx=131072),
    # 2026-12-07 (owner: "download all"): other builds of the same model, to compare with the 3-bit on memory, speed and
    # the hard benches (is agentic-v5's 5/15 vs the 4-bit's 7/15 the 3-bit rounding?). VisualInference's 4-bit (GPTQ
    # experts 4-bit, 16.5 GB) and hermitdave's RCO 3.5 bits per weight (13.4 GB, KL 0.052 vs the original).
    'mlxvlm/inkling-2-mini-mlx-4bit': dict(path=str(M / 'mlx/inkling-2-mini-mlx-4bit'), reasoning=True, ctx=131072),
    'mlxvlm/inkling-2-mini-mlx-rco-3.5bpw': dict(path=str(M / 'mlx/inkling-2-mini-mlx-rco-3.5bpw'), reasoning=True, ctx=131072),
    # 2026-12-07: our own build with VisualInference's scripts (benches/general/build_q3mix.py): experts GPTQ 3-bit g64
    # except layers 20-23 at 4-bit (the original's MXFP8 experts), dense parts 8-bit, own coding calibration; ~14.0 GB.
    'mlxvlm/inkling-2-mini-mlx-q3mix': dict(path=str(M / 'mlx/inkling-2-mini-mlx-q3mix'), reasoning=True, ctx=131072),
    # its changed versions (benches/general/variants), each a model id of its own so runs and results stay apart (a link to the
    # same weights: mlx-vlm takes a request's model id as the folder to load); the
    # strength comes from the environment the queue sets (NOWAIT_BIAS, STEER_ALPHA)
    'mlxvlm/inkling-2-mini-mlx-3bit-nowait': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-nowait'), reasoning=True, ctx=131072,
                                                  variants=['benches/general/variants/nowait.py']),
    # 2026-12-06 (owner: "smoke smaller kv cache"): the same weights with a quantized KV cache (mlx-vlm --kv-bits).
    # Inkling 2's attention reads k.shape, and mlx-vlm 0.8.2's quantized caches return packed tuples (500 on every request,
    # results/kv-check-kvquant-failed.json): variants/kvq_inkling.py makes them return the dequantized prefix (kept
    # quantized). Worth ~1-1.5 GB at 96k (4 of 24 layers keep a full cache); owner 2026-12-07: "still a win".
    'mlxvlm/inkling-2-mini-mlx-3bit-kv8': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-kv8'), reasoning=True, ctx=131072,
                                               variants=['benches/general/variants/kvq_inkling.py'],
                                               args=['--kv-bits', '8', '--kv-quant-scheme', 'uniform']),
    'mlxvlm/inkling-2-mini-mlx-3bit-kv4': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-kv4'), reasoning=True, ctx=131072,
                                               variants=['benches/general/variants/kvq_inkling.py'],
                                               args=['--kv-bits', '4', '--kv-quant-scheme', 'uniform']),
    'mlxvlm/inkling-2-mini-mlx-3bit-kvtq35': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-kvtq35'), reasoning=True, ctx=131072,
                                               variants=['benches/general/variants/kvq_inkling.py'],
                                                  args=['--kv-bits', '3.5', '--kv-quant-scheme', 'turboquant']),
    # 2026-12-06: memory. -cap2g: MLX's buffer cache capped at 2 GB (benches/general/variants/cache_limit.py); -pf512:
    # prompts read 512 tokens at a time (default 2048: less scratch, maybe slower); -lean: both. benches/general/kv_check.py
    'mlxvlm/inkling-2-mini-mlx-3bit-cap2g': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-cap2g'), reasoning=True, ctx=131072,
                                                 variants=['benches/general/variants/cache_limit.py']),
    'mlxvlm/inkling-2-mini-mlx-3bit-pf512': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-pf512'), reasoning=True, ctx=131072,
                                                 args=['--prefill-step-size', '512']),
    'mlxvlm/inkling-2-mini-mlx-3bit-lean': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-lean'), reasoning=True, ctx=131072,
                                                variants=['benches/general/variants/cache_limit.py'], args=['--prefill-step-size', '512']),
    # 2026-12-07: the retrained DSpark drafter (intuit/Inkling-2-Mini-dspark, same format; accept 4.36 vs 3.81 reported).
    # Bundled drafter results (results/spec-check.json): block 5 best (writing 30.5 -> 32.9 tok/s, a long-prompt rewrite
    # 25.9 -> 39.1, the real task 42 -> 31 s).
    'mlxvlm/inkling-2-mini-mlx-3bit-idspark4': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-idspark4'), reasoning=True, ctx=131072,
                                                    args=['--draft-model', str(M / 'drafters/inkling-2-mini-dspark-intuit'), '--draft-kind', 'dflash', '--draft-block-size', '4']),
    'mlxvlm/inkling-2-mini-mlx-3bit-idspark5': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-idspark5'), reasoning=True, ctx=131072,
                                                    args=['--draft-model', str(M / 'drafters/inkling-2-mini-dspark-intuit'), '--draft-kind', 'dflash', '--draft-block-size', '5']),
    # 2026-12-07: the same model on MLX built from main (int8 NAX path for 8-bit quantized matmuls on the M6, #4802; the
    # 3-bit expert kernel is not covered), in a clone of the venv: benches/general/mlx_main.py
    'mlxvlm/inkling-2-mini-mlx-3bit-mlxmain': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-mlxmain'), reasoning=True, ctx=131072,
                                                   python=str(Path.home() / 'Code/mlx-vlm-inkling/.venv-mlxmain/bin/python')),
    # 2026-12-06: speculative decoding with the DSpark drafter bundled in the same folder (mtp.safetensors, 0.64 GB; mlx-vlm
    # drafters/inkling2_dspark, run as dflash), N tokens drafted a round; benches/general/spec_check.py
    'mlxvlm/inkling-2-mini-mlx-3bit-dspark4': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-dspark4'), reasoning=True, ctx=131072,
                                                   args=['--draft-model', 'inkling-2-mini-mlx-3bit', '--draft-kind', 'dflash', '--draft-block-size', '4']),
    'mlxvlm/inkling-2-mini-mlx-3bit-dspark5': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-dspark5'), reasoning=True, ctx=131072,
                                                   args=['--draft-model', 'inkling-2-mini-mlx-3bit', '--draft-kind', 'dflash', '--draft-block-size', '5']),
    'mlxvlm/inkling-2-mini-mlx-3bit-dspark8': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-dspark8'), reasoning=True, ctx=131072,
                                                   args=['--draft-model', 'inkling-2-mini-mlx-3bit', '--draft-kind', 'dflash', '--draft-block-size', '8']),
    # 2026-12-07 (owner: "test all the thinking fixes"): Chris0105's AntiLoop v3 LoRA (attention-only, r=32, trained on the
    # official model against reasoning and tool-call loops) added beside the 3-bit's attention (variants/lora_attn.py)
    'mlxvlm/inkling-2-mini-mlx-3bit-antiloop': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-antiloop'), reasoning=True, ctx=131072,
                                                    variants=['benches/general/variants/lora_attn.py']),
    'mlxvlm/inkling-2-mini-mlx-3bit-steer': dict(path=str(M / 'mlx/inkling-2-mini-mlx-3bit-steer'), reasoning=True, ctx=131072,
                                                 variants=['benches/general/variants/steer.py']),
    # 2026-12-04: Qwen4 35B-A3B (mlx-community 4-bit, text only) with its 11.5 GB n-gram table read from disk (mlx-vlm's
    # ple_storage; folder from benches/general/qwen4_external_ple.py): ~19.8 GB on the GPU, so a 64k window to stay in 32 GB
    'mlxvlm/qwen4-35b-a3b-4bit-text-ple': dict(path=str(M / 'mlx/qwen4-35b-a3b-4bit-text-ple'), reasoning=True, ctx=65536,
                                               variants=['benches/general/variants/qwen4_ple.py']),
    # 2026-12-04: mlx-community's 3-bit text build (24.3 GB), both ways: the whole model in memory (~26 GB with the
    # cache: mini paused, little else running), and with its n-gram table (~9 GB at 3-bit) on disk (~17 GB)
    'mlxvlm/qwen4-35b-a3b-3bit-text': dict(path=str(M / 'mlx/qwen4-35b-a3b-3bit-text'), reasoning=True, ctx=65536,
                                           variants=['benches/general/variants/qwen4_ple.py']),   # its name and table fixes
    'mlxvlm/qwen4-35b-a3b-3bit-text-ple': dict(path=str(M / 'mlx/qwen4-35b-a3b-3bit-text-ple'), reasoning=True, ctx=65536,
                                               variants=['benches/general/variants/qwen4_ple.py']),
    'mlxlm/nanbeige4.3-33b-4bit': dict(path=str(M / 'mlx/nanbeige4.3-33b-4bit'), reasoning=True,
                                       args=['--prompt-cache-size', '1', '--prompt-cache-bytes', str(4 << 30)]),
    'mtplx/qwen3.8-27b-bare': dict(path=str(M / 'mtplx/qwen3.8-27b-bare-speed'), reasoning=True, depth=3),
    'mtplx/qwen3.8-27b-optimized': dict(path=str(M / 'mtplx/qwen3.8-27b-optimized-speed'), reasoning=True, depth=3, memory='23G'),
    'mtplx/bonsai-2-27b': dict(path=str(M / 'mtplx/bonsai-2-27b-optimized-speed'), reasoning=True, depth=1),
    'omlx/qwen3.8-27b-oq3h-mtp': dict(path=str(M / 'omlx/qwen3.8-27b-oq3h-mtp'), reasoning=True),
    'slotstream/qwen3.8-flash-next:4bit': dict(path=str(M / 'qwen3.8-flash-next-mlx-4bit'), reasoning=True),
    # with the default 14GB expert cache GLM's 8.2 GiB of static weights stayed pageable (ds4 locks them only if static + experts +
    # prefill reserve fit ~7/8 of the working set): every token re-read them from the SSD, 0.05 tok/s (smoke test 2026-11-22)
    # 2026-12-07: the Ollama iq3 build (ISTA-DASLab GSQ-RCO IQ3_S) under llama.cpp: plain, with the DFlash2 drafter
    # (block 8 = 7 drafted tokens, as its card was measured), and with n-gram prompt-lookup drafting
    # 2026-12-07 (owner: Flint is the star model; "first we run all the improvement tests to make sure the model is as
    # fast, accurate and low on memory as we can get it"): the same UD-Q3_K_XL file as Ollama's flint-1.1 tag, under
    # llama.cpp master: plain, n-gram prompt-lookup drafting (no Flint drafter exists, no MTP head), KV cache at 8 bits
    'llamacpp/flint-1.1-q3': dict(path=str(M / 'gguf/flint-1.1-ud-q3_k_xl.gguf'), reasoning=True),
    'llamacpp/flint-1.1-q3-ngram': dict(path=str(M / 'gguf/flint-1.1-ud-q3_k_xl.gguf'), reasoning=True, args=['--spec-type', 'ngram-mod']),
    'llamacpp/flint-1.1-q3-kvq8': dict(path=str(M / 'gguf/flint-1.1-ud-q3_k_xl.gguf'), reasoning=True, args=['-ctk', 'q8_0', '-ctv', 'q8_0']),
    # 2026-12-08 (owner: "test it on a promising 8 billion params model"; "twil and zaya1"): two 8B thinking models for the
    # think-less training bench, on the local llama.cpp master (ZAYA1's architecture landed upstream on 2026-11-18; no
    # Ollama support). TwIL-8B (webAI, Granite 4.2 8B base): the "balanced" variant, trained for shorter reasoning; its
    # template takes enable_thinking and reasoning_effort. ZAYA1-8B (Zyphra) waits: the only GGUF (1bit-MONSTER's) uses a
    # fork's architecture name ('zaya') that upstream llama.cpp ('zaya1') does not load. -np 4 -kvu: four requests at
    # once for the smoke's parallel-work test, sharing one 64k cache (131k x 4 slots ran Metal out of memory).
    'llamacpp/twil-8b': dict(path=str(M / 'gguf/twil-8b-q4_k_m-balanced.gguf'), reasoning=True, ctx=65536, args=['-np', '4', '-kvu']),
    # the same weights at 4.1 GB (mradermacher's imatrix IQ3_M, from the balanced safetensors): decoding one request reads
    # every weight, and the M6 does ~146 GB/s, so a smaller file writes faster (owner 2026-12-08: "27 tok/s only? i hoped for 60")
    'llamacpp/twil-8b-iq3m': dict(path=str(M / 'gguf/twil-8b-i1-iq3_m.gguf'), reasoning=True, ctx=65536, args=['-np', '4', '-kvu']),
    # Majorana-1 (2026-12-11, owner: "download now, smoke it"): Inkling-2-Mini at 1.716 bits/weight, 5.71 GB, runs only on
    # SyzygyResearch/llama.cpp-mach (78a537e, Metal: 7 of its 12 ops on the GPU, the rest on the CPU). Sample at 1.0 (its README).
    # Metal build with the trellis kernels (llama.cpp-mach branch metal-trellis, 2026-12-11): all weights on the GPU.
    # Flash attention off: the fork's Metal flash attention does not take this model's attention (CPU fallback, 97 graph
    # splits); off, the whole graph is one GPU split. 36k context: the check's recall test needs 32k; the KV cache costs
    # ~196 KB a token (128k would need ~26 GB).
    'llamacpp/majorana-1': dict(path=str(Path.home() / 'models/majorana-1/Majorana-1.gguf'), reasoning=True, ctx=36864,
                                bin=str(Path.home() / 'Code/llama.cpp-mach/build/bin/llama-server'), args=['--temp', '1.0', '-fa', 'off']),
    # the same file on the fork's Vulkan build through MoltenVK (2026-12-11, owner: "try vulkan build first"): all 11 MACH1
    # ops on the GPU (op tests pass); Metal had 7. Built with nix's vulkan-headers, spirv-headers and shaderc (glslc)
    'llamacpp/majorana-1-vulkan': dict(path=str(Path.home() / 'models/majorana-1/Majorana-1.gguf'), reasoning=True,
                                       bin=str(Path.home() / 'Code/llama.cpp-mach/build-vulkan/bin/llama-server'), args=['--temp', '1.0'],
                                       env={'VK_ICD_FILENAMES': '/opt/homebrew/etc/vulkan/icd.d/MoltenVK_icd.json'}),
    'llamacpp/inkling-2-mini-iq3': dict(path=str(M / 'gguf/inkling-2-mini-gsq-rco-iq3_s.gguf'), reasoning=True),
    'llamacpp/inkling-2-mini-iq3-dflash2': dict(path=str(M / 'gguf/inkling-2-mini-gsq-rco-iq3_s.gguf'), reasoning=True,
                                                args=['--spec-type', 'draft-dflash2', '-md', str(M / 'drafters/inkling-2-mini-dflash2-gguf/Inkling-2-Mini-DFlash2-Draft-Q8_0.gguf'), '-ngld', '99']),
    # Swift Inkling 2 Mini (ukisai, retrained for fewer thinking tokens; the drafter was trained on the original)
    'llamacpp/swift-inkling-2-mini-iq3': dict(path=str(M / 'gguf/swift-inkling-2-mini-gsq-rco-iq3_s.gguf'), reasoning=True),
    'llamacpp/swift-inkling-2-mini-iq3-dflash2': dict(path=str(M / 'gguf/swift-inkling-2-mini-gsq-rco-iq3_s.gguf'), reasoning=True,
                                                      args=['--spec-type', 'draft-dflash2', '-md', str(M / 'drafters/inkling-2-mini-dflash2-gguf/Inkling-2-Mini-DFlash2-Draft-Q8_0.gguf'), '-ngld', '99']),
    # 2026-12-08 (owner: "make sure all our models are smoked and go through hardening"): the other Inkling retrains on
    # llama.cpp too (their Ollama files), where every think-proxy technique works
    'llamacpp/prime-inkling-2-mini-iq3': dict(path=str(M / 'gguf/prime-inkling-2-mini-gsq-rco-iq3_s.gguf'), reasoning=True),
    'llamacpp/caveling-2-mini-iq3': dict(path=str(M / 'gguf/caveling-2-mini-gsq-rco-iq3_s.gguf'), reasoning=True),
    # LFM2.5-8B-A1B (Liquid AI, 8.3B total / 1.5B active MoE, reasoning; owner 2026-12-08 "download now the liquid model"):
    # Liquid's own Q4_K_M; card sampling temperature 0.2
    'llamacpp/lfm2.5-8b-a1b': dict(path=str(M / 'gguf/lfm2.5-8b-a1b-q4_k_m.gguf'), reasoning=True, ctx=131072, args=['-np', '4', '-kvu']),
    # 2026-12-09 (owner: "optimize it as much as possible"): the card's temperature as the server's default; pi sends no
    # sampling, so the plain entry runs agents at llama.cpp's 0.8
    'llamacpp/lfm2.5-8b-a1b-t02': dict(path=str(M / 'gguf/lfm2.5-8b-a1b-q4_k_m.gguf'), reasoning=True, ctx=131072,
                                       args=['-np', '4', '-kvu', '--temp', '0.2']),
    'llamacpp/inkling-2-mini-iq3-ngram': dict(path=str(M / 'gguf/inkling-2-mini-gsq-rco-iq3_s.gguf'), reasoning=True, args=['--spec-type', 'ngram-mod']),
    'ds4/glm-5.3-flash-q2': dict(path=str(M / 'ds4/GLM-5.3-Flash-Q2.gguf'), reasoning=True, cache='6GB'),
    'ds4/qwen3.8-flash-next-q2': dict(path=str(M / 'ds4/Qwen3.8-Flash-Next-Q2.gguf'), reasoning=True),
    'ds4/deepseek-v4.1-flash-q2': dict(path=str(M / 'ds4/DeepSeek-V4.1-Flash-1017-IQ2_XXS-Q2_K-imatrix.gguf'), reasoning=True, ctx=8192, cache='300'),   # at ctx 16384 / 12GB it needed 25.17 GiB vs a 24.96 GiB budget
    # streamed Inkling: exact (same answers as in memory) and lossy (substitute missing experts with cached ones)
    'stream/inkling-s32': dict(path=str(Path.home() / 'Models/ollama/manifests-v2/ollama.com/library/inkling-2-mini/26b-a5b-nvfp4'), reasoning=True,
                               args=['--slots', '32', '--loop-weighted', '--policy', 'lfu', '--prefetch']),
    # 2026-11-28: prompt chunks through full-layer buffers with read-ahead (prefill 27 -> 425 tok/s at 32 slots, exact)
    'stream/inkling-s32-p2': dict(path=str(Path.home() / 'Models/ollama/manifests-v2/ollama.com/library/inkling-2-mini/26b-a5b-nvfp4'), reasoning=True,
                                  args=['--slots', '32', '--loop-weighted', '--policy', 'lfu', '--prefetch', '--prefill-scratch', '2']),
    'stream/inkling-s32-sub': dict(path=str(Path.home() / 'Models/ollama/manifests-v2/ollama.com/library/inkling-2-mini/26b-a5b-nvfp4'), reasoning=True,
                                   args=['--slots', '32', '--loop-weighted', '--policy', 'lfu', '--prefetch',
                                         '--lossy', 'sub', '--sub-alpha', '0.8']),
    # the lossy setup picked by benches/expert-stream/choose_lossy.py (fastest at 16 slots with >= 95% agreement)
    'stream/inkling-lossy': dict(path=str(Path.home() / 'Models/ollama/manifests-v2/ollama.com/library/inkling-2-mini/26b-a5b-nvfp4'), reasoning=True,
                                 args=(json.loads((ROOT / 'results/expert-stream-lossy-choice.json').read_text())['args']
                                       if (ROOT / 'results/expert-stream-lossy-choice.json').exists() else ['--slots', '16'])),
}
# Explicit TurboQuant campaign aliases; never replace the normal models or installed server.
_tq = json.loads((ROOT / 'variants/turboquant/flint-liquid.json').read_text())
for _model in _tq['models'].values():
    for _setting, _base_cache in _tq['settings'].items():
        _cache = _model.get('cache_overrides', {}).get(_setting, _base_cache)
        MODELS[f"llamacpp/{_model['id']}-{_setting}"] = dict(
            path=str(ROOT / _model['file']), bin=str(ROOT / _tq['server']),
            ctx=_tq['context'], reasoning=_model['reasoning'], env=_tq['env'],
            args=['-ctk', _cache['k'], '-ctv', _cache['v'], '--temp', str(_tq['temperature']),
                  '--seed', str(_tq['seed']), '-b', '512', '-ub', '128', '--log-verbosity', '4'])

for _k, _m in MODELS.items():
    _m['id'] = _k.split('/', 1)[1]


def api_key(engine):
    f = ENGINES[engine].get('key_file')
    if not f:
        return 'local'
    f = Path(f)
    if not f.exists():
        import secrets
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(secrets.token_urlsafe(24))
        f.chmod(0o600)
    return f.read_text().strip()


def window(engine, i):
    """pi's contextWindow where the server has a hard limit (ds4's --ctx), so pi compacts before the server refuses;
    the other engines have none, and stay as their earlier benches ran."""
    if engine in ('mlxvlm', 'llamacpp'):   # served with a 131072 cache (as the Ollama Inklings): pi compacts at the same point
        return {'contextWindow': MODELS[f'{engine}/{i}'].get('ctx', 131072)}
    return {'contextWindow': MODELS[f'{engine}/{i}'].get('ctx', 16384)} if engine == 'ds4' else {}


# 2026-12-04: Inkling's chat template thinks at effort 0.9 unless the request says otherwise, and pi sends nothing for
# "thinking off" by default, so the MLX 3-bit reasoned where mini (thinking off) wants none. With supportsReasoningEffort and
# a level map whose "off" is "none", pi sends reasoning_effort "none" when thinking is off (and the level's name when on);
# mlx-vlm turns thinking off and the template sets effort 0.0. Ollama does the same for its builds from think: false.
EFFORT_LEVELS = {'off': 'none', 'minimal': 'minimal', 'low': 'low', 'medium': 'medium', 'high': 'high', 'xhigh': 'xhigh'}


def effort_compat(engine):
    return {'supportsReasoningEffort': True} if engine in ('mlxvlm', 'llamacpp') else {}


def effort_levels(engine, i):
    return {'thinkingLevelMap': EFFORT_LEVELS} if engine in ('mlxvlm', 'llamacpp') and MODELS[f'{engine}/{i}'].get('reasoning') else {}


def add_providers(models_json):
    """Add a pi provider for each local engine to this pi config (a bench's private copy)."""
    p = Path(models_json)
    cfg = json.loads(p.read_text()) if p.exists() else {'providers': {}}
    for engine, e in ENGINES.items():
        ids = [k.split('/', 1)[1] for k in MODELS if k.startswith(engine + '/')]
        if not ids:
            continue
        # 2026-12-09: ENGINE_URL_<ENGINE> (e.g. ENGINE_URL_LLAMACPP) points pi at a think-proxy in front of the server
        # (benches/engine_agent.py --profile): the model's harness fixes, such as LFM's forced tool calls
        url = os.environ.get('ENGINE_URL_' + re.sub(r'\W', '_', engine).upper()) or f"http://127.0.0.1:{e['port']}/v1"
        cfg['providers'][engine] = {'api': 'openai-completions', 'apiKey': api_key(engine), 'baseUrl': url,
                                    'compat': dict({'supportsStore': False, 'supportsStrictMode': False}, **effort_compat(engine)),
                                    'models': [dict({'id': i, 'reasoning': MODELS[f'{engine}/{i}'].get('reasoning', False)}, **window(engine, i),
                                                    **effort_levels(engine, i)) for i in ids]}
    # DeepSeek's hosted model through the loopback proxy (benches/deepseek_proxy.py, which holds the key). `flash` follows pi's own
    # --thinking (off, high, max: thinkingFormat deepseek), so a run's meta.json records the real setting (2026-11-25); the fixed
    # aliases flash-max / flash-high / flash-off set the effort in the proxy and ignore pi's (the first runs, r1 to r3)
    cfg['providers']['deepseek'] = {'api': 'openai-completions', 'apiKey': 'proxy', 'baseUrl': 'http://127.0.0.1:8096/v1',
                                    'compat': {'supportsStore': False, 'supportsStrictMode': False, 'thinkingFormat': 'deepseek',
                                               'supportsReasoningEffort': True, 'requiresReasoningContentOnAssistantMessages': True},
                                    'models': [{'id': 'flash', 'reasoning': True, 'contextWindow': 1000000, 'maxTokens': 131072,
                                                'thinkingLevelMap': {'minimal': None, 'low': None, 'medium': None, 'high': 'high', 'xhigh': None, 'max': 'max'}}]
                                              + [{'id': i, 'reasoning': False, 'contextWindow': 1000000, 'maxTokens': 131072}
                                                 for i in ('flash-max', 'flash-high', 'flash-off')]}
    tmp = p.with_name(f'.{p.name}.{os.getpid()}.tmp')   # parallel bench processes read it: never half-written
    tmp.write_text(json.dumps(cfg, indent=2))
    tmp.replace(p)


def answering(port, engine=None):
    headers = {'Authorization': 'Bearer ' + api_key(engine)} if engine else {}
    try:
        urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}/v1/models', headers=headers), timeout=3).read()
        return True
    except urllib.error.HTTPError:
        return True   # it answers, even if this path needs something else
    except Exception:
        return False


def serve(model, timeout=900):
    """Start the server for `model` (e.g. 'mlxlm/nanbeige4.3-33b-4bit'); return a stop function."""
    engine = model.split('/', 1)[0]
    e, m = ENGINES[engine], MODELS[model]
    if answering(e['port'], engine):
        raise RuntimeError(f"port {e['port']} is already in use; stop that server first")
    LOGS.mkdir(parents=True, exist_ok=True)
    log = open(LOGS / f"{model.replace('/', '-')}.log", 'a')
    cwd = Path(e.get('cwd') or ROOT)
    cwd.mkdir(parents=True, exist_ok=True)
    if engine == 'mtplx':
        api_key(engine)   # the key file must exist before the server reads it
    if engine == 'omlx':   # MTP on for its model (oMLX turns it off by default)
        (cwd / 'model_settings.json').write_text(json.dumps({'version': 2, 'models': {m['id']: {
            'mtp_enabled': True, 'max_context_window': 65536, 'is_pinned': True, 'is_default': True}}}))
    proc = subprocess.Popen(e['cmd'](m), cwd=cwd, env=dict(os.environ, **e.get('env', {}), **m.get('env', {})),
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    # 2026-12-09: a server started for a queued run is noted, so bench_queue.py stop stops it too (its own session kept
    # it out of the run's process group: stopping #64 left Inkling's llama-server holding 16 GB)
    mark = QUEUE_SERVERS / str(proc.pid) if os.environ.get('BENCH_QUEUE_ENTRY') else None
    if mark:
        QUEUE_SERVERS.mkdir(parents=True, exist_ok=True)
        mark.write_text(model)

    def stop():
        if mark:
            mark.unlink(missing_ok=True)
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=30)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    t0 = time.time()
    while not answering(e['port'], engine):
        if proc.poll() is not None:
            raise RuntimeError(f'{model}: server exited with {proc.returncode}; see {log.name}')
        if time.time() - t0 > timeout:
            stop()
            raise RuntimeError(f'{model}: server did not answer within {timeout}s')
        time.sleep(3)
    while engine == 'llamacpp':   # 2026-12-08: llama.cpp lists its model before it has loaded it (503 "Loading model")
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{e['port']}/health", timeout=3).read()
            break
        except Exception:
            if proc.poll() is not None:
                raise RuntimeError(f'{model}: server exited with {proc.returncode}; see {log.name}')
            if time.time() - t0 > timeout:
                stop()
                raise RuntimeError(f'{model}: model not loaded within {timeout}s')
            time.sleep(2)
    return stop
