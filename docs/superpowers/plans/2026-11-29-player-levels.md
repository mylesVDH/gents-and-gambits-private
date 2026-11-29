# Player Levels Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Items come from levelling up: XP from kills and bosses, pick 1 of 3 items per level, other item sources turned into XP/coins.

**Architecture:** XP and level live on `Player`; `Run` hands out XP and opens the picker by reusing `boon_choice` with `kind="level"` so every input path (keys, mouse, pad, co-op client, bot) already works. Chest/room rewards switch from item pedestals to XP pickups and coins.

**Tech Stack:** Python 3.12, pygame-ce. Tests are the project's headless scripts in `tools/` (no pytest).

**Spec:** `docs/superpowers/specs/2026-11-29-player-levels-design.md`

## Global Constraints

- Boss items are never offered on a level-up; they stay boss exclusives.
- Kill XP = enemy spawn cost; elites x2.5; minions x0.25; divided by the co-op enemy-count factor.
- Event XP as a share of the current level's need: boss 0.60, treasure 0.50, challenge 0.75, altar 0.40, slots 0.35, key chest 0.25.
- The picker never opens during a fight, a boss fight or the final.
- While any picker (level or upgrade) is open the player takes no damage, no chill, no knockback, and enemies prefer other targets; closing it gives 1.0 s of invulnerability.
- Every new string in English and Chinese (game/lang/zh.json).

## Review Focus

- Level-ups banked during a boss fight: picker opens after the boss room clears, not during.
- Two level-ups in one kill: both get picked, one after the other.
- Co-op client: the level picker shows and the choice reaches the host (same "boon" input).
- A run that ends with level-ups still banked: nothing breaks (results screen, run log).
- Every item already held: offers still fill (fall back to copies) and never include boss items.

---

### Task 1: XP, levels and the level picker

**Files:**
- Modify: `game/content.py` (constants + `need_xp`), `game/player.py` (state), `game/run.py` (`give_xp`, `give_level_share`, `open_level_choice`, `choose_boon` dispatch, kill XP, opening banked picks in `update`), `game/ui.py` (`draw_boon_choice` draws item cards for `kind="level"`)
- Test: `tools/contenttest.py::levels`

**Interfaces:**
- Produces: `C.need_xp(level:int)->int`; `C.XP_SHARE` dict; `Player.level:int, xp:float, level_bank:int`; `Run.give_xp(amount:float)`; `Run.give_level_share(frac:float)`; `Run.open_level_choice(p)`; `p.boon_choice = dict(kind="level", level=int, offers=[(item_id, rarity_idx), ...])`.

- [ ] Test `levels`: killing enemies of total cost >= need_xp(1) gives level 2 and level_bank 1; the picker stays closed while a non-cleared room has enemies, opens once cleared, offers 3 distinct non-boss items; choosing gives that item and bank drops to 0; two banked levels open one after another; a minion kill gives 25% XP.
- [ ] Implement; `python tools/contenttest.py` passes.
- [ ] Commit.

### Task 2: Item sources become XP and coins

**Files:** `game/entities.py` (Chest, Shrine slots, Altar), `game/run.py` (populate treasure, challenge reward, room-clear bonus chests, "item" reward), `game/dungeon.py` (REWARD_WEIGHTS "item" -> "xp"), new pickup kind "xp" (entities Pickup draw + `Run.collect`).

- [ ] Test `sources`: opening a key chest, the altar, a treasure room, a won challenge and a slots win never creates an item pedestal; each gives XP (level share) and/or coins.
- [ ] Implement; tests pass; commit.

### Task 3: Picker safety (user request)

**Files:** `game/player.py` (hurt already blocks damage; block chill/knockback while choosing), `game/run.py` (`target_player` skips choosing players when others are free; `apply_boon` and level picks give 1.0 s inv).

- [ ] Test `picker_safe`: a choosing player takes no damage, is not chilled, enemies target the other player in co-op, and has inv >= 1.0 right after choosing.
- [ ] Implement; tests pass; commit.

### Task 4: HUD, sync, tip, text

**Files:** `game/ui.py` (XP bar + "LV n" under the HP bar, "LEVEL UP" while banked), `game/netsync.py` (`me["lv"]=[level, xp, need, bank]` both ways), `game/hints.py` ("level" tip), `game/lang/zh.json`, `game/changelog.py`, `README.md`, `game/runlog.py` (level in builds).

- [ ] ui_smoke en/zh pass; screenshot HUD and picker in both languages; co-op test shows the client's level.
- [ ] Commit.

### Task 5: Tune the curve

**Files:** `game/content.py` (XP_BASE, XP_GROWTH), `tools/balance.py` (level column, "level" item source).

- [ ] Full bot run: about 20 level-ups by the end, items ~35-45, kill times still flat.
- [ ] Commit; full regression (contenttest, ui_smoke en/zh, solo, coop x3, splittest, bosses).
