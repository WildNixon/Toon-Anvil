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
- **The world moves.** On the Deck, your own factions act while the heroes are
  busy elsewhere. Say what each one wants, how strong it is and who fights for
  it. Once a week, or every 3 to 30 days, each takes a turn: a d20 plus its
  strength. Having helped them gives advantage, having crossed them
  disadvantage, and enemies come from the ties in the World book.
- **What comes of it is an offer.** Each line has a rumour with whether it is
  true, a hook, and often a fight. **Keep** makes it happen: strengths, plans,
  prices, standings and ties move, and the line goes on the timeline, hidden
  from players. **Take it back** undoes exactly that. What you leave never was,
  and the next turn follows from what you kept. A week can be worked out ahead,
  and then its lines remind you on their day.
- **A hook becomes a quest and a fight is prepared** in one press. The fight is
  of the faction's own kind of creature, inside the 2024 XP budget for your
  party's levels. Players are sent nothing of any of this.
- **Quests and factions.** In the World book, choose on a quest whom doing it
  helps and whom it crosses. Done, it counts for both in the next turn of the
  world; failed, whoever it was for is let down. It counts once, whichever
  screen or clock ended it, and what you choose by hand on the Deck goes first.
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
- **Magic items that work.** An item's words are read into rules: bonuses,
  resistances, extra dice, charges, spells, saves. The DM sees each rule beside
  the sentence it came from, ticks what is right, and adds or changes rules by
  hand. What the app cannot work out stays as words on the item.
- **They count like any other item.** Rules start when the item is equipped, and
  attuned to if it asks for that. Charges are spent and come back at a long rest.
  Extra dice belong to their own weapon. Food and drink is used up and wears off.
- **Several items on one page.** A page of item cards is taken apart into items.
- **Make a magic item.** Choose a form, rarity and theme, or leave it to chance.
- **Tune an item.** One number, all of them, or another rarity. The words and the
  rules change together, with a rough verdict on how strong it is.
- **Give an item to a hero** from the library. A change to it can go to the packs
  that hold it already.
- **Curses stay with the DM** until the DM says the players know. World, Treasure
  lists the official ones the heroes carry unawares, each with "Tell its curse".
- **The official magic items work.** All 307 have been gone through by hand, for
  the 2024 rules: bonuses, charges, spells with their price and saving throw,
  potions that heal or wear off. What a sheet cannot know stays as words. An item
  that was in a pack before offers "Add its rules"; nothing changes by itself.
- **What an item is worth to a hero.** The bench works out exactly what changes in
  a fight for one of your heroes, or a plain fighter or wizard: hits, damage,
  armour class, saves. It says when something was not measured.
- **How strong an item is**, as a rarity give or take one, with what was counted,
  what was not, and three official items like it. `tools/item_scale.mjs` sets and
  tests the weights.
- **What charges mean in play**: how many uses a day, how often it is empty, and
  the danger of breaking it.
- **More to make.** 21 new powers, "Six different ones" to choose from, and for
  weapons, rings and things worn: light, usual or strong for the rarity.
- **Hoards for this party.** A switch on the hoard leaves out what they own, and
  says when nobody can attune to something. Potions and scrolls may come again.
- **Send an item to a friend** as a file, with or without its curse.
- **Build says what a choice does.** The hero's numbers stay at the foot of the
  screen, and each change says what it moved: "Dexterity 15 to 16: AC 14 to 15,
  Initiative +2 to +3 and 5 more". Class, species and background cards, and "What
  the next point does", say it before you choose.
- **Build in steps**: Class, Origin, Scores, Skills, Feats, Equipment, Spells,
  Ready. Each says what is still to choose. A phone shows one at a time, a wide
  screen all of them, and either can be switched.
- **Start from a ready hero.** Eight finished heroes, and all of it can be changed.
- **Species and backgrounds side by side**, with their full words.
- **Scores that help.** Plus and minus with the price of the next point, a
  suggestion for your class, and scores that change places. A roll of 4d6 is
  written in the Story.
- **Spells to browse** by level and to read, and good first spells in one press.
- **How likely a roll is.** Easy, medium and hard beside each skill in Build. On
  Play, "Show the odds" does it for skills, checks, saves and attacks.
- **Take back** the last 20 changes in Build. Hit points, coin and the pack are
  play, and are left alone.
- **Level up, one level at a time**: the class, the hit points, fixed or rolled,
  what the level gives and what it asks. The hero is saved once, at the end.
- **Try the hero** in simulated fights beside a plain hero of their class: damage
  each turn, how often they drop, and which feature did the most.

### Changed
- Magic items cost what the 2024 rules say, on top of the plain weapon or armour,
  which the Market shows beside each choice and charges. Shops that were saved
  keep their prices.
- The dice for coins in a hoard and five of the gems are our own now. The average
  hoard is worth the same within 3%.
- **A second class asks for its 13s**, as the 2024 rules do, and a closed class
  says what is missing. A hero who has two classes already keeps them; Ready says
  what is not by the book.
- Formulas in homebrew are read and no longer run as code. `min`, `max` and
  `floor` can be used in them.
- The same number in "Make a magic item" may give another item than before. Items
  that were saved do not change.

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
- An adventure is read into its parts. Its own screen comes with 3.7.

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
