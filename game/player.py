"""Player character, guns, specials, actives, dash, damage, downed state and revives."""
import math
import random
import pygame
from .settings import ROOM
from .util import V, vec_from_angle, angle_to, keep_in_room, circle_rect_resolve, point_seg_dist, draw_text
from .entities import Bullet, Hazard, Beam, Turret, Decoy, MedStation
from . import content as C
from . import runlog
from . import abilities as AB
from types import SimpleNamespace

_SWING = SimpleNamespace(chain=0)  # stands in for a bullet so on-hit effects that need one (Dealer's Deck, Wild Rounds) roll on swings

BASE_STATS = dict(max_hp=100, dmg=1.0, firerate=1.0, speed=1.0, crit=0.05, critdmg=1.0, luck=0, armor=0.0,
                  regen=0.0, dash=1, pierce=0, bounce=0, proj=0, homing=0.0, mag=1.0, shield=0,
                  shot_speed=1.0, range=1.0, gold=1.0, block=0.0)

PLAYER_COLORS = [(255, 220, 90), (90, 200, 255), (255, 110, 140), (130, 240, 120), (200, 140, 255),
                 (255, 160, 70), (90, 240, 220), (240, 240, 240)]
REVIVE_TIME = 2.5



def stack_value(n):
    """What n copies of an item are worth: 1 -> 1, 2 -> 1.5, 3 -> 1.75, 4 -> 1.88 (never more than 2)."""
    return 2 * (1 - 0.5 ** max(0, n))


# 3. hard caps: no build goes past these (the pause screen shows "max")
STAT_CAPS = dict(dmg=1.9, firerate=1.6, crit=0.4, critdmg=1.6, speed=1.45, block=0.2, regen=1.5, shield=50, proj=2,
                 pierce=3, bounce=3, luck=2, dash=3, homing=1.0, max_hp=300)
ARMOR_CAP = 0.35
SCRAP_MAX = 5  # Scrap Steel pieces that count (+40% melee damage)
DASH_STRIKE_REFUND = 0.5  # most dash charge one dash can win back by cutting enemies (Maikel)
DAMAGE_CAP = 2.1  # damage_mult() with gold-based bonuses on top
EXTRA_SHOT = 0.6  # each extra projectile (Photocopier, D20, ...) hits for 60% of a normal shot

class Weapon:
    def __init__(self, wid, starter=False):
        self.id = wid
        self.d = C.WEAPONS[wid]
        self.starter = starter
        self.mag_left = self.d["mag"]
        self.ammo = None if (starter or self.d["ammo"] is None) else self.d["ammo"]
        self.cool = 0.0
        self.reload_t = 0.0

    @property
    def name(self):
        return self.d["name"]

    def mag_size(self, p):
        return max(1, round(self.d["mag"] * p.stats["mag"]))

    def max_ammo(self, p):
        if self.d["ammo"] is None:
            return None
        return int(self.d["ammo"] * (1.5 if p.items.get("backpack") else 1.0))

    def empty(self):
        return self.mag_left <= 0 and self.ammo is not None and self.ammo <= 0

    def update(self, dt, p):
        self.cool -= dt
        if self.reload_t > 0:
            self.reload_t -= dt
            if self.reload_t <= 0:
                need = self.mag_size(p) - self.mag_left
                if self.ammo is not None:
                    need = min(need, self.ammo)
                    self.ammo -= need
                self.mag_left += need

    def start_reload(self, p, run):
        if self.d.get("melee") or self.reload_t > 0 or self.mag_left >= self.mag_size(p):
            return
        if self.ammo is not None and self.ammo <= 0:
            return
        self.reload_t = self.d["reload"]
        run.sound.play("reload", pos=p.pos)

    def try_fire(self, p, run, ang):
        if self.cool > 0 or self.reload_t > 0:
            return False
        if self.mag_left <= 0:
            self.start_reload(p, run)
            return False
        d = self.d
        heal = d.get("heal")
        rate = p.stats["firerate"] * (2.0 if p.overclock_t > 0 else 1.0) * (1 + 0.07 * p.caffeine_stacks) * \
            (1.5 if getattr(p, "espresso_t", 0) > 0 else 1.0) * p.metronome_mult() * \
            (1.15 if getattr(p, "standard_t", 0) > 0 else 1.0)
        if heal:
            rate *= 1 + AB.val(p, "heal_rapid") / 100  # Rapid Doses
        elif d.get("melee"):
            rate *= 1 + AB.val(p, "blade_flurry") / 100  # Flurry
        self.cool = d["delay"] / rate
        if d.get("melee"):  # a swing, not a bullet: never touches the magazine
            p.swing(run, ang, d)
            return True
        if not p.free_ammo_t > 0:
            self.mag_left -= 1
        pellets = d["pellets"]
        extra = 0 if heal else p.stats["proj"]
        shots = []
        if heal:
            shots.append(ang)
        elif d.get("ring"):
            n = pellets + extra * 2
            for i in range(n):
                shots.append(ang + math.tau * i / n)
        else:
            for i in range(pellets):
                shots.append(ang + math.radians(random.uniform(-d["spread"], d["spread"]) / 2))
            for i in range(extra):
                side = 1 if i % 2 == 0 else -1
                shots.append(ang + side * math.radians(9 * (i // 2 + 1)) + math.radians(
                    random.uniform(-d["spread"], d["spread"]) / 2))
        muzzle = p.pos + vec_from_angle(ang, 26) + V(0, -10)
        base = len(shots) - (extra * 2 if d.get("ring") else extra)  # the gun's own shots come first
        spins = {}
        if d.get("curve"):  # Curveball: two shots swing out and curve back in to meet right at the cursor
            dist = max(120.0, min(700.0, p.pos.distance_to(getattr(p, "aim_pos", p.pos + V(300, 0)))))
            phi = d["curve"]
            w = 2 * d["speed"] * p.stats["shot_speed"] * math.sin(phi) / dist  # turn rate that closes the arc there
            shots[0], shots[1] = ang - phi, ang + phi
            spins = {0: w, 1: -w}
        for i, a in enumerate(shots):
            b = p.make_heal_shot(muzzle, a, d) if heal else p.make_bullet(run, muzzle, a, d, extra=i >= base)
            if i in spins:
                b.spin = spins[i]
            run.bullets.append(b)
        heavy = d["dmg"] >= 50
        run.sound.play("shoot_heavy" if heavy else "shoot", 0.05, p.pos)
        if heavy:
            run.fx.add_shake(4, player=True)
        if self.mag_left <= 0:
            self.start_reload(p, run)
        return True


class Player:
    ride_t = 0.0  # Glup's Nuke Ride: > 0 while he rides it (a safety stop counts down; 0 = on foot)
    def __init__(self, run, char, upgrades, pid=0, name="Player"):
        self.run = run
        self.pid = pid
        self.name = name
        self.color = PLAYER_COLORS[pid % len(PLAYER_COLORS)]
        self.char = char
        self.sprite = char["sprite"]
        self.pos = V(ROOM.center)
        self.vel = V()
        self.radius = 17
        self.height = 70
        self.items = {}
        self.item_order = []
        self.active = None
        self.active_cd = 0.0
        self.boons = {}  # id -> [value, level, rarity_index]
        self.slots = {"attack": None, "dash": None, "special": None}
        self.weapons = [Weapon(w, starter=True) for w in (char["weapons"] if "weapons" in char else [char["weapon"]])]
        self.cur = 0
        m = upgrades
        self.meta = m
        self.gold = 15 + 10 * m.get("wallet", 0)
        self.keys = 1
        self.essence = 0
        self.defiance = m.get("defiance", 0) // 2
        self.stats = dict(BASE_STATS)
        self.recalc()  # sets blanks_per_floor
        self.blanks = self.blanks_per_floor
        self.hp = self.max_hp
        self.shield_hp = self.stats["shield"]
        self.barrier = 0.0
        self.inv = 0.0
        self.dash_t = 0.0
        self.dash_dir = V(1, 0)
        self.dash_charges = float(self.stats["dash"])
        self.dash_trail = 0.0
        self.special = char["special"]
        self.special_cd = 0.0
        self.overclock_t = 0.0
        self.espresso_t = 0.0  # Double Espresso: faster shots and feet
        self.standard_t = 0.0  # Battle Standard: +15% fire rate after a room is cleared
        self.synergies = []
        self.sick_t = 0.0
        self.bubble_t = 0.0
        self.bubble_eaten = 0  # bullets the bubble has eaten (Pop! reads it)
        self.bubble_coins = 0  # coins Lucky Foam has dropped this cast (at most 5)
        self.armor_t = 0.0  # Paperwork Armor: damage taken is cut while this runs
        self.blink_echo_t = 0.0  # Echo Blink: a free second blink is allowed while this runs
        self.free_ammo_t = 0.0
        self.still_t = 0.0
        self.caffeine_stacks = 0
        self.caffeine_t = 0.0
        self.bandaid_t = 0.0
        self.since_hit = 99.0
        self.chill_t = 0.0
        self.facing = 1
        self.aim = 0.0
        self.flash = 0.0
        self.dead = False
        self.downed = False
        self.revive_t = 0.0
        self.walk_t = 0.0
        self.kills = 0
        self.hits_taken = 0
        self.abil = {}  # ability cards held: card id -> rank 1..3 (game/abilities.py)
        self.abil_dry = 0  # level-ups in a row without an ability card (the pity counter)
        self.first_level_done = False  # the first level-up of a run offers 3 blessings from 3 gods
        self.boon_choice = None  # an open picker: god upgrades (kind absent), a level-up item (kind="level") or a quest picker (kind="quests"/"quest_reward")
        self.level, self.xp, self.level_bank = 1, 0.0, 0  # level_bank: level-ups still to pick an item for
        self.quest_bank = 0  # Greater-quest upgrade picks still to open
        self.toasts = []
        self.room = None  # co-op: the room this player walked into alone (None: the group's room)
        self.item_toast = None
        self.screen_flash = None
        self.god = False
        self.hit_shield = 0  # The Celestial's shields: each one absorbs a whole hit
        self.dash_hit = set()  # enemies already cut by this dash (Maikel)
        self.dash_refund = 0.0  # dash charge this dash has won back so far
        self.scrap = 0  # Scrap Steel: each one is +8% melee damage (melee_mult)

    # ------------------------------------------------------------------ stats
    def recalc(self):
        s = dict(BASE_STATS)
        self.blanks_per_floor = 2 + self.meta.get("blanks", 0) // 2 + (1 if self.items.get("qmedal") else 0)
        for k, v in self.char.get("stats", {}).items():
            s[k] += v
        m = self.meta
        s["max_hp"] += 5 * m.get("vitality", 0)
        s["dmg"] += 0.03 * m.get("might", 0)
        s["dash"] += m.get("swift", 0) // 2
        # stacking copies of an item has diminishing returns: 1, +0.75, +0.56, ... never more than 4 copies' worth
        self.stacks = {iid: stack_value(n) for iid, n in self.items.items()}
        for iid, n in self.stacks.items():
            for k, v in C.ITEMS[iid].get("stats", {}).items():
                s[k] += v * n
        self.synergies = [sd["id"] for sd in C.synergies_for(self.items)]  # pairs of items that work together
        for sid in self.synergies:
            for k, v in C.SYN_BY_ID[sid].get("stats", {}).items():
                s[k] += v
        b = self.boon
        s["dmg"] += b("inf_fury") / 100 + b("bw_attack") / 100
        s["max_hp"] += b("fr_ward")
        s["regen"] += b("gr_regen")
        s["crit"] += b("md_jackpot") / 100
        s["armor"] += b("bw_plate") / 100
        s["shield"] += b("bw_fortify")
        if "ch_cards" in self.boons:  # the projectile comes once, however often it is picked
            s["proj"] += 1
            s["firerate"] += b("ch_cards") / 100
        if "ch_luck" in self.boons:
            s["luck"] += 1
            s["gold"] += b("ch_luck") / 100
        s["firerate"] += b("ch_mayhem") / 100
        if "ch_theory" in self.boons:  # the bounce comes once, however often it is picked
            s["bounce"] += 1
            s["shot_speed"] += b("ch_theory") / 100
        if self.slots.get("attack") == "bw_attack":
            s["pierce"] += 1
        qs = getattr(self.run, "quests", None)
        if qs is not None:
            s["max_hp"] *= qs.mod("max_hp")
        s["armor"] = min(ARMOR_CAP, s["armor"])  # was 0.75, then 0.5
        for k, cap in STAT_CAPS.items():
            s[k] = min(cap, s[k])
        for k in ("dash", "pierce", "bounce", "proj", "luck"):  # whole numbers
            s[k] = int(s[k] + 1e-6)
        old_max = getattr(self, "max_hp", s["max_hp"])
        self.stats = s
        self.max_hp = int(s["max_hp"])
        if hasattr(self, "hp") and self.max_hp > old_max:
            self.hp += self.max_hp - old_max
        if hasattr(self, "hp"):
            self.hp = min(self.hp, self.max_hp)

    def boon(self, bid):
        b = self.boons.get(bid)
        return b[0] if b else 0

    def has_syn(self, sid):
        return sid in getattr(self, "synergies", ())

    def metronome_mult(self):
        """Metronome: up to +15% fire rate (+25% with In Rhythm) after 3 s of firing without a break."""
        if not self.items.get("metronome"):
            return 1.0
        top = 0.25 if self.has_syn("in_rhythm") else 0.15
        return 1 + top * min(1.0, getattr(self, "fire_hold", 0.0) / 3.0)

    def damage_mult(self):
        m = self.stats["dmg"]
        if self.items.get("goldtooth"):
            m += min(0.4 if self.has_syn("interest") else 0.25, self.gold / 2000)
        if self.slots.get("attack") == "md_attack":
            m += min(0.15, self.gold / 4000)
        return min(DAMAGE_CAP, m)

    def speed(self):
        sp = 290 * self.stats["speed"]
        if self.chill_t > 0:
            sp *= 0.65
        if self.sick_t > 0:
            sp *= 1.5
        if self.overclock_t > 0:
            sp *= 1 + AB.val(self, "oc_rush") / 100
        if getattr(self, "espresso_t", 0) > 0:
            sp *= 1.25
        return sp

    @property
    def weapon(self):
        return self.weapons[min(self.cur, len(self.weapons) - 1)]

    def max_weapons(self):
        return 3 + (1 if self.items.get("backpack") else 0)

    @property
    def alive(self):
        return not self.dead and not self.downed

    # --------------------------------------------------------------- bullets
    def melee_mult(self):
        """Scrap Steel: +8% melee damage per piece."""
        return 1 + 0.08 * min(SCRAP_MAX, self.scrap)

    def reach_mult(self):
        """Range items lengthen the blade's reach (up to +60%)."""
        return min(1.6, self.stats["shot_speed"])

    def melee_only(self):
        """True for a character who carries nothing but blades (Maikel): no guns, so dash strikes and Scrap Steel."""
        return bool(self.weapons) and all(C.WEAPONS[w.id].get("melee") for w in self.weapons)

    def travel(self, run, direction, dist):
        """Move up to `dist` px along `direction`, stopping before walls, obstacles, pits, solid interactables and the room edge (used by
        the homing lunge and Blink Strike). Returns the start and end points of the move."""
        start = V(self.pos)
        r = int(dist + self.radius + 60)
        box = pygame.Rect(int(self.pos.x) - r, int(self.pos.y) - r, 2 * r, 2 * r)
        solids = run.solids(box) if hasattr(run, "solids") else run.room.obstacles + getattr(run.room, "pits", [])
        walked = 0.0
        while walked < dist:
            nxt = V(self.pos) + direction * min(8.0, dist - walked)
            hit = keep_in_room(nxt, self.radius)
            if not hit:
                probe = V(nxt)
                hit = (any(circle_rect_resolve(probe, self.radius, o) is not None for o in solids) or
                       any(it.solid and it.alive and nxt.distance_to(it.pos) < self.radius + it.radius
                           for it in run.room.interactables))
            if hit:
                break
            self.pos = nxt
            walked += 8.0
        return start, V(self.pos)

    def dash_strike(self, run):
        """Dashing through an enemy cuts it for 60% of a swing (once per enemy per dash) and gives back 0.25 dash (at most 0.5 per dash)."""
        d = self.weapon.d
        base = 0.6 * d["dmg"] * self.damage_mult() * self.melee_mult() * (1 + 0.1 * self.stats["pierce"])
        for e in run.enemies:
            if (not e.active or e.dead or getattr(e, "invuln", False) or e.state == "air" or e.alpha < 90
                    or id(e) in self.dash_hit):
                continue
            if e.pos.distance_to(self.pos) < e.radius + self.radius:
                self.dash_hit.add(id(e))
                run.damage_enemy(e, base, color=d["color"], proc=min(1.0, d["delay"] / 0.25), src=self)
                gain = min(0.25, DASH_STRIKE_REFUND - self.dash_refund)
                if gain > 0:
                    self.dash_refund += gain
                    self.dash_charges = min(self.stats["dash"], self.dash_charges + gain)
                run.fx.ring(e.pos, 36, d["color"], 0.2)

    def swing(self, run, ang, d):
        """A melee swing at angle `ang`: hits every enemy in the arc once and bats enemy bullets back. Item effects
        work as they do for bullets. Returns how many enemies it hit."""
        s = self.stats
        reach = d["reach"] * self.reach_mult() * (1 + AB.val(self, "blade_edge") / 100)  # Long Edge
        arc = d["arc"] + 15 * s["proj"] + AB.val(self, "blade_wide")  # Wide Swing
        half = math.radians(arc) / 2
        origin = V(self.pos)
        base = d["dmg"] * self.damage_mult() * self.melee_mult() * (1 + 0.1 * s["pierce"])
        burn = d.get("burn", 0) + (self.boon("inf_attack") if self.slots["attack"] == "inf_attack" else 0)
        chill = (d.get("chill", 0) or (1 if self.slots["attack"] == "fr_attack" else 0) or
                 (1 if self.items.get("bluepaint") else 0))
        proc = min(1.0, d["delay"] / 0.25)  # on-hit effects roll per hit; a fast swing rolls them less often

        def in_arc(pt, rad):
            off = pt - origin
            dist = off.length()
            if dist > reach + rad:
                return False
            if dist <= rad:
                return True
            diff = abs((math.atan2(off.y, off.x) - ang + math.pi) % math.tau - math.pi)
            return diff <= half + math.asin(min(1.0, rad / dist))

        targets = []
        for e in run.enemies:
            if not e.active or e.dead or getattr(e, "invuln", False) or e.state == "air" or e.alpha < 90:
                continue
            if in_arc(V(e.pos.x, e.pos.y - e.height * 0.25), e.radius):
                targets.append(e)
        if s["homing"] >= 1 and targets:  # a lunge toward the nearest enemy in the arc
            near = min(targets, key=lambda e: e.pos.distance_to(origin))
            step = near.pos - origin
            lunge = min(40.0, step.length() - near.radius - self.radius - 4)
            if lunge > 0 and step.length_squared() > 1:
                self.travel(run, step.normalize(), lunge)
        for e in targets:
            crit = random.random() < s["crit"]
            dmg = base * (2.0 + (s["critdmg"] - 1.0) if crit else 1.0)
            run.damage_enemy(e, dmg, crit=crit, color=d["color"], proc=proc, burn=burn, chill=chill, src=self,
                             bullet=_SWING)
            if self.slots["attack"] == "bw_attack" and not e.boss and e.pos != self.pos:
                e.knock += (e.pos - self.pos).normalize() * 180
        if targets and self.items.get("volcano"):  # Volcano Kit: one small pop on the nearest hit
            near = min(targets, key=lambda e: e.pos.distance_to(origin))
            run.explode(near.pos, 75, base * 0.25 * proc ** 0.5, "player", (255, 150, 60), src=self)
        riposte = AB.val(self, "blade_riposte")  # Riposte: batted bullets hit harder and fly faster
        for b in run.bullets:  # bat enemy bullets back along the aim (lobs, rain, beams and hazards are not bullets to bat)
            if b.alive and b.owner == "enemy" and b.lob is None and b.kind != "rain" and in_arc(b.pos, b.size):
                b.owner = "player"
                b.src = self
                b.color = d["color"]
                b.vel = vec_from_angle(ang, max(1.2 * b.vel.length(), 420) if b.delay > 0 else 1.2 * b.vel.length())
                if riposte:
                    b.vel *= 1.2
                b.dmg = 0.6 * base * (1 + riposte / 100)
                b.homing = 0.0
                b.bounce += s["bounce"]
                b.hit_ids = set()
                b.by = None
                b.delay = 0.0
                b.spin = 0.0
                run.fx.ring(b.pos, 30, d["color"], 0.25)
        run.swings.append([origin.x, origin.y, ang, arc, reach, 0.18])
        wave = AB.val(self, "blade_wave")  # Crescent Wave: every 3rd swing also sends a piercing wave (never chains)
        if wave:
            self.wave_n = getattr(self, "wave_n", 0) + 1
            if self.wave_n % 3 == 0:
                w = Bullet(origin + vec_from_angle(ang, 30), vec_from_angle(ang, 700), base * wave / 100, "player",
                           d["color"], 15, 300, pierce=99, proc=0, streak=True, src=self)
                run.bullets.append(w)
                run.fx.ring(w.pos, 40, d["color"], 0.25)
        run.sound.play("shoot", 0.05, self.pos)
        return len(targets)

    def make_heal_shot(self, pos, ang, d):
        """A Heal Gun shot: homes in on teammates; dmg is the fraction of the target's max HP it heals (Triage). No
        item effect (pierce, bounce, burn, chill, explode, homing on enemies...) applies to it; only the Heal Gun's
        ability cards do (Run.resolve_heal_shot reads them when it lands)."""
        return Bullet(pos, vec_from_angle(ang, d["speed"] * self.stats["shot_speed"]),
                      d["dmg"] * (1 + AB.val(self, "heal_triage") / 100), "heal", d["color"],  # Triage
                      d["size"], d["range"], kind="heal", proc=0, src=self)

    def make_bullet(self, run, pos, ang, d, dmg_override=None, extra=False):
        s = self.stats
        dmg = (dmg_override if dmg_override is not None else d["dmg"]) * self.damage_mult()
        if extra:
            dmg *= EXTRA_SHOT
        crit = random.random() < s["crit"]
        if crit:
            dmg *= 2.0 + (s["critdmg"] - 1.0)
        burn = d.get("burn", 0) + (self.boon("inf_attack") if self.slots["attack"] == "inf_attack" else 0)
        chill = d.get("chill", 0) or (1 if self.slots["attack"] == "fr_attack" else 0) or \
            (1 if self.items.get("bluepaint") else 0)
        volcano = not d.get("explode") and self.items.get("volcano")
        # on-hit effects roll per hit: a gun that fires 25 times a second (or 6 pellets at once) rolls them less
        # often per bullet, so every gun gets about the same number of procs per second
        proc = min(1.0, d["delay"] / 0.25) / max(1, d["pellets"]) ** 0.5
        explode = d.get("explode", 0) or (75 if volcano else 0)
        b = Bullet(pos, vec_from_angle(ang, d["speed"] * s["shot_speed"]), dmg, "player", d["color"],
                   d["size"], d["range"] * s["range"], pierce=d.get("pierce", 0) + s["pierce"],
                   bounce=d.get("bounce", 0) + s["bounce"], homing=max(d.get("homing", 0), s["homing"]),
                   explode=explode, crit=crit, burn=burn, chill=chill, chain=d.get("chain", 0),
                   streak=d.get("streak", False), fade=d.get("fade", False),
                   knock=180 if self.slots["attack"] == "bw_attack" else 0, proc=proc, src=self)
        b.look = d.get("look")
        if d.get("guided"):
            b.guided, b.homing = True, 0  # steers toward the cursor; the homing item must not pull it to enemies
        if volcano:
            b.explode_mult = 0.25 * proc ** 0.5  # Volcano Kit: a small pop for crowds, not a second bullet
        if d.get("rev"):
            b.rev = d["rev"]  # boomerang: turns round and comes back
        if d.get("wobble"):  # Glup's Flash rockets: each one curves off a little, its own way
            b.spin = random.uniform(-d["wobble"], d["wobble"])
        if d.get("napalm"):  # Glup's Flash rockets: a pool of fire where each one bursts
            r, dps, life = d["napalm"]
            b.napalm = (r, dps * self.damage_mult(), life)
        if d.get("shards"):  # Star Cannon: bursts into shards where it hits
            b.shards, b.shard_dmg = d["shards"], d.get("shard_dmg", 0.35)

        if crit:
            b.size += 1
        return b

    def bullet(self, pos, ang, speed, dmg, color, size, rng, **kw):
        return Bullet(pos, vec_from_angle(ang, speed), dmg, "player", color, size, rng, src=self, **kw)

    # ----------------------------------------------------------------- update
    def tick_timers(self, dt, run):
        self.inv = max(0.0, self.inv - dt)
        self.flash -= dt
        self.since_hit += dt
        was_oc, was_bubble = self.overclock_t > 0, self.bubble_t > 0
        for attr in ("overclock_t", "sick_t", "bubble_t", "free_ammo_t", "chill_t", "espresso_t", "standard_t",
                     "armor_t", "blink_echo_t"):
            setattr(self, attr, max(0.0, getattr(self, attr) - dt))
        if was_oc and self.overclock_t <= 0:
            self.end_overclock(run)
        if was_bubble and self.bubble_t <= 0:
            self.end_bubble(run)
        # Overclock and Bubble Shield: the cooldown starts counting when the effect ends (so a long effect plus a cut
        # cooldown can never keep it up all the time)
        held = (self.special == "overclock" and was_oc) or (self.special == "bubble" and was_bubble)
        if not held:
            self.special_cd = max(0.0, self.special_cd - dt)
        self.active_cd = max(0.0, self.active_cd - dt)
        for t in self.toasts:
            t[2] -= dt
        self.toasts = [t for t in self.toasts if t[2] > 0]
        if self.item_toast:
            self.item_toast[3] -= dt
            if self.item_toast[3] <= 0:
                self.item_toast = None
        if self.screen_flash:
            self.screen_flash[1] -= dt
            if self.screen_flash[1] <= 0:
                self.screen_flash = None

    def update(self, dt, run, inp):
        self.tick_timers(dt, run)
        if self.downed or self.dead:
            self.vel = V()
            return
        if self.boon_choice:  # picking an upgrade / item: nothing touches you (no hits, chill or knockback)
            self.vel = V()
            self.chill_t = 0.0
            return
        if self.items.get("qboots"):  # Veteran's Boots: can't be chilled
            self.chill_t = 0.0
        if self.caffeine_t > 0:
            self.caffeine_t -= dt
            if self.caffeine_t <= 0:
                self.caffeine_stacks = 0
        maxd = self.stats["dash"]
        if self.dash_charges < maxd:
            self.dash_charges = min(maxd, self.dash_charges + dt / 0.75 * (1.2 if self.items.get("qovertime") else 1.0))

        if self.stats["regen"] > 0:
            self.heal(self.stats["regen"] * dt, run, quiet=True)
        # heal-on-hit budget: on-hit healing can give at most 1% max HP per second (banks up to 3%)
        self.leech = min(self.max_hp * 0.03, getattr(self, "leech", 0.0) + self.max_hp * 0.01 * dt)
        if self.shield_hp < self.stats["shield"] and self.since_hit > 5.0:  # was 3.5 s and 50%/s
            self.shield_hp = min(self.stats["shield"], self.shield_hp + self.stats["shield"] * 0.2 * dt)
        if self.barrier > 0:
            self.barrier = max(0.0, self.barrier - self.max_hp * 0.08 * dt)  # was 4%/s
        if self.bandaid_t > 0:
            self.bandaid_t -= dt
            if self.bandaid_t <= 0:
                self.heal(10 * self.stacks.get("bandaid", 0), run)

        aim = inp.get("aim", self.pos + V(1, 0))
        self.aim_pos = V(aim)
        if V(aim).distance_to(self.pos) > 1:
            self.aim = angle_to(self.pos, aim)
        self.facing = 1 if math.cos(self.aim) >= 0 else -1

        if self.ride_t > 0:  # Glup on his rocket: it does the moving (no walking, dashing or shooting)
            self.update_ride(dt, run)
            return
        mv = V(inp.get("move", (0, 0)))
        if mv.length_squared() > 0:
            mv = mv.normalize()
        pressed = inp.get("pressed", ())
        if "dash" in pressed and self.dash_charges >= 1 and self.dash_t <= 0:
            self.start_dash(run, mv)
        if self.dash_t > 0:
            self.dash_t -= dt
            self.vel = self.dash_dir * 1350
            self.dash_trail -= dt
            if self.dash_trail <= 0:
                self.dash_trail = 0.03
                run.fx.trail(self.pos + V(random.uniform(-8, 8), random.uniform(-20, 10)), (200, 220, 255), 6, 0.3)
                if self.slots["dash"] == "inf_dash":
                    run.hazards.append(Hazard(self.pos, 34, self.boon("inf_dash"), 2.5, "player", "fire",
                                              (255, 110, 40), src=self))
            if self.dash_t <= 0:
                self.end_dash(run)
        else:
            target = mv * self.speed()
            self.vel += (target - self.vel) * min(1.0, 18 * dt)
        self.move(dt, run)
        if self.dash_t > 0 and self.melee_only():
            self.dash_strike(run)

        moving = self.vel.length() > 30
        if moving:
            self.walk_t += dt
            self.still_t = 0.0
        else:
            self.still_t += dt
            if self.items.get("pillow") and self.still_t > 1.0:
                self.heal(self.max_hp * 0.04 * self.stacks["pillow"] * dt, run, quiet=True)

        for w in self.weapons:
            w.update(dt, self)
        for i in range(4):
            if f"w{i + 1}" in pressed and i < len(self.weapons):
                self.switch(i, run)
        if "next" in pressed:
            self.switch((self.cur + 1) % len(self.weapons), run)
        if "prev" in pressed:
            self.switch((self.cur - 1) % len(self.weapons), run)
        if "reload" in pressed:
            self.weapon.start_reload(self, run)
        self.fire_hold = getattr(self, "fire_hold", 0.0) + dt if inp.get("fire") else 0.0
        if inp.get("fire") and self.dash_t <= 0:
            w = self.weapon
            if w.empty():
                if not w.starter:
                    run.toast(f"{w.name} is out of ammo!", (255, 160, 120), self)
                    self.weapons.pop(self.cur)
                    self.cur = 0
            else:
                w.try_fire(self, run, self.aim)
        if "special" in pressed:
            self.use_special(run, V(aim))
        if "active" in pressed:
            self.use_active(run, V(aim))
        if "blank" in pressed:
            self.use_blank(run)

    def move(self, dt, run):
        self.pos += self.vel * dt
        near = pygame.Rect(int(self.pos.x) - 80, int(self.pos.y) - 80, 160, 160)
        for o in run.solids(near) if hasattr(run, "solids") else run.room.obstacles + getattr(run.room, "pits", []):
            circle_rect_resolve(self.pos, self.radius, o)
        for it in run.room.interactables:
            if it.solid and it.alive:
                d = self.pos - it.pos
                rr = self.radius + it.radius
                if 0 < d.length() < rr:
                    self.pos = it.pos + d.normalize() * rr
        keep_in_room(self.pos, self.radius)

    def switch(self, i, run):
        if i != self.cur:
            self.cur = i
            run.sound.play("select", pos=self.pos)

    def refill_ammo(self, frac):
        for w in self.weapons:
            m = w.max_ammo(self)
            if m is not None:
                w.ammo = min(m, w.ammo + int(m * frac))

    # ------------------------------------------------------------------ dash
    def start_dash(self, run, mv):
        self.dash_charges -= 1
        self.dash_dir = mv if mv.length_squared() > 0 else vec_from_angle(self.aim)
        self.dash_hit = set()
        self.dash_refund = 0.0
        bl = self.items.get("blossom", 0)
        self.dash_t = 0.15 + 0.07 * bl
        self.inv = max(self.inv, 0.22 + 0.3 * bl)
        run.sound.play("dash", pos=self.pos)
        if self.items.get("fidget"):  # a ring of bullets (twice with Spin Class)
            n = int(round(8 * self.stacks["fidget"]))
            for w in range(2 if self.has_syn("spin_class") else 1):
                for i in range(n):
                    a = math.tau * (i + 0.5 * w) / n
                    run.bullets.append(self.bullet(self.pos, a, 650, 12 * self.damage_mult(), (200, 230, 255), 6,
                                                   420, proc=0.3))
        sd = self.slots["dash"]
        if sd == "bw_dash":
            run.clear_enemy_bullets(self.pos, self.boon("bw_dash"))
        elif sd == "ch_dash":
            run.allies.append(Decoy(self.pos, self.boon("ch_dash") * self.damage_mult(), self.sprite, src=self))
        elif sd == "md_dash":
            run.hazards.append(Hazard(self.pos, 100, 0, 0, "player", "bomb", (255, 200, 40), fuse=0.7,
                                      burst=self.boon("md_dash") * self.damage_mult(), src=self))
        elif sd == "gr_dash":
            self.barrier = min(self.max_hp, self.barrier + self.boon("gr_dash"))

    def end_dash(self, run):
        self.vel *= 0.3
        if self.slots["dash"] == "fr_dash":
            run.fx.ring(self.pos, 130, (150, 220, 255))
            for e in run.enemies:
                if e.active and e.pos.distance_to(self.pos) < 130 + e.radius:
                    e.chill_t = max(e.chill_t, 3.0)
                    run.damage_enemy(e, self.boon("fr_dash") * self.damage_mult(), color=(150, 220, 255), proc=0.5,
                                     src=self)

    # --------------------------------------------------------------- special
    def special_mult(self):
        return (1 + self.boon("inf_special") / 100) * self.damage_mult()

    def special_cd_for(self, sp):
        """The cooldown of special `sp` for this player, after the ability cards' cut (capped at 35% in total)."""
        return C.SPECIALS[sp]["cd"] * (1 - AB.cd_cut(self))

    def fan_ring(self, run, ang, pct, burn=0, echo=False):
        """One ring of Fan the Hammer. `pct` scales its damage. The Echo Ring is a weaker copy whose bullets roll no
        on-hit effects, and nothing in it fires another ring."""
        count = 18 + int(AB.val(self, "fan_barrels"))
        dmg = 22 * self.special_mult() * (1 + AB.val(self, "fan_hot") / 100) * pct
        pierce = 1 + int(AB.val2(self, "fan_hot"))
        for i in range(count):
            a = ang + math.tau * i / count
            run.bullets.append(self.bullet(self.pos, a, 900, dmg, (255, 230, 120), 6, 600, pierce=pierce, burn=burn,
                                           proc=0.0 if echo else 1.0))
        run.sound.play("shoot_heavy", pos=self.pos)

    def slam_hit(self, run, pos, pct, burn=0, first=True):
        """One Desk Slam shockwave at `pos`. The Aftershock is a second one: no stun, rolls no on-hit effects and
        never schedules another."""
        rad = 190 * (1 + AB.val(self, "slam_big") / 100)
        run.fx.ring(pos, rad, (255, 220, 160), 0.4)
        run.fx.add_shake(10 if first else 6)
        if first:
            run.clear_enemy_bullets(pos, rad)
        for e in run.enemies:
            if e.active and e.pos.distance_to(pos) < rad + e.radius:
                run.damage_enemy(e, 55 * self.special_mult() * pct, color=(255, 220, 160), burn=burn, src=self,
                                 proc=1.0 if first else 0.0)
                if e.pos != pos:
                    e.knock += (e.pos - pos).normalize() * 700
                if first:
                    e.stun_t = max(e.stun_t, 0.6 + AB.val(self, "slam_stun"))
        run.sound.play("explode", pos=pos)

    def end_overclock(self, run):
        """Discharge: a shock ring when overclock ends."""
        dv = AB.val(self, "oc_discharge")
        if not dv or not self.alive:
            return
        rad = 220
        run.fx.ring(self.pos, rad, (200, 255, 140), 0.4)
        run.sound.play("zap", pos=self.pos)
        for e in run.enemies:
            if e.active and not e.dead and e.pos.distance_to(self.pos) < rad + e.radius:
                run.damage_enemy(e, dv * self.special_mult(), color=(200, 255, 140), proc=0.0, src=self)

    def end_bubble(self, run):
        """Pop!: one bullet back for every bullet the bubble ate (these roll no on-hit effects)."""
        n, self.bubble_eaten = min(self.bubble_eaten, 60), 0
        pv = AB.val(self, "bub_pop")
        if not pv or n <= 0 or not self.alive:
            return
        dmg = 20 * self.special_mult() * pv / 100
        base = random.uniform(0, math.tau)
        for i in range(n):
            run.bullets.append(self.bullet(self.pos, base + math.tau * i / n, 700, dmg, (150, 220, 255), 5, 500,
                                           proc=0.0))
        run.fx.ring(self.pos, 62, (150, 220, 255), 0.35)
        run.sound.play("blank", pos=self.pos)

    def orbital_strike(self, run, pos, delay, pct, fire=False, burn=0):
        """One Orbital Strike blast landing at `pos` after `delay`. Barrage strikes (pct < 1) leave no fire."""
        rad = 150 * (1 + AB.val(self, "orb_big") / 100)
        m = self.special_mult()

        def land():
            if pct >= 1.0 or self.alive:  # the main strike lands even if Yuhan went down meanwhile; extras and fire do not
                run.explode(pos, rad, 140 * m * pct, "player", (255, 90, 140), burn=burn, src=self)
            if fire and self.alive:
                run.hazards.append(Hazard(pos, rad * 0.6, AB.val(self, "orb_fire") * m, 3.0, "player", "fire",
                                          (255, 170, 40), src=self))
        run.schedule(delay, land)
        run.markers.append([V(pos), rad, delay, (255, 90, 140)])

    def blink_cut(self, run, a, b, dmg, width, burn=0, proc=1.0):
        """One Blink Strike cut along the path a -> b."""
        for e in run.enemies:
            if (e.active and not e.dead and not getattr(e, "invuln", False) and e.state != "air" and e.alpha >= 90
                    and point_seg_dist(e.pos, a, b) < width + e.radius):
                run.damage_enemy(e, dmg, color=(255, 120, 220), burn=burn, src=self, proc=proc)

    def grenade_after(self, run, pos, rad, dmg, n, sticky):
        """What a Grenade leaves where it blew: Sticky's chill field and Cluster's bomblets (each a plain blast that
        rolls no on-hit effects and throws nothing further)."""
        if sticky:
            run.hazards.append(Hazard(pos, rad, 0, sticky, "player", "frost", (150, 220, 255), src=self))
        for i in range(n):
            spot = V(pos) + vec_from_angle(random.uniform(0, math.tau), random.uniform(70, 140))
            spot.x = max(ROOM.left + 20, min(ROOM.right - 20, spot.x))
            spot.y = max(ROOM.top + 20, min(ROOM.bottom - 20, spot.y))
            delay = 0.2 + 0.12 * i
            run.schedule(delay, lambda spot=spot: self.alive and run.explode(spot, 60, dmg * 0.35, "player",
                                                                           (120, 200, 90), src=self))
            run.markers.append([V(spot), 60, delay, (120, 200, 90)])

    def use_special(self, run, aim):
        sp = self.special
        echo = sp == "blink" and self.blink_echo_t > 0 and self.special_cd > 0  # Echo Blink: the free second blink
        if self.special_cd > 0 and not echo:
            return
        if (sp == "overclock" and self.overclock_t > 0) or (sp == "bubble" and self.bubble_t > 0):
            return  # still running: recasting it (a cooldown reset, say) is not possible
        if echo:
            self.blink_echo_t = 0.0
        else:
            self.special_cd = self.special_cd_for(sp)
        m = self.special_mult()
        burn = 12 if self.slots["special"] == "inf_special" else 0
        aim = V(aim)
        if sp == "fan":
            ang = self.aim
            self.fan_ring(run, ang, 1.0, burn)
            echo = AB.val(self, "fan_echo")
            if echo:
                run.schedule(0.25, lambda: self.alive and self.fan_ring(run, ang, echo / 100, burn, echo=True))
        elif sp == "slam":
            pos = V(self.pos)
            self.slam_hit(run, pos, 1.0, burn)
            after = AB.val(self, "slam_after")
            if after:
                run.schedule(0.5, lambda: self.alive and self.slam_hit(run, pos, after / 100, burn, first=False))
            if AB.val(self, "slam_armor"):
                self.armor_t = 3.0
        elif sp == "overclock":
            self.overclock_t = 4.0 + AB.val(self, "oc_long")
            self.free_ammo_t = self.overclock_t
            run.fx.ring(self.pos, 80, (200, 255, 140))
            run.sound.play("zap", pos=self.pos)
        elif sp == "orbital":
            delay = 0.75 - AB.val2(self, "orb_fast")
            self.orbital_strike(run, aim, delay, 1.0, fire=bool(AB.val(self, "orb_fire")), burn=burn)
            for i in range(int(AB.val(self, "orb_barrage"))):  # around the cursor, a beat apart
                spot = aim + vec_from_angle(random.uniform(0, math.tau), random.uniform(90, 220))
                self.orbital_strike(run, spot, delay + 0.15 * (i + 1), 0.6, burn=burn)
            run.sound.play("zap", pos=aim)
        elif sp == "bubble":
            self.bubble_t = 3.0 + AB.val(self, "bub_thick")
            self.bubble_eaten = self.bubble_coins = 0
            run.sound.play("pickup", pos=self.pos)
        elif sp == "turret":
            run.allies.append(Turret(self.pos + vec_from_angle(self.aim, 40), 9.0, 11 * m, src=self))
            run.sound.play("reload", pos=self.pos)
        elif sp == "medstation":
            run.allies = [a for a in run.allies if not (isinstance(a, MedStation) and a.src is self)]  # one per owner
            run.allies.append(MedStation(self.pos + vec_from_angle(self.aim, 40), life=8.0 + AB.val(self, "med_long"),
                                         radius=170 * (1 + AB.val(self, "med_big") / 100),
                                         heal_frac=0.01 * (1 + AB.val(self, "med_strong") / 100),
                                         defib=AB.val(self, "med_defib") / 100, src=self))
            run.sound.play("pickup", pos=self.pos)
        elif sp == "beam":
            width = 30 * (1 + AB.val(self, "beam_wide") / 100)
            dmg = 110 * m * (1 + AB.val(self, "beam_over") / 100)
            mark = 1 + AB.val(self, "beam_mark") / 100 if AB.val(self, "beam_mark") else 0.0
            run.beams.append(Beam(self.pos, self.aim, 1500, width, dmg, 0.25, "player", telegraph=0.0,
                                  color=(255, 255, 200), src=self, mark=mark, walls=False))  # (through walls)
            split = AB.val(self, "beam_split")
            for side in ((-1, 1) if split else ()):  # side beams roll no on-hit effects
                run.beams.append(Beam(self.pos, self.aim + side * math.radians(15), 1500, width, dmg * split / 100,
                                      0.25, "player", telegraph=0.0, color=(255, 255, 200), src=self, mark=mark,
                                      proc=0.0, walls=False))
            run.fx.add_shake(8)
            run.sound.play("shoot_heavy", pos=self.pos)
        elif sp == "sunbathe":
            heat_dps = 1 + AB.val2(self, "sun_heat") / 100
            self.heal(self.max_hp * (0.15 + AB.val(self, "sun_tan") / 100), run)
            for i in range(8):
                p = self.pos + vec_from_angle(math.tau * i / 8, 110)
                run.hazards.append(Hazard(p, 46, 25 * m * heat_dps, 3.0, "player", "fire", (255, 170, 40), src=self))
            for e in run.enemies:
                if e.active and e.pos.distance_to(self.pos) < 220 * (1 + AB.val(self, "sun_heat") / 100):
                    e.burn_t, e.burn_dps = 4.0, max(e.burn_dps, 15 * m * heat_dps)
            # warm the whole team a little
            for q in run.alive_players():
                if q is not self and q.pos.distance_to(self.pos) < 220:
                    q.heal(q.max_hp * (0.08 + AB.val2(self, "sun_tan") / 100), run)
            spf = AB.val(self, "sun_spf")  # SPF 50: never more than the shield cap + spf, however often you cast
            if spf:
                self.shield_hp = max(self.shield_hp, min(self.shield_hp + spf, self.stats["shield"] + spf))
            run.sound.play("pickup", pos=self.pos)
        elif sp == "rocketride":
            self.start_ride(run, aim)
        elif sp == "blink":
            to = aim - self.pos
            a, b = self.travel(run, to.normalize() if to.length_squared() > 1 else vec_from_angle(self.aim),
                               min(380.0 * (1 + AB.val(self, "blink_long") / 100), max(120.0, to.length())))
            width = 40 + AB.val2(self, "blink_razor")
            dmg = 90 * m * self.melee_mult() * (1 + AB.val(self, "blink_razor") / 100)
            if echo:
                dmg *= AB.val(self, "blink_echo") / 100
            self.blink_cut(run, a, b, dmg, width, burn)
            after = AB.val(self, "blink_after")
            if after:  # the path cuts again a beat later (rolls no on-hit effects)
                run.schedule(0.4, lambda: self.alive and self.blink_cut(run, a, b, dmg * after / 100, width, burn, 0.0))
            if not echo and AB.val(self, "blink_echo"):
                self.blink_echo_t = 1.5
            self.inv = max(self.inv, 0.3)
            run.zaps.append([[a, b], 0.18, (255, 120, 220)])
            run.fx.ring(b, 50, (255, 120, 220), 0.3)
            run.sound.play("dash", pos=b)
        elif sp == "grenade":
            dist = max(60, min(700, self.pos.distance_to(aim)))
            gb = self.bullet(self.pos, self.aim, 700, 90 * m * (1 + AB.val2(self, "gren_boom") / 100),
                             (120, 200, 90), 10, dist, explode=130 * (1 + AB.val(self, "gren_boom") / 100), burn=burn)
            gb.cluster, gb.sticky = int(AB.val(self, "gren_cluster")), AB.val(self, "gren_sticky")
            run.bullets.append(gb)
            run.sound.play("shoot", pos=self.pos)

    # ---------------------------------------------------------------- active
    def use_active(self, run, aim):
        if not self.active or self.active_cd > 0:
            return
        a = self.active
        self.active_cd = C.ACTIVES[a]["cd"]
        m = self.damage_mult()
        if a == "alarm":
            run.fx.add_shake(12)
            run.flash_screen((255, 80, 60))
            for e in list(run.enemies):
                if e.active:
                    e.stun_t = max(e.stun_t, 1.5)
                    run.damage_enemy(e, 75 * m, color=(255, 90, 60), src=self)
            run.sound.play("explode", 0.03, self.pos)
        elif a == "sicknote":
            self.sick_t = 3.0
            self.inv = max(self.inv, 3.0)
            run.sound.play("pickup", pos=self.pos)
        elif a == "shredder":
            for w in range(3):
                def wave(w=w):
                    for i in range(30):
                        ang = math.tau * i / 30 + w * 0.1
                        run.bullets.append(self.bullet(self.pos, ang, 700, 16 * m, (240, 240, 240), 5, 700))
                    run.sound.play("shoot", pos=self.pos)
                run.schedule(w * 0.25, wave)
        elif a == "lunch":
            # Lunch is shared: heals you a lot and nearby teammates a bit
            self.heal(self.max_hp * 0.4, run)
            for q in run.alive_players():
                if q is not self and q.pos.distance_to(self.pos) < 250:
                    q.heal(q.max_hp * 0.15, run)
            run.sound.play("item", pos=self.pos)
        elif a == "bell":
            n = 0
            for b in run.bullets:
                if b.owner == "enemy" and b.alive:
                    b.alive = False
                    n += 1
                    if n % 6 == 0:
                        run.room.pickups.append(run.make_pickup(b.pos, "coin", 1))
            for e in run.enemies:
                e.stun_t = max(e.stun_t, 2.0)
            run.fx.ring(self.pos, 900, (255, 230, 120), 0.6)
            run.sound.play("blank", 0.03, self.pos)
        elif a == "megaphone":
            run.fx.add_shake(8)
            for e in run.enemies:
                if not e.active:
                    continue
                d = e.pos - self.pos
                if 0 < d.length() < 380:
                    diff = abs((math.atan2(d.y, d.x) - self.aim + math.pi) % math.tau - math.pi)
                    if diff < math.radians(38):
                        run.damage_enemy(e, 80 * m, color=(255, 255, 255), src=self)
                        e.knock += d.normalize() * 900
            for i in range(9):
                run.fx.ring(self.pos + vec_from_angle(self.aim, 60 + i * 35), 20 + i * 6, (255, 255, 255), 0.3)
            run.sound.play("blank", pos=self.pos)
        elif a == "drill":  # a ring of fire where you stand
            run.hazards.append(Hazard(self.pos, 170, 45 * m, 5.0, "player", "fire", (255, 120, 40), src=self))
            run.fx.ring(self.pos, 170, (255, 140, 60), 0.5)
            run.sound.play("explode", pos=self.pos)
        elif a == "reading":  # the nearest enemies freeze
            near = sorted((e for e in run.enemies if e.active and not e.dead),
                          key=lambda e: e.pos.distance_squared_to(self.pos))[:4]
            for e in near:
                e.stun_t = max(e.stun_t, 1.0 if e.boss else 4.0)
                e.chill_t = max(e.chill_t, 1.0 if e.boss else 4.0)
                run.fx.text(e.pos - V(0, e.height * 0.8), "SHH!", (170, 220, 255), 22)
                run.fx.ring(e.pos, e.radius * 2, (170, 220, 255), 0.4)
            run.sound.play("blank", pos=self.pos)
        elif a == "cutout":  # a cardboard you: enemies go after it, then it bursts
            d = Decoy(self.pos + vec_from_angle(self.aim, 60), 60 * m, self.sprite, src=self)
            d.life = 4.0
            run.allies.append(d)
            run.sound.play("pickup", pos=self.pos)
        elif a == "projector":  # a turret for 8 s
            run.allies.append(Turret(self.pos + vec_from_angle(self.aim, 50), 8.0, 14 * m, src=self))
            run.sound.play("zap", pos=self.pos)
        elif a == "espresso":
            self.espresso_t = 6.0
            run.fx.ring(self.pos, 90, (200, 140, 80), 0.4)
            run.fx.text(self.pos - V(0, 70), "ESPRESSO!", (230, 170, 110), 24)
            run.sound.play("zap", pos=self.pos)
        elif a == "groupwork":  # you and teammates near you block the next hit
            for q in run.alive_players():
                if q is self or q.pos.distance_to(self.pos) < 320:
                    q.hit_shield = max(q.hit_shield, 1)
                    run.fx.ring(q.pos, 60, (255, 120, 220), 0.5)
            run.sound.play("item", pos=self.pos)
        elif a == "fieldtrip":  # blink toward the cursor (up to 320 px), never into a wall
            from .settings import ROOM as _R
            d = V(aim) - self.pos
            if d.length() > 320:
                d.scale_to_length(320)
            start = V(self.pos)
            near = pygame.Rect(int(start.x) - 400, int(start.y) - 400, 800, 800)
            solids = run.solids(near) if hasattr(run, "solids") else run.room.obstacles + getattr(run.room, "pits", [])
            for k in range(10, -1, -1):
                to = start + d * (k / 10)
                to.x = max(_R.left + self.radius, min(_R.right - self.radius, to.x))
                to.y = max(_R.top + self.radius, min(_R.bottom - self.radius, to.y))
                if not any(o.collidepoint(to) for o in solids):
                    break
            run.fx.burst(self.pos, (180, 230, 255), 14, 200)
            self.pos = to
            self.inv = max(self.inv, 0.35)
            run.fx.burst(self.pos, (180, 230, 255), 14, 200)
            run.sound.play("dash", pos=self.pos)
        elif a == "recess":  # enemy bullets at half speed for 5 s (new ones too)
            run.recess_until = run.time + 5.0
            for b in run.bullets:
                if b.owner == "enemy":
                    b.vel *= 0.5
            run.fx.ring(self.pos, 600, (255, 240, 160), 0.6)
            run.sound.play("blank", pos=self.pos)
        elif a == "squadron":  # 8 homing paper planes
            for i in range(8):
                ang = self.aim + (i - 3.5) * 0.18
                run.bullets.append(self.bullet(self.pos, ang, 520, 60 * m, (240, 240, 255), 7, 1500, homing=2.5,
                                               proc=0.5))
            run.sound.play("shoot", pos=self.pos)
        elif a == "lostfound":  # every pickup in the room flies to you, plus some coins
            for pk in run.room.pickups:
                if pk.alive:
                    pk.pos = V(self.pos) + vec_from_angle(random.uniform(0, math.tau), random.uniform(10, 40))
            for _ in range(4 + run.floor_idx):
                run.room.pickups.append(run.make_pickup(self.pos, "coin", 1))
            run.fx.ring(self.pos, 300, (255, 220, 120), 0.5)
            run.sound.play("pickup", pos=self.pos)

    def use_blank(self, run):
        if self.blanks <= 0:
            return
        self.blanks -= 1
        run.clear_enemy_bullets(self.pos, 2000)
        run.fx.ring(self.pos, 700, (180, 220, 255), 0.5)
        run.flash_screen((200, 230, 255))
        for e in run.enemies:
            if e.active and e.pos.distance_to(self.pos) < 260:
                d = e.pos - self.pos
                if d.length() > 0:
                    e.knock += d.normalize() * 600
                run.damage_enemy(e, 10, color=(180, 220, 255), proc=0, src=self)
        run.sound.play("blank", pos=self.pos)

    # ---------------------------------------------------------------- health
    def heal(self, amount, run, quiet=False):
        if amount <= 0 or self.dead or self.downed:
            return
        amount *= 1 + self.boon("gr_halo") / 100
        qs = getattr(run, "quests", None)
        if qs is not None:
            amount *= qs.mod("heal")
        before = self.hp
        self.hp = min(self.max_hp, self.hp + amount)
        if not quiet and self.hp - before >= 1:
            run.fx.text(self.pos - V(0, 70), f"+{int(self.hp - before)}", (120, 255, 140), 24)

    def hurt(self, dmg, run, soft=False, source=None):
        """soft = damage over time (no i-frames granted, ignored during i-frames)."""
        if self.dead or self.downed or dmg <= 0 or self.boon_choice or self.god:
            return False
        if self.inv > 0 or self.dash_t > 0 or self.sick_t > 0 or self.ride_t > 0:
            return False
        if not soft and getattr(self, "umbrella", 0) > 0:  # Umbrella: the first hit in a room
            self.umbrella -= 1
            self.inv = 0.8
            run.fx.ring(self.pos, 60, (150, 200, 255), 0.35)
            run.fx.text(self.pos - V(0, 70), "UMBRELLA", (170, 210, 255), 22)
            run.sound.play("blank", pos=self.pos)
            return False
        if not soft and self.hit_shield > 0:
            self.hit_shield -= 1
            self.inv = 1.0
            run.fx.ring(self.pos, 70, (255, 90, 200), 0.4)
            run.fx.text(self.pos - V(0, 70), "SHIELD", (255, 120, 220), 24)
            run.sound.play("blank", pos=self.pos)
            return False
        if not soft:
            block = 1 - 1 / (1 + self.stats["block"])
            if random.random() < block:
                run.fx.text(self.pos - V(0, 70), "BLOCKED", (200, 220, 255), 22)
                self.inv = 0.4
                return False
        dmg *= (1 - self.stats["armor"])
        if self.armor_t > 0:  # Paperwork Armor
            dmg *= 1 - AB.val(self, "slam_armor") / 100
        if self.hp < self.max_hp * 0.3 and self.boon("bw_stand"):
            dmg *= 1 - min(0.5, self.boon("bw_stand") / 100)
        log = getattr(run, "log", None)
        if log is not None:  # what hurt us, for the run log (the enemy / attack acting right now if not given)
            log.hurt(self, runlog.label(source if source is not None else runlog.SOURCE), dmg, soft)
        self.since_hit = 0.0
        if self.barrier > 0:
            take = min(self.barrier, dmg)
            self.barrier -= take
            dmg -= take
        if self.shield_hp > 0 and dmg > 0:
            take = min(self.shield_hp, dmg)
            self.shield_hp -= take
            dmg -= take
        self.hp -= dmg
        if not soft:
            self.inv = 0.9
            self.flash = 0.15
            self.hits_taken += 1
            run.quest_event("hit")
            run.fx.add_shake(7)
            run.fx.burst(self.pos - V(0, 20), (230, 50, 60), 10, 240, 0.45, 4)
            run.fx.ring(self.pos - V(0, 20), 46, (255, 90, 90), 0.22)
            run.sound.play("hurt", pos=self.pos)
            run.flash_screen((255, 40, 40), 0.25, self)
            run.stats["hits_taken"] += 1
            if self.items.get("bandaid") and run.time >= getattr(self, "bandaid_ready", 0.0):
                self.bandaid_t = 1.5
                self.bandaid_ready = run.time + 6.0  # one Band-Aid heal per 6 s
            th = int(self.boon("bw_thorns"))
            for i in range(th):
                a = math.tau * i / th
                run.bullets.append(self.bullet(self.pos, a, 700, 20 * self.damage_mult(), (210, 210, 230), 6, 500,
                                               pierce=1))
        if self.hp <= 0:
            self.on_lethal(run)
        return True

    def on_lethal(self, run):
        run.quest_event("down")
        floor_key = (run.floor_idx, getattr(run, "loop", 0))
        if self.items.get("timeout") and getattr(self, "timeout_used", None) != floor_key:
            self.timeout_used = floor_key
            self.hp = self.max_hp * 0.3
            for e in run.enemies:
                if not e.dead:
                    e.stun_t = max(e.stun_t, 1.0 if e.boss else 3.0)
            self.revive_fx(run, "TIME OUT!")
            return
        if self.items.get("spare"):
            self.items["spare"] -= 1
            if not self.items["spare"]:
                del self.items["spare"]
                self.item_order.remove("spare")
            self.hp = self.max_hp
            self.revive_fx(run, "SPARE UNIFORM!")
            return
        if self.defiance > 0:
            self.defiance -= 1
            if getattr(self, "wind", False):  # Second Wind's life goes first, at exactly the HP its card says
                self.wind = False
                frac = self.boon("gr_defy") / 100
            else:  # the Mirror's Death Defiance
                frac = 0.4
            self.hp = self.max_hp * min(1.0, frac)
            self.revive_fx(run, "DEATH DEFIANCE!")
            return
        self.hp = 0
        if getattr(run, "log", None) is not None:
            run.log.downed(self)
        if run.multiplayer:
            self.downed = True
            self.revive_t = 0.0
            self.boon_choice = None
            run.on_player_downed(self)
        else:
            self.dead = True

    def revive_fx(self, run, text):
        self.inv = 2.5
        run.clear_enemy_bullets(self.pos, 2000)
        run.toast(text, (255, 230, 120), self)
        run.fx.ring(self.pos, 500, (255, 230, 120), 0.7)
        run.sound.play("revive", pos=self.pos)

    # ------------------------------------------------------------------ draw
    def draw(self, surf, off, assets):
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        pygame.draw.ellipse(surf, (0, 0, 0), (x - 22, y + 10, 44, 14))
        if self.downed:
            img = assets.get(self.sprite, self.height, variant="tint", tint=(110, 110, 130))
            img = pygame.transform.rotate(img, 90 * self.facing)
            surf.blit(img, img.get_rect(center=(x, y)))
            k = self.revive_t / REVIVE_TIME
            pygame.draw.circle(surf, (40, 30, 50), (int(x), int(y)), 46, 4)
            if k > 0:
                pygame.draw.arc(surf, (120, 255, 140), (x - 46, y - 46, 92, 92), math.pi / 2,
                                math.pi / 2 + math.tau * k, 5)
            draw_text(surf, assets.font(22, True), "DOWNED - stand close to revive", (x, y - 64), (255, 140, 140),
                      "center")
            return
        if self.inv > 0 and self.dash_t <= 0 and int(self.inv * 20) % 2 == 0 and self.sick_t <= 0:
            return self.draw_gun(surf, x, y)
        if self.ride_t > 0:
            self.draw_ride(surf, x, y)
        bob = abs(math.sin(self.walk_t * 12)) * 4 if self.vel.length() > 30 and self.ride_t <= 0 else 0
        variant = "flash" if self.flash > 0 else None
        img = assets.get(self.sprite, self.height, flip=self.facing < 0, variant=variant)
        if self.dash_t > 0:  # afterimages: three cyan ghosts trailing behind, fainter the further back
            ghost = assets.get(self.sprite, self.height, flip=self.facing < 0, variant="tint", tint=(140, 210, 255))
            for i, (d, a) in enumerate(((54, 45), (36, 80), (18, 120))):
                ghost.set_alpha(a)
                surf.blit(ghost, ghost.get_rect(midbottom=(x - self.dash_dir.x * d, y + 18 - bob - self.dash_dir.y * d)))
            ghost.set_alpha(255)
        surf.blit(img, img.get_rect(midbottom=(x, y + 18 - bob)))
        if self.ride_t <= 0:  # (on the rocket both paws hold on)
            self.draw_gun(surf, x, y)
        if self.bubble_t > 0:
            pygame.draw.circle(surf, (140, 220, 255), (int(x), int(y - 20)), 62, 3)
        if self.sick_t > 0:
            pygame.draw.circle(surf, (255, 255, 160), (int(x), int(y - 20)), 50, 2)
        if self.boon_choice:
            draw_text(surf, assets.font(20, True), "choosing a blessing...", (x, y - 70), (255, 230, 150), "center")

    # ------------------------------------------------------------------ Glup's Nuke Ride (special id "rocketride")
    RIDE_SPEED0 = 280.0  # px/s at launch: slow and nimble...
    RIDE_SPEED = 1150.0  # ...speeding up to this (ease-in over RIDE_RAMP seconds)
    RIDE_RAMP = 3.2      # s to top speed (was 1.3)
    RIDE_TURN = 7.0      # rad/s at launch speed; it turns less the faster it goes (x (speed0 / speed) ^ 0.8)
    RIDE_TIME = 30.0     # no fuel limit: it flies until it hits an enemy or a wall (this is only a safety stop)
    RIDE_DMG = 520       # the nuke (x the special multiplier): his special is slow and hits very hard
    RIDE_RADIUS = 300

    def start_ride(self, run, aim):
        """Nuke Ride: Glup hops on a nuke, launched at the cursor."""
        to = V(aim) - self.pos
        self.ride_dir = to.normalize() if to.length_squared() > 1 else vec_from_angle(self.aim)
        self.ride_t = self.RIDE_TIME
        self.ride_m = self.special_mult()
        self.ride_age = 0.0
        self.ride_drop = 0.0
        self.dash_t = 0.0
        run.fx.add_shake(5, player=True)
        run.sound.play("shoot_heavy", pos=self.pos)

    def update_ride(self, dt, run):
        """Steer the nuke at the cursor (the mouse); it goes off on the first enemy it reaches or against a wall (no
        fuel limit). Nothing hurts him while he rides."""
        self.ride_t -= dt
        self.ride_age += dt
        k = min(1.0, self.ride_age / self.RIDE_RAMP)
        speed = self.RIDE_SPEED0 + (self.RIDE_SPEED - self.RIDE_SPEED0) * k * k  # ease in: slow, then roaring
        want = self.aim_pos - self.pos
        if want.length_squared() > 100:
            diff = math.atan2(self.ride_dir.cross(want), self.ride_dir.dot(want))
            agile = (self.RIDE_SPEED0 / speed) ** 0.8
            turn = self.RIDE_TURN * agile * (1 + AB.val(self, "ride_fuel") / 100) * dt  # Thrusters
            self.ride_dir.rotate_ip_rad(max(-turn, min(turn, diff)))
            self.ride_dir.normalize_ip()
        self.vel = self.ride_dir * speed
        before = V(self.pos)
        self.move(dt, run)
        blocked = self.pos.distance_to(before) < speed * dt * 0.5
        run.fx.trail(self.pos - self.ride_dir * 40, (255, 150, 60), int(5 + 5 * k), 0.35)
        nap = AB.val(self, "ride_napalm")
        if nap:  # Napalm Trail
            self.ride_drop -= dt
            if self.ride_drop <= 0:
                self.ride_drop = 0.07
                run.hazards.append(Hazard(self.pos - self.ride_dir * 30, 36, nap * self.ride_m, 2.5, "player", "fire",
                                          (255, 110, 40), src=self))
        hit = any(e.active and not e.dead and not getattr(e, "invuln", False) and e.alpha >= 90
                  and e.pos.distance_to(self.pos) < e.radius + self.radius + 12 for e in run.enemies)
        if hit or blocked or self.ride_t <= 0:
            self.ride_boom(run)

    def ride_boom(self, run):
        """The nuke goes off under him: a white flash, a huge blast with two shockwaves, a mushroom cloud and a field
        of fire. Glup walks out of it."""
        self.ride_t = 0.0
        self.vel = V()
        big = AB.val(self, "ride_boom")
        radius = self.RIDE_RADIUS * (1 + big / 100)
        dmg = self.RIDE_DMG * self.ride_m * (1 + AB.val2(self, "ride_boom") / 100)
        c = V(self.pos)
        run.explode(c, radius, dmg, "player", (255, 230, 160), burn=25, src=self)
        run.flash_screen((255, 250, 230), 0.35)
        run.fx.add_shake(22)
        run.fx.ring(c, radius * 1.35, (255, 200, 120), 0.7)
        run.schedule(0.15, lambda: run.fx.ring(c, radius * 1.8, (255, 140, 60), 0.9))
        run.fx.burst(c, (255, 250, 220), 30, 520, 0.5, 7)  # sparks off the fireball
        run.fx.nuke(c, radius / self.RIDE_RADIUS)  # the mushroom cloud
        for i in range(10):  # fire everywhere it went off
            p = c + vec_from_angle(math.tau * i / 10 + random.uniform(-0.2, 0.2), radius * random.uniform(0.25, 0.75))
            run.hazards.append(Hazard(p, 52, 26 * self.ride_m, 4.0, "player", "fire", (255, 120, 40), src=self))
        run.sound.play("explode", pos=c)
        run.schedule(0.12, lambda: run.sound.play("explode", 0.0, c))
        self.inv = max(self.inv, 0.5)  # a moment to land
        ej = AB.val(self, "ride_eject")
        if ej:  # Eject!
            self.barrier += ej

    def draw_ride(self, surf, x, y):
        """The nuke under his feet while he rides it, pointing where he flies (he is drawn on top of it): a white
        bomb with a radiation sign, red fins and nose."""
        d = self.vel.normalize() if self.vel.length_squared() > 1 else vec_from_angle(self.aim)
        c = V(x, y + 12)
        tail, nose = c - d * 62, c + d * 62
        side = V(-d.y, d.x)
        flame = tail - d * (22 + random.uniform(0, 16))
        pygame.draw.circle(surf, (255, 120, 30), (int(flame.x), int(flame.y)), 13)
        pygame.draw.circle(surf, (255, 230, 140), (int(tail.x - d.x * 8), int(tail.y - d.y * 8)), 9)
        for k in (1, -1):  # fins
            pygame.draw.polygon(surf, (30, 20, 20), [tail + d * 22, tail - d * 6 + side * 24 * k, tail + d * 4])
            pygame.draw.polygon(surf, (200, 50, 40), [tail + d * 19, tail - d * 3 + side * 20 * k, tail + d * 6])
        pygame.draw.line(surf, (30, 30, 34), tail, nose, 30)
        pygame.draw.line(surf, (226, 228, 232), tail, nose, 24)
        pygame.draw.line(surf, (255, 255, 255), tail + side * 5, nose + side * 5, 4)
        pygame.draw.circle(surf, (30, 20, 20), (int(nose.x), int(nose.y)), 15)
        pygame.draw.circle(surf, (220, 60, 50), (int(nose.x), int(nose.y)), 13)
        mid = (tail + nose) / 2  # the radiation sign: yellow disc, three black blades, a black hub
        pygame.draw.circle(surf, (30, 30, 34), (int(mid.x), int(mid.y)), 12)
        pygame.draw.circle(surf, (255, 214, 40), (int(mid.x), int(mid.y)), 11)
        base = math.atan2(d.y, d.x)
        for b in range(3):
            a0 = base + b * math.tau / 3
            pts = [(mid.x, mid.y)] + [(mid.x + math.cos(a0 + t / 6 * 1.05) * 10, mid.y + math.sin(a0 + t / 6 * 1.05) * 10)
                                      for t in range(7)]
            pygame.draw.polygon(surf, (30, 30, 34), pts)
        pygame.draw.circle(surf, (255, 214, 40), (int(mid.x), int(mid.y)), 4)
        pygame.draw.circle(surf, (30, 30, 34), (int(mid.x), int(mid.y)), 2)

    def draw_gun(self, surf, x, y):
        """The weapon's own model in the hand: kicks back a little on every shot, tips up while reloading."""
        from .guns import gun_image_at, GUN_LEN
        w = self.weapon
        ang = self.aim
        kick = 0.0
        if w.d.get("melee"):  # the rapier in the hand; while a swing is on screen the swing draws the sweeping blade
            if not getattr(self, "swinging", False):
                from .entities import draw_rapier
                draw_rapier(surf, x, y - 12, ang)
            return
        if getattr(w, "reload_t", 0) > 0:
            ang += -0.6 if math.cos(ang) >= 0 else 0.6
        elif getattr(w, "cool", 0) > 0:
            kick = max(0.0, min(1.0, w.cool / max(0.05, w.d.get("delay", 0.3)))) * 6
        length = GUN_LEN.get(w.id, 44)
        img = gun_image_at(w.id, length, ang)
        grip = V(x, y - 12) + vec_from_angle(self.aim, 16 - kick)
        surf.blit(img, img.get_rect(center=grip + vec_from_angle(ang, length * 0.25)))
        if kick > 4.2:  # just fired: a muzzle flash in the weapon's colour
            tip = grip + vec_from_angle(ang, length * 0.78)
            col = w.d.get("color", (255, 220, 120))
            r = 4 + (kick - 4.2) * 2.2
            from . import fx as FXM
            if FXM.GLOW:  # (Settings > Game > Glow effects)
                g = FXM.halo(col, r * 5)
                g.set_alpha(int(110 + 40 * (kick - 4.2)))
                surf.blit(g, g.get_rect(center=(int(tip.x), int(tip.y))))
            pygame.draw.circle(surf, col, tip, r + 2)
            pygame.draw.circle(surf, (255, 250, 220), tip, max(2, r - 1))

    def draw_tag(self, surf, off, assets, speaking=False):
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        f = assets.font(20, True)
        from .i18n import verbatim
        with verbatim():  # a player's name is drawn as they typed it
            r = draw_text(surf, f, self.name, (x, y - self.height - 4), self.color, "midbottom")
        if speaking:
            cx, cy = r.right + 10, r.centery
            pygame.draw.circle(surf, (120, 255, 140), (cx, cy), 6)
            pygame.draw.arc(surf, (120, 255, 140), (cx - 2, cy - 10, 16, 20), -1.0, 1.0, 2)
        if not self.downed:
            w = 46
            bx, by = int(x - w / 2), int(y - self.height - 2)
            pygame.draw.rect(surf, (30, 0, 0), (bx - 1, by - 1, w + 2, 6))
            pygame.draw.rect(surf, (90, 220, 110), (bx, by, int(w * max(0, self.hp) / self.max_hp), 4))
