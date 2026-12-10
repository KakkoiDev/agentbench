"""Doubt meter (2026-12-10; owner: "i want confident thinking, not doubting"). Reads agent runs' thinking and counts
doubts: sentences that open by questioning ("Wait", "Hmm", "Actually", "Maybe", "Let me double-check" ...). Each doubt is
sorted by what came of it, from the text and the next tool call:

  correction   it finds a real mistake: says so ("that's wrong", "bug", "mistake", "missing") and the next action edits
  checked      it is settled by acting: the next action reads a file, runs the tests or searches
  speculation  "maybe/perhaps the test expects ..." guessed at in the head with no action that settles it
  recheck      re-reading or re-tracing what was already settled, with nothing changed

Confident thinking = fewer speculation and recheck doubts per 1,000 words, the same or more corrections, and the same
scores. Heuristic, not a judge: compare models and variants on the same runs, do not read single numbers as truth.

    .venv/bin/python benches/doubt_meter.py RUN_DIR...        # one line per run dir, then the total
"""
import json, re, sys
from collections import Counter
from pathlib import Path

OPEN = re.compile(r"^\W*(wait|hmm+|actually|but wait|hold on|hmm,|maybe|perhaps|or maybe|let me (re-?check|double[- ]check|verify|re-?read|re-?examine|look again)|let's (double[- ]check|re-?check|verify)|on second thought|no,? wait)\b", re.I)
MISTAKE = re.compile(r"\b(wrong|incorrect|mistake|bug|missing|not correct|doesn't match|does not match|fails?|broken|typo|off by)\b", re.I)
GUESS = re.compile(r"\b(maybe|perhaps|might|probably|expects?|expecting|i think|could be|possibly|assume)\b", re.I)
READS = {"read", "view_file", "find_text", "grep", "ls", "web_search", "web_fetch", "run_tests"}
EDITS = {"edit", "write", "replace_lines", "insert_lines", "create_file"}


def turns(path):
    """(thinking text, names of the tool calls that followed) per assistant message."""
    for line in open(path, errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        m = e.get("message") or {}
        if e.get("type") != "message_end" or m.get("role") != "assistant":
            continue
        th = "\n".join(c.get("thinking", "") for c in m.get("content", []) if c.get("type") == "thinking")
        calls = []
        for c in m.get("content", []):
            if c.get("type") == "toolCall":
                name = c.get("name", "")
                cmd = str((c.get("arguments") or {}).get("command", ""))
                if name == "bash":
                    name = "run_tests" if re.search(r"unittest|pytest|npm test", cmd) else ("read" if re.match(r"\s*(cat|head|sed -n|grep|ls)\b", cmd) else "bash")
                calls.append(name)
        yield th, calls


def classify(sentence, calls, seen):
    key = re.sub(r"\W+", " ", sentence.lower()).strip()[:80]
    if MISTAKE.search(sentence) and set(calls) & EDITS:
        return "correction"
    if set(calls) & READS:
        return "checked"
    if key in seen or re.search(r"\b(again|re-?check|re-?read|double[- ]check|look(ing)? back)\b", sentence, re.I):
        return "recheck"
    if GUESS.search(sentence):
        return "speculation"
    return "recheck"


def measure(run_dir):
    kinds, words, seen = Counter(), 0, set()
    for f in sorted(Path(run_dir).glob("*/pi.jsonl")):
        for th, calls in turns(f):
            words += len(th.split())
            for s in re.split(r"(?<=[.!?:])\s+|\n+", th):
                if OPEN.match(s):
                    kinds[classify(s, calls, seen)] += 1
                    seen.add(re.sub(r"\W+", " ", s.lower()).strip()[:80])
    return kinds, words


def line(name, kinds, words):
    per = lambda k: 1000 * kinds[k] / max(words, 1)
    needless = kinds["speculation"] + kinds["recheck"]
    return (f"{name:60s} {words:7d} words  doubts {sum(kinds.values()):4d}  needless {1000 * needless / max(words, 1):5.1f}/1k "
            f"(speculation {per('speculation'):4.1f}, recheck {per('recheck'):4.1f})  checked {per('checked'):4.1f}  correction {per('correction'):4.1f}")


if __name__ == "__main__":
    total, tw = Counter(), 0
    for d in sys.argv[1:]:
        k, w = measure(d)
        total += k; tw += w
        print(line(Path(d).name, k, w))
    if len(sys.argv) > 2:
        print(line("TOTAL", total, tw))
