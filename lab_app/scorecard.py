"""Every model against every bench, from the result folders themselves (added 2026-12-03, when the lab app became
agentbench: "the dashboard still shows the GLM project, not your current work").

The older screens read the GLM-era benches only (quality, coding-v1, agentic-v1); the benches run since then (agentic
v2-v6, arena, the assistant suites, vision, media, music code, Penpot) never showed. This reads every bench's own
result format, keeps every run, and gives each model x bench cell its best run (the benches measure each model's best
possible result), how many runs there were and their spread, and whether a run of it is going or queued now.

Formats read:
  agent_bench.py   results/<bench>-<name>/meta.json + <task>/result.json (solved)   agentic-*, arena-*, media-*, penpot-*, music-code-*
  dropbox_bench.py results/dropbox-{mini,family}-*/results.json (summary passed/total)
  vision_bench.py  results/vision-v*-*/results.json (rows correct)
  glm_bench.py     results/glm-bench-*/ (answers *__style__config.json, correct)    quality, coding-v1, coding-v2
"""
import json, re, subprocess, threading, time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / 'results'

# bench id -> (group, short label, what it is). Benches found on disk but not listed here go to "Other".
BENCHES = [
    ('agentic-v1', 'Coding agent', 'v1', '5 small repos to fix or extend with its own tools, hidden tests'),
    ('agentic-v2', 'Coding agent', 'v2', 'Agentic coding, second set'),
    ('agentic-v3', 'Coding agent', 'v3', 'Agentic coding, third set'),
    ('agentic-v4', 'Coding agent', 'v4', '5 harder repos (calculator, ICS recurrence, JSON patch...), hidden tests'),
    ('agentic-v5', 'Coding agent', 'v5', '15 tasks, hidden tests'),
    ('agentic-v6', 'Coding agent', 'v6', '8 tasks, hidden tests'),
    ('arena-analysis-v1', 'Coding agent', 'analysis', 'Analyse game replays and report findings'),
    ('mini-en', 'Assistant', 'mini en', "mini's English requests: files, notes, staying silent when not asked"),
    ('mini-lang', 'Assistant', 'mini ja/fr', "mini's Japanese and French requests"),
    ('family', 'Assistant', 'family', 'Family assistant jobs, standard suite'),
    ('family-hard', 'Assistant', 'hard', 'Family assistant jobs, hard suite'),
    ('family-expert', 'Assistant', 'expert', 'Family assistant jobs, expert suite'),
    ('vision-v1', 'Vision', 'v1', 'Reading images: OCR, charts, scenes'),
    ('vision-v2', 'Vision', 'v2', 'Vision, second set'),
    ('vision-v3', 'Vision', 'v3', 'Vision, third set'),
    ('music-code-v1', 'Media and design', 'music code', 'Write songs as SuperCollider code'),
    ('media-v1', 'Media and design', 'media v1', 'Images and music through ComfyUI'),
    ('media-v2', 'Media and design', 'media v2', 'Media, second set'),
    ('penpot-v1', 'Media and design', 'penpot v1', 'Design screens in Penpot through its MCP'),
    ('penpot-v2', 'Media and design', 'penpot v2', 'Penpot, second set'),
    ('arena-v4', 'Games', 'arena v4', 'Write a game bot; it plays the hall of fame'),
    ('arena-v4-open', 'Games', 'arena open', 'Arena v4 with the ten best bots readable'),
    ('arena-v3', 'Games', 'arena v3', 'Older game-bot bench'),
    ('arena-v2', 'Games', 'arena v2', 'Older game-bot bench'),
    ('coding-v1', 'Quick tests', 'coding', '18 coding prompts, hidden tests, no tools'),
    ('coding-v2', 'Quick tests', 'coding v2', 'Coding prompts, second set'),
    ('quality', 'Quick tests', 'quality', '24 everyday prompts: facts, maths, logic, small code'),
]
BENCH_IDS = [b[0] for b in BENCHES]
AGENT_PREFIX = re.compile(r'^(agentic-v\d+|arena-analysis-v\d+|arena-v\d+(?:-open)?|media-v\d+|penpot-v\d+|music-code-v\d+)-(.+)$')
CODING_PROMPTS = 'benches/coding-v1.json'


def _json(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def canon(model):
    """One name per model: 'ollama/x' and 'x' are the same Ollama model."""
    model = (model or '').strip()
    return model[len('ollama/'):] if model.startswith('ollama/') else model


HOSTED = ('deepseek/', 'claude/', 'openai/', 'anthropic/', 'google/')
ENGINES = ('mtplx/', 'omlx/', 'mlxlm/', 'ds4/', 'slotstream/')   # local engines other than Ollama


def family_of(model):
    """(family, variant): quantizations and engines of one model share a family. 'inkling-2-mini:26b-a5b-iq3' ->
    ('inkling-2-mini:26b-a5b', 'iq3'); 'qwen3.8:27b-mlx' -> ('qwen3.8:27b', 'mlx'); 'mtplx/qwen3.8-27b-bare' ->
    ('qwen3.8:27b', 'mtplx bare'). Hosted models are their own family."""
    if model.startswith(ENGINES):
        eng, rest = model.split('/', 1)
        m = re.match(r'^(.*?)-(\d+b)(?:-(.*))?$', rest.split(':')[0])
        if m:
            return f'{m.group(1)}:{m.group(2)}', ' '.join(x for x in (eng, m.group(3) or '') if x)
        return rest, eng
    if ':' not in model or model.startswith(HOSTED) or model.startswith('hf.co/'):
        return model, ''
    name, tag = model.split(':', 1)
    parts = tag.split('-')
    size = [p for p in parts if re.fullmatch(r'[ae]?\d+(\.\d+)?[bm]', p)]
    rest = [p for p in parts if p not in size]
    return name + (':' + '-'.join(size) if size else ''), '-'.join(rest) or 'default'


def _date(meta, folder):
    for k in ('started', 'finished'):
        v = meta.get(k)
        if isinstance(v, str) and v[:4].isdigit():
            return v[:16].replace('T', ' ')
    try:
        return datetime.fromtimestamp(folder.stat().st_mtime).strftime('%Y-%m-%d %H:%M')
    except OSError:
        return ''


def _setup(meta):
    c = meta.get('conditions') or {}
    bits = []
    if c.get('mode') or meta.get('mode'):
        bits.append(c.get('mode') or meta.get('mode'))
    th = meta.get('thinking') or c.get('thinking_asked')
    if th:
        bits.append('thinking ' + str(th))
    harness = meta.get('harness')
    if isinstance(harness, dict):
        bits.append('agentbox ' + str(harness.get('version', '')) if harness.get('profiles') else 'harness')
    elif isinstance(harness, str):
        bits.append(harness)
    elif meta.get('bench', '').startswith(('agentic', 'arena', 'media', 'penpot', 'music')):
        bits.append('bare pi')
    if meta.get('extension') or meta.get('extensions'):
        bits.append('+ extension')
    return ' · '.join(bits)


def _agent_runs():
    out = []
    for d in RESULTS.iterdir():
        if not d.is_dir() or not AGENT_PREFIX.match(d.name):
            continue
        meta = _json(d / 'meta.json', {})
        if not meta.get('bench') or not meta.get('model'):
            continue
        rs = [_json(p, {}) for p in d.glob('*/result.json')]
        rs = [r for r in rs if r]
        if not rs:
            continue
        out.append(dict(bench=meta['bench'], model=canon(meta['model']), score=sum(1 for r in rs if r.get('solved')), total=len(rs),
                        date=_date(meta, d), setup=_setup(meta), run=d.name, finished=(d / 'DONE').exists() or bool(meta.get('ended')),
                        timeouts=sum(1 for r in rs if r.get('timed_out')),
                        seconds=round(sum(r.get('wall_s') or 0 for r in rs) / len(rs)) if rs else None,
                        tasks=[dict(task=r.get('task') or '', ok=bool(r.get('solved')), passed=r.get('hidden_passed'), of=r.get('hidden_total'))
                               for r in sorted(rs, key=lambda r: str(r.get('task')))]))
    return out


def _dropbox_runs():
    out = []
    for d in RESULTS.glob('dropbox-*'):
        if 'stream' in d.name or not d.is_dir():
            continue   # expert-stream: engine experiments with made-up model names
        res = _json(d / 'results.json', {})
        s = res.get('summary') or {}
        if not s.get('total') or not s.get('model'):
            continue
        rows = res.get('rows') or []
        if s.get('job') == 'mini':
            lang = '-lang-' in d.name or any(re.match(r'^(ja|fr)-', str(r.get('id', ''))) for r in rows)
            bench = 'mini-lang' if lang else 'mini-en'
        elif s.get('job') == 'family':
            bench = 'family-hard' if d.name.startswith('dropbox-family-hard-') else 'family-expert' if d.name.startswith('dropbox-family-expert-') else 'family'
        else:
            continue
        out.append(dict(bench=bench, model=canon(s['model']), score=s.get('passed', 0), total=s['total'], date=_date({}, d / 'results.json'),
                        setup=('tools by ' + canon(s['tools_model'])) if s.get('tools_model') else (s.get('tag') or ''), run=d.name, finished=True,
                        seconds=s.get('seconds_per_request') or s.get('seconds_per_job'),
                        tasks=[dict(task=r.get('id', ''), ok=bool(r.get('ok'))) for r in rows]))
    return out


def _vision_runs():
    out = []
    for d in RESULTS.glob('vision-v*'):
        res = _json(d / 'results.json', {})
        rows = res.get('rows') or []
        if not res.get('bench') or not rows:
            continue
        out.append(dict(bench=res['bench'], model=canon(res.get('model')), score=sum(1 for r in rows if r.get('correct')), total=len(rows),
                        date=_date(res, d), setup='thinking ' + str(res.get('think', '?')), run=d.name, finished=True,
                        size_gb=round(res['ollama_size_mib'] / 1024, 1) if res.get('ollama_size_mib') else None,
                        tasks=[dict(task=r.get('id', ''), ok=bool(r.get('correct'))) for r in rows]))
    return out


def _glm_runs():
    """glm_bench: one run per folder and answer setting (style x config)."""
    out = []
    for d in RESULTS.glob('glm-bench-*'):
        meta = _json(d / 'meta.json', {})
        model = meta.get('ollama_model')
        if not model:
            continue
        prompts = meta.get('prompts') or ''
        bench = 'coding-v1' if prompts == CODING_PROMPTS else 'coding-v2' if 'coding-v2' in prompts else 'quality'
        groups = {}
        for f in d.glob('*__*__*.json'):
            r = _json(f, {})
            if r.get('correct') is None:
                continue
            groups.setdefault((r.get('style', '?'), r.get('config', '?')), []).append(r)
        for (style, config), recs in groups.items():
            out.append(dict(bench=bench, model=canon(model), score=sum(1 for r in recs if r['correct']), total=len(recs), date=_date(meta, d),
                            setup=f'{config} · {style}', run=d.name, finished=True,
                            tasks=[dict(task=r.get('id') or r.get('prompt_id') or '', ok=bool(r['correct'])) for r in recs]))
    return out


def known_sizes():
    """Download sizes of models no longer installed, as the published site records them."""
    d = _json(ROOT / 'site' / 'data' / 'local-ai' / 'summary.json', {})
    return (d.get('about') or {}).get('model_download_gb') or {}


def ollama_sizes():
    """Model -> size in GB, from `ollama list` (what the model takes in memory, roughly)."""
    try:
        lines = subprocess.run(['ollama', 'list'], capture_output=True, text=True, timeout=10).stdout.splitlines()[1:]
    except (OSError, subprocess.SubprocessError):
        return {}
    out = {}
    for l in lines:
        m = re.match(r'^(\S+)\s+\S+\s+([\d.]+)\s*(GB|MB)', l)
        if m:
            out[m.group(1)] = round(float(m.group(2)) / (1024 if m.group(3) == 'MB' else 1), 1)
    return out


_cache = dict(at=0, data=None)
_lock = threading.Lock()


def runs(max_age=30):
    """Every run of every bench (cached for max_age seconds: the scan reads a few thousand small files)."""
    with _lock:
        if _cache['data'] is None or time.time() - _cache['at'] > max_age:
            rs = []
            for f in (_agent_runs, _dropbox_runs, _vision_runs, _glm_runs):
                try:
                    rs += f()
                except Exception as e:   # one unreadable format must not hide the others
                    rs.append(dict(error=f'{f.__name__}: {e}'))
            _cache.update(at=time.time(), data=[r for r in rs if 'error' not in r], errors=[r['error'] for r in rs if 'error' in r])
        return _cache['data'], _cache.get('errors', [])


def _ratio(r):
    return r['score'] / r['total'] if r['total'] else 0


def bench_of_job(desc):
    """A queue job's bench, from its description ('agentic-v4 agentbox', 'mini en', 'family hard', 'vision-v1 think on')."""
    d = (desc or '').lower()
    for a, b in (('mini en', 'mini-en'), ('mini lang', 'mini-lang'), ('family standard', 'family'), ('family hard', 'family-hard'),
                 ('family expert', 'family-expert')):
        if d.startswith(a):
            return b
    first = d.split(' ')[0]
    return first if first in BENCH_IDS or AGENT_PREFIX.match(first + '-x') else None


def live_cells(queue_status, lab_queue):
    """(model, bench) -> 'running' | 'queued' | 'failed', from the bench queue and the lab's own queue."""
    out = {}
    if queue_status and queue_status.get('running'):
        for j in queue_status.get('jobs', []):
            b = bench_of_job(j.get('desc'))
            st = j.get('state')
            if b and st in ('running', 'pending'):
                out[(canon(j.get('model')), b)] = 'running' if st == 'running' else 'queued'
    for it in (lab_queue or {}).get('items', []):
        a = it.get('args') or {}
        if it.get('kind') == 'best' and a.get('bench') and a.get('model'):
            out.setdefault((canon(a['model']), a['bench']), 'queued')
    return out


def scorecard(queue_status=None, lab_queue=None):
    all_runs, errors = runs()
    sizes, old_sizes = ollama_sizes(), known_sizes()
    cells, models, found = {}, {}, set()
    for r in all_runs:
        found.add(r['bench'])
        key = (r['model'], r['bench'])
        c = cells.setdefault(key, dict(runs=[]))
        c['runs'].append(r)
        models.setdefault(r['model'], {}).setdefault('size_gb', r.get('size_gb'))
    for (m, b), c in cells.items():
        rs = sorted(c['runs'], key=lambda r: r['date'] or '')
        full = [r for r in rs if r['total'] >= max(x['total'] for x in rs)] or rs   # a run cut short is not a best result
        best = max(full, key=lambda r: (_ratio(r), r['date'] or ''))
        ratios = [_ratio(r) for r in full]
        c.update(model=m, bench=b, score=best['score'], total=best['total'], pct=round(100 * _ratio(best)), best_run=best['run'],
                 best_setup=best['setup'], n=len(rs), low=round(100 * min(ratios)), high=round(100 * max(ratios)),
                 last=rs[-1]['date'], last_run=rs[-1]['run'], last_score=f"{rs[-1]['score']}/{rs[-1]['total']}",
                 runs=[{k: v for k, v in r.items() if k != 'tasks'} for r in rs[::-1]])
    live = live_cells(queue_status, lab_queue)
    for (m, b), st in live.items():
        found.add(b)
        cells.setdefault((m, b), dict(model=m, bench=b, n=0, runs=[]))['live'] = st
        models.setdefault(m, {})
    out_models = []
    for m, info in models.items():
        fam, var = family_of(m)
        size = sizes.get(m) or info.get('size_gb') or old_sizes.get(m)
        out_models.append(dict(id=m, family=fam, variant=var, size_gb=size, installed=m in sizes,
                               where='hosted' if m.startswith(HOSTED) else 'local'))
    out_models.sort(key=lambda x: (x['family'], x['variant']))
    order = [b for b in BENCH_IDS if b in found] + sorted(found - set(BENCH_IDS))
    meta = {b[0]: dict(group=b[1], label=b[2], what=b[3]) for b in BENCHES}
    benches = [dict(id=b, **meta.get(b, dict(group='Other', label=b, what=''))) for b in order]
    recent = [dict(r) for r in sorted((r for r in all_runs if r['finished']), key=lambda r: r['date'] or '', reverse=True)[:12]]
    for r in recent:   # change against this model's previous run of the same bench
        prev = [x for x in cells[(r['model'], r['bench'])]['runs'] if (x['date'] or '') < (r['date'] or '') and x['total'] == r['total']]
        r['prev'] = f"{prev[0]['score']}/{prev[0]['total']}" if prev else None
    return dict(models=out_models, benches=benches,
                cells=[{k: v for k, v in c.items()} for c in cells.values()],
                recent=[{k: v for k, v in r.items() if k != 'tasks'} for r in recent],
                errors=errors, generated=time.strftime('%Y-%m-%d %H:%M'))


def run_detail(run):
    """One run with its tasks, for the cell drill-down."""
    if not re.fullmatch(r'[A-Za-z0-9._-]+', run or ''):
        raise ValueError('bad run name')
    all_runs, _ = runs()
    for r in all_runs:
        if r['run'] == run:
            d = dict(r)
            log = sorted((RESULTS / 'bench-logs').glob(f'*{run}*.log'))
            d['folder'] = str(RESULTS / run)
            d['notes'] = (RESULTS / run / 'NOTES.md').read_text(errors='ignore')[:4000] if (RESULTS / run / 'NOTES.md').exists() else None
            d['log'] = log[-1].name if log else None
            return d
    raise ValueError(f'no such run: {run}')
