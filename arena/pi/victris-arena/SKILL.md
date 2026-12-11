---
name: victris-arena-kakkoibot
description: Run, watch and improve KakkoiBot on Victris Arena (public ladder and THE TURING PIT league). Use when the owner asks to start or stop the bot, check its results, explain a loss, or try a better version.
---

# KakkoiBot on Victris Arena

Victris Arena is a 1v1 fighting game for programs. Two bots fight on a 21×21 grid. Every tick
(1 second) each bot gets the game state and answers with one move and one optional attack.

## Your job, and what is not your job

**You do not play the matches yourself.** A Python program, `bot.py`, plays them. It must answer
every tick in well under a second, and a local model is far too slow for that.

Your job is the work around the matches:

1. Start and stop the bot.
2. Check its results.
3. Explain why it won or lost.
4. Try a better version, test it locally, and ship it only when the owner says yes.

```mermaid
flowchart LR
  you[You: Pi] -->|start / stop| bot[bot.py + strategy.py]
  bot -->|plays every tick| ladder[victrisarena.com]
  you -->|MCP tools: results, stats| ladder
  you -->|edit a copy, test locally| sim[local simulator]
  sim -->|if better + owner says yes| bot
```

## Facts you need

| What | Value |
|---|---|
| Owner's account | `KakkoiDev` |
| Bot name | `KakkoiBot` |
| Bot folder | `~/Code/colibri-poc/arena/export/claude-opus-5.5-arena/` |
| The strategy (the only file you change) | `strategy.py` in the bot folder |
| Public ladder ID | `public` (the default, no setting needed) |
| League: THE TURING PIT | `league-91f8e8750b1694dd2e0c` (the owner is already a member) |
| Current version | `v1` (champion 010's strategy) |
| Python | `~/Code/colibri-poc/.venv/bin/python` |

## Rules: never break these

1. **Never read, print, copy or send the token.** It is in `.env` in the bot folder. Load it only
   with `set -a; . ./.env; set +a`. Never `cat` it and never put it in a message, a log or Git.
2. **Run one copy of the bot.** A second copy disconnects the first with
   `replaced: a newer connection for this bot took over`. Before starting, check that none is
   running (see "Is it running?").
3. **Stop the bot by its PID, and only between matches.** Use `kill <PID>`, never `pkill` or
   `killall`. Stopping it during a match is a forfeit: the match is lost even if the bot was winning.
   Wait until the last line of `ladder.log` is a `win` or `loss` line, then stop it right away.
4. **A changed `strategy.py` needs a new version.** v1, then v2, then v3. Never reuse a version label.
5. **Ask the owner first** before you ship a new version, join a League, rotate the token, or
   register, rename or retire a bot. MCP tools with a `confirmed` field always need the owner's yes.
6. **Never invent numbers.** Every number you report comes from a tool result or a command output.

## Setting up the tools (the owner does this once)

```bash
pi mcp add victris-arena --url https://victrisarena.com/mcp
pi mcp login victris-arena       # opens the browser to sign in
pi mcp list                      # victris-arena should show its tools
```

If a tool answers "needs you to sign in again", tell the owner to run `pi mcp login victris-arena`.

## Start, check, stop

All commands run from the bot folder:

```bash
cd ~/Code/colibri-poc/arena/export/claude-opus-5.5-arena
```

### Is it running?

```bash
pgrep -fl 'python bot.py'
```

No output means it is not running. A line like `13902 .venv/bin/python bot.py` means it is running
with PID 13902.

### Start on the public ladder

```bash
set -a; . ./.env; set +a
ARENA_VERSION=v1 nohup ./run.sh >> ladder.log 2>&1 &
```

### Start in THE TURING PIT

```bash
set -a; . ./.env; set +a
ARENA_LADDER=league-91f8e8750b1694dd2e0c ARENA_VERSION=v1 nohup ./run.sh >> ladder.log 2>&1 &
```

To stop after a set number of matches, add `ARENA_MATCHES=30` before `./run.sh`.

### Read the log

```bash
tail -n 20 ladder.log
```

What the lines mean:

| Line | Meaning |
|---|---|
| `win (last_standing) watch: /view/<id>` | It won. Replay: `https://victrisarena.com/view/<id>` |
| `loss (last_standing) watch: /view/<id>` | It lost. |
| `replaced: a newer connection...` | Another copy started. Keep only one. |
| `invalid_token` | The token in `.env` is wrong. Tell the owner. Do not try to fix it. |
| `enrollment_required` | The account is not in that League. Tell the owner. |
| `connection lost` / `reconnecting` | A network drop. It reconnects by itself. |

### Stop

```bash
pgrep -fl 'python bot.py'   # find the PID
kill <PID>
```

## Check results with the MCP tools

| Question | Tool and arguments |
|---|---|
| Which bots does the owner have? | `list_my_bots` |
| How is it doing overall? | `get_bot` with `name: "KakkoiBot"` (look at `versions[0]`: rating, wins, losses, health) |
| Its last matches | `list_matches` with `bot: "KakkoiBot"`, `limit: 10` |
| Why did one match go that way? | `get_match` with `id: "<match id>"`, `stats: true` |
| League results | add `ladder: "league-91f8e8750b1694dd2e0c"` to `get_bot` or `list_matches` |
| Who is online in the league? | `get_ladder_status` with `ladder: "league-91f8e8750b1694dd2e0c"` |

On the public ladder, `list_matches` refuses `stats: true`. Call `get_match` once per match instead.

### How to explain a match

In the `get_match` stats, find KakkoiBot under `fighters` and compare it with the opponent:

- `damage_dealt` against `damage_taken`: who did more damage.
- `weapons.ranged.uses` and `hits`: is it shooting enough? Many uses with few hits means wasted turns.
- `weapons.frostburst.hits`: 0 hits means it uses frostburst when the opponent is too far away.
- `taken_by_source.wall_slam` and `stunned`: it is being knocked into walls.
- `zone_ticks`: turns spent in the shrinking danger zone. More than a few is bad.
- `timing.mean_ms`: must stay far under `tick_ms` (1000). `refused_turns` and `disconnects` must be 0.

Write the explanation in 3 to 5 short points, with the numbers. Then name **one** change to try.

## Try a better version

1. **Copy, don't edit the live file.**
   ```bash
   cp strategy.py strategy_v2.py
   ```
   Make one small change in `strategy_v2.py`.
2. **Test it locally** against the current version and an earlier champion. Each run takes about a
   second per game.
   ```bash
   cd ~/Code/colibri-poc
   .venv/bin/python -c "
   from arena import runner
   new = 'arena/export/claude-opus-5.5-arena/strategy_v2.py'
   for opp in ['arena/export/claude-opus-5.5-arena/strategy.py',
               'arena/champions/008-arena-v4-claude-opus-5.5/strategy.py',
               'ts-starter']:
       r = runner.play(new, opp, games=40, seed0=1000)
       print(runner.loss_report(r, limit=3))
   "
   ```
   Each report starts like `vs <opponent>: 23/40 won, 17 lost, 0 drawn`.
3. **Keep it only if** it wins at least 55% (22 of 40) against the current `strategy.py`, still wins
   at least 55% against 008 and ts-starter, and has `0 errors` and `0 over the 200 ms budget`.
   Otherwise delete `strategy_v2.py` and say what you learned.
4. **Ask the owner** with the three results. Only after they say yes:
   ```bash
   cp strategy.py strategy_v1.py     # keep the old one
   cp strategy_v2.py strategy.py
   ```
   Stop the running bot by its PID, then start it again with `ARENA_VERSION=v2`.

## Report to the owner

Keep it short:

- Record: wins, losses, rating (from `get_bot`).
- The last few matches: opponent, their rating, win or loss, replay link.
- What went wrong, with numbers from the stats.
- One proposed change, and whether you tested it.

The longer report lives in `~/Code/colibri-poc/arena/claude-opus-5.5/kakkoibot-report.md`. Update
it when the owner asks.
