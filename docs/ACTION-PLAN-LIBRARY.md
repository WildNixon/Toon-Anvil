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
| LIB-01 | A scan with a web site's line on each page passes as a book that can be read | Such a page is a picture; a book of them is refused in words that say why | to do |
| LIB-02 | A book with some pages of text and some of pictures says nothing about the second | Reads what it can, and names the pages it could not | to do |
| LIB-03 | Letters from a font's private range come out as wrong signs (seven books) | Mended where the shape is known, counted and said where not; never kept as if right | to do |
| LIB-04 | One wide word over the gap mixes the columns of a long book | Columns from the lines themselves; the order holds | to do |
| LIB-05 | A word broken at a line's end stays broken | Joined, but a real hyphen stays | to do |
| LIB-06 | A title is lost: before the first heading, over two columns, or taken for a running head | Every title is kept | to do |
| LIB-07 | Letters printed sideways are dropped without a word | Read, or the page is named | to do |
| LIB-08 | A map page with a short title, and a filled-in form, lose their words | Kept | to do |
| LIB-09 | Words that no entry claims are lost in silence | Everything not claimed stands under "Not recognised" | to do |

## Finding things

| No. | What goes wrong | What it should do | State |
|---|---|---|---|
| LIB-10 | A book with classes and creatures loses its creatures | Both are kept | to do |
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
| LIB-22 | Spells: the spell pages and the class pages use one reader | All 53 spells of the two example books after the join | to do |
| LIB-23 | A book's own rules (optional, variant, a new score) are passed over | Listed as rules the book brings; nothing is switched on | to do |

## In the app

| No. | What goes wrong | What it should do | State |
|---|---|---|---|
| LIB-24 | A spell from a PDF is read a second time from its words, and loses classes and material | The reader's own record is used, and what the page did not give is shown | to do |
| LIB-25 | No way to keep all spells of a book at once | One press, after the list has been shown | to do |
| LIB-26 | A book sent from the Deck or the Lobby has no "Balance them now" card | It has one the next time the DM is there | **fixed**: `test_pdf_import` "any_screen", `test_balance` "new_is_asked_about", `test_big_books` "from_the_deck". The server forgets the news when it is restarted before the workshop is opened for the first time |
| LIB-27 | Eleven of the app's own rules spells carry their first paragraph as a duration | The paragraph is in the text again | **fixed**, in the list and in `tools/srd_convert.py`: `test_data` "head_holds", "right_under". It stood in the text already and is out of the duration. No other of the 339 has it. Reincarnate's table counts from 1 to 10: `test_data` "reincarnate" |
| LIB-28 | A feature that only gives Light, Knock or another spell no fight can play counts as measured, so a subclass is called balanced | Only a spell the simulator can play counts | **fixed**: `test_balance` "no_fight_can_play" |
| LIB-29 | A book that could not be read, or was removed again, is called "Split" | Only a book that was read and is still here is named | **fixed**: `test_pdf_import` "still_here", "while_the_inbox" |
| LIB-30 | "Measure balance & playstyle" breaks off for a subclass with no class of the app | It says "Choose the class first", and why | **fixed**: `test_balance` "class_first" |
| LIB-31 | A subclass whose number is left alone on purpose is told that no change helped, and that nothing was compared | It has its own part of the list, and the reason alone | **fixed**: `test_balance` "on_purpose" |
| LIB-32 | "Measure + auto-balance" compares a subclass of your own class with the saved ones only | With those on the bench and in its book too, as Balance all does | **fixed**: `test_balance` "class_of_your_own" |
| LIB-33 | A table that opens while a book is arriving: the sender, now a stranger, still files it and gets the whole answer | Asked again when it has arrived and before the answer | **fixed**: `test_big_books` "table_that_opens" |
| LIB-34 | A book moved to a part that has another of its name overwrites that PDF | It gets a "(2)", as an upload does | **fixed**: `test_big_books` "moved_to_another_part". A PDF lost that way before does not come back |
| LIB-35 | Who asks first uses up the news of a book, so another screen of the DM never hears | Each tab hears of it once | **fixed**: `test_pdf_import` "any_screen", `test_balance` "each_tab" |
| LIB-36 | Two servers on one folder fail each other's uploads and lose books from the list | One at a time changes the list | **fixed** on Linux: `test_big_books` "two_servers". The Windows half is not run. The same book sent to both at once is still read twice |

## What the library asks of the rules themselves

Growing things, metals and materials, poisons, extra actions and environments, mutations,
scores of points, wealth by level, crews and vehicles: these are in the mechanics plan
(`docs/ACTION-PLAN-MECHANICS.md`), where each can be switched and adjusted by the DM.
