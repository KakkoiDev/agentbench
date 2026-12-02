#!/usr/bin/env python3
"""Laya as mini's router, on the same 53 labelled requests as route_bench.py.

Runs in its own environment (Laya pulls torch):
    USE_TF=0 .laya-venv/bin/python laya_route_bench.py --backend mlx      # cavi-ai/laya-MLX-8bit, in ~/models/laya-mlx
    USE_TF=0 .laya-venv/bin/python laya_route_bench.py --backend mps      # PyTorch on the Apple GPU (also: cpu)
    USE_TF=0 .laya-venv/bin/python laya_route_bench.py --backend mps --checkpoint router   # English texts to the English checkpoint

Two ways of asking:
  simple   one choice question, chat or tools, described like mini's ROUTE_PROMPT
  fine     eight categories (chat, conversation, translate, media, files-read, files-write, web, code),
           mapped to chat or tools
Each is scored alone and after mini's rules (rules first, Laya for the rest), as mini would use it.
Results: results/route-bench/laya-*.json
"""
import argparse, importlib.util, json, os, sys, tempfile, time, types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'benches' / 'dropbox'))
from routing import ROUTING  # noqa: E402
from routing_holdout import HOLDOUT  # noqa: E402

MINI_PY = Path(os.environ.get('MINI_PY') or Path.home() / 'Documents' / 'ChatGPT' / 'DropBox' / 'dropbox' / 'mini.py')

SIMPLE = {'route': {'type': 'choice', 'instructions': 'Who should handle the new chat message, `message`? '
                    '`recent` holds the chat\'s latest messages.', 'criteria': {
    'chat': 'answerable from general knowledge or from the recent messages: talk, greetings, thanks, facts, math and date '
            'arithmetic on values given in the message, explanations, advice, ideas, writing or rewording or translating '
            'text, summarizing the messages, and questions about what the people in this chat are planning or saying',
    'tools': "needs something outside this conversation: the person's own things (notes, files, photos, lists, receipts, "
             'recipes, anything they wrote, kept, saved or uploaded), anything current or local (today, tomorrow, '
             'weather, prices, opening hours, schedules, news), adding to or changing a list, todo, plan or board, '
             'making a picture or music, running code, or changing Minimaton itself. When it could be either: tools'}}}
# Shorter, sharper wordings (2026-12-02 tuning): a small classifier may read short labels better than long ones.
SHORT = {'route': {'type': 'choice', 'instructions': 'Does answering `message` need anything outside the chat?', 'criteria': {
    'chat': 'no: general knowledge, talk, writing or translating text, advice, math, or something said in the chat',
    'tools': "yes: the person's own files, notes, photos or lists; anything current (prices, weather, opening hours, news, "
             'results); changing a list or plan; making a picture or music'}}}
# the question the fine-tuned checkpoint (~/models/laya-mini-router) was trained with: ask it the same way
TRAINED = {'route': {'type': 'choice', 'instructions': 'Who should handle the new chat message, `message`? '
                     '`recent` holds the chat\'s latest messages.', 'criteria': {
    'chat': 'answerable from general knowledge or from the recent messages',
    'tools': 'needs something outside this conversation: files, the web, current facts, making things, changes'}}}
VARIANTS = {'long': None, 'short': SHORT, 'trained': TRAINED}
FINE = {'route': {'type': 'choice', 'instructions': 'What does this chat message, `message`, ask for?', 'criteria': {
    'chat': 'small talk, greetings, thanks, advice, ideas, explanations, general knowledge, quick math',
    'conversation': 'something said earlier in this chat: a date, a decision, a summary of the messages',
    'translate': 'translating, rewording or writing a short text (a message, a note) to send',
    'media': 'a photo, picture, screenshot or voice message that is attached',
    'files_read': "reading or finding the person's own documents, notes, photos or files",
    'files_write': "saving, creating, copying, renaming or organizing the person's files or lists",
    'web': 'anything current from the internet: news, prices, opening hours, weather, sports results',
    'code': 'running code or a script, computing over data'}}}
TOOLS_FINE = {'files_read', 'files_write', 'web', 'code'}


def load_rules():
    """mini.py's route_by_rule, without starting mini."""
    state = tempfile.mkdtemp(prefix='laya-route-')
    os.environ.update(DROPBOX_MINI_URL='http://127.0.0.1:9', DROPBOX_MINI_TOKEN='x', DROPBOX_MINI_STATE=state,
                      DROPBOX_MINI_WORKSPACE=state, DROPBOX_MINI_PROFILE='x')
    spec = importlib.util.spec_from_file_location('dropbox_mini', MINI_PY)
    mini = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mini)
    return mini.route_by_rule


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--backend', default='mlx', choices=['mlx', 'mps', 'cpu'])
    ap.add_argument('--checkpoint', default='multilingual', choices=['multilingual', 'router'])
    ap.add_argument('--checkpoint-dir', help='a local fine-tuned PyTorch checkpoint (with --backend mps or cpu)')
    ap.add_argument('--holdout', action='store_true', help='the held-out requests (routing_holdout.py), never used to tune')
    ap.add_argument('--tag', default='')
    ap.add_argument('--variant', default='long', choices=['long', 'short', 'trained'], help='which wording the simple question uses')
    a = ap.parse_args()
    t = time.time()
    if a.backend == 'mlx':  # the MLX port: 8-bit multilingual checkpoint
        sys.path.insert(0, str(Path.home() / 'models' / 'laya-mlx'))
        import laya as mlx_laya  # noqa: the port's own package, read before use
        base = Path.home() / 'models' / 'laya-mlx'
        models = {'multilingual': mlx_laya.load(base / 'multilingual')}
        if a.checkpoint == 'router':  # Laya's own language check picks the checkpoint; no PyTorch model is loaded
            import importlib
            sys.path.pop(0)
            sys.modules.pop('laya', None)
            pick = importlib.import_module('laya').Router().route
            sys.path.insert(0, str(base))
            models['english'] = mlx_laya.load(base)
        else:
            pick = lambda state, q: types.SimpleNamespace(model='multilingual')
        def ask(state, q):
            model, tok = models[pick(state, q).model]
            return mlx_laya.predict(model, tok, state, q)
    else:
        import laya
        if a.checkpoint == 'router':
            agent = laya.Router()
            agent.preload(['english', 'multilingual'])
        elif a.checkpoint_dir:
            agent = laya.load(os.path.expanduser(a.checkpoint_dir), device=a.backend)
        else:
            agent = laya.load('convaiinnovations/laya-multilingual', device=a.backend)
        ask = agent.predict
    global SIMPLE
    if a.variant != 'long':
        SIMPLE = VARIANTS[a.variant]
    ask({'message': 'warm up'}, SIMPLE)
    print(f'loaded in {time.time() - t:.1f}s', flush=True)
    rule_of = load_rules()
    rows = []
    for c in (HOLDOUT if a.holdout else ROUTING):
        text = c['text'].removeprefix('@mini ').strip()
        recent = ' | '.join(f"{h.get('author')}: {h.get('text')}" for h in (c.get('history') or [])[-6:])
        rule, _ = rule_of(c['text'], '', c['ambient'])
        row = dict(id=c['id'], set=c['set'], want=c['want'], text=text, rule=rule)
        for name, q in (('simple', SIMPLE), ('fine', FINE)):
            t = time.time()
            ans = ask({'message': text, 'recent': recent or '(none)'}, q)['answers']['route']
            ms = round((time.time() - t) * 1000)
            choice = ans['choice']
            kind = choice if name == 'simple' else ('tools' if choice in TOOLS_FINE else 'chat')
            row[name] = dict(choice=choice, kind=kind, ms=ms, p=round(max((ans.get('probabilities') or {}).values() or [0]), 2))
        rows.append(row)
        ok = lambda k: '✓' if k == c['want'] else '✗'
        print(f"{c['id']:18} want={c['want']:5} simple={row['simple']['kind']:5}{ok(row['simple']['kind'])} "
              f"fine={row['fine']['choice']:12}{ok(row['fine']['kind'])} rules+fine={(rule or row['fine']['kind']):5}{ok(rule or row['fine']['kind'])} "
              f"{row['fine']['ms']:4}ms  {text[:45]}", flush=True)

    def score(get, sub):
        rs = [r for r in rows if sub(r)]
        return f"{sum(get(r) == r['want'] for r in rs)}/{len(rs)}"
    ways = {'simple': lambda r: r['simple']['kind'], 'fine': lambda r: r['fine']['kind'],
            'rules+simple': lambda r: r['rule'] or r['simple']['kind'], 'rules+fine': lambda r: r['rule'] or r['fine']['kind']}
    subsets = {'all': lambda r: True, 'holdout': lambda r: r['set'] == 'holdout', 'mini cases': lambda r: r['set'] == 'mini', 'hard cases': lambda r: r['set'] == 'hard',
               'needs tools': lambda r: r['want'] == 'tools', 'chat': lambda r: r['want'] == 'chat',
               'japanese': lambda r: any('぀' <= ch <= '鿿' for ch in r['text'])}
    summary = {s: {w: score(g, f) for w, g in ways.items()} for s, f in subsets.items()}
    ms = sorted(r['fine']['ms'] for r in rows)
    summary['ms_median'], summary['ms_max'] = ms[len(ms) // 2], ms[-1]
    print(json.dumps(dict(checkpoint=a.checkpoint, backend=a.backend, **summary), ensure_ascii=False), flush=True)
    out = ROOT / 'results' / 'route-bench'
    out.mkdir(parents=True, exist_ok=True)
    (out / f"laya-{'tuned' if a.checkpoint_dir else a.checkpoint}-{a.backend}{'-holdout' if a.holdout else ''}{'-' + a.tag if a.tag else ''}.json").write_text(json.dumps(dict(summary=summary, rows=rows), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
