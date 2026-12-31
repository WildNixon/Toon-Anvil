# Toon Anvil: the look, and the rules that keep it

Two apps share one codebase. A player opens **their hero's own book**. The Dungeon Master opens **a working desk**. Nobody should have to read a label to know which one they are holding, or which class is playing.

The art is ours. It takes its feeling from tabletop fantasy: heraldry, spellbooks, tooled leather, stone and candle wax. It never copies Wizards of the Coast's logos, the dragon ampersand, their class symbols, book layouts or paintings.

## Where things hang in the app

| Part of the wiring | What it wears | Decided by |
|---|---|---|
| Shell, ribbon, screen heading (`app.js`, `ui/ribbon.js`) | the seat, then the active hero's class | `data-seat`, `data-class` on `<html>` |
| Now, the fight room, Hero, Pack, Market, Story, Party, Build and solo Combat | the class | `ui/class-themes.css` |
| Stage, Screen, Deck, Prep, World, World book, Story, Mechanics, Setup | the desk | `data-seat='dm'` in `ui/design.css` |
| Lobby, Settings, welcome, join gate | whichever seat is open; plain house style with no hero | the same two attributes |
| Charts (`ui/charts/`) | the tokens of the page they sit on | CSS variables, never a colour in code |

Nothing here changes a rule, a record or a permission. The one new record is the campaign's **chart board**, below.

## The logo

An anvil that is made of a T and an A, with a die over it, and the words Toon Anvil. The small files are in `app/assets/logo`; `design.css` (`.logo`) picks one, and `ui/logo.js` puts it on a page.

- **Two dresses.** Gold and copper for a player, steel with a red die for the DM's desk. The seat decides, never the class: the logo is the same on all twelve bars.
- **Pale and dark letters.** A bar is dark in both themes and takes the pale ones. On a page they follow the theme: the files that end in `-light` are for a light page. No plate, shadow or glow.
- **Three shapes.** The words on one line for a bar or the head of a page, stacked for a title page, the mark alone where words do not fit.
- **Clear space.** A quarter of its height on every side; in a bar, at least 8px.
- **Smallest size.** With words 28px high, the mark alone 16px. Never stretched, turned or recoloured.
- **Where.** The bar at the top, for the DM and for a player on a wide screen. On a player's phone that bar is the hero's, and the logo must not push it: there it stands on welcome, the join gate, the Lobby and Settings, and the mark takes the place of the figure while there is no hero. On the DM's phone the mark alone is in the bar.
- **The name.** It is a picture called "Toon Anvil" for a screen reader, except where the name stands beside it.
- **Icons.** `tools/make_icons.py` makes every icon and the Windows shortcut's from `docs/logo-mark.png`, on a dark ground, because the face of the anvil is cream.

## Players: twelve classes

A class is told apart by **six things at once**, so colour is never the only one: palette, crest, page pattern, panel frame, heading face, and one line of voice.

| Class | World | Palette (light / dark start points) | Crest | Page pattern | Panel frame | Heading face |
|---|---|---|---|---|---|---|
| Barbarian | hide, bone, embers | rust `#9c2f16`, bone, char | crossed axes over a broken tusk | claw scores in hide | torn, uneven top edge | New Rocker |
| Bard | playbill and velvet | plum `#8a2a6b`, brass | lute and quill | falling notes and ribbon | scalloped top, like a curtain | Almendra |
| Cleric | chapel light | old gold `#86600f`, white, sky | sun behind an open hand | rays from the top centre | round arch | Cinzel |
| Druid | moss and bark | moss `#3f6b2a`, loam | antlers holding a leaf | leaf veins | leaf corners, no hard angle | Modern Antiqua |
| Fighter | steel and tabard | iron red, steel blue `#36566f` | sword over shield | chain rings | riveted plate | Cinzel |
| Monk | rice paper and ink | saffron `#a5520a`, ink | open palm in a brush circle | brush strokes, much empty space | one thin line, one ink stroke | Metamorphous |
| Paladin | white and sapphire | sapphire `#2b4a9b`, gold | winged sword | heraldic lozenges | double gold rule with a keystone | Cinzel |
| Ranger | field map | pine `#23594a`, buckskin | bow and arrow over a paw print | contour lines | stitched leather edge | Almendra |
| Rogue | night and a lifted lock | ink violet `#4a3d66`, poison green | dagger through a keyhole | diamond lattice, one lit | one corner cut away | Pirata One |
| Sorcerer | wildfire blood | scarlet `#b3243f`, orange | flame with a dragon's eye | drifting sparks | flame tongue on one corner | Metamorphous |
| Warlock | the contract | eldritch violet `#5a2e91`, sick green | eye inside a broken circle | tentacle coils | wax seal on the corner | Grenze Gotisch |
| Wizard | the spellbook | arcane teal `#1c6480`, brass | open book under a star | star chart and circles | ruled ledger, brass corners | IM Fell English SC |

Rules:

- The hexes are starting points. The ones that ship must pass the contrast test in both parchment and candlelight.
- Light and dark are both designed. Dark is not an automatic flip.
- A multiclass hero wears the class with the most levels; on a tie, the first class taken. Its other classes show as small crests beside the name.
- Homebrew classes wear the class they are built on if that is known, else the house style.
- In a party list each hero keeps their own crest and colour, whoever is looking.
- Pattern sits behind the page, never behind text in a panel, and never moves.
- Settings has a switch, "Wear my class colours", on by default. Off gives the house style.

### Pictures

Pixel art is for pictures: a class emblem, a thing in the pack, the land, a deed's medal, a page with nothing on it yet. Line drawings stay the only thing on controls. `ui/art.js` is the one door: it draws at a whole multiple of the drawn size, hides the picture from screen readers because a word always stands beside it, and gives nothing at the DM's desk. On Now, no picture stands above the buttons a player needs on their turn. A thing nobody has named is drawn by the name the player reads (`core/itemkind.js`).

## The DM: a working desk

Calm, dense and exact. Neutral stone and slate surfaces, one oxblood accent for the main action, steel blue for links and second actions. No parchment texture, no corner ornaments, no swallow-tail labels. The logo wears steel here; every heading below it is in the sans. A short line of tooled leather along the top bar is the only decoration.

- Panel headings are plain sentences in 17 to 18 px. Tables use lining figures that line up.
- What needs the DM now comes first; reference folds away.
- Red means danger or the one main action. It is never a label's background.
- Status always has a word or an icon with its colour.

## Type

- Heading faces are above. They set names and headings from 20 px up, in sentence case, never body text and never numbers.
- Body: Alegreya for players, Alegreya Sans for the DM and for every control, label, tab and table in both.
- Numbers in tables and charts: Alegreya Sans with lining, tabular figures. Plex Mono stays only for codes, such as the join code and server addresses.
- No label is set in spaced capitals. Nothing a person must read is under 13 px. Form fields stay at 16 px so phones do not zoom.
- Every new face is SIL OFL, self-hosted by `tools/fetch_fonts.py`, and named in `ATTRIBUTION.md`. The app works with no network.

## Charts

One chart kit, drawn as SVG with the page's own colours. Charts answer a question that a person at the table would ask, and the question or the answer is the title.

- Thin marks, round ends of 4 px, 2 px lines and gaps. One axis. Text is in text colours, never in the series colour.
- Two or more series have a legend, and up to four are also named on the chart. Colours follow the hero, foe or faction, never the rank.
- Status colours mean status only, and come with a word.
- Every chart has a tooltip that also opens by keyboard and touch, a short spoken summary, and a "Show the numbers" table.
- No data gives one friendly sentence that says what will fill it. A chart never draws made-up points.
- The kit's palettes pass the colour-blind check on every surface they are used on.

**What players see** (fun first, readable at a glance on a phone): a health flask on a wide screen and the bar at the top on a phone, resources as gems that empty as they are spent, the six abilities as one shape with the numbers on it, how their d20s have landed against an even die, damage dealt, taken and healed tonight, coin over the days, and the party side by side.

**What the DM controls.** Where a chart shows a value the DM owns, the DM changes it on the chart: a faction's standing, a clock, a price dial, a hero's or foe's hit points. The drag, the arrow keys and the typed number all go through the same save the old control used, so the Story and every phone follow.

**The chart board.** The DM picks a question, whose numbers, which nights, the chart's title and its order, and whether the players see it. The board is part of the campaign record: `campaign.board = [{ id, metric, title, form, who, range, shown }]`. The server sends players only the entries with `shown: true`, and a shown chart is drawn only from what that player may already read. A chart that would reveal a hidden clock, a secret faction or a foe's hit points is refused at the source, not hidden on the screen.

## The contract between the parts

```js
// ui/classes.js
CLASSES                      // { barbarian: { id, name, voice, crest, face }, ... } all 12
classOf(character)           // the id to wear, or null for the house style
crest(id, { size, label })   // an <svg>; aria-hidden unless given a label
wearClass(id | null)         // sets data-class on <html>, or clears it
// Any element may carry data-class="wizard" and takes that class's tokens inside it.

// ui/charts/index.js      each returns an element: figure.chart > title, svg, legend, table
flask({ value, max, temp, title })
gems({ items: [{ label, left, max }], title, onSpend })
abilityShape({ scores: [{ label, value, mod }], title })
bars({ rows: [{ label, value, max, colour, note }], title, unit, edit })
diverging({ rows: [{ label, value, colour }], min, max, title, edit })
lines({ series: [{ label, colour, points: [{ x, y, note }] }], title, xLabel, unit, refY })
columns({ groups, series, title, unit })             // grouped or stacked over days or nights
histogram({ counts, expected, title })               // d20 faces
dial({ label, filled, size, title, edit })           // a clock
gauge({ value, bands: [{ to, label, status }], title })   // fight difficulty
// edit = { min, max, step, label: (row) => string, onCommit: async (row, value) => {} }

// core/chartdata.js        pure functions of events and records, no DOM
METRICS                      // { id: { question, forms, needs, playerSafe, build(events, ctx) } }
buildMetric(id, events, ctx) // the exact argument object for the chart it names
cleanBoard(list)             // drops what is not a known entry
```

CSS variables every surface defines: the existing tokens, plus `--heading-face`, `--ui`, `--page-pattern`, `--frame`, `--chart-1` to `--chart-6`, `--chart-grid`, `--chart-good`, `--chart-warn`, `--chart-bad`.

## Checks that hold it

- A test computes every text and control pair for the house style, the desk and all twelve classes, light and dark: 4.5 to 1 for text, 3 to 1 for controls and marks.
- Touch targets are 44 px on a phone. Focus is always visible. Motion stops under "reduce motion".
- No screen scrolls sideways at 360 px.
- A player's phone is one frame (`ui/frame.js`): read at the top, look in the middle, do under the thumb. At 360 by 640 the page itself does not scroll, what is pressed on a turn is 48 px, and letters have six sizes: 13, 15, 18, 22, 27 and 34 px (`tests/test_phone_play.py`). Text boxes are 18 px there.
- Every existing test still passes. Button words, field order and `data-` hooks that the tests use stay as they are.
