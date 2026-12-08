#!/usr/bin/env python3
"""Smoke and quick hardening for one model (2026-12-08, owner: "make sure all our models are smoked and go through
hardening for quick estimation"; docs/25-think-less-training-bench.md).

    .venv/bin/python benches/harden.py MODEL [--dry-run]
    queue: .venv/bin/python results/bench_queue.py add script "benches/harden.py MODEL"

1. Smoke: benches/quick_check.py, the full check if the model has none, only the parallel-work test if its check is
   from before that test existed.
2. Quick hardening: think-less-v1 dev items (1 seed, or the seeds of an existing baseline) with each technique the
   model's engine allows, one config at a time; a config already run is not run again:
     every engine   baseline, concise (a short-reasoning rule in the system prompt)
     llama.cpp      cap-4k (thinking closed at ~4k tokens), nothink, nowait (logit bias on "Wait", "Hmm", ...)
                    fanout-k4-m1 when the server takes 4 requests at once (short-m@k: one task on all slots)
     per model      effort-low where the template takes reasoning_effort (TwIL)
3. The keep rule picks the techniques that cut thinking without costing accuracy; the best one is written to
   profiles/<model>.json (read by think-proxy) with every config's numbers. Combinations and the held-out
   confirmation are the full training bench's job, not this quick estimate.

Exit 3 when a run says nothing about the model (setup or harness errors), as the other benches.
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'benches'), str(ROOT)]
import local_engines as LE, think_less as TL   # noqa: E402

PY = str(ROOT / '.venv/bin/python')
PROFILES = ROOT / 'profiles'
CONCISE = ('Think efficiently: reason only as much as the task needs, do not re-check steps that are already settled, '
           'do not restate the problem, then give the answer.')
SAMPLING = {   # the model card's settings (Ollama Modelfiles carry their own)
    'llamacpp/twil-8b': {'temperature': 1.0, 'top_p': 0.95},
    'llamacpp/twil-8b-iq3m': {'temperature': 1.0, 'top_p': 0.95},
    'llamacpp/lfm2.5-8b-a1b': {'temperature': 0.2},
    'llamacpp/flint-1.1-q3': {'temperature': 1.0, 'top_p': 0.95, 'top_k': 20},
}
EXTRA = {   # techniques only some templates have
    'llamacpp/twil-8b': {'effort-low': {'chat_template_kwargs': {'reasoning_effort': 'low'}}},
    'llamacpp/twil-8b-iq3m': {'effort-low': {'chat_template_kwargs': {'reasoning_effort': 'low'}}},
}


def slug(model):
    return model.replace('/', '-').replace(':', '-')


def slots(model):
    m = LE.MODELS.get(model) or {}
    args = m.get('args', [])
    return int(args[len(args) - 1 - args[::-1].index('-np') + 1]) if model.startswith('llamacpp/') and '-np' in args else 1


def configs(model):
    s = SAMPLING.get(model) or {}
    base = {'sampling': s} if s else {}
    out = {'baseline': ({}, None), 'concise': ({'system_append': CONCISE}, None)}
    if model.startswith('llamacpp/'):
        out |= {'cap-4k': ({'think': {'cap_tokens': 4000}}, None), 'nothink': ({'think': {'nothink': True}}, None),
                'nowait': ({'logit_bias': {'Wait': -3, ' Wait': -3, ' Hmm': -3, ' Alternatively': -3}}, None)}
        if slots(model) >= 4:
            out['fanout-k4-m1'] = ({'fanout': {'k': 4, 'm': 1}}, 1)   # one item at a time: its 4 branches take every slot
    out |= {k: (v, None) for k, v in (EXTRA.get(model) or {}).items()}
    return {k: (base | v, par) for k, (v, par) in out.items()}


def smoke(model):
    path = ROOT / 'results/quick-check' / f'{slug(model)}.json'
    if path.exists() and 'parallel' in json.loads(path.read_text()):
        return 0
    flag = ['--parallel-only'] if path.exists() else []
    print(f'smoke: quick_check {model} {" ".join(flag)}', flush=True)
    return subprocess.run([PY, 'benches/quick_check.py', model, *flag], cwd=ROOT).returncode


def write_profile(model):
    d = TL.OUT / slug(model)
    runs = {p.stem: json.loads(p.read_text()) for p in d.glob('*.json') if '.' not in p.stem}
    base = runs.get('baseline')
    if not base:
        return None
    table, kept = {}, []
    for name, r in runs.items():
        s = r['summary']
        row = dict(passed=f"{s['passed']}/{s['of']}", thinking_chars=s['thinking_chars'], mean_seconds=s['mean_seconds'], seeds=r['seeds'])
        if name != 'baseline' and r['seeds'] == base['seeds']:
            ok, acc, cut = TL.keep(base, r)
            row |= dict(keep=ok, items_vs_baseline=acc, thinking_cut=round(cut, 2))
            if ok:
                kept.append((cut, acc, name))
        table[name] = row
    best = max(kept, default=None)
    prof = dict(model=model, made='benches/harden.py (quick: dev items, no held-out check yet)', best=best and best[2],
                kept=[k[2] for k in sorted(kept, reverse=True)], configs=table,
                profile=runs[best[2]]['profile'] if best else base['profile'])
    PROFILES.mkdir(exist_ok=True)
    path = PROFILES / f'{slug(model)}.json'
    old = json.loads(path.read_text()) if path.exists() else {}
    if old.get('pinned'):   # chosen by the owner: the run's numbers are kept beside it, the profile is not replaced
        prof = old | dict(configs=table, kept=prof['kept'], best_measured=prof['best'])
    path.write_text(json.dumps(prof, indent=1))
    return prof


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dry = '--dry-run' in sys.argv
    if len(args) != 1:
        sys.exit(__doc__)
    model = args[0]
    if not dry:
        rc = smoke(model)
        if rc:
            print(f'smoke failed (exit {rc})', flush=True)
            return rc if rc == 3 else 1
    have = TL.OUT / slug(model) / 'baseline.json'
    seeds = json.loads(have.read_text())['seeds'] if have.exists() and not dry else 1
    for name, (prof, par) in configs(model).items():
        if (TL.OUT / slug(model) / f'{name}.json').exists() and not dry:
            continue
        cmd = [PY, 'benches/think_less.py', 'run', model, '--config', name, '--set', json.dumps(prof), '--seeds', str(seeds)]
        cmd += ['--parallel', str(par)] if par else []
        cmd += ['--dry-run'] if dry else []
        print('harden:', name, flush=True)
        rc = subprocess.run(cmd, cwd=ROOT).returncode
        if rc:
            print(f'{name} failed (exit {rc})', flush=True)
            return rc
        if dry:
            break   # one config proves the pipeline
    if not dry:
        p = write_profile(model)
        print(json.dumps(dict(model=model, best=p and p['best'], kept=p and p['kept'])), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
