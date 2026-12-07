#!/usr/bin/env python3
"""Block Lang bench (2026-12-07): can a local model write Block Lang, the line-based UI language of Pi WorkStation's kit
(kit/block-lang, PR KakkoiDev/pi-local-harness#6), so the chat can draw a screen while the model writes it?

Each of the 20 requests in requests.json (a login form, a habit tracker, a settings page, a dashboard with a chart...)
goes to the model with Block Lang's generated prompt section (lang/prompt.mjs, ~1,200 tokens) as the system prompt.
grade.mjs parses the answer with Block Lang's own parser (lang/, a pinned copy) and scores it:
  valid lines      share of statement lines without an error
  components ok    share of component calls without a component error (unknown name, wrong or missing argument)
  elements found   the request's required elements present by role and label in what would be drawn
  score            0.6 elements + 0.25 valid lines + 0.15 components ok (0 when nothing draws); pass = draws, no
                   errors, every element found
Then one repair turn for an answer with errors (the parser's one-line hints go back; the model resends only the
broken lines, merged by name, as the kit's repair loop would): the repaired score is reported beside the first one.
Best possible result (bench practice): thinking on (reasoning_effort high where the server takes it), no time pressure.

    cd ~/Code/colibri-poc
    .venv/bin/python benches/block-lang/run.py MODEL [--effort high|low|none] [--only ID,ID] [--no-repair] [--dry-run]
        MODEL: an Ollama tag (inkling-2-mini:26b-a5b-iq3) or an engine id from benches/local_engines.py
    .venv/bin/python benches/block-lang/run.py report        the table of every model run so far
    queue (a GPU job, never run directly beside other benches):
    .venv/bin/python results/bench_queue.py add script "benches/block-lang/run.py MODEL"

Writes results/block-lang/<model>.json (a rerun replaces it) and results/block-lang/README.md (the table).
Check the grader without a model: node benches/block-lang/grade.mjs --validate
"""
import json, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'benches'))
OUT = ROOT / 'results/block-lang'
MAX_TOKENS = 32768
ITEM_TIMEOUT = 1800
REPAIR = ('These lines of your Block Lang program did not work:\n{hints}\n\n'
          'Write only the corrected lines (same names, one statement per line) in a ```ui block. '
          'A line with an existing name replaces it.')


def node(*args, stdin=None):
    r = subprocess.run(['node', str(HERE / 'grade.mjs'), *args], input=stdin, capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise RuntimeError(f'grade.mjs {" ".join(args)} failed: {r.stderr.strip()[:500]}')
    return r.stdout


def grade(items):
    return json.loads(node(stdin=json.dumps({'items': items})))['items']


def requests():
    return json.loads((HERE / 'requests.json').read_text())['requests']


def slug(model):
    return model.replace('/', '-').replace(':', '-')


def server(model):
    import quick_check as Q   # its Server: Ollama or a local engine, streamed chat, unload when done
    return Q.Server(model)


def ask(srv, system, messages, effort):
    try:
        r = srv.stream([{'role': 'system', 'content': system}] + messages, MAX_TOKENS, effort=effort, timeout=ITEM_TIMEOUT)
        return dict(output=r['content'], reasoning_chars=len(r['reasoning']), seconds=r['total'], ttft=r['ttft'],
                    prompt_tokens=r['prompt_tokens'], completion_tokens=r['completion_tokens'])
    except Exception as e:
        return dict(output='', error=str(e)[:300], seconds=None)


def run(model, effort='high', only=None, repair=True):
    reqs = [r for r in requests() if not only or r['id'] in only]
    system = node('--prompt')
    srv = server(model)
    srv.start()
    items = []
    try:
        srv.stream([{'role': 'user', 'content': 'Say OK.'}], 20, effort='none', timeout=900)   # loads the model
        for q in reqs:
            first = ask(srv, system, [{'role': 'user', 'content': q['ask']}], effort)
            g = grade([{'id': q['id'], 'output': first['output']}])[0]
            item = dict(id=q['id'], ask=q['ask'], answer=first, grade=g)
            if repair and g['hints'] and first['output']:
                fix = ask(srv, system, [{'role': 'user', 'content': q['ask']}, {'role': 'assistant', 'content': first['output']},
                                        {'role': 'user', 'content': REPAIR.format(hints=g['hints'])}], effort)
                merged = first['output'].rstrip() + '\n' + fix['output']
                item['repair'] = dict(answer=fix, grade=grade([{'id': q['id'], 'output': merged}])[0])
            items.append(item)
            print(f"{q['id']:16} score {g['score']:.3f} pass {g['pass']!s:5} errors {g['errors']:2}"
                  + (f" -> repaired {item['repair']['grade']['score']:.3f}" if 'repair' in item else '')
                  + f"  {first.get('seconds')}s", flush=True)
    finally:
        srv.stop()
    res = dict(model=model, date=time.strftime('%F %T'), effort=effort, max_tokens=MAX_TOKENS, repair=repair,
               prompt_chars=len(system), summary=summarize(items), items=items)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f'{slug(model)}.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
    report()
    return res


def summarize(items):
    n = len(items) or 1
    mean = lambda f: round(sum(f(i) for i in items) / n, 3)
    final = lambda i: i['repair']['grade'] if 'repair' in i else i['grade']
    secs = [i['answer']['seconds'] for i in items if i['answer'].get('seconds')]
    return dict(n=len(items), passed=sum(i['grade']['pass'] for i in items), score=mean(lambda i: i['grade']['score']),
                valid_lines=mean(lambda i: i['grade']['valid_lines']), components_ok=mean(lambda i: i['grade']['components_ok']),
                found=mean(lambda i: i['grade']['found'] / i['grade']['must']), rendered=sum(i['grade']['rendered'] for i in items),
                errors=sum(i['grade']['errors'] for i in items),
                repaired_passed=sum(final(i)['pass'] for i in items), repaired_score=mean(lambda i: final(i)['score']),
                mean_seconds=round(sum(secs) / len(secs), 1) if secs else None,
                completion_tokens=sum(i['answer'].get('completion_tokens') or 0 for i in items))


def report():
    rows = []
    for f in sorted(OUT.glob('*.json')):
        d = json.loads(f.read_text())
        s = d['summary']
        rows.append(f"| {d['model']} | {d['date'][:10]} | {d['effort']} | {s['passed']}/{s['n']} | {s['score']:.3f} | {s['valid_lines']:.2f} "
                    f"| {s['components_ok']:.2f} | {s['found']:.2f} | {s['rendered']}/{s['n']} | {s['errors']} | {s['repaired_passed']}/{s['n']} "
                    f"| {s['repaired_score']:.3f} | {s['mean_seconds']} | {s['completion_tokens']} |")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'README.md').write_text(
        '# Block Lang bench\n\nbenches/block-lang/run.py: 20 UI requests, Block Lang\'s prompt section as the system prompt, graded by '
        'Block Lang\'s parser (benches/block-lang/grade.mjs). score = 0.6 elements found + 0.25 valid lines + 0.15 components ok '
        '(0 when nothing draws); pass = draws, no errors, every required element. "repaired": after one turn with the parser\'s hints.\n\n'
        '| Model | Date | Effort | Pass | Score | Valid lines | Components ok | Elements found | Drew | Errors | Repaired pass | Repaired score | s/answer | Output tokens |\n'
        '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n' + '\n'.join(rows) + '\n')
    print((OUT / 'README.md').read_text())


def dry_run(model, effort, only, repair):
    import local_engines as LE
    reqs = [r for r in requests() if not only or r['id'] in only]
    system = node('--prompt')
    engine = model.split('/', 1)[0]
    if engine in LE.ENGINES and model in LE.MODELS:
        where = f"engine {engine} on 127.0.0.1:{LE.ENGINES[engine]['port']} (started for the run, stopped after), id {LE.MODELS[model]['id']}"
    else:
        where = f"Ollama on 127.0.0.1:11434, model {model.split('/', 1)[1] if model.startswith('ollama/') else model} (unloaded after)"
    print(f'model     {model}\nserver    {where}\neffort    {effort}, max_tokens {MAX_TOKENS}, {ITEM_TIMEOUT}s per answer'
          f'\nrepair    {"one turn with the parser hints for an answer with errors" if repair else "off"}'
          f'\nprompt    lang/prompt.mjs section, {len(system)} characters (~{len(system) // 3} tokens)'
          f'\nrequests  {len(reqs)}: {", ".join(r["id"] for r in reqs)}'
          f'\nwrites    {OUT / (slug(model) + ".json")} and {OUT / "README.md"}'
          f'\nqueue     .venv/bin/python results/bench_queue.py add script "benches/block-lang/run.py {model}"'
          '\ngrader    node benches/block-lang/grade.mjs --validate:')
    print(node('--validate'), end='')
    print('dry run: no request was sent, no model was loaded')


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        sys.exit(__doc__)
    if a[0] == 'report':
        return report()
    model = a[0]
    effort = a[a.index('--effort') + 1] if '--effort' in a else 'high'
    effort = None if effort == 'default' else effort
    only = set(a[a.index('--only') + 1].split(',')) if '--only' in a else None
    repair = '--no-repair' not in a
    if only and not only <= {r['id'] for r in requests()}:
        sys.exit(f'unknown request ids: {", ".join(sorted(only - {r["id"] for r in requests()}))}')
    if '--dry-run' in a:
        return dry_run(model, effort, only, repair)
    run(model, effort, only, repair)


if __name__ == '__main__':
    main()
