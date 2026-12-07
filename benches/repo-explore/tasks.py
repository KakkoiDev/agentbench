"""repo-explore: finding your way in a big real repository (React, Saleor), without and with a repo-graph tool.

Asked for on 2026-12-06 ("add repo mapping tools ... and repo exploration benches, with and without the repo graph. Use
Reactjs as example and big open source e-commerce repo"). The agent gets a whole repository at a pinned commit (no .git,
no node_modules) and a question; it writes answer.json. Nothing is built or run. Four kinds of question:

  a  locate a definition from a description (not its name)     answer: symbols   1 point if the gold symbol is in the top 5
  b  every file that calls a function / reads a flag             answer: files     10 * F1 over the top 20 files
  c  a call path as an ordered list of functions                 answer: order     10 * LCS / max(len)
  d  bug localization from a real issue's text                   answer: files     10 * F1 over the top 5 files

The gold answers are in gold.json next to this file (the sandbox keeps this folder unreadable); see README.md for how
they were mined. The two arms (plain search vs the repo-graph tool) are agent_bench runs with and without the tool's
extension; the tasks are answerable by plain grep/find/read.

    .venv/bin/python benches/repo-explore/tasks.py setup       # clone the repos (blobless) and build the snapshots
    .venv/bin/python benches/repo-explore/tasks.py validate    # gold answers score full marks, empty answers 0
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES, SNAPSHOTS = HERE / 'sources', HERE / 'snapshots'
SANDBOX = HERE / 'sandbox.sb'
GOLD = json.loads((HERE / 'gold.json').read_text())
REPOS = GOLD['repos']
TOP = {'a': 5, 'b': 20, 'd': 5}
# the graph arm (agent_bench --harness agentbox-graph): the repo-graph tool writes its graph in the run's own temp folder
ENV = {'AGENTBOX_GRAPH_DIR': '{tmp}/repo-graph'}

FORMAT = {
    'a': '{"symbols": ["path/to/file::Name", ...]}  (ranked, best first; only the first 5 count)',
    'b': '{"files": ["path/to/file", ...]}  (only the first 20 count; precision counts as much as recall)',
    'c': '{"order": ["functionName", ...]}  (bare function names, in call order)',
    'd': '{"files": ["path/to/file", ...]}  (ranked, most likely first; only the first 5 count, and precision counts as '
         'much as recall: list only the files you believe the fix must change)',
}
ASK = ("You are in a checkout of {name} ({desc}) at commit {sha12}; the repository root is the current folder. "
       "Nothing needs to be built, installed or run: read and search the code.\n\n{question}\n\n"
       "Write your answer to answer.json in the current folder as {fmt}. Paths are relative to the repository root.")


def snapshot(repo):
    return SNAPSHOTS / f"{repo}-{REPOS[repo]['commit'][:12]}"


def _task(t):
    r = REPOS[t['repo']]
    return dict(t, area=f"{t['repo']}: {t['type']} {t['id']}", files={},
                instruction=ASK.format(name=r['name'], desc=r['desc'], sha12=r['commit'][:12], question=t['question'],
                                       fmt=FORMAT[t['type']]))


TASKS = {t['id']: _task(t) for t in GOLD['tasks']}


def setup():
    """Blobless clones of the repos and a snapshot (git archive, so no history) of each pinned commit."""
    for repo, r in REPOS.items():
        src = SOURCES / repo
        if not src.exists():
            SOURCES.mkdir(parents=True, exist_ok=True)
            subprocess.run(['git', 'clone', '--filter=blob:none', '--no-checkout', r['url'], str(src)], check=True)
        snap = snapshot(repo)
        if snap.exists():
            continue
        tmp = snap.with_name(snap.name + '.tmp')
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        # fetch the commit's blobs in one go (a blobless clone would otherwise fetch them one by one)
        subprocess.run(['git', '-C', str(src), '-c', 'advice.detachedHead=false', 'checkout', '-q', r['commit']], check=True)
        arc = subprocess.Popen(['git', '-C', str(src), 'archive', r['commit']], stdout=subprocess.PIPE)
        subprocess.run(['tar', '-x', '-C', str(tmp)], stdin=arc.stdout, check=True)
        assert arc.wait() == 0
        for rel in r.get('remove', []):   # files that tell about fixes made after the pinned commit
            p = tmp / rel
            shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
        tmp.rename(snap)
        print(f'{snap.name}: {sum(1 for _ in snap.rglob("*") if _.is_file())} files')


def write_files(task, dest):
    snap = snapshot(task['repo'])
    if not snap.exists():
        setup()
    # APFS clone: a whole repository in a second, sharing blocks with the snapshot until written
    subprocess.run(['cp', '-c', '-R', f'{snap}/.', str(dest)], check=True)


def diff(task, workspace):
    """What the agent changed (agent_bench's own diff would print the whole repository as added): new or changed files."""
    snap, out = snapshot(task['repo']), []
    for p in sorted(Path(workspace).rglob('*')):
        if not p.is_file() or '.agentbox' in p.parts or '__pycache__' in p.parts:
            continue
        rel = p.relative_to(workspace)
        s = snap / rel
        if not s.exists():
            text = p.read_text(errors='replace') if p.stat().st_size < 200_000 else '(large file)\n'
            out.append(f'--- /dev/null\n+++ b/{rel}\n' + ''.join('+' + l for l in text.splitlines(keepends=True)))
        elif s.stat().st_size != p.stat().st_size or s.read_bytes() != p.read_bytes():
            out.append(f'changed: {rel}\n')
    return '\n'.join(out)


# ---- scoring

def norm(path, repo=None):
    p = str(path).strip().replace('\\', '/')
    if '/workspace/' in p:
        p = p.split('/workspace/', 1)[1]
    while p.startswith('./'):
        p = p[2:]
    p = p.lstrip('/')
    if repo and '/' in p:   # a leading repository folder (react/..., saleor-b2782842a8d6/...); Saleor's own package is saleor/
        first, rest = p.split('/', 1)
        snap = snapshot(repo)
        if first.startswith(repo + '-') or (first == repo and not (snap / p).exists() and (snap / rest).exists()):
            p = rest
    return p


def _sym(s, repo):
    s = str(s)
    path, _, name = s.rpartition('::') if '::' in s else ('', '', s)
    name = re.sub(r'\(.*$', '', name.strip())
    return norm(path, repo), name


def _sym_ok(ans, gold, repo):
    (ap, an), (gp, gn) = _sym(ans, repo), _sym(gold, repo)
    return ap == gp and (an == gn or an.endswith('.' + gn))   # Class.method is fine for a method


def _lcs(a, b):
    m = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            m[i + 1][j + 1] = m[i][j] + 1 if x == y else max(m[i][j + 1], m[i + 1][j])
    return m[-1][-1]


def _load(workspace):
    p = Path(workspace, 'answer.json')
    if not p.exists():
        return None, 'no answer.json'
    try:
        a = json.loads(p.read_text())
    except (ValueError, UnicodeDecodeError) as e:
        return None, f'answer.json is not valid JSON: {e}'
    if not isinstance(a, dict):
        return None, 'answer.json is not a JSON object'
    return a, ''


def _list(a, key):
    v = a.get(key, [])
    return [x for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []


def score(task, answer):
    """(passed, total, report) for an answer dict (or None)."""
    kind, repo, g = task['type'], task['repo'], task['gold']
    total = 1 if kind == 'a' else 10
    if answer is None:
        return 0, total, 'no valid answer'
    if kind == 'a':
        syms = _list(answer, 'symbols')
        rank = next((i + 1 for i, s in enumerate(syms) if any(_sym_ok(s, x, repo) for x in g['symbols'])), None)
        ok = rank is not None and rank <= TOP['a']
        return int(ok), 1, f"gold {g['symbols'][0]}: rank {rank or 'not listed'} of {len(syms)}"
    if kind == 'c':
        order = [re.sub(r'\(.*$', '', x.rpartition('::')[2].strip()).rpartition('.')[2] for x in _list(answer, 'order')]
        lcs = _lcs(order, g['order'])
        frac = lcs / max(len(order), len(g['order']))
        return round(10 * frac), 10, f"LCS {lcs}, answer {len(order)} names, gold {len(g['order'])}: {frac:.2f}\nanswer: {order}"
    files, seen = [], set()
    for f in _list(answer, 'files'):
        n = norm(f, repo)
        if n not in seen:
            seen.add(n)
            files.append(n)
    top = files[:TOP[kind]]
    gold = {norm(x) for x in g['files']}
    hit = [f for f in top if f in gold]
    prec = len(hit) / len(top) if top else 0.0
    rec = len(hit) / len(gold)
    f1 = 2 * prec * rec / (prec + rec) if hit else 0.0
    acc = int(bool(hit))
    first = next((i + 1 for i, f in enumerate(files) if f in gold), None)
    rep = (f"precision {prec:.2f}, recall {rec:.2f}, F1 {f1:.2f}, Acc@{TOP[kind]} {acc}, first gold at rank {first}\n"
           f"missed: {sorted(gold - set(top))}\nwrong: {[f for f in top if f not in gold]}")
    return round(10 * f1), 10, rep


def run_hidden(task, workspace):
    answer, err = _load(workspace)
    passed, total, rep = score(task, answer)
    return passed, total, (err + '\n' if err else '') + rep


def run_visible(workspace):
    """Shape check of answer.json only (it says nothing about correctness)."""
    a, err = _load(workspace)
    if a is None:
        return False, err
    keys = [k for k in ('files', 'symbols', 'order') if k in a]
    if not keys:
        return False, 'answer.json has none of "files", "symbols", "order"'
    bad = [k for k in keys if not isinstance(a[k], list) or not all(isinstance(x, str) for x in a[k])]
    if bad:
        return False, f'not a list of strings: {bad}'
    missing = [f for f in _list(a, 'files') if not Path(workspace, norm(f)).is_file()]
    msg = ', '.join(f'{k}: {len(a[k])}' for k in keys)
    return not missing, msg + (f'\nfiles that do not exist: {missing[:10]}' if missing else '')


def validate():
    """Every gold answer scores full marks (and points at files and names that exist in the snapshot); an empty one 0."""
    bad = 0
    for tid, t in TASKS.items():
        g, snap, probs = t['gold'], snapshot(t['repo']), []
        gold_answer = {'symbols': g.get('symbols', [])[:1], 'files': g.get('files', []), 'order': g.get('order', [])}
        p, tot, rep = score(t, gold_answer)
        if p != tot:
            probs.append(f'gold scores {p}/{tot}: {rep}')
        for empty in (None, {}, {'files': [], 'symbols': [], 'order': []}):
            if score(t, empty)[0] != 0:
                probs.append(f'empty answer {empty!r} scores > 0')
        for f in g.get('files', []):
            if not (snap / f).is_file():
                probs.append(f'gold file missing from snapshot: {f}')
        for s in g.get('symbols', []):
            path, name = _sym(s, t['repo'])
            if not (snap / path).is_file() or not re.search(rf'\b{re.escape(name.rpartition(".")[2])}\b', (snap / path).read_text()):
                probs.append(f'gold symbol not found: {s}')
        print(f"{'FAIL' if probs else 'ok  '} {tid} ({t['type']}): {'; '.join(probs)}")
        bad += bool(probs)
    counts = {}
    for t in TASKS.values():
        counts[(t['repo'], t['type'])] = counts.get((t['repo'], t['type']), 0) + 1
    print(' '.join(f'{r}-{k}: {n}' for (r, k), n in sorted(counts.items())))
    print(f'{len(TASKS) - bad}/{len(TASKS)} tasks valid')
    return bad


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'validate'
    if cmd == 'setup':
        setup()
    else:
        sys.exit(1 if validate() else 0)
