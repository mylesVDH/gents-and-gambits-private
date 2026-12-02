"""Floor screenshots: draw a generated floor map with the floor art, to look at the art without playing.

    python tools/floorshots.py <floor 1-6> [seed] [--zone look] [--scale 0.5]

Writes tools/shots/floor<N>.png (the whole map) or, with --zone, tools/shots/floor<N>_<look>.png: the first zone of
that room type with a 3-tile margin. Scale 0.5 by default (--scale 1 for full size). Uses the same map generator and
chunk renderer as the game (game.floorart.draw_chunk), so what it shows is what a player sees under the fog.
"""
import os
import random
import sys
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

OUT = os.path.join(ROOT, "tools", "shots")


def render(fi, seed="shots", look=None, scale=0.5, margin=3):
    """The PNG path written for floor_idx fi. look: a room type of that floor (first zone with it), else the map."""
    from game import content as C, floorart, mapgen as G, tilemap as T
    m = G.generate_level(fi, C.FLOORS[fi], 0, 1, random.Random(seed))
    w = SimpleNamespace(floor_def=C.FLOORS[fi], floor_idx=fi, loop=0)
    if look:
        z = next((z for z in m.zones if z.look == look), None)
        if z is None:
            have = sorted({z.look for z in m.zones})
            raise SystemExit(f"floor {fi + 1} seed {seed!r} has no {look!r} zone; it has {', '.join(have)}")
        r = z.rect  # map px
        tiles = pygame.Rect(r.x // T.TILE, r.y // T.TILE, r.w // T.TILE, r.h // T.TILE)
        tiles = tiles.inflate(2 * margin, 2 * margin).clip(pygame.Rect(0, 0, m.w, m.h))
    else:
        tiles = pygame.Rect(0, 0, m.w, m.h)
    t, n = T.TILE, T.CHUNK
    size = t * n
    cs = max(1, round(size * scale))
    k = cs / size
    out = pygame.Surface((max(1, round(tiles.w * t * k)), max(1, round(tiles.h * t * k))))
    for cy in range(tiles.top // n, (tiles.bottom - 1) // n + 1):
        for cx in range(tiles.left // n, (tiles.right - 1) // n + 1):
            s = floorart.draw_chunk(w, m, cx, cy, size)
            if cs != size:
                s = pygame.transform.smoothscale(s, (cs, cs))
            out.blit(s, (round((cx * n - tiles.left) * t * k), round((cy * n - tiles.top) * t * k)))
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"floor{fi + 1}" + (f"_{look}" if look else "") + ".png")
    pygame.image.save(out, path)
    return path


def main(argv):
    args, look, scale = [], None, 0.5
    it = iter(argv)
    for a in it:
        if a == "--zone":
            look = next(it, None)
        elif a == "--scale":
            scale = float(next(it, "0.5"))
        else:
            args.append(a)
    if not args or not args[0].isdigit() or not 1 <= int(args[0]) <= 6:
        raise SystemExit(__doc__)
    pygame.init()
    pygame.display.set_mode((1, 1))
    print(render(int(args[0]) - 1, args[1] if len(args) > 1 else "shots", look, scale))


if __name__ == "__main__":
    main(sys.argv[1:])
