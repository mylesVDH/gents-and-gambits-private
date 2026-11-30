"""How dangerous each floor is: a bot with the build it would have there plays combat rooms and we count what hits it.

    python tools/danger.py --builds bal.json [--difficulty 1] [--minutes 4] [--seeds 2] [--floors 0,1,2,3,4,5]
                           [--players N --mate ID]

--builds is a tools/balance.py --json file: the bot on floor F uses the build that run had on arriving at F-1 (the
last saved build for floors the run never reached), and the quests it had running then (a Greater quest's handicap
included). --no-quests: no quests carried over and the bot never uses the quest board (the baseline).
The bot can't die (its HP is topped up), so the numbers are what the floor throws at a player of that strength:
    dmg/room   damage taken per combat room, as % of the build's max HP
    hits/room  hits taken per combat room
    clear      seconds per combat room
    hp_mult    enemy HP multiplier there;  dmg_mult  enemy damage multiplier
Watch dmg/room: it should rise gently floor by floor, without a dip.

--players N: a team of N, every player with that build (--mate ID: player 2 is that character, e.g. david, who
keeps his own guns). Nobody dies and the bots are topped up only below 25% HP, so healing counts: dmg/room is then
the NET damage, as % of the team's total max HP per combat room: damage taken minus the HP healed by David's Heal
Gun and Med Station (raw = before that is taken off). Compare a team with --mate david against the same team with
another character (--mate ham); the difference between the two is noisy, "raw - net" is the clean healing number.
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
V = A.V
from game import content as C  # noqa: E402
from game.entities import MedStation  # noqa: E402
from game.player import Player, Weapon  # noqa: E402
from game.run import Run  # noqa: E402
from game.scenes import GameScene, ResultScene  # noqa: E402
from game.session import Session  # noqa: E402

BIG = 10 ** 6


class _Mate(A._As):
    """A teammate's bot sees the room that teammate is in (the host's room can be a calm one he walked into alone)."""

    @property
    def room(self):
        return self._run.room_of(self.player)


def build_for(snaps, fi):
    """The build the run had on arriving at this floor's first subfloor (or the last one it saved)."""
    best = None
    for sn in snaps:
        if sn.get("final"):
            continue
        if sn["floor"] <= fi and sn["sub"] == 0:
            best = sn
    return best or snaps[-1]


def play_floor(fi, snap, difficulty, minutes, seed, quests=True, players=1, mate=None):
    random.seed(seed)
    app = A.fresh_app(f"danger_{os.getpid()}_{fi}")  # one save file per process (runs go in parallel)
    s = Session.solo(app)
    s.me["char"] = snap["char"]
    roster = s.roster()
    for i in range(1, players):
        roster.append(dict(pid=i, name=f"Bot{i}", char=(mate if i == 1 and mate else snap["char"]), upgrades={}))
    run = Run(app, roster, difficulty, {"start_floor": fi}, 0)
    if quests:  # the team's quests on arriving here (a Greater quest's handicap is on until the next board)
        run.quests.active = [dict(q) for q in snap.get("quests", [])]
    p = B.load_build(run.player, snap, endless=False)
    real_max = p.max_hp
    bot = A.Bot()
    app.set_scene(GameScene(app, run, s, autopilot=bot))
    team = players > 1
    healed = [0.0]
    if team:  # everyone has the build (a character with his own guns keeps them); count the HP that heals give
        for q in run.players[1:]:
            B.load_build(q, snap, endless=False)
            if q.char["id"] != snap["char"]:
                q.weapons = [Weapon(w, starter=(i == 0)) for i, w in enumerate(q.char.get("weapons") or
                                                                              [q.char["weapon"]])]
                q.cur = 0
                q.recalc()
                q.hp = q.max_hp
        real_max = sum(q.max_hp for q in run.players)
        others = {q.pid: A.Bot() for q in run.players[1:]}
        orig_heal, orig_shot, orig_st = Player.heal, Run.resolve_heal_shot, MedStation.update
        inside = [0]

        def counting_heal(self, amount, run_, quiet=False):  # only David's healing (Heal Gun shots, Med Station)
            before = self.hp
            orig_heal(self, amount, run_, quiet)
            if inside[0]:
                healed[0] += max(0.0, self.hp - before)

        def wrap(fn):
            def f(*a, **k):
                inside[0] += 1
                try:
                    return fn(*a, **k)
                finally:
                    inside[0] -= 1
            return f
        Player.heal, Run.resolve_heal_shot, MedStation.update = counting_heal, wrap(orig_shot), wrap(orig_st)
    try:
        return _play(app, run, s, fi, minutes, p, real_max, team, others if team else {}, healed)
    finally:
        if team:
            Player.heal, Run.resolve_heal_shot, MedStation.update = orig_heal, orig_shot, orig_st


def _play(app, run, s, fi, minutes, p, real_max, team, others, healed):
    for _ in range(int(minutes * 3600)):
        for pid, ob in others.items():
            q = next(pl for pl in run.players if pl.pid == pid)
            if q.boon_choice:  # (the scene answers for the local player only)
                run.choose_boon(q, ob.pick(run, q.boon_choice))
            s.inputs[pid] = ob(_Mate(run, q), dict(move=V(), aim=V(q.pos), fire=False, pressed=set(), focus=False))
        app.step(1 / 60, [])
        if run.floor_idx != fi or isinstance(app.scene, ResultScene) or run.over:
            break
        if run.final is not None:
            break
        if team:  # nobody dies; a bot is only topped up when nearly dead, so what healing saves shows
            for q in run.players:
                q.downed = q.dead = False
                if q.hp < 0.25 * q.max_hp:
                    q.hp = 0.25 * q.max_hp + 1
            continue
        if p.max_hp < BIG:  # can't die: what matters is what the floor throws at it
            real_max = p.max_hp
            p.max_hp = BIG
        p.hp = BIG
        p.downed = p.dead = False
    rooms = [r for r in run.log.rooms if r.get("kind") in ("combat", "challenge") and r.get("clear")
             and r.get("f") == fi]
    return rooms, real_max, run, healed[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--builds", required=True)
    ap.add_argument("--char", default=None)
    ap.add_argument("--players", type=int, default=1, help="a team of N bots (see above)")
    ap.add_argument("--mate", default=None, help="with --players: the character of player 2 (e.g. david)")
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
        net = []
        for k in range(a.seeds):
            rs, mx, run, healed = play_floor(fi, snap, a.difficulty, a.minutes, a.first_seed + k, not a.no_quests,
                                             a.players, a.mate)
            rooms += rs
            if a.players > 1 and rs:
                net += [100 * (sum(r["dmg"] for r in rs) - healed) / mx / len(rs)] * len(rs)
            for name, (amt, n) in run.log.damage.items():
                key = name.split(":")[0]
                src[key] = src.get(key, 0.0) + amt
            pct += [100 * r["dmg"] / mx for r in rs]  # (a team: mx = the team's total max HP)
            hits += [r["hits"] for r in rs]
            clear += [r["clear"] for r in rs]
        if not rooms:
            print(f"F{fi + 1} {C.FLOORS[fi]['name'][:14]:14}  no combat rooms cleared")
            continue
        great = "" if a.no_quests else next((q["id"] for q in snap.get("quests", []) if q["kind"] == "greater"), "")
        print(f"F{fi + 1} {C.FLOORS[fi]['name'][:14]:14} F{snap['floor'] + 1}-{snap['sub'] + 1:<2} {len(rooms):5} "
              f"{statistics.mean(net if net else pct):8.1f}% {statistics.mean(hits):9.1f} {statistics.mean(clear):6.1f} "
              f"{run.hp_mult():8.2f} {run.dmg_mult():8.2f} {great}"
              + (f"  (raw {statistics.mean(pct):.1f}%)" if net else ""), flush=True)
        if a.sources:
            tot = sum(src.values()) or 1
            top = sorted(src.items(), key=lambda kv: -kv[1])[:6]
            print("     most damage from: " + ", ".join(f"{k} {100 * v / tot:.0f}%" for k, v in top), flush=True)


if __name__ == "__main__":
    main()
