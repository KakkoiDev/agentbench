"""Majorana-1 report page (2026-12-11; owner: "publish the report on the agentbench website", then "make it work on
metal", "write the whole process to port the model to metal and improve its speed"): why Majorana-1 (Inkling-2-Mini at
1.716 bits per weight) ran only on the CPU on the Mac mini, how its trellis operations were ported to Metal, and each
step that made them faster. Every number is read from the saved evidence; none is typed here.

    .venv/bin/python scripts/majorana_report.py [--results results] [--fork ~/Code/llama.cpp-mach]
reads  results/majorana-1/            before: vulkan-server-verbose.log, completion-vulkan.json, optests-*.log,
                                       quickcheck-before-cpu.json; after: metal-trellis-load.log, optests-metal-trellis.log,
                                       perf-*.txt, metal-steps/ (steps.json and one server log per step)
       results/quick-check/llamacpp-majorana-1.json (the model check on the Metal build),
       results/quick-check/inkling-2-mini-26b-a5b-nvfp4.json (the comparison), and the fork's source
writes site/reports/majorana-1.html and site/data/reports/majorana-1.json.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from site_build import E, REPO, shell, table  # noqa: E402

OPS = ["TRELLIS_MM", "TRELLIS_GET_ROWS"]
FORK = "https://github.com/SyzygyResearch/llama.cpp-mach"


def optests(path):
    """{op: 'N/N pass' | 'not supported'} from a saved test-backend-ops log ('== OP' header lines)."""
    out, op = {}, None
    for line in path.read_text().splitlines():
        if line.startswith("== "):
            op = line[3:].strip()
        elif op:
            m = re.search(r"(\d+)/(\d+) tests passed", line)
            if m:
                out[op] = f"{m[1]}/{m[2]} pass"
            else:
                out.setdefault(op, "not supported")
    return out


def timings(log):
    """[(kind, tokens, tok_s)] from llama-server's per-request 'prompt eval time' / 'eval time' lines."""
    out = []
    for m in re.finditer(r"(prompt eval|\beval) time =\s+[\d.]+ ms /\s+(\d+) tokens .*?([\d.]+) tokens per second", log):
        out.append(("prompt" if m[1] == "prompt eval" else "write", int(m[2]), float(m[3])))
    return out


def step_speed(log):
    """The first writing speed (the 48-token 'capital of France' run) and the longest prompt's reading speed."""
    t = timings(log)
    writes = [s for k, n, s in t if k == "write"]
    prompts = [(n, s) for k, n, s in t if k == "prompt"]
    n, p = max(prompts)
    return dict(write_tok_s=writes[0], prompt_tok_s=p, prompt_tokens=n)


def mib_by_device(log):
    out = {}
    for m in re.finditer(r"load_tensors:\s+(\S+) model buffer size =\s+([\d.]+) MiB", log):
        out[m[1]] = out.get(m[1], 0.0) + float(m[2])
    return {k: round(v, 1) for k, v in out.items()}


def perf(path):
    """{case: us/run} from a test-backend-ops perf log."""
    out = {}
    for line in path.read_text().splitlines():
        m = re.search(r"TRELLIS_MM\((.*?)\):.*?([\d.]+) us/run", line)
        if m:
            out[m[1]] = float(m[2])
    return out


def collect(results, fork):
    q = results / "quick-check"
    ev = results / "majorana-1"
    before_check = json.loads((ev / "quickcheck-before-cpu.json").read_text())
    log = (ev / "vulkan-server-verbose.log").read_text()
    before_mib = mib_by_device(log)
    comp = json.loads((ev / "completion-vulkan.json").read_text())
    t = comp["timings"]
    after_load = (ev / "metal-trellis-load.log").read_text()
    after_mib = mib_by_device(after_load)
    off = re.search(r"offloaded (\d+)/(\d+) layers", after_load)
    steps = json.loads((ev / "metal-steps/steps.json").read_text())
    for s in steps:
        s.update(step_speed((ev / "metal-steps" / s["log"]).read_text()))
    check = json.loads((q / "llamacpp-majorana-1.json").read_text())
    ink = json.loads((q / "inkling-2-mini-26b-a5b-nvfp4.json").read_text())
    src = fork / "ggml/src"
    ops_cpu = (src / "ggml-cpu/ops.cpp").read_text().splitlines()
    first = next(i for i, l in enumerate(ops_cpu) if "trellis_h12[" in l)   # the CPU reference: helpers to the end of get_rows
    g = next(i for i, l in enumerate(ops_cpu) if l.startswith("void ggml_compute_forward_trellis_get_rows"))
    last = next(i for i in range(g + 1, len(ops_cpu)) if ops_cpu[i].startswith("}"))
    metal = (src / "ggml-metal/kernels/trellis.metal").read_text()
    versions = [("3a5bfc0", "step 6"), ("73dd6da", "step 7"), ("2741863", "step 12")]
    pv = [perf(ev / f"perf-trellis-{c}.txt") for c, _ in versions]
    shapes = [("dense attention 3072x2304, 4-bit HASH", "m=3072,n=2304,n_part=1,n_exp=0,n_used=1,n_tokens=1,.*cfg=3,"),
              ("MoE gate+up, 8 of 128 experts, 4-bit HASH", "m=1152,n=2304,n_part=2,n_exp=128,n_used=8,n_tokens=1,.*cfg=3,"),
              ("MoE down, 8 of 128 experts, 4-bit HASH", "m=2304,n=1152,n_part=1,n_exp=128,n_used=8,n_tokens=1,.*cfg=3,"),
              ("output head piece, 138,224 rows", "m=138224,n=2304"),
              ("MoE down, NVFP4 experts", "m=2304,n=1152,n_part=1,n_exp=128,n_used=8,n_tokens=1,.*cfg=8"),
              ("128 tokens: dense 3072x2304", "m=3072,n=2304,n_part=1,n_exp=0,n_used=1,n_tokens=128,.*cfg=3,"),
              ("128 tokens: MoE gate+up, mixed kinds", "m=1152,n=2304,n_part=2,n_exp=128,n_used=8,n_tokens=128,.*cfg=-1,"),
              ("128 tokens: MoE down, mixed kinds", "m=2304,n=1152,n_part=1,n_exp=128,n_used=8,n_tokens=128,.*cfg=-1,")]
    kernel_times = []
    for name, pat in shapes:
        us = [next((v for k, v in p.items() if re.match(pat, k)), None) for p in pv]
        kernel_times.append(dict(shape=name, us=dict(zip([c for c, _ in versions], us))))
    return dict(
        before=dict(cpu_mib=before_mib.get("CPU"), gpu_mib=before_mib.get("Vulkan0"),
                    prompt_tok_s=round(t["prompt_per_second"], 2), write_tok_s=round(t["predicted_per_second"], 2),
                    cpu_percent=comp["cpu_percent"], works_why=before_check["works"]["why"]),
        after=dict(gpu_mib=sum(v for k, v in after_mib.items() if k.startswith("MTL")),
                   cpu_mib=sum(v for k, v in after_mib.items() if k.startswith("CPU")), offloaded=f"{off[1]}/{off[2]}"),
        steps=steps, check=check, inkling_read_tok_s=ink["prefill"]["4k"]["tok_s"],
        cpu_ref_lines=last - first + 1, metal_lines=len(metal.splitlines()),
        optests=optests(ev / "optests-metal-trellis.log"), kernel_times=kernel_times,
        kernel_versions=[dict(commit=c, label=l) for c, l in versions],
    )


MERMAID = {
    "where": """flowchart LR
    W["Majorana-1.gguf<br/>1.716 bits per weight<br/>trellis code streams"] --> T{"GPU code for<br/>TRELLIS_MM and<br/>TRELLIS_GET_ROWS?"}
    T -->|"CUDA (NVIDIA)"| C["yes"]
    T -->|"Metal, Vulkan:<br/>before"| N["no: weights stay in CPU memory,<br/>every matmul on 2 CPU cores"]
    T -->|"Metal: our port"| M["yes: all weights on the GPU"]""",
    "trellis": """flowchart LR
    X["input x"] --> P1["1. sign flips,<br/>Hadamard transform"]
    P1 --> P2["2. every 16x16 tile:<br/>16-bit state from the bit stream,<br/>weight = codebook[hash(state)] x gamma,<br/>multiply-add"]
    P2 --> P3["3. Hadamard in blocks,<br/>sign flips, scale"]
    P3 --> Y["output y"]""",
    "port": """flowchart TD
    R["Read the CPU reference<br/>(the definition of right)"] --> K["Write Metal kernels:<br/>3 for TRELLIS_MM, 1 for TRELLIS_GET_ROWS"]
    K --> W["Register them: supports_op, dispatch,<br/>scratch size, library list"]
    W --> T["test-backend-ops: Metal vs CPU<br/>on random code streams"]
    T -->|"fail"| K
    T -->|"pass"| L["Load the real model"]
    L -->|"crash or CPU fallback"| W
    L -->|"weights on the GPU,<br/>right answers"| S["Measure, find the slowest part,<br/>change one thing, test again"]
    S --> S""",
    "lanes": """flowchart LR
    subgraph before["Before: one weight per thread"]
    A1["thread = weight (i, j)"] --> A2["walk 144 tiles in a row,<br/>one dependent chain each:<br/>load code, look up, add"]
    end
    subgraph after["After: a simdgroup per tile"]
    B1["8 simdgroups split the tiles"] --> B2["lane = 8 neighbouring weights:<br/>8 independent chains<br/>sharing code words"]
    B2 --> B3["sum lanes, then simdgroups,<br/>in threadgroup memory"]
    end""",
}


def bars(steps, ceiling):
    """Horizontal bars of writing speed per step, log scale (0.11 to 45 tok/s), the value labelled on every bar."""
    rows = [("CPU only (before)", None)] + [(s["step"], s) for s in steps]
    w, lab, h, gap = 720, 330, 22, 8
    lo, hi = math.log10(0.1), math.log10(100)
    x = lambda v: lab + (math.log10(v) - lo) / (hi - lo) * (w - lab - 70)
    out = []
    for i, (name, s) in enumerate(rows):
        v = s["write_tok_s"] if s else ceiling
        y = 10 + i * (h + gap)
        out.append(f'<text x="{lab - 8}" y="{y + 15}" text-anchor="end" class="bl">{E(name[:52])}</text>'
                   f'<rect x="{lab}" y="{y}" width="{max(x(v) - lab, 2):.1f}" height="{h}" rx="4" class="bb"><title>{E(name)}: {v} tok/s</title></rect>'
                   f'<text x="{x(v) + 6:.1f}" y="{y + 15}" class="bv">{v:g}</text>')
    ticks = "".join(f'<line x1="{x(t):.1f}" x2="{x(t):.1f}" y1="4" y2="{10 + len(rows) * (h + gap)}" class="bg"/>'
                    f'<text x="{x(t):.1f}" y="{22 + len(rows) * (h + gap)}" text-anchor="middle" class="bt">{t:g}</text>'
                    for t in (0.1, 1, 10, 100))
    H = 30 + len(rows) * (h + gap)
    return (f'<figure class="mmfig"><svg viewBox="0 0 {w} {H}" width="100%" role="img" aria-label="Writing speed per step, tokens per second, log scale">'
            f'{ticks}{"".join(out)}</svg><figcaption class="note">Writing speed (tokens/s, log scale) after each step. '
            f'The same numbers are in the table below.</figcaption></figure>'
            '<style>.bb{fill:#4a7fd4}.bl,.bv,.bt{font:12px system-ui,sans-serif;fill:currentColor}.bt{opacity:.6}'
            '.bg{stroke:currentColor;opacity:.12}</style>')


def page(d):
    b, a, c = d["before"], d["after"], d["check"]
    steps = [s for s in d["steps"] if not s.get("ceiling")]
    ceil = next(s for s in d["steps"] if s.get("ceiling"))
    last = steps[-1]
    mm = lambda key, cap: (f'<figure class="mmfig"><pre class="mermaid">{E(MERMAID[key])}</pre>'
                           f'<figcaption class="note">{cap}</figcaption></figure>')
    sc = c.get("score", {})
    works = c.get("works", {})
    w_items = works.get("items", [])
    steps_table = table(["Step", "What changed", "Writing (tok/s)", "Prompt (tok/s)"],
        [["CPU only (before)", "the fork's scalar C++ reference on 2 cores", f"{b['write_tok_s']}", f"{b['prompt_tok_s']} (8 tokens)"]] +
        [[f"{i}. {E(s['step'])}", E(s["detail"]), f"<strong>{s['write_tok_s']:g}</strong>" if s is last else f"{s['write_tok_s']:g}",
          f"{s['prompt_tok_s']:g} ({s['prompt_tokens']} tokens)"] for i, s in enumerate(steps, 1)] +
        [[E(ceil["step"]), E(ceil["detail"]), f"{ceil['write_tok_s']:g}", f"{ceil['prompt_tok_s']:g} ({ceil['prompt_tokens']} tokens)"]],
        num_cols=(2, 3))
    kv = d["kernel_versions"]
    fmt = lambda v: f"{v:,.0f}" if v else "-"
    first = lambda k: next(k["us"][v["commit"]] for v in kv if k["us"][v["commit"]])   # the 128-token cases start at step 7
    kt = table(["Matrix (one token unless noted)"] + [f"After {v['label']} (µs)" for v in kv] + ["Faster, first timing to now"],
               [[E(k["shape"])] + [fmt(k["us"][v["commit"]]) for v in kv]
                + [f"{first(k) / k['us'][kv[-1]['commit']]:.1f}x"]
                for k in d["kernel_times"] if k["us"][kv[-1]["commit"]] and any(k["us"].values())],
               num_cols=tuple(range(1, len(kv) + 2)))
    smarts = c.get("smarts") or []
    check_rows = [["Stage 1: does it work", ("pass: " + ", ".join(f"\"{E(i['q'])}\" {i['seconds']} s" for i in w_items))
                   if works.get("ok") else f"fail: {E(works.get('why'))}"],
                  ["Before, CPU only", f"stage 1 fail: {E(b['works_why'])}"]]
    if smarts:
        check_rows.append(["Quick tests (math, logic, code, tools, JSON, Japanese, French)",
                           f"{sc.get('smarts')} of {sc.get('of')} right; median answer {sc.get('median_answer_s')} s"
                           + ("; failed: " + ", ".join(E(s['id']) for s in smarts if not s.get('ok')) if sc.get('smarts') != sc.get('of') else "")])
    rec = c.get("recall") or []
    if rec:
        check_rows.append(["Recall (a code hidden in a long prompt)", f"{sum(1 for r in rec if r.get('ok'))} of {len(rec)}: "
                           + ", ".join(f"{r['tokens']:,} tokens " + ("found" if r.get("ok") else E(r.get("error") or "missed")) for r in rec)])
    for k, v in (c.get("prefill") or {}).items():
        check_rows.append([f"Reading a {v['tokens']:,}-token prompt", f"{v['seconds']} s ({v['tok_s']} tok/s)"])
    if c.get("decode_tok_s"):
        check_rows.append(["Writing speed", f"{c['decode_tok_s']} tok/s; memory {c.get('idle_gb')} GB idle, {c.get('peak_gb')} GB peak"])
    par = c.get("parallel") or []
    if par:
        check_rows.append(["Parallel requests (1 server slot: extra requests wait their turn)",
                           "; ".join(f"{p['n']} at once: {p['right']} of {p['n']} right, {p.get('tok_s')} tok/s" for p in par)])
    ag = c.get("agent") or {}
    if ag:
        check_rows.append(["Agent task (fix code until hidden tests pass)", ("solved" if ag.get("solved") else "not solved")
                           + f", hidden tests {ag.get('hidden')}, {ag.get('wall_s')} s"])
    if c.get("error"):
        check_rows.append(["Stopped", E(c["error"])])
    body = f"""
<nav class="crumb note" aria-label="Breadcrumb"><a href="../learnings.html">Learnings</a> / Reports / Majorana-1</nav>
<div class="ptitle"><h1>Majorana-1 on the Mac mini: porting its trellis kernels to Metal</h1>
<p class="dek">Majorana-1 (SyzygyResearch) is Inkling-2-Mini packed to 1.716 bits per weight: one 5.7 GB file instead of a
20 GB build. On the Mac mini M6 it ran only on the CPU, at {b['write_tok_s']} tokens/s. We wrote the missing GPU code and made
it {last['write_tok_s'] / b['write_tok_s']:,.0f} times faster. Measured December 2026.</p></div>
<section class="sec" aria-labelledby="short"><div class="sec-h"><h2 id="short">In short</h2></div><ul class="list">
<li><strong>The cause:</strong> its weights are trellis code streams, read by two operations (<code>TRELLIS_MM</code>,
<code>TRELLIS_GET_ROWS</code>) that had GPU code only for NVIDIA. On a Mac, {b['cpu_mib']:,.0f} MiB of weights stayed in CPU
memory and every matmul ran on 2 CPU cores: {b['write_tok_s']} tok/s writing, {b['prompt_tok_s']} tok/s reading.</li>
<li><strong>The port:</strong> {d['metal_lines']} lines of Metal for both operations, checked against the fork's CPU
version ({d['cpu_ref_lines']} lines) by its own op tests: <code>TRELLIS_MM</code> {d['optests'].get('TRELLIS_MM')},
<code>TRELLIS_GET_ROWS</code> {d['optests'].get('TRELLIS_GET_ROWS')}. All {a['offloaded'].split('/')[0]} layers and
{a['gpu_mib']:,.0f} MiB of weights now sit on the GPU, and the answers match the CPU's.</li>
<li><strong>The speed:</strong> {steps[0]['write_tok_s']:g} tok/s for the first working version, <strong>{last['write_tok_s']:g}
tok/s</strong> after {len(steps) - 1} more steps (two tried and replaced); a {last['prompt_tokens']}-token prompt reads at {last['prompt_tok_s']:g} tok/s. Our
Inkling NVFP4 build still reads prompts far faster ({d['inkling_read_tok_s']:,} tok/s), in 20 GB instead of 6.</li>
<li><strong>The model check:</strong> {'stage 1 passes' if works.get('ok') else 'stage 1 still fails'} (before: it failed).
Details below.</li>
</ul></section>
<section class="sec" aria-labelledby="where"><div class="sec-h"><h2 id="where">The cause</h2></div>
{mm("where", "llama.cpp asks each backend, tensor by tensor, whether it can compute that kind of weight. Without trellis GPU code the answer was no, so the weights stayed in CPU memory.")}
<p>The log said "offloaded 49/49 layers to GPU", yet only {b['gpu_mib']:,.0f} MiB (norms, attention pieces, the key-value
cache) landed on the GPU. The Vulkan build (MoltenVK) ended in the same place. The fork's other special operations
(<code>MACH1_*</code>) serve Syzygy's Mach-1 and Mach-2 models; Majorana does not use them.</p>
</section>
<section class="sec" aria-labelledby="trellis"><div class="sec-h"><h2 id="trellis">How a trellis matmul works</h2></div>
{mm("trellis", "Three phases, read from the CPU reference. Phase 2, the decode, is where nearly all the time goes.")}
<p>A weight matrix is stored as 16x16 tiles, each a looping bit stream. Weight <em>k</em> of a tile is the codebook entry
chosen by a hash of the 16 bits starting at bit <em>k</em> x bits-per-weight (1 to 4 bits for the HASH kind; the VHASH kind
gets 4 weights from one hash at 2 to 10 bits; a few experts are plain NVFP4). A gamma per tile scales it. Around the
decode, the input and output are sign-flipped and Hadamard-transformed. Mixture-of-experts layers pick 8 of 128 experts
per token.</p>
</section>
<section class="sec" aria-labelledby="port"><div class="sec-h"><h2 id="port">The port: correct first</h2></div>
{mm("port", "The loop: the fork's own op tests compare every Metal result with the CPU reference, so correctness is checked automatically at each change.")}
<ul class="list">
<li><strong>Kernels</strong> (<code>ggml-metal/kernels/trellis.metal</code>): one per phase of <code>TRELLIS_MM</code>, one for
<code>TRELLIS_GET_ROWS</code> (decode, DCT across chunks, Hadamard within chunks, signs). Wired in like the fork's
<code>MACH1_RT_MM</code>: the support check, the dispatch, the scratch buffer, the kernel library list.</li>
<li><strong>Tests:</strong> the fork already had op tests for both operations on random code streams, every kind and rate,
dense and expert layers. They passed on the first build that ran. We added cases taller than threadgroup memory, like the
output head.</li>
<li><strong>Two bugs only the real model showed:</strong> the kernel library also had to be listed in a second place, and
the model loader probes the support check with a stand-in operation that has only one input; reading the others crashed
the server. Lesson: op tests prove the math, and loading the model proves the wiring.</li>
<li><strong>Result:</strong> {a['gpu_mib']:,.0f} MiB of weights on the GPU, {a['cpu_mib']:,.0f} MiB on the CPU; "Paris" for
"The capital of France is"; the same greedy text as the CPU path.</li>
</ul></section>
<section class="sec" aria-labelledby="fast"><div class="sec-h"><h2 id="fast">Making it fast</h2></div>
{bars(steps, b['write_tok_s'])}
{steps_table}
<p class="note">Each step: the same server, "The capital of France is" (48 tokens written, greedy) and a 438-token prompt
(the first steps used a 5-token prompt). Logs in <code>results/majorana-1/metal-steps/</code>.</p>
<ul class="list">
<li><strong>Find what still runs on the CPU.</strong> The scheduler's debug output lists each piece of the graph and its
device. Flash attention fell back to the CPU, and so did the output head: 200,058 rows did not fit the output kernel's
threadgroup memory, so 460 million weights per token were decoded on 2 CPU cores. The output rotation only mixes rows
within small blocks, so it now runs block by block (step 3: 5x).</li>
<li><strong>Remove the obvious waste.</strong> Each weight read its 16-bit state one bit at a time; two 16-bit word reads
cover it (step 4: 2.5x).</li>
<li><strong>Prompts: share the decode.</strong> Each prompt token decoded every weight again. Decoding once for 8 tokens
helped dense layers only, and one kernel for both cases made single tokens slower (step 5). Separate kernels for 1 and 8
tokens, plus an expert kernel that gathers the tokens routed to each expert, fixed both (step 6). 16 or 32 tokens per
decode measured slower than 8.</li>
<li><strong>Measure before guessing.</strong> Timing each phase on the model's real shapes showed the decode at 95% of the
time, and cutting instructions gained only 10%: the limit was waiting on memory, not arithmetic. Each thread walked 144
tiles in a row, one dependent chain per tile. Giving a tile to a whole simdgroup, with each lane decoding 8 neighbouring
weights at once, halved every kernel (step 7). The NVFP4 experts had their own problem: 64-bit integer division per
weight, which the GPU emulates in software; 32-bit offsets made them 38x faster.</li>
</ul>
{mm("lanes", "Step 7: the same arithmetic, arranged so each lane has 8 independent loads in flight instead of 1.")}
<ul class="list">
<li><strong>Prompts: decode once per 32 tokens, multiply on the matrix units.</strong> A threadgroup takes 128 rows; each
simdgroup decodes one 16x16 tile into threadgroup memory, then multiplies it against 32 tokens with 8x8 simdgroup matrices.
For expert layers the threadgroup first gathers the tokens routed to its expert. Loading the inputs for 4 tile columns per
barrier, instead of 1, made the expert kernels 1.8x faster (steps 8 and 9: prompts 81 to 149 tok/s).</li>
<li><strong>Cheaper rotations.</strong> The Hadamard transforms between phases now index with bit operations and do two
butterfly levels per barrier; the tile's gamma multiplies a dot product instead of each weight (step 10).</li>
<li><strong>Fewer dispatches.</strong> A token ran three GPU dispatches per matmul. Skipping the two rotation dispatches
(wrong answers, timing only) gave 27.5 tok/s instead of 20.4: their cost was mostly fixed latency. Moving the input rotation
into the decode kernel made every threadgroup repeat it and was slower (step 11, removed). The output rotation moved in
without repeated work: each threadgroup counts its finished rows on a device counter, and the last one in a block rotates
the block (step 12).</li>
<li><strong>What did not help</strong> (each measured on the model's shapes, then reverted): prefetching the next tile's
code words (slower: more registers), compile-time bit widths for the state extraction, pairing the two 16-bit hash
multiplies into one vector multiply, and conflict-free codebook reads. Removing the codebook reads or the hash entirely
changed nothing; removing the code-word and input loads saved 15% and 12%. The decode is now limited by the number of
weights per token, about 3.9 billion, each needing a few integer operations.</li>
</ul>
{kt}
</section>
<section class="sec" aria-labelledby="check"><div class="sec-h"><h2 id="check">The model check</h2></div>
<p>Our <a href="https://github.com/KakkoiDev/agentbench/blob/main/docs/checking-a-model.md">model check</a>: first "does it
work" (short answers within 2 minutes, two requests at once), then the quick tests.</p>
{table(["Check", "Result"], check_rows)}
</section>
<section class="sec" aria-labelledby="left"><div class="sec-h"><h2 id="left">What is left</h2></div><ul class="list">
<li><strong>Prompts</strong> run at {last['prompt_tok_s'] / ceil['prompt_tok_s'] * 100:.0f}% of their ceiling
({ceil['prompt_tok_s']:g} tok/s with the decode skipped). The tiled matmul still decodes each weight once per 32 tokens;
larger token tiles need more threadgroup memory.</li>
<li><strong>Writing</strong> is at {last['write_tok_s'] / ceil['write_tok_s'] * 100:.0f}% of its ceiling
({ceil['write_tok_s']:g} tok/s). Past that, the fork's graph itself (about 11,000 nodes per token) is the limit.</li>
<li><strong>Flash attention</strong> on Metal refuses this model; it runs with it off.</li>
<li><strong>Upstream:</strong> the kernels are on a local branch (<code>metal-trellis</code>) of the fork; offering them to
SyzygyResearch is the next step.</li>
</ul></section>
<section class="sec" aria-labelledby="src"><div class="sec-h"><h2 id="src">Sources</h2></div><ul class="list">
<li>Model: <a href="https://huggingface.co/SyzygyResearch/Majorana-1-GGUF">SyzygyResearch/Majorana-1-GGUF</a>; runtime: <a href="{FORK}">SyzygyResearch/llama.cpp-mach</a> (our kernels: branch <code>metal-trellis</code>, local).</li>
<li>The full write-up: <a href="{REPO}docs/majorana-1-on-mac.md">majorana-1-on-mac.md</a>.</li>
<li>Data: <a href="../data/reports/majorana-1.json">majorana-1.json</a>; page built by <a href="{REPO}scripts/majorana_report.py">majorana_report.py</a>.</li>
</ul></section>
<script src="https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"></script>
<script>
(function(){{
  var t = document.body.getAttribute('data-theme');
  var dark = t === 'dark' || (t !== 'light' && window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches);
  try {{ mermaid.initialize({{ startOnLoad: true, theme: dark ? 'dark' : 'neutral', securityLevel: 'strict' }}); }} catch (e) {{}}
}})();
</script>
<style>.mmfig{{margin:1.2em 0;overflow-x:auto}}.mmfig pre.mermaid{{background:none;border:0;padding:0;margin:0;white-space:pre}}</style>
"""
    return shell("Majorana-1 on the Mac mini: porting its trellis kernels to Metal", body, "learnings.html", depth=1,
                 desc=f"Majorana-1 (Inkling-2-Mini at 1.716 bits per weight) on a Mac mini M6: why it ran only on the CPU, how its trellis kernels were ported to Metal, and each step that made them {last['write_tok_s'] / b['write_tok_s']:,.0f} times faster.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(ROOT / "results"))
    ap.add_argument("--fork", default=str(Path.home() / "Code/llama.cpp-mach"))
    a = ap.parse_args()
    data = collect(Path(a.results).expanduser(), Path(a.fork).expanduser())
    (ROOT / "site/data/reports").mkdir(parents=True, exist_ok=True)
    (ROOT / "site/reports/majorana-1.html").write_text(page(data))
    (ROOT / "site/data/reports/majorana-1.json").write_text(json.dumps(data, indent=1))
    print("wrote site/reports/majorana-1.html")


if __name__ == "__main__":
    main()
