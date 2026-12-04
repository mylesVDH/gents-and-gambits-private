"""A run (host-authoritative simulation): floors, rooms, combat, procs, rewards, co-op + revives."""
import math
import random
import pygame
from .settings import ROOM, GOLD, RARITY_COL, BOON_RARITY, set_room_rect
from .util import V, vec_from_angle, roll, random_room_point
from .entities import (Bullet, Pickup, Hazard, Pedestal, Chest, Shrine, Shopkeeper, BoonOrb, Altar, Fountain, BossAltar,
                       random_item, roll_rarity)
from .enemies import Enemy, Boss, AWAKE
from .player import Player, Weapon, REVIVE_TIME, SCRAP_MAX
from .mapgen import generate_level
from .tilemap import Level, ArenaRoom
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
GUARD_MULT = 0.6       # a boss takes 60% of every hit ... (The Celestial's beacons do that job for her)
WEAK_CAP_MULT = 3.0    # ... except in its own weak stage: full damage and 3x the per-second cap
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
        self.level = None        # the floor's TileMap
        self.arena = None        # the zone whose fight is locked in (boss, pylon, challenge, the dealer's shrine)
        self.boss_keys = 0       # Boss Keys the team holds on this floor (3 open the exit)
        self.bosses_beaten = 0   # bosses beaten on this floor
        test = self.options.get("enemy_test")
        if test:  # enemy tester: that enemy's floor, so it looks and scales right
            from .void_enemies import EVENTS
            self.floor_idx = next((i for i, f in enumerate(C.FLOORS)
                                   if test in f["enemies"] or (test in EVENTS and f.get("style") == "void")), 0)
        boss = self.options.get("boss")
        if boss in ("celestial", "pylon"):
            self.floor_idx = next(i for i, f in enumerate(C.FLOORS) if f.get("style") == "void")
            self.forced_boss = boss
        elif boss:
            self.floor_idx = next((i for i, f in enumerate(C.FLOORS) if boss in f["bosses"]), self.floor_idx)
            self.forced_boss = boss
        self.final_beaten = False
        if boss == "ali_final":
            self.floor_idx = len(C.FLOORS) - 1
            self.forced_boss = None
            boss = None
            self.start_floor()
            self.start_final()
            return
        self.start_floor()
        if test:
            self.room.interactables = []
            self.banner("ENEMY TEST", C.ENEMIES[test]["name"] if test in C.ENEMIES else test.title())
        if boss:  # the boss tester: straight into the locked arena
            bz = next(z for z in self.level.zones if z.kind in ("boss", "pylon"))
            self.banner_data = None
            self.place_players(bz.center + V(0, bz.rect.height * 0.3))
            self.enter_arena(bz)

    # ============================================================ helpers
    def next_id(self):
        self._next_id += 1
        return self._next_id

    def stage(self):
        """Depth in steps of the old subfloors: 3 a floor, one more for each of the first two bosses beaten on it."""
        return self.floor_idx * C.SUBFLOORS + min(C.SUBFLOORS - 1, self.bosses_beaten)

    @property
    def coef(self):
        """Difficulty grows with depth (floor + bosses beaten on it), not with time."""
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
        depth = C.HP_DEPTH if harder and late else 0.92  # The Celestial and Ali's final keep the old curve
        return self.coef ** depth * self.floor_def.get("hard_hp", 1.0) *             (self.harder("hp") * (self.late_hp() if late else 1.0) if harder else 1.0)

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
        """A new floor: its map (the same for everyone on a daily seed), the start room, the quest board."""
        self.floor_started = self.time
        self.boss_clock = self.time  # Speedrunner: reach a new boss room within N s of this
        self.boss_room_reached = False
        self.boss_keys = 0
        self.bosses_beaten = 0
        self.arena = None
        seed = self.options.get("seed")
        rng = random.Random(f"{seed}:{self.loop}:{self.floor_idx}") if seed is not None else random.Random(random.random())
        test = self.forced_boss
        self.level = generate_level(self.floor_idx, self.floor_def, self.loop, len(self.players), rng, test_boss=test)
        from . import events as EV
        self.blackout = self.infection = self.surge = self.drill = None  # (a running Blackout / Braas Infection ends with its floor)
        self.event = EV.roll(self, rng)  # the floor's global event (None most floors)
        self.rooms = {}
        self.room = Level(self)
        self.main_room = self.room
        self._flow = None
        set_room_rect(self.level.rect)
        self.clear_transients()
        for p in self.players:
            p.room = None
            p.zone = None
            p.blanks = max(p.blanks, p.blanks_per_floor)
            if p.downed:
                p.downed = False
                p.hp = p.max_hp * 0.5
                p.inv = 2.0
        self.place_players(self.level.spawn_point)
        if not test and not self.options.get("enemy_test"):
            for z in self.level.zones:
                if z.kind == "combat":
                    self.spawn_room(z)
        sub = f"Floor {self.floor_idx + 1}  -  Boss Keys 0/3" + (f"  -  Loop {self.loop}" if self.loop else "")
        self.banner(self.floor_def["name"].upper(), sub)
        EV.announce(self)  # a whole-floor global event: announced after the floor's own banner
        self.emit("floor", None, floor=self.floor_idx)
        for z in self.level.zones:  # the fight rooms' altars: the whole team gathers, someone presses E
            if z.kind in ("boss", "pylon", "challenge"):
                self.room.interactables.append(BossAltar(self.level.free_point(
                    pygame.Rect(int(z.center.x) - 60, int(z.center.y) - 60, 120, 120), 60), z.kind))
        for p in self.players:
            self.enter_zone(p, self.level.zone_at(p.pos))
        if not test:  # every floor: the start room has the quest board (the last floor's only pays out: Ali is next)
            self.place_board(self.room, self.level.board_point, claim_only=self.is_final_floor())

    def place_board(self, room, want, claim_only=False):
        """The quest board near `want`: on open floor and more than 90 px from everything else around it."""
        keep = [i.pos for i in self.room.interactables if i.pos.distance_to(want) < 600]
        lv = self.level
        z = lv.zone_at(want) if lv is not None else None
        area = (z.rect if z is not None else pygame.Rect(int(want.x) - 300, int(want.y) - 300, 600, 600)).inflate(-160, -160)
        grid = [V(x, y) for x in range(area.left, area.right + 1, 40) for y in range(area.top, area.bottom + 1, 40)]
        grid = [g for g in grid if lv.spot_free(g, 60)]
        spot = None
        for gap in (110, 90):  # prefer a roomy gap, never less than 90 px
            ok = [g for g in grid if all(g.distance_to(k) > gap for k in keep)]
            if ok:
                spot = min(ok, key=lambda g: g.distance_to(want))
                break
        if spot is None:  # no clear floor at all: the farthest point from everything
            spot = max(grid or [self.free_spot(want)], key=lambda g: min([g.distance_to(k) for k in keep] or [999]))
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
        self.clear_transients()
        self.banner_data = None
        self.fade = 0.6
        arena = ArenaRoom("final")  # Ali's arena keeps one screen, off the map
        from .settings import set_room_size
        set_room_size(arena.size)
        self.main_room = arena
        self.arena = None
        for p in self.players:
            p.room = None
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
                p.essence += C.ESSENCE_FINAL
            self.over = "victory"
        else:
            self.over = "dead"

    def all_rooms_cleared(self):
        return all(z.cleared for z in self.level.zones if z.kind == "combat") if self.level is not None else True

    def next_floor(self):
        """Everyone stood on the exit's stairs: the next floor (on the last floor: Ali's final encounter)."""
        self.quest_event("floor_end", all_cleared=self.all_rooms_cleared())
        if self.is_final_floor():
            if not self.final_beaten and not self.options.get("skip_final"):
                self.start_final()
            else:
                self.over = "victory"
            return
        from . import events as EV
        EV.floor_done(self)  # (a Lights Out floor pays out)
        self.floor_idx += 1
        for p in self.players:
            p.essence += C.ESSENCE_FLOOR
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
        self.fade = 0.6
        self.emit("loop", None)
        self.log.reset()
        self.start_floor()

    # ================================================================= rooms
    def clear_transients(self):
        self.enemies = []
        self.clear_effects()

    def clear_effects(self):
        """Bullets, hazards, beams, allies, markers... everything short-lived but the enemies."""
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

    # ---------------------------------------------------------------- the map: zones, arenas, walls
    def room_of(self, p):
        return self.room

    def solids(self, rect, walker=True):
        """Solid rects round `rect`: the map's wall / gate (and for walkers pit) tiles, or the off-map arena's."""
        if self.level is None or isinstance(self.room, ArenaRoom):
            r = self.room
            return list(r.obstacles) + (list(getattr(r, "pits", [])) if walker else [])
        return self.level.solids_near(rect, walker)

    def area_rect(self, pos):
        """Where something at pos lives: the locked arena, else its zone (a hall counts), else a box round it."""
        if self.arena is not None or self.level is None:
            return ROOM
        z = self.level.zone_at(pos)
        if z is not None:
            return z.rect
        return pygame.Rect(int(pos[0]) - 300, int(pos[1]) - 300, 600, 600)

    def enter_arena(self, zone):
        """Lock the team into a fight zone: its gate shuts and ROOM becomes the arena (boss code uses ROOM)."""
        self.arena = zone
        if zone.gates:
            self.level.set_gate(zone, False)
        set_room_rect(zone.rect)
        zone.visited = zone.seen = True
        self.clear_effects()
        for it in self.room.interactables:  # the altar has done its job
            if isinstance(it, BossAltar) and zone.rect.collidepoint(it.pos):
                it.alive = False
        for p in self.players:  # spectators and stragglers are brought in
            if p.items.get("qunbreak") and zone.kind in ("boss", "pylon"):  # Unbreakable: a hit shield a boss fight
                p.hit_shield = max(p.hit_shield, 1)
            if not zone.rect.inflate(-40, -40).collidepoint(p.pos):
                p.pos = self.level.free_point(zone.rect.inflate(-80, -80), 30, rng=random)
                p.vel = V()
        for e in self.enemies:  # a room enemy that chased the team in is put back home; anything else goes
            if e.boss or not zone.rect.inflate(80, 80).collidepoint(e.pos):
                continue
            if e.nest is not None:
                e.pos = self.level.free_point(e.nest.rect.inflate(-80, -80), 30)
                e.mode, e.vel = "patrol", V()
            else:
                e.dead = True
        self.enemies = [e for e in self.enemies if not e.dead]
        if not zone.cleared and not zone.started:
            zone.started = True
            if zone.kind in ("boss", "pylon"):
                self.start_boss(zone)
            elif zone.kind == "challenge":
                self.start_trickle(self.room, 3 + (1 if self.floor_idx >= 3 else 0) + (1 if self.loop else 0))
                self.sound.play("door")
                self.toast("CHALLENGE: elites keep coming. Survive them for a rare reward.", (255, 140, 80))

    def leave_arena(self):
        """The fight is over: the gate opens and the map is the room again."""
        zone = self.arena
        self.arena = None
        if zone is not None and zone.gates:
            self.level.set_gate(zone, True)
        if self.level is not None:
            set_room_rect(self.level.rect)
        self.room.trickle = 0
        self.room.waves_left = 0

    def enter_zone(self, p, zone):
        """A player walked into a zone: specials are set up on the first visit; Thermos / Umbrella fire on a new room."""
        p.zone = zone
        if zone is None:
            return
        zone.seen = True
        if zone.kind == "hall":
            return
        first = not zone.visited
        zone.visited = True
        if first:
            self.log.room_enter(zone)
            self.populate(zone)
            if p.alive:
                for q in self.players:
                    if q.alive and q.items.get("thermos") and q.pos.distance_to(p.pos) < 900:
                        q.heal((6 if q.has_syn("packed_lunch") else 3) * q.stacks["thermos"], self)
        if p.items.get("umbrella") and first:  # the Umbrella opens again in every new room
            p.umbrella = 2 if p.has_syn("rainy_day") else 1

    def update_zones(self):
        """Who is in which zone now."""
        if self.level is None or isinstance(self.room, ArenaRoom):
            return
        for p in self.players:
            if p.dead:
                continue
            z = self.level.zone_at(p.pos)
            if z is not None and z is not getattr(p, "zone", None):
                self.enter_zone(p, z)

    class _AsRoom:
        """ROOM set to a zone for a moment (code that lays things out in 'the room': shops, altars, rewards)."""
        def __init__(self, rect):
            self.rect = rect

        def __enter__(self):
            self.old = ROOM.copy()
            set_room_rect(self.rect)

        def __exit__(self, *a):
            set_room_rect(self.old)

    def populate(self, zone):
        """A special room's things, laid out in the zone (on the first visit)."""
        with Run._AsRoom(zone.rect):
            self._populate(zone.kind, self.room)

    def _populate(self, kind, room):
        c = V(ROOM.center)
        n = len(self.players)
        if kind == "secret":  # found behind a cracked wall: a free chest, coins and a study guide
            room.interactables.append(Chest(self.free_spot(c + V(0, -40), 50), "small"))
            room.pickups.append(self.make_pickup(c + V(0, 40), "xp", C.XP_SHARE["treasure"]))
            for _ in range(6 + 2 * self.floor_idx):
                room.pickups.append(self.make_pickup(c + V(0, 70), "coin", 5))
            self.toast("A secret room!", GOLD)
        elif kind == "treasure":  # items come from levels now: a study guide, half a level for everyone
            room.pickups.append(self.make_pickup(c, "xp", C.XP_SHARE["treasure"]))
            for _ in range(4 + self.floor_idx):
                room.pickups.append(self.make_pickup(c + V(0, 60), "coin", 5))
            self.toast("A study guide: XP for everyone.", (120, 230, 255))
        elif kind == "shop":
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
        elif kind == "shrine":
            room.interactables.append(Shrine(c))
        elif kind == "sacrifice":
            room.interactables.append(Altar(c))
            self.toast("An altar. It wants blood.", (255, 90, 90))
        elif kind == "fountain":
            room.interactables.append(Fountain(c))
        elif kind == "armory":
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

    def spawn_room(self, zone):
        """A combat room's enemies, placed when the floor is made: what its old trickle of waves would have sent
        (F1 1-2 waves, F2-F3 2, from F4 2-3; +1 in a loop), patrolling the room, with the room's reward spread over them."""
        f = self.floor_idx
        waves = random.choice([[1, 2], [2], [2], [2, 3]][min(3, f)]) + (1 if self.loop else 0)
        budget = sum(self.wave_budget() for _ in range(waves))
        pool = self.floor_def["enemies"]
        cm = self.floor_def.get("cost_mult", 1.0)
        coop_cap = 1 + 0.5 * (len(self.players) - 1)
        elite_chance = min(0.8, min(0.5, 0.03 + (self.coef - 1) * 0.06 + self.floor_def.get("elite_bonus", 0.0) +
                                    self.coop()["elite"]) * self.quests.mod("elite"))
        alive_of = {}
        out = []
        lv = self.level
        picks = []
        while budget >= 1 and len(picks) < 60:
            choices = [e for e in pool if C.ENEMIES[e]["cost"] * cm <= budget
                       and alive_of.get(e, 0) < C.ENEMIES[e].get("cap", 99) * coop_cap]
            if not choices:
                break
            eid = random.choices(choices, weights=[C.ENEMIES[e].get("weight", 1.0) for e in choices])[0]
            cost = C.ENEMIES[eid]["cost"] * cm
            elite = None
            if random.random() < elite_chance and budget >= cost * 2.5 and not C.ENEMIES[eid].get("no_elite"):
                elite = random.choice(list(C.ELITES))
                cost *= 2.5
            budget -= cost
            alive_of[eid] = alive_of.get(eid, 0) + 1
            picks.append([eid, elite, cost])
        # the old trickle never had more than alive_cap() up at once; a room holds at most twice that. The enemies left
        # out still pay: the ones there give their XP and gold too, so a room is worth what it always was
        cap = 2 * (4 + f // 2 + self.coop()["cap"])
        cap = max(3, int(cap * self.floor_def.get("room_cap", 1.0)))  # a floor whose enemies fill the screen holds fewer
        pay = 1.0
        if len(picks) > cap:
            total = sum(c for _e, _l, c in picks)
            picks = picks[:cap]
            pay = total / max(1e-6, sum(c for _e, _l, c in picks))
        for eid, elite, cost in picks:
            pos = lv.free_point(zone.rect.inflate(-80, -80), 34)
            e = Enemy(self, eid, pos, elite)
            e.nest, e.mode, e.woken = zone, "patrol", False
            e.spawn_t, e.active = 0, True
            e.cost = cost
            e.pay = pay
            e.gold *= pay
            e.target = V(pos)
            self.enemies.append(e)
            out.append(e)
        self.share_reward(zone, out)
        return out

    def share_reward(self, zone, enemies):
        """The room's reward rides on its enemies: amounts are split over them, a single thing goes to the toughest."""
        if not enemies:
            return
        n = len(self.players)
        r = zone.reward
        shares = []
        if r == "gold":
            shares = [("coin", 5)] * (5 + self.floor_idx * 2)
        elif r == "xp":
            k = len(enemies)
            shares = [("xp", C.XP_SHARE["chest"] / k)] * k
        elif r == "heal":
            shares = [("heart", 1)] * max(1, n // 2)
        elif r == "essence":
            total = random.randint(*C.ESSENCE_ROOM_REWARD)
            k = min(len(enemies), total)
            shares = [("essence", total // k + (1 if i < total % k else 0)) for i in range(k)]
        order = sorted(enemies, key=lambda e: (bool(e.elite), getattr(e, "cost", 0)), reverse=True)
        for i, sh in enumerate(shares):
            order[i % len(order)].drop_share.append(sh)
        if r == "weapon":
            owned = {w.id for p in self.players for w in p.weapons}
            order[0].carry = ("weapon", C.roll_found_weapon(owned))
        elif r in ("key", "blank"):
            order[0].carry = (r, None)

    def drop_carried(self, e):
        """What a room enemy carried, dropped on open floor where it fell."""
        for kind, v in e.drop_share:
            spot = self.free_spot(e.pos + V(random.uniform(-25, 25), random.uniform(-25, 25)), 20)
            self.room.pickups.append(self.make_pickup(spot, kind, v))
        if e.carry is not None:
            kind, ident = e.carry
            spot = self.free_spot(e.pos, 40)
            if kind == "weapon":
                self.room.interactables.append(Pedestal(spot, "weapon", ident))
            else:
                self.room.pickups.append(self.make_pickup(spot, kind))
        e.drop_share, e.carry = [], None

    def zone_cleared(self, zone, where):
        """The last enemy of a room is dead: the room-clear effects (no reward pop: its enemies carried it)."""
        zone.cleared = True
        self.log.room_clear()
        self.stats["rooms"] += 1
        self.sound.play("door", 0.3)
        self.room_clear_perks(where)
        if random.random() < 0.04:  # a locked chest now and then
            self.room.interactables.append(Chest(self.free_spot(where, 50), "small", cost_key=1))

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
        for e in self.fight_enemies():  # this fight's own: the other rooms' patrols filled every type's cap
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
            if self.level is not None and not isinstance(room, ArenaRoom):
                pos = self.level.free_point(ROOM.inflate(-70, -70), 30, self.target_pos(), 280)
            else:
                pos = random_room_point(70, self.target_pos(), 280, room.blockers())
            self.enemies.append(Enemy(self, eid, pos, elite))
            n += 1
        return start_budget - budget

    def start_boss(self, zone):
        """The team is locked in with the zone's boss (a pylon room: the pylon)."""
        self.quest_event("boss_room", sub_time=self.time - self.boss_clock)
        self.boss_room_reached = True
        bid = zone.boss or self.forced_boss
        self.forced_boss = None
        self.last_boss = bid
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
        from . import events as EV
        if EV.powered_off(self):  # (no boss fights in the Blackout)
            return
        z = self.level.zone_at(pos) if self.level is not None else None
        if z is not None and z.gates and self.arena is None:  # the shrine's gate shuts: the dealer's table
            self.enter_arena(z)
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
        alive = self.fight_enemies()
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
        for e in self.fight_enemies():  # the pylon room's enemies, not the other rooms'
            if not e.dead:
                self.damage_enemy(e, e.hp + 99999, quiet=True)
        n = getattr(self, "pylons_done", 0)
        self.pylons_done = n + 1
        from .celestial import CelestialVision
        self.room.interactables.append(CelestialVision(V(ROOM.centerx, ROOM.centery - 70), seq=n))  # she appears
        for p in self.players:
            p.essence += C.ESSENCE_PYLON
        self.clear_room()

    def boss_active(self):
        return any(e.boss and not e.dead for e in self.enemies)

    def fight_enemies(self):
        """The living enemies of the fight going on: on a floor map, everything but the other rooms' own (a room
        enemy has a nest; what a fight spawns has none, or the arena's)."""
        fight = self.arena
        return [e for e in self.enemies if not e.dead and (getattr(e, "nest", None) is None or e.nest is fight)]

    def clear_room(self):
        room = self.room
        room.cleared = True
        self.log.room_clear()
        if room.kind == "final":
            return
        self.stats["rooms"] += 1
        self.sound.play("door")
        c = self.free_spot(V(ROOM.center))  # rewards never land inside a wall
        self.room_clear_perks(c)
        n = len(self.players)
        self.arena_cleared(room, c, n)

    def room_clear_perks(self, c):
        """Every cleared room: essence, Battle Standard, Mercy, Essence Heart, Interest, Lunchbox (hearts at c)."""
        room = self.room
        for p in self.players:
            p.essence += C.ESSENCE_ROOM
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

    def arena_cleared(self, room, c, n):
        """A locked fight is won: the dealer's free shop, a boss / pylon, the challenge room."""
        if self.dealer_fight:
            self.dealer_fight = False
            for i in range(n):
                room.interactables.append(Pedestal(c + V((i - (n - 1) / 2) * 110, -60), "item", "deck", group="deal"))
            for it in room.interactables:
                if isinstance(it, Pedestal) and it.group != "deal":
                    it.price = 0
            self.toast("Everything is free now.", GOLD)
            self.leave_arena()
            return
        if room.kind in ("boss", "pylon"):
            zone = self.arena
            self.leave_arena()
            self.boss_beaten(zone, c)
            return
        if room.kind == "challenge":  # a big chunk of XP and coins (items come from levels now)
            room.pickups.append(self.make_pickup(c, "xp", C.XP_SHARE["challenge"]))
            for _ in range(6 + self.floor_idx * 2):
                room.pickups.append(self.make_pickup(c + V(0, 90), "coin", 5))
            self.toast("Challenge complete! XP for everyone.", GOLD)
            self.leave_arena()
            return

    def boss_beaten(self, zone, c):
        """A boss (or a Void pylon) is beaten: a Boss Key for the team, XP, essence, hearts; boss items from the
        floor's 3rd and 4th boss (the 4th is optional: it pays an extra one)."""
        n = len(self.players)
        if zone is not None:
            zone.beaten = zone.cleared = True
        self.bosses_beaten += 1
        self.boss_keys += 1
        self.boss_clock = self.time  # Speedrunner: the next boss room is timed from here
        self.boss_room_reached = False
        self.stats["bosses"] += 1
        self.give_level_share(C.XP_SHARE["boss"])
        for p in self.players:
            p.essence += C.ESSENCE_BOSS[0] + C.ESSENCE_BOSS[1] * self.floor_idx
        pylon_room = getattr(self, "last_boss", "") == "pylon"
        if self.bosses_beaten in (3, 4):  # a boss item nobody holds yet comes first
            pool = [b for b in C.ITEM_POOLS["boss"] if not any(b in q.items for q in self.players)]
            pool = pool or list(C.ITEM_POOLS["boss"])
            random.shuffle(pool)
            if getattr(self, "last_boss", "") == "celestial":
                pool = ["blossom"]
            for i in range(n):  # pylon room: rewards to the side, the pylon owns the middle
                x = (i - (n - 1) / 2) * 100 + (-340 if pylon_room else -60)
                spot = self.free_spot(c + V(x, 60 if pylon_room else -90), 40)
                self.room.interactables.append(Pedestal(spot, "item", pool[i % len(pool)], group="boss"))
        for _ in range(n):
            self.room.pickups.append(self.make_pickup(self.free_spot(c + V(0, 140 if pylon_room else 20), 20), "heart"))
        k = min(3, self.boss_keys)
        self.banner(f"BOSS KEY {k}/3", "the exit is open" if self.boss_keys >= 3 else
                    ("the pylon is awake" if pylon_room else "boss defeated"))
        self.toast("The pylon is awake." if pylon_room else "Boss defeated!", GOLD)
        self.sound.play("item")

    # ------------------------------------------------------------- gates and the exit
    def gate_spot(self, zone, out=120):
        """In front of a zone's gate, `out` px outside the zone."""
        from .tilemap import TILE
        g = V(sum(x for x, _ in zone.gates) / len(zone.gates) * TILE + TILE / 2,
              sum(y for _, y in zone.gates) / len(zone.gates) * TILE + TILE / 2)
        d = g - zone.center
        if abs(d.x) / max(1, zone.rect.w) > abs(d.y) / max(1, zone.rect.h):
            nrm = V(1 if d.x > 0 else -1, 0)
        else:
            nrm = V(0, 1 if d.y > 0 else -1)
        return g + nrm * out

    def gate_toast(self, p, msg, color=(255, 200, 120)):
        if not p.toasts or p.toasts[-1][0] != msg:
            self.toast(msg, color, p)

    def update_gates(self, dt):
        """The treasure room's gate opens with a small key, the exit's with 3 Boss Keys. (Boss, pylon and challenge
        gates stand open; their altar shuts them.)"""
        lv = self.level
        if lv is None or isinstance(self.room, ArenaRoom) or self.arena is not None:
            return
        everyone = [p for p in self.players if not p.dead and not p.downed]
        if not everyone:
            return
        for z in lv.zones:
            if not z.gates:
                continue
            if z.kind == "treasure":
                if z.key_gate and not z.gate_open:
                    for p in everyone:
                        if p.pos.distance_to(self.gate_spot(z, 40)) < 110:
                            if p.keys > 0:
                                p.keys -= 1
                                lv.set_gate(z, True)
                                self.toast(f"{p.name} unlocked the door", (230, 230, 240))
                                self.sound.play("pickup", pos=p.pos)
                            else:
                                self.gate_toast(p, "Locked - needs a key", (255, 150, 150))
                continue
            if z.kind == "exit":
                if self.boss_keys >= 3 and not z.gate_open:
                    lv.set_gate(z, True)
                    self.toast("The exit is open!", GOLD)
                    self.sound.play("door")
                elif not z.gate_open:
                    for p in everyone:
                        if p.pos.distance_to(self.gate_spot(z, 40)) < 160:
                            self.gate_toast(p, f"The exit needs 3 Boss Keys ({self.boss_keys}/3)")
                continue

    def activate_altar(self, altar, player):
        """A fight room's altar pressed: with every living player near it, the gate shuts and the fight starts."""
        lv = self.level
        zone = lv.zone_at(altar.pos) if lv is not None else None
        if zone is None or self.arena is not None or zone.cleared:
            return
        if self.multiplayer and any(q.downed for q in self.players):
            self.gate_toast(player, "Revive your teammates first!", (255, 150, 150))
            return
        everyone = [p for p in self.players if not p.dead and not p.downed]
        near = [p for p in everyone if p.pos.distance_to(altar.pos) < altar.NEAR]
        if len(near) < len(everyone):
            for p in self.players:
                self.gate_toast(p, f"Everyone has to be at the altar ({len(near)}/{len(everyone)})")
            return
        altar.alive = False
        self.sound.play("door")
        self.enter_arena(zone)

    def update_exit(self):
        """Everyone standing on the exit's stairs: down to the next floor."""
        lv = self.level
        if lv is None or isinstance(self.room, ArenaRoom) or self.arena is not None or self.boss_keys < 3:
            return
        from .tilemap import STAIRS
        everyone = [p for p in self.players if not p.dead and not p.downed]
        on = [p for p in everyone if lv.kind_at(p.pos) == STAIRS]
        if not on:
            return
        if len(on) < len(everyone):
            for p in on:
                self.gate_toast(p, f"Everyone on the stairs to go down ({len(on)}/{len(everyone)})")
            return
        self.next_floor()

    def flow_dir(self, pos, radius=20):
        """Around-the-walls direction toward the nearest player: a flow field round the players (rebuilt ~3x a
        second) that keeps a body off one-tile squeezes, steered to the farthest path point in a straight line."""
        if self.level is None or isinstance(self.room, ArenaRoom):
            return None
        if self._flow is None or self.time - getattr(self, "_flow_at", -9.0) > 0.3:
            ps = [p.pos for p in self.alive_players()]
            if not ps:
                return None
            box = pygame.Rect(int(ps[0].x), int(ps[0].y), 1, 1)
            for q in ps[1:]:
                box.union_ip(pygame.Rect(int(q.x), int(q.y), 1, 1))
            self._flow = self.level.flow(ps, box.inflate(2 * AWAKE, 2 * AWAKE), fat=True)
            self._flow_at = self.time
        return self._flow.steer(pos, radius)

    def free_spot(self, near, clear=60):
        """`near`, or the closest point to it that is clear of walls, pits and the edge."""
        if self.level is None or isinstance(self.room, ArenaRoom):
            obs = self.room.blockers()

            def ok(p):
                return ROOM.inflate(-120, -120).collidepoint(p) and \
                    not any(o.inflate(clear * 2, clear * 2).collidepoint(p) for o in obs)
            if not any(o.inflate(clear * 2, clear * 2).collidepoint(near) for o in obs):
                return V(near)
        else:
            lv = self.level
            area = ROOM.inflate(-2 * min(clear, 60), -2 * min(clear, 60))

            def ok(p):
                return area.collidepoint(p) and lv.spot_free(p, clear)
            if ok(near):
                return V(near)
        for rad in range(40, 420, 30):
            for k in range(16):
                p = V(near) + V(rad, 0).rotate(k * 22.5)
                if ok(p):
                    return p
        return V(near)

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
        c = V(self.area_rect(pos).center)
        d = c - pos
        spot = pos + (d.normalize() * 80 if d.length() > 1 else V(0, 80))
        spot.x = max(ROOM.left + 90, min(ROOM.right - 90, spot.x))
        spot.y = max(ROOM.top + 90, min(ROOM.bottom - 90, spot.y))
        return self.free_spot(spot, 30)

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

    PICKUP_FX = {"coin": (255, 215, 90), "heart": (255, 80, 100), "orb": (120, 255, 150), "key": (255, 230, 140),
                 "blank": (200, 220, 255), "ammo": (255, 200, 120), "essence": (200, 140, 255),
                 "xp": (120, 230, 255)}

    def collect(self, pk, p):
        got = self._collect(pk, p)
        col = self.PICKUP_FX.get(pk.kind)
        if got and col is not None:  # a little sparkle where it was picked up (a coin: just a glint)
            coin = pk.kind == "coin"
            self.fx.burst(pk.pos, col, 3 if coin else 8, 90 if coin else 150, 0.3, 2 if coin else 3)
        return got

    def _collect(self, pk, p):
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
        return xp * getattr(e, "pay", 1.0) / self.coop()["count"]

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
                self.fx.flash(p.pos, 150, (120, 230, 255), 0.35)
                self.fx.ring(p.pos, 90, (120, 230, 255), 0.5)
                self.fx.ring(p.pos, 150, (200, 245, 255), 0.7)
                self.fx.burst(p.pos, (150, 235, 255), 22, 300, 0.7, 4)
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
            if self.level is not None and isinstance(room, Level) and self.arena is None:
                # on the map: once nothing near is after you (patrols in other rooms don't count)
                if any(not e.dead and e.mode == "alert" and e.pos.distance_to(p.pos) < 1000 for e in self.enemies):
                    continue
            elif not room.cleared or (room is self.room and any(not e.dead for e in self.enemies)):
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

    # ------------------------------------------------------------- crates and cracked walls
    def damage_tile(self, tx, ty, dmg):
        """A player's shot or blast hits a crate or a cracked wall: it breaks once its HP is gone (a crate may drop a
        coin or a heart; a cracked wall opens a secret passage). True when the tile broke."""
        from .tilemap import BREAKABLE_HP, CRATE, CRACK, FLOOR, TILE
        lv = self.level
        if lv is None:
            return False
        k = lv.get(tx, ty)
        if k not in BREAKABLE_HP:
            return False
        i = ty * lv.w + tx
        hp = lv.tile_hp.get(i, BREAKABLE_HP[k]) - max(1.0, dmg)
        c = V(tx * TILE + TILE / 2, ty * TILE + TILE / 2)
        if hp > 0:
            lv.tile_hp[i] = hp
            self.fx.burst(c, (170, 130, 80) if k == CRATE else (150, 140, 160), 3, 90, 0.25, 3)
            return False
        lv.tile_hp.pop(i, None)
        lv.set(tx, ty, FLOOR)
        lv.changes.append([i, FLOOR])
        self._flow = None
        self.fx.burst(c, (190, 140, 80) if k == CRATE else (160, 150, 170), 16, 260, 0.5, 5)
        self.sound.play("explode" if k == CRACK else "hit", 0.05, c)
        if k == CRATE:
            if random.random() < 0.30:
                self.room.pickups.append(self.make_pickup(c, "coin", max(1, int(round(1 + 0.5 * self.floor_idx)))))
            elif random.random() < 0.04:
                self.room.pickups.append(self.make_pickup(c, "heart"))
        elif not getattr(self, "_secret_found", None) == (self.loop, self.floor_idx):
            self._secret_found = (self.loop, self.floor_idx)
            self.toast("A secret passage!", GOLD)
        return True

    def blast_tiles(self, pos, radius, dmg):
        """An explosion breaks the crates and cracked walls it reaches."""
        from .tilemap import BREAKABLE_HP, TILE
        lv = self.level
        if lv is None or not isinstance(self.room, Level):
            return
        r = int(radius)
        for ty in range(max(0, (int(pos[1]) - r) // TILE), min(lv.h, (int(pos[1]) + r) // TILE + 1)):
            for tx in range(max(0, (int(pos[0]) - r) // TILE), min(lv.w, (int(pos[0]) + r) // TILE + 1)):
                if lv.get(tx, ty) in BREAKABLE_HP and                         V(tx * TILE + TILE / 2, ty * TILE + TILE / 2).distance_to(pos) < radius + TILE / 2:
                    self.damage_tile(tx, ty, dmg)

    def explode(self, pos, radius, dmg, side, color, crit=False, burn=0, src=None):
        if side == "player" and isinstance(src, Player):
            if src.has_syn("chemistry"):
                radius *= 1.4
            if src.has_syn("wildfire"):
                burn = max(burn, 10)
        self.fx.flash(pos, radius * 1.3, color, 0.2)
        self.fx.ring(pos, radius, color, 0.35)
        self.fx.burst(pos, color, 18, radius * 3, 0.4, 5)
        self.fx.burst(pos, (255, 230, 170), 8, radius * 4.5, 0.3, 3)  # white-hot sparks
        self.fx.smoke(pos, 3 + int(radius // 40), radius * 0.38, (64, 58, 60), 1.0, radius * 0.45)
        self.fx.add_shake(min(10, radius / 20), player=side == "player")
        self.sound.play("explode", 0.06, pos)
        if side == "player":
            self.blast_tiles(pos, radius, dmg)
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
        if getattr(e, "mode", "alert") == "patrol":  # shot from out of sight: it (and its room) come for you
            e.alert(self)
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
        if e.boss and e.key != "boss:celestial" and e.weak_t <= 0:  # guarded: every hit, burn tick and blast
            dmg *= GUARD_MULT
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
        if e.weak_t > 0:
            rate *= WEAK_CAP_MULT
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
        """Healing from hitting things (Juice Box, Sheriff Badge, Gilded attack): capped per second so fast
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
        kl = self.__dict__.setdefault("kill_log", [])  # every kill's look, for the results screen's ball pit
        if len(kl) < 3000:
            kl.append(("B:" if e.boss else "") + str(e.sprite))
        self.stats["kills"] += 1
        self.emit("kill", killer, key=e.key, elite=bool(e.elite))
        self.quest_event("kill", elite=bool(e.elite))
        if not e.boss:
            self.give_xp(self.kill_xp(e))
        from .enemies import _XDRAW
        if getattr(e, "sprite", None) and getattr(e, "ai", None) not in _XDRAW and e.spawn_t <= 0:
            away = math.atan2(e.pos.y - p.pos.y, e.pos.x - p.pos.x) if p is not None else random.uniform(0, math.tau)
            self.fx.corpse(e.pos, e.sprite, e.height, getattr(e, "facing", 1) < 0, away, bool(e.boss))
        self.fx.flash(e.pos, 60 + e.radius * 1.4, (255, 120, 120), 0.16)
        self.fx.burst(e.pos, (255, 255, 255), 10, 200)
        self.fx.burst(e.pos, (230, 60, 80), 14, 260, 0.6, 5)
        self.fx.ring(e.pos, 34 + e.radius, (255, 140, 150), 0.25)
        self.fx.smoke(e.pos, 3, 18 + e.radius * 0.4, (60, 52, 58), 0.8, e.radius * 0.6)
        self.sound.play("kill", 0.04, e.pos)
        if e.boss:
            self.fx.add_shake(16)
            self.fx.flash(e.pos, 340, GOLD, 0.5)
            self.fx.ring(e.pos, 420, GOLD, 0.7)
            self.fx.burst(e.pos, GOLD, 60, 500, 1.0, 6)
            self.fx.smoke(e.pos, 12, 50, (70, 60, 50), 1.8, 120)
            self.clear_enemy_bullets(e.pos, 3000)
            self.beams = []
            alive = [b for b in self.enemies if b.boss and not b.dead]
            for b in alive:
                b.rage = 1.6
            if not alive:
                for m in self.fight_enemies():  # the fight's adds die with it; other rooms' enemies are left alone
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
            from . import events as EV
            gold_v = e.gold * (1 + 0.5 * self.floor_idx) * EV.gold_mult(self)  # (Gold Rush: double)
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
            if e.elite and roll(C.ESSENCE_ELITE, luck):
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
        home = getattr(e, "nest", None)
        if home is not None:
            self.drop_carried(e)
            if home.kind == "combat" and not home.cleared and                     not any(o.nest is home and not o.dead for o in self.enemies):
                self.zone_cleared(home, V(e.pos))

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
            p.update(dt, self, inputs.get(p.pid, EMPTY_INPUT))
        self.update_zones()
        from . import events as EV
        EV.update(self, dt)  # global events: a timed one going off, a Blackout / Braas Infection playing out
        self._reveal_t = getattr(self, "_reveal_t", 0.0) - dt
        if self._reveal_t <= 0 and self.level is not None and self.players and not isinstance(self.room, ArenaRoom):
            # the team's map: one teammate's view a tick, round the team (the local view is the draw's own)
            self._reveal_t = 0.08
            self._reveal_i = (getattr(self, "_reveal_i", 0) + 1) % len(self.players)
            q = self.players[self._reveal_i]
            if not q.dead:
                self.level.look(q.pos, rays=90)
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
            pressed = inputs.get(p.pid, EMPTY_INPUT).get("pressed", ())
            if "interact" in pressed:
                it = self.nearest_interactable(p)
                from . import events as EV
                if it is not None and EV.powered_off(self) and type(it).__name__ in EV.POWERLESS:
                    self.gate_toast(p, "The power is out.", (220, 120, 140))
                elif it is not None:
                    it.interact(self, p)
            for it in self.room.interactables:
                if isinstance(it, BoonOrb) and it.alive and p.pid not in it.claimed and \
                        it.pos.distance_to(p.pos) < it.radius + p.radius:
                    it.interact(self, p)
        room = self.room
        for it in room.interactables:
            if it.alive:
                runlog.SOURCE = it  # a room object that attacks (the Scrapmaw) is named in the run log
                it.update(dt, self)
        runlog.SOURCE = None
        room.interactables = [i for i in room.interactables if i.alive]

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
            alive = self.fight_enemies()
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
        eyes = [p.pos for p in self.players if not p.dead]
        awake2 = AWAKE * AWAKE
        arena = self.arena
        for e in self.enemies:
            if not e.dead:
                if e.nest is None and arena is None and self.level is not None and not e.boss:
                    # something summoned out on the map (a summoner's minions) belongs where it appeared
                    e.nest = self.level.zone_at(e.pos)
                    e.woken = True
                if e.nest is not None:  # a room enemy: asleep far from everyone, frozen outside a locked fight
                    if arena is not None and not ROOM.collidepoint(e.pos):
                        continue
                    if not any(e.pos.distance_squared_to(q) < awake2 for q in eyes):
                        if e.mode == "return" and self.level is not None:  # nobody can see it: it is home
                            e.pos = self.level.free_point(e.nest.rect.inflate(-60, -60), 30)
                            e.mode, e.vel, e.stuck_t = "patrol", V(), 0.0
                            e.target = V(e.pos)
                        continue
                    if not e.woken:
                        e.wake(self)
                runlog.SOURCE = e
                e.update(dt, self)
        far2 = (AWAKE * 1.4) ** 2
        for b in self.bullets:
            if b.alive:
                if self.level is not None and not any(b.pos.distance_squared_to(q) < far2 for q in eyes):
                    b.alive = False  # flew off far from everyone
                    continue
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

        self.update_gates(dt)
        self.update_exit()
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
                    if p.bubble_t > 0 and b.kind != "house" and b.pos.distance_to(p.pos - V(0, 20)) < 62:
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
                        if b.kind == "house":  # a whole house: it hits you and keeps going (your hit time saves you)
                            continue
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
