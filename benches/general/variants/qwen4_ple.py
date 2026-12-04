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
