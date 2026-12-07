#!/usr/bin/env python3
"""Build the "deliberating" direction for variants/steer.py from Inkling 2 Mini's own thinking (2026-12-04).

Thinking from the tuning set only (agentic-v4, agentic-v6 and the overthink bench, any Inkling build; see README "Held
out") is cut into sentences and each is labelled:
  deliberating  doubt and re-checking ("Hmm", "Wait", "Actually", "But", "No —", "What about", "Let me check/re-", questions)
  executing     deciding or moving on ("Now —", "Let me write", "So", "Next", "Done", "I'll", "Plan")
  other         not used
The text is run through the model, the hidden state after LAYER (outside the loop) is taken for each labelled token,
and the direction is the difference of the two means, normalised. Its typical projection (scale) is kept with it.

    ~/Code/mlx-vlm-inkling/.venv/bin/python benches/general/steer_build.py --model ~/Code/colibri-poc/models/mlx/inkling-2-mini-mlx-3bit
Needs the GPU (~12 GB): hold the bench queue first (results/.gpu-hold).
"""
import argparse, glob, json, random, re
from pathlib import Path
import numpy as np

ROOT = Path.home() / 'Code/colibri-poc'
TUNING = ['agentic-v4-inkling*', 'agentic-v6-inkling*']   # the overthink runs are agentic-v4-...-overthink-*
DELIB = re.compile(r"^(Hmm|Wait|Actually|But\b|No\s*[—,-]|Hold on|What about|What if|Let me (check|re|double|verify|think|reconsider)|Or maybe|Maybe|Alternatively|Is that|Does that|Should)|\?\s*$")
EXEC = re.compile(r"^(Now\b|Next\b|Then\b|So\b|OK\b|Okay\b|Good\b|Done\b|Final\b|Plan\b|I'll\b|I will\b|Let's (write|run|implement|create|do|go)|Let me (write|implement|code|create|define|structure|now|start|put|go|finalize|produce|draft))", re.I)


def thinking_texts(min_chars=2000):
    out = []
    for pat in TUNING:
        for f in glob.glob(str(ROOT / 'results' / pat / '*' / 'pi.jsonl')):
            for line in open(f, errors='replace'):
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                m = e.get('message') or {}
                if e.get('type') == 'message_end' and m.get('role') == 'assistant':
                    for p in m.get('content') or []:
                        if p.get('type') == 'thinking' and len(p.get('thinking', '')) >= min_chars:
                            out.append(p['thinking'])
    return out


def labelled(text):
    """(start, end, label) per sentence: 1 deliberating, 0 executing."""
    spans = []
    for m in re.finditer(r'[^\n.!?]+[.!?]?', text):
        s = m.group().strip()
        if len(s) < 8:
            continue
        lab = 1 if DELIB.search(s) else 0 if EXEC.search(s) else None
        if lab is not None:
            spans.append((m.start(), m.end(), lab))
    return spans


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--model', required=True)
    p.add_argument('--layer', type=int, default=18)
    p.add_argument('--chunk', type=int, default=2048, help='tokens per forward pass')
    p.add_argument('--max-chunks', type=int, default=120)
    p.add_argument('--out', default=str(ROOT / 'results/steer/direction.npz'))
    a = p.parse_args()
    import mlx.core as mx
    from mlx_vlm import load
    model, processor = load(str(Path(a.model).expanduser()))
    tok = getattr(processor, 'tokenizer', processor)
    lm = model.language_model
    visit = list(lm.model.layer_indices).index(a.layer + 1)   # the state entering the next layer = this layer's output
    texts = thinking_texts()
    random.Random(20261204).shuffle(texts)
    sums, counts, n_chunks = {0: None, 1: None}, {0: 0, 1: 0}, 0
    for text in texts:
        enc = tok(text, return_offsets_mapping=True, add_special_tokens=False)
        ids, offs = enc['input_ids'], enc['offset_mapping']
        spans = labelled(text)
        lab = np.full(len(ids), -1)
        j = 0
        for i, (s, e) in enumerate(offs):
            while j < len(spans) and spans[j][1] <= s:
                j += 1
            if j < len(spans) and spans[j][0] <= s < spans[j][1]:
                lab[i] = spans[j][2]
        for c in range(0, len(ids), a.chunk):
            if n_chunks >= a.max_chunks:
                break
            piece, pl = ids[c:c + a.chunk], lab[c:c + a.chunk]
            if len(piece) < 64 or not ((pl == 0).any() and (pl == 1).any()):
                continue
            _, caps = lm.model(mx.array([piece]), capture_layer_ids=[visit])
            h = np.array(caps[0][0].astype(mx.float32))
            for k in (0, 1):
                sel = h[pl == k]
                if len(sel):
                    sums[k] = sel.sum(0) if sums[k] is None else sums[k] + sel.sum(0)
                    counts[k] += len(sel)
            n_chunks += 1
            print(f'chunk {n_chunks}: deliberating {counts[1]} tokens, executing {counts[0]}', flush=True)
        if n_chunks >= a.max_chunks:
            break
    d = sums[1] / counts[1] - sums[0] / counts[0]
    v = d / np.linalg.norm(d)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    np.savez(a.out, vector=v.astype(np.float32), layer=a.layer, scale=float(np.linalg.norm(d)),
             tokens_deliberating=counts[1], tokens_executing=counts[0], chunks=n_chunks)
    print(json.dumps(dict(out=a.out, layer=a.layer, chunks=n_chunks, deliberating=counts[1], executing=counts[0],
                          gap=float(np.linalg.norm(d)))))


if __name__ == '__main__':
    main()
