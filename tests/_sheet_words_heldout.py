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
