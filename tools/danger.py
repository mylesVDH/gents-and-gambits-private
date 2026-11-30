"""How dangerous each floor is: a bot with the build it would have there plays combat rooms and we count what hits it.

    python tools/danger.py --builds bal.json [--difficulty 1] [--minutes 4] [--seeds 2] [--floors 0,1,2,3,4,5]

--builds is a tools/balance.py --json file: the bot on floor F uses the build that run had on arriving at F-1 (the
last saved build for floors the run never reached), and the quests it had running then (a Greater quest's handicap
included). --no-quests: no quests carried over and the bot never uses the quest board (the baseline).
The bot can't die (its HP is topped up), so the numbers are what the floor throws at a player of that strength:
    dmg/room   damage taken per combat room, as % of the build's max HP
    hits/room  hits taken per combat room
    clear      seconds per combat room
    hp_mult    enemy HP multiplier there;  dmg_mult  enemy damage multiplier
Watch dmg/room: it should rise gently floor by floor, without a dip.
"""
import argparse
import json
import os
import random
import statistics
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("GG_RAISE", "1")
os.environ.setdefault("GG_NO_UPNP", "1")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_argv, sys.argv = sys.argv, ["autoplay.py", "solo"]
import autoplay as A  # noqa: E402
sys.argv = _argv
import balance as B  # noqa: E402
from game import content as C  # noqa: E402
from game.run import Run  # noqa: E402
from game.scenes import GameScene, ResultScene  # noqa: E402
from game.session import Session  # noqa: E402

BIG = 10 ** 6


def build_for(snaps, fi):
    """The build the run had on arriving at this floor's first subfloor (or the last one it saved)."""
    best = None
    for sn in snaps:
        if sn.get("final"):
            continue
        if sn["floor"] <= fi and sn["sub"] == 0:
            best = sn
    return best or snaps[-1]


def play_floor(fi, snap, difficulty, minutes, seed, quests=True):
    random.seed(seed)
    app = A.fresh_app(f"danger_{os.getpid()}_{fi}")  # one save file per process (runs go in parallel)
    s = Session.solo(app)
    s.me["char"] = snap["char"]
    run = Run(app, s.roster(), difficulty, {"start_floor": fi}, 0)
    if quests:  # the team's quests on arriving here (a Greater quest's handicap is on until the next board)
        run.quests.active = [dict(q) for q in snap.get("quests", [])]
    p = B.load_build(run.player, snap, endless=False)
    real_max = p.max_hp
    bot = A.Bot()
    app.set_scene(GameScene(app, run, s, autopilot=bot))
    for _ in range(int(minutes * 3600)):
        app.step(1 / 60, [])
        if run.floor_idx != fi or isinstance(app.scene, ResultScene) or run.over:
            break
        if run.final is not None:
            break
        if p.max_hp < BIG:  # can't die: what matters is what the floor throws at it
            real_max = p.max_hp
            p.max_hp = BIG
        p.hp = BIG
        p.downed = p.dead = False
    rooms = [r for r in run.log.rooms if r.get("kind") in ("combat", "challenge") and r.get("clear")
             and r.get("f") == fi]
    return rooms, real_max, run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--builds", required=True)
    ap.add_argument("--char", default=None)
    ap.add_argument("--difficulty", type=int, default=1)
    ap.add_argument("--minutes", type=float, default=4)
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--first-seed", type=int, default=7, help="map seeds are first-seed, first-seed + 1, ...")
    ap.add_argument("--floors", default=",".join(str(i) for i in range(len(C.FLOORS))))
    ap.add_argument("--sources", action="store_true", help="also list what dealt the damage")
    ap.add_argument("--no-quests", action="store_true", help="no quests carried over, the bot never uses the board")
    a = ap.parse_args()
    if a.no_quests:
        os.environ["GG_BOT_NO_QUESTS"] = "1"
    data = json.load(open(a.builds, encoding="utf-8"))
    char = a.char or next(iter(data))
    snaps = data[char]["info"]["snaps"]
    print(f"build: {char}  difficulty: {C.DIFFICULTIES[a.difficulty]['name']}  quests: "
          f"{'off' if a.no_quests else 'on'}")
    print(f"{'floor':18} {'build':>5} {'rooms':>5} {'dmg/room':>9} {'hits/room':>9} {'clear':>6} {'hp_mult':>8} "
          f"{'dmg_mult':>8}")
    for fi in [int(x) for x in a.floors.split(",")]:
        snap = build_for(snaps, fi)
        rooms, mx, pct, hits, clear = [], 100, [], [], []
        src = {}
        for k in range(a.seeds):
            rs, mx, run = play_floor(fi, snap, a.difficulty, a.minutes, a.first_seed + k, not a.no_quests)
            rooms += rs
            for name, (amt, n) in run.log.damage.items():
                key = name.split(":")[0]
                src[key] = src.get(key, 0.0) + amt
            pct += [100 * r["dmg"] / mx for r in rs]
            hits += [r["hits"] for r in rs]
            clear += [r["clear"] for r in rs]
        if not rooms:
            print(f"F{fi + 1} {C.FLOORS[fi]['name'][:14]:14}  no combat rooms cleared")
            continue
        great = "" if a.no_quests else next((q["id"] for q in snap.get("quests", []) if q["kind"] == "greater"), "")
        print(f"F{fi + 1} {C.FLOORS[fi]['name'][:14]:14} F{snap['floor'] + 1}-{snap['sub'] + 1:<2} {len(rooms):5} "
              f"{statistics.mean(pct):8.0f}% {statistics.mean(hits):9.1f} {statistics.mean(clear):6.1f} "
              f"{run.hp_mult():8.2f} {run.dmg_mult():8.2f} {great}", flush=True)
        if a.sources:
            tot = sum(src.values()) or 1
            top = sorted(src.items(), key=lambda kv: -kv[1])[:6]
            print("     most damage from: " + ", ".join(f"{k} {100 * v / tot:.0f}%" for k, v in top), flush=True)


if __name__ == "__main__":
    main()
