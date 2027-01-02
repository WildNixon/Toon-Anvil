# Action plan: the world engine, from a made-up history to your own world

Written 2027-01-01, against 3.34.0. **All seven steps are built.** Sections 1 to 3 say how it was before them.
Four readers went through the engine and the app and ran
them, and two more tried to prove them wrong. What is said here is what stood. Where a number comes from invented
campaigns and not from a real one, it says so.

The aim in one line: **the past of the DM's own regions and factions, with causes, that ends in the world as it stands
today and can be used tonight.**

## 1. What it does now

The engine (`worldengine/`) works out a world year by year: weather, harvests, sickness, trade, towns, ruling houses,
marriages, unrest, wars, battles and sieges, and the climb to great ships. The same seed gives the same history on any
computer. It asks no model and no service, and costs nothing.

The app uses it in **one place**: Story, under the Timeline, "A history for this world". The DM gives a number of years,
a last year, a seed and up to eight names, and gets a list of sentences. Keep puts one on the timeline, hidden from the players.

What works well:

| | Measured |
|---|---|
| It is sound | No fault in any run. The same seed gives the same history twice |
| It is quick | 300 years in about 1.5 seconds, 900 in about 4.5, 1,600 in about 8 |
| It can work on a campaign's own shape | 1 to 32 invented regions ran without a fault in 0.3 to 2 seconds, with the missing facts guessed |
| The DM's word can change history | The code to keep, state, strike and take back an event is finished. The app never calls it |

## 2. What is wrong with it

In the order in which it hurts a DM.

| # | What | Measured |
|---|---|---|
| 1 | **It is not the DM's world.** Always the same eight invented realms in a ring. Only their names can be changed. Regions, factions, ties and people are ignored | Read and run |
| 2 | **The 300 years it offers first hold no war, ever.** The panel promises wars. Realms cannot meet before year 500, and the DM always gets the first years of a young world | 28 seeds, no war |
| 3 | **Peace forgets the war.** Who wins is drawn from luck and size. Battles and sieges are not looked at | 31 of 65 wars went to the side that lost in the field |
| 4 | **The list is long and dull.** | 60 to 79 lines, 24 of them "raised walls". Folded, 18 to 26 are left |
| 5 | **The same three wars in every world.** Who hates whom is written in by hand and the seed does not change it | 42 wars, three pairs |
| 6 | **Nothing is remembered.** After a reload the years, the names and the list are gone. When the campaign's year moves on, or the number of years is changed, every line gets another date and can be kept twice | Seen in the browser |
| 7 | **Kept lines go nowhere.** A kept siege is a sentence. It is on no region and no faction | Seen in the browser |
| 8 | **How things stand today is thrown away.** The engine knows who is at truce, married, sick or in ruins in the last year. The app gets only the sentences | Read |
| 9 | **A long history slows the phones.** | A simple request took 250 to 290 thousandths of a second instead of 1, and up to 2 seconds |
| 10 | **Kept lines count as the DM's own writing** when the app learns how a campaign sounds | 36 kept lines beat the campaign's own book |
| 11 | **Secrets are not marked.** A hidden bloodline looks like any other line | About two in a history |

Finished and never reached by the app: accounts of battles in plain words, a page and a plan for any town, a commander's
plan for a battle. The magic field runs by itself and has no part in the years.

## 3. What it could do for us

| Idea | Verdict |
|---|---|
| A history of the DM's own regions and factions | **The main prize.** Steps W3 and W4 |
| How things stand today, on one card | **Yes, short.** Step W4. Hunger and war would be empty today, so wars come first |
| A kept line that shows on its region and becomes a quest or a rumour | **Yes.** Step W5 |
| "It happened" and "It never happened" | **Yes.** Step W6 |
| The battle told, the ruin as a place | **Yes, last.** Step W7 |
| News of the world each week, beside the faction moves | **No, as first thought.** The engine works in years. In about nine years of ten a campaign-sized world has no line worth telling |
| Prices that follow hunger | **Not now.** No region went hungry in 15 runs, so no price would move |
| Filling the eight names from the campaign | **No.** It looks like the DM's world and is not |
| Seasons and dry years in the daily sky | **Not now.** It can change days that were already played |
| War fronts played year by year on the world map, unrest that turns into revolt, ruling houses with names, magic in the years | **Later.** The most new facts to ask the DM for, and the least use at the table |

The engine is for **the past and for how things stand**. The days between sessions stay with the faction moves, which
already know the campaign. The two do not compete.

## 4. Rules that hold in every step

- The engine **offers**. It never changes a region, a holder, a price, a tie or a note by itself.
- Where the history and what the DM wrote differ, the DM's word holds.
- A guess is shown as a guess, and the DM can put it right.
- What is kept of it is in **one field of its own on the campaign**, and the server takes that field out of what a player
  gets. Today a new field reaches every phone unless somebody names it, so each step has a test that it does not.
- **No old campaign changes** until its DM presses something. Kept lines are never rewritten.
- Changing the engine changes old histories. So all changes to the engine come in step W2, before the DM's own world is built on it.

## 5. The steps

Each is of use by itself.

### W1. The history panel, put right

**Built.** 16 to 21 rows for seeds 1 to 4. A phone's request takes about 4 thousandths of a second while 1,600 years are
worked. At least 900 years are always worked and the last ones shown, in place of 600 years before the ones asked for: so a
longer asking changes no date. The price is about five seconds for any history.

| | |
|---|---|
| The DM gets | About 20 lines in place of 70, the great ones first. An old world with grudges in place of a new one: the engine works the early centuries and shows the last ones. The list is still there after a reload. A secret says that it is one |
| To build | Fold what repeats ("24 towns raised walls"). Work 600 years before the ones shown. Keep the years, the last year, the seed and the names on the campaign, with the last year fixed when it is first made. Know a kept line by what it is, not by its date. Mark it as the engine's, so that it does not teach the app the DM's voice. Work long histories in a process of their own |
| It is done when | A browser test makes, keeps and reloads, and the line still says Kept after a year has passed. 25 rows or fewer for seeds 1 to 4. A war in at least 9 of 12 seeds (10 of 12 when tried). A phone's request stays under 50 thousandths of a second while 1,600 years are worked. A player's copy has no trace of it |

### W2. Wars that make sense

**Built.** Peace against the field in 19 of 238 wars (53 of 135 before). One to four wars in all of 40 seeds tried. A war is no
longer drawn year by year: each 120 years have one, in a year drawn for it, because no yearly chance got past eight worlds
in ten. Not met everywhere: eight different pairs at war in ten seeds is the most this map allows, and some tens of seeds
have six. `python tools/world_grade.py` measures it.

| | |
|---|---|
| The DM gets | The side that wins in the field usually gets the better peace, and the line says why. Other enemies in another world |
| To build | **First a grader**: ten seeds, and it counts wars, peace against the field, repeats and faults. Then peace that reads battles and sieges, enemies drawn from the seed, and how often war comes |
| It is done when | Peace against the field in one war of five or fewer (about one in two now, 10 of 63 in a trial). One to four wars in 300 years in 8 of 10 seeds. No faults |

### W3. A history of my regions

**Built.** Up to 40 regions. Not met everywhere: eight regions take under 2 seconds, but 32 take about 4, and 6 to 7 when
nobody holds any of them. How large a place is, how many days apart two places lie and how the weather is shared out are
first guesses that nobody has played. The engine's own setting, its houses and its family lines are not told of your regions.
How often war comes goes by no land: two or three in 300 years for all your regions together, in years that the seed alone
draws. So thirty regions see no more war than three, and what you put right changes who fights, why and how it ends, but
not the year. No war begins so late that it is still on in the last year, but for those that you say are on today (W4).

| | |
|---|---|
| The DM gets | The same panel, about the places the party can visit |
| To build | A bridge from the campaign to the engine: region to province, faction to realm, land that nobody holds to "free lands". One page that shows what was guessed: who touches whom, how big, on the coast or not. The DM puts right what is wrong. An imported map already knows its borders and its people, so there it is read and not guessed. Inside, regions have plain marks for names, so a new name changes nothing and "District 9" works |
| It is done when | 1, 3, 8 and 32 regions, names with digits and land that nobody holds all run without a fault in under 3 seconds. A new name for a region gives the same history. Every line names only what is in the campaign. The campaign is the same, byte for byte, after a run. Under four regions it says that the history will be thin |

### W4. It ends in today

**Built.** In ten seeds on three invented lands every war of today was still on in the last year, with a battle or a siege
told, when the two share a border. Two that do not touch have a war and no battle, and the panel says so. A war of today
began two to six years before the last. That, and that rivals and allies have stood so for 40 to 160 years, are first
guesses. For the history "friendly with", "protects" and "vassal of" are all allies. A town that falls in such a war is told
as won back, so that who holds what is as in the campaign.

| | |
|---|---|
| The DM gets | "At war with" on a faction now has a beginning, battles and a cause. One card, "How things stand", of six lines at most |
| To build | A table from the app's ties to the engine's, which the DM confirms. A war of today is stated to the engine and held open to the last year. The card reads the last year |
| It is done when | In ten seeds each war of today is still on in the last year, with a battle or a siege told (1 of 5 stayed open when tried). Who holds what is the same as in the campaign. No empty heading |

### W5. A kept line is of use tonight

**Built.** "From its history" on a region's page has the kept lines, the latest first, with why. The region is read from
the ids a line was kept with and is not written on it again, so lines that were kept before stand there too. A war between
two factions stands on the regions they hold. Offers: prices 10 or 20 in a hundred dearer after a siege, a town taken, hunger, a bad
harvest, a sickness or a cut trade road of the last ten years, and a tie between two that fought and have none. How dear is a first guess.
A tie made so is not read back into the history. Nothing of a made-up realm stands on a region.

| | |
|---|---|
| The DM gets | A kept siege stands on its region's page and becomes a quest or a rumour with the buttons that are there |
| To build | The region on the kept event, and the rest of its meaning where only the DM sees it. A question before a line goes to the players that names a faction or a place they do not know. Any change to a price or a tie is an offer with Undo, in a list of its own: the faction turn empties the one it has |
| It is done when | A browser test keeps a line, finds it on the region and makes a quest of it. A player's copy has no cause, seed or subject |

### W6. It happened. It never happened.

**Built.** What can be struck: a war with its battles and peace, a battle, a siege, a town taken, a retreat, a sickness, hunger, a
failed harvest and a ruin. Not a peace, a marriage or a choice of a house: those follow from others. What is struck stays away for some
years (a ruin for 30), because tried without that it often came back the next year. What can be stated is a war, and who attacked
and why is the engine's. It cannot be one so late that it would still be on today: that is said under "How your
factions stand". One that does not fit when it is made is not saved and says why. Up to 40 of them. Made-up realms have none.

| | |
|---|---|
| The DM gets | Strike a war that does not fit, or state one of their own, and the years after follow |
| To build | The finished rulings, kept on the campaign. When the map has changed since, each old ruling is tried again and the ones that no longer fit are listed. Kept lines that are no longer in the history are marked, not changed |
| It is done when | Strike a war and it is gone with its peace. Take that back and the first history is there again. No ruling is lost without a word |

### W7. Open a line

**Built, with two differences.** The battle is not fought again when the DM asks: its account is taken down while the years are
worked, so it cannot differ from its line. And the DM types who led, which is a name in the telling and changes no
winner. An account has five sentences at most. A town is told in two or three sentences, as it stands in the last year, and it says
that all inside it is invented. A ruin that has been built again since is saved as the town and not as a ruin.

| | |
|---|---|
| The DM gets | A battle told in a few sentences, with their own commander. A ruin with its year and its cause, as a new hidden place, which then has a living map like every scene |
| To build | The battle fought again from its own seed when the DM asks. The town page in fewer words, and "Save as a place" |
| It is done when | The battle told has the same winner as its line, for every battle in ten seeds, in under a second. A place with the DM's words in it is never written over |

### Realm packs: the world it is set in

**Built: the maker, and its first uses.** "The world it is set in" on Story. `app/core/realm.js` has the form of a pack,
`tools/realm_facts.py` asks the free sources. The app ships with no facts of any setting, because the settings belong to
their publishers and this repository is public. The DM makes the pack out of their own books, and it stays with them.

| | |
|---|---|
| What the free sources have | Forgotten Realms: about 840 things, half of them with the land they lie in. Greyhawk: about 80, most of them gods. Dragonlance: about 80. Eberron, Ravenloft, Dark Sun, Spelljammer, Planescape and Exandria: next to nothing, so there it is the books alone |
| Used by | The history (borders), the helper (facts about the names in what is asked, and what is not in the world), regions, factions, the timeline |
| Not yet | Known events that the history has to keep to: W6 can take a war, and no more. Names, art and voices in the manner of the world. The calendar of a setting. A check of what the DM wrote against the pack |
| First guesses | What is a place, a faction, a person or a god is read from a book's headings. Nobody has tried it on a real setting book yet |

## 6. Order, and what it touches

W1 and W2 can be built side by side. W3 needs both. W4, W5 and W6 need W3, and W7 comes last.

| Step | Size | Files |
|---|---|---|
| W1 | Small | `tools/world_history.py`, `app/modes/dm/worldhistory.js`, `serve.py`, `tools/table.py`, `app/core/book-voice.js`, `app/core/transfer.js` |
| W2 | Medium | `worldengine/relations.py`, `campaign.py`, `age.py`, `history.py`, a grader in `tools/` |
| W3 | Large | A bridge in `tools/`, its page in `app/modes/dm/`, `app/core/world-file.js` |
| W4 | Medium | The bridge, `tools/world_history.py`, the panel |
| W5 | Medium | `app/core/history-use.js`, `app/modes/dm/region-history.js`, `region.js`, `app/core/moves.js`, `world-land.js` |
| W6 | Medium | `tools/world_bridge.py`, `tools/world_history.py`, `serve.py`, `app/modes/dm/history-lines.js`, the panel |
| W7 | Medium | `worldengine/campaign.py`, the bridge, `app/modes/dm/history-lines.js`, `map-room.js` |

`serve.py` and `tools/table.py` are read by somebody who did not write the change, as always. A new file, door or record
goes into [WIRING.html](WIRING.html) in the same change.

## 7. For you to decide

1. **Where to start.** Decided: W1 and W2 together, then W3 and W4, then W5 to W7.
2. **How much war.** Built: two or three in 300 years, sometimes four. More makes a grim world, fewer a quiet one.
3. **Guesses.** Built: the app guesses who touches whom and how big a region is, and you put it right on one page. The
   other way is to ask you for everything first.

## 8. Not known yet

- No real campaign and no real imported map was run. The campaigns in the trials were invented, on a plain grid.
- The engine's 600 or so numbers are first guesses. The grader of W2 measures the wars. Nothing measures the rest yet.
- W1 was not run on Windows or a Mac by hand. The tests on GitHub do that.
