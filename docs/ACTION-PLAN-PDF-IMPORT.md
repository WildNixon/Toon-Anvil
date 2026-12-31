# Action plan: bringing in a big PDF

**Status: built, and released in 3.15.0.** Work on the reader went on in
`docs/ACTION-PLAN-LIBRARY.md`. The numbers below are of the day this was written.

Written 2026-12-26.

A person dropped a book of 500 MB and 308 pages, printed from a browser, and
the page said "needs serve.py running" though it ran. A handoff told of a fix
on another computer. That code was not at hand, so the work here was built
anew from what the handoff describes, and its "Known limits" were taken as
faults to mend. The book itself is somebody else's. None of its text and no list
of its names is in this repository; every test makes its own small PDF with
invented words.

## 1. Where it stands

Measured on a Linux machine with 4 cores, with other work running beside it.
"Before" is the reader of 3.12.0 run on the file directly, because the upload
refused it. "After" is the app's own upload in Chromium.

| | Before | After |
|---|---|---|
| The upload | Refused over 64 MB, with a wrong reason | Accepted |
| Sending 477 MB on the same computer | - | under 2 s |
| From the drop to the answer | - | 84 s and 94 s in two runs |
| Reading alone | 81 s | 100 s (one run) |
| Most memory: the server / the reader | the server held the whole file | 49 MB / 579 MB |
| Subclasses of the 181 in the book's contents | 2 | 181 |
| Under the right class | - | 181 of 181 |
| On the right first page | - | 181 of 181 |
| Found and not in the contents | - | 1, and it is really in the book |
| Whole classes | 8 | 16 |
| Class options (invocations, infusions, talents) | 0 | 212 |
| Feats | 13 | 122 |
| Monsters and companions | 1 | 11 |
| Called "scanned" | Yes, wrongly | No. 2 pages are only pictures, and it says so |

The answer key is the book's own page of contents. What it does **not** measure:
the words inside a feature. Those were looked at in samples and by scans for
broken paragraphs, not read one by one. Of 1028 features 89 have a level that
the book does not print; each is marked as guessed in the review.

## 2. Every weak spot

"Test" names a file under `tests/` and a word to find it by.

| ID | What went wrong | What was done | Test |
|---|---|---|---|
| PDF-01 | A PDF over 64 MB was refused, and the line broke before the reason came | Up to 1 GB, written to the disk in pieces. A refusal is judged by the head of the request, and its words arrive | `test_big_books` "written_in_pieces", "too_big" |
| PDF-02 | Every broken line was called "needs serve.py running" | The page asks the app a second, small question first, and says what is so | `test_big_books` "each_refusal" |
| PDF-03 | A full disk could leave half a book, or a book on no list | Room is asked before a byte is sent and at each piece. A book that cannot be put on the list goes back | `test_big_books` "disk" |
| PDF-04 | A player's upload was read whole before it was refused | Refused before a byte is saved | `test_big_books` "before_a_byte" |
| PDF-05 | Nothing told how far a book was | The row says the percent, then the page, and can stop it | `test_big_books` "stages", "percent" |
| PDF-06 | A book was lost when the app was closed in the middle | It is on the list before the reading begins. The page has it read again and follows it | `test_big_books` "cut_off", "goes_away" |
| PDF-07 | A book could be moved or removed while it was read again | Answered with 409 and a sentence | `test_big_books` "meanwhile" |
| PDF-08 | A second server on the same folder could clear the first one's upload | Only what nobody touched for 5 minutes is cleared | `test_big_books` "second_server" |
| PDF-09 | A title font with private letter codes, and titles printed twice as a shadow | Decoded, and the shadow dropped. Symbol fonts are left alone | `test_pdf_classes` "private", "shadow" |
| PDF-10 | A picture of paper under each page made the book "scanned" | One picture under many pages is paper | `test_pdf_classes` "paper", `test_pdf_looks` "scan" |
| PDF-11 | Subclasses as large as their features were swallowed by the class | A book of whole classes is read chapter by chapter (`tools/pdf_chapters.py`) | `test_pdf_classes` "WholeClasses" |
| PDF-12 | About 20 entries were no subclasses ("Pact Magic", "Oath Spells") | None left in this book | the same |
| PDF-13 | "Way of the Inner Eye" was missing, "Order of Witch Knights" was a whole class, "Elemental Mind" was a barbarian's | All three are right | the same |
| PDF-14 | The list was not compared with the book | `--compare`, section 5 | `test_pdf_classes` "compare" |
| PDF-15 | Titles that many pages begin with were taken for a running head and lost | A title right over its text is kept | `test_pdf_classes` "head", `test_pdf_looks` "running_head" |
| PDF-16 | Drawn dots, shaded tables, side boxes and stat blocks were read as loose words | Lists, tables with rows, notes, and companions with the feature that calls them | `test_pdf_looks` "dots", "shaded", "creature" |
| PDF-17 | Spells to choose from were called always prepared | Only spells given at a class level are | `test_pdf_looks` "prepared" |
| PDF-18 | **Found on the joined tree.** In a book in the words of the 2024 rules, "... Class Features" and "... Subclasses" became subclasses, and subclasses in a part of their own got a guessed class | Both are the class's own, and such a part goes to its class | `test_pdf_classes` "new_rules" |
| PDF-19 | **Found on the joined tree.** The review of every subclass said "The class is a guess", and the library called all 182 "guessed" | Said only when it is so | `test_big_books` "whole_classes" |
| PDF-20 | **Found on the joined tree.** For the 27 subclasses of the four classes Build does not have, the Class field was empty and nothing said why | The review names the class and asks for one | the same |
| PDF-21 | **Found on the joined tree.** "Show them in the library" led to a list without the whole classes and options, and a feat's button only failed | They are listed and can be read there | the same |
| PDF-22 | **Found on the joined tree.** Two pictures in the book made the page say twice that words may be wrong | Said once, and only of those pages | `test_big_books` "pictures" |
| PDF-23 | **Found on the joined tree.** A book read again after a restart showed no number of pages | It does | `test_big_books` "says_how_many" |

## 3. How it is wired

```mermaid
flowchart TD
  drop["Setup or the workshop<br/>app/homebrew/door.js"] --> send["app/core/shelf.js<br/>uploadPdf"]
  send -->|"1 GET /api/shelf/reading<br/>allowed? too big? room?"| srv["serve.py"]
  send -->|"2 POST /api/shelf<br/>straight from the disk"| srv
  send -->|"3 each second<br/>how far is it?"| srv
  srv -->|"written in pieces"| part["library/shelf/.incoming"]
  part --> shelf["tools/shelf.py<br/>one file once, by its hash"]
  shelf -->|"what kind of book, then<br/>on the list before it is read"| kept["library/shelf/kind/book.pdf"]
  shelf --> guard["tools/pdf_guard.py<br/>another process, with limits<br/>on time and memory"]
  guard --> split["tools/split_pdf.py"]
  split --> layout["pdf_layout.py<br/>letters, lines, tables, titles"]
  layout --> chapters["pdf_chapters.py<br/>a book of whole classes"]
  layout --> book["pdf_book.py<br/>an adventure"]
  chapters --> out["library/extracted/book/<br/>subclasses.json, class_options.json,<br/>_report.json"]
  book --> out
  out -->|"what was found"| drop
  drop -->|"Open the review"| review["the review<br/>homebrew-ui.js, correct.js"]
  review -->|"Save to library"| own["Your homebrew: Build can use it"]
```

`serve.py` never opens a PDF. The other process ends when the server does.
All the `/api/shelf` routes are the DM's at an open table. With no table open
they are this computer's.

## 4. What the person sees

1. In **Setup**, under "Ingest a homebrew page": **"Drop files or a folder
   here, or press to choose files"**.
2. **"Sending it: 35% of 477 MB."** and "You can go to another part of the app,
   but do not close or reload this window until the file is sent." A button
   **Stop**.
3. **"Looking at what kind of book it is."**
4. **"Reading page 72 of 308."** and "A big book takes a minute or two. You can
   leave this page: the reading goes on, and what was found is kept in the
   library."
5. **"All 308 pages are read. Sorting what was found."**
6. **"Found 182 subclasses: ..."**, then a row for each with **Open the
   review**, 12 at first and **"Show all 182"**. Under them "Also in it: 16
   classes, 212 class options, 122 feats and 11 monsters." and **Show them in
   the library**.
7. In the review the person compares the features with the page, puts right what
   is wrong, and presses **Save to library**. Each subclass is saved by itself.

When something is in the way:

| When | The words |
|---|---|
| Over 1 GB | "This PDF has N MB. A book may have 1024 MB at most. Print the part you need to a new PDF, and drop that one." |
| No room | "The disk is full. This book has N MB, and there is room for M MB. Make room, and drop it again." |
| The app is gone, 3 s | "The app does not answer. Waiting for it to come back." |
| The app is gone, 20 s | "The app does not answer. Start it again with "python run.py" in the Toon Anvil folder." |
| Lost before it was filed | "Nothing of this book was kept. Perhaps the app was closed before it was filed. Drop it again." |
| A class Build does not have | "The page names Psion, which is not one of the twelve classes here. Choose one, or no hero can pick it in Build." |

## 5. How to check a book

```
python tools/split_pdf.py --compare book.pdf
```

It reads the PDF into a folder that is thrown away and changes nothing in the
library. It then sets the book's own contents (its page of contents, or the
PDF's outline) against what was found: what is listed and not found, what was
found under another class, and what was found and is not listed. For this book:

```
  The contents list 181 subclasses. 181 found under the class it is listed under.
  Found, but not listed: 1
```

A line that is wrong here is the place to begin. Make a small PDF with invented
words that shows the same thing (`tests/pdfs.py`), see the test fail, and then
change the reader. A book with no contents says that there is nothing to
compare. The comparison knows names, classes and pages, not the text.

A change to what comes out needs `VERSION` in `tools/split_pdf.py` one higher.
It was 3 then and is 12 at 3.15.0, so **a book that is in the library already is read again when it is
opened.** The handoff said that its 48 books came out the same. Those books are
not here, so that was not checked for this reader. A file somebody changed by
hand is kept in the book's folder under `before`.

## 6. What stays open

- The words of the 1028 features were not all read against the page. 89 levels
  are marked as guessed.
- Two pages of the book are only pictures. One last feature runs off the paper
  in the PDF; its name says that it is cut off.
- `unclassified.json` holds 1387 parts, mostly text that a record has already.
  They come from the older pass over the bare words.
- A person opens and saves each subclass alone. There is no "save all", and
  the import's list of 182 rows, class by class, has no filter. The
  library shows 80 at a time and has a filter by name.
- A book that prints whole classes without their hit dice is not known as one.
  The class of a subclass is then guessed from its levels, and can be wrong.
- A second list of feats under a title of its own can stay unfiled.
- After a crash the unfinished upload, up to 1 GB, stays for about 5 minutes.
- Two servers on one folder can each read the same book. Not tested. They take turns at
  the list of books, which is.
- If the server dies between moving a PDF and writing the list, the PDF is on
  the shelf and on no list. Seen in the code, not run.
- All runs were on Linux. Windows and macOS were not tried.

## 7. Where it meets other work

All three below are built and joined in 3.15.0. The text is as it was before.

- **The checks build** (`docs/ACTION-PLAN-3.13.md`). `serve.py` changes here in
  the shelf's routes, in `_send_json` (it says when the line closes) and in
  `main` (a small thread clears old uploads). The checks change other routes of
  that file. It is a hard-rule file, so whoever joins them reviews the join.
- **BREW-H1** (`docs/DESIGN-NOT-YETS.md`). Species, backgrounds and feats of
  one's own. The 122 feats are in `feat.json` with title, text and page, which
  is what `readOrigin` is to take. Until then the library lets them be read and
  says "Build cannot use these yet." H1 takes the kind out of `TO_READ` in
  `app/homebrew/homebrew-ui.js` and puts its own button there.
- **BREW-H2**. A whole class of one's own. `class.json` has each class as one
  text with its table, and `class_options.json` has each option with `class` and
  `of`, the list it stands in. H2 needs them as fields (hit die, saves,
  features by level), and that reading is not written. A subclass of such a
  class keeps its name in `subclasses.json`, and the review asks for one of
  the twelve until H2 is there.
