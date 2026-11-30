"""Headless check of every menu / overlay and the main flows.

    python tools/ui_smoke.py [screenshot_dir]
"""
import os
os.environ.setdefault("GG_NO_UPNP", "1")  # tests never open ports on the router
os.environ.setdefault("GG_RAISE", "1")  # errors must fail tests
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402
from game.app import App  # noqa: E402
from game.lobby import MainMenu, LobbyScene, SettingsScene, IndexScene, AchievementsScene, JoinScene  # noqa: E402
from game.scenes import GameScene, ResultScene  # noqa: E402
from game import content as C  # noqa: E402

out = sys.argv[1] if len(sys.argv) > 1 else None
if out:
    os.makedirs(out, exist_ok=True)
path = os.path.join(tempfile.gettempdir(), "alles_ui_smoke.json")
if os.path.exists(path):
    os.remove(path)
app = App(meta_path=path)
app.meta.settings["voice_mode"] = "off"


def ev_key(k, uni=""):
    return [pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode=uni, scancode=0)]


def ev_text(t):
    return [pygame.event.Event(pygame.TEXTINPUT, text=t)]


def click(pos):
    return [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1),
            pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1)]


def step(events=()):
    app.step(1 / 60, list(events))


def shot(name):
    if out:
        pygame.image.save(app.screen, os.path.join(out, name + ".png"))


def click_region(scene, pred):
    """Click the first UI region whose action matches pred(action)."""
    for rect, act in scene.ui.regions:
        if pred(act):
            step(click(rect.center))
            return True
    raise AssertionError("region not found")


step()
assert isinstance(app.scene, MainMenu)
shot("menu")
# settings: every tab
app.scene.app.set_scene(SettingsScene(app, app.scene))
for tab in ("audio", "voice", "game"):
    app.scene.tab = tab
    step()
    shot(f"settings_{tab}")
step(ev_key(pygame.K_ESCAPE))
assert isinstance(app.scene, MainMenu)
app.set_scene(IndexScene(app, app.scene))
step()
shot("index")
step(ev_key(pygame.K_ESCAPE))
app.set_scene(AchievementsScene(app, app.scene))
step()
shot("achievements")
step(ev_key(pygame.K_ESCAPE))
app.set_scene(JoinScene(app))
step()
shot("join")
app.scene.back()
assert isinstance(app.scene, MainMenu)
# solo lobby
app.scene.go_solo()
assert isinstance(app.scene, LobbyScene)
lob = app.scene
app.meta.essence = 500
step()
lob.tab = "mirror"
step()
shot("lobby_mirror")
before = app.meta.upgrades.get("vitality", 0)
for rect, act in list(lob.ui.regions):
    pass
lob.tab = "character"
step()
shot("lobby")
# CHEATS button: the code screen (wrong code is refused, only the last digit shows)
lob.cheats_button()
assert lob.keypad is not None and not lob.cheats_open, "code screen did not open"
for ch in "1234":
    step(ev_key(getattr(pygame, f"K_{ch}"), ch))
assert lob.keypad is not None and not lob.cheats_open and lob.keypad["wrong"] > 0, "wrong code accepted"
for ch in "201":
    step(ev_key(getattr(pygame, f"K_{ch}"), ch))
shot("keypad")
step(ev_key(pygame.K_ESCAPE, ""))
assert lob.keypad is None, "code screen did not close"
# cheat code typed in the lobby
for ch in "2018":
    step(ev_key(getattr(pygame, f"K_{ch}"), ch))
assert lob.cheats_open, "cheat menu did not open"
step()
shot("cheats")
assert "cheater" in app.meta.achievements, "cheat achievement missing"
lob.cheat["start_floor"] = next(i for i, f in enumerate(C.FLOORS) if f.get("style") == "void")
step()
lob.start(floor_now=True)
assert isinstance(app.scene, GameScene), app.scene
run = app.scene.run
assert run.floor_def["name"] == "The Void", run.floor_def["name"]
for _ in range(40):
    step()
shot("void_start")
# chat: enter, type, enter
step(ev_key(pygame.K_RETURN))
assert app.scene.session.chat.typing
step(ev_text("hello void"))
step(ev_key(pygame.K_RETURN))
assert any(ln[1] == "hello void" for ln in app.scene.session.chat.lines)
# boon overlay
run.open_boon_choice("inferno", run.player)
step()
shot("boon")
for _ in range(35):  # a picker ignores keys for its first 0.5 s (no item taken unread)
    step()
step(ev_key(pygame.K_2))
step()
assert run.player.boon_choice is None and run.player.boons
# pause + map
step(ev_key(pygame.K_TAB))
shot("map")
step([pygame.event.Event(pygame.KEYUP, key=pygame.K_TAB, mod=0, unicode="", scancode=0)])
for iid in ["energy", "charger", "sock", "tie", "backpack"]:
    run.give_item(iid, run.player)
step(ev_key(pygame.K_ESCAPE))
step()
shot("pause")
step(click(app.scene.pause_buttons["abandon"].center))
step()
step()
assert isinstance(app.scene, ResultScene), app.scene
shot("result")
step(click(app.scene.buttons["lobby"].center))
assert isinstance(app.scene, LobbyScene)
print("UI SMOKE OK; essence", app.meta.essence, "achievements", sorted(app.meta.achievements))
