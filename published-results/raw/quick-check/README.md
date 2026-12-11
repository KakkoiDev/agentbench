# Quick check: every new model, ~15 minutes (benches/quick_check.py)

Smarts: 12 auto-graded questions (math 3, logic 2, code run against tests 3, tool call, exact JSON, Japanese, French). Works: stage 1, two short answers within 2 min each and two requests at once (- = checked before the gate existed). Recall: a fact found in ~4k / ~32k / ~32k tokens. Parallel: total writing tok/s with 1, 2, 4 requests at once (q = queued: above the server's slots). Agent: agentic-v1 bugfix-inventory, 10 min. Memory: the server process, GB. Generated: do not edit.

| Model | Works | Smarts | Recall | Agent | Idle GB | Peak GB | Read 4k tok/s | Read 32k tok/s | Read ~96k tok/s | Write tok/s | Parallel tok/s (1/2/4) | Median answer s | Answer tokens | Checked |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| flint-1.1:40b-ud-q3_k_xl@think-off | - | 12/12 | 3/3 | yes | 21.95 | 23.66 | 638 | 511 | - | 59.7 | - | 1.96 | 372 | 2026-12-08 10:07 |
| flint-1.1:40b-ud-q3_k_xl | - | 12/12 | 3/3 | yes | 22.05 | 23.85 | 628 | 521 | 323 | 58.4 | - | 17.55 | 253 | 2026-12-08 11:02 |
| llamacpp/flint-1.1-q3 | - | 12/12 | 3/3 | yes | 20.94 | 21.63 | 1040 | 790 | - | 58.4 | skip / skip / skip (0/0 right) | 3.13 | 393 | 2026-12-09 15:38 |
| llamacpp/flint-1.1-q3-ngram | - | 12/12 | 3/3 | yes | 22.06 | 24.03 | 1087 | 809 | 408 (recall missed) | 57.3 | - | 3.25 | 462 | 2026-12-08 05:47 |
| llamacpp/flint-1.1-q3-kvq8 | - | 12/12 | 3/3 | yes | 20.29 | 22.28 | 1020 | 782 | 404 | 55.9 | - | 6.31 | 420 | 2026-12-08 05:54 |
| mlxvlm/inkling-2-mini-mlx-3bit-steer | yes | 12/12 | 3/3 | yes | 13.0 | 20.0 | 507 | 435 | - | 31.0 | 27.9 / 37.4 q / 48.4 q (6/7 right) | 4.28 | 163 | 2026-12-11 16:10 |
| mlxvlm/inkling-2-mini-mlx-3bit-antiloop | yes | 12/12 | 3/3 | yes | 13.0 | 20.0 | 482 | 426 | - | 30.0 | 26.5 / 34.0 q / 44.3 q (6/7 right) | 4.27 | 169 | 2026-12-11 15:57 |
| prime-inkling-2-mini:26b-a5b-iq3 | yes | 12/12 | 3/3 | yes | 16.68 | 18.59 | 226 | 153 | - | 29.1 | 29.9 / 29.5 q / 29.4 q (6/7 right) | 4.23 | 146 | 2026-12-11 16:23 |
| llamacpp/majorana-1 | yes | 12/12 | 3/3 | yes | 7.45 | 9.35 | 146 | 114 | - | 22.0 | 21.6 / 21.0 q / 20.8 q (6/7 right) | 6.16 | 175 | 2026-12-11 15:22 |
| flint-1.1:40b-ud-q3_k_xl-plain-b512 | - | 12/12 | 2/3 | yes | 21.96 | 23.05 | 1084 | 780 | 382 | 59.4 | - | 26.5 | 363 | 2026-12-08 11:26 |
| flint-1.1:40b-ud-q3_k_xl-plain | - | 12/12 | 2/3 | yes | 3.73 | 7.92 | 625 | 522 | 374 (recall missed) | 59.3 | - | 2.66 | 446 | 2026-12-07 16:37 |
| flint-1.1:40b-ud-q3_k_xl-plain-c64k | - | 12/12 | 2/3 | yes | 19.88 | 22.12 | 640 | 512 | - | 59.2 | - | 3.58 | 383 | 2026-12-08 11:38 |
| mlxvlm/inkling-2-mini-mlx-3bit | yes | 11/12 | 3/3 | yes | 13.0 | 20.0 | 508 | 436 | - | 31.0 | 27.9 / 37.4 q / 51.5 q (6/7 right) | 4.19 | 165 | 2026-12-11 16:17 |
| mlxvlm/inkling-2-mini-mlx-3bit-nowait | yes | 11/12 | 3/3 | yes | 13.0 | 20.0 | 503 | 439 | - | 30.9 | 27.9 / 36.9 q / 48.5 q (6/7 right) | 4.18 | 164 | 2026-12-11 16:04 |
| swift-inkling-2-mini:26b-a5b-iq3 | yes | 11/12 | 3/3 | yes | 16.48 | 19.78 | 223 | 151 | - | 30.1 | 31.0 / 31.0 q / 30.1 q (6/7 right) | 3.96 | 184 | 2026-12-11 16:35 |
| inkling-2-mini:26b-a5b-iq3 | - | 12/12 | 0/3 | yes | None | None | 194 | 146 | - | 5000.0 | - | 5.3 | 188 | 2026-12-07 12:17 |
| inkling-2-mini:26b-a5b-nvfp4 | - | 12/12 | 0/3 | yes | 21.0 | 24.0 | 757 | 699 | - | 5000.0 | - | 3.36 | 181 | 2026-12-07 12:08 |
| llamacpp/lfm2.5-8b-a1b | yes | 11/12 | 3/3 | no | 6.73 | 7.57 | 2606 | 2165 | - | 123.2 | 116.7 / 156.1 / 220.5 (6/7 right) | 1.75 | 410 | 2026-12-11 16:47 |
| caveling-2-mini:26b-a5b-iq3 | - | 12/12 | 0/3 | yes | None | None | 197 | 146 | - | 48.3 | - | 3.34 | 128 | 2026-12-07 12:55 |
| llamacpp/inkling-2-mini-iq3 | - | 12/12 | 0/3 | yes | 15.74 | 21.33 | 145 | 64 | - | 20.3 | 22.2 / skip / skip (1/1 right) | 7.5 | 205 | 2026-12-09 04:56 |
| llamacpp/lfm2.5-8b-a1b-t02 | yes | 11/12 | 2/3 | no | 6.73 | 7.58 | 2600 | 2194 | - | 123.8 | 119.9 / 144.1 / 199.6 (5/7 right) | 2.36 | 313 | 2026-12-11 15:41 |
| llamacpp/twil-8b | yes | 10/12 | 3/3 | no | 15.8 | 21.39 | 647 | 354 | - | 27.2 | 26.0 / 48.8 / 59.8 (6/7 right) | 1.91 | 58 | 2026-12-11 15:52 |
| lfm2.5:8b-a1b | yes | 9/12 | 3/3 | no | 6.02 | 7.05 | 2776 | 2343 | - | 121.6 | 115.5 / 119.6 q / 118.5 q (5/7 right) | 1.97 | 670 | 2026-12-11 08:32 |
| llamacpp/majorana-1-vulkan | no: 'Say OK.': too slow: 127.0 s (limit 120 s) | 0/12 | 0/3 | no | None | None | - | - | - | - | - | None | None | 2026-12-11 15:46 |

## What each model is still missing from the improvement stack (docs/model-playbook.md)

### flint-1.1:40b-ud-q3_k_xl@think-off: 6/10 steps done (leader)
- [ ] all on the GPU: not checked yet: quick_check.py flint-1.1:40b-ud-q3_k_xl --placement-only
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: lmstudio-community/flint-v1.1-MLX-8bit, lmstudio-community/flint-v1.1-MLX-4bit, lmstudio-community/flint-v1.1-MLX-6bit
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models flint-1.1:40b-ud-q3_k_xl

### flint-1.1:40b-ud-q3_k_xl: 7/10 steps done
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: lmstudio-community/flint-v1.1-MLX-8bit, lmstudio-community/flint-v1.1-MLX-4bit, lmstudio-community/flint-v1.1-MLX-6bit
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models flint-1.1:40b-ud-q3_k_xl

### llamacpp/flint-1.1-q3: 5/9 steps done
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] quantization quality: plain rounding -> compare one GSQ-RCO/GPTQ build
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: lmstudio-community/flint-v1.1-MLX-8bit, lmstudio-community/flint-v1.1-MLX-4bit, lmstudio-community/flint-v1.1-MLX-6bit
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models llamacpp/flint-1.1-q3

### llamacpp/flint-1.1-q3-ngram: 6/9 steps done
- [ ] quantization quality: plain rounding -> compare one GSQ-RCO/GPTQ build
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: lmstudio-community/flint-v1.1-MLX-8bit, lmstudio-community/flint-v1.1-MLX-4bit, lmstudio-community/flint-v1.1-MLX-6bit
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models llamacpp/flint-1.1-q3-ngram

### llamacpp/flint-1.1-q3-kvq8: 5/9 steps done
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] quantization quality: plain rounding -> compare one GSQ-RCO/GPTQ build
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: lmstudio-community/flint-v1.1-MLX-8bit, lmstudio-community/flint-v1.1-MLX-4bit, lmstudio-community/flint-v1.1-MLX-6bit
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models llamacpp/flint-1.1-q3-kvq8

### mlxvlm/inkling-2-mini-mlx-3bit-steer: 7/9 steps done
- [ ] drafter (speculative decoding): no drafter in use; available: models/drafters/inkling-2-mini-dspark-intuit, models/drafters/inkling-2-mini-dflash2-gguf, algr-net/Inkling-2-Mini-dspark-long-algr -> spec_check / dflash2_check
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models mlxvlm/inkling-2-mini-mlx-3bit-steer

### mlxvlm/inkling-2-mini-mlx-3bit-antiloop: 7/9 steps done
- [ ] drafter (speculative decoding): no drafter in use; available: models/drafters/inkling-2-mini-dspark-intuit, models/drafters/inkling-2-mini-dflash2-gguf, algr-net/Inkling-2-Mini-dspark-long-algr -> spec_check / dflash2_check
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models mlxvlm/inkling-2-mini-mlx-3bit-antiloop

### prime-inkling-2-mini:26b-a5b-iq3: 7/10 steps done
- [ ] card's sampling settings: set the model card's temperature/top-p/top-k in its Modelfile
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models prime-inkling-2-mini:26b-a5b-iq3

### llamacpp/majorana-1: 5/9 steps done
- [ ] window 128k: serve a 128k window (now 36864): Ollama PARAMETER num_ctx 131072 + num_batch 128
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] quantization quality: plain rounding -> compare one GSQ-RCO/GPTQ build
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models llamacpp/majorana-1

### flint-1.1:40b-ud-q3_k_xl-plain-b512: 7/10 steps done
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: lmstudio-community/flint-v1.1-MLX-8bit, lmstudio-community/flint-v1.1-MLX-4bit, lmstudio-community/flint-v1.1-MLX-6bit
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models flint-1.1:40b-ud-q3_k_xl-plain-b512

### flint-1.1:40b-ud-q3_k_xl-plain: 7/10 steps done
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: lmstudio-community/flint-v1.1-MLX-8bit, lmstudio-community/flint-v1.1-MLX-4bit, lmstudio-community/flint-v1.1-MLX-6bit
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models flint-1.1:40b-ud-q3_k_xl-plain

### flint-1.1:40b-ud-q3_k_xl-plain-c64k: 6/10 steps done
- [ ] window 128k: serve a 128k window (now 65536): Ollama PARAMETER num_ctx 131072 + num_batch 128
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: lmstudio-community/flint-v1.1-MLX-8bit, lmstudio-community/flint-v1.1-MLX-4bit, lmstudio-community/flint-v1.1-MLX-6bit
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models flint-1.1:40b-ud-q3_k_xl-plain-c64k

### mlxvlm/inkling-2-mini-mlx-3bit: 7/9 steps done
- [ ] drafter (speculative decoding): no drafter in use; available: models/drafters/inkling-2-mini-dspark-intuit, models/drafters/inkling-2-mini-dflash2-gguf, algr-net/Inkling-2-Mini-dspark-long-algr -> spec_check / dflash2_check
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models mlxvlm/inkling-2-mini-mlx-3bit

### mlxvlm/inkling-2-mini-mlx-3bit-nowait: 7/9 steps done
- [ ] drafter (speculative decoding): no drafter in use; available: models/drafters/inkling-2-mini-dspark-intuit, models/drafters/inkling-2-mini-dflash2-gguf, algr-net/Inkling-2-Mini-dspark-long-algr -> spec_check / dflash2_check
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models mlxvlm/inkling-2-mini-mlx-3bit-nowait

### swift-inkling-2-mini:26b-a5b-iq3: 6/10 steps done
- [ ] card's sampling settings: set the model card's temperature/top-p/top-k in its Modelfile
- [ ] drafter (speculative decoding): no drafter in use; available: models/drafters/inkling-2-mini-dspark-intuit, models/drafters/inkling-2-mini-dflash2-gguf, algr-net/Inkling-2-Mini-dspark-long-algr -> spec_check / dflash2_check
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: mlx-community/Inkling-2-Mini-MLX-Affine, voodooquant/Eval-mlx-community-Inkling-2-Mini-4bit, mlx-community/Swift-Inkling-2-Mini-oQ4e
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models swift-inkling-2-mini:26b-a5b-iq3

### inkling-2-mini:26b-a5b-iq3: 6/10 steps done
- [ ] card's sampling settings: set the model card's temperature/top-p/top-k in its Modelfile
- [ ] drafter (speculative decoding): no drafter in use; available: models/drafters/inkling-2-mini-dspark-intuit, models/drafters/inkling-2-mini-dflash2-gguf, algr-net/Inkling-2-Mini-dspark-long-algr -> spec_check / dflash2_check
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: mlx-community/Inkling-2-Mini-MLX-Affine, voodooquant/Eval-mlx-community-Inkling-2-Mini-4bit, mlx-community/Swift-Inkling-2-Mini-oQ4e
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models inkling-2-mini:26b-a5b-iq3

### inkling-2-mini:26b-a5b-nvfp4: 6/10 steps done
- [ ] card's sampling settings: set the model card's temperature/top-p/top-k in its Modelfile
- [ ] drafter (speculative decoding): no drafter in use; available: models/drafters/inkling-2-mini-dspark-intuit, models/drafters/inkling-2-mini-dflash2-gguf, algr-net/Inkling-2-Mini-dspark-long-algr -> spec_check / dflash2_check
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: mlx-community/Inkling-2-Mini-MLX-Affine, voodooquant/Eval-mlx-community-Inkling-2-Mini-4bit, mlx-community/Swift-Inkling-2-Mini-oQ4e
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models inkling-2-mini:26b-a5b-nvfp4

### llamacpp/lfm2.5-8b-a1b: 6/9 steps done
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] quantization quality: plain rounding -> compare one GSQ-RCO/GPTQ build
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models llamacpp/lfm2.5-8b-a1b

### caveling-2-mini:26b-a5b-iq3: 7/10 steps done
- [ ] card's sampling settings: set the model card's temperature/top-p/top-k in its Modelfile
- [ ] drafter (speculative decoding): no drafter in use; available: models/drafters/caveling-2-mini-dspark-gguf -> spec_check / dflash2_check
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models caveling-2-mini:26b-a5b-iq3

### llamacpp/inkling-2-mini-iq3: 5/9 steps done **held for the owner: behind the leader, but has fewer of our improvements**
- [ ] all on the GPU: the graph runs in 98 pieces (an op falls back to the CPU: GGML_SCHED_DEBUG=2 names it; flash attention is a common one)
- [ ] drafter (speculative decoding): no drafter in use; available: models/drafters/inkling-2-mini-dspark-intuit, models/drafters/inkling-2-mini-dflash2-gguf, algr-net/Inkling-2-Mini-dspark-long-algr -> spec_check / dflash2_check
- [ ] engine (MLX reads prompts ~2.6x faster here): try an MLX build: mlx-community/Inkling-2-Mini-MLX-Affine, voodooquant/Eval-mlx-community-Inkling-2-Mini-4bit, mlx-community/Swift-Inkling-2-Mini-oQ4e
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models llamacpp/inkling-2-mini-iq3

### llamacpp/lfm2.5-8b-a1b-t02: 6/9 steps done
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] quantization quality: plain rounding -> compare one GSQ-RCO/GPTQ build
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models llamacpp/lfm2.5-8b-a1b-t02

### llamacpp/twil-8b: 5/9 steps done **held for the owner: behind the leader, but has fewer of our improvements**
- [ ] window 128k: serve a 128k window (now 65536): Ollama PARAMETER num_ctx 131072 + num_batch 128
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] quantization quality: plain rounding -> compare one GSQ-RCO/GPTQ build
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models llamacpp/twil-8b

### lfm2.5:8b-a1b: 6/10 steps done
- [ ] window 128k: serve a 128k window (now 65536): Ollama PARAMETER num_ctx 131072 + num_batch 128
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] quantization quality: plain rounding -> compare one GSQ-RCO/GPTQ build
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models lfm2.5:8b-a1b

### llamacpp/majorana-1-vulkan: 5/9 steps done **held for the owner: behind the leader, but has fewer of our improvements**
- [ ] all on the GPU: 5,290 MiB of weights (97%) in CPU memory: an op without GPU code for this weight type; the graph runs in 579 pieces (an op falls back to the CPU: GGML_SCHED_DEBUG=2 names it; flash attention is a common one)
- [ ] drafter (speculative decoding): no drafter in use; none found yet by the scout -> spec_check / dflash2_check
- [ ] quantization quality: plain rounding -> compare one GSQ-RCO/GPTQ build
- [ ] harness rounds (fast_loop round): no harness round yet: fast_loop.py round r1 --models llamacpp/majorana-1-vulkan

