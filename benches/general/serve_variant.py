#!/usr/bin/env python3
"""mlx-vlm's server with a change applied to the model as it is loaded (2026-12-04): the same variants drift_check.py
uses (benches/general/variants/*.py, apply(model) -> undo()), so a changed model runs under pi, the general bench and the
coding benches exactly as the unchanged one does.

    serve_variant.py --variant benches/general/variants/nowait.py -- --model inkling-2-mini-mlx-3bit --port 8098 ...
Everything after -- goes to mlx_vlm.server. Several --variant are applied in order. Their settings come from the
environment (NOWAIT_BIAS, STEER_FILE, STEER_ALPHA)."""
import importlib.util, sys


def main():
    argv = sys.argv[1:]
    cut = argv.index('--') if '--' in argv else len(argv)
    own, rest = argv[:cut], argv[cut + 1:]
    variants = [own[i + 1] for i, x in enumerate(own) if x == '--variant']
    mods = []
    for path in variants:
        spec = importlib.util.spec_from_file_location(f'variant{len(mods)}', path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        mods.append(m)
    import mlx_vlm.utils as U
    import mlx_vlm.server.generation as G
    orig = U.load

    def load(*a, **k):
        model, processor = orig(*a, **k)
        for m in mods:
            m.apply(model)
        print(f'serve_variant: applied {", ".join(variants) or "nothing"}', file=sys.stderr, flush=True)
        return model, processor

    U.load = G.load = load
    sys.argv = ['mlx_vlm.server', *rest]
    from mlx_vlm.server import main as server_main
    server_main()


if __name__ == '__main__':
    main()
