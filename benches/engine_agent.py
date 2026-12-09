#!/usr/bin/env python3
"""Agent benches on an engine model (llama.cpp, MLX): serve it, run agent_bench.py, stop it (2026-12-09, owner: "start
rebenching liquid ... optimize it as much as possible"). agent_bench.py reaches engine models but does not start them.

    .venv/bin/python benches/engine_agent.py MODEL BENCH[,BENCH...] NAME [agent_bench.py options...]
    e.g. benches/engine_agent.py llamacpp/lfm2.5-8b-a1b agentic-v1,agentic-v2 lfm-base --thinking high --mode best --harness agentbox
"""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'benches'), str(ROOT)]
import local_engines as LE   # noqa: E402


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    model, benches, name, rest = sys.argv[1], sys.argv[2].split(','), sys.argv[3], sys.argv[4:]
    if '--dry-run' in rest:
        print('would serve', model, 'and run', benches, rest)
        return 0
    stop = LE.serve(model)
    rc = 0
    try:
        for b in benches:
            print('engine_agent:', model, b, flush=True)
            r = subprocess.run([str(ROOT / '.venv/bin/python'), 'agent_bench.py', 'run', '--bench', b, '--name', name,
                                '--model', model, *rest], cwd=ROOT)
            rc = rc or r.returncode
    finally:
        stop()
    return rc


if __name__ == '__main__':
    sys.exit(main())
