"""Isaac-style floor layout: a grid of single-screen rooms with special rooms on dead ends."""
import math
import random
from collections import deque
import pygame
from .settings import BASE_ROOM, set_room_size, ROOM, ROOM_OUTER, WALL, DOOR_W

DIRS = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}
OPP = {"N": "S", "S": "N", "W": "E", "E": "W"}

# upgrades are rarer than they used to be (boon 30 -> 14, item 15 -> 8, weapon 8 -> 5); more gold / healing instead
REWARD_WEIGHTS = [("boon", 14), ("gold", 22), ("xp", 4), ("heal", 11), ("essence", 10), ("weapon", 5),
                  ("key", 7), ("blank", 6)]
# special rooms beyond treasure / shop / shrine; a few of these are rolled onto every floor
EXTRA_ROOMS = ["shrine", "challenge", "sacrifice", "fountain", "armory"]


class Room:
    def __init__(self, gx, gy, kind="combat"):
        self.gx, self.gy = gx, gy
        self.kind = kind  # start | combat | boss | treasure | shop | shrine | challenge | sacrifice | fountain | armory
        self.reward = None
        self.god = None
        self.doors = {}  # dir -> (gx, gy)
        self.door_off = {}  # dir -> fraction along that wall (0.5 = centred); missing = centred. Combat rooms only.
        self.locked = set()  # dirs locked with a key
        self.obstacles = []     # everything solid: walls (room shape) + furniture; blocks walking AND bullets
        self.walls = []         # the part of obstacles that shapes the room (drawn as wall)
        self.pits = []          # holes: block walking (players, ground enemies), not bullets
        self.shape = "normal"
        self.size = BASE_ROOM   # outer size in px; deeper floors have bigger rooms
        self.cleared = kind not in ("combat", "boss")
        self.visited = False
        self.started = False
        self.pickups = []
        self.interactables = []
        self.waves_left = 0
        self.bg = None
        self.group_claims = {}  # pedestal group -> set of player ids that took one

    @property
    def pos(self):
        return (self.gx, self.gy)

    def blockers(self):
        """What stops a walker: solid obstacles and pits."""
        return self.obstacles + self.pits


def door_frac(room, d):
    """Where the door on side d sits along its wall (0.5 = the middle)."""
    return room.door_off.get(d, 0.5) if room is not None else 0.5


def _door_c(d, f):
    """The door's coordinate along its wall (x for N / S, y for W / E) at the current ROOM size."""
    if d in "NS":
        return ROOM.centerx if f == 0.5 else int(round(ROOM.left + f * ROOM.width))
    return ROOM.centery if f == 0.5 else int(round(ROOM.top + f * ROOM.height))


def door_rect(d, room=None):
    c = _door_c(d, door_frac(room, d))
    if d == "N":
        return pygame.Rect(c - DOOR_W // 2, ROOM_OUTER.top, DOOR_W, WALL)
    if d == "S":
        return pygame.Rect(c - DOOR_W // 2, ROOM.bottom, DOOR_W, WALL)
    if d == "W":
        return pygame.Rect(ROOM_OUTER.left, c - DOOR_W // 2, WALL, DOOR_W)
    return pygame.Rect(ROOM.right, c - DOOR_W // 2, WALL, DOOR_W)


def door_pos(d, room=None, inset=50):
    """The spot `inset` px inside the room, in front of the door on side d (where players are put)."""
    c = _door_c(d, door_frac(room, d))
    if d == "N":
        return pygame.math.Vector2(c, ROOM.top + inset)
    if d == "S":
        return pygame.math.Vector2(c, ROOM.bottom - inset)
    if d == "W":
        return pygame.math.Vector2(ROOM.left + inset, c)
    return pygame.math.Vector2(ROOM.right - inset, c)


def make_obstacles(kind):
    obs = []
    L, T, Wd, Hd = ROOM.left, ROOM.top, ROOM.width, ROOM.height

    def block(fx, fy, w=58, h=58):
        r = pygame.Rect(0, 0, w, h)
        r.center = (L + Wd * fx, T + Hd * fy)
        obs.append(r)

    if kind == 0:
        pass
    elif kind == 1:  # four pillars
        for fx in (0.22, 0.78):
            for fy in (0.27, 0.73):
                block(fx, fy, 70, 70)
    elif kind == 2:  # desk rows
        for fy in (0.3, 0.7):
            for fx in (0.2, 0.36, 0.64, 0.8):
                block(fx, fy, 120, 44)
    elif kind == 3:  # scattered
        n = random.randint(5, 9)
        tries = 0
        while len(obs) < n and tries < 200:
            tries += 1
            fx, fy = random.uniform(0.1, 0.9), random.uniform(0.15, 0.85)
            if abs(fx - 0.5) < 0.12 or abs(fy - 0.5) < 0.14:
                continue
            r = pygame.Rect(0, 0, random.choice([58, 58, 116]), 58)
            r.center = (L + Wd * fx, T + Hd * fy)
            if any(r.inflate(60, 60).colliderect(o) for o in obs):
                continue
            obs.append(r)
    elif kind == 4:  # corners
        for fx, fy in ((0.12, 0.2), (0.88, 0.2), (0.12, 0.8), (0.88, 0.8)):
            block(fx, fy, 110, 58)
            block(fx, fy + (0.13 if fy < 0.5 else -0.13), 58, 58)
    elif kind == 5:  # centre ring with gaps
        for fx, fy in ((0.38, 0.32), (0.62, 0.32), (0.38, 0.68), (0.62, 0.68)):
            block(fx, fy, 90, 50)
    elif kind == 6:  # lanes: four long walls, open in the middle
        for fy in (0.3, 0.7):
            for fx in (0.27, 0.73):
                block(fx, fy, 330, 30)
    elif kind == 7:  # L-shaped corners, open toward the middle
        for sx in (-1, 1):
            for sy in (-1, 1):
                cx, cy = 0.5 + sx * 0.3, 0.5 + sy * 0.27
                block(cx, cy, 190, 30)
                block(cx + sx * 0.068, cy - sy * 0.11, 30, 140)
    elif kind == 8:  # colonnade: two rows of pillars
        for fy in (0.27, 0.73):
            for fx in (0.14, 0.27, 0.4, 0.6, 0.73, 0.86):
                block(fx, fy, 44, 44)
    elif kind == 9:  # a big block in the middle, pillars around it
        block(0.5, 0.5, 260, 150)
        for fx, fy in ((0.2, 0.25), (0.8, 0.25), (0.2, 0.75), (0.8, 0.75)):
            block(fx, fy, 56, 56)
    elif kind == 10:  # zigzag walls
        for fx, fy in ((0.18, 0.24), (0.33, 0.42), (0.18, 0.6), (0.33, 0.78)):
            block(fx, fy, 150, 30)
            block(1 - fx, fy, 150, 30)
    elif kind == 11:  # U-shaped pockets on both sides, open toward the middle
        for sx in (-1, 1):
            x = 0.5 + sx * 0.33
            block(x, 0.5, 30, 230)
            block(x - sx * 0.055, 0.5 - 0.2, 130, 30)
            block(x - sx * 0.055, 0.5 + 0.2, 130, 30)
    elif kind == 12:  # broken cross around the middle
        for fx in (0.32, 0.68):
            block(fx, 0.5, 170, 30)
        for fy in (0.24, 0.76):
            block(0.5, fy, 30, 110)
        for fx, fy in ((0.15, 0.22), (0.85, 0.22), (0.15, 0.78), (0.85, 0.78)):
            block(fx, fy, 50, 50)
    elif kind == 13:  # diagonal steps from the corners
        for sx in (-1, 1):
            for sy in (-1, 1):
                for k in range(3):
                    block(0.5 + sx * (0.37 - 0.08 * k), 0.5 + sy * (0.33 - 0.09 * k), 60, 46)
    elif kind == 14:  # a ring of pillars around the middle
        for k in range(10):
            a = k * math.tau / 10  # none straight above / below the middle: the N / S doors stay clear
            block(0.5 + math.cos(a) * 0.27, 0.5 + math.sin(a) * 0.3, 54, 54)
    elif kind == 15:  # little maze: T-shaped walls
        for fx, fy, up in ((0.22, 0.3, 1), (0.78, 0.3, 1), (0.22, 0.7, -1), (0.78, 0.7, -1), (0.5, 0.25, 1),
                           (0.5, 0.75, -1)):
            block(fx, fy, 170, 28)
            block(fx, fy + up * 0.1, 28, 90)
    return obs


LAYOUTS = [0, 1, 2, 3, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
GRID = 20
_N8 = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


class DistanceField:
    """Steps from every free cell of the room (a 20 px grid; obstacles plus a margin are walls) to the nearest goal.
    dir(pos) points toward the neighbouring cell that is closer to a goal: the way around walls and desks."""

    def __init__(self, obstacles, goals, pad=22):
        cols, rows = ROOM.width // GRID, ROOM.height // GRID
        self.cols, self.rows = cols, rows
        blocked = bytearray(cols * rows)
        for o in obstacles:
            r = o.inflate(pad * 2, pad * 2)
            for cy in range(max(0, (r.top - ROOM.top) // GRID), min(rows, (r.bottom - ROOM.top) // GRID + 1)):
                for cx in range(max(0, (r.left - ROOM.left) // GRID), min(cols, (r.right - ROOM.left) // GRID + 1)):
                    if r.collidepoint(ROOM.left + cx * GRID + GRID // 2, ROOM.top + cy * GRID + GRID // 2):
                        blocked[cy * cols + cx] = 1
        inf = 1 << 30
        dist = [inf] * (cols * rows)
        q = deque()
        for g in goals:
            i = self.cell(g)
            if dist[i] != 0:
                dist[i] = 0
                q.append(i)
        while q:
            i = q.popleft()
            cx, cy = i % cols, i // cols
            nd = dist[i] + 1
            for dx, dy in _N8:
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < cols and 0 <= ny < rows:
                    j = ny * cols + nx
                    if blocked[j] or dist[j] <= nd:
                        continue
                    if dx and dy and (blocked[cy * cols + nx] or blocked[ny * cols + cx]):
                        continue  # no cutting corners
                    dist[j] = nd
                    q.append(j)
        self.dist = dist

    def cell(self, pos):
        cx = min(self.cols - 1, max(0, int((pos[0] - ROOM.left) // GRID)))
        cy = min(self.rows - 1, max(0, int((pos[1] - ROOM.top) // GRID)))
        return cy * self.cols + cx

    def dir(self, pos):
        """Unit vector toward a goal around the obstacles (None when already there / no way)."""
        i = self.cell(pos)
        best, bj = self.dist[i], None
        cx, cy = i % self.cols, i // self.cols
        for dx, dy in _N8:
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < self.cols and 0 <= ny < self.rows:
                j = ny * self.cols + nx
                if self.dist[j] < best:
                    best, bj = self.dist[j], j
        if bj is None:
            return None
        tx = ROOM.left + (bj % self.cols) * GRID + GRID / 2
        ty = ROOM.top + (bj // self.cols) * GRID + GRID / 2
        d = pygame.math.Vector2(tx - pos[0], ty - pos[1])
        return d.normalize() if d.length_squared() > 1e-6 else None


def layout_ok(obs, offs=None):
    """Every door is reachable from every other and there is no walled-off pocket enemies could spawn in.
    offs: where the doors sit along their walls (like Room.door_off); None = centred."""
    step, pad = 20, 22
    cols, rows = ROOM.width // step, ROOM.height // step

    # a cell is free when its centre isn't inside any obstacle grown by pad; each obstacle marks its own block of
    # cells (testing every cell against every obstacle took ~50 ms per floor in the big rooms)
    ox, oy = ROOM.left + step // 2, ROOM.top + step // 2
    grid = [[True] * cols for _ in range(rows)]
    for o in obs:
        r = o.inflate(pad * 2, pad * 2)
        x0, x1 = max(0, -(-(r.left - ox) // step)), min(cols, -(-(r.right - ox) // step))
        y0, y1 = max(0, -(-(r.top - oy) // step)), min(rows, -(-(r.bottom - oy) // step))
        if x1 > x0:
            blocked = [False] * (x1 - x0)
            for cy in range(y0, y1):
                grid[cy][x0:x1] = blocked
    total = sum(map(sum, grid))
    if offs:
        def cell(d, n):
            f = offs.get(d, 0.5)
            return n // 2 if f == 0.5 else min(n - 1, max(0, int(f * n)))
        cx_n, cx_s, cy_w, cy_e = cell("N", cols), cell("S", cols), cell("W", rows), cell("E", rows)
    else:
        cx_n = cx_s = cols // 2
        cy_w = cy_e = rows // 2
    starts = [(cx_n, 2), (cx_s, rows - 3), (2, cy_w), (cols - 3, cy_e)]
    if not all(grid[cy][cx] for cx, cy in starts):
        return False
    seen = {starts[0]}
    q = deque([starts[0]])
    while q:
        cx, cy = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < cols and 0 <= ny < rows and grid[ny][nx] and (nx, ny) not in seen:
                seen.add((nx, ny))
                q.append((nx, ny))
    return all(s in seen for s in starts) and len(seen) >= total * 0.97


def random_layout(offs=None):
    for _ in range(12):
        obs = make_obstacles(random.choice(LAYOUTS))
        if layout_ok(obs, offs):
            return obs
    obs = make_obstacles(1)
    return obs if layout_ok(obs, offs) else []


# --------------------------------------------------------------- room shapes (walls fill part of the room)
SHAPES = ["normal"] * 4 + ["small", "small", "hall", "tall", "plus", "lcorner", "pillar"]
_CW = 80  # half-width of the corridor kept open to every door


def _band_h(y0, y1, x=None):
    """A horizontal wall band with the N/S door corridor cut out (at x; None = the middle)."""
    cx = ROOM.centerx if x is None else x
    bands = [pygame.Rect(ROOM.left, y0, cx - _CW - ROOM.left, y1 - y0),
             pygame.Rect(cx + _CW, y0, ROOM.right - cx - _CW, y1 - y0)]
    return [b for b in bands if b.w > 0 and b.h > 0]


def _band_v(x0, x1, y0=None, y1=None, y=None):
    """A vertical wall band with the W/E door corridor cut out (at y; None = the middle)."""
    cy = ROOM.centery if y is None else y
    y0 = ROOM.top if y0 is None else y0
    y1 = ROOM.bottom if y1 is None else y1
    bands = [pygame.Rect(x0, y0, x1 - x0, cy - _CW - y0), pygame.Rect(x0, cy + _CW, x1 - x0, y1 - cy - _CW)]
    return [b for b in bands if b.w > 0 and b.h > 0]


def roll_door_offs():
    """A fraction along each wall for every door of a combat room: uniform in [0.25, 0.75], kept so the door's
    corridor stays at least 40 px inside the room's corners (uses the current ROOM size)."""
    offs = {}
    for d in "NSWE":
        n = ROOM.width if d in "NS" else ROOM.height
        lo = max(0.25, math.ceil((_CW + 40) / n * 100) / 100)
        hi = min(0.75, math.floor((1 - (_CW + 40) / n) * 100) / 100)
        offs[d] = round(random.uniform(lo, hi), 2) if hi > lo else 0.5
    return offs


def shape_walls(shape, offs=None):
    """The walls of a room shape; every door corridor is cut at the door's position (offs like Room.door_off)."""
    L, T, R, B = ROOM.left, ROOM.top, ROOM.right, ROOM.bottom
    cx, cy = ROOM.centerx, ROOM.centery
    dx = {d: _door_c(d, (offs or {}).get(d, 0.5)) for d in "NSWE"}  # N / S: x of the door, W / E: y of the door
    if shape == "small":  # a smaller room in the middle
        inner = ROOM.inflate(-random.choice([300, 380, 440]), -random.choice([150, 190]))
        return (_band_h(T, inner.top, dx["N"]) + _band_h(inner.bottom, B, dx["S"])
                + _band_v(L, inner.left, inner.top, inner.bottom, dx["W"])
                + _band_v(inner.right, R, inner.top, inner.bottom, dx["E"]))
    if shape == "hall":  # a long, low hall
        half = random.choice([130, 150])
        return _band_h(T, cy - half, dx["N"]) + _band_h(cy + half, B, dx["S"])
    if shape == "tall":  # a narrow, tall hall
        half = random.choice([260, 320])
        return _band_v(L, cx - half, y=dx["W"]) + _band_v(cx + half, R, y=dx["E"])
    if shape == "plus":  # the corners are walled off
        w, h = int(ROOM.width * 0.3), int(ROOM.height * 0.3)
        return [pygame.Rect(L, T, w, h), pygame.Rect(R - w, T, w, h), pygame.Rect(L, B - h, w, h),
                pygame.Rect(R - w, B - h, w, h)]
    if shape == "lcorner":  # one corner walled off: an L-shaped room
        w, h = int(ROOM.width * 0.42), int(ROOM.height * 0.37)
        x = L if random.random() < 0.5 else R - w
        y = T if random.random() < 0.5 else B - h
        return [pygame.Rect(x, y, w, h)]
    if shape == "pillar":  # a big pillar in the middle
        r = pygame.Rect(0, 0, random.choice([340, 400]), random.choice([180, 220]))
        r.center = (cx, cy)
        return [r]
    return []


def random_pits():
    """Holes in the floor: they block walking, not bullets."""
    L, T, W, H = ROOM.left, ROOM.top, ROOM.width, ROOM.height
    kind = random.choice(["twin", "center", "strips", "scatter", "scatter"])
    pits = []

    def pit(fx, fy, w, h):
        r = pygame.Rect(0, 0, w, h)
        r.center = (int(L + W * fx), int(T + H * fy))
        pits.append(r)
    if kind == "twin":
        for fx in (0.25, 0.75):
            pit(fx, 0.5, 150, 110)
    elif kind == "center":
        pit(0.5, 0.5, 240, 130)
    elif kind == "strips":
        for fy in (0.27, 0.73):
            pit(0.3, fy, 230, 46)
            pit(0.7, fy, 230, 46)
    else:
        for _ in range(random.randint(3, 4)):
            for _t in range(30):
                fx, fy = random.uniform(0.15, 0.85), random.uniform(0.2, 0.8)
                if abs(fx - 0.5) < 0.1 or abs(fy - 0.5) < 0.12:
                    continue
                r = pygame.Rect(0, 0, random.choice([90, 110, 130]), random.choice([70, 90]))
                r.center = (int(L + W * fx), int(T + H * fy))
                if not any(r.inflate(70, 70).colliderect(o) for o in pits):
                    pits.append(r)
                    break
    return pits


def build_room(r, shaped=True, pits=True, offs=None):
    """A combat room's geometry: a shape (walls), furniture and maybe pits - all doors (at offs, like
    Room.door_off; None = centred) stay connected. False when no shape worked and the plain fallback was used."""
    for _ in range(16):
        shape = random.choice(SHAPES) if shaped else "normal"
        walls = shape_walls(shape, offs)
        furn = [o for o in random_layout(offs) if not any(o.inflate(50, 50).colliderect(w) for w in walls)]
        holes = random_pits() if (pits and random.random() < 0.45) else []
        holes = [p for p in holes if not any(p.inflate(40, 40).colliderect(x) for x in walls + furn)]
        if layout_ok(walls + furn + holes, offs):
            r.shape, r.walls, r.obstacles, r.pits = shape, walls, walls + furn, holes
            return True
    r.shape, r.walls, r.obstacles, r.pits = "normal", [], random_layout(offs), []
    return False


def generate_floor(n_rooms, floor_index, size=None, boss_size=None, treasure=True, door_offsets=True):
    """size: every room's size on this floor (boss_size for its boss room); geometry is built at that size.
    door_offsets: combat rooms get doors that sit anywhere along their wall (False: all centred)."""
    for _attempt in range(300):
        cells = {(0, 0)}
        order = [(0, 0)]
        guard = 0
        while len(cells) < n_rooms and guard < 3000:
            guard += 1
            c = random.choice(order)
            d = random.choice(list(DIRS.values()))
            nc = (c[0] + d[0], c[1] + d[1])
            if nc in cells or abs(nc[0]) > 7 or abs(nc[1]) > 5:  # room for the bigger floors
                continue
            nb = sum((nc[0] + dx, nc[1] + dy) in cells for dx, dy in DIRS.values())
            if nb > 1:
                continue
            cells.add(nc)
            order.append(nc)
        if len(cells) < n_rooms:
            continue
        dead = [c for c in cells if c != (0, 0) and
                sum((c[0] + dx, c[1] + dy) in cells for dx, dy in DIRS.values()) == 1]
        if len(dead) < 3:
            continue
        break
    # distances from start
    dist = {(0, 0): 0}
    q = deque([(0, 0)])
    while q:
        c = q.popleft()
        for dx, dy in DIRS.values():
            nc = (c[0] + dx, c[1] + dy)
            if nc in cells and nc not in dist:
                dist[nc] = dist[c] + 1
                q.append(nc)
    rooms = {c: Room(*c) for c in cells}
    rooms[(0, 0)].kind = "start"
    rooms[(0, 0)].cleared = True
    dead.sort(key=lambda c: dist[c], reverse=True)
    boss = dead.pop(0)
    rooms[boss].kind = "boss"
    rooms[boss].cleared = False
    random.shuffle(dead)
    # a treasure room on a floor's first and last subfloor (treasure=False for the middle one)
    # every subfloor has a shop; the shrine (slots) is one of the extras now, like the challenge room
    specials = ["treasure"] * bool(treasure) + ["shop"] + random.sample(EXTRA_ROOMS, 2)
    for c in dead:
        if not specials:
            break
        k = specials.pop(0)
        rooms[c].kind = k
        rooms[c].cleared = k != "challenge"  # the challenge room is a fight
    normal = [c for c, r in rooms.items() if r.kind == "combat"]
    random.shuffle(normal)
    while specials and len(normal) > 4:
        c = normal.pop()
        k = specials.pop(0)
        rooms[c].kind = k
        rooms[c].cleared = k != "challenge"
    # doors
    for c, r in rooms.items():
        for dname, (dx, dy) in DIRS.items():
            nc = (c[0] + dx, c[1] + dy)
            if nc in rooms:
                r.doors[dname] = nc
                if rooms[nc].kind == "treasure" and floor_index >= 1:
                    r.locked.add(dname)
    # sizes
    for r in rooms.values():
        r.size = tuple(boss_size or size or BASE_ROOM) if r.kind == "boss" else tuple(size or BASE_ROOM)
    # rewards + obstacles (built at the room's own size)
    names, weights = zip(*REWARD_WEIGHTS)
    combat = [r for r in rooms.values() if r.kind == "combat"]
    for r in combat:
        r.reward = random.choices(names, weights)[0]
        set_room_size(r.size)
        r.door_off = {}
        if door_offsets:  # a shape that can't be built round the rolled doors: roll the doors again, then centre them
            for _try in range(3):
                offs = roll_door_offs()
                if build_room(r, offs=offs):
                    r.door_off = offs
                    break
            else:
                build_room(r)
        else:
            build_room(r)
    for r in rooms.values():
        if r.kind == "challenge":
            set_room_size(r.size)
            build_room(r)
    set_room_size(rooms[(0, 0)].size)
    boons = [r for r in combat if r.reward == "boon"]
    for r in combat:
        if len(boons) >= 1:  # at least one upgrade room per subfloor (used to be two)
            break
        if r.reward != "boon":
            r.reward = "boon"
            boons.append(r)
    for r in rooms.values():
        if r.reward == "boon":
            r.god = None  # rolled when the room is generated for the player
    return rooms
