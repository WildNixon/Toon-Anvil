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
| LIB-01 | A scan with a web site's line on each page passes as a book that can be read | Such a page is a picture; a book of them is refused in words that say why | **fixed**: `test_pdf_pages` (a scan with a site's line on each page is pictures: one picture for each page, one for all, or in strips; text on drawn paper is no scan; a name's line on a scan goes nowhere). The two stamped scans gave 0 picture pages of 6, and now all 6. After a review, red before in `test_pdf_pages` (`Scans`): a scan with a white margin, one that fills only the part of the sheet that is seen, a picture for each printed line, a stamp that is different on each page, a long notice on each page, and letters that were turned into drawings are all known. Still so: when real words are printed over a different whole-page picture on each page, they are read, but the book is called scanned and read by a program |
| LIB-02 | A book with some pages of text and some of pictures says nothing about the second | Reads what it can, and names the pages it could not | **partly**, fixed on made pages: `test_pdf_pages` (a few real words over a picture are kept, and the page is named). The sentence names the pages that are only pictures, those where only a title could be read, and those whose letters say nothing. After a review, red before (`BrokenPages`): a page that is damaged is named, whether nothing, its first part, or only the bare words of it could be read. On real pages, red before: a page that is a picture with only the line of who drew it is named too (`Pictures`, a picture on half a page with only its caption). On the user's own books: 1 of 1 such page is named. Still not said: a picture on half a page with real text beside it |
| LIB-03 | Letters from a font's private range come out as wrong signs (seven books) | Mended where the shape is known, counted and said where not; never kept as if right | **partly**: `test_pdf_pages` (`Codes`, `Letters`). Four ways to keep letters under other codes are mended. On real pages, red before: two letters drawn as one shape without a code ("ti", "tt", "ft") are told from words everybody knows, and only inside a word; a shape that no word proves stays �, is counted, and its page is named. On the user's own books: in one book 984 of 1243 untold letters are told now, and the 259 left are titles in a font of small capitals; in another all 62 names stay broken, since its fonts carry no code, no name and no table for any letter, only shapes. To do: tell a letter from its shape |
| LIB-04 | One wide word over the gap mixes the columns of a long book | Columns from the lines themselves; the order holds | **fixed**: the text of each page is made of the lines as they are read, column by column. `test_pdf_kinds`: all 51 kinds in order (47 before), `very_long` with 8 places out of order in 84272 words where it had 7515, `spell_cards` 9 of 9 cards. `test_pdf_pages`: a table over the whole page is not cut into columns. After a review, red before (`Kept`): four and five columns, and two on a small card, are read one after the other After a second review, red before (`test_pdf_real_things`, herbs with a rarity): a short table without drawn lines, three to five rows under a paragraph, was cut down the middle as two columns of the page, and is one table now |
| LIB-05 | A word broken at a line's end stays broken | Joined, but a real hyphen stays | **fixed**: `test_pdf_pages` (words broken at a line's end are whole, and a real hyphen stays) and `very_long` of `test_pdf_kinds`. Found at the join: in the open 2014 rules document one drawn hyphen stands for four signs, and none of its spells of 1st level or higher was found for that (53 of 319). It is one hyphen now (`test_pdf_pages`: one drawn hyphen that stands for four signs, red before), and all 319 are there. The end of a word alone on the last line of a paragraph was lost, and is kept now (`Kept`, red before) |
| LIB-06 | A title is lost: before the first heading, over two columns, or taken for a running head | Every title is kept | **fixed**: `test_pdf_pages` (every title is kept) and seven kinds of `test_pdf_kinds` (`drop_caps`, `setting_only`, `not_dnd` and others). A title that stands at the head of most pages is still taken for a running head, but it is listed once under "Printed at the edge of the pages". After a review, red before (`Kept`): "Room 1" to "Room 8" at the heads of pages are titles and no running head, what stands at the edge is listed with its numbers, and the edge is that of the part of a page that is seen |
| LIB-07 | Letters printed sideways are dropped without a word | Read, or the page is named | needs a sample: passes on made pages (`test_pdf_pages`: words turned by 90, 270, 180 and 45 degrees; the kind `sideways_table`). Nobody here has a real page. Words along a curve come out as words, and letters printed as in a mirror are counted and their page is named (`Kept`, red before) |
| LIB-08 | A map page with a short title, and a filled-in form, lose their words | Kept | needs a sample: passes on made pages (`test_pdf_pages`: a map with a short title, a form with typed words; the kinds `adventure` and `character_sheet`). Boxes that are only ticked are not read. A note typed onto a page is read as well (`Kept`, red before) |
| LIB-09 | Words that no entry claims are lost in silence | Everything not claimed stands under "Not recognised" | **fixed**: `tools/pdf_rest.py` holds every line of the book against all entries, and what none has stands in the list of other parts. `test_pdf_kinds`: no word lost in all 51 kinds (27 before); `test_pdf_pages`: what no list has stands in the rest once, and an entry claims no line of a page far from it. In the open 2024 rules document (135471 longer words) the only words that come out fewer times than printed are the running foot, which is listed once, and ten others. After a review, red before: one broken link or comment cost its whole page without a word, and costs nothing now; a sheet with an odd size, or a font that is missing, loses no letter; very small print is read, and what nobody could see is counted and said (`BrokenPages`, `Kept`). A PDF with a page that has no size at all, or an impossible turn, still cannot be opened, and is refused as damaged. On real pages, red before (`test_pdf_looks`, a narrow space sign in a shaded cell): the words of a cell were glued and so stood in no file. On the user's own books: words in no file in the book concerned 46, before 125; over all 19 books 639 of 362897 after the join (468 before). The rise is one book, 391 where it had 143, and is the yardstick's own: its second reading cuts a word in two where two letters are one shape, and the reader has had those words whole since LIB-03, so the halves are looked for in vain |
| LIB-41 | A book of spells that names the level only in the title of the chapter ("Cantrips", "1st Level"), with the school alone beside each name and the spell's words on tinted paper, gives no spells, and its chapter titles pass as subclasses | Each spell has the level of its chapter; no chapter that names a level, no spell; a title that is a line of a spell heads no subclass | **fixed**: `test_pdf_spells` (`LevelOverTheChapter`, seven tests, red before). On the user's own books: 233 of 233 spells with the right page, before 0 of 233 with 16 wrong spells and 3 wrong subclasses. Open: a table of one spell that runs over two pages loses its end to "Not recognised" After a second review, red before (`LevelOverTheChapter`: the list runs on into a second line): the names of those who cast a spell, in a bracket that is still open at the line's end, are read to where it closes; the second line was lost from every file. On the user's own books: 233 of 233 spells still, and 15 lists of casters are whole or longer. The table over two pages is LIB-56 |
| LIB-43 | A part of a book set in larger type than the rest: every plain line passes as a title, so nothing is found there and wrong subclasses are | The size of the running words is taken page by page; the gaps between lines are measured by that size | **fixed**: `test_pdf_pages` (`AnotherBodySize`, red before). On the user's own books: 85 of 99 feats of such a part after the join, before 0 of 99; 4 wrong subclasses and 1 wrong rule are gone. The 14 left are of another form and belong to the finding of things |
| LIB-45 | Titles that are drawn as outlines of their letters, with no letter in the file: the text under two titles runs together under the wrong one, and nothing is said | A row of filled shapes larger than the running words, of different widths, at the edge of its column over a written line, is a title of letters nobody can tell: it parts what stands under it, is counted and its pages are named. Ornaments are no titles | **partly**: `test_pdf_pages` (`DrawnTitles`, red before). On the user's own books: 56 of 77 pages of the book concerned have such titles, 2877 letters, all said; 5 of 6 spells are found, under names of �; found over all kinds 12 of 119, before 7. To do: read the letters from their shapes; things and rules under an untold title After a second review, red before (`DrawnTitles`: a divider of unequal leaves): a row of leaves between two paragraphs passed as a title and cut a subclass into pieces. A drawn row is a title only when it is larger than the running words, begins where its column begins, has a written line under it, does not look the same from both ends, and is no drawing that stands in the book a second time. On the user's own books after that: 2741 letters said, found still 12 of 119. Still so: one uneven drawing at the edge of a column, larger than the words and only once in a book, would pass as a title |
| LIB-47 | Spells above 9th level are not read | Read up to 20th, where one of the eight schools stands beside the level; "12th-level" in a class feature is no spell | **fixed**: `test_pdf_spells` (`AboveNinth`, `OneLine`, red before). On the user's own books: 36 of 36 spells, before 6 of 36, and 1 wrong spell is gone. The app may not yet show a level above 9 |
| LIB-50 | A narrow font without a sign for the space: the words of a line are glued ("ArmorClass10") | The step between words is told from the gaps of the line itself | **fixed**: `test_pdf_pages` (`Kept`, a narrow font without space signs; letters set a little apart are one word; red before). On the user's own books: the glued lines of the stat blocks concerned are parted; after the join all 177 of 177 feats of that book are found (171 before). One small stat block inside a feat, hidden before in glued words, is now kept apart as a piece that reads like rules by its words alone |
| LIB-55 | In a table with every second row tinted, the name of a group of rows stands on a tinted cell of its own: it is taken into the heading, and the rows over and under it become one | The name of a group is a row of its own | **partly**: `test_pdf_looks` (the name of a group on a tinted cell of its own is a row, red before). On the user's own books: the rows of the lists concerned are whole now, and after the join 98 of 100 lists are filed as goods (LIB-40). A row that runs over two lines is still glued to its neighbour |

## Finding things

| No. | What goes wrong | What it should do | State |
|---|---|---|---|
| LIB-10 | A book with classes and creatures loses its creatures | Both are kept | **fixed**: `test_pdf_spells` (a book of classes, spells and creatures keeps all three) and the kind `rulebook` of `test_pdf_kinds`, both red before. The open 2024 rules document gave 0 monsters and now gives them all (LIB-12) |
| LIB-11 | Stat blocks set as a tight table (a name with a kind, armour with hits, attacks) are not seen | Each row is a creature, with what is missing named | **fixed**: on made pages `test_pdf_things` (`TightTables`), red before. Doors, walls and ships in such a table were filed as creatures, and are not now (`NotTaken`, red before). A table needs one sign more than a name, armour and hit points, so a list of people with only those three stays among the other parts. **On real pages now, fixed**: a real book sets each creature on two lines (name and numbers, then kind and hits) under a head of pairs such as NAME/TYPE, which the page takes for a running head; `test_pdf_real_things` (`TwoLinesEach`), red before. On the user's own books at first: 145 of 145, none false. A row whose cells are glued by the page is still read as it stands After a second review, red before (`TwoLinesEach`: one line each under a head of pairs): where each creature stood on ONE line under such a head, every two were glued into one with mixed numbers. Two lines are read as one creature only where the second stands set in under the first, most second lines say a size or a kind, and few names stand without a line under them; the head is known by what its cells name, in whatever words. On the user's own books now: 144 of 145, none false; the one left out has its second line at the edge like a first |
| LIB-12 | Stat blocks of the 2024 form (AC and HP on one line) | Read as well as the older form | **fixed**: `test_pdf_things` (`NewerStatBlocks`: all numbers on one line; a line that many pages begin with is no running head), both red before. Found at the join: "Con16" printed without a space lost a score in most of the 46 creatures of the open 2024 rules document that lacked one, and what a block says on one line was listed a second time; the saves and the initiative stand in the words of the block now (the scores of the newest form, red before). The document gives 330 creatures (323 at first). Eight still lack a score or two, most of them because the page holds hidden letters over the numbers, and `missing` says so. After a review, red before (`BesideTheName`, `NotTaken`): a third open rules book, which prints the challenge beside the name and no scores, gave 41 of its 63 creatures the name of their size and kind; all 64 have their own names now, with their numbers, and `missing` says "ability scores". A sentence with an armour class and hit points is no creature any more, and costs no subclass. The app refused creatures without scores; it keeps them now and says what is missing (`IntoTheApp`): 331 of the 332 of the open 2024 rules document, 323 before. The one refused has no fixed hit points |
| LIB-13 | Feats in bulk: only those with "Prerequisite" are found | Found by a title and its place, in both editions | **fixed**: the kinds `feats_2014` and `feats_2024` of `test_pdf_kinds`, and `test_pdf_things` (`FeatsAndFolk`), red before. The open 2024 rules document gives its 17 feats and no false one (17 and 2 false before). After a review, red before (`NotTaken`): feats under smaller titles after the last background or species were swallowed by it, and a chapter of "Talents" was half seen. The third open rules book gives 21, where it gave 5. On real pages: boons of a chapter of boons were not feats, and a feat among many whose text is short or names a class's sign was dropped; `test_pdf_real_things` (`Boons`), red before. On the user's own books, after the join with the part in larger type (LIB-43): 413 of 427 feats, 265 before, none false. The 14 missed stand at the end of that part and are of another form After a second review, red before (`Boons`): under the bare title "Boons" the thanks of a story were feats as soon as they spoke to "you"; there a boon is a feat only when it is named a boon or speaks in rules (a score, a die, a save, a speed, hit points), and "Epic Boons" stay as they were. What a feat asks, in a paragraph of its own with a bold label, is its prerequisite and no benefit: 56 of 56 on the user's own books, 0 before |
| LIB-14 | Species in bulk, and the 2024 form | Found; a feat that raises an ability is not a species | **fixed**: the kinds `species_with_subraces` and `species_with_lineages`, and `test_pdf_things` (`FeatsAndFolk`), red before. Both open rules documents give their 9 species (0 and 5 before). After a review, red before (`NotTaken`): a speed in metres is read, and a people described in a story is no species. On real pages: a people named in the plural over "... Traits" in the singular, two labels that the page set on one line, and "Race - Name" as a title; `test_pdf_real_things` (`Templates`), red before. On the user's own books: 211 of 228 species and 119 of 119 of their kinds (208 and 110 before). A template (LIB-48) is filed with them |
| LIB-15 | Backgrounds have no reader at all | Read in both editions, also beside feats | **fixed**: the kinds `backgrounds_2014` and `backgrounds_2024`, and `test_pdf_things` (`FeatsAndFolk`), red before. The open rules documents give 4 of 4 and 1 of 1. After a review, red before (`NotTaken`): the people of a story, and heroes ready to play, are no backgrounds. On real pages: "the challenge" and "armor class" as words of a sentence made a background pass for a class; `test_pdf_real_things` (`Backgrounds`), red before. On the user's own books: 40 of 40 (32 before) After a second review, red before (`Backgrounds`: a label of proficiencies ends the field before it): "... Proficiencies:" is a label whatever stands before it. On the user's own books: the languages of 5 of 6 backgrounds of one book, 2 before; the sixth names none |
| LIB-16 | A small PDF that is one whole class | Read as a class with its table, under its own name | **partly**: `test_pdf_things` (`WholeClass`), red before: a class alone in its PDF was a subclass, or lost its table. Hit die, saving throws and the table of levels are read out as well. Chapters about classes are no class any more. With real pages, red before in `test_pdf_classes` (`OneClassBooks`): a class whose table of levels is a picture is a class all the same, under the name its own pages say ("As a ..., you gain the following class features"), though its hit die was copied from another class; its titles "Hit Points" and "Spellcasting" are no subclasses. Titles that are levels ("Level Two") over the features of one hero are no subclasses, and the sentence says what the file is. On the user's own books: 1 of 2 classes, with 13 of 13 of its features; 9 of 9 false subclasses are gone. Not done: the second file names its class and its subclass only inside sentences, and nothing of it is filed After a second review, red before (`test_pdf_classes`, `TableOfLevels`): a class whose own table runs to the 30th level lost the whole table, and keeps it; only a table that begins above the 20th is none of a class. The table that names the features comes before a longer one of spell slots (see LIB-57) |
| LIB-17 | Growing cantrips and weapon tiers pass as subclasses | Not a subclass; the steps stay with the spell or thing | **fixed** for weapons and other things: `test_pdf_things` (`Grows`: steps with names of their own), red before. A growing cantrip was never a subclass on the made pages, before or now, so that half needs a sample. The levels of a companion right after its stat block were a subclass, and are not now (`NotTaken`, red before); they stand among the other parts. With a real page, red before in `test_pdf_classes` (`OneClassBooks`): a spell that the spell reader has whole is no subclass, though the line of its level looks like a title with a level. On the user's own books: 3 of 3 such false subclasses are gone. The growing things of LIB-18 are no subclasses on real pages either; the growing cantrip still needs a sample |
| LIB-18 | A thing that grows by tier becomes several things, or one without its steps | One thing with its steps | **fixed** on made pages: `test_pdf_things` (`Grows`: steps by level, by state, and one name with several rarities), red before. Things of any kind with a rarity are read ("Mask, rare"), and "Ring, Rare Metals and" in a sentence is none (`NotTaken`, red before). **On real pages now, fixed**: a thing whose line says only "Requires Attunement", with its steps marked by a rarity or a level ("Rare (Level 5):"), is one thing with its steps; `test_pdf_real_things` (`GrowsInTiers`), red before. On the user's own books: 84 of 84 (0 before) After a second review, red before (`GrowsInTiers`: tiers in other words): a tier was known only in two forms of words. It is any short label before a colon that is a rarity or holds one in brackets, with a level or a name of its own on either side |
| LIB-19 | Shop lists, prices, materials, poisons and tools in tables | Read as tables of goods with a price where one is printed | **partly**: `test_pdf_things` (`Goods`), red before. After a review, red before (`NotTaken`): the armour of the open 2024 rules document, whose table has a line over each group, and the trade goods, services and costs of living of the 2014 one were missing. Both give 12 lists now, with their prices. What a treasure holds is not listed as for sale. Still wrong: in a table with small headings inside, the things after a group's last row keep its name as their kind ("Bread" under "Ale"). A table whose head is glued to its first group, a column of what a shop buys at, and lists of the same name in many shops are read (LIB-40) |
| LIB-20 | Another game's pages (D&D 3.5, Old School Essentials) are filed as fifth edition | Known for what they are, said so, and not filed unless the user says to | needs a sample. **Passes on made pages** of both games: `test_pdf_things` (`OtherGames`, `OnTheShelf`, `OverHttp`), red before. None of nine real fifth edition books is taken for another game. "Read it as fifth edition" is the user's last word, and it is kept |
| LIB-21 | The same book twice under two names | Said, and not filed twice | **fixed**: `test_pdf_things` (`TheSameBook`, `OnTheShelf`), red before. The second file stays on the shelf, its contents are not listed twice, and "File it all the same" lists them after all. Two copies that were both filed before this stay as they are |
| LIB-22 | Spells: the spell pages and the class pages use one reader | All 53 spells of the two example books after the join | **fixed**: 33 of 53 after the bare join, 53 of 53 now. `test_pdf_looks` (a drawn piece of a letter is no dot; paper written once for each page is no scan) and `test_pdf_spells` (`Drawn`: a table in two halves, and the name of the part on higher slots), all red before. The third open rules book counts its spells in rings ("3rd-Ring"): 62 were found, 8 of them with that line for a name. It gives 151 now, each with its own name (`BesideTheName`, red before) |
| LIB-23 | A book's own rules (optional, variant, a new score) are passed over | Listed as rules the book brings; nothing is switched on | **partly**, fixed on made pages: `test_pdf_things` (`OwnRules`), red before. Two open books give 3 rules with "Optional" or "Variant" in the title. A rule that does not say it is one is not found. Needs a sample of a book with a new score. A story under the title "New Rules" is no rule: it must speak to a player or name a die, a DC or a score (`NotTaken`, red before). On real pages, **partly**: under a chapter of new rules each part is a rule (`test_pdf_real_things`, `RulesOfTheBook`, red before). On the user's own books the yardstick, which matches rules loosely, shows 13 of 94 (8 before). A rule under a plain title in a book of other things is not found: nothing in its setting tells it from a story, and a wrong find is worse After a second review, red before (`RulesOfTheBook`): the title of a chapter of rules was known by a list of its second words. It is a title made only of words for rules and for what was done to them (new, changed, clarified, rulings, errata), and its parts are rules only when most of them speak in rules; a chapter of that name that tells a story brings none |
| LIB-40 | A book of shops: each shop has its tables of stock with what it sells and buys at, and a list that describes the things with a rarity | The stock is lists of goods under the shop's name; a thing with a rarity is a magic item with its price | **partly**: `test_pdf_real_things` (`Shops`, eight tests), red before. On the user's own books: 98 of 100 lists, 89 of 89 sampled goods and 90 of 120 sampled magic items (0 of all three before), none false. A thing of the list counts only when its name stands in a table of the same shop. Not done: the shops themselves are places, and there is no file for a place; rows that the page glues into one cell are left out, not mended (LIB-55) After a second review, red before (`Shops`: herbs with a rarity; a column of prices is known by its coins): every table with a column of rarities became magic items with no text. Its rows are magic items only where the table says of each what it does; a rarity alone stays a column of the list of goods. The first group is taken out of the head cell after any name of a column of goods, and a column of prices is known by its coins, whatever stands over it. On the user's own books unchanged: 98 of 100 lists, 89 of 89 goods, 90 of 120 magic items |
| LIB-48 | A template laid over a creature (its title carries the word "template", often in brackets with how it is come by) with its small table of levels passes as a whole class | Filed with the species, marked as a template, and no class | **fixed**: `test_pdf_real_things` (`Templates`), red before. They are taken before the classes are read. On the user's own books: 13 of 13 (0 before), and the 6 classes wrongly made of them are gone After a second review, red before (`Templates`): a template for the foes of a Dungeon Master was filed as a species to play. A template is filed only when its traits speak to whoever plays it or it has a table of levels; the word is read after the name, before it and in brackets. On the user's own books still 13 of 13 |
| LIB-49 | A creature whose name stands on two lines, or whose line of size and kind is long, is filed a second time under half its name | Once, under its whole name | **fixed** for books where most creatures are found whole: those known only by their words are kept only when none of the whole ones is the same. On the user's own books: 400 of 400, none false (389 and 11 false before). No made page shows it red: the fault needs both readers to disagree on one block, and the made pages do not. Needs such a page |
| LIB-54 | A book in which nothing is found says so in words that fit no reader | The sentence says that there is text, what was looked for, and that the words are kept | **fixed**: `test_pdf_real_things` (`NothingFound`), red before |
| LIB-53 | A cut-out of an adventure (cover, contents, foreword and the opening of one chapter, scanned) is not known as one | The sentence says that it is part of an adventure, and that its contents name chapters the file does not hold | **to do**. On the user's own books: 0 of 12 parts and rules; the file is rightly called a scan |
| LIB-52 | A stat block that goes on in the next column, or under an "Actions" bar: the creature is found with its numbers right, but its actions, spells and legendary actions lie among the parts not recognised | The second column and what stands under the bar belong to the creature above | **fixed** for the ways of setting that the books showed: `test_pdf_blocks` (`OverTheColumn`), red before. The parts of a block are put together before it is read (`tools/pdf_blocks.py`): a name at the foot of an upper band over its line of kind, a block that goes on under the page's own text, a mark before each label, a title of actions in the maker's own words or with its first letter apart. **Not**: two blocks side by side of which each has its second half in a column further on; a scan whose titles are misread. At the head of a page the title of the actions, the line of kind and the armour class are the block's own and not the page's name, also where they stand there on page after page (red before). On the user's own open books: creatures without actions 413 of 1382 before, 97 of 1439 after; some of these print none |
| LIB-56 | A table whose cells run over two lines, or that goes on over a page: rows are doubled, cut after their first line or missing, and in a shop's table the name of a group is glued into the row above, so things lose their price | One table, each row whole, each group a row of its own | **to do**. On the user's own books: one spell's table of twenty rows over three pages is filed broken; 29 of 806 magic things of the shops have no price (see also LIB-55). Counted again on the user's own open books and not worked on: a heading said again over the page in 1 book, wrapped cells in 3 books (15 tables) |
| LIB-57 | The record of a class holds a table of spell slots as its table of levels and no list of features, where the class's own table came off the page as text and not as a table | The class's own table, and its text cut into features at their titles, as is done for a subclass | **partly**: `test_pdf_options` (`ClassItself`), red before: a class keeps its features, each with its level and its text; a class whose table is a picture is found by "you gain the following class features"; a first column "Lv" counts levels; a table with a heading of two lines is read. Where both are tables, the one that names the features is taken (`test_pdf_classes`, `TableOfLevels`). **To do**: a table in two halves, and one that came as text |
| LIB-58 | Lists of spells by level, set side by side next to a feature: they are glued to the feature, a heading such as "7th Level" is lost, and a table of slots whose first column is the level passes as a table to roll on | A list of spells by level of its own; a table of levels is no roll table | **partly**: `test_pdf_options` (`ClassItself`, red before): a list with a title for each level, under the class's name, is in the class's record by level. A level whose names run into one another is left out of the record and named there. **To do**: lists in two columns that are read across After a review: where names of spells run into a feature or cannot be told by level, the list is left out and the report names it with its page (`test_pdf_mistaken`, `SpellLists`, red before); names one under the other below a title for each level are read (`test_pdf_mistaken`, red before) |

## Classes, on the user's own books

Nineteen of the user's own books were read and held against answer keys. These are the weak spots of the class reader that they showed.

| No. | What goes wrong | What it should do | State |
|---|---|---|---|
| LIB-42 | A file that only lists the names of subclasses, each with the book it is printed in, is said to have "no titles with levels" | No empty subclasses, and a sentence that says what the file is | **fixed**: `test_pdf_classes` (`OneClassBooks`: a list of names is said to be one), red before. On the user's own books: 1 of 1, with the number of names said. No subclass is made of a bare name, as before |
| LIB-44 | Pages that carry a known class on past its 20th level: nothing is found, the last feature of a page becomes a subclass, and a table of parties of levels 21 to 30 becomes a whole class | The features are filed with the class they belong to, each with its level; no class and no subclass is made | **fixed**: `test_pdf_classes` (`OneClassBooks`: pages that carry a class on past its last level), red before. Each feature is a class option of its class, with its level and the title of its page; the table of the page is one more, under the page's title. On the user's own books: 56 of 56 named features, 3 of 3 false subclasses and 1 of 1 false class gone. The 13 pages are not filed as classes: they have no hit die and five levels. **Not done**: the choices printed inside such a feature (4 on the user's own books) stay in its text. The answer keys file those 13 pages as classes, so the yardstick shows 0 of 13 classes there, and it counts 40 of these class options as not in the key: the 13 tables, and features that every such page repeats |
| LIB-46 | The things a class lets its heroes choose, in a list of their own with "Prerequisite" lines, are no class options; one such list became a subclass with 37 features | Each is a class option of its class; an option that builds on another names it | **partly**: `test_pdf_classes` (`OneClassBooks`: options in two ranks, a list whose entries ask for something), red before. A list the class speaks of, whose entries ask for something, is read as a list though its title is none of the usual words and though it is set as large as the class's own title; "Base Trick, Prerequisite: ..." is a condition too; an option under another, with the first as its prerequisite, is one of its own. On the user's own books: 81 of 111, and 1 of 1 false subclass gone. **To do**: the 30 choices that are bold names inside a feature ("You can choose from the following") stay in the text of their feature |
| LIB-51 | In a book of one class: subclasses named "X Subclass", their class empty or guessed from words though the book's own class was found, a table's title set larger than the subclass titles ends one subclass and swallows the next two, and the class stands under the first line of the title page | The name without the word, the book's own class as the owner, and the class under its own name | **fixed**: `test_pdf_classes` (`OneClassBooks`: titles that end in "Subclass", a class named by its own title and a table set larger than a subclass), red before. "Subclasses" as large as the class's title is part of the class. On the user's own books: 3 of 3 names, 5 of 5 owners, 2 of 2 missed subclasses found, 1 of 1 false one gone, 1 of 1 class name |
| LIB-60 | What a class lets its heroes choose (marks, invocations, styles, maneuvers) lies inside the text of a feature, or nowhere, and is no entry | Each is a class option, with the feature or the list it is in, its class and its subclass; the feature keeps its whole text | **partly**: `test_pdf_options` (`Options`), red before: small titles under a feature that says one is chosen, names in bold that open their paragraphs or stand in a list with dots, lists of their own whose name says the class, titles with what each costs (these used to end the subclass they stand in). What is given or rolled for is no choice, and subclasses under "choose one" are none. Code: `tools/pdf_options.py`. **To do**: options whose names are glued into one paragraph. The next chapter, a licence at a book's end and the levels of a spell list are no choice either (red before) After a review, red before in `test_pdf_mistaken` (`Options`): a choice named like a word of the game ("Unarmored", "Cantrip Echo") is no longer refused, only whole titles are, and what is refused among choices is named in the report; a list called after a subclass is that subclass's |
| LIB-61 | "ACTIONS" in small capitals with a tall first letter is cut into "A" and "CTIONS": the creature has no actions | A tall letter that touches capitals of its own line opens no chapter | **fixed**: `test_pdf_set` (a bar in small capitals whose first letter is tall), red before. It was no sign in the file: the reader took the tall letter for a drop capital and put its own mark after it. Signs without a shape are dropped as well. Seen in 2 of the user's own books, and most of it in one |
| LIB-62 | The page's own name, its number or a credit is glued to the end of the last entry, where its words change from page to page | Told by its place: outside the frame that the text keeps to, at one height on three pages or more; and a thing's name printed again beside its picture | **fixed**: `test_pdf_set` (`Edges`), red before; whole sentences there are kept (`test_pdf_spells`). On the user's own books: over a hundred entries end where they end on the page, and no entry lost words of its own. A credit that stands beside each picture at another height stays with the text A foot line that many pages share no longer takes the last line of an attack with it (`test_pdf_mistaken`, `EndOfAnEntry`, red before) |
| LIB-63 | A subclass has the name of the file, of its table of spells, of the class or of "Optional Class Features" | The largest title over its features that names something; features that everybody of a class may take are options of the class, each with its level | **partly**: `test_pdf_options` (`Names`), red before. A name that no title on the page gives is still the file's After a review, red before in `test_pdf_mistaken`: the name is not the title of a table, not a line "A Sorcerer Subclass" under the name, not the running head; variants with titles of their own are apart |
| LIB-64 | A subclass right behind its own class has no class, or the class its words sound like | The class whose feature stands over it, whose name its words say, or whose table has its levels. A caption or the block of a companion among the features begins no new subclass | **partly**: `test_pdf_options` (`CutInTwo`, red before). The owner by chapter and table was checked on the open books and has no made page of its own |
| LIB-65 | What a background or a prize gives by level ("Benefits"), and a list of pages, is filed as a subclass | No subclass; the words stay with the parts that are not recognised, and the report says how many such runs there are and on which pages | **partly**: `test_pdf_options` (`NoSubclass`, red before). **To do**: they are said, and not filed as what they are The level of something else ("Curse Level 2"), a rule for whoever has a subclass and callings with three levels are no subclass either (`test_pdf_mistaken`, red before) |
| LIB-66 | Feats whose title carries no word of the kind: only a line "Prerequisite" that names a score, a skill or a spell, or the labels "Prerequisite" and "Benefit" under each. They are not found, or the ones without a prerequisite are left out from among the others | What only a feat asks for makes a feat; two labels, set alike under each title, make a list of them; a title among many feats, set just so, is one | **partly**: `test_pdf_folk` (`Feats`), red before. An invocation or a metamagic with a prerequisite is none. **To do**: feats in a book taken for an adventure, and titles no larger than the text. On the user's own open books 156 before, 576 after; 392 of the 420 added stand in one book After a review: words of the game in a name or a text ("item", "spell", "trait") no longer refuse a feat; only what is wholly another thing does. The pattern that a chapter shows is none (`test_pdf_mistaken`, `Feats`, red before) |
| LIB-67 | A catalogue of creatures and items with stories and hooks is judged an adventure: feats, species, backgrounds and rules are not looked for, and nobody is told | An adventure has places in order and words to read aloud; more than five things for each two of those make a catalogue. In a true adventure what its appendix holds for the players is found as well | **fixed**: `test_pdf_set` (`WhatItIs`), red before. On the user's own books: five are catalogues now, and seven stay adventures. One optional rule for a class, in a book that is a catalogue now, is filed as a subclass: wrong, and open After a review: a collection is known by how it names its heroes in any words, by its parts and hooks (`test_pdf_mistaken`, red before). The wrong subclass remains open |
| LIB-68 | A magic item whose line has the parts in another order is not found: price and weight between them, the rarity in brackets or after a full stop, a tier before it, the line under the tale of the thing | Found, with the same record as any other | **fixed**: `test_pdf_blocks` (`LinesOfItems`), red before. A sentence that begins with such words is still a sentence. **Not**: a scale of levels in place of a rarity, and a book that prints no line at all One item to a page with its name a little apart is found (`test_pdf_mistaken`, red before) |
| LIB-69 | A creature in another form of block is not found: people with numbers and no line of kind, vehicles, companions without a challenge, the short form with small titles over the numbers and names without a full stop | Found, and what the page does not say is named as missing | **fixed**: `test_pdf_blocks` (`OtherForms`), red before. Without a line of size and kind a block must have hit points under its armour class and the six scores, a challenge or an attack; a door in a sentence is none A gate with hit points and a damage threshold is a thing and no creature (`test_pdf_mistaken`, red before) |
| LIB-70 | A name of the text's own size, or one that stands under a small title ("Statistics", "Dormant Form"), is not seen as a name | The line of an item proves the name above it; a small title over the line of each thing gives way to the larger title over it, and the forms of one thing are its steps, also a form in the maker's own word beside those the game names | **partly**: `test_pdf_set` (`Titles`), red before. Done for magic items. Feats whose name has the text's size ("Prerequisite" under it) and names that come after their own text are to do |
| LIB-71 | "KilN WArDeN": capitals typed into a face of small capitals | Written as a name, where three titles of one style or more are so | **fixed**: `test_pdf_set` (capitals typed into small capitals; one name with a capital inside stays), red before |
| LIB-72 | Letters drawn as one that the file calls nothing, or that too few words prove | Told from the words that the same book writes in full; else marked | **partly**: `test_pdf_set` (`Letters`: a shape said to be nothing, a rare shape, a space of no room), red before. A shape no word of the book proves stays marked and counted, as LIB-03 says |
| LIB-73 | A saying in larger type under the facts of a spell is a row of titles | Lines that read like sentences are text, whatever their size | **fixed**, but not on a red test: the made page (`test_pdf_set`, a saying in larger type) was right before too and only holds it. Only one of the user's own books showed it; it stands as a rule of setting in general. A story larger than a stat block ends the block (`test_pdf_blocks`, `PrintedTwice`: red when the hands were joined) |
| LIB-74 | Spells left out: the first line goes on after the school ("for Wizard, ...", "/...", ", inspired by ...") | Level and school are read, a class is a class, and the rest is kept as a note | **partly**: `test_pdf_set` (what stands behind the school of a spell), red before. A rite without a level is no spell yet: one book only |
| LIB-75 | A people whose labels run on in the line, carry "(recommended)", stand in a box of their own, or are divided over "X Traits" and the kinds under it | One entry for the people, its kinds in it | **partly**: `test_pdf_folk` (`Folk`), red before. **To do**: a template laid over another people, and peoples in a book taken for an adventure A blessing or a gift that raises a score is no people; the line of a stat block over its skills is no background (`test_pdf_mistaken`, `NoFolk`, red before) |
| LIB-76 | The book's own rules are found only where the title says "variant" or "optional" | A title made of the words the game itself has for its rules (foraging, madness, falling, crafting), over a text that speaks in rules, is a rule; so is a condition defined where it stands | **partly**: `test_pdf_folk` (`Rules`), red before. What comes again under every land is a part of each and is not taken; it stays among the parts not recognised. **To do**: rules under a name the maker made up. A condition printed beside each creature that brings it is one rule After a review: the words that make a text a rule were a list fitted to some books; now a rule must say in one or two sentences who, what it takes and what comes of it (`test_pdf_mistaken`, `NoRules`, red before) |
| LIB-77 | Tables of goods without a heading row, with a column of die numbers, or as a list of points "Name (40 gp)" are not found; a table of weapons is glued to the table of armour before it | A price beside damage, weight or armour class makes a list; the names come first; a new title begins a new list | **partly**: `test_pdf_folk` (`Goods`), red before. **To do**: weapons told only in sentences Fines, tolls and bounties are no goods; a list that goes on overleaf is one (`test_pdf_mistaken`, red before) |
| LIB-78 | The end of a sentence, an attack or the line of size and kind is taken for the name of a creature | The name that stands over the block; without one, the words stay with the parts not recognised | **fixed**: `test_pdf_blocks` (`NamesOfCreatures`), red before |
| LIB-79 | A book with letters of its own and one picture under each page is called a scan | A page whose fonts were cut out for it is typeset | **fixed**: `test_pdf_set` (a picture of its own under each page), red before |
| LIB-80 | Nothing found, and not said what the file is | A sheet of names is called a list | **partly**: `test_pdf_set` (a sheet to tick spells off), red before. A web page printed to a file, and lists of prices without a table, are not named yet |
| LIB-81 | In a small PDF of one class "Hit Points" and "Proficiencies" are subclasses, and titles such as "1st Level: Spellcasting" are names | They are parts of the class; the feature is "Spellcasting", at level 1 | **partly**: `test_pdf_options` (`NoSubclass`, `ClassItself`), red before. **To do**: a sheet of one hero set by levels is found as nothing, and the report says so |
| LIB-82 | Words stay glued in a narrow font because of the small noise in the numbers of the file | The noise is no air between letters | **fixed**: `test_pdf_set` (the small noise of a file's numbers), red before. Goes on from LIB-50. Seen in 2 of the user's own books |
| LIB-83 | What a book prints twice, where it is met and again at the back, is filed twice | Filed once, and `also` names the other pages | **fixed**: `test_pdf_blocks` (`PrintedTwice`), red before. Only under one name, with the same numbers and the same words but for a slip. Rules too. The app does not show `also` yet After a review: compared word by word. Two entries of one name are one only where all but slips is the same; one number or one kind of damage more makes two (`test_pdf_mistaken`, `Twins`, red before) |
| LIB-84 | "light- weight": the hyphen of a line's end is left in cells and in text put together later | One word, where the book writes it so elsewhere; "2nd- and 3rd-level" stays | **fixed**: `test_pdf_set` (a word cut in a cell), red before |
| LIB-85 | A background is filed under "Backgrounds X", under the name of its maker, or under the title of the chapter | It has its own name; a line "By ..." is a credit | **partly**: `test_pdf_folk` (`Backgrounds`), red before. **To do**: backgrounds in forms not seen yet; only a handful were concerned |
| LIB-86 | A note in slanted handwriting beside the text runs into the entries, or passes as titles | It is left out of the entries and kept with what is not recognised | **fixed**: `test_pdf_mistaken` (a note written askew over the page), red before |
| LIB-87 | The name of a feature stands plain over the line "3rd-level X feature": the feature is called "Level 3 feature", and the plain heading of the next list is glued into the text. A large first letter that stands off is a word ("M arsh") | The line over the level is the name, and other lines set just so are titles; the letter belongs to its word where the book writes it whole elsewhere | **fixed**: `test_pdf_mistaken` (`Subclasses`, `Options` and `Said`), red before. A feature without any name is still called by its level, and the report counts them |
| LIB-88 | The first row of a table of armour or goods is taken for its heading, or the heading is drawn and not written | A row with a price is no heading | **partly**: `test_pdf_mistaken` (`NoWares`), red before. **To do**: a table whose first ware stands above its drawn part loses that ware to the parts not recognised |
| LIB-89 | A column is cut off by the edge of the paper: its first letters pass as features | Nothing is made of it, and the report names the page | **fixed**: `test_pdf_mistaken` (a column that runs off the paper), red before. What the file does not hold cannot be read |
| LIB-90 | The large first letter of a text is a drawing, and the text begins "eeds grow" | The report says how many texts begin so | **partly**: `test_pdf_mistaken` (first letters that are drawings). The letter is not guessed |
| LIB-91 | A subclass whose name and story stand on lines set in two ways has half a name, or loses its introduction | The whole name, with the story under it | **fixed**: `test_pdf_mistaken`, red before |
| LIB-92 | A list on the right has its dots a little out to the left: they pass for a column of their own, and the rows of both columns are read across | The dots belong to their column | **fixed**: `test_pdf_mistaken` (the dots of a list stand at the edge of their column), red before |
| LIB-93 | An entry runs on into what follows it: the next area of an adventure in small capitals, the text after a box | It ends with its box, or at the next title however that is written | **partly**: `test_pdf_mistaken` (`EndOfAnEntry`), red before. The report names entries of more than two pages. **To do**: a rule that has no title after it still runs on |
| LIB-94 | The last choice of a list keeps the sentence that is said of all of them, or the credits of the page | It ends before them; the feature keeps the sentence | **fixed**: `test_pdf_mistaken` (`Options`), red before |
| LIB-95 | Nothing is said of how much is in no entry | The report says about how many of a hundred words, where it is over a third | **fixed**: `test_pdf_mistaken` (`Said`), red before |
| LIB-96 | In a book of many subclasses, features of the class are filed as a subclass with the name of the file | They are options of the class | **fixed**: `test_pdf_mistaken` (`NamedForTheBook`), red before |
| LIB-97 | A rule for the subclasses of a whole class is filed as a subclass of its own | It is told as a run of features that belongs to no class | **fixed**: `test_pdf_mistaken`, red before |
| LIB-98 | A scan spells "Actions" wrong, and the creature has none; other names are misread and nobody is told | A title of that shape over attacks is "Actions"; the report counts the names that look misread | **partly**: `test_pdf_mistaken`, red before. The names themselves are not mended |
| LIB-99 | The last line of a block at the foot of a page is taken for the foot that many pages share | A line that goes on with an attack stays | **fixed**: `test_pdf_mistaken`, red before |
| LIB-100 | A book of rules whose chapters are called "Part 1" and which has a page of hooks is judged an adventure, and its goods, subclasses, spells and features are not looked for; each of its titles is a part of a story | What a book mostly is closes no list: every reader reads every book. Each chapter is judged by how it speaks (what "you can" do and at which level, or what stands in the room and what happens when the characters come in), and a chapter of rules is no part | **fixed**: `test_pdf_places` (`WhatABookIs`), red before |
| LIB-101 | An adventure that does not call itself one, a book of cities, of shops or of places in one numbered paragraph each has no parts | Chapters of places are a list of their own (`sections.json`, and `places` in the report beside `adventure`). The shelf and the Deck offer "Open its places", and only the creatures and things that stand in them come along | **partly**: `test_pdf_places` and `test_v361_adventure` (the places of a book of rules), red before. A collection of creatures or things keeps only long chapters of places, so the few parts of one such book are still not found. Advice on how a game is led speaks nearly as an adventure does: some of its chapters pass as places |
| LIB-102 | "Prerequisite: 3rd-level Marsh Oath feature" over each feature of a subclass makes them options that somebody chooses | It is the line of the level, as without the first word | **fixed**: `test_pdf_places` (`NamesAndLevels`), red before. A choice asks with a comma or without the word "feature", and stays one |
| LIB-103 | Titles that are drawn, or whose letters say nothing, are given as names of nothing but \ufffd | No such name is shown. The thing is called by what it is and its page ("Spell on page 12 (name not readable)"), the signs stay in a field `marks`, and the sentence names the pages | **fixed**: `test_pdf_places`, red before. The names themselves are **to do**: the app ships nothing that reads a picture, so it needs a new package, or the user's word |
| LIB-104 | In a book read as an adventure a creature is left out whose block only its words give | Kept, where all of its numbers are there | **fixed**: on the open books 16 more creatures in one adventure and none lost. It has no made page of its own |

## On nineteen real books

Nineteen of the user's own books, 1190 pages, were read and held against answer keys that
two readers made apart from each other. Nothing of the books stands here: they are named
A to S, and only counts are given. "Before" is the reader as it stood when LIB-01 to LIB-24
were done; "after" is the reader with the pages, the things and the classes mended and joined.

| | Before | After | After the second review |
|---|---|---|---|
| Found, of 2806 entries of the keys that are scored | 1145 | 2259 | 2258 |
| Of those, under a name that is not clean | 67 | 67 | 67 |
| Entries that no key holds | 55 | 42 | 42 |
| Wrong classes and subclasses among them | 23 | 0 | 0 |
| Words in no file, of 362897 | 468 | 639 (see LIB-09: the rise is the yardstick's own) | 638 |
| Books read without a failure | 19 | 19 | 19 |
| Seconds for all, slowest book, highest memory | 357, 87, 442 MB | 389, 84, 442 MB | 340, 86, 442 MB |

The last column is the reader after outside reviewers had proved wrong finds on made pages (a divider
taken for a title, two creatures glued into one, herbs filed as magic items, a story's thanks as feats,
a Dungeon Master's template as a species) and those were mended. It finds one entry fewer, on purpose:
a creature of book F whose second line stands at the edge like a first line is left out, not guessed.

**What these counts do not say.** A second review showed that the yardstick counts an entry as found
when an entry of that name exists: it does not look at the text or the numbers of the entry. With every
record emptied of its text the count stays the same in five of six books. "Words in no file" counts a
word as kept when it stands anywhere in any file of the book, so it cannot see a line that was lost while
its words occur elsewhere; measured by runs of four words in the order of the page, between 2 and 9 of
100 are not kept in order (an upper bound, since cells of a table read in another order count too).
Where the key is a sample, wrong finds among the rest cannot show, and 12 of the 90 sampled magic items
are matched on another page than the key's. So 2258 of 2806 is a count of names, not of whole and right
entries. What was compared with the pages by hand: numbers of creatures whose block is read whole agree
(101 of 101), levels, schools and casting times of spells agree (98 of 98 and 36 of 36), prices and
rarities of the shops agree (744 of 744 that could be located). What is lost or misfiled is LIB-52,
LIB-56, LIB-57 and LIB-58. To do for the yardstick: compare fields, the end of each entry's text, and
runs of words page by page.

The keys count 3750 entries; three kinds are keyed by samples, which leaves 2806 to score.
Of the 42 entries that no key holds, 40 are class options of book S (LIB-44), one is a rule
and one a spell under a title of drawn letters (LIB-45).

| Book | Pages | Found before | Found after | No key, before | No key, after | What still stands open |
|---|---|---|---|---|---|---|
| A | 3 | 0 of 2 | 0 of 2 | 7 | 0 | LIB-16: class and subclass are named only in sentences |
| B | 4 | 0 of 109 | 0 of 109 | 0 | 0 | Nothing: a list of names, and the sentence says so (LIB-42). No empty subclasses are made |
| C | 2 | 1 of 1 | 1 of 1 | 0 | 0 | Nothing |
| D | 6 | 0 of 4 | 1 of 4 | 2 | 0 | LIB-46: choices inside a feature |
| E | 10 | 62 of 62 | 62 of 62 | 0 | 0 | LIB-03: every name has letters that cannot be told |
| F | 8 | 0 of 145 | 144 of 145 (145 before the second review) | 0 | 0 | One creature whose second line stands at the edge (LIB-11) |
| G | 30 | 7 of 49 | 48 of 49 | 2 | 0 | One rule (LIB-23), one feature of a subclass |
| H | 10 | 0 of 12 | 0 of 12 | 0 | 0 | LIB-53: a scan, and a cut-out of an adventure |
| I | 153 | 339 of 395 | 374 of 395 | 2 | 0 | LIB-14: 17 species without the usual labels |
| J | 97 | 0 of 234 | 233 of 234 | 19 | 0 | One rule (LIB-23) |
| K | 34 | 35 of 64 | 35 of 64 | 0 | 0 | LIB-02: stat blocks that are pictures; LIB-46; four species (LIB-14) |
| L | 33 | 171 of 187 | 177 of 187 | 0 | 0 | Small stat blocks inside feats |
| M | 77 | 7 of 119 | 12 of 119 | 0 | 1 | LIB-45: the titles are drawings, so goods and rules have no name |
| N | 33 | 0 of 86 | 84 of 86 | 0 | 0 | Two rules (LIB-23) |
| O | 14 | 5 of 60 | 49 of 60 | 0 | 0 | LIB-46: choices inside a feature |
| P | 334 | 392 of 505 | 488 of 505 | 16 | 0 | LIB-43: 14 feats of another form; rules |
| Q | 195 | 0 of 408 | 277 of 408 | 0 | 0 | LIB-40: the shops themselves, and magic things without a rarity |
| R | 95 | 110 of 120 | 116 of 120 | 0 | 0 | Four goods that stand in no list |
| S | 52 | 16 of 244 | 157 of 244 | 7 | 41 | LIB-44: pages past the 20th level are options, the key has them as classes; 33 choices and features inside them; LIB-23 |

By kind, over all nineteen:

| Kind | Found before | Found after | Of |
|---|---|---|---|
| Classes | 2 | 3 | 23 |
| Subclasses | 10 | 12 | 115 |
| Class options | 0 | 135 | 199 |
| Spells | 87 | 355 | 356 |
| Creatures | 391 | 546 (547 before the second review) | 567 |
| Feats | 265 | 413 | 427 |
| Species | 210 | 213 | 234 |
| Kinds of a species, and its side notes | 113 | 122 | 124 |
| Templates and their options | 10 | 28 | 28 |
| Backgrounds | 35 | 43 | 43 |
| Magic items | 11 | 185 | 215 |
| Lists of goods | 3 | 101 | 113 |
| Goods in those lists | 0 | 89 | 160 |
| Rules of the book | 8 | 13 | 94 |
| Parts of an adventure | 0 | 0 | 108 |

Of the 115 subclasses and 23 classes, 102 and 6 are the bare names of book B, of which none
is made on purpose, and 13 classes are the pages of book S (LIB-44).

What did not get worse: the 51 kinds of `test_pdf_kinds`, 181 of 181 subclasses of the class
book with class and page right, 53 of 53 spells of the two spell books, the PDF tests (273 then,
295 after the second review), and 29 of 29 of `split_pdf.py --selftest`.

The test pages hold no line of a real book: where a first version had kept a head row, a tag or a
sentence of a real page with a word changed, the pages were written anew in other words, which also
tries the rules on words they were not written for.

LIB-59 was not given out. LIB-28 to LIB-36 are about the app and stand
with their states in the plan of the branch that holds them, not here.

## On books it had not seen

The count on nineteen books above was taken on the books that the rules were written on. So the reader
was tried on 24 more of the user's own books, with answer keys, which nobody who wrote its rules had seen.
Only counts are given.

| | Before the last round | After the last round | Now |
|---|---|---|---|
| The 19 books the last round was written on, of 2806 | 1145 | 2258 | 2300 |
| The 24 books it had not seen, of 1018 | 592 | **592** | 668 |
| Entries of the 24 that no key holds | not noted | 68 | 3 |

**The last round doubled the score on its own books and moved nothing on the others.** Its rules fitted the
nineteen books and not the game. This round began the other way round: 93 open books without keys and the 24
were read, what goes wrong was sorted by cause (LIB-60 to LIB-85, with LIB-52 and LIB-56 to LIB-58), and a rule
was to stand only where three books by different makers need it, or where it is plainly true of the game's own form.
Two outside reviewers then looked for wrong finds and for lists fitted to single books; what they proved is mended or named under LIB-58 to LIB-99.

**668 is no score on unseen books.** The 24 were open to those who wrote this round's rules, so they are
seen now. Whether the rules carry over must be counted on a set that was kept from them:

| 18 books that nobody who wrote these rules had seen, read once | The reader as it was pushed | The round before | This round (version 9) |
|---|---|---|---|
| Entries found, of 1786 | 489 | 623 | **713** |
| Entries that no key holds | 41 | 137 | 617 |
| Features of classes and subclasses, of 685 | 411 | 420 | 413 |

**That is the result on unseen books, and it stays.** The rules carry over in part (class options from 0 to 141 of 423,
feats from 2 to 22 of 43), and the reader was worse in another part: one book of rules was judged an adventure and
fell from 128 entries to 39 with 481 false parts, and four books of places gave none of their 191 parts.

The causes were mended (LIB-100 to LIB-104, version 10), on the 93 open books and on made pages.
The 18 were then read once more. **They are no longer unseen**: their first result showed what to mend,
so the numbers below say that the causes are mended and nothing about new books.

| The same 18 books, seen by now | Version 9 | Version 10 |
|---|---|---|
| Entries found, of 1786 | 713 | 863 |
| Entries that no key holds | 617 | 563 |
| Features of classes and subclasses, of 685 | 413 | 450 |
| Parts of an adventure, of 280 | 51 | 197 |
| Things in lists of goods, of 160 | 15 | 97 |
| Subclasses, of 100 | 77 | 82 |
| Spells, of 169 | 161 | 94 |
| Magic items, of 260 | 136 | 113 |

- The book of rules has 134 of its entries again, and 13 parts where it had 481.
- Two books fall, from 92 to 0 and from 51 to 10. Their titles are drawings, and what counted as found had a name of nothing but
  \ufffd. All of these entries are still there with the same text, but under a stand-in name, which the key does not know. Hence the fall of spells and items.
- Of the 563 that no key holds, 427 are parts. A key names the chapters of a book, and the reader also gives the small titles under them.

On the other sets, version 9 and version 10: the 19 books 2300 and 2401 of 2806 (106 more parts, 5 spells less whose names are drawings;
entries that no key holds 42 and 516, 469 of them parts, 43 of these false in one book of advice), the 24 books 668 and 668 of 1018. On the 93 open books no entry
is lost, 16 creatures and one list of goods are new, 4670 parts are new in 20 books, and 7 entries have a stand-in name. Of 40 new finds
drawn by lot all 40 stand on their page with their words; 37 belong to a place or a story, 3 are front matter or a line of a list of pages.

Where the 76 came from, by kind:

| Kind, in the 24 books | After the last round | Now | Of |
|---|---|---|---|
| Class options | 22 | 78 | 97 |
| Feats | 109 | 119 | 120 |
| Spells | 233 | 242 | 469 |
| Subclasses | 24 | 25 | 26 |
| Creatures | 69 | 70 | 72 |
| Magic items | 118 | 119 | 151 |
| Classes | 4 | 4 | 4 |
| Backgrounds | 9 | 9 | 10 |
| Rules of the book | 2 | 2 | 41 |
| Goods in lists | 0 | 0 | 18 |
| Parts of an adventure | 2 | 0 | 7 |
| Species | 0 | 0 | 3 |

- 10 of the 24 books give more, 13 the same, 1 less. The gain is mostly one kind, class options (56 of 76).
- The one that gives less was called an adventure and is a catalogue: two parts of an adventure that its key
  has are gone, and with them 60 false ones. That is most of the fall from 68 to 3.
- Of the 350 still missed, 227 are spells. A list that names spells and says nothing of them is one of the
  reasons, and is not to be filed. Rules, goods and species did not move.
- As in the count above, an entry counts as found when one of its name exists. Its text and its numbers are not compared.

**On the 93 open books**, which have no key, 65 give something else than before, 28 the same:

| | Before | Now | Added | Lost |
|---|---|---|---|---|
| Classes | 23 | 25 | 2 | 1 |
| Subclasses | 600 | 557 | 37 | 79 |
| Class options | 87 | 850 | 563 | 27 |
| Features of subclasses | 3307 | 2998 | 77 | 148 |
| Feats | 156 | 592 | 432 | 0 |
| Species | 43 | 72 | 23 | 0 |
| Backgrounds | 55 | 57 | 6 | 4 |
| Spells | 1563 | 1563 | 10 | 0 |
| Magic items | 2013 | 2202 | 210 | 21 |
| Creatures | 1382 | 1439 | 156 | 48 |
| Lists of goods | 103 | 256 | 157 | 4 |
| Rules of the book | 44 | 71 | 27 | 0 |

"Added" counts entries whose name the book had nowhere before, and "Lost" those whose name it has nowhere now.
A name that was mended is in both. What moved to another kind, or is filed once and no longer twice, is in neither,
so the columns do not add up by themselves.

- The additions are uneven. 407 of the 432 feats stand in one book, 132 of the 157 lists of goods in two, and 222 of
  the 563 options in one. A sum over all books says little about the next one.
- **How many additions are right depends on what is asked.** An outside reviewer drew 120 of the run before this one:
  with the thing, its kind, its name, its owner and its whole text held against the page, 105 were right (87.5 percent);
  by thing, kind and name alone 115 (96 percent). The "44 of 45" that stood here asked only the second question and did not say so.
  After the mending, 79 were drawn by lot from this run, at most three of a book. By thing, kind and name 76 are right
  (96 percent); the three others are names that a scan misread. With owner and text 71 are right (90 percent): two people
  lack the lines about their looks and belongings, one text has lost its large first letter and has a caption at its end,
  one ends in the first word of the next title, one has a saying from the page beside it. The owner, the first and the last lines were compared,
  and not each word between. **The 95 of 100 that this round asked of itself are reached for what a thing is, and not for its whole text.**
- What was lost was gone through by name. The creatures had half a name, a line of an attack or a caption for one. The items are
  steps of one thing now. The features were benefits of heroes, headings of chapters, parts of a class, and boons of a
  curse with levels of its own; their words stay with the parts not recognised. Two ways to fight and one small rule of one subclass, with
  no level and no cost beside them, stand among those parts too now: that is a real loss, and the report does not name them.
- Two features of one name in one subclass are made one only when their text is the same as well. Before, a second one under
  the same name was dropped, though it said something else.

The reader's version is 9, so the library offers to read again what an older version read. What did not get worse: the 51 kinds of `test_pdf_kinds`; 181 of 181 subclasses of the class book with class
and page right; 53 of 53 spells of the two spell books; 29 of 29 of `split_pdf.py --selftest`. The PDF tests are 451.

## In the app

| No. | What goes wrong | What it should do | State |
|---|---|---|---|
| LIB-24 | A spell, a creature or a thing from a PDF is read a second time from its words: a spell loses classes and material, a creature its traits and experience | The reader's own record is used, and what the page did not give is shown | **fixed**. `test_pdf_things` (`IntoTheApp`), red before. A spell keeps its classes and material; a creature keeps its traits, saves and experience; a thing with several rarities was refused, and is kept. Where the reader has no record the text is still read, and it no longer loses those of a creature either. No test presses the button in a browser for a creature without scores |
| LIB-25 | No way to keep all spells of a book at once | One press, after the list has been shown | to do |
| LIB-26 | A book sent from the Deck or the Lobby has no "Balance them now" card | It has one the next time the DM is there | to do |
| LIB-27 | Eleven of the app's own rules spells carry their first paragraph as a duration | The paragraph is in the text again | to do |

## What the library asks of the rules themselves

Growing things, metals and materials, poisons, extra actions and environments, mutations,
scores of points, wealth by level, crews and vehicles: these are in the mechanics plan
(`docs/ACTION-PLAN-MECHANICS.md`), where each can be switched and adjusted by the DM.
