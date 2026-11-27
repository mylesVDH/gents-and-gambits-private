"""Title, hub (character select + meta upgrades), gameplay and results scenes."""
import math
import random
import pygame
from .settings import W, H, TITLE, TEXT, TEXT_DIM, GOLD, UI_EDGE, BOON_RARITY
from .util import draw_text, wrap_text, V
from .run import Run
from .ui import draw_hud, draw_boon_choice, draw_pause, draw_big_map, panel
from . import content as C

ALL_SPRITES = ([c["sprite"] for c in C.CHARACTERS] + [e["sprite"] for e in C.ENEMIES.values()
                                                       if not e["sprite"].startswith("_")]
               + [b["sprite"] for b in C.BOSSES.values()])


def button(surf, assets, rect, label, mouse, enabled=True, accent=(255, 220, 120), size=30):
    hover = rect.collidepoint(mouse) and enabled
    panel(surf, rect, 240, accent if hover else UI_EDGE)
    draw_text(surf, assets.font(size, True), label, rect.center, TEXT if enabled else TEXT_DIM, "center")
    return hover


class Scene:
    def __init__(self, app):
        self.app = app

    def handle(self, e):
        pass

    def update(self, dt):
        pass

    def draw(self, surf):
        pass


class Backdrop:
    """Drifting faces behind the menus."""

    def __init__(self, assets, n=26):
        self.assets = assets
        self.items = []
        for _ in range(n):
            self.items.append([random.choice(ALL_SPRITES), V(random.uniform(0, W), random.uniform(0, H)),
                               V(random.uniform(-25, 25), random.uniform(-15, 15)), random.randint(50, 120)])

    def update(self, dt):
        for it in self.items:
            it[1] += it[2] * dt
            it[1].x %= W + 200
            it[1].y %= H + 200

    def draw(self, surf):
        surf.fill((16, 12, 24))
        for key, pos, _, size in self.items:
            img = self.assets.get(key, size, variant="dark")
            surf.blit(img, (pos.x - 100, pos.y - 100))
            img2 = self.assets.get(key, size)
            img2.set_alpha(45)
            surf.blit(img2, (pos.x - 100, pos.y - 100))
            img2.set_alpha(255)


class TitleScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.bg = Backdrop(app.assets, 34)
        self.t = 0.0

    def handle(self, e):
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_SPACE):
            self.app.set_scene(HubScene(self.app))
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self.app.set_scene(HubScene(self.app))

    def update(self, dt):
        self.t += dt
        self.bg.update(dt)

    def draw(self, surf):
        self.bg.draw(surf)
        a = self.app.assets
        s = 1 + 0.03 * math.sin(self.t * 2)
        img = a.font(int(118 * s), True).render(TITLE, True, (255, 215, 90))
        sh = a.font(int(118 * s), True).render(TITLE, True, (60, 20, 0))
        r = img.get_rect(center=(W // 2, 230))
        surf.blit(sh, r.move(5, 6))
        surf.blit(img, r)
        draw_text(surf, a.font(32), "a roguelite of guns, gods and very familiar faces", (W // 2, 310), TEXT, "center")
        boss = a.get("Random shit/Golden Arnoud", 220)
        surf.blit(boss, boss.get_rect(midbottom=(W // 2, H - 40)))
        if int(self.t * 2) % 2 == 0:
            draw_text(surf, a.font(38, True), "PRESS ENTER", (W // 2, 420), (255, 255, 255), "center")
        m = self.app.meta
        draw_text(surf, a.font(24), f"Runs {m.runs}   Wins {m.wins}   Best floor {m.best_floor}   Essence {m.essence}",
                  (W // 2, 470), TEXT_DIM, "center")


class HubScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.bg = Backdrop(app.assets, 18)
        m = app.meta
        ids = [c["id"] for c in C.CHARACTERS]
        self.sel = ids.index(m.last_char) if m.last_char in ids else 0
        self.msg = ""
        self.msg_t = 0.0
        self.rects = {}

    def say(self, msg):
        self.msg, self.msg_t = msg, 2.0

    def start(self):
        ch = C.CHARACTERS[self.sel]
        m = self.app.meta
        if ch["id"] not in m.unlocked:
            if not m.unlock(ch["id"]):
                self.say(f"Need {ch['cost']} essence to unlock {ch['name']}")
                return
        m.last_char = ch["id"]
        m.save()
        self.app.set_scene(GameScene(self.app, Run(self.app, ch, m.difficulty)))

    def handle(self, e):
        m = self.app.meta
        if e.type == pygame.KEYDOWN:
            if e.key in (pygame.K_RIGHT, pygame.K_d):
                self.sel = (self.sel + 1) % len(C.CHARACTERS)
            elif e.key in (pygame.K_LEFT, pygame.K_a):
                self.sel = (self.sel - 1) % len(C.CHARACTERS)
            elif e.key in (pygame.K_DOWN, pygame.K_s):
                self.sel = (self.sel + 3) % len(C.CHARACTERS)
            elif e.key in (pygame.K_UP, pygame.K_w):
                self.sel = (self.sel - 3) % len(C.CHARACTERS)
            elif e.key == pygame.K_RETURN:
                self.start()
            elif e.key == pygame.K_ESCAPE:
                self.app.set_scene(TitleScene(self.app))
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for key, r in self.rects.items():
                if not r.collidepoint(e.pos):
                    continue
                kind, val = key
                if kind == "char":
                    if self.sel == val and C.CHARACTERS[val]["id"] not in m.unlocked:
                        ch = C.CHARACTERS[val]
                        if m.unlock(ch["id"]):
                            self.say(f"Unlocked {ch['name']}!")
                            self.app.sound.play("item")
                        else:
                            self.say(f"Need {ch['cost']} essence")
                    self.sel = val
                    self.app.sound.play("select")
                elif kind == "up":
                    if m.buy_upgrade(val):
                        self.app.sound.play("item")
                    else:
                        self.say("Not enough essence (or maxed)")
                elif kind == "diff":
                    m.difficulty = val
                    m.save()
                    self.app.sound.play("select")
                elif kind == "start":
                    self.start()

    def update(self, dt):
        self.bg.update(dt)
        self.msg_t -= dt

    def draw(self, surf):
        self.bg.draw(surf)
        a = self.app.assets
        m = self.app.meta
        mouse = pygame.mouse.get_pos()
        self.rects = {}
        draw_text(surf, a.font(54, True), "THE STAFF ROOM", (30, 18), (255, 215, 90))
        ess = a.token("DPack1/David van Essence", 40)
        surf.blit(ess, (W - 230, 20))
        draw_text(surf, a.font(40, True), f"{m.essence}", (W - 180, 24), (210, 150, 255))
        draw_text(surf, a.font(20), "essence", (W - 180, 56), TEXT_DIM)
        # characters
        for i, ch in enumerate(C.CHARACTERS):
            r = pygame.Rect(30 + (i % 3) * 205, 80 + (i // 3) * 152, 195, 142)
            self.rects[("char", i)] = r
            locked = ch["id"] not in m.unlocked
            sel = i == self.sel
            panel(surf, r, 230, (255, 220, 120) if sel else UI_EDGE)
            if sel:
                pygame.draw.rect(surf, (255, 220, 120), r, 4, border_radius=10)
            img = a.token(ch["sprite"], 100)
            if locked:
                img = a.get(ch["sprite"], img.get_height(), variant="dark")
            surf.blit(img, img.get_rect(midtop=(r.centerx, r.y + 6)))
            draw_text(surf, a.font(21, True), ch["name"], (r.centerx, r.bottom - 26), TEXT, "midtop")
            if locked:
                draw_text(surf, a.font(28, True), f"{ch['cost']} E", (r.centerx, r.y + 50), (210, 150, 255), "center")
        ch = C.CHARACTERS[self.sel]
        dr = pygame.Rect(30, 542, 605, 160)
        panel(surf, dr)
        draw_text(surf, a.font(34, True), f"{ch['name']} - {ch['title']}", (dr.x + 14, dr.y + 10), (255, 215, 90))
        for j, line in enumerate(wrap_text(a.font(24), ch["desc"], dr.width - 28)):
            draw_text(surf, a.font(24), line, (dr.x + 14, dr.y + 48 + j * 24), TEXT)
        w = C.WEAPONS[ch["weapon"]]
        stats = ", ".join(f"{k} +{v:g}" if not isinstance(v, float) or v >= 1 else f"{k} +{int(v * 100)}%"
                          for k, v in ch["stats"].items())
        draw_text(surf, a.font(24), f"Gun: {w['name']}    Bonus: {stats}", (dr.x + 14, dr.bottom - 34), TEXT_DIM)
        # mirror
        mr = pygame.Rect(665, 80, 585, 450)
        panel(surf, mr)
        draw_text(surf, a.font(32, True), "MIRROR OF ALLES", (mr.x + 14, mr.y + 10), (210, 150, 255))
        for i, up in enumerate(C.META_UPGRADES):
            y = mr.y + 52 + i * 49
            rank = m.upgrades.get(up["id"], 0)
            draw_text(surf, a.font(26, True), up["name"], (mr.x + 14, y + 4), TEXT)
            draw_text(surf, a.font(22), up["desc"], (mr.x + 14, y + 26), TEXT_DIM)
            for k in range(len(up["costs"])):
                col = (210, 150, 255) if k < rank else (60, 50, 80)
                pygame.draw.rect(surf, col, (mr.x + 250 + k * 22, y + 14, 16, 16), border_radius=3)
            cost = m.upgrade_cost(up["id"])
            br = pygame.Rect(mr.right - 130, y + 4, 116, 38)
            if cost is None:
                draw_text(surf, a.font(24, True), "MAX", br.center, GOLD, "center")
            else:
                self.rects[("up", up["id"])] = br
                button(surf, a, br, f"{cost} E", mouse, m.essence >= cost, size=26)
        # difficulty
        draw_text(surf, a.font(26, True), "Difficulty", (665, 545), TEXT)
        for i, d in enumerate(C.DIFFICULTIES):
            r = pygame.Rect(665 + i * 196, 575, 186, 46)
            self.rects[("diff", i)] = r
            accent = (255, 220, 120)
            button(surf, a, r, d["name"], mouse, True, accent, 28)
            if m.difficulty == i:
                pygame.draw.rect(surf, (120, 255, 140), r, 4, border_radius=10)
        draw_text(surf, a.font(22), C.DIFFICULTIES[m.difficulty]["desc"], (665, 628), TEXT_DIM)
        sr = pygame.Rect(W - 330, H - 72, 300, 58)
        self.rects[("start", 0)] = sr
        locked = ch["id"] not in m.unlocked
        button(surf, a, sr, "START RUN  [ENTER]" if not locked else f"UNLOCK ({ch['cost']} E)", mouse, True,
               (120, 255, 140), 30)
        if self.msg_t > 0:
            draw_text(surf, a.font(30, True), self.msg, (W // 2 + 40, 34), (255, 160, 140), "midtop")


class GameScene(Scene):
    def __init__(self, app, run, autopilot=None):
        super().__init__(app)
        self.run = run
        self.pressed = set()
        self.paused = False
        self.show_map = False
        self.boon_rects = []
        self.pause_buttons = {}
        self.autopilot = autopilot

    KEYMAP = {pygame.K_SPACE: "dash", pygame.K_LSHIFT: "dash", pygame.K_e: "interact", pygame.K_q: "active",
              pygame.K_f: "blank", pygame.K_r: "reload", pygame.K_1: "w1", pygame.K_2: "w2", pygame.K_3: "w3",
              pygame.K_4: "w4"}

    def handle(self, e):
        run = self.run
        if e.type == pygame.KEYDOWN:
            if run.boon_choice:
                if e.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    i = e.key - pygame.K_1
                    if i < len(run.boon_choice["offers"]):
                        run.apply_boon(*run.boon_choice["offers"][i])
                return
            if e.key == pygame.K_ESCAPE:
                self.paused = not self.paused
                return
            if e.key == pygame.K_TAB:
                self.show_map = True
            if e.key in self.KEYMAP:
                self.pressed.add(self.KEYMAP[e.key])
        elif e.type == pygame.KEYUP and e.key == pygame.K_TAB:
            self.show_map = False
        elif e.type == pygame.MOUSEBUTTONDOWN:
            if run.boon_choice and e.button == 1:
                for i, r in enumerate(self.boon_rects):
                    if r.collidepoint(e.pos):
                        run.apply_boon(*run.boon_choice["offers"][i])
                return
            if self.paused and e.button == 1:
                if self.pause_buttons.get("resume") and self.pause_buttons["resume"].collidepoint(e.pos):
                    self.paused = False
                elif self.pause_buttons.get("abandon") and self.pause_buttons["abandon"].collidepoint(e.pos):
                    self.paused = False
                    run.over = "dead"
                return
            if e.button == 3:
                self.pressed.add("special")
        elif e.type == pygame.MOUSEWHEEL:
            self.pressed.add("next" if e.y < 0 else "prev")

    def build_input(self):
        keys = pygame.key.get_pressed()
        mv = V((keys[pygame.K_d] or keys[pygame.K_RIGHT]) - (keys[pygame.K_a] or keys[pygame.K_LEFT]),
               (keys[pygame.K_s] or keys[pygame.K_DOWN]) - (keys[pygame.K_w] or keys[pygame.K_UP]))
        inp = dict(move=mv, aim=V(pygame.mouse.get_pos()), fire=pygame.mouse.get_pressed()[0],
                   pressed=self.pressed)
        if self.autopilot:
            inp = self.autopilot(self.run, inp)
        return inp

    def update(self, dt):
        run = self.run
        if self.autopilot and run.boon_choice:
            run.apply_boon(*run.boon_choice["offers"][0])
        if self.paused or run.boon_choice:
            self.pressed = set()
            return
        run.update(dt, self.build_input())
        self.pressed = set()
        if run.over:
            self.app.set_scene(ResultScene(self.app, run))

    def draw(self, surf):
        run = self.run
        run.draw_world(surf)
        draw_hud(surf, run)
        mouse = pygame.mouse.get_pos()
        if run.boon_choice:
            self.boon_rects = draw_boon_choice(surf, run, mouse)
        elif self.paused:
            self.pause_buttons = draw_pause(surf, run, mouse)
        elif self.show_map:
            draw_big_map(surf, run)
        else:
            # crosshair
            x, y = mouse
            pygame.draw.circle(surf, (255, 255, 255), (x, y), 10, 2)
            pygame.draw.circle(surf, (255, 80, 80), (x, y), 2)


class ResultScene(Scene):
    def __init__(self, app, run):
        super().__init__(app)
        self.run = run
        self.victory = run.over == "victory"
        self.gained = app.meta.bank_run(run, self.victory)
        run.player.essence = 0
        self.bg = Backdrop(app.assets, 20)
        self.buttons = {}
        app.sound.play("item" if self.victory else "boss")

    def handle(self, e):
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_ESCAPE):
            self.app.set_scene(HubScene(self.app))
        elif e.type == pygame.KEYDOWN and e.key == pygame.K_l and self.victory:
            self.loop()
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            if self.buttons.get("hub") and self.buttons["hub"].collidepoint(e.pos):
                self.app.set_scene(HubScene(self.app))
            elif self.buttons.get("loop") and self.buttons["loop"].collidepoint(e.pos):
                self.loop()

    def loop(self):
        self.app.meta.runs -= 1  # the run continues; it gets counted when it really ends
        self.run.continue_loop()
        self.app.set_scene(GameScene(self.app, self.run))

    def update(self, dt):
        self.bg.update(dt)

    def draw(self, surf):
        self.bg.draw(surf)
        a = self.app.assets
        run = self.run
        mouse = pygame.mouse.get_pos()
        title = "VICTORY!" if self.victory else "YOU DIED"
        col = (255, 215, 90) if self.victory else (230, 60, 70)
        draw_text(surf, a.font(110, True), title, (W // 2, 50), col, "midtop")
        por = a.token(run.player.sprite, 220)
        if not self.victory:
            por = a.get(run.player.sprite, por.get_height(), variant="tint", tint=(120, 120, 140))
        surf.blit(por, por.get_rect(center=(250, 360)))
        r = pygame.Rect(440, 170, 780, 390)
        panel(surf, r)
        mins, secs = divmod(int(run.time), 60)
        lines = [("Character", run.player.char["name"]), ("Reached", f"{run.floor_def['name']} (F{run.floor_idx + 1})"
                                                                     + (f" loop {run.loop}" if run.loop else "")),
                 ("Time", f"{mins:02d}:{secs:02d}"), ("Kills", str(run.stats["kills"])),
                 ("Elites slain", str(run.stats["elites"])), ("Bosses slain", str(run.stats["bosses"])),
                 ("Damage dealt", f"{int(run.stats['damage'])}"), ("Items", str(sum(run.player.items.values()))),
                 ("Essence banked", f"+{self.gained}")]
        for i, (k, v) in enumerate(lines):
            draw_text(surf, a.font(30), k, (r.x + 24, r.y + 20 + i * 40), TEXT_DIM)
            draw_text(surf, a.font(30, True), v, (r.right - 24, r.y + 20 + i * 40),
                      (210, 150, 255) if k.startswith("Essence") else TEXT, "topright")
        self.buttons = {}
        hb = pygame.Rect(440, 590, 370, 64)
        self.buttons["hub"] = hb
        button(surf, a, hb, "Back to Staff Room [ENTER]", mouse, size=28)
        if self.victory:
            lb = pygame.Rect(850, 590, 370, 64)
            self.buttons["loop"] = lb
            button(surf, a, lb, "Keep going - LOOP [L]", mouse, accent=(255, 120, 120), size=28)
