# Room Shapes and Sliding Doors Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Combat rooms get 10 new shapes (subrooms, hallways, odd walls) and their doors can sit anywhere along
their wall (not only the middle), with every door always reachable.

**Architecture:** Each `Room` gets `door_off: dict[str, float]` (0.5 = centred). One helper module-level API in
`game/dungeon.py` turns a room + side into door geometry (`door_rect`, `door_pos`); every place that today assumes
centred doors (drawing, entering a room, touching a door, the bot, tests) goes through it. Shapes and the door
corridors are built from the room's actual door positions, and `layout_ok` searches from them. Co-op clients get
`door_off` in the floor message's room rows (plain data).

**Tech Stack:** Python 3.12, pygame-ce 2.5; headless test scripts `tools/contenttest.py`, `tools/ui_smoke.py`,
`tools/autoplay.py`, `tools/splittest.py`.

**Spec:** `docs/superpowers/specs/2026-11-30-room-shapes-design.md` (approved sheet:
`docs/superpowers/specs/room-shapes/sheet.png`, drawn by `sheet_spike.py` in the same folder — the shape reference).

## Global Constraints

- Every door stays reachable from every other (`layout_ok`); no walled-off pockets enemies could spawn in.
- A door never leaves its side. Offsets are chosen per room when the floor is generated, with the `random` module
  (so the daily run's seed covers them).
- Boss arenas, The Celestial's arena, Void pylon rooms, shops/treasure/special rooms, the start room and Ali's arena
  keep their current layouts and centred doors (`door_off` 0.5); new shapes and moved doors are for combat rooms only.
- Walking through a door puts you at the matching door of the next room (wherever it is on that wall).
- Never a required item behind a closed wall. (Controller decision: rewards are not placed in side chambers.)
- Floor generation stays fast (`layout_ok` was optimised for big rooms).
- Co-op: door offsets travel as plain data in the floor/room rows; never pickle network data.
- New strings get Chinese entries (`python tools/i18n_extract.py`, `game/lang/zh.json`).
- Commit after every task (local only, never push).

## Review Focus

1. **Two players in co-op going through doors of different rooms at once (room split):** each lands at the matching
   door of their own target room. Test in Task 1.
2. **A co-op client on an old floor message without `door_off`:** treats every door as centred, never raises. Test in
   Task 1.
3. **A moved door next to a wall finger, U-bay or side chamber:** the door's corridor is open — a player standing at
   the door can walk to every other door. Test in Task 2 (many generated floors).
4. **Locked doors (key rooms) and special-room door frames on a moved door:** drawn at the door's real position.
   Test in Task 1 (rect check) and Task 3 (screenshot).
5. **The bot (`tools/autoplay.py`) finding moved doors:** it walks to the real door position. Test in Task 3
   (autoplay solo/coop/bosses ALL OK).

---

### Task 1: Sliding doors (offsets, geometry, every door user, co-op)

**Files:**
- Modify: `game/dungeon.py` (`Room.door_off`, `door_rect`, new `door_pos`, `_band_h`/`_band_v` cut at door
  positions, `shape_walls` existing shapes use the room's door positions, `layout_ok(obs, offs=None)`,
  `build_room`, `generate_floor` assigns offsets), `game/world.py` (`draw_doors`, locked-door art),
  `game/run.py` (placement when going through a door ~461-463 and in `enter_room` ~497-503, `door_touched`
  ~1808), `game/netsync.py` (room rows carry `door_off`; client rebuild), `tools/autoplay.py` (`door_point`),
  `tools/splittest.py` (`DOOR_POS`)
- Test: `tools/contenttest.py` (new section `doors`)

**Interfaces:**
- Produces:
  - `Room.door_off: dict[str, float]` — side → fraction along that side's inner length (0.5 = centred); default `{}`
    means all centred. Combat rooms: each existing door gets a fraction in `[0.25, 0.75]` (uniform, rounded to 0.01),
    clamped so the door's corridor (±`_CW`) stays ≥ 40 px inside the room's corners.
  - `dungeon.door_frac(room, d) -> float` — `room.door_off.get(d, 0.5)` (room may be None → 0.5).
  - `dungeon.door_rect(d, room=None) -> pygame.Rect` — today's rect, moved along its side by the offset (uses the
    current `ROOM`/`ROOM_OUTER`, as today).
  - `dungeon.door_pos(d, room=None, inset=50) -> pygame.Vector2` — the point `inset` px inside the room in front of
    the door (the spot players are placed at; `inset=5` is the bot's walk target).
  - `dungeon.layout_ok(obs, offs=None) -> bool` — flood fill starts from the four door positions given by `offs`
    (dict like `door_off`; None = centred), same rules as today.
  - Corridor helpers take the door coordinate: `_band_h(y0, y1, x=None)`, `_band_v(x0, x1, y0=None, y1=None, y=None)`
    (None = centre, as today).
- [ ] **Step 1: Write the failing test** `doors(app)`:
  - generate 40 floors (`random.seed(i)` per floor, floor indices 1-6, the game's real room sizes): every combat
    room's `door_off` values are in [0.25, 0.75] and at least 30% of combat-room doors are off-centre (|f-0.5| ≥
    0.05); every non-combat room (start, boss, treasure, shop, shrine, challenge, sacrifice, fountain, armory) has
    all doors at 0.5; every room passes `layout_ok(r.obstacles + r.pits, r.door_off)` at its own size;
  - `door_rect("N", room)` with `door_off["N"] = 0.3` has `centerx == ROOM.left + 0.3 * ROOM.width` (±1) and the same
    top/height as the centred rect; same idea for S/W/E;
  - going north from room A into room B (B's `door_off["S"] = 0.7`) places the player at
    `door_pos("S", B)` (±2 px); in co-op with a room split, two players going through different doors at once each
    land at their own target room's matching door;
  - `door_touched` fires for a player at the moved door's x and not for one at the centre when the door is at 0.3;
  - a door that is locked draws without error at its moved rect (call `draw_doors` on a surface);
  - netsync: a floor message round trip keeps `door_off`; a room row without it (legacy) rebuilds with centred doors
    and no exception;
  - generating one floor takes ≤ 1.5× the time it took before this task (measure the baseline in the test file from
    `centred=True`, e.g. `generate_floor(..., door_offsets=False)`, averaged over 10 floors).
- [ ] **Step 2: Run** `python tools/contenttest.py` — `doors` FAIL.
- [ ] **Step 3: Implement.** Existing shapes keep their look but cut their corridors at the room's door positions;
  if a shape can't be built with the rolled offsets after `build_room`'s retries, re-roll the offsets (then fall
  back to centred). `generate_floor(..., door_offsets=True)` is the only new parameter.
- [ ] **Step 4: Run** `python tools/contenttest.py` — all OK; `python tools/splittest.py` — OK.
- [ ] **Step 5: Commit** `Sliding doors: doors sit anywhere along their wall, every door user follows`.

### Task 2: Ten new room shapes

**Files:**
- Modify: `game/dungeon.py` (`SHAPES`, `shape_walls`), `game/world.py` (wall art for thin inner walls, only if they
  look wrong with today's wall drawing)
- Test: `tools/contenttest.py` (`doors` section, more checks), `tools/ui_smoke.py` (one screenshot per new shape)

**Interfaces:**
- Consumes: `Room.door_off`, `door_frac`, `_band_h/_band_v(..., x/y)`, `layout_ok(obs, offs)`.
- Produces: 10 new shape ids in `SHAPES`, each once: `"four"` (four rooms), `"twin"` (twin rooms), `"chamber"`
  (side chamber), `"zigzag"`, `"crossroads"`, `"ring"` (ring corridor + court), `"diagonal"` (broken diagonal),
  `"ubay"`, `"fingers"`, `"alcoves"` — ported from the spike's functions (`four_rooms`, `twin_rooms`,
  `side_chamber`, `zigzag`, `crossroads`, `ring`, `stairs`, `ushape`, `fingers`, `alcoves`). Each takes the room's
  door positions into account: walls never cross a door's corridor (±`_CW` in front of each door, 1.5 × `_CW` deep);
  where the spike centred a gap on the room's middle (e.g. `zigzag` skipping the centre tooth), it uses the door
  position instead.
- [ ] **Step 1: Extend `doors`:** over 200 generated combat rooms (seeds 0-199, mixed sizes) every new shape id
  appears at least 5 times; each room passes `layout_ok` with its offsets and `len(seen) >= 97%` (as `layout_ok`
  requires); no wall rect overlaps any door's corridor rect; no wall lies outside `ROOM`; floor generation time stays
  ≤ 1.5× the Task 1 baseline.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** Thin walls are 46 px like the spike's `T_`.
- [ ] **Step 4: Run** `python tools/contenttest.py` — all OK; `python tools/ui_smoke.py` — OK, with new shots
  `room_<shape>` for the 10 shapes (a combat room built with that shape and off-centre doors, player inside); look
  at them and fix wall art if thin walls read badly.
- [ ] **Step 5: Commit** `Room shapes: subrooms, hallways and odd walls`.

### Task 3: Bot, co-op runs, notes

**Files:**
- Modify: `tools/autoplay.py` (only if the bot gets stuck on new shapes — e.g. its nav target uses `door_pos(...,
  inset=5)` already from Task 1), `game/changelog.py` (`0.17` entry: "More room shapes: subrooms, hallways and odd
  walls" and "Doors can sit anywhere along a wall"; English + Chinese), `game/lang/zh.json`
- Test: the autoplay runs below

- [ ] **Step 1: Run** `python tools/autoplay.py solo --minutes 4`, `python tools/autoplay.py coop --players 3
  --minutes 4`, `python tools/autoplay.py bosses` and `python tools/autoplay.py floor` — all ALL OK. If the bot gets
  stuck (no room progress for 60 s), fix its navigation, not the shapes, unless a shape breaks `layout_ok`'s promise.
- [ ] **Step 2:** changelog lines (English + Chinese), `python tools/i18n_extract.py`, zh entries.
- [ ] **Step 3: Run everything:** contenttest, ui_smoke (en + zh), splittest — all OK.
- [ ] **Step 4: Commit** `Room shapes and sliding doors: bot check, v0.17 notes`.
