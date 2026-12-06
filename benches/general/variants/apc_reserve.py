"""Cap the prefix cache's prefill memory reserve (2026-12-07). mlx-vlm's APC admits a request only if the GPU working set
has room for 2x its estimate of the request's cache; for Inkling 2 the estimate grows with the whole prompt in every
layer (20 of its 24 layers keep only a 1024-token window), so prompts from ~40k tokens were refused outright ("cannot fit
the APC prefill memory budget even alone", HTTP 500) while the real growth from 16k to 96k was ~2 GB
(results/kv-check.json). The reserve is capped at APC_PREFILL_RESERVE_CAP_GB (default 4). Applied to every Inkling model
served by mlx-vlm (benches/local_engines.py). apply() returns undo()."""
import os

from mlx_vlm import apc_coordinator as AC


def apply(model):
    cap = int(float(os.environ.get('APC_PREFILL_RESERVE_CAP_GB', '4')) * (1 << 30))
    orig = AC.PrefillMemoryPlan.reserve_bytes

    def reserve_bytes(self, live_bytes=0):
        return min(orig(self, live_bytes), cap)
    AC.PrefillMemoryPlan.reserve_bytes = reserve_bytes
    return lambda: setattr(AC.PrefillMemoryPlan, 'reserve_bytes', orig)
