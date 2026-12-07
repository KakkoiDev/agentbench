// The Block Lang bench grader. Parses each model answer with Block Lang's own parser (lang/, pinned copy), derives the
// accessible outline of what would be drawn (the roles and names the kit's browser test checks in Chromium), and
// scores it against the request's required elements.
//
//   node grade.mjs < {"items": [{"id": "login", "output": "..."}]}      -> {"items": [grade, ...]} on stdout
//   node grade.mjs --validate                                         grade fixtures/ and check the expectations
//   node grade.mjs --check-source ~/Code/pi-local-harness/kit/block-lang   is lang/ the same as that kit folder?
//
// A grade: rendered (a tree was drawn), statements, broken_lines, valid_lines (share of statement lines without an
// error), errors / warnings / codes, calls and components_ok (share of component calls without a component error),
// found / must / missing (required elements present by role + name), score (0..1), pass, hints (for a repair turn).
import { readFileSync } from 'node:fs';
import { parse, errorsForModel } from './lang/parser.mjs';

const HERE = new URL('./', import.meta.url);
const library = JSON.parse(readFileSync(new URL('lang/components.json', HERE), 'utf8'));
const requests = Object.fromEntries(JSON.parse(readFileSync(new URL('requests.json', HERE), 'utf8')).requests.map(r => [r.id, r]));

const COMPONENT_ERRORS = new Set(['unknown-component', 'missing-required', 'null-required', 'type-mismatch', 'excess-args', 'unknown-action', 'unsafe-url']);

/** Every node of the drawn tree as { roles: [...], name, href? }, in document order. */
export function outline(tree) {
  const out = [];
  const textOf = n => {
    const parts = [];
    (function walk(x) {
      if (!x) return;
      for (const v of Object.values(x.props || {})) {
        if (typeof v === 'string') parts.push(v);
        else if (Array.isArray(v)) v.forEach(c => c && typeof c === 'object' && c.type ? walk(c) : typeof c === 'string' ? parts.push(c) : Array.isArray(c) ? parts.push(c.join(' ')) : null);
      }
    })(n);
    return parts.join(' ');
  };
  (function walk(n) {
    if (!n) return;
    const p = n.props || {};
    const add = (roles, name, extra = {}) => out.push({ roles, name: String(name ?? ''), ...extra });
    switch (n.type) {
      case 'Page': add(['heading', 'heading:1'], p.title); break;
      case 'Heading': add(['heading', `heading:${p.level}`], p.text); break;
      case 'Text': case '_item': add(['text'], p.text); break;
      case 'Badge': add(['badge', 'text'], p.text); break;
      case 'Metric': add(['metric', 'text'], [p.label, p.value, p.change].filter(Boolean).join(' ')); break;
      case 'Alert': add(['alert', `alert:${p.variant}`], [p.title, p.text].filter(Boolean).join(' ')); break;
      case 'Image': add(['img'], p.alt); break;
      case 'List': add(['list'], textOf(n)); break;
      case 'Grid': add(['grid'], textOf(n)); break;
      case 'Row': add(['row'], textOf(n)); break;
      case 'Stack': add(['stack'], textOf(n)); break;
      case 'Form': add(['form'], textOf(n)); break;
      case 'Card': add(['card'], [p.title, textOf({ props: { c: p.children, f: p.footer } })].filter(Boolean).join(' ')); if (p.title) add(['heading', 'heading:2'], p.title); break;
      case 'Table': {
        add(['table'], textOf(n));
        (p.columns || []).forEach(c => add(['columnheader'], c));
        (p.rows || []).forEach(r => { add(['tablerow'], r.join(' ')); r.forEach(c => add(['cell'], c)); });
        break;
      }
      case 'Chart': add(['chart', `chart:${p.type}`], `${p.title} ${(p.labels || []).join(' ')} ${Object.keys(p.values || {}).join(' ')}`); break;
      case 'Progress': add(['progressbar'], p.label); break;
      case 'Button':
        if (p.action && p.action.$action === 'open') add(['link'], p.label, { href: p.action.url });
        else add(['button'], p.label);
        break;
      case 'Input': add(['textbox', `textbox:${p.type}`], p.label); break;
      case 'Select': add(['combobox'], `${p.label}`); break;
      case 'Checkbox': add(p.checked ? ['checkbox', 'checkbox:checked'] : ['checkbox'], p.label); break;
      case 'Switch': add(p.on ? ['switch', 'switch:on'] : ['switch'], p.label); break;
      default: break;
    }
    for (const v of Object.values(p)) if (Array.isArray(v)) v.forEach(c => c && typeof c === 'object' && c.type && walk(c));
  })(tree);
  return out;
}

/** How many outline entries a requirement matches (each entry counts once). */
export function matches(req, nodes) {
  const roles = req.role.split('|');
  const name = new RegExp(req.name, 'i');
  const href = req.href ? new RegExp(req.href, 'i') : null;
  return nodes.filter(n => roles.some(r => n.roles.includes(r)) && name.test(n.name) && (!href || href.test(n.href || ''))).length;
}

export function grade(id, output) {
  const req = requests[id];
  if (!req) throw new Error(`unknown request ${id}`);
  const text = String(output ?? '');
  const r = parse(text, library);
  const hard = r.errors.filter(e => e.severity !== 'warning');
  const badStatements = new Set(hard.filter(e => e.statementId && r.statements.some(s => s.name === e.statementId)).map(e => e.statementId));
  const lineOnly = new Set(hard.filter(e => !e.statementId || !r.statements.some(s => s.name === e.statementId)).filter(e => e.line > 0).map(e => e.line));
  const total = r.statements.length + lineOnly.size;
  const valid = r.statements.length - badStatements.size;
  const calls = r.statements.reduce((n, s) => n + (s.raw.replace(/"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'/g, '""').match(/(?<![@\w])[A-Z][A-Za-z0-9_]*\s*\(/g) || []).length, 0);
  const componentErrors = hard.filter(e => COMPONENT_ERRORS.has(e.code)).length;
  const nodes = outline(r.tree);
  const missing = [];
  let found = 0;
  for (const m of req.must) {
    if (matches(m, nodes) >= (m.count || 1)) found++;
    else missing.push(`${m.role} /${m.name}/${m.count ? ' x' + m.count : ''}`);
  }
  const rendered = !!r.tree;
  const validLines = total ? valid / total : 0;
  const componentsOk = calls ? Math.max(0, 1 - componentErrors / calls) : 0;
  const foundShare = found / req.must.length;
  const score = rendered ? 0.6 * foundShare + 0.25 * validLines + 0.15 * componentsOk : 0;
  const codes = {};
  for (const e of r.errors) codes[e.code] = (codes[e.code] || 0) + 1;
  return {
    id, rendered, entry: r.entry,
    statements: r.statements.length, broken_lines: badStatements.size + lineOnly.size, valid_lines: round(validLines),
    errors: hard.length, warnings: r.errors.length - hard.length, codes,
    calls, components_ok: round(componentsOk),
    found, must: req.must.length, missing,
    score: round(score), pass: rendered && hard.length === 0 && found === req.must.length,
    hints: errorsForModel(r.errors),
  };
}

const round = x => Math.round(x * 1000) / 1000;

/** Grade the hand-written fixtures and check each expectation; exit 1 on a miss. */
function validate() {
  const expect = JSON.parse(readFileSync(new URL('fixtures/expect.json', HERE), 'utf8'));
  let bad = 0;
  for (const [file, want] of Object.entries(expect.fixtures)) {
    const g = grade(want.id, readFileSync(new URL(`fixtures/${file}`, HERE), 'utf8'));
    const fails = [];
    for (const [k, v] of Object.entries(want.expect)) {
      const got = k.includes('.') ? k.split('.').reduce((o, x) => o?.[x], g) : g[k];
      const cmp = typeof v === 'string' && /^([<>]=?)\s*([\d.]+)$/.exec(v);   // e.g. "<= 0.5"
      const n = Number(got), t = cmp && Number(cmp[2]);
      const ok = cmp ? { '<': n < t, '<=': n <= t, '>': n > t, '>=': n >= t }[cmp[1]] : JSON.stringify(got) === JSON.stringify(v);
      if (!ok) fails.push(`${k}: want ${JSON.stringify(v)}, got ${JSON.stringify(got)}`);
    }
    console.log(`${fails.length ? 'FAIL' : 'ok  '} ${file.padEnd(34)} score ${g.score.toFixed(3)} valid ${g.valid_lines} found ${g.found}/${g.must} errors ${g.errors}${fails.length ? '\n     ' + fails.join('\n     ') : ''}`);
    if (fails.length) bad++;
  }
  console.log(bad ? `${bad} fixture(s) failed` : `all ${Object.keys(expect.fixtures).length} fixtures as expected`);
  process.exit(bad ? 1 : 0);
}

function checkSource(dir) {
  let diff = 0;
  for (const f of ['parser.mjs', 'render.mjs', 'prompt.mjs', 'components.json']) {
    const a = readFileSync(new URL(`lang/${f}`, HERE), 'utf8');
    const b = readFileSync(`${dir.replace(/\/$/, '')}/${f}`, 'utf8');
    if (a !== b) { console.log(`differs: ${f}`); diff++; }
  }
  console.log(diff ? `${diff} file(s) differ from ${dir}` : `lang/ matches ${dir}`);
  process.exit(diff ? 1 : 0);
}

if (import.meta.url === new URL(`file://${process.argv[1]}`).href) {
  const a = process.argv.slice(2);
  if (a[0] === '--validate') validate();
  else if (a[0] === '--check-source') checkSource(a[1]);
  else if (a[0] === '--prompt') { const { promptSection } = await import('./lang/prompt.mjs'); process.stdout.write(promptSection(library)); }
  else {
    const input = JSON.parse(readFileSync(0, 'utf8'));
    process.stdout.write(JSON.stringify({ items: input.items.map(it => grade(it.id, it.output)) }) + '\n');
  }
}
