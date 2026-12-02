"""Every boss has its own way of approaching (MOVES) and its own signature attacks (ATTACKS).

Attacks are generators on the Boss: they yield the number of seconds to wait before continuing.
"""
import math
import random
from .settings import ROOM
from .util import V, vec_from_angle, random_room_point
from .entities import Beam, Hazard, Bullet

TAU = math.tau
GOLD = (255, 205, 60)
PINK = (255, 90, 200)


# ======================================================================= approach styles
def mv_wander(b, dt, run):
    b.move_t -= dt
    if b.move_t <= 0:
        b.move_t = random.uniform(0.8, 1.6)
        b.target = random_room_point(140, b.tpos(), 260, run.room.obstacles + getattr(run.room, "pits", []))
    d = b.target - b.pos
    if d.length() > 10:
        b.steer(d.normalize() * b.speed, dt, 4)
    else:
        b.vel *= 0.9


def mv_chase(b, dt, run):
    """Marcel: relentless, walks straight at you."""
    d = b.tpos() - b.pos
    if d.length() > 90:
        b.steer(d.normalize() * b.speed * 1.15, dt, 5)
    else:
        b.vel *= 0.85


def mv_kite(b, dt, run):
    """Ali Shalileh / Maikel: keeps a businesslike distance and strafes."""
    b.steer(b.keep_range(330, 470), dt, 4)


def mv_orbit(b, dt, run):
    """David van Ginkel: circles you like a shark."""
    if not hasattr(b, "odir"):
        b.odir = random.choice([-1, 1])
    d = b.tpos() - b.pos
    dist = max(1.0, d.length())
    n = d / dist
    perp = V(-n.y, n.x) * b.odir
    b.steer(perp * b.speed * 1.4 + n * b.speed * (dist - 300) / 150, dt, 4)
    r = b.radius
    if b.pos.x < ROOM.left + r + 10 or b.pos.x > ROOM.right - r - 10 or \
            b.pos.y < ROOM.top + r + 10 or b.pos.y > ROOM.bottom - r - 10:
        b.odir *= -1


def mv_hover(b, dt, run):
    """Arnoud / Golden Arnoud: hovers over the top of the room, tracking your x."""
    tx = b.tpos().x
    ty = ROOM.top + 120 + math.sin(b.t * 1.3) * 25
    d = V(tx, ty) - b.pos
    if d.length() > 6:
        b.steer(d.normalize() * min(b.speed, d.length() * 2), dt, 3)


def mv_hop(b, dt, run):
    """Mario bros: short hops around the room."""
    b.move_t -= dt
    if b.move_t <= 0:
        b.move_t = random.uniform(0.6, 0.9)
        a = random.uniform(0, TAU)
        b.vel = vec_from_angle(a, b.speed * 2.6)
        run.fx.ring(b.pos, 40, (255, 255, 255), 0.2)
    b.vel *= 0.92


def mv_drift(b, dt, run):
    """Maikel-Blaas: drifts in a slow cold circle around the middle of the room."""
    a = b.t * 0.35
    tgt = V(ROOM.centerx + math.cos(a) * 260, ROOM.centery + math.sin(a) * 150)
    d = tgt - b.pos
    if d.length() > 4:
        b.steer(d.normalize() * min(b.speed * 0.8, d.length() * 2), dt, 2)


def mv_blink(b, dt, run):
    """Blackjack Dealer: never walks - he blinks between tables."""
    b.vel *= 0.8
    b.move_t -= dt
    if b.move_t <= 0:
        b.move_t = random.uniform(1.3, 1.9)
        run.fx.burst(b.pos, (240, 240, 240), 10, 200)
        b.pos = random_room_point(120, b.tpos(), 260, run.room.obstacles + getattr(run.room, "pits", []))
        run.fx.burst(b.pos, (220, 40, 60), 10, 200)
        run.sound.play("slots", 0.2, b.pos)


def mv_stalk(b, dt, run):
    """Maikel: lecturer pacing - walks, stops, walks."""
    if int(b.t / 1.2) % 2 == 0:
        b.steer(b.keep_range(260, 380), dt, 3)
    else:
        b.vel *= 0.85


def mv_sweep(b, dt, run):
    """Mika Maid: busy tidying - glides along the room in long smooth lines, keeping you at arm's length."""
    if not hasattr(b, "sweep_to") or b.pos.distance_to(b.sweep_to) < 60 or b.t > getattr(b, "sweep_until", 0):
        tp = b.tpos()
        b.sweep_to = V(min(max(tp.x + random.choice([-1, 1]) * random.uniform(250, 420), ROOM.left + 120),
                           ROOM.right - 120),
                       min(max(tp.y + random.uniform(-200, 200), ROOM.top + 110), ROOM.bottom - 110))
        b.sweep_until = b.t + 2.4
    d = b.sweep_to - b.pos
    if d.length() > 4:
        b.steer(d.normalize() * b.speed * 1.2, dt, 3)


def mv_prowl(b, dt, run):
    """David van Meow: creeps up low and slow, then darts to the side (a cat sizing you up)."""
    d = b.tpos() - b.pos
    dist = max(1.0, d.length())
    n = d / dist
    k = int(b.t / 2.0)
    if b.t % 2.0 < 1.4:
        b.steer(n * b.speed * 0.45 * (1 if dist > 240 else -1), dt, 3)
    else:
        side = 1 if k % 2 else -1
        b.steer(V(-n.y, n.x) * side * b.speed * 2.2, dt, 8)


MOVES = dict(wander=mv_wander, chase=mv_chase, kite=mv_kite, orbit=mv_orbit, hover=mv_hover, hop=mv_hop,
             drift=mv_drift, blink=mv_blink, stalk=mv_stalk, sweep=mv_sweep,
             prowl=mv_prowl)


# ======================================================================= helpers
def near_wall(b, pad=4):
    r = b.radius * 0.8
    return (b.pos.x <= ROOM.left + r + pad or b.pos.x >= ROOM.right - r - pad or
            b.pos.y <= ROOM.top + r + pad or b.pos.y >= ROOM.bottom - r - pad)


def targets(run):
    return run.alive_players() or run.players


def lock_on(self, real=0.3):
    """The last moment before a dash: the aim line stops following you, runs to the wall and flashes. It lasts
    `real` seconds in every phase (attack timings speed up with the boss's rage; this one doesn't)."""
    self.state = "lock"
    yield real * self.rage


def beam(run, origin, ang, length, width, dmg, life, tele, color=(255, 60, 90), rot=0.0, follow=None):
    run.beams.append(Beam(origin, ang, length, width, dmg, life, "enemy", telegraph=tele, rot=rot, follow=follow,
                          color=color))


# ======================================================================= MARCEL VAN GINKEL - the bulldozer
def bulldoze(self, run):
    # easier to dodge: he aims with less lead, the line locks 0.3 s before he goes, and he charges slower (680)
    charges = self.n_moves(3)  # (charges are not things thrown: no BOSS_VOLUME)
    for k in range(charges):
        last = k == charges - 1
        self.vel = V()
        self.state = "windup"
        for _ in range(4):
            self.lock_ang = self.aim(0.15, 680)
            yield 0.07
        yield from lock_on(self)
        self.state = "charge"
        t, run_far = 0, 0.0
        hit_wall = False
        trail = [V(self.pos)]  # where he was over the last 0.12 s: barely moved means he ran into something
        # the last charge goes on until he hits something (measured in distance, so rage can't cut it short: the
        # room's width + height is more than any straight line across it); the others stop after 1.15 s as before
        while (run_far < ROOM.w + ROOM.h and t < 20.0) if last else t < 1.15:
            self.vel = vec_from_angle(self.lock_ang, 680)
            stuck = len(trail) > 6 and self.pos.distance_to(trail[-7]) < 10  # a wall, or a pillar in the way
            if t > 0.1 and (near_wall(self) or stuck):
                hit_wall = True
                break
            run_far += self.pos.distance_to(trail[-1])
            trail.append(V(self.pos))
            t += 0.02
            yield 0.02
        hit_wall = hit_wall or near_wall(self)
        self.vel = V()
        self.state = "idle"
        run.fx.add_shake(13)
        run.sound.play("explode", pos=self.pos)
        off = random.uniform(0, 1)
        self.ring(self.n(12), 210, off)
        for _ in range(4):  # debris rains down near the impact
            self.lob_at(self.pos + vec_from_angle(random.uniform(0, TAU), random.uniform(120, 300)), 0.7, 9, split=4,
                        color=(130, 100, 70))
        yield 0.12
        self.ring(self.n(12), 150, off + TAU / self.n(12) / 2)  # the second ring fills the gaps of the first
        yield 0.35
        if hit_wall and last:  # the last charge ends against the wall: he is dazed
            self.go_weak_own(run)


def quake(self, run):
    for k in range(self.n(4)):
        self.vel = V()
        self.state = "windup"
        yield 0.3
        self.state = "idle"
        base = random.uniform(0, TAU)
        cracks = self.v(6)
        for i in range(cracks):
            beam(run, self.pos, base + TAU * i / cracks, 950, 20, self.dmg, 0.3, 0.55, (210, 150, 80))
        run.fx.add_shake(8)
        run.fx.ring(self.pos, 140, (210, 150, 80), 0.35)
        yield 0.45
        for i in range(cracks):  # the aftershock: the cracks in between
            beam(run, self.pos, base + TAU * (i + 0.5) / cracks, 950, 20, self.dmg, 0.3, 0.55, (230, 120, 60))
        yield 0.75


def desk_toss(self, run):
    for i in range(self.n(4)):
        p = random.choice(targets(run))
        self.lob_at(p.pos + p.vel * 0.6, 0.85, 18, split=7, color=(120, 84, 58))
        run.sound.play("shoot_heavy", 0.1, self.pos)
        yield 0.28


def roar(self, run):
    self.vel = V()
    self.state = "windup"
    yield 0.6
    self.state = "idle"
    for bl in run.bullets:
        if bl.owner == "player" and bl.pos.distance_to(self.pos) < 380:
            bl.alive = False
    for p in run.alive_players():
        d = p.pos - self.pos
        if 0 < d.length() < 420:
            p.vel += d.normalize() * 950
    run.fx.ring(self.pos, 420, (255, 200, 140), 0.5)
    run.fx.add_shake(16)
    run.sound.play("boss", pos=self.pos)
    self.ring(self.n(22), 140)
    yield 0.3
    self.ring(self.n(14), 240, 0.13)
    yield 0.3
    self.ring(self.n(10), 300, 0.31)
    yield 0.4


def rampage(self, run):
    """Marcel loses it: he charges and ricochets off the walls, a shockwave at every hit, aiming each leg at you."""
    self.vel = V()
    self.state = "windup"
    for _ in range(6):
        self.lock_ang = self.aim(0.1, 720)
        yield 0.07
    yield from lock_on(self)
    legs = self.n(3) + 1
    for k in range(legs):
        self.state = "charge"
        t = 0
        while t < 1.6:
            self.vel = vec_from_angle(self.lock_ang, 720)
            if t > 0.08 and near_wall(self):
                break
            t += 0.02
            yield 0.02
        self.vel = V()
        self.state = "windup"
        run.fx.add_shake(10)
        run.sound.play("explode", pos=self.pos)
        self.ring(self.n(8), 190, random.uniform(0, 1))
        if k == legs - 1:
            break
        for _ in range(4):  # a short look at where the next leg goes, then the line locks
            self.lock_ang = self.aim(0.1, 720)
            yield 0.06
        yield from lock_on(self, 0.25)
    self.state = "idle"
    yield 0.5


# ======================================================================= MARIO - the jumping one
def stomp_chain(self, run):
    yield from self.atk_jump_slam(run)
    self.go_weak_own(run)  # the last landing leaves him wobbling


def fireball_bounce(self, run):
    for w in range(2):
        for i in range(self.n(5)):
            b = self.shoot(self.aim() + random.uniform(-0.7, 0.7), 270, size=11, color=(255, 120, 40))
            b.bounce = 4
            b.range = 3000
            yield 0.12
        yield 0.5


def coin_rain(self, run):
    t = 0.0
    while t < 2.6:
        for p in targets(run):
            x = p.pos.x + random.uniform(-150, 150)
            b = Bullet((x, ROOM.top + 2), (0, 320 * run.enemy_bullet_speed()), self.dmg, "enemy", GOLD, 8, 1200,
                       kind="coin")
            run.bullets.append(b)
        t += 0.11
        yield 0.11


# ======================================================================= DAVID MARIO - shells and pipes
def shell_kick(self, run):
    for _ in range(2):
        self.vel = V()
        self.state = "windup"
        for _ in range(5):
            self.lock_ang = self.aim(0.4, 520)
            yield 0.08
        self.state = "idle"
        b = self.shoot(self.lock_ang, 520, size=20, color=(60, 200, 90))
        b.bounce = 6
        b.range = 9999
        run.sound.play("shoot_heavy", pos=self.pos)
        yield 0.9


def pipe_warp(self, run):
    for _ in range(3):
        self.contact = False
        for i in range(6):
            self.alpha = int(255 * (1 - (i + 1) / 6))
            yield 0.05
        side = random.choice("LRTB")
        if side in "LR":
            self.pos = V(ROOM.left + 60 if side == "L" else ROOM.right - 60, random.uniform(ROOM.top + 80, ROOM.bottom - 80))
        else:
            self.pos = V(random.uniform(ROOM.left + 80, ROOM.right - 80), ROOM.top + 60 if side == "T" else ROOM.bottom - 60)
        for i in range(6):
            self.alpha = int(255 * (i + 1) / 6)
            yield 0.05
        self.contact = True
        self.ring(self.n(16), 210, random.uniform(0, 1), color=GOLD, kind="coin")
        self.fan(self.v(3), 30, 300, color=(255, 120, 40))
        yield 0.6


def ground_pound(self, run):
    """David Mario jumps at you: he follows you for the first 40% of the jump, then the landing spot is fixed (the red
    circle shows exactly what the landing hits) and you have 0.6 s to get out."""
    from .enemies import BOSS_LAND_R
    self.state = "air"
    self.contact = False
    self.jump_from = V(self.pos)
    self.jump_to = V(self.tpos())
    for i in range(40):
        if i < 16:
            self.jump_to = V(self.tpos())
        self.st = min(0.27, (i + 1) / 40 * 0.55)
        yield 0.025
    self.pos = V(self.jump_to)
    self.state = "idle"
    self.contact = True
    run.fx.add_shake(12)
    run.fx.ring(self.pos, BOSS_LAND_R, (255, 255, 255), 0.4)
    for p in run.alive_players():
        if self.pos.distance_to(p.pos) < BOSS_LAND_R + p.radius * 0.5:
            p.hurt(self.dmg, run)
    self.ring(self.n(14), 220, random.uniform(0, 1))
    base = random.uniform(0, TAU)
    for i in range(4):
        beam(run, self.pos, base + TAU * i / 4, 900, 16, self.dmg, 0.3, 0.55, (255, 160, 80))
    run.sound.play("explode", pos=self.pos)
    yield 0.8
    self.go_weak_own(run)  # his head is stuck in the floor


# ======================================================================= DAVID VAN GINKEL - the twin master
def clone_army(self, run):
    from .enemies import Enemy
    alive = sum(1 for e in run.fight_enemies() if not e.boss)
    self.vel = V()
    self.state = "windup"
    yield 0.5
    self.state = "idle"
    for cx, cy in ((ROOM.left + 80, ROOM.top + 80), (ROOM.right - 80, ROOM.top + 80), (ROOM.left + 80, ROOM.bottom - 80),
                   (ROOM.right - 80, ROOM.bottom - 80))[:max(0, 6 - alive)]:
        m = Enemy(run, "davides", (cx, cy), scale=0.7, minion=True)
        run.enemies.append(m)
    for _ in range(4 if self.phase == 1 else 3):  # phase 1 is a little busier (it used to be the easy part)
        self.fan(self.v(5), 40, 280)
        yield 0.4


def spiral_arms(self, run):
    self.vel = V()
    t = 0.0
    arms = self.v(5 if self.phase == 1 else 6)
    spin = random.choice([-0.7, 0.7])
    while t < 3.0:
        for k in range(arms):
            b = self.shoot(t * 1.6 + TAU * k / arms, 200)
            b.spin = spin
        t += 0.11
        yield 0.11
    self.go_weak_own(run)  # he spun himself dizzy


def swap_dash(self, run):
    for _ in range(2):
        p = random.choice(targets(run))
        d = self.pos - p.pos
        if d.length() < 1:
            d = V(1, 0)
        run.fx.burst(self.pos, (230, 230, 240), 10, 180)
        dest = p.pos - d.normalize() * 360  # appears a bit further away (was 280)
        self.pos = V(max(ROOM.left + 60, min(ROOM.right - 60, dest.x)), max(ROOM.top + 60, min(ROOM.bottom - 60, dest.y)))
        run.fx.burst(self.pos, (230, 230, 240), 10, 180)
        self.state = "windup"
        self.vel = V()
        for _ in range(4):
            self.lock_ang = self.aim()
            yield 0.08
        yield from lock_on(self)
        self.state = "charge"
        for i in range(26):
            self.vel = vec_from_angle(self.lock_ang, 720)
            if i % 2 == 0:
                for s in (-1, 1):
                    self.shoot(self.lock_ang + s * math.pi / 2, 180, size=7)
            yield 0.025
        self.vel = V()
        self.state = "idle"
        yield 0.4


def david_wall(self, run):
    for w in range(self.n(3)):
        a = self.aim()
        perp = a + math.pi / 2
        gap = random.randint(2, 8)
        for i in range(11):
            if abs(i - gap) <= 1:
                continue
            off = (i - 5) * 46
            pos = self.pos + vec_from_angle(perp, off)
            self.shoot_from(pos, a, 200, size=9)
        run.sound.play("enemy_shot", pos=self.pos)
        yield 0.8


# ======================================================================= ALI SHALILEH (floor 2) - the businessman
def briefcase(self, run):
    for i in range(self.n(4)):
        p = random.choice(targets(run))
        self.lob_at(p.pos + p.vel * 0.7, 1.0, 14, split=10, color=(70, 160, 80))
        yield 0.4


def stock_crash(self, run):
    for w in range(3):
        cols = range(ROOM.left + 40, ROOM.right - 40, 60)
        xs = random.sample(cols, min(len(cols), self.v(7)))
        for p in targets(run)[:2]:
            xs.append(int(p.pos.x))
        for x in xs:
            beam(run, (x, ROOM.top), math.pi / 2, ROOM.h, 34, self.dmg, 0.3, 0.85, (90, 220, 110))
        run.sound.play("zap", pos=self.pos)
        yield 1.2
    self.go_weak_own(run)  # staring at his phone


def contract(self, run):
    for _ in range(3):
        a = self.aim()
        for d in (-0.18, 0.0, 0.18):
            beam(run, self.pos, a + d, 1400, 20, self.dmg, 0.35, 0.8, (230, 230, 240), follow=self)
        yield 1.3


def tie_whip(self, run):
    p = random.choice(targets(run))
    for _ in range(14):
        d = p.pos - self.pos
        if d.length() > 160:
            self.vel = d.normalize() * 620
        yield 0.03
    self.vel = V()
    rot = random.choice([-6.0, 6.0])
    beam(run, self.pos, random.uniform(0, TAU), 320, 22, self.dmg, 1.05, 0.3, (200, 30, 50), rot=rot, follow=self)
    yield 1.5


# ======================================================================= MAIKEL J. BRAAS - the lecturer
def chalk_board(self, run):
    for w in range(self.n(3)):
        rows = 6
        gap = random.randrange(rows)
        left = w % 2 == 0
        for r in range(rows):
            if r == gap:
                continue
            y = ROOM.top + (r + 0.5) * ROOM.h / rows
            for i in range(10):
                x = (ROOM.left - 20 - i * 30) if left else (ROOM.right + 20 + i * 30)
                b = Bullet((x, y), (240 if left else -240, 0), self.dmg, "enemy", (240, 240, 240), 7, 2600, ghost=True)
                run.bullets.append(b)
        run.sound.play("enemy_shot", pos=self.pos)
        yield 1.5


def pop_quiz(self, run):
    qs = [(ROOM.left + ROOM.w * 0.25, ROOM.top + ROOM.h * 0.28), (ROOM.left + ROOM.w * 0.75, ROOM.top + ROOM.h * 0.28),
          (ROOM.left + ROOM.w * 0.25, ROOM.top + ROOM.h * 0.72), (ROOM.left + ROOM.w * 0.75, ROOM.top + ROOM.h * 0.72)]
    safe = random.randrange(4)
    for i, (x, y) in enumerate(qs):
        run.fx.text((x, y - 30), "ABCD"[i], (255, 255, 255), 48, 1.8)
        if i == safe:
            run.fx.ring((x, y), 160, (120, 255, 140), 1.8)
            continue
        run.hazards.append(Hazard((x, y), 165, 0, 0, "enemy", "bomb", (255, 80, 80), fuse=1.8, burst=self.dmg * 1.2))
    run.sound.play("select", pos=self.pos)
    yield 2.4
    self.go_weak_own(run)  # head down at his desk


def chalk_spray(self, run):
    for i in range(self.n(14)):
        self.shoot(self.aim(0.6, 340) + random.uniform(-0.08, 0.08), 340, size=6, color=(240, 240, 240))
        yield 0.07


def summon_students(self, run):
    from .enemies import Enemy
    alive = sum(1 for e in run.fight_enemies() if not e.boss)
    self.vel = V()
    self.state = "windup"
    yield 0.6
    self.state = "idle"
    for eid in ["default", "nerd", "gangsta"][:max(0, 6 - alive)]:
        run.enemies.append(Enemy(run, eid, random_room_point(80, self.tpos(), 220, run.room.obstacles), minion=True))
    yield 0.4


# ======================================================================= MAIKEL-BLAAS - ice
def icicle_rain(self, run):
    spots = [V(random.uniform(ROOM.left + 40, ROOM.right - 40), random.uniform(ROOM.top + 40, ROOM.bottom - 40))
             for _ in range(self.n(16))] + [V(p.pos) for p in targets(run)]
    for s in spots:
        run.hazards.append(Hazard(s, 52, 0, 0, "enemy", "bomb", (150, 210, 255), fuse=random.uniform(0.9, 1.5),
                                  burst=self.dmg))
    yield 0.9
    for p in targets(run):  # a second volley where the players ran to
        for _ in range(3):
            s = p.pos + p.vel * 0.5 + vec_from_angle(random.uniform(0, TAU), random.uniform(0, 70))
            run.hazards.append(Hazard(s, 52, 0, 0, "enemy", "bomb", (150, 210, 255), fuse=random.uniform(0.8, 1.1),
                                      burst=self.dmg))
    yield 1.2


def freeze_field(self, run):
    for p in targets(run):
        for i in range(7):
            pos = p.pos + vec_from_angle(TAU * i / 7 + random.uniform(-0.3, 0.3), random.uniform(60, 170))
            run.hazards.append(Hazard(pos, 52, 10 * run.dmg_mult(), 4.5, "enemy", "frost", (150, 210, 255)))
    self.ring(self.n(20), 150, 0, color=(150, 210, 255))
    yield 0.5
    self.ring(self.n(20), 210, math.pi / self.n(20), color=(150, 210, 255))
    yield 1.0
    self.go_weak_own(run)  # frozen in his own ice


ICE = (150, 210, 255)


def glacier_wall(self, run):
    """Walls of ice sweep across the room, one after another from alternating sides: each has one gap to slip through
    (marked on the wall it comes from as it forms)."""
    self.vel = V()
    sides = ["left", "top", "right", "bottom"]
    first = random.randrange(4)
    gap = 190
    for w in range(self.n(2) + 1):
        side = sides[(first + w) % 4]
        across = side in ("left", "right")  # the wall runs top to bottom and travels sideways
        span = ROOM.h if across else ROOM.w
        g = random.uniform(gap, span - gap)  # where the gap is, along the wall
        if across:
            x0 = ROOM.left + 12 if side == "left" else ROOM.right - 12
            ang = 0.0 if side == "left" else math.pi
            mark = V(x0, ROOM.top + g)
        else:
            y0 = ROOM.top + 12 if side == "top" else ROOM.bottom - 12
            ang = math.pi / 2 if side == "top" else -math.pi / 2
            mark = V(ROOM.left + g, y0)
        run.fx.ring(mark, gap * 0.5, (120, 255, 160), 0.9)  # the way through
        yield 0.55
        k = 18.0
        while k < span - 18:
            if abs(k - g) > gap / 2:
                pos = V(x0, ROOM.top + k) if across else V(ROOM.left + k, y0)
                b = self.shoot_from(pos, ang, 165, size=13, color=ICE, chill=1)
                b.range = b.max_range = (ROOM.w if across else ROOM.h) + 60
            k += 30
        run.sound.play("enemy_shot", pos=mark)
        yield 1.15
    yield 0.6


def snowball(self, run):
    """A snowball rolls after you, growing as it goes, then bursts into a ring of ice shards (two at once later on)."""
    self.vel = V()
    self.state = "windup"
    yield 0.45
    self.state = "idle"
    balls = []
    for k in range(1 if self.phase == 1 else 2):
        b = self.shoot(self.aim() + (k - 0.5) * 0.9 * (self.phase > 1), 175, size=20, color=(235, 245, 255),
                       dmg=self.dmg * 1.3)
        b.range = b.max_range = 4000
        balls.append(b)
    run.sound.play("shoot_heavy", 0.1, self.pos)
    t = 0.0
    while t < 2.6 and any(b.alive for b in balls):
        for b in balls:
            if not b.alive:
                continue
            p = min(targets(run), key=lambda q: q.pos.distance_to(b.pos))
            want = (p.pos - b.pos).as_polar()[1]
            cur = b.vel.as_polar()[1]
            turn = (want - cur + 180) % 360 - 180  # steer toward the nearest player, a little at a time
            b.vel.rotate_ip(max(-9.0, min(9.0, turn)))
            b.size = min(44, b.size + 1.2)
        t += 0.1
        yield 0.1
    for b in balls:
        if b.alive:  # it bursts
            b.alive = False
            n = self.n(14)
            for i in range(n):
                self.shoot_from(V(b.pos), TAU * i / n + random.uniform(0, 0.2), 230, size=9, color=ICE, chill=1,
                                dmg=self.dmg * 0.7)
            run.fx.ring(b.pos, 70, ICE, 0.3)
            run.sound.play("explode", 0.1, b.pos)
    yield 0.5


# ======================================================================= ARNOUD VAN BREUKELEN - the director
def board_meeting(self, run):
    for w in range(3):
        for p in targets(run):
            cards = self.v(16)
            for i in range(cards):
                pos = p.pos + vec_from_angle(TAU * i / cards + w * 0.2, 240)
                b = self.shoot_from(pos, 0, 0, size=9, kind="card")
                b.delay = 0.7
        run.sound.play("slots", pos=self.pos)
        yield 1.1


def memo_storm(self, run):
    t = 0.0
    while t < 4.5:
        b = self.shoot(random.uniform(0, TAU), 215, size=8, color=(245, 245, 235))
        b.spin = random.choice([-1.3, 1.3])
        t += 0.04
        yield 0.04
    self.go_weak_own(run)  # under a pile of paper


def executive_order(self, run):
    quads = [(0, 0), (1, 0), (0, 1), (1, 1)]
    safe = random.randrange(4)
    for rnd in range(2):  # two orders in a row: the second one moves the safe corner
        if rnd:
            safe = random.choice([q for q in range(4) if q != safe])
        fuse = 1.8 if rnd == 0 else 1.5
        for i, (qx, qy) in enumerate(quads):
            cx = ROOM.left + ROOM.w * (0.25 + 0.5 * qx)
            cy = ROOM.top + ROOM.h * (0.25 + 0.5 * qy)
            if i == safe:
                run.fx.text((cx, cy), "SAFE", (120, 255, 140), 40, fuse)
                run.fx.ring((cx, cy), 140, (120, 255, 140), fuse)
                continue
            for dx in (-0.12, 0.12):
                for dy in (-0.12, 0.12):
                    run.hazards.append(Hazard((cx + ROOM.w * dx, cy + ROOM.h * dy), 120, 0, 0, "enemy", "bomb",
                                              (255, 70, 70), fuse=fuse, burst=self.dmg * 1.5))
        yield fuse + 0.4
    yield 0.6


def hire(self, run):
    from .enemies import Enemy
    alive = sum(1 for e in run.fight_enemies() if not e.boss)
    self.vel = V()
    self.state = "windup"
    yield 0.6
    self.state = "idle"
    for i, eid in enumerate(["streur", "elven", "bluestreur", "streur", "elven"][:max(0, 9 - alive)]):
        pos = V(ROOM.left + ROOM.w * (0.2 + 0.15 * i), ROOM.top + 90)
        run.enemies.append(Enemy(run, eid, pos, minion=True))
    yield 0.4


# ======================================================================= GOLDEN ARNOUD - Midas
def gold_bars(self, run):
    for w in range(3):
        for i in range(self.n(6)):  # (6 bars a volley again, 3 volleys)
            if random.random() < 0.5:
                y = random.uniform(ROOM.top + 30, ROOM.bottom - 30)
                beam(run, (ROOM.left, y), 0.0, ROOM.w, 30, self.dmg, 0.35, 0.85, GOLD)
            else:
                x = random.uniform(ROOM.left + 30, ROOM.right - 30)
                beam(run, (x, ROOM.top), math.pi / 2, ROOM.h, 30, self.dmg, 0.35, 0.85, GOLD)
            yield 0.22
        yield 0.6


def midas_touch(self, run):
    self.vel = V()
    self.state = "windup"
    run.fx.ring(self.pos, 450, GOLD, 0.6)
    yield 0.6
    self.state = "idle"
    n = 0
    for bl in list(run.bullets):
        if bl.owner == "player" and bl.alive and bl.pos.distance_to(self.pos) < 450 and n < 24:
            bl.alive = False
            n += 1
            p = run.target_player(bl.pos)
            if p is not None:
                a = math.atan2(p.pos.y - bl.pos.y, p.pos.x - bl.pos.x)
                self.shoot_from(bl.pos, a, 300, size=8, color=GOLD, kind="coin")
    run.fx.text(self.pos - V(0, 120), "MIDAS TOUCH", GOLD, 34, 1.2)
    self.ring(self.n(22), 210, 0, color=GOLD, kind="coin")
    run.sound.play("coin", pos=self.pos)
    yield 0.4
    self.ring(self.n(22), 260, math.pi / self.n(22), color=GOLD, kind="coin")
    yield 0.6


def jackpot(self, run):
    syms = random.choice([("7", "7", "7"), ("$", "$", "$"), ("7", "$", "7")])
    for i, s in enumerate(syms):
        run.fx.text(self.pos + V(-50 + 50 * i, -130), s, GOLD, 52, 1.6)
        run.sound.play("slots", pos=self.pos)
        yield 0.3
    picks = ["coin_shower", "gold_bars", "midas_touch"]
    if syms == ("7", "7", "7"):
        picks = ["coin_shower", "coin_shower", "gold_bars"]
    old = self.rage
    self.rage = old * 1.3
    for a in random.sample(picks, 3):
        yield from getattr(self, "atk_" + a)(run)
    self.rage = old
    self.go_weak_own(run)  # counting his winnings


# ======================================================================= BLACKJACK DEALER
def hit_or_stand(self, run):
    for w in range(4):
        cols = self.n(12)
        for i in range(cols):
            x = ROOM.left + (i + 0.5) * ROOM.w / cols
            b = self.shoot_from((x, ROOM.top + 10), math.pi / 2, 120, size=8, kind="card")
            b.delay = 0.7 + i * 0.04
        run.sound.play("slots", pos=self.pos)
        yield 0.9


def roulette(self, run):
    for w in range(4):
        n = self.v(36)
        gap = random.randrange(n)
        spin = random.choice([-0.5, 0.5])
        for i in range(n):
            if (i - gap) % n < 3:
                continue
            b = self.shoot(TAU * i / n, 180, size=7, color=(220, 40, 60) if i % 2 else (30, 30, 30))
            b.spin = spin
        run.sound.play("slots", pos=self.pos)
        yield 0.9


def bust(self, run):
    p = random.choice(targets(run))
    off = random.uniform(0, TAU)
    pts = [p.pos + vec_from_angle(off + TAU * i / 4, 200) for i in range(4)]
    for q in pts:
        run.fx.ring(q, 60, (220, 40, 60), 0.7)
        run.fx.text(q - V(0, 40), "21", (255, 255, 255), 36, 0.7)
    yield 0.7
    for q in pts:
        cards = self.v(21)
        for i in range(cards):
            self.shoot_from(q, TAU * i / cards, 230, size=7, color=(220, 40, 60))
    run.sound.play("explode", pos=self.pos)
    run.fx.add_shake(6)
    yield 0.6
    self.go_weak_own(run)  # busted: he shuffles the deck


# ======================================================================= MIKA MAID - tea is served
MAID_PINK = (255, 150, 205)
CHINA = (245, 240, 232)
SOAP = (170, 225, 255)


def tea_service(self, run):
    """Teacups lobbed at you; each one shatters into a ring of hot tea where it lands."""
    for i in range(self.n(7)):
        p = random.choice(targets(run))
        self.lob_at(p.pos + p.vel * 0.5, 0.8, 12, split=self.n(10), color=CHINA)
        run.sound.play("shoot_heavy", 0.1, self.pos)
        yield 0.3
    yield 0.4


def feather_duster(self, run):
    """She twirls her feather duster: two sets of dust arms wind out, turning opposite ways."""
    self.vel = V()
    t, base = 0.0, random.uniform(0, TAU)
    arms = self.v(4 if self.phase < 3 else 5)
    while t < 3.6:
        for k in range(arms):
            self.shoot(base + t * 2.0 + TAU * k / arms, 200, size=7, color=(235, 225, 255))
            self.shoot(base - t * 1.5 + TAU * (k + 0.5) / arms, 150, size=6, color=MAID_PINK)
        t += 0.13
        yield 0.13
    yield 0.4


def mop_sweep(self, run):
    """A wet mop swung across the floor: a wide sweeping beam, then soapy puddles that slow you down."""
    self.vel = V()
    base = self.aim()
    rot = random.choice([-1, 1]) * 1.2
    beam(run, self.pos, base - rot * 0.8, 1500, 30, self.dmg * 1.2, 1.4, 0.8, SOAP, rot=rot, follow=self)
    yield 1.2
    beam(run, self.pos, self.aim() + rot * 0.8, 1500, 30, self.dmg * 1.2, 1.2, 0.6, SOAP, rot=-rot, follow=self)
    yield 1.0  # and back the other way
    for p in targets(run):
        for _ in range(self.n(3)):
            pos = p.pos + vec_from_angle(random.uniform(0, TAU), random.uniform(60, 220))
            run.hazards.append(Hazard(pos, 64, self.dmg * 0.4, 4.0, "enemy", "frost", SOAP))
    yield 1.2
    self.go_weak_own(run)  # she slipped on her own wet floor


def nya_pounce(self, run):
    """The cat ears are not just for show: pounces at you, each landing in a ring of hairpins."""
    yield from self.atk_jump_slam(run)


def serving_trays(self, run):
    """Silver trays thrown out in a fan like boomerangs: they fly out, turn, and come back past her."""
    for w in range(self.n(3)):
        a = self.aim(0.3, 360)
        trays = self.v(7)
        for i in range(trays):
            b = self.shoot(a + (i - (trays - 1) / 2) * 0.26, 380, size=12, color=(215, 220, 232))
            b.rev = 0.95
        run.sound.play("enemy_shot", pos=self.pos)
        yield 0.85
    yield 0.8


# ======================================================================= DAVID VAN MEOW - the cat
YARN = (165, 95, 100)
THREAD = (215, 150, 150)


def yarn_ball(self, run):
    """He bats his ball of yarn: it bounces round the room and leaves a trail of loose thread hanging in the air."""
    self.vel = V()
    self.state = "windup"
    yield 0.4
    self.state = "idle"
    balls = []
    for k in range(1 if self.phase == 1 else 2):
        b = self.shoot(self.aim(0.3, 320) + k * 0.6, 320, size=22, color=YARN)
        b.bounce = 6
        b.range = 4000
        balls.append(b)
    run.sound.play("shoot_heavy", 0.1, self.pos)
    t = 0.0
    while t < 4.0 and any(b.alive for b in balls):
        for b in balls:
            if b.alive:  # the thread: small, slow bits that linger a few seconds
                run.bullets.append(Bullet(V(b.pos), vec_from_angle(random.uniform(0, TAU), 35), self.dmg * 0.6,
                                          "enemy", THREAD, 5, 110))
        t += 0.16
        yield 0.16
    yield 0.3


def zoomies(self, run):
    """3 a.m. zoomies: he tears from wall to wall, flinging fur both ways as he goes, a burst at every wall."""
    for k in range(self.n(3) + 1):
        self.vel = V()
        self.state = "windup"
        for _ in range(5):
            self.lock_ang = self.aim(0.25, 1000)
            yield 0.06
        yield from lock_on(self, 0.4 if k == 0 else 0.3)  # the dash lane flashes and stops following you
        self.state = "charge"
        t, drop = 0.0, 0.0
        while t < 1.2:
            self.vel = vec_from_angle(self.lock_ang, 1000)
            if t > 0.08 and near_wall(self):
                break
            drop += 0.02
            if drop >= 0.1:
                drop = 0.0
                for side in (-1, 1):
                    self.shoot(self.lock_ang + side * math.pi / 2, 120, size=6, color=THREAD)
            t += 0.02
            yield 0.02
        self.vel = V()
        self.state = "windup"
        run.fx.add_shake(6)
        self.fan(self.n(5), 60, 250, color=YARN)
        yield 0.2
    self.state = "idle"
    yield 0.5
    self.go_weak_own(run)  # worn out: asleep, Zzz


def hairball(self, run):
    """Hairballs coughed up at you: they land, burst into a ring and leave a sticky patch."""
    for i in range(self.n(4)):
        p = random.choice(targets(run))
        self.lob_at(p.pos + p.vel * 0.5, 0.75, 14, split=self.n(9), color=(120, 92, 74),
                    haz=(55, self.dmg * 0.35, 3.0, "poison", (140, 160, 90)))
        run.sound.play("shoot_heavy", 0.1, self.pos)
        yield 0.42
    yield 0.4


def laser_dot(self, run):
    """A red laser dot dances toward you, and he can't help himself: he pounces on it, again and again."""
    from .enemies import BOSS_LAND_R
    for k in range(self.n(3)):
        dot = V(self.tpos())
        for i in range(10):  # the dot wanders after you, then stops
            dot = dot.lerp(V(self.tpos()), 0.35)
            run.fx.ring(dot, 12, (255, 40, 40), 0.1)
            yield 0.06
        self.state = "air"
        self.st = 0.0
        self.jump_from = V(self.pos)
        self.jump_to = V(dot)
        self.contact = False
        for i in range(24):
            self.st = (i + 1) / 24 * 0.45
            self.pos = self.jump_from.lerp(self.jump_to, (i + 1) / 24)
            yield 0.45 / 24
        self.state = "idle"
        self.contact = True
        run.fx.add_shake(8)
        run.fx.ring(self.pos, BOSS_LAND_R, (255, 80, 80), 0.3)
        for p in run.alive_players():
            if self.pos.distance_to(p.pos) < BOSS_LAND_R + p.radius * 0.5:
                p.hurt(self.dmg, run)
        self.ring(self.n(10), 200, random.uniform(0, 1), color=THREAD)
        run.sound.play("explode", 0.1, self.pos)
        yield 0.3
    yield 0.4


def scratch(self, run):
    """Claws out: three parallel scratches at you, then three more from a new angle."""
    for k in range(self.n(2)):
        a = self.aim(0.2, 900)
        side = vec_from_angle(a + math.pi / 2, 1)
        for i in (-1, 0, 1):
            beam(run, self.pos + side * (i * 38), a, 760, 14, self.dmg, 0.25, 0.5, (255, 235, 235))
        run.sound.play("enemy_shot", pos=self.pos)
        yield 0.6
    yield 0.4


def attack_name(atk):
    """The name card shown above a boss as an attack starts, e.g. DESK TOSS."""
    return NAMES.get(atk, atk.replace("_", " ").upper()) + "."


NAMES = {"midas_touch": "MIDAS TOUCH", "hit_or_stand": "HIT OR STAND", "david_wall": "THE DAVID WALL",
         "nya_pounce": "NYA POUNCE", "laser_dot": "THE RED DOT", "glacier_wall": "GLACIER WALL"}
# attacks that don't move the boss: in phase 3 one of these can run alongside another attack
MOVING = {"bulldoze", "rampage", "stomp_chain", "shell_kick", "pipe_warp", "ground_pound", "swap_dash", "midas_touch",
          "roar", "clone_army", "hire", "quake", "spiral_arms", "summon_students", "tie_whip", "nya_pounce", "zoomies",
          "laser_dot", "glacier_wall"}  # (glacier_wall stands still, but never runs alongside another attack)


ATTACKS = dict(bulldoze=bulldoze, quake=quake, desk_toss=desk_toss, roar=roar, rampage=rampage, stomp_chain=stomp_chain,
               fireball_bounce=fireball_bounce, coin_rain=coin_rain, shell_kick=shell_kick, pipe_warp=pipe_warp,
               ground_pound=ground_pound, clone_army=clone_army, spiral_arms=spiral_arms, swap_dash=swap_dash,
               david_wall=david_wall, briefcase=briefcase, stock_crash=stock_crash, contract=contract,
               tie_whip=tie_whip, chalk_board=chalk_board, pop_quiz=pop_quiz, chalk_spray=chalk_spray,
               summon_students=summon_students, icicle_rain=icicle_rain, freeze_field=freeze_field,
               glacier_wall=glacier_wall, snowball=snowball,
               board_meeting=board_meeting, memo_storm=memo_storm, executive_order=executive_order, hire=hire,
               gold_bars=gold_bars, midas_touch=midas_touch, jackpot=jackpot, hit_or_stand=hit_or_stand,
               roulette=roulette, bust=bust, tea_service=tea_service, feather_duster=feather_duster,
               mop_sweep=mop_sweep, nya_pounce=nya_pounce, serving_trays=serving_trays, yarn_ball=yarn_ball,
               zoomies=zoomies, hairball=hairball, laser_dot=laser_dot, scratch=scratch)

STATIC = {k for k in ATTACKS if k not in MOVING}
