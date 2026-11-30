# Ability Upgrades (specials, Heal Gun, blade) — design

## Intent
Every character's special ability, David's Heal Gun and Maikel's Cyclops Blade get their own in-run upgrades. Today
almost nothing changes them: only the Demon's Infernal Special blessing and the Detention Slip touch specials, no item
changes the Heal Gun (by design, so far), and the blade only grows through Scrap Steel. The user wants the thing that
makes each character *theirs* to grow during a run, the way guns grow through items.

## Decisions (the user's)
- **In-run cards**, not a permanent essence tree. They reset every run, like items.
- **Approach A:** in a level-up, one of the 2 item cards can be an ability card instead (see Offer rules).

## Approaches considered
- **A. Sometimes one item card becomes an ability card** (picked): keeps the 3-card level-up and co-op as they are; an
  ability card every 2-3 levels; costs a little item choice.
- B. Every 4th level-up is 3 ability cards: a clear rhythm, but those levels give no item and it is a fixed schedule.
- C. Character-only items in the normal item pool: least code, but with 100+ items you would rarely see one, which
  defeats the point.

## Goals
- An ability card shows up about every 2-3 level-ups, for *your* special (and your Heal Gun / blade if you hold one).
- Every card changes how the ability plays (more of it, a new effect, a new shape), not only "+X%"; a few plain
  number cards are fine as filler.
- Cards stack in ranks: Lv 1 → Lv 3. The card shows the next rank and what it does at that rank.
- Co-op: each player gets cards for their own character; the host applies them; data is plain dicts/lists.
- New English strings get Chinese (game/lang/zh.json); keys holding numbers use `{0}` placeholders.

## Non-goals / anti-goals
- No essence/meta tree, no new currency, no new room type, no change to how blessings or items are offered except the
  one swapped card.
- An ability card must never be useless to the player it is offered to (e.g. a co-op-only Heal Gun card in solo).
- No card may make a special trivially spammable (cooldown can drop at most ~35% from cards).
- Never offer a card the player already has at Lv 3.

## Offer rules
- Normal level-up (2 items + 1 blessing): one of the two item cards (the second) is an ability card with chance 35%.
  **Pity:** if a player's last 3 level-ups had no ability card, the next one has one for sure.
- The first level-up of a run (3 blessings) never has an ability card.
- The ability card is drawn from the player's pool: the cards of `p.special`, plus the Heal Gun cards if the player
  holds the Heal Gun, plus the blade cards if they hold the blade. Weighted so cards you already hold (below Lv 3) are a
  bit likelier (1.5×) — building one card up is the fun part.
- Solo: cards marked `coop` (they only matter with teammates) are left out.
- Pool empty (everything at Lv 3) → a normal item card, as today.
- `types` gains `"ability"`; offers stay `(id, rank)` pairs so co-op sync, keyboard/mouse/pad picking and the bot keep
  working. Picking it raises `p.abil[id]` by 1 (consumes the banked level like an item card, same invulnerability).

## The cards (values per rank: Lv 1 / Lv 2 / Lv 3; the builder tunes numbers with the balance tools)

**Fan the Hammer** (Myles van de Slop; 18 bullets × 22, cd 6 s)
- More Barrels — +6 / +12 / +18 bullets in the ring.
- Hot Lead — fan bullets +20 / 40 / 60% damage and +1 / 1 / 2 pierce.
- Echo Ring — a second ring fires 0.25 s later at 40 / 70 / 100% damage.
- Quickdraw — cooldown −12 / 22 / 30%.

**Desk Slam** (Mika; 190 px, 55 dmg, stun 0.6 s, cd 7 s)
- Bigger Desk — radius +20 / 40 / 60%.
- Concussion — stun +0.5 / 1.0 / 1.5 s.
- Aftershock — a second slam 0.5 s later at 40 / 60 / 80% damage (same radius).
- Paperwork Armor — after a slam, take 15 / 25 / 35% less damage for 3 s.

**Overclock** (Joshua; 4 s double fire rate + free ammo, cd 12 s)
- Long Shift — +1.5 / 3 / 4.5 s.
- Coolant — cooldown −12 / 22 / 30%.
- Rush — +15 / 25 / 35% move speed while overclocked.
- Discharge — when it ends, a shock ring around you deals 40 / 70 / 100 damage (×special damage).

**Orbital Strike** (Yuhan; 150 px, 140 dmg, 0.75 s delay, cd 8 s)
- Bigger Blast — radius +20 / 35 / 50%.
- Fast Uplink — delay −0.15 / 0.3 / 0.4 s and cooldown −8 / 15 / 22%.
- Barrage — +1 / 2 / 3 extra strikes around the cursor at 60% damage, landing a beat later.
- Scorched Earth — leaves fire for 3 s that burns for 15 / 25 / 35 a second.

**Bubble Shield** (Myles van der Kaas; 3 s, eats bullets, cd 11 s)
- Thicker Bubble — +1 / 2 / 3 s.
- Pop! — when it ends it bursts, firing one bullet back per bullet it ate, at 60 / 90 / 120% of your shot damage.
- Lucky Foam — every bullet it eats has a 5 / 10 / 15% chance to drop a coin.
- Quick Soap — cooldown −12 / 22 / 30%.

**Med Station** (David; 8 s, 170 px, 1% max HP per 0.5 s, cd 14 s)
- Bigger Station — radius +20 / 40 / 60%.
- Stronger Meds — healing +50 / 100 / 150%.
- Long Shift — lasts +3 / 6 / 9 s.
- Defibrillator (`coop`) — downed teammates inside it get back up 50 / 100 / 150% faster.

**Piercing Beam** (Ali Shali; 110 dmg, 30 px wide, cd 7 s)
- Wide Beam — width +40 / 80 / 120%.
- Overcharge — damage +25 / 50 / 75%.
- Split Beam — two side beams 15° off at 40 / 60 / 80% damage.
- Marked — enemies it hits take +10 / 15 / 20% damage from everything for 4 s.

**Sunbathe** (Thierry; heal 15%, 8 fire pools, burn in 220 px, teammates +8%, cd 16 s)
- Deep Tan — heals +5 / 10 / 15% more of your max HP (teammates +3 / 6 / 9%).
- Heatwave — burn radius +25 / 50 / 75% and burn damage +40 / 80 / 120%.
- Siesta — cooldown −12 / 22 / 30%.
- SPF 50 — after sunbathing you get 15 / 25 / 35 shield.

**Grenade** (Angela; 90 dmg, 130 px blast, cd 5 s)
- Cluster — the blast throws 2 / 3 / 4 bomblets that pop for 35% damage (60 px).
- Big Boom — blast radius +20 / 35 / 50% and damage +15 / 30 / 45%.
- Sticky — leaves a slowing field (chills) for 1.5 / 2 / 2.5 s.
- Quick Pin — cooldown −12 / 22 / 30%.

**Blink Strike** (Maikel; up to 380 px, 90 dmg × blade, 40 px wide, cd 6 s)
- Long Blink — distance +25 / 50 / 75%.
- Razor Line — damage +25 / 50 / 75% and +15 / 30 / 45 px wide.
- Afterimage — the path cuts again 0.4 s later for 40 / 60 / 80%.
- Echo Blink — after a Blink Strike you may blink once more within 1.5 s, at 50 / 75 / 100% damage.

**Heal Gun** (David; heals 1.5% max HP a shot, never touches enemies)
- Triage (`coop`) — heals +30 / 60 / 90% more.
- Rapid Doses — fires +15 / 30 / 45% faster.
- Overdose (`coop`) — shots can hit a teammate at full HP and give them 4 / 7 / 10 barrier.
- Field Medic (`coop`) — every heal that lands also heals you for 20 / 35 / 50% of it.
- Antidote Rounds — heal shots now also hit enemies: 8 / 14 / 20 damage (×your damage) and they chill. This is the
  one card that breaks the "never touches enemies" rule, on purpose: it is what makes the Heal Gun worth holding solo.
  In solo, Rapid Doses is only offered once Antidote Rounds is held.

**Cyclops Blade** (Maikel; 26 dmg, 110° arc, 105 px reach, 0.32 s per swing)
- Long Edge — reach +12 / 24 / 36%.
- Wide Swing — arc +15 / 30 / 45°.
- Flurry — swings +10 / 20 / 30% faster.
- Riposte — batted bullets deal +40 / 80 / 120% more and fly 20% faster.
- Crescent Wave — every 3rd swing also sends a piercing wave 300 px forward for 50 / 75 / 100% of the swing.

50 cards: 4 per special × 10, 5 Heal Gun, 5 blade.

## The card (UI)
Same size and place as an item card in the level picker, in its own colour (teal), with:
- "ABILITY" and the ability's name (e.g. "DESK SLAM") at the top,
- the card name and "Lv 2 / 3" (pips),
- the text for the rank you would get (with the numbers filled in).
The pause/inventory screen lists held ability cards with their rank. The index gets an ABILITIES tab listing every card
by character (a builder's call on layout; the index already has tabs).

## Constraints
- pygame-ce, host-authoritative co-op over JSON; never pickle network data. `p.abil` (dict id→rank) travels in the
  player snapshot so a client can draw its own cards and inventory.
- game/content.py is LF; zh.json sorted, one key per line, CRLF, number keys as `{0}` placeholders.
- Specials keep their Infernal Special interaction (×special damage, burn).
- Cooldown cards stack with nothing else that lowers special cooldowns beyond the ~35% cap (cap the total).
- Tests: tools/contenttest.py gets an `abilities` section (offer rules, pity, solo filter, Lv-3 cap, every card's effect
  measurable on its special); ui_smoke gets a shot of a level-up with an ability card; autoplay solo/coop/bosses ALL OK;
  the bot can pick ability cards.

## Calls made after the builder check (mine; check them while reading)
- A character's special never changes during a run (it is set once from the character), so `p.abil` is a flat
  id→rank dict; card ids are prefixed per ability (`fan_`, `slam_`, ..., `heal_`, `blade_`) because names repeat
  ("Long Shift").
- The unused `turret` special (no character has it) gets no cards.
- Heal Gun / blade cards: offered while you hold that weapon (checked at each offer). Ranks you own stay; they work
  whenever that weapon is in your hands.
- Damage from every special card (Aftershock, Barrage, Scorched Earth, Discharge, Echo Ring, Echo Blink, Afterimage,
  Cluster, Pop!, Split Beam) scales with `special_mult()`, so the Infernal Special blessing (more damage, burn) applies.
  Pop!'s bullets: 20 × special_mult × its %. Antidote Rounds and Crescent Wave scale with the weapon's own damage
  (`damage_mult()`; the blade also × `melee_mult()`).
- Defibrillator: a downed teammate inside the Med Station ring revives on their own at 25 / 50 / 75% of the normal
  revive speed (a new path in the station), and faster with helpers as usual.
- Cooldown: each special has one cooldown card (≤30% at Lv 3); the total special cooldown cut from cards is capped at
  35%. Item effects (Detention Slip resets) are separate and unchanged.
- Marked: a debuff on the enemy (refreshes, does not stack with itself); every source of damage from any player reads it
  (burns and explosions too); bosses included; it multiplies with other debuffs.

## Left to the builder
- Exact numbers (start from the table, then check with tools/balance.py / danger.py that no Lv-3 card is far above a
  rare item); the art of the teal card; how each new effect looks (reuse existing fx: rings, zaps, hazards, beams).
- Where in the code each effect lives (use_special branches, swing, make_heal_shot / resolve_heal_shot).
- v0.17 changelog lines (English + Chinese).
