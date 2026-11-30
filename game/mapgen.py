"""Builds a floor's map: one big tile map of rooms joined by straight halls.

How: rooms grow out from the start room as a tree (each new room hangs off an earlier one through a hall), then the
gated rooms (bosses, the exit, the challenge room, the shrine, treasure rooms) are hung on as dead ends so each has a
single entrance, then a few extra halls between neighbouring rooms make loops. Room roles, rewards and furniture
come last; any floor that fails a check is built again."""
import math
import random
from collections import deque

import pygame

from . import content as C
from .floorart import looks
from .settings import BASE_ROOM, WALL, room_size_for, boss_room_size_for
from .tilemap import TileMap, Zone, TILE, VOID, FLOOR, WALL as T_WALL, PIT, GATE, STAIRS, WATER, BRIDGE, CRATE, CRACK

# upgrades are rarer than they used to be (item 15 -> 8, weapon 8 -> 5); more gold / healing instead (no god orbs any
# more: blessings come with level-ups). Each combat room's reward is carried by its enemies.
REWARD_WEIGHTS = [("gold", 22), ("xp", 4), ("heal", 11), ("essence", 10), ("weapon", 5),
                  ("key", 7), ("blank", 6)]
EXTRA_ROOMS = ["shrine", "challenge", "sacrifice", "fountain", "armory"]
GATED = ("boss", "pylon", "exit", "challenge", "shrine", "treasure")  # single entrance, a gate in it
OLD_NON_COMBAT = 17  # what a floor's 3 old subfloors held besides fights: 3 starts, 3 bosses, 3 shops, 2 treasure, 6 extras
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def floor_bosses(floor_idx, rng):
    """The floor's 4 bosses (no repeats). Floor 1 borrows 2 from floor 2, floor 3 one Vault guard; the Vault is 3 guards
    + Golden Arnoud; the Void 3 pylon rooms + The Celestial; the Ball Room 4 of its own."""
    fd = C.FLOORS[floor_idx]
    style = fd.get("style")
    if style == "void":
        return ["pylon", "pylon", "pylon", "celestial"]
    if style == "vault":
        return rng.sample(C.VAULT_GUARDS, 3) + ["golden"]
    own = list(fd["bosses"])
    rng.shuffle(own)
    out = own[:4]
    if len(out) < 4:
        pool = list(C.FLOORS[floor_idx + 1]["bosses"]) if floor_idx == 0 else list(C.VAULT_GUARDS)
        pool = [b for b in pool if b not in out]
        out += rng.sample(pool, 4 - len(out))
    rng.shuffle(out)
    return out


def room_counts(floor_def, loop, players):
    """As many fights and specials as the floor's 3 old subfloors held together."""
    n = sum(max(9, floor_def["rooms"]) + s + loop + max(0, players - 2) // 2 for s in range(3))
    return dict(combat=n - OLD_NON_COMBAT, shop=3, treasure=2, extras=6)


def _tiles(px_size, outer=True):
    """Room floor size in tiles for an outer room size in px (the old room sizes include their walls)."""
    w, h = px_size
    if outer:
        w, h = w - 2 * WALL, h - 2 * WALL
    return max(8, int(round(w / TILE))), max(7, int(round(h / TILE)))


class _Room:
    def __init__(self, kind, w, h):
        self.kind = kind
        self.w, self.h = w, h
        self.x = self.y = 0
        self.links = []  # (other _Room, hall rect in tiles)
        self.boss = None
        self.gated = kind in GATED or kind == "secret"  # (a secret room: one way in, through a cracked wall)

    @property
    def r(self):
        return pygame.Rect(self.x, self.y, self.w, self.h)


class _Layout:
    def __init__(self, rng):
        self.rng = rng
        self.rooms = []
        self.halls = []  # (rect, a, b)

    def free(self, rect, ignore=()):
        big = rect.inflate(6, 6)
        for o in self.rooms:
            if o in ignore:
                continue
            if big.colliderect(o.r):
                return False
        for h, a, b in self.halls:
            if rect.inflate(4, 4).colliderect(h):
                return False
        return True

    def hall_free(self, hall, a, b):
        grow = hall.inflate(4, 4)
        for o in self.rooms:
            if o is a or o is b:
                continue
            if grow.colliderect(o.r.inflate(2, 2)):
                return False
        for h, ha, hb in self.halls:
            if grow.colliderect(h):
                return False
        return True

    def attach(self, parent, room, hall_len=(3, 9), tries=24):
        """Hang `room` off `parent` through a straight hall; False when no spot fits."""
        rng = self.rng
        for _ in range(tries):
            dx, dy = rng.choice(DIRS)
            L = rng.randint(*hall_len)
            hw = rng.randint(3, 5)
            p = parent.r
            if dx:
                room.x = p.right + L if dx > 0 else p.left - L - room.w
                lo, hi = p.top - room.h + hw + 2, p.bottom - hw - 2
                if lo > hi:
                    continue
                room.y = rng.randint(lo, hi)
                r = room.r
                y0, y1 = max(p.top, r.top) + 1, min(p.bottom, r.bottom) - hw - 1
                if y0 > y1:
                    continue
                hy = rng.randint(y0, y1)
                hall = pygame.Rect(p.right if dx > 0 else r.right, hy, L, hw)
            else:
                room.y = p.bottom + L if dy > 0 else p.top - L - room.h
                lo, hi = p.left - room.w + hw + 2, p.right - hw - 2
                if lo > hi:
                    continue
                room.x = rng.randint(lo, hi)
                r = room.r
                x0, x1 = max(p.left, r.left) + 1, min(p.right, r.right) - hw - 1
                if x0 > x1:
                    continue
                hx = rng.randint(x0, x1)
                hall = pygame.Rect(hx, p.bottom if dy > 0 else r.bottom, hw, L)
            if not self.free(room.r) or not self.hall_free(hall, parent, room):
                continue
            self.rooms.append(room)
            self.halls.append((hall, parent, room))
            parent.links.append((room, hall))
            room.links.append((parent, hall))
            return True
        return False

    def loop_edges(self, n):
        """Up to n extra straight halls between nearby, lined-up rooms that are not gated: loops."""
        rng = self.rng
        cands = []
        open_rooms = [r for r in self.rooms if not r.gated]
        for i, a in enumerate(open_rooms):
            for b in open_rooms[i + 1:]:
                if any(o is b for o, _ in a.links):
                    continue
                ra, rb = a.r, b.r
                hw = 3
                # side by side (a hall along x)
                y0, y1 = max(ra.top, rb.top) + 1, min(ra.bottom, rb.bottom) - hw - 1
                if y0 <= y1:
                    left, right = (ra, rb) if ra.right <= rb.left else (rb, ra) if rb.right <= ra.left else (None, None)
                    if left is not None and 3 <= right.left - left.right <= 14:
                        cands.append((a, b, pygame.Rect(left.right, (y0 + y1) // 2, right.left - left.right, hw)))
                x0, x1 = max(ra.left, rb.left) + 1, min(ra.right, rb.right) - hw - 1
                if x0 <= x1:
                    top, bot = (ra, rb) if ra.bottom <= rb.top else (rb, ra) if rb.bottom <= ra.top else (None, None)
                    if top is not None and 3 <= bot.top - top.bottom <= 14:
                        cands.append((a, b, pygame.Rect((x0 + x1) // 2, top.bottom, hw, bot.top - top.bottom)))
        rng.shuffle(cands)
        added = 0
        for a, b, hall in cands:
            if added >= n:
                break
            if any(o is b for o, _ in a.links) or not self.hall_free(hall, a, b):
                continue
            self.halls.append((hall, a, b))
            a.links.append((b, hall))
            b.links.append((a, hall))
            added += 1
        return added


def _path_dist(start, rooms):
    """Dijkstra over room centres (px-ish tile units)."""
    import heapq
    dist = {id(start): 0.0}
    pq = [(0.0, id(start), start)]
    while pq:
        d, _, r = heapq.heappop(pq)
        if d > dist.get(id(r), 1e18):
            continue
        for o, _h in r.links:
            nd = d + math.dist(r.r.center, o.r.center)
            if nd < dist.get(id(o), 1e18):
                dist[id(o)] = nd
                heapq.heappush(pq, (nd, id(o), o))
    return dist


# ---------------------------------------------------------------------------------------------------- furniture
def _stamp(m, room_r, rng, kind):
    """Walls / pits inside a combat room (tile rect room_r). Returns the tiles changed: [(tx, ty, old)]."""
    changed = []
    inner = room_r.inflate(-6, -6)
    if inner.w < 4 or inner.h < 4:
        return changed

    def put(tx, ty, k):
        if inner.collidepoint(tx, ty) and m.get(tx, ty) == FLOOR:
            changed.append((tx, ty, FLOOR))
            m.set(tx, ty, k)

    def block(x, y, w, h, k=T_WALL):
        for ty in range(y, y + h):
            for tx in range(x, x + w):
                put(tx, ty, k)

    if kind == "pillars":
        sx, sy = rng.randint(5, 8), rng.randint(4, 6)
        for y in range(inner.top + 1, inner.bottom - 1, sy):
            for x in range(inner.left + 1, inner.right - 1, sx):
                block(x, y, 2, 2)
    elif kind == "desks":
        for _ in range(rng.randint(5, 10)):
            w, h = rng.choice([(2, 1), (1, 2), (2, 2), (3, 1)])
            block(rng.randint(inner.left, inner.right - w), rng.randint(inner.top, inner.bottom - h), w, h)
    elif kind == "inner":
        if inner.w >= inner.h:
            x = inner.centerx + rng.randint(-2, 2)
            gap = rng.randint(inner.top + 1, inner.bottom - 4)
            for y in range(inner.top, inner.bottom):
                if not gap <= y < gap + 3:
                    put(x, y, T_WALL)
        else:
            y = inner.centery + rng.randint(-2, 2)
            gap = rng.randint(inner.left + 1, inner.right - 4)
            for x in range(inner.left, inner.right):
                if not gap <= x < gap + 3:
                    put(x, y, T_WALL)
    elif kind == "corners":  # four solid corner blocks: a plus-shaped room
        cw, ch = max(2, inner.w // 4), max(2, inner.h // 4)
        for x, y in ((inner.left, inner.top), (inner.right - cw, inner.top), (inner.left, inner.bottom - ch),
                     (inner.right - cw, inner.bottom - ch)):
            block(x, y, cw, ch)
    elif kind == "pits":
        for _ in range(rng.randint(2, 4)):
            w, h = rng.randint(2, 5), rng.randint(2, 3)
            block(rng.randint(inner.left, inner.right - w), rng.randint(inner.top, inner.bottom - h), w, h, PIT)
    elif kind == "center":
        w, h = max(2, inner.w // 3), max(2, inner.h // 3)
        block(inner.centerx - w // 2, inner.centery - h // 2, w, h, rng.choice([T_WALL, PIT]))
    return changed


def _near_entrance(tx, ty, ents, d=2):
    return any(abs(tx - ex) <= d and abs(ty - ey) <= d for ex, ey in ents)


def _variant(m, room_r, rng, kind, ents):
    """A fight room's character: 'outdoor' (trees and rocks as wall tiles, maybe a pond), 'river' (water right across
    it with 1-2 bridges), 'crates' (breakable crate piles). Kept clear of its entrances; undone if the room would no
    longer hang together."""
    changed = []

    def put(tx, ty, k, clear=2):
        if room_r.collidepoint(tx, ty) and m.get(tx, ty) == FLOOR and not _near_entrance(tx, ty, ents, clear):
            changed.append((tx, ty, FLOOR))
            m.set(tx, ty, k)
    inner = room_r.inflate(-4, -4)
    if kind == "outdoor":
        for _ in range(rng.randint(4, 9)):  # trees (2x2) and rocks (1x1)
            x, y = rng.randint(inner.left, inner.right - 2), rng.randint(inner.top, inner.bottom - 2)
            sz = rng.choice([2, 2, 1])
            for ty in range(y, y + sz):
                for tx in range(x, x + sz):
                    put(tx, ty, T_WALL)
        if rng.random() < 0.45:  # a pond
            w, h = rng.randint(3, 6), rng.randint(2, 4)
            x, y = rng.randint(inner.left, max(inner.left, inner.right - w)), rng.randint(inner.top, max(inner.top, inner.bottom - h))
            for ty in range(y, y + h):
                for tx in range(x, x + w):
                    put(tx, ty, WATER)
    elif kind == "river":
        width = rng.randint(2, 3)
        if room_r.w >= room_r.h:  # it runs across the room's short way
            spots = [x for x in range(room_r.left + 3, room_r.right - 3 - width)
                     if not any(_near_entrance(xx, y, ents, 1) for xx in range(x, x + width)
                                for y in range(room_r.top, room_r.bottom))]
            if spots:
                x0 = rng.choice(spots)
                bridges = rng.sample(range(room_r.top + 1, room_r.bottom - 3), min(rng.randint(1, 2), max(1, room_r.h - 4)))
                for y in range(room_r.top, room_r.bottom):
                    on_bridge = any(b <= y < b + 3 for b in bridges)
                    for x in range(x0, x0 + width):
                        put(x, y, BRIDGE if on_bridge else WATER, 0)
        else:
            spots = [y for y in range(room_r.top + 3, room_r.bottom - 3 - width)
                     if not any(_near_entrance(x, yy, ents, 1) for yy in range(y, y + width)
                                for x in range(room_r.left, room_r.right))]
            if spots:
                y0 = rng.choice(spots)
                bridges = rng.sample(range(room_r.left + 1, room_r.right - 3), min(rng.randint(1, 2), max(1, room_r.w - 4)))
                for x in range(room_r.left, room_r.right):
                    on_bridge = any(b <= x < b + 3 for b in bridges)
                    for y in range(y0, y0 + width):
                        put(x, y, BRIDGE if on_bridge else WATER, 0)
    elif kind == "crates":
        for _ in range(rng.randint(3, 7)):  # piles of 1-4 crates
            x, y = rng.randint(inner.left, inner.right - 2), rng.randint(inner.top, inner.bottom - 2)
            for tx, ty in rng.sample([(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)], rng.randint(1, 4)):
                put(tx, ty, CRATE)
    if changed and not _room_connected(m, room_r):
        for tx, ty, old in changed:
            m.set(tx, ty, old)
        return False
    return bool(changed)


def _all_reachable(m, zones):
    """Every floor tile can be reached from the start with every gate open, except a secret room's (behind its
    cracked wall) - and that one is reachable once the crack is broken."""
    start = zones[0]
    sx, sy = start.rect.centerx // TILE, start.rect.centery // TILE
    if not m.walkable(sx, sy):
        cand = [(x, y) for y in range(start.rect.top // TILE, start.rect.bottom // TILE)
                for x in range(start.rect.left // TILE, start.rect.right // TILE) if m.walkable(x, y)]
        if not cand:
            return False
        sx, sy = cand[0]
    seen = bytearray(m.w * m.h)
    q = deque([(sx, sy)])
    seen[sy * m.w + sx] = 1
    ok_kinds = (FLOOR, STAIRS, BRIDGE, GATE, CRACK)
    while q:
        x, y = q.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < m.w and 0 <= ny < m.h:
                i = ny * m.w + nx
                if not seen[i] and m.grid[i] in ok_kinds:
                    seen[i] = 1
                    q.append((nx, ny))
    for i, k in enumerate(m.grid):
        if k in (FLOOR, STAIRS, BRIDGE) and not seen[i]:
            return False
    return True


def _room_connected(m, room_r):
    """Every walkable tile of the room reaches every other one (staying inside the room)."""
    tiles = [(x, y) for y in range(room_r.top, room_r.bottom) for x in range(room_r.left, room_r.right)
             if m.walkable(x, y)]
    if not tiles:
        return False
    seen = {tiles[0]}
    q = deque([tiles[0]])
    while q:
        x, y = q.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) not in seen and room_r.collidepoint(nx, ny) and m.walkable(nx, ny):
                seen.add((nx, ny))
                q.append((nx, ny))
    return len(seen) == len(tiles)


# ---------------------------------------------------------------------------------------------------- build
def _sizes(floor_idx, kind, rng, boss=None):
    if kind in ("boss",):
        if boss == "celestial":
            return _tiles(BASE_ROOM)
        return _tiles(boss_room_size_for(floor_idx))
    if kind == "pylon":
        return _tiles(BASE_ROOM)
    if kind == "combat":
        w, h = _tiles(room_size_for(floor_idx))
        return max(12, int(w * rng.uniform(0.7, 1.3))), max(9, int(h * rng.uniform(0.7, 1.3)))
    if kind == "start":
        return _tiles(room_size_for(floor_idx))
    if kind == "hall":
        return 0, 0
    w, h = _tiles(BASE_ROOM)  # calm rooms: one screen
    return w, h


def _layout(floor_idx, floor_def, loop, players, rng, test_boss=None):
    lay = _Layout(rng)
    cnt = room_counts(floor_def, loop, players)
    extras = []
    for _ in range(3):
        extras += rng.sample(EXTRA_ROOMS, 2)
    bosses = [test_boss] if test_boss else floor_bosses(floor_idx, rng)
    start = _Room("start", *_sizes(floor_idx, "start", rng))
    lay.rooms.append(start)
    if test_boss:
        b = _Room("pylon" if test_boss == "pylon" else "boss", *_sizes(floor_idx, "pylon" if test_boss == "pylon"
                                                                        else "boss", rng, test_boss))
        b.boss = test_boss
        if not lay.attach(start, b, (6, 8), 60):
            return None
        return lay
    open_kinds = ["combat"] * cnt["combat"] + ["shop"] * 3 + [k for k in extras if k not in GATED]
    rng.shuffle(open_kinds)
    gated = ["exit"] + ["treasure"] * 2 + [k for k in extras if k in GATED]
    # phase 1: the open rooms, a tree growing from the start (newer rooms are likelier parents: long arms)
    for kind in open_kinds:
        room = _Room(kind, *_sizes(floor_idx, kind, rng))
        placed = False
        for _t in range(8):
            k = len(lay.rooms)
            parent = lay.rooms[min(k - 1, int(k * rng.random() ** 0.7))]
            if lay.attach(parent, room):
                placed = True
                break
        if not placed:
            for parent in rng.sample(lay.rooms, len(lay.rooms)):
                if lay.attach(parent, room, tries=6):
                    placed = True
                    break
        if not placed:
            return None
    base = list(lay.rooms)
    dist = _path_dist(start, base)
    far = max(dist.values()) or 1.0
    sc = V2(start.r.center)

    def angle(r):
        v = V2(r.r.center) - sc
        return math.atan2(v.y, v.x)

    # phase 2: the gated dead ends. The exit hangs off the room farthest from the start; bosses off far rooms spread
    # round the start; the rest anywhere but the start.
    def hang(kind, score, boss=None):
        room = _Room(kind, *_sizes(floor_idx, kind, rng, boss))
        room.boss = boss
        order = sorted((r for r in base if r is not start), key=score, reverse=True)
        for parent in order[:max(6, len(order) // 2)] + order[max(6, len(order) // 2):]:
            if lay.attach(parent, room, (6, 9), 10):
                return room
        return None

    exit_room = hang("exit", lambda r: dist[id(r)])
    if exit_room is None:
        return None
    boss_rooms = []
    for bid in bosses:
        kind = "pylon" if bid == "pylon" else "boss"
        angs = [angle(b) for b in boss_rooms] + [angle(exit_room)]

        def score(r, angs=angs):
            spread = min(abs((angle(r) - a + math.pi) % (2 * math.pi) - math.pi) for a in angs)
            return dist[id(r)] / far + spread * 0.6 + rng.random() * 0.2
        br = hang(kind, score, bid)
        if br is None:
            return None
        boss_rooms.append(br)
    for kind in gated[1:]:
        if hang(kind, lambda r: rng.random()) is None:
            return None
    # a secret treasure room behind a cracked wall, off a fight room (floor 1 onward, one a floor)
    fights = [r for r in base if r.kind == "combat"]
    rng.shuffle(fights)
    sec = _Room("secret", rng.randint(10, 14), rng.randint(7, 9))
    if not any(lay.attach(parent, sec, (4, 7), 8) for parent in fights[:12]):
        return None
    lay.loop_edges(max(1, int(len(base) * 0.15)))
    return lay


V2 = pygame.math.Vector2


def generate_level(floor_idx, floor_def, loop, players, rng, test_boss=None):
    """The floor's TileMap: zones (zones[0] = the start), rewards, bosses, gates (closed: the exit; the treasure rooms
    from floor 2 need a small key; boss, pylon, challenge and shrine gates stand open until a fight shuts them), furniture.
    test_boss: a tiny map - the start room, a hall and that boss's arena."""
    for _try in range(60):
        lay = _layout(floor_idx, floor_def, loop, players, rng, test_boss)
        if lay is None:
            continue
        m = _build(lay, floor_idx, rng)
        if m is not None:
            return m
    raise RuntimeError("no floor could be built")


def _build(lay, floor_idx, rng):
    rects = [r.r for r in lay.rooms] + [h for h, _a, _b in lay.halls]
    minx = min(r.left for r in rects) - 3
    miny = min(r.top for r in rects) - 3
    maxx = max(r.right for r in rects) + 3
    maxy = max(r.bottom for r in rects) + 3
    for r in lay.rooms:
        r.x -= minx
        r.y -= miny
    halls = [(h.move(-minx, -miny), a, b) for h, a, b in lay.halls]
    for room in lay.rooms:
        room.links = [(o, h.move(-minx, -miny)) for o, h in room.links]
    m = TileMap(maxx - minx, maxy - miny)
    w = m.w
    g = m.grid
    for r in [room.r for room in lay.rooms] + [h for h, _a, _b in halls]:
        for ty in range(r.top, r.bottom):
            g[ty * w + r.left:ty * w + r.right] = bytes([FLOOR]) * r.w
    # walls: every void tile touching floor
    walls = []
    for ty in range(m.h):
        for tx in range(m.w):
            if g[ty * w + tx] != VOID:
                continue
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nx, ny = tx + dx, ty + dy
                    if 0 <= nx < m.w and 0 <= ny < m.h and g[ny * w + nx] == FLOOR:
                        walls.append(ty * w + tx)
                        break
                else:
                    continue
                break
    for i in walls:
        g[i] = T_WALL
    m._cache.clear()
    # zones: rooms first (zones[0] = the start), then halls
    zones = []
    room_zone = {}
    for room in lay.rooms:
        z = Zone(len(zones), room.kind, pygame.Rect(room.x * TILE, room.y * TILE, room.w * TILE, room.h * TILE))
        z.boss = room.boss
        zones.append(z)
        room_zone[id(room)] = z
    hall_zones = []
    for h, a, b in halls:
        z = Zone(len(zones), "hall", pygame.Rect(h.x * TILE, h.y * TILE, h.w * TILE, h.h * TILE))
        za, zb = room_zone[id(a)], room_zone[id(b)]
        z.doors_to = {za.id, zb.id}
        za.doors_to.add(zb.id)
        zb.doors_to.add(za.id)
        zones.append(z)
        hall_zones.append((z, h, a, b))
    m.zones = zones
    for z in zones:
        if z.kind != "hall":
            m.paint_zone(z)
    for z in zones:
        if z.kind == "hall":
            r = z.rect
            for ty in range(r.top // TILE, r.bottom // TILE):
                for tx in range(r.left // TILE, r.right // TILE):
                    if m.zid[ty * w + tx] < 0:
                        m.zid[ty * w + tx] = z.id
    # gates: the hall's last row / column before a gated room
    def end_tiles(h, rr):
        """The hall's last row / column of tiles before room rect rr."""
        if h.right == rr.left:
            return [(h.right - 1, y) for y in range(h.top, h.bottom)]
        if h.left == rr.right:
            return [(h.left, y) for y in range(h.top, h.bottom)]
        if h.bottom == rr.top:
            return [(x, h.bottom - 1) for x in range(h.left, h.right)]
        return [(x, h.top) for x in range(h.left, h.right)]
    for z, h, a, b in hall_zones:  # the secret room's hall: a cracked wall where it meets the fight room
        for room, other in ((a, b), (b, a)):
            if room.kind == "secret":
                for tx, ty in end_tiles(h, other.r):
                    m.set(tx, ty, CRACK)
    for z, h, a, b in hall_zones:
        for room in (a, b):
            if not room.gated or room.kind == "secret":
                continue
            rz = room_zone[id(room)]
            rr = room.r
            if h.right == rr.left:
                gates = [(h.right - 1, y) for y in range(h.top, h.bottom)]
            elif h.left == rr.right:
                gates = [(h.left, y) for y in range(h.top, h.bottom)]
            elif h.bottom == rr.top:
                gates = [(x, h.bottom - 1) for x in range(h.left, h.right)]
            else:
                gates = [(x, h.top) for x in range(h.left, h.right)]
            rz.gates = gates
    for z in zones:
        if z.gates:
            # fight rooms stand open (their altar shuts the gate); the exit needs 3 Boss Keys; treasure a small key
            closed = z.kind == "exit" or (z.kind == "treasure" and floor_idx >= 1)
            z.key_gate = z.kind == "treasure" and floor_idx >= 1
            m.set_gate(z, not closed)
    # the exit's stairs: a 3x3 block in its middle
    for z in zones:
        if z.kind == "exit":
            cx, cy = z.rect.centerx // TILE, z.rect.centery // TILE
            for ty in range(cy - 1, cy + 2):
                for tx in range(cx - 1, cx + 2):
                    m.set(tx, ty, STAIRS)
    # rewards and furniture
    entrances = {id(room): set() for room in lay.rooms}  # the tiles just inside a room at each of its halls
    for z, h, a, b in hall_zones:
        for room in (a, b):
            rr = room.r
            for tx, ty in end_tiles(h, rr):
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if rr.collidepoint(tx + dx, ty + dy):
                        entrances[id(room)].add((tx + dx, ty + dy))
    names, weights = zip(*REWARD_WEIGHTS)
    styles = ["plain", "pillars", "desks", "desks", "inner", "corners", "center", "pits"]
    for room in lay.rooms:
        z = room_zone[id(room)]
        if z.kind == "combat":
            z.reward = rng.choices(names, weights)[0]
        if z.kind not in ("combat", "challenge"):
            continue
        roll = rng.random()
        if z.kind == "combat" and floor_idx <= 3 and roll < 0.25:  # outdoors: grass, trees, sometimes a pond
            z.style = "outdoor"
            _variant(m, room.r, rng, "outdoor", entrances[id(room)])
            continue
        if z.kind == "combat" and floor_idx != 4 and roll < 0.40:  # a river across it, with bridges
            _variant(m, room.r, rng, "river", entrances[id(room)])
            continue
        if rng.random() < 0.35:  # breakable crates
            _variant(m, room.r, rng, "crates", entrances[id(room)])
        for st in rng.sample(styles, rng.choice([1, 1, 2])):
            if st == "plain":
                continue
            if st == "pits" and rng.random() > 0.6:
                continue
            ch = _stamp(m, room.r, rng, st)
            if ch and not _room_connected(m, room.r):
                for tx, ty, old in ch:
                    m.set(tx, ty, old)
    for z in zones:
        z.look = looks.pick_look(floor_idx, z)
    if not _all_reachable(m, zones):
        return None
    start = zones[0]
    m.spawn_point = V2(start.rect.centerx, start.rect.centery + 120)
    m.board_point = V2(start.rect.centerx - 230, start.rect.centery - 30)
    if not m.spot_free(m.spawn_point, 20):
        m.spawn_point = m.free_point(start.rect, 30, rng=rng)
    return m
