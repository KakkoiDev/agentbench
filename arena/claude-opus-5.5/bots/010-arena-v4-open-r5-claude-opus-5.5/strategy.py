"""Victris Arena bot (Claude Opus 5.5, arena-v4 closed book).

Core idea: the timing game. A fighter that stepped on tick t cannot step on t+1 (move cooldown 2, 4 when the step
starts inside an opponent's frostburst), and a shot from 1-2 tiles lands the tick it is sent. So:
- track when the enemy can next step (from its observed steps) and fire only when the shot is likely to land;
- never end a tick frozen within reach of an enemy whose shot is (probably) ready;
- every candidate turn (stay / step / dash, plus the best attack from the landing tile) is scored by
  expected damage dealt - expected damage taken + position.
"""

INF = 10 ** 9
FIRE_COST = 6.0
REP_COST = 4.0
FROST_COST = 3.5
DASH_COST = 3.0
SLAM_FOLLOW = 12.0
HEALTH_W = 1.0
DENY_W = 0.5
POWER_V = 14.0
PK_DECAY = 0.5
POW_RUN = 2
DEATH_W = 16.0
AREA_SAVE = 15.0
ZONE_SHOVE = 6.0
WANT_CLOSE = 2
WANT_BASE = 4
ZONE_BASE = 30.0
ZONE_STEP = 8.0
LOWHP_W = 0.0
KILL_BONUS = 15.0
POW_HIDE = 1.5
DIRS = {'N': (0, -1), 'NE': (1, -1), 'E': (1, 0), 'SE': (1, 1), 'S': (0, 1), 'SW': (-1, 1), 'W': (-1, 0), 'NW': (-1, -1)}
DVEC = list(DIRS.values())


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


# ----------------------------------------------------------------------------------------------- geometry
_GEO = {}


class Geo:
    def __init__(self, rows):
        self.H = len(rows)
        self.W = len(rows[0])
        self.walls = set()
        for y, row in enumerate(rows):
            for x, c in enumerate(row):
                if c == '#':
                    self.walls.add((x, y))
        self.los_cache = {}
        self.bfs_cache = {}
        self.trace_cache = {}

    def wall(self, x, y):
        return x < 0 or y < 0 or x >= self.W or y >= self.H or (x, y) in self.walls

    def can_step(self, a, d):
        x, y = a[0] + d[0], a[1] + d[1]
        if self.wall(x, y):
            return False
        if d[0] and d[1] and (self.wall(a[0] + d[0], a[1]) or self.wall(a[0], a[1] + d[1])):
            return False
        return True

    def neighbors(self, a):
        return [(a[0] + d[0], a[1] + d[1]) for d in DVEC if self.can_step(a, d)]

    def trace(self, o, t, max_s=30.0):
        """Tiles a straight line from o's centre through t's centre passes through (interiors), with the
        major-axis distance s at which it enters each. Stops before the first wall. Returns (path, wall_tile)."""
        key = (o, t, max_s)
        r = self.trace_cache.get(key)
        if r is not None:
            return r
        x0, y0 = o
        dx, dy = t[0] - x0, t[1] - y0
        A, B = abs(dx), abs(dy)
        m = max(A, B)
        path = [((x0, y0), 0.0)]
        if m == 0:
            return path, None
        sx = 1 if dx > 0 else -1
        sy = 1 if dy > 0 else -1
        i = j = 0
        cx, cy = x0, y0
        hit = None
        while True:
            vx = (2 * i + 1) * B if A else INF   # x-crossing number i at u = (2i+1)/(2A), scaled by 2AB
            vy = (2 * j + 1) * A if B else INF
            if A and B:
                if vx == vy:
                    s = (2 * i + 1) * m / (2.0 * A)
                    cx += sx; cy += sy; i += 1; j += 1
                elif vx < vy:
                    s = (2 * i + 1) * m / (2.0 * A)
                    cx += sx; i += 1
                else:
                    s = (2 * j + 1) * m / (2.0 * B)
                    cy += sy; j += 1
            elif A:
                s = i + 0.5
                cx += sx; i += 1
            else:
                s = j + 0.5
                cy += sy; j += 1
            if s > max_s:
                break
            if self.wall(cx, cy):
                hit = (cx, cy)
                break
            path.append(((cx, cy), s))
        r = (path, hit)
        if len(self.trace_cache) > 20000:
            self.trace_cache.clear()
        self.trace_cache[key] = r
        return r

    def los(self, a, b):
        a = tuple(a); b = tuple(b)
        if a == b:
            return True
        key = (a, b) if a < b else (b, a)
        r = self.los_cache.get(key)
        if r is None:
            path, _ = self.trace(key[0], key[1], cheb(a, b) + 0.6)
            r = any(p == key[1] for p, _ in path)
            self.los_cache[key] = r
        return r

    def bfs(self, src):
        src = tuple(src)
        r = self.bfs_cache.get(src)
        if r is not None:
            return r
        dist = {src: 0}
        frontier = [src]
        while frontier:
            nxt = []
            for a in frontier:
                da = dist[a] + 1
                for n in self.neighbors(a):
                    if n not in dist:
                        dist[n] = da
                        nxt.append(n)
            frontier = nxt
        self.bfs_cache[src] = dist
        return dist

    def zdist(self, q, ctr, r):
        """Path steps from q to the nearest tile within Chebyshev r of ctr (0 inside)."""
        key = ('z', tuple(ctr), r)
        d = self.bfs_cache.get(key)
        if d is None:
            src = [(x, y) for x in range(self.W) for y in range(self.H) if not self.wall(x, y) and cheb((x, y), ctr) <= r]
            d = {a: 0 for a in src}
            fr = src
            while fr:
                nx = []
                for a in fr:
                    for n in self.neighbors(a):
                        if n not in d:
                            d[n] = d[a] + 1
                            nx.append(n)
                fr = nx
            self.bfs_cache[key] = d
        return d.get(tuple(q), 99)

    def pdist(self, a, b):
        return self.bfs(b).get(tuple(a), 99)


def shot_cover(geo, origin, target, ticks=4):
    """{tile: (first_tick, last_tick)} a direct shot from origin aimed at target covers (relative ticks)."""
    path, _ = geo.trace(tuple(origin), tuple(target), 2.0 * ticks + 2)
    cover = {}
    for k, (tile, s_in) in enumerate(path):
        if k == 0:
            continue
        s_out = path[k + 1][1] if k + 1 < len(path) else s_in + 1.0
        t0 = int(s_in // 2)
        t1 = max(t0, int(-(-s_out // 2)) - 1)
        if t0 >= ticks:
            break
        cover[tile] = (t0, min(t1, ticks - 1))
    return cover


# ----------------------------------------------------------------------------------------------- tracking
def track(obs, match):
    rules = match['rules']
    t = obs['tick']
    me = obs['self']['id']
    E = match.get('E')
    if E is None:
        E = match['E'] = dict(pos=None, seen=None, prev_pos=None, prev_seen=None, hp=rules['stats']['max_hp'],
                              move_ready=0, ready={'ranged': 0, 'frostburst': 0, 'repulsor': 0}, dash_ready=0,
                              opp=0, moved=0, prev_slow=0, state='idle', state_left=0, buffs={}, fired=0, fired_opp=0)
    cd = {k: v['cooldown'] for k, v in rules['attacks'].items()}
    pushed = False
    for ev in obs.get('events') or []:
        k = ev.get('kind')
        who = ev.get('fighter', ev.get('owner', ev.get('attacker')))
        if k == 'attack' and who is not None and who != me and ev.get('attack') in cd:
            E['ready'][ev['attack']] = t - 1 + cd[ev['attack']]
            if ev['attack'] == 'ranged':
                E['fired'] += 1
        elif k in ('projectile_spawn', 'area_spawn') and who is not None and who != me and ev.get('attack') in cd:
            E['ready'][ev['attack']] = max(E['ready'][ev['attack']], t - 1 + cd[ev['attack']])
        elif k == 'repulse' and who == me:
            pushed = True
        elif k in ('knockback', 'push', 'slam', 'collision'):
            pushed = True
    if obs['enemies']:
        en = obs['enemies'][0]
        pos = tuple(en['pos'])
        if E['seen'] == t - 1 and E['pos'] is not None:
            d = cheb(pos, E['pos'])
            could = E['move_ready'] <= t - 1 and E['state'] == 'idle'
            if d == 1 and not pushed:
                E['move_ready'] = t - 1 + 2 + (2 if E['prev_slow'] > 0 else 0)
                if could:
                    E['opp'] += 1; E['moved'] += 1
            elif d == 0 and could:
                E['opp'] += 1
        E['prev_pos'], E['prev_seen'] = E['pos'], E['seen']
        E['pos'], E['seen'] = pos, t
        E['hp'] = en['hp']
        E['dash_ready'] = t + en['dash_cooldown']
        E['prev_slow'] = en['slow_ticks_left']
        E['state'] = en['state']
        E['state_left'] = en['state_ticks_left'] if en['state'] != 'idle' else 0
        E['buffs'] = en.get('buffs') or {}
        E['id'] = en['id']
    else:
        for ev in obs.get('events') or []:
            if ev.get('kind') == 'projectile_spawn' and ev.get('owner') not in (None, me) and ev.get('pos'):
                E['pos'] = tuple(ev['pos']); E['seen'] = t - 1
    return E


def track_pads(obs, match, E):
    t = obs['tick']
    rules = match['rules']
    pads = match.get('pads')
    if pads is None:
        fs = rules.get('pickups', {}).get('first_spawn', 20)
        pads = match['pads'] = {p['id']: (tuple(p['pos']), p['kind'], fs) for p in (match.get('hello') or {}).get('pickups') or []}
    for pk in obs['pickups']:
        if pk['id'] in pads:
            pos, kind, _ = pads[pk['id']]
            pads[pk['id']] = (pos, kind, t + pk['ready_in'])
    seen = {pk['id'] for pk in obs['pickups']}
    if obs['enemies'] and E['pos'] is not None:
        for pid, (pos, kind, ready) in pads.items():
            if pid not in seen and pos == E['pos'] and ready <= t:
                pads[pid] = (pos, kind, t + rules['pickups'].get(kind, {}).get('respawn', 120))


# ----------------------------------------------------------------------------------------------- the turn
def decide(obs, match):
    me = obs['self']
    # track every tick, also while stunned or recovering: those ticks carry the events that put us there
    E = track(obs, match)
    track_pads(obs, match, E)
    if me['state'] != 'idle':
        return {}
    hello = match.get('hello') or {}
    key = hello.get('map_name', 'x') + str(len(hello.get('map') or []))
    geo = _GEO.get(key)
    if geo is None:
        geo = _GEO[key] = Geo(hello['map'])
    try:
        return think(obs, match, geo, E)
    except Exception:
        return fallback(obs)


def fallback(obs):
    t = obs['tick']
    bad = {tuple(d['tile']) for d in obs['danger'] if d['tick'] - t <= 1}
    if tuple(obs['self']['pos']) in bad:
        for m in obs['moves']:
            if tuple(m['tile']) not in bad:
                return {'move': m['dir']}
    return {}


def think(obs, match, geo, E):
    rules = match['rules']
    t = obs['tick']
    me = obs['self']
    p = tuple(me['pos'])
    cds = me['cooldowns']
    A = rules['attacks']
    vis = bool(obs['enemies'])
    en = obs['enemies'][0] if vis else None
    e = E['pos']
    epow = 1.5 if (en and en.get('buffs', {}).get('power')) else 1.0
    mypow = 1.5 if me['buffs'].get('power') else 1.0
    zone = obs['zone']
    ctr = tuple(zone['center'])

    # ---- danger: tile -> [(rel_tick, dmg)]
    danger = {}
    for d in obs['danger']:
        danger.setdefault(tuple(d['tile']), []).append((d['tick'] - t, d['damage'] * epow))
    my_areas_slow = me['slow_ticks_left'] > 0
    enemy_areas = [a for a in obs['areas'] if a['owner'] != me['id']]
    area_tiles = {}
    for a in enemy_areas:
        for tile in a['tiles']:
            area_tiles[tuple(tile)] = min(area_tiles.get(tuple(tile), INF), a['ticks_left'] - 1)

    # ---- enemy capabilities (relative ticks)
    def e_ready(name):
        return E['ready'][name] - t
    e_state = E['state_left'] if vis else 0
    e_move_rel = max(E['move_ready'] - t, e_state)
    e_dash_rel = max(E['dash_ready'] - t, e_state)
    p_move = (E['moved'] + 1.0) / (E['opp'] + 2.0)
    stale = (t - E['seen']) if E['seen'] is not None else 99

    candidates = [(None, None, p)]
    for m in obs['moves']:
        candidates.append(('move', m['dir'], tuple(m['tile'])))
    for d in obs['dashes']:
        candidates.append(('dash', d['dir'], tuple(d['tile'])))

    move_cd_after_step = rules['stats']['move_cooldown'] + (A['frostburst']['slow'] if my_areas_slow else 0)
    dash_ready_now = cds['dash'] == 0
    hp, ehp = me['hp'], E['hp']
    lead = hp - ehp

    best = None
    for kind, dr, q in candidates:
        # when can I next step after this action (relative ticks)
        if kind == 'move':
            free = move_cd_after_step
        elif kind == 'dash':
            free = max(cds['move'], 2)
        else:
            free = max(cds['move'], 1)
        dash_after = (A and rules['dash']['cooldown']) if kind == 'dash' else cds['dash']
        score = 0.0
        # -- certain danger (projectiles / areas in the world): best escape plan from q
        taken = 0.0
        if danger:
            taken += danger_plan(geo, danger, area_tiles, q, kind, free, dash_after, en_tile=e if vis else None)
        if q in area_tiles:
            score -= 1.0 * exit_steps(geo, q, area_tiles)
        # -- the enemy's possible attacks
        if e is not None and stale <= 6:
            dq = cheb(e, q)
            sight = geo.los(e, q)
            # ranged: instant at <=2, or the tick after when I am stuck
            r_rel = e_ready('ranged')
            exp_r = 0.0
            if sight or dq <= 2:
                if r_rel <= 0 and dq <= 2 and sight:
                    # it fires at where I stand now (most bots): do I leave the line?
                    cov = shot_cover(geo, e, p, 1)
                    on_line = q in cov or q == p
                    exp_r = max(exp_r, (0.8 if on_line else 0.12) * 12 * epow)
                if free >= 2 and r_rel <= 1 and sight:
                    reach = 2 + (1 if e_move_rel <= 1 else 0)
                    if dq <= 2:
                        exp_r = max(exp_r, 0.85 * 12 * epow)
                    elif dq <= reach:
                        exp_r = max(exp_r, 0.4 * 12 * epow)
                if free >= 3 and r_rel <= 2 and sight and dq <= 4:
                    exp_r = max(exp_r, 0.7 * 12 * epow)
                if r_rel <= 0 and 3 <= dq <= 4 and sight and kind != 'dash':
                    cov = shot_cover(geo, e, p, 2)
                    if q in cov and free >= 2:
                        exp_r = max(exp_r, 0.6 * 12 * epow)
            if exp_r > 0 and hp <= 12 * epow:
                exp_r *= DEATH_W   # that hit ends the match: dodge first, finish next tick
            taken += exp_r
            # repulsor
            rep_rel = e_ready('repulsor')
            if rep_rel <= 0 and dq <= 1 + (1 if e_move_rel <= 0 else 0):
                if dq <= 1:
                    srcs, pr = [e], 0.7
                else:
                    srcs = [n for n in geo.neighbors(e) if cheb(n, q) == 1]
                    pr = 0.35
                if srcs:
                    slams = sum(1 for s_ in srcs if slam_after(geo, s_, q)) / float(len(srcs))
                    dmg = 5 * epow + slams * (10 * epow + SLAM_FOLLOW)
                    taken += pr * dmg
            elif rep_rel <= 2 and dq <= 2 and free >= 2:
                # stuck next tick within its reach while the repulsor comes back
                srcs = [n for n in geo.neighbors(e) + [e] if cheb(n, q) == 1]
                if srcs and any(slam_after(geo, s_, q) for s_ in srcs):
                    taken += 0.25 * (10 * epow + SLAM_FOLLOW)
            # frostburst on me
            if e_ready('frostburst') <= 0 and dq <= 7 and sight:
                if dash_after > 4:
                    taken += 3.0
                else:
                    taken += 1.0
            # wall-slam exposure (walls right behind me relative to the enemy)
            if dq <= 2 and e_ready('repulsor') <= 2 and slam_after(geo, e, q):
                score -= 2.0
        score -= taken * (1.3 if lead < 0 else 1.0) * (1.0 + LOWHP_W * max(0.0, (40.0 - hp) / 40.0))

        # -- my attack from q
        att, val = best_attack(obs, match, geo, E, q, kind, cds, mypow, e_move_rel, e_dash_rel, p_move, stale)
        score += val

        # -- position
        score += position_value(obs, match, geo, E, q, kind, free, cds, lead, e_ready, stale)
        if kind == 'dash':
            score -= DASH_COST
        if best is None or score > best[0]:
            best = (score, kind, dr, att)

    _, kind, dr, att = best
    turn = {}
    if kind == 'move':
        turn['move'] = dr
    elif kind == 'dash':
        turn['dash'] = dr
    if att:
        turn['attack'] = att
    return turn


def danger_plan(geo, danger, area_tiles, q, kind, free, dash_after, en_tile=None, H=8):
    """Least certain damage over the next H ticks starting on q after this tick's action: I can step whenever my
    move is ready (a step from inside an enemy area costs 4 ticks), or dash once if it is ready."""
    memo = {}
    horizon = min(H, 1 + max(rt for v in danger.values() for rt, _ in v))

    def here(tile, r):
        return sum(d for rt, d in danger.get(tile, ()) if rt == r)

    def go(tile, r, ready, dash_r):
        if r >= horizon:
            return 0.0
        k = (tile, r, ready, dash_r)
        v = memo.get(k)
        if v is not None:
            return v
        # stay
        best = here(tile, r) + go(tile, r + 1, max(ready, r + 1), dash_r)
        if ready <= r and best > 0:
            cd = 4 if (tile in area_tiles and area_tiles[tile] >= r) else 2
            for n in geo.neighbors(tile):
                if n == en_tile:
                    continue
                c = here(n, r)
                if c >= best:
                    continue
                c += go(n, r + 1, r + cd, dash_r)
                if c < best:
                    best = c
        if dash_r <= r and best > 0:
            for d in DVEC:
                x, y = tile
                for _ in range(3):
                    if geo.wall(x + d[0], y + d[1]):
                        break
                    x += d[0]; y += d[1]
                if (x, y) == tile:
                    continue
                # dash tick invulnerable, then 1 tick recovering on the landing
                c = 3.0 + here((x, y), r + 1) + go((x, y), r + 2, max(ready, r + 2), INF)
                if c < best:
                    best = c
        memo[k] = best
        return best

    first = 0.0 if kind == 'dash' else here(q, 0)
    r1 = 2 if kind == 'dash' else 1
    if kind == 'dash':
        first += here(q, 1)
    return first + go(q, r1, max(free, r1), dash_after if kind != 'dash' else INF)


def exit_steps(geo, q, area_tiles):
    if q not in area_tiles:
        return 0
    seen = {q: 0}
    fr = [q]
    while fr:
        nx = []
        for a in fr:
            for n in geo.neighbors(a):
                if n in seen:
                    continue
                seen[n] = seen[a] + 1
                if n not in area_tiles:
                    return seen[n]
                nx.append(n)
        fr = nx
    return 3


def push_land(geo, src, q):
    dx = (q[0] > src[0]) - (q[0] < src[0])
    dy = (q[1] > src[1]) - (q[1] < src[1])
    x, y = q
    for _ in range(3):
        if not geo.can_step((x, y), (dx, dy)):
            break
        x += dx; y += dy
    return (x, y)


def slam_after(geo, src, q):
    """Would a repulsor from src push q into a wall within 3 tiles?"""
    dx = (q[0] > src[0]) - (q[0] < src[0])
    dy = (q[1] > src[1]) - (q[1] < src[1])
    if cheb(src, q) != 1:
        return False
    x, y = q
    for _ in range(3):
        if not geo.can_step((x, y), (dx, dy)):
            return True
        x += dx; y += dy
    return False


def enemy_outcomes(geo, e, can_move_now, p_move, me_tile):
    """[(tile, prob)] for where the enemy ends this tick."""
    if not can_move_now:
        return [(e, 1.0)]
    ns = [n for n in geo.neighbors(e) if n != me_tile]
    if not ns:
        return [(e, 1.0)]
    pm = min(0.9, max(0.1, p_move))
    out = [(e, 1.0 - pm)]
    w = pm / len(ns)
    out += [(n, w) for n in ns]
    return out


def best_attack(obs, match, geo, E, q, kind, cds, mypow, e_move_rel, e_dash_rel, p_move, stale):
    t = obs['tick']
    rules = match['rules']
    A = rules['attacks']
    if not obs['enemies']:
        return None, 0.0
    en = obs['enemies'][0]
    e = tuple(en['pos'])
    if q == e:
        return None, 0.0
    best = (None, 0.0)
    dq = cheb(q, e)
    sight = geo.los(q, e)
    outs = enemy_outcomes(geo, e, e_move_rel <= 0, p_move, q)
    # ---------------- ranged
    if cds['ranged'] == 0:
        dmg = A['ranged']['damage'] * mypow
        targets = {e}
        if e_move_rel <= 0 or dq >= 3:
            for n in geo.neighbors(e):
                targets.add(n)
        for tg in targets:
            if tg == q:
                continue
            cov = shot_cover(geo, q, tg, 5)
            ph = 0.0
            for tile, pr in outs:
                c = cov.get(tile)
                if c is None:
                    continue
                t0 = c[0]
                # it must stay there until the shot arrives: frozen, or not choosing to dodge
                if tile == e and t0 > 0 and e_move_rel <= 0:
                    # it stood still now; it can step out at t0 if it sees the shot
                    ok = 0.25
                elif t0 >= 1:
                    # after its step this tick (or while frozen) it can move again at e_move_rel or 2
                    nxt = max(e_move_rel, 2) if tile != e else max(e_move_rel, 1)
                    ok = 1.0 if nxt > t0 else 0.25
                else:
                    ok = 1.0
                if e_dash_rel <= t0 and ok > 0.5 and t0 >= 0 and e_move_rel > 0:
                    ok *= 0.6
                ph += pr * ok
            v = ph * dmg
            if en['hp'] <= dmg:
                v += KILL_BONUS * ph
            # holding fire keeps the threat; a low-odds shot is worth little
            v -= FIRE_COST
            if v > best[1]:
                best = ({'name': 'ranged', 'target': list(tg)}, v)
    # ---------------- repulsor
    my_area = set()
    for a in obs['areas']:
        if a['owner'] == obs['self']['id']:
            my_area.update(tuple(x) for x in a['tiles'])
    if cds['repulsor'] == 0:
        v = 0.0
        for tile, pr in outs:
            if cheb(q, tile) == 1:
                d = A['repulsor']['damage'] * mypow
                if slam_after(geo, q, tile):
                    d += rules['knockback']['wall_slam_damage'] * mypow + 8
                else:
                    d += 2.0  # distance reset
                land = push_land(geo, q, tile)
                if my_area and tile in my_area and land not in my_area:
                    d -= AREA_SAVE   # the shove would save it from my blast
                elif my_area and land in my_area and tile not in my_area:
                    d += 4.0
                z = obs['zone']
                if cheb(land, z['center']) > z['radius'] >= cheb(tile, z['center']):
                    d += ZONE_SHOVE
                v += pr * d
        v -= REP_COST
        if v > best[1]:
            best = ({'name': 'repulsor'}, v)
    # ---------------- frostburst
    if cds['frostburst'] == 0 and kind != 'dash' and dq <= A['frostburst']['range'] + 1:
        fuse = A['frostburst']['fuse']
        for c in [e] + geo.neighbors(e):
            if cheb(q, c) > A['frostburst']['range'] or geo.wall(*c) or not geo.los(q, c) or c == q:
                continue
            tiles = {(c[0] + dx, c[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                     if not geo.wall(c[0] + dx, c[1] + dy) and geo.los(c, (c[0] + dx, c[1] + dy))}
            if q in tiles and False:
                pass
            v = 0.0
            for tile, pr in outs:
                if tile not in tiles:
                    continue
                n = exit_steps(geo, tile, {x: 0 for x in tiles})
                first = max(e_move_rel, 2 if tile != e else 1)
                last = first + 4 * (n - 1)
                boom = fuse - 1
                if e_dash_rel <= boom:
                    v += pr * 3.0   # it dashes out: it spends its dash
                elif last > boom:
                    v += pr * A['frostburst']['damage'] * mypow
                else:
                    v += pr * 5.0   # walks out slowed: frozen windows for my shots
            v -= FROST_COST
            if v > best[1]:
                best = ({'name': 'frostburst', 'target': list(c)}, v)
    return best


def patrol_goal(obs):
    cx, cy = obs['zone']['center']
    r = min(3, max(1, obs['zone']['radius'] // 3))
    corners = [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)]
    return corners[(obs['tick'] // 25) % 4]


def position_value(obs, match, geo, E, q, kind, free, cds, lead, e_ready, stale):
    t = obs['tick']
    me = obs['self']
    zone = obs['zone']
    ctr = tuple(zone['center'])
    v = 0.0
    dz = cheb(q, ctr)
    pz = geo.pdist(q, ctr)
    if dz > zone['radius']:
        v -= ZONE_BASE + ZONE_STEP * geo.zdist(q, ctr, zone['radius'])
    if zone['shrinks_in'] is not None and dz > zone['next_radius']:
        need = geo.zdist(q, ctr, zone['next_radius'])
        slack = zone['shrinks_in'] - 2 * need
        v -= (ZONE_BASE * 0.5 + ZONE_STEP * need) if slack < 4 else 2 + need
    # pull to centre late
    v -= 0.15 * pz * (1 if t > 200 else 0.3)
    if dz > zone['radius']:
        v -= 2.0 * pz
    e = E['pos']
    hp = me['hp']
    # pickups (remembered pads, see track_pads)
    pads = match.get('pads') or {}
    ehp = E['hp']
    for pid, (pos, kind_, ready) in pads.items():
        if cheb(pos, ctr) > (zone['next_radius'] if zone['shrinks_in'] is not None else zone['radius']):
            continue
        dmine = geo.pdist(q, pos)
        if ready - t > 2 * dmine + 3:
            continue
        dfoe = geo.pdist(e, pos) if e is not None and stale < 10 else 99
        if kind_ == 'health':
            missing = me['max_hp'] - hp
            emiss = me['max_hp'] - ehp
            val = 0.0
            if missing >= 10:
                val = min(32, missing) * HEALTH_W
            if emiss >= 16 and dfoe < 12:
                val += min(32, emiss) * DENY_W
            if val <= 0:
                continue
        else:
            val = POWER_V
        if dmine <= dfoe or dmine <= 1:
            v += val / (1.0 + PK_DECAY * dmine)
    if e is None or stale > 40:
        # search: patrol the centre
        v -= 0.4 * geo.pdist(q, patrol_goal(obs))
        return v
    d = cheb(q, e)
    ready_mine = cds['ranged']
    r_enemy = e_ready('ranged')
    # range preference
    if stale > 6:
        v -= 0.2 * geo.pdist(q, e)
        return v
    want = WANT_BASE
    if ready_mine <= 1 and r_enemy >= 3:
        want = WANT_CLOSE
    elif r_enemy <= 1 and ready_mine >= 2:
        want = 5
    if lead > 15 and t > 350:
        want += 1
    epw = (E.get('buffs') or {}).get('power', 0) > 0 and stale <= 2
    mpw = me['buffs'].get('power', 0) > 0
    if epw and not mpw:
        want += POW_RUN
    elif mpw and not epw:
        want = max(2, want - 1)
    v -= 0.6 * abs(d - want)
    sight = geo.los(q, e)
    if epw and not mpw and not sight:
        v += POW_HIDE
    if r_enemy <= 1 and ready_mine >= 2 and not sight:
        v += 1.0
    # don't get stuck in corners / against walls
    nfree = len(geo.neighbors(q))
    v -= 0.3 * (8 - nfree)
    return v
