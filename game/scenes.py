"""In-run scenes: GameScene (solo / host), ClientGameScene (joined players) and ResultScene."""
import math
import random
import pygame
from .settings import W, H, TEXT, TEXT_DIM, GOLD, ROOM, RARITY_COL, VIEW_INNER
from .util import draw_text, V
from .i18n import verbatim
from .ui import draw_hud, draw_offscreen, draw_boon_choice, draw_pause, draw_map_screen, draw_team, draw_mic, panel
from .netsync import common_snapshot, client_snapshot, me_snapshot, floor_msg, ClientWorld
from . import content as C
from .audio import TRACKS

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


# actions a key / mouse button triggers once per press (the bindings live in game/controls.py)
PRESS_ACTIONS = {"dash", "interact", "active", "blank", "reload", "special", "w1", "w2", "w3", "w4"}


def track_for(world):
    f = getattr(world, "final", None) or getattr(world, "final_view", None)
    if f is not None and type(f).__name__ == "CelestialEngine":
        if f.mode in ("cocoon", "awaken"):
            return "celestial_intro"
        return "silence" if f.mode in ("beaten", "done") else "celestial"
    if f is not None:
        return "final" if f.enraged > 0 else "silence"
    boss = next((e for e in world.enemies if getattr(e, "boss", False) and not e.dead), None)
    if boss is not None:  # its own theme (co-op clients know a boss by its sprite)
        bid = getattr(boss, "bid", None) or _boss_by_sprite().get(getattr(boss, "sprite", None))
        bid = next((b for b, d in C.BOSSES.items() if d.get("partner") == bid), bid)  # a duo: its leader's theme
        return "boss_" + bid if "boss_" + str(bid) in TRACKS else "boss"
    base = world.floor_def.get("music", "floor0")
    keys = min(2, getattr(world, "boss_keys", 0))  # the floor's 2nd / 3rd song once the team holds 1 / 2 Boss Keys
    want = base + ("", "_b", "_c")[keys]
    return want if want in TRACKS else base


_SPRITE_BOSS = {}


def _boss_by_sprite():
    """sprite -> boss id for every regular boss (and its phase-2 look)."""
    if not _SPRITE_BOSS:
        for bid, bd in C.BOSSES.items():
            for d in (bd, bd.get("phase2") or {}):
                if d.get("sprite"):
                    _SPRITE_BOSS.setdefault(d["sprite"], bid)
    return _SPRITE_BOSS


class PlayScene(Scene):
    """Shared input / chat / overlays for host and client game scenes."""

    def __init__(self, app, session):
        super().__init__(app)
        self.session = session
        self.pressed = set()
        self.paused = False
        self.show_map = False
        self.boon_ui = {}
        self.boon_sel = None
        self.pause_buttons = {}
        self.map_buttons = {}
        self.map_scroll = 0
        self.autopilot = None
        self.boon_pick = None
        from .hints import Hints
        self.hints = Hints(app)  # first-time tips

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
                n = len(me.boon_choice["offers"])
                if me.boon_choice.get("kind") == "quests" and e.key == pygame.K_ESCAPE:
                    self.boon_pick = -1  # leave the board (does not pause)
                elif e.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4) and e.key - pygame.K_1 < n:
                    self.boon_pick = e.key - pygame.K_1
                elif e.key in (pygame.K_LEFT, pygame.K_a):
                    self.boon_sel = ((self.boon_sel if self.boon_sel is not None else 0) - 1) % n
                elif e.key in (pygame.K_RIGHT, pygame.K_d):
                    self.boon_sel = ((self.boon_sel if self.boon_sel is not None else -1) + 1) % n
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and self.boon_sel is not None and self.boon_sel < n:
                    self.boon_pick = self.boon_sel
                return
            if e.key == pygame.K_ESCAPE:
                if self.show_map:
                    self.show_map = False
                    return
                self.paused = not self.paused
                return
            acts = self.app.controls.actions_for_key(e.key)
            if "map" in acts and not self.paused:
                self.show_map = not self.show_map
                return
            if "stats" in acts:
                self.show_map = True
            for act in acts:
                if act in PRESS_ACTIONS:
                    self.pressed.add(act)
            if "dash" in acts and "focus" not in acts:
                self.pressed.add("strike")  # the final fight's strike (not on SHIFT, which is also focus there)
        elif e.type == pygame.KEYUP and "stats" in self.app.controls.actions_for_key(e.key):
            self.show_map = False
        elif e.type == pygame.MOUSEBUTTONDOWN:
            if me is not None and me.boon_choice and e.button == 1:
                ui = self.boon_ui
                for i, r in enumerate(ui.get("cards", [])):
                    if r.inflate(0, 16).collidepoint(e.pos):
                        if self.boon_sel == i:
                            self.boon_pick = i  # second click on the same card accepts it
                        self.boon_sel = i
                if ui.get("accept") and ui["accept"].collidepoint(e.pos) and ui.get("active") is not None:
                    self.boon_pick = ui["active"]
                if ui.get("leave") and ui["leave"].collidepoint(e.pos):
                    self.boon_pick = -1  # the quest board's LEAVE button
                return
            if self.show_map and e.button == 1 and not self.paused:
                if self.map_buttons.get("close") and self.map_buttons["close"].collidepoint(e.pos):
                    self.show_map = False
                return
            if self.paused and e.button == 1:
                if self.pause_buttons.get("resume") and self.pause_buttons["resume"].collidepoint(e.pos):
                    self.paused = False
                elif self.pause_buttons.get("abandon") and self.pause_buttons["abandon"].collidepoint(e.pos):
                    self.paused = False
                    self.leave()
                return
            if e.button in (1, 3) and w.spectating() is not None:  # down in co-op: clicks pick whom to watch
                w.spec_i = getattr(w, "spec_i", 0) + (1 if e.button == 1 else -1)
                return
            acts = self.app.controls.actions_for_mouse(e.button)
            for act in acts:
                if act in PRESS_ACTIONS:
                    self.pressed.add(act)
            if "fire" in acts and getattr(self.world, "final_wants_strike", lambda: False)():
                self.pressed.add("strike")
        elif e.type == pygame.MOUSEWHEEL:
            if self.show_map:
                mx = self.map_buttons.get("max_scroll", 0)
                self.map_scroll = max(0, min(mx, self.map_scroll - e.y * 40))
                return
            if getattr(e, "pad", False):
                return
            if hasattr(self.world, "wheel_zoom") and getattr(self.world, "level", None) is not None:
                self.world.wheel_zoom(e.y)  # the wheel zooms the map (guns: 1-4 or the pad's bumpers)
            else:
                self.pressed.add("next" if e.y < 0 else "prev")

    def ui_open(self):
        me = self.world.player
        return bool(me is not None and me.boon_choice) or self.paused or self.show_map or self.session.chat.typing

    def pad_events(self, pad, dt):
        """A controller: on a menu / the upgrade choice it is the mouse (A on the upgrade choice takes the
        highlighted card); in play START pauses and BACK opens the map (the sticks are read in build_input)."""
        me = self.world.player
        if self.session.chat.typing:
            return []
        if me is not None and me.boon_choice:
            ev = pad.menu_events(dt, (W, H))
            if pad.pressed("a") and self.boon_sel is not None and self.boon_sel < len(me.boon_choice["offers"]):
                self.boon_pick = self.boon_sel
                ev = [e for e in ev if e.type != pygame.MOUSEBUTTONDOWN]
            return ev
        if self.paused or self.show_map:
            ev = pad.menu_events(dt, (W, H))
            if pad.pressed("back") and self.show_map:
                self.show_map = False
            return ev
        if pad.pressed("start"):
            return [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0, pad=True)]
        if pad.pressed("back"):
            self.show_map = True
        return []

    def build_input(self):
        ctl = self.app.controls
        pad = self.app.pad
        if self.session.chat.typing or self.paused and self.session.online:
            mv = V()
            keys = mouse = None
        else:
            keys = pygame.key.get_pressed()
            mouse = pygame.mouse.get_pressed()
            mv = V(ctl.held("right", keys, mouse) - ctl.held("left", keys, mouse),
                   ctl.held("down", keys, mouse) - ctl.held("up", keys, mouse))
        focus = bool(keys and ctl.held("focus", keys, mouse))
        fire = bool(mouse and ctl.held("fire", keys, mouse)) and not self.paused and not self.show_map
        # the mouse is on the screen; aim at the world point under it (through the zoom)
        aim = self.world.screen_to_world(pygame.mouse.get_pos())
        self.pad_aim = None
        if pad.active and keys is not None and not self.ui_open():  # twin-stick
            (px, py), pfire, pfocus, ppressed = pad.game_input()
            if px or py:
                mv = V(px, py)
            fire = fire or pfire
            focus = focus or pfocus
            self.pressed |= ppressed
            me = self.world.player
            if me is not None:
                aim = V(me.pos) + V(pad.aim) * 260
                self.pad_aim = self.world.world_to_screen(aim)
        inp = dict(move=mv, aim=aim, fire=fire, pressed=set(self.pressed), focus=focus)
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
        s.chat.draw(surf, self.app.assets, pygame.Rect(VIEW_INNER.left + 6, 300, 440, 230))
        mouse = pygame.mouse.get_pos()
        # the system cursor is hidden in play (the crosshair stands in for it) but shown over menus / the map /
        # upgrade choice / chat, where no crosshair is drawn
        ui_open = bool(me is not None and me.boon_choice) or self.paused or self.show_map or s.chat.typing
        custom = self.app.meta.settings.get("custom_cursor", True)  # off: the system cursor all the time, no crosshair
        # solo pause freezes the game: its sounds and its music pause with it
        self.app.sound.set_paused(self.paused and not s.online)
        if pygame.mouse.get_visible() != (ui_open or not custom):
            pygame.mouse.set_visible(ui_open or not custom)
        if me is None or not me.boon_choice:
            self.boon_sel = None
            self._pick_key = None
        else:  # a different picker (or a refreshed board) never inherits the last one's selected card
            bc = me.boon_choice
            key = (bc.get("kind"), bc.get("god"), bc.get("opened"), len(bc["offers"]))
            if key != getattr(self, "_pick_key", None):
                self._pick_key = key
                self.boon_sel = None
        if me is not None and me.boon_choice:
            self.boon_ui = draw_boon_choice(surf, w, mouse, self.boon_sel)
        elif self.paused:
            self.pause_buttons = draw_pause(surf, w, mouse)
            if s.online:
                draw_text(surf, self.app.assets.font(24), "The game keeps running while this menu is open",
                          (W // 2, 96), (255, 200, 140), "midtop")
        elif self.show_map:
            self.map_buttons = draw_map_screen(surf, w, mouse, self.map_scroll)
        if not self.paused and not self.show_map:
            self.hints.draw(surf)
        watch = w.spectating() if hasattr(w, "spectating") else None
        if watch is not None and not self.paused and not self.show_map:
            with verbatim():
                draw_text(surf, self.app.assets.font(26, True), f"SPECTATING {watch.name}", (W // 2, 92),
                          getattr(watch, "color", TEXT), "midtop")
            draw_text(surf, self.app.assets.font(18), "You are down - a teammate can revive you. "
                                                      "Left / right click: next / previous teammate",
                      (W // 2, 124), TEXT_DIM, "midtop")
        pa = getattr(self, "pad_aim", None)  # a controller aims with the right stick: the crosshair is there
        pad = pa is not None and self.app.pad.active
        if not ui_open and (custom or pad):  # (a controller keeps it even with the setting off: no mouse to show)
            x, y = (int(pa.x), int(pa.y)) if pad else mouse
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
        self.hints.update(dt, run, frozen=self.paused or self.show_map)
        me = run.player
        if self.boon_pick is not None and me and me.boon_choice:
            run.choose_boon(me, self.boon_pick)
        self.boon_pick = None
        if self.autopilot and me and me.boon_choice:
            if hasattr(self.autopilot, "pick"):  # the test bot decides (tools/autoplay.py Bot.pick)
                pick = self.autopilot.pick(run, me.boon_choice)
            else:
                ok = run.quests.takeable()
                pick = next((i for i, o in enumerate(me.boon_choice["offers"]) if o in ok), -1) \
                    if me.boon_choice.get("kind") == "quests" else 0
            run.choose_boon(me, pick)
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
        key = (run.floor_idx, run.loop, id(run.level))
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
            snap = client_snapshot(run, common, run.watched(p, getattr(p, "spec_i", 0)))  # (who they spectate)
            snap["me"] = me_snapshot(p)
            host.send(pid, snap)

    def finish(self):
        run = self.run
        s = self.session
        results = [dict(pid=p.pid, name=p.name, char=p.char["id"], kills=p.kills, essence=p.essence,
                        items=sum(p.items.values()), by=run.log.killer(p.pid)) for p in run.players]
        run.log.write(self.app.meta.path)  # this run -> runlog.jsonl
        if s.mode == "host":
            s.host.broadcast({"t": "end", "over": run.over, "results": results, "stats": run.stats,
                              "top": run.log.top_damage(3), "mode": run.mode,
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
        draw_offscreen(surf, run)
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
        self.hints.update(dt, cw, frozen=self.paused or self.show_map)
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
                   "pr": sorted(self.stuck_pressed), "fo": bool(inp.get("focus")), "sp": getattr(cw, "spec_i", 0)}
            if self.boon_pick is not None:
                msg["boon"] = self.boon_pick
                self.boon_pick = None
            if "strike" in self.stuck_pressed and cw.final_view is not None:
                msg["sx"] = cw.final_view.local_cursor()
            s.client.send(msg)
            self.stuck_pressed = set()
        if self.autopilot and cw.player and cw.player.boon_choice:
            pick = self.autopilot.pick(cw, cw.player.boon_choice) if hasattr(self.autopilot, "pick") else 0
            s.client.send({"t": "input", "mv": [0, 0], "aim": [640, 360], "fire": False, "pr": [], "boon": pick})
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
            elif k == "stop":
                self.app.sound.stop(ev[1])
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
        draw_offscreen(surf, cw)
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
                                 items=sum(p.items.values()), by=run.log.killer(p.pid)) for p in run.players]
            self.top = run.log.top_damage(3)
            self.mode = run.mode
            if run.mode == "daily" and not run.options.get("cheats"):
                self.save_daily(app, run)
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
            self.top = [tuple(x) for x in m.get("top", []) if isinstance(x, (list, tuple)) and len(x) == 2]
            self.mode = m.get("mode", "normal")
            self.stats, self.time, self.floor, self.loop = m.get("stats", {}), m.get("time", 0), m.get("floor", 0), \
                m.get("loop", 0)
            self.difficulty, self.n_players = m.get("difficulty", 1), m.get("players", 1)
            self.sub = m.get("sub", 0)
            mine = next((r for r in self.results if r["pid"] == s.local_pid), {})
            my_ess, my_kills = mine.get("essence", 0), mine.get("kills", 0)
        self.gained = app.meta.bank(my_ess, self.victory, self.floor + 1 + self.loop * len(C.FLOORS), my_kills)
        # build + last-run summary for the menu
        me = run.player if run is not None else (getattr(world, "player", None) if world is not None else None)
        self.build = []
        if me is not None:
            for iid in getattr(me, "item_order", []):
                d = C.ITEMS.get(iid)
                if d:
                    self.build.append((d["name"], d["rarity"], me.items.get(iid, 1)))
            if getattr(me, "active", None):
                self.build.append((C.ACTIVES[me.active]["name"], "active", 1))
        mine_r = next((r for r in self.results if r["pid"] == s.local_pid), {})
        ch = next((c for c in C.CHARACTERS if c["id"] == mine_r.get("char")), C.CHARACTERS[0])
        fl = C.FLOORS[min(self.floor, len(C.FLOORS) - 1)]
        app.meta.last_run = dict(char=ch["id"], weapon=C.WEAPONS[C.starter_weapon(ch)]["name"], floor=self.floor, sub=self.sub,
                                 floor_name=fl["name"], victory=self.victory, time=int(self.time),
                                 kills=self.stats.get("kills", 0), bosses=self.stats.get("bosses", 0))
        app.meta.save()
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
        from . import theme as T
        self.bg.draw(surf)
        a = self.app.assets
        mouse = pygame.mouse.get_pos()
        sess = self.session
        fl = C.FLOORS[min(self.floor, len(C.FLOORS) - 1)]
        depth = f"F{self.floor + 1}" + (f" · LOOP {self.loop}" if self.loop else "")
        depth = {"daily": "DAILY · "}.get(getattr(self, "mode", "normal"), "") + depth
        if self.victory:
            kicker, title, col = f"RUN COMPLETE · {depth} · {fl['name'].upper()}", "ALLES IS YOURS", T.GOLD
            sub = "Everything has a price. You paid it."
        else:
            kicker = f"RUN OVER · {depth} · {fl['name'].upper()}"
            title = "SQUAD WIPED" if self.n_players > 1 else "YOU DIED"
            col = T.PINK_SOFT
            sub = f"Reached {fl['name']} with {self.sub} of 3 Boss Keys."
        T.caps(surf, kicker, (48, 40), col, 14, 0.2)
        T.text(surf, T.display(58), title, (46, 60), T.TEXT)
        T.text(surf, T.body(16), sub, (48, 128), T.TEXT_2)
        self.draw_causes(surf)
        # buttons
        self.buttons = {}
        x = W - 48
        if self.victory and sess.mode != "client" and self.run is not None:
            lb = pygame.Rect(x - 230, 52, 230, 52)
            hov = lb.collidepoint(mouse)
            T.box(surf, lb, tuple(min(255, c + 18) for c in T.GOLD) if hov else T.GOLD, T.GOLD, 2)
            T.text(surf, T.display(18), "LOOP · KEEP GOING [L]", lb.center, T.BG, "center")
            self.buttons["loop"] = lb
            x = lb.x - 12
        label = "LEAVE TO MENU" if sess.mode == "client" else "BACK TO LOBBY"
        hb = pygame.Rect(x - 210, 52, 210, 52)
        hov = hb.collidepoint(mouse)
        primary = "loop" not in self.buttons
        if primary:
            T.box(surf, hb, tuple(min(255, c + 18) for c in T.GOLD) if hov else T.GOLD, T.GOLD, 2)
        else:
            T.box(surf, hb, T.SURF_HI if hov else T.SURF, T.GOLD if hov else T.LINE_HI, 2)
        T.text(surf, T.display(18), label, hb.center, T.BG if primary else T.TEXT, "center")
        self.buttons["lobby"] = hb
        if sess.mode == "client":
            T.text(surf, T.body(13), "or wait for the host to continue", (hb.centerx, hb.bottom + 8), T.MUTED,
                   "midtop")
        # depth bar: every floor, a step for each Boss Key on it
        n, ns = len(C.FLOORS), 3
        cur = self.floor * ns + self.sub
        gap = 12
        cw = (W - 96 - gap * (n - 1)) / n
        for fi, f in enumerate(C.FLOORS):
            fx = 48 + fi * (cw + gap)
            sw = (cw - 3 * (ns - 1)) / ns
            for si in range(ns):
                idx = fi * ns + si
                c = T.GOLD if idx < cur else (T.PINK if idx == cur else T.LINE)
                if self.victory and idx <= cur:
                    c = T.GOLD
                pygame.draw.rect(surf, c, (int(fx + si * (sw + 3)), 168, int(sw), 8))
            here = fi == self.floor
            T.text(surf, T.body(12), f["name"], (int(fx), 182),
                   T.PINK_SOFT if here and not self.victory else (T.TEXT_2 if fi <= self.floor else T.FAINT))
        # squad table
        tr = pygame.Rect(48, 220, W - 96 - 420, H - 220 - 40)
        T.box(surf, tr)
        T.caps(surf, "SQUAD" if self.n_players > 1 else "YOU", (tr.x + 18, tr.y + 16), T.MUTED, 14)
        cols = [("Player", tr.x + 18, "topleft"), ("Character", tr.x + 200, "topleft"),
                ("Kills", tr.right - 200, "topright"), ("Items", tr.right - 110, "topright"),
                ("Essence", tr.right - 18, "topright")]
        for name, cx, anc in cols:
            T.text(surf, T.body(12, True), name, (cx, tr.y + 48), T.MUTED, anc)
        best = max(self.results, key=lambda r: r.get("kills", 0)) if self.results else None
        for i, res in enumerate(self.results[:8]):
            y = tr.y + 72 + i * 42
            pygame.draw.line(surf, T.LINE, (tr.x + 18, y - 6), (tr.right - 18, y - 6))
            ch = next((c for c in C.CHARACTERS if c["id"] == res.get("char")), C.CHARACTERS[0])
            surf.blit(T.portrait(a, ch["sprite"], 26, circle=True), (tr.x + 18, y + 2))
            T.text(surf, T.body(15, True), T.fit(T.body(15, True), res.get("name", "?"), 120), (tr.x + 52, y + 6),
                   sess.color(res["pid"]))
            T.text(surf, T.body(14), T.fit(T.body(14), ch["name"], 180), (tr.x + 200, y + 7), T.TEXT_2)
            T.text(surf, T.body(15), str(res.get("kills", 0)), (tr.right - 200, y + 6), T.TEXT, "topright")
            T.text(surf, T.body(15), str(res.get("items", 0)), (tr.right - 110, y + 6), T.TEXT, "topright")
            T.text(surf, T.body(15), str(res.get("essence", 0)), (tr.right - 18, y + 6), T.VIOLET, "topright")
        if best and self.n_players > 1:
            T.text(surf, T.body(13), "MVP: ", (tr.x + 18, tr.bottom - 30), T.MUTED)
            T.text(surf, T.body(13, True), f"{best.get('name', '?')} · most kills", (tr.x + 56, tr.bottom - 30),
                   T.GOLD)
        if sess.online:
            sess.chat.draw(surf, a, pygame.Rect(tr.x + 8, tr.bottom - 150, tr.width - 16, 110), fade=True)
        # rewards + build
        rr = pygame.Rect(tr.right + 20, 220, 400, 176)
        T.box(surf, rr)
        T.caps(surf, "EARNED", (rr.x + 18, rr.y + 16), T.MUTED, 14)
        mins, secs = divmod(int(self.time), 60)
        cells = [("ESSENCE", f"+{self.gained}", T.VIOLET), ("TIME", f"{mins:02d}:{secs:02d}", T.TEXT),
                 ("KILLS", str(self.stats.get("kills", 0)), T.TEXT),
                 ("BOSSES", str(self.stats.get("bosses", 0)), T.TEXT)]
        for i, (k, v, c) in enumerate(cells):
            b = pygame.Rect(rr.x + 18 + (i % 2) * 186, rr.y + 46 + (i // 2) * 62, 176, 54)
            pygame.draw.rect(surf, T.BG, b)
            T.text(surf, T.body(12), k, (b.x + 12, b.y + 7), T.MUTED)
            T.text(surf, T.display(20), v, (b.x + 12, b.y + 24), c)
        br = pygame.Rect(rr.x, rr.bottom + 16, 400, H - 40 - rr.bottom - 16)
        T.box(surf, br)
        T.caps(surf, "YOUR BUILD", (br.x + 18, br.y + 16), T.MUTED, 14)
        x, y = br.x + 18, br.y + 46
        f = T.body(13)
        for name, rar, cnt in self.build:
            label = name + (f" ×{cnt}" if cnt > 1 else "")
            w = f.size(label)[0] + 20
            if x + w > br.right - 18:
                x, y = br.x + 18, y + 34
            if y > br.bottom - 34:
                break
            chip = pygame.Rect(x, y, w, 26)
            pygame.draw.rect(surf, T.BG, chip)
            pygame.draw.rect(surf, RARITY_COL.get(rar, T.LINE_HI) if rar != "common" else T.LINE_HI, chip, 1)
            T.text(surf, f, label, chip.center, T.TEXT, "center")
            x += w + 6
        if not self.build:
            T.text(surf, T.body(14), "No items this run.", (br.x + 18, br.y + 48), T.MUTED)


    @staticmethod
    def save_daily(app, run):
        """Keep today's best daily run (deepest; a win beats everything; then the faster one)."""
        import time
        day = int(time.strftime("%Y%m%d"))
        best = app.meta.daily if isinstance(app.meta.daily, dict) and app.meta.daily.get("day") == day else None
        mine = dict(day=day, floor=run.floor_idx, sub=run.sub, victory=run.over == "victory", time=int(run.time))

        def rank(d):
            return (d["victory"], d["floor"] * 10 + d["sub"], -d["time"])
        if best is None or rank(mine) > rank(best):
            app.meta.daily = mine

    @staticmethod
    def source_name(src):
        """A run-log source for the screen: "Boss: ATTACK" gets its attack name translated like its name card."""
        from . import i18n
        if not src or src == "?":
            return i18n.tr("Unknown")
        if ": " in src:
            who, atk = src.split(": ", 1)
            return f"{who}: {i18n.tr(atk + '.').rstrip('.。')}"
        return i18n.tr(src)

    def draw_causes(self, surf):
        """What took you down, and what hurt the most this run (from the run log)."""
        from . import theme as T
        mine = next((r for r in self.results if r.get("pid") == self.session.local_pid), {})
        x, y = 48, 149
        by = mine.get("by")
        if by and not self.victory:
            lead = "Killed by {0}" if self.n_players == 1 else "Last downed by {0}"
            from . import i18n  # the sentence is translated first (text with Chinese in it isn't translated again)
            line = i18n.tr(lead.format("XQZ")).replace("XQZ", self.source_name(by))
            r = T.text(surf, T.body(13, True), line, (x, y), T.PINK_SOFT)
            x = r.right + 28
        top = getattr(self, "top", None) or []
        if top:
            r = T.text(surf, T.body(13), "Most damage from", (x, y), T.MUTED)
            x = r.right + 10
            for src, share in top:
                r = T.text(surf, T.body(13, True), self.source_name(src), (x, y), T.TEXT_2)
                r = T.text(surf, T.body(13), f"{round(share * 100)}%", (r.right + 6, y), T.MUTED)
                x = r.right + 18
                if x > W - 520:
                    break


def _btn(surf, a, rect, label, mouse, accent=(255, 220, 120)):
    hover = rect.collidepoint(mouse)
    panel(surf, rect, 240, accent if hover else (90, 80, 130))
    draw_text(surf, a.font(28, True), label, rect.center, TEXT, "center")
