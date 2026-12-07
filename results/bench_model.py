#!/usr/bin/env python3
"""Bench one model in tiers, fastest first (asked for on 2026-12-04: "organize the benches so that the fastest ones run
fast by default, so we have more data to judge if a model is worth it or not").

  quick     ~1 h: mini English and languages, calendar, family standard, agentic-v1, general-v1 (10 per suite).
            Enough to say whether a model is worth more time. Runs at once.
  standard  ~3 h more: family hard, agentic-v2, v3, v4, general-v1 (30 per suite). At night by default.
  full      overnight or longer: agentic-v5, v6, family expert, general-v1 complete, media, Penpot, music-code. At night.

Times are the medians of earlier runs on this Mac. Each tier starts only when the one before has ended, so results come
in fast-first. As every queue here: each job through quiet_run.py (a quiet Mac, busy minutes logged), mini paused while a
tier runs (resumed after), one GPU job at a time, a finished job (DONE) skipped when started again.

    cd ~/Code/colibri-poc && nohup .venv/bin/python results/bench_model.py ollama/inkling-2-mini:26b-a5b-iq3 >> results/bench-model.out 2>&1 &
    ... --upto quick          only the quick tier
    ... --now                 standard and full do not wait for the night
"""
import argparse, datetime, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import best_queue as BQ   # noqa: E402
import full_iq3 as F   # noqa: E402

TIERS = ('quick', 'standard', 'full')
NIGHT = ('22:00', '07:00')


def general(model, limit, name):
    return BQ.raw(f'general {name}', model, [BQ.PY, 'general_bench.py', 'run', '--model', BQ.pi_model(model), '--name', f'agentbox-{name}']
                  + (['--limit', str(limit)] if limit else []))


def jobs(model, tier):
    by = {j['desc']: j for j in BQ.new_model_jobs(model)}
    if tier == 'quick':
        J = [F.mini128('en', model), F.mini128('lang', model), F.calendar(model), by['family standard'],
             F.ab3('agentic-v1', model), general(model, 10, 'quick')]
    elif tier == 'standard':
        J = [by['family hard'], *[F.ab3(b, model) for b in ('agentic-v2', 'agentic-v3', 'agentic-v4')], general(model, 30, 'standard')]
    else:
        J = [*[F.ab3(b, model) for b in ('agentic-v5', 'agentic-v6')], by['family expert'], general(model, 0, 'full')]
        if not model.startswith('mlxvlm/'):   # the media, Penpot and music benches speak to Ollama
            J += [F.pages_job(b) for b in ('media-v1', 'media-v2', 'penpot-v1', 'penpot-v2', 'music-code-v1')] if model.endswith('iq3') else []
    return [F.quiet(j) for j in J]


def wait_for_night():
    while True:
        now = datetime.datetime.now().strftime('%H:%M')
        if now >= NIGHT[0] or now < NIGHT[1]:
            return
        time.sleep(60)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('model')
    p.add_argument('--upto', choices=TIERS, default='full')
    p.add_argument('--now', action='store_true', help='standard and full do not wait for the night')
    a = p.parse_args()
    import signal
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    BQ.reload_if_changed = lambda stop: None
    for tier in TIERS[:TIERS.index(a.upto) + 1]:
        if tier != 'quick' and not a.now:
            print(time.strftime('%F %T'), 'waiting for the night for the', tier, 'tier', flush=True)
            wait_for_night()
        print(time.strftime('%F %T'), 'tier', tier, 'start', a.model, flush=True)
        BQ.PROGRESS = BQ.ROOT / 'results' / f"bench-{BQ.RQ.slug(a.model)}-{tier}-progress.json"
        BQ.jobs = lambda: jobs(a.model, tier)
        BQ.main()
        print(time.strftime('%F %T'), 'tier', tier, 'end', a.model, flush=True)


if __name__ == '__main__':
    main()
