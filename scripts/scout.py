#!/usr/bin/env python3
"""The weekly scout for new models and new techniques (asked for on 2026-12-04: "look for new contender every week to pass
the benches and see if any of those stick out"; 2026-12-07: "make sure we don't lose the script that checks for new models
and techniques"). docs/scout.md says how it fits with the quick check and the playbook.

Reads only public data (Hugging Face's API, GitHub releases); downloads nothing, sends nothing about this Mac. Finds:

  models      open-weight text models created or updated in the last DAYS days, trending or from the labs and quantizers we
              follow, with a build that fits this Mac (a GGUF or MLX file set of at most FIT_GB, or safetensors small enough to
              convert), and whether we already have or benched them
  techniques  drafters (DFlash/DSpark/EAGLE/MTP heads), quantizations (GSQ, RCO, GPTQ, AWQ, DWQ ...) and fine-tunes of the
              models we bench, released in the window
  engines     new releases of MLX, mlx-lm, mlx-vlm, llama.cpp and Ollama since the last scout

    cd ~/Code/colibri-poc && .venv/bin/python scripts/scout.py [--days 7] [--fit-gb 24]
        -> docs/scout/YYYY-MM-DD.md (the report, ranked) and results/scout/state.json (what was seen, engine versions)

The report is the input for a person or an agent: read the cards of the top entries, then queue the quick check
(benches/quick_check.py) for the ones worth it. Downloads need the owner's OK.
"""
import argparse, json, re, subprocess, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / 'results/scout/state.json'
DOCS = ROOT / 'docs/scout'
HF = 'https://huggingface.co/api'
UA = {'User-Agent': 'agentbench-scout/1.0'}

# labs whose releases we always look at, and the groups that make good quantized builds for Apple Silicon / llama.cpp
LABS = ['Qwen', 'thinkingmachines', 'google', 'mistralai', 'deepseek-ai', 'openai', 'meta-llama', 'microsoft', 'nvidia',
        'ibm-granite', 'allenai', 'openbmb', 'inclusionAI', 'tencent', 'zai-org', 'moonshotai', 'MiniMaxAI', 'RecursiveSI',
        'Amazon-FMR', 'NousResearch', 'LiquidAI', 'baidu', 'XiaomiMiMo', 'stepfun-ai', 'ServiceNow-AI', 'HuggingFaceTB']
QUANTIZERS = ['unsloth', 'mlx-community', 'bartowski', 'ISTA-DASLab', 'lmstudio-community', 'ggml-org', 'mradermacher', 'VisualInference']
# the model families we bench now: their new drafters, quantizations and fine-tunes are techniques to try
FAMILIES = ['Inkling-2-Mini', 'Qwen4-35B-A3B', 'flint-v1.1', 'Qwen3.8-27B', 'gemma-4']
TECH_WORDS = ['dflash', 'dspark', 'eagle', 'mtp', 'drafter', 'draft', 'gsq', 'rco', 'gptq', 'awq', 'dwq', 'optiq', 'nvfp4', 'mxfp4']
ENGINES = {'mlx': 'ml-explore/mlx', 'mlx-lm': 'ml-explore/mlx-lm', 'mlx-vlm': 'Blaizzy/mlx-vlm', 'llama.cpp': 'ggml-org/llama.cpp',
           'ollama': 'ollama/ollama'}
SKIP = re.compile(r'uncensored|abliterat|heretic|nsfw|roleplay|rp-|-rp\b|merge|lora\b|embedding|reranker|vision-only|tts|asr|whisper|diffusion|image|video|audio',
                  re.I)


def get(url, timeout=30):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return json.load(r)
        except Exception:
            if attempt == 2:
                return None
            time.sleep(2 + 3 * attempt)


def models(**q):
    q.setdefault('limit', 100)
    return get(f'{HF}/models?' + urllib.parse.urlencode(q, doseq=True)) or []


def when(m):
    s = m.get('lastModified') or m.get('createdAt') or ''
    try:
        return datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        return None


def builds(repo):
    """The weight files of a repo grouped into builds (one GGUF quant, or the whole safetensors set), size in GB."""
    tree = get(f'{HF}/models/{repo}/tree/main?recursive=1') or []
    gguf, st = {}, 0
    for f in tree:
        p, size = f.get('path', ''), f.get('size') or (f.get('lfs') or {}).get('size') or 0
        if p.endswith('.gguf'):
            if 'mmproj' in p.lower() or 'imatrix' in p.lower():
                continue
            name = re.sub(r'-\d{5}-of-\d{5}', '', p.rsplit('/', 1)[-1])[:-5]
            gguf[name] = gguf.get(name, 0) + size
        elif p.endswith('.safetensors'):
            st += size
    out = {k: round(v / 1e9, 1) for k, v in gguf.items()}
    if st:
        out['safetensors'] = round(st / 1e9, 1)
    return out


def known_names():
    """Names of what we have or benched (folders in results/, models/, Ollama tags), lowercased, for 'already have it'."""
    names = set()
    for d in (ROOT / 'results').iterdir():
        names.add(d.name.lower())
    for d in (ROOT / 'models').rglob('*'):
        if d.is_dir() and d.parent.name in ('mlx', 'gguf', 'drafters', 'native', 'models'):
            names.add(d.name.lower())
    try:
        out = subprocess.run(['ollama', 'list'], capture_output=True, text=True, timeout=20).stdout
        names |= {line.split()[0].lower() for line in out.splitlines()[1:] if line.strip()}
    except Exception:
        pass
    return names


def have(repo, names):
    key = re.sub(r'[^a-z0-9]', '', repo.split('/')[-1].lower().replace('-gguf', '').replace('-mlx', ''))[:16]
    return any(key and key in re.sub(r'[^a-z0-9]', '', n) for n in names)


def engine_releases(state):
    new, seen = [], state.get('engines', {})
    for name, repo in ENGINES.items():
        try:
            rel = json.loads(subprocess.run(['gh', 'api', f'repos/{repo}/releases?per_page=5'], capture_output=True, text=True, timeout=30).stdout or '[]')
        except Exception:
            rel = get(f'https://api.github.com/repos/{repo}/releases?per_page=5') or []
        rel = [r for r in rel if isinstance(r, dict) and not r.get('draft')]
        if not rel:
            continue
        latest = rel[0]
        tag = latest.get('tag_name')
        if tag != seen.get(name):
            new.append(dict(engine=name, tag=tag, date=(latest.get('published_at') or '')[:10], url=latest.get('html_url'),
                            previous=seen.get(name), notes=re.sub(r'\s+', ' ', latest.get('body') or '')[:400]))
        seen[name] = tag
    state['engines'] = seen
    return new


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--days', type=int, default=7)
    ap.add_argument('--fit-gb', type=float, default=24.0, help='largest build that fits (32 GB Mac: weights + cache + macOS)')
    a = ap.parse_args()
    since = datetime.now(timezone.utc) - timedelta(days=a.days)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    names = known_names()

    cands = {}
    def add(m, why):
        repo = m.get('id') or m.get('modelId')
        if not repo or SKIP.search(repo):
            return
        t = when(m)
        if t and t < since:
            return
        c = cands.setdefault(repo, dict(repo=repo, why=set(), likes=m.get('likes', 0), downloads=m.get('downloads', 0),
                                        date=(m.get('createdAt') or '')[:10], updated=(m.get('lastModified') or '')[:10]))
        c['why'].add(why)

    for m in models(sort='trendingScore', direction=-1, filter='text-generation', limit=150):
        add(m, 'trending')
    for org in LABS:
        for m in models(author=org, sort='createdAt', direction=-1, limit=20):
            add(m, f'lab {org}')
    for org in QUANTIZERS:
        for m in models(author=org, sort='createdAt', direction=-1, limit=40):
            add(m, f'quantizer {org}')
    for fam in FAMILIES:
        for m in models(search=fam, sort='createdAt', direction=-1, limit=60):
            words = [w for w in TECH_WORDS if w in m['id'].lower()]
            add(m, f'technique for {fam}: {",".join(words)}' if words else f'build/fine-tune of {fam}')

    rows = []
    for repo, c in cands.items():
        info = get(f'{HF}/models/{repo}?expand[]=safetensors&expand[]=cardData&expand[]=tags&expand[]=createdAt&expand[]=likes&expand[]=downloads') or {}
        card = info.get('cardData') or {}
        tags = info.get('tags') or []
        b = builds(repo)
        fits = {k: v for k, v in b.items() if 0 < v <= a.fit_gb}
        params = (info.get('safetensors') or {}).get('total')
        drafter = any(w in repo.lower() for w in ('dflash', 'dspark', 'eagle', 'drafter', '-mtp', 'draft'))
        if not fits and not drafter and not (params and params <= 70e9):
            continue   # nothing this Mac can run, and too big to quantize down to it
        base = card.get('base_model')
        rows.append(dict(c, why=sorted(c['why']), params_b=round(params / 1e9, 1) if params else None, license=card.get('license'),
                         base=base if isinstance(base, str) else (base or [None])[0], builds=b, fits=fits,
                         kind='drafter' if drafter else ('quantized build' if any(t in tags for t in ('gguf', 'mlx')) or 'quantized' in str(tags) else 'model'),
                         have=have(repo, names), new=repo not in state.get('seen', {}),
                         likes=info.get('likes', c['likes']), downloads=info.get('downloads', c['downloads'])))
        time.sleep(0.2)   # gentle on the API

    rows.sort(key=lambda r: (not r['new'], r['have'], -(r['likes'] or 0), -(r['downloads'] or 0)))
    engines = engine_releases(state)
    state.setdefault('seen', {}).update({r['repo']: time.strftime('%Y-%m-%d') for r in rows})
    state['last_run'] = time.strftime('%Y-%m-%d %H:%M')

    day = time.strftime('%Y-%m-%d')
    lines = [f'# Scout {day}: the last {a.days} days', '', f'Generated by `scripts/scout.py --days {a.days} --fit-gb {a.fit_gb:g}` from public Hugging Face and GitHub '
             'data. Popularity is not quality: read the card, then run the quick check (benches/quick_check.py) on what looks worth it. '
             'Downloads need the owner\'s OK.', '']
    for kind, title in (('model', 'New models'), ('quantized build', 'New builds of models (quantizations)'), ('drafter', 'Drafters (speculative decoding)')):
        part = [r for r in rows if r['kind'] == kind]
        lines += [f'## {title} ({len(part)})', '', '| Repo | Date | Params | Fits (GB) | Likes | Downloads | Base | Why | Status |', '|---|---|---|---|---|---|---|---|---|']
        for r in part[:40]:
            fits = ', '.join(f'{k} {v}' for k, v in sorted(r['fits'].items(), key=lambda x: x[1])[:4]) or '-'
            status = ('have it' if r['have'] else '') + (' new' if r['new'] else ' seen before')
            lines.append(f"| [{r['repo']}](https://huggingface.co/{r['repo']}) | {r['date']} | {r['params_b'] or '-'}B | {fits} | {r['likes']} | {r['downloads']} | "
                         f"{r['base'] or '-'} | {'; '.join(r['why'])[:80]} | {status.strip()} |")
        lines.append('')
    lines += ['## Engine releases since the last scout', '']
    lines += [f"- **{e['engine']} {e['tag']}** ({e['date']}, was {e['previous'] or 'not tracked'}): {e['notes'][:300]} [{e['url']}]" for e in engines] or ['- none']
    lines += ['', '## Next', '', '1. Read the cards of the new entries that fit; note what each claims for coding agents, tool use and languages.',
              '2. Ask the owner which to download (sizes above).', '3. Queue the quick check for each: '
              '`.venv/bin/python results/bench_queue.py add script "benches/quick_check.py MODEL"`.',
              '4. Only a model that beats the leader in results/quick-check/README.md goes on to smoke, screen and the playbook (docs/model-playbook.md).']
    DOCS.mkdir(parents=True, exist_ok=True)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    (DOCS / f'{day}.md').write_text('\n'.join(lines) + '\n')
    STATE.write_text(json.dumps(state, indent=1))
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
