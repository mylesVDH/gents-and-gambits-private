"""Floor art of the big floor maps: each floor's theme draws the map in 320 px chunks (built once, cached by
world.chunk_surface). A Plan, built once per level, places what spans tiles (prop blocks, wall decor, lights).

Chunk draw order: void / background, floor tiles, water / bridges / pits, ring walls, plan items by layer (details,
props, wall decor), crates / cracks / gates / stairs, then the theme's ambient tint (multiply), then the lights (add).
"""
import random

import pygame

from .. import tilemap as T
from . import base
from .common import glow
from .plan import Plan, tile_seed

from . import f1, f2, f3

THEMES = {0: f1.Theme, 1: f2.Theme, 2: f3.Theme}  # floor_idx -> Theme class (each floor's own look); missing: base.Theme

_UNDER = frozenset((T.FLOOR, T.STAIRS, T.GATE, T.PIT, T.WATER, T.BRIDGE, T.CRATE))  # tiles with floor beneath
_TOP = frozenset((T.CRATE, T.CRACK, T.GATE, T.STAIRS))


def theme_for(world):
    """The Theme of the world's floor (floor_idx 0..5)."""
    return THEMES.get(world.floor_idx, base.Theme)(world)


def plan_for(world, lv):
    """The level's art plan, built on first use and kept on lv._art."""
    key = (id(lv), world.floor_idx)
    p = getattr(lv, "_art", None)
    if p is None or p.key != key:
        p = Plan(world, lv, theme_for(world))
        lv._art = p
    return p


def draw_chunk(world, lv, cx, cy, size):
    """One square chunk of the floor map, `size` px = tilemap.CHUNK tiles. Uses only world.floor_def / floor_idx and
    the level's grid and zones."""
    p = plan_for(world, lv)
    th = p.theme
    fi = world.floor_idx
    s = pygame.Surface((size, size))
    s.fill(th.void_rgb)
    t = T.TILE
    n = size // t
    x0, y0 = cx * n, cy * n
    w, h, grid, zid, zones = lv.w, lv.h, lv.grid, lv.zid, lv.zones
    rng = random.Random()
    seed = rng.seed
    Rect = pygame.Rect
    under, wet, ring, top = [], [], [], []
    for ty in range(y0, y0 + n):
        inside_y = 0 <= ty < h
        for tx in range(x0, x0 + n):
            r = Rect((tx - x0) * t, (ty - y0) * t, t, t)
            if inside_y and 0 <= tx < w:
                i = ty * w + tx
                k, zi = grid[i], zid[i]
            else:
                k, zi = T.VOID, -1
            if k == T.VOID:
                seed(tile_seed(tx, ty, fi))
                th.void_bg(s, r, tx, ty, rng)
                continue
            z = zones[zi] if zi >= 0 else None
            if k in _UNDER or (k == T.WALL and zi >= 0):
                seed(tile_seed(tx, ty, fi))
                th.floor(s, r, z, tx, ty, rng)
            if k == T.WATER or k == T.BRIDGE or k == T.PIT:
                wet.append((k, r, tx, ty, z))
            elif k == T.WALL:
                if zi < 0:
                    ring.append((r, tx, ty))
            elif k in _TOP:
                top.append((k, r, tx, ty, z))
    for k, r, tx, ty, z in wet:
        seed(tile_seed(tx, ty, fi))
        if k == T.WATER:
            th.water(s, r, lv, tx, ty, rng)
        elif k == T.BRIDGE:
            across = lv.get(tx - 1, ty) in (T.WATER, T.BRIDGE) and lv.get(tx + 1, ty) in (T.WATER, T.BRIDGE)
            th.bridge(s, r, across)
        else:
            th.pit(s, r, z, rng)
    for r, tx, ty in ring:
        seed(tile_seed(tx, ty, fi))
        th.wall(s, r, tx, ty, lv, rng)
    off = (-cx * size, -cy * size)
    for it in p.items_in(cx, cy, size):
        it.draw(s, off)
    for k, r, tx, ty, z in top:
        if k == T.CRATE:
            seed(tile_seed(tx, ty, fi))
            th.crate(s, r, z, rng)
        elif k == T.CRACK:
            th.crack(s, r)
        elif k == T.GATE:
            th.gate(s, r)
        else:
            th.stairs(s, r)
    if th.ambient:
        s.fill(th.ambient, special_flags=pygame.BLEND_RGB_MULT)
    for x, y, rad, rgb in p.lights_in(cx, cy, size):
        s.blit(glow(rad, rgb), (int(x - rad) + off[0], int(y - rad) + off[1]), special_flags=pygame.BLEND_RGB_ADD)
    return s
