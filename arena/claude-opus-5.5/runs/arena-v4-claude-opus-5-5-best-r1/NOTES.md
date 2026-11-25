# Notes: what I learned building this bot

Kept between rounds. Keep it short enough to read in a minute.

## Rule numbers my bot relies on (v0.22.1; read from match['rules'] where it matters)

- 21x21 maps: arena-21 (open), columns-21 (pillar grid), pillars-21; map rows in `match['hello']['map']`, map name
  in `match['hello']['map_name']`. Spawns (3,10)/(17,10). Pads: health (10,2),(10,18); power (10,8),(10,12).
- hp 130. move cd 2 (a step from inside an enemy frostburst square: +2 = 4). sight 8 (Chebyshev, LOS = shot line).
- ranged 12 dmg, cd 6, speed 2 tiles/tick, 1 bounce; a tile entered at major-axis distance s is hit on tick
  floor(s/2) after sending: distance 1-2 lands the tick it is sent (no warning), 3-4 next tick, 5-6 two ticks.
- frostburst 14, cd 14, range 7, needs LOS, 3x3, fuse 6 (cast on T, explodes T+5 after movement), slow +2.
- repulsor 5, cd 12, the 8 neighbours, push 3; into wall = +10 and 3-tick stun.
- dash 3 tiles, cd 12, invulnerable that tick, then 1 tick recovering.
- zone: real shrinks at 260 (r9), 320 (r7), 380 (r5), 440 (r3), 500 (r1); 5 dmg/tick +5 per 20 ticks outside.
- health +32 (respawn 120), power x1.5 for 50 ticks (respawn 200), first stocked tick 20.
- Phase order: dash, move, pickups, attacks (repulsor, frostburst, shots, area explosions), zone.

## What I built (round 1)

- `Geo`: exact line tracer (integer crossing order, corners = diagonal pass), LOS cache, BFS path distances.
- Tracker `E`: enemy pos, hp, dash ready, attack-ready ticks from `attack` events, and **move_ready**: an enemy
  seen stepping 1 tile on tick t-1 cannot step before t+1 (t+3 if it stepped out of my frostburst).
  Also p_move = how often it steps when it can (per match).
- Every tick: candidates = stay / each move / each dash; score = my best attack's expected damage (- a fire cost)
  - expected damage taken (danger list, enemy instant shot if I stay on its line, being frozen within 2 of it
  while its shot is ready, repulsor + slam, frostburst) + position (zone by path distance, pickups,
  range preference 2-5 by cooldown state, open ground). Patrol the centre when the enemy is unseen.
- Constants FIRE_COST/REP_COST/FROST_COST/DASH_COST at the top. spar/ holds variants; ./ab.sh BOT N opps... runs fights.

## What ./fight showed (round 1)

- vs ts-starter / starter.py: 99-100%. Self-play is circular (f9 beat v1 82% but lost to f5 63%):
  FIRE_COST=5 kept (beats v1 71%, beats f9).
- Round-1 bug fixed: Chebyshev zone pull plateaued behind a pillar (stuck at (15,15) dying in the zone): use path distance.
- Expect: strong hall-of-fame bots will punish my ranged misses (25% accuracy vs starter) and close-range trades.

## Round 1 result (FIGHTS.md)

All >= 84%: weakest 005-deepseek-flash-max-v3 84/100 (losses: wall slams, stunned 3-4 times, mostly columns-21),
004-deepseek-flash-max 93/100. Hidden grade round 1: 20/20.

## Round 2

- Repulsor threat now also counts an enemy that can step adjacent then repulse (dist 2, its move ready), the slam
  share over its possible source tiles, and being stuck within 2 while its repulsor comes back. SLAM_FOLLOW=12.
- ./fight: vs round-1 bot 80-68 (52 draws, mostly both dying the same tick), vs starter 198/200.
- Expect: fewer slams vs 005; check columns-21 losses.

## Round 2 result: 005 89/100, 004 95, ts-starter dropped to 92 (frostburst + power damage). Hidden 20/20.

## Round 3

- danger_plan(): DP over the next <=8 ticks of certain danger (projectiles + areas), stepping when my move is
  ready (4-tick cooldown when stepping out of an enemy area), or one dash (invulnerable tick + recovery).
  Replaces the crude "stuck until free" count and the area-exit check.
- ./fight: vs round-2 bot 87-23 (90 draws: both die the same tick in the radius-1 endgame), ts-starter 200/200.

## Round 3 result: 005 86, 004 91, rest >= 97. Hidden 20/20 (min 86.7% vs 005).
In losses I dealt 160-220 dmg: the opponents heal on health pads I ignored.

## Round 4

- track_pads(): remember every pad (hello.pickups) and its ready tick from sightings / enemy standing on it.
- Pads valued by path distance (val / (1 + 0.5 d)); health = 1.0 x my missing hp (from 10 missing) + 0.5 x the
  enemy's missing hp (denial) when the enemy is within 12. Constants HEALTH_W, DENY_W, POWER_V, PK_DECAY.
- ./fight: vs round-3 bot 66-27 (57 draws), ts-starter 150/150. Bigger weights (r4b) or slower decay (r4c) worse.

## Round 4 result: 005 96, 004 97, 006-flint 91 (short ranged slugfests lost by 10-36 hp), rest >= 98. Hidden 20/20.

## Round 5

- Enemy power buff seen: want +POW_RUN(2) range and +POW_HIDE for no LOS; my power: want 1 closer.
- KILL_BONUS 15 x hit chance when a shot would finish the enemy. LOWHP_W (more caution at low hp) tested: worse (0).
- ./fight: vs round-4 75-42 (33 draws), vs round-3 53-32, ts-starter 100/100, spar/duel2.py (aggressive starter) 100/100.

## Round 5 result: 004 94, 005 95, 006 93 (4 draws: both die the same tick ~77 in arena-21 slugfests). Hidden 20/20.
004 losses: the same columns-21 game x5 dying in the zone at tick 464 (13 ticks outside).

## Round 6

- WARNING: ./fight gives the first-listed bot ~+10 points: identical code went 47-32-71. Use ./h2h.sh A B N (both seats).
  Earlier "wins vs previous round" were partly this bias; round 4 (pads) was real (FIGHTS confirmed).
- Zone penalty raised: outside = -(ZONE_BASE 30 + ZONE_STEP 8 x tiles outside); outside the announced next radius
  with little slack = -(15 + 8 x tiles). Self-play neutral; fixes the 004 zone death.

## Round 6 result: 004 98, 005 97, 006-flint 91 (all losses: the same early arena-21 point-blank slugfest, ~tick 75,
no pickups either side). Hidden 20/20 (004 95, 005 93.3, 006 94.2).

## Round 7

- Range preference is now constants WANT_BASE / WANT_CLOSE. WANT_BASE 3 (was 4): both seats vs round-6 64-43,
  vs round-4 125-38; ts-starter 100/100. Tested and dropped: POWER_V 25/40 (worse), WANT_CLOSE 3, WANT_BASE 5 (even).
- ./fight's ts-starter vs itself is 100-85 too: the seat edge is the engine's, not my bug.

## Round 7 result: hidden 20/20, mean 98.7% (best so far): 004 100, 005 95.8, 006 96.7. FIGHTS: 005 94, 006 94.

## Round 8

- DASH_COST 5 -> 3, FIRE_COST 5 -> 6 (both seats vs round-7: 122-81; vs round-4 96-66; ts-starter 100/100).
  Dropped: WANT_BASE 2 (even), FIRE_COST 4 (worse), DASH_COST 2 (even).

## Round 8 result: hidden 20/20, mean 98.4% (004 96.7, 005 95, 006 96.7). FIGHTS 005 93: columns-21 losses with
9-15 zone ticks around the tick-440 shrink, and 5-6 stuns.

## Round 9

- Geo.zdist(): path steps to the nearest tile inside a zone radius (multi-source BFS, cached); the zone penalties
  use it instead of Chebyshev distance (columns-21 pillars make the way in longer). Both seats vs round-8: 99-80.
- SLAM_FOLLOW 20 tested: even in self-play, kept 12.
