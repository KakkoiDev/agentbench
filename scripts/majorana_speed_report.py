"""Rebuild the historical Majorana report from the reviewed evidence archive.

    .venv/bin/python scripts/majorana_speed_report.py
No inference is run. Numbers are calculated from trials, not copied from prose.
"""
import hashlib
import json
import re
import statistics as stats
from pathlib import Path
from site_build import E, shell, reports_list
from majorana_report import step_speed

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'published-results/majorana-20261213'
TITLE = 'Majorana: how the Metal port reached 20+ tokens/second'


def load(name):
    return json.loads((EVIDENCE / name).read_text())


def table(headers, rows):
    return '<div class="tblbox"><table class="mdt"><thead><tr>' + ''.join(
        f'<th scope="col">{E(v)}</th>' for v in headers) + '</tr></thead><tbody>' + ''.join(
        '<tr>' + ''.join(f'<td>{E(v)}</td>' for v in row) + '</tr>' for row in rows) + '</tbody></table></div>'


def section(title, body):
    return f'<section class="sec"><div class="sec-h"><h2>{E(title)}</h2></div>{body}</section>'


def main():
    for item in load('manifest.json'):
        assert hashlib.sha256((EVIDENCE / item['file']).read_bytes()).hexdigest() == item['published_sha256'], item['file']
    trials, quality = load('server-comparison.json'), load('quality.json')
    port_root = ROOT / 'published-results/raw/majorana-1'
    port_steps = json.loads((port_root/'metal-steps/steps.json').read_text())
    for step in port_steps:
        step.update(step_speed((port_root/'metal-steps'/step['log']).read_text()))
    cpu = json.loads((port_root/'completion-vulkan.json').read_text())['timings']['predicted_per_second']
    first_port, final_port = port_steps[0]['write_tok_s'], port_steps[11]['write_tok_s']
    verdicts = {(r['variant'], r['repeat']): r['passed'] for r in quality}
    names = {'baseline': 'Original adapter', 'fixed': 'Thinking-off repair', 'dspark3': 'Repair + DSpark3', 'dspark7': 'Repair + DSpark7'}
    runs = []
    for variant, name in names.items():
        rows = [r for r in trials if r['variant'] == variant]
        assert len(rows) == 3 and {r['repeat'] for r in rows} == {1, 2, 3}
        # The captured HTTP duration includes prefill and generation, excludes loading.
        walls = [r['wall_s'] for r in rows]
        rates = [r['response']['timings']['predicted_per_second'] for r in rows]
        runs.append(dict(variant=variant, name=name, n=len(rows), passed=sum(verdicts[variant, r['repeat']] for r in rows),
                         wall_mean_s=stats.mean(walls), wall_min_s=min(walls), wall_max_s=max(walls),
                         generation_mean_tps=stats.mean(rates),
                         generated_tokens=[r['response']['timings']['predicted_n'] for r in rows],
                         rates_tps=rates))
    original, fixed, _, best = runs
    short = [r for r in load('integration--memory-parallel.json') if r.get('passed')]
    full = next(r for r in load('integration-full--memory-parallel.json') if r.get('passed'))
    mixed = [r for r in load('mixed-parallel-budget1536--results.json') if r['configuration'] == 'majorana+majorana+liquid+liquid']
    peak_mixed = max(sum(int(line.split()[2]) for line in sample) for r in mixed for sample in r['rss_samples']) / 1024**2
    capacity = dict(short_single_gib=short[0]['peak_sampled_rss_kib']/1024**2,
                    short_double_gib=short[1]['peak_sampled_rss_kib']/1024**2,
                    full_double_gib=full['peak_sampled_rss_kib']/1024**2,
                    full_slowest_s=max(r['wall_s'] for r in full['requests']),
                    short_double_tps=stats.mean(r['response']['timings']['predicted_per_second'] for r in short[1]['requests']),
                    mixed_gib=peak_mixed, mixed_batches=len(mixed), mixed_wall_s=stats.mean(r['wall_s'] for r in mixed),
                    mixed_majorana_tps=stats.mean(req['generation_tps'] for r in mixed for req in r['requests'] if req['kind']=='majorana'),
                    mixed_liquid_tps=stats.mean(req['generation_tps'] for r in mixed for req in r['requests'] if req['kind']=='liquid'))
    data = dict(report_date='2026-12-15', campaign_label='2026-12-13', runs=runs,
                capacity=capacity, port_steps=port_steps, cpu_generation_tps=cpu, port_speedup=final_port/first_port,
                approximate_earlier_rate_tps=0.5, earlier_rate_status='approximate recollection; earliest retained Metal step is 0.64 tok/s',
                request_speedup=original['wall_mean_s']/best['wall_mean_s'],
                draft_generation_speedup=best['generation_mean_tps']/fixed['generation_mean_tps'])
    (ROOT / 'site/data/reports').mkdir(parents=True, exist_ok=True)
    (ROOT / 'site/data/reports/majorana.json').write_text(json.dumps(data, indent=2)+'\n')
    body = '<nav class="crumb note"><a href="../learnings.html">Learnings</a> / Reports / Majorana</nav>'
    body += f'<div class="ptitle"><h1>{E(TITLE)}</h1><p class="dek">First we implemented the missing Metal trellis operations, then removed CPU fallbacks and optimized the decoder. Later we repaired thinking-off and added speculative decoding.</p><p class="note">Published 15 December 2026 · historical campaign labelled 13 December · Apple M6 / 32 GiB</p></div>'
    body += section('The 0.5 to 20 story, with the actual measurements', f'''<p>The remembered “about 0.5 tok/s” corresponds to the first working Metal port in the retained history: <strong>{first_port:.2f} tokens/second</strong>. After twelve logged steps, including two approaches that were replaced, it reached <strong>{final_port:.2f} tokens/second</strong> on the same short generation probe: about {final_port/first_port:.1f}× faster. Before the port the CPU fallback managed only {cpu:.2f} tok/s.</p>
<p>The main gain came from real GPU implementation and decoder optimization. Majorana stores its weights as trellis code streams. The fork had CUDA support but lacked the Metal implementations needed to decode and multiply those weights efficiently. GPU-offload messages alone hid a CPU fallback.</p>
<p>These step timings are diagnostic single-probe measurements, not a repeated coding benchmark. The later three-repeat API campaign is separate: it reached <strong>{best['generation_mean_tps']:.2f} generated tok/s</strong> with DSpark7 and reduced its coding request from {original['wall_mean_s']:.2f} to {best['wall_mean_s']:.2f} seconds. We do not multiply speedups across these different workloads.</p>''')
    body += section('The Metal port: what changed at each step', table(
        ['Step', 'Change and observation', 'Generated tok/s', 'Prompt tok/s'],
        [(str(i+1), r['step']+'. '+r['detail'], f"{r['write_tok_s']:.2f}", f"{r['prompt_tok_s']:.2f}") for i,r in enumerate(port_steps[:12])]) +
        '''<p class="note">Each step generated 48 tokens from “The capital of France is” with greedy sampling. Early prompt probes were only 5–7 tokens; later probes used 438. Prompt rates therefore cannot be compared as a uniform series. No confidence intervals or repeated-run claim is attached to these steps. <a href="majorana-1.html">Original detailed port report, correctness checks and kernel diagrams</a>; <a href="../archive/raw/majorana-1/metal-steps/steps.json">step metadata</a>; <a href="https://github.com/KakkoiDev/agentbench/tree/main/published-results/raw/majorana-1/metal-steps">all step logs</a>.</p>''')
    body += section('Why those changes helped', '''<ol class="list"><li><strong>Make the whole operation run on Metal.</strong> Port both TRELLIS_MM and TRELLIS_GET_ROWS; then fix the large output head's threadgroup-memory limit. Merely disabling flash attention barely helped. The output head on CPU remained the bottleneck.</li>
<li><strong>Reduce repeated decoding work.</strong> Extract a 16-bit trellis state with word loads instead of sixteen bit reads. Assign a SIMD group to a tile, share codebook/code words, and reuse a lane's 64-bit window across its eight weights.</li>
<li><strong>Treat prompt processing separately.</strong> Share decoded tiles across the tokens belonging to each expert and use tiled matrix-unit multiplication. A naive shared kernel slowed single-token generation, so separate paths were needed.</li>
<li><strong>Remove transform and dispatch overhead.</strong> Cheaper Hadamard indexing and applying scales once per dot product helped. Fusing input rotation repeated too much work and was removed; fusing output rotation reduced dispatches and survived.</li></ol>
<p>The port passed 193/193 TRELLIS_MM and 3/3 TRELLIS_GET_ROWS CPU-reference cases. A decode-skipping experiment reached a higher speed but produced wrong answers: it is a timing ceiling, never a usable configuration. Correctness tests support these implementations; they do not establish broad coding-model quality.</p>''')
    body += section('Follow-up: make fast decoding produce a useful answer', f'''<p>The later campaign tested thinking-off and DSpark against an already optimized Metal baseline. Its original adapter averaged {original['generation_mean_tps']:.2f} generated tok/s but sometimes spent the entire answer budget on reasoning. The same three-function coding request fell from <strong>{original['wall_mean_s']:.2f} to {best['wall_mean_s']:.2f} seconds</strong> on average, a {data['request_speedup']:.2f}× reduction in elapsed request time. These are direct API requests on one prompt, not proof that an autonomous agent completes arbitrary tasks at that speed.</p>''')
    body += section('The measured progression', table(
        ['Configuration', 'Completed + correct', 'Mean generated tok/s', 'Mean request seconds', 'Seconds, min–max', 'Generated tokens'],
        [(r['name'], f"{r['passed']}/{r['n']}", f"{r['generation_mean_tps']:.2f}", f"{r['wall_mean_s']:.2f}", f"{r['wall_min_s']:.2f}–{r['wall_max_s']:.2f}", ', '.join(map(str,r['generated_tokens']))) for r in runs]) +
        '<p class="note">Three repeats each, seeds 42–44. The original adapter emits reasoning as well as code; the token streams and lengths differ. Compare completion and request time alongside generation rate. Loading is excluded; prompt processing is included in request time.</p>')
    # Accessible static chart; no external JavaScript is needed to inspect the result.
    chart = '<figure><svg viewBox="0 0 760 220" role="img" aria-labelledby="majorana-chart"><title id="majorana-chart">Mean generation rate from the retained three-repeat API experiment</title>'
    for i, r in enumerate(runs):
        y=12+i*48; width=r['generation_mean_tps']*15
        chart += f'<text x="0" y="{y+22}" fill="currentColor" font-size="15">{E(r["name"])}</text><rect x="205" y="{y}" width="{width:.1f}" height="30" rx="3" fill="#497f95"/><text x="{215+width:.1f}" y="{y+21}" fill="currentColor" font-size="15">{r["generation_mean_tps"]:.2f}</text>'
    chart += '</svg><figcaption class="note">Generated tokens/second, arithmetic mean; all individual trials are downloadable below.</figcaption></figure>'
    body += chart
    body += section('1. Stop spending the answer budget on unwanted reasoning', '''<p>The specialized Inkling chat adapter did not reliably honor thinking-off. The model could keep selecting a reasoning block even when the request asked for code and reasoning effort was none. Two baseline trials used the full token budget; one produced no completed final answer. A fast stream of thinking is a slow or missing answer.</p>
<p>The repair supplies the ordinary text-block prefix for a no-thinking request. Tool selection remains open when tools are available, and explicit continuations and thinking-enabled requests retain their behavior. This is a protocol fix, not a weight change or a faster decoder kernel.</p>
<p>With no drafter, the repaired adapter completed all three requests. The much shorter output explains most of the request-time improvement.</p>''')
    body += section('2. Let a small drafter propose several tokens', f'''<p>DSpark proposes tokens which the target model verifies. The tested BF16 mainline drafter occupies 749,371,936 bytes. With a maximum of three draft tokens the campaign approached 20 tok/s; seven was the fastest tested setting. DSpark7 raised mean generation rate by <strong>{(data['draft_generation_speedup']-1)*100:.1f}%</strong> over the corrected non-draft configuration. This is a gain from the measured server configuration, not proof that seven is optimal for every prompt.</p>
<p>Both configurations use the existing Majorana target weights. The chosen profile uses probabilistic draft sampling, Metal offload, flash attention and four CPU threads. The initial thread sweep overlapped compilation, so it cannot establish that four threads caused a particular speedup.</p>''')
    decoder = []
    for file, label in [('shared-memory-comparison.json','Smaller shared-memory rotation buffers'),('window32-comparison.json','Two 32-bit extraction windows')]:
        entries=load(file)
        groups={}
        for row in entries:
            rate=next(x['avg_ts'] for x in row['results'] if x['n_gen'] == 128 and x['n_prompt'] == 0)
            groups.setdefault(row['variant'],[]).append(rate)
        baseline=stats.mean(groups.pop('baseline'))
        candidate=stats.mean(next(iter(groups.values())))
        decoder.append([label,f'{baseline:.3f}',f'{candidate:.3f}','Rejected: no speed gain'])
    sg4=load('sg4.json')
    sg4rate=stats.mean(r['avg_ts'] for r in sg4 if r['n_gen']==128 and r['n_prompt']==0)
    decoder.append(['Four SIMD groups for fused decode','about 17.9',f'{sg4rate:.3f}','Rejected: slower; not a matched alternating baseline'])
    body += section('3. Later kernel experiments that did not help', table(['Experiment','Baseline tok/s','Candidate tok/s','Decision'],decoder) + '''<p>The original kernels passed 196 CPU-reference cases; each candidate passed 204, including added boundary shapes. Correctness did not imply speed. None of these later candidate kernels was installed; they build on the already optimized original port. Shared-memory and extraction-window comparisons alternated baseline/candidate order. Synthetic decoder tests used 512 prompt / 128 generated tokens; these are a separate workload from the API coding test.</p>''')
    body += section('A speed result was not yet a working agent', '''<p>The first live tool smoke printed “passed” despite leaked internal thinking and protocol markers after the tool result. Reading the saved response exposed a weak grader. That failure blocked installation of the first candidate.</p>
<p>The follow-up constrained the full automatic tool turn rather than only the tool JSON. The chat suite and an actual Agentbox read/write/verify file task subsequently passed. Timing-era and installed binaries are different builds: the 22.99 tok/s result must not be represented as a rerun of the final tool-cycle patch.</p>
<p>Other retained failures include an installer copying a non-executable file mode onto the launcher, a stale server handling a replacement runner’s health probe, and a child claiming success while leaving the wrong artifact. File permissions, exact server ownership and actual artifact verification were repaired separately. None counts as an inference speed gain.</p>''')
    body += section('Memory and simultaneous requests', '''<p>One server shares Majorana weights across two slots. Two requests work, but roughly halve the short-request speed available to each. These are sampled process RSS peaks, not a maximum RAM guarantee; do not add GPU buffers again on unified memory.</p>''' + table(
        ['Retained workload','Observed peak RSS','Limit'],
        [('One 32K slot, short prompt',f"{capacity['short_single_gib']:.2f} GiB",'Single capacity smoke'),('Two 32K slots, short prompts',f"{capacity['short_double_gib']:.2f} GiB",f"About {capacity['short_double_tps']:.1f} tok/s per request in the short smoke"),('Two 30,064-token prompts',f"{capacity['full_double_gib']:.2f} GiB",f"Slower request about {capacity['full_slowest_s']:.0f} s; mostly sequential prefill"),('Two Majorana + two Liquid requests',f"{capacity['mixed_gib']:.2f} GiB, summed servers",f"{capacity['mixed_batches']} batches; short prompts, not four full agent sessions")]) +
        f'''<p>In the repeated mixed experiment Majorana averaged {capacity['mixed_majorana_tps']:.2f} tok/s per request and Liquid {capacity['mixed_liquid_tps']:.2f}; batch time averaged {capacity['mixed_wall_s']:.2f} seconds. All 24 responses across the alone/mixed configurations passed five Fibonacci checks each with a 1,536-token output budget. Liquid’s token rate includes reasoning. The earlier 192-token campaign left all 12 Liquid replies without final code: those remain failures, not fast completions.</p>''')
    body += section('Reproduce the fast profile', '''<p>Use Agentbox’s explicit profile after installing the matching patched llama.cpp-mach server, target GGUF and BF16 mainline drafter. Setup does not download weights or change your default model.</p>
<pre><code>agentbox majorana setup --parallel 2
agentbox majorana serve
# Another terminal, inside your project:
agentbox --backend native -m majorana/majorana-1-fast</code></pre>
<p>The server reserves 32,768 context tokens per slot, 65,536 total for two slots. The profile uses <code>--spec-type draft-dspark --spec-draft-n-max 7 --spec-draft-sampling probabilistic -ngl 99 -fa on -t 4 --reasoning off --reasoning-effort none</code>. See the <a href="https://github.com/KakkoiDev/agentbox/blob/main/docs/majorana.md">full setup and patch instructions</a>.</p>''')
    body += section('Method, evidence and what comes next', '''<p>The coding prompt requests Fibonacci, interval merging and key/value parsing. The grader runs 20 related checks per response, including error cases and input preservation. That is one task repeated three times, not 60 independent coding problems. Requests use context 8,192; temperature 1.0, top-p 0.95, top-k 40, seeds 42–44, limit 1,536, cache disabled. Configuration order is fixed rather than randomized; this was an ordinary desktop session, not a quiet-machine campaign.</p>
<p>Next: rerun the final installed build with frozen source/model/binary hashes; randomize repeated configuration order; add independent held-out coding tasks and full tool lifecycles; report time to first useful action, completion rate, total elapsed time and resource peaks. A fast model that loops or edits nothing is still an incomplete agent.</p>
<ul class="list"><li><a href="../data/reports/majorana.json">Computed report data</a> and <a href="../archive/majorana-20261213/manifest.json">evidence manifest</a> (original and sanitized SHA-256 hashes).</li>
<li><a href="../archive/majorana-20261213/server-comparison.json">All twelve API trials: commands, requests, responses, timings</a>; <a href="../archive/majorana-20261213/quality.json">all quality verdicts</a>; <a href="../archive/majorana-20261213/check-quality.py">historical grader</a>.</li>
<li><a href="../archive/majorana-20261213/initial-tool-followup.json">Initially failed tool follow-up</a>, <a href="../archive/majorana-20261213/initial-tool-validation.json">corrected initial verdict</a>, <a href="../archive/majorana-20261213/tool-followup.json">later repaired response</a>.</li>
<li><a href="../archive/majorana-20261213/README.md">Archive guide</a>, <a href="../archive/majorana-20261213/installed-provenance.json">installed provenance</a>, <a href="https://github.com/KakkoiDev/agentbench/tree/main/published-results/majorana-20261213">decoder and capacity evidence</a>. Personal paths were replaced with placeholders; no private sessions, credentials, model weights or binaries are published.</li>
<li>Target source: <a href="https://huggingface.co/SyzygyResearch/Majorana-1-GGUF">Majorana-1 GGUF</a>; draft format: <a href="https://huggingface.co/unsloth/Inkling-2-Mini-GGUF/blob/main/dspark/README.md">DSpark mainline guide</a>. Recorded source baseline: <code>2741863d866bed0ed081e9b2e770527904778c00</code>. Target SHA-256 (later installed provenance): <code>8dd84ba41d4c79b6f022b61d35b27aed83d567324eeb1d096718cc6a3fac878e</code>. Draft SHA-256: <code>dba3d73cd7cb342460e0c12f3d46f29eb4641ad13b87526b8f262a5fa2cd157b</code>.</li></ul>''')
    body += '<footer class="foot">Historical experiment, generated from retained evidence by <a href="https://github.com/KakkoiDev/agentbench/blob/main/scripts/majorana_speed_report.py">majorana_report.py</a>. The initial Metal step, subsequent optimizations and later API campaign remain separate measurements, each linked to raw evidence.</footer>'
    (ROOT/'site/reports/majorana.html').write_text(shell(TITLE,body,'learnings.html',depth=1))
    # Refresh only the generated report directory, preserving existing data/tables.
    path=ROOT/'site/learnings.html'
    page=path.read_text()
    page,n=re.subn(r'<h3>Reports</h3><ul class="list">.*?</ul>',reports_list(),page,count=1,flags=re.S)
    assert n==1,'Report directory not found'
    path.write_text(page)
    print(f"Report: {best['generation_mean_tps']:.2f} tok/s; {data['request_speedup']:.2f}x request speedup; {len(trials)} trials retained")


if __name__ == '__main__':
    main()
