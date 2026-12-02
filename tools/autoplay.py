"""Headless test harness (bots play the real game code).

    python tools/autoplay.py solo   [--minutes N] [--god] [--char ID] [--shots DIR]
    python tools/autoplay.py coop   [--players N] [--minutes N] [--god] [--char ID] [--shots DIR]   # real sockets on localhost
    python tools/autoplay.py bosses [--players N] [--char ID]                                        # every boss incl. Ali final
    python tools/autoplay.py floor  --floor I [--shots DIR]                               # floor tester
"""
import argparse
import math
import os
os.environ.setdefault("GG_NO_UPNP", "1")  # tests never open ports on the router
os.environ.setdefault("GG_RAISE", "1")  # errors must fail tests
os.environ.setdefault("GG_NO_DISCORD", "1")  # tests never set the real Discord status
os.environ.setdefault("GG_RELAY", "")  # tests never use the real join-code relay (tools/relaytest.py sets it)
import random
import time
import sys
import tempfile
import traceback
from collections import deque

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402
from game.app import App  # noqa: E402
from game.run import Run  # noqa: E402
from game.session import Session  # noqa: E402
from game.scenes import GameScene, ClientGameScene, ResultScene  # noqa: E402
from game.lobby import LobbyScene  # noqa: E402
from game.settings import ROOM  # noqa: E402
from game.entities import Pedestal, Chest, BoonOrb, Shrine, QuestBoard  # noqa: E402
from game.util import random_room_point  # noqa: E402
from game import content as C  # noqa: E402

V = pygame.Vector2
TMP = tempfile.gettempdir()


def fresh_app(tag):
    path = os.path.join(TMP, f"alles_test_{tag}.json")
    if os.path.exists(path):
        os.remove(path)
    app = App(meta_path=path)
    app.meta.settings["voice_mode"] = "off"
    return app


class Bot:
    """Plays like a sloppy human: strafes, shoots the nearest enemy, grabs loot, revives friends, takes quests.

    quests: walk up to each quest board once (claim, then take a Greater quest and main quests). Off with
    GG_BOT_NO_QUESTS=1 (tools/balance.py / tools/danger.py --no-quests): the baseline that never uses the board."""

    def __init__(self, quests=None):
        self.goal_door = None
        self._lvl_key = None  # the open level picker, counted once
        self._lvl_n = 0
        self.waypoint_hit = False
        self.last_pos = V()
        self.stuck = 0.0
        self.room = None
        self.t = 0.0
        self.room_time = 0.0
        self.tried = set()
        self.quests = not os.environ.get("GG_BOT_NO_QUESTS") if quests is None else bool(quests)
        self.boards = set()  # boards already used (once per board, even when the bot walks back through its room)

    @staticmethod
    def board_key(w, board):
        """A board by where it stands (a client rebuilds its room objects from every snapshot, so not by id)."""
        return (getattr(w, "loop", 0), getattr(w, "floor_idx", 0), getattr(w, "sub", 0), int(board.pos.x),
                int(board.pos.y))

    def pick(self, w, bc):
        """The card to take in an open picker. The quest board: a Greater quest whose slot is free, then main
        quests, else leave (-1). A level-up: the first picker (3 blessings) takes a blessing; after that the
        blessing card on every 3rd level-up (so runs exercise them), else the ability card when there is one, else the first item card; anything
        else (the quest-reward pick): the first card."""
        if bc.get("kind") == "level" and "boon" in (bc.get("types") or ()):
            types = list(bc["types"])
            key = (bc.get("level"), bc.get("left"), bc.get("opened"))
            if getattr(self, "_lvl_key", None) != key:  # a new picker: count it once, however often it is asked
                self._lvl_key = key
                self._lvl_n = getattr(self, "_lvl_n", 0) + 1
            if types.count("boon") > 1 or self._lvl_n % 3 == 0:
                return types.index("boon")
            if "ability" in types:
                return types.index("ability")
            return types.index("item") if "item" in types else 0
        if bc.get("kind") != "quests":
            return 0
        if not self.quests:
            return -1
        q = getattr(w, "quests", None)  # the host's QuestLog; a client counts its slots from the snapshot
        live = [e[1] for e in (q.view() if q is not None else (getattr(w, "quest_view", None) or {"a": []}))["a"]
                if e[4] == "active"]
        free = {"greater": live.count("greater") < 1, "main": live.count("main") < 2}
        order = [i for i, o in enumerate(bc["offers"]) if o[1] == "greater"] + \
                [i for i, o in enumerate(bc["offers"]) if o[1] == "main"]
        return next((i for i in order if free[bc["offers"][i][1]]), -1)

    def nav(self, w, p, goal):
        """Straight at the goal when the way is clear, else along a flow field over the map's tiles."""
        goal = V(goal)
        lv = getattr(w, "level", None)
        if lv is None or type(w.room).__name__ != "Level":
            return goal - p.pos
        if p.pos.distance_to(goal) < 700 and lv.line_clear(p.pos, goal, walker=True):
            return goal - p.pos
        key = (id(lv), int(goal.x) // 40, int(goal.y) // 40)
        if getattr(self, "_nav_key", None) != key:
            box = pygame.Rect(int(min(p.pos.x, goal.x)), int(min(p.pos.y, goal.y)), 1, 1)
            box.union_ip(pygame.Rect(int(max(p.pos.x, goal.x)), int(max(p.pos.y, goal.y)), 1, 1))
            self._nav, self._nav_key = lv.flow([goal], box.inflate(3000, 3000)), key
        d = self._nav.dir(p.pos)
        if d is None:
            self._nav = lv.flow([goal], lv.rect)
            d = self._nav.dir(p.pos)
        return d if d is not None else goal - p.pos

    def choose_goal(self, w, p):
        """Where to head on the map: the exit with 3 Boss Keys; else an unvisited room, or after a while (or when every
        room is seen) the nearest unbeaten boss room's altar."""
        lv = w.level
        if getattr(w, "boss_keys", 0) >= 3:
            ex = next((z for z in lv.zones if z.kind == "exit"), None)
            if ex is not None:
                return V(ex.rect.center), "exit"
        floor_t = w.time - getattr(w, "floor_started", 0.0)
        rooms = [z for z in lv.zones if z.kind not in ("hall", "boss", "pylon", "exit", "secret") and not z.visited
                 and not (z.key_gate and not z.gate_open and p.keys <= 0)]
        # the whole team must stand at the same altar: every bot picks the same boss room (nearest the start)
        bosses = sorted((z for z in lv.zones if z.kind in ("boss", "pylon") and not z.beaten),
                        key=lambda z: z.center.distance_to(lv.zones[0].center))
        if bosses and (not rooms or floor_t > 150):
            z = bosses[0]
            alt = next((it for it in w.room.interactables if type(it).__name__ == "BossAltar" and it.alive
                        and z.rect.collidepoint(it.pos)), None)
            return (V(alt.pos) + V(0, 60) if alt is not None else V(z.center)), "altar"
        if rooms:
            z = min(rooms, key=lambda z: z.center.distance_to(p.pos))
            return lv.free_point(z.rect.inflate(-80, -80), 30, rng=random.Random(z.id)), "room"
        if bosses:
            return V(bosses[0].center), "altar"
        return V(lv.zones[0].center), "start"

    def final_input(self, w, f, inp):
        pressed = set()
        me = f.hearts.get(str(w.local_pid))
        mv = V()
        if f.mode == "strike":
            x = f.local_cursor() if f.view else f.strike["t"]
            if 0.44 < x < 0.56 or random.random() < 0.01:
                pressed.add("strike")
        elif f.mode == "intro":
            if random.random() < 0.05:
                pressed.add("strike")
        elif f.mode == "attack" and me:
            danger = V()
            for o in f.objs:
                if o["k"] in ("mark", "heal"):
                    continue
                d = V(me["x"] - o["x"], me["y"] - o["y"])
                if 0 < d.length() < 90:
                    danger += d.normalize() * (90 - d.length())
            if danger.length() > 5:
                mv = danger.normalize()
            else:
                c = V(f.fbox.center) - V(me["x"], me["y"])
                mv = c.normalize() if c.length() > 20 else V(random.uniform(-1, 1), random.uniform(-1, 1))
        return dict(move=mv, aim=V(640, 360), fire=False, pressed=pressed | inp["pressed"], focus=False)

    def __call__(self, w, inp):
        dt = 1 / 60
        self.t += dt
        p = w.player
        if p is None or getattr(w, "level", None) is None and w.room.kind != "final":
            return inp
        if w.room is not self.room:
            self.room = w.room
            self.goal_door = None
            self.waypoint_hit = False
            self.room_time = 0.0
            self.tried = set()
            self.seen_clear = False
        if w.room.cleared and not getattr(self, "seen_clear", False):  # loot time counts from the clear
            self.seen_clear = True
            self.room_time = 0.0
        self.room_time += dt
        self.loot_t = getattr(self, "loot_t", 0.0) + dt
        pressed = set()
        lv = getattr(w, "level", None)
        on_map = lv is not None and type(w.room).__name__ == "Level"

        def clear(a, b):
            return not on_map or lv.line_clear(a, b)
        enemies = [e for e in w.enemies if e.active and not e.dead and e.spawn_t <= 0 and
                   (not on_map or e.pos.distance_to(p.pos) < 650 and clear(p.pos, e.pos) or
                    getattr(e, "mode", "alert") == "alert" and e.pos.distance_to(p.pos) < 1100)]
        move = V()
        aim = V(p.pos.x + 100, p.pos.y)
        fire = False
        downed = [q for q in w.players if q.downed and q is not p]
        if getattr(p, "op_state", "") == "watch" and getattr(p, "op_t", 0) > 0.3:
            return dict(inp, move=V(), fire=False, pressed=set())
        pylon = next((it for it in w.room.interactables if getattr(it, "surv", 0) and not getattr(it, "done", 0)),
                     None)
        fin = getattr(w, "final", None) or getattr(w, "final_view", None)
        beacons = [b for b in getattr(fin, "beacons", []) if not b.get("lit")] if fin is not None else []
        if pylon is not None:
            d = pylon.pos - p.pos
            move = d if d.length() > 90 else V(-d.y, d.x) * 0.4
            if enemies:
                e = min(enemies, key=lambda e: e.pos.distance_to(p.pos))
                aim = V(e.pos)
                fire = True
            if random.random() < 0.02:
                pressed.add("special")
        elif beacons:  # The Celestial is shielded: go light the nearest beacon, shooting on the way
            bc = min(beacons, key=lambda b: (b["x"] - p.pos.x) ** 2 + (b["y"] - p.pos.y) ** 2)
            move = V(bc["x"], bc["y"]) - p.pos
            if move.length() < 25:
                move = V()
            if enemies:
                e = min(enemies, key=lambda e: e.pos.distance_to(p.pos))
                aim = V(e.pos)
                fire = True
        elif downed and len(enemies) < 4:
            move = downed[0].pos - p.pos
            if move.length() < 30:
                move = V()
        elif enemies:
            def seen(e):  # a clear line of fire (no wall / desk in between)
                return clear(p.pos, e.pos)
            vis = [e for e in enemies if seen(e)]
            e = min(vis or enemies, key=lambda e: e.pos.distance_to(p.pos))
            aim = V(e.pos)
            fire = True
            d = e.pos - p.pos
            dist = d.length()
            if dist > 1:
                n = d / dist
                perp = V(-n.y, n.x) * (1 if int(self.t / 2) % 2 else -1)
                far = min(300, p.weapon.d["range"] * 0.7)
                move = perp + (n if dist > far else -n if dist < far * 0.6 else V())
                if not vis:  # everyone is behind cover: circle round it (keep one direction for a while)
                    side = 1 if int(self.t / 3.5) % 2 else -1
                    move = V(-n.y, n.x) * side * 1.6 + n * 0.6
            close = [b for b in w.bullets if b.owner == "enemy" and b.pos.distance_to(p.pos) < 70]
            if close and random.random() < 0.025:
                pressed.add("dash")
            if random.random() < 0.02:
                pressed.add("special")
            if p.melee_only():
                move = self.melee(w, p, e, vis, pressed, enemies)
            if random.random() < 0.01:
                pressed.add("active")
        elif w.room.cleared:
            near = [it for it in w.room.interactables if it.pos.distance_to(p.pos) < 900 and clear(p.pos, it.pos)]
            board = next((it for it in near if isinstance(it, QuestBoard) and self.quests
                          and self.board_key(w, it) not in self.boards), None)
            if board is not None and self.room_time > 20:  # can't reach it: give up on this board
                self.boards.add(self.board_key(w, board))
                board = None
            targets = [it for it in near if id(it) not in self.tried and
                       (isinstance(it, BoonOrb) or
                        (isinstance(it, Pedestal) and (not it.price or w.price(it.price, p) <= p.gold)) or
                        (isinstance(it, Chest) and (not it.cost_gold or w.price(it.cost_gold, p) <= p.gold)
                         and (not it.cost_key or p.keys >= it.cost_key)) or
                        (isinstance(it, Shrine) and it.wins < 1 and w.price(it.cost, p) <= p.gold))]
            non_portal = targets
            if board is not None:  # the quest board first (once): claim, then take quests
                d = board.pos - p.pos
                if d.length() < 40:
                    if not p.boon_choice:  # a picker that is open (a level-up) is taken first
                        pressed.add("interact")
                        self.boards.add(self.board_key(w, board))
                    self.room_time = 0.0  # the rest of the loot gets its usual time
                else:
                    move = self.nav(w, p, board.pos)
            elif non_portal and self.loot_t < 15:
                it = min(non_portal, key=lambda i: i.pos.distance_to(p.pos))
                d = it.pos - p.pos
                if d.length() < it.radius + 40:
                    pressed.add("interact")
                    self.tried.add(id(it))
                else:
                    move = self.nav(w, p, it.pos)
            elif on_map:
                if not non_portal:
                    self.loot_t = 0.0
                goal, kind = self.choose_goal(w, p)
                if kind == "altar" and goal.distance_to(p.pos) < 60:
                    if random.random() < 0.1:
                        pressed.add("interact")
                else:
                    move = self.nav(w, p, goal)
        if move.length_squared() > 0:
            move = move.normalize()
        if p.pos.distance_to(self.last_pos) < 0.5 and move.length_squared() > 0:
            self.stuck += dt
        else:
            self.stuck = 0
        self.last_pos = V(p.pos)
        # pushing into something the tile paths don't know (a shopkeeper in a doorway) jiggles the body a few px a
        # frame, which the check above never calls stuck: under 30 px of headway in 2 s means step aside for a bit
        self._prog_t = getattr(self, "_prog_t", 0.0) + dt
        if self._prog_t >= 2.0:
            moved = p.pos.distance_to(getattr(self, "_prog_pos", V(p.pos)))
            if moved < 30 and move.length_squared() > 0 and getattr(w, "arena", None) is None:
                side = V(-move.y, move.x) * random.choice((-1, 1))
                self._side_v, self._side_t = side, 0.9
            self._prog_t, self._prog_pos = 0.0, V(p.pos)
        if getattr(self, "_side_t", 0.0) > 0:
            self._side_t -= dt
            move = self._side_v + move * 0.2
        if self.stuck > 1.0:
            move = V(random.uniform(-1, 1), random.uniform(-1, 1))
            if self.stuck > 2.5 and hasattr(w, "update") and w.__class__.__name__ == "Run":
                if getattr(w, "level", None) is not None and type(w.room).__name__ == "Level":
                    p.pos = w.level.free_point(pygame.Rect(int(p.pos.x) - 200, int(p.pos.y) - 200, 400, 400), 30)
                else:
                    p.pos = random_room_point(80, None, 0, w.room.obstacles)
                self.stuck = 0
        if p.char["id"] == "david":
            aim, fire = self.medic(w, p, aim, fire, pressed)
        return dict(move=move, aim=aim, fire=fire, pressed=pressed | set(inp["pressed"]), focus=False)

    def melee(self, w, p, e, vis, pressed, enemies):
        """Maikel: closes to ~70 px of the target and swings; dashes through the group when 2+ dashes are ready;
        Blink Strike toward a target 200-380 px away. Returns the move vector."""
        d = e.pos - p.pos
        dist = d.length()
        n = d / dist if dist > 1 else V(1, 0)
        pressed.discard("special")
        pressed.discard("dash")
        if vis and 200 <= dist <= 380 and getattr(p, "special_cd", 0) <= 0:
            pressed.add("special")
        if (getattr(p, "dash_charges", 0) >= 2 and dist < 260 and sum(1 for o in enemies if o.pos.distance_to(p.pos) < 260) >= 2
                and random.random() < 0.1):
            pressed.add("dash")
        if not vis:
            side = 1 if int(self.t / 3.5) % 2 else -1
            return V(-n.y, n.x) * side * 1.6 + n * 0.6
        if dist > 70:
            return n
        return V(-n.y, n.x) * (1 if int(self.t / 2) % 2 else -1) * 0.5 + n * (0.3 if dist > 55 else -0.2)

    def medic(self, w, p, aim, fire, pressed):
        """David: the Heal Gun at a teammate within 700 px who is below 70% HP or downed (nearest first), the Field
        Pistol otherwise; the Med Station when he or a teammate close to him is below 50%."""
        mates = [q for q in w.players if q is not p and not q.dead and q.pos.distance_to(p.pos) <= 700]
        hurt = [q for q in mates if q.downed or q.hp < 0.7 * q.max_hp]
        want = "healgun" if hurt else "fieldpistol"
        if p.weapon.id != want:
            pressed.add("w1" if want == "healgun" else "w2")
        elif hurt:
            aim = V(min(hurt, key=lambda q: q.pos.distance_to(p.pos)).pos)
            fire = True
        near = [q for q in [p] + mates if q.pos.distance_to(p.pos) <= 170 and not q.dead]
        pressed.discard("special")  # (the base bot throws it at random: the Med Station is for when it is needed)
        if any(q.downed or q.hp < 0.5 * q.max_hp for q in near) and getattr(p, "special_cd", 0) <= 0:
            pressed.add("special")
        return aim, fire


def step_all(apps, frames=1):
    for _ in range(frames):
        for a in apps:
            a.step(1 / 60, [])


def shot(app, shots, name):
    if shots:
        os.makedirs(shots, exist_ok=True)
        pygame.image.save(app.screen, os.path.join(shots, name + ".png"))


# ======================================================================= solo
def solo(char_id, minutes, god, shots, seed, opts=None):
    random.seed(seed)
    app = fresh_app("solo_" + char_id)
    ch = next(c for c in C.CHARACTERS if c["id"] == char_id)
    s = Session.solo(app)
    s.me["char"] = ch["id"]
    o = dict(opts or {})
    if god:
        o["god"] = True
    run = Run(app, s.roster(), 1, o, 0)
    bot = Bot()
    app.set_scene(GameScene(app, run, s, autopilot=bot))
    for f in range(int(minutes * 3600)):
        try:
            app.step(1 / 60, [])
        except Exception:
            traceback.print_exc()
            print(f"CRASH solo char={char_id} frame={f} floor={run.floor_idx} final={run.final is not None}")
            return False
        if shots and f % 1200 == 600:
            shot(app, shots, f"solo_{char_id}_{f // 1200:02d}")
        if isinstance(app.scene, ResultScene):
            shot(app, shots, f"solo_{char_id}_result")
            break
    print(f"  solo {char_id}: over={run.over} depth=F{run.floor_idx + 1} keys={run.boss_keys} t={run.time:.0f}s kills={run.stats['kills']} "
          f"bosses={run.stats['bosses']} items={sum(run.player.items.values())} boons={len(run.player.boons)} "
          f"final={'beaten' if run.final_beaten else ('active' if run.final else 'no')}")
    return True


# ======================================================================= co-op
def coop(n_players, minutes, god, shots, opts=None, label="coop", char=None):
    """Host + (n-1) clients over real TCP sockets on localhost, all driven by bots."""
    port = random.randint(48000, 49000)
    host_app = fresh_app("host")
    host_app.meta.settings["port"] = port
    host_app.meta.unlocked = [c["id"] for c in C.CHARACTERS]
    host_app.meta.last_char = char or host_app.meta.last_char
    hs = Session.hosting(host_app, port)
    lobby = LobbyScene(host_app, hs)
    host_app.set_scene(lobby)
    clients = []
    join_to = "127.0.0.1"
    if os.environ.get("GG_JOIN_BY_CODE"):  # friends join through the relay with the host's code (tools/relaytest.py)
        t0 = time.time()
        while time.time() - t0 < 10 and not (getattr(hs, "relay", None) and hs.relay.code):
            time.sleep(0.02)
        assert getattr(hs, "relay", None) and hs.relay.code, "no join code from the relay"
        join_to = hs.relay.code
        print(f"  join code {join_to}")
    for i in range(n_players - 1):
        a = fresh_app(f"client{i}")
        a.meta.settings["name"] = f"Bot{i + 1}"
        a.meta.unlocked = [c["id"] for c in C.CHARACTERS]
        a.meta.last_char = char or C.CHARACTERS[(i + 1) % len(C.CHARACTERS)]["id"]
        cs = Session.joining(a, join_to, port)
        clients.append((a, cs))
    apps = [host_app] + [a for a, _ in clients]
    # connect
    for f in range(600):
        step_all([host_app])
        for a, cs in clients:
            for _ in cs.poll():
                pass
            if cs.me is not None and not isinstance(a.scene, LobbyScene):
                a.set_scene(LobbyScene(a, cs))
            if isinstance(a.scene, LobbyScene):
                a.step(1 / 60, [])
        if len(hs.players) == n_players and all(cs.me for _, cs in clients):
            break
    assert len(hs.players) == n_players, f"only {len(hs.players)} joined"
    if char:
        hs.set_char(char)
    for a, cs in clients:
        cs.set_ready(True)
        cs.say(f"hi from {cs.me['name']}")
    step_all(apps, 30)
    assert all(p["ready"] for p in hs.players.values()), hs.players
    lobby.cheat["god"] = god
    if opts and opts.get("start_floor"):
        lobby.cheat["start_floor"] = opts["start_floor"]
    if opts and opts.get("boss"):
        lobby.start(boss=opts["boss"])
    else:
        lobby.start()
    step_all(apps, 10)
    assert isinstance(host_app.scene, GameScene), host_app.scene
    run = host_app.scene.run
    host_app.scene.autopilot = Bot()
    for a, cs in clients:
        assert isinstance(a.scene, ClientGameScene), a.scene
        a.scene.autopilot = Bot()
    downed_once = False
    revived = False
    quest_taken = None
    heal_seen = False  # a client saw a Heal Gun shot (bullet kind "heal") in a snapshot
    swing_seen = False  # a client saw a blade swing in a snapshot
    quest_seen = []  # one result per check of the clients' quest view (mid-run, and at the end if still in game)
    for f in range(int(minutes * 3600)):
        try:
            if f == 300 and quest_taken is None:  # a team quest for the clients to see (the bots may have one)
                live = [q for q in run.quests.active if q["state"] == "active"]
                if not live and run.quests.takeable():
                    assert run.quests.take(run.quests.takeable()[0][0])
                    live = [run.quests.active[-1]]
                quest_taken = live[0]["id"] if live else None
            step_all(apps)
            if not heal_seen:
                heal_seen = any(isinstance(a.scene, ClientGameScene) and
                                any(b.kind == "heal" and b.owner == "heal" for b in a.scene.cw.bullets) for a, _ in clients)
            if not swing_seen:
                swing_seen = any(isinstance(a.scene, ClientGameScene) and a.scene.cw.swings for a, _ in clients)
            if f == 900:  # checked while everyone is still in the game (bots that die end the run early)
                quest_seen.append(client_quest_check(clients, quest_taken))
        except Exception:
            traceback.print_exc()
            print(f"CRASH {label} frame={f} floor={run.floor_idx}")
            return False
        if run.final is None and not downed_once and f > 900 and len(run.players) > 1 and run.alive_players():
            q = run.players[1]
            if q.alive and not god:
                q.hp = 1
                q.god = False
                q.inv = 0
                q.hurt(50, run)
                downed_once = q.downed
        if downed_once and not revived and run.stats.get("revives", 0) > 0:
            revived = True
        if shots and f % 1200 == 600:
            for i, a in enumerate(apps[:2]):
                shot(a, shots, f"{label}_p{i}_{f // 1200:02d}")
        if isinstance(host_app.scene, ResultScene):
            step_all(apps, 30)
            for i, a in enumerate(apps[:2]):
                shot(a, shots, f"{label}_p{i}_result")
            break
    cw = clients[0][0].scene.world if hasattr(clients[0][0].scene, "world") else None
    cinfo = ""
    if isinstance(clients[0][0].scene, ClientGameScene):
        w = clients[0][0].scene.cw
        me = w.player
        cinfo = (f"client sees players={len(w.players)} enemies={len(w.enemies)} bullets={len(w.bullets)} "
                 f"level={getattr(me, 'level', '?')} (host lv {run.players[1].level})")
    if any(isinstance(a.scene, ClientGameScene) for a, _ in clients):  # (a quest claimed at a board since is gone)
        still = quest_taken if any(q["id"] == quest_taken for q in run.quests.active) else None
        quest_seen.append(client_quest_check(clients, still))
    david_in = any(p.char["id"] == "david" for p in run.players)
    if david_in and not god:  # (under --god nobody is hurt, so no heal shot is ever fired)
        print(f"  heal shot seen by a client: {'yes' if heal_seen else 'NO'}")
        if not heal_seen:
            for a, cs in clients:
                cs.close()
            hs.close()
            return False
    print("  chars:", [p.char["id"] for p in run.players])
    if all(p.char["id"] == "maikel" for p in run.players):
        print(f"  blade swing seen by a client: {'yes' if swing_seen else 'NO'}")
        if not swing_seen:
            for a, cs in clients:
                cs.close()
            hs.close()
            return False
    quest_ok = bool(quest_seen) and all(quest_seen)
    print(f"  quest check: {len(quest_seen)} run(s), {'ok' if quest_ok else 'FAILED' if quest_seen else 'NEVER RAN'}"
          f" (team quests on the host: {[q['id'] for q in run.quests.active]})")
    if not quest_ok:
        print("  a client does not see the team's quests")
        for a, cs in clients:
            cs.close()
        hs.close()
        return False
    host = hs.host
    out_kb = sum(c.bytes_out for c in host.clients.values()) / 1024
    secs = max(1.0, run.time)
    print(f"  {label} x{n_players}: over={run.over} floor={run.floor_idx + 1} t={run.time:.0f}s "
          f"kills={run.stats['kills']} bosses={run.stats['bosses']} revives={run.stats.get('revives', 0)} "
          f"downed_test={'revived' if revived else ('downed' if downed_once else 'n/a')} "
          f"host_upload={out_kb / secs / max(1, n_players - 1):.1f} KB/s/client {cinfo}")
    chat_ok = any("hi from" in ln[1] for ln in hs.chat.lines)
    print(f"  chat relayed: {chat_ok}; client scenes: {[type(a.scene).__name__ for a, _ in clients]}")
    for a, cs in clients:
        cs.close()
    hs.close()
    return True


def client_quest_check(clients, quest_taken):
    """Every client still in the game sees the team's quests and draws the M screen and the board picker from its own
    state. True when all of them do (and at least one client was checked)."""
    from game import ui as _ui
    ok, checked = True, 0
    for i, (a, cs) in enumerate(clients):
        if not isinstance(a.scene, ClientGameScene):
            continue
        checked += 1
        qv = a.scene.cw.quest_view
        ids = [e[0] for e in qv["a"]] if qv else None
        good = qv is not None and (quest_taken is None or quest_taken in ids)
        ok &= good
        _ui.draw_map_screen(a.screen, a.scene.cw)
        me = a.scene.cw.player
        keep = me.boon_choice
        me.boon_choice = dict(kind="quests", offers=[["elites", "main"], ["famine", "greater"]], n={"elites": 12},
                              opened=0.0)
        try:
            _ui.draw_boon_choice(a.screen, a.scene.cw, (0, 0), None)
        finally:
            me.boon_choice = keep
        print(f"  client{i} quest_view={'None' if qv is None else qv['a']} taken={quest_taken} "
              f"{'ok' if good else 'MISSING'}")
    return ok and checked > 0


class _As:
    """The run seen from another local player (for the bots of players 2..n)."""

    def __init__(self, run, player):
        self._run, self.player = run, player

    def __getattr__(self, k):
        return getattr(self._run, k)


def bosses(n_players, char=None):
    ok = True
    for bid in list(C.BOSSES) + ["celestial", "ali_final"]:
        if ARGS.boss and bid != ARGS.boss:
            continue
        random.seed(hash(bid) & 0xFFFF)
        app = fresh_app("boss_" + bid)
        if char:  # the host (player 0) plays this character too
            app.meta.unlocked = [c["id"] for c in C.CHARACTERS]
            app.meta.last_char = char
        s = Session.solo(app)
        roster = s.roster()
        for i in range(1, n_players):
            roster.append(dict(pid=i, name=f"Bot{i}", char=char or C.CHARACTERS[i % 9]["id"], upgrades={}))
        # a build that fits the boss's floor: 4 items, +3 per floor (a late boss against a floor-1 build never ends)
        fi = next((i for i, f in enumerate(C.FLOORS) if bid in f["bosses"]), len(C.FLOORS) - 1)
        run = Run(app, roster, 1, {"boss": bid, "god": True, "items": 4 + 3 * fi}, 0)
        bot = Bot()
        app.set_scene(GameScene(app, run, s, autopilot=bot))
        others = {i: Bot() for i in range(1, n_players)}
        t_beat = None
        for f in range(3600 * (15 if bid in ("ali_final", "golden") else 6)):
            for pid, ob in others.items():  # the other players fight too (each with its own bot)
                q = next((pl for pl in run.players if pl.pid == pid), None)
                if q is not None:
                    s.inputs[pid] = ob(_As(run, q), dict(move=V(), aim=V(q.pos), fire=False, pressed=set(),
                                                         focus=False))
            try:
                app.step(1 / 60, [])
            except Exception:
                traceback.print_exc()
                print(f"CRASH boss={bid} frame={f}")
                return False
            if f == 600:
                shot(app, ARGS.shots, f"boss_{bid}")
            if run.final is not None and f % 300 == 150:
                shot(app, ARGS.shots, f"final_{f // 600:02d}")
            room = run.room
            if (bid == "ali_final" and run.over == "victory") or (bid != "ali_final" and run.bosses_beaten > 0):
                t_beat = run.time
                break
        print(f"  boss {bid:11s}: {'beaten in %.0fs' % t_beat if t_beat else 'NOT beaten'}"
              + (f"  (final phase reached {run.final.phase if run.final else 5})" if bid == "ali_final" else ""))
        ok &= t_beat is not None
    return ok


def floor_test(idx, shots):
    app = fresh_app("floor")
    s = Session.solo(app)
    run = Run(app, s.roster(), 1, {"start_floor": idx, "god": True}, 0)
    app.set_scene(GameScene(app, run, s, autopilot=Bot()))
    for f in range(3600):
        app.step(1 / 60, [])
        if f in (90, 900, 2400):
            shot(app, shots, f"floor{idx}_{f}")
    print(f"  floor {idx + 1} ({run.floor_def['name']}): ok, rooms visited "
          f"{sum(z.visited for z in run.level.zones if z.kind != 'hall')}, kills {run.stats['kills']}")
    return True


def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["solo", "coop", "bosses", "floor"])
    ap.add_argument("--minutes", type=float, default=4)
    ap.add_argument("--players", type=int, default=3)
    ap.add_argument("--god", action="store_true")
    ap.add_argument("--char", default=None)
    ap.add_argument("--shots", default=None)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--floor", type=int, default=3)
    ap.add_argument("--boss", default=None)
    ARGS = ap.parse_args()
    random.seed(ARGS.seed)
    if ARGS.mode == "solo":
        chars = [ARGS.char] if ARGS.char else [c["id"] for c in C.CHARACTERS]
        ok = all([solo(c, ARGS.minutes, ARGS.god, ARGS.shots, ARGS.seed + i) for i, c in enumerate(chars)])
    elif ARGS.mode == "coop":
        ok = coop(ARGS.players, ARGS.minutes, ARGS.god, ARGS.shots, {"boss": ARGS.boss} if ARGS.boss else None,
                    char=ARGS.char)
    elif ARGS.mode == "bosses":
        ok = bosses(ARGS.players, char=ARGS.char)
    else:
        ok = floor_test(ARGS.floor, ARGS.shots)
    print("ALL OK" if ok else "FAILURES")
    sys.exit(0 if ok else 1)


ARGS = None
if __name__ == "__main__":
    main()
