#!/usr/bin/env python3
"""A Qwen4 model folder whose n-gram table stays on disk (hard links, no copy), from mlx-community's 4-bit text build.
    ~/Code/mlx-vlm-inkling/.venv/bin/python benches/general/qwen4_external_ple.py SOURCE TARGET [--cache-rows N]"""
import argparse, importlib.util, json, sys, time
from pathlib import Path

spec = importlib.util.spec_from_file_location('qwen4_ple', Path(__file__).parent / 'variants/qwen4_ple.py')
spec.loader.exec_module(importlib.util.module_from_spec(spec)) if False else None
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
from mlx_vlm.models.qwen4_exp.ple_storage import prepare_external_ple_model  # noqa: E402

a = argparse.ArgumentParser(); a.add_argument('source'); a.add_argument('target'); a.add_argument('--cache-rows', type=int, default=65536)
a = a.parse_args()
t = time.time()
p = prepare_external_ple_model(a.source, a.target, cache_rows=a.cache_rows)
idx = json.loads((Path(a.target) / 'model.safetensors.index.json').read_text())
print(json.dumps(dict(seconds=round(time.time() - t, 1), external_ple_gb=round(int(idx['metadata']['external_ple_bytes']) / 1e9, 2),
                      files=len(p['linked_weight_files']), manifest=p['external_ple_manifest'])))
