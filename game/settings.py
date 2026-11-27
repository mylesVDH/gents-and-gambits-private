import os
import pygame

TITLE = "ALLES OR NOTHING"
W, H = 1280, 720
FPS = 60

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPRITE_DIR = os.path.join(ROOT, "assets", "sprites")
SAVE_PATH = os.path.join(ROOT, "save.json")

# Room geometry (single-screen rooms, Isaac style)
WALL = 36
ROOM_OUTER = pygame.Rect(24, 76, 1232, 636)
ROOM = ROOM_OUTER.inflate(-2 * WALL, -2 * WALL)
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
    "active": (255, 150, 40),
}

BOON_RARITY = [  # name, value multiplier, colour
    ("Common", 1.0, (220, 220, 220)),
    ("Rare", 1.5, (80, 160, 255)),
    ("Epic", 2.0, (180, 90, 255)),
    ("Heroic", 2.6, (255, 90, 70)),
]
