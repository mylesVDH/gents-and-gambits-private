"""Enemy AI (Isaac / Gungeon style behaviours), elites (RoR2 affixes) and bosses (Hades style patterns)."""
import math
import random
import pygame
from .settings import ROOM
from .util import V, vec_from_angle, angle_to, keep_in_room, circle_rect_resolve, random_room_point
from .entities import Hazard, Beam, Bullet
from . import content as C

E_BULLET = (255, 60, 110)


TEMPO_EXEMPT = ("boss:celestial", "boss:ali_final")
BOSS_LAND_R = 135  # Mario's and David Mario's jumps hit this far from where they land (the red circle)
BOSS_HP_EASE = 0.8 * 1.3    # regular bosses' HP: was x0.8, now 30% more on top (1.04)
BOSS_DMG_EASE = 0.8 * 0.85  # regular bosses' damage: was x0.8, now 15% less on top (0.68)

# ---------------------------------------------------------------- resistance
# Every enemy and boss blocks a share of each hit (RES %). Ali's final and The Celestial also never lose more than a
# few percent of their max HP to a single hit (damage past that only counts HIT_OVERFLOW); regular bosses are held
# back by the per-second cap in run.py instead.
RES_CAP = 60
# Regular bosses have no per-hit cap any more (it was 8%): with the per-second cap (run.BOSS_RATE) it never mattered
# (1 grey number in ~6000 boss hits, measured with real late builds). Ali's final and The Celestial keep theirs.
HIT_CAP = None
HIT_CAP_KEY = {"boss:ali_final": 0.05, "boss:celestial": 0.06}
HIT_OVERFLOW = 0.10
RES_PER_FLOOR, RES_ELITE, RES_LOOP = 2, 15, 5


def base_resist(key, hp=0, floor_idx=0, elite=False, minion=False, loop=0, final=False):
    """RES % for an enemy or boss.
        enemies   0% (under 55 HP), 10% (55-89 HP), 20% (90+ HP); +2% per floor, +15% elite, -10% minion
        bosses    20% + 3% per floor (+8% for a floor's last boss); The Celestial 25%; Ali's final 40%
        +5% per loop, at most 60%."""
    if key == "boss:ali_final":
        r = 40
    elif key == "boss:celestial":
        r = 25
    elif key.startswith("boss:"):
        r = 20 + 3 * floor_idx + (8 if final else 0)
    else:
        r = (20 if hp >= 90 else 10 if hp >= 55 else 0) + RES_PER_FLOOR * floor_idx
        if elite:
            r += RES_ELITE
        if minion:
            r = max(0, r - 10)
    return int(min(RES_CAP, r + RES_LOOP * loop))


def resistance(e, run):
    """An enemy's RES %, worked out once."""
    r = getattr(e, "resist", None)
    if r is None:
        bd = getattr(e, "bd", None) or {}
        r = e.resist = base_resist(e.key, (getattr(e, "d", None) or {}).get("hp", 0), getattr(run, "floor_idx", 0),
                                   bool(getattr(e, "elite", None)), getattr(e, "minion", False),
                                   getattr(run, "loop", 0), bool(bd.get("final")))
    return r


def draw_res_shield(surf, cx, cy, s, col):
    """A small heater shield, the RES icon."""
    pts = [(cx - s, cy - s), (cx + s, cy - s), (cx + s, cy + s * 0.2), (cx, cy + s * 1.3), (cx - s, cy + s * 0.2)]
    pygame.draw.polygon(surf, (15, 12, 22), [(px + (1 if px > cx else -1), py + 1) for px, py in pts])
    pygame.draw.polygon(surf, col, pts)
    pygame.draw.line(surf, (255, 255, 255), (cx - s + 2, cy - s + 2), (cx - s + 2, cy), 1)


def hit_cap(e):
    """The most of its max HP a boss can lose to one hit (None for normal enemies)."""
    if not e.boss:
        return None
    return HIT_CAP_KEY.get(e.key, HIT_CAP)


# A boss deep in the run is at least as tough as a floor-3 boss: bosses from early floors also turn up later (Vault
# guards, Maikel-Blaas and the Dealer in the Ball Room) and their own base HP made them a few seconds' work there.
BOSS_MIN_HP = {2: 2300, 3: 2300, 4: 2300, 5: 2300}


# the floor map: how far an enemy sees (it needs a clear line too), how far it chases out of its room, and how close a
# player must be for it to be simulated at all
DETECT = 380
DETECT_RANGED = 460
LEASH = 700
AWAKE = 1920
RANGED_AI = {"shooter", "spreader", "sniper", "ring", "turret", "bomber", "poisoner", "healer", "summoner"}


class Enemy:
    boss = False
    # The weak stage (bosses only): while weak_t > 0 the boss takes full damage (see run.GUARD_MULT), starts no attack
    # and has no contact damage. weak_word is the big word over it; the co-op snapshot carries both.
    weak_t = 0.0
    weak_word = ""
    weak_trigger = None

    def go_weak(self, run, secs, word):
        """Put this boss into its weak stage for `secs` seconds: its current attack is over, it stops, and it takes
        full damage until the time is up."""
        self.weak_t = float(secs)
        self.weak_word = word
        self.gen = self.gen2 = None
        self.tell_t = 0.0
        self.vel = V()
        self.state = "idle"
        self.alpha = 255
        run.fx.ring(self.pos, self.radius * 2.2, (255, 215, 90), 0.5)
        run.fx.burst(self.pos + V(0, -self.height * 0.5), (255, 230, 120), 16, 220, 0.6, 4)
        run.fx.add_shake(6)
        run.sound.play("weak", 0.1, self.pos)

    def weak_tick(self, dt, run):
        if self.weak_t > 0:
            self.weak_t -= dt
            if self.weak_t <= 0:
                self.weak_t, self.weak_word = 0.0, ""
                self.wait = max(getattr(self, "wait", 0.0), 0.7)  # a breath before the next attack
                run.fx.ring(self.pos, self.radius * 1.4, (255, 255, 255), 0.3)

    def draw_weak(self, surf, off, rect, img, assets):
        """A weak boss: a gold outline on its sprite, stars circling its head and its word over it (also on a
        co-op guest's screen: the snapshot carries weak_t and weak_word)."""
        if self.weak_t <= 0:
            return
        tick = pygame.time.get_ticks() / 1000.0
        try:
            pts = pygame.mask.from_surface(img, 90).outline(2)
        except (pygame.error, ValueError):
            pts = []
        if len(pts) > 2:
            pulse = 190 + int(65 * math.sin(tick * 9))
            pygame.draw.lines(surf, (255, pulse, 60), True, [(rect.x + px, rect.y + py) for px, py in pts], 3)
        cx, cy = rect.centerx, rect.top + 6
        for i in range(3):
            a = tick * 3.2 + i * math.tau / 3
            sx, sy = cx + math.cos(a) * rect.w * 0.3, cy + math.sin(a) * 9
            star = []
            for j in range(10):
                rr = 9 if j % 2 == 0 else 4
                aa = tick * 2 + j * math.pi / 5
                star.append((sx + math.cos(aa) * rr, sy + math.sin(aa) * rr))
            pygame.draw.polygon(surf, (255, 225, 80), star)
            pygame.draw.polygon(surf, (150, 100, 20), star, 1)
        if self.weak_word:
            f = assets.font(34, True)
            col = (255, 235, 120)
            word = f.render(self.weak_word, True, col)
            sh = f.render(self.weak_word, True, (0, 0, 0))
            wx, wy = cx - word.get_width() // 2, rect.top - 40 - int(4 * math.sin(tick * 6))
            surf.blit(sh, (wx + 2, wy + 2))
            surf.blit(word, (wx, wy))

    def __init__(self, run, eid, pos, elite=None, scale=1.0, minion=False):
        d = C.ENEMIES[eid]
        self.run = run
        self.nid = run.next_id()
        self.key = ("boss:" + eid[6:]) if eid.startswith("_boss_") else "enemy:" + eid
        self.eid = eid
        self.d = d
        self.name = d["name"]
        self.sprite = d["sprite"]
        self.ai = d["ai"]
        self.pos = V(pos)
        self.vel = V()
        self.knock = V()
        self.scale = scale
        self.minion = minion
        self.elite = elite
        fd = getattr(run, "floor_def", None) or {}  # mob_hp / mob_dmg: a floor's regular enemies only (bosses
        hp = d["hp"] * 1.5 * run.hp_mult() * scale * run.coop_hp_scale() * fd.get("mob_hp", 1.0)  # set their own)
        self.dmg = d["dmg"] * run.dmg_mult() * fd.get("mob_dmg", 1.0)
        self.height = d["height"] * (0.6 + 0.4 * scale)
        self.speed = d["speed"] * (1.15 if scale < 1 else 1.0)
        self.gold = d.get("gold", 1) * (0.3 if minion else 1)
        if elite:
            hp *= 3.2
            self.dmg *= 1.4
            self.height *= 1.18
            self.gold *= 4
        self.hp = self.max_hp = hp
        self.radius = self.height * 0.36
        self.elite_shield = hp * 0.5 if elite == "overloading" else 0
        self.max_elite_shield = self.elite_shield
        self.since_hit = 9.0
        self.spawn_t = 0.75
        self.active = False
        self.dead = False
        self.flash = 0.0
        self.burn_t = 0.0
        self.burn_dps = 0.0
        self.burn_tick = 0.0
        self.chill_t = 0.0
        self.marked_t = 0.0  # Marked (Ali's Piercing Beam card): takes marked_mult x damage while this runs
        self.marked_mult = 1.0
        self.stun_t = 0.0
        self.state = "idle"
        self.st = 0.0  # state timer
        self.shoot_t = random.uniform(0.8, 2.0)
        self.t = random.uniform(0, 10)
        self.spin = random.uniform(0, math.tau)
        self.target = V(pos)
        self.facing = 1
        self.alpha = 255
        self.elite_t = 0.0
        self.lock_ang = 0.0
        self.minions = []
        # the floor map: an enemy placed with its room patrols it until it spots someone (nest None: always fighting)
        self.nest = None
        self.mode = "alert"     # patrol | alert | return
        self.carry = None       # (kind, ident) of the room's single reward it drops (a weapon, a key, a blank)
        self.drop_share = []    # [(pickup kind, value)]: its share of the room's reward
        self.woken = True
        self.patrol_pause = 0.0
        self.stuck_t = 0.0
        self._mults = (run.hp_mult(), run.dmg_mult()) if hasattr(run, "hp_mult") else None

    # -------------------------------------------------------------- the floor map: patrol, spot, chase, go home
    def detect_range(self):
        return self.d.get("detect", DETECT_RANGED if self.ai in RANGED_AI else DETECT)

    def wake(self, run):
        """First time anyone comes near: its HP / damage follow the depth reached now (bosses beaten on the floor)."""
        self.woken = True
        if self._mults and hasattr(run, "hp_mult"):
            kh = run.hp_mult() / max(1e-6, self._mults[0])
            kd = run.dmg_mult() / max(1e-6, self._mults[1])
            self.hp *= kh
            self.max_hp *= kh
            self.elite_shield *= kh
            self.max_elite_shield *= kh
            self.dmg *= kd
        run.emit("seen", None, key=self.key)

    def alert(self, run):
        """It spotted someone (or was hit): it and every awake enemy of its room join the fight."""
        if self.mode == "return":
            return
        self.mode = "alert"
        if self.nest is None:
            return
        for e in run.enemies:
            if e is not self and not e.dead and e.nest is self.nest and e.mode == "patrol" and e.woken:
                e.mode = "alert"

    def can_see(self, run):
        """A clear line to whoever it is after (checked ~5x a second). On the map, nothing attacks blind."""
        lv = getattr(run, "level", None)
        if lv is None or type(run.room).__name__ != "Level" or getattr(run, "arena", None) is not None:
            return True
        t = getattr(self, "_see_t", 0.0) - 1 / 60
        if t > 0 and hasattr(self, "_sees"):
            self._see_t = t
            return self._sees
        tgt = self.tpos()
        self._sees = self.pos.distance_to(tgt) < 1300 and lv.line_clear(self.pos, tgt)
        self._see_t = 0.2
        return self._sees

    def chase(self, dt, run):
        """After someone it can't see: walk the way round the walls toward them."""
        d = run.flow_dir(self.pos, self.radius * 0.8) if hasattr(run, "flow_dir") else None
        if d is None:
            to = self.tpos() - self.pos
            d = to.normalize() * 0.4 if to.length_squared() > 1 else V()
        self.vel = d * self.speed
        if self.state not in ("idle", "chase"):
            self.state, self.st = "idle", 0.0  # a wind-up or a volley does not carry on round the corner

    def check_leash(self, run):
        """Chased too far from its room: give up and walk home."""
        h = self.nest.rect
        if not h.inflate(2 * self.d.get("leash", LEASH), 2 * self.d.get("leash", LEASH)).collidepoint(self.pos):
            self.mode = "return"
            self.stuck_t = 0.0

    def calm_move(self, dt, run):
        """Patrol its room (and watch for players), or walk home after a chase."""
        lv = getattr(run, "level", None)
        if self.mode == "return":
            if self.nest.rect.inflate(-30, -30).collidepoint(self.pos):
                self.mode = "patrol"
                self.target = V(self.pos)
                return
            d = lv.home_flow(self.nest).steer(self.pos, self.radius * 0.8) if lv is not None else None
            if d is None:
                self.stuck_t += dt
                if self.stuck_t > 1.0 and lv is not None:  # no way back: it slips home
                    self.pos = lv.free_point(self.nest.rect.inflate(-60, -60), 30)
                    self.mode = "patrol"
                self.vel *= 0.8
                return
            self.vel = d * max(140.0, self.speed * 1.2)  # back home briskly
            return
        # patrol
        for p in run.alive_players():
            dist = p.pos.distance_to(self.pos)
            if dist < self.detect_range() and (lv is None or lv.line_clear(self.pos, p.pos)):
                self.alert(run)
                return
        if self.patrol_pause > 0:
            self.patrol_pause -= dt
            self.vel *= 0.8
            return
        to = self.target - self.pos
        if to.length() < 24 or self.stuck_t > 1.5 or not self.nest.rect.collidepoint(self.target):
            self.stuck_t = 0.0
            self.patrol_pause = random.uniform(0.5, 2.0)
            if lv is not None:
                self.target = lv.free_point(self.nest.rect.inflate(-80, -80), max(20, int(self.radius)))
            self.vel = V()
            return
        last = getattr(self, "_last_pos", None)
        if last is not None and last.distance_to(self.pos) < self.speed * 0.15 * dt:
            self.stuck_t += dt  # walking into furniture: pick another spot soon
        self._last_pos = V(self.pos)
        self.vel = to.normalize() * self.speed * 0.6

    # -------------------------------------------------------------- helpers
    def tpos(self):
        return self.run.target_pos(self.pos)

    def dist(self):
        return self.pos.distance_to(self.tpos())

    def aim(self, lead=0.0, speed=280):
        """Angle to the target; with lead > 0 it predicts where a moving player will be."""
        tgt = V(self.tpos())
        p = self.run.target_player(self.pos)
        if lead > 0 and p is not None and random.random() < lead:
            t = self.pos.distance_to(tgt) / max(1, speed * self.run.enemy_bullet_speed())
            tgt = tgt + p.vel * min(0.9, t)
        return angle_to(self.pos, tgt)

    def shoot(self, ang, speed=260, size=8, dmg=None, **kw):
        run = self.run
        sp = speed * run.enemy_bullet_speed()
        b = Bullet(self.pos + V(0, -self.height * 0.35), vec_from_angle(ang, sp), dmg or self.dmg, "enemy",
                   kw.pop("color", E_BULLET), size, 1600, **kw)
        if self.elite == "glacial" or self.ai == "frostshooter":
            b.chill = 1
            b.color = (140, 220, 255)
        run.bullets.append(b)
        return b

    def ring(self, n, speed=200, offset=0.0, **kw):
        for i in range(n):
            self.shoot(offset + math.tau * i / n, speed, **kw)

    def fan(self, n, spread_deg, speed=260, ang=None, **kw):
        ang = self.aim() if ang is None else ang
        if n == 1:
            self.shoot(ang, speed, **kw)
            return
        sp = math.radians(spread_deg)
        for i in range(n):
            self.shoot(ang - sp / 2 + sp * i / (n - 1), speed, **kw)

    def steer(self, desired_vel, dt, rate=8.0):
        self.vel += (desired_vel * self.run.quests.mod("enemy_speed") - self.vel) * min(1.0, rate * dt)

    def keep_range(self, near, far):
        d = self.tpos() - self.pos
        dist = d.length()
        if dist < 1:
            return V()
        n = d / dist
        if dist > far:
            return n * self.speed
        if dist < near:
            return -n * self.speed
        perp = V(-n.y, n.x) * (1 if int(self.t / 2.5) % 2 == 0 else -1)
        return perp * self.speed * 0.6

    # ---------------------------------------------------------------- update
    def update(self, dt, run):
        if self.spawn_t > 0:
            self.spawn_t -= dt
            if self.spawn_t <= 0:
                self.active = True
                run.fx.burst(self.pos, (255, 255, 255), 12, 180)
                run.emit("seen", None, key=self.key)
            return
        self.t += dt
        self.flash -= dt
        self.since_hit += dt
        if self.weak_t > 0:
            self.weak_tick(dt, run)
        if self.burn_t > 0:
            self.burn_t -= dt
            self.burn_tick -= dt
            if self.burn_tick <= 0:
                self.burn_tick = 0.33
                run.damage_enemy(self, self.burn_dps * 0.33, color=(255, 140, 50), proc=0.0, quiet=True,
                                 dot=True)
                run.fx.trail(self.pos + V(random.uniform(-10, 10), -self.height * 0.5), (255, 140, 40), 5, 0.4)
            if self.dead:
                return
        self.chill_t = max(0.0, self.chill_t - dt)
        if self.marked_t > 0:
            self.marked_t -= dt
            if self.marked_t <= 0:
                self.marked_t, self.marked_mult = 0.0, 1.0
        if self.elite_shield < self.max_elite_shield and self.since_hit > 3:
            self.elite_shield = min(self.max_elite_shield, self.elite_shield + self.max_elite_shield * 0.3 * dt)
        slow = 0.55 if self.chill_t > 0 else 1.0
        if getattr(self, "haste", 0) > 0:  # rallied by a David
            self.haste -= dt
            slow *= 1.35
        if self.stun_t > 0:
            self.stun_t -= dt
            self.vel *= 0.8
        else:
            # co-op tempo: enemies and regular bosses act faster with more players (not The Celestial or Ali's
            # final: their attack timings are choreographed)
            tempo = run.coop_tempo() if hasattr(run, "coop_tempo") and self.key not in TEMPO_EXEMPT else 1.0
            if self.elite == "swift":
                tempo *= 1.3
            if self.mode == "alert" or self.nest is None:
                if self.nest is not None and not self.boss and not self.can_see(run):
                    self.chase(dt * slow * tempo, run)  # no attacks over walls: find a way round first
                else:
                    self.think(dt * slow * tempo, run)
                    self.elite_update(dt, run)
                    self.route_around(run)
                if self.nest is not None:
                    self.check_leash(run)
            else:
                self.calm_move(dt * slow, run)
        step = (self.vel * slow + self.knock) * dt
        self.knock *= max(0.0, 1 - 9 * dt)
        solid = self.ai != "ghost" and self.ai not in _PHASE_AI and not self.boss
        walls = self.walls_near(run, step.length() + 40, solid)
        # move in pieces no longer than half the body, so a hard knockback can't carry it through a thin wall
        n = 1 if not solid else min(6, max(1, int(step.length() / max(8.0, self.radius * 0.5)) + 1))
        for _ in range(n):
            self.pos += step / n
            if solid:
                for o in walls:
                    circle_rect_resolve(self.pos, self.radius * 0.8, o)
        if not solid:
            # ghosts / phasing enemies may drift through walls (bosses ignore them), but none stays inside one:
            # walls stop bullets, so an enemy parked in a wall can't be hit. Out after 0.4 s (bosses at once).
            stuck = [o for o in walls if o.collidepoint(self.pos)]
            self.wall_t = (getattr(self, "wall_t", 0.0) + dt) if stuck else 0.0
            if stuck and (self.boss or self.wall_t > 0.4 or self.vel.length() < 60):
                lv = getattr(run, "level", None)
                if lv is not None and type(run.room).__name__ == "Level":  # map walls can be thick: nearest free spot
                    self.pos = run.free_spot(self.pos, int(self.radius * 0.8) + 2)
                else:
                    self._leave_walls(stuck, walls)
                self.wall_t = 0.0
        keep_in_room(self.pos, self.radius * 0.8)
        if abs(self.vel.x) > 5:
            self.facing = 1 if self.vel.x > 0 else -1
        # contact damage
        if self.contact_enabled():
            for p in run.alive_players():
                if self.pos.distance_to(p.pos) < self.radius + p.radius:
                    if p.hurt(self.dmg, run) and self.elite == "gilded" and p.gold > 0:
                        p.gold = max(0, p.gold - 3)

    def walls_near(self, run, reach=40, walker=True):
        """The solid rects round this enemy (walls; pits too when walker)."""
        if hasattr(run, "solids"):
            r = int(reach + self.radius + 8)
            return run.solids(pygame.Rect(int(self.pos.x) - r, int(self.pos.y) - r, 2 * r, 2 * r), walker)
        return run.room.obstacles + getattr(run.room, "pits", []) if walker else run.room.obstacles

    def area(self, run):
        """Where this enemy is allowed to pick spots: the locked arena, else its home room."""
        home = getattr(self, "nest", None)
        if getattr(run, "arena", None) is None and home is not None:
            return home.rect
        return ROOM

    def room_point(self, run, margin=60, avoid=None, avoid_dist=0, pits=False):
        """A free spot in this enemy's area (its room on the map, the arena in a fight)."""
        lv = getattr(run, "level", None)
        if lv is not None and type(run.room).__name__ == "Level":
            return lv.free_point(self.area(run).inflate(-margin, -margin), 30, avoid, avoid_dist)
        obs = run.room.obstacles + (getattr(run.room, "pits", []) if pits else [])
        return random_room_point(margin, avoid, avoid_dist, obs)

    def _leave_walls(self, stuck, walls):
        """Step out of the walls it is inside, to the nearest spot clear of ALL of them: with two touching walls,
        pushing out of one lands inside the other, so try every side of every wall it overlaps."""
        best, bd = None, 1e9
        r = self.radius * 0.8
        inner = ROOM.inflate(-2 * r, -2 * r)  # keep_in_room clamps to this, so a spot outside it would land back inside
        for o in stuck:
            for c in (V(o.left - 1, self.pos.y), V(o.right + 1, self.pos.y),
                      V(self.pos.x, o.top - 1), V(self.pos.x, o.bottom + 1)):
                if not inner.collidepoint(c) or any(w.collidepoint(c) for w in walls):
                    continue
                d = c.distance_squared_to(self.pos)
                if d < bd:
                    best, bd = c, d
        if best is not None:
            self.pos.update(best)
        else:
            for o in stuck:
                circle_rect_resolve(self.pos, 1.0, o)

    def route_around(self, run):
        """Heading for a player with a wall / desk in the way: follow the room's distance field round it instead of
        pushing into the wall."""
        if self.boss or self.ai == "ghost" or self.ai in _PHASE_AI or self.vel.length_squared() < 400:
            return
        tgt = self.tpos()
        lv = getattr(run, "level", None)
        if lv is not None and type(run.room).__name__ == "Level":
            if self.pos.distance_to(tgt) < 900 and lv.body_clear(self.pos, tgt, self.radius * 0.8):
                return
            d = run.flow_dir(self.pos, self.radius * 0.8)
            if d is not None:
                self.vel = d * self.vel.length()
            return
        obs = run.room.obstacles + getattr(run.room, "pits", [])
        if not obs:
            return
        if (tgt - self.pos).dot(self.vel) <= 0 or not any(o.clipline(self.pos, tgt) for o in obs):
            return
        d = run.flow_dir(self.pos) if hasattr(run, "flow_dir") else None
        if d is not None:
            self.vel = d * self.vel.length()

    def contact_enabled(self):
        if self.ai in _NO_CONTACT_AI:
            return False  # they only hurt through their blast / bullets
        return self.state != "air" and self.alpha > 120

    def elite_update(self, dt, run):
        if not self.elite:
            return
        self.elite_t -= dt
        if self.elite_t > 0:
            return
        if self.elite == "blazing":
            self.elite_t = 0.45
            run.hazards.append(Hazard(self.pos, 26, 12 * run.dmg_mult(), 2.5, "enemy", "fire", (255, 100, 40)))
        elif self.elite == "malachite":
            self.elite_t = 2.6
            self.ring(6, 150, self.t, color=(70, 220, 120), size=9)
        else:
            self.elite_t = 99

    # ------------------------------------------------------------------- AI
    def think(self, dt, run):
        getattr(self, "ai_" + self.ai, self.ai_chaser)(dt, run)

    def ai_chaser(self, dt, run):
        d = self.tpos() - self.pos
        if d.length() > 1:
            self.steer(d.normalize() * self.speed, dt)

    def ai_brute(self, dt, run):
        if self.state == "idle":
            self.ai_chaser(dt, run)
            self.st += dt
            if self.st > 3.5 and self.dist() < 380:
                self.state, self.st = "windup", 0.0
        elif self.state == "windup":
            self.vel *= 0.85
            self.st += dt
            self.lock_ang = self.aim()
            if self.st > 0.6:
                self.state, self.st = "charge", 0.0
        elif self.state == "charge":
            self.vel = vec_from_angle(self.lock_ang, self.speed * 4.2)
            self.st += dt
            if self.st > 0.45:
                self.state, self.st = "idle", 0.0
                self.ring(8, 180)

    def ai_shooter(self, dt, run):
        self.steer(self.keep_range(220, 330), dt)
        self.shoot_t -= dt
        if self.shoot_t <= 0:
            self.shoot_t = random.uniform(1.2, 1.8)
            self.shoot(self.aim(0.5 + 0.3 * bool(self.elite), 290), 290)
            run.sound.play("enemy_shot", 0.05, self.pos)

    ai_frostshooter = ai_shooter

    def ai_spreader(self, dt, run):
        self.steer(self.keep_range(200, 320), dt)
        self.shoot_t -= dt
        if self.shoot_t <= 0:
            self.shoot_t = random.uniform(2.0, 2.6)
            self.fan(5, 50, 250)
            run.sound.play("enemy_shot", 0.05, self.pos)

    def ai_sniper(self, dt, run):
        if self.state == "idle":
            self.steer(self.keep_range(380, 520), dt)
            self.shoot_t -= dt
            if self.shoot_t <= 0:
                self.state, self.st = "aim", 0.0
        elif self.state == "aim":
            self.vel *= 0.8
            self.st += dt
            if self.st < 0.65:
                self.lock_ang = self.aim(0.6, 720)
            if self.st > 0.9:
                self.shoot(self.lock_ang, 720, size=7, dmg=self.dmg * 1.4)
                run.sound.play("enemy_shot", 0.03, self.pos)
                self.state, self.shoot_t = "idle", random.uniform(2.4, 3.2)

    def ai_ring(self, dt, run):
        if self.st <= 0:
            self.st = random.uniform(1.0, 2.0)
            self.target = self.room_point(run, 80, self.tpos(), 150)
        self.st -= dt
        d = self.target - self.pos
        if d.length() > 10:
            self.steer(d.normalize() * self.speed, dt)
        self.shoot_t -= dt
        if self.shoot_t <= 0:
            self.shoot_t = random.uniform(2.4, 3.0)
            self.ring(12 if self.elite else 10, 190, self.t)
            run.sound.play("enemy_shot", 0.05, self.pos)

    def ai_turret(self, dt, run):
        self.vel *= 0.5
        self.st += dt
        cycle = self.st % 4.0
        if cycle < 2.4:
            self.shoot_t -= dt
            if self.shoot_t <= 0:
                self.shoot_t = 0.13
                self.spin += 0.33
                self.shoot(self.spin, 190)
                self.shoot(self.spin + math.pi, 190)

    def ai_charger(self, dt, run):
        if self.state == "idle":
            self.ai_chaser(dt, run)
            self.shoot_t -= dt
            if self.shoot_t <= 0 and self.dist() < 400:
                self.state, self.st = "windup", 0.0
        elif self.state == "windup":
            self.vel *= 0.8
            self.st += dt
            self.lock_ang = self.aim()
            if self.st > 0.5:
                self.state, self.st = "charge", 0.0
        elif self.state == "charge":
            self.vel = vec_from_angle(self.lock_ang, 560)
            self.st += dt
            if self.st > 0.55:
                self.state, self.shoot_t = "idle", random.uniform(1.8, 2.6)

    def ai_jumper(self, dt, run):
        if self.state == "idle":
            self.vel *= 0.85
            self.st += dt
            if self.st > 1.1:
                self.state, self.st = "windup", 0.0
        elif self.state == "windup":
            self.st += dt
            if self.st > 0.35:
                self.state, self.st = "air", 0.0
                self.jump_from = V(self.pos)
                tgt = V(self.tpos())
                if tgt.distance_to(self.pos) > 320:
                    tgt = self.pos + (tgt - self.pos).normalize() * 320
                self.jump_to = tgt
        elif self.state == "air":
            self.st += dt
            k = min(1.0, self.st / 0.55)
            self.pos = self.jump_from.lerp(self.jump_to, k)
            self.vel = V()
            if k >= 1:
                self.state, self.st = "idle", 0.0
                self.ring(8, 200, random.uniform(0, 1))
                run.fx.ring(self.pos, 70, (255, 255, 255), 0.25)
                run.fx.add_shake(2)

    def jump_offset(self):
        if self.state == "air":
            k = min(1.0, self.st / 0.55)
            return -math.sin(k * math.pi) * 90
        return 0

    ai_splitter = ai_chaser

    def ai_ghost(self, dt, run):
        self.ai_chaser(dt, run)
        self.alpha = int(70 + 185 * abs(math.sin(self.t * 1.4)))

    def ai_teleporter(self, dt, run):
        self.vel *= 0.8
        self.st += dt
        if self.state == "idle":
            if self.st > 2.2:
                self.state, self.st = "out", 0.0
        elif self.state == "out":
            self.alpha = int(255 * max(0.0, 1 - self.st / 0.3))
            if self.st > 0.3:
                self.pos = self.room_point(run, 70, self.tpos(), 220)
                self.state, self.st = "in", 0.0
        elif self.state == "in":
            self.alpha = int(255 * min(1.0, self.st / 0.3))
            if self.st > 0.35:
                self.state, self.st = "fire", 0.0
                self.shoot_t = 0
                self.burst = 3
        elif self.state == "fire":
            self.alpha = 255
            self.shoot_t -= dt
            if self.shoot_t <= 0 and self.burst > 0:
                self.burst -= 1
                self.shoot_t = 0.14
                self.shoot(self.aim(0.5, 300), 300)
                run.sound.play("enemy_shot", 0.05, self.pos)
            if self.burst <= 0:
                self.state, self.st = "idle", 0.0

    def contact_alpha_ok(self):
        return self.alpha > 120

    def ai_healer(self, dt, run):
        self.steer(self.keep_range(320, 420), dt)
        self.st += dt
        if self.st > 3.5:
            self.st = 0
            for e in run.enemies:
                if e is not self and e.active and not e.dead and not e.boss and e.pos.distance_to(self.pos) < 280:
                    e.hp = min(e.max_hp, e.hp + e.max_hp * (0.02 if e.boss else 0.25))
                    run.fx.text(e.pos - V(0, e.height), "+", (120, 255, 140), 30)
                    run.heal_lines.append([V(self.pos), e, 0.4])
        self.shoot_t -= dt
        if self.shoot_t <= 0:
            self.shoot_t = random.uniform(2.2, 2.8)
            self.shoot(self.aim(), 200)

    def ai_summoner(self, dt, run):
        self.steer(self.keep_range(280, 400), dt)
        self.st += dt
        self.minions = [m for m in self.minions if not m.dead]
        if self.st > 4.5 and len(self.minions) < 4:
            self.st = 0
            minion_id = run.floor_def["enemies"][0]
            for _ in range(2):
                p = self.pos + vec_from_angle(random.uniform(0, math.tau), 60)
                m = Enemy(run, minion_id, p, scale=0.65, minion=True)
                m.spawn_t = 0.4
                run.enemies.append(m)
                self.minions.append(m)

    def ai_bomber(self, dt, run):
        if self.state == "idle":
            self.ai_chaser(dt, run)
            if self.dist() < 75:
                self.state, self.st = "fuse", 0.0
        elif self.state == "fuse":
            self.vel *= 0.85
            self.st += dt
            self.flash = 0.05 if int(self.st * 14) % 2 == 0 else 0
            if self.st > 0.55:
                run.explode(self.pos, 110, self.dmg, "enemy", (255, 90, 60))
                self.ring(8, 220)
                run.kill_enemy(self, silent_drops=True)

    def ai_poisoner(self, dt, run):
        self.ai_chaser(dt, run)
        self.st += dt
        if self.st > 0.4:
            self.st = 0
            run.hazards.append(Hazard(self.pos, 26, 10 * run.dmg_mult(), 3.0, "enemy", "poison", (110, 220, 80)))

    def ai_mirror(self, dt, run):
        c = V(ROOM.center)
        mirror = c - (self.tpos() - c)
        d = mirror - self.pos
        if d.length() > 8:
            self.steer(d.normalize() * min(self.speed, d.length() * 4), dt)
        else:
            self.vel *= 0.8
        self.shoot_t -= dt
        if self.shoot_t <= 0:
            self.shoot_t = random.uniform(1.2, 1.6)
            self.fan(3, 20, 280)
            run.sound.play("enemy_shot", 0.05, self.pos)

    def ai_wanderer(self, dt, run):
        if self.st <= 0:
            self.st = random.uniform(0.8, 1.8)
            self.target = self.room_point(run, 60)
        self.st -= dt
        d = self.target - self.pos
        if d.length() > 10:
            self.steer(d.normalize() * self.speed, dt)
        self.shoot_t -= dt
        if self.shoot_t <= 0:
            self.shoot_t = random.uniform(1.2, 2.0)
            for _ in range(random.randint(1, 3)):
                self.shoot(random.uniform(0, math.tau), 200)

    # ------------------------------------------------------------------ death
    def on_death(self, run):
        from .ai_unique import DEATH
        if self.ai in DEATH:
            DEATH[self.ai](self, run)
        if self.ai == "splitter" and not self.minion:
            for i in range(2):
                p = self.pos + V(-25 + 50 * i, 0)
                m = Enemy(run, self.eid, p, scale=0.6, minion=True)
                m.spawn_t = 0.05
                m.knock = V(-300 + 600 * i, random.uniform(-200, 200))
                run.enemies.append(m)
        if self.elite == "brood" and not self.minion and self.ai not in _XDRAW:
            for i in range(2):  # two small, plain copies
                m = Enemy(run, self.eid, self.pos + V(-25 + 50 * i, 0), scale=0.6, minion=True)
                m.spawn_t = 0.05
                m.knock = V(-300 + 600 * i, random.uniform(-200, 200))
                run.enemies.append(m)
        if self.elite == "glacial":
            self.ring(12, 200, color=(140, 220, 255))
        elif self.elite == "overloading":
            run.hazards.append(Hazard(self.pos, 100, 0, 0, "enemy", "bomb", (120, 160, 255), fuse=0.6,
                                      burst=self.dmg * 1.2))

    # ------------------------------------------------------------------- draw
    def draw_aim_line(self, surf, off):
        """A boss winding up: a red line where it is aiming. "lock" = a dash that no longer follows you: the line
        runs to the wall, flashes, and its edges show how wide the dash is, so there is a fair moment to step aside."""
        a = V(self.pos) + V(off)
        if self.state == "lock":
            k = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 45)
            col = (255, int(90 + 140 * k), int(90 + 140 * k))
            d = vec_from_angle(self.lock_ang, 1)
            side = V(-d.y, d.x) * self.radius * 0.9
            for s, w in ((side, 2), (-side, 2), (V(), 4)):
                pygame.draw.line(surf, col, a + s, a + s + d * 1400, w)
        else:
            pygame.draw.line(surf, (255, 90, 90), a, a + vec_from_angle(self.lock_ang, 400), 3)

    def draw(self, surf, off, assets):
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        if self.spawn_t > 0:
            k = 1 - self.spawn_t / 0.75
            r = int(10 + 26 * k)
            pygame.draw.circle(surf, (255, 60, 90), (int(x), int(y)), r, 2)
            pygame.draw.circle(surf, (255, 60, 90), (int(x), int(y)), max(2, r // 3))
            return
        if self.ai in _XDRAW:  # The Void's and The Ball Room's enemies draw themselves
            _XDRAW[self.ai](self, surf, off, assets)
            return
        sh_w = self.radius * 2.2
        pygame.draw.ellipse(surf, (0, 0, 0), (x - sh_w / 2, y + self.radius * 0.4, sh_w, sh_w * 0.3))
        yo = self.jump_offset()
        if self.state in ("windup", "fuse", "aim"):
            x += random.uniform(-2, 2)
        variant, tint = None, None
        if self.flash > 0:
            variant = "flash"
        elif self.elite:
            variant, tint = "tint", C.ELITES[self.elite]["color"]
        elif self.chill_t > 0:
            variant, tint = "tint", (150, 210, 255)
        img = assets.get(self.sprite, self.height, flip=self.facing < 0, variant=variant, tint=tint)
        rect = img.get_rect(midbottom=(x, y + self.radius * 0.6 + yo))
        if self.alpha < 255:
            img.set_alpha(self.alpha)
            surf.blit(img, rect)
            img.set_alpha(255)
        else:
            surf.blit(img, rect)
        if self.weak_t > 0:
            self.draw_weak(surf, off, rect, img, assets)
        if self.elite:
            col = C.ELITES[self.elite]["color"]
            pygame.draw.circle(surf, col, (int(x), int(y + self.radius * 0.5)), int(self.radius * 1.1), 2)
        if self.burn_t > 0:
            pygame.draw.circle(surf, (255, 120, 40), (int(x), int(rect.top + 4)), 4)
        # telegraphs
        if self.state == "aim" and self.ai == "sniper":
            end = self.pos + vec_from_angle(self.lock_ang, 1400)
            col = (255, 60, 60) if self.st > 0.6 else (255, 140, 140)
            pygame.draw.line(surf, col, (x, y - self.height * 0.35), (end.x + off[0], end.y + off[1]), 1)
        if self.boss and self.state in ("windup", "lock") and self.spawn_t <= 0:
            self.draw_aim_line(surf, off)
        if self.state == "windup" and self.ai in ("charger", "brute", "lunger", "pinball", "slasher", "zoomies"):
            end = self.pos + vec_from_angle(self.lock_ang, 220)
            pygame.draw.line(surf, (255, 200, 80), (x, y), (end.x + off[0], end.y + off[1]), 3)
        if self.state == "air":  # where it lands; a boss's circle is exactly what its landing hits
            r = BOSS_LAND_R if self.boss else int(self.radius)
            c = (int(self.jump_to.x + off[0]), int(self.jump_to.y + off[1]))
            if self.boss:
                k = max(0.0, min(1.0, self.st / 0.27))
                g = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
                pygame.draw.circle(g, (255, 60, 60, 30 + int(60 * k)), (r + 2, r + 2), r)
                surf.blit(g, (c[0] - r - 2, c[1] - r - 2))
            pygame.draw.circle(surf, (255, 80, 80), c, r, 2)
        # hp bar
        if not self.boss and (self.hp < self.max_hp or self.elite_shield < self.max_elite_shield):
            w = max(30, int(self.radius * 2))
            bx, by = int(x - w / 2), int(rect.top - 8)
            pygame.draw.rect(surf, (20, 0, 0), (bx - 1, by - 1, w + 2, 6))
            pygame.draw.rect(surf, (230, 50, 60), (bx, by, int(w * max(0, self.hp) / self.max_hp), 4))
            res = getattr(self, "resist", 0) or 0
            if res >= 20:  # armoured: a little shield (gold from 35% RES)
                draw_res_shield(surf, bx - 8, by + 2, 5, (255, 205, 90) if res >= 35 else (190, 200, 220))
            if self.max_elite_shield:
                pygame.draw.rect(surf, (120, 160, 255),
                                 (bx, by - 4, int(w * self.elite_shield / self.max_elite_shield), 3))


# =========================================================================== bosses
class Boss(Enemy):
    boss = True

    def __init__(self, run, bid, pos):
        bd = C.BOSSES[bid]
        self.bd = bd
        self.bid = bid
        # piggy-back on the Enemy initialiser with a fake definition
        C.ENEMIES["_boss_" + bid] = dict(sprite=bd["sprite"], name=bd["name"], ai="boss", hp=bd["hp"],
                                         speed=bd["speed"], dmg=14, height=bd["height"], cost=0, gold=0)
        super().__init__(run, "_boss_" + bid, pos)
        # BOSS_HP_EASE / BOSS_DMG_EASE: every regular boss's HP and damage (not Ali's final or The Celestial, which are
        # their own classes)
        # late floors: regular bosses get the late-floor HP growth twice (late builds melted them at the damage cap)
        late = run.late_hp() if hasattr(run, "late_hp") else 1.0
        base = max(bd["hp"], BOSS_MIN_HP.get(getattr(run, "floor_idx", 0), 0) * (0.5 if bd.get("partner") or
                                                                               bid == "davidmario" else 1.0))
        self.hp = self.max_hp = base * run.hp_mult() * late * (1 + 0.25 * run.loop) * run.coop_boss_scale() * BOSS_HP_EASE
        if bid not in ("celestial", "ali_final"):
            self.hp = self.max_hp = self.hp * run.quests.mod("boss_hp")
        self.dmg = bd.get("dmg", 14) * run.dmg_mult() * BOSS_DMG_EASE
        self.radius = bd["height"] * 0.32
        self.spawn_t = 1.2
        self.attacks = list(bd["attacks"])
        self.gen = None
        self.wait = 1.5
        self.rage = self.RAGE[1]
        self.phase = 1
        self.move_t = 0.0
        self.contact = True
        self.final = bd.get("final", False)
        self.weak_trigger = (bd.get("weak") or {}).get("trigger")
        self.since_weak = 0  # attacks picked since the trigger attack last came
        if bd.get("rage"):  # its own pace per phase (the Blackout's stalker: relentless)
            self.RAGE = dict(bd["rage"])
            self.rage = self.RAGE[1]

    def contact_enabled(self):
        return self.contact and self.alpha > 120 and self.state != "air" and self.weak_t <= 0

    PHASE_AT = (0.66, 0.33)          # phase 2 below 66% HP, phase 3 below 33%
    RAGE = {1: 1.1, 2: 1.35, 3: 1.7}   # how fast it acts in each phase

    def think(self, dt, run):
        """Every regular boss: three phases (each one faster and bigger), a short phase break with a burst, a tell
        and a name card before every attack, and in phase 3 a second attack alongside the first now and then."""
        frac = self.hp / self.max_hp
        ph = 1 + sum(frac < t for t in self.PHASE_AT)
        if ph > self.phase:
            self.enter_phase(ph, run)
        if getattr(self, "break_t", 0) > 0:  # the phase break: he gathers himself, then bursts
            self.break_t -= dt
            self.vel *= 0.8
            if self.break_t <= 0:
                self.phase_burst(run)
            return
        if self.weak_t > 0:  # weak: it stands there (barely moving), starts nothing new
            self.vel *= 0.85
            return
        self.run_gen2(dt, run)
        if self.gen is None:
            if getattr(self, "tell_t", 0) > 0:  # the tell: a short wind-up before the attack
                self.tell_t -= dt * self.rage
                self.vel *= 0.85
                if self.tell_t <= 0:
                    self.state = "idle"
                    self.start_attack(self.tell_atk, run)
                return
            # idle movement between attacks: every boss has its own way of approaching
            from .boss_moves import MOVES
            MOVES.get(self.bd.get("move", "wander"), MOVES["wander"])(self, dt, run)
            self.wait -= dt * self.rage
            if self.wait <= 0:
                atk = self.pick_attack(run)
                self.tell_atk, self.tell_t = atk, 0.45
                self.state = "windup"
                if not self.bd.get("silent"):  # (a stalker gives nothing away)
                    from .boss_moves import attack_name
                    run.fx.text(self.pos - V(0, self.height * 0.75), attack_name(atk), (255, 210, 120), 30, 1.1)
                    run.fx.ring(self.pos, self.radius * 1.6, (255, 210, 120), 0.35)
        else:
            self.move_while_attacking(dt, run)
            self.gen_wait -= dt * self.rage
            while self.gen is not None and self.gen_wait <= 0:
                try:
                    self.gen_wait += next(self.gen)
                except StopIteration:
                    self.gen = None
                    self.wait = random.uniform(0.5, 1.0)
                    self.state = "idle"
                    self.alpha = 255
                    self.contact = True

    def pick_attack(self, run):
        """The next attack: random (never the same twice), but the attack that leads to this boss's weak stage comes
        at least every 3rd attack, so a weak stage turns up every ~15-25 s."""
        choices = [a for a in self.attacks if a != getattr(self, "last_atk", None)] or self.attacks
        trig = self.weak_trigger
        if trig in choices and self.since_weak >= 2:
            atk = trig
        else:
            w = self.bd.get("weights") or {}  # a boss's favourite attacks come up more often (default 1 each)
            atk = random.choices(choices, [w.get(a, 1.0) for a in choices])[0]
        forced = run.options.get("boss_attack")  # cheat menu: attack test
        if forced and hasattr(self, "atk_" + forced):
            atk = forced
        self.since_weak = 0 if atk == trig else self.since_weak + 1
        self.last_atk = atk
        return atk

    ATTACK_MOVE = 0.55  # during an attack that doesn't move him, a boss keeps up his own approach at this speed

    def move_while_attacking(self, dt, run):
        """Bosses used to stand still for every attack: during one that doesn't move him (and outside a wind-up / dash),
        he keeps moving his own way, slower. Not the Dealer: his way of moving is teleporting."""
        from .boss_moves import MOVES, STATIC
        mv = self.bd.get("move", "wander")
        if getattr(self, "cur_atk", None) not in STATIC or self.state != "idle" or mv == "blink":
            return
        sp = self.speed
        self.speed = sp * self.ATTACK_MOVE
        try:
            MOVES.get(mv, MOVES["wander"])(self, dt, run)
        finally:
            self.speed = sp

    def start_attack(self, atk, run):
        self.cur_atk = atk
        self.gen = getattr(self, "atk_" + atk)(run)
        self.gen_wait = 0.0
        # phase 3: now and then a second, stationary attack runs alongside (never in an attack test)
        from .boss_moves import STATIC
        if self.phase >= 2 and getattr(self, "gen2", None) is None and not run.options.get("boss_attack") \
                and random.random() < (self.stack_p3() if self.phase >= 3 else 0.25):
            # (never the weak-stage trigger: as the second attack its ending would cut the first one short)
            extra = [a for a in self.attacks if a != atk and a in STATIC and a != self.weak_trigger]
            if extra:
                self.gen2_atk = random.choice(extra)
                self.gen2 = getattr(self, "atk_" + self.gen2_atk)(run)
                self.gen2_wait = 0.5

    def run_gen2(self, dt, run):
        if getattr(self, "gen2", None) is None:
            return
        self.gen2_wait -= dt * self.rage
        from . import runlog
        from .boss_moves import attack_name
        prev, runlog.SOURCE = runlog.SOURCE, f"{self.name}: {attack_name(getattr(self, 'gen2_atk', '?')).rstrip('.')}"
        while self.gen2 is not None and self.gen2_wait <= 0:
            try:
                self.gen2_wait += next(self.gen2)
            except StopIteration:
                self.gen2 = None
        runlog.SOURCE = prev

    def enter_phase(self, ph, run):
        self.weak_t, self.weak_word = 0.0, ""  # a new phase is its own moment: the weak stage ends
        self.phase = ph
        self.rage = self.RAGE.get(ph, 1.55)
        p2 = self.bd.get("phase2")
        if ph == 2 and p2:  # Maikel turns into Maikel-Blaas
            self.name = p2["name"]
            self.sprite = p2["sprite"]
            self.attacks = list(p2["attacks"])
            # its weak stage follows the new attack list (a phase-2 entry may name its own trigger)
            w = self.own_weak()
            self.weak_trigger = w.get("trigger") if w.get("trigger") in self.attacks else None
            self.since_weak = 0
        if ph == 2:
            run.banner(self.name.upper(), "phase two")
        elif self.final:
            run.banner(self.name.upper(), "is getting serious")
        else:
            run.banner(self.name.upper(), "final phase")
        run.clear_enemy_bullets(self.pos, 3000)
        run.fx.ring(self.pos, 400, (255, 255, 255), 0.6)
        run.fx.add_shake(12)
        run.sound.play("boss")
        self.gen = self.gen2 = None
        self.tell_t = 0.0
        self.state = "windup"  # (a dash's "lock" ends here too)
        self.alpha = 255
        self.contact = True
        self.break_t = 1.0
        self.wait = 0.8

    def phase_burst(self, run):
        """End of a phase break: a double ring, the second one turned half a step."""
        self.state = "idle"
        n = 16 + 4 * self.phase
        off = random.uniform(0, math.tau)
        self.ring(n, 190, off)
        self.ring(n, 130, off + math.pi / n)
        run.fx.ring(self.pos, 220, (255, 160, 90), 0.4)
        run.sound.play("explode", 0.1, self.pos)

    # --------------------------------------------------------------- attacks
    # how much each phase multiplies an attack's counts; some bosses have their own curve
    PHASE_COUNTS = {"ginkel": (1.2, 1.35, 1.45)}  # David van Ginkel: a harder opening, a softer finale

    BOSS_VOLUME = 1.3  # every regular boss attack throws about 30% more (Ali's final and the Celestial: their own)

    def n(self, base):
        """How many of something an attack throws, in this phase: the phase's curve, times BOSS_VOLUME."""
        curve = self.PHASE_COUNTS.get(getattr(self, "bid", ""))
        k = curve[min(len(curve), self.phase) - 1] if curve else 1 + 0.35 * (self.phase - 1)
        return int(base * k * self.BOSS_VOLUME + 0.5)

    def v(self, base):
        """A count that does not grow with the phase (a ring's spokes, a spiral's arms): just BOSS_VOLUME."""
        return int(base * self.BOSS_VOLUME + 0.5)

    def n_moves(self, base):
        """How many times it does something itself (Bulldoze's charges): the phase's curve, no BOSS_VOLUME."""
        curve = self.PHASE_COUNTS.get(getattr(self, "bid", ""))
        return int(base * (curve[min(len(curve), self.phase) - 1] if curve else 1 + 0.35 * (self.phase - 1)))

    def own_weak(self):
        """This boss's weak stage right now: the phase-2 entry's own, if it has one, else the boss's."""
        p2 = self.bd.get("phase2") if self.phase >= 2 else None
        return (p2 or {}).get("weak") or self.bd.get("weak") or {}

    def go_weak_own(self, run):
        """End its trigger attack in its own weak stage (word and length from content.BOSSES)."""
        w = self.own_weak()
        if w:
            self.go_weak(run, w["secs"], w["word"])

    def stack_p3(self):
        """Phase 3: the chance a second attack runs alongside the first."""
        return 0.35 if getattr(self, "bid", "") == "ginkel" else 0.6

    def atk_charge(self, run):
        for _ in range(3):
            self.vel = V()
            self.state = "windup"
            self.lock_ang = self.aim()
            for _ in range(6):
                self.lock_ang = self.aim()
                yield 0.09
            self.state = "charge"
            t = 0
            while t < 0.8:
                self.vel = vec_from_angle(self.lock_ang, 760)
                r = self.radius * 0.8
                if (self.pos.x <= ROOM.left + r + 2 or self.pos.x >= ROOM.right - r - 2 or
                        self.pos.y <= ROOM.top + r + 2 or self.pos.y >= ROOM.bottom - r - 2):
                    break
                t += 0.02
                yield 0.02
            self.vel = V()
            self.state = "idle"
            run.fx.add_shake(8)
            self.ring(self.n(14), 210, random.uniform(0, 1))
            run.sound.play("explode", 0.03, self.pos)
            yield 0.35

    def atk_ring_waves(self, run):
        self.vel = V()
        for i in range(self.n(5)):
            self.ring(self.n(18), 200, i * 0.17)
            run.sound.play("enemy_shot", 0.03, self.pos)
            yield 0.45

    def atk_aimed_fans(self, run):
        for i in range(self.n(5)):
            self.fan(7, 60, 300, ang=self.aim(0.5, 300))
            run.sound.play("enemy_shot", 0.03, self.pos)
            yield 0.38

    def atk_summon(self, run):
        alive = sum(1 for e in run.fight_enemies() if not e.boss)
        self.vel = V()
        self.state = "windup"
        yield 0.6
        self.state = "idle"
        pool = run.floor_def["enemies"]
        for _ in range(max(0, min(3 + len(run.players) // 3, 6 + len(run.players) - alive))):
            p = self.room_point(run, 80, self.tpos(), 200)
            m = Enemy(run, random.choice(pool), p, minion=True)
            run.enemies.append(m)
        yield 0.5

    def atk_spiral(self, run):
        self.vel = V()
        arms = 3 if self.phase == 1 else 5
        t = 0
        base = random.uniform(0, math.tau)
        direction = random.choice([-1, 1])
        while t < 4.0:
            for k in range(arms):
                self.shoot(base + direction * t * 1.9 + math.tau * k / arms, 210)
            t += 0.08
            yield 0.08

    def atk_jump_slam(self, run):
        for _ in range(3):
            self.state = "windup"
            yield 0.35
            self.state = "air"
            self.st = 0.0
            self.jump_from = V(self.pos)
            self.jump_to = V(self.tpos())
            self.contact = False
            for i in range(30):
                self.st = (i + 1) / 30 * 0.55
                self.pos = self.jump_from.lerp(self.jump_to, (i + 1) / 30)
                yield 0.55 / 30
            self.state = "idle"
            self.contact = True
            run.fx.add_shake(10)
            run.fx.ring(self.pos, BOSS_LAND_R, (255, 255, 255), 0.35)
            for p in run.alive_players():
                if self.pos.distance_to(p.pos) < BOSS_LAND_R + p.radius * 0.5:
                    p.hurt(self.dmg, run)
            self.ring(self.n(16), 220, random.uniform(0, 1))
            run.sound.play("explode", 0.03, self.pos)
            yield 0.4

    def atk_fireballs(self, run):
        for i in range(self.n(6)):
            b = self.shoot(self.aim() + random.uniform(-0.6, 0.6), 270, size=11, color=(255, 120, 40))
            b.bounce = 2
            b.range = 2600
            run.sound.play("enemy_shot", 0.03, self.pos)
            yield 0.22

    def atk_teleport_fans(self, run):
        for _ in range(3):
            self.contact = False
            for i in range(6):
                self.alpha = int(255 * (1 - (i + 1) / 6))
                yield 0.05
            self.pos = self.room_point(run, 120, self.tpos(), 280, pits=True)
            for i in range(6):
                self.alpha = int(255 * (i + 1) / 6)
                yield 0.05
            self.contact = True
            self.fan(self.n(9), 80, 280)
            run.sound.play("enemy_shot", 0.03, self.pos)
            yield 0.5

    def atk_laser_sweep(self, run):
        self.vel = V()
        base = self.aim()
        beams = 1 if self.phase == 1 else 2
        rot = random.choice([-1, 1]) * 1.1
        for k in range(beams):
            run.beams.append(Beam(self.pos, base - rot * 0.9 + math.pi * k, 1500, 22, self.dmg * 1.3, 2.2, "enemy",
                                  telegraph=0.9, rot=rot, follow=self))
        yield 3.2

    def atk_bullet_rain(self, run):
        t = 0
        while t < 3.0:
            x = random.uniform(ROOM.left + 10, ROOM.right - 10)
            b = Bullet((x, ROOM.top + 2), (0, 260 * run.enemy_bullet_speed()), self.dmg, "enemy", (255, 150, 60),
                       8, 1200, kind="rain")
            run.bullets.append(b)
            t += 0.05 / (1 + 0.4 * (self.phase - 1))
            yield 0.05 / (1 + 0.4 * (self.phase - 1))

    def atk_coin_shower(self, run):
        """Golden Arnoud: waves of coins in every direction (was 4 waves of 26)."""
        self.vel = V()
        for w in range(self.n(4)):
            for i in range(26):
                a = math.tau * i / 26 + w * 0.15
                self.shoot(a, random.uniform(160, 300), size=9, kind="coin")
            run.sound.play("coin", 0.03, self.pos)
            yield 0.55

    def atk_frost_rings(self, run):
        """Maikel-Blaas: alternating fast/slow rings of chilling bullets."""
        self.vel = V()
        for i in range(self.n(7)):
            n = self.n(18)
            for k in range(n):
                b = self.shoot(math.tau * k / n + i * 0.2, 150 if i % 2 else 250, size=9, color=(120, 200, 255))
                b.chill = 1
            run.sound.play("enemy_shot", pos=self.pos)
            yield 0.4

    def atk_cross_lasers(self, run):
        """Maikel-Blaas: a rotating cross of ice beams."""
        self.vel = V()
        arms = 4 if self.phase == 1 else 6
        rot = random.choice([-1, 1]) * 0.8
        base = random.uniform(0, math.tau)
        for k in range(arms):
            run.beams.append(Beam(self.pos, base + math.tau * k / arms, 1500, 18, self.dmg * 1.2, 2.6, "enemy",
                                  telegraph=1.0, rot=rot, follow=self, color=(120, 200, 255)))
        yield 1.4
        for _ in range(4):
            self.fan(6, 40, 280, color=(120, 200, 255))
            yield 0.45

    def atk_cards(self, run):
        for w in range(3):
            base = random.uniform(0, math.tau)
            for i in range(self.n(10)):
                a = base + math.tau * i / self.n(10)
                b = self.shoot(a, 320, size=8, kind="card")
                b.delay = 0.6 + i * 0.03
            run.sound.play("slots")
            yield 0.9



# ---------------------------------------------------------------- unique behaviours (game/ai_unique.py)
from .ai_unique import AI as _AI, HELPERS as _HELPERS  # noqa: E402
for _name, _fn in _AI.items():
    setattr(Enemy, "ai_" + _name, _fn)
for _name, _fn in _HELPERS.items():
    setattr(Enemy, _name, _fn)

# The Void's NULLSCAPE enemies (game/void_enemies.py): AI, helper methods and their own drawing
from . import void_enemies as _VE  # noqa: E402
for _name, _fn in _VE.AI.items():
    setattr(Enemy, "ai_" + _name, _fn)
for _name, _fn in _VE.METHODS.items():
    setattr(Enemy, _name, _fn)
# The Ball Room's enemies (game/ballroom_enemies.py), the same way
from . import ballroom_enemies as _BE  # noqa: E402
for _name, _fn in _BE.AI.items():
    setattr(Enemy, "ai_" + _name, _fn)
for _name, _fn in _BE.METHODS.items():
    setattr(Enemy, _name, _fn)
_PHASE_AI = _VE.PHASE + _BE.PHASE
_NO_CONTACT_AI = _VE.NO_CONTACT + _BE.NO_CONTACT
_XDRAW = {**_VE.DRAW, **_BE.DRAW}

from .boss_moves import ATTACKS as _ATTACKS  # noqa: E402
for _name, _fn in _ATTACKS.items():
    setattr(Boss, "atk_" + _name, _fn)
