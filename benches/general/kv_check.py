#!/usr/bin/env python3
"""Memory of the MLX 3-bit Inkling at long prompts, and what lowering it costs (2026-12-06, owner: "smoke smaller kv
cache"; docs/inkling-3bit-mlx.md). First run: a quantized KV cache (-kv8/-kv4/-kvtq35) fails on Inkling 2 in mlx-vlm 0.8.2
and could save ~1-1.5 GB at most, while the plain server held 24 GB at 16k with 12 GB of weights: MLX's buffer cache.

Serves each variant in turn (benches/local_engines.py: -cap2g buffer cache capped at 2 GB, -pf512 prompts read 512
tokens at a time, -lean both; the plain build as the reference) and measures, temperature 0:

  - recall at 16k, 48k and 96k tokens: a fact hidden at three depths of real code, asked for at the end (3 per size)
  - prompt reading (s, from the server's log), writing speed (tok/s on a 400-token answer at 16k), and the server's
    memory (phys_footprint, sampled every second: the peak per size)
  - one real agent task (agentic-v1 bugfix-inventory, thinking high, through agentbox): solved, wall time

    cd ~/Code/colibri-poc && .venv/bin/python benches/general/kv_check.py [VARIANT ...]   -> results/kv-check.json
Runs as a queue job (results/bench_queue.py add script benches/general/kv_check.py): one model on the GPU at a time.
"""
import json, re, subprocess, sys, threading, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = 'mlxvlm/inkling-2-mini-mlx-3bit'
VARIANTS = sys.argv[1:] or [BASE, BASE + '-cap2g', BASE + '-pf512', BASE + '-lean']   # -kv8/-kv4/-kvtq35 do not run on Inkling 2 (local_engines)
SIZES = [16_000, 48_000, 96_000]   # prompt tokens (about 2.7 characters a token for this code: measured 2026-12-06)
DEPTHS = [0.1, 0.5, 0.9]
OUT = ROOT / 'results/kv-check.json'
sys.path.insert(0, str(ROOT / 'benches'))
import local_engines as LE   # noqa: E402


def corpus(chars):
    """Real code from this repo (Python and JS), repeated if short: the haystack."""
    files = sorted(p for p in (ROOT / 'benches').rglob('*.py') if p.stat().st_size < 200_000) + sorted((ROOT / 'results').glob('*.py'))
    text, i = '', 0
    while len(text) < chars:
        p = files[i % len(files)]
        text += f'\n# ===== file {p.relative_to(ROOT)} =====\n' + p.read_text(errors='replace')
        i += 1
    return text[:chars]


def needle(k):
    return f'DEPLOY_CODENAME_{k} = "{["amber", "cobalt", "velvet", "quartz", "saffron", "tundra", "orchid", "basalt", "lagoon"][k % 9]}-otter-{100 + 37 * k}"'


def prompt(size, depth, k):
    hay = corpus(int(size * 2.7))
    cut = hay.rfind('\n', 0, int(len(hay) * depth)) + 1
    return hay[:cut] + needle(k) + '\n' + hay[cut:] + f'\n\nIn the code above, what is the value of DEPLOY_CODENAME_{k}? Answer with the value only.'


def chat(model, content, max_tokens):
    body = dict(model=LE.MODELS[model].get('id', model.split('/', 1)[1]), messages=[{'role': 'user', 'content': content}],
                max_tokens=max_tokens, temperature=0, reasoning_effort='none')
    req = urllib.request.Request('http://127.0.0.1:8098/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    t = time.time()
    with urllib.request.urlopen(req, timeout=1800) as r:
        out = json.load(r)
    msg = out['choices'][0]['message']   # the answer, or what it said while thinking if the cap came first
    return (msg.get('content') or '') + '\n' + (msg.get('reasoning_content') or msg.get('reasoning') or ''), out.get('usage') or {}, time.time() - t


def server_pid():
    out = subprocess.run(['lsof', '-ti', 'tcp:8098', '-sTCP:LISTEN'], capture_output=True, text=True).stdout.split()
    return int(out[0]) if out else None


def footprint_gb(pid):
    out = subprocess.run(['footprint', '-p', str(pid)], capture_output=True, text=True).stdout
    m = re.search(r'phys_footprint:\s*([\d.]+)\s*([KMG])B', out) or re.search(r'Footprint:\s*([\d.]+)\s*([KMG])B', out)
    return round(float(m.group(1)) / {'K': 1e6, 'M': 1e3, 'G': 1}[m.group(2)], 2) if m else None


class Peak:
    """The server's memory, sampled every second while a request runs."""
    def __init__(self, pid):
        self.pid, self.peak, self.run = pid, 0.0, True
        self.t = threading.Thread(target=self.loop, daemon=True)
        self.t.start()

    def loop(self):
        while self.run:
            self.peak = max(self.peak, footprint_gb(self.pid) or 0)
            time.sleep(1)

    def stop(self):
        self.run = False
        self.t.join(timeout=3)
        return self.peak


def prefill_s(log, start):
    found = re.findall(r'Prefill completed: request=\S+ prompt_tokens=(\d+) cached_tokens=(\d+) elapsed=([\d.]+)s', log.read_text(errors='replace')[start:])
    return [dict(prompt=int(a), cached=int(b), seconds=float(c)) for a, b, c in found]


def measure(model):
    stop = LE.serve(model)
    log = LE.LOGS / f"{model.replace('/', '-')}.log"
    res = dict(model=model, args=LE.MODELS[model].get('args', []), sizes={})
    try:
        pid = server_pid()
        res['idle_gb'] = footprint_gb(pid)
        for size in SIZES:
            rows = []
            for i, depth in enumerate(DEPTHS):
                k = size // 1000 + i
                start = log.stat().st_size
                peak = Peak(pid)
                try:
                    answer, usage, wall = chat(model, prompt(size, depth, k), 300)
                except Exception as e:   # out of memory or a dead server: record it, go on
                    rows.append(dict(depth=depth, error=str(e)[:300], peak_gb=peak.stop()))
                    continue
                want = needle(k).split('"')[1]
                rows.append(dict(depth=depth, ok=want in answer, answer=answer.strip()[:80], wall_s=round(wall, 1),
                                 prompt_tokens=usage.get('prompt_tokens'), prefill=prefill_s(log, start), peak_gb=peak.stop()))
            res['sizes'][size] = dict(recall=sum(r.get('ok', False) for r in rows), of=len(rows), peak_gb=max(r['peak_gb'] for r in rows), rows=rows)
            print(model, size, res['sizes'][size]['recall'], '/', len(rows), 'peak', res['sizes'][size]['peak_gb'], 'GB', flush=True)
        # writing speed at 16k: a long answer after a long prompt
        start = log.stat().st_size
        answer, usage, wall = chat(model, corpus(int(16_000 * 2.7)) + '\n\nExplain, in detail, what each file above does.', 400)
        pre = sum(p['seconds'] for p in prefill_s(log, start))
        res['decode_tok_s'] = round((usage.get('completion_tokens') or 0) / max(0.1, wall - pre), 1)
    finally:
        stop()
    res['real_task'] = real_task(model)
    return res


def real_task(model):
    stop = LE.serve(model)
    name = f'kv-check-{model.split("/")[-1]}-{int(time.time())}'
    try:
        t = time.time()
        subprocess.run([str(ROOT / '.venv/bin/python'), 'agent_bench.py', 'run', '--bench', 'agentic-v1', '--name', name, '--model', model,
                        '--thinking', 'high', '--mode', 'best', '--timeout', '900', '--harness', 'agentbox', '--only', 'bugfix-inventory'],
                       cwd=ROOT, capture_output=True)
        try:
            r = json.loads((ROOT / f'results/agentic-v1-{name}/bugfix-inventory/result.json').read_text())
        except (OSError, ValueError):
            r = {}
        return dict(run=f'results/agentic-v1-{name}', solved=r.get('solved'), hidden=f"{r.get('hidden_passed')}/{r.get('hidden_total')}",
                    wall_s=r.get('wall_s') or round(time.time() - t))
    finally:
        stop()


def main():
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    for v in VARIANTS:
        try:
            out[v] = measure(v)
        except Exception as e:
            out[v] = dict(model=v, error=str(e)[:500])
        out[v]['when'] = time.strftime('%Y-%m-%d %H:%M')
        OUT.write_text(json.dumps(out, indent=1))
    for v in VARIANTS:
        r = out[v]
        print(v, {s: f"{x['recall']}/{x['of']} {x['peak_gb']}GB" for s, x in r.get('sizes', {}).items()}, 'decode', r.get('decode_tok_s'),
              'task', r.get('real_task'), r.get('error', ''))


if __name__ == '__main__':
    main()
