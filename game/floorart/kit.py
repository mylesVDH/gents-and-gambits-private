"""What the floor themes share on top of base.Theme: room geometry (the zone in tiles, runs of its top wall, its side
walls), floor details scattered on free tiles, the soft shadow under a top wall, strips of light, light shafts,
seeded draw callbacks, and per-look dispatch (decor_<look> / lights_<look> methods).

A floor theme subclasses Kit and writes, per room type ("look"):
    decor_<look>(zone, lv, rng, zt) -> [Item]     wall decor, floor details, dressing
    lights_<look>(zone, lv, rng, zt) -> [light]   (x, y, radius, rgb) in map px
and detail(s, r, kind, rng) for the small floor details its rooms scatter."""
import random

import pygame

from .. import tilemap as T
from . import base
from .plan import DETAIL, Item

R = pygame.Rect
TL = T.TILE


def seeded(fn, seed):
    """A draw(s, off) that runs fn(s, off, rng) with the same rng every time (chunks are drawn again)."""
    def draw(s, off):
        fn(s, off, random.Random(seed))
    return draw


def ztiles(zone):
    """The zone's rect in tiles (zone.rect is map px)."""
    r = zone.rect
    return R(r.x // TL, r.y // TL, r.w // TL, r.h // TL)


def face(s, r, top, front, depth, radius=3):
    """A prop seen from above with a little front face: `top` colour, the bottom `depth` px in `front`."""
    pygame.draw.rect(s, front, r, border_radius=radius)
    pygame.draw.rect(s, top, R(r.x, r.y, r.w, max(1, r.h - depth)), border_radius=radius)


_STRIPS = {}


def shadow_strip(w, h=14, alpha=70):
    """A w x h strip, black fading out downward (under a wall)."""
    key = (w, h, alpha)
    sh = _STRIPS.get(key)
    if sh is None:
        sh = pygame.Surface((w, h), pygame.SRCALPHA)
        for i in range(h):
            sh.fill((0, 0, 0, int(alpha * (1 - i / h) ** 2)), (0, i, w, 1))
        if len(_STRIPS) > 64:
            _STRIPS.clear()
        _STRIPS[key] = sh
    return sh


def shaft_item(poly, rgb, alpha, clip, layer=DETAIL):
    """An Item: a see-through polygon of light (a window's or a sunshaft's), clipped to `clip` (map px)."""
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
    return Item(box, layer, draw)


def tint(s, r, rgba):
    """Lay a see-through colour over rect r."""
    if r.w <= 0 or r.h <= 0:
        return
    sh = pygame.Surface(r.size, pygame.SRCALPHA)
    sh.fill(rgba)
    s.blit(sh, r)


class Kit(base.Theme):
    """base.Theme plus the shared room helpers; floor themes subclass this."""
    wall_shadow_on = True  # a soft shadow under the top wall of indoor rooms

    def __init__(self, world):
        super().__init__(world)
        self._tiles = {}

    # ------------------------------------------------------------------ cached tile textures
    def tex(self, key):
        """self.make(key) built once and cached: a TILE x TILE surface (key = (name, variant))."""
        s = self._tiles.get(key)
        if s is None:
            s = self._tiles[key] = self.make(key)
        return s

    def make(self, key):
        s = pygame.Surface((TL, TL))
        s.fill((255, 0, 255))
        return s

    # ------------------------------------------------------------------ room geometry
    def top_runs(self, zone, lv, side="top"):
        """(y, [(x0, x1)]): runs of ring-wall tiles along the room's top (or bottom) edge with the room right next to
        them (doorways break the runs)."""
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

    def side_tiles(self, zone, lv, side):
        """(x, [y]): ring-wall tiles of the left or right wall with ring wall above and below (not by a doorway)."""
        zt = ztiles(zone)
        x = zt.left - 1 if side == "left" else zt.right
        out = []
        for y in range(zt.top + 1, zt.bottom - 1):
            if all(lv.get(x, yy) == T.WALL and lv.zid[yy * lv.w + x] < 0 for yy in (y - 1, y, y + 1)):
                out.append(y)
        return x, out

    @staticmethod
    def free_tiles(lv, zt):
        """Floor tiles of the zone (not its top row), in reading order."""
        return [(x, y) for y in range(zt.top + 1, zt.bottom) for x in range(zt.left, zt.right) if lv.get(x, y) == T.FLOOR]

    # ------------------------------------------------------------------ plan
    def decor(self, zone, lv, rng):
        items = []
        if self.wall_shadow_on and not self.is_outdoor(zone):
            items.append(self.wall_shadow(zone.rect))
        f = getattr(self, "decor_" + zone.look, None)
        if f is not None:
            items += f(zone, lv, rng, ztiles(zone))
        return items

    def lights(self, zone, lv, rng):
        f = getattr(self, "lights_" + zone.look, None)
        return f(zone, lv, rng, ztiles(zone)) if f is not None else []

    @staticmethod
    def wall_shadow(zr, h=14, alpha=70):
        """The soft shadow a top wall throws onto the floor."""
        rect = R(zr.x, zr.y, zr.w, h)

        def draw(s, off):
            s.blit(shadow_strip(rect.w, h, alpha), (rect.x + off[0], rect.y + off[1]))
        return Item(rect, DETAIL, draw)

    def detail(self, s, r, kind, rng):
        """Draw one small floor detail of `kind` somewhere in tile rect r (surface px)."""

    def details(self, zone, lv, rng, zt, kinds, n):
        """n small floor details of the given kinds on free floor tiles of the zone."""
        items = []
        free = self.free_tiles(lv, zt)
        for _ in range(min(n, len(free))):
            x, y = free.pop(rng.randrange(len(free)))
            kind = rng.choice(kinds)
            px = R(x * TL, y * TL, TL, TL)
            items.append(Item(px.inflate(8, 8), DETAIL,
                              seeded(lambda s, off, rr, px=px, kind=kind: self.detail(s, px.move(off), kind, rr),
                                     rng.getrandbits(32))))
        return items

    @staticmethod
    def strip_lights(zt, rgb, rad, step=5):
        """Lights evenly along the middle of the room's long axis."""
        out = []
        n = max(1, round(max(zt.w, zt.h) / step))
        for i in range(n):
            if zt.w >= zt.h:
                out.append(((zt.left + (i + 0.5) * zt.w / n) * TL, (zt.top + zt.h / 2) * TL, rad, rgb))
            else:
                out.append(((zt.left + zt.w / 2) * TL, (zt.top + (i + 0.5) * zt.h / n) * TL, rad, rgb))
        return out
