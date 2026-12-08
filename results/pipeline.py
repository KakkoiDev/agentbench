#!/usr/bin/env python3
"""How a model is benched here (the owner's practice, 2026-12-04; docs/bench-practice.md):

    pipeline.py smoke   MODEL[,MODEL...]        every new model: smoke test, then the quick screen (~1 h a model)
    pipeline.py improve MODEL[,MODEL...]|auto   on request: the harness improves itself on the model(s) (auto_harness.py)
    pipeline.py full    MODEL[,MODEL...]|auto   on request: every bench, uncapped, best mode (the long ones included)
    pipeline.py script 'PATH [ARGS]'            a one-off GPU script through the queue (mini paused while it runs)
    pipeline.py status                          what has been smoked, screened, improved and fully benched

MODEL as the benches name it: an Ollama tag (inkling-2-mini:26b-a5b-iq3) or engine/id (mlxvlm/inkling-2-mini-mlx-3bit;
a new local-engine model needs its entry in benches/local_engines.py first). auto = the screen's best, and a close second.
Each command waits for the GPU (one bench job at a time) and pauses mini only while a step runs.
    cd ~/Code/colibri-poc && nohup .venv/bin/python results/pipeline.py smoke MODEL >> results/pipeline.out 2>&1 &
"""
import json, os, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_benches as R   # noqa: E402

ROOT, PY = R.ROOT, R.PY
RUNNER = __import__('re').compile(r'^\S*python[\d.]*\s+\S*results/(fast_loop|resume_benches|auto_harness|pipeline)\.py\b')


def busy_runners():
    """Bench runner processes other than this one (Python processes only: a shell whose command line mentions a runner
    is not one)."""
    out = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout.splitlines()
    return [l.strip() for l in out if RUNNER.match(l.strip().split(None, 1)[-1]) and l.split()[0] != str(os.getpid())]


def wait_turn():
    """One runner at a time: wait while another bench runner is at work."""
    while busy_runners():
        time.sleep(60)


def prepare(m):
    """A local-engine model being downloaded: wait for it. A Qwen4 '-ple' folder that does not exist yet: built from its
    source folder (the n-gram table stays on disk; hard links, no copy)."""
    if not R.RQ.engine_of(m) or m not in R.local_engines.MODELS:
        return
    path = Path(R.local_engines.MODELS[m]['path'])
    src = path.with_name(path.name[:-4]) if path.name.endswith('-ple') else path
    while list((src / '.cache/huggingface/download').glob('*.incomplete')) or \
            subprocess.run(['pgrep', '-f', f'hf download .*--local-dir {src.name}'], capture_output=True).returncode == 0:
        R.RQ.log('waiting for the download of', src.name)
        time.sleep(120)
    if path != src and not path.exists() and src.exists():
        R.RQ.log('building', path.name, 'from', src.name)
        subprocess.run([str(Path.home() / 'Code/mlx-vlm-inkling/.venv/bin/python'), 'benches/general/qwen4_external_ple.py',
                        str(src), str(path)], cwd=ROOT)


def models_of(arg):
    if arg == 'auto':
        import auto_harness
        return auto_harness.contenders([m for m in R.PLANNED if m in R.smoke_ok()])
    return arg.split(',')


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ('smoke', 'improve', 'full', 'status', 'script'):
        sys.exit(__doc__)
    if a[0] == 'status':
        return subprocess.run([PY, 'results/fast_loop.py', 'report'], cwd=ROOT)
    if len(a) < 2:
        sys.exit(__doc__)
    wait_turn()
    if a[0] == 'script':   # a one-off GPU script (a check, a measurement): mini paused while it runs
        R.yield_to_mini()
        R.RQ.pause(True)
        R.RQ.stop_stray_engines()   # a server left by a stopped script would hold the port (2026-12-06)
        try:
            rc = subprocess.run([PY, *a[1].split()], cwd=ROOT).returncode
        finally:
            R.RQ.stop_stray_engines()
            R.RQ.stop_models()
            R.RQ.pause(False)
        R.RQ.log('PIPELINE_DONE script', a[1], 'rc', rc)
        return rc
    models = models_of(a[1])
    R.RQ.log('pipeline', a[0], models)
    if a[0] in ('improve', 'full'):   # 2026-12-06: no longer run starts on a model before its smoke has fully run
        import bench_smoke
        for m in models:
            prepare(m)
        R.smoke(models)
        bad = [m for m in models if m not in R.smoke_ok()]
        if bad:
            R.RQ.log('smoke failed, skipped:', bad)
        models = [m for m in models if m not in bad]
        if a[0] == 'full':
            bench_smoke.run(models)
        if not models:
            R.RQ.log('PIPELINE_DONE', a[0], 'no model passed its smoke')
            return 1
    if a[0] == 'smoke':
        for m in models:
            if m not in R.PLANNED:
                R.PLANNED.append(m)
        for m in models:
            prepare(m)
        R.smoke(models)
        ok = [m for m in models if m in R.smoke_ok()]
        R.RQ.log('smoke passed:', ok, 'failed:', [m for m in models if m not in ok])
        if ok:   # every bench's setup, one short case each, before any longer run (2026-12-06)
            import bench_smoke
            bench_smoke.run(ok)
            R.RQ.log('bench smoke:', {m: sorted(bench_smoke.broken(m)) or 'all set up' for m in ok})
            subprocess.run([PY, 'results/fast_loop.py', 'screen', '--models', ','.join(ok)], cwd=ROOT)
    elif a[0] == 'improve':
        subprocess.run([PY, 'results/auto_harness.py', '--models', ','.join(models)], cwd=ROOT)
    else:
        chk = ROOT / 'results/apc-check.json'   # MLX prefix caching: on for the full bench once the check showed it safe and faster
        if chk.exists():
            c = json.loads(chk.read_text())
            if all(c.get('same_answers') or [False]) and c['on']['summary']['cached_tokens'] > 0 \
                    and c['on']['summary']['prefill_s'] < c['off']['summary']['prefill_s']:
                os.environ['MLXVLM_APC'] = '1'
                R.RQ.log('MLX prefix caching on (results/apc-check.json)')
        st = ROOT / 'results/auto-harness/state.json'
        if st.exists() and json.loads(st.read_text()).get('best'):   # confirm the improved harness: the full bench runs on it
            os.environ['PATH'] = f"{ROOT / 'results/auto-harness/bin'}:{os.environ['PATH']}"
            R.RQ.log('full bench on the improved harness (agentbox branch auto-harness, best attempt)')
        R.main(J=[j for m in models for j in R.full_jobs(m)], smoke_models=models, name='full-' + '-'.join(R.RQ.slug(m) for m in models))
    R.RQ.log('PIPELINE_DONE', a[0], models)


if __name__ == '__main__':
    # 2026-12-08: the exit code reaches the queue (a script that crashed was logged "end 57 rc 0")
    rc = main()
    sys.exit(rc if isinstance(rc, int) else 0)
