"""Player-shot looks: every gun has its own little shot (a slug, a tracer, a bee, a rocket...).

Each look is drawn once on a small transparent canvas, pointing right, and cached per size / colour; the rotations are
cached in 3 degree steps like guns.gun_image_at, so hundreds of shots on screen cost one blit each. Enemy bullets never
come here. The art follows docs/superpowers/specs/shot-visuals/sheet.png.
"""
import math
import random
import pygame
from . import content as C
from . import entities

LOOKS = ("revolver", "shotgun", "smg", "laser", "bubble", "pistol", "sniper", "flamer", "beehive", "minigun",
         "rocket", "railgun", "crossbow", "ricochet", "triple", "starcannon", "zapper", "golden", "frostgun",
         "boomerang", "paperplane", "curveball")
LOOK_CODE = {look: i + 1 for i, look in enumerate(LOOKS)}  # 0 = no look
CODE_LOOK = {v: k for k, v in LOOK_CODE.items()}
SPIN = frozenset({"starcannon", "boomerang", "ricochet", "curveball"})
SPIN_RATE = {"starcannon": 4.0, "boomerang": 12.0, "ricochet": 9.0, "curveball": 10.0}  # rad/s
TAU = math.tau
STEPS = 120
ROT_STEPS = {"flamer": 24, "zapper": 30}  # round-ish blobs need fewer turns (15 degree steps)
SPIN_LIFE = 0.8  # s a typical shot is in the air: the spin angle is SPIN_RATE * SPIN_LIFE * the fraction of range used

_BASE = {}  # (look, size, color, stage, glow) -> (the shot pointing right, cropped to what was drawn; its centre point)
_ROT = {}   # (..., step) -> rotated copy
_OFF = {}   # id(rotated image) -> (x, y) of the bullet's centre inside it


def cache_size():
    return len(_BASE) + len(_ROT)


def cache_bytes():
    return sum(i.get_width() * i.get_height() * 4 for i in list(_ROT.values()) + [e[0] for e in _BASE.values()])


# --------------------------------------------------------------------------- drawing helpers
class _Pen:
    """Draws in the look's own units (1 unit = 1 px at the gun's normal shot size), centred, pointing right."""

    def __init__(self, surf, k):
        self.s, self.k = surf, k
        self.cx = self.cy = surf.get_width() / 2

    def p(self, x, y):
        return (self.cx + x * self.k, self.cy + y * self.k)

    def pts(self, pts, sx=1.0, sy=1.0, dx=0.0, dy=0.0):
        return [self.p(x * sx + dx, y * sy + dy) for x, y in pts]

    def w(self, v):
        return max(1, round(v * self.k))

    def r(self, v):
        return max(1, round(v * self.k))

    def line(self, a, b, col, width):
        pygame.draw.line(self.s, col, self.p(*a), self.p(*b), self.w(width))

    def poly(self, pts, col):
        pygame.draw.polygon(self.s, col, pts)

    def circle(self, x, y, rad, col, width=0):
        pygame.draw.circle(self.s, col, self.p(x, y), self.r(rad), width if width == 0 else max(1, round(width * self.k)))

    def glow(self, x, y, rad, col, a):
        """Soft halo, never wider than `rad` (in units): three translucent rings, the brightest in the middle."""
        for i, f in enumerate((1.0, 0.7, 0.45)):
            pygame.draw.circle(self.s, (*col, int(a * (i + 1) / 3)), self.p(x, y), max(1, round(rad * f * self.k)))

    def capsule(self, L, w, col, tip=None, edge=(30, 20, 20)):
        body = [(-L / 2, -w / 2), (L / 2 - w / 2, -w / 2), (L / 2, 0), (L / 2 - w / 2, w / 2), (-L / 2, w / 2)]
        self.poly(self.pts(body, 1.15, 1.4), edge)
        self.poly(self.pts(body), col)
        if tip:
            self.poly(self.pts([(L / 2 - w, -w / 2), (L / 2, 0), (L / 2 - w, w / 2)]), tip)

    def trail(self, length, col, width, x0=0.0):
        for i in range(8):
            f = i / 8
            c = tuple(int(v * (1 - f * 0.7)) for v in col) + (int(230 * (1 - f * 0.85)),)
            self.circle(x0 - length * f, 0, max(0.6, width * (1 - f)), c)


# --------------------------------------------------------------------------- the looks
def _revolver(g, col, stage, glow):
    g.trail(26, (180, 150, 80), 3)
    g.capsule(16, 7, (225, 180, 80), tip=(190, 110, 60))


def _shotgun(g, col, stage, glow):  # hot buckshot: yellow-white tracer, orange tail, a couple of sparks
    g.line((-13, 0), (0, 0), (190, 70, 20), 2)
    g.line((-6, 0), (0, 0), (255, 175, 70), 3)
    if glow:
        g.glow(0, 0, 4.5, (255, 170, 60), 110)
    g.circle(0, 0, 2, (255, 250, 215))
    g.circle(-9, -3, 1, (255, 220, 140))
    g.circle(-15, 2, 1, (255, 220, 140))


def _smg(g, col, stage, glow):
    g.line((-30, 0), (-22, 0), (140, 220, 90, 110), 3)
    g.line((-8, 0), (6, 0), (140, 220, 90), 3)
    g.circle(6, 0, 2, (235, 255, 200))


def _laser(g, col, stage, glow):
    if glow:
        g.glow(0, 0, 6.5, tuple(col[:3]), 90)
    g.line((-20, 0), (14, 0), (255, 60, 120), 6)
    g.line((-20, 0), (14, 0), (255, 200, 225), 3)


def _bubble(g, col, stage, glow):
    g.circle(0, 0, 10, (140, 220, 255, 60))
    g.circle(0, 0, 10, (190, 240, 255, 200), 2)
    r = pygame.Rect(0, 0, g.r(11), g.r(11))
    r.center = g.p(0, 0)
    pygame.draw.arc(g.s, (255, 255, 255, 230), r, 1.8, 3.0, 2)
    g.circle(4, -4, 2, (255, 255, 255, 240))


def _pistol(g, col, stage, glow):
    g.trail(18, (170, 170, 130), 3)
    g.capsule(12, 6, (240, 230, 170), tip=(200, 160, 90))


def _sniper(g, col, stage, glow):
    g.line((-52, 0), (0, 0), (120, 120, 140), 1)
    g.line((-24, 0), (0, 0), (255, 255, 255), 3)
    if glow:
        g.glow(0, 0, 7, (255, 255, 255), 90)
    g.capsule(14, 5, (230, 230, 240), tip=(150, 150, 170))


def _flamer(g, col, stage, glow):
    """One puff of the Flamethrower's stream, by age (stage 0 = at the nozzle, 7 = spent): small and bright yellow-white,
    then growing, flickering orange, finally a big grey wisp of smoke."""
    k = stage / 7
    rnd = random.Random(stage * 17 + 3)
    rad = 2.5 + k * 8.5
    if k < 0.85:
        c = (255, int(235 - 150 * k), int(150 - 120 * k), int(235 - 80 * k))
    else:
        c = (125, 105, 105, 120)
    if glow and k < 0.6:
        g.glow(0, 0, rad + 3, (255, 220, 120), 90 - int(70 * k))
    if k > 0.2:  # flickering licks around the body, more of them as it grows
        for _ in range(2 + stage // 2):
            g.circle(rnd.uniform(-0.6, 0.6) * rad, rnd.uniform(-0.6, 0.6) * rad, rad * rnd.uniform(0.45, 0.7), c)
    g.circle(0, 0, rad, c)
    if k < 0.85:
        g.circle(0, 0, rad * (0.55 - 0.2 * k), (255, 235, 150, 235))
    if k < 0.5:
        g.circle(0, 0, rad * 0.25, (255, 255, 255, 255))


def _beehive(g, col, stage, glow):
    for dx, dy in ((-9, -10), (-2, -11)):
        r = pygame.Rect(0, 0, g.r(9), g.r(7))
        r.center = g.p(dx + 4.5, dy + 3.5)
        pygame.draw.ellipse(g.s, (230, 240, 255, 230), r)
    body = [(-8, -5), (8, -5), (11, 0), (8, 5), (-8, 5), (-11, 0)]
    g.poly(g.pts(body, 1.15, 1.25), (40, 30, 10))
    g.poly(g.pts(body), (255, 210, 40))
    for sx in (-4, 2):
        g.poly(g.pts([(sx, -5), (sx + 2.5, -5), (sx + 2.5, 5), (sx, 5)]), (40, 30, 10))
    g.circle(10, 0, 3, (40, 30, 10))


def _minigun(g, col, stage, glow):
    g.line((-24, 0), (-18, 0), (255, 240, 140, 120), 2)
    g.line((-6, 0), (4, 0), (255, 240, 140), 2)


def _rocket(g, col, stage, glow):
    for i in range(5):  # smoke
        c = 150 - i * 15
        g.circle(-18 - i * 7, 0, 3 + i * 1.3, (c, c, c, 200 - i * 35))
    if glow:
        g.glow(-14, 0, 8, (255, 140, 40), 120)
    g.poly(g.pts([(-12, -4), (-22, 0), (-12, 4)]), (255, 180, 60))
    g.capsule(26, 9, (170, 175, 185), tip=(220, 60, 50))
    g.poly(g.pts([(-12, -4), (-16, -9), (-6, -4)]), (220, 60, 50))
    g.poly(g.pts([(-12, 4), (-16, 9), (-6, 4)]), (220, 60, 50))


def _railgun(g, col, stage, glow):
    if glow:
        g.glow(0, 0, 8, (80, 255, 255), 70)
    g.line((-52, 0), (10, 0), (60, 200, 220), 5)
    g.line((-52, 0), (10, 0), (220, 255, 255), 2)
    for i in range(4):
        r = pygame.Rect(0, 0, g.r(6), g.r(15))
        r.center = g.p(-42 + i * 14, 0)
        pygame.draw.ellipse(g.s, (120, 255, 255), r, 1)


def _crossbow(g, col, stage, glow):
    g.line((-22, 0), (10, 0), (150, 100, 60), 3)
    g.poly(g.pts([(10, -4), (18, 0), (10, 4)]), (200, 205, 215))
    g.poly(g.pts([(-22, 0), (-28, -6), (-16, 0)]), (220, 70, 60))
    g.poly(g.pts([(-22, 0), (-28, 6), (-16, 0)]), (220, 70, 60))


def _ricochet(g, col, stage, glow):  # spins
    g.circle(0, 0, 8, (60, 60, 90))
    g.circle(0, 0, 6, (200, 200, 255))
    for i in range(3):
        a = i * TAU / 3
        g.line((0, 0), (math.cos(a) * 6, math.sin(a) * 6), (90, 90, 140), 2)


def _ricochet_t(g, col, stage, glow):
    g.trail(20, (150, 150, 230), 3)
    for a, d in ((0.45, 10), (-0.3, 11), (0.05, 12)):
        sa = math.pi + a
        g.line((math.cos(sa) * d, math.sin(sa) * d), (math.cos(sa) * (d + 5), math.sin(sa) * (d + 5)), (255, 240, 180), 1)


def _triple(g, col, stage, glow):
    g.trail(12, (170, 120, 120), 2)
    g.capsule(12, 7, (255, 190, 190), tip=(220, 120, 120))


def _starcannon(g, col, stage, glow):  # spins
    R = 12
    if glow:
        g.glow(0, 0, 15, (255, 230, 80), 80)
    pts = [(math.cos(i * TAU / 10 - math.pi / 2) * (R if i % 2 == 0 else R * 0.45),
            math.sin(i * TAU / 10 - math.pi / 2) * (R if i % 2 == 0 else R * 0.45)) for i in range(10)]
    g.poly(g.pts(pts, dx=1, dy=1), (120, 90, 20))
    g.poly(g.pts(pts), (255, 240, 110))
    g.circle(0, 0, 3, (255, 255, 230))


def _zapper(g, col, stage, glow):  # `stage` picks one of three crackle patterns
    if glow:
        g.glow(0, 0, 9, (150, 190, 255), 90)
    rnd = random.Random(11 + stage)
    for _ in range(4):
        a = rnd.uniform(0, TAU)
        pts = [g.p(0, 0)] + [g.p(math.cos(a) * j * 6 + rnd.uniform(-3, 3), math.sin(a) * j * 6 + rnd.uniform(-3, 3))
                             for j in range(1, 4)]
        pygame.draw.lines(g.s, (200, 225, 255), False, pts, 1)
    g.circle(0, 0, 6, (170, 200, 255))
    g.circle(0, 0, 3, (255, 255, 255))


def _golden(g, col, stage, glow):
    g.line((-46, 0), (6, 0), (200, 150, 30), 4)
    g.line((-24, 0), (6, 0), (255, 235, 140), 2)
    if glow:
        g.glow(0, 0, 9, (255, 210, 40), 100)
    g.capsule(16, 8, (255, 210, 40), tip=(255, 245, 190), edge=(120, 80, 10))
    for sx, sy in ((-20, 6), (-12, -8), (-30, -3), (-6, 9)):
        g.line((sx - 3, sy), (sx + 3, sy), (255, 255, 220), 1)
        g.line((sx, sy - 3), (sx, sy + 3), (255, 255, 220), 1)


def _frostgun(g, col, stage, glow):
    for i, (dy) in enumerate((-3, 3, -2, 4, -4, 1)):
        g.circle(-10 - i * 6, dy, 1, (200, 240, 255))
    shard = [(-10, 0), (0, -5), (12, 0), (0, 5)]
    g.poly(g.pts(shard, 1.2, 1.3), (60, 110, 150))
    g.poly(g.pts(shard), (170, 230, 255))
    g.line((-6, 0), (8, 0), (255, 255, 255), 1)


def _boomerang(g, col, stage, glow):  # spins
    w, h = 30, 9
    rect = pygame.Rect(0, 0, g.r(w), g.r(h))
    rect.center = g.p(0, 0)
    pygame.draw.rect(g.s, (120, 80, 40), rect, border_radius=2)
    pygame.draw.rect(g.s, (230, 200, 120), rect.inflate(-2, -2), border_radius=2)
    for i in range(-13, 14, 4):
        top = g.p(i, -h / 2 + 1)
        pygame.draw.line(g.s, (90, 60, 30), top, (top[0], top[1] + g.r(3 if i % 8 else 5)), 1)


def _boomerang_t(g, col, stage, glow):
    g.trail(16, (230, 200, 120), 2)


def _paperplane(g, col, stage, glow):
    g.trail(26, (120, 120, 150), 1, x0=-8)
    pts = [(14, 0), (-10, -9), (-6, 0), (-10, 9)]
    g.poly(g.pts(pts, 1.1, 1.1, 1, 2), (90, 90, 110))
    g.poly(g.pts(pts), (245, 245, 255))
    g.line((14, 0), (-6, 0), (170, 170, 200), 1)


def _curveball(g, col, stage, glow):  # spins
    g.circle(0, 0, 9, (60, 50, 50))
    g.circle(0, 0, 8, (250, 248, 240))
    for sgn in (-1, 1):
        r = pygame.Rect(0, 0, g.r(14), g.r(14))
        r.center = g.p(sgn * 7, 0)
        pygame.draw.arc(g.s, (220, 40, 50), r, 0.6 if sgn > 0 else 3.7, 2.5 if sgn > 0 else 5.6, 1)


def _curveball_t(g, col, stage, glow):
    g.trail(18, (160, 110, 110), 3)


_DRAW = {"revolver": _revolver, "shotgun": _shotgun, "smg": _smg, "laser": _laser, "bubble": _bubble,
         "pistol": _pistol, "sniper": _sniper, "flamer": _flamer, "beehive": _beehive, "minigun": _minigun,
         "rocket": _rocket, "railgun": _railgun, "crossbow": _crossbow, "ricochet": _ricochet,
         "triple": _triple, "starcannon": _starcannon, "zapper": _zapper, "golden": _golden,
         "frostgun": _frostgun, "boomerang": _boomerang, "paperplane": _paperplane, "curveball": _curveball,
         "ricochet~": _ricochet_t, "boomerang~": _boomerang_t, "curveball~": _curveball_t}
_EXT = {"laser": 40, "zapper": 36, "sniper": 56, "railgun": 56, "golden": 50, "rocket": 60, "paperplane": 40, "smg": 34, "minigun": 28,
        "crossbow": 32, "revolver": 32, "pistol": 22, "flamer": 20, "boomerang": 18, "ricochet": 18,
        "boomerang~": 20, "ricochet~": 28, "curveball~": 22, "frostgun": 52}
_REF = {"pistol": 5}  # the size each look was drawn for; others use their gun's own shot size


def _ref(look):
    return _REF.get(look) or C.WEAPONS.get(look.rstrip("~"), {}).get("size", 6) or 6


def _canvas(look, size, color, stage, glow):
    """The look drawn on its working canvas (uncropped; nothing may touch the canvas edge or it would be clipped)."""
    k = min(2.0, max(0.5, size / _ref(look)))
    ext = int(_EXT.get(look, 16) * k) + 4
    img = pygame.Surface((ext * 2, ext * 2), pygame.SRCALPHA)
    _DRAW[look](_Pen(img, k), color, stage, glow)
    return img


def _base(look, size, color, stage, glow):
    key = (look, size, color, stage, glow)
    img = _BASE.get(key)
    if img is None:
        img = _crop(_canvas(look, size, color, stage, glow))
        _BASE[key] = img
    return img


def _crop(img):
    """Cut the canvas down to the drawn pixels. Returns (tight image, pivot): where the shot's centre sits inside it."""
    w, h = img.get_size()
    r = img.get_bounding_rect()
    if r.w == 0:
        return img, (w / 2, h / 2)
    return img.subsurface(r).copy(), (w / 2 - r.x, h / 2 - r.y)


def _base(look, size, color, stage, glow):
    key = (look, size, color, stage, glow)
    ent = _BASE.get(key)
    if ent is None:
        ent = _BASE[key] = _crop(_canvas(look, size, color, stage, glow))
    return ent


def shot_image(look, size, angle, color, stage=0, glow=True):
    """The shot for `look`, `size` px big, rotated to `angle` (radians, screen coordinates); cached, angle in 3 degree
    steps. `stage` (0-7) is the flame's age (the zapper uses it as a crackle frame)."""
    size = max(2, min(20, int(round(size))))
    color = tuple(color)[:3]
    stage = max(0, min(7, int(stage)))
    n = ROT_STEPS.get(look, STEPS)
    step = int(round(math.degrees(angle) / (360 / n))) % n
    key = (look, size, color, stage, glow, step)
    img = _ROT.get(key)
    if img is None:
        base, (px, py) = _base(look, size, color, stage, glow)
        a = -step * (360 / n)  # pygame turns counter-clockwise on screen
        img = pygame.transform.rotate(base, a)
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        vx, vy = px - base.get_width() / 2, py - base.get_height() / 2
        _OFF[id(img)] = (img.get_width() / 2 + vx * ca + vy * sa, img.get_height() / 2 - vx * sa + vy * ca)
        _ROT[key] = img
    return img


def shot_pivot(img):
    """Where the bullet's centre sits inside a `shot_image` (the cropped image is not centred on it)."""
    return _OFF.get(id(img)) or (img.get_width() / 2, img.get_height() / 2)


def draw_shot(surf, b, x, y):
    """Draw player bullet `b` centred at (x, y). Spinning looks turn with the distance flown, the rest point along the flight."""
    look = b.look
    v = b.vel
    flight = math.atan2(v.y, v.x) if (v.x or v.y) else 0.0
    size = b.size
    glow = not entities.CONTRAST
    if not glow:  # accessibility: quieter shots so the enemy bullets stand out
        size = max(2, size * 0.7)
    stage = 0
    if look == "flamer":
        stage = min(7, int(8 * (1 - max(0.0, min(1.0, b.range / max(1, b.max_range))))))
    elif look == "zapper":
        stage = (pygame.time.get_ticks() // 90) % 3
    col = b.color
    if look in SPIN:
        if look + "~" in _DRAW:
            t = shot_image(look + "~", size, flight, col, 0, glow)
            ox, oy = shot_pivot(t)
            surf.blit(t, (round(x - ox), round(y - oy)))
        used = 1 - max(0.0, b.range) / max(1, b.max_range)  # distance flown, so each shot has its own phase
        ang = used * SPIN_RATE[look] * SPIN_LIFE
    else:
        ang = flight
    img = shot_image(look, size, ang, col, stage, glow)
    ox, oy = shot_pivot(img)
    surf.blit(img, (round(x - ox), round(y - oy)))
