"""Particles, light, smoke, floating numbers and screen shake.

Every effect in the game goes through a few primitives here (burst, trail, ring, flash, smoke, text), so how they
look is decided in one place, and co-op clients replay the same primitives from the host's record:
  particles  a hot core (white-ish when new, cooling to its colour) in a soft halo; fast ones are drawn as sparks
             (a streak along their flight)
  rings      a shockwave: a soft band and a bright edge, with a flash of light inside when it starts
  flash      a burst of light (explosions, kills, muzzle flashes) that fades in a blink
  smoke      soft puffs that drift, grow and thin out
  texts      damage numbers and callouts: they pop in, arc up and fade out (crits bigger, with a wobble)
  burn marks where a laser hits a wall: glowing hot in the laser's colour, cooling to a dark scorch that stays a
             while (drawn under everything, over the floor and walls)
glow=False (Settings > Game > Glow effects) drops the halos, flashes and smoke for slow PCs."""
import math
import random
import pygame


SHAKE_MAX = 16.0         # px
PLAYER_SHAKE_MAX = 3.0   # px: the most your own effects can shake the screen
MAX_PARTICLES = 900
SPARK_SPEED = 150.0      # px/s: faster particles are drawn as streaks
HALO_UNDER = 520         # with more particles than this the halos are skipped (keeps big fights smooth)
MAX_MARKS = 500          # burn marks kept (the oldest go first)
MARK_LIFE = 45.0         # s a burn mark stays
MARK_FADE = 8.0          # ... the last of them fading out
MARK_HOT = 2.2           # s it glows before it has cooled
GLOW = True              # the setting, for what draws outside FX (the muzzle flash)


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
    __slots__ = ("pos", "text", "color", "life", "max_life", "size", "vx", "vy", "big")

    def __init__(self, pos, text, color, size=22, life=0.8):
        self.pos = pygame.Vector2(pos)
        self.text = text
        self.color = color
        self.life = self.max_life = life
        self.size = size
        self.vx = random.uniform(-35, 35)
        self.vy = -150.0 if size >= 24 else -115.0
        self.big = size >= 26


# ------------------------------------------------------------------ cached sprites
_HALO = {}   # (r, g, b, radius) -> soft round glow (per-pixel alpha), blitted with a surface alpha
_PUFF = {}   # (shade, radius) -> soft smoke puff
_TEXT = {}   # (text, colour, size) -> (text, shadow)


def _q(c):
    return (c[0] & 0xF0 | 8, c[1] & 0xF0 | 8, c[2] & 0xF0 | 8)


def _size_step(r, lo, hi):
    """Sizes rounded to about 10% steps (2 px when small), so a handful of cached sprites serve every size."""
    r = max(lo, min(hi, int(r)))
    if r <= 16:
        return r // 2 * 2 or 2
    step = max(2, int(r * 0.1) // 2 * 2)
    return r // step * step


def halo(color, radius):
    """A round glow, brightest in the middle, fading to nothing at the edge (cached; radius rounded to 2 px)."""
    radius = _size_step(radius, 2, 400)
    col = _q(color)
    key = (*col, radius)
    s = _HALO.get(key)
    if s is None:
        if len(_HALO) > 500:
            _HALO.clear()
        s = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        steps = min(radius, 24)
        for i in range(steps, 0, -1):
            k = i / steps
            a = int(255 * (1 - k) ** 1.7)
            pygame.draw.circle(s, (*col, a), (radius, radius), max(1, int(radius * k)))
        _HALO[key] = s
    return s


def puff(shade, radius):
    radius = _size_step(radius, 3, 200)
    key = (shade, radius)
    s = _PUFF.get(key)
    if s is None:
        if len(_PUFF) > 300:
            _PUFF.clear()
        s = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        steps = min(radius, 14)
        for i in range(steps, 0, -1):
            k = i / steps
            pygame.draw.circle(s, (*shade, int(230 * (1 - k * k))), (radius, radius), max(1, int(radius * k)))
        _PUFF[key] = s
    return s


_SCORCH = {}


def scorch(radius, seed):
    """A charred blotch: a few overlapping soft dark patches (cached by size and one of 6 shapes)."""
    radius = _size_step(radius, 4, 90)
    key = (radius, seed % 6)
    s = _SCORCH.get(key)
    if s is None:
        rnd = random.Random(key[1] * 7919 + radius)
        size = radius * 2
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        for _ in range(5):
            r = radius * rnd.uniform(0.35, 0.6)
            cx = radius + rnd.uniform(-0.35, 0.35) * radius
            cy = radius + rnd.uniform(-0.35, 0.35) * radius
            blob = puff((22, 16, 14), r)
            s.blit(blob, (cx - blob.get_width() / 2, cy - blob.get_height() / 2))
        core = puff((8, 6, 6), radius * 0.4)
        s.blit(core, (radius - core.get_width() / 2, radius - core.get_height() / 2))
        _SCORCH[key] = s
    return s


def _hot(color, k):
    """A particle's colour: near white when it is new (k = 1), its own colour as it cools."""
    w = 0.6 * k * k
    return (int(color[0] + (255 - color[0]) * w), int(color[1] + (255 - color[1]) * w),
            int(color[2] + (255 - color[2]) * w))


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
        self.rings = []    # [pos, radius, max_radius, life, max_life, color]
        self.flashes = []  # [pos, radius, life, max_life, color]
        self.smokes = []   # [pos, vel, life, max_life, radius, shade]
        self.nukes = []    # [pos, age, life, scale, layout]: Glup's mushroom clouds
        self.marks = []    # [pos, radius, age, color, seed, since_sent]: lasers' burn marks on walls
        self.corpses = []  # [pos, sprite, height, flip, age, life, dir, boss]: enemies dying
        self.shake = 0.0
        self.record = None          # host: list that collects events for clients
        self.shake_enabled = True
        self.numbers_enabled = True
        self.glow = True            # halos, light flashes and smoke (Settings > Game > Glow effects)

    def clear(self):
        self.particles.clear()
        self.texts.clear()
        self.rings.clear()
        self.flashes.clear()
        self.smokes.clear()
        self.nukes.clear()
        self.marks.clear()
        self.corpses.clear()

    def apply_settings(self, settings):
        """Screen shake, damage numbers and glow from the player's settings (host, solo and clients alike)."""
        self.shake_enabled = settings.get("screen_shake", True)
        self.numbers_enabled = settings.get("damage_numbers", True)
        global GLOW
        self.glow = GLOW = settings.get("glow_effects", True)

    def burst(self, pos, color, n=10, speed=220, life=0.5, size=4, grav=0.0):
        if self.muted:  # happening in another player's room
            return
        if self.record is not None:
            self.record.append(("b", int(pos[0]), int(pos[1]), list(color), n, int(speed), round(life, 2), size))
        if len(self.particles) > MAX_PARTICLES:
            n = max(1, n // 4)
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(0.3, 1.0) * speed
            if random.random() < 0.3:  # a few fly further and faster: sparks
                s *= 1.5
            self.particles.append(Particle(pos, (math.cos(a) * s, math.sin(a) * s),
                                           random.uniform(0.5, 1.0) * life, color,
                                           random.uniform(0.6, 1.2) * size, grav=grav))
        if n >= 6 and size >= 3 and self.glow:  # a bigger burst lights up for a moment
            self._flash(pos, min(90, 10 + speed * 0.12 + size * 4), color, 0.12)

    def trail(self, pos, color, size=3, life=0.25):
        if self.muted:  # happening in another player's room
            return
        if self.record is not None and len(self.record) < 400:
            self.record.append(("t", int(pos[0]), int(pos[1]), list(color), size, round(life, 2)))
        if len(self.particles) < MAX_PARTICLES:
            self.particles.append(Particle(pos, (random.uniform(-20, 20), random.uniform(-20, 20)),
                                           life, color, size, drag=1.0))

    def ring(self, pos, radius, color, life=0.35):
        if self.muted:  # happening in another player's room
            return
        if self.record is not None:
            self.record.append(("r", int(pos[0]), int(pos[1]), int(radius), list(color), round(life, 2)))
        self.rings.append([pygame.Vector2(pos), 4.0, radius, life, life, color])

    def flash(self, pos, radius, color=(255, 240, 200), life=0.16):
        """A burst of light: explosions, kills, muzzle flashes."""
        if self.muted:
            return
        if self.record is not None:
            self.record.append(("f", int(pos[0]), int(pos[1]), int(radius), list(color), round(life, 2)))
        self._flash(pos, radius, color, life)

    def _flash(self, pos, radius, color, life):
        if self.glow and len(self.flashes) < 24:
            self.flashes.append([pygame.Vector2(pos), radius, life, life, color])

    def smoke(self, pos, n=6, radius=26, shade=(70, 66, 74), life=1.1, spread=40):
        """Soft puffs that drift up a little, grow and thin out."""
        if self.muted:
            return
        if self.record is not None:
            self.record.append(("m", int(pos[0]), int(pos[1]), n, int(radius), list(shade), round(life, 2),
                                int(spread)))
        if not self.glow or len(self.smokes) > 160:
            return
        for _ in range(n):
            a = random.uniform(0, math.tau)
            d = random.uniform(0, spread)
            p = pygame.Vector2(pos[0] + math.cos(a) * d, pos[1] + math.sin(a) * d)
            v = pygame.Vector2(math.cos(a) * random.uniform(10, 50), math.sin(a) * random.uniform(10, 40) - 22)
            L = random.uniform(0.7, 1.0) * life
            self.smokes.append([p, v, L, L, radius * random.uniform(0.7, 1.2), shade])

    def burn(self, pos, radius, color):
        """A laser burning a wall at pos. A spot that is already burning there just stays hot (a laser held on a
        wall doesn't pile up marks); a moved one leaves a new mark."""
        if self.muted:
            return
        for m in self.marks[-40:]:
            if m[0].distance_squared_to(pos) < (radius * 0.55) ** 2:
                m[2] = min(m[2], 0.0)
                m[1] = max(m[1], radius)
                if self.record is not None and m[5] > 0.5:  # still burning: co-op clients keep it hot too
                    m[5] = 0.0
                    self.record.append(("w", int(m[0].x), int(m[0].y), int(m[1]), list(color)))
                return
        if self.record is not None:
            self.record.append(("w", int(pos[0]), int(pos[1]), int(radius), list(color)))
        self.marks.append([pygame.Vector2(pos), radius, 0.0, color, random.randrange(1 << 16), 0.0])
        if len(self.marks) > MAX_MARKS:
            del self.marks[0]

    def corpse(self, pos, sprite, height, flip=False, away=0.0, boss=False):
        """An enemy dying: a white flash, then it tips over away from the hit (away: radians), squashes and fades."""
        if self.muted or not sprite:
            return
        if self.record is not None:
            self.record.append(("c", int(pos[0]), int(pos[1]), str(sprite), int(height), int(bool(flip)),
                                round(away, 2), int(bool(boss))))
        if len(self.corpses) < 40:
            self.corpses.append([pygame.Vector2(pos), sprite, height, flip, 0.0, 0.95 if boss else 0.45, away,
                                 boss])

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
            self.texts.append(FloatText(p, text, color, size, max(life, 0.55)))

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
        elif k == "f":
            self.flash((ev[1], ev[2]), ev[3], tuple(ev[4]), ev[5])
        elif k == "m":
            self.smoke((ev[1], ev[2]), ev[3], ev[4], tuple(ev[5]), ev[6], ev[7])
        elif k == "x":
            self.text((ev[1], ev[2]), ev[3], tuple(ev[4]), ev[5], ev[6], ev[7])
        elif k == "n":
            self.nuke((ev[1], ev[2]), ev[3])
        elif k == "c":
            self.corpse((ev[1], ev[2]), ev[3], ev[4], bool(ev[5]), ev[6], bool(ev[7]))
        elif k == "w":
            self.burn(pygame.Vector2(ev[1], ev[2]), ev[3], tuple(ev[4]))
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
            t.vy += 330 * dt          # the arc: up fast, then hanging
            t.vx *= max(0.0, 1 - 3 * dt)
            t.pos.x += t.vx * dt
            t.pos.y += max(-200.0, min(25.0, t.vy)) * dt
            if t.life > 0:
                keep.append(t)
        self.texts = keep
        keep = []
        for r in self.rings:
            r[3] -= dt
            if r[3] > 0:
                k = 1 - r[3] / r[4]
                r[1] = r[2] * (1 - (1 - k) ** 2.2)  # fast out, slowing at the end (a shockwave)
                keep.append(r)
        self.rings = keep
        for f in self.flashes:
            f[2] -= dt
        self.flashes = [f for f in self.flashes if f[2] > 0]
        keep = []
        for s in self.smokes:
            s[2] -= dt
            if s[2] > 0:
                s[1] *= max(0.0, 1 - 1.6 * dt)
                s[0] += s[1] * dt
                keep.append(s)
        self.smokes = keep
        for n in self.nukes:
            n[1] += dt
        self.nukes = [n for n in self.nukes if n[1] < n[2]]
        if self.corpses:
            for c in self.corpses:
                c[4] += dt
            self.corpses = [c for c in self.corpses if c[4] < c[5]]
        if self.marks:
            for m in self.marks:
                m[2] += dt
                m[5] += dt
            if self.marks[0][2] > MARK_LIFE:
                self.marks = [m for m in self.marks if m[2] <= MARK_LIFE]

    # ------------------------------------------------------------------ drawing
    def draw_marks(self, surf, off, vis=None):
        """Burn marks (under everything else): the scorch, and while it is fresh, the glow of the hot wall."""
        if not self.marks:
            return
        ox, oy = off
        W, H = surf.get_size()
        for m in self.marks:
            x, y, r, age = m[0].x + ox, m[0].y + oy, m[1], m[2]
            if not (-r < x < W + r and -r < y < H + r) or (vis is not None and not vis(m[0])):
                continue
            img = scorch(r, m[4])
            img.set_alpha(int(255 * min(1.0, (MARK_LIFE - age) / MARK_FADE, age * 6 + 0.25)))
            surf.blit(img, (x - img.get_width() / 2, y - img.get_height() / 2))
            if age < MARK_HOT and self.glow:  # still glowing: hot white, then the laser's colour, then out
                k = 1 - age / MARK_HOT
                g = halo(_hot(m[3], k), r * (0.7 + 0.5 * k))
                g.set_alpha(int(230 * k))
                surf.blit(g, (x - g.get_width() / 2, y - g.get_height() / 2))

    def draw_world(self, surf, off):
        ox, oy = off
        W, H = surf.get_size()
        glow = self.glow
        for c in self.corpses:
            self.draw_corpse(surf, c, ox, oy, W, H)
        for s in self.smokes:  # smoke first: everything bright goes on top of it
            k = s[2] / s[3]
            x, y = s[0].x + ox, s[0].y + oy
            r = s[4] * (1.0 + 0.9 * (1 - k))
            if -r < x < W + r and -r < y < H + r:
                img = puff(s[5], r)
                img.set_alpha(int(150 * min(1.0, k * 1.6)))
                surf.blit(img, (x - img.get_width() / 2, y - img.get_height() / 2))
        for f in self.flashes:
            k = f[2] / f[3]
            x, y = f[0].x + ox, f[0].y + oy
            r = f[1] * (0.75 + 0.45 * (1 - k))
            if -r < x < W + r and -r < y < H + r:
                img = halo(_hot(f[4], 0.6), r)
                img.set_alpha(int(235 * k))
                surf.blit(img, (x - img.get_width() / 2, y - img.get_height() / 2))
                core = halo((255, 255, 240), r * 0.45)
                core.set_alpha(int(200 * k * k))
                surf.blit(core, (x - core.get_width() / 2, y - core.get_height() / 2))
        halos = glow and len(self.particles) < HALO_UNDER
        line, circle = pygame.draw.line, pygame.draw.circle
        for p in self.particles:
            k = p.life / p.max_life
            x, y = p.pos.x + ox, p.pos.y + oy
            if not (-30 < x < W + 30 and -30 < y < H + 30):
                continue
            sz = max(1.0, p.size * (0.35 + 0.65 * k))
            col = _hot(p.color, k)
            if halos and p.size >= 2.5:
                img = halo(p.color, sz * 3.2)
                img.set_alpha(int(150 * k))
                surf.blit(img, (x - img.get_width() / 2, y - img.get_height() / 2))
            vx, vy = p.vel.x, p.vel.y
            if vx * vx + vy * vy > SPARK_SPEED * SPARK_SPEED:  # a spark: a streak along its flight
                t = 0.045
                line(surf, col, (x - vx * t, y - vy * t), (x, y), max(1, int(sz * 0.9)))
                circle(surf, col, (int(x), int(y)), max(1, int(sz * 0.6)))
            else:
                circle(surf, col, (int(x), int(y)), int(sz))
        if self.rings:
            self.draw_rings(surf, ox, oy, W, H)
        for n in self.nukes:
            draw_nuke(surf, n, ox, oy)

    def draw_corpse(self, surf, c, ox, oy, W, H):
        pos, sprite, height, flip, age, life, away, boss = c
        x, y = pos.x + ox, pos.y + oy
        if not (-height < x < W + height and -height < y < H + height) or self.assets is None:
            return
        flash = age < (0.12 if boss else 0.07)
        try:
            img = self.assets.get(sprite, height, flip=flip, variant="flash" if flash else None)
        except Exception:
            return
        k = age / life                       # 0 -> 1
        e = k * k * (3 - 2 * k)              # eased
        side = 1 if math.cos(away) >= 0 else -1
        tilt = -side * 75 * e                # tips over away from the hit
        sq = 1 - 0.45 * e                    # squashes down
        w, h = img.get_size()
        img = pygame.transform.smoothscale(img, (max(1, int(w * (1 + 0.15 * e))), max(1, int(h * sq))))
        if tilt:
            img = pygame.transform.rotate(img, tilt)
        img.set_alpha(int(255 * (1 - k) ** 0.8))
        slide = 26 * e
        cx = x + math.cos(away) * slide
        cy = y + math.sin(away) * slide * 0.5
        surf.blit(img, img.get_rect(midbottom=(cx, cy + 10)))

    def draw_rings(self, surf, ox, oy, W, H):
        """Shockwaves: a soft band behind a bright edge, and a flash of light inside while they start."""
        for r in self.rings:
            k = r[3] / r[4]               # 1 -> 0 over its life
            x, y, rad = r[0].x + ox, r[0].y + oy, r[1]
            if rad < 3 or not (-rad < x < W + rad and -rad < y < H + rad):
                continue
            col = r[5]
            band = max(3, int(rad * 0.22 * (0.4 + 0.6 * k)))
            box = int(rad + band + 2)
            if self.glow and box <= 420:
                s = pygame.Surface((box * 2, box * 2), pygame.SRCALPHA)
                c = (box, box)
                if k > 0.55:  # the start: light fills it
                    pygame.draw.circle(s, (*_hot(col, 0.8), int(110 * (k - 0.55) / 0.45)), c, int(rad))
                pygame.draw.circle(s, (*col, int(70 * k)), c, int(rad + band * 0.5), band)
                pygame.draw.circle(s, (*_hot(col, k), int(255 * min(1.0, k * 1.4))), c, int(rad),
                                   max(2, int(4 * k + 1)))
                surf.blit(s, (x - box, y - box))
            else:
                pygame.draw.circle(surf, _hot(col, k), (int(x), int(y)), int(rad), max(1, int(5 * k)))

    def text_img(self, t):
        key = (t.text, t.color, t.size)
        hit = _TEXT.get(key)
        if hit is None:
            if len(_TEXT) > 400:
                _TEXT.clear()
            f = self.assets.font(t.size, True)
            hit = (f.render(t.text, True, t.color), f.render(t.text, True, (0, 0, 0)))
            _TEXT[key] = hit
        return hit

    def draw_texts(self, surf, off):
        ox, oy = off
        for t in self.texts:
            img, sh = self.text_img(t)
            age = t.max_life - t.life
            pop = 1.0 + (0.55 if t.big else 0.3) * max(0.0, 1 - age / 0.14)  # pops in big, settles
            fade = min(1.0, t.life / (t.max_life * 0.35))
            if pop > 1.01:
                w, h = img.get_size()
                size = (max(1, int(w * pop)), max(1, int(h * pop)))
                img = pygame.transform.smoothscale(img, size)
                sh = pygame.transform.smoothscale(sh, size)
            ang = math.sin(age * 40) * 6 * max(0.0, 1 - age / 0.3) if t.big else 0  # a crit wobbles
            if ang:
                img = pygame.transform.rotate(img, ang)
                sh = pygame.transform.rotate(sh, ang)
            a = int(255 * fade)
            img.set_alpha(a)
            sh.set_alpha(int(a * 0.8))
            x, y = int(t.pos.x + ox - img.get_width() / 2), int(t.pos.y + oy - img.get_height() / 2)
            surf.blit(sh, (x + 2, y + 2))
            surf.blit(img, (x, y))
