# One big map per floor: design

Project 1 of 2. Project 2, a visual overhaul of every floor, comes after this one and gets its own design.

## Why

Today each floor has 3 subfloors. Each subfloor is a tree of single-screen rooms joined by doors, and every door is a
fade to the next room. The user wants a floor to be one place you walk through, with nothing between areas: enemies
that live in their rooms, notice you and chase you, and a floor goal you can tackle in your own order (beat bosses,
collect keys, open the exit).

## What the player gets

- **One map per floor, with no loading zones.** The camera follows you across the whole floor. Rooms are areas of the
  map, joined by open gaps and hallways. There are no doors, except boss gates and the exit gate.
- **No subfloors.** A run is 6 floors, so 6 maps. Each map holds what a floor's 3 old subfloors held together: the
  same number of fight rooms, shops, treasure rooms and extras. That's about 30 rooms on floor 1 and about 51 in the
  Ball Room (see "How much is on a floor"). A floor takes about as long as its 3 subfloors did, so the gold, XP and
  shop balance holds.
- **Every enemy is placed when the floor is made.** Each enemy belongs to a room (its home) and patrols it.
  - Each enemy has a detection range. If a player comes within it and the enemy can see them, the enemy chases.
  - When one enemy in a room spots you, the rest of that room joins in.
  - A chasing enemy follows you out of its room for a set distance (the leash), then gives up and walks home, back
    to patrolling.
  - Enemies don't respawn.
- **The room reward is spread over the enemies' drops.** Nothing pops out when a room is empty.
  - Amounts (gold, hearts, essence, XP) are split across the room's enemies, so every kill drops a share.
  - A single thing (a weapon, a small key, a blank) is carried by the room's toughest enemy, an elite if there is
    one. That enemy glows, and drops it when it dies.
- **4 bosses per floor.** Each boss sits in a boss room with one gate.
  - The gate stands open: you walk in freely. In the room stands a **boss altar**. Pressing it (E) with every living
    player near it shuts the gate and starts the fight; the gate stays shut until the boss is dead. *(Changed by the
    user during the build; it replaced "the whole team gathers at the gate".)*
  - Each boss drops one **Boss Key**. Boss Keys belong to the team; they're not the small keys that open treasure
    rooms.
- **The exit opens with 3 Boss Keys.** It's a gated room on the far side of the map from the start, and its gate shows
  the team's keys ("2/3").
  - With 3 keys the gate opens. Everyone stepping onto the stairs inside takes the team to the next floor.
  - The 4th boss is optional.
- **Special rooms stay, as many per floor as now:** 3 shops, 2 treasure rooms (locked with a small key from floor 2)
  and 6 extras. Extras are rolled 2 at a time from shrine, challenge, altar, fountain and armory, like the old 2 per
  subfloor, so a type can show up twice. Shops and the other calm rooms have no enemies.

### How much is on a floor

The old floor had 3 subfloors of `n_s = max(9, rooms) + s + loop + max(0, players - 2) // 2` rooms (s = 0, 1, 2),
and 17 of those were not fights: 3 starts, 3 bosses, 3 shops, 2 treasure rooms, 6 extras. The new map keeps every
fight room and every special:

- fight rooms = `n_0 + n_1 + n_2 - 17`: floor 1 → 13, Ball Room → 34 (solo, no loop);
- plus 1 start, 4 boss rooms, 1 exit, 3 shops, 2 treasure rooms, 6 extras = 17;
- total = `n_0 + n_1 + n_2`: about 30 on floor 1 → about 51 in the Ball Room. Each loop adds 3, and every 2 players
  past the second add 3.
  - The challenge room has a gate like a boss room. It locks when you go in and sends elites until it's done, as it
    does today.
- **The map (M) and the minimap** start hidden and fill in as you explore. Boss rooms, the exit and special rooms get
  their icon once seen.

### Which bosses

| Floor | 4 bosses |
|---|---|
| 1 The Classroom | Marcel, Mario + 2 rolled from floor 2's list (Ginkel, Shalileh, Blaas, Van Meow) |
| 2 David's Domain | Ginkel, Shalileh, Blaas, Van Meow |
| 3 Streur Storm | Maikel, Arnoud, Mika Maid + 1 rolled from `VAULT_GUARDS` not already on this floor |
| 4 The Golden Vault | 3 rolled from `VAULT_GUARDS` + Golden Arnoud |
| 5 The Void | 3 pylon rooms + The Celestial. A pylon room counts as a boss: charge it, survive, get a key |
| 6 The Ball Room | 4 rolled from its list. Its exit opens Ali's final fight instead of a next floor |

- A borrowed boss is rolled so that no boss appears twice on one floor.
- After Ali: the win screen or the next loop, as today.
- Ali's arena stays a separate one-screen arena (the existing `start_final`). Going through the Ball Room exit is a
  floor change like any other exit.

### What else changes

- **Gone:** subfloors (`SUBFLOORS`, `run.sub`, "Sub 2 of 3", the "Descend to Sub..." portal label), the portal, door
  transitions, wave trickles, co-op room splitting.
- **Using the exit** gives everything the old floor change gave: 25% heal, +5 essence, blanks refilled, downed
  players back up.
- **The quest board** stands in each floor's start room. It's a claim-and-take board, as after a last boss today.
  Quests are paid at the next board, so effectively once per floor, as now.
- **Boss rewards:**
  - Every boss gives what non-final bosses give today: a level share of XP, essence, hearts and its Boss Key.
  - Boss items (the old once-a-floor reward) drop from the 3rd and the 4th boss beaten on a floor. So the optional
    4th boss pays an extra boss item. *(Builder's call; it keeps the minimum at 6 boss items a run, as today.)*
- **Difficulty still steps up within a floor:** `coef` uses `stage = floor_idx * 3 + min(2, bosses beaten this floor)`
  instead of the subfloor. An enemy's HP and damage are fixed the first time it wakes, so rooms you reach later in a
  floor are harder, just like later subfloors were.
- **Room fullness:** each combat room's enemy budget is what its old trickle spent: `waves × wave_budget()`, with
  today's waves-per-room table. That budget is spent on enemies at floor build instead of over time.
  - The alive cap (`alive_cap`) no longer applies: everyone is placed up front.
  - What limits a fight is how many rooms you pull at once.
- **Quests:**
  - "Clean Sweep" / "Rush Hour" fire on `floor_end` instead of `subfloor_end`. Their check is "every combat room
    empty when the exit is used".
  - "Speedrunner" becomes "Reach a new boss room within {0} seconds of the floor starting or of the last boss dying".
    The target stays 150 for now; retune after playtests.
- **Texts** that mention subfloors (lobby floor blurbs, hints, the results screen "Reached X, subfloor Y", the HUD's
  depth bar, the Discord status, `depth_text`) move to floors plus "Keys 2/3".
- **Discord status** (`discord_rpc.py`) is being edited by another session right now. Its subfloor line changes after
  that session has committed.
- **Saves:** `meta.last_run` / daily records keep a `sub` field. It becomes the number of keys held, so old saves
  still load.

## Constraints

- pygame-ce, 60 fps on the user's machines, solo and co-op (host plus up to 3 clients).
- Co-op is host-authoritative and syncs plain JSON. Never pickle.
- `game/content.py` is LF. `game/lang/zh.json` is sorted, one key per line, CRLF, and uses `{0}` placeholders for
  numbers.
- Another session is tuning `XP_GROWTH` in `game/content.py`. Stage only our own hunks.
- These must print ALL OK at the end: `tools/contenttest.py`, `tools/ui_smoke.py`, `tools/wallstest.py`,
  `tools/autoplay.py solo|coop|bosses`.
- The v0.17 changelog in `game/changelog.py` gets lines for this, with Chinese in `zh.json`.

## Approaches considered

- **A. One big space with rooms as areas inside it.** Reuse the room shapes and the rect obstacles in one huge
  "room".
  - Cheapest. But it keeps the rect-list model (every collision scans a list of rects), which doesn't scale to a
    whole floor.
- **B. Separate rooms stitched together**, with hand-off at room boundaries.
  - Keeps the most code, but chasing across rooms and bullets crossing boundaries are exactly what it handles badly.
- **C. A tile map built from scratch.** ← **The user picked C.**
  - The floor is a grid of tiles: walls, floor, pits, gates. Collision, line of sight, pathfinding, fog of war and
    drawing all read the grid directly.
  - It's the biggest job, but every system it touches gets simpler and faster on a big map. It's also the best base
    for project 2's visual overhaul, which can theme tiles and rooms.

## Design

### Tile map (`game/tilemap.py`, new)

- `TILE = 40` px. `TileMap(w, h)` holds a `bytearray` grid.
  - Tile kinds: `VOID` (outside the map, solid), `FLOOR`, `WALL`, `PIT` (blocks walkers, not bullets), `GATE` (solid
    while closed), `STAIRS` (the exit).
  - Helpers: `kind_at(px)`, `solid_at(px, walker=True)`, `tiles_in(rect)`.
- **`solids_near(rect, walker=True)`:** the wall, gate and pit tiles overlapping a rect, merged into a few
  `pygame.Rect`s per row and cached per tile chunk. This is what replaces scanning `room.obstacles`.
  `circle_rect_resolve` keeps working on what it returns.
- **`line_clear(a, b)`:** a grid walk for line of sight. Bullets hit walls with a tile lookup per sub-step.
- **Zones:** `Zone` objects describe each area.
  - Fields: `id`, `kind` (start, combat, hall, boss, exit, shop, treasure, shrine, challenge, sacrifice, fountain,
    armory), `rect` in px, the `gates` (tile coordinates) belonging to it, `reward`, `cleared`, `seen`, and per-kind
    state.
  - `zone_at(px)` comes from a per-tile zone-id grid.
  - Halls are zones too, so every floor tile belongs to exactly one zone.
- **Furniture** (desks, pillars, crates) is `WALL` tiles stamped inside rooms. Pits are `PIT` tiles. Both are drawn
  by the floor art.
- Interior variety comes from tile stamps:
  - room outlines: rectangles, L-shapes, plus-shapes, rooms with an inner wall, pillar rooms, pit rooms;
  - furniture layouts.
  - The 21 rect shapes in `dungeon.py` are retired. Their ideas can be re-made as stamps.
- **Doors and gates:**
  - Combat rooms have no doors, only 2–4 tile-wide gaps.
  - Boss rooms, the exit and the challenge room each have exactly one entrance, filled with `GATE` tiles while shut.
  - The treasure room's entrance is a gate opened with a small key (floor 2 onwards), like today's locked door.

### Map generation (`game/mapgen.py`, new; replaces `generate_floor`)

1. **Pick room count and sizes.**
   - Count: from "How much is on a floor".
   - Room sizes are in tiles. Combat rooms use today's room sizes for that floor (`room_size_for`), varied ±30%.
   - Boss rooms are `boss_room_size_for`. The Celestial's arena and the pylon rooms are `BASE_ROOM`, because her
     fight is laid out for one screen.
2. **Place rooms** on a large grid by scattering and separating, with a minimum gap of 3 tiles of wall between rooms.
3. **Connect the rooms.**
   - Build a minimum spanning tree over the room centres, then add about 15% extra edges for loops.
   - Carve each edge as a hallway 3–5 tiles wide, bending once (an L shape).
4. **Assign roles.**
   - Start: one room near an edge.
   - Exit: the room farthest from the start by path.
   - Boss rooms: 4 rooms far from the start and from each other, spread out by angle around the start where
     possible.
   - Boss rooms, the exit and the challenge room are each re-carved to have exactly one entrance. A room that would
     have more connections is joined to the graph by a single hallway.
   - Specials (counts under "How much is on a floor"). Prefer dead ends; then rooms that are not on the start → exit
     path.
   - The shrine also gets a single entrance with an open gate. It only closes during a Blackjack Dealer fight, so the
     dealer has an arena.
   - Everything else is a combat room.
5. **Rewards:** each combat room rolls a reward from `REWARD_WEIGHTS`, as today.
6. **Validate**, and regenerate if any check fails:
   - every floor tile can be reached from the start (gates counted as open);
   - the exit can't be reached without passing a gate;
   - each boss gate has 5 free tiles in front of it, so the team can gather.
7. **Daily runs:** the existing seed is used per floor (`f"{seed}:{loop}:{floor_idx}"`).

### Run flow (`game/run.py`)

- `run.level` (`TileMap` plus zones) replaces `run.rooms` / `run.room`.
  - For the ~70 call sites that read `run.room.pickups` / `.interactables`, `run.room` becomes a thin `Level` facade
    with one `pickups` and one `interactables` list for the whole floor.
  - Code that needs "my area" asks `run.level.zone_at(pos)`.
- **The `ROOM` global** (mutated in place by `set_room_size`, read by `keep_in_room`, `random_room_point` and the
  boss code) is set like this:
  - while roaming: the whole map's bounds;
  - during a boss, pylon or challenge fight: the arena's inner rect. The boss code (`boss_moves.py`, `celestial.py`,
    `void_enemies.py`, `ai_unique.py`, `finalboss.py`) uses `ROOM` as "the arena", so it keeps working unchanged.
  - `random_room_point` gets an optional `rect`. Enemy teleports pass their home zone's rect.
- **Start of a floor** (`start_floor`):
  1. Generate the map.
  2. Place every combat room's enemies (`spawn_room(zone)`, from today's `spawn_wave` logic, without the trickle).
  3. Mark the carriers.
  4. Put the players in the start room and the quest board there.
- **Enemy states.** A layer around the existing AI (`enemies.py`):
  - `asleep`: more than about 1.5 screens from every player. Not updated, not synced.
  - `patrol`: walks between random points of its home zone at 60% speed, with short pauses.
  - `alert`: the existing AI, unchanged, with the target chosen among the players it can see.
  - `return`: walks home along the zone's flow field. It can't re-aggro until it's back inside its zone. It keeps
    its HP.
  - **Detection range:** 380 px by default (ranged AIs 460), with line of sight needed. Set per enemy as an optional
    `detect` field in `ENEMIES`.
  - **Leash:** 700 px outside the home zone's rect (optional `leash` field). An enemy hit by a player becomes `alert`
    even when out of sight.
  - When a room's enemy turns `alert`, every awake enemy of that zone turns `alert` too.
  - An enemy's stats (coef, floor multipliers) are rolled the first time it leaves `asleep`.
- **Pathfinding:**
  - The tile grid replaces `DistanceField`. A flow field toward the players is rebuilt about 3× a second, limited to
    a window of about 60×40 tiles around the players.
  - Each zone has a cached flow field to its own centre, built the first time something needs to walk home.
  - `flow_dir` reads these fields.
  - `Enemy._leave_walls` and sub-stepping keep working against `solids_near`.
- **Drops:** at floor build the room's reward is split.
  - Amounts go to `e.drop_share`, one entry per enemy.
  - A single reward goes to `e.carry` on the toughest enemy; it draws with a glow.
  - `kill_enemy` drops them.
  - The 4% locked chest from `clear_room` drops from the last enemy of the room instead.
- **Room clear:** when a combat zone's last enemy dies, the zone is `cleared`. This gives the per-room bits of
  `clear_room` (essence +1, Mercy / Essence Heart heals, Interest, Battle Standard, Lunchbox) without the reward.
- **Altars (boss, pylon, challenge rooms):** their gates stand open. A `BossAltar` stands in the middle of each.
  - Pressed (E) while fewer than all living, non-downed players are within 320 px of it: "Everyone has to be at the
    altar (n/N)".
  - Pressed with everyone near: the altar goes, the gate shuts and the fight starts (`start_boss` / `start_trickle`
    for the challenge room).
  - Dead (spectating) players are moved into the arena when it locks.
  - Downed players block it, as today ("Revive your teammates first").
- **Boss dead:**
  1. The gate reopens and the team gets a Boss Key (`run.boss_keys += 1`).
  2. "BOSS KEY 2/3" appears as a banner.
  3. Rewards are given as listed above.
  4. `ROOM` goes back to the map bounds.
- **Exit:** with `boss_keys >= 3` its gate opens. When all living players stand on `STAIRS`, `next_floor()` runs (no
  subfloor branch). On the Ball Room it runs `start_final()`.
- **Blackjack Dealer** (`start_dealer_fight`): closes the shrine's gate and sets `ROOM` to the shrine. Its "everything
  is free" reward stays as it is.
- **Items and blessings that say "room"** now work per area:
  - Thermos, Packed Lunch: the first time anyone walks into a new zone. Halls count as zones, but only rooms trigger
    these.
  - Umbrella: recharges when you walk into a room you haven't been in yet, and when a combat room is cleared.
  - Lunchbox, Essence Heart, Mercy, Interest, Battle Standard: on combat-room clear.
  - Lost & Found: pickups within 1 screen of you.
  - Texts in `content.py` that say "room" stay true and need no change.
- **`boss` / `start_floor` run options** (used by the test tools) keep working:
  - `boss` builds a tiny map: a start room, a hall, and one boss arena with that boss, its gate open.
  - `start_floor` starts on that floor's map.
- **Co-op:** the room-splitting code goes, everywhere: `move_alone`, `room_of`, `_split`, `in_room`, `regroup`,
  `check_doors`, `change_room`, `prebuild_next_room`. Everyone is in one world.

### Co-op sync (`game/netsync.py`)

- **The `floor` message:**
  - the tile grid, run-length encoded as a string;
  - zones as lists (`id`, `kind`, rect, gates, `cleared`, `seen`);
  - boss list, keys and floor index.
  - All plain JSON.
- **Snapshots are per client:**
  - enemies, bullets, hazards, pickups and interactables within about 1.5 screens of that client's player;
  - all players, every time;
  - a short zone-state list: cleared, seen, gate open/closed;
  - `boss_keys`.
  - This replaces `room_snapshot`.
- **The client world** rebuilds the `TileMap` from the `floor` message and gets gate changes from snapshots.

### Drawing (`game/world.py`, `roomart.py`, `voidart.py`, `ballroomart.py`)

- **Floor art is drawn in 512×512 px chunks.**
  - Chunks are built lazily from the tiles and zones the first time they come into view, and kept in an LRU of about
    40.
  - Building is spread over frames if more than 2 are needed at once.
- **Project 1 art:**
  - floor checks in `floor` / `floor2`;
  - brick walls in `wall`, with an edge highlight;
  - pits;
  - furniture through `roomart.draw_obstacle`;
  - closed gates (a lock and the "n/N" or "2/3" text);
  - stairs;
  - the controls text in the very first start room.
  - Void and Ball Room keep their palettes. Their decorative art moves to per-chunk drawing where cheap, and is
    otherwise left out until project 2.
  - Nicer art is project 2.
- **Camera:** follows your player, clamped to the map. During a locked fight it's clamped to the arena.
- **Fog of war:**
  - Tiles within about 9 tiles of any player, with line of sight, become `seen`.
  - A zone becomes `seen` when any of its tiles is.
  - The `seen` grid is a bytearray; clients get it as seen-zone ids plus a coarse seen-chunk bitmap.

### Added by the user during the build

- **Zoom:** the mouse wheel zooms the map view in and out while playing (0.6× to 1.4×). Aim follows the zoom.
- **Hidden rooms:** what you can't see is hidden. Tiles nobody has seen are black. Seen tiles out of your line of sight
  are dimmed, and enemies there aren't drawn.
- **Edge arrows** only point at enemies that are after you (alert), not at patrolling or sleeping ones.
- **No attacks over walls:** an enemy that's after you but can't see you doesn't attack; it paths round. Pathfinding
  keeps bodies off one-tile squeezes and steers to the farthest point it can walk to in a straight line.
- **Zoom is capped** so the room you're in fills the view at most, and it eases smoothly. Teammates show on the map
  and the minimap.
- **New rooms:**
  - outdoor areas: grass, bushes and rocks, hedges, sometimes a pond (floors 1–4);
  - rivers with bridges (not the Void);
  - breakable crates: shoot them for a chance at a coin or a heart;
  - one secret room a floor, behind a cracked wall you shoot open, with a free chest, coins and XP.

### Map and minimap (`game/ui.py`)

- The minimap is a window of about 40×30 tiles around you, drawn from the `seen` tiles: floor, walls, gates.
- Players are dots. Icons mark boss rooms (with a tick once beaten), the exit (with "n/3"), shop, treasure, the other
  specials and the quest board.
- Uncleared combat rooms you've seen are tinted red.
- The M screen draws the whole seen map scaled to fit, with the same icons, plus "Boss Keys n/3" next to the existing
  QUESTS panel.
- The Pathfinder's Map item (`qmap`) reveals the whole map for its holder.

### Tests and tools

- **`tools/wallstest.py`:** generate maps on all 6 floors. Knock every enemy type into tile walls and pits in combat
  rooms. Same pass/fail rules as today, plus a check that `random_room_point(rect=zone)` never returns a solid tile.
- **`tools/contenttest.py`:**
  - floor generation, 30 seeds × 6 floors × 1–4 players: everything reachable; exactly 4 bosses (3 pylons +
    Celestial on the Void); the exit is behind its gate; every gate has gathering room; the room count is in range;
    each combat room's drop shares add up to its reward; no boss appears twice on a floor;
  - Boss Key / exit flow;
  - leash: an enemy pulled 900 px out of its room goes home;
  - floor-message round trip (host → client grid identical).
  - Its existing subfloor checks get rewritten.
- **`tools/autoplay.py`:**
  - The bot navigates by tile flow field, in this order: the nearest unseen zone; else the nearest uncleared boss or
    pylon gate if keys < 3; else the exit.
  - Combat behaviour is unchanged.
  - `bosses` mode starts each boss directly in a locked arena, as now via the `boss` option.
  - The depth print becomes `F{floor}` plus keys.
- **`tools/ui_smoke.py`:** the M screen and minimap on a generated map; the gate prompt; the exit "2/3" label.
- **Changelog:** v0.17 lines describing the new floors, with Chinese for each in `zh.json`.

## Goals / non-goals / anti-goals

- **Goals:** one continuous map per floor; patrol, detect, chase and leash enemies; 4 bosses, Boss Keys and a 3-key
  exit; rewards carried by enemies; it runs smoothly in solo and 4-player co-op.
- **Non-goals:**
  - The visual overhaul (project 2).
  - New bosses.
  - Rebalancing enemies beyond what the move needs.
  - Changing the Ali, Celestial or pylon fights themselves.
- **Anti-goals:**
  - Frame drops on big late floors.
  - Enemies stuck in walls, or chasing forever.
  - Co-op snapshots ballooning because the whole floor is sent.
  - A map you can't finish: no exit reachable, a gate the team can't gather at, an Ali run that can't start.

## Left to the builder

- Exact generator numbers: room gap, hallway width, extra-edge ratio, room size spread.
- Patrol feel: speed, pauses.
- Chunk size and LRU size.
- The awake radius.
- Detection and leash numbers per AI type, within the defaults above.
- Speedrunner retuning.
- How the furniture and room stamps look, within "readable on the minimap and fair to dodge in".
