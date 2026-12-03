"""The results screen's ball pit: every enemy you killed this run rains down as a round portrait and piles up, the pit
rising as they land. Balls roll, bounce off each other and the walls, and the mouse pushes them about."""
import math
import random
import pygame

MAX_BALLS = 420   # more kills than this: a sample (the counter still says them all)
GRAV = 1500.0


class BallPit:
    def __init__(self, assets, kills, rect):
        """kills: sprite keys, a boss's as "B:<sprite>" (it gets a bigger ball)."""
        self.assets = assets
        self.rect = pygame.Rect(rect)
        picks = list(kills)
        if len(picks) > MAX_BALLS:
            picks = random.sample(picks, MAX_BALLS)
        random.shuffle(picks)
        n = max(1, len(picks))
        # the size that fills about half the pit when they have all landed (lots of kills: smaller enemies)
        self.r = max(9, min(42, int(math.sqrt(self.rect.w * self.rect.h * 0.5 / (math.pi * n)))))
        self.queue = picks
        self.balls = []  # [x, y, vx, vy, r, sprite, ang, boss]
        self.spawn_t = 0.6
        self.every = max(0.012, min(0.12, 3.2 / n))
        self.imgs = {}

    # ------------------------------------------------------------------ physics
    def update(self, dt, mouse=None):
        dt = min(dt, 1 / 30)
        self.spawn_t -= dt
        R = self.rect
        while self.spawn_t <= 0 and self.queue:
            key = self.queue.pop()
            boss = key.startswith("B:")
            r = int(self.r * (1.7 if boss else 1.0))
            self.balls.append([random.uniform(R.left + r, R.right - r), R.top - r - random.uniform(0, 60),
                               random.uniform(-60, 60), random.uniform(0, 80), r, key[2:] if boss else key,
                               random.uniform(0, 360), boss])
            self.spawn_t += self.every
        if not self.queue:
            self.spawn_t = max(self.spawn_t, 0.0)
        for _ in range(2):
            self.step(dt / 2, mouse)

    def step(self, dt, mouse):
        R = self.rect
        for b in self.balls:
            b[3] += GRAV * dt
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            r = b[4]
            if b[0] < R.left + r:
                b[0], b[2] = R.left + r, abs(b[2]) * 0.4
            elif b[0] > R.right - r:
                b[0], b[2] = R.right - r, -abs(b[2]) * 0.4
            if b[1] > R.bottom - r:
                b[1] = R.bottom - r
                b[3] = -abs(b[3]) * 0.25 if abs(b[3]) > 80 else 0.0
                b[2] *= 0.9
            b[6] = (b[6] - math.degrees(b[2] * dt / r)) % 360  # rolling
        if mouse is not None and R.collidepoint(mouse):
            mx, my = mouse
            for b in self.balls:
                dx, dy = b[0] - mx, b[1] - my
                d2 = dx * dx + dy * dy
                reach = b[4] + 50
                if 1 < d2 < reach * reach:
                    d = math.sqrt(d2)
                    push = (reach - d) / reach * 2600 * dt
                    b[2] += dx / d * push
                    b[3] += dy / d * push
        cell = self.r * 3.6
        for _ in range(3 if len(self.balls) < 220 else 2):  # overlaps pushed apart (a grid: only neighbours)
            grid = {}
            for i, b in enumerate(self.balls):
                grid.setdefault((int(b[0] // cell), int(b[1] // cell)), []).append(i)
            balls = self.balls
            for (cx, cy), idx in grid.items():
                near = []
                for ox in (-1, 0, 1):
                    for oy in (-1, 0, 1):
                        near.extend(grid.get((cx + ox, cy + oy), ()))
                for i in idx:
                    a = balls[i]
                    for j in near:
                        if j <= i:
                            continue
                        b = balls[j]
                        dx, dy = b[0] - a[0], b[1] - a[1]
                        rr = a[4] + b[4]
                        d2 = dx * dx + dy * dy
                        if d2 >= rr * rr or d2 < 1e-6:
                            continue
                        d = math.sqrt(d2)
                        nx, ny = dx / d, dy / d
                        ma, mb = a[4] * a[4], b[4] * b[4]
                        wa, wb = mb / (ma + mb), ma / (ma + mb)  # the big one moves less
                        o = rr - d
                        a[0] -= nx * o * wa
                        a[1] -= ny * o * wa
                        b[0] += nx * o * wb
                        b[1] += ny * o * wb
                        rv = (b[2] - a[2]) * nx + (b[3] - a[3]) * ny
                        if rv < 0:
                            imp = -1.2 * rv
                            a[2] -= nx * imp * wa
                            a[3] -= ny * imp * wa
                            b[2] += nx * imp * wb
                            b[3] += ny * imp * wb

    # ------------------------------------------------------------------ drawing
    def ball_img(self, sprite, r, boss, ang):
        step = int(ang // 15) % 24
        key = (sprite, r, step)
        img = self.imgs.get(key)
        if img is not None:
            return img
        base = self.imgs.get((sprite, r, "base"))
        if base is None:  # just the enemy, fitted into its ball (no frame)
            try:
                spr = self.assets.get(sprite, int(r * 2.3))
                k = min(1.0, r * 2.3 / max(1, spr.get_width()))
                base = pygame.transform.smoothscale(spr, (max(1, int(spr.get_width() * k)),
                                                          max(1, int(spr.get_height() * k)))) if k < 1 else spr
            except Exception:
                base = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            self.imgs[(sprite, r, "base")] = base
        img = pygame.transform.rotate(base, step * 15) if step else base
        self.imgs[key] = img
        return img

    def draw(self, surf):
        for b in self.balls:
            r = b[4]
            img = self.ball_img(b[5], r, b[7], b[6])
            surf.blit(img, img.get_rect(center=(int(b[0]), int(b[1]))))

    def done(self):
        return not self.queue
