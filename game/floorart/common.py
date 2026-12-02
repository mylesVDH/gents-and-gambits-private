"""Small drawing helpers every floor theme shares: light glows, drop shadows, colour nudges, rock outlines."""
import math
import pygame

_GLOWS = {}
_SHADOWS = {}


def glow(radius, rgb):
    """A radial gradient (bright middle, black edge), 2*radius px square, to blit with BLEND_RGB_ADD. Cached."""
    radius = max(1, int(radius))
    key = (radius, tuple(rgb))
    s = _GLOWS.get(key)
    if s is None:
        s = pygame.Surface((radius * 2, radius * 2))
        s.fill((0, 0, 0))
        steps = max(4, min(24, radius // 4))
        for i in range(steps):  # outside in: each ring a bit brighter
            k = (i + 1) / steps
            c = tuple(int(v * k * k) for v in rgb)
            pygame.draw.circle(s, c, (radius, radius), max(1, int(radius * (1 - i / steps))))
        _GLOWS[key] = s
    return s


def shadow(s, rect, dx, dy, alpha):
    """A see-through black copy of `rect` moved by (dx, dy)."""
    r = pygame.Rect(rect)
    if r.width <= 0 or r.height <= 0:
        return
    key = (r.size, alpha)
    sh = _SHADOWS.get(key)
    if sh is None:
        sh = pygame.Surface(r.size, pygame.SRCALPHA)
        sh.fill((0, 0, 0, alpha))
        if len(_SHADOWS) > 256:
            _SHADOWS.clear()
        _SHADOWS[key] = sh
    s.blit(sh, (r.x + dx, r.y + dy))


def shade(rgb, d):
    """rgb with d added to every channel, kept in 0..255."""
    return tuple(max(0, min(255, c + d)) for c in rgb[:3])


def jitter(rgb, rng, n):
    """rgb made a random amount (-n..n, the same for every channel) lighter or darker."""
    return shade(rgb, rng.randint(-n, n))


def rock_poly(rect, rng, points=9):
    """The outline of a rough rock filling most of `rect`: points round an ellipse at random radii."""
    r = pygame.Rect(rect)
    cx, cy, rx, ry = r.centerx, r.centery, r.width / 2, r.height / 2
    a0 = rng.random() * math.tau
    out = []
    for i in range(points):
        a = a0 + i * math.tau / points
        k = 0.72 + rng.random() * 0.28
        out.append((int(cx + math.cos(a) * rx * k), int(cy + math.sin(a) * ry * k)))
    return out
