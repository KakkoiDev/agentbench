"""A LoRA adapter on Inkling 2's attention, applied as the MLX model loads (2026-12-07, owner: "test all the thinking fixes").

For adapters that change only the attention projections, e.g. Chris0105/Inkling-2-Mini-AntiLoop-LoRA (r=32, alpha=32,
attention-only, trained on the official Inkling 2 Mini against reasoning and tool-call loops). Each projection becomes
base(x) + (x @ A^T) @ B^T * alpha / r: the 3-bit model's own (8-bit) attention weights stay as they are, the adapter is
added beside them in bf16 (~34 MB). Adapters that also change the MoE experts (nokeep's Prime) are tested from their merged
builds instead.

LORA_DIR: the adapter folder (adapter_model.safetensors + adapter_config.json). LORA_SCALE: multiplies alpha/r (default 1).
Names: transformers' (self_attn.{q,k,v}_proj.linear, self_attn.o_proj.linear, self_attn.o_proj.gate_proj) and Inkling's
native ones (attn.wq_du, wk_dv, wv_dv, wr_du, wo_ud, gate_attn) map to mlx-vlm's self_attn.{q,k,v,r,o,gate}_proj.
"""
import json
import os
import re
from pathlib import Path

MAP = {'q_proj.linear': 'q_proj', 'k_proj.linear': 'k_proj', 'v_proj.linear': 'v_proj', 'o_proj.linear': 'o_proj',
       'o_proj.gate_proj': 'gate_proj', 'wq_du': 'q_proj', 'wk_dv': 'k_proj', 'wv_dv': 'v_proj', 'wr_du': 'r_proj',
       'wo_ud': 'o_proj', 'gate_attn': 'gate_proj'}


def apply(model):
    import mlx.core as mx
    import mlx.nn as nn

    folder = Path(os.path.expanduser(os.environ.get('LORA_DIR', '~/Code/colibri-poc/models/lora/inkling-2-mini-antiloop')))
    cfg = json.loads((folder / 'adapter_config.json').read_text())
    scale = float(cfg.get('lora_alpha', cfg['r'])) / float(cfg['r']) * float(os.environ.get('LORA_SCALE', '1'))
    weights = mx.load(str(folder / 'adapter_model.safetensors'))

    class LoRA(nn.Module):
        def __init__(self, base, a, b):
            super().__init__()
            self.base, self.lora_a, self.lora_b = base, a, b

        @property
        def weight(self):   # the sharded path reads .weight; never used on one Mac
            return self.base.weight

        def __call__(self, x):
            y = self.base(x)
            d = (x.astype(self.lora_a.dtype) @ self.lora_a.T) @ self.lora_b.T
            return y + (d * scale).astype(y.dtype)

    layers = model.language_model.model.layers
    done, skipped = 0, set()
    for key, a in weights.items():
        if 'lora_A' not in key:
            continue
        m = re.search(r'layers\.(\d+)\.(?:self_attn|attn)\.(.+?)\.lora_A', key)
        name = MAP.get(m.group(2)) if m else None
        if not name:
            skipped.add(key.split('layers.')[-1].split('.lora_A')[0].split('.', 1)[-1])
            continue
        attn = layers[int(m.group(1))].self_attn
        b = weights[key.replace('lora_A', 'lora_B')]
        setattr(attn, name, LoRA(getattr(attn, name), a.astype(mx.bfloat16), b.astype(mx.bfloat16)))
        done += 1
    if skipped:
        raise SystemExit(f'lora_attn: this adapter also changes {sorted(skipped)[:5]}: not an attention-only adapter')
    print(f'lora_attn: {done} attention projections adapted from {folder.name} (scale {scale})', flush=True)

    def undo():
        for layer in layers:
            for name in set(MAP.values()):
                p = getattr(layer.self_attn, name, None)
                if isinstance(p, LoRA):
                    setattr(layer.self_attn, name, p.base)
    return undo
