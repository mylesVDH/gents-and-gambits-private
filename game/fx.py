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


class FX:
    def __init__(self, assets):
        self.assets = assets
        self.particles = []
        self.texts = []
        self.rings = []  # [pos, radius, max_radius, life, max_life, color]
        self.shake = 0.0
        self.record = None          # host: list that collects events for clients
        self.shake_enabled = True
        self.numbers_enabled = True

    def clear(self):
        self.particles.clear()
        self.texts.clear()
        self.rings.clear()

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

    def draw_texts(self, surf, off):
        ox, oy = off
        for t in self.texts:
            f = self.assets.font(t.size, True)
            img = f.render(t.text, True, t.color)
            sh = f.render(t.text, True, (0, 0, 0))
            x, y = int(t.pos.x + ox - img.get_width() / 2), int(t.pos.y + oy)
            surf.blit(sh, (x + 2, y + 2))
            surf.blit(img, (x, y))
