# Flint / Liquid TurboQuant campaign — 2026-12-15

Status: **Liquid campaign complete (nine runs)**, Flint variants prepared but not run. This is an isolated
experimental server, not a change to the user's Ollama or Agentbox default.

## Reproduce

`variants/turboquant/flint-liquid.json` pins TheTom's experimental llama.cpp fork
at `f7c3638e83ff6ee2c8c1ccd7db642dbe2360eccf`. Build separately in
`engines/llama-turboquant`; do not replace the installed server.

```sh
git clone --branch feature/turboquant-kv-cache https://github.com/TheTom/llama-cpp-turboquant engines/llama-turboquant
git -C engines/llama-turboquant checkout f7c3638e83ff6ee2c8c1ccd7db642dbe2360eccf
cmake -S engines/llama-turboquant -B engines/llama-turboquant/build \
  -DCMAKE_BUILD_TYPE=Release -DGGML_METAL=ON -DGGML_METAL_EMBED_LIBRARY=ON \
  -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_UI=OFF \
  -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_UI_GZIP=OFF
cmake --build engines/llama-turboquant/build --target llama-server llama-bench -j 6
```

The first build tried stale, incomplete web assets even with UI building disabled.
Disabling prebuilt UI and removing only `build/tools/ui/dist` resolved that failure.
This did not require a source patch. Local build used Apple clang and CMake 4.5.0.

Reuse the installed Ollama GGUF files, linked under the two `models/gguf/` names
in the variant manifest. Find each file with `ollama show MODEL --modelfile` and
its `FROM` path. No weight conversion or model download was needed here.

```sh
# Short runtime smoke, including cache-allocation evidence and recall:
.venv/bin/python turboquant_bench.py --name liquid-smoke-new \
  --models liquid --settings turbo3 --repeats 1 --smoke-only
# Actual campaign launched in tmux window tq-liquid:
.venv/bin/python -u turboquant_bench.py --name liquid-20261215 \
  --models liquid --settings turbo3 f16 q8 --repeats 3
# Flint, once Liquid releases the GPU lock:
.venv/bin/python turboquant_bench.py --name flint-20261215 \
  --models flint --settings f16 q8 turbo3 --repeats 3
```

The runner takes `.bench.lock` before loading a model, refuses other loaded Ollama
models, binds only loopback, pins the runtime, hashes the weights and binary, and
terminates its own process groups. Each cache setting uses 32K context, one slot,
FlashAttention, identical weights, seed 42, temperature 0.2, batch 512/ubatch 128.
Sparse-V skipping, adaptive per-layer compression and auto-asymmetric overrides
are disabled to make the cache types explicit. This is a busy desktop, not a
quiet-machine speed claim. Four-bit TurboQuant variants are registered but have
not been measured in this campaign.

Raw logs and artifacts: `results/turboquant/liquid-20261215/`, console log beside
that folder, and `results/recovery-v1-liquid-high-tq-*/` for the coding trials.
The runner records actual cache allocation from server logs, native replies,
token/timing counters, sampled server RSS, test edits and hidden coding scores.
RSS sampling is **not** a measurement of maximum total unified-memory usage.
Liquid coding uses the existing tool-format repair proxy with no fan-out, across
all settings; the installed Agentbox path is explicitly selected rather than the
older `results/bench-agentbox` pointer. Planning is not claimed as measured here:
these are the normal `agentbox harness` coding benches, not the full host workflow.

## Failures and provisional findings

1. **Asymmetric Liquid cache aborts.** q8 K + turbo3 V failed at warm-up with
   `GGML_ASSERT(ne10 >= ne20)` in Metal FlashAttention. Liquid's head dimension
   is 64: TurboQuant pads V to 128 while q8 K remains 64. The reference backend
   assumes K's dimension is at least V's. Liquid's registered turbo3/turbo4
   variants therefore use matched K/V types; Flint retains q8 K + turbo V.
   Neither silently falls back to fp16. The failed run remains in
   `results/turboquant/liquid-smoke-20261215/`.
2. **Short successful smoke is not sufficient.** The working Liquid turbo3
   smoke returned all three facts. Allocated KV at 32K was 150 MiB versus
   384 MiB fp16 and 204 MiB q8, for six attention layers. That saves only
   234 MiB versus fp16, not gigabytes of total model memory.
3. **Longer output breaks.** Native probes use 300, 3,000 and 10,000 filler words
   (actual prompt token counts are recorded), three facts and a 1,024-token output
   cap. At 3,000 words all three turbo3 repeats produced no final answer and hit
   the cap in repetitive reasoning (0/3 facts); fp16 returned 3/3 in all three
   repeats. All settings failed the 10,000-word probe, so that
   failure cannot be attributed exclusively to compression.
4. **No coding-quality win.** All nine setting/repeat runs
   solved 0/2 recovery tasks, often reaching both 600-second caps.
   One q8 trial edited a supplied test and is explicitly marked. Some broken
   edits cause unittest import errors (0/1 rather than 0/9); these are failures,
   not denominator improvements. Native coding scores and raw outputs are kept.
   Proxy BrokenPipe traces also occurred after clients timed out; these are not
   being counted as successful tool exchanges.
5. **No speed win.** In the completed 3,000-word native probes, fp16 decode
   was about 113 tokens/s, q8 about 113 and turbo3 about 101. Outputs differ and
   turbo3 failed recall, so these cannot be treated as equal-quality throughput.
   The short turbo3 smoke's roughly 109 tokens/s was never evidence of a win.
6. **Benchmark bugs caught during setup.** A 256-token output cap cut off the
   fp16 smoke in reasoning before any answer. It was raised to 1,024 for every
   campaign variant, and the old smoke is retained. A socket readiness probe
   initially mistook TIME_WAIT for a live listener; `SO_REUSEADDR` fixes the
   probe without permitting replacement of an active listener.

All nine runs finished. Completion means the trials ran, not that the tasks
passed. Aggregated native results (three facts at each of three lengths, three
repeats; 27 possible facts per setting):

| Cache | Facts recalled | KV allocated | Mean decode tokens/s, 300 / 3,000 / 10,000 words | Coding tasks solved |
| --- | --- | --- | --- | --- |
| fp16 | 18/27 | 384 MiB | 115.4 / 112.9 / 105.5 | 0/6 |
| q8 | 18/27 | 204 MiB | 115.6 / 112.8 / 104.3 | 0/6 |
| turbo3 | 9/27 | 150 MiB | 107.5 / 101.0 / 89.4 | 0/6 |

These timing means include failed responses and unequal output lengths. They
are not equal-quality speed comparisons. Turbo3 lost recall and was slower;
its 234 MiB KV saving over fp16 does not justify promotion. q8 preserved recall
on these probes and saved 180 MiB, but showed no coding or throughput gain.
All settings failed the longest probe; that shared failure deserves a separate
model/prompt/harness investigation before attributing it to cache compression.
Keep the existing default. Consider turbo4 only as a new, controlled experiment.

Benchmark validation: four new unit tests
pass; `make test` ran 160 tests with two existing private-result failures, one
missing-local-GLM error and eight skips. The lock-holder test that failed on an
earlier run passed this time.

The local-AI collector is run after trials. Its current coding importer only
collects agentic-v* suites; recovery-v1 remains in the dedicated campaign records,
not mixed into established model rankings. This checkout lacks historical raw
results, so its regeneration must not erase the existing published scoreboard;
keep those generated changes private until complete results can be merged.

Sources: [fork](https://github.com/TheTom/llama-cpp-turboquant),
[Metal cache combinations](https://github.com/TheTom/llama-cpp-turboquant/blob/feature/turboquant-kv-cache/docs/KV-cache-quantization.md).
