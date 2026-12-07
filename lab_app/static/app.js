/* agentbench (was the GLM lab) control app. All data comes from lab_app/server.py's /api/*; the design system is
   lab.css (documented in docs/lab-app/design-system.md). Text from the lab (answers, logs,
   titles) is always inserted as text, never as HTML.
   Main tasks get the primary navigation: Compare models, Run a benchmark, Results, Models, Add a test. Everything else
   lives under "More tools". */
(function () {
  'use strict';

  var GH = 'https://github.com/KakkoiDev/agentbench/blob/main/';
  var ICON = {
    home: 'M3 11l9-7 9 7v9h-6v-6H9v6H3z', grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
    dashboard: 'M7 4.5v15l12-7.5z', results: 'M4 5h16M4 12h16M4 19h16M9 5v14',
    models: 'M21 8l-9-5-9 5 9 5 9-5zM3 8v8l9 5 9-5V8M12 13v8',
    now: 'M3 12h4l3-8 4 16 3-8h4', leaderboard: 'M4 20V10M10 20V4M16 20v-7M2 20h20',
    experiments: 'M9 3h6M10 3v6L4 19a1 1 0 0 0 1 1.5h14A1 1 0 0 0 20 19l-6-10V3',
    benches: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z', runs: 'M4 17l6-5-6-5M12 19h8',
    research: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM21 21l-5-5',
    queue: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01', install: 'M12 3v12M7 10l5 5 5-5M4 21h16', 'benches-live': 'M4 19h16M7 16V9M12 16V5M17 16v-4', downloads: 'M12 3v12M7 10l5 5 5-5M4 21h16', arena: 'M14.5 17.5L3 6V3h3l11.5 11.5M13 19l6-6M16 16l4 4M19 21l2-2',
    settings: 'M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M14 4v4M8 10v4M16 16v4',
    compare: 'M4 20V10M10 20V4M16 20v-7M22 20H2', run: 'M7 4l12 8-12 8z', guide: 'M12 5v14M5 12h14'
  };
  // Main screens (2026-12-03): what runs, the results of every model on every bench, the queue; the rest is under More.
  var SCREENS = [['home', 'Home'], ['grid', 'Results'], ['benches-live', 'Queue'], ['compare', 'Compare two models'], ['run', 'Run a benchmark']];
  var ADVANCED = [['results', 'All runs (table)'], ['models', 'Models and disk'], ['downloads', 'Downloads'], ['arena', 'Arena'], ['guide', 'Add a test'],
                  ['phone', 'Open on phone'], ['dashboard', 'GLM engine grid'], ['queue', 'Lab jobs queue'], ['now', 'Machine status'], ['runs', 'Engine runs'],
                  ['leaderboard', 'Leaderboard'], ['experiments', 'Experiments'], ['research', 'Research'], ['settings', 'Settings']];
  var CFG = { exact: 'exact', d030: 'skip 0.3', d050: 'skip 0.5', d030t12: 'skip 0.3 · 12 threads', d040t12: 'skip 0.4 · 12 threads',
              native: 'Ollama defaults (thinking on)', 'native-long': 'Own thinking, room to finish' };
  var timer = null;

  // ---------- tiny DOM helpers ----------
  function h(tag, attrs) {
    var e = document.createElement(tag);
    for (var k in attrs || {}) {
      if (attrs[k] == null || attrs[k] === false) continue;
      if (k === 'text') e.textContent = attrs[k];
      else if (k.indexOf('on') === 0) e.addEventListener(k.slice(2), attrs[k]);
      else e.setAttribute(k, attrs[k]);
    }
    for (var i = 2; i < arguments.length; i++) add(e, arguments[i]);
    return e;
  }
  function add(e, c) {
    if (c == null || c === false) return;
    if (Array.isArray(c)) { c.forEach(function (x) { add(e, x); }); return; }
    e.appendChild(typeof c === 'string' || typeof c === 'number' ? document.createTextNode(String(c)) : c);
  }
  function put(e) { for (var i = 1; i < arguments.length; i++) add(e, arguments[i]); }
  function svgIcon(d, size) {
    var ns = 'http://www.w3.org/2000/svg', s = document.createElementNS(ns, 'svg'), p = document.createElementNS(ns, 'path');
    s.setAttribute('width', size || '18'); s.setAttribute('height', size || '18'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
    p.setAttribute('d', d); s.appendChild(p); return s;
  }
  var f2 = function (v, d) { return v == null || v === '' || isNaN(v) ? '—' : Number(v).toFixed(d == null ? 2 : d); };
  var pct = function (a, b) { return b ? Math.round(a / b * 100) : 0; };
  function dur(s) {
    if (s == null) return '—';
    var hh = Math.floor(s / 3600), mm = Math.floor(s % 3600 / 60);
    return hh ? hh + ' h ' + mm + ' min' : mm ? mm + ' min' : Math.round(s) + ' s';
  }
  function at(s) {
    var d = new Date(Date.now() + s * 1000), t = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
    var days = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5);
    return days === 0 ? t : days === 1 ? 'tomorrow ' + t : d.toLocaleDateString(undefined, { weekday: 'short' }) + ' ' + t;
  }
  function cap(w) { w = String(w || ''); return w.charAt(0).toUpperCase() + w.slice(1); }
  function chip(cls, word) { return h('span', { class: 'chip ' + cls, text: cap(word) }); }
  function verdict(v) {
    var m = { 'improves': ['v-improves', '▲ Improves'], 'no clear change': ['v-same', '= No clear change'], 'worse': ['v-worse', '▼ Worse'],
              'failed': ['v-failed', '✗ Failed'] }[v] || ['v-pending', cap(v)];
    return h('span', { class: 'verdict ' + m[0], text: m[1] });
  }
  function lossyTag() { return h('span', { class: 'tag tag-lossy', text: 'changes output' }); }
  function exactTag() { return h('span', { class: 'tag tag-exact', text: 'exact' }); }
  function ghLink(path, label) { return h('a', { href: GH + path, target: '_blank', rel: 'noopener', text: label || path }); }
  /* GET a lab API. A dropped connection (Safari: "Load failed", e.g. right after the Mac wakes) is retried once;
     an answer from the server, even an error, is not. */
  function api(path, retried) {
    return fetch(path, { cache: 'no-store' }).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || r.status); return j; });
    }, function (e) {
      if (retried) throw e;
      return new Promise(function (ok) { setTimeout(ok, 800); }).then(function () { return api(path, true); });
    });
  }
  function post(path, body) {
    return fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Lab-Action': '1' }, body: JSON.stringify(body || {}) })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || r.status); return j; }); });
  }
  // Toasts: short, announced, dismissible. Errors stay until dismissed.
  function toast(msg, bad, link) {
    var box = document.getElementById('toasts') || document.body;
    var t = h('div', { class: 'toast' + (bad ? ' bad' : ''), role: bad ? 'alert' : 'status' },
      h('span', { style: 'flex:1', text: msg }), link ? h('a', { href: link[0], text: link[1] }) : null,
      h('button', { type: 'button', 'aria-label': 'Dismiss', text: '×', onclick: function () { t.remove(); } }));
    box.appendChild(t);
    if (!bad) setTimeout(function () { t.remove(); }, 7000);
  }
  // Confirmation dialog: names exactly what will happen. Keeps focus inside; Esc or Cancel closes.
  function confirmDialog(o) {
    return new Promise(function (resolve) {
      var prev = document.activeElement;
      var scrim = h('div', { class: 'scrim' });
      function close(v) { scrim.remove(); document.removeEventListener('keydown', key); if (prev && prev.focus) prev.focus(); resolve(v); }
      function key(e) {
        if (e.key === 'Escape') close(false);
        if (e.key === 'Tab') {
          var f = dlg.querySelectorAll('button, a[href], input, select');
          if (!f.length) return;
          if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
          else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
        }
      }
      var cancel = h('button', { type: 'button', class: 'btn', onclick: function () { close(false); }, text: 'Cancel' });
      var ok = h('button', { type: 'button', class: 'btn ' + (o.danger ? 'btn-danger-solid' : 'btn-primary'), onclick: function () { close(true); }, text: o.confirm });
      var dlg = h('div', { class: 'dialog', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'dlg-t', 'aria-describedby': o.sub ? 'dlg-s' : null },
        h('div', { class: 'dialog-head' }, o.eyebrow ? h('span', { class: 'eyebrow', text: o.eyebrow }) : null, h('h2', { id: 'dlg-t', text: o.title }),
          o.sub ? h('p', { id: 'dlg-s', class: 'muted', style: 'font-size:13px', text: o.sub }) : null),
        h('div', { class: 'dialog-body' }, h('dl', { class: 'kv' }, (o.rows || []).map(function (r) { return [h('dt', { text: r[0] }), h('dd', { class: r[2] ? 'mono' : null, text: r[1] })]; })),
          o.note ? h('div', { class: o.warn ? 'notice notice-warn' : 'notice', text: o.note }) : null),
        h('div', { class: 'dialog-foot' }, cancel, ok));
      scrim.addEventListener('click', function (e) { if (e.target === scrim) close(false); });
      scrim.appendChild(dlg); document.body.appendChild(scrim); document.addEventListener('keydown', key);
      (o.danger ? cancel : ok).focus();   // a destructive dialog opens on Cancel
    });
  }
  function stopJob(j) {
    return confirmDialog({ eyebrow: 'Stop a job', title: 'Stop PID ' + j.pid + '?', danger: true, confirm: 'Stop PID ' + j.pid,
      sub: 'Only this job and the processes it started are stopped. Nothing else is touched.',
      rows: [['Job', j.kind + ' · ' + j.title], ['Process', j.command, true], ['Running for', dur(j.elapsed_s)],
             ['Holds', j.holds_lock ? '.bench.lock' : 'no lock'], ['Engine child', j.engine_pid ? 'PID ' + j.engine_pid : 'none']],
      note: j.kind === 'Quality bench' ? 'Finished answers stay saved; queue the same bench again to resume where it stopped.' :
            j.kind === 'Download' ? 'The download is resumable: start it again from Models to continue.' : 'The current run is lost; finished results stay saved.' })
      .then(function (ok) {
        if (!ok) return;
        return post('/api/stop', { pid: j.pid }).then(function (r) { toast('Stopped PID ' + r.stopped.join(', ')); route(); }, function (e) { toast(e.message, true); });
      });
  }
  function runOrQueue(kind, args, label, queueOnly) {
    return post(queueOnly ? '/api/queue/add' : '/api/run', { kind: kind, args: args }).then(function (r) {
      toast(r.started ? 'Started: ' + r.started.title + ' (PID ' + r.started.pid + ')' : (r.note ? r.note + ': ' : 'Queued: ') + (r.queued ? r.queued.title : label), false, ['#queue', 'View queue']);
      route();
    }, function (e) { toast(e.message, true); });
  }
  // Header cells: 'Text' or { t: 'Text', n: numeric, u: 'unit' }.
  function th(x) {
    var n = typeof x === 'object';
    return h('th', { class: n && x.n ? 'n' : null, scope: 'col' }, n ? x.t : x, n && x.u ? h('span', { class: 'u', text: x.u }) : null);
  }
  function table(headers, rows, caption) {
    var t = h('table', { class: 't' }, caption ? h('caption', { class: 'sr-only', text: caption }) : null);
    t.appendChild(h('thead', {}, h('tr', {}, headers.map(th))));
    var tb = h('tbody'); rows.forEach(function (r) { tb.appendChild(r); }); t.appendChild(tb);
    return h('div', { class: 'table-wrap' }, t);
  }
  function td(content, cls) { return h('td', { class: cls || null }, content); }
  function header(title, sub, extra) {
    return h('header', { class: 'head' }, h('div', { class: 'stack' }, h('h1', { text: title }), sub ? h('p', { class: 'muted', text: sub }) : null), extra || null);
  }
  function section(title, right, body) {
    return h('section', { class: 'stack' }, h('div', { class: 'sec-title' }, h('h2', { text: title }), right || null), body);
  }
  function card(children, pad) { return h('div', { class: 'card', style: 'padding:' + (pad || '16px 20px') + ';display:flex;flex-direction:column;gap:12px' }, children); }
  function meter(done, total, label) {
    return h('div', { class: 'meter', role: 'progressbar', 'aria-label': label || 'Progress', 'aria-valuemin': 0, 'aria-valuemax': total, 'aria-valuenow': done },
      h('span', { style: 'width:' + Math.min(100, pct(done, total)) + '%' }));
  }
  function empty(text, action) { return h('div', { class: 'empty' }, h('p', { text: text }), action ? h('div', { style: 'margin-top:12px' }, action) : null); }
  function errorBox(e, retry, wait) {
    var lost = e instanceof TypeError;   // fetch could not reach the server at all
    return h('div', { class: 'err', role: 'alert' },
      h('span', { text: lost ? 'Could not reach the lab server (' + (e.message || e) + '). ' : 'Could not load data: ' + (e.message || e) + '. ' }),
      h('span', { text: lost ? 'Trying again' + (wait ? ' in ' + Math.round(wait / 1000) + ' s' : '') + '. If it keeps failing, check that the lab app service is running (make lab-app-install). ' : '' }),
      retry ? h('button', { type: 'button', class: 'btn btn-sm', onclick: retry, text: 'Try again' }) : null);
  }
  // "Quality bench v1 on GLM-5.3 int4 g64: exact, d030 · terse" -> what / model / detail
  function jobParts(title) {
    var m = /^(.*?) on (.*?)(?:: (.*))?$/.exec(title || '');
    if (!m) return { what: title || '', model: '', detail: '' };
    var detail = (m[3] || '').replace(/\b(exact|d030t12|d040t12|d030|d050|native)\b/g, function (c) { return CFG[c] || c; });
    return { what: m[1].replace(/^Quality bench \S+$/, 'Quality bench').replace(/^Ram bench/, 'RAM bench'), model: m[2], detail: detail };
  }

  // ---------- nav / theme ----------
  function renderNav(active) {
    var nav = document.getElementById('nav'); nav.textContent = '';
    function link(s) { return h('a', { href: '#' + s[0], 'aria-current': s[0] === active ? 'page' : null }, svgIcon(ICON[s[0]] || ICON.benches), h('span', { text: s[1] })); }
    SCREENS.forEach(function (s) { nav.appendChild(link(s)); });
    var adv = ADVANCED.some(function (s) { return s[0] === active; });
    nav.appendChild(h('details', { class: 'advanced-nav', open: adv ? '' : null }, h('summary', { text: 'More tools' }), ADVANCED.map(link)));
  }
  function setGpu(now) {
    var c = document.getElementById('gpu-chip'), d = document.getElementById('gpu-detail');
    var gpu = (now.jobs || []).filter(function (j) { return j.gpu; });
    if (gpu.length) {
      c.className = 'chip st-running'; c.textContent = 'GPU busy';
      d.textContent = gpu[0].title + ' · PID ' + gpu[0].pid;
    } else { c.className = 'chip st-done'; c.textContent = 'GPU free'; d.textContent = (now.jobs || []).length ? now.jobs.length + ' other job(s)' : 'Nothing running'; }
  }
  (function theme() {
    var sel = document.getElementById('theme'), saved = 'auto';
    try { saved = localStorage.getItem('glm-lab-theme') || 'auto'; } catch (e) {}
    document.body.setAttribute('data-theme', saved); sel.value = saved;
    sel.addEventListener('change', function () {
      document.body.setAttribute('data-theme', sel.value);
      try { localStorage.setItem('glm-lab-theme', sel.value); } catch (e) {}
    });
  })();

  // The skip link must not change the hash (the hash is the router).
  (function skip() {
    var a = document.querySelector('.skip'); if (!a) return;
    a.addEventListener('click', function (e) { e.preventDefault(); var m = document.getElementById('main'); if (m) { m.focus(); m.scrollIntoView(); } });
  })();
  // ---------- legacy live screens (More tools) ----------
  function jobCard(j) {
    var p = j.progress, unit = p && p.unit ? ' ' + p.unit : '';
    return card([
      h('div', { class: 'row' }, chip(j.foreign ? 'st-blocked' : 'st-running', j.foreign ? 'Not from the lab' : 'Running'), h('span', { class: 'tag', text: j.kind }),
        j.holds_lock ? h('span', { class: 'hint mono', text: 'holds .bench.lock' }) : null, j.gpu ? null : h('span', { class: 'hint', text: 'no GPU' })),
      h('h3', { class: 'num', style: 'font-size:18px;line-height:24px', text: j.title }),
      h('p', { class: 'muted', style: 'font-size:13px', text: j.detail || '' }),
      p && p.items ? h('p', { class: 'num', style: 'font-size:13px', text: p.done + ' of ' + p.total + ' answers · ' + (p.eta_s ? '~' + dur(p.eta_s) + ' left, done ~' + at(p.eta_s) : 'finishing') +
        (p.per_answer_s ? ' · ' + p.per_answer_s + ' s per answer this run' : '') }) : null,
      p && p.items ? benchStrip(p) : null,
      p && p.total && !p.items ? h('div', { class: 'stack', style: 'gap:6px' }, meter(p.done, p.total),
        h('div', { class: 'num hint row between' }, h('span', { text: f2(p.done, unit ? 1 : 0) + ' of ' + p.total + unit + ' · ' + pct(p.done, p.total) + '%' }),
          h('span', { text: unit ? 'downloaded so far' : 'finished answers are saved as they complete' }))) : null,
      h('div', { class: 'well', style: 'padding:8px 10px;display:flex;flex-direction:column;gap:2px' },
        h('span', { class: 'num', style: 'font-size:13px;font-weight:600', text: 'PID ' + j.pid + (j.engine_pid ? ' · engine PID ' + j.engine_pid : '') + ' · running ' + dur(j.elapsed_s) }),
        h('span', { class: 'mono muted', style: 'overflow-wrap:anywhere', text: j.command })),
      j.stoppable ? h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn btn-danger', onclick: function () { stopJob(j); }, text: 'Stop PID ' + j.pid + '…' }))
        : h('p', { class: 'hint', text: 'Not started by the lab (e.g. your own Colibri session): the app never stops it. Stop it yourself if needed.' })
    ]);
  }

  // ---------- big model downloads (results/downloads.sh, one after another; resumable) ----------
  function gbs(b) { return b == null ? '—' : (b / 1e9).toFixed(b >= 1e10 ? 1 : 2) + ' GB'; }
  function screenDownloads(main) {
    return api('/api/heavy-downloads').then(function (d) {
      var CHIP = { done: 'st-done', downloading: 'st-running', queued: 'st-waiting', 'queued, paused': 'st-blocked', paused: 'st-blocked', failed: 'st-failed', 'not queued': 'st-waiting' };
      function act(path, body, word) {
        return function (ev) {
          if (ev && ev.target) ev.target.disabled = true;
          post(path, body || {}).then(function (r) { if (word) toast(word + (r.note ? ': ' + r.note : '')); setTimeout(route, word ? 1200 : 0); },
                                     function (e) { toast(e.message, true); route(); });
        };
      }
      var q = d.queue.slice();
      function setQ(list, par) { return act('/api/heavy-downloads/queue', { ids: list, parallel: par == null ? d.parallel : par }); }
      var notDone = d.items.filter(function (i) { return i.state !== 'done'; }).map(function (i) { return i.id; });
      var par = h('select', { 'aria-label': 'Downloads at once', onchange: function (e) { setQ(q, +e.target.value)(); } },
        d.items.map(function (_, k) { return h('option', { value: k + 1, selected: d.parallel === k + 1 ? '' : null, text: k + 1 === d.items.length ? 'All at once (' + (k + 1) + ')' : (k + 1) + ' at a time' }); }));
      var top = card([
        h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Download queue' }),
          chip(d.running ? 'st-running' : 'st-blocked', d.running ? 'Downloading' : 'Paused')),
        h('div', { class: 'row between' }, h('label', { text: 'How many at once' }), par),
        h('div', { class: 'row between' }, h('span', { text: 'Speed' }), h('strong', { class: 'num', text: d.speed ? (d.speed / 1e6).toFixed(1) + ' MB/s' : '—' })),
        h('div', { class: 'row between' }, h('span', { text: 'Left in the queue' }), h('strong', { class: 'num', text: gbs(d.left_bytes) })),
        h('div', { class: 'row between' }, h('span', { text: 'Queue done' }), h('strong', { text: d.eta_s ? 'in ' + dur(d.eta_s) + ' (' + at(d.eta_s) + ')' : d.running ? 'measuring…' : '—' })),
        h('div', { class: 'row between' }, h('span', { text: 'Free disk' }), h('strong', { class: 'num', text: gbs(d.free_bytes) })),
        h('div', { class: 'row' },
          d.running ? h('button', { type: 'button', class: 'btn btn-danger', text: 'Pause downloads', onclick: act('/api/heavy-downloads/pause', {}, 'Paused') })
                    : h('button', { type: 'button', class: 'btn btn-primary', text: 'Start downloads', disabled: q.length ? null : '', onclick: act('/api/heavy-downloads/start', {}, 'Started') }),
          notDone.some(function (i) { return q.indexOf(i) < 0; }) ? h('button', { type: 'button', class: 'btn', text: 'Queue all', onclick: setQ(q.concat(notDone.filter(function (i) { return q.indexOf(i) < 0; }))) }) : null,
          q.length ? h('button', { type: 'button', class: 'btn', text: 'Clear queue', onclick: setQ([]) }) : null),
        h('span', { class: 'hint', text: 'Downloads run in queue order, as many at once as you choose; the connection is shared between them. Pausing keeps the partial files; Start picks up where they stopped.' })
      ]);
      var cards = d.items.map(function (i) {
        var pos = q.indexOf(i.id), inQ = pos >= 0;
        function move(dir) { var l = q.slice(), k = pos + dir; l.splice(pos, 1); l.splice(k, 0, i.id); return setQ(l); }
        return card([
          h('div', { class: 'row between' }, h('h2', { text: (inQ ? (pos + 1) + '. ' : '') + i.name }), chip(CHIP[i.state] || 'st-waiting', i.state)),
          h('p', { class: 'muted', text: i.why }),
          meter(i.bytes, i.expected || 1, i.name),
          h('div', { class: 'row between' }, h('strong', { class: 'num', text: gbs(i.bytes) + ' of ' + gbs(i.expected) }),
            h('span', { class: 'hint', text: i.expected ? Math.floor(100 * i.bytes / i.expected) + '%' : '' })),
          i.state === 'downloading' ? h('div', { class: 'row between' }, h('span', { text: (i.speed ? (i.speed / 1e6).toFixed(1) + ' MB/s' : 'measuring…') }),
            h('span', { text: i.eta_s ? 'done in ' + dur(i.eta_s) + ' (' + at(i.eta_s) + ')' : '' })) : null,
          i.failed ? h('p', { class: 'muted', text: 'Gave up: ' + i.failed + ' Queue it again to retry.' }) : null,
          i.state === 'done' ? null : h('div', { class: 'row' },
            inQ ? h('button', { type: 'button', class: 'btn btn-sm', text: 'Remove from queue', onclick: setQ(q.filter(function (x) { return x !== i.id; })) })
                : h('button', { type: 'button', class: 'btn btn-sm btn-primary', text: 'Add to queue', onclick: setQ(q.concat([i.id])) }),
            inQ && pos > 0 ? h('button', { type: 'button', class: 'icon-btn', 'aria-label': 'Move up', text: '↑', onclick: move(-1) }) : null,
            inQ && pos < q.length - 1 ? h('button', { type: 'button', class: 'icon-btn', 'aria-label': 'Move down', text: '↓', onclick: move(1) }) : null),
          h('span', { class: 'hint', text: 'For ' + i.engine + ' · ' + i.repo + (i.files ? ' · ' + i.files.join(', ') : '') + ' → ' + i.dir })
        ]);
      });
      put(main, header('Downloads', 'The big models for our experiments. Queue the ones you want, in order, and choose how many download at once.'),
          top, section('Models', null, h('div', { class: 'stack' }, cards)));
    });
  }
  // ---------- the bench queue (results/resume_queue.py): every Ollama model, smallest first ----------
  function screenBenchQueue(main) {
    // 2026-12-07: the GPU bench queue (agentbench smoke/start/stop, results/queue.json), startable after a restart
    var gpuCard = h('div', {});
    api('/api/gpu-queue').then(function (g) {
      function go(path, word) {
        return function (ev) { ev.target.disabled = true; post(path, {}).then(function (r) { toast(word + (r.note ? ': ' + r.note : '')); setTimeout(route, 2500); }, function (e) { toast(e.message, true); ev.target.disabled = false; }); };
      }
      var rows = g.entries.map(function (e) {
        // held: queued to run later (e.g. after tuning); Release puts it in line
        return h('div', { class: 'row between' }, h('span', { text: '#' + e.id + ' ' + e.what + ' ' + e.models }),
          e.state === 'held' ? h('div', { class: 'row' }, chip('st-blocked', 'held'),
            h('button', { type: 'button', class: 'btn', text: 'Release', onclick: function (ev) { ev.target.disabled = true; post('/api/gpu-queue/release', { id: e.id }).then(function (r) { toast('Released' + (r.note ? ': ' + r.note : '')); setTimeout(route, 2500); }, function (er) { toast(er.message, true); ev.target.disabled = false; }); } }))
            : chip(e.state === 'running' ? 'st-running' : 'st-waiting', e.state));
      });
      var recent = g.recent.slice(-4).map(function (e) {
        return h('div', { class: 'row between' }, h('span', { class: 'hint', text: '#' + e.id + ' ' + e.what + ' ' + e.models }), chip(e.state === 'done' ? 'st-done' : 'st-failed', e.state));
      });
      put(gpuCard, card([
        h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'GPU bench queue (agentbench)' }), chip(g.running ? 'st-running' : 'st-blocked', g.running ? 'Running' : 'Stopped')),
        rows.length ? h('div', { class: 'stack' }, rows) : h('span', { class: 'hint', text: 'Nothing waiting.' }),
        recent.length ? h('details', { class: 'x' }, h('summary', {}, h('span', { text: 'Recently finished' })), h('div', { class: 'stack', style: 'padding:8px 0' }, recent)) : null,
        h('div', { class: 'row' }, g.running ? h('button', { type: 'button', class: 'btn btn-danger', text: 'Stop (safely; the running job waits again)', onclick: go('/api/gpu-queue/stop', 'Stopped') })
          : h('button', { type: 'button', class: 'btn btn-primary', disabled: g.entries.some(function (e) { return e.state === 'waiting'; }) ? null : '', text: 'Start the queue', onclick: go('/api/gpu-queue/start', 'Started') })),
        h('span', { class: 'hint', text: 'The same as agentbench start / stop. After a restart of the Mac, press Start: a job that was cut off runs again, finished work is not redone.' })
      ]));
    }, function () {});
    return api('/api/bench-queue').then(function (d) {
      var CH = { done: 'st-done', 'done (earlier)': 'st-done', running: 'st-running', pending: 'st-waiting', failed: 'st-failed', stopped: 'st-blocked' };
      function act(path, word) {
        return function (ev) { ev.target.disabled = true; post(path, {}).then(function (r) { toast(word + (r.note ? ': ' + r.note : '')); setTimeout(route, 1500); }, function (e) { toast(e.message, true); route(); }); };
      }
      var jobs = d.jobs || [], c = d.counts || {}, cur = jobs.filter(function (j) { return j.state === 'running'; })[0];
      var total = jobs.length, fin = (c.done || 0) + (c.failed || 0);
      var top = card([
        h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Bench queue' }), chip(d.running ? 'st-running' : 'st-blocked', d.running ? 'Running' : 'Stopped')),
        meter(fin, total || 1, 'Jobs finished'),
        h('div', { class: 'row between' }, h('span', { text: 'Jobs finished' }), h('strong', { class: 'num', text: fin + ' of ' + total + (c.failed ? ' (' + c.failed + ' failed)' : '') })),
        h('div', { class: 'row between' }, h('span', { text: 'All done' }), h('strong', { text: d.left_s ? 'in about ' + dur(d.left_s) + ' (' + at(d.left_s) + ')' : d.running ? 'estimate after the first jobs' : '—' })),
        cur ? h('div', { class: 'stack' },
          h('div', { class: 'row between' }, h('strong', { text: 'Now: ' + cur.model + ' · ' + cur.desc }), h('span', { class: 'hint', text: dur(cur.elapsed_s) })),
          cur.progress ? meter(cur.progress.done, cur.progress.total || 1, 'Current job') : null,
          cur.progress ? h('span', { class: 'hint', text: cur.progress.done + ' of ' + cur.progress.total + (cur.kind === 'coding' ? ' tasks' : cur.kind === 'speed' ? ' measurements' : ' cases') + (cur.progress.last ? ' · ' + cur.progress.last : '') }) : null) : null,
        h('div', { class: 'row' }, d.running ? h('button', { type: 'button', class: 'btn btn-danger', text: 'Stop the queue', onclick: act('/api/bench-queue/stop', 'Stopped') })
                                             : h('button', { type: 'button', class: 'btn btn-primary', text: jobs.length && fin + (c['done (earlier)'] || 0) < total ? 'Resume the queue' : 'Start the queue', onclick: act('/api/bench-queue/start', 'Started') })),
        h('span', { class: 'hint', text: 'Every Ollama model, smallest first: speed mode, then family jobs, hard jobs, assistant tests and hard coding on harness v3.2. One GPU job at a time; mini is paused while it runs. Stopping loses only the job in progress; Resume skips what finished.' })
      ]);
      var byModel = [], seen = {};
      jobs.forEach(function (j) { if (!seen[j.model]) { seen[j.model] = { model: j.model, jobs: [] }; byModel.push(seen[j.model]); } seen[j.model].jobs.push(j); });
      var groups = byModel.map(function (g) {
        var done = g.jobs.filter(function (j) { return /^done/.test(j.state); }).length;
        return h('details', { class: 'x', open: g.jobs.some(function (j) { return j.state === 'running'; }) ? '' : null },
          h('summary', {}, h('span', { text: g.model + ' — ' + done + ' of ' + g.jobs.length + ' done' })),
          h('div', { class: 'stack', style: 'padding:8px 0' }, g.jobs.map(function (j) {
            return h('div', { class: 'row between' }, h('span', { text: j.desc }),
              h('span', { class: 'row' }, j.ended && j.started ? h('span', { class: 'hint', text: dur(j.ended - j.started) }) : null, chip(CH[j.state] || 'st-waiting', j.state)));
          })));
      });
      put(main, header('Benches', 'Progress of the bench queue for every Ollama model, smallest model first.'), gpuCard, top, section('By model, in order', null, h('div', { class: 'stack' }, groups)));
    });
  }
  function screenNow(main) {
    return api('/api/now').then(function (d) {
      setGpu(d);
      var m = d.machine;
      var jobs = d.jobs.length ? d.jobs.map(jobCard) : [card([h('div', { class: 'row' }, chip('st-waiting', 'Idle'), h('span', { class: 'hint', text: 'GPU free · nothing running' })),
        h('p', { class: 'muted', text: 'Nothing is running. Ready planned experiments are listed below.' })])];
      var health = card([
        h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Machine health' }), chip(m.quiet ? 'st-done' : 'st-blocked', m.quiet ? 'Quiet' : 'Busy · not quiet')),
        h('div', { class: 'row between' }, h('span', { text: 'Free RAM' }), h('strong', { class: 'num' }, f2(m.free_gb, 1) + ' ', h('span', { class: 'unit', text: 'of 32 GB' }))),
        meter(m.free_gb, 32),
        h('span', { class: 'hint', text: 'Quiet needs ≥ ' + m.quiet_threshold_gb + ' GB free; runs now are recorded as ' + (m.quiet ? 'quiet.' : 'busy.') }),
        h('dl', { class: 'kv2' }, [['Swap used', f2(m.swap_used_mb / 1024, 1) + ' GB'], ['Free disk', m.disk_free_gb + ' GB'], ['Load', m.load_avg.join(' · ')], ['Processes', m.process_count]]
          .map(function (x) { return h('div', {}, h('dt', { text: x[0] }), h('dd', { text: x[1] })); })),
        h('div', { class: 'stack', style: 'gap:4px' }, h('span', { class: 'hint', text: 'Largest apps by memory' }),
          m.top_apps.map(function (a) { return h('div', { class: 'row between', style: 'font-size:13px' }, h('span', { text: a.name }), h('span', { class: 'num', text: f2(a.rss_gb, 2) + ' GB' })); }))
      ]);
      var sb = d.scoreboard, target = sb.target_tok_s || 5;
      var score = card([h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Scoreboard · target ' + target + ' tok/s' }), h('a', { href: '#leaderboard', text: 'Leaderboard' })),
        [['best_exact', 'Best exact', false], ['everyday', 'Everyday setting', true], ['best_usable_lossy', 'Best usable lossy', true]].map(function (k) {
          var x = sb[k[0]]; if (!x) return null;
          return h('div', { class: 'score stack', style: 'gap:4px' },
            h('div', { class: 'row between' }, h('div', { class: 'row' }, h('strong', { text: k[1] }), k[2] ? lossyTag() : exactTag()),
              h('span', { class: 'num' }, f2(x.tok_s) + ' ', h('span', { class: 'unit', text: 'tok/s' }), h('span', { class: 'muted', text: ' · ' + x.pct_of_target + '% of target' }))),
            h('div', { class: 'track', 'aria-hidden': 'true' }, h('span', { class: k[2] ? 'hatch' : null, style: 'width:' + Math.min(100, x.pct_of_target) + '%' })),
            h('span', { class: 'hint', text: x.title + ' · run ' + x.runs.join(', ') + ' · single run' }));
        })]);
      var planned = card([h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Planned experiments' }), h('a', { href: '#experiments', text: 'Experiments' })),
        d.planned.length ? d.planned.map(function (p) {
          return h('div', { class: 'row between', style: 'border-top:1px solid var(--line);padding-top:6px' },
            h('div', { class: 'stack', style: 'gap:0;min-width:0;flex:1' }, h('span', { text: p.title }), p.why ? h('span', { class: 'hint', text: p.why }) : null),
            h('div', { class: 'row' }, chip(p.ready ? 'st-done' : 'st-blocked', p.ready ? 'Ready' : 'Blocked'),
              p.ready ? h('button', { type: 'button', class: 'btn btn-sm', onclick: function () { runOrQueue('planned', { id: p.id }, p.title, true); }, text: 'Queue' }) : null));
        }) : h('p', { class: 'muted', text: 'No planned experiments.' }),
        h('p', { class: 'hint', text: 'Queued jobs start one at a time when the GPU is free.' })]);
      var queueCard = timelineCard(d.timeline, true);
      var recent = card([h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Recent results' }), h('a', { href: '#experiments', text: 'All experiments' })),
        d.recent.map(function (r) {
          return h('div', { class: 'row between', style: 'border-top:1px solid var(--line);padding-top:6px;flex-wrap:nowrap' },
            h('div', { class: 'row', style: 'min-width:0' }, verdict(r.verdict), h('span', { text: r.title }), r.lossy ? lossyTag() : null),
            h('span', { class: 'num', style: 'white-space:nowrap', text: f2(r.ref_tok_s) + ' → ' + f2(r.tok_s) + ' tok/s' }));
        })]);
      put(main, header('Now', 'What the Mac is doing, what we learned, what is planned · ' + d.time + ' · updates every 5 s'),
        h('div', { class: 'grid2' }, h('section', { class: 'stack', 'aria-label': 'Now running' }, h('h2', { class: 'eyebrow', text: 'Now running · one GPU job at a time' }), jobs), health),
        h('div', { class: 'grid2' }, score, queueCard), h('div', { class: 'grid2' }, planned, recent));
    });
  }

  function benchStrip(p) {
    var strip = h('div', { role: 'img', 'aria-label': p.done + ' of ' + p.total + ' answers done', style: 'display:flex;flex-wrap:wrap;gap:3px' });
    p.items.forEach(function (i) {
      var st = i.status === 'done' ? (i.correct === false ? 'background:var(--bad)' : 'background:var(--fg)')
        : i.status === 'running' ? 'background:repeating-linear-gradient(135deg,var(--fg) 0 1.5px,var(--bg) 1.5px 4px);box-shadow:inset 0 0 0 1px var(--fg)'
        : 'box-shadow:inset 0 0 0 1px var(--fg-2)';
      strip.appendChild(h('span', { title: i.prompt + ' · ' + i.style + ' · ' + (CFG[i.config] || i.config) + ' · ' + i.status +
        (i.answer_s ? ' · ' + Math.round(i.answer_s) + ' s' : '') + (i.correct === false ? ' · incorrect (auto)' : i.correct ? ' · correct' : ''), style: 'width:12px;height:12px;' + st }));
    });
    var next = p.items.filter(function (i) { return i.status !== 'done'; }).slice(0, 5);
    return h('div', { class: 'stack', style: 'gap:6px' }, strip,
      h('span', { class: 'hint', text: '■ done · ▨ running · □ waiting · red = graded incorrect (auto). Hover a square for details.' }),
      next.length ? h('div', { class: 'stack', style: 'gap:2px' }, h('span', { class: 'hint', text: 'Running and next:' }),
        h('ol', { style: 'margin:0;padding-left:18px;font-size:13px' }, next.map(function (i) {
          return h('li', { style: i.status === 'running' ? 'font-weight:600' : null, text: i.prompt + ' · ' + i.style + ' · ' + (CFG[i.config] || i.config) + (i.status === 'running' ? ' (running now)' : '') });
        }))) : null);
  }
  function timelineCard(tl, compact) {
    var rows = [];
    if (tl.current) rows.push(h('li', { class: 'row between', style: 'flex-wrap:nowrap' }, h('span', {}, h('strong', { text: 'Now: ' }), tl.current.title + ' · PID ' + tl.current.pid),
      h('span', { class: 'num hint', style: 'white-space:nowrap', text: tl.current.eta_s != null ? 'done in ~' + dur(tl.current.eta_s) + ' (' + at(tl.current.eta_s) + ')' : 'ETA unknown' })));
    tl.queue.slice(0, compact ? 5 : 100).forEach(function (q, k) {
      rows.push(h('li', { class: 'row between', style: 'flex-wrap:nowrap' }, h('span', {}, h('span', { class: 'num muted', text: (k + 1) + '. ' }), q.title + (q.only_when_quiet ? ' · when quiet' : '')),
        h('span', { class: 'num hint', style: 'white-space:nowrap', text: '~' + dur(q.est_s) + (q.starts_in_s != null ? ' · starts ~' + at(q.starts_in_s) : '') })));
    });
    var ready = tl.ready_not_queued || [];
    return card([h('div', { class: 'row between' }, h('h2', { class: 'eyebrow', text: 'Up next · timeline' }), h('span', { class: 'row', style: 'gap:12px' }, h('a', { href: '#run', text: 'Start benches' }), h('a', { href: '#queue', text: 'Queue · ' + tl.queue.length + ' waiting' + (tl.paused ? ' · paused' : '') }))),
      rows.length ? h('ol', { class: 'stack', style: 'margin:0;padding:0;list-style:none;gap:6px;font-size:13px' }, rows) : h('p', { class: 'muted', text: 'Nothing running and nothing queued.' }),
      tl.queue.length ? h('span', { class: 'hint', text: tl.total_s != null ? 'Everything queued done ~' + at(tl.total_s) + ' (estimates from past answer and run times).' : 'Times appear once the current job reports progress.' })
        : h('span', { class: 'hint', text: 'Nothing queued after the current job.' }),
      ready.length ? h('div', { class: 'stack', style: 'gap:6px;border-top:1px solid var(--line);padding-top:8px' },
        h('span', { class: 'hint', text: ready.length + ' ready planned experiment' + (ready.length > 1 ? 's are' : ' is') + ' not queued: ' + ready.map(function (r) { return r.title; }).join(' · ') }),
        h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn btn-sm', text: 'Queue all ready (' + ready.length + ')', onclick: function (e) {
          e.target.disabled = true;
          ready.reduce(function (pr, r) { return pr.then(function () { return post('/api/queue/add', { kind: 'planned', args: { id: r.id } }); }); }, Promise.resolve())
            .then(function () { toast('Queued ' + ready.length + ' planned experiments; they start after the current job.'); route(); }, function (er) { toast(er.message, true); route(); });
        } }))) : null]);
  }

  function covCell(c, onRun) {
    var map = { done: ['st-done', 'Done'], running: ['st-running', 'Running'], missing: ['st-missing', 'Missing'], failed: ['st-failed', 'Failed'], queued: ['st-queued', 'Queued'] }[c.status];
    return h('div', { class: 'cov' + (c.status === 'missing' ? ' missing' : '') }, h('span', { class: 'chip ' + map[0], style: 'align-self:flex-start', text: map[1] }), h('span', { class: 'hint num', text: c.detail || '' }),
      onRun ? h('button', { type: 'button', class: 'btn btn-sm', style: 'align-self:flex-start', onclick: onRun, text: c.status === 'done' ? 'Queue again' : 'Queue' }) : null);
  }
  // Queue job args for one standard bench on one model (defaults match how each bench is usually run).
  function benchJob(bench, m, opts) {
    opts = opts || {};
    if (bench === 'quality') return { kind: 'bench', args: { name: opts.name || (m.owner_model ? 'v1' : m.id), configs: opts.configs || ['exact', 'd030t12'], styles: opts.styles || ['terse'], model: m.id } };
    if (bench === 'quiet') return { kind: 'quiet', args: { flags: ['skip-original'] }, only_when_quiet: true };
    return { kind: 'suite', args: { bench: bench, model: m.id }, only_when_quiet: bench === 'ram' };
  }
  function queueBench(bench, m, opts, now) {
    var j = benchJob(bench, m, opts);
    return post(now ? '/api/run' : '/api/queue/add', { kind: j.kind, args: j.args, only_when_quiet: !now && j.only_when_quiet })
      .then(function (r) { toast(r.started ? 'Started: ' + r.started.title + ' (PID ' + r.started.pid + ')' : (r.note ? r.note + ': ' : 'Queued: ') + r.queued.title + (r.queued.only_when_quiet ? ' (when quiet)' : '')); route(); },
            function (e) { toast(e.message, true); });
  }


  // ---------- sortable data table ----------
  // cols: [{ t, u, n, key, cell(row) -> node|string, best: 'max'|'min', sortable }]; rows: plain objects.
  // o.freeze: keep the first column (the row's name) visible while the table scrolls sideways.
  // o.onSort(key, dir): called when a header changes the order, so a "Sort by" control can follow.
  function dataTable(o) {
    var wrap = h('div', { class: 'table-wrap' + (o.freeze ? ' freeze' : '') });
    var st = { key: o.sortKey || null, dir: o.dir || 'desc' };
    function val(r, c) { var v = typeof c.key === 'function' ? c.key(r) : r[c.key]; return v == null || v === '' || (typeof v === 'number' && isNaN(v)) ? null : v; }
    function draw() {
      var rows = o.rows.slice();
      var col = o.cols.filter(function (c) { return c.id === st.key; })[0];
      if (col) rows.sort(function (a, b) {
        var x = val(a, col), y = val(b, col);
        if (x == null) return 1; if (y == null) return -1;
        var d = typeof x === 'number' ? x - y : String(x).localeCompare(String(y));
        return st.dir === 'asc' ? d : -d;
      });
      var best = {};
      o.cols.forEach(function (c) {
        if (!c.best) return;
        var vs = rows.map(function (r) { return val(r, c); }).filter(function (v) { return typeof v === 'number'; });
        if (vs.length > 1) best[c.id] = c.best === 'max' ? Math.max.apply(null, vs) : Math.min.apply(null, vs);
      });
      var t = h('table', { class: 't' }, o.caption ? h('caption', { class: 'sr-only', text: o.caption }) : null);
      t.appendChild(h('thead', {}, h('tr', {}, o.cols.map(function (c) {
        var label = [c.t, c.u ? h('span', { class: 'u', text: c.u }) : null];
        if (!c.id || c.sortable === false) return h('th', { scope: 'col', class: c.n ? 'n' : null }, label);
        var sorted = st.key === c.id;
        return h('th', { scope: 'col', class: (c.n ? 'n ' : '') + 'sort-th', style: c.help ? 'position:relative' : null, 'aria-sort': sorted ? (st.dir === 'asc' ? 'ascending' : 'descending') : null },
          h('button', { type: 'button', class: 'sort', onclick: function () {
            if (st.key === c.id) st.dir = st.dir === 'asc' ? 'desc' : 'asc'; else { st.key = c.id; st.dir = c.n ? (c.best === 'min' ? 'asc' : 'desc') : 'asc'; }
            draw(); if (o.onSort) o.onSort(st.key, st.dir);
            var b = wrap.querySelector('th[aria-sort] .sort'); if (b) b.focus({ preventScroll: true }); reveal();
          } }, h('span', {}, label)), c.help ? helpBubble('What is ' + c.t.toLowerCase() + '?', c.help) : null);
      }))));
      var tb = h('tbody');
      if (!rows.length) tb.appendChild(h('tr', {}, h('td', { colspan: o.cols.length }, h('span', { class: 'muted', text: o.emptyText || 'No rows match these filters.' }))));
      rows.forEach(function (r) {
        tb.appendChild(h('tr', { class: o.rowClass ? o.rowClass(r) : null }, o.cols.map(function (c) {
          var isBest = c.id in best && val(r, c) === best[c.id];
          return h('td', { class: [c.n ? 'n' : '', c.wrap ? 'wrap' : '', isBest ? 'best' : ''].join(' ').trim() || null, title: isBest ? 'Best value in this table' : null },
            c.cell ? c.cell(r) : (val(r, c) == null ? '—' : String(val(r, c))), isBest ? h('span', { class: 'sr-only', text: ' (best)' }) : null);
        })));
      });
      t.appendChild(tb);
      wrap.textContent = ''; wrap.appendChild(t);
    }
    // The column the rows are ordered by must be on screen, also when the table is wider than the page.
    function reveal() {
      var th = wrap.querySelector('th[aria-sort]'); if (!th || wrap.scrollWidth <= wrap.clientWidth) return;
      var first = o.freeze ? wrap.querySelector('th').offsetWidth : 0;
      if (th.offsetLeft < wrap.scrollLeft + first || th.offsetLeft + th.offsetWidth > wrap.scrollLeft + wrap.clientWidth)
        wrap.scrollLeft = Math.max(0, th.offsetLeft - first - 8);
    }
    draw();
    requestAnimationFrame(reveal);
    return wrap;
  }
  function selectField(id, label, options, value, onchange) {
    var sel = h('select', { class: 'input', id: id, onchange: function () { onchange(sel.value); } },
      options.map(function (x) { return h('option', { value: x[0], selected: x[0] === value ? '' : null, text: x[1] }); }));
    return h('div', { class: 'field' }, h('label', { for: id, text: label }), sel);
  }
  function uniq(list) { return list.filter(function (v, i, x) { return v != null && x.indexOf(v) === i; }); }
  function envText(env) { var k = Object.keys(env || {}); return k.length ? k.map(function (x) { return x + '=' + (typeof env[x] === 'object' ? JSON.stringify(env[x]) : env[x]); }).join(' ') : 'none'; }

  // ---------- results ----------
  var resultsState = { model: 'all', style: 'all', kind: 'all', speedOk: true, speedQ: '', qualityOrder: 'quality', speedOrder: 'saved',
                       qSort: { key: 'pct', dir: 'desc' }, sSort: { key: 'i', dir: 'desc' } };
  // "Sort by" presets <-> table header order. A header click that matches no preset shows "Column header".
  var ORDER_PRESETS = { quality: ['pct', 'desc'], fastest: ['tok_s', 'desc'], slowest: ['tok_s', 'asc'], saved: ['i', 'desc'] };
  function presetFor(sort) {
    for (var k in ORDER_PRESETS) if (ORDER_PRESETS[k][0] === sort.key && ORDER_PRESETS[k][1] === sort.dir) return k;
    return 'custom';
  }
  function orderField(id, presets, sort, redraw) {
    var opts = presets.concat([['custom', 'Column header (click a header)']]);
    var f = selectField(id, 'Sort by', opts, presetFor(sort), function (v) {
      if (v === 'custom') return; sort.key = ORDER_PRESETS[v][0]; sort.dir = ORDER_PRESETS[v][1]; redraw();
    });
    f.querySelector('option[value="custom"]').disabled = true;
    f.sync = function () { f.querySelector('select').value = presetFor(sort); };
    return f;
  }
  function screenResults(main, tab) {
    tab = tab === 'parallel' || tab === 'speed' || tab === 'coverage' || tab === 'agentic' ? tab : 'quality';
    return Promise.all([api('/api/benches'), api('/api/runs'), api('/api/models'), api('/api/concurrency'), api('/api/agentic-runs')]).then(function (res) {
      var d = res[0], runs = res[1].runs, models = res[2].models;
      var benchModel = {};
      models.forEach(function (m) { benchModel[m.id] = m.name; (m.bench_names || []).forEach(function (n) { benchModel[n] = m.name; }); });
      function modelOf(r) {
        if (benchModel[r.name]) return benchModel[r.name];
        if (r.settings && r.settings.ollama_model) return 'Ollama ' + r.settings.ollama_model;
        return r.name;
      }
      var quality = [];
      d.results.forEach(function (r) {
        r.summary.forEach(function (s) {
          quality.push({ model: modelOf(r), bench: r.name, style: s.style, config: s.config, lossy: s.config !== 'exact' && s.config !== 'native',
            correct: s.correct, graded: s.graded, pctCorrect: s.graded ? s.correct / s.graded * 100 : null, same: s.same_as_exact, ok: s.ok,
            answer_s: s.answer_s, prefill_s: s.prefill_s, tokens: s.output_tokens, tok_s: s.decode_tok_s, runs: s.runs });
        });
      });
      var tabs = h('nav', { class: 'tabs', 'aria-label': 'Result views' }, [['quality', 'Answer quality', quality.length], ['agentic', 'Agentic coding', res[4].runs.length], ['speed', 'Speed runs', runs.length], ['coverage', 'Coverage', d.models.length], ['parallel', 'Parallel requests', (res[3].campaigns || []).length]].map(function (t) {
        return h('a', { class: 'tab', href: '#results' + (t[0] === 'quality' ? '' : '/' + t[0]), 'aria-current': t[0] === tab ? 'page' : null }, t[1], h('span', { class: 'count', text: t[2] }));
      }));
      var body = tab === 'agentic' ? agenticView(res[4].runs) : tab === 'parallel' ? concurrencyView(res[3].campaigns || []) : tab === 'quality' ? qualityView(quality, d) : tab === 'speed' ? speedView(runs) : coverageView(d);
      put(main, header('Results', 'Measured values from saved benchmark runs. Every number is a single run on this Mac unless marked otherwise.',
        h('div', { class: 'row' }, h('a', { class: 'btn', href: '#compare', text: 'Compare models' }), h('a', { class: 'btn', href: '#run', text: 'Run a benchmark' }))), tabs, body);
    });
  }

  function concurrencyView(campaigns) {
    var box = h('div', { class: 'stack' }, h('p', { class: 'hint', text: 'One model, multiple clients. Total tokens/s includes all requests and waiting; per-request rate includes latency. Decode speed comes separately from server telemetry. Overlapping output streams are evidence of overlap, not proof of GPU batching. Memory sums the server process tree.' }));
    if (!campaigns.length) box.appendChild(h('p', { text: 'No parallel-request tests yet. Select Parallel capability + stress in the Status and bench grid.' }));
    campaigns.forEach(function (c) {
      if (c.parallel) {
        var p = c.parallel, rows = (p.capability ? [p.capability] : []).concat(p.stress || []);
        box.appendChild(card([h('h2', { text: c.model + ' · ' + p.status.replace(/_/g, ' ') + ' · ' + (p.phase || 'finished') }),
          h('p', { text: p.status === 'not_supported' ? 'Parallel generation not supported in this tested setup. Stress test skipped.' : p.status === 'error' ? 'Test error: ' + p.error : 'Direct answers · shared model · up to ' + p.parallel_slots + ' clients. First row is the capability check.' }),
          h('p', { class: 'hint', text: p.stress_stop || 'Short smoke/stress workload; no correctness score or guarantee for long conversations. Memory is server-reported allocation.' }),
          h('div', { class: 'table-scroll' }, h('table', { class: 'table' },
            h('thead', {}, h('tr', {}, ['Clients', 'Context limit', 'Interleaved streams', 'Total tokens/s', 'Allocation GB'].map(function (x) { return h('th', { text: x }); }))),
            h('tbody', {}, rows.map(function (x) { return h('tr', {}, [x.clients, x.context_limit, x.overlapping_streams, f2(x.total_tok_s, 2), x.server_reported_bytes ? f2(x.server_reported_bytes / 1e9, 2) : 'Unavailable'].map(function (v) { return h('td', { text: String(v) }); })); }))))]));
        return;
      }
      var rows = c.summary ? c.summary.by_level : [], table = h('table', { class: 'table' },
        h('caption', { text: c.model + ' · ' + c.style + ' · ' + c.profile }),
        h('thead', {}, h('tr', {}, ['Clients', 'Total tokens/s', 'Correct', 'Mean decode tokens/s', 'Per request tokens/s', 'p95 seconds', 'Peak GB', 'Output overlap', 'Cut off'].map(function (x) { return h('th', { scope: 'col', text: x }); }))),
        h('tbody', {}, rows.map(function (x) { return h('tr', {}, [x.level, x.total_tok_s, x.correct_count + '/' + x.graded_count, f2(x.mean_decode_tok_s, 2), x.per_request_tok_s, x.p95_latency_s, x.peak_rss_gb, x.overlapping_generation_observed ? 'observed' : 'not observed', x.truncated].map(function (v) { return h('td', { text: String(v) }); })); })));
      box.appendChild(card([h('h2', { text: c.model }), h('p', { class: 'hint', text: c.name + (c.summary ? ' · ' + c.summary.prompts + ' prompts · ' + c.summary.repeats + ' repeats' + (c.summary.prompts < 24 ? ' · SMOKE TEST ONLY' : '') : '') }),
        c.failure ? h('p', { text: 'Failed: ' + c.failure.error }) : !c.summary ? h('p', { text: c.progress ? 'In progress: ' + c.progress.done + '/' + c.progress.total + ' answers, ' + c.progress.clients + ' clients, repeat ' + c.progress.repeat : 'Preparing references' }) : null,
        h('div', { class: 'table-scroll' }, table)]));
    });
    return box;
  }

  function qualityView(rows, d) {
    var st = resultsState, out = h('div', { class: 'stack' }), tblBox = h('div'), count = h('p', { class: 'hint', role: 'status' });
    function draw() {
      var shown = rows.filter(function (r) {
        return (st.model === 'all' || r.model === st.model) && (st.style === 'all' || r.style === st.style) &&
          (st.kind === 'all' || (st.kind === 'exact') === !r.lossy);
      });
      count.textContent = shown.length + ' of ' + rows.length + ' setting × style combinations. Bold = best value among the rows shown.';
      tblBox.textContent = '';
      tblBox.appendChild(dataTable({ caption: 'Answer quality and speed per bench, setting and style', freeze: true, sortKey: st.qSort.key, dir: st.qSort.dir, rows: shown,
        onSort: function (k, d) { st.qSort.key = k; st.qSort.dir = d; order.sync(); },
        rowClass: function (r) { return r.lossy ? 'lossy' : null; },
        cols: [
          { id: 'model', t: 'Model', u: 'bench · answer style', key: 'model', cell: function (r) { return h('div', { class: 'cell-name' }, h('strong', { text: r.model }), h('span', { class: 'hint', text: r.bench + ' · ' + r.style })); } },
          { id: 'config', t: 'Setting', key: function (r) { return (PLAIN[r.config] || [r.config])[0]; }, cell: function (r) { return h('div', { class: 'cell-setting' }, plain(r.config), r.lossy ? lossyTag() : null); } },
          { id: 'pct', t: 'Correct', u: '% graded', n: 1, best: 'max', key: 'pctCorrect', cell: function (r) { return h('span', {}, h('strong', { text: f2(r.pctCorrect, 0) + '%' }), h('span', { class: 'hint', text: ' ' + r.correct + '/' + r.graded })); } },
          { id: 'tok_s', t: 'Writing speed', u: 'tok/s', n: 1, best: 'max', key: 'tok_s', help: GLOSSARY[7][2], cell: function (r) { return f2(r.tok_s); } },
          { id: 'answer', t: 'Answer time', u: 's, mean', n: 1, best: 'min', key: 'answer_s', cell: function (r) { return f2(r.answer_s, 1); } },
          { id: 'same', t: 'Same as thinking off', u: 'answers', n: 1, help: GLOSSARY[8][2], key: function (r) { return r.ok ? r.same / r.ok : null; }, cell: function (r) { return r.config === 'exact' ? h('span', { class: 'hint', text: 'reference' }) : r.same + '/' + r.ok; } },
          { id: 'prefill', t: 'Reading time', u: 's', n: 1, best: 'min', key: 'prefill_s', help: GLOSSARY[6][2], cell: function (r) { return f2(r.prefill_s, 1); } },
          { id: 'tokens', t: 'Output', u: 'tokens', n: 1, key: 'tokens', cell: function (r) { return f2(r.tokens, 0); } },
          { t: 'Answers', cell: function (r) {
            var href = '#bench/' + encodeURIComponent(r.bench) + '?style=' + encodeURIComponent(r.style) + '&config=' + encodeURIComponent(r.config);
            var failed = r.graded - r.correct;
            return h('span', { class: 'stack', style: 'gap:2px' }, h('a', { href: href, 'aria-label': 'Answers for ' + r.model + ', ' + (CFG[r.config] || r.config) + ', ' + r.style, text: 'Answers (' + r.runs + ')' }),
              failed > 0 ? h('a', { href: href + '&grade=false', class: 'hint', text: failed + ' failed · see why' }) : null);
          } }
        ] }));
    }
    var order = orderField('f-quality-order', [['quality', 'Correct: highest first'], ['fastest', 'Speed: fastest first'], ['slowest', 'Speed: slowest first']], st.qSort, function () { draw(); });
    var models = uniq(rows.map(function (r) { return r.model; })), styles = uniq(rows.map(function (r) { return r.style; }));
    var filters = h('div', { class: 'filters', role: 'group', 'aria-label': 'Filter results' },
      selectField('f-model', 'Model', [['all', 'All models']].concat(models.map(function (m) { return [m, m]; })), st.model, function (v) { st.model = v; draw(); }),
      selectField('f-style', 'Answer style', [['all', 'All styles']].concat(styles.map(function (m) { return [m, cap(m)]; })), st.style, function (v) { st.style = v; draw(); }),
      selectField('f-kind', 'Output', [['all', 'Exact and lossy'], ['exact', 'Exact only'], ['lossy', 'Changes output only']], st.kind, function (v) { st.kind = v; draw(); }),
      order);
    draw();
    var settings = section('How each bench was run', null, h('div', { class: 'stack', style: 'gap:8px' }, d.results.map(function (r) {
      var s = r.settings || {};
      var rowsKv = [['Started', r.started ? r.started.replace('T', ' ').replace('Z', ' UTC') : '—'], ['Backend', s.backend === 'ollama' ? 'Ollama ' + (s.ollama_model || '') + (s.ollama_version ? ' (' + s.ollama_version.replace('ollama version is ', 'v') + ')' : '') : 'Colibri' + (s.colibri_commit ? ' @ ' + s.colibri_commit : '')],
        ['RAM budget', s.ram_gb ? s.ram_gb + ' GB' : '—'], ['Context', s.ctx ? s.ctx + ' tokens' : '—'], ['Answer limit', s.max_tokens ? s.max_tokens + ' tokens (normal style)' : '—'],
        ['Base environment', envText(s.base_env), true]];
      Object.keys(s.configs || {}).forEach(function (c) { rowsKv.push(['Setting · ' + (CFG[c] || c), envText(s.configs[c]), true]); });
      Object.keys(s.styles || {}).forEach(function (k) { rowsKv.push(['Style · ' + k, s.styles[k] ? 'appends: "' + s.styles[k].trim() + '"' : 'prompt as written']); });
      return h('details', { class: 'x card disclosure' }, h('summary', {}, h('strong', { text: modelOf2(r) }), h('span', { class: 'hint', text: ' · bench ' + r.name + ' · ' + r.answers + ' answers' })),
        h('div', { class: 'stack', style: 'padding-top:8px' }, h('dl', { class: 'kv' }, rowsKv.map(function (x) { return [h('dt', { text: x[0] }), h('dd', { class: x[2] ? 'mono' : null, text: x[1] })]; })),
          h('div', { class: 'row' }, h('a', { href: '#bench/' + encodeURIComponent(r.name), text: 'All ' + r.answers + ' answers' }), r.review ? ghLink(r.review, 'Manual review') : null),
          r.notes.length ? h('p', { class: 'hint', text: 'Notes in the results folder: ' + r.notes.join(', ') }) : null));
      function modelOf2(x) { var m = rows.filter(function (q) { return q.bench === x.name; })[0]; return m ? m.model : x.name; }
    })));
    put(out, glossaryPanel(false), filters, count, tblBox,
      h('p', { class: 'hint', text: 'Correct: automatic grading (facts and logic by expected answer, maths by final number, code by running tests). Normal answers are capped at 128 tokens, so long answers can be under-counted. Rows marked "changes output" use lossy settings.' }),
      settings);
    return out;
  }

  function speedView(runs) {
    var st = resultsState, out = h('div', { class: 'stack' }), box = h('div'), count = h('p', { class: 'hint', role: 'status' });
    var rows = runs.map(function (r, i) {
      var num = function (k) { return r[k] === '' || r[k] == null ? null : Number(r[k]); };
      return { i: i, run: r.run, backend: r.backend, threads: num('omp_threads'), tok_s: num('tok_s'), prefill_s: num('prefill_s'), tokens: num('decode_tokens'), hit: num('hit_pct'), rss: num('rss_gb'),
        io: num('io_pct'), status: r.status, config: r.config, env: r.env };
    }).reverse();
    function draw() {
      var q = st.speedQ.toLowerCase();
      var shown = rows.filter(function (r) { return (!st.speedOk || r.status === 'ok') && (!q || (r.run + ' ' + r.backend + ' ' + r.env).toLowerCase().indexOf(q) >= 0); });
      count.textContent = shown.length + ' of ' + rows.length + ' runs. Bold = best value among the runs shown.';
      box.textContent = '';
      box.appendChild(dataTable({ caption: 'Engine speed runs', freeze: true, rows: shown, sortKey: st.sSort.key, dir: st.sSort.dir,
        onSort: function (k, d) { st.sSort.key = k; st.sSort.dir = d; sOrder.sync(); },
        cols: [
          { id: 'run', t: 'Run', u: 'backend', key: 'run', cell: function (r) { return h('div', { class: 'cell-name' }, h('span', { class: 'mono', text: r.run }), h('span', { class: 'hint', text: r.backend })); } },
          { id: 'i', t: 'Saved', u: 'order', n: 1, key: 'i', cell: function (r) { return h('span', { class: 'hint', text: String(r.i + 1) }); } },
          { id: 'tok_s', t: 'Speed', u: 'tok/s', n: 1, best: 'max', key: 'tok_s', cell: function (r) { return f2(r.tok_s); } },
          { id: 'prefill', t: 'Prompt read', u: 's', n: 1, best: 'min', key: 'prefill_s', cell: function (r) { return f2(r.prefill_s, 1); } },
          { id: 'rss', t: 'Memory', u: 'GB, process', n: 1, key: 'rss', cell: function (r) { return f2(r.rss, 1); } },
          { id: 'threads', t: 'Threads', n: 1, key: 'threads' },
          { id: 'hit', t: 'Expert hits', u: '%, cache', n: 1, key: 'hit', cell: function (r) { return f2(r.hit, 1); } },
          { id: 'tokens', t: 'Generated', u: 'tokens', n: 1, key: 'tokens', cell: function (r) { return r.tokens == null ? '—' : String(r.tokens); } },
          { id: 'status', t: 'Status', key: 'status', cell: function (r) { return r.status === 'ok' ? chip('st-done', 'OK') : chip('st-failed', r.status); } },
          { t: 'Settings', cell: function (r) {
            return h('details', { class: 'x' }, h('summary', { text: 'Show', 'aria-label': 'Settings for run ' + r.run }),
              h('dl', { class: 'kv', style: 'margin-top:6px;min-width:280px;white-space:normal' }, [['Engine', r.config], ['Environment', r.env]].map(function (x) { return [h('dt', { text: x[0] }), h('dd', { class: 'mono', text: x[1] || '—' })]; })));
          } }
        ] }));
    }
    var sOrder = orderField('f-speed-order', [['saved', 'Newest saved first'], ['fastest', 'Speed: fastest first'], ['slowest', 'Speed: slowest first']], st.sSort, function () { draw(); });
    var search = h('input', { class: 'input', id: 'f-run', type: 'search', placeholder: 'e.g. skip050, metal, t12', value: st.speedQ, oninput: function () { st.speedQ = search.value; draw(); } });
    var ok = h('input', { type: 'checkbox', id: 'f-ok', checked: st.speedOk ? '' : null, onchange: function () { st.speedOk = ok.checked; draw(); } });
    draw();
    put(out, h('div', { class: 'filters', role: 'group', 'aria-label': 'Filter runs' },
        h('div', { class: 'field' }, h('label', { for: 'f-run', text: 'Search runs' }), search),
        h('label', { class: 'check', for: 'f-ok' }, ok, h('span', { text: 'Successful runs only' })),
        sOrder),
      count, box,
      h('p', { class: 'hint', text: 'One row per engine run (results/runs.csv). Decode speed is generated tokens per second after the prompt is read. Open "Settings" for the exact engine flags and environment. Generated answers for quality benches are under Answer quality.' }));
    return out;
  }

  function coverageView(d) {
    var suite = d.suite.benches;
    var cov = table([{ t: 'Model' }].concat(suite.map(function (b) { return { t: b.name }; })), d.models.map(function (m) {
      return h('tr', {}, td(h('div', { class: 'stack', style: 'gap:2px' }, h('strong', { text: m.name }),
          h('span', { class: 'hint', text: m.installed ? 'Installed · ' + m.covered + ' of ' + suite.length + ' benches' : (m.download ? 'Downloading ' + pct(m.download.done, m.download.total) + '%' : 'Not installed') }),
          !m.installed && !m.download ? h('a', { href: '#models', text: 'Download in Models' }) : null)),
        suite.map(function (b) {
          var c = m.coverage[b.id];
          var can = m.installed && c.status !== 'running' && (b.id === 'quiet' ? m.owner_model : m.suite);
          return td(covCell(c, can ? function () { queueBench(b.id, m); } : null));
        }));
    }), 'Which standard benches each model has');
    var suiteTbl = table(['Bench', 'What it measures', { t: 'Duration', u: 'int4, busy Mac' }, 'Runs with'], suite.map(function (b) {
      return h('tr', {}, td(h('strong', { text: b.name })), td(b.what, 'wrap'), td(b.duration), td(h('span', { class: 'mono', text: b.runs_with })));
    }), 'Standard bench definitions');
    return h('div', { class: 'stack' }, h('p', { class: 'muted', text: 'The standard benches every model gets, so models are comparable. "Queue" adds the bench to the end of the queue; it starts when the GPU is free.' }),
      cov, section('Bench definitions', null, suiteTbl));
  }

  function screenBench(main, spec) {
    var q = (spec || '').split('?'), name = decodeURIComponent(q[0]), params = new URLSearchParams(q[1] || '');
    return api('/api/bench?name=' + encodeURIComponent(name)).then(function (d) {
      var state = { style: params.get('style') || 'all', config: params.get('config') || 'all', correct: params.get('grade') || 'all' };
      var list = h('div', { class: 'stack' }), count = h('p', { class: 'hint', role: 'status' });
      var vals = function (k) { return uniq(d.answers.map(function (a) { return a[k]; })); };
      function draw() {
        var rows = d.answers.filter(function (a) {
          return (state.style === 'all' || a.style === state.style) && (state.config === 'all' || a.config === state.config) &&
            (state.correct === 'all' || String(a.correct) === state.correct);
        });
        count.textContent = rows.length + ' of ' + d.answers.length + ' answers';
        list.textContent = '';
        list.appendChild(table(['Prompt', 'Style', 'Setting', 'Grade', { t: 'Answer time', u: 's', n: 1 }, { t: 'Output', u: 'tokens', n: 1 }, 'Answer'], rows.map(function (a) {
          var lossy = a.config !== 'exact' && a.config !== 'native';
          var det = h('details', { class: 'x' }, h('summary', { text: 'Show answer', 'aria-label': 'Show answer to ' + a.id + ', ' + a.style + ', ' + (CFG[a.config] || a.config) }),
            h('p', { class: 'hint', style: 'white-space:normal;max-width:60ch', text: a.prompt || '' }), h('pre', { class: 'ans', text: a.text || '(no answer: the run failed or was refused)' }));
          return h('tr', { class: lossy ? 'lossy' : null }, td(h('span', { class: 'mono', style: 'white-space:nowrap', text: a.id })), td(a.style), td(h('span', { class: 'row', style: 'gap:6px;flex-wrap:nowrap' }, CFG[a.config] || a.config, lossy ? lossyTag() : null)),
            td(a.correct === true ? h('span', { class: 'verdict v-improves', text: '✓ Correct' }) : a.correct === false ? h('span', { class: 'verdict v-worse', text: '✗ Incorrect (auto)' }) : h('span', { class: 'verdict v-pending', text: 'Not graded' })),
            td(f2(a.answer_s, 1), 'n'), td(a.output_tokens == null ? '—' : a.output_tokens, 'n'),
            td([det, a.correct === false && /^code-/.test(a.id) ? h('a', { href: '#task/coding/' + encodeURIComponent(name) + '/' + encodeURIComponent(a.id) + '?config=' + encodeURIComponent(a.config), text: 'Why it failed' }) : null]));
        }), 'Answers of bench ' + name));
      }
      var filters = h('div', { class: 'filters', role: 'group', 'aria-label': 'Filter answers' },
        selectField('a-style', 'Style', [['all', 'All styles']].concat(vals('style').map(function (v) { return [v, cap(v)]; })), state.style, function (v) { state.style = v; draw(); }),
        selectField('a-config', 'Setting', [['all', 'All settings']].concat(vals('config').map(function (v) { return [v, CFG[v] || v]; })), state.config, function (v) { state.config = v; draw(); }),
        selectField('a-grade', 'Grade', [['all', 'All grades'], ['true', 'Correct'], ['false', 'Incorrect'], ['null', 'Not graded']], state.correct, function (v) { state.correct = v; draw(); }));
      put(main, header('Answers · bench ' + name, 'Every generated answer with its automatic grade. A manual review may correct grader errors.', h('a', { class: 'btn', href: '#results', text: '← Results' })), filters, count, list);
      draw();
    });
  }

  function screenRuns(main) {
    return api('/api/runs').then(function (d) {
      var q = { text: '', status: 'all' }, body = h('div', { class: 'stack' });
      function draw() {
        body.textContent = '';
        var rows = d.runs.filter(function (r) {
          return (q.status === 'all' || r.status === q.status) && (!q.text || (r.run + ' ' + r.env + ' ' + r.config).toLowerCase().indexOf(q.text) >= 0);
        });
        body.appendChild(h('p', { class: 'hint', text: rows.length + ' of ' + d.runs.length + ' runs' }));
        body.appendChild(table(['Run', 'Backend', { t: 'Thr.', n: 1 }, { t: 'Tok.', n: 1 }, { t: 'tok/s', n: 1 }, { t: 'Prompt read s', n: 1 }, { t: 'Hit %', n: 1 }, 'Time shares', 'Status', 'Output'], rows.map(function (r) {
          var lossy = /DEGRADE_ZERO=1/.test(r.config + r.env) || /^(l[1-9]|q[1-9]|f\d-d|r2-k|t-metal-skip|v4|v5)/.test(r.run);
          var s = [r.io_pct, r.matmul_pct, r.attn_pct, r.other_pct].map(Number);
          var bar = r.io_pct ? h('div', { class: 'bar', role: 'img', 'aria-label': 'SSD ' + s[0] + '%, math ' + s[1] + '%, attention ' + s[2] + '%, other ' + s[3] + '%', title: 'SSD ' + s[0] + '% · math ' + s[1] + '% · attention ' + s[2] + '% · other ' + s[3] + '%', style: 'min-width:120px' },
            h('span', { style: 'width:' + s[0] + '%;background:var(--fg)' }), h('span', { class: 'hatch', style: 'width:' + s[1] + '%;box-shadow:none' }),
            h('span', { style: 'width:' + s[2] + '%;background:var(--fg-2)' }), h('span', { style: 'width:' + s[3] + '%;background:var(--line)' })) : h('span', { class: 'hint', text: '—' });
          var out = h('details', { class: 'x' }, h('summary', { text: 'Show' }));
          out.addEventListener('toggle', function () {
            if (out.open && !out.dataset.loaded) {
              out.dataset.loaded = 1;
              api('/api/run-output?run=' + encodeURIComponent(r.run)).then(function (o) { out.appendChild(h('pre', { class: 'ans', text: o.text || '(no answer text)' })); });
            }
          });
          return h('tr', { class: lossy ? 'lossy' : null },
            td(h('div', { class: 'stack', style: 'gap:2px' }, h('span', { class: 'mono', text: r.run }), lossy ? lossyTag() : null)), td(r.backend), td(r.omp_threads || '—', 'n'),
            td(r.decode_tokens || '—', 'n'), td(h('strong', { text: r.tok_s || '—' }), 'n'), td(r.prefill_s || '—', 'n'), td(r.hit_pct || '—', 'n'), td(bar),
            td(chip(r.status === 'ok' ? 'st-done' : 'st-failed', r.status === 'ok' ? 'Done' : r.status)), td(out));
        })));
      }
      put(main, header('Runs and results', 'Every published engine run. Raw logs stay on this Mac; published copies never contain home paths.', ghLink('published-results/glm-20261018/runs.csv', 'runs.csv on GitHub')),
        h('div', { class: 'filters', role: 'toolbar', 'aria-label': 'Filters' },
          h('input', { class: 'input', type: 'search', placeholder: 'Filter by run or setting', 'aria-label': 'Filter runs', oninput: function (e) { q.text = e.target.value.toLowerCase(); draw(); } }),
          h('select', { class: 'input', 'aria-label': 'Status', onchange: function (e) { q.status = e.target.value; draw(); } }, ['all', 'ok', 'failed', 'refused (RAM)'].map(function (v) { return h('option', { value: v, text: v === 'all' ? 'All statuses' : v }); })),
          h('span', { class: 'hint', style: 'margin-left:auto', text: 'Time shares: solid SSD wait · hatched math · grey attention · light other' })),
        body, h('p', { class: 'hint', text: 'tok/s = generation only. Single runs; differences under ~10% are noise. Runs on a busy machine unless made with glm_quiet.py.' }));
      draw();
    });
  }

  /* Not-run helpers shared by Experiments and the home card. Everything queued from either waits for a quiet machine. */
  function about(s) { return s == null ? '' : s >= 3600 ? 'about ' + (s / 3600).toFixed(1).replace('.0', '') + ' h' : 'about ' + Math.max(1, Math.round(s / 60)) + ' min'; }
  function newBadge() { return h('span', { class: 'new-badge', text: 'new' }); }
  function quietHint(d) {
    return 'Everything queued from here waits for a quiet machine (≥ ' + ((d && d.quiet_threshold_gb) || 20) + ' GB free for ' +
      Math.round(((d && d.quiet_hold_s) || 120) / 60) + ' min), then runs one at a time, after anything already queued.';
  }
  function queueNotRun(x) {
    if (x.queue && x.queue.selection) return post('/api/queue/add-selection', { ids: [x.queue.selection], only_when_quiet: true });
    return post('/api/queue/add', { kind: 'planned', args: { id: x.id }, only_when_quiet: true });
  }
  // Queue several in order; a long batch (over an hour or more than ten items) asks first.
  function queueAllNotRun(list, d, done) {
    var total = list.reduce(function (a, x) { return a + (x.est_s || 0); }, 0);
    var ask = total > 3600 || list.length > 10 ? confirmDialog({ eyebrow: 'Queue all ready', title: 'Queue ' + list.length + ' items, ' + about(total) + '?',
      sub: quietHint(d), confirm: 'Queue ' + list.length,
      rows: [['Items', list.length + ' (' + list.map(function (x) { return x.title; }).slice(0, 3).join(', ') + (list.length > 3 ? ', …' : '') + ')'],
             ['Time', about(total) + ' of GPU time in all'], ['Changes later', 'remove any of them from Queue and logs']] }) : Promise.resolve(true);
    return ask.then(function (ok) {
      if (!ok) return done(false);
      return list.reduce(function (pr, x) { return pr.then(function () { return queueNotRun(x); }); }, Promise.resolve())
        .then(function () { toast('Queued ' + list.length + ' (' + about(total) + '). They start when the machine is quiet.', false, ['#queue', 'View queue']); done(true); },
              function (er) { toast(er.message, true); done(true); });
    });
  }
  function prepLink(x, label) {
    return x.needs_model || x.prep_cmd ? h('a', { class: 'btn btn-sm', href: '#install', text: label || 'Models' }) : null;
  }

  // ---------- Experiments: not run yet (ready / needs / ideas) and done ----------
  var VTXT = { improves: ['v-improves', '▲ improves'], worse: ['v-worse', '▼ worse'], failed: ['v-failed', '✗ failed'], 'no clear change': ['v-same', '= no clear change'] };
  var DONE_COLS = 'minmax(260px, 2.6fr) 150px 140px 90px 100px 100px';
  var expTab = 'notrun';
  function screenExperiments(main) {
    return Promise.all([api('/api/experiments'), api('/api/not-run')]).then(function (res) {
      var d = res[0], nr = res[1];
      var notRun = d.entries.filter(function (e) { return e.verdict === 'not run' && e.status; });
      var done = d.entries.filter(function (e) { return e.verdict !== 'not run'; }).sort(function (a, b) { return (b.date || '').localeCompare(a.date || ''); });
      var ready = notRun.filter(function (e) { return e.status === 'ready'; })
        .sort(function (a, b) { return (!!b.queued - !!a.queued) || (a.queue_pos || 0) - (b.queue_pos || 0); });   // queued in line order first
      var needs = notRun.filter(function (e) { return e.status === 'needs'; });
      var ideas = notRun.filter(function (e) { return e.status === 'idea'; });
      var toQueue = ready.filter(function (e) { return !e.queued; });
      var newIds = {};
      nr.experiments.forEach(function (x) { if (x.new) newIds[x.id] = 1; });
      var body = h('div'), tabs = h('div', { class: 'tabs', role: 'tablist', 'aria-label': 'Experiments' });

      function titleLine(e, size) {
        return h('div', { class: 'row', style: 'gap:6px 10px' }, h('h3', { class: 'xtitle', id: 'x-' + e.id, style: size ? 'font-size:' + size + 'px' : null, text: e.title }),
          newIds[e.id] ? newBadge() : null, e.lossy ? h('span', { class: 'tag tag-lossy', text: size ? 'changes output' : 'changes output, check quality after' }) : null);
      }
      function why(e, clamp) { return e.hypothesis ? h('p', { class: clamp ? 'clamp2' : null, style: 'font-size:14px;line-height:21px' }, h('span', { class: 'muted', text: 'Why: ' }), e.hypothesis) : null; }
      function setting(e) {
        return h('p', { class: 'hint', style: 'overflow-wrap:anywhere' }, e.change ? ['Setting ', h('span', { class: 'mono', style: 'font-size:11px', text: e.change }), ' · '] : null,
          (e.category || '').replace(/-/g, ' '), ' · ', h('span', { class: 'mono', style: 'font-size:11px', text: e.id }));
      }
      function readyRow(e) {
        return h('article', { class: 'xrow', 'aria-labelledby': 'x-' + e.id }, h('div', { class: 'xmain' }, titleLine(e), why(e), setting(e)),
          h('div', { class: 'xside' },
            h('div', { class: 'row', style: 'gap:8px' }, h('span', { class: 'chip ' + (e.queued ? 'st-queued' : 'st-done'), text: e.queued ? 'queued' : 'ready' }), h('span', { class: 'hint num', text: about(e.est_s) })),
            e.queued ? h('span', { class: 'hint' }, (e.queue_pos ? 'Queued, number ' + e.queue_pos + ' in line. ' : 'Queued. '), h('a', { href: '#queue', text: 'Open queue' }))
              : h('div', { class: 'row', style: 'gap:6px' },
                h('button', { type: 'button', class: 'btn btn-sm btn-primary', 'aria-label': 'Queue ' + e.title, text: 'Queue', onclick: function (ev) {
                  ev.target.disabled = true;
                  queueNotRun(e).then(function () { toast('Queued: ' + e.title + '. It starts when the machine is quiet.', false, ['#queue', 'View queue']); route(); },
                    function (er) { ev.target.disabled = false; toast(er.message, true); });
                } }),
                h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': 'Run now: ' + e.title, text: 'Run now', onclick: function () { runOrQueue('planned', { id: e.id }, e.title, false); } }))));
      }
      function needsRow(e) {
        return h('article', { class: 'xrow', 'aria-labelledby': 'x-' + e.id }, h('div', { class: 'xmain' }, titleLine(e), why(e), setting(e)),
          h('div', { class: 'xside' },
            h('div', { class: 'row', style: 'gap:8px' }, h('span', { class: 'chip st-blocked', text: 'needs something' }), h('span', { class: 'hint num', text: about(e.est_s) })),
            h('p', { style: 'font-size:13px;line-height:19px;overflow-wrap:anywhere' }, h('strong', { text: 'Needs: ' }), e.needs),
            e.needs_model || e.prep_cmd ? h('div', { class: 'stack', style: 'gap:4px' }, prepLink(e, 'Prepare it in Models'),
              e.prep_cmd ? h('span', { class: 'hint' }, 'or in a terminal: ', h('span', { class: 'mono', style: 'font-size:11px', text: e.prep_cmd })) : null) : null));
      }
      function ideaRow(e) {
        var long = (e.needs || '').length > 140;
        return h('article', { class: 'xrow', style: 'padding:12px 0', 'aria-labelledby': 'x-' + e.id },
          h('div', { class: 'xmain' }, titleLine(e, 15), why(e, true),
            h('p', { class: 'hint' }, h('span', { class: 'mono', style: 'font-size:11px', text: e.id }), ' · ' + (e.category || '').replace(/-/g, ' '))),
          h('div', { class: 'xside' }, h('span', { class: 'chip st-idea', text: 'idea' }),
            e.needs ? h('p', { class: 'clamp2', style: 'font-size:13px;line-height:19px' }, h('strong', { text: 'Waiting for: ' }), e.needs) : null,
            long ? h('details', { class: 'hint' }, h('summary', { style: 'cursor:pointer', text: 'Full note' }), h('p', { style: 'padding-top:4px;font-size:13px;line-height:19px;color:var(--fg)', text: e.needs })) : null,
            prepLink(e)));
      }
      function group(id, chipCls, chipText, title, items, right, hint, rowFn) {
        return h('section', { class: 'stack', style: 'gap:4px', 'aria-labelledby': id },
          h('div', { class: 'grp-h' }, h('h2', { id: id }, h('span', { class: 'chip ' + chipCls, style: 'vertical-align:3px;margin-right:8px', text: chipText }), title, h('span', { class: 'count num', text: items.length })), right),
          hint ? h('p', { class: 'hint', style: 'padding-top:4px', text: hint }) : null,
          items.length ? items.map(rowFn) : h('p', { class: 'hint', style: 'padding:14px 0', text: 'None right now.' }));
      }
      function drawNotRun() {
        var total = toQueue.reduce(function (a, e) { return a + (e.est_s || 0); }, 0);
        var qAll = h('button', { type: 'button', class: 'btn btn-primary', disabled: toQueue.length ? null : '',
          text: toQueue.length ? 'Queue all ready (' + toQueue.length + ', ' + about(total) + ')' : 'All ready experiments are queued',
          onclick: function (ev) { ev.target.disabled = true; queueAllNotRun(toQueue, nr, function (didQueue) { if (didQueue) route(); else ev.target.disabled = false; }); } });
        var nNew = notRun.filter(function (e) { return newIds[e.id]; }).length;
        return h('div', { class: 'stack', style: 'gap:30px' },
          h('p', { style: 'font-size:15px;line-height:23px;max-width:760px' },
            notRun.length + ' experiments have never run: ' + ready.length + ' ready (' + (ready.length - toQueue.length) + ' queued), ' + needs.length + ' need' + (needs.length === 1 ? 's' : '') +
            ' something first, ' + ideas.length + ' are ideas. ' + nNew + ' were added in the last ' + nr.new_days + ' days. ',
            h('a', { href: '#experiments', 'data-jump': 'g-ready', text: 'Ready' }), ' · ', h('a', { href: '#experiments', 'data-jump': 'g-needs', text: 'Needs something' }), ' · ',
            h('a', { href: '#experiments', 'data-jump': 'g-ideas', text: 'Ideas' })),
          group('g-ready', 'st-done', 'ready', 'Ready to run ', ready, qAll, quietHint(nr) + ' The quiet run also picks up ready experiments.', readyRow),
          group('g-needs', 'st-blocked', 'needs something', 'Needs something first ', needs, null, null, needsRow),
          group('g-ideas', 'st-idea', 'idea', 'Ideas ', ideas, h('span', { class: 'hint', text: 'Not runnable unattended yet: each says what it is waiting for.' }), null, ideaRow),
          h('p', { class: 'hint' }, 'Standard benches an installed model has never had show as “never run” in the ', h('a', { href: '#dashboard', text: 'Status and bench grid' }), '.'));
      }
      function drawDone() {
        var head = h('div', { class: 'tr', role: 'row', style: 'grid-template-columns:' + DONE_COLS },
          [['Experiment'], ['Verdict'], ['tok/s, ref → new', 1], ['Change', 1], ['Output'], ['Date']].map(function (c) {
            return h('div', { class: 'th', role: 'columnheader', style: c[1] ? 'text-align:right' : null, text: c[0] });
          }));
        var rows = done.map(function (e) {
          var m = e.metrics || {}, v = VTXT[e.verdict] || ['v-pending', e.verdict];
          var det = h('details', { class: 'x' }, h('summary', { text: 'Why and result' }),
            h('dl', { class: 'kv', style: 'font-size:13px' }, [['Change', e.change], ['Why', e.hypothesis], ['Result', e.conclusion || (e.effects || []).join('; ')], ['Tradeoffs', e.tradeoffs], ['Reference', e.ref], ['Runs', (e.runs || []).join(', ')]]
              .filter(function (x) { return x[1]; }).map(function (x) { return [h('dt', { text: x[0] }), h('dd', { text: x[1] })]; })));
          return h('div', { class: 'tr' + (e.lossy ? ' lossy' : ''), role: 'row', style: 'grid-template-columns:' + DONE_COLS },
            h('div', { class: 'td stack', role: 'rowheader', style: 'gap:2px' },
              h('span', { class: 'row', style: 'gap:4px 8px' }, h('strong', { text: e.title }), e.lossy ? lossyTag() : null,
                e.everyday ? h('span', { class: 'tag tag-usable', text: 'everyday · by owner' }) : e.usable ? h('span', { class: 'tag tag-usable', text: 'usable · by owner' }) : null),
              h('span', { class: 'mono muted', style: 'font-size:11px', text: e.id }), det),
            h('div', { class: 'td', role: 'cell' }, h('span', { class: 'verdict ' + v[0], text: v[1] })),
            h('div', { class: 'td num', role: 'cell', style: 'text-align:right', text: m.tok_s == null ? '—' : (m.ref_tok_s == null ? '' : f2(m.ref_tok_s) + ' → ') + f2(m.tok_s) }),
            h('div', { class: 'td num', role: 'cell', style: 'text-align:right', text: m.speed_change_pct == null ? '—' : (m.speed_change_pct > 0 ? '+' : '') + Math.round(m.speed_change_pct) + '%' }),
            h('div', { class: 'td', role: 'cell', text: m.output && m.output !== 'n/a' ? m.output : '—' }),
            h('div', { class: 'td num muted', role: 'cell', text: e.date || '' }));
        });
        return h('div', { class: 'stack', style: 'gap:10px' },
          h('p', { class: 'hint', text: 'Verdicts compare each run with its reference run; changes under about 10% are noise on this busy machine.' }),
          h('div', { style: 'overflow-x:auto' }, h('div', { class: 'tbl', role: 'table', 'aria-label': 'Finished experiments', style: 'min-width:860px' }, head, rows)));
      }
      function draw() {
        fill(tabs, [['notrun', 'Not run yet', notRun.length], ['done', 'Done', done.length]].map(function (t) {
          return h('button', { type: 'button', class: 'tab', role: 'tab', 'aria-selected': t[0] === expTab ? 'true' : 'false', onclick: function () { expTab = t[0]; draw(); } },
            t[1], h('span', { class: 'count num', text: t[2] }));
        }));
        fill(body, expTab === 'done' ? drawDone() : drawNotRun());
      }
      // in-page jumps; the hash stays the route
      body.addEventListener('click', function (ev) {
        var a = ev.target.closest('a[data-jump]');
        if (!a) return;
        ev.preventDefault();
        var t = document.getElementById(a.getAttribute('data-jump'));
        if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
      put(main, header('Experiments', 'Ideas to make GLM-5.3 faster on this Mac: what each one tries, and whether it can run.'), tabs, body);
      draw();
    });
  }

  function screenLeaderboard(main) {
    return Promise.all([api('/api/benches'), api('/api/runs'), api('/api/models'), api('/api/external')]).then(function (res) {
      var benches = res[0], runs = res[1].runs, models = res[2].models, ext = res[3];
      var benchModel = {};
      models.forEach(function (m) { (m.bench_names || []).forEach(function (n) { benchModel[n] = m.name; }); });
      var strong = [];
      benches.results.forEach(function (r) {
        r.summary.forEach(function (s) { strong.push(Object.assign({ bench: r.name, model: benchModel[r.name] || '?' }, s)); });
      });
      strong.sort(function (a, b) { return (b.correct / b.graded) - (a.correct / a.graded) || a.answer_s - b.answer_s; });
      var strongTbl = table(['Model', 'Bench', 'Style', 'Config', { t: '% correct (auto)', n: 1 }, { t: 'Mean answer s', n: 1 }, { t: 'Decode tok/s', n: 1 }], strong.map(function (s) {
        var lossy = s.config !== 'exact';
        return h('tr', { class: lossy ? 'lossy' : null }, td(s.model), td(s.bench), td(s.style), td(h('span', { class: 'row' }, CFG[s.config] || s.config, lossy ? lossyTag() : null)),
          td(pct(s.correct, s.graded) + '%', 'n'), td(f2(s.answer_s, 1), 'n'), td(f2(s.decode_tok_s), 'n'));
      }));
      var ok = runs.filter(function (r) { return r.status === 'ok' && r.tok_s; }).sort(function (a, b) { return b.tok_s - a.tok_s; }).slice(0, 25);
      var fastTbl = table(['Run', 'Backend', { t: 'Thr.', n: 1 }, { t: 'tok/s', n: 1 }, { t: 'Prompt read s', n: 1 }, 'Output'], ok.map(function (r) {
        var lossy = /DEGRADE_ZERO=1/.test(r.config + r.env) || /^(l[1-9]|q[1-9]|f\d-d|r2-k|t-metal-skip|v4|v5)/.test(r.run);
        return h('tr', { class: lossy ? 'lossy' : null }, td(h('span', { class: 'mono', text: r.run })), td(r.backend), td(r.omp_threads || '—', 'n'), td(h('strong', { text: r.tok_s }), 'n'), td(r.prefill_s, 'n'),
          td(lossy ? lossyTag() : exactTag()));
      }));
      var notBenched = models.filter(function (m) { return !(m.bench_names || []).length; }).map(function (m) { return m.name; });
      var intel = null;
      if (ext && ext.aa_index) {
        var aa = ext.aa_index, top = Math.max.apply(null, aa.rows.map(function (r) { return r.score; }));
        var bars = aa.rows.map(function (r) {
          return h('div', { class: 'stack', style: 'gap:3px' },
            h('div', { class: 'row between' }, h('div', { class: 'row' }, h('span', { style: r.lab ? 'font-weight:600' : null, text: r.model }),
              h('span', { class: 'pill', text: r.open_weights ? 'open weights' : 'closed' }), r.lab ? h('span', { class: 'tag tag-review', text: 'runs in this lab' }) : null),
              h('span', { class: 'num', text: r.score })),
            h('div', { class: 'score' }, h('div', { class: 'track', 'aria-hidden': 'true' }, h('span', { class: r.open_weights ? 'hatch' : null, style: 'width:' + (r.score / top * 100) + '%' }))));
        });
        var vt = ext.vendor_table, vrows = vt.rows.map(function (row) {
          var vals = row.slice(1), best = Math.max.apply(null, vals.filter(function (v) { return v != null; }));
          return h('tr', {}, td(row[0]), vals.map(function (v, i) {
            var txt = v == null ? '—' : (typeof v === 'number' && v < 1000 ? v.toFixed(1) : String(v));
            return td(h('span', { style: v === best ? 'font-weight:700' : (i === 0 ? 'text-decoration:underline' : null), text: txt }), 'n');
          }));
        });
        var dt = ext.aa_detail;
        intel = section('Intelligence vs frontier models · reported, not measured here', h('span', { class: 'hint', text: 'fetched ' + ext.fetched }),
          h('div', { class: 'stack' },
            h('div', { class: 'banner', text: ext.note }),
            card([h('div', { class: 'row between' }, h('h3', { style: 'font-size:15px', text: aa.name + ' ' + aa.version }), h('a', { href: aa.source, target: '_blank', rel: 'noopener', text: 'Source' })),
              h('span', { class: 'hint', text: 'Solid = closed frontier models, hatched = open weights. Higher is better.' }), bars,
              h('p', { class: 'hint', text: aa.caveats.join(' ') })]),
            h('div', { class: 'stack' }, h('div', { class: 'row between' }, h('h3', { style: 'font-size:15px', text: 'Vendor benchmark table (' + vt.reported_by + ')' }), h('a', { href: vt.source, target: '_blank', rel: 'noopener', text: 'Source' })),
              table(['Benchmark'].concat(vt.models.map(function (m) { return { t: m, n: 1 }; })), vrows),
              h('p', { class: 'hint', text: vt.note + ' Bold = best in row; underlined = GLM-5.3.' })),
            h('div', { class: 'stack' }, h('div', { class: 'row between' }, h('h3', { style: 'font-size:15px', text: 'GLM-5.3-Flash vs GLM-5.3 (Artificial Analysis ' + dt.version + ')' }), h('a', { href: dt.source, target: '_blank', rel: 'noopener', text: 'Source' })),
              table(['Evaluation'].concat(dt.models.map(function (m) { return { t: m, n: 1 }; })), dt.rows.map(function (r) { return h('tr', {}, td(r[0]), td(String(r[1]), 'n'), td(String(r[2]), 'n')); })))));
      }
      put(main, header('Leaderboard', 'Strongest (quality bench) and fastest (generation speed). Lossy results always carry "changes output".'), intel,
        section('Strongest · quality bench', null, h('div', { class: 'stack' }, strongTbl,
          h('p', { class: 'hint', text: 'Not benched yet: ' + (notBenched.join(', ') || 'none') + '. Automatic grades; see the manual review for corrections.' }))),
        section('Fastest · top 25 runs by generation speed', null, h('div', { class: 'stack' }, fastTbl, h('p', { class: 'hint', text: 'Single runs on a busy machine; the sky/code prompts differ in length, so compare like with like.' }))));
    });
  }

  function screenResearch(main) {
    return api('/api/research').then(function (d) {
      var dec = 'all', body = h('div', { class: 'stack' }), tabs = h('div', { class: 'tabs', role: 'tablist' });
      var key = function (x) { return (x.decision.match(/^(tested|candidate|watch|rejected|reference)/) || ['other'])[0]; };
      function draw() {
        tabs.textContent = ''; body.textContent = '';
        ['all', 'candidate', 'watch', 'tested', 'rejected', 'reference'].forEach(function (k) {
          var n = d.items.filter(function (x) { return k === 'all' || key(x) === k; }).length;
          tabs.appendChild(h('button', { class: 'tab', role: 'tab', 'aria-selected': k === dec ? 'true' : 'false', onclick: function () { dec = k; draw(); } }, k, h('span', { class: 'count', text: n })));
        });
        body.appendChild(table(['Item', 'Type', 'What it does', 'Relevance here', 'Decision', 'Reviewed'], d.items.filter(function (x) { return dec === 'all' || key(x) === dec; }).map(function (x) {
          return h('tr', {}, td(x.link ? h('a', { href: x.link, target: '_blank', rel: 'noopener', text: x.item.replace(/`/g, '') }) : x.item.replace(/`/g, ''), 'wrap'),
            td(x.type), td(x.what, 'wrap'), td(x.relevance, 'wrap'), td(h('strong', { text: x.decision })), td(x.reviewed, 'n'));
        })));
      }
      put(main, header('Research', 'The research watch list (research/watchlist.md). Next scheduled scan: ' + (d.next_scan || '—') + '.', ghLink('research/watchlist.md', 'Watch list on GitHub')),
        tabs, body, section('Scan log', null, table(['Date', 'Scope', 'By'], d.scans.map(function (s) { return h('tr', {}, td(s.date), td(s.scope, 'wrap'), td(s.by)); }))));
      draw();
    });
  }


  function screenQueue(main) {
    return Promise.all([api('/api/queue'), api('/api/now'), api('/api/experiments')]).then(function (res) {
      var q = res[0], now = res[1], exps = res[2].entries;
      setGpu(now);
      var running = now.jobs.filter(function (j) { return j.gpu; });
      var items = q.items.map(function (it, i) {
        return h('tr', {}, td(String(i + 1), 'n'), td(h('div', { class: 'stack', style: 'gap:2px' }, h('strong', { text: it.title }),
          h('span', { class: 'hint', text: (it.readonly ? 'from ' + it.added : it.kind + ' · added ' + it.added) + (it.only_when_quiet ? ' · only when quiet (≥ 20 GB free)' : '') }))),
          td(it.readonly ? h('span', { class: 'hint', text: 'Run by a script: stop it there' }) : h('div', { class: 'row' },
            h('button', { type: 'button', class: 'icon-btn', 'aria-label': 'Move up', disabled: i === 0 ? '' : null, onclick: function () { post('/api/queue/move', { qid: it.qid, dir: 'up' }).then(route); }, text: '↑' }),
            h('button', { type: 'button', class: 'icon-btn', 'aria-label': 'Move down', disabled: i === q.items.length - 1 ? '' : null, onclick: function () { post('/api/queue/move', { qid: it.qid, dir: 'down' }).then(route); }, text: '↓' }),
            h('button', { type: 'button', class: 'btn btn-sm btn-danger', onclick: function () { post('/api/queue/remove', { qid: it.qid }).then(function () { toast('Removed: ' + it.title); route(); }); }, text: 'Remove' }))));
      });
      // add forms
      var benchName = h('input', { class: 'input', id: 'bn', value: 'v2', style: 'width:120px', 'aria-label': 'Bench name' });
      var cfgs = ['exact', 'd030', 'd050', 'd030t12', 'd040t12'], styles = ['normal', 'terse'];
      var cbox = function (v, checked, label) { return h('label', { class: 'row', style: 'gap:4px;font-size:13px' }, h('input', { type: 'checkbox', value: v, checked: checked ? '' : null }), label || CFG[v] || v); };
      var cfgBox = h('div', { class: 'row' }, cfgs.map(function (c) { return cbox(c, c === 'd030t12'); }));
      var styBox = h('div', { class: 'row' }, styles.map(function (s) { return cbox(s, s === 'terse'); }));
      var vals = function (box) { return Array.prototype.filter.call(box.querySelectorAll('input'), function (i) { return i.checked; }).map(function (i) { return i.value; }); };
      var benchForm = card([h('h3', { style: 'font-size:15px', text: 'Add a quality bench' }),
        h('div', { class: 'field' }, h('label', { for: 'bn', text: 'Results name (results/glm-bench-NAME; reuse a name to resume or add configs)' }), benchName),
        h('div', { class: 'field' }, h('span', { class: 'hint', text: 'Configs' }), cfgBox), h('div', { class: 'field' }, h('span', { class: 'hint', text: 'Prompt styles' }), styBox),
        h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn btn-primary', text: 'Add to queue', onclick: function () {
          post('/api/queue/add', { kind: 'bench', args: { name: benchName.value.trim(), configs: vals(cfgBox), styles: vals(styBox) } })
            .then(function (r) { toast('Queued: ' + r.queued.title); route(); }, function (e) { toast(e.message, true); });
        } }))]);
      var qFlags = h('div', { class: 'row' }, [['ram-sweep', true, 'RAM sweep'], ['skip-original', true, 'skip original engine'], ['experiments-only', false, 'planned experiments only']]
        .map(function (f) { return cbox(f[0], f[1], f[2]); }));
      var quietForm = card([h('h3', { style: 'font-size:15px', text: 'Add a quiet run' }), qFlags,
        h('p', { class: 'hint', text: 'Waits until at least 20 GB is free; close apps to let it start.' }),
        h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn btn-primary', text: 'Add to queue (when quiet)', onclick: function () {
          post('/api/queue/add', { kind: 'quiet', args: { flags: vals(qFlags) }, only_when_quiet: true }).then(function (r) { toast('Queued: ' + r.queued.title); route(); }, function (e) { toast(e.message, true); });
        } }))]);
      var ready = exps.filter(function (e) { return e.verdict === 'not run' && e.plan; });
      var expSel = h('select', { class: 'input', 'aria-label': 'Planned experiment' }, ready.map(function (e) { return h('option', { value: e.id, text: e.title }); }));
      var expForm = card([h('h3', { style: 'font-size:15px', text: 'Add a planned experiment' }), expSel,
        h('p', { class: 'hint', text: 'Blocked experiments (missing model or engine) are skipped with the reason in their log.' }),
        h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn btn-primary', text: 'Add to queue', onclick: function () { runOrQueue('planned', { id: expSel.value }, expSel.value, true); } }))]);
      var jobsTbl = table(['Job', 'Started', 'Status', 'Log'], q.jobs.map(function (j) {
        var det = h('details', { class: 'x' }, h('summary', { text: 'Show log' }));
        det.addEventListener('toggle', function () {
          if (det.open && !det.dataset.loaded) { det.dataset.loaded = 1; api('/api/job-log?id=' + encodeURIComponent(j.id)).then(function (l) { det.appendChild(h('pre', { class: 'log', text: l.tail.join('\n') })); }); }
        });
        var cls = { running: 'st-running', done: 'st-done', finished: 'st-done', failed: 'st-failed' }[j.status] || 'st-waiting';
        return h('tr', {}, td(h('div', { class: 'stack', style: 'gap:2px' }, h('span', { text: j.title }), h('span', { class: 'hint mono', text: 'PID ' + j.pid + ' · ' + j.source }))),
          td(j.started), td(chip(cls, j.status + (j.exit != null && j.status !== 'done' ? ' (' + j.exit + ')' : ''))), td(h('div',{class:'stack'},resumeButton(j,q.items),det), 'wrap'));
      }));
      put(main, header('Queue', 'GPU jobs run one after another. The runner starts the first item when the GPU lock is free and no engine is running.',
          h('button', { type: 'button', class: 'btn', text: q.paused ? 'Resume queue' : 'Pause queue', onclick: function () { post('/api/queue/pause', { paused: !q.paused }).then(route); } })),
        h('div', { class: 'banner', text: 'Runner: ' + (q.runner || '—') + (q.paused ? ' · queue paused' : '') + ' · Running now: ' + (running.length ? running.map(function (j) { return j.title + ' (PID ' + j.pid + ')'; }).join(', ') : 'nothing') }),
        timelineCard(q.timeline, false),
        section('Waiting · ' + q.items.length, null, q.items.length ? table([{ t: '#', n: 1 }, 'Job', 'Order'], items) : h('p', { class: 'muted', text: 'Nothing waiting.' })),
        h('div', { class: 'grid3' }, benchForm, quietForm, expForm),
        section('Recent jobs started by the app', null, q.jobs.length ? jobsTbl : h('p', { class: 'muted', text: 'None yet.' })));
    });
  }


  // ---------- models: disk, downloads, install and remove ----------
  function screenModels(main) {
    return Promise.all([api('/api/models'), api('/api/now'), api('/api/storage')]).then(function (res) {
      var ms = res[0].models, nSuite = res[0].suite.benches.length, now = res[1], store = res[2];
      var free = store.disk_free_gb != null ? store.disk_free_gb : now.machine.disk_free_gb;
      setGpu(now);
      var stored = {}; store.models.forEach(function (s) { stored[s.id] = s; });
      var labGb = store.models.reduce(function (a, m) { return a + (m.gb || 0); }, 0);
      var otherGb = store.other.reduce(function (a, m) { return a + (m.gb || 0); }, 0);
      var dlJobs = now.jobs.filter(function (j) { return j.kind === 'Download'; });
      var gpuBusy = now.jobs.some(function (j) { return j.gpu; });
      var pending = ms.filter(function (m) { return !m.installed && m.download_gb; }).reduce(function (a, m) { return a + m.download_gb - (m.download ? m.download.done : 0); }, 0);
      var gb = function (v) { return v >= 100 ? Math.round(v) + ' GB' : f2(v, 1) + ' GB'; };

      function remove(m, s) {
        confirmDialog({ eyebrow: 'Move to Trash', title: 'Move ' + m.name + ' to the Trash?', danger: true, confirm: 'Move ' + gb(s.gb) + ' to the Trash',
          sub: 'Its folders move to the macOS Trash. Nothing is deleted yet: you can restore them until you empty the Trash, which frees the space.',
          rows: s.folders.filter(function (f) { return f.gb > 0 || s.folders.length === 1; }).map(function (f) { return ['Folder', f.path + ' · ' + gb(f.gb), true]; })
            .concat([['Benchmark results', 'Kept (they live in the lab repo)']]),
          note: 'Benchmarks that need this model are blocked until it is downloaded again (~' + (m.download_gb || m.size_gb) + ' GB).', warn: true })
          .then(function (ok) {
            if (ok) post('/api/remove', { model: m.id }).then(function (r) { toast('Moved to the Trash: ' + r.moved.map(function (x) { return x.src; }).join(', ')); route(); }, function (e) { toast(e.message, true); });
          });
      }
      function download(m) {
        var left = m.download_gb - (m.download ? m.download.done : 0), after = Math.round(free - left);
        confirmDialog({ eyebrow: m.download ? 'Resume download' : 'Download', title: m.name, confirm: (m.download ? 'Resume' : 'Download') + ' ~' + Math.round(left) + ' GB',
          rows: [['Source', m.source, true], ['Download size', '~' + m.download_gb + ' GB' + (m.download ? ' (' + f2(m.download.done, 1) + ' GB already here)' : '')], ['Kept on disk', '~' + m.size_gb + ' GB'],
                 ['Free disk after', '~' + after + ' GB'], ['Saved to', '~/' + (m.download_path || m.path), true], ['Runs', m.prep, true], ['Unlocks', (m.unlocks || []).join(', ') || '—']],
          warn: after < 30 || gpuBusy,
          note: after < 30 ? 'This would leave less than 30 GB free.' : gpuBusy ? 'A benchmark is running: the download will slow it and skew its timings (answers and grades are unaffected).' : 'Resumable: if it stops, start it again here.' })
          .then(function (ok) {
            if (!ok) return;
            toast('Starting the download… checking that it really runs (about 6 s).');
            post('/api/download', { model: m.id }).then(function (r) { toast('Download running: ' + r.started.title + (r.started.pid ? ' (PID ' + r.started.pid + ')' : '') + '.'); route(); },
              function (e) { toast('Download did not start: ' + e.message, true); route(); });
          });
      }

      // Disk overview: lab models / other model folders / free, to scale.
      var total = labGb + otherGb + free;
      var low = free < 30, lowAfter = free - pending < 30;
      var disk = h('section', { class: 'card', 'aria-labelledby': 'disk-h', style: 'padding:16px 20px;display:flex;flex-direction:column;gap:12px' },
        h('div', { class: 'card-head' }, h('h2', { id: 'disk-h', text: 'Disk' }), h('span', { class: 'hint', text: 'Measured now · warns below 30 GB free' })),
        h('dl', { class: 'kv2' }, [['Free', gb(free)], ['Lab models', gb(labGb)], ['Other model folders', gb(otherGb)], ['Still to download', pending ? '~' + gb(pending) : 'nothing']]
          .map(function (x) { return h('div', {}, h('dt', { text: x[0] }), h('dd', { text: x[1] })); })),
        h('div', { class: 'disk-bar', role: 'img', 'aria-label': 'Lab models ' + gb(labGb) + ', other folders ' + gb(otherGb) + ', free ' + gb(free) },
          h('span', { class: 'seg-models', style: 'width:' + (labGb / total * 100) + '%' }), h('span', { class: 'seg-other', style: 'width:' + (otherGb / total * 100) + '%' })),
        h('div', { class: 'legend', 'aria-hidden': 'true' }, h('span', {}, h('i', { style: 'background:var(--fg)' }), 'Lab models'), h('span', {}, h('i', { style: 'background:var(--fg-2)' }), 'Other folders in ~/colibri-models'),
          h('span', {}, h('i', { style: 'background:var(--sunk);box-shadow:inset 0 0 0 1px var(--line-strong)' }), 'Free')),
        low ? h('div', { class: 'notice notice-warn', role: 'alert', text: 'Less than 30 GB free. Move an unused model to the Trash and empty the Trash before downloading.' })
          : lowAfter && pending ? h('div', { class: 'notice notice-warn', text: free - pending < 0 ? 'Every remaining model would not fit: they need ~' + gb(pending) + ', ' + gb(pending - free) + ' more than is free. Download them one at a time.' : 'Downloading every remaining model would leave ~' + gb(free - pending) + ' free.' }) : null,
        store.other.length ? h('p', { class: 'hint', text: 'Not managed by the lab: ' + store.other.map(function (o) { return o.path + ' (' + gb(o.gb) + ')'; }).join(', ') + '.' }) : null);

      // Downloads in progress
      function jobFor(m) { return dlJobs.filter(function (x) { return x.title === m.name || (x.command || '').indexOf(' ' + m.id) >= 0; })[0]; }
      var dlRows = dlJobs.map(function (j) { return { j: j, m: ms.filter(function (m) { return jobFor(m) === j; })[0] }; })
        .concat(ms.filter(function (m) { return m.download && !jobFor(m); }).map(function (m) { return { j: null, m: m }; }));
      var downloads = h('section', { class: 'card', 'aria-labelledby': 'dl-h', style: 'padding:16px 20px;display:flex;flex-direction:column;gap:12px' },
        h('div', { class: 'card-head' }, h('h2', { id: 'dl-h', text: 'Downloads' }), dlJobs.length ? chip('st-running', 'Downloading') : chip('st-waiting', 'Idle')),
        dlRows.length ? dlRows.map(function (x) {
          var j = x.j, m = x.m, p = j && j.progress && j.progress.total ? j.progress : m && m.download ? m.download : null;
          var name = m ? m.name : j.title;
          return h('div', { class: 'stack', style: 'gap:6px' },
            h('div', { class: 'row between' }, h('strong', { text: name }), p ? h('span', { class: 'num', text: pct(p.done, p.total) + '%' }) : null),
            p ? meter(p.done, p.total, 'Download of ' + name) : null,
            h('div', { class: 'row between hint num' }, h('span', { text: p ? f2(p.done, 1) + ' of ' + f2(p.total, 0) + ' GB' + (p.eta_s ? ' · ~' + dur(p.eta_s) + ' left' : '') : (j.detail || '') }),
              h('span', { text: j ? 'PID ' + j.pid + ' · running ' + dur(j.elapsed_s) : 'Stopped · resume it in the table' })),
            j && j.detail ? h('span', { class: 'hint', text: j.detail }) : null,
            j && j.stoppable ? h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn btn-sm btn-danger', text: 'Stop download…', onclick: function () { stopJob(j); } }),
              h('span', { class: 'hint', text: 'Resumable: downloaded parts are kept.' })) : null);
        }) : h('p', { class: 'muted', text: 'No download running. Start one from the table below; one download runs at a time.' }));

      // Unified table
      var rows = ms.map(function (m) {
        var s = stored[m.id] || { gb: 0, folders: [], in_use: false, removable: false };
        var job = jobFor(m), jp = job && job.progress && job.progress.total ? job.progress : m.download;
        var status = job ? chip('st-running', 'Downloading' + (jp ? ' ' + pct(jp.done, jp.total) + '%' : ''))
          : m.owner_model ? chip('st-done', 'Installed · your model') : m.installed && s.in_use ? chip('st-running', 'Installed · in use')
          : m.installed ? chip('st-done', 'Installed') : m.download ? chip(dlJobs.length ? 'st-running' : 'st-paused', (dlJobs.length ? 'Downloading ' : 'Partial ') + pct(m.download.done, m.download.total) + '%')
          : chip('st-missing', 'Not installed');
        var action = job ? h('span', { class: 'hint', text: 'Downloading now · stop it above' }) : m.owner_model ? h('span', { class: 'hint', text: 'Protected: never changed by the app' })
          : m.installed ? (s.in_use ? h('span', { class: 'hint', text: 'In use by a running job: stop it first' })
            : s.removable ? h('button', { type: 'button', class: 'btn btn-sm btn-danger', 'aria-label': 'Move ' + m.name + ' to the Trash', onclick: function () { remove(m, s); }, text: 'Move to Trash…' }) : h('span', { class: 'hint', text: '—' }))
          : !m.prep ? h('span', { class: 'hint', text: 'No download step' })
          : dlJobs.length ? h('span', { class: 'hint', text: 'Wait for the running download' })
          : h('button', { type: 'button', class: 'btn btn-sm btn-primary', 'aria-label': (m.download ? 'Resume download of ' : 'Download ') + m.name, onclick: function () { download(m); }, text: (m.download ? 'Resume…' : 'Download…') });
        var ld = m.last_download;
        var details = h('details', { class: 'x' }, h('summary', { text: 'Details', 'aria-label': 'Details for ' + m.name }),
          h('dl', { class: 'kv', style: 'margin-top:6px;white-space:normal;min-width:260px' }, [['Family', m.family], ['Parameters', m.params], ['Engine', m.engine], ['Source', m.source, true],
            ['Folders', s.folders.length ? s.folders.map(function (f) { return f.path + ' · ' + gb(f.gb) + (f.in_use ? ' · in use' : ''); }).join('\n') : '~/' + m.path, true],
            ['Prepared with', m.prep, true], ['Unlocks', (m.unlocks || []).join(', ')], ['Quality benches', (m.bench_names || []).join(', ') || 'none yet']]
            .filter(function (x) { return x[1]; }).map(function (x) { return [h('dt', { text: x[0] }), h('dd', { class: x[2] ? 'mono' : null, style: 'white-space:pre-line', text: x[1] })]; })),
          ld && ld.status === 'failed' ? h('div', { class: 'stack', style: 'gap:4px;margin-top:8px' }, h('span', { class: 'chip st-failed', text: 'Last download failed · ' + ld.started + ' · exit ' + ld.exit }), h('pre', { class: 'log', text: (ld.tail || []).join('\n') })) : null);
        return h('tr', {}, td(h('div', { class: 'stack', style: 'gap:2px;min-width:200px' }, h('strong', { text: m.name }), h('span', { class: 'hint', text: [m.format, m.mtp ? 'MTP head' : null].filter(Boolean).join(' · ') }))),
          td(status), td(m.installed || m.download ? gb(s.gb || (m.download ? m.download.done : 0)) : '—', 'n'), td(m.download_gb ? '~' + m.download_gb + ' GB' : '—', 'n'),
          td(h('span', { class: 'num', text: m.covered + ' of ' + nSuite }), 'n'), td(action), td(details));
      });
      var tbl = table(['Model', 'Status', { t: 'On disk', u: 'measured', n: 1 }, { t: 'Download', u: 'size', n: 1 }, { t: 'Benches run', u: 'standard set', n: 1 }, 'Action', ''], rows, 'Models: status, size and actions');

      put(main, header('Models', 'What is installed, how much space it uses, and what you can download or remove. Removing moves folders to the Trash; results are kept.'),
        h('div', { class: 'grid2' }, disk, downloads),
        section('All models · ' + ms.length, h('span', { class: 'hint', text: ms.filter(function (m) { return m.installed; }).length + ' installed' }), tbl),
        h('p', { class: 'hint', text: 'Ollama models are managed by Ollama (ollama pull / ollama rm) and are not listed here.' }));
    });
  }

  function screenPhone(main) {
    return api('/api/settings').then(function(d) {
      var body=card([h('h2',{text:'Open on your phone or tablet'}),h('p',{text:'Connect the other device to Tailscale using your account, then scan this code or open the address.'})]);
      if(d.phone) {
        var qr=window.LabQRCode(0,'M'); qr.addData(d.phone); qr.make();
        var canvas=h('canvas',{width:256,height:256,role:'img','aria-label':'QR code for '+d.phone,style:'width:256px;max-width:100%;height:auto;align-self:flex-start;border:1px solid var(--line);'});
        var ctx=canvas.getContext('2d'), size=qr.getModuleCount(), cell=Math.floor(256/(size+8)), edge=Math.floor((256-size*cell)/2);
        ctx.fillStyle='#fff';ctx.fillRect(0,0,256,256);ctx.fillStyle='#000';
        for(var y=0;y<size;y++)for(var x=0;x<size;x++)if(qr.isDark(y,x))ctx.fillRect(edge+x*cell,edge+y*cell,cell,cell);
        put(body,canvas,h('a',{href:d.phone,text:d.phone,style:'overflow-wrap:anywhere;'}),
          h('button',{class:'btn',text:'Copy address',onclick:function(){navigator.clipboard.writeText(d.phone).then(function(){toast('Address copied');}).catch(function(){toast('Select the address above to copy it.',true);});}}),
          h('p',{class:'hint',text:'Private access for your configured Tailscale login. The Mac must be awake. The lab starts automatically after macOS login.'}));
      } else put(body,h('p',{text:'Phone access has not been configured on this Mac.'}),h('pre',{class:'log',text:'.venv/bin/python scripts/lab_app_phone.py enable'}));
      put(main,header('Open on phone','Your private lab address and QR code.'),body);
    });
  }

  function screenSettings(main) {
    return api('/api/settings').then(function (d) {
      put(main, header('Settings and rules', 'Read-only. Paths and rules the app follows.'),
        card([h('dl', { class: 'kv' }, [['Lab repo', d.repo], ['Owner engine', d.engine + ' (never changed by the app)'], ['Models', d.models], ['App state', d.state_dir + ' (queue, jobs, logs; git-ignored)'],
          ['Address', 'http://127.0.0.1:' + d.port + ' (this Mac only)'], ['Quiet threshold', d.quiet_threshold_gb + ' GB free']].map(function (r) { return [h('dt', { text: r[0] }), h('dd', { class: 'mono', text: r[1] })]; }))]),
        section('Keep the app running', null, card([
          h('p', { text: d.service_installed ? 'Installed as a login service: it starts when you log in and restarts if it stops.' : 'Not installed as a service: the app runs only while `make lab-app` runs.' }),
          h('pre', { class: 'log', text: d.service_installed ? 'make lab-app-uninstall   # remove the login service' : 'make lab-app-install     # start at login, restart if it stops\nmake lab-app-uninstall   # remove it again' })])),
        section('Rules', null, card([h('ul', { style: 'margin:0;padding-left:18px' }, d.rules.map(function (r) { return h('li', { text: r }); }))])));
    });
  }

  // ---------- start benches (picker) ----------
  // Canvas: Lab-Bench-Picker.dc.html. The server's /api/bench-catalog is the only list; the page sends ids only.
  // Primary workflow: choose a model + one bench, then launch with one action.
  function resumeButton(j, queuedItems) {
    if (!j.resume) return null;
    var queued=(queuedItems || []).some(function(q){return q.kind===j.kind && (j.kind==='bench' ? q.args.name===j.args.name : q.args.model===j.args.model && q.args.bench===j.args.bench);});
    var button = h('button', {type:'button', class:'btn btn-sm', disabled:queued ? '' : null, text:queued ? 'Resume queued' : 'Resume · '+j.resume.remaining+' remaining',
      'aria-label':'Resume unfinished: '+j.title, onclick:function () {
        button.disabled=true; button.textContent='Queueing…';
        post('/api/job/resume', {id:j.id}).then(function () {
          toast('Resume queued. Saved successful cases will be kept.'); route();
        }).catch(function (e) { button.disabled=false; button.textContent='Resume unfinished'; toast(e.message,true); });
      }});
    return button;
  }

  // ---------- Run benchmarks (home) ----------
  // One workflow: select cells in the Run matrix, then Run. Below it: what runs now, the queue in order, and what just finished.
  var launchChoice = { last: null };
  /* The Run matrix: installed models x benches. Each cell shows its last result or why it cannot run; clicking cells
     selects them (a finished one runs again), and the bar at the bottom queues the selection. */
  var runSel = { ids: {}, style: 'terse', when: 'quiet', pending: false };
  var CELL_WORD = { done: 'run again', never: 'never run', partial: 'resume', failed: 'failed', ready: 'ready' };
  function selectable(c) { return c && (c.state === 'done' || c.state === 'never' || c.state === 'partial' || c.state === 'failed' || c.state === 'ready'); }
  function drawMatrix(box, onQueued) {
    return api('/api/run-matrix').then(function (d) {
      var cols = d.columns.filter(function (c) { return c.group === 'Standard' || d.rows.some(function (r) { return r.cells[c.id + ':' + runSel.style]; }); });
      function cellOf(r, c) { return r.cells[c.group === 'Standard' ? c.id : c.id + ':' + runSel.style]; }
      var all = {};
      d.rows.forEach(function (r) { Object.keys(r.cells).forEach(function (k) { all[r.cells[k].id] = r.cells[k]; }); });
      d.extra.forEach(function (e) { if (e.cell) all[e.id] = e.cell; });
      Object.keys(runSel.ids).forEach(function (id) { if (!selectable(all[id])) delete runSel.ids[id]; });   // queued since, or gone
      function chosen() { return Object.keys(runSel.ids).map(function (id) { return all[id]; }).filter(Boolean); }
      function toggle(ids, on) { ids.forEach(function (id) { if (on) runSel.ids[id] = 1; else delete runSel.ids[id]; }); draw(); }
      function visibleCells(pred) {
        var out = [];
        d.rows.forEach(function (r) { cols.forEach(function (c) { var x = cellOf(r, c); if (selectable(x) && pred(x, r, c)) out.push(x.id); }); });
        return out;
      }

      function cellButton(x) {
        if (!x) return h('td', { class: 'mx-na', 'aria-label': 'not available for this model' }, '—');
        var sel = !!runSel.ids[x.id], can = selectable(x);
        var top = x.state === 'done' ? x.result : x.state === 'queued' ? 'queued #' + x.queue_pos : x.state === 'running' ? 'running'
          : x.state === 'blocked' ? 'can’t run' : x.state === 'partial' ? x.result : CELL_WORD[x.state];
        var sub = x.state === 'done' ? [x.sub, x.date ? x.date.slice(5).replace('-', '/') : null].filter(Boolean).join(' · ')
          : x.state === 'blocked' ? x.why : can ? about(x.est_s) : '';
        var inner = [h('span', { class: 'mx-top num', text: top }), sub ? h('span', { class: 'mx-sub', text: sub }) : null,
          sel ? h('span', { class: 'mx-pick', text: '✓ ' + (x.state === 'done' ? 'run again' : x.state === 'partial' ? 'resume' : 'selected') }) : null];
        return h('td', { class: 'mx-c is-' + x.state + (sel ? ' sel' : '') + (x.lossy ? ' lossy' : '') },
          can ? h('button', { type: 'button', 'aria-pressed': sel ? 'true' : 'false', title: x.title + (x.state === 'done' ? ' · select to run again' : ''),
            onclick: function () { toggle([x.id], !sel); } }, inner) : h('div', { title: x.why || x.title }, inner));
      }
      var table = h('table', { class: 'mx' });
      var bar = h('div', { class: 'run-bar', role: 'region', 'aria-label': 'Selection' });
      var extraBox = h('div', { class: 'stack', style: 'gap:6px' });

      function draw() {
        cols = d.columns.filter(function (c) { return c.group === 'Standard' || d.rows.some(function (r) { return r.cells[c.id + ':' + runSel.style]; }); });
        var std = cols.filter(function (c) { return c.group === 'Standard'; }), q = cols.filter(function (c) { return c.group !== 'Standard'; });
        fill(table,
          h('thead', {},
            h('tr', {}, h('th', { class: 'mx-model', rowspan: '2', scope: 'col', text: 'Model' }),
              h('th', { colspan: String(std.length), scope: 'colgroup', class: 'mx-grp', text: 'Standard benches' }),
              h('th', { colspan: String(q.length), scope: 'colgroup', class: 'mx-grp', text: 'Quality bench · 24 graded prompts · ' + runSel.style + ' answers' })),
            h('tr', {}, cols.map(function (c) {
              var ids = visibleCells(function (x, r, cc) { return cc === c; });
              return h('th', { scope: 'col', class: 'mx-col' }, h('button', { type: 'button', class: 'mx-head', disabled: ids.length ? null : '',
                title: 'Select the whole column', onclick: function () { toggle(ids, !ids.every(function (id) { return runSel.ids[id]; })); } },
                c.title, c.lossy ? h('span', { class: 'mx-lossy', title: 'changes output', text: '≈' }) : null));
            }))),
          h('tbody', {}, d.rows.map(function (r) {
            var cs = cols.map(function (c) { return cellOf(r, c); }), live = cs.filter(Boolean);
            var why = live.length && live.every(function (x) { return x.state === 'blocked' && x.why === live[0].why; }) ? live[0] : null;
            var ids = visibleCells(function (x, rr) { return rr === r; });
            var head = h('th', { scope: 'row', class: 'mx-model' },
              h('button', { type: 'button', class: 'mx-head', disabled: ids.length ? null : '', title: 'Select the whole row',
                onclick: function () { toggle(ids, !ids.every(function (id) { return runSel.ids[id]; })); } },
                h('span', { class: 'mx-name', text: r.title }), h('span', { class: 'mx-sub', text: r.engine + (r.main ? ' · main model' : '') })));
            if (why) return h('tr', {}, head, h('td', { colspan: String(cols.length), class: 'mx-why' }, 'Can’t run yet: ' + why.why + ' ',
              why.needs_model ? h('a', { href: '#install', text: 'Models' }) : null));
            return h('tr', {}, head, cs.map(cellButton));
          })));
        fill(extraBox, ['quiet', 'planned'].map(function (g) {
          var es = d.extra.filter(function (e) { return e.group === g && e.cell; });
          if (!es.length) return null;
          return h('div', { class: 'stack', style: 'gap:4px' },
            h('h3', { class: 'eyebrow', text: g === 'quiet' ? 'Quiet runs on the main model' : 'Planned experiments' }),
            h('div', { class: 'xtra' }, es.map(function (e) {
              var x = e.cell, can = selectable(x), sel = !!runSel.ids[x.id];
              return h('label', { class: 'xtra-i' + (can ? '' : ' off'), title: e.what },
                h('input', { type: 'checkbox', checked: sel ? '' : null, disabled: can ? null : '', onchange: function () { toggle([x.id], !sel); } }),
                h('span', { class: 'stack', style: 'gap:0;min-width:0' }, h('span', { text: e.title }),
                  h('span', { class: 'hint', text: x.state === 'queued' ? 'queued #' + x.queue_pos : x.state === 'running' ? 'running' : x.state === 'blocked' ? x.why : about(x.est_s) })));
            })));
        }));
        drawBar();
      }
      function drawBar() {
        var list = chosen(), total = list.reduce(function (a, x) { return a + (x.est_s || 0); }, 0);
        var again = list.filter(function (x) { return x.state === 'done'; }).length;
        bar.classList.toggle('on', list.length > 0);
        var whenSel = h('select', { class: 'input', 'aria-label': 'When may it start?', onchange: function () { runSel.when = whenSel.value; } },
          h('option', { value: 'quiet', selected: runSel.when === 'quiet' ? '' : null, text: 'Start on a quiet machine (≥ ' + d.quiet_threshold_gb + ' GB free for ' + Math.round(d.quiet_hold_s / 60) + ' min)' }),
          h('option', { value: 'ready', selected: runSel.when === 'ready' ? '' : null, text: 'Start as soon as the GPU is free' }));
        fill(bar, list.length ? [
          h('div', { class: 'stack', style: 'gap:0' }, h('strong', { class: 'num', text: list.length + ' selected · ' + about(total) }),
            h('span', { class: 'hint', text: again ? again + ' already ran and will be measured again; old answers are kept' : 'Runs one at a time, after anything already queued' })),
          h('div', { class: 'row', style: 'gap:8px' }, whenSel,
            h('button', { type: 'button', class: 'btn', text: 'Clear', onclick: function () { runSel.ids = {}; draw(); } }),
            h('button', { type: 'button', class: 'btn btn-primary', disabled: runSel.pending ? '' : null, text: runSel.pending ? 'Queueing…' : 'Run ' + list.length,
              onclick: function () { run(list, total); } }))]
          : h('span', { class: 'hint', text: 'Click cells to select them: never-run, failed or finished (to run again). Click a model or a column title to select its whole row or column.' }));
      }
      function run(list, total) {
        var ask = total > 3600 || list.length > 10 ? confirmDialog({ eyebrow: 'Run', title: 'Queue ' + list.length + ' benches, ' + about(total) + '?',
          sub: runSel.when === 'quiet' ? 'They wait for a quiet machine, then run one at a time.' : 'They start as soon as the GPU is free, one at a time.',
          confirm: 'Queue ' + list.length, rows: list.slice(0, 8).map(function (x) { return [x.state === 'done' ? 'run again' : CELL_WORD[x.state] || x.state, x.title]; })
            .concat(list.length > 8 ? [['…', (list.length - 8) + ' more']] : []) }) : Promise.resolve(true);
        ask.then(function (ok) {
          if (!ok) return;
          runSel.pending = true; drawBar();
          post('/api/queue/add-selection', { ids: list.map(function (x) { return x.id; }), schedule: runSel.when }).then(function (r) {
            runSel.pending = false; runSel.ids = {};
            toast('Queued ' + r.queued.length + ' job' + (r.queued.length === 1 ? '' : 's') + ' (' + about(total) + ').' + (runSel.when === 'quiet' ? ' They start when the machine is quiet.' : ''), false, ['#queue', 'View queue']);
            onQueued(); drawMatrix(box, onQueued);
          }, function (e) { runSel.pending = false; drawBar(); toast(e.message, true); });
        });
      }
      function shortcut(label, pred) {
        return h('button', { type: 'button', class: 'btn btn-sm', text: label, onclick: function () { toggle(visibleCells(pred), true); } });
      }
      var styleSw = h('div', { class: 'seg', role: 'group', 'aria-label': 'Quality answers' }, d.styles.map(function (st) {
        return h('button', { type: 'button', 'aria-pressed': st === runSel.style ? 'true' : 'false', text: st, onclick: function () {
          runSel.style = st; styleSw.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', b.textContent === st ? 'true' : 'false'); }); draw(); } });
      }));
      fill(box, h('section', { class: 'card stack', style: 'padding:16px 20px;gap:12px', 'aria-labelledby': 'mx-h' },
        h('div', { class: 'row between', style: 'gap:10px 16px;align-items:flex-end' },
          h('div', { class: 'stack', style: 'gap:2px' }, h('h2', { id: 'mx-h', style: 'font-size:19px;line-height:26px;font-weight:600', text: 'Benches' }),
            h('p', { class: 'hint', text: 'Every installed model and bench, with its last result. Select cells, then Run.' })),
          h('div', { class: 'row', style: 'gap:8px' }, h('span', { class: 'hint', text: 'Quality answers' }), styleSw,
            shortcut('Select never run', function (x) { return x.state === 'never' || x.state === 'partial'; }),
            shortcut('Select failed', function (x) { return x.state === 'failed'; }),
            h('button', { type: 'button', class: 'btn btn-sm', text: 'Clear', onclick: function () { runSel.ids = {}; draw(); } }))),
        h('div', { class: 'mx-wrap' }, table),
        d.not_installed.length ? h('p', { class: 'hint' }, d.not_installed.length + ' models not installed (' + d.not_installed.map(function (m) { return m.title; }).join(', ') + '). ',
          h('a', { href: '#install', text: 'Models' })) : null,
        extraBox, bar));
      draw();
      return d;
    });
  }
  function fill(el) { el.textContent = ''; for (var i = 1; i < arguments.length; i++) put(el, arguments[i]); }

  function screenDashboard(main) {
    var requestedHash = location.hash;
    return Promise.all([api('/api/now'), api('/api/queue')]).then(function (res) {
      if (location.hash !== requestedHash) return;
      var current = res[0], queue = res[1];

      function gpuJob() { return current.jobs.filter(function (j) { return j.gpu; })[0]; }

      // -- live column
      var live = h('div', { class: 'live-row', id: 'live-jobs' });
      var tiles = h('div', { class: 'tiles', 'aria-label': 'Summary' });
      function drawTiles() {
        tiles.textContent = '';
        var j = gpuJob(), m = current.machine, p = j && j.progress;
        put(tiles,
          h('div', { class: 'tile' }, h('span', { class: 'eyebrow', text: 'Running now' }),
            h('span', { class: 'big', text: j ? jobParts(j.title).what || j.title : 'Nothing' }),
            h('span', { class: 'hint', text: j ? (p && p.total ? pct(p.done, p.total) + '% · ' : '') + (p && p.eta_s ? 'done ~' + at(p.eta_s) : 'running ' + dur(j.elapsed_s)) : 'GPU free' })),
          h('div', { class: 'tile' }, h('span', { class: 'eyebrow', text: 'Queue' }),
            h('span', { class: 'big num', text: queue.items.length + ' waiting' }),
            h('span', { class: 'hint', text: queue.paused ? 'Paused — nothing starts' : queue.timeline && queue.timeline.total_s != null && queue.items.length ? 'All done ~' + at(queue.timeline.total_s) : 'Runs one at a time' })),
          h('div', { class: 'tile' }, h('span', { class: 'eyebrow', text: 'Machine' }),
            h('span', { class: 'big', text: m.quiet ? 'Quiet' : 'Busy' }),
            h('span', { class: 'hint num', text: f2(m.free_gb, 1) + ' GB RAM free · quiet needs ≥ ' + m.quiet_threshold_gb + ' GB' })));
      }
      function runningCard() {
        var j = gpuJob();
        if (!j) return h('section', { class: 'card live-card', 'aria-labelledby': 'run-h' },
          h('div', { class: 'card-head' }, h('h2', { id: 'run-h', text: 'Running now' }), chip('st-done', 'GPU free')),
          h('p', { class: 'muted', text: queue.items.length ? (queue.paused ? 'The queue is paused, so nothing starts.' : 'The next job starts on its own when its start condition is met.') : 'Nothing is running. Select benches in the grid above and Run.' }));
        var p = j.progress || {}, parts = jobParts(j.title), bench = p.name;
        return h('section', { class: 'card live-card', 'aria-labelledby': 'run-h' },
          h('div', { class: 'card-head' }, h('h2', { id: 'run-h', text: 'Running now' }), j.foreign ? chip('st-blocked', 'Not started by the lab') : chip('st-running', 'Running')),
          h('div', { class: 'stack', style: 'gap:2px' }, h('span', { class: 'job-title', text: j.kind === 'Quality bench' && bench ? 'Quality bench “' + bench + '”' : (parts.what || j.title) }),
            h('span', { class: 'hint', text: j.detail || '' })),
          p.total ? h('div', { class: 'stack', style: 'gap:6px' }, meter(p.done, p.total, 'Benchmark progress'),
            h('div', { class: 'progress-line num' }, h('span', { text: f2(p.done, p.unit ? 1 : 0) + ' of ' + p.total + (p.unit ? ' ' + p.unit : ' answers') + ' · ' + pct(p.done, p.total) + '%' }),
              h('span', { text: p.eta_s ? '~' + dur(p.eta_s) + ' left · done ~' + at(p.eta_s) : 'finishing' }))) : null,
          p.current ? h('p', { class: 'current-case' }, h('span', { class: 'hint', text: 'Now answering ' }), p.current.replace(/__/g, ' · ').replace(/\b(d030t12|d040t12|d030|d050)\b/g, function (c) { return CFG[c]; }),
            p.per_answer_s ? h('span', { class: 'hint', text: ' · ' + p.per_answer_s + ' s per answer' }) : null) : null,
          h('dl', { class: 'kv' }, h('dt', { text: 'Process' }), h('dd', { class: 'num', text: 'PID ' + j.pid + (j.engine_pid ? ' · engine PID ' + j.engine_pid : '') + ' · running ' + dur(j.elapsed_s) })),
          h('div', { class: 'row' },
            bench ? h('a', { class: 'btn btn-sm', href: '#bench/' + encodeURIComponent(bench), text: 'Answers so far' }) : null,
            p.items ? h('details', { class: 'x', style: 'flex-basis:100%' }, h('summary', { text: 'Every case in this bench' }), benchStrip(p)) : null,
            j.stoppable ? h('button', { type: 'button', class: 'btn btn-danger btn-sm', text: 'Stop…', 'aria-label': 'Stop PID ' + j.pid, onclick: function () { stopJob(j); } })
              : h('p', { class: 'hint', text: 'Not started by the lab (e.g. your own Colibri session): the app never stops it.' })));
      }
      function queueCard() {
        var items = queue.items, show = items.slice(0, 6);
        var mine = (launchChoice.last && launchChoice.last.qids) || [];
        return h('section', { class: 'card live-card', 'aria-labelledby': 'q-h' },
          h('div', { class: 'card-head' }, h('h2', { id: 'q-h' }, 'Up next ', h('span', { class: 'count', text: String(items.length) })),
            items.length ? h('button', { type: 'button', class: 'btn btn-sm', text: queue.paused ? 'Resume queue' : 'Pause queue',
              onclick: function () { post('/api/queue/pause', { paused: !queue.paused }).then(refreshLive).catch(function (e) { toast(e.message, true); }); } }) : null),
          queue.paused ? h('div', { class: 'notice notice-warn', role: 'status' }, chip('st-paused', 'Paused'), h('span', { text: 'Nothing queued starts until you resume.' })) : null,
          items.length ? h('ol', { class: 'up-next' }, show.map(function (q, n) {
            var parts = jobParts(q.title), cond = q.only_when_quiet ? chip('st-blocked', 'Waits for quiet') : null;
            return h('li', { class: n === 0 ? 'next' : null, 'aria-current': mine.indexOf(q.qid) >= 0 ? 'true' : null },
              h('span', { class: 'pos', 'aria-label': 'Position ' + (n + 1), text: String(n + 1) }),
              h('div', { style: 'min-width:0' }, h('div', { class: 'job-title' }, parts.what, parts.model ? h('span', { class: 'muted', style: 'font-weight:400', text: ' · ' + parts.model }) : null),
                h('div', { class: 'job-meta' }, parts.detail ? h('span', { text: parts.detail }) : null, cond,
                  h('span', { class: 'num', text: '~' + dur(q.est_s) + (q.starts_in_s != null && !queue.paused ? ' · starts ~' + at(q.starts_in_s) : '') }),
                  mine.indexOf(q.qid) >= 0 ? h('span', { class: 'badge', text: 'just added' }) : null)),
              q.readonly ? h('span', { class: 'hint', title: q.added, text: 'script' }) : h('button', { type: 'button', class: 'icon-btn', 'aria-label': 'Remove ' + q.title + ' from the queue', title: 'Remove from queue',
                onclick: function () { removeQueued(q); } }, svgIcon('M6 6l12 12M18 6L6 18', 14)));
          })) : h('p', { class: 'muted', text: 'Nothing waiting. Queued benchmarks appear here in the order they will run.' }),
          items.length > show.length ? h('a', { href: '#queue', text: 'All ' + items.length + ' queued jobs, reorder and logs' }) : h('a', { href: '#queue', text: 'Reorder and view logs' }));
      }
      function removeQueued(q) {
        confirmDialog({ eyebrow: 'Queue', title: 'Remove from the queue?', confirm: 'Remove', danger: true,
          rows: [['Job', q.title], ['Estimated time', '~' + dur(q.est_s)]], note: 'Nothing is deleted: saved answers stay, and you can queue it again later.' })
          .then(function (ok) { if (ok) post('/api/queue/remove', { qid: q.qid }).then(function () { toast('Removed from the queue: ' + q.title); return refreshLive(); }).catch(function (e) { toast(e.message, true); }); });
      }
      function finishedSection() {
        var hist = (queue.jobs || []).filter(function (j) { return j.status !== 'running'; }).slice(0, 6);
        var outcome = function (j) {
          if (j.status === 'failed') return chip('st-failed', 'Failed' + (j.exit != null ? ' · exit ' + j.exit : ''));
          if (j.status === 'finished') return chip('st-waiting', 'Ended · no exit code');
          return chip('st-done', 'Done');
        };
        return section('Recently finished', h('a', { href: '#results', text: 'Measured results' }),
          hist.length ? table(['Job', 'Model', 'Started', 'Outcome', ''], hist.map(function (j) {
            var parts = jobParts(j.title);
            return h('tr', {}, td(h('div', { class: 'stack', style: 'gap:0' }, h('strong', { text: parts.what || j.title }), parts.detail ? h('span', { class: 'hint', text: parts.detail }) : null)),
              td(parts.model || '—'), td(h('span', { class: 'num', style: 'white-space:nowrap', text: j.started })), td(outcome(j)),
              td(h('div',{class:'row'},resumeButton(j,queue.items),j.kind === 'bench' && j.args && j.args.name ? h('a', { href: '#bench/' + encodeURIComponent(j.args.name), text: 'Answers' }) : h('a', { href: '#queue', text: 'Log' }))));
          }), 'Recently finished jobs') : empty('Finished benchmarks appear here.'));
      }
      function renderLive() {
        setGpu(current); drawTiles();
        live.textContent = '';
        put(live, runningCard(), queueCard());
        fin.replaceWith(fin = finishedSection());
      }
      var refreshing = false;
      function refreshLive() {
        if (refreshing) return Promise.resolve(); refreshing = true;
        return Promise.all([api('/api/now'), api('/api/queue')]).then(function (r) {
          current = r[0]; queue = r[1]; renderLive();
          var key = queue.items.length + '|' + ((gpuJob() || {}).pid || '');
          if (key !== lastQueue) { lastQueue = key; drawMatrix(matrix, refreshLive); }   // a job started or ended: cells changed
        })
          .catch(function (e) { toast('Live status could not update: ' + e.message, true); }).finally(function () { refreshing = false; });
      }

      var fin = h('div');
      var matrix = h('div', { id: 'run-matrix' });
      put(main, header('Status and bench grid', 'Every bench for every model in one grid, including the GLM engine tests. For the usual case, use Run a benchmark. Jobs run one at a time, in order.'),
        tiles, matrix, live, fin);
      var lastQueue = queue.items.length + '|' + ((gpuJob() || {}).pid || '');
      drawMatrix(matrix, refreshLive);
      renderLive();
      timer = setInterval(function () { if (main.isConnected && !document.querySelector('.scrim') && !document.querySelector('#live-jobs details[open]')) refreshLive(); }, 5000);
    });
  }


  // ---------- v2 screens: Compare, Run, task pages, guide (2026-11 redesign; styles under .v2 in lab.css) ----------
  var PLAIN = { exact: ['Thinking off', 'exact'], native: ['Own thinking', 'native'], 'native-long': ['Own thinking, room to finish', 'native-long'],
                d030: ['Engine shortcut · skip 0.3', 'd030'], d050: ['Engine shortcut · skip 0.5', 'd050'], d030t12: ['Engine shortcut · skip 0.3 · 12 threads', 'd030t12'],
                d040t12: ['Engine shortcut · skip 0.4 · 12 threads', 'd040t12'], off: ['Thinking off', 'off'], medium: ['Own thinking', 'medium'] };
  var GLOSSARY = [
    ['Thinking off', 'exact', 'Answers straight away at temperature 0 with a short answer limit. Repeatable: the same run gives the same answer.'],
    ['Own thinking', 'native · native-long', 'The model’s default thinking and sampling, with 4,096 / 12,000 tokens of room. One sample, so it varies a little between runs.'],
    ['As written / Brief', 'normal · terse', 'The prompt unchanged, or with “answer as briefly as possible” added.'],
    ['Engine shortcut', 'skip 0.3 · d030t12', 'GLM engine settings that skip some expert work for speed. They change the output, so they carry the hatched tag.'],
    ['Correct / Solved', '', 'Share of prompts graded correct. For code, the hidden tests passed.'],
    ['Answer time', '', 'Seconds from sending the prompt to the last word.'],
    ['Reading time', 'prefill', 'Seconds the model spent reading the prompt before writing (was “Prompt read”).'],
    ['Writing speed', 'decode tok/s', 'Tokens written per second once it starts answering (was “Speed”).'],
    ['Same as thinking off', '', 'How many answers match the thinking-off answer word for word. It matters for engine shortcuts, where a change means quality loss.'],
    ['Cut off', 'truncated', 'The answer hit its token limit before finishing.']
  ];
  function plain(config) {
    var p = PLAIN[config] || [config, ''];
    return h('span', {}, h('span', { class: 'plain', text: p[0] }), p[1] && p[1] !== p[0] ? h('span', { class: 'code-name', text: p[1] }) : null);
  }
  function helpBubble(label, text) {
    var tip = h('span', { class: 'tip', role: 'tooltip', hidden: '', text: text });
    var b = h('button', { type: 'button', class: 'help-btn', 'aria-label': label, 'aria-expanded': 'false', text: '?', onclick: function (e) {
      e.stopPropagation(); var open = tip.hasAttribute('hidden'); if (open) tip.removeAttribute('hidden'); else tip.setAttribute('hidden', '');
      b.setAttribute('aria-expanded', String(open));
    } });
    return h('span', { class: 'help' }, b, tip);
  }
  function glossaryPanel(open) {
    return h('div', { class: 'v2' }, h('details', { class: 'x', open: open ? '' : null }, h('summary', { text: 'What do these numbers mean?' }),
      h('div', { class: 'inner' }, h('dl', { class: 'gloss' }, GLOSSARY.map(function (g) {
        return h('div', {}, h('dt', {}, g[0], g[1] ? h('code', { text: g[1] }) : null), h('dd', { text: g[2] }));
      })))));
  }
  function shortName(m) { var s = String(m).split(':'); return s[0].charAt(0).toUpperCase() + s[0].slice(1) + (s[1] ? ' ' + s[1].replace(/-mlx$/, '').toUpperCase() : ''); }
  function hashParams() { var q = (location.hash.split('?')[1] || ''); return new URLSearchParams(q); }
  function signif(gap, total) {
    if (gap === 0) return ['No difference', 'noise'];
    if (gap <= 1 || total <= 8 && gap <= 2) return [gap + ' task' + (gap > 1 ? 's' : '') + ' · within noise', 'noise'];
    if (gap <= 3) return ['Small lead · ' + gap + ' tasks', 'clear'];
    return ['Clear lead · ' + gap + ' tasks', 'clear'];
  }
  function perTime(c, agentic) {
    if (!c) return '';
    return agentic ? f2((c.per_repo_s || 0) / 60, 1) + ' min per repo' : (c.answer_s == null ? '' : (c.answer_s < 10 ? f2(c.answer_s, 1) : f2(c.answer_s, 0)) + ' s per answer');
  }
  function timeOf(c, agentic) { return c ? (agentic ? c.per_repo_s : c.answer_s) : null; }

  function screenCompare(main) {
    main.classList.add('v2');
    var params = hashParams(), chosen = (params.get('models') || '').split(',').filter(Boolean);
    return api('/api/compare?models=' + encodeURIComponent(chosen.join(','))).then(function (d) {
      var avail = d.available.map(function (a) { return a.model; });
      if (!chosen.length) {   // default: the two models with the most coding and agentic results
        chosen = d.available.slice().sort(function (a, b) { return b.has.length - a.has.length; }).slice(0, 2).map(function (a) { return a.model; });
        if (['qwen3.8:27b-mlx', 'gemma4:26b-mlx'].every(function (m) { return avail.indexOf(m) >= 0; })) chosen = ['qwen3.8:27b-mlx', 'gemma4:26b-mlx'];
        if (chosen.length) return api('/api/compare?models=' + encodeURIComponent(chosen.join(','))).then(draw);
      }
      return draw(d);
    });
    function draw(d) {
      var models = d.models, keys = ['key-a', 'key-b', 'key-c', 'key-d'];
      function go(list) { location.hash = '#compare?models=' + encodeURIComponent(list.join(',')); }
      var addSel = h('select', { class: 'input', id: 'add-model', onchange: function () { if (addSel.value) go(models.concat([addSel.value])); } },
        h('option', { value: '', text: '+ Add a model…' }), d.available.filter(function (a) { return models.indexOf(a.model) < 0; }).map(function (a) {
          return h('option', { value: a.model, text: a.model + ' · ' + a.has.join(', ') });
        }));
      var bar = h('div', { class: 'model-bar', role: 'group', 'aria-label': 'Models compared' }, models.map(function (m, i) {
        return h('span', { class: 'model-pill' }, h('span', { class: 'key ' + keys[i], 'aria-hidden': 'true' }), m,
          h('button', { type: 'button', 'aria-label': 'Remove ' + m, text: '×', onclick: function () { go(models.filter(function (x) { return x !== m; })); } }));
      }), models.length < 4 ? [h('label', { class: 'sr-only', for: 'add-model', text: 'Add a model' }), addSel] : null);
      put(main, h('header', { class: 'head' }, h('div', { class: 'stack', style: 'gap:4px' }, h('span', { class: 'eyebrow', text: 'Compare models' }),
          h('h1', { text: 'Which model is better for coding?' }),
          h('p', { class: 'muted', text: 'Pick two or more models. Each row is one family of tests; each number is how many tasks the model solved, from one run per task.' })),
        h('a', { class: 'btn', href: '#run?models=' + encodeURIComponent(models.join(',')), text: 'Run the missing benches' })), bar);
      if (models.length < 1 || !d.rows.length) {
        put(main, empty('No comparable results for these models yet. Run the coding bench for them first.', h('a', { class: 'btn btn-primary', href: '#run', text: 'Run a benchmark' })));
        return;
      }
      var A = models[0], B = models[1], coding = d.rows.filter(function (r) { return r.family === 'coding'; })[0];
      if (A && B && coding) put(main, verdictBlock(coding, d.rows, A, B));
      put(main, scorecard(d.rows, models), h('div', { class: 'well' }, h('h2', { text: 'How sure is this?' }),
        h('p', { style: 'font-size:14px;max-width:80ch' }, 'Every task ran once per setting. With 18 coding tasks, one task is about 6 points, so a 1-task gap is ',
          h('b', { text: 'within noise' }), ' and a 2–3 task gap is a ', h('b', { text: 'small lead' }), '. A ', h('b', { text: 'clear lead' }),
          ' needs 4 or more tasks, or the same winner in every family. Underlined = better value in that pair. Speed comes from this Mac only.'),
        h('p', { class: 'row', style: 'font-size:14px' }, h('a', { href: '#results', text: 'See every result row' }), h('span', { class: 'muted', text: '·' }),
          h('a', { href: '#results/agentic', text: 'Agentic runs' }), h('span', { class: 'muted', text: '·' }), h('a', { href: '#guide', text: 'Add a test' }))));
    }
    function verdictBlock(coding, rows, A, B) {
      var a = coding.cells[A] || {}, b = coding.cells[B] || {};
      var set = a.own && b.own ? 'own' : 'off', ca = a[set], cb = b[set];
      if (!ca || !cb) return null;
      var gap = ca.solved - cb.solved, lead = gap > 0 ? A : B, slow = ca.answer_s > cb.answer_s ? A : B, fast = slow === A ? B : A;
      var ratio = Math.max(ca.answer_s, cb.answer_s) / Math.max(0.01, Math.min(ca.answer_s, cb.answer_s));
      var s1 = gap === 0 ? shortName(A) + ' and ' + shortName(B) + ' solved the same number of coding tasks' : shortName(lead) + ' solved ' + Math.abs(gap) + ' more coding task' + (Math.abs(gap) > 1 ? 's' : '');
      var s2 = ratio >= 1.15 ? '; ' + shortName(fast) + ' was ' + f2(ratio, 1) + '× faster.' : ', at about the same speed.';
      var sg = signif(Math.abs(gap), ca.total);
      var facts = [];
      rows.forEach(function (r) {
        var x = r.cells[A] || {}, y = r.cells[B] || {}, ag = r.family === 'agentic';
        ['off', 'own'].forEach(function (k) {
          if (!x[k] || !y[k]) return;
          var g = x[k].solved - y[k].solved;
          if (g === 0 && r.family !== 'coding' && !ag) return;
          facts.push(h('p', {}, h('b', { text: r.title + ', ' + (k === 'off' ? 'thinking off' : 'own thinking') + ': ' }),
            g === 0 ? 'same score' : shortName(g > 0 ? A : B) + ' +' + Math.abs(g) + (ag ? ' repo' + (Math.abs(g) > 1 ? 's' : '') : ' task' + (Math.abs(g) > 1 ? 's' : '')),
            ', ' + perTime(x[k], ag) + ' vs ' + perTime(y[k], ag) + '.'));
        });
        if (ag && (x.guard || y.guard)) facts.push(h('p', {}, h('b', { text: 'Agentic coding with the local-model guard: ' }),
          shortName(A) + ' ' + (x.guard ? x.guard.solved + '/' + x.guard.total : 'not run') + ', ' + shortName(B) + ' ' + (y.guard ? y.guard.solved + '/' + y.guard.total : 'not run') + '.'));
      });
      var same = rows.filter(function (r) { return r.family !== 'coding' && r.family !== 'agentic'; }).every(function (r) {
        var x = r.cells[A] || {}, y = r.cells[B] || {};
        return ['off', 'own'].every(function (k) { return !x[k] || !y[k] || x[k].solved === y[k].solved; });
      });
      if (same) facts.push(h('p', {}, h('b', { text: 'Facts, maths, logic, small code, explain: ' }), 'no difference in score.'));
      return h('section', { class: 'v2-verdict', 'aria-label': 'Summary' },
        h('div', { class: 'stack', style: 'gap:8px' }, h('span', { class: 'eyebrow', text: 'In one sentence' }), h('p', { class: 'big', text: s1 + s2 }),
          h('p', { class: 'muted', style: 'font-size:14px', text: 'With ' + (set === 'own' ? 'its own thinking on' : 'thinking off') + ', ' + shortName(A) + ' solved ' + ca.solved + ' of ' + ca.total +
            ' coding tasks and ' + shortName(B) + ' ' + cb.solved + '. ' + (Math.abs(gap) <= 1 ? 'That gap is within noise: one more run could move it by a task either way.' : sg[0] + '.') })),
        h('div', { class: 'facts' }, h('span', { class: 'eyebrow', text: 'Worth it?' }), facts));
    }
    function scorecard(rows, models) {
      var two = models.length === 2;
      var t = h('table', { class: 'v2-score' }, h('caption', { class: 'hint', text: 'Tasks solved per family. Thinking off is repeatable (temperature 0); the model’s own thinking varies a little between runs. Time is the median per answer (per repo for agentic). Quality families use brief answers; coding uses the prompt as written.' }));
      t.appendChild(h('thead', {}, h('tr', {}, h('th', { scope: 'col', rowspan: 2, style: 'vertical-align:bottom', text: 'Test family' }),
        h('th', { scope: 'colgroup', colspan: models.length, class: 'grp' }, 'Thinking off', helpBubble('What is thinking off?', GLOSSARY[0][2])),
        h('th', { scope: 'colgroup', colspan: models.length, class: 'grp sep' }, 'The model’s own thinking', helpBubble('What is the model’s own thinking?', GLOSSARY[1][2])),
        two ? h('th', { scope: 'col', rowspan: 2, class: 'sep', style: 'vertical-align:bottom', text: 'What it means' }) : null),
        h('tr', {}, ['off', 'own'].map(function (k) { return models.map(function (m, i) { return h('th', { scope: 'col', class: i === 0 && k === 'own' ? 'sep' : null, text: shortName(m) }); }); }))));
      var tb = h('tbody');
      rows.forEach(function (r) {
        var ag = r.family === 'agentic', tr = h('tr');
        var hint = ag ? 'repos, the model uses tools' : r.family === 'coding' ? 'tasks, hidden tests' : 'prompts';
        var anyTotal = models.map(function (m) { var c = r.cells[m] || {}; return (c.off || c.own || {}).total; }).filter(Boolean)[0];
        var link = r.family === 'coding' ? '#results' : ag ? '#results/agentic' : null;
        tr.appendChild(h('th', { scope: 'row' }, link ? h('a', { href: link, text: r.title }) : r.title, h('span', { class: 'hint', text: (anyTotal || '') + ' ' + hint })));
        ['off', 'own'].forEach(function (k) {
          var cs = models.map(function (m) { return (r.cells[m] || {})[k]; });
          var bestSolved = Math.max.apply(null, cs.map(function (c) { return c ? c.solved : -1; }));
          var times = cs.map(function (c) { return timeOf(c, ag); }).filter(function (v) { return v != null; });
          var bestTime = times.length > 1 ? Math.min.apply(null, times) : null;
          var unique = cs.filter(function (c) { return c && c.solved === bestSolved; }).length === 1;
          models.forEach(function (m, i) {
            var c = cs[i];
            var cell = !c ? h('span', { class: 'hint', text: 'not run' }) : h('div', { class: 'cell' },
              h('span', { class: 'solved' }, c.solved === bestSolved && unique ? h('b', { class: 'best', text: String(c.solved) }) : String(c.solved), ' ', h('span', { class: 'of', text: '/ ' + c.total })),
              h('span', { class: 'bar' + (i % 2 ? ' b' : '') }, h('span', { style: 'width:' + pct(c.solved, c.total) + '%' })),
              h('span', { class: 'time' }, timeOf(c, ag) === bestTime ? h('span', { class: 'best', text: perTime(c, ag) }) : perTime(c, ag)),
              ag && c.runs > 1 ? h('span', { class: 'note', text: c.runs + ' runs: ' + c.each.join(', ') + ' solved' }) : null,
              ag && c.timeouts ? h('span', { class: 'note', text: c.timeouts + ' timed out' }) : null,
              !ag && c.cut_off ? h('span', { class: 'note', text: c.cut_off + ' cut off' }) : null,
              r.family === 'coding' && c.bench ? h('a', { class: 'note', href: '#bench/' + encodeURIComponent(c.bench) + '?grade=false', text: 'failures' }) : null,
              ag && c.names ? h('a', { class: 'note', href: '#agentic/' + encodeURIComponent(c.names[c.names.length - 1]), text: 'repos' }) : null);
            tr.appendChild(h('td', { class: i === 0 && k === 'own' ? 'sep' : null, 'data-label': shortName(m) + ' · ' + (k === 'off' ? 'thinking off' : 'own thinking') }, cell));
          });
        });
        if (two) {
          var x = r.cells[models[0]] || {}, y = r.cells[models[1]] || {}, gaps = [], parts = [];
          ['off', 'own'].forEach(function (k) {
            if (!x[k] || !y[k]) return;
            gaps.push(Math.abs(x[k].solved - y[k].solved));
            var g = x[k].solved - y[k].solved, tx = timeOf(x[k], ag), ty = timeOf(y[k], ag);
            parts.push((k === 'off' ? 'Thinking off: ' : 'Own thinking: ') + (g === 0 ? 'same' : shortName(g > 0 ? models[0] : models[1]) + ' +' + Math.abs(g)) +
              (tx && ty && Math.max(tx, ty) / Math.min(tx, ty) >= 1.15 ? ', ' + shortName(tx < ty ? models[0] : models[1]) + ' ' + f2(Math.max(tx, ty) / Math.min(tx, ty), 1) + '× faster' : ''));
          });
          var maxGap = gaps.length ? Math.max.apply(null, gaps) : null, sg = maxGap == null ? null : signif(maxGap, (x.off || x.own || {}).total || 0);
          var guard = ag && (x.guard || y.guard) ? 'With the local-model guard: ' + shortName(models[0]) + ' ' + (x.guard ? x.guard.solved + '/' + x.guard.total : '—') + ', ' + shortName(models[1]) + ' ' + (y.guard ? y.guard.solved + '/' + y.guard.total : '—') + '.' : null;
          tr.appendChild(h('td', { class: 'sep diffcell' }, h('p', { class: 'diff' }, parts.map(function (p) { return [p, h('br')]; }), guard ? [guard, h('br')] : null,
            sg ? h('span', { class: 'sig ' + sg[1], text: sg[0] }) : h('span', { class: 'hint', text: 'Run both models to compare' }))));
        }
        tb.appendChild(tr);
      });
      t.appendChild(tb);
      return h('div', { class: 'table-wrap' }, t);
    }
  }

  // Run a benchmark: models, then tests, then how the model answers; the plan shows the cost before anything is queued.
  function screenRun(main) {
    main.classList.add('v2');
    var params = hashParams();
    return Promise.all([api('/api/bench-catalog'), api('/api/queue'), api('/api/now')]).then(function (res) {
      var cat = res[0], queue = res[1], now = res[2];
      var byId = {}; cat.items.forEach(function (i) { byId[i.id] = i; });
      var models = cat.groups.filter(function (g) { return g.kind === 'model' && (g.engine === 'Ollama' || (g.main && !g.install)); });
      var sel = { models: {}, tests: { coding: true }, off: true, own: true, style: 'normal', guard: false, again: false };
      (params.get('models') || '').split(',').filter(Boolean).forEach(function (m) { sel.models['ollama:' + m] = true; });
      var hasGuard = cat.items.some(function (i) { return /:guard$/.test(i.id); });
      var TESTS = [
        ['coding', 'Coding', '18 coding tasks (algorithms, parsing, bug fixes, speed), checked by hidden tests.', 'about 5–30 min per model and setting'],
        ['agentic', 'Agentic coding', '5 small repositories the model fixes or extends with its own tools in pi, in a sandbox. Checked by hidden tests.', 'about 5–60 min per model and setting'],
        ['quality', 'Quality', '24 everyday prompts: facts, maths, logic, small code, explanations.', 'a few minutes per model and setting']];
      function idsFor(g, test, mode) {
        var m = g.id.replace(/^(ollama|model):/, ''), ollama = g.engine === 'Ollama';
        if (test === 'coding') return ollama ? ['coding:' + m + ':' + (mode === 'off' ? 'exact' : 'native-long')] : [];
        if (test === 'agentic') return ollama ? ['agentic:' + m + ':' + (mode === 'off' ? 'off' : 'medium') + (sel.guard ? ':guard' : '')] : [];
        if (test === 'quality') return ollama ? ['ollama:' + m + ':' + (mode === 'off' ? 'exact' : 'native') + ':' + sel.style] : mode === 'off' ? ['quality:' + m + ':exact:' + sel.style] : [];
        return [];
      }
      function plan() {
        var chosen = [], skipped = [], again = [];
        models.forEach(function (g) {
          if (!sel.models[g.id]) return;
          TESTS.forEach(function (t) {
            if (!sel.tests[t[0]]) return;
            ['off', 'own'].forEach(function (mode) {
              if (!sel[mode]) return;
              idsFor(g, t[0], mode).forEach(function (id) {
                var it = byId[id];
                if (!it) skipped.push([g.title + ' · ' + t[1] + ' · ' + (mode === 'off' ? 'thinking off' : 'own thinking'), 'not available for this model']);
                else if (!it.available) skipped.push([g.title + ' · ' + it.title, it.why_not]);
                else if (it.complete && !sel.again) again.push(it);
                else chosen.push(it);
              });
            });
          });
        });
        return { chosen: chosen, skipped: skipped, done: again };
      }
      var planBox = h('aside', { class: 'plan', 'aria-labelledby': 'plan-h' });
      function drawPlan() {
        var p = plan(), est = p.chosen.reduce(function (s, i) { return s + (i.est_s || 0); }, 0);
        var jobs = {}; p.chosen.forEach(function (i) { jobs[i.kind === 'coding' ? 'coding:' + i.job.args.ollama_model : i.id] = 1; });
        var nJobs = Object.keys(jobs).length, waiting = (queue.items || []).length;
        var queuedS = (queue.items || []).reduce(function (s, q) { return s + (q.est_s || 0); }, 0);
        var running = (now.jobs || []).filter(function (j) { return j.gpu; })[0], runLeft = running && running.progress ? running.progress.eta_s || 0 : 0;
        var startIn = queuedS + runLeft;
        var saved = p.chosen.reduce(function (s, i) { return s + (i.done || 0); }, 0), total = p.chosen.reduce(function (s, i) { return s + (i.total || 0); }, 0);
        planBox.textContent = '';
        put(planBox, h('span', { class: 'eyebrow', text: 'The plan' }),
          h('h2', { id: 'plan-h', style: 'font-size:20px;line-height:26px', text: nJobs ? nJobs + ' job' + (nJobs > 1 ? 's' : '') + ' to queue' : 'Nothing chosen yet' }),
          h('dl', {}, [['Jobs', String(nJobs)], ['Estimated time', est ? 'about ' + dur(est) : '—'], ['Already saved', total ? saved + ' of ' + total + ' answers' : '—'],
            ['Queue position', waiting ? 'after ' + waiting + ' job' + (waiting > 1 ? 's' : '') : running ? 'after the running job' : 'starts now'],
            ['Expected start', nJobs ? at(startIn) : '—'], ['Expected end', nJobs ? at(startIn + est) : '—']].map(function (x) { return [h('dt', { text: x[0] }), h('dd', { text: x[1] })]; })),
          p.chosen.length ? h('ol', {}, p.chosen.map(function (i) { return h('li', { text: (i.group.replace(/^(ollama|model):/, '')) + ' · ' + i.title + (i.complete ? ' · run again' : '') + ' · ~' + dur(i.est_s) }); })) : null,
          p.done.length ? h('p', { class: 'hint', text: p.done.length + ' already finished and left out. Tick “Run finished ones again” to measure them afresh.' }) : null,
          p.skipped.length ? h('details', { class: 'x' }, h('summary', { text: p.skipped.length + ' cannot be queued' }), h('div', { class: 'inner' },
            h('ul', { class: 'hint' }, p.skipped.map(function (s) { return h('li', { text: s[0] + ': ' + s[1] }); })))) : null,
          h('p', { class: 'hint', text: 'Runs one at a time on the GPU. One run per task: treat a 1-task gap as noise.' }),
          h('button', { type: 'button', class: 'btn btn-primary btn-lg', disabled: nJobs ? null : '', text: nJobs ? 'Queue ' + nJobs + ' job' + (nJobs > 1 ? 's' : '') : 'Choose models and tests', onclick: function (e) {
            e.target.disabled = true;
            post('/api/queue/add-selection', { ids: p.chosen.map(function (i) { return i.id; }) }).then(function (r) {
              toast('Queued ' + r.queued.length + ' job' + (r.queued.length > 1 ? 's' : '') + '.' + (r.paused ? ' The queue is paused.' : ''), false, ['#queue', 'See the queue']);
              route();
            }, function (er) { e.target.disabled = false; toast(er.message, true); });
          } }));
      }
      function pick(on, input, title, what, meta, disabled) {
        var l = h('label', { class: 'pick' + (on ? ' on' : '') + (disabled ? ' off-limits' : '') }, input, h('span', {}, title), what ? h('span', { class: 'what', text: what }) : null,
          meta && meta.length ? h('span', { class: 'meta' }, meta.map(function (x) { return h('span', { text: x }); })) : null);
        input.addEventListener('change', function () { l.classList.toggle('on', input.checked); });
        return l;
      }
      function box(checked, onchange, label) {
        var i = h('input', { type: 'checkbox', checked: checked ? '' : null, 'aria-label': label || null });
        i.addEventListener('change', function () { onchange(i.checked); drawPlan(); drawCounts(); });
        return i;
      }
      function haveText(g) {
        var mine = cat.items.filter(function (i) { return i.group === g.id && (i.kind === 'coding' || i.kind === 'agentic'); });
        var c = mine.filter(function (i) { return i.kind === 'coding'; }), a = mine.filter(function (i) { return i.kind === 'agentic' && !/:guard$/.test(i.id); });
        var st = function (list) { return !list.length ? null : list.every(function (i) { return i.complete; }) ? 'done' : list.some(function (i) { return i.done; }) ? 'partly done' : 'missing'; };
        return [g.engine === 'Ollama' ? 'Ollama' : 'GLM engine', c.length ? 'Coding ' + st(c) : 'Quality only', a.length ? 'Agentic ' + st(a) : null].filter(Boolean);
      }
      var counts = {};
      function drawCounts() {
        counts.m.textContent = Object.keys(sel.models).filter(function (k) { return sel.models[k]; }).length + ' chosen';
        counts.t.textContent = Object.keys(sel.tests).filter(function (k) { return sel.tests[k]; }).length + ' chosen';
        counts.s.textContent = (sel.off && sel.own) ? 'both' : sel.off ? 'thinking off' : sel.own ? 'own thinking' : 'none';
      }
      counts.m = h('span', { class: 'hint' }); counts.t = h('span', { class: 'hint' }); counts.s = h('span', { class: 'hint' });
      function step(n, id, title, count, body) {
        return h('section', { class: 'v2-step', 'aria-labelledby': id }, h('span', { class: 'v2-step-n', 'aria-hidden': 'true', text: String(n) }),
          h('div', { class: 'step-body' }, h('div', { class: 'row between' }, h('h2', { id: id, text: title }), count), body));
      }
      var running = (now.jobs || []).filter(function (j) { return j.gpu; })[0];
      put(main, h('header', { class: 'head' }, h('div', { class: 'stack', style: 'gap:4px' }, h('span', { class: 'eyebrow', text: 'Run a benchmark' }),
          h('h1', { text: 'Start a run in three steps' }),
          h('p', { class: 'muted', text: 'Choose models, then tests, then how the model should answer. The plan shows how long it takes before you queue anything.' })),
        h('a', { class: 'btn', href: '#dashboard', text: 'All benches (grid)' })),
        h('section', { class: 'tiles', 'aria-label': 'Lab status' },
          h('div', { class: 'tile' }, h('span', { class: 'hint', text: 'Running now' }), h('span', { class: 'v', text: running ? jobParts(running.title).what : 'Nothing' }),
            running && running.progress ? meter(running.progress.done || 0, running.progress.total || 1, 'Progress of the running job') : null,
            h('span', { class: 'hint', text: running ? running.title : 'The GPU is free.' })),
          h('div', { class: 'tile' }, h('span', { class: 'hint', text: 'Up next' }), h('span', { class: 'v', text: (queue.items || []).length + ' job' + ((queue.items || []).length === 1 ? '' : 's') }),
            h('a', { class: 'hint', href: '#queue', text: 'Queue and logs' })),
          h('div', { class: 'tile' }, h('span', { class: 'hint', text: 'Compare' }), h('span', { class: 'v', text: 'Results' }), h('a', { class: 'hint', href: '#compare', text: 'Compare models' }))),
        h('div', { class: 'run-layout' }, h('div', { class: 'v2-steps' },
          step(1, 's1', 'Choose models', counts.m, h('fieldset', { class: 'pick-grid' }, h('legend', { class: 'sr-only', text: 'Models' }), models.map(function (g) {
            return pick(sel.models[g.id], box(sel.models[g.id], function (v) { sel.models[g.id] = v; }), h('b', { class: 'mono', style: 'font-size:13px', text: g.title }), null, haveText(g));
          }))),
          step(2, 's2', 'Choose tests', counts.t, [h('fieldset', { class: 'stack', style: 'gap:8px' }, h('legend', { class: 'group-label', text: 'Compare models for real work' }),
            h('div', { class: 'pick-grid' }, TESTS.map(function (t) {
              return pick(sel.tests[t[0]], box(sel.tests[t[0]], function (v) { sel.tests[t[0]] = v; }), h('b', { text: t[1] }), t[2], [t[3]]);
            }))),
            h('details', { class: 'x' }, h('summary', { text: 'Make GLM faster (engine tests)' }), h('div', { class: 'inner' },
              h('p', { class: 'hint', text: 'Speed reference (~10 min), quiet comparison (~45 min), RAM sweep (~10 min) and thread sweep (~15 min) are for the GLM engine only. ' }),
              h('a', { href: '#dashboard', text: 'Open the full bench grid' })))]),
          step(3, 's3', 'How should the model answer?', counts.s, [h('fieldset', { class: 'pick-grid' }, h('legend', { class: 'sr-only', text: 'Answer settings' }),
            pick(sel.off, box(sel.off, function (v) { sel.off = v; }), [h('b', { text: 'Thinking off' }), ' ', h('code', { class: 'muted', text: 'exact · off' })], 'Answers straight away, temperature 0. Repeatable: the same run gives the same answer.', ['Fast']),
            pick(sel.own, box(sel.own, function (v) { sel.own = v; }), [h('b', { text: 'The model’s own thinking' }), ' ', h('code', { class: 'muted', text: 'native-long · medium' })], 'The model thinks first, with its default sampling and room to finish (12,000 tokens). Varies a little between runs.', ['About 3–6× slower']),
            hasGuard ? pick(sel.guard, box(sel.guard, function (v) { sel.guard = v; }), h('b', { text: 'Use the local-model guard (agentic)' }), 'Loads pi-core’s guard: request fixes, repair of tool calls written as text, nudges and a stall watch. Results go to a separate “-guard” run.', ['Agentic coding only']) : null,
            pick(sel.again, box(sel.again, function (v) { sel.again = v; }), h('b', { text: 'Run finished ones again' }), 'Measure tests that already have results afresh. Earlier results are kept under attempts/.', null)),
            h('details', { class: 'x' }, h('summary', { text: 'Prompt style for Quality · ' + (sel.style === 'normal' ? 'As written' : 'Brief') }), h('div', { class: 'inner' },
              h('div', { class: 'row' }, [['normal', 'As written'], ['terse', 'Ask for brief answers']].map(function (o) {
                var r = h('input', { type: 'radio', name: 'run-style', value: o[0], checked: sel.style === o[0] ? '' : null, onchange: function () { sel.style = o[0]; drawPlan(); } });
                return h('label', { class: 'row', style: 'gap:6px' }, r, o[1]);
              })),
              h('p', { class: 'hint', text: '“As written” sends the prompt unchanged (normal). “Brief” adds “answer as briefly as possible” (terse). Coding and agentic always use the prompt as written.' })))])),
        planBox));
      drawCounts(); drawPlan();
    });
  }

  var REASONS = [['failed-test', 'Failed test'], ['too-slow', 'Too slow'], ['cut-off', 'Cut off at token limit'], ['no-code', 'No code found'], ['crashed', 'Crashed']];
  function screenTaskCoding(main, bench, id) {
    main.classList.add('v2');
    var params = hashParams();
    return api('/api/coding-task?bench=' + encodeURIComponent(bench) + '&id=' + encodeURIComponent(id)).then(function (d) {
      var configs = d.answers.map(function (a) { return a.config; });
      var cfg = params.get('config') && configs.indexOf(params.get('config')) >= 0 ? params.get('config') : (d.answers.filter(function (a) { return a.correct === false; })[0] || d.answers[0] || {}).config;
      var a = d.answers.filter(function (x) { return x.config === cfg; })[0];
      var base = '#task/coding/' + encodeURIComponent(bench) + '/';
      put(main, h('nav', { class: 'crumbs', 'aria-label': 'Breadcrumb' }, h('a', { href: '#results', text: 'Results' }), '›', h('a', { href: '#bench/' + encodeURIComponent(bench), text: 'Coding' }), '›',
          h('span', { text: d.model || bench }), '›', h('span', { 'aria-current': 'page', text: 'Task ' + d.index + ' of ' + d.count })),
        h('header', { class: 'head' }, h('div', { class: 'stack', style: 'gap:4px' }, h('span', { class: 'eyebrow' }, 'Coding task · ', h('span', { class: 'mono', text: d.id })),
          h('h1', { text: cap(d.id.replace(/^code-/, '').replace(/-/g, ' ')) + (d.area ? ' · ' + d.area : '') })),
          h('div', { class: 'row' }, d.prev ? h('a', { class: 'btn btn-sm', href: base + d.prev + (cfg ? '?config=' + cfg : ''), text: '← Previous' }) : null,
            d.next ? h('a', { class: 'btn btn-sm', href: base + d.next + (cfg ? '?config=' + cfg : ''), text: 'Next →' }) : null)),
        h('div', { class: 'row between' }, h('div', { class: 'v2-seg', role: 'group', 'aria-label': 'Setting' }, d.answers.map(function (x) {
          return h('a', { href: base + d.id + '?config=' + x.config, 'aria-current': x.config === cfg ? 'true' : 'false', text: (PLAIN[x.config] || [x.config])[0] + (x.correct ? ' ✓' : x.correct === false ? ' ✗' : '') });
        }))));
      if (!a) { put(main, empty('No saved answer for this task yet.')); return; }
      var pass = a.correct === true;
      put(main, h('section', { class: 'grade ' + (pass ? 'pass' : 'fail'), 'aria-labelledby': 'g-h' },
        h('span', { class: 'chip ' + (pass ? 'st-done' : 'st-failed'), style: 'background:var(--surface)', text: pass ? 'Solved' : 'Not solved' }),
        h('div', { class: 'why' }, h('h2', { id: 'g-h', text: pass ? 'Passed every hidden test' : (REASONS.filter(function (r) { return r[0] === a.reason; })[0] || [0, 'Not solved'])[1] }),
          !pass && a.detail.length ? h('pre', { class: 'code', 'aria-label': 'Why it failed', text: a.detail.join('\n') }) : null,
          !pass ? h('div', { class: 'reasons', 'aria-label': 'Possible failure reasons' }, REASONS.map(function (r) { return h('span', { class: 'reason' + (r[0] === a.reason ? ' on' : ''), text: r[1] }); })) : null,
          a.regrade_note ? h('p', { class: 'hint', text: 'Regraded: ' + a.regrade_note }) : null)),
        h('div', { class: 'two' },
          h('section', { class: 'stack', 'aria-labelledby': 'ins-h' }, h('h2', { id: 'ins-h', text: 'What the model was asked' }),
            h('div', { class: 'well', style: 'font-size:14px;line-height:21px;white-space:pre-wrap', text: d.prompt }),
            h('dl', { class: 'stats' }, [['Answer time', f2(a.answer_s, 0), 's'], ['Thinking', a.thinking_chars == null ? '—' : Number(a.thinking_chars).toLocaleString(), 'chars'],
              ['Answer length', a.output_tokens == null ? '—' : Number(a.output_tokens).toLocaleString(), 'tokens'], ['Writing speed', f2(a.tok_s, 1), 'tok/s'], ['Cut off', a.truncated ? 'Yes' : 'No', '']].map(function (x) {
              return h('div', {}, h('dt', { text: x[0] }), h('dd', {}, x[1], x[2] ? h('small', { text: ' ' + x[2] }) : null));
            }))),
          h('section', { class: 'stack', 'aria-labelledby': 'ans-h' }, h('div', { class: 'row between' }, h('h2', { id: 'ans-h', text: 'The model’s code' }),
              h('a', { class: 'hint', href: '#bench/' + encodeURIComponent(bench) + '?config=' + cfg, text: 'All answers' })),
            h('pre', { class: 'code', text: a.code || '(no code)' }), h('p', { class: 'hint', text: 'Code taken from the reply; the full reply is in the bench folder’s .log file.' }))),
        h('details', { class: 'x' }, h('summary', { text: 'The hidden tests' }), h('div', { class: 'inner' }, h('pre', { class: 'code', text: d.tests }))));
    });
  }

  function diffView(text) {
    return h('pre', { class: 'code', 'aria-label': 'Changes' }, (text || '(no changes)').split('\n').map(function (l) {
      return h('span', { class: /^\+(?!\+\+)/.test(l) ? 'add' : /^-(?!--)/.test(l) ? 'del' : 'ctx', text: l || ' ' });
    }));
  }
  function screenAgenticTask(main, name, task) {
    main.classList.add('v2');
    return api('/api/agentic-task?name=' + encodeURIComponent(name) + '&task=' + encodeURIComponent(task)).then(function (d) {
      var r = d.result, base = '#task/agentic/' + encodeURIComponent(name) + '/';
      var mmss = function (s) { return s == null ? '—' : Math.floor(s / 60) + ':' + ('0' + Math.round(s % 60)).slice(-2); };
      var g = r.guard || {};
      put(main, h('nav', { class: 'crumbs', 'aria-label': 'Breadcrumb' }, h('a', { href: '#results/agentic', text: 'Results' }), '›', h('a', { href: '#agentic/' + encodeURIComponent(name), text: 'Agentic coding' }), '›',
          h('span', { text: (r.model || '') + ' · thinking ' + r.thinking + (r.guard ? ' · guard' : '') }), '›', h('span', { 'aria-current': 'page', text: 'Repo ' + d.index + ' of ' + d.count })),
        h('header', { class: 'head' }, h('div', { class: 'stack', style: 'gap:4px' }, h('span', { class: 'eyebrow' }, 'Agentic task · ', h('span', { class: 'mono', text: d.task })), h('h1', { text: cap(d.area) })),
          h('div', { class: 'row' }, d.prev ? h('a', { class: 'btn btn-sm', href: base + d.prev, text: '← Previous' }) : null, d.next ? h('a', { class: 'btn btn-sm', href: base + d.next, text: 'Next →' }) : null)),
        h('section', { class: 'grade ' + (r.solved ? 'pass' : 'fail'), 'aria-labelledby': 'g-h' },
          h('span', { class: 'chip ' + (r.solved ? 'st-done' : 'st-failed'), style: 'background:var(--surface)', text: r.solved ? 'Solved' : 'Not solved' }),
          h('div', { class: 'why' }, h('h2', { id: 'g-h', text: r.solved ? 'All ' + r.hidden_total + ' hidden tests passed' : r.timed_out ? 'Timed out' : r.hidden_total == null ? 'The hidden tests did not finish' : r.hidden_passed + ' of ' + r.hidden_total + ' hidden tests passed' }),
            h('p', { style: 'font-size:14px', text: 'Finished in ' + mmss(r.wall_s) + ' with ' + r.tool_calls + ' tool calls. ' + (r.original_tests_changed ? 'It changed the repo’s original tests. ' : 'It did not change the repo’s original tests. ') +
              (r.tool_calls === 0 ? 'It never called a tool' + (r.final_text && /<tool|call:/.test(r.final_text) ? ' (it wrote a tool call as text instead).' : '.') : '') }),
            d.guard.length || d.adjusted ? h('p', { class: 'hint', text: 'Local-model guard: ' + d.adjusted + ' requests adjusted' + d.guard.map(function (x) { return ', ' + x.event + (x.reason ? ' (' + x.reason + ')' : ''); }).join('') + '.' }) : null)),
        h('dl', { class: 'stats' }, [['Hidden tests', r.hidden_passed == null ? '—' : r.hidden_passed, '/ ' + (r.hidden_total == null ? '—' : r.hidden_total)], ['Time', mmss(r.wall_s), 'min'],
          ['Model time', mmss((r.model_ms || 0) / 1000), 'min'], ['Tool calls', r.tool_calls, ''], ['Tokens written', Number(r.output_tokens || 0).toLocaleString(), ''],
          ['Changed original tests', r.original_tests_changed ? 'Yes' : 'No', '']].map(function (x) { return h('div', {}, h('dt', { text: x[0] }), h('dd', {}, String(x[1]), x[2] ? h('small', { text: ' ' + x[2] }) : null)); })),
        h('section', { class: 'stack', 'aria-labelledby': 'ins-h' }, h('h2', { id: 'ins-h', text: 'What the model was asked' }), h('div', { class: 'well', style: 'font-size:14px;line-height:21px;white-space:pre-wrap', text: d.instruction })),
        h('div', { class: 'two' },
          h('section', { class: 'stack', 'aria-labelledby': 'steps-h' }, h('div', { class: 'row between' }, h('h2', { id: 'steps-h', text: 'Steps the model took' }), h('span', { class: 'hint', text: 'from pi.jsonl' })),
            d.steps.length ? h('ol', { class: 'timeline' }, d.steps.map(function (s, i) {
              return h('li', { class: s.failed ? 'failed' : null }, h('span', { class: 'i', text: String(i + 1) }), h('span', { class: 'tool', text: s.tool + (s.repaired ? ' ↺' : '') }),
                h('span', { class: 'what', title: s.repaired ? 'Repaired by the local-model guard from a tool call written as text' : null }, h('code', { text: s.what })), h('span', { class: 't', text: s.t == null ? '' : mmss(s.t) }));
            })) : h('p', { class: 'hint', text: 'No tool calls.' }),
            r.final_text ? h('div', { class: 'well', style: 'font-size:14px' }, h('span', { class: 'eyebrow', text: 'Its final message' }), h('p', { style: 'white-space:pre-wrap', text: r.final_text })) : null),
          h('section', { class: 'stack', 'aria-labelledby': 'diff-h' }, h('div', { class: 'row between' }, h('h2', { id: 'diff-h', text: 'Files it changed' }),
              h('span', { class: 'hint', text: (d.diff.match(/^\+\+\+ /gm) || []).length + ' files · +' + (d.diff.match(/^\+(?!\+\+)/gm) || []).length + ' −' + (d.diff.match(/^-(?!--)/gm) || []).length })),
            diffView(d.diff), h('h3', { style: 'margin-top:8px', text: 'Hidden test output' }),
            d.hidden_tests.length ? h('ul', { class: 'testlist' }, d.hidden_tests.map(function (t) { return h('li', { class: t.ok ? 'p' : 'f', text: (t.ok ? '✓ ' : '✗ ') + t.name }); })) : null,
            h('details', { class: 'x' }, h('summary', { text: 'Full hidden and visible test output' }), h('div', { class: 'inner' }, h('pre', { class: 'code', text: d.hidden || '(none)' }), h('pre', { class: 'code', text: d.visible || '(none)' }))))));
    });
  }

  function screenAgenticRun(main, name) {
    main.classList.add('v2');
    return api('/api/agentic?name=' + encodeURIComponent(name)).then(function (d) {
      put(main, h('nav', { class: 'crumbs', 'aria-label': 'Breadcrumb' }, h('a', { href: '#results/agentic', text: 'Agentic runs' }), '›', h('span', { 'aria-current': 'page', text: name })),
        header((d.model || name) + ' · thinking ' + d.thinking + (d.guard ? ' · local-model guard' : ''), 'Agentic coding run ' + name + (d.started ? ', started ' + d.started.replace('T', ' ').replace('Z', ' UTC') : '') + '.'),
        table(['Repo', 'What it tests', { t: 'Hidden tests', n: 1 }, { t: 'Time', u: 's', n: 1 }, { t: 'Tool calls', n: 1 }, 'Result'], d.tasks.map(function (t) {
          return h('tr', {}, td(h('a', { href: '#task/agentic/' + encodeURIComponent(name) + '/' + t.task, text: t.task })), td(t.area),
            td(t.missing ? '—' : (t.hidden_passed == null ? '—' : t.hidden_passed) + ' / ' + (t.hidden_total == null ? '—' : t.hidden_total), 'n'), td(t.missing ? '—' : f2(t.wall_s, 0), 'n'), td(t.missing ? '—' : t.tool_calls, 'n'),
            td(t.missing ? h('span', { class: 'hint', text: 'not run' }) : t.solved ? h('span', { class: 'chip st-done', text: 'Solved' }) : h('span', { class: 'chip st-failed', text: t.timed_out ? 'Timed out' : 'Not solved' })));
        }), 'Repos in this run'));
    });
  }

  function agenticView(runs) {
    var box = h('div', { class: 'stack v2' });
    if (!runs.length) return empty('No agentic runs yet.', h('a', { class: 'btn', href: '#run', text: 'Run a benchmark' }));
    put(box, table(['Model', 'Setting', { t: 'Solved', u: 'repos', n: 1 }, { t: 'Hidden tests', n: 1 }, { t: 'Time', u: 'total', n: 1 }, { t: 'Timeouts', n: 1 }, 'Run'], runs.map(function (r) {
      return h('tr', {}, td(h('strong', { text: r.model })), td(h('span', {}, h('span', { class: 'plain', text: (r.thinking === 'off' ? 'Thinking off' : 'Own thinking · ' + r.thinking) + (r.guard ? ' + local-model guard' : '') }), h('span', { class: 'code-name', text: r.name }))),
        td(r.solved + ' / ' + r.tasks, 'n'), td(r.tests_passed + ' / ' + r.tests_total, 'n'), td(dur(r.wall_s), 'n'), td(r.timeouts, 'n'),
        td(h('a', { href: '#agentic/' + encodeURIComponent(r.name), text: 'Repos' })));
    }), 'Agentic coding runs'), h('p', { class: 'hint', text: 'Each run is pi working on 5 small repositories in a sandbox, graded by hidden tests. Runs with the local-model guard load pi-core’s extension.' }));
    return box;
  }

  function screenGuide(main) {
    main.classList.add('v2');
    var params = hashParams(), kind = params.get('kind') || 'task';
    function copyBtn(text, label) {
      return h('button', { type: 'button', class: 'btn btn-sm', style: 'align-self:flex-start', text: label, onclick: function (e) {
        (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(function () { e.target.textContent = 'Copied'; }, function () { toast('Copy did not work here; select the text instead.', true); });
      } });
    }
    function li(n, title, body) { return h('li', {}, h('span', { class: 'v2-step-n', 'aria-hidden': 'true', text: String(n) }), h('div', { class: 'step-body' }, h('h2', {}, title), body)); }
    var codingTemplate = 'dict(id=\'your-task-id\', area=\'algorithms\',\n  prompt="Write a Python function f(x) that ... Return ...",\n  tests="assert f(1)==2\\nassert f(0)==0",\n  ref="def f(x):\\n    return x + 1"),';
    var agenticTemplate = "TASKS['your-repo'] = dict(\n    area='what the task tests',\n    instruction=\"What the agent is asked to do.\",\n    files={'module.py': '...', 'test_module.py': '...'},\n    hidden='''import unittest\\n...''',\n    fix={'module.py': lambda s: s.replace('bug', 'fix')},\n)";
    var steps = kind === 'agentic' ? [
      li(1, ['Add a task to ', h('span', { class: 'path', text: 'benches/agentic-v1/tasks.py' })], [h('p', { style: 'font-size:14px', text: 'The files the agent starts with, its instruction, hidden tests that decide the grade, and a reference fix.' }), h('pre', { class: 'code', text: agenticTemplate }), copyBtn(agenticTemplate, 'Copy template')]),
      li(2, 'Check it', [h('p', { style: 'font-size:14px', text: 'The check makes sure the hidden tests fail on the starting files and pass with the reference fix.' }), h('pre', { class: 'code', text: '.venv/bin/python benches/agentic-v1/tasks.py' }), copyBtn('.venv/bin/python benches/agentic-v1/tasks.py', 'Copy command')]),
      li(3, 'Run it', [h('p', { style: 'font-size:14px', text: 'The next agentic run includes the new repo. Runs that already exist only need the new task: use “Run finished ones again” or run it on its own with --only.' }), h('a', { class: 'btn btn-primary', href: '#run', style: 'align-self:flex-start', text: 'Go to Run a benchmark' })])
    ] : kind === 'bench' ? [
      li(1, ['Describe it in ', h('span', { class: 'path', text: 'benches/suite.json' })], [h('p', { style: 'font-size:14px', text: 'Add an entry with id, name, what it measures, duration and the command that runs it. Coverage shows it as a column for every model.' })]),
      li(2, 'Make it runnable from the app', [h('p', { style: 'font-size:14px' }, 'Add a job kind with validated arguments in ', h('span', { class: 'path', text: 'lab_app/actions.py' }), ' (build_command) and its items in ', h('span', { class: 'path', text: 'lab_app/bench_catalog.py' }), '. The coding and agentic benches are worked examples.')]),
      li(3, 'Show its results', [h('p', { style: 'font-size:14px' }, 'Results come from files under ', h('span', { class: 'path', text: 'results/' }), '; ', h('span', { class: 'path', text: 'lab_app/compare.py' }), ' reads them for Compare and the task pages.')])
    ] : [
      li(1, ['Add the task to ', h('span', { class: 'path', text: 'benches/coding-v1/build.py' })], [h('p', { style: 'font-size:14px', text: 'Give it a new id. Write the prompt, the hidden tests (plain asserts) and a reference solution. The tests never reach the model.' }), h('pre', { class: 'code', text: codingTemplate }), copyBtn(codingTemplate, 'Copy template')]),
      li(2, 'Build and check the bench file', [h('p', { style: 'font-size:14px' }, 'This checks every reference against its tests (and that an empty answer fails), then writes ', h('span', { class: 'path', text: 'benches/coding-v1.json' }), '. It writes nothing if a check fails.'),
        h('pre', { class: 'code', text: '.venv/bin/python benches/coding-v1/build.py' }), copyBtn('.venv/bin/python benches/coding-v1/build.py', 'Copy command')]),
      li(3, 'For the quality bench instead', [h('p', { style: 'font-size:14px' }, 'Quality prompts live in ', h('span', { class: 'path', text: 'glm-prompts.json' }), ', graded by an expected word (', h('code', { text: 'accept' }), '), a final number (', h('code', { text: 'number' }), ') or tests (', h('code', { text: 'tests' }), ').')]),
      li(4, 'Run it', [h('p', { style: 'font-size:14px', text: 'The new task shows as missing for every model. Old results stay; only the new task needs a run.' }), h('a', { class: 'btn btn-primary', href: '#run', style: 'align-self:flex-start', text: 'Go to Run a benchmark' })])
    ];
    put(main, h('header', { class: 'head' }, h('div', { class: 'stack', style: 'gap:4px' }, h('span', { class: 'eyebrow', text: 'Guide' }), h('h1', { text: 'Add a bench or a test' }),
        h('p', { class: 'muted', text: 'Tests live in files in the lab folder. Edit the file, check it, and it appears in Run and Coverage on the next refresh. Nothing here starts a run.' }))),
      h('div', { class: 'v2-seg', role: 'group', 'aria-label': 'What do you want to add?' }, [['task', 'A coding task'], ['agentic', 'An agentic repo'], ['bench', 'A new bench']].map(function (k) {
        return h('a', { href: '#guide?kind=' + k[0], 'aria-current': k[0] === kind ? 'true' : 'false', text: k[1] });
      })),
      h('section', { class: 'stack', 'aria-labelledby': 'where-h' }, h('h2', { id: 'where-h', text: 'Which file holds what' }),
        table(['Bench', 'Prompts and tasks', 'Reference answers and tests'], [
          ['Quality', 'glm-prompts.json', 'In the same file (accept / number / tests)'], ['Coding', 'benches/coding-v1.json (built)', 'benches/coding-v1/build.py'],
          ['Agentic coding', 'benches/agentic-v1/tasks.py', 'Hidden tests and reference fix in the same file'], ['The list of benches', 'benches/suite.json', 'id, name, what it measures, duration, command']
        ].map(function (r) { return h('tr', {}, td(r[0]), td(h('span', { class: 'path', text: r[1] })), td(/\//.test(r[2]) || /\.py$/.test(r[2]) ? h('span', { class: 'path', text: r[2] }) : r[2])); }), 'Where each bench keeps its tests')),
      h('ol', { class: 'guide', 'aria-label': 'Steps' }, steps));
    return Promise.resolve();
  }

  // ---------- the agentbench screens (views.js) ----------
  var V = window.LabViews({ h: h, put: put, api: api, post: post, toast: toast, card: card, meter: meter, header: header, section: section, chip: chip,
                            dur: dur, at: at, confirmDialog: confirmDialog, f2: f2, table: table, td: td, empty: empty, setGpu: setGpu,
                            route: function () { route(); } });

  // ---------- router ----------
  var ROUTES = { home: V.home, grid: V.grid, dashboard: screenDashboard, results: screenResults, models: screenModels, install: screenModels, benches: function (m) { return screenResults(m, 'coverage'); },
                 phone: screenPhone, now: screenNow, queue: screenQueue, settings: screenSettings, runs: screenRuns, experiments: screenExperiments,
                 leaderboard: screenLeaderboard, research: screenResearch, start: screenDashboard,
                 compare: screenCompare, run: screenRun, guide: screenGuide, downloads: screenDownloads, 'benches-live': V.queue,
                 arena: function (m) { return window.LabArena(m, post, header, toast); } };
  var NAV_OF = { model: 'grid', bench: 'results', benches: 'results', install: 'models', start: 'run', task: 'results', agentic: 'results' };
  function route() {
    clearInterval(timer);
    var hash = (location.hash || '#home').slice(1), parts = hash.split('?')[0].split('/'), name = parts[0];
    var dec = function (x) { return decodeURIComponent(x || ''); };
    var fn = name === 'bench' ? function (m) { return screenBench(m, hash.slice('bench/'.length)); }
      : name === 'results' ? function (m) { return screenResults(m, parts[1]); }
      : name === 'task' && parts[1] === 'coding' ? function (m) { return screenTaskCoding(m, dec(parts[2]), dec(parts[3])); }
      : name === 'task' && parts[1] === 'agentic' ? function (m) { return screenAgenticTask(m, dec(parts[2]), dec(parts[3])); }
      : name === 'model' ? function (m) { return V.model(m, dec(parts.slice(1).join('/'))); }
      : name === 'agentic' ? function (m) { return screenAgenticRun(m, dec(parts[1])); } : ROUTES[name] || V.home;
    renderNav(NAV_OF[name] || (ROUTES[name] ? name : 'home'));
    var title = { home: 'Home', grid: 'Results', model: 'Model', dashboard: 'GLM engine grid', results: 'Results', bench: 'Answers', models: 'Models', install: 'Models', phone: 'Open on phone',
                  compare: 'Compare models', run: 'Run a benchmark', guide: 'Add a test', task: 'Task', agentic: 'Agentic run', downloads: 'Downloads', 'benches-live': 'Queue', arena: 'Arena' }[name] ||
      (ADVANCED.filter(function (s) { return s[0] === name; })[0] || [0, 'Run benchmarks'])[1];
    document.title = title + ' · agentbench';
    function load(keepScroll, focus) {
      var y = window.scrollY, fresh = h('main', { id: 'main', tabindex: '-1' });
      return fn(fresh).then(function () {
        if ((location.hash || '#home').slice(1) !== hash) return;
        fresh.setAttribute('data-ready', ''); fresh.setAttribute('data-route', hash); route.fails = 0;
        var cur = document.getElementById('main'); cur.replaceWith(fresh);
        if (keepScroll) window.scrollTo(0, y);
        else if (focus) { window.scrollTo(0, 0); fresh.focus({ preventScroll: true }); }
      }).catch(function (e) {
        if ((location.hash || '#home').slice(1) !== hash) return;
        /* keep trying while this error is on screen: 3 s, 6 s, 12 s, then every 30 s; a successful load ends it */
        var wait = Math.min(30000, 3000 * Math.pow(2, route.fails || 0)); route.fails = (route.fails || 0) + 1;
        var cur = document.getElementById('main'); cur.textContent = ''; cur.setAttribute('data-ready', ''); cur.setAttribute('data-route', hash);
        put(cur, errorBox(e, function () { clearTimeout(route.retryTimer); route(); }, wait));
        clearTimeout(route.retryTimer);
        route.retryTimer = setTimeout(function () { if ((location.hash || '#home').slice(1) === hash && document.querySelector('#main .err')) route(); }, wait);
      });
    }
    load(false, route.started);
    route.started = true;
    if (fn === screenNow || fn === screenQueue || fn === screenDownloads || fn === V.queue || fn === V.home) timer = setInterval(function () { if (!document.querySelector('.scrim') && !document.querySelector('details.x[open]') && !(document.activeElement && /INPUT|SELECT/.test(document.activeElement.tagName))) load(true); }, fn === screenNow || fn === screenDownloads || fn === V.queue || fn === V.home ? 5000 : 10000);
    if (fn !== screenNow && fn !== screenDashboard && fn !== V.home) api('/api/now').then(setGpu).catch(function () {});
  }
  window.addEventListener('hashchange', route);
  /* after sleep, a closed Dock app or a lost connection: refresh when the app is in front again */
  function wake() { if (document.visibilityState === 'visible' && document.querySelector('#main .err')) { clearTimeout(route.retryTimer); route(); } }
  document.addEventListener('visibilitychange', wake);
  window.addEventListener('pageshow', function (e) { if (e.persisted) wake(); });
  window.addEventListener('online', wake);
  route();
})();
