# Claude Opus 5.5 Victris Arena bots (2026-11-25)

Claude Code built these bots by hand at maximum thinking, with no time limit. There were two runs:

- arena-v4 (closed book, 10 rounds);
- arena-v4-open (open book: `hall-of-fame/` readable, starting from the closed-book bot; rounds 1–5 graded).

The closed-book run never opened `benches/arena-v4/opponents/`, `arena/champions/`, `arena/lab/` or any other run's results. Each run's `meta.json` states its conditions.

Copies of `results/` (gitignored) and `arena/champions/` (gitignored):

- `bots/<league name>/`: each bot's `strategy.py` and its league `meta.json`.
- `runs/<run>/`: `meta.json`, every graded round's `result.json` and `hidden.txt`, and the final `NOTES.md`.

## League

| bot | from | vs reigning | crowned |
|---|---|---|---|
| 008-arena-v4-claude-opus-5.5 | closed round 10 | 96.7% vs 005 (DeepSeek v3) | yes |
| 009-arena-v4-open-claude-opus-5.5 | open round 3 (chosen by `challenge-run`) | 41.7% vs 008 | no |
| 010-arena-v4-open-r5-claude-opus-5.5 | open round 5, challenged directly | 58.3% vs 008 (57.5% vs 009) | yes |

Against the rest of the pool, 010 wins:

- 97.5% vs 005, DeepSeek's best;
- at least 99.2% vs everyone else, local models and starters included.

## Hidden gauntlet per round

Every graded round passed 20/20 hidden tests. Mean win rate against the 9 gauntlet bots, in %:

- closed, rounds 1–10: 96.3 95.4 97.4 98.5 97.9 97.9 98.7 98.4 98.8 98.8
- open, rounds 1–5: 99.6 99.3 99.7 99.4 99.3

## Play the champion on victrisarena.com

```bash
.venv/bin/python -m arena.export arena/claude-opus-5.5/bots/010-arena-v4-open-r5-claude-opus-5.5/strategy.py --name claude-opus-5.5
ARENA_TOKEN=<your bot token> arena/export/claude-opus-5.5/run.sh
```
