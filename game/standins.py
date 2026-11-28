"""Stand-ins drawn in code for the art and sounds that are not ours to publish.

The public build leaves out NULLSCAPE's Void creature and Celestial art and sounds and two copyrighted songs
(third-party: fine to play privately, not ours to distribute). Every loader falls back to this module when a file is missing, so the public exe shows
original drawings instead: the Void's creatures (Baby, ICBM, Mart, Guardian and their Voidbound forms, the Operator,
Scrapmaw), The Celestial (a winged figure of light, with a frame set for every animation she plays), her portrait,
sky and stars, and synthesized sounds named after what they are (charge, fire, impact, beam, talk...).

GG_PUBLIC=1 makes a local copy use the stand-ins too (to see what the public build looks like).
"""
import math
import os
import random
import pygame

TAU = math.tau
B = 256  # drawing canvas; frames are scaled to the size asked for

VOID_BLACK = (8, 4, 14)
VOID_PINK = (255, 90, 200)
VOID_VIOLET = (150, 70, 245)
VB_PURPLE = (190, 90, 255)
SCRAP_ORANGE = (255, 140, 40)
CEL_PINK = (255, 90, 200)
CEL_LIGHT = (255, 218, 246)
WHITE = (255, 255, 255)

# frame counts and durations of every animation (the same timing the game's logic expects)
VOID_META = {"BabyIdle": (8, 0.08), "BabyCharge": (13, 0.07), "BabyTrans": (4, 0.07), "ICBMAnim": (7, 0.1),
             "MartIdle": (40, 0.08), "GuardianIdle": (25, 0.1), "GuardianFire": (25, 0.1), "VBabyIdle": (18, 0.1),
             "VBabyLock": (7, 0.1), "VBabyTrans": (4, 0.1), "VBICBMIdle": (18, 0.12), "VBICBMFall": (27, 0.1),
             "VBGuardIdle": (20, 0.1), "VBGuardShoot": (15, 0.1)}
CEL_META = {"Cocoon": (30, 0.05), "BreakFree": (30, 0.05), "EyesOpening": (30, 0.05), "CutterEnd": (60, 0.05),
            "CutterLoop": (60, 0.05), "CutterStart": (60, 0.05), "FinalSwing": (25, 0.05), "Idle": (25, 0.05),
            "Swing": (25, 0.05), "SwingFlipped": (25, 0.05)}


def forced():
    return os.environ.get("GG_PUBLIC") == "1"


def _canvas(w=B, h=B):
    return pygame.Surface((w, h), pygame.SRCALPHA)


def _glow(s, c, r, col, alpha=60, steps=6):
    for i in range(steps):
        k = 1 - i / steps
        g = pygame.Surface((int(r * 2 * k) + 2, int(r * 2 * k) + 2), pygame.SRCALPHA)
        pygame.draw.circle(g, (*col, int(alpha / steps * (i + 1))), g.get_rect().center, int(r * k))
        s.blit(g, g.get_rect(center=(int(c[0]), int(c[1]))))


def _poly(s, col, pts, edge=None, w=2):
    pygame.draw.polygon(s, col, pts)
    if edge:
        pygame.draw.polygon(s, edge, pts, w)


def _scale(s, w, h=None):
    return pygame.transform.smoothscale(s, (int(w), int(h or w)))


# ================================================================================== the Void's creatures
def _eye(s, c, w, h, col, closed=False, slit=True):
    x, y = c
    if closed:
        pygame.draw.line(s, col, (x - w // 2, y), (x + w // 2, y), 4)
        return
    pygame.draw.ellipse(s, (250, 240, 250), (x - w // 2, y - h // 2, w, h))
    pygame.draw.ellipse(s, col, (x - w * 0.3, y - h * 0.42, w * 0.6, h * 0.84))
    if slit:
        pygame.draw.ellipse(s, VOID_BLACK, (x - w * 0.07, y - h * 0.36, w * 0.14, h * 0.72))
    pygame.draw.circle(s, WHITE, (int(x - w * 0.14), int(y - h * 0.16)), max(2, int(w * 0.06)))


def _baby(frac, mode, vb):
    """A void hatchling: a round black body, one big eye (two when Voidbound), little tentacles."""
    s = _canvas()
    edge = VB_PURPLE if vb else VOID_PINK
    t = frac * TAU
    cx, cy = 128, 136 + 6 * math.sin(t)
    w, h = 160, 140
    if mode == "charge":  # lunging: stretched, with speed streaks
        w, h = 196, 112
        for i in range(5):
            y = cy - 40 + i * 20
            pygame.draw.line(s, (*edge, 140), (cx - 128, y), (cx - 70, y), 3)
    if mode == "lock":  # about to charge: spikes come out
        for i in range(10):
            a = i * TAU / 10 + 0.2
            r0, r1 = 70, 70 + 30 * (0.5 + 0.5 * frac)
            _poly(s, edge, [(cx + math.cos(a - 0.12) * r0, cy + math.sin(a - 0.12) * r0),
                            (cx + math.cos(a) * r1, cy + math.sin(a) * r1),
                            (cx + math.cos(a + 0.12) * r0, cy + math.sin(a + 0.12) * r0)])
    for i in range(5):  # tentacles
        x0 = cx - 50 + i * 25
        pts = [(x0 + 6 * math.sin(t + i + k * 0.8), cy + h * 0.38 + k * 9) for k in range(6)]
        pygame.draw.lines(s, VOID_BLACK, False, pts, 9)
        pygame.draw.lines(s, edge, False, pts, 2)
    _glow(s, (cx, cy), w * 0.62, edge, 50)
    pygame.draw.ellipse(s, VOID_BLACK, (cx - w / 2, cy - h / 2, w, h))
    pygame.draw.ellipse(s, edge, (cx - w / 2, cy - h / 2, w, h), 4)
    if vb:
        rng = random.Random(7)
        for _ in range(4):  # cracks of violet light
            x, y = cx + rng.uniform(-50, 50), cy + rng.uniform(-40, 40)
            pts = [(x, y)]
            for _k in range(3):
                x += rng.uniform(-14, 14)
                y += rng.uniform(-14, 14)
                pts.append((x, y))
            pygame.draw.lines(s, VB_PURPLE, False, pts, 2)
        for dx in (-1, 1):  # little horns
            _poly(s, VOID_BLACK, [(cx + dx * 34, cy - h / 2 + 12), (cx + dx * 54, cy - h / 2 - 26),
                                  (cx + dx * 58, cy - h / 2 + 22)], edge)
    eye_col = (255, 40, 60) if mode in ("lock", "charge") else edge
    blink = mode == "idle" and (frac % 1.0) > 0.86
    if vb:
        for dx, sz in ((-26, 1.0), (30, 0.7)):
            _eye(s, (cx + dx, cy - 6), int(52 * sz), int(42 * sz), eye_col, blink)
    else:
        _eye(s, (cx, cy - 6), 74, 58, eye_col, blink)
    return s


def _icbm(frac, vb, mode="idle"):
    """A warhead that hangs over you, nose down, one eye on the cone; exhaust flickers at the top."""
    s = _canvas()
    edge = VB_PURPLE if vb else VOID_PINK
    t = frac * TAU
    cx, cy = 128, 120 + 5 * math.sin(t)
    k = frac if mode == "fall" else 0.0
    if mode == "fall":  # diving: it tilts and its glow grows
        cy += 30 * k
    if vb:
        for i in range(3):  # rings of violet around it
            r = 60 + 25 * ((frac * 3 + i) % 3)
            pygame.draw.ellipse(s, (*VB_PURPLE, 90), (cx - r, cy + 20 - r * 0.25, r * 2, r * 0.5), 2)
    _glow(s, (cx, cy), 90 + 40 * k, edge, 50 + int(60 * k))
    flame = 24 + 10 * math.sin(t * 3)
    _poly(s, (255, 170, 60), [(cx - 16, 40), (cx, 40 - flame), (cx + 16, 40)])
    _poly(s, (255, 240, 160), [(cx - 8, 40), (cx, 40 - flame * 0.55), (cx + 8, 40)])
    for dx in (-1, 1):  # fins
        _poly(s, VOID_BLACK, [(cx + dx * 26, 52), (cx + dx * 52, 40), (cx + dx * 26, 96)], edge)
    pygame.draw.rect(s, VOID_BLACK, (cx - 28, 44, 56, 120), border_radius=12)
    pygame.draw.rect(s, edge, (cx - 28, 44, 56, 120), 3, border_radius=12)
    for y in (70, 92):
        pygame.draw.line(s, edge, (cx - 26, y), (cx + 26, y), 3)
    cone = [(cx - 28, 162), (cx + 28, 162), (cx, 222)]
    _poly(s, VOID_BLACK, cone, edge, 3)
    _eye(s, (cx, 182), 30, 22, (255, 50, 70) if mode == "fall" else edge)
    if mode == "fall":
        s = pygame.transform.rotate(s, 12 * math.sin(frac * TAU * 2))
        s = _scale(s, B * (1 + 0.25 * k))
    return s


def _mart(frac):
    """A wiry shadow with a jagged grin and two eyes; its edges flicker."""
    s = _canvas()
    t = frac * TAU
    cx, cy = 128, 132 + 4 * math.sin(t * 2)
    _glow(s, (cx, cy), 100, VOID_PINK, 40)
    pts = []
    for i in range(24):  # a teardrop body with a ragged, moving hem
        a = -math.pi / 2 + i * TAU / 24
        r = 70 + (32 if abs(math.sin(a)) > 0.9 and math.sin(a) < 0 else 0)
        if math.sin(a) > 0.3:
            r += 10 * math.sin(t * 3 + i)
        pts.append((cx + math.cos(a) * r * 0.85, cy + math.sin(a) * r))
    _poly(s, VOID_BLACK, pts, VOID_PINK, 3)
    for dx in (-1, 1):
        _poly(s, (255, 60, 120), [(cx + dx * 14, cy - 30), (cx + dx * 42, cy - 40), (cx + dx * 36, cy - 18)])
    teeth = [(cx - 44 + i * 11, cy + 12 + (0 if i % 2 else 14)) for i in range(9)]
    pygame.draw.lines(s, WHITE, False, teeth, 4)
    return s


def _guardian(frac, firing, vb):
    """A floating sentinel: a black octagon core with one eye and rings that turn around it."""
    s = _canvas()
    edge = VB_PURPLE if vb else VOID_PINK
    t = frac * TAU
    cx, cy = 128, 128 + 4 * math.sin(t)
    _glow(s, (cx, cy), 100, edge, 60 if firing else 40)
    for i in range(3 if vb else 2):  # rings, seen at an angle, turning
        a = t * (2 if firing else 1) + i * TAU / (3 if vb else 2)
        w, h = 200 - i * 26, 56 + 40 * abs(math.sin(a))
        pygame.draw.ellipse(s, edge, (cx - w / 2, cy - h / 2, w, h), 3)
        for k in range(4):  # spikes on the ring
            b = a + k * TAU / 4
            px, py = cx + math.cos(b) * w / 2, cy + math.sin(b) * h / 2
            pygame.draw.circle(s, edge, (int(px), int(py)), 5)
    oct_pts = [(cx + math.cos(i * TAU / 8 + TAU / 16) * 56, cy + math.sin(i * TAU / 8 + TAU / 16) * 56)
               for i in range(8)]
    _poly(s, VOID_BLACK, oct_pts, edge, 4)
    k = 0.5 + 0.5 * math.sin(t * 4) if firing else 0.0
    _eye(s, (cx, cy), int(52 + 16 * k), int(40 + 12 * k), (255, 60, 80) if firing else edge, slit=not firing)
    if firing:
        for i in range(8):
            a = i * TAU / 8 + t
            pygame.draw.line(s, (*edge, 160), (cx + math.cos(a) * 60, cy + math.sin(a) * 60),
                             (cx + math.cos(a) * (90 + 20 * k), cy + math.sin(a) * (90 + 20 * k)), 3)
    return s


def _operator(state):
    """The Operator (a HUD figure at the screen's edge): a coat and an old monitor for a head."""
    s = _canvas(160, 256)
    col = {"Operator_Idle": (90, 230, 140), "Operator_Waiting": (255, 210, 90), "Operator_Danger": (255, 70, 80),
           "Operator_Killing": (255, 40, 60)}.get(state, (90, 230, 140))
    _poly(s, (24, 20, 34), [(10, 256), (30, 150), (130, 150), (150, 256)], (60, 50, 80), 3)  # coat
    pygame.draw.rect(s, (60, 58, 70), (22, 40, 116, 104), border_radius=14)  # monitor
    pygame.draw.rect(s, (30, 28, 36), (22, 40, 116, 104), 4, border_radius=14)
    scr = pygame.Rect(34, 52, 92, 76)
    pygame.draw.rect(s, tuple(c // 6 for c in col), scr, border_radius=8)
    for y in range(scr.y, scr.bottom, 4):  # scanlines
        pygame.draw.line(s, (*col, 40), (scr.x + 2, y), (scr.right - 3, y))
    ex = {"Operator_Waiting": 10, "Operator_Danger": 0, "Operator_Killing": 0}.get(state, 0)
    eh = {"Operator_Danger": 20, "Operator_Killing": 8}.get(state, 12)
    for dx in (-20, 20):
        pygame.draw.ellipse(s, col, (80 + dx - 9 + ex, 82 - eh // 2, 18, eh))
    if state == "Operator_Killing":
        pygame.draw.rect(s, col, (60, 106, 40, 10))
    if state == "Operator_Danger":
        pygame.draw.rect(s, col, (76, 104, 8, 10))
    pygame.draw.line(s, (60, 58, 70), (80, 40), (64, 14), 3)  # antenna
    pygame.draw.circle(s, col, (64, 14), 5)
    return s


def _scrapmaw():
    """Scrapmaw's head: a scrap-metal serpent with an orange eye and an open jaw (faces right)."""
    s = _canvas()
    _glow(s, (150, 128), 100, SCRAP_ORANGE, 40)
    skull = [(30, 70), (170, 60), (236, 110), (210, 128), (60, 136)]
    jaw = [(60, 140), (206, 144), (226, 176), (40, 190)]
    _poly(s, (70, 66, 64), skull, (30, 28, 26), 4)
    _poly(s, (58, 54, 52), jaw, (30, 28, 26), 4)
    for i in range(7):  # teeth
        x = 70 + i * 21
        _poly(s, (235, 230, 220), [(x, 128), (x + 12, 128), (x + 6, 146)])
        _poly(s, (235, 230, 220), [(x + 6, 146 - 4), (x + 18, 146 - 4), (x + 12, 128 + 4)])
    for x, y in ((60, 84), (100, 78), (140, 74), (90, 170), (140, 168)):  # rivets
        pygame.draw.circle(s, (130, 124, 118), (x, y), 4)
    pygame.draw.circle(s, SCRAP_ORANGE, (176, 92), 13)
    pygame.draw.circle(s, (255, 230, 160), (180, 90), 5)
    return pygame.transform.rotate(s, 25)  # the game turns the head 25 degrees the other way


def _vbi_indicator():
    s = _canvas()
    pygame.draw.circle(s, (*VB_PURPLE, 200), (128, 128), 120, 4)
    for i in range(12):
        a = i * TAU / 12
        pygame.draw.line(s, VB_PURPLE, (128 + math.cos(a) * 100, 128 + math.sin(a) * 100),
                         (128 + math.cos(a) * 120, 128 + math.sin(a) * 120), 5)
    return s


def _vbi_particle():
    s = _canvas()
    _glow(s, (128, 128), 120, VB_PURPLE, 120)
    pygame.draw.circle(s, (230, 190, 255), (128, 128), 40)
    return s


_VOID_ANIM = {"BabyIdle": lambda f: _baby(f, "idle", False), "BabyTrans": lambda f: _baby(f, "lock", False),
              "BabyCharge": lambda f: _baby(f, "charge", False), "VBabyIdle": lambda f: _baby(f, "idle", True),
              "VBabyLock": lambda f: _baby(f, "lock", True), "VBabyTrans": lambda f: _baby(f, "charge", True),
              "ICBMAnim": lambda f: _icbm(f, False), "VBICBMIdle": lambda f: _icbm(f, True),
              "VBICBMFall": lambda f: _icbm(f, True, "fall"), "MartIdle": _mart,
              "GuardianIdle": lambda f: _guardian(f, False, False), "GuardianFire": lambda f: _guardian(f, True, False),
              "VBGuardIdle": lambda f: _guardian(f, False, True), "VBGuardShoot": lambda f: _guardian(f, True, True)}
_VOID_STATIC = {"Baby": lambda: _baby(0.2, "idle", False), "VoidboundBaby": lambda: _baby(0.2, "idle", True),
                "ICBM": lambda: _icbm(0.0, False), "VoidboundICBM": lambda: _icbm(0.0, True), "Mart": lambda: _mart(0.0),
                "Guardian": lambda: _guardian(0.1, False, False), "VoidboundGuardian": lambda: _guardian(0.1, False, True),
                "Scrapmaw": _scrapmaw, "Voidbound_ICBM_indicator": _vbi_indicator,
                "Voidbound_ICBM_mouth_particle": _vbi_particle}


def void_frames(name, size):
    n, d = VOID_META.get(name, (8, 0.08))
    fn = _VOID_ANIM.get(name)
    if fn is None:
        return [void_image(name, size, size)], [d]
    out = []
    for i in range(n):
        img = fn(i / n)
        out.append(_scale(img, size))
    return out, [d] * n


def void_image(name, w, h=None):
    """A still of a Void creature / the Operator / Scrapmaw, w x h (h=None: square)."""
    if name.startswith("Operator_"):
        img = _operator(name)
        if h is None:
            h = w
        return _scale(img, int(img.get_width() * h / img.get_height()), h)
    fn = _VOID_STATIC.get(name) or (lambda: _VOID_ANIM[name](0.0) if name in _VOID_ANIM else _baby(0.0, "idle", False))
    return _scale(fn(), w, h or w)


# ================================================================================== The Celestial
def _blade(s, base, ang, length, width=9):
    ux, uy = math.cos(ang), math.sin(ang)
    px, py = -uy, ux
    tip = (base[0] + ux * length, base[1] + uy * length)
    pts = [(base[0] + px * width, base[1] + py * width), tip, (base[0] - px * width, base[1] - py * width)]
    glow = _canvas()
    pygame.draw.polygon(glow, (*CEL_PINK, 80), [(x + px * 6, y + py * 6) for x, y in pts[:2]] +
                        [(x - px * 6, y - py * 6) for x, y in pts[1:]])
    s.blit(glow, (0, 0))
    _poly(s, WHITE, pts, CEL_PINK, 2)


def _celestial(t, arm_l=115.0, arm_r=65.0, blades=0.0, wing=1.0, alpha=255, eyes=1.0, trail=None, flash=0.0,
               blade_arms="both"):
    """The Celestial: a tall figure of light with three pairs of wings and a halo.
    arm angles in degrees (screen: 90 = straight down, -90 = straight up); blades = blade length 0..1;
    trail = (start_deg, end_deg, which arm 'l'/'r'/'both') draws the swing's arc."""
    s = _canvas()
    cx, cy = 128, 136 + 5 * math.sin(t)
    _glow(s, (cx, cy - 10), 118, CEL_PINK, 50)
    for side in (-1, 1):  # wings
        for i in range(3):
            a = math.radians(-150 + i * 32) if side < 0 else math.radians(-30 - i * 32)
            a += side * 0.08 * math.sin(t + i)
            ln = (92 - i * 12) * wing
            root = (cx + side * 10, cy - 40)
            tip = (root[0] + math.cos(a) * ln, root[1] + math.sin(a) * ln)
            mid = ((root[0] + tip[0]) / 2, (root[1] + tip[1]) / 2)
            nx, ny = -math.sin(a) * 14, math.cos(a) * 14
            feather = [root, (mid[0] + nx, mid[1] + ny), tip, (mid[0] - nx, mid[1] - ny)]
            f = _canvas()
            pygame.draw.polygon(f, (*CEL_LIGHT, 150 - i * 25), feather)
            pygame.draw.polygon(f, (*CEL_PINK, 200), feather, 2)
            s.blit(f, (0, 0))
    robe = [(cx - 18, cy - 38), (cx + 18, cy - 38), (cx + 42, cy + 92), (cx, cy + 112), (cx - 42, cy + 92)]
    _poly(s, (255, 236, 250), robe, CEL_PINK, 2)
    for k in range(3):
        pygame.draw.line(s, (255, 170, 225), (cx - 8 + k * 8, cy - 30), (cx - 24 + k * 24, cy + 96), 2)
    if trail is not None:  # the arc of a swing
        a0, a1, which = trail
        for arm_side in ((-1, 1) if which == "both" else ((-1,) if which == "l" else (1,))):
            sh = (cx + arm_side * 16, cy - 34)
            g = _canvas()
            steps = 14
            m0, m1 = (180 - a0, 180 - a1) if (which == "both" and arm_side < 0) else (a0, a1)  # mirrored arm
            for i in range(steps):
                a = math.radians(m0 + (m1 - m0) * i / steps)
                b = math.radians(m0 + (m1 - m0) * (i + 1) / steps)
                al = int(20 + 110 * i / steps)
                r = 104  # stays inside the frame
                pygame.draw.polygon(g, (*CEL_PINK, al), [sh, (sh[0] + math.cos(a) * r, sh[1] + math.sin(a) * r),
                                                        (sh[0] + math.cos(b) * r, sh[1] + math.sin(b) * r)])
            s.blit(g, (0, 0))
    for side, deg in ((-1, arm_l), (1, arm_r)):  # arms (and blades)
        sh = (cx + side * 16, cy - 34)
        a = math.radians(deg)
        hand = (sh[0] + math.cos(a) * 48, sh[1] + math.sin(a) * 48)
        pygame.draw.line(s, (255, 236, 250), sh, hand, 9)
        pygame.draw.line(s, CEL_PINK, sh, hand, 2)
        pygame.draw.circle(s, WHITE, (int(hand[0]), int(hand[1])), 7)
        if blades > 0 and (blade_arms == "both" or (blade_arms == "l") == (side < 0)):
            _blade(s, hand, a, 100 * blades)
    head = (cx, cy - 60)
    pygame.draw.circle(s, WHITE, head, 19)
    pygame.draw.circle(s, CEL_PINK, head, 19, 2)
    for dx in (-7, 7):  # eyes: closed lines, opening to pink slits
        h = max(1, int(7 * eyes))
        if eyes < 0.15:
            pygame.draw.line(s, CEL_PINK, (head[0] + dx - 4, head[1]), (head[0] + dx + 4, head[1]), 2)
        else:
            pygame.draw.ellipse(s, CEL_PINK, (head[0] + dx - 4, head[1] - h // 2, 8, h))
    hr = pygame.Rect(0, 0, 64, 16)  # halo
    hr.center = (cx, cy - 90)
    pygame.draw.ellipse(s, CEL_PINK, hr, 3)
    for i in range(6):
        a = t + i * TAU / 6
        pygame.draw.circle(s, WHITE, (int(hr.centerx + math.cos(a) * 32), int(hr.centery + math.sin(a) * 8)), 3)
    if flash > 0:  # brightens the figure only (the transparent background stays transparent)
        v = int(200 * flash)
        s.fill((v, v, v), special_flags=pygame.BLEND_RGB_ADD)
    if alpha < 255:
        s.set_alpha(alpha)
        out = _canvas()
        out.blit(s, (0, 0))
        return out
    return s


def _cocoon(t, crack=0.0, burst=0.0):
    s = _canvas()
    cx, cy = 128, 132 + 4 * math.sin(t)
    _glow(s, (cx, cy), 120, CEL_PINK, 60 + int(80 * crack))
    rect = pygame.Rect(0, 0, 124, 180)
    rect.center = (cx, cy)
    pygame.draw.ellipse(s, (255, 226, 248), rect)
    for i in range(7):  # ribbons wrapped round it, turning
        a = t * 0.6 + i * TAU / 7
        y = cy - 80 + ((i * 26 + t * 18) % 160)
        w = 62 * math.sqrt(max(0.0, 1 - ((y - cy) / 90) ** 2))
        pygame.draw.arc(s, CEL_PINK, (cx - w, y - 10, w * 2, 20), math.pi * (0.1 + 0.1 * math.sin(a)),
                        math.pi * 0.95, 3)
    pygame.draw.ellipse(s, CEL_PINK, rect, 3)
    if crack > 0:  # cracks of light spreading from the middle
        rng = random.Random(3)
        for i in range(7):
            a = i * TAU / 7 + rng.uniform(-0.2, 0.2)
            x, y = cx, cy
            pts = [(x, y)]
            for k in range(4):
                r = 22 * (k + 1) * crack
                pts.append((cx + math.cos(a + rng.uniform(-0.3, 0.3)) * r, cy + math.sin(a) * r * 1.3))
            pygame.draw.lines(s, WHITE, False, pts, 3)
    if burst > 0:  # it opens: light rays and flying pieces
        for i in range(12):
            a = i * TAU / 12
            r0, r1 = 40 + 60 * burst, 70 + 120 * burst
            pygame.draw.line(s, (*CEL_LIGHT, int(220 * (1 - burst))), (cx + math.cos(a) * r0, cy + math.sin(a) * r0),
                             (cx + math.cos(a) * r1, cy + math.sin(a) * r1), 4)
    return s


def _cel_frame(name, frac):
    t = frac * TAU
    if name == "Idle":
        return _celestial(t, 115 + 6 * math.sin(t), 65 - 6 * math.sin(t), wing=1 + 0.08 * math.sin(t))
    if name == "Cocoon":
        return _cocoon(t)
    if name == "BreakFree":
        if frac < 0.5:
            return _cocoon(t, crack=frac / 0.5)
        k = (frac - 0.5) / 0.5
        s = _cocoon(t, crack=1.0, burst=k)
        s.blit(_celestial(t, 115, 65, wing=0.4 + 0.6 * k, alpha=int(255 * k), eyes=k), (0, 0))
        return s
    if name == "EyesOpening":
        return cel_portrait(B, eyes=frac)
    if name in ("CutterStart", "CutterEnd"):
        k = frac if name == "CutterStart" else 1 - frac
        return _celestial(t, 115 + 125 * k, 65 - 125 * k, blades=k)  # arms rise out to the sides
    if name == "CutterLoop":
        s = _celestial(t, 240, -60, blades=1.0)
        cx, cy = 128, 136
        for i in range(2):  # blades turning round her
            a = t * 2 + i * math.pi
            base = (cx + math.cos(a) * 70, cy + math.sin(a) * 70)
            _blade(s, base, a + math.pi / 2, 70)
        return s
    if name in ("Swing", "SwingFlipped"):
        a = -60 + 210 * min(1.0, frac * 1.3)
        s = _celestial(t, 115, a, blades=1.0, trail=(-60, a, "r"), blade_arms="r")
        return pygame.transform.flip(s, True, False) if name == "SwingFlipped" else s
    if name == "FinalSwing":
        a = -80 + 240 * min(1.0, frac * 1.25)
        return _celestial(t, 180 - a, a, blades=1.0, trail=(-80, a, "both"), flash=max(0.0, (frac - 0.8) / 0.2))
    return _celestial(t)


def cel_frames(name, size):
    n, d = CEL_META.get(name, (25, 0.05))
    return [_scale(_cel_frame(name, i / n), size) for i in range(n)], [d] * n


def cel_portrait(size=B, eyes=1.0):
    """Her face and shoulders, close up."""
    s = _canvas()
    cx, cy = 128, 140
    _glow(s, (cx, cy), 124, CEL_PINK, 70)
    for side in (-1, 1):
        for i in range(2):
            a = math.radians(-160 + i * 30) if side < 0 else math.radians(-20 - i * 30)
            root = (cx + side * 30, cy + 40)
            tip = (root[0] + math.cos(a) * 120, root[1] + math.sin(a) * 120)
            f = _canvas()
            pygame.draw.line(f, (*CEL_LIGHT, 170), root, tip, 22)
            s.blit(f, (0, 0))
    _poly(s, (255, 236, 250), [(cx - 70, 256), (cx - 46, cy + 40), (cx + 46, cy + 40), (cx + 70, 256)], CEL_PINK, 3)
    pygame.draw.circle(s, WHITE, (cx, cy - 10), 62)
    pygame.draw.circle(s, CEL_PINK, (cx, cy - 10), 62, 3)
    for dx in (-22, 22):
        h = max(2, int(20 * eyes))
        pygame.draw.ellipse(s, CEL_PINK, (cx + dx - 11, cy - 16 - h // 2, 22, h))
        if eyes > 0.6:
            pygame.draw.ellipse(s, WHITE, (cx + dx - 3, cy - 18 - h // 4, 6, max(2, h // 2)))
    hr = pygame.Rect(0, 0, 150, 34)
    hr.center = (cx, cy - 90)
    pygame.draw.ellipse(s, CEL_PINK, hr, 5)
    return _scale(s, size)


def cel_image(name, size=None):
    """Her still images: Portrait, Skybox (the arena's sky) and Star."""
    if name == "Skybox":
        w, h = size or (1280, 720)
        s = pygame.Surface((w, h))
        for y in range(h):  # deep violet, lighter toward the middle
            k = 1 - abs(y - h / 2) / (h / 2)
            s.fill((int(12 + 22 * k), int(4 + 8 * k), int(26 + 34 * k)), (0, y, w, 1))
        rng = random.Random(11)
        for _ in range(9):  # nebula clouds
            c = (rng.randint(0, w), rng.randint(0, h))
            _glow(s, c, rng.randint(120, 300), rng.choice([CEL_PINK, VOID_VIOLET, (90, 140, 255)]), 50, 8)
        for _ in range(260):
            pygame.draw.circle(s, (255, 240, 255), (rng.randint(0, w), rng.randint(0, h)), rng.choice((1, 1, 1, 2)))
        return s
    if name == "Star":
        sz = size[0] if size else 64
        s = _canvas(64, 64)
        _glow(s, (32, 32), 30, CEL_PINK, 90)
        pts = []
        for i in range(8):
            a = -math.pi / 2 + i * TAU / 8
            r = 30 if i % 2 == 0 else 7
            pts.append((32 + math.cos(a) * r, 32 + math.sin(a) * r))
        _poly(s, WHITE, pts, CEL_LIGHT, 1)
        return _scale(s, sz)
    if name == "Portrait":
        return cel_portrait(size[0] if size else B)
    if name in CEL_META:
        return _scale(_cel_frame(name, 0.0), size[0] if size else B)
    return cel_portrait(size[0] if size else B)


def static(key):
    """Assets.raw() for a missing "Void/..." or "Celestial/..." sprite."""
    folder, _, name = key.partition("/")
    if folder == "Celestial":
        return cel_image(name)
    if folder == "Void":
        return void_image(name, B)
    return None


# ================================================================================== sounds
def sound_layers(name):
    """A synthesized stand-in for one of the left-out sounds, from the words in its name: (layers, duration)."""
    n = name.lower().split("/")[-1]
    rng = random.Random(sum(map(ord, n)))
    p = rng.uniform(0.85, 1.2)  # every sound a little different
    if "talk" in n or "chirp" in n or "dialogue" in n:
        return [dict(wave="tri", f0=600 * p, f1=900 * p, vol=0.12, d=9),
                dict(wave="sine", f0=1200 * p, f1=1000 * p, vol=0.05, d=12, delay=0.05)], 0.25
    if "scream" in n or "roar" in n:
        return [dict(wave="saw", f0=520 * p, f1=180 * p, vol=0.14, d=1.6, vib=0.2, lp=0.4),
                dict(wave="noise", vol=0.12, d=1.8, lp=0.5)], 1.0
    if "alarm" in n or "ticking" in n or "indicator" in n or "warning" in n:
        return [dict(wave="square", f0=880 * p, f1=880 * p, vol=0.07, d=10),
                dict(wave="square", f0=660 * p, f1=660 * p, vol=0.07, d=10, delay=0.12)], 0.35
    if "charge" in n or "prep" in n or "summons" in n or "spawn" in n or "aim" in n:
        return [dict(wave="sine", f0=260 * p, f1=980 * p, vol=0.14, d=1.4, vib=0.05),
                dict(wave="tri", f0=520 * p, f1=1960 * p, vol=0.05, d=1.6)], 0.8
    if "beam" in n or "lazer" in n or "firing" in n or "radius" in n:
        return [dict(wave="saw", f0=110 * p, f1=100 * p, vol=0.12, d=1.2, lp=0.25, vib=0.1),
                dict(wave="sine", f0=440 * p, f1=430 * p, vol=0.06, d=1.4)], 0.9
    if any(w in n for w in ("impact", "explo", "boom", "crack", "collide", "final", "kill", "fail", "falling")):
        return [dict(wave="sine", f0=140 * p, f1=40, vol=0.3, d=4),
                dict(wave="noise", vol=0.22, d=5, lp=0.35)], 0.7
    if any(w in n for w in ("fire", "shoot", "slash", "swing", "crumble", "bitter")):
        return [dict(wave="noise", vol=0.18, d=12, lp=0.6),
                dict(wave="saw", f0=900 * p, f1=300 * p, vol=0.07, d=10)], 0.35
    if any(w in n for w in ("tp", "portal", "leave", "fakeout", "success", "foley")):
        return [dict(wave="sine", f0=220 * p, f1=1300 * p, vol=0.12, d=3, vib=0.04)], 0.6
    if "move" in n:
        return [dict(wave="noise", vol=0.08, d=6, lp=0.15)], 0.4
    return [dict(wave="tri", f0=440 * p, f1=440 * p, vol=0.1, d=10)], 0.3


# the left-out songs: a composed track plays instead
MUSIC_STANDIN = {"final": "final_gen", "celestial": "celestial_gen", "celestial_intro": "void"}


# every fixed sound name the game plays from the Void / Celestial folders (preloaded on the Void floor)
SOUND_NAMES = ('cel/Celestial_Beacon_Fakeout', 'cel/Celestial_Kill_Sound', 'cel/Celestial_TP', 'cel/Celestial_Talk_1', 'cel/Celestial_Talk_2', 'cel/Celestial_Talk_3', 'cel/Celestial_Talk_4', 'cel/Celestial_Talk_5', 'cel/Celestial_Talk_7', 'cel/Celestial_Talk_8', 'cel/Dialogue_End', 'cel/Dialogue_Start', 'void/Baby_Alarm', 'void/Baby_Scream', 'void/Guardian_Indicator', 'void/ICBM_Indicator', 'void/ICBM_falling_and_exploding', 'void/Operator_Fail', 'void/Operator_Spawn', 'void/Operator_Success', 'void/Operator_Ticking', 'void/Patch5_Guardian_Move', 'void/Patch5_Guardian_Move_2', 'void/Patch5_Guardian_Shoot', 'void/Patch5_VoidboundGuardianMove1', 'void/Patch5_VoidboundGuardianMove2', 'void/Patch5_VoidboundGuardian_Firing1', 'void/Patch5_VoidboundGuardian_Firing2', 'void/Patch5_VoidboundGuardian_Projectile_Impact', 'void/Patch5_VoidboundGuardian_Warning', 'void/ScrapmawLazerCharging', 'void/ScrapmawLazerFire', 'void/Scrapmaw_Leave', 'void/Scrapmaw_Portal', 'void/Scrapmaw_Spawn', 'void/Shadow_Baby_Alarm', 'void/Shadow_Baby_Scream', 'void/VoidboundGuardian_Beam1', 'void/Voidbound_ICBM_Explosion', 'void/Voidbound_ICBM_Indicator', 'void/Voidbound_ICBM_IndicatorFinal')
