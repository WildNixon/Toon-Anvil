# Book handoff: the PDF that Toon Anvil reads best

For whoever writes or lays out a book for the app, a person or an AI. Give them this page and the two samples beside it.
Written on 31 December 2026 against 3.26.0. The samples were also read with the reader of 3.28.0, which was not out yet, and it found the same.

| Sample | What it holds | What the app makes of it |
|---|---|---|
| [player-options.pdf](book-template/player-options.pdf) ([source](book-template/player-options.html)) | 5 subclasses, a whole class, species, background, feats, spells, items, gear, a monster, a rule | All of it found. Every subclass feature is live. Nothing in the four subclasses of the core classes is left unweighed |
| [campaign.pdf](book-template/campaign.pdf) ([source](book-template/campaign.html)) | An adventure with factions, places, quests, numbered rooms, a talk, stat blocks, a map | Found as an adventure for levels 2 to 4, with everything in its place |

The easiest way: copy a source file, put your own words in, open it in Chrome and print it to PDF. The samples show form, not strength. Their numbers are not tuned.

**Make two books.** One PDF for player options, one for the campaign. Both in one PDF is read too, but then every subclass and spell also stands among the chapters of your adventure.

## 1. "Live" and "measured" are two things

- **Live**: every sentence of a feature is done by the sheet, by a button, or by moving on the map. One sentence nobody can place, and the whole feature is not live.
- **Measured in a fight**: "Balance all" can play it and say whether it is too strong. This is for subclasses.
- **Measured in a talk**: "Balance all" says how many talks of 100 a hero wins with it and without. See part 4.

Since 3.29.0 the sheet does more than this page asks for. It makes a button, or a reminder, out of the words of many features that are not fully live, and the library counts one with a button as live. The sentences here are the ones that need no luck: every word of them is carried out.

A feature can be one and not the other. Teleporting is live and never weighed. A blast that hits everybody near you is weighed and never fully live.

## 2. The page

| Part | Do this | Why |
|---|---|---|
| File | Real text, made by a program. No scans, no text as pictures, no fonts turned into outlines | A scan has no letters to read |
| Language | English | The reader knows no other |
| Columns | One | Two were read as well, but two features of a sample subclass were lost |
| Text | 10.5 pt, a plain serif, 0.8 inch margins | |
| Titles | Bold sans: book 32, chapter 26, section 21, thing 17, feature 13.5 | Size alone says what stands inside what |
| **Smallest title** | **At least 1.2 times the text** | A smaller one at the top of three pages is taken for a running header, and its feature melts into the one before it. This happened to the first draft of the sample |
| Chapters | Each on a new page | |
| Tables | No grid lines. Grey behind every second row, wide gaps, a bold first row | With thin grid lines the whole class was not found, and the gear lists lost rows |
| Headers and footers | None, or only a page number | |

## 3. Player options: one form for each kind

| Kind | The lines it needs |
|---|---|
| Subclass | Name as a title. Under it *Fighter Subclass*. One or two lines of story, here and nowhere else. Then the features |
| Feature | `Level 3: Burning Edge` as a title, then only rules |
| Subclass spells | "You always have the listed spells prepared." and a table: Cleric Level, Spells |
| Whole class | A table "Core X Traits", a table "X Features" with all 20 levels, the features, its lists, then its subclasses |
| Species | Creature Type, Size, Speed, then each trait with its name in bold |
| Background | Ability Scores, Feat, Skill Proficiencies, Tool Proficiency, Equipment |
| Feat | *General Feat (Prerequisite: Level 4+)* or *Origin Feat*, then each benefit with its name in bold |
| Spell | *Level 3 Evocation (Sorcerer, Wizard)*, then Casting Time, Range, Components, Duration |
| Magic item | *Ring, Rare (Requires Attunement)*. One that grows has a small title for each step |
| Gear | A table with a Cost column |
| Monster | Size and type, Armor Class, Hit Points, Speed, the six scores, Challenge, then Actions |
| House rule | A title that begins with "Optional Rule:" |

## 4. Sentences that work

Each of these was tried on the app. Change the number, the damage type or the skill, and keep the rest word for word.

**Live, and measured in a fight**

- Once per turn when you hit a creature with a weapon attack, you can deal an extra 1d6 Fire damage to the target.
- When you hit a creature with a weapon attack, you can force it to make a Constitution saving throw (DC 8 + your Proficiency Bonus + your Strength modifier). On a failed save, it is stunned until the end of your next turn.
- Once per turn when you hit a creature with a weapon attack, the target must succeed on a Wisdom saving throw against your spell save DC or be frightened until the end of your next turn.
- When you hit a creature with an Unarmed Strike, you can spend 1 Focus Point to deal an extra 1d8 Fire damage to the target.
- As a Bonus Action, you regain Hit Points equal to 1d10 + your Fighter level.
- As a Bonus Action, you gain Temporary Hit Points equal to 1d8 + your Wisdom modifier.
- As a Bonus Action, you gain resistance to fire damage for 1 minute.
- You have Resistance to Fire damage. / You have Immunity to Fire damage.
- You are immune to the charmed and frightened conditions.
- Your weapon attacks score a Critical Hit on a roll of 19 or 20.
- You gain a +1 bonus to Armor Class. / You gain a +1 bonus to saving throws.
- You gain a +1 bonus to attack rolls and damage rolls with weapons.
- Your hit point maximum increases by an amount equal to your fighter level.
- While you aren't wearing armor, your base AC equals 13 + your Dexterity modifier.
- You can attack twice, instead of once, whenever you take the Attack action on your turn.
- You have advantage on initiative rolls. / You gain proficiency in Wisdom saving throws.

**How often**: add one of these at the end.

- You can use this feature twice, and you regain all expended uses when you finish a Long Rest.
- You can use this feature a number of times equal to your Proficiency Bonus, and you regain all expended uses when you finish a Long Rest.
- Once you use this feature, you can't use it again until you finish a Short or Long Rest.

**Live, but not measured in a fight**

- As a bonus action, you can teleport up to 30 feet to an unoccupied space you can see.
- Your speed increases by 10 feet. / You have a flying speed of 30 feet.
- You learn the Light cantrip.
- You gain proficiency with smith's tools.

**Live, and counts in a talk**

- You gain proficiency in the Persuasion and Insight skills.
- You have Advantage on Charisma (Persuasion) checks. / You have advantage on Charisma checks.
- You can add half your proficiency bonus to any ability check you make that doesn't already use your proficiency bonus.
- You gain proficiency in one of the following skills of your choice: Deception, Insight, or Persuasion. *Counts once the player has picked.*

### What a social ability is worth

The app has a simulation of its talks (`app/sim/social.js`). It plays a fresh hero against a neutral person, and a talk is won at Interest 4. Played on 31 December 2026, 20,000 talks for each number:

| Bonus of the hero | Wins | Wins with Advantage |
|---|---|---|
| +2 | 26% | 56% |
| +3 | 33% | 65% |
| +5 | 46% | 79% |
| +6 | 53% | 84% |
| +7 | 60% | 89% |
| +9 | 73% | 96% |
| +11 | 86% | 99% |

So each +1 is worth about 7 points, and Advantage 13 to 33. **Advantage on a whole skill, all day, is the strongest thing on this list.** Give it a cost, or a late level.

**"Balance all" says it for each subclass**, on a line of its own that begins "In talks". So does "Measure balance" on the bench. The same hero, at levels 5, 11 and 17, talks with the subclass and without it, and the line gives the wins in 100. Played on 31 December 2026 for a Fighter who gets the ability at level 3:

| Ability | Wins without | Wins with it |
|---|---|---|
| Proficiency in Insight | 22 | 31 |
| Proficiency in Intimidation | 22 | 33 |
| Half proficiency | 22 | 37 |
| Proficiency in Persuasion | 22 | 41 |
| Proficiency in Persuasion and Insight | 22 | 47 |
| Expertise in Persuasion, for one who is trained in it and in Insight | 47 | 71 |
| Advantage on Charisma (Persuasion) checks, for the same one | 47 | 75 |
| "When you make a Charisma (Persuasion) check, you gain a +2 bonus to the check.", for the same one | 47 | 55 |
| "... you can add 1d4 to the check.", for the same one | 47 | 61 |
| "... you can treat a roll of 9 or lower on the d20 as a 10.", for the same one | 47 | 66 |

These differ from the table above because a hero talks with several skills, and this ability helps only some of them. The hero also finds out first what moves the person, when that goes better.

What the line does not do: it changes no number of yours and is not part of the number of the fights. The last three are not "live" by the count of this page, but the phone adds them to the roll by itself. What the phone only offers for a tick, such as "Advantage on checks related to boats" or a bonus that costs a use, is named and not counted. So is a sentence the app cannot turn into a roll. "A lot" means more than one and a half times what training in Persuasion gives. That limit is a choice, and no table has tried it.

## 5. Sentences that do not work, and what to write instead

| Do not write | What happens | Instead |
|---|---|---|
| Story inside a feature | The feature is not live | Put it under the name of the subclass |
| "While raging, your attacks deal 1d6 more", "at night", "against fiends" | Not live. A limit nobody can check | Drop the limit, or make it cost a use |
| "The damage increases to 2d6 at 10th level" | Not live, and the damage is not read at all | A new feature at level 10 with its own damage |
| "Each creature in a 15-foot cone must make a save..." | Measured, never fully live | A save on a hit, or give them a spell for it |
| "One ally within 30 feet gains temporary hit points" | Measured, never fully live | Fine if you only want it measured |
| "You can use your reaction to reduce that damage by 2d8" | Measured, never fully live | Resistance, or temporary hit points |
| "You gain a +2 bonus to Persuasion checks" | The player has to tick it at each roll, and "In talks" does not count it | "When you make a Charisma (Persuasion) check, you gain a +2 bonus to the check." |
| "You can take the Hide action as a Bonus Action" | Not live | No wording found that works |
| "You have Darkvision" in a subclass | Not live | Give it to a species |
| Companions, crafting, "a cantrip of your choice", languages | Not live | No wording found that works |

**A whole class** is found and read whole, with its growing points and its lists. But three of its seven sample features are not live: the points that grow by a table, the list you choose from, and "you gain a subclass of your choice". No layout helps there. Its subclasses are measured by "Balance all" only after the class itself is saved in the app.

**Species, feats, backgrounds, items and monsters** are not in "Balance all", neither in fights nor in talks. Spells have a measure of their own, for damage and healing.

## 6. The campaign book

**Say what it is.** On the first page: "An adventure for four characters of levels 2 to 4." Then a chapter "Adventure Overview" with "Adventure Background" and "Adventure Hooks".

| Part | Do this | What the app makes of it |
|---|---|---|
| Chapters | "Chapter 1: Harrow Mere" | The tree of the World book |
| Rooms | A number each, through the whole book and never twice: "4. The Drowned Bell" | A page each |
| Read aloud | A box with a thin black frame, no title, **at least two lines long** | A box you can show the players. One line alone is taken for plain text |
| Aside for the DM | A grey box with a bold title | An aside |
| Factions | A section "Factions", a title for each. Say "It wants..." or "They plan to..." | A faction with its aim |
| Friends and rivals | One sentence with **exactly two** factions: "The Lantern Guild is a rival of the Reed Court." | A tie between them |
| Kind and size | Name their kind twice ("fey"). "A handful", "dozens" or "an army" | Who fights for them, and how strong |
| Places | A section "Locations", a title for each. Name the land: marsh, lake, hills | A region with its terrain |
| Quests | A section "Quests", a title for each. "The Lantern Guild asks... Reward: 100 gp." | A quest with its reward and who it helps |
| Tables | The name in bold right above, 12 pt | Found by its name |
| Monsters | All stat blocks in an appendix, or where they are met | The bestiary, for the DM alone |
| How many | "Three mere hounds sleep here" | Three of them in the prepared fight |
| Maps | A page with the map and only its title | "The map is on page 8". The picture itself does not come along |

**Links (3.28.0).** Write "area 4", "chapter 2", "appendix B", "the Silence the Bell section", "the Things in the Water table". All of these became links in the sample. A number used twice gives no link.

## 7. People and talks

- **A person comes along only with a stat block** called "Name, Kind": "Odile Tarn, Spy". The kind must be a monster of the app or of your book. "Merchant" is neither, "Spy", "Noble", "Priest", "Guard" and "Commoner" are.
- **Factions** come with their aims and their ties, as above.
- **A talk does not fill itself in.** The app has no reader for it. It comes as a page, and you copy it into "New talk". So write it in the order of that form:

| Line in the book | Where it goes |
|---|---|
| Talk: Passage to the Lock House (the title) | What it is about. Players see this |
| With | Who, up to three |
| What the party is after | The same |
| They say this at once | The first objection |
| Kept back until asked | The other objections, up to five |
| What moves them, with the way | On the person. Up to three |
| What puts them off, with the way | On the person. Up to three, and none by a way that also moves them |
| Interest and Patience | 0 to 5. The app begins with 2 and 3 |
| On a yes, on a no | For you |

The ways are Appeal, Bargain, Threaten, Deceive and Present evidence.
The app ticks what answers an objection by its words. "Danger" and "protect" are safety, "gold", "debt" and "price" are money, "secret" and "hide" are secrecy. Others are law, honour, family, faith, power, truth and duty.

## 8. Before you print, and after

- [ ] Can you mark a word in the PDF with the mouse? If not, it is a picture.
- [ ] No feature has story in it.
- [ ] Every feature has one level.
- [ ] The smallest title is 1.2 times the text.
- [ ] No table has grid lines.
- [ ] Every room number is there once.
- [ ] Every read-aloud box has two lines.
- [ ] Every person you talk to has a stat block with "Name, Kind".

Then put the PDF in the folder `inbox` and look at what was found:

```
python tools/split_pdf.py inbox/my-book.pdf
```

It says in one sentence what it found. Count it against your book. What it read goes to `library/extracted/`, which git leaves out.

Then open each subclass on Homebrew. A feature without a rule shows it there. The full count of live features, with the reason for each sentence that is not, is worked out by `app/homebrew/live.js` and has no screen of its own yet.

`tests/test_book_template.py` reads both samples and holds most of what this page says of them.
