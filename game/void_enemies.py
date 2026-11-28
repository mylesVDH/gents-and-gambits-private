"""The Void's own enemies, modelled on NULLSCAPE (see the NULLSCAPE wiki pages for Baby, ICBM, Mart,
Guardian and Operator).

In NULLSCAPE they kill on touch / in their blast; here they deal heavy damage instead (DMG below). Unlike NULLSCAPE
they can be shot, since a room only clears when its enemies die.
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

# Base damage of the Void's attacks (scaled by run.dmg_mult() like every other enemy). They hit hard, but no longer
# kill in one touch as in NULLSCAPE.
DMG = dict(icbm=34, vbicbm=26, guardian=16, vbguardian=18, vbg_beam=20, operator=28, scrap_train=30,
           scrap_laser=24)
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
    from . import standins
    try:
        if standins.forced():
            raise FileNotFoundError(name)
        strip = pygame.image.load(os.path.join(_VOID, name + ".png")).convert_alpha()
        n = m["frames"] if m else max(1, strip.get_width() // strip.get_height())
        fw = strip.get_width() // n
        for i in range(n):
            fr = strip.subsurface((i * fw, 0, fw, strip.get_height()))
            out.append(pygame.transform.smoothscale(fr, (size, size)))
        durs = list(m["durs"]) if m else [0.08] * n
    except (OSError, pygame.error, KeyError):  # not in this build: drawn in code
        out, durs = standins.void_frames(name, size)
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


def dmg(run, key):
    return DMG[key] * run.dmg_mult()


def hit(run, p, key):
    p.hurt(dmg(run, key), run)


def _snd(self, run, name, min_gap=0.03, pos=None):
    """A sound that belongs to this enemy: it is cut when the enemy dies (stop_sounds)."""
    r = run.sound.play(name, min_gap, pos)
    if not hasattr(self, "_sounds"):
        self._sounds = []
    self._sounds = [c for c in self._sounds if c[0] is None or c[0][0].get_busy()][-8:]
    self._sounds.append((r, name))


def stop_sounds(e, run):
    """A Void enemy died: silence what it was playing (alarm, scream, falling ICBM, charging...). The host cuts
    exactly its copies; co-op clients only hear names, so a name is stopped there when no other living enemy of the
    same kind could be playing it."""
    mine = getattr(e, "_sounds", None)
    if not mine:
        return
    run.sound.stop_copies([c for c, _ in mine if c is not None])
    others = any(o is not e and not o.dead and o.ai == e.ai for o in run.enemies)
    if not others and run.sound.record is not None:
        for name in {n for _, n in mine}:
            run.sound.record.append(("stop", name))
    e._sounds = []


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
# Baby and its Voidbound variant share one AI; the variant dashes more often and farther, its line fades faster
# and its cues are quieter (NULLSCAPE wiki: Voidbound Baby)
BABY_CFG = {
    "baby": dict(windup=0.75, dash=0.85, rest=0.5, extra=140, minlen=340, alarm="void/Baby_Alarm",
                 scream="void/Baby_Scream", idle="BabyIdle", lock="BabyTrans", charge="BabyCharge",
                 line=((255, 80, 200), (190, 90, 255)), fade=1.0),
    "vbaby": dict(windup=0.5, dash=0.7, rest=0.3, extra=380, minlen=500, alarm="void/Shadow_Baby_Alarm",
                  scream="void/Shadow_Baby_Scream", idle="VBabyIdle", lock="VBabyLock", charge="VBabyTrans",
                  line=((170, 90, 255), (90, 40, 160)), fade=0.45),
}


def ai_baby(self, dt, run):
    """Baby: locks onto the nearest player (dashed line + alarm), screams and dashes along the line, rests, repeats.
    D Mode: two dashes per attack, the second aimed right after the first."""
    if not hasattr(self, "dash_from"):
        self.dash_from = V(self.pos)
        self.jump_to = V(self.pos)
        self.dashes_left = 0
        self.state, self.st = "rest", random.uniform(0.2, 0.9)
    cfg = BABY_CFG.get(self.ai, BABY_CFG["baby"])
    self.st -= dt
    if self.state == "rest":
        self.vel *= 0.8
        if self.st <= 0:
            self.dashes_left = 2 if extreme(run) else 1
            self.baby_lock(run, cfg["windup"])
    elif self.state == "windup":
        self.vel *= 0.7
        if self.st <= 0:
            self.state, self.st = "dash", cfg["dash"]
            self.dash_from = V(self.pos)
            _snd(self, run, cfg["scream"], 0.1, self.pos)
    elif self.state == "dash":
        d = self.jump_to - self.dash_from
        self.vel = d / cfg["dash"]
        if self.st <= 0:
            self.vel = V()
            self.dashes_left -= 1
            if self.dashes_left > 0:
                self.baby_lock(run, cfg["windup"] * 0.6)
            else:
                self.state, self.st = "rest", cfg["rest"]


def baby_lock(self, run, windup):
    p = run.target_player(self.pos)
    tgt = V(p.pos) if p is not None else V(ROOM.center)
    cfg = BABY_CFG.get(self.ai, BABY_CFG["baby"])
    d = tgt - self.pos
    dist = max(cfg["minlen"], d.length() + cfg["extra"])  # it charges through you, not just up to you
    ang = math.atan2(d.y, d.x) if d.length() > 1 else random.uniform(0, math.tau)
    end = self.pos + vec_from_angle(ang, dist)
    end.x = max(ROOM.left + 20, min(ROOM.right - 20, end.x))
    end.y = max(ROOM.top + 20, min(ROOM.bottom - 20, end.y))
    self.jump_to = end
    self.lock_ang = ang
    self.state, self.st = "windup", windup
    self.windup0 = windup
    _snd(self, run, cfg["alarm"], 0.05, self.pos)


def draw_baby(self, surf, off, assets):
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    cfg = BABY_CFG.get(self.ai, BABY_CFG["baby"])
    size = int(self.height * 1.25)
    if self.state == "windup":
        w0 = cfg["windup"]
        shown = (w0 - self.st) / max(0.01, w0) <= cfg["fade"] + 0.001  # Voidbound: the line vanishes early
        a = (self.pos.x + off[0], self.pos.y + off[1])
        b = (self.jump_to.x + off[0], self.jump_to.y + off[1])
        if shown:
            blink = int(pygame.time.get_ticks() / 90) % 2
            c1, c2 = cfg["line"]
            _dashed(surf, c1 if blink else c2, a, b, 16, 10, 4)
            pygame.draw.circle(surf, c1, (int(b[0]), int(b[1])), 10, 2)
        img = frame_at(cfg["lock"], size, max(0.0, w0 - self.st), loop=False)
        x += random.uniform(-2, 2) * (3 if self.ai == "vbaby" else 1)
    elif self.state == "dash":
        img = frame_at(cfg["charge"], size, cfg["dash"] - self.st)
        if self.ai == "vbaby":  # violently shaking while it wails
            x += random.uniform(-4, 4)
            y += random.uniform(-4, 4)
    else:
        img = frame_at(cfg["idle"], size, getattr(self, "t", pygame.time.get_ticks() / 1000))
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
    explodes (heavy blast). Then it is gone for ~5 s. Shootable only while it is in the sky (tracking / falling).
    D Mode: the circle leads your movement. Co-op with one player left standing: waits 4x as long."""
    self.vel = V()
    if not hasattr(self, "icbm_t"):
        self.icbm_t = 0
        self.jump_to = V(self.pos)
        self.state, self.st = "gone", random.uniform(0.4, 1.6)
        self.alpha, self.invuln = 0, True
        self.radius = self.height * 0.55  # hitbox as big as the drawn missile: easy to shoot down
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
            _snd(self, run, "void/ICBM_Indicator", 0.1)
            self.icbm_follow(run, snap=True)
    elif self.state == "track":
        self.icbm_follow(run)
        if self.st <= 0:
            self.state, self.st = "fall", ICBM_FALL
            self.fall_from = V(self.pos)
            _snd(self, run, "void/ICBM_falling_and_exploding", 0.1, self.jump_to)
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
            hit(run, p, "icbm")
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
MART_SPEED = 150


def mart_size(self):
    return getattr(self, "size", 1)


def ai_mart(self, dt, run):
    """Mart: floats slowly at the nearest player (slow acceleration and turning), phases through everything and
    hurts on touch. Two Marts that touch merge: the bigger one grows (bigger + faster), the other is gone.
    D Mode: twice as fast."""
    if not hasattr(self, "size"):
        self.size = 1
        self.base_h = self.height
        self.base_hp = self.max_hp
    p = run.target_player(self.pos)
    sp = MART_SPEED * (1 + 0.15 * (self.size - 1)) * (2 if extreme(run) else 1)
    if p is not None:
        d = p.pos - self.pos
        if d.length() > 1:
            self.steer(d.normalize() * sp, dt, 1.5)  # slow-ish acceleration + turning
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

# =============================================================================== Guardian
GUARD_PINK = (255, 90, 170)
VBG_PURPLE = (175, 90, 255)
# Guardian and Voidbound Guardian share one AI (NULLSCAPE wiki): the Voidbound one fires an extra, bigger, faster shot,
# has shorter cooldowns, and its bullets burst into telegraphed beams where they stop (Easy 2 / normal 4 / D Mode 6)
GUARD_CFG = {
    "guardian": dict(count=3, count_x=4, speed=430, speed_x=560, idle=(2.6, 3.4), idle_x=(1.7, 2.3), prep=0.6,
                     prep_x=0.4, gap=0.36, gap_x=0.26, size=9, color=GUARD_PINK, beams=0,
                     aim_err=0.14, lead=0.65, scatter=0.04, shot_each=True,  # one shoot sound per bullet
                     move=["void/Patch5_Guardian_Move", "void/Patch5_Guardian_Move_2"],
                     warn="void/Guardian_Indicator", shoot=["void/Patch5_Guardian_Shoot"],
                     idle_anim="GuardianIdle", fire_anim="GuardianFire"),
    "vbguardian": dict(count=4, count_x=4, speed=340, speed_x=420, speed_easy=250, idle=(2.0, 2.7),
                       aim_err=0.6, lead=0.2, scatter=0.18, burst_at=(0.3, 0.6), reach=1100,
                       idle_x=(1.3, 1.8), prep=0.45, prep_x=0.35, gap=0.24, gap_x=0.18, size=14, color=VBG_PURPLE,
                       beams=4, move=["void/Patch5_VoidboundGuardianMove1", "void/Patch5_VoidboundGuardianMove2"],
                       warn="void/Patch5_VoidboundGuardian_Warning",
                       shoot=["void/Patch5_VoidboundGuardian_Firing1", "void/Patch5_VoidboundGuardian_Firing2"],
                       idle_anim="VBGuardIdle", fire_anim="VBGuardShoot"),
}


def _gcfg(self, run):
    cfg = GUARD_CFG.get(self.ai, GUARD_CFG["guardian"])
    ex = extreme(run)
    sp = cfg["speed_x"] if ex else cfg["speed"]
    if cfg.get("speed_easy") and getattr(run, "difficulty", 1) == 0:
        sp = cfg["speed_easy"]
    return cfg, ex, sp


def ai_guardian(self, dt, run):
    """Guardian: every few seconds it dashes close to the nearest player (gear sound), shows a pink spark
    (indicator sound), predicts where you will be and fires a volley along a shown path. Only its bullets kill;
    walls stop them. D Mode: quicker, 4 faster bullets instead of 3."""
    cfg, ex, speed = _gcfg(self, run)
    if not hasattr(self, "volley"):
        self.volley = 0
        self.shots = []
        self.jump_to = V(self.pos)
        self.state, self.st = "idle", random.uniform(0.6, 1.6)
    if cfg["beams"]:
        self.vbg_burst(run)
    self.st -= dt
    if self.state == "idle":
        self.vel *= 0.9
        if self.st <= 0:
            p = run.target_player(self.pos)
            if p is None:
                self.st = 1.0
                return
            spot = p.pos + vec_from_angle(random.uniform(0, math.tau), random.uniform(200, 260))
            spot.x = max(ROOM.left + 40, min(ROOM.right - 40, spot.x))
            spot.y = max(ROOM.top + 40, min(ROOM.bottom - 40, spot.y))
            self.move_from, self.move_to = V(self.pos), spot
            self.state, self.st = "move", 0.45
            _snd(self, run, random.choice(cfg["move"]), 0.1, self.pos)
    elif self.state == "move":
        k = 1 - max(0.0, self.st) / 0.45
        self.pos = self.move_from + (self.move_to - self.move_from) * (1 - (1 - k) ** 2)
        self.vel = V()
        if self.st <= 0:
            self.state, self.st = "prep", cfg["prep_x"] if ex else cfg["prep"]
            ae = cfg.get("aim_err", 0.0)
            self.aim_err = random.uniform(-ae, ae)  # Voidbound: a sloppier aim, fixed for this volley
            self.guard_aim(run)
            _snd(self, run, cfg["warn"], 0.1, self.pos)
    elif self.state == "prep":
        self.vel = V()
        self.guard_aim(run)
        if self.st <= 0:
            self.state, self.st = "fire", 0.0
            self.volley = cfg["count_x"] if ex else cfg["count"]
            if not cfg.get("shot_each"):
                _snd(self, run, random.choice(cfg["shoot"]), 0.1, self.pos)
    elif self.state == "fire":
        self.vel = V()
        if self.st <= 0 and self.volley > 0:
            self.volley -= 1
            self.st = cfg["gap_x"] if ex else cfg["gap"]
            from .entities import Bullet
            sc = cfg.get("scatter", 0.0)
            ang = self.lock_ang + random.uniform(-sc, sc)
            reach = cfg.get("reach", 1500)
            b = Bullet(V(self.pos), vec_from_angle(ang, speed * run.enemy_bullet_speed()),
                       dmg(run, "vbguardian" if cfg["beams"] else "guardian"), "enemy",
                       cfg["color"], cfg["size"], reach)
            run.bullets.append(b)
            if cfg.get("shot_each"):
                _snd(self, run, random.choice(cfg["shoot"]), 0.05, self.pos)
            if cfg["beams"]:  # it bursts 30-60% of the way along its travel (or earlier, if it hits something)
                lo, hi = cfg["burst_at"]
                self.shots.append((b, V(self.pos), reach * random.uniform(lo, hi)))
        if self.volley <= 0 and self.st <= 0:
            self.state, self.st = "idle", random.uniform(*(cfg["idle_x"] if ex else cfg["idle"]))


def vbg_burst(self, run):
    """Voidbound Guardian: each bullet bursts 30-60% of the way along its travel (or where it hits a wall, desk
    or player) into a star of telegraphed beams: 2 lines (+) on Easy, 4 (8-pointed star) normally, 6 on D Mode."""
    from .entities import Beam
    keep = []
    for shot in getattr(self, "shots", []):
        b, start, burst_d = shot
        if b.alive and b.pos.distance_to(start) >= burst_d:
            b.alive = False
        if b.alive:
            keep.append(shot)
            continue
        diff = getattr(run, "difficulty", 1)
        lines = 2 if diff == 0 else (6 if extreme(run) else 4)
        base = random.uniform(0, math.pi)
        for i in range(lines):
            ang = base + i * math.pi / lines
            run.beams.append(Beam(b.pos - vec_from_angle(ang, 240), ang, 480, 26, dmg(run, "vbg_beam"), 0.25,
                                  "enemy",
                                  telegraph=0.5, color=VBG_PURPLE))
        run.sound.play("void/Patch5_VoidboundGuardian_Projectile_Impact", 0.08, b.pos)
        run.timers.append([0.5, lambda p=V(b.pos): run.sound.play("void/VoidboundGuardian_Beam1", 0.08, p)])
    self.shots = keep


def guard_aim(self, run):
    """Aim where the nearest player will be when the volley gets there."""
    p = run.target_player(self.pos)
    if p is None:
        return
    cfg, ex, sp = _gcfg(self, run)
    sp *= run.enemy_bullet_speed()
    t = self.pos.distance_to(p.pos) / max(1.0, sp)
    tgt = p.pos + p.vel * min(1.0, t) * cfg.get("lead", 1.0)
    self.lock_ang = math.atan2(tgt.y - self.pos.y, tgt.x - self.pos.x) + getattr(self, "aim_err", 0.0)
    self.jump_to = self.pos + vec_from_angle(self.lock_ang, 700)


def draw_guardian(self, surf, off, assets):
    t = getattr(self, "t", pygame.time.get_ticks() / 1000)
    x, y = self.pos.x + off[0], self.pos.y + off[1] + math.sin(t * 2.0) * 5
    cfg = GUARD_CFG.get(self.ai, GUARD_CFG["guardian"])
    size = int(self.height * 1.35)
    firing = self.state in ("prep", "fire")
    if firing:  # the volley's path
        a = (self.pos.x + off[0], self.pos.y + off[1])
        b = (self.jump_to.x + off[0], self.jump_to.y + off[1])
        col = cfg["color"] if int(pygame.time.get_ticks() / 80) % 2 else (255, 200, 230)
        _dashed(surf, col, a, b, 10, 8, 2 if not cfg["beams"] else 3)
    img = frame_at(cfg["fire_anim"] if firing else cfg["idle_anim"], size, t)
    if self.flash > 0:
        img = img.copy()
        img.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
    sh = self.radius * 1.8
    pygame.draw.ellipse(surf, (0, 0, 0), (x - sh / 2, y + size * 0.35, sh, sh * 0.28))
    r = img.get_rect(center=(x, y))
    surf.blit(img, r)
    if self.state == "prep":  # the pink spark
        k = 0.5 + 0.5 * math.sin(t * 30)
        sx, sy = x + math.cos(self.lock_ang) * 26, y + math.sin(self.lock_ang) * 26
        for i in range(4):
            ang = i * math.pi / 4 + t * 6
            d = 8 + 10 * k
            pygame.draw.line(surf, (255, 220, 240), (sx - math.cos(ang) * d, sy - math.sin(ang) * d),
                             (sx + math.cos(ang) * d, sy + math.sin(ang) * d), 2)
        pygame.draw.circle(surf, cfg["color"], (int(sx), int(sy)), 5)
    _hp_bar(self, surf, x, r.top + size * 0.1)


# =============================================================================== Operator
OP_WINDOW = 2.5      # stand still (no inputs) for a moment within this time, or it hurts you
OP_STILL = 0.25      # how long counts as "still"
OP_STATES = ("watch", "kill", "ok")


def operator_update(run, dt, inputs):
    """Operator (per player, on The Void): a traffic-light face at the left of your screen. Let go of every key
    (no moving, shooting or abilities) for a moment before its time runs out, or it hurts you badly. Host side."""
    test = run.options.get("enemy_test")
    if test and test != "operator":
        return
    if not test and (run.floor_def.get("style") != "void" or run.final is not None
                     or getattr(run.room, "kind", "") == "final"):
        return
    for p in run.players:
        if not hasattr(p, "op_cd"):
            p.op_state, p.op_t, p.op_cd, p.op_still, p.op_move = "", 0.0, (3.0 if test else
                                                                           random.uniform(12, 22)), 0.0, False
        if p.dead or p.downed:
            if p.op_state == "watch":
                p.op_state, p.op_t = "", 0.0
            continue
        if p.op_state == "":
            busy = p.boon_choice or ((not run.room.started or run.room.cleared) and not test)
            if not busy:
                p.op_cd -= dt
            if p.op_cd <= 0:
                p.op_state, p.op_t, p.op_still = "watch", 0.0, 0.0
                run.sound.play("void/Operator_Spawn", 0.2)
                run.emit("seen", None, key="event:operator")
        elif p.op_state == "watch":
            inp = inputs.get(p.pid) or {}
            mv = inp.get("move")
            pressed = inp.get("pressed") or ()
            mlen = math.hypot(mv[0], mv[1]) if mv is not None and len(mv) >= 2 else 0.0
            moving = bool(mlen > 0.01 or inp.get("fire") or
                          any(k in pressed for k in ("dash", "special", "active", "blank", "strike")))
            p.op_move = moving
            p.op_t += dt
            if p.op_t > 0.35 and abs(p.op_t - 0.35) < dt:
                run.sound.play("void/Operator_Ticking", 0.2)
            p.op_still = 0.0 if moving else p.op_still + dt
            if p.op_still >= OP_STILL and p.op_t > 0.15:
                p.op_state, p.op_t = "ok", 0.0
                p.op_cd = 5.0 if test else (random.uniform(20, 32) if extreme(run) else random.uniform(28, 45))
                run.sound.stop("void/Operator_Spawn")  # evaded: its ding and ticking cut off at once
                run.sound.stop("void/Operator_Ticking")
                run.sound.play("void/Operator_Success", 0.2)
            elif p.op_t >= OP_WINDOW:
                p.op_state, p.op_t = "kill", 0.0
                p.op_cd = 5.0 if test else (random.uniform(20, 32) if extreme(run) else random.uniform(28, 45))
                run.sound.play("void/Operator_Fail", 0.2)
                hit(run, p, "operator")
        else:  # "ok" / "kill": a short goodbye, then hidden until next time
            p.op_t += dt
            if p.op_t > (0.5 if p.op_state == "ok" else 0.9):
                p.op_state, p.op_t = "", 0.0


_OP_IMG = {}


def _op_image(name, h):
    key = (name, h)
    if key not in _OP_IMG:
        from . import standins
        try:
            if standins.forced():
                raise FileNotFoundError(name)
            im = pygame.image.load(os.path.join(_VOID, name + ".png")).convert_alpha()
            w = int(im.get_width() * h / im.get_height())
            _OP_IMG[key] = pygame.transform.smoothscale(im, (w, h))
        except (OSError, pygame.error):  # not in this build: drawn in code
            _OP_IMG[key] = standins.void_image(name, h, h)
    return _OP_IMG[key]


def draw_operator(surf, p):
    """HUD: Operator at the left edge of the screen."""
    st = getattr(p, "op_state", "")
    if st not in OP_STATES:
        return
    t = getattr(p, "op_t", 0.0)
    if st == "watch":
        name = "Operator_Danger" if t > OP_WINDOW - 0.7 else ("Operator_Waiting" if getattr(p, "op_move", False)
                                                             else "Operator_Idle")
        slide = min(1.0, t / 0.2)
        alpha = 255
    elif st == "kill":
        name, slide, alpha = "Operator_Killing", 1.0, 255
    else:
        name, slide, alpha = "Operator_Idle", 1.0, int(255 * max(0.0, 1 - t / 0.5))
    img = _op_image(name, 210)
    x = int(-img.get_width() + (img.get_width() + 18) * slide)
    y = 210
    if st == "watch" and t > OP_WINDOW - 0.7:
        x += random.randint(-2, 2)
    if alpha < 255:
        img = img.copy()
        img.set_alpha(alpha)
    surf.blit(img, (x, y))
    if st == "watch":
        from . import theme as T
        left = max(0.0, OP_WINDOW - t)
        T.text(surf, T.display(15), "LET GO OF EVERYTHING", (max(10, x + 6), y + img.get_height() + 8),
               (255, 230, 120) if getattr(p, "op_move", False) else (150, 255, 170), "topleft")
        T.meter(surf, (x + 10, y + img.get_height() + 30, img.get_width() - 20, 6), left / OP_WINDOW,
                (255, 110, 122) if left < 0.8 else (255, 212, 90), (14, 10, 20), (58, 47, 74), 0)


# =============================================================================== Scrapmaw
SCRAP_WARN, SCRAP_DASH, SCRAP_LASER_WARN, SCRAP_LASER_ON = 1.8, 0.9, 1.3, 0.5
SCRAP_ORANGE = (255, 120, 30)
SCRAP_LEN = 560      # how long the train is behind its head


from .entities import Interactable as _Interactable  # noqa: E402


class Scrapmaw(_Interactable):
    """Scrapmaw (an event, not a room enemy): a horn and an orange beam mark its path, then the serpent train
    blitzes across the room (hurts on touch) and fires a row of parallel lasers. D Mode: an extra laser
    aimed at where the target stands, pointing where they look."""
    radius = 0
    solid = False
    ghost = True

    def __init__(self, pos=(0, 0), path=None, tgt=None):
        super().__init__(pos)
        self.path = list(path or [0, 0, 1, 0])
        self.phase = "warn"
        self.pt = 0.0
        self.tgt = tgt
        self._fired = False

    def prompt(self, run, player):
        return None

    def ends(self):
        x0, y0, x1, y1 = self.path
        return V(x0, y0), V(x1, y1)

    def head(self):
        a, b = self.ends()
        if self.phase == "warn":
            return a
        k = min(1.0, self.pt / SCRAP_DASH) if self.phase == "dash" else 1.0
        return a + (b - a) * k

    def update(self, dt, run):
        super().update(dt, run)
        self.pt += dt
        a, b = self.ends()
        if self.phase == "warn":
            if self.pt >= SCRAP_WARN:
                self.phase, self.pt = "dash", 0.0
        elif self.phase == "dash":
            h = self.head()
            d = (b - a)
            u = d / max(1.0, d.length())
            tail = h - u * SCRAP_LEN
            for p in run.alive_players():  # the whole train hurts while it passes
                if _seg_dist(p.pos, tail, h) < 38 + p.radius * 0.5:
                    hit(run, p, "scrap_train")
            if self.pt >= SCRAP_DASH + SCRAP_LEN / max(1.0, d.length()) * SCRAP_DASH:
                self.phase, self.pt = "laser", 0.0
                run.sound.play("void/Scrapmaw_Leave", 0.2)
                self.fire_lasers(run)
        elif self.phase == "laser":
            if self.pt >= SCRAP_LASER_WARN + SCRAP_LASER_ON + 0.2:
                self.alive = False

    def fire_lasers(self, run):
        """A row of parallel lasers across the room, random direction, gaps to stand in."""
        from .entities import Beam
        p = next((q for q in run.alive_players() if q.pid == self.tgt), None) or run.target_player()
        ang = random.choice([0.0, math.pi / 2, math.pi / 4, -math.pi / 4])
        normal = ang + math.pi / 2
        n = V(math.cos(normal), math.sin(normal))
        u = V(math.cos(ang), math.sin(ang))
        c = V(ROOM.center)
        spacing = 125
        shift = random.uniform(0, spacing)
        for k in range(-7, 8):
            mid = c + n * (k * spacing + shift)
            start = mid - u * 1100
            run.beams.append(Beam(start, ang, 2200, 42, dmg(run, "scrap_laser"), SCRAP_LASER_ON, "enemy",
                                  telegraph=SCRAP_LASER_WARN,
                                  color=SCRAP_ORANGE))
        if extreme(run) and p is not None:  # aimed where you stand, pointing where you look
            look = getattr(p, "aim", 0.0)
            ang2 = look if isinstance(look, (int, float)) else 0.0
            run.beams.append(Beam(p.pos - vec_from_angle(ang2, 1100), ang2, 2200, 42, dmg(run, "scrap_laser"),
                                  SCRAP_LASER_ON,
                                  "enemy", telegraph=SCRAP_LASER_WARN + 0.5, color=(255, 60, 30)))
        run.sound.play("void/ScrapmawLazerCharging", 0.2)
        run.timers.append([SCRAP_LASER_WARN, lambda: run.sound.play("void/ScrapmawLazerFire", 0.2)])

    def draw(self, surf, off, assets):
        a, b = self.ends()
        d = b - a
        ln = max(1.0, d.length())
        u = d / ln
        ang = math.degrees(math.atan2(d.y, d.x))
        if self.phase == "warn":
            k = min(1.0, self.pt / SCRAP_WARN)
            w = int(6 + 30 * k)
            pulse = 0.6 + 0.4 * math.sin(self.pt * 18)
            band = pygame.Surface((int(ln), w * 3), pygame.SRCALPHA)
            band.fill((*SCRAP_ORANGE, int(40 * pulse)))
            pygame.draw.rect(band, (*SCRAP_ORANGE, int(200 * pulse)), (0, w, int(ln), w))
            pygame.draw.rect(band, (255, 230, 180, int(220 * pulse)), (0, w + w // 2 - 1, int(ln), 2))
            rot = pygame.transform.rotate(band, -ang)
            mid = (a + b) / 2
            surf.blit(rot, rot.get_rect(center=(mid.x + off[0], mid.y + off[1])))
            return
        if self.phase != "dash":
            return
        h = self.head()
        # carriages behind the head
        for i in range(1, 9):
            c = h - u * (i * SCRAP_LEN / 9)
            car = pygame.Surface((60, 50), pygame.SRCALPHA)
            pygame.draw.rect(car, (24, 34, 40), (0, 0, 60, 50))
            pygame.draw.rect(car, (40, 70, 80) if i % 2 else (30, 52, 64), (4, 4, 52, 42))
            pygame.draw.rect(car, SCRAP_ORANGE, (24, 2, 12, 4))
            pygame.draw.rect(car, SCRAP_ORANGE, (24, 44, 12, 4))
            pygame.draw.circle(car, (90, 90, 100), (12, 25), 7, 2)
            pygame.draw.circle(car, (90, 90, 100), (48, 25), 7, 2)
            rot = pygame.transform.rotate(car, -ang)
            surf.blit(rot, rot.get_rect(center=(c.x + off[0], c.y + off[1])))
        img = _scrap_head(150)
        rot = pygame.transform.rotate(img, -ang)
        surf.blit(rot, rot.get_rect(center=(h.x + off[0], h.y + off[1])))


_SCRAP_IMG = {}


def _scrap_head(size):
    if size not in _SCRAP_IMG:
        from . import standins
        try:
            if standins.forced():
                raise FileNotFoundError("Scrapmaw")
            im = pygame.image.load(os.path.join(_VOID, "Scrapmaw.png")).convert_alpha()
        except (OSError, pygame.error):  # not in this build: drawn in code
            im = standins.void_image("Scrapmaw", 256)
        im = pygame.transform.smoothscale(im, (size, size))
        _SCRAP_IMG[size] = pygame.transform.rotate(im, -25)  # the art faces down-right; make it face right
    return _SCRAP_IMG[size]


def _seg_dist(p, a, b):
    ab = b - a
    t = 0.0 if ab.length_squared() == 0 else max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared()))
    return p.distance_to(a + ab * t)


def scrapmaw_update(run, dt):
    """Every 20-30 s (Easy ~40 s, D Mode 18-24 s) during a fight on The Void, Scrapmaw comes for a random player."""
    test = run.options.get("enemy_test")
    if test not in (None, "scrapmaw") and test:
        return
    if test != "scrapmaw":
        if run.floor_def.get("style") != "void" or run.final is not None or getattr(run.room, "kind", "") == "final":
            return
        if not run.room.started or run.room.cleared:
            return
    if not hasattr(run, "scrap_cd"):
        run.scrap_cd = 6.0 if test else random.uniform(14, 22)
    if any(isinstance(it, Scrapmaw) and it.alive for it in run.room.interactables):
        return
    run.scrap_cd -= dt
    if run.scrap_cd > 0:
        return
    diff = getattr(run, "difficulty", 1)
    run.scrap_cd = 7.0 if test else (random.uniform(36, 44) if diff == 0 else
                                     random.uniform(18, 24) if extreme(run) else random.uniform(20, 30))
    alive = run.alive_players()
    if not alive:
        return
    p = random.choice(alive)
    ang = random.uniform(0, math.tau)
    u = V(math.cos(ang), math.sin(ang))
    nrm = V(-u.y, u.x)
    through = p.pos + nrm * random.uniform(-50, 50)
    a, b = through - u * 1100, through + u * 1100
    run.room.interactables.append(Scrapmaw(through, [a.x, a.y, b.x, b.y], p.pid))
    run.sound.play("void/Scrapmaw_Portal", 0.2)
    run.sound.play("void/Scrapmaw_Spawn", 0.2)
    run.emit("seen", None, key="event:scrapmaw")


# =============================================================================== Voidbound ICBM
VBI_TRACK, VBI_FALL, VBI_GONE = 3.0, 0.8, 5.5
VBI_PURPLE = (170, 90, 255)


def ai_vbicbm(self, dt, run):
    """Voidbound ICBM: lurks above a player with a circular mark, stops tracking, dives, and sets off a pattern of
    smaller delayed blasts around them, laid out by the way they face. D Mode: leads your movement."""
    self.vel = V()
    if not hasattr(self, "icbm_t"):
        self.icbm_t = 0
        self.jump_to = V(self.pos)
        self.state, self.st = "gone", random.uniform(0.6, 1.8)
        self.alpha, self.invuln = 0, True
        self.radius = self.height * 0.55  # hitbox as big as the drawn missile: easy to shoot down
    self.st -= dt
    if self.state == "gone":
        if self.st <= 0:
            alive = run.alive_players()
            if not alive:
                self.st = 1.0
                return
            self.icbm_tgt = random.choice(alive).pid
            self.state, self.st = "track", VBI_TRACK
            self.alpha, self.invuln = 255, False
            _snd(self, run, "void/Voidbound_ICBM_Indicator", 0.1)
            self.icbm_follow(run, snap=True)
    elif self.state == "track":
        self.icbm_follow(run)
        if self.st <= 0:
            self.state, self.st = "fall", VBI_FALL
            self.fall_from = V(self.pos)
            _snd(self, run, "void/Voidbound_ICBM_IndicatorFinal", 0.1)
    elif self.state == "fall":
        k = 1 - max(0.0, self.st) / VBI_FALL
        self.pos = self.fall_from + (self.jump_to - self.fall_from) * (k * k)
        if self.st <= 0:
            self.vbicbm_pattern(run)


def vbicbm_pattern(self, run):
    """The blast pattern: always one on the mark, plus a ring, a cross or a line along the target's facing."""
    from .entities import Hazard
    c = V(self.jump_to)
    p = next((q for q in run.alive_players() if q.pid == getattr(self, "icbm_tgt", None)), None)
    face = getattr(p, "aim", 0.0) if p is not None else 0.0
    face = face if isinstance(face, (int, float)) else 0.0
    spots = [(c, 0.0)]
    kind = random.choice(["ring", "cross", "line"])
    if kind == "ring":
        spots += [(c + vec_from_angle(face + i * math.tau / 8, 150), 0.25) for i in range(8)]
        spots += [(c + vec_from_angle(face + (i + 0.5) * math.tau / 8, 270), 0.5) for i in range(8)]
    elif kind == "cross":
        for k in range(4):
            for j in (1, 2, 3):
                spots.append((c + vec_from_angle(face + k * math.pi / 2 + math.pi / 4, 115 * j), 0.18 * j))
    else:
        for j in range(1, 6):
            spots.append((c + vec_from_angle(face, 110 * j), 0.15 * j))
            spots.append((c + vec_from_angle(face + math.pi, 110 * j), 0.15 * j))
        for j in (-1, 1):
            spots.append((c + vec_from_angle(face + j * math.pi / 2, 120), 0.2))
    for pos, delay in spots:
        if not ROOM.inflate(40, 40).collidepoint(pos):
            continue
        run.hazards.append(Hazard(pos, 62, 0, 0, "enemy", "bomb", VBI_PURPLE, fuse=0.55 + delay,
                                  burst=dmg(run, "vbicbm")))
    _snd(self, run, "void/Voidbound_ICBM_Explosion", 0.1, c)
    run.fx.add_shake(10)
    self.mouth_t = 0.6
    gone = VBI_GONE
    if getattr(run, "multiplayer", False) and len(run.alive_players()) == 1:
        gone *= 4
    self.state, self.st = "gone", gone
    self.alpha, self.invuln = 0, True
    self.pos = V(c.x, max(ROOM.top + 70, c.y - 190))


_VBI_IMG = {}


def _vbi_img(name, size):
    key = (name, size)
    if key not in _VBI_IMG:
        from . import standins
        try:
            if standins.forced():
                raise FileNotFoundError(name)
            im = pygame.image.load(os.path.join(_VOID, name + ".png")).convert_alpha()
            _VBI_IMG[key] = pygame.transform.smoothscale(im, (size, size))
        except (OSError, pygame.error):  # not in this build: drawn in code
            _VBI_IMG[key] = standins.void_image(name, size)
    return _VBI_IMG[key]


def draw_vbicbm(self, surf, off, assets):
    t = pygame.time.get_ticks() / 1000
    if self.state in ("track", "fall"):  # the star mark, spinning under its target
        cx, cy = self.jump_to.x + off[0], self.jump_to.y + off[1]
        k = 1 - max(0.0, self.st) / (VBI_TRACK if self.state == "track" else VBI_FALL)
        size = int(150 + 40 * math.sin(t * 6) * (0.3 if self.state == "track" else 1))
        mark = pygame.transform.rotate(_vbi_img("Voidbound_ICBM_indicator", 200), (t * 70) % 360)
        mark = pygame.transform.smoothscale(mark, (size, size))
        mark.set_alpha(150 + int(100 * k))
        surf.blit(mark, mark.get_rect(center=(cx, cy)))
    if self.alpha <= 0 or self.state == "gone":
        return
    x, y = self.pos.x + off[0], self.pos.y + off[1]
    size = int(self.height * 1.6 * (1.0 + (0.5 * (1 - max(0.0, self.st) / VBI_FALL) if self.state == "fall" else 0)))
    img = frame_at("VBICBMFall" if self.state == "fall" else "VBICBMIdle", size,
                   (VBI_FALL - self.st) if self.state == "fall" else t, loop=self.state != "fall")
    if self.flash > 0:
        img = img.copy()
        img.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
    r = img.get_rect(center=(x, y))
    surf.blit(img, r)
    _hp_bar(self, surf, x, r.top + size * 0.1)


AI = {"baby": ai_baby, "icbm": ai_icbm, "mart": ai_mart, "guardian": ai_guardian, "vbaby": ai_baby,
      "vbicbm": ai_vbicbm, "vbguardian": ai_guardian}
METHODS = {"baby_lock": baby_lock, "icbm_follow": icbm_follow, "icbm_blast": icbm_blast, "guard_aim": guard_aim,
           "vbicbm_pattern": vbicbm_pattern, "vbg_burst": vbg_burst}
DRAW = {"baby": draw_baby, "icbm": draw_icbm, "mart": draw_mart, "guardian": draw_guardian, "vbaby": draw_baby,
        "vbicbm": draw_vbicbm, "vbguardian": draw_guardian}
PHASE = ("baby", "icbm", "mart", "guardian", "vbaby", "vbicbm", "vbguardian")  # pass through desks and debris
NO_CONTACT = ("icbm", "guardian", "vbicbm", "vbguardian")  # only their blast / bullets hurt


# events that are not room enemies, for the cheat menu's enemy tester
EVENTS = {"operator": "Operator (event)", "scrapmaw": "Scrapmaw (event)"}


def enemy_test_update(run, dt):
    """Cheat menu: an empty room with one chosen enemy, which comes back shortly after it dies."""
    eid = run.options.get("enemy_test")
    if not eid or eid in EVENTS:
        return
    if any(e.eid == eid and not e.dead for e in run.enemies):
        run.test_respawn = 1.5
        return
    run.test_respawn = getattr(run, "test_respawn", 0.3) - dt
    if run.test_respawn <= 0:
        from .enemies import Enemy
        run.enemies.append(Enemy(run, eid, V(ROOM.centerx, ROOM.top + 170)))
        run.test_respawn = 1.5
