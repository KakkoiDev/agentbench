"""Rankings page (2026-11-29): which local model is best for each job, from every bench run we kept.

A ranking compares models on the same items only: each scenario names its bench and, where runs differ in size (a
smoke run of 2 coding tasks against the full 5, 3 expert jobs against 10), the items every model was graded on. Each
item is averaged over a model's runs; a model's score is the mean over items. For each model its best setup counts
(the benches measure the best result a model can give, not a default).

Then #1 is compared with every other model item by item (scripts/compare_runs.py: paired differences, Student's t
over items). A model whose gap to #1 is inside the 95% interval is marked as tied with it: with a handful of items,
a few points are noise.
"""
import json
import math
from collections import defaultdict
from pathlib import Path

import compare_runs as CR

# bench, title, what it measures, the items to compare on (None: the bench's full item set)
SCENARIOS = [
    ("assistant-en", "Home assistant, English", "14 everyday requests to the family assistant (mini, on pi): answers, files, "
     "reminders, and staying quiet when a message is not for it.", None),
    ("assistant-lang", "Home assistant, Japanese and French", "8 requests in Japanese and French: does it answer in the "
     "right language and get the job done.", None),
    ("family-jobs", "Family jobs", "12 practical multi-step jobs on the family's files (budgets, schedules, documents), "
     "pass or fail.", None),
    ("family-hard", "Hard family jobs", "10 harder jobs graded in 56 steps.", None),
    ("family-expert", "Expert jobs", "Long jobs needing domain care (a medication schedule across a dose change, an ID "
     "audit, a trip budget in three currencies), graded step by step. Compared on the 3 jobs every model ran.",
     ["x-medical", "x-idaudit", "x-travel"]),
    ("coding-v4", "Coding agent, hard tasks", "pi on the hard suite: 5 tasks graded by 52 hidden tests, made so that no "
     "model solves everything.", ["busy-intervals", "calc-evaluator", "ics-recurrence", "json-patch", "money-multicurrency"]),
    ("coding-v4-2", "Coding agent, hard tasks, newest models included", "The 2 tasks of the hard suite that every model ran, "
     "including the ones benched since (multi-currency money across 4 files, overlap counting for 200,000 intervals).",
     ["money-multicurrency", "busy-intervals"]),
    ("coding-v5", "Coding agent, Aider polyglot exercises", "15 of the hardest Python exercises from Aider's polyglot "
     "benchmark, graded by 312 official hidden tests.", None),
    ("vision-v2", "Reading images, harder", "10 harder images (dense documents, small text, charts); suite v1's 25 easier "
     "images are below.", None),
    ("vision-v1", "Reading images", "25 screenshots, documents, photos and charts.", None),
    ("translation", "Translation", "Short chat messages between English, Japanese and French (chrF, higher is better).", None),
]
HOSTED = ("deepseek/",)  # hosted reference models: shown, not ranked
# Runs the collector keeps but that say nothing about the model (reason shown on the page)
BROKEN = {
    "agentic-v4-ds4-deepseek-v4-1-flash-q2-smoke": "its tool calls never reached the model through ds4",
    "expert-smoke-ds4-deepseek-v4-1-flash-q2": "its tool calls never reached the model through ds4",
    "agentic-v4-qwen3-8-27b-mtp-q4-k-m-smoke": "Ollama reserved context for 4 requests at once and spilled the model onto the CPU",
    "agentic-v4-huihui-ai-qwen3-8-abliterated-27b-smoke": "Ollama reserved context for 4 requests at once and spilled the model onto the CPU",
    "agentic-v4-mtplx-qwen3-8-27b-optimized-smoke": "MTPLX's memory guard aborted its prompts",
    "agentic-v4-slotstream-qwen3-8-flash-next-4bit-smoke": "the engine stopped answering on one task",
}


def broken(run):
    return next((why for k, why in BROKEN.items() if k in run), None)


def usable(r):
    return (not r.get("set_aside") or r["set_aside"] == "incomplete run") and not broken(r.get("run", ""))


def scenario_scores(rows, res, bench, items):
    """{model: (setup, {item: [scores]}, runs, minutes)} with each model's best setup on these items."""
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["bench"] != bench.removesuffix("-2") or not usable(r) or not r.get("run"):
            continue
        d = Path(res) / r["run"]
        it = CR.items_of(d) if d.is_dir() else {}
        n_all = len(it) or 1
        secs = r.get("seconds_each") or ((r.get("minutes") or 0) * 60 / n_all) or None
        if r["bench"] == "coding-v4" and not it:
            continue
        if items:
            if not all(k in it for k in items):
                continue
            it = {k: it[k] for k in items}
        elif not it:  # benches whose runs have no item files (translation, vision): the run score is one item
            it = {"all": (r["score"] / r["out_of"] if r.get("out_of") else r["score"], None)}
        by[r["model"]][r["setup"]].append((it, dict(r, _secs=secs)))
    out = {}
    for model, setups in by.items():
        best = None
        for setup, runs in setups.items():
            per = defaultdict(list)
            for it, _ in runs:
                for k, (s, _t) in it.items():
                    per[k].append(s)
            if items and set(per) != set(items):
                continue
            mean = sum(sum(v) / len(v) for v in per.values()) / len(per)
            mins = [r["_secs"] for _, r in runs if r.get("_secs")]
            outs = sum(timeouts(Path(res) / r["run"], per) for _, r in runs)
            key = (mean, len(runs))
            if best is None or key > best[0]:
                best = (key, setup, dict(per), len(runs), sum(mins) / len(mins) if mins else None, outs)
        if best:
            out[model] = dict(setup=best[1], items=best[2], runs=best[3], mean=best[0][0], secs=best[4], timeouts=best[5],
                              setups_tried=len(setups))
    return out


def timeouts(d, items):
    """Items of this run that hit the time limit (the agent was stopped, its work so far graded)."""
    n = 0
    f = d / "results.json"
    if f.exists():
        for r in json.loads(f.read_text()).get("rows", []):
            if r.get("id") in items and "took longer than" in str(r.get("why", "")):
                n += 1
    for f in d.glob("*/result.json"):
        r = json.loads(f.read_text())
        if r.get("task") in items and r.get("timed_out"):
            n += 1
    return n


def rank(scores):
    """Ranked list of (model, info) for local models, each with its paired comparison to #1."""
    # same score: the faster model first
    local = sorted(((m, s) for m, s in scores.items() if not m.startswith(HOSTED)),
                   key=lambda x: (-round(x[1]["mean"], 6), x[1]["secs"] or math.inf))
    if not local:
        return [], []
    top = local[0][1]["items"]
    out = []
    for i, (m, s) in enumerate(local):
        p = None if i == 0 else CR.paired(s["items"], top)  # b - a: #1 minus this model
        tied = i == 0 or (p is not None and not p["significant"])
        out.append((m, dict(s, rank=i + 1, vs_top=p, tied=tied)))
    hosted = sorted(((m, s) for m, s in scores.items() if m.startswith(HOSTED)), key=lambda x: -x[1]["mean"])
    return out, hosted


def composite(ranked, benches, models):
    """Mean of a model's scenario scores over these benches (models with all of them)."""
    out = {}
    for m in models:
        vals = [ranked[b].get(m) for b in benches]
        if all(v is not None for v in vals):
            out[m] = sum(vals) / len(vals)
    return dict(sorted(out.items(), key=lambda x: -x[1]))


def collect(S, res):
    """Everything the page shows, as data (also written to site/data/rankings.json)."""
    names = {}
    for m in S.models:
        for k in m["keys"]:
            names[k] = (m["name"], m["slug"])
    data = dict(scenarios=[], broken=sorted(set(BROKEN.values())))
    means = {}
    for bench, title, what, items in SCENARIOS:
        sc = scenario_scores(S.rows, res, bench, items)
        ranked, hosted = rank(sc)
        means[bench] = {m: s["mean"] for m, s in ranked}
        data["scenarios"].append(dict(bench=bench, title=title, what=what, items=items, ranked=[
            dict(model=m, name=names.get(m, (m, None))[0], slug=names.get(m, (m, None))[1], **{k: v for k, v in s.items() if k != "items"},
                 n_items=len(s["items"])) for m, s in ranked],
            hosted=[dict(model=m, mean=s["mean"], runs=s["runs"], setup=s["setup"]) for m, s in hosted]))
    # speed and memory, from the speed tests
    speed = {}
    for m, sp in S.speed.items():
        f = sp.get("first") or {}
        speed[m] = dict(write=f["out_tokens"] / f["out_s"] if f.get("out_s") else None,
                        read=f["prompt_tokens"] / f["prompt_s"] if f.get("prompt_s") else None,
                        gb=(sp.get("loaded") or {}).get("size_gb"),
                        par4=(sp.get("parallel-4") or {}).get("tokens_per_s"),
                        par1=(sp.get("parallel-1") or {}).get("tokens_per_s"))
    data["speed"] = speed
    allm = set().union(*[set(v) for v in means.values()])
    data["home"] = composite(means, ["assistant-en", "assistant-lang", "family-jobs", "family-hard"], allm)
    data["names"] = {k: v[0] for k, v in names.items()}
    data["slugs"] = {k: v[1] for k, v in names.items()}
    return data


def pct(x):
    return f"{x * 100:.0f}%"


def link(data, m, depth=0, tag=False):
    name, slug = data["names"].get(m, m), data["slugs"].get(m)
    from site_build import E
    t = f' <span class="note">{E(m)}</span>' if tag and name != m else ""
    return (f'<a href="{"../" * depth}models/{slug}.html">{E(name)}</a>' if slug else E(name)) + t


def scenario_table(data, sc):
    from site_build import E, table
    rows = []
    for r in sc["ranked"]:
        p = r.get("vs_top")
        single = p is not None and p["se"] != p["se"]  # one item: no error bar
        gap = "" if r["rank"] == 1 else (f'{p["diff"] * 100:.0f}' + ("" if single else f' &plusmn; {p["se"] * 100:.0f}') if p else "")
        mark = "#1" if r["rank"] == 1 else ("one score, no error bar" if single else "tied with #1" if r["tied"] else "behind #1")
        sp = data["speed"].get(r["model"], {})
        rows.append([f'{r["rank"]}. {link(data, r["model"])} <span class="note">{E(r["model"])}</span>',
                     pct(r["mean"]), f'{gap} <span class="note">{mark}</span>' if gap else f'<span class="note">{mark}</span>',
                     str(r["runs"]), E(r["setup"] or "") + (f' <span class="note">(of {r["setups_tried"]})</span>' if r.get("setups_tried", 1) > 1 else ""), (f'{r["secs"]:.1f}' if r["secs"] < 10 else f'{r["secs"]:,.0f}') if r.get("secs") else "",
                     str(r["timeouts"]) if r.get("timeouts") else "",
                     f'{sp["gb"]:g}' if sp.get("gb") else ""])
    head = ["Model", "Score", "Points behind #1 (± error)", "Runs", "Best setup (of setups tried)", "Seconds per item", "Items out of time", "GB loaded"]
    t = table(head, rows, num_cols=(1, 3, 5, 6, 7))
    if sc["hosted"]:
        t += ('<p class="note">Hosted reference, not ranked: ' + "; ".join(
            f'{E(h["model"])} {pct(h["mean"])} ({h["runs"]} run{"s" if h["runs"] > 1 else ""})' for h in sc["hosted"]) + ".</p>")
    return t


def picks(data):
    """The headline: the best local model per scenario, with the ones tied with it."""
    from site_build import E
    out = []
    for sc in data["scenarios"]:
        r = sc["ranked"]
        if not r:
            continue
        tied = [x for x in r[1:] if x["tied"]]
        full = [x for x in r if x["mean"] >= 0.999]
        if len(full) >= 5:
            out.append(f'<li><strong>{E(sc["title"])}:</strong> {len(full)} of {len(r)} models scored 100%, so this bench no '
                       f'longer separates them; the fastest of those: {link(data, r[0]["model"])}.</li>')
            continue
        tie = (f' Tied with it within the error bar: {", ".join(link(data, x["model"]) for x in tied[:4])}'
               + (f" and {len(tied) - 4} more" if len(tied) > 4 else "") + ".") if tied else " Clearly ahead of the rest."
        st = r[0].get("setups_tried", 1)
        how = f', its best of {st} setups' if st > 1 else ""
        out.append(f'<li><strong>{E(sc["title"])}:</strong> {link(data, r[0]["model"], tag=True)} ({pct(r[0]["mean"])}, '
                   f'{r[0]["runs"]} run{"s" if r[0]["runs"] > 1 else ""}{how}).{tie}</li>')
    return "".join(out)


def special(data):
    """Rankings that are not one bench: home use overall, speed, requests at once, small memory."""
    from site_build import table
    sp = data["speed"]
    rows = [[f"{i + 1}. {link(data, m, tag=True)}", pct(v), f'{sp[m]["gb"]:g}' if sp.get(m, {}).get("gb") else "",
             f'{sp[m]["write"]:.0f}' if sp.get(m, {}).get("write") else ""] for i, (m, v) in enumerate(list(data["home"].items())[:12])]
    home = table(["Model", "Mean of the 4 home benches", "GB loaded", "Writing tok/s"], rows, num_cols=(1, 2, 3))
    small = [(m, v) for m, v in data["home"].items() if sp.get(m, {}).get("gb") and sp[m]["gb"] <= 16]
    smallt = table(["Model", "Mean of the 4 home benches", "GB loaded"],
                   [[f"{i + 1}. {link(data, m, tag=True)}", pct(v), f'{sp[m]["gb"]:g}'] for i, (m, v) in enumerate(small[:8])], num_cols=(1, 2))
    fast = sorted(((m, s) for m, s in sp.items() if s.get("write")), key=lambda x: -x[1]["write"])
    fastt = table(["Model", "Writing tok/s", "Prompt reading tok/s", "GB loaded"],
                  [[f"{i + 1}. {link(data, m, tag=True)}", f'{s["write"]:.0f}', f'{s["read"]:.0f}' if s.get("read") else "",
                    f'{s["gb"]:g}' if s.get("gb") else ""] for i, (m, s) in enumerate(fast[:12])], num_cols=(1, 2, 3))
    par = sorted(((m, s) for m, s in sp.items() if s.get("par4")), key=lambda x: -x[1]["par4"])
    part = table(["Model", "4 requests at once, tok/s in all", "1 request, tok/s", "Gain"],
                 [[f"{i + 1}. {link(data, m, tag=True)}", f'{s["par4"]:.0f}', f'{s["par1"]:.0f}' if s.get("par1") else "",
                   f'x{s["par4"] / s["par1"]:.1f}' if s.get("par1") else ""] for i, (m, s) in enumerate(par[:12])], num_cols=(1, 2, 3))
    return home, smallt, fastt, part


def page(S, res):
    from site_build import E, shell
    data = collect(S, res)
    home, small, fast, par = special(data)
    secs = "".join(f"""<section class="sec" aria-labelledby="{E(sc['bench'])}"><div class="sec-h"><h2 id="{E(sc['bench'])}">{E(sc['title'])}</h2></div>
<p class="note">{E(sc['what'])}</p>{scenario_table(data, sc)}</section>""" for sc in data["scenarios"] if sc["ranked"])
    body = f"""
<div class="ptitle"><h1>Rankings</h1>
<p class="dek">Which local model to run on a 32 GB Mac mini M6, job by job, from every bench run we kept. Models are
compared on the same tasks, with error bars: "tied with #1" means the gap is within the noise of the runs we have.</p></div>
<section class="sec" aria-labelledby="best"><div class="sec-h"><h2 id="best">Best for each job</h2></div><ul class="list">{picks(data)}</ul></section>
<section class="sec" aria-labelledby="home"><div class="sec-h"><h2 id="home">Home use overall</h2></div>
<p class="note">The mean of the four home benches (assistant in English, in Japanese and French, family jobs, hard family
jobs), for models that ran all four.</p>{home}
<h3>With 16 GB or less loaded</h3>{small}</section>
<section class="sec" aria-labelledby="fast"><div class="sec-h"><h2 id="fast">Fastest replies</h2></div>
<p class="note">One request with the assistant's 4,700-token system prompt (speed test).</p>{fast}</section>
<section class="sec" aria-labelledby="par"><div class="sec-h"><h2 id="par">Several requests at once</h2></div>
<p class="note">4 fixed-length answers requested together: total output speed. A gain near x1 means the requests
wait in line.</p>{par}</section>
{secs}
<section class="sec" aria-labelledby="how"><div class="sec-h"><h2 id="how">How the rankings are made</h2></div><ul class="list">
<li>Every kept run from <a href="data/local-ai/runs.json">runs.json</a>; runs set aside by the collector stay out, and so
do runs that say nothing about the model: {E("; ".join(data["broken"]))}.</li>
<li>Each model is ranked with its best setup (harness, thinking level), since the benches measure the best result a
model can give. A model tried in many setups gets more chances at a lucky run, so a best-of-many single run is less
certain than its error bar says; the number of setups tried is shown.</li>
<li>The requests-at-once table is the speed test's quick sweep; the dedicated runs for Inkling are in the
<a href="reports/inkling.html">Inkling report</a>.</li>
<li>Items, not runs, are the unit: the gap to #1 is a paired difference over items with Student's t, after Miller,
<a href="https://arxiv.org/abs/2411.00640">Adding Error Bars to Evals</a>. Most models have one run per bench, so many
gaps are not significant yet.</li>
<li>Hosted models (DeepSeek through its API) are shown for reference and not ranked.</li>
<li>Data: <a href="data/rankings.json">rankings.json</a>; page built by <a href="https://github.com/KakkoiDev/agentbench/blob/main/scripts/site_rankings.py">site_rankings.py</a>.</li>
</ul></section>"""
    return shell("Rankings: the best local model for each job on a 32 GB Mac mini M6", body, "rankings.html",
                 desc="Local models ranked job by job on a 32 GB Mac mini M6: home assistant, family and expert jobs, coding, "
                      "images, translation, speed, requests at once, small memory; with error bars."), data
