#!/usr/bin/env python3
"""A fake model for --dry-run (2026-12-08): an OpenAI-compatible server on 127.0.0.1 that answers every request at once
with a fixed reply, streamed or not, so a bench runs its whole harness (sandbox, extensions, pi, grading, saving) in
seconds with no GPU. Bugs in the bench then show before a real run is queued, not hours into it.

    from fake_model import serve
    port, stop = serve('ok (dry run)')     # pi provider: {"api": "openai-completions", "baseUrl": f"http://127.0.0.1:{port}/v1"}
"""
import json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = 'dry'


def serve(reply='ok (dry run)'):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, obj):
            body = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._json({'object': 'list', 'data': [{'id': MODEL, 'object': 'model'}]})

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
            created, rid = int(time.time()), f'dry-{time.time_ns()}'
            usage = {'prompt_tokens': 1, 'completion_tokens': 3, 'total_tokens': 4}
            if not req.get('stream'):
                return self._json({'id': rid, 'object': 'chat.completion', 'created': created, 'model': MODEL, 'usage': usage,
                                   'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': reply}}]})
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            chunk = lambda delta, finish=None, **kw: {'id': rid, 'object': 'chat.completion.chunk', 'created': created, 'model': MODEL,
                                                       'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}], **kw}
            for c in (chunk({'role': 'assistant', 'content': reply}), chunk({}, 'stop', usage=usage)):
                self.wfile.write(f'data: {json.dumps(c)}\n\n'.encode())
            self.wfile.write(b'data: [DONE]\n\n')
            self.wfile.flush()

    srv = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1], srv.shutdown


def add_provider(models_json, port):
    """The fake model as pi provider `fake`, model `fake/dry`, in a bench's private pi config."""
    from pathlib import Path
    p = Path(models_json)
    cfg = json.loads(p.read_text()) if p.exists() else {'providers': {}}
    cfg.setdefault('providers', {})['fake'] = {'api': 'openai-completions', 'apiKey': 'dry', 'baseUrl': f'http://127.0.0.1:{port}/v1',
                                               'compat': {'supportsStore': False, 'supportsStrictMode': False},
                                               'models': [{'id': MODEL, 'reasoning': False, 'contextWindow': 32768, 'maxTokens': 4096}]}
    p.write_text(json.dumps(cfg, indent=2))
    return 'fake/' + MODEL
