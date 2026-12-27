# Proposal: what is not finished, and what to do first

Written 2026-12-27, against 3.15.0 (`328a86f`). Every document was held against the code.
This is the one list of what is open. Nothing in it is built because it stands here: you
choose.

Sizes: **S** is a day or less for one hand, **M** is several files, **L** is more than one
step. They are estimates.

## The answer first

1. **3.15.0 is not on `main`.** It is ready on its branch, and the checks on GitHub fail for it
   on Windows, macOS and plain Linux. Mend those first (step 1).
2. **A few holes should be closed before new things are added** (step 2). They matter most to
   somebody who opens the app to more than their own wifi, or uses a cloud model.
3. **One large finished piece is waiting:** working magic items and Build in steps. It has to be
   joined or dropped before anybody builds beside it (step 3).
4. **No real table has played any of this.** One evening will say more than another ten features
   (step 4).
5. After that: small fixes in the fight, then the rules page, then the model for books.

## 1. Said to be done, and not, or only partly

| What was said | What is true | Now |
|---|---|---|
| The checks run green on every push (README) | For 3.15.0 they fail on Windows, macOS and Linux without packages | Said in the README. Step 1 |
| The licence note for the rules is shown in the app under Credits (ATTRIBUTION, README) | There is no such page. The file ships with the app | Claim removed. Step 2 builds the page |
| Homebrew never leaves the computer | True for paid services the app knows. "Local" is judged by the address only | Said in the README. Step 2, ASK-01 |
| The server enforces everything "without exception" | Coin gained, and how much Build lets you pick, are held on the screen only | Said in the README. Step 5 |
| "Plays most like" compares with 94 subclasses | It says nothing until they are measured again | Said in the README. Step 8 |
| "The rules the table plays by" | 215 are listed, 9 can be changed, 180 are not built | Said in the README and changelog. Step 7 |
| Magic items | Most of the rulebook's do nothing by themselves; about 44 count | Said in the README. Step 3 |
| Homebrew and lore jobs go to a local model | Those two jobs are not built | Reworded |
| Each release is tagged | The last tag is `v3.0.0` | Said in the README. Step 1 |
| "24 new places for a sound", all silent; eleven deeds "on the upper steps" | Two have a free sound; nine of the eleven are | Corrected |
| Plans marked "designed, not built", "not released", "Unreleased" | Built and released | Corrected, with a status at the top of each |

These have code and no test of their own: the two faces for each species in Build, "Always do
this after an import", and the line that says how many lines the DM's export left out.

## 2. What to do, in order

### Step 1. Get 3.15 out · S to M

| What | Size |
|---|---|
| **Tests that need a package skip or are split** where the package is missing: `test_pdf_spells`, `test_pdf_blocks`, `test_own_class_holds`, `test_rules_joined`, part of `test_big_books` | S |
| **Python 3.9:** `test_big_books` uses `enterContext`, which came with 3.11 | S |
| **macOS:** `test_spell_secrets` starts Node with a switch the newer Node no longer has | S |
| **Windows:** `test_tablerules`, `test_spell_craft` and `test_screen` pass too long a command line, and one reads text in the wrong encoding | S |
| **A test that trips over itself:** `test_market`, "closing a shop still asks once", reads a file the app has just rightly deleted | S |
| `docs/PLAYTEST.md` said 3.14, which failed on every system | done here |
| Join to `main`, and tag the release | S, yours |

No test is to be switched off for this: a test that cannot run without a package says that it
was skipped, and the full job still runs it.

### Step 2. Close the holes · M

| ID | What | Size |
|---|---|---|
| ASK-01 | "On this computer" must be certain: a cloud model behind Ollama, or a system-wide proxy, can carry your words away today | S |
| B7 | The app is not safe behind a tunnel or a proxy: it can take a stranger for you. On your own wifi this does not happen | S to M |
| B5 | The name of the adventure can be seen before joining | S |
| B4 | One hero with impossible numbers makes a whole backup unreadable, and you hear of it only when you need it | M |
| B6 | A page left open from an older version can wipe newer fields of the fight | S to M |
| B3 | On Windows and macOS, a hero may be claimed twice by writing its id in other capitals (tried on an imitation, not on a real Windows disk) | S |
| B, small | What is left of a refused request is read as the next one; a player can send a line of 20 MB to the Story | S each |
| Credits | A page in Settings with the licence notes | S |

Each touches `serve.py` or `tools/table.py`, so somebody who did not write it reviews it.

### Step 3. Decide on the waiting branch · M to L

`claude/test-coverage-analysis-669thc` holds nine commits: all the official magic items working,
with charges, spells and saves; Build in steps with live numbers, a look ahead, take back, and
level up; the ability scores a second class asks for; curses kept with the DM.

- **It does not join by itself.** 32 files clash with 3.15.0, among them the sheet, Build and the
  sums. One hand joins it, somebody else reviews it.
- **It would close** level up in steps, items that do nothing, most of LOOT-b, and part of the
  rules packets P14 and P15.
- **Take care:** it has its own sums for odds, and 3.15.0 has some already. Keep one.

I would join it. Until it is decided, nobody should build LOOT-b, P14 or P15.

### Step 4. One evening with people · S to prepare

The script is `docs/PLAYTEST.md`, and `tools/tried.py` counts afterwards. Never tried so far:

- a night with a real table, on any version; real phones;
- `WHAT-WAS-TRIED.bat` on Windows;
- real keys for paid services, and "Say it another way" with a real local model;
- a background and a whole class out of a PDF, opened in the review; "Keep all spells" with a
  publisher's book.

The script has no word yet on the fight room that opens by itself, nor on hiding.

### Step 5. The fight and the table, small things · M

| ID | What | Size |
|---|---|---|
| SAVE-1 | Apply hurts everybody or nobody, also when the page is reloaded just after | M |
| FIGHT-A1 | A player's own spell sets its condition on a failed save; an attack with a save inside asks for it; the repeated save | M |
| FIGHT-C2 | Heroism gives its temporary hit points each turn | M |
| FIGHT-C1 | Magic Weapon on one weapon, not on all | M |
| TALK-B | The app's own words for each kind of person stay with the DM | M |
| C9 | Two phones can both buy the last one of a thing | M |
| E6 | Uses a day and Legendary Resistance are counted; a foe's spells have buttons | M |
| E9 | Versatile, two-handed and off-hand; masteries that do something | M |
| Limits | Coin gained and Build's limits are held by the server too | M |
| C6 | Say which ability score a second class needs (step 3 brings it) | S |
| C7 | "Your turn" on Market, Story, Roleplay and Build as well | S |
| C8 | Both phones are told when a hero changes hands | S |
| C10 | Coins are written the same way in the Market and the pack | S |
| E3 | An item that counts for nothing says so (step 3 makes most count) | S |
| E7 | The bar for a turn shows more than 8 spells and 6 attacks, or says what it leaves out | S |
| E11 | An iPhone cannot buzz: show it in another way | S |
| E12 | The XP of a fight is shown | S |
| E13 | The DM can give Heroic Inspiration | S |
| E14 | A foe's Armor Class is sent to the phones: a switch for it | S |
| Checks | Hiding that ends by itself on the DM's side; Halfling Luck and Indomitable Might counted; a second try for more than the open hero | S each |
| Words | "Keep what I made" in the warning on leaving a sandbox is a button that has another name; the start screen offers a `.json` example that is not there | S |

### Step 6. Quicker on slow wifi · M

One change is still read more than once (D2, better than it was, and not measured again), a reload
asks for every file again (D3), and the full job on GitHub runs its parts one after another (D4).

### Step 7. The page Mechanics · L

180 rules in fourteen packets, P3 to P16: `docs/ACTION-PLAN-MECHANICS.md`. The next ones:

| Packet | What | Size | Waits for |
|---|---|---|---|
| P3 | Rules in the sheet's own sums: carrying by steps, the attunement limit | M | "every feature live", step 1 |
| P7 | The DM's presses: cover, falling, traps | M | its half with dice: "every feature live" |
| P9 | Poisons, diseases, afflictions | M | P4, P8 and curses |
| P4, P5 | Trackers; rules as words out of your books | L each | see the plan |
| P12, P13, P10 | Days that cost; the monster's side; companions and mounts | L each | see the plan |
| The rest | P6, P8, P11, P14, P15, P16 | M each | P14 and P15: step 3 |

- **"Every feature live"** is named in the plan and written down nowhere. It needs a short plan
  first. Part of it exists: the app works out how much of a homebrew subclass is live, and no
  screen shows it.
- Your 18 books use other packets than the plan puts first (P5, P9, P12, P7, P4). They also have
  52 mechanics the plan lacks: `docs/MECHANICS-FROM-LIBRARY.md`.
- Beasts for Wild Shape and familiars (E10) belong to P10.

### Step 8. Books and balance · L

| What | Size | Where |
|---|---|---|
| "Ask a model" for what the reader missed, ASK-02 to 07, then ASK-08 to 14 | L, L | `docs/DESIGN-ASK-A-MODEL.md` |
| The PDF reader: 31 rows partly, 2 to do, 3 that need a real page from you | M to L | `docs/ACTION-PLAN-LIBRARY.md` |
| Goods, book rules and class options that can be used | M | |
| A class of your own with its own slot table, and Pact Magic | M | |
| "Save all" for a book's subclasses, and a filter on that list | S | |
| **The new test campaign for Balance all, with a band of 5 points.** You chose it on 26 December. It is not in the code: the band is still 10. The balance score fix, BAL-01, goes in first | M | |
| Balance that sees armour class, healing, holding foes and damage to many | L | |
| The comparison subclasses measured again, so that "plays most like" speaks | S, and hours of computing | `/sim/sim.html` |

### Smaller, whenever a hand is near

- Curses, if step 3 is not taken (LOOT-b); what a veiled thing looks worth, changed after it is given.
- The player chooses which heap of a material is used up. Spell Scrolls and things without a price can be made.
- The end of a fight and a finished quest sound on the phones too.
- A picture for the map of an adventure. The quick button by hold and flick.
- Containers, the weight of coins, slower with a heavy pack.
- Two readers of checks in the code, where one would do (`core/screen.js` and `core/checks.js`).
- `.foundry/rules.md` still has empty headings and gaps from its template.

## 3. Not planned, and why

- **Composure** in talks: left out by your decision D7.
- **A battle board with squares and distances.** The README said "not planned" and the roadmap
  "the next epic". They now both say not planned. With it go pings, a view that follows the turn,
  and rules that need to know where somebody stands.
- **D&D Beyond, and crawling homebrew sites.**

## 4. Questions for you

1. **Join the magic items and Build in steps?** I would: yes, straight after step 1.
2. **Is the battle board really off?** If not, it is an epic of its own, size L.
3. **Which comes first after the evening:** the small fight fixes (step 5) or the rules page
   (step 7)? I would take step 5.
4. **Does a foe's Armor Class stay visible to players?** I would add a switch, off for players.
5. **Should an internet game through a tunnel ever be supported?** If never, step 2 only has to
   refuse it, which is small.

## 5. How this was checked

Four readers went through the documents side by side and held them against the code; the most
serious points were looked at a second time. Rows B3 to B7 were tried on a server of their own. For
part of the changelog, mostly the PDF reader and the balance, only the names of tests and the words
on the screen were matched. Nobody pressed through every screen by hand for this.
