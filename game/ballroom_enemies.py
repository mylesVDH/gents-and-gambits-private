"""The Ball Room's own enemies (floor 6): a baroque ball where the music is the threat.

Everything keeps time with the floor's Bach piece (76 bpm, BEAT below):
  Waltzers       a dancing couple circling you in 3/4; every bar's ONE throws a ring of rose petals
  Harpsichordist plays a two-voice invention: two streams of notes in contrary motion around you
  Organist       a pipe organ; organ pipes erupt in a row toward you (a fugue: a second voice answers), or in a
                 chord around you
  Chandelier     hangs over you, creaks, crashes down; its crystals fly out and come back
  Masquerader    vanishes, its mask shows where it will reappear beside you, then a fan slash
  Metronome      fires on every tick of its pendulum and speeds up (accelerando) until it rings a bell
  Maestro        conducts: on every downbeat nearby enemies speed up; between, a crescendo of growing notes

They are drawn in code (make_sprite, used by Assets for "Ballroom/..." keys) so they need no image files. Their
draw functions only read fields that netsync sends (state, st, lock_ang, jump_to, alpha, ...), so co-op clients
see the same telegraphs.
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
VIOLET = (170, 110, 255)
CRYSTAL = (190, 235, 255)
INK = (24, 16, 20)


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


# =============================================================================== Waltzers
def ai_waltz(self, dt, run):
    """Circle the target in wide, breathing loops; a surge and a petal ring on every bar's ONE (3/4 time)."""
    if _init(self, beat=0, bt=random.uniform(0.1, BEAT), orbit=random.choice((-1, 1)),
             wr=random.uniform(150, 230), surge=0.0):
        self.state = "dance"
    self.bt -= dt
    self.surge = max(0.0, self.surge - dt * 1.6)
    if self.bt <= 0:
        self.bt += BEAT
        self.beat += 1
        if self.beat % 3 == 1:  # ONE - two - three
            self.surge = 1.0
            big = self.beat % 12 == 1
            n = (12 if big else 7) + (3 if extreme(run) else 0)
            off = self.beat * 0.41
            for i in range(n):
                self.shoot(off + TAU * i / n, 150 if big else 175, size=7, color=ROSE, kind="petal")
            run.sound.play("br_swish", 0.08, self.pos)
        if self.beat % 24 == 0:
            self.orbit *= -1
    tgt = V(self.tpos())
    d = self.pos - tgt
    ang = math.atan2(d.y, d.x) + self.orbit * 0.75
    goal = tgt + vec_from_angle(ang, self.wr + 60 * math.sin(self.t * 0.8))
    want = goal - self.pos
    if want.length() > 1:
        sp = self.speed * (1.0 + 0.9 * self.surge)
        self.steer(want.normalize() * min(sp, want.length() * 3), dt, 4.5)


def draw_waltz(self, surf, off, assets):
    t = getattr(self, "t", pygame.time.get_ticks() / 1000)
    sway = 14 * math.sin(t * math.pi / (BEAT * 1.5))  # one sway per 3/4 bar
    _body(self, surf, off, assets, angle=sway, bob=3 * abs(math.sin(t * math.pi / BEAT)))


# =============================================================================== Harpsichordist
# 16 sixteenths: stepwise up and down like an invention; the two voices mirror each other (contrary motion)
SCALE = [0, 1, 2, 3, 4, 3, 2, 1, 0, -1, -2, -1, 0, 2, 4, 2]


def ai_harpsi(self, dt, run):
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
    elif self.state == "play":
        self.vel *= 0.8
        self.lock_ang = _turn(self.lock_ang, self.aim(), 0.7 * dt)  # the melody follows you, slowly
        if self.st <= 0:
            self.st += 0.12 if extreme(run) else 0.15
            s = SCALE[self.k % len(SCALE)] * math.radians(8)
            self.shoot(self.lock_ang + 0.1 + s, 235, size=7, color=GOLD, kind="note")
            self.shoot(self.lock_ang - 0.1 - s, 235, size=7, color=IVORY, kind="note")
            run.sound.play("br_pluck", 0.05, self.pos)
            self.k += 1
            if self.k >= (24 if extreme(run) else 16):
                self.state, self.st = "rest", 0.9
    else:  # rest
        self.steer(self.keep_range(280, 430), dt, 4)
        if self.st <= 0:
            self.state, self.st = "move", random.uniform(0.9, 1.5)


def draw_harpsi(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    if self.state == "ready":  # the phrase's direction
        end = self.pos + vec_from_angle(self.lock_ang, 150)
        pygame.draw.line(surf, GOLD, (x, y - 10), (end.x + off[0], end.y + off[1]), 2)
    _body(self, surf, off, assets, shake=1.5 if self.state == "ready" else 0)
    if self.state == "play":  # keys lighting up as it plays
        t = pygame.time.get_ticks() / 1000
        for i in range(5):
            if int(t * 12 + i * 3) % 4 == 0:
                pygame.draw.circle(surf, GOLD, (int(x - 18 + i * 9), int(y - self.height * 0.25)), 3)


# =============================================================================== Organist
def _pipe(run, self, pos, fuse, radius=40):
    from .entities import Hazard
    if not ROOM.inflate(-16, -16).collidepoint(pos):
        return
    run.hazards.append(Hazard(pos, radius, 0, fuse, "enemy", "pipe", GOLD, fuse=fuse, burst=self.dmg))


def organ_line(self, run, ang):
    for i in range(1, 10):
        _pipe(run, self, self.pos + vec_from_angle(ang, 40 + 78 * i), 0.75 + 0.09 * i)
    run.sound.play("br_organ", 0.1, self.pos)


def organ_chord(self, run):
    c = V(self.tpos())
    _pipe(run, self, c, 1.05, 50)
    for i in range(6):
        _pipe(run, self, c + vec_from_angle(i * TAU / 6, 120), 1.05, 46)
    for i in range(8):
        _pipe(run, self, c + vec_from_angle((i + 0.5) * TAU / 8, 230), 1.45, 44)
    run.sound.play("br_organ", 0.1, self.pos)


def ai_organ(self, dt, run):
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
        else:  # a fugue: the subject, then the answer(s) from another angle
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


def draw_organ(self, surf, off, assets):
    on = self.state in ("fugue", "chord")
    _body(self, surf, off, assets, shake=1.2 if on else 0)
    if on:  # the pipes glow while it plays
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        glow = pygame.Surface((90, 60), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (255, 210, 120, 70), glow.get_rect())
        surf.blit(glow, glow.get_rect(center=(x, y - self.height * 0.55)))


def draw_pipe_hazard(h, surf, off):
    """Telegraph of an organ pipe (Hazard kind 'pipe'): a gold ring filling up and a pipe rising out of the floor."""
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
    pygame.draw.ellipse(surf, INK, (pipe.left + 2, pipe.bottom - 16, 10, 6))  # the mouth


def pipe_blast(h, run):
    """An organ pipe sounds: a column of light that hurts anyone standing on it."""
    run.fx.ring(h.pos, h.radius, GOLD, 0.3)
    run.fx.burst(h.pos, (255, 226, 150), 8, h.radius * 2.5, 0.35, 4)
    run.sound.play("br_pipe", 0.07, h.pos)
    for p in run.alive_players():
        if p.pos.distance_to(h.pos) < h.radius + p.radius:
            p.hurt(h.burst, run)


# =============================================================================== Chandelier
CH_HOVER, CH_CREAK, CH_DROP, CH_DOWN, CH_RISE = 2.4, 0.85, 0.22, 1.5, 0.6


def ai_chandelier(self, dt, run):
    if _init(self):
        self.state, self.st = "hover", random.uniform(1.2, 2.2)
    self.st -= dt
    if self.state == "hover":
        want = V(self.tpos()) - self.pos
        if want.length() > 4:
            self.steer(want.normalize() * min(self.speed, want.length() * 2.5), dt, 3)
        if self.st <= 0:
            self.state, self.st = "creak", CH_CREAK
            run.sound.play("br_creak", 0.1, self.pos)
    elif self.state == "creak":
        self.vel *= 0.85
        if self.st <= 0:
            self.state, self.st = "drop", CH_DROP
            self.vel = V()
    elif self.state == "drop":
        if self.st <= 0:
            self.chandelier_crash(run)
            self.state, self.st = "down", CH_DOWN
    elif self.state == "down":
        self.vel *= 0.5
        if self.st <= 0:
            self.state, self.st = "rise", CH_RISE
    else:  # rise
        if self.st <= 0:
            self.state, self.st = "hover", random.uniform(CH_HOVER - 0.5, CH_HOVER + 0.5)


def chandelier_crash(self, run):
    for p in run.alive_players():
        if p.pos.distance_to(self.pos) < 92 + p.radius:
            p.hurt(self.dmg, run)
    n = 14 if extreme(run) else 10
    off = random.uniform(0, TAU)
    for i in range(n):
        b = self.shoot(off + TAU * i / n, 270, size=7, color=CRYSTAL, kind="shard", dmg=self.dmg * 0.55)
        b.rev = 0.6  # the crystals fly back to it
    run.fx.ring(self.pos, 92, CRYSTAL, 0.4)
    run.fx.burst(self.pos, CRYSTAL, 22, 320, 0.5, 4)
    run.fx.add_shake(8)
    run.sound.play("br_chime", 0.1, self.pos)


def _ch_height(self):
    """0 = on the floor, 1 = hanging up high (drawn bigger: closer to the camera)."""
    st = max(0.0, self.st)
    return {"hover": 1.0, "creak": 1.0, "drop": st / CH_DROP, "down": 0.0,
            "rise": 1 - st / CH_RISE}.get(self.state, 1.0)


def draw_chandelier(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    h = _ch_height(self)
    # its shadow / landing zone on the floor
    rad = 92
    s = pygame.Surface((rad * 2, rad * 2), pygame.SRCALPHA)
    a = 60 + int(80 * (1 - h)) if self.state != "creak" else 150
    col = (255, 70, 80, a) if self.state in ("creak", "drop") else (0, 0, 0, a)
    pygame.draw.circle(s, col, (rad, rad), int(rad * (0.55 + 0.45 * (1 - h)) if self.state != "creak" else rad))
    if self.state == "creak":
        k = 1 - max(0.0, self.st) / CH_CREAK
        pygame.draw.circle(s, (255, 90, 90, 220), (rad, rad), max(4, int(rad * (1 - k))), 3)
    surf.blit(s, (x - rad, y - rad))
    t = pygame.time.get_ticks() / 1000
    sway = 6 * math.sin(t * 2.2) * h + (random.uniform(-4, 4) if self.state == "creak" else 0)
    _body(self, surf, off, assets, angle=sway, scale=1.0 + 0.55 * h, lift=26 * h, shadow=False)


# =============================================================================== Masquerader
M_VANISH, M_HIDDEN, M_APPEAR = 0.3, 0.6, 0.28


def ai_masque(self, dt, run):
    if _init(self):
        self.state, self.st = "glide", random.uniform(0.8, 1.6)
    self.st -= dt
    if self.state == "glide":
        self.steer(self.keep_range(170, 290), dt, 5)
        if self.st <= 0:
            self.state, self.st = "vanish", M_VANISH
            run.sound.play("br_swish", 0.08, self.pos)
    elif self.state == "vanish":
        self.vel *= 0.8
        self.alpha = int(255 * max(0.0, self.st) / M_VANISH)
        if self.st <= 0:
            p = run.target_player(self.pos)
            c = V(p.pos) if p is not None else V(ROOM.center)
            mv = V(p.vel) if p is not None and p.vel.length() > 20 else vec_from_angle(random.uniform(0, TAU), 1)
            side = V(-mv.y, mv.x).normalize() * random.choice((-1, 1))
            self.jump_to = _clamp_room(c + side * 130 + mv.normalize() * 40, 50)
            self.state, self.st = "hidden", M_HIDDEN * (0.75 if extreme(run) else 1)
            self.alpha, self.invuln, self.vel = 0, True, V()
    elif self.state == "hidden":
        if self.st <= 0:
            self.pos = V(self.jump_to)
            self.state, self.st, self.invuln = "appear", M_APPEAR, False
    elif self.state == "appear":
        self.alpha = int(255 * (1 - max(0.0, self.st) / M_APPEAR))
        if self.st <= 0:
            self.alpha = 255
            n = 7 if extreme(run) else 5
            self.fan(n, 70, 250, color=VIOLET, kind="petal")
            run.sound.play("br_swish", 0.05, self.pos)
            self.state, self.st = "glide", random.uniform(1.3, 2.0)


def draw_masque(self, surf, off, assets):
    if self.state == "hidden":  # where it will reappear: its mask, fading in
        jx, jy = self.jump_to.x + off[0], self.jump_to.y + off[1]
        k = 1 - max(0.0, self.st) / M_HIDDEN
        img = assets.get(self.sprite, int(self.height * 0.9)).copy()
        img.set_alpha(int(40 + 150 * k))
        surf.blit(img, img.get_rect(center=(jx, jy - self.height * 0.3)))
        pygame.draw.circle(surf, VIOLET, (int(jx), int(jy)), int(34 - 14 * k), 2)
        return
    if self.alpha <= 0:
        return
    t = pygame.time.get_ticks() / 1000
    _body(self, surf, off, assets, angle=8 * math.sin(t * 3), bob=4 * math.sin(t * 2.5), alpha=self.alpha)


# =============================================================================== Metronome
def ai_metronome(self, dt, run):
    if _init(self, bpm=76.0, ph=0.0, base=self.aim()):
        self.state = "tick"
    self.vel *= 0
    if self.state == "ding":
        self.st -= dt
        self.lock_ang = self.base
        if self.st <= 0:
            self.state, self.bpm = "tick", 76.0
        return
    self.base = _turn(self.base, self.aim(), 1.0 * dt)
    prev = self.ph
    self.ph += dt * self.bpm / 60 * (math.pi / 2)  # a tick every quarter swing: left, middle, right, middle
    amp = math.radians(55)
    self.lock_ang = self.base + amp * math.sin(self.ph)
    if int(self.ph / (math.pi / 2)) != int(prev / (math.pi / 2)):
        self.shoot(self.lock_ang, 255, size=7, color=(200, 150, 90), kind="note")
        if extreme(run):
            self.shoot(self.lock_ang + math.pi, 220, size=6, color=(200, 150, 90), kind="note")
        run.sound.play("br_tick", 0.03, self.pos)
    self.bpm += 7.5 * dt  # accelerando
    if self.bpm >= 172:
        self.ring(14, 185, offset=self.base, size=8, color=GOLD, kind="note")
        run.sound.play("br_ding", 0.1, self.pos)
        self.state, self.st = "ding", 1.3


def draw_metronome(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    _body(self, surf, off, assets, flip=False)
    # the pendulum: swings on its pivot; its weight points where the next tick goes
    pivot = (x, y - self.height * 0.18)
    tip = (pivot[0] + math.cos(self.lock_ang) * self.height * 0.55, pivot[1] + math.sin(self.lock_ang) * self.height * 0.55)
    pygame.draw.line(surf, INK, pivot, tip, 4)
    pygame.draw.line(surf, (230, 220, 200), pivot, tip, 2)
    pygame.draw.circle(surf, GOLD if self.state != "ding" else (255, 255, 255), (int(tip[0]), int(tip[1])), 6)
    pygame.draw.circle(surf, INK, (int(tip[0]), int(tip[1])), 6, 1)


# =============================================================================== Maestro
def ai_maestro(self, dt, run):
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
    if b == 0:  # the downbeat: everyone near him plays faster
        n = 0
        for e in run.enemies:
            if e is not self and not e.dead and e.active and e.pos.distance_to(self.pos) < 420:
                e.haste = max(getattr(e, "haste", 0), 2.8)
                run.fx.burst(e.pos, GOLD, 4, 90, 0.3, 3)
                n += 1
        run.fx.ring(self.pos, 70, GOLD, 0.35)
        run.sound.play("br_baton", 0.1, self.pos)
    else:  # beats 2-4: a crescendo, every note bigger and harder
        size, mult = ((6, 0.8), (9, 1.0), (13, 1.35))[b - 1]
        self.shoot(self.aim(0.4, 260), 230 + 25 * b, size=size, color=GOLD, kind="note", dmg=self.dmg * mult)
        if extreme(run) and b == 3:
            self.fan(3, 30, 280, size=8, color=GOLD, kind="note")
        run.sound.play("br_pluck", 0.05, self.pos)


def draw_maestro(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    _body(self, surf, off, assets)
    # the baton conducting a 4/4 pattern (down, left, right, up)
    pts = {"b1": (0.0, 0.2), "b2": (-0.6, 0.0), "b3": (0.6, 0.0), "b4": (0.1, -0.5)}
    dx, dy = pts.get(self.state, (0, 0))
    hand = (x + self.height * 0.18 * (-1 if self.facing < 0 else 1), y - self.height * 0.62)
    tip = (hand[0] + dx * 26, hand[1] + dy * 26 - 14)
    pygame.draw.line(surf, (250, 250, 245), hand, tip, 2)
    if self.state == "b1":
        pygame.draw.circle(surf, GOLD, (int(tip[0]), int(tip[1])), 4)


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
        pygame.draw.polygon(surf, (40, 80, 110), pts)
        pygame.draw.polygon(surf, b.color, [((px + x) / 2 * 0.3 + px * 0.7, (py + y) / 2 * 0.3 + py * 0.7)
                                            for px, py in pts])
        pygame.draw.line(surf, (255, 255, 255), pts[0], pts[2], 1)
        return True
    return False


# =============================================================================== sprites (drawn in code)
def _person(s, cx, top, coat, wig=None, hair=(60, 40, 30), skin=(238, 205, 178), w=40, h=150):
    """A small baroque figure: legs, tailcoat, white jabot, head with hair or a powdered wig."""
    head_r = int(w * 0.33)
    hy = top + head_r
    body = pygame.Rect(0, 0, w, int(h * 0.46))
    body.midtop = (cx, hy + head_r - 2)
    leg_top = body.bottom - 4
    for dx in (-w * 0.22, w * 0.22):  # legs
        pygame.draw.rect(s, (20, 16, 22), (cx + dx - 6, leg_top, 12, top + h - leg_top))
        pygame.draw.ellipse(s, (10, 8, 10), (cx + dx - 9, top + h - 8, 18, 9))
    tails = [(body.left + 4, body.bottom - 6), (body.left - 4, body.bottom + 26), (cx - 2, body.bottom + 6),
             (body.right + 4, body.bottom + 26), (body.right - 4, body.bottom - 6)]
    pygame.draw.polygon(s, coat, tails)
    pygame.draw.rect(s, coat, body, border_radius=10)
    pygame.draw.rect(s, tuple(max(0, c - 30) for c in coat), body, 2, border_radius=10)
    pygame.draw.polygon(s, (250, 248, 240), [(cx - 9, body.top + 2), (cx + 9, body.top + 2), (cx, body.top + 30)])
    for k in range(3):
        pygame.draw.circle(s, GOLD, (cx, body.top + 36 + k * 12), 2)
    pygame.draw.circle(s, skin, (cx, hy), head_r)
    if wig:
        pygame.draw.circle(s, wig, (cx, hy - head_r * 0.35), int(head_r * 1.05))
        for dx in (-1, 1):
            for k in range(2):
                pygame.draw.circle(s, wig, (int(cx + dx * head_r * 0.95), int(hy + k * head_r * 0.5)),
                                   int(head_r * 0.42))
        pygame.draw.ellipse(s, skin, (cx - head_r * 0.7, hy - head_r * 0.35, head_r * 1.4, head_r * 1.2))
    else:
        pygame.draw.ellipse(s, hair, (cx - head_r, hy - head_r - 2, head_r * 2, head_r * 1.15))
    for dx in (-0.32, 0.32):
        pygame.draw.circle(s, INK, (int(cx + dx * head_r), int(hy + head_r * 0.15)), 2)
    return body


def _spr_waltzers():
    s = pygame.Surface((170, 210), pygame.SRCALPHA)
    # the lady: a wide red gown
    gown = [(98, 92), (138, 92), (166, 202), (70, 202)]
    pygame.draw.polygon(s, (150, 18, 40), gown)
    for k in range(5):
        x0 = 82 + k * 18
        pygame.draw.line(s, (110, 10, 30), (106 + k * 6, 96), (x0, 200), 2)
    pygame.draw.polygon(s, ROSE, [(100, 60), (136, 60), (140, 96), (96, 96)])
    pygame.draw.rect(s, GOLD, (96, 92, 44, 5))
    pygame.draw.circle(s, (240, 208, 182), (118, 44), 15)
    pygame.draw.circle(s, (92, 52, 28), (120, 30), 14)  # an updo
    pygame.draw.circle(s, (92, 52, 28), (130, 22), 8)
    pygame.draw.circle(s, GOLD, (128, 33), 3)
    for dx in (-5, 5):
        pygame.draw.circle(s, INK, (118 + dx, 46), 2)
    # the gentleman
    _person(s, 62, 18, (26, 22, 30), hair=(40, 26, 20), w=46, h=186)
    # joined hands, raised
    pygame.draw.line(s, (26, 22, 30), (80, 70), (96, 40), 7)
    pygame.draw.line(s, ROSE, (104, 66), (96, 40), 6)
    pygame.draw.circle(s, (240, 208, 182), (96, 38), 6)
    return s


def _spr_harpsichordist():
    s = pygame.Surface((180, 190), pygame.SRCALPHA)
    _person(s, 70, 4, (40, 70, 140), wig=(240, 238, 232), w=44, h=150)
    # the harpsichord in front: a wing-shaped case on legs, lid open
    case = [(18, 112), (172, 112), (172, 128), (120, 150), (18, 150)]
    pygame.draw.polygon(s, (88, 36, 20), case)
    pygame.draw.polygon(s, GOLD, case, 3)
    pygame.draw.polygon(s, (60, 24, 14), [(30, 112), (160, 112), (150, 60)])  # the open lid
    pygame.draw.polygon(s, GOLD, [(30, 112), (160, 112), (150, 60)], 2)
    pygame.draw.rect(s, IVORY, (26, 118, 92, 14))
    for i in range(12):
        pygame.draw.line(s, INK, (26 + i * 7.6, 118), (26 + i * 7.6, 132), 1)
        if i % 7 not in (2, 6):
            pygame.draw.rect(s, INK, (30 + i * 7.6, 118, 4, 8))
    for lx in (30, 160):
        pygame.draw.rect(s, (60, 24, 14), (lx, 150, 8, 38))
        pygame.draw.rect(s, GOLD, (lx, 182, 8, 6))
    return s


def _spr_organist():
    s = pygame.Surface((200, 220), pygame.SRCALPHA)
    case = pygame.Rect(10, 70, 180, 140)
    pygame.draw.rect(s, (70, 30, 18), case, border_radius=6)
    pygame.draw.rect(s, GOLD, case, 3, border_radius=6)
    heights = [60, 86, 110, 132, 150, 132, 110, 86, 60]
    for i, hgt in enumerate(heights):  # the pipe front
        x = 22 + i * 19
        r = pygame.Rect(x, 150 - hgt, 14, hgt)
        pygame.draw.rect(s, (200, 200, 210) if i % 2 else GOLD, r, border_radius=6)
        pygame.draw.rect(s, (90, 90, 100) if i % 2 else GOLD_DARK, r, 2, border_radius=6)
        pygame.draw.ellipse(s, INK, (x + 2, 134, 10, 6))
    pygame.draw.rect(s, (52, 22, 12), (24, 160, 152, 26))  # console
    for row in range(2):
        pygame.draw.rect(s, IVORY, (32, 164 + row * 10, 136, 7))
    pygame.draw.rect(s, (40, 16, 10), (20, 196, 160, 14))
    pygame.draw.circle(s, (240, 238, 232), (100, 152), 12)  # the organist's wig, from behind
    return s


def _spr_chandelier():
    s = pygame.Surface((200, 170), pygame.SRCALPHA)
    pygame.draw.line(s, GOLD_DARK, (100, 0), (100, 40), 4)
    for rad, y, n in ((80, 108, 8), (52, 76, 6)):
        pygame.draw.ellipse(s, GOLD_DARK, (100 - rad, y - 10, rad * 2, 20), 5)
        pygame.draw.ellipse(s, GOLD, (100 - rad, y - 10, rad * 2, 20), 2)
        for i in range(n):
            a = i * TAU / n
            cx, cy = 100 + math.cos(a) * rad, y + math.sin(a) * 8
            pygame.draw.rect(s, IVORY, (cx - 3, cy - 22, 6, 20))
            pygame.draw.ellipse(s, (255, 200, 80), (cx - 4, cy - 34, 8, 13))
            pygame.draw.ellipse(s, (255, 250, 210), (cx - 2, cy - 31, 4, 7))
            for k in range(2):  # crystal drops
                pygame.draw.polygon(s, CRYSTAL, [(cx, cy + 6 + k * 14), (cx + 4, cy + 12 + k * 14),
                                                 (cx, cy + 18 + k * 14), (cx - 4, cy + 12 + k * 14)])
    pygame.draw.circle(s, GOLD, (100, 112), 14)
    pygame.draw.circle(s, GOLD_DARK, (100, 112), 14, 2)
    pygame.draw.polygon(s, CRYSTAL, [(100, 126), (108, 146), (100, 166), (92, 146)])
    return s


def _spr_masquerader():
    s = pygame.Surface((150, 190), pygame.SRCALPHA)
    cloak = [(75, 70), (128, 186), (22, 186)]
    pygame.draw.polygon(s, (40, 18, 60), cloak)
    pygame.draw.polygon(s, VIOLET, cloak, 2)
    for i, (dx, col) in enumerate(((-26, (120, 60, 200)), (-8, VIOLET), (12, (255, 120, 200)), (30, (120, 60, 200)))):
        pygame.draw.ellipse(s, col, (75 + dx - 7, 4 + abs(dx) * 0.4, 14, 50))  # feathers
    face = pygame.Rect(30, 40, 90, 64)
    pygame.draw.ellipse(s, (248, 244, 236), face)
    pygame.draw.ellipse(s, GOLD, face, 3)
    for dx in (-1, 1):  # eye holes with gold trim
        eye = pygame.Rect(0, 0, 26, 14)
        eye.center = (75 + dx * 20, 66)
        pygame.draw.ellipse(s, INK, eye)
        pygame.draw.ellipse(s, GOLD, eye, 2)
    pygame.draw.arc(s, ROSE, (58, 76, 34, 18), math.pi * 1.1, math.pi * 1.9, 3)  # a painted smile
    pygame.draw.line(s, GOLD, (34, 60), (14, 120), 2)  # the ribbon
    return s


def _spr_metronome():
    s = pygame.Surface((130, 190), pygame.SRCALPHA)
    body = [(48, 10), (82, 10), (120, 180), (10, 180)]
    pygame.draw.polygon(s, (120, 64, 30), body)
    pygame.draw.polygon(s, (70, 34, 16), body, 3)
    pygame.draw.polygon(s, (236, 224, 196), [(54, 30), (76, 30), (96, 150), (34, 150)])  # the scale panel
    for k in range(9):
        y = 40 + k * 12
        pygame.draw.line(s, (120, 90, 60), (62 - k * 2, y), (68 + k * 2, y), 1)
    pygame.draw.rect(s, (70, 34, 16), (6, 176, 118, 12))
    pygame.draw.circle(s, GOLD, (65, 160), 6)
    return s


def _spr_maestro():
    s = pygame.Surface((120, 200), pygame.SRCALPHA)
    _person(s, 58, 10, (18, 16, 24), wig=(244, 242, 236), w=50, h=184)
    pygame.draw.line(s, (18, 16, 24), (76, 70), (98, 40), 8)  # raised arm
    pygame.draw.circle(s, (238, 205, 178), (99, 38), 6)
    return s


SPRITES = {"Ballroom/Waltzers": _spr_waltzers, "Ballroom/Harpsichordist": _spr_harpsichordist,
           "Ballroom/Organist": _spr_organist, "Ballroom/Chandelier": _spr_chandelier,
           "Ballroom/Masquerader": _spr_masquerader, "Ballroom/Metronome": _spr_metronome,
           "Ballroom/Maestro": _spr_maestro}


def make_sprite(key):
    """A Ball Room enemy's sprite (drawn in code), or None for any other key."""
    fn = SPRITES.get(key)
    if fn is None:
        return None
    s = fn()
    r = s.get_bounding_rect()
    return s.subsurface(r).copy() if r.width and r.height else s


AI = {"waltz": ai_waltz, "harpsi": ai_harpsi, "organ": ai_organ, "chandelier": ai_chandelier, "masque": ai_masque,
      "metronome": ai_metronome, "maestro": ai_maestro}
METHODS = {"organ_line": organ_line, "organ_chord": organ_chord, "chandelier_crash": chandelier_crash}
DRAW = {"waltz": draw_waltz, "harpsi": draw_harpsi, "organ": draw_organ, "chandelier": draw_chandelier,
        "masque": draw_masque, "metronome": draw_metronome, "maestro": draw_maestro}
PHASE = ("chandelier", "masque")      # float over the banquet tables
NO_CONTACT = ("chandelier", "organ")  # the chandelier hurts by crashing down, the organ through its pipes
DESC = {"waltz": "A dancing couple circling you in 3/4 time; every bar's ONE scatters a ring of rose petals.",
        "harpsi": "Plays a two-voice invention: two streams of notes in contrary motion, sweeping around you.",
        "organ": "Organ pipes erupt in a row toward you, answered from another angle, or in a chord around you.",
        "chandelier": "Hangs over you, creaks (red circle), then crashes down. Its crystals fly out and come back.",
        "masque": "Vanishes; its mask shows where it reappears beside you, then it slashes a fan of petals.",
        "metronome": "Fires on every tick of its pendulum and speeds up until it rings its bell (a ring of notes).",
        "maestro": "Conducts: on every downbeat nearby enemies speed up; between, a crescendo of growing notes. "
                   "Kill first!"}
