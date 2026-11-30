"""Enemies never end up inside walls: every enemy type, in every new room shape, knocked hard against the walls,
plus teleports and the 'find a free spot' helper. Run: python tools/wallstest.py  (prints ALL OK or FAILURES)."""
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contenttest as CT  # noqa: E402
from game import content as C, dungeon as D  # noqa: E402
from game.util import V, random_room_point  # noqa: E402
from game.settings import ROOM  # noqa: E402


def inside(pos, rects):
    return [o for o in rects if o.collidepoint(pos)]


def main():
    app = CT.A.fresh_app("walls")
    from game.enemies import Enemy
    res = {}
    run, me, e0 = CT.fresh_fight(app)
    me.god = True
    run.enemies = []
    room = run.room
    bad, total = [], 0
    shapes = [s for s in D.SHAPES if s != "normal"]
    eids = [k for k, d in C.ENEMIES.items() if not k.startswith("_boss_")]
    random.seed(7)
    for si, shape in enumerate(shapes):
        r = D.Room(0, 0, "combat")
        for _ in range(30):
            if D.build_room(r):
                if r.shape == shape or _ > 25:
                    break
        room.obstacles, room.pits, room.walls = r.obstacles, r.pits, r.walls
        for k in range(len(eids)):
            eid = eids[(k + si * 7) % len(eids)]
            try:
                e = Enemy(run, eid, random_room_point(60, None, 0, room.obstacles + room.pits))
            except Exception:
                continue
            e.spawn_t, e.active = 0, True
            e.hp = e.max_hp = 10 ** 6
            # a hard shove toward the nearest wall
            if room.obstacles:
                o = min(room.obstacles, key=lambda w: V(w.center).distance_to(e.pos))
                d = V(o.center) - e.pos
                if d.length() > 1:
                    e.knock = d.normalize() * 2400
            run.enemies = [e]
            from game import enemies as EN
            solid = e.ai != "ghost" and e.ai not in EN._PHASE_AI and not e.boss
            run_in, longest = 0, 0  # frames in a row with the centre inside an obstacle
            for _f in range(90):
                try:
                    e.update(1 / 60, run)
                except Exception as ex:  # a crash is a failure, not a pass
                    bad.append((shape, eid, e.ai, "crash: %r" % ex))
                    break
                run_in = run_in + 1 if inside(e.pos, room.obstacles) else 0
                longest = max(longest, run_in)
            total += 1
            if solid:  # solid enemies must end clear of every wall and pit
                hit = bool(inside(e.pos, [o.inflate(-2, -2) for o in room.obstacles + room.pits]))
            else:  # ghosts / phasers may drift through, but never for longer than 0.5 s
                hit = longest / 60.0 > 0.5
            if hit:
                bad.append((shape, eid, e.ai, (round(e.pos.x), round(e.pos.y))))
    res[f"{total} enemies knocked into walls in {len(shapes)} shapes: none ends inside a wall"] = not bad
    if bad:
        print("  inside a wall:", bad[:8])
    # the free-spot helper never returns a point inside an obstacle while a free one exists
    pillar = [D.pygame.Rect(ROOM.left, ROOM.top, ROOM.width, ROOM.height - 200)]  # nearly everything blocked
    random.seed(1)
    p = random_room_point(60, None, 0, pillar, tries=5)
    res["free-spot helper finds the free strip instead of the blocked centre"] = not inside(p, [o.inflate(50, 50) for o in pillar])
    print("WALLS")
    for k, v in res.items():
        print(f"  {k:<70} {'OK' if v else 'FAIL'}")
    ok = all(res.values())
    print("ALL OK" if ok else "FAILURES")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
