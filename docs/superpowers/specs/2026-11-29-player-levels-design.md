# Player levels: items come from levelling up

Approved in conversation on 2026-11-29 ("A", then "start").

## Intent

Items should come from playing: killing enemies and bosses gives XP, every level-up lets the player **choose one
item**, and each level takes more XP than the last. Chests and special rooms stop rolling free items, so the pace
of a run is steady and in the player's hands. Shops and boss items stay as extra sources.

## Goals

- XP from every kill (bigger enemies and elites give more), a big chunk from every boss.
- Each level-up: pick 1 of 3 items. Prefer items nobody holds; rarity as today (luck helps), slightly better odds
  at higher levels. Boss items are never offered (they stay boss exclusives).
- XP needed per level rises with the level. Tuned (with the bot) to about **20 level-ups in a full run**; with
  shops (~6-9) and floor-end boss items (6) a run ends near **35 items**, close to today's total but evenly paced.
- Clear on screen: an XP bar with "LV n" under the HP bar, a LEVEL UP flash, a first-time tip.

## Non-goals

- No change to god upgrades (orbs), guns or active items, or where those come from.
- No change to the Mirror (Head Start still gives a starting item).
- No skill tree or stat points: a level is an item choice and nothing else.

## Anti-goals (a failure even if it works)

- Picking mid-fight: the picker makes you invulnerable, so it must never open during a fight.
- Co-op players falling behind because someone else got the kills.
- Farming: summoned minions and split-offs must not be an XP fountain.
- Chests/special rooms still handing out items on top of levels (the item count would double).

## Decisions

| Topic | Decision |
|---|---|
| Other item sources (option A) | Chests, treasure rooms, challenge rooms, the blood altar and the slot machine stop giving items. Shops (1 item for sale) and floor-end boss items stay. The dealer's Deck event stays. |
| What they give instead | Treasure room: a big XP pickup. Challenge room: XP + coins. Altar: HP for XP. Slots: XP or coins. "Item" reward rooms become "XP" rewards. Locked (key) chests: XP + coins, sometimes an active item. Bought bonus chests (gold) are removed. |
| Co-op | XP is shared like gold: every player gets every kill's XP, so everyone levels together; each player picks their own item. Kill XP is divided by the co-op enemy-count factor so co-op levels at the solo pace. |
| When the pick happens | Level-ups bank; the picker opens when the player's room is clear (and never in a boss fight or the final). Several banked level-ups are picked one after another. |
| Kill XP | The enemy's spawn cost (its size), x2.5 for elites, x0.25 for minions (summons, split-offs). |
| Event XP | Given as a share of the current level's requirement (boss 60%, treasure 50%, challenge 75%, altar 40%, slots 35%, key chest 25%), so it stays meaningful at any level. |
| Curve | need(level) = XP_BASE * XP_GROWTH^(level-1); constants tuned with tools/balance.py. |

## How (builder notes)

- **State**: Player gets `level`, `xp`, `level_bank`. `need_xp(level)` lives in content.py next to the constants.
- **Picker**: reuse `Player.boon_choice` with `kind="level"` and `offers=[(item_id, rarity), ...]`, so keyboard,
  mouse, controller, client->host input ("boon" index), the bot's auto-pick and the invulnerability-while-choosing
  all work unchanged. `Run.choose_boon` dispatches on `kind`; `ui.draw_boon_choice` draws item cards for it.
- **XP**: `Run.give_xp(amount)` (kills) and `Run.give_level_share(frac)` (events) for every player;
  `Run.update` opens a banked level-up when the player's room is clear.
- **XP pickup**: a new pickup kind "xp" (a glowing book) carrying a level share; collected for everyone.
- **Sync**: `me_snapshot` adds `lv: [level, xp, need, bank]`; the client HUD reads it.
- **HUD**: XP bar under the HP bar; "LV n" and "LEVEL UP" when something is banked.
- **Tip**: a new hint "level" the first time the level picker opens.
- **Measurement**: tools/balance.py tracks the level per subfloor and items by source ("level" counts).
- **Text**: every new string in English and Chinese; changelog entry.

## Left to the builder

Exact XP constants, the XP pickup's look, the HUD bar's colours and exact position, the wording of new strings.
