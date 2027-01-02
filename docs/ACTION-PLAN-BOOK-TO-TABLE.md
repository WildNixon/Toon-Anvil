# Action plan: an adventure book that can be played the evening it came in

**Status: built, A to H.** Written 2027-01-02, against Toon Anvil 3.34.1 and the main version of that day. Section 1 says what came of it.

A table brought a large published adventure in, played one evening, and then had the campaign repaired by hand, with
scripts. The handoff of that repair stays with the person who wrote it, because it names somebody else's book. This plan
takes each fault of it and puts the repair into the app, so that the next book needs no scripts.

No title, name or text of a book is in here, and the tests use invented adventures only.

How each point is known:

- **Counted**: the same adventure, as an old scan, was read and brought into a throwaway copy of today's app.
- **Shown**: made to happen with a line of code.
- **Read**: followed through the code, not made to happen.
- **Told**: it is in the handoff, and was not seen here.

The handoff's own numbers come from a cleaner copy of the book (872 scenes). The scan gave 98, because most headings
in it were not taken for headings (group H). So the two sets of numbers are not to be held against each other.

Sizes: S is under about 50 lines, M a few hundred, L more.

## 1. What came of the import, today

| | Before | After, the same scan | How known |
|---|---|---|---|
| Scenes | 98, with 673 boxes that were none | 879, with 18 boxes | Counted |
| People | 0 | 74 ticked, and more under "Not sure" | Counted |
| Quests | 0 | 10, out of sentences, not ticked | Counted |
| Maps | a line: "The map is on page 18 of the book" | 11 whole places drawn from the words, and the guide for the true places | Counted |
| Groups | 12, and never more than 12 | up to 40, the less sure ones apart | Counted, shown |
| Regions | 7, of which 2 are only the end of a name: "the City of Bells" becomes "Bells" | 6, with their whole names | Counted, shown |
| Scenes that start a fight | 28 of 98. In 3 of them every foe comes from a table of chances | 135 of 879, and none by a table | Counted |
| Creatures | 21 stat blocks. The commonest people of the book have none, and nobody is told | 28 stat blocks, and a list of who has none with three stand-ins each | Counted |

What is found by its words is a guess: nobody has held the 74 people or the 10 quests against the book one by one.

## 2. The order, in one table

| Group | What the table gets | Size | Handoff |
|---|---|---|---|
| A | Old heroes can go, and only this campaign's heroes count | M | two heroes that stayed; the finished mark |
| B | The number of foes is right, and a table of chances starts no fight | S | false fights, "1d4 + 2" |
| C | Every creature in the text has a stat block, or the DM is told which do not | L | 38 creatures written by hand, most foes not linked |
| D | The maps, drawn again in the app's own look | L | 14 maps |
| E | The people of the book stand in the cast | M to L | 98 people |
| F | Regions, groups and quests that fit | M | 15 regions, 33 groups, 28 quests |
| G | Repairs last when the book is brought in again | L | the scripts |
| H | The reader: headings, boxes to read aloud, misread letters | M to L | 872 to 935 scenes, 22 boxes, 164 slips |

A and B come first: they are small and they give wrong answers during play. C before D, because a map shows the foes.

## 3. The groups

### A. Heroes and the finished mark

| # | What is wrong | What to do | Known |
|---|---|---|---|
| A1 | The only button that deletes a hero is in Build, on the hero who is open there. Nothing on the DM's side says so | "Remove" beside each hero in the Lobby and on the Party tab, with the table open or shut. It asks first. A hero somebody is playing is refused, with "free their seat first" and the button for that | Read |
| A2 | It cannot be undone | The question offers to save the hero's file first. The daily copy is there for 14 days, and the words say so | Read |
| A3 | **The DM's screens count every hero on the computer as the party.** Their mean level decides what the app calls a hard fight, which DC it offers, and "Try a fight out" | The party is who sits at the table. With no table open it is the heroes of this campaign. Heroes of no campaign stand below, under "Others on this computer", with "They play here" and "Remove" | Read |
| A4 | One press on "It is finished" after the first evening, and the campaign is at its end. "Play on" is there, but only on the Wind down board | With scenes still unplayed the question says how many. A finished campaign says "Finished" at the top of every tab, with "Play on" beside it, and hosting it asks | Read, told |

The table in question has its own Remove button as a change to the app's files. A1 makes that unnecessary, and it is
written again here and not copied in.

Touches: `lobby.js`, `party.js`, `screen-mode.js`, `wind-down.js`, a new `app/ui/remove-hero.js`. Nothing in `serve.py`:
it lets the DM delete already, and the refusal for a hero in use is checked there first.

### B. How many foes

| # | What is wrong | What to do | Known |
|---|---|---|---|
| B1 | "1d4 + 2 guards" brings 2. "2d4 guards" brings 5, which is right | Dice with a number added are read whole: the middle, 5 here. Found 11 times in the book | Shown, counted |
| B2 | The app takes the middle and does not say so | The row shows "1d4 + 2" with a button that rolls it | Read |
| B3 | A creature in a table of chances counts as standing there | Inside a table a name is "only named here". A press on the row puts that one in | Shown, counted |
| B4 | Two guards who "fight beside the party" are foes | Words such as ally, beside the party, friendly in the same sentence make it "only named here", with the sentence shown, and the DM can turn it round | Shown |
| B5 | "An ogre waits here" gives no ogre: a creature of the basic rules is linked after a number only. 40 such places for ten common creatures | Link it after "a", "an", "one", "a single" too. Not after "the", which would link half the book | Shown, counted |

Touches: `foesOn`, `countSaid` and `linker` in `app/core/adventure.js`. The living map and the balance run read the same
function, so they come right with it.

### C. Creatures without a stat block

The cause of most of the handoff. Names are linked once, while the book comes in, and only to the book's own stat
blocks and the basic rules. A creature the DM made is not looked at, and one that is added later is linked nowhere.

| # | What | How |
|---|---|---|
| C1 | **Homebrew counts.** | The linker reads the DM's own creatures as well |
| C2 | **"Creatures without a stat block"**, a list on the review and on the page of the book | Names after a number or "a" that end like a creature and have no stat block, with how often and where. Most often first. Words such as days, gold and hit points are left out |
| C3 | **Three answers for each:** "Use this one instead", "Make one", "No creature" | The app offers the nearest three it has by name and kind. One answer holds for the whole book |
| C4 | **"Make one" opens the creature maker filled in** with the name, the kind and the sentences about it. It is marked "Made for this campaign", and its challenge is worked out from its numbers | The DM writes or overrules the numbers. A service is only asked with the DM's press and under the switch for book text |
| C5 | **Link again**, at any time | It lays links into the pages without touching the words. It shows how many first, and can be undone. It runs by itself after an answer in C3 |

A page the DM has written on is linked too, since no word changes, but it is not marked as changed or unchanged by that.

### D. The maps, drawn again

The DM's wish of 2027-01-02: the maps are to be drawn again so that they fit the app, and not copied. A scan is dark, has
smudges, and shows the players the numbers and the secret doors.

What is there: the living map draws a scene by itself, with its rooms, people, foes, light and doors, and it already
takes sizes that the book states. What is missing:

- **One map for a whole place.** A dungeon in a book is many pages, "1. Entrance", "2. Shrine". Each of them is a scene
  with a map of its own, and no map joins them.
- **Where the rooms lie.** Rooms of one page are laid in a row, each leading to the next. The scan has the true
  places, but its numbers are part of the picture: of 11 pages with a map, no room number could be read as text.

| # | What | How | Size |
|---|---|---|---|
| D1 | **The map of a place.** Pages with numbers under one heading become one map, a room for each page. A press on a room opens its scene, and the party moves from room to room | The rooms come from the pages, in place of from one page's text. The DM's changes are kept beside the heading's page | M |
| D2 | **The ways between rooms, from the words.** "A tunnel leads north to area 4" | 35 such sentences were found, and sizes in 101 places. What is read shows its sentence, and the DM signs it off as with sizes today | M |
| D3 | **The scan as a guide.** "Draw this map again" shows the scan with the app's rooms in a strip beside it. Press where each room is. A dungeon of 14 rooms is 14 presses | The page is drawn by `pypdfium2`, which comes with the PDF packages already. The guide is the DM's alone and never leaves the computer | M |
| D4 | **The outline of a room follows the scan.** From the pressed spot the lighter floor is followed to the wall, smoothed, and becomes the shape of the room | To be tried first on three maps. Where it runs out through a door or fails, the room stays a plain shape and the DM drags its corners. **If fewer than two in three rooms come out usable, this step is dropped** | M, unsure |
| D5 | **The look is the app's own:** its grounds, water, doors, stairs, light and furniture. Secret doors and traps are the DM's until found. No numbers for players | `app/core/living-map.js` and `app/ui/map-drawings.js`. New drawings only where a map needs them: web, bridge, waterfall, ledge, fungus | M |
| D6 | **The map of the land.** Places get a pin, a pin opens the place's map, and the road between two pins has its miles | The world map of the app draws lands already. The same guide puts the pins where they belong | M |
| D7 | **It fights.** The squares of a fight on the map use the redrawn rooms | Comes with the living map. To be checked, not built | S |

Nothing of a scan is ever copied into the drawing or sent to a player. A redrawn map of somebody else's book is for that
table, and it is not put into a pack.

D1 and D2 alone give every dungeon a map with no work by the DM. D3 makes it the right one.

### E. The people

Today only a stat block called "Name, Creature" makes a person. Nothing else does.

| # | What | How |
|---|---|---|
| E1 | **The people are found in the text.** Names that speak, want, offer, lead or are met, more than once, with a rank or a trade near them | Free, on this computer. Places, gods, books and groups are taken out by what is known of them |
| E2 | **Each has a card:** role, where they are, what they want, a sentence or two in the book's words with the page, and the stat block the text names for them | Shown in the review with a tick, the surest first. The rest under "Not sure" and not ticked |
| E3 | **They are linked** in every scene they are in, so Talk, the lines and the living map find them | The link step of C5 |
| E4 | **One person under two names** is asked and not decided | The check of names is there already |

All are hidden until the DM shows them. No picture and no voice is made by itself.

### F. Regions, groups, quests

| # | What is wrong | What to do | Known |
|---|---|---|---|
| F1 | "The City of Bells" becomes "Bells" | Keep the whole name where what follows is an ordinary word, or is only ever said that way | Shown |
| F2 | 12 of a kind at most, and the rest is dropped without a word | Up to 40. What is less sure stands unticked, with a count | Shown |
| F3 | Chapters do not know their region | A chapter named for a region, or that speaks of it most, is given to it. Scenes take it from their chapter | Told |
| F4 | No quest in a book without a heading such as "Quests" | Sentences where somebody asks the party for something and a reward or a place follows. Each is a rumour with its giver and its sentence, unticked when unsure | Counted |
| F5 | A name on the back of a heading taken for a group | It needs to be spoken of as people who do something, or stand under a heading for groups | Told |

### G. It lasts

| # | What | Why |
|---|---|---|
| G1 | **Every answer is kept with the book**, apart from the campaign: stand-ins, own creatures, people ticked or not, names put right, the places of rooms | This is D2 of `ACTION-PLAN-PDF-PREP.md`, for adventures |
| G2 | **Bring in again** lays them on, and lists what no longer fits | A scene is known by its heading and its words, so a better reader does not lose them |
| G3 | **"How this adventure stands"**: scenes, foes with a stat block, people, maps drawn, quests, each as found and as working, with the way to what is open | The page for other books has this already |
| G4 | **A campaign repaired by hand loses nothing.** What the DM or a script put in is found by its name and left alone | The table of the handoff has people, creatures and maps of its own. This is tested first |

### H. The reader

These files are looked after in another working session, so each is agreed there first.

| # | What | Known |
|---|---|---|
| H1 | On a page with a tinted ground the whole page is taken for boxes, and its headings are lost in them: 673 boxes and 98 sections in the scan | Counted |
| H2 | A box to read aloud whose frame is lost: text that speaks to "you", in the present, straight under a heading. The app offers it, and "Read aloud" is one press on the page | Told |
| H3 | A letter misread the same way again and again ("d4" as "ld4"): offered as one repair with its places | Counted |
| H4 | A page with a heading and nothing else is not brought in | Told |

## 4. What is left out

- **Pictures and voices for the people.** They cost credits. The buttons are there, and the DM presses them.
- **The open gaps of the book.** "Fill the whole chapter" is there and free.
- **Shops and treasure chests from the book.** Later, if wanted.

## 5. Questions for the DM

Each has an answer the work goes by unless the DM says otherwise.

1. **A creature with no stat block:** should the app put the nearest one in by itself? *Goes by: no. It offers three, and the DM presses.*
2. **Maps:** a drawing at once from the words, which may differ from the book, and the guide for the true places? *Goes by: both.*
3. **Who is the party with no table open?** *Goes by: the heroes of this campaign, or all, if none was ever put in one.*

## 6. How we will know it worked

An invented adventure with every trap in it on purpose: dice with a number added, a table of chances, allies, a creature with
no stat block, a person with no stat block, "the City of" something, fourteen groups, a dungeon of eight numbered pages
with its ways in words, and a picture of its map drawn for the test. It is brought in and then:

- each fight has the right number, and no table and no ally starts one;
- every creature is linked or stands on the list, and one answer links it everywhere;
- the people are found, and no place or group is among them;
- the dungeon is one map, its ways are right, and a phone gets no number, no secret door and nothing of the scan;
- it is brought in a second time, and every answer is still there;
- a campaign that was repaired by hand is the same afterwards, record by record.

The real book is read again in a throwaway copy, and the table of section 1 gets a second column. Of that only counts
come into this repository.

Then the usual: all tests, the whole gym, and a second pair of eyes on any change to `serve.py`.
