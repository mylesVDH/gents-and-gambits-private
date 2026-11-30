# Quests: design

Date: 2026-11-30 · Branch: coop-voice-final · Game: Gents & Gambits (pygame-ce roguelite, `game/`)

## Intent

Give the team custom objectives that are **difficult but pay off in the long run**. A run today is: clear rooms,
level up (pick 1 of 3 items), shop, beat 3 bosses per floor, 6 floors, then Ali. Quests add goals that cut across
that loop ("kill 12 elites", "beat the next boss with nobody hit") and reward the team with things it can't get
any other way: **quest-only upgrades**, plus coins and XP.

Quests belong to the **whole team** (co-op: one shared set, everyone's play counts, everyone is rewarded).

## Decided with the user

- **Where:** a quest giver stands at a **quest board** you walk up to and press E (approach 1, below).
  - The board is in the **first room of floor 1**, and in **each floor's last boss room** once that boss is dead
    (next to the boss items, the upgrade orb and the portal). On floor 6 that is the room before Ali.
  - At the first board you only take quests. At every later board you **claim** finished quests and take new ones.
    Rewards are only paid at a board.
- **Main quests:** free to take, **no handicap**, the team holds **at most 2** at a time. A failed quest disappears
  (with a message) and frees its slot.
- **Greater quest:** a separate, harder kind, **1 at a time**, on top of the 2 main ones. While it is active it puts a
  **handicap** on the run (e.g. enemies hit harder, more elites, less healing). It pays **much better** than a main quest.
  The handicap ends when the Greater quest is finished or fails.
- **Rewards:** coins and XP for every quest; quest-only upgrades from Greater quests only (user's pick). Each quest
  shows its reward before you take it.
- **Map screen (M):** a quest panel next to the map, with each active quest, its progress and what it pays.
- **Quest giver art:** the picture the user sent (a man in a white long-sleeve shirt with a photo printed on it).
  It is already a transparent cut-out (362×467 RGBA). Source file:
  `C:\Users\myles\AppData\Local\Temp\claude\f5754e5166114600\2b1198eb-a381-46b4-8418-eb5ff6b32e5a\images\11.png`;
  copy it to `assets/sprites/NPC/Quest Giver.png` (every sprite folder is bundled into the exe by `tools/build_exe.py`).

## Goals

1. Quests that are hard and readable: you always know what you're working on, how far along it is, and what fails it.
2. Rewards that matter for the rest of the run (quest-only upgrades), without breaking the balance work done in v0.13–v0.16.
3. Works the same in solo and co-op (2–4 players), host-authoritative like everything else.

## Non-goals

- Story or dialogue with the quest giver; quest chains.
- Quests that carry over between runs, or a quest meta-progression.
- Per-player quests (quests are team quests only).
- Dropping/abandoning a quest (a quest either finishes or fails; see "Quest pool" for why that's enough).

## Anti-goals (a failure even if it works)

- **Quests making the game easy again.** The user's biggest earlier complaint was "too easy after the first boss";
  v0.13–v0.16 rebalanced for that. Quest rewards must be tuned with `tools/balance.py` / `tools/danger.py` so late
  floors stay dangerous.
- No raw "+40% damage" upgrades (user rule).
- A co-op desync or crash. (A 3-player client crash is already open and unexplained: be careful with anything new
  sent to clients.)
- Progress you can't see, or a quest failing without the team knowing why.

## Constraints

- Host-authoritative networking (`game/net.py`, `game/netsync.py`). Clients get JSON-like snapshots. **Never pickle
  network data.** Anything new the client draws (board, offers, quest panel) must be in the snapshot.
- Reuse the existing picker (`Player.boon_choice`, rendered in `game/ui.py`, input in `game/scenes.py`,
  `Run.choose_boon`). It already has: the 0.5 s input lock after opening, invulnerability while picking (co-op), 1 s
  invulnerability after closing, keyboard/mouse/controller and client input paths.
- Every new player-facing string needs a Chinese translation in `game/lang/zh.json` (numbers as `{0}` placeholders;
  placeholder order is checked).
- The daily run (`options["seed"]`) must stay the same for everyone: quest offers are drawn inside the seeded section
  of `Run.start_floor` / the boss-room reward code.
- The quest giver picture is a photo of real people: it ships in the private full edition only (that is the only
  edition now) and must never be uploaded to hosted pages/artifacts.

## Approaches considered

1. **Quest giver at a board you walk up to, opening the existing picker (chosen).** A new `QuestBoard` interactable
   (like `BoonOrb`/`Pedestal` in `game/entities.py`); E opens `boon_choice` with a new `kind`. Co-op, input,
   invulnerability and the input lock all come for free. Least new co-op surface.
2. A talk screen with the quest giver: its own overlay, controls and net messages. More character, much more new
   co-op surface. Rejected for risk.
3. No board: quests pop up automatically at floor start/end. Least work, but loses the quest giver and the trip to
   the board. Rejected by the user.

## How it works

### Quest state (host, on `Run`)

- `run.quests`: the active quests, at most 2 main + 1 greater. Each: `id`, `kind` (`main`/`greater`), `progress`,
  `target`, `state` (`active` / `done` / `failed`), plus whatever it needs to track (e.g. the floor it watches).
- `run.quest_offers`: what the current board offers: **3 main + 1 greater**, drawn when the board spawns, without
  quests already active. Taken offers are removed from the board.
- Progress is fed from places the run already knows about: enemy kills (incl. elite flag), player hits
  (`Player.hurt` succeeding), going down, boss kills (and `boss_hits_start`), floor start, room clears, gold, chest
  opens, shop purchases. Use a single `run.quest_event(kind, **data)` called next to the existing `emit(...)` calls,
  host-side only.
- A quest that completes shows `QUEST COMPLETE · claim it at the board` (toast for everyone); a failed one shows
  `QUEST FAILED · <why>`.

### The board

- `QuestBoard(Interactable)` with the quest giver sprite standing beside it. Prompt: `[E] Quest board`.
  Any player can use it (team-wide). It stays for the whole room (does not disappear after use).
- **On E:**
  1. Claim: every `done` quest is paid out (see Rewards) and removed. Coins and XP go to every player at once; for a
     Greater quest each player's upgrade pick is banked (like level-ups) and opens for that player when they're not in another picker.
  2. Then the board picker opens for the player who pressed E: the offered quests as cards. A card shows the quest,
     what fails it (if anything), for a Greater quest its handicap, and the reward. Taking a card adds it to
     `run.quests` for the team and removes it from the board. A card whose slot is full (2 main / 1 greater active)
     is shown disabled ("2 main quests already active").
  3. The board picker **must be closable without taking anything** (Esc / a "Leave" option), unlike level-ups.
- The first board (floor 1, first room) has nothing to claim, only offers.

### Quest pool (main)

Targets scale a little with floor and player count (co-op counts everyone's kills, so counts scale with
`run.coop()["count"]`). Every quest either finishes or fails within about a floor, which is why dropping isn't needed.

| Quest | Objective | Fails when |
|---|---|---|
| Elite Hunter | Kill 12 elites | never (count) |
| Exterminator | Kill 250 enemies | never (count) |
| Treasure Hunter | Open 4 chests | never (count) |
| Untouchable | Beat the next boss with nobody hit during the fight | someone is hit in that fight |
| Nobody Left Behind | Finish the next floor with nobody going down | someone goes down |
| Window Shopper | Finish the next floor without buying anything | anyone buys in a shop |
| Clean Sweep | Clear every room of the next floor before its last boss dies | the last boss dies with a room uncleared |
| Speedrunner | Reach the next floor's last boss room within 6 minutes of the floor starting | time runs out |
| Saving Up | Have 400 gold between you at once | never (count) |

**Quest window (my call, after the builder check):** "the next floor" in the tables means **until the next board**.
Every objective is checked against that window ("finish the next floor" = reach the next board; "the next floor's
last boss" = the boss whose room holds the next board; "clear every room" = every room of the floor(s) before the next
board). This keeps floor 6 consistent: its board stands in **F6-2's boss room** (the F6-3 boss door opens straight
onto Ali, so no boss dies there first), so quests taken at the floor-5 board run through F6-1 and F6-2.
Counts that are already done when taken are not offered.

**End of run and loops (my call):**
- The floor-6 board only **claims**; it offers nothing (anything taken there could never pay out, and a Greater
  handicap must never reach Ali's fight, which is timed and scaled on its own).
- A Greater quest still active at a board fails there. Unfinished main count quests carry over.
- After Ali, "LOOP · KEEP GOING" keeps the active quests; loop floors get boards like the first pass, including an
  offers-only board in the first room of loop F1-1.
- The boss-HP handicap (Iron Bosses) never applies to The Celestial or Ali.

**Going down (my call):** a lethal hit caught by a save (Death Defiance, Time-Out Card, Spare Uniform, Second Wind)
counts as going down, in solo and co-op, and so does the co-op downed state. In solo "Nobody Left Behind" is then a real
objective. Phoenix Feather is dropped from the greater upgrades (it duplicated the Time-Out Card); Battle Standard
replaces it (after a room is cleared, everyone gets +15% fire rate for 10 s).

### Greater quests (1 at a time, handicap while active)

| Greater quest | Handicap while active | Objective (by the next board) |
|---|---|---|
| Blood Moon | Enemies deal +25% damage | Finish the next floor with nobody going down |
| Elite Night | Elites spawn 3× as often | Kill 20 elites |
| Famine | All healing is halved | Beat the next floor's last boss |
| Glass Bones | Everyone's max HP −30% | Beat the next floor's last boss |
| Rush Hour | Enemies move and shoot 20% faster | Clear every room of the next floor |
| Iron Bosses | Bosses have +40% HP | Beat the next 3 bosses with nobody going down |

A Greater quest not finished by the next board **fails** there (unlike main count quests, it can't drag on with its
handicap). Handicaps hook into existing multipliers: `Run.dmg_mult`, the elite roll in the room spawner
(`elite_chance`), `Player.heal`, `Player.recalc` (max HP), enemy speed/bullet speed, boss HP (`coop_boss_scale` /
`hp_mult`). Handicap numbers are first guesses for the builder to tune.

### Rewards (user decision: only Greater quests give quest-only upgrades)

- **Main quest:** every player gets coins (about 40 + 20 × floor) and half a level of XP (`give_level_share(0.5)`).
  No upgrade: the XP turns into level-up items anyway.
- **Greater quest:** every player gets about 2.5× the coins, a whole level of XP (`give_level_share(1.0)`), and picks
  **1 of 2 quest upgrades**. With at most one Greater quest per board, that is at most about 5 quest upgrades a run,
  so each one can be strong (the user chose this over "every quest gives an upgrade", which would have added ~15
  upgrades a run and made the game easy again).
- Quest upgrades are items with a new rarity, `quest`, with their own colour in `RARITY_COL`. They never appear in
  level-ups, shops, chests or boss rooms (like `boss` items today: keep them out of `ITEM_POOLS`' normal draws). They
  show in the M screen's item list and the upgrade index like other items.
- Starting set (names/effects are first guesses; no raw +40% damage, utility over raw stats):
  Quest Giver's Shirt (+12% damage, +12% fire rate, +20 max HP) · Battle Standard (after a room is cleared, everyone
  gets +15% fire rate for 10 s) · Twin Barrels (+1 projectile) · Unbreakable (take 15% less damage, +1 hit shield
  each room) · Golden Ledger (one item in each shop is free) · Quest Master (later quests need 25% less and pay 25%
  more) · Hunter's Trophy (+20% damage to elites and bosses) · Medal of Valor (+1 blank per floor, +20 max HP) ·
  Veteran's Boots (+12% speed, can't be chilled) · Overtime (+1 dash, dashes recharge 20% faster) · Pathfinder's Map
  (each new floor's map is revealed, boss room included, +10% speed).
- Tune with `tools/balance.py` (add `quest` as an item source in its per-floor build snapshots) so the build power at
  each floor stays close to today's for a team that does quests, and `tools/danger.py` for the per-floor damage taken.
  The balance bot plays in god mode and so finishes every quest: report its numbers as the upper bound.

### Map screen (M) and HUD

- The M screen (`ui.draw_map_screen`) gets a **QUESTS** panel next to the map (shrink the map area's width; the
  left upgrades list stays). Per quest: name, progress (`9/15` and a bar, or `active` / `fails if anyone's hit`),
  the reward, and for the Greater quest its handicap in red. Finished quests show `DONE · claim at the board`.
  Empty: `No quests · find the quest giver after a floor's last boss`.
- The minimap (`draw_minimap`) and the M map mark the room with the quest board.
- Toasts for complete / failed. Optional small HUD line under the XP bar for the Greater quest's handicap (builder's call).

Sketch:

```
MAP   The Classroom · Sub 2 of 3                    [CLOSE  M]
┌────────────── map ──────────────┐  ┌ QUESTS ────────────────┐
│                                  │  │ Elite Hunter     9/15  │
│                                  │  │ ██████░░░░  → coins,XP │
│                                  │  │ Untouchable    active  │
│                                  │  │ fails if anyone's hit  │
│                                  │  │ GREATER · Blood Moon   │
│                                  │  │ enemies +25% damage    │
└──────────────────────────────────┘  └────────────────────────┘
```

### Co-op

- All quest state lives on the host. Add a compact `quests` entry to the common snapshot (`netsync.common_snapshot`)
  with id, kind, progress, target, state; and the board's offers via `_interactable` (add the fields it needs). The
  board picker's offers travel in `boon_choice` like level-ups already do. Keep everything plain lists/dicts/strings.
- Any player can take or claim. Two players at the board at the same time: the host applies picks in order; an offer
  taken by one disappears from the other's picker on the next snapshot, and choosing a gone offer does nothing.
- Each player's own upgrade pick after a claim is their own picker (like level-ups); the "picking = can't be hurt,
  enemies go for teammates" rule applies.

## Testing

- `tools/contenttest.py`: a QUESTS section: take a main quest and a greater quest at a board; slots full blocks a
  third; progress counts kills/elites; Untouchable fails on a hit in a boss fight; a greater handicap is applied while
  active and removed after; claiming pays coins/XP to everyone, and a Greater quest also opens a 1-of-2 quest-upgrade pick per player;
  quest upgrades never show in level-ups/shops/chests; the board picker closes without taking anything.
- `tools/ui_smoke.py` (en + zh): the board picker and the M screen's quest panel draw without errors.
- `tools/autoplay.py coop --players 3`: a client sees the quest panel and can take a quest at the board.
- `tools/balance.py`: a full bot run with the bot taking quests; build power per floor close to the v0.16 numbers.

## Left to the builder

- Exact numbers (targets, rewards, handicaps, upgrade values), tuned with the balance tools.
- Where exactly the board and the quest giver stand in the rooms; the board's look.
- How the bot (`tools/autoplay.py` `Bot`) uses the board (it should take quests so the balance run measures them).
- Run log (`game/runlog.py`) entries for quests taken / done / failed.
- Whether the Tab "Map & stats (hold)" view also shows the quest panel (do it if it's the same screen code).
- Changelog entry (new version after 0.16) in English and Chinese.
