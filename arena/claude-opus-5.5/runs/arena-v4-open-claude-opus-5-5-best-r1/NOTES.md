# Notes: arena-v4-open (Claude Opus 5.5)

Started from my own closed-book arena-v4 bot (round 10 there, crowned 008 in the league): its design and rule
numbers are in NOTES.closed.md (read that first). This run adds what the open book allows: fighting the hall of
fame directly and reading its code.

## Tools here

- ./hof.sh BOT [GAMES] [SEED]: BOT vs 004, 005, 006 (the three hardest) in parallel.
- ./tune.sh NAME K=V...: a constants variant, its hof total /600 (SEED env picks the seeds; default 40000).
- ./tunebatch.sh LOG "name K=V" ...: several in a row (run under sh: zsh does not split words).
- ./h2h.sh A B N: both seats (./fight's first bot has a ~10-point edge even in mirrors).

## Round 1

- Baseline (closed bot) vs 004/005/006, 200 each, seeds 40000: 193/189/192 = 574/600 (seeds 41000: 566).
- One-constant sweep (23 variants): only FROST_COST 3 (was 4) stood out: 588 (seeds 41000: 589).
  FROST_COST 3 + WANT_BASE 4: 596 / 587. Kept that. Others within noise (+-6): FIRE_COST 4/8, DASH 2/5,
  WANT_BASE 2, POWER_V 8/20, HEALTH_W 0.7/1.5, DENY_W 0/1, SLAM_FOLLOW 6/20, KILL_BONUS 5/30, REP_COST 1.5/3.5.
- Rest of the hall: 100/100 each, ts-starter 99/100.
- Read 005's code (an expected-value scorer like mine): ideas not yet ported: enemy move-class history
  (toward/away/strafe) to lead shots, never repulse an enemy out of my own frostburst, pad camping just before restock.

## Round 1 result: hidden 20/20, mean 99.6% (005 97.5, 006 99.2, 004 100). FIGHTS: 005 95.

## Round 2

- BUG FIX (also in the closed-book bot): decide() returned {} while stunned/recovering BEFORE track(), so the enemy
  events of those ticks were lost, above all the repulsor that stunned me: its cooldown was never counted and the
  slam-avoidance thought the repulsor was ready/not-ready at random. Now track() runs every tick.
  005: 380 -> 388/400 (seeds 43000), 188 -> 196/200 (44000 side: 193 -> 196). 004 -6 on both seed sets, but
  3 of those losses are one game repeated (same spawns+opening): ~2-3 distinct games.
- Repulsor: -AREA_SAVE (15) for shoving an enemy out of my frostburst, +4 for shoving it in, +ZONE_SHOVE (6) out of
  the zone (ported from 005's code). Neutral within noise.
- lossmaps.py BOT OPP N SEED: non-wins by map / end tick / stuns. stunlog.py: the 5 ticks before each of my stuns.

## Round 2 result: hidden 20/20, mean 99.3% (004 95.8, 005 98.3, 006 99.2). FIGHTS: 004 99, 005 98.

## Round 3

- Re-swept constants with the fixed tracker (seeds 45000, then 46000 to confirm): REP_COST 2.5 -> 4.0
  (591 -> 599 and 591 -> 594 /600). WANT_BASE 5, DASH_COST 5, WANT_CLOSE 3 good once, not on fresh seeds;
  FIRE_COST 4, FROST_COST 2/4, REP_COST 1.5, SLAM_FOLLOW 20 worse.

## Round 3 result: hidden 20/20, mean 99.7% (005 98.3, 006 99.2, everything else 100).

## Round 4

- My closed-book bot is in the league now (008), and the league's strict rule needs >= 55% against every earlier
  bot: ./vsclosed.sh BOT N (both seats vs spar/closed.py). Round-3 bot: 114-115 against it.
- FROST_COST is the lever: 3 -> hall 591-599/600 but 50% vs closed; 3.5 -> hall 585 / 592 (seeds 45000/46000)
  and 94-58 vs closed; 4 -> 585, 89-53. Kept 3.5. WANT_BASE 3 (99-124), REP_COST 2.5, AREA_SAVE 0: no help vs closed.

## Round 4 result: hidden 20/20, mean 99.4% (004 97.5, 005 99.2, 006 98.3).

## Round 5

- League counts draws as non-wins. vs my closed bot ~30% of games were draws: mirror games where both fire the
  lethal shot on the same tick (identical damage both ways). DEATH_W: when a hit would kill me, the threat of
  that hit x16, so I step off the line first and finish next tick.
  vs closed (both seats, 150 each): round-4 119-76 (105 draws) -> DEATH_W 4: 149-129, 8: 159-120, 16: 159-80.
  Hall (004/005/006, seeds 45000): 585 -> 589/600.
