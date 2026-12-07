"""overthink bench report (2026-11-27): per variant, solved tasks, hidden tests and how long Inkling's thinking turns ran.
result.json undercounts a turn cut by the timeout (its output_tokens/model_ms), so thinking is measured from pi.jsonl."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'results'
TASKS = ['calc-evaluator', 'ics-recurrence', 'json-patch']
EARLIER = {'base (smoke, same harness)': 'agentic-v4-inkling-2-mini-26b-a5b-nvfp4-smoke-agentbox-all'}


def thinking(jsonl):
    turns, cur = [], 0
    for line in open(jsonl):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('type') == 'message_start' and (e.get('message') or {}).get('role') == 'assistant':
            turns.append(cur); cur = 0
        a = e.get('assistantMessageEvent') or {}
        if a.get('type') == 'thinking_delta':
            cur += len(a.get('delta', ''))
    turns.append(cur)
    return max(turns), sum(turns)


def row(name, d):
    cells, solved, hidden, total, longest, wall = [], 0, 0, 0, 0, 0
    for t in TASKS:
        r = d / t / 'result.json'
        if not r.exists():
            cells.append(f'{t}: —'); continue
        j = json.loads(r.read_text())
        lo, _ = thinking(d / t / 'pi.jsonl')
        solved += j['solved']; hidden += j['hidden_passed']; total += j['hidden_total']; longest = max(longest, lo); wall += j['wall_s']
        stops = (j.get('guard') or {}).get('budgetStops') or 0
        cells.append(f"{t}: {'✔' if j['solved'] else '✘'} {j['hidden_passed']}/{j['hidden_total']} · {j['wall_s']/60:.0f} min · "
                     f"longest {lo/1000:.0f}k" + (f' · {stops} stops' if stops else ''))
    return f"| {name} | {solved}/3 | {hidden}/{total} | {longest/1000:.0f}k | {wall/60:.0f} min | {'; '.join(cells)} |"


def main():
    print('| Variant | Solved | Hidden tests | Longest thinking turn (chars) | Total time | Per task |')
    print('|---|---:|---:|---:|---:|---|')
    for name, run in EARLIER.items():
        print(row(name, ROOT / run))
    for d in sorted(ROOT.glob('agentic-v4-inkling-2-mini-26b-a5b-nvfp4-overthink-*'), key=lambda p: p.stat().st_mtime):
        print(row(d.name.split('overthink-')[1], d))


if __name__ == '__main__':
    sys.exit(main())
