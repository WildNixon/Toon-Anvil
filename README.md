# Toon Anvil

**Run your whole 5e night from one computer, with every player on their own
phone. And find out if your homebrew is broken before it reaches the table.**

![A player rolls a critical hit on their phone, and the same roll stands on the DM's screen, ready to be put on the dragon](docs/screenshots/1-roll-reaches-the-dm.webp)

- **Everyone plays on their phone.** Players scan a code on your wifi and pick a
  hero. Sheet, dice, spells, pack and shops are all there, in a browser tab. No
  app to install, no account.
- **The DM gets one screen.** The fight, the scene to read aloud, checks, talks,
  maps, factions and clocks. A roll on a phone lands on your screen, and one press
  puts the damage on whoever it hit.
- **Homebrew gets tested, not guessed at.** Drop in a subclass as a PDF, a web page
  or plain text. Toon Anvil plays it through a test campaign from level 1 to 20,
  shows what each feature is worth, and offers a fix if it is too strong.
- **It is yours.** It runs on your own computer and works with no internet. Free
  and open source.

AI writing, portraits and sounds are optional and off until you set them up. What
you write leaves your computer only when you choose a paid service and say yes, and
each press names who gets it and for how much. Recaps and parts of your books need
a switch of their own in Settings before any of it can go.

**On Windows:** [download the ZIP](https://github.com/WildNixon/Toon-Anvil/archive/refs/heads/main.zip),
extract it, and double-click **1-INSTALL-Toon-Anvil**. On macOS and Linux:
`python3 run.py`. Step by step in [Install](#install).

## See it

| | |
|---|---|
| ![Five phones in the same fight, each in the colours of its class](docs/screenshots/2-every-class-its-own-look.webp) | ![A subclass measured 18% too strong, and 4% after the proposed fix](docs/screenshots/3-is-your-homebrew-broken.webp) |
| **Twelve classes, twelve looks.** Every phone has the whole fight on it. | **Is it broken?** Measured, with a fix you can keep or refuse. |
| ![A phone saying that a fight begins, and the same phone on its turn](docs/screenshots/4-a-fight-begins.webp) | ![The campaign: a map with its factions, clocks, and what happens if nobody stops it](docs/screenshots/5-the-world-keeps-moving.webp) |
| **A fight begins.** The DM starts it, and it opens on every phone. | **A world that moves.** Factions, clocks, weather and a calendar. |

The screens are the app's own, with a made-up party and campaign. More, without the
frames, in [docs/screenshots](docs/screenshots).

---

## What the workshop does

**Ingest.** Drop homebrew into `inbox/` — PDF, Markdown, HTML, JSON, or plain
text. PDFs are split automatically into subclasses, spells, items and feats, one
folder per document. The parser classifies blocks by what they *say*, not by
where they sit in the file, so it survives homebrew that doesn't follow a
template. Subclasses, monsters, magic items and spells are all extracted;
monsters and items you parse are saved alongside the SRD and badged **custom**
everywhere they appear, so you always know what came from the book. Species, backgrounds,
feats and whole classes are read too and can be used in Build. Goods, a book's own
rules and class options can only be read. "Add all to the library" keeps a whole book in one press, after a copy of what you have. Open the book and "How this book stands" says what of it was saved whole and what of it works. A feature the app has
no rule for gets a button made from its words, or a reminder, on the sheet and in a talk.

**Map.** Prose becomes mechanics. "you deal an extra 1d6 Fire damage" becomes a
damage rider the engine can execute. Everything it *can't* map is listed rather
than quietly dropped, and every result carries a coverage number so you know how
much of the subclass was actually tested.

**Simulate.** Full campaigns, levels 1–20, with encounters, rests, resource
spending and a shared decision policy so two subclasses are compared on their
mechanics rather than on how well they're piloted. Seeded — the same input gives
the same numbers, every time.

**Grade.** Each feature is measured by *ablation*: the same character, the same
seeds, that one feature removed. The difference is what the feature is worth,
with a bootstrap confidence interval. A feature whose interval crosses zero is
reported as having no detectable effect, which is usually the more interesting
result.

**Balance.** A verdict against a pre-registered band, from the damage a hero does,
the harm the hero takes and the harm it keeps off its friends in one written test
campaign, and a proposed change if it's outside. What no simulated fight weighs, such
as a push, is named and not counted, and the screen says how good the measure is. Every change is shown as a diff with the measurement that
justified it, and the output page has an original/balanced toggle. The machine's
opinion is visible and rejectable.

**Emit.** A standalone HTML page, a printable character sheet (HTML and PDF),
raw JSON, and a play guide — every line tagged with where it came from:
`measured`, `from the text`, `implication`, or `compared`.

---

## Status: v3.34.0 (see [CHANGELOG.md](https://github.com/WildNixon/Toon-Anvil/blob/main/CHANGELOG.md))

The newest version lets the DM open a hero's pack from the Screen and the Stage, to give,
take and change things. The ones before it have a box of dangers and moves for the DM
(falls, traps, poisons, what a place offers), marks for cover, surprise and more on each
line of the fight, a stage for fights with no board, where the app walks everybody to
whoever they attack and distance counts, and a tab for the time out of combat. They make
buttons out of the features of your own books, in a fight and in a talk, add a whole book
to the library in one press, check
the spelling of a campaign book and link its parts, have 47 more places for a sound of
your own, keep track of sickness, poison, curses and other things that cling to a hero,
build a hero one step at a time, and take a character out of a PDF sheet.

It has been tried with simulated game nights. No table of people has played a night
with it yet, and it has not been tried on real phones. **Make a backup before you
update.**

What is not finished, in one list, with the order and how far each thing is:
[docs/PROPOSAL-UNFINISHED.md](https://github.com/WildNixon/Toon-Anvil/blob/main/docs/PROPOSAL-UNFINISHED.md).

**What works today**

| Area | What it does |
|---|---|
| **Characters from a PDF** | In the Lobby. A player sends their filled-in sheet, answers what could not be read, and the DM gets them fitted to the rules, adds notes, and approves or sends back. The player saves the approved sheet as a new PDF. Needs the packages of `requirements.txt` on the DM's computer. |
| **Homebrew** | Ingests PDF / HTML / Markdown / JSON / text, by file, folder or paste, with everything correctable before it is saved. What the app cannot read in a power, a model can propose as rules, if you ask it to; none counts until you keep it. Balance verdict, auto-balance (one, or all of a book at once), what a subclass is worth in a talk, play guide, and all four outputs (page, sheet HTML, sheet PDF, JSON). |
| **Emulator** | Campaigns 1→20, seeded and reproducible. Per-feature ablation with bootstrap confidence intervals. "Plays most like" on measured behaviour, once you have measured the reference corpus again (see the limits below). |
| **Build** | One step at a time or all on one page. Roster, identity, class / level / multiclass, four ability methods, proficiencies, and the skills a species gives. Species, backgrounds, feats and whole classes of your own, and spells you make. |
| **The encounter room** | Opens by itself on each phone when the DM rolls initiative, in the place of Now: the turn order, everybody in one scene, your three commands with what each will do, your odds against the foe you aim at as far as the DM shows them, what you can spend, potions, checks and saves, your reaction, and what the DM asks. It says how the fight went and leads back. |
| **Now and Hero** | AC, HP, proficiency, initiative, passive Perception, all 15 conditions and what they do to the rolls, damage / heal, short and long rest, resource pools, attacks, features, inventory, attunement and Heroic Inspiration. A thing the DM has not said the truth of is only its look. Spells and features given to others count on their sheets and run out by themselves. Trades between heroes, and a party chest. A card for the talk that is on. |
| **Combat** | Encounters, initiative order, adding your character, SRD monsters, or custom combatants. |
| **Market** | The shops the DM has opened, at SRD prices with per-shop variance. Only the DM makes a shop. Every thing says what it is and does. Goods that were sold come in again as the days pass, more often in a city than in a hamlet, and what the party buys up gets dearer for a while. A hero haggles by Persuasion, Intimidation or Deception, as far as the DM allows. A shop that likes the party charges less and shows what it keeps under the counter, and good custom can raise its regard by one step. |
| **Roleplay** | Structured beats — promises, secrets, quests, choices, people met — recorded through an in-app form. |
| **Chronicle** | Event log with export to Markdown, printable HTML and raw JSON, open-thread tracking, and Deeds - achievements in five difficulties, earned only from what the record says happened while the DM ran the game, and sent by the DM. |
| **DM** | The fight, the party, the bestiary, an encounter builder with an XP budget, treasure, shops, a drawer of made things, spells, improv generators and a rules reference. All offline. Calls for a check from every phone at once, with a DC you keep or tell. Also: an adventure's PDF opened as pages, monsters, items and people; effects for anybody in a fight; and a say in every trade, with a log; and a talk with somebody, turn by turn. |
| **Sandbox** | Throwaway in-memory session with an export path back out. |
| **Settings** | Storage mode, keys, who does each job, local ambience, the sound-effects switch (off until you tap it) and the volume, both remembered per device. |

**Honest limits — what genuinely remains**

These are the edges, not bugs. Nothing here is hidden at runtime; the app
reports each one where it matters.

1. **Some class features are still only words.** About 110 of the 232 change the
   sheet or a pool; most of the rest are tactics or story, but about twenty
   (Relentless Rage, Disciple of Life, Deflect Attacks) have a number you
   still work out yourself. Metamagic does not spend Sorcery Points for you.
2. **The reaction model is bounded.** Reactions to misses, to an ally being
   hit, to spells, and to rolls stay inert, and the play guide names the
   reason per instance. Unparsed riders on a trigger ("before your first
   turn") are not honoured, so such a reaction over-fires in the simulator.
3. **"Plays most like" says nothing until you measure again.** The numbers that
   come with the app are from an older way of measuring, and the app does not use
   them. Press **Rebuild corpus vectors** on `/sim/sim.html`; that needs the
   optional reference corpus. By the older measure 17% of it was tied: payload parsing is
   regex-lossy: two subclasses whose features parse to the same payload
   measure identically, and "plays most like" says they can't be separated
   instead of inventing a resemblance.
4. **Extraction has a floor.** Pages whose two columns interleaved mid-line
   still refuse. How much is found differs a lot from book to book. A section heading
   is refused outright rather than parsed confidently from the first record
   inside it, and every refusal is kept in `unclassified.json`, never
   discarded. A bestiary row that reads "3 monsters" on the Deck is telling
   you the extraction struggled.
5. **A part of a book can end up in the wrong list, or in none.** The app marks the ones that
   read like something else, and is right about most it speaks of, but it stays silent on many:
   it says something only when it is sure, and it moves nothing by itself.
6. **PDF grouping is still a guess where the document gives no signal.**
   Inferred groups carry that provenance, the library's combine tool is the
   correction — a guess you can correct beats a guess you can't — and
   saving the source page as HTML still beats a PDF.
7. **The battle board is tokens on a picture, not a VTT.** No grid, no fog,
   no measurement, and no line of sight: the DM drags circles onto the
   campaign map and the players watch them move. That is the couch sweet
   spot, and going further is not planned.
8. **Concentration is asked for, not adjudicated.** The fight names the DC
   the moment damage lands, on the holder's sheet and on the DM's screen. Either
   of them rolls it or says how it went, and a failed save can be taken back.
   The app ends a spell by itself only where the rules leave no choice: at
   0 hit points, when the holder cannot act, or when they take up another.
9. **Most rules of the table cannot be switched yet.** The page Mechanics lists
   215. Nine can be changed today; 180 say "Not built yet".
10. **Magic items out of the rulebook mostly do nothing by themselves.** You read
   them and do what they say. Things made in the drawer do work.
11. **An attack with a save inside it asks for no save,** and a save repeated each
    turn is the DM's to call.
12. **A class of your own has no slot table and no Pact Magic.**

**Not planned:** anything that reads D&D Beyond, and any bulk crawl of a
homebrew site.

## The look, and finding your way

**A player's app looks like their class.** Each of the twelve classes has its
own colours, crest and pattern, and a heading face that suits it, in light and
dark.
The DM's desk is plain and quiet instead: slate, one typeface, more on the
screen. Settings → Appearance switches light and dark, which otherwise follow
your device, and can turn the class look off. Every font is SIL OFL and
bundled as woff2, no CDN. [docs/DESIGN.md](https://github.com/WildNixon/Toon-Anvil/blob/main/docs/DESIGN.md) is the guide the screens are built to.

**Two apps, one world.** The seat picks the whole app, and the **seat
plaque** in the top bar says which at all times. Solo,
clicking the plaque flips the app; at a table it is a lock, because the
table decides. The Hero app has five places at the foot of a phone: **Now**, **Hero**,
**Pack**, **Story** and **Party**. On a phone each is one screen that does not scroll away, with the rest behind doors, and a command is made ready before it is rolled. Build stands behind the hero's name when the
forge is open or a level-up waits. While the DM's fight is on, **Now** becomes **Fight**. Alone, **Combat** has the
place of Party. The **hero ribbon** follows you everywhere: name, HP bar with quick damage/heal, AC,
conditions, character switcher, its damage the same engine rule as the
sheet's. The DM app is the DM's screens and nothing else.

**Seats.** First run asks whether this device belongs to a player or the
Dungeon Master, and remembers. A player's menu is about playing — no DM
screen, no homebrew analyser. Switch any time behind the hero's name, or in
Settings ("Take the DM's seat"). At a table, your seat there wins no matter what the device remembers.
This tidies the menu, nothing more: the server decides what you may actually
change, exactly as before.

## Install

You need one computer. Phones and tablets only need a browser. The rules and
fonts come with the app, so after this it works with no internet.

[**Download Toon Anvil (ZIP)**](https://github.com/WildNixon/Toon-Anvil/archive/refs/heads/main.zip)

### Windows

1. Right-click the ZIP you downloaded and choose **Extract All**. You get a
   folder named `Toon-Anvil-main`. Put it where it can stay: the app and your
   heroes live in it.
2. Open it and double-click **1-INSTALL-Toon-Anvil**. It fetches Python if you
   have none, installs what the app can use, and puts **Toon Anvil** on your
   desktop and in the Start menu.
3. Double-click **Toon Anvil** on your desktop.

Windows may say it does not know the publisher, because these files are not
signed. Choose **More info**, then **Run anyway**, or **Run**.

| Double-click | What it does |
|---|---|
| `1-INSTALL-Toon-Anvil` | Installs. Once, and again after you move the folder. |
| `2-RUN-Toon-Anvil` | Starts the app. The same as **Toon Anvil** on the desktop. |
| `3-RUN-with-players-phones` | Starts it so that phones can join. The same as **Toon Anvil with players**. |

A window with a list of checks stays open while you play; closing it stops the
app. To remove it all, delete the folder and the shortcuts.

### macOS and Linux

1. Get Python 3.9 or newer. On macOS get the installer from
   [python.org/downloads](https://www.python.org/downloads/), open it and keep
   pressing Continue. On Linux you almost certainly have it.
2. Double-click the ZIP to unpack it. You get a folder named `Toon-Anvil-main`.
3. Open a terminal in that folder. On macOS open the Terminal app, type `cd`
   and a space, drag the folder onto the window and press Enter. On Linux
   right-click inside the folder and choose **Open in Terminal**.
4. Type `python3 run.py` and press Enter.

You should see a list of checks, most of them marked `OK`, and then your
browser opens on the Lobby. The first time it asks who holds this device: choose
**Dungeon Master** if you run the game. A `NOTE` is fine: it names something extra that is
off. Leave the terminal window open while you play. Next time, only steps 3
and 4 are needed.

### Then

**Let phones join.** Close the app's window, then start **Toon Anvil with
players**; on macOS and Linux type `python3 run.py --lan`. If the computer asks whether Python may use the network, say yes, for **Private**
networks. Host a game in the Lobby, and each player scans the square code on
your screen. More in [Playing together](#playing-together-on-one-network).

**Reading PDFs is extra.** Dropping in a PDF, or saving a sheet as one, needs a
few more packages (about 60 MB). The Windows installer gets them. Elsewhere
start the app with `--check` on the end; it prints the lines to type.

**Your heroes live in the `data` folder.** After a newer version, the Windows
installer offers to copy them, with your books, from the older one. Elsewhere,
copy that folder into the new one.

**If something goes wrong**

| What you see | What to do |
|---|---|
| "This file is still inside the ZIP" | Windows showed you into the ZIP without unpacking it. Right-click it and choose **Extract All**, then use the new folder. |
| The installer cannot get Python | It opens the page to get it from. Tick **Add python.exe to PATH**, press **Install Now**, then start the installer again. |
| `python3` is "not found" | Python is not installed, or the window was open before you installed it. Do step 1, then open a new window. |
| `can't open file ... run.py` | The window is in the wrong folder. Look for the folder that has `run.py` in it, and on Windows check that you unpacked the ZIP rather than opening it. |
| No browser opens | Go to `http://127.0.0.1:7801`, or the address the window shows. |
| "Toon Anvil is ALREADY running" | It is, in another window, and that one is opened for you. To stop it, start with `--stop` on the end. |
| A phone cannot connect | Start with `--lan`, put the phone on the same wifi (not a guest one), and allow Python through the [firewall](#playing-together-on-one-network). |

Using git instead? `git clone https://github.com/WildNixon/Toon-Anvil.git`,
then step 3.

---

## Running a session

The **DM app** has five places in the menu: **Main**, **Combat**, **Out of
combat**, **Talk** and **Campaign**. What is done between sessions is in the
**Workshop**. That is ten screens, all of them working with no network. **Find** (Ctrl K or /) searches all of it from any
screen, and **See it as a player** shows what one player has on their phone.

| Screen | What it shows |
|---|---|
| **Screen** | A whole campaign on one screen, in five tabs. The row over them knows the step you are at, from bringing the book in to putting the campaign away, and its button does the next thing. While a session runs, a second row is the clock of the world. **Main** has the numbers: how the party stands, how the fight would go, who hits whom, what a check's chances are, and the rules at a glance. **Combat** has the turn order, the fight and the foes of the scene, with one small menu for each fighter. **Out of combat** has the words to read aloud, checks, traps, the road, treasure, a map and a sound. **Talk** has the talk and the people of the scene. **Campaign** has three heights: the world, a region, a place. All of it is read out of the adventure you brought in. **Set up** shows what the book leaves open, with something to fill it, from the app or from the **helper**, whose card stands on every tab. **Run** shows only what you kept. The switch stands beside "Dungeon Master" on every page. |
| **Living maps** | Every scene has a drawn map with everything in it, and the campaign has a map of its world. Press Play on Out of combat and it goes to the phones and to a second screen or television: the party comes in, the words to read aloud appear, the recorded sounds of the scene play, and people, foes and traps do their part when you press for them. The players are sent only what you show. Drawn by the app itself, offline. |
| **Deck** | The campaign as a control panel. It stands on the Screen now, under Campaign, The world. The in-game **day** and its **weather** (computed from the campaign's seed — deterministic, so every screen derives the same sky and any day is recomputable), **clocks** (pressure that fills a segment at a time — tie one to the calendar and every day advances it; public ones show on the players' strip, secret ones are stripped by the server), the **interactive map** (drop the setting's image; pan, zoom, pin locations, factions, quests and the party; reveal pins one by one), **factions** with standings set on the chart and named from Hostile to Revered, public toggles and SECRET agendas plus a standing-over-days chart; when one moves, the Deck asks whether those tied to it move too, and only the DM is asked, **the world moves** (each faction takes a turn a week, and you keep or leave what came of it), and the **economy**: a price per region, set on its chart, that the players' Market actually charges — change it and their open screens re-price, live. The **chart board** holds the charts of the campaign: the DM chooses what each one asks, and which the players can see. Also ingests a setting document: split by headings, file each section as a region, faction, NPC or lore with one click. |
| **World** | The prep: bestiary, encounter builder, treasure hoards, shops for the party, the **drawer** of things you made, spells, improv generators, rules reference — behind sub-tabs, each with its own search. Nothing here redraws off the live feed, so a half-typed search survives a player's die roll. |
| **Prep** | The next session: a sheet of eight short steps that opens beside the fight, a recap drafted from what players may know, and the date, with who is coming. |
| **World book** | Everybody and everything written down: people, factions, places, lore, quests, handouts and events, linked to each other. Each text says who can read it, and **Reveal** shows it to everybody or to chosen heroes. New things start hidden. Also here: who knows whom, and the whole world out as Markdown notes and back in. |
| **Story** | The whole party's event log as it happens — every roll, purchase and promise with the character's name on it — plus the open threads: promises unkept, secrets unused, NPCs met once. Headed by day and session, searchable, one campaign at a time, and exported whole as Markdown, a printable page or JSON. Read-only: the story is what the table did. |
| **Mechanics** | The rules the table plays by, in twelve families: what is on, what was changed, and what the app cannot do yet, which is most of the list. Open one and it says which numbers would move on which hero before anything is pressed. A change can wait for the fight to end, and the newest can be taken back. Whole sets, and rules in a file. Players read what they were shown as **House rules at this table**, from the sheet and from Settings. |
| **Lobby** | Where a session starts, for both seats: the DM sets the campaign (resume one, begin from a book, drop a PDF, or start blank), opens the table — the code shows big, with a join link and QR, and only to the DM's seat — and everyone waits in one queue that shows who has arrived, what they picked, and what the room is playing. |
| **Setup** | Before the campaign: forge a **quick party** of ready SRD heroes for the join gate, the forge toggle, and the homebrew workshop — homebrew is added and accepted by the DM here, before the start, and stays a DM-only tool after. Hosting itself lives in the Lobby; Setup keeps a status strip and Close for disaster recovery. |
| **Stage** | The older cockpit. It has no button in the menu any more, and its old address still opens. All it holds is on Screen now: the fight on **Combat** (one initiative list, party and monsters together, resistances applied by the engine, **ally/foe sides**, concentration that asks for the save), the talk on **Talk**, and beside every tab the **battle board** (tokens on the campaign map, dragged by the DM and watched by the players), party vitals, the **dice rail**, the **prepared-encounter drawer**, one-tap ambience, and a **voice changer** - hold to speak through a pitch shifter, saved per monster and NPC, all on the DM's own machine. Under **At the table** are the DM's levers: the forge, per-character and party-wide level-up grants, assigning characters. |

**The drawer is where you make a thing and keep it.** Choose what it is made
on, one or two things it does and a quirk, or roll one. Its name, its rarity
and its price come from those. It waits where no player can see it until you
give it to a hero, put it in the party chest or put it on the shelf of a shop.
Give it **veiled**, and the hero has what it looks like, in your words: a plain
sword still swings, and the rest is not sent to any player's screen. Whoever
holds it when you press **Say what it is** then has the thing itself in its
place. You may say what it looks to be worth: a shop pays half of that for it,
after asking the player once, and the drawer then says where it was sold.
Treasure out of a hoard, or out of a book by its name, can be given veiled
too.

**Every generated result says where it came from.** Monsters, coin bands, gems
and magic items are SRD and marked `SRD`. Names, traits, rumours, art objects
and terrain weightings were written for this tool and are marked `authored` —
they are not official content, and a DM reading one aloud deserves to know
which they are quoting.

One honest limitation: the bestiary carries no environment data, so terrain is
an authored weighting over creature *type*, plus a hand-written exclusion list
(no crocodiles in the arctic). It lives in `app/data/dm-tables.json` as data
rather than code, so you can disagree with it and edit it.

## Optional connectors

Toon Anvil works completely offline and nothing below is required. If you want
them, **Settings** has them under Writing, Pictures and Sound: paste a key, try
it, and choose which service and model does each job.

| | |
|---|---|
| **Writing** | Ollama (local, no key), OpenRouter, Anthropic, or any OpenAI-compatible endpoint. Used for improvisation — NPC dialogue, room description, a monster, magic item or map for a scene — always as a draft you edit, never as a rules answer. |
| **Pictures** | A local Stable Diffusion endpoint, OpenRouter, OpenAI, or Retro Diffusion for pixel art. A paid picture is made only when the DM has chosen that service for the job, with its price and the words it sends shown first. |
| **Sound** | Ambient beds synthesised in the browser (no key, no network, nothing to licence), Freesound search with attribution carried through, and ElevenLabs sound-effect generation. |
| **All at once** | Campaign, then "Art, voices and sounds": one button for everything the campaign lacks. Claude (or the model you choose) writes what to draw, say and hear; then the faces, places, monsters and maps are drawn, the read-aloud boxes and lines recorded, and the sounds made. You see one sum first, it stops near that sum, and the words of your book leave only with the switch for that. |

**The keys are yours.** No key ships with this project. Paste yours in Settings
on the computer that runs Toon Anvil; no other device is offered the box. It is
kept as plain text in `secrets.json` in the project folder, which git excludes,
so whoever can open your files can read it. An environment variable works too
and wins over the file. **The browser never gets a key back:** no screen shows it
again, the page asks the local server, and the server makes the call. That removes two
standard failure modes at once — a key sitting in `localStorage` where any
injected script can read it, and provider CORS refusing a browser-origin
request.

**Five sizes of model.** Settings, Helpers, has five rungs: Here, Quick, Steady,
Deep and Deepest. Each written job names its rung. On Automatic the first service
on it that has a key does the work: Anthropic first, then OpenAI. The model on
this computer comes last, and does it when there is no key. You can put another
model behind a rung, or choose one for a single job. If you want a job to stay
with Ollama although you have a key, choose Ollama for it there.

The cheapest thing to add is a local model: install Ollama, pull a model, and
the writing assistant works with no key and no cost.

**Sound.** The short sounds of play - a die landing, a crit, a clock striking,
the session beginning - are seventeen CC0 recordings bundled with the app
(see `ATTRIBUTION.md`), off until you tap the speaker in the ribbon or in
Settings, and remembered on that device only. Nothing plays from a frame,
nothing plays before you ask, and every moment also shows on screen for the
devices that stay quiet. There are 25 more places for a sound and ten more
background beds; most stay silent until the DM adds a recording.

The DM can put their own in place of them: Settings, Ambience, "Your own sounds".
Those files stay in `data/sounds` on the DM's computer and reach the phones from there.

### What a key buys, before you commit one

Settings lists every capability a connector unlocks, what it would cost per
use, and — the part that matters — **what already works for free instead**.
Prices are quoted with the date they were read, because they move and this
table does not; the estimate is always "roughly", and the ledger below
corrects it with real numbers.

Three rules the server enforces rather than promises:

- **Only the DM spends.** With a table open, `/api/llm`, `/api/image` and
  `/api/sfx` require a DM token; a player's phone gets a 403. With no table
  open the machine running the server may spend, so solo play needs nothing.
  Each paid call names the service, the model and the price that was shown, and
  the server refuses it when any of them is no longer the DM's choice.
- **Your own words stay here until you say otherwise.** Jobs that carry pages of a
  book, what was said in a talk, homebrew, lore or the record of an evening are
  marked `contentClass: 'user'` in the catalogue and go to a model on this computer.
  With none running they *refuse with a reason*, and never quietly go to a service.
  Settings has two switches, both off at the start: one for your books and homebrew, one for the
  recaps and the record of the evenings. An Ollama on another computer counts as a
  service. One gap is known: an Ollama model on this computer that itself runs in the
  cloud, or a system-wide proxy, would still carry the words away.
- **The helper writes like your book.** With each work goes how the book is written, in
  the app's own words. Three short passages of it go too, but only with the switch for
  books on. Every offer says so before you press.
- **Completion length is clamped.** An unclamped integer from a request body
  is how one call becomes a hundred dollars.

Every call is recorded to `data/spend.jsonl` (gitignored — it is your usage
and it belongs to you) with the token counts the provider actually reported.
Rows the provider did not report are marked `measured: false` and fall back to
the estimate, and the summary tells you what share of the total is guesswork,
because "you have spent $2" is a sentence with a lot of shrugging in it if
most of it was inferred. OpenRouter reports the true cost and that is what is
recorded. Set a cap in Settings (or `TOON_ANVIL_BUDGET_CENTS`) and the server
refuses a paid call that may not fit under it, or whose price nobody gives. A
call that costs more than its price said can still go over.

Two smaller limits are there from the start: one dollar for an evening (the
last twelve hours, whether or not the table was open), and 25 cents for one press,
above which the app asks you a second time. Both can be changed in Settings.

These jobs are built: a voice for an NPC, a name, a rumour or a shop sign, what a foe does next,
three ways on, what changed in a session, a smoother recap, a reaction said
another way, a draft for what a scene or a whole chapter leaves open, a look
through the book for holes, a first try at what became of everybody when a campaign
is over, a check of every evening against the book with a last word, a fight fitted to the party, a rule in plain words, a
question of your own, an idea for a monster, an item or a map, a portrait, a
picture of a monster or an item, a drawn map, and a sound. Four are marked as not
built yet: deeper tables, lore told back in two lines, effects read out of
homebrew, and a spell in plain words.

## Playing together on one network

Profiles, a join code, permissions the **server** enforces, and screens that
update while you are looking at them.

```bash
python run.py --lan
```

Without `--lan` (or `--solo-lan`, below) no other machine can reach Toon Anvil.
It binds every interface, opens *your* browser on
`127.0.0.1` (the server treats loopback as the DM's trusted seat — and once a
table is open, the DM token counts as that seat too, so the join code follows
you if you carry a laptop to the couch), and prints
two addresses: the one you open and the one players type.

**Windows will ask once.** The first `--lan` run raises the Defender
firewall prompt — allow Python on **Private** networks, or phones will time
out silently. Clicked Cancel? Windows remembers: open *Windows Security →
Firewall & network protection → Allow an app through firewall*, find Python,
and tick Private. No prompt at all usually means it is already allowed.

Host from the **Lobby** — it leads with the campaign (resume one, begin from
a book on your shelf, drop a fresh PDF, or start blank; skipping is a pickup
game, not an error), then opens the table. Beside the big code (`ANVIL-K7WU`)
the queue shows the **join link and a QR code** — the server reports the
address it actually bound, so even if the port drifted, what is on that
screen is the truth. A phone scans the square, the join gate opens with the
code already filled in, and typing a name is all that is left. No camera?
Read the code aloud; the gate takes it typed too. Phones need no install and
no account: the app is a browser tab — just keep the tab open. Everyone
waits in the same queue, which names what the room is playing, and the DM
starts the session when the room is ready.

**Quick party, one tap.** The Setup lens can forge up to eight complete
level-1 heroes from the SRD — abilities, skills, kit and spells all set —
that wait unclaimed at the join gate, each captioned with what it is
(*Halfling rogue*, *Dwarf cleric*). A player claims one and is playing
thirty seconds after scanning the code. Nobody builds unless they want to.

A player who joins keeps a token in their browser; a reload does not ask
again. Ending the table revokes every token at once.

**It plays like a game, not a form.** Rolls land as cards — die faces shown,
both of them under advantage with the used one marked, crits in gold — with a
three-state Advantage/Disadvantage arm that spends itself after one roll, and
saving throws get taps of their own. A shared **dice rail** on the players'
Party screen and beside the DM's Screen shows everyone's rolls as they land, tinted by each
player's **seat colour** (picked at the join gate, riding every list their
name appears in). Your claimed character's turn puts a banner on your screen
and buzzes your phone, if it is one that lets a web page buzz (an iPhone does not). At 0 HP the sheet becomes death-save pips; a level-up
gets its moment; and the DM has six one-tap ambience beds that
play on the DM's speakers only.

**And it runs like a strategy game for the DM.** On the Screen the fight has
**Combat**, with **ally/foe sides** and concentration that
actually asks for the save when damage lands, and beside every tab stand the **battle board** (drag the fight's tokens onto the campaign map;
the players watch it move on their own map tab), the **prepared-encounter
drawer** (save tonight's roster, deploy it with freshly rolled hit points
when the party opens the wrong door), party vitals, the dice rail and
ambience. **Clocks** on the Deck give the world a countdown — tie one to the
calendar and every day fills a segment; the ones you mark public appear on
the players' strip, and the secret ones never leave the server.

**The factions play too.** Under "The world moves" on Campaign, each of your
factions wants something, has a strength from 0 to 5, and a plan with steps.
Once a week it makes a d20 check, and you get a line, a rumour, a hook and a
fight that fits your party. Nothing happens until you press **Keep**; then the
numbers move and the line is on the timeline, hidden from players. What the
party did counts: helping a faction gives it advantage, crossing it
disadvantage. A quest says it for you when you choose whom it helps and whom it
crosses, and so does a talk that moved a standing. A strong win takes a region.
Where the party is, what you kept stands beside the Screen: tell its rumour to
every phone, or lay on the heroes what it does to them. The shops there charge
the new price at once. When a plan is done, its secret agenda comes true. It
works with no network, and the rules are at the top of `app/core/moves.js`.

**The world it is set in**, on Story under the Timeline, makes a *realm pack*:
facts about the published setting, or your own, that the campaign is set in.
Places and who borders whom, factions, people, gods and dated events come from
a book on your shelf, from Wikidata and Wikipedia (the Forgotten Realms,
Greyhawk and Dragonlance have enough there to be worth it), or from what you
write or paste. The app itself ships with no facts of any setting. Each fact says
where it is from, and a source is used only after **Use it**. The history below
takes its borders from the pack where your map says nothing. The helper is told
the world, its year, its mood, what is not in it, and a few facts about the
names that stand in what you ask. Lines out of your books leave this computer
only with your switch for books. One press brings a place or a faction into the
campaign, or a dated event onto the timeline, hidden from players. A pack is
yours alone: no player is sent it, or told which one you use.

**A history for this world**, on Story under the Timeline, works the regions of
your campaign and who holds them, year by year: harvests, sickness, towns and
wars, in your own names. It is free, asks no service and changes nothing in the
campaign. Open a line to hear a battle told, to see the town, or to say
"It never happened"; state a war of your own, and the years after follow. What
you keep stands on its region's page and becomes a quest or a rumour there.
"What the history goes by" shows how large each region is, whether it
lies on the coast and who its neighbours are, and where that comes from: a map
maker's file, your pins, or a guess. It also shows how your factions stand today,
read from their ties. Put right what is wrong. Two that are at war today get a
beginning, a cause and battles, and the war is still on in the last year. **How
things stand** says that year in six lines at most. It takes up to 40
regions, and with fewer than four the history is thin. **Made-up realms** works
eight invented ones instead. The great events come first, and what comes often
is one row that opens. **Keep** puts a line on the timeline, hidden from
players. One that says "Only for you", or that is about a faction or a region
they have not heard of, asks before it is shown to them. What you asked for stays on
the campaign, so the same list is there tomorrow, on the same dates. The seed is
drawn by chance: whoever has it can work the same history, so keep it to
yourself. The phones go on while it works. Also `python tools/world_history.py`.

| | DM | Player |
|---|---|---|
| Their own character (play state) | edit | edit |
| Their own character (identity & level) | edit | **forge / grant only** |
| Another player's character | edit | read |
| Homebrew, custom content, campaign | edit | read |
| The encounter, the forge, the grants | edit | read |

**Character building is a DM act.** A fresh table opens with the **forge**
open — session zero, everyone builds freely. When the campaign starts the DM
closes it: sheets seal, and a player's name, species, abilities, classes,
skills and feats are refused by the **server** — not hidden by the menu,
refused on the wire. Levelling goes through **grants**: the DM grants a
character (or the whole party) a level under **At the table**, a card tells the
player, and Build stands behind the hero's name until they take it. Play
state — hit points, inventory, prepared spells, conditions — never needs
anybody's permission. That is playing, not building. Coin that comes in is given
by the DM; a player can write down coin that was spent or lost.

**The fight is shared.** When a table is open, the DM's encounter runner
publishes to the server after every change. On each phone the encounter room opens
by itself, and the **Party** screen has the initiative order, the round, whose
turn it is, their own line marked, and the whole party's vitals beside it. It is the same renderer the DM uses, in read-only mode — two renderers
for one initiative order is how the two views end up disagreeing about whose
turn it is. Until the DM rolls initiative the players see only the heroes who
are lined up: the server sends them no foe and no helper, and nothing that tells
of one.

**The fight keeps the turn** (since 3.9). Next turn ends what
ends and gives back what comes back. The DM calls for a save from many at once:
foes roll, each phone is asked and answers with a tap or with the total of real
dice, and one press applies it. A monster's attacks are on its own line with
the odds; legendary actions and recharge are kept for the DM. A phone says
"you are next" a turn early, has a Reaction! button, and keeps what is left of
the turn. A phone still never writes the fight: it says its piece as a line in
the Story for its own hero, and the server refuses anything else. See
[docs/COMBAT.md](https://github.com/WildNixon/Toon-Anvil/blob/main/docs/COMBAT.md).

**A talk with somebody** (since 3.12). The DM picks who and what it is
about, and opens it. The person has two clocks, how interested they are and how
much patience is left, things they object to, and things that move them or put
them off. A phone shows what they have said and how patient they are, and sends
one move: a way to go on, a manner, and one throw of the dice that stays as it
fell. The DM's panel says what it comes to, with the DC taken apart, and the DM
uses it, changes it or puts it aside. Nothing moves by itself, and the last
step can be taken back. At the end the DM ticks what stays: the person's
regard, a faction's standing, a rumour. The DC, how the person feels and what the
DM wrote that nobody has said yet never leave the server. For a field left empty
the app has lines of its own, one set for each of six kinds of person. Those come
with the app, so a player can look them up; what must stay a secret, write
yourself. Each person's own side of it is in the World book, under "In a talk".

**The world reaches the players — minus the secrets.** The day and the
weather are always shared (in-world facts, computed client-side from the
same seed the DM uses). The map shows players **only revealed pins**, and a
faction only if the DM marked it public; agendas, hidden pins and pin notes
are stripped by the **server**, never merely undrawn. So is what a change of
standing suggests for the factions tied to it. The Market wears the current
region's price dial and says so above the counter. A shop tells a player how it
regards the party, and not how that is counted or whom the shop follows.

**Enemy hit points are hidden by default**, with a toggle for the DM. Players
see a band — unhurt, hurt, bloodied, down — which is roughly what you can tell
by looking. That hiding happens on the **server**: the number is not sent, not
merely not drawn. Hiding it in the UI would leave it in the payload for anyone
who opens the network tab. Player characters keep their numbers, because
everyone at a real table can see their own sheet.

**A seat earns the player view; no seat earns less, never more.** A device on
your wifi that has not joined is treated as the least-privileged reader:
monster hit points, agendas, lore, prepared encounters and secret clocks are
all withheld from it exactly as they are from a player. (Only the DM's own
token opens them.) With **no table open**, the computer running Toon Anvil is
solo play and hides nothing. Every other device waits: it gets no secrets,
no heroes, and cannot write or delete until the DM opens a table. Playing
alone from a second device as well? Start with `python run.py --solo-lan`,
only on a network you trust.

A player's menu is about playing: Now (Fight, while one is on), Hero, Pack, Story, Party — no DM screen,
no homebrew analyser, no solo Combat tracker (the DM's runner IS the fight), and
Build only when the forge or a grant opens it. The DM has five places too: Main,
Combat, Out of combat, Talk and Campaign, all on one screen, and a **Workshop** for
what is done between sessions. The DM sees ten screens: Screen, Stage, Deck, Prep, World, World book, Story, Mechanics, Setup and Lobby.
The Stage has no button any more; its fight is on Combat, and its old address still
opens. That is navigation,
not security: what stops a player changing the fight is the server refusing
the write.

**Everyone's screen keeps up.** When the DM applies damage, the player looking
at that sheet sees the number change — no reload, no refresh button. The server
keeps a revision counter and clients watch it over a held-open stream, with
polling underneath as the fallback that always works. What travels is only
*what* changed, never the record: each client re-reads from the server, so
there is one source of truth and no chance of two screens disagreeing.

Your own edits never bounce back at you — every write is tagged with the tab
that made it, so typing in Build cannot re-render Build under your cursor.

**Solo play is untouched.** With no table open nothing asks who you are — the
permission checks only run once a table exists — and with no shared server the
live watcher never starts, because nothing else can change your data.

**What a join code is and is not.** It stops somebody on the same wifi
wandering into your game by accident. It is **not authentication**: nothing is
encrypted, and anyone determined who is already on your network can get past
it. Use this on a network you trust — your home, not cafe or hotel wifi. It is not
for the internet: what comes through a tunnel or a proxy is refused. The
app says the same thing where you turn it on rather than burying it here.

Who may see and change what is held by the server, because a player's browser can
ask for anything and a hidden button proves nothing. A few limits stand on the
screen only: coin gained, and how many skills, feats and points Build lets you pick.

## Try things without saving them

Press **Try a sandbox** in the menu behind the hero's name, or **Open a sandbox
session** in Settings. The whole app runs against an in-memory
store: characters, homebrew, NPCs and the event log live for exactly as long as
the tab does, and your real library is untouched.

Useful for taking a subclass apart, rolling a dozen characters to compare, or
handing the app to somebody at the table without any of it reaching your saved
work.

A bar along the bottom says plainly that nothing is being saved and counts what
you've made. If you decide you want to keep something:

- **Save to my library** copies it straight into your real saved data. It asks
  first and tells you exactly what's about to land. Nothing already there is
  ever replaced, except what this sandbox saved before. Anything else whose id
  happens to clash is saved as a separate copy, so a sandbox can add to your
  library but never damage it.
- **Download** writes the same thing to a JSON file instead, which is how you
  move work to another machine. *Restore from a file* in Settings reads it back.

A sandbox opens in the player's seat. Press the plaque at the top for the DM's
desk. The seat lives in memory only, so trying the DM screen today does not change what your
real session shows tomorrow.

So a sandbox is somewhere you can change your mind, not only somewhere you lose
things. Leaving with unsaved work asks first, and so does closing the tab.

You can also go straight there with `?storage=memory`.

## Where files go

```
toon-anvil/
  inbox/          <- YOU PUT FILES HERE. Nothing else writes to it.
  library/
    shelf/        <- your source PDFs, organised by what each book IS
    extracted/    <- what came out of your PDFs, one folder per document
    corpus/       <- optional Open5e reference set
  examples/       <- one subclass to try, shipped with the repo
```

**Just drop the file in `inbox/`** and reload the app. That's the whole flow.

A PDF is split on drop — the app notices a file it hasn't seen (by content
hash), extracts it, and files the results under
`library/extracted/<document name>/`. It won't re-split a file it has already
done, until an update brings a better reader: then the library says "Read by an
older reader. Read it again." If you want to run it by hand:

```bash
python tools/split_pdf.py --all                  # everything in inbox/
python tools/split_pdf.py inbox/your-book.pdf    # one book
```

This and the other commands below need a clone. The ZIP leaves out most of `tools/`
and all of `docs/` and `tests/`.

Nothing is deleted, moved or edited in `inbox/`. Your originals stay yours.

### The shelf

Drop a **whole book** — on the workshop's drop zone, or on the Deck's ingest
panel — and a detector reads it (filename first, then a few sampled pages)
and files it under `library/shelf/<category>/`: **settings**, **adventures**,
**options** (UA and subclass archives), **bestiaries** — or **unsorted**,
because an honest "couldn't tell" beats a confident wrong guess. Every
verdict comes with its evidence, and every listing offers a one-click refile.
Dropping the same book twice is a no-op: the shelf is keyed by content hash.

Making a book of your own? [docs/PDF-HANDOFF.md](docs/PDF-HANDOFF.md) says how to lay it out so that
all of it is read, with two sample books to copy.

What each category is *for*: settings and adventures are Deck material — "On
the shelf" in the Deck's ingest panel turns them into review rows (regions,
factions, NPCs, quests, lore) without re-uploading. An adventure is looked over
as a whole, with the factions, regions and quests found in it, and what you
tick is where "The world moves" begins; options and bestiaries surface in
the workshop under "From your PDFs". At a table, filing and refiling need the
DM's token — same rule as the forge. Solo needs no login, same as everything
else.

To organise a folder of loose PDFs from the command line, stop the app first. It
looks one folder deep, and `--apply` moves the files:

```bash
python tools/shelf.py --dry  "D:\path\to\folder"   # verdicts only, no writes
python tools/shelf.py --apply "D:\path\to\folder"  # move + extract
```

The shelf holds whole commercial books, so `library/shelf/` is gitignored —
the same safety control as `library/extracted/`.

### What formats work, and how well

| Format | Fidelity | Notes |
|---|---|---|
| JSON (our schema) | high | round-trips exactly |
| Markdown / Homebrewery | high | `### Feature Name` + level phrasing |
| HTML | high | headings and panels are both understood |
| PDF | medium | layout-aware, two-column aware; check the coverage number |
| Plain text | low | works, but expect to fix mappings by hand |

Both level phrasings are handled — `Level 3:` (2024) and `At 3rd level` (2014).

---

**Daily copies.** When a hero, campaign or other record changes, the version
from before is kept in `data/copies/`, one a day for about 14 days. Settings can
put one back. They sit on the same disk, so they do not replace a backup, and
the Story is not in them.

## Try it in 30 seconds

```bash
python run.py
```

Choose **Dungeon Master**, open **Workshop** and then **Setup**, drop in `examples/kindled-blade-fighter.html`, press
**Analyse**. It's deliberately a little overtuned, so you'll see the balance
verdict actually object to something, propose a change, and show you the
measurement behind it.

---

## What it won't do

**No D&D Beyond.** Nothing here reads, scrapes, or reproduces D&D Beyond
content, and it never will.

**No bulk-crawling homebrew sites.** dandwiki's `robots.txt` disallows automated
agents. If you want a page from there, export it yourself and drop it in
`inbox/` — that path is supported and works.

**It is not a rules referee.** It's a measuring instrument. It will tell you a
feature is worth +4.5 damage per action with a confidence interval; it will not
tell you whether your table will enjoy it. Where a number is uncertain, it says
so instead of rounding the doubt away.

**It won't hide low coverage.** If it only mapped 30% of your subclass, the
verdict says 30%, and you should treat the balance number accordingly.

---

## Licences

**Code: Apache 2.0.** See [LICENSE](LICENSE). Use it, change it, share it or sell
it. If you pass it on, keep the licence and the [NOTICE](NOTICE) with it, and say
which files you changed. Versions up to 3.12.0 came out under the MIT licence, and
those copies keep it.

**Rules content: SRD 5.2.1**, used under
[CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/). Attribution is in
[ATTRIBUTION.md](ATTRIBUTION.md). Toon Anvil is not
affiliated with or endorsed by Wizards of the Coast.

**Fonts:** Alegreya, Alegreya Sans, IBM Plex Mono, Cinzel, Almendra, Grenze
Gotisch, IM Fell English SC, Metamorphous, Modern Antiqua, New Rocker and Pirata
One, all under the SIL Open Font License 1.1. [ATTRIBUTION.md](ATTRIBUTION.md)
says who made each one.

**The rest:** the QR encoder is MIT, the sounds are CC0, and the pictures were made
with Retro Diffusion and are not under Apache 2.0. ATTRIBUTION.md says more.

**Your homebrew stays yours.** It's never uploaded anywhere, and `data/` — your
characters, your event log, your subclasses — is gitignored so it can't
accidentally end up in a commit.

**Anything you emit from someone else's content carries that content's licence,
not this one.** The output page embeds source text. If you analysed a PDF you
don't have the rights to redistribute, the page it produces isn't yours to
publish either.

---

## Rebuilding the data

This part and the next need a clone of the repository; the ZIP has only what is
needed to play.

The committed compendium is built from the SRD by scripts that stay in the repo:

```bash
python tools/fetch_srd.py      # download SRD 5.2.1
python tools/srd_convert.py    # parse it into app/data/compendium
python tools/spell_extract.py  # what each spell does, read from its new text
python tools/fetch_fonts.py    # fonts, OFL
python tools/fetch_sfx.py DIR  # sounds, from Kenney's packs unzipped in DIR
python tools/make_icons.py     # the app's icons
python tools/fetch_open5e.py   # optional reference corpus, into library/corpus/
```

Run `spell_extract.py` each time after `srd_convert.py`, or new spells keep the
old mechanics. `fetch_sfx.py` needs ffmpeg, and `make_icons.py` needs
`requirements-reports.txt`.

You should never need these. They exist so that when the SRD updates, the path
forward is documented rather than archaeological.

---

## Development

No build step, no npm. Vanilla ES modules and a Python stdlib server.

```bash
python run.py --check       # health check only
python run.py --stop        # stop anything of ours still running
python run.py --no-browser  # serve without opening a window
python tools/grade.py       # grade a sweep
python tools/charts.py      # render the report
```

The last two need `requirements-reports.txt` (another 120 MB or so). The gym
needs Playwright, and says so.

Four things run before a commit, and the same four run in CI on every push
(`.github/workflows/checks.yml`). The times are of a computer with four cores:

```bash
python tools/run_tests.py    # the Python side, about 20 minutes
python run.py --check        # the setup and the version mirrors, a second
python tools/gym.py          # the app, headless, about 10 minutes
python tools/session.py      # a DM and three phones on bad wifi, about 2 minutes
```

While you work, `python tools/gym.py --logic --no-mutations` is the short form of
the gym (20 seconds), and `python tools/run_tests.py table find` runs only those two
files. `python -m unittest discover -s tests -t .` runs the same tests one file
after another, which takes much longer. CI runs it in two halves on two computers
(`--part 1/2` and `--part 2/2`).

CI also runs the first two on Windows, macOS and Linux with no packages
installed, and starts the app there (`python tools/smoke.py`). On 3.15.2 the
checks on GitHub fail: some tests want packages those machines do not have, and there
is more. Step 1 of docs/PROPOSAL-UNFINISHED.md has each of them.

The unit tests cover what the browser cannot reach as a function call: the
server's pure rules (the idle-stop ceiling, the change feed's gap semantics,
the id and name guards, the cost clamp), the whole permission model in
`tools/table.py`, the shelf's book detector, the PDF splitter's self-test,
and the server over raw HTTP, sending what a hand-crafted client sends and
the app never would. They run against a sandboxed data directory; nothing
they write can reach `data/`.

Closing the app stops its server too: the launcher and the server are one
process, and it exits about two minutes after the last browser goes away. A
table with players seated gets a longer grace, so a DM closing their own tab
never ends everybody else's game — but not an unlimited one, or a table left
open on disk would keep the server alive for good. `python run.py --stop` is
the deliberate version, and it sweeps the whole launch port range rather than
one port, because a launch whose preferred port was busy moves to the next
free one and that is where forgotten servers hide.

### Versions

Toon Anvil uses semantic versions from 2.0.0 on. `VERSION` at the repo root
is the truth; `app/version.js`, the service-worker cache name in `app/sw.js`,
and the top released entry of `CHANGELOG.md` mirror it, and both
`python run.py --check` and the gym's `release` suite fail when any of them
disagree. Work lands in small commits under **Unreleased**. When an epic ends,
bump the minor (2.1.0, 2.2.0), date the entry, move the mirrors in one commit,
and tag it `vX.Y.Z` (the last tag made is `v3.0.0`). A patch bump is for a fix shipped between epics; the
major is for a new app on the old one, which is what 2.0 was. Commits before
`v2.0.0` carry no version and stay as they are.

Two harnesses run in the browser once the server is up:

| Page | Asks |
|---|---|
| `/sim/sim.html` | **Is this subclass balanced?** Campaigns, ablation, auto-tune. |
| `/sim/gym.html` | **Does the app work?** Graded integration tests across 47 suites. |

### The application gym

`python tools/gym.py` runs it without a person: it copies the tree to a
throwaway directory, serves that copy on a free port, drives the gym page in
headless Chromium, and exits red on any failed bar, any mutation that
escaped, or an app that does not reload offline. `--logic --no-mutations` is
the twenty-second version; `--open` starts the same isolated instance and
opens the gym in your browser for a look by hand.

It has to be an isolated instance. The gym closes tables and writes records,
so the page **refuses to run** against any server whose data directory does
not look disposable (the same rule `tools/fuzz.py` has always applied), and
says how to start one that does. `?force=1` overrides it, for somebody who
has read that and means it.

Press **Run the gym**. It exercises the real modules against a memory-backed
store with a seeded RNG, then grades the result against bars written down
*before* the run, across derivation, storage, the play loop, dice, combat,
encounters, spells, the chronicle, the homebrew pipeline, cross-engine
agreement, the table's permissions, the change feed, the offline shell, and
integration journeys that span several features at once. The gym reports its
own scenario and assertion counts on every run rather than having them
written here, where they went stale; the figures this page does quote are
checked against the sources by `tests/test_readme.py`.

Two rules keep it honest:

- **A scenario that asserts nothing is a failure, not a pass.** That is the
  oldest way a test suite reports green while testing nothing.
- **The coverage bar rises when the suite grows.** A fixed bar goes green
  forever while the ratio of tested to shipped quietly falls.

**Include UI tier** drives the real app the way a person does — 79 journeys
that click, type, and then check what the *screen* says. It builds a
character, levels it, damages it, rests it off, toggles conditions, generates
a shop and buys something, is given a thing and told later what it is, runs an
encounter through initiative, plays out a talk from the DM's side and from a phone, records a
roleplay beat and finds it in the chronicle, exports for a DM, searches the
bestiary, ingests the shipped example end to end, seats a second client and
keeps the two in step, and plays on a phone-width screen.

It runs against `/?storage=memory` — an ephemeral boot where both the character
store and the event log live in memory and vanish on reload, so driving the app
can't create junk characters or append to a real chronicle. That flag is
available to you as well if you ever want a throwaway session; a banner makes
it obvious that nothing is being saved.

Timing is handled by waiting for a *condition*, never by sleeping a guessed
number of milliseconds — fixed sleeps are how a suite becomes flaky, a flaky
suite gets ignored, and an ignored suite is worse than none.

**Publish result** appends to a local history so the pass rate can be graphed
across runs.

**Mutation check** answers the question a green suite cannot answer about
itself: *would it notice if something broke?* It injects 57 mutations, each a
known defect — resistance that stops halving, hit points allowed to go
negative, resource pools that never refuse, roll tables that pick an index
instead of rolling the die, encounters that ignore the monster cap, a change
feed that re-renders a tab on its own writes, a dice feed that forgets its
allowlist, a drawer that gives one thing twice — and confirms the board goes red for each. It is a bar, not a
note beside the board: a mutation that survives fails the run, because it
names a defect class the gym cannot see, and the response is to write the
missing assertion, not to enjoy the green.

The campaign emulator has its own gate: 15 invariants (hit points within
bounds, slots within the pool, one concentration at a time, no NaN in a
derived sheet) checked after every simulated action, with a tolerance of
zero.

The roll-table mutation is not hypothetical: it is a bug this project actually
shipped once, where a d20 table with 8 entries gave its last row 12% of the
time instead of 65%.
