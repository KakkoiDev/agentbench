"""think-proxy's tools key (2026-12-09): LFM2.5-8B-A1B under pi's system prompt answered with tool calls written as JSON
text ({"commands": [{"keystrokes": ...}]}, {"analysis": ...}) in 8 of 8 replays, so pi saw a final answer and the run ended.
The proxy re-asks with the call start forced and turns LFM's own call syntax into a real tool call."""
import json, sys, threading, unittest, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'benches'))
import think_proxy as TP  # noqa: E402

TOOLS = [{'type': 'function', 'function': {'name': n, 'parameters': {'type': 'object', 'properties': {}}}} for n in ('read', 'bash', 'edit')]
LFM = {'call_start': '<|tool_call_start|>[', 'call_end': '<|tool_call_end|>', 'syntax': 'pythonic'}


class Fake:
    """An upstream like llama.cpp: /v1/chat/completions (streamed), /apply-template, /completion."""

    def __init__(self, chat_content, completions):
        self.chat_content, self.completions, self.prompts = chat_content, list(completions), []
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                if self.path == '/v1/chat/completions':
                    self.send_response(200)
                    self.end_headers()
                    for d in ({'reasoning_content': 'Let me look at the files.'}, {'content': fake.chat_content}):
                        self.wfile.write(f"data: {json.dumps({'choices': [{'index': 0, 'delta': d}]})}\n\n".encode())
                    self.wfile.write(b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}],"usage":{"completion_tokens":7}}\n\ndata: [DONE]\n\n')
                    return
                if self.path == '/apply-template':
                    out = {'prompt': '<|im_start|>system\nS<|im_end|>\n<|im_start|>assistant\n'}
                else:   # /completion
                    fake.prompts.append(body['prompt'])
                    out = {'content': fake.completions.pop(0) if fake.completions else 'oops', 'tokens_predicted': 5}
                data = json.dumps(out).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.srv.server_address[1]}/v1'


def ask(proxy_port, body):
    req = urllib.request.Request(f'http://127.0.0.1:{proxy_port}/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(req, timeout=30))


class ParsePythonic(unittest.TestCase):
    def test_one_call(self):
        self.assertEqual(TP.parse_pythonic("read(path='bank/ledger.py')"), [{'name': 'read', 'arguments': {'path': 'bank/ledger.py'}}])

    def test_several_calls_and_values(self):
        got = TP.parse_pythonic("bash(command='find . -name \"*.py\"', timeout=5), edit(path='a.py', edits=[{'oldText': 'x', 'newText': 'y'}])")
        self.assertEqual(got, [{'name': 'bash', 'arguments': {'command': 'find . -name "*.py"', 'timeout': 5}},
                               {'name': 'edit', 'arguments': {'path': 'a.py', 'edits': [{'oldText': 'x', 'newText': 'y'}]}}])

    def test_json_literals(self):   # the model sometimes writes JSON's true/false/null
        self.assertEqual(TP.parse_pythonic("read(path='a', raw=true, limit=null)"), [{'name': 'read', 'arguments': {'path': 'a', 'raw': True, 'limit': None}}])

    def test_not_a_call(self):
        for text in ("ls -la'", '', 'read(', "read('positional')", '__import__("os").system("x")'):
            self.assertIsNone(TP.parse_pythonic(text), text)


class NeedsCall(unittest.TestCase):
    def test_json_text_with_tools(self):
        self.assertTrue(TP.needs_call({'tools': TOOLS}, {'content': '\n\n{\n  "analysis": "First list files"', 'tool_calls': {}}))

    def test_empty_answer_with_tools(self):   # #84: 4 turns came back empty and ended their runs
        self.assertTrue(TP.needs_call({'tools': TOOLS}, {'content': '  \n', 'tool_calls': {}}))

    def test_final_summary_is_kept(self):
        self.assertFalse(TP.needs_call({'tools': TOOLS}, {'content': 'I added transfer() and the tests pass.', 'tool_calls': {}}))

    def test_no_tools_or_already_a_call(self):
        self.assertFalse(TP.needs_call({}, {'content': '{"a": 1}', 'tool_calls': {}}))
        self.assertFalse(TP.needs_call({'tools': TOOLS}, {'content': '{', 'tool_calls': {0: {}}}))


class CallInText(unittest.TestCase):
    """When forcing fails, a text answer shaped {"tool": {args}} (LFM's big edits, Python quotes inside) is the call."""
    NAMES = {'read', 'bash', 'edit'}

    def test_python_quoted_edit(self):
        text = """\n{\n  "edit": {\n    "path": "s.py",\n    "oldText": 'def f():\\n    return 1',\n    "newText": 'def f():\\n    return 2'\n  }\n}"""
        self.assertEqual(TP.call_in_text(text, self.NAMES), [{'name': 'edit', 'arguments': {'path': 's.py', 'oldText': 'def f():\n    return 1', 'newText': 'def f():\n    return 2'}}])

    def test_bash_with_json_words(self):
        self.assertEqual(TP.call_in_text('{"bash": {"command": "ls", "background": false}}', self.NAMES),
                         [{'name': 'bash', 'arguments': {'command': 'ls', 'background': False}}])

    def test_plans_and_unknown_tools_are_not_calls(self):
        for text in ('{"analysis": "first list files"}', '{"commands": [{"keystrokes": "ls"}]}', '{"edit": [{"oldText": "a"}]}',
                     '{"read": {"path": "a"}, "bash": {"command": "ls"}}', 'not json', '{"write": {"path": "a"}}'):
            self.assertIsNone(TP.call_in_text(text, self.NAMES), text)

    def test_end_to_end_after_failed_forcing(self):
        fake = Fake('{"read": {"path": "a.py"}}', ['nope', 'nope', 'nope'])
        port, stop = TP.serve(fake.url, {'tools': LFM})
        try:
            r = ask(port, {'model': 'm', 'tools': TOOLS, 'messages': [{'role': 'user', 'content': 'x'}]})
        finally:
            stop()
        self.assertEqual(r['choices'][0]['message']['tool_calls'][0]['function']['name'], 'read')


class LeakedThinking(unittest.TestCase):
    """LFM's last turn came back as 'thinking </think> answer' in the content (2026-12-09 smoke): the user saw the thinking."""
    def test_split_at_the_end_tag(self):
        r = {'reasoning': 'r1', 'content': 'more thinking\n</think>\nThe tests pass.'}
        TP.split_thinking(r, '</think>')
        self.assertEqual((r['reasoning'], r['content']), ('r1\nmore thinking', 'The tests pass.'))

    def test_open_tag_in_the_answer_is_dropped(self):
        r = {'reasoning': '', 'content': '\n<think>\nWe are done.\n</think>\nDone: added transfer().'}
        TP.split_thinking(r, '</think>')
        self.assertEqual((r['reasoning'], r['content']), ('We are done.', 'Done: added transfer().'))

    def test_plain_answer_untouched(self):
        r = {'reasoning': 'r', 'content': 'Use </think> tags? No: just an answer.'.replace('</think>', 'think')}
        TP.split_thinking(r, '</think>')
        self.assertEqual(r['content'], 'Use think tags? No: just an answer.')


class EndToEnd(unittest.TestCase):
    def body(self):
        return {'model': 'm', 'tools': TOOLS, 'messages': [{'role': 'system', 'content': 'S'}, {'role': 'user', 'content': 'fix it'}]}

    def test_json_text_becomes_a_tool_call(self):
        fake = Fake('\n\n{"commands": [{"keystrokes": "ls -la\\n"}]}', ["bash(command='ls -la')]"])
        port, stop = TP.serve(fake.url, {'tools': LFM})
        try:
            r = ask(port, self.body())
        finally:
            stop()
        msg = r['choices'][0]['message']
        self.assertEqual(r['choices'][0]['finish_reason'], 'tool_calls')
        self.assertEqual([(c['function']['name'], json.loads(c['function']['arguments'])) for c in msg['tool_calls']], [('bash', {'command': 'ls -la'})])
        self.assertIsNone(msg['content'])
        # the forced turn keeps the model's own thinking and starts the call
        self.assertTrue(fake.prompts[0].endswith('<think>Let me look at the files.</think>\n<|tool_call_start|>['), fake.prompts[0][-120:])

    def test_unknown_tool_name_is_retried(self):
        fake = Fake('{"plan": "x"}', ["ls(path='.')]", "read(path='a.py')]"])
        port, stop = TP.serve(fake.url, {'tools': LFM})
        try:
            r = ask(port, self.body())
        finally:
            stop()
        self.assertEqual(r['choices'][0]['message']['tool_calls'][0]['function']['name'], 'read')

    def test_unparsable_every_try_keeps_the_text(self):
        fake = Fake('{"plan": "x"}', ["ls -la'", 'nope', 'still not'])
        port, stop = TP.serve(fake.url, {'tools': LFM})
        try:
            r = ask(port, self.body())
        finally:
            stop()
        self.assertEqual(r['choices'][0]['message']['content'], '{"plan": "x"}')
        self.assertNotIn('tool_calls', r['choices'][0]['message'])

    def test_off_without_the_key(self):
        fake = Fake('{"plan": "x"}', ["read(path='a.py')]"])
        port, stop = TP.serve(fake.url, {})
        try:
            r = ask(port, self.body())
        finally:
            stop()
        self.assertEqual(fake.prompts, [])
        self.assertEqual(r['choices'][0]['message']['content'], '{"plan": "x"}')


if __name__ == '__main__':
    unittest.main()
