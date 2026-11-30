"""Headless check of every menu / overlay and the main flows.

    python tools/ui_smoke.py [screenshot_dir]
"""
import os
os.environ.setdefault("GG_NO_UPNP", "1")  # tests never open ports on the router
os.environ.setdefault("GG_RAISE", "1")  # errors must fail tests
os.environ.setdefault("GG_NO_DISCORD", "1")  # tests never set the real Discord status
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
# QUESTS tab: both sub-tabs list every quest
from game.quests import MAIN, GREATER  # noqa: E402
app.scene.set_tab("quests")
assert app.scene.sub == "main", app.scene.sub
step()
shot("index_quests")
app.scene.set_sub("greater")
step()
shot("index_quests_greater")
# ABILITIES tab: every character's cards (David and Maikel also list their Heal Gun / blade cards)
from game import content as _C  # noqa: E402
app.scene.set_tab("abilities")
for _ch in _C.CHARACTERS:
    app.scene.set_sub(_ch["id"])
    step()
    if _ch["id"] in ("david", "maikel"):
        shot(f"index_abilities_{_ch['id']}")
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
# every player-shot look, one bullet each, in the room
from game import shots as _shots  # noqa: E402
from game.entities import Bullet as _Bullet  # noqa: E402
from game.util import V as _V  # noqa: E402
run.bullets.clear()
for i, lk in enumerate(_shots.LOOKS):
    d = C.WEAPONS.get(lk) or C.WEAPONS["pistol"]
    bx = _Bullet(run.player.pos + _V(-250 + (i % 6) * 100, -130 + (i // 6) * 85), _V(6, 0).rotate(-14), 1, "player",
                 d["color"], d["size"], 800)
    bx.look, bx.max_range, bx.range = lk, 800, 560
    run.bullets.append(bx)
for _ in range(200):  # until the floor banner is gone
    step()
shot("shots_all")
assert all(bx.look in _shots.LOOKS for bx in run.bullets)
run.bullets.clear()
# every new room shape, built round off-centre doors, with the player standing inside
import random as _random  # noqa: E402
from game import dungeon as _D  # noqa: E402
from game import settings as _S  # noqa: E402
start_room = run.room
for shp in _D.NEW_SHAPES:
    room = _D.Room(0, 0, "combat")
    room.size = start_room.size
    _S.set_room_size(room.size)
    offs = {"N": 0.34, "S": 0.62, "W": 0.4, "E": 0.66}
    for k in range(200):
        _random.seed(k)
        walls = _D.shape_walls(shp, offs)
        if walls is not None and _D.layout_ok(walls, offs):
            break
    else:
        raise AssertionError("no " + shp + " room fits the off-centre doors")
    room.shape, room.walls, room.obstacles, room.door_off = shp, walls, list(walls), offs
    room.doors = {d: tuple(next(iter(run.rooms))) for d in "NSWE"}
    room.cleared = room.visited = True
    run.enter_room(room, "E")
    for _ in range(3):
        step()
    shot("room_" + shp)
    if out:  # the whole room, not just what the camera shows
        bg = run.room_bg(room)
        pygame.image.save(pygame.transform.smoothscale(bg.subsurface(_S.ROOM_OUTER.clip(bg.get_rect())), (
            _S.ROOM_OUTER.w // 3, _S.ROOM_OUTER.h // 3)), os.path.join(out, "room_" + shp + "_all.png"))
run.enter_room(start_room, None)
_S.set_room_size(start_room.size)
step()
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
# level-up picker: 2 item cards + a blessing card (and the first level-up: 3 blessings)
run.player.level_bank = 1
run.player.first_level_done = False
run.open_level_choice(run.player)
assert run.player.boon_choice["types"] == ["boon"] * 3, run.player.boon_choice
step()
shot("level_first")
run.player.boon_choice["opened"] = -99.0
run.choose_boon(run.player, 0)
assert run.player.boon_choice is None and run.player.first_level_done
run.player.level_bank = 1
run.player.abil_dry = 0
from game import abilities as AB  # noqa: E402
chance, AB.CHANCE = AB.CHANCE, 0.0
run.open_level_choice(run.player)
AB.CHANCE = chance
assert run.player.boon_choice["types"] == ["item", "item", "boon"], run.player.boon_choice
step()
shot("level_blessing")
assert len(app.scene.boon_ui["cards"]) == 3
run.player.boon_choice["opened"] = -99.0
run.choose_boon(run.player, 2)
assert run.player.boon_choice is None
# a level-up with an ability card (the pity forces one): a teal card with the rank it would give
run.player.level_bank = 2
run.player.abil_dry = AB.PITY
run.open_level_choice(run.player)
assert run.player.boon_choice["types"] == ["item", "ability", "boon"], run.player.boon_choice
step()
shot("level_ability")
run.player.boon_choice["opened"] = -99.0
aid = run.player.boon_choice["offers"][1][0]
run.choose_boon(run.player, 1)
assert run.player.boon_choice is None and run.player.abil == {aid: 1}, run.player.abil
run.player.level_bank = 0
# quest board picker: opens in the room with the board, Esc leaves without pausing, a pick takes after the lock
from game.util import V  # noqa: E402
board = run.quests.spawn_board(run.room, run.player.pos + V(110, 0))
assert run.room.quest_board
board.interact(run, run.player)
bc = run.player.boon_choice
assert bc and bc["kind"] == "quests" and len(bc["offers"]) == 4, bc
for _ in range(2):
    step()
shot("quest_board")
step(ev_key(pygame.K_ESCAPE))
step()
assert run.player.boon_choice is None and not app.scene.paused, "Esc did not close the quest board"
assert not run.quests.active
board.interact(run, run.player)
step(ev_key(pygame.K_1))  # still locked: takes nothing
step()
assert not run.quests.active, "a quest was taken inside the input lock"
for _ in range(35):
    step()
step(ev_key(pygame.K_1))
step()
assert len(run.quests.active) == 1, run.quests.active
assert run.player.boon_choice and run.player.boon_choice["kind"] == "quests"
for _ in range(35):
    step()
step(ev_key(pygame.K_1))
step()
assert len(run.quests.active) == 2, run.quests.active
for _ in range(2):
    step()
shot("quest_board_full")  # the third main quest's slot is full: its card is dimmed
assert [e[1] for e in run.quest_view["a"]] == ["main", "main"], run.quest_view
step(ev_key(pygame.K_ESCAPE))
step()
assert run.player.boon_choice is None
# a card selected on the board must not carry into the picker that opens next (banked quest reward / level-up)
for bank in ("quest_bank", "level_bank"):
    run.quests.offers = []
    board2 = run.quests.spawn_board(run.room, run.player.pos + V(110, 0))
    board2.interact(run, run.player)
    for _ in range(35):
        step()
    assert len(app.scene.boon_ui["cards"]) == 4
    step(click(app.scene.boon_ui["cards"][3].center))  # select the Greater card (no second click)
    assert app.scene.boon_sel == 3
    setattr(run.player, bank, 1)
    step(ev_key(pygame.K_ESCAPE))  # the board closes and the banked picker opens in the same update
    for _ in range(4):
        step()  # would raise IndexError (GG_RAISE) on a stale selection
    nb = run.player.boon_choice
    assert nb and nb["kind"] == ("quest_reward" if bank == "quest_bank" else "level"), nb
    assert app.scene.boon_sel is None, app.scene.boon_sel
    for _ in range(35):
        step()
    step(ev_key(pygame.K_1))
    step()
    assert run.player.boon_choice is None
    for k in list(run.quests.active):
        run.quests.active.remove(k)
# the quest panel on the M screen, then every state of the panel on its own
step(ev_key(pygame.K_TAB))
shot("map_quests")
step([pygame.event.Event(pygame.KEYUP, key=pygame.K_TAB, mod=0, unicode="", scancode=0)])
from game import ui as UI  # noqa: E402
pv = [["elites", "main", 9, 12, "active", ""], ["untouchable", "main", 0, 0, "done", ""],
      ["bloodmoon", "greater", 0, 0, "failed", "someone went down"],
      ["famine", "greater", 0, 0, "active", ""]]
app.screen.fill((20, 16, 28))
UI.draw_quest_panel(app.screen, pygame.Rect(40, 40, 300, 640), {"a": pv})
UI.draw_quest_panel(app.screen, pygame.Rect(360, 40, 300, 300), {"a": []})
UI.draw_quest_panel(app.screen, pygame.Rect(360, 360, 300, 320), None)
shot("quest_panel_states")
# a quest upgrade pick (a Greater quest's reward)
run.player.quest_bank = 1
run.open_quest_reward(run.player)
step()
step()
shot("quest_reward")
for _ in range(35):
    step()
held = sum(run.player.items.values())
step(ev_key(pygame.K_1))
step()
assert run.player.boon_choice is None and sum(run.player.items.values()) == held + 1, "quest reward not taken"
# pause + map
step(ev_key(pygame.K_TAB))
shot("map")
step([pygame.event.Event(pygame.KEYUP, key=pygame.K_TAB, mod=0, unicode="", scancode=0)])
for iid in ["energy", "charger", "sock", "tie", "backpack"]:
    run.give_item(iid, run.player)
run.player.abil.update({"slam_big": 2, "slam_stun": 3})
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
