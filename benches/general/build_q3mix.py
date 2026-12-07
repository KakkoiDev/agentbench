#!/usr/bin/env python3
"""Our own mixed 3/4-bit MLX build of Inkling 2 Mini, recipe "q3mix" (2026-12-07, owner: the MLX 3-bit Inkling "as good
as possible"; docs/inkling-3bit-mlx.md step 6).

VisualInference's published 3-bit (models/mlx/inkling-2-mini-mlx-3bit) quantized every routed expert GPTQ 3-bit g64 and
the dense parts 8-bit. q3mix keeps that, except the experts of layers 20-23 (MXFP8 in the original: its highest-precision
experts) go GPTQ 4-bit g64. ~14.0 GB on disk (published: 13.4). Output: models/mlx/inkling-2-mini-mlx-q3mix.

It runs VisualInference's own scripts (shipped in the published folder, extras/scripts), copied into a work dir with
their ROOT layout (models/build/q3mix: upstream/Inkling-2-Mini -> models/native/inkling-2-mini, q/hess, q/shards,
parity/ref_fp32/tool_roundtrip.ids.json, data/). Two small patches are applied to the copies (see patch_scripts).
Calibration is our own, coding-oriented, from local text no bench uses (see SOURCES): their model-generated chats and
WikiText are not available here.

Steps (each skipped when its outputs exist, so a stopped run resumes where it was):
  setup    work dir, script copies, native checkpoint complete (every shard in its index present at full size)
  seqs     calibration + held-out sequences (CPU, tokenizer only)               data/seqs_q3mix.json
  probe    the token ids build_variant checks reload logits on (CPU)             parity/ref_fp32/tool_roundtrip.ids.json
  capture  calib_capture.py, per-expert Hessians, `group` layers per pass (GPU)  q/hess/hess_LNN.safetensors
  gptq     gptq.py per layer: 0-19 at 3:64, 20-23 at 4:64 (GPU)                  q/shards/q_LNN_bBgG.safetensors
  build    build_variant.py q3mix -> models/mlx/inkling-2-mini-mlx-q3mix (GPU)
  eval     eval_nll.py on the held-out split: q3mix, the published 3-bit, the native (GPU)
  report   results/q3mix-build.json (sizes, NLL and deltas, step times and peaks)

    queue:  results/bench_queue.py add script benches/general/build_q3mix.py       (GPU steps: the queue holds the GPU)
    CPU:    .venv/bin/python benches/general/build_q3mix.py --only seqs,probe        (safe beside a running bench)
    plan:   .venv/bin/python benches/general/build_q3mix.py --dry-run                (memory plan, what would run)
    flags:  --wait-download MIN (wait for the native download instead of failing), --group N (layers per capture pass),
            --budget-gb 26, --no-native-eval, --only a,b

Runs itself with mlx-vlm's venv python (the queue starts scripts with colibri-poc's .venv). Log: results/q3mix-build.log.
"""
import glob, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VPY = Path.home() / 'Code/mlx-vlm-inkling/.venv/bin/python'
HOME = Path.home()
PUBLISHED = ROOT / 'models/mlx/inkling-2-mini-mlx-3bit'
NATIVE = ROOT / 'models/native/inkling-2-mini'
WORK = ROOT / 'models/build/q3mix'
OUT = ROOT / 'models/mlx/inkling-2-mini-mlx-q3mix'
SCRIPTS = WORK / 'scripts'
SEQS = WORK / 'data/seqs_q3mix.json'
PROBE = WORK / 'parity/ref_fp32/tool_roundtrip.ids.json'
HESS = WORK / 'q/hess'
SHARDS = WORK / 'q/shards'
RECIPES = WORK / 'recipes.json'
NLL = WORK / 'eval/nll.json'
STATE = WORK / 'state.json'
LOG = ROOT / 'results/q3mix-build.log'
REPORT = ROOT / 'results/q3mix-build.json'
EXPECTED_REVISION = 'ed40e7da625f594fc9c4990f5f66be24873c22d7'   # extras/build_manifest.json upstream_revision

LAYERS = 24
FOUR_BIT = (20, 21, 22, 23)   # MXFP8 experts in the original
DENSE = {'attn': [8, 64], 'embed': [8, 64], 'head': [8, 64], 'vision': [8, 64]}
RECIPE = {'experts': {'default': 'gptq:3:64', 'layers': {str(l): 'gptq:4:64' for l in FOUR_BIT}}, 'dense': DENSE}
PUBLISHED_RECIPE = {'experts': {'default': 'gptq:3:64'}, 'dense': DENSE}
STEPS = ('setup', 'seqs', 'probe', 'capture', 'gptq', 'build', 'eval', 'report')

# ----------------------------------------------------------------------------------------------- memory plan
# calib_capture.py keeps, for every captured layer, one float32 second-moment matrix per routed expert:
#   H13: experts x d x d (input of gate/up, d = 2304)   128 * 2304^2 * 4 B = 2.72 GB
#   H2:  experts x h x h (input of down,    h = 1152)   128 * 1152^2 * 4 B = 0.68 GB      -> 3.40 GB per layer
# next to the native model, which load_native() makes fully resident (~20.2 GB: NVFP4 experts, MXFP8 layers 20-23,
# bf16 attention/embeddings/head/vision), plus ~1.5 GB of activations for a 1024-token sequence (logits alone:
# 1024 x 201024 floats). As shipped, the script also has transients the size of the Hessians: it evaluates all the
# touched experts' updated matrices together (old and new alive at once: +1 layer of Hessians per layer visit) and
# mx.stack()s them for saving while the model is still loaded (+1 layer again). patch_scripts() removes both (evaluate
# per expert; free the model before saving), so a pass needs native + activations + group * 3.40 GB:
#   group 1: 20.2 + 1.5 + 3.4 = 25.1 GB  (under the 26 GB budget on this 32 GB Mac)
#   group 2: 28.5 GB                      (over: the OS, mini's processes and Metal's own overhead need the rest)
# so 24 passes of ~55k tokens each (est. 3-6 min a pass plus a ~20 s load). plan_group() computes this from the real
# shard sizes; --group overrides it.
# gptq.py loads the model lazily (only the layer it quantizes) and needs about: weights W13+gate+up+down in float32
# (6.1 GB), the Hessians (3.4), the inverse factor U and damped H (5.4), the working copy and its tail update (5.4),
# the round-to-nearest comparison (2.7): ~15-23 GB at the H13 step, one layer at a time.
BUDGET_GB = 26.0
ACT_GB = 1.5


def per_layer_hessian_bytes(experts=128, d=2304, h=1152):
    return experts * (d * d + h * h) * 4


def plan_group(native_bytes, budget_gb=BUDGET_GB):
    free = budget_gb * 1e9 - native_bytes - ACT_GB * 1e9
    return max(1, int(free // per_layer_hessian_bytes()))


# ----------------------------------------------------------------------------------------------- logging, state
def log(*a):
    line = time.strftime('%F %T') + ' q3mix: ' + ' '.join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, 'a') as f:
        f.write(line + '\n')


def state():
    return json.loads(STATE.read_text()) if STATE.exists() else {'steps': {}}


def save_state(s):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, indent=1))


def record(step, seconds=None, peak=None, **extra):
    s = state()
    r = s['steps'].setdefault(step, {})
    if seconds is not None:
        r['seconds'] = round(r.get('seconds', 0) + seconds)
    if peak is not None:
        r['peak_gb'] = round(max(r.get('peak_gb', 0), peak), 2)
    r.update(extra)
    save_state(s)


def run(step, script, *args):
    """Run one of the work-dir scripts in a child process (so its memory is freed after), echo its output to the log,
    and record its MLX peak memory (printed by the _exec wrapper below)."""
    cmd = [str(VPY), str(Path(__file__).resolve()), '_exec', str(SCRIPTS / script), *map(str, args)]
    log('run', script, *args)
    t0, peak = time.time(), None
    p = subprocess.Popen(cmd, cwd=WORK, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    with open(LOG, 'a') as f:
        for line in p.stdout:
            m = re.match(r'MLX_PEAK_GB ([\d.]+)', line)
            if m:
                peak = float(m.group(1))
            print(line, end='', flush=True)
            f.write(line)
    rc = p.wait()
    dt = time.time() - t0
    record(step, dt, peak)
    log(f'{script} rc {rc} in {dt / 60:.1f} min, MLX peak {peak} GB')
    if rc:
        raise SystemExit(f'{script} failed (rc {rc}); see {LOG}')
    return peak


def exec_script(script, args):
    """_exec mode: run a script as __main__ (argv as given) and print MLX's peak memory when it ends."""
    import atexit, runpy
    import mlx.core as mx
    atexit.register(lambda: print(f'MLX_PEAK_GB {mx.get_peak_memory() / 1e9:.2f}', flush=True))
    sys.argv = [script, *args]
    sys.path.insert(0, os.path.dirname(script))
    runpy.run_path(script, run_name='__main__')


# ----------------------------------------------------------------------------------------------- setup
def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(16 << 20):
            h.update(chunk)
    return h.hexdigest()


def safetensors_complete(path):
    """True when the file is exactly as long as its header says (8-byte length, JSON header, tensor data)."""
    try:
        size = path.stat().st_size
        with open(path, 'rb') as f:
            n = int.from_bytes(f.read(8), 'little')
            if n <= 0 or n > 100 << 20 or 8 + n > size:
                return False
            hdr = json.loads(f.read(n))
        end = max((v['data_offsets'][1] for k, v in hdr.items() if k != '__metadata__'), default=0)
        return size == 8 + n + end
    except (OSError, ValueError, KeyError):
        return False


def native_status():
    """(complete, problems, weight bytes): every shard of the index present at full size, no download in progress."""
    idx = NATIVE / 'model.safetensors.index.json'
    if not idx.exists():
        return False, [f'{idx} missing (download not finished or not started)'], 0
    shards = sorted(set(json.loads(idx.read_text())['weight_map'].values()))
    problems, total = [], 0
    for s in shards:
        p = NATIVE / s
        if not p.exists():
            problems.append(f'{s} missing')
        elif not safetensors_complete(p):
            problems.append(f'{s} incomplete ({p.stat().st_size / 1e9:.2f} GB so far)')
        else:
            total += p.stat().st_size
    for need in ('config.json', 'tokenizer.json', 'chat_template.jinja'):
        if not (NATIVE / need).exists():
            problems.append(f'{need} missing')
    partial = glob.glob(str(NATIVE / '.cache/huggingface/download/**/*.incomplete'), recursive=True)
    if partial:
        problems.append(f'{len(partial)} file(s) still downloading')
    return not problems, problems, total


def native_revision():
    """The commit `hf download --local-dir` fetched (first line of its .metadata files), or None."""
    for f in ('config.json', 'model.safetensors.index.json'):
        p = NATIVE / '.cache/huggingface/download' / (f + '.metadata')
        if p.exists():
            return p.read_text().split('\n', 1)[0].strip() or None
    return None


def tokenizer_dir():
    """The native folder once its tokenizer is there; before that the published 3-bit (build_variant copied the same
    tokenizer.json and chat_template.jinja from the native folder into it), so the CPU steps can run early."""
    if (NATIVE / 'tokenizer.json').exists() and (NATIVE / 'chat_template.jinja').exists():
        return NATIVE
    return PUBLISHED


def patch(text, old, new, name):
    if text.count(old) != 1:
        raise SystemExit(f'patch for {name} no longer applies (expected one "{old[:60]}")')
    return text.replace(old, new)


def patch_scripts(revision):
    """Copy VisualInference's scripts into the work dir (so qlab.ROOT is the work dir) and patch two of them."""
    SCRIPTS.mkdir(parents=True, exist_ok=True)
    for p in (PUBLISHED / 'extras/scripts').glob('*.py'):
        shutil.copy2(p, SCRIPTS / p.name)
    # calib_capture: evaluate each expert's update on its own (the shipped code evaluates all touched experts together,
    # so old and new matrices of a whole layer are alive at once: +3.4 GB), and free the model before stacking the
    # matrices for saving (another +3.4 GB per layer otherwise). Same arithmetic, same files.
    f = SCRIPTS / 'calib_capture.py'
    t = f.read_text()
    t = patch(t, '            touched += [H13[e], H2[e]]\n', '            mx.eval(H13[e], H2[e])\n', 'calib_capture eval')
    t = patch(t, 'for st in state.values():\n    li = st["layer"]',
              'L.SparseMoE.__call__ = orig\ndel model, out, moe\nmx.clear_cache()\nfor st in state.values():\n    li = st["layer"]',
              'calib_capture free')
    f.write_text(t)
    # build_variant: record the revision we actually built from, and take the files the native folder may lack
    # (mtp.safetensors, the tiktoken model) from the published build, which copied them unchanged from the native one.
    f = SCRIPTS / 'build_variant.py'
    t = f.read_text()
    if revision:
        t = patch(t, f'UPSTREAM_REVISION = "{EXPECTED_REVISION}"', f'UPSTREAM_REVISION = "{revision}"', 'build_variant rev')
    t = patch(t, '\n\ndef sha256(path):',
              f'\nPUBLISHED = {str(PUBLISHED)!r}\n\n\ndef _src(rel):\n'
              '    p = os.path.join(qlab.NATIVE, rel)\n'
              '    return p if os.path.exists(p) else os.path.join(PUBLISHED, rel)\n\n\ndef sha256(path):', 'build_variant src')
    t = patch(t, 'shutil.copy2(os.path.join(qlab.NATIVE, f), os.path.join(out_dir, f))',
              'shutil.copy2(_src(f), os.path.join(out_dir, f))', 'build_variant copy')
    t = patch(t, 'shutil.copy2(os.path.join(qlab.NATIVE, "tiktoken", "tokenizer.model"),',
              'shutil.copy2(_src(os.path.join("tiktoken", "tokenizer.model")),', 'build_variant tiktoken')
    f.write_text(t)


def step_setup(args, need_native=True):
    for d in ('upstream', 'q', 'parity/ref_fp32', 'data', 'eval'):
        (WORK / d).mkdir(parents=True, exist_ok=True)
    link = WORK / 'upstream/Inkling-2-Mini'
    if not link.is_symlink():
        link.symlink_to(NATIVE)
    ok, problems, total = native_status()
    deadline = time.time() + 60 * args['wait']
    while need_native and not ok and time.time() < deadline:
        log('waiting for the native download:', '; '.join(problems[:3]))
        time.sleep(300)
        ok, problems, total = native_status()
    rev = native_revision()
    patch_scripts(rev)
    if not need_native:
        return 0
    if not ok:
        raise SystemExit('native checkpoint not complete in ' + str(NATIVE) + ':\n  ' + '\n  '.join(problems)
                         + '\n(hf download thinkingmachines/Inkling-2-Mini --local-dir models/native/inkling-2-mini; '
                           'or pass --wait-download MINUTES)')
    if rev != EXPECTED_REVISION:
        log(f'WARNING: native revision {rev} differs from the one VisualInference built from ({EXPECTED_REVISION}); '
            'the build continues (recorded in the manifest and report)')
    record('setup', native_revision=rev, native_weight_bytes=total, revision_matches=rev == EXPECTED_REVISION)
    # The CPU steps may have run on the published folder's tokenizer before the download finished: check it is the same.
    meta = state().get('seqs_tokenizer')
    if meta and tokenizer_dir() == NATIVE:
        now = {f: sha256(NATIVE / f) for f in ('tokenizer.json', 'chat_template.jinja')}
        if now != meta['sha256']:
            if any(HESS.glob('hess_L*.safetensors')):
                log('WARNING: the native tokenizer differs from the one the sequences were built with, and capture '
                    'has started; delete models/build/q3mix/q and data to rebuild from scratch')
            else:
                log('native tokenizer differs from the one used for the sequences: rebuilding them')
                SEQS.unlink(missing_ok=True); PROBE.unlink(missing_ok=True)
    log(f'native checkpoint complete: {total / 1e9:.1f} GB of weights, revision {rev}')
    return total


# ----------------------------------------------------------------------------------------------- calibration data
# Local text that no bench uses as a task or a solution (nothing under colibri-poc/benches or results). Note:
# benches/general/drift_check.py reads chunks of agentbox's .mjs and Minimaton's Go as its haystack of "ordinary
# text"; it is a drift measurement, not a bench task, but its NLL for this build will read slightly optimistic.
PI_DOCS = Path('/nix/store/h1igx5r778xf0fqx669qacdxxz0z89sx-pi-1.1.0/lib/pi/node_modules/@earendil-works/pi-coding-agent/docs')
AGENTBOX = HOME / 'Code/agentbox'
PLAN_STATUS = HOME / 'Code/minimaton/plan-status'
# Python standard library modules (their calibration used heapq, bisect, textwrap, colorsys, fnmatch, glob, sched,
# queue and evaluated on shlex, statistics, difflib, copy, keyword, reprlib: we use neither set, so neither build
# is favoured on our held-out split).
PY_CALIB = ['argparse', 'configparser', 'csv', 'dataclasses', 'functools', 'shutil', 'tempfile', 'string', 'enum',
            'contextlib', 'json/decoder', 'tomllib/_parser', 'zipfile/__init__', 'gettext']
PY_EVAL = ['graphlib', 'pprint', 'ipaddress', 'fractions', 'netrc']


def sources():
    """{pool: [(project, relative name, lang, path)]}"""
    import sysconfig
    stdlib = Path(sysconfig.get_paths()['stdlib'])
    ab = [p for p in sorted(AGENTBOX.glob('lib/**/*')) + sorted(AGENTBOX.glob('extensions/**/*'))
          if p.is_file() and 'node_modules' not in p.parts and '.git' not in p.parts]
    lang = {'.mjs': 'javascript', '.js': 'javascript', '.ts': 'typescript', '.py': 'python', '.go': 'go', '.md': 'markdown'}
    pools = {
        'go': [('Minimaton', p.name, 'go', p) for p in sorted(PLAN_STATUS.glob('*.go'))],
        'js': [('agentbox', str(p.relative_to(AGENTBOX)), lang[p.suffix], p) for p in ab if p.suffix in ('.mjs', '.js', '.ts')],
        'py': [('agentbox', str(p.relative_to(AGENTBOX)), 'python', p) for p in ab if p.suffix == '.py'],
        'docs': [('pi (coding agent)', 'docs/' + p.name, 'markdown', p) for p in sorted(PI_DOCS.glob('*.md'))]
                + [('agentbox', str(p.relative_to(AGENTBOX)), 'markdown', p) for p in ab + sorted(AGENTBOX.glob('*.md')) if p.suffix == '.md']
                + [('Minimaton', p.name, 'markdown', p) for p in sorted(PLAN_STATUS.glob('*.md'))],
    }
    std = {n: stdlib / (n + '.py') for n in PY_CALIB + PY_EVAL}
    pools['py_calib'] = [('the Python standard library', n.split('/')[0] + '.py' if n.endswith('__init__') else n + '.py', 'python', p)
                         for n, p in std.items() if n in PY_CALIB and p.exists()]
    pools['py_eval'] = [('the Python standard library', n + '.py', 'python', p) for n, p in std.items() if n in PY_EVAL and p.exists()]
    return pools


# share of each split's tokens per pool; the agentbox Python files are few, so they go to the calibration split
CALIB_TOKENS, EVAL_TOKENS = 56_000, 12_000
QUOTA = {'go': 0.30, 'js': 0.28, 'py': 0.14, 'docs': 0.28}
MAX_SEQ, MAX_ANSWER = 1024, 900

NAME_RE = {
    'go': re.compile(r'^func (?:\([^)]*\) )?(\w+)', re.M),
    'javascript': re.compile(r'^(?:export )?(?:async )?(?:function\*? |const |class )(\w+)', re.M),
    'typescript': re.compile(r'^(?:export )?(?:default )?(?:async )?(?:function\*? |const |class |interface |type )(\w+)', re.M),
    'python': re.compile(r'^(?:def|class) (\w+)', re.M),
    'markdown': re.compile(r'^#{1,3} (.+)$', re.M),
}
CHECK = {'go': 'go vet ./...', 'javascript': 'node --check {path}', 'typescript': 'npx tsc --noEmit',
         'python': 'python -m py_compile {path}', 'markdown': 'npx markdownlint {path}'}


def build_seqs():
    """Chats rendered with the model's chat template: the user asks for a file (write it, finish it, create it with
    tools); the assistant answers with the real text, clipped so the whole chat fits one 1024-token window."""
    import random
    from transformers import AutoTokenizer
    sys.path.insert(0, str(SCRIPTS))
    from scenarios import TOOLS
    tdir = tokenizer_dir()
    tok = AutoTokenizer.from_pretrained(str(tdir))
    rng = random.Random(20261207)

    def render(messages, tools=None, effort='none'):
        r = tok.apply_chat_template(messages, tools=tools, reasoning_effort=effort, tokenize=True)
        return list(r['input_ids']) if hasattr(r, 'keys') else list(r)

    def clip(text, budget):
        ids = tok.encode(text, add_special_tokens=False)
        if len(ids) <= budget:
            return text
        out = tok.decode(ids[:budget])
        cut = out.rfind('\n')
        return out[:cut + 1] if cut > len(out) // 2 else out

    def thinking(lang, path, names, kind):
        sample = ', '.join(names[:6]) if names else None
        if lang == 'markdown':
            opts = [f'They want the page `{path}`.' + (f' Sections: {sample}.' if sample else '') + ' I will write it in Markdown, keeping it practical.',
                    f'A documentation page, `{path}`. ' + (f'It should cover {sample}. ' if sample else '') + 'Short paragraphs, examples where useful.']
        else:
            opts = [f'The user wants `{path}` in {lang}.' + (f' It needs {sample}.' if sample else '') + ' I will keep the existing style and write it in full.',
                    f'Plan: write `{path}`' + (f' with {sample}' if sample else '') + '. Keep functions small, handle errors, no extra dependencies.',
                    f'`{path}` ({lang}). ' + (f'Main pieces: {sample}. ' if sample else '') + 'Then check it with the usual tool.']
        if kind == 'continue':
            opts = [f'They gave the start of `{path}`; I continue from where it stops, same style.']
        return rng.choice(opts)

    def chat(project, path, lang, text, kind, effort, budget):
        names = list(dict.fromkeys(NAME_RE[lang].findall(text)))
        body = clip(text, budget)
        fence = '' if lang == 'markdown' else lang
        think = thinking(lang, path, names, kind) if effort != 'none' else None
        tools = None
        if kind == 'write':
            what = 'documentation page' if lang == 'markdown' else 'file'
            hint = f' It should cover: {", ".join(names[:8])}.' if names else ''
            msgs = [{'role': 'user', 'content': f'Write the {what} `{path}` for {project}.{hint}'},
                    {'role': 'assistant', 'content': body if lang == 'markdown' else f'Here is `{path}`:\n\n```{fence}\n{body}\n```'}]
        elif kind == 'continue':
            head_ids = tok.encode(body, add_special_tokens=False)
            k = min(len(head_ids) // 3, 250)
            head = tok.decode(head_ids[:k]); rest = tok.decode(head_ids[k:])
            msgs = [{'role': 'user', 'content': f'Here is the start of `{path}` ({project}):\n\n```{fence}\n{head}\n```\n\nFinish the file.'},
                    {'role': 'assistant', 'content': rest}]
        else:   # tools: write the file with a tool call, check it, report
            tools = [TOOLS['read_file'], TOOLS['write_file'], TOOLS['terminal']]
            check = CHECK[lang].format(path=path)
            msgs = [{'role': 'user', 'content': f'Create `{path}` in the {project} repo' + (f' (it should provide {", ".join(names[:5])})' if names else '')
                     + ' and check it.'},
                    {'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'call_1', 'type': 'function', 'function': {
                        'name': 'write_file', 'arguments': {'path': path, 'content': body}}}]},
                    {'role': 'tool', 'name': 'write_file', 'tool_call_id': 'call_1', 'content': f'Wrote {len(body.encode())} bytes to {path}'},
                    {'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'call_2', 'type': 'function', 'function': {
                        'name': 'terminal', 'arguments': {'command': check}}}]},
                    {'role': 'tool', 'name': 'terminal', 'tool_call_id': 'call_2', 'content': 'exit code 0'},
                    {'role': 'assistant', 'content': f'Created `{path}` ({body.count(chr(10)) + 1} lines); `{check}` passes.'}]
        if think:
            msgs[1]['reasoning_content'] = think
        return render(msgs, tools, effort), tools is not None

    def make(project, path, lang, text, kind, effort):
        budget = MAX_ANSWER
        for _ in range(4):
            ids, has_tools = chat(project, path, lang, text, kind, effort, budget)
            if len(ids) <= MAX_SEQ:
                return ids
            budget -= len(ids) - MAX_SEQ + 8
        return ids[:MAX_SEQ]

    def pieces(path):
        """One or two chunks of a file: its start and, if long, a second part starting at a line ~6000 chars in."""
        src = path.read_text(encoding='utf-8', errors='replace')
        if len(src.strip()) < 300:
            return []
        out = [('', src[:12000])]
        if len(src) > 9000:
            cut = src.find('\n', 6000) + 1
            out.append(('#2', src[cut:cut + 12000]))
        return out

    pools = sources()
    out = []
    kinds_code, kinds_docs = ['write', 'continue', 'tools'], ['write', 'tools']
    efforts = ['none', 'none', 'low', 'medium', 'high']

    def fill(pool_files, split, target, pool):
        files = list(pool_files)
        rng.shuffle(files)
        got, used = 0, []
        for project, path, lang, p in files:
            if got >= target:
                break
            for suffix, text in pieces(p):
                if got >= target:
                    break
                kind = rng.choice(kinds_docs if lang == 'markdown' else kinds_code)
                effort = rng.choice(efforts)
                ids = make(project, path, lang, text, kind, effort)
                code_kind = 'docs' if lang == 'markdown' else 'code'
                out.append(dict(name=f'{pool}:{path}{suffix}', split=split, kind=f'{code_kind}:{lang}:{kind}:{effort}', ids=ids))
                got += len(ids)
            used.append(p)
        return used

    for pool, share in QUOTA.items():
        if pool == 'py':   # stdlib modules are split by name; agentbox's Python goes to calibration
            fill(pools['py_eval'], 'eval', EVAL_TOKENS * share, 'py')
            fill(pools['py'] + pools['py_calib'], 'calib', CALIB_TOKENS * share, 'py')
            continue
        used = fill(pools[pool], 'eval', EVAL_TOKENS * share, pool)
        fill([f for f in pools[pool] if f[3] not in used], 'calib', CALIB_TOKENS * share, pool)
    SEQS.parent.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(SEQS, 'w'))
    summary = {}
    for split in ('calib', 'eval'):
        sel = [s for s in out if s['split'] == split]
        by = {}
        for s in sel:
            k = s['name'].split(':')[0]
            by[k] = by.get(k, 0) + len(s['ids'])
        summary[split] = dict(sequences=len(sel), tokens=sum(len(s['ids']) for s in sel), by_pool=by,
                              with_tools=sum(1 for s in sel if ':tools:' in s['kind']),
                              with_thinking=sum(1 for s in sel if not s['kind'].endswith(':none')))
    files_calib = {s['name'].split('#')[0] for s in out if s['split'] == 'calib'}
    files_eval = {s['name'].split('#')[0] for s in out if s['split'] == 'eval'}
    assert not files_calib & files_eval, files_calib & files_eval
    meta = dict(dir=str(tdir), sha256={f: sha256(tdir / f) for f in ('tokenizer.json', 'chat_template.jinja')})
    s = state(); s['seqs_tokenizer'] = meta; s['calibration'] = summary; save_state(s)
    log('sequences:', json.dumps(summary), 'tokenizer from', tdir)
    return summary


def build_probe():
    """A tool round trip (like VisualInference's parity/ref_fp32/tool_roundtrip): build_variant compares the in-memory
    and reloaded model's logits on it."""
    from transformers import AutoTokenizer
    sys.path.insert(0, str(SCRIPTS))
    from scenarios import TOOLS
    tok = AutoTokenizer.from_pretrained(str(tokenizer_dir()))
    msgs = [{'role': 'user', 'content': 'Run the Go tests in this repo and tell me whether they pass.'},
            {'role': 'assistant', 'reasoning_content': 'I should run `go test ./...` in the repo root.', 'content': '',
             'tool_calls': [{'id': 'call_1', 'type': 'function', 'function': {'name': 'terminal',
                                                                               'arguments': {'command': 'go test ./...', 'timeout': 300}}}]},
            {'role': 'tool', 'name': 'terminal', 'tool_call_id': 'call_1',
             'content': 'ok  \tminimaton\t4.112s\nok  \tminimaton/skills\t0.835s\nexit code 0'},
            {'role': 'assistant', 'content': 'All tests pass: both packages (`minimaton` in 4.1 s, `minimaton/skills` in 0.8 s).'}]
    r = tok.apply_chat_template(msgs, tools=[TOOLS['terminal'], TOOLS['read_file']], reasoning_effort='low', tokenize=True)
    ids = list(r['input_ids']) if hasattr(r, 'keys') else list(r)
    PROBE.parent.mkdir(parents=True, exist_ok=True)
    json.dump({'ids': ids, 'note': 'q3mix probe: a rendered terminal tool round trip'}, open(PROBE, 'w'))
    log('probe ids:', len(ids), 'tokens')


# ----------------------------------------------------------------------------------------------- GPU steps
def step_capture(args, native_bytes):
    group = args['group'] or plan_group(native_bytes, args['budget'])
    todo = [l for l in range(LAYERS) if not (HESS / f'hess_L{l:02d}.safetensors').exists()]
    log(f'capture: {len(todo)} layers to do, {group} per pass (native {native_bytes / 1e9:.1f} GB + activations '
        f'{ACT_GB} GB + {group} x {per_layer_hessian_bytes() / 1e9:.2f} GB of Hessians, budget {args["budget"]} GB)')
    HESS.mkdir(parents=True, exist_ok=True)
    for i in range(0, len(todo), group):
        run('capture', 'calib_capture.py', SEQS, HESS, ','.join(map(str, todo[i:i + group])))


def step_gptq():
    SHARDS.mkdir(parents=True, exist_ok=True)
    for l in range(LAYERS):
        bits = 4 if l in FOUR_BIT else 3
        if (SHARDS / f'q_L{l:02d}_b{bits}g64.safetensors').exists():
            continue
        run('gptq', 'gptq.py', HESS, SHARDS, '--layers', l, '--specs', f'{bits}:64')


def step_build():
    RECIPES.write_text(json.dumps({'q3mix': RECIPE, 'q3': PUBLISHED_RECIPE}, indent=1))
    run('build', 'build_variant.py', RECIPES, 'q3mix', OUT, '--qdir', SHARDS)


def step_eval(args):
    done = json.loads(NLL.read_text()) if NLL.exists() else {}
    todo = [('q3mix', OUT), ('q3-published', PUBLISHED)] + ([] if args['no_native_eval'] else [('native', 'native')])
    for tag, path in todo:
        if tag in done:
            continue
        run('eval', 'eval_nll.py', path, SEQS, NLL, tag)


def dir_bytes(d):
    return sum(p.stat().st_size for p in Path(d).glob('*.safetensors'))


def paired(rows_a, rows_b):
    """Mean NLL difference per assistant token (a - b) with a standard error from per-sequence differences."""
    import math
    b = {r['name']: r for r in rows_b}
    pairs = [(r, b[r['name']]) for r in rows_a if r['name'] in b and r['n']]
    n = sum(r['n'] for r, _ in pairs)
    if not n:
        return None
    d = (sum(r['nll'] for r, _ in pairs) - sum(s['nll'] for _, s in pairs)) / n
    per = [(r['nll'] - s['nll']) / r['n'] for r, s in pairs]
    m = sum(per) / len(per)
    se = math.sqrt(sum((x - m) ** 2 for x in per) / max(1, len(per) - 1) / len(per))
    return dict(delta_nll=round(d, 5), se_per_seq=round(se, 5), sequences=len(pairs), tokens=n)


def step_report():
    s = state()
    nll = json.loads(NLL.read_text()) if NLL.exists() else {}
    manifest = json.loads((OUT / 'build_manifest.json').read_text()) if (OUT / 'build_manifest.json').exists() else {}
    res = dict(
        recipe=RECIPE, output=str(OUT),
        upstream_revision=s['steps'].get('setup', {}).get('native_revision'), expected_revision=EXPECTED_REVISION,
        calibration=s.get('calibration'), tokenizer=s.get('seqs_tokenizer'),
        size_gb={'q3mix': round(dir_bytes(OUT) / 1e9, 3), 'q3-published': round(dir_bytes(PUBLISHED) / 1e9, 3)},
        nll={k: {kk: vv for kk, vv in v.items() if kk != 'rows'} for k, v in nll.items()},
        deltas={f'{a} - {b}': paired(nll[a]['rows'], nll[b]['rows'])
                for a, b in (('q3mix', 'q3-published'), ('q3mix', 'native'), ('q3-published', 'native'))
                if a in nll and b in nll},
        steps=s['steps'], manifest={k: v for k, v in manifest.items() if k not in ('files', 'recipe')},
        when=time.strftime('%F %T'))
    REPORT.write_text(json.dumps(res, indent=1))
    log('report:', REPORT, json.dumps(res['deltas']), json.dumps(res['size_gb']))


# ----------------------------------------------------------------------------------------------- main
def dry_run(args):
    ok, problems, total = native_status()
    est = total or 20.2e9
    group = args['group'] or plan_group(est, args['budget'])
    print(f'native: {"complete" if ok else "NOT complete: " + "; ".join(problems[:4])}; revision {native_revision()} '
          f'(expected {EXPECTED_REVISION})')
    print(f'tokenizer for the CPU steps: {tokenizer_dir()}')
    print(f'memory plan: native {est / 1e9:.1f} GB + activations {ACT_GB} GB + {group} layer(s) x '
          f'{per_layer_hessian_bytes() / 1e9:.2f} GB = {(est + ACT_GB * 1e9 + group * per_layer_hessian_bytes()) / 1e9:.1f} GB '
          f'(budget {args["budget"]} GB) -> {group} layer(s) per capture pass, {-(-LAYERS // group)} passes')
    print('seqs:', 'done' if SEQS.exists() else 'to do', '| probe:', 'done' if PROBE.exists() else 'to do')
    print('hessians done:', sorted(int(p.stem[6:]) for p in HESS.glob('hess_L*.safetensors')))
    print('gptq shards done:', sorted(p.name for p in SHARDS.glob('q_L*.safetensors')))
    print('build:', 'done' if (OUT / 'build_manifest.json').exists() else 'to do', '->', OUT)
    print('eval tags done:', sorted(json.loads(NLL.read_text())) if NLL.exists() else [])
    print('recipe:', json.dumps(RECIPE))


def main():
    a = sys.argv[1:]
    if a[:1] == ['_exec']:
        return exec_script(a[1], a[2:])
    if Path(sys.prefix).resolve() != VPY.parent.parent.resolve():   # the queue starts us with colibri-poc's .venv
        os.execv(str(VPY), [str(VPY), str(Path(__file__).resolve()), *a])
    args = dict(wait=0, group=0, budget=BUDGET_GB, no_native_eval=False, only=None, dry=False)
    while a:
        k = a.pop(0)
        if k == '--wait-download': args['wait'] = float(a.pop(0))
        elif k == '--group': args['group'] = int(a.pop(0))
        elif k == '--budget-gb': args['budget'] = float(a.pop(0))
        elif k == '--no-native-eval': args['no_native_eval'] = True
        elif k == '--only': args['only'] = a.pop(0).split(',')
        elif k == '--dry-run': args['dry'] = True
        else: sys.exit(__doc__)
    if args['dry']:
        return dry_run(args)
    only = args['only'] or list(STEPS)
    bad = [s for s in only if s not in STEPS]
    if bad:
        sys.exit(f'unknown step(s) {bad}; steps: {", ".join(STEPS)}')
    gpu = any(s in only for s in ('capture', 'gptq', 'build', 'eval'))
    log('start', ','.join(only))
    t0 = time.time()
    native_bytes = step_setup(args, need_native=gpu or args['only'] is None)
    if 'seqs' in only and not SEQS.exists():
        t = time.time(); build_seqs(); record('seqs', time.time() - t)
    if 'probe' in only and not PROBE.exists():
        build_probe()
    if gpu:
        for need in (SEQS, PROBE):
            if not need.exists():
                sys.exit(f'{need} missing: run the seqs and probe steps first')
    if 'capture' in only:
        step_capture(args, native_bytes)
    if 'gptq' in only:
        missing = [l for l in range(LAYERS) if not (HESS / f'hess_L{l:02d}.safetensors').exists()]
        if missing and 'capture' not in only:
            sys.exit(f'Hessians missing for layers {missing}: run the capture step')
        step_gptq()
    if 'build' in only:
        if (OUT / 'build_manifest.json').exists():
            log('build: done already', OUT)
        else:
            step_build()
    if 'eval' in only:
        step_eval(args)
    if 'report' in only:
        step_report()
    log(f'done in {(time.time() - t0) / 60:.1f} min')


if __name__ == '__main__':
    main()
