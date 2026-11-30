# God Blessings in Level-Ups Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** God orbs disappear; every level-up shows 2 item cards + 1 god blessing card (the first level-up: 3 blessings
from 3 gods), and levels come about 1.5× as often.

**Architecture:** The level picker (`Player.boon_choice` with `kind="level"`) gains a parallel `types` list
(`"item"` / `"boon"` per offer); offers keep their `(id, rarity)` shape so co-op sync, keyboard/mouse picking and the
bot keep working. Picking a blessing card calls the existing `Run.apply_boon`. Every `BoonOrb` placement and the
`"boon"` room reward are removed.

**Tech Stack:** Python 3.12, pygame-ce 2.5; `tools/contenttest.py`, `tools/ui_smoke.py`, `tools/autoplay.py`,
`tools/balance.py`.

**Spec:** `docs/superpowers/specs/2026-11-30-blessings-in-levels-design.md`

## Global Constraints

- Level-up cards: 2 items + 1 blessing; first level-up of a run (per player): 3 blessings from 3 different gods.
- Blessing card rolled like today's orb offers: same god pool and rules (unique blessings once; Mirror Favor
  `p.meta["favor"]` and `p.stats["luck"]` raise rarity; slot blessings replace the slot).
- No god orbs anywhere (first room, after bosses, reward rooms). Boss item pedestals, portal and quest board stay.
- About 1.5× as many level-ups in a full run as now (≈35 → ≈50).
- Co-op: each player gets their own cards; data stays plain lists/dicts; never pickle network data.
- New strings get Chinese entries (`python tools/i18n_extract.py`, `game/lang/zh.json`, sorted, one key per line).
- Commit after every task (local only, never push).

## Review Focus

1. **A client in co-op picks a blessing card:** the host applies the blessing to that client's player (not the
   host's). Test in Task 1.
2. **A god whose blessings are all unique and already held:** the blessing card falls back to another god; never an
   empty or crashing offer. Test in Task 1.
3. **Old saves / mid-run state with an open orb-style picker** (`boon_choice` with `god`): still pickable, never raises.
   Test in Task 1.
4. **Several banked level-ups at once** (e.g. after a boss): each picker rolls fresh cards; the "first level-up gets 3
   blessings" rule fires only once per run per player. Test in Task 1.
5. **Quests and items that mention blessings or blessing rooms** (map icons, Pathfinder's Map, door icons, hints):
   nothing points at a room reward that no longer exists. Test in Task 1 (grep-based check) and Task 2 (ui_smoke).

---

### Task 1: Blessing cards in level-ups, orbs removed

**Files:**
- Modify: `game/run.py` (`open_level_choice`, `choose_boon` level branch, `choose_level_item`, first-room / boss-room /
  reward-room `BoonOrb` placements, ~229 reward handling), `game/dungeon.py` (`REWARD_WEIGHTS` without `"boon"`, the
  "at least one upgrade room per subfloor" rule removed), `game/ui.py` (`draw_boon_choice` draws a blessing card in
  the level picker: god portrait, blessing name/text, rarity, "replaces X" for slot blessings), `game/world.py` (door
  icon for `"boon"` rewards), `game/hints.py` (first-level-up hint mentions blessings), `tools/autoplay.py` (bot picks
  fine with mixed cards)
- Test: `tools/contenttest.py` (new section `blessing_levels`)

**Interfaces:**
- Produces:
  - Level picker dict: `dict(kind="level", level=…, offers=[(id, rarity), …], types=["item"|"boon", …], left=…,
    opened=…)`; `types` missing ⇒ all items (old state).
  - `Run.roll_blessing(p, god=None, exclude_gods=()) -> tuple[str, int] | None` — one `(bid, ri)` offer from `god` (or a
    random god not in `exclude_gods`), same pool and rarity roll as `open_boon_choice`; tries other gods if the pool is
    empty; `None` only if no god has anything left.
  - `Player.first_level_done: bool` (default False) — set after the first level picker is taken.
  - `Run.choose_level_item(p, iid)` keeps its signature for items; blessing picks go through
    `Run.choose_level_blessing(p, bid, ri)` (consumes one banked level, 1 s invulnerability, then `apply_boon`).
- [ ] **Step 1: Write the failing test** `blessing_levels(app)`:
  - a normal level picker has 3 offers with `types.count("boon") == 1` and the 2 item offers are distinct items;
  - the first level picker of a fresh player has 3 `"boon"` offers from 3 different gods; the second has 1;
  - taking the blessing card applies it exactly like `apply_boon` (slot set, `p.boons[bid]` level 1) and consumes one
    banked level; taking an item card still gives the item;
  - a player holding every unique blessing of god X still gets a valid blessing card (another god);
  - co-op (2 players): player 2 taking the blessing card changes player 2's `boons`, not player 1's;
  - an old orb-style picker (`dict(god=..., offers=[...])`) still applies when picked;
  - over 30 generated floors no room has `reward == "boon"`, and after the first room, a boss room and every reward
    room of a floor are populated no `BoonOrb` exists in any room's interactables;
  - `grep`-style check: `BoonOrb(` appears nowhere in game/run.py.
- [ ] **Step 2: Run** `python tools/contenttest.py` — `blessing_levels` FAIL.
- [ ] **Step 3: Implement.** Keep `BoonOrb` the class (old saves / interactable sync), just never place it.
- [ ] **Step 4: Run** `python tools/contenttest.py` — ALL OK; `python tools/ui_smoke.py` — OK with a new shot of the
  level picker showing a blessing card; `python tools/autoplay.py solo --minutes 3` — ALL OK.
- [ ] **Step 5: Commit** `Blessings: god blessings come from level-ups, no more orbs`.

### Task 2: Faster levels, measurement, notes

**Files:**
- Modify: `game/content.py` (`XP_BASE`, `XP_GROWTH`), `game/changelog.py` (`0.17`: "God blessings now come from
  level-ups: every level-up offers 2 items and 1 blessing (the first one: 3 blessings). No more blessing orbs" and
  "Levels come faster"), `game/lang/zh.json`
- Test: `tools/balance.py`, `tools/autoplay.py`

- [ ] **Step 1: Measure (time-boxed: one pass + one adjustment, ≤ 8 processes at once):** count level-ups per full
  run and build power per floor with `tools/balance.py` before (head of Task 1) and after; pick `XP_GROWTH` (and
  `XP_BASE` if needed) so a full run has ≈50 level-ups (±5) and build power per floor stays within ~15% of the pre-change
  numbers. Write both tables in the commit message.
- [ ] **Step 2:** changelog lines (English + Chinese), `python tools/i18n_extract.py`.
- [ ] **Step 3: Run everything:** contenttest, ui_smoke, `autoplay solo --minutes 4`, `autoplay coop --players 3
  --minutes 4`, `autoplay bosses` — all OK.
- [ ] **Step 4: Commit** `Blessings: faster levels, v0.17 notes`.
