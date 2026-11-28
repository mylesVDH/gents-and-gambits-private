"""Menus: main menu, join, the co-op lobby (with the 2018 cheat menu), settings, enemy index, achievements."""
import math
import random
import time
import pygame
from .settings import W, H, TITLE, TEXT, TEXT_DIM, GOLD, UI_EDGE
from .util import draw_text, wrap_text, V
from .widgets import UI, TextInput, panel, ACCENT
from . import theme as T
from .changelog import UPDATES
from .net import local_ips, DEFAULT_PORT, MAX_PLAYERS
from .session import Session, clean_name
from .achievements import ACHIEVEMENTS
from .voice import capture_devices
from .audio import TRACKS
from . import content as C

ALL_SPRITES = ([c["sprite"] for c in C.CHARACTERS] + [e["sprite"] for e in C.ENEMIES.values()
                                                       if not e["sprite"].startswith("_")]
               + [b["sprite"] for b in C.BOSSES.values()])


class Backdrop:
    """Drifting, darkened faces behind every menu."""

    def __init__(self, assets, n=26):
        self.assets = assets
        self.t = 0.0
        self.items = []
        for _ in range(n):
            self.items.append([random.choice(ALL_SPRITES), V(random.uniform(0, W), random.uniform(0, H)),
                               V(random.uniform(-25, 25), random.uniform(-15, 15)), random.randint(50, 120)])

    def update(self, dt):
        self.t += dt
        for it in self.items:
            it[1] += it[2] * dt
            it[1].x %= W + 200
            it[1].y %= H + 200

    def draw(self, surf):
        T.grid_bg(surf, None, T.BG, (28, 21, 39), 48, (self.t * 6, self.t * 3))
        for key, pos, _, size in self.items:
            img = self.assets.get(key, size, variant="dark")
            img.set_alpha(110)
            surf.blit(img, (pos.x - 100, pos.y - 100))
            img.set_alpha(255)
            img2 = self.assets.get(key, size)
            img2.set_alpha(14)
            surf.blit(img2, (pos.x - 100, pos.y - 100))
            img2.set_alpha(255)
        vign = self.assets.__dict__.setdefault("_vign", None)
        if vign is None:
            vign = pygame.Surface((W, H), pygame.SRCALPHA)
            for i in range(40):
                pygame.draw.rect(vign, (0, 0, 0, 5), (i * 4, i * 3, W - i * 8, H - i * 6), 6)
            self.assets._vign = vign
        surf.blit(vign, (0, 0))


class MenuScene:
    music = "menu"

    def __init__(self, app):
        self.app = app
        self.ui = UI(app)
        self.bg = Backdrop(app.assets)

    def handle(self, e):
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self.ui.click(e.pos)
        elif e.type == pygame.MOUSEMOTION:
            self.ui.motion(e.pos, e.buttons)
        elif e.type == pygame.MOUSEBUTTONUP:
            self.ui.release()

    def update(self, dt):
        self.bg.update(dt)
        self.app.sound.music("menu")

    def header(self, surf, title, sub=None):
        T.text(surf, T.display(36), title, (32, 20), T.TEXT)
        if sub:
            T.text(surf, T.body(15), sub, (34, 66), T.MUTED)
        self.essence_chip(surf, (W - 32, 28))

    def essence_chip(self, surf, topright):
        x, y = topright
        f = T.display(24)
        val = str(self.app.meta.essence)
        w = f.size(val)[0]
        r = pygame.Rect(0, 0, w + 54, 40)
        r.topright = (x, y)
        T.box(surf, r, T.SURF, T.LINE_HI, 2)
        c = (r.x + 20, r.centery)
        pygame.draw.polygon(surf, T.VIOLET, [(c[0], c[1] - 11), (c[0] + 9, c[1]), (c[0], c[1] + 11), (c[0] - 9, c[1])], 2)
        pygame.draw.polygon(surf, T.VIOLET, [(c[0], c[1] - 5), (c[0] + 4, c[1]), (c[0], c[1] + 5), (c[0] - 4, c[1])])
        T.text(surf, f, val, (r.x + 38, r.centery), T.TEXT, "midleft")
        return r


# =============================================================================== main menu
class MainMenu(MenuScene):
    def __init__(self, app, message=""):
        super().__init__(app)
        self.message = message
        self.msg_t = 6.0 if message else 0
        self.t = 0.0
        self.name = TextInput(app.meta.settings.get("name", "Player"), 16)
        self.show_log = False
        self.log_scroll = 0

    def handle(self, e):
        if self.name.active:
            r = self.name.handle(e)
            if r in ("enter", "escape"):
                self.commit_name()
            if r is not None:
                return
        if self.show_log:
            if e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                self.show_log = False
                return
            if e.type == pygame.MOUSEWHEEL:
                self.log_scroll = max(0, self.log_scroll - e.y * 40)
                return
        elif e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.go_solo()
            return
        super().handle(e)

    def commit_name(self):
        self.name.active = False
        self.app.meta.settings["name"] = clean_name(self.name.text)
        self.name.text = self.app.meta.settings["name"]
        self.app.meta.save()

    def update(self, dt):
        super().update(dt)
        self.t += dt
        self.msg_t -= dt

    def go_solo(self):
        self.commit_name()
        self.app.set_scene(LobbyScene(self.app, Session.solo(self.app)))

    def go_host(self):
        self.commit_name()
        port = int(self.app.meta.settings.get("port", DEFAULT_PORT))
        try:
            s = Session.hosting(self.app, port)
        except OSError as e:
            self.message, self.msg_t = f"Could not host on port {port}: {e.strerror or e}", 6
            return
        self.app.set_scene(LobbyScene(self.app, s))

    def open_mirror(self):
        self.commit_name()
        lob = LobbyScene(self.app, Session.solo(self.app))
        lob.tab = "mirror"
        self.app.set_scene(lob)

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        m = self.app.meta
        # ---- left: wordmark + navigation
        x0 = 72
        T.text(surf, T.display(96), "GENTS &", (x0 - 4, 44), T.GOLD)
        T.text(surf, T.display(96), "GAMBITS", (x0 - 4, 132), T.GOLD)
        ny = 268
        self.ui.button(surf, pygame.Rect(x0, ny, 400, 60), "PLAY SOLO", self.go_solo, size=30, primary=True,
                       hint="ENTER")
        self.ui.button(surf, pygame.Rect(x0, ny + 70, 400, 52), "HOST CO-OP", self.go_host, size=27, hint="up to 8")
        self.ui.button(surf, pygame.Rect(x0, ny + 132, 400, 52), "JOIN GAME",
                       lambda: self.app.set_scene(JoinScene(self.app)), size=27, hint="IP or code")
        bw = (400 - 20) // 3
        for i, (label, scene) in enumerate([("INDEX", IndexScene), ("TROPHIES", AchievementsScene),
                                            ("SETTINGS", SettingsScene)]):
            self.ui.button(surf, pygame.Rect(x0 + i * (bw + 10), ny + 194, bw, 48), label,
                           lambda sc=scene: self.app.set_scene(sc(self.app, self)), size=21)
        self.ui.button(surf, pygame.Rect(x0, ny + 252, 120, 40), "QUIT", self.app.quit, size=19, color=T.RED)

        # ---- right column
        rx, rw = 600, W - 72 - 600
        T.caps(surf, "PLAYER NAME", (rx, 52), T.MUTED, 13)
        nr = pygame.Rect(rx, 74, rw, 46)
        self.name.draw(surf, self.app.assets, nr, "Player")
        self.ui.regions.append((nr, lambda: setattr(self.name, "active", True)))
        if not self.name.active:
            T.text(surf, T.body(12), "click to edit", (nr.right - 12, nr.centery), T.FAINT, "midright")

        er = pygame.Rect(rx, 140, rw, 76)
        T.box(surf, er)
        c = (er.x + 34, er.centery)
        pygame.draw.polygon(surf, T.VIOLET, [(c[0], c[1] - 15), (c[0] + 11, c[1]), (c[0], c[1] + 15), (c[0] - 11, c[1])], 2)
        pygame.draw.polygon(surf, T.VIOLET, [(c[0], c[1] - 7), (c[0] + 5, c[1]), (c[0], c[1] + 7), (c[0] - 5, c[1])])
        T.caps(surf, "ESSENCE", (er.x + 62, er.y + 14), T.MUTED, 12)
        T.text(surf, T.display(28), str(m.essence), (er.x + 62, er.y + 32), T.TEXT)
        self.ui.button(surf, pygame.Rect(er.right - 160, er.centery - 22, 140, 44), "UPGRADES", self.open_mirror,
                       accent=T.VIOLET, size=21, color=(227, 210, 255))

        lr = pygame.Rect(rx, 232, rw, 214)
        T.box(surf, lr)
        T.caps(surf, "LAST RUN", (lr.x + 22, lr.y + 18), T.MUTED, 13)
        last = m.last_run
        if last:
            ch = next((c for c in C.CHARACTERS if c["id"] == last.get("char")), C.CHARACTERS[0])
            T.text(surf, T.body(13), f"{ch['name']} · {last.get('weapon', '')}", (lr.right - 22, lr.y + 18), T.MUTED,
                   "topright")
            won = last.get("victory")
            col = T.GOLD if won else T.PINK
            tag = pygame.Rect(lr.x + 22, lr.y + 50, 72, 72)
            T.box(surf, tag, T.SURF_HI, col, 2)
            T.text(surf, T.display(22), f"F{last.get('floor', 0) + 1}-{last.get('sub', 0) + 1}", tag.center,
                   col, "center")
            T.text(surf, T.display(24), last.get("floor_name", ""), (tag.right + 18, tag.y + 10), T.TEXT)
            T.text(surf, T.body(15), "Victory" if won else "Run over", (tag.right + 18, tag.y + 42), col)
            mins, secs = divmod(int(last.get("time", 0)), 60)
            stats = [("TIME", f"{mins:02d}:{secs:02d}"), ("KILLS", str(last.get("kills", 0))),
                     ("BOSSES", str(last.get("bosses", 0)))]
            cw = (lr.width - 44 - 20) // 3
            for i, (k, v) in enumerate(stats):
                b = pygame.Rect(lr.x + 22 + i * (cw + 10), lr.bottom - 74, cw, 56)
                T.box(surf, b, T.BG, None, 0)
                T.text(surf, T.body(12), k, (b.x + 12, b.y + 8), T.MUTED)
                T.text(surf, T.display(20), v, (b.x + 12, b.y + 26), T.TEXT)
        else:
            T.text(surf, T.body(16), "No runs yet. Press ENTER to start one.", (lr.x + 22, lr.y + 60), T.TEXT_2)

        fr = pygame.Rect(rx, 462, rw, 98)
        T.box(surf, fr)
        T.caps(surf, "DEEPEST REACHED", (fr.x + 22, fr.y + 18), T.MUTED, 13)
        n = len(C.FLOORS)
        best = min(m.best_floor, n)
        cw = (fr.width - 44 - 8 * (n - 1)) / n
        for i, fl in enumerate(C.FLOORS):
            x = fr.x + 22 + i * (cw + 8)
            col = T.GOLD if i < best - 1 else (T.PINK if i == best - 1 else T.LINE)
            pygame.draw.rect(surf, col, (int(x), fr.y + 52, int(cw), 6))
            name = fl["name"].replace("The ", "")
            T.text(surf, T.body(12), T.fit(T.body(12), name, int(cw)), (int(x), fr.y + 66),
                   T.PINK_SOFT if i == best - 1 else (T.TEXT_2 if i < best else T.FAINT))
        got = len(m.achievements)
        line = f"Runs {m.runs}  ·  Wins {m.wins}  ·  Trophies {got}/{len(ACHIEVEMENTS)}  ·  Index {len(m.bestiary)}"
        T.text(surf, T.body(14), line, (rx, 580), T.MUTED)
        # ---- update log card
        up = UPDATES[0]
        cr = pygame.Rect(x0, 572, 400, 116)
        T.box(surf, cr)
        T.caps(surf, "WHAT'S NEW", (cr.x + 18, cr.y + 14), T.MUTED, 12)
        T.text(surf, T.body(12), f"v{up['version']} · {up['date']}", (cr.right - 18, cr.y + 14), T.FAINT, "topright")
        T.text(surf, T.display(17), up["title"], (cr.x + 18, cr.y + 34), T.GOLD)
        for i, note in enumerate(up["notes"][:2]):
            T.text(surf, T.body(13), T.fit(T.body(13), "· " + note, cr.width - 130), (cr.x + 18, cr.y + 62 + i * 19),
                   T.TEXT_2)
        self.ui.button(surf, pygame.Rect(cr.right - 108, cr.bottom - 44, 92, 32), "VIEW ALL",
                       lambda: setattr(self, "show_log", True), size=16)
        if self.msg_t > 0 and self.message:
            T.text(surf, T.body(18, True), self.message, (W // 2, H - 28), T.RED, "center")
        if self.show_log:
            self.draw_log(surf)

    def draw_log(self, surf):
        self.ui.regions = []
        T.dim(surf, T.BG_DEEP, 225)
        r = pygame.Rect(W // 2 - 380, 40, 760, H - 80)
        T.box(surf, r, T.SURF, T.GOLD, 2)
        T.text(surf, T.display(30), "UPDATE LOG", (r.x + 28, r.y + 20), T.TEXT)
        self.ui.button(surf, pygame.Rect(r.right - 150, r.y + 18, 128, 40), "CLOSE [ESC]",
                       lambda: setattr(self, "show_log", False), size=18)
        view = pygame.Rect(r.x + 2, r.y + 76, r.width - 4, r.height - 78)
        L = pygame.Surface((view.width, 3000), pygame.SRCALPHA)
        y = 8
        for i, up in enumerate(UPDATES):
            col = T.GOLD if i == 0 else T.TEXT
            T.text(L, T.display(20), f"v{up['version']}  ·  {up['title']}", (26, y), col)
            T.text(L, T.body(13), up["date"], (view.width - 26, y + 6), T.FAINT, "topright")
            y += 34
            for note in up["notes"]:
                for j, ln in enumerate(T.wrap(T.body(15), note, view.width - 80)):
                    T.text(L, T.body(15), ("·  " if j == 0 else "   ") + ln, (34, y), T.TEXT_2)
                    y += 22
            y += 14
            pygame.draw.line(L, T.LINE, (26, y - 6), (view.width - 26, y - 6))
            y += 8
        max_scroll = max(0, y - view.height)
        self.log_scroll = min(self.log_scroll, max_scroll)
        surf.blit(L, view.topleft, pygame.Rect(0, self.log_scroll, view.width, view.height))
        if max_scroll:
            T.text(surf, T.body(12, True), "scroll for more", (r.right - 20, r.bottom - 10), T.MUTED, "bottomright")


# =============================================================================== join
class JoinScene(MenuScene):
    def __init__(self, app):
        super().__init__(app)
        st = app.meta.settings
        self.addr = TextInput(f"{st.get('last_host', '127.0.0.1')}", 60, allowed="0123456789.:abcdefghijklmnopqrstuvwxyz-ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        self.addr.active = True
        self.session = None
        self.status = ""

    def handle(self, e):
        r = self.addr.handle(e)
        if r == "enter":
            self.connect()
            return
        if r == "escape":
            self.back()
            return
        if r is not None:
            return
        super().handle(e)

    def back(self):
        if self.session:
            self.session.close()
        self.app.set_scene(MainMenu(self.app))

    def connect(self):
        text = self.addr.text.strip()
        if not text:
            return
        host, port = text, int(self.app.meta.settings.get("port", DEFAULT_PORT))
        if text.count(":") == 1:
            host, p = text.split(":")
            try:
                port = int(p)
            except ValueError:
                self.status = "Bad port"
                return
        self.app.meta.settings["last_host"] = text
        self.app.meta.save()
        if self.session:
            self.session.close()
        self.session = Session.joining(self.app, host, port)
        self.status = f"Connecting to {host}:{port}..."

    def update(self, dt):
        super().update(dt)
        s = self.session
        if s is None:
            return
        for kind, pid, m in s.poll():
            if kind == "closed":
                self.status = s.error or "Could not connect"
                s.close()
                self.session = None
                return
        if s.client.state == "connected" and s.me is not None:
            self.app.set_scene(LobbyScene(self.app, s))

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        a = self.app.assets
        self.header(surf, "JOIN CO-OP", "Ask the host for their IP address (shown in their lobby)")
        r = pygame.Rect(W // 2 - 330, 200, 660, 300)
        panel(surf, r)
        draw_text(surf, a.font(28, True), "Host address", (r.x + 30, r.y + 30), TEXT)
        self.addr.draw(surf, a, pygame.Rect(r.x + 30, r.y + 66, r.width - 60, 50), "e.g. 192.168.1.20 or 100.64.0.5:47474")
        self.ui.regions.append((pygame.Rect(r.x + 30, r.y + 66, r.width - 60, 50),
                                lambda: setattr(self.addr, "active", True)))
        self.ui.button(surf, pygame.Rect(r.x + 30, r.y + 140, 290, 56), "CONNECT", self.connect,
                       accent=(120, 255, 140))
        self.ui.button(surf, pygame.Rect(r.right - 320, r.y + 140, 290, 56), "BACK", self.back)
        draw_text(surf, a.font(26), self.status, (r.centerx, r.y + 225), ACCENT, "midtop")
        tips = ["Same Wi-Fi/LAN: use the host's local IP (192.168...).",
                "Over the internet: the host forwards TCP port 47474, or everyone joins the same",
                "Tailscale / ZeroTier / Radmin VPN network and you use that IP."]
        for i, t in enumerate(tips):
            draw_text(surf, a.font(22), t, (W // 2, 530 + i * 26), TEXT_DIM, "midtop")


# =============================================================================== lobby
class LobbyScene(MenuScene):
    CHEAT_CODE = "2018"

    def __init__(self, app, session):
        super().__init__(app)
        self.session = session
        self.tab = "character"
        m = app.meta
        ids = [c["id"] for c in C.CHARACTERS]
        self.sel = ids.index(m.last_char) if m.last_char in ids else 0
        self.code = ""
        self.cheats_open = False
        self.cheat = dict(god=False, start_floor=0, boss="", items=0, gold=0, enemy="")
        self.msg = ""
        self.msg_t = 0.0
        self.confirm_reset = 0.0
        self.hover_char = None
        session.in_game = False
        if session.mode == "host":
            session.host.accepting = True
        if session.me is not None and session.mode != "client":
            session.me["upgrades"] = dict(m.upgrades)

    def say(self, msg):
        self.msg, self.msg_t = msg, 3.0

    # ------------------------------------------------------------ actions
    def pick(self, i):
        ch = C.CHARACTERS[i]
        m = self.app.meta
        if ch["id"] not in m.unlocked:
            if self.sel == i:
                if m.unlock(ch["id"]):
                    self.say(f"Unlocked {ch['name']}!")
                    self.app.sound.play("achievement")
                    self.app.tracker.check()
                else:
                    self.say(f"Need {ch['cost']} essence")
            self.sel = i
            return
        self.sel = i
        m.last_char = ch["id"]
        m.save()
        self.session.set_char(ch["id"])

    def leave(self):
        self.session.close()
        self.app.set_scene(MainMenu(self.app))

    def start(self, boss=None, floor_now=False, enemy=None):
        s = self.session
        m = self.app.meta
        ch = C.CHARACTERS[self.sel]
        if ch["id"] not in m.unlocked:
            self.say("That character is locked")
            return
        if s.mode == "client":
            s.set_ready(not s.me["ready"])
            return
        not_ready = [p["name"] for p in s.players.values() if not p["ready"]]
        if not_ready and boss is None and not floor_now and enemy is None:
            self.say("Waiting for: " + ", ".join(not_ready))
            return
        from .run import Run
        from .scenes import GameScene
        opts = {}
        c = self.cheat
        if c["god"]:
            opts["god"] = True
        if c["start_floor"] or floor_now:
            opts["start_floor"] = c["start_floor"]
        if c["items"]:
            opts["items"] = c["items"]
        if c["gold"]:
            opts["gold"] = c["gold"]
        if boss:
            opts["boss"] = boss
        if enemy:
            opts["enemy_test"] = enemy
        if opts:
            opts["cheats"] = True
        s.me["char"] = ch["id"]
        s.me["upgrades"] = dict(m.upgrades)
        m.difficulty = s.difficulty
        m.save()
        run = Run(self.app, s.roster(), s.difficulty, opts, local_pid=s.local_pid)
        if s.mode == "host":
            s.host.broadcast({"t": "start", "cheats": bool(opts)})
        self.app.set_scene(GameScene(self.app, run, s))

    # ------------------------------------------------------------- events
    def handle(self, e):
        s = self.session
        r = s.chat.handle(e)
        if r is not None:
            if isinstance(r, str):
                if s.online:
                    s.say(r)
                else:
                    s.chat.add(s.me["name"], r)
            return
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                if self.cheats_open:
                    self.cheats_open = False
                else:
                    self.leave()
                return
            if e.unicode and e.unicode.isdigit():
                self.code = (self.code + e.unicode)[-4:]
                if self.code == self.CHEAT_CODE:
                    self.cheats_open = True
                    self.code = ""
                    self.app.sound.play("achievement")
                    self.app.tracker.event("cheat_menu")
            elif e.key in (pygame.K_LEFT, pygame.K_a):
                self.pick((self.sel - 1) % len(C.CHARACTERS))
            elif e.key in (pygame.K_RIGHT, pygame.K_d):
                self.pick((self.sel + 1) % len(C.CHARACTERS))
        super().handle(e)

    def update(self, dt):
        super().update(dt)
        self.msg_t -= dt
        self.confirm_reset -= dt
        s = self.session
        events = s.poll()
        for i, (kind, pid, m) in enumerate(events):
            if kind == "closed":
                err = s.error
                s.close()
                self.app.set_scene(MainMenu(self.app, message=err))
                return
            t = m.get("t") if m else None
            if s.mode == "client" and t == "start":
                from .scenes import ClientGameScene
                self.app.tracker.enabled = not m.get("cheats")
                s.backlog = events[i + 1:] + s.backlog
                self.app.set_scene(ClientGameScene(self.app, s))
                return
        s.voice_tick(dt)

    # --------------------------------------------------------------- draw
    def copy_address(self):
        s = self.session
        txt = f"{(local_ips() or ['127.0.0.1'])[0]}:{s.host.port}"
        try:
            pygame.scrap.put_text(txt)
            self.say("Address copied")
        except Exception:
            self.say(txt)

    def set_voice_mode(self, mode):
        self.app.meta.settings["voice_mode"] = mode
        self.app.apply_settings()
        self.app.meta.save()
        try:
            self.app.voice.start()
        except Exception:
            pass

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        self.hover_char = None
        s = self.session
        # ---- header
        self.ui.button(surf, pygame.Rect(32, 26, 110, 44), "<  BACK", self.leave, size=21)
        T.text(surf, T.display(36), "LOBBY" if s.mode != "solo" else "SOLO RUN", (160, 24), T.TEXT)
        hx = 160 + T.display(36).size("LOBBY" if s.mode != "solo" else "SOLO RUN")[0] + 18
        if s.mode == "host":
            ip = (local_ips() or ["127.0.0.1"])[0]
            r = T.text(surf, T.body(14), "Hosting · ", (hx, 48), T.MUTED, "midleft")
            r = T.text(surf, T.body(14, True), f"{ip}:{s.host.port}", (r.right, 48), T.TEXT, "midleft")
            self.ui.button(surf, pygame.Rect(r.right + 12, 33, 64, 30), "COPY", self.copy_address, size=17)
        elif s.mode == "client":
            T.text(surf, T.body(14), "Connected to the host", (hx, 48), T.MUTED, "midleft")
        else:
            T.text(surf, T.body(14), "Just you", (hx, 48), T.MUTED, "midleft")
        set_x = W - 32 - 140
        self.ui.button(surf, pygame.Rect(set_x, 26, 140, 44), "SETTINGS",
                       lambda: self.app.set_scene(SettingsScene(self.app, self)), size=21)
        can = s.mode != "client"
        widths = [70, 92, 70, 92]
        x = set_x - 18 - sum(widths) - 6 * 3
        T.text(surf, T.body(13), "DIFFICULTY", (x - 12, 48), T.MUTED, "midright")
        for i, d in enumerate(C.DIFFICULTIES):
            col = T.DIFF_COLORS[i % len(T.DIFF_COLORS)]
            self.ui.button(surf, pygame.Rect(x, 30, widths[i], 36), d["name"].upper(), lambda i=i: s.set_difficulty(i),
                           enabled=can or s.difficulty == i, selected=s.difficulty == i, accent=col, size=19,
                           color=col)
            x += widths[i] + 6
        # ---- body
        left = pygame.Rect(32, 96, W - 64 - 300 - 20, H - 96 - 24)
        right = pygame.Rect(left.right + 20, 96, 300, H - 96 - 24)
        top_h = 330 if s.online else 28 + 146
        self.draw_players(surf, pygame.Rect(left.x, left.y, left.width, top_h))
        cy = left.y + top_h + 18
        self.draw_center(surf, pygame.Rect(left.x, cy, left.width, left.bottom - cy))
        self.draw_right(surf, right)
        if self.msg_t > 0:
            T.text(surf, T.body(18, True), self.msg, (left.centerx, H - 12), T.ORANGE, "midbottom")
        if self.hover_char is not None and not self.cheats_open:
            self.draw_char_tooltip(surf, *self.hover_char)
        if self.cheats_open:
            self.draw_cheats(surf)

    def draw_players(self, surf, r):
        a = self.app.assets
        s = self.session
        n = len(s.players)
        slots = MAX_PLAYERS if s.online else 1
        T.caps(surf, f"SQUAD · {n} / {slots}", (r.x, r.y), T.MUTED, 14)
        if s.online:
            ready = sum(1 for p in s.players.values() if p["ready"])
            T.text(surf, T.body(13), f"{ready} ready", (r.right, r.y + 2), T.MUTED, "topright")
        pings = s.pings()
        speaking = s.voice.speaking_set(list(s.players)) if s.online else set()
        plist = [p for _, p in sorted(s.players.items())]
        cols, gap = 4, 12
        cw = (r.width - gap * (cols - 1)) // cols
        ch_ = 146
        for i in range(max(slots, 4) if s.online else 1):
            cell = pygame.Rect(r.x + (i % cols) * (cw + gap), r.y + 28 + (i // cols) * (ch_ + gap), cw, ch_)
            if i >= len(plist):
                T.dashed_rect(surf, cell, T.LINE, 8, 6, 2)
                T.text(surf, T.body(13), "Open slot", cell.center, T.FAINT, "center")
                continue
            p = plist[i]
            me = p["pid"] == s.local_pid
            T.box(surf, cell, T.SURF, T.GOLD if me else T.LINE, 2)
            pygame.draw.rect(surf, s.color(p["pid"]), (cell.x + 2, cell.y + 2, 3, cell.height - 4))
            chd = next((c for c in C.CHARACTERS if c["id"] == p["char"]), C.CHARACTERS[0])
            av = pygame.Rect(cell.x + 14, cell.y + 14, 46, 46)
            talking = p["pid"] in speaking
            pygame.draw.circle(surf, T.SURF_HI, av.center, 23)
            surf.blit(T.portrait(a, chd["sprite"], 40, circle=True), av.inflate(-6, -6).topleft)
            pygame.draw.circle(surf, T.GREEN if talking else T.LINE_HI, av.center, 23, 3)
            name = p["name"] + (" (you)" if me else "")
            T.text(surf, T.body(15, True), T.fit(T.body(15, True), name, cell.right - av.right - 18),
                   (av.right + 10, av.y + 2), T.TEXT)
            if p["pid"] == 0 and s.online:
                role = "Host" + (" · you" if me else "")
            elif talking:
                role = "speaking"
            elif s.online and p["pid"] in self.app.voice.muted:
                role = "muted"
            elif p["pid"] in pings:
                role = f"{pings[p['pid']]} ms"
            else:
                role = "you" if me else ""
            T.text(surf, T.body(12), role, (av.right + 10, av.y + 24), T.MUTED)
            T.text(surf, T.display(15), T.fit(T.display(15), chd["name"], cell.width - 28), (cell.x + 14, cell.y + 72),
                   T.TEXT)
            T.text(surf, T.body(12), C.WEAPONS[chd["weapon"]]["name"], (cell.x + 14, cell.y + 92), T.MUTED)
            if s.online:
                if p["pid"] == 0:
                    badge, bg, fg = "HOST", T.GOLD_DIM, T.GOLD
                elif p["ready"]:
                    badge, bg, fg = "READY", T.GREEN_DIM, T.GREEN
                else:
                    badge, bg, fg = "PICKING", T.LINE, T.TEXT_2
                bf = T.display(12)
                br = pygame.Rect(cell.x + 14, cell.bottom - 30, bf.size(badge)[0] + 16, 20)
                pygame.draw.rect(surf, bg, br)
                T.text(surf, bf, badge, br.center, fg, "center")
            if s.mode == "host" and p["pid"] != 0:
                self.ui.button(surf, pygame.Rect(cell.right - 34, cell.bottom - 32, 24, 24), "x",
                               lambda pid=p["pid"]: s.kick(pid), accent=T.RED, size=18, color=T.RED)
            if s.online and not me:
                v = self.app.voice
                muted = p["pid"] in v.muted

                def toggle(pid=p["pid"]):
                    v.muted.symmetric_difference_update({pid})
                self.ui.button(surf, pygame.Rect(cell.right - 94, cell.bottom - 32, 56, 24),
                               "MUTED" if muted else "MUTE", toggle, accent=T.ORANGE if muted else T.GOLD, size=15,
                               selected=muted)
        if not s.online:
            info = pygame.Rect(r.x + cw + gap, r.y + 28, r.width - cw - gap, ch_)
            T.box(surf, info, T.SURF, T.LINE, 2)
            lines = ["Solo run: downed means dead, but Death Defiance", "and the Spare Uniform still save you.",
                     "Host co-op from the main menu to play with up to 8."]
            for i, ln in enumerate(lines):
                T.text(surf, T.body(15), ln, (info.x + 20, info.y + 22 + i * 26), T.TEXT_2)

    def draw_center(self, surf, r):
        tabs = [("character", "YOUR CHARACTER"), ("mirror", "MIRROR OF ALLES")]
        x = r.x
        for key, label in tabs:
            on = self.tab == key
            lr = T.caps(surf, label, (x, r.y), T.GOLD if on else T.MUTED, 14)
            if on:
                pygame.draw.line(surf, T.GOLD, (lr.x, lr.bottom + 3), (lr.right, lr.bottom + 3), 2)
            self.ui.regions.append((lr.inflate(10, 12), lambda k=key: setattr(self, "tab", k)))
            x = lr.right + 28
        body = pygame.Rect(r.x, r.y + 30, r.width, r.height - 30)
        if self.tab == "character":
            self.draw_characters(surf, body)
        else:
            self.draw_mirror(surf, body)

    def draw_characters(self, surf, r):
        a = self.app.assets
        m = self.app.meta
        n = len(C.CHARACTERS)
        gap = 8
        cw = (r.width - gap * (n - 1)) // n
        mouse = self.ui.mouse()
        for i, ch in enumerate(C.CHARACTERS):
            cell = pygame.Rect(r.x + i * (cw + gap), r.y, cw, 104)
            locked = ch["id"] not in m.unlocked
            sel = i == self.sel
            hover = cell.collidepoint(mouse)
            T.box(surf, cell, T.GOLD_DIM if sel else (T.SURF_HI if hover else T.SURF),
                  T.GOLD if sel else (T.LINE_HI if hover else T.LINE), 2)
            img = T.portrait(a, ch["sprite"], 52, circle=True)
            if locked:
                img = img.copy()
                img.fill((40, 40, 40, 255), special_flags=pygame.BLEND_RGBA_MULT)
            pygame.draw.circle(surf, T.SURF_HI, (cell.centerx, cell.y + 38), 28)
            surf.blit(img, img.get_rect(center=(cell.centerx, cell.y + 38)))
            if locked:
                T.text(surf, T.display(15), f"{ch['cost']}", (cell.centerx, cell.y + 38), T.VIOLET, "center")
            label = C.WEAPONS[ch["weapon"]]["name"]
            T.text(surf, T.body(12), T.fit(T.body(12), label, cw - 8), (cell.centerx, cell.bottom - 12),
                   T.FAINT if locked else T.TEXT_2, "center")
            self.ui.regions.append((cell, lambda i=i: self.pick(i)))
            if hover:
                self.hover_char = (i, cell)
        T.text(surf, T.body(13), "Hover a character for stats · click to pick · locked ones unlock with essence",
               (r.x, r.y + 116), T.FAINT)

    def draw_char_tooltip(self, surf, i, cell):
        """Stats & abilities of the hovered character."""
        m = self.app.meta
        ch = C.CHARACTERS[i]
        w = C.WEAPONS[ch["weapon"]]
        sp = C.SPECIALS[ch["special"]]
        locked = ch["id"] not in m.unlocked
        tw, th = 420, 262
        tip = pygame.Rect(0, 0, tw, th)
        tip.midbottom = (cell.centerx, cell.y - 10)
        tip.clamp_ip(pygame.Rect(16, 16, W - 32, H - 32))
        T.box(surf, tip, T.BG_DEEP, T.GOLD, 2, 248)
        por = pygame.Rect(tip.x + 16, tip.y + 16, 72, 72)
        T.box(surf, por, T.SURF_HI, T.LINE_HI, 2)
        surf.blit(T.portrait(self.app.assets, ch["sprite"], 68), por.inflate(-4, -4).topleft)
        T.text(surf, T.display(22), T.fit(T.display(22), ch["name"], tw - 120), (por.right + 14, por.y), T.GOLD)
        T.text(surf, T.body(14), ch.get("title", ""), (por.right + 14, por.y + 30), T.MUTED)
        desc = ch.get("desc", "").split(" Special:")[0]
        for j, ln in enumerate(T.wrap(T.body(13), desc, tw - (por.right + 14 - tip.x) - 16)[:2]):
            T.text(surf, T.body(13), ln, (por.right + 14, por.y + 52 + j * 17), T.TEXT_2)
        y = por.bottom + 14
        rows = [("WEAPON", f"{w['name']}"),
                ("", f"{w['dmg']:g} dmg" + (f" x{w['pellets']}" if w.get("pellets", 1) > 1 else "") +
                 f" · {1 / w['delay']:.1f} shots/s · mag {w['mag']} · reload {w['reload']:g}s"),
                ("SPECIAL", f"{sp['name']} (right mouse) · {sp['cd']:g}s cooldown")]
        if " Special:" in ch.get("desc", ""):
            rows.append(("", ch["desc"].split(" Special:")[1].split(" - ", 1)[-1].strip()))
        bonus = ", ".join((f"+{int(v * 100)}% {k}" if isinstance(v, float) and v < 1 else f"+{v:g} {k}")
                          for k, v in ch.get("stats", {}).items())
        rows.append(("BONUS", bonus or "none"))
        for label, val in rows:
            if label:
                T.caps(surf, label, (tip.x + 16, y + 2), T.MUTED, 11, 0.12)
            T.text(surf, T.body(14, bool(label)), T.fit(T.body(14), val, tw - 112), (tip.x + 96, y),
                   T.TEXT if label else T.TEXT_2)
            y += 22
        if locked:
            T.text(surf, T.body(14, True), f"Locked · {ch['cost']} essence (click twice to unlock)",
                   (tip.x + 16, tip.bottom - 26), T.VIOLET)

    def draw_mirror(self, surf, r):
        m = self.app.meta
        T.text(surf, T.body(13), "Permanent upgrades. They apply to YOUR character in co-op too.", (r.x, r.y - 2),
               T.FAINT)
        ups = C.META_UPGRADES
        cols = 2
        gap = 10
        cw = (r.width - gap) // cols
        for i, up in enumerate(ups):
            cell = pygame.Rect(r.x + (i % cols) * (cw + gap), r.y + 22 + (i // cols) * 62, cw, 54)
            if cell.bottom > r.bottom + 30:
                break
            T.box(surf, cell)
            rank = m.upgrades.get(up["id"], 0)
            T.text(surf, T.body(15, True), up["name"], (cell.x + 14, cell.y + 7), T.TEXT)
            T.text(surf, T.body(12), up["desc"], (cell.x + 14, cell.y + 29), T.MUTED)
            for k in range(len(up["costs"])):
                pygame.draw.rect(surf, T.VIOLET if k < rank else T.LINE_HI, (cell.x + 150 + k * 16, cell.y + 12, 11, 11))
            cost = m.upgrade_cost(up["id"])
            br = pygame.Rect(cell.right - 104, cell.y + 9, 92, 36)
            if cost is None:
                T.text(surf, T.display(16), "MAX", br.center, T.GOLD, "center")
            else:
                def buy(uid=up["id"]):
                    if m.buy_upgrade(uid):
                        self.app.sound.play("item")
                        self.app.tracker.check()
                        if self.session.me:
                            self.session.me["upgrades"] = dict(m.upgrades)
                    else:
                        self.say("Not enough essence")
                self.ui.button(surf, br, f"{cost} E", buy, enabled=m.essence >= cost, size=20, accent=T.VIOLET)

    def draw_right(self, surf, r):
        a = self.app.assets
        s = self.session
        start_h = 64
        y = r.y
        if s.mode != "solo":
            voice_h = 128
            chat = pygame.Rect(r.x, y, r.width, r.height - start_h - voice_h - 24)
            T.box(surf, chat)
            T.caps(surf, "CHAT", (chat.x + 16, chat.y + 14), T.MUTED, 14)
            s.chat.draw(surf, a, pygame.Rect(chat.x + 4, chat.y + 38, chat.width - 8, chat.height - 100), fade=False,
                        max_lines=14)
            T.text(surf, T.body(12), "Message (Enter)", (chat.x + 16, chat.bottom - 72), T.MUTED)
            ib = pygame.Rect(chat.x + 14, chat.bottom - 52, chat.width - 28, 38)
            if s.chat.typing:
                s.chat.input.draw(surf, a, ib, "Say something...", 22)
            else:
                T.box(surf, ib, T.BG, T.LINE_HI, 1)
                T.text(surf, T.body(14), "Say something...", (ib.x + 12, ib.centery), T.FAINT, "midleft")
                self.ui.regions.append((ib, s.chat.open))
            vr = pygame.Rect(r.x, chat.bottom + 12, r.width, voice_h)
            T.box(surf, vr)
            T.caps(surf, "VOICE", (vr.x + 16, vr.y + 14), T.MUTED, 14)
            v = self.app.voice
            st = self.app.meta.settings
            on = st.get("voice_mode") != "off" and not v.error
            T.text(surf, T.body(12, True), "Mic on" if on else ("Mic error" if v.error else "Mic off"),
                   (vr.right - 16, vr.y + 14), T.GREEN if on else T.MUTED, "topright")
            modes = [("ptt", f"Push ({st.get('ptt_key', 'v').upper()})"), ("open", "Open mic"), ("off", "Off")]
            bw = (vr.width - 32 - 12) // 3
            for i, (mode, label) in enumerate(modes):
                self.ui.button(surf, pygame.Rect(vr.x + 16 + i * (bw + 6), vr.y + 42, bw, 36), label,
                               lambda md=mode: self.set_voice_mode(md), selected=st.get("voice_mode") == mode,
                               size=18)
            T.text(surf, T.body(12), "Input", (vr.x + 16, vr.y + 98), T.MUTED, "midleft")
            T.meter(surf, (vr.x + 60, vr.y + 94, vr.width - 76, 8), min(1.0, v.level / 0.5), T.GREEN, T.BG, T.LINE, 0)
        else:
            info = pygame.Rect(r.x, y, r.width, r.height - start_h - 12)
            T.box(surf, info)
            T.caps(surf, "HOW IT WORKS", (info.x + 16, info.y + 14), T.MUTED, 14)
            lines = ["Clear rooms, open chests and visit", "shops and shrines. Beat 3 bosses",
                     "per floor across 5 floors.", "", "Press M in a run for the map", "and every upgrade you own.",
                     "", f"Difficulty: {C.DIFFICULTIES[s.difficulty]['name']}",
                     C.DIFFICULTIES[s.difficulty]["desc"]]
            fy = info.y + 44
            for ln in lines:
                for sub in T.wrap(T.body(14), ln, info.width - 32) or [""]:
                    T.text(surf, T.body(14), sub, (info.x + 16, fy), T.TEXT_2)
                    fy += 20
        br = pygame.Rect(r.x, r.bottom - start_h, r.width, start_h)
        if s.mode == "client":
            ready = s.me["ready"] if s.me else False
            self.ui.button(surf, br, "READY!" if not ready else "UNREADY", self.start,
                           accent=T.GREEN if not ready else T.ORANGE, size=30, primary=not ready, selected=ready)
        else:
            self.ui.button(surf, br, "START RUN", self.start, size=30, primary=True)

    # --------------------------------------------------------------- cheats
    def draw_cheats(self, surf):
        a = self.app.assets
        m = self.app.meta
        s = self.session
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 180))
        surf.blit(dim, (0, 0))
        r = pygame.Rect(W // 2 - 420, 50, 840, 620)
        panel(surf, r, 245, (255, 90, 90))
        draw_text(surf, a.font(44, True), "CHEAT MENU  (2018)", (r.centerx, r.y + 14), (255, 110, 110), "midtop")
        draw_text(surf, a.font(20), "Achievements are disabled in runs started with run cheats.", (r.centerx, r.y + 58),
                  TEXT_DIM, "midtop")
        x1, x2 = r.x + 24, r.centerx + 12
        y = r.y + 96
        bw = r.width // 2 - 36

        def act(fn, msg):
            def go():
                fn()
                m.save()
                self.say(msg)
                self.app.tracker.check()
            return go

        def unlock_all():
            m.unlocked = [c["id"] for c in C.CHARACTERS]

        def max_mirror():
            for u in C.META_UPGRADES:
                m.upgrades[u["id"]] = len(u["costs"])
            if s.me:
                s.me["upgrades"] = dict(m.upgrades)

        def essence():
            m.essence += 1000

        def reveal():
            for k in C.ENEMIES:
                if not k.startswith("_"):
                    m.see(f"enemy:{k}")
            for b in C.BOSSES:
                m.see(f"boss:{b}")
            m.see("boss:ali_final")
            m.see("boss:celestial")

        def all_ach():
            for aid, *_ in ACHIEVEMENTS:
                m.achievements.setdefault(aid, int(time.time()))

        def reset_ach():
            m.achievements = {}

        def reset_save():
            if self.confirm_reset > 0:
                from .meta import Meta
                path = m.path
                new = Meta(path + ".fresh")
                new.path = path
                new.settings = m.settings
                self.app.meta = new
                self.app.tracker.meta = new
                new.save()
                self.say("Save reset.")
            else:
                self.confirm_reset = 3.0
                self.say("Click again within 3s to really reset everything")

        meta_btns = [("Unlock all characters", act(unlock_all, "All characters unlocked")),
                     ("Max Mirror upgrades", act(max_mirror, "Mirror maxed")),
                     ("+1000 essence", act(essence, "+1000 essence")),
                     ("Reveal enemy index", act(reveal, "Index revealed")),
                     ("Unlock all achievements", act(all_ach, "Achievements unlocked")),
                     ("Reset achievements", act(reset_ach, "Achievements reset")),
                     ("RESET SAVE", reset_save)]
        draw_text(surf, a.font(26, True), "PROFILE", (x1, y), ACCENT)
        for i, (label, fn) in enumerate(meta_btns):
            self.ui.button(surf, pygame.Rect(x1, y + 34 + i * 54, bw, 46), label, fn, size=24,
                           accent=(255, 100, 100) if "RESET" in label.upper() else ACCENT)
        draw_text(surf, a.font(26, True), "NEXT RUN" + ("" if s.mode != "client" else " (host only)"), (x2, y), ACCENT)
        if s.mode != "client":
            c = self.cheat
            self.ui.toggle(surf, pygame.Rect(x2, y + 34, bw, 40), c["god"], lambda v: c.update(god=v), "God mode")
            nf = len(C.FLOORS)
            self.ui.cycle(surf, pygame.Rect(x2, y + 84, bw - 110, 40), list(range(nf)), c["start_floor"],
                          lambda v: c.update(start_floor=v), "Floor",
                          {i: f"{i + 1}: {C.FLOORS[i]['name']}" for i in range(nf)})
            self.ui.button(surf, pygame.Rect(x2 + bw - 100, y + 84, 100, 40), "ENTER", lambda: self.start(floor_now=True),
                           accent=(255, 100, 100), size=22)
            self.ui.cycle(surf, pygame.Rect(x2, y + 134, bw, 40), [0, 5, 10, 25], c["items"],
                          lambda v: c.update(items=v), "Bonus items")
            self.ui.cycle(surf, pygame.Rect(x2, y + 184, bw, 40), [0, 500, 2000, 9999], c["gold"],
                          lambda v: c.update(gold=v), "Bonus gold")
            bosses = list(C.BOSSES) + ["celestial", "ali_final"]
            names = {b: C.BOSSES[b]["name"] if b in C.BOSSES else "ALI SHALILEH (final)" for b in bosses}
            names["celestial"] = "THE CELESTIAL (Void)"
            names["davidmario"] = "David Mario (duo)"
            cur = c["boss"] or bosses[0]
            self.ui.cycle(surf, pygame.Rect(x2, y + 250, bw, 40), bosses, cur, lambda v: c.update(boss=v),
                          "Boss test", names)
            self.ui.button(surf, pygame.Rect(x2, y + 300, bw, 48), "FIGHT THIS BOSS NOW",
                           lambda: self.start(boss=c["boss"] or bosses[0]), accent=(255, 100, 100), size=26)
            from .void_enemies import EVENTS
            foes = [k for k in C.ENEMIES if not k.startswith("_")] + list(EVENTS)
            fnames = {k: (C.ENEMIES[k]["name"] if k in C.ENEMIES else EVENTS[k]) for k in foes}
            cur_e = c.get("enemy") or foes[0]
            self.ui.cycle(surf, pygame.Rect(x2, y + 362, bw - 110, 40), foes, cur_e, lambda v: c.update(enemy=v),
                          "Test enemy", fnames)
            self.ui.button(surf, pygame.Rect(x2 + bw - 100, y + 362, 100, 40), "TEST",
                           lambda: self.start(enemy=c.get("enemy") or foes[0]), accent=(255, 100, 100), size=22)
            draw_text(surf, a.font(20), "Run cheats apply on START / ENTER / FIGHT / TEST.", (x2, y + 412),
                      TEXT_DIM)
        self.ui.button(surf, pygame.Rect(r.centerx - 120, r.bottom - 64, 240, 48), "CLOSE [ESC]",
                       lambda: setattr(self, "cheats_open", False), size=26)


# =============================================================================== settings
class SettingsScene(MenuScene):
    def __init__(self, app, back):
        super().__init__(app)
        self.back = back
        self.tab = "audio"
        self.binding = False
        self.devices = [""] + capture_devices()
        self.mic_test = False
        self.test_voice_started = False

    def close(self):
        v = self.app.voice
        v.loopback = False
        if self.test_voice_started and not getattr(self.back, "session", None):
            v.stop()
        self.app.meta.save()
        self.app.apply_settings()
        self.app.set_scene(self.back)

    def handle(self, e):
        if self.binding and e.type == pygame.KEYDOWN:
            if e.key != pygame.K_ESCAPE:
                self.app.meta.settings["ptt_key"] = pygame.key.name(e.key)
            self.binding = False
            return
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.close()
            return
        super().handle(e)

    def update(self, dt):
        super().update(dt)
        v = self.app.voice
        session = getattr(self.back, "session", None)
        if session is not None and session.online:
            session.voice_tick(dt)
            for _ in session.poll():
                pass
        elif self.tab == "voice":
            if not self.test_voice_started and v.device is None and v.wants_capture():
                v.start()
                self.test_voice_started = True
            v.loopback = self.mic_test
            v.update(dt, self.ptt_held(), allow_send=False)
            v.play()

    def ptt_held(self):
        try:
            return bool(pygame.key.get_pressed()[pygame.key.key_code(self.app.meta.settings.get("ptt_key", "v"))])
        except Exception:
            return False

    def set(self, key, value, restart_voice=False):
        self.app.meta.settings[key] = value
        self.app.apply_settings()
        if restart_voice:
            self.app.voice.start()
            self.test_voice_started = True

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        a = self.app.assets
        st = self.app.meta.settings
        self.header(surf, "SETTINGS")
        for i, (key, label) in enumerate([("audio", "AUDIO"), ("voice", "VOICE CHAT"), ("game", "GAME")]):
            self.ui.button(surf, pygame.Rect(40 + i * 210, 100, 200, 44), label,
                           lambda k=key: setattr(self, "tab", k), selected=self.tab == key, size=26)
        r = pygame.Rect(40, 156, W - 80, 480)
        panel(surf, r)
        x, w = r.x + 40, r.width // 2 - 80
        if self.tab == "audio":
            for i, (key, label) in enumerate([("master", "Master volume"), ("music", "Music"), ("sfx", "Effects"),
                                              ("voice", "Voice chat volume")]):
                self.ui.slider(surf, pygame.Rect(x, r.y + 70 + i * 90, w, 24), st[key],
                               lambda v, k=key: self.set(k, round(v, 2)), label)
            tr = self.app.sound
            ready = len(tr.music_ready)
            draw_text(surf, a.font(22), f"Music tracks generated: {ready}/{len(TRACKS) + 1}" +
                      ("   (first launch builds them once, then they're cached)" if ready <= len(TRACKS) else ""),
                      (r.centerx + 20, r.y + 70), TEXT_DIM)
            self.ui.button(surf, pygame.Rect(r.centerx + 20, r.y + 110, 260, 44), "Test sound",
                           lambda: self.app.sound.play("achievement"), size=24)
        elif self.tab == "voice":
            self.draw_voice(surf, r, x, w)
        else:
            self.ui.toggle(surf, pygame.Rect(x, r.y + 40, w, 40), st["screen_shake"],
                           lambda v: self.set("screen_shake", v), "Screen shake")
            self.ui.toggle(surf, pygame.Rect(x, r.y + 100, w, 40), st["damage_numbers"],
                           lambda v: self.set("damage_numbers", v), "Damage numbers")
            self.ui.toggle(surf, pygame.Rect(x, r.y + 160, w, 40), st["fullscreen"],
                           lambda v: self.set("fullscreen", v), "Fullscreen")
            draw_text(surf, a.font(24), "Network port (host & join)", (x, r.y + 240), TEXT)
            self.ui.cycle(surf, pygame.Rect(x, r.y + 270, w, 40), [47474, 47475, 47476, 27015, 7777], st["port"],
                          lambda v: self.set("port", v), "Port")
        self.ui.button(surf, pygame.Rect(W // 2 - 150, H - 74, 300, 54), "BACK [ESC]", self.close, size=28)

    def draw_voice(self, surf, r, x, w):
        a = self.app.assets
        st = self.app.meta.settings
        v = self.app.voice
        modes = ["ptt", "open", "off"]
        names = {"ptt": "Push-to-talk", "open": "Open mic (voice activated)", "off": "Off"}
        self.ui.cycle(surf, pygame.Rect(x, r.y + 30, w, 40), modes, st["voice_mode"],
                      lambda val: self.set("voice_mode", val, True), "Mode", names)
        dev_names = {d: (d or "System default") for d in self.devices}
        self.ui.cycle(surf, pygame.Rect(x, r.y + 84, w, 40), self.devices, st["mic_device"],
                      lambda val: self.set("mic_device", val, True), "Microphone", dev_names)
        key = st.get("ptt_key", "v").upper()
        draw_text(surf, a.font(24), "Push-to-talk key", (x, r.y + 158), TEXT, "midleft")
        self.ui.button(surf, pygame.Rect(x + w - 300, r.y + 138, 300, 40),
                       "press a key..." if self.binding else key, lambda: setattr(self, "binding", True), size=24,
                       selected=self.binding)
        self.ui.cycle(surf, pygame.Rect(x, r.y + 192, w, 40), ["low", "normal", "high"], st["voice_quality"],
                      lambda val: self.set("voice_quality", val), "Quality",
                      {"low": "Low (8 kHz, 8 KB/s)", "normal": "Normal (12 kHz)", "high": "High (16 kHz, 16 KB/s)"})
        self.ui.toggle(surf, pygame.Rect(x, r.y + 250, w, 40), st["noise_gate"], lambda val: self.set("noise_gate", val),
                       "Noise gate (cut background hiss)")
        self.ui.toggle(surf, pygame.Rect(x, r.y + 300, w, 40), st["mute_all_voice"],
                       lambda val: self.set("mute_all_voice", val), "Mute everyone + me")
        x2 = r.centerx + 30
        self.ui.slider(surf, pygame.Rect(x2, r.y + 60, w, 24), st["mic_gain"], lambda val: self.set("mic_gain", round(val, 2)),
                       "Mic gain (boost)", "{:.1f}x", 0.2, 3.0)
        self.ui.slider(surf, pygame.Rect(x2, r.y + 150, w, 24), st["vad_threshold"],
                       lambda val: self.set("vad_threshold", round(val, 3)), "Open-mic sensitivity threshold",
                       "{:.0%}", 0.0, 0.5, meter=v.level / 0.5)
        thr_x = x2 + int(w * st["vad_threshold"] / 0.5)
        pygame.draw.line(surf, (255, 90, 90), (thr_x, r.y + 140), (thr_x, r.y + 160), 3)
        draw_text(surf, a.font(20), "Green bar = your mic level. Talk: it should pass the red line.",
                  (x2, r.y + 180), TEXT_DIM)
        self.ui.slider(surf, pygame.Rect(x2, r.y + 250, w, 24), st["voice"], lambda val: self.set("voice", round(val, 2)),
                       "Voice chat volume")
        self.ui.toggle(surf, pygame.Rect(x2, r.y + 300, w, 40), self.mic_test,
                       lambda val: setattr(self, "mic_test", val), "Mic test (hear yourself)")
        status = v.error or (f"Mic active: {v.device_name}" if v.device else "Mic closed")
        if not v.available:
            status = "Voice needs the 'audioop' module (Python 3.12 or 'pip install audioop-lts')"
        col = (255, 150, 140) if (v.error or not v.available) else (150, 230, 160)
        draw_text(surf, a.font(22), status, (x, r.bottom - 60), col)
        live = "TALKING" if v.speaking else "silent"
        draw_text(surf, a.font(22, True), live, (x2, r.bottom - 60), (120, 255, 140) if v.speaking else TEXT_DIM)


# =============================================================================== index
AI_DESC = {"chaser": "Runs straight at you.", "brute": "Slow tank that charges and bursts.",
           "shooter": "Keeps distance, fires aimed (sometimes leading) shots.", "spreader": "Fires 5-bullet fans.",
           "sniper": "Telegraphs a laser line, then a fast shot.", "ring": "Wanders and fires bullet rings.",
           "turret": "Stationary; spins out twin bullet spirals.", "charger": "Winds up, then dashes at you.",
           "jumper": "Leaps to where you stand; ring of bullets on landing.",
           "splitter": "Splits in two when killed.", "ghost": "Fades in and out, floats through desks.",
           "teleporter": "Blinks around and fires 3-shot bursts.", "healer": "Heals nearby enemies. Kill first!",
           "summoner": "Spawns minions.", "bomber": "Kamikaze - explodes next to you.",
           "poisoner": "Leaves poison puddles.", "mirror": "Mirrors your position across the room.",
           "wanderer": "Wanders and sprays random shots.", "frostshooter": "Shots chill and slow you.",
           "baby": "Locks on (dashed line), then dashes straight at you. Touching it kills.",
           "icbm": "Its circle follows you, then it falls and explodes. Stay out of the blast.",
           "mart": "Floats slowly after you, kills on touch. Two Marts merge into a bigger, faster one.",
           "guardian": "Dashes near you, then fires a volley along a shown path. Its bullets kill."}


class IndexScene(MenuScene):
    def __init__(self, app, back):
        super().__init__(app)
        self.back = back
        self.sel = None
        self.page = 0

    def handle(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.set_scene(self.back)
            return
        super().handle(e)

    def entries(self):
        out = []
        for b, d in C.BOSSES.items():
            out.append((f"boss:{b}", d["name"], d["sprite"], "BOSS", d))
        out.append(("boss:celestial", "THE CELESTIAL", "Celestial/Portrait", "VOID BOSS", None))
        out.append(("boss:ali_final", "ALI SHALILEH - ENRAGED", "Final/Ali Enraged", "FINAL BOSS", None))
        for fi, f in enumerate(C.FLOORS):
            for eid in f["enemies"]:
                key = f"enemy:{eid}"
                if not any(o[0] == key for o in out):
                    d = C.ENEMIES[eid]
                    out.append((key, d["name"], d["sprite"], f"F{fi + 1}", d))
        return out

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        a = self.app.assets
        m = self.app.meta
        ents = self.entries()
        found = sum(1 for e in ents if e[0] in m.bestiary)
        self.header(surf, "ENEMY INDEX", f"{found}/{len(ents)} encountered")
        grid = pygame.Rect(30, 100, 820, 560)
        panel(surf, grid)
        per_row, cell = 9, 88
        rows = (grid.height - 20) // cell
        per_page = per_row * rows
        pages = max(1, (len(ents) + per_page - 1) // per_page)
        self.page = min(self.page, pages - 1)
        shown = ents[self.page * per_page:(self.page + 1) * per_page]
        for i, (key, name, sprite, tag, d) in enumerate(shown):
            c = pygame.Rect(grid.x + 12 + (i % per_row) * cell, grid.y + 12 + (i // per_row) * cell, cell - 8, cell - 8)
            seen = key in m.bestiary
            panel(surf, c, 200, ACCENT if self.sel == key else ((255, 90, 90) if "BOSS" in tag else UI_EDGE), 8)
            img = a.token(sprite, 64)
            if not seen:
                img = a.get(sprite, img.get_height(), variant="dark")
            surf.blit(img, img.get_rect(center=c.center))
            if seen:
                self.ui.regions.append((c, lambda k=key: setattr(self, "sel", k)))
        if pages > 1:
            self.ui.button(surf, pygame.Rect(grid.x, grid.bottom + 6, 120, 34), "< prev",
                           lambda: setattr(self, "page", max(0, self.page - 1)), size=22)
            self.ui.button(surf, pygame.Rect(grid.right - 120, grid.bottom + 6, 120, 34), "next >",
                           lambda: setattr(self, "page", min(pages - 1, self.page + 1)), size=22)
        dr = pygame.Rect(870, 100, 380, 560)
        panel(surf, dr)
        ent = next((e for e in ents if e[0] == self.sel), None)
        if ent is None:
            draw_text(surf, a.font(26), "Click an encountered enemy", dr.center, TEXT_DIM, "center")
        else:
            key, name, sprite, tag, d = ent
            img = a.token(sprite, 220)
            surf.blit(img, img.get_rect(midtop=(dr.centerx, dr.y + 16)))
            y = dr.y + 250
            draw_text(surf, a.font(32, True), name, (dr.centerx, y), ACCENT, "midtop")
            draw_text(surf, a.font(22), tag, (dr.centerx, y + 34), TEXT_DIM, "midtop")
            info = []
            kills = m.bestiary.get(key, {}).get("kills", 0)
            if key.startswith("enemy:"):
                info = [AI_DESC.get(d["ai"], ""), f"Base HP {int(d['hp'] * 1.5)}   Damage {d['dmg']}",
                        f"Spawn cost {d['cost']}"]
            elif key == "boss:celestial":
                info = ["Boss of The Void (F4-3).", "Cocoon, 4 phases, fixed attack", "rotations. FALL. CRUMBLE. FUTILE.",
                        "BITTER. CEASE. DEATH IN BLOOM.", "Grants shields. Drops Blossom."]
            elif key == "boss:ali_final":
                info = ["The owner of ALLES. Final boss", "after F5-3, at the heart of the Vault.",
                        "5 phases. The Vault becomes his", "arena when he enrages.", "\"Everything has a price.\""]
            else:
                atks = ", ".join(x.replace("_", " ") for x in d["attacks"])
                info = [f"Base HP {d['hp']}"] + wrap_text(a.font(21), "Attacks: " + atks, dr.width - 30)
            info.append(f"Killed: {kills}")
            for j, line in enumerate(info):
                draw_text(surf, a.font(21), line, (dr.x + 16, y + 70 + j * 26), TEXT)
        self.ui.button(surf, pygame.Rect(W // 2 - 150, H - 52, 300, 44), "BACK [ESC]",
                       lambda: self.app.set_scene(self.back), size=26)


class AchievementsScene(MenuScene):
    def __init__(self, app, back):
        super().__init__(app)
        self.back = back
        self.scroll = 0

    def handle(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.set_scene(self.back)
            return
        if e.type == pygame.MOUSEWHEEL:
            self.scroll = max(0, min(len(ACHIEVEMENTS) // 2 - 6, self.scroll - e.y))
        super().handle(e)

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        a = self.app.assets
        m = self.app.meta
        got = len([x for x in ACHIEVEMENTS if x[0] in m.achievements])
        self.header(surf, "ACHIEVEMENTS", f"{got}/{len(ACHIEVEMENTS)} unlocked  (scroll for more)")
        area = pygame.Rect(30, 100, W - 60, 560)
        for i, (aid, name, desc, icon, cond, prog) in enumerate(ACHIEVEMENTS):
            row = i // 2 - self.scroll
            if row < 0 or row > 7:
                continue
            r = pygame.Rect(area.x + (i % 2) * (area.width // 2 + 5), area.y + row * 70, area.width // 2 - 5, 62)
            have = aid in m.achievements
            panel(surf, r, 220, ACCENT if have else UI_EDGE, 8)
            img = a.token(icon, 50)
            if not have:
                img = a.get(icon, img.get_height(), variant="dark")
            surf.blit(img, img.get_rect(center=(r.x + 34, r.centery)))
            draw_text(surf, a.font(26, True), name, (r.x + 70, r.y + 6), ACCENT if have else TEXT)
            draw_text(surf, a.font(21), desc, (r.x + 70, r.y + 34), TEXT_DIM)
            if prog and not have:
                try:
                    cur, goal = prog(m)
                    cur = min(cur, goal)
                    br = pygame.Rect(r.right - 170, r.y + 40, 150, 10)
                    pygame.draw.rect(surf, (40, 36, 56), br, border_radius=5)
                    pygame.draw.rect(surf, ACCENT, (br.x, br.y, int(br.width * cur / max(1, goal)), 10),
                                     border_radius=5)
                    draw_text(surf, a.font(18), f"{cur}/{goal}", (br.right, br.y - 18), TEXT_DIM, "topright")
                except (KeyError, TypeError):
                    pass
            elif have:
                draw_text(surf, a.font(20, True), "UNLOCKED", (r.right - 12, r.y + 8), (120, 255, 140), "topright")
        self.ui.button(surf, pygame.Rect(W // 2 - 150, H - 52, 300, 44), "BACK [ESC]",
                       lambda: self.app.set_scene(self.back), size=26)
