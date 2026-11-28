"""THE VOID - floor art inspired by NULLSCAPE (Roblox).

Floating neon-edged tiles over an endless black void, per-room colour palettes (taken from the NULLSCAPE wiki's
"Palettes" page), cracked hollow tiles, Celestial-style pylons with pink beams, jump-pad rings, thorny gothic
edges, glitch text, and animated background lightning. (No gifts - deliberately left out.)
"""
import math
import random
import pygame
from .settings import world_size, W, H, ROOM, ROOM_OUTER

# NULLSCAPE palette colours (wiki: Palettes)
PALETTES = {
    "Weird": (0x97, 0x2F, 0x97), "Cyan": (0x0A, 0xCE, 0xCE), "Weird3": (0x4C, 0x4C, 0xDB),
    "Pink": (0xCE, 0x0A, 0xCE), "Mid1": (0x7E, 0x27, 0xD4), "Weird2": (0xB9, 0x14, 0xB9),
    "Green": (0x4C, 0xDB, 0x4C), "Yellow": (0xE4, 0xC8, 0x08), "Red": (0xDB, 0x4C, 0x4C),
    "Early": (0x14, 0xB9, 0xB9), "Early2": (0xB9, 0xB9, 0x14), "Early3": (0x5C, 0x92, 0x5C),
    "End1": (0x6C, 0x6C, 0x6C),
}
# the void leans purple/pink most of the time
WEIGHTS = {"Weird": 4, "Pink": 4, "Mid1": 4, "Weird2": 3, "Weird3": 3, "Cyan": 2, "Early": 1, "Red": 1,
           "Green": 1, "Yellow": 1, "Early2": 1, "Early3": 1, "End1": 1}
GLITCH_WORDS = ["NULL", "nil", "<o>", "VOID", "ERR", "¿escape?", "dɘlusion", "0x00", "REMAIN", "WATCHING"]


def palette_for(room, floor_idx):
    if getattr(room, "palette", None) is None:
        rng = random.Random(room.gx * 9173 + room.gy * 3571 + floor_idx * 131)
        names = list(WEIGHTS)
        room.palette = rng.choices(names, [WEIGHTS[n] for n in names])[0]
    return PALETTES[room.palette]


def _mix(c, k, base=(0, 0, 0)):
    return tuple(int(base[i] + (c[i] - base[i]) * k) for i in range(3))


def room_bg(world, room):
    col = palette_for(room, world.floor_idx)
    rng = random.Random(room.gx * 7919 + room.gy * 104729 + world.floor_idx * 977)
    WW, WH = world_size()  # the whole room (rooms grow past the screen on deeper floors)
    s = pygame.Surface((WW, WH))
    s.fill((4, 1, 8))
    # deep-space gradient + far stars
    glow = pygame.Surface((WW, WH), pygame.SRCALPHA)
    for i in range(18, 0, -1):
        pygame.draw.circle(glow, (*_mix(col, 0.25), 7), ROOM.center, i * 46)
    s.blit(glow, (0, 0))
    for _ in range(int(240 * WW * WH / (W * H))):
        x, y = rng.randrange(WW), rng.randrange(WH)
        c = rng.randint(60, 200)
        s.fill((c, c, min(255, c + 30)), (x, y, 1 if rng.random() < 0.8 else 2, 1))
    # distant floating islands / debris beyond the walls
    for _ in range(26):
        w = rng.randint(14, 46)
        x, y = rng.randrange(WW), rng.choice([rng.randrange(0, ROOM_OUTER.top + 30),
                                              rng.randrange(ROOM_OUTER.bottom - 30, WH),
                                              rng.randrange(WH)])
        r = pygame.Rect(x, y, w, w // 2)
        if r.colliderect(ROOM.inflate(-10, -10)):
            continue
        pygame.draw.rect(s, (10, 4, 16), r)
        pygame.draw.rect(s, _mix(col, 0.35), r, 1)
    # thorny edge ring where the walls would be
    edge = _mix(col, 0.55)
    dark = (12, 4, 20)
    pygame.draw.rect(s, dark, ROOM.inflate(18, 18), border_radius=6)
    pygame.draw.rect(s, edge, ROOM.inflate(18, 18), 3, border_radius=6)
    for side in range(4):
        n = 26 if side < 2 else 14
        for i in range(n):
            f = (i + rng.random() * 0.6) / n
            h = rng.randint(8, 22)
            if side == 0:
                bx, by, dx, dy = ROOM.x + f * ROOM.w, ROOM.y - 9, 0, -1
            elif side == 1:
                bx, by, dx, dy = ROOM.x + f * ROOM.w, ROOM.bottom + 9, 0, 1
            elif side == 2:
                bx, by, dx, dy = ROOM.x - 9, ROOM.y + f * ROOM.h, -1, 0
            else:
                bx, by, dx, dy = ROOM.right + 9, ROOM.y + f * ROOM.h, 1, 0
            px, py = -dy, dx
            pts = [(bx + px * 5, by + py * 5), (bx - px * 5, by - py * 5), (bx + dx * h, by + dy * h)]
            pygame.draw.polygon(s, dark, pts)
            pygame.draw.lines(s, edge, False, pts[1:] + pts[:1], 1)
    # floating floor tiles
    tile = 58
    gap = 4
    hollow = set()
    for _ in range(rng.randint(2, 6)):
        hollow.add((rng.randrange(0, ROOM.w // tile + 1), rng.randrange(0, ROOM.h // tile + 1)))
    edge_c = col
    for ty_i, ty in enumerate(range(ROOM.top, ROOM.bottom, tile)):
        for tx_i, tx in enumerate(range(ROOM.left, ROOM.right, tile)):
            r = pygame.Rect(tx + gap // 2, ty + gap // 2, min(tile, ROOM.right - tx) - gap, min(tile, ROOM.bottom - ty) - gap)
            if r.w < 6 or r.h < 6:
                continue
            shade = rng.randint(-3, 3)
            base = (14 + shade, 7 + shade, 22 + shade)
            pygame.draw.rect(s, base, r)
            # inner panel + neon rim (NULLSCAPE tiles glow in the palette colour)
            pygame.draw.rect(s, _mix(edge_c, 0.12, base), r.inflate(-12, -12))
            pygame.draw.rect(s, _mix(edge_c, 0.85), r, 1)
            pygame.draw.line(s, _mix(edge_c, 0.5), r.topleft, (r.right - 1, r.top))
            if (tx_i, ty_i) in hollow:  # damaged "hollow" tile: dark with glowing cracks
                pygame.draw.rect(s, (6, 2, 10), r.inflate(-4, -4))
                cx, cy = r.center
                for _k in range(5):
                    a = rng.uniform(0, math.tau)
                    L = rng.uniform(8, r.w / 2)
                    pygame.draw.line(s, _mix(edge_c, 0.9), (cx, cy), (cx + math.cos(a) * L, cy + math.sin(a) * L), 1)
    pygame.draw.rect(s, (0, 0, 0), ROOM, 2)
    # floor glyphs: faint glitch text
    f = world.assets.font(26, True)
    for _ in range(rng.randint(1, 3)):
        word = rng.choice(GLITCH_WORDS)
        img = f.render(word, True, _mix(edge_c, 0.25, (14, 7, 22)))
        s.blit(img, (rng.randint(ROOM.x + 20, ROOM.right - 120), rng.randint(ROOM.y + 20, ROOM.bottom - 40)))
    # jump-pad rings (decor)
    for _ in range(rng.randint(0, 2)):
        x, y = rng.randint(ROOM.x + 60, ROOM.right - 60), rng.randint(ROOM.y + 60, ROOM.bottom - 60)
        if abs(x - ROOM.centerx) < 120 and abs(y - ROOM.centery) < 90:
            continue
        pygame.draw.circle(s, (40, 10, 60), (x, y), 22)
        pygame.draw.circle(s, (180, 80, 255), (x, y), 22, 3)
        pygame.draw.circle(s, (180, 80, 255), (x, y), 12, 2)
        pygame.draw.polygon(s, (230, 160, 255), [(x, y - 7), (x - 6, y + 4), (x + 6, y + 4)])
    from . import roomart
    roomart.draw_pits(s, room, world)
    roomart.draw_walls(s, room, world)
    # obstacles become floating monoliths
    for o in [o for o in room.obstacles if o not in room.walls]:
        pygame.draw.rect(s, (0, 0, 0), o.move(5, 9))
        pygame.draw.rect(s, (10, 4, 18), o)
        pygame.draw.rect(s, _mix(edge_c, 0.9), o, 2)
        pygame.draw.line(s, _mix(edge_c, 0.5), (o.x + 4, o.y + 4), (o.right - 5, o.bottom - 5), 1)
        pygame.draw.line(s, _mix(edge_c, 0.5), (o.right - 5, o.y + 4), (o.x + 4, o.bottom - 5), 1)
    # Celestial-style pylons in the corners of special rooms (black with a pink outline)
    if room.kind in ("boss", "shrine", "treasure", "start"):
        for (px, py) in ((ROOM.x + 46, ROOM.y + 60), (ROOM.right - 46, ROOM.y + 60)):
            pts = [(px, py - 40), (px + 14, py), (px, py + 26), (px - 14, py)]
            pygame.draw.polygon(s, (6, 0, 10), pts)
            pygame.draw.polygon(s, (255, 90, 200), pts, 2)
    if room.kind == "start" and world.floor_idx >= 0:
        img = world.assets.font(30, True).render("THE VOID", True, _mix(edge_c, 0.45, (14, 7, 22)))
        s.blit(img, img.get_rect(center=(ROOM.centerx, ROOM.centery + 150)))
    return s


class VoidFX:
    """Per-frame ambience: rising void particles, lightning in the skybox, glitch slices, pylon beams."""

    def __init__(self):
        self.parts = []
        self.bolt = None
        self.bolt_t = random.uniform(2, 5)
        self.glitch_t = random.uniform(3, 8)
        self.last = pygame.time.get_ticks() / 1000

    def draw(self, world, surf, off):
        now = pygame.time.get_ticks() / 1000
        dt = min(0.05, now - self.last)
        self.last = now
        room = world.room
        col = palette_for(room, world.floor_idx)
        # rising squares
        if random.random() < dt * 14:
            self.parts.append([random.uniform(ROOM.x, ROOM.right), ROOM.bottom + 6, random.uniform(14, 40),
                               random.uniform(2, 5), random.uniform(2.5, 5.0)])
        keep = []
        for p in self.parts:
            p[1] -= p[2] * dt
            p[4] -= dt
            if p[4] > 0 and p[1] > ROOM.y - 30:
                keep.append(p)
                a = int(160 * min(1.0, p[4] / 1.5))
                sz = int(p[3])
                sq = pygame.Surface((sz, sz), pygame.SRCALPHA)
                sq.fill((*col, a))
                surf.blit(sq, (p[0] + off[0], p[1] + off[1]))
        self.parts = keep[-160:]
        # pylon beams (pink light) in special rooms
        if room.kind in ("boss", "shrine", "treasure", "start"):
            beam = pygame.Surface((10, ROOM.y + 30), pygame.SRCALPHA)
            a = int(70 + 50 * math.sin(now * 3))
            beam.fill((255, 90, 200, a))
            for px in (ROOM.x + 46, ROOM.right - 46):
                surf.blit(beam, (px - 5 + off[0], 0))
        # lightning in the skybox (outside the floor)
        self.bolt_t -= dt
        if self.bolt_t <= 0:
            self.bolt_t = random.uniform(2.5, 7.0)
            x = random.choice([random.uniform(0, ROOM.x - 10), random.uniform(ROOM.right + 10, W),
                               random.uniform(0, W)])
            pts = [(x, 0)]
            y = 0
            while y < (ROOM.y if random.random() < 0.5 else H):
                y += random.uniform(18, 40)
                x += random.uniform(-26, 26)
                pts.append((x, y))
            self.bolt = [pts, 0.22]
        if self.bolt:
            pts, t = self.bolt
            self.bolt[1] -= dt
            if self.bolt[1] <= 0:
                self.bolt = None
            else:
                c = _mix(col, 0.6, (255, 255, 255))
                pygame.draw.lines(surf, c, False, pts, 3)
                pygame.draw.lines(surf, (255, 255, 255), False, pts, 1)
                if t > 0.17:
                    fl = pygame.Surface((W, H), pygame.SRCALPHA)
                    fl.fill((*col, 22))
                    surf.blit(fl, (0, 0))
        # occasional glitch slice
        self.glitch_t -= dt
        if self.glitch_t <= 0:
            self.glitch_t = random.uniform(3, 9)
            self.glitch_left = 0.12
        if getattr(self, "glitch_left", 0) > 0:
            self.glitch_left -= dt
            for _ in range(3):
                y = random.randint(0, H - 20)
                h = random.randint(4, 16)
                band = surf.subsurface((0, y, W, h)).copy()
                surf.blit(band, (random.randint(-14, 14), y))
