"""Particles, floating numbers and screen shake."""
import math
import random
import pygame



SHAKE_MAX = 16.0         # px
PLAYER_SHAKE_MAX = 3.0   # px: the most your own effects can shake the screen

class Particle:
    __slots__ = ("pos", "vel", "life", "max_life", "color", "size", "drag", "grav")

    def __init__(self, pos, vel, life, color, size, drag=3.0, grav=0.0):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(vel)
        self.life = self.max_life = life
        self.color = color
        self.size = size
        self.drag = drag
        self.grav = grav


class FloatText:
    __slots__ = ("pos", "text", "color", "life", "size")

    def __init__(self, pos, text, color, size=22, life=0.8):
        self.pos = pygame.Vector2(pos)
        self.text = text
        self.color = color
        self.life = life
        self.size = size


NUKE_LIFE = 4.6  # s the mushroom cloud stays up


def _lerp(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def _nuke_layout(seed):
    """The puffs of one mushroom cloud, in units of the cloud's size: (x, y, r) for the stem (bottom to top) and the
    cap (back to front), fixed per cloud so it billows instead of flickering."""
    rng = random.Random(seed)
    stem = []
    for i in range(24):
        f = i / 23
        stem.append((rng.uniform(-0.025, 0.025) + 0.03 * math.sin(f * 7), f,
                     0.075 + 0.09 * (1 - f) ** 4 + rng.uniform(-0.01, 0.01)))
    cap = []
    for i in range(34):
        a = rng.uniform(0, math.tau)
        d = rng.uniform(0.15, 1.0) ** 0.6
        x, y = math.cos(a) * d * 0.95, math.sin(a) * d * 0.42 - 0.05
        cap.append((x, y, rng.uniform(0.20, 0.32) * (1.15 - 0.3 * d)))
    for i in range(10):  # the rolling rim under the cap
        a = math.pi * (i + rng.uniform(-0.3, 0.3)) / 9
        cap.append((math.cos(a) * 0.9, 0.26 + math.sin(a) * 0.1 + rng.uniform(-0.04, 0.04), rng.uniform(0.13, 0.24)))
    cap.sort(key=lambda p: p[1])
    return stem, cap


def _puff(s, col, x, y, r):
    """One round cloud puff: a darker underside, the puff, a lit top-left."""
    r = max(2, int(r))
    pygame.draw.circle(s, _lerp(col, (40, 30, 26), 0.35), (int(x + r * 0.12), int(y + r * 0.16)), r)
    pygame.draw.circle(s, col, (int(x), int(y)), r)
    pygame.draw.circle(s, _lerp(col, (255, 248, 236), 0.28), (int(x - r * 0.25), int(y - r * 0.28)), int(r * 0.55))


def draw_nuke(surf, n, ox, oy):
    """A nuclear mushroom cloud standing on n's ground point: the fireball, a stem rising and narrowing, the cap
    rolling out on top (glowing orange while it is hot, then dusty grey-brown), a pale condensation ring around the
    stem and a base surge of dust spreading over the ground. It all fades out at the end."""
    pos, t, sc, lay = n[0], n[1], n[3], n[4]
    stem, cap = lay
    rise = 1 - (1 - min(1.0, t / 2.0)) ** 3            # how far it has climbed
    heat = max(0.0, 1 - t / 1.6)                        # glowing -> smoke
    fade = max(0.0, min(1.0, (NUKE_LIFE - t) / 1.4))
    H = 330 * sc * (0.25 + 0.75 * rise)                 # stem height
    CW = 150 * sc * (0.35 + 0.65 * rise)                # cap half-width
    w, h = int(620 * sc), int(620 * sc)
    gx, gy = w // 2, h - int(90 * sc)                   # the ground point on the work surface
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    smoke, dark, fire, core = (176, 150, 128), (120, 98, 84), (255, 150, 60), (255, 236, 170)
    # base surge: a flat ring of dust rolling out over the ground
    br = 280 * sc * (1 - (1 - min(1.0, t / 1.8)) ** 2)
    if br > 8:
        rect = pygame.Rect(0, 0, int(br * 2), int(br * 0.5)).move(gx - int(br), gy - int(br * 0.25))
        pygame.draw.ellipse(s, (*_lerp(smoke, (200, 180, 160), 0.3), 150), rect)
        pygame.draw.ellipse(s, (*_lerp(dark, fire, heat), 190), rect.inflate(-br * 0.7, -br * 0.18))
    # the fireball where it went off
    if t < 0.9:
        k = t / 0.9
        fr = int(110 * sc * (0.4 + 0.6 * k))
        pygame.draw.circle(s, _lerp(fire, dark, k), (gx, gy - fr // 2), fr)
        pygame.draw.circle(s, _lerp(core, fire, k), (gx, gy - fr // 2), int(fr * 0.6))
    # the stem
    for x, f, r in stem:
        y = gy - f * H
        col = _lerp(_lerp(dark, smoke, f), fire, heat * (1 - f * 0.5))
        _puff(s, col, gx + x * 300 * sc, y, r * 300 * sc * (0.6 + 0.4 * rise))
    # the condensation ring round the stem
    if t > 0.7:
        k = min(1.0, (t - 0.7) / 0.8)
        rr = CW * (1.05 + 0.45 * k)
        ry = gy - H * 0.55
        a = int(200 * min(1.0, (t - 0.7) / 0.3) * max(0.0, min(1.0, (3.6 - t) / 1.2)))
        if a > 0:
            rect = pygame.Rect(0, 0, int(rr * 2), int(rr * 0.22)).move(gx - int(rr), int(ry - rr * 0.11))
            pygame.draw.ellipse(s, (232, 228, 222, a), rect)
            pygame.draw.ellipse(s, (250, 250, 248, a), rect.inflate(-rr * 0.3, -rr * 0.1))
    # the cap
    cy = gy - H
    for x, y, r in cap:
        glow = heat * max(0.0, 1 - abs(x) * 0.8) * (1.2 if y > 0 else 0.7)  # hottest low in the middle
        col = _lerp(_lerp(smoke, dark, max(0.0, y) * 1.6), fire, min(1.0, glow))
        _puff(s, col, gx + x * CW, cy + y * CW, r * CW * 1.05)
    if heat > 0.05:  # the hot core showing through
        pygame.draw.circle(s, _lerp(fire, core, heat), (gx, int(cy + CW * 0.14)), int(CW * 0.3 * heat))
    s.set_alpha(int(235 * fade))
    surf.blit(s, (int(pos[0] + ox - gx), int(pos[1] + oy - gy)))


class FX:
    def __init__(self, assets):
        self.assets = assets
        self.particles = []
        self.texts = []
        self.rings = []  # [pos, radius, max_radius, life, max_life, color]
        self.nukes = []  # [pos, age, life, scale, layout]: Glup's mushroom clouds
        self.shake = 0.0
        self.record = None          # host: list that collects events for clients
        self.shake_enabled = True
        self.numbers_enabled = True

    def clear(self):
        self.particles.clear()
        self.texts.clear()
        self.rings.clear()
        self.nukes.clear()

    def burst(self, pos, color, n=10, speed=220, life=0.5, size=4, grav=0.0):
        if self.muted:  # happening in another player's room
            return
        if self.record is not None:
            self.record.append(("b", int(pos[0]), int(pos[1]), list(color), n, int(speed), round(life, 2), size))
        if len(self.particles) > 900:
            n = max(1, n // 4)
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(0.3, 1.0) * speed
            self.particles.append(Particle(pos, (math.cos(a) * s, math.sin(a) * s),
                                           random.uniform(0.5, 1.0) * life, color,
                                           random.uniform(0.6, 1.2) * size, grav=grav))

    def trail(self, pos, color, size=3, life=0.25):
        if self.muted:  # happening in another player's room
            return
        if self.record is not None and len(self.record) < 400:
            self.record.append(("t", int(pos[0]), int(pos[1]), list(color), size, round(life, 2)))
        if len(self.particles) < 900:
            self.particles.append(Particle(pos, (random.uniform(-20, 20), random.uniform(-20, 20)),
                                           life, color, size, drag=1.0))

    def ring(self, pos, radius, color, life=0.35):
        if self.muted:  # happening in another player's room
            return
        if self.record is not None:
            self.record.append(("r", int(pos[0]), int(pos[1]), int(radius), list(color), round(life, 2)))
        self.rings.append([pygame.Vector2(pos), 4.0, radius, life, life, color])

    def nuke(self, pos, scale=1.0):
        """A mushroom cloud standing at pos (scale 1 = about 660 px tall at the end)."""
        if self.muted:
            return
        if self.record is not None:
            self.record.append(("n", int(pos[0]), int(pos[1]), round(scale, 2)))
        if len(self.nukes) < 4:
            self.nukes.append([pygame.Vector2(pos), 0.0, NUKE_LIFE, scale, _nuke_layout(random.randrange(1 << 30))])

    def text(self, pos, text, color=(255, 255, 255), size=22, life=0.8, dmg=False):
        if self.muted:  # happening in another player's room
            return
        if self.record is not None:
            self.record.append(("x", int(pos[0]), int(pos[1]), str(text), list(color), size, round(life, 2), dmg))
        if dmg and not self.numbers_enabled:
            return
        if len(self.texts) < 120:
            p = pygame.Vector2(pos) + (random.uniform(-10, 10), random.uniform(-6, 6))
            self.texts.append(FloatText(p, text, color, size, life))

    muted = False

    def add_shake(self, amount, player=False):
        """player=True: caused by your own explosions / heavy shots, a small nudge that never builds up (a build full
        of bombs used to keep the screen at full shake). Anything else: a stronger shake replaces a weaker one
        instead of adding to it, so many hits in a row don't stack into an earthquake."""
        if self.record is not None:
            self.record.append(("s", round(amount, 1), 1) if player else ("s", round(amount, 1)))
        if not self.shake_enabled or self.muted:
            return
        if player:
            if self.shake < PLAYER_SHAKE_MAX:
                self.shake = min(PLAYER_SHAKE_MAX, max(self.shake, amount * 0.4))
            return
        self.shake = min(SHAKE_MAX, max(self.shake, amount) + 0.2 * min(self.shake, amount))

    def replay(self, ev):
        """Client side: re-create an effect recorded by the host."""
        k = ev[0]
        if k == "b":
            self.burst((ev[1], ev[2]), tuple(ev[3]), ev[4], ev[5], ev[6], ev[7])
        elif k == "t":
            self.trail((ev[1], ev[2]), tuple(ev[3]), ev[4], ev[5])
        elif k == "r":
            self.ring((ev[1], ev[2]), ev[3], tuple(ev[4]), ev[5])
        elif k == "x":
            self.text((ev[1], ev[2]), ev[3], tuple(ev[4]), ev[5], ev[6], ev[7])
        elif k == "n":
            self.nuke((ev[1], ev[2]), ev[3])
        elif k == "s":
            self.add_shake(ev[1], player=len(ev) > 2 and bool(ev[2]))

    def offset(self):
        if self.shake <= 0.2:
            return (0, 0)
        return (random.uniform(-self.shake, self.shake), random.uniform(-self.shake, self.shake))

    def update(self, dt):
        self.shake = max(0.0, self.shake - dt * 40)
        keep = []
        for p in self.particles:
            p.life -= dt
            if p.life > 0:
                p.vel *= max(0.0, 1 - p.drag * dt)
                p.vel.y += p.grav * dt
                p.pos += p.vel * dt
                keep.append(p)
        self.particles = keep
        keep = []
        for t in self.texts:
            t.life -= dt
            t.pos.y -= 40 * dt
            if t.life > 0:
                keep.append(t)
        self.texts = keep
        keep = []
        for r in self.rings:
            r[3] -= dt
            if r[3] > 0:
                r[1] = r[2] * (1 - r[3] / r[4])
                keep.append(r)
        self.rings = keep
        for n in self.nukes:
            n[1] += dt
        self.nukes = [n for n in self.nukes if n[1] < n[2]]

    def draw_world(self, surf, off):
        ox, oy = off
        for p in self.particles:
            k = p.life / p.max_life
            sz = max(1, int(p.size * (0.4 + 0.6 * k)))
            pygame.draw.circle(surf, p.color, (int(p.pos.x + ox), int(p.pos.y + oy)), sz)
        for r in self.rings:
            k = r[3] / r[4]
            w = max(1, int(5 * k))
            if r[1] > w:
                pygame.draw.circle(surf, r[5], (int(r[0].x + ox), int(r[0].y + oy)), int(r[1]), w)
        for n in self.nukes:
            draw_nuke(surf, n, ox, oy)

    def draw_texts(self, surf, off):
        ox, oy = off
        for t in self.texts:
            f = self.assets.font(t.size, True)
            img = f.render(t.text, True, t.color)
            sh = f.render(t.text, True, (0, 0, 0))
            x, y = int(t.pos.x + ox - img.get_width() / 2), int(t.pos.y + oy)
            surf.blit(sh, (x + 2, y + 2))
            surf.blit(img, (x, y))
