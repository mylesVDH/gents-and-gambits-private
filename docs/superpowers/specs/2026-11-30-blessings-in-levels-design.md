# God blessings move into level-ups (short design)

Date: 2026-11-30 · Branch: coop-voice-final · Game: Gents & Gambits

## What the user asked for, and decided

- The gold-ringed god orbs ("character upgrades") should be gone: upgrades come from the level system.
- Approach (user's pick): **"1 of 3 cards"** — a level-up shows 3 cards and one of them is a god blessing; the player takes
  one card. (The alternative, "an item pick, then a blessing pick", was not chosen.)
- Consequence the user accepted: runs would get about half the upgrades they get today (≈46 blessings + ≈35 items per
  full run today), so **levels must come quicker**.

## The design (my calls are marked)

- **Level-up cards:** 2 item cards + 1 blessing card. The blessing card is one specific blessing from a random god,
  rolled like the orb's offers today (same pool and rules: unique blessings only once, the Mirror's Favor and luck
  raise its rarity, slot blessings replace what is in that slot and the card says so). *(my call: 2 + 1)*
- **First level-up of a run:** 3 blessing cards from 3 different gods (it replaces the first-room orb, so a run still
  starts with a god choice). *(my call)*
- **No more god orbs:** not in the first room, not after bosses (boss item pedestals and the portal stay), and
  "blessing" reward rooms are gone — those rooms roll another reward (coins, XP, heal, essence, weapon…). Map/door icons
  for blessing rooms go with them.
- **Faster levels:** about 1.5× as many level-ups in a full run as now (≈35 → ≈50), by lowering the XP growth per
  level (today 55 × 1.22 per level). Tuned with the balance tool (one measurement pass + one adjustment); the target
  is runs as strong per floor as today's within ~15%. *(my call: 1.5×)*
- **Co-op:** every player gets their own cards, as with levels today.
- **Unchanged:** items, duo/legendary blessing rules, the blessings themselves and their numbers, quests (their own
  quest-only upgrade pick stays), shops, bosses' item pedestals.

## Constraints

- Host-authoritative co-op; the level picker already syncs (`boon_choice` kind "level"); blessing cards travel as plain
  data. Never pickle network data.
- New strings get Chinese entries.
- Tests: contenttest (level cards contain exactly one blessing; first level-up has 3 blessings from 3 gods; no BoonOrb
  is ever placed; no room has reward "boon"; picking a blessing card applies it exactly like the orb did), ui_smoke
  (level picker with a blessing card), autoplay solo/coop/bosses, balance tool before/after.
- v0.17 notes (English + Chinese).

## Approaches considered

1. Item pick, then a blessing pick each level (keeps today's power) — not chosen by the user.
2. **1 of 3 cards, one of them a blessing, with faster levels — chosen.**
3. Remove god blessings completely — rejected by the user (they chose to move them).

## Left to the builder

The exact XP growth value (from the balance runs), how the blessing card is drawn (god portrait + blessing name, same
card frame as item cards), and the hint text for the first level-up.
