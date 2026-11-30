"""Enemies never end up inside walls: every enemy type, on generated floor maps (all six floors), knocked hard
against the tile walls, plus teleports and the 'find a free spot' helper.
Run: python tools/wallstest.py  (prints ALL OK or FAILURES)."""
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contenttest as CT  # noqa: E402
from game import content as C  # noqa: E402
from game.util import V, random_room_point  # noqa: E402
from game.settings import ROOM  # noqa: E402
import pygame  # noqa: E402


def solid_here(lv, pos, walker=True):
    return lv.solid_tile(lv.kind_at(pos), walker)


def main():
    app = CT.A.fresh_app("walls")
    from game.enemies import Enemy
    from game import enemies as EN
    from game.run import Run
    from game.session import Session
    res = {}
    bad, total = [], 0
    eids = [k for k, d in C.ENEMIES.items() if not k.startswith("_boss_")]
    random.seed(7)
    k = 0
    for fi in range(len(C.FLOORS)):
        s = Session.solo(app)
        run = Run(app, s.roster(), 1, {"start_floor": fi, "god": True}, 0)
        run.player.god = True
        lv = run.level
        zones = [z for z in lv.zones if z.kind == "combat"][:6]
        for zi, z in enumerate(zones):
            run.enemies = []
            run.player.pos = V(lv.free_point(z.rect, 30))
            for _n in range(len(eids) // 6 + 1):
                eid = eids[k % len(eids)]
                k += 1
                try:
                    e = Enemy(run, eid, lv.free_point(z.rect.inflate(-60, -60), 30))
                except Exception:
                    continue
                e.spawn_t, e.active, e.nest, e.mode = 0, True, z, "alert"
                e.hp = e.max_hp = 10 ** 6
                # a hard shove toward the nearest solid tile
                walls = lv.solids_near(pygame.Rect(int(e.pos.x) - 300, int(e.pos.y) - 300, 600, 600))
                if walls:
                    o = min(walls, key=lambda w: V(w.center).distance_to(e.pos))
                    d = V(o.center) - e.pos
                    if d.length() > 1:
                        e.knock = d.normalize() * 2400
                run.enemies = [e]
                solid = e.ai != "ghost" and e.ai not in EN._PHASE_AI and not e.boss
                run_in, longest = 0, 0
                crashed = False
                for _f in range(90):
                    try:
                        e.update(1 / 60, run)
                    except Exception as ex:  # a crash is a failure, not a pass
                        bad.append((fi, eid, e.ai, "crash: %r" % ex))
                        crashed = True
                        break
                    run_in = run_in + 1 if solid_here(lv, e.pos, False) else 0
                    longest = max(longest, run_in)
                total += 1
                if crashed:
                    continue
                if solid:  # solid enemies end clear of every wall and pit
                    hit = solid_here(lv, e.pos, True)
                else:  # ghosts / phasers may drift through, but never for longer than 0.5 s
                    hit = longest / 60.0 > 0.5
                if hit:
                    bad.append((fi, eid, e.ai, (round(e.pos.x), round(e.pos.y))))
                # a teleport / spot pick inside its room never lands on a solid tile
                for _t in range(5):
                    p = e.room_point(run, 60)
                    if solid_here(lv, p, True):
                        bad.append((fi, eid, "room_point", (round(p.x), round(p.y))))
                        break
    res[f"{total} enemies knocked into walls on all {len(C.FLOORS)} floors: none ends inside a wall"] = not bad
    if bad:
        print("  inside a wall:", bad[:8])
    # the free-spot helper never returns a point inside an obstacle while a free one exists
    pillar = [pygame.Rect(ROOM.left, ROOM.top, ROOM.width, ROOM.height - 200)]  # nearly everything blocked
    random.seed(1)
    p = random_room_point(60, None, 0, pillar, tries=5)
    res["free-spot helper finds the free strip instead of the blocked centre"] = \
        not any(o.inflate(50, 50).collidepoint(p) for o in pillar)
    print("WALLS")
    for key, v in res.items():
        print(f"  {key:<70} {'OK' if v else 'FAIL'}")
    ok = all(res.values())
    print("ALL OK" if ok else "FAILURES")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
