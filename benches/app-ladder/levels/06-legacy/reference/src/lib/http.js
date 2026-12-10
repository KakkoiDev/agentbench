'use strict';

/**
 * Request and response helpers.
 *
 * Controllers receive a `ctx` ({ req, method, path, params, query, form })
 * and return a result made with one of the helpers below; they never write
 * to `res` themselves. src/app.js sends the result.
 */

const { SafeHtml } = require('./template');

const MAX_BODY = 1024 * 1024;

/** Reads an application/x-www-form-urlencoded body into a plain object (last value wins). */
function readForm(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on('data', (chunk) => {
      size += chunk.length;
      if (size > MAX_BODY) {
        reject(new Error('request body too large'));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      const body = Buffer.concat(chunks).toString('utf8');
      resolve(Object.fromEntries(new URLSearchParams(body)));
    });
    req.on('error', reject);
  });
}

function page(body, status = 200) {
  return { status, headers: { 'Content-Type': 'text/html; charset=utf-8' }, body: String(body) };
}

/** After a successful POST: 303 See Other to the page that shows the result. */
function redirect(location) {
  return { status: 303, headers: { Location: location }, body: '' };
}

function text(body, contentType = 'text/plain; charset=utf-8', status = 200, headers = {}) {
  return { status, headers: { 'Content-Type': contentType, ...headers }, body: String(body) };
}

function send(res, result, method) {
  const body = result.body instanceof SafeHtml ? result.body.value : result.body;
  const headers = { ...result.headers, 'Content-Length': Buffer.byteLength(body || '') };
  res.writeHead(result.status, headers);
  res.end(method === 'HEAD' ? undefined : body);
}

module.exports = { readForm, page, redirect, text, send };
