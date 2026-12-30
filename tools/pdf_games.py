"""Is this PDF for another game than fifth edition?

No word tells that by itself: a fifth edition book may say "Referee" or "touch
attack" too. Each game has signs, each sign counts once, and a game is said only when
several of its signs stand together and nearly none of fifth edition's do.

    another_game(text)    None, or {id, name, signs: [words for a person], fifth: number}
"""
from __future__ import annotations

import re

_ABILITY = r"(?:Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)"
FIFTH = (
    rf"\bDC \d+ {_ABILITY} (?:\(\w+(?: \w+)?\) )?(?:saving throw|check)", rf"\b{_ABILITY} [Ss]aving [Tt]hrow", r"\bproficiency bonus\b", r"\bbonus action\b", r"\b(?:short|long) rest\b",
    r"\b(?:dis)?advantage on\b", r"\bChallenge (?:Rating )?[\d/]+ \([\d,]+ XP\)|\bCR [\d/]+ \(XP", r"\brequires attunement\b", r"\b(?:Melee|Ranged) (?:Weapon|Spell) Attack: \+|\bAttack Roll: \+",
    r"\bAt Higher Levels\b|\bHigher-Level Spell Slot\b", r"\bspell slots?\b[^.]{0,30}\b\d(?:st|nd|rd|th) level or higher\b|\bspell save DC\b", r"\b\d(?:st|nd|rd|th)-level (?:abjuration|conjuration|divination|enchantment|evocation|illusion|necromancy|transmutation)\b",
    r"\bPassive Perception\b", r"\bfifth edition\b|\b5e\b",
)
_D20 = {
    "Base Attack": r"\bBase Attack(?: Bonus)?\b", "Fort, Ref and Will saves": r"\bFort(?:itude)?\s*[+\u2212-]\s*\d+[,;]?\s*Ref(?:lex)?\s*[+\u2212-]\s*\d+", "\"Will negates\"": r"\b(?:Will|Fortitude|Fort|Reflex|Ref) (?:negates|half|partial|disbelief)\b",
    "\"Spell Resistance: Yes\"": r"\bSpell Resistance:\s*(?:Yes|No)\b", "spell lists such as \"Sor/Wiz 3\"": r"\b(?:Sor/Wiz|Clr|Brd|Drd|Pal|Rgr)\s+\d\b", "flat-footed": r"\bflat-footed\b",
    "touch armour class": r"\btouch \d+\b|\b(?:melee|ranged) touch attack\b", "attacks of opportunity that are provoked": r"\bprovokes? (?:an )?attacks? of opportunity\b",
    "level adjustment": r"\bLevel Adjustment\b", "prestige classes": r"\bprestige class(?:es)?\b", "full-round actions": r"\bfull-(?:round|attack) action\b", "skill ranks": r"\b(?:\d+ ranks?\b|skill points (?:at|per|each)\b)",
    "caster level": r"\bcaster level\b", "damage reduction written 10/magic": r"\bdamage reduction \d+/|\bDR \d+/", "extraordinary and supernatural abilities": r"\((?:Ex|Su|Sp)\)", "threat ranges such as 19-20/x2": r"\b(?:1\d|20)(?:[-\u2013]20)?/[x\u00d7]\d\b",
}
GAMES = (
    ("d20", "Dungeons & Dragons 3.5, or a game close to it", {**_D20, "Grapple as a number": r"\bGrapple:?\s*[+\u2212-]\s*\d+|\bBase Attack/Grapple\b"}),
    ("pathfinder", "Pathfinder", {**_D20, "CMB": r"\bCMB\b", "CMD": r"\bCMD\b", "combat manoeuvre": r"\bcombat maneuver (?:bonus|defense|check)\b"}),
    ("pathfinder-2", "Pathfinder, second edition", {
        "critical success and critical failure": r"\bCritical Success\b[\s\S]{0,900}\bCritical Failure\b", "a basic save": r"\bbasic (?:Reflex|Fortitude|Will) save\b", "Stride and Strike": r"\bStride\b[\s\S]{0,400}\bStrike\b",
        "trained, expert and master": r"\btrained\b[\s\S]{0,300}\bexpert\b[\s\S]{0,600}\bmaster\b", "ancestry feats": r"\bancestry feat\b", "Fort, Ref and Will saves": _D20["Fort, Ref and Will saves"], "persistent damage": r"\bpersistent (?:\w+ )?damage\b",
        "bulk": r"\b(?:Bulk (?:\d|L)|light Bulk)\b", "numbered conditions such as \"frightened 1\"": r"\b(?:frightened|sickened|clumsy|enfeebled|drained|stupefied) [1-4]\b", "off-guard": r"\boff-guard\b|\bflat-footed\b"}),
    ("fourth", "Dungeons & Dragons, fourth edition", {
        "attacks against Reflex, Fortitude or Will": r"\bvs\.? (?:AC|Reflex|Fortitude|Will)\b", "healing surges": r"\bhealing surges?\b", "at-will, encounter and daily powers": r"\b(?:at-will|encounter|daily)\s*[\u2726\u2756*\u2022]|\b(?:encounter|daily|at-will) powers?\b",
        "bursts and blasts": r"\bclose (?:burst|blast) \d+\b", "\"shift 1 square\"": r"\bshifts? (?:up to )?\d+ squares?\b", "damage as [W]": r"\b\d\[W\]", "\"save ends\"": r"\bsave ends\b", "minor actions": r"\bminor action\b", "bloodied value": r"\bbloodied (?:value|\d+)\b"}),
    ("old-school", "Old School Essentials, or another game of the old school", {
        "THAC0": r"\bTHAC0\b", "armour class written twice, as 6 [13]": r"\bAC\s*-?\d+\s*\[\d+\]", "saves written D12 W13 P14 B15 S16": r"\bD\s?\d+\s*,?\s*W\s?\d+\s*,?\s*P\s?\d+\s*,?\s*B\s?\d+", "Morale": r"\bMorale\b|\bML\s*\d+\b",
        "saves versus death, wands or breath": r"\bsav(?:e|es|ing throws?) (?:vs\.?|versus) (?:death|poison|wands?|paraly[sz]\w*|petrif\w*|breath|spells?|rods?)", "movement written 120' (40')": r"\b\d+['\u2019]?\s*\(\s*\d+['\u2019]\s*\)",
        "treasure types": r"\bTreasure Type\b|\bTT\s+[A-V]\b", "magic-users": r"\bmagic-users?\b", "a Referee": r"\breferee\b", "durations in turns": r"\bDuration:\s*(?:\d*d?\d+|one|two|three|six) turns?\b|\b\d+ turns\b", "number appearing": r"\bNo\.? Appearing\b|\bNA\s+\d+d\d+",
        "hit dice written 2+1 or 3*": r"\bHD\s*\d+(?:\s*[+*]\d*)?\b|\bHit Dice:\s*\d+(?:[+*]\d*)?\s*(?:\(|,|;|$)", "alignment that is only law or chaos": r"\bAL\s+(?:L|N|C)\b|\bAlignment:?\s+(?:Lawful|Chaotic|Neutral)(?:\s*[.;\n]|\s*$)", "dungeon levels and encounter rolls by the turn": r"\bwandering monsters?\b"}),
)
NAMED = {"d20": r"\b(?:3\.5|v\.? ?3\.5|d20 System|System Reference Document 3)\b", "pathfinder": r"\bPathfinder (?:Roleplaying Game|RPG)\b", "pathfinder-2": r"\bPathfinder (?:Second Edition|2e)\b",
         "fourth": r"\b(?:4th|fourth) edition\b", "old-school": r"\bOld[- ]School Essentials\b|\bOSR\b|\bB/X\b|\bLabyrinth Lord\b|\bSwords & Wizardry\b"}


def another_game(text):
    fifth = sum(1 for p in FIFTH if re.search(p, text))
    best = None
    for ident, name, signs in GAMES:
        found = [word for word, p in signs.items() if re.search(p, text, 0 if word in ("CMB", "CMD", "THAC0") else re.I)]
        if ident == "pathfinder" and not re.search(r"\bCM[BD]\b", text):
            continue
        # Its own name is one sign more, and never enough.
        if re.search(NAMED[ident], text, re.I):
            found.append("its own name")
        if best is None or len(found) > len(best["signs"]) or ident == "pathfinder" and len(found) == len(best["signs"]):
            best = {"id": ident, "name": name, "signs": found, "fifth": fifth}
    few = len(best["signs"])
    return best if few >= 4 and (fifth <= 1 or few >= 3 * fifth and fifth <= 3) else None


def words(game):
    """What the Library says of it."""
    signs = [s for s in game["signs"] if s != "its own name"][:3]
    told = f"{', '.join(signs[:-1])} and {signs[-1]}" if len(signs) > 1 else signs[0]
    return (f"This looks like {game['name']}, not fifth edition: it has {told}. Nothing of it was filed, because its numbers do not fit this game. "
            "If that is wrong, press \"Read it as fifth edition\".")
