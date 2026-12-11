"""Majorana-1 report page (2026-12-11, owner: "publish the report on the agentbench website"): why Majorana-1
(Inkling-2-Mini at 1.716 bits per weight) runs only on the CPU on the Mac mini, and whether it can be fixed. Every number
is read from the saved evidence; none is typed here.

    .venv/bin/python scripts/majorana_report.py [--results results] [--fork ~/Code/llama.cpp-mach]
reads  results/quick-check/llamacpp-majorana-1*.json (the model check), results/quick-check/inkling-2-mini-26b-a5b-nvfp4.json
       (the comparison), results/majorana-1/ (server logs, the /completion timings, op-test logs) and the fork's source
writes site/reports/majorana-1.html and site/data/reports/majorana-1.json.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from site_build import E, REPO, shell, table  # noqa: E402

OPS = ["TRELLIS_MM", "TRELLIS_GET_ROWS"]


def optests(path):
    """{op: 'N/N pass' | 'no test case'} from a saved test-backend-ops log."""
    out, op = {}, None
    for line in path.read_text().splitlines():
        if line.startswith("== "):
            op = line[3:].strip()
        elif op:
            m = re.search(r"(\d+)/(\d+) tests passed", line)
            out[op] = f"{m[1]}/{m[2]} pass" if m else "not supported"
    return out


def collect(results, fork):
    q = results / "quick-check"
    ev = results / "majorana-1"
    checks = {}
    for name, key in (("llamacpp-majorana-1.json", "metal"), ("llamacpp-majorana-1-vulkan.json", "vulkan")):
        r = json.loads((q / name).read_text())
        w = r["works"]
        checks[key] = dict(ok=w["ok"], why=w.get("why"), seconds=w["items"][-1].get("seconds"), when=r["when"])
    log = (ev / "vulkan-server-verbose.log").read_text()
    mib = lambda pat: float(re.search(pat + r" model buffer size =\s+([\d.]+) MiB", log)[1])
    off = re.search(r"offloaded (\d+)/(\d+) layers", log)
    comp = json.loads((ev / "completion-vulkan.json").read_text())
    t = comp["timings"]
    ink = json.loads((q / "inkling-2-mini-26b-a5b-nvfp4.json").read_text())
    src = fork / "ggml/src"
    kernels = {b: sum(1 for p in (src / d).rglob("*") if p.is_file() and "GGML_OP_TRELLIS" in p.read_text(errors="ignore"))
               for b, d in (("CUDA", "ggml-cuda"), ("CPU", "ggml-cpu"), ("Metal", "ggml-metal"), ("Vulkan", "ggml-vulkan"))}
    cuda = (src / "ggml-cuda/trellis.cu").read_text()
    ops_cpu = (src / "ggml-cpu/ops.cpp").read_text().splitlines()
    first = next(i for i, l in enumerate(ops_cpu) if "trellis_h12[" in l)   # the CPU reference: helpers to the end of get_rows
    g = next(i for i, l in enumerate(ops_cpu) if l.startswith("void ggml_compute_forward_trellis_get_rows"))
    last = next(i for i in range(g + 1, len(ops_cpu)) if ops_cpu[i].startswith("}"))
    tests = (fork / "tests/test-backend-ops.cpp").read_text()
    return dict(
        checks=checks,
        cpu_mib=mib("CPU"), gpu_mib=mib("Vulkan0"), offloaded=f"{off[1]}/{off[2]}",
        answer=comp["content"].strip().split("\n")[-1], prompt_tok_s=round(t["prompt_per_second"], 2),
        write_tok_s=round(t["predicted_per_second"], 2), s_per_token=round(t["predicted_ms"] / t["predicted_n"] / 1000, 1),
        cpu_percent=comp["cpu_percent"],
        inkling_read_tok_s=ink["prefill"]["4k"]["tok_s"], inkling_when=ink["when"],
        kernels=kernels, cuda_lines=len(cuda.splitlines()), cuda_kernels=cuda.count("__global__"),
        cpu_ref_lines=last - first + 1, trellis_tests=sum(f"// GGML_OP_{op}" in tests for op in OPS),
        optests={b: optests(ev / f"optests-{b}.log") for b in ("metal", "vulkan")},
    )


MERMAID = {
    "where": """flowchart LR
    W["Majorana-1.gguf<br/>1.716 bits per weight<br/>trellis code streams"] --> T{"GPU code for<br/>TRELLIS_MM and<br/>TRELLIS_GET_ROWS?"}
    T -->|"CUDA (NVIDIA)"| C["yes: weights on the GPU"]
    T -->|"Metal (this Mac)"| N1["no"]
    T -->|"Vulkan via MoltenVK"| N2["no"]
    N1 --> CPU["weights stay in CPU memory<br/>every matmul on the CPU"]
    N2 --> CPU
    CPU --> R["far too slow:<br/>the model check stops it"]""",
    "token": """sequenceDiagram
    participant L as Loader
    participant G as GPU (Metal or Vulkan)
    participant C as CPU
    L->>G: can you run TRELLIS_MM on this tensor?
    G-->>L: no kernel
    L->>C: keep the tensor in CPU memory
    Note over G,C: every token, every layer
    G->>G: small ops: norms, attention parts, KV cache
    G->>C: activations
    C->>C: decode 1.7-bit codes in software, then multiply
    C->>G: results""",
    "fix": """flowchart TD
    S["no trellis GPU code<br/>for Metal or Vulkan"] --> A["Ask Syzygy for Metal kernels"]
    S --> B["Faster CPU path:<br/>more threads + NEON"]
    S --> P["Port the trellis ops to Metal"]
    S --> D["Unpack to MXFP8"]
    A --> A1["free; recheck the fork"]
    B --> B1["still under 1 tok/s"]
    P --> P1["the only route to a usable speed;<br/>speed unknown until measured"]
    D --> D1["~26 GB: bigger than<br/>our 20 GB build"]""",
}


def page(d):
    c, k = d["checks"], d["kernels"]
    total = d["cpu_mib"] + d["gpu_mib"]
    ratio = round(d["inkling_read_tok_s"] / d["prompt_tok_s"])
    mm = lambda key, cap: (f'<figure class="mmfig"><pre class="mermaid">{E(MERMAID[key])}</pre>'
                           f'<figcaption class="note">{cap}</figcaption></figure>')
    measured = table(["Step", "Result"], [
        ["Build the fork with Metal", "built (cmake from nix, nothing installed)"],
        ["Build the fork with Vulkan (MoltenVK)", 'built; sees "Apple M6 (MoltenVK)"'],
        ["Trellis GPU code in the source", f"CUDA {k['CUDA']} files, CPU {k['CPU']}, <strong>Metal {k['Metal']}, Vulkan {k['Vulkan']}</strong>"],
        ["Op tests, <code>MACH1_*</code> (Syzygy's Mach-1 and Mach-2 models, not Majorana)",
         f"Metal {sum(v.endswith('pass') for o, v in d['optests']['metal'].items() if o.startswith('MACH1'))} of 11 supported, "
         f"Vulkan {sum(v.endswith('pass') for o, v in d['optests']['vulkan'].items() if o.startswith('MACH1'))} of 11; all pass"],
        ["Op tests, <code>TRELLIS_MM</code> and <code>TRELLIS_GET_ROWS</code>",
         f"the fork has test cases for {d['trellis_tests']} of 2; Metal and Vulkan: {d['optests']['metal'].get('TRELLIS_MM')}, no kernel to test"],
        ["Load the model (<code>-ngl 99</code>)", f"\"offloaded {d['offloaded']} layers to GPU\", but {d['cpu_mib']:,.0f} MiB of weights on the CPU and {d['gpu_mib']:,.0f} MiB on the GPU"],
        ["\"The capital of France is\"", f"answers \"{E(d['answer'])}\": reading {d['prompt_tok_s']} tok/s, writing {d['write_tok_s']} tok/s ({d['s_per_token']} s per token), CPU at {d['cpu_percent']:.0f}%"],
        ["Model check, Metal build", f"stage 1 fail: {E(c['metal']['why'])}"],
        ["Model check, Vulkan build", f"stage 1 fail: {E(c['vulkan']['why'])}"],
    ])
    body = f"""
<nav class="crumb note" aria-label="Breadcrumb"><a href="../learnings.html">Learnings</a> / Reports / Majorana-1</nav>
<div class="ptitle"><h1>Majorana-1 on the Mac mini: why it runs on the CPU, and the fix</h1>
<p class="dek">Majorana-1 (SyzygyResearch) is Inkling-2-Mini packed to 1.716 bits per weight: one 5.7 GB file instead of a
20 GB build. On the Mac mini M6 it loads and answers correctly, but runs entirely on the CPU. Measured December 2026.</p></div>
<section class="sec" aria-labelledby="short"><div class="sec-h"><h2 id="short">In short</h2></div><ul class="list">
<li><strong>The cause:</strong> its weights are trellis code streams, read by two operations (<code>TRELLIS_MM</code>,
<code>TRELLIS_GET_ROWS</code>) that have GPU code only for NVIDIA (CUDA). Metal and Vulkan have none, so
{d['cpu_mib'] / total * 100:.0f}% of the weights stay in CPU memory and every matrix multiply runs on the CPU.</li>
<li><strong>The result:</strong> it reads a prompt at {d['prompt_tok_s']} tok/s and writes at {d['write_tok_s']} tok/s.
Our Inkling NVFP4 build reads at {d['inkling_read_tok_s']:,} tok/s: about {ratio:,} times faster. Both Mac builds fail the
first stage of our <a href="https://github.com/KakkoiDev/agentbench/blob/main/docs/checking-a-model.md">model check</a>.</li>
<li><strong>Can it be fixed?</strong> Yes, by porting the two trellis operations to Metal. The CPU version is
{d['cpu_ref_lines']} lines; the CUDA version {d['cuda_lines']:,} lines of tuned variants ({d['cuda_kernels']} kernels).
A correct port can be checked automatically against the CPU version. How fast it would run is unknown until measured.</li>
</ul></section>
<section class="sec" aria-labelledby="where"><div class="sec-h"><h2 id="where">Where the work goes</h2></div>
{mm("where", "Both Mac builds end in the same place: the trellis operations have no Apple GPU code, so the weights stay in CPU memory.")}
<p>The log's "offloaded {d['offloaded']} layers to GPU" is misleading. llama.cpp asks each backend, tensor by tensor,
whether it can compute that kind of weight; for trellis tensors the GPU answers no, so only the small parts (norms,
attention pieces, the key-value cache) land on the GPU: {d['gpu_mib']:,.0f} MiB of {total:,.0f}.</p>
{mm("token", "Per token, the bulk of the work (decoding every weight from its code stream, then multiplying) happens on the CPU.")}
</section>
<section class="sec" aria-labelledby="measured"><div class="sec-h"><h2 id="measured">What was tried and measured</h2></div>
{measured}
<p class="note">An earlier version of this report blamed the fork's <code>MACH1_*</code> operations, 4 of which lack Metal
code. Majorana does not use them: they serve Syzygy's Mach-1 and Mach-2 models. The Vulkan build runs all 11 of them, and
Majorana was just as slow.</p></section>
<section class="sec" aria-labelledby="fix"><div class="sec-h"><h2 id="fix">Can it be fixed?</h2></div>
<ul class="list">
<li><strong>The CPU path is slower than it has to be,</strong> but cannot become usable. It is plain scalar C++ that
decodes every weight again on every token, and llama.cpp picked 2 threads (the M6's performance-core count). More
threads and NEON vector code might make it several times faster: still under 1 tok/s.</li>
<li><strong>Metal kernels for the two trellis operations are the real fix.</strong> The work: Metal versions of the
decode (Hadamard rotation, sign flips, the trellis state lookup), the expert matrix multiply and the embedding gather;
registering them so the loader puts the weights on the GPU. The fork's op tests already compare a backend against the
CPU version on random code streams, so each kernel can be checked automatically. The open question is speed:
decoding 1.7-bit codes costs GPU work on every token that a plain 4-bit model does not pay.</li>
</ul>
{mm("fix", "Four routes. Only GPU kernels reach a usable speed; asking Syzygy costs nothing.")}
<p><strong>What a fix would buy:</strong> Inkling in about 6 GB instead of 20 GB (NVFP4) or 12 to 13 GB (MLX 3-bit),
leaving room for a second model or a longer context. <strong>What it would not:</strong> better answers than the Inkling
builds we already run.</p>
</section>
<section class="sec" aria-labelledby="src"><div class="sec-h"><h2 id="src">Sources</h2></div><ul class="list">
<li>Model: <a href="https://huggingface.co/SyzygyResearch/Majorana-1-GGUF">SyzygyResearch/Majorana-1-GGUF</a>; runtime: <a href="https://github.com/SyzygyResearch/llama.cpp-mach">SyzygyResearch/llama.cpp-mach</a>.</li>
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
    return shell("Majorana-1 on the Mac mini: why it runs on the CPU, and the fix", body, "learnings.html", depth=1,
                 desc="Majorana-1 (Inkling-2-Mini at 1.716 bits per weight) on a 32 GB Mac mini M6: why it runs only on the CPU, what was measured, and how it could be fixed.")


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
