"""One unique behaviour per enemy type (attached to Enemy as ai_<name> methods).

Every enemy in content.ENEMIES has its own `ai` key; the ones not defined here (chaser, brute, shooter, sniper,
turret, jumper, ghost, teleporter, healer, summoner, bomber, poisoner, mirror, wanderer, splitter, frostshooter)
live in enemies.py and are each used by exactly one enemy as well.
"""
import math
import random
from .settings import ROOM
from .util import V, vec_from_angle, angle_to, random_room_point
from .entities import Bullet, Hazard, Beam


# ------------------------------------------------------------------ shared helpers
def shoot_from(self, pos, ang, speed=260, size=8, dmg=None, color=(255, 60, 110), **kw):
    run = self.run
    b = Bullet(pos, vec_from_angle(ang, speed * run.enemy_bullet_speed()), dmg or self.dmg, "enemy", color, size,
               1600, **kw)
    if self.elite == "glacial":
        b.chill = 1
    run.bullets.append(b)
    return b


def lob_at(self, target, T=0.9, size=10, split=0, haz=None, explode=0, arc=110, color=(90, 80, 80), dmg=None):
    run = self.run
    b = Bullet(self.pos, (0, 0), dmg or self.dmg, "enemy", color, size, 9999, explode=explode)
    b.lob = [V(self.pos), V(target), 0.0, T, arc]
    b.split = split
    b.haz = haz
    b.z = 0
    run.bullets.append(b)
    return b


def bounce_walls(self, margin=4):
    """Reflect velocity off the room walls; returns True on a bounce."""
    r = self.radius * 0.8
    hit = False
    if (self.pos.x <= ROOM.left + r + margin and self.vel.x < 0) or (self.pos.x >= ROOM.right - r - margin and self.vel.x > 0):
        self.vel.x *= -1
        hit = True
    if (self.pos.y <= ROOM.top + r + margin and self.vel.y < 0) or (self.pos.y >= ROOM.bottom - r - margin and self.vel.y > 0):
        self.vel.y *= -1
        hit = True
    return hit


def heart_points(n=18, scale=2.4):
    pts = []
    for i in range(n):
        t = math.tau * i / n
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append(V(x, y) * scale)
    return pts


# ------------------------------------------------------------------ Floor 1: The Classroom
def ai_lunger(self, dt, run):
    """Default Kid: walks up, crouches, then lunges."""
    if self.state == "idle":
        self.ai_chaser(dt, run)
        self.st += dt
        if self.st > 1.4 and self.dist() < 260:
            self.state, self.st = "windup", 0.0
    elif self.state == "windup":
        self.vel *= 0.8
        self.st += dt
        self.lock_ang = self.aim(0.5, 500)
        if self.st > 0.32:
            self.state, self.st = "charge", 0.0
    else:
        self.vel = vec_from_angle(self.lock_ang, self.speed * 4.6)
        self.st += dt
        if self.st > 0.22:
            self.state, self.st = "idle", 0.0


def ai_driveby(self, dt, run):
    """Gangsta: circles you at range and fires 3-shot bursts while driving by."""
    if not hasattr(self, "odir"):
        self.odir = random.choice([-1, 1])
        self.burst = 0
    d = self.tpos() - self.pos
    dist = max(1.0, d.length())
    n = d / dist
    perp = V(-n.y, n.x) * self.odir
    self.steer(perp * self.speed * 1.7 + n * self.speed * (dist - 260) / 160, dt, 5)
    if bounce_walls(self, 10):
        self.odir *= -1
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        if self.burst > 0:
            self.shoot(self.aim(0.4, 300), 300, size=7)
            self.burst -= 1
            self.shoot_t = 0.09 if self.burst else random.uniform(1.3, 1.8)
            run.sound.play("enemy_shot", 0.05, self.pos)
        else:
            self.burst = 3
            self.shoot_t = 0.0


def ai_hearts(self, dt, run):
    """Kawaii: hovers and releases expanding heart-shaped bullet patterns."""
    self.steer(self.keep_range(240, 360), dt)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.6, 3.2)
        for p in heart_points(18, 2.2):
            ang = math.atan2(p.y, p.x)
            shoot_from(self, self.pos + p, ang, 120 + p.length() * 1.5, size=7, color=(255, 110, 180))
        run.sound.play("enemy_shot", 0.05, self.pos)


def ai_homework(self, dt, run):
    """Nerd: hands out homework - a fan of papers that freeze, then fly at you."""
    self.steer(self.keep_range(240, 340), dt)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.0, 2.6)
        base = self.aim()
        for i in range(5):
            b = self.shoot(base - 0.8 + 0.4 * i, 260, size=7, kind="card")
            b.delay = 0.55 + 0.08 * i
        run.sound.play("enemy_shot", 0.05, self.pos)


def ai_coal(self, dt, run):
    """Santa: lobs lumps of coal that shatter into shards where they land."""
    self.steer(self.keep_range(300, 420), dt)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.0, 2.6)
        tgt = V(self.tpos())
        p = run.target_player(self.pos)
        if p is not None:
            tgt += p.vel * 0.5
        lob_at(self, tgt, 0.9, 10, split=6, color=(50, 50, 55))
        run.sound.play("enemy_shot", 0.05, self.pos)


def ai_pinball(self, dt, run):
    """Skibidi: winds up and launches, ricocheting off the walls three times."""
    if self.state == "idle":
        self.ai_chaser(dt, run)
        self.shoot_t -= dt
        if self.shoot_t <= 0 and self.dist() < 450:
            self.state, self.st = "windup", 0.0
    elif self.state == "windup":
        self.vel *= 0.8
        self.st += dt
        self.lock_ang = self.aim()
        if self.st > 0.5:
            self.state, self.st = "charge", 0.0
            self.vel = vec_from_angle(self.lock_ang, 520)
            self.bounces = 3
    else:
        self.st += dt
        if self.vel.length() < 400:
            self.vel = vec_from_angle(self.lock_ang, 520)
        if bounce_walls(self):
            self.bounces -= 1
            self.lock_ang = math.atan2(self.vel.y, self.vel.x)
            run.fx.add_shake(2)
            self.ring(6, 180)
        if self.bounces <= 0 or self.st > 3.0:
            self.state, self.shoot_t = "idle", random.uniform(2.0, 2.8)


def ai_egg(self, dt, run):
    """Egg: waddles toward you and wobbles; hatches into fast chicks when broken."""
    d = self.tpos() - self.pos
    if d.length() > 1:
        wob = vec_from_angle(math.atan2(d.y, d.x) + math.sin(self.t * 6) * 0.9, self.speed * 0.8)
        self.steer(wob, dt)


def ai_stalker(self, dt, run):
    """I'm watching you: stays far away; its gaze is a slow beam that tracks you, then burns."""
    self.steer(self.keep_range(380, 520), dt)
    g = getattr(self, "gaze", None)
    if g is not None and g.alive:
        if g.telegraph > 0.3:
            g.angle = self.aim()
        return
    self.gaze = None
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.6, 3.4)
        self.gaze = Beam(self.pos, self.aim(), 1400, 12, self.dmg, 0.45, "enemy", telegraph=1.1, follow=self,
                         color=(255, 80, 80))
        run.beams.append(self.gaze)


def ai_boomerang(self, dt, run):
    """Invert: throws rings of bullets that fly out and come back."""
    self.ai_ring_move(dt, run)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.6, 3.2)
        for i in range(10):
            b = self.shoot(self.t + math.tau * i / 10, 230, size=8, color=(120, 255, 255))
            b.rev = 1.0
        run.sound.play("enemy_shot", 0.05, self.pos)


def ai_ring_move(self, dt, run):
    if self.st <= 0:
        self.st = random.uniform(1.0, 2.0)
        self.target = random_room_point(80, self.tpos(), 150, run.room.obstacles)
    self.st -= dt
    d = self.target - self.pos
    if d.length() > 10:
        self.steer(d.normalize() * self.speed, dt)


def ai_slasher(self, dt, run):
    """Jason: sprints at you and swings a short, wide slash."""
    if self.state == "idle":
        self.ai_chaser(dt, run)
        self.shoot_t -= dt
        if self.dist() < 130 and self.shoot_t <= 0:
            self.state, self.st = "windup", 0.0
    elif self.state == "windup":
        self.vel *= 0.7
        self.st += dt
        self.lock_ang = self.aim()
        if self.st > 0.28:
            for i in range(7):
                a = self.lock_ang - 0.9 + 0.3 * i
                b = self.shoot(a, 520, size=7, color=(230, 230, 240))
                b.range = 150
            run.sound.play("dash", 0.05, self.pos)
            self.state, self.shoot_t = "idle", 1.1


def ai_cannon(self, dt, run):
    """Pirate: fires slow cannonballs that burst into shrapnel."""
    self.steer(self.keep_range(260, 380), dt)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.4, 3.0)
        b = self.shoot(self.aim(0.3, 180), 180, size=14, color=(60, 60, 70))
        b.split = 8
        b.range = random.uniform(380, 560)
        run.sound.play("shoot_heavy", 0.1, self.pos)


def ai_decree(self, dt, run):
    """Purple Princess: royal decree - a crown circle under you that erupts."""
    self.steer(self.keep_range(260, 380), dt)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.2, 2.8)
        run.hazards.append(Hazard(self.tpos(), 70, 0, 0, "enemy", "bomb", (200, 90, 255), fuse=1.0, burst=self.dmg))
        self.fan(3, 30, 220, color=(200, 90, 255))


def ai_trader(self, dt, run):
    """Villager: avoids you, trades in shots - throws emeralds that split in three."""
    d = self.pos - self.tpos()
    dist = d.length()
    if dist < 360 and dist > 1:
        self.steer(d.normalize() * self.speed * 1.4, dt)
    else:
        self.ai_wanderer_move(dt, run)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.0, 2.8)
        b = self.shoot(self.aim(), 220, size=10, color=(60, 230, 120))
        b.split = 3
        b.range = 320


def ai_wanderer_move(self, dt, run):
    if self.st <= 0:
        self.st = random.uniform(0.8, 1.8)
        self.target = random_room_point(60, None, 0, run.room.obstacles)
    self.st -= dt
    d = self.target - self.pos
    if d.length() > 10:
        self.steer(d.normalize() * self.speed, dt)


# ------------------------------------------------------------------ Floor 2: David's Domain
def ai_leader(self, dt, run):
    """David: rallies nearby enemies (they move faster) and leads the charge."""
    self.ai_chaser(dt, run)
    self.st += dt
    if self.st > 0.5:
        self.st = 0
        for e in run.enemies:
            if e is not self and not e.boss and e.active and e.pos.distance_to(self.pos) < 240:
                e.haste = 0.7
        if int(self.t * 2) % 4 == 0:
            run.fx.ring(self.pos, 240, (255, 210, 90), 0.4)


def ai_onion(self, dt, run):
    """Sonion: every time it loses a layer of health it cries a ring of tears."""
    self.ai_chaser(dt, run)
    last = getattr(self, "layer_hp", self.max_hp)
    if self.hp <= last - self.max_hp * 0.18:
        self.layer_hp = self.hp
        self.ring(10, 170, random.uniform(0, 1), color=(140, 200, 255), size=7)
        run.fx.burst(self.pos, (220, 200, 255), 8, 160)
    elif not hasattr(self, "layer_hp"):
        self.layer_hp = self.max_hp


def ai_zoomies(self, dt, run):
    """Kawaii Catboy: blinks around you three times, then pounces."""
    self.st += dt
    blinks = getattr(self, "blinks", 0)
    if self.state == "idle":
        self.vel *= 0.85
        if self.st > 0.7:
            self.st = 0
            if blinks < 3:
                a = random.uniform(0, math.tau)
                tgt = self.tpos() + vec_from_angle(a, random.uniform(140, 220))
                run.fx.burst(self.pos, (255, 180, 230), 8, 160)
                self.pos = V(max(ROOM.left + 30, min(ROOM.right - 30, tgt.x)),
                             max(ROOM.top + 30, min(ROOM.bottom - 30, tgt.y)))
                run.fx.burst(self.pos, (255, 180, 230), 8, 160)
                self.blinks = blinks + 1
            else:
                self.state, self.blinks = "windup", 0
    elif self.state == "windup":
        self.lock_ang = self.aim(0.6, 600)
        if self.st > 0.25:
            self.state, self.st = "charge", 0.0
    else:
        self.vel = vec_from_angle(self.lock_ang, 640)
        if self.st > 0.3:
            self.state, self.st = "idle", 0.0


def ai_plumber(self, dt, run):
    """David Mario: hops at you; landing kicks out bouncing fireballs."""
    prev = self.state
    self.ai_jumper(dt, run)
    if prev == "air" and self.state == "idle":
        for side in (-0.35, 0.35):
            b = self.shoot(self.aim() + side, 260, size=10, color=(255, 120, 40))
            b.bounce = 3
            b.range = 2200


# ------------------------------------------------------------------ Floor 3: Streur Storm
def ai_baker(self, dt, run):
    """Cinnamon Streur: throws curling cinnamon-roll spirals."""
    self.steer(self.keep_range(280, 400), dt)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.2, 2.8)
        spin = random.choice([-1.6, 1.6])
        for i in range(7):
            b = self.shoot(self.t + math.tau * i / 7, 170, size=9, color=(200, 130, 60))
            b.spin = spin
        run.sound.play("enemy_shot", 0.05, self.pos)


def ai_archer(self, dt, run):
    """Elven Streur: draws a bead on you, then looses three arrows."""
    if self.state == "idle":
        self.steer(self.keep_range(380, 520), dt)
        self.shoot_t -= dt
        if self.shoot_t <= 0:
            self.state, self.st = "aim", 0.0
    elif self.state == "aim":
        self.vel *= 0.8
        self.st += dt
        if self.st < 0.7:
            self.lock_ang = self.aim(0.5, 760)
        if self.st > 0.95:
            for d in (-0.12, 0, 0.12):
                self.shoot(self.lock_ang + d, 760, size=6, dmg=self.dmg * 1.2, color=(180, 255, 140), streak=True)
            run.sound.play("enemy_shot", 0.05, self.pos)
            self.state, self.shoot_t = "idle", random.uniform(2.4, 3.0)


def ai_toxic(self, dt, run):
    """Green Streur: releases poison clouds that keep growing."""
    self.ai_chaser(dt, run)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.8, 3.6)
        h = Hazard(self.pos, 20, 12 * run.dmg_mult(), 4.0, "enemy", "poison", (110, 220, 80))
        h.grow = 26
        run.hazards.append(h)


def ai_burrow(self, dt, run):
    """Sack Streur: burrows, tunnels under you, and bursts out."""
    self.st += dt
    if self.state == "idle":
        self.vel *= 0.85
        self.alpha = 255
        if self.st > 1.4:
            self.state, self.st = "under", 0.0
            run.fx.burst(self.pos, (150, 110, 70), 14, 180)
    elif self.state == "under":
        self.alpha = 40
        d = self.tpos() - self.pos
        if d.length() > 4:
            self.steer(d.normalize() * 150, dt)
        if self.st > 1.8 or d.length() < 20:
            self.state, self.st = "idle", 0.0
            self.alpha = 255
            run.fx.add_shake(3)
            run.fx.ring(self.pos, 90, (200, 160, 110), 0.3)
            self.ring(10, 210, random.uniform(0, 1), color=(200, 160, 110))


def ai_beacon(self, dt, run):
    """Lighthouse: a rotating searchlight beam sweeps the room."""
    self.vel *= 0.5
    beam = getattr(self, "beam", None)
    if beam is not None and beam.alive:
        return
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(3.0, 4.0)
        rot = random.choice([-1.1, 1.1])
        self.beam = Beam(self.pos, self.aim() - rot * 0.8, 900, 16, self.dmg, 3.0, "enemy", telegraph=0.9, rot=rot,
                         follow=self, color=(255, 240, 150))
        run.beams.append(self.beam)


def ai_lovespiral(self, dt, run):
    """Pink Streur: bursts of curving bullets that spiral outward."""
    self.ai_ring_move(dt, run)
    cycle = self.t % 4.0
    if cycle < 1.8:
        self.shoot_t -= dt
        if self.shoot_t <= 0:
            self.shoot_t = 0.16
            for k in (0, math.pi):
                b = self.shoot(self.t * 2.2 + k, 180, size=7, color=(255, 120, 200))
                b.spin = 0.9


def ai_garbage(self, dt, run):
    """Trash Streur: slow and heavy; lobs garbage bags that leave a filthy puddle."""
    d = self.tpos() - self.pos
    if d.length() > 1:
        self.steer(d.normalize() * self.speed, dt)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        self.shoot_t = random.uniform(2.3, 2.9)
        lob_at(self, self.tpos(), 1.0, 13, split=4, color=(40, 40, 45),
               haz=(50, 10 * run.dmg_mult(), 4.0, "poison", (120, 140, 60)))


def ai_teacher(self, dt, run):
    """Streur: stern teacher - three aimed shots in a row."""
    self.steer(self.keep_range(220, 330), dt)
    self.shoot_t -= dt
    if self.shoot_t <= 0:
        n = getattr(self, "burst", 0)
        if n <= 0:
            self.burst = 3
            n = 3
        self.shoot(self.aim(0.5, 300), 300)
        self.burst = n - 1
        self.shoot_t = 0.16 if self.burst else random.uniform(1.6, 2.2)
        run.sound.play("enemy_shot", 0.05, self.pos)


def ai_icepatch(self, dt, run):
    """Blue Streur: chilling shots, and freezes the floor around itself."""
    self.ai_shooter(dt, run)
    self.st += dt
    if self.st > 3.0:
        self.st = 0
        for i in range(4):
            p = self.pos + vec_from_angle(math.tau * i / 4 + self.t, 80)
            run.hazards.append(Hazard(p, 40, 6 * run.dmg_mult(), 3.5, "enemy", "frost", (150, 210, 255)))


# ------------------------------------------------------------------ death hooks
def death_egg(self, run):
    from .enemies import Enemy
    if self.minion:
        return
    for i in range(3):
        m = Enemy(run, self.eid, self.pos + vec_from_angle(math.tau * i / 3, 20), scale=0.45, minion=True)
        m.speed *= 1.9
        m.spawn_t = 0.05
        run.enemies.append(m)
    run.fx.burst(self.pos, (255, 240, 200), 16, 200)


AI = {k[3:]: v for k, v in dict(globals()).items() if k.startswith("ai_")}
DEATH = {"egg": death_egg}
HELPERS = {"shoot_from": shoot_from, "lob_at": lob_at}
