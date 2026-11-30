# Floor visual overhaul Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Draw every floor map as its approved canvas design: room types, walls, props, floor details, baked light, themed water, pits, gates and boss rooms; the Void as islands; the Celestial on the final island; floor 3 renamed Streur Syndicate.

**Architecture:** A new package `game/floorart/` replaces `roomart.chunk_bg`. Per level it builds a plan once (prop blocks, wall decor, details, lights, boss dressing, each with a px rect) and each 320 px chunk draws the tiles under it plus every plan item that overlaps it. One theme module per floor supplies the drawing. Room types are picked in `mapgen` and synced on the zone row.

**Tech Stack:** Python 3, pygame-ce primitives only (no image files).

**Spec:** `docs/superpowers/specs/2026-12-01-floor-visual-overhaul-design.md` (canvas: https://claude.ai/artifact/3abinfcLijqbuzcnM3QhEf)

## Global Constraints

- Commit locally, never push. Stage only this plan's files with explicit `git add`; other sessions edit `game/content.py`, `tools/i18n_catalog.json` and others: never revert their changes.
- Never pickle network data; zones sync as plain JSON rows.
- `game/content.py` is LF. `game/lang/zh.json` is sorted, one key per line, CRLF; keys with numbers use `{0}` placeholders.
- No image files, no generated textures; pygame drawing only.
- No gameplay changes: no tile kinds, collision, spawns or balance change.
- Anything drawn solid blocks; anything walkable looks walkable. Props sit only on blocking tiles; floor details never look solid.
- Floors stay low in contrast so bullets, enemies and pickups pop. The Void has no purple outlines.
- Chunk build average under 8 ms per chunk (the render check measures it).
- Done = `python tools/maptest.py`, `tools/contenttest.py`, `tools/ui_smoke.py`, `tools/wallstest.py`, `tools/autoplay.py solo|coop|bosses` all print ALL OK (ui_smoke prints UI SMOKE OK).

## Review Focus

1. A co-op client builds the same room types and the same art as the host from the synced grid and zone rows (looks sync; plan seeded only from synced data).
2. Breaking a crate or a cracked wall redraws its chunk correctly, including a prop block that spans two chunks.
3. Zoomed all the way out on a fresh floor (~60 chunks at once) the first frame stays smooth: chunk build time.
4. Looped floors (loop >= 1) and `test_boss` floors get valid looks for every zone.
5. The Celestial's arena on a co-op client (`final_view`) draws the floor map, not a blank screen.

Each has a check in the owning task (the render check in Task 2 covers 2 and 3; Task 1 covers 1 and 4; Task 7 covers 5).

---

### Task 1: Room types on every zone

**Files:**
- Create: `game/floorart/__init__.py` (empty package marker for now), `game/floorart/looks.py`
- Modify: `game/tilemap.py` (Zone: `look`, row index 13), `game/mapgen.py` (assign looks at the end of `_build`)
- Test: `tools/maptest.py`

**Interfaces:**
- Produces: `looks.LOOKS: dict[int, dict]` per floor_idx 0..5 with keys `fight: list[str]`, `hall`, `outdoor`, `secret`, `boss`, `pylon`, `plain` (str each); `looks.pick_look(floor_idx: int, zone: Zone) -> str`; `looks.all_looks(floor_idx) -> set[str]`; `Zone.look: str` (default `"plain"`).
- Look names: F1 `classroom library cafeteria gym` / hall `hallway` / outdoor `schoolyard` / secret `closet` / boss `auditorium` / plain `hallway`. F2 `greathall armory dungeon` / `corridor` / `courtyard` / `cells` / `throne` / plain `greathall`. F3 `smugglers workshop mine cardroom` / `tunnel` / `grotto` / `stash` / `den` / plain `smugglers`. F4 `treasure pillars traps` / `passage` / `court` / `niche` / `sanctum` / plain `pillars`. F5 `islands monoliths crystals` / `bridge` / `islands` / `rift` / boss `final` / pylon `pylon` / plain `islands`. F6 `gallery salon orchestra` / `gallery` / `salon` / `cellar` / `ballroom` / plain `salon`.

- [ ] **Step 1: Write the failing checks** in `tools/maptest.py` (Task 1 section):
  - `looks_assigned`: for seeds 0..9, every floor 0..5, loop 0 and 1, plus `test_boss="celestial"` on floor 4: every zone's `look` is in `looks.all_looks(fi)`; hall zones get the hall look, the celestial boss zone gets `"final"`, pylon zones `"pylon"`, outdoor-style zones the outdoor look, secret zones the secret look; every floor has at least two different fight looks over 10 seeds.
  - `looks_sync`: `Zone.from_row(z.row()).look == z.look` for every zone of a generated floor, and a 13-item row (old form) loads with `look == "plain"`.
- [ ] **Step 2: Run** `python tools/maptest.py` — Expected: both FAIL (no `look`), all others OK.
- [ ] **Step 3: Implement** `looks.py`, `Zone.look` (+ row/from_row), and in `mapgen._build` after the furniture loop: `z.look = looks.pick_look(floor_idx, z)` for every zone. `pick_look` uses its own `random.Random(zone.id * 7919 + floor_idx * 131 + zone.rect.x)`, never the generator's rng (maps for a seed stay as they were).
- [ ] **Step 4: Run** `python tools/maptest.py` — Expected: ALL OK.
- [ ] **Step 5: Commit** `git add game/floorart/__init__.py game/floorart/looks.py game/tilemap.py game/mapgen.py tools/maptest.py` / "Room types on every zone of the floor map, synced with the zones".

### Task 2: The floorart renderer (plan + chunks), base theme, render check, screenshot tool

**Files:**
- Create: `game/floorart/common.py`, `game/floorart/plan.py`, `game/floorart/base.py`, `tools/floorshots.py`
- Modify: `game/floorart/__init__.py`, `game/world.py:226-227` (chunk_surface calls `floorart.draw_chunk`), `game/roomart.py` (chunk_bg removed; one-screen helpers stay)
- Test: `tools/maptest.py`

**Interfaces:**
- Produces:
  - `floorart.draw_chunk(world, lv, cx: int, cy: int, size: int) -> pygame.Surface` (same contract as old `chunk_bg`).
  - `floorart.theme_for(world) -> Theme` (floor_idx 0..5 -> that floor's theme; until Tasks 3-8 land every floor uses `base.Theme`).
  - `plan.Plan` built once per level and cached on `lv._art` (rebuilt when `lv._art.key != (id(lv), floor_idx)`): `items: list[Item]`, `Item(rect: Rect px, layer: int, draw: callable(surface, offset_xy))`; `blocks(lv) -> list[(Rect tiles, zone)]` groups 4-connected WALL tiles inside one zone into maximal rectangles; `lights: list[(x, y, radius, rgb)]`.
  - `base.Theme` methods (each theme subclasses): `floor(s, r, zone, tx, ty, rng)`, `wall(s, r, tx, ty, lv, rng)` (ring walls; gets neighbours to draw a face where FLOOR is below), `pit(s, r, zone, rng)`, `water(s, r, lv, tx, ty, rng)`, `bridge(s, r, across: bool)`, `crate(s, r, zone, rng)`, `crack(s, r)`, `gate(s, r)`, `stairs(s, r)`, `cover(s, rect, zone, rng)` (one prop block), `decor(zone, lv, rng) -> list[Item]` (wall decor, details, boss dressing), `lights(zone, lv, rng) -> list`, `ambient: tuple | None` (multiply colour for dark floors), `void_bg(s, r, tx, ty, rng)` (what is drawn outside rooms; default near-black).
  - `common`: `glow(radius, rgb) -> Surface` (cached radial gradient for BLEND_RGB_ADD), `shadow(s, rect, dx, dy, alpha)`, `shade(rgb, d)`, `jitter(rgb, rng, n)`, `rock_poly(rect, rng)`.
- Chunk order: void/background, floor tiles, water/bridges/pits, walls, plan items by layer (0 details, 1 props, 2 wall decor), crates/cracks/gates/stairs, then `ambient` multiply, then lights added.

- [ ] **Step 1: Write the failing checks** in `tools/maptest.py` (new section "Task 2: floor art"):
  - `chunks_render_all_floors`: for floors 0..5 (seed "art"), build every chunk of the map through `floorart.draw_chunk` with a stub world (`SimpleNamespace(floor_def=C.FLOORS[fi], floor_idx=fi, loop=0)`); no exception; returns 320x320 surfaces; average build time < 8 ms over all chunks of all floors.
  - `chunk_redraw_after_break`: on floor 2's map, find a CRATE; draw its chunk; set it to FLOOR (as `damage_tile` does) and redraw; the pixel at the crate's centre changes; a prop block spanning a chunk edge (find one, or skip with OK if none in 10 seeds) draws in both chunks (a pixel inside the block on each side differs from the plain floor colour).
  - `plan_is_deterministic`: two plans built from `TileMap.decode(m.encode())` + `zone_rows` reloads draw byte-identical chunks to the original (`pygame.image.tobytes`).
- [ ] **Step 2: Run** — Expected: the three FAIL (`game.floorart` has no `draw_chunk`).
- [ ] **Step 3: Implement** the package with `base.Theme` reproducing today's look (so the game looks the same until the floor tasks), wire `world.chunk_surface`, delete `roomart.chunk_bg`. Plan rng per zone: `random.Random(zone.id * 104729 + floor_idx * 977 + zone.rect.x)`; per tile: `random.Random(tx * 7919 + ty * 104729 + floor_idx * 977)` (synced data only).
- [ ] **Step 4: Implement `tools/floorshots.py`**: `python tools/floorshots.py <floor 1-6> [seed] [--zone look]` renders the whole map (or the first zone with that look, with a margin) to `tools/shots/floor<N>[_look].png` at 0.5 scale. `tools/shots/` is git-ignored (add to `.gitignore`).
- [ ] **Step 5: Run** `python tools/maptest.py` — Expected: ALL OK. Run `python tools/floorshots.py 1` and look at the PNG: it matches today's look.
- [ ] **Step 6: Commit** `git add game/floorart game/world.py game/roomart.py tools/maptest.py tools/floorshots.py .gitignore` / "Floor art renderer: a plan per level, themes per floor, render check and floor screenshots".

### Tasks 3-8: one floor theme each

Every floor task has the same shape. **Files:** create `game/floorart/f<N>.py` (class `Theme(base.Theme)`), register it in `floorart.theme_for`. **Test:** `chunks_render_all_floors` keeps passing (timing included), plus the task's own check below. Steps:

- [ ] **Step 1: Write the task's failing check** (listed per task) in `tools/maptest.py`.
- [ ] **Step 2: Run** `python tools/maptest.py` — Expected: that check FAILS, others OK.
- [ ] **Step 3: Implement the theme** from its canvas boards (direction, palette hexes, props, room mockups): floor per look, walls and wall decor, cover props by block shape per look, breakables, water + bridge, pit, gate, outdoor look, secret look, boss dressing, lights (+ ambient for floors 2 and 3).
- [ ] **Step 4: Run** `python tools/maptest.py` — Expected: ALL OK. Run `python tools/floorshots.py <N>` and `--zone` for each look; read every PNG and compare against the canvas boards; fix until it matches.
- [ ] **Step 5: Commit** `git add game/floorart/f<N>.py game/floorart/__init__.py tools/maptest.py` (+ the task's extra files) / "Floor <N> look: …".

The per-task check is `theme_<N>_used`: a chunk of floor N drawn with the floor's theme differs from `base.Theme` for every look of that floor (render the first zone of each look with both and compare bytes). Each task adds its floor to that check's list.

- **Task 3: Floor 1, the Classroom** (boards Main, Tiles, Props, RoomClassroom, RoomHallway, RoomSchoolyard, RoomBoss). Cream-over-sage walls with a dark cap; chalkboard on a classroom's top wall; windows on one side wall throwing dusk light; lockers along hallway walls. Cover: desk+chair (1x1), teacher's desk (3x1), bookshelf (library, long blocks), cafeteria table (long, cafeteria), vending machine (2x1 or 1x2), lockers (blocks touching a wall). Breaks: boxes, bins, chairs. Gym: maple with bell-red court lines. Auditorium: stage with red curtains and spotlight pools along the top, folding chair rows pushed to the sides (floor detail only).
- **Task 4: Floor 2, David's Domain castle** (F2Main, F2RoomHall, F2RoomThrone). Grey stone, flagstones, rushes; blue banners and torches on top walls; ambient cold blue, warm torch pools. Cover: armour (1x1), weapon racks, feast tables with benches (long). Breaks: hay, barrels. Water: moat + drawbridge. Courtyard: cobbles, well, hay, cart. Throne room: dais, throne, banner, crimson carpet, braziers.
- **Task 5: Floor 3, Streur Syndicate cave** (F3Main, F3RoomDocks, F3RoomLighthouse). Also: rename in `game/content.py` FLOORS[2] `name="Streur Syndicate"` (and its comments, the `ai_unique.py` section comment); `zh.json` keys `"Streur Syndicate"` and `"F{0} Streur Syndicate"` (keep the old Storm keys: old changelog notes use them). Rough rock walls drawn as irregular rock, pink tags on some wall faces, lantern strings over rooms (posts + wire + lamps as light), dark ambient. Cover: boulders, mine carts (with a track detail), scaffolding (long blocks). Breaks: loot crates, barrels. Water: black stream + rope bridges. Grotto: moss, mushrooms, skylight pool. Den: wooden platform with crate throne, gold piles, huge tag, poker table detail. Extra check `floor3_renamed`: `C.FLOORS[2]["name"] == "Streur Syndicate"` and `zh.json` has both new keys.
- **Task 6: Floor 4, Golden Vault temple** (F4Main, F4RoomHall, F4RoomVault). Sandstone with a turquoise band, idol niches on top walls, vines from cracks, sunshaft light (slanted bright quads). Cover: gold hoards, idols, carved pillars (square blocks). Breaks: chests, urns. Pits: sand pits. Water: turquoise pool + slab bridges. Court: grass, vines, still pool. Sanctum: sun disc on the top wall, mosaic ring, statues, braziers.
- **Task 7: Floor 5, the Void islands** (F5Main, F5RoomIslands, F5RoomPylon, F5RoomFinal). Outside rooms (VOID, and ring WALL tiles): starfield with faint nebula. Room floors: island stone; ring walls drawn as a jagged rocky lip with rounded outer corners, and below a room's bottom edge a jagged underside with hanging crystals painted into the void tiles. Halls: cyan light bridges. Cover: monoliths/obelisks; breaks: crystals, rubble. Pits: rifts. Pylon look: crack lines from the centre to four conduit crystals, rune ring (the Pylon object stands in the middle). Final look: same cracks into a rift inside a wide rune circle, dark spires. Drift stars: `floorart.f5.draw_drift(world, surf, off)` called from `world._draw_world` after the floor on the map for the void style, drawing ~60 slow stars only where the tile under them is outside every zone. Celestial: `celestial.draw_arena` draws `world.draw_floor(surf, off)` (then `world.update_sight` is not needed) instead of `sky()`/`floor()`; remove those two methods. Extra checks: `celestial_floor_is_map` (a run with `test_boss="celestial"` on floor 5, fight started, one `world.draw` with a stub surface calls `floorart.draw_chunk`, and also on a co-op client via the netsync client world path used by `ui_smoke`), `void_no_outline` (no ring-wall pixel of floor 5 equals edge pink `(255, 90, 200)`).
- **Task 8: Floor 6, the Ball Room** (F6Main, F6RoomGallery, F6RoomBallroom). Ivory/black marble checks, ruby runner in galleries, mahogany panels with gold trim, gold-framed portraits on walls, velvet curtains. Cover: grand piano, sofas, columns. Breaks: champagne tables, candelabras, music stands. Water: marble fountain channel + gold bridges. Cellar: racks and barrels. Ballroom: dance floor with gold rosette, chandelier light pools.

### Task 9: Notes, Chinese, full verification

**Files:** `game/changelog.py` (v0.17 lines), `game/lang/zh.json`.

- [ ] **Step 1:** Add v0.17 notes: every floor has a new look with its own room types, props, light and boss rooms; floor 3 is now the Streur Syndicate, a hideout cave; the Void is floating islands joined by bridges of light; the Celestial fights on the final island. Add each line's Chinese to `zh.json` (sorted, CRLF).
- [ ] **Step 2: Run** `python tools/contenttest.py`, `python tools/ui_smoke.py`, `python tools/wallstest.py`, `python tools/maptest.py` — Expected: ALL OK / UI SMOKE OK.
- [ ] **Step 3: Run** `python tools/autoplay.py solo`, `coop`, `bosses` (in the background) — Expected: ALL OK each.
- [ ] **Step 4: Commit** `git add game/changelog.py game/lang/zh.json docs/superpowers/specs/2026-12-01-floor-visual-overhaul-design.md docs/superpowers/plans/2026-12-01-floor-visual-overhaul.md` / "v0.17 notes for the new floor looks, with Chinese".
