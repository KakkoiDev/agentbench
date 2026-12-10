#!/usr/bin/env python3
"""think-proxy: an OpenAI-compatible proxy between a client (pi, mini, a bench) and a model server that makes the model
think less without changing what it is asked (2026-12-08, owner: "lets plan 100 fast benches with all the techniques
you can come up with to reduce thinking without lowering precision"; docs/25-think-less-training-bench.md).

    think_proxy.py --upstream http://127.0.0.1:8090/v1 --profile profiles/flint.json [--port 8097] [--log run.jsonl]

The profile (JSON, every key optional) holds the model's techniques:
  sampling              {"temperature": 0.6, "top_p": 0.95, "top_k": 20}: replaces the client's values
  system_append         text added to the system prompt (concise-reasoning rules, budgets, "use python for sums")
  chat_template_kwargs  passed to llama.cpp's template (TwIL: {"reasoning_effort": "low"}, {"enable_thinking": false})
  logit_bias            {"Wait": -3, " Hmm": -3}: words resolved to token ids on the upstream (llama.cpp /tokenize)
  think.cap_tokens      thinking longer than this is closed: the stream stops and the model is asked to go on from its
                        own thinking plus think.close ("…time to answer."), so it answers from what it has (s1-style
                        budget forcing, on any llama.cpp server)
  think.loop_repeats    the same sentence this many times in the thinking closes it the same way (ThoughtTerminator-like)
  think.nothink         the assistant turn starts with a finished, empty thinking block (NoThinking), for templates that
                        have no switch for it (Flint)
  fanout                {"k": 4, "m": 1}: short-m@k, the same request k times at once, the first m answers kept (m > 1: voted)
  think.end_tag         the template's end-of-thinking tag, put after the close (default "</think>")
  tools                 {"call_start": "<|tool_call_start|>[", "call_end": "<|tool_call_end|>", "syntax": "pythonic"}: when the
                        request has tools and the answer is JSON text instead of a call (LFM2.5 under pi's system prompt
                        wrote {"commands": [{"keystrokes": ...}]} or {"analysis": ...} in 8 of 8 replays, and pi took that
                        as the final answer), the turn is asked again on llama.cpp's /completion with the model's own
                        thinking and call_start already written, and the call it writes is parsed into a real tool call
                        (an unknown tool or unparsable text: asked again (tries, default 3; max_tokens, default 4000); then a text answer
                        shaped {"tool": {args}} is taken as that call, else the text is kept);
                        thinking that leaked into the answer ('... </think> answer') goes back to the reasoning

How "closing" works: the request is sent again with the conversation plus an assistant turn holding the thinking so far
and the close text as its reasoning, which llama.cpp continues (assistant prefill). Ollama cannot continue such a turn
(tested 2026-12-08: Flint wrote garbage), so caps, loops and nothink need a llama.cpp upstream; the other keys work on
any OpenAI-compatible server.

Each request is logged (--log, JSON lines): thinking characters, tokens, whether and why thinking was closed, seconds.
Responses are buffered and sent whole (streamed clients get the same chunks at the end): fine for benches and agents.
"""
import argparse, ast, json, re, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOG_LOCK = threading.Lock()


def sentences(text):
    return [s.strip().lower() for s in re.split(r'(?<=[.!?])\s+|\n+', text) if len(s.strip()) >= 30]


def looping(reasoning, repeats):
    """A sentence (30+ characters) written `repeats` times or more: the model is going round in circles."""
    seen = {}
    for s in sentences(reasoning):
        seen[s] = seen.get(s, 0) + 1
        if seen[s] >= repeats:
            return s[:80]
    return None


def final_answer(r):
    """What a fan-out votes on: the tool calls, the last "Answer: ..." line, the last number, or the answer's last line."""
    if r['tool_calls']:
        return json.dumps([r['tool_calls'][i]['function'] for i in sorted(r['tool_calls'])], sort_keys=True)
    text = r['content'].strip()
    m = re.findall(r'Answer:\s*(.+)', text)
    if m:
        return m[-1].strip().strip('*.$ ').lower()
    nums = re.findall(r'-?\d[\d,]*\.?\d*', text)
    if nums:
        return nums[-1].replace(',', '').rstrip('.')
    return (text.splitlines() or [''])[-1].strip().lower()


JSON_WORDS = {'true': True, 'false': False, 'null': None}


class _JsonWords(ast.NodeTransformer):
    def visit_Name(self, node):
        return ast.copy_location(ast.Constant(JSON_WORDS[node.id]), node) if node.id in JSON_WORDS else node


def parse_pythonic(text):
    """LFM's tool-call syntax, `read(path='a.py'), bash(command='ls')`, as [{'name', 'arguments'}]; None unless every part is
    a plain name called with keyword literals (no code is ever run: ast.literal_eval only)."""
    text = (text or '').strip()
    if not text:
        return None
    try:
        tree = ast.parse('[' + text + ']', mode='eval').body
        calls = []
        for c in tree.elts:
            if not isinstance(c, ast.Call) or not isinstance(c.func, ast.Name) or c.args or any(k.arg is None for k in c.keywords):
                return None
            calls.append({'name': c.func.id, 'arguments': {k.arg: ast.literal_eval(_JsonWords().visit(k.value)) for k in c.keywords}})
        return calls or None
    except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
        return None


def call_in_text(text, names):
    """A text answer shaped {"tool": {args}} with one known tool (LFM's big edits, often with Python quotes inside) as
    [{'name', 'arguments'}]; None for anything else (plans, terminal commands, several tools, unknown tools)."""
    try:
        node = ast.parse((text or '').strip(), mode='eval').body
        d = ast.literal_eval(_JsonWords().visit(node))
    except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
        return None
    if not isinstance(d, dict) or len(d) != 1:
        return None
    (name, args), = d.items()
    if name not in names or not isinstance(args, dict) or not args:
        return None
    return [{'name': name, 'arguments': args}]


def needs_call(body, result):
    """The request offers tools, the answer has no call, and its text is JSON (a call or a plan written out instead of made)
    or empty (#84: 4 empty turns ended their runs)."""
    text = (result.get('content') or '').strip()
    return bool(body.get('tools')) and not result.get('tool_calls') and (not text or text.startswith(('{', '[')))


def split_thinking(result, end_tag='</think>'):
    """Thinking that leaked into the answer (LFM's last turn: 'thinking </think> answer'): moved back to the reasoning."""
    content = result.get('content') or ''
    if end_tag not in content:
        return
    before, _, after = content.rpartition(end_tag)
    start = end_tag.replace('/', '', 1)
    before = before.replace(start, '').strip()
    result['reasoning'] = '\n'.join(x for x in ((result.get('reasoning') or '').strip(), before) if x)
    result['content'] = after.strip()


class Proxy:
    def __init__(self, upstream, profile, log=None):
        self.upstream, self.profile, self.log = upstream.rstrip('/'), profile, log
        self.bias = None

    # ---- the upstream
    def _post(self, path, body, stream=False, timeout=1800):
        req = urllib.request.Request(self.upstream + path, json.dumps(body).encode(), {'Content-Type': 'application/json',
                                                                                        'Authorization': 'Bearer proxy'})
        return urllib.request.urlopen(req, timeout=timeout)

    def _raw(self, path, body, timeout=1800):
        """llama.cpp's own endpoints (/apply-template, /completion, /tokenize): beside /v1."""
        base = self.upstream[:-3] if self.upstream.endswith('/v1') else self.upstream
        req = urllib.request.Request(base + path, json.dumps(body).encode(), {'Content-Type': 'application/json', 'Authorization': 'Bearer proxy'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)

    def force_call(self, shaped, result):
        """The turn again with the model's thinking and the call start already written; (calls, tokens) or (None, tokens)."""
        t = self.profile['tools']
        prompt = self._raw('/apply-template', {'messages': shaped['messages'], 'tools': shaped['tools']})['prompt']
        prompt += t.get('think_start', '<think>') + (result.get('reasoning') or '').strip() + t.get('think_end', '</think>') + '\n' + t['call_start']
        names = {x.get('function', {}).get('name') for x in shaped['tools']}
        tokens = 0
        for i in range(int(t.get('tries', 3))):
            req = {'prompt': prompt, 'n_predict': int(t.get('max_tokens', 4000)), 'stop': [t['call_end'], '<|im_end|>'], 'seed': int(time.time()) + i}
            if shaped.get('temperature') is not None:
                req['temperature'] = shaped['temperature']
            c = self._raw('/completion', req)
            tokens += c.get('tokens_predicted') or 0
            text = (c.get('content') or '').strip()
            if t['call_start'].rstrip().endswith('[') and text.endswith(']'):
                text = text[:-1]
            calls = parse_pythonic(text) if t.get('syntax', 'pythonic') == 'pythonic' else None
            if calls and all(x['name'] in names for x in calls):
                return calls, tokens
            result['forced_text'] = text[:200] + (' … ' + text[-200:] if len(text) > 400 else text[200:400])
        return call_in_text(result.get('content'), names), tokens

    def logit_bias(self):
        """The profile's words as llama.cpp token ids (each token of each word, once)."""
        if self.bias is None:
            self.bias = {}
            base = self.upstream[:-3] if self.upstream.endswith('/v1') else self.upstream
            for word, b in (self.profile.get('logit_bias') or {}).items():
                req = urllib.request.Request(base + '/tokenize', json.dumps({'content': word}).encode(), {'Content-Type': 'application/json'})
                for t in json.load(urllib.request.urlopen(req, timeout=30)).get('tokens', [])[:1]:   # the word's first token
                    self.bias[str(t)] = b
        return self.bias

    def shape(self, body):
        """The client's request with the profile applied."""
        p = self.profile
        body = dict(body)
        body.update(p.get('sampling') or {})
        if p.get('chat_template_kwargs'):
            body['chat_template_kwargs'] = {**(body.get('chat_template_kwargs') or {}), **p['chat_template_kwargs']}
        if p.get('logit_bias'):
            body['logit_bias'] = {**(body.get('logit_bias') or {}), **self.logit_bias()}
        if p.get('system_append'):
            msgs = [dict(m) for m in body.get('messages', [])]
            if msgs and msgs[0].get('role') == 'system':
                msgs[0]['content'] = (msgs[0].get('content') or '') + '\n\n' + p['system_append']
            else:
                msgs.insert(0, {'role': 'system', 'content': p['system_append']})
            body['messages'] = msgs
        return body

    def stream(self, body, stop_thinking=None, cancel=None):
        """One streamed upstream call, gathered: reasoning, content, tool calls, finish reason, usage. stop_thinking(reasoning)
        returns a reason to stop while the model is still thinking (then the call is cut there)."""
        out = dict(reasoning='', content='', tool_calls={}, finish=None, usage=None, cut=None)
        body = dict(body, stream=True, stream_options={'include_usage': True})
        with self._post('/chat/completions', body, stream=True) as r:
            for raw in r:
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:') or line == 'data: [DONE]':
                    continue
                ev = json.loads(line[5:])
                if ev.get('usage'):
                    out['usage'] = ev['usage']
                for ch in ev.get('choices') or []:
                    d = ch.get('delta') or {}
                    out['reasoning'] += d.get('reasoning_content') or d.get('reasoning') or ''
                    out['content'] += d.get('content') or ''
                    for tc in d.get('tool_calls') or []:
                        t = out['tool_calls'].setdefault(tc.get('index', 0), {'id': None, 'type': 'function', 'function': {'name': '', 'arguments': ''}})
                        t['id'] = tc.get('id') or t['id']
                        f = tc.get('function') or {}
                        t['function']['name'] += f.get('name') or ''
                        t['function']['arguments'] += f.get('arguments') or ''
                    out['finish'] = ch.get('finish_reason') or out['finish']
                if cancel is not None and cancel.is_set():   # another branch of a fan-out already answered
                    out['cut'] = 'cancelled'
                    break
                if stop_thinking and not out['content'] and not out['tool_calls'] and out['reasoning']:
                    why = stop_thinking(out['reasoning'])
                    if why:
                        out['cut'] = why
                        break   # leaving the with-block closes the connection: the server stops generating
        return out

    def complete(self, body):
        t0 = time.time()
        shaped = self.shape(body)
        fan = self.profile.get('fanout') or {}
        k, m = int(fan.get('k') or 1), int(fan.get('m') or 1)
        if k > 1:
            result = self.fanout(shaped, k, min(m, k))
        else:
            result = self.attempt(shaped)
        if self.profile.get('tools'):
            split_thinking(result, (self.profile.get('think') or {}).get('end_tag', '</think>'))
        if self.profile.get('tools') and needs_call(shaped, result):
            calls, tokens = self.force_call(shaped, result)
            result['completion_tokens'] = (result.get('completion_tokens') or 0) + tokens
            result['forced'] = 'call' if calls else 'failed'
            if calls:
                result.update(content='', finish='tool_calls', tool_calls={i: {'id': None, 'type': 'function', 'function': {
                    'name': c['name'], 'arguments': json.dumps(c['arguments'], ensure_ascii=False)}} for i, c in enumerate(calls)})
        result['seconds'] = round(time.time() - t0, 1)
        if self.log:
            rec = dict(when=time.strftime('%F %T'), model=body.get('model'), seconds=result['seconds'], reasoning_chars=len(result['reasoning']),
                       content_chars=len(result['content']), tool_calls=len(result['tool_calls']), completion_tokens=result['completion_tokens'],
                       closed=result['cut'], finish=result['finish'], fanout=result.get('fanout'), forced=result.get('forced'),
                       forced_text=result.get('forced_text') if result.get('forced') == 'failed' else None)
            with LOG_LOCK, open(self.log, 'a') as f:
                f.write(json.dumps(rec) + '\n')
        return result

    def fanout(self, shaped, k, m):
        """short-m@k: the same request k times at once (different seeds); the first m to finish are kept, the rest cancelled;
        with m > 1 their final answers are voted on, ties going to the shortest thinking (shorter chains are more often
        right). Uses the server's parallel slots for one task: lower latency, often better accuracy."""
        cancel, done, lock, all_ = threading.Event(), [], threading.Lock(), []
        base_seed = shaped.get('seed') or int(time.time())

        def branch(i):
            r = self.attempt(dict(shaped, seed=base_seed + i), cancel)
            with lock:
                all_.append(r)
                if r['cut'] != 'cancelled' and len(done) < m:
                    done.append(r)
                    if len(done) >= m:
                        cancel.set()
        ts = [threading.Thread(target=branch, args=(i,), daemon=True) for i in range(k)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        if not done:
            raise RuntimeError('fan-out: no branch finished')
        votes = {}
        for r in done:
            votes.setdefault(final_answer(r), []).append(r)
        best = max(votes.values(), key=lambda rs: (len(rs), -min(len(r['reasoning']) for r in rs)))
        pick = min(best, key=lambda r: len(r['reasoning']))
        return dict(pick, completion_tokens=sum(r['completion_tokens'] for r in all_),
                    fanout=dict(k=k, m=m, finished=len(done), agree=len(best), answers=[a[:40] for a in votes]))

    def attempt(self, shaped, cancel=None):
        """One answer with the thinking techniques (cap, loop closing, nothink)."""
        th = self.profile.get('think') or {}
        cap, loops = th.get('cap_tokens'), th.get('loop_repeats')
        close = th.get('close') or 'Okay, I have thought enough; time to answer.'
        # llama.cpp renders a pre-filled reasoning_content as an open "<think>…" and the model goes on thinking (TwIL,
        # 2026-12-08: nothink still wrote 3,700 characters); the end tag must be part of the prefill for it to answer
        end = th.get('end_tag', '</think>') + '\n\n'
        prefill = None
        if th.get('nothink'):
            prefill = (th.get('nothink_text') or 'Okay, I have finished thinking.') + end

        def stop(reasoning):
            if cap and len(reasoning) / 4 >= cap:   # ~4 characters a token: no tokenizer call per delta
                return f'cap {cap} tokens'
            if loops:
                s = looping(reasoning, loops)
                if s:
                    return f'loop: "{s}"'
            return None

        first = None
        if prefill is None:
            first = self.stream(shaped, stop if (cap or loops) else None, cancel)
            if first['cut'] == 'cancelled':
                return dict(first, completion_tokens=len(first['reasoning'] + first['content']) // 4)
        if first is None or first['cut']:
            reasoning = (first['reasoning'].rstrip() + '\n\n' + close + end) if first else prefill
            cont = dict(shaped, messages=shaped['messages'] + [{'role': 'assistant', 'content': '', 'reasoning_content': reasoning}])
            second = self.stream(cont, cancel=cancel)
            shown = reasoning[:-len(end)]   # the client sees the thinking without the tag
            result = dict(second, reasoning=shown + (second['reasoning'] or ''),
                          cut='cancelled' if second['cut'] == 'cancelled' else (first['cut'] if first else 'nothink'))
            usage = [u for u in ((first or {}).get('usage'), second.get('usage')) if u]
        else:
            result, usage = first, [first['usage']] if first['usage'] else []
        result['completion_tokens'] = sum(u.get('completion_tokens') or 0 for u in usage)
        if first and first['cut'] and not first['usage']:   # a cut stream ends before its usage: ~4 characters a token
            result['completion_tokens'] += len(first['reasoning']) // 4
        return result

    def response(self, body, result):
        calls = [result['tool_calls'][i] for i in sorted(result['tool_calls'])]
        for i, c in enumerate(calls):
            c['id'] = c['id'] or f'call_{int(time.time() * 1000)}_{i}'
        msg = {'role': 'assistant', 'content': result['content'] or None, 'reasoning_content': result['reasoning'] or None}
        if calls:
            msg['tool_calls'] = calls
        usage = {'completion_tokens': result['completion_tokens']}
        return dict(id=f'tp-{time.time_ns()}', object='chat.completion', created=int(time.time()), model=body.get('model'),
                    choices=[{'index': 0, 'message': msg, 'finish_reason': 'tool_calls' if calls else (result['finish'] or 'stop')}],
                    usage=usage), calls


def handler(proxy):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):   # /v1/models and the like: passed through
            try:
                with urllib.request.urlopen(proxy.upstream + self.path.removeprefix('/v1'), timeout=30) as r:
                    self._send(r.status, json.load(r))
            except Exception as e:
                self._send(502, {'error': str(e)})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
            if not self.path.rstrip('/').endswith('/chat/completions'):
                return self._send(404, {'error': 'think-proxy serves /v1/chat/completions'})
            try:
                result = proxy.complete(body)
            except Exception as e:
                return self._send(502, {'error': f'{type(e).__name__}: {e}'})
            full, calls = proxy.response(body, result)
            if not body.get('stream'):
                return self._send(200, full)
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            base = {k: full[k] for k in ('id', 'created', 'model')} | {'object': 'chat.completion.chunk'}
            m = full['choices'][0]['message']
            deltas = [{'role': 'assistant'}]
            if m.get('reasoning_content'):
                deltas.append({'reasoning_content': m['reasoning_content']})
            if m.get('content'):
                deltas.append({'content': m['content']})
            if calls:
                deltas.append({'tool_calls': [dict(c, index=i) for i, c in enumerate(calls)]})
            for d in deltas:
                self.wfile.write(f"data: {json.dumps(base | {'choices': [{'index': 0, 'delta': d, 'finish_reason': None}]})}\n\n".encode())
            end = base | {'choices': [{'index': 0, 'delta': {}, 'finish_reason': full['choices'][0]['finish_reason']}], 'usage': full['usage']}
            self.wfile.write(f'data: {json.dumps(end)}\n\ndata: [DONE]\n\n'.encode())
            self.wfile.flush()
    return H


def serve(upstream, profile, port=0, log=None):
    """Start the proxy in this process; returns (port, stop)."""
    srv = ThreadingHTTPServer(('127.0.0.1', port), handler(Proxy(upstream, profile, log)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1], srv.shutdown


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--upstream', required=True, help='the model server, e.g. http://127.0.0.1:8090/v1')
    ap.add_argument('--profile', help='the techniques (JSON file); none: a plain pass-through that logs')
    ap.add_argument('--port', type=int, default=8097)
    ap.add_argument('--log')
    a = ap.parse_args()
    profile = json.loads(Path(a.profile).read_text()) if a.profile else {}
    profile = profile.get('profile', profile)   # profiles/<model>.json keeps the techniques under "profile"
    port, _ = serve(a.upstream, profile, a.port, a.log)
    print(f'think-proxy on http://127.0.0.1:{port}/v1 -> {a.upstream}', flush=True)
    threading.Event().wait()


if __name__ == '__main__':
    main()
