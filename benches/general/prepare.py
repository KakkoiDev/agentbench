#!/usr/bin/env python3
"""The general bench's fixed samples, from the datasets downloaded in raw/ (2026-12-04; hf download of openai/gsm8k,
evalplus/humanevalplus, TIGER-Lab/MMLU-Pro, google/IFEval). Run once with a Python that has pyarrow:

    ~/Code/mlx-vlm-inkling/.venv/bin/python -I benches/general/prepare.py

Writes gsm8k.jsonl (150), humaneval.jsonl (80), mmlu.jsonl (15 per subject, 14 subjects = 210), ifeval.jsonl (150 whose
instructions all have checks). Seeded: every model and every variant gets the same items."""
import json, random, re, sys
from pathlib import Path
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
sys.path.insert(0, str(HERE))
import ifeval_checks  # noqa: E402


def write(name, rows):
    with open(HERE / name, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(name, len(rows))


def main():
    rnd = random.Random(20261204)
    g = pq.read_table(RAW / "gsm8k/main/test-00000-of-00001.parquet").to_pylist()
    g = rnd.sample(g, 150)
    write("gsm8k.jsonl", [dict(id=f"gsm8k-{i}", question=r["question"],
                               answer=re.sub(r"[,$]", "", r["answer"].split("####")[-1].strip())) for i, r in enumerate(g)])

    h = pq.read_table(next((RAW / "humanevalplus/data").glob("test-*.parquet"))).to_pylist()
    h = rnd.sample(h, 80)
    write("humaneval.jsonl", [dict(id=r["task_id"], prompt=r["prompt"], entry_point=r["entry_point"], test=r["test"]) for r in h])

    m = pq.read_table(RAW / "mmlu-pro/data/test-00000-of-00001.parquet").to_pylist()
    by = {}
    for r in m:
        by.setdefault(r["category"], []).append(r)
    rows = []
    for cat in sorted(by):
        for r in rnd.sample(by[cat], 15):
            opts = r["options"] if isinstance(r["options"], list) else eval_list(r["options"])
            rows.append(dict(id=f"mmlu-{r['question_id']}", category=cat, question=r["question"], options=opts, answer=r["answer"]))
    write("mmlu.jsonl", rows)

    f = [json.loads(l) for l in open(RAW / "ifeval/ifeval_input_data.jsonl")]
    f = [r for r in f if all(i in ifeval_checks.CHECKS for i in r["instruction_id_list"])]
    f = rnd.sample(f, 150)
    write("ifeval.jsonl", [dict(id=f"ifeval-{r['key']}", prompt=r["prompt"], instruction_id_list=r["instruction_id_list"],
                                kwargs=r["kwargs"]) for r in f])


def eval_list(s):
    """MMLU-Pro's options as stored: a Python-style list of strings (parsed as JSON after quote fixing, never eval)."""
    import ast
    return ast.literal_eval(s)


if __name__ == "__main__":
    main()
