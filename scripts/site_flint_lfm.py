#!/usr/bin/env python3
"""The Flint vs LFM page (2026-12-09, owner: "liquid and flint are clearly the best, lets focus on those 2"; "publish
latest numbers on the gh pages"). Every number is computed here from the result files; none is typed by hand.

    .venv/bin/python scripts/site_flint_lfm.py [--results PATH]

Reads results/quick-check/, results/think-less-v1/ and results/agentic-v1..v4-*; writes site/flint-lfm.html and
site/data/flint-lfm.json.
"""
import argparse, glob, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import site_build as SB  # noqa: E402

E = SB.E
MODELS = {   # the two models: what they are, and the result names of their runs
    "flint": dict(name="Flint 1.1", full="RecursiveSI flint-v1.1, 39.8B, Unsloth Dynamic Q3_K_XL GGUF (18.5 GB)",
                  quick=[("Ollama", "flint-1.1-40b-ud-q3_k_xl"), ("llama.cpp", "llamacpp-flint-1.1-q3")],
                  think="llamacpp-flint-1.1-q3", agent=[("Ollama, thinking off", "flint-40b-off-r1")]),
    "lfm": dict(name="LFM2.5-8B-A1B", full="Liquid AI LFM2.5-8B-A1B, 8.3B MoE with 1.5B active, Q4_K_M GGUF (5.2 GB)",
                quick=[("llama.cpp", "llamacpp-lfm2.5-8b-a1b"), ("llama.cpp, temperature 0.2", "llamacpp-lfm2.5-8b-a1b-t02")],
                think="llamacpp-lfm2.5-8b-a1b",
                agent=[("llama.cpp, thinking high", "lfm-base-r1"), ("llama.cpp, thinking high, temperature 0.2", "lfm-t02-r1"),
                       ("llama.cpp, temperature 0.2, tool calls fixed (think-proxy tools)", "lfm-tools-r1")]),
}
AGENT_BENCHES = ["agentic-v1", "agentic-v2", "agentic-v3", "agentic-v4"]


def load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def quick(res, slug):
    d = load(res / "quick-check" / f"{slug}.json")
    if not d:
        return None
    s = d["score"]
    pre = (d.get("prefill") or {}).get("32k") or {}
    return dict(when=d.get("when"), smarts=s["smarts"], of=s["of"], recall=s["recall"], agent=bool(s["agent"]),
                median_s=s.get("median_answer_s"), decode_tok_s=d.get("decode_tok_s") if (d.get("decode_tok_s") or 0) < 1000 else None,
                prefill_32k_tok_s=pre.get("tok_s"), idle_gb=d.get("idle_gb"), peak_gb=d.get("peak_gb"))


def think(res, slug):
    out = {}
    for p in sorted((res / "think-less-v1" / slug).glob("*.json")):
        if ".dry-run" in p.name:
            continue
        r = load(p)
        if r and r.get("summary"):
            s = r["summary"]
            out[p.stem] = dict(passed=s["passed"], of=s["of"], mean_s=s["mean_seconds"], thinking_chars=s["thinking_chars"],
                               errors=s["errors"], split="held" if p.stem.endswith(".held") else "dev")
    return out


def agent(res, name):
    out, tasks = {}, []
    for b in AGENT_BENCHES:
        rs = [load(f) for f in sorted(glob.glob(str(res / f"{b}-{name}" / "*" / "result.json")))]
        rs = [r for r in rs if r]
        if not rs:
            continue
        g = lambda r, k: r.get(k) or 0
        out[b] = dict(tasks=len(rs), solved=sum(bool(r.get("solved")) for r in rs),
                      hidden=sum(g(r, "hidden_passed") for r in rs), hidden_of=sum(g(r, "hidden_total") for r in rs),
                      mean_s=round(sum(g(r, "wall_s") for r in rs) / len(rs)),
                      short_runs=sum(g(r, "wall_s") < 15 for r in rs))
        tasks += [dict(bench=b, task=r["task"], solved=bool(r.get("solved")), hidden=r.get("hidden_passed"),
                       hidden_of=r.get("hidden_total"), seconds=round(g(r, "wall_s"))) for r in rs]
    return out, tasks


def collect(res):
    data = dict(made=time.strftime("%Y-%m-%d %H:%M"), models={})
    for key, m in MODELS.items():
        d = dict(name=m["name"], full=m["full"], quick={}, think=think(res, m["think"]), agent={}, agent_tasks={})
        for label, slug in m["quick"]:
            q = quick(res, slug)
            if q:
                d["quick"][label] = q
        for label, name in m["agent"]:
            a, t = agent(res, name)
            if a:
                d["agent"][label], d["agent_tasks"][label] = a, t
        data["models"][key] = d
    return data


def fmt(x, unit=""):
    return "–" if x is None else f"{x}{unit}"


def page(data):
    F, L = data["models"]["flint"], data["models"]["lfm"]
    parts = [f'<h1>Flint vs LFM (Liquid)</h1><p class="lede">The two local models we focus on (2026-12-09): <strong>{E(F["name"])}</strong>, '
             f'{E(F["full"])}; and <strong>{E(L["name"])}</strong>, {E(L["full"])}. Both run on a Mac mini M6 with 32 GB. '
             f'Latest numbers, generated {E(data["made"])}.</p>']

    # verdict lines, computed
    def total(a):
        return sum(x["solved"] for x in a.values()), sum(x["tasks"] for x in a.values())
    lines = []
    fa = next(iter(F["agent"].values()), None)
    la = L["agent"]
    if fa:
        s, n = total(fa)
        lines.append(f"<li><strong>Coding agent:</strong> {E(F['name'])} solved {s} of {n} agent tasks (agentic v1-v4).")
    for label, a in la.items():
        s, n = total(a)
        short = sum(x["short_runs"] for x in a.values())
        lines.append(f"<li>{E(L['name'])} ({E(label)}): {s} of {n}; {short} runs ended within 15 seconds.")
    lb, lf = L["think"].get("baseline.held"), L["think"].get("fanout-k4-m1.held")
    if lb and lf:
        lines.append(f"<li><strong>Reasoning (held-out items):</strong> {E(L['name'])} with 4 answers at once (fan-out) "
                     f"{lf['passed']}/{lf['of']} at {lf['mean_s']} s per item, vs {lb['passed']}/{lb['of']} at {lb['mean_s']} s with default settings.")
    fq = F["quick"].get("llama.cpp") or {}
    lq = L["quick"].get("llama.cpp, temperature 0.2") or L["quick"].get("llama.cpp") or {}
    if fq and lq:
        lines.append(f"<li><strong>Speed and memory:</strong> {E(L['name'])} writes {fmt(lq.get('decode_tok_s'))} tokens/s at "
                     f"{fmt(lq.get('peak_gb'))} GB peak; {E(F['name'])} {fmt(fq.get('decode_tok_s'))} tokens/s at {fmt(fq.get('peak_gb'))} GB.")
    parts.append("<h2>In short</h2><ul>" + "".join(lines) + "</ul>")

    # quick check
    rows = []
    for m in (F, L):
        for label, q in m["quick"].items():
            # 2026-12-09 07:50: the recall test began giving thinking models on llama.cpp room to answer (before, the
            # answer limit ended inside their thinking: an empty answer, scored as a miss)
            early = label.startswith("llama.cpp") and (q["when"] or "") < "2026-12-09 07:50"
            rows.append([E(m["name"]) + f"<br><small>{E(label)}</small>", f"{q['smarts']}/{q['of']}", f"{q['recall']}/3" + ("*" if early else ""),
                         "yes" if q["agent"] else "no", fmt(q["median_s"], " s"), fmt(q["decode_tok_s"]), fmt(q["prefill_32k_tok_s"]),
                         fmt(q["peak_gb"], " GB"), E(q["when"] or "")])
    parts.append("<h2>Quick check</h2><p>12 short tasks (math, logic, code, tools, JSON, Japanese, French), recall of a value hidden "
                 "in 4k and 32k tokens of code, and one agent task. Memory: the model server's own process.</p>"
                 + SB.table(["Model", "Short tasks", "Recall", "Agent task", "Median answer", "Writes (tok/s)", "Reads 32k (tok/s)", "Peak RAM", "Measured"],
                            rows, num_cols=(1, 2, 4, 5, 6, 7))
                 + "<p><small>* Measured before the recall test gave thinking models room to answer on llama.cpp: the answer "
                   "limit ended inside the model's thinking, so an empty answer counted as a miss. Rerun pending.</small></p>")

    # reasoning set
    rows = []
    for m in (F, L):
        t = m["think"]
        base = t.get("baseline")
        for name, r in sorted(t.items(), key=lambda kv: (kv[1]["split"], -kv[1]["passed"], kv[1]["mean_s"])):
            rows.append([E(m["name"]), E(name.replace(".held", "")), r["split"], f"{r['passed']}/{r['of']}", fmt(r["mean_s"], " s"),
                         fmt(r["thinking_chars"]), r["errors"]])
    parts.append("<h2>Reasoning set (think-less-v1)</h2><p>Math (GSM8K), code (HumanEval+), knowledge (MMLU-Pro) and instruction "
                 "following (IFEval). <em>dev</em> items pick the settings; <em>held</em> items were never used to pick them. "
                 "Settings: cap-Nk closes the thinking at N thousand tokens; fanout-k4-m1 runs 4 answers at once and keeps the first; "
                 "concise asks for short reasoning; nothink turns thinking off.</p>"
                 + SB.table(["Model", "Setting", "Items", "Right", "Time per item", "Thinking (chars)", "Errors"], rows, num_cols=(3, 4, 5, 6)))

    # agent benches
    rows = []
    for m in (F, L):
        for label, a in m["agent"].items():
            for b in AGENT_BENCHES:
                if b in a:
                    x = a[b]
                    rows.append([E(m["name"]) + f"<br><small>{E(label)}</small>", b, f"{x['solved']}/{x['tasks']}" + (" (partial)" if x["tasks"] < 5 else ""),
                                 f"{x['hidden']}/{x['hidden_of']}", fmt(x["mean_s"], " s")])
    parts.append("<h2>Coding agent (agentic v1-v4)</h2><p>Real coding tasks run by the pi agent through agentbox's harness; a task "
                 "counts as solved when its hidden tests pass. Runs marked partial are still going.</p>"
                 + SB.table(["Model", "Bench", "Solved", "Hidden tests", "Mean time"], rows, num_cols=(2, 3, 4)))
    parts.append('<p>Data: <a href="data/flint-lfm.json">flint-lfm.json</a>; made by '
                 f'<a href="{SB.REPO}scripts/site_flint_lfm.py">site_flint_lfm.py</a>.</p>')
    return SB.shell("Flint vs LFM (Liquid)", "\n".join(parts), "flint-lfm.html",
                    desc="Flint 1.1 and LFM2.5-8B-A1B on a 32 GB Mac mini: quick check, reasoning, coding agent, speed and memory")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(ROOT / "results"))
    a = ap.parse_args()
    data = collect(Path(a.results).expanduser())
    (ROOT / "site" / "data").mkdir(parents=True, exist_ok=True)
    (ROOT / "site" / "data" / "flint-lfm.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
    (ROOT / "site" / "flint-lfm.html").write_text(page(data))
    print("wrote site/flint-lfm.html and site/data/flint-lfm.json")


if __name__ == "__main__":
    main()
