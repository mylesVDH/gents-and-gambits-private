"""A floor as one big tile map: the grid (walls, floor, pits, gates, stairs), the zones (rooms and halls) laid over
it, and the queries the game runs against it - solid rects near a spot, line of sight, a free spot, flow fields for
walking round walls - plus a compact text form for sending the floor to co-op clients (plain JSON, never pickle)."""
import random
import re
from array import array
from collections import deque

import pygame

V = pygame.math.Vector2

TILE = 40
VOID, FLOOR, WALL, PIT, GATE, STAIRS = 0, 1, 2, 3, 4, 5
CHUNK = 8  # tiles per side of a solids cache chunk


class Zone:
    """A room or a hall of the map. rect: its floor area in px."""

    def __init__(self, zid, kind, rect):
        self.id = zid
        self.kind = kind  # start combat hall boss pylon exit shop treasure shrine challenge sacrifice fountain armory
        self.rect = pygame.Rect(rect)
        self.gates = []        # [(tx, ty)] of its single entrance (gated zones only)
        self.gate_open = False
        self.gate_t = 0.0      # how long the gate has stood open without everyone inside
        self.key_gate = False  # the treasure room: a small key opens it
        self.reward = None
        self.cleared = kind not in ("combat", "boss", "pylon", "challenge")
        self.seen = False
        self.visited = False
        self.started = False
        self.boss = None       # boss id (boss / pylon zones)
        self.beaten = False
        self.doors_to = set()  # zone ids it opens onto

    @property
    def center(self):
        return V(self.rect.center)

    def row(self):
        return [self.id, self.kind, [self.rect.x, self.rect.y, self.rect.w, self.rect.h], [list(g) for g in self.gates],
                int(self.gate_open), int(self.key_gate), self.reward, int(self.cleared), int(self.seen),
                self.boss, int(self.beaten), sorted(self.doors_to)]

    @staticmethod
    def from_row(r):
        z = Zone(r[0], r[1], r[2])
        z.gates = [tuple(g) for g in r[3]]
        z.gate_open, z.key_gate, z.reward = bool(r[4]), bool(r[5]), r[6]
        z.cleared, z.seen, z.boss, z.beaten = bool(r[7]), bool(r[8]), r[9], bool(r[10])
        z.doors_to = set(r[11])
        return z


class Level:
    """run.room while a floor map is played: the floor's pickups and interactables (one list each for the whole map),
    and - while a fight is locked in - that arena's kind / cleared / started. Free roaming: kind "map", cleared."""

    def __init__(self, world):
        self.world = world
        self.pickups = []
        self.interactables = []
        self.gx = self.gy = 0
        self.size = None
        self.bg = None
        self.trickle = 0
        self.waves_left = 0
        self.visited = True
        self.doors = {}
        self.locked = set()
        self.group_claims = {}
        self._obs = None

    @property
    def arena(self):
        return getattr(self.world, "arena", None)

    @property
    def kind(self):
        a = self.arena
        return a.kind if a is not None else "map"

    @property
    def cleared(self):
        a = self.arena
        return a.cleared if a is not None else True

    @cleared.setter
    def cleared(self, v):
        a = self.arena
        if a is not None:
            a.cleared = v

    @property
    def started(self):
        a = self.arena
        return a.started if a is not None else False

    @started.setter
    def started(self, v):
        a = self.arena
        if a is not None:
            a.started = v

    def _near(self):
        from .settings import ROOM
        if self.arena is not None:
            return ROOM
        ps = [p.pos for p in getattr(self.world, "players", []) if not getattr(p, "dead", False)]
        if not ps:
            return ROOM
        r = pygame.Rect(int(ps[0].x), int(ps[0].y), 1, 1)
        for q in ps[1:]:
            r.union_ip(pygame.Rect(int(q.x), int(q.y), 1, 1))
        return r.inflate(1800, 1200)

    @property
    def obstacles(self):
        """Walls near the action (the arena in a fight, else round the players) - for code that wants 'the room's'."""
        if self._obs is not None:
            return self._obs
        lv = getattr(self.world, "level", None)
        return lv.solids_near(self._near(), walker=False) if lv is not None else []

    @obstacles.setter
    def obstacles(self, v):
        self._obs = list(v)

    @property
    def walls(self):
        return self.obstacles

    @property
    def pits(self):
        lv = getattr(self.world, "level", None)
        if lv is None or self._obs is not None:
            return []
        near = self._near()
        out = []
        for ty in range(max(0, near.top // TILE), min(lv.h, near.bottom // TILE + 1)):
            for tx in range(max(0, near.left // TILE), min(lv.w, near.right // TILE + 1)):
                if lv.grid[ty * lv.w + tx] == PIT:
                    out.append(lv.tile_rect(tx, ty))
        return out

    @pits.setter
    def pits(self, v):
        pass

    def blockers(self):
        return self.obstacles + self.pits


class ArenaRoom:
    """A stand-alone one-screen arena off the map: Ali's final fight."""

    def __init__(self, kind="final"):
        from .settings import BASE_ROOM
        self.kind = kind
        self.gx = self.gy = 99
        self.size = BASE_ROOM
        self.cleared = False
        self.started = False
        self.visited = True
        self.pickups = []
        self.interactables = []
        self.obstacles = []
        self.walls = []
        self.pits = []
        self.doors = {}
        self.locked = set()
        self.bg = None
        self.waves_left = 0
        self.trickle = 0
        self.group_claims = {}

    def blockers(self):
        return self.obstacles + self.pits


class FlowField:
    """Distances (in steps) to the nearest goal over walkable tiles inside a window; dir() points downhill."""

    def __init__(self, tmap, goals, window):
        self.m = tmap
        tw, th = tmap.w, tmap.h
        x0 = max(0, window.left // TILE)
        y0 = max(0, window.top // TILE)
        x1 = min(tw, (window.right + TILE - 1) // TILE)
        y1 = min(th, (window.bottom + TILE - 1) // TILE)
        self.x0, self.y0, self.ww, self.wh = x0, y0, max(0, x1 - x0), max(0, y1 - y0)
        self.d = array("i", [-1]) * (self.ww * self.wh)
        q = deque()
        for g in goals:
            gx, gy = int(g[0]) // TILE - x0, int(g[1]) // TILE - y0
            if 0 <= gx < self.ww and 0 <= gy < self.wh and tmap.walkable(gx + x0, gy + y0):
                i = gy * self.ww + gx
                if self.d[i] < 0:
                    self.d[i] = 0
                    q.append((gx, gy))
        d, ww, wh = self.d, self.ww, self.wh
        walk = tmap.walkable
        while q:
            x, y = q.popleft()
            nd = d[y * ww + x] + 1
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < ww and 0 <= ny < wh:
                    j = ny * ww + nx
                    if d[j] < 0 and walk(nx + x0, ny + y0):
                        d[j] = nd
                        q.append((nx, ny))

    def dist(self, pos):
        x, y = int(pos[0]) // TILE - self.x0, int(pos[1]) // TILE - self.y0
        if 0 <= x < self.ww and 0 <= y < self.wh:
            return self.d[y * self.ww + x]
        return -1

    def dir(self, pos):
        """Unit vector toward the neighbouring tile closest to a goal (8-way, no corner cutting); None when pos is
        outside the field or unreachable."""
        x, y = int(pos[0]) // TILE - self.x0, int(pos[1]) // TILE - self.y0
        ww, wh, d = self.ww, self.wh, self.d
        if not (0 <= x < ww and 0 <= y < wh):
            return None
        here = d[y * ww + x]
        if here < 0:
            return None
        if here == 0:
            return None

        def at(nx, ny):
            if 0 <= nx < ww and 0 <= ny < wh:
                return d[ny * ww + nx]
            return -1
        best, bd = None, here
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            v = at(x + dx, y + dy)
            if v < 0:
                continue
            if dx and dy:
                if at(x + dx, y) < 0 or at(x, y + dy) < 0:
                    continue  # no cutting a wall corner
                v -= 0.5  # a diagonal covers more ground: prefer it on a tie
            if v < bd:
                best, bd = (dx, dy), v
        if best is None:
            return None
        tgt = V((x + self.x0 + best[0]) * TILE + TILE / 2, (y + self.y0 + best[1]) * TILE + TILE / 2)
        v = tgt - V(pos)
        if v.length_squared() < 1:
            return V(best).normalize()
        return v.normalize()


class TileMap:
    def __init__(self, tw, th):
        self.w, self.h = tw, th
        self.grid = bytearray(tw * th)
        self.zid = array("h", [-1]) * (tw * th)
        self.zones = []
        self.rect = pygame.Rect(0, 0, tw * TILE, th * TILE)
        self._cache = {}
        self._home = {}  # zone id -> FlowField to its centre
        self.dirty = set()  # chunks whose art must be redrawn (gates opened / shut)

    # ------------------------------------------------------------------ grid
    def get(self, tx, ty):
        if 0 <= tx < self.w and 0 <= ty < self.h:
            return self.grid[ty * self.w + tx]
        return VOID

    def set(self, tx, ty, kind):
        if 0 <= tx < self.w and 0 <= ty < self.h:
            self.grid[ty * self.w + tx] = kind
            self.invalidate(tx, ty)

    def kind_at(self, px):
        return self.get(int(px[0]) // TILE, int(px[1]) // TILE)

    def zone_at(self, px):
        tx, ty = int(px[0]) // TILE, int(px[1]) // TILE
        if 0 <= tx < self.w and 0 <= ty < self.h:
            i = self.zid[ty * self.w + tx]
            if i >= 0:
                return self.zones[i]
        return None

    @staticmethod
    def solid_tile(kind, walker=True):
        return kind in (VOID, WALL, GATE) or (walker and kind == PIT)

    def walkable(self, tx, ty):
        return not self.solid_tile(self.get(tx, ty))

    def tile_rect(self, tx, ty):
        return pygame.Rect(tx * TILE, ty * TILE, TILE, TILE)

    # ------------------------------------------------------------------ solids
    def invalidate(self, tx, ty):
        c = (tx // CHUNK, ty // CHUNK)
        if self._cache:
            self._cache.pop((c[0], c[1], True), None)
            self._cache.pop((c[0], c[1], False), None)
        self.dirty.add(c)  # the drawn chunk is stale too
        if self._home:
            self._home.clear()

    def _chunk_solids(self, cx, cy, walker):
        key = (cx, cy, walker)
        got = self._cache.get(key)
        if got is not None:
            return got
        out = []
        solid = self.solid_tile
        for ty in range(cy * CHUNK, min(self.h, (cy + 1) * CHUNK)):
            run0 = None
            row = ty * self.w
            x1 = min(self.w, (cx + 1) * CHUNK)
            for tx in range(cx * CHUNK, x1 + 1):
                s = tx < x1 and solid(self.grid[row + tx], walker)
                if s and run0 is None:
                    run0 = tx
                elif not s and run0 is not None:
                    out.append(pygame.Rect(run0 * TILE, ty * TILE, (tx - run0) * TILE, TILE))
                    run0 = None
        self._cache[key] = out
        return out

    def solids_near(self, rect, walker=True):
        """Solid tiles (walls, gates, void; pits too for walkers) round `rect`, as merged row runs."""
        span = CHUNK * TILE
        cx0, cy0 = max(0, rect.left // span), max(0, rect.top // span)
        cx1 = min((self.w - 1) // CHUNK, rect.right // span)
        cy1 = min((self.h - 1) // CHUNK, rect.bottom // span)
        out = []
        for cy in range(cy0, cy1 + 1):
            for cx in range(cx0, cx1 + 1):
                out.extend(self._chunk_solids(cx, cy, walker))
        return out

    # ------------------------------------------------------------------ sight
    def line_clear(self, a, b, walker=False):
        """No wall / gate / void tile between a and b (pits don't block sight; walker=True: they do). Grid walk
        (Amanatides-Woo)."""
        x, y = int(a[0]) // TILE, int(a[1]) // TILE
        ex, ey = int(b[0]) // TILE, int(b[1]) // TILE
        dx, dy = b[0] - a[0], b[1] - a[1]
        sx = 1 if dx > 0 else -1
        sy = 1 if dy > 0 else -1
        inf = float("inf")
        tdx = abs(TILE / dx) if dx else inf
        tdy = abs(TILE / dy) if dy else inf
        nx = ((x + (sx > 0)) * TILE - a[0]) / dx if dx else inf
        ny = ((y + (sy > 0)) * TILE - a[1]) / dy if dy else inf
        for _ in range(abs(ex - x) + abs(ey - y) + 1):
            if self.solid_tile(self.get(x, y), walker):
                return False
            if x == ex and y == ey:
                return True
            if nx < ny:
                nx += tdx
                x += sx
            else:
                ny += tdy
                y += sy
        return not self.solid_tile(self.get(ex, ey), walker)

    # ------------------------------------------------------------------ spots
    def spot_free(self, p, margin=0, walker=True):
        for q in (p, (p[0] - margin, p[1]), (p[0] + margin, p[1]), (p[0], p[1] - margin), (p[0], p[1] + margin)):
            if self.solid_tile(self.kind_at(q), walker):
                return False
        return True

    def free_point(self, rect, margin=40, avoid=None, avoid_dist=0, rng=random, tries=60):
        """A random walkable point in rect, `margin` px clear of solid tiles (and avoid_dist from avoid)."""
        best = None
        for _ in range(tries):
            p = V(rng.uniform(rect.left + 4, rect.right - 4), rng.uniform(rect.top + 4, rect.bottom - 4))
            if not self.spot_free(p, margin):
                continue
            if avoid is not None and p.distance_to(avoid) < avoid_dist:
                best = best or p
                continue
            return p
        if best is not None:
            return best
        c = V(rect.center)
        cands = [V(tx * TILE + TILE / 2, ty * TILE + TILE / 2)
                 for ty in range(max(0, rect.top // TILE), min(self.h, rect.bottom // TILE + 1))
                 for tx in range(max(0, rect.left // TILE), min(self.w, rect.right // TILE + 1))
                 if self.walkable(tx, ty)]
        return min(cands, key=lambda q: q.distance_squared_to(c)) if cands else c

    # ------------------------------------------------------------------ paths
    def flow(self, goals, window):
        return FlowField(self, goals, window)

    def home_flow(self, zone):
        """A cached flow field over the whole map toward the zone's centre (enemies walking home)."""
        f = self._home.get(zone.id)
        if f is None:
            goal = self.free_point(zone.rect.inflate(-40, -40), 20, rng=random.Random(zone.id))
            f = self._home[zone.id] = FlowField(self, [goal], self.rect)
        return f

    # ------------------------------------------------------------------ gates
    def set_gate(self, zone, open_):
        zone.gate_open = bool(open_)
        for tx, ty in zone.gates:
            self.set(tx, ty, FLOOR if open_ else GATE)

    # ------------------------------------------------------------------ net
    def encode(self):
        out = []
        g = self.grid
        i, n = 0, len(g)
        while i < n:
            k = g[i]
            j = i
            while j < n and g[j] == k:
                j += 1
            out.append(chr(97 + k) + str(j - i))
            i = j
        return "".join(out)

    @staticmethod
    def decode(tw, th, s):
        m = TileMap(tw, th)
        i = 0
        for k, cnt in re.findall(r"([a-z])(\d+)", s):
            c = int(cnt)
            m.grid[i:i + c] = bytes([ord(k) - 97]) * c
            i += c
        return m

    def zone_rows(self):
        return [z.row() for z in self.zones]

    def load_zones(self, rows):
        self.zones = [Zone.from_row(r) for r in rows]
        self.zid = array("h", [-1]) * (self.w * self.h)
        for z in self.zones:
            self.paint_zone(z)

    def paint_zone(self, z):
        """Mark the zone's walkable tiles (and its gate tiles) with its id."""
        r = z.rect
        for ty in range(max(0, r.top // TILE), min(self.h, (r.bottom - 1) // TILE + 1)):
            for tx in range(max(0, r.left // TILE), min(self.w, (r.right - 1) // TILE + 1)):
                if self.grid[ty * self.w + tx] != VOID:
                    self.zid[ty * self.w + tx] = z.id
