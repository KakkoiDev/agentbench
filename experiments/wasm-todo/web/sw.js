// Runs the Go todo app (app.wasm) inside the service worker: every request to the app's routes goes to Go's handler,
// static files (this worker, the wasm, htmx) come from the network as usual. Data: the Cache API ("todo-data").
importScripts('/wasm_exec.js');
var STATIC = ['/sw.js', '/wasm_exec.js', '/app.wasm', '/htmx.min.js', '/index.html', '/boot'];
var ready = null;

function start() {
  if (ready) return ready;
  ready = caches.open('todo-data').then(function (c) { return c.match('/data'); })
    .then(function (r) { return r ? r.text() : ''; })
    .then(function (data) {
      self.__todoData = data;
      self.__todoSave = function (s) { caches.open('todo-data').then(function (c) { return c.put('/data', new Response(s)); }); };
      return new Promise(function (resolve) {
        self.__goReady = resolve;
        var go = new Go();
        WebAssembly.instantiateStreaming(fetch('/app.wasm'), go.importObject).then(function (r) { go.run(r.instance); });
      });
    });
  return ready;
}

self.addEventListener('install', function (e) { self.skipWaiting(); e.waitUntil(start()); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', function (e) {
  var url = new URL(e.request.url);
  if (url.origin !== location.origin || STATIC.indexOf(url.pathname) >= 0) return;
  e.respondWith(start().then(function () { return e.request.text(); }).then(function (body) {
    var r = self.goHandle(e.request.method, url.pathname + url.search, body, e.request.headers.get('Content-Type') || '');
    if (r.status >= 300 && r.status < 400 && r.headers.Location) return Response.redirect(new URL(r.headers.Location, url).href, r.status);
    return new Response(r.body, { status: r.status, headers: r.headers });
  }));
});
