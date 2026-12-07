#!/usr/bin/env python3
"""The MLX 3-bit Inkling (VisualInference/Inkling-2-Mini-MLX-3bit on mlx-vlm, local engine mlxvlm) on the benches the
Ollama builds run in results/full_iq3.py, to compare (asked for on 2026-12-04: "We will finish current benches and compare
with the faster model"). It reads prompts 2.6x faster than the IQ3_S GGUF (532 vs 203 tok/s on an 11.7k-token prompt),
writes at 28 tok/s (GGUF 31), and takes 11.7 GB. Window 131072 like the Ollama builds.

Waits for results/full_iq3.py to end, then runs as it does: every job through quiet_run.py, mini paused, one GPU job at a
time, a finished job (DONE) skipped on a restart. No vision (vision_bench.py only speaks to Ollama), no media/Penpot.

    cd ~/Code/colibri-poc && nohup .venv/bin/python results/full_mlx3.py >> results/full-mlx3.out 2>&1 &
"""
import subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import best_queue as BQ   # noqa: E402
import full_iq3 as F   # noqa: E402

M = 'mlxvlm/inkling-2-mini-mlx-3bit'


def jobs():
    by = {j['desc']: j for j in BQ.new_model_jobs(M)}
    J = [F.calendar(M)] + [F.mini128(c, M) for c in ('en', 'lang')]
    J += [F.ab3(b, M) for b in ('agentic-v4', 'agentic-v6')]
    J += [F.ab3(b, M) for b in F.CODING if b not in ('agentic-v4', 'agentic-v6')]
    J += [by[d] for d in ('family standard', 'family hard', 'family expert')]
    return [F.quiet(j) for j in J]


if __name__ == '__main__':
    while subprocess.run(['pgrep', '-f', 'results/full_iq3.py'], capture_output=True).returncode == 0:
        time.sleep(60)
    BQ.PROGRESS = BQ.ROOT / 'results' / 'full-mlx3-progress.json'
    BQ.jobs = jobs
    BQ.reload_if_changed = lambda stop: None
    import signal
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    BQ.main()
