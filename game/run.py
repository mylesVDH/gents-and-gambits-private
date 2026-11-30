"""A run (host-authoritative simulation): floors, rooms, combat, procs, rewards, co-op + revives."""
import math
import random
import pygame
from .settings import ROOM, GOLD, RARITY_COL, BOON_RARITY
from .util import V, vec_from_angle, roll, random_room_point
from .entities import (Bullet, Pickup, Hazard, Pedestal, Chest, Shrine, Portal, Shopkeeper, BoonOrb, Altar, Fountain,
                       random_item, roll_rarity)
from .enemies import Enemy, Boss
from .player import Player, Weapon, REVIVE_TIME, SCRAP_MAX
from .dungeon import generate_floor, OPP, door_pos, door_rect
from .fx import FX
from .world import World
from . import content as C
from . import abilities
from . import runlog
from .quests import QuestLog
from .runlog import RunLog

EMPTY_INPUT = dict(move=(0, 0), aim=(640, 360), fire=False, pressed=())


BOSS_RATE = 0.04      # a boss takes at most ~4% of its max HP per second at full value ...
BOSS_OVERFLOW = 0.15  # ... and only 15% of anything beyond that (The Celestial is exempt)
FINAL_RATE = 0.016    # Ali's final: slower still, so every one of his five phases gets played (was 0.022)
# Multiplayer scaling, per player beyond the first (2 players = 1x these, 8 players = 7x):
COOP = dict(hp=0.30,        # enemy HP                                   (was 0.40)
            boss_hp=0.55,   # boss HP (The Celestial and Ali's final too) (was 0.70)
            dmg=0.04,       # enemy and boss damage                       (was 0.08)
            count=0.40,     # how many enemies a room sends               (was 0.50)
            cap=2,          # how many can be alive at once
            tempo=0.03,     # enemies move, aim and attack faster          (was 0.05; at most +20%)
            elite=0.02)     # chance that an enemy is an elite             (was 0.03)
TEMPO_MAX = 1.2


def coop_scaling(players):
    """What co-op adds for this many players (shown in the lobby too)."""
    n = max(0, players - 1)
    return dict(hp=1 + COOP["hp"] * n, boss_hp=1 + COOP["boss_hp"] * n, dmg=1 + COOP["dmg"] * n,
                count=1 + COOP["count"] * n, cap=COOP["cap"] * n, tempo=min(TEMPO_MAX, 1 + COOP["tempo"] * n),
                elite=COOP["elite"] * n)


OVERFLOW_RATE = 0.5   # the overflow can add at most half the rate again (a boss loses <= 6% HP/s, Ali <= 3.3%)

class Run(World):
    """roster: list of dict(pid, name, char (id), upgrades). options: cheat/test options."""

    def __init__(self, app, roster, difficulty, options=None, local_pid=0):
        super().__init__(app.assets, app.sound, FX(app.assets))
        self.app = app
        self.meta = app.meta
        self.options = dict(options or {})
        self.quests = QuestLog(self)
        self.log = RunLog(self)  # damage by source, deaths, time per room -> runlog.jsonl
        self.mode = self.options.get("mode", "normal")  # normal | daily (one seed for everyone today)
        if self.options.get("seed") is not None:
            random.seed(self.options["seed"])
        self.difficulty = difficulty
        self.diff_mult = C.DIFFICULTIES[difficulty]["mult"]
        self.local_pid = local_pid
        self.multiplayer = len(roster) > 1 or self.options.get("force_mp", False)
        self._next_id = 1
        self.timers = []
        self.flash = None
        self.over = None  # "dead" | "victory"
        self.dealer_fight = False
        self.wave_delay = 0.0
        self.pylon_event = None
        self.net_events = []   # gameplay events for clients (achievements / index)
        self.forced_boss = None
        self.boss_hits_start = {}
        self.status_t = 0.0
        self.ledger_floor = None  # (loop, floor) whose free Golden Ledger item was already given
        chars = {c["id"]: c for c in C.CHARACTERS}
        for r in roster:
            p = Player(self, chars.get(r["char"], C.CHARACTERS[0]), r.get("upgrades", {}), r["pid"], r["name"])
            p.god = bool(self.options.get("god"))
            if not self.multiplayer:  # alone, the Heal Gun does nothing: David starts on the Field Pistol
                p.cur = next((i for i, w in enumerate(p.weapons) if w.id == "fieldpistol"), p.cur)
            self.players.append(p)
        for p in self.players:
            for _ in range(p.meta.get("headstart", 0) // 2 + self.options.get("items", 0)):
                self.give_item(random_item(roll_rarity(self, 0.1, p), self), p, quiet=True)
            p.gold += self.options.get("gold", 0)
            p.hp = p.max_hp
        if self.multiplayer:
            self.emit("coop", None, players=len(self.players))
        self.floor_idx = int(self.options.get("start_floor", 0))
        self.sub = int(self.options.get("start_sub", 0))
        test = self.options.get("enemy_test")
        if test:  # enemy tester: that enemy's floor, so it looks and scales right
            from .void_enemies import EVENTS
            self.floor_idx = next((i for i, f in enumerate(C.FLOORS)
                                   if test in f["enemies"] or (test in EVENTS and f.get("style") == "void")), 0)
        self.boss_order = []
        boss = self.options.get("boss")
        if boss == "celestial":
            self.floor_idx = next(i for i, f in enumerate(C.FLOORS) if f.get("style") == "void")
            self.sub = C.SUBFLOORS - 1
            self.forced_boss = "celestial"
        elif boss:
            self.floor_idx = next((i for i, f in enumerate(C.FLOORS) if boss in f["bosses"]), self.floor_idx)
            self.forced_boss = boss
        self.final_beaten = False
        if boss == "ali_final":
            self.floor_idx = len(C.FLOORS) - 1
            self.sub = C.SUBFLOORS - 1
            self.forced_boss = None
            boss = None
            self.start_floor()
            self.start_final()
            return
        self.start_floor()
        if test:
            self.room.interactables = []
            self.room.doors = {}  # a sealed test room: just you and the chosen enemy
            self.banner("ENEMY TEST", C.ENEMIES[test]["name"] if test in C.ENEMIES else test.title())
        if boss:
            br = next(r for r in self.rooms.values() if r.kind == "boss")
            self.banner_data = None
            self.enter_room(br, "N")

    # ============================================================ helpers
    def next_id(self):
        self._next_id += 1
        return self._next_id

    @property
    def coef(self):
        """Difficulty grows with depth (floor + subfloor), not with time."""
        return 1 + self.stage() * 0.18 * self.diff_mult + self.loop * 1.6

    def harder(self, key):
        """The extra difficulty (C.HARDER) as it builds up: C.HARDER_START on F1-1, all of it from F3-1 (and in loops)."""
        k = 1.0 if self.loop else min(1.0, self.stage() / C.HARDER_RAMP)
        lo = C.HARDER_START[key]
        return lo + (C.HARDER[key] - lo) * k

    def late_hp(self):
        """Late floors: enemy HP grows a little faster, to keep up with late builds."""
        return 1 + C.LATE_HP * max(0, self.stage() + C.SUBFLOORS * 6 * self.loop - C.LATE_FROM)

    def hp_mult(self, harder=True, late=True):
        """harder=False leaves out C.HARDER and the late-floor growth (The Celestial keeps her old HP);
        late=False leaves out only the late growth (Ali's final: his five phases are timed on their own)."""
        return self.coef ** 0.92 * self.floor_def.get("hard_hp", 1.0) *             (self.harder("hp") * (self.late_hp() if late else 1.0) if harder else 1.0)

    def dmg_mult(self):
        return ((1 + (self.coef - 1) * C.DMG_DEPTH) * self.floor_def.get("hard_dmg", 1.0) * self.harder("dmg") *
                self.coop()["dmg"] * self.quests.mod("enemy_dmg"))

    def coop(self):
        return coop_scaling(len(self.players))

    def coop_hp_scale(self):
        return self.coop()["hp"]

    def coop_boss_scale(self):
        return self.coop()["boss_hp"]

    def coop_tempo(self):
        return self.coop()["tempo"]

    def enemy_bullet_speed(self):
        perma = max((p.boon("fr_perma") for p in self.players), default=0)
        recess = 0.5 if self.time < getattr(self, "recess_until", -1.0) else 1.0
        return (1 - min(0.5, perma / 100)) * (1 + 0.04 * self.loop) * recess * self.quests.mod("enemy_speed")

    def target_player(self, pos=None):
        alive = self.alive_players()
        playing = [p for p in alive if not p.boon_choice]  # co-op: leave someone who is picking alone
        alive = playing or alive
        if not alive:
            return None
        if pos is None:
            return alive[0]
        return min(alive, key=lambda p: p.pos.distance_squared_to(pos))

    def target_pos(self, pos=None):
        for a in self.allies:
            if getattr(a, "decoy", False) and a.alive:
                return a.pos
        p = self.target_player(pos)
        return p.pos if p is not None else V(ROOM.center)

    def emit(self, kind, player, **data):
        """Gameplay event: feeds this machine's achievement tracker and is sent to clients."""
        pid = None if player is None else player.pid
        self.net_events.append(["ev", kind, pid, data])
        if len(self.net_events) > 500:
            self.net_events = self.net_events[-500:]
        tracker = getattr(self.app, "tracker", None)
        if tracker is not None and (pid is None or pid == self.local_pid):
            tracker.event(kind, **data)

    def remove_player(self, pid):
        p = self.player_by_id(pid)
        if p is None:
            return
        self.players.remove(p)
        self.toast(f"{p.name} left the game", (255, 160, 120))
        if not self.players:
            self.over = "dead"

    # ================================================================ floors
    def start_floor(self):
        self.subfloor_started = self.time
        self.boss_room_reached = False
        # bigger floors: about 1.6x the rooms they used to have
        n_rooms = max(9, self.floor_def["rooms"]) + self.sub + self.loop + max(0, len(self.players) - 2) // 2
        from .settings import room_size_for, boss_room_size_for, BASE_ROOM
        size = room_size_for(self.floor_idx)
        # boss arenas are bigger than the floor's rooms; The Celestial's arena (and the Void's pylon rooms) keep one
        # screen: her fight is laid out for it
        boss_size = BASE_ROOM if self.floor_def.get("style") == "void" else boss_room_size_for(self.floor_idx)
        seed = self.options.get("seed")
        if seed is not None:  # the daily run: this floor is the same for everyone, however the run went so far
            keep = random.getstate()
            random.seed(f"{seed}:{self.loop}:{self.floor_idx}:{self.sub}")
        self.rooms = generate_floor(n_rooms, self.floor_idx, size, boss_size, treasure=self.sub != 1)
        if self.sub == 0 or not self.boss_order:
            pool = list(self.floor_def["bosses"])
            random.shuffle(pool)
            self.boss_order = pool
        for r in self.rooms.values():
            r.group_claims = {}
        if seed is not None:
            random.setstate(keep)
        self.room = self.rooms[(0, 0)]
        from .settings import set_room_size
        set_room_size(self.room.size)
        for p in self.players:
            p.blanks = max(p.blanks, p.blanks_per_floor)
            if p.downed:
                p.downed = False
                p.hp = p.max_hp * 0.5
                p.inv = 2.0
        self.place_players(V(ROOM.centerx, ROOM.centery + 120))
        self.enter_room(self.room, None)
        sub = f"Floor {self.floor_idx + 1}  -  Sub {self.sub + 1} of {C.SUBFLOORS}" + \
            (f"  -  Loop {self.loop}" if self.loop else "")
        self.banner(self.floor_def["name"].upper(), sub)
        self.emit("floor", None, floor=self.floor_idx)
        if self.floor_idx == 0 and self.sub == 0:  # every loop: the first room has the quest board
            self.place_board(self.room, V(ROOM.centerx - 230, ROOM.centery - 30))

    def place_board(self, room, want, claim_only=False):
        """The quest board near `want`: on open floor and more than 90 px from everything else the room holds."""
        keep = [i.pos for i in room.interactables]
        obs = self.room.blockers() if room is self.room else room.blockers()
        area = ROOM.inflate(-160, -160)
        grid = [V(x, y) for x in range(area.left, area.right + 1, 40) for y in range(area.top, area.bottom + 1, 40)]
        grid = [g for g in grid if not any(o.inflate(120, 120).collidepoint(g) for o in obs)]
        spot = None
        for gap in (110, 90):  # prefer a roomy gap, never less than 90 px
            ok = [g for g in grid if all(g.distance_to(k) > gap for k in keep)]
            if ok:
                spot = min(ok, key=lambda g: g.distance_to(want))
                break
        if spot is None:  # no clear floor at all: the farthest point from everything
            spot = max(grid or [self.free_spot(want)], key=lambda g: min([g.distance_to(k) for k in keep] or [999]))
        if not claim_only and room.kind == "boss":  # the last boss' board: a Clean Sweep / Rush Hour settles here
            self.quest_event("subfloor_end", all_cleared=all(r.cleared for r in self.rooms.values()))
        return self.quests.spawn_board(room, spot, claim_only)

    def place_players(self, center, axis=V(1, 0)):
        n = len(self.players)
        for i, p in enumerate(self.players):
            off = (i - (n - 1) / 2) * 46
            p.pos = V(center) + axis * off
            p.pos.x = max(ROOM.left + 30, min(ROOM.right - 30, p.pos.x))
            p.pos.y = max(ROOM.top + 30, min(ROOM.bottom - 30, p.pos.y))
            p.vel = V()
            p.dash_t = 0

    def start_final(self):
        """The final encounter in The Ball Room: Ali Shalileh, owner of ALLES. The ballroom turns into his arena."""
        from .finalboss import AliEngine
        from .dungeon import Room
        self.clear_transients()
        self.banner_data = None
        self.fade = 0.6
        arena = Room(99, 99, "final")  # Ali's arena keeps one screen
        from .settings import set_room_size
        set_room_size(arena.size)
        self.main_room = arena
        for p in self.players:
            p.room = None
        self._split = False
        arena.cleared = False
        arena.started = True
        arena.visited = True
        self.room = arena
        self.wave_delay = 99
        for p in self.players:
            p.downed = False
            p.boon_choice = None
            p.hp = max(p.hp, p.max_hp * 0.5)
            if p.items.get("qunbreak"):  # Unbreakable: a hit shield in every boss fight, Ali's too
                p.hit_shield = max(p.hit_shield, 1)
        self.place_players(V(ROOM.centerx, ROOM.bottom - 70))
        self.final = AliEngine(self)
        self.boss_hits_start = {p.pid: p.hits_taken for p in self.players}
        self.emit("seen", None, key="boss:ali_final")
        self.sound.play("door")

    def final_done(self, won):
        if won:
            self.final_beaten = True
            self.stats["bosses"] += 1
            for p in self.players:
                p.essence += 60
            self.over = "victory"
        else:
            self.over = "dead"

    def stage(self):
        return self.floor_idx * C.SUBFLOORS + self.sub

    def next_floor(self):
        self.quest_event("subfloor_end", all_cleared=all(r.cleared for r in self.rooms.values()))
        if self.is_final_floor() and self.sub >= C.SUBFLOORS - 1:
            if not self.final_beaten and not self.options.get("skip_final"):
                self.start_final()
            else:
                self.over = "victory"
            return
        if self.sub < C.SUBFLOORS - 1:
            self.sub += 1
        else:
            self.sub = 0
            self.floor_idx += 1
        for p in self.players:
            p.essence += 5
            p.heal(p.max_hp * 0.25, self)
        self.sound.play("portal")
        self.fade = 0.6
        self.start_floor()

    def elite_chance(self, room):
        """Chance that a spawned enemy is an elite (Elite Night multiplies it, capped at 0.8)."""
        chance = min(0.5, 0.03 + (self.coef - 1) * 0.06 + self.floor_def.get("elite_bonus", 0.0) +
                     self.coop()["elite"])
        if room.kind == "challenge":
            chance = min(0.8, chance + 0.35)
        return min(0.8, chance * self.quests.mod("elite"))

    @property
    def quest_view(self):
        return self.quests.view()

    def quest_event(self, kind, **d):
        """A quest event (host only; ignored without a quest log)."""
        q = getattr(self, "quests", None)
        if q is not None:
            q.event(kind, **d)

    def continue_loop(self):
        self.over = None
        self.final_beaten = False
        self.final = None
        self.loop += 1
        self.quests.on_loop()
        self.floor_idx = 0
        self.sub = 0
        self.fade = 0.6
        self.emit("loop", None)
        self.log.reset()
        self.start_floor()

    # ================================================================= rooms
    def clear_transients(self):
        self.enemies = []
        self.bullets = []
        self.hazards = []
        self.beams = []
        self.allies = []
        self.markers = []
        self.heal_lines = []
        self.zaps = []
        self.swings = []  # [x, y, angle, arc_deg, reach, life]: a blade swing's arc, for the draw
        self.timers = []
        self.fx.clear()

    # ---------------------------------------------------------------- co-op: splitting up between rooms
    def here(self, p):
        if not getattr(self, "_split", False):
            return True
        return self.room_of(p) is self.room

    def room_of(self, p):
        return p.room or getattr(self, "main_room", None) or self.room

    def regroup(self, room=None):
        """Everyone together again (in `room`, default the group's room)."""
        room = room or self.room
        if room is not self.room:
            self.room = room
            from .settings import set_room_size
            set_room_size(getattr(room, "size", None))
            self.clear_transients()
        self.main_room = room
        for p in self.players:
            p.room = None
        self._split = False

    def update_split(self):
        rooms = {id(self.room_of(p)) for p in self.players if p.alive}
        self._split = len(rooms) > 1
        if not self._split:
            only = next((self.room_of(p) for p in self.players if p.alive), self.room)
            self.regroup(only)

    class _InRoom:
        def __init__(self, run, room):
            self.run, self.room = run, room

        def __enter__(self):
            run = self.run
            self.old = run.room
            if self.room is not self.old:
                from .settings import set_room_size
                run.room = self.room
                set_room_size(getattr(self.room, "size", None))
                run.fx.muted = True

        def __exit__(self, *a):
            run = self.run
            if self.room is not self.old:
                from .settings import set_room_size
                run.room = self.old
                set_room_size(getattr(self.old, "size", None))
                run.fx.muted = False

    def in_room(self, room):
        """Simulate one player's room for a moment (their walls, pickups, shops), then back to the group's."""
        return Run._InRoom(self, room)

    def move_alone(self, p, from_room, d, target):
        """Co-op: one player walks into a calm room by themselves."""
        if p.pid == self.local_pid and p.alive:
            # the room the host sees follows the host; the others stay where they are
            for q in self.players:
                if q is not p and q.room is None:
                    q.room = from_room
            p.room = None
            self.room = self.main_room = target
            from .settings import set_room_size
            set_room_size(getattr(target, "size", None))
            self.clear_transients()
            self.fade = 0.25
        else:
            p.room = None if target is self.main_room else target
        with self.in_room(target):
            entry = OPP[d]
            p.pos, p.vel, p.dash_t = V(door_pos(entry, target)), V(), 0
            if not target.visited:
                target.visited = True
                if not hasattr(target, "group_claims"):
                    target.group_claims = {}
                self.populate(target)
        self.sound.play("door", 0.2)
        self.update_split()

    def enter_room(self, room, came_from):
        self.clear_transients()
        self.room = room
        self.main_room = room  # everyone comes along
        for p in self.players:
            p.room = None
        self._split = False
        from .settings import set_room_size
        set_room_size(getattr(room, "size", None))
        if not hasattr(room, "group_claims"):
            room.group_claims = {}
        first = not room.visited
        room.visited = True
        self.log.room_enter(room)
        for p in self.players:
            if p.items.get("umbrella"):  # the Umbrella opens again in every room
                p.umbrella = 2 if p.has_syn("rainy_day") else 1
            if p.items.get("qunbreak") and room.kind == "boss":  # Unbreakable: a hit shield in every boss fight
                p.hit_shield = max(p.hit_shield, 1)
            if first and p.items.get("thermos") and p.alive:
                p.heal((6 if p.has_syn("packed_lunch") else 3) * p.stacks["thermos"], self)
        if came_from is not None:
            d = OPP[came_from]
            self.place_players(V(door_pos(d, room)), V(1, 0) if d in "NS" else V(0, 1))
        if first:
            self.populate(room)
        if not room.cleared and not room.started:
            room.started = True
            if room.kind == "boss":
                self.start_boss()
            elif room.kind == "challenge":
                self.start_trickle(room, 3 + (1 if self.floor_idx >= 3 else 0) + (1 if self.loop else 0))
                self.sound.play("door")
                self.toast("CHALLENGE: elites keep coming. Survive them for a rare reward.", (255, 140, 80))
            else:
                f = self.floor_idx
                # waves per room: F1 1-2, F2-F3 2, from F4 2-3
                self.start_trickle(room, random.choice([[1, 2], [2], [2], [2, 3]][min(3, f)]) + (1 if self.loop else 0))
                self.sound.play("door")

    def populate(self, room):
        c = V(ROOM.center)
        n = len(self.players)
        if room.kind == "treasure":  # items come from levels now: a study guide, half a level for everyone
            room.pickups.append(self.make_pickup(c, "xp", C.XP_SHARE["treasure"]))
            for _ in range(4 + self.floor_idx):
                room.pickups.append(self.make_pickup(c + V(0, 60), "coin", 5))
            self.toast("A study guide: XP for everyone.", (120, 230, 255))
        elif room.kind == "shop":
            room.interactables.append(Shopkeeper(V(ROOM.centerx, ROOM.top + 90)))
            goods = []
            rar = roll_rarity(self, 0.15)
            # items cost more the deeper the shop (gold income grows with the floor too)
            k = 1 + 0.4 * self.floor_idx
            prices = {"common": int(65 * k), "uncommon": int(130 * k), "legendary": int(260 * k)}
            goods.append(("item", random_item(rar, self), prices[rar]))  # one item for sale (was two)
            # Golden Ledger: the first item of the floor's first shop is free (once a floor)
            free_item = (any(p.items.get("qledger") for p in self.players)
                         and self.ledger_floor != (self.loop, self.floor_idx))
            goods.append(("heal", None, 40))
            goods.append(random.choice([("key", None, 35), ("blank", None, 35)]))
            goods.append(random.choice([("weapon", C.roll_found_weapon(), 85),
                                        ("active", random.choice(list(C.ACTIVES)), 95),
                                        ("ammo", None, 25)]))
            for _ in range(min(2, (n - 1) // 2)):
                r2 = roll_rarity(self, 0.1)
                goods.append(("item", random_item(r2, self), prices[r2]))
            k = len(goods)
            for i, (kind, ident, price) in enumerate(goods):
                free = False
                if free_item and kind == "item":
                    price, free_item = 0, False
                    free = True
                    self.ledger_floor = (self.loop, self.floor_idx)
                x = ROOM.centerx + (i - (k - 1) / 2) * 150
                ped = Pedestal(V(x, ROOM.centery + 90), kind, ident, price=price)
                ped.free = free
                room.interactables.append(ped)
        elif room.kind == "shrine":
            room.interactables.append(Shrine(c))
        elif room.kind == "sacrifice":
            room.interactables.append(Altar(c))
            self.toast("An altar. It wants blood.", (255, 90, 90))
        elif room.kind == "fountain":
            room.interactables.append(Fountain(c))
        elif room.kind == "armory":
            owned = {w.id for p in self.players for w in p.weapons}
            pool = []
            while len(pool) < max(2, n + 1):  # different guns, the Golden Gun rarely
                pool.append(C.roll_found_weapon(set(owned) | set(pool)))
            k = max(2, n + 1)
            for i in range(k):
                dx = (i - (k - 1) / 2) * 140
                room.interactables.append(Pedestal(c + V(dx, -30), "weapon", pool[i % len(pool)], group="armory"))
            room.interactables.append(Pedestal(c + V(0, 120), "ammo", None))
            self.toast("The armory: one weapon each.", (140, 190, 255))

    def wave_budget(self):
        b = (5 + self.floor_idx * 3 + self.coef * 2.6) * random.uniform(0.85, 1.15) * self.harder("budget")
        return b * self.coop()["count"]

    def start_trickle(self, room, waves):
        """Enemies no longer come in waves: the room gets the budget of that many waves and spends it bit by bit,
        a couple of enemies at a time, while only so many are alive at once."""
        room.trickle = sum(self.wave_budget() for _ in range(waves))
        room.trickle_t = 0.4
        room.trickle_first = True
        room.waves_left = 1  # still spawning (code that ends a room's spawns sets this to 0)

    def alive_cap(self):
        return 4 + self.floor_idx // 2 + self.coop()["cap"] + (2 if self.room.kind == "challenge" else 0)

    def update_trickle(self, dt, room, alive):
        room.trickle_t -= dt
        cap = self.alive_cap()
        if room.trickle_t > 0 or len(alive) >= cap:
            return
        grp = self.wave_budget() * (0.6 if room.trickle_first else 0.35)
        room.trickle_first = False
        spent = self.spawn_wave(budget=min(room.trickle, grp), cap=max(1, min(3, cap - len(alive))),
                                count_wave=False)
        room.trickle -= spent
        if spent <= 0 or room.trickle < 1:
            room.trickle = 0
            room.waves_left = 0
        room.trickle_t = 0.35 if not alive else random.uniform(1.0, 1.7)

    def spawn_wave(self, budget_mult=1.0, budget=None, cap=None, count_wave=True):
        """Spawn enemies for up to `budget` (a whole wave's worth by default); returns what was spent."""
        room = self.room
        if count_wave:
            room.waves_left -= 1
        if budget is None:
            budget = self.wave_budget() * budget_mult
        start_budget = budget
        pool = self.floor_def["enemies"]
        elite_chance = self.elite_chance(room)
        n = 0
        cap = cap if cap is not None else 10 + 2 * (len(self.players) - 1)
        alive_of = {}
        for e in self.enemies:
            if not e.dead:
                alive_of[e.eid] = alive_of.get(e.eid, 0) + 1
        coop_cap = 1 + 0.5 * (len(self.players) - 1)
        cm = self.floor_def.get("cost_mult", 1.0)  # a late floor re-using cheap early enemies prices them up
        while budget >= 1 and n < cap:
            choices = [e for e in pool if C.ENEMIES[e]["cost"] * cm <= budget
                       and alive_of.get(e, 0) < C.ENEMIES[e].get("cap", 99) * coop_cap]
            if not choices:
                break
            eid = random.choices(choices, weights=[C.ENEMIES[e].get("weight", 1.0) for e in choices])[0]
            cost = C.ENEMIES[eid]["cost"] * cm
            elite = None
            alive_of[eid] = alive_of.get(eid, 0) + 1
            ecost = 1.5 if room.kind == "challenge" else 2.5  # the challenge room is all about elites
            if random.random() < elite_chance and budget >= cost * ecost and not C.ENEMIES[eid].get("no_elite"):
                elite = random.choice(list(C.ELITES))
                cost *= ecost
            budget -= cost
            pos = random_room_point(70, self.target_pos(), 280, room.blockers())
            self.enemies.append(Enemy(self, eid, pos, elite))
            n += 1
        return start_budget - budget

    def stage_boss(self):
        if self.floor_def.get("style") == "void":
            # The Celestial is The Void's only real boss; subfloors 1-2 end in a pylon survival room
            return "celestial" if self.sub >= C.SUBFLOORS - 1 else "pylon"
        if self.floor_def.get("style") == "vault":
            if self.sub >= C.SUBFLOORS - 1:
                return "golden"
            return random.choice(C.VAULT_GUARDS)
        if self.floor_def.get("style") == "ballroom" and self.sub >= C.SUBFLOORS - 1:
            return "ali_final"  # the boss door of the last subfloor opens onto the final encounter
        order = self.boss_order or list(self.floor_def["bosses"])
        return order[self.sub % len(order)]

    def start_boss(self):
        self.quest_event("boss_room", sub_time=self.time - self.subfloor_started)
        self.boss_room_reached = True
        bid = self.forced_boss or self.stage_boss()
        self.forced_boss = None
        self.last_boss = bid
        if bid == "ali_final":
            self.start_final()
            return
        if bid == "pylon":
            from .celestial import Pylon
            self.pylon_event = dict(pylon=Pylon(V(ROOM.center), surv=1), t=0.0, next_wave=1.5)
            self.room.interactables.append(self.pylon_event["pylon"])
            self.room.waves_left = 0
            self.wave_delay = 99
            self.banner("THE PYLON", "charge it. survive.")
            self.sound.play("cel/Celestial_Beacon_Fakeout")
            self.boss_hits_start = {p.pid: p.hits_taken for p in self.players}
            return
        if bid == "celestial":
            from .celestial import CelestialEngine
            self.final = CelestialEngine(self)
            self.room.waves_left = 0
            self.wave_delay = 99
            self.boss_hits_start = {p.pid: p.hits_taken for p in self.players}
            self.emit("seen", None, key="boss:celestial")
            return
        b = Boss(self, bid, V(ROOM.centerx, ROOM.top + 160))
        self.enemies.append(b)
        partner = C.BOSSES[bid].get("partner")
        if partner:
            b.pos.x -= 200
            b2 = Boss(self, partner, V(ROOM.centerx + 200, ROOM.top + 160))
            self.enemies.append(b2)
            self.banner(f"{b.name.upper()} & {b2.name.upper()}", "the dynamic duo")
        else:
            self.banner(b.name.upper(), C.BOSSES[bid].get("subtitle", "boss"))
        self.sound.play("boss")
        self.room.waves_left = 0
        self.wave_delay = 99
        self.boss_hits_start = {p.pid: p.hits_taken for p in self.players}

    def start_dealer_fight(self, pos):
        self.dealer_fight = True
        self.room.cleared = False
        self.room.started = True
        self.room.waves_left = 0
        self.wave_delay = 99
        b = Boss(self, "dealer", pos)
        b.spawn_t = 0.3
        self.enemies.append(b)
        self.banner("BLACKJACK DEALER", "the house always wins")
        self.sound.play("boss")
        self.boss_hits_start = {p.pid: p.hits_taken for p in self.players}

    def update_pylon_event(self, dt, pe):
        """Hard wave survival while the pylon charges: waves keep topping the room up."""
        pe["t"] += dt
        pe["next_wave"] -= dt
        alive = [e for e in self.enemies if not e.dead]
        cap = 4 + 2 * len(self.players)
        if pe["next_wave"] <= 0 and len(alive) < cap:
            self.spawn_wave(budget_mult=1.5 + min(1.0, pe["t"] / 30))
            pe["next_wave"] = max(3.0, 6.0 - pe["t"] / 15)

    def pylon_awakened(self, pylon):
        """The survival pylon is charged: reality breaks, the room's enemies are wiped, the room is won."""
        self.pylon_event = None
        self.sound.play("cel/Celestial_Beacon_Fakeout", pos=pylon.pos)
        self.fx.ring(pylon.pos, 420, (255, 90, 200), 0.9)
        self.fx.add_shake(14)
        for e in list(self.enemies):
            if not e.dead:
                self.damage_enemy(e, e.hp + 99999, quiet=True)
        n = getattr(self, "pylons_done", 0)
        self.pylons_done = n + 1
        from .celestial import CelestialVision
        self.room.interactables.append(CelestialVision(V(ROOM.centerx, ROOM.centery - 70), seq=n))  # she appears
        for p in self.players:
            p.essence += 4
        self.clear_room()

    def boss_active(self):
        return any(e.boss and not e.dead for e in self.enemies)

    def clear_room(self):
        room = self.room
        room.cleared = True
        self.log.room_clear()
        if room.kind == "final":
            return
        self.stats["rooms"] += 1
        self.sound.play("door")
        c = self.free_spot(V(ROOM.center))  # rewards never land inside a wall
        for p in self.players:
            p.essence += 1
            if p.items.get("qstandard"):  # Battle Standard: the whole team fires faster for a while
                for q in self.players:
                    q.standard_t = 10.0
            if p.alive:
                if p.boon("gr_mercy"):
                    p.heal(p.max_hp * p.boon("gr_mercy") / 100, self)
                if p.items.get("essheart"):
                    p.heal(p.max_hp * 0.1 * p.stacks["essheart"], self)
            if p.boon("md_interest"):
                gain = min(30 * p.boons["md_interest"][1], int(p.gold * p.boon("md_interest") / 100))
                if gain > 0:
                    p.gold += gain
                    self.fx.text(p.pos - V(0, 80), f"+${gain} interest", GOLD, 22)
        for p in self.players:
            if p.items.get("lunchbox") and p.alive and \
                    random.random() < (0.5 if p.has_syn("packed_lunch") else 0.25) * min(1.5, p.stacks["lunchbox"]):
                room.pickups.append(self.make_pickup(c + V(random.uniform(-40, 40), 50), "heart"))
        n = len(self.players)
        if self.dealer_fight:
            self.dealer_fight = False
            for i in range(n):
                room.interactables.append(Pedestal(c + V((i - (n - 1) / 2) * 110, -60), "item", "deck", group="deal"))
            for it in room.interactables:
                if isinstance(it, Pedestal) and it.group != "deal":
                    it.price = 0
            self.toast("Everything is free now.", GOLD)
            return
        if room.kind == "boss":
            self.stats["bosses"] += 1
            self.give_level_share(C.XP_SHARE["boss"])
            for p in self.players:
                p.essence += 10 + 5 * self.floor_idx
            # boss items only from a floor's last boss (6 a run, not 18): the earlier bosses give hearts and coins
            # (blessings come from level-ups). A boss item nobody holds yet comes first.
            pool = [b for b in C.ITEM_POOLS["boss"] if not any(b in q.items for q in self.players)]
            pool = pool or list(C.ITEM_POOLS["boss"])
            random.shuffle(pool)
            if getattr(self, "last_boss", "") == "celestial":
                pool = ["blossom"]
            pylon_room = getattr(self, "last_boss", "") == "pylon"
            floor_end = self.sub >= C.SUBFLOORS - 1
            for i in range(n if floor_end else 0):  # pylon room: rewards to the sides, the pylon owns the middle
                x = (i - (n - 1) / 2) * 100 + (-340 if pylon_room else -60)
                room.interactables.append(Pedestal(c + V(x, 60 if pylon_room else -90), "item", pool[i % len(pool)],
                                                   group="boss"))
            room.interactables.append(Portal(c + V(0, 200 if pylon_room else 130)))
            style = self.floor_def.get("style")
            if floor_end and not pylon_room and style != "ballroom":
                self.place_board(room, c + V(-300, 60))
            elif style == "ballroom" and self.sub == C.SUBFLOORS - 2:  # claim-only: Ali's door is the next boss
                self.place_board(room, c + V(-300, 60), claim_only=True)
            for _ in range(n):
                room.pickups.append(self.make_pickup(c + V(0, 140 if pylon_room else 20), "heart"))
            self.toast("The pylon is awake." if pylon_room else "Boss defeated!", GOLD)
            return
        if getattr(room, "pylon", False):
            from .celestial import Pylon
            room.interactables.append(Pylon(random_room_point(120, c, 200, room.obstacles)))
            room.pylon = False
        if room.kind == "challenge":  # a big chunk of XP and coins (items come from levels now)
            room.pickups.append(self.make_pickup(c, "xp", C.XP_SHARE["challenge"]))
            for _ in range(6 + self.floor_idx * 2):
                room.pickups.append(self.make_pickup(c + V(0, 90), "coin", 5))
            self.toast("Challenge complete! XP for everyone.", GOLD)
            return
        r = room.reward
        if r == "gold":
            for _ in range(5 + self.floor_idx * 2):
                room.pickups.append(self.make_pickup(c, "coin", 5))
        elif r == "xp":
            room.pickups.append(self.make_pickup(c, "xp", C.XP_SHARE["chest"]))
        elif r == "heal":
            for _ in range(max(1, n // 2)):
                room.pickups.append(self.make_pickup(c, "heart"))
        elif r == "essence":
            room.pickups.append(self.make_pickup(c, "essence", random.randint(4, 7)))
        elif r == "weapon":
            owned = {w.id for p in self.players for w in p.weapons}
            room.interactables.append(Pedestal(c, "weapon", C.roll_found_weapon(owned)))
        elif r == "key":
            room.pickups.append(self.make_pickup(c, "key"))
        elif r == "blank":
            room.pickups.append(self.make_pickup(c, "blank"))
        if random.random() < 0.04:  # a locked chest now and then (bought chests are gone: they held items)
            room.interactables.append(Chest(random_room_point(90, c, 150, room.obstacles), "small", cost_key=1))

    def flow_dir(self, pos):
        """Around-the-walls direction toward the nearest player (a distance field rebuilt ~3x a second)."""
        room = self.room
        if not room.blockers():
            return None
        if getattr(self, "_flow_room", None) is not room or self.time - getattr(self, "_flow_at", -9.0) > 0.3:
            from .dungeon import DistanceField
            goals = [p.pos for p in self.alive_players()] or [V(ROOM.center)]
            self._flow = DistanceField(room.blockers(), goals)
            self._flow_room, self._flow_at = room, self.time
        return self._flow.dir(pos)

    def free_spot(self, near, clear=60):
        """`near`, or the closest point to it that is clear of the room's walls / obstacles."""
        obs = self.room.blockers()
        if not any(o.inflate(clear * 2, clear * 2).collidepoint(near) for o in obs):
            return V(near)
        for rad in range(40, 420, 30):
            for k in range(16):
                p = V(near) + V(rad, 0).rotate(k * 22.5)
                if ROOM.inflate(-120, -120).collidepoint(p) and \
                        not any(o.inflate(clear * 2, clear * 2).collidepoint(p) for o in obs):
                    return p
        return V(near)

    def change_room(self, d):
        target = self.rooms[self.room.doors[d]]
        self.fade = 0.25
        self.sound.play("door", 0.2)
        self.enter_room(target, d)

    # ============================================================ messaging
    def toast(self, text, color=(255, 255, 255), player=None):
        targets = [player] if player is not None else self.players
        for p in targets:
            p.toasts.append([text, color, 2.4])
            p.toasts = p.toasts[-4:]

    def banner(self, title, sub=""):
        self.banner_data = [title, sub, 2.6]

    def flash_screen(self, color, dur=0.2, player=None):
        targets = [player] if player is not None else self.players
        for p in targets:
            p.screen_flash = [color, dur, dur]

    def schedule(self, delay, fn):
        # a delayed attack still belongs to whoever set it up (the run log names it, not "?")
        self.timers.append([delay, fn, runlog.SOURCE])

    def on_player_downed(self, p):
        if self.final is not None and type(self.final).__name__ == "CelestialEngine":
            self.sound.play("cel/Celestial_Kill_Sound", pos=p.pos)
        self.toast(f"{p.name} is DOWN! Stand next to them to revive.", (255, 110, 110))
        self.sound.play("downed", pos=p.pos)
        self.fx.ring(p.pos, 120, (255, 80, 80), 0.6)

    # =============================================================== giving
    def give_item(self, iid, player, quiet=False):
        p = player
        if iid not in p.items:
            p.item_order.append(iid)
        p.items[iid] = p.items.get(iid, 0) + 1
        had = set(getattr(p, "synergies", ()))
        p.recalc()
        for sid in p.synergies:  # a new pair of items that work together
            if sid not in had:
                sd = C.SYN_BY_ID[sid]
                p.toasts.append([f"Synergy! {sd['name']}: {sd['desc']}", GOLD, 4.0])
                p.toasts = p.toasts[-4:]
                self.fx.ring(p.pos, 120, GOLD, 0.6)
        if iid == "hoodie":
            p.shield_hp = p.stats["shield"]
        if not quiet:
            d = C.ITEMS[iid]
            p.item_toast = [d["name"], d["desc"], RARITY_COL[d["rarity"]], 3.0]
            self.sound.play("item", pos=p.pos)
            if self.multiplayer:
                for q in self.players:
                    if q is not p:
                        q.toasts.append([f"{p.name} got {d['name']}", RARITY_COL[d["rarity"]], 2.0])

    def give_active(self, aid, pos, player):
        p = player
        if p.active:
            self.room.interactables.append(Pedestal(self.drop_spot(pos), "active", p.active))
        p.active = aid
        p.active_cd = 0
        d = C.ACTIVES[aid]
        p.item_toast = [d["name"], d["desc"], RARITY_COL["active"], 3.0]
        self.sound.play("item", pos=p.pos)

    def drop_spot(self, pos):
        c = V(ROOM.center)
        d = c - pos
        spot = pos + (d.normalize() * 80 if d.length() > 1 else V(0, 80))
        spot.x = max(ROOM.left + 90, min(ROOM.right - 90, spot.x))
        spot.y = max(ROOM.top + 90, min(ROOM.bottom - 90, spot.y))
        return spot

    def give_weapon(self, wid, pos, player):
        p = player
        if p.melee_only():  # a blade-carrier melts guns down: Scrap Steel, +8% melee damage
            if p.scrap >= SCRAP_MAX:
                p.item_toast = ["Scrap Steel", "max", (255, 170, 230), 2.5]
                self.toast("Scrap Steel · max", (255, 170, 230), p)
            else:
                p.scrap += 1
                p.item_toast = ["Scrap Steel", "+8% melee damage", (255, 170, 230), 2.5]
                self.toast("Scrap Steel · +8% melee damage", (255, 170, 230), p)
            self.sound.play("reload", pos=pos)
            return
        for i, w in enumerate(p.weapons):
            if w.id == wid:
                w.ammo = w.max_ammo(p) if w.ammo is not None else None
                p.cur = i
                self.toast(f"{w.name} ammo refilled", (150, 255, 150), p)
                return
        nw = Weapon(wid)
        if len(p.weapons) < p.max_weapons():
            p.weapons.append(nw)
            p.cur = len(p.weapons) - 1
        else:
            idx = p.cur if not p.weapons[p.cur].starter else len(p.weapons) - 1
            old = p.weapons[idx]
            self.room.interactables.append(Pedestal(self.drop_spot(pos), "weapon", old.id))
            p.weapons[idx] = nw
            p.cur = idx
        p.item_toast = [nw.name, f"{nw.d['dmg']:g} dmg - {nw.ammo} ammo", (200, 220, 255), 2.5]
        self.sound.play("reload", pos=p.pos)

    def make_pickup(self, pos, kind, value=1):
        return Pickup(pos, kind, value)

    def collect(self, pk, p):
        k = pk.kind
        if k == "xp":  # shared like gold: everyone gets this share of a level
            self.give_level_share(pk.value)
            self.fx.text(p.pos - V(0, 80), "+XP", (120, 230, 255), 24)
            self.sound.play("item", 0.05, pk.pos)
            return True
        if k == "coin":
            lucky = any(random.random() < q.boon("md_lucky") / 100 for q in self.players)
            for q in self.players:  # gold is shared: everyone gets the coin (RoR2 style)
                q.gold_frac = getattr(q, "gold_frac", 0.0) + pk.value * q.stats["gold"] * (2 if lucky else 1) * C.GOLD_GAIN
                gain = int(q.gold_frac)
                q.gold_frac -= gain
                q.gold += gain
            self.stats["gold_earned"] += pk.value
            self.sound.play("coin", 0.04, pk.pos)
        elif k == "heart":
            if p.hp >= p.max_hp:
                return False
            p.heal(p.max_hp * 0.25, self)
            self.sound.play("pickup", pos=pk.pos)
        elif k == "orb":
            p.heal(pk.value * (2 if p.has_syn("snack_time") else 1), self, quiet=True)
            self.sound.play("pickup", 0.1, pk.pos)
        elif k == "key":
            p.keys += 1
            self.sound.play("pickup", pos=pk.pos)
        elif k == "blank":
            p.blanks += 1
            self.sound.play("pickup", pos=pk.pos)
        elif k == "ammo":
            if not any(w.ammo is not None and w.ammo < w.max_ammo(p) for w in p.weapons):
                return False
            p.refill_ammo(0.4)
            self.sound.play("reload", pos=pk.pos)
        elif k == "essence":
            for q in self.players:
                q.essence += pk.value
            self.fx.text(p.pos - V(0, 80), f"+{pk.value} essence", (200, 140, 255), 22)
            self.sound.play("item", pos=pk.pos)
        return True

    def on_chest_open(self, pos, p):
        n = p.items.get("fireworks", 0)
        for i in range(6 * n):
            a = random.uniform(0, math.tau)
            self.bullets.append(Bullet(pos, vec_from_angle(a, 500), 25 * p.damage_mult(), "player",
                                       random.choice([(255, 90, 90), (90, 255, 140), (120, 160, 255)]), 5, 900,
                                       homing=2.0, explode=50, proc=0.0, src=p))

    # ================================================================ boons
    @staticmethod
    def boon_pool(p, god):
        """The blessings of `god` this player can still be offered (a unique one only once)."""
        return [b for b, d in C.BOONS.items() if d["god"] == god and not (d.get("unique") and b in p.boons)]

    @staticmethod
    def roll_boon_rarity(p):
        """A blessing's rarity index (0-3): the Mirror's Favor and luck raise it."""
        r = random.random() + 0.05 * p.meta.get("favor", 0) + 0.03 * p.stats["luck"]
        return 3 if r > 0.985 else 2 if r > 0.9 else 1 if r > 0.66 else 0

    def roll_blessing(self, p, god=None, exclude_gods=()):
        """One blessing offer (bid, rarity index) from `god`, or from a random god not in `exclude_gods` (other gods
        when one has nothing left). None only when no god has anything to offer."""
        gods = [god] if god else []
        others = [g for g in C.GODS if g != god and g not in exclude_gods]
        random.shuffle(others)
        for g in gods + others:
            pool = self.boon_pool(p, g)
            if pool:
                return random.choice(pool), self.roll_boon_rarity(p)
        return None

    def open_boon_choice(self, god, player):
        p = player
        pool = self.boon_pool(p, god)
        random.shuffle(pool)
        offers = [(bid, self.roll_boon_rarity(p)) for bid in pool[:3]]
        p.boon_choice = dict(god=god, offers=offers, opened=self.time)
        self.sound.play("item", pos=p.pos)

    # ================================================================ levels
    def kill_xp(self, e):
        """A kill's XP: the enemy's spawn cost (its size), more for elites, little for minions; divided by the co-op
        enemy-count factor so a full lobby levels at the solo pace."""
        xp = C.ENEMIES.get(getattr(e, "eid", ""), {}).get("cost", 0)
        if e.elite:
            xp *= C.XP_ELITE
        if getattr(e, "minion", False):
            xp *= C.XP_MINION
        return xp / self.coop()["count"]

    def xp_mult(self):
        """Every XP gain is x this: C.XP_GAIN, and C.XP_SOLO more when playing alone."""
        return C.XP_GAIN * (C.XP_SOLO if len(self.players) == 1 else 1.0)

    def give_xp(self, amount, players=None):
        """XP for every player (shared like gold); each level-up banks one item pick."""
        if amount <= 0:
            return
        amount *= self.xp_mult()
        for p in players or self.players:
            if p.dead:
                continue
            p.xp += amount
            while p.xp >= C.need_xp(p.level):
                p.xp -= C.need_xp(p.level)
                p.level += 1
                p.level_bank += 1
                self.fx.text(p.pos - V(0, 95), "LEVEL UP!", (120, 230, 255), 30, 1.2)
                self.fx.ring(p.pos, 90, (120, 230, 255), 0.5)
                self.sound.play("item", pos=p.pos)
                self.on_chest_open(p.pos, p)  # the Firework Pack celebrates (chests are rare now)

    def give_level_share(self, frac):
        """A big moment (boss, treasure, challenge...): this share of each player's current level."""
        for p in self.players:
            if not p.dead:
                self.give_xp(frac * C.need_xp(p.level), [p])

    def open_banked_levels(self):
        """A banked level-up opens its item pick once the player's room is clear (never mid-fight or in the final)."""
        if self.final is not None:
            return
        for p in self.players:
            if (p.level_bank <= 0 and p.quest_bank <= 0) or p.boon_choice or not p.alive:
                continue
            room = self.room_of(p)
            if not room.cleared or (room is self.room and any(not e.dead for e in self.enemies)):
                continue
            if p.quest_bank > 0:
                self.open_quest_reward(p)
            else:
                self.open_level_choice(p)

    def open_level_choice(self, p):
        """A level-up's cards: LEVEL_CHOICES - 1 different items (never boss items, better odds when higher) and one
        god blessing (last). A player's first level-up of the run is 3 blessings from 3 different gods. `types` says
        which card is which ("item" / "ability" / "boon"); a picker without it (old state) is all items. On a normal
        level-up the second item may be an ability card (see game/abilities.py)."""
        bias = min(0.25, 0.015 * (p.level - 1))
        boons, gods = [], []
        for _ in range(C.LEVEL_CHOICES if not getattr(p, "first_level_done", False) else 1):
            o = self.roll_blessing(p, exclude_gods=gods)
            if o is None:
                break
            gods.append(C.BOONS[o[0]]["god"])
            boons.append(o)
        items, seen = [], set()
        for _ in range(C.LEVEL_CHOICES - len(boons)):
            for _try in range(20):
                rar = roll_rarity(self, bias, p)
                iid = random_item(rar, self)
                if iid not in seen and not (iid in C.GUN_ONLY_ITEMS and p.melee_only()):
                    break
            seen.add(iid)
            items.append((iid, rar))
        types = ["item"] * len(items) + ["boon"] * len(boons)
        if len(items) == 2 and len(boons) == 1:  # a normal level-up (not the first): the second item may be an ability card
            aid = None
            if getattr(p, "abil_dry", 0) >= abilities.PITY or random.random() < abilities.CHANCE:
                aid = abilities.roll(self, p)
            if aid:
                items[1], types[1] = (aid, abilities.rank(p, aid) + 1), "ability"
                p.abil_dry = 0
            else:
                p.abil_dry = getattr(p, "abil_dry", 0) + 1
        p.boon_choice = dict(kind="level", level=p.level - p.level_bank + 1, offers=items + boons, types=types,
                             left=p.level_bank, opened=self.time)
        self.sound.play("item", pos=p.pos)

    def open_quest_reward(self, p):
        """A Greater quest's pick: 1 of 2 quest upgrades, preferring ones the player doesn't hold."""
        from .quests import QUEST_ITEMS
        new = [i for i in QUEST_ITEMS if i not in p.items]
        random.shuffle(new)
        old = [i for i in QUEST_ITEMS if i in p.items]
        random.shuffle(old)
        offers = [[i, "quest"] for i in (new + old)[:2]]
        p.boon_choice = dict(kind="quest_reward", offers=offers, opened=self.time)
        self.sound.play("item", pos=p.pos)

    def choose_quest(self, player, index):
        """A card on the quest board: take it if it is still there, then show what is left (or close)."""
        bc = player.boon_choice
        qid = bc["offers"][index][0]
        Q = self.quests
        if not any(o[0] == qid for o in Q.offers):
            self.toast("Already taken", (255, 180, 100), player)
        elif not Q.take(qid):
            kind = next(k for i, k in bc["offers"] if i == qid)
            self.toast("2 main quests already active" if kind == "main" else "A Greater quest is already active",
                       (255, 180, 100), player)
        else:
            self.sound.play("item", pos=player.pos)
        if Q.takeable():
            player.boon_choice = Q.picker()
        else:
            player.boon_choice = None
            player.inv = max(player.inv, 1.0)

    def choose_level_item(self, p, iid):
        p.boon_choice = None
        p.level_bank = max(0, p.level_bank - 1)
        p.first_level_done = True
        p.inv = max(p.inv, 1.0)
        self.give_item(iid, p)

    def choose_level_ability(self, p, aid):
        """A level-up's ability card: one banked level, then the card goes up a rank (Lv 3 at most)."""
        p.boon_choice = None
        p.level_bank = max(0, p.level_bank - 1)
        p.first_level_done = True
        p.inv = max(p.inv, 1.0)
        p.abil[aid] = min(abilities.MAX_RANK, p.abil.get(aid, 0) + 1)
        c = abilities.ABILITIES[aid]
        p.item_toast = [c["name"], abilities.text(aid, p.abil[aid]), abilities.COLOR, 3.0]
        self.sound.play("item", pos=p.pos)

    def choose_level_blessing(self, p, bid, ri):
        """A level-up's blessing card: one banked level, then the blessing as the orb gave it."""
        p.level_bank = max(0, p.level_bank - 1)
        p.first_level_done = True
        self.apply_boon(p, bid, ri)

    def boon_value(self, bid, ri, level=0):
        from .ui import boon_value
        return boon_value(bid, ri, level)

    def choose_boon(self, player, index):
        bc = player.boon_choice
        if not bc:
            return
        if type(index) is not int:  # a client's input is never trusted: bools and non-numbers are ignored
            return
        if bc.get("kind") == "quests" and index == -1:  # leave the board without taking anything
            player.boon_choice = None
            player.inv = max(player.inv, 1.0)
            return
        if not (0 <= index < len(bc["offers"])):
            return
        if self.time - bc.get("opened", -99.0) < 0.5:  # a picker that just opened ignores clicks/keys for a moment
            return                                      # (1-3 swap guns, A dashes: no item taken unread)
        if bc.get("kind") == "level":
            types = bc.get("types")
            if types and types[index] == "boon":
                self.choose_level_blessing(player, *bc["offers"][index])
            elif types and types[index] == "ability":
                self.choose_level_ability(player, bc["offers"][index][0])
            else:
                self.choose_level_item(player, bc["offers"][index][0])
            return
        if bc.get("kind") == "quests":
            self.choose_quest(player, index)
            return
        if bc.get("kind") == "quest_reward":
            player.boon_choice = None
            player.quest_bank = max(0, player.quest_bank - 1)
            player.inv = max(player.inv, 1.0)
            self.give_item(bc["offers"][index][0], player)
            return
        bid, ri = bc["offers"][index]
        self.apply_boon(player, bid, ri)

    def apply_boon(self, player, bid, ri):
        p = player
        d = C.BOONS[bid]
        slot = d["slot"]
        if slot != "passive":
            old = p.slots.get(slot)
            if old and old != bid:
                p.boons.pop(old, None)
            p.slots[slot] = bid
        cur = p.boons.get(bid, [0, 0, 0])
        val = self.boon_value(bid, ri, cur[1])
        p.boons[bid] = [cur[0] + val, cur[1] + 1, max(cur[2], ri)]
        if bid == "gr_defy":
            p.defiance += 1
            p.wind = True  # this life revives at the card's HP (see Player.on_lethal)
        p.recalc()
        p.boon_choice = None
        p.inv = max(p.inv, 1.0)  # a second to get your bearings after the picker
        g = C.GODS[d["god"]]
        p.item_toast = [d["name"], d["desc"].format(v=p.boons[bid][0]), g["color"], 3.0]
        self.sound.play("item", pos=p.pos)
        if ri == 3:
            self.emit("heroic", p)

    # =============================================================== combat
    def nearest_enemy(self, pos, maxd=99999, exclude=()):
        best, bd = None, maxd
        for e in self.enemies:
            if not e.active or e.dead or id(e) in exclude:
                continue
            d = e.pos.distance_to(pos)
            if d < bd:
                best, bd = e, d
        return best

    def clear_enemy_bullets(self, pos, radius):
        for b in self.bullets:
            if b.owner == "enemy" and b.alive and b.pos.distance_to(pos) < radius:
                b.alive = False
                self.fx.trail(b.pos, (200, 220, 255), 4, 0.3)

    def explode(self, pos, radius, dmg, side, color, crit=False, burn=0, src=None):
        if side == "player" and isinstance(src, Player):
            if src.has_syn("chemistry"):
                radius *= 1.4
            if src.has_syn("wildfire"):
                burn = max(burn, 10)
        self.fx.ring(pos, radius, color, 0.35)
        self.fx.burst(pos, color, 18, radius * 3, 0.4, 5)
        self.fx.add_shake(min(10, radius / 20), player=side == "player")
        self.sound.play("explode", 0.06, pos)
        if side == "player":
            for e in list(self.enemies):
                if e.active and not e.dead and e.pos.distance_to(pos) < radius + e.radius:
                    # explosions don't roll on-hit effects (a blast that hits 5 enemies could set off a chain
                    # reaction of bombs and lightning)
                    self.damage_enemy(e, dmg, crit=crit, color=color, proc=0.0, burn=burn, src=src)
        else:
            for p in self.alive_players():
                if p.pos.distance_to(pos) < radius + p.radius:
                    p.hurt(dmg, self)

    def damage_enemy(self, e, dmg, crit=False, color=None, proc=1.0, quiet=False, burn=0, chill=0, dot=False,
                     bullet=None, src=None):
        if e.dead or not e.active or getattr(e, "invuln", False):
            return
        p = src if isinstance(src, Player) else None
        if p is not None:
            e.last_src = p
            if p.items.get("ruler") and e.hp >= e.max_hp * 0.9:
                dmg *= 1 + 0.3 * p.stacks["ruler"] * (0.5 if e.boss else 1.0)
            if p.items.get("qtrophy") and (e.boss or e.elite):  # Hunter's Trophy
                dmg *= 1.2
            if e.chill_t > 0 and p.slots["attack"] == "fr_attack":
                dmg *= 1 + p.boon("fr_attack") / 100
            if e.chill_t > 0 and p.has_syn("deep_freeze"):
                dmg *= 1.15
            if e.burn_t > 0 and p.boon("inf_kindling"):
                dmg *= 1 + p.boon("inf_kindling") / 100
            if not crit and e.chill_t > 0 and p.boon("fr_brittle") and not dot and \
                    random.random() < p.boon("fr_brittle") / 100 * proc:
                crit = True
                dmg *= 2.0 + (p.stats["critdmg"] - 1.0)
            if p.items.get("highlighter") and not dot:  # mark it: everyone hits it harder for a while
                study = p.has_syn("study_group")
                e.mark_until = self.time + (6.0 if study else 3.0)
                e.mark = max(getattr(e, "mark", 0.0) if self.time < getattr(e, "mark_until", 0) else 0.0,
                             (0.12 if study else 0.08) * min(1.5, p.stacks["highlighter"]))
        if self.time < getattr(e, "mark_until", -1.0):
            dmg *= 1 + getattr(e, "mark", 0.0)
        if getattr(e, "marked_t", 0) > 0:  # Marked (Piercing Beam card): every source, burns and blasts too
            dmg *= e.marked_mult
        from .enemies import resistance, hit_cap, HIT_OVERFLOW
        res = resistance(e, self)
        if res:  # RES blocks a share of every hit
            dmg *= 1 - res / 100
        blocked = False
        cap = hit_cap(e)
        if cap is not None and dmg > cap * e.max_hp:  # no single hit takes more than a few % of a boss
            dmg = cap * e.max_hp + (dmg - cap * e.max_hp) * HIT_OVERFLOW
            blocked = True
        if e.boss and e.key != "boss:celestial":
            dmg = self.boss_damage_cap(e, dmg)
        if e.elite_shield > 0:
            take = min(e.elite_shield, dmg)
            e.elite_shield -= take
            dmg -= take
        e.hp -= dmg
        e.since_hit = 0
        self.stats["damage"] += dmg
        if not dot:
            e.flash = 0.06
        if not quiet or crit:
            col = (255, 230, 80) if crit else (color or (255, 255, 255))
            if blocked:  # a big hit the boss shrugged off: grey number
                col = (175, 180, 200)
            self.fx.text(e.pos - V(0, e.height * 0.8), f"{int(max(1, dmg))}{'!' if crit else ''}", col,
                         26 if crit else 20, 0.6, dmg=True)
        if burn:
            e.burn_t = 3.0
            e.burn_dps = max(e.burn_dps, burn * (p.damage_mult() if p else 1))
            e.burn_src = p
        if chill:
            e.chill_t = max(e.chill_t, 2.5)
        if proc > 0 and p is not None:
            self.on_hit_procs(e, dmg, crit, proc, bullet, p)
        if e.hp <= 0 and not e.dead:
            self.kill_enemy(e, src=p)

    def apply_boss_phase(self):
        """Cheat menu: start the boss fight in a later phase, by setting the boss's HP just past that phase's
        threshold (the fight's own phase logic then takes over)."""
        bosses = [e for e in self.enemies if e.boss and not e.dead and e.max_hp > 1]
        if not bosses:
            return
        ph = self.options["boss_phase"]
        for e in bosses:
            if e.key == "boss:ali_final":
                frac = 1 - (ph - 1) / 5 - 0.01
            elif e.key == "boss:celestial":
                from .celestial import PHASE_AT
                frac = dict((p, t) for t, p in PHASE_AT).get(ph, 1.0) - 0.01
            else:
                frac = {2: 0.64, 3: 0.31}.get(ph, 1.0)  # just past Boss.PHASE_AT
            e.hp = e.max_hp * frac
        self._phase_done = True

    def boss_damage_cap(self, e, dmg):
        """No build melts a boss in seconds: a boss takes damage at up to BOSS_RATE of its max HP per second (with a
        little burst); anything above that only counts BOSS_OVERFLOW. Normal builds never notice it."""
        rate = (FINAL_RATE if e.key == "boss:ali_final" else BOSS_RATE) * e.max_hp
        cap = getattr(e, "_cap", None)
        if cap is None:
            cap = e._cap = [rate * 2.0, self.time, rate * OVERFLOW_RATE]
        dt = self.time - cap[1]
        cap[0] = min(rate * 2.0, cap[0] + dt * rate)
        cap[2] = min(rate * OVERFLOW_RATE, cap[2] + dt * rate * OVERFLOW_RATE)
        cap[1] = self.time
        if dmg <= cap[0]:
            cap[0] -= dmg
            return dmg
        # past the budget only 15% counts, and that overflow has its own budget too: dozens of bouncing,
        # chaining, splitting hits per shot add up to at most OVERFLOW_RATE x the normal rate
        over = min(cap[2], (dmg - cap[0]) * BOSS_OVERFLOW)
        cap[2] -= over
        dmg = cap[0] + over
        cap[0] = 0.0
        return dmg

    def leech_heal(self, p, amt):
        """Healing from hitting things (Juice Box, Hall Monitor Badge, Gilded attack): capped per second so fast
        guns can't out-heal everything."""
        amt = min(amt, getattr(p, "leech", 0.0))
        if amt > 0:
            p.leech -= amt
            p.heal(amt, self, quiet=True)

    def on_hit_procs(self, e, dmg, crit, proc, bullet, p):
        it = p.stacks
        luck = p.stats["luck"]
        if it.get("juicebox") and random.random() < 0.3 * proc:
            self.leech_heal(p, it["juicebox"])
        if p.slots["attack"] == "gr_attack" and roll(p.boon("gr_attack") / 100 * proc, luck):
            self.leech_heal(p, 2)
        if p.slots["attack"] == "md_attack" and roll(p.boon("md_attack") / 100 * proc, luck):
            self.room.pickups.append(self.make_pickup(e.pos, "coin", 1))
        if it.get("stapler") and not e.boss and roll(0.08 * it["stapler"] * proc, luck):
            e.stun_t = max(e.stun_t, 0.6)
            self.fx.text(e.pos - V(0, e.height * 0.7), "STAPLED", (220, 220, 230), 18, 0.5)
        if it.get("icepack") and roll(0.15 * it["icepack"] * proc, luck):
            e.chill_t = max(e.chill_t, 2.5)
        chain = 0
        if it.get("charger") and roll(0.25 * proc, luck):
            chain = 2 + int(it["charger"])
        if bullet is not None and bullet.chain and roll(bullet.chain * proc, luck):
            chain = max(chain, 2)
        if chain:
            self.chain_lightning(e, dmg * 0.8, chain, src=p)
        if it.get("planes") and roll(0.08 * proc, luck):
            a = random.uniform(0, math.tau)
            self.bullets.append(Bullet(p.pos, vec_from_angle(a, 550), min(600, dmg * 2 * it["planes"]),
                                       "player", (255, 255, 255), 6, 1400, homing=3.0, proc=0.0, src=p))
        if it.get("gum") and roll(0.09 * it["gum"] * proc, luck):
            self.hazards.append(Hazard(e.pos, 70, 0, 0, "player", "bomb", (255, 120, 200), fuse=1.0,
                                       burst=dmg * 1.8, src=p))
        if p.slots["attack"] == "ch_attack" and bullet is not None and roll(p.boon("ch_attack") / 100 * proc, luck):
            for i in range(3):
                b = Bullet(e.pos, vec_from_angle(random.uniform(0, math.tau), 650), dmg * 0.5, "player",
                           (220, 120, 255), 4, 400, proc=0.0, src=p)
                b.hit_ids.add(id(e))
                self.bullets.append(b)
        if crit:
            if it.get("badge"):
                self.leech_heal(p, 3 * it["badge"])
            if it.get("caffeine"):
                p.caffeine_stacks = min(int(3 * it["caffeine"]), p.caffeine_stacks + 1)
                p.caffeine_t = 3.0
            if it.get("deck") and bullet is not None and random.random() < proc:
                self.chain_lightning(e, dmg * 0.6, max(1, int(it["deck"])), color=(255, 80, 80), src=p)

    def chain_lightning(self, src_enemy, dmg, n, color=(170, 200, 255), src=None):
        hit = {id(src_enemy)}
        cur = src_enemy
        pts = [V(src_enemy.pos)]
        for _ in range(n):
            nxt = self.nearest_enemy(cur.pos, 320, exclude=hit)
            if nxt is None:
                break
            hit.add(id(nxt))
            pts.append(V(nxt.pos))
            self.damage_enemy(nxt, dmg, color=color, proc=0.0, src=src)  # lightning doesn't set off more
            cur = nxt
        if len(pts) > 1:
            self.zaps.append([pts, 0.18, color])
            self.sound.play("zap", 0.08, pts[0])

    def kill_enemy(self, e, silent_drops=False, src=None):
        if e.dead:
            return
        e.dead = True
        e.hp = 0
        if getattr(e, "_sounds", None):  # a Void enemy: its alarm / scream / falling sound ends with it
            from .void_enemies import stop_sounds
            stop_sounds(e, self)
        p = src or getattr(e, "last_src", None) or getattr(e, "burn_src", None)
        if p is not None and p not in self.players:
            p = None
        killer = p or self.players[0]
        killer.kills += 1
        self.stats["kills"] += 1
        self.emit("kill", killer, key=e.key, elite=bool(e.elite))
        self.quest_event("kill", elite=bool(e.elite))
        if not e.boss:
            self.give_xp(self.kill_xp(e))
        self.fx.burst(e.pos, (255, 255, 255), 10, 200)
        self.fx.burst(e.pos, (230, 60, 80), 14, 260, 0.6, 5)
        self.sound.play("kill", 0.04, e.pos)
        if e.boss:
            self.fx.add_shake(16)
            self.fx.burst(e.pos, GOLD, 60, 500, 1.0, 6)
            self.clear_enemy_bullets(e.pos, 3000)
            self.beams = []
            alive = [b for b in self.enemies if b.boss and not b.dead]
            for b in alive:
                b.rage = 1.6
            if not alive:
                for m in self.enemies:
                    if not m.dead:
                        m.dead = True
                        self.fx.burst(m.pos, (255, 255, 255), 8, 160)
                bid = e.bid if e.bid != "davidmario" else "mario"
                self.quest_event("boss_kill", bid=bid)
                for q in self.players:
                    self.emit("boss_kill", q, bid=bid, hits=q.hits_taken - self.boss_hits_start.get(q.pid, 0))
            for _ in range(8 + self.floor_idx * 3):
                self.room.pickups.append(self.make_pickup(e.pos, "coin", 5))
        luck = killer.stats["luck"]
        if not silent_drops and not e.boss:
            gold_v = e.gold * (1 + 0.5 * self.floor_idx)
            ncoins = 1 if random.random() < 0.65 else 0
            if e.elite:
                ncoins = 4
                self.stats["elites"] += 1
            if killer.items.get("piggy"):
                ncoins += 1 if random.random() < 0.3 * killer.stacks["piggy"] else 0
            for _ in range(ncoins):
                self.room.pickups.append(self.make_pickup(e.pos, "coin", max(1, int(round(gold_v)))))
            if roll(0.03, luck):
                self.room.pickups.append(self.make_pickup(e.pos, "heart"))
            if roll(0.02, luck):
                self.room.pickups.append(self.make_pickup(e.pos, "key"))
            if roll(0.01, luck):
                self.room.pickups.append(self.make_pickup(e.pos, "blank"))
            if any(w.ammo is not None for q in self.players for w in q.weapons) and roll(0.07, luck):
                self.room.pickups.append(self.make_pickup(e.pos, "ammo"))
            if e.elite and roll(0.35, luck):
                self.room.pickups.append(self.make_pickup(e.pos, "essence", 2))
        if p is not None:
            it = p.stacks
            m = p.damage_mult()
            if it.get("eraser"):
                self.clear_enemy_bullets(e.pos, 70 + 40 * it["eraser"])
            if it.get("cinnamon"):
                self.room.pickups.append(self.make_pickup(e.pos, "orb", 6 * it["cinnamon"]))
            if it.get("hallpass"):
                p.barrier = min(p.max_hp * 0.4, p.barrier + 10 * it["hallpass"])
            if it.get("stinkbomb"):
                self.explode(e.pos, 120, 35 * m * it["stinkbomb"], "player", (150, 220, 80), src=p)
            if it.get("lighter"):
                for o in self.enemies:
                    if o is not e and o.active and not o.dead and o.pos.distance_to(e.pos) < 160:
                        o.burn_t = 3.0
                        o.burn_dps = max(o.burn_dps, 10 * m * it["lighter"])
                        o.burn_src = p
                self.fx.ring(e.pos, 160, (255, 140, 40), 0.3)
            if it.get("compass"):
                for i in range(int(3 * it["compass"])):
                    a = random.uniform(0, math.tau)
                    self.bullets.append(Bullet(e.pos, vec_from_angle(a, 600), 30 * m, "player", (230, 230, 255), 4,
                                               1000, homing=3.0, proc=0.0, streak=True, src=p))
            if p.boon("inf_combust") and e.burn_t > 0:
                self.explode(e.pos, 95, p.boon("inf_combust") * m, "player", (255, 100, 40), src=p)
            if p.boon("fr_shatter") and e.chill_t > 0:
                k = int(p.boon("fr_shatter"))
                for i in range(k):
                    self.bullets.append(Bullet(e.pos, vec_from_angle(math.tau * i / k, 700), 15 * m, "player",
                                               (180, 230, 255), 5, 500, proc=0.0, streak=True, src=p))
            if it.get("detention") and e.elite:
                p.special_cd = 0
                p.active_cd = 0
                p.dash_charges = p.stats["dash"]
                self.toast("Cooldowns reset!", (255, 120, 120), p)
        prev, runlog.SOURCE = runlog.SOURCE, e  # a death burst is put down to the enemy that burst
        e.on_death(self)
        runlog.SOURCE = prev

    # =============================================================== update
    def update(self, dt, inputs):
        """inputs: {pid: input dict}"""
        if self.over:
            return
        self.time += dt
        self.quest_event("tick", dt=dt)
        self.fade = max(0.0, self.fade - dt)
        timers, self.timers = self.timers, []
        for t in timers:
            t[0] -= dt
            if t[0] <= 0:
                runlog.SOURCE = t[2] if len(t) > 2 else None
                t[1]()
                runlog.SOURCE = None
            else:
                self.timers.append(t)

        for p in self.players:
            inp = inputs.get(p.pid, EMPTY_INPUT)
            room = self.room_of(p)
            if room is self.room:
                p.update(dt, self, inp)
            else:  # alone in a calm room: walk, dash, use things; no shooting or abilities there
                inp = dict(inp, fire=False, pressed=set(inp.get("pressed", ())) - {"special", "active", "blank"})
                with self.in_room(room):
                    p.update(dt, self, inp)
        from .void_enemies import operator_update, scrapmaw_update, enemy_test_update
        runlog.SOURCE = "Operator"
        operator_update(self, dt, inputs)
        runlog.SOURCE = "Scrapmaw"
        scrapmaw_update(self, dt)
        runlog.SOURCE = None
        enemy_test_update(self, dt)
        if self.options.get("boss_phase", 1) > 1 and not getattr(self, "_phase_done", False):
            self.apply_boss_phase()
        if self.final is not None:
            runlog.SOURCE = self.final
            self.final.update(dt, inputs)
            runlog.SOURCE = None
            if self.over:
                return
        if not any(not p.dead and not p.downed for p in self.players):
            self.over = "dead"
            return
        self.open_banked_levels()

        # interaction (each player acts on what is nearest to them, in their own room)
        for p in [q for q in self.players if not q.dead and not q.downed]:
            if p.boon_choice:
                continue
            with self.in_room(self.room_of(p)):
                pressed = inputs.get(p.pid, EMPTY_INPUT).get("pressed", ())
                if "interact" in pressed:
                    it = self.nearest_interactable(p)
                    if it is not None:
                        it.interact(self, p)
                for it in self.room.interactables:
                    if isinstance(it, BoonOrb) and it.alive and p.pid not in it.claimed and \
                            it.pos.distance_to(p.pos) < it.radius + p.radius:
                        it.interact(self, p)
        for room in self.occupied_rooms():
            with self.in_room(room):
                for it in room.interactables:
                    if it.alive:
                        runlog.SOURCE = it  # a room object that attacks (the Scrapmaw) is named in the run log
                        it.update(dt, self)
                runlog.SOURCE = None
                room.interactables = [i for i in room.interactables if i.alive]
                if room is not self.room:  # pickups in rooms away from the group
                    for pk in room.pickups:
                        pk.update(dt, self)
                    room.pickups = [pk for pk in room.pickups if pk.alive]

        # revives
        for p in self.players:
            if not p.downed:
                continue
            helpers = [q for q in self.alive_players() if q.pos.distance_to(p.pos) < 80]
            if helpers:
                # 1 + 0.5 per extra helper, plus 1 for each David (the Medic revives twice as fast)
                p.revive_t += dt * (1 + 0.5 * (len(helpers) - 1) + sum(1 for q in helpers if q.char["id"] == "david"))
                if p.revive_t >= REVIVE_TIME:
                    self.finish_revive(p, helpers)
            # nobody close: the bar keeps its progress (it only starts over when someone goes down again)

        room = self.room
        pe = getattr(self, "pylon_event", None)
        if pe is not None and room.started and not room.cleared:
            self.update_pylon_event(dt, pe)
        elif room.started and not room.cleared:
            alive = [e for e in self.enemies if not e.dead]
            if getattr(room, "trickle", 0) > 0 and room.waves_left > 0:
                self.update_trickle(dt, room, alive)
            elif not alive:
                if room.waves_left > 0:
                    self.wave_delay -= dt
                    if self.wave_delay <= 0:
                        self.wave_delay = 0.6
                        self.spawn_wave()
                else:
                    self.clear_room()

        # runlog.SOURCE: whoever acts, so a hit on a player is put down to the enemy / attack that dealt it
        for e in self.enemies:
            if not e.dead:
                runlog.SOURCE = e
                e.update(dt, self)
        for b in self.bullets:
            if b.alive:
                runlog.SOURCE = b.by
                b.update(dt, self)
        runlog.SOURCE = None
        self.resolve_bullets()
        for h in self.hazards:
            runlog.SOURCE = h.by
            h.update(dt, self)
        for bm in self.beams:
            runlog.SOURCE = bm.by
            bm.update(dt, self)
        runlog.SOURCE = None
        for a in self.allies:
            a.update(dt, self)
        for pk in self.room.pickups:
            pk.update(dt, self)
        self.enemies = [e for e in self.enemies if not e.dead]
        self.bullets = [b for b in self.bullets if b.alive]
        if len(self.bullets) > 1400:
            self.bullets = self.bullets[-1400:]
        self.hazards = [h for h in self.hazards if h.alive]
        self.beams = [b for b in self.beams if b.alive]
        self.allies = [a for a in self.allies if a.alive]
        self.room.pickups = [pk for pk in self.room.pickups if pk.alive]
        for mk in self.markers:
            mk[2] -= dt
        self.markers = [m for m in self.markers if m[2] > 0]
        for hl in self.heal_lines:
            hl[2] -= dt
        self.heal_lines = [h for h in self.heal_lines if h[2] > 0 and not h[1].dead]
        for z in self.zaps:
            z[1] -= dt
        self.zaps = [z for z in self.zaps if z[1] > 0]
        for sw in self.swings:
            sw[5] -= dt
        self.swings = [sw for sw in self.swings if sw[5] > 0]

        self.check_doors()

        self.fx.update(dt)
        if self.banner_data:
            self.banner_data[2] -= dt
            if self.banner_data[2] <= 0:
                self.banner_data = None
        self.status_t -= dt
        if self.status_t <= 0:
            self.status_t = 2.0
            for p in self.players:
                self.emit("status", p, items=sum(p.items.values()), gold=p.gold, floor=self.floor_idx + 1)

    def resolve_bullets(self):
        shopkeeper = None
        for it in self.room.interactables:
            if isinstance(it, Shopkeeper):
                shopkeeper = it
        alive_players = self.alive_players()
        for b in self.bullets:
            if not b.alive:
                continue
            if b.owner == "heal":
                self.resolve_heal_shot(b)
            elif b.owner == "player":
                for e in self.enemies:
                    if not e.active or e.dead or id(e) in b.hit_ids or getattr(e, "invuln", False):
                        continue
                    if e.state == "air" or e.alpha < 90:
                        continue
                    hr = e.radius + b.size
                    cy = e.pos.y - e.height * 0.25
                    if abs(b.pos.x - e.pos.x) < hr and abs(b.pos.y - cy) < hr + e.height * 0.2:
                        b.hit_ids.add(id(e))
                        if e.boss:
                            b.boss_hits = getattr(b, "boss_hits", set()) | {id(e)}
                        self.damage_enemy(e, b.dmg, crit=b.crit, color=b.color, proc=b.proc,
                                          burn=b.burn, chill=b.chill, bullet=b, src=b.src)
                        if b.knock and not e.boss and b.vel.length_squared() > 0:
                            e.knock += b.vel.normalize() * b.knock
                        self.sound.play("hit", 0.03, e.pos)
                        if b.pierce > 0:
                            b.pierce -= 1
                        else:
                            b.die(self)
                            break
                if b.alive and shopkeeper is not None and shopkeeper.alive:
                    if b.pos.distance_to(shopkeeper.pos - V(0, 20)) < 40:
                        b.alive = False
                        shopkeeper.on_shot(self)
            else:
                for p in alive_players:
                    if p.bubble_t > 0 and b.pos.distance_to(p.pos - V(0, 20)) < 62:
                        b.alive = False
                        self.fx.trail(b.pos, (150, 220, 255), 4)
                        p.bubble_eaten += 1
                        foam = abilities.val(p, "bub_foam")  # Lucky Foam (at most 5 coins a cast)
                        if foam and p.bubble_coins < 5 and random.random() < foam / 100:
                            p.bubble_coins += 1
                            self.room.pickups.append(self.make_pickup(b.pos, "coin", max(1, 1 + self.floor_idx)))
                        break
                    if b.pos.distance_to(p.pos - V(0, 14)) < p.radius * 0.75 + b.size:
                        if p.dash_t > 0 or p.inv > 0 or p.sick_t > 0 or p.boon_choice:
                            continue
                        if p.hurt(b.dmg, self, source=b.by) and b.chill:
                            p.chill_t = 2.0
                        b.alive = False
                        break

    def finish_revive(self, p, helpers):
        """A downed player gets back up (their revive bar is full): 40% HP, a moment of invulnerability."""
        p.downed = False
        p.revive_t = 0
        p.hp = p.max_hp * 0.4
        p.inv = 2.0
        self.stats["revives"] += 1
        self.toast(f"{helpers[0].name} revived {p.name}!", (120, 255, 140))
        self.fx.ring(p.pos, 160, (120, 255, 140), 0.6)
        self.sound.play("revive", pos=p.pos)
        for q in helpers:
            self.emit("revive", q, who=p.pid)

    def resolve_heal_shot(self, b):
        """A Heal Gun shot touching a teammate: heals dmg x their max HP (through Player.heal, so Famine and Halo
        apply), or speeds up the revive of a downed one. Enemy bullets don't touch it, and enemies only get hit by
        it with the Antidote Rounds card."""
        for p in self.players:
            if not b.heal_target(p, self):
                continue
            if b.pos.distance_to(p.pos - V(0, 14)) < p.radius + b.size:
                if p.downed:
                    p.revive_t = min(REVIVE_TIME, p.revive_t + 0.15)
                    if p.revive_t >= REVIVE_TIME:
                        self.finish_revive(p, [b.src])
                elif p.hp >= p.max_hp:  # only Overdose lets a shot in here: it gives a barrier instead of HP
                    od = abilities.val(b.src, "heal_overdose")
                    p.shield_hp = max(p.shield_hp, min(p.shield_hp + od, p.stats["shield"] + od))
                else:
                    amt = b.dmg * p.max_hp
                    p.heal(amt, self)
                    medic = abilities.val(b.src, "heal_medic")  # Field Medic: the shooter gets a share back
                    if medic and b.src is not None:
                        b.src.heal(amt * medic / 100, self)
                self.fx.ring(p.pos, 50, (120, 255, 150), 0.3)
                b.die(self)
                return
        src = b.src  # Antidote Rounds: the shot also hits an enemy (its damage goes through damage_enemy: Marked etc.)
        dmg = abilities.val(src, "heal_antidote")
        if dmg:
            for e in self.enemies:
                if not e.active or e.dead or getattr(e, "invuln", False) or e.state == "air" or e.alpha < 90:
                    continue
                hr = e.radius + b.size
                if abs(b.pos.x - e.pos.x) < hr and abs(b.pos.y - (e.pos.y - e.height * 0.25)) < hr + e.height * 0.2:
                    self.damage_enemy(e, dmg * src.damage_mult(), color=b.color, proc=0, chill=1, src=src)
                    self.sound.play("hit", 0.03, e.pos)
                    b.die(self)
                    return

    def occupied_rooms(self):
        """The group's room first, then any room a player walked into alone."""
        out = [self.room]
        for p in self.players:
            rm = self.room_of(p)
            if rm not in out and not p.dead:
                out.append(rm)
        return out

    def check_doors(self):
        """Doors of every room a player is in. Calm rooms (cleared, shops, treasure...) you may walk into alone in
        co-op; a room with enemies only opens when every living player is in the same room."""
        everyone = [p for p in self.players if not p.dead and not p.downed]
        for p in everyone:
            room = self.room_of(p)
            if not room.cleared:
                continue
            with self.in_room(room):
                d = self.door_touched(p, room)
            if d is None:
                continue
            target = self.rooms.get(tuple(room.doors[d]))
            if target is None:
                continue
            if d in room.locked:
                if p.keys > 0:
                    p.keys -= 1
                    room.locked.discard(d)
                    target.locked.discard(OPP[d])
                    self.toast(f"{p.name} unlocked the door", (230, 230, 240))
                    self.sound.play("pickup")
                else:
                    if not p.toasts or p.toasts[-1][0] != "Locked - needs a key":
                        self.toast("Locked - needs a key", (255, 150, 150), p)
                    continue
            hostile = not target.cleared and target.kind in ("combat", "boss", "challenge")
            if not self.multiplayer or hostile:
                here = [q for q in everyone if self.room_of(q) is room]
                if len(here) < len(everyone):  # a fight: everyone goes in together
                    msg = f"Everyone has to be here to go in ({len(here)}/{len(everyone)})"
                    if not p.toasts or p.toasts[-1][0] != msg:
                        self.toast(msg, (255, 200, 120), p)
                    with self.in_room(room):
                        p.pos += (V(ROOM.center) - p.pos).normalize() * 14  # step back from the door
                    continue
                if any(q.downed for q in self.players) and self.multiplayer:
                    if not p.toasts or p.toasts[-1][0] != "Revive your teammates first!":
                        self.toast("Revive your teammates first!", (255, 150, 150), p)
                    continue
                if room is not self.room:
                    self.regroup(room)
                self.change_room(d)
                return
            self.move_alone(p, room, d, target)
            return

    def door_touched(self, p, room):
        r = p.radius + 3
        for d in room.doors:
            c = door_rect(d, room).center  # the door can sit anywhere along its wall
            if d == "N":
                inside = abs(p.pos.x - c[0]) < 45 and p.pos.y - r <= ROOM.top + 1
            elif d == "S":
                inside = abs(p.pos.x - c[0]) < 45 and p.pos.y + r >= ROOM.bottom - 1
            elif d == "W":
                inside = abs(p.pos.y - c[1]) < 45 and p.pos.x - r <= ROOM.left + 1
            else:
                inside = abs(p.pos.y - c[1]) < 45 and p.pos.x + r >= ROOM.right - 1
            if inside:
                return d
        return None
