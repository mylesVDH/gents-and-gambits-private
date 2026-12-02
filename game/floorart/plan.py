"""The art plan of one floor map, built once per level: everything drawn on top of the tile-by-tile art (prop blocks,
wall decor, floor details, boss dressing) as Items, and the light pools.

Every choice here comes only from data a co-op client also has (the grid, the zone rows, the floor number), so a
client draws exactly the same chunks as the host."""
import random
import pygame

from .. import tilemap as T

DETAIL, PROP, WALL_DECOR = 0, 1, 2  # Item layers, drawn in this order


class Item:
    """One thing on the map. rect: map px, everything it may paint (chunks it touches redraw it). layer: DETAIL, PROP
    or WALL_DECOR. draw(surface, (ox, oy)): paint it with map px (x, y) landing at surface (x + ox, y + oy); it must
    draw the same every time (keep a seed, not an rng), since a chunk is drawn again when a tile in it changes."""
    __slots__ = ("rect", "layer", "draw")

    def __init__(self, rect, layer, draw):
        self.rect = pygame.Rect(rect)
        self.layer = layer
        self.draw = draw

    def __repr__(self):
        return f"Item({tuple(self.rect)}, {self.layer})"


def zone_rng(zone, floor_idx):
    return random.Random(zone.id * 104729 + floor_idx * 977 + zone.rect.x)


def tile_seed(tx, ty, floor_idx):
    return tx * 7919 + ty * 104729 + floor_idx * 977


def blocks(lv):
    """The prop blocks of the map: WALL tiles inside a zone (zid >= 0), 4-connected tiles of one zone grouped into
    maximal rectangles (greedy, row-major). [(Rect in tiles, zone)]."""
    w, h, g, zid = lv.w, lv.h, lv.grid, lv.zid
    zones = {z.id: z for z in lv.zones}
    used = bytearray(w * h)
    wall = bytes([T.WALL])
    out = []
    i = g.find(wall)
    while i >= 0:
        z = zid[i]
        if z >= 0 and not used[i]:
            tx, ty = i % w, i // w
            x1 = tx + 1
            while x1 < w and g[i + x1 - tx] == T.WALL and not used[i + x1 - tx] and zid[i + x1 - tx] == z:
                x1 += 1
            y1 = ty + 1
            while y1 < h:
                j = y1 * w
                if all(g[j + x] == T.WALL and not used[j + x] and zid[j + x] == z for x in range(tx, x1)):
                    y1 += 1
                else:
                    break
            for y in range(ty, y1):
                used[y * w + tx:y * w + x1] = b"\x01" * (x1 - tx)
            out.append((pygame.Rect(tx, ty, x1 - tx, y1 - ty), zones.get(z)))
        i = g.find(wall, i + 1)
    return out


def _cover_item(theme, px, zone, seed):
    def draw(s, off):
        theme.cover(s, px.move(off), zone, random.Random(seed))
    return Item(px.inflate(theme.cover_pad * 2, theme.cover_pad * 2), PROP, draw)


class Plan:
    """items: [Item] sorted by layer; lights: [(x, y, radius, rgb)] in map px; theme: the floor's Theme.
    key: (id(lv), floor_idx), the level and floor it was built for."""

    def __init__(self, world, lv, theme):
        fi = world.floor_idx
        self.key = (id(lv), fi)
        self.theme = theme
        self.items = []
        self.lights = []
        t = T.TILE
        by_zone = {}
        for r, z in blocks(lv):
            if z is not None:
                by_zone.setdefault(z.id, []).append(r)
        for z in lv.zones:
            rng = zone_rng(z, fi)
            for r in by_zone.get(z.id, ()):
                px = pygame.Rect(r.x * t, r.y * t, r.w * t, r.h * t)
                self.items.append(_cover_item(theme, px, z, rng.getrandbits(32)))
            self.items.extend(theme.decor(z, lv, rng))
            self.lights.extend(theme.lights(z, lv, rng))
        self.items.sort(key=lambda it: it.layer)  # stable: plan order within a layer
        self._index = {}  # chunk size -> ({(cx, cy): [Item]}, {(cx, cy): [light]})

    def _by_chunk(self, size):
        got = self._index.get(size)
        if got is None:
            items, lights = {}, {}
            for it in self.items:
                r = it.rect
                for cy in range(r.top // size, (r.bottom - 1) // size + 1):
                    for cx in range(r.left // size, (r.right - 1) // size + 1):
                        items.setdefault((cx, cy), []).append(it)
            for L in self.lights:
                x, y, rad = L[0], L[1], L[2]
                for cy in range(int(y - rad) // size, int(y + rad - 1) // size + 1):
                    for cx in range(int(x - rad) // size, int(x + rad - 1) // size + 1):
                        lights.setdefault((cx, cy), []).append(L)
            got = self._index[size] = (items, lights)
        return got

    def items_in(self, cx, cy, size):
        return self._by_chunk(size)[0].get((cx, cy), ())

    def lights_in(self, cx, cy, size):
        return self._by_chunk(size)[1].get((cx, cy), ())
