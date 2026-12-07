#!/usr/bin/env python3
"""Full bench of the 3-bit Inkling (asked for on 2026-12-03: "i want a full bench for inkling 3-bits").

The 3-bit build (local inkling-2-mini:26b-a5b-iq3: the ISTA-DASLab IQ3_S GGUF with Ollama's own Inkling format) matched
the 4-bit one on mini's bench at 16.6 GB instead of 23.7 GB; nobody knows yet how it codes. Every bench a new model gets
(best_queue.py phase 5), plus the media, music-code and Penpot benches the 4-bit build ran, most useful first. Same
settings as best_queue: best mode, thinking high, agentbox, mini paused while it runs, one GPU job at a time.

Waits until START_AT (night), then runs to the end. A finished job (DONE) is skipped, so it can be started again:
    cd ~/Code/colibri-poc && setsid nohup .venv/bin/python results/full_iq3.py > results/full-iq3.out 2>&1 &
"""
import datetime, os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import best_queue as BQ   # noqa: E402

M = 'inkling-2-mini:26b-a5b-iq3'
M4 = 'inkling-2-mini:26b-a5b-nvfp4'
START_AT = os.environ.get('START_AT', '22:00')
PAGES = str(Path.home() / 'Code/agentbench-pages/benches')
MINIMATON_SKILLS = str(Path.home() / 'Code/minimaton/dev/skills')


def pages_job(bench):
    """A bench that lives in agentbench-pages (as the 4-bit's runs: results/<bench>-inkling2-mlx-high)."""
    cmd = ['env', f'BENCHES_DIR={PAGES}', BQ.PY, 'agent_bench.py', 'run', '--bench', bench, '--name', 'inkling2-iq3-high',
           '--model', BQ.pi_model(M), '--thinking', 'high', '--mode', 'best', '--harness', 'agentbox', '--timeout', '3600']
    return BQ.raw(bench, M, cmd)


def ab3(bench, model):
    """A coding bench on agentbox 0.3.1 (keep-going, now carrying the cut turn's thinking; Inkling's thinking-budget and
    ship rules). 0.3.0 asked for on 2026-12-03 ("add a new bench with the updated harness for inkling 4 and 3 bits");
    0.3.1 the same evening, after the 3-bit's agentic-v6 errors ("look at the errors of the model and fix it in the
    harness"), with the 3-bit served at 128k tokens instead of Ollama's 32k GGUF default. New run names, so the 0.2.2
    and 0.3.0 runs stay as they are."""
    j = BQ.job(bench, model)
    old = j['cmd'][j['cmd'].index('--name') + 1]
    new = old.replace('-best-agentbox-r1', '-best-agentbox031-r1')
    j['cmd'][j['cmd'].index('--name') + 1] = new
    j.update(desc=f'{bench} agentbox 0.3.1', run=j['run'].replace(old, new))
    return j


def mini128(cases, model):
    """mini's English or language cases again (2026-12-03: "rerun all with quieter and bigger window"): the 3-bit is now
    served at 128k tokens; the 4-bit's numbers came from another script, so both run here the same way."""
    return BQ.raw(f'mini {cases} 128k', model, [BQ.PY, 'dropbox_bench.py', 'mini', '--mini-py', BQ.V33, '--model', BQ.pi_model(model),
                                                '--cases', cases, '--tag', f'{cases}-best-128k-r1'])


def quiet(j):
    """Every job through quiet_run.py: it starts on a quiet Mac (no ComfyUI job, SuperCollider render or other model)
    and its log ends with how many minutes something else was busy (2026-12-03: "rerun all with quieter")."""
    # mini's skills from Minimaton's source until the fix is deployed (2026-12-04: calendar, minimaton-code and
    # supercollider had headers pi could not parse, so mini never had them; the first calendar runs measured that)
    j['cmd'] = ['env', f'BENCH_MINI_SKILLS={MINIMATON_SKILLS}', BQ.PY, 'results/quiet_run.py', j['model'], '--', *j['cmd']]
    return j


def calendar(model):
    """The mini calendar bench (dropbox_bench.py calendar); was results/full_calendar.py, folded in on 2026-12-03."""
    # r2 (2026-12-04): r1 ran without the calendar skill (its header did not parse), so it measured nothing
    return BQ.raw('calendar r2', model, [BQ.PY, 'dropbox_bench.py', 'calendar', '--model', BQ.pi_model(model), '--tag', 'r2'])


CODING = ('agentic-v4', 'agentic-v6', 'agentic-v5', 'agentic-v1', 'agentic-v2', 'agentic-v3')


def jobs():
    by = {j['desc']: j for j in BQ.new_model_jobs(M)}
    J = [by['mini en'], by['mini lang'], by['agentic-v4 agentbox']]   # done on agentbox 0.2.2 (kept for the record)
    J += [calendar(M), calendar(M4)]   # short: first
    J += [mini128(c, m) for m in (M, M4) for c in ('en', 'lang')]   # mini again: the 3-bit at 128k, both on a quiet Mac
    # both builds, the updated harness; the hard comparison first (2026-12-04: agentic-v4 and v6 on both builds, then
    # the rest), both served at 128k tokens
    J += [ab3(b, m) for m in (M, M4) for b in ('agentic-v4', 'agentic-v6')]
    J += [ab3(b, m) for m in (M, M4) for b in CODING if b not in ('agentic-v4', 'agentic-v6')]
    J += [by[d] for d in ('vision-v1 think on', 'vision-v2 think on', 'vision-v3 think on', 'family standard', 'family hard', 'family expert')]
    J += [pages_job(b) for b in ('music-code-v1', 'media-v1', 'media-v2', 'penpot-v1', 'penpot-v2')]
    # arena-analysis-v1, arena-v4, arena-v4-open: left out for now (2026-12-03: "don't do the arena benches just now")
    return [quiet(j) for j in J]


def wait_for_night():
    while True:
        now = datetime.datetime.now().strftime('%H:%M')
        if not ('06:00' < now < START_AT):
            return
        time.sleep(60)


if __name__ == '__main__':
    BQ.PROGRESS = BQ.ROOT / 'results' / 'full-iq3-progress.json'
    BQ.jobs = jobs
    BQ.reload_if_changed = lambda stop: None   # an edit to best_queue.py must not swap in its whole queue
    print('full bench of', M, ':', len(jobs()), 'jobs, starting at', START_AT, flush=True)
    wait_for_night()
    import signal
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    BQ.main()
