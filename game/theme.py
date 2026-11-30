"""The 'void arcade' UI theme: palette, fonts and drawing helpers shared by the HUD and every menu.

Matches the ALLES UI mockups: near-black violet ground, flat square panels, gold accent, neon pink second
accent, a condensed display face for headings (Bahnschrift, like Chakra Petch) and a clean sans for text
(Segoe UI, like Inter). Falls back to pygame's default font where those are missing.
"""
import os
import pygame
from . import i18n

# ---------------------------------------------------------------- palette
BG = (14, 10, 20)
BG_DEEP = (11, 8, 16)
SURF = (23, 18, 31)
SURF_HI = (36, 27, 49)
LINE = (42, 34, 54)
LINE_HI = (58, 47, 74)
TEXT = (242, 238, 247)
TEXT_2 = (207, 199, 220)
MUTED = (167, 159, 181)
FAINT = (142, 134, 160)
GOLD = (255, 212, 90)
GOLD_DIM = (42, 33, 19)
PINK = (255, 90, 200)
PINK_SOFT = (255, 138, 216)
CYAN = (127, 227, 255)
GREEN = (142, 227, 160)
GREEN_DIM = (23, 51, 34)
ORANGE = (255, 162, 92)
RED = (255, 110, 122)
RED_DIM = (42, 15, 28)
HP_RED = (232, 56, 79)
VIOLET = (196, 155, 255)

DIFF_COLORS = [GREEN, GOLD, ORANGE, RED]

_WINFONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_cache = {}


def _path(names):
    for n in names:
        p = os.path.join(_WINFONTS, n)
        if os.path.exists(p):
            return p
    return None


_DISPLAY = None
_BODY = None
_BODY_SEMI = None


def _init_paths():
    global _DISPLAY, _BODY, _BODY_SEMI
    if _DISPLAY is None:
        _DISPLAY = _path(["bahnschrift.ttf"]) or ""
        _BODY = _path(["segoeui.ttf"]) or ""
        _BODY_SEMI = _path(["seguisb.ttf", "segoeuib.ttf"]) or _BODY


def display(size, bold=True):
    """Headings, numbers, labels on buttons."""
    _init_paths()
    key = ("d", size, bold)
    if key not in _cache:
        if _DISPLAY:
            f = i18n.make_font(_DISPLAY, size, bold, "bold")
        else:
            f = i18n.make_font(None, int(size * 1.35), bold, "bold")
        _cache[key] = f
    return _cache[key]


def body(size, semi=False):
    """Running text, descriptions, small labels."""
    _init_paths()
    key = ("b", size, semi)
    if key not in _cache:
        p = _BODY_SEMI if semi else _BODY
        if p:
            f = i18n.make_font(p, size, False, "bold" if semi else "regular")
        else:
            f = i18n.make_font(None, int(size * 1.35), semi, "bold" if semi else "regular")
        _cache[key] = f
    return _cache[key]


# ---------------------------------------------------------------- drawing
def text(surf, font, s, pos, col=TEXT, anchor="topleft", alpha=255):
    img = font.render(str(s), True, col)
    if alpha < 255:
        img.set_alpha(alpha)
    r = img.get_rect(**{anchor: pos})
    surf.blit(img, r)
    return r


def caps(surf, s, pos, col=MUTED, size=14, spacing=0.16, anchor="topleft", font=None):
    """Spaced-out small caps heading (SQUAD · 4 / 8)."""
    f = font or display(size, True)
    gap = max(1, int(size * spacing))
    s = i18n.tr(str(s))
    with i18n.quiet():
        glyphs = [f.render(ch, True, col) for ch in s.upper()]
    w = sum(g.get_width() for g in glyphs) + gap * max(0, len(glyphs) - 1)
    h = f.get_height()
    r = pygame.Rect(0, 0, w, h)
    setattr(r, anchor, pos)
    x = r.x
    for g in glyphs:
        surf.blit(g, (x, r.y))
        x += g.get_width() + gap
    return r


def box(surf, rect, fill=SURF, border=LINE, width=2, alpha=255):
    """Flat square panel."""
    rect = pygame.Rect(rect)
    if fill is not None:
        if alpha >= 255:
            pygame.draw.rect(surf, fill, rect)
        else:
            s = pygame.Surface(rect.size, pygame.SRCALPHA)
            s.fill((*fill, alpha))
            surf.blit(s, rect.topleft)
    if border is not None and width:
        pygame.draw.rect(surf, border, rect, width)
    return rect


def dashed_rect(surf, rect, col=LINE, dash=8, gap=6, width=2):
    rect = pygame.Rect(rect)
    for (x1, y1, x2, y2) in ((rect.left, rect.top, rect.right, rect.top), (rect.left, rect.bottom - 1, rect.right, rect.bottom - 1),
                             (rect.left, rect.top, rect.left, rect.bottom), (rect.right - 1, rect.top, rect.right - 1, rect.bottom)):
        length = max(abs(x2 - x1), abs(y2 - y1))
        horiz = y1 == y2
        p = 0
        while p < length:
            q = min(length, p + dash)
            if horiz:
                pygame.draw.line(surf, col, (x1 + p, y1), (x1 + q, y1), width)
            else:
                pygame.draw.line(surf, col, (x1, y1 + p), (x1, y1 + q), width)
            p += dash + gap


def meter(surf, rect, frac, col, back=(14, 10, 20), border=LINE_HI, width=2):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surf, back, rect)
    if frac > 0:
        f = rect.inflate(-2 * width, -2 * width)
        f.width = max(1, int(f.width * max(0.0, min(1.0, frac))))
        pygame.draw.rect(surf, col, f)
    if width:
        pygame.draw.rect(surf, border, rect, width)


def grid_bg(surf, rect=None, base=BG, line=(28, 21, 39), step=48, offset=(0, 0)):
    rect = pygame.Rect(rect or surf.get_rect())
    pygame.draw.rect(surf, base, rect)
    ox, oy = int(offset[0]) % step, int(offset[1]) % step
    for x in range(rect.x - ox, rect.right, step):
        if x >= rect.x:
            pygame.draw.line(surf, line, (x, rect.y), (x, rect.bottom - 1))
    for y in range(rect.y - oy, rect.bottom, step):
        if y >= rect.y:
            pygame.draw.line(surf, line, (rect.x, y), (rect.right - 1, y))


def dim(surf, col=BG_DEEP, alpha=225):
    s = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    s.fill((*col, alpha))
    surf.blit(s, (0, 0))


def key_badge(surf, center, label, col=GOLD, size=18, anchor="center"):
    f = display(max(10, size - 7))
    r = pygame.Rect(0, 0, max(size, f.size(label)[0] + 8), size)
    setattr(r, anchor, center)
    pygame.draw.rect(surf, BG, r)
    pygame.draw.rect(surf, col, r, 1)
    text(surf, f, label, r.center, col, "center")
    return r


def portrait(assets, key, size, circle=False):
    """A sprite cropped to its head & shoulders and scaled to FILL a size x size box (cached).
    Full-body sprites otherwise sit tiny and off-centre inside square frames."""
    ck = ("portrait", key, size, circle)
    cache = assets.__dict__.setdefault("_portraits", {})
    if ck in cache:
        return cache[ck]
    raw = assets.raw(key)
    bb = raw.get_bounding_rect(min_alpha=8)
    if bb.width < 2 or bb.height < 2:
        bb = raw.get_rect()
    if bb.height >= bb.width:  # tall figure: square from the top (the face)
        side = bb.width
        crop = pygame.Rect(bb.x, bb.y, side, side)
    else:  # wide: centred square
        side = bb.height
        crop = pygame.Rect(bb.centerx - side // 2, bb.y, side, side)
    crop = crop.clip(raw.get_rect())
    img = pygame.transform.smoothscale(raw.subsurface(crop), (size, size))
    if circle:
        mask = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.circle(mask, (255, 255, 255, 255), (size // 2, size // 2), size // 2)
        img = img.copy()
        img.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    cache[ck] = img
    return img


def fit(font, s, width):
    """Trim text with an ellipsis so it fits in `width` px."""
    s = i18n.tr(str(s))
    if font.size(s)[0] <= width:
        return s
    while len(s) > 1 and font.size(s + "…")[0] > width:
        s = s[:-1]
    return s + "…"


def wrap(font, s, width):
    return i18n.wrap(font, s, width)


def wrap_n(font, s, width, n):
    """Word wrap to at most `n` lines; when that cuts the text, the last line ends with an ellipsis (never a silent
    cut)."""
    lines = wrap(font, s, width)
    if len(lines) <= n:
        return lines
    last = lines[n - 1]
    while len(last) > 1 and font.size(last + "…")[0] > width:
        last = last[:-1]
    return lines[:n - 1] + [last.rstrip() + "…"]
