# ALLES OR NOTHING

A top-down twin-stick roguelite in Python/pygame, built from the ALLES sprite pack.
Gameplay borrows heavily from **The Binding of Isaac**, **Enter the Gungeon**, **Hades** and **Risk of Rain 2**.

## Run it

```
pip install -r requirements.txt
python main.py
```

(or double-click `play.bat` on Windows)

## Controls

| Key | Action |
|---|---|
| WASD / arrows | Move |
| Mouse | Aim, hold left button to shoot |
| Space / Left Shift | Dash (i-frames, charges) |
| Right mouse | Character special |
| Q | Active item |
| E | Interact (pedestals, chests, shrines, shop, portal) |
| F | Blank (wipes enemy bullets) |
| R | Reload |
| 1-4 / mouse wheel | Switch gun |
| Tab (hold) | Map |
| Esc | Pause (stats, items, boons, abandon run) |

## What comes from where

- **Isaac**: floors made of single-screen rooms on a grid, doors lock until the room is clear, minimap, treasure
  rooms (locked with keys from floor 2), shops, boss rooms with a trapdoor portal, keys/coins/hearts, stat-stacking
  passive items, active items on a cooldown.
- **Enter the Gungeon**: dodge-dash through bullets, guns with magazines/reloads/limited ammo, blanks, bullet-hell
  enemy patterns, the shopkeeper (shoot the Blackjack Dealer enough times and see what happens).
- **Hades**: blessings from six "gods" (Demon, Blue David, Angel Streur, Golden David, The Knight, The Jester) with
  Attack/Dash/Special slots and rarities, door icons that preview each room's reward, multi-wave rooms, death
  defiance, and the **Staff Room** hub with the **Mirror of Alles** for permanent upgrades bought with essence.
- **Risk of Rain 2**: a run timer that keeps ramping difficulty (CHILL -> ... -> ALLES OR NOTHING), elite enemies
  (Blazing, Glacial, Overloading, Malachite, Gilded), on-hit/on-kill proc items with luck rerolls, white/green/red
  item rarities, gold-cost chests, the slot-machine shrine of chance, unlockable survivors and looping after the
  final boss.

## Content

- 9 playable characters (3 unlocked, 6 bought with essence), each with a starting gun, special and stat bonus
- 18 guns, 45 passive items (incl. boss items), 6 active items, 30 boons
- 4 floors: The Classroom, David's Domain, Streur Storm, The Golden Vault
- ~40 enemy types with 15 behaviours, 5 elite affixes
- 9 bosses: Marcel van Ginkel, Mario & David Mario, David van Ginkel, Ali Shalileh, Maikel J. Braas (phase 2:
  Maikel-Blaas), Arnoud van Breukelen, Golden Arnoud (final), and the secret Blackjack Dealer

Progress is saved to `save.json` next to `main.py`.

## Project layout

```
main.py              entry point
game/content.py      all data: characters, guns, items, boons, enemies, bosses, floors, upgrades
game/run.py          one run: floors, rooms, combat, procs, rewards, world drawing
game/player.py       player, guns, dash, specials, actives
game/enemies.py      enemy AI, elites, boss attack patterns
game/entities.py     bullets, pickups, hazards, beams, chests, pedestals, shrine, portal, shopkeeper
game/dungeon.py      floor generation
game/ui.py           HUD, minimap, boon picker, pause/map overlays
game/scenes.py       title, hub, game, results
assets/raw/          the original ALLES pngs
assets/sprites/      game-ready sprites (made by tools/prepare_assets.py, needs Pillow)
tools/autoplay.py    headless bot that plays runs / fights every boss (crash + balance testing)
tools/ui_smoke.py    headless test of every menu and overlay
```

Headless tests:

```
python tools/autoplay.py --minutes 6          # every character, normal rules
python tools/autoplay.py --god --minutes 25   # full run to victory + loop
python tools/autoplay.py --bosses             # fight every boss
python tools/ui_smoke.py
```
