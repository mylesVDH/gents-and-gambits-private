"""Languages: English (the source text) and Simplified Chinese (Mandarin).

Every font the game makes is a TFont, which translates text as it is drawn or measured, so screens need no
changes. The Chinese table (game/lang/zh.json) maps the English text to Chinese:

    exact text                "SETTINGS"              -> "设置"
    numbers become {0}, {1}   "Floor {0} - Sub {1}"   -> "第{0}层 - 第{1}关"
    f-string templates        "{0} joined the game"   -> "{0} 加入了游戏"   (the {0} part is translated too)

Anything without a translation is drawn as it is (names of people, chat, typed text).
"""
import json
import os
import re
import pygame

LANGS = {"en": "English", "zh": "简体中文"}
LANG = "en"
_HERE = os.path.dirname(os.path.abspath(__file__))
_WINFONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
CJK_FONTS = {  # regular, bold
    "regular": ["msyh.ttc", "msyh.ttf", "simhei.ttf", "simsun.ttc", "NotoSansSC-Regular.otf", "NotoSansCJK-Regular.ttc",
                "PingFang.ttc", "Hiragino Sans GB.ttc", "STHeiti Light.ttc", "wqy-microhei.ttc"],
    "bold": ["msyhbd.ttc", "msyhbd.ttf", "simhei.ttf", "NotoSansSC-Bold.otf", "NotoSansCJK-Bold.ttc",
             "PingFang.ttc", "Hiragino Sans GB.ttc", "STHeiti Medium.ttc", "wqy-microhei.ttc"],
}
_FONT_DIRS = [os.path.join(_HERE, "..", "assets", "fonts"), _WINFONTS, "/usr/share/fonts/opentype/noto",
              "/usr/share/fonts/truetype/wqy", "/System/Library/Fonts",
              "/System/Library/Fonts/Supplemental", "/Library/Fonts"]  # (the last three: a Mac)

ZH = {}         # english (with {n} placeholders) -> chinese
_ZH_CI = {}     # casefolded keys
_TEMPLATES = []  # (literal hint, compiled regex, chinese template) for f-string patterns
_cache = {}     # full string -> translated string
_kcache = {}    # normalised key -> translated template (or None)
_NUM = re.compile(r"\d+(?:[.,]\d+)*")
_PH = re.compile(r"\{(\d+)\}")
_CJK = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\u3000-\u303f]")
_SEPS = ("  ·  ", " · ", " — ", " – ", " - ", ": ", " | ", " / ", "  ", ", ")
_SUFFIX = re.compile(r"^(.*?\S)(\s*(?:Lv ?|×|x ?)\{\d+\})$")
_PUNCT_ZH = {".": "。", "!": "！", "?": "？", ":": "：", "...": "……", "…": "…"}

# text capture for building the tables: GG_I18N_CAPTURE=<file> records every string drawn
_CAPTURE = os.environ.get("GG_I18N_CAPTURE")
_seen, _frag = {}, set()
_mute = [0]


_raw = [0]


class verbatim:
    """Text typed by players (chat, names): drawn exactly as typed, never translated."""
    def __enter__(self):
        _raw[0] += 1
        _mute[0] += 1

    def __exit__(self, *a):
        _raw[0] -= 1
        _mute[0] -= 1


class quiet:
    """Measuring / per-letter drawing inside: not recorded as text of its own."""
    def __enter__(self):
        _mute[0] += 1

    def __exit__(self, *a):
        _mute[0] -= 1


def has_cjk(s):
    return bool(_CJK.search(s))


def _font_path(kind):
    for d in _FONT_DIRS:
        for n in CJK_FONTS[kind]:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return p
    return None


def cjk_available():
    return _font_path("regular") is not None


def load(lang):
    """Switch language (and load its table once)."""
    global LANG
    LANG = lang if lang in LANGS else "en"
    _cache.clear()
    _kcache.clear()
    if LANG == "zh" and not ZH:
        p = os.path.join(_HERE, "lang", "zh.json")
        if not os.path.exists(p):  # the exe bundles it under assets/lang (a game/ folder would hide the code)
            from .settings import ROOT
            p = os.path.join(ROOT, "assets", "lang", "zh.json")
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        ZH.update({k: v for k, v in data.items() if isinstance(v, str) and v})
    if LANG == "zh":
        build()
    _reset_fonts()


def build():
    """The lookup helpers for the Chinese table (case-insensitive keys, f-string patterns)."""
    _ZH_CI.clear()
    _ZH_CI.update({k.casefold(): v for k, v in ZH.items()})
    tpls = []
    for k, v in ZH.items():
        if "{" not in k or not _PH.search(k):
            continue
        parts = _PH.split(k)  # literal, idx, literal, idx, ...
        lits = parts[0::2]
        if sum(c.isalpha() for c in "".join(lits)) < 3:  # too generic to match other text ("{0}s", "{0}: {1}")
            continue
        rx, used = "^", set()
        for i, part in enumerate(parts):
            if i % 2 == 0:
                rx += _lit_rx(part)
            else:
                rx += ("(?P=g%s)" if part in used else "(?P<g%s>.+?)") % part
                used.add(part)
        rx += "$"
        try:
            tpls.append((max(lits, key=len), re.compile(rx, re.S), v))
        except re.error:
            continue
    tpls.sort(key=lambda t: -len(t[0]))
    _TEMPLATES[:] = tpls
    _cache.clear()
    _kcache.clear()


def _lit_rx(part):
    """A literal piece of a template; numbers in it match any {n} placeholder of the drawn text."""
    out, last = "", 0
    for m in _NUM.finditer(part):
        out += re.escape(part[last:m.start()]) + r"\{\d+\}"
        last = m.end()
    return out + re.escape(part[last:])


def _reset_fonts():
    try:
        from . import theme
        theme._cache.clear()
    except Exception:
        pass
    for fn in _RESET_HOOKS:
        fn()


_RESET_HOOKS = []


def on_change(fn):
    _RESET_HOOKS.append(fn)


def _normalise(s):
    nums = []

    def sub(m):
        nums.append(m.group(0))
        return "{%d}" % (len(nums) - 1)
    return _NUM.sub(sub, s), nums


def _fill(t, vals):
    return _PH.sub(lambda m: vals[int(m.group(1))] if int(m.group(1)) < len(vals) else m.group(0), t)


def _resolve(key, depth=0):
    """Chinese for a normalised key ({n} placeholders kept), or None."""
    if key in _kcache:
        return _kcache[key]
    out = _resolve2(key, depth)
    if len(_kcache) > 40000:
        _kcache.clear()
    _kcache[key] = out
    return out


def _resolve2(key, depth):
    if not key.strip() or has_cjk(key):
        return None
    t = ZH.get(key)
    if t is None:
        t = _ZH_CI.get(key.casefold())
    if t is not None:
        return t
    if depth > 4:
        return None
    core = key.strip()
    if core != key:  # surrounding spaces
        t = _resolve(core, depth + 1)
        return key.replace(core, t, 1) if t is not None else None
    for p in ("...", "…", ".", "!", "?", ":", "·", "-", "—"):  # trailing punctuation
        if core.endswith(p) and len(core) > len(p):
            t = _resolve(core[:-len(p)], depth + 1)
            if t is not None:
                return t + _PUNCT_ZH.get(p, p)
    for pre in ("[E] ", "+ ", "+", "- ", "x ", "> ", "< ", "• ", "★ ", "· "):  # a symbol in front
        if core.startswith(pre) and len(core) > len(pre):
            t = _resolve(core[len(pre):], depth + 1)
            if t is not None:
                return pre + t
    m = _SUFFIX.match(core)  # "Combustion Lv{0}", "Laser Pointer ×{0}"
    if m:
        t = _resolve(m.group(1), depth + 1)
        if t is not None:
            return t + m.group(2)
    for sep in _SEPS:  # several pieces: translate each
        if sep in core:
            parts = core.split(sep)
            tp = [_resolve(p, depth + 1) for p in parts]
            if any(x is not None for x in tp) and all(x is not None or not _wordy(p) for x, p in zip(tp, parts)):
                return sep.join(x if x is not None else p for x, p in zip(tp, parts))
    for hint, rx, zh in _TEMPLATES:  # f-string patterns
        if hint and hint not in core:
            continue
        m = rx.match(core)
        if m:
            vals = {}
            for name, val in m.groupdict().items():
                tv = _resolve(val, depth + 1)
                vals[int(name[1:])] = tv if tv is not None else val
            return _PH.sub(lambda mm: vals.get(int(mm.group(1)), mm.group(0)), zh)
    return None


def _wordy(s):
    """True for a piece that is English words (so leaving it untranslated would look wrong)."""
    return sum(c.isalpha() for c in s) >= 3 and " " in s.strip()


def tr(s):
    """The text in the current language."""
    if not s:
        return s
    if LANG == "en" or _raw[0]:
        if _CAPTURE:
            _record(s)
        return s
    hit = _cache.get(s)
    if hit is not None:
        return hit
    key, nums = _normalise(s)
    t = _resolve(key)
    out = _fill(t, nums) if t is not None else s
    if _CAPTURE and out == s:  # in Chinese, a capture lists what is still untranslated
        _record(s)
    if len(_cache) > 40000:
        _cache.clear()
    _cache[s] = out
    return out


def _record(s):
    if _mute[0]:
        return
    key = _normalise(s)[0]
    if key not in _seen and not has_cjk(key) and any(c.isalpha() for c in key):
        _seen[key] = 1


def fragment(s):
    """A piece of a longer text (a wrapped line, a trimmed label): not a key of its own."""
    if _CAPTURE:
        _frag.add(_normalise(s)[0])


def dump_capture():
    if not _CAPTURE:
        return
    try:
        with open(_CAPTURE, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = []
    keys = sorted(set(old) | {k for k in _seen if k not in _frag and not k.endswith("…")})
    with open(_CAPTURE, "w", encoding="utf-8") as f:
        json.dump(keys, f, ensure_ascii=False, indent=0)


if _CAPTURE:
    import atexit
    atexit.register(dump_capture)


# ------------------------------------------------------------------ text layout
_TOKEN = re.compile(r"[A-Za-z0-9_'’\-\.%+/:#@&]+|\s+|.", re.S)
_NO_START = set("，。！？；：、）》」』】…%,.!?;:)")


def wrap(font, s, width):
    """Word wrap for both languages (Chinese breaks between any two characters)."""
    s = tr(str(s))
    with quiet():
        lines = _wrap(font, s, width)
    for ln in lines:
        fragment(ln)
    return lines


def _wrap(font, s, width):
    if has_cjk(s):
        lines, cur = [], ""
        for tok in _TOKEN.findall(s):
            if tok == "\n":
                lines.append(cur)
                cur = ""
                continue
            t = cur + tok
            if font.size(t)[0] <= width or not cur.strip() or tok in _NO_START:
                cur = t
            else:
                lines.append(cur.rstrip())
                cur = tok.lstrip()
        if cur.strip():
            lines.append(cur.rstrip())
    else:
        lines, cur = [], ""
        for w in s.split():
            t = (cur + " " + w).strip()
            if font.size(t)[0] <= width or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    return lines


# ------------------------------------------------------------------ fonts
_cjk_fonts = {}


def cjk_font(size, bold=False):
    key = (size, bold)
    if key not in _cjk_fonts:
        p = _font_path("bold" if bold else "regular") or _font_path("regular")
        f = pygame.font.Font(p, size) if p else pygame.font.Font(None, size)
        _cjk_fonts[key] = f
    return _cjk_fonts[key]


class TFont(pygame.font.Font):
    """A font that draws text in the current language (Chinese text always gets a font that has the glyphs)."""

    def __init__(self, path, size, bold=False, cjk=False):
        super().__init__(path, size)
        self._sz, self._cjk = size, cjk
        if bold:
            self.set_bold(True)

    def _target(self, t):
        if not self._cjk and has_cjk(t):
            return cjk_font(self._sz, self.get_bold())
        return None

    def render(self, text, antialias=True, color=(255, 255, 255), *args, **kw):
        t = tr(str(text))
        f = self._target(t)
        if f is not None:
            return f.render(t, antialias, color, *args, **kw)
        return super().render(t, antialias, color, *args, **kw)

    def size(self, text):
        t = tr(str(text))
        f = self._target(t)
        if f is not None:
            return f.size(t)
        return super().size(t)


def make_font(path, size, bold=False, kind="regular"):
    """The game's font for the current language: in Chinese a CJK font replaces the Latin one."""
    if LANG == "zh":
        p = _font_path("bold" if (bold or kind == "bold") else "regular") or _font_path("regular")
        if p:
            # the default pygame font draws smaller than a TrueType font of the same size
            sz = size if path else max(8, int(size * 0.72))
            return TFont(p, sz, False, cjk=True)
    return TFont(path, size, bold)
