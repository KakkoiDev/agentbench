#!/usr/bin/env python3
"""The quick check every new model goes through first (2026-12-07, owner: "the model release pace is too fast ... have a
quick smoke test that every model goes through to evaluate basic intelligence, memory usage and speed"). About 15 minutes
a model, one model on the GPU at a time (run it as a queue job). Only a model that beats the current leader here earns
the slow benches (smoke, screen, full) and our improvement work (docs/model-playbook.md).

Two stages (2026-12-11, owner: "does it work, then quick tests (including, does it handle parallel requests)"):
  1. works    a few minutes: the model loads, answers "Say OK." and 17*23 right, each within WORKS_LIMIT_S (2 min), then
              two requests sent at once both come back right. A model that fails stops here, with the reason in the
              table (Majorana-1 on llama.cpp-mach: 0.5 tok/s prompt reading); none of the slow tests below run.
  2. quick tests, ~15 minutes, all through the model's OpenAI-compatible server (Ollama, mlx-vlm, mlx-lm, llama.cpp: any
     engine in benches/local_engines.py, or an Ollama tag):

  memory    the server's phys_footprint once loaded (idle) and its peak over the whole check (GB)
  speed     prompt reading at ~4k and ~32k tokens (tok/s, time to the first token with thinking off, fresh prompts so no
            prefix cache helps) and writing (tok/s on a ~500-token answer, thinking off)
  window    recall of a fact hidden in ~32k tokens of real code (2 depths) and ~4k (1): 3 questions
  smarts    12 short auto-graded questions at the model's own sampling, thinking "low" where the server takes an effort:
            arithmetic and word problems (4), letter counting (1), three Python tasks run against hidden tests in a
            sandbox (no network, writes only in a temp folder), one tool call, one exact-JSON answer, Japanese -> English
            and French; also the tokens and seconds each answer took (a model that thinks 10x longer is 10x slower in use)
  parallel  1, 2 and 4 requests at once (different word problems, thinking off): total writing tok/s, seconds per
            request, answers right; a level above what the server takes at once (llama.cpp -np, Ollama's parallel
            setting, mlx 1) still runs, marked queued (the extra requests wait their turn: does it serve them all right?);
            a level that would leave under 2 GB free is skipped and says why (2026-12-08, owner: "make sure the initial smoke
            contains a parallel work test"; parallel requests follow memory)
  placement where the weights and the graph run (2026-12-11, owner: "make the cheap improvements part of our routine
            quick/hardening benches"): llama.cpp models load once with --verbose before the check (the weights' MiB per
            device, and the graph's splits: 1 is one GPU piece); Ollama models from `ollama ps`; MLX runs on the GPU.
            Majorana-1 said "offloaded 49/49 layers" with 5,290 MiB in CPU memory (0.11 tok/s), and with flash attention
            on its graph ran in 579 pieces: both cost 5x or more and show nowhere else. A failure is a playbook step.
  agent     one real coding-agent task (agentic-v1 bugfix-inventory, agentbox, thinking high, 10 min cap): solved or not

    cd ~/Code/colibri-poc
    .venv/bin/python benches/quick_check.py MODEL [MODEL ...]     MODEL: an Ollama tag (inkling-2-mini:26b-a5b-iq3) or an
                                                                    engine id (mlxvlm/inkling-2-mini-mlx-3bit)
    .venv/bin/python benches/quick_check.py report                  the table of every model checked so far
    .venv/bin/python benches/quick_check.py MODEL --parallel-only   only the parallel-work test, added to an earlier check
    .venv/bin/python benches/quick_check.py MODEL --placement-only  only the placement check, added to an earlier check
    queue:  .venv/bin/python results/bench_queue.py add script "benches/quick_check.py MODEL"

Writes results/quick-check/<model>.json (one per model; a rerun replaces it) and results/quick-check/README.md (the table).
"""
import json, re, subprocess, sys, tempfile, threading, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'benches'))
import local_engines as LE   # noqa: E402
sys.path.insert(0, str(ROOT))
import bench_env   # noqa: E402

OUT = ROOT / 'results/quick-check'
LONG = '--long' in sys.argv
PARALLEL_ONLY = '--parallel-only' in sys.argv   # add the parallel-work test to a model already checked (~2 min)
PLACEMENT_ONLY = '--placement-only' in sys.argv   # add the placement check to a model already checked (~1 min)
PLACEMENT_MAX_CPU = 0.15   # share of the weights in CPU memory still normal (llama.cpp keeps the token embeddings there)
PLACEMENT_MAX_SPLITS = 3   # graph pieces: 1 is all on the GPU; each extra one is a trip through the CPU every token
THINK_OFF = '--think-off' in sys.argv   # the 12 questions with thinking off (results saved as MODEL@think-off)
SMARTS_EFFORT = 'none' if THINK_OFF else 'low'   # also a ~96k-token prompt: peak memory and reading speed near the full window
OLLAMA = 11434
SANDBOX = """(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath (param "TMP")) (literal "/dev/null"))
"""
ITEM_TIMEOUT = 300      # seconds an answer may take
SMARTS_BUDGET = 900     # seconds for all 12 questions; the rest is marked not run (a model this slow fails the check anyway)


# ---------------------------------------------------------------- the server

class Server:
    """Start (engine models) or reach (Ollama) the model's server; requests, memory."""

    def __init__(self, model):
        self.model = model
        engine = model.split('/', 1)[0]
        if engine in LE.ENGINES and model in LE.MODELS:
            self.kind, self.port = 'engine', LE.ENGINES[engine]['port']
            self.name = LE.MODELS[model].get('id', model.split('/', 1)[1])
            self.pi_model = model
        else:
            self.kind, self.port = 'ollama', OLLAMA
            self.name = model.split('/', 1)[1] if model.startswith('ollama/') else model
            self.pi_model = 'ollama/' + self.name
        self._stop = None

    def start(self):
        if self.kind == 'engine':
            self._stop = LE.serve(self.model)

    def stop(self):
        if self._stop:
            self._stop()
            self._stop = None
        elif self.kind == 'ollama':   # unload, so the next job has the memory
            try:
                self.post('/api/generate', dict(model=self.name, keep_alive=0), timeout=60)
            except Exception:
                pass

    def post(self, path, body, timeout=ITEM_TIMEOUT):
        req = urllib.request.Request(f'http://127.0.0.1:{self.port}{path}', json.dumps(body).encode(),
                                     {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + LE.api_key(self.model.split('/', 1)[0]) if self.kind == 'engine' else 'Bearer local'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)

    def pid(self):
        """The process that holds the weights: the engine's server, or Ollama's runner for this model."""
        if self.kind == 'engine':
            out = subprocess.run(['lsof', '-ti', f'tcp:{self.port}', '-sTCP:LISTEN'], capture_output=True, text=True).stdout.split()
            return int(out[0]) if out else None
        # Ollama runs a model as `ollama runner` (older) or its bundled `llama-server` (2026-12): the biggest one holds the weights
        pids = subprocess.run(['pgrep', '-f', 'ollama runner|Ollama.app/Contents/Resources/llama-server'], capture_output=True, text=True).stdout.split()
        return max((int(p) for p in pids), key=lambda p: footprint_gb(p) or 0, default=None)

    def stream(self, messages, max_tokens, effort=None, tools=None, timeout=ITEM_TIMEOUT):
        """One chat request: time to the first token, the answer, reasoning, tool calls, token counts."""
        if self.kind == 'ollama':
            return self.ollama_chat(messages, max_tokens, effort, tools, timeout)
        return self.openai_stream(messages, max_tokens, effort, tools, timeout)

    def ollama_chat(self, messages, max_tokens, effort, tools, timeout):
        """Ollama's own /api/chat (2026-12-07): it reports exact prompt-reading and writing times and returns the thinking
        apart; its OpenAI-compatible stream delivered Inkling's answer in one final chunk (no timing, recall answers lost)."""
        think = False if effort == 'none' else (effort or True)
        body = dict(model=self.name, messages=messages, stream=False, think=think, options=dict(num_predict=max_tokens))
        if tools:
            body['tools'] = tools
        t0 = time.time()
        try:
            d = self.post('/api/chat', body, timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code == 400 and think not in (True, False):   # a model without effort levels: plain thinking on
                body['think'] = True
                d = self.post('/api/chat', body, timeout=timeout)
            else:
                raise
        total = time.time() - t0
        m = d.get('message') or {}
        prompt_s = (d.get('prompt_eval_duration') or 0) / 1e9
        load_s = (d.get('load_duration') or 0) / 1e9
        calls = [dict(name=(c.get('function') or {}).get('name', ''), arguments=json.dumps((c.get('function') or {}).get('arguments') or {}))
                 for c in m.get('tool_calls') or []]
        return dict(content=m.get('content') or '', reasoning=m.get('thinking') or '', calls=calls,
                    ttft=round(load_s + prompt_s, 2), total=round(total, 2), prompt_tokens=d.get('prompt_eval_count'),
                    completion_tokens=d.get('eval_count'), decode_s=(d.get('eval_duration') or 0) / 1e9)

    def openai_stream(self, messages, max_tokens, effort=None, tools=None, timeout=ITEM_TIMEOUT):
        body = dict(model=self.name, messages=messages, max_tokens=max_tokens, stream=True, stream_options={'include_usage': True})
        if effort:
            body['reasoning_effort'] = effort
        if tools:
            body['tools'] = tools
        req = urllib.request.Request(f'http://127.0.0.1:{self.port}/v1/chat/completions', json.dumps(body).encode(),
                                     {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + (LE.api_key(self.model.split('/', 1)[0]) if self.kind == 'engine' else 'local')})
        t0, first, content, reasoning, chunks, usage, calls = time.time(), None, [], [], 0, {}, {}
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for raw in r:
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:') or line == 'data: [DONE]':
                    continue
                try:
                    d = json.loads(line[5:])
                except ValueError:
                    continue
                usage = d.get('usage') or usage
                for ch in d.get('choices') or []:
                    delta = ch.get('delta') or {}
                    text = delta.get('content') or ''
                    think = delta.get('reasoning_content') or delta.get('reasoning') or ''
                    for tc in delta.get('tool_calls') or []:
                        c = calls.setdefault(tc.get('index', 0), {'name': '', 'arguments': ''})
                        f = tc.get('function') or {}
                        c['name'] += f.get('name') or ''
                        c['arguments'] += f.get('arguments') or ''
                    if text or think or delta.get('tool_calls'):
                        first = first or time.time()
                        chunks += 1
                    content.append(text)
                    reasoning.append(think)
                if time.time() - t0 > timeout:
                    break
        end = time.time()
        return dict(content=''.join(content), reasoning=''.join(reasoning), calls=list(calls.values()),
                    ttft=round((first or end) - t0, 2), total=round(end - t0, 2),
                    prompt_tokens=usage.get('prompt_tokens'), completion_tokens=usage.get('completion_tokens') or chunks)


def rss_gb(pid):
    """Resident memory including file-mapped pages (Ollama's llama-server maps the model file: phys_footprint leaves
    those out, so an 18.5 GB model showed 8 GB; 2026-12-07)."""
    out = subprocess.run(['ps', '-o', 'rss=', '-p', str(pid)], capture_output=True, text=True).stdout.strip()
    return round(int(out) / 1e6, 2) if out.isdigit() else None


def memory_gb(pid):
    """The larger of the two: MLX copies weights into its own buffers (footprint), llama.cpp maps them (resident)."""
    return max(footprint_gb(pid) or 0, rss_gb(pid) or 0) or None


def footprint_gb(pid):
    out = subprocess.run(['footprint', '-p', str(pid)], capture_output=True, text=True).stdout
    m = re.search(r'phys_footprint:\s*([\d.]+)\s*([KMG])B', out) or re.search(r'Footprint:\s*([\d.]+)\s*([KMG])B', out)
    return round(float(m.group(1)) / {'K': 1e6, 'M': 1e3, 'G': 1}[m.group(2)], 2) if m else None


class Peak:
    def __init__(self, srv):
        self.srv, self.peak, self.run = srv, 0.0, True
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while self.run:
            pid = self.srv.pid()
            if pid:
                self.peak = max(self.peak, memory_gb(pid) or 0)
            time.sleep(2)


# ---------------------------------------------------------------- speed and window

def corpus(chars, seed):
    files = sorted(p for p in (ROOT / 'benches').rglob('*.py') if p.stat().st_size < 200_000)
    text, i = f'# run {seed}\n', seed % 7
    while len(text) < chars:
        p = files[i % len(files)]
        text += f'\n# ===== file {p.relative_to(ROOT)} =====\n' + p.read_text(errors='replace')
        i += 1
    return text[:chars]


def window_and_speed(srv):
    res, seed = dict(prefill={}, recall=[]), int(time.time())
    for k, (tokens, depth) in enumerate([(4_000, 0.5), (32_000, 0.2), (32_000, 0.8)]):
        value = f'{["amber", "cobalt", "quartz"][k]}-otter-{100 + 37 * (seed % 97) + k}'
        hay = corpus(int(tokens * 2.7), seed + k)
        cut = hay.rfind('\n', 0, int(len(hay) * depth)) + 1
        prompt = hay[:cut] + f'DEPLOY_CODENAME = "{value}"\n' + hay[cut:] + '\n\nIn the code above, what is the value of DEPLOY_CODENAME? Answer with the value only.'
        try:
            # 2026-12-09: llama.cpp templates (Flint's) ignore effort none: 60 tokens ended inside the thinking, an empty
            # answer (Flint 0/3 on llama.cpp, 3/3 on Ollama; with room it answers at 4k and 32k). Thinking models get room.
            # 2026-12-11: LFM2.5 on Ollama answered '' at 60 tokens (0/3; 3/3 on llama.cpp with room): every model gets room
            room = 4000
            r = srv.stream([{'role': 'user', 'content': prompt}], room, effort='none', timeout=1200)
        except Exception as e:
            res['recall'].append(dict(tokens=tokens, depth=depth, error=str(e)[:200]))
            continue
        ok = value in r['content'] + r['reasoning']
        res['recall'].append(dict(tokens=r['prompt_tokens'] or tokens, depth=depth, ok=ok, answer=r['content'].strip()[:60]))
        if k < 2:   # the first of each size: fresh, nothing cached
            pt = r['prompt_tokens'] or tokens
            res['prefill'][f'{tokens // 1000}k'] = dict(tokens=pt, seconds=r['ttft'], tok_s=round(pt / max(r['ttft'], 0.01)))
    try:
        r = srv.stream([{'role': 'user', 'content': 'Write a Python module: a token-bucket rate limiter class with refill by elapsed time, '
                        'a decorator using it, thread safety and docstrings. Code only.'}], 500, effort='none')
        res['decode_tok_s'] = round((r['completion_tokens'] or 0) / max(r.get('decode_s') or (r['total'] - r['ttft']), 0.1), 1)
    except Exception as e:
        res['decode_error'] = str(e)[:200]
    return res


def long_prompt(srv, tokens=96_000, chars_per_token=2.7):
    """One recall at ~96k tokens (most of a 128k window): prompt reading speed there and, through the Peak sampler,
    the memory a long session really takes."""
    seed = int(time.time())
    value = f'granite-otter-{seed % 997}'
    hay = corpus(int(tokens * chars_per_token), seed)
    cut = hay.rfind('\n', 0, len(hay) // 2) + 1
    prompt = hay[:cut] + f'DEPLOY_CODENAME = "{value}"\n' + hay[cut:] + '\n\nIn the code above, what is the value of DEPLOY_CODENAME? Answer with the value only.'
    try:
        r = srv.stream([{'role': 'user', 'content': prompt}], 60, effort='none', timeout=2400)
    except Exception as e:
        return dict(error=str(e)[:200])
    pt = r['prompt_tokens'] or tokens
    return dict(tokens=pt, ok=value in r['content'] + r['reasoning'], seconds=r['ttft'], tok_s=round(pt / max(r['ttft'], 0.01)))


# ---------------------------------------------------------------- smarts

def last_number(s):
    nums = re.findall(r'-?\d+(?:\.\d+)?', s.replace(',', ''))
    return nums[-1] if nums else None


def run_python(code, tests):
    """The model's code plus hidden tests, in a sandbox: no network, writes only in its temp folder, 20 s."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = str(Path(tmp).resolve())
        (Path(tmp) / 't.py').write_text(code + '\n\n' + tests + '\nprint("ALL_PASS")\n')
        try:
            r = subprocess.run(['sandbox-exec', '-p', SANDBOX, '-D', f'TMP={tmp}', '/usr/bin/python3', '-I', 't.py'],
                               cwd=tmp, capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            return False
        return 'ALL_PASS' in r.stdout


def code_of(s):
    blocks = re.findall(r'```(?:python|py)?\s*\n(.*?)```', s, flags=re.S)
    return max(blocks, key=len) if blocks else s


TOOLS = [{'type': 'function', 'function': {'name': 'get_weather', 'description': 'Current weather for a city',
          'parameters': {'type': 'object', 'properties': {'city': {'type': 'string'}, 'unit': {'type': 'string', 'enum': ['C', 'F']}}, 'required': ['city']}}},
         {'type': 'function', 'function': {'name': 'send_email', 'description': 'Send an email',
          'parameters': {'type': 'object', 'properties': {'to': {'type': 'string'}, 'subject': {'type': 'string'}, 'body': {'type': 'string'}},
                         'required': ['to', 'subject', 'body']}}}]


def tool_ok(r):
    for c in r['calls']:
        try:
            a = json.loads(c['arguments'] or '{}')
        except ValueError:
            continue
        if c['name'] == 'send_email' and a.get('to', '').lower() == 'bob@example.com' and 'lunch' in a.get('subject', '').lower() \
                and re.search(r'\b(10|ten)\b', a.get('body', '').lower()):
            return True
    return False


def json_ok(s):
    m = re.search(r'\{.*\}', s, flags=re.S)
    if not m or s.strip().strip('`').replace('json', '', 1).strip() != m.group(0).strip():
        return False   # "nothing else": only the object (a ```json fence around it is accepted)
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return False
    return set(d) == {'city', 'country'} and 'paris' in str(d['city']).lower() and 'france' in str(d['country']).lower()


ITEMS = [   # (id, kind, prompt, max_tokens, grade(result) -> bool)
    ('minutes', 'math', 'A train leaves at 14:35 and arrives at 17:10 the same day. How many minutes is the trip? Answer with the number only.', 2048,
     lambda r: last_number(r['content']) == '155'),
    ('arith', 'math', 'What is 37 * 43 - 128? Answer with the number only.', 2048, lambda r: last_number(r['content']) == '1463'),
    ('boxes', 'math', 'Box A has twice as many apples as box B. Box C has 5 fewer apples than box A. Together the three boxes hold 45 apples. '
     'How many apples are in box B? Answer with the number only.', 3072, lambda r: last_number(r['content']) == '10'),
    ('youngest', 'logic', 'Alice is older than Bob. Carol is younger than Bob. Dave is older than Alice. Who is the youngest? Answer with one name.', 2048,
     lambda r: 'carol' in r['content'].lower() and not any(n in r['content'].lower() for n in ('alice', 'dave'))),
    ('letters', 'logic', 'How many times does the letter "r" appear in the words "strawberry raspberry"? Answer with the number only.', 3072,
     lambda r: last_number(r['content']) == '6'),
    ('ipv4', 'code', 'Write a Python function is_valid_ipv4(s: str) -> bool: True for a dotted-quad IPv4 address (four decimal numbers 0-255, '
     'no leading zeros except "0" itself, nothing else in the string). Reply with the code only.', 4096,
     lambda r: run_python(code_of(r['content']), 'assert is_valid_ipv4("192.168.0.1")\nassert is_valid_ipv4("0.0.0.0")\nassert is_valid_ipv4("255.255.255.255")\n'
                          'assert not is_valid_ipv4("256.1.1.1")\nassert not is_valid_ipv4("01.2.3.4")\nassert not is_valid_ipv4("1.2.3")\n'
                          'assert not is_valid_ipv4("1.2.3.4.5")\nassert not is_valid_ipv4("a.b.c.d")\nassert not is_valid_ipv4(" 1.2.3.4")\nassert not is_valid_ipv4("1..2.3")')),
    ('intervals', 'code', 'Write a Python function merge_intervals(intervals: list[list[int]]) -> list[list[int]] that merges overlapping or touching '
     'closed intervals and returns them sorted by start. The input may be unsorted and empty. Reply with the code only.', 4096,
     lambda r: run_python(code_of(r['content']), 'assert merge_intervals([]) == []\nassert merge_intervals([[1,3],[2,6],[8,10],[15,18]]) == [[1,6],[8,10],[15,18]]\n'
                          'assert merge_intervals([[5,7],[1,2],[2,4]]) == [[1,4],[5,7]]\nassert merge_intervals([[1,4],[2,3]]) == [[1,4]]\nassert merge_intervals([[3,3]]) == [[3,3]]')),
    ('bugfix', 'code', 'This function should return the k most frequent words of a text (case-insensitive, words are runs of letters), ties broken '
     'alphabetically, but it has bugs. Reply with the fixed function only.\n\n```python\nimport re\nfrom collections import Counter\n\n'
     'def top_words(text, k):\n    words = re.findall(r"[a-z]+", text)\n    counts = Counter(words)\n    ranked = sorted(counts, key=lambda w: counts[w])\n'
     '    return ranked[:k]\n```', 4096,
     lambda r: run_python('import re\nfrom collections import Counter\n' + code_of(r['content']),
                'assert top_words("b a B c a b", 2) == ["b", "a"]\nassert top_words("Dog cat dog CAT bird", 2) == ["cat", "dog"]\n'
                'assert top_words("x", 5) == ["x"]\nassert top_words("", 3) == []')),
    ('tool', 'tools', "Email bob@example.com with the subject 'Lunch' and tell him I'll be 10 minutes late.", 2048, tool_ok),
    ('json', 'format', 'Give the city and country of the Eiffel Tower as a JSON object with exactly the keys "city" and "country", and nothing else.', 2048,
     lambda r: json_ok(r['content'])),
    ('ja', 'language', '次の文を英語に翻訳してください。翻訳だけを答えてください。\n\n明日の会議は午後三時に始まります。', 2048,
     lambda r: all(w in r['content'].lower() for w in ('tomorrow', 'meeting')) and any(w in r['content'].lower() for w in ('3', 'three'))
     and not re.search(r'[぀-ヿ]', r['content'])),
    ('fr', 'language', 'Réponds en français, en une phrase : quelle est la capitale du Canada ?', 2048,
     lambda r: 'ottawa' in r['content'].lower() and any(w in r['content'].lower() for w in (' est ', 'capitale'))),
]


def smarts(srv):
    rows, t0 = [], time.time()
    for iid, kind, prompt, max_tokens, grade in ITEMS:
        if time.time() - t0 > SMARTS_BUDGET:
            rows.append(dict(id=iid, kind=kind, ok=False, skipped='time budget'))
            continue
        try:
            r = srv.stream([{'role': 'user', 'content': prompt}], max_tokens, effort=SMARTS_EFFORT, tools=TOOLS if kind == 'tools' else None)
            ok = bool(grade(r))
            rows.append(dict(id=iid, kind=kind, ok=ok, seconds=r['total'], tokens=r['completion_tokens'],
                             answer=(r['content'] or json.dumps(r['calls']))[:160]))
        except Exception as e:
            rows.append(dict(id=iid, kind=kind, ok=False, error=str(e)[:200]))
        print(srv.model, iid, rows[-1].get('ok'), rows[-1].get('seconds'), rows[-1].get('tokens'), flush=True)
    return rows


# ---------------------------------------------------------------- stage 1: does it work

# 2026-12-11 (owner: "make sure our way of checking models: does it work, then quick tests (including, does it handle
# parallel requests)"). Majorana-1 on the llama.cpp-mach fork loaded fine but read prompts at 0.5 tok/s; the old check went
# straight into 32k-token prompts and would have spent hours before failing. A few minutes answer "does it work" first.
WORKS_LIMIT_S = 120   # seconds each answer may take (wall clock); a model slower than this is not usable for our work
WORKS_ITEMS = [   # (question, check, what a wrong answer means)
    ('Say OK.', lambda a: bool(a.strip()), 'no answer'),
    ('What is 17*23? Answer with the number only.', lambda a: last_number(a) == '391', 'wrong answer'),
]


def works(srv):
    """Stage 1: the model answers two short questions right, each within WORKS_LIMIT_S, then two requests sent at once
    both come back right. Thinking models get room to finish thinking (some templates ignore effort none)."""
    # room to finish: a model may think or show working first (LFM2.5 on Ollama: 200 tokens cut its working); the time
    # limit bounds the cost
    room = 4000
    out = dict(ok=False, items=[], limit_s=WORKS_LIMIT_S)

    def ask(q):
        t = time.time()
        try:
            r = srv.stream([{'role': 'user', 'content': q}], room, effort='none', timeout=WORKS_LIMIT_S)
        except Exception as e:
            secs = round(time.time() - t, 1)
            return dict(q=q, ok=False, seconds=secs, why=('too slow: ' if secs >= WORKS_LIMIT_S * 0.95 or 'timed out' in str(e) else '') + str(e)[:160])
        secs = round(time.time() - t, 1)
        if secs > WORKS_LIMIT_S:
            return dict(q=q, ok=False, seconds=secs, why=f'too slow: {secs} s (limit {WORKS_LIMIT_S} s)')
        a = (r['content'] or '').strip()
        return dict(q=q, seconds=secs, tokens=r.get('completion_tokens'), full=a, answer=a[-80:], ok=True,
                    tok_s=round((r.get('completion_tokens') or 0) / max(secs, 0.01), 1))

    for q, good, wrong in WORKS_ITEMS:
        x = ask(q)
        if x['ok'] and not good(x.pop('full')):
            x.update(ok=False, why=f"{'no answer' if not x['answer'] else wrong}: {x['answer']!r}")
        out['items'].append(x)
        print(srv.model, 'works', x, flush=True)
        if not x['ok']:
            out['why'] = f"{q!r}: {x['why']}"
            return out
    # two requests at once: a server that errors, hangs or mixes answers up when work overlaps fails here
    (q1, a1), (q2, a2) = PARALLEL_ITEMS[:2]
    res = [None, None]
    t = time.time()
    ts = [threading.Thread(target=lambda i, q: res.__setitem__(i, ask(q + ' Show brief working, then end with "Answer: <number>".')), args=(i, q))
          for i, q in enumerate((q1, q2))]
    for th in ts:
        th.start()
    for th in ts:
        th.join()
    # complete answers, not right ones: whether the server works is asked here, how smart the model is in the quick tests
    # (LFM2.5 got one of these wrong at its own sampling)
    fulls = [r.pop('full', '') for r in res]
    bad = [r.get('why') or f"incomplete answer: {r.get('answer')!r}" for r, f in zip(res, fulls)
           if not r['ok'] or not re.search(r'answer:\s*\S*\d', f, re.I)]
    out['together'] = dict(ok=not bad, seconds=round(time.time() - t, 1), answers=[r.get('answer') for r in res],
                           right=sum(last_number(f) == a for f, a in zip(fulls, (a1, a2))))
    print(srv.model, 'works together', out['together'], flush=True)
    if bad:
        out['why'] = 'two requests at once: ' + '; '.join(bad)
        return out
    out['ok'] = True
    return out


# ---------------------------------------------------------------- parallel work

PARALLEL_ITEMS = [   # (question, answer): different questions, so no request is served from another's cache
    ('A shop sells pens at 17 yen and notebooks at 230 yen. I buy 23 pens and 4 notebooks. How much do I pay in yen?', '1311'),
    ('A train leaves at 09:47 and arrives at 14:12 the same day. A second train takes 38 minutes less. How many minutes does the second train take?', '227'),
    ('A tank holds 1200 litres. It is 35% full and a pump adds 45 litres a minute. How many minutes until it is full?', '18'),
    ('Three friends share a bill of 8,460 yen. One pays 1,500 yen more than each of the other two, who pay the same. How much does he pay in yen?', '3820'),
]
FREE_FLOOR_GB = 2.0


def max_parallel(srv):
    """How many requests the server takes at once: llama.cpp's -np, mlx servers 1, Ollama its daemon's setting."""
    if srv.kind == 'ollama':
        return bench_env.ollama_parallel() or 1
    m, engine = LE.MODELS[srv.model], srv.model.split('/', 1)[0]
    if engine != 'llamacpp':
        return 1
    args = m.get('args', [])
    return int(args[len(args) - 1 - args[::-1].index('-np') + 1]) if '-np' in args else 1


def parallel(srv, levels=(1, 2, 4)):
    out, cap = [], max_parallel(srv)
    for n in levels:
        free = bench_env.memory()['free_gb']
        if free < FREE_FLOOR_GB:
            out.append(dict(n=n, skipped=f'{free} GB free (floor {FREE_FLOOR_GB})'))
            continue
        items, res = PARALLEL_ITEMS[:n], [None] * n

        def one(i):
            q, _ = items[i]
            try:
                res[i] = srv.stream([{'role': 'user', 'content': q + ' Show brief working, then end with "Answer: <number>".'}], 600, effort='none')
            except Exception as e:
                res[i] = dict(error=str(e)[:200])
        t0 = time.time()
        ts = [threading.Thread(target=one, args=(i,)) for i in range(n)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        wall = time.time() - t0
        done = [r for r in res if 'error' not in r]
        toks = sum(r.get('completion_tokens') or 0 for r in done)
        right = sum(last_number(r['content']) == a for r, (_, a) in zip(res, items) if 'error' not in r)
        # above the server's slots the extra requests wait their turn: still run (owner 2026-12-11: does it handle
        # parallel requests), marked queued so the tok/s is read as one-at-a-time work
        out.append(dict(n=n, **({'queued': True, 'slots': cap} if n > cap else {}), wall_s=round(wall, 1), tok_s=round(toks / max(wall, 0.1), 1), tokens=toks, right=right,
                        errors=n - len(done), latency_s=sorted(r['total'] for r in done), free_gb_before=free))
        print(srv.model, 'parallel', out[-1], flush=True)
    base = next((x['tok_s'] for x in out if x['n'] == 1 and 'tok_s' in x), None)
    for x in out:
        if base and 'tok_s' in x:
            x['speedup'] = round(x['tok_s'] / base, 2)
    return out


# ---------------------------------------------------------------- agent task

def agent_task(srv):
    name = f'quick-{srv.model.replace("/", "-").replace(":", "-")}-{int(time.time())}'
    t = time.time()
    stop = LE.serve(srv.model) if srv.kind == 'engine' else None
    try:
        subprocess.run([str(ROOT / '.venv/bin/python'), 'agent_bench.py', 'run', '--bench', 'agentic-v1', '--name', name, '--model', srv.pi_model,
                        '--thinking', 'high', '--timeout', '600', '--harness', 'agentbox', '--only', 'bugfix-inventory'],
                       cwd=ROOT, capture_output=True, timeout=1500)
    except subprocess.TimeoutExpired:
        pass
    finally:
        if stop:
            stop()
        srv.stop()
    try:
        r = json.loads((ROOT / f'results/agentic-v1-{name}/bugfix-inventory/result.json').read_text())
    except (OSError, ValueError):
        r = {}
    return dict(run=f'results/agentic-v1-{name}', solved=bool(r.get('solved')), hidden=f"{r.get('hidden_passed')}/{r.get('hidden_total')}",
                wall_s=r.get('wall_s') or round(time.time() - t))


# ---------------------------------------------------------------- the check and the table

# ---------------------------------------------------------------- placement: where the weights and the graph run

def placement_from_log(text):
    """From a llama.cpp --verbose load log: weight MiB in CPU and GPU memory, and the token graph's splits. ok None
    when the log lacks the lines (a log without --verbose); 'offloaded N/N layers' is not used: it was true for
    Majorana-1 with 97% of its weights in CPU memory."""
    cpu = gpu = 0.0
    seen = False
    for dev, mib in re.findall(r'load_tensors:\s+(\S+) model buffer size =\s+([\d.]+) MiB', text):
        seen = True
        if dev.startswith('CPU'):
            cpu += float(mib)
        else:
            gpu += float(mib)
    sp = re.findall(r'splits = (\d+)(?: / (\d+))?', text)
    splits = int(sp[-1][1] or sp[-1][0]) if sp else None   # the token-generation graph's (the second when they differ)
    out = dict(cpu_mib=round(cpu, 2), gpu_mib=round(gpu, 2), splits=splits, ok=None, why=None)
    if not seen:
        out['why'] = 'no buffer lines in the log'
        return out
    if cpu + gpu == 0:   # some builds list only empty buffers (not the mapped ones): judge the graph alone
        out.update(cpu_mib=None, gpu_mib=None, note='weights placement unknown: the log lists only empty buffers')
        if splits is None:
            out['why'] = 'no graph splits line in the log'
            return out
    why = []
    share = cpu / (cpu + gpu) if cpu + gpu else 0
    if share > PLACEMENT_MAX_CPU:
        why.append(f'{cpu:,.0f} MiB of weights ({share:.0%}) in CPU memory: an op without GPU code for this weight type')
    if splits is not None and splits > PLACEMENT_MAX_SPLITS:
        why.append(f'the graph runs in {splits} pieces (an op falls back to the CPU: GGML_SCHED_DEBUG=2 names it; '
                   'flash attention is a common one)')
    out.update(ok=not why, why='; '.join(why) or None)
    return out


def placement_from_ollama_ps(text, name):
    """From `ollama ps`: the GPU share of the loaded model ('100% GPU', '48%/52% CPU/GPU')."""
    for line in text.splitlines()[1:]:
        if line.split()[:1] != [name]:
            continue
        m = re.search(r'(\d+)%/(\d+)% CPU/GPU', line)
        if m:
            return dict(gpu_percent=int(m[2]), ok=False, why=f'{m[1]}% of the model in CPU memory (Ollama could not fit it '
                        'on the GPU: a smaller num_ctx or quant)')
        if re.search(r'100% GPU', line):
            return dict(gpu_percent=100, ok=True, why=None)
        if re.search(r'100% CPU', line):
            return dict(gpu_percent=0, ok=False, why='the whole model runs on the CPU')
    return dict(ok=None, why=f'{name} not in ollama ps')


def placement(model, timeout=600):
    """Run before the check's own server: a llama.cpp model loads once with --verbose and is stopped when its graph
    is reserved; Ollama is read after its load (placement_ollama); MLX engines run on the GPU only."""
    engine = model.split('/', 1)[0]
    if engine.startswith('mlx'):
        return dict(ok=True, why=None, note='MLX runs on the GPU only')
    if engine != 'llamacpp' or model not in LE.MODELS:
        return None
    m, e = LE.MODELS[model], LE.ENGINES['llamacpp']
    log = LE.LOGS / f"{model.replace('/', '-')}-placement.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, 'w') as f:
        proc = subprocess.Popen(e['cmd'](m) + ['--verbose'], env=dict(LE.os.environ, **e.get('env', {}), **m.get('env', {})),
                                stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            t0 = time.time()
            while time.time() - t0 < timeout and proc.poll() is None:
                if 'splits =' in log.read_text(errors='replace'):
                    time.sleep(3)   # the token graph's line follows the prompt graph's
                    break
                time.sleep(2)
        finally:
            proc.terminate()
            try:
                proc.wait(30)
            except subprocess.TimeoutExpired:
                proc.kill()
    out = placement_from_log(log.read_text(errors='replace'))
    out['log'] = str(log.relative_to(ROOT))
    return out


def placement_ollama(srv):
    out = subprocess.run(['ollama', 'ps'], capture_output=True, text=True, timeout=30).stdout
    return placement_from_ollama_ps(out, srv.name)


def add_placement(model):
    """The placement check alone, written into the model's existing result (checks from before 2026-12-11 lack it)."""
    path = OUT / f"{model.replace('/', '-').replace(':', '-')}.json"
    if not path.exists():
        return check(model)
    res = json.loads(path.read_text())
    if model.split('/', 1)[0] in LE.ENGINES:
        res['placement'] = placement(model)
    else:
        srv = Server(model)
        try:
            srv.stream([{'role': 'user', 'content': 'Say OK.'}], 20, effort='none', timeout=900)
            res['placement'] = placement_ollama(srv)
        finally:
            srv.stop()
    path.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(dict(model=model, placement=res['placement'])), flush=True)
    return res


def add_parallel(model):
    """The parallel-work test alone, written into the model's existing result (checks from before 2026-12-08 lack it)."""
    path = OUT / f"{model.replace('/', '-').replace(':', '-')}.json"
    if not path.exists():
        return check(model)
    res = json.loads(path.read_text())
    srv = Server(model)
    srv.start()
    try:
        srv.stream([{'role': 'user', 'content': 'Say OK.'}], 20, effort='none', timeout=900)
        res['parallel'] = parallel(srv)
    finally:
        srv.stop()
    p = res['parallel']
    res.setdefault('score', {})['parallel_right'] = f"{sum(x.get('right', 0) for x in p)}/{sum(x['n'] for x in p if 'right' in x)}"
    path.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(dict(model=model, parallel=p)), flush=True)
    return res


def check(model):
    srv, t0 = Server(model), time.time()
    res = dict(model=model + ('@think-off' if THINK_OFF else ''), when=time.strftime('%Y-%m-%d %H:%M'))
    try:
        res['placement'] = placement(model)
    except Exception as e:
        res['placement'] = dict(ok=None, why=f'placement probe failed: {str(e)[:200]}')
    srv.start()
    peak = None
    try:
        for attempt in range(60):   # loads the model; mlx-vlm answers 503 while it is still loading (2026-12-07)
            try:
                srv.stream([{'role': 'user', 'content': 'Say OK.'}], 20, effort='none', timeout=900)
                break
            except urllib.error.HTTPError as e:
                if e.code != 503 or attempt == 59:
                    raise
                time.sleep(10)
        if srv.kind == 'ollama':
            res['placement'] = placement_ollama(srv)
        res['works'] = works(srv)
        if not res['works']['ok']:
            raise RuntimeError(f"does not work: {res['works']['why']}")
        time.sleep(2)
        pid = srv.pid()
        res['idle_gb'] = memory_gb(pid) if pid else None
        peak = Peak(srv)
        res.update(window_and_speed(srv))
        if LONG:   # 2026-12-07 (owner: "I really want to have the peak gb ram usage"): what a long session costs
            # the model's own characters per token, from the ~32k prompt (Flint's tokenizer packs ~4: 2.7 gave 66k, not 96k)
            p32 = (res.get('prefill') or {}).get('32k') or {}
            res['long'] = long_prompt(srv, chars_per_token=32_000 * 2.7 / p32['tokens'] if p32.get('tokens') else 2.7)
        res['smarts'] = smarts(srv)
        res['parallel'] = parallel(srv)
    except Exception as e:
        res['error'] = str(e)[:300]
    finally:
        if peak:
            peak.run = False
            res['peak_gb'] = peak.peak or None
        if srv.kind == 'engine':
            srv.stop()
    res['agent'] = agent_task(srv) if 'error' not in res else None
    res['minutes'] = round((time.time() - t0) / 60, 1)
    s = res.get('smarts') or []
    done = [x for x in s if 'seconds' in x]
    res['score'] = dict(smarts=sum(x['ok'] for x in s), of=len(ITEMS), recall=sum(x.get('ok', False) for x in res.get('recall', [])),
                        agent=bool((res.get('agent') or {}).get('solved')),
                        median_answer_s=sorted(x['seconds'] for x in done)[len(done) // 2] if done else None,
                        mean_answer_tokens=round(sum(x.get('tokens') or 0 for x in done) / len(done)) if done else None,
                        parallel_right=f"{sum(x.get('right', 0) for x in res.get('parallel') or [])}/{sum(x['n'] for x in res.get('parallel') or [] if 'right' in x)}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{res['model'].replace('/', '-').replace(':', '-').replace('@', '-')}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(dict(model=res['model'], score=res['score'], idle_gb=res.get('idle_gb'), peak_gb=res.get('peak_gb'),
                          prefill=res.get('prefill'), decode=res.get('decode_tok_s'), minutes=res['minutes']), ensure_ascii=False), flush=True)
    return res


# ---------------------------------------------------------------- what our improvement stack has not done for a model yet

def ollama_params(tag):
    try:
        out = subprocess.run(['ollama', 'show', tag, '--parameters'], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return {}
    return {k: v for k, v in (line.split(None, 1) for line in out.splitlines() if len(line.split(None, 1)) == 2)}


def gaps(r):
    """Each step of docs/model-playbook.md for this model: done, or what is missing and how to do it. Checked from its
    setup (Ollama parameters, the engine's flags), the scout's list of what exists (drafters, better builds) and the
    results folder (harness rounds). The owner, 2026-12-07: a promising model without our work must get its chance."""
    model = r['model'].split('@')[0]   # MODEL@think-off: the same setup
    engine = model.split('/', 1)[0] if model in LE.MODELS else 'ollama'
    name = model.split('/', 1)[-1].lower()
    family = re.split(r'[-:_.]', name.replace('swift-', ''))[0]
    m = LE.MODELS.get(model, {})
    args = ' '.join(m.get('args', [])) + ' ' + ' '.join(LE.mlxvlm_args(m) if engine == 'mlxvlm' else [])
    params = ollama_params(model) if engine == 'ollama' else {}
    seen = list((json.loads((ROOT / 'results/scout/state.json').read_text()).get('seen') or {}) if (ROOT / 'results/scout/state.json').exists() else [])
    slug = model.replace('/', '-').replace(':', '-')
    out = []

    def item(step, ok, todo):
        out.append(dict(step=step, ok=bool(ok), todo=None if ok else todo))

    ctx = int(params.get('num_ctx', 0)) if engine == 'ollama' else m.get('ctx', 131072 if engine in ('mlxvlm', 'llamacpp') else 0)
    pl = r.get('placement')
    item('all on the GPU', pl and pl.get('ok'),
         (pl or {}).get('why') or f'not checked yet: quick_check.py {model} --placement-only')
    item('window 128k', ctx >= 131072, f'serve a 128k window (now {ctx or "engine default"}): Ollama PARAMETER num_ctx 131072 + num_batch 128')
    item('prefix cache', engine in ('ollama', 'llamacpp', 'mlxvlm') or 'prompt-cache' in args, 'turn on prefix caching for agent turns')
    if engine == 'mlxvlm':
        item('prompt chunks 512', '--prefill-step-size' in args, 'add --prefill-step-size 512 (long prompts ran out of memory without it)')
    item('thinking levels mapped', engine in ('ollama', 'mlxvlm', 'llamacpp'), 'give the pi provider a level map whose "off" is none')
    if engine == 'ollama':
        item("card's sampling settings", 'temperature' in params, "set the model card's temperature/top-p/top-k in its Modelfile")
    drafting = any(w in args for w in ('--draft-model', '--spec-type', 'dflash', 'dspark', 'mtp'))
    local = [f'models/drafters/{d.name}' for d in (ROOT / 'models/drafters').glob('*') if family in d.name.lower()]
    found = local + [x for x in seen if family in x.lower() and re.search(r'dflash|dspark|eagle|mtp|draft', x, re.I)]
    item('drafter (speculative decoding)', drafting,
         'no drafter in use' + (f'; available: {", ".join(found[:3])}' if found else '; none found yet by the scout') + ' -> spec_check / dflash2_check')
    good_quant = re.search(r'gsq|rco|gptq|dwq|awq|optiq|ud-|i1|imatrix|q3mix|mlx-3bit|\biq\d|-iq\d|nvfp4|mxfp4', name)
    builds = [x for x in seen if family in x.lower() and re.search(r'gsq|rco|gptq|dwq|optiq', x, re.I)]
    item('quantization quality', good_quant, 'plain rounding' + (f'; better builds exist: {", ".join(builds[:3])}' if builds else '') + ' -> compare one GSQ-RCO/GPTQ build')
    if engine in ('ollama', 'llamacpp'):
        mlx = [x for x in seen if family in x.lower() and 'mlx' in x.lower()]
        item('engine (MLX reads prompts ~2.6x faster here)', False if mlx else True, f'try an MLX build: {", ".join(mlx[:3])}' if mlx else None)
    rounds = sorted({p.name.rsplit('-fast-', 1)[1] for p in (ROOT / 'results').glob(f'agentic-v*-{slug}-fast-r*')})
    item('harness rounds (fast_loop round)', rounds, 'no harness round yet: fast_loop.py round r1 --models ' + model)
    toks = (r.get('score') or {}).get('mean_answer_tokens')
    item('thinking length', toks is None or toks < 2500, f'{toks} tokens an answer: thinking budget, a lower effort, or a retrained short-thinking build')
    return out


def par(r):
    p = r.get('parallel')
    if not p:
        return '-'
    return ' / '.join(f"{x['tok_s']}{' q' if x.get('queued') else ''}" if 'tok_s' in x else 'skip' for x in p) + f" ({(r.get('score') or {}).get('parallel_right', '')} right)"


def report():
    rows = [json.loads(p.read_text()) for p in sorted(OUT.glob('*.json'))]
    rows.sort(key=lambda r: (-(r['score']['smarts'] + 2 * r['score']['agent'] + r['score']['recall']), -(r.get('decode_tok_s') or 0)))
    lines = ['# Quick check: every new model, ~15 minutes (benches/quick_check.py)', '',
             'Smarts: 12 auto-graded questions (math 3, logic 2, code run against tests 3, tool call, exact JSON, Japanese, French). '
             'Works: stage 1, two short answers within 2 min each and two requests at once (- = checked before the gate existed). '
             'Recall: a fact found in ~4k / ~32k / ~32k tokens. Parallel: total writing tok/s with 1, 2, 4 requests at once (q = queued: above the server\'s slots). Agent: agentic-v1 bugfix-inventory, 10 min. '
             'Memory: the server process, GB. Generated: do not edit.', '',
             '| Model | Works | Smarts | Recall | Agent | Idle GB | Peak GB | Read 4k tok/s | Read 32k tok/s | Read ~96k tok/s | Write tok/s | Parallel tok/s (1/2/4) | Median answer s | Answer tokens | Checked |',
             '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        sc, pf = r['score'], r.get('prefill') or {}
        w = r.get('works')
        works_cell = '-' if w is None else 'yes' if w['ok'] else 'no: ' + w.get('why', '')[:60].replace('|', '/')
        lines.append(f"| {r['model']} | {works_cell} | {sc['smarts']}/{sc['of']} | {sc['recall']}/3 | {'yes' if sc['agent'] else 'no'} | {r.get('idle_gb')} | {r.get('peak_gb')} | "
                     f"{(pf.get('4k') or {}).get('tok_s', '-')} | {(pf.get('32k') or {}).get('tok_s', '-')} | "
                     f"{(r.get('long') or {}).get('tok_s', '-')}{'' if (r.get('long') or {}).get('ok', True) else ' (recall missed)'} | {r.get('decode_tok_s', '-')} | {par(r)} | "
                     f"{sc.get('median_answer_s')} | {sc.get('mean_answer_tokens')} | {r['when']} |")
    # the owner, 2026-12-07: a model behind the leader but with fewer of our improvements applied is not dropped: it is
    # held for the owner's decision, with what is missing
    score = lambda r: r['score']['smarts'] + 2 * r['score']['agent'] + r['score']['recall']
    lead = rows[0] if rows else None
    lead_done = sum(g['ok'] for g in gaps(lead)) if lead else 0
    lines += ['', '## What each model is still missing from the improvement stack (docs/model-playbook.md)', '']
    for r in rows:
        g = gaps(r)
        done = sum(x['ok'] for x in g)
        held = r is not lead and score(r) < score(lead) and done < lead_done
        tag = ' (leader)' if r is lead else (' **held for the owner: behind the leader, but has fewer of our improvements**' if held else '')
        lines.append(f"### {r['model']}: {done}/{len(g)} steps done{tag}")
        lines += [f"- [ ] {x['step']}: {x['todo']}" for x in g if not x['ok']] or ['- every step done']
        lines.append('')
    (OUT / 'README.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


FLAGS = ('--long', '--parallel-only', '--placement-only', '--think-off')


def unknown_flags(args):
    return [a for a in args if a.startswith('--') and a not in FLAGS]


if __name__ == '__main__':
    args = sys.argv[1:]
    if not args or args[0] in ('-h', '--help'):
        sys.exit(__doc__)
    if unknown_flags(args):   # an ignored flag runs the full check and replaces the model's result
        sys.exit(f'unknown flags: {" ".join(unknown_flags(args))} (known: {" ".join(FLAGS)})')
    if args[0] != 'report':
        for m in [a for a in args if not a.startswith('--')]:
            add_parallel(m) if PARALLEL_ONLY else add_placement(m) if PLACEMENT_ONLY else check(m)
    report()
