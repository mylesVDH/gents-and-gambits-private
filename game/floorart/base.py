"""The base floor theme: today's look of every floor (floor checks in the floor's colours, brick ring walls, the old
pits / water / crates / gates / stairs, each floor's old furniture, grass, hedges, bushes and rocks outdoors).
Each floor's own theme subclasses it and overrides what it draws differently.

Every method draws into chunk surface `s`; `r` is the tile's rect on it (TILE px). `rng` is a fresh Random seeded
from the tile (tile methods) or from the zone plan (cover / decor / lights), so the art depends only on synced data."""
import math
from types import SimpleNamespace

import pygame

from .. import roomart
from .. import tilemap as T
from .common import shade


class Theme:
    ambient = None            # (r, g, b): the whole chunk is multiplied by it (dark floors), None: no tint
    void_rgb = (12, 10, 18)   # the chunk is filled with it first
    cover_pad = 16            # px a cover block may paint outside its tiles (shadows, tall tops)

    def __init__(self, world):
        fd = self.fd = world.floor_def
        self.floor_idx = world.floor_idx
        self._w = SimpleNamespace(floor_def=fd, floor_idx=self.floor_idx)  # for the roomart helpers
        self.key = roomart.floor_key(self._w)
        self.wall_rgb = fd.get("wall", (80, 60, 60))
        self.wall_dark = shade(self.wall_rgb, -28)
        self.wall_light = shade(self.wall_rgb, 30)
        self._bricks = {}

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def is_outdoor(zone):
        return zone is not None and getattr(zone, "style", "") == "outdoor"

    @staticmethod
    def zone_of(lv, tx, ty):
        if 0 <= tx < lv.w and 0 <= ty < lv.h:
            i = lv.zid[ty * lv.w + tx]
            if i >= 0:
                return lv.zones[i]
        return None

    def brick_tile(self, rgb):
        """One TILE square of brick wall in `rgb` (cached: every wall tile has the same pattern)."""
        s = self._bricks.get(rgb)
        if s is None:
            t = T.TILE
            s = pygame.Surface((t, t))
            s.fill(rgb)
            box = pygame.Rect(0, 0, t, t)
            for y in range(0, t, 20):
                off = 0 if (y // 20) % 2 else 20
                for x in range(-40 + off, t, 40):
                    pygame.draw.rect(s, self.wall_dark, pygame.Rect(x, y, 40, 20).clip(box), 1)
            self._bricks[rgb] = s
        return s

    # ------------------------------------------------------------------ tiles
    def void_bg(self, s, r, tx, ty, rng):
        """Outside every room and hall. The chunk is already filled with void_rgb."""

    def floor(self, s, r, zone, tx, ty, rng):
        t = r.width
        if self.is_outdoor(zone):  # grass
            g = (52, 96, 48) if (tx * 7 + ty * 3) % 5 else (60, 108, 54)
            s.fill(shade(g, rng.randint(-6, 6)), r)
            for _ in range(3):
                gx, gy = r.x + rng.randint(3, t - 4), r.y + rng.randint(4, t - 3)
                pygame.draw.line(s, (84, 140, 70), (gx, gy), (gx + rng.randint(-2, 2), gy - 5), 1)
            return
        fd = self.fd
        col = fd["floor"] if (tx // 2 + ty // 2) % 2 else fd["floor2"]
        s.fill(shade(col, rng.randint(-4, 4)), r)

    def wall(self, s, r, tx, ty, lv, rng):
        """A ring wall (round rooms and halls). Neighbours decide the face: a lit edge where FLOOR is below."""
        t = r.width
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if self.is_outdoor(self.zone_of(lv, tx + dx, ty + dy)):  # a hedge round the outdoor room
                s.fill((30, 66, 34), r)
                for _ in range(5):
                    pygame.draw.circle(s, (46, 98, 50), (r.x + rng.randint(4, t - 4), r.y + rng.randint(4, t - 4)),
                                       rng.randint(5, 9))
                return
        if self.key == "void":
            s.fill((6, 2, 12), r)
            if T.FLOOR in (lv.get(tx, ty + 1), lv.get(tx, ty - 1), lv.get(tx + 1, ty), lv.get(tx - 1, ty)):
                pygame.draw.rect(s, (255, 90, 200), r, 2)
            return
        s.blit(self.brick_tile((64, 30, 18) if self.key == "ballroom" else self.wall_rgb), r)
        if lv.get(tx, ty + 1) == T.FLOOR:  # the face toward the room below: a lit edge
            pygame.draw.line(s, self.wall_light, (r.x, r.bottom - 2), (r.right - 1, r.bottom - 2), 3)

    def pit(self, s, r, zone, rng):
        rim, edge, hole = roomart.PIT_STYLE.get(self.key, roomart.PIT_STYLE["classroom"])
        s.fill(edge, r)
        pygame.draw.rect(s, hole, r.inflate(-10, -10), border_radius=4)
        pygame.draw.rect(s, rim, r, 2)

    def water(self, s, r, lv, tx, ty, rng):
        t = r.width
        s.fill((36, 78, 150) if self.key != "storm" else (30, 80, 100), r)
        for i in range(2):
            wy = r.y + 10 + i * 16 + rng.randint(-2, 2)
            pygame.draw.arc(s, (110, 170, 230), (r.x + rng.randint(0, 10), wy, 20, 8), 0, math.pi, 1)
        for (dx, dy), edge in (((0, -1), (r.x, r.y, t, 4)), ((0, 1), (r.x, r.bottom - 4, t, 4)),
                               ((-1, 0), (r.x, r.y, 4, t)), ((1, 0), (r.right - 4, r.y, 4, t))):
            if lv.get(tx + dx, ty + dy) not in (T.WATER, T.BRIDGE):
                s.fill((150, 200, 240), edge)  # the bank

    def bridge(self, s, r, across):
        t = r.width
        s.fill((36, 78, 150), r)
        s.fill((120, 84, 50), r.inflate(0, -6) if across else r.inflate(-6, 0))
        for i in range(0, t, 8):
            if across:
                pygame.draw.line(s, (80, 54, 30), (r.x + i, r.y + 3), (r.x + i, r.bottom - 4), 2)
            else:
                pygame.draw.line(s, (80, 54, 30), (r.x + 3, r.y + i), (r.right - 4, r.y + i), 2)

    def crate(self, s, r, zone, rng):
        b = r.inflate(-4, -4)
        pygame.draw.rect(s, (0, 0, 0), b.move(2, 4), border_radius=3)
        pygame.draw.rect(s, (150, 106, 62), b, border_radius=3)
        pygame.draw.rect(s, (96, 64, 34), b, 3, border_radius=3)
        pygame.draw.line(s, (96, 64, 34), b.topleft, b.bottomright, 3)
        pygame.draw.line(s, (96, 64, 34), (b.right, b.top), (b.left, b.bottom), 3)

    def crack(self, s, r):
        """A wall with cracks: shoot it."""
        s.blit(self.brick_tile(self.wall_rgb), r)
        pts = [(r.x + 6, r.y + 4), (r.x + 16, r.y + 15), (r.x + 12, r.y + 24), (r.x + 24, r.bottom - 5)]
        pygame.draw.lines(s, (24, 18, 22), False, pts, 3)
        pygame.draw.line(s, (24, 18, 22), (r.x + 16, r.y + 15), (r.right - 6, r.y + 10), 2)

    def gate(self, s, r):
        t = r.width
        s.fill((30, 26, 34), r)
        for i in range(4, t, 10):
            pygame.draw.line(s, (150, 150, 160), (r.x + i, r.y + 2), (r.x + i, r.bottom - 2), 4)
        pygame.draw.rect(s, (200, 60, 60), r, 2)

    def stairs(self, s, r):
        t = r.width
        s.fill((40, 34, 50), r)
        for i in range(0, t, 8):
            pygame.draw.line(s, (120, 110, 140), (r.x, r.y + i), (r.right, r.y + i), 2)

    # ------------------------------------------------------------------ plan
    def cover(self, s, rect, zone, rng):
        """One prop block (WALL tiles inside a zone), `rect` in surface px. Base: each tile its floor's old furniture
        indoors, a bush or a rock outdoors."""
        t = T.TILE
        out = self.is_outdoor(zone)
        for y in range(rect.y, rect.bottom, t):
            for x in range(rect.x, rect.right, t):
                r = pygame.Rect(x, y, t, t)
                if not out:
                    roomart.draw_obstacle(s, r.inflate(-2, -2), self._w)
                elif rng.randrange(10) < 7:  # a bush
                    pygame.draw.circle(s, (0, 0, 0), (r.centerx + 3, r.centery + 6), 19)
                    pygame.draw.circle(s, (34, 84, 40), r.center, 20)
                    pygame.draw.circle(s, (54, 120, 58), (r.centerx - 5, r.centery - 5), 11)
                else:  # a rock
                    pygame.draw.ellipse(s, (0, 0, 0), r.inflate(-4, -10).move(2, 6))
                    pygame.draw.ellipse(s, (120, 118, 112), r.inflate(-4, -10))
                    pygame.draw.ellipse(s, (160, 158, 150), r.inflate(-16, -20).move(-3, -4))

    def decor(self, zone, lv, rng):
        """[Item] for one zone: wall decor, floor details, boss dressing. Base: none."""
        return []

    def lights(self, zone, lv, rng):
        """[(x, y, radius, rgb)] in map px for one zone. Base: none."""
        return []
