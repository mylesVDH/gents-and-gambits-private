"""Throwaway spike: proposed new room shapes (odd walls, hallways, subrooms), drawn top-down (not game code).
Uses the game's ROOM geometry, door corridors and connectivity check, so every shape shown keeps all doors connected."""
import os
import random
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, r"C:\Users\myles\rogue")
import pygame  # noqa: E402

pygame.init()
from game import settings as S  # noqa: E402
from game import dungeon as D  # noqa: E402

OUT = sys.argv[1]
S.set_room_size(S.room_size_for(1))
R = S.ROOM
Rect = pygame.Rect
CW = D._CW  # half-width of the corridor kept open to each door
T_ = 46     # wall thickness


def gap_h(x0, x1, y, gaps, w=150):
    """A horizontal wall from x0 to x1 at y, with openings (centres in gaps)."""
    out, x = [], x0
    for g in sorted(gaps):
        if g - w // 2 > x:
            out.append(Rect(x, y - T_ // 2, g - w // 2 - x, T_))
        x = g + w // 2
    if x < x1:
        out.append(Rect(x, y - T_ // 2, x1 - x, T_))
    return out


def gap_v(x, y0, y1, gaps, w=150):
    out, y = [], y0
    for g in sorted(gaps):
        if g - w // 2 > y:
            out.append(Rect(x - T_ // 2, y, T_, g - w // 2 - y))
        y = g + w // 2
    if y < y1:
        out.append(Rect(x - T_ // 2, y, T_, y1 - y))
    return out


def four_rooms():  # SUBROOMS: an off-centre cross of inner walls (clear of the door corridors), doorways in each
    x = int(R.left + R.width * random.choice([0.32, 0.68]))
    y = int(R.top + R.height * random.choice([0.30, 0.70]))
    return (gap_h(R.left, R.right, y, [R.left + R.width * 0.16, R.centerx, R.left + R.width * 0.84], 120)
            + gap_v(x, R.top, R.bottom, [R.top + R.height * 0.2, R.top + R.height * 0.8], 90))

def twin_rooms():  # SUBROOMS: two rooms side by side, joined through two doorways
    x = R.left + R.width * random.choice([0.36, 0.64])
    return gap_v(int(x), R.top, R.bottom, [R.top + R.height * 0.22, R.top + R.height * 0.78], 100)

def side_chamber():  # SUBROOMS: a closed chamber in a corner with one narrow way in (a chest could wait inside)
    w, h = int(R.width * 0.30), int(R.height * 0.42)
    x, y = R.right - w, R.top
    return [Rect(x, y + h - T_, w - 110, T_), Rect(x, y, T_, h)]

def zigzag():  # HALLWAY: teeth from the top and bottom walls make a snaking hallway
    walls = []
    n = 4
    for i in range(n):
        x = R.left + R.width * (i + 0.5) / n
        if abs(x - R.centerx) < CW + 40:
            continue
        h = int(R.height * 0.58)
        if i % 2 == 0:
            walls.append(Rect(int(x) - T_ // 2, R.top, T_, h))
        else:
            walls.append(Rect(int(x) - T_ // 2, R.bottom - h, T_, h))
    return walls


def crossroads():  # HALLWAYS: four big corner blocks leave a cross of hallways
    w, h = int(R.width * 0.42), int(R.height * 0.40)
    return [Rect(R.left, R.top, w, h), Rect(R.right - w, R.top, w, h), Rect(R.left, R.bottom - h, w, h),
            Rect(R.right - w, R.bottom - h, w, h)]


def ring():  # HALLWAY: a ring corridor around a big walled block with two windows into a small court
    inner = R.inflate(-int(R.width * 0.36), -int(R.height * 0.40))
    court = inner.inflate(-2 * T_, -2 * T_)
    walls = gap_h(inner.left, inner.right, inner.top + T_ // 2, [inner.centerx], 110) + \
        gap_h(inner.left, inner.right, inner.bottom - T_ // 2, [inner.centerx], 110) + \
        [Rect(inner.left, inner.top, T_, inner.height), Rect(inner.right - T_, inner.top, T_, inner.height)]
    return walls


def stairs():  # ODD WALLS: a thick stepped diagonal wall across the room, broken in the middle
    walls = []
    steps = 9
    for i in range(steps):
        if i in (steps // 2, steps // 2 + 1) or i in (0,):
            continue
        x = R.left + R.width * (0.10 + 0.80 * i / (steps - 1))
        y = R.top + R.height * (0.08 + 0.84 * i / (steps - 1))
        walls.append(Rect(int(x) - 70, int(y) - 34, 140, 68))
    return [w for w in walls if not (abs(w.centerx - R.centerx) < 140 and abs(w.centery - R.centery) < 140)]

def ushape():  # ODD WALLS: a U-shaped wall in the middle (a bay you can get trapped in)
    cx, cy = R.centerx, R.centery
    w, h = int(R.width * 0.36), int(R.height * 0.36)
    return [Rect(cx - w // 2, cy - h // 2, T_, h), Rect(cx + w // 2 - T_, cy - h // 2, T_, h),
            Rect(cx - w // 2, cy + h // 2 - T_, w, T_)]


def fingers():  # ODD WALLS: uneven wall fingers sticking in from every side
    walls = []
    for x in (0.18, 0.33, 0.67, 0.82):
        hh = int(R.height * random.choice([0.18, 0.26, 0.32]))
        walls.append(Rect(int(R.left + R.width * x) - T_ // 2, R.top, T_, hh))
        hh = int(R.height * random.choice([0.18, 0.26, 0.32]))
        walls.append(Rect(int(R.left + R.width * x) - T_ // 2, R.bottom - hh, T_, hh))
    for y in (0.22, 0.78):
        ww = int(R.width * random.choice([0.10, 0.16]))
        walls.append(Rect(R.left, int(R.top + R.height * y) - T_ // 2, ww, T_))
        walls.append(Rect(R.right - ww, int(R.top + R.height * y) - T_ // 2, ww, T_))
    return walls


def alcoves():  # HALLWAY: a long hall with little side alcoves
    walls = D._band_h(R.top, R.centery - 150) + D._band_h(R.centery + 150, R.bottom)
    out = []
    for w in walls:
        out.append(w)
    # cut alcoves into the bands by replacing them with pieces
    res = []
    for w in out:
        pieces = [w]
        for ax in (0.2, 0.4, 0.6, 0.8):
            x = int(R.left + R.width * ax)
            new = []
            for p in pieces:
                if p.left < x - 45 and p.right > x + 45:
                    depth = 70
                    if p.bottom >= R.centery - 150 and p.top < R.centery:  # top band: notch at its bottom edge
                        new += [Rect(p.left, p.top, x - 45 - p.left, p.height),
                                Rect(x - 45, p.top, 90, p.height - depth),
                                Rect(x + 45, p.top, p.right - x - 45, p.height)]
                    else:
                        new += [Rect(p.left, p.top, x - 45 - p.left, p.height),
                                Rect(x - 45, p.top + depth, 90, p.height - depth),
                                Rect(x + 45, p.top, p.right - x - 45, p.height)]
                else:
                    new.append(p)
            pieces = new
        res += pieces
    return res


SHAPES = [("Four rooms (subrooms)", four_rooms), ("Twin rooms (subrooms)", twin_rooms),
          ("Side chamber (subroom)", side_chamber), ("Zigzag hallway", zigzag), ("Crossroads (hallways)", crossroads),
          ("Ring corridor + court", ring), ("Broken diagonal (odd wall)", stairs), ("U-bay (odd wall)", ushape),
          ("Wall fingers (odd walls)", fingers), ("Hall with alcoves", alcoves)]

random.seed(3)
W, H = 1280, 760
sheet = pygame.Surface((W, H))
sheet.fill((22, 18, 30))
f = pygame.font.SysFont("segoeui", 15, bold=True)
title = pygame.font.SysFont("segoeui", 24, bold=True)
sheet.blit(title.render("Proposed new room shapes (top-down; gold = the four doors)", True, (255, 220, 120)), (24, 12))
cols, cw = 4, 308
for i, (name, fn) in enumerate(SHAPES):
    for _try in range(30):  # like the game: a random shape that blocks a door is rolled again
        walls = fn()
        ok = D.layout_ok(walls)
        if ok:
            break
    room = pygame.Surface(S.ROOM_OUTER.size)
    room.fill((40, 34, 52))
    inner = R.move(-S.ROOM_OUTER.left, -S.ROOM_OUTER.top)
    pygame.draw.rect(room, (70, 62, 92), inner)
    for w in walls:
        wr = w.move(-S.ROOM_OUTER.left, -S.ROOM_OUTER.top)
        pygame.draw.rect(room, (24, 20, 32), wr)
        pygame.draw.rect(room, (130, 116, 165), wr, 6)
    for d in ("N", "S", "W", "E"):
        pygame.draw.rect(room, (255, 200, 80), D.door_rect(d).move(-S.ROOM_OUTER.left, -S.ROOM_OUTER.top))
    sc = (cw - 18) / room.get_width()
    small = pygame.transform.smoothscale(room, (int(room.get_width() * sc), int(room.get_height() * sc)))
    x = 24 + (i % cols) * cw
    y = 56 + (i // cols) * (small.get_height() + 62)
    sheet.blit(f.render(name, True, (235, 230, 245)), (x, y))
    sheet.blit(small, (x, y + 24))
    tag = "all doors connected" if ok else "BLOCKED"
    sheet.blit(f.render(tag, True, (120, 220, 140) if ok else (255, 90, 90)), (x, y + 28 + small.get_height()))
pygame.image.save(sheet, OUT)
print("saved", OUT)
