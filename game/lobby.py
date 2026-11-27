"""Menus: main menu, join, the co-op lobby (with the 2018 cheat menu), settings, enemy index, achievements."""
import math
import random
import time
import pygame
from .settings import W, H, TITLE, TEXT, TEXT_DIM, GOLD, UI_EDGE
from .util import draw_text, wrap_text, V
from .widgets import UI, TextInput, panel, ACCENT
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
        surf.fill((16, 12, 24))
        for i in range(0, W, 64):
            c = 22 + int(6 * math.sin(self.t + i * 0.01))
            pygame.draw.line(surf, (c, c - 6, c + 10), (i + (self.t * 20) % 64, 0), (i + (self.t * 20) % 64, H))
        for key, pos, _, size in self.items:
            img = self.assets.get(key, size, variant="dark")
            surf.blit(img, (pos.x - 100, pos.y - 100))
            img2 = self.assets.get(key, size)
            img2.set_alpha(40)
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
        a = self.app.assets
        draw_text(surf, a.font(56, True), title, (32, 16), ACCENT)
        if sub:
            draw_text(surf, a.font(24), sub, (36, 66), TEXT_DIM)
        ess = a.token("DPack1/David van Essence", 40)
        surf.blit(ess, (W - 200, 18))
        draw_text(surf, a.font(38, True), f"{self.app.meta.essence}", (W - 152, 22), (210, 150, 255))


# =============================================================================== main menu
class MainMenu(MenuScene):
    def __init__(self, app, message=""):
        super().__init__(app)
        self.message = message
        self.msg_t = 6.0 if message else 0
        self.t = 0.0
        self.name = TextInput(app.meta.settings.get("name", "Player"), 16)

    def handle(self, e):
        if self.name.active:
            r = self.name.handle(e)
            if r in ("enter", "escape"):
                self.commit_name()
            if r is not None:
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

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        a = self.app.assets
        s = 1 + 0.025 * math.sin(self.t * 2)
        f = a.font(int(112 * s), True)
        img = f.render(TITLE, True, (255, 215, 90))
        sh = f.render(TITLE, True, (60, 20, 0))
        r = img.get_rect(center=(W // 2 - 150, 120))
        surf.blit(sh, r.move(5, 6))
        surf.blit(img, r)
        draw_text(surf, a.font(28), "guns, gods, co-op and very familiar faces", (W // 2 - 150, 182), TEXT, "center")
        boss = a.get("Random shit/Golden Arnoud", 250)
        surf.blit(boss, boss.get_rect(midbottom=(W - 190, H - 30)))
        bx, by = 120, 240
        items = [("PLAY SOLO", self.go_solo, (120, 255, 140)),
                 ("HOST CO-OP", self.go_host, (90, 200, 255)),
                 ("JOIN CO-OP", lambda: self.app.set_scene(JoinScene(self.app)), (90, 200, 255)),
                 ("ENEMY INDEX", lambda: self.app.set_scene(IndexScene(self.app, self)), ACCENT),
                 ("ACHIEVEMENTS", lambda: self.app.set_scene(AchievementsScene(self.app, self)), ACCENT),
                 ("SETTINGS", lambda: self.app.set_scene(SettingsScene(self.app, self)), ACCENT),
                 ("QUIT", self.app.quit, (255, 120, 120))]
        for i, (label, act, col) in enumerate(items):
            self.ui.button(surf, pygame.Rect(bx, by + i * 62, 380, 52), label, act, accent=col, size=32)
        # name box
        draw_text(surf, a.font(24), "Your name (click to edit)", (560, 250), TEXT_DIM)
        nr = pygame.Rect(560, 278, 320, 44)
        self.name.draw(surf, a, nr, "Player")
        self.ui.regions.append((nr, lambda: setattr(self.name, "active", True)))
        m = self.app.meta
        got = len(m.achievements)
        stats = [f"Runs {m.runs}", f"Wins {m.wins}", f"Best floor {m.best_floor}",
                 f"Achievements {got}/{len(ACHIEVEMENTS)}", f"Index {len(m.bestiary)}"]
        for i, t in enumerate(stats):
            draw_text(surf, a.font(24), t, (560, 350 + i * 30), TEXT_DIM)
        if self.msg_t > 0 and self.message:
            draw_text(surf, a.font(28, True), self.message, (W // 2, H - 40), (255, 150, 140), "center")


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
        self.cheat = dict(god=False, start_floor=0, boss="", items=0, gold=0)
        self.msg = ""
        self.msg_t = 0.0
        self.confirm_reset = 0.0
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

    def start(self, boss=None, floor_now=False):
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
        if not_ready and boss is None and not floor_now:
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
    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        a = self.app.assets
        s = self.session
        mode = {"solo": "SOLO RUN", "host": "CO-OP LOBBY  -  HOSTING", "client": "CO-OP LOBBY"}[s.mode]
        self.header(surf, mode)
        self.ui.button(surf, pygame.Rect(W - 470, 20, 120, 40), "SETTINGS",
                       lambda: self.app.set_scene(SettingsScene(self.app, self)), size=22)
        self.ui.button(surf, pygame.Rect(W - 610, 20, 130, 40), "INDEX",
                       lambda: self.app.set_scene(IndexScene(self.app, self)), size=22)
        self.ui.button(surf, pygame.Rect(W - 760, 20, 140, 40), "TROPHIES",
                       lambda: self.app.set_scene(AchievementsScene(self.app, self)), size=22)
        self.ui.button(surf, pygame.Rect(W - 860, 20, 90, 40), "LEAVE", self.leave, accent=(255, 120, 120), size=22)
        self.draw_players(surf, pygame.Rect(20, 90, 400, 470))
        self.draw_center(surf, pygame.Rect(440, 90, 470, 610))
        self.draw_right(surf, pygame.Rect(930, 90, 330, 610))
        if s.mode != "solo":
            s.chat.draw(surf, a, pygame.Rect(20, 572, 400, 128), fade=False, max_lines=5)
            if not s.chat.typing:
                draw_text(surf, a.font(19), "ENTER to chat", (414, 690), TEXT_DIM, "bottomright")
        if self.msg_t > 0:
            draw_text(surf, a.font(28, True), self.msg, (W // 2, H - 14), (255, 170, 140), "midbottom")
        if self.cheats_open:
            self.draw_cheats(surf)

    def draw_players(self, surf, r):
        a = self.app.assets
        s = self.session
        panel(surf, r)
        n = len(s.players)
        draw_text(surf, a.font(28, True), f"PLAYERS  {n}/{MAX_PLAYERS if s.online else 1}", (r.x + 14, r.y + 10), TEXT)
        pings = s.pings()
        speaking = s.voice.speaking_set(list(s.players)) if s.online else set()
        slots = MAX_PLAYERS if s.online else 1
        for i in range(slots):
            row = pygame.Rect(r.x + 10, r.y + 46 + i * 52, r.width - 20, 46)
            plist = [p for _, p in sorted(s.players.items())]
            if i >= len(plist):
                pygame.draw.rect(surf, (40, 36, 56), row, 2, border_radius=8)
                draw_text(surf, a.font(22), "open slot", row.center, (80, 76, 100), "center")
                continue
            p = plist[i]
            col = s.color(p["pid"])
            panel(surf, row, 200, col, 8)
            ch = next((c for c in C.CHARACTERS if c["id"] == p["char"]), C.CHARACTERS[0])
            tok = a.token(ch["sprite"], 40)
            surf.blit(tok, tok.get_rect(center=(row.x + 26, row.centery)))
            tag = " (you)" if p["pid"] == s.local_pid else ""
            draw_text(surf, a.font(24, True), p["name"] + tag, (row.x + 52, row.y + 4), col)
            draw_text(surf, a.font(19), ch["name"], (row.x + 52, row.y + 25), TEXT_DIM)
            if p["pid"] == 0 and s.online:
                draw_text(surf, a.font(19, True), "HOST", (row.right - 10, row.y + 4), GOLD, "topright")
            elif s.online:
                rd = p["ready"]
                draw_text(surf, a.font(19, True), "READY" if rd else "not ready", (row.right - 10, row.y + 4),
                          (120, 255, 140) if rd else (255, 150, 120), "topright")
            if p["pid"] in pings:
                draw_text(surf, a.font(17), f"{pings[p['pid']]} ms", (row.right - 10, row.y + 26), TEXT_DIM,
                          "topright")
            if p["pid"] in speaking:
                pygame.draw.circle(surf, (120, 255, 140), (row.x + 44, row.y + 10), 6)
            if s.mode == "host" and p["pid"] != 0:
                kb = pygame.Rect(row.right - 92, row.y + 22, 24, 20)
                self.ui.button(surf, kb, "x", lambda pid=p["pid"]: s.kick(pid), accent=(255, 100, 100), size=18)
            if s.online and p["pid"] != s.local_pid:
                v = self.app.voice
                muted = p["pid"] in v.muted
                mb = pygame.Rect(row.right - 150, row.y + 22, 52, 20)

                def toggle(pid=p["pid"]):
                    v.muted.symmetric_difference_update({pid})
                self.ui.button(surf, mb, "muted" if muted else "mute", toggle,
                               accent=(255, 150, 120) if muted else ACCENT, size=16, selected=muted)
        if s.mode == "host":
            ips = local_ips()
            y = r.bottom + 6 if not s.online else r.y + 46 + slots * 52
            txt = f"Your IP: {', '.join(ips[:2])}   port {s.host.port}"
            draw_text(surf, a.font(20, True), txt, (r.x + 14, r.bottom - 22), (150, 220, 255))

    def draw_center(self, surf, r):
        a = self.app.assets
        for i, (key, label) in enumerate([("character", "CHARACTER"), ("mirror", "MIRROR OF ALLES")]):
            self.ui.button(surf, pygame.Rect(r.x + i * 236, r.y, 230, 40), label,
                           lambda k=key: setattr(self, "tab", k), selected=self.tab == key, size=24)
        body = pygame.Rect(r.x, r.y + 48, r.width, r.height - 48)
        panel(surf, body)
        if self.tab == "character":
            self.draw_characters(surf, body)
        else:
            self.draw_mirror(surf, body)

    def draw_characters(self, surf, r):
        a = self.app.assets
        m = self.app.meta
        for i, ch in enumerate(C.CHARACTERS):
            cell = pygame.Rect(r.x + 12 + (i % 3) * 150, r.y + 12 + (i // 3) * 104, 142, 96)
            locked = ch["id"] not in m.unlocked
            sel = i == self.sel
            panel(surf, cell, 200, ACCENT if sel else UI_EDGE, 8)
            if sel:
                pygame.draw.rect(surf, ACCENT, cell, 3, border_radius=8)
            img = a.token(ch["sprite"], 66)
            if locked:
                img = a.get(ch["sprite"], img.get_height(), variant="dark")
            surf.blit(img, img.get_rect(midtop=(cell.centerx, cell.y + 4)))
            draw_text(surf, a.font(18, True), ch["name"].split()[0] + " " + ch["name"].split()[-1],
                      (cell.centerx, cell.bottom - 20), TEXT, "midtop")
            if locked:
                draw_text(surf, a.font(24, True), f"{ch['cost']} E", (cell.centerx, cell.y + 36), (210, 150, 255),
                          "center")
            self.ui.regions.append((cell, lambda i=i: self.pick(i)))
        ch = C.CHARACTERS[self.sel]
        y = r.y + 336
        big = a.token(ch["sprite"], 150)
        surf.blit(big, big.get_rect(topleft=(r.x + 14, y)))
        x = r.x + 176
        draw_text(surf, a.font(30, True), ch["name"], (x, y), ACCENT)
        draw_text(surf, a.font(24), ch["title"], (x, y + 30), TEXT_DIM)
        for j, line in enumerate(wrap_text(a.font(22), ch["desc"], r.right - x - 12)):
            draw_text(surf, a.font(22), line, (x, y + 60 + j * 22), TEXT)
        w = C.WEAPONS[ch["weapon"]]
        draw_text(surf, a.font(21), f"Gun: {w['name']} ({w['dmg']:g} dmg, mag {w['mag']})", (x, y + 132), TEXT_DIM)
        bonus = ", ".join((f"+{int(v * 100)}% {k}" if isinstance(v, float) and v < 1 else f"+{v:g} {k}")
                          for k, v in ch["stats"].items())
        draw_text(surf, a.font(21), bonus, (x, y + 156), (150, 220, 160))
        if ch["id"] not in m.unlocked:
            self.ui.button(surf, pygame.Rect(x, y + 186, 250, 40), f"UNLOCK ({ch['cost']} E)",
                           lambda: self.pick(self.sel), enabled=m.essence >= ch["cost"], size=24)

    def draw_mirror(self, surf, r):
        a = self.app.assets
        m = self.app.meta
        draw_text(surf, a.font(22), "Permanent upgrades - they apply to YOUR character in co-op too.",
                  (r.x + 14, r.y + 10), TEXT_DIM)
        for i, up in enumerate(C.META_UPGRADES):
            y = r.y + 44 + i * 66
            rank = m.upgrades.get(up["id"], 0)
            draw_text(surf, a.font(26, True), up["name"], (r.x + 14, y + 4), TEXT)
            draw_text(surf, a.font(21), up["desc"], (r.x + 14, y + 30), TEXT_DIM)
            for k in range(len(up["costs"])):
                col = (210, 150, 255) if k < rank else (60, 50, 80)
                pygame.draw.rect(surf, col, (r.x + 200 + k * 20, y + 10, 14, 14), border_radius=3)
            cost = m.upgrade_cost(up["id"])
            br = pygame.Rect(r.right - 130, y + 8, 116, 40)
            if cost is None:
                draw_text(surf, a.font(24, True), "MAX", br.center, GOLD, "center")
            else:
                def buy(uid=up["id"]):
                    if m.buy_upgrade(uid):
                        self.app.sound.play("item")
                        self.app.tracker.check()
                        if self.session.me:
                            self.session.me["upgrades"] = dict(m.upgrades)
                    else:
                        self.say("Not enough essence")
                self.ui.button(surf, br, f"{cost} E", buy, enabled=m.essence >= cost, size=24)

    def draw_right(self, surf, r):
        a = self.app.assets
        s = self.session
        panel(surf, pygame.Rect(r.x, r.y, r.width, 250))
        draw_text(surf, a.font(28, True), "DIFFICULTY", (r.x + 14, r.y + 10), TEXT)
        for i, d in enumerate(C.DIFFICULTIES):
            br = pygame.Rect(r.x + 14, r.y + 48 + i * 50, r.width - 28, 42)
            can = s.mode != "client"
            self.ui.button(surf, br, d["name"], lambda i=i: s.set_difficulty(i), enabled=can,
                           selected=s.difficulty == i, accent=(120, 255, 140), size=26)
        draw_text(surf, a.font(20), C.DIFFICULTIES[s.difficulty]["desc"], (r.x + 14, r.y + 206), TEXT_DIM)
        info = pygame.Rect(r.x, r.y + 262, r.width, 220)
        panel(surf, info)
        lines = []
        if s.mode == "solo":
            lines = ["Solo run. Downed = dead,", "but Death Defiance and the", "Spare Uniform still save you."]
        else:
            lines = ["Co-op: shared gold, own items", "and boons. Downed players are", "revived by standing next to",
                     "them. Everyone down = run over.", "Enemies scale with team size."]
        if self.app.voice.settings.get("voice_mode") != "off" and s.online:
            key = self.app.meta.settings.get("ptt_key", "v").upper()
            mode = self.app.meta.settings.get("voice_mode")
            lines.append("")
            lines.append(f"Voice: {'hold ' + key if mode == 'ptt' else 'open mic'}")
            if self.app.voice.error:
                lines.append("Mic: unavailable (see settings)")
        for i, line in enumerate(lines):
            draw_text(surf, a.font(22), line, (info.x + 14, info.y + 14 + i * 26), TEXT_DIM)
        br = pygame.Rect(r.x, r.bottom - 100, r.width, 90)
        if s.mode == "client":
            ready = s.me["ready"] if s.me else False
            self.ui.button(surf, br, "READY!" if not ready else "UNREADY", self.start,
                           accent=(120, 255, 140) if not ready else (255, 150, 120), size=40, selected=ready)
        else:
            label = "START RUN" if s.mode == "solo" else "START GAME"
            self.ui.button(surf, br, label, self.start, accent=(120, 255, 140), size=40)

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
            self.ui.button(surf, pygame.Rect(x2, y + 300, bw, 54), "FIGHT THIS BOSS NOW",
                           lambda: self.start(boss=c["boss"] or bosses[0]), accent=(255, 100, 100), size=28)
            draw_text(surf, a.font(20), "Run cheats apply when you press START (or ENTER / FIGHT).", (x2, y + 368),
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
           "wanderer": "Wanders and sprays random shots.", "frostshooter": "Shots chill and slow you."}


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
