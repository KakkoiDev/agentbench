#!/usr/bin/env python3
"""Smoke and quick hardening for one model (2026-12-08, owner: "make sure all our models are smoked and go through
hardening for quick estimation"; docs/25-think-less-training-bench.md).

    .venv/bin/python benches/harden.py MODEL [--seeds=N] [--only=config,config] [--no-ladder] [--dry-run]
    queue: .venv/bin/python results/bench_queue.py add script "benches/harden.py MODEL"

1. Smoke: benches/quick_check.py, the full check if the model has none, else only the parts its check lacks (the
   parallel-work test, the placement check: where its weights and graph run).
1b. The agent ladder: benches/ladder.py (1- to 5-minute agent tasks, climbed until a rung is not passed; harness
   signals and model quirks per failure in results/ladder/<model>.json). Skipped with --no-ladder or when the model has
   a ladder summary already.
2. Quick hardening: think-less-v1 dev items (1 seed, or the seeds of an existing baseline) with each technique the
   model's engine allows, one config at a time; a config already run is not run again:
     every engine   baseline, concise (a short-reasoning rule in the system prompt)
     llama.cpp      cap-4k / cap-2k / cap-1k (thinking closed at that many tokens), nothink, nowait (logit bias on
                    "Wait", "Hmm", ...); fanout-k4-m1 and fanout-k4-m1-cap-2k when the server takes 4 requests at once
                    (short-m@k: one task on all slots)
     per model      effort-low where the template takes reasoning_effort (TwIL)
3. The speed stage: the most accurate config again with fan-out (when the server has 4 slots) and on each faster
   variant of the same model (SPEED_VARIANTS: a smaller file, speculative decoding), at the same seeds.
4. The profile is the config with the most items right, and among those the fastest (owner, 2026-12-08: "i want best
   speed while having best accuracy"); it is written to profiles/<model>.json (think-proxy --profile reads it) with every
   config's numbers and the doc-25 keep rule's verdicts. Combinations and the held-out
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
# The speed stage's other ways to serve the same model: a smaller file of the same weights, or speculative decoding
# (the same answers, written faster). Only what is on disk; a variant that loses an item is not used.
SPEED_VARIANTS = {
    'llamacpp/twil-8b': ['llamacpp/twil-8b-iq3m'],
    'llamacpp/flint-1.1-q3': ['llamacpp/flint-1.1-q3-ngram'],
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
        out |= {'cap-4k': ({'think': {'cap_tokens': 4000}}, None), 'cap-2k': ({'think': {'cap_tokens': 2000}}, None),
                'cap-1k': ({'think': {'cap_tokens': 1000}}, None), 'nothink': ({'think': {'nothink': True}}, None),
                'nowait': ({'logit_bias': {'Wait': -3, ' Wait': -3, ' Hmm': -3, ' Alternatively': -3}}, None)}
        if slots(model) >= 4:
            out['fanout-k4-m1'] = ({'fanout': {'k': 4, 'm': 1}}, 1)   # one item at a time: its 4 branches take every slot
            out['fanout-k4-m1-cap-2k'] = ({'fanout': {'k': 4, 'm': 1}, 'think': {'cap_tokens': 2000}}, 1)
    out |= {k: (v, None) for k, v in (EXTRA.get(model) or {}).items()}
    return {k: (base | v, par) for k, (v, par) in out.items()}


def smoke_steps(path):
    """The quick_check runs a model still needs: the full check, or the parts added since its check (the parallel test,
    2026-12-08; where the weights and graph run, 2026-12-11)."""
    if not path.exists():
        return [[]]
    r = json.loads(path.read_text())
    return [flag for key, flag in (('parallel', ['--parallel-only']), ('placement', ['--placement-only'])) if key not in r]


def smoke(model):
    rc = 0
    for flag in smoke_steps(ROOT / 'results/quick-check' / f'{slug(model)}.json'):
        print(f'smoke: quick_check {model} {" ".join(flag)}', flush=True)
        rc = subprocess.run([PY, 'benches/quick_check.py', model, *flag], cwd=ROOT).returncode or rc
    return rc


def runs_of(model):
    """The think-less runs of the model and of its speed variants (name -> run, with the served model)."""
    out = {}
    for m in [model] + SPEED_VARIANTS.get(model, []):
        for p in (TL.OUT / slug(m)).glob('*.json'):
            if '.dry-run' in p.name or '.held' in p.name:
                continue
            r = json.loads(p.read_text())
            if m != model and '@' not in p.stem:
                continue   # the variant's own hardening runs are its own business
            out[p.stem if m == model else f'{p.stem} [{m}]'] = r | {'serve': m}
    return out


def ranked(model):
    runs = runs_of(model)
    base = runs.get('baseline')
    if not base:
        return None, runs, []
    same = [(n, r) for n, r in runs.items() if r['seeds'] == base['seeds'] and r['summary']['errors'] * 4 < r['summary']['of']]
    # the owner, 2026-12-08: "i want best speed while having best accuracy": the most items right, then the fastest
    return base, runs, sorted(same, key=lambda nr: (-nr[1]['summary']['passed'], nr[1]['summary']['mean_seconds']))


def pick(model):
    """(config name, profile) of the model's own most accurate, fastest config (the speed stage starts from it)."""
    _, _, order = ranked(model)
    own = [(n, r) for n, r in order if r['serve'] == model and '+fanout' not in n]
    return (own[0][0], own[0][1]['profile']) if own else None


def write_profile(model):
    base, runs, order = ranked(model)
    if not base:
        return None
    table, kept = {}, []
    for name, r in runs.items():
        s = r['summary']
        row = dict(passed=f"{s['passed']}/{s['of']}", thinking_chars=s['thinking_chars'], mean_seconds=s['mean_seconds'],
                   seeds=r['seeds'], serve=r['serve'])
        if name != 'baseline' and r['seeds'] == base['seeds']:
            ok, acc, cut = TL.keep(base, r)
            row |= dict(keep=ok, items_vs_baseline=acc, thinking_cut=round(cut, 2))
            if ok:
                kept.append((cut, acc, name))
        table[name] = row
    name, r = order[0]
    prof = dict(model=model, made='benches/harden.py (dev items; no held-out check yet)', rule='most items right, then fastest',
                best=name, serve=r['serve'], kept=[k[2] for k in sorted(kept, reverse=True)], configs=table, profile=r['profile'])
    PROFILES.mkdir(exist_ok=True)
    (PROFILES / f'{slug(model)}.json').write_text(json.dumps(prof, indent=1))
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
    # The agent ladder (2026-12-10, owner: "i want to have this kind of model hardening for every new models to detect
    # harness issues and model quirks quickly"): 1- to 5-minute agent tasks, climbed until a rung is not passed; its
    # report sorts every failure into harness signals and model quirks (benches/ladder.py, docs/26-recipes.md 5.0).
    if not dry and '--no-ladder' not in sys.argv and not (ROOT / 'results/ladder' / f'{slug(model)}.json').exists():
        print(f'ladder: {model}', flush=True)
        rc = subprocess.run([PY, 'benches/ladder.py', model], cwd=ROOT).returncode
        if rc:
            print(f'ladder failed (exit {rc}); hardening goes on', flush=True)
    have = TL.OUT / slug(model) / 'baseline.json'
    seeds = json.loads(have.read_text())['seeds'] if have.exists() and not dry else 1
    for a in sys.argv[1:]:
        if a.startswith('--seeds='):
            seeds = int(a.split('=', 1)[1])
    only = next((a.split('=', 1)[1].split(',') for a in sys.argv[1:] if a.startswith('--only=')), None)
    def run(target, name, prof, par):
        if (TL.OUT / slug(target) / f'{name}.json').exists() and not dry:
            return 0
        cmd = [PY, 'benches/think_less.py', 'run', target, '--config', name, '--set', json.dumps(prof), '--seeds', str(seeds)]
        cmd += ['--parallel', str(par)] if par else []
        cmd += ['--dry-run'] if dry else []
        print('harden:', target, name, flush=True)
        rc = subprocess.run(cmd, cwd=ROOT).returncode
        if rc:
            print(f'{name} failed (exit {rc})', flush=True)
        return rc

    for name, (prof, par) in configs(model).items():
        if only and name not in only:
            continue
        rc = run(model, name, prof, par)
        if rc:
            return rc
        if dry:
            return 0   # one config proves the pipeline
    # The speed stage (owner, 2026-12-08: "i want best speed while having best accuracy", "make this part of hardening
    # techniques"): the most accurate config again with fan-out on the server's slots, and on each faster variant of the
    # model, at the same seeds; the profile then takes the most accurate of all, the fastest among equals.
    best = pick(model)
    if best and '--no-speed' not in sys.argv:
        name, prof = best
        if slots(model) >= 4 and 'fanout' not in prof and name != 'baseline':
            rc = run(model, f'{name}+fanout', prof | {'fanout': {'k': 4, 'm': 1}}, 1)
            if rc:
                return rc
        for v in SPEED_VARIANTS.get(model, []):
            if not Path(LE.MODELS[v]['path']).exists():
                print(f'speed: {v} is not on disk, skipped', flush=True)
                continue
            rc = run(v, f'{name}@{model.split("/", 1)[1]}', prof, 1 if 'fanout' in prof else None)
            if rc:
                return rc
    if not dry:
        p = write_profile(model)
        print(json.dumps(dict(model=model, best=p and p['best'], serve=p and p['serve'], kept=p and p['kept'])), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
