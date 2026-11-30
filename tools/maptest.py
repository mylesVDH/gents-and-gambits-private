"""The big-map floors: tile map, generator, enemies in their rooms, gates, keys and the exit.
Run: python tools/maptest.py  (prints ALL OK or FAILURES)."""
import os
import random
import sys
import time
import traceback

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pygame  # noqa: E402

pygame.init()
V = pygame.math.Vector2
CHECKS = []


def check(fn):
    CHECKS.append(fn)
    return fn


# ============================================================================ Task 1: tile map core
def _tm(w, h, fill=None):
    from game import tilemap as T
    m = T.TileMap(w, h)
    for ty in range(h):
        for tx in range(w):
            m.set(tx, ty, T.FLOOR if fill is None else fill)
    return m


@check
def solids_near_merges():
    from game import tilemap as T
    m = _tm(10, 10)
    for tx in range(2, 8):
        m.set(tx, 3, T.WALL)
    got = m.solids_near(pygame.Rect(0, 0, 400, 400))
    return got == [pygame.Rect(80, 120, 240, 40)], got


@check
def pit_walker_only():
    from game import tilemap as T
    m = _tm(6, 6)
    m.set(2, 2, T.PIT)
    r = pygame.Rect(0, 0, 240, 240)
    pr = pygame.Rect(80, 80, 40, 40)
    return pr in m.solids_near(r, True) and pr not in m.solids_near(r, False), None


@check
def line_clear_blocks():
    from game import tilemap as T
    m = _tm(12, 5)
    a, b = V(20, 100), V(460, 100)
    ok1 = m.line_clear(a, b)
    m.set(6, 2, T.PIT)
    ok2 = m.line_clear(a, b)
    m.set(4, 2, T.WALL)
    ok3 = not m.line_clear(a, b)
    return ok1 and ok2 and ok3, (ok1, ok2, ok3)


@check
def rle_roundtrip():
    from game import tilemap as T
    rng = random.Random(3)
    m = T.TileMap(50, 40)
    for ty in range(40):
        for tx in range(50):
            m.set(tx, ty, rng.choice([T.VOID, T.FLOOR, T.FLOOR, T.WALL, T.PIT, T.GATE, T.STAIRS]))
    s = m.encode()
    m2 = T.TileMap.decode(50, 40, s)
    return bytes(m.grid) == bytes(m2.grid), len(s)


@check
def flow_goes_around():
    from game import tilemap as T
    # goal above a horizontal wall that is open on the left only: from below, go left first
    m = _tm(20, 12)
    for tx in range(4, 20):
        m.set(tx, 5, T.WALL)
    goal = V(12 * 40 + 20, 2 * 40 + 20)
    f = m.flow([goal], m.rect)
    d = f.dir(V(12 * 40 + 20, 8 * 40 + 20))
    return d is not None and d.x < -0.3, d


@check
def free_point_never_solid():
    from game import tilemap as T
    m = _tm(20, 20)
    for ty in range(20):
        for tx in range(10):
            m.set(tx, ty, T.WALL)
    rng = random.Random(5)
    bad = 0
    for _ in range(500):
        p = m.free_point(m.rect, 20, rng=rng)
        if m.solid_tile(m.kind_at(p)):
            bad += 1
    return bad == 0, bad


# ============================================================================ runner
def main():
    res = {}
    for fn in CHECKS:
        try:
            ok, info = fn()
        except Exception:
            traceback.print_exc()
            ok, info = False, "crash"
        res[fn.__name__] = ok
        if not ok:
            print(f"  {fn.__name__}: {info}")
    print("MAP")
    for k, v in res.items():
        print(f"  {k:<40} {'OK' if v else 'FAIL'}")
    ok = all(res.values())
    print("ALL OK" if ok else "FAILURES")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
