"""A quantized KV cache that Inkling 2 can read (2026-12-07, owner: "1-1.5 GB at 96k ... still a win").

mlx-vlm's quantized caches (uniform --kv-bits, TurboQuant) return their packed tuples from update_and_fetch, for models
whose attention reads them directly. Inkling 2's attention (relative logits, banded masks) needs plain arrays and fails
on k.shape (HTTP 500). This makes those caches return the dequantized prefix instead: the cache is KEPT quantized (the
saving), and one layer's keys/values are unpacked while that layer runs (4 of Inkling's 24 layers keep a full cache).
Applies only to an inkling2 model; apply() returns undo()."""
import mlx.core as mx
from mlx_vlm.models import cache as C

try:
    from mlx_vlm import turboquant as TQ
    TURBO = [getattr(TQ, n) for n in ('TurboQuantKVCache', 'BatchTurboQuantKVCache', 'HybridQuantKVCache') if hasattr(TQ, n)]
except ImportError:
    TURBO = []
UNIFORM = [getattr(C, n) for n in ('QuantizedKVCache', 'BatchQuantizedKVCache') if hasattr(C, n)]


def _plain(self, k, v):
    if isinstance(k, mx.array):
        return k, v
    if hasattr(self, 'dequantize'):
        return self.dequantize(k, v)
    return (mx.dequantize(*k, group_size=self.group_size, bits=self.bits),
            mx.dequantize(*v, group_size=self.group_size, bits=self.bits))


def apply(model):
    kind = getattr(getattr(model, 'config', None), 'model_type', '') or ''
    if 'inkling' not in kind:
        return lambda: None
    saved = []
    for cls in UNIFORM + TURBO:
        orig = cls.update_and_fetch
        saved.append((cls, orig))

        def update_and_fetch(self, keys, values, _orig=orig):
            k, v = _orig(self, keys, values)
            return _plain(self, k, v)
        cls.update_and_fetch = update_and_fetch

    def undo():
        for cls, orig in saved:
            cls.update_and_fetch = orig
    return undo
