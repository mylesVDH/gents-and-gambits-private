"""Throwaway spike: proposed new Cyclops Blade designs and swing looks for Maikel Cyclaas (not game code).
Run: python docs/superpowers/specs/maikel-blade/sheet_spike.py <out.png>"""
import math
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame  # noqa: E402

pygame.init()
OUT = sys.argv[1]
PINK = (255, 120, 220)
HOT = (255, 200, 245)
WHITE = (255, 250, 255)
DARK = (40, 24, 44)
STEEL = (200, 205, 220)
STEEL_D = (120, 124, 140)
GOLD = (240, 200, 90)


def rot(pts, ang, x, y):
    c, s = math.cos(ang), math.sin(ang)
    return [(x + px * c - py * s, y + px * s + py * c) for px, py in pts]


def poly(surf, col, pts, ang, x, y, edge=DARK, w=0):
    p = rot(pts, ang, x, y)
    if edge:
        pygame.draw.polygon(surf, edge, p, 3)
    pygame.draw.polygon(surf, col, p, w)


def eye(surf, x, y, r, look=0.0):
    pygame.draw.circle(surf, DARK, (int(x), int(y)), r + 2)
    pygame.draw.circle(surf, WHITE, (int(x), int(y)), r)
    px, py = x + math.cos(look) * r * 0.3, y + math.sin(look) * r * 0.3
    pygame.draw.circle(surf, (230, 60, 160), (int(px), int(py)), max(2, int(r * 0.55)))
    pygame.draw.circle(surf, (20, 10, 20), (int(px), int(py)), max(1, int(r * 0.28)))
    pygame.draw.circle(surf, WHITE, (int(px - r * 0.2), int(py - r * 0.2)), max(1, r // 5))


# ------------------------------------------------------------------ blade designs (pointing along angle a)
def cleaver(surf, x, y, a):
    """A: Cyclops Cleaver - a broad pink-edged cleaver, an eye set in the guard."""
    poly(surf, (90, 60, 50), [(-6, -4), (16, -4), (16, 4), (-6, 4)], a, x, y)               # grip
    poly(surf, STEEL_D, [(16, -11), (22, -11), (22, 11), (16, 11)], a, x, y)              # guard
    poly(surf, STEEL, [(22, -9), (62, -13), (70, -4), (66, 9), (22, 7)], a, x, y)          # blade
    poly(surf, PINK, [(24, 5), (66, 9), (70, -4), (66, 1), (24, 2)], a, x, y, edge=None)   # pink edge
    ex, ey = rot([(19, 0)], a, x, y)[0]
    eye(surf, ex, ey, 6, a)


def katana(surf, x, y, a):
    """B: Eye-Katana - a slim curved blade, the eye is the round guard."""
    poly(surf, (60, 30, 70), [(-8, -3), (14, -3), (14, 3), (-8, 3)], a, x, y)
    for i in range(4):
        pygame.draw.line(surf, PINK, *rot([(-6 + i * 5, -3), (-3 + i * 5, 3)], a, x, y), 1)
    blade = [(22, -3)] + [(22 + t * 52, -3 - math.sin(t * 2.4) * 7) for t in [i / 8 for i in range(1, 9)]] + \
        [(76, -10), (72, -6)] + [(22 + t * 50, 2 - math.sin(t * 2.4) * 6) for t in [i / 8 for i in range(8, 0, -1)]]
    poly(surf, STEEL, blade, a, x, y)
    edge = [(22 + t * 50, 2 - math.sin(t * 2.4) * 6) for t in [i / 8 for i in range(0, 9)]]
    pygame.draw.lines(surf, PINK, False, rot(edge, a, x, y), 2)
    ex, ey = rot([(17, 0)], a, x, y)[0]
    eye(surf, ex, ey, 7, a)


def glaive(surf, x, y, a):
    """C: Crescent Glaive - a short pole with a pink crescent head that looks like an eyelid around the eye."""
    poly(surf, (70, 50, 80), [(-10, -3), (34, -3), (34, 3), (-10, 3)], a, x, y)
    pts_o = [(34 + math.cos(t) * 26, math.sin(t) * 26) for t in [-1.6 + i * 0.2 for i in range(17)]]
    pts_i = [(40 + math.cos(t) * 16, math.sin(t) * 18) for t in [1.6 - i * 0.2 for i in range(17)]]
    poly(surf, PINK, pts_o + pts_i, a, x, y)
    pygame.draw.lines(surf, HOT, False, rot(pts_o[3:14], a, x, y), 2)
    ex, ey = rot([(42, 0)], a, x, y)[0]
    eye(surf, ex, ey, 7, a)


BLADES = [("A  Cyclops Cleaver", cleaver), ("B  Eye-Katana", katana), ("C  Crescent Glaive", glaive)]


# ------------------------------------------------------------------ swing looks (aim a, progress p 0..1, reach r)
def crescent(surf, x, y, a, half, r, p, thick=0.36, col=PINK, core=WHITE, alpha=1.0):
    """A tapered crescent: thin at the ends, fat in the middle, drawn up to progress p."""
    n = 22
    a0 = a - half
    span = 2 * half * p
    outer, inner = [], []
    for i in range(n + 1):
        t = i / n
        ang = a0 + span * t
        w = math.sin(math.pi * t) * thick * r
        outer.append((x + math.cos(ang) * r, y + math.sin(ang) * r))
        inner.append((x + math.cos(ang) * (r - w), y + math.sin(ang) * (r - w)))
    layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    pygame.draw.polygon(layer, col + (int(170 * alpha),), outer + inner[::-1])
    pygame.draw.lines(layer, core + (int(255 * alpha),), False, outer, 3)
    surf.blit(layer, (0, 0))


def swing_trail(surf, x, y, a, half, r, p, blade):
    """1: The blade itself sweeps through the arc, leaving 4 fading afterimages and a tapered crescent."""
    crescent(surf, x, y, a, half, r, p, thick=0.30, alpha=0.75)
    for k in range(4, 0, -1):
        q = max(0.0, p - k * 0.09)
        ang = a - half + 2 * half * q
        ghost = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        blade(ghost, x, y, ang)
        ghost.set_alpha(int(60 / k))
        surf.blit(ghost, (0, 0))
    blade(surf, x, y, a - half + 2 * half * p)


def swing_wave(surf, x, y, a, half, r, p, blade):
    """2: A thick bright crescent wave flies out a little past the reach and fades, with speed lines."""
    grow = 0.85 + 0.25 * p
    crescent(surf, x, y, a, half, r * grow, 1.0, thick=0.42, alpha=1.0 - 0.7 * p)
    for i in range(5):
        ang = a - half * 0.8 + half * 1.6 * i / 4
        r0, r1 = r * (0.5 + 0.2 * p), r * (0.75 + 0.3 * p)
        pygame.draw.line(surf, HOT, (x + math.cos(ang) * r0, y + math.sin(ang) * r0),
                         (x + math.cos(ang) * r1, y + math.sin(ang) * r1), 2)
    blade(surf, x, y, a + half)


def swing_eye(surf, x, y, a, half, r, p, blade):
    """3: Crescent slash + the big eye opens at the tip of the arc for a moment, sparks on the edge."""
    crescent(surf, x, y, a, half, r, min(1.0, p * 1.4), thick=0.34)
    ang = a - half + 2 * half * min(1.0, p * 1.4)
    blade(surf, x, y, ang)
    if p > 0.5:
        k = (p - 0.5) / 0.5
        ex, ey = x + math.cos(a) * r * 1.05, y + math.sin(a) * r * 1.05
        lid = max(1, int(9 * math.sin(math.pi * k)))
        pygame.draw.ellipse(surf, PINK, (ex - 14, ey - lid - 2, 28, 2 * lid + 4))
        if lid > 3:
            eye(surf, ex, ey, min(lid, 7), a)
    for i in range(6):
        t = (i * 37 % 11) / 11
        sa = a - half + 2 * half * t
        sr = r * (1.0 + 0.15 * ((i * 13) % 5) / 5)
        pygame.draw.circle(surf, HOT, (int(x + math.cos(sa) * sr), int(y + math.sin(sa) * sr)), 2)


SWINGS = [("1  Blade sweep + afterimages", swing_trail), ("2  Crescent wave", swing_wave),
          ("3  Crescent + eye flash", swing_eye)]

# ------------------------------------------------------------------ sheet
W, H = 1280, 1120
sheet = pygame.Surface((W, H))
sheet.fill((22, 18, 30))
title = pygame.font.SysFont("segoeui", 24, bold=True)
font = pygame.font.SysFont("segoeui", 15, bold=True)
small = pygame.font.SysFont("segoeui", 12)
sheet.blit(title.render("Maikel's Cyclops Blade: new designs and swing looks (2x zoom)", True, (255, 220, 120)), (24, 12))
sheet.blit(font.render("Blade designs (in Maikel's hand)", True, (235, 230, 245)), (24, 52))
for i, (name, fn) in enumerate(BLADES):
    cell = pygame.Surface((200, 100))
    cell.fill((32, 27, 44))
    pygame.draw.circle(cell, (90, 80, 120), (50, 58), 14)
    fn(cell, 58, 54, -0.35)
    cx = 24 + i * 410
    sheet.blit(pygame.transform.scale2x(cell), (cx, 76))
    sheet.blit(font.render(name, True, (255, 200, 245)), (cx + 4, 282))


def half_blade(fn):
    def draw(s, x, y, a):
        big = pygame.Surface((200, 200), pygame.SRCALPHA)
        fn(big, 100, 100, a)
        s.blit(pygame.transform.smoothscale(big, (100, 100)), (x - 50, y - 50))
    return draw


sheet.blit(font.render("Swing looks - 3 moments of one swing (same 110 degree arc and reach), shown with blade B",
                       True, (235, 230, 245)), (24, 316))
for j, (name, fn) in enumerate(SWINGS):
    y0 = 342 + j * 256
    sheet.blit(font.render(name, True, (255, 200, 245)), (24, y0))
    for f in range(3):
        cell = pygame.Surface((200, 112))
        cell.fill((32, 27, 44))
        pr = (0.35, 0.7, 1.0)[f]
        pygame.draw.circle(cell, (90, 80, 120), (40, 56), 9)
        fn(cell, 40, 56, 0.0, math.radians(55), 52, pr, half_blade(katana))
        sheet.blit(pygame.transform.scale2x(cell), (24 + f * 410, y0 + 22))

sheet.blit(small.render("Today: a short pink line in the hand and a flat pink crescent. Every option keeps the same hit arc "
                        "and reach; only the look changes.", True, (170, 160, 190)), (24, H - 24))
pygame.image.save(sheet, OUT)
print("saved", OUT)
