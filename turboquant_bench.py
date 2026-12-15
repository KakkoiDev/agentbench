"""Isolated Flint/Liquid KV-cache campaign; existing GGUF weights, pinned Metal fork."""
import argparse
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import shutil
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / 'variants/turboquant/flint-liquid.json'
PORT = 8099


def api(path, body=None, timeout=180):
    request = urllib.request.Request(f'http://127.0.0.1:{PORT}{path}',
        data=None if body is None else json.dumps(body).encode(),
        headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def cache_setting(config, model, setting):
    return config['models'][model].get('cache_overrides', {}).get(setting, config['settings'][setting])


def server_command(config, model, setting):
    cache = cache_setting(config, model, setting)
    return [str(ROOT / config['server']), '-m', str(ROOT / config['models'][model]['file']),
            '-c', str(config['context']), '-ngl', '99', '-fa', 'on', '--jinja',
            '-np', str(config['slots']), '--host', '127.0.0.1', '--port', str(PORT),
            '-ctk', cache['k'], '-ctv', cache['v'], '--seed', str(config['seed']),
            '--temp', str(config['temperature']), '-b', '512', '-ub', '128', '--log-verbosity', '4']


def write(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2) + '\n')
    tmp.replace(path)


@contextlib.contextmanager
def server(command, env, log, stats):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(('127.0.0.1', PORT))  # Fail before starting if someone owns the port.
    with log.open('w') as output:
        proc = subprocess.Popen(command, cwd=ROOT, env=env, stdout=output,
                                stderr=subprocess.STDOUT, start_new_session=True)
        done = threading.Event()
        def sample():
            while not done.wait(0.5):
                try:
                    rss = int(subprocess.check_output(['ps', '-o', 'rss=', '-p', str(proc.pid)], text=True).strip())
                    stats['sampled_peak_rss_mib'] = max(stats.get('sampled_peak_rss_mib', 0), rss / 1024)
                except (ValueError, subprocess.CalledProcessError):
                    pass
        monitor = threading.Thread(target=sample, daemon=True)
        monitor.start()
        try:
            deadline = time.monotonic() + 180
            while True:
                if proc.poll() is not None:
                    raise RuntimeError(f'server exited {proc.returncode}; see {log}')
                try:
                    if api('/health', timeout=2).get('status') == 'ok':
                        break
                except Exception:
                    pass
                if time.monotonic() >= deadline:
                    raise TimeoutError('server readiness deadline')
                time.sleep(1)
            stats['pid'] = proc.pid
            yield
        finally:
            done.set()
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
            monitor.join(timeout=2)


def recall_prompt(words):
    # Exact-answer probes at three positions; raw replies remain in results.
    filler = 'record team river morning budget window garden market paper station winter engine harbor '
    block = (filler * (words // 39 + 1)).split()[:words // 3]
    text = ' '.join(block)
    return ('Read these notes and return only the three requested values.\n' + text +
            '\nThe vault code is DELTA-4471.\n' + text +
            '\nThe ship name is Marigold Seven.\n' + text +
            '\nThe third door color is ochre.\n' +
            'What are the vault code, ship name and third door color?')


def native_probe(model_id, words):
    start = time.monotonic()
    response = api('/v1/chat/completions', dict(model=model_id,
        messages=[dict(role='user', content=recall_prompt(words))], max_tokens=1024,
        temperature=0.2, seed=42, stream=False, cache_prompt=False), timeout=300)
    elapsed = time.monotonic() - start
    message = response['choices'][0]['message']
    text = message.get('content') or ''
    expected = ('DELTA-4471', 'Marigold Seven', 'ochre')
    return dict(words=words, elapsed_s=elapsed,
        recall_passed=sum(item.lower() in text.lower() for item in expected), recall_total=3,
        usage=response.get('usage'), timings=response.get('timings'), response=response)


def run(args):
    cfg = json.loads(CONFIG.read_text())
    source = ROOT / 'engines/llama-turboquant'
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip()
    if revision != cfg['revision']:
        raise ValueError('engine revision differs from registered variant')
    if subprocess.check_output(['git', 'diff', 'HEAD'], cwd=source):
        raise ValueError('engine has unrecorded source modifications')
    if not (ROOT / cfg['server']).is_file():
        raise FileNotFoundError(cfg['server'])
    if args.repeats < 1:
        raise ValueError('repeats must be positive')
    out = ROOT / 'results' / 'turboquant' / args.name
    out.mkdir(parents=True, exist_ok=False)
    manifest = dict(config=cfg, engine_binary_sha256=hashlib.sha256((ROOT / cfg['server']).read_bytes()).hexdigest(),
        busy_machine=True, model_quality_claim=False,
        started=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        command=sys.argv, native_output_cap=1024, agentbox=str(args.agentbox),
        weights={}, runs=[], state='waiting-for-gpu-lock')
    write(out / 'campaign.json', manifest)
    with (ROOT / '.bench.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        # All worktrees of this repo share the same GPU lock.
        common = Path(subprocess.check_output(['git', 'rev-parse', '--git-common-dir'], cwd=ROOT, text=True).strip())
        if not common.is_absolute():
            common = ROOT / common
        with (common / 'turboquant-gpu.lock').open('a') as shared_lock:
            fcntl.flock(shared_lock, fcntl.LOCK_EX)
            with urllib.request.urlopen('http://127.0.0.1:11434/api/ps', timeout=5) as response:
                loaded = json.load(response).get('models', [])
            if loaded:
                raise RuntimeError('Other Ollama models are loaded; wait for them to expire before starting')
            for model in args.models:
                file = ROOT / cfg['models'][model]['file']
                digest = hashlib.sha256()
                with file.open('rb') as src:
                    for chunk in iter(lambda: src.read(8 * 1024 * 1024), b''):
                        digest.update(chunk)
                manifest['weights'][model] = dict(bytes=file.stat().st_size, sha256=digest.hexdigest())
                for repeat in range(1, args.repeats + 1):
                    for setting in args.settings:
                        label = f'{model}-{setting}-r{repeat}'
                        directory = out / label
                        directory.mkdir()
                        cmd = server_command(cfg, model, setting)
                        record = dict(label=label, command=cmd, state='starting', env=cfg['env'])
                        manifest['runs'].append(record)
                        manifest['state'] = label
                        write(out / 'campaign.json', manifest)
                        print(label, 'starting', flush=True)
                        try:
                            with server(cmd, dict(os.environ, **cfg['env']), directory / 'server.log', record):
                                props = api('/props')
                                write(directory / 'props.json', props)
                                # Verify the actual runtime log instead of only the requested flags.
                                log = (directory / 'server.log').read_text(errors='replace')
                                cache = cache_setting(cfg, model, setting)
                                for side, value in [('K', cache['k']), ('V', cache['v'])]:
                                    if f'{side} ({value})' not in log:
                                        raise RuntimeError(f'No runtime allocation evidence for {side} ({value})')
                                record['cache_verified'] = True
                                record['cache_allocation'] = [line for line in log.splitlines() if 'KV buffer size' in line or ('K (' in line and 'V (' in line)]
                                probes = []
                                for words in ([300] if args.smoke_only else [300, 3000, 10000]):
                                    probe = native_probe(cfg['models'][model]['id'] + '-' + setting, words)
                                    probes.append(probe)
                                    write(directory / 'native.json', probes)
                                    print(label, 'recall', words, probe['recall_passed'], '/ 3', flush=True)
                                record['recall_passed'] = sum(p['recall_passed'] for p in probes)
                                record['recall_total'] = 3 * len(probes)
                                record['recall_all_passed'] = record['recall_passed'] == record['recall_total']
                                if not args.smoke_only:
                                    name = f'{model}-high-tq-{setting}-{args.name}-r{repeat}'
                                    agent_env = {k: v for k, v in os.environ.items() if k != 'ENGINE_URL_LLAMACPP'}
                                    agent_env['BENCH_AGENTBOX_BIN'] = str(args.agentbox.resolve())
                                    agent_cmd = [sys.executable, 'agent_bench.py', 'run', '--bench', 'recovery-v1',
                                        '--model', f"llamacpp/{cfg['models'][model]['id']}-{setting}",
                                        '--name', name, '--thinking', 'high', '--harness', 'agentbox',
                                        '--timeout', '600', '--no-lock', '--skip-doctor']
                                    # Parent owns the lock. Doctor would flag that parent lock as busy.
                                    profile_file = ROOT / cfg['models'][model].get('agent_profile', '')
                                    profile = json.loads(profile_file.read_text()).get('agent', {}) if profile_file.is_file() else {}
                                    stop_proxy = None
                                    if profile:
                                        sys.path.insert(0, str(ROOT / 'benches'))
                                        import think_proxy
                                        port, stop_proxy = think_proxy.serve(f'http://127.0.0.1:{PORT}/v1', profile, 0, str(directory / 'proxy.jsonl'))
                                        agent_env['ENGINE_URL_LLAMACPP'] = f'http://127.0.0.1:{port}/v1'
                                        write(directory / 'proxy-profile.json', profile)
                                    with (directory / 'agent.log').open('w') as log_file:
                                        proc = subprocess.Popen(agent_cmd, cwd=ROOT, env=agent_env, stdout=log_file,
                                            stderr=subprocess.STDOUT, start_new_session=True)
                                        try:
                                            proc.wait(timeout=1800)
                                        finally:
                                            if proc.poll() is None:
                                                os.killpg(proc.pid, signal.SIGTERM)
                                                try:
                                                    proc.wait(timeout=10)
                                                except subprocess.TimeoutExpired:
                                                    os.killpg(proc.pid, signal.SIGKILL)
                                                    proc.wait()
                                            if stop_proxy:
                                                stop_proxy()
                                    record.update(agent_returncode=proc.returncode, agent_run=name)
                                    task_files = list((ROOT / 'results' / f'recovery-v1-{name}').glob('*/result.json'))
                                    grades = [json.loads(path.read_text()) for path in task_files]
                                    record['coding_tasks'] = [dict(task=p.parent.name, solved=g.get('solved'),
                                        hidden_passed=g.get('hidden_passed'), hidden_total=g.get('hidden_total'),
                                        tests_changed=g.get('original_tests_changed')) for p, g in zip(task_files, grades)]
                                    record['coding_all_passed'] = (len(grades) == 2 and all(g.get('solved') and not g.get('original_tests_changed') for g in grades))
                                record['state'] = 'finished'
                        except Exception as error:
                            record.update(state='failed', error=str(error))
                            print(label, 'FAILED:', error, flush=True)
                        write(directory / 'result.json', record)
                        write(out / 'campaign.json', manifest)
            manifest['state'] = 'finished'
            write(out / 'campaign.json', manifest)
    return int(any(r['state'] != 'finished' or r.get('agent_returncode', 0) != 0 or not r.get('recall_all_passed', False) or (not args.smoke_only and not r.get('coding_all_passed', False)) for r in manifest['runs']))


def main():
    cfg = json.loads(CONFIG.read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True)
    parser.add_argument('--models', nargs='+', choices=cfg['models'], default=['liquid'])
    parser.add_argument('--settings', nargs='+', choices=cfg['settings'], default=['f16', 'q8', 'turbo3'])
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--smoke-only', action='store_true')
    parser.add_argument('--agentbox', type=Path, default=Path(shutil.which('agentbox') or 'agentbox').resolve())
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    return run(args)


if __name__ == '__main__':
    raise SystemExit(main())
