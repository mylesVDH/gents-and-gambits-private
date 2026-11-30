# More unique rooms: odd walls, hallways, subrooms, sliding doors (short design)

Date: 2026-11-30 · Branch: coop-voice-final · Game: Gents & Gambits

## What the user asked for, and decided

- "Make even more unique rooms with odd walls, hallways and subrooms." The user approved the sample sheet
  (`docs/superpowers/specs/room-shapes/sheet.png`, drawn by `sheet_spike.py` in the same folder with the game's own
  ROOM geometry and `dungeon.layout_ok`).
- "The doors are allowed to move, as long as they stay on the same wall face and are not blocked."
- Separately queued (not part of this design): all rooms 20% bigger by default.

## New room shapes (added to `dungeon.SHAPES` next to the existing 7)

Subrooms: **Four rooms** (an off-centre cross of inner walls with doorways), **Twin rooms** (a dividing wall with two
doorways), **Side chamber** (a closed corner chamber with one narrow way in). Hallways: **Zigzag hallway**,
**Crossroads**, **Ring corridor** around a walled court with two windows, **Hall with alcoves**. Odd walls: **Broken
diagonal** (stepped blocks, open in the middle), **U-bay**, **Wall fingers** (random lengths from every side).
The spike's shape functions are the reference; the builder ports them into `game/dungeon.py` (`shape_walls`).

## Sliding doors

- Each room's door on a side gets an offset along that wall (e.g. 20%–80% of the side), chosen per room when the floor
  is generated (and seeded for the daily run). A door never leaves its side.
- Door corridors (today `_CW` around the middle of each side) follow the door's position; shapes and furniture keep
  that corridor open; `layout_ok` starts its search from the actual door positions, so no door is ever blocked.
  Shapes that clash with a door position are re-rolled (as `build_room` already does), or the door moves.
- Walking through a door puts you at the matching door of the next room (wherever it is on that wall).
- Everything that uses door positions follows: `dungeon.door_rect(d)` (becomes per room), drawing in
  `game/world.py`, player placement on entering a room, enemy spawning distance from doors, room locks/door art,
  the minimap/M map (doors still shown on the right side), and co-op: clients need each room's door offsets in the
  floor message / room snapshot (plain data).

## Constraints

- Every door stays reachable from every other (`layout_ok`), no walled-off pockets enemies could spawn in.
- Boss arenas, The Celestial's arena, Void pylon rooms, shops/treasure/special rooms and Ali's arena keep their current
  layouts and centred doors (their art and fights are laid out for them); the new shapes are for combat rooms.
- Side chambers may hold the room's reward (a chest) — builder's call; never a required item behind a closed wall.
- Performance: floor generation stays fast (today's `layout_ok` was optimised for big rooms).
- The bot (`tools/autoplay.py`) must still find doors and clear rooms: run solo/co-op/bosses after the change.

## Left to the builder

Exact door offset ranges per room size, which shapes each floor style uses, wall art for thin inner walls, tests
(a contenttest that generates many floors and checks every room's doors are connected; ui_smoke shots of the new shapes).
