"""Steering away from deliberating (2026-12-04): a direction in the model's hidden states that separates its
"deliberating" thinking (doubt, re-planning, hand-tracing) from its "executing" thinking (deciding, writing the step),
built by benches/general/steer_build.py from its own thinking on our benches, is taken out of one layer's output while it
runs (the SEAL idea). Layer 18 on is outside Inkling 2's loop (6-17, three passes), so a layer there runs once.

STEER_FILE: the .npz steer_build.py wrote (vector, layer, scale). STEER_ALPHA: how much of the direction to remove,
in units of the typical projection (default 1.0; 0 = no change). Every token is steered, thinking or not."""
import os


def apply(model):
    import mlx.core as mx
    import numpy as np
    data = np.load(os.path.expanduser(os.environ.get('STEER_FILE', '~/Code/colibri-poc/results/steer/direction.npz')))
    layer, scale = int(data['layer']), float(data['scale'])
    alpha = float(os.environ.get('STEER_ALPHA', '1.0'))
    v = mx.array(data['vector'].astype('float32'))
    lm = model.language_model.model
    cls = type(lm.layers[layer])
    orig = cls.__call__

    def call(self, *a, **k):
        out = orig(self, *a, **k)
        if self is lm.layers[layer] and alpha:
            x = out[0] if isinstance(out, tuple) else out
            proj = (x.astype(mx.float32) @ v)[..., None]          # how much of the direction each token has
            x = (x.astype(mx.float32) - alpha * mx.maximum(proj, 0) * v).astype(x.dtype)   # only the deliberating side
            out = (x, *out[1:]) if isinstance(out, tuple) else x
        return out

    cls.__call__ = call
    return lambda: setattr(cls, '__call__', orig)
