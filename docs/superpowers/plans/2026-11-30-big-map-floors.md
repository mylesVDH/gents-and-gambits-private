# One Big Map Per Floor: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace subfloors of single-screen rooms with one continuous tile map per floor. On it, enemies patrol,
detect, chase and leash; there are 4 gated boss rooms, each dropping a Boss Key; and a 3-key exit leads to the next
floor.

**Architecture:**
- `game/tilemap.py` holds the floor: a tile grid, zones, collision and line-of-sight queries, and run-length encoding
  for the network.
- `game/mapgen.py` builds a floor's map.
- `Run` keeps one `Level` facade as `run.room`, so the ~70 `run.room.pickups` / `.interactables` uses keep working.
  Collision moves from scanning rect lists to `run.solids(rect)`.
- The `ROOM` global is the map bounds while roaming, and the arena's inner rect during a locked fight. The boss code
  stays unchanged.

**Tech Stack:** Python 3, pygame-ce. Tests are the project's own `tools/*.py` scripts, which print `ALL OK`.

**Spec:** `docs/superpowers/specs/2026-11-30-big-map-floors-design.md`

## Global Constraints

- Co-op is host-authoritative and syncs plain JSON. Never pickle.
- `game/content.py` is LF. `game/lang/zh.json` is sorted, one key per line, CRLF. Keys containing numbers use `{0}`
  placeholders.
- Another session edits `game/content.py` (`XP_GROWTH`), `game/discord_rpc.py` and `tools/contenttest.py`. Stage only
  our own hunks (`git diff` → filtered patch → `git apply --cached`). Never revert theirs. Touch `discord_rpc.py` only
  after their changes are committed.
- Commit locally, never push.
- `TILE = 40` px.
- Detection: 380 px (ranged AIs 460), needs line of sight. Leash: 700 px outside the home zone's rect. Awake radius:
  1.5 screens (1920 px) from any living player.
- Fight rooms per floor: `n0 + n1 + n2 - 17`, where `n_s = max(9, rooms) + s + loop + max(0, players - 2) // 2`.
- Specials per floor: 1 start, 4 boss rooms, 1 exit, 3 shops, 2 treasure rooms, 6 extras.
- Gate: everyone within 200 px opens it. It closes when everyone is inside, or after 15 s.
- Exit: 3 Boss Keys. All living players on `STAIRS`.
- `stage() = floor_idx * 3 + min(2, bosses_beaten_this_floor)`.
- Final checks: `python tools/contenttest.py`, `python tools/ui_smoke.py`, `python tools/wallstest.py`,
  `python tools/maptest.py`, `python tools/autoplay.py solo|coop|bosses` all print `ALL OK`.

## Review Focus

1. **A co-op player far from the team when the others reach a boss gate.** The gate must stay shut with "n/N", never
   lock someone outside, and never start the fight short-handed. Test: Task 5's `gate_waits_for_everyone`.
2. **A chasing enemy led into another room's enemies, or round a loop.** It must still go home after the 700 px
   leash and never stand frozen at the leash line. Test: Task 4's `leash_goes_home`, run from a spot behind a wall.
3. **A floor where an enemy carrying a weapon or key falls into a pit or is wiped by a pylon.** The carried reward
   still drops on solid floor. Test: Task 4's `carry_drops_on_floor`.
4. **Late floors in 4-player co-op (around 60 rooms).** Generation must finish under 2 s and snapshots stay small.
   Test: Task 2's `big_floor_fast` and Task 7's `snapshot_size`.
5. **A daily run.** The same seed must give the same map on every machine and attempt. Test: Task 2's
   `seed_is_deterministic`.

---

### Task 1: Tile map core

**Files:**
- Create: `game/tilemap.py`
- Create: `tools/maptest.py`. It's the runner for all map checks. It prints a table and `ALL OK` / `FAILURES`, in
  the style of `wallstest.py`.

**Interfaces (produces):**
- Constants: `TILE = 40`, and the tile kinds `VOID, FLOOR, WALL, PIT, GATE, STAIRS = 0, 1, 2, 3, 4, 5`.
- `class Zone`:
  - Constructor: `Zone(zid: int, kind: str, rect: pygame.Rect)`.
  - Fields:
    - `gates: list[tuple[int, int]]` (tile coordinates);
    - `gate_open: bool`, `gate_t: float`;
    - `reward: str | None`, `cleared: bool`, `seen: bool`, `visited: bool`;
    - `boss: str | None`, `beaten: bool`;
    - `doors_to: set[int]`.
  - `rect` is the zone's floor area in px. Kinds: start, combat, hall, boss, pylon, exit, shop, treasure, shrine,
    challenge, sacrifice, fountain, armory.
- `class TileMap`:
  - `TileMap(tw: int, th: int)`, with `grid: bytearray` and `zid: array('h')` (-1 = no zone);
    `zones: list[Zone]`; `rect: pygame.Rect` (px bounds).
  - Grid access: `get(tx, ty) -> int`, `set(tx, ty, kind)`, `kind_at(px: V) -> int`, `zone_at(px) -> Zone | None`.
  - `solid_tile(kind, walker=True) -> bool`. `WALL`, `VOID` and `GATE` are solid. `PIT` is solid only when
    `walker`.
  - `solids_near(rect, walker=True) -> list[pygame.Rect]`: solid tiles merged into horizontal runs. Cached per
    8×8-tile chunk, separately for walker and non-walker. `invalidate(tx, ty)` drops a chunk's cache (gates).
  - `line_clear(a: V, b: V) -> bool`: an Amanda–Woo grid walk; walls and gates block, pits don't.
  - `free_point(rect, margin, avoid=None, avoid_dist=0, rng=random) -> V`: a random point in `rect` whose tile and
    whose `margin` neighbourhood are walkable. It falls back to the nearest walkable tile centre.
  - Gates: `set_gate(zone, open_: bool)` writes `GATE` or `FLOOR` on the zone's gate tiles and invalidates them.
  - Network: `encode() -> str` (run-length encoding, `"<kind><count>"` pairs) and
    `TileMap.decode(tw, th, s) -> TileMap`. Zones go separately as `zone_rows() -> list` and
    `load_zones(rows)`.
  - Pathing: `flow(goals: list[V], window: pygame.Rect) -> FlowField`. `FlowField.dir(pos) -> V | None` is a BFS
    over walkable tiles inside the window, with 8-way steps and no corner cutting.

Steps:
- [ ] **Step 1: write the failing checks in `tools/maptest.py`.**
  - `solids_near_merges`: a 10×10 map with a wall row at ty=3 from tx=2..7 returns exactly one rect,
    `Rect(80,120,240,40)`, for a query that covers it.
  - `pit_walker_only`: a pit tile is in `solids_near(r, True)` and not in `solids_near(r, False)`.
  - `line_clear_blocks`: true across floor; false through one wall tile; true over a pit.
  - `rle_roundtrip`: a random 50×40 grid encodes and decodes to equal bytes.
  - `flow_goes_around`: in a U-shaped wall, `dir` at the bottom of the U points away from the goal behind the wall.
  - `free_point_never_solid`: 500 draws in a half-walled rect, none on a solid tile.
- [ ] **Step 2:** run `python tools/maptest.py`. Expected: ImportError / FAILURES.
- [ ] **Step 3:** implement `game/tilemap.py`.
- [ ] **Step 4:** run `python tools/maptest.py`. Expected: `ALL OK`.
- [ ] **Step 5:** commit `game/tilemap.py tools/maptest.py`, with the message "Tile map core: grid, zones, solids,
  line of sight, flow field, RLE".

### Task 2: Map generator and floor bosses

**Files:**
- Create: `game/mapgen.py`
- Modify: `game/content.py` (our hunk only). Add
  `FLOOR_BOSSES = {0: (["marcel", "mario"], [1]), 2: (["maikel", "arnoud", "mikamaid"], "guards")}`, or an
  equivalent table driving `floor_bosses`.
- Test: `tools/maptest.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `floor_bosses(floor_idx: int, rng) -> list[str]`, always 4 entries with no duplicates:
    - floor 0: marcel, mario + 2 from FLOORS[1]["bosses"];
    - floor 1: its 4;
    - floor 2: its 3 + 1 from `VAULT_GUARDS` not already in the list;
    - Vault: 3 from `VAULT_GUARDS` + "golden";
    - Void: "pylon", "pylon", "pylon", "celestial";
    - Ball Room: 4 from its list.
  - `room_counts(floor_def, loop, players) -> dict(combat=int, shop=3, treasure=2, extras=6)`.
  - `generate_level(floor_idx, floor_def, loop, players, rng, test_boss=None) -> TileMap`:
    - zones have kinds and rewards;
    - boss zones have `.boss`;
    - start zone is `zones[0]`;
    - furniture and pits are stamped;
    - gates are closed on boss, pylon, exit and challenge zones, and on the treasure zone when `floor_idx >= 1`
      (`zone.key_gate = True`);
    - the shrine gate is open;
    - `test_boss` makes the tiny start + hall + boss map.
  - Sizes come from `settings.room_size_for` / `boss_room_size_for`; celestial and pylon rooms use `BASE_ROOM`.
  - It also returns `level.spawn_point: V` (start zone centre) and `level.board_point: V`.

Steps:
- [ ] **Step 1: add the failing checks to `tools/maptest.py`.**
  - `floors_valid` runs 30 seeds × 6 floors × players 1..4. Every floor tile is reachable from the start with gates
    open, and the exit isn't reachable with gates shut. There are 4 boss-or-pylon zones with distinct non-pylon boss
    ids. Combat count equals `room_counts`, plus 3 shops, 2 treasure rooms and 6 extras. Each gated zone has exactly
    one gate run, with 5 walkable tiles outside it.
  - `big_floor_fast`: Ball Room, loop 1, 4 players generates in under 2.0 s.
  - `seed_is_deterministic`: two runs with `random.Random("x:0:3")` give the same `encode()` and the same zone rows.
  - `floor_bosses_rules`: floor 0's list contains marcel and mario; floor 2's has 1 guard; the Void is 3 pylons +
    celestial.
- [ ] **Step 2:** run. Expected: FAILURES.
- [ ] **Step 3: implement `game/mapgen.py`.**
  1. Rooms as tile rectangles with a size spread of ±30%.
  2. Scatter and separate them, with a 3-tile wall gap between rooms.
  3. Connect with a minimum spanning tree plus 15% extra edges, carved as L-shaped halls 3–5 tiles wide; halls are
     zones of kind "hall".
  4. Assign roles:
     - the start sits near an edge;
     - the exit is farthest from the start by path;
     - boss rooms are far from the start and spread by angle;
     - single-entrance rooms keep one hall;
     - specials prefer dead ends.
  5. Interior stamps: L, plus, inner wall, pillars, pit rooms, furniture blocks. They must never block a room's
     entrances; check with the BFS.
  6. Regenerate on any failed check, up to 50 tries.
- [ ] **Step 4:** run. Expected: `ALL OK`.
- [ ] **Step 5:** commit `game/mapgen.py`, `tools/maptest.py` and our hunk of `content.py`. Message: "Map generator:
  one tile map per floor with 4 bosses, exit, specials".

### Task 3: Run on the tile map (roaming, collision, camera; subfloors removed)

**Files:**
- Modify:
  - `game/run.py`: `start_floor`, `next_floor`, `stage`/`coef`, `update`, `place_board`, `free_spot`, `flow_dir`.
    Delete `move_alone`, `room_of` (it becomes `return self.room`), `_split`, `in_room`, `regroup`, `update_split`,
    `check_doors`, `door_touched`, `change_room`, `occupied_rooms`, trickle-for-combat, `generate_floor` use.
  - `game/world.py`: `self.sub` goes; `depth_text`, `portal_label`, `update_camera` (clamp to `ROOM_OUTER`, which is
    map bounds or the arena), `prebuild_next_room` (delete), `draw_doors` (delete).
  - `game/util.py`: `random_room_point(..., rect=None)` uses `rect or ROOM`.
  - Callers switch from `run.room.obstacles` to `run.solids(rect)`: `game/player.py:327,592,836`,
    `game/enemies.py:237,286` and the `random_room_point` calls, `game/entities.py:141` (bullets: per-sub-step
    `run.level.solid_tile(kind_at(pos), walker=False)`), `game/ai_unique.py` (`bounce_walls` also bounces off
    `run.solids`), `game/boss_moves.py:21,94,525`.
  - `game/dungeon.py`: delete it. `Room` survives only as `Room(99, 99, "final")` for Ali's arena; move that minimal
    class to `game/tilemap.py` as `ArenaRoom`.
  - `game/settings.py`: `set_room_rect(rect)` sets `ROOM` / `ROOM_OUTER` in place to any rect (`ROOM_OUTER` =
    `rect` inflated by `WALL`). `set_room_size` stays for Ali's arena.
- Test: `tools/maptest.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces:
  - `run.level: TileMap`.
  - `run.room`: a `Level` object (in `tilemap.py`) with `pickups: list`, `interactables: list`, and `kind`,
    `cleared`, `started` that forward to `run.arena` when set, else `kind="map"`, `cleared=True`. Plus `.obstacles`
    / `.pits` / `.blockers()` returning `solids_near(ROOM)`; these are only for arena-sized code paths.
  - `run.arena: Zone | None`.
  - `run.solids(rect, walker=True) -> list[Rect]`.
  - `run.area_rect(pos) -> Rect`: the arena's rect when locked, else the zone at `pos`, else a 600 px box.
  - `run.boss_keys: int` and `run.bosses_beaten: int` (both per floor).
  - `run.enter_arena(zone)` / `run.leave_arena()` call `set_room_rect`.

Steps:
- [ ] **Step 1: failing check in maptest.** `solo_walks_floor` makes a headless `Run` (as `contenttest.fresh_fight`
  does), drives the player 600 px into a wall for 120 frames, and asserts:
  - the player's centre is never on a solid tile;
  - `run.room.kind == "map"`;
  - `ROOM == run.level.rect`;
  - `run.stage() == 0`, and `run.stage() == 1` after `run.bosses_beaten = 1`.
- [ ] **Step 2:** run. Expected: FAILURES.
- [ ] **Step 3:** implement the changes listed under Files. In `start_floor`:
  1. Seed per floor: `f"{seed}:{loop}:{floor_idx}"`.
  2. `generate_level(...)`.
  3. Players at `spawn_point`.
  4. The quest board at `board_point` on every floor.
  5. The banner `"Floor N"` + `"Keys 0/3"`.
- [ ] **Step 4:** run maptest and `python tools/contenttest.py` (it may fail only on the subfloor and door checks;
  Task 8 rewrites those). Expected: maptest `ALL OK`.
- [ ] **Step 5:** commit: "Run plays on one tile map per floor; subfloors, doors and room splitting removed".

### Task 4: Enemies placed at floor start: patrol, detect, chase, leash, sleep, carried rewards

**Files:**
- Modify:
  - `game/run.py`: `spawn_room(zone)`, built from `spawn_wave`'s pick loop with budget = `waves × wave_budget()`
    and the old waves table, with no alive cap. Plus `kill_enemy` drops, `zone_cleared(zone)` (the per-room part of
    `clear_room`), and the update loop skipping asleep enemies and far bullets (> 2 screens from every player).
  - `game/enemies.py`: `Enemy.home: Zone`, `Enemy.mode` in `"asleep" | "patrol" | "alert" | "return"`,
    `Enemy.carry`, `Enemy.drop_share`, and `Enemy.woken` (stats rolled at first wake through
    `apply_depth_scaling(run)`, factored out of `__init__`). Plus `update_mode(dt, run)`, called before `think`.
  - `game/content.py`: optional `detect` / `leash` in `ENEMIES` (no entries needed; defaults in code).
- Test: `tools/maptest.py`

**Interfaces:**
- Consumes: Task 3 (`run.level`, `run.solids`, `area_rect`).
- Produces:
  - `run.spawn_room(zone) -> list[Enemy]`.
  - `Enemy.update_mode(dt, run)`, with `DETECT = 380`, `DETECT_RANGED = 460`, `LEASH = 700` (in `enemies.py`).
  - `RANGED_AI = {"shooter", "spreader", "sniper", "ring", "turret", "bomber", "poisoner", "healer", "summoner"}`.
  - `run.zone_cleared(zone)`.

Steps:
- [ ] **Step 1: failing checks.**
  - `rooms_filled`: after `start_floor` on floor 0, the sum over combat zones of the enemies' costs is ≥ 0.85 ×
    `waves_min × wave_budget` for each zone. No enemy is outside its home zone or on a solid tile.
  - `patrol_stays_home`: one enemy, no player within 2000 px, ticked 20 s with the player moved within the awake
    radius but out of detection. It's always inside `home.rect`, and `mode == "patrol"`.
  - `detect_needs_sight`: a player 300 px away behind a wall keeps the enemy in patrol; in the open it's alert.
  - `room_alerts_together`: alerting one enemy makes the other awake enemies of its zone alert.
  - `leash_goes_home`: an alert enemy is dragged (player teleported) 900 px out of its zone, starting from behind a
    wall. Within 15 s it's back inside `home.rect` in `"patrol"`, and its HP is unchanged.
  - `asleep_far`: an enemy 3000 px away doesn't move in 60 frames.
  - `carry_drops_on_floor`: the carrier is killed while standing over a pit tile. The weapon pedestal or pickup
    lands on a walkable tile within 200 px.
  - `shares_sum`: a gold room's coin drops summed over its enemies equal the old reward amount
    (`5 + floor_idx * 2` coins of 5).
- [ ] **Step 2:** run. Expected: FAILURES.
- [ ] **Step 3: implement.**
  - **Patrol:** pick `level.free_point(home.rect, 40)`, walk at 60% speed using `run.level.flow` on a small window,
    pause 0.5–2 s.
  - **Alert:** when a player is within the detect range with `line_clear`, or after being hit.
  - **Return:** when the enemy is outside `home.rect.inflate(2*LEASH, 2*LEASH)`; it uses the home zone's cached flow
    field (`level.home_flow(zone)`) until inside `home.rect`.
  - **Carried rewards:** the carrier is the highest-cost enemy, elites first. Carried items glow in `draw` (gold
    ring).
  - **Room clear:** when the last enemy of a zone dies, call `zone_cleared`, which does the essence, Mercy, Essence
    Heart, Interest, Standard and Lunchbox bits, plus the 4% locked chest at the death spot.
  - **`run.enter_zone(p, zone)`:** called when a player's zone changes. On the first visit to a non-hall zone it
    runs Thermos / Packed Lunch, `runlog.room_enter`, and populates specials (`populate`, centred on the zone). It
    recharges the Umbrella for that player. Also add a check, `thermos_on_new_room`: walking into an unvisited room
    heals 3 per Thermos stack, and walking into a hall doesn't.
- [ ] **Step 4:** run maptest and `python tools/wallstest.py` (it's rewritten in Task 8; run it anyway to see
  nothing crashes). Expected: maptest `ALL OK`.
- [ ] **Step 5:** commit: "Enemies live in their rooms: patrol, detect, chase, leash home, sleep when far, carry the
  room's reward".

### Task 5: Gates, bosses, Boss Keys, exit, special floors, challenge and dealer, quests

**Files:**
- Modify:
  - `game/run.py`:
    - `update_gates(dt)`: the gather rule, open, lock when all inside, re-close after 15 s;
    - `start_boss(zone)` (boss id from `zone.boss`; pylon / celestial / ali as now);
    - `clear_room`'s boss branch becomes `boss_beaten(zone)`: key, banner `"BOSS KEY {0}/3"`, rewards, boss items
      only when `bosses_beaten in (3, 4)`, `leave_arena`;
    - `update_exit()`: opens with `boss_keys >= 3`, then "{0}/{1} on the stairs", then `next_floor()` or
      `start_final()` on the Ball Room;
    - the challenge room: `start_trickle` inside the arena, unchanged;
    - `start_dealer_fight` locks the shrine zone;
    - `stage_boss` deleted; `boss_order` deleted.
  - `game/quests.py`: `subfloor_end` → `floor_end`, sent from `next_floor`. Speedrunner: its text, plus a clock reset
    at floor start and on each boss beaten (`run.boss_clock`).
  - `game/entities.py`: delete `Portal` usage; `Pylon` unchanged.
- Test: `tools/maptest.py`

**Interfaces:**
- Consumes: Tasks 3–4.
- Produces: `run.update_gates(dt)`, `run.boss_beaten(zone)`, `run.update_exit()`, and the quest event
  `"floor_end"`.

Steps:
- [ ] **Step 1: failing checks.**
  - `gate_waits_for_everyone`: 3 players, 2 at a boss gate, 1 far away. The gate stays closed for 5 s and the
    toast shows "2/3". All 3 arrive and the gate opens. 2 go in and 1 stays out: no lock. After 15 s the gate is
    closed again and nobody is inside the arena. All in: it locks, `run.arena` is set, and `ROOM` is the arena.
  - `key_flow`: forcing 3 `boss_beaten` gives `boss_keys == 3`, and the exit gate tiles are `FLOOR`. All players
    on `STAIRS` → `floor_idx` +1, the keys reset to 0, and HP is healed by 25%.
  - `boss_items_3rd_4th`: the 1st and 2nd boss leave no item pedestals; the 3rd leaves one per player.
  - `ballroom_exit_is_ali`: on floor 5 with 3 keys, the stairs lead to `run.final` (an `AliEngine`).
  - `void_pylons_give_keys`: a pylon awakened → `boss_keys` +1.
- [ ] **Step 2:** run. Expected: FAILURES.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** run maptest, then `python tools/autoplay.py bosses`. Expected: `ALL OK` for both. `bosses` uses
  `test_boss`.
- [ ] **Step 5:** commit: "Boss gates, Boss Keys and the 3-key exit; Void pylons and Ali behind the exits".

### Task 6: Drawing: chunked floor, gates, fog, minimap, M map, HUD texts

**Files:**
- Modify:
  - `game/world.py`: `room_bg` → `chunk_surface(cx, cy)` (512 px chunks, LRU of 40, at most 2 built per frame).
    `draw_world` blits the visible chunks. Gate and stairs draw with the "n/N" / "{0}/3" labels. The start-floor
    controls text is drawn into the start zone's chunk.
  - `game/roomart.py`: tile-based `draw_wall_tiles(s, level, chunk_rect, fd)`, `draw_pit_tiles`, and furniture via
    `draw_obstacle` on furniture runs.
  - `game/voidart.py`, `game/ballroomart.py`: palette-only chunk variants (`chunk_bg(world, level, rect)`); the
    detailed art waits for project 2.
  - `game/ui.py`: `draw_minimap` (a 40×30-tile window from `seen`), `draw_map_screen` (the whole seen map with
    icons, plus `Boss Keys {0}/3`), `_known` (deleted). The HUD depth bar becomes 6 floor steps with keys.
  - Texts that mention subfloors: `game/scenes.py:628-667`, `game/lobby.py` floor blurbs, `game/hints.py`,
    `game/ui.py:207-211,524`.
  - `game/tilemap.py`: `seen: bytearray` per tile and `reveal(pos, radius_tiles=9)` with line of sight, called by
    `Run.update` every 0.2 s per player.
  - **Zoom (added by the user mid-build):** the mouse wheel zooms the map view in and out while playing (0.6× to
    1.4×, in steps, smoothed). The world is drawn to an offscreen surface sized `VIEW / zoom` and scaled to the view.
    Mouse aim is converted screen → world through the zoom. The M screen keeps its wheel for scrolling. Zoom is per
    machine (not synced), and resets to 1× in Ali's arena.
  - **Hidden rooms (added by the user mid-build):** the world view is drawn through the fog. Never-seen tiles are
    black. Seen tiles outside the local player's current sight are dimmed. Enemies, pickups and bullets on tiles out
    of sight aren't drawn. Current sight is the tiles within 1000 px with line of sight from the local player (raycast
    every 0.15 s), plus the whole zone they stand in.
- Test: `tools/ui_smoke.py`. Add `hidden_behind_walls`: an enemy in another room behind a wall isn't in the draw list,
  and its tiles are dimmed or black. Add `zoom_aims_right`: at zoom 0.6, a click at the screen point of an enemy aims at that
  enemy's world position (within 4 px). The wheel changes `World.zoom` in steps and keeps it within [0.6, 1.4].

**Interfaces:**
- Consumes: Tasks 1–5.
- Produces: `World.chunk_surface`, `TileMap.reveal`, `TileMap.seen`, `World.zoom`,
  `World.screen_to_world(pos) -> V`.

Steps:
- [ ] **Step 1: failing checks in `ui_smoke.py`.**
  - `map_screen_draws`: on a generated floor, `draw_map_screen` and `draw_minimap` run without errors, and the
    minimap shows the start room's pixels in a non-background colour.
  - `gate_label`: rendering at a boss gate with 1 of 2 players puts the text "1/2" in the toast list.
  - `exit_label`: an exit drawn with 2 keys contains the "2/3" label.
  - `no_subfloor_text`: `run.depth_text()` has no "Sub" in it.
- [ ] **Step 2:** run. Expected: FAILURES.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** run `python tools/ui_smoke.py`. Expected: `ALL OK`. Also run `python tools/autoplay.py solo
  --minutes 1 --shots <scratchpad>` and look at the screenshots.
- [ ] **Step 5:** commit: "Draw the big map in chunks; fog-of-war minimap and map screen; floor-and-keys HUD".

### Task 7: Co-op on the big map

**Files:**
- Modify:
  - `game/netsync.py`:
    - `floor_msg`: `{"t": "floor", "fl", "lp", "tw", "th", "grid": encode(), "zones": zone_rows(), "keys"}`;
    - `common_snapshot` minus the per-area lists;
    - `client_snapshot(run, common, p)` adds enemies, bullets, hazards, beams, pickups and interactables within
      1.5 screens of `p` (it replaces `room_snapshot`);
    - zone states as `[[zid, cleared, seen, gate_open, beaten]]`, plus `"bk": boss_keys`;
    - the client world rebuilds `level` from the floor message and applies the zone states (`set_gate` on
      change).
  - `game/scenes.py`: the host sends `client_snapshot` per client.
  - The client's `room_of` / `room_key` paths are deleted.
- Test: `tools/maptest.py` and `python tools/autoplay.py coop`.

**Interfaces:**
- Consumes: Tasks 1–6.
- Produces: `netsync.client_snapshot(run, common, player) -> dict`.

Steps:
- [ ] **Step 1: failing checks.**
  - `floor_msg_roundtrip`: `json.dumps(floor_msg(run))` → the client world gives the same `encode()` and the same
    zone kinds.
  - `snapshot_size`: Ball Room with 4 players: each `json.dumps(client_snapshot)` is under 40 KB.
- [ ] **Step 2:** run. Expected: FAILURES.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** run maptest and `python tools/autoplay.py coop`. Expected: `ALL OK` for both.
- [ ] **Step 5:** commit: "Co-op: the floor map is sent once; each client gets what's near them".

### Task 8: Bot, test tools, changelog

**Files:**
- Modify:
  - `tools/autoplay.py`:
    - `Bot.choose_goal(w)`: the nearest unseen zone; else, while keys < 3, the nearest unbeaten boss or pylon gate;
      else the exit stairs;
    - `Bot.nav` uses `w.level.flow([goal], window)`;
    - `door_point`, `choose_door` and the subfloor prints are deleted (the depth prints `F{n} keys {k}`).
  - `tools/wallstest.py`: generate floors 0–5. Knock every enemy type into the nearest tile wall run of a combat
    zone. Add the `random_room_point(rect=zone)` check. Same rules as before.
  - `tools/contenttest.py`: rewrite the subfloor, door and room-shape checks for the map, staging only our hunks.
  - `game/changelog.py`: v0.17 lines. `game/lang/zh.json`: Chinese for each line, keys sorted, CRLF.
- Test: all tools.

Steps:
- [ ] **Step 1:** update the tools. Run `python tools/wallstest.py`, `python tools/contenttest.py` and
  `python tools/ui_smoke.py`. Expected: `ALL OK` each.
- [ ] **Step 2:** run `python tools/autoplay.py solo`, `python tools/autoplay.py coop` and
  `python tools/autoplay.py bosses` (in the background; they take minutes). Expected: `ALL OK` each, with the solo
  bots reaching F2 or deeper.
- [ ] **Step 3:** changelog lines. "One big map per floor", "no subfloors", "4 bosses each drop a Boss Key, 3 keys
  open the exit", "enemies patrol their room, spot you and chase, then go home", "room rewards are dropped by the
  room's enemies", "fog-of-war map". Add the zh entries, checked by `contenttest`'s i18n check.
- [ ] **Step 4:** if the Discord session has committed `game/discord_rpc.py`, swap its subfloor text for
  floor + keys. Otherwise leave it, and say so in the report.
- [ ] **Step 5:** commit: "v0.17 notes for the big-map floors; tools updated".

### Task 9 (added by the user mid-build): outdoor areas, water and bridges, secret tunnels, breakable props

**Files:** `game/tilemap.py`, `game/mapgen.py`, `game/roomart.py`, `game/run.py`, `game/entities.py`,
`game/netsync.py`, `game/ui.py`, `tools/maptest.py`, `tools/autoplay.py`

**Decisions (builder's calls; the user gave the direction):**
- **New tile kinds:**
  - `WATER = 6`: blocks walking, not bullets or sight.
  - `BRIDGE = 7`: walkable, drawn as planks.
  - `CRATE = 8`: blocks walking and bullets, not sight; breakable.
  - `CRACK = 9`: a cracked wall. It blocks walking, bullets and sight, and is breakable.
- **`Zone.style`:** "indoor" | "outdoor".
  - Outdoor rooms have grass floors, trees or rocks for furniture, and hedges on the walls around them.
  - Outdoor appears on floors 1–4 only.
- **Combat-room variants, rolled per room:**
  - outdoor: about 25%, floors 1–4; sometimes with a pond;
  - river with 1–2 bridges: about 15%; not in the Void;
  - crates: about 35%.
  - Every room stays connected (the existing check).
- **Breakable tiles:** player bullets and explosions damage `CRATE` / `CRACK` tiles (`run.damage_tile`).
  - Crate: 30 HP. Drops a coin 30% of the time, a heart 4%.
  - Crack: 60 HP.
  - A broken tile becomes `FLOOR` and goes on `level.changes`, which co-op snapshots send as `"tc"`.
- **Secret rooms:** one per floor, a small treasure room of kind "secret". It hangs off a combat room through a hall
  whose end at the combat room is a row of `CRACK` tiles. It's hidden by the fog until found. Inside: a free chest,
  coins and an XP share. Bots don't aim for it.
- **Map colours:** water blue, bridges brown, crates dark brown. Cracks look like walls on the map.

**Checks (maptest):** `water_blocks_walk_not_shots`, `crates_break`, `secret_room_behind_crack`,
`variants_present`, `tile_changes_sync`. Plus `floors_valid` treats cracks as openable.
