#!/usr/bin/env python3
"""General bench (general-v1): does a model, or a harness setting, lose accuracy outside our own coding tasks?
Asked for on 2026-12-04 ("would the benches we have right now be enough to evaluate accuracy loss? ... add all you
recommend"; then "let's use those tests to improve the harness agentbox to the max first").

Fixed samples (benches/general/prepare.py, seeded): GSM8K math (150), HumanEval+ functions with their extra tests (80),
MMLU-Pro knowledge and reasoning, 15 per subject (210), IFEval instruction following, strict checks (150).

Two drivers:
  pi   (default) each item is one `pi -p` run with agentbox's harness parts for the model (as `agentbox` gives them), in
       the coding bench's sandbox (writes only in the item's folder, network only to the model): this measures what a
       person using agentbox gets, so harness settings can be compared (--env PI_KEEP_GOING_RULES=off, --thinking ...).
  api  the model alone through its OpenAI-style endpoint (no harness, no tools): for model changes (quantization,
       steering, edits), where the harness must not move.

    .venv/bin/python general_bench.py run --model ollama/inkling-2-mini:26b-a5b-iq3 --name agentbox-high
    .venv/bin/python general_bench.py run --model mlxvlm/inkling-2-mini-mlx-3bit --driver api --name bare --limit 20
    .venv/bin/python general_bench.py report            # every run side by side

A finished item keeps its result.json; a run started again with the same --name goes on where it stopped.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'benches'))
sys.path.insert(0, str(ROOT / 'benches' / 'general'))
import ifeval_checks  # noqa: E402

DATA = ROOT / 'benches' / 'general'
SUITES = ('gsm8k', 'humaneval', 'mmlu', 'ifeval')
LETTERS = 'ABCDEFGHIJ'
# HumanEval+'s tests are run in a sandbox: no network, writes only in the item's own temp folder
CODE_SANDBOX = '''(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath (param "TMP")) (literal "/dev/null"))
'''


def load(suite):
    with open(DATA / f'{suite}.jsonl') as f:
        return [json.loads(l) for l in f]


def prompt_for(suite, item):
    if suite == 'gsm8k':
        return item['question'] + '\n\nSolve it. End your reply with a last line of the form "Answer: <number>".'
    if suite == 'mmlu':
        opts = '\n'.join(f'{LETTERS[i]}. {o}' for i, o in enumerate(item['options']))
        return f'{item["question"]}\n\n{opts}\n\nPick the one correct option. End your reply with a last line of the form "Answer: <letter>".'
    if suite == 'humaneval':
        return ('Complete this Python function so it is correct for all valid inputs, including edge cases:\n\n```python\n'
                + item['prompt'] + '```\n\nReply with the whole function (with its imports) in one ```python code block.')
    return item['prompt']   # ifeval: the instruction as it is


# ---------- grading ----------

def last_number(text):
    m = re.findall(r'Answer:\s*\$?(-?[\d,]*\.?\d+)', text) or re.findall(r'(-?\d[\d,]*\.?\d*)', text)
    return m[-1].replace(',', '').rstrip('.') if m else None


def grade(suite, item, reply, folder):
    """(passed, detail) for one reply."""
    if suite == 'gsm8k':
        got = last_number(reply)
        try:
            return (got is not None and float(got) == float(item['answer'])), f'got {got}, want {item["answer"]}'
        except ValueError:
            return False, f'got {got!r}'
    if suite == 'mmlu':
        m = re.findall(r'Answer:\s*\(?([A-J])\b', reply) or re.findall(r'\b([A-J])\)?\s*$', reply.strip())
        got = m[-1] if m else None
        return got == item['answer'], f'got {got}, want {item["answer"]}'
    if suite == 'ifeval':
        res = ifeval_checks.check(item, reply)
        return all(ok for _, ok in res), '; '.join(f'{i}:{"ok" if ok else "FAIL"}' for i, ok in res)
    return run_humaneval(item, reply, folder)


def extract_code(reply, entry):
    blocks = re.findall(r'```(?:python|py)?\s*\n(.*?)```', reply, re.S)
    for b in reversed(blocks):
        if re.search(r'def\s+' + re.escape(entry) + r'\s*\(', b):
            return b
    return blocks[-1] if blocks else reply


def run_humaneval(item, reply, folder, code=None):
    code = code if code is not None else extract_code(reply, item['entry_point'])
    tmp = Path(tempfile.mkdtemp(prefix='he-', dir=folder))
    prog = tmp / 'check.py'
    prog.write_text(code + '\n\n' + item['test'] + f'\n\ncheck({item["entry_point"]})\n')
    prof = tmp / 'sb.sb'
    prof.write_text(CODE_SANDBOX)
    try:
        p = subprocess.run(['/usr/bin/sandbox-exec', '-f', str(prof), '-D', f'TMP={tmp.resolve()}', sys.executable, '-I', str(prog)],
                           cwd=tmp, capture_output=True, text=True, timeout=120, env={'PATH': '/usr/bin:/bin', 'TMPDIR': str(tmp) + '/'})
        ok = p.returncode == 0
        detail = 'tests pass' if ok else (p.stderr.strip().splitlines() or ['failed'])[-1][:200]
    except subprocess.TimeoutExpired:
        ok, detail = False, 'tests timed out (120 s)'
    shutil.rmtree(tmp, ignore_errors=True)
    return ok, detail


# ---------- drivers ----------

def pi_driver(args, home, exts, suite, item, folder):
    import agent_bench as AB
    ws = folder / 'workspace'
    shutil.rmtree(ws, ignore_errors=True)
    ws.mkdir(parents=True)
    key = f'general-{args.name}-{item["id"]}-{time.time_ns()}'.replace('/', '-')
    cmd = ['/usr/bin/sandbox-exec', '-f', str(AB.run_sandbox(home, args.model, key)), '-D', f'WORKSPACE={ws}', '-D', f'SESSIONS={home}',
           '-D', f'HOME={Path.home()}', '-D', f'REPO={ROOT}', 'pi', '-p', '--model', args.model, '--thinking', args.thinking, '--offline',
           '--no-session', '--no-approve', '--no-context-files', '--no-extensions', '--no-skills', '--no-prompt-templates',
           *[x for e in exts for x in ('-e', e)], '--mode', 'json', prompt_for(suite, item)]
    env = dict(os.environ, PI_OFFLINE='1', PI_CODING_AGENT_DIR=str(home), TMPDIR=str(AB.run_tmp(key)) + '/', **dict(args.env))
    env['AGENTBOX_DEADLINE'] = str(int(time.time() + args.limit_s))
    t0 = time.time()
    with open(folder / 'pi.jsonl', 'w') as so, open(folder / 'pi.stderr', 'w') as se:
        try:
            subprocess.run(cmd, cwd=ws, env=env, stdin=subprocess.DEVNULL, stdout=so, stderr=se, timeout=args.limit_s)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
    s = AB.summarize(folder / 'pi.jsonl')
    reply = s.get('final_text') or ''
    return reply, dict(wall_s=round(time.time() - t0, 1), timed_out=timed_out, out_tokens=s.get('output_tokens'),
                       tools=s.get('tool_calls'), turns=s.get('assistant_messages'))


def api_driver(args, base, suite, item, folder):
    body = {'model': args.model.split('/', 1)[1], 'messages': [{'role': 'user', 'content': prompt_for(suite, item)}],
            'max_tokens': args.max_tokens, 'temperature': 0, 'stream': False}
    if args.thinking:
        body['reasoning_effort'] = 'none' if args.thinking == 'off' else args.thinking
    t0 = time.time()
    req = urllib.request.Request(base + '/chat/completions', data=json.dumps(body).encode(), headers={'content-type': 'application/json'})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=args.limit_s))
        msg = r['choices'][0]['message']
        reply, usage, timed_out = msg.get('content') or '', r.get('usage') or {}, False
    except Exception as e:   # a timeout or a server error: an unanswered item
        reply, usage, timed_out = '', {}, 'timed out' in str(e).lower()
        (folder / 'error.txt').write_text(str(e))
    return reply, dict(wall_s=round(time.time() - t0, 1), timed_out=timed_out, out_tokens=usage.get('completion_tokens'))


def copy_extensions(paths, home):
    """The extensions copied into the bench's pi home, where the sandbox lets pi read them (it reads nothing else in the
    home folder: 2026-12-04, every harness item failed with EPERM on agentbox's own install). An extension inside an npm
    package is copied with its package (it imports from the package's node_modules), as agent_bench.py does."""
    out, copied = [], set()
    for e in paths:
        src = Path(e).expanduser().resolve()
        pkg = next((p for p in src.parents if (p / 'package.json').exists() and (p / 'node_modules').is_dir()), None)
        if pkg:
            dst = home / 'extensions-copy' / pkg.name
            if pkg not in copied:
                shutil.rmtree(dst, ignore_errors=True)
                shutil.copytree(pkg, dst, symlinks=True, ignore=shutil.ignore_patterns('.git', 'test', '__pycache__'))
                copied.add(pkg)
            out.append(str(dst / src.relative_to(pkg)))
        else:
            dst = home / 'extensions-copy' / src.parent.name
            shutil.copytree(src.parent, dst, dirs_exist_ok=True)
            out.append(str(dst / src.name))
    return out


# ---------- run and report ----------

def run(args):
    import agent_bench as AB, local_engines
    out = ROOT / 'results' / f'general-v1-{args.model.replace("/", "-").replace(":", "-")}-{args.name}'
    out.mkdir(parents=True, exist_ok=True)
    home = AB.pi_home()
    local_engines.add_providers(home / 'models.json')
    exts = []
    if args.driver == 'pi' and args.harness == 'agentbox':
        ab = shutil.which('agentbox') or str(Path.home() / '.local/bin/agentbox')
        h = json.loads(subprocess.run([ab, 'harness', '-m', args.model, '--json'], capture_output=True, text=True, check=True).stdout)
        exts = copy_extensions([e['path'] for e in h['extensions']], home)
    base = None
    if args.driver == 'api':
        prov = json.loads((home / 'models.json').read_text())['providers'][args.model.split('/', 1)[0]]
        base = prov['baseUrl'].rstrip('/')
    meta = dict(model=args.model, driver=args.driver, harness=args.harness if args.driver == 'pi' else 'none', thinking=args.thinking,
                env=dict(args.env), extensions=exts, limit_s=args.limit_s, started=time.strftime('%Y-%m-%dT%H:%M:%S'))
    (out / 'meta.json').write_text(json.dumps(meta, indent=1))
    suites = args.suites.split(',')
    for suite in suites:
        items = load(suite)
        if args.limit and args.limit < len(items):   # spread through the suite (MMLU-Pro is sorted by subject)
            items = [items[round(k * len(items) / args.limit)] for k in range(args.limit)]
        for i, item in enumerate(items, 1):
            folder = out / suite / item['id'].replace('/', '-')
            if (folder / 'result.json').exists():
                continue
            folder.mkdir(parents=True, exist_ok=True)
            if args.driver == 'pi':
                reply, stats = pi_driver(args, home, exts, suite, item, folder)
            else:
                reply, stats = api_driver(args, base, suite, item, folder)
            (folder / 'reply.txt').write_text(reply)
            code = None
            if suite == 'humaneval' and args.driver == 'pi':   # a solution the agent left in a file counts as well
                for f in sorted((folder / 'workspace').glob('*.py')):
                    if re.search(r'def\s+' + re.escape(item['entry_point']) + r'\s*\(', f.read_text(errors='replace')) and not re.search(r'```', reply):
                        code = f.read_text(errors='replace')
            passed, detail = run_humaneval(item, reply, folder, code) if suite == 'humaneval' else grade(suite, item, reply, folder)
            rec = dict(id=item['id'], suite=suite, passed=passed, detail=detail, **stats)
            (folder / 'result.json').write_text(json.dumps(rec, indent=1))
            print(f"[{suite} {i}/{len(items)}] {item['id']}: {'PASS' if passed else 'FAIL'} {stats.get('wall_s')}s "
                  f"{stats.get('out_tokens')} tok  {detail[:80]}", flush=True)
    print(json.dumps(summary(out)), flush=True)


def summary(out):
    s = {'run': out.name}
    for suite in SUITES:
        rs = [json.loads(f.read_text()) for f in (out / suite).glob('*/result.json')] if (out / suite).exists() else []
        if rs:
            s[suite] = dict(passed=sum(r['passed'] for r in rs), total=len(rs),
                            out_tokens=sum(r.get('out_tokens') or 0 for r in rs), wall_s=round(sum(r.get('wall_s') or 0 for r in rs)),
                            timeouts=sum(1 for r in rs if r.get('timed_out')))
    (out / 'summary.json').write_text(json.dumps(s, indent=1))
    return s


def report(args):
    rows = []
    for d in sorted((ROOT / 'results').glob('general-v1-*')):
        s = summary(d)
        cells = [f"{s[x]['passed']}/{s[x]['total']}" if x in s else '-' for x in SUITES]
        tok = sum(s[x]['out_tokens'] for x in SUITES if x in s)
        mins = sum(s[x]['wall_s'] for x in SUITES if x in s) / 60
        rows.append(f"| {d.name.removeprefix('general-v1-')} | " + ' | '.join(cells) + f" | {tok} | {mins:.0f} |")
    print('| run | GSM8K | HumanEval+ | MMLU-Pro | IFEval | output tokens | minutes |\n|---|---|---|---|---|---|---|\n' + '\n'.join(rows))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run')
    r.add_argument('--model', required=True)
    r.add_argument('--name', required=True, help='the variant, e.g. agentbox-high, rules-off, bare')
    r.add_argument('--driver', choices=('pi', 'api'), default='pi')
    r.add_argument('--harness', choices=('agentbox', 'bare'), default='agentbox', help='pi driver: agentbox\'s parts, or none')
    r.add_argument('--thinking', default='high')
    r.add_argument('--suites', default=','.join(SUITES))
    r.add_argument('--limit', type=int, default=0, help='only N items of each suite, spread through it (a quicker run)')
    r.add_argument('--limit-s', type=int, default=1200, help='seconds per item')
    r.add_argument('--max-tokens', type=int, default=32768, help='api driver: output cap per reply')
    r.add_argument('--env', action='append', default=[], type=lambda s: tuple(s.split('=', 1)), help='KEY=VALUE for pi (a harness setting)')
    sub.add_parser('report')
    a = p.parse_args()
    if a.cmd == 'run':
        if os.environ.get('GENERAL_BENCH_LOCK_HELD') != '1':   # a driver running several variants holds it for all of them
            lock = open(ROOT / '.bench.lock', 'w')   # one GPU job at a time, as the other benches
            import fcntl
            print('Waiting for .bench.lock (one GPU job at a time)…', flush=True)
            fcntl.flock(lock, fcntl.LOCK_EX)
        run(a)
    else:
        report(a)


if __name__ == '__main__':
    main()
