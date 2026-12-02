"""Room geometry art shared by every floor style: the walls that shape a room, the pits, and the themed obstacles
of floors 1-4 (the Void and the Ball Room draw their own furniture).

    Classroom      brick walls, broken floorboard holes, desks
    David's Domain blue brick walls, bottomless pits, green warp pipes
    Streur Syndicate pink plaster walls, flooded holes, storm crates
    Golden Vault   gold stone walls, open trapdoor shafts, gold bar stacks / safes
    The Void       black cliffs with a pink edge, rifts
    The Ball Room  mahogany walls with gold trim, broken marble holes
"""
import math
import random
import pygame

PIT_STYLE = {  # rim colour, inner edge colour, hole colour
    "classroom": ((120, 84, 50), (60, 38, 22), (6, 4, 6)),
    "david": ((70, 90, 130), (24, 30, 50), (2, 2, 8)),
    "storm": ((90, 150, 170), (30, 90, 120), (14, 48, 70)),
    "vault": ((200, 160, 60), (90, 66, 20), (8, 6, 4)),
    "void": ((255, 90, 200), (90, 20, 120), (2, 0, 6)),
    "ballroom": ((222, 210, 186), (120, 100, 80), (10, 6, 8)),
}


def floor_key(world):
    style = world.floor_def.get("style")
    if style in ("void", "ballroom", "vault"):
        return style
    return ["classroom", "david", "storm", "vault"][min(3, world.floor_idx)]


def draw_walls(s, room, world):
    """The walls that shape the room, in the floor's wall colour with bricks / panels."""
    key = floor_key(world)
    base = world.floor_def.get("wall", (80, 60, 60))
    for w in getattr(room, "walls", []):
        pygame.draw.rect(s, (0, 0, 0), w.move(0, 6))
        if key == "void":
            pygame.draw.rect(s, (6, 2, 12), w)
            pygame.draw.rect(s, (255, 90, 200), w, 2)
            for i in range(0, w.width, 34):
                pygame.draw.line(s, (60, 20, 80), (w.x + i, w.y), (w.x + i + 20, w.bottom), 1)
            continue
        if key == "ballroom":
            pygame.draw.rect(s, (64, 30, 18), w)
            for y in range(w.y + 8, w.bottom, 22):
                pygame.draw.line(s, (40, 18, 10), (w.x + 4, y), (w.right - 4, y))
            pygame.draw.rect(s, (200, 160, 70), w, 3)
            continue
        dark = tuple(max(0, c - 28) for c in base)
        light = tuple(min(255, c + 30) for c in base)
        pygame.draw.rect(s, base, w)
        row = 0
        for y in range(w.y, w.bottom, 18):  # bricks
            off = 0 if row % 2 else 20
            for x in range(w.x - 40 + off, w.right, 40):
                pygame.draw.rect(s, dark, pygame.Rect(x, y, 40, 18).clip(w), 1)
            row += 1
        pygame.draw.line(s, light, w.topleft, (w.right - 1, w.top), 3)
        pygame.draw.rect(s, dark, w, 2)


def draw_pits(s, room, world):
    """Holes in the floor (they block walking, not bullets)."""
    key = floor_key(world)
    rim, edge, hole = PIT_STYLE.get(key, PIT_STYLE["classroom"])
    rng = random.Random(room.gx * 31 + room.gy * 17)
    for p in getattr(room, "pits", []):
        pygame.draw.rect(s, rim, p.inflate(8, 8), border_radius=6)
        pygame.draw.rect(s, edge, p, border_radius=5)
        inner = p.inflate(-10, -10)
        for i in range(6):  # darker toward the middle: depth
            k = i / 6
            c = tuple(int(edge[j] + (hole[j] - edge[j]) * k) for j in range(3))
            pygame.draw.rect(s, c, inner.inflate(-int(inner.width * k * 0.5), -int(inner.height * k * 0.5)),
                             border_radius=4)
        if key == "classroom":  # broken floorboard ends around the hole
            for x in range(p.x, p.right, 22):
                pygame.draw.polygon(s, (130, 92, 56), [(x, p.y), (x + 18, p.y), (x + 9, p.y + rng.randint(6, 14))])
                pygame.draw.polygon(s, (130, 92, 56), [(x, p.bottom), (x + 18, p.bottom),
                                                       (x + 9, p.bottom - rng.randint(6, 14))])
        elif key == "storm":  # flood water ripples
            for _ in range(4):
                rx = rng.randint(inner.x + 10, max(inner.x + 11, inner.right - 40))
                ry = rng.randint(inner.y + 6, max(inner.y + 7, inner.bottom - 10))
                pygame.draw.arc(s, (120, 200, 220), (rx, ry, 34, 10), 0, math.pi, 2)
        elif key == "vault":  # coins at the edge of the shaft
            for _ in range(5):
                cx = rng.randint(p.x, p.right)
                cy = rng.choice([p.y - 2, p.bottom + 2])
                pygame.draw.circle(s, (255, 205, 70), (cx, cy), 4)
        elif key == "void":  # stars in the rift
            for _ in range(6):
                pygame.draw.circle(s, (200, 150, 255), (rng.randint(inner.x, inner.right),
                                                        rng.randint(inner.y, inner.bottom)), 1)
        elif key == "ballroom":  # cracked marble edge
            for _ in range(6):
                x0 = rng.randint(p.x, p.right)
                y0 = rng.choice([p.y, p.bottom])
                pygame.draw.line(s, (180, 170, 150), (x0, y0), (x0 + rng.randint(-18, 18), y0 + (-12 if y0 == p.y else 12)), 1)
        else:  # bottomless: a faint blue glow at the rim
            pygame.draw.rect(s, (60, 90, 160), p, 1, border_radius=5)


def draw_obstacle(s, o, world):
    """Floors 1-4: each floor's own furniture."""
    key = floor_key(world)
    pygame.draw.rect(s, (0, 0, 0), o.move(4, 8), border_radius=6)
    if key == "david":  # green warp pipes
        body = o.inflate(-8, 0)
        pygame.draw.rect(s, (30, 110, 40), body)
        pygame.draw.rect(s, (70, 190, 80), body.inflate(-body.width * 0.5, 0))
        pygame.draw.rect(s, (16, 60, 20), body, 2)
        lip = pygame.Rect(o.x, o.y, o.width, min(18, o.height // 2))
        pygame.draw.rect(s, (40, 150, 55), lip)
        pygame.draw.rect(s, (16, 60, 20), lip, 2)
        return
    if key == "storm":  # wooden crates, braced, rain-streaked
        pygame.draw.rect(s, (120, 86, 52), o)
        pygame.draw.rect(s, (70, 46, 26), o, 3)
        pygame.draw.line(s, (70, 46, 26), o.topleft, o.bottomright, 3)
        pygame.draw.line(s, (70, 46, 26), (o.right, o.top), (o.left, o.bottom), 3)
        for x in range(o.x + 6, o.right, 12):
            pygame.draw.line(s, (150, 190, 210), (x, o.y + 4), (x - 3, o.y + 12), 1)
        return
    if key == "vault":
        if o.width > o.height * 1.4:  # stacked gold bars
            pygame.draw.rect(s, (120, 90, 30), o, border_radius=3)
            bw = 30
            for row in range(max(1, o.height // 16)):
                y = o.bottom - 16 * (row + 1)
                for x in range(o.x + 3 + (row % 2) * 12, o.right - bw, bw + 4):
                    pts = [(x + 4, y), (x + bw - 4, y), (x + bw, y + 14), (x, y + 14)]
                    pygame.draw.polygon(s, (240, 196, 70), pts)
                    pygame.draw.polygon(s, (150, 110, 30), pts, 1)
        else:  # a safe
            pygame.draw.rect(s, (90, 96, 110), o, border_radius=5)
            pygame.draw.rect(s, (40, 44, 54), o, 3, border_radius=5)
            pygame.draw.circle(s, (200, 200, 210), o.center, max(5, min(o.width, o.height) // 4), 3)
            pygame.draw.line(s, (200, 200, 210), o.center, (o.centerx + 6, o.centery - 6), 2)
        return
    # classroom desks
    base = (120, 84, 58)
    pygame.draw.rect(s, tuple(c - 40 for c in base), o, border_radius=6)
    top = o.inflate(-6, -12).move(0, -4)
    pygame.draw.rect(s, base, top, border_radius=5)
    pygame.draw.rect(s, (160, 120, 85), top, 2, border_radius=5)

