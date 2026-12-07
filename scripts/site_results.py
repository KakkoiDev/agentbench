"""The site's Results page, the latest results on Home and every build of a model side by side (2026-12-03): the
public report follows the agentbench app (lab_app/views.js), where one grid of every model on every bench replaced
screens that each showed a slice.

Numbers come from summary.json groups (one per bench + model + setup, with its repeats) and runs.json rows: a cell is
the best setup's mean, with how many runs it has and their range. Translation and speech are not fractions of a task
count, so they stay on the model pages and in Specialists.
"""
import html, json, re

E = lambda s: html.escape(str(s), quote=True)

GROUP = [  # bench -> (group, short label); the order is the grid's column order
    ("coding-v1", "Coding agent", "v1"), ("coding-v2", "Coding agent", "v2"), ("coding-v3", "Coding agent", "v3"),
    ("coding-v4", "Coding agent", "v4 hard"), ("coding-v5", "Coding agent", "v5 hard"),
    ("assistant-en", "Assistant", "English"), ("assistant-lang", "Assistant", "ja / fr"), ("family-jobs", "Assistant", "family"),
    ("family-hard", "Assistant", "hard"), ("family-expert", "Assistant", "expert"), ("routing", "Assistant", "routing"),
    ("vision-v1", "Images", "v1"), ("vision-v2", "Images", "v2"), ("vision-v3", "Images", "v3"),
    ("music-code-v1", "Media and design", "music code"), ("media-v1", "Media and design", "media v1"), ("media-v2", "Media and design", "media v2"),
    ("penpot-v1", "Media and design", "Penpot v1"), ("penpot-v2", "Media and design", "Penpot v2"),
]
GRID_BENCHES = [g[0] for g in GROUP]
META = {g[0]: (g[1], g[2]) for g in GROUP}
HOSTED = ("deepseek/", "claude/")
ENGINES = ("mtplx/", "omlx/", "mlxlm/", "ds4/", "slotstream/")
SKIP_MODELS = ("stream/",)   # expert-streaming engine experiments, not models


def family_of(model):
    """(family, build), as lab_app/scorecard.py: builds of one model share a family."""
    if model.startswith(ENGINES):
        eng, rest = model.split("/", 1)
        m = re.match(r"^(.*?)-(\d+b)(?:-(.*))?$", rest.split(":")[0])
        return (f"{m.group(1)}:{m.group(2)}", " ".join(x for x in (eng, m.group(3) or "") if x)) if m else (rest, eng)
    if ":" not in model or model.startswith(HOSTED) or model.startswith("hf.co/"):
        return model, ""
    name, tag = model.split(":", 1)
    parts = tag.split("-")
    size = [p for p in parts if re.fullmatch(r"[ae]?\d+(\.\d+)?[bm]", p)]
    rest = [p for p in parts if p not in size]
    return name + (":" + "-".join(size) if size else ""), "-".join(rest) or "default"


def fmt(x):
    return f"{x:g}" if isinstance(x, (int, float)) else str(x)


def cells(S):
    """(model, bench) -> the best group: highest mean share, then most runs."""
    out = {}
    for g in S.summary:
        if g["bench"] not in META or not g.get("out_of") or g["model"].startswith(SKIP_MODELS):
            continue
        k = (g["model"], g["bench"])
        if k not in out or (g["mean"] / g["out_of"], g["runs"]) > (out[k]["mean"] / out[k]["out_of"], out[k]["runs"]):
            out[k] = g
    return out


def page_of(MODELS, model):
    return next((m for m in MODELS if model in m["keys"]), None)


def shade(share):
    return f"background:color-mix(in srgb, var(--fg) {round(6 + share * 30)}%, transparent)"


def cell_html(g, href):
    share = g["mean"] / g["out_of"]
    spread = f" (runs {fmt(min(g['scores']))}–{fmt(max(g['scores']))})" if g["runs"] > 1 and min(g["scores"]) != max(g["scores"]) else ""
    title = f"{g['bench']}: {fmt(g['mean'])} of {g['out_of']}, mean of {g['runs']} run{'s' if g['runs'] > 1 else ''}{spread} · {g['setup']}"
    inner = f'<span class="rg-s">{fmt(round(g["mean"], 1))}/{g["out_of"]}</span>' + (f'<span class="rg-n">×{g["runs"]}</span>' if g["runs"] > 1 else "")
    body = f'<a href="{href}" title="{E(title)}">{inner}</a>' if href else f'<span title="{E(title)}">{inner}</span>'
    return f'<td class="rg-c" data-g="{E(META[g["bench"]][0])}" style="{shade(share)}">{body}</td>'


def page(S, MODELS, shell):
    C = cells(S)
    models = sorted({m for m, _ in C}, key=lambda m: family_of(m))
    benches = [b for b in GRID_BENCHES if any(b == bb for _, bb in C)]
    spans = []
    for b in benches:
        g = META[b][0]
        if spans and spans[-1][0] == g:
            spans[-1][1] += 1
        else:
            spans.append([g, 1])
    head = ('<thead><tr class="rg-grp"><th scope="col" rowspan="2" class="rg-m">Model</th><th scope="col" rowspan="2" class="n">Size<span class="u">GB</span></th>'
            + "".join(f'<th scope="colgroup" colspan="{n}" data-g="{E(g)}">{E(g)}</th>' for g, n in spans) + "</tr><tr>"
            + "".join(f'<th scope="col" class="rg-b" data-g="{E(META[b][0])}" title="{E(S_BENCH(b))}">{E(META[b][1])}</th>' for b in benches) + "</tr></thead>")
    rows, fam_seen = [], None
    fams = {}
    for m in models:
        fams.setdefault(family_of(m)[0], []).append(m)
    for m in models:
        fam, build = family_of(m)
        sib = len(fams[fam])
        mp = page_of(MODELS, m)
        href = f"models/{mp['slug']}.html" if mp else None
        hosted = m.startswith(HOSTED)
        if sib > 1 and fam != fam_seen:
            fp = next((page_of(MODELS, x) for x in fams[fam] if page_of(MODELS, x)), None)
            label = f'<a href="models/{fp["slug"]}.html">{E(fam)}</a>' if fp else E(fam)
            rows.append(f'<tr class="rg-fam"><th scope="rowgroup" colspan="{2 + len(benches)}">{label} <span class="note">· {sib} builds</span></th></tr>')
        fam_seen = fam
        name = build if sib > 1 else m
        size = S.sizes.get(m)
        tds = []
        for b in benches:
            g = C.get((m, b))
            tds.append(cell_html(g, href and f"{href}") if g else f'<td class="rg-c rg-nil" data-g="{E(META[b][0])}"></td>')
        rows.append(f'<tr class="{"rg-sub " if sib > 1 else ""}{"rg-hosted" if hosted else ""}"><th scope="row" class="rg-m">'
                    + (f'<a href="{href}">{E(name)}</a>' if href else E(name)) + (' <span class="note">hosted</span>' if hosted else "")
                    + f'</th><td class="n">{fmt(size) if size else "—"}</td>{"".join(tds)}</tr>')
    groups = []
    for g, _ in spans:
        if g not in groups:
            groups.append(g)
    filt = ('<div class="rg-filters" role="group" aria-label="Bench group"><button type="button" data-f="all" aria-pressed="true">All benches</button>'
            + "".join(f'<button type="button" data-f="{E(g)}" aria-pressed="false">{E(g)}</button>' for g in groups)
            + '</div><div class="rg-filters" role="group" aria-label="Models"><button type="button" data-h="all" aria-pressed="true">All models</button>'
            + '<button type="button" data-h="local" aria-pressed="false">Local only</button></div>')
    # chart data: best share per bench for local models with a known size
    pts = {b: [dict(m=m, s=S.sizes[m], q=round(100 * C[(m, b)]["mean"] / C[(m, b)]["out_of"]), t=f"{fmt(round(C[(m, b)]['mean'], 1))}/{C[(m, b)]['out_of']}",
                    href=(f"models/{page_of(MODELS, m)['slug']}.html" if page_of(MODELS, m) else None))
                for m in models if (m, b) in C and S.sizes.get(m) and not m.startswith(HOSTED)] for b in benches}
    opts = "".join(f'<option value="{E(b)}"{" selected" if b == "coding-v4" else ""}>{E(META[b][0])} · {E(META[b][1])}</option>' for b in benches if len(pts[b]) > 1)
    body = f"""
<div class="ptitle"><p class="sc note">Every model on every bench · updated {S.today}</p>
<h1>Results</h1>
<p class="dek">The best setup of every model on every bench we ran on this Mac. Darker is better; ×3 means the score is the mean of three runs.
Builds of one model (quantizations, engines) sit together under it. Hover a cell for its setup and spread; click it for the model's page.</p></div>
<div class="rg-bar">{filt}</div>
<div class="tblbox rg-wrap"><table class="mdt rg">{head}<tbody>{"".join(rows)}</tbody></table></div>
<p class="note">Empty: not run. Coding v4 and v5 count hidden tests passed; the others count tasks, jobs or steps. Speed: <a href="speed.html">Speed</a> ·
outside measures: <a href="intelligence.html">Intelligence</a> · the best model per job, with error bars: <a href="rankings.html">Rankings</a>.</p>
<section class="sec" aria-labelledby="mem"><div class="sec-h"><h2 id="mem">Score vs memory</h2>
<label class="note">Bench <select id="rg-pick">{opts}</select></label></div>
<div id="rg-chart" class="rg-chart"></div>
<p class="note">Each dot is a local model's best setup; the line joins the models no smaller model beats, the ones worth their memory. Size is the download in GB, close to what the model takes in memory.</p></section>
<script type="application/json" id="rg-data">{json.dumps(pts, ensure_ascii=False).replace("</", "<\\/")}</script>
<script>{JS}</script>
"""
    return shell("Results: every local model on every bench, 32 GB Mac mini M6", body, "results.html",
                 desc="Every local AI model we ran on a 32 GB Mac mini M6 against every bench: coding agent, assistant, family jobs, images, media and design.")


S_BENCH = lambda b: b   # replaced by build(): the bench's long description


def latest(S, MODELS, n=8):
    """The newest runs, with the change against the previous run of the same model, bench and setup."""
    rows = [r for r in S.rows if not r.get("set_aside") and r.get("bench") in META and r.get("out_of") and r.get("date")]
    rows.sort(key=lambda r: (r["date"], r.get("run", "")), reverse=True)
    out = []
    for r in rows[:n]:
        prev = [x for x in rows if x["model"] == r["model"] and x["bench"] == r["bench"] and x["setup"] == r["setup"]
                and (x["date"], x.get("run", "")) < (r["date"], r.get("run", "")) and x["out_of"] == r["out_of"]]
        d = None
        if prev:
            d = r["score"] - prev[0]["score"]
        mp = page_of(MODELS, r["model"])
        name = f'<a href="models/{mp["slug"]}.html">{E(r["model"])}</a>' if mp else E(r["model"])
        ch = ('<span class="note">first run</span>' if d is None else
              f'<span class="lr-d {"up" if d > 0 else "down" if d < 0 else ""}">{"▲ +" if d > 0 else "▼ " if d < 0 else "= "}{fmt(d) if d else "same"} vs {fmt(prev[0]["score"])}/{prev[0]["out_of"]}</span>')
        out.append(f'<li><span>{name} <span class="note">· {E(META[r["bench"]][0])} {E(META[r["bench"]][1])} · {E(r["setup"])}</span></span>'
                   f'<strong class="num">{fmt(r["score"])}/{r["out_of"]}</strong><span class="note">{E(r["date"])}</span>{ch}</li>')
    return (f'<section class="sec" aria-labelledby="latest"><div class="sec-h"><h2 id="latest">Latest results</h2></div>'
            f'<ul class="lr">{"".join(out)}</ul><p class="note">Every model on every bench, in one grid: <a href="results.html">Results</a>.</p></section>')


def builds(S, MODELS, m):
    """On a model page: every build of this model (its quantizations and engines) side by side, bench by bench."""
    C = cells(S)
    fams = {family_of(k)[0] for k in m["keys"]}
    sibs = sorted({x for x, _ in C if family_of(x)[0] in fams}, key=family_of)
    if len(sibs) < 2:
        return ""
    benches = [b for b in GRID_BENCHES if any((x, b) in C for x in sibs)]
    base = max(sibs, key=lambda x: sum((x, b) in C for b in benches))
    head = "<thead><tr><th scope=\"col\">Bench</th>" + "".join(
        f'<th scope="col" class="n">{E(family_of(x)[1] or x)}<span class="u">{fmt(S.sizes[x]) + " GB" if S.sizes.get(x) else ""}{" · reference" if x == base else ""}</span></th>' for x in sibs) + "</tr></thead>"
    rows = []
    for b in benches:
        tds = []
        for x in sibs:
            g, ref = C.get((x, b)), C.get((base, b))
            if not g:
                tds.append('<td class="n note">—</td>')
                continue
            d = g["mean"] - ref["mean"] if ref and x != base and ref["out_of"] == g["out_of"] else 0
            tds.append(f'<td class="n" style="{shade(g["mean"] / g["out_of"])}">{fmt(round(g["mean"], 1))}/{g["out_of"]}'
                       + (f' <span class="note">×{g["runs"]}</span>' if g["runs"] > 1 else "")
                       + (f' <span class="lr-d {"up" if d > 0 else "down"}">{"+" if d > 0 else ""}{fmt(round(d, 1))}</span>' if d else "") + "</td>")
        rows.append(f'<tr><th scope="row">{E(META[b][0])} · {E(META[b][1])}</th>{"".join(tds)}</tr>')
    return (f'<section class="sec" aria-labelledby="builds"><div class="sec-h"><h2 id="builds">Every build side by side</h2></div>'
            f'<p class="note">Each build\'s best setup per bench; +/− against the build with the most results ({E(base)}).</p>'
            f'<div class="tblbox"><table class="mdt">{head}<tbody>{"".join(rows)}</tbody></table></div></section>')


JS = r"""
(function () {
  var data = JSON.parse(document.getElementById('rg-data').textContent);
  var table = document.querySelector('table.rg'), q = new URLSearchParams(location.hash.slice(1));
  function apply() {
    var g = q.get('g') || 'all', hosted = q.get('m') !== 'local';
    table.querySelectorAll('[data-g]').forEach(function (c) { c.hidden = g !== 'all' && c.dataset.g !== g; });
    table.querySelectorAll('tr.rg-hosted').forEach(function (r) { r.hidden = !hosted; });
    document.querySelectorAll('.rg-filters [data-f]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.f === g)); });
    document.querySelectorAll('.rg-filters [data-h]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.h === (hosted ? 'all' : 'local'))); });
    table.querySelectorAll('tr.rg-fam th').forEach(function (th) { th.colSpan = 2 + table.querySelectorAll('thead tr:nth-child(2) th:not([hidden])').length; });
  }
  function set(k, v) { if (v === 'all') q.delete(k); else q.set(k, v); history.replaceState(null, '', '#' + q.toString()); apply(); }
  document.querySelectorAll('.rg-filters [data-f]').forEach(function (b) { b.onclick = function () { set('g', b.dataset.f); }; });
  document.querySelectorAll('.rg-filters [data-h]').forEach(function (b) { b.onclick = function () { set('m', b.dataset.h); }; });
  apply();
  var pick = document.getElementById('rg-pick'), box = document.getElementById('rg-chart'), ns = 'http://www.w3.org/2000/svg';
  function s(tag, a, text) { var e = document.createElementNS(ns, tag); for (var k in a) e.setAttribute(k, a[k]); if (text != null) e.textContent = text; return e; }
  function draw() {
    var pts = data[pick.value] || [], W = 720, H = 320, L = 44, R = 170, T = 16, B = 36;
    var maxX = Math.max.apply(null, [24].concat(pts.map(function (p) { return p.s; })));
    var x = function (v) { return L + v / maxX * (W - L - R); }, y = function (v) { return T + (100 - v) / 100 * (H - T - B); };
    var svg = s('svg', { viewBox: '0 0 ' + W + ' ' + H, class: 'rg-svg', role: 'img', 'aria-label': 'Score against size for ' + pick.value });
    [0, 25, 50, 75, 100].forEach(function (v) { svg.appendChild(s('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'rg-gl' })); svg.appendChild(s('text', { x: L - 6, y: y(v) + 4, 'text-anchor': 'end', class: 'rg-ax' }, v + '%')); });
    for (var g = 0; g <= maxX; g += 8) svg.appendChild(s('text', { x: x(g), y: H - B + 16, 'text-anchor': 'middle', class: 'rg-ax' }, g + ' GB'));
    var sorted = pts.slice().sort(function (a, b) { return a.s - b.s || b.q - a.q; }), front = [], best = -1;
    sorted.forEach(function (p) { if (p.q > best) { front.push(p); best = p.q; } });
    if (front.length > 1) svg.appendChild(s('polyline', { points: front.map(function (p) { return x(p.s) + ',' + y(p.q); }).join(' '), class: 'rg-pf' }));

    var placed = pts.map(function (q) { return { x: x(q.s) - 7, y: y(q.q) - 7, w: 14, h: 14 }; });   // the dots are taken space too   // labels: try above, below, further up and down; flip left at the right edge; skip when nothing is free
    function freeSpot(px, py, text) {
      var w = text.length * 6.3 + 4, tries = [-8, 17, -22, 31];
      for (var side = 0; side < 2; side++) {
        for (var i = 0; i < tries.length; i++) {
          var left = side === 1 || px + 9 + w > W, x0 = left ? px - 9 - w : px + 9, y0 = py + tries[i] - 11;
          if (x0 < 0 || y0 < 0 || y0 + 13 > H) continue;
          var r = { x: x0, y: y0, w: w, h: 13 };
          if (!placed.some(function (q) { return r.x < q.x + q.w && q.x < r.x + r.w && r.y < q.y + q.h && q.y < r.y + r.h; })) {
            placed.push(r); return { x: left ? px - 9 : px + 9, y: py + tries[i], anchor: left ? 'end' : 'start' };
          }
        }
      }
      return null;
    }
    pts.forEach(function (p) {
      var on = front.indexOf(p) >= 0, a = p.href ? s('a', { href: p.href }) : s('g', {});
      a.appendChild(s('title', {}, p.m + ': ' + p.t + ' · ' + p.s + ' GB'));
      a.appendChild(s('circle', { cx: x(p.s), cy: y(p.q), r: 6, class: 'rg-pt' + (on ? ' on' : '') }));
      var at = on ? freeSpot(x(p.s), y(p.q), p.m) : null;
      if (at) a.appendChild(s('text', { x: at.x, y: at.y, 'text-anchor': at.anchor, class: 'rg-lb' }, p.m));
      svg.appendChild(a);
    });
    box.textContent = ''; box.appendChild(svg);
  }
  if (pick) { pick.onchange = draw; draw(); }
})();
"""

CSS = """
/* Results grid, latest results, builds side by side (site_results.py, 2026-12-03) */
.rg-bar{display:flex; flex-wrap:wrap; gap:8px 16px; margin:8px 0 12px}
.rg-filters{display:inline-flex; flex-wrap:wrap; border:1px solid var(--rule)}
.rg-filters button{all:unset; cursor:pointer; padding:3px 10px; font-size:13px; line-height:20px}
.rg-filters button[aria-pressed="true"]{background:var(--fg); color:var(--bg)}
.rg-filters button:focus-visible{outline:2px solid var(--link); outline-offset:1px}
.rg-wrap{overflow-x:auto}
table.rg{border-collapse:separate; border-spacing:0; font-size:13px}
table.rg thead th{position:sticky; top:0; background:var(--bg); z-index:1}
table.rg tr.rg-grp th{text-align:center; font-variant:small-caps; letter-spacing:.03em; border-bottom:1px solid var(--hair)}
table.rg th.rg-b{font-weight:500; text-align:center; white-space:nowrap; font-size:12px}
table.rg th.rg-m{position:sticky; left:0; background:var(--bg); z-index:2; text-align:left; min-width:150px; max-width:240px; white-space:normal; box-shadow:inset -1px 0 0 var(--hair)}
table.rg tr.rg-sub th.rg-m{padding-left:22px; font-weight:400}
table.rg tr.rg-fam th{position:sticky; left:0; background:var(--tint); text-align:left; font-weight:700}
table.rg td.rg-c{padding:0; text-align:center; min-width:58px; border-right:1px solid var(--bg); border-bottom:1px solid var(--bg)}
table.rg td.rg-c a, table.rg td.rg-c > span{display:block; padding:6px 4px; color:var(--fg); text-decoration:none}
table.rg td.rg-c a:hover{text-decoration:underline}
.rg-s{font-weight:600; font-variant-numeric:tabular-nums}
.rg-n{font-size:10px; color:var(--fg-2); margin-left:2px}
.rg-chart{max-width:780px}
.rg-svg{width:100%; height:auto; display:block}
.rg-gl{stroke:var(--hair)} .rg-ax{fill:var(--fg-2); font-size:11px} .rg-pf{fill:none; stroke:var(--fg); stroke-width:2}
.rg-pt{fill:var(--fg-2); stroke:var(--bg); stroke-width:2} .rg-pt.on{fill:var(--fg)} .rg-lb{fill:var(--fg); font-size:11px}
.lr{list-style:none; margin:0; padding:0}
.lr li{display:grid; grid-template-columns:minmax(0,1fr) auto; gap:2px 12px; padding:8px 0; border-top:1px solid var(--hair)}
.lr li:first-child{border-top:0}
.lr .num{text-align:right}
.lr-d{font-size:12px; white-space:nowrap; text-align:right}
.lr-d.down{color:var(--fg); font-weight:600}
.mdt th .u{display:block; font-weight:400; font-size:11px; color:var(--fg-2)}
@media (max-width:640px){ table.rg th.rg-m{min-width:110px; max-width:140px} }
"""
