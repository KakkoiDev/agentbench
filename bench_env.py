#!/usr/bin/env python3
"""The setup a bench result was measured on, and the setup checks a run must pass before it counts (2026-12-08, owner:
"do the improvements you proposed"). Until now a run on a broken setup was scored like any other: on 2026-12-07 Ollama
served 4 requests at once, Flint 1.1 went half onto the CPU, and a night of results measured that, not the model.

    import bench_env
    env = bench_env.require(model)        # loads an Ollama model, raises SetupError if it does not fit the GPU
    summary['env'] = env                  # what the run was measured on, saved with its results

    python bench_env.py MODEL             print the record and the check's verdict (exit 3 when it fails)

The record: Ollama's version and parallel setting, the model's digest and how much of it is on the GPU, the engine
process for local engines, agentbox and pi versions, the bench repo's and Minimaton's commits, free memory and swap.
"""
import json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OLLAMA = 'http://127.0.0.1:11434'
SETUP_EXIT = 3   # the same exit code as a harness error: the run says nothing about the model


class SetupError(RuntimeError):
    pass


def _get(path, body=None, timeout=10):
    req = urllib.request.Request(OLLAMA + path, json.dumps(body).encode() if body is not None else None,
                                 {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def _git(path):
    return _run('git', '-C', str(path), 'rev-parse', '--short', 'HEAD') + ('+dirty' if _run('git', '-C', str(path), 'status', '--porcelain', '-uno') else '')


def ollama_parallel():
    pid = (_run('lsof', '-nP', '-iTCP:11434', '-sTCP:LISTEN', '-t').split() or [''])[0]
    m = re.search(r'OLLAMA_NUM_PARALLEL=(\d+)', _run('ps', 'eww', '-o', 'command=', '-p', pid)) if pid else None
    return int(m[1]) if m else (1 if pid else None)


def memory():
    vm = _run('vm_stat')
    page = int(re.search(r'page size of (\d+)', vm)[1]) if 'page size' in vm else 16384
    pages = lambda k: int((re.search(rf'{k}:\s+(\d+)', vm) or [0, 0])[1])
    swap = re.search(r'used = ([\d.]+)M', _run('sysctl', '-n', 'vm.swapusage'))
    return dict(free_gb=round((pages('Pages free') + pages('Pages inactive') + pages('Pages purgeable')) * page / 1e9, 1),
                swap_used_gb=round(float(swap[1]) / 1024, 1) if swap else None,
                total_gb=round(int(_run('sysctl', '-n', 'hw.memsize') or 0) / 1e9))


def versions():
    out = dict(bench_repo=_git(ROOT), minimaton=_git(Path.home() / 'Code/minimaton/main'))
    pkg = Path.home() / '.local/lib/node_modules/agentbox/package.json'
    try:
        out['agentbox'] = json.loads(pkg.read_text())['version']
    except (OSError, ValueError, KeyError):
        out['agentbox'] = None
    pi = _run('sh', '-c', 'readlink -f "$(command -v pi)"')
    out['pi'] = (re.search(r'pi-([\d.]+)', pi) or [None, pi or None])[1]
    return out


def ollama_model(model, load=True):
    """Ollama's record of the model; with load, it is loaded first so its size on the GPU is real."""
    name = model.removeprefix('ollama/')
    if load:
        _get('/api/generate', dict(model=name, prompt='', keep_alive='30m'), timeout=600)
    tags = {m['name']: m for m in _get('/api/tags').get('models', [])}
    ps = {m['name']: m for m in _get('/api/ps').get('models', [])}
    t, p = tags.get(name) or {}, ps.get(name) or {}
    return dict(name=name, digest=(t.get('digest') or '')[:12] or None, file_gb=round(t.get('size', 0) / 1e9, 1),
                loaded_gb=round(p.get('size', 0) / 1e9, 1) if p else None,
                on_gpu=round(p['size_vram'] / p['size'], 3) if p and p.get('size') else None,
                context=p.get('context_length'))


def is_ollama(model):
    if model.startswith('ollama/'):
        return True
    if '/' in model:   # mlxvlm/…, llamacpp/…: a local engine
        return False
    return ':' in model   # an Ollama tag


def snapshot(model=None, load=True):
    env = dict(when=time.strftime('%F %T'), **versions(), memory=memory())
    try:
        env['ollama'] = dict(version=_get('/api/version').get('version'), parallel=ollama_parallel())
    except OSError:
        env['ollama'] = None
    if model and is_ollama(model) and env['ollama']:
        env['model'] = ollama_model(model, load)
    elif model:
        env['model'] = dict(name=model, engine=model.split('/')[0])
    return env


def problems(env):
    """What makes a run on this setup say nothing about the model."""
    out = []
    m = env.get('model') or {}
    if m.get('on_gpu') is not None and m['on_gpu'] < 0.99:
        out.append(f"{m['name']} is only {m['on_gpu']:.0%} on the GPU ({m['loaded_gb']} GB loaded, Ollama parallel "
                   f"{(env.get('ollama') or {}).get('parallel')}): the rest runs on the CPU, many times slower "
                   "(fix: Minimaton's ops/ollama-fit.py)")
    if m and m.get('on_gpu') is None and (env.get('ollama') and is_ollama(m.get('name', ''))):
        out.append(f"{m['name']} did not load in Ollama")
    return out


def warnings(env):
    """Worth knowing when reading the result, not a reason to stop: macOS keeps swap it no longer uses (30 GB on
    2026-12-08 while Flint ran at full speed), so swap in use alone says little."""
    sw = (env.get('memory') or {}).get('swap_used_gb')
    return [f'{sw} GB of swap in use'] if sw is not None and sw > 8 else []


def require(model=None, load=True):
    """The setup record for a run, or SetupError when the run would not measure the model."""
    env = snapshot(model, load)
    env['warnings'] = warnings(env)
    bad = problems(env)
    if bad:
        raise SetupError('; '.join(bad))
    return env


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else None
    env = snapshot(model)
    print(json.dumps(env, indent=1))
    bad = problems(env)
    for w in warnings(env):
        print('warning:', w)
    for b in bad:
        print('SETUP PROBLEM:', b)
    sys.exit(SETUP_EXIT if bad else 0)


if __name__ == '__main__':
    main()
