#!/usr/bin/env python3
"""Drift check: how much a change to the model (steering, an edited weight, another quantization of the same model)
moves its predictions on ordinary text, word by word (2026-12-04, with the general bench: "add all you recommend").

It reads fixed chunks of our own text (code and docs from Minimaton, agentbench, agentbox and ai-core; mini's English,
Japanese and French cases) and reports, per kind of text:
  nll   the mean loss per token (lower is better), for the model as it is and with the change
  kl    the mean KL divergence between the two predictions (0 = no change), the most sensitive sign of collateral damage

A change is a Python file with apply(model) -> undo(), e.g. a steering hook (benches/general/variants/). No change
given: only the model's own nll (a baseline, or two quantizations compared by running it twice).

    ~/Code/mlx-vlm-inkling/.venv/bin/python benches/general/drift_check.py --model ~/Code/colibri-poc/models/mlx/inkling-2-mini-mlx-3bit \
        [--variant benches/general/variants/x.py] [--chunks 12] [--tokens 1024]

Runs in mlx-vlm's environment (MLX builds only). The model takes ~12 GB: hold the bench queue first (results/.gpu-hold).
"""
import argparse, importlib.util, json, random, sys, time
from pathlib import Path

HOME = Path.home()
SOURCES = {   # kind of text -> files to draw chunks from
    'go code': lambda: sorted((HOME / 'Code/minimaton/dev').glob('*.go')),
    'python code': lambda: sorted((HOME / 'Code/colibri-poc').glob('*.py')),
    'js code': lambda: sorted((HOME / 'Code/agentbox').glob('**/*.mjs')) + sorted((HOME / 'Code/ai-core').glob('*.mjs')),
    'docs': lambda: sorted((HOME / 'Code/minimaton/dev').glob('*.md')) + sorted((HOME / 'Code/colibri-poc/docs').glob('*.md')),
}


def mini_cases():
    """mini's own English, Japanese and French requests (benches/dropbox/cases.py), as plain text."""
    sys.path.insert(0, str(HOME / 'Code/colibri-poc/benches/dropbox'))
    sys.path.insert(0, str(HOME / 'Code/colibri-poc'))
    try:
        import cases
        return '\n\n'.join(str(c.get('text') or c.get('prompt') or '') for c in cases.MINI + cases.MINI_LANG)
    except Exception:
        return ''


def corpus(tok, chunks, length, seed=20261204):
    rnd = random.Random(seed)
    out = {}
    for kind, files in SOURCES.items():
        text = '\n\n'.join(f.read_text(errors='replace') for f in files() if f.is_file() and f.stat().st_size < 400_000)
        ids = tok.encode(text)
        starts = sorted(rnd.sample(range(0, max(1, len(ids) - length)), min(chunks, max(1, len(ids) // length))))
        out[kind] = [ids[s:s + length] for s in starts]
    m = tok.encode(mini_cases())
    if len(m) > 64:
        out['mini requests (en, ja, fr)'] = [m[i:i + length] for i in range(0, len(m), length)][:chunks]
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--model', required=True)
    p.add_argument('--variant', help='a .py file with apply(model) -> undo()')
    p.add_argument('--chunks', type=int, default=12)
    p.add_argument('--tokens', type=int, default=1024)
    p.add_argument('--out', help='write the report here (JSON)')
    a = p.parse_args()
    import mlx.core as mx
    from mlx_vlm import load
    t0 = time.time()
    model, processor = load(str(Path(a.model).expanduser()))
    tok = getattr(processor, 'tokenizer', processor)
    lm = model.language_model
    data = corpus(tok, a.chunks, a.tokens)
    variant = None
    if a.variant:
        spec = importlib.util.spec_from_file_location('variant', a.variant)
        variant = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(variant)

    def logprobs(ids):
        out = lm(inputs=mx.array([ids]))
        logits = out.logits[0, :-1].astype(mx.float32)
        return logits - mx.logsumexp(logits, axis=-1, keepdims=True)

    report = {'model': a.model, 'variant': a.variant, 'tokens_per_chunk': a.tokens, 'kinds': {}}
    for kind, chunks in data.items():
        nll_a = nll_b = kl = n = 0.0
        for ids in chunks:
            if len(ids) < 16:
                continue
            target = mx.array(ids[1:])
            la = logprobs(ids)
            nll_a += float(-mx.take_along_axis(la, target[:, None], axis=-1).sum())
            if variant:
                undo = variant.apply(model)
                try:
                    lb = logprobs(ids)
                finally:
                    undo()
                nll_b += float(-mx.take_along_axis(lb, target[:, None], axis=-1).sum())
                kl += float((mx.exp(la) * (la - lb)).sum())
            n += len(ids) - 1
        if n:
            row = {'tokens': int(n), 'nll': round(nll_a / n, 4)}
            if variant:
                row.update(nll_variant=round(nll_b / n, 4), kl=round(kl / n, 5))
            report['kinds'][kind] = row
            print(f'{kind:28s} {json.dumps(row)}', flush=True)
    report['seconds'] = round(time.time() - t0)
    if a.out:
        Path(a.out).write_text(json.dumps(report, indent=1))
    print(json.dumps(report))


if __name__ == '__main__':
    main()
