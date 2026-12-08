// The official tools of each UI format, for benches/genui_bench.py.
//
//   node check.mjs prompt FORMAT          the system prompt the format's own SDK generates
//   node check.mjs check FORMAT < answer  JSON: does the answer pass the format's own parser/compiler, and what it holds
//   node check.mjs compile a2ui-express < answer   the A2UI JSON answer the Express answer compiles to
//
// FORMAT: a2ui-json (A2UI 1.0, Direct JSON), a2ui-express (A2UI 1.0, Express: the host compiles shorthand into A2UI JSON),
// openui (Thesys OpenUI Lang with its built-in library), html (vanilla: a plain HTML fragment with its own CSS and JS, no UI
// format; checked with parse5, and every inline script must compile). A2UI uses the basic v1.0 catalog bundled with
// @a2ui/web_core.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { A2uiGenerator, CatalogConfig, DirectJsonFormatFactory, ExpressFormatFactory } from '@a2ui/agent';
import { openuiLibrary, openuiPromptOptions } from '@openuidev/react-ui';
import { createParser } from '@openuidev/lang-core';
import { getEncoding } from 'js-tiktoken';
import { parseFragment } from 'parse5';
import vm from 'node:vm';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const enc = getEncoding('o200k_base');   // a neutral count (GPT-4o/5 family), the one OpenUI's own benchmark uses
const tokens = s => enc.encode(s).length;

function a2uiProcessor(format) {
  const cfg = CatalogConfig.fromPath(path.join(HERE, 'node_modules/@a2ui/web_core/src/v1_0/schemas/catalogs/basic/catalog.json'));
  const factory = format === 'a2ui-express' ? new ExpressFormatFactory() : new DirectJsonFormatFactory();
  return new A2uiGenerator([cfg], undefined, factory).createProcessor({ '1.0': { supportedCatalogIds: [cfg.catalog.id] } });
}

const HTML_PROMPT = `You build user interfaces as plain HTML. Answer with one self-contained HTML fragment and nothing else: no
markdown, no code fences, no explanations. Use semantic HTML elements, a <style> block for the look and a <script> block for
behaviour; no external libraries, frameworks, fonts or files. The UI must work: inputs have labels, buttons do something
(a form submits, or a click handler runs), and anything with tabs, toggles or lists behaves as it should. Keep it compact.`;

function prompt(format) {
  if (format === 'html') return HTML_PROMPT;
  if (format === 'openui') return openuiLibrary.prompt(openuiPromptOptions);
  return a2uiProcessor(format).promptSnippet;
}

// What a UI holds, the same way for every format: component names, every string in it, whether something has an action.
function walk(node, out) {
  if (Array.isArray(node)) {   // data lists (a table's column, a chart's values) hold plain strings and numbers too
    node.forEach(n => (typeof n === 'string' || typeof n === 'number') ? out.strings.push(String(n)) : walk(n, out));
    return out;
  }
  if (node && typeof node === 'object') {
    if (typeof node.component === 'string') out.types.push(node.component);           // A2UI
    if (node.type === 'element' && node.typeName) out.types.push(node.typeName);       // OpenUI
    if (node.action != null) out.actions++;
    if (node.k === 'Str' && typeof node.v === 'string') out.strings.push(node.v);      // OpenUI action arguments
    for (const [k, v] of Object.entries(node)) {
      if (typeof v === 'string' && !['component', 'type', 'typeName', 'id', 'componentId', 'statementId', 'k', 'version', 'catalogId'].includes(k)) out.strings.push(v);
      else if (typeof v === 'number' && !['weight', 'k'].includes(k)) out.strings.push(String(v));
      else walk(v, out);
    }
  }
  return out;
}

function check(format, answer) {
  const res = { format, answer_tokens: tokens(answer), valid: false, renders: false, error: null };
  if (format === 'html') return checkHtml(answer, res);
  if (format === 'openui') {
    // The prompt says the whole answer is code; a model that wraps it in a fence gets it stripped (noted as fenced).
    const fenced = /^\s*```/.test(answer);
    const code = answer.replace(/^\s*```[a-z-]*\s*\n?/i, '').replace(/\n?```\s*$/, '');
    const r = createParser(openuiLibrary.toJSONSchema(), openuiLibrary.root).parse(code);
    const m = r.meta;
    const problems = [...m.errors.map(e => `${e.code} ${e.statementId || ''}: ${e.message}`),
      ...m.unresolved.map(u => `unresolved reference ${u}`), ...m.orphaned.map(o => `statement ${o} is never used (dropped)`)];
    if (!r.root) problems.unshift('no root: nothing renders');
    if (m.incomplete) problems.push('incomplete program');
    Object.assign(res, { renders: !!r.root, valid: !!r.root && problems.length === 0, error: problems.join('; ') || null, fenced,
      ui_tokens: tokens(code), ...summary(walk(r.root, { types: [], strings: [], actions: 0 })) });
    return res;
  }
  try {
    const parts = a2uiProcessor(format).parseResponse(answer);
    const msgs = parts.filter(p => p.type === 'a2ui').flatMap(p => p.a2ui);
    if (!msgs.length) throw new Error('no A2UI block in the answer');
    const json = JSON.stringify(msgs);
    const text = parts.filter(p => p.type === 'text').map(p => p.text).join('');
    Object.assign(res, { valid: true, renders: true, ui_tokens: res.answer_tokens - tokens(text), compiled_json_tokens: tokens(json),
      ...summary(walk(msgs, { types: [], strings: [], actions: 0 })) });
  } catch (e) {
    res.error = `${e.constructor.name}: ${e.message}`.slice(0, 1500);
  }
  return res;
}

// Vanilla HTML: the same summary as the formats above, from the DOM. Kinds are mapped to the A2UI-style names
// genui_bench.py looks for (an <input type=range> is a Slider, a <button> a Button...).
function checkHtml(answer, res) {
  const fenced = /^\s*```/.test(answer);
  const code = answer.replace(/^\s*```[a-z-]*\s*\n?/i, '').replace(/\n?```\s*$/, '');
  const problems = [];
  const frag = parseFragment(code, { onParseError: e => problems.push(`html ${e.code} at line ${e.startLine}`) });
  const out = { types: [], strings: [], actions: 0 };
  let scripted = false, hasForm = false, elements = 0;
  const buttons = [];
  const visit = n => {
    if (n.nodeName === '#text') { if (n.value.trim()) out.strings.push(n.value.trim()); return; }
    const attrs = Object.fromEntries((n.attrs || []).map(a => [a.name.toLowerCase(), a.value]));
    const tag = n.tagName || (n.nodeName.startsWith('#') ? null : n.nodeName);
    if (tag) {
      elements++;
      for (const k of ['placeholder', 'value', 'aria-label', 'alt', 'src', 'title', 'label', 'name']) if (attrs[k]) out.strings.push(attrs[k]);
      const type = (attrs.type || '').toLowerCase(), role = (attrs.role || '').toLowerCase();
      const t = { textarea: 'TextField', select: 'ChoicePicker', img: 'Image', button: 'Button', form: 'Form' }[tag];
      if (t) out.types.push(t);
      if (tag === 'form') hasForm = true;
      if (tag === 'input') {
        out.types.push({ checkbox: 'CheckBox', radio: 'ChoicePicker', range: 'Slider', date: 'DateTimeInput', time: 'DateTimeInput',
          'datetime-local': 'DateTimeInput', submit: 'Button', button: 'Button' }[type] || 'TextField');
        if (['checkbox', 'radio'].includes(type)) out.types.push('ChoicePicker');
        if (['submit', 'button'].includes(type)) buttons.push(attrs);
      }
      if (role === 'switch') out.types.push('CheckBox');
      if (role === 'tab' || role === 'tablist' || /(^|[\s_-])tabs?([\s_-]|$)/i.test(`${attrs.class || ''} ${attrs.id || ''}`)) out.types.push('Tabs');
      if (tag === 'button') buttons.push(attrs);
      if (tag === 'script') {
        scripted = true;
        const js = (n.childNodes || []).map(c => c.value || '').join('');
        try { new vm.Script(js); } catch (e) { problems.push(`script does not compile: ${e.message}`); }
        // what the script puts on the page (rows it renders from a data list): its string and number literals
        for (const m of js.matchAll(/(['"`])((?:\\.|(?!\1).)*?)\1|\b\d[\d,.]*\b/g)) out.strings.push(m[2] ?? m[0]);
        return;
      }
      if (tag === 'style') return;
      if (Object.keys(attrs).some(k => k.startsWith('on'))) scripted = true;
    }
    for (const c of (n.content ? n.content.childNodes : n.childNodes) || []) visit(c);
  };
  visit(frag);
  // A button does something if it has its own handler, submits a form, or the page has a script to wire it.
  out.actions = buttons.filter(b => b.onclick || scripted || (hasForm && (b.type || 'submit') === 'submit')).length;
  if (!elements) problems.unshift('no HTML elements: nothing renders');
  Object.assign(res, { renders: elements > 0, valid: elements > 0 && problems.length === 0, error: problems.join('; ') || null,
    fenced, ui_tokens: tokens(code), ...summary(out) });
  return res;
}

const summary = w => ({ types: w.types, strings: w.strings, actions: w.actions });

const [cmd, format] = process.argv.slice(2);
if (!['a2ui-json', 'a2ui-express', 'openui', 'html'].includes(format)) { console.error('format: a2ui-json | a2ui-express | openui | html'); process.exit(2); }
if (cmd === 'prompt') process.stdout.write(prompt(format));
else if (cmd === 'check') process.stdout.write(JSON.stringify(check(format, fs.readFileSync(0, 'utf8'))));
else if (cmd === 'compile') {   // Express in, the A2UI JSON it compiles to, as a Direct JSON answer (genui_gold: the a2ui-json gold)
  const msgs = a2uiProcessor('a2ui-express').parseResponse(fs.readFileSync(0, 'utf8')).filter(p => p.type === 'a2ui').flatMap(p => p.a2ui);
  process.stdout.write(`<a2ui-json>${JSON.stringify(msgs)}</a2ui-json>`);
}
else { console.error('usage: node check.mjs prompt|check|compile FORMAT'); process.exit(2); }
