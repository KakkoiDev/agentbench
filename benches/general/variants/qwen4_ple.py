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
