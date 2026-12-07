"""Doubt words held back (2026-12-04): Inkling 2 Mini's long thinking turns are full of "Hmm" (3.6 per 1000 words),
"Actually" and "Wait", each opening another round of doubt. Lowering those tokens' scores keeps the model from starting
one (the "NoWait" idea, reported on other reasoning models: much shorter reasoning at the same accuracy).

NOWAIT_BIAS: how much to lower them (default 8; a large value bans them). Applied to every token the model makes, so
answers lose them too (they rarely need them). Inkling 2's tokenizer: each id below is one whole word."""
import os

IDS = [44150, 35252, 33622, 167747, 153318, 127752]   # Hmm, hmm, Wait, " Wait", " wait", Actually


def apply(model):
    import mlx.core as mx
    cls = type(model.language_model)
    orig = cls.__call__
    bias = float(os.environ.get('NOWAIT_BIAS', '8'))
    ids = mx.array(IDS)

    def call(self, *a, **k):
        out = orig(self, *a, **k)
        logits = getattr(out, 'logits', None)
        if logits is not None:
            vocab = logits.shape[-1]
            penalty = mx.zeros((vocab,), dtype=logits.dtype).at[ids].add(-bias)
            out.logits = logits + penalty
        return out

    cls.__call__ = call
    return lambda: setattr(cls, '__call__', orig)
