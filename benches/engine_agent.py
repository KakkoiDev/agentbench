#!/usr/bin/env python3
"""Agent benches on an engine model (llama.cpp, MLX): serve it, run agent_bench.py, stop it (2026-12-09, owner: "start
rebenching liquid ... optimize it as much as possible"). agent_bench.py reaches engine models but does not start them.

    .venv/bin/python benches/engine_agent.py MODEL BENCH[,BENCH...] NAME [agent_bench.py options...]
    e.g. benches/engine_agent.py llamacpp/lfm2.5-8b-a1b agentic-v1,agentic-v2 lfm-base --thinking high --mode best --harness agentbox

--profile FILE (2026-12-09): pi talks to the model through a think-proxy with this profile (a JSON file; a profiles/<model>.json
uses its "agent" key, else its "profile"); the proxy's log goes to results/<bench>-<NAME>/proxy.jsonl. LFM needs it: under
pi's system prompt it wrote its tool calls as JSON text and every run ended there (the proxy's tools key).
--agentbox PATH: the agentbox (bin/agentbox.mjs) for this run. An ollama/ MODEL is not served here (Ollama serves it).
"""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'benches'), str(ROOT)]
import local_engines as LE   # noqa: E402


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    model, benches, name, rest = sys.argv[1], sys.argv[2].split(','), sys.argv[3], sys.argv[4:]
    profile, agentbox = None, None
    if '--agentbox' in rest:   # 2026-12-09: the agentbox build for this run only (BENCH_AGENTBOX_BIN for agent_bench.py)
        i = rest.index('--agentbox')
        agentbox = str(Path(rest[i + 1]).expanduser())
        rest = rest[:i] + rest[i + 2:]
    if '--profile' in rest:
        i = rest.index('--profile')
        d = json.loads(Path(rest[i + 1]).read_text())
        profile = d.get('agent') or d.get('profile', d)
        rest = rest[:i] + rest[i + 2:]
    if '--dry-run' in rest:
        print('would serve', model, 'and run', benches, rest, 'through think-proxy ' + json.dumps(profile) if profile else '',
              'with agentbox ' + agentbox if agentbox else '')
        return 0
    # an Ollama model is served by Ollama itself (2026-12-09: LFM2.5 through Ollama, the engine mini and agentbox use)
    stop = (lambda: None) if model.startswith('ollama/') else LE.serve(model)
    rc = 0
    engine = model.split('/', 1)[0]
    try:
        for b in benches:
            print('engine_agent:', model, b, flush=True)
            env, stop_proxy = dict(os.environ), None
            if agentbox:
                env['BENCH_AGENTBOX_BIN'] = agentbox
            if profile:
                import think_proxy
                out = ROOT / 'results' / f'{b}-{name}'
                out.mkdir(parents=True, exist_ok=True)
                port, stop_proxy = think_proxy.serve(f"http://127.0.0.1:{LE.ENGINES[engine]['port']}/v1", profile, 0, str(out / 'proxy.jsonl'))
                env['ENGINE_URL_' + engine.upper()] = f'http://127.0.0.1:{port}/v1'
                (out / 'proxy-profile.json').write_text(json.dumps(profile, indent=1))
            try:
                r = subprocess.run([str(ROOT / '.venv/bin/python'), 'agent_bench.py', 'run', '--bench', b, '--name', name,
                                    '--model', model, *rest], cwd=ROOT, env=env)
            finally:
                if stop_proxy:
                    stop_proxy()
            rc = rc or r.returncode
    finally:
        stop()
    return rc


if __name__ == '__main__':
    sys.exit(main())
