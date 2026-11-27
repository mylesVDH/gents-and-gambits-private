"""Headless autopilot: plays runs with a bot to catch crashes and check progression.

    python tools/autoplay.py [--god] [--minutes N] [--char ID] [--shots DIR] [--seed S]
"""
import argparse
import math
import os
import random
import sys
import tempfile
import traceback

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402
from game.app import App  # noqa: E402
from game.run import Run  # noqa: E402
from game.scenes import GameScene, ResultScene, HubScene  # noqa: E402
from game.settings import ROOM  # noqa: E402
from game.entities import Pedestal, Chest, BoonOrb, Portal, Shrine  # noqa: E402
from game.dungeon import OPP  # noqa: E402
from game import content as C  # noqa: E402
from collections import deque  # noqa: E402

V = pygame.Vector2


class Bot:
    def __init__(self, god=False):
        self.god = god
        self.goal_door = None
        self.waypoint_hit = False
        self.last_pos = V()
        self.stuck = 0.0
        self.room = None
        self.t = 0.0
        self.room_time = 0.0
        self.tried = set()

    def door_point(self, d):
        return {"N": V(ROOM.centerx, ROOM.top + 5), "S": V(ROOM.centerx, ROOM.bottom - 5),
                "W": V(ROOM.left + 5, ROOM.centery), "E": V(ROOM.right - 5, ROOM.centery)}[d]

    def choose_door(self, run):
        room = run.room
        # BFS to nearest unvisited room (boss last), else boss room
        start = room.pos
        prev = {start: None}
        q = deque([start])
        found = None
        boss = None
        while q:
            c = q.popleft()
            r = run.rooms[c]
            if c != start and not r.visited and r.kind != "boss":
                found = c
                break
            if r.kind == "boss" and c != start:
                boss = boss or c
            for d, nc in r.doors.items():
                if nc not in prev:
                    if d in r.locked and run.player.keys <= 0:
                        continue
                    prev[nc] = c
                    q.append(nc)
        target = found or boss
        if target is None:
            return random.choice(list(room.doors))
        c = target
        while prev[c] != start:
            c = prev[c]
        for d, nc in room.doors.items():
            if nc == c:
                return d
        return random.choice(list(room.doors))

    def __call__(self, run, inp):
        dt = 1 / 60
        self.t += dt
        p = run.player
        if self.god:
            p.hp = max(p.hp, p.max_hp * 0.6)
        if run.room is not self.room:
            self.room = run.room
            self.goal_door = None
            self.waypoint_hit = False
            self.room_time = 0.0
            self.tried = set()
        self.room_time += dt
        pressed = set()
        enemies = [e for e in run.enemies if e.active and not e.dead]
        move = V()
        aim = V(p.pos.x + 100, p.pos.y)
        fire = False
        if enemies:
            e = min(enemies, key=lambda e: e.pos.distance_to(p.pos))
            aim = V(e.pos)
            fire = True
            d = e.pos - p.pos
            dist = d.length()
            if dist > 1:
                n = d / dist
                perp = V(-n.y, n.x) * (1 if int(self.t / 2) % 2 else -1)
                far = min(300, p.weapon.d["range"] * 0.7)
                move = perp + (n if dist > far else -n if dist < far * 0.6 else V())
            close = [b for b in run.bullets if b.owner == "enemy" and b.pos.distance_to(p.pos) < 70]
            if close and random.random() < 0.025:  # human-ish reactions
                pressed.add("dash")
            if len([b for b in run.bullets if b.owner == "enemy" and b.pos.distance_to(p.pos) < 150]) > 12:
                pressed.add("blank")
            if random.random() < 0.02:
                pressed.add("special")
            if random.random() < 0.01:
                pressed.add("active")
            if random.random() < 0.003:
                pressed.add("next")
        elif run.room.cleared:
            # visit interactables first
            targets = [it for it in run.room.interactables if id(it) not in self.tried and
                       (isinstance(it, (BoonOrb, Portal)) or
                        (isinstance(it, Pedestal) and (not it.price or run.price(it.price) <= p.gold)) or
                        (isinstance(it, Chest) and (not it.cost_gold or run.price(it.cost_gold) <= p.gold)
                         and (not it.cost_key or p.keys >= it.cost_key)) or
                        (isinstance(it, Shrine) and it.wins < 2 and run.price(it.cost) <= p.gold))]
            portal = [it for it in targets if isinstance(it, Portal)]
            non_portal = [it for it in targets if not isinstance(it, Portal)]
            pickups = [pk for pk in run.room.pickups if pk.kind in ("heart", "key", "blank", "ammo")]
            if non_portal:
                it = min(non_portal, key=lambda i: i.pos.distance_to(p.pos))
                d = it.pos - p.pos
                if d.length() < it.radius + 40:
                    pressed.add("interact")
                    self.tried.add(id(it))
                else:
                    move = d
            elif pickups and self.room_time < 6:
                move = pickups[0].pos - p.pos
            elif portal:
                d = portal[0].pos - p.pos
                if d.length() < 60:
                    pressed.add("interact")
                else:
                    move = d
            else:
                if self.goal_door is None:
                    self.goal_door = self.choose_door(run)
                if not self.waypoint_hit:
                    d = V(ROOM.center) - p.pos
                    if d.length() < 90 or self.stuck > 0.3:
                        self.waypoint_hit = True
                    move = d
                else:
                    move = self.door_point(self.goal_door) - p.pos
        if move.length_squared() > 0:
            move = move.normalize()
        # stuck detection
        if p.pos.distance_to(self.last_pos) < 0.5 and move.length_squared() > 0:
            self.stuck += dt
        else:
            self.stuck = 0
        self.last_pos = V(p.pos)
        if self.stuck > 1.0:
            move = V(random.uniform(-1, 1), random.uniform(-1, 1))
            if self.stuck > 2.5:
                from game.util import random_room_point
                p.pos = random_room_point(80, None, 0, run.room.obstacles)
                self.stuck = 0
        return dict(move=move, aim=aim, fire=fire, pressed=pressed | inp["pressed"])


def play(char_id, minutes, god, shots, seed, meta_path):
    random.seed(seed)
    app = App(meta_path=meta_path)
    ch = next(c for c in C.CHARACTERS if c["id"] == char_id)
    run = Run(app, ch, 1)
    bot = Bot(god)
    app.set_scene(GameScene(app, run, autopilot=bot))
    frames = int(minutes * 60 * 60)
    floor_seen = {0}
    shot_n = 0
    last_room = None
    rooms_entered = 0
    for f in range(frames):
        try:
            app.step(1 / 60, [])
        except Exception:
            traceback.print_exc()
            print(f"CRASH char={char_id} frame={f} floor={run.floor_idx} room={run.room.kind}")
            return False
        if run.room is not last_room:
            last_room = run.room
            rooms_entered += 1
        if run.floor_idx not in floor_seen:
            floor_seen.add(run.floor_idx)
        if shots and f % 900 == 450:
            shot_n += 1
            pygame.image.save(app.screen, os.path.join(shots, f"{char_id}_{shot_n:02d}.png"))
        if isinstance(app.scene, ResultScene):
            if shots:
                app.scene.draw(app.screen)
                pygame.image.save(app.screen, os.path.join(shots, f"{char_id}_result.png"))
            if app.scene.victory and run.loop == 0:
                print(f"  {char_id}: VICTORY at {run.time:.0f}s -> looping")
                app.scene.loop()
                app.scene.autopilot = bot
                continue
            break
    print(f"  {char_id}: over={run.over} floor={run.floor_idx + 1} loop={run.loop} t={run.time:.0f}s "
          f"kills={run.stats['kills']} rooms={rooms_entered} bosses={run.stats['bosses']} "
          f"items={sum(run.player.items.values())} boons={len(run.player.boons)} gold={run.player.gold} "
          f"hp={int(run.player.hp)}/{run.player.max_hp}")
    return True


def boss_gauntlet(shots, meta_path):
    """Fight every boss (and the angry Dealer) in god mode; check each one can be beaten."""
    from game.enemies import Boss
    from game.entities import Shopkeeper
    ok = True
    for bid in C.BOSSES:
        random.seed(hash(bid) & 0xffff)
        app = App(meta_path=meta_path)
        run = Run(app, C.CHARACTERS[0], 1)
        floor = next((i for i, f in enumerate(C.FLOORS) if bid in f["bosses"]), 1)
        run.floor_idx = floor
        run.start_floor()
        bot = Bot(god=True)
        app.set_scene(GameScene(app, run, autopilot=bot))
        room = run.room
        room.cleared = False
        room.started = True
        if bid == "dealer":
            sk = Shopkeeper(V(ROOM.centerx, ROOM.top + 100))
            room.interactables.append(sk)
            for _ in range(6):
                sk.on_shot(run)
        else:
            run.enemies.append(Boss(run, bid, V(ROOM.centerx, ROOM.top + 160)))
        for _ in range(4):
            run.give_item("calculator", quiet=True)
        t = 0
        cleared = False
        for f in range(60 * 240):
            try:
                app.step(1 / 60, [])
            except Exception:
                traceback.print_exc()
                print(f"CRASH boss={bid} frame={f}")
                return False
            if shots and f == 60 * 8:
                pygame.image.save(app.screen, os.path.join(shots, f"boss_{bid}.png"))
            if room.cleared:
                cleared = True
                t = f / 60
                break
        print(f"  boss {bid:10s}: {'beaten in %.0fs' % t if cleared else 'NOT beaten in 240s'}")
        ok &= cleared
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bosses", action="store_true")
    ap.add_argument("--god", action="store_true")
    ap.add_argument("--minutes", type=float, default=6)
    ap.add_argument("--char", default=None)
    ap.add_argument("--shots", default=None)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    meta_path = os.path.join(tempfile.gettempdir(), "alles_autoplay_save.json")
    if os.path.exists(meta_path):
        os.remove(meta_path)
    if a.shots:
        os.makedirs(a.shots, exist_ok=True)
    if a.bosses:
        ok = boss_gauntlet(a.shots, meta_path)
        print("ALL OK" if ok else "FAILURES")
        sys.exit(0 if ok else 1)
    chars = [a.char] if a.char else [c["id"] for c in C.CHARACTERS]
    ok = True
    for i, cid in enumerate(chars):
        ok &= play(cid, a.minutes, a.god, a.shots, a.seed + i, meta_path)
    print("ALL OK" if ok else "FAILURES")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
