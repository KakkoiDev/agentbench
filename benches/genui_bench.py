#!/usr/bin/env python3
"""genui-v1: which generative-UI format a local model writes best (2026-12-08, owner: "bench on flint only. a2ui also has
option a2ui express for massive token savings, the agent writes shorthand and the server generates the code").

Three formats (and a plain-HTML baseline), each with its own official SDK writing the system prompt and checking the answer (benches/genui-v1/node):
  a2ui-json     Google A2UI 1.0, the JSON messages themselves (@a2ui/agent Direct JSON, basic v1.0 catalog)
  a2ui-express  A2UI 1.0 Express: the model writes shorthand, the SDK compiles it into the same JSON (@a2ui/agent)
  openui        Thesys OpenUI Lang with its built-in library (@openuidev/lang-core parser, @openuidev/react-ui library)
  html          vanilla, the baseline (owner: "add a vanilla bench with no openui or a2ui to compare"): a plain HTML fragment
                with its own CSS and JS, checked with parse5; every inline script must compile

Ten UI requests, the same for every format. For each answer:
  valid      the format's own parser/compiler takes it without an error (OpenUI: no errors, no unresolved or dropped
             statements; A2UI: parseResponse accepts it, which checks it against the catalog and schema)
  content    the UI has what was asked: its labels (strings) and kinds of component (an input, a button with an action...)
  tokens     Flint's own output tokens (eval_count; with thinking on, that includes the thinking) and o200k tokens of the UI
             code; for A2UI also the size of the compiled JSON, so Express's saving shows
  seconds
A failed answer gets one repair turn with the checker's error (as an agent loop would): first-try and after-repair results.
Thinking off and on, separately.

    cd ~/Code/colibri-poc
    .venv/bin/python benches/genui_bench.py [MODEL] [--think off|on|both] [--only TASK,...] [--formats F,...]
    .venv/bin/python benches/genui_bench.py report
    .venv/bin/python benches/genui_bench.py regrade     check and grade the saved answers again (after a checker fix)
    .venv/bin/python benches/genui_bench.py selftest    the grader on hand-written correct answers (also before every run)
    .venv/bin/python benches/genui_bench.py MODEL --dry-run   the whole bench with a fake model answering the gold answers
    queue: .venv/bin/python results/bench_queue.py add script "benches/genui_bench.py flint-1.1:40b-ud-q3_k_xl"

Writes results/genui-v1/<model>.json (each answer, kept as the run goes) and results/genui-v1/README.md.
"""
import json, re, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import bench_env   # noqa: E402
NODE_DIR = ROOT / 'benches/genui-v1/node'
OUT = ROOT / 'results/genui-v1'
OLLAMA = 'http://127.0.0.1:11434'
FORMATS = ('a2ui-json', 'a2ui-express', 'openui', 'html')
TIMEOUT = 600
MAX_TOKENS = {'off': 8000, 'on': 24000}
SAMPLES = 1   # --samples N: each request N times (2026-12-08: one run of 10 tasks cannot tell 1-2 tasks from noise)
DRY = False   # --dry-run: the fake model (gold answers), results to <model>.dry-run.json, no GPU

# Kinds of component, per format (A2UI basic catalog v1.0; OpenUI's built-in library).
KINDS = {
    'input':  ({'TextField', 'DateTimeInput', 'ChoicePicker', 'CheckBox', 'Slider'},
               {'Input', 'TextArea', 'Select', 'DatePicker', 'Slider', 'CheckBoxGroup', 'RadioGroup', 'SwitchGroup', 'Chips', 'OptionCards'}),
    'text_area': ({'TextField'}, {'TextArea', 'Input'}),
    'checkbox': ({'CheckBox', 'ChoicePicker'}, {'CheckBoxGroup', 'SwitchGroup', 'CheckBoxItem', 'SwitchItem'}),
    'toggle':  ({'CheckBox', 'ChoicePicker'}, {'SwitchGroup', 'SwitchItem', 'CheckBoxGroup', 'CheckBoxItem'}),
    'choice':  ({'ChoicePicker'}, {'Select', 'RadioGroup', 'CheckBoxGroup', 'Chips', 'OptionCards', 'SwitchGroup'}),
    'date':    ({'DateTimeInput'}, {'DatePicker'}),
    'slider':  ({'Slider'}, {'Slider'}),
    'image':   ({'Image'}, {'Image', 'ImageBlock', 'ImageGallery', 'ImageText', 'ImageTextLarge'}),
    'tabs':    ({'Tabs'}, {'Tabs'}),
    'button':  ({'Button'}, {'Button', 'IconButton', 'ListItem'}),   # an OpenUI ListItem with an action is clickable (found by the selftest)
}

# id, request, strings that must appear (regex, case ignored), kinds that must appear, at least this many actions
TASKS = [
    ('contact', 'A contact form: name, email, a multi-line message, and a "Send" button that submits what was typed.',
     ['name', 'e-?mail', 'message', 'send'], ['input', 'button'], 1),
    ('login', 'A sign-in screen: email and password fields, a "Remember me" checkbox and a "Sign in" button.',
     ['e-?mail', 'password', 'remember me', 'sign in'], ['input', 'checkbox', 'button'], 1),
    ('weather', 'A weather card for Lyon: 14°C, light rain now, and a 3-day forecast: Tue 12°C, Wed 15°C, Thu 17°C.',
     ['lyon', '14', 'rain', 'tue', 'wed', 'thu', '12', '15', '17'], [], 0),
    ('todo', 'A to-do list with these items, each with a checkbox: "Buy milk" (done), "Call the bank", "Book dentist", '
             '"Renew passport"; below it a text field and an "Add task" button.',
     ['buy milk', 'call the bank', 'book dentist', 'renew passport', 'add task'], ['checkbox', 'input', 'button'], 1),
    ('booking', 'A restaurant booking form: a date, a time, the party size (1 to 8 people) and a "Book table" button.',
     ['date', 'time', 'party|people|guests', 'book table'], ['date', 'button'], 1),
    ('product', 'A product card: image https://example.com/trail-runner-2.jpg, "Trail Runner 2", ¥12,800, a size choice '
                '(24, 25, 26, 27, 28) and an "Add to cart" button.',
     ['trail runner 2', '12,800|12800', 'add to cart', '24', '28', r'trail-runner-2\.jpg'], ['image', 'choice', 'button'], 1),
    ('settings', 'A settings screen with three tabs: "Profile" (a display-name field and a "Save" button), "Notifications" '
                 '(on/off toggles for email and push) and "Privacy" (a toggle "Show my profile publicly").',
     ['profile', 'notifications', 'privacy', 'display name', 'save', 'push', 'publicly'], ['tabs', 'input', 'toggle', 'button'], 1),
    ('expenses', 'An expense summary for November: Rent ¥85,000; Groceries ¥23,450; Transport ¥9,800; Phone ¥3,300; '
                 'Gym ¥7,000; Total ¥128,550; and an "Export CSV" button.',
     ['rent', 'groceries', 'transport', 'phone', 'gym', '85,000|85000', '23,450|23450', '128,550|128550', 'export csv'], ['button'], 1),
    ('flights', 'Flight results Tokyo to Osaka, three options each with a "Select" button: ANA 08:00-09:10 ¥14,200; '
                'JAL 09:30-10:40 ¥13,900; Peach 11:15-12:30 ¥6,480.',
     ['ana', 'jal', 'peach', '08:00', '09:30', '11:15', '14,200|14200', '13,900|13900', '6,480|6480', 'select'], ['button'], 3),
    ('survey', 'A short survey: a 1-10 rating slider, "What did you like?" with options Speed, Price and Support (any number '
               'can be picked), a comment box and a "Submit" button.',
     ['what did you like', 'speed', 'price', 'support', 'comment', 'submit'], ['slider', 'choice', 'input', 'button'], 1),
]


def node(cmd, fmt, stdin=None):
    r = subprocess.run(['node', 'check.mjs', cmd, fmt], cwd=NODE_DIR, input=stdin, capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError(r.stderr[-2000:])
    return r.stdout


def chat(model, messages, think):
    body = dict(model=model, messages=messages, stream=False, think=think == 'on', keep_alive='30m',
                options=dict(num_predict=MAX_TOKENS[think]))
    req = urllib.request.Request(OLLAMA + '/api/chat', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            d = json.load(r)
    except Exception as e:   # a timeout counts as a failed answer
        return dict(content='', thinking='', seconds=round(time.time() - t, 1), error=f'{type(e).__name__}: {e}')
    m = d.get('message') or {}
    return dict(content=m.get('content') or '', thinking=m.get('thinking') or '', seconds=round(time.time() - t, 1),
                eval_count=d.get('eval_count'), prompt_eval_count=d.get('prompt_eval_count'), done_reason=d.get('done_reason'))


def grade(task, fmt, chk):
    _, _, strings, kinds, actions = task
    i = 1 if fmt == 'openui' else 0   # check.mjs names vanilla HTML's elements the A2UI way
    text = '\n'.join(chk.get('strings') or []).lower()
    types = set(chk.get('types') or [])
    missing = [s for s in strings if not re.search(s, text, re.I)]
    missing += [f'kind:{k}' for k in kinds if not types & KINDS[k][i]]
    if (chk.get('actions') or 0) < actions:
        missing.append(f'actions:{chk.get("actions") or 0}<{actions}')
    need = len(strings) + len(kinds) + (1 if actions else 0)
    return dict(content=round(1 - len(missing) / need, 3) if chk.get('renders') else 0.0, missing=missing)


def gold(fmt, task_id):
    """The hand-written correct answer (benches/genui_gold.py); A2UI JSON is the Express one compiled by A2UI's SDK."""
    import genui_gold
    if fmt == 'a2ui-json':
        return node('compile', 'a2ui-express', genui_gold.EXPRESS[task_id])
    return genui_gold.GOLD[fmt][task_id]


def selftest(formats=FORMATS):
    """Every gold answer must pass its checker and score 1.0, or the grader is wrong and no model run starts
    (2026-12-08: the grader skipped strings in lists and script data, and under-scored OpenUI and HTML)."""
    bad = []
    for fmt in formats:
        for task in TASKS:
            chk = json.loads(node('check', fmt, gold(fmt, task[0])))
            g = grade(task, fmt, chk)
            if not chk.get('valid') or g['content'] < 1:
                bad.append(f"{fmt} {task[0]}: valid {chk.get('valid')} {chk.get('error') or ''} content {g['content']} missing {g['missing']}")
    for b in bad:
        print('GRADER SELFTEST FAILED:', b, flush=True)
    if not bad:
        print(f'grader selftest ok: {len(formats) * len(TASKS)} gold answers pass and score 1.0', flush=True)
    return not bad


def fake_chat(model, messages, think):
    """--dry-run's model: the gold answer for the request, instantly (no GPU)."""
    task = next(t for t in TASKS if t[1] == messages[1]['content'])
    fmt = fake_chat.format
    return dict(content=gold(fmt, task[0]), thinking='(dry run)', seconds=0.0, eval_count=0, prompt_eval_count=0, done_reason='stop')


def run_one(model, fmt, system, task, think):
    messages = [dict(role='system', content=system), dict(role='user', content=task[1])]
    rec = dict(task=task[0], format=fmt, think=think, tries=[])
    for attempt in range(2):
        r = chat(model, messages, think) if not DRY else (setattr(fake_chat, 'format', fmt) or fake_chat(model, messages, think))
        chk = json.loads(node('check', fmt, r['content'])) if r['content'] else dict(valid=False, renders=False,
                                                                                     error=r.get('error') or 'empty answer')
        g = grade(task, fmt, chk)
        rec['tries'].append(dict(answer=r['content'], **{k: v for k, v in r.items() if k not in ('thinking', 'content')},
                                 thinking_chars=len(r['thinking']),
                                 check={k: v for k, v in chk.items() if k not in ('strings',)}, **g))
        if chk.get('valid') or 'error' in r:
            break
        messages += [dict(role='assistant', content=r['content']),
                     dict(role='user', content=f'Your answer did not pass the checker:\n{chk.get("error")}\n'
                                               'Answer again with the whole corrected UI, following the format rules.')]
    first, last = rec['tries'][0], rec['tries'][-1]
    rec['out_of_budget'] = any(t.get('done_reason') == 'length' or 'timed out' in str(t.get('error', '')) for t in rec['tries'])
    rec['thinking_chars'] = sum(t.get('thinking_chars') or 0 for t in rec['tries'])
    rec.update(valid_first=bool(first['check'].get('valid')), valid=bool(last['check'].get('valid')),
               content_first=first['content'], content=last['content'], seconds=round(sum(t['seconds'] for t in rec['tries']), 1),
               out_tokens=sum(t.get('eval_count') or 0 for t in rec['tries']))
    return rec


def run(model, thinks, only, formats):
    if not selftest(formats):
        sys.exit(4)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / (re.sub(r'[^\w.-]+', '-', model) + ('.dry-run' if DRY else '') + '.json')
    data = json.loads(path.read_text()) if path.exists() else dict(model=model, results=[])
    done = {(r['task'], r['format'], r['think'], r.get('sample', 0)) for r in data['results']}
    try:   # the model loaded and all on the GPU, and what this run was measured on (kept per run)
        env = bench_env.require(None if DRY else model)
    except (bench_env.SetupError, OSError) as e:
        print(f'SETUP PROBLEM, nothing run (exit {bench_env.SETUP_EXIT}): {e}', flush=True)
        sys.exit(bench_env.SETUP_EXIT)
    data.setdefault('envs', []).append(env)
    for think in thinks:
        for fmt in formats:   # one format after another, so the server reuses the cached system prompt
            system = node('prompt', fmt)
            for sample, task in [(n, t) for n in range(SAMPLES) for t in TASKS]:
                if (only and task[0] not in only) or (task[0], fmt, think, sample) in done:
                    continue
                rec = run_one(model, fmt, system, task, think)
                rec['when'] = time.strftime('%Y-%m-%d %H:%M')
                rec['sample'] = sample
                data['results'].append(rec)
                path.write_text(json.dumps(data, indent=1, ensure_ascii=False))
                t = rec['tries'][-1]
                print(f"{think:3} {fmt:12} {task[0]:9} valid {rec['valid_first']}/{rec['valid']} content {rec['content']:.2f} "
                      f"{rec['seconds']}s out {rec['out_tokens']} ui {t['check'].get('ui_tokens')} "
                      f"{(t['check'].get('error') or '')[:120]}", flush=True)
    report()


def regrade():
    """The saved answers through the current checker and grading (2026-12-08: lists and script data were not read)."""
    tasks = {t[0]: t for t in TASKS}
    for path in sorted(OUT.glob('*.json')):
        if path.name.endswith('.dry-run.json'):
            continue
        d = json.loads(path.read_text())
        for rec in d['results']:
            for t in rec['tries']:
                if not t.get('answer'):
                    continue
                chk = json.loads(node('check', rec['format'], t['answer']))
                t['check'] = {k: v for k, v in chk.items() if k != 'strings'}
                t.update(grade(tasks[rec['task']], rec['format'], chk))
            first, last = rec['tries'][0], rec['tries'][-1]
            rec.update(valid_first=bool(first['check'].get('valid')), valid=bool(last['check'].get('valid')),
                       content_first=first['content'], content=last['content'])
        path.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    report()


def report():
    rows = []
    for path in sorted(OUT.glob('*.json')):
        if path.name.endswith('.dry-run.json'):
            continue
        d = json.loads(path.read_text())
        for think in ('off', 'on'):
            for fmt in FORMATS:
                rs = [r for r in d['results'] if r['format'] == fmt and r['think'] == think]
                if not rs:
                    continue
                ok = [r for r in rs if r['valid']]
                ui = [r['tries'][-1]['check'].get('ui_tokens') for r in ok if r['tries'][-1]['check'].get('ui_tokens')]
                js = [r['tries'][-1]['check'].get('compiled_json_tokens') for r in ok if r['tries'][-1]['check'].get('compiled_json_tokens')]
                avg = lambda xs: round(sum(xs) / len(xs)) if xs else None
                per = {}   # valid per sample: the spread shows whether a difference is more than noise
                for r in rs:
                    per.setdefault(r.get('sample', 0), []).append(r['valid'])
                spread = '' if len(per) < 2 else f" ({min(sum(v) for v in per.values())}-{max(sum(v) for v in per.values())} per sample)"
                rows.append(f"| {d['model']} | {think} | {fmt} | {sum(r['valid_first'] for r in rs)}/{len(rs)} | "
                            f"{len(ok)}/{len(rs)}{spread} | {sum(r['content'] for r in rs) / len(rs):.2f} | {avg(ui)} | {avg(js) or '-'} | "
                            f"{avg([r['out_tokens'] for r in rs])} | {avg([r.get('thinking_chars') or sum(t.get('thinking_chars') or 0 for t in r['tries']) for r in rs])} | "
                            f"{sum(1 for r in rs if r.get('out_of_budget', any(t.get('done_reason') == 'length' for t in r['tries'])))} | "
                            f"{avg([r['seconds'] for r in rs])} |")
    text = ('# genui-v1: A2UI JSON vs A2UI Express vs OpenUI Lang vs plain HTML\n\nWritten by benches/genui_bench.py; see its docstring.\n\n'
            '| model | thinking | format | valid first try | valid after 1 repair | content (0-1) | UI tokens (o200k) | '
            'compiled A2UI JSON tokens | model output tokens | thinking chars | out of budget | seconds |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n' + '\n'.join(rows) + '\n')
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'README.md').write_text(text)
    print(text)


def main():
    a = sys.argv[1:]
    if a[:1] == ['report']:
        return report()
    if a[:1] == ['regrade']:
        return regrade()
    if a[:1] == ['selftest']:
        sys.exit(0 if selftest() else 4)
    opt = lambda name, default: a[a.index(name) + 1] if name in a else default
    global DRY, SAMPLES
    DRY = '--dry-run' in a
    SAMPLES = int(opt('--samples', '1'))
    model = next((x for x in a if not x.startswith('--') and x not in (opt('--think', ''), opt('--only', ''), opt('--formats', ''), opt('--samples', ''))),
                 'flint-1.1:40b-ud-q3_k_xl')
    think = opt('--think', 'both')
    run(model, ('off', 'on') if think == 'both' else (think,), set(filter(None, opt('--only', '').split(','))),
        tuple(filter(None, opt('--formats', ','.join(FORMATS)).split(','))))


if __name__ == '__main__':
    main()
