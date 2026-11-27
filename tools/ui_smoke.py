"""Render every menu / overlay once and simulate the key clicks (headless).

    python tools/ui_smoke.py [screenshot_dir]
"""
import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402
from game.app import App  # noqa: E402
from game.scenes import TitleScene, HubScene, GameScene, ResultScene  # noqa: E402
from game import content as C  # noqa: E402

out = sys.argv[1] if len(sys.argv) > 1 else None
if out:
    os.makedirs(out, exist_ok=True)
meta_path = os.path.join(tempfile.gettempdir(), "alles_ui_smoke.json")
if os.path.exists(meta_path):
    os.remove(meta_path)
app = App(meta_path=meta_path)


def key(k):
    return [pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0)]


def click(pos, button=1):
    return [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=button)]


def shot(name):
    if out:
        pygame.image.save(app.screen, os.path.join(out, name + ".png"))


app.step(1 / 60, [])
assert isinstance(app.scene, TitleScene)
shot("title")
app.step(1 / 60, key(pygame.K_RETURN))
assert isinstance(app.scene, HubScene)
app.meta.essence = 500
app.step(1 / 60, [])
# buy an upgrade via click on its button
hub = app.scene
up_rect = hub.rects[("up", "vitality")]
app.step(1 / 60, click(up_rect.center))
assert app.meta.upgrades.get("vitality") == 1, app.meta.upgrades
# select + unlock a locked character (two clicks), choose difficulty
r = hub.rects[("char", 3)]
app.step(1 / 60, click(r.center))
app.step(1 / 60, click(r.center))
assert "yuhan" in app.meta.unlocked
app.step(1 / 60, click(hub.rects[("diff", 2)].center))
assert app.meta.difficulty == 2
app.step(1 / 60, [])
shot("hub")
app.step(1 / 60, key(pygame.K_RETURN))
assert isinstance(app.scene, GameScene)
gs = app.scene
run = gs.run
assert run.player.char["id"] == "yuhan"
for _ in range(30):
    app.step(1 / 60, [])
shot("game_start")
# boon overlay
run.open_boon_choice("inferno")
app.step(1 / 60, [])
shot("boon")
app.step(1 / 60, key(pygame.K_2))
assert run.boon_choice is None and run.player.boons
# map overlay
app.step(1 / 60, key(pygame.K_TAB))
shot("map")
app.step(1 / 60, [pygame.event.Event(pygame.KEYUP, key=pygame.K_TAB, mod=0, unicode="", scancode=0)])
# pause overlay with some items
for iid in ["energy", "charger", "sock", "tie", "backpack"]:
    run.give_item(iid)
run.give_active("alarm", run.player.pos)
app.step(1 / 60, key(pygame.K_ESCAPE))
app.step(1 / 60, [])
shot("pause")
app.step(1 / 60, click(gs.pause_buttons["abandon"].center))
app.step(1 / 60, [])
assert isinstance(app.scene, ResultScene)
shot("result")
app.step(1 / 60, key(pygame.K_RETURN))
assert isinstance(app.scene, HubScene)
print("UI SMOKE OK; meta:", app.meta.essence, app.meta.runs, app.meta.upgrades)
