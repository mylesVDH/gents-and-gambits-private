import math
import random
import pygame
from .settings import ROOM
_ROOM = ROOM

V = pygame.Vector2


def clamp(x, a, b):
    return a if x < a else b if x > b else x


def angle_to(a, b):
    return math.atan2(b[1] - a[1], b[0] - a[0])


def vec_from_angle(ang, length=1.0):
    return V(math.cos(ang) * length, math.sin(ang) * length)


def circle_rect_resolve(pos, r, rect):
    """Push circle at pos (Vector2, mutated) out of rect. Returns normal or None."""
    cx = clamp(pos.x, rect.left, rect.right)
    cy = clamp(pos.y, rect.top, rect.bottom)
    dx, dy = pos.x - cx, pos.y - cy
    d2 = dx * dx + dy * dy
    if d2 >= r * r:
        return None
    if d2 < 1e-6:
        # centre inside: push along smallest penetration
        pens = [(pos.x - rect.left, V(-1, 0)), (rect.right - pos.x, V(1, 0)),
                (pos.y - rect.top, V(0, -1)), (rect.bottom - pos.y, V(0, 1))]
        depth, n = min(pens, key=lambda p: p[0])
        pos += n * (depth + r)
        return n
    d = math.sqrt(d2)
    n = V(dx / d, dy / d)
    pos += n * (r - d)
    return n


def keep_in_room(pos, r, room=ROOM):
    hit = False
    if pos.x < room.left + r:
        pos.x = room.left + r
        hit = True
    elif pos.x > room.right - r:
        pos.x = room.right - r
        hit = True
    if pos.y < room.top + r:
        pos.y = room.top + r
        hit = True
    elif pos.y > room.bottom - r:
        pos.y = room.bottom - r
        hit = True
    return hit


def point_seg_dist(p, a, b):
    ab = b - a
    l2 = ab.length_squared()
    if l2 == 0:
        return (p - a).length()
    t = clamp((p - a).dot(ab) / l2, 0, 1)
    return (p - (a + ab * t)).length()


def random_room_point(margin=60, avoid=None, avoid_dist=0, obstacles=(), tries=40, rect=None):
    """A random point `margin` px inside `rect` (default ROOM) that is clear of the obstacles."""
    ROOM = rect if rect is not None else _ROOM
    for _ in range(tries):
        p = V(random.uniform(ROOM.left + margin, ROOM.right - margin),
              random.uniform(ROOM.top + margin, ROOM.bottom - margin))
        if avoid is not None and p.distance_to(avoid) < avoid_dist:
            continue
        if any(o.inflate(50, 50).collidepoint(p) for o in obstacles):
            continue
        return p
    # no luck: the free grid point nearest the centre (the centre can be inside a pillar or a court wall)
    best = None
    for gx in range(int(ROOM.left + margin), int(ROOM.right - margin) + 1, 40):
        for gy in range(int(ROOM.top + margin), int(ROOM.bottom - margin) + 1, 40):
            q = V(gx, gy)
            if any(o.inflate(50, 50).collidepoint(q) for o in obstacles):
                continue
            if best is None or q.distance_squared_to(ROOM.center) < best.distance_squared_to(ROOM.center):
                best = q
    return best if best is not None else V(ROOM.center)


LUCK_BONUS = 0.5  # each point of luck makes a chance effect 50% likelier


def roll(chance, luck=0):
    """A chance effect. Luck makes it likelier: +50% per point (luck 2 = twice as likely). It used to roll again per
    point, which made luck 2 almost triple every proc item."""
    if chance <= 0:
        return False
    return random.random() < chance * (1 + LUCK_BONUS * max(0, int(luck)))


def draw_text(surf, font, text, pos, color=(255, 255, 255), anchor="topleft", shadow=True):
    img = font.render(str(text), True, color)
    rect = img.get_rect(**{anchor: pos})
    if shadow:
        sh = font.render(str(text), True, (0, 0, 0))
        surf.blit(sh, rect.move(2, 2))
    surf.blit(img, rect)
    return rect


def wrap_text(font, text, width):
    from .i18n import wrap
    return wrap(font, text, width)
