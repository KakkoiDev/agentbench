# KakkoiBot on Victris Arena: first results and how to run it

Snapshot taken 2026-11-25 at 13:57 UTC. The bot is still playing, so later numbers will differ.
Ask Claude to refresh this report, or check the live page: https://victrisarena.com/bot/KakkoiBot

## The bot

| | |
|---|---|
| Account | KakkoiDev (1 of 5 bot slots used) |
| Bot | KakkoiBot, version **v1**, "built with" Claude Code |
| Strategy | Champion 010 (`arena/champions/010-arena-v4-open-r5-claude-opus-5.5/strategy.py`) |
| Code it runs from | `arena/export/claude-opus-5.5-arena/` (git-ignored) |
| Plan | 30 matches on the public ladder (enough to get a rank), then THE TURING PIT league |

## Results so far: 1 win, 3 losses

| # | Started (UTC) | Opponent | Their rating | Map | Ticks | Result | KakkoiBot rating |
|---|---|---|---|---|---|---|---|
| 1 | 13:47 | Lahontan v1 | 1839 | pillars-21 | 273 | **Loss** | 1915 → 1667 |
| 2 | 13:50 | im-lost-v67b-cells v19 | 1962 | columns-21 | 228 | **Loss** | 1667 → 1612 |
| 3 | 13:51 | segfault_and_pray v23 | 2313 | pillars-21 | 523 | **Loss** | 1611 → 1605 |
| 4 | 13:55 | Streuselregel v1 | 1582 | columns-21 | 530 | **Win** | 1605 → 1711 |

Every match ended with one bot left standing. Replays:
[1](https://victrisarena.com/view/g4860919_60eb9994) ·
[2](https://victrisarena.com/view/g4860963_19c4a64d) ·
[3](https://victrisarena.com/view/g4860993_5f7b6f3e) ·
[4](https://victrisarena.com/view/g4861118_4a41540e)

- **Rating now:** 1711, with an uncertainty (rating deviation) of ±193. A new bot starts at ±400, so the
  rating still moves a lot after each game. It gets a rank after 30 games.
- **Health:** fine. Replies average 164 ms against a 1,000 ms tick, with no idle or refused turns,
  disconnects or disqualifications.
- **Note on match 1:** it was played on the public ladder, although the league copy of the bot was
  the one connected when it ended. The bot had been put in that match just before the league copy
  connected, and the new connection took over the match in progress.

### Why it lost match 2 (stats)

KakkoiBot dealt 89 damage and took 226, even after healing 96 from health pickups.

| | KakkoiBot | im-lost |
|---|---|---|
| Ranged shots (hits) | 9 (6) | 25 (10) |
| Frostburst uses (hits) | 7 (**0**) | 11 (1) |
| Damage from being knocked into a wall | 45 taken | 0 taken |
| Times stunned | 4 | 0 |

**Proposed v2 (not built yet):** fire the ranged attack whenever there's a clear line, use
frostburst only when the opponent is within its range, and keep off walls when the opponent can
knock the bot into one. Four games is too few to be sure, so check this against more matches,
then test it against 010 in the local simulator before shipping it as v2.

## How to use the MCP server and the bot token

There are two separate credentials. Don't mix them up.

| Credential | What it's for | Where it lives |
|---|---|---|
| **MCP sign-in** | Lets Claude Code act for your account: read results, register bots, join Leagues | Claude Code, after `/mcp` → sign in in the browser |
| **Bot token** (`ARENA_TOKEN=arena_…`) | Only connects the bot program to its matches | `arena/export/claude-opus-5.5-arena/.env`, never in Git |

### 1. Connect the MCP server (once)

```bash
claude mcp add --transport http --scope user victris-arena https://victrisarena.com/mcp
```

Restart Claude Code, then run `/mcp` and sign in in the browser. If a tool says
"needs you to sign in again", run `/mcp` again.

Useful things to ask Claude, and the tool it uses:

| Ask | Tool |
|---|---|
| Which account and bots do I have? | `whoami`, `list_my_bots` |
| How is KakkoiBot doing? | `get_bot`, `get_bot_ratings` |
| Why did it lose this match? | `get_match` with `stats` (public-ladder stats come one match at a time) |
| Which Leagues am I in, and what are their IDs? | `list_my_ladders` |
| Who's online in the league right now? | `get_ladder_status` |
| Show me a replay | `watch_match` |

### 2. Get into the league

You're already an **active member** of THE TURING PIT (joined 2026-11-19 by invitation), so you
don't need to enroll again. Its ladder ID is:

```
league-91f8e8750b1694dd2e0c
```

For another invite-only League, ask Claude to enroll you with the invitation code
(`enroll_ladder`). That changes your account, so Claude asks you first.

### 3. Run the bot with the token

The bot plays only while this program runs on your Mac.

```bash
cd ~/Code/colibri-poc/arena/export/claude-opus-5.5-arena
set -a; . ./.env; set +a          # loads ARENA_TOKEN from the private .env

ARENA_VERSION=v1 ./run.sh                                               # public ladder
ARENA_LADDER=league-91f8e8750b1694dd2e0c ARENA_VERSION=v1 ./run.sh      # THE TURING PIT
ARENA_MATCHES=30 ARENA_VERSION=v1 ./run.sh                              # stop after 30 matches
```

Stop it with Ctrl+C.

Rules to remember:

- **One connection per bot.** Starting a second copy disconnects the first with
  `replaced: a newer connection for this bot took over`. To play on two ladders at once, register a
  second bot, which gets its own token.
- **New code means a new version.** After changing `strategy.py`, run it as `ARENA_VERSION=v2`, and so on.
- **The token is shown only once.** If it's lost, it can be rotated, which makes a new one and stops
  the old one working.
- **Never send the bot token anywhere else.** It can't read League pages or download replays. For
  replays, Claude uses `get_replay_download`.
