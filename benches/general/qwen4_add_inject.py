#!/usr/bin/env python3
"""Put back the hyper-connection injection weights that mlx-community's Qwen4 35B-A3B builds dropped (2026-12-05).

Qwen's checkpoint has a `block_inject_weight` in each layer's attention and MLP hyper-connection (80 for the model,
2 for the MTP head); mlx-community's MLX builds (4bit, 3bit, their -text variants) have none, and mlx-vlm runs a layer
without it silently (it skips the injection), so those builds load but compute a different model. These weights are tiny
(4 x 8192 bf16 each, ~5 MB in all): this fetches just their bytes from Qwen's safetensors files with HTTP range requests
(no full shard is downloaded), writes them to model-block-inject.safetensors in each MLX folder, unquantized, and adds them
to the folder's index. Text-build names (model.layers...) unless the folder's keys say otherwise.

    ~/Code/mlx-vlm-inkling/.venv/bin/python benches/general/qwen4_add_inject.py FOLDER [FOLDER...]
"""
import json, struct, sys, urllib.request
from pathlib import Path

import mlx.core as mx
import numpy as np

REPO = 'https://huggingface.co/Qwen/Qwen4-35B-A3B/resolve/main/'
OUT = 'model-block-inject.safetensors'


def get(url, start=None, end=None):
    req = urllib.request.Request(url, headers={'Range': f'bytes={start}-{end}'} if start is not None else {})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def fetch():
    index = json.loads(get(REPO + 'model.safetensors.index.json'))['weight_map']
    want = {k: f for k, f in index.items() if 'block_inject_weight' in k and not k.startswith('mtp.')}
    out = {}
    for f in sorted(set(want.values())):
        n = struct.unpack('<Q', get(REPO + f, 0, 7))[0]
        header = json.loads(get(REPO + f, 8, 8 + n - 1))
        for k in [k for k, ff in want.items() if ff == f]:
            t = header[k]
            a, b = t['data_offsets']
            raw = get(REPO + f, 8 + n + a, 8 + n + b - 1)
            assert t['dtype'] == 'BF16', t['dtype']
            out[k] = mx.array(np.frombuffer(raw, dtype=np.uint16).reshape(t['shape'])).view(mx.bfloat16)
    return out


def main():
    folders = [Path(p) for p in sys.argv[1:]]
    if not folders:
        sys.exit(__doc__)
    w = fetch()
    print(f'fetched {len(w)} tensors, {sum(v.nbytes for v in w.values()) / 1e6:.1f} MB')
    for d in folders:
        idx_p = d / 'model.safetensors.index.json'
        idx = json.loads(idx_p.read_text())
        text = not any(k.startswith('model.language_model.') or k.startswith('language_model.') for k in idx['weight_map'])
        named = {('model.' + k[len('model.language_model.'):] if text else k): v for k, v in w.items()}
        out = d / OUT
        if out.is_symlink() or out.exists():
            out.unlink()
        mx.save_safetensors(str(out), named, metadata={'format': 'mlx'})
        for k in named:
            idx['weight_map'][k] = OUT
        idx_p.write_text(json.dumps(idx, indent=2))
        print(d, f'+{len(named)} weights', '(text names)' if text else '')


if __name__ == '__main__':
    main()
