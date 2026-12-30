# What is not finished: the one list

Written 2026-12-27 against 3.15.0 as a proposal. On 2026-12-29 you asked for it to be added to
the work, and each row was held against the code again: 3.15.2 (`d928533`) with the new balance
measure on top (`48768fb`, not released yet). This is the one list of open work. Other plans say
how a thing is to be built; whether it is built stands here.

**Numbers.** Every row has a number of its own, PU-01 and on. It never changes and is never used
again. The older name of a row, where it had one, stands beside it.

**Sizes.** **S** is a day or less for one hand, **M** is several files, **L** is more than one
step. They are estimates.

**States.**

| State | It means |
|---|---|
| **done** | It is in the code, and the row says where. "Not released" means that no version has it yet |
| **being built** | Somebody has it now. The branch is named. Those branches are on the computer of that work and not on GitHub |
| **open** | Nobody has begun |
| **waits for you** | Only you can do it or say it |
| **elsewhere** | Another session has it, or you do it on another computer |

## The answer first

1. **3.15.2 is not on `main`, and its checks on GitHub fail**, all five jobs (step 1). That is
   being mended.
2. **The holes are taken in hand next** (step 2). They matter most to somebody who opens the app to
   more than their own wifi.
3. **The magic items and Build in steps are to be joined** (step 3). A first try shows 32 files
   that clash.
4. **No real table has played any of this** (step 4). One evening will say more than another ten
   features.
5. After that: small fixes in the fight, then the rest of the rules page.

## What to do, in order

### Step 1. Get 3.15 out · S to M

Read out of the logs of GitHub for `d928533`: `full`, `fast`, and the three of `bare` (Windows,
macOS, Linux without packages) all fail.

| No. | Was | What | Size | State |
|---|---|---|---|---|
| PU-01 | step 1 | Tests that need a package skip, or are split, where it is missing: `test_pdf_spells`, `test_pdf_blocks`, `test_own_class_holds`, `test_rules_joined`, part of `test_big_books` | S | **done** in 3.16.0, to be seen on GitHub |
| PU-02 | step 1 | Python 3.9: `test_big_books` uses `enterContext`, which came with 3.11. Found since: a line that times out has another name in 3.9, in `serve.py` and `tools/connectors.py` | S | **done** in 3.16.0, to be seen on GitHub |
| PU-03 | step 1 | `test_spell_secrets` starts Node with a switch the newer Node no longer has. It fails on macOS and in `fast` | S | **done** in 3.16.0, to be seen on GitHub |
| PU-04 | step 1 | Windows: `test_tablerules`, `test_spell_craft` and `test_screen` pass too long a command line, or read text in the wrong encoding | S | **done** in 3.16.0, to be seen on GitHub |
| PU-05 | step 1 | A test that trips over itself: `test_market`, "closing a shop still asks once", reads a file the app has just rightly deleted. It did not trip in the logs of 3.15.2 | S | **done** in 3.16.0, to be seen on GitHub |
| PU-06 | new | Two tests of the browser wait in vain for something on the DM's screen in `fast`: `test_asks` for a cast, `test_tried` for a hit. Slow computer or fault: not known | S | **done** in 3.16.0, to be seen on GitHub |
| PU-07 | new | The pretend game night fails in `full`: with half of what the phones ask for lost, one phone showed 64 hit points where 65 was right. Slow computer or fault: not known | S to M | **done** in 3.16.0, to be seen on GitHub |
| PU-08 | step 1 | `docs/PLAYTEST.md` said 3.14, which failed on every system | S | **done** in 3.15.1 |
| PU-09 | step 1 | Join to `main`, and tag the release. The last tag is `v3.0.0` | S | **waits for you** |

No test is to be switched off for this: a test that cannot run without a package says that it was
skipped, and the full job still runs it.

### Step 2. Close the holes · M

| No. | Was | What | Size | State |
|---|---|---|---|---|
| PU-10 | ASK-01 | "On this computer" must be certain: a cloud model behind Ollama, or a system-wide proxy, can carry your words away today | S | **elsewhere** (your own computer) |
| PU-11 | B7 | Behind a tunnel or a proxy the app can take a stranger for you. Only the page for keys looks for one today. **A game through a tunnel is to be refused**, in plain words | S | **done** in the next release |
| PU-12 | B5 | The name of the adventure can be seen before joining | S | **done** in the next release |
| PU-13 | B4 | One hero with impossible numbers makes a whole backup unreadable, and you hear of it only when you need it | M | **done** in the next release |
| PU-14 | B6 | A page left open from an older version can wipe newer fields of the fight | S to M | **done** in the next release |
| PU-15 | B3 | On Windows and macOS, a hero may be claimed twice by writing its id in other capitals (tried on an imitation, not on a real Windows disk) | S | **done** in the next release |
| PU-16 | B, small | What is left of a refused request is read as the next one | S | **done** in the next release |
| PU-17 | B, small | A player can send a line of 20 MB to the Story | S | **done** in the next release |
| PU-18 | Credits | A page in Settings with the licence notes. There is none today | S | **done** in the next release |

Most of them touch `serve.py` or `tools/table.py`, so somebody who did not write it reviews it.

### Step 3. Join the waiting branch · M to L

`claude/test-coverage-analysis-669thc` holds nine commits: all the official magic items working,
with charges, spells and saves; Build in steps with live numbers, a look ahead, take back, and
level up; the ability scores a second class asks for; curses kept with the DM.

| No. | Was | What | Size | State |
|---|---|---|---|---|
| PU-19 | step 3 | Join it. 32 files clash with `48768fb`, among them the sheet, Build and the sums. One hand joins it, somebody else reviews it. It has its own sums for odds, and the app has some already: keep one | M to L | **being built** (a try at the join, no commit yet) |
| PU-20 | LOOT-b | Curses. The branch answers part of it: compare the two first | M | **open**, after PU-19 |

Until PU-19 is in, nobody builds PU-20, PU-65 or PU-66.

### Step 4. One evening with people · S to prepare

The script is `docs/PLAYTEST.md`, and `tools/tried.py` counts afterwards.

| No. | Was | What | Size | State |
|---|---|---|---|---|
| PU-21 | TABLE | A night with a real table, on any version, with real phones | an evening | **waits for you** |
| PU-22 | step 4 | `WHAT-WAS-TRIED.bat` on Windows | S | **waits for you** |
| PU-23 | TALK-C | Real keys for paid services, and "Say it another way" with a real local model | S | **waits for you** |
| PU-24 | step 4 | A background and a whole class out of a PDF, opened in the review; "Keep all spells" with a publisher's book | S | **waits for you** |
| PU-25 | step 4 | The script has no word yet on the fight room that opens by itself, nor on hiding, nor on foes that stay hidden until initiative | S | **done**, not released (steps 4 and 6 of `docs/PLAYTEST.md`, and a part "Another day" for what is new) |

### Step 5. The fight and the table, small things · M

These come before more rules.

| No. | Was | What | Size | State |
|---|---|---|---|---|
| PU-26 | SAVE-1 | Apply hurts everybody or nobody, also when the page is reloaded just after | M | **done**, not released (`tools/landing.py`, `/api/land`). Not tried on a real phone's wifi or with a real power cut. With no server one sheet is still saved after the other |
| PU-27 | FIGHT-A1 | A player's own spell sets its condition on a failed save; an attack with a save inside asks for it; the repeated save. A save the DM calls does set it | M | **done**, not released. For the 37 spells whose failed save is the effect; the rest is said on the caster's phone as before |
| PU-28 | FIGHT-C2 | Heroism gives its temporary hit points each turn | M | **open** |
| PU-29 | FIGHT-C1 | Magic Weapon on one weapon, not on all | M | **open** |
| PU-30 | TALK-B | The app's own words for each kind of person stay with the DM. Every phone got the file | M | **done**, not released (`app/data/social-dm.json`, refused by `serve.py` to every seat but the DM's). The words are still in every copy of Toon Anvil that somebody downloads. The talk's grader (`foundry-gym/lanes/g5_social.py`) reads the old file alone and is pinned by its contract: before a new counted run of G5 it has to join the two |
| PU-31 | C9 | Two phones can both buy the last one of a thing | M | **done**, not released (`tools/buying.py`, `/api/buy`). Some of one kind, bought on a phone, are one act too. A page still open from an older version buys the old way until it is loaded again. What the thing is and does is still the phone's word: a player may write their own pack |
| PU-32 | E6 | Uses a day and Legendary Resistance are counted; a foe's spells have buttons. Legendary actions are counted already | M | **done**, not released. Counted on the foe's row, so a reload keeps it; a spell with no save and no roll is said and counted, and played from its words |
| PU-33 | E9 | Versatile, two-handed and off-hand; masteries that do something | M | **open** |
| PU-34 | Limits | Coin gained and Build's limits are held by the server too | M | **open** |
| PU-35 | C6 | Say which ability score a second class needs | S | **open**, comes with PU-19 |
| PU-36 | C7 | "Your turn" on Market, Story, Roleplay and Build as well | S | **done**, not released. The new phone said it on Now, the fight and Party; a wide screen also on Hero and Pack. Everywhere else a card says it now, and the menu has a dot on the fight (`turn()` in `app/ui/cards-live.js`) |
| PU-37 | C8 | Both phones are told when a hero changes hands | S | **done**, not released (`hands()` in `app/ui/cards-live.js`) |
| PU-38 | C10 | Coins are written the same way in the Market and the pack | S | **open** |
| PU-39 | E3 | An item that counts for nothing says so | S | **open**, after PU-19, which makes most count |
| PU-40 | E7 | The bar for a turn shows more than 8 spells and 6 attacks, or says what it leaves out | S | **open** |
| PU-41 | E11 | An iPhone cannot buzz: show it in another way | S | **done**, not released (`app/ui/buzz.js`: the one place that buzzes). Not tried on a real iPhone |
| PU-42 | E12 | The XP of a fight is shown | S | **done**, not released |
| PU-43 | E13 | The DM can give Heroic Inspiration | S | **done**, not released |
| PU-44 | E14 | A foe's Armor Class is sent to the phones once the fight runs: a switch for it, **off for players** | S | **done**, not released. The DM's own monsters stay in the bestiary everybody may read, unless you keep one back, and their Armor Class is not sent there |
| PU-45 | Checks | Hiding that ends by itself on the DM's side | S | **done**, not released (`hearHiding()` in `app/modes/dm/hidden.js`). An attack roll and a spell with a Verbal component, nothing else. A spell that a feature makes silent the app cannot tell: "Still hidden" puts it back. A magic item used to attack is not heard: the DM presses that |
| PU-46 | Checks | Halfling Luck and Indomitable Might counted in the chances. They are only named | S | **open** |
| PU-47 | Checks | A second try for more than the open hero | S | **open** |
| PU-48 | Words | The warning on leaving a sandbox names "Keep what I made". The button is called "Save to my library" | S | **done**, not released (`leaveSandbox` in `app/app.js` says what the button says) |
| PU-49 | Words | The start of the app looks for a `.json` example, and the one example is a web page, so it is never offered (`run.py`) | S | **done**, not released (`run.py` names it and where to press). Setup, "Open library", offered it already |
| PU-50 | 3.15.2, Not yet | Foes stay hidden in the corners too: what was done before the table opened, effects of a lined-up foe, a hero on the foes' side | M | **done** in 3.16.0 |

### Step 6. Quicker on slow wifi · M

| No. | Was | What | Size | State |
|---|---|---|---|---|
| PU-51 | D2 | One change is still read more than once: better than it was, and not measured again | M | **open** |
| PU-52 | D3 | A reload asks for every file again. An unchanged one is answered with "not changed", but it is asked | S to M | **open** |
| PU-53 | D4 | The full job on GitHub runs its parts one after another | S | **done**: measured, and left as it is. On 29 December `full` took 12 minutes, 10 of them the gym and 1.5 the game night, and `fast` beside it took 17.5. To split it makes nobody wait less |

### Step 7. The page Mechanics · L

Seventeen packets, P0 to P16: `docs/ACTION-PLAN-MECHANICS.md`. P0 to P2 are in 3.15.0. There the
page lists 215 rules: 9 can be changed and 180 are not built. With PU-54 and PU-55 it lists 267, and 225 are
not built.

| No. | Was | What | Size | State |
|---|---|---|---|---|
| PU-54 | P3 | Rules in the sheet's own sums: carrying by steps, the attunement limit | M | **done**, not released (`mechanics-next`, with 3.16.0 in it; reviewed and mended). Open: a limit by proficiency bonus, and the server does not check the chest's limit |
| PU-55 | P4 | Trackers: counts, things that grow, wear, points to spend | L | **done**, not released (`mechanics-next`, with 3.16.0 in it; reviewed and mended). Open, and in the plan: counts on a foe, clocks, skill challenges, firearms, gifts that come back by a deed, mutations, lists with a count |
| PU-56 | P5 | Rules as words out of your books | L | **open** |
| PU-57 | P6 | Lists that are closed today | M | **open**, after PU-54 |
| PU-58 | P7 | The DM's presses: cover, falling, traps. Its half with dice waits for PU-68 | M | **open** |
| PU-59 | P8 | Tables that do something | M | **open**, after PU-55 and PU-68 |
| PU-60 | P9 | Poisons, diseases, afflictions. "Most hit points lowered by" is made early, on `mechanics-next`, not released | M | **open**, after PU-55, PU-59 and PU-20 |
| PU-61 | P10, E10 | Companions, mounts and vehicles, and beasts for Wild Shape and familiars | L | **open** |
| PU-62 | P11 | Moments of a turn and of a hit | M | **open**, after PU-27, PU-28 and PU-68 |
| PU-63 | P12 | Days that cost and days that pay | L | **open**, after PU-55 |
| PU-64 | P13 | The monster's side | L | **open**, after PU-55 |
| PU-65 | P14 | Building a hero | M | **open**, after PU-19 |
| PU-66 | P15 | Magic and potions, the variants | M | **open**, after PU-19 and PU-59 |
| PU-67 | P16 | Initiative rolled anew each round | M | **open** |
| PU-68 | "every feature live" | It is named in the plan and written down nowhere: it needs a short plan first. Part of it exists: `app/homebrew/live.js` works out how much of a homebrew subclass is live, and no screen shows it | S for the plan | **open** |
| PU-69 | 52 mechanics | What your 18 books have and the plan lacked: `docs/MECHANICS-FROM-LIBRARY.md` | L | **being built** (`mechanics-next`: all 52 are listed there and one works, a limit for the party chest) |

### Step 8. Books and balance · L

| No. | Was | What | Size | State |
|---|---|---|---|---|
| PU-70 | ASK-02 to 07 | "Ask a model" for what the reader missed | L | **elsewhere** (your own computer), `docs/DESIGN-ASK-A-MODEL.md` |
| PU-71 | ASK-08 to 14 | The same for the balance, and what comes after | L | **elsewhere** (your own computer) |
| PU-72 | LIB | The PDF reader: 31 rows partly, 2 to do (LIB-53, LIB-56), `docs/ACTION-PLAN-LIBRARY.md` | M to L | **open** |
| PU-73 | LIB-07, 08, 20 | Three rows that need a real page from you | S | **waits for you** |
| PU-74 | step 8 | Goods, book rules and class options out of a PDF that can be used, not only read | M | **open** |
| PU-75 | step 8 | A class of your own with its own slot table, and Pact Magic | M | **open** |
| PU-76 | step 8 | "Save all" for a book's subclasses, and a filter on that list. "Save all" is there for pages you import | S | **open** |
| PU-77 | BAL-01 and after | The written test campaign for Balance all, with a band of 5 points, which you chose on 26 December | M | **done** in 3.16.0 (`app/sim/written.js`) |
| PU-78 | step 8 | Balance that sees more than damage. The harm a hero takes and the harm kept off friends count now. The reading of help out of a page, and features that change nothing, are being mended. Not weighed: a push, moving a friend, a bonus to friends' saves. It finds 71.5% of the biggest planted faults, where 80% was the aim | L | in part **done** in `48768fb`, not released; **being built** (`standard-in`) |
| PU-79 | step 8 | The comparison subclasses measured again, so that "plays most like" speaks. Those that ship are from an older measure, and the app does not use them | S, and hours of computing | **open** (`/sim/sim.html`) |

### Smaller, whenever a hand is near

| No. | Was | What | Size | State |
|---|---|---|---|---|
| PU-80 | smaller | What a veiled thing looks worth, changed after it is given | S | **open** |
| PU-81 | smaller | The player chooses which heap of a material is used up. The app chooses today | S | **open** |
| PU-82 | smaller | Spell Scrolls and things without a price can be made | M | **open** |
| PU-83 | 3.15.0, Not yet | The end of a fight and a finished quest sound on the phones too | S | **open** |
| PU-84 | smaller | A picture for the map of an adventure | S | **open** |
| PU-85 | UI plan | The quick button by hold and flick | S | **open** |
| PU-86 | smaller | Containers, and the weight of coins | M | **open** |
| PU-87 | smaller | Slower with a heavy pack | S | **done** with PU-54, not released |
| PU-88 | smaller | Two readers of checks in the code, where one would do (`core/screen.js` and `core/checks.js`) | S | **open** |
| PU-89 | smaller | `.foundry/rules.md` has three empty headings from its template: The charts, Shared files, Closing a push. A change to that file needs your word | S | **waits for you** |
| PU-90 | no test | The two faces for each species in Build have code and no test of their own | S | **open** |
| PU-91 | no test | The same for "Always do this after an import" | S | **open** |
| PU-92 | no test | The same for the line that says how many lines the DM's export left out | S | **open** |
| PU-93 | new | The arena: four places in a line, real feet underneath, and a screen for talks. Designed, not built: `docs/ACTION-PLAN-ARENA.md` on `claude/bold-franklin-o752iv` | L | **elsewhere** (another session) |

## What was said, and is true only in part

The words are put right in the README, the changelog and `ATTRIBUTION.md`. The work is in the row.

| What was said | What is true | Row |
|---|---|---|
| The checks run green on every push | Failed on 3.15.2, all five jobs. Mended in 3.16.0 | PU-01 to PU-07 |
| The licence note for the rules is shown in the app under Credits | It is, at the end of Settings, since 3.16.1 | PU-18 |
| Homebrew never leaves the computer | True for paid services the app knows. "Local" is judged by the address only | PU-10 |
| The server enforces everything "without exception" | Coin gained, and how much Build lets you pick, are held on the screen only | PU-34 |
| "Plays most like" compares with 94 subclasses | It says nothing until they are measured again | PU-79 |
| "The rules the table plays by" | In 3.15 most of those listed are not built | PU-54 to PU-69 |
| Magic items | Most of the rulebook's do nothing by themselves | PU-19 |
| Each release is tagged | The last tag is `v3.0.0` | PU-09 |

## Not planned, and why

- **Composure** in talks (TALK-A): left out by your decision D7.
- **A battle board with squares.** With it go pings and a view that follows the turn. The arena
  (PU-93) is another thing: places in a line, no squares.
- **D&D Beyond, and crawling homebrew sites.**

## Five answers that count until you say otherwise

The proposal asked five questions. You have not answered them one by one, so the work goes by these.
Each can be changed with a word.

| Question | What counts now | Row |
|---|---|---|
| Join the magic items and Build in steps? | Yes | PU-19 |
| Is the battle board with squares really off? | Yes, it stays off. For distances there is the design of the arena | PU-93 |
| Small fight fixes or more rules first? | The small fixes. What is under way on the rules page is finished | step 5 |
| Does a foe's Armor Class stay visible to players? | It gets a switch, off for players | PU-44 |
| Is a game through a tunnel ever supported? | No. It is refused, and the app says so | PU-11 |

## How this was checked

On 27 December four readers went through the documents side by side and held them against the
code; the most serious points were looked at a second time, and PU-11 to PU-17 were tried on a
server of their own. On 29 December one reader looked each row up in the code or in what changed
since, and in the branches and logs named above. Nothing was run in a browser for that, and the
faults of step 2 were not tried again. States of other branches are of that morning.
