"""Floor 2, David's Domain: David's castle (canvas boards F2Main, F2RoomHall, F2RoomThrone).

Cold grey flagstones and stone walls in a blue shadow (ambient), warm pools from torches and braziers, David-blue
banners on the walls. Great halls with feast tables and a hearth, armories with weapon racks and armour, dungeons with
straw and chains, a cobbled courtyard behind battlements, a moat with drawbridges, and the throne room (boss rooms):
the throne on a dais, a crimson carpet and pillars."""
import math

import pygame

from .. import tilemap as T
from . import kit
from .common import shade, shadow
from .kit import face, seeded, ztiles
from .plan import DETAIL, WALL_DECOR, Item

R = pygame.Rect
TL = T.TILE

STONE, FLAG, MOSS = (107, 110, 118), (84, 87, 95), (94, 112, 72)
BLUE, BLUE_D, CRIMSON, CRIMSON_D = (47, 79, 143), (32, 56, 104), (138, 42, 42), (100, 28, 30)
OAK, OAK_D, TORCH, GOLD = (110, 74, 44), (78, 52, 30), (240, 162, 74), (212, 180, 90)
GROUT, CAP, CAP_EDGE = (52, 54, 60), (34, 36, 42), (58, 60, 68)
BRICK, MORTAR = (98, 101, 110), (66, 68, 76)
WATER, WATER_L = (38, 62, 72), (70, 104, 114)
IRON, IRON_L = (60, 62, 70), (118, 122, 132)
HAY, HAY_D = (214, 180, 96), (176, 142, 66)

DARK_LOOKS = ("dungeon", "cells")
TORCH_LIGHT = (120, 78, 30)


# ---------------------------------------------------------------------------------------------------- props
def armour(s, r):
    cx, cy = r.centerx, r.centery
    pygame.draw.ellipse(s, (0, 0, 0), (cx - 13, cy + 8, 28, 10))
    pygame.draw.rect(s, (150, 156, 166), (cx - 8, cy - 4, 16, 18), border_radius=4)  # body
    pygame.draw.circle(s, (176, 182, 192), (cx, cy - 10), 7)  # helm
    pygame.draw.line(s, (40, 42, 50), (cx - 4, cy - 10), (cx + 4, cy - 10), 2)  # visor slit
    pygame.draw.line(s, (196, 200, 208), (cx + 11, cy - 16), (cx + 11, cy + 14), 2)  # spear
    pygame.draw.polygon(s, (220, 224, 230), [(cx + 11, cy - 21), (cx + 8, cy - 14), (cx + 14, cy - 14)])


def feast_table(s, r, rng):
    vert = r.h > r.w
    b = r.inflate(-4, -4)
    shadow(s, b, 4, 6, 80)
    if vert:
        for x in (b.x, b.right - 6):
            pygame.draw.rect(s, OAK_D, (x, b.y + 3, 6, b.h - 6), border_radius=2)
        top = R(b.x + 9, b.y, b.w - 18, b.h)
    else:
        for y in (b.y, b.bottom - 6):
            pygame.draw.rect(s, OAK_D, (b.x + 3, y, b.w - 6, 6), border_radius=2)
        top = R(b.x, b.y + 9, b.w, b.h - 18)
    face(s, top, OAK, OAK_D, 4)
    n = max(2, (max(top.w, top.h) // TL) * 2)
    for i in range(n):
        k = (i + 0.5) / n
        x, y = (top.centerx, int(top.y + k * top.h)) if vert else (int(top.x + k * top.w), top.centery - 2)
        if rng.random() < 0.25:
            pygame.draw.ellipse(s, (196, 120, 56), (x - 8, y - 5, 16, 10))  # a roast
        elif rng.random() < 0.3:
            pygame.draw.ellipse(s, CRIMSON, (x - 6, y - 4, 12, 8))  # wine
        else:
            pygame.draw.circle(s, GOLD, (x, y), 4)  # plate


def weapon_rack(s, r):
    vert = r.h > r.w
    b = r.inflate(-6, -10) if not vert else r.inflate(-10, -6)
    shadow(s, b, 4, 6, 80)
    face(s, b, OAK, OAK_D, 4, 2)
    n = max(2, (b.h if vert else b.w) // 14)
    for i in range(n):
        k = (i + 0.5) / n
        if vert:
            y = int(b.y + k * b.h)
            pygame.draw.line(s, (200, 204, 212), (b.x + 2, y), (b.right - 3, y), 2)
        else:
            x = int(b.x + k * b.w)
            pygame.draw.line(s, (200, 204, 212), (x, b.y + 2), (x, b.bottom - 4), 2)
            pygame.draw.polygon(s, (226, 230, 236), [(x, b.y - 3), (x - 3, b.y + 3), (x + 3, b.y + 3)])
    if b.w >= 60 and not vert:  # a shield
        pygame.draw.circle(s, BLUE, (b.centerx, b.centery), 9)
        pygame.draw.circle(s, GOLD, (b.centerx, b.centery), 9, 2)


def pillar(s, r):
    """A square stone pillar (one per tile, or one big one)."""
    b = r.inflate(-6, -6)
    shadow(s, b, 5, 7, 90)
    pygame.draw.rect(s, (92, 95, 104), b, border_radius=3)
    pygame.draw.rect(s, (124, 128, 138), b.inflate(-8, -8), border_radius=2)
    pygame.draw.rect(s, (70, 72, 80), b, 2, border_radius=3)


def well(s, r):
    cx, cy = r.center
    pygame.draw.ellipse(s, (0, 0, 0), (cx - 16, cy - 8, 38, 30))
    pygame.draw.circle(s, (120, 116, 108), (cx, cy), 17)
    pygame.draw.circle(s, (20, 30, 36), (cx, cy), 11)
    pygame.draw.line(s, OAK_D, (cx - 18, cy - 4), (cx + 18, cy - 4), 3)


def cart(s, r):
    vert = r.h > r.w
    b = r.inflate(-8, -12) if not vert else r.inflate(-12, -8)
    shadow(s, b, 4, 6, 80)
    face(s, b, OAK, OAK_D, 4, 2)
    for i in range(b.x + 6, b.right - 4, 8) if not vert else ():
        pygame.draw.line(s, OAK_D, (i, b.y + 2), (i, b.bottom - 5), 1)
    wheels = ((b.x + 8, b.bottom), (b.right - 8, b.bottom)) if not vert else ((b.right, b.y + 8), (b.right, b.bottom - 8))
    for w in wheels:
        pygame.draw.circle(s, (60, 42, 26), w, 7)
        pygame.draw.circle(s, (120, 90, 56), w, 7, 2)
    if not vert:
        pygame.draw.ellipse(s, HAY, (b.x + 6, b.y + 2, b.w - 12, b.h - 8))


def hay_bale(s, r):
    b = R(r.x + 5, r.y + 9, r.w - 10, r.h - 16)
    shadow(s, b, 3, 5, 80)
    face(s, b, HAY, HAY_D, 5, 3)
    for y in (b.y + 5, b.y + 11):
        pygame.draw.line(s, (190, 150, 70), (b.x + 3, y), (b.right - 4, y), 1)
    pygame.draw.line(s, (120, 80, 40), (b.x + 9, b.y), (b.x + 9, b.bottom - 1), 2)
    pygame.draw.line(s, (120, 80, 40), (b.right - 10, b.y), (b.right - 10, b.bottom - 1), 2)


def barrels(s, r, rng):
    for cx, cy, rad in ((r.x + 14, r.y + 18, 11), (r.x + 27, r.y + 25, 9)) if rng.random() < 0.7 else ((r.centerx, r.centery, 13),):
        pygame.draw.circle(s, (0, 0, 0), (cx + 3, cy + 4), rad)
        pygame.draw.circle(s, (120, 80, 46), (cx, cy), rad)
        pygame.draw.circle(s, (70, 48, 28), (cx, cy), rad, 2)
        pygame.draw.circle(s, (90, 62, 36), (cx, cy), rad - 4, 1)


# ---------------------------------------------------------------------------------------------------- theme
class Theme(kit.Kit):
    void_rgb = (10, 10, 16)
    ambient = (150, 160, 198)  # cold blue shadow; the torch pools are added after it

    def make(self, key):
        name, var = key
        s = pygame.Surface((TL, TL))
        if name in ("flag", "dark"):  # var: tone (0-5) + 6 * join (0 none, 1 joins the tile on its right, 2 on its left)
            base_rgb = (98, 101, 110) if name == "flag" else (78, 80, 88)
            tone, join = var % 6, var // 6
            s.fill(shade(base_rgb, -18))  # grout, close to the stone
            col = shade(base_rgb, (-9, -2, 6, -5, 3, 10)[tone])
            x0 = 0 if join == 2 else 2
            x1 = TL if join == 1 else TL - 2
            pygame.draw.rect(s, col, (x0, 2, x1 - x0, 36))
            pygame.draw.line(s, shade(col, 8), (x0, 2), (x1 - 1, 2), 1)  # a worn top edge
            pygame.draw.line(s, shade(col, -9), (6 + tone * 5, 14 + tone * 3), (14 + tone * 5, 16 + tone * 3), 1)
            return s
        if name == "cobble":
            s.fill((70, 68, 64))
            for row in range(4):
                for col in range(4):
                    x = col * 10 + (5 if row % 2 else 0) + 5
                    y = row * 10 + 5
                    tone = shade((120, 116, 108), ((row * 7 + col * 3 + var) % 5 - 2) * 5)
                    pygame.draw.circle(s, tone, (x % TL, y), 4)
            return s
        if name == "dais":
            s.fill((128, 131, 140))
            pygame.draw.rect(s, (116, 119, 128), s.get_rect(), 1)
            return s
        return super().make(key)

    # ------------------------------------------------------------------ tiles
    def floor(self, s, r, zone, tx, ty, rng):
        look = zone.look if zone is not None else "corridor"
        if look == "courtyard":
            s.blit(self.tex(("cobble", (tx * 7 + ty * 13) % 5)), r)
            if (tx * 31 + ty * 17) % 7 == 0:  # moss between the cobbles
                pygame.draw.circle(s, MOSS, (r.x + rng.randint(6, 34), r.y + rng.randint(6, 34)), rng.randint(4, 8))
            return
        name = "dark" if look in DARK_LOOKS else "flag"
        pair = (tx // 2 + ty) % 3 == 0  # now and then two tiles make one long stone
        join = (1 if tx % 2 == 0 else 2) if pair else 0
        tone = ((tx // 2 if pair else tx) * 5 + ty * 3 + ((tx // 2 if pair else tx) * ty) % 7) % 6
        s.blit(self.tex((name, tone + 6 * join)), r)
        if look in DARK_LOOKS and rng.random() < 0.08:
            pygame.draw.circle(s, shade(MOSS, -20), (r.x + rng.randint(6, 34), r.y + rng.randint(6, 34)), rng.randint(3, 7))

    def wall(self, s, r, tx, ty, lv, rng):
        below = self.zone_of(lv, tx, ty + 1)
        near = [self.zone_of(lv, tx + dx, ty + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        if any(self.is_outdoor(z) for z in near):  # battlements round the courtyard
            s.fill((86, 88, 96), r)
            for i in range(0, TL, 20):
                pygame.draw.rect(s, (112, 115, 124), (r.x + i + 2, r.y + 2, 14, 14))
                pygame.draw.rect(s, (70, 72, 80), (r.x + i + 2, r.y + 2, 14, 14), 1)
            pygame.draw.line(s, (60, 62, 70), (r.x, r.y + 20), (r.right - 1, r.y + 20), 2)
            return
        if below is not None and lv.get(tx, ty + 1) != T.WALL:  # a stone face toward the room
            s.fill(CAP, (r.x, r.y, r.w, 10))
            s.fill(BRICK, (r.x, r.y + 10, r.w, 30))
            for i, y in enumerate(range(r.y + 10, r.bottom, 10)):
                pygame.draw.line(s, MORTAR, (r.x, y), (r.right - 1, y), 1)
                off = 0 if (i + ty) % 2 else 13
                for x in range(r.x + off - 26, r.right, 26):
                    if x >= r.x:
                        pygame.draw.line(s, MORTAR, (x, y), (x, min(r.bottom - 1, y + 9)), 1)
            s.fill((44, 46, 52), (r.x, r.bottom - 3, r.w, 3))
            return
        s.fill(CAP, r)
        for (dx, dy), edge in (((0, 1), (r.x, r.bottom - 3, r.w, 3)), ((1, 0), (r.right - 3, r.y, 3, r.h)),
                               ((-1, 0), (r.x, r.y, 3, r.h))):
            if self.zone_of(lv, tx + dx, ty + dy) is not None:
                s.fill(CAP_EDGE, edge)

    def pit(self, s, r, zone, rng):
        s.fill((74, 76, 84), r)
        pygame.draw.rect(s, (12, 12, 16), r.inflate(-8, -8), border_radius=3)
        pygame.draw.rect(s, (110, 112, 120), r, 2)

    def water(self, s, r, lv, tx, ty, rng):
        """The moat."""
        s.fill(WATER, r)
        for i in range(2):
            wy = r.y + 10 + i * 15 + rng.randint(-2, 2)
            pygame.draw.arc(s, WATER_L, (r.x + rng.randint(0, 12), wy, 18, 7), 0, math.pi, 1)
        for (dx, dy), edge in (((0, -1), (r.x, r.y, TL, 4)), ((0, 1), (r.x, r.bottom - 4, TL, 4)),
                               ((-1, 0), (r.x, r.y, 4, TL)), ((1, 0), (r.right - 4, r.y, 4, TL))):
            if lv.get(tx + dx, ty + dy) not in (T.WATER, T.BRIDGE):
                s.fill((96, 98, 106), edge)

    def bridge(self, s, r, across):
        """A drawbridge: oak planks with iron bands."""
        s.fill(WATER, r)
        b = r.inflate(0, -6) if across else r.inflate(-6, 0)
        shadow(s, b, 2, 3, 80)
        s.fill(OAK, b)
        for i in range(0, TL, 8):
            if across:
                pygame.draw.line(s, OAK_D, (r.x + i, b.y), (r.x + i, b.bottom - 1), 2)
            else:
                pygame.draw.line(s, OAK_D, (b.x, r.y + i), (b.right - 1, r.y + i), 2)
        if across:
            for y in (b.y + 3, b.bottom - 4):
                pygame.draw.line(s, IRON, (r.x, y), (r.right - 1, y), 2)
        else:
            for x in (b.x + 3, b.right - 4):
                pygame.draw.line(s, IRON, (x, r.y), (x, r.bottom - 1), 2)

    def crate(self, s, r, zone, rng):
        look = zone.look if zone is not None else "corridor"
        if look in ("courtyard", "dungeon", "cells") or (look == "armory" and rng.random() < 0.4):
            hay_bale(s, r)
        else:
            barrels(s, r, rng)

    def crack(self, s, r):
        s.fill(CAP, (r.x, r.y, r.w, 10))
        s.fill(BRICK, (r.x, r.y + 10, r.w, 30))
        for y in range(r.y + 10, r.bottom, 10):
            pygame.draw.line(s, MORTAR, (r.x, y), (r.right - 1, y), 1)
        pts = [(r.x + 8, r.y + 11), (r.x + 17, r.y + 20), (r.x + 12, r.y + 29), (r.x + 24, r.bottom - 3)]
        pygame.draw.lines(s, (24, 22, 26), False, pts, 3)
        pygame.draw.line(s, (24, 22, 26), (r.x + 17, r.y + 20), (r.right - 7, r.y + 15), 2)

    def gate(self, s, r):
        """A portcullis."""
        s.fill((22, 22, 28), r)
        for i in range(4, TL, 9):
            pygame.draw.line(s, IRON_L, (r.x + i, r.y), (r.x + i, r.bottom - 1), 3)
        for j in range(6, TL, 12):
            pygame.draw.line(s, IRON, (r.x, r.y + j), (r.right - 1, r.y + j), 3)
        for i in range(4, TL, 9):
            pygame.draw.polygon(s, IRON_L, [(r.x + i - 2, r.bottom - 5), (r.x + i + 2, r.bottom - 5), (r.x + i, r.bottom - 1)])

    # ------------------------------------------------------------------ cover
    def cover(self, s, rect, zone, rng):
        look = zone.look if zone is not None else "corridor"
        w, h = rect.w // TL, rect.h // TL
        short = min(w, h)
        tiles = [R(x, y, TL, TL) for y in range(rect.y, rect.bottom, TL) for x in range(rect.x, rect.right, TL)]
        if look == "courtyard":
            if w * h == 1:
                well(s, rect)
            elif short == 1:
                cart(s, rect)
            else:
                for t in tiles:
                    hay_bale(s, t)
        elif look == "greathall":
            if w * h == 1:
                armour(s, rect)
            elif short == 1:
                feast_table(s, rect, rng)
            else:
                rows = range(rect.y, rect.bottom, TL) if w >= h else range(rect.x, rect.right, TL)
                for v in rows:
                    feast_table(s, R(rect.x, v, rect.w, TL) if w >= h else R(v, rect.y, TL, rect.h), rng)
        elif look == "armory":
            if w * h == 1:
                armour(s, rect)
            elif short == 1:
                weapon_rack(s, rect)
            else:
                for y in range(rect.y, rect.bottom, TL):
                    weapon_rack(s, R(rect.x, y, rect.w, TL))
        elif look in ("throne", "dungeon", "cells"):
            if w == h:
                pillar(s, rect)
            else:
                for t in tiles:
                    pillar(s, t)
        else:  # corridors: suits of armour, pillars
            if w * h == 1:
                armour(s, rect)
            else:
                for t in tiles:
                    pillar(s, t)

    # ------------------------------------------------------------------ decor: shared pieces
    def torches(self, zone, lv, rng, zt, every=4, top=True):
        """Torches on the side walls (and the top wall): ([Item], [light])."""
        items, lights = [], []
        for side in ("left", "right"):
            x, ys = self.side_tiles(zone, lv, side)
            for y in ys[1::every]:
                tr = R(x * TL, y * TL, TL, TL)
                items.append(Item(tr, WALL_DECOR, lambda s, off, tr=tr, side=side: _torch(s, tr.move(off), side)))
                lights.append(((x + (1.2 if side == "left" else -0.2)) * TL, (y + 0.5) * TL, 150, TORCH_LIGHT))
        if top:
            y, runs = self.top_runs(zone, lv)
            for x0, x1 in runs:
                for x in range(x0 + 1, x1 - 1, every + 1):
                    tr = R(x * TL, y * TL, TL, TL)
                    items.append(Item(tr, WALL_DECOR, lambda s, off, tr=tr: _torch(s, tr.move(off), "top")))
                    lights.append(((x + 0.5) * TL, (y + 1.3) * TL, 150, TORCH_LIGHT))
        return items, lights

    def banners(self, zone, lv, rng, zt, every=4, skip=()):
        items = []
        y, runs = self.top_runs(zone, lv)
        for x0, x1 in runs:
            for x in range(x0 + 1, x1 - 1, every):
                if x in skip:
                    continue
                br = R(x * TL, y * TL, TL, TL + 22)
                items.append(Item(br, WALL_DECOR, lambda s, off, br=br: _banner(s, br.move(off))))
        return items

    def detail(self, s, r, kind, rng):
        cx, cy = r.x + rng.randint(8, 30), r.y + rng.randint(8, 30)
        if kind == "rushes":
            for _ in range(rng.randint(3, 6)):
                a = rng.uniform(0, math.pi)
                l = rng.randint(5, 10)
                pygame.draw.line(s, (150, 132, 76), (cx, cy), (cx + int(math.cos(a) * l), cy + int(math.sin(a) * l)), 1)
        elif kind == "straw":
            for _ in range(rng.randint(6, 10)):
                x, y = cx + rng.randint(-8, 8), cy + rng.randint(-6, 6)
                pygame.draw.line(s, HAY_D, (x, y), (x + rng.randint(-5, 5), y + rng.randint(-3, 3)), 1)
        elif kind == "bones":
            pygame.draw.line(s, (200, 196, 180), (cx - 6, cy), (cx + 6, cy + 2), 3)
            pygame.draw.circle(s, (200, 196, 180), (cx - 7, cy), 3)
            pygame.draw.circle(s, (200, 196, 180), (cx + 7, cy + 2), 3)
        elif kind == "grate":
            pygame.draw.rect(s, (40, 40, 46), (cx - 9, cy - 9, 18, 18))
            for i in range(-6, 7, 4):
                pygame.draw.line(s, IRON_L, (cx + i, cy - 8), (cx + i, cy + 8), 1)
        elif kind == "puddle":
            sh = pygame.Surface((22, 12), pygame.SRCALPHA)
            pygame.draw.ellipse(sh, (70, 100, 110, 110), sh.get_rect())
            s.blit(sh, (cx - 11, cy - 6))

    # ------------------------------------------------------------------ rooms
    def decor_greathall(self, zone, lv, rng, zt):
        items = []
        if zt.w >= 5:  # the blue runner down the middle
            aw = 2 if zt.w >= 10 else 1
            run = R((zt.left + (zt.w - aw) // 2) * TL, zt.top * TL, aw * TL, zt.h * TL)
            items.append(Item(run, DETAIL, lambda s, off, run=run: _runner(s, run.move(off), BLUE, GOLD)))
        y, runs = self.top_runs(zone, lv)
        hearth = None
        if runs:
            x0, x1 = max(runs, key=lambda r: r[1] - r[0])
            if x1 - x0 >= 3:
                hx = (x0 + x1) // 2 - 1
                hearth = R(hx * TL, y * TL, 3 * TL, TL)
                items.append(Item(hearth.inflate(0, 16).move(0, 8), WALL_DECOR, lambda s, off, h=hearth: _hearth(s, h.move(off))))
        skip = set(range(hearth.x // TL - 1, hearth.right // TL + 1)) if hearth else ()
        items += self.banners(zone, lv, rng, zt, skip=skip)
        t_items, self._lights_for[zone.id] = self.torches(zone, lv, rng, zt, top=False)
        if hearth:
            self._lights_for[zone.id].append((hearth.centerx, hearth.bottom + 30, 200, (150, 90, 36)))
        items += t_items
        items += self.details(zone, lv, rng, zt, ("rushes", "rushes", "bones"), 3 + zt.w * zt.h // 40)
        return items

    def decor_armory(self, zone, lv, rng, zt):
        items = []
        y, runs = self.top_runs(zone, lv)
        for x0, x1 in runs:
            if x1 - x0 >= 2:
                rr = R(x0 * TL, y * TL, (x1 - x0) * TL, TL)
                items.append(Item(rr, WALL_DECOR, lambda s, off, rr=rr: _wall_weapons(s, rr.move(off))))
        t_items, self._lights_for[zone.id] = self.torches(zone, lv, rng, zt, top=False)
        items += t_items
        items += self.details(zone, lv, rng, zt, ("rushes", "straw"), 2 + zt.w * zt.h // 60)
        return items

    def decor_dungeon(self, zone, lv, rng, zt):
        items = []
        y, runs = self.top_runs(zone, lv)
        for x0, x1 in runs:
            for x in range(x0, x1, 3):
                cr = R(x * TL, y * TL, TL, TL)
                items.append(Item(cr, WALL_DECOR, lambda s, off, cr=cr: _chains(s, cr.move(off))))
        t_items, self._lights_for[zone.id] = self.torches(zone, lv, rng, zt, every=6, top=False)
        items += t_items
        items += self.details(zone, lv, rng, zt, ("straw", "straw", "bones", "grate", "puddle"), 3 + zt.w * zt.h // 40)
        return items

    def decor_cells(self, zone, lv, rng, zt):
        items = []
        y, runs = self.top_runs(zone, lv)
        for x0, x1 in runs:
            br = R(x0 * TL, y * TL, (x1 - x0) * TL, TL)
            items.append(Item(br, WALL_DECOR, lambda s, off, br=br: _bars(s, br.move(off))))
        self._lights_for[zone.id] = [(zone.rect.centerx, zone.rect.y + 40, 120, (90, 60, 26))]
        items += self.details(zone, lv, rng, zt, ("straw", "bones", "puddle"), 4)
        return items

    def decor_corridor(self, zone, lv, rng, zt):
        items, self._lights_for[zone.id] = self.torches(zone, lv, rng, zt, every=5)
        if zt.w * zt.h >= 12:
            items += self.details(zone, lv, rng, zt, ("rushes",), 1 + zt.w * zt.h // 60)
        return items

    def decor_courtyard(self, zone, lv, rng, zt):
        self._lights_for[zone.id] = [((zt.left + zt.w * k) * TL, (zt.top + zt.h / 2) * TL, 170, (60, 50, 30)) for k in (0.25, 0.75)]
        return self.details(zone, lv, rng, zt, ("straw", "straw", "puddle"), 3 + zt.w * zt.h // 40)

    def decor_throne(self, zone, lv, rng, zt):
        items = []
        dw = max(3, min(zt.w - 4, int(zt.w * 0.36)))
        dd = 3 if zt.h >= 9 else 2
        dais = R((zt.left + (zt.w - dw) // 2) * TL, zt.top * TL, dw * TL, dd * TL)
        items.append(Item(dais.inflate(8, 8), DETAIL, lambda s, off, d=dais: _dais(s, d.move(off))))
        cw = 2 if zt.w >= 9 else 1
        carpet = R((zt.left + (zt.w - cw) // 2) * TL, dais.bottom, cw * TL, zone.rect.bottom - dais.bottom)
        items.append(Item(carpet, DETAIL, lambda s, off, c=carpet: _runner(s, c.move(off), CRIMSON, GOLD)))
        y = zt.top - 1
        tx = zt.left + zt.w // 2
        if lv.get(tx, y) == T.WALL:  # the throne, its back against the wall, a banner above it
            th = R(tx * TL - 40, y * TL, 3 * TL, TL)
            items.append(Item(th.inflate(10, 70).move(0, 30), WALL_DECOR, lambda s, off, th=th: _throne(s, th.move(off))))
        lights = []
        for side in ("left", "right"):  # braziers on the side walls
            x, ys = self.side_tiles(zone, lv, side)
            for yy in ys[1::max(2, len(ys) // 3 or 1)][:3]:
                br = R(x * TL, yy * TL, TL, TL)
                items.append(Item(br, WALL_DECOR, lambda s, off, br=br: _brazier(s, br.move(off))))
                lights.append(((x + (1.3 if side == "left" else -0.3)) * TL, (yy + 0.5) * TL, 170, (140, 84, 30)))
        lights.append((dais.centerx, dais.centery, 170, (64, 50, 28)))
        self._lights_for[zone.id] = lights
        return items

    def lights(self, zone, lv, rng):
        return self._lights_for.pop(zone.id, [])

    def __init__(self, world):
        super().__init__(world)
        self._lights_for = {}  # zone id -> lights found while placing its decor (torches, hearth, braziers)


# ---------------------------------------------------------------------------------------------------- decor drawers
def _torch(s, r, side):
    if side == "top":
        x, y = r.centerx, r.y + 24
    else:
        x, y = (r.right - 8, r.centery) if side == "left" else (r.x + 8, r.centery)
    pygame.draw.rect(s, (70, 48, 30), (x - 2, y - 2, 4, 10))
    pygame.draw.circle(s, TORCH, (x, y - 5), 5)
    pygame.draw.circle(s, (255, 226, 150), (x, y - 6), 2)


def _banner(s, r):
    b = R(r.x + 6, r.y + 8, r.w - 12, r.h - 8)
    pygame.draw.rect(s, GOLD, (b.x - 2, b.y - 3, b.w + 4, 4))
    pygame.draw.rect(s, BLUE, (b.x, b.y, b.w, b.h - 8))
    pygame.draw.polygon(s, BLUE, [(b.x, b.bottom - 8), (b.right - 1, b.bottom - 8), (b.centerx, b.bottom)])
    pygame.draw.circle(s, GOLD, (b.centerx, b.y + 16), 8, 3)


def _hearth(s, r):
    pygame.draw.rect(s, (80, 82, 90), r)
    o = R(r.x + 14, r.y + 6, r.w - 28, r.h)
    pygame.draw.rect(s, (16, 12, 12), o)
    for i, c in enumerate(((240, 140, 60), (250, 190, 90), (255, 230, 160))):
        pygame.draw.ellipse(s, c, (o.centerx - 18 + i * 6, o.bottom - 22 + i * 4, 36 - i * 12, 20 - i * 6))
    pygame.draw.rect(s, (60, 62, 70), r, 3)


def _runner(s, r, col, trim):
    pygame.draw.rect(s, shade(col, -10), r)
    pygame.draw.line(s, trim, (r.x + 4, r.y), (r.x + 4, r.bottom - 1), 2)
    pygame.draw.line(s, trim, (r.right - 5, r.y), (r.right - 5, r.bottom - 1), 2)


def _wall_weapons(s, r):
    for x in range(r.x + 10, r.right - 8, 18):
        pygame.draw.line(s, (190, 194, 202), (x, r.y + 12), (x, r.bottom - 4), 2)
        pygame.draw.line(s, (120, 86, 50), (x - 4, r.y + 28), (x + 4, r.y + 28), 2)
    for x in range(r.x + 28, r.right - 16, 72):
        pygame.draw.circle(s, BLUE, (x, r.y + 24), 9)
        pygame.draw.circle(s, GOLD, (x, r.y + 24), 9, 2)


def _chains(s, r):
    for x in (r.x + 12, r.x + 28):
        for y in range(r.y + 12, r.bottom - 2, 6):
            pygame.draw.ellipse(s, IRON_L, (x - 2, y, 5, 7), 1)


def _bars(s, r):
    for x in range(r.x + 4, r.right - 2, 10):
        pygame.draw.line(s, IRON_L, (x, r.y + 10), (x, r.bottom - 2), 3)
    pygame.draw.line(s, IRON, (r.x, r.y + 18), (r.right - 1, r.y + 18), 2)


def _dais(s, r):
    shadow(s, r, 4, 6, 90)
    pygame.draw.rect(s, (106, 109, 118), r)
    pygame.draw.rect(s, (116, 119, 128), r.inflate(-16, -16))
    pygame.draw.rect(s, (90, 92, 100), (r.x, r.bottom - 6, r.w, 6))


def _throne(s, r):
    pygame.draw.rect(s, BLUE, (r.x + 20, r.y + 2, r.w - 40, 20))  # the banner behind it
    pygame.draw.rect(s, GOLD, (r.x + 20, r.y, r.w - 40, 3))
    b = R(r.x + 34, r.y + 14, r.w - 68, 58)
    shadow(s, b, 4, 6, 100)
    pygame.draw.rect(s, GOLD, b, border_radius=4)
    pygame.draw.rect(s, CRIMSON, b.inflate(-10, -14), border_radius=3)
    pygame.draw.circle(s, (250, 240, 220), (b.x + 5, b.y + 4), 3)
    pygame.draw.circle(s, (250, 240, 220), (b.right - 6, b.y + 4), 3)


def _brazier(s, r):
    cx, cy = r.centerx, r.centery
    pygame.draw.circle(s, (50, 50, 56), (cx, cy), 13)
    pygame.draw.circle(s, (240, 150, 60), (cx, cy), 8)
    pygame.draw.circle(s, (255, 220, 140), (cx, cy), 4)
