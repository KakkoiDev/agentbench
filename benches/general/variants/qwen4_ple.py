"""Qwen4's n-gram table read from disk, for the mlx-community 4-bit build (2026-12-04). mlx-vlm's ple_storage keeps
Qwen4-Exp's hashed n-gram table (11.5 GB of the 31.3 GB 4-bit build) out of GPU memory, reading only the rows a token
needs; it expects the table under `ngram_embedding.shards.N` with affine group size 32. mlx-community's build names it
`ngram_embedding.N` and uses group size 64 (same tensors). Importing this module widens both; it changes nothing else.

Used by benches/general/qwen4_external_ple.py (building the folder) and by serve_variant.py (serving it)."""
from mlx_vlm.models.qwen4_exp import ple_storage as P

P.PLE_MARKER = ".ple.ple_embedding.ngram_embedding."
for bits in (2, 3, 4, 5, 6, 8):
    P._QUANTIZATION_LAYOUTS.setdefault((bits, 64, "affine"), P._AFFINE_TENSORS)


def apply(model):
    return lambda: None


# mlx-community's table has the real rows only (160,003,086); the model's configuration counts them rounded up to a
# multiple of 512 (160,003,584), and mlx-vlm refuses the difference. The padding rows are never read (every n-gram id
# is below the real count, and reads still check the real count), so the table reports the rounded count to that check.
_init = P.QuantizedMMapNGramEmbedding.__init__


def _init_padded(self, *a, **k):
    _init(self, *a, **k)
    real = self.row_count
    self.row_count = -(-real // 512) * 512
    self.real_row_count = real


P.QuantizedMMapNGramEmbedding.__init__ = _init_padded
_call = P.QuantizedMMapNGramEmbedding.__call__


def _call_checked(self, row_ids):
    import numpy as np
    ids = np.asarray(row_ids)
    if ids.size and ids.max() >= getattr(self, 'real_row_count', self.row_count):
        raise IndexError("n-gram row in the padding, outside the table on disk")
    return _call(self, row_ids)


P.QuantizedMMapNGramEmbedding.__call__ = _call_checked


# mlx-community's -text builds name the weights as a text model (model.layers..., lm_head) but keep the multimodal
# config (a text_config), so mlx-vlm's sanitize does not add the language_model prefix and every weight is "not in model"
# (2026-12-05). Prefix them as the full checkpoint does; with the n-gram table in memory (no ple_storage), its rows go
# under .shards.N as mlx-vlm's sharded embedding wants, and the injection rows mlx-lm's converter folds into the mix
# down are cut back out (_split_inject).
import re as _re
from mlx_vlm.models.qwen4_exp import qwen4_exp as _Q

_sanitize = _Q.Model.sanitize


def _split_inject(self, weights):
    """mlx-lm's Qwen4 conversion (ml-explore/mlx-lm#2140) folds each hyper-connection's block_inject_weight into its
    input_mix_weight_down: hc_lowrank + hc_count rows (256 + 4) instead of 256. mlx-vlm keeps them apart, so cut the
    rows back out. Exact: each row is quantized on its own."""
    tc = getattr(self.config, "text_config", self.config)
    low, n = tc.hc_lowrank, tc.hc_count
    out = dict(weights)
    for k in [k for k in weights if ".input_mix_weight_down." in k and "hyper_connection." in k]:
        v = weights[k]
        if v.shape[0] != low + n or "hyper_connection_mixer" in k:
            continue
        comp = k.rsplit(".", 1)[1]
        out[k] = v[:low]
        out[k.replace("input_mix_weight_down." + comp, "block_inject_weight." + comp)] = v[low:]
    return out


def _sanitize_text_build(self, weights):
    weights = _split_inject(self, weights)
    if not any(k.startswith(("model.language_model.", "language_model.")) for k in weights):
        weights = {("model.language_model." + k[6:] if k.startswith("model.") else k): v for k, v in weights.items()}
        if not getattr(getattr(self.config, "text_config", self.config), "ple_storage", None):
            weights = _reshard_ngram(self, weights)
    out = _sanitize(self, weights)
    # three small tables mlx-vlm computes itself (n-gram head sizes and offsets, layer multipliers) but loads strictly:
    # mlx-lm's conversion does not store them, so take the model's own values
    from mlx.utils import tree_flatten
    for k, v in tree_flatten(self.parameters()):
        if k.endswith(("ple_embedding.layer_multipliers", "ple_embedding.ngram_heads_offsets",
                       "ple_embedding.ngram_heads_vocab_sizes")) and k not in out:
            out[k] = v
    return out


def _reshard_ngram(model, weights):
    """The table in memory: the -text builds store it in 16 pieces of its real rows; mlx-vlm's model wants
    split_ngram_parts (128) equal pieces of the padded rows. Each target piece is cut from the source pieces it spans
    (and zero rows past the real ones), one piece at a time, so the table is never held twice."""
    from mlx.utils import tree_flatten
    import mlx.core as mx
    targets = {}
    for k, v in tree_flatten(model.parameters()):
        mt = _re.match(r"language_model\.model\.(.*\.ngram_embedding)\.shards\.(\d+)\.weight$", k)
        if mt:
            targets.setdefault(mt.group(1), {})[int(mt.group(2))] = v.shape[0]
    out = dict(weights)
    for prefix, rows in targets.items():
        src = "model.language_model." + prefix
        for comp in ("weight", "scales", "biases"):
            pieces = sorted((int(mt.group(1)), k) for k in weights
                            if (mt := _re.match(_re.escape(src) + r"\.(\d+)\." + comp + "$", k)))
            if not pieces:
                continue
            arrs = [out.pop(k) for _, k in pieces]
            starts, total = [], 0
            for a in arrs:
                starts.append(total)
                total += a.shape[0]
            pos = 0
            for i in range(len(rows)):
                lo, hi = pos, pos + rows[i]
                parts = [a[max(lo, st) - st:min(hi, st + a.shape[0]) - st] for a, st in zip(arrs, starts)
                         if st < hi and st + a.shape[0] > lo]
                have = sum(x.shape[0] for x in parts)
                if have < hi - lo:   # padding rows: never looked up
                    parts.append(mx.zeros((hi - lo - have, *arrs[0].shape[1:]), dtype=arrs[0].dtype))
                out[f"{src}.shards.{i}.{comp}"] = parts[0] if len(parts) == 1 else mx.concatenate(parts, axis=0)
                pos = hi
    return out


_Q.Model.sanitize = _sanitize_text_build
