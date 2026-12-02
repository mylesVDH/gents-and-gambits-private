"""Floor 1, the Classroom: a school after the bell (canvas boards Main, Tiles, Props, RoomClassroom, RoomHallway,
RoomSchoolyard, RoomBoss).

Warm oak classrooms with a chalkboard and dusk windows, linoleum hallways lined with lockers, a library, a cafeteria,
a gym with bell-red court lines, a schoolyard with an asphalt court, a janitor's closet (the secret room) and the
auditorium (boss rooms): a stage with red curtains, chairs pushed to the sides and an aisle to the stage.
Floors stay low in contrast so bullets and enemies read first."""
import math
import random

import pygame

from .. import tilemap as T
from . import base
from .common import shade, shadow
from .plan import DETAIL, PROP, WALL_DECOR, Item

R = pygame.Rect
TL = T.TILE

# palette (board Main), floors a touch darker than the swatches so shots stay readable
OAK, OAK_D, OAK_LINE = (132, 86, 52), (104, 68, 42), (110, 70, 42)
LIB, LIB_LINE = (110, 72, 46), (88, 56, 34)
STAGE_WOOD = (122, 80, 48)
LINO, LINO2, LINO_LINE = (172, 165, 147), (161, 154, 137), (148, 141, 124)
SAGE, CREAM, CHALK, CHALK_FRAME = (79, 122, 107), (226, 214, 186), (47, 74, 58), (138, 98, 60)
LOCKER, LOCKER_D, LOCKER_L = (63, 111, 143), (44, 80, 106), (92, 140, 170)
BELL, DUSK = (200, 85, 61), (255, 217, 143)
MAPLE, MAPLE_LINE = (186, 140, 84), (168, 124, 72)
CAFE, CAFE_LINE = (178, 175, 165), (163, 160, 150)
ASPHALT, ASPHALT_D = (72, 72, 82), (62, 62, 72)
GRASS, GRASS2, BLADE = (72, 126, 62), (66, 118, 58), (92, 150, 78)
CONCRETE = (96, 96, 104)
CAP, CAP_EDGE = (40, 35, 48), (60, 53, 70)
PAPER, CHALK_LINE = (236, 230, 214), (210, 214, 200)
HEDGE, HEDGE_L = (40, 86, 46), (56, 112, 60)

WOOD_LOOKS = ("classroom", "library", "auditorium")


def _seeded(fn, seed):
    """A draw(s, off) that runs fn(s, off, rng) with the same rng every time (chunks redraw)."""
    def draw(s, off):
        fn(s, off, random.Random(seed))
    return draw


def ztiles(zone):
    r = zone.rect
    return R(r.x // TL, r.y // TL, r.w // TL, r.h // TL)


def face(s, r, top, front, depth, radius=3):
    """A prop seen from above with a little front face: `top` colour, the bottom `depth` px in `front`."""
    pygame.draw.rect(s, front, r, border_radius=radius)
    pygame.draw.rect(s, top, R(r.x, r.y, r.w, max(1, r.h - depth)), border_radius=radius)


# ---------------------------------------------------------------------------------------------------- props
def desk_chair(s, r):
    """Student desk with its blue chair below, in one tile."""
    d = R(r.x + 6, r.y + 3, r.w - 12, 19)
    shadow(s, d, 3, 4, 70)
    face(s, d, (196, 150, 96), (150, 106, 64), 4)
    pygame.draw.line(s, (220, 182, 130), (d.x + 3, d.y + 3), (d.right - 4, d.y + 3), 2)
    c = R(r.x + 13, r.y + 25, r.w - 26, 11)
    shadow(s, c, 2, 3, 60)
    face(s, c, LOCKER, LOCKER_D, 3, 2)


def teacher_desk(s, r, rng):
    d = r.inflate(-8, -10)
    shadow(s, d, 4, 6, 80)
    face(s, d, (112, 74, 46), (82, 52, 32), 6)
    p = R(d.x + 10 + rng.randrange(max(1, d.w // 3)), d.y + 5, 16, 11)
    pygame.draw.rect(s, PAPER, p)
    pygame.draw.circle(s, BELL, (d.right - 14, d.y + 10), 5)
    pygame.draw.line(s, (60, 110, 50), (d.right - 14, d.y + 5), (d.right - 12, d.y + 2), 2)


def _shelf_h(w, h, rng, books=True):
    """A bookshelf seen from the front, w x h px (horizontal)."""
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(s, (88, 58, 36), s.get_rect(), border_radius=2)
    rows = max(1, (h - 6) // 15)
    rh = (h - 6) // rows
    cols = [(178, 70, 56), (64, 110, 150), (210, 176, 76), (88, 140, 96), (150, 96, 150), (230, 222, 200)]
    for i in range(rows):
        y = 3 + i * rh
        pygame.draw.rect(s, (54, 34, 22), (3, y, w - 6, rh - 2))
        x = 5
        while x < w - 7:
            bw = rng.randint(3, 6)
            if books:
                bh = rng.randint(rh - 8, rh - 3)
                pygame.draw.rect(s, rng.choice(cols), (x, y + rh - 2 - bh, bw, bh))
            else:  # closet shelves: cans and bottles
                bh = rng.randint(6, max(7, rh - 5))
                pygame.draw.rect(s, rng.choice(((150, 150, 160), (200, 190, 70), (90, 140, 200))), (x, y + rh - 2 - bh, bw + 2, bh), border_radius=2)
                bw += 3
            x += bw + rng.choice((0, 0, 1, 2))
    return s


def bookshelf(s, r, rng, books=True):
    b = r.inflate(-4, -6)
    shadow(s, b, 4, 6, 80)
    if b.h > b.w:
        img = pygame.transform.rotate(_shelf_h(b.h, b.w, rng, books), 90)
    else:
        img = _shelf_h(b.w, b.h, rng, books)
    s.blit(img, b)


def globe(s, r):
    cx, cy = r.centerx, r.centery
    pygame.draw.ellipse(s, (0, 0, 0), (cx - 9, cy + 8, 22, 8))
    pygame.draw.rect(s, (90, 70, 40), (cx - 2, cy + 4, 4, 10))
    pygame.draw.circle(s, (210, 170, 70), (cx, cy - 2), 13, 2)
    pygame.draw.circle(s, (78, 140, 200), (cx, cy - 2), 11)
    pygame.draw.circle(s, (96, 160, 90), (cx - 4, cy - 5), 4)
    pygame.draw.circle(s, (96, 160, 90), (cx + 4, cy + 2), 3)


def cafe_table(s, r, rng):
    vert = r.h > r.w
    b = r.inflate(-6, -6)
    shadow(s, b, 4, 6, 70)
    bench = (140, 150, 162)
    if vert:
        pygame.draw.rect(s, bench, (b.x, b.y + 2, 6, b.h - 4), border_radius=2)
        pygame.draw.rect(s, bench, (b.right - 6, b.y + 2, 6, b.h - 4), border_radius=2)
        top = R(b.x + 9, b.y, b.w - 18, b.h)
    else:
        pygame.draw.rect(s, bench, (b.x + 2, b.y, b.w - 4, 6), border_radius=2)
        pygame.draw.rect(s, bench, (b.x + 2, b.bottom - 6, b.w - 4, 6), border_radius=2)
        top = R(b.x, b.y + 9, b.w, b.h - 18)
    face(s, top, (222, 222, 214), (170, 172, 168), 3)
    n = max(1, (max(top.w, top.h) // TL) * 2)
    for i in range(n):
        if rng.random() < 0.55:
            c = rng.choice(((212, 180, 80), (110, 160, 90), (200, 110, 80)))
            if vert:
                pygame.draw.rect(s, c, (top.x + 3, top.y + 4 + i * (top.h // n), top.w - 6, 10), border_radius=2)
            else:
                pygame.draw.rect(s, c, (top.x + 4 + i * (top.w // n), top.y + 3, 12, top.h - 6), border_radius=2)


def vending(s, r):
    b = r.inflate(-6, -4)
    shadow(s, b, 4, 6, 80)
    face(s, b, BELL, (150, 60, 44), 5)
    vert = b.h >= b.w
    g = R(b.x + 5, b.y + 5, b.w - 10 - (8 if not vert else 0), b.h - 18 if vert else b.h - 12)
    pygame.draw.rect(s, (36, 40, 52), g, border_radius=2)
    for i in range(6):
        pygame.draw.rect(s, ((230, 200, 80), (110, 180, 90), (230, 230, 230))[i % 3],
                         (g.x + 3 + (i % 3) * 7, g.y + 4 + (i // 3) * 8, 5, 5))
    pygame.draw.rect(s, (250, 246, 230), (b.right - 9, b.y + 6, 4, 8))


def lockers(s, r):
    b = r.inflate(-2, -6)
    shadow(s, b, 3, 5, 70)
    vert = b.h > b.w
    face(s, b, LOCKER, LOCKER_D, 4, 2)
    n = max(1, (b.h if vert else b.w) // 20)
    step = (b.h if vert else b.w) / n
    for i in range(1, n):
        if vert:
            y = int(b.y + i * step)
            pygame.draw.line(s, LOCKER_D, (b.x, y), (b.right - 1, y), 2)
        else:
            x = int(b.x + i * step)
            pygame.draw.line(s, LOCKER_D, (x, b.y), (x, b.bottom - 1), 2)
    for i in range(n):
        if vert:
            y = int(b.y + i * step)
            pygame.draw.rect(s, LOCKER_L, (b.x + 4, y + 4, b.w - 12, 2))
        else:
            x = int(b.x + i * step)
            pygame.draw.rect(s, LOCKER_L, (x + 4, b.y + 5, int(step) - 8, 2))
            pygame.draw.rect(s, (220, 224, 230), (x + int(step) - 6, b.y + b.h // 2, 2, 5))


def tree(s, r):
    cx, cy = r.center
    pygame.draw.ellipse(s, (0, 0, 0), (cx - 16, cy + 6, 40, 16))
    pygame.draw.circle(s, (38, 92, 46), (cx, cy - 2), 19)
    pygame.draw.circle(s, (52, 112, 58), (cx - 6, cy - 7), 10)
    pygame.draw.circle(s, (52, 112, 58), (cx + 7, cy - 1), 8)


def bench(s, r):
    b = r.inflate(-8, -22) if r.w >= r.h else r.inflate(-22, -8)
    shadow(s, b, 3, 5, 70)
    face(s, b, (150, 104, 62), (110, 74, 42), 3, 2)
    if b.w >= b.h:
        pygame.draw.line(s, (120, 82, 48), (b.x + 2, b.centery - 1), (b.right - 3, b.centery - 1), 1)
    else:
        pygame.draw.line(s, (120, 82, 48), (b.centerx - 1, b.y + 2), (b.centerx - 1, b.bottom - 3), 1)


def shed(s, r):
    b = r.inflate(-6, -6)
    shadow(s, b, 5, 7, 90)
    face(s, b, (128, 84, 52), (92, 58, 34), 7, 2)
    for y in range(b.y + 8, b.bottom - 8, 12):
        pygame.draw.line(s, (100, 64, 38), (b.x + 2, y), (b.right - 3, y), 2)


def vault_box(s, r):
    b = r.inflate(-8, -8)
    shadow(s, b, 3, 5, 70)
    for i, c in enumerate(((176, 132, 80), (196, 150, 96), (214, 172, 114))):
        pygame.draw.rect(s, c, b.inflate(-i * 6, -i * 6), border_radius=4)
    pygame.draw.rect(s, (60, 100, 150), (b.x + 6, b.y + 6, b.w - 12, 6), border_radius=2)


def bleachers(s, r):
    b = r.inflate(-4, -4)
    shadow(s, b, 4, 6, 80)
    vert = b.h > b.w
    steps = 3
    for i in range(steps):
        c = shade((150, 156, 166), -i * 18)
        if vert:
            w = b.w // steps
            pygame.draw.rect(s, c, (b.x + i * w, b.y, w + (b.w - w * steps if i == steps - 1 else 0), b.h))
        else:
            h = b.h // steps
            pygame.draw.rect(s, c, (b.x, b.y + i * h, b.w, h + (b.h - h * steps if i == steps - 1 else 0)))
    pygame.draw.rect(s, (90, 94, 104), b, 2)


def speaker(s, r):
    b = r.inflate(-10, -8)
    shadow(s, b, 3, 5, 80)
    face(s, b, (44, 42, 50), (28, 26, 32), 4, 2)
    pygame.draw.circle(s, (70, 68, 78), (b.centerx, b.centery - 3), min(b.w, b.h) // 3)
    pygame.draw.circle(s, (30, 28, 34), (b.centerx, b.centery - 3), min(b.w, b.h) // 6)


def chair_stack(s, r):
    b = r.inflate(-6, -6)
    shadow(s, b, 4, 6, 80)
    face(s, b, (64, 60, 74), (44, 40, 52), 4, 2)
    vert = b.h > b.w
    for i in range(4, (b.h if vert else b.w) - 3, 9):
        if vert:
            pygame.draw.line(s, (90, 86, 102), (b.x + 3, b.y + i), (b.right - 4, b.y + i), 2)
        else:
            pygame.draw.line(s, (90, 86, 102), (b.x + i, b.y + 3), (b.x + i, b.bottom - 4), 2)


def tray_cart(s, r):
    b = r.inflate(-10, -8)
    shadow(s, b, 3, 5, 70)
    face(s, b, (176, 182, 190), (128, 134, 144), 4, 2)
    for y in range(b.y + 5, b.bottom - 6, 6):
        pygame.draw.line(s, (140, 146, 156), (b.x + 3, y), (b.right - 4, y), 1)


def cardboard(s, r, rng):
    a = R(r.x + 4, r.y + 8, 22, 22)
    shadow(s, a, 3, 4, 70)
    face(s, a, (200, 156, 98), (162, 120, 70), 4, 2)
    pygame.draw.line(s, (164, 122, 74), (a.centerx, a.y), (a.centerx, a.bottom - 5), 2)
    if rng.random() < 0.7:
        b = R(r.x + 20, r.y + 16, 16, 16)
        shadow(s, b, 3, 4, 70)
        face(s, b, (212, 170, 110), (170, 128, 78), 3, 2)
        pygame.draw.line(s, (100, 70, 40), (b.x + 4, b.y + 6), (b.x + 9, b.y + 6), 2)


def trash_bin(s, r):
    cx, cy = r.centerx, r.centery
    pygame.draw.ellipse(s, (0, 0, 0), (cx - 11, cy + 6, 26, 10))
    pygame.draw.rect(s, (86, 92, 104), (cx - 11, cy - 6, 22, 20), border_radius=4)
    pygame.draw.ellipse(s, (110, 118, 130), (cx - 12, cy - 12, 24, 12))
    pygame.draw.ellipse(s, (50, 54, 62), (cx - 9, cy - 10, 18, 8))
    pygame.draw.rect(s, PAPER, (cx - 3, cy - 13, 8, 6))


def wood_crate(s, r):
    b = r.inflate(-8, -8)
    shadow(s, b, 3, 5, 80)
    pygame.draw.rect(s, (150, 106, 62), b, border_radius=2)
    pygame.draw.rect(s, (96, 64, 34), b, 3, border_radius=2)
    pygame.draw.line(s, (96, 64, 34), b.topleft, b.bottomright, 3)
    pygame.draw.line(s, (96, 64, 34), (b.right - 1, b.top), (b.left, b.bottom - 1), 3)


def chair(s, r):
    c = R(r.x + 10, r.y + 12, 20, 14)
    shadow(s, c, 3, 4, 70)
    pygame.draw.rect(s, (70, 70, 80), (c.x + 2, c.bottom, 3, 8))
    pygame.draw.rect(s, (70, 70, 80), (c.right - 5, c.bottom, 3, 8))
    face(s, c, LOCKER, LOCKER_D, 3, 2)
    pygame.draw.rect(s, LOCKER_D, (c.x, c.y - 6, c.w, 5), border_radius=2)


# ---------------------------------------------------------------------------------------------------- theme
class Theme(base.Theme):
    void_rgb = (14, 12, 20)
    cover_pad = 16

    def __init__(self, world):
        super().__init__(world)
        self._tiles = {}
        self._spots = {}  # zone id -> window light spots (decor finds them, lights uses them)

    # ------------------------------------------------------------------ tile textures (cached)
    def _tex(self, key):
        s = self._tiles.get(key)
        if s is None:
            s = self._tiles[key] = self._make(key)
        return s

    @staticmethod
    def _planks(col, line, var, rows=4):
        s = pygame.Surface((TL, TL))
        s.fill(col)
        rh = TL // rows
        offs = (0, 50, 22, 66)
        for i in range(rows):
            y = i * rh
            pygame.draw.rect(s, shade(col, (-4, 3, -2, 5)[i % 4]), (0, y, TL, rh))
            pygame.draw.line(s, line, (0, y), (TL, y), 1)
            for x in range(TL):
                if (var * TL + x + offs[i % 4]) % 80 == 0:
                    pygame.draw.line(s, line, (x, y), (x, y + rh - 1), 1)
            # grain
            gx = (var * 13 + i * 17) % 28 + 4
            pygame.draw.line(s, shade(col, -10), (gx, y + rh // 2), (gx + 8, y + rh // 2), 1)
        return s

    def _make(self, key):
        name, var = key
        s = pygame.Surface((TL, TL))
        if name == "classroom":
            return self._planks(OAK, OAK_LINE, var)
        if name == "library":
            return self._planks(LIB, LIB_LINE, var)
        if name == "auditorium":
            return self._planks(STAGE_WOOD, shade(STAGE_WOOD, -22), var, rows=4)
        if name == "lino":
            s.fill(LINO if var == 0 else LINO2 if var == 1 else (92, 124, 148))
            pygame.draw.rect(s, LINO_LINE, s.get_rect(), 1)
            return s
        if name == "gym":
            s.fill(MAPLE)
            for x in range(0, TL, 8):
                pygame.draw.line(s, MAPLE_LINE, (x, 0), (x, TL), 1)
            pygame.draw.line(s, MAPLE_LINE, (var * 8 + 4, (var * 13) % TL), (var * 8 + 4, (var * 13) % TL + 1), 1)
            return s
        if name == "cafe":
            s.fill(CAFE)
            for i in range(0, TL, 10):
                pygame.draw.line(s, CAFE_LINE, (i, 0), (i, TL), 1)
                pygame.draw.line(s, CAFE_LINE, (0, i), (TL, i), 1)
            return s
        if name == "asphalt":
            s.fill(ASPHALT)
            rr = random.Random(var)
            for _ in range(5):
                s.fill(ASPHALT_D, (rr.randrange(TL), rr.randrange(TL), 2, 2))
            return s
        if name == "grass":
            s.fill(GRASS if var % 2 else GRASS2)
            rr = random.Random(var)
            for _ in range(4):
                x, y = rr.randrange(3, TL - 3), rr.randrange(5, TL - 2)
                pygame.draw.line(s, BLADE, (x, y), (x + rr.randint(-1, 1), y - 4), 1)
            return s
        if name == "concrete":
            s.fill(CONCRETE)
            pygame.draw.rect(s, shade(CONCRETE, -8), s.get_rect(), 1)
            return s
        s.fill((255, 0, 255))
        return s

    # ------------------------------------------------------------------ tiles
    def floor(self, s, r, zone, tx, ty, rng):
        look = zone.look if zone is not None else "hallway"
        if look in WOOD_LOOKS:
            s.blit(self._tex((look, tx % 2)), r)
            if rng.random() < 0.04:  # a soft scuff
                pygame.draw.ellipse(s, shade(OAK, -12), (r.x + rng.randint(2, 14), r.y + rng.randint(6, 26), 18, 6))
        elif look == "gym":
            s.blit(self._tex(("gym", tx % 3)), r)
        elif look == "cafeteria":
            s.blit(self._tex(("cafe", 0)), r)
        elif look == "closet":
            s.blit(self._tex(("concrete", 0)), r)
        elif look == "schoolyard":
            zt = ztiles(zone)
            court = zt.inflate(-4, -4) if zt.w >= 8 and zt.h >= 6 else R(0, 0, 0, 0)
            if court.collidepoint(tx, ty):
                s.blit(self._tex(("asphalt", (tx * 7 + ty * 3) % 4)), r)
            else:
                s.blit(self._tex(("grass", (tx * 5 + ty * 11) % 6)), r)
                if (tx * 31 + ty * 17) % 41 == 0:  # the odd daisy
                    pygame.draw.circle(s, (240, 236, 220), (r.x + 20, r.y + 18), 3)
                    pygame.draw.circle(s, (230, 190, 70), (r.x + 20, r.y + 18), 1)
        else:  # hallway linoleum checks, now and then a blue accent tile
            var = 2 if ((tx * 73856093) ^ (ty * 19349663)) % 61 == 0 else (tx + ty) % 2
            s.blit(self._tex(("lino", var)), r)

    def _wall_zone(self, lv, tx, ty):
        """The zone this ring wall faces from above (the room below it), else None."""
        z = self.zone_of(lv, tx, ty + 1)
        return z

    def wall(self, s, r, tx, ty, lv, rng):
        below = self.zone_of(lv, tx, ty + 1)
        out = [self.zone_of(lv, tx + dx, ty + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        if below is not None and self.is_outdoor(below):  # the school's back wall, windows lit, over the yard
            s.fill((176, 160, 130), r)
            s.fill((150, 134, 108), (r.x, r.bottom - 6, r.w, 6))
            if tx % 3 == 1:
                pygame.draw.rect(s, (110, 90, 70), (r.x + 4, r.y + 8, r.w - 8, 20))
                pygame.draw.rect(s, (246, 186, 110), (r.x + 7, r.y + 11, r.w - 14, 14))
            return
        if any(self.is_outdoor(z) for z in out):  # hedge round the yard
            s.fill((28, 62, 34), r)
            for i in range(4):
                pygame.draw.circle(s, HEDGE, (r.x + 5 + i * 10 + rng.randint(-2, 2), r.y + 20 + rng.randint(-6, 6)), 11)
            for i in range(3):
                pygame.draw.circle(s, HEDGE_L, (r.x + 8 + i * 12 + rng.randint(-2, 2), r.y + 14 + rng.randint(-4, 4)), 6)
            return
        if below is not None and lv.get(tx, ty + 1) != T.WALL:  # a wall face toward the room: cream over sage
            s.fill(CAP, (r.x, r.y, r.w, 12))
            s.fill(CREAM, (r.x, r.y + 12, r.w, 15))
            s.fill(SAGE, (r.x, r.y + 27, r.w, 8))
            s.fill(shade(SAGE, -26), (r.x, r.y + 35, r.w, 2))
            s.fill((60, 40, 30), (r.x, r.y + 37, r.w, 3))
            return
        s.fill(CAP, r)
        for (dx, dy), edge in (((0, 1), (r.x, r.bottom - 3, r.w, 3)), ((1, 0), (r.right - 3, r.y, 3, r.h)),
                               ((-1, 0), (r.x, r.y, 3, r.h))):
            if self.zone_of(lv, tx + dx, ty + dy) is not None:
                s.fill(CAP_EDGE, edge)

    def water(self, s, r, lv, tx, ty, rng):
        """A flooded floor: murky water over the boards."""
        s.fill((62, 94, 112), r)
        for i in range(2):
            wy = r.y + 9 + i * 16 + rng.randint(-2, 2)
            pygame.draw.arc(s, (110, 150, 170), (r.x + rng.randint(0, 12), wy, 18, 7), 0, math.pi, 1)
        for (dx, dy), edge in (((0, -1), (r.x, r.y, TL, 3)), ((0, 1), (r.x, r.bottom - 3, TL, 3)),
                               ((-1, 0), (r.x, r.y, 3, TL)), ((1, 0), (r.right - 3, r.y, 3, TL))):
            if lv.get(tx + dx, ty + dy) not in (T.WATER, T.BRIDGE):
                s.fill((44, 66, 80), edge)

    def bridge(self, s, r, across):
        s.fill((62, 94, 112), r)
        b = r.inflate(0, -8) if across else r.inflate(-8, 0)
        shadow(s, b, 2, 3, 70)
        s.fill((150, 104, 62), b)
        for i in range(0, TL, 10):
            if across:
                pygame.draw.line(s, (104, 68, 40), (r.x + i, b.y), (r.x + i, b.bottom - 1), 2)
            else:
                pygame.draw.line(s, (104, 68, 40), (b.x, r.y + i), (b.right - 1, r.y + i), 2)

    def crate(self, s, r, zone, rng):
        """Breakables: chairs and boxes in rooms, bins in the cafeteria, crates in the yard."""
        look = zone.look if zone is not None else "hallway"
        if look == "schoolyard":
            wood_crate(s, r)
        elif look == "cafeteria":
            trash_bin(s, r)
        elif look == "classroom" and rng.random() < 0.6:
            chair(s, r)
        elif look in ("gym", "closet") and rng.random() < 0.5:
            trash_bin(s, r)
        else:
            cardboard(s, r, rng)

    def crack(self, s, r):
        """A cracked wall (the janitor's closet is behind it)."""
        s.fill(CAP, (r.x, r.y, r.w, 12))
        s.fill(CREAM, (r.x, r.y + 12, r.w, 15))
        s.fill(SAGE, (r.x, r.y + 27, r.w, 10))
        s.fill((60, 40, 30), (r.x, r.y + 37, r.w, 3))
        pts = [(r.x + 8, r.y + 12), (r.x + 17, r.y + 20), (r.x + 13, r.y + 28), (r.x + 24, r.y + 36)]
        pygame.draw.lines(s, (40, 30, 30), False, pts, 2)
        pygame.draw.line(s, (40, 30, 30), (r.x + 17, r.y + 20), (r.right - 8, r.y + 16), 2)

    # ------------------------------------------------------------------ cover
    def cover(self, s, rect, zone, rng):
        look = zone.look if zone is not None else "hallway"
        w, h = rect.w // TL, rect.h // TL
        lng, short = max(w, h), min(w, h)
        tiles = [R(x, y, TL, TL) for y in range(rect.y, rect.bottom, TL) for x in range(rect.x, rect.right, TL)]
        if look == "schoolyard":
            if w * h == 1:
                tree(s, rect)
            elif short == 1:
                bench(s, rect)
            else:
                shed(s, rect)
        elif look == "classroom":
            if short == 1 and lng == 3:
                teacher_desk(s, rect, rng)
            else:
                for t in tiles:  # desks pushed together
                    desk_chair(s, t)
        elif look == "library":
            if w * h == 1:
                globe(s, rect)
            else:
                bookshelf(s, rect, rng)
        elif look == "cafeteria":
            if w * h == 1:
                tray_cart(s, rect)
            elif short == 1:
                cafe_table(s, rect, rng)
            else:
                for y in range(rect.y, rect.bottom, TL):
                    cafe_table(s, R(rect.x, y, rect.w, TL), rng)
        elif look == "gym":
            if w * h == 1:
                vault_box(s, rect)
            else:
                bleachers(s, rect)
        elif look == "auditorium":
            if w * h == 1:
                speaker(s, rect)
            else:
                chair_stack(s, rect)
        elif look == "closet":
            bookshelf(s, rect, rng, books=False)
        else:  # hallways and the plain rooms: lockers, now and then a vending machine
            if w * h == 2:
                vending(s, rect)
            elif w * h == 1:
                vending(s, rect) if rng.random() < 0.4 else lockers(s, rect)
            else:
                lockers(s, rect)

    # ------------------------------------------------------------------ plan: decor and light
    def _top_runs(self, zone, lv, side="top"):
        """Runs [(x0, x1)) of ring-wall tiles along the room's top (or bottom) edge, with the room right below."""
        zt = ztiles(zone)
        y, yin = (zt.top - 1, zt.top) if side == "top" else (zt.bottom, zt.bottom - 1)
        runs, start = [], None
        for x in range(zt.left, zt.right + 1):
            ok = (x < zt.right and lv.get(x, y) == T.WALL and lv.zid[y * lv.w + x] < 0
                  and self.zone_of(lv, x, yin) is zone and lv.get(x, yin) != T.WALL)
            if ok and start is None:
                start = x
            elif not ok and start is not None:
                runs.append((start, x))
                start = None
        return y, runs

    def _side_tiles(self, zone, lv, side):
        """Ring-wall tiles of one side wall with ring wall above and below (no doorway next to them)."""
        zt = ztiles(zone)
        x = zt.left - 1 if side == "left" else zt.right
        out = []
        for y in range(zt.top + 1, zt.bottom - 1):
            if all(lv.get(x, yy) == T.WALL and lv.zid[yy * lv.w + x] < 0 for yy in (y - 1, y, y + 1)):
                out.append(y)
        return x, out

    def decor(self, zone, lv, rng):
        look = zone.look
        items = []
        zr = zone.rect
        zt = ztiles(zone)
        if not self.is_outdoor(zone):
            items.append(self._wall_shadow(zr))
        f = getattr(self, "_decor_" + look, None)
        if f is not None:
            items += f(zone, lv, rng, zt)
        return items

    def lights(self, zone, lv, rng):
        f = getattr(self, "_lights_" + zone.look, None)
        return f(zone, lv, rng, ztiles(zone)) if f is not None else []

    # shared pieces ------------------------------------------------------
    @staticmethod
    def _wall_shadow(zr):
        """The soft shadow the top wall throws onto the floor."""
        rect = R(zr.x, zr.y, zr.w, 14)

        def draw(s, off):
            sh = _shadow_strip(rect.w)
            s.blit(sh, (rect.x + off[0], rect.y + off[1]))
        return Item(rect, DETAIL, draw)

    def _details(self, zone, lv, rng, zt, kinds, n):
        """n small floor details (papers, scuffs, chalk...) on free floor tiles of the zone."""
        items = []
        free = [(x, y) for y in range(zt.top + 1, zt.bottom) for x in range(zt.left, zt.right)
                if lv.get(x, y) == T.FLOOR]
        for _ in range(min(n, len(free))):
            x, y = free.pop(rng.randrange(len(free)))
            kind = rng.choice(kinds)
            px = R(x * TL, y * TL, TL, TL)
            items.append(Item(px.inflate(8, 8), DETAIL, _seeded(lambda s, off, rr, px=px, kind=kind: _detail(s, px.move(off), kind, rr),
                                                                rng.getrandbits(32))))
        return items

    def _windows(self, zone, lv, rng, zt, n_max=3):
        """Windows on one side wall with dusk light falling into the room: (items, [(x, y)] light spots)."""
        side = rng.choice(("left", "right"))
        x, ys = self._side_tiles(zone, lv, side)
        if not ys:
            side = "right" if side == "left" else "left"
            x, ys = self._side_tiles(zone, lv, side)
        ys = ys[1::3][:n_max]
        items, spots = [], []
        for y in ys:
            wr = R(x * TL, y * TL, TL, TL)
            items.append(Item(wr, WALL_DECOR, lambda s, off, wr=wr, side=side: _window(s, wr.move(off), side)))
            depth = min(5, zt.w // 2) * TL
            if side == "left":
                poly = [(wr.right, wr.y + 4), (wr.right, wr.bottom - 4), (wr.right + depth, wr.bottom + 34), (wr.right + depth, wr.y + 30)]
            else:
                poly = [(wr.x, wr.y + 4), (wr.x, wr.bottom - 4), (wr.x - depth, wr.bottom + 34), (wr.x - depth, wr.y + 30)]
            items.append(_shaft_item(poly, DUSK, 34, zone.rect))
            mx = sum(p[0] for p in poly) / 4
            my = sum(p[1] for p in poly) / 4
            spots.append((mx, my))
        return items, spots

    # rooms ---------------------------------------------------------------
    def _decor_classroom(self, zone, lv, rng, zt):
        items = []
        y, runs = self._top_runs(zone, lv)
        runs = [r for r in runs if r[1] - r[0] >= 4]
        if runs:
            x0, x1 = max(runs, key=lambda r: r[1] - r[0])
            bw = min(x1 - x0, 6)
            bx = x0 + (x1 - x0 - bw) // 2
            br = R(bx * TL, y * TL, bw * TL, TL)
            items.append(Item(br.inflate(0, 10), WALL_DECOR, _seeded(lambda s, off, rr, br=br: _chalkboard(s, br.move(off), rr),
                                                                       rng.getrandbits(32))))
        w_items, self._spots[zone.id] = self._windows(zone, lv, rng, zt)
        items += w_items
        items += self._details(zone, lv, rng, zt, ("papers", "scuff", "pencil", "chalk"), 2 + zt.w * zt.h // 60)
        return items

    def _lights_classroom(self, zone, lv, rng, zt):
        return [(x, y, 110, (46, 36, 16)) for x, y in self._spots.get(zone.id, ())]

    def _decor_library(self, zone, lv, rng, zt):
        items = []
        if zt.w >= 6 and zt.h >= 5:
            rw, rh = max(3, int(zt.w * 0.5)), max(2, int(zt.h * 0.5))
            rug = R((zt.left + (zt.w - rw) // 2) * TL, (zt.top + (zt.h - rh) // 2) * TL, rw * TL, rh * TL)
            items.append(Item(rug, DETAIL, lambda s, off, rug=rug: _rug(s, rug.move(off))))
        y, runs = self._top_runs(zone, lv)
        for x0, x1 in runs:
            if x1 - x0 >= 2:
                sr = R(x0 * TL, y * TL, (x1 - x0) * TL, TL)
                items.append(Item(sr, WALL_DECOR, _seeded(lambda s, off, rr, sr=sr: s.blit(_shelf_h(sr.w, 30, rr), (sr.x + off[0], sr.y + 6 + off[1])),
                                                          rng.getrandbits(32))))
        items += self._details(zone, lv, rng, zt, ("papers", "book"), 2 + zt.w * zt.h // 80)
        return items

    def _lights_library(self, zone, lv, rng, zt):
        out = []
        for i in range(max(1, zt.w // 6)):
            out.append(((zt.left + (i + 0.5) * zt.w / max(1, zt.w // 6)) * TL, (zt.top + zt.h / 2) * TL, 120, (38, 30, 14)))
        return out

    def _decor_cafeteria(self, zone, lv, rng, zt):
        items = []
        y, runs = self._top_runs(zone, lv)
        runs = [r for r in runs if r[1] - r[0] >= 3]
        if runs:
            x0, x1 = runs[0]
            mr = R((x0 + (x1 - x0) // 2 - 1) * TL, y * TL, 3 * TL, TL)
            items.append(Item(mr, WALL_DECOR, _seeded(lambda s, off, rr, mr=mr: _menu_board(s, mr.move(off), rr), rng.getrandbits(32))))
        items += self._details(zone, lv, rng, zt, ("spill", "spill", "tray", "papers"), 3 + zt.w * zt.h // 50)
        return items

    def _lights_cafeteria(self, zone, lv, rng, zt):
        return self._strip_lights(zt, (22, 24, 26), 130)

    def _decor_gym(self, zone, lv, rng, zt):
        court = R(zt.left * TL + 20, zt.top * TL + 20, zt.w * TL - 40, zt.h * TL - 40)
        items = [Item(court.inflate(6, 6), DETAIL, lambda s, off, c=court: _court_lines(s, c.move(off), BELL, gym=True))]
        for side in ("left", "right"):
            x, ys = self._side_tiles(zone, lv, side)
            mid = zt.top + zt.h // 2
            if mid in ys:
                hr = R(x * TL, mid * TL, TL, TL)
                items.append(Item(hr.inflate(30, 0), WALL_DECOR, lambda s, off, hr=hr, side=side: _hoop(s, hr.move(off), side)))
        for _ in range(2):  # mats, walked over
            mx = rng.randrange(zt.left + 1, max(zt.left + 2, zt.right - 3))
            my = rng.choice((zt.top + 1, max(zt.top + 1, zt.bottom - 2)))
            mr = R(mx * TL, my * TL, 3 * TL, TL - 6)
            if all(lv.get(xx, my) == T.FLOOR for xx in range(mx, mx + 3)):
                items.append(Item(mr, DETAIL, lambda s, off, mr=mr: _mat(s, mr.move(off))))
        return items

    def _lights_gym(self, zone, lv, rng, zt):
        return self._strip_lights(zt, (24, 22, 16), 150)

    def _decor_hallway(self, zone, lv, rng, zt):
        items = []
        y, runs = self._top_runs(zone, lv)
        for x0, x1 in runs:
            if x1 - x0 >= 2:
                lr = R(x0 * TL, y * TL, (x1 - x0) * TL, TL)
                items.append(Item(lr, WALL_DECOR, lambda s, off, lr=lr: _wall_lockers(s, lr.move(off))))
        if runs and rng.random() < 0.5:
            x0, x1 = max(runs, key=lambda r: r[1] - r[0])
            if x1 - x0 >= 5:
                nx = rng.randrange(x0 + 1, x1 - 2)
                nr = R(nx * TL + 4, y * TL + 4, TL * 2 - 8, TL - 10)
                items.append(Item(nr, WALL_DECOR, _seeded(lambda s, off, rr, nr=nr: _notice(s, nr.move(off), rr), rng.getrandbits(32))))
        if zt.w * zt.h >= 12:
            items += self._details(zone, lv, rng, zt, ("scuff", "papers", "book"), 1 + zt.w * zt.h // 90)
        return items

    def _lights_hallway(self, zone, lv, rng, zt):
        return self._strip_lights(zt, (20, 22, 24), 120, step=6)

    def _decor_schoolyard(self, zone, lv, rng, zt):
        items = []
        if zt.w >= 8 and zt.h >= 6:
            court = R((zt.left + 2) * TL + 12, (zt.top + 2) * TL + 12, (zt.w - 4) * TL - 24, (zt.h - 4) * TL - 24)
            items.append(Item(court.inflate(6, 6), DETAIL, lambda s, off, c=court: _court_lines(s, c.move(off), (222, 222, 212))))
            hx = rng.randrange(zt.left + 2, max(zt.left + 3, zt.right - 3))
            hr = R(hx * TL, (zt.bottom - 2) * TL + 4, 2 * TL, TL)
            items.append(Item(hr.inflate(4, 30), DETAIL, lambda s, off, hr=hr: _hopscotch(s, hr.move(off))))
        return items

    def _lights_schoolyard(self, zone, lv, rng, zt):
        out = []
        y = (zt.top + 1) * TL
        for x in range(zt.left, zt.right):
            if x % 3 == 1 and lv.get(x, zt.top - 1) == T.WALL:
                out.append((x * TL + TL / 2, y, 90, (44, 32, 12)))
        return out

    def _decor_auditorium(self, zone, lv, rng, zt):
        items = []
        d = 3 if zt.h >= 9 else 2
        stage = R(zt.left * TL, zt.top * TL, zt.w * TL, d * TL)
        items.append(Item(stage, DETAIL, lambda s, off, st=stage: _stage(s, st.move(off))))
        aw = 2 if zt.w >= 8 else 1
        aisle = R((zt.left + (zt.w - aw) // 2) * TL, stage.bottom, aw * TL, zone.rect.bottom - stage.bottom)
        items.append(Item(aisle, DETAIL, lambda s, off, a=aisle: _aisle(s, a.move(off))))
        band = max(2, min(4, zt.w // 5))  # chairs pushed to the side walls, folded flat on the floor
        for side in (0, 1):
            x0 = zt.left + 1 if side == 0 else zt.right - 1 - band
            x1 = x0 + band
            for y in range(zt.top + d + 2, zt.bottom - 2, 2):
                rr = R(x0 * TL, y * TL, max(0, x1 - x0) * TL, TL)
                if rr.w > 0:
                    items.append(Item(rr, DETAIL, lambda s, off, rr=rr: _chair_row(s, rr.move(off))))
        y, runs = self._top_runs(zone, lv)
        for x0, x1 in runs:  # the curtain valance on the top wall
            vr = R(x0 * TL, y * TL, (x1 - x0) * TL, TL)
            items.append(Item(vr, WALL_DECOR, lambda s, off, vr=vr: _valance(s, vr.move(off))))
        for side in ("left", "right"):  # curtains bunched on the side walls beside the stage
            x = zt.left - 1 if side == "left" else zt.right
            for yy in range(zt.top, zt.top + d):
                if lv.get(x, yy) == T.WALL and lv.zid[yy * lv.w + x] < 0:
                    cr = R(x * TL, yy * TL, TL, TL)
                    items.append(Item(cr, WALL_DECOR, lambda s, off, cr=cr: _curtain(s, cr.move(off))))
        return items

    def _lights_auditorium(self, zone, lv, rng, zt):
        d = 3 if zt.h >= 9 else 2
        y = (zt.top + d / 2) * TL
        return [((zt.left + zt.w * k) * TL, y, 130, (54, 48, 36)) for k in (0.3, 0.7)]

    def _decor_closet(self, zone, lv, rng, zt):
        items = []
        y, runs = self._top_runs(zone, lv)
        for x0, x1 in runs:
            sr = R(x0 * TL, y * TL, (x1 - x0) * TL, TL)
            items.append(Item(sr, WALL_DECOR, _seeded(lambda s, off, rr, sr=sr: s.blit(_shelf_h(sr.w, 30, rr, books=False), (sr.x + off[0], sr.y + 6 + off[1])),
                                                      rng.getrandbits(32))))
        items += self._details(zone, lv, rng, zt, ("puddle", "mop"), 2)
        return items

    def _lights_closet(self, zone, lv, rng, zt):
        return [(zone.rect.centerx, zone.rect.centery, 110, (40, 34, 20))]

    @staticmethod
    def _strip_lights(zt, rgb, rad, step=5):
        out = []
        n = max(1, round(max(zt.w, zt.h) / step))
        for i in range(n):
            if zt.w >= zt.h:
                out.append(((zt.left + (i + 0.5) * zt.w / n) * TL, (zt.top + zt.h / 2) * TL, rad, rgb))
            else:
                out.append(((zt.left + zt.w / 2) * TL, (zt.top + (i + 0.5) * zt.h / n) * TL, rad, rgb))
        return out


# ---------------------------------------------------------------------------------------------------- decor drawers
_STRIPS = {}


def _shadow_strip(w):
    sh = _STRIPS.get(w)
    if sh is None:
        sh = pygame.Surface((w, 14), pygame.SRCALPHA)
        for i in range(14):
            sh.fill((0, 0, 0, int(70 * (1 - i / 14) ** 2)), (0, i, w, 1))
        if len(_STRIPS) > 64:
            _STRIPS.clear()
        _STRIPS[w] = sh
    return sh


def _shaft_item(poly, rgb, alpha, clip):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    box = R(min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1).clip(clip)
    local = [(x - box.x, y - box.y) for x, y in poly]
    surf = None

    def draw(s, off):
        nonlocal surf
        if box.w <= 0 or box.h <= 0:
            return
        if surf is None:
            surf = pygame.Surface(box.size, pygame.SRCALPHA)
            pygame.draw.polygon(surf, (*rgb, alpha), local)
        s.blit(surf, (box.x + off[0], box.y + off[1]))
    return Item(box, DETAIL, draw)


def _window(s, r, side):
    s.fill(CAP, r)
    g = R(r.x + 10, r.y + 3, 20, r.h - 6)
    pygame.draw.rect(s, (110, 80, 56), g.inflate(4, 4))
    pygame.draw.rect(s, (246, 176, 104), g)
    pygame.draw.rect(s, (250, 200, 130), (g.x, g.y, g.w, g.h // 3))
    pygame.draw.line(s, (110, 80, 56), (g.x, g.centery), (g.right - 1, g.centery), 2)


def _chalkboard(s, r, rng):
    b = R(r.x + 6, r.y + 1, r.w - 12, 30)
    pygame.draw.rect(s, CHALK_FRAME, b, border_radius=2)
    inner = b.inflate(-6, -6)
    pygame.draw.rect(s, CHALK, inner)
    x = inner.x + 8
    for _ in range(rng.randint(2, 4)):  # chalk scribbles
        w = rng.randint(16, 40)
        if x + w > inner.right - 6:
            break
        y = inner.y + rng.randint(4, inner.h - 5)
        pygame.draw.line(s, CHALK_LINE, (x, y), (x + w, y + rng.randint(-2, 2)), 1)
        x += w + rng.randint(8, 18)
    cx = inner.right - 18
    pygame.draw.line(s, CHALK_LINE, (cx - 5, inner.y + 5), (cx + 5, inner.y + 15), 2)
    pygame.draw.line(s, CHALK_LINE, (cx + 5, inner.y + 5), (cx - 5, inner.y + 15), 2)
    pygame.draw.rect(s, (110, 80, 50), (b.x + 4, b.bottom, b.w - 8, 3))


def _menu_board(s, r, rng):
    b = R(r.x + 10, r.y + 3, r.w - 20, 26)
    pygame.draw.rect(s, (60, 44, 34), b, border_radius=2)
    for i in range(3):
        y = b.y + 6 + i * 6
        pygame.draw.line(s, (230, 220, 190), (b.x + 6, y), (b.x + 6 + rng.randint(20, b.w - 30), y), 1)
        pygame.draw.circle(s, (230, 200, 90), (b.right - 8, y), 2)


def _notice(s, r, rng):
    pygame.draw.rect(s, (120, 86, 54), r)
    pygame.draw.rect(s, (150, 160, 166), r.inflate(-6, -6))
    for _ in range(4):
        pygame.draw.rect(s, rng.choice(((236, 200, 80), (240, 236, 220), (200, 120, 110))),
                         (r.x + rng.randint(5, max(6, r.w - 16)), r.y + rng.randint(5, max(6, r.h - 14)), 9, 8))


def _wall_lockers(s, r):
    """Lockers standing against the top wall, seen from the front over the wall face."""
    b = R(r.x + 1, r.y + 4, r.w - 2, r.h - 6)
    pygame.draw.rect(s, LOCKER_D, (b.x, b.y, b.w, 5))
    pygame.draw.rect(s, LOCKER, (b.x, b.y + 5, b.w, b.h - 5))
    for x in range(b.x, b.right, 20):
        pygame.draw.line(s, LOCKER_D, (x, b.y + 5), (x, b.bottom - 1), 2)
        pygame.draw.line(s, LOCKER_L, (x + 4, b.y + 10), (x + 14, b.y + 10), 1)
        pygame.draw.line(s, LOCKER_L, (x + 4, b.y + 13), (x + 14, b.y + 13), 1)
        pygame.draw.rect(s, (220, 224, 230), (x + 14, b.y + 20, 2, 5))


def _rug(s, r):
    pygame.draw.rect(s, (96, 46, 44), r, border_radius=4)
    pygame.draw.rect(s, (150, 112, 60), r.inflate(-10, -10), 2, border_radius=3)
    pygame.draw.rect(s, (110, 56, 52), r.inflate(-22, -22), border_radius=3)


def _court_lines(s, c, col, gym=False):
    w = 3
    pygame.draw.rect(s, col, c, w)
    if c.w >= c.h:
        pygame.draw.line(s, col, (c.centerx, c.y), (c.centerx, c.bottom - 1), w)
        rad = max(20, min(c.w, c.h) // 5)
        pygame.draw.circle(s, col, c.center, rad, w)
        kh, kw = min(c.h - 20, 160), min(c.w // 5, 120)
        if kh > 20 and kw > 10:  # the D at each end
            pygame.draw.arc(s, col, R(c.x - kw, c.centery - kh // 2, 2 * kw, kh), -math.pi / 2, math.pi / 2, w)
            pygame.draw.arc(s, col, R(c.right - kw, c.centery - kh // 2, 2 * kw, kh), math.pi / 2, 3 * math.pi / 2, w)
    else:
        pygame.draw.line(s, col, (c.x, c.centery), (c.right - 1, c.centery), w)
        pygame.draw.circle(s, col, c.center, max(20, min(c.w, c.h) // 5), w)


def _hoop(s, r, side):
    s.fill(CAP, r)
    bx = r.right - 8 if side == "left" else r.x + 2
    pygame.draw.rect(s, (236, 236, 230), (bx, r.y + 4, 6, r.h - 8))
    rim_x = r.right + 8 if side == "left" else r.x - 8
    pygame.draw.circle(s, (224, 110, 50), (rim_x, r.centery), 8, 2)


def _mat(s, r):
    pygame.draw.rect(s, (60, 100, 140), r, border_radius=3)
    for x in range(r.x + TL, r.right - 4, TL):
        pygame.draw.line(s, (44, 78, 110), (x, r.y + 2), (x, r.bottom - 3), 2)


def _hopscotch(s, r):
    col = (226, 196, 200)
    a = R(r.x, r.y, 22, 22)
    pygame.draw.rect(s, col, a, 2)
    pygame.draw.rect(s, col, a.move(22, 0), 2)
    pygame.draw.rect(s, col, a.move(11, 22), 2)


def _stage(s, r):
    pygame.draw.rect(s, (62, 46, 36), r)
    for y in range(r.y + 10, r.bottom - 6, 12):
        pygame.draw.line(s, (50, 36, 28), (r.x, y), (r.right - 1, y), 1)
    pygame.draw.rect(s, (36, 26, 22), (r.x, r.bottom - 6, r.w, 6))


def _aisle(s, r):
    sh = pygame.Surface(r.size, pygame.SRCALPHA)
    sh.fill((*BELL, 70))
    s.blit(sh, r)


def _chair_row(s, r):
    for x in range(r.x + 4, r.right - 18, 24):
        pygame.draw.rect(s, shade(STAGE_WOOD, -40), (x, r.y + 12, 18, 10), border_radius=2)


def _valance(s, r):
    s.fill(CAP, (r.x, r.y, r.w, 10))
    pygame.draw.rect(s, (160, 36, 40), (r.x, r.y + 10, r.w, r.h - 14))
    for x in range(r.x + 6, r.right, 12):
        pygame.draw.line(s, (120, 26, 30), (x, r.y + 12), (x, r.bottom - 6), 2)
    pygame.draw.rect(s, (210, 170, 70), (r.x, r.bottom - 6, r.w, 2))


def _curtain(s, r):
    s.fill(CAP, r)
    pygame.draw.rect(s, (160, 36, 40), r.inflate(-6, 0))
    for x in range(r.x + 7, r.right - 4, 8):
        pygame.draw.line(s, (120, 26, 30), (x, r.y), (x, r.bottom - 1), 2)


def _detail(s, r, kind, rng):
    cx, cy = r.x + rng.randint(8, 30), r.y + rng.randint(8, 30)
    if kind == "papers":
        for i in range(rng.randint(1, 2)):
            p = pygame.Surface((12, 15), pygame.SRCALPHA)
            p.fill((*PAPER, 230))
            pygame.draw.line(p, (150, 160, 190), (2, 4), (9, 4), 1)
            pygame.draw.line(p, (150, 160, 190), (2, 8), (9, 8), 1)
            p = pygame.transform.rotate(p, rng.randint(-35, 35))
            s.blit(p, (cx - 6 + i * 8, cy - 7 + i * 3))
    elif kind == "scuff":
        sh = pygame.Surface((26, 8), pygame.SRCALPHA)
        pygame.draw.ellipse(sh, (0, 0, 0, 34), sh.get_rect())
        s.blit(sh, (cx - 13, cy - 4))
    elif kind == "pencil":
        pygame.draw.line(s, (220, 180, 60), (cx - 8, cy + 3), (cx + 8, cy - 3), 3)
        pygame.draw.rect(s, (230, 130, 150), (cx + 6, cy + 2, 7, 5), border_radius=1)
    elif kind == "chalk":
        pygame.draw.arc(s, (190, 180, 160), (cx - 12, cy - 4, 24, 10), 0.3, 2.8, 1)
    elif kind == "book":
        pygame.draw.rect(s, rng.choice(((64, 110, 150), (178, 70, 56), (88, 140, 96))), (cx - 7, cy - 5, 14, 10), border_radius=1)
    elif kind == "spill":
        sh = pygame.Surface((18, 14), pygame.SRCALPHA)
        pygame.draw.ellipse(sh, (*rng.choice(((214, 180, 80), (190, 90, 70), (120, 160, 80))), 150), sh.get_rect())
        s.blit(sh, (cx - 9, cy - 7))
    elif kind == "tray":
        pygame.draw.rect(s, (150, 160, 170), (cx - 9, cy - 6, 18, 12), border_radius=2)
        pygame.draw.circle(s, (220, 190, 90), (cx - 3, cy), 3)
    elif kind == "puddle":
        sh = pygame.Surface((22, 12), pygame.SRCALPHA)
        pygame.draw.ellipse(sh, (110, 150, 170, 110), sh.get_rect())
        s.blit(sh, (cx - 11, cy - 6))
    elif kind == "mop":
        pygame.draw.line(s, (150, 110, 70), (cx - 10, cy + 6), (cx + 10, cy - 6), 2)
        pygame.draw.circle(s, (210, 206, 190), (cx - 11, cy + 7), 4)
