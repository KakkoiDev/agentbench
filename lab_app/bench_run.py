#!/usr/bin/env python3
"""Run a bench queued from the app's results grid the way the best-result queue runs it (2026-12-03):
mini is paused while it runs and resumed after, even when the job is stopped; steps run in order and a step runs
only when the one before it succeeded (an arena bench, then its run challenging the hall of fame).

    bench_run.py '[["python", "agent_bench.py", "run", ...], ["python", "-m", "arena.league", "challenge-run", ...]]'
"""
import json, os, signal, subprocess, sys, time

MINI = 'share/dropbox/mini/mini.py'   # Minimaton's installed mini (results/resume_queue.py pauses the same processes)
child = None


def minis():
    out = subprocess.run(['pgrep', '-f', MINI], capture_output=True, text=True).stdout.split()
    return [int(p) for p in out if int(p) != os.getpid()]


def pause(on):
    sig = signal.SIGSTOP if on else signal.SIGCONT
    for pid in minis():
        for p in [pid] + [int(c) for c in subprocess.run(['pgrep', '-P', str(pid)], capture_output=True, text=True).stdout.split()]:
            try:
                os.kill(p, sig)
            except ProcessLookupError:
                pass
    print(time.strftime('%H:%M:%S'), 'mini', 'paused' if on else 'resumed', flush=True)


def stop(*_):
    if child and child.poll() is None:
        child.terminate()
        try:
            child.wait(30)
        except subprocess.TimeoutExpired:
            child.kill()
    raise SystemExit(143)


def main():
    global child
    steps = json.loads(sys.argv[1])
    if not steps or not all(isinstance(s, list) and s and all(isinstance(x, str) for x in s) for s in steps):
        sys.exit('usage: bench_run.py \'[[argv...], ...]\'')
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, stop)
    pause(True)
    rc = 0
    try:
        for argv in steps:
            child = subprocess.Popen(argv)
            rc = child.wait()
            if rc:
                break
    finally:
        pause(False)
    return rc


if __name__ == '__main__':
    sys.exit(main())
