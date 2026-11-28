"""Small immediate-mode-ish widgets for menus, plus the chat box."""
import time
import pygame
from .settings import TEXT, TEXT_DIM, UI_EDGE, UI_PANEL, W
from .util import draw_text, wrap_text
from . import theme as T

ACCENT = T.GOLD


def panel(surf, rect, alpha=225, edge=UI_EDGE, radius=10):
    """Flat square panel in the void-arcade style (radius kept for old call sites, ignored)."""
    T.box(surf, rect, T.SURF, T.LINE if edge == UI_EDGE else edge, 2, max(alpha, 200))


class UI:
    """Collects clickable regions each frame; call begin() before drawing, then click(pos)."""

    def __init__(self, app):
        self.app = app
        self.regions = []
        self.hot = None
        self.last_hot = None    # the hovered button (by its rect), so its hover sound plays once
        self.any_hot = False
        self.drag = None
        self.dd_open = None     # key of the open dropdown
        self.dd_scroll = 0
        self.dd_pending = None  # its list, drawn last (on top of everything) by end()
        self.pk_pending = None  # same for an open picture picker
        self.dd_list = None     # the list's rect this frame

    def begin(self):
        self.pk_pending = None
        if not self.any_hot:  # the mouse left every button: hovering one again plays the sound again
            self.last_hot = None
        self.any_hot = False
        self.regions = []
        self.dd_pending = None
        self.dd_list = None

    def mouse(self):
        return pygame.mouse.get_pos()

    def button(self, surf, rect, label, action, enabled=True, accent=ACCENT, size=28, selected=False, icon=None,
               primary=False, color=None, hint=None):
        """Flat square button. primary: filled with the accent (PLAY / START RUN). color: label colour.
        hint: small right-aligned text (key hint like ENTER)."""
        hover = rect.collidepoint(self.mouse()) and enabled
        if primary and enabled:
            fill = tuple(min(255, c + 18) for c in accent) if hover else accent
            T.box(surf, rect, fill, accent, 2)
            fg = T.BG
        else:
            fill = tuple(c // 6 for c in accent) if selected else (T.SURF_HI if hover else T.SURF)
            T.box(surf, rect, fill, accent if (selected or hover) else T.LINE_HI, 2)
            fg = (color or (accent if selected else T.TEXT)) if enabled else T.FAINT
        f = T.display(max(11, int(size * 0.72)))
        x = rect.centerx
        if icon is not None:
            surf.blit(icon, icon.get_rect(midleft=(rect.x + 10, rect.centery)))
            x += icon.get_width() // 2
        if hint:
            T.text(surf, T.display(max(11, int(size * 0.72)), True), label, (rect.x + 18, rect.centery), fg, "midleft")
            T.text(surf, T.body(13, True), hint, (rect.right - 16, rect.centery), fg if primary else T.MUTED,
                   "midright")
        else:
            T.text(surf, f, T.fit(f, label, rect.width - 12), (x, rect.centery), fg, "center")
        if enabled:
            self.regions.append((rect, action))
        if hover and enabled:
            # keyed by the rect, not id(action): many buttons pass a fresh lambda every frame, which made the
            # hover sound retrigger (loop) while the mouse rested on them
            key = (rect.x, rect.y, rect.w, rect.h)
            self.any_hot = True
            if self.last_hot != key:
                self.app.sound.play("hover", 0.05)
                self.last_hot = key
        return hover

    def slider(self, surf, rect, value, on_change, label=None, fmt="{:.0%}", lo=0.0, hi=1.0, meter=None):
        a = self.app.assets
        if label:
            draw_text(surf, a.font(24), label, (rect.x, rect.y - 24), TEXT)
            draw_text(surf, a.font(22, True), fmt.format(value), (rect.right, rect.y - 24), ACCENT, "topright")
        track = pygame.Rect(rect.x, rect.centery - 4, rect.width, 8)
        pygame.draw.rect(surf, T.LINE, track)
        if meter is not None:
            m = track.copy()
            m.width = int(track.width * max(0.0, min(1.0, meter)))
            pygame.draw.rect(surf, T.GREEN, m)
        k = (value - lo) / (hi - lo)
        fill = track.copy()
        fill.width = int(track.width * k)
        if meter is None:
            pygame.draw.rect(surf, ACCENT, fill)
        knob = pygame.Rect(0, 0, 14, 22)
        knob.center = (int(track.x + track.width * k), track.centery)
        pygame.draw.rect(surf, T.BG, knob.inflate(4, 4))
        pygame.draw.rect(surf, ACCENT, knob)

        def drag(pos):
            kk = max(0.0, min(1.0, (pos[0] - track.x) / track.width))
            on_change(lo + (hi - lo) * kk)
        self.regions.append((rect.inflate(16, 16), ("drag", drag)))

    def toggle(self, surf, rect, value, on_change, label):
        a = self.app.assets
        draw_text(surf, a.font(24), label, (rect.x, rect.centery), TEXT, "midleft")
        sw = pygame.Rect(rect.right - 56, rect.centery - 13, 56, 26)
        T.box(surf, sw, T.GREEN_DIM if value else T.BG, T.GREEN if value else T.LINE_HI, 2)
        k = pygame.Rect(0, 0, 18, 18)
        k.center = (sw.right - 14 if value else sw.x + 14, sw.centery)
        pygame.draw.rect(surf, T.GREEN if value else T.MUTED, k)
        self.regions.append((rect, lambda: on_change(not value)))

    def cycle(self, surf, rect, options, current, on_change, label, names=None):
        """Left/right option picker. options: list of values."""
        a = self.app.assets
        draw_text(surf, a.font(24), label, (rect.x, rect.centery), TEXT, "midleft")
        bw = max(140, min(300, rect.width - a.font(24).size(label)[0] - 16))
        box = pygame.Rect(rect.right - bw, rect.y, bw, rect.height)
        panel(surf, box, 200)
        idx = options.index(current) if current in options else 0
        name = (names or {}).get(current, str(current)) if names else str(current)
        f = a.font(22, True)
        from .i18n import tr
        name = tr(name)
        while f.size(name)[0] > box.width - 70 and len(name) > 4:
            name = name[:-2]
        draw_text(surf, f, name, box.center, ACCENT, "center")
        lb = pygame.Rect(box.x, box.y, 30, box.height)
        rb = pygame.Rect(box.right - 30, box.y, 30, box.height)
        draw_text(surf, a.font(28, True), "<", lb.center, TEXT, "center")
        draw_text(surf, a.font(28, True), ">", rb.center, TEXT, "center")
        if options:
            self.regions.append((lb, lambda: on_change(options[(idx - 1) % len(options)])))
            self.regions.append((rb, lambda: on_change(options[(idx + 1) % len(options)])))
            self.regions.append((box, lambda: on_change(options[(idx + 1) % len(options)])))

    def dropdown(self, surf, rect, options, current, on_change, label, names=None, key=None, label_w=None):
        """A box showing the current choice; click it for a scrollable list of every option."""
        key = key or label
        f = T.body(15)
        lw = label_w if label_w is not None else f.size(label)[0] + 16
        if label:
            T.text(surf, f, label, (rect.x, rect.centery), T.TEXT, "midleft")
        box = pygame.Rect(rect.x + lw, rect.y, rect.width - lw, rect.height)
        is_open = self.dd_open == key
        hover = box.collidepoint(self.mouse())
        T.box(surf, box, T.SURF_HI if (hover or is_open) else T.BG, ACCENT if is_open else T.LINE_HI, 2)
        name = (names or {}).get(current, str(current))
        vf = T.body(15, True)
        T.text(surf, vf, T.fit(vf, name, box.width - 40), (box.x + 12, box.centery), ACCENT, "midleft")
        cx, cy = box.right - 18, box.centery
        pts = [(cx - 6, cy - 3), (cx + 6, cy - 3), (cx, cy + 4)] if not is_open else             [(cx - 6, cy + 3), (cx + 6, cy + 3), (cx, cy - 4)]
        pygame.draw.polygon(surf, T.TEXT_2, pts)
        self.regions.append((box, lambda: self._toggle_dd(key, options, current)))
        if is_open:
            self.dd_pending = (box, list(options), current, on_change, names or {})

    def _toggle_dd(self, key, options, current):
        if self.dd_open == key:
            self.dd_open = None
            return
        self.dd_open = key
        idx = options.index(current) if current in options else 0
        self.dd_scroll = max(0, idx - 3)

    def picker(self, surf, rect, options, current, on_change, info, key):
        """A dropdown with pictures. The box shows the current choice's portrait, name and tag; open, every option
        as a portrait tile in two scrollable columns (drawn on top by end()). info(opt) -> (name, tag, sprite)."""
        is_open = self.dd_open == key
        hover = rect.collidepoint(self.mouse())
        T.box(surf, rect, T.SURF_HI if (hover or is_open) else T.BG, ACCENT if is_open else T.LINE_HI, 2)
        name, tag, spr = info(current)
        tile = pygame.Rect(rect.x + 8, rect.centery - 20, 40, 40)
        self.portrait(surf, tile, spr)
        tx = tile.right + 12
        fn = T.body(16, True)
        T.text(surf, fn, T.fit(fn, name, rect.right - 36 - tx), (tx, rect.centery - 9), ACCENT, "midleft")
        ft = T.body(12)
        T.text(surf, ft, T.fit(ft, tag, rect.right - 36 - tx), (tx, rect.centery + 11), T.MUTED, "midleft")
        cx, cy = rect.right - 18, rect.centery
        pts = [(cx - 6, cy - 3), (cx + 6, cy - 3), (cx, cy + 4)] if not is_open else \
            [(cx - 6, cy + 3), (cx + 6, cy + 3), (cx, cy - 4)]
        pygame.draw.polygon(surf, T.TEXT_2, pts)

        def toggle():
            if self.dd_open == key:
                self.dd_open = None
                return
            self.dd_open = key
            idx = options.index(current) if current in options else 0
            self.dd_scroll = max(0, idx // 2 - 1)
        self.regions.append((rect, toggle))
        if is_open:
            self.pk_pending = (rect, list(options), current, on_change, info)

    def portrait(self, surf, tile, spr):
        T.box(surf, tile, T.BG_DEEP, T.LINE_HI, 1)
        if spr:
            img = self.app.assets.token(spr, tile.w - 4)
            surf.blit(img, img.get_rect(center=tile.center))

    def _end_picker(self, surf):
        box, options, current, on_change, info = self.pk_pending
        cols, row_h = 2, 56
        nrows = (len(options) + cols - 1) // cols
        vis = min(6, nrows)
        self.dd_scroll = max(0, min(self.dd_scroll, nrows - vis))
        w = max(box.width, 520)
        lst = pygame.Rect(box.x, box.bottom + 2, w, vis * row_h + 8)
        if lst.bottom > surf.get_height() - 8:
            lst.bottom = box.y - 2
        lst.right = min(lst.right, surf.get_width() - 8)
        self.dd_list = lst
        sh = pygame.Surface((lst.width + 8, lst.height + 8), pygame.SRCALPHA)
        sh.fill((0, 0, 0, 140))
        surf.blit(sh, (lst.x - 2, lst.y + 4))
        T.box(surf, lst, T.BG_DEEP, ACCENT, 2)
        mouse = self.mouse()
        cw = (lst.width - 14) // cols
        fn, ft = T.body(14, True), T.body(11)
        for r in range(vis):
            for c in range(cols):
                i = (self.dd_scroll + r) * cols + c
                if i >= len(options):
                    continue
                opt = options[i]
                cell = pygame.Rect(lst.x + 4 + c * cw, lst.y + 4 + r * row_h, cw - 4, row_h - 4)
                on = opt == current
                if cell.collidepoint(mouse) or on:
                    pygame.draw.rect(surf, T.GOLD_DIM if on else T.SURF_HI, cell)
                    if on:
                        pygame.draw.rect(surf, ACCENT, cell, 1)
                name, tag, spr = info(opt)
                tile = pygame.Rect(cell.x + 6, cell.centery - 20, 40, 40)
                self.portrait(surf, tile, spr)
                tx = tile.right + 10
                T.text(surf, fn, T.fit(fn, name, cell.right - 6 - tx), (tx, cell.centery - 8),
                       ACCENT if on else T.TEXT, "midleft")
                T.text(surf, ft, T.fit(ft, tag, cell.right - 6 - tx), (tx, cell.centery + 10), T.MUTED, "midleft")

                def pick(o=opt):
                    on_change(o)
                    self.dd_open = None
                self.regions.append((cell, pick))
        if nrows > vis:
            track = pygame.Rect(lst.right - 6, lst.y + 4, 3, lst.height - 8)
            pygame.draw.rect(surf, T.LINE, track)
            th = max(16, int(track.height * vis / nrows))
            ty = track.y + int((track.height - th) * self.dd_scroll / max(1, nrows - vis))
            pygame.draw.rect(surf, ACCENT, (track.x, ty, 3, th))

    def end(self, surf):
        """Draw the open dropdown's list on top; call at the end of a scene's draw()."""
        if self.pk_pending is not None:
            self._end_picker(surf)
            return
        if self.dd_pending is None:
            self.dd_open = None  # its dropdown is gone (panel closed): nothing stays open
            return
        box, options, current, on_change, names = self.dd_pending
        row_h, rows = 32, min(9, len(options))
        self.dd_scroll = max(0, min(self.dd_scroll, len(options) - rows))
        lst = pygame.Rect(box.x, box.bottom + 2, box.width, row_h * rows + 4)
        if lst.bottom > surf.get_height() - 8:
            lst.bottom = box.y - 2
        self.dd_list = lst
        sh = pygame.Surface((lst.width + 8, lst.height + 8), pygame.SRCALPHA)
        sh.fill((0, 0, 0, 120))
        surf.blit(sh, (lst.x - 2, lst.y + 4))
        T.box(surf, lst, T.BG_DEEP, ACCENT, 2)
        mouse = self.mouse()
        f = T.body(15)
        for i in range(rows):
            opt = options[self.dd_scroll + i]
            r = pygame.Rect(lst.x + 2, lst.y + 2 + i * row_h, lst.width - 4, row_h)
            on = opt == current
            if r.collidepoint(mouse) or on:
                pygame.draw.rect(surf, T.GOLD_DIM if on else T.SURF_HI, r)
            name = names.get(opt, str(opt))
            T.text(surf, f, T.fit(f, name, r.width - 30), (r.x + 12, r.centery), ACCENT if on else T.TEXT, "midleft")

            def pick(o=opt):
                on_change(o)
                self.dd_open = None
            self.regions.append((r, pick))
        if len(options) > rows:
            track = pygame.Rect(lst.right - 6, lst.y + 4, 3, lst.height - 8)
            pygame.draw.rect(surf, T.LINE, track)
            th = max(16, int(track.height * rows / len(options)))
            ty = track.y + int((track.height - th) * self.dd_scroll / max(1, len(options) - rows))
            pygame.draw.rect(surf, ACCENT, (track.x, ty, 3, th))

    def wheel(self, dy):
        """Scroll an open dropdown; True if the wheel was used."""
        if self.dd_open is None or self.dd_list is None:
            return False
        if self.dd_list.collidepoint(self.mouse()):
            self.dd_scroll = max(0, self.dd_scroll - dy)
            return True
        return False

    def click(self, pos):
        if self.dd_open is not None:  # a click anywhere outside the open list just closes it
            inside = self.dd_list is not None and self.dd_list.collidepoint(pos)
            if not inside:
                self.dd_open = None
                return True
        for rect, action in reversed(self.regions):
            if rect.collidepoint(pos):
                if isinstance(action, tuple) and action[0] == "drag":
                    self.drag = action[1]
                    action[1](pos)
                else:
                    self.app.sound.play("click")
                    action()
                return True
        return False

    def motion(self, pos, buttons):
        if self.drag and buttons[0]:
            self.drag(pos)

    def release(self):
        self.drag = None


class TextInput:
    def __init__(self, text="", maxlen=60, allowed=None):
        self.text = text
        self.maxlen = maxlen
        self.active = False
        self.allowed = allowed

    def handle(self, e):
        """Returns 'enter', 'escape', True (changed) or None."""
        if not self.active:
            return None
        if e.type == pygame.TEXTINPUT:
            t = e.text
            if self.allowed:
                t = "".join(ch for ch in t if ch in self.allowed)
            self.text = (self.text + t)[:self.maxlen]
            return True
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
                return True
            if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return "enter"
            if e.key == pygame.K_ESCAPE:
                return "escape"
            if e.key == pygame.K_v and (e.mod & pygame.KMOD_CTRL):
                try:
                    clip = pygame.scrap.get_text() if hasattr(pygame.scrap, "get_text") else ""
                except Exception:
                    clip = ""
                if clip:
                    self.text = (self.text + clip.strip())[:self.maxlen]
                return True
            return True  # swallow other keys while typing
        return None

    def draw(self, surf, assets, rect, placeholder="", size=26):
        T.box(surf, rect, T.BG, ACCENT if self.active else T.LINE_HI, 2 if self.active else 1)
        f = T.body(max(12, int(size * 0.62)))
        txt = self.text or placeholder
        col = T.TEXT if self.text else T.FAINT
        from .i18n import verbatim
        if self.text:
            with verbatim():  # typed text is shown exactly as typed
                img = f.render(txt, True, col)
        else:
            img = f.render(txt, True, col)
        clip = rect.inflate(-16, 0)
        x = clip.x
        if img.get_width() > clip.width:
            x = clip.right - img.get_width()
        prev = surf.get_clip()
        surf.set_clip(clip)
        surf.blit(img, (x, rect.centery - img.get_height() // 2))
        if self.active and int(time.time() * 2) % 2 == 0:
            with verbatim():
                cx = x + (f.size(self.text)[0] if self.text else 0) + 2
            pygame.draw.line(surf, T.TEXT, (cx, rect.y + 8), (cx, rect.bottom - 8), 2)
        surf.set_clip(prev)


class Chat:
    """Chat log + input. Press ENTER to type, ENTER to send, ESC to cancel."""

    def __init__(self, app):
        self.app = app
        self.lines = []  # [name, text, color, time]
        self.input = TextInput(maxlen=120)

    @property
    def typing(self):
        return self.input.active

    def open(self):
        self.input.active = True
        self.input.text = ""
        try:
            pygame.key.start_text_input()
        except Exception:
            pass

    def close(self):
        self.input.active = False

    def add(self, name, text, color=(235, 230, 245)):
        self.lines.append([name, text, tuple(color), time.time()])
        self.lines = self.lines[-60:]
        self.app.sound.play("chat", 0.1)

    def system(self, text, color=(180, 175, 200)):
        self.lines.append(["", text, tuple(color), time.time()])
        self.lines = self.lines[-60:]

    def handle(self, e):
        """Returns text to send (str) when the user submits a message, True if the event was consumed."""
        if not self.input.active:
            if e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.open()
                return True
            return None
        r = self.input.handle(e)
        if r == "enter":
            text = self.input.text.strip()
            self.close()
            return text or True
        if r == "escape":
            self.close()
            return True
        return True if r else None

    def draw(self, surf, assets, rect, fade=True, max_lines=8):
        now = time.time()
        shown = self.lines[-max_lines:]
        if fade and not self.typing:
            shown = [ln for ln in shown if now - ln[3] < 9]
        if self.typing and fade:
            T.box(surf, rect, T.BG_DEEP, T.LINE_HI, 1, 200)
        f = T.body(14)
        y = rect.bottom - (40 if self.typing and fade else 8)
        for name, text, col, t in reversed(shown):
            alpha = 255 if (self.typing or not fade) else int(255 * max(0, min(1, (9 - (now - t)) / 1.5)))
            full = f"{name}: {text}" if name else text
            from .i18n import verbatim, tr
            if not name:  # system lines are the game's own text
                full = tr(full)
            with verbatim():  # what players typed stays as typed
                lines = wrap_text(f, full, rect.width - 20)
            for line in reversed(lines):
                y -= 19
                if y < rect.y + 4:
                    break
                with verbatim():
                    img = f.render(line, True, col)
                    sh = f.render(line, True, (0, 0, 0))
                img.set_alpha(alpha)
                sh.set_alpha(alpha)
                surf.blit(sh, (rect.x + 11, y + 1))
                surf.blit(img, (rect.x + 10, y))
        if self.typing and fade:
            self.input.draw(surf, assets, pygame.Rect(rect.x + 6, rect.bottom - 36, rect.width - 12, 30),
                            "Type a message... (ENTER send, ESC cancel)", 22)
