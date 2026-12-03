"""The death screen: when the whole team is down, the game freezes and everything goes black but your character,
who cracks down the middle and splits in two, the halves falling apart - then it fades into the results.

(An original take on the classic RPG "breaking" death: your own sprite, cut along a jagged line in code.)"""
import math
import random
import pygame

from .scenes import Scene

DIM_T = 0.45       # the world fades to black round you
CRACK_T = 1.0      # the crack runs down you
SPLIT_T = 1.7      # the halves come apart and fall
FADE_T = 2.9       # the results fade in...
END_T = 3.9        # ... and take over
SIZE = 190         # px tall: your character, blown up


def _halves(img):
    """img cut in two along a jagged vertical line: (left, right, crack points)."""
    w, h = img.get_size()
    cx = w / 2
    rnd = random.Random(7)
    pts = []
    for i in range(10):
        y = h * i / 9
        pts.append((cx + rnd.uniform(-w * 0.07, w * 0.07) * (1 if i % 2 else -1), y))
    left = img.copy()
    right = img.copy()
    cut_l = pygame.Surface((w, h), pygame.SRCALPHA)
    cut_r = pygame.Surface((w, h), pygame.SRCALPHA)
    cut_l.fill((255, 255, 255, 255))
    cut_r.fill((255, 255, 255, 255))
    pygame.draw.polygon(cut_l, (0, 0, 0, 0), pts + [(w, h), (w, 0)])   # the right side off the left half
    pygame.draw.polygon(cut_r, (0, 0, 0, 0), pts + [(0, h), (0, 0)])   # the left side off the right half
    left.blit(cut_l, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    right.blit(cut_r, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return left, right, pts


class DeathScene(Scene):
    music = "silence"

    def __init__(self, app, frame, pos, then, sprite=None, killer=None):
        """frame: the last picture of the game; pos: where your character was on it; sprite: your character's;
        then(): the scene after (the results), faded in."""
        super().__init__(app)
        self.frame = frame
        self.pos = pygame.Vector2(pos)
        self.then = then
        self.t = 0.0
        self.next = None
        self.done = False
        self.played = set()
        img = None
        if sprite:
            try:
                img = app.assets.get(sprite, SIZE)
            except Exception:
                img = None
        if img is None:
            img = pygame.Surface((90, SIZE), pygame.SRCALPHA)
            pygame.draw.ellipse(img, (220, 220, 230), img.get_rect())
        self.img = img
        self.left, self.right, self.crack = _halves(img)
        self.parts = None
        app.sound.music("silence")
        try:
            pygame.mixer.music.fadeout(300)
        except pygame.error:
            pass

    def handle(self, e):
        if self.t >= SPLIT_T and e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.JOYBUTTONDOWN):
            self.t = max(self.t, FADE_T)  # skip ahead to the fade

    def cue(self, name, at, snd):
        if self.t >= at and name not in self.played:
            self.played.add(name)
            self.app.sound.play(snd, 0)
            return True
        return False

    def update(self, dt):
        self.t += min(dt, 0.05)
        self.cue("hit", 0.0, "hurt")
        self.cue("crack", CRACK_T, "heart_crack")
        if self.cue("split", SPLIT_T, "heart_shatter"):  # the halves: pushed apart, spinning a little, falling
            self.parts = [[pygame.Vector2(0, 0), pygame.Vector2(-150, -220), 0.0, -40.0],
                          [pygame.Vector2(0, 0), pygame.Vector2(150, -200), 0.0, 45.0]]
        if self.parts:
            for p in self.parts:
                p[1].y += 900 * dt
                p[0] += p[1] * dt
                p[2] += p[3] * dt
        if self.t >= FADE_T and self.next is None:
            self.next = self.then()
            self.app.sound.music("silence")
        if self.next is not None:
            self.next.update(dt)
            if self.app.scene is not self:  # the results already moved on (a vote, a message)
                return
        else:
            self.app.sound.music("silence")
        if self.t >= END_T and not self.done:
            self.done = True
            self.app.set_scene(self.next)

    def draw(self, surf):
        t = self.t
        surf.fill((0, 0, 0))
        if self.frame is not None and t < DIM_T:
            self.frame.set_alpha(int(255 * (1 - t / DIM_T)))
            surf.blit(self.frame, (0, 0))
        iw, ih = self.img.get_size()
        top_left = pygame.Vector2(self.pos.x - iw / 2, self.pos.y - ih / 2)
        if t < CRACK_T:  # you, a shiver as the last hit lands
            j = 4 if t < 0.3 else 0
            surf.blit(self.img, top_left + (random.uniform(-j, j), random.uniform(-j, j)))
        elif self.parts is None:  # cracked: a white line runs down, the halves part a hair
            k = min(1.0, (t - CRACK_T) / 0.35)
            gap = 3 * k
            surf.blit(self.left, top_left - (gap, 0))
            surf.blit(self.right, top_left + (gap, 0))
            n = max(2, int(len(self.crack) * k))
            pygame.draw.lines(surf, (255, 255, 255), False, [top_left + p for p in self.crack[:n]], 3)
        else:
            for half, p in zip((self.left, self.right), self.parts):
                img = pygame.transform.rotate(half, p[2])
                surf.blit(img, img.get_rect(center=(self.pos + p[0])))
        if self.next is not None:  # the results fade in over it
            k = min(1.0, (t - FADE_T) / (END_T - FADE_T))
            layer = pygame.Surface(surf.get_size())
            self.next.draw(layer)
            layer.set_alpha(int(255 * k))
            surf.blit(layer, (0, 0))


def heart_spot(world, player):
    """Where the player is on the screen, kept on screen (the middle when there is no player)."""
    from .settings import W, H
    if player is None:
        return (W / 2, H / 2)
    try:
        p = world.world_to_screen(player.pos)
        return (max(120, min(W - 120, p.x)), max(130, min(H - 130, p.y - 40)))
    except Exception:
        return (W / 2, H / 2)
