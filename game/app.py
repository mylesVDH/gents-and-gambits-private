import os
import time
import pygame
from .settings import W, H, FPS, TITLE, ROOT, TEXT
from .assets import Assets
from .audio import Audio
from .voice import Voice
from .meta import Meta
from .achievements import Tracker, ACH_BY_ID
from .util import draw_text

_FAULT_FILE = []  # the open fault.log (faulthandler writes into it when the game dies in C code)


def arm_fault_log(data_dir, label):
    """A crash inside SDL / C code kills the game before Python can write crash.log. faulthandler can still write the
    stack, but only into a file opened beforehand: fault.log, started fresh at every launch. This launch first moves
    a crash the last one left there into crash.log (with its version and time), then arms fault.log again."""
    import faulthandler
    try:
        os.makedirs(data_dir, exist_ok=True)
        path = os.path.join(data_dir, "fault.log")
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                head, _, body = f.read().partition("\n")
        except OSError:
            head, body = "", ""
        if body.strip():
            with open(os.path.join(data_dir, "crash.log"), "a", encoding="utf-8") as f:
                f.write(f"==== {head.strip()}  native crash (in SDL / C code)\n{body.strip()}\n\n")
        if _FAULT_FILE:
            faulthandler.disable()
            _FAULT_FILE.pop().close()
        f = open(path, "w", encoding="utf-8")
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {label}\n")
        f.flush()
        faulthandler.enable(f, all_threads=True)
        _FAULT_FILE.append(f)
    except (OSError, RuntimeError, ValueError):
        pass


FINAL_MUSIC = os.path.join(ROOT, "assets", "music", "ali_boss_fight.mp3")
CELESTIAL_MUSIC = os.path.join(ROOT, "assets", "music", "celestial_boss.mp3")  # private use only


class App:
    def __init__(self, meta_path=None):
        from . import audio
        audio.mixer_pre_init()  # before pygame.init(), which opens the sound device
        pygame.init()
        pygame.display.set_caption(TITLE)
        try:  # the window / taskbar icon (the exe's own icon is set when it is built)
            pygame.display.set_icon(pygame.transform.smoothscale(
                pygame.image.load(os.path.join(ROOT, "assets", "icon.png")), (64, 64)))
        except (pygame.error, FileNotFoundError):
            pass
        self.meta = Meta(meta_path) if meta_path else Meta()
        flags = pygame.SCALED | pygame.RESIZABLE
        if self.meta.settings.get("fullscreen"):
            flags |= pygame.FULLSCREEN
        self.screen = pygame.display.set_mode((W, H), flags)
        self._fullscreen = bool(self.meta.settings.get("fullscreen"))
        self.clock = pygame.time.Clock()
        self.assets = Assets()
        from . import i18n
        lang = os.environ.get("GG_LANG") or self.meta.settings.get("lang", "en")  # GG_LANG: tests
        i18n.load(lang)  # the chosen language
        self.meta.settings["lang"] = lang
        self.sound = Audio(self.meta.settings)
        if os.path.exists(FINAL_MUSIC):
            self.sound.music_ready["final"] = FINAL_MUSIC
        cel = os.path.join(ROOT, "assets", "sounds", "celestial")
        for track, fn in (("celestial_intro", "Celestial_Intro.ogg"), ("celestial", "Celestial_Cutscene_Music.ogg")):
            if os.path.exists(os.path.join(cel, fn)):
                self.sound.music_ready[track] = os.path.join(cel, fn)
        if os.path.exists(CELESTIAL_MUSIC):  # the Celestial fight's music ("IT DOESN'T END HERE", instrumental)
            self.sound.music_ready["celestial"] = CELESTIAL_MUSIC
        from . import updater
        updater.cleanup_old()
        if updater.FROZEN and self.meta.settings.get("auto_update", True):
            updater.UPDATER.check(auto=True)
        self.voice = Voice(self.meta.settings, self.sound)
        from .controls import Controls, Pad
        self.controls = Controls(self.meta.settings)  # rebindable keys
        from . import entities
        entities.CONTRAST = self.meta.settings.get("bullet_style") == "contrast"
        self.pad = Pad()                              # a game controller, if one is plugged in
        from . import controls
        controls.CURRENT, controls.PAD_DEV = self.controls, self.pad
        self.tracker = Tracker(self.meta, self.sound)
        from .discord_rpc import Presence
        self.presence = Presence()  # Discord status; its thread starts on the first update
        self.no_discord = bool(os.environ.get("GG_NO_DISCORD"))  # tests never touch the real Discord
        self.presence.enabled = bool(self.meta.settings.get("discord", True))
        self.presence_t = 0.0
        self.running = True
        from .lobby import MainMenu
        self.scene = MainMenu(self)
        self.tracker.check()

    def set_scene(self, scene):
        self.scene = scene
        self.sound.set_paused(False)  # never carry paused sounds or music out of a paused game
        from .scenes import PlayScene
        pygame.mouse.set_visible(not isinstance(scene, PlayScene) or not self.meta.settings.get("custom_cursor", True))

    def quit(self):
        self.running = False

    def apply_settings(self):
        s = self.meta.settings
        from . import entities
        entities.CONTRAST = s.get("bullet_style") == "contrast"
        from . import world
        world.SHOW_HITBOXES = bool(s.get("show_hitboxes"))
        world.SHOW_PLAYER_HITBOX = bool(s.get("show_player_hitbox"))
        self.presence.enabled = bool(s.get("discord", True))
        self.presence_t = 0.0
        from . import i18n
        if s.get("lang", "en") != i18n.LANG:
            i18n.load(s.get("lang", "en"))
        want = bool(s.get("fullscreen"))
        if want != self._fullscreen:
            self._fullscreen = want
            try:
                pygame.display.toggle_fullscreen()
            except pygame.error:
                pass

    def step(self, dt, events):
        pad = self.pad
        for e in events:
            pad.handle(e)
        pad.poll()
        if pad.connected:  # a controller: the game scene reads its sticks; menus get it as mouse / key events
            fn = getattr(self.scene, "pad_events", None)
            events = list(events) + (fn(pad, dt) if fn is not None else pad.menu_events(dt, (W, H)))
        for e in events:
            if e.type == pygame.QUIT:
                self.running = False
            else:
                self.scene.handle(e)
        self.scene.update(dt)
        self.tracker.update(dt)
        self.sound.update()
        self.update_presence(dt)
        self.scene.draw(self.screen)
        self.draw_popups(self.screen)

    def update_presence(self, dt):
        """Once a second: hand Discord the status for the scene on screen (never blocks; see discord_rpc)."""
        self.presence_t -= dt
        if self.presence_t > 0 or self.no_discord or not self.presence.enabled:
            return
        self.presence_t = 1.0
        try:
            from .discord_rpc import status_for
            self.presence.set(status_for(self))
        except Exception:
            if os.environ.get("GG_RAISE"):
                raise

    def on_error(self, exc):
        """An error in a frame: write it to crash.log (once per different error) and carry on. If every frame fails
        for 2 seconds, show the crash screen (back to the main menu) instead of closing the game."""
        import traceback
        from .settings import DATA_DIR
        from .updater import VERSION, EDITION
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        self.errors_in_a_row = getattr(self, "errors_in_a_row", 0) + 1
        seen = self.__dict__.setdefault("_errors_seen", set())
        if tb not in seen:
            seen.add(tb)
            path = os.path.join(DATA_DIR, "crash.log")
            try:
                os.makedirs(DATA_DIR, exist_ok=True)
                sess = getattr(self.scene, "session", None)
                with open(path, "a", encoding="utf-8") as f:
                    f.write(f"==== {time.strftime('%Y-%m-%d %H:%M:%S')}  v{VERSION} ({EDITION})  "
                            f"scene={type(self.scene).__name__}  mode={getattr(sess, 'mode', '-')}\n{tb}\n")
                self.crash_log = path
            except OSError:
                pass
            if os.environ.get("GG_RAISE"):  # tests want to see errors, not skip them
                raise exc
        if self.errors_in_a_row >= 120:
            self.errors_in_a_row = 0
            from .lobby import CrashScene
            sess = getattr(self.scene, "session", None)
            if sess is not None:
                try:
                    sess.close()
                except Exception:
                    pass
            self.set_scene(CrashScene(self, tb.strip().splitlines()[-1], getattr(self, "crash_log", "")))

    def draw_popups(self, surf):
        a = self.assets
        for i, (aid, t) in enumerate(self.tracker.popups):
            ach = ACH_BY_ID.get(aid)
            if not ach:
                continue
            k = min(1.0, t / 0.4, (4.0 - t) / 0.3)
            r = pygame.Rect(W - 380, 86 + i * 80, 360, 70)
            r.x += int((1 - k) * 380)
            s = pygame.Surface(r.size, pygame.SRCALPHA)
            pygame.draw.rect(s, (24, 20, 34, 235), s.get_rect(), border_radius=12)
            surf.blit(s, r)
            pygame.draw.rect(surf, (255, 215, 90), r, 3, border_radius=12)
            icon = a.token(ach[3], 54)
            surf.blit(icon, icon.get_rect(center=(r.x + 38, r.centery)))
            draw_text(surf, a.font(18, True), "ACHIEVEMENT UNLOCKED", (r.x + 74, r.y + 8), (255, 215, 90))
            draw_text(surf, a.font(26, True), ach[1], (r.x + 74, r.y + 26), TEXT)
            draw_text(surf, a.font(18), ach[2], (r.x + 74, r.y + 50), (180, 175, 200))

    def run(self):
        # GG_SELFTEST=<seconds>: the release script starts the built exe like this to see that it runs, then it
        # quits by itself and leaves a note in the data folder
        selftest = float(os.environ.get("GG_SELFTEST") or 0)
        from .settings import DATA_DIR
        from .updater import VERSION, EDITION
        arm_fault_log(DATA_DIR, f"v{VERSION} ({EDITION})")
        t0 = time.time()
        while self.running:
            dt = min(1 / 30, self.clock.tick(FPS) / 1000)
            try:
                self.step(dt, pygame.event.get())
                pygame.display.flip()
                self.errors_in_a_row = 0
            except Exception as e:  # never just close: log it, skip the frame, and only stop if it keeps failing
                self.on_error(e)
            if selftest and time.time() - t0 > selftest:
                from .settings import DATA_DIR
                os.makedirs(DATA_DIR, exist_ok=True)
                with open(os.path.join(DATA_DIR, "selftest.txt"), "w", encoding="utf-8") as f:
                    snd = self.sound
                    try:
                        busy = bool(snd.ok and pygame.mixer.music.get_busy())
                    except pygame.error:
                        busy = False
                    f.write(f"ok {type(self.scene).__name__} {len(self.assets._raw)} sprites; music "
                            f"{snd.current_track} playing={busy} ready={len(snd.music_ready)} audio={snd.ok}")
                self.running = False
        sess = getattr(self.scene, "session", None)
        if sess is not None:
            sess.close()
        self.voice.stop()
        self.presence.close()
        self.meta.save()
        pygame.quit()
