# Action plan: the player's phone, laid out from the research

Written 2026-12-29, against 3.15.2 (`d928533`). It starts from your research notes on how a small
screen is laid out, reached and read. **Built in 3.17.0**, but for the four places and the feet of the arena
(`docs/ACTION-PLAN-ARENA.md`), which the scene has room for. The drawings are in
[PHONE-LAYOUT.html](PHONE-LAYOUT.html). The fight and the talk screen come first, and the
other player screens follow the same frame, in the order of section 6.

## 1. What the research says, and what it means here

Your notes cover five kinds of model. Three of them tell us how to lay out a screen. Two describe
what the browser already does for us.

| In your notes | What it says | What I added | The rule we take |
|---|---|---|---|
| The thumb's reach | The easy targets lie in an arc around the thumb | In a count of 780 people using a phone in the street, 49 in 100 held it in one hand, 36 held it in one and touched with the other, 15 used two thumbs. The bottom corners and the far top are the least accurate | Three bands. The top is for reading, the middle for looking, the bottom for doing. Nothing a turn needs is in a corner or at the top |
| Fitts's law | A tap takes longer the farther and the smaller the target | For fingers a second thing counts: a finger is not exact, however near the target. Small targets cost errors, not only time | What is pressed on a turn is at least 48 pixels high and as wide as half the screen. Everything else is at least 44 |
| The steering law | A drag takes longer the longer and narrower its path | A swipe through a row of cards is such a path | Nothing a turn needs is reached by a swipe or a drag. A row that scrolls sideways may only show more of what is already there |
| Information foraging | People weigh what they will gain against the taps and scrolling it costs, and follow the "scent" of a label | A button that says what will happen is tapped once. One that does not is tapped, read, and left again | Every button on a turn says what it will do before the tap: reaches, Disadvantage, 15 feet short |
| Hub and spoke | On a phone, scrolling costs so much that people go back to a hub | A sheet that rises from the bottom is a spoke that keeps the hub in sight. Guidelines warn against a sheet on a sheet, and against a sheet as tall as the screen | The room is the hub of a fight. Details open in one sheet from the bottom, never two, with a button to close it |
| A scale for letters | Sizes that grow by one ratio read as an order | The app uses 16 sizes on the player's screens | Six sizes, each about 1.22 times the last: 13, 15, 18, 22, 27, 34 |
| Constraint solvers, box trees | How a layout engine places boxes | The browser's own grid and flex are such an engine | Nothing to build. We state the layout as rows with one row that stretches |
| Rubber bands, gliding scroll, tiles, hit testing | How a browser scrolls and draws | They work only if a page scrolls the browser's own way | Nothing to build, and one rule: no scrolling of our own making |
| Hyperbolic browsers | A way to show thousands of pages at once | The player has five places | Does not apply |

One thing your notes do not cover, and the measurements show: **a thing shown twice costs twice
the room.** Hit points stand at the top of the fight room and again in the middle of it.

## 2. Today, measured

The app as it is, in a browser 360 pixels wide and 740 tall, with a level 5 wizard and a fight on.

| Screen | Screens long | Things to press | Smaller than 44 pixels | Sizes of letters |
|---|---|---|---|---|
| Fight room | 1.8 | 38 | 0 | 8 |
| Now | 2.1 | 30 | 0 | 8 |
| Hero | 4.8 | 65 | 0 | 13 |
| Pack | 1.5 | 25 | 3 | 6 |
| Market | 1.5 | 18 | 1 | 5 |
| Story | 2.5 | 28 | 1 | 6 |
| Roleplay | 2.0 | 19 | 0 | 5 |
| Party | 1.7 | 11 | 0 | 9 |

**The sizes of the buttons are already right.** Five things in all are under 44 pixels.

**The order of the rows is what is wrong.** In the fight room, at "Your turn!", not one of the
wizard's nine attacks is on the first screen. The first starts under the menu. End turn is 214
pixels below the bottom of the screen. Before the first attack come the turn banner, the turn
order, a row of what is used, the hit points, the tabs and the roll mode.

## 3. The frame

Every player screen gets the same three bands.

| Band | Where | What goes there | What never goes there |
|---|---|---|---|
| **Read** | The top 100 pixels | Who you are, how you are, whose turn it is | Anything a turn needs pressed. Hit points are the one thing pressed here, and they are big |
| **Look** | The middle. The only band that stretches | The scene, or the page's own content | Small buttons |
| **Do** | The bottom, above the menu | What you can do now, largest and likeliest first | Reading matter longer than two lines |

- **One screen for one moment.** What a turn needs fits a phone 360 by 640 with no scrolling.
- **Four buttons, then More.** The three likeliest things and a fourth that opens the rest in a
  sheet. Which three: the ones the player pinned (section 5a).
- **Either hand.** The buttons run the width of the screen, so a left thumb reaches as well as a
  right one.
- **One sheet at a time**, never taller than three quarters of the screen, with a close button
  and the phone's own Back.

## 4. The fight room, row by row

Drawings 2 and 3 of the layout page. Heights are for a phone 640 tall; on a taller one only the
scene grows.

| Band | Row | Height | What it holds | What it replaces |
|---|---|---|---|---|
| Read | The hero's bar | 56 | Name, hit points, AC. A tap on hit points changes them | The same bar. The second hit points box in the room goes |
| Read | The turn | 44 | Round, whose turn, who comes next | The banner and the row of cards, 200 pixels today |
| Look | The scene | 212 and up | The four places | The row of cards |
| Do | The words | 48 | What a tap on a foe means. Any Advantage or Disadvantage, with "Change" | The roll mode row. It opens from "Change" |
| Do | Tabs | 44 | Act, Powers, Items, Checks | The same tabs |
| Do | Four buttons | 120 | Three likeliest, and More | A list of every attack and spell |
| Do | End turn | 56 | With what is left of the turn written on it | The row of what is used, and End turn at the foot |
| | The menu | 60 | Five places | The same |

**What moved out of sight, and where it went.** Speed and spell DC go to the Powers tab.
Conditions show as marks on the hero's own figure and open on a tap. "Everyone in the fight" is
the scene. The table's dice go to the Checks tab.

**Before and after, on a phone 360 by 740.**

| On "Your turn!" | Today | Planned |
|---|---|---|
| Attacks on the first screen | 0 of 9 | 3, and More for the rest |
| End turn | 214 pixels below the screen | On the first screen |
| Fits a phone 640 tall | No | Yes |
| Places for hit points | 2 | 1 |

## 5. The talk screen

Drawing 4. The same frame: the person, their patience and their objection are read and looked
at; the ways to speak are done. Three ways and More, the likeliest by the hero's role. It has no
tabs and no End turn, so the room it saves goes to the scene.

## 5a. Gamed up: what phone role-playing games do

You chose three and More, with each player pinning their own three, and asked for more of a game
about it. I read how phone role-playing games lay out a battle. We take the habits, never a
game's own look, names or pictures. Drawings 5 to 7 of the layout page.

| The habit | Where it is seen | What we take | What we leave |
|---|---|---|---|
| Upright screen, one hand, commands at the bottom | The phone versions of a long-running series were rebuilt upright so one hand can play | Our frame already does this | Their menu covers the monsters, which players complain of. Ours never covers the scene |
| Turn order as a row of faces | A popular space role-playing game shows who acts next as a strip of portraits | Five small faces in the turn row: class figures for heroes, the plain shape for foes | A speed number on each. The DM runs the order here |
| One strong colour | A stylish series keeps one colour for its whole menu. Its own director says it was "impossible to read at first" | The hero's class colour on the command to press. Everything else stays parchment | Slanted, moving menus. Words stay level and still |
| What is learned stays shown | One series shows each foe's weak points as "?" boxes that turn into marks once found, and keeps them | A mark on a foe for what the DM has shown: resists fire, is frightened. It stays for the fight | Guessing boxes. The app does not hint at what the DM has not shown |
| A turn's resources as tokens | Boost points drawn as dots | Action, Bonus and movement as three gems on End turn, with their words. Spell slots as dots on the command | |
| A hit you can feel | Numbers that jump, a flash, a shake | A number jumps off the foe when the DM lands the hit, the foe flashes once, and the words say it too | A shaking screen. It is the effect most likely to make people feel ill |
| Auto battle, timed button presses | Many phone games | Nothing. The table plays the turn | All of it |

**Your three.** Three slots, numbered, kept with the hero, so they are the same on every phone
that hero is opened on. A slot may hold an attack, a spell, a power or an item. In More, Pin and
then a slot puts it there. **A slot never moves by itself.** When its command cannot reach, it
stays in its place and says why, so the thumb learns where each one is. Until a player pins
anything, the app fills the slots by the hero's role.

**Movement and sound, with care.** Every effect also shows as words, so a phone with effects off
loses nothing. Where the phone asks for less motion, the number appears without jumping and
nothing flashes. No flash covers the screen. The sounds are the 25 already listed in
`docs/SFX-HANDOFF.md`.

**Pictures.** The command drawings are the app's own line drawings, so nothing new to generate.
The turn faces are the class figures of set E, made small. The damage bursts are already in
set G of `docs/ART-HANDOFF.md`.

**Wiring.** One new thing is kept: `pins` on the hero, a list of up to three, written only by
that player's own phone. Nothing else changes in who writes what.

## 5b. The forecast: what a command will do, before it is used

You asked how one well-known computer game of these same rules shows odds, spell details and
predicted results. Drawings 8 to 10 of the layout page.

| What that game does | How players took it | What we take |
|---|---|---|
| A chance to hit, as a percentage, on the target before you commit | Liked and relied on. But players who miss "84%" several times stop trusting it, because the screen does not say it was 60% with Advantage | The chance, **and** the number needed on the die, **and** the reason for any Advantage or Disadvantage in words |
| A box of facts for every spell: range, area, how long, save, Concentration, casting time | Works | A spell card with the same six facts in the same six places for every spell |
| A mark when a spell is cast at a higher level | Works | A row of the slots you have left, each saying what it changes |
| Numbers in the spell box that did not match what was rolled, for months | The press called it a major fumble. A wrong forecast is worse than none | **The forecast and the roll come from one piece of code**, with a test that runs every attack and spell through both |
| The sum behind a roll, found only by hovering over the log | Players ask for it to be shown without hunting | The sum on the result itself: "14 + 7 = 21. Hit." |
| Predicted damage and the chance of an effect | Missing from the game. Players built add-ons for it | The damage as lowest to highest and about how much. For an effect: what it does, the save, and what a save changes |
| An add-on that hides all odds, and a setting that hides foes' health | Some tables want to play by feel | The DM chooses what players see |

**Ready, then roll.** The first tap on a command readies it: the forecast takes the place of
the words and the tabs, the scene shows who is inside a blast, and the button becomes "Roll" with
"Back" beside it. The second tap rolls. Back spends nothing. This is one tap more than a bare
button, and it is the tap that stops a spell slot spent on the wrong foe.

**What the forecast holds, always.** These need nothing the player does not already know:
to hit bonus, damage from lowest to highest and about how much, the save and its number, range
and whether it reaches, who is inside an area with **friends named in red**, Advantage or
Disadvantage with its reason, what it costs, and any warning: "ends your Concentration on
Bless", "walking away draws a strike from Wolf 2".

**What only the DM can let out.** A percentage is worked out from the foe's Armor Class or
save, and a player who sees "64%" can work the Armor Class back out. So odds have three
settings, chosen by the DM for the table: **numbers**, the default; **words**, "Likely",
"Even", "Unlikely"; and **hidden**, where the forecast shows only the hero's own side. The DM's
page says plainly, beside the switch, that numbers let players work out a foe's Armor Class. The DM's page
works the odds out and sends only the answer, never the foe's numbers. A mark for "resists
fire" appears only once the DM has shown it; the forecast never halves damage for a thing the
player has not been shown.

**Wiring.** One new function, kept with the arena rules, gives the forecast and is the same one
the roll uses. One new switch on the table, `odds`, written by the DM's page. Odds for an aimed
foe go out with the fight under a name players may read. Nothing else changes in who writes
what.

## 6. The rest of the phone, later

The same frame, screen by screen, worst first by the measurements above. All are now laid out,
in sections 6a to 6g. Each is a piece of building work of its own and none is started.

| Order | Screen | What the measurement shows | What the frame asks |
|---|---|---|---|
| 1 | Hero | 4.8 screens long, 65 things to press, 13 sizes of letters | Laid out in section 6a |
| 2 | Story | 2.5 screens | Laid out in section 6b |
| 3 | Now | 2.1 screens | Laid out in section 6c |
| 4 | Roleplay | 2.0 screens | Laid out in section 6d |
| 5 | Party | 1.7 screens, 9 sizes of letters | Laid out in section 6e |
| 6 | Pack and Market | 1.5 screens, 4 things under 44 pixels | Laid out in sections 6f and 6g |
| 7 | Every screen | 16 sizes of letters in all | The six sizes of section 1 |

## 6a. The Hero screen

Drawings 11 to 14 of the layout page.

**Today, measured** at 360 by 740 with a level 5 wizard.

| Tab | Length | Things to press |
|---|---|---|
| Numbers | 3,575 pixels, nearly five screens | 87 |
| Spells | 1,248 pixels | 25 |
| Features | 859 pixels | 15 |

On Numbers the first screen is the name, a large flask, AC and the two rest buttons. Hit points
and AC are already in the bar above it. Abilities begin on the second screen, attacks on the
third, skills on the fourth. The roll mode sits on the second screen, two screens from the skills
it changes.

**The hub.** One screen, 640 tall, that does not scroll.

| Band | Row | Height | What it holds |
|---|---|---|---|
| Read | The hero's bar | 56 | As everywhere: name, hit points, AC |
| Read | Who you are | 48 | Name, level and class, Inspiration |
| Look | The hero's page | 171 | The figure, four numbers, and the six abilities with the best one marked |
| Do | What needs you | 44 | Shown only when there is something: "2 choices to make" |
| Do | Six doors | 200 | Checks, Attacks, Spells, Features, Defences, Rest |
| | The menu | 60 | Five places |

**Each door says what is behind it**, so nobody opens one to find out: "Best: Arcana +7",
"9 of 9 slots", "Hit dice 5 of 5". A door with something waiting carries a mark.

| Door | What is behind it | Today it is |
|---|---|---|
| Checks | Skills, abilities and saves, on three pages of one screen each | Three panels across four screens |
| Attacks | Every attack, each with its forecast | One panel on the third screen |
| Spells | Slots as dots, then spells by level, each opening its spell card | A tab |
| Features | What the class and species give, and choices still to make | A tab, and a banner |
| Defences | Saves, hit dice, resistances, conditions | A panel on the fifth screen |
| Rest | Short rest, long rest, and what each gives back | Two buttons on the first screen |

**Ready, then roll, here too.** A tap on a skill readies it in a sheet: the bonus and where it
comes from, the number needed and the chance when the DM has asked for a check with a number,
then Normal, Advantage or Disadvantage, then Roll. The roll mode is where it is used, and it no
longer stays switched on for the next roll by mistake.

**What moves.** The large flask goes: hit points are in the bar on every screen, and a tap there
changes them. Rest moves behind a door, because it is used a few times a night and should not sit
where a thumb lands. "Tonight: your blows and your luck" moves to Story.

**Before and after.**

| | Today | Planned |
|---|---|---|
| Length of the first page | 4.8 screens | 1 |
| Taps to roll a skill | Scroll three screens, set the mode a screen away, tap | Checks, the skill, Roll |
| Places for hit points | 2 | 1 |

**Wiring.** Nothing new is kept and nothing changes in who writes what. The forecast for a check
is the same function as for an attack.

## 6b. The Story screen

Drawings 15 to 18 of the layout page.

**Today, measured** at 360 by 740. The screen is 1,847 pixels long, two and a half screens,
before a single thing has happened, and it grows with every one.

| Panel | Starts at | Height | Things to press |
|---|---|---|---|
| The story so far | 128 | 265 | 1 |
| Journal | 409 | 348 | 5 |
| Open threads, and three ways to export | 772 | 335 | 3 |
| Deeds | 1,123 | 261 | 0 |
| Timeline | 1,400 | 291 and up | 9 |

- **What happened is last.** The timeline is at the bottom, under four panels.
- **The button to add a journal entry is under the menu** on the first screen.
- **Nine filters in one row that scrolls sideways.** The research says a sideways drag is the
  slowest way to reach a thing.
- **Three export buttons** sit in the middle of the page, where a thumb passes on every scroll.

**The hub.** One screen that does not scroll.

| Band | Row | Height | What it holds |
|---|---|---|---|
| Read | The hero's bar | 56 | As everywhere |
| Read | Where you are | 48 | Story, with Chronicle and Roleplay as today |
| Look | Tonight | 286 and up | The newest four things, newest first, a deed shown on the thing that earned it. Then "Earlier" |
| Do | Write | 54 | One long button. It opens the journal sheet |
| Do | Four doors | 136 | Loose ends, Deeds, Your night, Whole story |
| | The menu | 60 | Five places |

| Door | What it says | Behind it | Today it is |
|---|---|---|---|
| Loose ends | How many, and the newest | Promises and people met, each with what was said | A panel on the second screen |
| Deeds | How many, and the newest | Every deed with its badge and how hard it was | A panel on the second screen |
| Your night | Hits, misses, best roll | Your blows and your luck, with the charts | The foot of the Hero screen, and a chart panel here |
| Whole story | How many things | Everything by session, newest first, and Share | The timeline, and the export buttons |

**Writing.** The sheet holds the words, who can read them as three choices side by side, and
"Add to tonight". It stops above the phone's keyboard, so the button is never under it. "Mark
session start" is used once a night, so it moves to the Whole story page.

**Whole story.** Three switches in place of nine filters: Notable only, Kind, and whose story.
Kind opens its nine choices in a sheet. Share holds the three exports.

**Gamed up.** A deed appears on the thing that earned it, with its badge. Each session has a
heading, so a campaign reads as chapters. Each kind of thing has its own mark, a shape as well as
a colour.

**Before and after.**

| | Today | Planned |
|---|---|---|
| Length with nothing recorded | 2.5 screens | 1 |
| Where the last thing that happened is | The bottom, 1,400 pixels down | The top of the first screen |
| Taps to add a journal entry | Tap the box, type, scroll to find the button, tap | Write, type, Add |
| Filters reached by a sideways drag | 9 | 0 |

**Wiring.** Nothing new is kept and nothing changes in who writes what. Today only a player's
phone can mark the start of a session. Letting the DM's page do it when the table opens would be
a change of its own, and is not part of this.

## 6c. The Now screen

Drawings 19 to 22 of the layout page.

**Today, measured** at 360 by 740. The screen is 1,557 pixels long, two screens.

| Part | Starts at | Height | Things to press |
|---|---|---|---|
| The world: day, place, weather | 76 | 99 | 1 |
| Hit points, a second time | 189 | 107 | 1 |
| Roll mode | 320 | 70 | 3 |
| What you can do | 403 | 336 | 9 |
| What you can spend | 754 | 310 | 6 |
| Conditions, rests, Inspiration | 1,080 | 203 | 20 |
| Your rolls | 1,313 | 104 | 1 |

- **The last row of spells is under the menu.** Burning Hands and Misty Step cannot be seen
  without scrolling.
- **What waits on you lies over the buttons.** The app already shows a card for a check, a save,
  a trade or a thing handed over. It sits at the foot of the screen, on top of whatever is there,
  one at a time and with no count.
- **The quick button floats over the spells**, on top of Fireball.

**One frame for a fight and for the time between.** Now gets the fight room's rows, in the same
places and at the same heights. When a fight begins the scene changes and End turn takes the
place of the bottom row; nothing else moves.

| Band | Row | Height | What it holds | In a fight this row is |
|---|---|---|---|---|
| Read | The hero's bar | 56 | As everywhere | The same |
| Read | Where you are | 44 | Day, place, weather | Round and whose turn |
| Look | The scene | 212 and up | The place, the party standing in it, and whatever waits on you | The four places |
| Do | The words | 48 | Your last roll with its sum, or how many things wait | What a tap on a foe means |
| Do | Tabs | 44 | Act, Powers, Items, Checks | The same |
| Do | Your three, and More | 120 | The same pinned three | The same |
| Do | Two buttons | 56 | A check, and Rest | End turn |
| | The menu | 60 | Five places | The same |

**The cards the app already has, moved onto the scene.** On Now and in the fight room a card
lies on the scene, in the band for looking, and no longer over the buttons. It keeps its own
answers as buttons, as today, and "Later" as today. New: a count, "1 of 3", and "See all". A card
is answered with a button, never thrown away with a swipe. On the other screens a card stays at
the foot, as today.

| Card | Its buttons | Today |
|---|---|---|
| The DM asks for a check or a save | Roll, Later | There |
| A trade to answer | Accept, Decline | There |
| A thing came into your pack | See it | There |
| A talk opens, a level to take, a word from someone | Go, Later | There |
| A fight begins | To the fight | There, as its own screen |

**What moves.** The second hit points box goes. The roll mode goes into the forecast. "What you
can spend" is the dots on each command, and in full behind Powers. Conditions are marks on your
own figure. Rest and a check get the bottom row. Inspiration stays on Hero. The quick
button is not drawn on Now or in the fight room, where the rows already do its work; on the
other screens it stays, moved clear of the bottom row.

**Before and after.**

| | Today | Planned |
|---|---|---|
| Length | 2.1 screens | 1 |
| Spells hidden under the menu | 2 of 8 | 0. Three pinned, the rest behind More |
| What waits on you | One card over the buttons, no count | Cards on the scene, with a count |
| Same places as in a fight | No | Yes |

**Wiring.** Nothing new is kept and nothing new is sent. The cards are the ones `core/cards.js`
already chooses; only where they are drawn changes.

## 6d. Roleplay

Drawing 23. Today: 2.0 screens, 19 things to press. The first screen is nine buttons for recording
things, and what is still open starts under the menu.

| Band | Row | Height | What it holds |
|---|---|---|---|
| Read | The hero's bar, then Story with Chronicle and Roleplay | 104 | As on Story |
| Look | Loose ends | 240 and up | What is still open, newest first, each saying what kind it is and when |
| Do | What just happened? | 236 | Six buttons, two by three: met someone, made a promise, learned a secret, quest progress, made a choice, went somewhere |

**Settling is a tap on the thing settled.** Today three more buttons, "Kept a promise", "Used a
secret" and "Finished a quest", sit beside the six, and each then asks which one. A tap on the
loose end itself opens its sheet with the fitting answer. Nine buttons become six.

## 6e. Party

Drawing 24. Today: 1.7 screens, 11 things to press, 9 sizes of letters. A picture of the place
fills the top of the screen, each hero has a hit point flask of their own, and two tabs follow.

| Band | Row | Height | What it holds |
|---|---|---|---|
| Read | The hero's bar, then day, place and weather | 100 | The same line as on Now |
| Look | The party | 68 each | One row for each hero: figure, name, class, a bar and a word for hit points, AC, conditions |
| Do | A line of words | 48 | Whether a fight is running. In a fight it is a button that goes to the fight |
| Do | Four doors | 136 | All numbers, Dice at the table, Party chest, Help a friend |

Four heroes fit at 640 tall. With five or six the rows shrink to 56, which fits six at 740; on a
shorter phone the list of heroes scrolls and the doors stay put.
A tap on a hero opens what you can do for them: give something, or help.

## 6f. Pack

Drawings 25 and 26. Today: 1.5 screens with three things in the pack, 25 things to press, and
three of them under 44 pixels: the "Equipped" boxes. Each thing takes about 150 pixels, because
every row carries its own buttons.

| Band | Row | Height | What it holds |
|---|---|---|---|
| Read | The hero's bar, then Carried and Market, and the purse | 104 | The purse is shown on both |
| Read | Three numbers | 44 | Carrying, attuned, how many things |
| Look | The things | 60 each | Picture, name, what it does in a few words, and a mark if it is in hand, worn or attuned |
| Do | Along the bottom | 56 | All, Worn, To use, and "Give or trade" |

**A tap on a thing opens it.** The sheet says what it would do right now ("you are at 20 of 20,
so it would be wasted"), gives its one likeliest use as a big button, and puts Give, To the chest
and Drop below. Six things show on a screen where two do today. The small "Equipped" boxes go:
wearing or holding is a button in the sheet, 48 pixels high.

## 6g. Market

Drawings 27 and 28. Today: 1.5 screens, 18 things to press, one under 44 pixels. A picture of the
place fills the middle of the first screen, and the buttons for selling run off its right edge.

| Band | Row | Height | What it holds |
|---|---|---|---|
| Read | The hero's bar, then Carried and Market, and the purse | 104 | |
| Read | Where you are | 36 | The place, and how its prices run |
| Look | The shops | 84 each | Only shops the DM has opened. Each says what it sells and what you can afford there |
| Do | Two doors | 72 | Sell, and the party chest |

**Buying cannot overspend.** A tap on a thing opens a sheet with a count. The plus locks at what
the purse and the shop allow, and the sheet says so. Under it: the cost, the purse after, the
weight after. A thing the purse cannot reach stays listed with its price struck through, so a
player sees what to save for.

**Wiring for 6d to 6g.** Nothing new is kept and nothing changes in who writes what. Only the DM
opens a shop, as now.

## 6h. Wiring, and the order of building

The diagram, the table of every connection with the test that proves it, a map of where
everything is, and seven flows are in [PHONE-WIRING.html](PHONE-WIRING.html).

**New files.** `app/ui/frame.js` for the three bands, the doors and the one sheet;
`app/ui/commands.js` for your three, More and "ready, then roll"; `app/ui/forecast.js` to draw a
forecast and a spell card; `app/core/forecast.js` for the sums, shared with the roll.

**New things kept.** `pins` on the hero, written by that player only. `odds` in the table's
rules, written by the DM. Odds for an aimed foe go out with the fight.

**What it builds on, unchanged.** The cards (`core/cards.js`, `ui/cards.js`), the hero's bar
(`ui/ribbon.js`), sheets (`ui/kit.js`), trades, shops and the Story.

| Step | What | Shared with Fable design |
|---|---|---|
| P1 | The frame, the fight room and Now, cards on the scene | No. It goes with the arena's first step, which rebuilds the same room |
| P2 | Your three, More, the forecast, the spell card | No |
| P3 | Odds: the DM's switch, worked out on the DM's page | `modes/dm/runner.js` and `tools/table.py` |
| P4 | Hero and Story | No |
| P5 | Roleplay, Party, Pack, Market, the talk screen | No |

The steps are an order, not version numbers. All five were built together, on 2026-12-29, and came out as 3.17.0.

## 7. How we will know it worked

The same measurement, run again on the built screens, as a test that fails when a screen slips
back:

- On "Your turn!" at 360 by 640, three actions, More and End turn are on the first screen.
- A pinned command keeps its slot whether or not it reaches.
- For every attack and spell the app can run, the forecast and the roll agree.
- With odds hidden, nothing a player's phone receives lets the foe's Armor Class or saves be worked out.
- With less motion asked for, nothing moves or flashes, and every result still stands in words.
- Nothing pressed on a turn is under 48 pixels, and nothing anywhere is under 44.
- No sideways scrolling at 360 pixels.
- No more than six sizes of letters on a player's screen.

## 8. Decided

1. **Three and More.** Decided 2026-12-29.
2. **Each player pins their own three.** Decided 2026-12-29. The app fills empty slots by role.
3. **Players see odds as numbers from the start; the DM can turn them down** to words or to
   hidden. Decided 2026-12-29.
