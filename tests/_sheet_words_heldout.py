"""Ten invented characters, written before the reader in app/core/sheetwords.js was, to measure it by.

`sure` is what has to be filled in, `ask` what has to be asked with that as the likely answer,
`never` what must not be filled in, and `story` words that have to be in the hero's story.
"""

HELD_OUT = [
    ("two columns run together", """THE TAVERN CREW - character sheet
Name: Tovi Marrek          Player: Sam
Class: Cleric              Level: 5
Species: Dwarf             Background: Acolyte
Alignment: Neutral Good    XP: 6500

Strength      14  (+2)     Armor Class   18
Dexterity     10  (+0)     Hit Points    43
Constitution  16  (+3)     Speed         30 ft
Intelligence   8  (-1)     Initiative    +0
Wisdom        18  (+4)     Prof. Bonus   +3
Charisma      12  (+1)     Hit Dice      5d8

Skills: Insight, Religion, Medicine, Persuasion
Gear: Chain Mail, Shield, Mace, 2 Potions of Healing, 35 gp
Spells: Guidance, Sacred Flame, Bless, Cure Wounds, Spiritual Weapon
""", dict(sure=dict(name="Tovi Marrek", classes=[("cleric", 5)], species="dwarf", background="acolyte",
                    scores=dict(str=14, dex=10, con=16, int=8, wis=18, cha=12), hp=43, ac=18, speed=30,
                    skills=["insight", "medicine", "persuasion", "religion"], coins=dict(gp=35),
                    items={"Chain Mail": 1, "Shield": 1, "Mace": 1, "Potion of Healing": 2},
                    spells=["bless", "cure-wounds", "guidance", "sacred-flame", "spiritual-weapon"]))),

    ("a line of notes", """Lysa Fenwhistle, 8th-level gnome bard (College of Lore), criminal background.
STR 10 DEX 16 CON 14 INT 12 WIS 8 CHA 18, AC 14, 59 hp, speed 30.
Proficient in Performance, Persuasion, Deception, Stealth and Sleight of Hand, with expertise in Deception and Persuasion.
Carries a rapier, a lute, 50 feet of rope and 120 gold pieces.
Spells: Vicious Mockery, Healing Word, Invisibility, Hypnotic Pattern.
""", dict(sure=dict(name="Lysa Fenwhistle", classes=[("bard", 8)], subclass="college-of-lore", species="gnome", background="criminal",
                    scores=dict(str=10, dex=16, con=14, int=12, wis=8, cha=18), hp=59, ac=14, speed=30,
                    skills=["deception", "performance", "persuasion", "sleight of hand", "stealth"], expertise=["deception", "persuasion"],
                    coins=dict(gp=120), items={"Rapier": 1, "Rope": 1}, spells=["healing-word", "hypnotic-pattern", "invisibility", "vicious-mockery"]))),

    ("a stat block", """GRUNDA ASHMANTLE
Medium Humanoid (Orc), Chaotic Good

Armor Class 15 (chain shirt)
Hit Points 67 (7d12 + 21)
Speed 40 ft.

STR DEX CON INT WIS CHA
18 (+4) 14 (+2) 16 (+3) 8 (-1) 12 (+1) 10 (+0)

Saving Throws Str +7, Con +6
Skills Athletics +7, Intimidation +3, Survival +4
Senses Darkvision 120 ft., Passive Perception 11
Languages Common, Orc

Grunda is a 7th-level barbarian. She walks the Path of the Berserker.
Greataxe. Melee Attack Roll: +7, reach 5 ft. Hit: 10 (1d12 + 4) Slashing damage.
""", dict(sure=dict(name="Grunda Ashmantle", classes=[("barbarian", 7)], subclass="path-of-the-berserker", species="orc",
                    scores=dict(str=18, dex=14, con=16, int=8, wis=12, cha=10), hp=67, ac=15, speed=40,
                    skills=["athletics", "intimidation", "survival"]), missing=["background"])),

    ("told in the first person", """My name is Corvin Hale and I was born in the harbour quarter of Eastmere, the third son of a rope maker.
My father wanted me to follow him, but I had no patience for hemp. When the war came I signed on as a soldier and marched north for six years.
I am a human fighter, of the fifth level by now, and I lead with a longsword and a shield.
My sister is a wizard at the academy, and she still writes to me every winter.
In the snow at Harrow Pass I lost eleven friends in one night. I do not talk about it.
Someday I want to find the captain who left us there.
""", dict(sure=dict(name="Corvin Hale", classes=[("fighter", 5)], species="human"), ask=dict(background="soldier"),
          never=dict(classes=["wizard"]), story=["third son of a rope maker", "eleven friends in one night", "find the captain"], missing=["scores"])),

    ("one word to a line", """Character
Name
Ysolde
Brack
Class
Ranger
Level
4
Species
Goliath
Background
Soldier
Strength
12
Dexterity
17
Constitution
14
Intelligence
10
Wisdom
15
Charisma
8
Armor
Class
14
Hit
Points
36
Speed
35
""", dict(sure=dict(name="Ysolde Brack", classes=[("ranger", 4)], species="goliath", background="soldier",
                    scores=dict(str=12, dex=17, con=14, int=10, wis=15, cha=8), hp=36, ac=14, speed=35))),

    ("a small table with the modifiers first", """Pell Underbough / Halfling Rogue 3 (Thief) / Criminal
--------------------------------
        STR   DEX   CON   INT   WIS   CHA
mod     -1    +3    +1    +2    +0    +1
score    8    17    13    14    10    12
--------------------------------
AC: 14 | HP: 21/21 | Speed: 30 ft.
Skills
[x] Stealth +7
[x] Sleight of Hand +5
[x] Investigation +4
[x] Acrobatics +7
[ ] Perception +0
[ ] Athletics -1
[x] Deception +3
Equipment
- 2x Dagger
- Shortbow
- Arrows (20)
- Thieves' Tools
- Leather Armor
Coins: 15 gp, 8 sp, 3 cp
""", dict(sure=dict(name="Pell Underbough", classes=[("rogue", 3)], subclass="thief", species="halfling", background="criminal",
                    scores=dict(str=8, dex=17, con=13, int=14, wis=10, cha=12), hp=21, ac=14, speed=30,
                    skills=["acrobatics", "deception", "investigation", "sleight of hand", "stealth"], expertise=["acrobatics", "stealth"],
                    items={"Dagger": 2, "Shortbow": 1, "Arrow": 20, "Thieves' Tools": 1, "Leather Armor": 1}, coins=dict(gp=15, sp=8, cp=3)))),

    ("two classes in a biography", """Biography of Sister Amaranth Voss

Amaranth Voss (she/her) is a tiefling paladin 6 / warlock 2 who swore the Oath of Devotion on the steps of a burned chapel.
She grew up in a temple, scrubbing floors and copying prayers, until raiders came when she was twelve.
Her mentor, an old dwarf cleric named Hob, taught her to read. He died on page 40 of the parish chronicle, as she likes to say.
She has 68 hit points and an Armor Class of 18. She hates vampires and will never trust a sorcerer again.

Str 16, Dex 10, Con 14, Int 8, Wis 12, Cha 17
""", dict(sure=dict(name="Amaranth Voss", classes=[("paladin", 6), ("warlock", 2)], subclass="oath-of-devotion", species="tiefling",
                    scores=dict(str=16, dex=10, con=14, int=8, wis=12, cha=17), hp=68, ac=18),
          ask=dict(background="acolyte"), never=dict(classes=["cleric", "sorcerer"], species=["dwarf"]),
          story=["scrubbing floors", "burned chapel", "never trust a sorcerer again"])),

    ("a diary with hardly a fact", """14th of Highsun

They still call me Wren here, though nobody asks for the rest of the name. The library has been closed since the fire, and I miss it more than I miss my mother.
I spent nine years among those shelves, copying star charts for the old scholars, and I could tell you the weight of every book.
The elf who runs the ferry says he once was a druid. I did not believe him.
Tonight I cast Light on a pebble and read until the oil was gone. I have 3 silver pieces and a blanket.
""", dict(sure=dict(), ask=dict(background="sage"), never=dict(classes=["druid"], species=["elf"]),
          story=["closed since the fire", "The elf who runs the ferry", "read until the oil was gone"], missing=["class", "species", "scores"])),

    ("full names and a colon each", """Hero sheet for the Thursday game (3 March 2024, page 1 of 2)

Character name - Dask of the Red Mill
Race - Dragonborn
Class and level - Sorcerer 9
Subclass - Draconic Sorcery
Background - Sage
Str: 9
Dex: 14
Con: 15
Int: 13
Wis: 11
Cha: 20
Max HP: 65
AC: 15
Walking speed: 30 feet
Proficient skills: Arcana, History, Persuasion, Intimidation
Cantrips: Fire Bolt, Mage Hand, Prestidigitation, Light
1st level: Shield, Magic Missile
3rd level: Fireball, Haste
Damage: 1d10 fire, range 120 ft.
Money: 240 gp
""", dict(sure=dict(name="Dask of the Red Mill", classes=[("sorcerer", 9)], subclass="draconic-sorcery", species="dragonborn", background="sage",
                    scores=dict(str=9, dex=14, con=15, int=13, wis=11, cha=20), hp=65, ac=15, speed=30,
                    skills=["arcana", "history", "intimidation", "persuasion"], coins=dict(gp=240),
                    spells=["fire-bolt", "fireball", "haste", "light", "mage-hand", "magic-missile", "prestidigitation", "shield"]))),

    ("a pitch for the group", """Pitch: Old Matron Ingrith Stonebraid

Ingrith is an elderly dwarf druid who has reached level 10 without ever leaving her valley until this spring. Circle of the Land, of course.
She used to be a fighter in the king's guard, but that was sixty years ago and she does not swing a sword any more.
Her scores are Strength 10, Dexterity 12, Constitution 16, Intelligence 13, Wisdom 20 and Charisma 9. She has 83 hit points.
She is proficient in Nature, Animal Handling and Medicine.
Her grandson wants to become a rogue, and she blames the elves for that.
In her bag: a sickle, a herbalism kit, 10 rations and a waterskin.
""", dict(sure=dict(name="Ingrith Stonebraid", classes=[("druid", 10)], subclass="circle-of-the-land", species="dwarf",
                    scores=dict(str=10, dex=12, con=16, int=13, wis=20, cha=9), hp=83, skills=["animal handling", "medicine", "nature"],
                    items={"Sickle": 1, "Herbalism Kit": 1, "Rations": 10, "Waterskin": 1}),
          never=dict(classes=["fighter", "rogue"], species=["elf"]), story=["sixty years ago", "blames the elves"], missing=["background"])),
]

# Ten more, written when the reader did well on the first ten, and not looked at while it was made better.
SECOND = [
    ("dots between label and value", """NAME ........ Fenna Oakhurst
CLASS ....... Druid (5)
SPECIES ..... Human
BACKGROUND .. Acolyte
STR .. 8    INT .. 13
DEX .. 14   WIS .. 17
CON .. 14   CHA .. 10
AC .. 14    HP .. 38
""", dict(sure=dict(name="Fenna Oakhurst", classes=[("druid", 5)], species="human", background="acolyte",
                    scores=dict(str=8, dex=14, con=14, int=13, wis=17, cha=10), hp=38, ac=14))),

    ("a chat message", """hey! so my guy is called Bodo Larkspur, hes a halfling monk lvl 3, stats are str 10 dex 17 con 14 int 9 wis 15 cha 11. 24 hp and ac 15. he used to be a pickpocket until the monks took him in lol
""", dict(sure=dict(classes=[("monk", 3)], species="halfling", scores=dict(str=10, dex=17, con=14, int=9, wis=15, cha=11), hp=24, ac=15), ask=dict(background="criminal"))),

    ("scores with an equals sign and saves", """Sable Wintermere, Tiefling Sorcerer, Level 6
Str=8 (save -1) Dex=15 (save +2) Con=14 (save +5) Int=12 (save +1) Wis=10 (save +0) Cha=18 (save +7)
HP=38 AC=12
Skills: Deception +7, Persuasion +7, Arcana +4
Known spells: Charm Person, Misty Step, Fireball
""", dict(sure=dict(name="Sable Wintermere", classes=[("sorcerer", 6)], species="tiefling", scores=dict(str=8, dex=15, con=14, int=12, wis=10, cha=18),
                    hp=38, ac=12, skills=["arcana", "deception", "persuasion"], spells=["charm-person", "fireball", "misty-step"]), missing=["background"])),

    ("an obituary", """Here lies the tale of Garrick Moss, who was a soldier in the war of the two rivers and buried more friends than he could count.
Garrick is a human paladin now. The oath came late, in a ditch, with the rain coming down.
He serves under Captain Ilsa, a dwarf fighter with a glass eye, and he does not trust her.
His son wants to be a bard. Garrick has not answered that letter.
""", dict(sure=dict(name="Garrick Moss", species="human"), ask=dict(background="soldier"), never=dict(classes=["fighter", "bard"], species=["dwarf"]),
          story=["in a ditch, with the rain coming down", "has not answered that letter"], missing=["scores", "level"])),

    ("two lines of a roster", """PC: Isolde Marsh | Gnome | Wizard 7 (Evoker) | Sage | Player: Kim
HP 37 | AC 13 | STR 8 | DEX 14 | CON 13 | INT 19 | WIS 12 | CHA 10
Prepared: Fireball, Shield, Misty Step, Counterspell
Inventory: spellbook, quarterstaff, 3 potions of healing, 88 gp
""", dict(sure=dict(name="Isolde Marsh", classes=[("wizard", 7)], subclass="evoker", species="gnome", background="sage", scores=dict(str=8, dex=14, con=13, int=19, wis=12, cha=10),
                    hp=37, ac=13, spells=["counterspell", "fireball", "misty-step", "shield"], items={"Spellbook": 1, "Quarterstaff": 1, "Potion of Healing": 3}, coins=dict(gp=88)))),

    ("the labels in capitals over blocks", """CHARACTER
Thora Grimsby

RACE & CLASS
Dwarf Fighter (Champion), 9th level

ABILITIES
Strength 18
Dexterity 12
Constitution 17
Intelligence 9
Wisdom 13
Charisma 10

COMBAT
Armor Class 19
Hit Points 85
Speed 30 feet

PROFICIENCIES
Athletics, Perception, Survival
All armor and shields, simple and martial weapons

HISTORY
Thora held the bridge at Low Fen for a day and a night. Nobody has thanked her for it.
""", dict(sure=dict(name="Thora Grimsby", classes=[("fighter", 9)], subclass="champion", species="dwarf", scores=dict(str=18, dex=12, con=17, int=9, wis=13, cha=10),
                    hp=85, ac=19, speed=30, skills=["athletics", "perception", "survival"]), story=["held the bridge at Low Fen"])),

    ("a story about the hero's teacher", """I learned everything from Master Oswin. He is a wizard of the ninth level, an elf, and the vainest man I ever met.
I swept his floor for eight years and he never once asked for my name. It is Jorun.
When he died I took his books and walked south. I copy what I can from them at night.
""", dict(sure=dict(classes=[], species=None), never=dict(classes=["wizard"], species=["elf"]), ask=dict(background="sage"), story=["the vainest man I ever met", "walked south"])),

    ("full sentences for everything", """Kaspar Lind is a level 4 cleric. His species is orc and his background is soldier.
His Strength score is 15 and his Dexterity score is 10. Constitution is 14, Intelligence is 8, Wisdom is 17 and Charisma is 12.
He is proficient with Medicine, Insight, Athletics and Intimidation. His maximum hit points are 31, his armor class is 18 and his speed is 30 feet.
He wields a warhammer and wears chain mail.
""", dict(sure=dict(name="Kaspar Lind", classes=[("cleric", 4)], species="orc", background="soldier", scores=dict(str=15, dex=10, con=14, int=8, wis=17, cha=12),
                    skills=["athletics", "insight", "intimidation", "medicine"], hp=31, ac=18, speed=30, items={"Warhammer": 1, "Chain Mail": 1}))),

    ("sheet and foe on one page", """Name: Tace Holloway
Class: Ranger    Level: 3
Race: Elf        Background: Criminal
STR 12 DEX 17 CON 13 INT 10 WIS 15 CHA 8
HP: 27

Enemies:
The Red Abbot, human warlock 9, has 70 hit points and Charisma 20.
""", dict(sure=dict(name="Tace Holloway", classes=[("ranger", 3)], species="elf", background="criminal", scores=dict(str=12, dex=17, con=13, int=10, wis=15, cha=8), hp=27),
          never=dict(classes=["warlock"], species=["human"]))),

    ("an earlier life and a later one", """Before the plague, Nerys Vale was a bard in the queen's court. She has not sung since.
Today she is a warlock, level 5, and what she sings for does not have ears.
Nerys is a tiefling. Her old lute hangs over the door, and she carries a dagger and 9 gp.
Str 9, Dex 14, Con 14, Int 11, Wis 10, Cha 18.
""", dict(sure=dict(name="Nerys Vale", classes=[("warlock", 5)], species="tiefling", scores=dict(str=9, dex=14, con=14, int=11, wis=10, cha=18), coins=dict(gp=9), items={"Dagger": 1}),
          never=dict(classes=["bard"]), story=["does not have ears", "hangs over the door"])),
]

# And ten more after that, to see what the changes for the second ten were worth.
THIRD = [
    ("a wiki page", """Orla Pennywhistle (gnome, she/her)
Occupation: Wizard (level 9)
Known for: burning down the Hall of Clocks

Early life
Orla was raised by her aunt, a cleric of small means, above a candle shop. She taught herself to read from the labels.
Career
She studied at the academy for six years and left without a degree. She is wanted in two cities.
Statistics: STR 7, DEX 13, CON 14, INT 20, WIS 11, CHA 12; HP 56; AC 14
""", dict(sure=dict(name="Orla Pennywhistle", classes=[("wizard", 9)], species="gnome", scores=dict(str=7, dex=13, con=14, int=20, wis=11, cha=12), hp=56, ac=14),
          ask=dict(background="sage"), never=dict(classes=["cleric"]), story=["above a candle shop"])),

    ("labels under numbers in a row", """Ivo Marsh                     Level 2 Sorcerer
Human                         Soldier

 9    14    15    10    12    17
STR   DEX   CON   INT   WIS   CHA

13          16          30 ft
AC          HP          SPEED
""", dict(sure=dict(name="Ivo Marsh", classes=[("sorcerer", 2)], species="human", background="soldier", scores=dict(str=9, dex=14, con=15, int=10, wis=12, cha=17)))),

    ("questions and answers", """What is your character's name? Hilde Stormcrow
What class are you? Barbarian
What level? 5
What species are you? Goliath
Where did you grow up? In a mountain camp. My uncle was a ranger and he showed me how to track.
What do you carry? A greataxe, two handaxes and a bedroll.
""", dict(sure=dict(name="Hilde Stormcrow", classes=[("barbarian", 5)], species="goliath"), never=dict(classes=["ranger"]), missing=["scores"])),

    ("a story that never says it", """The first time I called the fire, I was nine and very angry. Magic was in my blood, my grandmother said, and she spat when she said it.
I have horns, and people stare. I have learned to stare back.
""", dict(sure=dict(classes=[], species=None, scores={}), ask=dict(classes="sorcerer"), story=["people stare", "she spat when she said it"], missing=["name"])),

    ("proficiencies with a plus and a star", """Cass Ferrow - Human Rogue 5 - Criminal
STR 10 DEX 18 CON 12 INT 14 WIS 13 CHA 8
Stealth* +10, Perception +4, Sleight of Hand* +10, Investigation +5, Insight +4
Rapier +7 to hit, 1d8+4 piercing
Shortbow +7 to hit, 1d6+4 piercing
Studded leather, thieves' tools, 62 gp
""", dict(sure=dict(name="Cass Ferrow", classes=[("rogue", 5)], species="human", background="criminal", scores=dict(str=10, dex=18, con=12, int=14, wis=13, cha=8),
                    skills=["insight", "investigation", "perception", "sleight of hand", "stealth"], expertise=["sleight of hand", "stealth"], coins=dict(gp=62), items={"Rapier": 1, "Shortbow": 1}))),

    ("a will", """I, Dunstan Greave, orc and paladin, being of sound mind, leave my warhammer to my daughter and my debts to the king.
I have fought for the Sun Court since I was sixteen. I was a sergeant in the third regiment before that.
""", dict(sure=dict(name="Dunstan Greave", classes=[], species="orc"), ask=dict(background="soldier"), missing=["class"])),

    ("three people in one tale", """Mattis is a human wizard and Lena is an elf rogue. Together with Brakka, an orc fighter, they took the job at Kestrel House.
None of them came back whole.
""", dict(sure=dict(classes=[], species=None), missing=["class", "species", "name"])),

    ("dates, prices and pages", """Name: Yara Finch
Class: Monk 4
Session 12, 3 May. Page 14.
We paid 30 gp for the boat. The ogre hit me for 16 damage and I lost 11 hit points.
Wisdom save DC 14. Dexterity check 18.
DEX 16, WIS 15
""", dict(sure=dict(name="Yara Finch", classes=[("monk", 4)], scores=dict(dex=16, wis=15), coins={}), missing=["scores"])),

    ("a brother with the same surname", """Lio Farrow is a half-orc? No, he only looks like one. Lio is a goliath ranger of level 3.
His brother Tomas Farrow is a warlock, level 8. Tomas has 60 hit points.
Lio has 28 hit points and never leaves the forest.
""", dict(sure=dict(name="Lio Farrow", classes=[("ranger", 3)], species="goliath", hp=28), never=dict(classes=["warlock"], species=["orc"]))),

    ("everything in one breath", """Level 11 dwarf fighter/champion, soldier background, Str 20 Dex 12 Con 18 Int 10 Wis 13 Cha 8, HP 114, AC 20, athletics and intimidation, plate armor, shield, battleaxe, 400gp. Name's Hilda Rook.
""", dict(sure=dict(name="Hilda Rook", classes=[("fighter", 11)], species="dwarf", background="soldier", subclass="champion", scores=dict(str=20, dex=12, con=18, int=10, wis=13, cha=8),
                    hp=114, ac=20, coins=dict(gp=400)))),
]
