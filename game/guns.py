"""Gun models: every weapon drawn as its own little gun (pointing right, muzzle at the right edge), used in the
player's hand (rotated to the aim) and on pedestals / in the shop.

Each model is drawn once on a 64 x 28 canvas and cached per size; gun_image_at() also caches rotations in 3
degree steps so the hand gun stays cheap.
"""
import math
import pygame
from . import content as C

STEEL = (82, 86, 98)
STEEL_HI = (150, 156, 172)
DARK = (34, 34, 42)
WOOD = (132, 84, 46)
WOOD_HI = (176, 120, 70)
GOLD = (238, 192, 70)
GOLD_HI = (255, 236, 150)
W0, H0 = 64, 28


def _r(s, col, x, y, w, h, rad=0, edge=DARK):
    r = pygame.Rect(x, y, w, h)
    pygame.draw.rect(s, edge, r.inflate(2, 2), border_radius=rad + 1 if rad else 0)
    pygame.draw.rect(s, col, r, border_radius=rad)
    return r


def _poly(s, col, pts, edge=DARK):
    pygame.draw.polygon(s, col, pts)
    pygame.draw.polygon(s, edge, pts, 1)


def _grip(s, x, y, col=WOOD, w=8, h=12, slant=4):
    _poly(s, col, [(x, y), (x + w, y), (x + w - slant, y + h), (x - slant, y + h)])
    pygame.draw.line(s, WOOD_HI if col == WOOD else STEEL_HI, (x + 1, y + 2), (x - slant + 2, y + h - 2), 1)


def _draw(wid, s, accent):
    """The model, on a 64 x 28 canvas (barrel axis at y ~ 11)."""
    if wid == "revolver":
        _grip(s, 10, 13, WOOD, 9, 13, 5)
        _r(s, STEEL, 12, 7, 18, 8, 2)
        _r(s, STEEL_HI, 22, 6, 10, 10, 4)                  # cylinder
        for cx in (25, 29):
            pygame.draw.line(s, DARK, (cx, 7), (cx, 15), 1)
        _r(s, STEEL, 30, 8, 30, 5, 1)                      # barrel
        _r(s, DARK, 12, 4, 4, 4)                           # hammer
        pygame.draw.line(s, DARK, (18, 15), (22, 19), 2)   # trigger guard
    elif wid == "pistol":
        _grip(s, 12, 13, DARK, 9, 13, 3)
        _r(s, STEEL, 12, 7, 34, 7, 1)                      # slide
        pygame.draw.line(s, STEEL_HI, (14, 8), (44, 8), 1)
        for x in range(30, 44, 3):
            pygame.draw.line(s, DARK, (x, 8), (x, 12), 1)
        _r(s, DARK, 44, 9, 6, 4)
        pygame.draw.line(s, DARK, (20, 15), (24, 18), 2)
    elif wid == "golden":
        _grip(s, 10, 13, (120, 90, 30), 9, 13, 4)
        _r(s, GOLD, 10, 6, 40, 8, 2, (120, 86, 20))
        _r(s, GOLD, 50, 8, 12, 5, 1, (120, 86, 20))
        for x in range(14, 46, 6):  # engraving
            pygame.draw.arc(s, (150, 110, 30), (x, 7, 6, 6), 0, math.pi, 1)
        pygame.draw.line(s, GOLD_HI, (12, 7), (48, 7), 1)
        pygame.draw.circle(s, (230, 40, 60), (14, 18), 2)  # ruby in the grip
    elif wid == "shotgun":
        _poly(s, WOOD, [(2, 9), (16, 8), (16, 16), (4, 20)])  # stock
        _r(s, STEEL, 16, 7, 14, 9, 1)
        _r(s, STEEL, 30, 7, 32, 4, 1)                      # barrel
        _r(s, DARK, 30, 12, 28, 3)                         # tube
        _r(s, WOOD_HI, 36, 11, 12, 5, 2, WOOD)             # pump
        pygame.draw.line(s, DARK, (20, 16), (24, 20), 2)
    elif wid == "triple":
        _poly(s, WOOD, [(2, 9), (16, 7), (16, 19), (4, 22)])
        _r(s, STEEL, 16, 6, 12, 14, 2)
        for y in (6, 11, 16):                              # three barrels
            _r(s, STEEL_HI if y == 11 else STEEL, 28, y, 34, 4, 1)
        pygame.draw.line(s, DARK, (20, 20), (24, 24), 2)
    elif wid == "smg":
        _r(s, DARK, 6, 9, 8, 4)                            # stock nub
        _r(s, STEEL, 14, 7, 26, 9, 2)
        _r(s, STEEL, 40, 9, 14, 4, 1)
        _r(s, DARK, 26, 16, 6, 10)                         # magazine
        _grip(s, 16, 16, DARK, 7, 9, 2)
        pygame.draw.line(s, (*accent,), (16, 8), (38, 8), 1)
    elif wid == "minigun":
        _r(s, STEEL, 6, 5, 22, 16, 3)
        _poly(s, DARK, [(12, 21), (20, 21), (18, 27), (10, 27)])
        for i, y in enumerate((6, 9, 12, 15, 18)):        # the barrel cluster
            _r(s, STEEL_HI if i % 2 else STEEL, 28, y, 34, 2)
        _r(s, DARK, 30, 5, 4, 17)
        _r(s, DARK, 50, 5, 4, 17)
        pygame.draw.circle(s, accent, (12, 9), 2)
    elif wid == "sniper":
        _poly(s, DARK, [(0, 10), (16, 9), (16, 15), (4, 19)])
        _r(s, STEEL, 16, 8, 16, 7, 1)
        _r(s, STEEL, 32, 9, 31, 3)                         # long barrel
        _r(s, DARK, 18, 2, 14, 5, 2)                       # scope
        pygame.draw.circle(s, (120, 200, 255), (31, 4), 2)
        pygame.draw.line(s, DARK, (46, 12), (42, 20), 1)   # bipod
        pygame.draw.line(s, DARK, (46, 12), (50, 20), 1)
        _grip(s, 20, 15, DARK, 6, 8, 2)
    elif wid == "railgun":
        _r(s, DARK, 4, 9, 14, 8, 2)
        _r(s, STEEL, 18, 5, 44, 4, 1)                      # upper rail
        _r(s, STEEL, 18, 15, 44, 4, 1)                     # lower rail
        for x in range(22, 60, 7):                         # coils
            pygame.draw.rect(s, accent, (x, 9, 3, 6))
        pygame.draw.line(s, (220, 255, 255), (20, 12), (62, 12), 1)
        _grip(s, 10, 17, DARK, 6, 8, 2)
    elif wid == "laser":
        _r(s, (225, 230, 240), 8, 7, 34, 10, 4, (90, 100, 120))
        _r(s, (225, 230, 240), 42, 9, 14, 5, 2, (90, 100, 120))
        for x in (16, 22, 28):                             # energy cells
            pygame.draw.rect(s, accent, (x, 9, 4, 6))
        pygame.draw.circle(s, accent, (58, 11), 3)         # emitter
        _grip(s, 16, 17, (90, 100, 120), 6, 8, 2)
    elif wid == "bubble":
        _r(s, (255, 120, 190), 10, 10, 30, 8, 4, (150, 50, 110))
        pygame.draw.circle(s, (150, 230, 255), (24, 6), 6)  # bubble tank
        pygame.draw.circle(s, (230, 250, 255), (22, 4), 2)
        pygame.draw.circle(s, (60, 110, 160), (24, 6), 6, 1)
        _r(s, (255, 230, 90), 40, 8, 16, 11, 5, (160, 120, 30))  # wide nozzle
        _grip(s, 14, 18, (90, 200, 120), 7, 8, 2)
    elif wid == "flamer":
        _r(s, (200, 70, 50), 6, 3, 14, 20, 5, (110, 30, 30))    # fuel tank
        pygame.draw.rect(s, (255, 190, 70), (6, 11, 14, 3))
        _r(s, (160, 165, 175), 9, 0, 8, 4, 1, (80, 84, 96))       # tank valve
        pygame.draw.arc(s, DARK, (16, 14, 14, 10), 3.4, 6.2, 2)  # hose to the grip
        _grip(s, 22, 15, DARK, 6, 8, 2)
        _r(s, STEEL, 20, 8, 12, 8, 2)                             # body
        _r(s, STEEL_HI, 32, 10, 24, 4, 1, STEEL)                  # long nozzle
        _r(s, DARK, 44, 8, 4, 8, 1)                               # nozzle ring
        pygame.draw.circle(s, (255, 120, 30), (59, 12), 4)        # pilot flame
        pygame.draw.circle(s, (255, 230, 120), (59, 12), 2)
    elif wid == "beehive":
        hexa = [(10, 13), (16, 4), (28, 4), (34, 13), (28, 22), (16, 22)]
        _poly(s, (230, 170, 50), hexa, (130, 86, 20))     # honeycomb drum
        for cx, cy in ((19, 10), (25, 10), (22, 16)):
            pygame.draw.circle(s, (160, 100, 20), (cx, cy), 2)
        _r(s, (120, 80, 30), 34, 10, 22, 5, 2)
        pygame.draw.circle(s, (30, 30, 30), (60, 12), 2)  # a bee at the muzzle
        pygame.draw.circle(s, (250, 220, 60), (60, 12), 1)
    elif wid == "rocket":
        _r(s, (70, 90, 60), 6, 7, 50, 10, 3)              # the tube
        _poly(s, (220, 60, 50), [(56, 7), (63, 12), (56, 17)])  # rocket head
        _r(s, DARK, 20, 3, 8, 4, 1)                        # sight
        _grip(s, 22, 17, DARK, 6, 8, 2)
        pygame.draw.line(s, (40, 50, 34), (8, 9), (54, 9), 1)
    elif wid == "flash":  # four tubes in a box (2 x 2 at the muzzle), a front grip, a sight, the rear cover
        olive, olive_hi = (92, 98, 62), (128, 134, 88)
        _r(s, olive, 4, 4, 50, 15, 2)                      # the box
        pygame.draw.line(s, olive_hi, (6, 6), (52, 6), 1)
        pygame.draw.line(s, (60, 64, 40), (6, 11), (52, 11), 1)
        for (cx, cy) in ((56, 7), (56, 15), (61, 7), (61, 15)):   # the four muzzles
            pygame.draw.circle(s, DARK, (cx, cy), 3)
            pygame.draw.circle(s, (255, 130, 50), (cx, cy), 1)
        _r(s, olive, 0, 6, 4, 13, 1)                       # rear cover
        _r(s, DARK, 30, 0, 9, 4, 1)                        # sight
        _r(s, (200, 200, 190), 14, 8, 10, 4, 0, (60, 64, 40))  # the stencilled label
        _grip(s, 16, 19, DARK, 6, 8, 2)
        _grip(s, 36, 19, olive, 7, 8, 1)
    elif wid == "crossbow":
        _poly(s, WOOD, [(2, 10), (34, 10), (34, 14), (4, 16)])
        pygame.draw.arc(s, DARK, (30, -2, 14, 30), -1.3, 1.3, 3)   # the bow limbs
        pygame.draw.line(s, (220, 220, 220), (36, 1), (30, 12), 1)  # string
        pygame.draw.line(s, (220, 220, 220), (36, 25), (30, 12), 1)
        pygame.draw.line(s, (200, 200, 210), (22, 12), (60, 12), 2)  # bolt
        _poly(s, STEEL_HI, [(58, 9), (63, 12), (58, 15)])
    elif wid == "ricochet":
        _poly(s, DARK, [(2, 10), (14, 9), (14, 15), (4, 18)])
        _r(s, STEEL, 14, 7, 22, 9, 1)
        _r(s, STEEL, 36, 9, 24, 4, 1)
        for x in (40, 48, 56):                             # deflector fins
            _poly(s, accent, [(x, 9), (x + 4, 4), (x + 6, 4), (x + 3, 9)])
        _grip(s, 18, 16, DARK, 6, 8, 2)
    elif wid == "starcannon":
        _r(s, (60, 50, 110), 8, 5, 34, 16, 6, (30, 20, 60))
        _poly(s, (60, 50, 110), [(42, 6), (60, 2), (60, 24), (42, 20)], (30, 20, 60))  # flared muzzle
        cx, cy = 24, 13
        pts = []
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            rr = 6 if k % 2 == 0 else 3
            pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
        pygame.draw.polygon(s, (255, 230, 90), pts)        # the star emblem
    elif wid == "zapper":
        _r(s, STEEL, 6, 8, 26, 10, 3)
        for x in (32, 38, 44):                             # coil rings
            pygame.draw.ellipse(s, (200, 140, 60), (x, 6, 5, 14), 2)
        pygame.draw.line(s, STEEL_HI, (32, 13), (54, 13), 2)
        for dy in (-5, 5):                                  # tesla prongs
            pygame.draw.line(s, STEEL_HI, (50, 13), (60, 13 + dy), 2)
        pygame.draw.circle(s, accent, (61, 13), 2)
        _grip(s, 12, 18, DARK, 6, 8, 2)
    elif wid == "frostgun":
        _r(s, (200, 230, 255), 10, 8, 26, 10, 5, (60, 110, 160))
        for x in (14, 20, 26):                              # frost fins
            _poly(s, (140, 210, 255), [(x, 8), (x + 3, 2), (x + 6, 8)], (60, 110, 160))
        _r(s, (140, 210, 255), 36, 10, 14, 6, 3, (60, 110, 160))
        pygame.draw.circle(s, (230, 250, 255), (54, 13), 4)
        pygame.draw.circle(s, (60, 110, 160), (54, 13), 4, 1)
        _grip(s, 16, 18, (60, 110, 160), 6, 8, 2)
    elif wid == "boomerang":  # a bent steel ruler on a handle
        _grip(s, 10, 13, (60, 60, 70), 8, 12, 3)
        _poly(s, (230, 200, 120), [(12, 8), (40, 4), (58, 10), (56, 14), (40, 9), (14, 14)], (120, 90, 40))
        for x in range(18, 54, 5):  # the ruler's marks
            pygame.draw.line(s, (120, 90, 40), (x, 8 - (x - 18) // 9), (x, 10 - (x - 18) // 9), 1)
    elif wid == "paperplane":  # a folded-paper launcher with a plane on the rail
        _grip(s, 12, 13, (90, 70, 110), 8, 12, 3)
        _r(s, (200, 200, 215), 12, 8, 36, 6, 1)
        _poly(s, (245, 245, 255), [(30, 2), (60, 7), (30, 10), (36, 7)], (150, 150, 170))
        pygame.draw.line(s, (150, 150, 170), (36, 7), (60, 7), 1)
    elif wid == "curveball":  # a pitching sling with a ball in the cup
        _grip(s, 12, 13, WOOD, 8, 12, 3)
        _r(s, WOOD_HI, 12, 8, 26, 6, 2, WOOD)
        pygame.draw.arc(s, (255, 140, 140), (34, 2, 22, 18), -1.2, 1.2, 3)
        pygame.draw.circle(s, (250, 250, 250), (50, 11), 5)
        pygame.draw.arc(s, (220, 60, 60), (46, 7, 8, 8), -1.5, 1.5, 1)
    else:  # any weapon without its own model: a generic gun in its colour
        _grip(s, 12, 13, DARK, 8, 12, 3)
        _r(s, STEEL, 12, 7, 30, 8, 2)
        _r(s, STEEL, 42, 9, 18, 4, 1)
        pygame.draw.line(s, accent, (14, 9), (40, 9), 2)


# how long each gun is in the hand (px)
GUN_LEN = {"pistol": 36, "revolver": 40, "golden": 42, "smg": 42, "zapper": 44, "bubble": 44, "frostgun": 44,
           "laser": 46, "flamer": 46, "beehive": 46, "ricochet": 46, "starcannon": 48, "crossbow": 48,
           "shotgun": 50, "triple": 50, "rocket": 54, "flash": 56, "minigun": 54, "sniper": 58, "railgun": 58,
           "boomerang": 48, "paperplane": 50, "curveball": 46}

_CACHE = {}


def gun_image(wid, length=48):
    """The model scaled to `length` px long (pointing right)."""
    key = (wid, length)
    if key not in _CACHE:
        base = pygame.Surface((W0, H0), pygame.SRCALPHA)
        accent = tuple(C.WEAPONS.get(wid, {}).get("color", (255, 210, 90)))
        _draw(wid, base, accent)
        h = max(1, round(H0 * length / W0))
        _CACHE[key] = pygame.transform.smoothscale(base, (length, h))
    return _CACHE[key]


def gun_image_at(wid, length, angle):
    """Rotated to `angle` (radians); flipped when pointing left so it is never upside down."""
    step = int(round(math.degrees(angle) / 3.0)) % 120
    left = math.cos(angle) < 0
    key = (wid, length, step, left)
    if key not in _CACHE:
        img = gun_image(wid, length)
        if left:
            img = pygame.transform.flip(img, False, True)
        _CACHE[key] = pygame.transform.rotate(img, -step * 3.0)
    return _CACHE[key]
