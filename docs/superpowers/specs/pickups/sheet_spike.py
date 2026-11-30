"""Throwaway spike: new pickup looks next to enemy bullets (not game code).
Run: python docs/superpowers/specs/pickups/sheet_spike.py <out.png>"""
import math
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))
import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((10, 10))
from pygame import Vector2 as V  # noqa: E402
from game import entities as E  # noqa: E402
from game.assets import Assets  # noqa: E402

OUT = sys.argv[1]
assets = Assets()
GOLD = (255, 205, 60)
FLOOR = (52, 46, 70)


def floor_ring(s, x, y, col, t, w=26):
    """B: a flat pulsing ring on the floor under the pickup - enemy bullets never have one."""
    k = 0.5 + 0.5 * math.sin(t * 4)
    r = pygame.Rect(0, 0, int(w + 6 * k), int((w + 6 * k) * 0.42))
    r.center = (x, y + 14)
    pygame.draw.ellipse(s, tuple(int(c * 0.45) for c in col), r)
    pygame.draw.ellipse(s, col, r, 2)


def sparkle(s, x, y, t, col=(255, 255, 255)):
    k = 0.5 + 0.5 * math.sin(t * 7)
    if k < 0.3:
        return
    L = int(3 + 4 * k)
    pygame.draw.line(s, col, (x - L, y), (x + L, y), 2)
    pygame.draw.line(s, col, (x, y - L), (x, y + L), 2)


def coin(s, x, y, t, big=False):
    """A coin that spins (seen edge-on part of the time), with a stamped centre - never a plain dot."""
    r = 10 if big else 8
    w = max(3, int(abs(math.cos(t * 3)) * r))
    for dx, dy in ([(-6, 4), (6, 4), (0, -2)] if big else [(0, 0)]):
        rr = pygame.Rect(0, 0, w * 2, r * 2)
        rr.center = (x + dx, y + dy)
        pygame.draw.ellipse(s, (120, 80, 0), rr.inflate(4, 4))
        pygame.draw.ellipse(s, GOLD, rr)
        if w > 5:
            inner = rr.inflate(-w * 0.9, -r * 0.9)
            pygame.draw.ellipse(s, (210, 150, 20), inner, 2)
        pygame.draw.line(s, (255, 250, 220), (rr.left + w * 0.5, rr.top + 3), (rr.left + w * 0.5, rr.bottom - 5), 2)


def heart(s, x, y, col=(255, 90, 140)):
    pygame.draw.circle(s, (90, 20, 40), (x - 5, y - 3), 7)
    pygame.draw.circle(s, (90, 20, 40), (x + 5, y - 3), 7)
    pygame.draw.polygon(s, (90, 20, 40), [(x - 12, y - 1), (x + 12, y - 1), (x, y + 12)])
    pygame.draw.circle(s, col, (x - 5, y - 3), 5)
    pygame.draw.circle(s, col, (x + 5, y - 3), 5)
    pygame.draw.polygon(s, col, [(x - 10, y - 1), (x + 10, y - 1), (x, y + 10)])
    pygame.draw.circle(s, (255, 220, 230), (x - 6, y - 5), 2)


def shield(s, x, y):
    pts = [(x - 10, y - 10), (x + 10, y - 10), (x + 10, y + 1), (x, y + 12), (x - 10, y + 1)]
    pygame.draw.polygon(s, (20, 40, 90), [(px + (1 if px > x else -1), py) for px, py in pts])
    pygame.draw.polygon(s, (90, 160, 255), pts)
    pygame.draw.polygon(s, (220, 240, 255), pts, 2)
    pygame.draw.line(s, (255, 255, 255), (x, y - 6), (x, y + 6), 2)


def key(s, x, y):
    pygame.draw.circle(s, (120, 80, 0), (x - 7, y), 8)
    pygame.draw.circle(s, GOLD, (x - 7, y), 6)
    pygame.draw.circle(s, FLOOR, (x - 7, y), 2)
    pygame.draw.rect(s, GOLD, (x - 2, y - 2, 16, 4))
    pygame.draw.rect(s, GOLD, (x + 9, y, 3, 6))
    pygame.draw.rect(s, GOLD, (x + 4, y, 3, 5))


NEW = [("coin x1", lambda s, x, y, t: coin(s, x, y, t), GOLD),
       ("coin x5", lambda s, x, y, t: coin(s, x, y, t, True), GOLD),
       ("healing orb", lambda s, x, y, t: heart(s, x, y), (255, 110, 160)),
       ("blank", lambda s, x, y, t: shield(s, x, y), (120, 180, 255)),
       ("key", lambda s, x, y, t: key(s, x, y), GOLD)]

W, H = 1280, 900
sheet = pygame.Surface((W, H))
sheet.fill((22, 18, 30))
title = pygame.font.SysFont("segoeui", 24, bold=True)
font = pygame.font.SysFont("segoeui", 15, bold=True)
small = pygame.font.SysFont("segoeui", 12)
sheet.blit(title.render("Pickups vs enemy bullets (2x zoom)", True, (255, 220, 120)), (24, 12))


def row(y, label, items, note=""):
    sheet.blit(font.render(label, True, (235, 230, 245)), (24, y))
    if note:
        sheet.blit(small.render(note, True, (170, 160, 190)), (24, y + 20))
    cell = pygame.Surface((600, 70))
    cell.fill(FLOOR)
    for i, (name, fn, col) in enumerate(items):
        fn(cell, 50 + i * 110, 30, 0.6 + i * 0.7, col)
    sheet.blit(pygame.transform.scale2x(cell), (24, y + 40))
    for i, (name, _f, _c) in enumerate(items):
        sheet.blit(small.render(name, True, (210, 200, 230)), (24 + (50 + i * 110) * 2 - 30, y + 186))


def enemy_bullet(color, size, contrast=False, kind=None):
    def draw(s, x, y, t, col):
        b = E.Bullet(V(x, y), V(1, 0), 1, "enemy", color, size=size, kind=kind)
        old = E.CONTRAST
        E.CONTRAST = contrast
        b.draw(s, (0, 0))
        E.CONTRAST = old
    return draw


def old_pickup(kind, value=1):
    def draw(s, x, y, t, col):
        p = E.Pickup(V(x, y), kind, value)
        p.t = 0.0
        p.draw(s, (0, 0), assets)
    return draw


row(50, "Enemy bullets (as they are now)", [
    ("orange", enemy_bullet((255, 170, 60), 7), 0), ("yellow", enemy_bullet((255, 220, 90), 9), 0),
    ("coin shot", enemy_bullet((255, 210, 40), 8, kind="coin"), 0), ("pink", enemy_bullet((255, 120, 200), 8), 0),
    ("high contrast", enemy_bullet((255, 200, 60), 8, True), 0)])
row(266, "Pickups today", [
    ("coin x1", old_pickup("coin", 1), 0), ("coin x5", old_pickup("coin", 5), 0), ("healing orb", old_pickup("orb"), 0),
    ("blank", old_pickup("blank"), 0), ("key", old_pickup("key"), 0)],
    "A coin today is a yellow dot with a dark rim and a white shine - the same recipe as an enemy bullet.")
row(482, "New A - new shapes (spinning coin / coin pile, heart, shield, gold key)",
    [(n, (lambda f: lambda s, x, y, t, c: f(s, x, y, t))(f), c) for n, f, c in NEW])
row(698, "New B - new shapes + a pulsing ring on the floor and a twinkle (enemy bullets never have these)",
    [(n, (lambda f, col: lambda s, x, y, t, c: (floor_ring(s, x, y, col, t), f(s, x, y - 4, t),
                                              sparkle(s, x + 10, y - 14, t)))(f, c), c) for n, f, c in NEW])
sheet.blit(small.render("Hearts (cinnamon rolls), essence and XP books keep their pictures; in B they also get the floor ring.",
                        True, (170, 160, 190)), (24, H - 24))
pygame.image.save(sheet, OUT)
print("saved", OUT)
