"""In-run scenes: GameScene (solo / host), ClientGameScene (joined players) and ResultScene."""
import math
import random
import pygame
from .settings import W, H, TEXT, TEXT_DIM, GOLD, ROOM
from .util import draw_text, V
from .ui import draw_hud, draw_boon_choice, draw_pause, draw_big_map, draw_team, draw_mic, panel
from .netsync import common_snapshot, me_snapshot, floor_msg, ClientWorld
from . import content as C

SNAP_RATE = 1 / 20


class Scene:
    music = "menu"

    def __init__(self, app):
        self.app = app

    def handle(self, e):
        pass

    def update(self, dt):
        pass

    def draw(self, surf):
        pass


KEYMAP = {pygame.K_SPACE: "dash", pygame.K_LSHIFT: "dash", pygame.K_e: "interact", pygame.K_q: "active",
          pygame.K_f: "blank", pygame.K_r: "reload", pygame.K_1: "w1", pygame.K_2: "w2", pygame.K_3: "w3",
          pygame.K_4: "w4"}


def track_for(world):
    f = getattr(world, "final", None) or getattr(world, "final_view", None)
    if f is not None and type(f).__name__ == "CelestialEngine":
        if f.mode in ("cocoon", "awaken"):
            return "celestial_intro"
        return "silence" if f.mode in ("beaten", "done") else "celestial"
    if f is not None:
        return "final" if f.enraged > 0 else "silence"
    if any(getattr(e, "boss", False) and not e.dead for e in world.enemies):
        return "boss"
    return world.floor_def.get("music", "floor0")


class PlayScene(Scene):
    """Shared input / chat / overlays for host and client game scenes."""

    def __init__(self, app, session):
        super().__init__(app)
        self.session = session
        self.pressed = set()
        self.paused = False
        self.show_map = False
        self.boon_rects = []
        self.pause_buttons = {}
        self.autopilot = None
        self.boon_pick = None

    @property
    def world(self):
        raise NotImplementedError

    def handle(self, e):
        s = self.session
        w = self.world
        me = w.player
        r = s.chat.handle(e)
        if r is not None:
            if isinstance(r, str):
                if s.online:
                    s.say(r)
                else:
                    s.chat.add(me.name if me else "You", r)
            return
        if e.type == pygame.KEYDOWN:
            if me is not None and me.boon_choice:
                if e.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    self.boon_pick = e.key - pygame.K_1
                return
            if e.key == pygame.K_ESCAPE:
                self.paused = not self.paused
                return
            if e.key == pygame.K_TAB:
                self.show_map = True
            if e.key in KEYMAP:
                self.pressed.add(KEYMAP[e.key])
        elif e.type == pygame.KEYUP and e.key == pygame.K_TAB:
            self.show_map = False
        elif e.type == pygame.MOUSEBUTTONDOWN:
            if me is not None and me.boon_choice and e.button == 1:
                for i, r in enumerate(self.boon_rects):
                    if r.collidepoint(e.pos):
                        self.boon_pick = i
                return
            if self.paused and e.button == 1:
                if self.pause_buttons.get("resume") and self.pause_buttons["resume"].collidepoint(e.pos):
                    self.paused = False
                elif self.pause_buttons.get("abandon") and self.pause_buttons["abandon"].collidepoint(e.pos):
                    self.paused = False
                    self.leave()
                return
            if e.button == 3:
                self.pressed.add("special")
            if e.button == 1 and getattr(self.world, "final_wants_strike", lambda: False)():
                self.pressed.add("strike")
        elif e.type == pygame.MOUSEWHEEL:
            self.pressed.add("next" if e.y < 0 else "prev")

    def build_input(self):
        if self.session.chat.typing or self.paused and self.session.online:
            mv = V()
            keys = None
        else:
            keys = pygame.key.get_pressed()
            mv = V((keys[pygame.K_d] or keys[pygame.K_RIGHT]) - (keys[pygame.K_a] or keys[pygame.K_LEFT]),
                   (keys[pygame.K_s] or keys[pygame.K_DOWN]) - (keys[pygame.K_w] or keys[pygame.K_UP]))
        focus = bool(keys and (keys[pygame.K_LSHIFT] or keys[pygame.K_x]))
        fire = pygame.mouse.get_pressed()[0] and not self.session.chat.typing and not self.paused
        if keys and (keys[pygame.K_SPACE] or keys[pygame.K_z]) and "dash" in self.pressed:
            self.pressed.add("strike")
        inp = dict(move=mv, aim=V(pygame.mouse.get_pos()), fire=fire, pressed=set(self.pressed), focus=focus)
        if self.autopilot:
            inp = self.autopilot(self.world, inp)
        return inp

    def draw_overlays(self, surf):
        w = self.world
        s = self.session
        me = w.player
        speaking = s.voice.speaking_set([p.pid for p in w.players]) if s.online else set()
        draw_team(surf, w, speaking, s.pings())
        if s.online:
            draw_mic(surf, self.app.assets, s.voice)
        s.chat.draw(surf, self.app.assets, pygame.Rect(ROOM.left + 6, ROOM.bottom - 330, 440, 230))
        mouse = pygame.mouse.get_pos()
        if me is not None and me.boon_choice:
            self.boon_rects = draw_boon_choice(surf, w, mouse)
        elif self.paused:
            self.pause_buttons = draw_pause(surf, w, mouse)
            if s.online:
                draw_text(surf, self.app.assets.font(24), "The game keeps running while this menu is open",
                          (W // 2, 96), (255, 200, 140), "midtop")
        elif self.show_map:
            draw_big_map(surf, w)
        elif not s.chat.typing:
            x, y = mouse
            pygame.draw.circle(surf, (255, 255, 255), (x, y), 10, 2)
            pygame.draw.circle(surf, (255, 80, 80), (x, y), 2)

    def leave(self):
        pass


# ============================================================================= host / solo
class GameScene(PlayScene):
    def __init__(self, app, run, session=None, autopilot=None):
        from .session import Session
        super().__init__(app, session or Session.solo(app))
        self.run = run
        self.autopilot = autopilot
        self.snap_t = 0.0
        self.floor_key = None
        self.fx_events = []
        self.snd_events = []
        s = self.session
        s.in_game = True
        if s.mode == "host":
            s.host.accepting = False
            run.fx.record = self.fx_events
            app.sound.record = self.snd_events
        app.tracker.enabled = not run.options.get("cheats")

    @property
    def world(self):
        return self.run

    def update(self, dt):
        run = self.run
        s = self.session
        for kind, pid, m in s.poll():
            if kind == "leave" and run.player_by_id(pid):
                run.remove_player(pid)
            elif kind == "msg" and m.get("t") == "leave_game":
                run.remove_player(pid)
            elif kind == "msg" and m.get("t") == "need_floor" and s.mode == "host":
                s.host.send(pid, floor_msg(run))
        s.voice_tick(dt)
        me = run.player
        if self.boon_pick is not None and me and me.boon_choice:
            run.choose_boon(me, self.boon_pick)
        self.boon_pick = None
        if self.autopilot and me and me.boon_choice:
            run.choose_boon(me, 0)
        inputs = {}
        for p in run.players:
            if p.pid == run.local_pid:
                continue
            inp = s.take_input(p.pid)
            if inp:
                if "boon" in inp:
                    s.inputs[p.pid].pop("boon", None)
                    if p.boon_choice:
                        run.choose_boon(p, inp["boon"])
                inputs[p.pid] = inp
        if self.paused and not s.online:
            self.pressed = set()
            return
        inputs[run.local_pid] = self.build_input()
        run.update(dt, inputs)
        self.pressed = set()
        self.app.sound.music(track_for(run))
        if s.mode == "host":
            self.broadcast(dt)
        if run.over:
            self.finish()

    def broadcast(self, dt):
        run = self.run
        host = self.session.host
        key = (run.floor_idx, run.loop, id(run.rooms))
        if key != self.floor_key:
            self.floor_key = key
            host.broadcast(floor_msg(run))
        self.snap_t -= dt
        if self.snap_t > 0 and not run.over:
            return
        self.snap_t = SNAP_RATE
        events = self.fx_events[:] + [list(e) for e in self.snd_events] + run.net_events
        self.fx_events.clear()
        self.snd_events.clear()
        run.net_events = []
        common = common_snapshot(run, events)
        for pid in list(host.clients):
            p = run.player_by_id(pid)
            if p is None:
                continue
            snap = dict(common)
            snap["me"] = me_snapshot(p)
            host.send(pid, snap)

    def finish(self):
        run = self.run
        s = self.session
        results = [dict(pid=p.pid, name=p.name, char=p.char["id"], kills=p.kills, essence=p.essence,
                        items=sum(p.items.values())) for p in run.players]
        if s.mode == "host":
            s.host.broadcast({"t": "end", "over": run.over, "results": results, "stats": run.stats,
                              "time": run.time, "floor": run.floor_idx, "loop": run.loop, "sub": run.sub,
                              "difficulty": run.difficulty, "players": len(run.players)})
        self.app.sound.record = None
        run.fx.record = None
        self.app.set_scene(ResultScene(self.app, self.session, run=run))

    def leave(self):
        if self.session.online:
            # host leaving ends the game for everyone
            self.run.over = "dead"
            self.finish()
        else:
            self.run.over = "dead"

    def draw(self, surf):
        run = self.run
        speaking = self.session.voice.speaking_set([p.pid for p in run.players]) if self.session.online else ()
        run.draw_world(surf, speaking)
        draw_hud(surf, run)
        self.draw_overlays(surf)


# ============================================================================= client
class ClientGameScene(PlayScene):
    def __init__(self, app, session, world=None):
        super().__init__(app, session)
        self.cw = world or ClientWorld(app, session.local_pid)
        self.send_t = 0.0
        self.stuck_pressed = set()
        session.in_game = True

    @property
    def world(self):
        return self.cw

    def update(self, dt):
        s = self.session
        cw = self.cw
        for kind, pid, m in s.poll():
            if kind == "closed":
                self.disconnected()
                return
            t = m.get("t")
            if t == "floor":
                cw.apply_floor(m)
            elif t == "snap":
                cw.apply_snap(m)
                self.replay_events(m.get("ev", []))
            elif t == "end":
                self.app.set_scene(ResultScene(self.app, s, end_msg=m, world=cw))
                return
            elif t == "tolobby":
                from .lobby import LobbyScene
                self.app.set_scene(LobbyScene(self.app, s))
                return
        s.voice_tick(dt)
        if getattr(cw, "need_floor", False):
            self.floor_ask = getattr(self, "floor_ask", 0.0) - dt
            if self.floor_ask <= 0:
                self.floor_ask = 1.0
                s.client.send({"t": "need_floor"})
        if not cw.got_snapshot or cw.player is None:
            self.pressed = set()
            return
        inp = self.build_input()
        self.stuck_pressed |= set(inp["pressed"])
        self.send_t -= dt
        if self.send_t <= 0 or self.stuck_pressed:
            self.send_t = 1 / 30
            msg = {"t": "input", "mv": [round(inp["move"].x, 2), round(inp["move"].y, 2)],
                   "aim": [int(inp["aim"].x), int(inp["aim"].y)], "fire": bool(inp["fire"]),
                   "pr": sorted(self.stuck_pressed), "fo": bool(inp.get("focus"))}
            if self.boon_pick is not None:
                msg["boon"] = self.boon_pick
                self.boon_pick = None
            if "strike" in self.stuck_pressed and cw.final_view is not None:
                msg["sx"] = cw.final_view.local_cursor()
            s.client.send(msg)
            self.stuck_pressed = set()
        if self.autopilot and cw.player and cw.player.boon_choice:
            s.client.send({"t": "input", "mv": [0, 0], "aim": [640, 360], "fire": False, "pr": [], "boon": 0})
        cw.update(dt, inp)
        self.pressed = set()
        self.app.sound.music(track_for(cw))

    def replay_events(self, events):
        tracker = self.app.tracker
        for ev in events:
            if not ev:
                continue
            k = ev[0]
            if k == "snd":
                self.app.sound.play(ev[1], 0.03, ev[2])
            elif k == "ev":
                _, kind, pid, data = ev
                if pid is None or pid == self.session.local_pid:
                    tracker.event(kind, **data)
            else:
                self.cw.fx.replay(ev)

    def disconnected(self):
        from .lobby import MainMenu
        cw = self.cw
        me = cw.player
        if me is not None and me.essence:
            self.app.meta.bank(me.essence, False, cw.floor_idx + 1, me.kills)
        err = self.session.error or "Disconnected from host"
        self.session.close()
        self.app.set_scene(MainMenu(self.app, message=err))

    def leave(self):
        self.session.client.send({"t": "leave_game"})
        self.disconnected()

    def draw(self, surf):
        cw = self.cw
        if not cw.got_snapshot or cw.player is None:
            surf.fill((10, 8, 16))
            draw_text(surf, self.app.assets.font(40, True), "Waiting for the host...", (W // 2, H // 2), TEXT,
                      "center")
            return
        speaking = self.session.voice.speaking_set([p.pid for p in cw.players])
        cw.draw_world(surf, speaking)
        draw_hud(surf, cw)
        self.draw_overlays(surf)


# ============================================================================= results
class ResultScene(Scene):
    music = "menu"

    def __init__(self, app, session, run=None, end_msg=None, world=None):
        super().__init__(app)
        from .lobby import Backdrop
        self.session = session
        self.run = run
        self.world = world
        s = session
        if run is not None:
            self.victory = run.over == "victory"
            me = run.player
            self.results = [dict(pid=p.pid, name=p.name, char=p.char["id"], kills=p.kills, essence=p.essence,
                                 items=sum(p.items.values())) for p in run.players]
            self.stats, self.time, self.floor, self.loop = run.stats, run.time, run.floor_idx, run.loop
            self.sub = run.sub
            self.difficulty, self.n_players = run.difficulty, len(run.players)
            my_ess = me.essence if me else 0
            my_kills = me.kills if me else 0
            for p in run.players:
                p.essence = 0
        else:
            m = end_msg
            self.victory = m.get("over") == "victory"
            self.results = m.get("results", [])
            self.stats, self.time, self.floor, self.loop = m.get("stats", {}), m.get("time", 0), m.get("floor", 0), \
                m.get("loop", 0)
            self.difficulty, self.n_players = m.get("difficulty", 1), m.get("players", 1)
            self.sub = m.get("sub", 0)
            mine = next((r for r in self.results if r["pid"] == s.local_pid), {})
            my_ess, my_kills = mine.get("essence", 0), mine.get("kills", 0)
        self.gained = app.meta.bank(my_ess, self.victory, self.floor + 1 + self.loop * len(C.FLOORS), my_kills)
        app.tracker.event("run_end", victory=self.victory, difficulty=self.difficulty, players=self.n_players)
        self.bg = Backdrop(app.assets, 20)
        self.buttons = {}
        app.sound.play("achievement" if self.victory else "boss")
        s.in_game = False

    def handle(self, e):
        s = self.session
        r = s.chat.handle(e)
        if r is not None:
            if isinstance(r, str) and s.online:
                s.say(r)
            return
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            if self.buttons.get("lobby") and self.buttons["lobby"].collidepoint(e.pos):
                self.to_lobby()
            elif self.buttons.get("loop") and self.buttons["loop"].collidepoint(e.pos):
                self.loop_run()
        elif e.type == pygame.KEYDOWN and e.key == pygame.K_l and self.victory and s.mode != "client":
            self.loop_run()

    def to_lobby(self):
        from .lobby import LobbyScene, MainMenu
        s = self.session
        if s.mode == "client":
            s.close()
            self.app.set_scene(MainMenu(self.app))
            return
        if s.mode == "host":
            s.host.accepting = True
            for p in s.players.values():
                p["ready"] = p["pid"] == 0
            s.host.broadcast({"t": "tolobby"})
            s.host.broadcast(s.lobby_state())
        self.app.set_scene(LobbyScene(self.app, s))

    def loop_run(self):
        if not self.victory or self.run is None:
            return
        s = self.session
        self.app.meta.runs -= 1
        self.run.continue_loop()
        if s.mode == "host":
            s.host.broadcast({"t": "resume"})
        self.app.set_scene(GameScene(self.app, self.run, s))

    def update(self, dt):
        self.bg.update(dt)
        s = self.session
        for kind, pid, m in s.poll():
            if kind == "closed":
                from .lobby import MainMenu
                err = s.error
                s.close()
                self.app.set_scene(MainMenu(self.app, message=err))
                return
            t = m.get("t") if m else None
            if s.mode == "client" and t == "resume":
                self.app.set_scene(ClientGameScene(self.app, s, self.world))
                return
            if s.mode == "client" and t == "tolobby":
                from .lobby import LobbyScene
                self.app.set_scene(LobbyScene(self.app, s))
                return
            if s.mode == "client" and t in ("floor", "snap") and self.world is not None:
                if t == "floor":
                    self.world.apply_floor(m)
        s.voice_tick(dt)

    def draw(self, surf):
        self.bg.draw(surf)
        a = self.app.assets
        mouse = pygame.mouse.get_pos()
        title = "VICTORY!" if self.victory else ("GAME OVER" if self.n_players > 1 else "YOU DIED")
        col = (255, 215, 90) if self.victory else (230, 60, 70)
        draw_text(surf, a.font(104, True), title, (W // 2, 26), col, "midtop")
        mins, secs = divmod(int(self.time), 60)
        lines = [("Reached", f"{C.FLOORS[min(self.floor, len(C.FLOORS) - 1)]['name']} (F{self.floor + 1}-{self.sub + 1})"
                  + (f" loop {self.loop}" if self.loop else "")), ("Time", f"{mins:02d}:{secs:02d}"),
                 ("Team kills", str(self.stats.get("kills", 0))), ("Bosses slain", str(self.stats.get("bosses", 0))),
                 ("Revives", str(self.stats.get("revives", 0))),
                 ("Essence banked", f"+{self.gained}")]
        r = pygame.Rect(40, 140, 520, 330)
        panel(surf, r)
        for i, (k, v) in enumerate(lines):
            draw_text(surf, a.font(30), k, (r.x + 24, r.y + 20 + i * 48), TEXT_DIM)
            draw_text(surf, a.font(30, True), v, (r.right - 24, r.y + 20 + i * 48),
                      (210, 150, 255) if k.startswith("Essence") else TEXT, "topright")
        # team
        tr = pygame.Rect(590, 140, 650, 330)
        panel(surf, tr)
        draw_text(surf, a.font(28, True), "TEAM", (tr.x + 16, tr.y + 10), TEXT)
        for i, res in enumerate(self.results[:8]):
            y = tr.y + 48 + i * 34
            ch = next((c for c in C.CHARACTERS if c["id"] == res.get("char")), C.CHARACTERS[0])
            tok = a.token(ch["sprite"], 30)
            surf.blit(tok, tok.get_rect(center=(tr.x + 30, y + 12)))
            draw_text(surf, a.font(24, True), res.get("name", "?"), (tr.x + 54, y), self.session.color(res["pid"]))
            draw_text(surf, a.font(22), f"{res.get('kills', 0)} kills   {res.get('items', 0)} items", (tr.x + 300, y + 2),
                      TEXT_DIM)
        self.session.chat.draw(surf, a, pygame.Rect(40, 490, 520, 210), fade=False)
        self.buttons = {}
        from .widgets import UI
        s = self.session
        if s.mode == "client":
            label = "Leave to menu"
            draw_text(surf, a.font(26), "Waiting for the host to continue...", (900, 500), TEXT_DIM, "midtop")
        else:
            label = "Back to lobby"
        hb = pygame.Rect(590, 560, 320, 64)
        self.buttons["lobby"] = hb
        _btn(surf, a, hb, label, mouse)
        if self.victory and s.mode != "client" and self.run is not None:
            lb = pygame.Rect(930, 560, 310, 64)
            self.buttons["loop"] = lb
            _btn(surf, a, lb, "LOOP - keep going [L]", mouse, (255, 120, 120))


def _btn(surf, a, rect, label, mouse, accent=(255, 220, 120)):
    hover = rect.collidepoint(mouse)
    panel(surf, rect, 240, accent if hover else (90, 80, 130))
    draw_text(surf, a.font(28, True), label, rect.center, TEXT, "center")
