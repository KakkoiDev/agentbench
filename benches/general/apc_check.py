#!/usr/bin/env python3
"""Does mlx-vlm's prefix caching help, and change nothing else? (2026-12-05: "fix mlx-vlm cache then".)

The MLX 3-bit Inkling read every agent turn from the start: the server logged cached_tokens=0 on every request, while
Ollama reused ~17k tokens a task. mlx-vlm has prefix caching (APC), off by default; local_engines turns it on with
MLXVLM_APC=1. This serves the model twice, cache off and on, and sends the same conversation (a long system prompt, then
turns that each add to it, as an agent does), temperature 0, then one real agentic-v1 task with the cache on:

  - time spent reading prompts, and cached tokens, per turn (from the server's log)
  - whether the answers are the same with and without the cache
  - cached tokens on the real task (pi's traffic, thinking on)

    cd ~/Code/colibri-poc && .venv/bin/python benches/general/apc_check.py [MODEL]   -> results/apc-check.json
"""
import json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL = sys.argv[1] if len(sys.argv) > 1 else 'mlxvlm/inkling-2-mini-mlx-3bit'
SYSTEM = (ROOT / 'agent_bench.py').read_text()[:24000]   # ~6k tokens of real code as the long, fixed start
TURNS = ['Summarize what this script does in two sentences.', 'Which function decides the time limit of a task?',
         'Name two files it writes for each task.', 'What does --no-lock do?', 'Give one risk of running tasks in parallel.']


def serve(apc):
    os.environ['MLXVLM_APC'] = '1' if apc else '0'   # on is the default since 2026-12-06: off must be asked for
    for k in [k for k in sys.modules if k == 'local_engines']:
        del sys.modules[k]
    sys.path.insert(0, str(ROOT / 'benches'))
    import local_engines
    return local_engines, local_engines.serve(MODEL)


def chat(le, messages):
    body = dict(model=le.MODELS[MODEL]['id'], messages=messages, max_tokens=120, temperature=0, reasoning_effort='none')
    req = urllib.request.Request('http://127.0.0.1:8098/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    t = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        out = json.load(r)
    return out['choices'][0]['message'].get('content') or '', time.time() - t


def prefills(log, start):
    text = log.read_text(errors='replace')[start:]
    return [dict(prompt=int(a), cached=int(b), seconds=float(c)) for a, b, c in
            re.findall(r'Prefill completed: request=\S+ prompt_tokens=(\d+) cached_tokens=(\d+) elapsed=([\d.]+)s', text)]


def conversation(apc):
    le, stop = serve(apc)
    log = ROOT / 'results/engine-logs' / f"{MODEL.replace('/', '-')}.log"
    start = log.stat().st_size if log.exists() else 0
    try:
        msgs, answers, walls = [{'role': 'system', 'content': SYSTEM}], [], []
        for q in TURNS:
            msgs.append({'role': 'user', 'content': q})
            a, w = chat(le, msgs)
            msgs.append({'role': 'assistant', 'content': a})
            answers.append(a)
            walls.append(round(w, 2))
        return dict(answers=answers, request_s=walls, prefill=prefills(log, start))
    finally:
        stop()


def real_task():
    """One real agent task with the cache on: are pi's turns (thinking on) reused?"""
    os.environ['MLXVLM_APC'] = '1'
    le, stop = serve(True)
    log = ROOT / 'results/engine-logs' / f"{MODEL.replace('/', '-')}.log"
    start = log.stat().st_size
    name = f'apc-check-{int(time.time())}'
    try:
        subprocess.run([str(ROOT / '.venv/bin/python'), 'agent_bench.py', 'run', '--bench', 'agentic-v1', '--name', name, '--model', MODEL,
                        '--thinking', 'high', '--mode', 'best', '--timeout', '900', '--harness', 'agentbox', '--only', 'bugfix-inventory'],
                       cwd=ROOT, capture_output=True)
        r = json.loads((ROOT / f'results/agentic-v1-{name}/bugfix-inventory/result.json').read_text())
        return dict(solved=r.get('solved'), wall_s=r.get('wall_s'), prefill=prefills(log, start))
    finally:
        stop()


def summary(p):
    return dict(requests=len(p), prompt_tokens=sum(x['prompt'] for x in p), cached_tokens=sum(x['cached'] for x in p),
                prefill_s=round(sum(x['seconds'] for x in p), 1))


def main():
    off, on = conversation(False), conversation(True)
    task = real_task()
    res = dict(model=MODEL, off=dict(off, summary=summary(off['prefill'])), on=dict(on, summary=summary(on['prefill'])),
               same_answers=[a == b for a, b in zip(off['answers'], on['answers'])],
               real_task=dict(task, summary=summary(task['prefill'])))
    (ROOT / 'results/apc-check.json').write_text(json.dumps(res, indent=1))
    print(json.dumps(dict(off=res['off']['summary'], on=res['on']['summary'], same_answers=res['same_answers'],
                          real_task=dict(solved=task['solved'], wall_s=task['wall_s'], **res['real_task']['summary'])), indent=1))


if __name__ == '__main__':
    main()
