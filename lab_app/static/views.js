/* agentbench: the screens built around every model x every bench (2026-12-03, when the GLM lab app became agentbench).
   Home (what runs, what just finished, the machine), Results (the grid), Model (one model and its quantizations side by
   side) and Queue (the bench queue, failed and running first, with logs). Data: /api/scorecard (lab_app/scorecard.py),
   /api/bench-queue (benchq.py), /api/now. Helpers come from app.js (window.LabViews(helpers)). */
window.LabViews = function (H) {
  var h = H.h, put = H.put, api = H.api, post = H.post, toast = H.toast, card = H.card, meter = H.meter, header = H.header,
      section = H.section, chip = H.chip, dur = H.dur, at = H.at, confirmDialog = H.confirmDialog, f2 = H.f2;
  var GROUPS = ['Coding agent', 'Assistant', 'Vision', 'Media and design', 'Games', 'Quick tests', 'Other'];
  var QUEUEABLE = /^(agentic-v[1-6]|arena-analysis-v1|arena-v4(-open)?|mini-(en|lang)|family(-hard|-expert)?|vision-v[1-3]|music-code-v1|media-v[12]|penpot-v[12])$/;
  var CH = { done: 'st-done', 'done (earlier)': 'st-done', running: 'st-running', pending: 'st-waiting', failed: 'st-failed', stopped: 'st-blocked' };

  function benchOf(desc) {   // a queue job's bench, as scorecard.bench_of_job
    var d = String(desc || '').toLowerCase(), map = [['mini en', 'mini-en'], ['mini lang', 'mini-lang'], ['family standard', 'family'], ['family hard', 'family-hard'], ['family expert', 'family-expert']];
    for (var i = 0; i < map.length; i++) if (d.indexOf(map[i][0]) === 0) return map[i][1];
    return d.split(' ')[0];
  }
  function params() { return new URLSearchParams((location.hash.split('?')[1] || '')); }
  function setParams(name, p) { var q = p.toString(); history.replaceState(null, '', '#' + name + (q ? '?' + q : '')); }
  function benchLabel(sc, id) { var b = sc.benches.filter(function (x) { return x.id === id; })[0]; return b ? (b.group === 'Other' ? id : b.group + ' ' + b.label) : id; }
  function cellMap(sc) { var m = {}; sc.cells.forEach(function (c) { m[c.model + '\u0000' + c.bench] = c; }); return m; }
  function modelLink(id, text) { return h('a', { href: '#model/' + encodeURIComponent(id), text: text || id }); }
  function shade(pct) { return 'background:color-mix(in srgb, var(--ok) ' + Math.round(8 + pct * 0.42) + '%, transparent)'; }
  function age(date) {
    if (!date) return '';
    var d = new Date(date.replace(' ', 'T')), days = Math.floor((Date.now() - d) / 864e5);
    return days <= 0 ? 'today' : days === 1 ? 'yesterday' : days < 30 ? days + ' days ago' : date.slice(0, 10);
  }
  function delta(score, prev) {
    if (!prev) return h('span', { class: 'hint', text: 'first run' });
    var a = score.split('/'), b = prev.split('/'), d = Number(a[0]) - Number(b[0]);
    return h('span', { class: 'delta ' + (d > 0 ? 'up' : d < 0 ? 'down' : 'same'), text: (d > 0 ? '▲ +' + d : d < 0 ? '▼ ' + d : '= same') + ' vs ' + prev });
  }

  // ---------- queueing a run from the grid ----------
  function queueBest(model, bench, sc) {
    return confirmDialog({ eyebrow: 'Queue a bench', title: benchLabel(sc, bench) + ' on ' + model, confirm: 'Queue it',
      sub: 'It runs the way the best-result queue runs every bench: best mode, thinking high, agentbox.',
      rows: [['Bench', bench], ['Model', model], ['Starts', 'when the GPU is free (one GPU job at a time)']],
      note: 'mini is paused while it runs and resumed after, as in the bench queue.' + (/^arena-v4/.test(bench) ? ' The best bot then challenges the hall of fame.' : '') })
      .then(function (ok) {
        if (!ok) return;
        return post('/api/queue/add', { kind: 'best', args: { bench: bench, model: model } })
          .then(function (r) { toast('Queued: ' + r.queued.title, false, ['#queue', 'View lab queue']); H.route(); }, function (e) { toast(e.message, true); });
      });
  }

  // ---------- the drill-down of one cell ----------
  function openCell(c, sc) {
    var prev = document.activeElement, body = h('div', { class: 'stack' }, h('p', { class: 'muted', text: 'Loading…' }));
    var close = h('button', { type: 'button', class: 'icon-btn', 'aria-label': 'Close', text: '×' });
    var panel = h('aside', { class: 'drawer', role: 'dialog', 'aria-modal': 'true', 'aria-label': benchLabel(sc, c.bench) + ' on ' + c.model },
      h('div', { class: 'row between' }, h('div', { class: 'stack', style: 'gap:2px' }, h('span', { class: 'eyebrow', text: benchLabel(sc, c.bench) }),
        h('h2', { text: c.model })), close), body);
    var scrim = h('div', { class: 'scrim' }, panel);
    function shut() { scrim.remove(); document.removeEventListener('keydown', key); if (prev && prev.focus) prev.focus(); }
    function key(e) { if (e.key === 'Escape') shut(); }
    close.onclick = shut; scrim.addEventListener('click', function (e) { if (e.target === scrim) shut(); });
    document.body.appendChild(scrim); document.addEventListener('keydown', key); close.focus();
    var what = (sc.benches.filter(function (b) { return b.id === c.bench; })[0] || {}).what;
    function runRow(r, i) {
      var b = h('button', { type: 'button', class: 'btn btn-sm', text: i === 0 ? 'Tasks' : 'Tasks' });
      var tasks = h('div');
      b.onclick = function () {
        b.disabled = true;
        api('/api/run-detail?run=' + encodeURIComponent(r.run)).then(function (d) {
          tasks.textContent = '';
          put(tasks, h('ul', { class: 'tasks' }, (d.tasks || []).map(function (t) {
            return h('li', { class: t.ok ? 'ok' : 'bad' }, h('span', { text: t.ok ? '✓ ' : '✗ ' }), h('span', { text: t.task }),
              t.of ? h('span', { class: 'hint', text: ' · tests ' + t.passed + '/' + t.of }) : null);
          })), d.notes ? h('details', {}, h('summary', { text: 'Notes' }), h('pre', { class: 'log', text: d.notes })) : null,
          h('p', { class: 'hint mono', text: d.folder }));
        }, function (e) { tasks.textContent = e.message; });
      };
      return h('li', { class: 'run' + (r.run === c.best_run ? ' best' : '') },
        h('div', { class: 'row between' }, h('strong', { class: 'num', text: r.score + '/' + r.total }), h('span', { class: 'hint', text: r.date + ' · ' + age(r.date) })),
        h('span', { class: 'hint', text: [r.setup, r.seconds ? r.seconds + ' s per task' : '', r.timeouts ? r.timeouts + ' timed out' : '', r.run === c.best_run ? 'best run' : ''].filter(Boolean).join(' · ') }),
        h('span', { class: 'hint mono', text: r.run }), b, tasks);
    }
    body.textContent = '';
    put(body, what ? h('p', { class: 'muted', text: what }) : null,
      c.n ? h('dl', { class: 'kv2' }, [['Best', c.score + '/' + c.total + ' (' + c.pct + '%)'], ['Runs', c.n + (c.n > 1 ? ' · ' + c.low + '–' + c.high + '%' : '')], ['Last run', age(c.last)]]
        .map(function (x) { return h('div', {}, h('dt', { text: x[0] }), h('dd', { text: x[1] })); })) : h('p', { class: 'muted', text: 'Never run.' }),
      c.live ? h('p', {}, chip(c.live === 'running' ? 'st-running' : 'st-waiting', c.live === 'running' ? 'Running now' : 'Queued'), ' ', h('a', { href: '#benches-live', text: 'Queue' })) : null,
      c.runs && c.runs.length ? h('ol', { class: 'runs' }, c.runs.map(runRow)) : null,
      !c.live && QUEUEABLE.test(c.bench) && installed(sc, c.model) ? h('button', { type: 'button', class: 'btn btn-primary', text: c.n ? 'Run it again' : 'Queue this bench',
        onclick: function () { shut(); queueBest(c.model, c.bench, sc); } }) : null);
  }
  function installed(sc, id) { return sc.models.some(function (m) { return m.id === id && m.installed; }); }

  // ---------- Results: every model x every bench ----------
  function grid(main) {
    return api('/api/scorecard').then(function (sc) {
      var p = params(), group = p.get('group') || 'all', only = p.get('show') || 'all';
      var cm = cellMap(sc);
      var benches = sc.benches.filter(function (b) { return group === 'all' || b.group === group; });
      var models = sc.models.filter(function (m) {
        if (only === 'installed' && !m.installed) return false;
        if (only === 'local' && m.where !== 'local') return false;
        return benches.some(function (b) { return cm[m.id + '\u0000' + b.id]; });
      });
      function filterBtn(key, val, label) {
        var on = (key === 'group' ? group : only) === val;
        return h('button', { type: 'button', 'aria-pressed': on ? 'true' : 'false', text: label,
          onclick: function () { var q = params(); if (val === 'all') q.delete(key); else q.set(key, val); setParams('grid', q); H.route(); } });
      }
      var groupsPresent = GROUPS.filter(function (g) { return sc.benches.some(function (b) { return b.group === g; }); });
      var filters = h('div', { class: 'filters' },
        h('div', { class: 'seg', role: 'group', 'aria-label': 'Bench group' }, [filterBtn('group', 'all', 'All benches')].concat(groupsPresent.map(function (g) { return filterBtn('group', g, g); }))),
        h('div', { class: 'seg', role: 'group', 'aria-label': 'Models' }, filterBtn('show', 'all', 'All models'), filterBtn('show', 'local', 'Local'), filterBtn('show', 'installed', 'Installed')));
      // header: group row, then bench row
      var spans = []; benches.forEach(function (b) { var last = spans[spans.length - 1]; if (last && last.g === b.group) last.n++; else spans.push({ g: b.group, n: 1 }); });
      var thead = h('thead', {},
        h('tr', { class: 'grp' }, h('th', { scope: 'col', rowspan: 2, class: 'mcol' }, 'Model'), h('th', { scope: 'col', rowspan: 2, class: 'n' }, 'Size', h('span', { class: 'u', text: 'GB' })),
          spans.map(function (s) { return h('th', { scope: 'colgroup', colspan: s.n, text: s.g }); })),
        h('tr', {}, benches.map(function (b) { return h('th', { scope: 'col', class: 'bcol', title: b.what }, b.label); })));
      var tbody = h('tbody'), fam = null;
      models.forEach(function (m) {
        var sib = models.filter(function (x) { return x.family === m.family; }).length;
        if (sib > 1 && m.family !== fam) tbody.appendChild(h('tr', { class: 'fam' }, h('th', { scope: 'rowgroup', colspan: 2 + benches.length }, modelLink(models.filter(function (x) { return x.family === m.family; })[0].id, m.family), h('span', { class: 'hint', text: ' · ' + sib + ' builds' }))));
        fam = m.family;
        var name = sib > 1 ? m.variant : m.id;
        tbody.appendChild(h('tr', { class: sib > 1 ? 'sub' : null },
          h('th', { scope: 'row', class: 'mcol' }, modelLink(m.id, name), m.where === 'hosted' ? h('span', { class: 'hint', text: ' · hosted' }) : !m.installed ? h('span', { class: 'hint', text: ' · removed' }) : null),
          h('td', { class: 'n', text: m.size_gb ? f2(m.size_gb, 1) : '—' }),
          benches.map(function (b) {
            var c = cm[m.id + '\u0000' + b.id];
            if (!c) {
              var can = m.installed && QUEUEABLE.test(b.id);
              return h('td', { class: 'hc nil' + (can ? ' can' : '') },
                can ? h('button', { type: 'button', class: 'cellbtn', 'aria-label': 'Queue ' + b.id + ' on ' + m.id, title: 'Never run · click to queue', onclick: function () { queueBest(m.id, b.id, sc); } }, h('span', { 'aria-hidden': 'true', text: '+' })) : null);
            }
            var live = c.live ? h('span', { class: 'live ' + c.live, title: c.live === 'running' ? 'running now' : 'queued' }) : null;
            return h('td', { class: 'hc', style: c.n ? shade(c.pct) : null },
              h('button', { type: 'button', class: 'cellbtn', 'aria-label': b.id + ' on ' + m.id + ': ' + (c.n ? c.score + ' of ' + c.total : c.live), onclick: function () { openCell(c, sc); } },
                c.n ? h('span', { class: 'sc num', text: c.score + '/' + c.total }) : h('span', { class: 'hint', text: c.live === 'running' ? 'running' : 'queued' }),
                c.n > 1 ? h('span', { class: 'cnt', text: '×' + c.n }) : null, live));
          })));
      });
      var table = h('div', { class: 'table-wrap freeze heat' }, h('table', { class: 't' }, h('caption', { class: 'sr-only', text: 'Best result of every model on every bench' }), thead, tbody));
      var legend = h('div', { class: 'legend hint' },
        h('span', {}, h('i', { class: 'sw', style: shade(20) }), ' low'), h('span', {}, h('i', { class: 'sw', style: shade(100) }), ' all solved'),
        h('span', { text: 'n/m = best run · ×3 = runs · ' }), h('span', {}, h('span', { class: 'live running' }), ' running'), h('span', {}, h('span', { class: 'live queued' }), ' queued'),
        h('span', { text: '+ = never run, click to queue (installed models)' }));
      put(main, header('Results', 'The best result of every model on every bench, from the result folders themselves (updated ' + sc.generated + '). Click a cell for its runs and tasks.',
        h('a', { class: 'btn', href: '#results', text: 'All runs as a table' })), filters,
        models.length ? table : H.empty('No results for this filter.'), legend,
        scatter(sc, benches), sc.errors && sc.errors.length ? h('div', { class: 'err', text: 'Some results could not be read: ' + sc.errors.join('; ') }) : null);
    });
  }

  // ---------- score vs memory, with the Pareto line ----------
  function scatter(sc, benches) {
    var cm = cellMap(sc), p = params();
    var pick = p.get('chart') || (benches.filter(function (b) { return b.id === 'agentic-v4'; })[0] || benches[0] || {}).id;
    var sel = h('select', { class: 'input', style: 'width:auto', 'aria-label': 'Bench for the chart' }, benches.map(function (b) { return h('option', { value: b.id, selected: b.id === pick ? '' : null, text: b.group + ' · ' + b.label }); }));
    sel.onchange = function () { var q = params(); q.set('chart', sel.value); setParams('grid', q); H.route(); };
    var pts = sc.models.map(function (m) { var c = cm[m.id + '\u0000' + pick]; return c && c.n && m.size_gb ? { m: m, c: c } : null; }).filter(Boolean);
    var W = 720, Hh = 320, L = 44, R = 150, T = 16, B = 36, maxX = Math.max.apply(null, [24].concat(pts.map(function (q) { return q.m.size_gb; })));
    var x = function (v) { return L + v / maxX * (W - L - R); }, y = function (v) { return T + (100 - v) / 100 * (Hh - T - B); };
    var ns = 'http://www.w3.org/2000/svg';
    function s(tag, a, text) { var e = document.createElementNS(ns, tag); for (var k in a) e.setAttribute(k, a[k]); if (text != null) e.textContent = text; return e; }
    var svg = s('svg', { viewBox: '0 0 ' + W + ' ' + Hh, class: 'chart', role: 'img', 'aria-label': 'Score against model size for ' + pick });
    [0, 25, 50, 75, 100].forEach(function (v) { svg.appendChild(s('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'gridline' })); svg.appendChild(s('text', { x: L - 6, y: y(v) + 4, 'text-anchor': 'end', class: 'axis' }, v + '%')); });
    for (var g = 0; g <= maxX; g += 8) svg.appendChild(s('text', { x: x(g), y: Hh - B + 16, 'text-anchor': 'middle', class: 'axis' }, g + ' GB'));
    svg.appendChild(s('text', { x: W - R, y: Hh - 4, 'text-anchor': 'end', class: 'axis' }, 'model size, GB (about what it takes in memory)'));
    // Pareto: the best score at each size or less
    var sorted = pts.slice().sort(function (a, b) { return a.m.size_gb - b.m.size_gb || b.c.pct - a.c.pct; }), front = [], best = -1;
    sorted.forEach(function (q) { if (q.c.pct > best) { front.push(q); best = q.c.pct; } });
    if (front.length > 1) svg.appendChild(s('polyline', { points: front.map(function (q) { return x(q.m.size_gb) + ',' + y(q.c.pct); }).join(' '), class: 'pareto' }));

    // labels: try above, below, further up and down; flip left at the right edge; skip when nothing is free (the dot keeps its tooltip)
    var placed = pts.map(function (q) { return { x: x(q.m.size_gb) - 7, y: y(q.c.pct) - 7, w: 14, h: 14 }; });   // the dots are taken space too
    function freeSpot(px, py, text) {
      var w = text.length * 6.3 + 4, tries = [-8, 17, -22, 31];
      for (var side = 0; side < 2; side++) {
        for (var i = 0; i < tries.length; i++) {
          var left = side === 1 || px + 9 + w > W, x0 = left ? px - 9 - w : px + 9, y0 = py + tries[i] - 11;
          if (x0 < 0 || y0 < 0 || y0 + 13 > Hh) continue;
          var r = { x: x0, y: y0, w: w, h: 13 };
          if (!placed.some(function (q) { return r.x < q.x + q.w && q.x < r.x + r.w && r.y < q.y + q.h && q.y < r.y + r.h; })) {
            placed.push(r); return { x: left ? px - 9 : px + 9, y: py + tries[i], anchor: left ? 'end' : 'start' };
          }
        }
      }
      return null;
    }
    pts.forEach(function (q) {
      var onFront = front.indexOf(q) >= 0, a = s('a', { href: '#model/' + encodeURIComponent(q.m.id) });
      a.appendChild(s('title', {}, q.m.id + ': ' + q.c.score + '/' + q.c.total + ' · ' + q.m.size_gb + ' GB'));
      a.appendChild(s('circle', { cx: x(q.m.size_gb), cy: y(q.c.pct), r: 6, class: 'pt' + (onFront ? ' front' : '') }));
      var name = q.m.id.replace(/^huihui_ai\//, ''), at = onFront ? freeSpot(x(q.m.size_gb), y(q.c.pct), name) : null;
      if (at) a.appendChild(s('text', { x: at.x, y: at.y, 'text-anchor': at.anchor, class: 'lbl' }, name));
      svg.appendChild(a);
    });
    return section('Score vs memory', sel, h('div', { class: 'card', style: 'padding:12px 16px' },
      pts.length ? svg : h('p', { class: 'muted', text: 'No local model with a known size has run this bench.' }),
      h('p', { class: 'hint', text: 'Each dot is a model\'s best run; the line joins the models no smaller model beats (worth their memory). Hosted models have no size and are left out. ' + pts.length + ' models.' })));
  }

  // ---------- one model and its builds ----------
  function model(main, id) {
    return api('/api/scorecard').then(function (sc) {
      var me = sc.models.filter(function (m) { return m.id === id; })[0];
      if (!me) { put(main, header(id, 'No results for this model.')); return; }
      var cm = cellMap(sc), sibs = sc.models.filter(function (m) { return m.family === me.family; });
      var count = function (m) { return sc.cells.filter(function (c) { return c.model === m.id && c.n; }).length; };
      var others = sibs.filter(function (m) { return m.id !== id; }).sort(function (a, b) { return count(b) - count(a); });
      var base = params().get('vs') || (others.length ? others[0].id : null);
      var benches = sc.benches.filter(function (b) { return sibs.some(function (m) { return cm[m.id + '\u0000' + b.id]; }); });
      var heads = [{ t: 'Bench' }].concat(sibs.map(function (m) { return { t: m.variant || m.id, u: (m.size_gb ? m.size_gb + ' GB' : '') + (m.id === id ? ' · this one' : '') }; }));
      var rows = benches.map(function (b) {
        return h('tr', {}, h('th', { scope: 'row' }, h('span', { text: b.group + ' · ' + b.label }), h('span', { class: 'hint', style: 'display:block', text: b.what })),
          sibs.map(function (m) {
            var c = cm[m.id + '\u0000' + b.id], bc = base && m.id !== base ? cm[base + '\u0000' + b.id] : null;
            if (!c) return h('td', { class: 'n hint' }, QUEUEABLE.test(b.id) && m.installed ? h('button', { type: 'button', class: 'btn btn-sm', text: 'Queue', onclick: function () { queueBest(m.id, b.id, sc); } }) : 'not run');
            return h('td', { class: 'n' + (m.id === id ? ' me' : ''), style: c.n ? shade(c.pct) : null },
              h('button', { type: 'button', class: 'linkbtn num', text: c.n ? c.score + '/' + c.total : c.live, onclick: function () { openCell(c, sc); } }),
              bc && bc.n && c.n && bc.total === c.total && c.score !== bc.score ? h('span', { class: 'delta ' + (c.score > bc.score ? 'up' : c.score < bc.score ? 'down' : 'same'), text: ' ' + (c.score > bc.score ? '+' : '') + (c.score - bc.score) }) : null,
              c.n > 1 ? h('span', { class: 'hint', text: ' ×' + c.n }) : null, c.live ? h('span', { class: 'live ' + c.live }) : null);
          }));
      });
      var vs = sibs.length > 1 ? h('label', { class: 'row', style: 'gap:8px' }, h('span', { class: 'hint', text: 'Differences (+/−) against' }),
        h('select', { class: 'input', style: 'width:auto', onchange: function (e) { var q = params(); q.set('vs', e.target.value); setParams('model/' + encodeURIComponent(id), q); H.route(); } },
          sibs.map(function (m) { return h('option', { value: m.id, selected: m.id === base ? '' : null, text: m.id }); }))) : null;
      put(main, header(id, (sibs.length > 1 ? 'Every build of ' + me.family + ' side by side. ' : '') + (me.size_gb ? me.size_gb + ' GB · ' : '') + (me.installed ? 'installed' : me.where === 'hosted' ? 'hosted' : 'not installed now'),
          h('a', { class: 'btn', href: '#grid', text: 'All models' })),
        vs, H.table(heads, rows, 'Results of ' + me.family));
    });
  }

  // ---------- Home ----------
  function home(main) {
    return Promise.all([api('/api/bench-queue'), api('/api/now'), api('/api/scorecard')]).then(function (r) {
      var q = r[0], now = r[1], sc = r[2], jobs = q.jobs || [], m = now.machine || {};
      H.setGpu(now);
      var cur = q.running ? jobs.filter(function (j) { return j.state === 'running'; })[0] : null;
      var next = jobs.filter(function (j) { return j.state === 'pending'; });
      var slug = cur ? cur.model.toLowerCase().replace(/[^a-z0-9]+/g, '-') : '\u0000';
      var labJobs = (now.jobs || []).filter(function (j) { return j.kind !== 'Bench queue' && String(j.title).indexOf(slug) < 0; });
      var running = card([h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Running now' }), chip(cur || labJobs.length ? 'st-running' : 'st-waiting', cur || labJobs.length ? 'Running' : 'Idle')),
        cur ? [h('strong', { text: cur.model }), h('span', { text: benchLabel(sc, benchOf(cur.desc)) + ' · ' + cur.desc }),
          cur.progress ? meter(cur.progress.done, cur.progress.total || 1, 'Current job') : null,
          h('span', { class: 'hint', text: (cur.progress ? cur.progress.done + ' of ' + cur.progress.total + ' done · ' : '') + 'running for ' + dur(cur.elapsed_s) }),
          h('a', { href: '#benches-live', text: 'Queue and log' })] : null,
        labJobs.map(function (j) { return h('span', { class: 'hint', text: j.kind + ': ' + j.title }); }),
        !cur && !labJobs.length ? h('p', { class: 'muted', text: 'Nothing is running. The GPU is free.' }) : null]);
      var upnext = card([h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Up next' }), h('span', { class: 'hint', text: next.length + ' waiting' })),
        next.slice(0, 4).map(function (j) { return h('div', { class: 'row between' }, h('span', { text: j.desc }), h('span', { class: 'hint', text: j.model.split(':').pop() })); }),
        next.length > 4 ? h('span', { class: 'hint', text: '+ ' + (next.length - 4) + ' more' }) : null,
        q.left_s ? h('span', { class: 'hint', text: 'All done in about ' + dur(q.left_s) + ' (' + at(q.left_s) + ')' }) : next.length ? h('span', { class: 'hint', text: 'Time left: known once a job of each kind has finished' }) : h('p', { class: 'muted', text: 'Nothing queued.' }),
        h('a', { href: '#benches-live', text: 'Whole queue' })]);
      var machine = card([h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Machine' }), chip(m.quiet ? 'st-done' : 'st-blocked', m.quiet ? 'Quiet' : 'Busy')),
        h('div', { class: 'row between' }, h('span', { text: 'Free memory' }), h('strong', { class: 'num', text: f2(m.free_gb, 1) + ' of 32 GB' })), meter(m.free_gb || 0, 32, 'Free memory'),
        h('div', { class: 'row between' }, h('span', { text: 'Swap' }), h('span', { class: 'num', text: f2((m.swap_used_mb || 0) / 1024, 1) + ' GB' })),
        h('div', { class: 'row between' }, h('span', { text: 'Free disk' }), h('span', { class: 'num', text: (m.disk_free_gb || '—') + ' GB' })),
        h('span', { class: 'hint', text: q.running ? 'mini is paused while the bench queue runs.' : '' })]);
      var recent = card([h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Latest results' }), h('a', { href: '#grid', text: 'All results' })),
        h('ul', { class: 'recent' }, sc.recent.slice(0, 8).map(function (x) {
          return h('li', {}, h('div', { class: 'row between' }, h('span', {}, modelLink(x.model), h('span', { class: 'hint', text: ' · ' + benchLabel(sc, x.bench) })),
            h('strong', { class: 'num', text: x.score + '/' + x.total })),
            h('div', { class: 'row between' }, h('span', { class: 'hint', text: age(x.date) + ' · ' + x.date.slice(11) }), delta(x.score + '/' + x.total, x.prev)));
        }))]);
      put(main, header('Home', 'What is running, what just finished, and the machine · updates every 5 s'),
        h('div', { class: 'grid3' }, running, upnext, machine), recent);
    });
  }

  // ---------- Queue: failed and running first, scores, logs ----------
  function queue(main) {
    return api('/api/bench-queue').then(function (d) {
      var jobs = d.jobs || [], c = d.counts || {}, total = jobs.length, fin = (c.done || 0) + (c.failed || 0);
      var order = { running: 0, failed: 1, stopped: 2, pending: 3 };
      var sorted = jobs.slice().sort(function (a, b) { return (order[a.state] != null ? order[a.state] : 4) - (order[b.state] != null ? order[b.state] : 4) || a.n - b.n; });
      var openLog = H.queueLog || (H.queueLog = {});
      function act(path, word) { return function (ev) { ev.target.disabled = true; post(path, {}).then(function (r) { toast(word + (r.note ? ': ' + r.note : '')); setTimeout(H.route, 1500); }, function (e) { toast(e.message, true); H.route(); }); }; }
      function logPanel(j) {
        var pre = h('pre', { class: 'log', text: 'Loading…' });
        api('/api/bench-queue/log?n=' + j.n).then(function (l) { pre.textContent = l.text || '(empty)'; pre.scrollTop = pre.scrollHeight; }, function (e) { pre.textContent = e.message; });
        return h('div', { class: 'stack' }, pre, h('span', { class: 'hint mono', text: j.log }));
      }
      var cur = jobs.filter(function (j) { return j.state === 'running'; })[0];
      var top = card([
        h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Bench queue · ' + String(d.file || '').replace('-progress.json', '') }), chip(d.running ? 'st-running' : 'st-blocked', d.running ? 'Running' : 'Stopped')),
        meter(fin, total || 1, 'Jobs finished'),
        h('div', { class: 'row between' }, h('span', { text: 'Finished' }), h('strong', { class: 'num', text: fin + ' of ' + total + (c.failed ? ' (' + c.failed + ' failed)' : '') })),
        h('div', { class: 'row between' }, h('span', { text: 'All done' }), h('strong', { text: d.left_s ? 'in about ' + dur(d.left_s) + ' (' + at(d.left_s) + ')' : d.running ? 'known once a job of each kind has finished' : '—' })),
        cur && cur.progress ? h('div', { class: 'stack' }, h('div', { class: 'row between' }, h('strong', { text: 'Now: ' + cur.model + ' · ' + cur.desc }), h('span', { class: 'hint', text: dur(cur.elapsed_s) })),
          meter(cur.progress.done, cur.progress.total || 1, 'Current job'), h('span', { class: 'hint', text: cur.progress.done + ' of ' + cur.progress.total + ' done' })) : null,
        h('div', { class: 'row' }, d.running ? h('button', { type: 'button', class: 'btn btn-danger', text: 'Stop the queue', onclick: act('/api/bench-queue/stop', 'Stopped') })
          : h('button', { type: 'button', class: 'btn btn-primary', text: fin < total ? 'Resume (reruns failed and waiting jobs)' : 'Start again', onclick: act('/api/bench-queue/start', 'Started') })),
        h('span', { class: 'hint', text: 'One GPU job at a time; mini is paused while it runs. Stopping loses only the job in progress; resuming skips what finished and runs the failed ones again.' })]);
      var rows = sorted.map(function (j) {
        var open = !!openLog[j.n], slot = h('div');
        if (open) slot.appendChild(logPanel(j));
        var btn = h('button', { type: 'button', class: 'btn btn-sm', 'aria-expanded': open ? 'true' : 'false', text: open ? 'Hide log' : 'Log' });
        btn.onclick = function () { openLog[j.n] = !openLog[j.n]; H.route(); };
        return h('li', { class: 'qjob ' + j.state }, h('div', { class: 'row between' },
          h('div', { class: 'stack', style: 'gap:0;min-width:0' }, h('strong', { text: j.desc }), h('span', { class: 'hint', text: j.model })),
          h('div', { class: 'row' }, j.score ? h('strong', { class: 'num', text: j.score }) : null,
            j.state === 'running' && j.progress ? h('span', { class: 'num hint', text: j.progress.done + '/' + j.progress.total }) : null,
            j.ended && j.started ? h('span', { class: 'hint', text: dur(j.ended - j.started) }) : j.state === 'running' ? h('span', { class: 'hint', text: dur(j.elapsed_s) }) : null,
            chip(CH[j.state] || 'st-waiting', j.state), j.log && j.state !== 'pending' ? btn : null)), slot);
      });
      put(main, header('Queue', 'The bench queue: running and failed jobs first, then waiting, then finished with their scores. Updates every 5 s.',
          h('a', { class: 'btn', href: '#queue', text: 'Lab jobs queue' })), top, section('Jobs', null, h('ul', { class: 'qjobs' }, rows)));
    });
  }

  return { home: home, grid: grid, model: model, queue: queue };
};
