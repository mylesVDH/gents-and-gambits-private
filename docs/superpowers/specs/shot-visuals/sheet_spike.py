"""Throwaway spike: a sample sheet of new player-shot looks, one per gun (not game code)."""
import math
import os
import random
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame  # noqa: E402

pygame.init()
OUT = sys.argv[1]
W, H = 1280, 760
surf = pygame.Surface((W, H))
surf.fill((22, 18, 30))
font = pygame.font.SysFont("segoeui", 15, bold=True)
small = pygame.font.SysFont("segoeui", 12)
TAU = math.tau


def rot(pts, ang, x, y):
    c, s = math.cos(ang), math.sin(ang)
    return [(x + px * c - py * s, y + px * s + py * c) for px, py in pts]


def glow(x, y, r, col, a=70):
    g = pygame.Surface((r * 6, r * 6))
    for i in range(4, 0, -1):
        k = a / 255 / i
        pygame.draw.circle(g, tuple(int(c * k) for c in col), (r * 3, r * 3), int(r * (0.8 + i * 0.4)))
    surf.blit(g, (x - r * 3, y - r * 3), special_flags=pygame.BLEND_ADD)


def trail(x, y, ang, length, col, width, fade=True):
    for i in range(8):
        k = i / 8
        px, py = x - math.cos(ang) * length * k, y - math.sin(ang) * length * k
        r = max(1, int(width * (1 - k)))
        c = tuple(int(v * (1 - k * 0.7)) for v in col)
        pygame.draw.circle(surf, c, (int(px), int(py)), r)


def capsule(x, y, ang, L, w, col, tip=None, edge=(30, 20, 20)):
    body = [(-L / 2, -w / 2), (L / 2 - w / 2, -w / 2), (L / 2, 0), (L / 2 - w / 2, w / 2), (-L / 2, w / 2)]
    pygame.draw.polygon(surf, edge, rot([(px * 1.15, py * 1.4) for px, py in body], ang, x, y))
    pygame.draw.polygon(surf, col, rot(body, ang, x, y))
    if tip:
        pygame.draw.polygon(surf, tip, rot([(L / 2 - w, -w / 2), (L / 2, 0), (L / 2 - w, w / 2)], ang, x, y))


def revolver(x, y, a, t):
    trail(x, y, a, 26, (180, 150, 80), 3)
    capsule(x, y, a, 16, 7, (225, 180, 80), tip=(190, 110, 60))


def shotgun(x, y, a, t):
    """Hot buckshot: every pellet a short yellow-white tracer with an orange tail, fanning out in a cone."""
    rnd = random.Random(4)
    ox, oy = x - 40, y
    for k in range(6):
        aa = a + (k - 2.5) * 0.17 + rnd.uniform(-0.03, 0.03)
        d = 46 + rnd.uniform(-8, 8)
        px, py = ox + math.cos(aa) * d, oy + math.sin(aa) * d
        tail = (px - math.cos(aa) * 13, py - math.sin(aa) * 13)
        mid = (px - math.cos(aa) * 6, py - math.sin(aa) * 6)
        pygame.draw.line(surf, (190, 70, 20), tail, (px, py), 2)
        pygame.draw.line(surf, (255, 175, 70), mid, (px, py), 3)
        glow(int(px), int(py), 2, (255, 170, 60), 110)
        pygame.draw.circle(surf, (255, 250, 215), (int(px), int(py)), 2)
    for s_ in range(5):  # a few sparks in the cone
        aa = a + rnd.uniform(-0.4, 0.4)
        d = rnd.uniform(18, 40)
        pygame.draw.circle(surf, (255, 220, 140), (int(ox + math.cos(aa) * d), int(oy + math.sin(aa) * d)), 1)


def smg(x, y, a, t):
    for k in range(3):
        px, py = x - math.cos(a) * k * 22, y - math.sin(a) * k * 22
        pygame.draw.line(surf, (140, 220, 90), rot([(-8, 0)], a, px, py)[0], rot([(6, 0)], a, px, py)[0], 3)
        pygame.draw.circle(surf, (235, 255, 200), (int(px + math.cos(a) * 6), int(py + math.sin(a) * 6)), 2)


def laser(x, y, a, t):
    glow(x, y, 9, (255, 60, 120))
    p1, p2 = rot([(-20, 0)], a, x, y)[0], rot([(14, 0)], a, x, y)[0]
    pygame.draw.line(surf, (255, 60, 120), p1, p2, 7)
    pygame.draw.line(surf, (255, 200, 225), p1, p2, 3)


def bubble(x, y, a, t):
    b = pygame.Surface((40, 40), pygame.SRCALPHA)
    pygame.draw.circle(b, (140, 220, 255, 60), (20, 20), 12)
    pygame.draw.circle(b, (190, 240, 255, 200), (20, 20), 12, 2)
    pygame.draw.arc(b, (255, 255, 255, 230), (11, 11, 14, 14), 1.8, 3.0, 2)
    pygame.draw.circle(b, (255, 255, 255, 240), (25, 15), 2)
    surf.blit(b, (x - 20, y - 20))


def pistol(x, y, a, t):
    trail(x, y, a, 18, (170, 170, 130), 3)
    capsule(x, y, a, 12, 6, (240, 230, 170), tip=(200, 160, 90))


def sniper(x, y, a, t):
    p1, p2 = rot([(-70, 0)], a, x, y)[0], rot([(8, 0)], a, x, y)[0]
    pygame.draw.line(surf, (120, 120, 140), p1, p2, 1)
    pygame.draw.line(surf, (255, 255, 255), rot([(-30, 0)], a, x, y)[0], p2, 3)
    glow(int(p2[0]), int(p2[1]), 5, (255, 255, 255), 90)
    capsule(p2[0], p2[1], a, 14, 5, (230, 230, 240), tip=(150, 150, 170))


def flame(x, y, a, t):
    rnd = random.Random(7)
    for i in range(14):
        k = i / 13
        d = k * 70
        px = x - math.cos(a) * (70 - d) + rnd.uniform(-4, 4) * (1 - k)
        py = y - math.sin(a) * (70 - d) + rnd.uniform(-4, 4) * (1 - k)
        r = int(3 + (1 - k) * 0 + k * 11)
        rr = 14 - r if False else r
        col = (255, int(230 - 150 * k), int(120 - 110 * k))
        if k > 0.85:
            col = (110, 90, 90)
        f = pygame.Surface((rr * 2 + 4, rr * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(f, (*col, int(220 - 120 * k)), (rr + 2, rr + 2), rr)
        surf.blit(f, (px - rr - 2, py - rr - 2))
    glow(x - int(math.cos(a) * 64), y - int(math.sin(a) * 64), 5, (255, 220, 120), 80)


def bee(x, y, a, t):
    pygame.draw.ellipse(surf, (230, 240, 255), pygame.Rect(0, 0, 9, 7).move(x - 9, y - 10))
    pygame.draw.ellipse(surf, (230, 240, 255), pygame.Rect(0, 0, 9, 7).move(x - 2, y - 11))
    body = [(-8, -5), (8, -5), (11, 0), (8, 5), (-8, 5), (-11, 0)]
    pygame.draw.polygon(surf, (40, 30, 10), rot([(px * 1.15, py * 1.25) for px, py in body], a, x, y))
    pygame.draw.polygon(surf, (255, 210, 40), rot(body, a, x, y))
    for sx in (-4, 2):
        pygame.draw.polygon(surf, (40, 30, 10), rot([(sx, -5), (sx + 2.5, -5), (sx + 2.5, 5), (sx, 5)], a, x, y))
    pygame.draw.circle(surf, (40, 30, 10), [int(v) for v in rot([(10, 0)], a, x, y)[0]], 3)


def minigun(x, y, a, t):
    for k in range(4):
        px, py = x - math.cos(a) * k * 16, y - math.sin(a) * k * 16
        pygame.draw.line(surf, (255, 240, 140), rot([(-6, 0)], a, px, py)[0], rot([(4, 0)], a, px, py)[0], 2)


def rocket(x, y, a, t):
    rnd = random.Random(5)
    for i in range(7):
        d = 18 + i * 7
        px, py = x - math.cos(a) * d + rnd.uniform(-2, 2), y - math.sin(a) * d + rnd.uniform(-2, 2)
        c = 150 - i * 12
        pygame.draw.circle(surf, (c, c, c), (int(px), int(py)), 3 + i)
    glow(int(x - math.cos(a) * 14), int(y - math.sin(a) * 14), 6, (255, 140, 40), 120)
    pygame.draw.polygon(surf, (255, 180, 60), rot([(-12, -4), (-22, 0), (-12, 4)], a, x, y))
    capsule(x, y, a, 26, 9, (170, 175, 185), tip=(220, 60, 50))
    pygame.draw.polygon(surf, (220, 60, 50), rot([(-12, -4), (-16, -9), (-6, -4)], a, x, y))
    pygame.draw.polygon(surf, (220, 60, 50), rot([(-12, 4), (-16, 9), (-6, 4)], a, x, y))


def railgun(x, y, a, t):
    p1, p2 = rot([(-80, 0)], a, x, y)[0], rot([(10, 0)], a, x, y)[0]
    glow(x, y, 10, (80, 255, 255), 60)
    pygame.draw.line(surf, (60, 200, 220), p1, p2, 5)
    pygame.draw.line(surf, (220, 255, 255), p1, p2, 2)
    for k in range(6):
        cx, cy = rot([(-70 + k * 14, 0)], a, x, y)[0]
        r = pygame.Rect(0, 0, 6, 16)
        r.center = (cx, cy)
        pygame.draw.ellipse(surf, (120, 255, 255), r, 1)


def crossbow(x, y, a, t):
    p1, p2 = rot([(-22, 0)], a, x, y)[0], rot([(10, 0)], a, x, y)[0]
    pygame.draw.line(surf, (150, 100, 60), p1, p2, 3)
    pygame.draw.polygon(surf, (200, 205, 215), rot([(10, -4), (18, 0), (10, 4)], a, x, y))
    pygame.draw.polygon(surf, (220, 70, 60), rot([(-22, 0), (-28, -6), (-16, 0)], a, x, y))
    pygame.draw.polygon(surf, (220, 70, 60), rot([(-22, 0), (-28, 6), (-16, 0)], a, x, y))


def ricochet(x, y, a, t):
    trail(x, y, a, 20, (150, 150, 230), 3)
    pygame.draw.circle(surf, (60, 60, 90), (x, y), 8)
    pygame.draw.circle(surf, (200, 200, 255), (x, y), 6)
    for k in range(3):
        aa = t * 9 + k * TAU / 3
        pygame.draw.line(surf, (90, 90, 140), (x, y), (x + math.cos(aa) * 6, y + math.sin(aa) * 6), 2)
    for s in range(3):
        sa = a + math.pi + random.Random(s).uniform(-0.6, 0.6)
        pygame.draw.line(surf, (255, 240, 180), (x + math.cos(sa) * 10, y + math.sin(sa) * 10),
                         (x + math.cos(sa) * 15, y + math.sin(sa) * 15), 1)


def triple(x, y, a, t):
    for off in (-12, 0, 12):
        px, py = rot([(0, off)], a, x, y)[0]
        trail(px, py, a, 12, (170, 120, 120), 2)
        capsule(px, py, a, 12, 7, (255, 190, 190), tip=(220, 120, 120))


def star(x, y, a, t, R=13, col=(255, 240, 110)):
    glow(x, y, R, (255, 230, 80), 80)
    pts = []
    for i in range(10):
        rr = R if i % 2 == 0 else R * 0.45
        aa = t * 4 + i * TAU / 10 - math.pi / 2
        pts.append((x + math.cos(aa) * rr, y + math.sin(aa) * rr))
    pygame.draw.polygon(surf, (120, 90, 20), [(px + 1, py + 1) for px, py in pts])
    pygame.draw.polygon(surf, col, pts)
    pygame.draw.circle(surf, (255, 255, 230), (x, y), 3)


def zapper(x, y, a, t):
    glow(x, y, 8, (150, 190, 255), 90)
    rnd = random.Random(11)
    for k in range(4):
        aa = rnd.uniform(0, TAU)
        pts = [(x, y)]
        for j in range(1, 4):
            pts.append((x + math.cos(aa) * j * 6 + rnd.uniform(-3, 3), y + math.sin(aa) * j * 6 + rnd.uniform(-3, 3)))
        pygame.draw.lines(surf, (200, 225, 255), False, pts, 1)
    pygame.draw.circle(surf, (170, 200, 255), (x, y), 6)
    pygame.draw.circle(surf, (255, 255, 255), (x, y), 3)


def golden(x, y, a, t):
    p1, p2 = rot([(-60, 0)], a, x, y)[0], rot([(6, 0)], a, x, y)[0]
    pygame.draw.line(surf, (200, 150, 30), p1, p2, 4)
    pygame.draw.line(surf, (255, 235, 140), rot([(-30, 0)], a, x, y)[0], p2, 2)
    glow(x, y, 8, (255, 210, 40), 100)
    capsule(x, y, a, 16, 8, (255, 210, 40), tip=(255, 245, 190), edge=(120, 80, 10))
    for s in range(4):
        rnd = random.Random(s + 20)
        sx, sy = x + rnd.uniform(-20, 4), y + rnd.uniform(-10, 10)
        pygame.draw.line(surf, (255, 255, 220), (sx - 3, sy), (sx + 3, sy), 1)
        pygame.draw.line(surf, (255, 255, 220), (sx, sy - 3), (sx, sy + 3), 1)


def frost(x, y, a, t):
    rnd = random.Random(2)
    for i in range(6):
        d = 10 + i * 6
        px, py = x - math.cos(a) * d + rnd.uniform(-4, 4), y - math.sin(a) * d + rnd.uniform(-4, 4)
        pygame.draw.circle(surf, (200, 240, 255), (int(px), int(py)), 1)
    shard = [(-10, 0), (0, -5), (12, 0), (0, 5)]
    pygame.draw.polygon(surf, (60, 110, 150), rot([(px * 1.2, py * 1.3) for px, py in shard], a, x, y))
    pygame.draw.polygon(surf, (170, 230, 255), rot(shard, a, x, y))
    pygame.draw.line(surf, (255, 255, 255), rot([(-6, 0)], a, x, y)[0], rot([(8, 0)], a, x, y)[0], 1)


def ruler(x, y, a, t):
    ang = t * 12
    r = pygame.Surface((36, 10), pygame.SRCALPHA)
    pygame.draw.rect(r, (120, 80, 40), r.get_rect(), border_radius=2)
    pygame.draw.rect(r, (230, 200, 120), r.get_rect().inflate(-2, -2), border_radius=2)
    for i in range(2, 34, 4):
        pygame.draw.line(r, (90, 60, 30), (i, 1), (i, 4 if i % 8 else 6), 1)
    rr = pygame.transform.rotate(r, -math.degrees(ang))
    surf.blit(rr, rr.get_rect(center=(x, y)))
    for k in (1, 2):
        rk = pygame.transform.rotate(r, -math.degrees(ang - 0.5 * k))
        rk.set_alpha(60 // k)
        surf.blit(rk, rk.get_rect(center=(x - math.cos(a) * 10 * k, y - math.sin(a) * 10 * k)))


def plane(x, y, a, t):
    pts = [(14, 0), (-10, -9), (-6, 0), (-10, 9)]
    pygame.draw.polygon(surf, (90, 90, 110), rot([(px * 1.1, py * 1.1) for px, py in pts], a, x + 1, y + 2))
    pygame.draw.polygon(surf, (245, 245, 255), rot(pts, a, x, y))
    pygame.draw.line(surf, (170, 170, 200), rot([(14, 0)], a, x, y)[0], rot([(-6, 0)], a, x, y)[0], 1)
    trail(x - math.cos(a) * 8, y - math.sin(a) * 8, a, 18, (120, 120, 150), 1)


def baseball(x, y, a, t):
    trail(x, y, a, 18, (160, 110, 110), 3)
    pygame.draw.circle(surf, (60, 50, 50), (x, y), 9)
    pygame.draw.circle(surf, (250, 248, 240), (x, y), 8)
    sp = t * 10
    for sgn in (-1, 1):
        cx = x + sgn * 7 * math.cos(sp)
        pygame.draw.arc(surf, (220, 40, 50), pygame.Rect(cx - 7, y - 7, 14, 14),
                        (0.6 if sgn > 0 else 3.7), (2.5 if sgn > 0 else 5.6), 1)


GUNS = [("Revolver", revolver), ("Pump Shotgun", shotgun), ("Pocket SMG", smg), ("Laser Rifle", laser),
        ("Bubble Blaster", bubble), ("Trusty Pistol", pistol), ("Sniper Rifle", sniper),
        ("Flamethrower", flame), ("Bee Hive", bee), ("Minigun", minigun), ("Rocket Launcher", rocket),
        ("Railgun", railgun), ("Crossbow", crossbow), ("Ricochet Rifle", ricochet), ("Triple Barrel", triple),
        ("Star Cannon", star), ("Lightning Gun", zapper), ("Golden Gun", golden), ("Freeze Ray", frost),
        ("Boomerang Ruler", ruler), ("Paper Plane", plane), ("Curveball", baseball)]

title = pygame.font.SysFont("segoeui", 24, bold=True)
surf.blit(title.render("New player shots (sample sheet, flying left to right, 2x zoom)", True, (255, 220, 120)), (24, 14))
cols, cw, ch = 6, 210, 175
sheet = surf
for i, (name, fn) in enumerate(GUNS):
    cx = 24 + (i % cols) * cw
    cy = 60 + (i // cols) * ch
    pygame.draw.rect(sheet, (32, 27, 44), (cx, cy, cw - 12, ch - 12), border_radius=8)
    pygame.draw.rect(sheet, (60, 52, 80), (cx, cy, cw - 12, ch - 12), 1, border_radius=8)
    sheet.blit(font.render(name, True, (235, 230, 245)), (cx + 10, cy + 8))
    cell = pygame.Surface(((cw - 14) // 2, (ch - 44) // 2))
    cell.fill((32, 27, 44))
    surf = cell
    fn(int(cell.get_width() * 0.62), cell.get_height() // 2, -0.25, 0.35)
    surf = sheet
    sheet.blit(pygame.transform.scale2x(cell), (cx + 1, cy + 30))
sheet.blit(small.render("Shown at 2x zoom. Enemy shots keep their current high-contrast look.", True, (170, 160, 190)), (24, H - 22))
pygame.image.save(surf, OUT)
print("saved", OUT)
