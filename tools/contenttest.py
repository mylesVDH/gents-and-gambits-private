"""New content: every active item, the item synergies, daily runs (same floors for everyone) and boss rush.

    python tools/contenttest.py
"""
import os
import random
import sys
import traceback

os.environ.setdefault("GG_NO_UPNP", "1")
os.environ.setdefault("GG_RAISE", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv = ["autoplay.py", "solo"]
import autoplay as A  # noqa: E402
from game import content as C  # noqa: E402
from game.session import Session  # noqa: E402
from game.run import Run  # noqa: E402
from game.scenes import GameScene  # noqa: E402
from game.util import V  # noqa: E402


def new_run(app, opts, seed=1):
    random.seed(seed)
    s = Session.solo(app)
    run = Run(app, s.roster(), 1, opts, 0)
    sc = GameScene(app, run, s, autopilot=A.Bot())
    app.set_scene(sc)
    return run, sc


def actives(app):
    ok = True
    for aid in C.ACTIVES:
        run, sc = new_run(app, {"start_floor": 1, "god": True})
        for _ in range(60 * 25):  # until a fight is on
            app.step(1 / 60, [])
            if sum(1 for e in run.enemies if e.active) >= 3:
                break
        me = run.player
        me.active, me.active_cd = aid, 0.0
        hp0 = sum(e.hp for e in run.enemies)
        me.use_active(run, me.pos + V(100, 0))
        for _ in range(90):
            app.step(1 / 60, [])
        used = me.active_cd > 0
        print(f"  {aid:10s} used: {'OK' if used else 'FAIL'}   enemy HP {hp0:.0f} -> {sum(e.hp for e in run.enemies):.0f}"
              f"   allies {len(run.allies)}  hazards {len(run.hazards)}  shield {me.hit_shield}")
        ok &= used
    return ok


def synergies(app):
    ok = True
    run, sc = new_run(app, {"start_floor": 0, "god": True})
    me = run.player
    for sd in C.SYNERGIES:
        me.items, me.item_order = {}, []
        me.recalc()
        before = dict(me.stats)
        run.give_item(sd["items"][0], me, quiet=True)
        mid = list(me.synergies)
        run.give_item(sd["items"][1], me, quiet=True)
        on = sd["id"] in me.synergies and sd["id"] not in mid
        toast = any("Synergy!" in t[0] and sd["name"] in t[0] for t in me.toasts)
        grew = all(me.stats[k] > before[k] for k in sd.get("stats", {}))
        print(f"  {sd['name']:18s} on: {'OK' if on else 'FAIL'}  toast: {'OK' if toast else 'FAIL'}  "
              f"stats: {'OK' if grew else 'FAIL'}")
        ok &= on and toast and grew
        me.toasts = []
    return ok


def layout(run):
    return sorted((c, r.kind, r.reward, len(r.obstacles)) for c, r in run.rooms.items())


def daily(app):
    seed = 20261128
    a, _ = new_run(app, {"mode": "daily", "seed": seed}, seed=1)
    la = layout(a)
    random.seed(999)  # play differently in between: the floor must not change
    for _ in range(200):
        random.random()
    b, _ = new_run(app, {"mode": "daily", "seed": seed}, seed=77)
    lb = layout(b)
    c, _ = new_run(app, {"mode": "daily", "seed": seed + 1}, seed=1)
    same = la == lb
    differs = la != layout(c)
    # the next subfloor too, after different amounts of play
    for r_, n in ((a, 10), (b, 500)):
        for _ in range(n):
            random.random()
        r_.next_floor()
    same2 = layout(a) == layout(b)
    print(f"  same seed, same first floor: {'OK' if same else 'FAIL'}; next subfloor too: {'OK' if same2 else 'FAIL'};"
          f" another day differs: {'OK' if differs else 'FAIL'}")
    return same and same2 and differs


def rush(app):
    run, sc = new_run(app, {"mode": "rush", "god": True}, seed=3)
    kinds = sorted(r.kind for r in run.rooms.values())
    rewards = [type(i).__name__ for i in run.room.interactables]
    print(f"  floor: {kinds}, start room: {rewards}, pickups {len(run.room.pickups)}")
    ok = kinds == ["boss", "start"] and rewards.count("Pedestal") >= 2
    bosses = 0
    for f in range(60 * 60 * 6):
        app.step(1 / 60, [])
        if run.over or not isinstance(app.scene, GameScene):
            break
        bosses = run.stats["bosses"]
        if bosses >= 4:
            break
    print(f"  bot beat {bosses} bosses in {run.time:.0f}s (now F{run.floor_idx + 1}-{run.sub + 1}, rooms per floor "
          f"{len(run.rooms)})")
    return ok and bosses >= 2


def main():
    app = A.fresh_app("content")
    good = True
    for name, fn in (("actives", actives), ("synergies", synergies), ("daily", daily), ("boss rush", rush)):
        print(name.upper())
        try:
            r = fn(app)
        except Exception:
            traceback.print_exc()
            r = False
        good &= r
    print("ALL OK" if good else "FAILURES")
    return good


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
