"""Isaac-style floor layout: a grid of single-screen rooms with special rooms on dead ends."""
import random
from collections import deque
import pygame
from .settings import ROOM, ROOM_OUTER, WALL, DOOR_W

DIRS = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}
OPP = {"N": "S", "S": "N", "W": "E", "E": "W"}

REWARD_WEIGHTS = [("boon", 30), ("gold", 16), ("item", 15), ("heal", 9), ("essence", 9), ("weapon", 8),
                  ("key", 7), ("blank", 6)]


class Room:
    def __init__(self, gx, gy, kind="combat"):
        self.gx, self.gy = gx, gy
        self.kind = kind  # start | combat | boss | treasure | shop | shrine
        self.reward = None
        self.god = None
        self.doors = {}  # dir -> (gx, gy)
        self.locked = set()  # dirs locked with a key
        self.obstacles = []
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


def door_rect(d):
    cx, cy = ROOM.centerx, ROOM.centery
    if d == "N":
        return pygame.Rect(cx - DOOR_W // 2, ROOM_OUTER.top, DOOR_W, WALL)
    if d == "S":
        return pygame.Rect(cx - DOOR_W // 2, ROOM.bottom, DOOR_W, WALL)
    if d == "W":
        return pygame.Rect(ROOM_OUTER.left, cy - DOOR_W // 2, WALL, DOOR_W)
    return pygame.Rect(ROOM.right, cy - DOOR_W // 2, WALL, DOOR_W)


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
    return obs


def generate_floor(n_rooms, floor_index):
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
    specials = ["treasure", "shop", "shrine"]
    for c in dead:
        if not specials:
            break
        k = specials.pop(0)
        rooms[c].kind = k
        rooms[c].cleared = True
    normal = [c for c, r in rooms.items() if r.kind == "combat"]
    if specials and len(normal) > 3:
        c = random.choice(normal)
        rooms[c].kind = specials.pop(0)
        rooms[c].cleared = True
    # doors
    for c, r in rooms.items():
        for dname, (dx, dy) in DIRS.items():
            nc = (c[0] + dx, c[1] + dy)
            if nc in rooms:
                r.doors[dname] = nc
                if rooms[nc].kind == "treasure" and floor_index >= 1:
                    r.locked.add(dname)
    # rewards + obstacles
    names, weights = zip(*REWARD_WEIGHTS)
    combat = [r for r in rooms.values() if r.kind == "combat"]
    for r in combat:
        r.reward = random.choices(names, weights)[0]
        r.obstacles = make_obstacles(random.choice([0, 1, 2, 3, 3, 4, 5]))
    boons = [r for r in combat if r.reward == "boon"]
    for r in combat:
        if len(boons) >= 2:
            break
        if r.reward != "boon":
            r.reward = "boon"
            boons.append(r)
    for r in rooms.values():
        if r.reward == "boon":
            r.god = None  # rolled when the room is generated for the player
    return rooms
