"""Floor 3, Streur Syndicate: the hideout cave (canvas boards F3Main, F3RoomDocks, F3RoomLighthouse).

The Syndicate dug its base into a cave under the city: rough rock all round (drawn outside the rooms too), packed-dirt
floors, strings of lanterns sagging between posts (the only warm light; the rest falls into deep shadow), wooden
scaffolding, mine carts on their tracks, a black stream with rope bridges, loot crates, the pink STREUR tag sprayed on
the walls, a mossy grotto under a skylight, the stash (secret room) and the den (boss rooms): a wooden platform with a
crate throne and gold."""
import math
import random

import pygame

from .. import tilemap as T
from . import kit
from .common import rock_poly, shade, shadow
from .kit import face, seeded, ztiles
from .plan import DETAIL, WALL_DECOR, Item

R = pygame.Rect
TL = T.TILE

ROCK, ROCK_D, SHADOW = (74, 63, 56), (54, 45, 40), (44, 36, 32)
DIRT, DIRT_D = (107, 88, 72), (90, 73, 59)
WOOD, WOOD_D = (138, 96, 52), (100, 68, 36)
PINK, LANTERN, STREAM, CASH = (255, 79, 163), (255, 181, 74), (24, 51, 64), (90, 168, 106)
MOSS, MOSS_L = (70, 104, 60), (96, 136, 78)
LAMP_LIGHT = (110, 74, 30)

_FONT = {}


def _font(size):
    f = _FONT.get(size)
    if f is None:
        if not pygame.font.get_init():
            pygame.font.init()
        f = _FONT[size] = pygame.font.Font(None, size)
    return f


def tag_surface(text, size, angle):
    """The pink spray-painted tag, see-through, tilted."""
    f = _font(size)
    img = f.render(text, True, PINK)
    img.set_alpha(210)
    out = pygame.Surface((img.get_width() + 8, img.get_height() + 10), pygame.SRCALPHA)
    out.blit(img, (4, 2))
    pygame.draw.line(out, (*PINK, 170), (2, out.get_height() - 4), (out.get_width() - 3, out.get_height() - 6), 2)
    return pygame.transform.rotate(out, angle)


# ---------------------------------------------------------------------------------------------------- props
def boulder(s, r, rng):
    pts = rock_poly(r.inflate(-6, -8), rng, 10)
    pygame.draw.polygon(s, (0, 0, 0), [(x + 4, y + 6) for x, y in pts])
    pygame.draw.polygon(s, (92, 84, 78), pts)
    hi = rock_poly(r.inflate(-r.w // 2, -r.h // 2).move(-4, -5), rng, 7)
    pygame.draw.polygon(s, (112, 104, 96), hi)
    pygame.draw.polygon(s, (62, 56, 52), pts, 2)


def mine_cart(s, r):
    vert = r.h > r.w
    b = r.inflate(-10, -12) if not vert else r.inflate(-12, -10)
    shadow(s, b, 4, 6, 90)
    face(s, b, (92, 98, 118), (62, 66, 82), 5, 3)
    inner = b.inflate(-8, -10)
    pygame.draw.ellipse(s, (232, 190, 70), inner.move(0, -2))  # stolen gold
    for cx, cy in (((b.x + 7, b.bottom), (b.right - 8, b.bottom)) if not vert else ((b.right, b.y + 7), (b.right, b.bottom - 8))):
        pygame.draw.circle(s, (34, 30, 30), (cx, cy), 5)


def scaffold(s, r):
    b = r.inflate(-4, -4)
    shadow(s, b, 4, 6, 80)
    pygame.draw.rect(s, (60, 46, 32), b)
    pygame.draw.rect(s, WOOD, b, 4)
    vert = b.h > b.w
    n = max(1, (b.h if vert else b.w) // TL)
    for i in range(n):
        if vert:
            cell = R(b.x, b.y + i * b.h // n, b.w, b.h // n)
        else:
            cell = R(b.x + i * b.w // n, b.y, b.w // n, b.h)
        pygame.draw.line(s, WOOD_D, cell.topleft, cell.bottomright, 3)
        pygame.draw.line(s, WOOD_D, (cell.right, cell.top), (cell.left, cell.bottom), 3)
        pygame.draw.rect(s, WOOD, cell, 2)


def workbench(s, r, rng):
    b = r.inflate(-6, -10) if r.w >= r.h else r.inflate(-10, -6)
    shadow(s, b, 4, 6, 80)
    face(s, b, WOOD, WOOD_D, 5, 2)
    for _ in range(max(2, max(b.w, b.h) // 30)):
        x, y = b.x + rng.randint(6, max(7, b.w - 12)), b.y + rng.randint(4, max(5, b.h - 12))
        k = rng.random()
        if k < 0.4:
            pygame.draw.line(s, (180, 184, 192), (x, y), (x + 10, y + 3), 2)  # a wrench
        elif k < 0.7:
            pygame.draw.rect(s, (70, 76, 90), (x, y, 10, 7))  # a gadget
            pygame.draw.circle(s, PINK, (x + 7, y + 3), 2)
        else:
            pygame.draw.circle(s, (210, 160, 60), (x, y + 3), 3)


def poker_table(s, r):
    b = r.inflate(-6, -6)
    shadow(s, b, 4, 6, 90)
    pygame.draw.ellipse(s, (104, 66, 36), b)
    pygame.draw.ellipse(s, (46, 110, 70), b.inflate(-10, -10))
    pygame.draw.rect(s, (240, 236, 226), (b.centerx - 8, b.centery - 5, 6, 9))
    pygame.draw.rect(s, (240, 236, 226), (b.centerx, b.centery - 5, 6, 9))
    pygame.draw.circle(s, PINK, (b.centerx + 14, b.centery + 4), 3)
    pygame.draw.circle(s, CASH, (b.centerx - 15, b.centery + 3), 3)


def crate_bar(s, r):
    """A bar made of crates: a long row of crates with a plank on top."""
    b = r.inflate(-4, -6)
    shadow(s, b, 4, 6, 80)
    vert = b.h > b.w
    step = TL
    for v in range(0, b.h if vert else b.w, step):
        c = R(b.x, b.y + v, b.w, min(step, b.h - v)) if vert else R(b.x + v, b.y, min(step, b.w - v), b.h)
        pygame.draw.rect(s, (150, 106, 62), c.inflate(-2, -2))
        pygame.draw.rect(s, (96, 64, 34), c.inflate(-2, -2), 2)
    if vert:
        pygame.draw.rect(s, WOOD_D, (b.x, b.y, 7, b.h))
    else:
        pygame.draw.rect(s, WOOD_D, (b.x, b.y, b.w, 7))
    pygame.draw.circle(s, (170, 220, 230), (b.x + 14, b.y + 3), 3)  # a glass


def loot_crate(s, r, rng):
    b = r.inflate(-8, -8)
    shadow(s, b, 3, 5, 90)
    pygame.draw.rect(s, (150, 106, 62), b, border_radius=2)
    pygame.draw.rect(s, (96, 64, 34), b, 3, border_radius=2)
    pygame.draw.line(s, (96, 64, 34), b.topleft, b.bottomright, 3)
    pygame.draw.line(s, (96, 64, 34), (b.right - 1, b.top), (b.left, b.bottom - 1), 3)
    if rng.random() < 0.5:
        pygame.draw.circle(s, PINK, (b.right - 7, b.bottom - 7), 4)
    else:
        pygame.draw.rect(s, CASH, (b.right - 10, b.bottom - 6, 12, 6))


def barrels(s, r, rng):
    for cx, cy, rad in ((r.x + 14, r.y + 17, 11), (r.x + 27, r.y + 25, 9)) if rng.random() < 0.6 else ((r.centerx, r.centery, 13),):
        pygame.draw.circle(s, (0, 0, 0), (cx + 3, cy + 4), rad)
        pygame.draw.circle(s, (110, 72, 40), (cx, cy), rad)
        pygame.draw.circle(s, (62, 40, 22), (cx, cy), rad, 2)
        pygame.draw.circle(s, (80, 54, 30), (cx, cy), rad - 4, 1)


# ---------------------------------------------------------------------------------------------------- theme
class Theme(kit.Kit):
    void_rgb = ROCK_D
    ambient = (138, 128, 132)  # the cave falls into deep shadow away from the lanterns

    def __init__(self, world):
        super().__init__(world)
        self._lights_for = {}

    def make(self, key):
        name, var = key
        s = pygame.Surface((TL, TL))
        rr = random.Random(var * 7919 + len(name))
        if name == "rock":  # rough cave rock, zigzag strata
            s.fill(shade(ROCK, (-4, 0, 3)[var % 3]))
            y0 = 8 + var % 3 * 4
            for y in (y0, y0 + 20):
                pts = [(x, y + (4 if (x // 10 + var) % 2 else 0)) for x in range(0, TL + 1, 10)]
                pygame.draw.lines(s, shade(ROCK, -14), False, pts, 2)
            return s
        if name == "dirt":
            s.fill(shade(DIRT, (-3, 0, 3, -1)[var % 4]))
            for _ in range(3):
                x, y = rr.randrange(4, TL - 8), rr.randrange(4, TL - 6)
                pygame.draw.ellipse(s, DIRT_D, (x, y, rr.randint(5, 9), rr.randint(3, 5)))
            return s
        if name == "moss":
            s.fill(MOSS if var % 2 else shade(MOSS, -6))
            for _ in range(4):
                x, y = rr.randrange(3, TL - 3), rr.randrange(5, TL - 2)
                pygame.draw.line(s, MOSS_L, (x, y), (x + rr.randint(-1, 1), y - 4), 1)
            return s
        if name == "planks":
            s.fill(WOOD)
            for y in range(0, TL, 10):
                pygame.draw.line(s, WOOD_D, (0, y), (TL, y), 2)
                jx = (var * 17 + y) % TL
                pygame.draw.line(s, WOOD_D, (jx, y), (jx, y + 9), 1)
            return s
        return super().make(key)

    # ------------------------------------------------------------------ tiles
    def void_bg(self, s, r, tx, ty, rng):
        s.blit(self.tex(("rock", (tx * 7 + ty * 13) % 6)), r)

    def floor(self, s, r, zone, tx, ty, rng):
        look = zone.look if zone is not None else "tunnel"
        if look == "grotto":
            zt = ztiles(zone)
            edge = min(tx - zt.left, zt.right - 1 - tx, ty - zt.top, zt.bottom - 1 - ty)
            if edge <= 1 or ((tx // 2 * 73856093) ^ (ty // 2 * 19349663)) % 3 == 0:  # moss in 2x2 clumps
                s.blit(self.tex(("moss", (tx + ty) % 2)), r)
            else:
                s.blit(self.tex(("dirt", (tx * 5 + ty * 3) % 4)), r)
            return
        s.blit(self.tex(("dirt", (tx * 5 + ty * 3 + (tx * ty) % 5) % 4)), r)

    def wall(self, s, r, tx, ty, lv, rng):
        """Ring walls are the cave's rock; where it meets a room, a dark ragged rim."""
        s.blit(self.tex(("rock", (tx * 7 + ty * 13) % 6)), r)
        mossy = any(self.is_outdoor(self.zone_of(lv, tx + dx, ty + dy)) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        for (dx, dy) in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            if self.zone_of(lv, tx + dx, ty + dy) is None or lv.get(tx + dx, ty + dy) == T.WALL:
                continue
            # a ragged band along that side, inside this tile
            pts = []
            for i in range(0, TL + 1, 8):
                d = 6 + rng.randint(0, 6)
                if dy == 1:
                    pts.append((r.x + i, r.bottom - d))
                elif dy == -1:
                    pts.append((r.x + i, r.y + d))
                elif dx == 1:
                    pts.append((r.right - d, r.y + i))
                else:
                    pts.append((r.x + d, r.y + i))
            if dy == 1:
                poly = pts + [(r.right, r.bottom), (r.x, r.bottom)]
            elif dy == -1:
                poly = pts + [(r.right, r.y), (r.x, r.y)]
            elif dx == 1:
                poly = pts + [(r.right, r.bottom), (r.right, r.y)]
            else:
                poly = pts + [(r.x, r.bottom), (r.x, r.y)]
            pygame.draw.polygon(s, SHADOW, poly)
            pygame.draw.lines(s, MOSS if mossy else shade(ROCK, 14), False, pts, 2)

    def pit(self, s, r, zone, rng):
        s.fill(SHADOW, r)
        pygame.draw.polygon(s, (10, 8, 8), rock_poly(r.inflate(-4, -4), rng, 8))

    def water(self, s, r, lv, tx, ty, rng):
        """The black underground stream."""
        s.fill(STREAM, r)
        for i in range(2):
            wy = r.y + 10 + i * 15 + rng.randint(-2, 2)
            pygame.draw.arc(s, (52, 92, 108), (r.x + rng.randint(0, 12), wy, 18, 7), 0, math.pi, 1)
        for (dx, dy), edge in (((0, -1), (r.x, r.y, TL, 4)), ((0, 1), (r.x, r.bottom - 4, TL, 4)),
                               ((-1, 0), (r.x, r.y, 4, TL)), ((1, 0), (r.right - 4, r.y, 4, TL))):
            if lv.get(tx + dx, ty + dy) not in (T.WATER, T.BRIDGE):
                s.fill(SHADOW, edge)

    def bridge(self, s, r, across):
        """A rope bridge."""
        s.fill(STREAM, r)
        b = r.inflate(0, -10) if across else r.inflate(-10, 0)
        shadow(s, b, 2, 3, 90)
        for i in range(0, TL, 7):
            if across:
                pygame.draw.rect(s, (176, 130, 76), (r.x + i, b.y, 5, b.h))
            else:
                pygame.draw.rect(s, (176, 130, 76), (b.x, r.y + i, b.w, 5))
        rope = (210, 184, 130)
        if across:
            pygame.draw.line(s, rope, (r.x, b.y), (r.right - 1, b.y), 2)
            pygame.draw.line(s, rope, (r.x, b.bottom - 1), (r.right - 1, b.bottom - 1), 2)
        else:
            pygame.draw.line(s, rope, (b.x, r.y), (b.x, r.bottom - 1), 2)
            pygame.draw.line(s, rope, (b.right - 1, r.y), (b.right - 1, r.bottom - 1), 2)

    def crate(self, s, r, zone, rng):
        if rng.random() < 0.55:
            loot_crate(s, r, rng)
        else:
            barrels(s, r, rng)

    def crack(self, s, r):
        """A fake wall of rock in front of the stash."""
        s.blit(self.tex(("rock", 2)), r)
        pts = [(r.x + 8, r.y + 4), (r.x + 17, r.y + 15), (r.x + 12, r.y + 24), (r.x + 24, r.bottom - 5)]
        pygame.draw.lines(s, (20, 16, 14), False, pts, 3)
        pygame.draw.line(s, (20, 16, 14), (r.x + 17, r.y + 15), (r.right - 6, r.y + 10), 2)
        pygame.draw.circle(s, PINK, (r.right - 9, r.bottom - 9), 3)  # a pink mark: someone knows

    def gate(self, s, r):
        """A barred wooden gate."""
        s.fill((40, 28, 20), r)
        for i in range(3, TL, 9):
            pygame.draw.rect(s, WOOD, (r.x + i, r.y + 1, 6, r.h - 2))
        for y in (r.y + 8, r.bottom - 10):
            pygame.draw.rect(s, (60, 62, 70), (r.x, y, r.w, 4))

    # ------------------------------------------------------------------ cover
    def cover(self, s, rect, zone, rng):
        look = zone.look if zone is not None else "tunnel"
        w, h = rect.w // TL, rect.h // TL
        short = min(w, h)
        tiles = [R(x, y, TL, TL) for y in range(rect.y, rect.bottom, TL) for x in range(rect.x, rect.right, TL)]
        if look == "cardroom":
            if short == 1 and w * h > 1:
                crate_bar(s, rect)
            else:
                poker_table(s, rect)
        elif look == "workshop":
            if w * h == 1:
                boulder(s, rect, rng)
            elif short == 1:
                workbench(s, rect, rng)
            else:
                scaffold(s, rect)
        elif look == "mine":
            if w * h == 2:
                mine_cart(s, rect)
            elif short == 1 and w * h > 2:
                scaffold(s, rect)
            else:
                boulder(s, rect, rng)
        else:  # smugglers' cave, tunnels, grotto, stash, den
            if w * h == 1:
                boulder(s, rect, rng)
            elif w * h == 2 and rng.random() < 0.5:
                mine_cart(s, rect)
            elif short == 1:
                scaffold(s, rect)
            else:
                boulder(s, rect, rng)

    # ------------------------------------------------------------------ decor: shared pieces
    def lantern_string(self, zone, lv, rng, zt):
        """Lanterns strung across the room between two posts by the side walls, sagging: ([Item], [light])."""
        if zt.w < 4:
            return [], []
        y = zt.top + max(1, zt.h // 3) if zt.h >= 5 else zt.top + zt.h // 2
        x0, x1 = zt.left * TL + 14, zt.right * TL - 14
        y0 = y * TL + 8
        n = max(2, (x1 - x0) // 210)
        sag = 18
        pts = [(x0 + (x1 - x0) * i / 24, y0 + sag * math.sin(math.pi * i / 24)) for i in range(25)]
        lamps = [(x0 + (x1 - x0) * (i + 0.5) / n, y0 + sag * math.sin(math.pi * (i + 0.5) / n)) for i in range(n)]
        box = R(x0 - 8, y0 - 10, x1 - x0 + 16, sag + 24)

        def draw(s, off):
            ox, oy = off
            for px, py in ((x0, y0), (x1, y0)):  # posts
                pygame.draw.circle(s, (60, 42, 26), (int(px + ox), int(py + oy)), 5)
            pygame.draw.lines(s, (40, 32, 28), False, [(px + ox, py + oy) for px, py in pts], 2)
            for lx, ly in lamps:
                pygame.draw.circle(s, (120, 80, 40), (int(lx + ox), int(ly + oy) + 4), 5)
                pygame.draw.circle(s, LANTERN, (int(lx + ox), int(ly + oy) + 4), 3)
        items = [Item(box, WALL_DECOR, draw)]
        lights = [(lx, ly + 6, 125, LAMP_LIGHT) for lx, ly in lamps]
        if zt.h >= 10:  # a second string lower down
            more_i, more_l = self.lantern_string_at(zt, zt.top + zt.h * 2 // 3)
            items += more_i
            lights += more_l
        return items, lights

    def lantern_string_at(self, zt, y):
        x0, x1 = zt.left * TL + 14, zt.right * TL - 14
        y0 = y * TL + 8
        n = max(2, (x1 - x0) // 210)
        sag = 18
        pts = [(x0 + (x1 - x0) * i / 24, y0 + sag * math.sin(math.pi * i / 24)) for i in range(25)]
        lamps = [(x0 + (x1 - x0) * (i + 0.5) / n, y0 + sag * math.sin(math.pi * (i + 0.5) / n)) for i in range(n)]
        box = R(x0 - 8, y0 - 10, x1 - x0 + 16, sag + 24)

        def draw(s, off):
            ox, oy = off
            pygame.draw.lines(s, (40, 32, 28), False, [(px + ox, py + oy) for px, py in pts], 2)
            for lx, ly in lamps:
                pygame.draw.circle(s, (120, 80, 40), (int(lx + ox), int(ly + oy) + 4), 5)
                pygame.draw.circle(s, LANTERN, (int(lx + ox), int(ly + oy) + 4), 3)
        return [Item(box, WALL_DECOR, draw)], [(lx, ly + 6, 125, LAMP_LIGHT) for lx, ly in lamps]

    def tags(self, zone, lv, rng, zt, n=1, size=46, words=("STREUR",)):
        """Pink tags sprayed on the rock above the room (drawn over the ring wall, spilling onto the rock)."""
        items = []
        y, runs = self.top_runs(zone, lv)
        runs = [r for r in runs if r[1] - r[0] >= 3]
        for _ in range(n):
            if not runs:
                break
            x0, x1 = runs.pop(rng.randrange(len(runs)))
            word = rng.choice(words)
            ang = rng.uniform(-8, 8)
            img = tag_surface(word, size, ang)
            x = rng.randint(x0 * TL, max(x0 * TL, x1 * TL - img.get_width()))
            box = R(x, y * TL + TL - img.get_height() + 4, img.get_width(), img.get_height())
            items.append(Item(box, WALL_DECOR, lambda s, off, box=box, img=img: s.blit(img, box.move(off))))
        return items

    def detail(self, s, r, kind, rng):
        cx, cy = r.x + rng.randint(8, 30), r.y + rng.randint(8, 30)
        if kind == "cash":
            for i in range(rng.randint(1, 3)):
                pygame.draw.rect(s, CASH, (cx - 6 + i * 4, cy - 3 + i * 2, 12, 6))
        elif kind == "coins":
            for i in range(rng.randint(2, 4)):
                pygame.draw.circle(s, (232, 196, 80), (cx + rng.randint(-6, 6), cy + rng.randint(-4, 4)), 3)
        elif kind == "drip":
            sh = pygame.Surface((16, 9), pygame.SRCALPHA)
            pygame.draw.ellipse(sh, (60, 96, 110, 120), sh.get_rect())
            s.blit(sh, (cx - 8, cy - 4))
        elif kind == "tools":
            pygame.draw.line(s, (170, 174, 182), (cx - 6, cy - 3), (cx + 6, cy + 3), 2)
            pygame.draw.circle(s, (110, 72, 40), (cx + 7, cy + 4), 3)
        elif kind == "mushroom":
            for i in range(rng.randint(2, 3)):
                x, y = cx + rng.randint(-7, 7), cy + rng.randint(-5, 5)
                pygame.draw.circle(s, (220, 206, 180), (x, y + 2), 2)
                pygame.draw.circle(s, (196, 96, 120), (x, y), 4)
        elif kind == "pebbles":
            for i in range(3):
                pygame.draw.circle(s, (78, 68, 60), (cx + rng.randint(-8, 8), cy + rng.randint(-5, 5)), 2)

    # ------------------------------------------------------------------ rooms
    def _room(self, zone, lv, rng, zt, kinds, tags=1):
        items, self._lights_for[zone.id] = self.lantern_string(zone, lv, rng, zt)
        items += self.tags(zone, lv, rng, zt, tags, words=("STREUR", "STREUR", "5$", "KEEP OUT"))
        items += self.details(zone, lv, rng, zt, kinds, 3 + zt.w * zt.h // 45)
        return items

    def decor_smugglers(self, zone, lv, rng, zt):
        return self._room(zone, lv, rng, zt, ("cash", "pebbles", "drip", "coins"))

    def decor_workshop(self, zone, lv, rng, zt):
        return self._room(zone, lv, rng, zt, ("tools", "tools", "pebbles"))

    def decor_cardroom(self, zone, lv, rng, zt):
        return self._room(zone, lv, rng, zt, ("cash", "cash", "coins"))

    def decor_mine(self, zone, lv, rng, zt):
        items = self._room(zone, lv, rng, zt, ("pebbles", "drip"))
        if zt.h >= 4:  # cart tracks along the room
            y = (zt.bottom - 2) * TL + 14
            tr = R(zt.left * TL, y - 6, zt.w * TL, 14)
            items.append(Item(tr, DETAIL, lambda s, off, tr=tr: _tracks(s, tr.move(off))))
        items += self.supports(zone, lv, zt)
        return items

    def supports(self, zone, lv, zt):
        """Timber supports on the side walls."""
        items = []
        for side in ("left", "right"):
            x, ys = self.side_tiles(zone, lv, side)
            for y in ys[::4]:
                br = R(x * TL, y * TL, TL, TL)
                items.append(Item(br, WALL_DECOR, lambda s, off, br=br: _support(s, br.move(off))))
        return items

    def decor_tunnel(self, zone, lv, rng, zt):
        items = self.supports(zone, lv, zt)
        lights = [((x + 0.5) * TL, (y + 0.5) * TL, 110, LAMP_LIGHT) for x, y in self._every(zt, 6)]
        for lx, ly in [(l[0], l[1]) for l in lights]:
            items.append(Item(R(int(lx) - 8, int(ly) - 8, 16, 16), WALL_DECOR,
                              lambda s, off, lx=lx, ly=ly: _hanging_lamp(s, int(lx + off[0]), int(ly + off[1]))))
        self._lights_for[zone.id] = lights
        if zt.w * zt.h >= 12:
            items += self.details(zone, lv, rng, zt, ("pebbles", "drip"), 1 + zt.w * zt.h // 50)
        return items

    @staticmethod
    def _every(zt, step):
        if zt.w >= zt.h:
            return [(x, zt.top + zt.h // 2) for x in range(zt.left + step // 2, zt.right, step)]
        return [(zt.left + zt.w // 2, y) for y in range(zt.top + step // 2, zt.bottom, step)]

    def decor_grotto(self, zone, lv, rng, zt):
        cx, cy = zone.rect.center
        rad = max(80, min(zone.rect.w, zone.rect.h) // 3)
        pool = R(cx - rad, cy - rad // 2, 2 * rad, rad)
        self._lights_for[zone.id] = [(cx, cy, int(rad * 1.6), (70, 84, 90))]  # the skylight
        items = [Item(pool.inflate(40, 40), DETAIL, lambda s, off, p=pool: _skylight(s, p.move(off)))]
        items += self.details(zone, lv, rng, zt, ("mushroom", "mushroom", "drip"), 4 + zt.w * zt.h // 40)
        return items

    def decor_stash(self, zone, lv, rng, zt):
        self._lights_for[zone.id] = [(zone.rect.centerx, zone.rect.centery, 120, LAMP_LIGHT)]
        items = self.tags(zone, lv, rng, zt, 1, words=("MINE",))
        items += self.details(zone, lv, rng, zt, ("cash", "coins", "coins"), 6)
        return items

    def decor_den(self, zone, lv, rng, zt):
        items = []
        pw = max(4, min(zt.w - 2, int(zt.w * 0.5)))
        pd = 3 if zt.h >= 9 else 2
        plat = R((zt.left + (zt.w - pw) // 2) * TL, zt.top * TL, pw * TL, pd * TL)
        items.append(Item(plat.inflate(8, 12), DETAIL, lambda s, off, p=plat: _platform(s, p.move(off))))
        y = zt.top - 1
        tx = zt.left + zt.w // 2
        if lv.get(tx, y) == T.WALL:  # the crate throne against the wall
            th = R(tx * TL - 20, y * TL + 4, 2 * TL, TL + 24)
            items.append(Item(th.inflate(10, 10), WALL_DECOR, lambda s, off, th=th: _crate_throne(s, th.move(off))))
        items += self.tags(zone, lv, rng, zt, 1, size=64, words=("STREUR",))
        x_l, x_r = self.lantern_x(zone, zt)
        items += x_l
        self._lights_for[zone.id] = x_r
        items += self.details(zone, lv, rng, zt, ("cash", "coins", "coins", "cash"), 4 + zt.w * zt.h // 50)
        return items

    def lantern_x(self, zone, zt):
        """Two lantern strings crossing over the den: ([Item], [light])."""
        zr = zone.rect.inflate(-40, -40)
        lines = [(zr.topleft, zr.bottomright), ((zr.right, zr.top), (zr.left, zr.bottom))]
        lamps = []
        for (ax, ay), (bx, by) in lines:
            for k in (0.2, 0.4, 0.6, 0.8):
                lamps.append((ax + (bx - ax) * k, ay + (by - ay) * k))

        def draw(s, off):
            ox, oy = off
            for (ax, ay), (bx, by) in lines:
                pygame.draw.line(s, (40, 32, 28), (ax + ox, ay + oy), (bx + ox, by + oy), 2)
            for lx, ly in lamps:
                pygame.draw.circle(s, (120, 80, 40), (int(lx + ox), int(ly + oy)), 5)
                pygame.draw.circle(s, LANTERN, (int(lx + ox), int(ly + oy)), 3)
        return [Item(zr.inflate(12, 12), WALL_DECOR, draw)], [(lx, ly, 130, LAMP_LIGHT) for lx, ly in lamps]

    def lights(self, zone, lv, rng):
        return self._lights_for.pop(zone.id, [])


# ---------------------------------------------------------------------------------------------------- decor drawers
def _tracks(s, r):
    for y in (r.y + 2, r.bottom - 3):
        pygame.draw.line(s, (70, 66, 64), (r.x, y), (r.right - 1, y), 2)
    for x in range(r.x + 4, r.right, 14):
        pygame.draw.line(s, (92, 70, 48), (x, r.y), (x, r.bottom - 1), 3)


def _support(s, r):
    pygame.draw.rect(s, WOOD_D, (r.centerx - 5, r.y, 10, r.h))
    pygame.draw.rect(s, WOOD, (r.centerx - 4, r.y, 8, r.h))


def _hanging_lamp(s, x, y):
    pygame.draw.circle(s, (120, 80, 40), (x, y), 6)
    pygame.draw.circle(s, LANTERN, (x, y), 4)


def _skylight(s, r):
    sh = pygame.Surface(r.size, pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (40, 70, 80, 200), sh.get_rect())
    pygame.draw.ellipse(sh, (90, 130, 140, 90), sh.get_rect().inflate(-r.w // 3, -r.h // 3))
    s.blit(sh, r)


def _platform(s, r):
    shadow(s, r, 4, 6, 100)
    pygame.draw.rect(s, WOOD, r)
    for y in range(r.y, r.bottom - 6, 12):
        pygame.draw.line(s, WOOD_D, (r.x, y), (r.right - 1, y), 2)
    for x in range(r.x + 30, r.right, 60):
        pygame.draw.line(s, WOOD_D, (x, r.y), (x, r.bottom - 7), 1)
    pygame.draw.rect(s, (70, 46, 24), (r.x, r.bottom - 7, r.w, 7))
    for k in (0.18, 0.82):  # gold piles on the boards
        gx = int(r.x + r.w * k)
        pygame.draw.ellipse(s, (180, 140, 40), (gx - 30, r.centery - 10, 60, 24))
        pygame.draw.ellipse(s, (236, 196, 76), (gx - 24, r.centery - 10, 48, 16))
        pygame.draw.rect(s, CASH, (gx + 18, r.centery - 18, 12, 7))


def _crate_throne(s, r):
    b = R(r.x + 14, r.y + 4, r.w - 28, r.h - 8)
    shadow(s, b, 4, 6, 100)
    pygame.draw.rect(s, (160, 116, 70), b)
    pygame.draw.rect(s, (96, 64, 34), b, 3)
    pygame.draw.rect(s, (176, 130, 80), (b.x + 6, b.y - 8, b.w - 12, 14))
    pygame.draw.rect(s, (96, 64, 34), (b.x + 6, b.y - 8, b.w - 12, 14), 2)
    pygame.draw.rect(s, PINK, (b.x + 8, b.y + 10, b.w - 16, 12))
