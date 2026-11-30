"""Sprite loading with per-size caches, hit-flash silhouettes and tints."""
import os
import pygame
from .settings import SPRITE_DIR


def missing_image(w, h=None):
    """What shows if an image file is missing: a magenta disc (easy to spot)."""
    h = h or w
    surf = pygame.Surface((max(2, int(w)), max(2, int(h))), pygame.SRCALPHA)
    r = max(1, min(surf.get_width(), surf.get_height()) // 2 - 2)
    pygame.draw.circle(surf, (200, 60, 200), surf.get_rect().center, r)
    pygame.draw.circle(surf, (20, 20, 20), surf.get_rect().center, r, 3)
    return surf


class Assets:
    def __init__(self):
        self._raw = {}
        self._scaled = {}
        self._fonts = {}
        from .i18n import on_change
        on_change(self._fonts.clear)

    # ---------------------------------------------------------------- fonts
    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self._fonts:
            from .i18n import make_font
            self._fonts[key] = make_font(None, size, bold)
        return self._fonts[key]

    # -------------------------------------------------------------- sprites
    def raw(self, key):
        if key not in self._raw:
            path = os.path.join(SPRITE_DIR, *key.split("/")) + ".png"
            try:
                surf = pygame.image.load(path).convert_alpha()
            except (FileNotFoundError, pygame.error):
                surf = None
                if key.startswith("Ballroom/"):  # The Ball Room's enemies are drawn in code
                    from .ballroom_enemies import make_sprite
                    surf = make_sprite(key)
            if surf is None:
                surf = pygame.Surface((64, 64), pygame.SRCALPHA)
                pygame.draw.circle(surf, (200, 60, 200), (32, 32), 30)
                pygame.draw.circle(surf, (20, 20, 20), (32, 32), 30, 3)
            self._raw[key] = surf
        return self._raw[key]

    def get(self, key, height, flip=False, variant=None, tint=None):
        """Sprite scaled to `height` px. variant: None | 'flash' | 'tint' | 'ghost'."""
        height = max(4, int(height))
        ck = (key, height, flip, variant, tint)
        s = self._scaled.get(ck)
        if s is not None:
            return s
        if variant is None and not flip:
            base = self.raw(key)
            w = max(1, round(base.get_width() * height / base.get_height()))
            s = pygame.transform.smoothscale(base, (w, height))
        else:
            s = self.get(key, height).copy()
            if flip:
                s = pygame.transform.flip(s, True, False)
            if variant == "flash":
                s.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
            elif variant == "tint" and tint:
                over = pygame.Surface(s.get_size(), pygame.SRCALPHA)
                over.fill((*[c // 3 for c in tint], 0))
                s.fill((*[int(c * 0.5 + 127) for c in tint], 255), special_flags=pygame.BLEND_RGBA_MULT)
                s.blit(over, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)
            elif variant == "dark":
                s.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MIN)
        self._scaled[ck] = s
        return s

    def token(self, key, size):
        """Sprite fitted inside a size x size box (for icons / portraits)."""
        ck = ("token", key, size)
        if ck in self._scaled:
            return self._scaled[ck]
        base = self.raw(key)
        scale = size / max(base.get_width(), base.get_height())
        s = pygame.transform.smoothscale(
            base, (max(1, int(base.get_width() * scale)), max(1, int(base.get_height() * scale))))
        self._scaled[ck] = s
        return s
