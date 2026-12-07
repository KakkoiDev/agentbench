#!/usr/bin/env python3
"""The best-result queue (asked for on 2026-11-25, replacing what was left of resume_queue.py): each model's best
possible result, not its speed. Every run: agent_bench --mode best (time limits only as a 4-hour safety cap per task),
thinking at the highest level the model supports, agentbox's harness, and instructions that encourage testing each
change. Runs record how they were run (meta.json "conditions"; run_conditions.py adds what the model actually did).

Which benches: those where the old time limits held models back (tasks that hit the limit: agentic-v3 17%, v4 37%,
v5 12%, arena-analysis 48%, arena-v2 75%, now arena-v4, the hall-of-fame gauntlet), plus agentic-v6, never run on a
local model. agentic-v1 and v2, the assistant and vision benches finished well within their limits: their results stand.

Phases, most useful first:
  1. agentic-v4 and v6 with agentbox on every model; bare pi and agentbox + coding-boost on three of them (the A/B);
  2. arena-v4 on every model, each run's best bot challenging the hall of fame;
  3. arena-analysis-v1, agentic-v5, agentic-v3;
  2b. the "verify" A/B (asked for on 2026-11-25: "test yourself first" as a harness behavior, smoke-tested per kind
      of task): agentbox + agentbox's verify part on coding (agentic-v4, v6), the gauntlet (arena-v4) and analysis
      (arena-analysis-v1), against the plain agentbox runs of the same models;
  4. the ds4 models (slow), then arena-v4-open (the ten best bots readable) on the strongest local coders.

  5. new models, once everything above is done (asked for 2026-11-26: Inkling 2 Mini, Thinking Machines, 26B MoE,
     3.4B active, looped layers, vision/tools/thinking, Apache 2.0): every agent bench in best mode, the vision benches
     with thinking and the assistant benches. A model not on disk yet waits (pulling it is the person's call).

The queue re-reads this file between jobs: edit it while it runs and the next job comes from the new list.

One GPU job at a time; mini is paused while it runs (as resume_queue did); a run that finished (DONE) is skipped, so it
can be started again at any time:
    cd ~/Code/colibri-poc && nohup .venv/bin/python results/best_queue.py > results/best-queue.out 2>&1 &
"""
import json, os, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / 'results'))
sys.path.insert(0, str(ROOT / 'benches'))
import resume_queue as RQ   # noqa: E402  (pause, stop_models, stop_stray_engines, wait_for_disk, slug)
import local_engines        # noqa: E402

PY = str(ROOT / '.venv/bin/python')
PROGRESS = ROOT / 'results' / 'best-progress.json'
CAP = 4 * 3600
MODELS = ['qwen3.8:27b-mlx', 'flint:40b', 'gpt-oss:20b', 'gemma4:26b-mlx', 'muse-glimmer:30b-nvfp4-dflash', 'qwen3.6:35b-mlx',
          'mlxlm/nanbeige4.3-33b-4bit']
AB = ['qwen3.8:27b-mlx', 'gpt-oss:20b', 'gemma4:26b-mlx']   # bare pi vs agentbox (the guard's case, the most-tuned, the best coder)
BOOST = ['qwen3.8:27b-mlx', 'gpt-oss:20b']
DS4 = ['ds4/qwen3.8-flash-next-q2', 'ds4/deepseek-v4.1-flash-q2', 'ds4/glm-5.3-flash-q2']
OPEN = ['qwen3.8:27b-mlx', 'flint:40b', 'muse-glimmer:30b-nvfp4-dflash']
NEW = ['inkling-2-mini:26b-a5b-nvfp4']   # phase 5: Ollama's MLX build (20 GB), as the other -mlx models
V33 = '/Users/kakkoidev/Code/minimaton/main/mini-v33.py'
VERIFY = ['qwen3.8:27b-mlx', 'gpt-oss:20b']
VERIFY_BENCHES = ['agentic-v4', 'agentic-v6', 'arena-v4', 'arena-analysis-v1']
BOOST_EXT = subprocess.run(['npm', 'root', '-g', '--prefix', str(Path.home() / '.local')], capture_output=True, text=True).stdout.strip() \
    + '/agentbox/extensions/pi-core/coding-boost/index.ts'
# the verify part: from the installed agentbox once a release has it, else from the dev copy (its node_modules are there)
VERIFY_EXT = next((p for p in (Path(BOOST_EXT).parent.parent / 'verify/index.ts', Path.home() / 'Code/agentbox/extensions/pi-core/verify/index.ts')
                   if p.exists()), None)


def pi_model(m):
    return m if '/' in m else f'ollama/{m}'


def job(bench, model, variant='agentbox'):
    name = f"{RQ.slug(model)}-best-{variant}-r1"
    cmd = [PY, 'agent_bench.py', 'run', '--bench', bench, '--name', name, '--model', pi_model(model), '--thinking', 'high',
           '--mode', 'best', '--timeout', str(CAP)]
    if variant in ('agentbox', 'boost', 'verify'):
        cmd += ['--harness', 'agentbox']
    if variant == 'boost':
        cmd += ['--extension', BOOST_EXT]
    if variant == 'verify':
        cmd += ['--extension', str(VERIFY_EXT)]
    label = f'{bench}-{RQ.slug(model)}-best' + ('' if variant == 'agentbox' else f'-{variant}')
    after = [PY, '-m', 'arena.league', 'challenge-run', f'results/{bench}-{name}', '--label', label,
             '--model', pi_model(model)] if bench.startswith('arena-v4') else None
    return dict(desc=f'{bench} {variant}', model=model, run=f'results/{bench}-{name}', cmd=cmd, after=after)


def raw(desc, model, cmd):
    """A job of another bench script: done when its marker exists (results/best-markers/<model>-<desc>/DONE)."""
    return dict(desc=desc, model=model, run=f"results/best-markers/{RQ.slug(model)}-{RQ.slug(desc)}", cmd=cmd, after=None)


def new_model_jobs(m):
    J = [job(b, m) for b in ('agentic-v1', 'agentic-v2', 'agentic-v3', 'agentic-v4', 'agentic-v5', 'agentic-v6', 'arena-analysis-v1',
                             'arena-v4', 'arena-v4-open')]
    J += [raw(f'{v} think on', m, [PY, 'vision_bench.py', 'run', '--bench', v, '--model', m, '--think', 'on']) for v in ('vision-v1', 'vision-v2', 'vision-v3')]
    t = RQ.slug(m)
    for suite in ('standard', 'hard', 'expert'):
        J.append(raw(f'family {suite}', m, [PY, 'dropbox_bench.py', 'family', *([] if suite == 'standard' else ['--suite', suite]),
                                           '--mini-py', V33, '--model', pi_model(m), '--tag', f'{t}-{suite}-best-r1']))
    J += [raw(f'mini {c}', m, [PY, 'dropbox_bench.py', 'mini', '--mini-py', V33, '--model', pi_model(m), '--cases', c, '--tag', f'{c}-best-r1'])
          for c in ('en', 'lang')]
    return J


def installed(m):
    return bool(RQ.engine_of(m)) or m in {l.split()[0] for l in subprocess.run(['ollama', 'list'], capture_output=True, text=True).stdout.splitlines()[1:] if l.strip()}


def jobs():
    J = []
    for m in MODELS:   # phase 1
        J += [job('agentic-v4', m), job('agentic-v6', m)]
        if m in AB:
            J += [job('agentic-v4', m, 'bare'), job('agentic-v6', m, 'bare')]
        if m in BOOST:
            J += [job('agentic-v4', m, 'boost'), job('agentic-v6', m, 'boost')]
    J += [job('arena-v4', m) for m in MODELS]   # phase 2
    if VERIFY_EXT:   # phase 2b
        J += [job(b, m, 'verify') for m in VERIFY for b in VERIFY_BENCHES]
    for m in MODELS:   # phase 3
        J += [job('arena-analysis-v1', m), job('agentic-v5', m), job('agentic-v3', m)]
    for m in DS4:   # phase 4
        J += [job('agentic-v4', m), job('agentic-v6', m), job('arena-v4', m)]
    J += [job('arena-v4-open', m) for m in OPEN]
    for m in NEW:   # phase 5
        J += new_model_jobs(m)
    return J


def write_progress(J, cur=None):
    PROGRESS.write_text(json.dumps(dict(pid=os.getpid(), updated=time.time(), current=cur, jobs=[
        dict(n=i, desc=j['desc'], model=j['model'], run=j['run'], state=j.get('state', 'done' if (ROOT / j['run'] / 'DONE').exists() else 'pending'),
             **({k: j[k] for k in ('started', 'ended', 'rc') if k in j})) for i, j in enumerate(J)]), indent=1))


def reload_if_changed(stop):
    """Run the new version of this file when it was edited since the queue started (between jobs only)."""
    if Path(__file__).stat().st_mtime == START_MTIME:
        return
    RQ.log('best queue: file changed, reloading')
    if stop:
        stop()
    RQ.stop_models()
    os.execv(sys.executable, [sys.executable, __file__])


START_MTIME = Path(__file__).stat().st_mtime


def main():
    J = jobs()
    RQ.stop_stray_engines()
    RQ.pause(True)
    serving, stop = None, None
    try:
        for i, j in enumerate(J):
            if (ROOT / j['run'] / 'DONE').exists():
                continue
            reload_if_changed(stop)
            if not installed(j['model']):
                j.update(state='waiting: model not on disk'); write_progress(J); continue
            RQ.wait_for_disk()
            if RQ.engine_of(j['model']) != (RQ.engine_of(serving) if serving else None) or (serving and serving != j['model']):
                if stop:
                    stop(); stop, serving = None, None
            if RQ.engine_of(j['model']) and serving != j['model']:
                RQ.stop_models()
                try:
                    stop, serving = local_engines.serve(j['model']), j['model']
                except Exception as e:
                    j.update(state='failed', rc=f'server: {str(e)[:200]}'); write_progress(J); continue
            elif not RQ.engine_of(j['model']):
                RQ.stop_models()
            log = ROOT / 'results' / 'bench-logs' / f"best-{i:03d}-{RQ.slug(j['model'])}-{RQ.slug(j['desc'])}.log"
            j.update(state='running', started=time.time())
            write_progress(J, i)
            RQ.log('best start', j['model'], j['desc'])
            with open(log, 'w') as out:
                rc = subprocess.run(j['cmd'], cwd=ROOT, stdout=out, stderr=subprocess.STDOUT).returncode
                if rc == 0:
                    (ROOT / j['run']).mkdir(parents=True, exist_ok=True)
                    (ROOT / j['run'] / 'DONE').touch()
                    if j['after']:
                        subprocess.run(j['after'], cwd=ROOT, stdout=out, stderr=subprocess.STDOUT)
            j.update(state='done' if rc == 0 else 'failed', ended=time.time(), rc=rc)
            write_progress(J)
            RQ.log('best end', j['model'], j['desc'], 'rc', rc)
        subprocess.run([PY, 'run_conditions.py'], cwd=ROOT)
        subprocess.run([PY, 'bench_issues.py'], cwd=ROOT)   # dry run: what bench_issues.py --apply would file
        RQ.log('BEST_QUEUE_DONE')
    finally:
        if stop:
            stop()
        RQ.stop_models()
        write_progress(J)
        RQ.pause(False)


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))   # so `finally` resumes mini
    main()
