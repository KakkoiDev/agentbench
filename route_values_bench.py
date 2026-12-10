#!/usr/bin/env python3
"""Which classifier sorts requests into mini's routing values best (2026-12-09, owner: "make a series of tests to make
sure it routes to the proper model depending on the prompt. then we map the appropriate model to each routing value").

    .venv/bin/python route_values_bench.py --mini ~/Code/minimaton/main --model ollama/gemma4:e4b-mlx llamacpp/lfm2.5-8b-a1b-t02
    (--holdout: the held-out cases, never used to tune; --dry-run: the rules only, no model)

Cases: Minimaton's route_cases.py. Uses mini.py's own rules, prompt and answer parsing. Engine models (llamacpp/...)
are started here (local_engines) and asked on their OpenAI-compatible server. Per model: the classifier alone on every
case, rules then classifier (what mini does), per value, and decision time. Results: results/route-values/.
"""
import argparse, json, sys, tempfile, time, urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / 'benches'), str(ROOT)]
import dropbox_bench as D  # noqa: E402
import local_engines as LE  # noqa: E402


def engine_classifier(model):
    """mini.ask_classifier for an engine model: its local server, room for a thinking model to close its thinking."""
    port, name = LE.ENGINES[model.split('/', 1)[0]]['port'], LE.MODELS[model].get('id', model.split('/', 1)[1])

    def ask(_model, prompt, timeout=60):
        body = {'model': name, 'temperature': 0, 'max_tokens': 1500, 'reasoning_effort': 'none',
                'messages': [{'role': 'user', 'content': prompt}]}
        req = urllib.request.Request(f'http://127.0.0.1:{port}/v1/chat/completions', json.dumps(body).encode(),
                                     {'Content-Type': 'application/json', 'Authorization': 'Bearer local'})
        with urllib.request.urlopen(req, timeout=max(timeout, 120)) as r:
            return json.load(r)['choices'][0]['message'].get('content') or ''
    return ask


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mini', default=str(Path.home() / 'Code/minimaton/main'), help='the Minimaton checkout (mini.py, route_cases.py)')
    ap.add_argument('--model', nargs='*', default=['ollama/gemma4:e4b-mlx'])
    ap.add_argument('--holdout', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    mini_dir = Path(a.mini).expanduser()
    mini = D.load_mini(Path(tempfile.mkdtemp(prefix='route-values-')).resolve(), str(mini_dir / 'mini.py'))
    sys.path.insert(0, str(mini_dir))
    import route_cases as RC
    cases = RC.jobs(RC.HOLDOUT if a.holdout else RC.CASES)
    out = ROOT / 'results' / 'route-values'
    out.mkdir(parents=True, exist_ok=True)
    rules = [(v, how, j, mini.route_value_by_rule(j['text'], j['attachment'], j['ambient'])[0]) for v, how, j in cases]
    wrong = [(v, r, j['text'][:60]) for v, _, j, r in rules if r not in (None, v)]
    print(f"rules: {sum(r == v for v, _, _, r in rules)}/{len(rules)} decided right, {len(wrong)} wrong {wrong}", flush=True)
    if a.dry_run:
        return 3 if wrong else 0
    ollama_ask = mini.ask_classifier
    for model in a.model:
        stop = None
        if model.split('/', 1)[0] in LE.ENGINES and model in LE.MODELS:
            stop = LE.serve(model)
            mini.ask_classifier = engine_classifier(model)
        else:
            mini.ask_classifier = ollama_ask
        try:
            mini.route_value_by_model('hello', model)   # load the model before timing
            rows = []
            for (value, how, job), (_, _, _, rule) in zip(cases, rules):
                t = time.time()
                try:
                    clf, answer = mini.route_value_by_model(job['text'], model, job['history'])
                except Exception as e:
                    clf, answer = 'error', str(e)[:60]
                ms = round((time.time() - t) * 1000)
                both = rule or clf
                rows.append(dict(want=value, how=how, lang=job['lang'], text=job['text'][:200], rule=rule, clf=clf,
                                 answer=answer, both=both, ms=ms))
                print(f"{value:12} rule={str(rule):12} model={clf:12}{'✓' if clf == value else '✗'} "
                      f"both={both:12}{'✓' if both == value else '✗'} {ms:6}ms  {job['text'][:50]!r}", flush=True)
        finally:
            if stop:
                stop()
        per = defaultdict(lambda: [0, 0, 0])
        for r in rows:
            per[r['want']][0] += 1
            per[r['want']][1] += r['clf'] == r['want']
            per[r['want']][2] += r['both'] == r['want']
        ms = sorted(r['ms'] for r in rows)
        summary = dict(model=model, split='holdout' if a.holdout else 'dev', cases=len(rows),
                       classifier_alone=sum(r['clf'] == r['want'] for r in rows),
                       rules_then_classifier=sum(r['both'] == r['want'] for r in rows),
                       errors=sum(r['clf'] == 'error' for r in rows),
                       per_value={v: dict(of=n, classifier=c, both=b) for v, (n, c, b) in sorted(per.items())},
                       ms_median=ms[len(ms) // 2], ms_p95=ms[int(len(ms) * 0.95)])
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        name = model.replace('/', '-').replace(':', '-') + ('-holdout' if a.holdout else '')
        (out / f'{name}.json').write_text(json.dumps(dict(summary=summary, rows=rows), ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
