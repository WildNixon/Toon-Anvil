# Action plan: what 138 real books showed

A survey of the user's own library (136 different PDFs, counts and names only) was
held against the PDF reader, and the open points of the reader, the spell pages and
the 51 kinds of test document were added to it. Every weak spot has one number, and
keeps it. The state column is filled in as the work is done, with the test that shows it.

State: **to do**, **fixed** (a test was red, and is green), **partly**, **needs a sample**
(cannot be proven without a real page), **not planned** (with the reason).

## Pages and letters

| No. | What goes wrong | What it should do | State |
|---|---|---|---|
| LIB-01 | A scan with a web site's line on each page passes as a book that can be read | Such a page is a picture; a book of them is refused in words that say why | **fixed**: `test_pdf_pages` (a scan with a site's line on each page is pictures: one picture for each page, one for all, or in strips; text on drawn paper is no scan; a name's line on a scan goes nowhere). The two stamped scans gave 0 picture pages of 6, and now all 6 |
| LIB-02 | A book with some pages of text and some of pictures says nothing about the second | Reads what it can, and names the pages it could not | **fixed**: `test_pdf_pages` (a few real words over a picture are kept, and the page is named). The sentence names the pages that are only pictures, those where only a title could be read, and those whose letters say nothing |
| LIB-03 | Letters from a font's private range come out as wrong signs (seven books) | Mended where the shape is known, counted and said where not; never kept as if right | **partly**, needs a sample: passes on made pages (`test_pdf_pages`, `Codes` and two tests of `Letters`). Four ways to keep letters under other codes are mended; any other letter stands as �, is counted, and its page is named. Nobody here has a page of the seven books |
| LIB-04 | One wide word over the gap mixes the columns of a long book | Columns from the lines themselves; the order holds | **fixed**: the text of each page is made of the lines as they are read, column by column. `test_pdf_kinds`: all 51 kinds in order (47 before), `very_long` with 8 places out of order in 84272 words where it had 7515, `spell_cards` 9 of 9 cards. `test_pdf_pages`: a table over the whole page is not cut into columns |
| LIB-05 | A word broken at a line's end stays broken | Joined, but a real hyphen stays | **fixed**: `test_pdf_pages` (words broken at a line's end are whole, and a real hyphen stays) and `very_long` of `test_pdf_kinds` |
| LIB-06 | A title is lost: before the first heading, over two columns, or taken for a running head | Every title is kept | **fixed**: `test_pdf_pages` (every title is kept) and seven kinds of `test_pdf_kinds` (`drop_caps`, `setting_only`, `not_dnd` and others). A title that stands at the head of most pages is still taken for a running head, but it is listed once under "Printed at the edge of the pages" |
| LIB-07 | Letters printed sideways are dropped without a word | Read, or the page is named | needs a sample: passes on made pages (`test_pdf_pages`: words turned by 90, 270, 180 and 45 degrees; the kind `sideways_table`). Nobody here has a real page |
| LIB-08 | A map page with a short title, and a filled-in form, lose their words | Kept | needs a sample: passes on made pages (`test_pdf_pages`: a map with a short title, a form with typed words; the kinds `adventure` and `character_sheet`). Boxes that are only ticked are not read |
| LIB-09 | Words that no entry claims are lost in silence | Everything not claimed stands under "Not recognised" | **fixed**: `tools/pdf_rest.py` holds every line of the book against all entries, and what none has stands in the list of other parts. `test_pdf_kinds`: no word lost in all 51 kinds (27 before); `test_pdf_pages`: what no list has stands in the rest once, and an entry claims no line of a page far from it. In the open 2024 rules document (135471 longer words) the only words that come out fewer times than printed are the running foot, which is listed once, and ten others |

## Finding things

| No. | What goes wrong | What it should do | State |
|---|---|---|---|
| LIB-10 | A book with classes and creatures loses its creatures | Both are kept | **fixed**: `test_pdf_spells` (a book of classes, spells and creatures keeps all three) and the kind `rulebook` of `test_pdf_kinds`, both red before. The open 2024 rules document gave 0 monsters and now gives 325 |
| LIB-11 | Stat blocks set as a tight table (NAME/TYPE, AC/hp, ATT) are not seen | Each row is a creature, with what is missing named | to do |
| LIB-12 | Stat blocks of the 2024 form (AC and HP on one line) | Read as well as the older form | to do |
| LIB-13 | Feats in bulk: only those with "Prerequisite" are found | Found by a title and its place, in both editions | to do |
| LIB-14 | Species in bulk, and the 2024 form | Found; a feat that raises an ability is not a species | to do |
| LIB-15 | Backgrounds have no reader at all | Read in both editions, also beside feats | to do |
| LIB-16 | A small PDF that is one whole class | Read as a class with its table, under its own name | to do |
| LIB-17 | Growing cantrips and weapon tiers pass as subclasses | Not a subclass; the steps stay with the spell or thing | to do |
| LIB-18 | A thing that grows by tier becomes several things, or one without its steps | One thing with its steps | to do |
| LIB-19 | Shop lists, prices, materials, poisons and tools in tables | Read as tables of goods with a price where one is printed | to do |
| LIB-20 | Another game's pages (D&D 3.5, Old School Essentials) are filed as fifth edition | Known for what they are, said so, and not filed unless the user says to | to do |
| LIB-21 | The same book twice under two names | Said, and not filed twice | to do |
| LIB-22 | Spells: the spell pages and the class pages use one reader | All 53 spells of the two example books after the join | **fixed**: 33 of 53 after the bare join, 53 of 53 now. `test_pdf_looks` (a drawn piece of a letter is no dot; paper written once for each page is no scan) and `test_pdf_spells` (`Drawn`: a table in two halves, and the name of the part on higher slots), all red before |
| LIB-23 | A book's own rules (optional, variant, a new score) are passed over | Listed as rules the book brings; nothing is switched on | to do |

## In the app

| No. | What goes wrong | What it should do | State |
|---|---|---|---|
| LIB-24 | A spell from a PDF is read a second time from its words, and loses classes and material | The reader's own record is used, and what the page did not give is shown | to do |
| LIB-25 | No way to keep all spells of a book at once | One press, after the list has been shown | to do |
| LIB-26 | A book sent from the Deck or the Lobby has no "Balance them now" card | It has one the next time the DM is there | to do |
| LIB-27 | Eleven of the app's own rules spells carry their first paragraph as a duration | The paragraph is in the text again | to do |

## What the library asks of the rules themselves

Growing things, metals and materials, poisons, extra actions and environments, mutations,
scores of points, wealth by level, crews and vehicles: these are in the mechanics plan
(`docs/ACTION-PLAN-MECHANICS.md`), where each can be switched and adjusted by the DM.
