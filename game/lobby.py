"""Menus: main menu, join, the co-op lobby (with the cheat menu behind a code), settings, enemy index, achievements."""
import math
import random
import time
import pygame
from .settings import W, H, TITLE, TEXT, TEXT_DIM, GOLD, UI_EDGE
from .util import draw_text, wrap_text, V
from .widgets import UI, TextInput, panel, ACCENT
from .entities import draw_item_icon
from .enemies import base_resist, RES_PER_FLOOR, RES_ELITE
from . import theme as T
from .changelog import UPDATES
from .net import local_ips, DEFAULT_PORT, MAX_PLAYERS
from .session import Session, clean_name
from .achievements import ACHIEVEMENTS
from .voice import capture_devices
from .audio import TRACKS
from .i18n import verbatim
from . import content as C
from . import abilities as AB

ALL_SPRITES = ([c["sprite"] for c in C.CHARACTERS] + [e["sprite"] for e in C.ENEMIES.values()
                                                       if not e["sprite"].startswith("_")]
               + [b["sprite"] for b in C.BOSSES.values()])



CEL_WORDS = {
    # combos where part only goes to the teammates she is not targeting: say what you get solo
    "FUTILE_MINIPC": "FUTILE (co-op: + mini cutters)", "FUTILE_FALL": "FUTILE (co-op: + FALL)",
    "BITTER_CRUMBLE": "BITTER (co-op: + CRUMBLE)", "BITTER_FALL": "BITTER (co-op: + FALL)",
    "NO_ESCAPE_DF": "NO ESCAPE: FUTILE + CRUMBLE (co-op: + SILENCE)",
    "NO_ESCAPE_CRUMBLE": "NO ESCAPE: FUTILE + CRUMBLE (co-op: + 4 CRUMBLEs)",
    "SUPER_CUTTER": "SUPER CUTTER", "DAGGER_BEAM_SUPER": "SUPER CUTTER + SILENCE + FALL",
             "VIMP_DAGGER": "BOOM + SILENCE", "VIMP": "BOOM", "DIB": "DEATH IN BLOOM", "DIB360": "DEATH IN BLOOM 360", "MEMORY": "IN VAIN",
             "MINIPC": "MINI CUTTERS", "DF": "DAGGERS", "DAGGER": "SILENCE", "BITTER3": "BITTER (3 STARS)",
             "NO": "NO", "ESCAPE": "ESCAPE", "SUPER": "SUPER", "BEAM": "FALL"}
ALI_NAMES = {"cards": "Cards", "coins": "Gold Rush", "toccata": "Toccata", "roulette": "Roulette",
             "invoices": "Invoices", "waltz": "Waltz", "allin": "All In", "crush": "Crushing walls", "x_heads": "Heads",
             "x_bombs": "Bombs", "x_chaos": "Chaos suits", "x_swords": "Swords", "x_scythe": "Scythes",
             "x_blaster": "Blasters", "sidebuttons": "Side buttons", "spot": "Spotlight"}


def boss_attacks(bid):
    """{attack id: label} of a boss, for the cheat menu's attack test (in the order they show up)."""
    out = {}
    if bid == "celestial":
        from .celestial import ROTATIONS
        for ph in sorted(ROTATIONS):
            for name in ROTATIONS[ph]:
                if name not in out:
                    if name in CEL_WORDS:
                        label = CEL_WORDS[name]
                    elif name.startswith("NO_ESCAPE"):
                        label = "NO ESCAPE (" + CEL_WORDS.get(name[10:], name[10:]) + ")"
                    elif name in CEL_WORDS:
                        label = CEL_WORDS[name]
                    else:
                        label = " + ".join(CEL_WORDS.get(w, w) for w in name.split("_"))
                    out[name] = f"P{ph}: {label}"
        return out
    if bid == "ali_final":
        from .finalboss import PATTERNS
        for ph in sorted(PATTERNS):
            for pat in PATTERNS[ph]:
                for name in pat:
                    if name not in out:
                        out[name] = f"P{ph}: " + ALI_NAMES.get(name, name.replace("x_", "").replace("_", " ").title())
        return out
    bd = C.BOSSES.get(bid, {})
    for name in list(bd.get("attacks", [])) + list((bd.get("phase2") or {}).get("attacks", [])):
        out.setdefault(name, name.replace("_", " ").title())
    return out


def boss_phases(bid):
    """Phase names of a boss, for the cheat menu's phase picker (the run jumps there: Run.apply_boss_phase)."""
    if bid == "ali_final":
        return ["Calm", "Phase 2", "Phase 3", "Phase 4", "Phase 5"]
    if bid == "celestial":
        return ["Opening", "Phase 2", "Phase 3", "Break free"]
    bd = C.BOSSES.get(bid, {})
    return ["Phase 1", (bd.get("phase2") or {}).get("name", "Phase 2"),
            "Getting serious" if bd.get("final") else "Final phase"]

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



def daily_seed():
    """Today's date as a number (20261128): the daily run's seed."""
    import time
    return int(time.strftime("%Y%m%d"))

class MenuScene:
    music = "menu"

    def __init__(self, app):
        self.app = app
        self.ui = UI(app)
        self.bg = Backdrop(app.assets)

    def handle(self, e):
        if e.type == pygame.MOUSEWHEEL and self.ui.wheel(e.y):
            return
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self.ui.click(e.pos)
        elif e.type == pygame.MOUSEMOTION:
            self.ui.motion(e.pos, e.buttons)
        elif e.type == pygame.MOUSEBUTTONUP:
            self.ui.release()

    def update(self, dt):
        self.bg.update(dt)
        if not getattr(self, "snd_song", False):  # (the cheat menu's sound tester is playing a song: leave it be)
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



# =============================================================================== shared top bar
def top_bar(scene, surf, title, back, sub=None):
    """BACK button, title, optional note and the essence chip (the mockups' header)."""
    scene.ui.button(surf, pygame.Rect(32, 26, 110, 44), "<  BACK", back, size=21)
    r = T.text(surf, T.display(36), title, (160, 24), T.TEXT)
    if sub:
        T.text(surf, T.body(14), sub, (r.right + 18, 48), T.MUTED, "midleft")
    return r


# =============================================================================== essence upgrade tree
TREE_POS = {"might": (280, 150), "favor": (540, 150), "vitality": (280, 350), "defiance": (540, 300),
            "swift": (540, 400), "wallet": (280, 550), "blanks": (540, 500), "headstart": (540, 600)}
BRANCH_COL = {"POWER": T.RED, "SURVIVAL": T.GREEN, "FORTUNE": T.GOLD}


class UpgradeTreeScene(MenuScene):
    """The essence upgrades as a tree: three branches (Power, Survival, Fortune); a branch's second
    upgrades need rank 1 of its first."""

    def __init__(self, app, back):
        super().__init__(app)
        self.back = back
        self.sel = "vitality"
        self.msg, self.msg_t = "", 0.0

    def handle(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.set_scene(self.back)
            return
        super().handle(e)

    def update(self, dt):
        super().update(dt)
        self.msg_t -= dt

    def status(self, up):
        m = self.app.meta
        rank = m.upgrades.get(up["id"], 0)
        req = up.get("req")
        locked = bool(req) and m.upgrades.get(req, 0) < 1
        cost = m.upgrade_cost(up["id"])
        return rank, locked, cost, (cost is not None and not locked and m.essence >= cost)

    def buy(self):
        m = self.app.meta
        up = next(u for u in C.META_UPGRADES if u["id"] == self.sel)
        rank, locked, cost, afford = self.status(up)
        if afford and m.buy_upgrade(up["id"]):
            self.app.sound.play("item")
            self.app.tracker.check()
            sess = getattr(self.back, "session", None)
            if sess is not None and sess.me:
                sess.send_upgrades()  # (a client: the host hears about it)
        else:
            self.msg, self.msg_t = ("Needs the upgrade before it first" if locked else "Not enough essence"), 2.5

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        m = self.app.meta
        top_bar(self, surf, "ESSENCE UPGRADES", lambda: self.app.set_scene(self.back),
                "Permanent. They also apply to your character in co-op.")
        self.essence_chip(surf, (W - 32, 28))
        L = T.LINE_HI
        for x, y, w, h in ((210, 389, 35, 2), (245, 189, 2, 402), (245, 189, 35, 2), (245, 389, 35, 2),
                           (245, 589, 35, 2), (470, 189, 70, 2), (470, 389, 35, 2), (505, 339, 2, 102),
                           (505, 339, 35, 2), (505, 439, 35, 2), (470, 589, 35, 2), (505, 539, 2, 102),
                           (505, 539, 35, 2), (505, 639, 35, 2)):
            pygame.draw.rect(surf, L, (x, y, w, h))
        root = pygame.Rect(40, 345, 170, 90)
        T.box(surf, root, (43, 22, 56), T.VIOLET, 2)
        T.text(surf, T.display(17), "MIRROR", (root.centerx, root.centery - 10), (227, 210, 255), "center")
        ranks = sum(m.upgrades.values())
        T.text(surf, T.body(12), f"{ranks} ranks bought", (root.centerx, root.centery + 14), T.TEXT_2, "center")
        for label, y in (("POWER", 126), ("SURVIVAL", 326), ("FORTUNE", 526)):
            T.caps(surf, label, (280, y), BRANCH_COL[label], 12)
        mouse = self.ui.mouse()
        for up in C.META_UPGRADES:
            pos = TREE_POS.get(up["id"])
            if pos is None:
                continue
            rank, locked, cost, afford = self.status(up)
            r = pygame.Rect(pos[0], pos[1], 190, 80)
            on = self.sel == up["id"]
            bc = BRANCH_COL.get(up.get("branch"), T.GOLD)
            maxed = cost is None
            border = T.GOLD if (on or maxed) else (bc if rank > 0 else (T.LINE_HI if r.collidepoint(mouse) else T.LINE))
            T.box(surf, r, T.GOLD_DIM if on else ((18, 14, 25) if locked else T.SURF), border, 2)
            T.text(surf, T.display(16), up["name"], (r.x + 12, r.y + 9), T.FAINT if locked else T.TEXT)
            ctext = "MAX" if maxed else ("LOCKED" if locked else f"{cost} E")
            ccol = T.GOLD if maxed else ((90, 78, 108) if locked else (T.VIOLET if afford else T.MUTED))
            T.text(surf, T.body(12, True), ctext, (r.right - 12, r.y + 11), ccol, "topright")
            T.text(surf, T.body(12), T.fit(T.body(12), up["desc"], r.width - 24), (r.x + 12, r.y + 34), T.MUTED)
            for k in range(len(up["costs"])):
                pygame.draw.rect(surf, bc if k < rank else T.LINE_HI, (r.x + 12 + k * 22, r.bottom - 16, 18, 5))
            self.ui.regions.append((r, lambda uid=up["id"]: setattr(self, "sel", uid)))
        # detail
        up = next(u for u in C.META_UPGRADES if u["id"] == self.sel)
        rank, locked, cost, afford = self.status(up)
        d = pygame.Rect(W - 32 - 330, 100, 330, H - 128)
        T.box(surf, d, T.SURF, T.GOLD, 2)
        bc = BRANCH_COL.get(up.get("branch"), T.GOLD)
        T.caps(surf, up.get("branch", ""), (d.x + 22, d.y + 22), bc, 12)
        T.text(surf, T.display(30), up["name"], (d.x + 22, d.y + 42), T.TEXT)
        T.text(surf, T.body(15), up["desc"] + " per rank", (d.x + 22, d.y + 88), T.TEXT_2)
        T.text(surf, T.body(14), f"Rank {rank} / {len(up['costs'])}", (d.x + 22, d.y + 116), T.MUTED)
        for k, c in enumerate(up["costs"]):
            rr = pygame.Rect(d.x + 22, d.y + 146 + k * 40, d.width - 44, 34)
            T.box(surf, rr, T.BG, bc if k < rank else T.LINE, 1)
            T.text(surf, T.body(14), f"Rank {k + 1}", (rr.x + 12, rr.centery), T.TEXT if k < rank else T.MUTED, "midleft")
            T.text(surf, T.body(14), f"{c} E", (rr.right - 12, rr.centery), T.TEXT if k < rank else T.MUTED, "midright")
        req = next((u["name"] for u in C.META_UPGRADES if u["id"] == up.get("req")), None)
        note = ("Fully upgraded." if cost is None else (f"Needs {req} rank 1 first." if locked else
                ("You can afford the next rank." if afford else "Not enough essence yet.")))
        T.text(surf, T.body(13), note, (d.x + 22, d.bottom - 96), T.RED if locked else T.MUTED)
        label = "MAXED" if cost is None else ("LOCKED" if locked else f"BUY RANK {rank + 1} · {cost} E")
        self.ui.button(surf, pygame.Rect(d.x + 22, d.bottom - 74, d.width - 44, 56), label, self.buy,
                       enabled=afford, primary=afford, size=24)
        if self.msg_t > 0:
            T.text(surf, T.body(16, True), self.msg, (450, H - 20), T.ORANGE, "midbottom")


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
        from .updater import UPDATER
        if UPDATER.state == "ready" and UPDATER.auto:  # the auto-updater: restart into the new version
            self.restart_t = getattr(self, "restart_t", 5.0) - dt
            if self.restart_t <= 0:
                self.commit_name()
                UPDATER.install(self.app)

    def draw_update_card(self, surf, r):
        """A newer version on the GitHub page: update from here (the exe) or open the page."""
        from .updater import UPDATER, open_page
        st = UPDATER.state
        if st not in ("available", "downloading", "ready"):
            return
        T.box(surf, r, T.SURF, T.GREEN, 2)
        T.caps(surf, "UPDATE", (r.x + 18, r.y + 12), T.GREEN, 12)
        msg = UPDATER.status()
        if st == "ready" and UPDATER.auto:
            msg = f"{UPDATER.latest} downloaded. Restarting in {max(0, int(getattr(self, 'restart_t', 5.0)) + 1)}..."
        T.text(surf, T.body(14), T.fit(T.body(14), msg, r.width - 200), (r.x + 18, r.y + 36), T.TEXT)
        b = pygame.Rect(r.right - 170, r.centery - 20, 152, 40)
        if st == "downloading":
            T.meter(surf, pygame.Rect(b.x, b.centery - 6, b.width, 12), UPDATER.progress, T.GREEN, T.BG, T.LINE_HI, 1)
        elif st == "ready":
            if UPDATER.auto:
                self.ui.button(surf, b, "NOT NOW", lambda: setattr(UPDATER, "auto", False), size=17)
            else:
                self.ui.button(surf, b, "RESTART", lambda: (self.commit_name(), UPDATER.install(self.app)), size=18,
                               accent=T.GREEN, color=T.GREEN)
        elif UPDATER.can_install():
            self.ui.button(surf, b, "UPDATE", UPDATER.download, size=18, accent=T.GREEN, color=T.GREEN)
        else:
            self.ui.button(surf, b, "OPEN PAGE", open_page, size=17, accent=T.GREEN, color=T.GREEN)

    def go_solo(self):
        self.commit_name()
        self.app.set_scene(LobbyScene(self.app, Session.solo(self.app)))

    def go_host(self):
        """HOST CO-OP: first pick how friends reach you (HostPickScene)."""
        self.commit_name()
        self.app.set_scene(HostPickScene(self.app))

    def open_mirror(self):
        self.commit_name()
        self.app.set_scene(UpgradeTreeScene(self.app, self))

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
                       lambda: self.app.set_scene(JoinScene(self.app)), size=27, hint="type a code")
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
            T.text(surf, T.display(22), f"F{last.get('floor', 0) + 1}", tag.center,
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
        self.draw_update_card(surf, pygame.Rect(rx, 610, rw, 78))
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
def fit_display(text, size, width):
    """The biggest display font (at most size) that fits text in width."""
    while size > 14 and T.display(size).size(text)[0] > width:
        size -= 2
    return T.display(size)


HOST_MODES = [  # (mode, tag, title, what it is, colour, example label, example code, the catch)
    ("server", "RECOMMENDED", "JOIN CODE SERVER",
     "Friends anywhere join with a 5-letter code. Nothing to set up, phone hotspots work too.",
     "green", "A CODE LIKE", "KZ7QF", "After a quiet spell the server takes up to a minute to start."),
    ("lan", "FASTEST", "SAME WI-FI (LAN)",
     "Everyone on your home network. Instant, works without internet.",
     "cyan", "YOUR CODE", None, "Only for players on the same Wi-Fi or cable network."),
    ("router", "LEGACY", "OVER YOUR ROUTER",
     "Friends connect straight to your PC over the internet. Your router must open the game's port (the game "
     "tries this itself).",
     "orange", "A CODE LIKE", "R4WT-9HCK", "Many routers and phone hotspots block this. Try the code server first."),
]


class HostPickScene(MenuScene):
    """HOST CO-OP: how friends reach you. Each way hosts only its own way; the lobby shows the matching code."""

    def __init__(self, app, message=""):
        super().__init__(app)
        self.message, self.msg_t = message, 6.0 if message else 0.0

    def handle(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.set_scene(MainMenu(self.app))
            return
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.host(self.app.meta.settings.get("host_mode", "server"))
            return
        super().handle(e)

    def update(self, dt):
        super().update(dt)
        self.msg_t -= dt

    def host(self, mode):
        st = self.app.meta.settings
        st["host_mode"] = mode
        self.app.meta.save()
        port = int(st.get("port", DEFAULT_PORT))
        try:
            s = Session.hosting(self.app, port, mode)
        except OSError as e:
            self.message, self.msg_t = f"Could not host on port {port}: {e.strerror or e}", 6.0
            return
        self.app.set_scene(LobbyScene(self.app, s))

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        top_bar(self, surf, "HOST CO-OP", lambda: self.app.set_scene(MainMenu(self.app)),
                "How should friends reach you?")
        from .wsrelay import relay_url
        from .hostcode import encode
        port = int(self.app.meta.settings.get("port", DEFAULT_PORT))
        last = self.app.meta.settings.get("host_mode", "server")
        cols = {"green": T.GREEN, "cyan": T.CYAN, "orange": T.ORANGE}
        cw, gap, top = 380, 24, 128
        x0 = (W - (cw * 3 + gap * 2)) // 2
        for i, (mode, tag, title, what, col, label, example, catch) in enumerate(HOST_MODES):
            col = cols[col]
            r = pygame.Rect(x0 + i * (cw + gap), top, cw, 470)
            off = mode == "server" and not relay_url()
            T.box(surf, r, T.SURF, T.GOLD if mode == last else T.LINE, 2)
            T.caps(surf, tag, (r.x + 24, r.y + 26), col, 12)
            T.text(surf, T.display(26), title, (r.x + 24, r.y + 50), T.TEXT)
            for j, ln in enumerate(T.wrap(T.body(16), what, r.width - 48)[:4]):
                T.text(surf, T.body(16), ln, (r.x + 24, r.y + 100 + j * 24), T.TEXT_2)
            cb = pygame.Rect(r.x + 24, r.y + 210, r.width - 48, 96)
            T.box(surf, cb, T.BG, T.LINE, 2)
            T.caps(surf, label, (cb.x + 16, cb.y + 14), T.MUTED, 12)
            code = example or encode((local_ips() or ["127.0.0.1"])[0], port)
            T.text(surf, T.display(38 if len(code) <= 9 else 28), code, (cb.x + 16, cb.y + 38), col)
            note = "Not available in this version." if off else catch
            for j, ln in enumerate(T.wrap(T.body(14), note, r.width - 48)[:2]):
                T.text(surf, T.body(14), ln, (r.x + 24, r.y + 326 + j * 20), T.RED if off else T.FAINT)
            self.ui.button(surf, pygame.Rect(r.x + 24, r.bottom - 84, r.width - 48, 60), "HOST",
                           lambda m=mode: self.host(m), primary=mode == last and not off, size=26, enabled=not off)
        if self.msg_t > 0:
            T.text(surf, T.body(16, True), self.message, (W // 2, H - 40), T.RED, "center")
        else:
            T.text(surf, T.body(14), "Your pick is remembered for next time.", (W // 2, H - 40), T.FAINT, "center")


JOIN_VPNS = ("100.64.0.0/10", "26.0.0.0/8", "25.0.0.0/8")  # Tailscale / ZeroTier-style, Radmin VPN, Hamachi


def join_hint(host, error):
    """What to try after a failed join, for the address that was typed (appended to the error, or "")."""
    import ipaddress
    e = error.lower()
    if "refused" in e or "10061" in e:
        return (". There is a PC at that address, but no game is hosted on it. Is the host still in their lobby, and do "
                "you both use the same network port (Settings > Game)?")
    if "getaddrinfo" in e or "11001" in e or "name or service" in e or "nodename" in e:
        return ". That address doesn't exist: check it for typos."
    if not ("timed out" in e or "10060" in e or "did not properly respond" in e):
        return ""
    from .wsrelay import is_code
    if is_code(host):
        return ". The host didn't answer through the join code. Check it's the code in their lobby right now."
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return ". No answer. Check the code in the host's lobby, and that the host is still in it."
    if ip.is_loopback:
        return ". No game is hosted on this PC right now."
    if ip.version == 4 and any(ip in ipaddress.ip_network(n) for n in JOIN_VPNS):
        return (". No answer over the VPN. Check that you and the host are connected to the same VPN network, and "
                "that the host is in their lobby.")
    if ip.is_private:
        return (". No answer from the host's PC. Check that they are in their lobby and that this is the code it "
                "shows (it can change). Windows Firewall on the host's PC may be blocking the game: allow Gents & "
                "Gambits there.")
    return (". No answer. The host's router must forward the game's TCP port to their PC (the game tries this "
            "itself, but not every router allows it). Easier: the host picks the join code server.")


def join_failure(host, error):
    """The join screen's message for a failed join: the error plus what to try, each translated on its own."""
    from . import i18n
    return i18n.tr(error) + i18n.tr(join_hint(host, error))


class JoinScene(MenuScene):
    """JOIN GAME: one box for the code from the host's lobby (a 5-letter join code, a Same Wi-Fi / router code, or a
    plain address), your name, and a status line that says what's happening."""
    WAKE_HINT_AFTER = 3.0  # a join code that takes longer than this: the join-code server is waking up

    def __init__(self, app):
        super().__init__(app)
        st = app.meta.settings
        last = st.get("last_host", "")
        if last in ("127.0.0.1", "localhost"):  # the old default (still in older saves): start empty instead
            last = ""
        self.addr = TextInput(last, 60, allowed="0123456789.:abcdefghijklmnopqrstuvwxyz-ABCDEFGHIJKLMNOPQRSTUVWXYZ ")
        self.addr.active = True
        self.name = TextInput(st.get("name", "Player"), 16)
        self.session = None
        self.status, self.status_bad = "", False
        self.join_t = 0.0

    def handle(self, e):
        if self.name.active:
            r = self.name.handle(e)
            if r in ("enter", "escape"):
                self.commit_name()
            if r is not None:
                return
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

    def commit_name(self):
        self.name.active = False
        self.addr.active = True
        self.app.meta.settings["name"] = clean_name(self.name.text)
        self.name.text = self.app.meta.settings["name"]
        self.app.meta.save()

    def focus_name(self):
        self.name.active, self.addr.active = True, False

    def focus_addr(self):
        if self.name.active:
            self.commit_name()
        self.addr.active = True

    def back(self):
        if self.session:
            self.session.close()
        self.app.set_scene(MainMenu(self.app))

    def say_bad(self, text):
        self.status, self.status_bad = text, True

    def connect(self):
        """What was typed: a join code (server), a Same Wi-Fi / router code, or an address (host or host:port)."""
        from .wsrelay import is_code
        from . import hostcode
        text = self.addr.text.strip()
        if not text:
            self.say_bad("Type the code from the host's lobby.")
            return
        port = int(self.app.meta.settings.get("port", DEFAULT_PORT))
        keep = None  # what goes in RECENT (join codes change every lobby, so they don't)
        if is_code(text):
            host = text.upper()
        elif hostcode.looks_like(text):
            got = hostcode.decode(text)
            if got is None:
                self.say_bad("That code has a typo. Check it letter by letter with the host's lobby.")
                return
            host, port = got
            keep = hostcode.encode(host, port)
        elif "." in text or ":" in text or text.lower() == "localhost":
            host = text
            if text.count(":") == 1:
                host, p = text.split(":")
                try:
                    port = int(p)
                except ValueError:
                    self.say_bad("That address has a bad port after the ':'.")
                    return
            keep = text
        else:
            self.say_bad("That's not a code. Join codes have 5 letters (like KZ7QF); Same Wi-Fi and router codes "
                         "have 8 (like ZA9B-MA4K).")
            return
        st = self.app.meta.settings
        if keep:
            st["last_host"] = keep
            st["recent_hosts"] = ([keep] + [h for h in st.get("recent_hosts", []) if h != keep])[:4]
        self.app.meta.save()
        if self.session:
            self.session.close()
        self.session = Session.joining(self.app, host, port)
        self.status, self.status_bad = "Joining...", False
        self.join_t = time.monotonic()

    def update(self, dt):
        super().update(dt)
        s = self.session
        if s is None:
            return
        for kind, pid, m in s.poll():
            if kind == "closed":
                self.say_bad(join_failure(s.client.host if s.client else "", s.error or "Could not connect"))
                s.close()
                self.session = None
                return
        if s.client.state == "connected" and s.me is not None:
            self.app.set_scene(LobbyScene(self.app, s))
            return
        if getattr(s.client, "code", None) and s.client.state == "connecting" and \
                time.monotonic() - self.join_t > self.WAKE_HINT_AFTER:
            self.status = "Waking up the join-code server... this can take a minute."

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        a = self.app.assets
        top_bar(self, surf, "JOIN GAME", self.back, "Type the code from the host's lobby.")
        r = pygame.Rect(W // 2 - 330, 128, 660, 420)
        T.box(surf, r, T.SURF, T.LINE, 2)
        # the code: big letters in one box (codes are 5, 8 or 11 letters, or an address)
        T.caps(surf, "JOIN CODE", (r.x + 40, r.y + 36), T.MUTED, 14)
        cb = pygame.Rect(r.x + 40, r.y + 62, r.width - 80, 92)
        on = self.addr.active
        T.box(surf, cb, T.SURF_HI if self.addr.text else T.BG, T.GOLD if on else T.LINE_HI, 2)
        shown = self.addr.text.upper()
        f = T.display(52 if len(shown) <= 13 else 30)
        if shown:
            tr = T.text(surf, f, shown, (cb.x + 22, cb.centery + 2), T.TEXT, "midleft")
            cx = tr.right + 4
        else:
            T.text(surf, f, "KZ7QF", (cb.x + 22, cb.centery + 2), T.LINE_HI, "midleft")
            cx = cb.x + 20
        if on and int(time.monotonic() * 2) % 2 == 0:
            pygame.draw.rect(surf, T.GOLD, pygame.Rect(cx, cb.y + 20, 3, cb.height - 40))
        self.ui.regions.append((cb, self.focus_addr))
        T.caps(surf, "YOUR NAME", (r.x + 40, r.y + 182), T.MUTED, 14)
        nr = pygame.Rect(r.x + 40, r.y + 206, 360, 46)
        self.name.draw(surf, a, nr, "Player", 30)
        self.ui.regions.append((nr, self.focus_name))
        jb = pygame.Rect(r.x + 40, r.y + 286, 220, 60)
        self.ui.button(surf, jb, "JOIN", self.connect, primary=True, size=30)
        if self.status:
            f = T.body(16)
            lines = T.wrap(f, self.status, r.right - jb.right - 68)[:4]
            for i, ln in enumerate(lines):
                T.text(surf, f, ln, (jb.right + 28, jb.centery + (i - (len(lines) - 1) / 2) * 22),
                       T.RED if self.status_bad else T.GOLD, "midleft")
        T.text(surf, T.body(13), "Playing on the same Wi-Fi or a VPN? The host's IP address works in the code box too.",
               (r.x + 40, r.bottom - 34), T.FAINT)
        recent = self.app.meta.settings.get("recent_hosts", [])[:4]
        if recent:
            y = r.bottom + 24
            rc = T.caps(surf, "RECENT", (r.x, y + 20), T.MUTED, 13, anchor="midleft")
            x = rc.right + 16
            for h in recent:
                w = T.body(14).size(h)[0] + 28
                self.ui.button(surf, pygame.Rect(x, y, w, 40), h, lambda h=h: setattr(self.addr, "text", h), size=19)
                x += w + 8


# =============================================================================== crash screen
class CrashScene(MenuScene):
    """Shown when the game keeps failing: what happened and where the details are (crash.log)."""

    def __init__(self, app, error, log_path):
        super().__init__(app)
        self.error, self.log_path = error, log_path

    def handle(self, e):
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.app.set_scene(MainMenu(self.app))
            return
        super().handle(e)

    def copy_path(self):
        try:
            pygame.scrap.put_text(self.log_path)
        except Exception:
            pass

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        r = pygame.Rect(0, 0, 820, 330)
        r.center = (W // 2, H // 2)
        T.box(surf, r, T.SURF, T.RED, 2)
        T.text(surf, T.display(34), "SOMETHING WENT WRONG", (r.x + 30, r.y + 26), T.RED)
        y = r.y + 84
        for ln in T.wrap(T.body(16), "The game hit an error it couldn't get past. The details are saved in "
                                     "crash.log: please send that file to Myles so it can be fixed.", r.width - 60):
            T.text(surf, T.body(16), ln, (r.x + 30, y), T.TEXT_2)
            y += 24
        with __import__("game.i18n", fromlist=["verbatim"]).verbatim():
            T.text(surf, T.body(13), T.fit(T.body(13), self.error, r.width - 60), (r.x + 30, y + 10), T.MUTED)
            T.text(surf, T.body(13), T.fit(T.body(13), self.log_path, r.width - 60), (r.x + 30, y + 34), T.FAINT)
        self.ui.button(surf, pygame.Rect(r.x + 30, r.bottom - 74, 260, 48), "BACK TO MENU",
                       lambda: self.app.set_scene(MainMenu(self.app)), size=20, primary=True)
        self.ui.button(surf, pygame.Rect(r.x + 304, r.bottom - 74, 260, 48), "COPY LOG LOCATION", self.copy_path,
                       size=18)
        self.ui.end(surf)


# =============================================================================== lobby
def cheat_code_ok(code):
    """The cheat code is only kept as a hash, so it can't be read from the code or the exe."""
    import hashlib
    return hashlib.sha256(("gents-gambits:" + code).encode()).hexdigest() == CHEAT_HASH


CHEAT_HASH = "b64e48e670a6a9d5486d4c48c565d8778beddb552606a17177685aaca91f27fe"
CODE_LEN = 4


class LobbyScene(MenuScene):

    def __init__(self, app, session):
        super().__init__(app)
        self.session = session
        self.tab = "character"
        m = app.meta
        ids = [c["id"] for c in C.CHARACTERS]
        self.sel = ids.index(m.last_char) if m.last_char in ids else 0
        self.code = ""
        self.cheats_open = False
        self.keypad = None  # the code screen: dict(digits, shake, wrong)
        self.cheat_tab = "run"  # run | test | profile | sounds
        self.snd_kind = "fx"  # the sound tester's list: fx | songs
        self.snd_scroll = 0
        self.snd_last = None  # the sound tester's last pick (shown as "playing")
        self.snd_vol = 1.0  # the sound tester's own volume (x the settings' volumes)
        self.snd_song = False  # a song preview is playing (the lobby's music comes back when the menu closes)
        self.cheat = dict(god=False, start_floor=0, boss="", items=0, gold=0, enemy="", phase=1, attack="", event="")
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
        if c.get("event"):
            opts["event"] = c["event"]
        if c["start_floor"] or floor_now:
            opts["start_floor"] = c["start_floor"]
        if c["items"]:
            opts["items"] = c["items"]
        if c["gold"]:
            opts["gold"] = c["gold"]
        if boss:
            opts["boss"] = boss
            ph = min(c.get("phase", 1), len(boss_phases(boss)))
            if ph > 1:
                opts["boss_phase"] = ph
            if c.get("attack") and c["attack"] in boss_attacks(boss):
                opts["boss_attack"] = c["attack"]
            if boss == "ali_final" and c.get("stack"):
                opts["boss_stack"] = True  # the tested attack with its real-fight partners and pressure layer
            if boss == "celestial" and c.get("untargeted"):
                opts["boss_untargeted"] = True  # a stand-in takes her main attacks; you get the "others" part
        if enemy:
            opts["enemy_test"] = enemy
        if opts:
            opts["cheats"] = True
        if s.run_mode != "normal" and not boss and not enemy:
            opts["mode"] = s.run_mode
            if s.run_mode == "daily":
                opts["seed"] = daily_seed()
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
        if self.keypad is not None and e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                self.keypad = None
            elif e.key == pygame.K_BACKSPACE:
                self.keypad["digits"] = self.keypad["digits"][:-1]
            elif e.unicode and e.unicode.isdigit():
                self.keypad_digit(e.unicode)
            return
        if e.type == pygame.MOUSEWHEEL and self.cheats_open and self.cheat_tab == "sounds":
            self.snd_scroll = max(0, self.snd_scroll - e.y * 2)
            return
        if e.type == pygame.MOUSEWHEEL and self.cheats_open and self.cheat_tab == "events":
            self.ev_scroll = max(0, getattr(self, "ev_scroll", 0) - e.y)
            return
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                if self.cheats_open:
                    self.cheats_open = False
                else:
                    self.leave()
                return
            if e.unicode and e.unicode.isdigit():
                self.code = (self.code + e.unicode)[-CODE_LEN:]
                if len(self.code) == CODE_LEN and cheat_code_ok(self.code):
                    self.code = ""
                    self.app.cheats_unlocked = True
                    self.open_cheats()
            elif e.key in (pygame.K_LEFT, pygame.K_a):
                self.pick((self.sel - 1) % len(C.CHARACTERS))
            elif e.key in (pygame.K_RIGHT, pygame.K_d):
                self.pick((self.sel + 1) % len(C.CHARACTERS))
        super().handle(e)

    def update(self, dt):
        super().update(dt)
        if self.snd_song and not self.cheats_open:  # the cheat menu closed on a song preview: the lobby's music again
            self.snd_stop()
        self.msg_t -= dt
        self.confirm_reset -= dt
        if self.keypad is not None:
            self.keypad["shake"] = max(0.0, self.keypad["shake"] - dt)
            self.keypad["wrong"] = max(0.0, self.keypad["wrong"] - dt)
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
        if s.mode == "host":
            self.announce()

    # --------------------------------------------------------------- join code
    def draw_invite(self, surf, cell):
        """The squad's invite card: the code friends type, and where they type it."""
        T.dashed_rect(surf, cell, T.LINE_HI, 8, 6, 2)
        T.caps(surf, "INVITE FRIENDS", (cell.centerx, cell.y + 30), T.MUTED, 13, anchor="center")
        text, col = self.code_state()
        if self.join_code():
            T.text(surf, fit_display(text, 34, cell.width - 24), text, (cell.centerx, cell.centery + 2), col, "center")
            how = {"lan": "Same Wi-Fi only · JOIN GAME"}.get(
                getattr(self.session, "host_mode", "server"), "JOIN GAME, then type the code")
            f = T.body(13)
            T.text(surf, f, T.fit(f, how, cell.width - 16), (cell.centerx, cell.bottom - 26), T.FAINT, "center")
        elif col == T.GOLD:
            T.text(surf, T.body(14), "Your code shows here", (cell.centerx, cell.centery + 2), T.FAINT, "center")
            T.text(surf, T.body(13), "in a moment", (cell.centerx, cell.centery + 22), T.FAINT, "center")
        else:
            T.text(surf, T.body(14), text, (cell.centerx, cell.centery + 2), col, "center")
            T.text(surf, T.body(13), "See the chat", (cell.centerx, cell.centery + 22), T.FAINT, "center")

    def draw_code_panel(self, surf, x):
        """The header's code spot: CODE + the code friends type and one COPY, or what is happening instead."""
        r = pygame.Rect(x, 26, 274, 44)
        T.box(surf, r, T.SURF, T.LINE, 2)
        c = T.caps(surf, "CODE", (r.x + 14, r.centery), T.MUTED, 12, anchor="midleft")
        text, col = self.code_state()
        if self.join_code():
            T.text(surf, fit_display(text, 28, r.right - 74 - (c.right + 12)), text, (c.right + 12, r.centery + 1),
                   col, "midleft")
            self.ui.button(surf, pygame.Rect(r.right - 66, r.y + 9, 56, 26), "COPY", self.copy_address, size=13)
            return
        T.text(surf, T.body(15, True), text, (c.right + 12, r.centery), col, "midleft")
        relay = getattr(self.session, "relay", None)
        if col == T.GOLD and relay is not None:  # the server is starting: how long so far
            secs = int(time.monotonic() - relay.started)
            T.text(surf, T.body(14), f"{secs // 60}:{secs % 60:02d}", (r.right - 14, r.centery), T.FAINT, "midright")

    def join_code(self):
        """The code friends type for the way this lobby is hosted (HOST CO-OP picker), or None while there is none."""
        s = self.session
        mode = getattr(s, "host_mode", "server")
        if mode == "server":
            relay = getattr(s, "relay", None)
            return relay.code if relay is not None and relay.code else None
        from .hostcode import encode
        if mode == "router":
            ports = getattr(s, "ports", None)
            if ports is None or ports.state != "open" or not ports.public_ip:
                return None
            return encode(ports.public_ip, s.host.port)
        return encode((local_ips() or ["127.0.0.1"])[0], s.host.port)

    def code_state(self):
        """(text, colour) for the lobby's code spot: the code, or what is happening instead."""
        s = self.session
        mode = getattr(s, "host_mode", "server")
        code = self.join_code()
        if code:
            return code, {"server": T.GREEN, "lan": T.CYAN, "router": T.ORANGE}.get(mode, T.GREEN)
        if mode == "server":
            relay = getattr(s, "relay", None)
            if relay is None:
                return "Join codes are off", T.RED
            if relay.state == "failed":
                return "Server unavailable", T.RED
            return "Starting server...", T.GOLD
        ports = getattr(s, "ports", None)
        if ports is None or ports.state == "working":
            return "Opening port...", T.GOLD
        return "Port closed", T.RED

    def announce(self):
        """Says in the chat what friends type, once it's known, and what went wrong if it can't be."""
        s = self.session
        mode = getattr(s, "host_mode", "server")
        code = self.join_code()
        relay, ports = getattr(s, "relay", None), getattr(s, "ports", None)
        waking = relay is not None and relay.waking()  # only explained when the server really is asleep (> 3 s)
        key = (mode, code, getattr(relay, "state", None), waking, getattr(ports, "state", None))
        if key == getattr(self, "_announced", None):
            return
        self._announced = key
        if code:
            s.chat.system({"server": f"Friends join with code {code}: JOIN GAME, then type it.",
                           "lan": f"Friends on your Wi-Fi join with code {code}.",
                           "router": f"Friends join with code {code} (your router's port is open)."}[mode])
        elif mode == "server" and relay is not None and relay.state == "failed":
            s.chat.system(f"{relay.error}. Try again in a minute, or host on the same Wi-Fi instead.", T.ORANGE)
        elif mode == "server" and waking:
            s.chat.system("Starting the join-code server. It sleeps when nobody plays, so this can take a minute. "
                          "Your code shows at the top once it's ready.")
        elif mode == "router" and ports is not None and ports.state not in ("working", "open"):
            s.chat.system(ports.status(), T.ORANGE)

    def copy_address(self, which=None):
        """Copies the code friends type."""
        txt = self.join_code()
        if not txt:
            return
        try:
            pygame.scrap.put_text(txt)
            self.say("Code copied")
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

    def cheats_button(self):
        """CHEATS: asks for the code first (once per session)."""
        if self.cheats_open or getattr(self.app, "cheats_unlocked", False):
            self.open_cheats()
        else:
            self.keypad = dict(digits="", shake=0.0, wrong=0.0)

    def keypad_digit(self, d):
        k = self.keypad
        if k is None or len(k["digits"]) >= CODE_LEN:
            return
        k["digits"] += d
        self.app.sound.play("click")
        if len(k["digits"]) == CODE_LEN:
            if cheat_code_ok(k["digits"]):
                self.keypad = None
                self.app.cheats_unlocked = True
                self.open_cheats()
            else:
                k["digits"], k["shake"], k["wrong"] = "", 0.4, 1.6
                self.app.sound.play("hurt")

    def draw_keypad(self, surf):
        """The code screen: only the digit typed last is shown, the others are dots."""
        k = self.keypad
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 200))
        surf.blit(dim, (0, 0))
        self.ui.regions.append((pygame.Rect(0, 0, W, H), lambda: setattr(self, "keypad", None)))
        r = pygame.Rect(0, 0, 340, 470)
        r.center = (W // 2, H // 2 + 10)
        if k["shake"] > 0:
            r.x += int(10 * math.sin(k["shake"] * 60))
        T.box(surf, r, T.SURF, T.RED, 2)
        self.ui.regions.append((r, lambda: None))  # clicks inside the panel don't close it
        T.text(surf, T.display(26), "ENTER CODE", (r.centerx, r.y + 22), T.TEXT, "midtop")
        # the code: dots, and the last digit typed
        digits = k["digits"]
        sw, gap = 52, 12
        x0 = r.centerx - (CODE_LEN * sw + (CODE_LEN - 1) * gap) // 2
        for i in range(CODE_LEN):
            sr = pygame.Rect(x0 + i * (sw + gap), r.y + 70, sw, 62)
            T.box(surf, sr, T.BG, T.RED if k["wrong"] > 0 else (T.GOLD if i == len(digits) else T.LINE_HI), 2)
            if i < len(digits):
                if i == len(digits) - 1:
                    T.text(surf, T.display(34), digits[i], sr.center, T.TEXT, "center")
                else:
                    pygame.draw.circle(surf, T.TEXT_2, sr.center, 8)
        if k["wrong"] > 0:
            T.text(surf, T.body(14, True), "Wrong code", (r.centerx, r.y + 142), T.RED, "midtop")
        # the keypad
        keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "DEL", "0", "ESC"]
        bw, bh = 86, 58
        kx = r.centerx - (3 * bw + 2 * 10) // 2
        for i, key in enumerate(keys):
            br = pygame.Rect(kx + (i % 3) * (bw + 10), r.y + 172 + (i // 3) * (bh + 10), bw, bh)
            if key == "DEL":
                act = lambda: self.keypad and self.keypad.update(digits=self.keypad["digits"][:-1])
            elif key == "ESC":
                act = lambda: setattr(self, "keypad", None)
            else:
                act = lambda key=key: self.keypad_digit(key)
            self.ui.button(surf, br, key, act, size=26 if key.isdigit() else 18,
                           accent=T.RED if key == "ESC" else T.GOLD)

    def open_cheats(self):
        """The cheat menu: the CHEATS button in the header (after the code), or typing the code in the lobby."""
        if self.cheats_open:
            self.cheats_open = False
            return
        self.cheats_open = True
        self.app.sound.play("achievement")
        self.app.tracker.event("cheat_menu")

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        self.hover_char = None
        s = self.session
        # ---- header
        self.ui.button(surf, pygame.Rect(32, 26, 110, 44), "<  BACK", self.leave, size=21)
        T.text(surf, T.display(36), "LOBBY" if s.mode != "solo" else "PLAY SOLO", (160, 24), T.TEXT)
        hx = 160 + T.display(36).size("LOBBY" if s.mode != "solo" else "PLAY SOLO")[0] + 18
        if s.mode == "host":
            self.draw_code_panel(surf, hx)
        elif s.mode == "client":
            T.text(surf, T.body(14), "Connected to the host", (hx, 48), T.MUTED, "midleft")
        else:
            pass
        set_x = W - 32 - 140
        self.ui.button(surf, pygame.Rect(set_x, 26, 140, 44), "SETTINGS",
                       lambda: self.app.set_scene(SettingsScene(self.app, self)), size=21)
        cheat_x = set_x - 10 - 104
        self.ui.button(surf, pygame.Rect(cheat_x, 26, 104, 44), "CHEATS", self.cheats_button, size=20,
                       accent=T.RED, color=T.RED, selected=self.cheats_open)
        can = s.mode != "client"
        widths = [64, 84, 64, 84]
        x = cheat_x - 14 - sum(widths) - 6 * 3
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
        if s.mode == "solo":
            self.draw_solo(surf, left, right)
        else:
            top_h = 330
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
        if self.keypad is not None:
            self.draw_keypad(surf)
        self.ui.end(surf)

    def draw_solo(self, surf, left, right):
        """Play Solo: a big showcase of the picked character, the character row, run info and upgrades."""
        a = self.app.assets
        m = self.app.meta
        ch = C.CHARACTERS[self.sel]
        w = C.WEAPONS[C.starter_weapon(ch)]
        sp = C.SPECIALS[ch["special"]]
        show = pygame.Rect(left.x, left.y, left.width, left.height - 104 - 16)
        T.box(surf, show)
        por = pygame.Rect(show.x + 24, show.y + 24, 240, show.height - 48)
        T.box(surf, por, T.SURF_HI, T.GOLD, 2)
        side = min(por.width, por.height) - 8
        img = T.portrait(a, ch["sprite"], side)
        if ch["id"] not in m.unlocked:
            img = img.copy()
            img.fill((50, 45, 60, 255), special_flags=pygame.BLEND_RGBA_MULT)
        surf.blit(img, img.get_rect(center=por.center))
        x = por.right + 26
        tw = show.right - 24 - x
        T.caps(surf, ch.get("title", ""), (x, show.y + 28), T.MUTED, 12)
        T.text(surf, T.display(36), T.fit(T.display(36), ch["name"], tw), (x, show.y + 48), T.GOLD)
        y = show.y + 100
        for ln in T.wrap(T.body(15), ch.get("desc", "").split(" Special:")[0], tw)[:2]:
            T.text(surf, T.body(15), ln, (x, y), T.TEXT_2)
            y += 22
        dmg = (("HEALS", f"{w['dmg'] * 100:g}%") if w.get("heal") else
               ("DAMAGE", f"{w['dmg']:g}" + (f" x{w['pellets']}" if w.get("pellets", 1) > 1 else "")))  # (% of max HP)
        stats = [dmg,
                 ("SHOTS/S", f"{1 / w['delay']:.1f}"), ("MAG", str(w["mag"])), ("RELOAD", f"{w['reload']:g}s")]
        if w.get("melee"):  # a blade never runs dry: how far and how wide it cuts instead
            stats = [dmg, ("SWINGS/S", f"{1 / w['delay']:.1f}"), ("REACH", f"{w['reach']:g}"), ("ARC", f"{w['arc']:g}°")]
        cw = (tw - 24) // 4
        for i, (k, v) in enumerate(stats):
            b = pygame.Rect(x + i * (cw + 8), y + 12, cw, 58)
            pygame.draw.rect(surf, T.BG, b)
            T.text(surf, T.body(11), k, (b.x + 12, b.y + 8), T.MUTED)
            T.text(surf, T.display(20), v, (b.x + 12, b.y + 26), T.TEXT)
        y += 90
        bonus = ", ".join((f"{int(v * 100):+d}% {k}" if isinstance(v, float) and v < 1 else f"{v:+g} {k}")
                          for k, v in ch.get("stats", {}).items()) or "none"
        wnames = " + ".join(C.WEAPONS[k]["name"] for k in ch.get("weapons", [C.starter_weapon(ch)]))
        special_desc = ch["desc"].split(" Special:")[1].split(" - ", 1)[-1].strip() if " Special:" in ch.get("desc", "") else ""
        for label, val, col in (("Weapon", wnames, T.TEXT), ("Special (right mouse)",
                                f"{sp['name']} · {sp['cd']:g}s" + (f" · {special_desc}" if special_desc else ""), T.TEXT),
                                ("Bonus", bonus, T.GREEN)):
            lr = T.text(surf, T.body(14), label + "  ·  ", (x, y), T.MUTED)
            vr = T.text(surf, T.body(14, True), T.fit(T.body(14, True), val, tw - lr.width), (lr.right, y), col)
            if label == "Weapon" and not C.WEAPONS[C.starter_weapon(ch)].get("melee"):  # the gun itself, next to its name
                from .guns import gun_image
                img = gun_image(C.starter_weapon(ch), 56)
                surf.blit(img, img.get_rect(midleft=(vr.right + 12, vr.centery)))
            y += 24
        if ch["id"] not in m.unlocked:
            self.ui.button(surf, pygame.Rect(x, show.bottom - 64, 300, 44), f"UNLOCK · {ch['cost']} ESSENCE",
                           lambda: self.pick(self.sel), enabled=m.essence >= ch["cost"], accent=T.VIOLET, size=20,
                           color=(227, 210, 255))
        self.draw_characters(surf, pygame.Rect(left.x, show.bottom + 16, left.width, 104))
        # right column
        info = pygame.Rect(right.x, right.y, right.width, 196)
        T.box(surf, info)
        T.caps(surf, "THIS RUN", (info.x + 18, info.y + 18), T.MUTED, 12)
        yy = info.y + 46
        for ln in ("6 floors, each one big map. Beat 3 of its 4 bosses for their Boss Keys to open the exit.",
                   "Downed means dead. Death Defiance still saves you."):
            for sub_ in T.wrap(T.body(14), ln, info.width - 36):
                T.text(surf, T.body(14), sub_, (info.x + 18, yy), T.TEXT_2)
                yy += 20
            yy += 6
        d = C.DIFFICULTIES[self.session.difficulty]
        T.text(surf, T.body(13, True), f"{d['name']}: {d['desc']}", (info.x + 18, info.bottom - 28),
               T.DIFF_COLORS[self.session.difficulty % 4])
        self.draw_mode(surf, pygame.Rect(right.x, info.bottom + 14 + 118 + 14, right.width, 150))
        ur = pygame.Rect(right.x, info.bottom + 14, right.width, 118)
        hover = ur.collidepoint(self.ui.mouse())
        T.box(surf, ur, T.SURF_HI if hover else T.SURF, T.VIOLET if hover else T.LINE, 2)
        T.caps(surf, "ESSENCE UPGRADES", (ur.x + 18, ur.y + 18), T.MUTED, 12)
        T.text(surf, T.body(13, True), str(m.essence), (ur.right - 18, ur.y + 18), T.VIOLET, "topright")
        ranks = " · ".join(f"{u['name']} {m.upgrades[u['id']]}" for u in C.META_UPGRADES if m.upgrades.get(u["id"]))
        for j_, ln in enumerate(T.wrap(T.body(13), ranks or "Nothing bought yet.", ur.width - 36)[:2]):
            T.text(surf, T.body(13), ln, (ur.x + 18, ur.y + 44 + j_ * 18), T.TEXT_2)
        T.text(surf, T.body(13), "Open the upgrade tree  >", (ur.x + 18, ur.bottom - 26), T.GOLD)
        self.ui.regions.append((ur, lambda: self.app.set_scene(UpgradeTreeScene(self.app, self))))
        self.ui.button(surf, pygame.Rect(right.x, right.bottom - 64, right.width, 64), "START RUN", self.start,
                       size=30, primary=True)

    def draw_mode(self, surf, r):
        """NORMAL / DAILY (the host picks, clients see the choice)."""
        s = self.session
        T.box(surf, r)
        T.caps(surf, "MODE", (r.x + 16, r.y + 14), T.MUTED, 12)
        can = s.mode != "client"
        modes = [("normal", "NORMAL"), ("daily", "DAILY")]
        bw = (r.width - 32 - 6) // 2
        for i, (key, label) in enumerate(modes):
            self.ui.button(surf, pygame.Rect(r.x + 16 + i * (bw + 6), r.y + 38, bw, 36), label,
                           lambda k=key: s.set_run_mode(k), enabled=can or s.run_mode == key,
                           selected=s.run_mode == key, size=17)
        if s.run_mode == "daily":
            from . import i18n
            desc = i18n.tr("Today's dungeon: the same floors for everyone, all day.")  # two sentences, each
            best = self.app.meta.daily                                               # translated on its own
            if best and best.get("day") == daily_seed():
                deep = "the end" if best.get("victory") else f"F{best['floor'] + 1}"
                desc += " " + i18n.tr(f"Your best today: {deep}.")
        else:
            desc = "The full run: 6 big floors of rooms, shops and shrines, 4 bosses on each."
        for i, ln in enumerate(T.wrap(T.body(13), desc, r.width - 32)[:3]):
            T.text(surf, T.body(13), ln, (r.x + 16, r.y + 86 + i * 18), T.TEXT_2)

    def draw_players(self, surf, r):
        a = self.app.assets
        s = self.session
        n = len(s.players)
        slots = MAX_PLAYERS if s.online else 1
        sq = T.caps(surf, f"SQUAD · {n} / {slots}", (r.x, r.y), T.MUTED, 14)
        if s.online:
            ready = sum(1 for p in s.players.values() if p["ready"])
            rd = T.text(surf, T.body(13), f"{ready} ready", (r.right, r.y + 2), T.MUTED, "topright")
            if n > 1:  # what co-op adds for this squad
                from .run import coop_scaling
                c = coop_scaling(n)
                txt = (f"Co-op: enemies +{round((c['hp'] - 1) * 100)}% HP, +{round((c['dmg'] - 1) * 100)}% damage, "
                       f"x{c['count']:g} as many, {round((c['tempo'] - 1) * 100)}% faster · "
                       f"bosses +{round((c['boss_hp'] - 1) * 100)}% HP · prices +{round((c['count'] - 1) * 100)}%")
                f = T.body(13)
                T.text(surf, f, T.fit(f, txt, rd.x - sq.right - 40), (sq.right + 20, sq.centery), T.ORANGE, "midleft")
        pings = s.pings()
        speaking = s.voice.speaking_set(list(s.players)) if s.online else set()
        plist = [p for _, p in sorted(s.players.items())]
        cols, gap = 4, 12
        cw = (r.width - gap * (cols - 1)) // cols
        ch_ = 146
        for i in range(max(slots, 4) if s.online else 1):
            cell = pygame.Rect(r.x + (i % cols) * (cw + gap), r.y + 28 + (i // cols) * (ch_ + gap), cw, ch_)
            if i >= len(plist):
                if i == len(plist) and s.mode == "host":  # one invite card with the code, not a wall of open slots
                    self.draw_invite(surf, cell)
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
            T.text(surf, T.body(12), C.WEAPONS[C.starter_weapon(chd)]["name"], (cell.x + 14, cell.y + 92), T.MUTED)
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
            lines = ["Solo run: downed means dead, but Death Defiance", "and the Spare Suit still save you.",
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
            label = C.WEAPONS[C.starter_weapon(ch)]["name"]
            T.text(surf, T.body(12), T.fit(T.body(12), label, cw - 8), (cell.centerx, cell.bottom - 12),
                   T.FAINT if locked else T.TEXT_2, "center")
            self.ui.regions.append((cell, lambda i=i: self.pick(i)))
            if hover:
                self.hover_char = (i, cell)
        if r.height >= 130:
            T.text(surf, T.body(13), "Hover a character for stats · click to pick · locked ones unlock with essence",
                   (r.x, r.y + 116), T.FAINT)

    def draw_char_tooltip(self, surf, i, cell):
        """Stats & abilities of the hovered character."""
        m = self.app.meta
        ch = C.CHARACTERS[i]
        w = C.WEAPONS[C.starter_weapon(ch)]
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
        wd = (f"heals {w['dmg'] * 100:g}%" if w.get("heal") else
              f"{w['dmg']:g} dmg" + (f" x{w['pellets']}" if w.get("pellets", 1) > 1 else ""))
        rows = [("WEAPON", " + ".join(C.WEAPONS[k]["name"] for k in ch.get("weapons", [C.starter_weapon(ch)]))),
                ("", wd + (f" · {1 / w['delay']:.1f} swings/s · reach {w['reach']:g} · arc {w['arc']:g}°"
                           if w.get("melee") else
                           f" · {1 / w['delay']:.1f} shots/s · mag {w['mag']} · reload {w['reload']:g}s")),
                ("SPECIAL", f"{sp['name']} (right mouse) · {sp['cd']:g}s cooldown")]
        if " Special:" in ch.get("desc", ""):
            rows.append(("", ch["desc"].split(" Special:")[1].split(" - ", 1)[-1].strip()))
        bonus = ", ".join((f"{int(v * 100):+d}% {k}" if isinstance(v, float) and v < 1 else f"{v:+g} {k}")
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
        ranks = ", ".join(f"{u['name']} {m.upgrades[u['id']]}" for u in C.META_UPGRADES if m.upgrades.get(u["id"]))
        T.text(surf, T.body(15), T.fit(T.body(15), ranks or "Nothing bought yet.", r.width - 280), (r.x, r.y + 34),
               T.TEXT_2)
        self.ui.button(surf, pygame.Rect(r.x, r.y + 70, 260, 50), "OPEN UPGRADE TREE",
                       lambda: self.app.set_scene(UpgradeTreeScene(self.app, self)), accent=T.VIOLET, size=22,
                       color=(227, 210, 255))

    def draw_right(self, surf, r):
        a = self.app.assets
        s = self.session
        start_h = 64
        y = r.y
        if s.mode != "solo":
            voice_h = 128
            mode_h = 150
            self.draw_mode(surf, pygame.Rect(r.x, r.bottom - start_h - 12 - mode_h, r.width, mode_h))
            chat = pygame.Rect(r.x, y, r.width, r.height - start_h - voice_h - mode_h - 36)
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
        """The cheat menu: four tabs (RUN, TEST, PROFILE, SOUNDS) so only one group of cheats shows at a time."""
        m = self.app.meta
        s = self.session
        c = self.cheat
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 190))
        surf.blit(dim, (0, 0))
        r = pygame.Rect(0, 0, 900, 580)
        r.center = (W // 2, H // 2 + 6)
        T.box(surf, r, T.SURF, T.RED, 2)
        # header
        f = T.display(30)
        T.text(surf, f, "CHEATS", (r.x + 26, r.y + 18), T.TEXT)
        self.ui.button(surf, pygame.Rect(r.right - 26 - 130, r.y + 16, 130, 42), "CLOSE",
                       lambda: setattr(self, "cheats_open", False), size=18, hint="ESC")
        top = r.y + 72
        pygame.draw.line(surf, T.LINE, (r.x + 2, top), (r.right - 3, top))
        foot = r.bottom - 42
        pygame.draw.line(surf, T.LINE, (r.x + 2, foot), (r.right - 3, foot))
        # tabs
        nav = pygame.Rect(r.x, top, 200, foot - top)
        pygame.draw.line(surf, T.LINE, (nav.right, nav.y + 1), (nav.right, nav.bottom - 1))
        tabs = [("run", "RUN", "God mode, floor, bonuses"), ("test", "TEST", "Bosses, attacks, enemies"),
                ("profile", "PROFILE", "Unlocks and resets"), ("sounds", "SOUNDS", "Every sound and song"),
                ("events", "EVENTS", "Test the global events")]
        mouse = pygame.mouse.get_pos()
        for i, (tid, label, sub) in enumerate(tabs):
            tr = pygame.Rect(nav.x + 12, nav.y + 16 + i * 68, nav.width - 24, 62)
            on = self.cheat_tab == tid
            if on or tr.collidepoint(mouse):
                pygame.draw.rect(surf, T.SURF_HI, tr)
            if on:
                pygame.draw.rect(surf, T.RED, (tr.x, tr.y, 3, tr.height))
            T.text(surf, T.display(17), label, (tr.x + 16, tr.y + 10), T.TEXT if on else T.TEXT_2)
            T.text(surf, T.body(12), sub, (tr.x + 16, tr.y + 37), T.MUTED)
            self.ui.regions.append((tr, lambda t=tid: setattr(self, "cheat_tab", t)))
        body = pygame.Rect(nav.right + 28, top + 22, r.right - nav.right - 56, foot - top - 44)
        host = s.mode != "client"
        if self.cheat_tab == "profile":
            self.cheats_profile(surf, body, m, s)
        elif self.cheat_tab == "sounds":
            self.cheats_sounds(surf, body)
        elif not host:
            T.text(surf, T.body(16), "Only the host sets up the run.", body.center, T.MUTED, "center")
        elif self.cheat_tab == "run":
            self.cheats_run(surf, body, c)
        elif self.cheat_tab == "events":
            self.cheats_events(surf, body, c)
        else:
            self.cheats_test(surf, body, c)
        # footer: the last message, else the rules
        if self.msg_t > 0 and self.msg:
            T.text(surf, T.body(14, True), self.msg, (r.centerx, foot + 21), T.ORANGE, "center")
        else:
            T.text(surf, T.body(13), "Runs started with cheats don't earn trophies.", (r.x + 26, foot + 21),
                   T.MUTED, "midleft")
            T.text(surf, T.body(13), "Cheats apply when the run starts.", (r.right - 26, foot + 21), T.MUTED,
                   "midright")

    def cheats_sounds(self, surf, b):
        """The sound tester: every sound effect and every song in the game, click one to hear it."""
        snd = self.app.sound
        fx, songs = snd.catalog()
        items = fx if self.snd_kind == "fx" else songs
        half = (b.width - 20) // 2
        self.chips(surf, pygame.Rect(b.x, b.y, 290, 40), ["fx", "songs"], self.snd_kind, self.snd_pick_kind,
                   {"fx": "EFFECTS", "songs": "SONGS"})
        self.ui.button(surf, pygame.Rect(b.right - 100, b.y, 100, 40), "STOP", self.snd_stop, size=18,
                       accent=T.RED)
        vx = b.x + 345  # the tester's volume, between the count and STOP
        T.text(surf, T.body(13), "VOLUME", (vx, b.y + 20), T.MUTED, "midleft")
        T.text(surf, T.body(13, True), f"{self.snd_vol:.0%}", (b.right - 112, b.y + 20), T.TEXT, "midright")
        self.ui.slider(surf, pygame.Rect(vx + 62, b.y + 8, max(60, b.right - 160 - vx - 62), 24), self.snd_vol,
                       self.snd_set_vol)
        cols, rh = 2, 32
        area = pygame.Rect(b.x, b.y + 54, b.width, b.height - 54 - 26)
        rows_vis = area.height // rh
        max_scroll = max(0, (len(items) + cols - 1) // cols - rows_vis)
        self.snd_scroll = max(0, min(self.snd_scroll, max_scroll))
        cw = (area.width - 8 * (cols - 1)) // cols
        with verbatim():  # sound and song ids, as the code names them
            for i, name in enumerate(items):
                row = i // cols - self.snd_scroll
                if not 0 <= row < rows_vis:
                    continue
                br = pygame.Rect(area.x + (i % cols) * (cw + 8), area.y + row * rh, cw, rh - 4)
                ready = self.snd_kind == "fx" or name in snd.music_ready
                self.ui.button(surf, br, name, lambda n=name: self.snd_try(n), size=17,
                               selected=name == self.snd_last, color=None if ready else T.MUTED)
            T.text(surf, T.body(13), f"{len(items)}", (b.x + 302, b.y + 20), T.MUTED, "midleft")
        if self.snd_song and self.snd_last not in snd.music_ready:
            T.text(surf, T.body(13), "Making that song...", (b.x, b.bottom - 4), T.MUTED, "bottomleft")
        elif not self.snd_last:
            T.text(surf, T.body(13), "Click a sound to hear it.", (b.x, b.bottom - 4), T.MUTED, "bottomleft")
        if max_scroll:
            T.text(surf, T.body(12, True), "scroll for more", (b.right, b.bottom - 4), T.MUTED, "bottomright")

    def snd_pick_kind(self, kind):
        if kind != self.snd_kind and not self.snd_song:
            self.snd_last = None
        self.snd_kind = kind
        self.snd_scroll = 0

    def snd_try(self, name):
        """Play one entry of the sound tester (a song replaces the lobby's music until STOP or the menu closes)."""
        self.snd_last = name
        if self.snd_kind == "fx":
            r = self.app.sound.play(name, min_gap=0)
            if r:
                v = self.app.sound.vol("sfx") * self.snd_vol
                r[0].set_volume(v, v)
        else:
            self.app.sound.preview_gain = self.snd_vol
            self.app.sound.music(name, exact=True)
            self.snd_song = True

    def snd_set_vol(self, val):
        self.snd_vol = round(val, 2)
        self.app.sound.preview_gain = self.snd_vol  # a song preview follows at once

    def snd_stop(self):
        """Cut every sound the tester started and bring the lobby's music back."""
        try:
            pygame.mixer.stop()
        except pygame.error:
            pass
        self.snd_last = None
        if self.snd_song:
            self.snd_song = False
            self.app.sound.music(self.music)

    def chips(self, surf, rect, values, current, on_pick, labels=None):
        """A row of one-click choices (the selected one lit)."""
        n = len(values)
        w = (rect.width - 6 * (n - 1)) / n
        for i, v in enumerate(values):
            cr = pygame.Rect(int(rect.x + i * (w + 6)), rect.y, int(w), rect.height)
            self.ui.button(surf, cr, (labels or {}).get(v, str(v)), lambda v=v: on_pick(v), size=18,
                           selected=v == current)

    def cheats_events(self, surf, b, c):
        """The event tester: every global event, with a button that starts a run (floor 2 or the floor picked on
        the RUN tab) where it happens - a timed one goes off a few seconds in."""
        from .events import EVENTS
        T.caps(surf, "ON NORMAL RUNS", (b.x, b.y), T.MUTED, 12)
        evs = ["", "none"] + list(EVENTS)
        self.chips(surf, pygame.Rect(b.x, b.y + 24, b.width, 44), evs, c.get("event", ""),
                   lambda v: c.update(event=v), dict({"": "Random", "none": "Never"},
                                                     **{k: d["name"].title() for k, d in EVENTS.items()}))
        T.caps(surf, "GLOBAL EVENTS", (b.x, b.y + 84), T.MUTED, 12)
        top, rh, h = b.y + 108, 96, 86  # the rows scroll (the mouse wheel) when they don't all fit
        rows_vis = max(1, (b.bottom - 22 - top + rh - h) // rh)
        max_scroll = max(0, len(EVENTS) - rows_vis)
        self.ev_scroll = max(0, min(getattr(self, "ev_scroll", 0), max_scroll))
        for i, (k, d) in enumerate(list(EVENTS.items())[self.ev_scroll:self.ev_scroll + rows_vis]):
            y = top + i * rh
            row = pygame.Rect(b.x, y, b.width, h)
            pygame.draw.rect(surf, T.SURF_HI, row)
            name = d["name"] + ("  (rare)" if d.get("rare") else "") + ("  (off: cheats only)" if d.get("off") else "")
            T.text(surf, T.display(17), name, (row.x + 16, row.y + 10), T.TEXT)
            for j, ln in enumerate(T.wrap(T.body(13), d["desc"], row.width - 200)[:3]):
                T.text(surf, T.body(13), ln, (row.x + 16, row.y + 34 + j * 17), T.TEXT_2)
            self.ui.button(surf, pygame.Rect(row.right - 160, row.y + 21, 144, 44), "TEST",
                           lambda k=k: self.test_event(c, k), primary=True, accent=T.RED, size=18)
        if max_scroll:
            T.text(surf, T.body(12, True), "scroll for more", (b.right, b.bottom - 4), T.MUTED, "bottomright")

    def test_event(self, c, k):
        keep = c.get("event", "")
        c["event"] = k
        if c["start_floor"] < 1:
            c["start_floor"] = 1
        try:
            self.start(floor_now=True)
        finally:
            c["event"] = keep

    def cheats_run(self, surf, b, c):
        self.ui.toggle(surf, pygame.Rect(b.x, b.y, b.width, 44), c["god"], lambda v: c.update(god=v), "God mode")
        nf = len(C.FLOORS)
        fi = c["start_floor"]
        y = b.y + 70
        T.caps(surf, "START ON FLOOR", (b.x, y), T.MUTED, 12)
        T.text(surf, T.body(14, True), C.FLOORS[fi]["name"], (b.x + 150, y - 2), T.GOLD)
        self.chips(surf, pygame.Rect(b.x, y + 24, b.width, 46), list(range(nf)), fi,
                   lambda v: c.update(start_floor=v), {i: str(i + 1) for i in range(nf)})
        y += 100
        half = (b.width - 20) // 2
        T.caps(surf, "BONUS ITEMS", (b.x, y), T.MUTED, 12)
        self.chips(surf, pygame.Rect(b.x, y + 24, half, 44), [0, 5, 10, 25], c["items"], lambda v: c.update(items=v))
        T.caps(surf, "BONUS GOLD", (b.x + half + 20, y), T.MUTED, 12)
        self.chips(surf, pygame.Rect(b.x + half + 20, y + 24, half, 44), [0, 500, 2000, 9999], c["gold"],
                   lambda v: c.update(gold=v))
        self.ui.button(surf, pygame.Rect(b.right - 280, b.bottom - 52, 280, 52), f"START ON FLOOR {fi + 1}",
                       lambda: self.start(floor_now=True), primary=True, accent=T.RED, size=20)

    def boss_info(self, bid):
        if bid == "celestial":
            return "The Celestial", f"{len(boss_phases(bid))} phases · RES {base_resist('boss:celestial')}% · The Void", \
                "Celestial/Portrait"
        if bid == "ali_final":
            return "Ali Shalileh, final", \
                f"{len(boss_phases(bid))} phases · RES {base_resist('boss:ali_final')}% · The Ball Room", \
                "Final/Ali Enraged"
        bd = C.BOSSES[bid]
        where = next((fl["name"] for fl in C.FLOORS if bid in fl.get("bosses", ())), "")
        name = "David Mario (duo)" if bid == "davidmario" else bd["name"]
        bf = next((i for i, fl in enumerate(C.FLOORS) if bid in fl.get("bosses", ())), 0)
        res = base_resist("boss:" + bid, floor_idx=bf, final=bd.get("final"))
        return name, f"{len(boss_phases(bid))} phases · RES {res}%" + (f" · {where}" if where else ""), \
            bd.get("sprite")

    def enemy_info(self, eid):
        from .void_enemies import EVENTS
        if eid in EVENTS:
            spr = next((sp for key, _n, sp, _d in IndexScene.EVENTS if key == "event:" + eid), None)
            return EVENTS[eid].replace(" (event)", ""), "Event · The Void", spr
        d = C.ENEMIES[eid]
        fl = [f["name"] for f in C.FLOORS if eid in f["enemies"]]
        tag = fl[0] + (f" +{len(fl) - 1}" if len(fl) > 1 else "") if fl else "Not on a floor"
        return d["name"], f"RES {base_resist('enemy:' + eid, d['hp'])}%+ · " + tag, d.get("sprite")

    def cheats_test(self, surf, b, c):
        bosses = list(C.BOSSES) + ["celestial", "ali_final"]
        cur = c["boss"] or bosses[0]
        phases = boss_phases(cur)
        if c.get("phase", 1) > len(phases):
            c["phase"] = 1
        atks = boss_attacks(cur)
        if c.get("attack") not in atks:
            c["attack"] = ""
        # boss card (the Celestial also gets a "you are targeted / not targeted" choice)
        cel = cur == "celestial"
        ali = cur == "ali_final"
        card = pygame.Rect(b.x, b.y, b.width, 262 if (cel or ali) else 206)
        T.box(surf, card, T.BG, T.LINE, 2)
        T.text(surf, T.display(15), "BOSS", (card.x + 16, card.y + 12), T.TEXT)
        n = len(phases)
        pw = n * 44 + (n - 1) * 6
        T.caps(surf, "WHO", (card.x + 16, card.y + 42), T.MUTED, 11)
        T.caps(surf, "PHASE", (card.right - 16 - pw, card.y + 42), T.MUTED, 11)
        self.chips(surf, pygame.Rect(card.right - 16 - pw, card.y + 62, pw, 54), list(range(1, n + 1)),
                   c.get("phase", 1), lambda v: c.update(phase=v))
        # attack row (drawn before the picker so the picker's open list lies on top)
        ay = card.y + 140
        self.ui.dropdown(surf, pygame.Rect(card.x + 16, ay, card.width - 32 - 150 - 12, 44), [""] + list(atks),
                         c.get("attack", ""), lambda v: c.update(attack=v), "Attack", {"": "Any (normal fight)", **atks})
        self.ui.button(surf, pygame.Rect(card.right - 16 - 150, ay, 150, 44), "FIGHT",
                       lambda: self.start(boss=cur), primary=True, accent=T.RED, size=20)
        if ali:
            T.text(surf, T.body(15), "Stacking", (card.x + 16, ay + 78), T.TEXT, "midleft")
            self.chips(surf, pygame.Rect(card.x + 96, ay + 56, 330, 44), [False, True], bool(c.get("stack")),
                       lambda v: c.update(stack=v), {False: "Off", True: "On (real fight)"})
            hint = ("Partner attacks and the", "pressure layer, as in the fight.") if c.get("stack") else                 ("Only the chosen attack.", "")
            T.text(surf, T.body(12), hint[0], (card.x + 440, ay + 70), T.MUTED, "midleft")
            T.text(surf, T.body(12), hint[1], (card.x + 440, ay + 86), T.MUTED, "midleft")
        if cel:
            T.text(surf, T.body(15), "You are", (card.x + 16, ay + 78), T.TEXT, "midleft")
            self.chips(surf, pygame.Rect(card.x + 96, ay + 56, 330, 44), [False, True], bool(c.get("untargeted")),
                       lambda v: c.update(untargeted=v), {False: "Targeted", True: "Not targeted"})
            hint = ("A stand-in is her target;", "you get the co-op extras.") if c.get("untargeted") else \
                ("Her attacks aim at you.", "")
            T.text(surf, T.body(12), hint[0], (card.x + 440, ay + 70), T.MUTED, "midleft")
            T.text(surf, T.body(12), hint[1], (card.x + 440, ay + 86), T.MUTED, "midleft")
        self.ui.picker(surf, pygame.Rect(card.x + 16, card.y + 62, card.width - 32 - pw - 16, 54), bosses, cur,
                       lambda v: c.update(boss=v, phase=1, attack=""), self.boss_info, "cheat_boss")
        # enemy card
        from .void_enemies import EVENTS
        foes = [k for k in C.ENEMIES if not k.startswith("_")] + list(EVENTS)
        cur_e = c.get("enemy") or foes[0]
        card2 = pygame.Rect(b.x, card.bottom + 16, b.width, 112)
        T.box(surf, card2, T.BG, T.LINE, 2)
        T.text(surf, T.display(15), "ENEMY", (card2.x + 16, card2.y + 12), T.TEXT)
        self.ui.button(surf, pygame.Rect(card2.right - 16 - 150, card2.y + 44, 150, 54), "TEST",
                       lambda: self.start(enemy=cur_e), accent=T.RED, color=T.RED, size=20)
        self.ui.picker(surf, pygame.Rect(card2.x + 16, card2.y + 44, card2.width - 32 - 150 - 12, 54), foes, cur_e,
                       lambda v: c.update(enemy=v), self.enemy_info, "cheat_enemy")

    def cheats_profile(self, surf, b, m, s):
        def act(fn, msg):
            def go():
                fn()
                m.save()
                self.say(msg)
                self.app.tracker.check()
            return go

        def unlock_all():
            m.unlocked = [ch["id"] for ch in C.CHARACTERS]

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
            for bid in C.BOSSES:
                m.see(f"boss:{bid}")
            for key in ("boss:ali_final", "boss:celestial", "event:operator", "event:scrapmaw"):
                m.see(key)

        def all_ach():
            for aid, *_ in ACHIEVEMENTS:
                m.achievements.setdefault(aid, int(time.time()))

        def reset_ach():
            m.achievements = {}

        def reset_save():
            if self.confirm_reset > 0:
                from .meta import Meta
                new = Meta(m.path + ".fresh")
                new.path = m.path
                new.settings = m.settings
                self.app.meta = new
                self.app.tracker.meta = new
                new.save()
                self.confirm_reset = 0.0
                self.say("Save reset.")
            else:
                self.confirm_reset = 3.0
                self.say("Click again within 3 s to really reset everything")

        T.caps(surf, "UNLOCK", (b.x, b.y), T.MUTED, 12)
        unlocks = [("All characters", act(unlock_all, "All characters unlocked")),
                   ("Max essence upgrades", act(max_mirror, "Essence upgrades maxed")),
                   ("+1000 essence", act(essence, "+1000 essence")),
                   ("Reveal the index", act(reveal, "Index revealed")),
                   ("All trophies", act(all_ach, "All trophies unlocked"))]
        half = (b.width - 12) // 2
        for i, (label, fn) in enumerate(unlocks):
            br = pygame.Rect(b.x + (i % 2) * (half + 12), b.y + 26 + (i // 2) * 58, half, 48)
            self.ui.button(surf, br, label, fn, size=18)
        dy = b.bottom - 92
        pygame.draw.line(surf, (90, 30, 44), (b.x, dy), (b.right, dy))
        T.caps(surf, "DANGER ZONE", (b.x, dy + 14), T.RED, 12)
        armed = self.confirm_reset > 0
        self.ui.button(surf, pygame.Rect(b.x, dy + 40, half, 48), "Reset trophies",
                       act(reset_ach, "Trophies reset"), accent=T.RED, color=T.RED, size=18)
        self.ui.button(surf, pygame.Rect(b.x + half + 12, dy + 40, half, 48),
                       "Click again to reset" if armed else "Reset save", reset_save, accent=T.RED, color=T.RED,
                       selected=armed, size=18)


# =============================================================================== settings
class SettingsScene(MenuScene):
    def __init__(self, app, back):
        super().__init__(app)
        self.back = back
        self.tab = "audio"
        self.binding = False
        self.bind_slot = None  # (action, 0 | 1): the controls tab waits for a key / mouse button
        self.confirm_reset = 0.0
        self.msg, self.msg_t = "", 0.0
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
        if self.bind_slot is not None:  # Settings > Controls: the next key or mouse button is the new binding
            act, slot = self.bind_slot
            ctl = self.app.controls
            if e.type == pygame.KEYDOWN and not getattr(e, "pad", False):
                if e.key in (pygame.K_BACKSPACE, pygame.K_DELETE):
                    ctl.clear(act, slot)
                elif e.key != pygame.K_ESCAPE:
                    ctl.bind(act, pygame.key.name(e.key), slot)
                self.bind_slot = None
                self.app.meta.save()
                return
            if e.type == pygame.MOUSEBUTTONDOWN and e.button in (1, 2, 3, 6, 7) and not getattr(e, "pad", False):
                ctl.bind(act, f"mouse {e.button}", slot)
                self.bind_slot = None
                self.app.meta.save()
                return
            if e.type in (pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION, pygame.MOUSEWHEEL):
                return
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.close()
            return
        super().handle(e)

    def update(self, dt):
        super().update(dt)
        self.confirm_reset -= dt
        self.msg_t -= dt
        v = self.app.voice
        session = getattr(self.back, "session", None)
        if hasattr(self.back, "background_tick"):  # opened from the pause menu: the game carries on paused behind
            self.back.background_tick(dt)      # (the network, voice; it may end the game and leave this screen)
        elif session is not None and session.online:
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

    def reset_progress(self):
        """Settings > Game > RESET PROGRESS: a fresh save that keeps only the settings (and name)."""
        if self.confirm_reset <= 0:
            self.confirm_reset = 3.0
            self.msg, self.msg_t = "Click again within 3 s to really reset all progress", 3.0
            return
        from .meta import Meta
        old = self.app.meta
        new = Meta(old.path + ".fresh")
        new.path = old.path
        new.settings = old.settings
        self.app.meta = new
        self.app.tracker.meta = new
        new.save()
        self.confirm_reset = 0.0
        self.msg, self.msg_t = "Progress reset.", 3.0
        self.app.sound.play("door")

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
        st = self.app.meta.settings
        top_bar(self, surf, "SETTINGS", self.close, "Changes save automatically · ESC to go back")
        for i, (key, label) in enumerate([("audio", "AUDIO"), ("voice", "VOICE CHAT"), ("controls", "CONTROLS"),
                                          ("game", "GAME")]):
            self.ui.button(surf, pygame.Rect(32, 96 + i * 60, 220, 52), label,
                           lambda k=key: (setattr(self, "tab", k), setattr(self, "bind_slot", None)),
                           selected=self.tab == key, size=22)
        r = pygame.Rect(272, 96, W - 272 - 32, H - 96 - 24)
        T.box(surf, r)
        x, w = r.x + 40, r.width // 2 - 80
        if self.tab == "audio":
            T.caps(surf, "AUDIO", (r.x + 32, r.y + 26), T.MUTED, 14)
            for i, (key, label) in enumerate([("master", "Master volume"), ("music", "Music"), ("sfx", "Effects"),
                                              ("voice", "Voice chat volume")]):
                sx = x if i % 2 == 0 else r.centerx + 20
                self.ui.slider(surf, pygame.Rect(sx, r.y + 110 + (i // 2) * 100, w, 24), st[key],
                               lambda v, k=key: self.set(k, round(v, 2)), label)
            self.ui.button(surf, pygame.Rect(x, r.y + 330, 200, 44), "TEST SOUND",
                           lambda: self.app.sound.play("achievement"), size=21)
            tr = self.app.sound
            ready = len(tr.music_ready)
            T.text(surf, T.body(13), f"Music tracks ready: {ready}/{len(TRACKS) + 1}. They are generated on first "
                                     "launch, then cached.", (x + 220, r.y + 352), T.MUTED, "midleft")
        elif self.tab == "voice":
            T.caps(surf, "VOICE CHAT", (r.x + 32, r.y + 26), T.MUTED, 14)
            self.draw_voice(surf, pygame.Rect(r.x, r.y + 40, r.width, r.height - 40), x, w)
        elif self.tab == "controls":
            self.draw_controls(surf, r)
        else:
            T.caps(surf, "GAME", (r.x + 32, r.y + 26), T.MUTED, 14)
            self.ui.toggle(surf, pygame.Rect(x, r.y + 64, w, 40), st["screen_shake"],
                           lambda v: self.set("screen_shake", v), "Screen shake")
            half = (w - 24) // 2
            self.ui.toggle(surf, pygame.Rect(x, r.y + 112, half, 40), st["damage_numbers"],
                           lambda v: self.set("damage_numbers", v), "Damage numbers")
            self.ui.toggle(surf, pygame.Rect(x + w - half, r.y + 112, half, 40), st.get("glow_effects", True),
                           lambda v: self.set("glow_effects", v), "Glow effects")
            self.ui.toggle(surf, pygame.Rect(x, r.y + 160, half, 40), st["fullscreen"],
                           lambda v: self.set("fullscreen", v), "Fullscreen")
            self.ui.toggle(surf, pygame.Rect(x + w - half, r.y + 160, half, 40), st.get("custom_cursor", True),
                           lambda v: self.set("custom_cursor", v), "Crosshair")
            self.ui.toggle(surf, pygame.Rect(x, r.y + 208, w - 150, 40), st.get("hints", True),
                           lambda v: self.set("hints", v), "Tips for new players")
            seen = bool(self.app.meta.hints_seen)
            self.ui.button(surf, pygame.Rect(x + w - 136, r.y + 208, 136, 40), "SHOW AGAIN", self.reset_hints,
                           size=16, enabled=seen)
            self.ui.toggle(surf, pygame.Rect(x, r.y + 256, half, 40), st.get("show_hitboxes", False),
                           lambda v: self.set("show_hitboxes", v), "Hitboxes")
            self.ui.toggle(surf, pygame.Rect(x + w - half, r.y + 256, half, 40), st.get("show_player_hitbox", False),
                           lambda v: self.set("show_player_hitbox", v), "Player hitbox")
            self.ui.cycle(surf, pygame.Rect(x, r.y + 304, w, 40), ["normal", "contrast"], st.get("bullet_style", "normal"),
                          lambda v: self.set("bullet_style", v), "Enemy bullets",
                          {"normal": "Normal", "contrast": "High contrast"})
            self.ui.cycle(surf, pygame.Rect(x, r.y + 352, w, 40), [47474, 47475, 47476, 27015, 7777], st["port"],
                          lambda v: self.set("port", v), "Network port (host & join)")
            from . import i18n
            self.ui.cycle(surf, pygame.Rect(r.centerx + 20, r.y + 70, w, 40), list(i18n.LANGS), st.get("lang", "en"),
                          lambda v: self.set("lang", v), "Language", dict(i18n.LANGS))
            if not i18n.cjk_available():
                T.text(surf, T.body(13), "No Chinese font found on this computer.", (r.centerx + 20, r.y + 118),
                       T.ORANGE)
            self.draw_updates(surf, pygame.Rect(r.centerx + 20, r.y + 160, w, 230))
            # reset progress: two clicks within 3 s
            T.caps(surf, "PROGRESS", (x, r.y + 424), T.MUTED, 13)
            T.text(surf, T.body(14), "Wipes essence, upgrades, unlocked characters, trophies, the index and run "
                                     "stats.", (x, r.y + 448), T.TEXT_2)
            T.text(surf, T.body(14), "Your settings and name stay. This cannot be undone.", (x, r.y + 468), T.TEXT_2)
            armed = self.confirm_reset > 0
            self.ui.button(surf, pygame.Rect(x, r.y + 500, 300, 48),
                           "CLICK AGAIN TO RESET" if armed else "RESET PROGRESS", self.reset_progress,
                           accent=T.RED, color=T.RED, selected=armed, size=22)
        if self.msg_t > 0:
            T.text(surf, T.body(16, True), self.msg, (r.centerx, r.bottom - 22), T.ORANGE, "midbottom")

    def reset_hints(self):
        self.app.meta.hints_seen = []
        self.app.meta.save()
        self.msg, self.msg_t = "Tips will show again in your next run.", 3.0

    def draw_controls(self, surf, r):
        """Settings > Controls: two keys / mouse buttons per action (click one, then press the new key; DELETE
        clears it, ESC keeps it), and what a controller does."""
        from .controls import ACTIONS, LABELS, key_label
        ctl = self.app.controls
        T.caps(surf, "KEYBOARD & MOUSE", (r.x + 32, r.y + 26), T.MUTED, 14)
        T.text(surf, T.body(13), "Click a key, then press the new one (or a mouse button). DELETE clears it, ESC "
                                 "cancels.", (r.right - 32, r.y + 26), T.MUTED, "topright")
        col_w = (r.width - 96) // 2
        rows = (len(ACTIONS) + 1) // 2
        for i, (act, _, _) in enumerate(ACTIONS):
            cx = r.x + 32 + (i // rows) * (col_w + 32)
            y = r.y + 58 + (i % rows) * 40
            clash = bool(ctl.conflicts(act))
            T.text(surf, T.body(15), LABELS[act], (cx, y + 18), T.ORANGE if clash else T.TEXT, "midleft")
            binds = ctl.binds(act)
            for slot in (0, 1):
                bx = cx + col_w - (2 - slot) * 124 + 4
                waiting = self.bind_slot == (act, slot)
                name = binds[slot] if slot < len(binds) else ""
                label = "press a key..." if waiting else (key_label(name) if name else "—")
                self.ui.button(surf, pygame.Rect(bx, y + 2, 118, 32), label,
                               lambda a=act, s=slot: setattr(self, "bind_slot", (a, s)), size=17, selected=waiting,
                               color=T.ORANGE if clash and name and not waiting else None)
        by = r.y + 58 + rows * 40 + 10
        self.ui.button(surf, pygame.Rect(r.x + 32, by, 240, 40), "RESET TO DEFAULTS",
                       lambda: (ctl.reset(), self.app.meta.save()), size=17)
        if any(ctl.conflicts(a) for a, _, _ in ACTIONS):
            T.text(surf, T.body(13), "Orange: that key also does something else.", (r.x + 290, by + 20), T.ORANGE,
                   "midleft")
        # the controller
        cy = by + 58
        pad = self.app.pad
        T.caps(surf, "CONTROLLER", (r.x + 32, cy), T.MUTED, 14)
        T.text(surf, T.body(13), "Connected" if pad.connected else "None found: plug one in any time",
               (r.x + 160, cy + 1), T.GREEN if pad.connected else T.FAINT)
        lines = ["Left stick: move  ·  Right stick: aim (push it all the way to shoot)  ·  RT: shoot  ·  A: dash",
                 "LB: special  ·  X: interact / buy  ·  Y: active item  ·  B: blank  ·  RB: reload  ·  D-pad: switch gun",
                 "BACK: map  ·  START: pause  ·  On menus the left stick moves the cursor and A clicks"]
        for i, ln in enumerate(lines):
            T.text(surf, T.body(14), ln, (r.x + 32, cy + 28 + i * 22), T.TEXT_2)

    def draw_updates(self, surf, r):
        """Settings > Game: the version, CHECK FOR UPDATES and the auto-updater switch."""
        from .updater import UPDATER, open_page, VERSION, EDITION
        st = self.app.meta.settings
        T.caps(surf, "UPDATES", (r.x, r.y), T.MUTED, 13)
        T.text(surf, T.body(14), f"Version {VERSION}" + {"source": " (source)"}.get(EDITION, ""),
               (r.right, r.y), T.FAINT, "topright")
        for i, ln in enumerate(T.wrap(T.body(14), UPDATER.status(), r.width)[:2]):
            T.text(surf, T.body(14), ln, (r.x, r.y + 26 + i * 20), T.TEXT_2)
        b = pygame.Rect(r.x, r.y + 72, 250, 44)
        s = UPDATER.state
        if s == "downloading":
            T.meter(surf, pygame.Rect(b.x, b.centery - 7, b.width, 14), UPDATER.progress, T.GREEN, T.BG, T.LINE_HI, 1)
        elif s == "ready":
            self.ui.button(surf, b, "RESTART TO UPDATE", lambda: UPDATER.install(self.app), size=19, accent=T.GREEN,
                           color=T.GREEN)
        elif s == "available" and UPDATER.can_install():
            self.ui.button(surf, b, f"UPDATE TO {UPDATER.latest}", UPDATER.download, size=19, accent=T.GREEN,
                           color=T.GREEN)
        else:
            self.ui.button(surf, b, "CHECK FOR UPDATES", lambda: UPDATER.check(), size=19,
                           enabled=s != "checking")
        self.ui.button(surf, pygame.Rect(b.right + 10, b.y, r.right - b.right - 10, 44), "OPEN PAGE", open_page,
                       size=17)
        self.ui.toggle(surf, pygame.Rect(r.x, r.y + 134, r.width, 40), st.get("auto_update", True),
                       lambda v: self.set("auto_update", v), "Auto-update (exe)")
        self.ui.toggle(surf, pygame.Rect(r.x, r.y + 182, r.width, 40), st.get("discord", True),
                       lambda v: self.set("discord", v), "Discord status")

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
AI_DESC = {"chaser": "Runs straight at you.",
           "brute": "Slow tank: charges, dropping bullets to both sides, and ends the charge with a ring.",
           "shooter": "Keeps distance, fires aimed (sometimes leading) shots.", "spreader": "Fires 5-bullet fans.",
           "sniper": "Telegraphs a laser line, a fast shot, then a three-shot spread.", "ring": "Wanders and fires bullet rings.",
           "turret": "Stationary; spins out twin bullet spirals.", "charger": "Winds up, then dashes at you.",
           "jumper": "Leaps to where you stand; ring of bullets on landing.",
           "splitter": "Charges; stops to flex out a shockwave ring. Splits in two when killed.",
           "ghost": "Fades in and out, floats through desks; breathes out a ring of mist orbs as it fades in.",
           "teleporter": "Blinks around; arrives with a ring of bullets, then a 3-shot burst.", "healer": "Heals nearby enemies. Kill first!",
           "summoner": "Throws book-bombs that burst into shrapnel; sometimes unpacks two minions.", "bomber": "Kamikaze: shows its blast circle, then explodes into two rings of shrapnel.",
           "poisoner": "Leaves a poison trail and lobs bottles that burst into a puddle and shards.", "mirror": "Mirrors your position across the room.",
           "wanderer": "Wanders and fires a cross of bullets that turns a bit every volley.", "frostshooter": "Shots chill and slow you.",
           "baby": "Locks on (dashed line), then dashes straight at you. Hits hard on touch.",
           "icbm": "Its circle follows you, then it falls and explodes. Stay out of the blast.",
           "mart": "Floats slowly after you, hurts on touch. Two Marts merge into a bigger, faster one.",
           "guardian": "Dashes near you, then fires a volley along a shown path. Its bullets hit hard.",
           "vbaby": "Voidbound. Dashes more often and much farther; its line fades fast. Hits hard on touch.",
           "vbicbm": "Voidbound. Lurks over you, then dives into a pattern of delayed blasts around you.",
           "vbguardian": "Voidbound. Faster, bigger volleys whose bullets burst into beams where they stop."}
from .ballroom_enemies import DESC as _BALLROOM_DESC  # noqa: E402
AI_DESC.update(_BALLROOM_DESC)


class IndexScene(MenuScene):
    """The index: ENEMIES (sub-tabs per floor, bosses, events), UPGRADES (items, actives, god upgrades), FLOORS."""
    EVENTS = [("event:operator", "Operator", "Void/Operator_Idle",
               "Appears at the left of your screen on The Void. Let go of every key for a moment before its "
               "time runs out, or it hurts you badly."),
              ("event:scrapmaw", "Scrapmaw", "Void/Scrapmaw",
               "A horn and an orange beam mark its path; the train blitzes through, then fires a row of "
               "lasers.")]

    def __init__(self, app, back):
        super().__init__(app)
        self.back = back
        self.tab = "enemies"
        self.sub = "all"
        self.sel = None
        self.page = 0

    def handle(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.set_scene(self.back)
            return
        if e.type == pygame.MOUSEWHEEL:
            self.page = max(0, self.page - e.y)
            return
        super().handle(e)

    def set_tab(self, tab):
        self.tab, self.page, self.sel = tab, 0, None
        self.sub = {"enemies": "all", "upgrades": "items", "floors": "0", "quests": "main",
                    "abilities": C.CHARACTERS[0]["id"]}[tab]

    def set_sub(self, sub):
        self.sub, self.page = sub, 0

    # ------------------------------------------------------------------ data
    @staticmethod
    def floor_bosses(fi):
        f = C.FLOORS[fi]
        if f.get("style") == "void":
            return ["celestial"] + (["ali_final"] if fi == len(C.FLOORS) - 1 else [])
        if f.get("style") == "vault":
            return list(C.VAULT_GUARDS) + ["golden"] + (["ali_final"] if fi == len(C.FLOORS) - 1 else [])
        if f.get("style") == "ballroom":
            return list(f["bosses"]) + ["ali_final"]
        return list(f["bosses"])

    def boss_entry(self, b):
        if b == "celestial":
            return ("boss:celestial", "The Celestial", "Celestial/Portrait", "BOSS", None)
        if b == "ali_final":
            return ("boss:ali_final", "Ali Shalileh - Enraged", "Final/Ali Enraged", "BOSS", None)
        d = C.BOSSES[b]
        return (f"boss:{b}", d["name"], d["sprite"], "BOSS", d)

    def enemy_entries(self, sub):
        out, seen = [], set()

        def add(ent):
            if ent[0] not in seen:
                seen.add(ent[0])
                out.append(ent)
        if sub in ("all", "bosses"):
            for b in C.BOSSES:
                add(self.boss_entry(b))
            add(self.boss_entry("celestial"))
            add(self.boss_entry("ali_final"))
        if sub in ("all", "events"):
            for key, name, sprite, desc in self.EVENTS:
                add((key, name, sprite, "EVENT", desc))
        if sub == "all":
            for f in C.FLOORS:
                for eid in f["enemies"]:
                    add((f"enemy:{eid}", C.ENEMIES[eid]["name"], C.ENEMIES[eid]["sprite"], "ENEMY", C.ENEMIES[eid]))
        elif sub.isdigit():
            fi = int(sub)
            for b in self.floor_bosses(fi):
                add(self.boss_entry(b))
            if C.FLOORS[fi].get("style") == "void":
                for key, name, sprite, desc in self.EVENTS:
                    add((key, name, sprite, "EVENT", desc))
            for eid in C.FLOORS[fi]["enemies"]:
                add((f"enemy:{eid}", C.ENEMIES[eid]["name"], C.ENEMIES[eid]["sprite"], "ENEMY", C.ENEMIES[eid]))
        return out

    def upgrade_entries(self, sub):
        if sub == "items":
            return [(f"item:{k}", d["name"], k, d["rarity"].upper(), d) for k, d in C.ITEMS.items()]
        if sub == "actives":
            return [(f"active:{k}", d["name"], k, "ACTIVE", d) for k, d in C.ACTIVES.items()]
        if sub == "synergies":
            return [(f"syn:{d['id']}", d["name"], d["items"][0], "SYNERGY", d) for d in C.SYNERGIES]
        return [(f"boon:{k}", d["name"], d["god"], C.GODS[d["god"]]["name"].upper(), d) for k, d in C.BOONS.items()]

    # ------------------------------------------------------------------ draw
    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        m = self.app.meta
        top_bar(self, surf, "INDEX", lambda: self.app.set_scene(self.back))
        x = W - 32
        for key, label in (("abilities", "ABILITIES"), ("quests", "QUESTS"), ("floors", "FLOORS"),
                           ("upgrades", "UPGRADES"), ("enemies", "ENEMIES")):
            w = 120
            x -= w
            self.ui.button(surf, pygame.Rect(x, 30, w, 38), label, lambda k=key: self.set_tab(k),
                           selected=self.tab == key, size=19)
            x -= 6
        if self.tab == "enemies":
            subs = [("all", "ALL")] + [(str(i), f"F{i + 1} {f['name'].replace('The ', '')}")
                                        for i, f in enumerate(C.FLOORS)] + [("bosses", "BOSSES"), ("events", "EVENTS")]
        elif self.tab == "upgrades":
            subs = [("items", f"ITEMS · {len(C.ITEMS)}"), ("actives", f"ACTIVES · {len(C.ACTIVES)}"),
                    ("synergies", f"SYNERGIES · {len(C.SYNERGIES)}"), ("boons", f"GOD UPGRADES · {len(C.BOONS)}")]
        elif self.tab == "quests":
            from .quests import MAIN, GREATER
            subs = [("main", f"MAIN · {len(MAIN)}"), ("greater", f"GREATER · {len(GREATER)}")]
        elif self.tab == "abilities":  # one sub-tab per character, named after their special
            subs = [(c["id"], AB.OWNER_NAMES.get(c["special"], c["special"].upper())) for c in C.CHARACTERS
                    if any(a["owner"] == c["special"] for a in AB.ABILITIES.values())]
        else:
            subs = []
        sx = 32
        for key, label in subs:
            on = self.sub == key
            r = T.caps(surf, label, (sx, 92), T.GOLD if on else T.MUTED, 12, 0.1)
            if on:
                pygame.draw.line(surf, T.GOLD, (r.x, r.bottom + 3), (r.right, r.bottom + 3), 2)
            self.ui.regions.append((r.inflate(12, 14), lambda k=key: self.set_sub(k)))
            sx = r.right + (22 if len(subs) < 8 else 14)
        top = 122 if subs else 96
        grid = pygame.Rect(32, top, W - 64 - 400 - 20, H - top - 24)
        detail = pygame.Rect(grid.right + 20, top, 400, H - top - 24)
        if self.tab == "floors":
            self.draw_floors(surf, grid, detail)
            return
        if self.tab == "quests":
            self.draw_quests(surf, pygame.Rect(32, top, W - 64, H - top - 24))
            return
        if self.tab == "abilities":
            self.draw_abilities(surf, pygame.Rect(32, top, W - 64, H - top - 24))
            return
        ents = self.enemy_entries(self.sub) if self.tab == "enemies" else self.upgrade_entries(self.sub)
        if self.tab == "enemies":
            found = sum(1 for e in ents if e[0] in m.bestiary)
            T.text(surf, T.body(13), f"Encountered {found} / {len(ents)}", (W - 32, 92), T.MUTED, "topright")
        self.draw_grid(surf, grid, ents)
        self.draw_detail(surf, detail, next((e for e in ents if e[0] == self.sel), None))

    def draw_grid(self, surf, grid, ents):
        a = self.app.assets
        m = self.app.meta
        T.box(surf, grid)
        cols, gap, ch = 6, 10, 112
        cw = (grid.width - 32 - gap * (cols - 1)) // cols
        rows_vis = max(1, (grid.height - 32) // (ch + gap))
        max_page = max(0, (len(ents) + cols - 1) // cols - rows_vis)
        self.page = max(0, min(self.page, max_page))
        mouse = self.ui.mouse()
        for i, (key, name, sprite, tag, d) in enumerate(ents):
            row = i // cols - self.page
            if row < 0 or row >= rows_vis:
                continue
            c = pygame.Rect(grid.x + 16 + (i % cols) * (cw + gap), grid.y + 16 + row * (ch + gap), cw, ch)
            on = self.sel == key
            if self.tab == "enemies":
                seen = key in m.bestiary
                boss = tag == "BOSS"
                event = tag == "EVENT"  # Operator / Scrapmaw: not bosses, not room enemies
                ring = T.PINK if boss else (T.ORANGE if event else T.LINE_HI)
                T.box(surf, c, T.GOLD_DIM if on else T.BG,
                      T.GOLD if on else ((90, 33, 72) if boss else ((92, 56, 26) if event else
                                         (T.LINE_HI if c.collidepoint(mouse) else T.LINE))), 2)
                pygame.draw.circle(surf, T.LINE if seen else (20, 15, 28), (c.centerx, c.y + 40), 28)
                if seen:
                    surf.blit(T.portrait(a, sprite, 52, circle=True), (c.centerx - 26, c.y + 14))
                else:
                    T.text(surf, T.display(18), "?", (c.centerx, c.y + 40), (90, 78, 108), "center")
                pygame.draw.circle(surf, ring, (c.centerx, c.y + 40), 28, 2)
                label = name if seen else "???"
                col = T.TEXT_2 if seen else (90, 78, 108)
            else:
                T.box(surf, c, T.GOLD_DIM if on else T.BG, T.GOLD if on else (T.LINE_HI if c.collidepoint(mouse)
                                                                              else T.LINE), 2)
                if self.sub == "boons":
                    g = C.GODS[sprite]
                    ic = pygame.Rect(c.centerx - 24, c.y + 14, 48, 48)
                    T.box(surf, ic, tuple(v // 5 for v in g["color"]), g["color"], 2)
                    surf.blit(T.portrait(a, g["sprite"], 44), ic.inflate(-4, -4).topleft)
                elif self.sub == "synergies":  # the two items side by side
                    draw_item_icon(surf, a, d["items"][0], (c.centerx - 22, c.y + 40), 38)
                    draw_item_icon(surf, a, d["items"][1], (c.centerx + 22, c.y + 40), 38)
                else:
                    draw_item_icon(surf, a, sprite, (c.centerx, c.y + 40), 46)
                label, col = name, T.TEXT_2
            T.text(surf, T.body(12), T.fit(T.body(12), label, cw - 10), (c.centerx, c.bottom - 22), col, "center")
            self.ui.regions.append((c, lambda k=key: setattr(self, "sel", k)))
        if max_page:
            T.text(surf, T.body(12, True), "scroll for more", (grid.right - 14, grid.bottom - 8), T.MUTED,
                   "bottomright")

    def draw_detail(self, surf, dr, ent):
        a = self.app.assets
        m = self.app.meta
        if ent is None:
            T.box(surf, dr)
            T.text(surf, T.body(16), "Pick something to read about it.", dr.center, T.MUTED, "center")
            return
        key, name, sprite, tag, d = ent
        enemy_tab = self.tab == "enemies"
        seen = (key in m.bestiary) if enemy_tab else True
        accent = T.PINK if tag == "BOSS" else (T.ORANGE if tag == "EVENT" else T.GOLD)
        T.box(surf, dr, T.SURF, accent, 2)
        por = pygame.Rect(dr.x + 22, dr.y + 22, 96, 96)
        T.box(surf, por, T.SURF_HI, accent, 2)
        if not seen:
            T.text(surf, T.display(30), "?", por.center, (90, 78, 108), "center")
        elif enemy_tab:
            surf.blit(T.portrait(a, sprite, 92), por.inflate(-4, -4).topleft)
        elif self.sub == "boons":
            surf.blit(T.portrait(a, C.GODS[sprite]["sprite"], 92), por.inflate(-4, -4).topleft)
        elif self.sub == "synergies":
            draw_item_icon(surf, a, d["items"][0], (por.centerx - 20, por.centery - 14), 44)
            draw_item_icon(surf, a, d["items"][1], (por.centerx + 20, por.centery + 14), 44)
        else:
            draw_item_icon(surf, a, sprite, por.center, 80)
        T.caps(surf, tag, (por.right + 16, por.y + 8), accent, 12)
        T.text(surf, T.display(22), T.fit(T.display(22), name if seen else "???", dr.right - por.right - 38),
               (por.right + 16, por.y + 30), T.TEXT)
        y = por.bottom + 22
        lines, stats, chips, chip_title = [], [], [], ""
        if enemy_tab:
            kills = m.bestiary.get(key, {}).get("kills", 0)
            floors = [f"F{i + 1}" for i, f in enumerate(C.FLOORS) if key.split(":")[1] in f["enemies"]
                      or key.split(":")[1] in self.floor_bosses(i)]
            where = ", ".join(floors) if floors else ("The Void" if tag == "EVENT" else "-")
            if not seen:
                lines = ["Not encountered yet.", "Meet it in a run to fill in this page."]
                stats = [("FOUND ON", where)]
            elif tag == "EVENT":
                lines = T.wrap(T.body(14), d, dr.width - 44)
                stats = [("FOUND ON", where), ("KILLABLE", "no")]
            elif key == "boss:celestial":
                vf = next(i for i, f in enumerate(C.FLOORS) if f.get("style") == "void") + 1
                stats = [("PHASES", "4"), ("RESIST", f"{base_resist(key)}%"), ("FOUND ON", f"F{vf}-3"),
                         ("KILLED", str(kills))]
                chip_title, chips = "ATTACKS", ["FALL.", "CRUMBLE.", "FUTILE.", "BITTER.", "CEASE.", "IN VAIN.",
                                                "DEATH IN BLOOM."]
            elif key == "boss:ali_final":
                stats = [("PHASES", "5"), ("RESIST", f"{base_resist(key)}%"),
                         ("FOUND ON", f"after F{len(C.FLOORS)}-3"), ("KILLED", str(kills))]
                lines = ["The owner of ALLES. The final boss, after the last floor.", "Everything has a price."]
            elif key.startswith("boss:"):
                bf = next((i for i, f in enumerate(C.FLOORS) if key[5:] in f.get("bosses", ())), 0)
                stats = [("HP", str(d["hp"])), ("RESIST", f"{base_resist(key, floor_idx=bf, final=d.get('final'))}%"),
                         ("APPROACH", d.get("move", "?")), ("FOUND ON", where)]
                chip_title, chips = "ATTACKS", [x.replace("_", " ") for x in d["attacks"]]
                lines = [f"Killed: {kills}"]
            else:
                stats = [("HP", str(int(d["hp"] * 1.5))), ("SPEED", str(d["speed"])),
                         ("RESIST", f"{base_resist(key, d['hp'])}%+"), ("FOUND ON", where)]
                lines = T.wrap(T.body(14), AI_DESC.get(d["ai"], d["ai"]), dr.width - 44) + [f"Killed: {kills}"] + \
                    T.wrap(T.body(13), f"Resistance grows {RES_PER_FLOOR}% per floor, +{RES_ELITE}% on elites.",
                           dr.width - 44)
        elif self.sub == "boons":
            g = C.GODS[d["god"]]
            stats = [("GOD", g["name"]), ("SLOT", d["slot"]), ("BASE", f"{d['v']:g}")]
            lines = T.wrap(T.body(15), d["desc"].format(v=f"{d['v']:g}"), dr.width - 44) + \
                ["", "Rarity multiplies the value: Rare x1.5, Epic x2, Heroic x2.6."]
        elif self.sub == "synergies":
            names = [C.ITEMS[i]["name"] for i in d["items"]]
            lines = T.wrap(T.body(15), d["desc"], dr.width - 44) + [""] + \
                T.wrap(T.body(14), f"Hold both {names[0]} and {names[1]}.", dr.width - 44)
        else:
            stats = [("RARITY", d["rarity"]), ("COOLDOWN", f"{d['cd']:g} s")] if self.sub == "actives" else \
                [("RARITY", d["rarity"])]
            lines = T.wrap(T.body(15), d["desc"], dr.width - 44)
        cw3 = (dr.width - 44 - 8 * (len(stats) - 1)) // max(1, len(stats))
        for i, (k, v) in enumerate(stats):
            b = pygame.Rect(dr.x + 22 + i * (cw3 + 8), y, cw3, 56)
            pygame.draw.rect(surf, T.BG, b)
            T.text(surf, T.body(11), k, (b.x + 10, b.y + 7), T.MUTED)
            T.text(surf, T.display(17), T.fit(T.display(17), str(v), cw3 - 16), (b.x + 10, b.y + 25), T.TEXT)
        y += 76 if stats else 0
        for ln in lines:
            T.text(surf, T.body(14), ln, (dr.x + 22, y), T.TEXT_2)
            y += 20
        if chips:
            y += 8
            T.caps(surf, chip_title, (dr.x + 22, y), T.MUTED, 12)
            y += 24
            x = dr.x + 22
            for c in chips:
                w = T.body(13).size(c)[0] + 20
                if x + w > dr.right - 22:
                    x, y = dr.x + 22, y + 34
                chip = pygame.Rect(x, y, w, 28)
                T.box(surf, chip, T.BG, T.LINE_HI, 1)
                T.text(surf, T.body(13), c, chip.center, T.TEXT, "center")
                x += w + 6

    def draw_quests(self, surf, area):
        """Every quest of the chosen kind: name, objective, fail condition, handicap (Greater) and reward."""
        from .quests import MAIN, GREATER
        from .ui import quest_reward_line, QUEST_RED
        great = self.sub == "greater"
        defs = GREATER if great else MAIN
        T.box(surf, area)
        col = T.ORANGE if great else T.GOLD
        rh = (area.height - 32 - 10 * (len(defs) - 1)) // len(defs)
        rh = min(rh, 92)
        for i, (qid, d) in enumerate(defs.items()):
            r = pygame.Rect(area.x + 16, area.y + 16 + i * (rh + 10), area.width - 32, rh)
            T.box(surf, r, T.BG, T.LINE, 2)
            pygame.draw.rect(surf, col, (r.x + 2, r.y + 2, 6, r.height - 4))
            lw = 300
            T.text(surf, T.display(22), T.fit(T.display(22), d["name"], lw - 20), (r.x + 24, r.y + 12), T.TEXT)
            T.caps(surf, "GREATER QUEST" if great else "MAIN QUEST", (r.x + 24, r.y + 44), col, 11, 0.12)
            mx = r.x + 24 + lw
            mw = r.right - mx - 410
            ly = r.y + 10
            T.caps(surf, "OBJECTIVE", (mx, ly), T.MUTED, 11, 0.12)
            ly += 16
            base = d["desc"].format(d["target"])
            for ln in T.wrap_n(T.body(14), base, mw, 2):
                T.text(surf, T.body(14), ln, (mx, ly), T.TEXT)
                ly += 18
            if d["fail"]:
                for ln in T.wrap_n(T.body(13), d["fail"], mw, 1):
                    T.text(surf, T.body(13), ln, (mx, ly + 2), T.TEXT_2)
            rx = r.right - 396
            ry = r.y + 10
            if d.get("handicap"):
                T.caps(surf, "HANDICAP", (rx, ry), QUEST_RED, 11, 0.12)
                ry += 16
                for ln in T.wrap_n(T.body(13, True), d["handicap"], 380, 2):
                    T.text(surf, T.body(13, True), ln, (rx, ry), QUEST_RED)
                    ry += 17
            rl = T.wrap_n(T.body(13), quest_reward_line("greater" if great else "main"), 380, 2)
            for j, ln in enumerate(rl):
                T.text(surf, T.body(13), ln, (rx, r.bottom - 12 - 16 * (len(rl) - j)), T.GOLD)

    def draw_abilities(self, surf, area):
        """Every ability card of the chosen character, grouped by what it upgrades (their special, and for David and
        Maikel the Heal Gun / blade), with what it does at Lv 1, 2 and 3."""
        ch = next((c for c in C.CHARACTERS if c["id"] == self.sub), C.CHARACTERS[0])
        T.box(surf, area)
        groups = [(AB.OWNER_NAMES.get(ch["special"], ch["special"].upper()), ch["special"])]
        held = set(ch.get("weapons") or [ch.get("weapon")])
        groups += [(AB.OWNER_NAMES[w], w) for w in ("healgun", "blade") if w in held]
        nw, rh = 190, 46
        cw = (area.width - 32 - nw) // 3
        y = area.y + 14
        for title, owner in groups:
            T.caps(surf, title, (area.x + 16, y), T.MUTED, 11, 0.12)
            for i in range(3):
                T.caps(surf, f"LV {i + 1}", (area.x + 16 + nw + i * cw, y), T.MUTED, 11, 0.12)
            y += 20
            for aid, c in AB.ABILITIES.items():
                if c["owner"] != owner:
                    continue
                r = pygame.Rect(area.x + 16, y, area.width - 32, rh)
                T.box(surf, r, T.BG, T.LINE, 2)
                pygame.draw.rect(surf, AB.COLOR, (r.x + 2, r.y + 2, 5, r.height - 4))
                T.text(surf, T.display(16), T.fit(T.display(16), c["name"], nw - 24), (r.x + 18, r.centery),
                       T.TEXT, "midleft")
                if c["coop"]:
                    T.caps(surf, "CO-OP", (r.x + 18, r.bottom - 8), AB.COLOR, 9, 0.1, "bottomleft")
                for i in range(3):
                    lines = T.wrap_n(T.body(12), AB.text(aid, i + 1), cw - 14, 2)
                    ty = r.centery - 7 * len(lines)
                    for ln in lines:
                        T.text(surf, T.body(12), ln, (r.x + nw + i * cw, ty), T.TEXT_2)
                        ty += 14
                y += rh + 4
            y += 10

    def draw_floors(self, surf, grid, dr):
        a = self.app.assets
        T.box(surf, grid)
        rh = (grid.height - 32 - 4 * 10) // 5
        mouse = self.ui.mouse()
        for i, f in enumerate(C.FLOORS):
            r = pygame.Rect(grid.x + 16, grid.y + 16 + i * (rh + 10), grid.width - 32, rh)
            on = self.sub == str(i)
            fill = tuple(min(255, c) for c in f.get("floor", (30, 24, 40)))
            T.box(surf, r, T.GOLD_DIM if on else T.BG, T.GOLD if on else (T.LINE_HI if r.collidepoint(mouse)
                                                                          else T.LINE), 2)
            pygame.draw.rect(surf, fill, (r.x + 2, r.y + 2, 10, r.height - 4))
            T.text(surf, T.display(20), f"F{i + 1}  {f['name']}", (r.x + 26, r.y + 12), T.TEXT)
            bosses = [self.boss_entry(b)[1] for b in self.floor_bosses(i)]
            T.text(surf, T.body(13), T.fit(T.body(13), "Bosses: " + ", ".join(bosses), r.width - 300),
                   (r.x + 26, r.y + 42), T.MUTED)
            x = r.right - 16
            for eid in list(f["enemies"])[:7]:
                x -= 34
                surf.blit(T.portrait(a, C.ENEMIES[eid]["sprite"], 30, circle=True), (x, r.centery - 15))
            self.ui.regions.append((r, lambda k=str(i): self.set_sub(k)))
        fi = int(self.sub) if self.sub.isdigit() else 0
        f = C.FLOORS[fi]
        T.box(surf, dr, T.SURF, T.GOLD, 2)
        T.caps(surf, f"FLOOR {fi + 1}", (dr.x + 22, dr.y + 22), T.GOLD, 12)
        T.text(surf, T.display(28), f["name"], (dr.x + 22, dr.y + 42), T.TEXT)
        stats = [("BOSS ROOMS", "4"), ("ENEMY TYPES", str(len(f["enemies"]))),
                 ("BOSSES", str(len(self.floor_bosses(fi))))]
        cw3 = (dr.width - 44 - 16) // 3
        for i, (k, v) in enumerate(stats):
            b = pygame.Rect(dr.x + 22 + i * (cw3 + 8), dr.y + 92, cw3, 56)
            pygame.draw.rect(surf, T.BG, b)
            T.text(surf, T.body(11), k, (b.x + 10, b.y + 7), T.MUTED)
            T.text(surf, T.display(18), v, (b.x + 10, b.y + 25), T.TEXT)
        notes = {
            "void": ["Its boss rooms: 3 pylon survival rooms and The Celestial.",
                     "Enemies from NULLSCAPE: heavy hitters with clear warnings.",
                     "Operator and Scrapmaw show up during fights. Voidbound variants are rare."],
            "vault": ["Its boss rooms: 3 Vault guards and Golden Arnoud."],
            "ballroom": ["The last and hardest floor: enemies hit harder, have more HP and are more often elite.",
                         "With 3 Boss Keys its exit opens onto the final encounter with Ali Shalileh.",
                         "Bach plays. It is Ali's favourite."],
        }.get(f.get("style"), ["4 boss rooms; 3 Boss Keys open the exit."])
        if fi == len(C.FLOORS) - 1 and f.get("style") != "ballroom":
            notes = notes + ["After its exit: Ali Shalileh, the final boss."]
        y = dr.y + 168
        for n in notes:
            for ln in T.wrap(T.body(14), n, dr.width - 44):
                T.text(surf, T.body(14), ln, (dr.x + 22, y), T.TEXT_2)
                y += 20
            y += 6
        T.caps(surf, "ENEMIES", (dr.x + 22, y + 6), T.MUTED, 12)
        y += 30
        x = dr.x + 22
        for eid in f["enemies"]:
            if x + 40 > dr.right - 22:
                x, y = dr.x + 22, y + 44
            surf.blit(T.portrait(a, C.ENEMIES[eid]["sprite"], 36, circle=True), (x, y))
            x += 42
        self.ui.button(surf, pygame.Rect(dr.x + 22, dr.bottom - 64, dr.width - 44, 44), "SEE THIS FLOOR'S ENEMIES",
                       lambda k=str(fi): (self.set_tab("enemies"), self.set_sub(k)), size=19)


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
            self.scroll = max(0, self.scroll - e.y)
        super().handle(e)

    def draw(self, surf):
        self.bg.draw(surf)
        self.ui.begin()
        a = self.app.assets
        m = self.app.meta
        got = len([x for x in ACHIEVEMENTS if x[0] in m.achievements])
        r = top_bar(self, surf, "TROPHIES", lambda: self.app.set_scene(self.back))
        T.text(surf, T.body(13), f"{got} / {len(ACHIEVEMENTS)} unlocked", (r.right + 18, 32), T.TEXT_2)
        T.meter(surf, (r.right + 18, 54, 240, 8), got / max(1, len(ACHIEVEMENTS)), T.GOLD, T.LINE, T.LINE, 0)
        filt = getattr(self, "filt", "all")
        x = W - 32
        for key, label in (("locked", "LOCKED"), ("got", "UNLOCKED"), ("all", "ALL")):
            w = {"all": 70, "got": 120, "locked": 100}[key]
            x -= w
            self.ui.button(surf, pygame.Rect(x, 30, w, 38), label, lambda k=key: setattr(self, "filt", k),
                           selected=filt == key, size=18)
            x -= 6
        shown = [t for t in ACHIEVEMENTS if filt == "all" or (filt == "got") == (t[0] in m.achievements)]
        area = pygame.Rect(32, 96, W - 64, H - 96 - 24)
        cols, gap, ch = 3, 10, 76
        cw = (area.width - gap * (cols - 1)) // cols
        rows_vis = area.height // (ch + gap)
        max_scroll = max(0, (len(shown) + cols - 1) // cols - rows_vis)
        self.scroll = max(0, min(self.scroll, max_scroll))
        for i, (aid, name, desc, icon, cond, prog) in enumerate(shown):
            row = i // cols - self.scroll
            if row < 0 or row >= rows_vis:
                continue
            c = pygame.Rect(area.x + (i % cols) * (cw + gap), area.y + row * (ch + gap), cw, ch)
            have = aid in m.achievements
            T.box(surf, c, T.SURF if have else (18, 14, 25), T.LINE_HI if have else T.LINE, 2)
            ic = pygame.Rect(c.x + 14, c.y + 14, 48, 48)
            T.box(surf, ic, T.GOLD_DIM if have else T.BG, T.GOLD if have else T.LINE_HI, 2)
            img = T.portrait(a, icon, 44)
            if not have:
                img = img.copy()
                img.fill((45, 40, 55, 255), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(img, ic.inflate(-4, -4).topleft)
            T.text(surf, T.display(16), T.fit(T.display(16), name, cw - 180), (ic.right + 14, c.y + 14),
                   T.TEXT if have else T.FAINT)
            T.text(surf, T.body(13), T.fit(T.body(13), desc, cw - 100), (ic.right + 14, c.y + 40),
                   T.TEXT_2 if have else T.FAINT)
            if have:
                when = time.strftime("%d %b %Y", time.localtime(m.achievements[aid]))
                T.text(surf, T.body(11, True), when, (c.right - 14, c.y + 14), T.MUTED, "topright")
            elif prog:
                try:
                    cur, goal = prog(m)
                    cur = min(cur, goal)
                    T.meter(surf, (c.right - 100, c.y + 20, 86, 6), cur / max(1, goal), T.GOLD, T.LINE, T.LINE, 0)
                    T.text(surf, T.body(11), f"{cur}/{goal}", (c.right - 14, c.y + 30), T.MUTED, "topright")
                except (KeyError, TypeError):
                    pass
            else:
                T.text(surf, T.body(11, True), "LOCKED", (c.right - 14, c.y + 14), (90, 78, 108), "topright")
        if max_scroll:
            T.text(surf, T.body(12, True), "scroll for more", (area.right, H - 6), T.MUTED, "bottomright")
