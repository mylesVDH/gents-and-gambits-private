"""Art for The Ball Room (floor 6, the last floor): a baroque ballroom - Ali Shalileh's favourite place, Bach playing.

Red velvet curtains beyond the walls, mahogany walls with gold trim, pilasters and candle sconces, a diagonal
cream/black marble floor under warm chandelier light with a gold dance-floor rosette, round banquet tables with
candelabras instead of desks, and a red carpet into boss rooms. final_hall() is the calm arena of Ali's final
encounter.
"""
import math
import random
import pygame
from .settings import world_size, W, H, ROOM, ROOM_OUTER

GOLD = (200, 160, 70)
GOLD_LIGHT = (240, 206, 120)
GOLD_DARK = (120, 90, 36)
VELVET = (92, 10, 22)
VELVET_DARK = (46, 4, 12)
WOOD = (64, 30, 18)
WOOD_DARK = (40, 18, 10)
MARBLE_A = (222, 210, 186)
MARBLE_B = (34, 28, 30)


def _curtains(s, rng):
    """Deep red velvet folds outside the walls."""
    s.fill(VELVET_DARK)
    x = 0
    SW, SH = s.get_size()
    while x < SW:
        w = rng.randint(26, 44)
        for i in range(w):
            k = math.sin(i / w * math.pi)  # a fold: dark - light - dark
            c = tuple(int(VELVET_DARK[j] + (VELVET[j] - VELVET_DARK[j]) * k) for j in range(3))
            pygame.draw.line(s, c, (x + i, 0), (x + i, SH))
        x += w
    # gold fringe along the top and bottom of the curtains
    SW, SH = s.get_size()
    for y in (6, SH - 8):
        pygame.draw.line(s, GOLD_DARK, (0, y), (SW, y), 3)
        for fx in range(0, SW, 10):
            pygame.draw.line(s, GOLD, (fx, y), (fx + 2, y + 7), 2)


def _walls(s, rng):
    """Mahogany wall band with gold trim, pilasters and candle sconces."""
    pygame.draw.rect(s, WOOD, ROOM_OUTER, border_radius=8)
    # panelling
    for y in range(ROOM_OUTER.top + 6, ROOM_OUTER.bottom - 6, 24):
        pygame.draw.line(s, WOOD_DARK, (ROOM_OUTER.left + 6, y), (ROOM_OUTER.right - 6, y))
    pygame.draw.rect(s, GOLD_DARK, ROOM_OUTER, 4, border_radius=8)
    pygame.draw.rect(s, GOLD, ROOM_OUTER.inflate(-8, -8), 1, border_radius=7)
    # pilasters on the top and bottom walls, sconces between them
    for px in range(ROOM.left + 60, ROOM.right - 30, 150):
        for y0, y1 in ((ROOM_OUTER.top + 4, ROOM.top - 2), (ROOM.bottom + 2, ROOM_OUTER.bottom - 4)):
            pil = pygame.Rect(px - 9, y0, 18, y1 - y0)
            pygame.draw.rect(s, GOLD_DARK, pil)
            pygame.draw.rect(s, GOLD, pil, 1)
            pygame.draw.line(s, GOLD_LIGHT, (px, y0 + 3), (px, y1 - 3), 1)
        for y in (ROOM_OUTER.top + 18, ROOM_OUTER.bottom - 18):
            sx = px + 75
            if sx > ROOM.right - 20:
                continue
            pygame.draw.circle(s, GOLD, (sx, y), 5)
            pygame.draw.circle(s, (255, 230, 170), (sx, y - 5), 2)
    for py in range(ROOM.top + 50, ROOM.bottom - 20, 140):  # side walls
        for x0, x1 in ((ROOM_OUTER.left + 4, ROOM.left - 2), (ROOM.right + 2, ROOM_OUTER.right - 4)):
            pil = pygame.Rect(x0, py - 9, x1 - x0, 18)
            pygame.draw.rect(s, GOLD_DARK, pil)
            pygame.draw.rect(s, GOLD, pil, 1)


def _marble(s, rng, area):
    """Diagonal cream/black marble diamonds with faint veins."""
    prev = s.get_clip()
    s.set_clip(area)
    pygame.draw.rect(s, MARBLE_A, area)
    step = 64
    for i, cx in enumerate(range(area.left - step, area.right + step, step)):
        for j, cy in enumerate(range(area.top - step, area.bottom + step, step)):
            if (i + j) % 2:
                continue
            v = rng.randint(-5, 5)
            col = tuple(max(0, min(255, c + v)) for c in MARBLE_B)
            pts = [(cx, cy - step // 2), (cx + step // 2, cy), (cx, cy + step // 2), (cx - step // 2, cy)]
            pygame.draw.polygon(s, col, pts)
            pygame.draw.polygon(s, GOLD_DARK, pts, 1)
    for _ in range(60):  # veins in the light marble
        x0, y0 = rng.randint(area.left, area.right), rng.randint(area.top, area.bottom)
        pts = [(x0, y0)]
        for _k in range(4):
            x0 += rng.randint(-22, 22)
            y0 += rng.randint(-14, 14)
            pts.append((x0, y0))
        pygame.draw.lines(s, (196, 182, 160), False, pts, 1)
    s.set_clip(prev)


def _rosette(s, center, r, inscription=None, font=None):
    """The gold dance-floor rosette: parquet ring, compass star, gold rings."""
    cx, cy = center
    pygame.draw.circle(s, (120, 72, 36), center, r)  # parquet ring
    for k in range(32):
        a0, a1 = k * math.tau / 32, (k + 1) * math.tau / 32
        col = (140, 86, 44) if k % 2 else (104, 62, 30)
        pts = [center] + [(cx + math.cos(a) * r, cy + math.sin(a) * r) for a in (a0, (a0 + a1) / 2, a1)]
        pygame.draw.polygon(s, col, pts)
    pygame.draw.circle(s, MARBLE_A, center, int(r * 0.72))
    for k in range(8):  # compass star
        a = k * math.tau / 8
        tip = (cx + math.cos(a) * r * 0.7, cy + math.sin(a) * r * 0.7)
        side = (r * 0.12 if k % 2 else r * 0.2)
        l = (cx + math.cos(a + math.pi / 2) * side, cy + math.sin(a + math.pi / 2) * side)
        rr = (cx + math.cos(a - math.pi / 2) * side, cy + math.sin(a - math.pi / 2) * side)
        pygame.draw.polygon(s, GOLD if k % 2 == 0 else GOLD_DARK, [l, tip, rr, center])
    for rad, w in ((r, 4), (int(r * 0.72), 2), (int(r * 0.25), 2)):
        pygame.draw.circle(s, GOLD, center, rad, w)
    if inscription and font is not None:
        img = font.render(inscription, True, GOLD_DARK)
        s.blit(img, img.get_rect(center=center))


def _chandelier_light(s, spots, strength=1.0):
    """Warm pools of chandelier light on the floor."""
    glow = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    for (x, y) in spots:
        for i in range(14, 0, -1):
            pygame.draw.circle(glow, (255, 214, 140, int(7 * strength)), (int(x), int(y)), i * 16)
    s.blit(glow, (0, 0))


def _table(s, o):
    """A round banquet table with a white cloth and a candelabra (replaces the desks)."""
    pygame.draw.ellipse(s, (0, 0, 0), o.move(5, 9))
    pygame.draw.ellipse(s, (210, 206, 196), o)
    pygame.draw.ellipse(s, (244, 240, 232), o.inflate(-8, -8))
    pygame.draw.ellipse(s, GOLD, o, 2)
    c = o.center
    for dx in (-10, 0, 10):
        pygame.draw.circle(s, GOLD_DARK, (c[0] + dx, c[1] + 2), 3)
        pygame.draw.circle(s, (255, 236, 180), (c[0] + dx, c[1] - 3), 2)


def _balustrade(s, o):
    """A thin wall in the ballroom: a gold-railed balustrade with little marble balusters."""
    pygame.draw.rect(s, (0, 0, 0), o.move(4, 7), border_radius=3)
    pygame.draw.rect(s, (226, 216, 196), o, border_radius=3)
    horiz = o.w >= o.h
    n = (o.w if horiz else o.h) // 16
    for k in range(n):
        if horiz:
            cx = o.left + 8 + k * 16
            pygame.draw.ellipse(s, (190, 178, 156), (cx - 4, o.top + 4, 8, o.h - 8))
        else:
            cy = o.top + 8 + k * 16
            pygame.draw.ellipse(s, (190, 178, 156), (o.left + 4, cy - 4, o.w - 8, 8))
    pygame.draw.rect(s, GOLD, o, 3, border_radius=3)


def room_bg(world, room):
    rng = random.Random(room.gx * 7919 + room.gy * 104729 + world.floor_idx * 977)
    s = pygame.Surface(world_size())  # the whole room (rooms grow past the screen on deeper floors)
    _curtains(s, rng)
    _walls(s, rng)
    _marble(s, rng, ROOM)
    if room.kind == "boss":  # red carpet from the south door to the middle
        carpet = pygame.Rect(ROOM.centerx - 46, ROOM.centery, 92, ROOM.bottom - ROOM.centery)
        pygame.draw.rect(s, (140, 16, 30), carpet)
        pygame.draw.rect(s, GOLD, carpet, 3)
    _rosette(s, ROOM.center, 118 if room.kind != "combat" else 92)
    lights = [(ROOM.left + ROOM.width * f, ROOM.top + ROOM.height * g) for f, g in ((0.25, 0.3), (0.75, 0.3),
                                                                                     (0.5, 0.72))]
    _chandelier_light(s, lights)
    shade = pygame.Surface((ROOM.width, 22), pygame.SRCALPHA)
    for i in range(22):
        pygame.draw.line(shade, (0, 0, 0, int(90 * (1 - i / 22))), (0, i), (ROOM.width, i))
    s.blit(shade, ROOM.topleft)
    pygame.draw.rect(s, GOLD_DARK, ROOM, 3)
    from . import roomart
    roomart.draw_pits(s, room, world)
    roomart.draw_walls(s, room, world)
    for o in [o for o in room.obstacles if o not in room.walls]:
        if min(o.w, o.h) <= 40:
            _balustrade(s, o)
        else:
            _table(s, o)
    if room.kind == "start":
        img = world.assets.font(30, True).render("THE BALL ROOM", True, (176, 160, 136))
        s.blit(img, img.get_rect(center=(ROOM.centerx, ROOM.centery + 150)))
    return s


def final_hall(assets):
    """Ali's final encounter, the calm 'before': the grand ballroom with ALLES inlaid in the rosette."""
    rng = random.Random(1685)  # Bach's birth year
    s = pygame.Surface((W, H))
    _curtains(s, rng)
    _walls(s, rng)
    _marble(s, rng, ROOM)
    carpet = pygame.Rect(ROOM.centerx - 52, ROOM.centery, 104, ROOM.bottom - ROOM.centery)
    pygame.draw.rect(s, (140, 16, 30), carpet)
    pygame.draw.rect(s, GOLD, carpet, 3)
    _rosette(s, ROOM.center, 160, "ALLES", assets.font(56, True))
    _chandelier_light(s, [ROOM.center, (ROOM.left + 220, ROOM.top + 150), (ROOM.right - 220, ROOM.top + 150)], 1.3)
    pygame.draw.rect(s, GOLD, ROOM, 3)
    return s


class BallroomFX:
    """Candle flicker on the chandelier light and slow golden motes drifting through it."""

    def __init__(self):
        self.t = 0.0
        self.motes = [[random.uniform(ROOM.left, ROOM.right), random.uniform(ROOM.top, ROOM.bottom),
                       random.uniform(-6, 6), random.uniform(-10, -3), random.random() * 6] for _ in range(36)]
        self._glow = None

    def draw(self, world, surf, off):
        self.t += 1 / 60
        if self._glow is None or self._glow.get_size() != world_size():
            g = pygame.Surface(world_size(), pygame.SRCALPHA)
            for (x, y) in [(ROOM.left + ROOM.width * f, ROOM.top + ROOM.height * gg)
                           for f, gg in ((0.25, 0.3), (0.75, 0.3), (0.5, 0.72))]:
                for i in range(8, 0, -1):
                    pygame.draw.circle(g, (255, 200, 120, 5), (int(x), int(y)), i * 22)
            self._glow = g
        self._glow.set_alpha(int(150 + 40 * math.sin(self.t * 7.3) * math.sin(self.t * 3.1)))
        surf.blit(self._glow, off)
        for m in self.motes:
            m[0] += m[2] / 60
            m[1] += m[3] / 60
            if m[1] < ROOM.top:
                m[0], m[1] = random.uniform(ROOM.left, ROOM.right), ROOM.bottom
            a = int(120 + 100 * math.sin(self.t * 2 + m[4]))
            pygame.draw.circle(surf, (255, 226, 150, a), (int(m[0] + off[0]), int(m[1] + off[1])), 1)
