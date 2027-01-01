# Art handoff: Retro Diffusion in the player's screens

> **Status, 27 December 2026: put in.** `app/assets/art` holds the pictures, `app/ui/art.js` draws them, and `docs/art-sources.json` keeps how each was asked for. Species outside the free rules were left out. The pixel logo and icon (C6) have since given way to a drawn one: see "The logo" in `docs/DESIGN.md`.

For whoever makes the art and whoever puts it in. Written against 3.14.0. This was the plan before the art was made.

The art is **fixed art that ships with the app**. It is made once, by us, checked by eye, and saved as files. No player or DM draws anything at the table, no key is needed to see it, and it works offline.

## Decide first: how much pixel art

Retro Diffusion draws pixel art. The player's screens today are smooth line drawings: heraldic crests, book frames, old book faces. A few pixel pictures dropped in anywhere will look like a mistake.

**Recommended:** pixel art for *pictures* (emblems, items, scenes, big moments), the present line drawings for *controls* (buttons, small icons, frames, charts). The pictures then read as illustrations in a book, and nothing a player must read or press changes.

Try it before buying the set: make the pilot in part 5 for the wizard and the barbarian, light and dark, and look at it on a real phone.

## 1. Rules every picture follows

| Rule | Why |
|---|---|
| Shown at a whole multiple of its own size (1x, 2x, 3x), with `image-rendering: pixelated` | Anything between blurs or gives uneven pixels |
| One art pixel is 2 CSS px wherever there is room; 1 CSS px only in list rows | Mixed pixel sizes on one screen is what makes pixel art look cheap |
| Light from the upper left, a dark outline in the ink colour, no pure black or white | One hand, not thirty |
| Clear background, except scenes | It must sit on 12 class colours, light and dark |
| No letters, numbers or signs in the picture | Words stay real text, for screen readers and for sharpness |
| A word always stands beside it; the picture is `aria-hidden` | It is decoration, as `docs/DESIGN.md` already asks of icons |
| No text over a scene unless a solid panel is under the text | The contrast test cannot see into a picture |
| Our own subjects only: no logos, no known characters, no "in the style of" a living artist or a game | Same rule as all other content here |
| PNG with a small palette, target under 4 KB each, under 400 KB in all | Every file is loaded for offline use when the app installs |

**Light and dark.** One picture for both, if its outline reads on `--panel` in both. Only scenes get a second, night version. Making two of everything doubles the work and the size.

**Colour.** Send each class's own colours as the palette (`input_palette`), taken from `--l-accent`, `--l-gold`, `--l-ink` and `--d-panel` in `app/ui/class-themes.css`. Everything not tied to a class uses one shared palette of about 24 colours, made once in the pilot.

## 2. The places

"Drawn" is the size of the file. "Shown" is its size on screen, in CSS px.

### A. Make these first: 74 pictures

These places are plain today, or are the ones players look at most.

| # | Place | What is there now | New art | Count | Drawn | Shown | Where it goes in |
|---|---|---|---|---|---|---|---|
| A1 | **Class emblem** at the top of Hero, and in the class picker | Line crest, 60 px on phones, 78 px on wide screens | The same subject as the crest, as a full emblem | 12 | 32x32 | 64 phone, 96 wide | `.hero-crest` in `modes/sheet/sheet.js`, picker in `modes/build/build.js` |
| A2 | **Items** in Pack, Market, trades and the "for your pack" card | Words only | One picture for each *kind* of thing, not each item (list below) | 32 | 32x32 | 32 in a row, 64 opened | rows in `modes/sheet/sheet.js` and `modes/shop/shop.js`, `ui/trade.js`, `ui/cards-live.js` |
| A3 | **Big moments**: Down, Back on your feet, A long rest, The session begins, Level up | A title and a line on a plain card | A small scene above the title | 5 | 112x56 | 224x112 | `ui/moments.js` `show()` and `levelUp()` |
| A4 | **Where we are**: top of Party, top of Market | Place name and weather, as text | A strip for each of the ten kinds of land the app knows | 10 | 176x48 | 352x96 | `.world` in `modes/table/table.js`, head of `modes/shop/shop.js` |
| A5 | **Empty screens** | One grey sentence | A small scene above the sentence (list below) | 8 | 80x60 | 160x120 | `.empty` and the "nothing yet" lines in `sheet.js`, `build.js`, `rp.js`, `chronicle.js`, `table.js`, `shop.js` |
| A6 | **Shop fronts** | A card with a coloured top line, a striped awning inside | One counter for each kind of shop | 4 | 176x48 | 352x96 | shop card and `.stall-sign` in `modes/shop/shop.js` |
| A7 | **First screens**: welcome, the hero's door, the wait for the DM | Plain cards, a drawn book | A tavern table, an open hero's book, a lit window at night | 3 | 176x96 | 352x192 | `ui/welcome.js`, `ui/joingate.js`, `modes/lobby/lobby.js` |

**A2, the 32 kinds.** Weapons: dagger, sword, greatsword, axe, hammer, spear, staff, bow, crossbow, sling. Armour: light, medium, heavy, shield. Magic: ring, wand, rod, potion, scroll, cloak, amulet. Gear: tools, instrument, pack, rope, lantern, rations, book, clothes, bottle, arrows, trinket.

> **Do not give a secret away.** An item the DM has not revealed must get its picture from what that player can already read, never from the true record. A "strange ring" shows the plain ring. The same goes for foes, which is why foes are not on this list.

**A4, the ten lands.** Forest, mountain, swamp, coast, underground, town, desert, arctic, graveyard, other planes. A night version of each is ten more; leave it until the day version is in. Rain, mist and snow are better as one light moving layer in CSS than as more pictures.

**A5, the eight.** No hero yet, no spells, an empty pack, no shop open, nobody met, nothing on the record, no words yet, no party yet.

### B. Good next: 78 pictures

| # | Place | New art | Count | Drawn | Shown | Where |
|---|---|---|---|---|---|---|
| B1 | Conditions on Hero, Party and Now | One icon each, the name still beside it | 15 | 32x32 | 32 | conditions fold in `sheet.js`, `.hero-state` in `table.js` |
| B2 | Spells list and casting sheet | One seal for each school of magic | 8 | 32x32 | 32 | spell rows in `sheet.js`, `modes/sheet/cast.js` |
| B3 | Deeds on the Story screen | One medal each; not yet earned stays words only | 18 | 32x32 | 64 | `.deeds` in `chronicle.js` |
| B4 | The card at the foot of the phone | A seal for each kind: save, check, turn, trade, letter, note, item, level, talk, word | 10 | 32x32 | 32 | `ui/cards.js` `paint()` |
| B5 | Species in the hero builder | A bust each | 9 | 48x48 | 96 | `build.js` |
| B6 | Backgrounds in the hero builder | A tool or token each | 4 | 32x32 | 64 | `build.js` |
| B7 | Coins in the purse and at the till | Platinum, gold, electrum, silver, copper | 5 | 16x16 | 16 | purse in `shop.js`, inventory in `sheet.js` |
| B8 | Natural 20 and natural 1 | A burst, a cracked die | 2 | 32x32 | 64 | `.rollcard.crit`, `.rollcard.fumble` |
| B9 | Heroic Inspiration | The star, lit; dimmed in CSS when spent | 1 | 32x32 | 32 or 64 | `.hero-crest` button in `sheet.js` |
| B10 | Pins on the player's map | Place, person, faction, quest, party | 5 | 16x16 | 32 | `ui/map.js` |
| B11 | Short rest | A campfire, for the rest sheet (long rest is in A3) | 1 | 112x56 | 224x112 | rest sheet in `sheet.js` |

### C. Only after a trial

| # | Place | Why wait | How to try |
|---|---|---|---|
| C1 | The five menu icons and the quick button | They must take the colour of the menu, lit and unlit, in 12 classes | Draw them in one colour (`rd_fast__1_bit`), use the file as a CSS *mask*: it then takes any colour. 24x24, shown at 24 |
| C2 | The small marks in Story and Roleplay (about 28) | Same reason, and at 16 px pixel art gets hard to read | As C1, only if C1 looks better than what is there |
| C3 | Page backgrounds, 12 classes, light and dark | They repeat behind the whole page, and `tests/test_design.py` holds them to one colour each | One seamless 64x64 tile, `tile_x` and `tile_y` on, two colours |
| C4 | Panel frames and the strip under the top bar | The frame is stretched as a border; pixel frames show it | One class first, `rd_pro__ui_panel` (256x256 only), cut to a border by hand |
| C5 | "Your turn!" banner | It is the most important word on the phone and must stay clean | A small emblem at each end, never a picture behind the word |
| C6 | App icon and opening screen | It is the brand, on every phone already installed | Draw at 128x128, show it at 4x for the 512 icon |
| C7 | Movement: campfire, candle, the level-up glow | Nice, not needed; larger files | Animate the finished picture with `rd_advanced_animation__subtle_motion`. Still picture when the phone asks for less motion |

### Leave as they are

- **The hit point flask and the armour shield.** They are live drawings that fill, colour and carry numbers.
- **Crests at 40 px and below** (top bar, lists, fight order). They stay readable smaller than pixel art does.
- **Charts, clocks, spell slots, buttons, form fields.**
- **People's faces without a portrait.** They show initials. A stock face would say something about a person that the DM never said.
- **The DM's desk.** By design it has no decoration.

## 3. Prompts to start from

Add this to the end of every prompt:

> fantasy tabletop illustration, limited palette, dark warm outline, light from upper left, simple readable shape, no text, no letters, no logo

| Set | Style | Start prompt |
|---|---|---|
| A1 barbarian | `rd_pro__fantasy` | emblem of two crossed axes over a broken tusk, bone and rust colours |
| A1 bard | same | emblem of a lute crossed with a quill, plum and brass |
| A1 cleric | same | emblem of a rising sun behind an open hand, old gold and white |
| A1 druid | same | emblem of antlers holding one green leaf, moss and bark |
| A1 fighter | same | emblem of a sword laid over a round-topped shield, iron red and steel blue |
| A1 monk | same | emblem of an open palm inside a brush-drawn circle, saffron and ink |
| A1 paladin | same | emblem of an upright winged sword, sapphire and gold |
| A1 ranger | same | emblem of a bow and arrow over a paw print, pine and buckskin |
| A1 rogue | same | emblem of a dagger passing through a keyhole, dark violet and poison green |
| A1 sorcerer | same | emblem of a flame with a slit reptile eye inside, scarlet and orange |
| A1 warlock | same | emblem of an open eye inside a broken circle, violet and sick green |
| A1 wizard | same | emblem of an open book under a four-pointed star, teal and brass |
| A2 items | `rd_plus__skill_icon` or `rd_pro__default` | a single [plain steel dagger], three-quarter view, centred, fills the frame |
| A3 down | `rd_pro__painterly` | a dropped sword and a guttering candle on dark stone, one last ember |
| A3 back up | same | a gloved hand closing on a sword hilt, first light through a doorway |
| A3 long rest | same | a banked campfire under stars, bedrolls, dawn at the edge of the sky |
| A3 session begins | same | a round wooden table with dice, a map and four mugs, candlelight |
| A3 level up | same | a stair of light rising through an open book, gold sparks |
| A4 lands | `rd_plus__environment` or `rd_pro__painterly` | wide view of [a deep pine forest with one path], low horizon, quiet sky, no people |
| A5 empty | `rd_pro__simple` | [an open empty backpack on a wooden floor], small scene, soft edges |
| A6 shops | `rd_pro__painterly` | wide view of a shop counter: [general goods with rope and lamps] / [a smith's wall of blades and mail] / [an alchemist's shelf of bottles] / [an arcane shop with a floating orb], no people |
| A7 first screens | same | [a tavern table seen from above, set for a game] / [an old open book, blank pages, ribbon] / [a tower window lit at night] |
| B1 conditions | `rd_plus__skill_icon` | icon of [an eye bound with cloth] (blinded), and so on |
| B2 schools | same | wax seal showing [a shield] (abjuration), and so on |
| B3 deeds | same | bronze medal with [a twenty-sided die, faces blank], ribbon |
| B5 species | `rd_pro__default` | head and shoulders of an adult [dwarf], calm, plain travelling clothes, facing left |

Keep the seed and the full prompt of every picture that is kept, so that a missing one can be drawn to match later.

## 4. What it needs from Retro Diffusion

From their API page and guide, read on 26 December 2026. Prices change, so use their free check (`check_cost: true`) before each batch.

| Style family | Price a picture | Sizes | Use it for |
|---|---|---|---|
| `rd_lite__*` | $0.05 | 12 to 512 | Trying out prompts |
| `rd_plus__*` | $0.06 | 64 to 384; `skill_icon` 32 to 192 | Icons and items |
| `rd_pro__*` | $0.18 up to 256 px | 12 to 512; `ui_panel` 256 only | Emblems, scenes; takes up to 9 pictures to match |
| `rd_advanced_animation__subtle_motion` | $0.25 | 32 to 256 | C7 |

- **Settings:** `remove_bg` for everything but scenes, `input_palette`, a fixed `seed`, and `reference_images` with two or three kept pictures on every later order. That last one is what holds a set together.
- **Small strips:** `rd_plus__environment` draws nothing under 64 px, so an A4 or A6 strip is drawn at 176x64 and cut to 48 high.
- **Cost, if every picture takes four tries.** Set A, 296 tries: about $15 all on Lite, about $53 all on Pro. Set B, 312 tries: about $16 on Lite, $56 on Pro.
- **Our own connection to Retro Diffusion is not enough as it is.** `_retro_image` in `tools/connectors.py` always asks for one 256x256 picture with a background. This job needs a small separate script (called `tools/make_art.py` here; it was never added to the repository) that reads a list of pictures, checks the price first, and saves the files with their prompts and seeds.
- **The key stays on your computer**, in the app's own key file. It never goes into the repo, and neither do rejected tries.

**Check before any picture ships: the terms.** **Done since:** they were read on 27 December 2026, and `ATTRIBUTION.md` says what they allow. When this was written I could not read Retro Diffusion's terms page, and their API guide says nothing about who owns the pictures. The app is Apache 2.0, so the art must be ours to give away. Read the terms first, then write the answer as a new row in `ATTRIBUTION.md`.

## 5. Pilot, then order of work

1. **Read the terms.** If the art may not be given away with an open source app, stop here.
2. **Pilot, 10 pictures, a few dollars.** Wizard and barbarian emblems, sword, potion, ring, "Down", "Level up", the forest strip, the general shop, the empty pack.
3. **Look at it** on a real phone, in light and dark, as wizard and as barbarian. Keep, change the recipe, or drop the idea.
4. **Set A**, in the order A1, A2, A3, then the rest. Each is worth having without the others.
5. **Set B**, then trials from C.

**When putting it in:**

- Files go in `app/assets/art/<set>/<name>.png`. Every file is also listed in `app/sw.js`, or it is missing offline.
- One new file, `app/ui/art.js`, with `art(set, name, size)`. It gives nothing back when there is no such picture, so a homebrew class or an unknown kind of item looks as it does today.
- Give every picture its width and height, so the screen does not jump while it loads.
- **"Your turn" on Now must still fit one phone screen.** No picture goes above the attack buttons.
- Update `docs/DESIGN.md`: it describes the drawn crests, frames and patterns, and must say where pixel art begins and ends.
- New tests: every picture named exists and is in `app/sw.js`; no file is over its size; an unrevealed item shows the plain kind; no sideways scrolling at 360 px.

## 6. The arena and the talk screen

Added 2026-12-29, for `docs/ACTION-PLAN-ARENA.md`. **A list of places. No picture has been made.** The rules in part 1 hold, and so do the settings and prices in part 4, which were read on 26 December and must be checked again before an order. Everything here is for the players' screens: the DM's desk gets no pictures.

The stage works with what the app has: class emblems stand in for the heroes, the ten land strips are the sky, and a foe is a plain drawn shape. So nothing below holds up a build.

### E. Make these first: 35 pictures, now 23

E4 and E5 are replaced by part 7.

| # | Place | New art | Count | Drawn | Shown | Notes |
|---|---|---|---|---|---|---|
| E1 | **A hero in the scene** | One standing figure for each class, whole body, facing left, clear background | 12 | 32x32 | 64 | The class's own colours as the palette. The figure is the class, not the person: no face that says who it is |
| E2 | **A hero who is down** | One marker laid on the ground: a dropped shield and a helmet | 1 | 32x32 | 64 | Turning a figure on its side blurs pixel art, so it is its own picture |
| E3 | **A foe nobody has shown** | A dark hooded shape in three sizes: small, middling, large | 3 | 32x32 | 64, and 96 for large | In the ink red, with a pale outline. It must say nothing but "a foe, this big" |
| E4 | **Replaced by part 7.** **The ground** under each land strip | A band that repeats sideways, one for each of the ten lands | 10 | 64x16 | 128x32, repeated | `tile_x` on. The land strip above it is the one the app has |
| E5 | **Replaced by part 7.** **A hall and a door** | Two strips that stand in for the land in those setups | 2 | 176x48 | 352x96 | Stone walls with torches; one doorway seen from inside |
| E6 | **Marks on the scene** | Aim, close, half cover, falls short, reaction ready, flying, surprised | 7 | 16x16 | 32 | One colour (`rd_fast__1_bit`), used as a mask so each takes the colour of its place. A word stands beside each |

### F. Good next: 42 pictures

| # | Place | New art | Count | Drawn | Shown | Notes |
|---|---|---|---|---|---|---|
| F1 | **A foe whose kind is shown** | One dark shape for each of the 14 kinds of creature: aberration, beast, celestial, construct, dragon, elemental, fey, fiend, giant, humanoid, monstrosity, ooze, plant, undead | 14 | 32x32 | 64 or 96 | Only where the DM ticks "players see what kind". A renamed foe, such as "a hooded figure", keeps the plain shape |
| F2 | **Role badges** | Five for fights (tank, melee, ranged, melee support, ranged support) and five for talks (face, heavy, silver tongue, reader, helper) | 10 | 16x16 | 32 | Players see hero roles only. A foe's role is the DM's |
| F3 | **Goals** | Beat them, hold out, protect somebody, stop a ritual, one target, get something out | 6 | 32x32 | 64 | Shown with the goal, and only when the DM shows it |
| F4 | **How a fight begins** | Three scenes for the card "A fight begins!": face to face, an ambush, surrounded | 3 | 112x56 | 224x112 | Chosen by what the players may know at that moment |
| F5 | **The person in a talk** | Three stances with no face: settled, restless, half out of the door. And one plain shape for "Someone" | 4 | 32x48 | 64x96 | A stock face would say something the DM never said. Where the DM gave a portrait, the portrait is shown and the stance is a frame around it |
| F6 | **The room of a talk** | A counting house, a gatehouse, a study, a back room | 4 | 176x48 | 352x96 | The shop fronts and the town strip serve until these are made |
| F7 | **Take them aside** | A drawn curtain across the top | 1 | 176x48 | 352x96 | |

### G. Only after a trial

| # | Place | Why wait |
|---|---|---|
| G1 | A burst for each of the 13 kinds of damage, 32x32, over whoever a blast catches | The line in the log must carry the kind of damage first, as for the sounds |
| G2 | The 12 class figures breathing, two frames (`rd_advanced_animation__subtle_motion`) | Larger files. The stage must work with motion turned off |
| G3 | Night versions of the ten grounds | Only once the night strips of part 2 exist |
| G4 | Figures by build as well as class: small, middling, large | 36 pictures in place of 12. Try one class first |

**What it costs**, at the prices in part 4 and four tries a picture: set E about $25, set F about $30. E6 and F2 fit nine to a sheet, as the icons were ordered last time, which roughly halves their share.

**Prompts to start from.**

- E1: "full body fantasy [class] adventurer standing ready, facing left, simple readable silhouette, dark outline, light from the upper left, no text" with `remove_bg`, the class palette, and two kept class emblems as `reference_images`.
- E3: "hooded dark creature silhouette, no face, no details, pale thin outline, facing right" in three sizes from one seed.
- E4: "seamless side-view strip of [forest floor: moss, roots and fallen leaves], flat top edge, no objects taller than the strip".
- F5: "robed figure with no face, seen from the front, [arms folded, weight on both feet / shifting, one hand raised / turned half away toward a door]".

**When putting it in:** the same as part 5. Also: every figure faces the other side, so a foe behind the party is drawn mirrored in CSS; a missing picture leaves the stand-in of today; and no picture of a foe may be chosen from anything the player was not sent.

## 7. Backdrops for a fight: the order

Added 2027-01-01. **The pilot is ordered, kept and built: swamp, town and hall.** The other 13 are not ordered. It is step 6 of `docs/ACTION-PLAN-ARENA.md`, section 0a. It takes the place
of E4 (ten bands of ground) and E5 (a hall and a door), because the ground is now part of the picture: 12 fewer to make.

**Why new ones.** The ten strips are 176 by 48, made for the top of Party and Market, and they stay there. A fight
shows them in a box of 360 by 187 on a small phone, 412 by 462 on a tall one and 1140 by 423 on a wide screen. They
are blown up 3.9 to 9.6 times, with the sides cut away. Trees and rocks stand where the fighters stand.

**What to ask for**

| | |
|---|---|
| Size | 384 by 256. Shown at exactly 2 times on phones (768 by 512) and 3 times on wide screens (1152 by 768), cut by the box and never stretched |
| What must be in the middle | The box cuts a lot. On the smallest phone only 180 by 94 of it is seen, so the cut is held at the middle and with its lower edge 24 up from the bottom. It then shows lines 138 to 232 from the top, a tall phone lines 1 to 232, a wide screen 91 to 232. So the edge between the ground and the land behind runs at about 165 to 170, and the one thing that says "this is a swamp" shows within the middle 180 |
| Ground | The lower third is flat, plain and empty. The fighters stand there |
| Light and dark | Darker and less bright than the strips, so that figures and bars stand out. Test: made blurred and small, the fighters are still the first thing seen |
| Style | `rd_pro__painterly`, with the matching strip of the app and the kept pilot pictures as `reference_images` |
| Night | Not ordered. A dark blue layer in CSS does it |
| Files | `app/assets/art/fights/<name>.png`, 32 colours or fewer, in `app/sw.js` |

**The 16.** Put each after this opening:

> 16-bit console era pixel art battle background, side view, painted to every edge, open empty flat ground across the lower third, large simple shapes, soft muted distance, one light from the upper left, no people, no creatures, no text, no letters, no borders

| No. | Name | What is in it | Note |
|---|---|---|---|
| H1 | `forest` | a pine clearing, tall dark trunks at both sides, green haze behind | Keep the one in the app as reference |
| H2 | `swamp` | a low muddy bank, still green water behind, two leaning trees at the far sides | **Pilot** |
| H3 | `town` | a cobbled square at dusk, timbered houses at both sides, a pale sky between them | **Pilot** |
| H4 | `mountain` | a bare stone ledge, far snowy peaks in pale violet |  |
| H5 | `coast` | a wide wet beach, a cliff at the far left, pale sea and sky |  |
| H6 | `desert` | flat packed sand, low dunes, one broken arch far off |  |
| H7 | `arctic` | a flat snowfield, blue ice walls at both sides, faint green light in the sky |  |
| H8 | `graveyard` | a worn path of grey earth, leaning stones at the sides, a low moon |  |
| H9 | `underground` | a cave floor of flat rock, blue crystals at the sides, darkness behind |  |
| H10 | `planes` | a floating slab of red rock, a pale violet whirl far behind |  |
| H11 | `hall` | a dungeon hall, flagstones, two torches on a stone wall | **Pilot**. Takes the place of E5 |
| H12 | `crypt` | a low vault, stone coffins along the back wall, one shaft of cold light |  |
| H13 | `tavern` | an inn room with the tables pushed aside, a fire at the far left, plank floor |  |
| H14 | `throne` | a castle hall, long plain floor, tall windows, banners with no signs on them |  |
| H15 | `sewer` | a brick tunnel, a walkway over dark water, one grate with light |  |
| H16 | `deck` | the deck of a ship, rails and ropes at the sides, sea and sky behind |  |

**How to order, in three goes**

1. **Pilot: swamp, town and hall, four tries each.** Put them in, look at them on a real phone with a full fight
   in front. Change the opening words if they are too busy.
2. **The other eight lands**, with the kept pilots as references.
3. **The other five indoors.**

**What it costs.** Read on 1 January 2027 in [Retro Diffusion's own examples](https://github.com/Retro-Diffusion/api-examples):
Pro is $0.18 a picture up to 256 pixels and $0.26 above that, Core is $0.10 at any size. With four tries each:

| | Pro | Core |
|---|---|---|
| Pilot, 12 tries | $3.12 | $1.20 |
| All 16, 64 tries | $16.64 | $6.40 |

Start on Pro, as the strips were. Ask the price first with `check_cost: true`, which is free. Read the terms again
before the order: those in `ATTRIBUTION.md` are of 22 December 2026.

**What the pilot taught.** It cost $3.12, as written above. The seed and the words of each are in `docs/art-sources.json`.

- **Look at a reference before it is sent.** `moments/down` has a sword on the floor, and so had all four halls. It is covered in the one
  that was kept, with floor from the same picture. Send `fights/hall` for the rooms indoors, and nothing with a thing lying in it.
- **Say the colours of the leaves.** Three swamps of four came back as a wood in autumn. For H1 add "dark green needles only, no autumn colours".
- **The opening words hold.** The ground is empty and flat in all twelve, and names and bars are easy to read in front of it.

**What it weighs.** The three are 22 to 28 KB each, so all 16 come to about 420 KB. Every file is fetched when the app is installed.
`tests/test_art.py` has a limit of its own for this set: 48 KB each and 700 KB in all.

**How it is put in:** the DM picks the place where the fight is set up (`where` on the fight), and it starts with the land of the region. A name
the phone does not know falls back to the land of the region, and a land with no large picture to its strip. The name of the place goes to phones
only with the fight itself: before initiative it could say where the party is about to be led. A new one needs its file, its name in
`ART.fights` (and in `FIGHT_PLACES`, for a place that is no land) in `app/ui/art.js`, a line in `app/sw.js` and its order in `docs/art-sources.json`.

## Sources

- [Retro Diffusion API examples](https://github.com/Retro-Diffusion/api-examples)
- [Retro Diffusion API guide](https://www.retrodiffusion.ai/app/guide/api)
