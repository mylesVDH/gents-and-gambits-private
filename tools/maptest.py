"""The big-map floors: tile map, generator, enemies in their rooms, gates, keys and the exit.
Run: python tools/maptest.py  (prints ALL OK or FAILURES)."""
import os
import random
import sys
import time
import traceback

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pygame  # noqa: E402

pygame.init()
V = pygame.math.Vector2
CHECKS = []


def check(fn):
    CHECKS.append(fn)
    return fn


# ============================================================================ Task 1: tile map core
def _tm(w, h, fill=None):
    from game import tilemap as T
    m = T.TileMap(w, h)
    for ty in range(h):
        for tx in range(w):
            m.set(tx, ty, T.FLOOR if fill is None else fill)
    return m


@check
def solids_near_merges():
    from game import tilemap as T
    m = _tm(10, 10)
    for tx in range(2, 8):
        m.set(tx, 3, T.WALL)
    got = m.solids_near(pygame.Rect(0, 0, 400, 400))
    return got == [pygame.Rect(80, 120, 240, 40)], got


@check
def pit_walker_only():
    from game import tilemap as T
    m = _tm(6, 6)
    m.set(2, 2, T.PIT)
    r = pygame.Rect(0, 0, 240, 240)
    pr = pygame.Rect(80, 80, 40, 40)
    return pr in m.solids_near(r, True) and pr not in m.solids_near(r, False), None


@check
def line_clear_blocks():
    from game import tilemap as T
    m = _tm(12, 5)
    a, b = V(20, 100), V(460, 100)
    ok1 = m.line_clear(a, b)
    m.set(6, 2, T.PIT)
    ok2 = m.line_clear(a, b)
    m.set(4, 2, T.WALL)
    ok3 = not m.line_clear(a, b)
    return ok1 and ok2 and ok3, (ok1, ok2, ok3)


@check
def rle_roundtrip():
    from game import tilemap as T
    rng = random.Random(3)
    m = T.TileMap(50, 40)
    for ty in range(40):
        for tx in range(50):
            m.set(tx, ty, rng.choice([T.VOID, T.FLOOR, T.FLOOR, T.WALL, T.PIT, T.GATE, T.STAIRS]))
    s = m.encode()
    m2 = T.TileMap.decode(50, 40, s)
    return bytes(m.grid) == bytes(m2.grid), len(s)


@check
def flow_goes_around():
    from game import tilemap as T
    # goal above a horizontal wall that is open on the left only: from below, go left first
    m = _tm(20, 12)
    for tx in range(4, 20):
        m.set(tx, 5, T.WALL)
    goal = V(12 * 40 + 20, 2 * 40 + 20)
    f = m.flow([goal], m.rect)
    d = f.dir(V(12 * 40 + 20, 8 * 40 + 20))
    return d is not None and d.x < -0.3, d


@check
def free_point_never_solid():
    from game import tilemap as T
    m = _tm(20, 20)
    for ty in range(20):
        for tx in range(10):
            m.set(tx, ty, T.WALL)
    rng = random.Random(5)
    bad = 0
    for _ in range(500):
        p = m.free_point(m.rect, 20, rng=rng)
        if m.solid_tile(m.kind_at(p)):
            bad += 1
    return bad == 0, bad


# ============================================================================ Task 2: generator
GATED = ("boss", "pylon", "exit", "challenge", "shrine", "treasure")


def _reach(m, start, gates_open):
    """Tiles reachable from start (px) walking; gates count as open when gates_open."""
    from game import tilemap as T
    from collections import deque
    sx, sy = int(start[0]) // T.TILE, int(start[1]) // T.TILE
    seen = bytearray(m.w * m.h)
    q = deque([(sx, sy)])
    seen[sy * m.w + sx] = 1
    while q:
        x, y = q.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < m.w and 0 <= ny < m.h and not seen[ny * m.w + nx]:
                k = m.grid[ny * m.w + nx]
                if k in (T.FLOOR, T.STAIRS, getattr(T, "BRIDGE", -1)) or (gates_open and k == T.GATE):
                    seen[ny * m.w + nx] = 1
                    q.append((nx, ny))
    return seen


def _gen(fi, loop=0, players=1, seed="t"):
    from game import content as C, mapgen as G
    return G.generate_level(fi, C.FLOORS[fi], loop, players, random.Random(seed))


def _floor_problems(m, fi, loop, players):
    from game import content as C, mapgen as G, tilemap as T
    bad = []
    start = m.zones[0]
    if start.kind != "start":
        bad.append("zones[0] is not the start")
    reach = _reach(m, m.spawn_point, True)
    secret = {z.id for z in m.zones if z.kind == "secret"}  # behind a cracked wall: maptest checks it on its own
    secret |= {z.id for z in m.zones if z.kind == "hall" and z.doors_to & secret}
    lost = sum(1 for i, k in enumerate(m.grid) if k in (T.FLOOR, T.STAIRS) and not reach[i] and m.zid[i] not in secret)
    if lost:
        bad.append(f"{lost} floor tiles unreachable")
    shut = _reach(m, m.spawn_point, False)
    ex = [z for z in m.zones if z.kind == "exit"]
    if len(ex) != 1:
        bad.append(f"{len(ex)} exits")
    elif any(shut[i] for i in range(m.w * m.h) if m.zid[i] == ex[0].id):
        bad.append("exit reachable with gates shut")
    bz = [z for z in m.zones if z.kind in ("boss", "pylon")]
    ids = [z.boss for z in bz if z.kind == "boss"]
    if len(bz) != 4 or len(set(ids)) != len(ids) or any(not z.boss for z in bz):
        bad.append(f"bosses {[(z.kind, z.boss) for z in bz]}")
    cnt = G.room_counts(C.FLOORS[fi], loop, players)
    kinds = [z.kind for z in m.zones]
    if kinds.count("combat") != cnt["combat"]:
        bad.append(f"combat {kinds.count('combat')} != {cnt['combat']}")
    if kinds.count("shop") != 3 or kinds.count("treasure") != 2:
        bad.append(f"shops {kinds.count('shop')} treasure {kinds.count('treasure')}")
    extras = sum(kinds.count(k) for k in ("shrine", "challenge", "sacrifice", "fountain", "armory"))
    if extras != 6:
        bad.append(f"extras {extras}")
    for z in m.zones:
        if z.kind in GATED:
            g = z.gates
            line = g and (len({x for x, _ in g}) == 1 or len({y for _, y in g}) == 1)
            if not line:
                bad.append(f"{z.kind} gate {g}")
                continue
            gx, gy = g[len(g) // 2]
            room = sum(1 for yy in range(gy - 3, gy + 4) for xx in range(gx - 3, gx + 4)
                       if m.walkable(xx, yy) and m.zid[yy * m.w + xx] != z.id)
            if room < 5:
                bad.append(f"{z.kind} gate has {room} tiles in front")
    for z in m.zones:
        if z.kind == "combat" and not z.reward:
            bad.append("combat zone without reward")
    return bad


@check
def floors_valid():
    bad = []
    for seed in range(30):
        for fi in range(6):
            players = 1 + seed % 4
            m = _gen(fi, 0, players, f"s{seed}")
            for b in _floor_problems(m, fi, 0, players):
                bad.append((seed, fi, players, b))
    return not bad, bad[:6]


@check
def big_floor_fast():
    t = time.perf_counter()
    _gen(5, 1, 4, "big")
    dt = time.perf_counter() - t
    return dt < 2.0, round(dt, 2)


@check
def looks_assigned():
    from game.floorart import looks
    from game import content as C, mapgen as G
    seen = {fi: set() for fi in range(6)}
    for fi in range(6):
        d = looks.LOOKS[fi]
        for seed in range(10):
            for loop in (0, 1):
                ms = [_gen(fi, loop, 1, f"l{seed}")]
                if fi == 4:
                    ms.append(G.generate_level(fi, C.FLOORS[fi], loop, 1, random.Random(f"l{seed}"), test_boss="celestial"))
                for m in ms:
                    for z in m.zones:
                        if z.look not in looks.all_looks(fi):
                            return False, (fi, z.kind, z.look)
                        if z.kind == "hall" and z.look != d["hall"]:
                            return False, (fi, "hall", z.look)
                        if z.kind == "secret" and z.look != d["secret"]:
                            return False, (fi, "secret", z.look)
                        if z.kind == "pylon" and z.look != d["pylon"]:
                            return False, (fi, "pylon", z.look)
                        if z.kind == "boss":
                            want = "final" if z.boss == "celestial" else d["boss"]
                            if z.look != want:
                                return False, (fi, "boss", z.boss, z.look)
                        if z.kind == "combat" and z.style == "outdoor" and z.look != d["outdoor"]:
                            return False, (fi, "outdoor", z.look)
                        if z.kind == "combat" and z.style != "outdoor":
                            seen[fi].add(z.look)
    for fi in range(6):
        if len(seen[fi]) < 2:
            return False, (fi, seen[fi])
    return True, None


@check
def looks_sync():
    from game.tilemap import Zone
    m = _gen(2, 0, 1, "sync")
    for z in m.zones:
        if Zone.from_row(z.row()).look != z.look:
            return False, z.id
    old = m.zones[0].row()[:13]
    return len(old) == 13 and Zone.from_row(old).look == "plain", None


@check
def seed_is_deterministic():
    a, b = _gen(3, 0, 2, "x:0:3"), _gen(3, 0, 2, "x:0:3")
    return a.encode() == b.encode() and a.zone_rows() == b.zone_rows(), None


@check
def floor_bosses_rules():
    from game import content as C, mapgen as G
    rng = random.Random(9)
    ok = True
    for _ in range(40):
        f0 = G.floor_bosses(0, rng)
        f2 = G.floor_bosses(2, rng)
        f4 = G.floor_bosses(4, rng)
        f3 = G.floor_bosses(3, rng)
        ok &= len(f0) == 4 and {"marcel", "mario"} <= set(f0) and len(set(f0)) == 4
        ok &= set(f2) == set(C.FLOORS[2]["bosses"])  # Streur: its own four (Thierry Blossom took the guest slot)
        ok &= f4 == ["pylon", "pylon", "pylon", "celestial"]
        ok &= "golden" in f3 and len(set(f3)) == 4
        ok &= all(len(set(G.floor_bosses(i, rng))) == 4 for i in (1, 5))
    return ok, None


# ============================================================================ Task 3: the run on the map
_APP = None


def app():
    global _APP
    if _APP is None:
        import autoplay as A
        _APP = A.fresh_app("maptest")
    return _APP


def new_run(opts=None, players=1):
    from game.run import Run
    from game.session import Session
    from game import content as C
    s = Session.solo(app())
    roster = s.roster()
    for i in range(1, players):
        roster.append(dict(pid=i, name=f"Bot{i}", char=C.CHARACTERS[i % 9]["id"], upgrades={}))
    o = {"god": True}
    o.update(opts or {})
    return Run(app(), roster, 1, o, 0)


def tick(run, frames, inputs=None):
    for _ in range(frames):
        run.update(1 / 60, inputs or {})


@check
def solo_walks_floor():
    from game import tilemap as T
    from game.settings import ROOM
    run = new_run()
    me = run.player
    bad = 0
    for _ in range(120):
        run.update(1 / 60, {0: dict(move=(1, 0), aim=(0, 0), fire=False, pressed=())})
        if run.level.solid_tile(run.level.kind_at(me.pos)):
            bad += 1
    for _ in range(240):
        run.update(1 / 60, {0: dict(move=(0, -1), aim=(0, 0), fire=False, pressed=())})
        if run.level.solid_tile(run.level.kind_at(me.pos)):
            bad += 1
    ok = bad == 0 and run.room.kind == "map" and ROOM == run.level.rect and run.stage() == 0
    run.bosses_beaten = 1
    ok = ok and run.stage() == 1
    return ok, (bad, run.room.kind, ROOM, run.level.rect)


# ============================================================================ Task 4: enemies in their rooms
IDLE = {0: dict(move=(0, 0), aim=(0, 0), fire=False, pressed=())}


def _zone_enemies(run, z):
    return [e for e in run.enemies if not e.dead and getattr(e, "nest", None) is z]


def _spot_near(lv, center, lo, hi, cond=lambda p: True):
    for rad in range(int(lo), int(hi), 20):
        for k in range(36):
            p = V(center) + V(rad, 0).rotate(k * 10)
            if lv.spot_free(p, 30) and cond(p):
                return p
    return None


def _combat(run):
    return [z for z in run.level.zones if z.kind == "combat"]


@check
def rooms_filled():
    run = new_run()
    lv = run.level
    bad = []
    nominal = (5 + run.floor_idx * 3 + run.coef * 2.6) * 0.85 * run.harder("budget") * run.coop()["count"]
    for z in _combat(run):
        es = _zone_enemies(run, z)
        top = max((e.cost for e in es), default=99)
        if sum(e.cost for e in es) < nominal - top:  # at least one wave's budget, give or take the last pick
            bad.append((z.id, "thin", len(es)))
        for e in es:
            if not z.rect.collidepoint(e.pos) or lv.solid_tile(lv.kind_at(e.pos)):
                bad.append((z.id, "outside", e.eid))
    return not bad and _combat(run), bad[:5]


@check
def patrol_stays_home():
    run = new_run()
    lv, me = run.level, run.player
    for z in _combat(run):
        es = _zone_enemies(run, z)
        p = _spot_near(lv, z.center, 600, 2000,
                       lambda q: not z.rect.inflate(1120, 1120).collidepoint(q) and
                       all(q.distance_to(e.pos) > 600 for e in run.enemies if not e.dead))
        if p is None or not es:
            continue
        me.pos = V(p)
        moved = False
        start = [V(e.pos) for e in es]
        for _ in range(1200):
            run.update(1 / 60, IDLE)
            me.pos = V(p)
            for e in es:
                if e.dead or not z.rect.inflate(80, 80).collidepoint(e.pos):
                    return False, ("left home", e.eid, e.pos, z.rect)
        moved = any(e.pos.distance_to(s) > 30 for e, s in zip(es, start))
        ok = moved and all(e.mode == "patrol" for e in es)
        return ok, ([e.mode for e in es], moved)
    return False, "no zone to test"


@check
def detect_needs_sight():
    run = new_run()
    lv, me = run.level, run.player
    for z in _combat(run):
        for e in _zone_enemies(run, z):
            hid = _spot_near(lv, e.pos, 220, 340, lambda q: not lv.line_clear(e.pos, q))
            seen = _spot_near(lv, e.pos, 220, 340, lambda q: lv.line_clear(e.pos, q))
            if hid is None or seen is None:
                continue
            for o in run.enemies:
                if o is not e:
                    o.dead = True
            e.patrol_pause = 99
            me.pos = V(hid)
            for _ in range(10):
                run.update(1 / 60, IDLE)
                me.pos = V(hid)
            m1 = e.mode
            me.pos = V(seen)
            for _ in range(10):
                run.update(1 / 60, IDLE)
                me.pos = V(seen)
            return m1 == "patrol" and e.mode == "alert", (m1, e.mode)
    return False, "no enemy with a wall next to it"


@check
def room_alerts_together():
    run = new_run()
    for z in _combat(run):
        es = _zone_enemies(run, z)
        if len(es) < 2:
            continue
        run.player.pos = V(run.level.free_point(z.rect, 30))  # everyone near is awake
        run.update(1 / 60, IDLE)
        es[0].alert(run)
        return all(e.mode == "alert" for e in es), [e.mode for e in es]
    return False, "no zone"


@check
def leash_goes_home():
    from game.enemies import LEASH
    run = new_run()
    lv, me = run.level, run.player
    open_zones = [z for z in lv.zones if z.kind in ("combat", "start", "shop", "hall", "sacrifice", "fountain", "armory")]
    for z in _combat(run):
        es = _zone_enemies(run, z)
        if not es:
            continue
        far = None
        for o in open_zones:
            if o is z:
                continue
            p = lv.free_point(o.rect, 30, rng=random.Random(o.id))
            gap = max(z.rect.left - p.x, p.x - z.rect.right, z.rect.top - p.y, p.y - z.rect.bottom)
            if LEASH + 150 < gap < LEASH + 500 and not lv.line_clear(p, z.center):
                far = p
                break
        if far is None:
            continue
        e = es[0]
        for o in run.enemies:
            if o is not e:
                o.dead = True
        hp = e.hp
        e.pos = V(far)
        e.mode = "alert"
        me.pos = V(far) + V(0, 1)
        me.pos = V(lv.free_point(pygame.Rect(int(far.x) - 100, int(far.y) - 100, 200, 200), 25))
        for f in range(1800):
            run.update(1 / 60, IDLE)
            if e.mode == "patrol" and z.rect.collidepoint(e.pos):
                return e.hp == hp, ("home after", f, "frames")
        return False, (e.mode, e.pos, z.rect)
    return False, "no far spot"


@check
def walking_home_out_of_sight():
    """An enemy walking home that every player has left far behind is put back in its room (it used to freeze
    out in a hall, mid-way home, until someone came near)."""
    from game.enemies import AWAKE
    random.seed(3)
    run = new_run()
    lv, me = run.level, run.player
    for z in _combat(run):
        es = _zone_enemies(run, z)
        if not es:
            continue
        e = es[0]
        spot = None
        for o in lv.zones:
            if o is z or o.kind not in ("hall", "combat"):
                continue
            p = lv.free_point(o.rect, 30, rng=random.Random(o.id))
            if p.distance_to(me.pos) > AWAKE + 400 and not z.rect.collidepoint(p):
                spot = p
                break
        if spot is None:
            continue
        e.pos = V(spot)
        e.mode = "return"
        run.update(1 / 60, IDLE)
        return e.mode == "patrol" and z.rect.collidepoint(e.pos), (e.mode, e.pos, z.rect)
    return False, "no spot"


@check
def asleep_far():
    run = new_run()
    me = run.player
    far = [e for e in run.enemies if e.pos.distance_to(me.pos) > 3000]
    if not far:
        return False, "nothing far"
    start = [V(e.pos) for e in far]
    tick(run, 60, IDLE)
    return all(e.pos == s for e, s in zip(far, start)), None


@check
def boss_death_spares_rooms():
    """Beating a boss ends its fight (its adds die with it) but leaves the other rooms' enemies alone: the boss-death
    wipe was from the one-room-at-a-time days, and on the big maps it emptied every room on the floor, uncleared."""
    random.seed(5)
    run = new_run()
    lv = run.level
    bz = next(z for z in lv.zones if z.kind == "boss")
    others = [e for z in _combat(run) for e in _zone_enemies(run, z)]
    run.player.pos = V(bz.center)
    run.enter_arena(bz)
    bosses = [e for e in run.enemies if e.boss and not e.dead]  # a duo comes as two
    if not bosses:
        return False, "no boss"
    from game.enemies import Enemy
    add = Enemy(run, run.floor_def["enemies"][0], V(bz.center) + V(60, 0), None)
    run.enemies.append(add)
    for b in bosses:
        run.kill_enemy(b)
    alive = [e for e in others if not e.dead]
    return bool(others) and len(alive) == len(others) and add.dead, (len(alive), len(others), add.dead)


@check
def fight_counts_only_its_own():
    """A locked fight (challenge, pylon, boss adds) counts only its own enemies: the other rooms' sleepers kept a
    challenge from ever clearing (and its trickle from spawning), and the pylon's wipe emptied every room."""
    random.seed(1)
    run = new_run()
    lv = run.level
    z = next((z for z in lv.zones if z.kind == "challenge"), None)
    if z is None:
        return False, "no challenge room"
    others = [e for c in _combat(run) for e in _zone_enemies(run, c)]
    run.player.pos = V(z.center)
    run.enter_arena(z)
    run.room.trickle = 0  # nothing more to come: the room is won once its own enemies are gone
    run.room.waves_left = 0
    run.update(1 / 60, IDLE)
    cleared = z.cleared
    return cleared and all(not e.dead for e in others), (cleared, len(run.fight_enemies()) if hasattr(run, "fight_enemies") else "-")


@check
def carry_drops_on_floor():
    from game import tilemap as T
    from game.entities import Pedestal
    run = new_run()
    lv = run.level
    e = next(e for e in run.enemies if getattr(e, "nest", None) is not None)
    tx, ty = int(e.pos.x) // T.TILE, int(e.pos.y) // T.TILE
    lv.set(tx, ty, T.PIT)
    e.carry = ("weapon", "shotgun")
    run.kill_enemy(e)
    peds = [i for i in run.room.interactables if isinstance(i, Pedestal) and i.kind == "weapon"]
    ok = bool(peds) and all(not lv.solid_tile(lv.kind_at(p.pos)) and p.pos.distance_to(e.pos) < 200 for p in peds)
    return ok, [(p.pos, lv.kind_at(p.pos)) for p in peds]


@check
def shares_sum():
    run = new_run()
    for z in _combat(run):
        if z.reward != "gold":
            continue
        es = _zone_enemies(run, z)
        coins = sum(v for e in es for k, v in e.drop_share if k == "coin")
        return coins == (5 + run.floor_idx * 2) * 5, (coins, len(es))
    return True, "no gold room on this floor"


@check
def thermos_on_new_room():
    run = new_run()
    me = run.player
    run.give_item("thermos", me, quiet=True)
    lv = run.level
    room = next(z for z in lv.zones if z.kind == "combat" and not z.visited)
    hall = next(z for z in lv.zones if z.kind == "hall" and not z.visited)
    for o in run.enemies:
        o.dead = True
    me.hp = 10
    me.pos = V(lv.free_point(hall.rect, 15))
    run.update(1 / 60, IDLE)
    after_hall = me.hp
    me.pos = V(lv.free_point(room.rect, 30))
    run.update(1 / 60, IDLE)
    return after_hall == 10 and me.hp == 13, (after_hall, me.hp)


# ============================================================================ Task 5: gates, keys, the exit
def _outside_gate(z, k=120):
    from game import tilemap as T
    gx = sum(x for x, _ in z.gates) / len(z.gates) * T.TILE + T.TILE / 2
    gy = sum(y for _, y in z.gates) / len(z.gates) * T.TILE + T.TILE / 2
    g = V(gx, gy)
    d = g - z.center
    n = V(1 if d.x > 0 else -1, 0) if abs(d.x) / max(1, z.rect.w) > abs(d.y) / max(1, z.rect.h) else \
        V(0, 1 if d.y > 0 else -1)
    return g + n * k


def _hold(run, where, frames):
    for _ in range(frames):
        for p, w in where.items():
            p.pos = V(w)
            p.vel = V()
        run.update(1 / 60, {})


@check
def altar_waits_for_everyone():
    from game.entities import BossAltar
    from game.settings import ROOM
    run = new_run(players=3)
    lv = run.level
    for o in run.enemies:
        o.dead = True
    z = next(z for z in lv.zones if z.kind == "boss")
    altar = next((i for i in run.room.interactables if isinstance(i, BossAltar) and z.rect.collidepoint(i.pos)), None)
    if altar is None:
        return False, "no altar in the boss room"
    a, b, c = run.players
    near = altar.pos + V(0, 90)
    far = lv.free_point(lv.zones[0].rect, 30)
    s0 = z.gate_open  # boss rooms stand open: walk in freely
    _hold(run, {a: near, b: near + V(40, 0), c: far}, 5)
    altar.interact(run, a)
    _hold(run, {a: near, b: near + V(40, 0), c: far}, 5)
    s1 = (run.arena is None, any("(2/3)" in t[0] for t in a.toasts))
    _hold(run, {a: near, b: near + V(40, 0), c: near + V(-40, 0)}, 5)
    altar.interact(run, a)
    s2 = (run.arena is z, not z.gate_open, ROOM == z.rect, not altar.alive)
    ok = s0 and s1 == (True, True) and s2 == (True, True, True, True)
    return ok, (s0, s1, s2)


@check
def key_flow():
    from game import tilemap as T
    run = new_run(players=2)
    lv = run.level
    for o in run.enemies:
        o.dead = True
    bosses = [z for z in lv.zones if z.kind in ("boss", "pylon")]
    for z in bosses[:3]:
        run.boss_beaten(z, z.center)
    ex = next(z for z in lv.zones if z.kind == "exit")
    run.update(1 / 60, {})
    opened = ex.gate_open and all(lv.get(x, y) == T.FLOOR for x, y in ex.gates)
    for p in run.players:
        p.hp = p.max_hp * 0.5
    stairs = V(ex.rect.centerx, ex.rect.centery)
    _hold(run, {run.players[0]: stairs, run.players[1]: stairs + V(10, 0)}, 3)
    ok = opened and run.boss_keys == 0 and run.floor_idx == 1 and all(abs(p.hp - p.max_hp * 0.75) < 1 for p in run.players)
    return ok, (opened, run.boss_keys, run.floor_idx, [round(p.hp / p.max_hp, 2) for p in run.players])


@check
def boss_items_3rd_4th():
    from game.entities import Pedestal
    run = new_run(players=2)
    bosses = [z for z in run.level.zones if z.kind in ("boss", "pylon")]

    def items():
        return sum(1 for i in run.room.interactables if isinstance(i, Pedestal) and i.group == "boss")
    got = []
    for z in bosses:
        run.boss_beaten(z, z.center)
        got.append(items())
    return got == [0, 0, 2, 4] and run.boss_keys == 4, got


@check
def ballroom_exit_is_ali():
    run = new_run({"start_floor": 5})
    for o in run.enemies:
        o.dead = True
    run.boss_keys = 3
    run.update(1 / 60, {})
    ex = next(z for z in run.level.zones if z.kind == "exit")
    _hold(run, {run.player: V(ex.rect.center)}, 3)
    return type(run.final).__name__ == "AliEngine", type(run.final).__name__


@check
def void_pylons_give_keys():
    run = new_run({"start_floor": 4})
    pz = next(z for z in run.level.zones if z.kind == "pylon")
    for o in run.enemies:
        o.dead = True
    run.player.pos = V(pz.center)
    run.enter_arena(pz)
    run.update(1 / 60, {})
    run.pylon_awakened(run.pylon_event["pylon"])
    return run.boss_keys == 1 and run.arena is None and pz.gate_open, (run.boss_keys, run.arena, pz.gate_open)


# ============================================================================ user changes: sight and pathing
def _lone_enemy(run, eid, cond, lo=250, hi=520):
    """One alert room enemy of type eid at a spot near the player that passes cond(spot); the rest gone."""
    from game.enemies import Enemy
    lv, me = run.level, run.player
    for o in run.enemies:
        o.dead = True
    run.enemies = []
    p = _spot_near(lv, me.pos, lo, hi, cond)
    if p is None:
        return None
    e = Enemy(run, eid, p)
    e.nest, e.mode, e.woken, e.spawn_t, e.active = lv.zone_at(p), "alert", True, 0, True
    e.hp = e.max_hp = 10 ** 6
    run.enemies.append(e)
    return e


@check
def no_attacks_through_walls():
    run = new_run()
    lv, me = run.level, run.player
    e = None
    for z in [lv.zones[0]] + [z for z in lv.zones if z.kind == "combat"][:8]:  # a room with a wall to hide behind
        me.pos = V(lv.free_point(z.rect.inflate(-100, -100), 30))
        e = _lone_enemy(run, "nerd", lambda q: not lv.line_clear(q, me.pos) and lv.zone_at(q) is not lv.zone_at(me.pos),
                        200, 900)
        if e is not None:
            break
    if e is None:
        return False, "no spot behind a wall"
    bad = 0
    for _ in range(240):
        n0 = sum(1 for b in run.bullets if b.owner == "enemy") + len(run.hazards)
        hidden = not lv.line_clear(e.pos, me.pos)
        run.update(1 / 60, IDLE)
        n1 = sum(1 for b in run.bullets if b.owner == "enemy") + len(run.hazards)
        if hidden and n1 > n0:
            bad += 1
    return bad == 0, bad


def me_box(p, r=1600):
    return pygame.Rect(int(p.x) - r, int(p.y) - r, 2 * r, 2 * r)


@check
def chaser_paths_round_walls():
    run = new_run()
    lv, me = run.level, run.player
    e = None
    for z in [lv.zones[0]] + [z for z in lv.zones if z.kind == "combat"][:8]:  # a room with a wall to hide behind
        me.pos = V(lv.free_point(z.rect.inflate(-100, -100), 30))
        field = lv.flow([me.pos], me_box(me.pos))
        e = _lone_enemy(run, "default", lambda q: not lv.line_clear(q, me.pos, walker=True)
                        and 0 <= field.dist(q) <= 40, 200, 900)
        if e is not None:
            break
    if e is None:
        return False, "no spot behind a wall"
    for f in range(20 * 60):
        run.update(1 / 60, IDLE)
        if e.pos.distance_to(me.pos) < 120:
            return True, ("reached in", f, "frames")
    return False, (e.pos, me.pos)


# ============================================================================ Task 7: co-op
@check
def floor_msg_roundtrip():
    import json
    from game.netsync import floor_msg, ClientWorld
    run = new_run(players=2)
    m = json.loads(json.dumps(floor_msg(run)))
    cw = ClientWorld(app(), 1)
    cw.apply_floor(m)
    ok = cw.level is not None and cw.level.encode() == run.level.encode() and \
        [z.kind for z in cw.level.zones] == [z.kind for z in run.level.zones]
    return ok, None


@check
def snapshot_size():
    import json
    from game.netsync import common_snapshot, client_snapshot, me_snapshot
    run = new_run({"start_floor": 5}, players=4)
    tick(run, 30, {})
    common = common_snapshot(run, [])
    sizes = []
    for p in run.players:
        snap = client_snapshot(run, common, p)
        snap["me"] = me_snapshot(p)
        sizes.append(len(json.dumps(snap)))
    far = max(run.enemies, key=lambda e: e.pos.distance_to(run.player.pos))
    near_ids = {row[0] for row in client_snapshot(run, common, run.player)["en"]}
    return max(sizes) < 40000 and far.nid not in near_ids, sizes


@check
def client_follows_snapshot():
    import json
    from game.netsync import floor_msg, common_snapshot, client_snapshot, me_snapshot, ClientWorld
    from game.settings import ROOM
    run = new_run(players=2)
    cw = ClientWorld(app(), 1)
    cw.apply_floor(json.loads(json.dumps(floor_msg(run))))
    z = next(z for z in run.level.zones if z.kind == "boss")
    p1 = run.players[1]
    snap = client_snapshot(run, common_snapshot(run, []), p1)
    snap["me"] = me_snapshot(p1)
    cw.apply_snap(json.loads(json.dumps(snap)))
    s1 = cw.arena is None and ROOM == cw.level.rect
    for p in run.players:
        p.pos = V(z.center)
    run.enter_arena(z)
    snap = client_snapshot(run, common_snapshot(run, []), p1)
    snap["me"] = me_snapshot(p1)
    cw.apply_snap(json.loads(json.dumps(snap)))
    s2 = cw.arena is not None and cw.arena.id == z.id and ROOM == z.rect and not cw.level.zones[z.id].gate_open
    return s1 and s2, (s1, s2)


# ============================================================================ Task 9: water, crates, secrets, outdoors
@check
def water_blocks_walk_not_shots():
    from game import tilemap as T
    m = _tm(12, 5)
    for ty in range(5):
        m.set(6, ty, T.WATER)
    ok = T.TileMap.solid_tile(T.WATER, True) and not T.TileMap.solid_tile(T.WATER, False)
    ok &= m.line_clear(V(20, 100), V(460, 100)) and not m.line_clear(V(20, 100), V(460, 100), walker=True)
    f = m.flow([V(460, 100)], m.rect)
    ok &= f.dist(V(20, 100)) < 0  # no way across without a bridge
    m.set(6, 2, T.BRIDGE)
    f = m.flow([V(460, 100)], m.rect)
    ok &= f.dist(V(20, 100)) > 0
    return ok, None


@check
def crates_break():
    from game import tilemap as T
    from game.entities import Bullet
    run = new_run()
    lv, me = run.level, run.player
    for o in run.enemies:
        o.dead = True
    tx, ty = int(me.pos.x) // T.TILE + 4, int(me.pos.y) // T.TILE
    lv.set(tx, ty, T.CRATE)
    c = V(tx * T.TILE + 20, ty * T.TILE + 20)
    for _ in range(40):
        b = Bullet(c - V(120, 0), V(900, 0), 10, "player", (255, 255, 255), 5, 600)
        b.src = me
        run.bullets.append(b)
        tick(run, 15, IDLE)
        if lv.get(tx, ty) != T.CRATE:
            break
    ok = lv.get(tx, ty) == T.FLOOR and [lv.tile_index(c), T.FLOOR] in [list(x) for x in lv.changes]
    # enemy shots don't break them
    lv.set(tx, ty, T.CRATE)
    for _ in range(20):
        run.bullets.append(Bullet(c - V(120, 0), V(900, 0), 50, "enemy", (255, 0, 0), 5, 600))
        tick(run, 10, IDLE)
    return ok and lv.get(tx, ty) == T.CRATE, lv.get(tx, ty)


@check
def secret_room_behind_crack():
    from game import tilemap as T
    bad = []
    for seed in range(12):
        fi = seed % 6
        m = _gen(fi, 0, 1, f"sec{seed}")
        sec = [z for z in m.zones if z.kind == "secret"]
        if len(sec) != 1:
            bad.append((seed, "secrets", len(sec)))
            continue
        z = sec[0]
        shut = _reach(m, m.spawn_point, True)
        if any(shut[i] for i in range(m.w * m.h) if m.zid[i] == z.id):
            bad.append((seed, "secret reachable without breaking the crack"))
        cracks = [i for i, k in enumerate(m.grid) if k == T.CRACK]
        if not cracks:
            bad.append((seed, "no crack"))
            continue
        for i in cracks:
            m.grid[i] = T.FLOOR
        opened = _reach(m, m.spawn_point, True)
        if not any(opened[i] for i in range(m.w * m.h) if m.zid[i] == z.id):
            bad.append((seed, "still shut after breaking the crack"))
    return not bad, bad[:4]


@check
def variants_present():
    from game import tilemap as T
    outdoor = water = bridge = crate = 0
    for seed in range(16):
        m = _gen(seed % 4, 0, 1, f"var{seed}")
        outdoor += sum(1 for z in m.zones if getattr(z, "style", "") == "outdoor")
        water += m.grid.count(T.WATER)
        bridge += m.grid.count(T.BRIDGE)
        crate += m.grid.count(T.CRATE)
    return outdoor > 0 and water > 0 and bridge > 0 and crate > 0, (outdoor, water, bridge, crate)


@check
def tile_changes_sync():
    import json
    from game import tilemap as T
    from game.netsync import floor_msg, common_snapshot, client_snapshot, me_snapshot, ClientWorld
    run = new_run(players=2)
    cw = ClientWorld(app(), 1)
    cw.apply_floor(json.loads(json.dumps(floor_msg(run))))
    lv = run.level
    me = run.players[1]
    tx, ty = int(me.pos.x) // T.TILE + 3, int(me.pos.y) // T.TILE
    lv.set(tx, ty, T.CRATE)
    run.damage_tile(tx, ty, 999)
    snap = client_snapshot(run, common_snapshot(run, []), me)
    snap["me"] = me_snapshot(me)
    cw.apply_snap(json.loads(json.dumps(snap)))
    return cw.level.get(tx, ty) == T.FLOOR == lv.get(tx, ty), (cw.level.get(tx, ty), lv.get(tx, ty))


# ============================================================================ Task 2: floor art
def _art_world(fi):
    from types import SimpleNamespace
    from game import content as C
    return SimpleNamespace(floor_def=C.FLOORS[fi], floor_idx=fi, loop=0)


def _art_chunks(m):
    from game import tilemap as T
    n = T.CHUNK
    return [(cx, cy) for cy in range((m.h + n - 1) // n) for cx in range((m.w + n - 1) // n)]


@check
def chunks_render_all_floors():
    from game import floorart
    total, count, bad = 0.0, 0, []
    for fi in range(6):
        m = _gen(fi, 0, 1, "art")
        w = _art_world(fi)
        for cx, cy in _art_chunks(m):
            t0 = time.perf_counter()
            s = floorart.draw_chunk(w, m, cx, cy, 320)
            total += time.perf_counter() - t0
            count += 1
            if s.get_size() != (320, 320):
                bad.append((fi, cx, cy, s.get_size()))
    avg = total / max(1, count) * 1000
    return not bad and avg < 8, (f"avg {avg:.2f} ms over {count} chunks", bad[:3])


@check
def chunk_redraw_after_break():
    from game import floorart, tilemap as T
    from game.floorart import plan as P
    fi, t, n = 1, T.TILE, T.CHUNK
    w = _art_world(fi)
    m = None
    for seed in range(10):
        m = _gen(fi, 0, 1, f"art{seed}")
        if T.CRATE in m.grid:
            break
    i = m.grid.index(T.CRATE)
    tx, ty = i % m.w, i // m.w
    cx, cy = tx // n, ty // n
    px = ((tx - cx * n) * t + t // 2, (ty - cy * n) * t + t // 2)
    before = floorart.draw_chunk(w, m, cx, cy, 320).get_at(px)
    m.set(tx, ty, T.FLOOR)
    after = floorart.draw_chunk(w, m, cx, cy, 320).get_at(px)
    if before == after:
        return False, ("crate pixel unchanged", before)
    # a prop block across a chunk edge draws on both sides
    fd = w.floor_def
    plain = [fd["floor"], fd["floor2"]]

    def is_plain(c):
        return any(all(abs(c[j] - p[j]) <= 6 for j in range(3)) for p in plain)
    for seed in range(10):
        m = _gen(fi, 0, 1, f"edge{seed}")
        for r, z in P.blocks(m):
            if z.style == "outdoor":
                continue
            if r.x // n != (r.right - 1) // n:  # spans a vertical chunk edge
                e = (r.x // n + 1) * n
                sides = [(e - 1, r.y), (e, r.y)]
            elif r.y // n != (r.bottom - 1) // n:
                e = (r.y // n + 1) * n
                sides = [(r.x, e - 1), (r.x, e)]
            else:
                continue
            got = []
            for sx, sy in sides:
                c = floorart.draw_chunk(w, m, sx // n, sy // n, 320).get_at(
                    ((sx % n) * t + t // 2, (sy % n) * t + t // 2))
                got.append(c)
            return not any(is_plain(c) for c in got), ("edge block", r, got)
    return True, "no block across a chunk edge in 10 seeds (skipped)"


@check
def plan_is_deterministic():
    import pygame as pg
    from game import floorart, tilemap as T
    bad = []
    for fi in range(6):
        m = _gen(fi, 0, 1, "det")
        w = _art_world(fi)
        copies = []
        for _ in range(2):
            c = T.TileMap.decode(m.w, m.h, m.encode())
            c.load_zones(m.zone_rows())
            copies.append(c)
        n = T.CHUNK
        for cx, cy in _art_chunks(m):  # a checkerboard of the chunks with something in them (all would take 40 s)
            if (cx + cy) % 2 or not any(m.get(x, y) for y in range(cy * n, cy * n + n) for x in range(cx * n, cx * n + n)):
                continue
            a = pg.image.tobytes(floorart.draw_chunk(w, m, cx, cy, 320), "RGB")
            for c in copies:
                if pg.image.tobytes(floorart.draw_chunk(w, c, cx, cy, 320), "RGB") != a:
                    bad.append((fi, cx, cy))
                    break
    return not bad, bad[:5]


# ============================================================================ Tasks 3-8: floor themes
THEMED_FLOORS = [0, 1, 2]  # floor_idx with their own theme (each floor task adds its floor)


def _look_zones(fi, seeds=12):
    """{look: (map, zone)}: the first zone of every room type of floor fi, over a few seeds."""
    from game.floorart import looks as L
    want, got = L.all_looks(fi), {}
    for seed in range(seeds):
        m = _gen(fi, 0, 1, f"look{seed}")
        for z in m.zones:
            if z.look in want and z.look not in got:
                got[z.look] = (m, z)
        if len(got) == len(want):
            break
    return got


def _zone_chunk(m, z):
    from game import tilemap as T
    size = T.TILE * T.CHUNK
    return z.rect.centerx // size, z.rect.centery // size


@check
def theme_used():
    """Each themed floor draws every one of its room types differently from base.Theme."""
    import pygame as pg
    from game import floorart
    from game.floorart import looks as L
    bad, missing = [], []
    for fi in THEMED_FLOORS:
        if fi not in floorart.THEMES:
            bad.append((fi + 1, "no theme"))
            continue
        zs = _look_zones(fi)
        missing += [(fi + 1, k) for k in sorted(L.all_looks(fi) - set(zs)) if k != "final" or fi == 4]
        w = _art_world(fi)
        for look, (m, z) in sorted(zs.items()):
            cx, cy = _zone_chunk(m, z)
            m._art = None
            a = pg.image.tobytes(floorart.draw_chunk(w, m, cx, cy, 320), "RGB")
            th = floorart.THEMES.pop(fi)
            try:
                m._art = None
                b = pg.image.tobytes(floorart.draw_chunk(w, m, cx, cy, 320), "RGB")
            finally:
                floorart.THEMES[fi] = th
                m._art = None
            if a == b:
                bad.append((fi + 1, look))
    return not bad and not missing, (bad[:6], "looks never generated:", missing)


@check
def floor3_renamed():
    import json
    from game import content as C
    zh = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "game", "lang", "zh.json"),
                        encoding="utf-8"))
    keys = ("Streur Syndicate", "F{0} Streur Syndicate")
    return C.FLOORS[2]["name"] == "Streur Syndicate" and all(k in zh for k in keys), (C.FLOORS[2]["name"], [k in zh for k in keys])


@check
def sound_pans_round_player():
    """Positional sounds pan by their x against the player, not against the screen's left edge: on the big maps world x
    runs far past the screen width, and every sound came out of the right ear only."""
    random.seed(2)
    run = new_run()
    snd = run.sound
    far = max(z.rect.right for z in run.level.zones) - 200  # deep into the map, well past one screen width
    run.player.pos = V(far, run.player.pos.y)
    run.update_camera()
    at = snd.pan_volumes((far, 0))
    left = snd.pan_volumes((far - 600, 0))
    right = snd.pan_volumes((far + 600, 0))
    y = run.player.pos.y
    at = snd.pan_volumes((far, y))
    left = snd.pan_volumes((far - 600, y))
    right = snd.pan_volumes((far + 600, y))
    span = snd.ear[2]
    across = snd.pan_volumes((far - 3 * span, y))  # three screens away: another room, a teammate's fight
    below = snd.pan_volumes((far, y + 3 * span))
    ok = (abs(at[0] - at[1]) < 1e-6 and at[0] >= 0.8 and left[0] > left[1] and right[1] > right[0]
          and across == (0.0, 0.0) and below == (0.0, 0.0))
    return ok, (at, left, right, across, below)



@check
def bosses_tanky_softer():
    """Regular bosses: x1.3 HP and x0.85 damage on the old x0.8 ease (so x1.04 HP, x0.68 damage of their base)."""
    random.seed(5)
    run = new_run()
    bz = next(z for z in run.level.zones if z.kind == "boss")
    run.player.pos = V(bz.center)
    run.enter_arena(bz)
    b = next(e for e in run.enemies if e.boss and not e.dead)
    want = b.bd.get("dmg", 14) * run.dmg_mult() * 0.68
    return abs(b.dmg - want) < 1e-6 and b.max_hp > 0, (b.bid, b.dmg, want, b.max_hp)


@check
def music_per_keys_and_boss():
    """Each floor has three songs (played in a random order) and each regular boss its own theme, the same on a
    co-op client (which only knows the boss by its sprite); a duo shares its leader's theme."""
    from types import SimpleNamespace as NS
    from game.scenes import track_for
    from game.audio import TRACKS
    from game import content as C
    random.seed(5)
    run = new_run()
    songs = []
    for k in range(3):
        run.boss_keys = k
        songs.append(track_for(run))
    view = NS(enemies=[NS(boss=True, dead=False, sprite=C.BOSSES["vanmeow"]["sprite"])], final=None, final_view=None,
              floor_def=run.floor_def, boss_keys=0)
    duo = NS(enemies=[NS(boss=True, dead=False, sprite=C.BOSSES["davidmario"]["sprite"])], final=None,
             final_view=None, floor_def=run.floor_def, boss_keys=0)
    bz = next(z for z in run.level.zones if z.kind == "boss")
    run.player.pos = V(bz.center)
    run.enter_arena(bz)
    b = next(e for e in run.enemies if e.boss and not e.dead)
    host = track_for(run)
    lead = next((x for x, d in C.BOSSES.items() if d.get("partner") == b.bid), b.bid)
    from game.audio import PLAYLISTS
    ok = (songs == ["floor0"] * 3 and PLAYLISTS["floor0"] == ["floor0", "floor0_b", "floor0_c"]
          and all(t in TRACKS for t in PLAYLISTS["floor0"])
          and track_for(view) == "boss_vanmeow" and track_for(duo) == "boss_mario" and host == "boss_" + lead
          and host in TRACKS)
    return ok, (songs, track_for(view), track_for(duo), host)


@check
def spectate_when_down():
    """Knocked down in co-op you spectate a teammate still standing: the camera, your sight and (for a client) the
    host's snapshot all follow them, clicks cycle through the standing ones, and you watch yourself again once up."""
    from game.netsync import common_snapshot, client_snapshot
    random.seed(4)
    run = new_run(players=3)
    me, b1, b2 = run.players
    b1.pos = V(me.pos) + V(3000, 0)
    b2.pos = V(me.pos) + V(0, 2000)
    me.downed = True
    seen = []
    for i in range(3):
        run.spec_i = i
        seen.append(run.spectating())
    run.spec_i = 0
    run.update_camera()
    cam_ok = abs(run.sound.ear[0] - b1.pos.x) < 1 and abs(run.sound.ear[1] - b1.pos.y) < 1
    run.update_sight(force=True)
    sight_ok = run.in_sight(b1.pos)
    b2.downed = True  # only b1 is standing now: every click lands on b1
    only = {run.watched(me, i) for i in range(4)}
    b2.downed = False
    me.spec_i = 1  # the host cuts a client's snapshot round whom it watches
    snap = client_snapshot(run, common_snapshot(run, []), run.watched(me, me.spec_i))
    me.downed = False
    back = run.spectating() is None and run.watched(me, 1) is me
    ok = seen == [b1, b2, b1] and cam_ok and sight_ok and only == {b1} and back and isinstance(snap, dict)
    return ok, ([getattr(x, "name", x) for x in seen], cam_ok, sight_ok, [q.name for q in only], back)


@check
def thierry_blossom_boss():
    """Thierry Blossom: a Streur Syndicate boss (so every Streur map has him) with his own sprite, theme and
    achievement; each of his six attacks runs to the end in a real boss room, throws something, and Sunbathe ends in
    his weak stage (DOZED OFF!)."""
    import os
    from game import content as C
    from game.audio import TRACKS
    from game.achievements import ACHIEVEMENTS
    from game.settings import ROOT
    from game.mapgen import floor_bosses
    bd = C.BOSSES["blossom"]
    streur = next(i for i, f in enumerate(C.FLOORS) if f["name"] == "Streur Syndicate")
    always = all("blossom" in floor_bosses(streur, random.Random(k)) for k in range(20))
    sprite = os.path.exists(os.path.join(ROOT, "assets", "sprites", bd["sprite"] + ".png"))
    out = {}
    for atk in bd["attacks"]:
        random.seed(3)
        run = new_run({"boss": "blossom", "boss_attack": atk})
        boss = next(e for e in run.enemies if getattr(e, "bid", "") == "blossom")
        boss.invuln = False
        boss.gen = None
        boss.start_attack(atk, run)
        shots, frames = 0, 0
        while boss.gen is not None and frames < 60 * 15:
            n0 = len(run.bullets) + len(run.beams) + len(run.hazards)
            tick(run, 1)
            shots = max(shots, len(run.bullets) + len(run.beams) + len(run.hazards), n0)
            frames += 1
        out[atk] = (shots, frames, boss.weak_t > 0)
    ok_atk = all(v[0] > 0 and v[1] < 60 * 15 for v in out.values()) and out["sunbathe"][2]         and not any(v[2] for k, v in out.items() if k != "sunbathe")
    ach = any(a[0] == "b_blossom" for a in ACHIEVEMENTS)
    return always and sprite and ok_atk and ach and "boss_blossom" in TRACKS, (always, sprite, ach, out)


@check
def glup_rockets_and_ride():
    """Glup: tanky and slow; his Flash launcher's rockets burst into fire pools; Nuke Ride starts slow and speeds up, turns toward the mouse,
    nothing hurts him on it, and it blows up on the first enemy it reaches for a big hit."""
    from game import content as C
    from game.run import Run
    from game.session import Session
    from game.settings import ROOM
    from game.util import V
    random.seed(4)
    s = Session.solo(app())
    roster = s.roster()
    roster[0]["char"] = "glup"
    run = Run(app(), roster, 1, {"boss": "marcel", "god": False}, 0)
    me = run.player
    boss = next(e for e in run.enemies if e.boss)
    stats = me.char["id"] == "glup" and me.weapon.id == "flash" and me.speed() < 290 and me.max_hp >= 150
    tick(run, 60)
    boss.gen, boss.speed = None, 0
    # the launcher: a rocket at the far wall leaves a fire pool
    me.pos = V(ROOM.centerx, ROOM.bottom - 120)
    boss.pos = V(ROOM.left + 150, ROOM.top + 120)
    fires0 = sum(h.kind == "fire" and h.side == "player" for h in run.hazards)
    me.weapon.try_fire(me, run, -1.5708)
    for _ in range(120):
        run.update(1 / 60, {run.local_pid: dict(move=(0, 0), aim=(me.pos.x, ROOM.top), fire=False, pressed=set())})
    fire = sum(h.kind == "fire" and h.side == "player" for h in run.hazards) > fires0
    # the ride: launched straight up, the mouse held off to the right: it curves right; bullets can't hurt him
    me.special_cd = 0
    me.pos = V(ROOM.centerx - 300, ROOM.bottom - 100)
    boss.pos = V(ROOM.right - 120, ROOM.top + 100)
    me.use_special(run, V(me.pos.x, ROOM.top))
    riding = me.ride_t > 0
    run.update(1 / 60, {run.local_pid: dict(move=(0, 0), aim=(me.pos.x, ROOM.top), fire=False, pressed=set())})
    slow_start = me.vel.length() < 400
    hp0 = me.hp
    me.hurt(50, run)
    safe = me.hp == hp0
    x0, hp_b = me.pos.x, boss.hp
    boss.invuln = False
    frames = 0
    while me.ride_t > 0 and frames < 200:
        run.update(1 / 60, {run.local_pid: dict(move=(0, 0), aim=(boss.pos.x, boss.pos.y), fire=False, pressed=set())})
        frames += 1
    curved = me.pos.x > x0 + 150
    fast_later = frames > 30
    dealt = hp_b - boss.hp
    near = me.pos.distance_to(boss.pos) < 260
    # no fuel limit: only a wall or an enemy ends it (ride_t is just a 30 s safety stop)
    me.special_cd, me.pos = 0, V(ROOM.centerx, ROOM.centery)
    me.use_special(run, V(ROOM.right, ROOM.centery))
    endless = me.ride_t >= 29
    me.ride_t = 0
    return stats and fire and riding and slow_start and safe and curved and near and dealt > 150 and endless,         dict(stats=stats, fire=fire, riding=riding, slow_start=slow_start, safe=safe, curved=curved, near=near,
             dealt=round(dealt), frames=frames, endless=endless)


@check
def blackout_and_braas_events():
    """Blackout: goes off TEST_DELAY s in (forced), every enemy vanishes, red lights, then Shadow Ginkel - no boss
    bar, no banner of his own; killing him brings the lights and the enemies back. Braas Infection: Braas crawl out
    round the player for 15 s, then stop. Lights Out silences the music; the Blackout plays its own song."""
    from game import events as EV
    from game import content as C
    from game.scenes import track_for
    from game.ui import draw_hud
    import pygame
    random.seed(5)
    run = new_run({"start_floor": 1, "event": "blackout"})
    before = len([e for e in run.enemies if not e.dead])
    tick(run, int(60 * (EV.TEST_DELAY + 0.2)))
    bo = run.blackout
    dark_ok = bo is not None and bo["ph"] == "dark" and not run.enemies and len(bo["lights"]) > 3
    music_dark = track_for(run)
    powered = EV.powered_off(run)
    run.start_dealer_fight(run.player.pos)  # (no boss fights in the dark)
    no_fight = not run.enemies and not getattr(run, "dealer_fight", False)
    tick(run, int(60 * (bo["at"] - 2)) if bo else 1)
    hidden = bo is not None and bo["ph"] == "dark" and bo["boss"] is None  # (still nothing, a minute in)
    tick(run, int(60 * 2.5))
    shadow = bo["boss"] if bo else None
    hunt_ok = shadow is not None and shadow.key == "boss:shadow" and run.enemies == [shadow]
    banner_ok = (run.banner_data or ["BLACKOUT"])[0] == "BLACKOUT"
    surf = pygame.Surface((1280, 720))
    draw_hud(surf, run)  # (no boss bar: nothing to check but that it draws)
    ess0 = run.player.essence
    run.kill_enemy(shadow)
    tick(run, 3)
    paid = run.player.essence - ess0 == C.ESSENCE_GINKEL == 200  # killing him pays 200 essence
    back = len([e for e in run.enemies if not e.dead])
    tick(run, 120)
    over = run.blackout is None
    run2 = new_run({"start_floor": 1, "event": "braas"})
    tick(run2, int(60 * (EV.TEST_DELAY + 3)))
    braas = [e for e in run2.enemies if e.eid.startswith("braas_") and not e.dead]
    near = all(e.pos.distance_to(run2.player.pos) < 900 for e in braas)
    tick(run2, int(60 * EV.BRAAS_TIME))
    stopped = run2.infection is None
    lo = new_run({"start_floor": 1, "event": "lights_out"})
    lo_dark = EV.dark_now(lo)
    from game.enemies import Boss
    lo.enemies.append(Boss(lo, "marcel", V(lo.player.pos) + V(300, 0)))  # a boss fight: the lights come on
    lo_fight = EV.dark_now(lo) == 0 and track_for(lo) != "silence"
    lo.enemies = []
    run3 = new_run({"start_floor": 1, "event": "braas"})
    tick(run3, int(60 * (EV.TEST_DELAY + 1)))
    had = run3.infection is not None
    run3.enemies.append(Boss(run3, "marcel", V(run3.player.pos) + V(300, 0)))
    tick(run3, 2)
    braas_fight = had and run3.infection is None
    ok = (dark_ok and powered and no_fight and hidden and 50 <= bo["at"] <= 70 and music_dark == "blackout" and hunt_ok and banner_ok and back >= before - 2 and over
          and len(braas) >= 2 and near and stopped and track_for(lo) == "silence" and lo_dark == 1.0 and lo_fight
          and braas_fight and paid)
    return ok, (paid, dark_ok, powered, no_fight, hidden, music_dark, hunt_ok, banner_ok, before, back, over, len(braas), near, stopped, lo_dark, lo_fight, braas_fight)


@check
def results_screen_votes_and_pit():
    """The results: a ball pit with a ball per kill (smaller when there are lots), up to 8 players listed; solo a
    click on PLAY AGAIN starts a new run with the same options."""
    import pygame
    from game.scenes import ResultScene, GameScene
    from game.session import Session
    from game import content as C
    a = app()
    s = Session.solo(a)
    run = new_run({"start_floor": 1}, players=8)
    run.kill_log = ["Pack1/Default"] * 30 + ["B:Random shit/Kebab Glup"]
    run.over = "dead"
    r = ResultScene(a, s, run=run)
    few = r.pit.r
    for _ in range(300):
        r.update(1 / 60)
    surf = pygame.Surface((1280, 720))
    r.draw(surf)
    landed = len(r.pit.balls) == 31 and all(b[1] <= r.pit.rect.bottom for b in r.pit.balls)
    run.kill_log = ["Pack1/Default"] * 2000
    r2 = ResultScene(a, s, run=run)
    smaller = r2.pit.r < few and len(r2.pit.queue) <= 420
    r.vote("again")
    again = isinstance(a.scene, GameScene) and a.scene.run is not run
    return landed and smaller and again and len(r.results) == 8, (few, r2.pit.r, landed, again, len(r.results))


@check
def new_events_and_rewards():
    """Gold Rush doubles enemy gold; Elite Surge sends elites at you for 20 s and Fire Drill fires (a warning ring
    first) - each pays essence when it is over, and so does leaving a Lights Out floor."""
    from game import events as EV
    from game import content as C
    random.seed(9)
    gr = new_run({"start_floor": 1, "event": "gold_rush"})
    gold_ok = EV.gold_mult(gr) == 2.0 and EV.gold_mult(new_run({"start_floor": 1})) == 1.0
    su = new_run({"start_floor": 1, "event": "elite_surge", "god": True})
    tick(su, int(60 * (EV.TEST_DELAY + 3)))
    elites = [e for e in su.enemies if getattr(e, "surge", False) and e.elite and not e.dead]
    ess0 = su.player.essence
    tick(su, int(60 * EV.SURGE_TIME))
    surge_ok = len(elites) >= 1 and su.surge is None and su.player.essence >= ess0 + EV.EVENT_ESSENCE
    fd = new_run({"start_floor": 1, "event": "fire_drill", "god": True})
    kinds = set()
    # every hazard seen on the way (one frame may hold only fires, and a spot in a wall is skipped: allow a few)
    for _ in range(int(60 * (EV.TEST_DELAY + 1 + 4 * EV.DRILL_EVERY + EV.DRILL_WARN))):
        tick(fd, 1)
        kinds |= {h.kind for h in fd.hazards}
    ess1 = fd.player.essence
    tick(fd, int(60 * EV.DRILL_TIME))
    drill_ok = "warn" in kinds and "fire" in kinds and fd.drill is None and fd.player.essence >= ess1 + EV.EVENT_ESSENCE
    lo = new_run({"start_floor": 1, "event": "lights_out"})
    e0 = lo.player.essence
    lo.next_floor()
    lo_ok = lo.player.essence == e0 + C.ESSENCE_FLOOR + EV.EVENT_ESSENCE
    plain = new_run({"start_floor": 1, "event": "none"})
    e1 = plain.player.essence
    plain.next_floor()
    plain_ok = plain.player.essence == e1 + C.ESSENCE_FLOOR
    ok = gold_ok and surge_ok and drill_ok and lo_ok and plain_ok
    return ok, (gold_ok, len(elites), surge_ok, sorted(kinds), drill_ok, lo_ok, plain_ok)


@check
def lasers_stop_at_walls():
    """Lasers stop at walls: one aimed at you from the far side of a wall never reaches you (nor hurts you), the
    warning line stops there too, and clients get the cut line. Ali Shali's Piercing Beam still goes through walls;
    a laser that sweeps across a room from outside it is cut both ways from its middle."""
    import math
    from game.entities import Beam
    from game import netsync
    random.seed(4)
    run = new_run({"start_floor": 1, "event": "none"})
    run.enemies = []
    p = run.player
    lv = run.level
    found = None
    for k in range(72):  # a direction with a wall, then open floor behind it
        ang = math.tau * k / 72
        r = lv.beam_reach(p.pos, ang, 1400)
        if r >= 1400:
            continue
        for extra in range(40, 700, 20):
            q = p.pos + V(math.cos(ang), math.sin(ang)) * (r + extra)
            if lv.beam_reach(q, ang, 1) > 0 and lv.beam_span(q, ang + math.pi, 10)[0] == 0:
                found = (ang, r, q)
                break
        if found:
            break
    if found is None:
        return False, "no wall with open floor behind it near the start"
    ang, r, q = found
    hp0 = p.hp
    b = Beam(q, ang + math.pi, 2000, 30, 25, 1.0, "enemy", telegraph=0.2)
    run.beams.append(b)
    tick(run, 30)
    cut = b.a1 < q.distance_to(p.pos) - 20
    safe = p.hp == hp0
    out = Beam(p.pos, ang, 2000, 30, 0, 1.0, "enemy", telegraph=0.5)  # what a client is sent: the cut line
    out.clip(run)
    run.beams = [out]
    rows = netsync.common_snapshot(run, [])["bm"]
    sent = len(rows) == 1 and abs(rows[0][3] - r) <= 30
    ali = Beam(p.pos, ang, 1500, 30, 10, 1.0, "player", telegraph=0.0, walls=False)
    ali.clip(run)
    through = ali.end().distance_to(p.pos) > r + 200
    mid = p.pos + V(0, 0)
    sweep = Beam(mid - V(1100, 0), 0.0, 2200, 30, 10, 1.0, "enemy", telegraph=0.5, pivot=1100)
    sweep.clip(run)
    both = sweep.a0 < 1100 < sweep.a1 and sweep.a1 - sweep.a0 < 2200
    ok = cut and safe and through and both and sent
    return ok, (round(r), round(b.a1), cut, safe, through, round(sweep.a0), round(sweep.a1), sent)


@check
def lasers_burn_walls():
    """A firing laser that hits a wall leaves burn marks there (a sweep: a continuous line of them, a held one: one
    spot that stays hot), co-op clients get them, a warning line or Ali Shali's beam leaves none, and they go with
    the floor."""
    import math
    from game.entities import Beam
    from game.fx import FX
    random.seed(4)
    run = new_run({"start_floor": 0, "god": True, "event": "none"})
    run.enemies = []
    p = run.player
    lv = run.level
    ang = next(math.tau * k / 36 for k in range(36) if lv.beam_reach(p.pos, math.tau * k / 36, 2000) < 900)
    run.fx.record = []
    held = Beam(p.pos, ang, 2000, 20, 1, 5.0, "enemy", telegraph=0.0)
    run.beams = [held]
    from game.fx import MARK_HOT
    watcher = FX(None)  # a co-op client, fed the host's effects frame by frame: the held spot stays hot there too
    for _ in range(200):  # 3.3 s: longer than a mark glows on its own
        n = len(run.fx.record)
        tick(run, 1)
        for ev in run.fx.record[n:]:
            watcher.replay(ev)
        watcher.update(1 / 60)
    one_spot = len(run.fx.marks) <= 2
    client_hot = bool(watcher.marks) and min(m[2] for m in watcher.marks) < MARK_HOT
    run.fx.marks.clear()
    run.beams = [Beam(p.pos, ang, 2000, 20, 1, 1.0, "enemy", telegraph=0.0, rot=0.4)]
    tick(run, 40)
    swept = len(run.fx.marks)
    gaps = max((a[0].distance_to(b[0]) for a, b in zip(run.fx.marks, run.fx.marks[1:])), default=0)
    client = FX(None)
    for ev in run.fx.record:
        client.replay(ev)
    synced = len(client.marks) >= swept * 0.8
    run.fx.marks.clear()
    run.beams = [Beam(p.pos, ang, 2000, 20, 1, 1.0, "enemy", telegraph=2.0),
                 Beam(p.pos, ang, 2000, 20, 5, 1.0, "player", telegraph=0.0, walls=False)]
    tick(run, 30)
    none = not run.fx.marks
    run.fx.burn(p.pos, 20, (255, 0, 0))
    run.next_floor()
    cleared = not run.fx.marks
    ok = one_spot and client_hot and swept >= 5 and gaps < 40 and synced and none and cleared
    return ok, (one_spot, client_hot, swept, round(gaps), synced, none, cleared)


@check
def flashlights_seen_by_teammates():
    """In the dark a co-op client sees a teammate's flashlight: the floor in its cone lit, its beam tinted the
    teammate's colour and a lamp glowing at their gun - and the same on the host."""
    import json
    import math
    import pygame
    from game import events as EV
    from game.netsync import floor_msg, common_snapshot, client_snapshot, me_snapshot, ClientWorld
    random.seed(3)
    run = new_run({"start_floor": 1, "event": "lights_out", "god": True}, players=2)
    run.enemies = []
    p0, p1 = run.players
    tick(run, 5, {})
    p0.aim = math.pi
    cw = ClientWorld(app(), 1)
    cw.apply_floor(json.loads(json.dumps(floor_msg(run))))
    snap = client_snapshot(run, common_snapshot(run, []), p1)
    snap["me"] = me_snapshot(p1)
    cw.apply_snap(json.loads(json.dumps(snap)))
    mate = next(p for p in cw.players if p.pid == p0.pid)
    for p in [p1] + [p for p in cw.players if p.pid == p1.pid]:  # the client's own light points away (down)
        p.aim = math.pi / 2
    out = []
    for w, who in ((cw, mate), (run, p0)):
        off = (640 - who.pos.x, 360 - who.pos.y)
        surf = pygame.Surface((1280, 720))
        surf.fill((0, 0, 0))  # black floor: whatever shows is the light itself
        EV.draw_lights_out(w, surf, off)
        lamp = sum(surf.get_at((640 - EV.LAMP_AT, 360))[:3])
        reach = EV._reach(w, (who.pos.x, who.pos.y), math.pi, EV.LIGHT_LEN, EV._blocks(w.level))
        r, g, b = surf.get_at((640 - int(reach * 0.3), 360))[:3]
        behind = sum(surf.get_at((640 + 300, 360))[:3])
        out.append((lamp, (r, g, b), behind))
    col = p0.color
    ok = all(lamp > 300 and sum(c) > 30 and (c[0] >= c[2]) == (col[0] >= col[2]) and behind < 10
             for lamp, c, behind in out)
    return ok, out


@check
def coop_host_pause_and_settings():
    """The host's pause menu stops the co-op game for everyone: nothing on the host moves (a guest's inputs too),
    every snapshot says so and the guest's view freezes (no prediction, no inputs sent) until the host resumes; then
    it all carries on from the same moment. The pause menu's SETTINGS opens the settings over the paused game, which
    keeps talking to the guests, and ESC comes back to the pause menu."""
    import json
    import pygame
    from game.scenes import GameScene, ClientGameScene
    from game.session import Session
    from game.netsync import ClientWorld, floor_msg
    from game.lobby import SettingsScene
    from game.ui import draw_pause

    class FakeHost:
        def __init__(self):
            self.clients, self.pings, self.accepting, self.sent = {1: None}, {}, False, []

        def poll(self):
            return []

        def send(self, pid, m):
            self.sent.append(json.loads(json.dumps(m)))

        def broadcast(self, m):
            self.sent.append(json.loads(json.dumps(m)))

        def broadcast_voice(self, *a, **k):
            pass

        def close(self):
            pass

    random.seed(4)
    a = app()
    run = new_run({"start_floor": 1, "god": True}, players=2)
    s = Session.solo(a)
    s.mode, s.host = "host", FakeHost()
    sc = GameScene(a, run, session=s)
    a.set_scene(sc)
    guest = run.players[1]
    s.inputs[guest.pid] = {"move": V(1, 0), "aim": V(guest.pos) + V(100, 0), "fire": True, "pressed": set(),
                           "focus": False}
    x0 = guest.pos.x
    for _ in range(30):
        sc.update(1 / 60)
    moving = guest.pos.x != x0  # (the guest's input moves them while the game runs)
    t0 = run.time
    sc.paused = True
    before = (run.time, V(guest.pos), V(run.player.pos), [V(e.pos) for e in run.enemies], len(run.bullets))
    s.host.sent.clear()
    for i in range(120):
        s.inputs[guest.pid]["pressed"] = {"dash"}
        sc.update(1 / 60)
    after = (run.time, V(guest.pos), V(run.player.pos), [V(e.pos) for e in run.enemies], len(run.bullets))
    frozen = before == after and t0 > 0 and moving
    snaps = [m for m in s.host.sent if m.get("t") == "snap"]
    told = bool(snaps) and all(m.get("pz") == 1 for m in snaps)
    # the guest
    cs = Session.solo(a)
    cs.mode, cs.local_pid = "client", guest.pid
    sent_by_guest = []
    cs.client = type("C", (), {"send": lambda self, m: sent_by_guest.append(m), "close": lambda self: None})()
    cs.poll = lambda: []
    cw = ClientWorld(a, guest.pid)
    cw.apply_floor(json.loads(json.dumps(floor_msg(run))))
    cw.apply_snap(snaps[-1])
    gsc = ClientGameScene(a, cs, cw)
    me = cw.player
    me.vel = V(400, 0)
    pos0 = V(me.pos)
    for _ in range(30):
        gsc.update(1 / 60)
    guest_frozen = cw.host_paused and gsc.frozen() and me.pos == pos0 and not sent_by_guest
    surf = pygame.Surface((1280, 720))
    gsc.draw(surf)  # (the PAUSED overlay draws)
    # SETTINGS from the pause menu: the game stays paused and keeps broadcasting; ESC comes back
    btns = draw_pause(pygame.Surface((1280, 720)), run, (0, 0))
    rects = [btns[k] for k in ("resume", "settings", "abandon")]
    laid_out = all(not r1.colliderect(r2) for i, r1 in enumerate(rects) for r2 in rects[i + 1:])
    click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=btns["settings"].center)
    sc.pause_buttons = btns
    sc.handle(click)
    opened = isinstance(a.scene, SettingsScene) and a.scene.back is sc
    s.host.sent.clear()
    for _ in range(60):
        a.scene.update(1 / 60)
    still = run.time == before[0] and any(m.get("pz") == 1 for m in s.host.sent if m.get("t") == "snap")
    a.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0))
    back = a.scene is sc and sc.paused
    # resume: the game carries on from the same moment, the guest's view with it
    sc.paused = False
    s.host.sent.clear()
    for _ in range(30):
        sc.update(1 / 60)
    resumed = run.time > before[0] and abs(run.time - before[0] - 0.5) < 0.05
    snaps = [m for m in s.host.sent if m.get("t") == "snap"]
    cw.apply_snap(snaps[-1])
    guest_back = not cw.host_paused and not gsc.frozen() and all("pz" not in m for m in snaps)
    from game.lobby import MainMenu
    a.set_scene(MainMenu(a))
    return (frozen and told and guest_frozen and laid_out and opened and still and back and resumed and guest_back,
            dict(frozen=frozen, told=told, guest_frozen=guest_frozen, laid_out=laid_out, opened=opened,
                 still=still, back=back, resumed=resumed, guest_back=guest_back))


@check
def mixer_opens_with_our_settings():
    """The sound device opens with the game's own rate / buffer (game/audio.py MIX_RATE, MIX_BUFFER: bigger on a Mac),
    not pygame's defaults: pygame.init() opens it at once, so the settings must be given before that."""
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = ("import sys, os, tempfile; sys.path.insert(0, sys.argv[1]); import game.audio as A; A.MIX_RATE = 22050; "
            "from game.app import App; App(meta_path=os.path.join(tempfile.mkdtemp(), 's.json')); "
            "import pygame; print('MIX', pygame.mixer.get_init())")
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    p = subprocess.run([sys.executable, "-c", code, root], capture_output=True, text=True, timeout=120, env=env)
    line = next((ln for ln in p.stdout.splitlines() if ln.startswith("MIX")), p.stderr[-300:])
    return "(22050," in line, line


@check
def native_crash_logged():
    """A crash inside SDL / C code (no Python error to catch) still ends up in crash.log: the game arms faulthandler
    on fault.log at launch, and the next launch moves what it wrote into crash.log with the version and time."""
    import subprocess
    import tempfile
    d = tempfile.mkdtemp()
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from game.app import arm_fault_log; "
            "arm_fault_log(sys.argv[2], 'v9.9 (test)'); import faulthandler; faulthandler._sigsegv()")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p = subprocess.run([sys.executable, "-c", code, root, d], capture_output=True, timeout=60)
    crashed = p.returncode != 0
    from game.app import arm_fault_log
    arm_fault_log(d, "v9.9 (test)")  # the next launch
    log = os.path.join(d, "crash.log")
    text = open(log, encoding="utf-8").read() if os.path.exists(log) else ""
    moved = "Fatal Python error" in text and "v9.9 (test)" in text and "native crash" in text
    arm_fault_log(d, "v9.9 (test)")  # a clean launch after that adds nothing
    again = open(log, encoding="utf-8").read() == text
    import faulthandler
    faulthandler.disable()
    return crashed and moved and again, dict(crashed=crashed, moved=moved, again=again, log=text[:300])


@check
def generated_songs_loud_enough():
    """Every generated song plays about as loud as the next (within ~4 dB of a common level, measured above 250 Hz,
    where the ear hears it), and about as loud as the hand-made tracks (Ali's, the Celestial's, played at
    MUSIC_GAIN): music_gain(name) makes up for how each song was mixed (the drones are mostly bass)."""
    import array
    import math
    import wave
    from game.audio import TRACKS, SONG_DIR, MUSIC_GAIN, music_gain

    def heard(path, secs=6.0):
        w = wave.open(path)
        r = w.getframerate()
        n = w.getnframes()
        w.setpos(max(0, n // 2 - int(r * secs / 2)))  # (the middle of the song: no intro or ending)
        x = [v / 32768 for v in array.array("h", w.readframes(int(r * secs)))]
        al = 1 / (1 + 2 * math.pi * 250 / r)
        for _ in range(2):  # two first-order high-passes at 250 Hz
            y = px = 0.0
            out = []
            for v in x:
                y = al * (y + v - px)
                px = v
                out.append(y)
            x = out
        return math.sqrt(sum(v * v for v in x) / len(x))

    level = {n: heard(os.path.join(SONG_DIR, n + ".wav")) * music_gain(n) for n in TRACKS}
    mid = sorted(level.values())[len(level) // 2]
    off = {n: round(20 * math.log10(v / mid), 1) for n, v in level.items() if abs(20 * math.log10(v / mid)) > 4.0}
    files = all(music_gain(n) == MUSIC_GAIN for n in ("final", "celestial", "celestial_intro"))
    louder = sorted(music_gain(n) / MUSIC_GAIN for n in TRACKS)[len(TRACKS) // 2] >= 1.9  # (2x the old level)
    return not off and files and louder, (off, round(mid, 4), files, louder)


@check
def songs_shipped_and_current():
    """Every generated song ships in assets/music as a .wav made from its current recipe (run tools/export_music.py
    after changing a song), mono 22050 Hz, and the game plays those files instead of making the songs."""
    import wave
    from game.audio import TRACKS, SYN_RATE, shipped_songs
    shipped = shipped_songs()
    stale = sorted(set(TRACKS) - set(shipped))
    bad = []
    for name, path in shipped.items():
        with wave.open(path) as w:
            if (w.getnchannels(), w.getframerate(), w.getsampwidth()) != (1, SYN_RATE, 2) or w.getnframes() < SYN_RATE * 10:
                bad.append(name)
    return not stale and not bad, ("missing or stale (run tools/export_music.py):", stale, "bad format:", bad)


@check
def lights_out_event():
    """Global event Lights Out: rolls only from the second floor (forced by options["event"]), goes to co-op clients
    with the floor map, and blacks out everything but the flashlight: lit along the aim, dark behind the player."""
    import math
    import pygame
    from game import events as EV
    from game.netsync import floor_msg
    rolls = []
    for i in range(400):  # normal floors: only the events that are on (Lights Out, Braas, the Blackout), never the first
        run = new_run({"start_floor": 1})
        rolls.append(run.event)
    rate = sum(r is not None for r in rolls) / len(rolls)
    on = {k for k, d in EV.EVENTS.items() if not d.get("off")}
    rolled_off = sorted({r for r in rolls if r is not None and r not in on})
    want = EV.BLACKOUT_CHANCE + EV.EVENT_CHANCE * sum(1 for k in on if not EV.EVENTS[k].get("rare"))         / sum(1 for d in EV.EVENTS.values() if not d.get("rare"))
    first = new_run({}).event
    none = new_run({"start_floor": 1, "event": "none"}).event
    run = new_run({"start_floor": 1, "event": "lights_out"})
    sent = floor_msg(run).get("gev")
    p = run.player
    for _ in range(30):
        tick(run, 1)
    surf = pygame.Surface((1280, 720))
    lit = {}
    for ang in (0.0, math.pi):
        p.aim = ang
        surf.fill((200, 200, 200))
        EV.draw_lights_out(run, surf, (640 - p.pos.x, 360 - p.pos.y))
        reach = EV._reach(run, (p.pos.x, p.pos.y), ang, 200, EV._blocks(run.level))
        lit[ang] = (sum(surf.get_at((640 + int(math.cos(ang) * reach * 0.6), 360))[:3]),
                    sum(surf.get_at((640 - int(math.cos(ang) * 260), 360))[:3]))
    ok_draw = all(v[0] > 200 and v[1] < 30 for v in lit.values())
    return (first is None and none is None and sent == "lights_out" and not rolled_off
            and on == {"lights_out", "braas", "blackout"} and want * 0.5 < rate < want * 1.6 and ok_draw,
            (first, none, sent, rate, want, rolled_off, lit))


@check
def kebab_glup_boss():
    """Kebab Glup: a David's Domain boss (one of its five) with his own sprite, theme and achievement; each of his
    five attacks runs to the end in a real boss room and throws something; only Big Bite ends in FOOD COMA."""
    import os
    from game import content as C
    from game.audio import TRACKS
    from game.achievements import ACHIEVEMENTS
    from game.settings import ROOT
    bd = C.BOSSES["kebab"]
    dd = next(f for f in C.FLOORS if f["name"] == "David's Domain")
    sprite = os.path.exists(os.path.join(ROOT, "assets", "sprites", bd["sprite"] + ".png"))
    out = {}
    for atk in bd["attacks"]:
        random.seed(3)
        run = new_run({"boss": "kebab", "boss_attack": atk})
        boss = next(e for e in run.enemies if getattr(e, "bid", "") == "kebab")
        boss.invuln = False
        boss.gen = None
        boss.start_attack(atk, run)
        shots, frames = 0, 0
        while boss.gen is not None and frames < 60 * 15:
            tick(run, 1)
            shots = max(shots, len(run.bullets) + len(run.hazards))
            frames += 1
        out[atk] = (shots, frames, boss.weak_t > 0)
    ok_atk = all(v[0] > 0 and v[1] < 60 * 15 for v in out.values()) and out["big_bite"][2]         and not any(v[2] for k, v in out.items() if k != "big_bite")
    ach = any(a[0] == "b_kebab" for a in ACHIEVEMENTS)
    return "kebab" in dd["bosses"] and sprite and ok_atk and ach and "boss_kebab" in TRACKS, (sprite, ach, out)


@check
def ali_body_no_touch():
    """Ali's final: standing inside his (big) picture doesn't hurt; only his WALTZ dash hits on contact."""
    random.seed(1)
    run = new_run({"boss": "ali_final", "god": False})
    for _ in range(5):
        run.update(1 / 60, {run.local_pid: dict(move=(0, 0), aim=(640, 360), fire=False, pressed=set())})
    ali = next((e for e in run.enemies if getattr(e, "bid", "") == "ali_final"), None)
    if ali is None:
        return False, "no Ali"
    ali.invuln = False
    ali.engine.spc.pop("waltz", None)
    idle = ali.contact_enabled()
    ali.engine.spc["waltz"] = dict(st="dash", x=ali.pos.x, y=ali.pos.y)
    dash = ali.contact_enabled()
    ali.engine.spc.pop("waltz", None)
    return (not idle) and dash, (idle, dash)


@check
def pylon_fight_whole():
    """A Void pylon room on a full floor: its waves come (the type caps counted every room's patrols, so nothing
    spawned), and once charged the pylon's light draws when it is above the screen (it crashed) and The Celestial's
    dialogue box is on screen (it used map coordinates)."""
    from game.settings import VIEW, W, H
    random.seed(2)
    run = new_run({"start_floor": 4})
    pz = next(z for z in run.level.zones if z.kind == "pylon")
    me = run.player
    me.pos = V(pz.center) + V(0, 60)
    run.enter_arena(pz)
    pyl = run.pylon_event["pylon"]
    inp = {run.local_pid: dict(move=(0, 0), aim=(640, 360), fire=False, pressed=set())}
    most = 0
    for _ in range(int(31 * 60)):
        me.pos = V(pyl.pos) + V(0, 60)
        run.update(1 / 60, inp)
        most = max(most, len(run.fight_enemies()))
    vis = [i for i in run.room.interactables if type(i).__name__ == "CelestialVision"]
    me.pos = V(pyl.pos) + V(0, 700)
    for _ in range(90):
        run.update(1 / 60, inp)
    surf = pygame.Surface((W, H))
    run.draw_world(surf)  # the pylon is above the screen now
    above = run.world_to_screen(pyl.pos).y < 0
    box_top = None
    if vis:
        vis[0].vt = vis[0].FADE + 0.5
        boxes = []
        orig = pygame.draw.rect
        pygame.draw.rect = lambda s_, c, r, *a, **k: (boxes.append(pygame.Rect(r)), orig(s_, c, r, *a, **k))[1]
        try:
            vis[0].draw_ui(surf, run.assets)
        finally:
            pygame.draw.rect = orig
        box_top = boxes[0] if boxes else None
    ok = most >= 4 and pyl.done and above and box_top is not None and surf.get_rect().contains(box_top)
    return ok, (most, pyl.done, above, box_top)


@check
def ballroom_rooms_thinner():
    """The Ball Room's rooms hold 60% as many enemies as the usual cap (its musicians fill the screen with notes)."""
    random.seed(0)
    run = new_run({"start_floor": 5})
    full = 2 * (4 + 5 // 2 + run.coop()["cap"])
    most = max(sum(1 for e in run.enemies if getattr(e, "nest", None) is z) for z in run.level.zones
               if z.kind == "combat")
    return most <= int(full * 0.6), (most, full)

# ============================================================================ runner
def main():
    res = {}
    only = set(sys.argv[1:])  # check names to run (all when empty), e.g. `maptest.py theme_used`
    for fn in CHECKS:
        if only and fn.__name__ not in only:
            continue
        try:
            ok, info = fn()
        except Exception:
            traceback.print_exc()
            ok, info = False, "crash"
        res[fn.__name__] = ok
        if not ok:
            print(f"  {fn.__name__}: {info}")
    print("MAP")
    for k, v in res.items():
        print(f"  {k:<40} {'OK' if v else 'FAIL'}")
    ok = all(res.values())
    print("ALL OK" if ok else "FAILURES")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
