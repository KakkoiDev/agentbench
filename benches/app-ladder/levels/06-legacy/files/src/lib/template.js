'use strict';

/**
 * Shelfwise templates: the `html` tagged template.
 *
 *   html`<p>${user.name}</p>`        interpolated values are escaped
 *   html`<ul>${items.map(row)}</ul>` arrays are joined (each item escaped
 *                                    unless it is itself an html`` result)
 *   raw(trustedString)               opt out of escaping (rarely needed)
 *
 * `null`, `undefined` and `false` render as nothing, so
 * html`${cond && html`<b>x</b>`}` works.
 */

class SafeHtml {
  constructor(value) {
    this.value = value;
  }

  toString() {
    return this.value;
  }
}

const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (c) => ESCAPES[c]);
}

function render(value) {
  if (value === null || value === undefined || value === false) return '';
  if (value instanceof SafeHtml) return value.value;
  if (Array.isArray(value)) return value.map(render).join('');
  return escapeHtml(value);
}

function html(strings, ...values) {
  let out = strings[0];
  values.forEach((value, i) => {
    out += render(value) + strings[i + 1];
  });
  return new SafeHtml(out);
}

function raw(value) {
  return new SafeHtml(String(value));
}

module.exports = { html, raw, escapeHtml, SafeHtml };
