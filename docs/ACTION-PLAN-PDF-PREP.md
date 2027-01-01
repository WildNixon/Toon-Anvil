# Action plan: the prep and repair work becomes part of the app

**Status: the first three groups of section 5 are built, the rest is a plan.** Written 2027-01-01, against Toon Anvil
3.34.0, and added to the same day when a newer handoff brought four more changes to the app's code (part I).

A whole library went in by hand: about 150 PDFs were sorted, read, repaired, printed again, read back, imported and
then repaired a second time. Two handoffs describe that work, one for everything before the import and one for
everything after. They stay with the person who wrote them, because they name other people's books. This plan
takes each step of theirs and says where the app should do it, so that the next book needs no scripts and no
second person.

The books are not in this repository. No title, name or text of theirs is here, and the tests for this plan use
invented books only.

## 1. What the handoffs say, in one page

Before the import, nine steps: sort the pile, read every PDF with the app's reader, repair what was read, merge
and rename, print new pages in one layout, **read the new PDF back and compare**, try the import on a copy, back
up and import one book at a time, fill in what the importer leaves out.

After the import, seven: count what works and not only what arrived, give the spells their numbers and class
names, sort the homebrew and fold stray classes under a main class, search every class for a fault that was
found in one, fill empty spell lists, balance last and only with a yes, and write down every change to the app's
own code because an update removes it.

Three sentences of theirs carry the most weight:

- **"Found" is not "works".** Every name arrived, and still no spell could be measured and fewer than half of
  the subclasses could be played in the balance test.
- **A new import brings the old faults back.** Seven scripts had to be run again, in order, after each one.
- **An update overwrites the program.** Eight changes to the app's own code have to be merged back by hand, and two
  of them in a fixed order.

## 2. How a book gets in today

| Stage | What the app does now | Where |
|---|---|---|
| Arrive | The page posts the file, or the inbox is watched. The same file twice is told by its hash | `app/core/shelf.js`, `tools/shelf.py`, `serve.py` |
| Scan | A scan is turned into a searchable copy when the DM presses for it | `tools/page_words.py`, `app/ui/scan-steps.js` |
| Read | The reader runs in a process of its own and writes lists by kind, with a report: how much is in no list, and the book's own contents against the subclasses found | `tools/split_pdf.py`, `tools/pdf_*.py`, `_report.json` |
| Look over | A review screen for each kind, one thing at a time | `app/homebrew/*`, `app/modes/dm/spell-maker.js`, `app/modes/dm/adventure.js` |
| Add all | Saves class, species, background, feat, subclass, spell, monster and item in that order. What fails is listed under "What needs you" until the page is left | `app/homebrew/addall.js`, `homebrew-ui.js` |
| After | Nothing. Each gap waits until somebody opens that one thing | |

What is **not** there, and cost the most hand work:

| Gap | What happened | Handoff step |
|---|---|---|
| A spell gets no working numbers at import. The reader for them runs only in the spell maker, one spell at a time | All 2,000 spells had to be run through it by script | After 2 |
| "Wizards" is kept as a class name, and the app compares names exactly | Spells offered to nobody | After 2 |
| "Cleric: Tempest Domain" means nothing to the app | Needed a change to the app's code | After 2 |
| A class could not have a slot table of its own. It borrowed one, with a warning | Needed a change to the app's code | Done, with A5 |
| A picked spell could not be paid from a class's points in every case | Needed a change to the app's code | Done, with A5 |
| "Add all" keeps no report, makes no backup, and cannot be tried on a copy | The copy found faults in 13 of 38 books that nothing else showed | Before 7, 8 |
| Nothing reads a saved record back against the book | Entries were lost without a word | Before 6 |
| A class saves without its main ability, and then none of its subclasses can be measured | 22 of 23 classes | Before 3 |
| Limited uses with no counter are not looked for at import | 37 features | After 4 |
| A spell with no class is offered to everybody, and nobody is told | About a quarter of the spells | After 2 |
| Homebrew cannot be moved under another class in the app | Merges were done by script, and broke three things | After 3 |
| No list of heroes to delete, and no sounds of one campaign | Two more changes to the app's code | After 8 |
| Nothing marks a saved record as the published version, so anybody at the DM's seat can change it or remove it | A lock, as a change to the app's code | After 8 |
| The balance measure holds a subclass against one standard subclass, and sees little or nothing in some published ones | Two changes to the app's code, one after the other | After 8 |
| The counter of a shop knows a hero's skills, and not the features that help in talks | One more change to the app's code | After 8 |

## 3. The idea: one page for each book, "How this book stands"

The handoffs are checklists. A checklist that a person keeps gets skipped, and the step that was skipped most
often is the one they call the most important. So the app keeps the checklist, for each book, and fills it in
from what it can see.

**A book has a page with its steps.** Each step shows one of four words: done, needs you, cannot be done here,
or not yet. Each shows a count and leads to the things behind it. It is kept with the book, so it is still there
next week and after an update.

```
The Salt Bell Companion                                    read with reader 12

  1  Read            412 things in 9 lists · 3% of the words in no list        done
  2  Read back       409 whole · 2 partly · 1 lost                             needs you  (3)
  3  Names           4 names the library has already                           needs you  (4)
  4  In the library  405 of 412 saved · a copy of your library was kept        done
  5  Works           spells 118 of 120 with numbers · subclasses 31 of 44      needs you  (15)
                     can be measured · 6 features count uses with no counter
  6  Balance         not started. It is yours to start.                        not yet
```

The names in that picture are invented.

The rules of the page:

1. **It counts what works, and says "found" and "works" apart.** The words of step 5 come from the checks the
   app has already: `missing()` for a spell, `live.js` for a subclass, the "cannot" of the balance measure.
2. **It guesses nothing in silence.** What the app fills in by itself is marked as read by machine, and the DM
   can overrule each one. This is the standing rule of the arena work, and it holds here.
3. **It changes no strength.** Step 6 only measures and reads. A change to what a thing does is the DM's, one
   press for each.
4. **It can be run again.** Every repair the DM makes is kept as a repair of that book, apart from the record.
   Reading the book again puts them back on, and says which ones no longer fit.

Rule 4 is what replaces the seven scripts.

## 4. What to build, in order

Each part can ship alone. Sizes: S is a day or two, M a week, L more.

### Part A. The importer does what the scripts did

| # | What | How | Size | Touches |
|---|---|---|---|---|
| A1 | **Spells get their numbers at import.** "Add all" runs each spell through the reader of the spell maker. What it read is marked "read by machine, look it over", and a spell where it could not finish goes under "What needs you" | `recordForm` and `recordOf` are there and are plain functions | S | `addall.js`, `spellread.js`, `spellwork.js` |
| A2 | **Class names are made plain.** "Wizards" and "Druids" become the class. A name that is no class is shown, not kept as one | `_one()` is there and is used on one path only. Also a check at save, for books read with an older reader | S | `tools/pdf_spells.py`, `addall.js` |
| A3 | **A spell for one subclass.** "Cleric: Tempest Domain" is offered to that subclass and to nobody else | A new field on the spell beside its classes, and the two places that ask who may have it | M | `rules2024.js`, `heroacts.js`, the spell maker |
| A4 | **A spell with no class says so.** The book's page counts them, and "Add all" asks once: for everybody, or leave them for me | It is a count and a question, and no rule changes | S | `addall.js`, book page |
| A5 | **A class may bring its own slot table**, and points that pay for a picked spell in every case | The table is read already and then thrown away with a warning. This changes `derive.js`, so it needs a review by somebody who did not write it | M | `rules2024.js`, `derive.js`, `spellcast.js`, `class.js` |
| A6 | **A class without its main ability is stopped at the review**, with the three places the app looked. Today it warns and saves | The fallbacks are in `closest.js` | S | `class-review.js` |
| A7 | **Limited uses with no counter are found at import.** "Once a long rest" with nothing to tick goes under "What needs you" with the counter the app would make | `live.js` has half of it and no screen shows it. This is PU-68 | M | `live.js`, `mapping.js` |
| A8 | **A spell list by name finds its spell.** Level is compared as well as name, and small words and capitals do not count | Two traps named in the handoff | S | `rules2024.js` |

A3 and A5 are two of the eight changes that are being merged back after every update. With them in the app, that
step of the handoff is gone for those two.

### Part B. The safety that was kept by hand

| # | What | How | Size |
|---|---|---|---|
| B1 | **A copy before "Add all".** The homebrew and spells are copied to a folder named for the day and the book, and the page says where | `data/copies` and its 14 days are there for single records. This is one more kind of copy | S |
| B2 | **"Add all" keeps its report.** What was saved, what was here already, what failed and why, stored with the book | Today it is gone when the page is left | S |
| B3 | **Try it first.** "Add all" can run against a copy of the library and show the same report, and nothing is saved | The gym builds such a copy already | M |
| B4 | **Take it back.** One press removes what one "Add all" put in, as long as nobody has used it. A thing a hero uses is never removed | Needs B2 | M |
| B5 | **One tab.** "Add all" in a second tab is refused with a sentence that says why | A second tab made it ten times slower and saves failed | S |

### Part C. Read it back

| # | What | How | Size |
|---|---|---|---|
| C1 | **Whole, partly, lost.** After "Add all", every saved thing is held against what the reader found: its name, its level, and the number and titles of its features. The count is step 2 of the book's page | `--compare` holds names and pages against each other today, and no text | M |
| C2 | **The contents list for every kind.** The book's own contents against what was found, for spells, monsters, feats, species and backgrounds as for subclasses | `pdf_chapters.py` does it for subclasses | M |
| C3 | **What is new.** A thing that is in the library and in no contents list is shown. This is how a species split in two was found | Needs C2 | S |
| C4 | **A check for a book you made.** `python tools/split_pdf.py my-book.pdf --against my-book.json` reads a PDF printed from the template and compares it with the data it was printed from, thing by thing | For whoever prints books from data. It is step 6 of the first handoff as one command | M |

### Part D. The page of the book

| # | What | Size |
|---|---|---|
| D1 | The page of section 3, with steps 1 to 5 filled from parts A to C. It stands where the book is opened in the Workshop | M |
| D2 | **Repairs are kept apart and put on again.** A change the DM makes to an imported thing is stored as "this book, this thing, this field, this value". Reading the book again applies them, and lists those that fit nothing any more. Today hand-edited files go to a `before` folder and are not put back | L |
| D3 | **One fault means a search.** From any fault on the page: "Look for this in every class". It runs the same check over the whole library and lists what it finds | M |
| D4 | **Names the library has already**, before anything is saved: keep both with the book in brackets, keep the fuller one, or leave it out. "Add all" for spells takes the same care as "Keep all" does, which it skips today | M |

### Part E. Sorting and moving homebrew

| # | What | Size |
|---|---|---|
| E1 | **Move a subclass under another class**, in the app. Before it moves, the app says what it leans on in its old class: a column of the class table, a pool, a feature by name. Those come along or the move is refused | L |
| E2 | **Put a class away.** It is hidden and nothing is deleted. A class that a hero plays cannot be put away | S |
| E3 | **After a move the page checks three things** that moving broke: a pool that stayed behind, a feature at another level than its book says, and two subclasses that ran into one | M |

### Part F. Balance, read by a person

| # | What | Size |
|---|---|---|
| F1 | **"Nothing was seen" is not "balanced".** The measure has those words already. The book's page counts them apart: measured, could not be played, nothing counted | S |
| F2 | **Four things to read for.** The page lists the features with damage and no limit on uses, a stun or a charm with no save, a helper that acts for free every turn, and a way round a limit a spell has. It lists them and judges nothing | M |
| F3 | **A change of strength is one press each**, with the old words kept beside the new and a way back. It is a repair of the book (D2), so a new import keeps it | S, after D2 |

### Part G. The two changes that are not about books

| # | What | Size |
|---|---|---|
| G1 | A list for the DM in the lobby to delete old heroes, with the same question before each as today | S |
| G2 | Sounds of one campaign, beside the sounds of the computer. The sound files stay on the DM's computer and never come into this repository | M |

### Part I. The published version, and what a subclass is held against

These four are changes that one table runs already and puts back after each update. They are written for that table's
books, so they are read and built again here, and not copied in.

| # | What | Size | Touches |
|---|---|---|---|
| I1 | **A record can be marked "Official" and is locked.** Edit and Remove are off, for the page and for the server, and "Make one like it" gives a copy to change. Only the DM sets the mark and takes it off. A book's own version and the published one can stand side by side under two names | M | `serve.py`, `homebrew-ui.js`. Reviewed by somebody who did not write it |
| I2 | **The measure plays more of what a published subclass does**, and heroes of two classes | L | `sim/hero.js`, `sim/written.js` |
| I3 | **Held against a range and not against one.** A subclass is right when it lies between the weakest and the strongest published one of its class. Needs I2, for a range with unseen ones in it is wrong. It changes what "balanced" means in "Balance all", where the DM chose one standard and a band of 5 points, so it is asked first | L | `sim/`, `homebrew/balance.js` |
| I4 | **The counter knows the gifts for talks.** A feature that helps in the DM's talks helps when haggling too, with its name beside the roll | S | `modes/shop/shop.js`, `core/featurecards.js` |

Many social spells are words only and change no roll in a talk. That is for a later plan.

### Part H. The guide for authors

| # | What | Size |
|---|---|---|
| H1 | `docs/PDF-HANDOFF.md` gains the layout rules that were found by losing entries: the last words of a paragraph on one line, one thing on one page, the table of 20 levels on one page, no table wider than the page, no "5th" in a title, no core class in brackets, a class without subclasses in a PDF of its own | S |
| H2 | The template in `docs/book-template` follows them, so that a book printed from it cannot break them | S |
| H3 | The reader says so when it meets one: "This title has a level in it", "This table was printed smaller than the text" | M |
| H4 | A short page, `docs/PDF-PREP.md`: the path from a pile of PDFs to a library, with each step naming the button or command that does it now. It is the two handoffs without the books | S, last |

## 5. Order

1. **A1, A2, A4, B1, B2, B5.** Built, apart from one piece: A2 is done where things are saved, and the reader itself still hands over "Wizards" on some of its ways. Spells read with an older reader come out right as well. The book with every trap is `tests/trap_book.py`.
2. **C1 and D1.** Built. The page stands where a book is opened in the library, and says whole, partly, lost. "Lost" is only what the last "Add all" had in the library and is not there now. A saved magic item has no button there, because nothing in the app opens one.
3. **A3 and A5.** Built. A spell for one subclass says so among its classes, as "Cleric: Life Domain", with no new field: packs, the spell maker and libraries that have it in this form need no change. Twenty rows of slots stand in `casting.slots` of a class. A page with "Spell Slots" and "Slot Level" in two columns, as the Warlock has, is not read that way yet.
4. **A6, A7, A8, D4.** Classes and names.
5. **B3, B4, D2.** Try first, take back, and repairs that are put on again. D2 is the large one, and it is what makes a second import safe.
6. **C2, C3, C4, D3.**
7. **I1 and I4**, then **I2 and I3** once the DM has said yes to the new measure.
8. **E, F, G, H**, as wanted.

## 6. What stays with a person

- **Sorting a pile.** Which PDFs are junk, another game, or a copy under another name.
- **Titles that are drawings**, large first letters that were lost, and text that stops in the middle. The app can say that something is missing there. It cannot know what.
- **Scans.** The numbers of a stat block can be checked by sums, and H3 can say where they do not add up. The words have to be read by eye.
- **Whether a merge fits**, and every change of strength.
- **The pictures of maps.** They do not come along.

## 7. Who does what

The reader (`tools/split_pdf.py`, `tools/pdf_*.py`), the spell maker and `app/homebrew/door.js` are looked after
in another working session. A2, C2, C4 and H3 change the reader, and A1 and A3 touch the spell maker, so those
are agreed there first. `derive.js` is a file that is reviewed by somebody who did not write the change (A5).

## 8. How we will know it worked

One invented book, with every trap of the handoffs written into it on purpose: a spell for "Wizards", a spell
for one subclass, a class with its own slot table and no main ability named, a feature used "once a long rest",
a name the library has, and a title with "5th" in it. It is read, added with one press, and then:

- every spell has its numbers or stands under "What needs you";
- no spell is offered to nobody without the page saying so;
- the page says whole, partly and lost, and the numbers are right;
- a second import after a repair keeps the repair;
- nothing outside `data` was changed, and the copy made before is there.

That book and its test are the first thing to write.
