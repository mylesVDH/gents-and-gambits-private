# Floor visual overhaul: design

The user finds every floor bland. Each floor now has an approved visual design on the design canvas
(https://claude.ai/artifact/3abinfcLijqbuzcnM3QhEf): a direction board (look, palette, props) and two or three room
mockups per floor. This project builds those looks into the game's floor maps (the one-big-map floors from v0.17).

## Why

Every floor is the same: checkered floor in two colours, brick walls in one colour, one repeated prop. Rooms should
read as places (a classroom, a castle hall, a smugglers' cave), each floor should look nothing like the others,
and the boss rooms should feel like an arrival.

## Goals

- Each floor looks like its canvas design: floor materials, walls, props, floor details, light, boss room.
- Rooms on a floor differ from each other: each room gets a room type from its floor's list, and the room type
  picks the floor material, the props and the wall decor.
- Floor 3 is renamed **Streur Syndicate** (a hideout cave) in the game, with its Chinese name.
- The Void (floor 5) becomes floating islands in a starfield: no walls, rooms are islands, halls are light bridges.
  No purple outlines.
- Two Void boss islands: the pylon island (the pylon rooms) and the same island without a pylon for the final fight.

## Non-goals

- No gameplay changes: no new enemies, items, bosses or balance, and the tile map itself does not change.
- No image files or generated textures: everything is drawn with pygame, like today.
- No new sounds or music.

## Anti-goals (a failure even if it works)

- Bullets, enemies, pickups or hazards become harder to see. Floors stay low in contrast; props and light never
  out-shout combat.
- The frame rate drops. Art is baked into the floor chunks once; nothing new is drawn per frame except the Void's
  drifting stars.
- Art that lies about collision: anything that looks solid blocks, anything that looks walkable is walkable.

## Approaches

1. **Drawn per floor, baked into the chunks (chosen).** One module per floor theme draws floor tiles, walls, props,
   details and light into the existing 320 px floor chunks. Same as today's renderer, so zoom, fog and the chunk
   cache keep working, and the cost is paid once per chunk.
2. Pre-rendered tile sheets (PNG) blitted per tile. Faster chunk builds but no better looking, and it adds a
   build step and files to keep in sync with the code. Rejected.
3. Generated textures (fal). Not reachable here, and its style would not match the hand-drawn props. Rejected.

## Floors

Per floor: the room types and what decides them, walls, breakable and cover props, water, and the boss room.
Palettes are the hex values on each direction board.

| Floor | Room types | Walls | Breaks | Cover | Water / outdoor | Boss room |
|---|---|---|---|---|---|---|
| 1 The Classroom | classroom, library, cafeteria, gym; halls are hallways; outdoor = schoolyard; secret = janitor's closet | cream over sage wainscot, chalkboards in classrooms, windows throwing dusk light | chairs, cardboard boxes, bins, crates | desks, teacher's desk, lockers, bookshelves, cafeteria tables, vending machine | flooded floor with planks; schoolyard asphalt, grass, trees, hedge with fence | auditorium: stage with red curtains and spotlights, folding chairs pushed aside |
| 2 David's Domain (castle) | great hall, armory, dungeon; outdoor = courtyard; secret = dungeon cells | grey castle stone, David-blue banners, torches throwing warm pools in cold shadow | hay bales, barrels | armour, weapon racks, feast tables | moat with drawbridges; courtyard with well, hay, carts | throne room: throne on a dais under a banner, crimson carpet, braziers |
| 3 Streur Syndicate (cave) | smugglers' cave, workshop, mine tunnels, card room; outdoor = mossy grotto under a skylight; secret = stash | rough cave rock, pink STREUR tags, lantern strings | loot crates, barrels | boulders, mine carts, scaffolding | black underground stream with rope bridges | the den: wooden platform with a crate throne and gold, huge tag, poker table |
| 4 The Golden Vault (temple) | treasure chamber, pillar hall, trap corridor; outdoor = overgrown court; secret = burial niche | sandstone with a turquoise band, idol niches, vines in the cracks, sunshafts | chests, urns | gold hoards, idols, carved pillars | still turquoise pool with slab bridges; sand pits as the pits | sun sanctum: sun disc on the top wall, gold mosaic ring, statues, braziers |
| 5 The Void (islands) | islands, monolith field, crystal garden; secret = rift pocket | none: rooms are island tops over a starfield with jagged undersides; halls are cyan light bridges | crystals, rubble | monoliths, obelisks | no rivers (as today) | pylon island and final island (below) |
| 6 The Ball Room | portrait gallery, salon, orchestra pit; secret = wine cellar | mahogany panels with gold trim, gold-framed portraits, velvet curtains | champagne tables, candelabras, music stands | grand piano, sofas, columns | marble fountain channel with gold bridges | the ballroom: marble dance floor, gold rosette, chandelier light |

Room types are picked per zone at map generation (a fixed table per floor: combat rooms draw from the fight types,
halls, outdoor, secret, boss, and the remaining kinds such as start, shop, treasure, shrine, challenge and exit use
the floor's plainest type). The pick is stored on the zone and synced to clients with the zones, so everyone sees
the same rooms.

Props come from the zone's existing obstacle blocks: the map generator already stamps blocks of wall tiles inside
rooms (desks, pillars, inner walls, corners, centre). The renderer groups each block into a rectangle and draws a
prop that fits its size and the room type (a 1x1 block in a library is a globe or a stool; a 3x1 is a bookshelf).
Breakable crate tiles draw as the floor's breakable prop. Blocks that cross a chunk edge are drawn whole, clipped
to each chunk.

### The Void

- Everything outside rooms and halls is starfield (drawn in the chunks), with a few faint stars drifting in screen
  space on top so the void moves.
- Room floors are island tops in island stone; the edge of an island facing down the screen gets a jagged rock
  underside with hanging crystals drawn into the void below it.
- The wall ring round each room is drawn as the island's jagged rocky lip, with rounded outer corners, so rooms
  read as islands without changing the map (the Celestial and other bosses use the whole room rectangle).
- Halls are light bridges: cyan strips with bright rune dots over the starfield.
- The pylon rooms: one irregular island, glowing pink cracks from the centre out to four conduit crystals near the
  rim, crystal clusters and obelisks as decoration, a light bridge in. The pylon itself is the existing pylon
  object standing in the middle.
- The final island: the same island with no pylon. The cracks run into a glowing rift in the middle inside a wide
  rune circle; the four crystals are dark. No altar.

## Light

Light is baked into the chunks: soft additive pools from each floor's sources (windows and fluorescent strips on
floor 1, torches and braziers on 2, lantern strings on 3, sunshafts and niche torches on 4, crack glow on 5,
chandeliers and candelabras on 6). Floors 2 and 3 also darken the floor away from their lights, so the rooms have
pools and shadow. Nothing flickers per frame.

## What stays the same

- The tile map, collision, fog of war, zoom and the chunk cache. Chunks just draw more.
- The altar, gates, stairs, locked doors and Boss Keys draw as today, except that gates take each floor's look
  (portcullis, barred wooden gate, stone slab, barred light gate).
- The one-screen art for Ali's final fight.

## Testing

- The map test checks that every zone gets a room type from its floor's table and that the type survives the
  co-op sync.
- A render test builds every chunk of one generated map per floor, with every room type, and fails on any error or
  if a chunk takes on average more than 8 ms to build.
- ui_smoke, wallstest, contenttest and autoplay solo, co-op and bosses all print ALL OK.

## The Celestial's arena (the user's answer)

The final island is the Celestial's room (the Void's boss zone). Today the Celestial draws its own screen-sized sky
and a pink grid floor over the room. Instead its arena draws the floor map itself, so the fight happens on the
final island the chunks already show; her intro star, beacons, shield and attacks draw as today. Ali's final fight
keeps its ballroom arena.

## Left to the builder

Exact prop shapes and sizes, the room-type table weights, how many floor details per room and light radii, as
long as they match the canvas boards and the rules above.
