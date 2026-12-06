"""Cap MLX's buffer cache (2026-12-06): mlx-vlm serving the 3-bit Inkling held ~24 GB at a 16k prompt with 12 GB of
weights - freed Metal buffers MLX keeps for reuse, plus prefill scratch. mx.set_cache_limit bounds what it keeps
(MLX_CACHE_GB, default 2). Not a model change: apply() only sets the limit; undo() restores it."""
import os

import mlx.core as mx


def apply(model):
    old = mx.set_cache_limit(int(float(os.environ.get('MLX_CACHE_GB', '2')) * (1 << 30)))
    return lambda: mx.set_cache_limit(old)
