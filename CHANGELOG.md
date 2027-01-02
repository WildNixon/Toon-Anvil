# Changelog

All notable changes to Toon Anvil are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/) from 2.0.0 on.

`VERSION` at the repo root is the truth. `app/version.js`, the service-worker
cache name in `app/sw.js`, and the top released entry here mirror it, and both
`python run.py --check` and the gym's `release` suite fail when any of them
disagree. Work lands under **Unreleased**. When an epic ends, the minor is
bumped, the entry is dated, the mirrors move in one commit, and it is tagged
`vX.Y.Z`. A patch bump is a fix shipped between epics; a major is a new app on
the old one, which is what 2.0 was. Commits before `v2.0.0` carry no version
and are left as they are.

## [Unreleased]

### Added
- **The party is who plays here.** How hard a fight is, the chances at a check and the map count the heroes of this campaign, or who sits at the open table,
  and no longer every hero on the computer. On Party the others stand apart, with "They play here" and "Not in this campaign".
- **Removing a hero** is a button on Party and in the Lobby, table open or not. It asks first and offers a file of the hero. One that somebody plays, or that is
  in the fight, is not removed.
- **A finished campaign says so** on every tab, with "Play on". Early in an adventure, "It is finished" asks whether only the evening ended.
- **Foes as the book counts them.** "1d4 + 2 ogres" is five and not two, and a button rolls it. A monster that stands only in a table is offered by its row. One who fights
  beside the party is no foe, and the sentence says why. "An ogre" is linked as "two ogres" was; a statue of one is not.
- **Creatures without a stat block.** The review of a book and the adventure's own page list who the book sends against the party without numbers, with the sentence. For each
  the DM presses one of the three nearest stat blocks, makes one in a short form, or says that it is no creature. Said once, it links everywhere in the book. The
  challenge of one you made is counted from its numbers.
- **Link the creatures again**, on the adventure's page: for a stat block that was added later. Not a word changes, and it can be undone. Your own monsters are linked in a book that comes in.
- **Scans with painted paper are read right.** Some scans have pale paper painted again behind every line, and the reader took each patch for a box, with the headings inside. A tint that lies under most
  of a book is paper now, and a real box on it is still a box. Books on your shelf are read again by themselves when you open them.
- **Lost frames.** Words that speak to the players right under a heading are offered as a box to read aloud: one press for all in the review, or on the page. "ld4" and "2dlO" are offered as dice,
  put right in every place at once. A heading with nothing under it is not ticked, and a title page no longer takes the whole book out with it.
- **What you say about a book stays with the book.** Who is ticked, names you put right, stand-ins, and where the rooms of a map are: bring the book into another campaign, or read it again with a better
  reader, and your answers are on it already. What no longer fits is listed. "Forget them" begins anew. What you put into a campaign by hand is left alone when the book comes in again,
  and a part that is there already is known by its words, also where the book is read in smaller parts than before.
- **"How this adventure stands"** on the adventure's page: parts, creatures, people, maps, quests and regions, as the book has them and as they are here, with the way to what is open.
- **The people of a book.** The review lists who is in it, found by how the book speaks of them: their trade, where they are, a sentence or two with the page, and the stat block the text names. The surest
  are ticked and the rest stand under "Not sure". Where two names may be one person, it asks. Each is linked in every scene that names them, and nobody is shown to a player. What the book says of them
  is in your notes alone. In an adventure you brought in before, "Bring in" again adds them, and "Link them" joins them to its pages.
- **Quests out of plain sentences.** Where somebody in the book asks the party for something, it becomes a rumour with who asks and the sentence. Without a reward and a name it stands under "Less sure", unticked.
- **A chapter knows its region**, and the maps and the region's page go by it.
- **The world of a book, read better.** "The City of Bells" keeps its whole name. Up to 40 of a kind are listed and not 12, the less sure ones apart. A group has to be spoken of as people who do something.
- **One map for a whole place.** The numbered pages or headings of a dungeon ("1. Porch", "2. Long Hall") become one map, with the ways between rooms as the words say them and
  secret doors for the DM alone. A press on a room has "The party goes here" and "Open its scene". Players see no number.
- **Draw this map again.** In the map room, under "Sizes and places", the map page of your own book stands beside the list of rooms. Press where each one is and the app draws its own map with
  the rooms in those places. It follows the walls of each room by itself, and you can set the corners by hand, add a room, or take a picture from your computer. The
  same walls and sizes are used in the scene of a room and in a fight there. The page of the book is never kept, copied or shown to a player.
- **The lands where they belong.** The same guide places the lands of the world map, and with its width in miles the roads say how far it is, to the DM. A place on the world map opens its own map.
- **New drawings on the maps:** waterfall, ledge and giant fungus.
- **The arena: a fight on the squares of the living map.** Roll initiative with a scene open, and its map gets a grid of 5-foot squares, with
  everybody on it where the map had them. It can be small (20 by 20), standard (30 by 30), large (40 by 40) or large and wide (40 by 30), and the
  whole place or one room of it. The app suggests a size, and the DM picks. Walls, trees, tables, rivers and bridges on the map are walls,
  cover and ground in the fight. Hills, ledges, galleries and pits have heights, and a climb costs its feet. Distance, cover (half,
  three-quarters and total), blasts, flanking and strikes in passing are counted from the squares. Fire, lava, ice and webs ask the DM
  when somebody steps in them: nothing lands by itself. Darkness, fog, wind and rain come from the map and the day's weather. The DM
  drags people, or presses them and then a square, paints the ground while it is played, shows rooms one at a time, and is told alone when somebody steps
  on what is hidden. Players see the map on their own screen, tap a foe to aim, and on their turn tap a square to walk there. The big screen shows it too.
  A part nobody has seen is never sent to a player. The "Grid" button turns it off and gives back the list, or the four places.
- **Rooms in their true size.** The app reads room sizes out of a scene by itself ("20 feet by 30 feet", "a 30-foot-square chamber"), and where things
  stand when the book says it plainly ("against the north wall"). It costs nothing and works offline. The map room has a tab for it, "Sizes and places": each row
  has the book's own sentence, and the DM keeps it, changes it, or types a size where the book gives none. Nothing on the map moves before that, and every row can go back.
  A room that was kept is drawn in its true feet, and a fight in it is laid on just those squares. "The look" puts squares of 5 feet over such rooms, on the
  other screens too, and measures between two. A room whose size nobody gave has a broken edge for the DM, and no squares.
- **A model may say where the rest stands.** Only by a press, with the price first. It picks a wall or a corner from a list and points at the sentence, and the DM
  keeps or refuses each one. It is not asked for sizes, and a number it writes is not read. Who may read the book is decided by the same switch as before.
- **Set up the campaign.** A campaign begun from a book opens the list of all that can be made for it, once its scenes are there: maps, pictures, voices and sounds, each
  with its count and its price. The maps are new in that list, and waiting ones open from it. Nothing is sent before the press. "Not now" puts it away.
- **The row at the top waits for the Stage.** Pressed in the moment the Stage was still opening, "Start the fight" went to Combat and began nothing.
- **Surprise out of the book.** When the DM kept that a scene has somebody surprised, one press marks them before initiative.
- **A way back to your seat.** On the computer the app runs on: "I am the DM: take my seat back". A player with a new phone is told who
  holds their hero and can ask the DM for it with one press. The DM can free any seat; the hero stays.
- **A copy of everything.** Settings, Copies: what the backup leaves out is said, and the recordings, the spoken lines and the fights that
  wait go into a second file of their own, and in again. A damaged record is left out and named, and no longer stops the backup. The Story
  is copied each day with the rest. After three evenings without a saved file the app reminds the DM.
- **Notes that wait for the line.** A note, a promise or a place visited, written while the wifi is away, is kept on the phone and sent
  when the line is back: once, and into the evening it was written in. Rolls do not wait.
- **Try a fight out.** Under the foes of a scene: that fight is played 60 times with heroes of your classes, and the Screen says how it went.
- **A house rule leads to its rule.** Beside each line you can choose the rule of the app it is about, and open it.
- The Stage, the fight on one long page, has a button in the Workshop.
- **A map of every feature**, in `docs/FEATURES.html`: 168 of them, for the DM and for a player, with how you get to each and what is
  behind it, from the screen through the server to where it is kept. It says what was found broken, missing or there twice. A browser
  walks to each feature in `tests/test_features_use.py`, and `tools/features.py` joins them all to the wiring.
- **A history of your own regions.** The panel "A history for this world" on Story now works the regions of your campaign and who holds them, year by year: harvests, sickness, towns and wars, in your own names. Land that nobody holds stands for itself, as "the people of" that place. The made-up realms are still there, one press away, with the same histories as before.
  - **You see what it goes by.** How large each region is, whether it lies on the coast and who its neighbours are decide who fights whom. This is read from a map maker's file or from the pins on your map, or it is a guess, and the panel says which. Open a region and put it right, or say that nobody lives there. The pins are those of the map that shows the most of your regions, whatever map is on the table.
  - **Nothing in your campaign is changed by it.** Regions, factions, ties and notes stay as they are. A region you rename keeps its history and its kept lines. When your regions have changed since, the panel says so.
  - **A kept line stays what it was.** When you put something right and the same war now ends otherwise, the new line stands beside what you kept, and you can keep it too.
  - It takes up to 40 regions. With fewer than four it says that the history will be thin. 32 regions take about four to seven seconds. It is free and asks no service. Also `python tools/world_history.py --land my-land.json`.
  - How big a place is, how far apart two places lie and how the weather is shared out are first guesses that nobody has played yet. Two or three wars come in 300 years, sometimes four, however many regions you have.
- **A history of your regions ends in today.** When a tie says that two factions are at war, the history tells when that war began, why, and its battles and sieges, and it is still on in the last year. No other war is. Who holds what stays as your campaign has it: a town that fell in such a war was won back.
  - **How your factions stand** is the first thing in "What the history goes by": at war, rivals, allies or nothing of note, read from their ties. Words the app does not know go by how the tie feels, and it says that this is a guess. Put it right there, or say it of two that have no tie. The ties themselves are not changed, and no player is sent any of it.
  - **"How things stand"** is a card of six lines at most above the list: the wars first and since when, then sieges, a truce, hunger, sickness, walls in ruin and who lives on food from abroad. What is so for nobody is not there.
  - **It never happened, it happened.** Open a war, a battle, a siege, a sickness, a hunger or a ruin and strike it, or state a war of your own under "A war of your own". The years after are worked again. "What you ruled" lists each with Take back, and when your regions have changed and one no longer fits, it says so and why. Kept lines that are not in the history any more are listed, and stay on your timeline as they are.
  - **Open a battle** and it is told in a few sentences. Say who led, if you like, and save it as a page. **Open a building** and the town around it is told, with what lies in ruin and since when. Save it as a place, hidden from players, with a living map of its own. A page that is there already is never written over.
  - **What you kept stands on its region.** "From its history" on a region's page has the lines with why, and makes a quest or a rumour of one. It asks before a line names somebody the players do not know. It may offer dearer prices after a siege or a hunger of the last ten years, or a tie between two who fought. Nothing of it happens before you press, and each has an Undo.
- **Your own places in the map room.** "Which map" also lists the places you wrote yourself while a book is open.
  - Only factions that hold a region are in it. Two whose regions do not touch are at war without a battle, and the panel says so.
- **Realm packs: the world your campaign is set in.** "The world it is set in", on Story under the Timeline, makes a pack of facts about a published setting or your own: places and who borders whom, factions, people, gods and dated events. The app ships with no facts of any setting. You make the pack, and it stays on your computer.
  - **Three sources.** A book on your shelf, read by its headings. Wikidata and Wikipedia, for the Forgotten Realms, Greyhawk and Dragonlance: the others have next to nothing there. And facts you write or paste yourself. Every fact says where it is from, with the page or a link, and whether the book is official.
  - **Nothing is used until you say so.** What came in waits for "Use it", and any fact can be left out. When two sources know one thing, your own word goes first, then the official book, then other books, then the free sources.
  - **The history of your regions** takes its borders from the pack where your map and its file say nothing.
  - **The helper** is told the world, its year, its mood and what is not in it, and a few facts about the names that stand in what it is asked. Lines out of your books go to a service outside only when your switch for books lets them. An answer that names what you said is not in your world is thrown away.
  - A pack holds up to 3,000 facts. What a book says is found by its headings, so look a few up before you press "Use it". Facts you write about one thing stand together.
  - A place or a faction comes into the campaign with one press, and a dated event onto the timeline. All of it is hidden from players, and no player is sent a pack or told which one you use.
  - The file of one campaign takes its pack along. A backup or a campaign file with a pack in it is refused by versions before this one, because they know no packs.
- **A map maker's file brings more with it:** which states touch, how many people live there and which have a harbour. Only you can see these. For a campaign you have already, drop the same file again.
- **Backdrops made for a fight.** Swamp, town and dungeon hall have a large picture of their own behind the fighters, never stretched, with
  empty ground where they stand. "Where it is", over the list before initiative and in "Add to the fight" after it, picks the place;
  left alone it is the land of the region. The phones hear of it when initiative is rolled. The other lands keep the strip they had, until theirs is drawn.
- **A spell for one subclass.** A spell that says "Cleric: Life Domain" among its classes is offered in Build to who has that subclass,
  and to nobody else. It is cast with the numbers of that class. A book that writes "Life Domain" or "Cleric (Life Domain)" is
  understood when it is added. Where the subclass is not here, or picks no spells, the book's page says that nobody can choose the spell.
- **A class with its own spell slots.** The slot table of a page is kept, where it was thrown away for that of the Wizard or the
  Paladin. It can be looked over and changed under "Magic". Beside another class with slots the rules for several classes count, and
  the hero never has fewer than the class's own table gives.
- **Points pay for a spell that a player picked**, not only for one that a feature gives. A class that pays with points and says how
  many spells are known has a spellbook in Build, up to the most that one spell may take. A hero of two classes pays the way of the
  class whose numbers the spell is cast with, and the other way stays one press further.
- **A living map of every scene, and of the world.** Out of combat, "Map of this scene" and "World map". Each is drawn
  by itself from what the scene says, with no service and no key: its rooms or its ground, the light and the weather, the
  party, the people, the foes, the traps, the furniture and the ways on. Foes stand in the room the page has them in. Drag
  anything, or move it by its buttons, add to it, take it off. When there is more than a map holds, it says so.
  - **Play** runs the scene: the party comes in, the words to read aloud stand on the map. What waits for its moment is one
    press: a person speaks, the foes show themselves, the trap goes off. Change any of these, or write your own.
  - **The sound goes with it.** What was recorded for the scene starts with Play and lies under the voices; read-aloud boxes
    and lines play at their moments, and the next moment waits for them. The tab "Sound" has a button for every recording.
    It is heard at the DM's computer only.
  - **On a second screen.** "Put it on a screen" opens a second window, casts to a television, or gives a link for a
    browser on another device. That screen has no seat at the table and gets the map alone.
  - **On two computers of the DM's** each shows what the other did, and neither undoes it. Pressed on both at once, both count. The one where Play was pressed has the sound. After a reload the Screen says
    what is shown and has its Stop. Another campaign takes the map off.
  - **On the phones.** Play takes everybody who is free to Now, where the map is. Whoever is in a fight or writing gets a card
    instead, and in a fight on a narrow screen it comes when the fight is over. Players get only what you show: what is hidden is not sent to them at all.
    At the start that is the party and what your read-aloud text names. All else waits for you, under "What is here".
- **One button for all art, voices and sounds of a campaign.** On Campaign, under "Art, voices and sounds". Claude, or
  the model you choose, writes what each picture shows, three lines for each person, and the sounds of each scene. Then
  everything that is missing is made: faces, scenes, places, handouts, monsters, items and maps; the boxes the book reads
  aloud, told by a narrator; the lines, in a voice that fits; the sounds; and the app's own lines and sounds you lack.
  - You see what it costs by kind, can leave a kind out or take one chapter, and say yes once. It stops before it comes to
    more than a fifth above that sum, and your limit for one evening holds as always.
  - "Only write the words" lets you read and change them before anything is drawn or recorded. One thing can be made again.
  - Nothing that is there is written over, each thing is saved as it comes, and the next press goes on with the rest.
  - The words of your book leave only if a service may read parts of your books. Without that, pictures are asked for by name.
  - In play, "Seen and heard here" at the side plays the narrator and the sounds of the scene, and a person's own lines
    stand above the app's. New pictures of places stay hidden from the players until you show them. The recordings
    lie in `data/studio/`, which is not in git.
- **"Hit" or "Missed" on the phone.** The DM's screen compares the roll with the foe the player tapped and sends the phone the one
  word, never the Armor Class. With nobody tapped the DM presses whom it was for, and can change any answer. Mechanics has "Who says
  if it hits", for a DM who wants to say it.
- **Divine Smite after the hit.** It is a button on the card of a melee hit, with its slots. A miss spends nothing.
- **Pause** stands at the top of every tab of the DM's Screen. The phones say "Paused"; the fight, whose turn it is and what runs out stay as they are. "Stop for tonight" stands beside it, and a line says when something was last saved.
- **A fight is not lost when you stop.** Closing the table used to throw away a fight that was on. It waits now, and the next session offers "Go on with the fight" or "Let it go".
- **Party**, a sixth tab for the DM (key 6): a hero at a press. Hit points, temporary hit points, conditions, Exhaustion, slots and other uses, the pack and the spells are changed there, in a fight or out of one.
- **Write to them**: on that page, as an envelope beside each name of the party, in the small menu of a row of the fight, and beside a hero's numbers. Find and links to a hero open their page.
- **Fewer, fuller scenes.** A book has a heading every few lines, and each became a scene. A short one with nothing in it
  to play is now a part of the scene above it. "All", beside the scene, has the whole list, and there the DM puts one in
  with the scene above or lets it stand alone. The pages of the book are not changed.
- **The scene and its fight are one switch**, at the top of every tab while the screen runs. "Fight" brings the foes of the
  scene in and says how it stands. When it is over the DM is asked where it goes: back to the scene, or on to the next.
- **The hit first, then the damage.** An attack shows its roll alone. "Roll the damage" is the next press, or "It missed". The DM
  reads the roll at once, whom it gets past, and that the damage is still to come. The same for a spell that rolls to hit and for
  the DM's foes. Mechanics has the switch, "The hit first, then the damage".
- **Real dice count.** The damage can be typed in on the card. "Dice" beside a player's rolls has any die, and a place for
  what a real d20 shows, which then counts for the next attack.
- **Ready.** A player says what sets it off and what they do. It stands on the DM's screen, and "It happens" gives the player the
  press and takes the Reaction. It is over when their next turn begins. A spell held so spends its slot at once and is held with Concentration.
- **What a spell needs.** A spell with a material needs a Component Pouch or the focus of the class. In a new campaign its button
  is shut without one and says what is missing; a campaign that is going on asks. The DM can let one through from Party.
- **Languages.** Chosen when a hero is made, or later. They stand on the sheet, and for the DM in Party, in Talk ("Who speaks
  what") and under the languages of a stat block.
- **A spell is a link where it is named.** What somebody concentrates on, a cast that waits for the DM and the spells of a stat
  block open the spell card, with Cast on it for a player who can. The conditions it speaks of open in place.
- **Your own spells beside the book's.** World, Spells has them all in one list, the furthest off their level first. The book's
  spells are the measure and are never changed.
- **Dice for the DM.** "Dice" in the bar of a fight, or key Q on any tab, rolls any die, with a number to add and
  advantage. For a foe it has each check and save. Only the DM sees it. Before, there was one d20, two folds deep.
- **An attack for a foe with no stat block.** "Write its attack" asks for a name, the bonus and the dice, and then it
  rolls and lands like any other.
- **Conditions of your own.** In "Give an effect", start from a condition and change what it does: "Shackled" is
  Restrained with the feet free. Kept, it stands among the conditions of each row, and is one press. No player is sent the list.
- **A spell says what casting it needs.** The card names the words, the gesture and the material.
- **With the stage on, the four places are the list.** The DM had two lists of the same fighters, and the lower one was
  mostly out of sight. Now each row stands in its place, with hit points, Armor Class, feet, the same menu and the same keys.
  Four heroes and six foes fit a laptop. Key P and then 1 to 4 puts the picked one in a place. "Undo" is there until the
  next turn, and each older move has "Put back", which moves only that one.
- **A hit knows whom it is for.** With the stage on, a hit comes with the foe that the player tapped: "Land 4 on Ogre" is
  one press, and "Somebody else" has the others. A spell that asks for a save ticks that foe. A foe goes on at whoever it
  stands beside. A player who aimed at nobody is asked "At whom?" before the roll.
- **How a book stands.** Open a book in the library and six steps say where it is: read, read back, names, in the
  library, works, balance. Each says Done, Needs you, Cannot be done here or Not yet, with a count, and shows the things
  behind it. Every saved thing is held against its page: whole, partly (a feature, a level or words are missing) or lost.
  "Works" counts spells with numbers, subclasses that can be measured and limited uses that nothing counts. It only
  looks: nothing is changed by it.
- **"Add all to the library" gives spells their numbers.** The app reads the attack, the save and the dice out of each
  spell's words, as the spell maker does, and marks them to be looked over. A spell whose words ask for a roll that the
  app could not read is added as its words, and is named under "What needs you".
- **Classes by their plain names.** A spell for "Wizards" is the Wizard's. A name that is no class
  and no subclass here is shown and not kept. The page of a book counts the spells that are for no class. "Add all"
  and "Keep all spells" ask once: leave them for you, or give them to everybody. Before, they were everybody's without a word.
- **A copy before "Add all".** Your homebrew, spells, monsters and items are copied first, to a folder in `data/copies`
  named for the day and the book, and the page says where. The newest 12 stay. Without the copy nothing is added.
- **"Add all" keeps its report.** What was added, what was here and what needs you stays with the book, also when the
  page was left.
- **One "Add all" at a time.** A second tab, or another computer, is told which book is being added and why it waits.

### Changed
- **Long screens, one part at a time.** Settings has five parts and a box that finds a setting in all of them: two screens high in place of
  thirteen. The world on Campaign shows one part, with the others a press away. Build begins step by step on a phone. Each has "All on one page".
- **The app opens faster.** The browser keeps the app's files until there is another version: on a slow phone 1.6 seconds in place of 3.6
  from the second time on. The desk reads the Story once and not two dozen times, and shows what happened last while older nights come.
- What a player is sent of a campaign is a list of what they may have, where it was a list of what they may not. A new field stays with
  the DM until somebody decides.
- The tests that ask the app's code outside a browser no longer wait three seconds each for a server that is not there.
- **It asks before it gives something away.** Showing the players a line of a history asks first when it names a faction or a region they have not heard of, and says which. In a history of your own regions it does so also when that one has another name by now, or is gone from your campaign.
- **"A history for this world", put right** (Story). It gives the last years of an old world and not the first ones of a
  young one, so there are old wrongs and wars in it. The great events come first, and what comes often is one row that
  opens, such as "12 marriages between houses": about 20 rows in place of more than a hundred lines. Up to 900 years,
  asking for more changes no line and no date that was there. Past 900 the lines stand earlier, and the panel says by how
  much. Any history now takes about five seconds the first time.
- **The history is there again after a reload.** The years, the last year, the seed and your names stay on the campaign,
  and no line gets another date when the campaign's day moves on. A line you kept still says Kept, also when you changed
  its words. No player is sent any of it, and a line that only you should know says so and asks before it is shown. A
  backup with a history in it cannot be opened by versions before 3.18, which would send it to the phones.
- **Wars that make sense.** The side that wins in the field usually gets the better peace, and the line says why. About
  four peaces in ten went to the side that had lost; now it is about one in ten, and the line says what helped it. Each
  seed has its own enemies, claims and friends, where it was always the same three pairs, and only realms whose armies
  can reach each other fall out. Two or three wars in 300 years, sometimes four. The same seed gives another history than
  before. Lines you have kept stay as they are. `python tools/world_grade.py` measures it.
- **The wiring diagram shows more** (docs/WIRING.html): the living maps on their way to the phones, the second screen, the
  pause and the world engine. It missed the parts of the server that are loaded at the start, and where some of them keep
  their files. What is planned for the world engine stands in it, out of docs/ACTION-PLAN-WORLD.md.
- On Campaign, Books and Campaigns share one button, "Books and campaigns". Campaigns has its key inside.
- The note in Settings that no service reads your own text aloud is gone: with the switch for books, one may now.

### Fixed
- **An update of the app takes over while a request is still waiting for an answer.** When the server never answered one, the new version waited behind it, and the tab stayed on the old one until it was closed.
- **A recording taken out at the moment the list of recordings is read** is left out of it. The DM got an error in place of the list.
- **Stop on the living map, pressed while another of the DM's devices goes on with it,** is no longer lost when that device's news
  overtakes the answer that the press waits for. The same for every other press there.
- **Undo in the Build tab, pressed while a pick is still being saved, takes back that pick.** It went back to the one before it.
- A critical hit on a hero at 0 hit points counts as two failed death saves.
- After a campaign was deleted, the shops of the others counted each sale twice.
- A save after the computer's clock was set back is not taken for an old one by the phones.
- Started twice, the server does not finish an interrupted change twice.
- **After an update the app opens without the server**, also the screens that nobody had opened since.
- **A name in a text opens on every screen of the DM's.** Who opened Out of combat first had monsters, people and places in the text of
  the book that did nothing when they were pressed.
- **A language chosen in Build is kept.** It was answered with "That is not saved here any more".
- **The campaign of a hero is picked from a list by its name.** It was a box for an internal name, and a wrong word took the hero out.
- Opening Build or the Lobby while the server does not answer no longer drops the rules of the table on that device.
- The game no longer goes on counting for the Deeds when the DM closes the page while it is being started.
- The button of Move things, and of a trade, says what it does before anybody is picked. The level of a sheet has a name for who listens.
- **A scene's map goes to the screens once.** When you went from the map of the world to a scene before the world was saved,
  the scene went out a second time, also when the server had just refused it.
- **The phones no longer wait while a long history is worked.** It has a process of its own. During 1,600 years a phone's
  request took about 4 thousandths of a second, and not 750.
- **The seed of a history is drawn by chance.** It was the campaign's own, which every phone is sent for the weather, and
  with it a player could have worked out the same history.
- **Lines of the engine that you kept do not teach the app how you write**, until you change their words.
- **Enter saves a line that the screen had just drawn again.** The words stood there, and were saved only when the field was left.
- Undo in the Build tab, pressed twice quickly, takes two picks back. The second press used to do nothing.
- **The roll is read before the damage.** On the DM's screen the number rolled stands first and large.
- **Extra dice go with their attack.** The DM answered twice, once for the attack and once for the 1d8 "when you hit". Now
  it is one line and one press, and a miss clears both.
- **A foe with no Armor Class is not hit by everything.** The DM is asked for the number, and the roll is read again.
- **A roll that misses does no damage.** When a player's hit waited on the DM's screen, pressing a foe landed it even
  where the button said "misses". Now the line says that it misses, with the foe's Armor Class, and nobody is hurt.
  "It hits after all" is there for a die that was added late. A player's card says "8 damage if it hits", because
  their phone does not know the foe's Armor Class.
- **Extra damage "when you hit" waits for the hit.** A feature with its own button, such as 1d8 or a flat 5 more when
  you hit, was sent to the DM as damage that never misses. Now the line says "only if the attack hit", and asks the DM
  if it did before anybody is hurt. The same goes for a feature that makes an attack of its own.
- **The last point of a count is not lost.** When the DM pressed plus and right after it "Show it to the players" or
  "Keep it to yourself", the count could go back to the number from before that press. Now it takes the number that was saved.

### Planned
- **The hand work around a book becomes part of the app.** Spells that get their numbers at import, a copy before
  "Add all", a report that is kept, a read-back that says whole, partly or lost, and one page for each book that says
  how it stands. See `docs/ACTION-PLAN-PDF-PREP.md`.
- **The rest of the arena.** The stage is built (3.30.0), and distance counts on it (3.32.0). Still a plan: setups, goals and roles for fights, a board of the table's own copied
  by hand, and what is left of the talk screen. See `docs/ACTION-PLAN-ARENA.md`, `docs/ARENA-DRAWINGS.html`,
  `docs/ARENA-WIRING.html`, part 6 of `docs/ART-HANDOFF.md` and set E of `docs/SFX-HANDOFF.md`.
- **A shopping list for sounds.** `docs/SFX-SHOPPING-LIST.md`: 130 sounds with the words to paste, what
  they cost, and which the app can play. Since 3.27 that is all but the 25 of set E.
- **One damaged book does not hide the others.** A book whose folder had no report that could be read made the whole list
  of the library fail.

## [3.34.1] - 2027-01-01

Reload any page that is still open.

### Fixed
- A tick, or a press of Space, is no longer lost when the screen is drawn again at the very moment you press. Until now only
  a button that was pressed with the mouse or a finger was safe from that. The words beside a tick could be saved without it.
- An update of the app no longer gets stuck. Now and then, on a busy machine, the new version was fetched and then waited
  behind the old one, and a reload of the page hung. It now asks more than once to take over.

## [3.34.0] - 2027-01-01

Reload any page that is still open. The DM can open a hero's pack from the Screen and the Stage, to give, take and change things.

### Added
- **The heroes' packs in the DM's hand.** Under the party, on every tab of the Screen and on the Stage, stands a button for
  each hero: "Open a pack, to give, take or change things". Until now a fold at the foot showed what they carry, and
  nothing there could be changed. In the window you
  - give a thing by its name, as many as you like, as itself or veiled. What no book has can be given as a plain thing,
  - give and take coins, with change made,
  - take one or all of a thing, and put it back if it was a slip,
  - change a thing: its name, how many, your own words about it, in use, attuned, and the charges it has left,
  - go from one hero to the next, hand a thing on, or go to Treasure and the drawer.
  The player has it at once. The Story says what was given and taken, unless you untick that. A hero's numbers, Find,
  Treasure, Trades and "What they carry" lead to the same window.

### Fixed
- Going to Treasure from another screen no longer throws away a hoard you have rolled, unless it brings a reward along.

### Not yet
- A bag inside a pack, and what the party holds together, are not kept apart.
- Tried in one browser only.

## [3.33.0] - 2027-01-01

Reload any page that is still open. This is the work that 3.31.0 was held for: 26 more rules on the page Mechanics have a switch, and the DM has a button for what a place does.

### Added
- **"Dangers and moves" beside every tab of the Screen.** 94 things in the app's own words: falls, no air, great heat and
  cold, moulds and quicksand, traps, poisons as goods, frights, siege gear, the moves a tavern or a rooftop offers, breaking
  into a device, games and a tournament. Choose one, tick who is in it and press "It happens". The dice are rolled once, and
  nothing lands until you say for each of them how it went. In a fight the save can be asked with everything filled in.
- **Dangers of your own.** Write them on Mechanics, or start from one that is there. No player is sent them.
- **Things to break.** Armor Class and hit points by what it is made of and how big it is. Poison does nothing to a door, and
  one press puts it in the fight.
- **Marks on a line of the fight.** Cover (+2 or +5, to Armor Class and Dexterity saves), Surprised, Grapple and Shove with the
  number worked out, "Knocked out" for a foe that is beaten and lives, luck on loan, and armor that counts against one kind
  of attack.
- **Ticks on one attack,** for heroes and foes: into a fight, a called shot, not aimed, unseen, hidden, under water. The
  forecast and the odds count them, and a called shot costs once.
- **Taking 10 or 20.** With that rule on, "A check" says beside the odds what each hero gets without a roll.

### Changed
- A table that is older than this release is offered the 14 of these rules that are in the 2024 rules, and has none of them on
  until you say so. A new campaign starts with them.
- One of your own effects can give a bonus to some saves alone.
- Cover that you say and Half Cover from the stage never add up: what you said counts.

### Fixed
- The button under an attack on a phone says the number that is rolled. With flanking for +2 it left that out.
- A rule switched on or off in another window is at once on the fight that is open on the Stage. Until now it came with the
  next press there.

### Not yet
- Who cannot see and how far somebody fell is for you to say, and so is cover off the stage. A hero's spell attack has no ticks.
- A foe has no Exhaustion. What a broken thing has left is gone when you load the page again, unless it is in the fight.
- Tried in one browser only.

## [3.32.0] - 2027-01-01

Reload any page that is still open. There is no 3.31.0 here: that number is held for work that is not in yet.

### Added

- **Out of combat, for the DM: ask, hear, tell.** The tab is laid out anew, and every check of the scene stays in sight.
  - **One press asks a check or a save.** With a table open, each check and each trap line has **Ask**: it goes to the players' phones, and what they roll comes back on the tab itself, with who passed. "Another" asks any check or save the book did not write. One control says whom: everybody, or one hero. Without a table the button is "Call it", as before, and the rolls made on this computer are watched.
  - **Where the party is.** A line over the work names the story, the chapter and the scene, the scenes of the chapter as steps to press, and the quest that runs through here with its next step. Quests have a fold of their own.
  - **The people of the scene** stand on this tab, each with a line for the moment at one press. A line you recorded plays, and one you did not is there to read out. "Talk" gets a talk with them ready.
  - **Descriptions for the players.** Write what the characters see or find out, or have the helper write it, and send it to their phones. One can belong to a check: after the roll, "Send to who passed" tells only them.
  - **A die to roll.** "Send a die" sends dice such as 2d6 to a player with what each result does. Their phone has a button that rolls it, and the total comes back with its effect. The dice the scene names are a press away.
  - **Conditions** are put on a hero and taken off from here.
  - **The helper** has a field on the tab, with questions that are ready. A model on this computer reads the scene with the question. A service is sent the scene too once you tick "Let a service read parts of my books" in Settings under Helpers. Without the tick it gets only the words you type, and the field says so.
  - **Treasure.** Items of the books that the scene names are listed under "Treasure here" with their numbers, their rules and "Hand it out". The app says that it found the names and does not know whether they are treasure.
  - **Foes here.** The scene's foes are listed with AC, HP and CR, each a press from the fight.
- **On the stage, distance counts.** With the stage turned on (it still starts off), a shot at long range or with a foe
  on the shooter has Disadvantage, and so does one at somebody who is Prone and far off. Whoever has their own front
  line between them and the attack has Half Cover: +2 to Armor Class and to Dexterity saves. Foes flank, and use Pack
  Tactics and 10-foot auras, by where they stand. Every button of an attack says "reaches", "long range" or how many
  feet it is short. Nothing is refused, and what the DM chooses by hand goes before all of it.
- **Strikes in passing.** When somebody walks away from a foe they fight, or runs past one, the desk offers that one a
  strike, for its Reaction. The DM says yes or no to each. Nobody strikes by themselves.
- **Blasts catch who stands in them.** The form for a save is filled in with those inside, names friends who are in it
  before anything is asked, and lets the DM move the spot.
- **On the phone**: how an attack stands to the foe you tapped, cover, and a box "Where you stand" to take it off when
  the DM says otherwise. The chance that is shown counts the cover.
- **Rough ground and a Dash** on the stage: one box for the whole fight, one button for whoever is up.
- **A subclass says what it is.** Pick one in Build or on the sheet, and a card shows its picture, what it says of
  itself, and each thing it gives with its level.
- **Two subclasses side by side.** "Compare two subclasses" sets two of one class next to each other, level by level,
  with what each would change on your own sheet. Choose one there, or just look: also before the level is reached.
- **Pictures for your homebrew.** Each subclass, class, species and background in your library has "Picture". You
  say what to show, see it first, and keep it or throw it away. Players see it on the cards in Build. Only its name,
  its kind and your words are sent, never its rules or text. It is drawn on your computer, or by a service you choose.
- **A table with one class each.** "A second class" on Mechanics has its switch. Turned off, Build offers none and the
  table refuses one that a phone sends anyway. Who has two classes keeps both.
- **What a homebrew subclass is worth in a talk.** "Balance all" has a new line for each subclass, "In talks":
  how many talks of 100 the same hero wins with it and without, at levels 5, 11 and 17, and what training in
  Persuasion would give. "Measure balance" on the bench and the printed page say it too. It is not in the number
  of the fights, it changes nothing, and your old answers stay as they are. What a feature always adds
  to a roll in a talk is counted. What waits for a tick, or changes no roll, is named and not counted.
- **How to lay out a book so that the app reads all of it**: `docs/PDF-HANDOFF.md`, for player options, a campaign,
  people and talks, with two sample books to copy. It lists sentences that work and sentences that do not.

### Fixed
- **A second class trains you in less.** Each class counted in full, so a wizard who took one level of Fighter wore
  plate. Now a second class brings the weapons and armour that the rules give beside another one, and "+ Multiclass"
  says which before you take it. It also brings its tool, which was missing: a Rogue Thieves' Tools, a Bard one
  instrument of your choice. A hero who has two classes may find that their armour hampers them: with heavy armour,
  the class they began with has to bring it, or a feature. A class of your own still counts in full.
- **"+ Multiclass" asks which class.** It took Fighter, or the next one on the list, and at a table that spent the
  level the DM had granted, with no way back. Now it shows the classes, says why one is closed (13 in the main ability
  of each class, as the rules have it), and shows what the first level brings. Only "Take" saves it.

## [3.30.0] - 2027-01-01

Reload any page that is still open. The stage is off until the DM turns it on, and a fight with it off is as it was.

### Added
- **The stage: where everybody stands, with no board.** A switch under "Add to the fight", "Stage", that starts off. With it on
  the app keeps four places in a line (their back, their front, your front, your back) and counts the book's own
  feet between people. The front lines start 30 feet apart, or 15, 60, 90 or 120.
- **People walk by attacking.** A foe walks up to whoever the DM has it attack, hit or miss. A hero walks up to the
  foe their player tapped when the roll comes in. A bow or a spell steps up only as far as its range needs, and
  whoever has a foe on them stays. A reach of 10 feet strikes past a friend. Whoever falls or leaves trades blows
  with nobody.
- **The DM's desk has four lanes**: a circle for a hero, a square for a foe, each with its speed, the feet left
  for whoever is up, and whom they are close to. Tap somebody and then a lane to move them by hand: the others
  then say how many feet away they are. Every move the app made stands under the lanes with Undo. A hero or a
  kind of foe put in back by hand starts the next fight there.
- **The players' fight screen draws the four places.** Three faces fit a place on a small phone, and a crowd
  opens on a tap. A tap on anybody says how far they are ("60 feet from you, far") and whom they trade blows
  with. A wide screen has the places as four lists.
- **Nothing is stopped by it yet.** An attack is never refused for want of feet. When a foe walked more than
  its speed, the desk says by how much: a Dash, or the DM's to say.

### Changed
- An attack a player rolls in a fight on the stage says which foe they tapped. It is a hint for the DM's
  page and never a hit: the DM still says whom it landed on.
- `docs/ACTION-PLAN-ARENA.md` is brought up to 3.29.0, with what is built and what the next steps are.

### Kept from the players
- No phone is sent a place before initiative, of a hero or of a foe. After it everybody's place goes out, and
  not how far a foe walked (that says its speed) nor the list of moves on the DM's desk.
- A player says whom an attack is for of their own hero only. From a line about anybody else the server takes
  the aim off and keeps the line, so nobody walks another player's hero.

### Not yet
- Distance changes no roll: no Disadvantage at long range, no cover, no strike in passing. That is the next step.
- A heal by touch and a spell with no attack roll move nobody. The DM moves them by hand.
- The app remembers who stands in back on the DM's own browser, not in the campaign.

## [3.29.0] - 2026-12-31

Reload any page that is still open: what a book gives your heroes can be pressed and played now, and not only read.

### Added
- **Features with a button.** The app reads the words of each feature of your homebrew and makes a button of them on the
  sheet: when it is used, what it costs, how often, what is rolled and what must be saved against. One press spends it,
  rolls it, heals or shields the hero, and sends the damage or the saving throw to the DM's fight desk. This works for
  what is in your library already, with nothing to do.
- **"Keep in mind" on the sheet.** What cannot be pressed stands there by the moment it matters: when you roll Initiative,
  when you are hurt, when you rest, when you talk to somebody.
- **Features in a talk.** A roll in a talk shows "What your features add": Advantage, a bonus, an extra die, a low die
  that counts as more. What always holds is ticked. What holds only sometimes says when, and you tick it. "Your features here"
  uses a charm or a read thought on the one you talk to: the DM sees the saving throw and says whether it works, and a charm
  then counts in the talk.
- **"Add all to the library"** at each book: its classes, species, backgrounds, feats, subclasses, spells, monsters and
  magic items in one press. A subclass you balanced comes with the balanced numbers. Nothing you have is written over, and
  what needs you is listed with the reason.
- The review of a feature says what the sheet makes of it, with a tick to leave the button off when it was read wrong.

### Changed
- **The README opens with what the app is for, and with pictures of it.** Five pictures and nine plain
  screenshots are in `docs/screenshots`. The app's own short description says the same as the README.
- The library counts a feature as live when it has a rule or a button, and says how many have a reminder.

### Fixed
- **A rest on a phone that is behind asks again.** A phone that had not heard of a hit took a short rest
  without asking about Hit Dice, and no hit points came back. A long rest left conditions it had not heard of.
  Now it says that something happened, shows the hero as they are, and asks.
- **A potion stops at the most hit points a hero has now**, also when the phone had not heard that they were lowered.
- **Deeds are no longer lost while the DM's page loads anew.** What the players did in those seconds counts.
  Closing the page still stops the game.
- **The chances on the DM's screen count advantage, disadvantage, added dice and saves that fail by the rules**,
  as the players' phones do. They say so beside the bonus. So does the forecast of a fight, for the heroes' saves.
- **A talk that was put off with "Later" stays put off.** The card came back, with its sound, at each turn of the talk.
- **A press on Setup is not lost when the table changes.** A player who joined while the DM held a button down
  had the page drawn anew under the finger, and nothing happened. It waits now until the button is let go.

### Not yet
- What lasts for minutes has no marker that runs out by itself. The button says how long.
- A reminder does nothing by itself. A saving throw with no number in the words is for the DM to set.
- A feature that changes another feature, and a companion with numbers of its own, stay words with a reminder.

## [3.28.0] - 2026-12-31

Reload any page that is still open: a campaign book has links from part to part, its spelling can be checked, and a
PDF that is only pictures says what to do next.

### Added
- A PDF that is only pictures of pages is no dead end any more. Where it was refused there is now a card, "What to do
  next": the first step is a button that lets your computer read the pages, with the page it is at and a way to stop it.
  It uses Tesseract, a free program, if you have it, or else the text recognition that is in Windows and macOS. Nothing
  leaves your computer. Your PDF stays as it is, and a copy with the words goes on the shelf and through the reader.
- With none of these on the computer, the card says how to get one, and looks again when you press the button.
- The library has a list, "These need a next step", with every PDF that gave nothing and what to do about it.
- A character sheet that was scanned or photographed is read as soon as it is handed in. If no words can be made out,
  the player sees three ways on, and one of them is to fill in the same questions by hand.
- **Check the spelling** of a campaign book, before it is brought in and at any time after, on the adventure's page in
  the World book. It finds names that are written in more than one way and words a reading program got wrong, like
  "tbe" for "the", and shows where each stands. One press corrects all that are sure, in titles, texts, monsters,
  people and places. It asks about the others, and the last correction can be undone.
- "Change any name everywhere", for a name you want otherwise in the whole campaign.
- Renaming a monster, a faction, a region or a quest in the review asks whether the rest of the book should follow.
- **What a campaign book says of another part of itself can be pressed.** "See area 14", "chapter 3", "the Trinkets
  table" or the name of a place that has its own part goes to that part, or straight to that table. In the World book
  a button leads back to where you were. On the DM's Screen the scene stays, and the part is read beside it. It works
  for every campaign brought in before, and follows when you rename a part. Where two parts could be meant, or the
  words speak of another book, there is no link.

### Fixed
- A file of the app that came with its end missing, as on a slow line, stopped what needed it. It is asked for again.
- A person's note in the World book that was changed and removed right after stayed there. It is removed now.

## [3.27.0] - 2026-12-31

Reload any page that is still open: hits, spells and more can have a sound of their own now.

### Added
- **47 more places for a sound of your own.** The app has none of these files. They play when you put yours in
  `data/sounds`, or make them in Settings, Ambience, "Your own sounds".
  - A hit sounds like what it is: a blade, a point, a blow, fire, cold and seven more.
  - A spell sounds like its school.
  - Dice, hits, spells, coins and letters can have a second or a third sound, and take turns.
  - New: a luck point spent, wild magic, a card from a pile, a lasting injury, an affliction that gets worse or better,
    an effect that runs out, a chase, the party on the move, the world moving, a thing named at last, a thing worn out,
    a promise made or broken, a new hero ready, and the end of the evening.
  - Four more loops for the Ambience: storm, on a ship, temple and dungeon.
- Without a file of yours everything sounds as before. A rule or a step that only the DM knows of gives nothing away by its sound.

### Fixed
- **Damage and healing on a hero no longer sound twice** on the DM's computer.
- A sound of your own that cannot be played leaves the plain one in its place everywhere it has one.
- Undo in Build went back two picks at once when the screen was drawn again while the last pick was still being saved.
- A scene picked on the DM's screen opens at once. While the pick was still being saved, a map or a monster made there
  went into the scene before it.

### Not yet
- Nobody has listened to these at a table yet. What is too loud, too long or too often is for you to say.
- The 25 sounds of set E wait for the arena and the screen for talks.

## [3.26.0] - 2026-12-31

Reload any page that is still open: the DM can play spoken lines in a talk and in a shop.

### Added
- Spoken lines for the DM: 927 lines for 41 speakers, from an innkeeper to a dragon, sorted by the moment (a greeting,
  haggling, won over, losing patience, a warning). You pick them in a talk, in each open shop and beside the Screen,
  and your computer plays them. A line that is not recorded is there to read out.
- Settings, Ambience, "Spoken lines" gives each speaker one of your ElevenLabs voices and records the lines. It says
  what credits are left and never uses more than that. `python tools/voicelines.py` does the same from a terminal.
  The recordings stay in `data/lines` on your computer, and no player's phone can read them.

### Changed
- Build says what an ancestry, a lineage or a legacy does before you pick it, with all of them side by side: a goliath's
  giants, a dragonborn's dragons, and those of elves, gnomes and tieflings. Once you have one, each of the others says
  what you would lose and get by changing, and what it does to your Speed, hit points and Armor Class. Looking changes
  nothing. The choices of a class with a few answers, such as a cleric's order, have the same under a fold.

## [3.25.0] - 2026-12-31

Reload any page that is still open: ten more rules of the table can be played now.
What clings to a hero, and what it takes to be rid of it.

### Added
- **Ten rules for what clings to a hero.** On Mechanics you can now turn on diseases with stages, slow poisons
  and craving, curses, bites that change a hero, scars and lost limbs, drink, too much of a remedy, harm that
  drains, harm that takes spell slots, and poison or oil on a weapon. They come with 29 things to give, in the
  app's own words. A new campaign starts with curses on, as the 2024 rules have them. The rest is off.
  A campaign you already have keeps curses off, and Mechanics offers them to you.
- **The box "Afflictions"** stands beside every tab of the Screen once one of them is on. Pick the hero, pick what
  they have, and give it.
- **The app remembers when a save is due.** After a new day or a long rest it stands under "Waiting for you", with
  the save and its DC. You press "Made it" or "Failed it", and it gets better or worse by a step.
- **The hero's sheet has the step as it is now**, with what it costs, and the one before is gone. A first step can be
  known to you alone. If a player takes it off their sheet, you are told and can put it right.
- **Write one of your own.** Under a rule on Mechanics: its name, its save, and up to six steps with what each does.
  "Make one like it" begins with one of the app's. No player is sent the list, the later steps or what ends it.
- **A sickness of the world can be a real one.** With "Diseases with stages" on, a line of the world that says a
  sickness goes from house to house gives the heroes Grey fever, with its steps and a save each day. You can choose
  another disease for it, one of your own too, or the one bad night it was before. With the rule off nothing changes.

### Fixed
- On Mechanics, a setting you changed while the one before was still being saved was thrown away. It stays, with
  its "Change" button.
- A line that opens a fold did nothing when the screen was drawn again at the moment you pressed it. It opens.
- When two of your screens wrote a note on one pin at the same moment, both wordings were kept, but on a slow line
  the screen did not say so and showed only one. It says so, and shows both.

### Not yet
- Only a hero can have one. A foe is given an effect, as before.
- The app does not see a potion that is drunk on a sheet. You press once for each dose.
- "Too many doses", drink and the bites begin when you say so, and you press how a save went.
- A weakened score keeps its number. What is done with it has Disadvantage.
- More damage from a coated weapon counts for every weapon that hero uses while it lasts.
- The curse of an item is still in the words of the item.

## [3.24.0] - 2026-12-31

### Added
- **Ask a model about the rest of a homebrew power.** The app reads a
  power by itself first. What it left as words, or read with a doubt, can go to a model, one question
  for each power. What comes back is held against the words of the power: a number, a die, a name or a
  sentence that is not there is refused. So is a gift that is a friend's and not the hero's, and a rule
  that would count all day where the words limit it to a place, a weapon or a moment. A power that comes
  at a later level counts from that level. Nothing counts before you keep it. The switch for your books
  in Settings now covers the text of your homebrew too, and it stays off until you turn it on.
- **A rule the app read only in part can be mended.** When the app took a button without its price or
  its save, a model can propose it whole. You see which rule it takes the place of, and Keep switches
  the old one off.
- **Three places to ask from.** At one power, at a whole subclass or class ("Ask a model about the
  rest"), and in "Balance all" for everything that could hardly be measured. Before anything is sent
  you read how many questions it is, who answers, whether the text leaves this computer, the price, and
  whether your limit stands in the way. What was asked before is not asked again unless you say so. You
  can stop it at once, and what was answered stays, also after a reload. A proposal stands
  above the rules of its power with the sentence it rests on: Keep, Not this, or Change it first. Where a
  model doubts a rule the app took, it says so at that rule. After you save what you kept, "Balance
  all" offers to measure it again. With no model set up, the button says what is missing and leads to
  Settings. Players see none of it.
- **Build, step by step.** A hero with something still to choose is now built one step at a time: class,
  background, species, scores, skills, what the class lets them choose, spells, gear, and a name. Every
  step says what is open there, and the row of steps shows what is done and goes to any of them.
  "All on one page" is the Build you know, and each device keeps the one it likes.
- **Cards for species and backgrounds**, with what each one gives, and which background suits the class.
- **What a pick does, at once.** Hit points, Armor Class, how often their best attack hits an ordinary
  foe of their level, the spell DC and the Speed stand at the foot, with what they were before the pick.
- **Undo** takes back the last picks one by one. What was put into the pack, paid or rolled stays.
- **Scores that suit the class**, at one press, to start from.
- **Look ahead.** What one or more levels of any class would bring, without changing the hero.
- **Spells to look through.** In the spell step the list stands there by level with how each one begins,
  for somebody who does not know the names yet.
- **A character out of a PDF.** In the Lobby a player sends the PDF of their filled-in sheet, from the phone too.
  The app reads class, scores, skills, spells and pack, and asks only for what it could not read. The DM sees them
  in the Lobby already **fitted to the rules**, with each change in words: scores, skills, spells and levels that
  no rule allows come down to what is allowed. The DM can take the hero as handed in, bring the scores to 27
  points, take magic things out, keep hit points that were rolled, test a homebrew subclass with the balancer,
  write a note on each part, and approve it or send it back. The player hears it at once, has the hero, and can
  save the approved sheet as a new PDF with the DM's notes. The forge may be closed: nothing is made before the
  DM says yes. Alone, the hero is there at once. Sheets with boxes to fill in are read, also those whose file does
  not list its boxes, as the best known export has it. Of a scan or a photo the player fills in the rest, and the
  DM has the PDF beside it. Reading needs `pypdf`, saving the approved sheet needs `reportlab`, both on the DM's
  computer (`requirements.txt`).
- **A character out of any PDF with words in it.** A sheet that was printed flat is read by where its words stand,
  and so are a homemade table, a page of notes, a stat block and a story. Somebody else's class is not taken for
  the hero's: "their brother is a wizard" stays the brother's, and gear that a page only names in its rules is not
  put into the pack. What the pages only hint at, or a number that nothing else bears out, is asked, with the
  words it comes from: "Your pages say: ...". The DM sees those words too. The story stays with the hero, on the
  sheet and in the approved PDF, and the other players do not get it. Printed sheets are read best with
  `pdfplumber` on the DM's computer.
- **Homebrew rules the test fights can play.** The app reads many more plain rules out of a homebrew text:
  bonuses to Initiative, attacks, damage, Hit Points, saves, the spell DC and speed, more attacks, Expertise,
  extra damage with a price, a save on a hit, healing for the hero, and a power that lasts a minute as a switch.
  Each can also be written by hand. The box beside an attack shows the price and what is left, and a natural 1
  costs nothing. Of the powers in our own test files most still stay as words, or count on the sheet only.
- **What holds only at times is not switched on.** A limit, a moment, a number of uses or an end that another
  sentence tells is heard, and the rule is offered with that sentence as the reason. A bonus that grows with the
  level is read with its steps. A limit told only by its sense can still slip through, so read what is taken.
- **Test heroes use homebrew well.** Several rules that share one pool or could follow one hit no longer drag a
  subclass down: the best one is used. What a fight cannot weigh is named as not weighed.
- **A whole class out of a book** comes in with its features, skills, feat levels and lists of options. What was
  guessed is marked, what was left out is listed, and what a hero only may choose counts for nobody until it is chosen.
- **Balance all names the classes the app does not have.** It opens the class if the book has it, or lets you make
  it, and offers to balance its subclasses once it is saved, also when you gave the class another name.
- **Several things in one leftover part of a book.** Where a book prints its names like its text, the
  Workshop now finds them and gives each a row and a button of its own. On 35 invented texts written
  after the rules for it were fixed, joined in twos and threes, it found 83 to 91 in 100 of the things
  when a name is followed straight by its text. After a full stop ("Name. Text") it finds about a third,
  and says of most others that they may hold several things. Of 1,005 whole things of the free rules it
  cut up 11.
- **What the world does is felt at the table.** What you keep stands beside every tab of the Screen while the
  party is in that region, under "What goes on here", and on the page of the region. **Tell the players** puts its
  rumour on every phone at once, and never whether it is true. Some lines do something to the heroes: "The well
  sickness", "Watched", "Well fed". **Give it** lays that on one hero or on all of them, for an hour or until they have rested. The
  shops of the region charge the new price at once, and shops that follow a faction go by its new standing.
- **Regions change hands.** A faction that wins well takes a region its enemy holds, and one whose plan is done
  takes one that nobody holds. It shows as "Held by" on the regions, for you alone.
- **Whatever moves a standing counts.** A talk, a clock that strikes, or your own hand: a faction the party rose with
  since the last turn has advantage in the next one. A standing the world moves asks about the factions tied to it.
- **The world moves.** On Campaign, under Factions, your own factions act while the heroes are
  busy elsewhere. Say what each one wants, how strong it is and who fights for
  it. Once a week, or every 3 to 30 days, each takes a turn: a d20 plus its
  strength. Having helped them gives advantage, having crossed them
  disadvantage, and enemies come from the ties in the World book.
- **What comes of it is an offer.** Each line has a rumour with whether it is
  true, a hook, and often a fight. **Keep** makes it happen: strengths, plans,
  prices, standings, ties and who holds a region move, and the line goes on the timeline, hidden
  from players. **Take it back** undoes exactly that. What you leave never was,
  and the next turn follows from what you kept. A week can be worked out ahead,
  and then its lines remind you on their day.
- **A hook becomes a quest and a fight is prepared** in one press. The fight is
  of the faction's own kind of creature, inside the 2024 XP budget for your
  party's levels. Players are sent nothing of any of this.
- **Quests and factions.** In the World book, choose on a quest whom doing it
  helps and whom it crosses. Done, it counts for both in the next turn of the
  world; failed, whoever it was for is let down. It counts once, whichever
  screen or clock ended it, and what you choose by hand goes first.
  How they see the party now comes as a line to keep. Players are not told.
- **A book sets the world up.** Opening an adventure's PDF also finds its
  factions, regions and quests, with what each faction wants, who fights for it,
  its friends and enemies, and whom each quest helps and crosses. You look it
  all over before any of it is saved, and "Take it all back" takes it out. The
  world moves begins from there. They are found by headings and names, on your
  computer, so a faction that is never called one is not found.
- **A setting, section by section,** marks what each heading looks like, and has
  a button for quests.
- **A region can be hidden from players.** One out of a book is, until the party
  goes there. Those you have stay as they are.
- **A history for the world.** On the DM's Story page, under the timeline: eight
  made-up realms worked year by year, with their harvests, sickness, towns,
  houses and wars. You say how many years, which year it ends in, and your own
  names for the realms. **Keep** puts a line on the timeline, hidden from
  players until you show it. The same seed gives the same history. It is free
  and nothing leaves the DM's computer.
- **The world engine** behind it, in `worldengine/`, with its own tests in
  `tests/worldengine/`. Also `python tools/world_history.py`. The world is the
  engine's own: only the realm names are yours, kept lines do not change what
  comes after, and its numbers are first guesses. Battles, roads and the living
  board are in the engine but not on a screen yet.

### Changed
- Attacking with another ability is a choice: the sheet uses it only when it is better.
- The printed sheet says what extra damage and switches cost, and when a power after a hit applies.
- A homebrew rule with a broken price, minimum or distance is refused and named.
- **Homebrew: a button knows its price and its limit in more words.** "Once you use this, you can't again
  until a rest", a number of uses told in words, "expend one ember die" and "spend 2 tide points" become the
  pool or the price. A limit or price nobody could read puts the button among the offers, with the reason. A
  limit for one target ("not the same foe again until a rest"), how many of a thing there may be at a time and
  a further price for more ("spend one more to push it") are none of the button's own.
- **Homebrew: more plain rules are read**: "can't be knocked prone or moved", tools named beside skills, a
  doubled proficiency bonus for one skill, two attacks in other words, a score that becomes a number at a
  level, healing with a use, and the one free cast of a spell.

### Fixed
- On Windows, two servers over one folder that both filed books for more than ten seconds could give two books
  one name, and one was lost. Each now waits for the other.
- A species out of a book keeps its traits when each title stands on its own line.
- A reaction no longer takes the save or the damage of another power, and a friend's spell no longer counts as
  one cast at you.
- A Markdown file with a class and its subclasses brings all of them.
- **Homebrew: a button holds only its own words.** The save, conditions, range, area, damage and feet on a
  button come from the sentence with the action and those that carry it on ("each creature ...", "on a failed
  save ..."). They no longer come from the next trigger, another action, a later level or another named power. A
  step of the same deed ("when you land, ...", "when you hit with this attack, ...") still belongs to it, and so
  does what follows a word in between. Feet the hero moves, a thing of their own that is moved, and what is
  thrown at a creature push nobody, and dice of hit points are no damage.
- **Homebrew: lists to pick from are offered**, also where a page out of a PDF ran them together, and the limit
  of one option is no pool of the whole list. A name like "Mutations" or "Runes" alone makes no list.
- **Homebrew: pools that grow take their steps** ("twice from 6th level, three times from 14th", "two additional
  uses at 10th level"). Where the growth can't be read, the pool is offered with its reason. No pool is made up
  where the words spend something else, and a die or points of a named pool are the price on the button. A use
  that may come back ("... if it falls") is still paid.
- **Homebrew: a reaction to a critical hit** no longer answers every hit.
- **Homebrew: a table of spells under the name of another subclass** is offered and not given, one under the
  name of the subclass itself is given, and a list is no longer hung on a feature only because its name ends in
  "Spell".
- **Homebrew: more plain rules are read**: more walking speed, conditions that can't be laid on you "against
  your will" or beside your allies, plain bonus actions and reactions as a reminder, pools told in plain words,
  a doubled proficiency bonus for one skill, improvised weapons, and more skills at later levels, which are
  asked for when the hero gets there.
- **Homebrew: whose words they are.** What ends an effect ("until you are incapacitated") is no longer laid
  on the foe, and a deed, a range, dice or a limit of a companion, an ally, another part of the feature or of
  ending the effect no longer stands on the hero's button. Told the other way round ("the jar can be thrown as
  an action", "you can force a foe to kneel as an action") it is still the hero's; where the words leave it open
  the button is offered. What follows the numbers of a creature is read again.
- **Homebrew: one of several is not all of them.** "Choose one of the following" and lists of upgrades or
  forms are offered, never switched on together.
- **Homebrew: a save DC told in words** (8 + proficiency bonus + an ability, or a number) is the DC on the
  sheet, not that of the spells, and never that of a save the hero makes.
- **Homebrew: a reaction to ranged or melee attacks only** no longer answers every attack; "a melee or ranged
  attack" is every attack.
- **Homebrew: spell lists.** Names that ran together are parted (two short ones side by side are offered as they
  stand), stray marks dropped, spell levels are no spells, and the lists of several origins are not mixed.
- **A rumour reaches the phones.** One that came out of a talk was in the Story and nowhere else until somebody
  looked. Now every player gets a card with its words, on whatever screen they are.
- **A condition ends when its time is up, also on a slow network.** Next turn, pressed while a failed save was still
  being saved on the heroes' sheets, threw away the end of what it gave them. They stayed Poisoned.
- **Mechanics: no press is lost.** While one rule was being saved, the button of the next looked ready and did
  nothing. It is grey until the first is saved. And a rule you made no longer takes you away from what you opened
  while it was being saved.

## [3.23.0] - 2026-12-30

Reload any page that is still open: thirteen more rules of the table can be played now.
Tables that do something, and tables of your own.

### Added
- **Thirteen rules with tables.** On Mechanics you can now turn on fumbles, injuries that stay, wild magic,
  mixed potions, a gamble on your own spell, a deck and a wheel with odd results, small powers for small flaws,
  madness, chases, the first meeting, the marching order, an oracle for playing without a DM, and drawing
  without putting back. All are off until you turn them on. The 20 tables are in the app's own words.
- **The box "Tables"** stands beside every tab of the Screen once one of them is on. Say who it is for and roll.
- **In a fight the moment is offered.** A natural 1, a critical hit on a hero, a hero who falls to 0, and a spell
  that surges are said on your screen with "Roll on the table" and "Not this time".
- **What came is a button.** "Give Kim 'Off balance'" lays the effect with its own end, and "3 lightning damage to
  Ann" takes it off. Nothing happens to anybody before you press.
- **Tables of your own.** Under a rule, "Write a table of your own": one line for each thing that can come.
  "Tables to roll on" holds those that belong to no rule. No player is sent the table or its words.
- **A pile remembers.** With "Drawing without putting back" on, a card that was drawn stays out until you
  shuffle, and cards can come upside down if you like.

### Changed
- Players see in the Story that a rule was rolled and the number, and never what the line says. Of a rule that
  only you see, nothing is written.

### Fixed
- When you left the Screen and came back to it, a spell, a hit or a call from a phone could stay unseen there until
  the next thing you pressed. It shows by itself again.

### Not yet
- The app hears a natural 1 only when it is rolled in the app. A hit that a player writes on their own sheet
  is not offered as a wound.
- The price of a small power is yours to take off.
- A pile of encounters, and a bonus of an item that is rolled anew, come with later parts of Mechanics.

## [3.22.0] - 2026-12-30

Reload any page that is still open: the rules of the table may be longer now.
Rules in your own words, the rules your books bring, and a spell that lands with the blow.

### Added
- **The wiring of both sides of the table**, docs/WIRING.html. The player's screens to the files, the
  DM's screens to the files, and 36 connections between the two, each held to the code by a test. What is
  missing, broken or double stands at the top, with what there is to do.
- **What a player writes down reaches the DM.** A quest or a promise that a player calls over is said beside
  the quest: "Kim says it is done", and how it ended. People the players met and the World book does not have
  stand in the World book and at the end of the evening, with "Add to People" and "Leave it".
- **Visited somewhere** offers the regions by the DM's names.
- **Rules in your own words.** Mechanics has "Write a rule": a name, what your table does, and who sees it.
  Players read it under "House rules at this table", or only you do. It can be for some heroes only. A text
  may be 3000 letters long.
- **43 rules that waited there can be used now.** Most open a form that is filled in already, in the app's own
  words: magic that goes wild, items with a will, falling out of the sky, a debt that is not paid in coin, and
  more. Change what you like and make it. Five of them are counts, such as what you did for a patron.
- **Better and worse passes.** With this rule on, a check with a DC that was told says "failed by a little: it can
  pass at a price", or "made it well". You set by how much. A save never says it.
- **How far a hero jumps** stands with their Speed, long and high.
- **From your books.** Mechanics lists the rules the reader found in your PDFs, by book. You read one and say
  what it is: a rule the app has, one to keep as your own, a count, or no rule. The app guesses only when the names
  are the same. A book never switches anything on, and no player is sent its name or page.

### Fixed
- "Call it" and the Screen now find the same checks in a text. The buttons missed "a Dexterity check using
  thieves' tools", and neither found both of "Arcana or Religion".
- A player's phone is not told any more where two folders are on the DM's computer.
- In Settings, a fold you had just opened could shut again when the page got its answers from the server.
- The pretend game night waits longer for a page to come up, for a small machine that plays eight at once.
- **The spell lands with the blow.** After a failed save the damage was saved first and the spell itself
  (Hold Person) right after it, so a DM's page that was lost in between left somebody hurt and free. Now both
  are one request: either all of it is there or none, also when the answer is lost or the server stops half
  way. When the caster has let go of the spell, the damage still lands and the screen says why the spell did not.

## [3.20.0] - 2026-12-30

### Added
- **A second look at the parts of a book.** A PDF that does not print "Casting Time:" or "Wondrous
  item, rare" leaves its spells and items among "Other parts", and now and then a part lands in the
  wrong list. The Workshop now marks both, by how the words are written: "looks like a spell", and
  "filed as a feat, reads like a magic item". Those stand first in their list, and a book that has
  some in the wrong list says so in its row.
- Each has a button that opens it as what it looks like, with all the words of the book in the form:
  a spell in the spell maker, an item or a creature in its own form, a feature as a feat or in a
  subclass. A second button says that the guess is wrong, and that one is not marked again on this
  device. Nothing is moved, and nothing is kept until it is saved.
- The guess is a small trained model of our own (`tools/leftovers.py`, its numbers in
  `leftovers.json`). It runs on this computer, needs nothing installed and sends nothing anywhere.
  It learned from the free rules and from invented text, and from no book
  (`tools/leftovers_train.py`). On 180 invented texts it had never seen: of the things no list took
  it speaks of 76 in 100 and is right in 97 of 100 of what it says, it took no story for a thing,
  and of parts in a wrong list it finds about half, with no false alarm.

### Changed
- The list of a book's parts in the Workshop is taller, so that a form fits in it.

### Fixed
- **The keyboard stays in the sheet after "Let it go".** When a player stopped concentrating in the sheet
  of their hero, the next key could go to the same note on the page behind it.

## [3.19.0] - 2026-12-30

Reload any page that is still open: the shop and the fight ask the server in a new way.
Small things for the fight, the shop sells the last one once, and Mechanics counts what your table counts.

### Added
- **Hiding ends by itself on the DM's side too**, when the hidden hero makes an attack roll or casts a spell
  with a Verbal component. The phone did so already; now the DM reads one line about it, with "Still
  hidden" to put it back, and it also ends when the phone did not see to it. Nothing else ends it: the
  app cannot see walls. With Supreme Sneak it asks the DM.
- **Both phones are told when a hero changes hands.** When the DM gives a hero to another player, a card
  says so to the one who has it now, with "Show me", and to the one who had it, with who plays it
  now. Whoever is left with no hero is shown the way to the Lobby. It stays until it is read.
- **"Your turn!" on every screen of a player.** On Market, Story, Roleplay, Build and Settings, and on a
  phone also on Hero and Pack, a card says so when the turn comes, with "To the fight". It buzzes and
  sounds once for each turn, whatever screen is open. Whoever saw the fight in this turn gets no card;
  the menu has a dot on "Fight" as long as the turn lasts. "1 more" on that card brings up the trade that
  waits behind it. On a phone the page under a card can be scrolled out from under it.
- **A phone that cannot buzz lights up instead.** An iPhone gives a page no way to buzz. Where the
  phone would, the edge of its screen now lights up once, or twice when the DM asks for something.
  Whoever asked their device for less motion sees no light; the words stand there for everybody.
- **A failed save puts the spell on them.** Ask for the save against a player's Hold Person, press
  Apply, and whoever failed has it, from that player, for as long as they concentrate. The player's
  phone offers "Leave it to the save", and stops asking when it is done. The form has a tick for it, and
  a condition you pick yourself goes first. The same for a spell of a foe. A spell only for a Humanoid
  or a Beast says so on the foe it does nothing to, and is not put there.
- **An attack with a save inside asks for it.** A Ghoul's claw that hits has a button "Save: DC 10 Con",
  with the target, and what a failure does, filled in.
- **The save at the end of a turn is asked for.** Who saves again (Hold Person, a Quasit's Scare,
  a Gorgon's breath) stands above the fight as their turn ends: one press asks, a success ends it, and a second
  failure does what the stat block says. It waits over a reload, Back takes it away, and only you see its DC.
- **A foe's uses are counted.** What a stat block has "3/Day" stands on the foe's line as dots, like
  its legendary actions, with "Spend one" and "Give one back", and one more in its lair where the
  block says so. A reload keeps them, and no player is sent them. A foe that fails a save has the
  button **Legendary Resistance** beside its answer: one press makes it a success and takes a use.
- **A foe's spells have buttons.** On its turn a caster shows them under what it can do: Fireball asks
  for the save with its DC and the damage rolled at the level the stat block gives, and with the
  condition where the spell leaves one; Scorching Ray rolls its attacks at the target. What it casts
  so often a day is counted, and a spell it has to concentrate on is noted. The others are under "Its other
  spells": a press says it is cast and counts it.
- **What a fight was worth in XP.** When the foes are out, and after the fight, the DM's screen says
  the XP of the foes that were beaten and what that is for each hero. It names a foe with no XP
  written, and says who was not beaten. The DM's Story keeps it. No player is sent it.
- **The DM can give Heroic Inspiration** and take it back, under "Heroic Inspiration" in the party's
  table. The phone says so at once when that hero is open on it, and it is in the Story. A hero who
  has it is not given a second.
- **The Armor Class of a foe is yours to tell.** Players have not been sent it since 3.17.0. Now the
  fight on their screens says "AC ?", and that the DM says if it hits. "Enemy AC: hidden", beside
  "Enemy HP: hidden", turns it on and off, also while the fight runs: a tap on a foe then says it.
  *Odds players see* goes its own way, and the stat block of a monster you kept back stays kept back.
  A monster of your own reaches a player's phone without that number, whether it is in a fight or not.
- **Mechanics: magic items have a family of their own**, and 52 more rules stand in the list. They
  are not built yet and say so, with what a table can do for now. "Poison" and "disease" each
  find all the rules about both.
- **How many items a hero may attune to is yours to set**, from 1 to 10, on Mechanics. Nothing is
  taken off anybody: who has more keeps them, and the page and the pack say so.
- **Carrying by steps can be turned on.** From a third of the most they can carry a hero is 10 feet
  slower, from two thirds 20, with Disadvantage on Strength, Dexterity and Constitution. Each of
  these is yours to change. The page says whom it slows before you press, and the set "Gritty"
  brings it along.
- **The party chest can have a limit**: what all heroes at the table together can still carry. The
  chest says what it holds, and a player who puts in more is told so. You can put in what you like.
- **A rule of your own that came in from a file counts on the sheets.** What it adds or takes off
  is in the numbers of the heroes it is for, and it stands among their features as "Table rule".
- **Count anything your table counts.** On Mechanics, "Make a count": stress, a standing with a
  guild, a doom that comes nearer. You say what it is called, how far it goes, and what happens on
  the way: words, or a number on attack rolls, damage, Armor Class, saving throws, checks or Speed.
  You move it with plus and minus, there or on the Screen under Campaign, and it is live on every
  phone: on Now, Hero, in the encounter room, among the features and in House rules. A height that
  nobody has reached is never sent to a player, and one that is only words you can keep to
  yourself. It can fall by itself at a long rest or with each new day; heroes who rest together
  are one night of a count of the whole table. Every step is in the Story. A form you leave half
  filled is still there when you come back, and Undo of a count you made asks first when somebody
  has points in it.
  "Renown" is ready to be made from, and other rules that are not built yet offer the same form.
- **Wear and repair.** Turned on, each weapon, armor and shield can get marks that take from its
  numbers until they are mended. How many, what they take, and whether a worn out thing still
  works is yours to set. The marks go along in a trade and into the party chest. Whoever
  is offered the thing reads how worn it is before they say yes, and so do you before you approve.
- **Things that grow.** Give one thing in somebody's pack a few heights with words and effects, and
  raise it by a deed or when its bearer has the level. The Screen says when the level is there.
  It counts while it is in use.
- **Points that a player spends.** "Action, luck and fate points" can be turned on, and you can make
  points of your own that come back at a rest, with a new level, or never.
- **An effect can lower the most hit points.** "Give an effect", "Most hit points lowered by": hit
  points above the new maximum go with it, a second bite of the same name adds up, and it stays at
  1 or more. A long rest gives back what was taken and no more, unless you say that it lasts. The sheet and the
  encounter room say what does it and for how long.
  A bite from a foe your players have not met adds up too, and never tells them whose it was.
- **"Leave it out" for a missing spell.** World, Spells: a spell that your homebrew names and that
  your table does without is no longer listed as missing, and holds no feature back. It can be
  asked for again.
- **Credits, at the end of Settings.** Whose work ships with the app and on what terms: the rules,
  the letters, the sounds, the pictures and the code.

### Fixed
- **The row at the top of the Stage goes along with a fight you start there.** It kept saying "Close the
  table" through the whole fight, and Space, which should be the next turn, asked to close it.
- **Another choice for "The odds players see" is on the phones at once.** They often had no chance to
  read at all until your next step in the fight.
- **A thing bought twice in a hurry on a phone.** Press Buy, close the sheet, open it and press Buy again:
  the button said "Buying" for good. Now it says that the first is still being bought.
  And when nobody answers, the button is back at once with the words that say so.
- **The counts of your table are whole on a phone's Hero.** They stand in the band above the doors, beside
  the choices to make, which used to cut them in half.
- **Escape always shuts the window on top.** When the page behind it was drawn again at the wrong moment, the
  key went to that page and the window stayed.
- **A fight nobody could read is not saved.** The server says what is wrong with it, and your players keep the one they have.
- **Buying makes no hero longer than a save may.** A made-up request could put 50 MB into a pack through the shop.
- **What stands in brackets after a monster's Armor Class** stays with you too, as the number does.
  "Enemy AC" says, when you point at it, that odds in numbers let players work it out.
- **The app's own words for each kind of person stay with the DM.** What a keeper or a scholar objects
  to, what moves them and what puts them off came to every phone in one file. It is two files now, and
  at an open table the DM's one is given to the DM's seat alone: a player, or a browser with no seat,
  is told there is no such file. No phone keeps it, and a browser that becomes a player's lets go of
  it. Playing alone or with no network works as before. The words are still in every copy of Toon
  Anvil, so who downloads the app can read them there; what you write yourself is in no copy.
- **One press of Apply hurts everybody or nobody.** A page loaded again just after the DM applied a
  save could leave the save closed and a hero unhurt. Now the fight, every sheet, the conditions of a
  failed save and the lines in the Story go in one request, and the server writes all of it or none
  (`/api/land`, `tools/landing.py`). When the answer is lost, the screen says it does not know, reads
  the fight again, and a second press is the same press: nobody is hurt twice. The button says
  "Applying" until the answer is there, and what the DM presses meanwhile is sent after it. The spell
  itself (Hold Person) is put on whoever failed right after that, in a second step; when the answer is
  lost, the screen says to look for it. With no server, one sheet is still saved after the other.
- The page Mechanics hears what another screen changes while it is being opened, as the other pages do.
- **The last one of a thing is sold once.** Two phones could both buy it. Now the coin goes, the
  thing comes and the shop writes it down in one go, or none of it happens: who is too late keeps
  the coin and reads that it is sold. When the answer is lost, press again: it is bought once, also
  when the price has moved or you bought something else in between. Some of one kind, bought in the
  Market of a phone, are one act too: all of them, or none. No price below what a shop could ask is taken.
- **A stranger behind a tunnel or a proxy is no longer taken for the DM.** A tunnel on your computer
  looked like you, so whoever had its address could open a table or read everything. What comes
  through one is now refused, with one sentence that says why. Your own wifi and this computer go on
  as before. A tunnel that hides what it is cannot be told from you, so do not set one up.
- **Whoever has not joined does not see the name of your adventure,** in the campaign, in the heroes
  or in the Story, nor from an old map or a damaged file. Nor do they see which book you play from
  or what your table counts. It shows once they have a seat.
- **A new level under a bite is counted right.** When a bite held the most hit points at 1 and the
  hero gained a level, the wrong maximum came back at its end, and with two bites a few hit points
  for nothing.
- **Before the press, a weapon that is worn out is one line:** "Longsword: of no use". It was a list
  of words out of the program, and the next weapon could be taken for it.
- **A thing that has left the pack gets no rule.** The form asks you to choose again. It made a rule
  for nothing at each press before.
- **The form "Change it" knows what your other screen did.** A rule that was removed there takes its
  form along, and one that was changed there says so, with a button to start from it as it is now.
- **Phones hear it at once when hidden rules are shown or hidden** by deleting them or by putting back
  a daily copy, as they do when you press the button.
- **One hero with impossible numbers no longer keeps a whole backup shut.** A level of 900 or a
  Strength of 99 is put right when the file is read, and you are told what was changed. A hero that
  cannot be read at all is left out, by name, and everything else comes back. Saving a backup says
  it too, while you can still mend the hero. And such numbers are refused when a hero is saved.
- **A page that was left open since an older version no longer wipes parts of the fight.** It sends
  the fight without what it never heard of: timers, what a spell did, who was asked early. The
  server keeps those now.
- **A hero has one player on Windows and macOS too.** A second one could claim the hero by writing
  its id in other capitals.
- **What is left of a refused request is thrown away.** The server read it as the next request, and
  did what it said.
- **A player cannot send a line of 20 MB to the Story.** One MB at a time is the most.
- **The warning on leaving a sandbox names the button that is there:** "Save to my library", or
  "Save again". It named one that does not exist. And what you have saved is no longer called lost.
- **The start of the app offers the example subclass** while your inbox is empty, and says where to
  press. It looked for the wrong kind of file and never said a word of it.
- **The script for an evening at the table** (`docs/PLAYTEST.md`) has the fight room that opens by itself,
  the foes nobody sees before initiative, and hiding. A new part goes through what came with
  3.16 and after it, for you and one phone.

## [3.18.1] - 2026-12-30

### Fixed
- **Two foes of one kind can be told apart on a phone.** In the picture of a fight both "Goblin
  Warrior 1" and "Goblin Warrior 2" read "Goblin...". The number is always seen now, and the kind
  is what gets shortened.

## [3.18.0] - 2026-12-30

The DM's side, from the first book to the last session, a helper that writes like your book, and a
new logo. Reload any page that is still open. Make a backup first, as before every update. An older
campaign keeps everything; its clock begins in the morning, and nothing in it changes before your
first press.

### Added
- **A row that knows where you are.** Bring in, Get ready, Play, Wind down, Put away: it stands over
  the DM's five tabs and names the next thing to do. One button does it, and so does Space.
- **Bring in and Get ready are boards.** Drop a book anywhere on the Screen and watch it being read.
  Then every chapter is one bar: from the book, yours, filled by the app, open.
- **Campaign at three heights.** The world, a region, a place. The world has its regions on your own
  map, who holds them, wars and pacts. All that the Deck did is in here.
- **The clock of the world.** While a session runs: ten minutes, an hour, a long rest, a day, and
  Back. It says what is coming due. Players see words such as "late afternoon".
- **One small menu for a fighter.** Press a name, or the right button on the row: Harm, Heal,
  Condition, Reaction, Move, Notes. The turn order runs along the top, and a bar shows what the
  picked one can do. `?` shows every key.
- **Who is tied to whom** stands over a talk, with the person on stage in the middle.
- **Made for a PC.** While a session runs every tab fits a small laptop with no scrolling. A wide
  screen gets a third column for what you read. Columns can be dragged, and the side folds.
- **The end of a campaign.** Say what became of each person, write a last word, and choose what the
  players keep. Save the campaign as one file, put it away, take it out again, or delete it for good.
  Deleting needs a saved file and the name typed, and says what goes and what stays.
- **The helper.** One card on every tab with up to three offers that fit the moment. Each says which
  kind of model does it, about what it costs and what leaves your computer. What comes back is a
  draft: Keep, Another or Throw away. Five sizes of model, a limit for an evening and one for a press.
- **It writes like the book your campaign came from.** The app works out how the book is written and
  tells the model. "Sounds like" on the card shows it, and you can put it right or turn it off.
- **Parts of your books go to a service only if you say so.** The switch is in Settings and off at the
  start. With it off, a service gets the manner in the app's own words and no sentence of the book.
- **Works of the helper:** fill a scene or a chapter, read the book for holes, fit a fight to the
  party, what a foe does next, names and signs, three ways on, what changed after a session, what
  became of everyone, and the whole campaign checked. Long works run while you go on, or overnight at
  half the price.
- **Free things.** The screen stays awake while a session runs. The campaign's file goes to a folder
  you pick, each time you close the table. A file of a free fantasy map maker becomes your regions
  and towns. Hold a button and speak a note, if whisper.cpp runs on your computer.
- **A new logo.** A T and an A that make an anvil, with a die over it: gold for players, steel for
  the DM.

### Changed
- **The Deck is part of Campaign.** Its old address still leads there.
- With "Automatic", a service you have a key for now comes before a model on this computer.
- Ollama on another computer counts as leaving this one. It gets no recap before you turn that on.
- An effect of an hour ends after an hour of the world's clock, and not at midnight.
- The DM's own note on a fighter is not sent to the players.

### Fixed
- "Next turn" and "Start the fight" in the row work on the Stage too.
- A roll made in the second the table was opened was never shown.
- News that came while a screen was still reading was lost until the next news.
- A text you were reading jumped to its top when the page was drawn again.
- On a very slow computer the app could stay at "This is taking a long time".
- On the DM's fight page a press was dropped when news drew the page again under the finger.
- A backup that holds what this version adds for the DM is refused by an older app. That app would
  have sent it to the players.

### Not yet
- No real service and no real book of yours was used to test the helper. Look at the first drafts, and
  at "Sounds like", before you lean on them.
- A second window for the players on a television, and the arena.

## [3.17.0] - 2026-12-29

Reload any page that is still open. Wide screens and the DM's page look as they did, but for the
new rule about odds and one thing: players are no longer sent the Armor Class of anyone in a fight
but the heroes, on any screen.

### Added
- **A new player's phone.** Every player screen is now one frame that does not scroll away: what
  you read stands at the top, what you look at in the middle, and what you press under the thumb.
  It fits a small phone of 360 by 640. A fight changes the scene and nothing else moves.
- **Three commands and More.** What your hero does most stands on Now and in the fight room. Pin
  your own three under More: a pin keeps its place, also when its slot is spent or the thing is put
  away, and then says why. An empty place is filled by what your hero is.
- **Ready, then roll.** The first tap shows what a command will do, and the second one rolls it.
  You see the number to hit, the least, the most and the usual damage, a critical hit, and for a
  spell its area, its save and what a higher slot adds. Back spends nothing. What is promised comes
  from the same sums as the roll.
- **Your odds against a foe.** Aim at one, and the phone shows the chance and the number you need.
  The DM decides how much players see under Mechanics, *Odds players see*: numbers, words, or
  nothing. It starts with numbers.
- **The Hero in six doors.** Checks, Attacks, Spells, Features, Defences and Rest, each saying what
  is behind it. A check is made ready the same way, with the DC the DM said.
- **Story, Party, Pack and Market in the same frame.** Tonight's newest things first with the rest
  behind a door, a row for each hero, a sheet for each thing you carry, and a way to buy that stops
  at your purse. A talk has a screen of its own.
- **Keep a monster from the players.** The stat block of a monster of your own has the button *Keep
  it from the players*. Until now a player who asked the server for your monsters could read them,
  whatever the odds were set to. No screen of theirs shows them. Putting new words over a monster
  leaves it kept back.

### Changed
- On a phone, what the table wants of you lies on the scene and never on a button, with a count.
- Back on a phone closes the sheet, the page or the ready command that is on top, one at a time.
- Hit points stand once on a phone, in the bar at the top. The large flask is for wide screens.

## [3.16.0] - 2026-12-29

A new measure for "Balance all", with help for friends in it, and nothing of a lined-up foe on
the players' phones. Reload any page that is still open. What you measured before is kept, apart
and marked as old. Make a backup first, as before every update.

### Changed
- **What was measured stays when the app gets a new version.** Until now every answer was
  thrown away then, and measured anew. An answer goes only when the measure it came from
  is not used any more.
- **Balance is measured in a written test campaign.** Every subclass now plays the same
  adventures from level 1 to 20, and three things count: the damage it does, the harm the
  hero takes, and the harm it keeps off its friends. A difference counts when it is more
  than 5 points, where it was 10. "Balance all", the bench, the printed page and the play
  guide all go by it and say so. One notice in the Workshop tells it once.
- **Old answers are kept, and kept apart.** What was measured before stands folded at the
  end of the list, marked with its test campaign. It is never part of "Keep all", and it is
  measured again only when you press the button beside it. The same will hold when the standard
  measure itself changes one day: its older answers stay, folded by themselves, with the
  number of their measure and what counted as level then. When there is no more room for
  answers on a device, the oldest of these go first.
- **The app says how good its measure is.** A fold beside the numbers says what was found
  when faults were planted on purpose: 71.5% of the biggest ones, where the target was 80%,
  so the target was missed. Of large gifts to the hero's friends it finds 90.2% and of small
  ones 59.8%, all but a bonus to saves, which it never finds. Those gifts were given to it as
  rules: how well the app reads them out of a page is another matter. The fold also lists what
  no fight shows, such as a push, or moving a friend.
- **A weapon gift on a spellcaster is not called balanced.** A spellcaster casts spells in
  these fights, so extra weapon damage is hardly seen. The list, the bench, the printed page
  and the play guide say so, and when that is most of a subclass it stands under "Too little
  was measured to say". A Monk, Rogue or Wizard that comes out level also
  hears that it stood beside a hero with no subclass.
- **"Not judged" says why,** in the list, on the bench and on the printed page, and that it
  does not mean weak.
- **"How long it takes"** goes by what this device took the last time.
- **Help for friends is played in the test campaign.** Bardic Inspiration, Cutting Words, a
  Paladin's aura, the healing of the Life Domain, Bless and Heroism are used in the fights.
  Only what came of it is counted: damage that would not have been done, and harm that would
  have landed. The Bard comes out about 16 points stronger for it and the Cleric about 5, so
  subclasses of those two are set beside a stronger one.
- **Your own subclass can help its friends too.** There is a new kind of rule, "Help for
  friends": an attack at once, a bonus, Advantage, temporary Hit Points, healing, less damage,
  and when it happens and what it costs. The app reads it out of the words where they say who
  gets what, how much and when, and you can write it by hand or change it. Export and import
  keep it. The sheet does nothing with it: it counts in "Measure balance" and "Balance all"
  only. The reader misses wordings, and it makes no rule of a sentence it does not understand to
  the last word: a limit such as "against Undead" or "in a tavern" was dropped before, and the
  rule was wrong. On 20 new sentences, written by whoever mended it and tried once, it read 8 of
  the 10 plain ones. Of the 10 with a limit or a trap it read one with its limit and left nine
  alone. None came out wrong. "Balance all" counts the help but cannot change its numbers yet.
- **Help for friends keeps to its limits.** A price is asked for every gift, also for one that
  comes with a spell slot or with healing, or is always there. "Once a turn", the kind of
  damage and "at least 1" are kept. Resistance is given once and not twice. The form offers only
  the moments that a fight plays, and an older rule with another one is named as not weighed; one
  of them stopped the whole measurement.
- **What changed nothing is not called level.** An armour class of 5 for a Fighter in plate
  came out "5% under" and "No large difference seen". Each feature that left no trace is taken
  out and the same fights are played again. When nothing changes it is not counted, and with
  too little left it says "Too little was measured to say".
- **A subclass saved before this** says "A new rule was found. Open it and tick it." where its
  words help a friend, and no longer that no fight shows it. Near the line a number has a decimal
  ("5.2% over"), and help for friends is not called "live", for the sheet does nothing with it.
- **"Keep all" leaves a strong Monk, Rogue or Wizard alone.** No fight shows what the standard
  subclass of those three gives, so yours stood beside a hero with no subclass and looks
  strong for that. The row says so, and you can still take the change by itself.
- **What is guessed in that.** The three friends are all alike. A friend gives up nothing for a
  Reaction spent on the hero's word. How many friends an area reaches is a rule of thumb. Foes
  strike at a hero who heals as at one who helps in another way: by that the Druid stands 0.2
  points lower and the Ranger 0.6. That the Bard gains so much is
  accepted. The fold "How good this measure is" says so too.
- **Foes do more of what their page says.** Their Bonus Actions that ask for a save are played,
  and so are gazes and spells that do no harm but take a turn. A hero is asked for about twice
  as many saves. Walls, curses and what comes only to somebody who is held are still left out.
- **A hero carries what the subclass trains them with,** at each level where it is better than
  what they had. Training with medium armour was worth nothing to a Wizard, a Druid, a Bard or
  a Warlock. Now it is worth 4 to 7 points. Left as it is: better weapons are carried from level 1,
  also when the training comes at level 3, and shields and single weapons give nothing more.
- **A class of your own beside a standard one.** Where one standard class is clearly the
  closest, more than 11% is a word about the class. Elsewhere it is 18%.
- For whoever reads the numbers: the standard test campaign is now measure 2. No version that
  went out had measure 1. The whole proof was played again for this, and `tools/scales.mjs`
  has a row for gifts to friends, with its bar written down before the row was played. It no
  longer ends with "Every bar is met" when that holds only with weapon gifts on spellcasters
  counted apart (87.2%): it says that the bar is missed.
- **The documents say what is there.** The README, the roadmap and every plan were
  read against the code of 3.15.0. What was out of date is put right, and each plan says
  at its top how much of it is built. All that is unfinished stands in one list,
  `docs/PROPOSAL-UNFINISHED.md`: each row has a number and says whether it is done, being
  built, open, or waits for you.

### Fixed
- **A press on the DM's fight page is no longer lost.** When a hero's hit points changed at
  the very moment you pressed Apply, Next turn, Hit, Heal or a player's hit, nothing happened
  and nobody was told. The press counts now, once, as long as the button is still under your
  finger and still means the same thing.
- **Two quick presses about who is hidden both count.** Hide a hero and at once hide another,
  or say that one is found: the second press was dropped without a word while the first was
  still being saved. Now it waits for its turn.
- **Foes stay hidden in the corners too.** Until you roll initiative no player reads who a
  lined-up foe is in a hero's sheet or in the Story, also when you lined up, gave effects or
  ended them before you opened the table. What a foe laid on a hero says "the DM" to the
  players, and the foe's name to you. With the roll the players read the name too. A foe you
  take out before that is never named to them.
- **What a foe lays on a hero before the start ends as it should:** by that foe's own turn once
  the fight runs, and at once when the foe stops concentrating, is taken out, or the fight is
  cleared or the table closed.
- An effect a foe laid **before this update** can still name that foe. Take it off first.
- A hero lined up on the foes' side hears what was done to them, and what heroes gave each
  other before you opened the table is in the players' Story.
- **A save the DM asks for stands on a phone once.** A phone that was slow to open the fight room
  showed it there and on the card at the foot of the screen as well.
- **A press counts when the screen is drawn again under the finger.** News from the table in the
  very moment of a press could lose it: a save was then not sent, and nobody was told. The
  press now goes to the new button, if it is surely the same one.
- **Who joins and presses a screen at once stays there.** A moment later the app took them back to
  Now, and the press was lost.
- **On Python 3.9, a wait that took too long is called by its name.** When the wifi drops while a
  book is sent, the app says that only a part arrived, and when a paid service stays silent it says
  that it did not answer in time. Both had other words before, on that Python only.

## [3.15.2] - 2026-12-27

Reload any page that is still open.

### Changed
- **Players do not see the foes until you roll initiative.** While a fight is only lined up, a
  phone gets the heroes who are in it and nobody else: no foe, no helper, no number, no name, no
  place on the map, and no sign that something was added. What you do to a foe before the start
  stays out of the players' Story, and an effect a foe lays on a hero before the start says it is
  from the DM. With the roll everybody arrives on every phone at once, with "A fight begins!".
  The next fight is hidden again. Your own screens show all of it, and say so beside the line-up.
  Rolling your own initiative before the start works as before, and so does a save you ask for.
  A helper shows from the start of the fight: before it, nothing says for certain that one is on
  the heroes' side.

### Not yet
- What you do to a lined-up foe **before you open the table** can still be read in the players'
  Story. Open the table first, then line up.
- An effect a foe lays on a hero before the start does not end by that foe's turn or
  concentration. End it by hand.
- What you do before the start to a hero who is lined up on the foes' side is not told in that
  player's Story.

## [3.15.1] - 2026-12-27

What an outside look at 3.15.0 found. Reload any page that is still open.

### Fixed
- **Nothing is lost on a phone that has not heard of the hit.** A healing potion, a long or a
  short rest, new temporary hit points, a death save, and Heal, Death save and Clear conditions
  in Combat are worked out on the hero as they are now, also where the screen still shows them
  at full. A potion used to be gone and to heal nothing.
- **The library goes on working in another folder.** After the installer brought the books of an
  older copy along, or after the folder of the app was moved, the list of books still named the
  old place: books were read again there, filing one failed, and once the old folder was deleted
  each book was called gone. A library that is in that state mends itself.
- **Your own sounds work in the copy that is downloaded.** A file they need was missing from the
  ZIP, and each page that opened wrote a fault in the app's window.
- **The turn order of a fight shows the heroes as they are.** On the players' screens it kept the
  hit points and conditions of the last turn: somebody who was down stood there at full.
- **No deed is earned after the DM has left.** A DM's page that closes while the game runs now ends
  the running, and one that opens in Set up does so too. A second screen of the DM's keeps the
  game going.
- **The encounter room and the Hero page say the same.** After the fight the room's short rest is shut
  when the table's limit is used up, and says so. The house rules are in the room too. Who has no
  hero of their own is no longer offered another player's attacks.
- **Small ones.** "Analyse" beside a book's subclass is no longer cut off on a phone. The World book
  without a campaign no longer says "null", and the DM's Story has no empty panel then. The switch
  for recaps in Settings stands under its heading. A human hero from before 3.12 is asked which of
  the class skills is the Human one, and is not told to take one back.

## [3.15.0] - 2026-12-27

Checks: a skill, a tool or a saving throw outside a fight, from "what are my
chances" to the DM asking every phone at once. The 2024 rules. Spells the DM
makes, a species, a background, a feat and a whole class of your own in Build,
more of a PDF read, and the rules a table plays by, on a page of their own. Reload
any page that is still open.

### Added
- **The encounter room.** When the DM rolls initiative, "A fight begins!" fills each
  phone in the fight, names both sides, says when you go, and opens one room with
  everything in it: the turn order with whoever is up first, your hit points, what you
  have used this turn, attacks and spells, what you can spend, potions and wands, checks
  and saves, a reaction, and the save the DM asks for. On a laptop it stands side by side.
- **The room comes and goes with the fight.** "Now" in the menu is "Fight" while it lasts.
  At the end it says how it went and leads back to where you were. Who is writing, building
  a hero or trying things in a sandbox stays there and gets a button. Who joins later gets
  a card, and who is not in the fight may watch.
- **Deeds are given by the DM.** While the DM runs the game, the app notices when a hero
  earns one and tells the DM, on whatever page they are. Send gives it, "Not this one"
  turns it down, and until then the player hears nothing. What happens in Set up, or with
  no DM, earns none.
- **A deed is announced in full**: the room goes dark, light turns behind the medal, and
  the name stands in large letters. It says it once, never blocks a tap, and has its own
  place for a sound.
- **Five difficulties for deeds**: Easy, Fair, Hard, Heroic and Legendary, each with its
  own badge of set stones. Eleven new deeds, nine of them on the upper steps, from Slayer to Living legend.
- **Build and the Market stop at the limit.** At the number of class skills, Expertise,
  cantrips or prepared spells the rest is locked until one is taken back. A spell above
  the hero's slots, a subclass before its level, a level past 20 or past the DM's grant,
  and a class twice are locked too. Scores are rolled once and
  the six then change places as you like, and the starting package is
  taken once.
- **"Lift the limits"** in the DM's Setup opens Build again for a house rule.
- **The hit point flask is on Now** as well as on the Hero's Numbers.
- **A new app icon**: the anvil and the glowing die. iPhones get an icon of their own size.
- **Pictures on the player's screens.** Pixel art made for this app: a class emblem, a
  picture for each kind of thing in the pack and at the Market, conditions, spell
  schools, medals for deeds, the land the party is in, the four shops, the coins, the
  cards, the moments, and a scene where a page is still empty. They work offline and
  need no key. A thing nobody has named is drawn by the name the player reads. The DM's
  desk stays plain.
- **Two faces for each species** in Build, side by side, and a token for the background.
- **Your own sounds.** In Settings, under Ambience, the DM can hear each sound the app
  plays, have a new one made with an ElevenLabs key, keep it, or go back to the free
  one. The price stands on the button. Files put in `data/sounds` by hand count too.
  Every phone at the table plays them, and the free one plays where one is missing or
  broken. They are never part of this repository.
- **24 new places for a sound**, most of them silent until the DM has one: a letter, coins, a
  trade offered, a condition, a fight won and more. Only the device it is about plays it,
  and none says how a check went.
- **Ten more beds for the Ambience**, such as a forest, a town and a battle, when the DM
  has a recording. Ambience offers the one that fits today's land.
- **A check reaches a player on any screen.** Reading the pack or the Story, a phone
  says "The DM asks for a check" at the foot, and one press goes to it.
- **"Call it" beside every check of a scene** on the DM's Screen. It fills "A check" at
  the side and asks nobody by itself. Who hides stands there too, on every tab.
- **A craft is finished by the day that turns**, on the Screen as on the Deck.
- **Make a spell.** World has a tab "Spells", and the search offers it when it finds
  nothing. The DM fills in a form, starts from a spell that is there, or pastes the
  words and looks over what the app read. The card says in plain sentences what a
  casting will do. A made spell is cast like one of the book: slot, attack, save,
  damage, Concentration, higher slots, what it leaves on somebody, the simulator.
  It can be kept from the players until it is shown to them. A class or a feature of
  yours that names it is sent to them without that name, and the class's review says so.
  Give it a new name and the old one stays a secret; before you remove it, you are told
  where the players could then read its name.
- **How strong a made spell is.** Under the maker's card: which level the spell
  plays like beside the spells of the rules, what that is made of, what could not
  be measured, and what would bring it to its own level. A note says when to look
  yourself first, and a fold says how good the measure is. The form asks "Does the
  damage come again on later turns?", and reads it from the words when you do not say.
- **A book's spells into the maker.** Each spell a PDF gave has "Open in the spell
  maker", which fills the form from what was read and marks what to look at. "Keep
  all … spells" above the list keeps every one that is sound, writes over nothing,
  and names those that are here already and those it refused, with the reason.
- **Missing spells.** The same tab lists every spell the DM's homebrew names and no
  book here has. One press makes it, or says which spell is meant by the name.
- **A pack of spells.** All of the DM's spells in one file and back again, with a look
  at each before it is kept. Nothing is written over unasked.
- **The rules of a table, underneath.** Every rule a table can bend or add is written
  down in twelve families, each with how far the app carries it. Most say "Not built
  yet". The campaign keeps what a table plays by, every phone has it before its first
  sheet, and a change can be seen before it is made, wait for a fight to end, and be
  taken back.
- **Mechanics, a page of its own for the DM.** Every rule stands in its family, with
  how many are on and how many you changed. Search looks through all of them. Open a
  rule and it says what a change would do to each hero before you press, what the book
  says, who it touches, who knows, and what was changed when, with Undo. Sets change a
  whole table at once. Rules go out to a file and come in from one, and nothing is
  switched until you have seen what it would do. Nine rules can be changed today, the
  ones below. Of the 215 listed, 180 say "Not built yet"; the rest say where their
  switch is, or that they have none.
- **The server's guard for the rules of a table.** Players are sent the rules you show them, field by field, and never the
  setting that is yours, your book's file name, or a step nobody has reached. Rules
  you keep secret, with their counts and their lines in the Story, reach no phone,
  and nothing says that one was saved. A rule you hide later takes its old lines
  with it. No rule of a table can change an ability score, a spell save DC or the
  most hit points. A backup that holds such rules is refused by 3.14.0 and older.
- **House rules at this table.** Players read the rules you changed, in the same
  families, from the sheet and from Settings: what the book says, and after it only
  what is different at this table. A secret one is never named there.
- **System shock can be kept to yourself**, and it still works on your screen. The save
  you ask for names no rule. Instant death cannot be secret: the players' own Damage
  button plays it.
- **What a sandbox takes along.** Kept in your library, its rules go with its campaign
  and never onto another one. Where that campaign has other rules already, the
  sandbox's goes in beside it as a copy.
- **The first four rules a table can bend, in the fight.** Flanking: a tick beside a
  hero's extra dice, and on the line of a foe, gives Advantage, +2 or +1 in melee, and
  the DM reads it on the hit. Each side can roll initiative once, a plain d20, and
  whoever walks in later takes their side's number. A tie goes to the better modifier,
  the heroes or the foes. Opportunity attacks can be off.
- **Rests as the table has them.** A long rest can give no hit points back, and then
  Hit Dice can be spent at it. It can give back all Hit Dice, half or none, and ease
  0, 1 or 2 levels of exhaustion. A day can hold a number of short rests, which the
  sheet counts and then offers no more. How long a rest is and "a safe place" are
  words the player reads before they rest.
- **Critical hits as the table has them.** The dice rolled twice as in the book, or at
  their most with a roll on top, or the dice and the number both doubled: for a hero's
  attacks, for spells that roll to hit and for foes. A foe's critical hit can be a
  plain one against heroes below a level, and the DM's line says so.
- **Dying as the table has it.** The number a death save needs, from 5 to 15. Failures
  can stay until a short or a long rest, whoever heals the hero. Dropping to 0 can
  cost a level of exhaustion or two, and the sixth kills. When the table goes back to
  the book, failures kept from before are forgotten the next time that hero drops.
- **Instant death.** A hero struck to 0 dies at once when what is left over is as much
  as their most hit points, as the rulebook has it. A new campaign has it. One from
  before plays on without it, and the DM is offered it once.
- **System shock.** After one blow of half a hero's hit points the fight offers the DM
  a Constitution save. What a failure does is the DM's to say.
- **Natural 20 and 1 outside attacks.** On checks, on saving throws or on both, a 20 on
  the die always makes it and a 1 never does. The chances, the roll's card, the DM's
  list and the save for a concentration count it the same.
- **A change that waits for the end of a fight** is made when the DM clears the fight,
  and before the next initiative is rolled. Several changes of one rule wait together,
  and taking a set drops what waits and says so first.
- **Whose phone is behind.** When a player's last roll was by the rules as they were,
  a line above the DM's order says whose, and to load the app again there. Also at a
  table that was opened without a campaign, or where another one was made active since.
- **The chance of a check.** A skill or a tool on the sheet says its chance against
  a DC in words and as a figure, with what lies on the hero counted in. What it
  cannot count it names beside the number.
- **A tool opens.** Its ability, what the book does with it and at which DC, and a
  roll that adds the proficiency bonus. "With a skill" gives advantage when the
  hero is proficient in that skill.
- **Floors and second tries.** Reliable Talent lifts a low die to 10. Tactical Mind,
  Heroic Inspiration and a lent die are offered on the roll's own card.
- **A skill with another ability**, when the DM says so. Primal Knowledge offers
  Strength by itself while raging.
- **Passive scores for every skill**, with advantage as 5 more and disadvantage as
  5 less.
- **The party's chances.** Beside every tab of the desk, under "A check": every hero's chance at the
  DC you chose, the book's ladder from 5 to 30, and a chart with one line a hero.
- **Ask their phones.** Pick a skill, a tool or a saving throw and who tries, and
  press it. Each player is asked on their own phone, rolls there or types the
  total of real dice, and your list fills in. A roll in the app shows on the
  table's dice; a typed total goes to you alone.
- **A DC you keep.** Leave "Tell them the DC" off and the number stays on your
  screen. The phones are sent no DC and no word of who passed. You may change it
  while the check is out.
- **As a group.** One call to the party passes when at least half pass, and your
  screen says where it stands as the totals come in.
- **A second try corrects the total you have**, and the row says what stood before
  and what was used.
- **Call it.** Under an item's words, a rule, an entry of a stat block, a generated
  trap, a part of a page, a prepared line, and in Find: a button that fills the
  check with what the text asks for. It asks nobody until you press.
- **Hiding.** A Stealth total of 15 or more can be kept as the DC to find that
  hero. Their sheet shows Invisible and the number. A panel on the desk sets each
  foe's passive Perception beside it and rolls a foe's search, which only you see.
  You end it with a button; an attack or a spell with words ends it on the phone.
- **Help**, from one hero to another's next check, with a skill or a tool the
  helper is proficient in.
- **Making a thing with a tool.** "Make it" under what a tool can make says the
  materials and the days, for one, two or three at work. The materials are paid
  at once. Each day you turn counts, and the finished thing lands in
  the pack. With no campaign, long rests count. It can be put aside, gone on with
  or given up; the materials are then lost. The Story tells you when one is begun
  and when it is done.
- **A big PDF comes in.** Up to 1 GB, sent in pieces, with how far it is: the percent,
  then the page. You can stop it, leave the page, or load it anew. When it cannot be
  taken the page says why, and nothing of the book is lost when the app is closed
  while it reads: it is read again at the next visit.
- **A book of whole classes** is read chapter by chapter, with each subclass under
  its class. Lists, tables, side boxes and companions are kept as such. A book of
  pictures of paper is no longer called scanned. `python tools/split_pdf.py --compare
  book.pdf` sets a book's own contents against what was found.
- **Balance all.** On each book in "From your PDFs", on "Your homebrew" and on
  several pages that were imported together. Every subclass is measured against one
  from the rules, and a list shows where no large difference was seen, which would change
  and from what number to what, and which cannot be measured and why. Nothing is changed
  until you press Keep, on a row or for all. Left out of Keep all, with the reason on
  the row: a number you set or a text you put right by hand, one you went back from, a
  subclass of which less than half was measured, a change that goes the wrong way, and
  one after which it is still not level. It runs beside the page, can be stopped and
  gone on with, and measures nothing twice.
- **A change is played again** with twelve campaigns of other dice before it is
  offered, in the list and beside "Measure + auto-balance". When it did no good there,
  the list says so and offers nothing.
- **A card after an import** says what was found and asks whether to balance it, until
  you answer. A book sent from the Deck or the Lobby has its card the next time you
  are in the workshop. "Always do this after an import" starts the measuring by
  itself, and never the keeping.
- **A species, a background and a feat of your own.** Dropped as a page or a file,
  or written by hand, looked over in a review and saved. Build then has them, marked
  "(homebrew)", with their rules on the sheet.
- **A whole class of your own.** With numbers of its own by level, points or dice to
  spend, a list to choose from, and magic paid with points or with the slots of a
  class of the rules. It is picked in Build with its subclasses, levels up, rests and
  casts on the sheet. A hero whose class is not here keeps the hit points that were
  saved, and a backup brings both back.
- **A species, a background, a feat and a whole class that a PDF book lists** have
  "Open the review" beside "Read" in the library.
- **A subclass of a class of your own** is measured by the other subclasses of that
  class, beside the standard class most like it, with the reasons for that choice.
  What a simulated fight cannot play as itself is "not judged", and one subclass
  alone has nothing to be balanced against. No number is changed for either. A
  class that casts with the slots of a class of the rules casts in the measure too.
- **More of a PDF is found.** Feats, species and backgrounds of both editions, a
  class alone in its PDF, things that grow by level or by state as one thing with
  its steps, lists of goods with their prices, creatures in a tight table, and the
  book's own rules, which are listed and never switched on. What the page did not
  give is named. Goods, rules and class options of a PDF are read in the library:
  Build cannot use them yet.
- **The places of any PDF book.** A book is seldom one thing. Feats at the end of an
  adventure are found, and so is the chapter of lairs in a book of rules. Such chapters
  of places are a list of their own: the shelf in the Deck says "Open its places", you
  look them over there before they come into the campaign, and only the creatures and
  things that stand in them come along.
  A book of cities, of shops or of places with a number each is read as places too.
- **What a class lets you choose is an entry of its own** in a PDF, with its list, its
  class and its subclass. Feats, species, items, creatures and goods are found in more
  ways of setting a page than before.
- **The answer to a PDF says more of what is missing**: titles that are only drawings,
  lists of spells it left out, columns off the paper, names a scan seems to misread,
  very long entries, and how much of the book is in no entry. A thing whose name cannot
  be read is called after its page, "Spell on page 12 (name not readable)".
- **A book of an older reader says so.** The reader is a new one, so **every book read
  before must be read again**. The library in the workshop names each such book "read by
  an older reader", and in the opened book stands "Read by an older reader. Read it
  again." with a button. A book of up to 12 pages is read again by itself when the
  library is opened, and a longer one when something of it is opened; that takes as long
  as the first time. It needs the PDF: where that is gone, the library says so and the
  book keeps what it had. What you saved out of a book stays as it is.
- **No word of a PDF is lost in silence.** What no list has stands under "other
  parts", and the answer names the pages that could not be read, a scan with a web
  site's line on every page among them.
- **A book for another game is said to be one**, and nothing of it is filed. "Read it
  as fifth edition" files it after all. The same book under a second name is not
  filed twice, unless you press "File it all the same".
- **A thing nobody has named can be sold for what it looks to be.** The Market says
  so on its row, names the price and asks once before it goes. When you give a
  thing veiled you may say what it looks to be worth; left empty, it is the price of
  the plain thing it is made on. One that looks worth nothing has no button. The
  drawer then says where it was sold, on which day and for how much, and you can
  take it back into the drawer.
- **Small heaps of one material count together.** Diamond dust worth 30 GP and more
  of it worth 80 GP pay for Stoneskin. The question names each heap that goes and
  how much of it, the cheapest first. Four ivory strips may lie in two entries.
  If the pack changes before your yes, so that other amounts would go, it asks
  again. A casting taken back gives every heap back, in an old pack too.
  Where a spell asks for one diamond, two small ones are still not one.
- **A cast made just before the fight waits in it.** A spell that asks for a save,
  cast in the ten minutes before you press Start, stands on your screen when the
  fight begins: "Mira cast Hold Person before the fight". Nothing to ask puts it
  away. One cast a moment before Start, that your page hears only after it, waits too.
- **Who stands near a Hobgoblin Captain is said once.** It holds for the rest of the
  fight, for every save and now for every attack too. A button beside the attack
  changes it when somebody moves. With two captains, say it again when one of them
  falls. No phone hears of it.
- **Who cannot have the condition is said on the save**, before anybody rolls, and an
  immunity that a spell laid on a foe counts.
- **What became of a spell whose save is over** is named on your screen while the
  caster's phone still asks who has it: the save put its condition on the Ogre,
  nobody failed, or somebody failed and has nothing yet. You can put the line away.
- **A script for the first evening at a table**, `docs/PLAYTEST.md`: seven steps with
  the button to press at each, a note sheet and three questions for the players.
  Afterwards `tools/tried.py` (on Windows `docs\playtest\WHAT-WAS-TRIED.bat`)
  counts from what the app wrote how much of it was tried: talks, checks, saves,
  hits, healing and things named. Its page holds numbers and times and no name,
  and nothing leaves the computer. For a clone; the ZIP has none of it.
- **A trial for "Say it another way"**, `node tools/cue_trial.mjs`: with the app and
  Ollama running it asks your model for 48 lines, says which look faulty, and
  writes them side by side for you to read. It tells a model that sent nothing
  from one that used up its room by thinking.

### Changed
- **The rules of the table reach the new screens.** Mechanics stands in the Workshop.
  Find knows the rules of the table: the DM finds every one, a player those they were
  shown. Now has the rests the table allows and the death saves it keeps. On the DM's
  Screen the chances and "How the fight goes" count a natural 20 or 1 and a critical
  hit as this table plays them, "Rules at a glance" lists what differs from the book,
  and a save for a great blow waits beside every tab.
- **Set up and Run are one switch beside "Dungeon Master"**, on every page. On Main, Set
  up shows what is still open and Run shows the scene being played.
- **Deeds mean what they say.** A critical on a 19 is no natural twenty, a hero made at
  level five is not Seasoned, the app's own lines do not count as journal entries, and an
  evening is a day of play. "Called it" is gone.
- **At a table, coin comes from the DM.** A player can still write down coin that was lost.
- An empty answer from Ollama is said in words, "The model sent no words back", for
  every job a model on your computer does. It was taken for an answer before. A
  model that used up its room before it wrote a word is said to have done that.
- "Say it another way" puts up no empty box, and says when a line stopped in the
  middle or is too long to keep whole.
- Heavy armour's disadvantage on Stealth is counted in a check, which it was not.
- In a talk, Reliable Talent counts. A Help for the next check is not used up by a
  talk, which has its own.
- A check card is drawn at a table with or without a fight.
- The measure is about three times as quick.
- **The balance number is the average of two things**: the damage a hero does, and how
  often the hero goes down in a fight. Why it changed stands under Fixed. Inside the
  10% it now says "No large difference seen" and no longer "Balanced".
- **Beside a standard class** a class of your own has one band, 45%. Four in five pairs
  of the twelve standard classes lie within that by the new number, and those that are
  alike lie no nearer to each other than others. It was 40%, or 135% for some.
- **The words of a homebrew feature are read more strictly.** A rule is taken only
  where the words give it whole, in the wording of 2014 and of 2024. Something that
  lasts for a time, is one of several, or has a limit the app does not know is left for
  you. New: lists of proficiencies, flying and swimming, conditions that cannot touch
  the hero, spells by name, uses and what brings them back. Rules you saved stay.

### Fixed
- **The balance of a subclass was wrong in two ways**, in "Balance all", in "Measure +
  auto-balance" and in the play guide.
  - *Toughness counted the wrong way round.* It was how often the whole party fell. But
    a simulated fight ends when the hero falls, so a hero who fell early saved the
    party, and one who takes half damage from weapons came out weaker than one who does
    not. It now counts how often the hero goes down.
  - *Any button counted as strength.* A bonus action that does nothing at all made a
    standard subclass "121% over", and changes to its dice were offered for that. No
    simulated fight plays what a condition, a push or a help does. Neither side is
    played with such actions any more, so that they are worth nothing whatever they
    cost: paid from a pool that a short rest fills, one still sent the whole party to
    rest and counted for that, and so did a pool that holds nothing, such as one of a
    Charisma modifier of 0. They are named beside the number, as "Not weighed". So
    are damage to an area, for the number has only damage to one foe, healing
    spells, which heal nobody in these fights, a feature that is only in words, and
    advantage or temporary hit points of a feature, which no fight uses. While there is one
    that its neighbour has not, a subclass is called "at least level" and never under, and no number is
    made stronger to make up for it.
  - *An action was used in place of better attacks*, and one behind an idle one was never
    used, nor was a Magic action. The hero now uses the best there is, and none that does
    less than the own attacks.
  - *A reaction with a limit counted as if it had none.* One that can be used once a day
    was as strong as the same one every round. It now pays with its uses.
  - *Dice that hurt no foe counted as damage*: those a hero takes, those an ally is
    spared, and those that heal.
  - *The search raised a price until nobody could pay it.* It changes no number of
    something no fight weighs, and no price goes above what the pool holds.
  - Many verdicts change. By a count made from stored runs before this was built, 75 of
    120 homebrew subclasses get another. That count was not made again in the app.
    What was measured before is not used any more and is measured anew.
  - **Subclasses that were balanced by the old number keep their numbers.** The library
    names them until each is measured again or you leave them as they are. They are
    measured from your own number, and when that is level the row says so, with "Go back
    to your own numbers" beside it. In the library they say "Changed by an older
    measure", and others "Numbers changed" and no longer "Balanced".
  - The bench, the page you download and "Balance all" say the same when nothing or too
    little of a subclass is measured. What most of a difference comes from says which
    way: the hero goes down less often, or more often.
- **"Heal" and "Temp" can be read** on the hero's bar. They stood in dark letters on the
  dark bar and looked switched off.
- **"At this table" on the DM's Main tab** marks a secret rule "Secret", and says what a
  rule the book has not does at its usual setting, such as flanking at +2.
- **A rule hidden while Find is open** takes its old lines out of the search at once, on
  the owner's own computer too.
- **The hit point flask was hidden on phones** whenever the quick button was there, which
  is always but in a sandbox. So it seemed to vanish when a sandbox was left.
- **Leaving a sandbox** brings back the hero who was in hand before.
- **Two quick presses** can no longer buy with the same coin, take two starting packages,
  or pick one skill too many.
- **A heal is not lost on a phone that is behind.** It had not heard of the DM's hit yet
  and showed the hero at full, so it saved nothing while the Story told of the heal.
- **A tap on the hero's bar is not lost** when a hit from the DM draws the bar again
  under the finger.
- **A total typed for a save is not wiped** when another player answers first. The
  card at the foot of the screen emptied the box, and "Send" then did nothing.
- **A private word stays with the two people it was between.** Whoever took over a hero
  could read the words that hero had got before. Now only the two who were there read
  them, and no player after the table closes, a word from the DM to everybody included.
  The sheet says that the text stays in the log file on the DM's computer. Words from before this change are closed.
- **"Hand the DM your story" leaves out words between players**, and says how many lines
  it left out. No hero can have the id "party", which made a word to them public.
- **A damaged page of a PDF is named.** One broken link could cost a whole page
  without a word. It costs nothing now, and a page that cannot be read, or only in
  part, is said by its number. Letters far too small to see, or printed as in a
  mirror, are counted and said.
- **More scans are known as scans**: with a margin, cropped, one picture for each
  line, or with a different stamp on each page.
- **Four and five columns, small cards, and titles such as "Room 1" to "Room 8"**
  keep their order and their place. The end of a word on a last line is kept.
- **Fewer things are taken for others.** Doors and ships are no creatures, people of
  a story are no backgrounds or species, a found treasure is no shop list, and the
  levels of a companion are no subclass.
- **An old list opens no wrong entry.** A book that was read again while its list still
  stood on the page could open, or save, the entry that had moved to that place. The page
  now says that the list is new, also under "Open in the spell maker". Ticks for
  "Combine" stay on the subclasses that were ticked, and an open review never stands in
  for another entry.
- **"Parse" writes nothing over unasked.** A monster, an item or a spell of a book that
  is kept already is only replaced after a question, and its rules stay.
- **A book that fails when it is read again** says why in plain words. What it gave stays.
- **A line on who holds the rights takes no room away.** A map credit, a notice on the
  first page or a thief's "trademark" cost a book its rooms. A key to a map with a short
  line to each room is cut into its places, and a list of steps is not.
- **A book of rules is no adventure** for having parts and a page of hooks, and loses
  nothing over it. Features by level that belong to something else are no subclass; the
  answer says how many there are and where. What is printed twice is filed once.
- **More is found in a PDF.** Feats after the last background, "Talents", armour in
  groups, trade goods and services, "Mask, rare", speeds in metres, spells counted
  in rings, and creatures with their challenge beside the name.
- **What you keep from a PDF is what was read.** A spell keeps its classes and
  material, a creature its traits and experience. A creature without ability scores
  can be kept, and what is missing is named.
- Eleven spells of the rules (Charm Monster, Clone, Dancing Lights, Demiplane, Heat
  Metal, Knock, Message, Moonbeam, Planar Binding, Resurrection, Simulacrum) carried
  the first paragraph of their text in the duration too. The table of Reincarnate
  counts from 1 to 10.
- Two subclasses of one name in a book are told apart, and so are two books of one name.
- Moving a book to another part of the shelf no longer overwrites another book of its
  name there. It gets a "(2)".
- A table opened while a book is still arriving: whoever sends it is asked for their
  leave again, before it is filed and before the answer.
- A book that could not be read, or was removed, is no longer said to be split. Each of
  the DM's screens hears of a new book, and not only the first to ask.
- Two servers over one folder no longer lose each other's books from the list.
- The balance counts a spell only when a simulated fight can play it. With no class
  chosen, the button says to choose one. A subclass whose numbers are left alone on
  purpose has its own part of the list, and the button compares one of your own class
  with the others of its book and of the bench.
- Nobody rolls for another player's hero: the server refuses such a roll. Once the
  phones were asked, the desk takes a roll of the log only for a hero somebody
  plays, and says "rolled on their sheet" beside it. A hero nobody plays is typed in.
- A line whose type only looks like a check's ("Check_Answered") is refused.
- Help with a tool asks what the sheet counts: the tool of the class or the
  background, one picked where the book says to choose, a pick of Skilled, a
  thing worn, a rule of a feature. A key no feature asks for, and a tool named
  only in words, count for nothing.
- Help with a tool gives its advantage to an ally who is not proficient with
  that tool, and is used up by that check. Only the helper needs the proficiency.
- The Deck lands by itself only a job the book has: this tool makes it, the hero
  is proficient with it, the materials were paid and the days are the book's.
  Another is named beside the day with why, and you put it in their pack or drop
  it. What lands is the thing of the price list, not what the job carried.
- A foe that is Unconscious is said to notice nothing, and is given no roll.
- On the desk: a total with no DC reads "13, was 7, with Tactical Mind"; the two
  ticks stand on one line; "Call it" on a narrow screen shows the fold's heading.
- "Hidden, as the DM says" where it read "Hidden from the DM". Two heroes on one
  seat read "Ada Reed, Thieves' Tools: 12, failed."
- The focus stays with the keyboard when a hero hides or is found, when the dice
  of a check are rolled, and when a job is put aside.
- A thing made for no materials names no price in the Story.
- **The text of a PDF keeps its order.** Columns are no longer mixed, words broken
  at a line's end are whole, and titles, turned pages and the words typed into a
  form are kept. A book that writes a hyphen as several signs, as the open 2014
  rules do, gives all its spells. Which books are read again is said above.
- **What the DM named or priced anew while the player's Market stood open is not
  sold at the old price.** The Market says "It is not as it was. Look again."

### Not yet
- Of the 215 rules on the page Mechanics, 180 are not built, and six more work and
  have no switch.
- Goods, book rules and class options out of a PDF can be read and not used.
- **"Something for everybody" sounds only on the DM's computer** when a fight is won or a
  quest is finished. Phones hear the start of a fight, not its end.
- How much of a homebrew subclass the app carries out, rule by rule, is worked out
  and tested, and no screen shows it yet.
- The balance hardly sees one point of armour class, and of holding foes, healing and
  help for others it sees nothing. The simulated days and fights are the same as before,
  with one hero and three plain allies; healing spells heal nobody there. The damage of
  an action is counted, but not taken off the foe, so one that takes the whole turn can
  come out 20 points or more too low, and even below the subclass without it. It is
  named, and never called under for that.
- "Plays most like" in the play guide is silent until the reference library is measured
  again on the simulator page. The numbers that came with the app are of an older
  measure, and are no longer laid beside new ones.
- Balance all and "Measure" count the spells of the rules only. A spell you made
  is cast in the simulator's own runs, and is not in those two measures.
- How strong a made spell is, is said for damage and healing. A spell that does
  neither is not judged.
- **How much of a PDF is found differs from book to book.** On 18 books that nobody who
  wrote its rules had seen, the reader found 713 of 1786 entries at the first try, and
  gave 617 that were in no list of theirs. Some causes are mended since. Look a book over
  before you count on it: what was not found stands under "other parts".
- Advice on how to lead a game can still pass for a chapter of places, and a name that
  is drawn and not written cannot be read.
- "Keep all … spells" and "Open in the spell maker" are tried with books made for
  the tests, and with no book of a publisher.
- A background and a whole class out of a PDF book open in the review, and have not
  been tried there. A species and a feat have.
- A class of your own has no slot table of its own and no Pact Magic, and a
  subclass page chosen with the forge closed is taken from level 3 on.
- No table of people has played a night with any of this, nor a talk of 3.12. The
  script for that evening is ready; whether it fits in one, only the first shows.
- "Say it another way" has still not been tried with a real model. The trial is
  ready and needs somebody with Ollama. No model is recommended until then.
- `WHAT-WAS-TRIED.bat` has not been started on Windows.
- The play-test page cannot tell a move you put aside from one its player sent
  anew, nor see a total you changed. It says so.
- A phone hears a call through the notice every phone is sent for a page it may
  not read, so each phone reads the log once more whenever the DM saves a hidden
  page. Nothing is shown by it.
- Nothing ends hiding by itself on the DM's side: a foe that would notice is
  named, and you press.
- A second try on a check card is offered only for the hero the phone has open.
- A day the DM turns back takes the day's work with it, down to what was put
  aside. A thing begun in one campaign and gone on with in another keeps only
  what was put aside.
- A thing that is done is put in the pack when the DM turns the day, or by the
  button on the sheet. Opening the Deck does not do it.
- Whether a helper may help, and whether those who work on a thing may, is yours
  to say. The app does not check it.
- A Spell Scroll, and anything the book gives no price, cannot be made.
- When a player's own spell asks for the save, as Hold Person does, whoever fails
  does not have it by themselves: the caster still says on their phone who does.
- An attack with a save inside it, such as a Ghoul's claw, asks for no save. You
  call for it.
- The save that somebody repeats at the end of their turns is yours to call.
- A cast is kept for the fight only while your page has been open since the Stage
  was first shown. A reload just before Start forgets it.
- The app does not measure 10 feet, and a reload forgets who stands near the captain.
  With two captains it does not know which of them somebody stands near.
- When a spell's save is over, the caster still closes the spell on their phone. The
  save does not do it for them.
- Halfling Luck and Indomitable Might are named beside a chance and not counted
  in it.
- What a veiled thing looks to be worth is said when you give it. To change it,
  take the thing back and give it again. A thing sold does not appear on that
  shop's shelf by itself.
- Which heaps of a material go is not the player's to choose. A heap nobody knows
  the worth of is not added to others, nor is one in another pack or the party
  chest.

## [3.14.0] - 2026-12-26

A phone for the player and a desk for the DM.

### Added
- **Five places on the phone**, always in sight at the foot: Now, Hero, Pack, Story and
  Party. **Now** changes by itself: your turn, the fight, a talk, or a quiet moment.
- **Cards.** What the DM or another player wants of you comes as one card, on whatever
  screen you are: a save, a trade, a letter, a note, a level, a talk that opens, a word,
  a new thing in your pack. A save comes up at once. The rest waits until your turn is
  over, and a number says how many wait. **Later** puts a card at the back.
- **A word to one person.** Players write to each other or to the DM, and the DM to one
  or to all. Nobody else at the table is told. The DM sees that one player wrote to
  another, and not what, and can turn that off under **At the table**, on the desk. The words are kept in the log
  file on the DM's computer, like everything that is said.
- **The quick button** of a phone: attack, cast, check, save, hit points and a word, from
  any screen.
- **The desk.** The DM has a rail with five places and a Workshop for what is done between
  sessions. On the right of every tab stand what waits for you, the party, the dice and
  the words. A monster or a rule you look up opens there, beside the fight.
- **Keys at the desk:** 1 to 5 for the places, N next turn, D damage, H heal, C conditions,
  E give an effect, S call for a save, and the arrows to choose a fighter. Each stands on
  its button, and none works while you type.
- **A right click on a fighter** has damage, conditions, the stat block and a word to
  their player.

### Changed
- **Only the DM has things made.** A player's Market shows the shops the DM has opened
  and makes none of its own. One who plays alone gets a button to the DM's desk. The
  portrait button left Roleplay, and no screen outside the DM's seat can ask for words,
  pictures or sounds. The server refused players at a table already.
- Play is Now and Hero. The Market is in Pack, Roleplay in Story. Old links still open.
- The Stage has no button any more. Its fight is on Combat, and the Deck is in Campaign.
- Hit points are changed at the top of the phone, and stand there only.

### Fixed
- Play no longer stops when a fight was saved without a number of its own.
- Settings names the Screen among the DM's screens.
- After a sheet that a button fixed to the screen had opened, the keyboard goes back to it.

## [3.13.0] - 2026-12-26

The DM's whole evening on one screen.

### Added
- **Screen**, a new screen for the DM with five tabs: Main, Combat, Out of combat,
  Talk and Campaign. It reads the adventure you brought in, whatever campaign it is:
  the words to read aloud, checks with the party's chances, traps, foes, people, what
  happens if they do this or that, and how far the road is.
- **Set up and Run.** Set up shows what the book leaves open: what failing costs, how
  a trap is made safe, what happens if the party loses. The app offers a line for each,
  or a model on your computer writes one. You keep it, change it or leave it out. Run
  shows only what you kept, and a scene opens on the tab it is played on.
- **How the fight would go**, as a chart, with who hits whom and how often.
- **Monsters, magic items and maps for a scene**, by hand or drafted. No model makes a
  number: each has the numbers and rules of one in the rulebook. A map is a list of
  rooms, and the app draws it.
- **What a key adds.** Anthropic, OpenAI or OpenRouter writes one of those from the few
  words you type. OpenRouter, OpenAI or Retro Diffusion draws it. ElevenLabs makes a
  sound. You see the words and the price first, and the pages of your book are never sent.
- **Retro Diffusion** has a place for its key in Settings, for pixel art.
- **A journey** with miles, pace, water and food. A day on the road is one press.
- **A map of the wiring**, docs/WIRING.html, from each screen to the server and the file
  it is kept in. A test keeps it true.

### Fixed
- Monsters out of older books had no attacks in the fight. Theirs are written in plain
  words, and are read now.
- A monster that a page only speaks of is no longer put in the fight.

### Also since 3.12.0

What a player does reaches the fight. Reload any page that is still open.

### Added
- **A player's hit waits on the DM's screen.** "Ann's Longsword: 19 to hit, 9
  slashing", with a button for each foe that says whether it hits their Armor
  Class. One press and it lands, by kind of damage, and counts for whoever rolled
  it. The darts of Magic Missile and the rays of Scorching Ray come one by one.
  Missed puts one away. What nobody answers is gone after ten minutes.
- **Healing heals whoever it was for.** Cure Wounds and the other healing spells
  that roll ask who, before the slot is spent, and the hit points arrive on that
  hero's sheet. Whoever was at 0 is up again, and their death saves are cleared.
- **Give a healing potion to somebody else**, with Give to… beside Drink.
- **Heal with Lay On Hands**: how many points, and for whom.
- **A called save can carry a condition**, one or two, with its end. A monster's own
  save fills it in where its text says it plainly. Whoever is immune is left out
  and named.

### Changed
- **The licence is now Apache 2.0**, in place of MIT. A NOTICE file ships beside it.
  Copies of 3.12.0 and earlier keep the MIT licence they came with. The rules text,
  typefaces, QR encoder and sounds keep their own licences, as ATTRIBUTION.md says.
- After a save, the DM is told **who failed**, by name, and no longer only how many.
- The Story says who healed a hero, and with what.

### Fixed
- False Life puts its temporary hit points on the caster's sheet.

## [3.12.0] - 2026-12-25

Social scenes: a talk where something hangs on the answer. You start one when you
want one; most talk at a table needs none of it. The 2024 rules. Reload any page
that is still open.

### Added
- **A talk on the Stage.** Pick who it is and what it is about, and open it. The
  person has two clocks, Interest and Patience, and objections: one they say at
  once and others they keep back. What you leave empty is filled in by the kind of
  person they are, one of six.
- **A turn is what a player already does.** They say it, pick one of six ways and
  one of three manners, and roll on the phone. It waits until you press Use it.
- **You have the last word.** Change the total, skip the roll, move a clock, answer
  an objection by hand, take back the last turn, or end it at any step.
- **What the party has done counts.** A secret they learned, a promise they kept, a
  handout or a fight they won can be played in a talk. It never gives the yes by
  itself.
- **One roll decides**, for a small question: a tick, and it ends in a yes or a no.
- **The end.** Six steps from "a no that costs you" to "yes, and more". A card shows
  what stays before you press: how they think of the party, a faction's standing,
  the secrets used, a rumour. Each has a tick to take off.
- **A person remembers.** What they feel and suspect stays with them, and stands in
  the World book under "In a talk".
- **What lies on a hero counts**, as on the sheet: Guidance, Enhance Ability,
  Frightened, Poisoned. Charms on the person are your tick.
- **Players see** who it is, how much patience is left in words, what was said and
  what they found out. The server does not send them the DC, feelings, Suspicion or
  what you wrote and nobody has said. They see Interest only where you tick it, and
  nothing of a talk that is only prepared.
- The simulator page plays talks by the hundred and shows the odds.

### Changed
- The browser's store is version 6. A backup with a talk in it opens only in this
  version or later. Any other backup opens where it did before.

### Fixed
- **A save you apply hurts the heroes first** and is written in the Story after.
  On slow wifi, reloading the DM's screen right after Apply could leave them
  unhurt with the save gone.
- **A die added to a roll counts at once**, Bardic Inspiration and its kind. It
  could be spent for nothing when its line did not reach the Story.
- **"Take it back" is heard while "Show it" is still being saved**, and so is a
  second hero. On slow wifi the press was lost and the handout stayed on the
  phones.
- **"Hidden from players" in the World book counts at once**, also while the
  page is still being shown.
- A Chronicle that stands open gets the DM's line also when it is long on its
  way.
- **"Next turn" pressed twice in the solo fight is two turns**, also while a hero's
  sheet is still being saved.
- **A sheet opened while Build is still saving gets what was saved.** On slow wifi
  a new subclass could be missing from it until the next change.
- The app no longer looks up the computer's own name when it starts, which could
  take a Mac some seconds.
- With no table open, Find shows of a talk's end no more than its title.

### Not yet
- No table of people has played a talk. The odds are worked out and simulated, and
  whether it feels right only a table can say.
- "Say it another way" asks a model on your own computer for other words. It has
  not been tried with a real one.
- The words that come with the app for each kind of person can be looked up by a
  player who opens its files. What you write yourself cannot.
- Composure is left out.
- Reloading the DM's screen in the moment after Apply can still leave a hero
  unhurt: the fight and each sheet are saved one after the other.

## [3.11.0] - 2026-12-25

A forge for items. The DM makes a thing, keeps it out of sight, and hands it over
as what it looks like until they say what it is. Reload any page that is still
open.

### Added
- **Make a thing.** Choose a plain base, one or two properties and a quirk, or
  roll one. The app works out its name, rarity, price and what it does on the
  sheet, and you can change them.
- **The drawer.** What you make waits where only the DM sees it. From there it
  goes to a hero, into the party chest or onto a shop's shelf.
- **Hand it over unidentified.** The player gets a "grey band", and is told that
  nobody has said what it is. It gives no numbers, no charges and no Attune
  button, on any screen, in a trade or in the party chest. Loot can be handed
  over this way too.
- **Say what it is.** One press, and the thing is itself in whoever's pack it is
  by then. The Story joins the two names. No spell does it alone: when somebody
  casts Identify, you press the button. A curse is told with the rest, and you are
  warned first.

### Changed
- **Back takes the turns back one at a time**, up to twenty of them, and nothing
  you did since. It stays put on the first turn of a fight.
- **"You are next" and "Reaction!" stand at the top of Play**, above the hero.
- **The dying can be aimed at**, and asked for a save by name.

- A backup with something in the DM's drawer opens only in this version or later.
  Any other backup opens where it did before.

### Fixed
- **A DM's own thing bought in a shop keeps its words and what it does**, from
  shops opened earlier too.
- **Mithral Armor asks no Strength and does not hinder Stealth**, also in packs
  that already hold one.
- A phone no longer goes on asking for a save its hero already took, after another
  DM window's fight takes over.
- A file that another program is holding is no longer named to a player in a list.
- **Solo Combat is still there after a reload.** A phone drops a tab it does not
  show, and the fight went with it. It is kept on the device for a day.
- **A double tap is one press** on Damage, Heal, Temp and Death save. It could make
  two death saves, or take the number and 5 more.
- **The fight stays quick in a long campaign.** Each hit and turn made the server
  read the whole Story through. It now looks only at the lines it wants.
- **One condition from two sources is two.** When one ends the other stays, and
  the fight says from what.
- **A swing of two kinds of damage is one blow**, resisted kind by kind: one save
  to concentrate, one failed death save.
- **New foes get names nobody has**, and quick foes can be prepared.
- **A used reaction outlives a reload** and comes back when that hero's turn
  begins. The phone shows it when the DM marks it, and one the DM has answered is
  not asked again. Who has left the fight is not asked for a save.

### Not yet
- An unidentified thing cannot be sold in a shop, only handed over or traded.
- The app has no rules for curses. It shows the words you wrote.
- No table of people has played a night on this version yet.

## [3.10.0] - 2026-12-25

A casting is checked before it is paid for, and reaches the DM's fight. This
release also joins 3.7.0's effects, trading and adventures with the market, the
fight and the items of 3.8 and 3.9. Reload any page that is still open.

### Added: casting
- **It asks first.** One sheet asks before a casting ends the spell you
  concentrate on, uses up a costly material, goes on without one, or is the
  second spell slot on your turn. "Not now" changes nothing.
- **Rituals.** A prepared spell with the Ritual tag has a button of its own: no
  slot, ten minutes longer. The DM's fight says so until it is put away.
- **Costly materials.** The app looks for the diamond in your pack and says when
  it is not there. It never refuses. What the spell uses up is taken after your
  yes.
- **How many targets.** Each slot you can choose says how many it reaches.
- **Font of Magic.** A sorcerer turns slots into Sorcery Points and points into
  slots. A slot that was made says so and is gone after a Long Rest.
- **A cast reaches the fight.** A spell that asks for a save waits on the DM's
  screen with its DC and damage. One press asks the foes and heroes for it. Out
  of a fight, the player is told what to say.

### Changed
- **A monster's own rules count in its saves**: Evasion, Magic Resistance,
  absorption, Undead Fortitude, Bloodied Frenzy and Aura of Authority, also when
  the DM calls the save by hand. What the app does not settle is named on the
  foe's line. A hero's Evasion counts as well.
- **Damage of several kinds** is halved and resisted kind by kind, and lands as
  one blow.
- **Ask, then who, then pay.** Casting asks its questions, then who gets the
  spell, and is paid for once. A cast that is called off gives back the slot, the
  material, the turn's one slot and the spell you held.
- **Bless, Bane and the like count** in every save the DM calls or a spell asks
  for, for heroes and foes, and Guidance counts in all three ways to haggle. The
  phone's button names the dice that are added.
- **Things keep what they are in a trade** and in the party chest: charges, and
  what they do. They arrive neither worn nor attuned.
- Other players no longer read the save DC of somebody else's cast.

### Fixed
- **A hero nobody can open is not saved.** One sent by hand, with an item that is
  no item or a rule that is no rule, stopped the DM's app for good. It is
  refused now, and one that was saved before is opened without the broken part.
- **The words on a hero are only words in the PDF.** A joined player could write
  a name that put a picture from the DM's computer into their own PDF, or find
  out whether a file is there. Both were possible in 3.7.0.
- **Apply is one blow.** A second press while a save is being applied does
  nothing, and a hero whose sheet could not be saved stays asked, with the reason.
- Pressing Cast again on a slow phone never pays twice.
- The party chest works when the app keeps its data on this device.
- With no campaign, a wand handed to another hero no longer fills up from that
  hero's nights.
- Your own note on a thing no longer breaks a trade both sides agreed to.
- What the DM typed in the next save's form stays when another save comes back.

### Not yet
- A failed save does not set the condition by itself, and the DM says who stands
  near a Hobgoblin Captain.
- A cast made while no fight runs is not kept for a later one.
- Several small stacks of one material are not added together.
- No table of people has played a night on this version yet.

## [3.9.0] - 2026-12-25

A market that moves, and a fight that keeps the turn. The fight's plan and its
reasons are in `docs/COMBAT.md`; the market's are in `docs/ACTION-PLAN-3.7.md`.

### Added: the market
- **The shelf fills again.** What was sold comes back as the campaign's days
  pass, often in a city and seldom in a hamlet. A thing that is sold out says
  when more comes, or that it may not. Rare magic hardly ever does.
- **What you buy up gets dearer.** Five percent for each one bought in that
  region, fifty at most, and it eases over ten days. The label says so.
- **Good custom counts.** A shop the party spends well in thinks one step
  better of them, at most. The DM can switch it off, and a regard the DM types
  has the last word. What is kept for friends stays the DM's to show.
- **Three ways to haggle.** Persuasion, Intimidation or Deception, against 15 or
  the DM's own number. A way that failed is shut until the next day, a failed
  threat costs a tenth more, and a lie found out ends the day.
- **Price it again.** One tap on the desk brings a shop from before 3.8 to the
  prices the books give now.
- **A standing ripples.** When a faction's standing moves, the Deck asks whether
  its friends should move with it and its enemies against it. Nothing moves
  until the DM says so, and no player is told.
- **A standing in words.** Hostile, Unfriendly, Neutral, Friendly or Revered, with its
  number, wherever one is shown.

### Added: the fight
- **Call for a save.** One DC, many targets. Foes roll at once, each player is
  asked on their phone, and one press gives everybody all of it, half or none.
  The DC stays the DM's unless they choose to say it, and the DM can turn any
  answer over.
- **A save on the phone.** "Dexterity save" with Roll it, or type the total of
  real dice.
- **A monster's actions on its line.** Its attacks with the chance to hit and
  the usual damage against the target you chose. One tap rolls, Multiattack
  rolls together, and you press to apply. A breath or a spell fills in the save.
- **Effects that end.** Give a condition or a named effect an end: the start or
  end of somebody's turn, or a minute. It goes at that moment and the fight
  says so.
- **Bosses.** Legendary actions as pips that come back on its turn. Recharge is
  rolled when its turn begins, for the DM only.
- **The order by hand.** Earlier and Later on each line. Foes added together
  share one roll.
- **A tell.** Write what a foe is about to do, and every phone shows it.
- **Quick foes.** Six ready shapes, from a weak one to a champion, in two taps.
- **Behind the screen.** A d20 that no phone and no Story sees.
- **You are next.** The phone says so a turn early.
- **Reaction!** A button on the phone between turns. It shows on the DM's
  screen until answered.
- **What you have left.** Action, bonus action, movement and reaction, to tap
  as they are spent. They come back when your turn does.
- **Numbers that move.** The amount rises off the hit point bar.

### Changed
- **Next turn does the turn.** It ends what ends, starts the round, and gives
  back reactions and legendary actions. Back takes that step back, and nothing
  you did since.
- **What others laid on somebody counts in the fight's own rolls**: Bless on a
  save from the phone, Bane on a goblin's save and on its attacks.
- **A foe at 0 hit points gets no turn.** A hero at 0 still does: death saves.
- A player is still never sent what the DM keeps: a foe's save, the damage
  waiting on it, legendary actions left, or whether the breath is back.

### Fixed
- **Sixteen magic items that are used up cost half**, as the SRD has it: dusts,
  beads, feather tokens, an Elemental Gem and the like. New shops only.
- Boots and Cloak of Elvenkind and the Cloak of the Bat roll Stealth with
  Advantage. Thirteen more items say on the sheet when theirs is yours to call.
- Two quick presses on Haggle no longer use two tries, and a price that changed
  since the label was drawn is shown before anything is sold.
- The server also refuses a purchase at a price no shop could ask, and haggling
  that does not add up.
- **A phone misses nothing while it draws itself again.** What the DM did in
  that moment was told to nobody, so Play and Party could go on showing the
  fight as it was: a save that never came, or one already settled.
- **A player's screen no longer says what a shop sold or what was won.** At an
  open table the server reads each purchase and each haggle a player sends. One
  in another player's hero's name is refused; so is a purchase of something the
  player is not shown, and haggling further than the DM allows, more than
  fifteen dearer, or at a shop that does not haggle. The DM, and a game with no
  table open, write as before.
- **A haggle in the Story is held at both ends.** One that said a hero pays
  thousands of percent more stood as written. It now stands at fifteen dearer,
  the most a run of lost tries could come to.
- **A new shop's stock keys say nothing.** They began with a thing's place on
  the shelf, so a gap showed how much was under the counter. Shops kept before
  this keep their keys.

## [3.8.0] - 2026-12-25

An item that is worn does what it says. Wands count their charges, potions are
drunk from the pack, and the DM works a shelf before opening it. The market is
put right as well: what stands under those headings was made as 3.7 on its own
branch, beside the 3.7.0 below, and goes out here. The plan it came from is
`docs/ACTION-PLAN-3.7.md`.

### Added
- **Worn items count.** A Cloak of Protection that is equipped and attuned
  raises Armor Class and saves, on the sheet and on the DM's party table.
  Gauntlets of Ogre Power set Strength to 19. Two of the same thing count once.
  Each item in the pack says whether it counts, and if not, why.
  44 of the SRD's magic items do this. The rest say what they do in words.
- **Rules for the DM's own items.** Setup has a Rules button on every item the
  DM made: a bonus to Armor Class or saves, a score set to a number, and the
  rest, from a list in plain words. The rules go with the thing when it is
  bought, found or handed over.
- **Attunement asks who may.** An item meant for a paladin says so and refuses a
  rogue. Ending an attunement is never refused.
- **Charges.** A wand shows how many charges are left, asks how many to spend,
  and gets back what its text says at dawn, when the campaign's day turns. With
  no campaign, a long rest is the dawn. A thing that may crumble on its last
  charge says so first.
- **Drink.** A potion of healing is drunk from the pack: the dice are rolled,
  the hit points go up, and one is gone from the stack.
- **The DM works the shelf first.** Before a shop is opened, change a price or a
  count, take a thing off, add one by name, and choose what is kept for friends.
  The dearest few are still kept back at first, and one tick lets them all go.
- **Give one thing.** Hand one item of a hoard to one hero, and keep the rest. Or
  give any thing in the books by its name, with no hoard at all.

### Changed
- **Heroes made before 3.8 may see their numbers move.** An item that was ticked
  Equipped did nothing until now. If you had typed its bonus in by hand, take
  that out, or it counts twice.
- A bonus to Armor Class from a ring or a cloak counts with no armour on.

### Fixed
- A phone could go back to an older hero, and stay there until the hero changed
  again, when the DM and the player marked the same condition at once.
- A mark from the DM shows on the phone before the side panels are read, so it
  comes sooner on a slow connection.
- A press on a button straight after typing in a box of a shop is no longer lost.
- An item of the DM's own keeps its words when it is bought or handed out.

### Added: the market put right
- **What a thing is.** Every item in a pack, on a counter and on the DM's shelf
  folds open to say what it is and what it does: a weapon's dice and
  properties, armour's class and what it asks of you, the book's own words for
  gear and magic. Offline too.
- **Your own note.** Write what you know of a thing no book has, such as a key
  you found. It stays with the thing.
- **What they carry.** The DM's party panel lists each hero's pack and purse,
  with the same words.
- **The DM's shelf says more.** Each thing for sale shows its kind and rarity,
  the price the book gives it, the price this keeper asks, and what it does.
- **Haggling has limits, and the DM sets them.** For each shop: whether players
  may haggle at all, how many tries each hero has in a day, and the most that
  can come off. The counter says how many tries are left and why it has ended.
  The DM sees what each hero's haggling has come to.
- **A shop regards the party.** A number from -10 to 10 on each shop, set by the
  DM or made to follow a faction's standing. Hostile shops do not serve you,
  unfriendly ones charge a tenth more and will not haggle, friends pay less.
- **Under the counter.** A shop stocked with six things or more keeps its dearest few back and
  shows them to friends. Until then the server does not send them to a player
  at all.

### Changed: the market put right
- **Prices are round and in gold.** A forgery kit was "13 GP, 5 SP, 6 CP" and
  plate armour "150 PP". They are "14 GP" and "1,500 GP". A purse is still said
  coin by coin.
- **Magic costs what the SRD says.** 100, 400, 4,000, 40,000 and 200,000 GP by
  rarity, and half that for a potion or ammunition. A Spell Scroll costs twice
  what it costs to scribe, from 30 GP for a cantrip to 100,000 GP at level 9. It was 100, 500,
  5,000, 50,000 and 500,000 with no half. An arcane dealer's markup is 15%, not
  50%.
- **A small place has a short shelf.** A hamlet sells common magic only, a
  village up to uncommon, a town up to rare. Rarer things turn up less often.
- A shop opened before 3.8 keeps the prices it was written with, shown round.
  Close it and stock it again for the new ones. It haggles under the usual
  limits: three tries a day, 20% off at most.

### Fixed: the market put right
- A hamlet's arcane dealer with too little to sell no longer fills the cart
  from every shelf in the world, a Ring of Three Wishes included.

## [3.7.0] - 2026-12-25

What others do for a hero now counts on that hero's sheet, heroes can trade, and
an adventure opens from its PDF. Reload any page that is still open from 3.6.1.

### Added
- **Effects from the party and the DM.** Cast Bless, or use a feature such as
  Bardic Inspiration, and choose who gets it. It is listed on their sheet and
  counts by itself in AC, saves, attacks and the rest. The DM can give anything
  on the list, or an effect of their own, to heroes and to foes.
- **Effects run out.** In a fight they count down in rounds and end with the
  giver's concentration. Outside one they last until a rest or a new day. A turn
  taken back brings them back. The DM can set another time, and can turn giving
  off for players.
- **A cast that is called off costs nothing**: the slot comes back, and so does
  the spell that was held before it.
- **Trading between heroes.** Items and coins, and both sides have to agree. The
  DM approves each trade, which is how it starts, lets them trade freely, or turns
  it off. The DM has a log of every trade in all three.
- **A party chest** for what the party owns together. Loot can go into it.
- **Open this adventure.** An adventure's PDF becomes pages in the World book,
  monsters, magic items and people. The DM looks each over first, players see
  none of it until it is shown, and "Take it all back" keeps what the DM added.
- **Skills from a species.** Build asks a human for the skill of their choice and
  an elf for Insight, Perception or Survival, and the sheet says where a skill is
  from. A homebrew subclass that gives skills of your choice asks for them too.

### Changed
- Build says when a hero has a class skill too many, and which skill was taken
  twice. Nothing is taken away. If you had ticked your species' skill among the
  class skills, name it in the new question and that tick is free again.
- A bard, ranger or rogue taken as a second class gives the one skill the rules
  say. Such a hero may read "1 more skill".
- A backup holds trades, party chests and what lies on somebody in a fight.

### Fixed
- Haggling in the shop follows conditions that give disadvantage.

### Not yet
- A magic weapon spell counts on every weapon of the hero, and the temporary hit
  points of Heroism are a reminder each turn.

## [3.6.1] - 2026-12-24

Your own homebrew comes in, and the sheet applies rules it only used to show.
Reload any page that is still open from 3.6.0.

### Added
- **Homebrew import for ordinary files.** Drop files or a folder, paste text, or
  start from nothing: web pages, Markdown, text, JSON and PDF. Everything found
  can be put right before it is saved, and a guess is marked as one.
- **PDFs are read by their layout.** Columns, footers, scanned pages and features
  that run over a page come out in order. One that asks for too much time or
  memory is stopped, and the page says so.
- **Nothing is left out silently.** Text of a page that fits no feature is shown,
  to be added or left out.
- **A recap may go to a paid service**, if the DM turns that on in Settings. It is
  off at the start, and each time Prep shows the exact words, the service, the
  model and the price first.
- **What is over after a rest?** Both rests ask which conditions have ended. A long
  rest ends all but Petrified unless you say otherwise.
- **Death saves with advantage or disadvantage**, on the sheet and in solo Combat.

### Changed
- **Conditions change the rolls**: attacks, checks, saves, initiative, speed and
  resistances. The card names the condition. The DM's fight says how attacks
  against somebody go.
- **Rules that give advantage are rolled**, such as Danger Sense, Rage and
  Remarkable Athlete. One with a condition the app cannot see stays a reminder.
- Passive Perception goes up or down by 5 with advantage or disadvantage.

### Fixed
- A fighter with Magic Initiate, or a hero whose species gives spells, has a spell
  list and can cast from it. The feat's spells use the ability picked for them.
- The two skills of a background count without being ticked by hand. Heroes who
  never ticked them go up in those skills.
- Rage ends at 0 hit points, and when its barbarian can take no action.
- Rage and other stances that last minutes end with a rest, and so does a spell
  of an hour or less.
- Survivor counts 18 to 20 on a death save, and bonuses to all saves count there.
- A change refused by the server says so on Windows too, where it could look like a
  lost connection.

### Removed
- **The Chrome side panel.** Heroes that were kept only in it have to be exported
  from it before it is taken out of Chrome. No browser extension is trusted any
  more.

### Not yet
- Species, backgrounds, feats and whole classes of your own are recognised, and
  cannot be used in Build.
- An adventure is read into its parts. Its own screen comes with 3.8.

## [3.6.0] - 2026-12-24

What was begun and never finished is finished, and there is a place for your
keys. Reload any page that is still open from 3.5.1.

### Added
- **Change what Homebrew guessed.** Correct a rule the import got wrong, or add
  one it missed, from a list in plain words. A saved subclass opens again with
  Edit, and every hero who has it follows.
- **Keep this version.** Keep the numbers auto-balance found, and go back to your
  own at any time.
- **A place for keys.** Paste, try, replace and remove your keys in Settings, on
  the computer that runs Toon Anvil, and set a spending cap. No screen shows a
  key again.
- **OpenRouter, and a choice for each job.** One key for many models, for writing
  and pictures. Settings lets you choose which service and model gives a person a
  voice, draws a portrait or makes a sound, with its price.
- **Portraits from a paid service**, only when you choose it, with the price and
  the words that are sent shown first.
- **Weapon words.** Tap a weapon's mastery or property to read what it does, on
  the sheet and in the Market, offline too.
- **Tools.** The sheet lists your tools and who taught you them. Instruments,
  gaming sets and artisan's tools are chosen in Build.
- **Lost concentration.** When somebody who holds a spell is hit, their sheet and
  the DM's screen ask for the save, and either can answer. The spell ends by
  itself at 0 hit points, when they cannot act, or when they take up another. The
  Story tells it.
- A volume slider in Settings, kept on each device.
- Flying, climbing, swimming and burrowing speeds on the sheet. Dragonborn have a
  switch for Draconic Flight from level 5.

### Changed
- **Rain, wind, tavern, cave, fire and sea sound like what they are.** They were
  one noise, a little brighter or duller.
- Ready-made heroes start with nothing left to choose.
- A monk's or soldier's starting kit holds the tool they chose.
- The Claude model used when none is chosen is a current one. The old one was
  retired.

### Fixed
- **A homebrew stance counts at its default from the start.** The sheet showed it
  as on and left its bonus out until it was pressed, so a number on such a hero
  can change.
- A rule that fires on several numbers of the d20 fires on each of them.
- Disadvantage is no longer listed among the advantages.
- Imported subclasses no longer file tools as skills.
- The death save no longer sounds like a natural 1.
- The words for a portrait of somebody from the world book were treated as if
  none of them were yours.
- The spending cap holds when several paid calls are made at once.

## [3.5.1] - 2026-12-24

An installer for Windows, repairs, and less to load. Reload any page that is
still open from 3.5.0.

### Added
- **An installer for Windows.** Unpack the ZIP and double-click
  `1-INSTALL-Toon-Anvil`. It gets Python if there is none, installs the packages
  for PDFs, puts Toon Anvil on the desktop and in the Start menu, and offers to
  bring heroes, books and keys along from an older copy that was installed the
  same way. `2-RUN-Toon-Anvil` starts the app, `3-RUN-with-players-phones` lets
  phones join.
- Homebrew lists your own monsters, items and spells, and can remove them.
- A monster's entry says how many Legendary Actions it may use.

### Changed
- The ZIP holds only what is needed to play. Plans, reports and the design guide
  are in `docs/`; tests and developer tools stay in the repository.
- The app opens faster, updates without downloading its files twice, and draws
  the Deck again only where something changed. The Story filters at once.
- Measuring a homebrew subclass takes less than half the time and works offline.
- The old corpus tool saves to `library/corpus/`. `tools/run_tests.py` runs the
  Python tests several files at a time.
- Repeated and unused code is gone, and so are the old overnight test tools, about
  3,200 lines. They could no longer give a result.

### Fixed
- **A press could change the wrong hero.** After a change of hero, by Find,
  Build, the Lobby or the name menu, the last one's screen could stay up on a
  slow connection, and Damage, Rest or coin went to the new one.
- Hit points were saved wrong when one of the rules files could not be read.
- A homebrew spell picked in Build is on the sheet and can be cast.
- Players see the fight in columns again, with their own line marked.
- The spending cap counts every paid call, and not only the latest 2,000.
- A sandbox keeps its Story and journal when it is downloaded or saved.
- Closing the table from Setup ends the session as the Lobby does. What was
  typed in Setup stays when somebody joins, and so does the sheet on a phone.
- Two changes made at the same moment both reach every screen at once.
- The name of a new map goes to that map.
- Import from the folder beside the app follows the server address in Settings.
- Saved games can no longer be committed to Git by accident, and copies made by
  the tests leave out keys and books.

## [3.5.0] - 2026-12-24

The DM's world is one book now. Pages, links, quests, a calendar, handouts and a
prep sheet all sit together, and the DM decides line by line who reads what.
Reload any phone or tablet that had the app open.

**Make a backup before you update** (Settings, "Save a backup"). 3.0.1 does not
know what 3.5 hides. If you go back to 3.0.1 with the same data, players can be
sent hidden maps, ties, what clocks do, festivals, and lines meant for one hero.
Go back only with a backup made before the update.

### Added
- **Pages** in the World book: lore, places, quests, handouts, events and recaps.
  Each part of a page has its own readers: only the DM, some heroes, or the
  party. Lore from before becomes pages by itself, hidden.
- **Links between things.** Type `@` or `[[` and a name to link a person, a page, a place, a
  faction, a map or a hero. Each entry lists where it is mentioned, and players
  read "..." where a link leads to something hidden.
- **Find** (Ctrl K or /): people, pages, places, maps, pins, monsters, spells,
  items and the story, on every screen. A player finds only what they may read.
- **Reveal.** Show a page, a part, a picture or a quest to everybody or to some
  heroes, from the World book, the Deck or the Stage. Their phones say so, and
  ten seconds of Undo follow. "Ready for tonight" puts it one tap away.
- **Handouts.** A letter or a picture, and "Show it now" opens it on the phones.
- **See it as a player:** what one player has on their phone, as the server sends
  it to them, to read and not to change.
- **Players can suggest a note.** The DM reads it and adds it, or does not.
- **Quests** with steps, who gave it, where, and a reward. The Deck and the
  Stage tick them off, and players see the steps the DM shows.
- **Several maps** for a campaign, one shown or many, and pins that open another
  map.
- **A calendar** with your own months, weekdays, moons and festivals, or a ready
  one. Lines on a day remind the DM when it comes. Day numbers and the weather
  stay as they were.
- **A timeline** of the history, what was played and what is to come.
- **Clocks that do something** when they fill or on a day: a standing, a quest, a
  reminder. The DM reads it before it happens and can take it back.
- **Who knows whom:** ties between people, factions and heroes, as a picture and
  as a list.
- **Prep**, a new DM screen: a sheet of eight short steps that opens beside the
  fight, a recap drafted from what players may know, and the next session, which
  players answer from their phones and can save to their calendar.
- **Notes out and in.** The whole world as Markdown notes with their pictures,
  for Obsidian or any editor, and back. What comes in is hidden from players.

### Fixed
- A press made while the last was being saved was lost: a choice on the DM's
  screens, a second item in the shop, a second weapon.
- After a change of seat on a hero's screen, the Stage took no more news.
- A monster could be lost when it was added while the Stage read the fight.
- A player could tell from refused saves, counts, order numbers and event ids
  that something hidden was there.
- A player could hold up everybody's saving with one oddly built text. A
  player's save is now 1 MB at most.

## [3.0.1] - 2026-12-24

What the first look at other campaign tools turned up in our own. Secrets are
secret, everything the DM files can be read again, and a map no longer travels
with every blow. Reload any phone or tablet that had the app open.

### Added
- **The World book**, a new DM screen. Every person, place, faction and piece of
  lore can be found, read, changed and removed, and each text says whether
  players can see it. Filed lore, region notes and people's notes used to be
  saved where no screen could show them.
- **People can be hidden or shown.** Anybody the DM files or makes up starts
  hidden. People saved by 3.0.0 stay as they were, and the World book says which
  of them players can see.
- **A player chooses who reads a secret or a journal line:** only them, them and
  the DM, or the party. New lines start with them and the DM. "Only me" is
  private, not locked, because the file is on the DM's computer.
- **Map pins hold a note, a line for players, and something to open:** a person,
  a region or a faction. A player who taps a pin sees what has been shown.
- **Each campaign has its own people.** Older ones are asked about once.

### Changed
- **The map picture is sent once.** It used to go to every phone again with
  every blow: six blows with a 3 MB map sent 18.6 MB, and now send under 0.01.
- Text filed from a book is kept whole up to 20,000 letters, not cut at 500, and
  the app says so when it does cut.

### Fixed
- Players could read a person the DM had just filed, and each other's secrets.
- "Add to People" put a person where the DM could not see them.
- Filed Markdown text began with the last two letters of its heading.
- A pin's note could be lost if the Deck redrew as it was being saved.
- Clicking into a text without typing could put its old words back over what the
  DM's other screen had just saved.
- Two DM screens changing the same long text keep both wordings, and say so.
- Half-written text in the World book, the Deck, Roleplay and the journal is no
  longer lost by going back or reloading.
- A player could write a story line as somebody else's hero.
- A player's device could tell how many people the DM had hidden, and that a
  private line had been written.

## [3.0.0] - 2026-12-24

The one that is ready for a table. Heroes follow the 2024 rules from level 1 to
20, every class has its own look, the DM has a chart board, and bad wifi, a
damaged file or a second screen no longer costs anybody their work. The Chrome
side panel is not part of this release.

### Added
- **Cast rolls the spell.** A spell that deals damage or heals is rolled when
  it is cast, at the level of the slot, and names its save and DC.
- **Extra dice on an attack.** Sneak Attack, Divine Smite, Rage, Hunter's Mark,
  Hex and others are boxes beside the attack. A critical hit doubles them.
- **Magic weapons and armour count.** A +1 to +3 weapon, armour or shield asks
  what it is made of, then changes the attack, the damage and the AC.
- **Rests as the rules have them.** Hit Dice are spent on a short rest and all
  return on a long one. Exhaustion and temporary hit points can be entered.
- **Daily copies.** The server keeps a week of copies of heroes, campaigns,
  homebrew and maps, and Settings can put one back.
- **A player can leave the table** from the Lobby, and the hero is free again.
- **The DM can hand a hero over** to another player, and type an initiative.
  A phone's own initiative roll reaches the fight.
- **Every class has its own look.** Colours, a crest, a heading face and a
  pattern for each of the twelve classes, in light and dark, worn by the
  player's whole screen. Settings can turn it off. The DM's five screens wear
  a plain desk instead. `DESIGN.md` is the guide.
- **A kit of charts.** Hit points as a flask, slots as gems, clocks as dials,
  and plain bars and lines for the record. Each has its numbers as a table.
- **The DM's chart board.** On the Deck the DM picks a question, names the
  chart, chooses the nights and heroes, orders the board, and turns each chart
  on for the players. A chart that is off is never sent to them. Standings,
  prices and clocks are changed on the chart itself.
- **Hits the DM enters carry a hero's name**: whoever's turn it is, or whoever
  the DM picks.
- **A spent spell slot can be given back** on Play.
- **Shops stay open.** The DM stocks a shop in World and it stands in every
  player's Market; what one of them buys is gone for the others. Alone, a shop
  can be kept in the Market. Haggling is remembered for each hero.
- **A portrait for somebody the party met**, drawn by Stable Diffusion on the
  DM's own machine, from Roleplay or Improvise. An improvised person can join
  People, without their secret.
- **A sound for the moment** on the Stage: found with a Freesound key, credit
  shown, or made with an ElevenLabs key, price shown.
- **A book can be taken off the shelf** from the Deck, if it was uploaded there.
- **Nine kinds of Story entry are written at last**: the end of a session, what
  a level gave, Heroic Inspiration gained and used, things found, dropped and
  attuned to, and quests from first step to last. A quest is an open thread
  until it is finished.
- **The side panel can use a server on another computer**: Settings takes its
  address, and keeps it only when Toon Anvil answers there.
- **The Python side has tests of its own.** `python -m unittest discover -s
  tests -t .` runs a stdlib suite against a sandboxed data directory: the
  server's pure rules (the idle-stop ceiling, the change feed's gap
  semantics, the id and name guards, the cost clamp), the whole permission
  model in `tools/table.py` (who may write what, every redactor, the event
  log's fail-closed rules), the shelf's book detector, the PDF splitter's
  self-test, and the server over raw HTTP - the requests a hand-crafted
  client makes and the app never would, which is where the fuzz tool found
  every finding it found.
- **The gym runs without a person.** `python tools/gym.py` copies the tree
  to a throwaway directory, serves it, drives the gym page in headless
  Chromium, and exits red on a failed bar, an escaped mutation, or an app
  that does not reload offline. `--logic --no-mutations` is the thirty-second
  gate; `--open` starts the same isolated instance for a look by hand. A
  GitHub Actions workflow runs the Python suite, the setup check and the gym
  on every push.
- **The gym refuses a server that is not disposable.** It closes tables and
  writes records, and opened against the server a DM was using it ended their
  game. The page now applies the rule `tools/fuzz.py` always has: the data
  directory the server reports must look like a throwaway, or nothing runs.
- **The offline shell is graded against the import graph.** A scenario walks
  every import from `app.js` outward and fails on any module the service
  worker's shell does not carry, so the next epic cannot forget one the way
  the LAN epics did (soak PWA-1). The headless runner also loads the app,
  cuts the network, reloads, and checks that every shell file is served from
  cache.
- **The mutation check is a bar.** A mutation that escapes fails the run
  instead of sitting beside a green board. Eight mutations join the
  thirty-seven: deeds from thin air, a roll card that marks both faces, a
  dice feed that forgets its allowlist, a QR that ignores the URL, a change
  feed that delivers echoes or clamps a rewind, a store that stops escaping,
  a formula resolver that forgets its aliases.
- **Six modules no suite imported are in the logic tier**: the change feed's
  client, the state store, homebrew effect shapes, founding, the Deck's
  charts, and the map. The coverage bar rises from 63 to 70 with them.
- **The README's figures are checked.** `tests/test_readme.py` counts the
  suites, journeys, mutations and invariants in the sources and fails when
  the README disagrees; every figure it quoted had drifted by a factor of two
  or more.
- **One file holds everything.** Settings can save heroes, campaigns,
  homebrew, maps and Story to one file, and restore it on another machine. A
  restore adds what is missing and never changes what differs without a yes;
  a yes saves a copy of the present first. Seats, API keys and the bookshelf
  are not in the file, and the screen says so.
- **Easier to install.** Toon Anvil starts on a plain Python 3.9 or newer with
  no packages. Reading PDFs and saving sheets as PDF are extras
  (`requirements.txt`, about 60 MB); the balance reports need
  `requirements-reports.txt`, about 120 MB more. `run.py --check` says what is
  off and how to turn it on. The README's install steps are written for
  someone new to Python, and CI starts the app on Windows, macOS and Linux
  with nothing installed.
- **Heroes take feats.** Build asks for every feat at the right level, checks
  who qualifies, and the sheet follows: Alert adds to initiative, ability
  increases stop at 20, epic boons at 30. A background gives its origin feat
  and its ability increase, for quick-party heroes too. A feat you get twice
  counts once, and says so. A feat already written in an older hero's file now
  counts.
- **A level-up guide.** Raise a level and Build shows what changed and what is
  still to choose, with a button to each choice. Older heroes are asked about
  the choices they are missing.
- **Warlocks can cast.** Pact slots are spent, return on a short rest, and work
  beside another class's slots. Simulated warlocks cast with them too, so
  their balance figures change; measure your reference library again.
- **Every class choice is asked for**, from fighting styles and weapon mastery
  to invocations and metamagic, in Build and on the sheet. A subclass that
  opens at the table can be picked there once.
- **Many more class features change the sheet**: extra attacks, critical range,
  speed, saves, auras and uses per rest. 108 of 232 now carry rules, up
  from 24.
- **Free castings** from feats and lineages are used before a spell slot.
- **One set of hit points.** The DM's fight and the hero now share hit points,
  temporary hit points, conditions, concentration and death saves, both ways
  and at once. A hit from the DM and a hit marked on the phone in the same
  moment both count. In a fight saved by an older version, the hero's own
  numbers win.
- **Open screens hear about it.** Homebrew the DM saves reaches phones without
  a reload, and new NPCs, custom monsters and custom magic items appear where
  they are used. Custom magic items with a price can be sold.
- **A learned secret can be used**, which closes it in the Story.
- **A pretend game night.** `python tools/session.py` seats a DM and three
  phones at one server, drops requests, loses replies, reloads phones and
  lands two people's changes on one hero at once, then checks that the disk,
  the phones and the Story agree. It found the six faults marked *session*
  below.
- **Story has days, a search and an export** (soak IDEA-2). The feed is headed
  by date and session in local time, any words narrow it, older pages are one
  button away, and the whole campaign saves as Markdown, a printable page or
  JSON, night by night.
- **Choices the rules ask for are recorded:** dragon ancestry, fiendish legacy,
  elven and gnomish lineage, giant ancestry and a draconic sorcerer's element.
  Each brings its resistance, spells, speed or uses. Heroes who have a blank
  are asked on their sheet, and may fill it with the forge closed.
- **Switches for what changes on a rest:** a land druid's land, a warlock's
  Fiendish Resilience, and a monk's Superior Defense.
- **Every event says which campaign, night and fight it belongs to** (soak
  NIGHT-2). The server stamps it at an open table. Six quiet hours start a new
  session, so a table left open all month is not one long night.
- **Fights leave a record:** how hard, how many rounds, won, lost or simply
  ended, and how many foes were still up. Difficulty is the DM's alone. Kills
  at a table are recorded, and a hit on a hero is logged as theirs.
- **Story is about one campaign**, with Everything one tap away, and counts
  sessions, fights and damage taken. Events from before this are still
  counted, and marked untracked.

### Changed
- **With no table open, only this computer can change things.** Other devices
  see that they are waiting for the DM. `--solo-lan` brings the old way back.
- **Less is sent.** Answers are compressed, and the Market, Roleplay, Chronicle
  and Tonight ask only for the part of the Story they need.
- **Solo Combat follows the same rules and hit points as Play.**
- **The screen tests run side by side**, in about a minute, and the mutation
  check in about four.

### Fixed
- A damaged file harms only itself, and a full disk is explained.
- A phone that loses a request at the start asks again instead of moving to
  its own empty storage, and shows a way to try again.
- A save that fails says so in plain words and keeps what was typed.
- Closing the table or the forge no longer claims success when it failed.
  A phone still picking its hero hears that the table closed.
- Monster vulnerability doubles damage. +1, +2 and +3 items have their own
  prices. Importing a subclass can no longer weaken a hero.
- "Met someone" keeps what was known. Selling takes one unless you say more.
- Two DM screens no longer undo each other, on the map as well.
- A tap on a map pin opens it. The map used to take the mouse at the press.
- A double tap on a spell, a smite or Rage pays once.
- **Importing could undo a hero.** A file with the same id was written over
  the hero already there, without a word. Build now shows both and asks: keep
  both, replace, or leave mine alone. Files are checked first, and one that is
  damaged or another app's is refused with the reason. A sandbox download,
  which used to import as one blank hero, gives its heroes back. A hero
  imported at a table belongs to the player who imported it.
- **Loot undid wounds** (*session*). Handing out treasure wrote back the whole
  hero as it was when the hoard was rolled, with the hit points of that
  moment. A save now carries only what changed, and the server merges it.
- **A phone could open on somebody else's hero** (*session*), and then every
  tap was refused. A seated player's phone opens on their own.
- **A refused save carried on** (*session*). The hit went into the Story and
  the shop said "Bought" over the reason it had not. The action now stops.
- **A save that landed could be reported as failed** (*session*). When only
  the reply was lost, the phone kept the old number and wrote it back with the
  next tap. It now looks at what the server has.
- **A phone could go back to an older copy** (*session*) when it re-read the
  hero while its own save was on the way.
- **The damage box could change under your finger** (*session*). For a moment
  during a redraw it held its starting 5, or joined the 5 to what was typed.
- **Stopping and restarting with `--lan`** keeps the same port, and a folder
  name a Windows console cannot print no longer stops the launch.
- **Paladin and ranger slots** were a step behind at odd levels, fighters
  stopped at two attacks, and a short rest gave back too much Rage and
  Channel Divinity.
- **Dwarves** get their extra hit point each level, and goliaths walk 35 feet.
- **Quick edits no longer undo each other.** Two quick picks kept only the
  second, and quick taps on Cast got five spells out of two slots.
- **A number typed on a phone survives a redraw.** A tap could take the damage
  box's starting 5 for the number just typed.
- **Saving while a phone is reading the same hero** no longer fails on Windows
  (tested against an imitation of Windows' rule).
- **The DM can use a connector while a table is open.** The calls never said
  who was asking, so the server told the DM to join their own table.
- **A bought bow is shot with Dexterity.** Market and Build forgot what kind of
  weapon it was. Bows already bought are right too.
- **Gems, art and looted magic items can be sold.** The Market offered nothing
  for them.
- **The Deck reads the bookshelf each time it opens**, not once.
- **The side panel reaches a server on any port.** The server did not allow a
  header the app always sends.
- **Two Stage tabs agree.** An idle tab could push an old turn, or a monster's
  old hit points, over the fight. A step built on an older fight is now
  refused, and the DM is asked to do it again.
- **"Send to the fight" arrives.** With a table open, monsters sent from the
  encounter builder or Improvise vanished on the way.
- **A lost answer is not a closed table.** One dropped request on bad wifi sent
  phones and the DM back to the solo app.
- **A natural 20 death save** no longer undoes a heal that landed beside it.
- **Other websites are shut out.** Any page open in the DM's browser could read
  the join code, open a table of its own, and stop the game. Requests from
  another site are now refused; the app and the extension are let in.
- **What the DM hides stays hidden.** A region's notes and the text of whole
  books went to any phone that asked. Both are the DM's while a table is open.
- **One bad number cannot stop the app.** A NaN saved into one hero kept the
  DM's app from starting. The server now refuses it.
- **Closing the table ends its fight**, so the next table does not open on
  round 4 of the last one. An immune hero is not asked for a concentration
  save. A hero has one owner after the DM hands them over.
- **Players no longer receive an NPC's notes**, which can hold the DM's text.
- **"No owner yet" was said of heroes that had one.**
- **One blow counted twice.** The player who rolled it and the DM who pressed
  Hit both wrote it down. Within a fight the Stage's score is the score.
- **"Done" marks from the last fight** no longer show in the same round of the
  next one.
- **Totals count the whole campaign** (soak NIGHT-1). Screens read the last
  so-many events and then looked for what they wanted, so Story's kills and
  damage were those of the last thousand events by about day 38, and the
  Deck's spending chart lost its early days to the dice rolled since. The
  server filters first now, Story reads everything once and then only what is
  new, and a list that shows only the newest says how many there are.
- **History survives the log's 100 MB roll-over.** The older file was set
  aside and nothing read it again, so every total started from zero.
- **A DM who reloaded on a bad connection could wipe the fight.** The Stage
  could not read the shared fight, took that for an empty one, and published
  it over everybody's. Nothing is sent now until the shared fight has been
  read. Leaving the Stage and coming back while a send was failing no longer
  puts the old fight over the newer one either.
- **A fight that does not reach the players says so** (soak IDEA-4). The Stage
  shows it for as long as it is true and keeps trying until it lands.
- **A phone that loses touch keeps the fight on screen**, marked with the time
  it was last heard from, and catches up by itself. One failed request used to
  read as "no fight running". A failed read no longer looks like a missing
  record anywhere: campaigns and maps already on screen stay there.
- **Resistance and immunity count on a player's own sheet** (soak SHEET-2).
  Characters who have any get a damage type beside the amount, on the sheet
  and the ribbon. Everybody else's two taps are unchanged.
- **Two resistances the rules give are no longer only prose:** a dwarf's to
  poison, and a barbarian's to weapons while a new Rage switch on the sheet is
  on. Only homebrew ever supplied any before.
- **Armed advantage shows on every tab of the sheet** (soak SHEET-1).
- **Somebody else's die no longer empties the box you are typing in** (soak
  IDEA-5). Every roll at the table rebuilt the DM's whole Stage, and every
  player's sheet: the monster search, the damage numbers, the folded panels
  and the board's zoom all went back to the start. A roll now renews the dice
  panel alone, and a real redraw keeps fields, cursor, folds and map view, and
  waits while a token is being dragged. World's searches, which a change to
  one particular character used to wipe, are left alone as the README says.
- **A screen you had left could paint over the one you went to.** Every mode
  drew into the same element, so one that was still waiting for its data when
  you moved on drew itself on top when the data came: the header said Setup,
  the page showed the Lobby, and pressing Setup again did nothing. Each render
  now has an element of its own. The quick-party journey had been retrying its
  tap four times to get past this; it taps once now, and holds the race open
  on purpose.
- **Healing clears the death saves** (soak FIGHT-4). Only a long rest did, so
  a hero brought back up started the next fight part-way to dead.
- **The table's opening time carries its timezone** (soak RAIL-1). A phone in
  another zone read it as its own local time and scoped the dice rail to the
  wrong hour.
- **Four modules the app imports were missing from the offline shell**,
  found the first time the import-graph scenario ran: `core/perf.js`, a
  static import of `app.js` since 2.3.0, and the three workshop modules the
  Deck and the homebrew screens import. An install that had never loaded
  them online would not have booted offline.
- **A JSON body that is not an object is refused, not dropped** (soak API-1).
  A list, string or number where an object belonged used to raise inside the
  handler thread on eleven routes and the caller got a closed connection
  with no answer. The body reader now checks the shape once, and every route
  answers 400.
- **A long character name no longer turns the sheet export into a 500**
  (soak API-2). The name is bounded before it becomes a filename or a title.
- **An id with a trailing newline was accepted.** The guard's pattern ended
  in `$`, which matches before a final newline, so `con\n` named a file with
  a newline in it. Both guards use a full match now.

## [2.3.1] - 2026-08-22

A stray-process fix. The server has always been meant to stop when you close
the app; on any machine where a table had once been opened, it never did. This
is older than 2.3.0 - it is just the first release to notice.

### Fixed
- **Closing the app now really does stop everything it started.** The server
  was meant to stop about two minutes after the last browser went away, but
  the rule that protects a live table - "never exit while players are seated" -
  read the seats off disk, and a table stays open there until somebody
  explicitly closes it. So a single session where a player joined left every
  later run unable to stop itself, and the servers piled up. Seated players
  still get a long grace, because a phone with its screen locked stops calling
  home and a break is not the end of a game; it just is not an unlimited one
  any more. There is also a deliberate way out now: `python run.py --stop`
  ends any Toon Anvil still running, and it sweeps the whole launch port range
  rather than one port, because a launch whose port was busy moves to the next
  free one and that is exactly where a forgotten server hides.

## [2.3.0] - 2026-08-22

The release that measured itself first. The app was reported as sluggish; the
first commit here only took the numbers, and they said the screens were already
fast - 16 to 44 ms to switch, 119 ms from a cold start to the Stage. What was
actually slow was one screen waiting three seconds on a question nobody needed
asked, and what was actually wasteful was the amount the app moved over the
wire to do any of it.

### Added
- **The app measures how long its screens take to arrive.** A render ring
  (`app/core/perf.js`) records every screen that reaches the glass: how long
  its module took, when it first had content on it, and when it stopped
  changing. Mounts and repaints are kept apart, the gym drains the ring into
  every run's metrics, and `window.__perf.table()` prints the same numbers in
  devtools. `?perf=1` adds a console line per render and a tap that attributes
  time to the state key that woke each listener. Nothing is gated on the
  numbers - they are the baseline everything in this release was measured
  against, and they are what said the screens were not the problem.

### Changed
- **Files now arrive compressed, and the browser is allowed to keep them.**
  Every response used to say "do not store this", which also made it impossible
  for the browser to ask "has this changed?" - so every start re-downloaded the
  whole app and all of the rules data, every time. Text is now compressed on
  the way out, and each file carries a fingerprint that moves the moment the
  file does, so opening the app a second time asks a few dozen cheap questions
  instead of fetching 2.4 MB. You still never run yesterday's code: the
  browser may keep a copy but may never reuse one without asking first.
  Measured on one cold start into the Stage: 2,462 KB before, 704 KB the first
  time, 127 KB the second. Fonts and sound effects are deliberately left alone,
  because they are already compressed and squeezing them again makes them
  bigger. Over the wifi to a phone at the table this is the difference you
  feel; on the DM's own machine it is worth about 50-100 ms.

### Fixed
- **The offline cache stops re-downloading what cannot change.** Fonts, icons,
  sound effects and the SRD compendium - about 1.7 MB - were served from the
  cache and then fetched all over again in the background, on every single
  load, overwriting the stored bytes with identical ones. The cache is named
  for the release and is emptied whenever that changes, so a stored copy was
  already the current one and there was never anything to find. A cache hit is
  now simply the answer.
- **The Settings screen no longer takes three seconds to finish.** Asking the
  server what is connected probed the two local services - Ollama and a local
  Stable Diffusion - one after the other, and a probe of a service that is not
  running costs the full timeout. Both probes now run at once and the answer is
  remembered for a minute, so the screen settles in about 30 ms instead of
  3,000. "Check again" still really looks. This was not only the Settings
  screen: choosing a model for any writing or picture task asked the same
  question first, and paid the same three seconds.

## [2.2.0] - 2026-08-21

The DM's voice changer, saved per NPC and monster.

### Added
- **A voice changer for the DM.** A hold-to-speak button on the Stage runs
  the microphone through an original pitch/character engine (an AudioWorklet
  written for the app) out of the DM's own speakers - eight presets from
  Ogre to Ghost, a live pitch slider, and a double-tap latch for a
  monologue. Save a voice to a monster or an NPC and it comes back with the
  turn. It runs entirely on the DM's machine, sends nothing anywhere, and a
  device without a microphone (a player's phone) is told so in words.
- The offline shell now precaches the runtime modules it had grown to need,
  so a reload with no network keeps every screen.

## [2.1.0] - 2026-08-21

The gamified table: sound, moments, ceremony, deeds.

### Added
- **Sound, off until you ask.** A vendored pack of seventeen short CC0
  recordings (Kenney.nl) for the moments of play, one audio core that owns
  the context and the unlock, and a speaker in the ribbon, in Settings and
  on the Stage. Off by default, one tap on, remembered per device; a framed
  copy of the app is silent by construction.
- **Roll and vitals juice.** The dice tumble on the roll card, a crit flares
  twice, a hit washes the ribbon red and a heal green, the bar slides,
  bloodied and down are states the ribbon keeps, a death-save pip grows in,
  and zero hit points is a moment in its own layer.
- **Table-wide cues.** The session beginning reaches every seat, your turn
  pings and pulses (and names the tab), a round turning is a beat, the table
  closing has a tone, and somebody else's natural twenty echoes on the rail.
- **The fight's ceremony.** The runner marks the active row with a sweep,
  flashes a combatant crossing into bloodied and alarms one going down,
  warms the chrome while a fight runs, ticks and strikes the Deck's clocks,
  and offers the bed that fits today's sky.
- **Progression and deeds.** Level-up features rise one by one with a
  fanfare, a long rest is a chapter break, and the Chronicle lists deeds
  earned only from the record - dated in words, never teased.
- **Versions.** VERSION at the root, mirrored into the app, the server and
  the service-worker cache name, with run.py --check and the gym refusing
  drift.


## [2.0.0] - 2026-08-21

The table half. Toon Anvil 1.0 measured homebrew; 2.0 also hosts the game.

- **Play together on one network:** a Lobby that leads with the campaign
  (resume one, begin from a book on the shelf, drop a PDF and it files
  itself), a join code with a QR square, seat colours, and a queue every
  phone can see. The server decides who may see and change what.
- **The sheet is the table:** roll cards with the dice faces, a shared dice
  feed, death saves, an act bar with End turn, and a live fight beside the
  character. The hero ribbon follows you.
- **The DM's cockpit:** Stage, Deck, World, Story, Setup - a live encounter
  runner with a party board, clocks, weather, regions, factions, map pins,
  prepared encounters, quick parties forged from the SRD.
- **Books on a shelf:** drop a PDF; it is detected, filed and split into
  monsters, spells, items, feats and prose sections ready to found a campaign.
- **Connectors with a price list:** every optional capability says what it
  adds, what already works free, and roughly what one use costs - before a
  key goes anywhere. Your own writing only ever goes to a local model.
- **A nameplate on every screen**, a phone pass at 390px, and a launcher that
  opens and closes the app as one act.
- **The gym grew from 38 scenarios to 137**, plus an overnight harness that
  measures what each seat can reach as a campaign ages.

## [1.0.0] - 2026-08-08

The workshop: ingest, map, simulate, grade, balance, emit. See the `v1.0.0`
tag and the README's status tables, which are the 1.0 release notes.

[Unreleased]: https://github.com/WildNixon/Toon-Anvil/compare/v3.7.0...HEAD
[3.7.0]: https://github.com/WildNixon/Toon-Anvil/compare/v3.6.1...v3.7.0
[3.6.1]: https://github.com/WildNixon/Toon-Anvil/compare/v3.6.0...v3.6.1
[3.6.0]: https://github.com/WildNixon/Toon-Anvil/compare/v3.5.1...v3.6.0
[3.5.1]: https://github.com/WildNixon/Toon-Anvil/compare/v3.5.0...v3.5.1
[3.5.0]: https://github.com/WildNixon/Toon-Anvil/compare/v3.0.1...v3.5.0
[3.0.1]: https://github.com/WildNixon/Toon-Anvil/compare/v3.0.0...v3.0.1
[3.0.0]: https://github.com/WildNixon/Toon-Anvil/compare/v2.3.1...v3.0.0
[2.3.1]: https://github.com/WildNixon/Toon-Anvil/compare/v2.3.0...v2.3.1
[2.3.0]: https://github.com/WildNixon/Toon-Anvil/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/WildNixon/Toon-Anvil/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/WildNixon/Toon-Anvil/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/WildNixon/Toon-Anvil/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/WildNixon/Toon-Anvil/releases/tag/v1.0.0
