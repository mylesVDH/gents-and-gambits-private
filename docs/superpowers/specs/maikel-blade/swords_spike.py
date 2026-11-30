"""Throwaway spike: six sword designs for Maikel's Cyclops Blade, drawn at game size and shown at 3x (not game code).
Run: python docs/superpowers/specs/maikel-blade/swords_spike.py <out.png>"""
import math
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame  # noqa: E402

pygame.init()
OUT = sys.argv[1]
PINK, PINK_D, PINK_L = (255, 120, 220), (170, 50, 140), (255, 200, 245)
STEEL, STEEL_D, STEEL_L = (190, 196, 214), (110, 114, 134), (240, 244, 255)
DARK = (28, 18, 32)
GOLD, GOLD_D = (240, 200, 90), (150, 110, 30)
LEATHER, LEATHER_D = (110, 64, 50), (64, 34, 28)


def P(pts, x, y, a):
    c, s = math.cos(a), math.sin(a)
    return [(x + px * c - py * s, y + px * s + py * c) for px, py in pts]


def poly(s, col, pts, x, y, a, outline=True):
    p = P(pts, x, y, a)
    if outline:
        pygame.draw.polygon(s, DARK, p, 0)
        pygame.draw.polygon(s, DARK, p, 3)
    pygame.draw.polygon(s, col, p)


def line(s, col, a_pts, x, y, a, w=1):
    pygame.draw.lines(s, col, False, P(a_pts, x, y, a), w)


def eye(s, x, y, r, look=0.0, lid=PINK):
    pygame.draw.circle(s, DARK, (round(x), round(y)), r + 2)
    pygame.draw.circle(s, lid, (round(x), round(y)), r + 1)
    pygame.draw.circle(s, (250, 250, 255), (round(x), round(y)), r)
    px, py = x + math.cos(look) * r * 0.3, y + math.sin(look) * r * 0.3
    pygame.draw.circle(s, (220, 40, 150), (round(px), round(py)), max(2, round(r * 0.55)))
    pygame.draw.circle(s, DARK, (round(px), round(py)), max(1, round(r * 0.28)))
    pygame.draw.circle(s, (255, 255, 255), (round(px - r * 0.25), round(py - r * 0.25)), max(1, r // 4))


def grip(s, x, y, a, L=18, col=LEATHER, wrap=PINK_D):
    poly(s, col, [(-L, -3), (0, -3), (0, 3), (-L, 3)], x, y, a)
    for i in range(3, L, 5):
        line(s, wrap, [(-i, -3), (-i + 3, 3)], x, y, a, 2)


def cleaver(s, x, y, a):
    grip(s, x, y, a)
    poly(s, STEEL_D, [(0, -12), (6, -12), (6, 12), (0, 12)], x, y, a)
    poly(s, STEEL, [(6, -10), (52, -15), (60, -6), (56, 10), (6, 8)], x, y, a)
    poly(s, PINK, [(8, 5), (56, 10), (60, -6), (57, 2), (8, 2)], x, y, a, False)
    line(s, STEEL_L, [(10, -7), (50, -11)], x, y, a, 2)
    ex, ey = P([(3, 0)], x, y, a)[0]
    eye(s, ex, ey, 6, a)


def katana(s, x, y, a):
    grip(s, x, y, a, 20, (60, 30, 70), PINK)
    curve = [(8 + t * 54, -math.sin(t * 2.2) * 8) for t in [i / 10 for i in range(11)]]
    top = [(px, py - 3) for px, py in curve]
    bot = [(px, py + 3) for px, py in curve[::-1]]
    poly(s, STEEL, top + [(66, -14)] + bot, x, y, a)
    line(s, PINK, [(px, py + 2) for px, py in curve], x, y, a, 2)
    line(s, STEEL_L, [(px, py - 2) for px, py in curve[1:8]], x, y, a, 1)
    ex, ey = P([(3, 0)], x, y, a)[0]
    eye(s, ex, ey, 7, a)


def glaive(s, x, y, a):
    poly(s, (70, 50, 80), [(-22, -3), (30, -3), (30, 3), (-22, 3)], x, y, a)
    outer = [(30 + math.cos(t) * 24, math.sin(t) * 24) for t in [-1.7 + i * 0.2125 for i in range(17)]]
    inner = [(36 + math.cos(t) * 14, math.sin(t) * 17) for t in [1.7 - i * 0.2125 for i in range(17)]]
    poly(s, PINK, outer + inner, x, y, a)
    line(s, PINK_L, outer[3:14], x, y, a, 2)
    ex, ey = P([(38, 0)], x, y, a)[0]
    eye(s, ex, ey, 7, a)


def rapier(s, x, y, a):
    """D: Iris Rapier - a needle blade, a swept gold guard, the eye as the pommel."""
    grip(s, x, y, a, 14, (50, 40, 60), GOLD_D)
    pygame.draw.arc(s, GOLD, pygame.Rect(*P([(-4, -10)], x, y, a)[0], 18, 20), 0, 3.14, 3)
    poly(s, GOLD, [(0, -6), (4, -6), (4, 6), (0, 6)], x, y, a)
    poly(s, STEEL, [(4, -2), (70, -1), (74, 0), (70, 1), (4, 2)], x, y, a)
    line(s, PINK, [(6, 0), (70, 0)], x, y, a, 1)
    ex, ey = P([(-18, 0)], x, y, a)[0]
    eye(s, ex, ey, 6, a)


def greatsword(s, x, y, a):
    """E: Lash Greatsword - a wide blade with eyelash-like teeth on its back, a big eye at the cross-guard."""
    grip(s, x, y, a, 22, LEATHER, PINK)
    poly(s, STEEL_D, [(0, -16), (8, -16), (8, 16), (0, 16)], x, y, a)
    blade = [(8, -9), (66, -9), (78, 0), (66, 9), (8, 9)]
    poly(s, STEEL, blade, x, y, a)
    for i in range(5):
        bx = 16 + i * 11
        poly(s, PINK, [(bx, -9), (bx + 4, -16), (bx + 7, -9)], x, y, a)
    line(s, PINK_D, [(10, 0), (70, 0)], x, y, a, 2)
    line(s, STEEL_L, [(10, 5), (66, 5)], x, y, a, 1)
    ex, ey = P([(4, 0)], x, y, a)[0]
    eye(s, ex, ey, 9, a)


def twin(s, x, y, a):
    """F: Tear Blades - two short curved daggers (one in each hand), each with a small eye; swings alternate."""
    for side in (-1, 1):
        oy = side * 7
        poly(s, (60, 30, 70), [(-10, oy - 2), (0, oy - 2), (0, oy + 2), (-10, oy + 2)], x, y, a)
        bl = [(0, oy - 3), (22, oy - 4 - side * 2), (34, oy + side * 4), (20, oy + 3), (0, oy + 3)]
        poly(s, PINK if side < 0 else STEEL, bl, x, y, a)
        ex, ey = P([(-2, oy)], x, y, a)[0]
        eye(s, ex, ey, 4, a)


SWORDS = [("A  Cyclops Cleaver", "broad, heavy, pink edge; eye in the guard", cleaver),
          ("B  Eye-Katana", "slim and curved; the eye is the round guard", katana),
          ("C  Crescent Glaive", "short pole, pink crescent head around the eye", glaive),
          ("D  Iris Rapier", "needle blade, gold swept guard, eye pommel", rapier),
          ("E  Lash Greatsword", "wide blade, eyelash teeth on its back, big eye", greatsword),
          ("F  Tear Blades", "two curved daggers, one per hand, swings alternate", twin)]

W, H = 1280, 860
sheet = pygame.Surface((W, H))
sheet.fill((22, 18, 30))
title = pygame.font.SysFont("segoeui", 24, bold=True)
font = pygame.font.SysFont("segoeui", 16, bold=True)
small = pygame.font.SysFont("segoeui", 13)
sheet.blit(title.render("Maikel's sword - six designs (game size, shown 3x)", True, (255, 220, 120)), (24, 12))
for i, (name, note, fn) in enumerate(SWORDS):
    col, rowi = i % 3, i // 3
    cell = pygame.Surface((130, 110))
    cell.fill((34, 28, 46))
    pygame.draw.ellipse(cell, (24, 20, 32), (20, 70, 40, 12))       # Maikel's shadow / position
    pygame.draw.circle(cell, (90, 80, 120), (40, 62), 13)
    fn(cell, 46, 58, -0.45)
    big = pygame.transform.scale_by(cell, 3)
    x0, y0 = 24 + col * 412, 56 + rowi * 400
    sheet.blit(big, (x0, y0))
    sheet.blit(font.render(name, True, (255, 200, 245)), (x0 + 4, y0 + 336))
    sheet.blit(small.render(note, True, (200, 190, 220)), (x0 + 4, y0 + 358))
pygame.image.save(sheet, OUT)
print("saved", OUT)
