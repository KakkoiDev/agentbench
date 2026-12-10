#!/usr/bin/env python3
"""think-less-v1: the fast suite of the training bench (docs/25-think-less-training-bench.md; 2026-12-08, owner: "start
building the proxy and suite. and test it on a promising 8 billion params model").

One run = one model with one profile (the think-proxy techniques, benches/think_proxy.py) on a fixed set of items with
known answers, 2 seeds, requests sent in parallel up to what the server takes at once. Every answer goes through the
proxy, so thinking characters, tokens, seconds and whether thinking was closed are logged per item.

    .venv/bin/python benches/think_less.py run MODEL --config NAME [--profile FILE | --set JSON] [--split dev|held] [--seeds 2]
    .venv/bin/python benches/think_less.py report [MODEL]      every config of a model against its baseline, with the keep rule
    .venv/bin/python benches/think_less.py selftest           the graders on gold answers (must all pass; run before any run)
    .venv/bin/python benches/think_less.py run MODEL --config x --dry-run    the whole pipeline on a fake model, in seconds

    MODEL: an engine id from benches/local_engines.py (llamacpp/twil-8b) or an Ollama tag. Caps, loop closing and nothink
    need a llama.cpp upstream (think_proxy.py explains why); sampling, prompts, template switches work on any.

Items (fixed, seed 25, from benches/general): GSM8K 8 + 4, HumanEval+ 6 + 3, MMLU-Pro 4 + 2, IFEval 4 + 2 (dev + held
out). The held-out items are never used to pick a technique, only to confirm one. Still to add (doc 25): the family
tool tasks through mini and the genui-v1 UI items.

Writes results/think-less-v1/<model>/<config>[.<split>].json.
"""
import argparse, json, random, sys, tempfile, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'benches'), str(ROOT)]
import bench_env, fake_model, general_bench as G, local_engines as LE, think_proxy as TP   # noqa: E402

OUT = ROOT / 'results/think-less-v1'
SIZES = {'gsm8k': (8, 4), 'humaneval': (6, 3), 'mmlu': (4, 2), 'ifeval': (4, 2)}
MAX_TOKENS = 16384
ITEM_TIMEOUT = 900


def items(split):
    out = []
    for suite, (dev, held) in SIZES.items():
        pool = G.load(suite)
        random.Random(25).shuffle(pool)
        out += [(suite, it) for it in (pool[:dev] if split == 'dev' else pool[dev:dev + held])]
    return out


# ---------------------------------------------------------------- grader self-test

HE_GOLD = {
    'HumanEval/0': 'def has_close_elements(numbers, threshold):\n    return any(abs(a - b) < threshold for i, a in enumerate(numbers) for b in numbers[i + 1:])\n',
    'HumanEval/4': 'def mean_absolute_deviation(numbers):\n    m = sum(numbers) / len(numbers)\n    return sum(abs(x - m) for x in numbers) / len(numbers)\n',
    'HumanEval/7': 'def filter_by_substring(strings, substring):\n    return [s for s in strings if substring in s]\n',
    'HumanEval/13': 'def greatest_common_divisor(a, b):\n    while b:\n        a, b = b, a % b\n    return abs(a)\n',
    'HumanEval/23': 'def strlen(string):\n    return len(string)\n',
}


def selftest():
    """Gold answers pass, wrong ones fail, for every grader the suite uses. Exit 4 when any does not hold."""
    bad, folder = [], Path(tempfile.mkdtemp(prefix='tl-selftest-'))
    for split in ('dev', 'held'):
        for suite, it in items(split):
            if suite == 'gsm8k':
                cases = [(f'Working...\nAnswer: {it["answer"]}', True), ('Answer: 999999937', False)]
            elif suite == 'mmlu':
                wrong = next(l for l in G.LETTERS if l != it['answer'])
                cases = [(f'Reasoning.\nAnswer: {it["answer"]}', True), (f'Answer: {wrong}', False)]
            elif suite == 'humaneval':
                cases = [('```python\ndef nothing():\n    pass\n```', False)]
            else:   # IFEval: an empty reply can pass a rule ("no commas"); every instruction must get a checked verdict
                res = G.ifeval_checks.check(it, 'A short reply.')
                if len(res) != len(it['instruction_id_list']) or any(i not in G.ifeval_checks.CHECKS for i in it['instruction_id_list']):
                    bad.append(f'{split} {it["id"]}: an instruction has no check')
                cases = []
            for reply, want in cases:
                ok, detail = G.grade(suite, it, reply, folder)
                if ok != want:
                    bad.append(f'{split} {it["id"]}: graded {ok}, want {want} ({detail})')
    he = {x['id']: x for x in G.load('humaneval')}
    for iid, code in HE_GOLD.items():
        ok, detail = G.grade('humaneval', he[iid], f'```python\n{code}```', folder)
        if not ok:
            bad.append(f'{iid} gold failed: {detail}')
    print('selftest:', 'ok' if not bad else '\n  '.join(['FAILED'] + bad))
    return not bad


# ---------------------------------------------------------------- one run

def upstream(model):
    """(base url /v1, stop, takes-at-once) for the model's server."""
    engine = model.split('/', 1)[0]
    if engine in LE.ENGINES and model in LE.MODELS:
        stop = LE.serve(model)
        args = LE.MODELS[model].get('args', [])
        n = int(args[len(args) - 1 - args[::-1].index('-np') + 1]) if engine == 'llamacpp' and '-np' in args else 1
        return f"http://127.0.0.1:{LE.ENGINES[engine]['port']}/v1", stop, n
    return 'http://127.0.0.1:11434/v1', lambda: None, bench_env.ollama_parallel() or 1


def ask(port, model_id, prompt, seed):
    body = dict(model=model_id, messages=[{'role': 'user', 'content': prompt}], max_tokens=MAX_TOKENS, seed=seed, stream=False)
    req = urllib.request.Request(f'http://127.0.0.1:{port}/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(req, timeout=ITEM_TIMEOUT))


def run(a):
    if not selftest():
        sys.exit(4)
    profile = json.loads(Path(a.profile).read_text()) if a.profile else {}
    profile |= json.loads(a.set) if a.set else {}
    if a.dry_run:
        port0, stop_fake = fake_model.serve('Answer: 0')
        base, stop, at_once, env = f'http://127.0.0.1:{port0}/v1', stop_fake, 4, None
    else:
        env = bench_env.require(a.model, load=bench_env.is_ollama(a.model))
        base, stop, at_once = upstream(a.model)
    log = Path(tempfile.mkdtemp(prefix='tl-')) / 'proxy.jsonl'
    model_id = LE.MODELS.get(a.model, {}).get('id') or a.model.split('/', 1)[-1]
    rows, lock, t0 = [], threading.Lock(), time.time()
    work = [(seed, suite, it) for seed in range(1, a.seeds + 1) for suite, it in items(a.split)]
    folder = Path(tempfile.mkdtemp(prefix='tl-grade-'))
    try:
        pport, pstop = TP.serve(base, profile, 0, str(log))

        def one(job):
            seed, suite, it = job
            t = time.time()
            try:
                r = ask(pport, model_id, G.prompt_for(suite, it), seed)
                m = r['choices'][0]['message']
                reply, think = m.get('content') or '', m.get('reasoning_content') or ''
                ok, detail = G.grade(suite, it, reply, folder)
                row = dict(seed=seed, suite=suite, id=it['id'], ok=ok, detail=detail[:160], seconds=round(time.time() - t, 1),
                           thinking_chars=len(think), tokens=(r.get('usage') or {}).get('completion_tokens'), answer=reply[-300:])
            except Exception as e:
                row = dict(seed=seed, suite=suite, id=it['id'], ok=False, error=f'{type(e).__name__}: {e}'[:200], seconds=round(time.time() - t, 1))
            with lock:
                rows.append(row)
                print(f"{len(rows)}/{len(work)} {row['suite']} {row['id']} seed {seed}: {'ok' if row['ok'] else 'FAIL'} "
                      f"{row.get('thinking_chars', '-')} chars {row['seconds']}s", flush=True)

        with ThreadPoolExecutor(max(1, min(a.parallel or at_once, at_once))) as pool:
            list(pool.map(one, work))
        pstop()
    finally:
        stop()
    logs = [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
    res = dict(model=a.model, config=a.config, split=a.split, profile=profile, seeds=a.seeds, when=time.strftime('%F %T'),
               dry_run=a.dry_run, wall_s=round(time.time() - t0), parallel=min(a.parallel or at_once, at_once), env=env,
               summary=summarize(rows, logs), rows=sorted(rows, key=lambda r: (r['seed'], r['suite'], r['id'])))
    d = OUT / a.model.replace('/', '-').replace(':', '-')
    d.mkdir(parents=True, exist_ok=True)
    name = a.config + ('' if a.split == 'dev' else f'.{a.split}') + ('.dry-run' if a.dry_run else '')
    (d / f'{name}.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res['summary']))
    errors = sum('error' in r for r in rows)
    return bench_env.SETUP_EXIT if errors * 4 >= len(rows) else 0   # a quarter of the items failing to answer: not the model


def summarize(rows, logs):
    n = len(rows)
    per = {s: f"{sum(r['ok'] for r in rows if r['suite'] == s)}/{sum(r['suite'] == s for r in rows)}" for s in SIZES}
    return dict(passed=sum(r['ok'] for r in rows), of=n, per_suite=per, errors=sum('error' in r for r in rows),
                thinking_chars=sum(r.get('thinking_chars') or 0 for r in rows), tokens=sum(r.get('tokens') or 0 for r in rows),
                mean_seconds=round(sum(r['seconds'] for r in rows) / max(n, 1), 1),
                closed=sum(1 for l in logs if l.get('closed')), closed_why=sorted({(l['closed'] or '')[:20] for l in logs if l.get('closed')}))


# ---------------------------------------------------------------- the report and the keep rule

def keep(base, run):
    """doc 25: accuracy holds (at most 1 item fewer over both seeds), thinking down 20% or more, or a pure accuracy gain."""
    b, r = base['summary'], run['summary']
    acc = r['passed'] - b['passed']
    cut = 1 - r['thinking_chars'] / b['thinking_chars'] if b['thinking_chars'] else 0
    return (acc >= -1 and cut >= 0.20) or (acc > 0 and cut > -0.05), acc, cut


def report(model=None):
    for d in sorted(p for p in OUT.glob('*') if p.is_dir() and (not model or p.name == model.replace('/', '-').replace(':', '-'))):
        runs = {p.stem: json.loads(p.read_text()) for p in d.glob('*.json') if '.dry-run' not in p.name}
        base = runs.get('baseline')
        print(f'\n## {d.name}\n')
        print('| config | split | passed | thinking chars | tokens | mean s | closed | vs baseline | keep |')
        print('|---|---|---|---|---|---|---|---|---|')
        for name, r in sorted(runs.items(), key=lambda kv: (kv[1]['split'], kv[0] != 'baseline', kv[0])):
            s = r['summary']
            ref = runs.get('baseline' + ('' if r['split'] == 'dev' else f".{r['split']}"))
            k = keep(ref, r) if ref and ref is not r else None
            vs = f'{k[1]:+d} items, thinking {-k[2]:+.0%}' if k else '-'
            print(f"| {r['config']} | {r['split']} | {s['passed']}/{s['of']} | {s['thinking_chars']:,} | {s['tokens']:,} | {s['mean_seconds']} | "
                  f"{s['closed']} | {vs} | {('yes' if k[0] else 'no') if k else '-'} |")
        if not base:
            print('\n(no baseline yet: run --config baseline first)')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run')
    r.add_argument('model')
    r.add_argument('--config', required=True)
    r.add_argument('--profile')
    r.add_argument('--set', help='profile keys as JSON, merged over --profile')
    r.add_argument('--split', choices=('dev', 'held'), default='dev')
    r.add_argument('--seeds', type=int, default=2)
    r.add_argument('--parallel', type=int, help='at most this many requests at once (default: what the server takes)')
    r.add_argument('--dry-run', action='store_true')
    p = sub.add_parser('report')
    p.add_argument('model', nargs='?')
    sub.add_parser('selftest')
    a = ap.parse_args()
    if a.cmd == 'selftest':
        sys.exit(0 if selftest() else 4)
    if a.cmd == 'report':
        return report(a.model)
    sys.exit(run(a))


if __name__ == '__main__':
    main()
