#!/usr/bin/env python3
"""The mini calendar bench (dropbox_bench.py calendar, benches/dropbox/family_calendar.py) on the 3-bit and 4-bit
Inkling (asked for on 2026-12-03: "queue the calendar bench"). Waits for the full bench (results/full_iq3.py) to end,
then runs as best_queue does: mini paused, one GPU job at a time, a finished job (DONE) skipped on a restart.

    cd ~/Code/colibri-poc && setsid nohup .venv/bin/python results/full_calendar.py > results/full-calendar.out 2>&1 &
"""
import subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import best_queue as BQ   # noqa: E402

MODELS = ['inkling-2-mini:26b-a5b-iq3', 'inkling-2-mini:26b-a5b-nvfp4']


def jobs():
    return [BQ.raw('calendar', m, [BQ.PY, 'dropbox_bench.py', 'calendar', '--model', BQ.pi_model(m), '--tag', 'r1']) for m in MODELS]


if __name__ == '__main__':
    while subprocess.run(['pgrep', '-f', 'results/full_iq3.py'], capture_output=True).returncode == 0:
        time.sleep(60)
    BQ.PROGRESS = BQ.ROOT / 'results' / 'full-calendar-progress.json'
    BQ.jobs = jobs
    BQ.reload_if_changed = lambda stop: None
    import signal
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    BQ.main()
