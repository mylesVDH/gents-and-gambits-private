"""Small immediate-mode-ish widgets for menus, plus the chat box."""
import time
import pygame
from .settings import TEXT, TEXT_DIM, UI_EDGE, UI_PANEL, W
from .util import draw_text, wrap_text

ACCENT = (255, 215, 90)


def panel(surf, rect, alpha=225, edge=UI_EDGE, radius=10):
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(s, (*UI_PANEL, alpha), s.get_rect(), border_radius=radius)
    surf.blit(s, rect.topleft)
    pygame.draw.rect(surf, edge, rect, 2, border_radius=radius)


class UI:
    """Collects clickable regions each frame; call begin() before drawing, then click(pos)."""

    def __init__(self, app):
        self.app = app
        self.regions = []
        self.hot = None
        self.last_hot = None
        self.drag = None

    def begin(self):
        self.regions = []

    def mouse(self):
        return pygame.mouse.get_pos()

    def button(self, surf, rect, label, action, enabled=True, accent=ACCENT, size=28, selected=False, icon=None):
        a = self.app.assets
        hover = rect.collidepoint(self.mouse()) and enabled
        edge = accent if (hover or selected) else UI_EDGE
        panel(surf, rect, 240 if hover else 215, edge)
        if selected:
            pygame.draw.rect(surf, accent, rect, 3, border_radius=10)
        if hover:
            glow = pygame.Surface(rect.size, pygame.SRCALPHA)
            glow.fill((*accent, 28))
            surf.blit(glow, rect.topleft)
        x = rect.centerx
        if icon is not None:
            surf.blit(icon, icon.get_rect(midleft=(rect.x + 10, rect.centery)))
            x += icon.get_width() // 2
        draw_text(surf, a.font(size, True), label, (x, rect.centery), TEXT if enabled else TEXT_DIM, "center")
        if enabled:
            self.regions.append((rect, action))
        if hover and self.last_hot != id(action) and enabled:
            self.app.sound.play("hover", 0.05)
            self.last_hot = id(action)
        return hover

    def slider(self, surf, rect, value, on_change, label=None, fmt="{:.0%}", lo=0.0, hi=1.0, meter=None):
        a = self.app.assets
        if label:
            draw_text(surf, a.font(24), label, (rect.x, rect.y - 24), TEXT)
            draw_text(surf, a.font(22, True), fmt.format(value), (rect.right, rect.y - 24), ACCENT, "topright")
        track = pygame.Rect(rect.x, rect.centery - 4, rect.width, 8)
        pygame.draw.rect(surf, (40, 36, 56), track, border_radius=4)
        if meter is not None:
            m = track.copy()
            m.width = int(track.width * max(0.0, min(1.0, meter)))
            pygame.draw.rect(surf, (90, 220, 110), m, border_radius=4)
        k = (value - lo) / (hi - lo)
        fill = track.copy()
        fill.width = int(track.width * k)
        if meter is None:
            pygame.draw.rect(surf, ACCENT, fill, border_radius=4)
        knob = (int(track.x + track.width * k), track.centery)
        pygame.draw.circle(surf, (20, 18, 28), knob, 11)
        pygame.draw.circle(surf, ACCENT, knob, 9)

        def drag(pos):
            kk = max(0.0, min(1.0, (pos[0] - track.x) / track.width))
            on_change(lo + (hi - lo) * kk)
        self.regions.append((rect.inflate(16, 16), ("drag", drag)))

    def toggle(self, surf, rect, value, on_change, label):
        a = self.app.assets
        draw_text(surf, a.font(24), label, (rect.x, rect.centery), TEXT, "midleft")
        sw = pygame.Rect(rect.right - 56, rect.centery - 13, 56, 26)
        pygame.draw.rect(surf, (90, 200, 110) if value else (60, 55, 80), sw, border_radius=13)
        pygame.draw.circle(surf, (240, 240, 245), (sw.right - 13 if value else sw.x + 13, sw.centery), 10)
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

    def click(self, pos):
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
        panel(surf, rect, 235, ACCENT if self.active else UI_EDGE, 8)
        f = assets.font(size)
        txt = self.text or placeholder
        col = TEXT if self.text else TEXT_DIM
        img = f.render(txt, True, col)
        clip = rect.inflate(-16, 0)
        x = clip.x
        if img.get_width() > clip.width:
            x = clip.right - img.get_width()
        prev = surf.get_clip()
        surf.set_clip(clip)
        surf.blit(img, (x, rect.centery - img.get_height() // 2))
        if self.active and int(time.time() * 2) % 2 == 0:
            cx = x + (f.size(self.text)[0] if self.text else 0) + 2
            pygame.draw.line(surf, TEXT, (cx, rect.y + 8), (cx, rect.bottom - 8), 2)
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
        if self.typing or not fade:
            panel(surf, rect, 170, UI_EDGE, 8)
        f = assets.font(22)
        y = rect.bottom - (40 if self.typing or not fade else 8)
        for name, text, col, t in reversed(shown):
            alpha = 255 if (self.typing or not fade) else int(255 * max(0, min(1, (9 - (now - t)) / 1.5)))
            full = f"{name}: {text}" if name else text
            for line in reversed(wrap_text(f, full, rect.width - 20)):
                y -= 22
                if y < rect.y + 4:
                    break
                img = f.render(line, True, col)
                img.set_alpha(alpha)
                sh = f.render(line, True, (0, 0, 0))
                sh.set_alpha(alpha)
                surf.blit(sh, (rect.x + 11, y + 1))
                surf.blit(img, (rect.x + 10, y))
        if self.typing:
            self.input.draw(surf, assets, pygame.Rect(rect.x + 6, rect.bottom - 36, rect.width - 12, 30),
                            "Type a message... (ENTER send, ESC cancel)", 22)
