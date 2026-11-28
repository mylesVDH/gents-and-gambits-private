"""The Void's own enemies, modelled on NULLSCAPE (see the NULLSCAPE wiki pages for Baby, ICBM and Mart).

All three kill on touch / in their blast, like in NULLSCAPE. Celestial shields, dash i-frames, invulnerability and
Death Defiance still save you. Unlike NULLSCAPE they can be shot, since a room only clears when its enemies die.
D Mode plays them like NULLSCAPE's Extreme difficulty.

Assets come from tools/prepare_void_enemies.py (assets/sprites/Void, assets/sounds/void).
"""
import json
import math
import os
import random
import pygame
from .settings import ROOM, SPRITE_DIR
from .util import V, vec_from_angle

LETHAL = 99999
_VOID = os.path.join(SPRITE_DIR, "Void")
_FRAMES = {}
_META = None


def frames(name, size):
    """Frames of an imported GIF strip, scaled to size px, plus per-frame durations."""
    global _META
    key = (name, size)
    if key in _FRAMES:
        return _FRAMES[key]
    if _META is None:
        try:
            with open(os.path.join(_VOID, "frames.json")) as f:
                _META = json.load(f)
        except (OSError, ValueError):
            _META = {}
    m = _META.get(name)
    out, durs = [], []
    try:
        strip = pygame.image.load(os.path.join(_VOID, name + ".png")).convert_alpha()
        n = m["frames"] if m else max(1, strip.get_width() // strip.get_height())
        fw = strip.get_width() // n
        for i in range(n):
            fr = strip.subsurface((i * fw, 0, fw, strip.get_height()))
            out.append(pygame.transform.smoothscale(fr, (size, size)))
        durs = list(m["durs"]) if m else [0.08] * n
    except (OSError, pygame.error, KeyError):
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.circle(s, (200, 90, 220), (size // 2, size // 2), size // 3)
        out, durs = [s], [0.1]
    _FRAMES[key] = (out, durs)
    return _FRAMES[key]


def frame_at(name, size, t, loop=True):
    fr, durs = frames(name, size)
    total = sum(durs)
    t = t % total if loop else min(t, total - 1e-3)
    acc = 0.0
    for f, d in zip(fr, durs):
        acc += d
        if acc > t:
            return f
    return fr[-1]


def extreme(run):
    return getattr(run, "difficulty", 1) >= 3  # D Mode = NULLSCAPE's Extreme


def lethal(run, p):
    p.hurt(LETHAL, run)


def _hp_bar(e, surf, x, top):
    if e.hp < e.max_hp:
        w = max(30, int(e.radius * 2))
        bx, by = int(x - w / 2), int(top - 8)
        pygame.draw.rect(surf, (20, 0, 0), (bx - 1, by - 1, w + 2, 6))
        pygame.draw.rect(surf, (230, 50, 60), (bx, by, int(w * max(0, e.hp) / e.max_hp), 4))


def _dashed(surf, col, a, b, dash=14, gap=9, width=3):
    a, b = V(a), V(b)
    d = b - a
    n = d.length()
    if n < 1:
        return
    u = d / n
    p = 0.0
    while p < n:
        q = min(n, p + dash)
        pygame.draw.line(surf, col, a + u * p, a + u * q, width)
        p += dash + gap


# =============================================================================== Baby
BABY_WINDUP, BABY_DASH, BABY_REST = 0.75, 1.0, 0.75


def ai_baby(self, dt, run):
    """Baby: locks onto the nearest player (dashed line + alarm), screams and dashes along the line, rests, repeats.
    D Mode: two dashes per attack, the second aimed right after the first."""
    if not hasattr(self, "dash_from"):
        self.dash_from = V(self.pos)
        self.jump_to = V(self.pos)
        self.dashes_left = 0
        self.state, self.st = "rest", random.uniform(0.2, 0.9)
    self.st -= dt
    if self.state == "rest":
        self.vel *= 0.8
        if self.st <= 0:
            self.dashes_left = 2 if extreme(run) else 1
            self.baby_lock(run, BABY_WINDUP)
    elif self.state == "windup":
        self.vel *= 0.7
        if self.st <= 0:
            self.state, self.st = "dash", BABY_DASH
            self.dash_from = V(self.pos)
            run.sound.play("void/Baby_Scream", 0.1, self.pos)
    elif self.state == "dash":
        d = self.jump_to - self.dash_from
        self.vel = d / BABY_DASH
        if self.st <= 0:
            self.vel = V()
            self.dashes_left -= 1
            if self.dashes_left > 0:
                self.baby_lock(run, 0.45)
            else:
                self.state, self.st = "rest", BABY_REST


def baby_lock(self, run, windup):
    p = run.target_player(self.pos)
    tgt = V(p.pos) if p is not None else V(ROOM.center)
    d = tgt - self.pos
    dist = max(260.0, d.length() + 60)  # it charges through you, not just up to you
    ang = math.atan2(d.y, d.x) if d.length() > 1 else random.uniform(0, math.tau)
    end = self.pos + vec_from_angle(ang, dist)
    end.x = max(ROOM.left + 20, min(ROOM.right - 20, end.x))
    end.y = max(ROOM.top + 20, min(ROOM.bottom - 20, end.y))
    self.jump_to = end
    self.lock_ang = ang
    self.state, self.st = "windup", windup
    run.sound.play("void/Baby_Alarm", 0.05, self.pos)


def draw_baby(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    size = int(self.height * 1.25)
    if self.state == "windup":
        a = (self.pos.x + off[0], self.pos.y + off[1])
        b = (self.jump_to.x + off[0], self.jump_to.y + off[1])
        blink = int(pygame.time.get_ticks() / 90) % 2
        _dashed(surf, (255, 80, 200) if blink else (190, 90, 255), a, b, 16, 10, 4)
        pygame.draw.circle(surf, (255, 80, 200), (int(b[0]), int(b[1])), 10, 2)
        img = frame_at("BabyTrans", size, max(0.0, 0.75 - self.st), loop=False)
        x += random.uniform(-2, 2)
    elif self.state == "dash":
        img = frame_at("BabyCharge", size, 1.0 - self.st)
    else:
        img = frame_at("BabyIdle", size, getattr(self, "t", pygame.time.get_ticks() / 1000))
    sh = self.radius * 2.0
    pygame.draw.ellipse(surf, (0, 0, 0), (x - sh / 2, y + self.radius * 0.5, sh, sh * 0.3))
    if self.vel.x < -5:
        img = pygame.transform.flip(img, True, False)
    if self.flash > 0:
        img = img.copy()
        img.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
    r = img.get_rect(center=(x, y - self.height * 0.15))
    surf.blit(img, r)
    _hp_bar(self, surf, x, r.top + 10)


# =============================================================================== ICBM
ICBM_TRACK, ICBM_FALL, ICBM_GONE, ICBM_BLAST = 2.5, 1.5, 5.0, 125


def ai_icbm(self, dt, run):
    """ICBM: locks onto a random player with a circle that follows them, stops tracking, falls onto the circle and
    explodes (lethal blast). Then it is gone for ~5 s. Shootable only while it is in the sky (tracking / falling).
    D Mode: the circle leads your movement. Co-op with one player left standing: waits 4x as long."""
    self.vel = V()
    if not hasattr(self, "icbm_t"):
        self.icbm_t = 0
        self.jump_to = V(self.pos)
        self.state, self.st = "gone", random.uniform(0.4, 1.6)
        self.alpha, self.invuln = 0, True
    self.st -= dt
    if self.state == "gone":
        if self.st <= 0:
            alive = run.alive_players()
            if not alive:
                self.st = 1.0
                return
            self.icbm_tgt = random.choice(alive).pid
            self.state, self.st = "track", ICBM_TRACK
            self.alpha, self.invuln = 255, False
            run.sound.play("void/ICBM_Indicator", 0.1)
            self.icbm_follow(run, snap=True)
    elif self.state == "track":
        self.icbm_follow(run)
        if self.st <= 0:
            self.state, self.st = "fall", ICBM_FALL
            self.fall_from = V(self.pos)
            run.sound.play("void/ICBM_falling_and_exploding", 0.1, self.jump_to)
    elif self.state == "fall":
        k = 1 - max(0.0, self.st) / ICBM_FALL
        self.pos = self.fall_from + (self.jump_to - self.fall_from) * (k * k)
        if self.st <= 0:
            self.icbm_blast(run)


def icbm_follow(self, run, snap=False):
    p = next((q for q in run.alive_players() if q.pid == getattr(self, "icbm_tgt", None)), None)
    if p is None:
        p = run.target_player(self.pos)
    if p is None:
        return
    tgt = V(p.pos)
    if extreme(run):  # predicts where you will be when it lands
        tgt += p.vel * min(1.2, self.st + ICBM_FALL) * 0.8
    tgt.x = max(ROOM.left + 10, min(ROOM.right - 10, tgt.x))
    tgt.y = max(ROOM.top + 10, min(ROOM.bottom - 10, tgt.y))
    self.jump_to = tgt if snap else self.jump_to + (tgt - self.jump_to) * 0.25
    hover = V(self.jump_to.x, max(ROOM.top + 70, self.jump_to.y - 190))
    self.pos = hover if snap else self.pos + (hover - self.pos) * 0.2


def icbm_blast(self, run):
    c = V(self.jump_to)
    run.fx.ring(c, ICBM_BLAST * 1.6, (255, 170, 60), 0.5)
    run.fx.ring(c, ICBM_BLAST, (255, 240, 200), 0.35)
    run.fx.burst(c, (255, 150, 50), 40, 420)
    run.fx.add_shake(14)
    for p in run.alive_players():
        if p.pos.distance_to(c) < ICBM_BLAST + p.radius * 0.5:
            lethal(run, p)
    gone = ICBM_GONE
    if getattr(run, "multiplayer", False) and len(run.alive_players()) == 1:
        gone *= 4
    self.state, self.st = "gone", gone
    self.alpha, self.invuln = 0, True
    self.pos = V(c.x, max(ROOM.top + 70, c.y - 190))


def draw_icbm(self, surf, off, assets):
    t = pygame.time.get_ticks() / 1000
    if self.state in ("track", "fall"):
        cx, cy = self.jump_to.x + off[0], self.jump_to.y + off[1]
        r = ICBM_BLAST
        ring = pygame.Surface((r * 2 + 8, r * 2 + 8), pygame.SRCALPHA)
        k = 1 - max(0.0, self.st) / (ICBM_TRACK if self.state == "track" else ICBM_FALL)
        fill = 30 + int(60 * k) if self.state == "fall" else 22
        col = (255, 70, 60) if self.state == "fall" else (120, 255, 150)
        pygame.draw.circle(ring, (*col, fill), (r + 4, r + 4), r)
        pygame.draw.circle(ring, (*col, 220), (r + 4, r + 4), r, 3)
        pygame.draw.circle(ring, (*col, 200), (r + 4, r + 4), max(4, int(r * (1 - k))), 2)
        for i in range(4):
            a = t * 2 + i * math.pi / 2
            p1 = (r + 4 + math.cos(a) * (r - 14), r + 4 + math.sin(a) * (r - 14))
            p2 = (r + 4 + math.cos(a) * (r + 2), r + 4 + math.sin(a) * (r + 2))
            pygame.draw.line(ring, (*col, 255), p1, p2, 3)
        surf.blit(ring, (cx - r - 4, cy - r - 4))
    if self.alpha <= 0 or self.state == "gone":
        return
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    grow = 1.0
    if self.state == "fall":
        grow = 1.0 + 0.6 * (1 - max(0.0, self.st) / ICBM_FALL)
    size = int(self.height * 1.4 * grow)
    img = frame_at("ICBMAnim", size, t)
    if self.flash > 0:
        img = img.copy()
        img.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
    r = img.get_rect(center=(x, y))
    surf.blit(img, r)
    _hp_bar(self, surf, x, r.top + size * 0.1)


# =============================================================================== Mart
MART_SPEED = 115


def mart_size(self):
    return getattr(self, "size", 1)


def ai_mart(self, dt, run):
    """Mart: floats slowly at the nearest player (slow acceleration and turning), phases through everything and
    kills on touch. Two Marts that touch merge: the bigger one grows (bigger + faster), the other is gone.
    D Mode: twice as fast."""
    if not hasattr(self, "size"):
        self.size = 1
        self.base_h = self.height
        self.base_hp = self.max_hp
    p = run.target_player(self.pos)
    sp = MART_SPEED * (1 + 0.12 * (self.size - 1)) * (2 if extreme(run) else 1)
    if p is not None:
        d = p.pos - self.pos
        if d.length() > 1:
            self.steer(d.normalize() * sp, dt, 1.1)  # slow acceleration + turning
    for o in run.enemies:
        if o is self or o.dead or o.ai != "mart" or not o.active:
            continue
        if self.pos.distance_to(o.pos) < (self.radius + o.radius) * 0.8:
            big, small = (self, o) if (mart_size(self), -self.nid) >= (mart_size(o), -o.nid) else (o, self)
            mart_merge(big, small, run)
            if small is self:
                return


def mart_merge(big, small, run):
    if not hasattr(big, "size"):
        big.size, big.base_h, big.base_hp = 1, big.height, big.max_hp
    big.size = min(10, big.size + 1)
    big.height = big.base_h * (1 + 0.22 * (big.size - 1))
    big.radius = big.height * 0.36
    big.max_hp += small.max_hp
    big.hp += max(0.0, small.hp)
    small.dead = True  # absorbed, not killed: no drops
    run.fx.burst(big.pos, (90, 190, 255), 18, 220)
    run.fx.ring(big.pos, big.radius * 2.5, (120, 210, 255), 0.4)
    run.sound.play("blank", 0.1, big.pos)


def draw_mart(self, surf, off, assets):
    t = getattr(self, "t", pygame.time.get_ticks() / 1000)
    x, y = self.pos.x + off[0], self.pos.y + off[1] + math.sin(t * 2.2) * 4
    size = int(self.height * 1.5)
    img = frame_at("MartIdle", size, t)
    if self.vel.x < -5:
        img = pygame.transform.flip(img, True, False)
    if self.flash > 0:
        img = img.copy()
        img.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
    glow = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.circle(glow, (90, 180, 255, 40), (size // 2, size // 2), size // 2)
    surf.blit(glow, glow.get_rect(center=(x, y)))
    r = img.get_rect(center=(x, y))
    surf.blit(img, r)
    if self.height >= getattr(self, "base_h", self.height / 2) * (1 + 0.22 * 5) or self.height >= 125:
        pygame.draw.circle(surf, (120, 200, 255), (int(x), int(y)), int(self.radius + 10), 2)  # kill range bubble
    _hp_bar(self, surf, x, r.top + size * 0.15)


AI = {"baby": ai_baby, "icbm": ai_icbm, "mart": ai_mart}
METHODS = {"baby_lock": baby_lock, "icbm_follow": icbm_follow, "icbm_blast": icbm_blast}
DRAW = {"baby": draw_baby, "icbm": draw_icbm, "mart": draw_mart}
PHASE = ("baby", "icbm", "mart")  # pass through desks and walls of debris
