#!/usr/bin/env python3
"""Run one bench command on a quiet Mac, and say how quiet it stayed (2026-12-03: "rerun all with quieter and bigger
window to make sure" - the 3-bit Inkling's agentic-v4 run overlapped music and picture jobs, so its times were unclear).

    quiet_run.py MODEL -- CMD...

Before: waits (up to QUIET_WAIT_MIN minutes, default 120) until nothing else uses the GPU: no ComfyUI job running or
queued, no SuperCollider render, no Ollama model loaded but MODEL. Then runs CMD, sampling every 30 s, and prints one
line at the end (into the job's log): how many sampled minutes something else was busy, and with what. Exits with CMD's
code, so the queue treats the job as before.
"""
import json, os, subprocess, sys, time, urllib.request
from pathlib import Path

WAIT_MIN = int(os.environ.get('QUIET_WAIT_MIN', '120'))
EVERY = 30
HOLD = Path(__file__).resolve().parent / '.gpu-hold'


def busy(model):
    """What else is using the GPU right now (a list of short names; empty = quiet)."""
    found = []
    if HOLD.exists():   # someone is testing on the GPU by hand (touch results/.gpu-hold; remove it when done)
        found.append('hold')
    try:
        q = json.load(urllib.request.urlopen('http://127.0.0.1:8188/queue', timeout=5))
        if q.get('queue_running') or q.get('queue_pending'):
            found.append('comfyui')
    except Exception:
        pass   # ComfyUI not running: quiet
    if subprocess.run(['pgrep', '-x', 'scsynth'], capture_output=True).returncode == 0:
        found.append('supercollider')
    try:
        ps = json.load(urllib.request.urlopen('http://127.0.0.1:11434/api/ps', timeout=5))
        name = model.split('/', 1)[-1]
        others = [m['name'] for m in ps.get('models', []) if m['name'] != name]
        found += [f'ollama:{o}' for o in others]
    except Exception:
        pass
    return found


def main():
    a = sys.argv[1:]
    if '--' not in a:
        sys.exit(__doc__)
    model, cmd = a[0], a[a.index('--') + 1:]
    t0 = time.time()
    while (b := busy(model)) and time.time() - t0 < WAIT_MIN * 60:
        if int(time.time() - t0) % 600 < EVERY:
            print(f'quiet_run: waiting for a quiet Mac ({", ".join(b)})', flush=True)
        time.sleep(EVERY)
    waited = (time.time() - t0) / 60
    if busy(model):
        print(f'quiet_run: still busy after {WAIT_MIN} min ({", ".join(busy(model))}); starting anyway', flush=True)
    p = subprocess.Popen(cmd)
    samples = noisy = 0
    what = {}
    while p.poll() is None:
        time.sleep(EVERY)
        samples += 1
        b = [x for x in busy(model) if x != 'hold']   # the hold only keeps new jobs from starting
        if b:
            noisy += 1
            for x in b:
                what[x] = what.get(x, 0) + 1
    rc = p.wait()
    share = noisy / samples if samples else 0
    print(f'quiet_run: waited {waited:.0f} min; busy {noisy * EVERY / 60:.0f} of {samples * EVERY / 60:.0f} min '
          f'({share:.0%})' + (f': {", ".join(f"{k} {v * EVERY / 60:.0f} min" for k, v in what.items())}' if what else ''), flush=True)
    sys.exit(rc)


if __name__ == '__main__':
    main()
