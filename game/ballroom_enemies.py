"""The Ball Room's enemies (floor 6): the Musical Gents, a band playing along with the floor's Bach piece.

Everything keeps time with the music (76 bpm, BEAT below):
  Drummer Thierry        sticks left and right on every beat, a kick ring every bar, speeds up into a drum roll
                         (a spiral) and a cymbal crash (a ring of shards)
  Eastell Ballet         dances round you in 3/4 (a petal ring on every bar's ONE), pirouettes (a petal spiral), then
                         a grand jete: a leap at you along a shown line
  Harpnoud van Breukelen a two-voice glissando (two streams of notes in contrary motion), then strums every string at
                         once: a fan of notes that sweeps across you
  Keyboard van Es        keys light up in a row toward you (sound columns from the floor), answered from another
                         angle, or a chord all around you
  Mika Bass              a walking bass line of big slow notes, then the drop: a red circle, a shockwave and a ring of
                         notes that fly out and come back
  Mozart Braas           conducts: on every downbeat nearby gents play faster; between, a crescendo of growing notes;
                         every fourth bar a slow ring
  Myles van der Pianist  strafes round you playing three-note chords on the beat; every bar an arpeggio that sweeps
                         across you
  Trumpeng               aims (a gold line), blares a long stream of notes that slowly follows you, then a fanfare of
                         three fans

Their draw functions only read fields that netsync sends (state, st, lock_ang, jump_to, alpha, ...), so co-op
clients see the same telegraphs. Sprites: assets/sprites/Musical/.
"""
import math
import random
import pygame
from .settings import ROOM
from .util import V, vec_from_angle, angle_to

BEAT = 60.0 / 76  # the Ball Room's tempo: its Bach piece runs at 76 bpm
TAU = math.tau

GOLD = (236, 190, 80)
GOLD_DARK = (130, 92, 30)
IVORY = (250, 240, 214)
ROSE = (232, 52, 82)
PINK = (255, 140, 200)
VIOLET = (170, 110, 255)
CRYSTAL = (190, 235, 255)
BRASS = (255, 200, 70)
INK = (24, 16, 20)
# bullet colours: saturated, readable on both the cream and the black squares
RED = (235, 40, 70)
HOTPINK = (255, 60, 170)
ROYAL = (60, 100, 255)
AMBER = (245, 160, 20)
PURPLE = (150, 70, 245)
TEAL = (0, 185, 170)
ORANGE = (255, 120, 20)


def extreme(run):
    return getattr(run, "difficulty", 1) >= 3  # D Mode


def _init(self, **kw):
    """Per-enemy fields, set on the first think() (Enemy.__init__ is shared by every enemy)."""
    if getattr(self, "_br", False):
        return False
    self._br = True
    for k, v in kw.items():
        setattr(self, k, v)
    return True


def _turn(a, b, rate):
    d = (b - a + math.pi) % TAU - math.pi
    return a + max(-rate, min(rate, d))


def _clamp_room(p, m=40):
    return V(max(ROOM.left + m, min(ROOM.right - m, p.x)), max(ROOM.top + m, min(ROOM.bottom - m, p.y)))


def _orbit(self, dt, radius, side, rate=4.5, surge=0.0):
    """Circle the target at about `radius` px."""
    tgt = V(self.tpos())
    d = self.pos - tgt
    ang = math.atan2(d.y, d.x) + side * 0.75
    goal = tgt + vec_from_angle(ang, radius)
    want = goal - self.pos
    if want.length() > 1:
        sp = self.speed * (1.0 + 0.9 * surge)
        self.steer(want.normalize() * min(sp, want.length() * 3), dt, rate)


# =============================================================================== Drummer Thierry
def ai_drums(self, dt, run):
    if _init(self, bpm=76.0, ph=0.0, beat=0, base=self.aim(), stick=1, k=0):
        self.state, self.st = "groove", 0.0
    self.vel *= 0
    self.st -= dt
    if self.state == "roll":  # the drum roll: a fast spiral
        self.lock_ang += 9.0 * dt
        if self.st <= 0:
            self.st += 0.06
            self.k += 1
            self.shoot(self.lock_ang, 205, size=8, color=RED, kind="note")
            if extreme(run):
                self.shoot(self.lock_ang + math.pi, 205, size=8, color=RED, kind="note")
            run.sound.play("br_snare", 0.03, self.pos)
            if self.k >= 14:
                n = 18 if extreme(run) else 14  # the cymbal crash
                off = random.uniform(0, TAU)
                for i in range(n):
                    self.shoot(off + TAU * i / n, 225, size=9, color=AMBER, kind="shard")
                run.fx.ring(self.pos, 120, BRASS, 0.4)
                run.fx.add_shake(5)
                run.sound.play("br_crash", 0.1, self.pos)
                self.state, self.st, self.bpm = "rest", 1.4, 76.0
        return
    if self.state == "rest":
        if self.st <= 0:
            self.state = "groove"
        return
    self.base = _turn(self.base, self.aim(), 1.2 * dt)
    self.ph += dt * self.bpm / 60
    if self.ph >= 1.0:  # a beat
        self.ph -= 1.0
        self.beat += 1
        self.stick *= -1
        self.lock_ang = self.base + self.stick * 0.32
        self.shoot(self.lock_ang, 250, size=8, color=RED, kind="note")
        run.sound.play("br_snare", 0.03, self.pos)
        if self.beat % 4 == 1:  # the kick: a small ring
            n = 10 if extreme(run) else 8
            for i in range(n):
                self.shoot(self.beat * 0.37 + TAU * i / n, 150, size=8, color=(170, 30, 40), kind="note")
            run.sound.play("br_kick", 0.06, self.pos)
    self.bpm += 8.0 * dt  # speeding up...
    if self.bpm >= 160:  # ...into a roll
        self.state, self.st, self.k = "roll", 0.0, 0
        self.lock_ang = self.base


def draw_drums(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    _body(self, surf, off, assets, flip=False, shake=2.0 if self.state == "roll" else 0)
    # two sticks over the kit: the one that just hit is down
    t = pygame.time.get_ticks() / 1000
    fast = self.state == "roll"
    for side in (-1, 1):
        up = (int(t * (14 if fast else 3)) + (side > 0)) % 2
        hx, hy = x + side * self.height * 0.28, y - self.height * 0.62
        tip = (hx + side * 10, hy - (22 if up else 6))
        pygame.draw.line(surf, INK, (hx, hy), tip, 5)
        pygame.draw.line(surf, (235, 215, 170), (hx, hy), tip, 3)


# =============================================================================== Eastell Ballet
B_PLIE, B_LEAP = 0.45, 0.32


def ai_ballet(self, dt, run):
    if _init(self, beat=0, bt=random.uniform(0.1, BEAT), side=random.choice((-1, 1)), surge=0.0,
             jump_from=V(self.pos)):
        self.state, self.st = "dance", 0.0
    self.st -= dt
    self.surge = max(0.0, self.surge - dt * 1.6)
    if self.state == "spin":  # pirouette: a two-armed petal spiral
        self.vel *= 0.85
        self.lock_ang += 7.5 * dt
        self.bt -= dt
        if self.bt <= 0:
            self.bt += 0.08
            for a in (0, math.pi):
                self.shoot(self.lock_ang + a, 185, size=8, color=HOTPINK, kind="petal")
            if extreme(run):
                self.shoot(self.lock_ang + math.pi / 2, 185, size=8, color=HOTPINK, kind="petal")
        if self.st <= 0:  # then the grand jete: the line shows where she lands
            p = run.target_player(self.pos)
            c = V(p.pos) if p is not None else V(ROOM.center)
            self.jump_to = _clamp_room(c + (c - self.pos).normalize() * 60 if c != self.pos else c, 50)
            self.jump_from = V(self.pos)
            self.state, self.st = "plie", B_PLIE
            run.sound.play("br_swish", 0.08, self.pos)
        return
    if self.state == "plie":
        self.vel *= 0.6
        if self.st <= 0:
            self.state, self.st = "leap", B_LEAP
        return
    if self.state == "leap":
        k = 1 - max(0.0, self.st) / B_LEAP
        self.vel = V()
        self.pos = self.jump_from.lerp(self.jump_to, min(1.0, k))
        if self.st <= 0:
            n = 10 if extreme(run) else 8  # she lands: a petal ring
            for i in range(n):
                self.shoot(TAU * i / n, 170, size=8, color=RED, kind="petal")
            self.state, self.st, self.bt = "dance", 0.0, BEAT
        return
    # dancing round you in 3/4
    self.bt -= dt
    if self.bt <= 0:
        self.bt += BEAT
        self.beat += 1
        if self.beat % 3 == 1:  # ONE - two - three
            self.surge = 1.0
            n = 6 + (2 if extreme(run) else 0)
            for i in range(n):
                self.shoot(self.beat * 0.41 + TAU * i / n, 165, size=8, color=HOTPINK, kind="petal")
            run.sound.play("br_swish", 0.06, self.pos)
        if self.beat % 12 == 0:  # every fourth bar: pirouette
            self.state, self.st, self.bt = "spin", 1.1, 0.0
            self.lock_ang = random.uniform(0, TAU)
            return
        if self.beat % 24 == 0:
            self.side *= -1
    _orbit(self, dt, 190 + 50 * math.sin(self.t * 0.8), self.side, 4.5, self.surge)


def draw_ballet(self, surf, off, assets):
    t = pygame.time.get_ticks() / 1000
    if self.state == "plie":  # where the leap lands
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        jx, jy = self.jump_to.x + off[0], self.jump_to.y + off[1]
        pygame.draw.line(surf, INK, (x, y), (jx, jy), 4)
        pygame.draw.line(surf, HOTPINK, (x, y), (jx, jy), 2)
        k = 1 - max(0.0, self.st) / B_PLIE
        pygame.draw.circle(surf, INK, (int(jx), int(jy)), int(36 - 14 * k), 4)
        pygame.draw.circle(surf, HOTPINK, (int(jx), int(jy)), int(36 - 14 * k), 2)
    if self.state == "spin":
        _body(self, surf, off, assets, flip=int(t * 14) % 2 == 0, bob=4 * abs(math.sin(t * 9)))
    elif self.state == "leap":
        k = 1 - max(0.0, self.st) / B_LEAP
        _body(self, surf, off, assets, lift=60 * math.sin(math.pi * min(1.0, k)), angle=-12 * self.facing)
    else:
        sway = 10 * math.sin(t * math.pi / (BEAT * 1.5))
        _body(self, surf, off, assets, angle=sway, bob=3 * abs(math.sin(t * math.pi / BEAT)))


# =============================================================================== Harpnoud van Breukelen
# 16 notes, stepwise up and down; the two voices mirror each other (contrary motion)
SCALE = [0, 1, 2, 3, 4, 3, 2, 1, 0, -1, -2, -1, 0, 2, 4, 2]


def ai_harp(self, dt, run):
    if _init(self, k=0):
        self.state, self.st = "move", random.uniform(0.6, 1.4)
    self.st -= dt
    if self.state == "move":
        self.steer(self.keep_range(280, 430), dt, 5)
        if self.st <= 0:
            self.state, self.st = "ready", 0.55
            self.lock_ang = self.aim()
            run.sound.play("br_pluck", 0.05, self.pos)
    elif self.state == "ready":
        self.vel *= 0.8
        if self.st <= 0:
            self.state, self.st, self.k = "play", 0.0, 0
    elif self.state == "play":  # the glissando: two voices
        self.vel *= 0.8
        self.lock_ang = _turn(self.lock_ang, self.aim(), 0.7 * dt)
        if self.st <= 0:
            self.st += 0.12 if extreme(run) else 0.15
            s = SCALE[self.k % len(SCALE)] * math.radians(8)
            self.shoot(self.lock_ang + 0.1 + s, 235, size=8, color=AMBER, kind="note")
            self.shoot(self.lock_ang - 0.1 - s, 235, size=8, color=ROYAL, kind="note")
            run.sound.play("br_pluck", 0.05, self.pos)
            self.k += 1
            if self.k >= (20 if extreme(run) else 14):
                self.state, self.st, self.k = "strum", 0.35, 0
                self.lock_ang = self.aim()
    elif self.state == "strum":  # every string at once, swept across you
        self.vel *= 0.8
        if self.st <= 0:
            self.st += 0.035
            n = 11 if extreme(run) else 9
            a = self.lock_ang - 0.7 + 1.4 * self.k / (n - 1)
            self.shoot(a, 270, size=8, color=AMBER, kind="note")
            self.k += 1
            if self.k >= n:
                run.sound.play("br_pluck", 0.08, self.pos)
                self.state, self.st = "rest", 1.0
    else:  # rest
        self.steer(self.keep_range(280, 430), dt, 4)
        if self.st <= 0:
            self.state, self.st = "move", random.uniform(0.9, 1.5)


def draw_harp(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    if self.state in ("ready", "strum"):  # the direction of the phrase / the strum
        for s in ((-0.7, 0.7) if self.state == "strum" else (0,)):
            end = self.pos + vec_from_angle(self.lock_ang + s, 150)
            pygame.draw.line(surf, INK, (x, y - 10), (end.x + off[0], end.y + off[1]), 4)
            pygame.draw.line(surf, AMBER, (x, y - 10), (end.x + off[0], end.y + off[1]), 2)
    _body(self, surf, off, assets, shake=1.5 if self.state == "ready" else 0)
    if self.state in ("play", "strum"):  # strings shimmering
        t = pygame.time.get_ticks() / 1000
        for i in range(5):
            if int(t * 14 + i * 3) % 3 == 0:
                sx = x - self.height * 0.22 + i * 5
                pygame.draw.line(surf, (255, 240, 190), (sx, y - self.height * 0.75), (sx, y - self.height * 0.2), 1)


# =============================================================================== Keyboard van Es
def _pipe(run, self, pos, fuse, radius=40):
    from .entities import Hazard
    if not ROOM.inflate(-16, -16).collidepoint(pos):
        return
    run.hazards.append(Hazard(pos, radius, 0, fuse, "enemy", "pipe", GOLD, fuse=fuse, burst=self.dmg))


def organ_line(self, run, ang):
    """A scale: sound columns rise from the floor one after another toward you."""
    for i in range(1, 10):
        _pipe(run, self, self.pos + vec_from_angle(ang, 40 + 78 * i), 0.75 + 0.09 * i)
    run.sound.play("br_organ", 0.1, self.pos)


def organ_chord(self, run):
    """A chord: columns all around you at once, then an outer ring."""
    c = V(self.tpos())
    _pipe(run, self, c, 1.05, 50)
    for i in range(6):
        _pipe(run, self, c + vec_from_angle(i * TAU / 6, 120), 1.05, 46)
    for i in range(8):
        _pipe(run, self, c + vec_from_angle((i + 0.5) * TAU / 8, 230), 1.45, 44)
    run.sound.play("br_organ", 0.1, self.pos)


def ai_keys(self, dt, run):
    if _init(self, n=0, voices=0):
        self.state, self.st = "idle", random.uniform(1.0, 2.0)
    self.vel *= 0
    self.st -= dt
    if self.st > 0:
        return
    if self.state == "idle":
        self.n += 1
        if self.n % 3 == 0:
            self.organ_chord(run)
            self.state, self.st = "chord", 1.8
        else:  # a scale toward you, then answered from another angle
            self.lock_ang = self.aim(0.3)
            self.organ_line(run, self.lock_ang)
            self.voices = 2 if extreme(run) else 1
            self.state, self.st = "fugue", 0.85
    elif self.state == "fugue" and self.voices > 0:
        self.voices -= 1
        self.lock_ang = self.aim() + random.choice((-1, 1)) * random.uniform(0.35, 0.6)
        self.organ_line(run, self.lock_ang)
        self.st = 0.85
    else:
        self.state, self.st = "idle", random.uniform(1.5, 2.1)


def draw_keys(self, surf, off, assets):
    on = self.state in ("fugue", "chord")
    _body(self, surf, off, assets, flip=False, shake=1.2 if on else 0)
    if on:  # the keys glow while it plays
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        glow = pygame.Surface((96, 40), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (255, 210, 120, 80), glow.get_rect())
        surf.blit(glow, glow.get_rect(center=(x, y - self.height * 0.45)))


def draw_pipe_hazard(h, surf, off):
    """Telegraph of a sound column (Hazard kind 'pipe'): a gold ring filling up and a column rising out of the floor."""
    x, y = int(h.pos.x + off[0]), int(h.pos.y + off[1])
    k = max(0.0, min(1.0, 1 - h.fuse / max(0.01, h.life)))
    r = int(h.radius)
    s = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
    pygame.draw.circle(s, (255, 214, 120, 40 + int(70 * k)), (r + 2, r + 2), max(2, int(r * k)))
    pygame.draw.circle(s, (255, 214, 120, 200), (r + 2, r + 2), r, 2)
    surf.blit(s, (x - r - 2, y - r - 2))
    ph = int(10 + 48 * k * k)
    pipe = pygame.Rect(0, 0, 14, ph)
    pipe.midbottom = (x, y + 4)
    pygame.draw.rect(surf, GOLD_DARK, pipe.inflate(4, 2))
    pygame.draw.rect(surf, GOLD, pipe)
    pygame.draw.line(surf, (255, 240, 190), (pipe.left + 3, pipe.top + 2), (pipe.left + 3, pipe.bottom - 2), 2)
    pygame.draw.ellipse(surf, INK, (pipe.left + 2, pipe.bottom - 16, 10, 6))


def pipe_blast(h, run):
    """A sound column goes off: it hurts anyone standing on it."""
    run.fx.ring(h.pos, h.radius, GOLD, 0.3)
    run.fx.burst(h.pos, (255, 226, 150), 8, h.radius * 2.5, 0.35, 4)
    run.sound.play("br_pipe", 0.07, h.pos)
    for p in run.alive_players():
        if p.pos.distance_to(h.pos) < h.radius + p.radius:
            p.hurt(h.burst, run)


# =============================================================================== Mika Bass
BASS_R, BASS_TUNE = 110, 0.8


def ai_bass(self, dt, run):
    if _init(self, k=0, bt=BEAT):
        self.state, self.st = "walk", 0.0
    self.st -= dt
    if self.state == "walk":  # a walking bass line: four big slow notes
        want = V(self.tpos()) - self.pos
        if want.length() > 120:
            self.steer(want.normalize() * self.speed, dt, 3)
        else:
            self.vel *= 0.9
        self.bt -= dt
        if self.bt <= 0:
            self.bt += BEAT
            self.k += 1
            self.shoot(self.aim(0.3, 150) + random.uniform(-0.12, 0.12), 150, size=11, color=PURPLE, kind="note",
                       dmg=self.dmg * 0.8)
            run.sound.play("br_bass", 0.06, self.pos)
            if self.k % 4 == 0:
                self.state, self.st = "tune", BASS_TUNE
                run.sound.play("br_creak", 0.1, self.pos)
    elif self.state == "tune":  # the drop is coming: red circle round him
        self.vel *= 0.8
        if self.st <= 0:
            self.bass_drop(run)
            self.state, self.st = "rest", 1.2
    else:  # rest
        self.vel *= 0.85
        if self.st <= 0:
            self.state, self.bt = "walk", BEAT


def bass_drop(self, run):
    for p in run.alive_players():
        if p.pos.distance_to(self.pos) < BASS_R + p.radius:
            p.hurt(self.dmg, run)
    n = 14 if extreme(run) else 11
    off = random.uniform(0, TAU)
    for i in range(n):
        b = self.shoot(off + TAU * i / n, 240, size=9, color=PURPLE, kind="note", dmg=self.dmg * 0.6)
        b.rev = 0.7  # the notes come back to him
    run.fx.ring(self.pos, BASS_R, VIOLET, 0.45)
    run.fx.add_shake(7)
    run.sound.play("br_kick", 0.1, self.pos)
    run.sound.play("br_bass", 0.1, self.pos)


def draw_bass(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    if self.state == "tune":
        k = 1 - max(0.0, self.st) / BASS_TUNE
        s = pygame.Surface((BASS_R * 2, BASS_R * 2), pygame.SRCALPHA)
        pygame.draw.circle(s, (255, 70, 90, 70 + int(70 * k)), (BASS_R, BASS_R), BASS_R)
        pygame.draw.circle(s, (255, 90, 90, 230), (BASS_R, BASS_R), max(4, int(BASS_R * (1 - k))), 3)
        surf.blit(s, (x - BASS_R, y - BASS_R))
    t = pygame.time.get_ticks() / 1000
    _body(self, surf, off, assets, angle=4 * math.sin(t * math.pi / BEAT),
          shake=2.5 if self.state == "tune" else 0)


# =============================================================================== Mozart Braas
def ai_mozart(self, dt, run):
    if _init(self, beat=0, bt=BEAT):
        self.state = "b1"
    self.steer(self.keep_range(250, 420), dt, 4)
    self.bt -= dt
    if self.bt > 0:
        return
    self.bt += BEAT
    self.beat += 1
    b = self.beat % 4
    self.state = "b%d" % (b + 1)
    if b == 0:  # the downbeat: every gent near him plays faster
        for e in run.enemies:
            if e is not self and not e.dead and e.active and e.pos.distance_to(self.pos) < 420:
                e.haste = max(getattr(e, "haste", 0), 2.8)
                run.fx.burst(e.pos, GOLD, 4, 90, 0.3, 3)
        run.fx.ring(self.pos, 70, GOLD, 0.35)
        run.sound.play("br_baton", 0.1, self.pos)
        if self.beat % 16 == 0:  # every fourth bar: a slow ring (a requiem)
            n = 12 if extreme(run) else 10
            self.ring(n, 140, offset=random.uniform(0, TAU), size=9, color=ROYAL, kind="note")
    else:  # beats 2-4: a crescendo, every note bigger and harder
        size, mult = ((6, 0.8), (9, 1.0), (13, 1.35))[b - 1]
        self.shoot(self.aim(0.4, 260), 230 + 25 * b, size=size + 2, color=RED, kind="note", dmg=self.dmg * mult)
        if extreme(run) and b == 3:
            self.fan(3, 30, 280, size=9, color=RED, kind="note")
        run.sound.play("br_pluck", 0.05, self.pos)


def draw_mozart(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    t = pygame.time.get_ticks() / 1000
    _body(self, surf, off, assets, bob=2 * abs(math.sin(t * math.pi / BEAT)))
    # the baton conducting a 4/4 pattern (down, left, right, up)
    pts = {"b1": (0.0, 0.2), "b2": (-0.6, 0.0), "b3": (0.6, 0.0), "b4": (0.1, -0.5)}
    dx, dy = pts.get(self.state, (0, 0))
    hand = (x + self.height * 0.4 * (-1 if self.facing < 0 else 1), y - self.height * 0.35)
    tip = (hand[0] + dx * 30, hand[1] + dy * 30 - 18)
    pygame.draw.line(surf, INK, hand, tip, 4)
    pygame.draw.line(surf, (250, 250, 245), hand, tip, 2)
    if self.state == "b1":
        pygame.draw.circle(surf, GOLD, (int(tip[0]), int(tip[1])), 5)


# =============================================================================== Myles van der Pianist
def ai_pianist(self, dt, run):
    if _init(self, beat=0, bt=random.uniform(0.2, BEAT), side=random.choice((-1, 1)), k=0):
        self.state, self.st = "play", 0.0
    self.st -= dt
    if self.state == "arp":  # an arpeggio swept across you
        self.vel *= 0.85
        if self.st <= 0:
            self.st += 0.05
            n = 10 if extreme(run) else 8
            a = self.lock_ang + self.side * (-0.9 + 1.8 * self.k / (n - 1))
            self.shoot(a, 250, size=8, color=ROYAL, kind="note")
            run.sound.play("br_pluck", 0.03, self.pos)
            self.k += 1
            if self.k >= n:
                self.state, self.bt = "play", BEAT
        return
    _orbit(self, dt, 330, self.side, 3.5)
    self.bt -= dt
    if self.bt <= 0:
        self.bt += BEAT
        self.beat += 1
        if self.beat % 4 == 0:  # every bar: an arpeggio
            self.state, self.st, self.k = "arp", 0.25, 0
            self.lock_ang = self.aim()
            self.side *= -1
        else:  # a three-note chord on the beat
            self.fan(3, 24, 240, size=8, color=TEAL, kind="note")
            run.sound.play("br_pluck", 0.04, self.pos)


def draw_pianist(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    if self.state == "arp" and self.st > 0.06:  # the wind-up before the arpeggio: where it sweeps
        for s in (-0.9, 0.9):
            end = self.pos + vec_from_angle(self.lock_ang + s, 130)
            pygame.draw.line(surf, INK, (x, y - 10), (end.x + off[0], end.y + off[1]), 3)
            pygame.draw.line(surf, ROYAL, (x, y - 10), (end.x + off[0], end.y + off[1]), 1)
    t = pygame.time.get_ticks() / 1000
    _body(self, surf, off, assets, bob=3 * abs(math.sin(t * math.pi / BEAT)))
    if self.state == "arp":  # keys lighting up
        for i in range(6):
            if int(t * 16 + i * 2) % 3 == 0:
                pygame.draw.circle(surf, CRYSTAL, (int(x - 20 + i * 8), int(y - self.height * 0.08)), 3)


# =============================================================================== Trumpeng
T_AIM, T_BLARE = 0.6, 0.9


def ai_trumpet(self, dt, run):
    if _init(self, k=0):
        self.state, self.st = "move", random.uniform(0.8, 1.6)
    self.st -= dt
    if self.state == "move":
        self.steer(self.keep_range(300, 450), dt, 5)
        if self.st <= 0:
            self.state, self.st = "aim", T_AIM
            self.lock_ang = self.aim()
    elif self.state == "aim":  # the gold line: where the blare goes
        self.vel *= 0.8
        self.lock_ang = _turn(self.lock_ang, self.aim(), 1.5 * dt)
        if self.st <= 0:
            self.state, self.st, self.k = "blare", T_BLARE, 0
            run.sound.play("br_trumpet", 0.08, self.pos)
    elif self.state == "blare":  # a long stream of notes that slowly follows you
        self.vel *= 0.8
        self.lock_ang = _turn(self.lock_ang, self.aim(), 0.45 * dt)
        self.k -= dt
        if self.k <= 0:
            self.k += 0.06 if extreme(run) else 0.075
            self.shoot(self.lock_ang + random.uniform(-0.04, 0.04), 320, size=8, color=ORANGE, kind="note",
                       dmg=self.dmg * 0.7)
        if self.st <= 0:
            self.state, self.st, self.k = "fanfare", 0.0, 0
    elif self.state == "fanfare":  # three fans on the beat
        self.vel *= 0.8
        if self.st <= 0:
            self.st += BEAT * 0.5
            self.fan(5 if self.k < 2 else 7, 50 if self.k < 2 else 70, 260, size=8, color=ORANGE, kind="note")
            run.sound.play("br_trumpet", 0.05, self.pos)
            self.k += 1
            if self.k >= 3:
                self.state, self.st = "move", random.uniform(1.4, 2.2)


def draw_trumpet(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    if self.state == "aim":
        k = 1 - max(0.0, self.st) / T_AIM
        end = self.pos + vec_from_angle(self.lock_ang, 260 + 200 * k)
        pygame.draw.line(surf, INK, (x, y - self.height * 0.35), (end.x + off[0], end.y + off[1]), 3 + int(3 * k))
        pygame.draw.line(surf, ORANGE, (x, y - self.height * 0.35), (end.x + off[0], end.y + off[1]), 1 + int(3 * k))
    _body(self, surf, off, assets, shake=1.5 if self.state == "blare" else 0)


# =============================================================================== shared drawing
def _body(self, surf, off, assets, angle=0.0, bob=0.0, scale=1.0, lift=0.0, alpha=None, shake=0.0, shadow=True,
          flip=None):
    """The enemy's sprite with shadow, hit flash, elite / chill tint, elite ring and hp bar."""
    from . import content as C
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    if shake:
        x += random.uniform(-shake, shake)
    if shadow:
        sh = self.radius * 2.2
        pygame.draw.ellipse(surf, (0, 0, 0), (x - sh / 2, y + self.radius * 0.4, sh, sh * 0.3))
    variant, tint = None, None
    if self.flash > 0:
        variant = "flash"
    elif self.elite:
        variant, tint = "tint", C.ELITES[self.elite]["color"]
    elif getattr(self, "chill_t", 0) > 0:
        variant, tint = "tint", (150, 210, 255)
    fl = (self.facing < 0) if flip is None else flip
    img = assets.get(self.sprite, int(self.height * scale), flip=fl, variant=variant, tint=tint)
    if angle:
        img = pygame.transform.rotate(img, angle)
    rect = img.get_rect(midbottom=(x, y + self.radius * 0.6 - bob - lift))
    if alpha is not None and alpha < 255:
        img = img.copy()
        img.set_alpha(alpha)
    surf.blit(img, rect)
    if self.elite:
        pygame.draw.circle(surf, C.ELITES[self.elite]["color"], (int(x), int(y + self.radius * 0.5)),
                           int(self.radius * 1.1), 2)
    if self.hp < self.max_hp or getattr(self, "elite_shield", 0) < getattr(self, "max_elite_shield", 0):
        w = max(30, int(self.radius * 2))
        bx, by = int(x - w / 2), int(rect.top - 8)
        pygame.draw.rect(surf, (20, 0, 0), (bx - 1, by - 1, w + 2, 6))
        pygame.draw.rect(surf, (230, 50, 60), (bx, by, int(w * max(0, self.hp) / self.max_hp), 4))
        res = getattr(self, "resist", 0) or 0
        if res >= 20:
            from .enemies import draw_res_shield
            draw_res_shield(surf, bx - 8, by + 2, 5, (255, 205, 90) if res >= 35 else (190, 200, 220))
        if getattr(self, "max_elite_shield", 0):
            pygame.draw.rect(surf, (120, 160, 255), (bx, by - 4, int(w * self.elite_shield / self.max_elite_shield), 3))


def draw_bullet(b, surf, x, y):
    """Ball Room bullet kinds. Returns True when it drew the bullet."""
    k = b.kind
    s = b.size
    if k == "note":  # a quaver: head, stem, flag
        hx, hy = int(x - s * 0.3), int(y + s * 0.4)
        pygame.draw.ellipse(surf, INK, (hx - s - 2, hy - s * 0.7 - 2, s * 2 + 4, s * 1.4 + 4))
        pygame.draw.ellipse(surf, b.color, (hx - s, hy - s * 0.7, s * 2, s * 1.4))
        top = (hx + s - 1, hy - s * 2.6)
        pygame.draw.line(surf, INK, (hx + s - 1, hy), top, 4)
        pygame.draw.line(surf, b.color, (hx + s - 1, hy), top, 2)
        pygame.draw.line(surf, b.color, top, (top[0] + s * 0.9, top[1] + s * 1.1), 3)
        return True
    if k == "petal":
        ang = math.degrees(math.atan2(-b.vel.y, b.vel.x))
        ps = pygame.Surface((s * 3 + 4, s * 2 + 4), pygame.SRCALPHA)
        pygame.draw.ellipse(ps, INK, ps.get_rect())
        pygame.draw.ellipse(ps, b.color, ps.get_rect().inflate(-4, -4))
        pygame.draw.ellipse(ps, (255, 200, 215), (s * 0.6, s * 0.5, s * 1.2, s * 0.6))
        ps = pygame.transform.rotate(ps, ang)
        surf.blit(ps, ps.get_rect(center=(x, y)))
        return True
    if k == "shard":
        ang = math.atan2(b.vel.y, b.vel.x)
        pts = [(x + math.cos(ang) * s * 1.8, y + math.sin(ang) * s * 1.8),
               (x + math.cos(ang + 1.9) * s * 0.8, y + math.sin(ang + 1.9) * s * 0.8),
               (x - math.cos(ang) * s * 1.2, y - math.sin(ang) * s * 1.2),
               (x + math.cos(ang - 1.9) * s * 0.8, y + math.sin(ang - 1.9) * s * 0.8)]
        pygame.draw.polygon(surf, INK, [(px + (px - x) * 0.25, py + (py - y) * 0.25) for px, py in pts])
        pygame.draw.polygon(surf, b.color, [((px + x) / 2 * 0.3 + px * 0.7, (py + y) / 2 * 0.3 + py * 0.7)
                                            for px, py in pts])
        pygame.draw.line(surf, (255, 255, 255), pts[0], pts[2], 1)
        return True
    return False


def make_sprite(key):
    """Sprites drawn in code: none any more (the Musical Gents are pictures in assets/sprites/Musical)."""
    return None


AI = {"mg_drums": ai_drums, "mg_ballet": ai_ballet, "mg_harp": ai_harp, "mg_keys": ai_keys, "mg_bass": ai_bass,
      "mg_mozart": ai_mozart, "mg_pianist": ai_pianist, "mg_trumpet": ai_trumpet}
METHODS = {"organ_line": organ_line, "organ_chord": organ_chord, "bass_drop": bass_drop}
DRAW = {"mg_drums": draw_drums, "mg_ballet": draw_ballet, "mg_harp": draw_harp, "mg_keys": draw_keys,
        "mg_bass": draw_bass, "mg_mozart": draw_mozart, "mg_pianist": draw_pianist, "mg_trumpet": draw_trumpet}
PHASE = ()                 # nobody floats over the banquet tables (Eastell's leap is a straight line)
NO_CONTACT = ("mg_keys",)  # the keyboard hurts through its sound columns
DESC = {"mg_drums": "Sticks left and right on every beat, a kick ring every bar, speeds up into a drum roll (a "
                    "spiral) and a cymbal crash (a ring of shards).",
        "mg_ballet": "Dances round you in 3/4 (petals on every bar's ONE), pirouettes in a petal spiral, then leaps "
                     "at you along the pink line.",
        "mg_harp": "A two-voice glissando in contrary motion, then strums every string: a fan of notes sweeping "
                   "across you.",
        "mg_keys": "Keys light up in a row toward you, answered from another angle, or in a chord all around you. "
                   "Don't stand on the gold rings.",
        "mg_bass": "Walks a bass line of big slow notes, then the drop: a red circle, a shockwave and notes that "
                   "fly out and come back.",
        "mg_mozart": "Conducts: on every downbeat nearby gents play faster; between, a crescendo of growing notes. "
                     "Kill first!",
        "mg_pianist": "Strafes round you playing three-note chords on the beat; every bar an arpeggio sweeps across "
                      "you.",
        "mg_trumpet": "Aims (the gold line), blares a long stream of notes that slowly follows you, then a fanfare of "
                      "three fans."}
