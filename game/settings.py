import os
import sys
import pygame

TITLE = "Gents & Gambits"
W, H = 1280, 720
FPS = 60

FROZEN = bool(getattr(sys, "frozen", False))  # running as the built GentsAndGambits.exe
if FROZEN:
    # the exe unpacks its assets to a temporary folder; saves and the music cache live in %APPDATA%
    ROOT = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    if sys.platform == "darwin":  # the Mac app: ~/Library/Application Support, like other Mac games
        _base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        _base = os.environ.get("APPDATA") or os.path.expanduser("~")
    DATA_DIR = os.environ.get("GG_DATA_DIR") or os.path.join(_base, "GentsAndGambits")
else:
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    DATA_DIR = ROOT
SPRITE_DIR = os.path.join(ROOT, "assets", "sprites")
SAVE_PATH = os.path.join(DATA_DIR, "save.json")

# Room geometry (single-screen rooms, Isaac style)
WALL = 36
ROOM_OUTER = pygame.Rect(24, 76, 1232, 636)
ROOM = ROOM_OUTER.inflate(-2 * WALL, -2 * WALL)
# Rooms grow the deeper you go (bigger than the screen; the camera scrolls). ROOM / ROOM_OUTER are resized IN PLACE
# for the current room, so every module that imported them sees the new size. VIEW is where the room shows on the
# screen (never changes).
VIEW = ROOM_OUTER.copy()
VIEW_INNER = ROOM.copy()
BASE_ROOM = ROOM_OUTER.size
ROOM_GROWTH = 0.1  # each floor down: rooms 10% bigger in both directions (floor 6: 1.5x)
ROOM_SCALE = 1.2  # every room 20% wider and taller than it used to be (The Celestial's arena, the Void's pylon
#                   rooms and Ali's arena keep one screen: their fights are laid out for it)


ROOM_GROWTH_LATE = 0.05  # ... and only 5% a floor past floor 4 (the late maps were getting huge): F5 1.35x, F6 1.4x


def room_size_for(floor_idx):
    f = max(0, min(5, floor_idx))
    k = ROOM_SCALE * (1 + ROOM_GROWTH * min(f, 3) + ROOM_GROWTH_LATE * max(0, f - 3))
    return (int(BASE_ROOM[0] * k) // 2 * 2, int(BASE_ROOM[1] * k) // 2 * 2)


BOSS_ROOM_GROWTH = 1.0  # boss arenas: the size of the floor's rooms (was 1.3x; at most 1.7 screens each way)
BOSS_ROOM_MAX = 1.45 * ROOM_SCALE  # was 1.75


def boss_room_size_for(floor_idx):
    w, h = room_size_for(floor_idx)
    return (int(min(BASE_ROOM[0] * BOSS_ROOM_MAX, w * BOSS_ROOM_GROWTH)) // 2 * 2,
            int(min(BASE_ROOM[1] * BOSS_ROOM_MAX, h * BOSS_ROOM_GROWTH)) // 2 * 2)


def set_room_size(size=None):
    """Make ROOM / ROOM_OUTER a stand-alone room of this size where the screen shows it (None: one screen). Ali's arena."""
    w, h = size or BASE_ROOM
    ROOM_OUTER.topleft = VIEW.topleft
    ROOM_OUTER.size = (int(w), int(h))
    ROOM.update(ROOM_OUTER.inflate(-2 * WALL, -2 * WALL))


def set_room_rect(rect):
    """Make ROOM this floor area of the map (the whole map while roaming, an arena during a locked fight); ROOM_OUTER
    is it with a wall's width round it. In place, like set_room_size."""
    ROOM.update(rect)
    ROOM_OUTER.update(ROOM.inflate(2 * WALL, 2 * WALL))


def world_size():
    """The size of a surface that holds the whole current room (at least the screen)."""
    return max(W, ROOM_OUTER.right + VIEW.left), max(H, ROOM_OUTER.bottom + (H - VIEW.bottom))
DOOR_W = 110

# Colours
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
UI_BG = (18, 16, 26)
UI_PANEL = (32, 28, 46)
UI_EDGE = (90, 80, 130)
TEXT = (235, 230, 245)
TEXT_DIM = (150, 145, 170)
RED = (230, 60, 70)
GREEN = (90, 210, 110)
BLUE = (80, 160, 255)
GOLD = (255, 205, 60)
PURPLE = (175, 100, 255)
CYAN = (90, 230, 240)
ORANGE = (255, 140, 40)

RARITY_COL = {
    "common": (225, 225, 225),
    "uncommon": (100, 225, 110),
    "legendary": (240, 70, 70),
    "boss": (250, 210, 60),
    "quest": (90, 200, 255),
    "active": (255, 150, 40),
}

BOON_RARITY = [  # name, value multiplier, colour
    ("Common", 1.0, (220, 220, 220)),
    ("Rare", 1.5, (80, 160, 255)),
    ("Epic", 2.0, (180, 90, 255)),
    ("Heroic", 2.6, (255, 90, 70)),
]
