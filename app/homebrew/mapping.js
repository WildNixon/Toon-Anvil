/**
 * Rule mapping (ingest layer 2).
 *
 * Proposes machine-readable effects for extracted features by pattern-matching
 * the prose. Every suggestion carries a CONFIDENCE and the EVIDENCE that
 * produced it, because these are suggestions for a human to confirm - not
 * conclusions. Regex over natural language is genuinely lossy and pretending
 * otherwise is how you end up with a sheet that quietly computes the wrong AC.
 *
 * Two effect kinds are extracted with certainty rather than guessed, because
 * they come from structure and not prose: always-prepared spells (from a level
 * table) and roll tables (from a numbered 1..N run).
 *
 * Anything unmatched stays narrative_only and still renders on the sheet.
 *
 * A suggestion also says which words it accounts for, whole: `spans`, as
 * [from, to] in plainly(text). live.js counts by them. A guess without them may
 * be right and is offered or taken as before, but it covers no rule. `held` is
 * why a rule is not always so ("while you are raging", or a choice still open).
 */

import { average } from '../core/dice.js';
import { CONDITIONS, SKILLS, slug, spellName } from '../core/rules2024.js';
import { readRolls } from '../core/tilts.js';
import { listsHere } from '../core/store.js';
import { AMOUNT, RULEY, amountIn, friendWords, listed } from './friend-words.js';
import { STANCE_FELT } from '../sim/executable.js';

const ABIL = {
  strength: 'str', dexterity: 'dex', constitution: 'con',
  intelligence: 'int', wisdom: 'wis', charisma: 'cha',
};
const ABIL_RE = 'Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma';
const DMG_RE = 'Acid|Bludgeoning|Cold|Fire|Force|Lightning|Necrotic|Piercing|'
  + 'Poison|Psychic|Radiant|Slashing|Thunder';

// A tool by its last word, and the instruments and games that have none.
const VEHICLE = '(?:land|water|sea|air)';
const TOOL = new RegExp("^(?:[\\w'-]+\\s+){0,2}(?:tools|supplies|utensils|kit|musical instruments?|gaming sets?)$|"
  + `^${VEHICLE} vehicles$|`
  + '^(?:bagpipes|drum|dulcimer|flute|horn|lute|lyre|pan flute|shawm|viol|dice|dragonchess|playing cards|three-dragon ante)$', 'i');
/** "the disguise kit" -> "Disguise Kit", as the equipment list has it. Null when it is no tool. */
export function toolName(said) {
  const name = String(said).replace(/\u2019/g, "'").replace(/^(?:(?:in|with)\s+)?(?:(?:the|an?|your)\s+)?/i, '').trim()
    .replace(new RegExp(`^vehicles\\s*\\((${VEHICLE})\\)$`, 'i'), '$1 vehicles');      // as the 2014 books have it
  return TOOL.test(name) ? name.replace(/^(?:thie(?:f'?s|ves'?)) tools$/i, "thieves' tools")
    .replace(/^(alchemist|brewer|calligrapher|carpenter|cartographer|cobbler|cook|glassblower|jeweler|leatherworker|mason|painter|potter|smith|tinker|weaver|woodcarver|navigator|poisoner)'?s?'? (?=tools|supplies|utensils|kit)/i, "$1's ").replace(/(^|[\s-])([a-z])/g, (_, gap, c) => gap + c.toUpperCase()) : null;
}

/* ------------------------------------------------------------------ */
/* names of two editions                                               */
/* ------------------------------------------------------------------ */

/** The pools the classes have, by the names of 2014 and of 2024. A test holds them to srd-effects.json. */
export const CLASS_POOLS = [
  { name: 'Focus Points', classes: ['monk'], said: '(?:(?:ki|focus|discipline) points?|ki)' },
  { name: 'Sorcery Points', classes: ['sorcerer'], said: 'sorcery points?' },
  { name: 'Channel Divinity', classes: ['cleric', 'paladin'], said: 'channel divinit(?:y|ies)' },
  { name: 'Wild Shape', classes: ['druid'], said: 'wild shapes?' },
  { name: 'Bardic Inspiration', classes: ['bard'], said: 'bardic inspirations?' },
  { name: 'Rage', classes: ['barbarian'], said: 'rages?' },
  { name: 'Lay On Hands', classes: ['paladin'], said: 'lay on hands' },
  { name: 'Second Wind', classes: ['fighter'], said: 'second winds?' },
  { name: 'Action Surge', classes: ['fighter'], said: 'action surges?' },
  { name: 'Indomitable', classes: ['fighter'], said: 'indomitable' },
];
const poolCalled = (words) => CLASS_POOLS.find((p) => new RegExp(`\\b(?:${p.said})\\b`, 'i').test(words)) || null;

// Spells the rules now call by a shorter name than the one with a wizard before
// it. By that wizard only: the hand of somebody else is another spell.
const SHORTER = {
  Melf: ['Acid Arrow'], Evard: ['Black Tentacles'], Mordenkainen: ['Faithful Hound', 'Magnificent Mansion', 'Private Sanctum'], Tenser: ['Floating Disk'],
  Otiluke: ['Freezing Sphere', 'Resilient Sphere'], Tasha: ['Hideous Laughter'], Drawmij: ['Instant Summons'], Otto: ['Irresistible Dance'],
  Leomund: ['Secret Chest', 'Tiny Hut'], Rary: ['Telepathic Bond'],
};
const RENAMED = { Feeblemind: 'Befuddlement', 'Branding Smite': 'Shining Smite', "Bigby's Hand": 'Arcane Hand', "Mordenkainen's Sword": 'Arcane Sword', "Nystul's Magic Aura": "Arcanist's Magic Aura" };
/**
 * The name a spell has in the rules the app carries, for a name of either
 * edition. A spell of that very name in `known` (a Set of names) keeps it.
 */
export function spellNow(name, known = null) {
  const n = spellName(plainly(name));
  if (known?.has(n)) return n;
  const [, who, rest] = /^([A-Z][\w-]+)'s (.+)$/.exec(n) || [];
  return RENAMED[n] || (Object.hasOwn(SHORTER, who || '') && SHORTER[who].includes(rest) ? rest : n);
}

/** spellNow() for a cell of a table. "PH Fly" out of a PDF has the mark of a book before it: only where the rest is a spell and the whole is none. */
function spellInTable(name, known) {
  const now = spellNow(name, known);
  const rest = known && !known.has(now) && /^\s*(?:[A-Z]{2,3} )+(\S.*)$/.exec(plainly(name))?.[1];
  if (rest && known.has(spellNow(rest, known))) return spellNow(rest, known);
  // "LL silver net" among names in small letters: the mark is none of the name, whether the app has the spell or not.
  const small = /^\s*(?:[A-Z]{1,3} )+([a-z][a-z'/-]{2,}(?: .*)?)$/.exec(plainly(name))?.[1];
  return small ? spellNow(small, known) : now;
}
/** "Bane Fire Bolt", where a comma was lost: the names it is made of, when the app has every one of them. */
function unglued(name, known) {
  const words = plainly(name).trim().split(/\s+/);
  if (!known || words.length < 2 || words.length > 14 || known.has(spellNow(name, known))) return null;
  const parts = (i) => {
    if (i === words.length) return [];
    for (let to = words.length; to > i; to -= 1) {
      const now = spellNow(words.slice(i, to).join(' '), known);
      const rest = known.has(now) && parts(to);
      if (rest) return [now, ...rest];
    }
    return null;
  };
  const got = parts(0);
  // "Light Shield" may as well be a spell of the page's own: two short names alone are for a person to part.
  return got?.length > 1 && words.length > 2 ? got : null;
}
// "2nd", "1d6" and "none" stand in tables too, and are no spells.
const NO_SPELL = /^(?:\W*|\W*\d.*|(?:level )?\d+(?:st|nd|rd|th)?(?:[ -]level)?|none|cantrips?|spells?|n\/a|[a-z]{1,2})$/i;
/** The spells named in a cell of a table. */
export const spellsIn = (cell, known = null) => [].concat(cell).flatMap((c) => String(c ?? '').split(/\s*[,;]\s*/))
  .map((s) => s.replace(/\*/g, '').replace(/[.\s]+$/, '').trim()).filter((s) => s && s.length < 80 && /[a-z]/i.test(s) && !NO_SPELL.test(s))
  .flatMap((n) => unglued(n, known) || (n.length < 48 ? [spellInTable(n, known)] : []));
/** A name that looks like two that ran together: a spell the app has, and two words or more behind or before it that make none. */
function runTogether(name, known) {
  const words = String(name).split(/\s+/);
  if (words.length === 2 && known && !known.has(name)) return words.every((w) => known.has(w));
  if (!known || known.has(name) || words.length < 4) return false;
  return words.some((_, i) => i > 1 && words.length - i > 1 && /^[A-Z]/.test(words[i]) && ((known.has(words.slice(0, i).join(' '))) || known.has(words.slice(i).join(' ')) && !/^(?:of|the|and|in|to)$/i.test(words[i - 1])));
}
/** A list of spells as { sure, odd }: the names to take, and those that look misread, each by level. */
function sorted(byLevel, known) {
  const [sure, odd] = [{}, {}];
  for (const [l, names] of Object.entries(byLevel)) for (const n of names) { const to = runTogether(n, known) ? odd : sure; (to[l] ||= []).push(n); }
  return { sure, odd };
}
const MISREAD = 'two names seem to have run together';

/** Straight quotes, and nothing but spaces for marks and odd blanks. As long as it was, so a place in it is a place in the text. */
export const plainly = (text) => String(text ?? '').replace(/[\u2018\u2019\u02bc]/g, "'").replace(/[\u201c\u201d]/g, '"')
  .replace(/[\u00a0\u2009\u202f\t*_]/g, ' ').replace(/[\u2013\u2014\u2212]/g, '-').replace(/\u2026/g, '.');

const ab = (word) => ABIL[String(word || '').toLowerCase()] || null;

/* ------------------------------------------------------------------ */
/* reaction trigger + response classification, and action payloads     */
/* ------------------------------------------------------------------ */
//
// Sentence WINDOWS, not whole-feature text: whole-text scanning matched a
// "half damage" three sentences away from the trigger and called it a
// damage-reduction reaction. The trigger is classified from the sentence
// holding the action-economy phrase; the response from that sentence plus
// the next one. Still regex over prose at 0.75 confidence - lossy by
// nature, honest by construction.

/** The sentence containing `index`, and it plus its successor. */
function windowsAround(text, index) {
  const t = String(text || '');
  const bounds = [];
  let start = 0;
  for (const m of t.matchAll(/[.!?](?:\s+|$)/g)) {
    bounds.push([start, m.index + 1]);
    start = m.index + m[0].length;
  }
  if (start < t.length) bounds.push([start, t.length]);
  let at = bounds.findIndex(([s, e]) => index >= s && index < e);
  if (at < 0) at = 0;
  const trigger = bounds[at] ? t.slice(bounds[at][0], bounds[at][1]) : t;
  const next = bounds[at + 1] ? t.slice(bounds[at + 1][0], bounds[at + 1][1]) : '';
  return { trigger, response: `${trigger} ${next}` };
}

// Ordered; first match wins. The negation guard comes first so "when you
// take no damage after succeeding..." never reads as takes_damage.
const TRIGGER_BUCKETS = [
  ['other', /take[s]? no damage/i],
  // A friend's spell, or the hero's own, is none that is cast at them.
  ['other', /\b(?:(?:willing|friendly|allied) (?:creature|target)|ally|allies|you)\b(?:(?!\btargets?\b)[^.,;]){0,60}?\bcasts? an? (?:[\w-]+ )?spell/i],
  // "Hits you with a critical hit": the fights would answer every hit with it.
  ['other', /\b(?:critical(?:ly)? hits?|crits?)\b[^.;]{0,160}\b(?:you|against you)\b|\b(?:hits?|hit by|struck by|attacks?) (?:you )?[^.,;]{0,160}\bcritical(?:ly)?\b/i],
  ['missed_by_attack', /misses you/i],
  ['hit_by_attack',
    /hits you\b|you are hit by|you're hit by|attack hits you|critical hit on you/i],
  ['takes_damage',
    /(?:when|whenever|after|if) you (?:take|would take|suffer)[^.]{0,60}damage|deals damage to you|you take damage/i],
  ['roll_made', /makes? an? (?:attack roll|ability check|saving throw|damage roll)/i],
  ['ally_damaged',
    /(?:another creature|an ally|a friendly creature|a creature[^.]{0,60}(?:other than you|within \d+ feet))[^.]{0,90}(?:takes damage|is hit|is damaged|is attacked|is reduced to 0|dies)/i],
  ['spell_targeted',
    /targets you with a spell|casts? a spell|area of effect of a spell|target of a spell/i],
  ['targeted_pre_roll',
    /targets you with an? [^.]{0,20}attack|attack roll targeting you|attacks only you|is the target of an attack|\byou(?:'re| are) (?:targeted by|the target of) an? (?!spell)[^.,;]{0,20}attack\b/i],
];

// "An attack that isn't a critical hit" is any other hit.
const NO_CRIT = /\b(?:(?:is|was)(?: not|n['\u2019]t)|not|other than|except(?: for)?|unless it(?:'s| is)) an? critical(?: hit)?\b/gi;
function classifyTrigger(told) {
  const win = told.replace(NO_CRIT, ' ');
  for (const [bucket, re] of TRIGGER_BUCKETS) {
    if (re.test(win)) return bucket;
  }
  return 'other';
}

/** The words of a trigger that say when, without what the hero then does. */
function whenOf(win) {
  const [, when] = /\b((?:when(?:ever)?|if|after|each time|immediately after)\b.*?)(?=,? *\byou (?:can|may)\b|\b(?:use|using|as) (?:your|a) reaction\b|$)/i.exec(String(win).replace(/\s+/g, ' ')) || [];
  return when || '';
}
/** Only one kind of attack is answered. No fight here knows a far blow from a near one, so it stays a reminder. */
const KIND_HITS = /\b(?:hit|hits|damaged?|struck|targeted|missed|misses)\b[^.;]*\b(?:ranged|melee|spell)(?: (?:weapon|spell))? attacks?\b|\b(?:ranged|melee|spell)(?: (?:weapon|spell))? attacks?\b[^.;]*\b(?:hits?|misses|damages?|targets?|strikes?)\b/i;
// "A melee or ranged attack", "a weapon or spell attack": both kinds there are, so any attack. Of spells alone it is still one kind.
const BOTH_KINDS = /\b(?:melee(?: weapon| spell)?(?: attacks?)?,? (?:or|and)(?: an?)? ranged|ranged(?: weapon| spell)?(?: attacks?)?,? (?:or|and)(?: an?)? melee)\b(?! spell\b)|\b(?:weapon(?: attacks?)?,? (?:or|and)(?: an?)? spell|spell(?: attacks?)?,? (?:or|and)(?: an?)? weapon) attacks?\b/i;
const oneKind = (when) => KIND_HITS.test(when) && !BOTH_KINDS.test(when);

/** A damage-type constraint on the trigger ("lightning or thunder damage"). */
function triggerDamageTypes(win) {
  if (/damage of the type associated|triggering damage type of your/i.test(win)) {
    return ['chosen'];
  }
  const m = new RegExp(
    `(?:take|suffer|damage includes)[^.]{0,30}?((?:${DMG_RE})(?:(?:,|\\s+or|,\\s*or|\\s+and|,\\s*and)\\s+(?:${DMG_RE}))*)\\s+damage`, 'i',
  ).exec(win);
  if (!m) return null;
  return m[1].match(new RegExp(DMG_RE, 'gi')).map((x) => x.toLowerCase());
}

// "1d10 + your Dexterity modifier + your level": every part of it, or it is not read.
const LESS_PART = `(?:\\d*d\\d+|\\d+|(?:half |twice )?your proficiency bonus|(?:your )?(?:${ABIL_RE}) modifier|(?:half |twice )?(?:your )?(?:[a-z]+ )?level)`;
const LESS = `(?:reduc\\w+ (?:the|that|this|its|any)(?: [a-z']+){0,2} damage[^.,;]{0,40}? by|the reduction (?:equals|is equal to)) (?:an amount equal to |a number equal to )?(${LESS_PART}(?: ?(?:\\+|\\bplus|\\band) ${LESS_PART})*)\\b(?! ?(?:\\+|(?:plus|times|for each|per)\\b))`;
const lessWords = (said) => said.split(/\s*(?:\+|\bplus\b|\band\b)\s*/i).map((t) => t.trim()).map((t) => (/^\d*d?\d+$/i.test(t) ? t.replace(/^d/i, '1d')
  : /level/i.test(t) ? `level${/^half/i.test(t) ? ' / 2' : /^twice/i.test(t) ? ' * 2' : ''}` : formulaOf(t))).join(' + ');

function classifyResponse(win) {
  if (/make (?:a|an|one) [^.]{0,40}attack against|attack that creature|strike back/i.test(win)) {
    return { kind: 'counterattack' };
  }
  if (/halv\w+ (?:the|that|this|its)(?: [a-z']+){0,2} damage|take[s]? (?:only )?half (?:the|that|of the)?\s*damage/i.test(win)) {
    return { kind: 'reduce_damage', halve: true };
  }
  // "Reduce it" is the damage only where nothing else could be meant.
  const flat = rx(LESS).exec(win) || (/\bdamage\b/i.test(win) && !/\brolls?\b|\bspeed\b/i.test(win) && rx(LESS.replace("(?:the|that|this|its|any)(?: [a-z']+){0,2} damage[^.,;]{0,40}?", 'it')).exec(win));
  if (flat) return { kind: 'reduce_damage', dice: lessWords(flat[1]) };
  if (/(?:gain|have|gaining|give yourself) resistance to [^.]{0,80}damage/i.test(win)) {
    return { kind: 'reduce_damage', resist: true };
  }
  return { kind: 'other' };
}

/** Dice before the word "damage" that somebody is spared, that heal, or that the hero takes. */
const hurtsNoFoe = (all, m) => {
  // Only the words close by speak of these dice.
  const t = all.slice(Math.max(0, m.index - 400), m.index);
  return /\b(?:less|fewer|hit points|from the)\b/i.test(m[3])
  || /\b(?:reduc\w+|lessen\w*|lower\w*)\b[^.]*\bby\s+$/i.test(t) || /\bsubtract(?:s|ing)?\s+$/i.test(t)
  || /\byou\s+(?:(?:also|then|must|can|instead|immediately)\s+)?take\s+$/i.test(t)
  // "Temporary hit points equal to 2d4 + what you took": what is gained, whatever it is reckoned by.
  // In "you regain 1d8 hit points and inflict 2d6" the second dice are a blow: what follows an "and" is told anew.
  || /\b(?:hit points?|healing|heals?|(?:re)?gains?|recovers?|restores?)\b(?!.*\b(?:tak(?:es?|ing)|deal(?:s|ing|t)?|suffer(?:s|ing)?|inflict(?:s|ing)?)\b).*$/i.test(t.split(/[.;,:]|\b(?:and|then|while|but)\b/i).pop())
  || /^\s+to yourself\b/i.test(all.slice(m.index + m[0].length, m.index + m[0].length + 40));
};

/* ---- what is told of a foe ---- */
// Whom the words speak of: the last one named. "You" beside a preposition or in
// "a creature you can see" is no subject.
const FOES = 'targets?|creatures?|enem(?:y|ies)|foes?|opponents?|attackers?|humanoids?|undead|fiends?|giants?|dragons?|monsters?|victims?';
const NO_FOE = "all(?:y|ies)|companions?|familiars?|spirits?|mounts?|steeds?|servants?|beasts?|constructs?|hounds?|summons?|guardians?|friends?|party|homuncul(?:us|i)|turrets?|(?:friendly|willing|allied) (?:creatures?|targets?|humanoids?)";
const asideYou = (t) => t.replace(/\b(?:of|to|from|by|near|with|around|on|at|for|behind|before|toward|towards|against|hears?|sees?|touch(?:es)?|attacks?|hits?|targets?|damages?|than) you\b/gi, ' ')
  .replace(/\byou (?:can |have |are )?(?:see|hear|touch|hit|choose|chose|target|attack|damage|grappl|name|mark|know)\w*/gi, ' ');
const lastOf = (t, src) => [...t.matchAll(new RegExp(`\\b(?:${src})\\b`, 'gi'))].at(-1);
/** Is it a foe these words end up at? `earlier` are the words before the sentence, for an "it". */
function isFoe(before, earlier) {
  // "Each creature near the totem as it rises must": each creature.
  if (/^\W*(?:(?:any|each|every|all|other) )?(?:hostile |enemy |other )?(?:creatures?|enem(?:y|ies)|foes?)\b[^.,;]*\bwithin [^.;]*\b(?:must|has to|have to) *(?:make|succeed(?: on)?|attempt)?[^.;]*$/i.test(before)) return true;
  const said = asideYou(before);
  const who = lastOf(said, `you|it|they|them|${NO_FOE}|${FOES}`)?.[0];
  if (!who || /^you$/i.test(who)) return false;
  if (!/^(?:it|they|them)$/i.test(who)) return !new RegExp(`^(?:${NO_FOE})$`, 'i').test(who);
  const named = (lastOf(said, `${NO_FOE}|${FOES}`) || lastOf(earlier, `${NO_FOE}|${FOES}`))?.[0];
  return named ? !new RegExp(`^(?:${NO_FOE})$`, 'i').test(named) : /\bhits?\b/i.test(earlier + said);
}
const DELAYED = /\bat the (?:start|end) of\b|\bthe next time\b|\b(?:starts?|ends?) (?:its|their|a|your) turn\b/i;
// Never the hero's gain, and no yes or no.
const NOT_LAID = new Set(['invisible', 'exhaustion']);
const LAYS = `\\b(?:is|are|be|becomes?|falls?|knocked|knock(?:s|ing)? (?:it|them|him|her|(?:the|that|a|each) \\w+)|(?:has|have|suffers?|gains?) the) (?:also |instead |then |magically |immediately |automatically |considered )?((?:${CONDITIONS.join('|')})(?:(?:,| and|, and| or|, or) (?:the |knocked )?(?:${CONDITIONS.join('|')}))*)\\b(?! conditions? (?:removed|ended|ends))`;
const NOT_SO = /\b(?:if|while|until|unless|when(?:ever)?|once|as long as|against|end(?:s|ing)?|immun\w*|remov\w*|cur(?:e|es|ing)|already|would|not|never|cannot|no longer|\w+n't)\b/i;
const NO_HARM_MEANT = /\b(?:isn't|is not|not) hostile\b|\bnon-?hostile\b/i;
/** The clause before a place, without the words that tell of a failed save or whose DC it is. */
/** Do the words before a place tell what a passed save brings? "On a success, it is ..." */
const PASSED = /\b(?:on a (?:success\w*|passed)(?: sav\w+(?: throw)?)?|if (?:it|they|(?:the|that|a) \w+) (?:succeeds?|saves?|passes)|when (?:it|they) succeeds?)\b(?!.*\bfail)/i;
const NOT_WHOM = /,? (?:and |but )?not (?:the|a|an|that|your|its) \w+(?=,| (?:is|are|becomes?|falls?)\b)/gi;
const clauseTo = (t) => t.replace(/\bagainst [^,;]*?\bDC\b/gi, ' ').split(/[,;:(]/).pop().replace(/\b(?:if|when(?:ever)?)\b(?=.*\bfail)/gi, ' ');
/**
 * What the text lays on a foe or tells one to do: { conditions, saves, at }, with
 * the places. A condition that is only named (cured, asked for, the hero's own)
 * is none that is laid, and a save the hero makes is none of a foe.
 */
function toldOfFoes(text) {
  const out = { conditions: [], saves: [], savesAt: [], at: [] };
  const lays = rx(LAYS, 'gi');
  const save = rx(`\\b(?:make|makes|making|succeeds?(?: on| at| in)?|attempts?|rolls?|forc(?:e|es|ing)|fails?) (?:an? )?(?:successful )?(?:DC \\d+ )?(?:(?:${ABIL_RE}) or (?:an? )?)?(${ABIL_RE}) (?:saving throws?|saves?)\\b`, 'gi');
  for (const s of sentencesOf(text)) {
    const earlier = text.slice(0, s.from);
    // "While transformed, ... it must make": what a later hit does, and not the press.
    if (!/^while\b/i.test(s.text)) for (const m of s.text.matchAll(save)) {
      const lead = s.text.slice(0, m.index);
      const clause = clauseTo(lead);
      // "It can make another at the end of its turn", "when a creature makes one": no order.
      if (/\b(?:can|may|could|would|not|never|\w+n't) *$/i.test(clause) || (/\b(?:if|when(?:ever)?|each time|after|before|while)\b/i.test(clause) && !/\b(?:must|ha(?:s|ve) to|forc\w+)\b/i.test(clause))) continue;
      // "You can force a Wisdom saving throw", "is stunned if it fails one": whoever is told, it is a foe who rolls.
      if (isFoe(lead, earlier) || /^forc/i.test(m[0])) { out.saves.push(ab(m[1])); out.savesAt.push(s.from + m.index); out.at.push(s.from + m.index); }
    }
    // What only befalls somebody who is no foe is laid on none.
    if (DELAYED.test(s.text) || NO_HARM_MEANT.test(s.text)) continue;
    for (const m of s.text.matchAll(lays)) {
      const lead = s.text.slice(0, m.index).replace(NOT_WHOM, ' ');
      // "Until you name a new foe, are stunned, or die": the hero, whoever was named between.
      if (/\b(?:until|if|when(?:ever)?|unless|once)\s+(?:either\s+)?you\b(?![^.;]*\b(?:must|fail\w*|sav\w+|succeed\w*)\b)[^.;]*(?:,|\bor|\band)\s*$/i.test(lead) && /^(?:become|are|fall|be)\b/i.test(m[0])) continue;
      if (PASSED.test(lead) || /^ (?:of|by) nothing\b/i.test(s.text.slice(m.index + m[0].length))) continue;
      if (NOT_SO.test(clauseTo(lead)) || /\b(?:that|who|which) *$/i.test(lead) || !isFoe(/^knock\w* (?!prone)\w/i.test(m[0]) ? lead + m[0] : lead, earlier)) continue;
      const names = [...m[1].matchAll(new RegExp(CONDITIONS.join('|'), 'gi'))].map((x) => x[0].toLowerCase());
      // Of "charmed or frightened" one is laid, not both.
      const laid = (/\bor\b/i.test(m[1]) ? names.slice(0, 1) : names).filter((c) => !NOT_LAID.has(c) && !out.conditions.includes(c));
      if (laid.length) { out.conditions.push(...laid); out.at.push(s.from + m.index); }
    }
  }
  return out;
}

/**
 * Structured payload parsed from an action's full text: what the feature
 * DOES, so the simulator can score "push 15 feet" differently from
 * "frighten the target" - the exact blindness behind the corpus tie rate.
 * expectedDamage is a deterministic dice AVERAGE; riders ("extra 2d8...")
 * are excluded here because they already reach the attack path as
 * damage_rider effects - counting them twice would flatter every rider.
 * `at` are the places it was read at, `told` as toldOfFoes() gives it.
 */
// The bite of a beast that comes with the feature is its own blow, and no blow of the hero.
const THEIR_BLOW = new RegExp("\\b(?:it|they|(?:the|your) (?!(?:target|creature|attack|weapon|spell)\\b)[\\w'-]+(?: [\\w'-]+)?) (?:(?:can|may) )?(?:bites?|claws?|use its|uses its|use their|makes? (?:an?|one|two) [^.]*\\battack)\\b|\\b(?:its|(?:the|your) (?:[\\w'-]+ )?[\\w-]+'s) (?:bite|claws?|horns?|fangs?|tail|talons?|teeth|slam|hooves|beak|attacks?|strikes?)\\b", "i");
// A blade of light or a hand of ash is the hero's own magic, though it "makes a melee spell attack".
const CONJURED = /\b(?:the|your) (?:[\w'-]+ )?(?:blade|sword|weapon|hand|fist|hammer|axe|spear|dagger|bow|arrow|bolt|whip|lance|staff|orb|flame|spark|shard|ray)\s(?:(?:can|may) )?makes? (?:an?|one|two) [^.]*\battack\b/i;
const theirBlow = (words) => THEIR_BLOW.test(words) && THEIR_BLOW.test(words.replace(CONJURED, ' '));
/* ---- who is moved ---- */
const MOVES = "(?:push|pull|shove|move|slide|drag|fling|hurl|throw|toss|knock|thrust)";
const MOVED = "(?:pushed|pulled|shoved|moved|slid|dragged|flung|hurled|thrown|tossed|knocked|thrust|repelled)";
const FEET = "(?<!\\bwithin )(?<!\\d)(\\d+)[ -](?:feet|foot|ft\\b)";
const SOMEONE_ELSE = `(?:${FOES}|persons?|people|all(?:y|ies)|(?:friendly|willing|allied) (?:creatures?|targets?|humanoids?))`;
// "You hurl a rock at a creature 30 feet away": the rock flies, and not who stands behind such a word.
const NOT_THROWN = "to|toward|towards|up|through|from|into|within|by|for|along|of|and|at|on|onto|upon|around|over|under|in|near|against|beside|behind|between|among|amid|across|past|with|where|that(?! (?:creature|target|enemy|foe)\\b)|which|who|so|as|until|\\w+ing(?= (?:an?|the|one|each|any|every|all)\\b)";
/** How many feet a creature is moved that is neither the hero nor the hero's own beast or thing, or null. "Your speed" and "you move" are the hero's. */
function movedIn(t) {
  for (const s of sentencesOf(t)) {
    const earlier = t.slice(0, s.from);
    const push = rx(`\\b(${MOVES}(?:e?s|ing)?|(?:mov|shov|slid|dragg)ing) ([^.;]{0,60}?)\\b${FEET}`, 'gi');
    // "You push at a creature, moving it 10 feet": where the first verb moves nobody the next one may.
    push.lastIndex = 0;       // rx() keeps its patterns, and this one stopped somewhere last time
    for (let m = push.exec(s.text); m; push.lastIndex = m.index + m[1].length, m = push.exec(s.text)) {
      // Whom: the first one named after the verb. "Push up to 10 feet" has none.
      const what = m[2].replace(/^(?:up to|away|back) $/i, '');
      const [, it, noun] = rx(`^(?:(?:either|also|instead) )?(?:or ${MOVES} )?(?:(it|them|him|her)\\b|(?:(?!(?:${NOT_THROWN})\\b)[\\w'-]+,? ){0,5}?(${SOMEONE_ELSE}|(?:those|all|any|each|everyone|everybody|anyone)(?= (?:who|that|which|of (?:it|them|those))\\b))\\b)`).exec(what) || [];
      const named = it && (lastOf(asideYou(s.text.slice(0, m.index)), `${NO_FOE}|${FOES}`) || lastOf(earlier, `${NO_FOE}|${FOES}`))?.[0];
      if (noun || (it && (named ? rx(`^${SOMEONE_ELSE}$`).test(named) : /\bhits?\b/i.test(earlier + s.text)))) return Number(m[3]);
    }
    for (const m of s.text.matchAll(rx(`(?:\\b(?:is|are|be|being|gets?|and|or)\\b|[\\w]['\u2019](?:s|re)\\b|[,:]) (?:also |then |instead |magically |immediately )?${MOVED} ([^.;]{0,40}?)\\b${FEET}`, 'gi'))) {
      const lead = s.text.slice(0, m.index).replace(/\b(it|they|he|she)['\u2019]?\w*$/i, '$1');
      // "On a failed save: pushed 10 feet" names nobody, and it is who failed.
      if (!PASSED.test(lead) && (isFoe(m[0].match(/^\w/) && /['\u2019]/.test(m[0].slice(0, 3)) ? lead + m[0][0] : lead, earlier) || /^\W*(?:on|with) a (?:failed (?:save|saving throw)|failure|fail)\W*$/i.test(lead))) return Number(m[2]);
    }
    // "You force a creature to move 15 feet": it is moved.
    const made = rx(`\\b(?:forc(?:e|es|ing)|caus(?:e|es|ing)|compel(?:s|ling)?|mak(?:e|es|ing)) ((?:(?!(?:${NOT_THROWN})\\b)[\\w'-]+ ){0,5}?(?:${SOMEONE_ELSE}))\\b[^.;,]{0,60}? (?:to )?move ([^.;]{0,40}?)\\b${FEET}`).exec(s.text);
    if (made) return Number(made[3]);
    // "It must move 10 feet away from you."
    const must = rx(`\\b(?:must|has to|have to)\\b[^.;]{0,60}? move ([^.;]{0,40}?)\\b${FEET}`).exec(s.text);
    if (must && isFoe(s.text.slice(0, must.index), earlier)) return Number(must[2]);
  }
  return null;
}
// "Each creature of your choice gains 5 hit points". Who takes damage first and then gains exhaustion is helped by nothing.
const HELPED = /\b(?:each|all|every)(?: \w+)? creatures?\b(?:(?!\b(?:must|takes?|suffers?|makes?|is|are|has|have|fails?|falls?|becomes?)\b)[^.;])*\b(?:gains?|regains?|recovers?|receives?)\b(?! (?:no|only|less|half|the \w+ condition|disadvantage|vulnerab\w+|(?:an?|one|two|\d+) (?:levels?|points?) of exhaustion)\b)/i;
function actionPayload(text, told, all = text) {
  const t = String(text || '');
  const out = {};
  const at = [...told.at];
  if (told.conditions.length) out.conditions = told.conditions;
  const moved = movedIn(t);
  if (moved) out.forcedMove = moved;
  const sentences = sentencesOf(t);
  // Those who gain something are no targets of an area.
  if (sentences.some((s) => /(?<!\b(?:for|per|(?:location|presence|number|names?|whereabouts|positions?)s? of|sense|detect|see|locate|know|aware of) )\b(?:each|all|every)(?: (?:other|hostile|such|affected|enemy))? (?:creatures?|undead|fiends?|foes?|enem(?:y|ies))\b|(?<!\b(?:friendly|allied|willing) )\bcreatures (?:in|within|inside|caught in) (?:the|an?|that) (?:[\w-]+ ){0,2}?(?:area|cone|radius|sphere|line|cube|cylinder|emanation|burst|wave|cloud|aura)\b/i.test(s.text) && !HELPED.test(s.text))) out.aoe = true;
  const dice = /(\d+d\d+)(?:\s*\+\s*(\d+))?\s+([^.]{0,25})damage/gi;
  for (let m = dice.exec(t); m; m = dice.exec(t)) {
    const before = t.slice(Math.max(0, m.index - 12), m.index);
    if (/extra|additional/i.test(before)) continue;
    // What comes at the end of a turn, or the next time, is not dealt by the press.
    const said = sentences.find((s) => m.index >= s.from && m.index < s.to);
    // "If it is undead, it takes 2d8 instead" is the damage of some, and "whenever it attacks, it takes 1d8" that of a later moment.
    const only = said && ((/^\W*(?:if|when|against)\b.*\binstead\b(?! of\b)/i.test(said.text) && !/^\W*(?:if|when) (?:it|they|(?:the|that|a) \w+) fails?\b/i.test(said.text)) || /\b(?:whenever|each time|every time) (?:it|they|the (?:target|creature)|that creature)\b(?! fails?\b)/i.test(t.slice(said.from, m.index)));
    if (only || hurtsNoFoe(t, m) || DELAYED.test(said?.text || '') || theirBlow(said ? t.slice(said.from, m.index) : '')) { dice.lastIndex = m.index + m[1].length; continue; }     // the next dice may
    // One number is the damage at one level. Where the words let it grow it would be too low at every other.
    if (!GROWS_ON.test(all)) out.expectedDamage = average(m[1]) + (Number(m[2]) || 0);
    at.push(m.index);
    break;
  }
  return { payload: out, at };
}

/** Where a power under a name of its own begins, "**Burn.** ..." or a row of a table. As plainly() keeps the length, the places are those of the text. */
const headsOf = (raw) => [...String(raw || '').matchAll(/(?:^|\n|[.!?:]\s)[^\S\n]*(?:[\u2022\u25cf-]\s*)?\*\*[^*\n]{2,60}\*\*|\n[^\S\n]*\|/g)].map((m) => m.index);
/* ---- whose words they are ---- */
// "Armor Class 14 ... Hit Points 20 ... Speed 30 ft.": the numbers and deeds of a creature that comes with the feature.
const STAT_BLOCK = /\b(?:Armou?r Class|AC)\b[^\S\n]*:?[*\s]*\d+[\s\S]{0,160}?\bHit Points\b[\s\S]{0,260}?(?:\bSpeed\b[*:\s]*\d+|\bSTR\b[\s\S]{0,40}\bDEX\b)/;
const NEXT_RULE = /\b(?:(?:starting|beginning) (?:at|when)|at|by|when you reach|upon reaching) (?:the )?(?:\d{1,2}(?:st|nd|rd|th)[ -]level|level \d{1,2})\b/i;
const THEIR_NUMBERS = /\bto hit\b|\bHit:|\b(?:Melee|Ranged) (?:Weapon |Spell )?Attack:|\b(?:STR|DEX)\b[\s\S]*\bCHA\b|\bpassive Perception\b/;
/**
 * The text with the numbers of a creature blank, as long as it was: what the beast can do is no deed of the hero.
 * They end at the first paragraph that speaks to the hero, or of a level.
 */
function withoutCreatures(raw) {
  const all = String(raw || '');
  const spans = [];
  for (let start = 0, guard = 0; guard < 4; guard += 1) {
    const m = STAT_BLOCK.exec(all.slice(start));
    if (!m) break;
    const at = start + m.index;
    let from = all.lastIndexOf('\n', at) + 1;
    // The line before says whose they are: "Ember Hound. Medium beast, unaligned".
    const before = /(?:^|\n)([^\n]{0,120}\b(?:tiny|small|medium|large|huge|gargantuan)\b[^\n]{0,80})\s*$/i.exec(all.slice(start, from));
    if (before) from = start + before.index + (before[0].startsWith('\n') ? 1 : 0);
    let to = at + m[0].length;
    const next = /\n\s*\n|\n(?=[^\S\n]*\*\*)/.exec(all.slice(to));
    to = next ? to + next.index : all.length;
    let head = null;             // a heading alone goes with what stands under it
    while (to < all.length) {
      const lead = /^\s*/.exec(all.slice(to))[0].length;
      const end = /\n\s*\n|\n(?=[^\S\n]*\*\*)/.exec(all.slice(to + lead));
      const stop = end ? to + lead + end.index : all.length;
      const said = plainly(all.slice(to + lead, stop));
      if (NEXT_RULE.test(said.slice(0, 90)) || (!THEIR_NUMBERS.test(said) && /\byou(?:'(?:re|ve|ll))?\b/i.test(asideYou(said)))) { to = head ?? to; break; }
      head = /^\s*\*\*[^*\n]{2,60}\*\*\s*$/.test(all.slice(to, stop)) ? head ?? to : null;
      to = stop;
    }
    spans.push([from, to]);
    start = to;
  }
  return spans.reduce((t, [a, b]) => t.slice(0, a) + t.slice(a, b).replace(/[^\n]/g, ' ') + t.slice(b), all);
}
// A power that begins in a line of its own without bold letters: "Quick Ear Starting at 6th level, you ..."
const RUN_IN = /(?:^|\n)[^\S\n]*(?=(?:[A-Z][\w'-]*(?::)? (?:(?:of|the|and|in|to|a|with|from) )*){1,6}(?:(?:Starting|Beginning|Also|Upon|At|By|When you reach|Once you reach) (?:at |reaching |by )?(?:the )?(?:\d{1,2}(?:st|nd|rd|th)|level \d)|As an? (?:bonus action|action|reaction)\b))/g;
/** The places of names that stand alone in their line, with a paragraph of words under them. */
const loneHeads = (raw) => [...raw.matchAll(/(?:^|\n)([^\n]{3,59})(?=\n\s*(?:[A-Z\u201c"]|$))/g)].filter((m) => isLoneHead(plainly(m[1]).replace(/\s+Prerequisites?.*$/, ''))
  && /[a-z]{2}/.test(raw.slice(m.index + m[0].length)) && !/[,;]\s*$/.test(raw.slice(Math.max(0, m.index - 80), m.index))
  // A line that goes on from the one before it is no name: pages out of a PDF break their lines anywhere.
  && (m.index === 0 || /(?:[.!?:)"\u201d]|\n)\s*$/.test(raw.slice(Math.max(0, m.index - 80), m.index)) || /\n\s*$/.test(raw.slice(Math.max(0, m.index - 80), m.index + 1)))
  && /^\n\s*\n/.test(raw.slice(m.index + m[0].length, m.index + m[0].length + 400).replace(/^[^\S\n]+/, ''))).map((m) => m.index + (raw[m.index] === '\n' ? 1 : 0));
const RUN_BULLET = /(?:^|\n)[^\S\n]*[\u2022\u25cf\u25aa\u00b7-]\s/g;
/**
 * The powers of their own in a feature: { heads, bullets }, each [{ from, to }]. A head is a bold name or a
 * name at the start of a paragraph. One bold name or one bullet alone parts nothing.
 */
function powersOf(raw) {
  const text = String(raw || '');
  const bold = headsOf(text);
  const runs = [...[...text.matchAll(RUN_IN)].map((m) => m.index), ...loneHeads(text)];
  const starts = [...new Set([...(bold.length > 1 ? bold : []), ...runs])].sort((a, b) => a - b);
  const heads = starts.map((from, i) => ({ from, to: starts[i + 1] ?? text.length, run: runs.includes(from) }));
  const dots = [...text.matchAll(RUN_BULLET)].map((m) => m.index);
  const bullets = dots.length > 1 ? dots.map((from, i) => {
    const gap = /\S[^\S\n]*\n[^\S\n]*\n/.exec(text.slice(from + 1));
    return { from, to: Math.min(dots[i + 1] ?? text.length, starts.find((s) => s > from) ?? text.length, gap ? from + 1 + gap.index + 1 : text.length) };
  }) : [];
  return { heads, bullets };
}
const holds = (list, i) => list.find((p) => i >= p.from && i < p.to) || null;

const DEEDS = [/\bAs an?\s+(Bonus Action|Magic action|Utility action|Action|Reaction)\b/gi,
  /\byou (?:(?:can|may) (?:also |then |immediately |instead )?(?:use|take|spend) (?:a|an|your)\s+(?=(?:bonus action|reaction|action)\b)|(?:gain|have) an? (?=(?:bonus action|reaction)\s+(?:that )?you can (?:use|take)\s+to\b))(bonus action|reaction|action)(?:\s+on (?:your|each of your) turns?|\s+(?:that )?you can (?:use|take)|(?=\s+(?:when(?:ever)?|if)\b[^.;]*?\bto\b))?(?:\s+(?:to|and)\b|(?=\s+(?:when(?:ever)?|if)\b))/gi,
  /\b(?:as|using)\s+(?:a|an|your)\s+(bonus action|reaction|action)(?=[,\s])/gi,
  // Told without a "can": "It rests, and stirs when you use an action to command it."
  /\byou (?:use|take|spend) (?:a|an|your) (bonus action|action)(?: on your turn)? to command\b/gi];
const COMMANDS = 3;
// What a deed ends, by the words before it ("until you end the veil as a bonus action") or after it.
const ITS_OWN = "(?:it|them|this(?: [\\w'-]+)?|(?:the|your) (?!(?:charmed|frightened|poisoned|blinded|deafened|paralyzed|stunned|grappled|restrained|curse|disease|spell|condition|fear|charm|poison|pain)\\b)[\\w'-]+(?: [\\w'-]+)?)";
const EARLY = '(?: early| at any time)?(?: \\([^)]*\\))?,?(?: or)? *$';
const ENDS_BEFORE = new RegExp(`\\b(?:(?:ends?|ending|dismiss(?:es|ing)?|stops?|cancels?|deactivates?) ${ITS_OWN}|(?:it|they|this|(?:this|the|your) [\\w'-]+(?: [\\w'-]+)?) (?:can|may) be (?:ended|dismissed|stopped|cancell?ed|deactivated))${EARLY}`, 'i');
const ENDS_AFTER = new RegExp(`^,? *(?:to |you (?:can |may )?(?:also )?(?:use (?:a|an|your) \\w+(?: action)? to )?)(?:end|dismiss|stop|cancel|deactivate) ${ITS_OWN}(?: early| at any time)?(?= *(?:[.,;)]|$|or\\b|and\\b))`, 'i');
// To let go of something that is held is no deed either, unless something comes of it: "you can release this energy, forcing ...".
const LETS_GO = new RegExp(`\\b(?:drops?|releases?) (?:it|them|(?:the|your) (?:grappled |held |restrained )?(?:creature|target|grapple|hold|grip|captive|prisoner))${EARLY}`, 'i');
const GOES_ON = /^,? *(?:(?:and|to|then) (?:then |also |instead )?(?:you (?:can |may )?)?(?!(?:it|the|this|they|that|all|its|your|you|end|ends|ending|return|revert|resume|become|lose|dismiss|do|if|when|a|an|no|any)\b)[a-z]+|(?!(?:ending|returning|reverting|dismissing|leaving|freeing|during|using|requiring|causing (?:it|them|the [\w'-]+) to (?:end|vanish|fade|disappear))\b)[a-z]+ing\b|(?:which|that) (?:deals?|forces?|causes?)\b)/i;
const COMES_OF_IT = /\b(?:must|takes?|deals?|pushed|knocked)\b|\d+d\d+/i;
/** Is this deed nothing but the end of something? `next` is the sentence after it. */
function endsIt(lead, tail, next = '') {
  if (ENDS_BEFORE.test(lead)) return !GOES_ON.test(tail);
  if (LETS_GO.test(lead)) return !GOES_ON.test(tail) && !COMES_OF_IT.test(next);
  const m = ENDS_AFTER.exec(tail);
  return Boolean(m) && !GOES_ON.test(tail.slice(m[0].length));
}
const NOT_WITH = /\b(?:without|instead of|rather than|not|isn't|no longer|neither|other than)(?: (?:using|taking|spending|needing|requiring))? *$/i;
const DOER = /\b(you|it|they|he|she|(?:the|that|this|each|an?|another|any|one|your|its|their) (?:(?!(?:and|or|but|you|they|it)\b)[\w'-]+ ){0,3}?(?!(?:action|and|or|you|they|it)\b)[\w'-]+|creatures|allies|companions) (?:(?:can|may|must|could|might|will|would)\b|(?:ends?|uses?|takes?|makes?)\b)/gi;
const SOMEBODY = `(?:${NO_FOE}|${FOES})`;
const OTHERS = new RegExp(`\\b${SOMEBODY}\\b`, 'i');
const BY_OTHERS = new RegExp(`\\bby (?:it|them|(?:an?|the|that|any|another|your|each|one) (?:[\\w'-]+ ){0,2}?${SOMEBODY})\\b`, 'i');
// "You can force a creature to kneel as an action": who has it done spends the action.
const HAS_IT_DONE = /\b(allow\w*|let|lets|letting|enabl\w+|command\w*|order\w*|caus\w+|forc\w+) ((?:it|them|(?:the|that|an?|one|your) (?:[\w'-]+ ){1,3}))(?:to )?[^,;]*$/i;
const YOU_DO = /\byou(?: (?:can|may|could|might|will|must|also|then|instead|even))*\s*$/i;
const MAYBE = 'its words do not say for certain that it is you who does it';
/**
 * Is it the hero who does this, and to begin something? True, false, or MAYBE where the words leave it open.
 * `lead` and `tail` are the words around it in its sentence, `before` and `next` those around the sentence.
 */
function heroDoes(lead, tail, { before = '', next = '', reaction = false } = {}) {
  if (NOT_WITH.test(lead) || endsIt(lead, tail, next)) return false;
  if (/^,? *you\b/i.test(tail)) return true;
  // "As an action, the hound bites a creature."
  const led = /^,? *(it|they|(?:the|your) (?!(?:next|first)\b)(?:[\w'-]+ )?[\w'-]+) (?:(?:can|may) )?(?:bites?|claws?|attacks?|makes?|moves?|casts?|uses?|lashes|spits?|breathes?|charges?|dash(?:es)?|flies|leaps?)\b/i.exec(tail)?.[1];
  if (led) return /^(?:it|they)$/i.test(led) || OTHERS.test(led) ? false : MAYBE;
  const main = lead.replace(FIRST_IF, ' ');
  const done = HAS_IT_DONE.exec(main);
  if (done) {
    if (!YOU_DO.test(main.slice(0, done.index))) return false;
    const lets = /^(?:allow|let|enabl)/i.test(done[1]);
    return (lets && !/^your\b/i.test(done[2])) || (reaction && (OTHERS.test(done[2]) || /^(?:it|them)$/i.test(done[2]))) ? MAYBE : true;
  }
  const m = [...main.matchAll(DOER)].at(-1);
  const who = m?.[1];
  if (!who || /^you$/i.test(who)) return true;
  // "The lantern can be thrown as an action": by the hero, if by nobody else.
  if (/^ (?:can|may|could|might) (?:[a-z]+ly |also |then )?be [a-z]+/i.test(main.slice(m.index + who.length))) return BY_OTHERS.test(`${main.slice(m.index)} ${tail}`) ? false : OTHERS.test(who) ? MAYBE : true;
  if (/ ends?$/i.test(m[0])) return false;
  if (/\b(?:wielder|wearer|bearer|holder|owner|user)$/i.test(who)) return true;
  if (/^(?:it|they|he|she)$/i.test(who)) return OTHERS.test(before) || OTHERS.test(main) ? false : MAYBE;
  if (OTHERS.test(who)) return false;
  // "You hit with your hammer ... the hammer can release a pulse": what is the hero's own does it for them.
  return /^your\b/i.test(who) || new RegExp(`\\byour (?:[\\w'-]+ ){0,2}?${who.split(' ').at(-1)}\\b`, 'i').test(`${before} ${lead}`) ? true : MAYBE;
}

const DC_WORD = '(?:\\bDC\\b|\\bdifficulty class\\b|\\bsav(?:e|ing throw) DC\\b)';
const DC_IS = `${DC_WORD}(?: (?:for|of|on|against) (?:this|the|these|your|that|its)(?: [\\w'-]+){1,3}?)? ?(?:\\(|:|=|is|are|equals?|equal to|of|is calculated as follows:?)* ?(?:equal to )?`;
const PB_SAID = '(?:your )?(?:proficiency(?: bonus| modifier)?|prof\\.?(?: bonus)?|pb)';
const AB_SAID = `(?:your |the )?(${ABIL_RE}|spell ?casting(?: ability)?)(?: (?:ability )?(?:modifier|mod\\.?|score))?`;
/** The save DC these words tell: an ability for 8 + proficiency bonus + that ability, a number, 'spell' for that of the spells; null for none told, false for one nobody could read. */
function dcIn(text) {
  const m = rx(`${DC_IS}(\\d+) ?(?:\\+|plus) ?(?:${PB_SAID} ?(?:\\+|plus|and) ?${AB_SAID}|${AB_SAID} ?(?:\\+|plus|and) ?${PB_SAID})(?! ?(?:\\+|plus|or)\\b)(?! ?\\+)`).exec(text);
  if (m) return Number(m[1]) !== 8 ? false : ab(m[2] || m[3]) || 'spell';
  if (rx(`${DC_IS}\\d+ ?(?:\\+|plus\\b)`).test(text)) return false;
  const flat = rx(`\\bDC (?:of )?(\\d+) (?:${ABIL_RE}) sav|(?:${ABIL_RE}) sav(?:e|ing throw) (?:\\(|against (?:a )?|with a |of )?DC (?:of )?(\\d+)\\b(?! ?(?:\\+|plus))`).exec(text);
  return flat ? Number(flat[1] || flat[2]) : null;
}
// "against your trick save DC", for a DC another feature tells.
const DC_NAMED = /\b(?:your|against (?:your|the)) ((?!spell\b|spellcasting\b)[\w'-]+(?: (?!save\b)[\w'-]+)?) (?:sav(?:e|ing throw) )?DC\b/i;
/** As dcIn(), with what the other features say of a DC by its name. Null where these words tell none. */
function dcSaid(text, brew) {
  const here = dcIn(text);
  if (here !== null) return here;
  if (/\bspell(?:casting)? save DC\b/i.test(text)) return 'spell';
  const named = DC_NAMED.exec(text)?.[1];
  if (!named) return null;
  if (/^(?:save|the|a|an|this|that|class|focus|ki|own)$/i.test(named)) return 'spell';
  for (const f of brew.features || []) {
    const t = plainly(f.text);
    const i = t.search(rx(`\\b${named.replace(/[^\w' -]/g, '.')} (?:save |saving throw )?DC\\b[^.]{0,40}\\d`));
    if (i >= 0) return dcIn(t.slice(i, i + 200)) ?? false;
  }
  return false;
}
const SAVE_SAID = new RegExp(`(?:\\bDC (?:of )?\\d+ )?\\b(?:${ABIL_RE}) (?:saving throws?|saves?)\\b`, 'gi');
/**
 * The DC of the save told at `at`, and not that of another save the words speak of: "you must make a DC 15 save
 * or the flame goes out" is the hero's own. What stands with the save goes first, then what the rest says of a DC.
 */
function dcFor(text, at, brew) {
  const all = [...text.matchAll(SAVE_SAID)].map((m) => ({ from: m.index, end: m.index + m[0].length }));
  const sentences = sentencesOf(text);
  const until = (i) => Math.min(all[i + 1]?.from ?? text.length, sentences.find((s) => all[i].from >= s.from && all[i].from < s.to)?.to ?? text.length);
  const i = all.findIndex((m) => m.end > at);
  if (i < 0) return dcSaid(text, brew) ?? 'spell';
  return dcSaid(text.slice(at, until(i)), brew) ?? dcSaid(blanked(text, all.map((m, k) => [m.from, until(k)])), brew) ?? 'spell';
}

/** Do these words hold several powers, so that one button would mix them? `at` are the places of the payload, `action` that of the button. */
function mixes(raw, at, action, saves) {
  if (new Set(saves).size > 1) return true;
  const heads = headsOf(raw);
  const part = (i) => heads.filter((h) => h <= i).length;
  const parts = new Set(at.map(part));
  return parts.size > 1 || (parts.size === 1 && part(action) > 0 && !parts.has(part(action)));
}
const ROLLS_TO_HIT = /\b(?:attack rolls?|(?:spell|weapon|melee|ranged) attack|make (?:a|an|one) (?:[a-z]+ ){0,3}attack|when(?:ever)? you hit|on a hit|if (?:it|the attack) hits)\b/i;

/**
 * Parse a markdown pipe table of granted spells into {level: [names]}.
 *
 *     | Druid Level | Circle Spells             |
 *     |-------------|---------------------------|
 *     | 3rd         | hold person, spike growth |
 *
 * Accepts several header spellings ("Druid Level", "Spell Level", "Level") and
 * several level formats ("3rd", "3"). A subclass may carry more than one such
 * table - Circle of the Land has one per terrain - and they are merged, because
 * the character only ever picks one but the analyser wants the full grant.
 *
 * A table headed "Level | Feature" is one of these only when every name in it is
 * a spell in `known`: most of them are a class's own progression.
 */
const COUNTED = /\b(?:max(?:imum)?|slots?|known|number|points?|dc|attacks?|save|cost|uses?)\b/;
export function spellTableFrom(text, known = null) {
  const byLevel = {};
  const lines = String(text).split('\n');
  let inTable = false;
  let levelCol = 0;
  let spellCol = 1;
  let doubted = null;       // a "Level | Feature" table so far, or null

  const settle = () => {
    if (doubted && doubted.every(([, names]) => names.every((n) => known.has(n)))) for (const [l, names] of doubted) byLevel[l] = [...new Set([...(byLevel[l] || []), ...names])];
    doubted = null;
  };
  for (const raw of [...lines, '']) {
    const line = raw.trim();
    if (!line.startsWith('|')) { inTable = false; settle(); continue; }
    const cells = line.split('|').slice(1, -1).map((c) => c.trim());
    if (cells.length < 2) continue;

    // Separator row (|---|---|)
    if (cells.every((c) => /^:?-{2,}:?$/.test(c))) continue;

    const lower = cells.map((c) => c.toLowerCase());
    const plain = known && cells.length === 2 && /^(?:[a-z]+ )?level$/.test(lower[0]) && /^features?$/.test(lower[1]);
    // "Maximum Spell Level" and "Spell Slots" count, and name no spell.
    if (!plain && lower.some((c) => /level/.test(c)) && lower.some((c) => /spell/.test(c)) && !lower.some((c, i) => /spell/.test(c) && !COUNTED.test(c) && !(i === lower.findIndex((x) => /level/.test(x)) && lower.slice(i + 1).some((x) => COUNTED.test(x))))) { settle(); inTable = false; continue; }
    if (plain || (lower.some((c) => /level/.test(c)) && lower.some((c) => /spell/.test(c)))) {
      settle();
      if (plain) { doubted = []; [levelCol, spellCol, inTable] = [0, 1, true]; continue; }
      levelCol = lower.findIndex((c) => /level/.test(c));
      spellCol = lower.findIndex((c, i) => i !== levelCol && /spell/.test(c) && !COUNTED.test(c));
      if (spellCol < 0) spellCol = levelCol === 0 ? 1 : 0;
      inTable = true;
      continue;
    }
    if (!inTable) continue;

    const lvlRaw = cells[levelCol] || '';
    const m = /^(\d+)(?:st|nd|rd|th)?$/.exec(lvlRaw.replace(/\s+/g, ''));
    if (!m) continue;
    const lvl = parseInt(m[1], 10);
    if (!(lvl >= 1 && lvl <= 20)) continue;

    const names = spellsIn(cells[spellCol] || '', known);
    if (doubted) { doubted.push([lvl, names.length ? names : ['']]); continue; }
    if (!names.length) continue;

    byLevel[lvl] = [...new Set([...(byLevel[lvl] || []), ...names])];
  }
  return Object.keys(byLevel).length ? byLevel : flatSpellTable(text, known);
}

// "Ranger Level Spell 3rd fear 5th haste": a table out of a PDF that lost its
// lines. Only with the class before it, or it may be the level of the spells.
const FLAT = /\b(?:barbarian|bard|cleric|druid|fighter|monk|paladin|ranger|rogue|sorcerer|warlock|wizard|artificer)\s+levels?\s+(?:[a-z]+\s+)?spells?\s+((?:\d{1,2}(?:st|nd|rd|th)\s+[a-z][^\d.;:|]*){2,})/i;
function flatSpellTable(text, known) {
  const byLevel = {};
  for (const m of (FLAT.exec(plainly(text))?.[1] || '').matchAll(/(\d{1,2})(?:st|nd|rd|th)\s+([^\d]+)/gi)) {
    const names = m[2].replace(/\([^)]*\)?/g, ' ').split(',').map((n) => n.trim()).filter(Boolean);
    // A name that long is a name and the sentence after it.
    if (names.some((n) => n.length > 40) || byLevel[Number(m[1])] || !(Number(m[1]) <= 20)) return {};
    byLevel[Number(m[1])] = names.map((n) => spellInTable(n, known));
  }
  return byLevel;
}

/** @typedef {{effect:object, confidence:number, evidence:string}} Suggestion */

// What an effect that is simply on would get wrong: these have no switch.
const ALWAYS_ON = new Set(['ac_formula', 'unarmed_strike', 'resistance', 'immunity',
  'condition_immunity', 'speed_grant', 'proficiency', 'crit_range', 'ability_substitution', 'ac_bonus', 'save_bonus', 'initiative_bonus', 'extra_attacks',
  'attack_bonus', 'damage_bonus', 'hp_bonus', 'spell_dc', 'speed_bonus', 'half_proficiency', 'choice', 'ability_set']);

/* ------------------------------------------------------------------ */
/* sentences, and what holds only at times                             */
/* ------------------------------------------------------------------ */

/**
 * The sentences of a text already through plainly(): [{ from, to, text, para }].
 * A line break counts only before a blank line, a bullet, a table row or a
 * level, since pages out of a PDF break their lines anywhere.
 */
export function sentencesOf(text) {
  const out = [];
  let from = 0;
  let para = 0;
  const push = (to, next, newPara) => {
    const lead = /^\s*/.exec(text.slice(from, to))[0].length;
    const said = text.slice(from + lead, to).trimEnd();
    if (said) out.push({ from: from + lead, to: from + lead + said.length, text: said, para });
    from = next;
    if (newPara) para += 1;
  };
  for (const m of text.matchAll(/\n\s*\n\s*|\n(?=\s*(?:[\u2022\u25cf|-]|\d{1,2}(?:st|nd|rd|th)\b))|[.!?]["')]*(?=\s|$)/g)) {
    const end = m.index + m[0].length;
    if (/^[.!?]/.test(m[0])) {
      // "within 5 ft. of you", "vs. poison"
      if (/\b(?:ft|vs|etc|e\.g|i\.e)$/i.test(text.slice(0, m.index)) && /^\s+[a-z]/.test(text.slice(end))) continue;
      push(end, end, false);
    } else push(m.index, end, /\n\s*\n/.test(m[0]));
  }
  push(text.length, text.length, false);
  return out;
}

/** A pattern whose blanks may be line breaks too, made once: a whole book asks for the same ones. */
const made = new Map();
const rx = (src, flags = 'i') => {
  const key = `${flags}/${src}`;
  if (made.size > 2000) made.clear(); // a pattern may hold the name of a feature
  if (!made.has(key)) made.set(key, new RegExp(src.replace(/ ([?*]?)/g, (_, few) => (few ? '\\s*' : '\\s+')), flags));
  return made.get(key);
};
/** Words that let the damage of a power grow with the level. */
const GROWS_ON = rx('\\bdamage (?:\\w+ ){0,3}?(?:increases?|becomes?|rises?|grows?)\\b[^.]*?(?:\\d+d\\d+[^.]*\\blevel|\\blevel[^.]*\\d+d\\d+)');

// "While you aren't wearing armor" is a rule the sheet knows, and "when you
// reach level 6" is only how the feature arrives.
const NO_LIMIT = rx("(?:while|when|if|as long as) you(?:'re| are|'re not| aren't| are not)?"
  + "(?: not)? (?:wearing|wielding)[^,.;]*|when(?:ever)? you (?:reach|gain|choose|select|finish|hit|make|score|adopt|take this|join|become)[^,.;]*"
  + "|while you(?:'re| are) conscious|if you (?:already|don't already|lack)[^,.;]*|until you (?:finish|complete|take) [^,.;]*", 'gi');
const SOMETIMES = /\b(?:while|when|whenever|(?<!\bas )if|during|as long as|unless|once per|once on)\b[^,.;]*/i;
const LASTS = rx('\\b(?:for (?:up to )?(?:the next )?(?:\\d+|one|ten|an?|the next) (?:rounds?|minutes?|hours?|turns?|days?)|for the duration|until (?:the|your|it|you|this|that)\\b[^,.;]*)');
const FORM = rx('\\b(?:you (?:can )?(?:assume|take on|transform|enter|adopt|become|manifest)\\b[^.]*\\b(?:form|stance|state|shape|aspect)|gain the following (?:benefits|effects))');
// A list all of which the hero simply has.
const GAINS_ALL = rx('^[ ,]*you (?:gain|have) (?:all )?the following (?:benefits|effects)[.:]');
const OFFERS = rx('\\b(?:choose|select|pick|gain|learn|have|use) (?:to )?(?:any |up to )?(?:one|two|three|either)(?: (?:option|benefit|effect|feature|form|aspect)s?)? (?:of|from|between|or)\\b'
  + '|\\bchoose (?:the|a) (?:type|kind|form|aspect)\\b|\\bcorresponding (?:features?|benefits?|effects?)\\b|\\b(?:based on|depend(?:s|ing) on|determined by|according to|correspond(?:s|ing) to)\\b[^.;]*\\b(?:ch(?:o|oo)se|chosen|choice|current|roll\\w*|kind|type|form)\\b|\\b(?:one|two|either) of the following\\b|\\b(?:following|these) (?:options|forms|choices)\\b|\\bchoose (?:either|between|which|one:)|\\bof your choice:');
/* How a feature arrives. Everybody has it at its level, so this is no limit and no rule. */
const KIN = "(?:archetype|oath|domain|circle|college|conclave|patron|pact|path|school|tradition|way|origin|order|bloodline|subclass|specialty|discipline|calling|feature)";
const LVL = '(?:\\d{1,2}(?:st|nd|rd|th) level|level \\d{1,2})';
const OPENERS = [
  // Beside its level any name of the choice will do.
  rx(`(?:when|after|once) you (?:choose|adopt|take|join|select|enter|gain|follow|pick) (?:this|the) (?!stance|form|shape|action)[\\w' -]{2,40}? at ${LVL}(?=,| you\\b| ?$),?`, 'gi'),
  rx(`(?:(?:starting|beginning) )?at ${LVL},? when you (?:choose|adopt|take|join|select|enter|gain|follow|pick) this (?!stance|form|shape|action)[\\w' -]{2,30}?(?=,| ?$),?`, 'gi'),
  rx(`(?:(?:starting|beginning) )?(?:when|after|once) you (?:choose|adopt|take|join|select|enter|gain|swear|follow|pick) (?:this [\\w' -]{0,30}?${KIN}|the (?:[\\w'-]+ ){0,4}?${KIN}(?: of (?:the )?[\\w'-]+(?: [\\w'-]+)?)?)(?: at (?:\\d{1,2}(?:st|nd|rd|th) level|level \\d{1,2})(?=,| you\\b| ?$)|(?=,| ?$)),?`, 'gi'),
  rx('(?:also,? )?(?:(?:starting|beginning|also) )?(?:at|by|from|upon reaching|when you reach|once you reach) (?:\\d{1,2}(?:st|nd|rd|th) level|level \\d{1,2})(?: in this class)?,?', 'gi'),
  rx("^(?:at )?\\d{1,2}(?:st|nd|rd|th)-level [\\w' ]{0,40}feature\\b", 'gi'),
  rx('\\b(?:additionally|in addition|also|furthermore|moreover),?', 'gi'),
];
export const withoutOpeners = (words) => OPENERS.reduce((left, re) => left.replace(re, (m) => ' '.repeat(m.length)), words);
// What may stand between two rules and is none. Never "or": of two one is chosen.
const SMALL = new Set("you your can may and to the a an also then this way it its with as so that of on for by in do be feature ability magical".split(' '));
/** Is there nothing in these words but how it arrives and the small words between rules? */
export const nothingElse = (words) => withoutOpeners(words).toLowerCase().split(/[^a-z0-9']+/).filter(Boolean).every((w) => SMALL.has(w));

const UNREAD = 'words nobody has checked';
// "You carry the cold in you, and you gain ...": said of the hero, and closed before the gift.
const TOLD = /^[\s,]*you(?:r|'re|'ve)?\b[^;:]*(?:,\s+and|;)\s*$/i;
// What a hero does first, as in "You don the mask." The gift may last only as long.
const DEED = /^\s*you (?:put on|pull on|don(?!')|wear|wield|hold|raise|lift|draw|light|ignite|kindle|drink|eat|swallow|speak|say|shout|chant|sing|whisper|unfurl|unleash|summon|call|invoke|awaken|wake|enter|assume|become(?! an? )|transform|turn|open|close|throw|strike|blow|ring|play|touch|burn|sacrifice|pray|meditate|lose|roll|pick|choose)\b/i;
const LIMITS = /\b(?:only|must|(?<!(?:don't|not|longer) )needs?|loses?|unless|if|while|when|whenever|until|once|except|provided)\b/i;
// "Your study of the cold grants you these abilities: You gain ..."
const LISTS = /^[\s,]*you(?:r|'ve)?\b[^:;]*\b(?:benefits|features|traits|abilities|ways|effects)(?: (?:detailed |listed )?below)?:\s*$/i;
const ON_IT = /\b(?:(?:this|that|these|those|the(?= (?:benefit|speed|resistance|boon))) (?:benefits?|speeds?|resistances?|immunit(?:y|ies)|proficienc(?:y|ies)|flight|effects?|traits?|advantages?|boons?|bonus(?:es)?)|robs? you|(?:it|this) (?:only )?(?:works?|applies|functions|holds|lasts|ends|fades|fails|stops))\b/i;
// Of a benefit somebody names in general: the sentence right after it speaks of it, a later one may speak of another.
const NAMED = { speed_grant: /\b(?:this|that|these|the) (?:\w+ )?(?:speeds?|flight)\b/i, speed_bonus: /\b(?:this|that|these|the) (?:\w+ )?(?:speeds?|increase|bonus)\b/i, resistance: /\bth(?:is|ese) resistances?\b/i, immunity: /\bth(?:is|ese) immunit/i, condition_immunity: /\bth(?:is|ese) immunit/i };
// "Your feet are light as leaves: you ...", "Thanks to your old blood, you ...": how the hero came by it.
const FROM_BIRTH = /^[\s,]*(?:(?:you|your [\w' -]{2,40}?)(?:'re|'ve| are| is| have| has| were| was)\b(?! (?:in|on|under|at|within|near|inside|outside|below|above|\w+(?:ed|ing))\b)[^;:.]*:|(?:thanks to|because of|born (?:in|of|to|on|under)|raised (?:in|by|on|among)|as an? (?:son|daughter|child|heir|scion|student|pupil) of)\b[^;:,]*,)\s*$/i;
const BY_BIRTH = /^\s*(?:,? (?:thanks to|because of) (?:the|your)\b[^,;:.()]*|,? ?\(your\b[^().]*\))\s*[.]?\s*$/i;
const TAKES_BACK = /\b(?:only|los(?:e|es|t|ing)|no longer|end|ends|until|unless|except|doesn't(?! need)|don't(?! need)|does not|do not|can't|cannot|must|robs?|suppress\w*|fades?|fails?|stops?|lasts?)\b/i;

/* ---- what another sentence says of a gift ---- */
// Said of the whole feature, or of the one gift before it.
const ALL_OF_IT = "(?:features?|benefits|auras?|traits?|abilit(?:y|ies)|powers?|effects?|gifts?)";
const ONE_OF_IT = `(?:${ALL_OF_IT}|benefit|bonus(?:es)?|increases?|speeds?|flight|resistances?|immunit(?:y|ies)|proficienc(?:y|ies)|advantages?|boons?|protections?|wards?|formula|(?:extra |additional )?(?:attacks?|damage|dice|die))`;
const pointing = (word) => rx(`\\b(?:this|that|these|those|the|such) (?:[a-z']+ )?${word}\\b`);
const TO_ALL = rx(`${pointing(ALL_OF_IT).source}|\\b(?:both|all|either)(?: of)?(?: the| these| those)? (?:${ONE_OF_IT.slice(3, -1)})\\b`);
const TO_ONE = pointing(ONE_OF_IT);
const TO_IT = /\b(?:it|this|them)\b/i;
// Words that widen a rule or say that nothing is asked: no limit, whatever they hold.
const WIDENS = rx("\\b(?:not )?even (?:if|when|while|though|as|at|in|by|under|during|on|after)\\b[^,.;]*|\\bas (?:if|though)\\b[^,.;]*|\\b(?:whether|regardless|no matter)\\b[^,.;]*|\\bnot only\\b|\\bonly (?:makes?|seems?|looks?)\\b|\\b(?:don't|do not|doesn't|does not|no longer|never) (?:need|have to|require)\\b|\\b(?:never|can't|cannot|can not) (?:be )?(?:los(?:e|es|t)|suppressed|dispelled|removed|taken|disarmed|ended|fades?|dies?)\\b|\\bif you already\\b[^,.;]*|\\bunless you (?:choose|want|wish|decide)\\b[^,.;]*|\\bmust have (?:been|[a-z]+ed)\\b(?![^.]*\\b(?:to (?:benefit|gain|use|keep|do)|in the (?:last|past))\\b)"
  + "|\\bmust (?:love|like|hate|mean|think|seem|feel|look|know|run in)\\b|^\\W*not (?:everyone|everybody|every [a-z]+|all|many) (?:is|are|has|have|can|gets?)\\b|\\bonly (?:a )?few\\b", 'gi');
const TAKEN_BACK = /\b(?:only|takes? (?:this|that|it|the)\b[^.]*\b(?:from you|away)|exceptions?|forfeit\w*|unless|except|los(?:e|es|t|ing)|no longer|negat\w*|suppress\w*|vanish\w*|gone|ceas\w+|ignor\w*|bypass\w*|overcom\w*|quench\w*|cancel\w*|strips?|undo\w*|robs?|breaks?|requires?|must|no (?:effect|benefit|use|help|good|protection)|useless|worthless|inactive|disappears?)\b/i;
const NOT_THEN = /\b(?:not|never|\w+n't|cannot|none|immune|unaffected|instead|costs?|ends?|fades?|fails?|stops?|lasts?|drops?|dies|halved)\b/i;
const AT_TIMES = /\b(?:if|when|whenever|while|until|after|during|once|as long as|provided|at (?:night|dawn|dusk|day))\b/i;
const IT_HOLDS = rx("\\b(?:it|this|that|which) (?:only |also |then )?(?:does not |doesn't |won't |will not |no longer |never )?(?:works?|appl(?:y|ies)|functions?|drops?|returns?|holds?|lasts?|ends?|fades?|fails?|stops?|counts?|helps?|protects?|is active)\\b|\\byou (?:only )?(?:can't |cannot |don't |do not )?(?:have|gain|use|add|get|keep|benefit from) (?:it|this|them)\\b");
const ITS_END = /\b(?:dies?|fades?|ends?|sleeps?|(?:goes|burns|runs) (?:out|cold|dark)|(?:is|are) (?:spent|gone|lost|quenched)|breaks?|vanish(?:es)?|wanes?)\b/i;
const ITS_HOUR = /\b(?:at|after|until|when|if|by|while|during|once)\b/i;
const ASKED = rx("\\b(?:must|only|unless|requires?|provided|exceptions?)\\b|^\\W*(?:not |for (?:this|it|that) to |to (?:benefit|gain|use|keep|do)\\b)|^\\W*you(?: also)? (?:need|have to)\\b|\\b(?:you )?(?:can't|cannot|can not) (?:be [a-z]+ing|wear|wield|carry|hold|benefit|use|fly|climb|swim|burrow)\\b");
const LEFT_OUT = rx("\\b(?:not|none|never|no|instead|half|double|twice|immune|unaffected|vulnerab\\w+)\\b");
const OF_NUMBERS = /\d|\b(?:damage|reduced|bonus|attacks?|rolls?|armou?r|weapons?|take none)\b/i;
/** What people tell of the past and of each other. */
const HEARSAY = rx('^[ ,(]*(?:they|people|some|many|old [a-z]+|the [a-z]+) (?:say|tell|claim|believe|whisper)s?\\b|^[ ,(]*(?:it is said|legends?|stories)\\b');
const TALE = /\b(?:they say|it is said|legends?|remember\w*|recall\w*|believ\w*|know[ns]?|taught|was|were|had)\b/i;
const FIRST_IF = /^[\s,(]*(?:and |but |also,? )?(?:if|when|whenever|while|once|after|each time|as long as|until|during|on|at)\b[^,;]*,\s*/i;
const RULE_OF_ITS_OWN = rx("^[ ,(]*(?:(?:also|then|additionally|in addition|and|furthermore|moreover),? )?(?:you(?: also| now| always)? (?:can(?!'t)|may|gain|have(?! to\\b)|add|learn|know|regain|roll|deal|make|take|score|choose|use|cast|move|are|become|get|ignore|don't)\\b|you(?:'re|'ve)\\b|your .*\\b(?:increases?|equals?|is|are|deals?|scores?|counts?)\\b|(?:an?|any|each|every|one|the) (?:[a-z]+ ){0,2}(?:creatures?|targets?|enem(?:y|ies)|all(?:y|ies)|foes?|attackers?)\\b)");
const SAVED_FOR = rx(`\\b(?:must|has to|have to) (?:also |then |immediately )?(?:make|succeed|roll|use|spend|choose|decide|pick|finish|repeat)\\b`);
const AGAIN = rx("\\bagain (?:until|unless|before)\\b|\\bbefore you can\\b.*\\bagain\\b|\\b(?:regain|recover)\\b.*\\brest\\b");
/** Is a sentence a rule for something else, so that what follows may be about that? */
const isOther = (t) => { const main = t.replace(FIRST_IF, ''); return SPOKEN_ACTION.test(t) || SAVED_FOR.test(t) || (RULE_OF_ITS_OWN.test(main) && !/\b(?:must|only|unless)\b/i.test(main)); };
/* What is told of the past is a tale, whatever it says of a when. "You have fed", "are bloodied" and "a cursed blade" are not past. */
const PAST = /\b(?:was|were|had|did)\b|\b(?=\w)(?<!\b(?:have|has|is|are|am|be|been|being|gets?|becomes?|remains?|when|if|once|while|until|not|and|or|the|an?|your|its?|their|of|in|with|by|under|to|too|never|always|\w+ly)\s+|'(?:ve|re|s)\s+|,\s*)(?!(?:need|bleed|feed|speed|seed|breed|indeed|hundred|sacred|exceed|proceed|succeed|shed|spread)\b)(?:\w{2,}ed|came|fell|took|gave|made|went|woke|grew|became|found|saw|held|stood|told|heard|felt|kept|lost|won|ran|rose|sank|swore|slew|bore|chose|spoke|broke|drew|drank|ate|began|brought|taught|met|sent|struck|knew|thought|learnt|left(?! (?:hand|arm|eye|foot|side|leg)))\b/i;
const NIGHT = '(?:nightfall|night|dusk|dawn|noon|midnight|sunset|sunrise|twilight|daybreak|moonlight|sunlight|daylight|starlight|darkness|(?:full |new )?moon|sun|dark|cold|heat|water|wind|rain|snow|storms?|fog|winter|summer|spring|autumn)';
const AT_NIGHT = `\\b(?:at|by|in|under|during|after|before|until|from) (?:the |a |an )?(?:[a-z]+ )?${NIGHT}\\b`;
const A_WHILE = '(?:about |up to |only |just )?(?:\\d+|an?|one|two|three|ten|several|(?:a )?few) (?:rounds?|turns?|minutes?|hours?|days?)';
const WHEN_SO = rx(`\\b(?:if|when|whenever|while|once(?! (?:an?|per|every|each|in)\\b)|until|till|after|before|during|as long as|so long as|as soon as|each time|every time)\\b|${AT_NIGHT}|\\bfor ${A_WHILE}\\b|\\b(?:each|every) (?:day|morning|evening|${NIGHT})\\b`);
const OPENING = rx(`^[ ,(]*(?:and |but |then )?(?:(?:if|when|whenever|while|once|after|before|until|during|as long as|so long as|as soon as|each time|every time|under|beneath|amid|among|near|upon|beside|inside|with|in (?!(?:time|truth|fact|short|secret|your|their|its)\\b)|on (?!your\\b)) ?[^,;]+|${AT_NIGHT}),`);
// How the hero comes to be one of them is nothing that comes and goes.
const ARRIVAL = rx("^[ ,(]*(?:when|once|after|as) you (?:(?:reach|gain|choose|select|join|adopt|follow|swear|take|complete|begin) (?:this|the|your)\\b|become an? )[^,;]*,");
const mainOf = (t) => t.replace(OPENING, '').replace(FIRST_IF, '');
/** A rule for something else, with a number or a deed in it. What stands behind a "when" is no part of the rule. */
const isRule = (t) => isOther(mainOf(t).replace(/(?<=\w )(?:when(?:ever)?|if|once|while|until|as long as|as soon as)\b.*/i, '')) && (RULEY.test(mainOf(t)) || rx('\\byou (?:can|may|learn|know|regain)\\b').test(t));
const LONG_WORK = rx('\\bafter (?:[a-z]+ ){0,2}(?:years?|decades?|centuries|generations|training|practice)\\b[^,;.]*', 'gi');
const plainWords = (said) => withoutOpeners(said).replace(WIDENS, (m) => ' '.repeat(m.length)).replace(LONG_WORK, (m) => ' '.repeat(m.length));
/** "When night falls, your eyes turn silver.": a moment that is set, and the gift that follows may hold only in it. */
function setsScene(said) {
  const t = plainWords(said);
  if (ARRIVAL.test(t) || AGAIN.test(t) || HEARSAY.test(t) || PAST.test(said) || /\b(?:born|must have been)\b/i.test(said) || isRule(t)) return false;
  return OPENING.test(t) || rx(AT_NIGHT).test(t) || (WHEN_SO.test(t) && (!/^[\s,(]*you\b/i.test(t) || /[,;] (?:and |but )?(?:if|when|whenever|once|after|while)\b/i.test(t)));
}
// How a thing looks or sounds at times takes nothing from the hero.
const LOOKS = rx('\\b(?:glows?|echo(?:es)?|shines?|gleams?|glitters?|sparkles?|shimmers?|flickers?|hums?|sings?|whispers?|murmurs?|sighs?|growls?|purrs?|smells?|looks?|seems?|feels?|sounds?|tastes?|tingles?|itch(?:es)?|aches?|rings?|trembles?|shivers?|quivers?|stirs?|follows?|watch(?:es)?|answers?|bows?|hangs?|settles?|leans?|bends?|remembers?|laughs?|smiles?|dances?|sways?|rustles?|crackles?|hiss(?:es)?|steams?|smokes?|pulses?|throbs?|reminds?|is (?:an?|the) [a-z]+|(?:is|are|turns?|goes|grows?|becomes?) (?:[a-z]+ )?(?:red|blue|green|gold|golden|silver|white|black|grey|gray|violet|amber|pale|bright|brighter|warm|warmer))\\b');
/** "The wings crumble at sunrise", "It leaves you when you stop": something of the gift, and a time at which it changes. */
function endsAtTimes(said) {
  const t = plainWords(said);
  if (ARRIVAL.test(said) || /^[\s,(]*(?:your|the) (?:friends?|allies|companions?|people|family|children|enemies|foes)\b/i.test(t)) return false;
  const main = mainOf(t);
  if (!WHEN_SO.test(t) || PAST.test(t) || isRule(t) || LOOKS.test(main) || /\b(?:die|dead|death)\b/i.test(t)) return false;
  // "If a creature misses you, it takes ...": that is the creature.
  if (/^[\s,(]*(?:it|they|its|their)\b/i.test(main) && rx(`\\b(?:${FOES}|${NO_FOE})\\b`).test(t.slice(0, t.length - main.length))) return false;
  return /^[\s,(]*(?:(?:but|and|yet|then|however),? )?(?:the|it|its|they|this|that|these|those|your|both|all)\b/i.test(main)
    || (/^[\s,(]*you (?!can\b|may\b)/i.test(main) && /\b(?:again|back|return|revert|slow|sink|stop|weaken|tire)\b/i.test(main));
}
/** "This applies to ranged attacks": what it is good for, and so not for all. */
const GOOD_FOR = rx(`^[ ,(]*(?:it|this|that|they|these|(?:the|this|that|these|those) (?:[a-z']+ )?${ONE_OF_IT}) (?:also )?(?:works?|appl(?:y|ies)|functions?|holds?|helps?|protects?|counts?|extends?|covers?|(?:is|are)(?= (?:for|against)\\b))(?: you)? (?:to|against|in|at|on|with|for|from|within|near|under|by|over|outside|inside)\\b(?! (?:all|any|every|each|both|either|you)\\b)`);
/** "Prayer undoes it", "It does nothing against magic", "The blessing passes with the season". */
const UNDONE = rx(`\\b(?=[a-z])(?<!n't |not |never )(?:slows?|grounds?|defeats?|shatters?|breaks?|undo(?:es)?|melts?|pierces?|weakens?|destroys?|ruins?|smothers?|dulls?|spoils?) (?:you|it|them|the (?!silence\\b)[a-z]+)\\b|^[ ,]*(?:it|this|that|they|the [a-z]+) (?:(?:does|do) nothing\\b|(?:is|are) (?:only )?(?:true|so)\\b|(?:passes|goes|leaves|departs) (?:with|away)\\b)`);
/** "You can keep them up for a number of minutes ..." */
const KEPT_UP = rx('\\byou (?:can |may )?(?:only )?(?:keep|hold|maintain|sustain|use|wear|bear) (?:it|them|this|these|the [a-z]+|your (?!breath)[a-z]+)\\b[^.]*\\b(?:for|up to)\\b[^.]*\\b(?:rounds?|turns?|minutes?|hours?)\\b');
// What people call the thing that gives it.
const BODY = { speed_grant: 'wings?|feathers|flight|claws|talons|gills|fins|speeds?', speed_bonus: 'speed', resistance: 'resistances?', immunity: 'immunit(?:y|ies)', condition_immunity: 'immunit(?:y|ies)', ac_bonus: 'ac|armou?r class' };
/**
 * Does this sentence limit a gift that another sentence gives? `near` is whether it
 * may speak of that gift by "it" or by "this bonus", `free` whether nothing but the
 * gift stands before it that a bare "You must ..." could be about. What tells a
 * story, tells the uses or is a rule of its own limits nothing.
 */
function limits(said, { near = true, free = true, type = null } = {}) {
  const t = said.replace(WIDENS, (m) => ' '.repeat(m.length));
  if (near && (KEPT_UP.test(t) || (UNDONE.test(t) && !PAST.test(t) && !isRule(t)))) return true;
  if (AGAIN.test(t) || rx('^ ?you can (?!only)[^.]*$').test(t) && !TAKEN_BACK.test(t.replace(/\b(?:suppress|cancel|end)\b/i, ' ')) && !AT_TIMES.test(t)) return false;
  if (HEARSAY.test(t) && !OF_NUMBERS.test(t)) return false;
  const body = Boolean(BODY[type]) && rx(`\\b(?:the|this|that|these|those|your) (?:[a-z]+ )?(?:${BODY[type]})\\b`).test(t) && !isRule(t);
  if (near && GOOD_FOR.test(t)) return true;
  if ((near || free || body) && endsAtTimes(t)) return true;
  if (body && /\b(?:(?:can't|cannot|can not|do not|don't|does not|doesn't|won't|will not) (?!be\b|need\b)|(?:can't|cannot) be [a-z]+ing\b)/i.test(t)) return true;
  const opens = FIRST_IF.exec(t)?.[0] || '';
  const main = t.slice(opens.length);
  const named = (near ? TO_ONE : TO_ALL).exec(main);
  if (named && (TAKEN_BACK.test(main) || NOT_THEN.test(main) || AT_TIMES.test(main.slice(named.index)))) return true;
  if (near && TO_IT.test(main) && (TAKEN_BACK.test(main) && !SAVED_FOR.test(main) || (IT_HOLDS.test(main) && (NOT_THEN.test(main) || AT_TIMES.test(main.slice(IT_HOLDS.exec(main).index)))))) return true;
  if (free && ITS_END.test(main) && ITS_HOUR.test(t) && !/^[\s,(]*you\b/i.test(main) && !isOther(t) && !(TALE.test(t) && !/\byour?\b/i.test(t))) return true;
  // Wings that hold for a turn are not the speed the sheet would show.
  if (near && /\byou (?:fall|drop|plummet)\b(?! (?:asleep|in\b))/i.test(main)) return true;
  // "When you do, ..." has its own moment, and what is asked then is asked of that.
  if (!free || opens || SAVED_FOR.test(t)) return false;
  const tale = TALE.test(t) && !/\byour?\b/i.test(t) && !OF_NUMBERS.test(t);
  if (tale) return false;
  if (rx('\\byou(?: also)? (?:take (?:double|twice|extra|more)|have vulnerab\\w+|are vulnerable)\\b').test(t)) return true;
  if (isOther(t)) return false;
  return ASKED.test(t) || (near && OF_NUMBERS.test(t) && (LEFT_OUT.test(t) || (NOT_THEN.test(t) && AT_TIMES.test(t))));
}

// What ends any aura.
const AWAKE = rx("^ ?you must be conscious(?: (?:to (?:grant|give|gain|use) (?:this|these) \\w+))? ?[.]$|\\b(?:if|when|while) you(?:'re| are)? (?:not )?(?:conscious|incapacitated|unconscious|die|dead)(?: or (?:incapacitated|unconscious|die|dead))?");

/* ---- numbers that grow ---- */
const GROWN = 'it grows with the level';
const AT_LVL = '(?:(?:the )?(\\d{1,2})(?:st|nd|rd|th)(?:[ -]level)?|level (\\d{1,2}))(?: in this class)?(?: on(?:wards?)?\\b)?';
const COME = '(?:at|from|by|on reaching|upon reaching|(?:when|once|after) you reach|(?:starting|beginning) at)';
const MUCH = '\\+?(\\d*d\\d+|\\d+|one|two|three|four|five|six|twice)\\b(?: (?:feet|ft\\.?|times|attacks|uses|(?:[a-z]+ )?damage))?';
const GROW_WORD = '(?:increases?|becomes?|rises?|grows?|improves?|changes?|goes up|turns? into|doubles?)';
// What grows, by the kind of rule: "the healing increases" is nothing of a speed.
const WHAT_GROWS = { damage_rider: 'damage|die|dice', unarmed_strike: 'damage|die|dice|strikes?', speed_bonus: 'bonus|increase|speed', extra_attacks: 'attacks?', resource: 'uses?|times',
  hp_bonus: 'bonus|increase|maximum', self_help: 'amount|healing|hit points?|number|die|dice', save_bonus: 'bonus(?:es)?|increase', initiative_bonus: 'bonus(?:es)?|increase', attack_bonus: 'bonus(?:es)?|increase',
  speed_grant: '(?<!walking )speed|flight', damage_bonus: 'bonus(?:es)?|increase|damage', spell_dc: 'bonus(?:es)?|increase|dc', ac_bonus: 'bonus(?:es)?|increase', crit_range: 'range' };
const GROWTH_TALK = new Set('the this that it these those both bonus bonuses increase increases increased to become becomes rise rises grow grows improve improves change changes turn turns into die dice damage extra additional speed a an and then also your number of attack attacks attack feet is are which for in class when you can make use uses this feature deal instead level unarmed strikes strike amount healing hit points point temporary total maximum dc spell save'.split(' '));
/**
 * "You have two uses from 6th level, and three from 14th", "at 6th level you can use it twice and at 14th level three times",
 * "at 9th level you gain two additional uses": the steps of a pool in a sentence that may say more, or null. `first` is
 * how often it goes before. A number counts only where the words say that it is one of uses: "you gain 5 hit points when you use it" is none.
 */
function moreUses(words, name, after, first) {
  const steps = [];
  let left = words;
  const take = (src, l, n, more = null) => { left = left.replace(rx(src, 'gi'), (...m) => { steps.push([Number(m[l] || m[l + 1]), numberOf(/^another$/i.test(m[n]) ? 'one' : m[n]), more !== null && Boolean(m[more])]); return ' '; }); };
  const some = '(twice(?! as\\b)|two|three|four|five|six|\\d+)';
  const beyond = `(an|another|one|two|three|four|five|\\d+)( additional| more| extra|(?<=another))`;
  const times = '(?: times?| uses?)\\b(?: of (?:it|this \\w+))?';
  // Bare numbers only where nothing else is counted: "and three from 14th", "to three at 14th level".
  const count = `(?:${some}(?:${times}|(?<=twice)))`;
  const own = String(name || 'x').replace(/s?$/, '').replace(/[^\w' -]/g, '.');
  const it = `(?:it|so|this|that|the spell|this (?:feature|ability|spell|power)|(?:your |the )?${own}s?(?: feature| ability)?)`;
  const you = `(?:you (?:can |may )?(?:also |now |then |instead )?(?:use|cast|do|have|gain|take|activate|get) )?(?:${it} )?`;
  take(`\\b${beyond}${times}(?: (?:starting |beginning ))? ?${COME} ${AT_LVL}`, 3, 1, 2);
  take(`${COME} ${AT_LVL},? ${you}\\b${beyond}${times}`, 1, 3, 4);
  take(`\\b${count} (?:starting |beginning )?${COME} ${AT_LVL}`, 2, 1);
  take(`${COME} ${AT_LVL},? ${you}\\b${count}`, 1, 3);
  if (!steps.length) return null;
  take(`\\b${some} (?:starting |beginning )?${COME} ${AT_LVL}`, 2, 1);
  take(`${COME} ${AT_LVL},? (?:to )?${some}(?= ?(?:[,.;]|$|and\\b|between\\b|per\\b))`, 1, 3);
  // "And another at 14th", "and again at 14th level": a step nobody took.
  if (/\b(?:twice(?! as\b)|(?:three|two|four|\d+) times|another|again|additional uses?|more uses?)\b/i.test(left.replace(rx(`\\b(?:before|until|unless)\\b.*$`), ' '))) return null;
  steps.sort((a, b) => a[0] - b[0]);
  let had = first;
  for (const s of steps) { if (s[2]) s[1] += had; had = s[1]; }
  return steps.every(([l, n], i) => l <= 20 && l > (i ? steps[i - 1][0] : after) && n > (i ? steps[i - 1][1] : first)) ? steps.map(([l, n]) => [l, n]) : null;
}
const SLOT_LEVEL = '\\bspell slots? of (?:at least )?(?:level \\d|\\d(?:st|nd|rd|th)[ -]level)(?: or (?:higher|above|lower))?|\\b(?:\\d(?:st|nd|rd|th)[ -]level|level \\d)(?: or (?:higher|above|lower))? (?:spell|slot)s?(?: slots?)?';
/** Do these words let a rule of this kind grow with the level? */
function growsHere(said, kind) {
  const what = WHAT_GROWS[kind];
  // "Unless you expend a spell slot of 5th level or higher" is a price.
  // "The number of times each creature can be healed" counts something else.
  const words = kind === 'resource' ? said.replace(rx(SLOT_LEVEL, 'gi'), ' ').replace(rx(`\\btimes (?:an?|each|any|the|one) (?:[a-z]+ )?(?:${FOES}|${NO_FOE})\\b`, 'gi'), ' ') : said;
  if (!what || !/\blevels?\b|\d(?:st|nd|rd|th)\b/i.test(words)) return false;
  return rx(`\\b(?:${what})\\b[^.;]*\\b(?:${GROW_WORD}|is|are)\\b|\\b(?:it|this|that|which|and|these) (?:also |then )?${GROW_WORD}\\b`).test(words)
    || (kind === 'resource' && rx(`${AT_LVL}[^.;]{0,160}(?:\\b(?:use|do|cast) (?:it|this|so|this \\w+)(?: (?:up to|a total of))? (?:twice(?! as\\b)|\\w+ (?:additional |more |extra )?times|once more|(?:more|as) often|again|at will|any number)|\\b(?:additional|more|extra|another|unlimited) (?:uses?|times?)\\b|\\b(?:second|third|fourth|fifth) (?:use|time)\\b|\\buses? (?:of (?:it|this \\w+) )?(?:equal|as many)\\b)|\\b(?:additional|more|extra|another) (?:uses?|times?)\\b[^.;]{0,160}${AT_LVL}|^[ ,]*(?:and |or )?${MUCH} ${COME} ${AT_LVL}`).test(words))
    || (kind === 'extra_attacks' && rx(`${AT_LVL}[^.;]*\\battack ${MUCH}`).test(words))
    || (/\binstead\b/i.test(words) && rx(`\\b${MUCH}`).test(words) && rx(AT_LVL).test(words));
}
/** "It becomes 1d8 at 6th level and 1d10 at 14th": [[6, "1d8"], [14, "1d10"]], or null where a word of it is not known. `after` is the level it starts from. */
function stepsIn(words, after, name = '') {
  // "You can use your Ember Song twice between rests": the name of it, and by when it comes back, are no words that change a step.
  let left = words.replace(rx('\\b(?:between|per|before (?:you )?(?:finish(?:ing)?|tak(?:e|ing))) (?:an? )?(?:(?:short|long)(?: or (?:short|long))? )?rests?\\b', 'gi'), ' ');
  const known = new Set(name.toLowerCase().split(/[^a-z']+/).flatMap((w) => [w, w.replace(/s$/, '')]));
  const out = [];
  const take = (src, level, much, between) => { left = left.replace(rx(src, 'gi'), (...m) => { out.push([Number(m[level] || m[level + 1]), m[much]]); return ` ${m[between] || ''} `; }); };
  take(`${MUCH} ${COME} ${AT_LVL}`, 2, 1);
  if (!out.length) take(`${COME} ${AT_LVL},? ([^.;\\d]*?)${MUCH}`, 1, 4, 3);
  const rest = left.toLowerCase().replace(rx(`\\b(?:${DMG_RE})\\b`, 'gi'), ' ').split(/[^a-z0-9']+/).filter(Boolean);
  if (!out.length || !rest.every((w) => GROWTH_TALK.has(w) || known.has(w)) || /\bby\b|\bagain\b/i.test(words)) return null;
  const steps = out.map(([l, n]) => [l, /d/i.test(n) ? n.toLowerCase().replace(/^d/, '1d') : numberOf(n)]).sort((a, b) => a[0] - b[0]);
  return steps.every(([l], i) => l <= 20 && l > (i ? steps[i - 1][0] : after)) ? steps : null;
}
// The most a bonus of each kind may be (effects.js), for those that take steps.
const STEPPED = { save_bonus: 5, initiative_bonus: 20, attack_bonus: 10, damage_bonus: 20, hp_bonus: 200, spell_dc: 5, speed_bonus: 120 };
/**
 * A rule with the steps it grows by, as the rules that say so: one with steps in
 * it, or a better one from a later level on. Null where the kind can hold none.
 */
function grownRules(effect, steps, from) {
  const rises = (first) => steps.every(([, n], i) => typeof n === 'number' && n > (i ? steps[i - 1][1] : first));
  if (STEPPED[effect.type]) return typeof effect.value === 'number' && rises(effect.value) && steps.at(-1)[1] <= STEPPED[effect.type] ? [{ ...effect, value: [[from, effect.value], ...steps] }] : null;
  if (effect.type === 'resource') return /^\d+$/.test(effect.max) && rises(Number(effect.max)) ? [{ ...effect, max: [[from, Number(effect.max)], ...steps] }] : null;
  // Of two of these the better one counts.
  if (effect.type === 'extra_attacks') return rises(effect.value) && steps.at(-1)[1] <= 4 ? [effect, ...steps.map(([l, n]) => ({ ...effect, value: n, minLevel: l }))] : null;
  if (effect.type === 'unarmed_strike') return steps.every(([, n]) => typeof n === 'string') ? [effect, ...steps.map(([l, n]) => ({ ...effect, die: n, minLevel: l }))] : null;
  return null;
}

/**
 * Why the words around a rule may make it hold only at times, or null. `lead` and
 * `tail` are the words before and after it in its sentence, with the other gifts
 * blanked. What nobody listed is doubted: a sheet that has "At night, ..." on
 * all day is wrong without saying so.
 */
function around(lead, tail) {
  if (!nothingElse(lead)) {
    const left = withoutOpeners(lead).replace(/^\s*(?:\w+ )?proficienc(?:y|ies)\s+$/i, ' ')
      // Something else the hero simply has, and nothing the gift waits for.
      .replace(/^[\s,]*your (?:walking )?speed (?:can't|cannot|can not) be (?:reduced|lowered|halved),? and\s*$/i, ' ');
    if (left.trim() && !(TOLD.test(left) || LISTS.test(left) || FROM_BIRTH.test(left)) || DEED.test(left) || LIMITS.test(left)) return UNREAD;
  }
  const t = tail.replace(rx("^ ?,? ?(?:if|unless) you (?:already|(?:don't|do not|lack)(?: already)?) ?(?:have|know|possess)?(?: (?:it|them|that|this)(?: (?:spell|cantrip|proficiency))?)?(?: already)?(?=[ .,;)]|$)"), '');
  if (/\b(?:must|only)\b/i.test(t)) return UNREAD;
  if (BY_BIRTH.test(t) && !LIMITS.test(t)) return null;
  // "; your wings can't carry you in heavy armor"
  const more = /^\s*(?:;|,? ?and)\s*(?=your?\b)/i.exec(t);
  const beside = more && t.slice(more[0].length);
  if (more && (/;/.test(more[0]) ? limits(beside) : limits(beside, { free: false }) || ASKED.test(beside.replace(WIDENS, ' ')))) return UNREAD;
  if (more && (/;/.test(more[0]) && /\b(?:not|never|no|cannot|\w+n't)\b/i.test(t.replace(WIDENS, ' ')))) return UNREAD;
  if (nothingElse(t) || rx("^ ?[,;-]? ?and (?:also )?(?:you|your|you're|you've|can|cannot|can't|gain|have|know|learn|are|become|when|whenever)\\b(?! lose\\b)").test(t)
    || (rx("^ ?, and (?:the|any|each|every|another|other)\\b").test(t) && !LIMITS.test(t) && !TAKES_BACK.test(t))
    // The rest of a list of trainings, and how a spell is reckoned: rules nobody read, and no limit.
    || rx("^(?: ?,? ?(?:and )?(?:with )?(?:improvised weapons|(?:one|two) (?:other )?(?:[a-z']+ ){0,3}?(?:gaming sets?|musical instruments?|tools?|languages?)(?: of your choice)?))+ ?[.]?$").test(t)
    || rx('^ ?, (?:using [a-z]+ as your spellcasting (?:ability|modifier)|which (?:is|are|count) (?:considered |as )?(?:an? )?[a-z]+ (?:weapons?|spells?|cantrips?)(?: for you)?) ?[.]?$').test(t)
    // A new sentence whose stop was lost. "Rolls you make at sea" goes on.
    || rx('^ ?(?:; ?[Yy]|Y)our?\\b(?! (?:lose|must|need)\\b)', '').test(t)) return null;
  return UNREAD;
}

const A_CHOICE = rx('\\b(?:cho(?:se|ose|ice|sen|osing)|pick|select\\w*|decid\\w*|either|one of|depend\\w*|based on|determin\\w*|roll\\w*|random\\w*|which(?:ever)?|options?|kinds?|types?|forms?|styles?|stances?|aspects?|variants?|infusions?|invocations?|maneuvers?|disciplines?|current\\w*|chang(?:es|ing) (?:with|by|each|every)|var(?:y|ies)|moods?)\\b|\\beach (?:[a-z]+ ){1,3}(?:has|have|gives?|grants?|brings?|offers?|holds?)\\b');
const BULLET = /^[\u2022\u25cf\u25aa\u00b7-]\s*/;
const HEADING = /^(?:[\u2022\u25cf\u25aa\u00b7-]\s*)?[A-Z][\w'-]*(?: [\w'-]+){0,3}\.$/;
const NO_ITEM = /^(?:\w+ )?Proficienc(?:y|ies)\.$/i;
const HAS_ALL = rx('\\b(?:gain|have|get|receive|granting you|grants? you|giv(?:es|ing) you) (?:all (?:of )?)?(?:the following|these)\\b|\\bfollowing (?:benefits|features|traits|abilities|proficiencies)\\b|\\bthese benefits\\b');
/** For each sentence the item of a list it stands in, or -1. One item is no list, and one all of which the hero has is no choice. */
function itemsOf(sentences, name = '', bold = []) {
  const starts = (is) => sentences.map((s, i) => (is(s) ? i : -1)).filter((i) => i >= 0);
  const bullets = starts((s) => BULLET.test(s.text));
  // A name in bold letters is a heading, however long it is.
  const heads = bullets.length > 1 ? bullets : starts((s) => HEADING.test(s.text) || (/[.:]$/.test(s.text) && s.text.length < 62 && bold.some((b) => b <= s.from && s.from - b < 8 && !PART_NAMES.test(s.text)))).filter((i) => !NO_ITEM.test(sentences[i].text) && sentences[i + 1] && !HEADING.test(sentences[i + 1].text));
  // Something has to let the hero choose. Two powers under two names are two powers.
  const before = sentences.slice(0, heads[0]).map((s) => s.text.replace(rx('\\b(?:choose|pick|select) (?:an?|one|two|three|any|up to \\w+) (?:[a-z]+ )?(?:spells?|cantrips?|creatures?|targets?|weapons?|skills?|points?|allies|ally|foes?|enem(?:y|ies)|objects?)\\b(?! ?:)', 'gi'), ' ')).join(' ');
  const lets = A_CHOICE.test(`${name}. ${before}`) || LISTED_THINGS.test(before) || sentences.some((s) => rx('\\b(?:choose|pick|select|gain|have|learn|use|know) (?:only )?(?:one|two|three|any)(?: of (?:these|those|them|the (?:above|following))| ?[.:]?$)|\\b(?:only|just) one\\b|\\bone [a-z]+ at a time\\b').test(s.text));
  if (heads.length < 2 || sentences.slice(0, heads[0]).some((s) => HAS_ALL.test(s.text) && !rx('\\b(?:choose|pick|select|one|two) (?:one |two |any |either )?(?:of|from|between) (?:the following|these)\\b|\\bone of the following\\b').test(s.text)) || !lets) return sentences.map(() => -1);
  return sentences.map((_, i) => heads.findLast((h) => h <= i) ?? -1);
}

/* ---- which sentences belong to a deed ---- */
// "When you ...", "once per turn when ...", "after you ...": the moment of something else.
const TRIGGER = rx("^[ ,]*(?:(?:also|then|finally|lastly|and|but|or|likewise|similarly|again),? )*(?:(?:the first time|once|twice) (?:per|a|each|every|on each of your|during each of your|on (?:a|your)|in a) turns?\\b|the (?:first|next) time\\b|(?:when|whenever|each time|every time|(?:immediately |directly |right )?after) (?:you|your)\\b|(?:if|when|whenever) you (?:cast|score|take the)\\b|(?:if|when(?:ever)?|each time) (?:an?|any|another|the|that) (?:[\\w'-]+ ){0,3}?(?:creature|enemy|foe|attacker|target)s? (?:[^,;]*? )?(?:hits?|attacks?|damages?|misses|targets?|strikes?) you\\b)([^,;]*)");
const NO_ECHO = new Set('you your when whenever each time after once turn turns this that with from into your their creature creatures target targets action bonus reaction feature ability attack attacks hits would have does make made take takes uses used using weapon spell damage more than while first every per'.split(' '));
const stemsOf = (t) => [...t.toLowerCase().matchAll(/[a-z]{4,}/g)].map((m) => m[0]).filter((w) => !NO_ECHO.has(w)).map((w) => w.replace(/(?:ing|ed|es|s|e)$/, '').slice(0, 6)).filter((w) => w.length > 2);
const POINTS_BACK = rx("\\b(?:do(?:es|ing)? (?:so|this|it|that)|(?:this|these|that|those|such) (?:[\\w'-]+ )?(?:way|powers?|effects?|abilit(?:y|ies)|features?|magic|actions?|reaction|manner|options?)|you do\\b(?= ?[,.]|$))\\b");
const DC_ALONE = rx('^[ ,]*(?:the |your )?(?:[a-z]+ ){0,4}?(?:DC|difficulty class)\\b');
// "Range.", "Effect.", "On a Failed Save.": such names part one power, and not one power from another.
const PART_NAMES = /^(?:(?:range|area|targets?|effects?|damage|duration|saves?|saving throw|dc|cost|uses?|limits?|special|action|activation|trigger|requirements?|recharge|description|benefits?|(?:on a )?(?:failed|successful|success|failure|hit|miss)(?: sav(?:e|ing throw))?|at (?:higher|later) levels?|higher levels?)\W*)+$/i;
/** A name alone in its line, as pages out of a PDF have it: "Ember Ward". */
const LONE_HEAD = /^(?:[A-Z][\w'\u2019!?-]*|of|the|and|in|to|a|an|for|with|from|on)(?: (?:[A-Z][\w'\u2019!?-]*|of|the|and|in|to|a|an|for|with|from|on)){0,6}$/;
const isLoneHead = (t) => t.length < 60 && LONE_HEAD.test(t.trim()) && /[a-z]/.test(t) && !PART_NAMES.test(t.trim());
/**
 * For each sentence, does it tell of the deed in sentence `n`? The one with the action does, and those that carry it on:
 * "each creature ...", "on a failed save ...", "the target ...". It ends where another deed begins, at a trigger of
 * its own, at a later level and under another name. `deeds` are the sentences that hold a deed of the hero.
 * What stands before the action is of it as long as nothing else began there, or where the action points back at it.
 */
// What the rules know as a moment of its own. "When you land", "after you speak" are steps of the deed itself.
const EVENT = rx("\\b(?:hits?|attacks?|strikes?|smites?|cast\\w*|spells?|cantrips?|damaged?|rolls?|initiative|crit\\w*|checks?|saves?|saving|turns?|rests?|rounds?|kill\\w*|slay\\w*|reduc\\w+|hit points?|die|dies|death|uses?|using|expend\\w*|spend\\w*|regain\\w*|gain|rag(?:e|ing)|levels?|next|see|hear|wear|wield|hold|carry|are (?!done\\b|finished\\b|there\\b)[a-z]+)\\b|\\byou're\\b");
const SEQUEL = rx("^\\W*(?:(?:also|then|finally|lastly|and|but),? )*(?:(?:when|(?:immediately |directly |right )?after|the first time) you\\b|(?:immediately |directly |right )?after your\\b|when your (?:move|movement|leap|jump|flight|dash|charge|fall)\\b)");
// A wall or a wave does nothing at a time of its own, as a hound does.
const NO_BEAST = /^(?:walls?|waves?|clouds?|fogs?|mists?|storms?|smoke|fields?|spheres?|zones?|circles?|rings?|lights?|flames?|fires?|pillars?|columns?|geysers?|whirl\w+|vort\w+|domes?|barriers?|thickets?|thorns?|vines?|roots?|tendrils?|chains?|spikes?|rifts?|portals?|gusts?|winds?|gales?|tides?|rays?|beams?|rains?|hail|areas?|spaces?|squares?|ground|water|ice|sands?|webs?|nets?|shards?|blades?|bolts?|hands?|swamps?|pits?|traps?|glyphs?|symbols?|auras?|darkness|shadows?|sounds?|songs?|notes?)$/i;
const SHAPED = /\b\d+[ -](?:foot|feet)[ -](?:[\w-]+ ){0,2}?(?:line|cone|cube|sphere|cylinder|radius|square|wide|long|high|tall|thick)\b/i;
const NAMES_FOE = rx(`\\b(?:${FOES})\\b`);
const NAMES_ANY = rx(`\\b(?:${FOES}|${NO_FOE})\\b`);
function deedSentences(sentences, n, { deeds, name = '', heads = [], level = 1 }) {
  const own = sentences[n];
  const echo = new Set(stemsOf(`${own.text} ${name}`));
  // "For 1 minute you are a living tide": what happens in that time has its own moments.
  const lasting = LASTS.test(own.text) && !/\b(?:must|saving throw)\b/i.test(own.text);
  const out = sentences.map(() => false);
  /** Do these words tell of a moment that is not this deed? `i` is the sentence they stand in, `lead` what they follow in it. */
  const apart = (said, i, lead = null) => {
    const m = TRIGGER.exec(withoutOpeners(said.replace(BULLET, '')).trim());
    if (!m) return false;
    const when = m[0];
    if (POINTS_BACK.test(when) || /\byou (?:do|use|activate|cast|take|make) (?:so|it|this|these|that)\b/i.test(when)) return false;
    const hit = i >= n && /^\W*(?:(?:and|then|also),? )*(?:if|when(?:ever)?|(?:immediately |right )?after) you hit\b(.*)$/i.exec(when)?.[1];
    if (typeof hit === 'string' && (!/^ (?:an?|another|any|one) /i.test(hit) || /\bwith (?:it|(?:this|that|the|either|one of (?:these|the)) )/i.test(hit))) {
      const attacks = /\battack/i.test(own.text) || sentences.some((s, k) => k > n && k < i && out[k] && /\bmakes? (?:an?|one|two|three|the) [^.;]*\battack/i.test(s.text));
      // "You swing at a creature. When you hit, it ..."
      if (attacks || (!lasting && /^(?: with (?:it|this|that))?\W*$/i.test(hit) && NAMES_FOE.test(own.text))) return false;
    }
    if (i >= n && !lasting && SEQUEL.test(when) && !EVENT.test(when)) return false;
    return /\bthe next time\b/i.test(when) || !stemsOf(when).some((w) => (lead === null ? echo.has(w) : stemsOf(lead).includes(w)));
  };
  const called = /\b(?:summon|conjure|call forth|animate)s?\b/i.test(own.text);
  const begins = (s, i) => {
    // To keep it up is the same deed.
    if (deeds.has(i)) return !rx('\\b(?:maintain|extend|sustain|prolong|keep up) (?:it|this|the)\\b').test(s.text);
    if (isLoneHead(s.text)) return true;
    // "You summon a hound. The hound can bite": what a thing that was called does of itself, at its own time.
    const thing = called && i > n && /^\W*(?:the|your) (?:[\w'-]+ ){0,2}?([\w'-]+) can\b/i.exec(s.text);
    if (thing && !/^(?:creatures?|targets?|enemy|foe)$/i.test(thing[1]) && !NO_BEAST.test(thing[1]) && !SHAPED.test(own.text) && rx(`\\b${thing[1].replace(/[^\w' -]/g, '.')}\\b`).test(own.text)) return true;
    const later = NEXT_RULE.exec(s.text.slice(0, 60));
    if (later && Number(/\d+/.exec(later[0])[0]) > level) return true;
    return apart(s.text, i);
  };
  /**
   * Something else was told in between, about nobody: "When you are hurt, the note is louder. The creature must ..." is of
   * the deed again. So is "a creature in the net" where the deed throws a net. More of a later level says "also".
   */
  const again = (s, from, i) => {
    const between = sentences.slice(from, i);
    if (deeds.has(from) || isLoneHead(sentences[from].text) || s.para !== own.para || between.some((x) => x.para !== own.para || NAMES_ANY.test(x.text)) || (/\b(?:cast|spell|hit|attack|strike|damage|next time)\w*\b|\bonce per turn\b/i.test(sentences[from].text) && !(NEXT_RULE.test(sentences[from].text) && !/\b(?:when(?:ever)?(?! you reach\b)|if|each time)\b/i.test(sentences[from].text)))) return false;
    if (/\b(?:also|now|instead|additional(?:ly)?|extra)\b/i.test(s.text)) return false;
    if (rx(`^\\W*(?:the|that|those) (?:${FOES})\\b`).test(s.text)) return sentences.some((x, k) => k >= n && k < from && out[k] && NAMES_FOE.test(x.text));
    // Who fails, fails the save of this deed.
    if (/\bon a (?:fail\w*|success\w*)|\b(?:fails?|succeeds?|failing)\b/i.test(s.text) && !rx(`\\b(?:${ABIL_RE})\\b`).test(s.text) && sentences.some((x, k) => k >= n && k < from && out[k] && /\bsav(?:es?|ing throws?)\b/i.test(x.text))) return true;
    const [, place] = rx(`^\\W*(?:an?|each|any|every) (?:${FOES}) ([^.;]*?)\\b(?:must|takes?|makes?|is|has)\\b`).exec(s.text) || [];
    // "Net" is as short as "the", so the words themselves are looked for, with one more or less of them.
    const things = (words) => [...words.toLowerCase().matchAll(/[a-z]{3,}/g)].map((x) => x[0].replace(/s$/, '')).filter((w) => !NO_ECHO.has(w) && !/^(?:the|and|you|can|its?|feet|foot|within|each|one|are|has|who|for|must|not|all|any|end|start)$/.test(w));
    return Boolean(place) && things(place).some((w) => things(own.text).includes(w));
  };
  const back = POINTS_BACK.test(own.text);
  let open = true;
  for (let i = 0; i < n; i += 1) {
    if (begins(sentences[i], i)) open = false;
    out[i] = open || (back && !deeds.has(i) && !isLoneHead(sentences[i].text));
  }
  out[n] = true;
  open = true;
  let shut = -1;            // where something else began that is no thing with a life of its own
  let list = null;          // was the deed still told when the list began
  for (let i = n + 1; i < sentences.length; i += 1) {
    const s = sentences[i];
    if (BULLET.test(s.text)) { list ??= open; open = list; } else if (s.para !== sentences[i - 1].para) list = null;
    if (begins(s, i)) { shut = open || shut < 0 ? i : shut; open = false; } else if (!open && shut >= 0 && again(s, shut, i)) { open = true; shut = -1; }
    out[i] = open || (DC_ALONE.test(s.text) && !/\bmust\b/i.test(s.text));
  }
  // The deed of all, told before several powers with a name each: what one of them does is its own.
  if (heads.length > 1 && !heads.some((h) => own.from >= h.from && own.from < h.to)) for (const [i, s] of sentences.entries()) if (heads.some((h) => s.from >= h.from && s.from < h.to)) out[i] = false;
  return { of: out, apart };
}
/** Where in the sentence of a deed something else begins: "...; and your kick now deals 1d6". "; when you do, ..." is still the deed. */
function besideAt(tail, apart) {
  for (const m of tail.matchAll(rx(BESIDE.source, 'gi'))) {
    const said = tail.slice(m.index + m[0].length);
    if (/^your\b/i.test(said) || (TRIGGER.test(said) ? apart(said, m.index) : !/^(?:when(?:ever)?|each time) (?:it|they|(?:an?|the|that|each|any) [\w'-]+)(?: within [^,;.]*?)? (?:fails?|succeeds?)\b/i.test(said))) return m.index;
  }
  return -1;
}
const BESIDE = rx("[;,] (?:and |also |but )*(?=your (?!(?:target|foe|enemy|opponent)\\b)[^.;,]*\\b(?:now|also) (?:deals?|has|have|scores?)\\b)|; (?:and |also |but )*(?=(?:when(?:ever)?|once per turn|each time)\\b)");

const SPOKEN_ACTION = rx('\\b(?:as an?|use (?:your|an?)|using (?:your|an?)) (?:bonus action|magic action|utility action|action|reaction)\\b');

const CHOSEN = 'one of them is chosen';
/** The words of a sentence that say it is not always so, or null. */
function limitIn(sentence) {
  const own = sentence.replace(NO_LIMIT, (m) => ' '.repeat(m.length));
  return (SOMETIMES.exec(own) || LASTS.exec(own))?.[0].trim() || null;
}

/**
 * For each sentence why a rule in it is not simply on: the limit of its own, or
 * the one an earlier sentence set. "For 1 minute, you gain the following" holds
 * for all that follows, and a list to choose from gives nobody all of it. A
 * feature that is used and then lasts for a time puts nothing on by itself.
 * Only a new paragraph that speaks of the hero, and points at nothing before
 * it, stands by itself again.
 */
function heldBy(text, sentences) {
  const spans = sentences.map((s) => s.text.replace(NO_LIMIT, ' ')).join(' ');
  const whole = SPOKEN_ACTION.test(spans) && LASTS.exec(spans)?.[0].trim();
  // What is told before the action is not part of it, unless the action points back.
  const pressed = sentences.findIndex((s) => SPOKEN_ACTION.test(s.text));
  const back = pressed >= 0 && sentences.slice(pressed).some((s) => /\b(?:this|these|those|such) (?:benefits?|effects?|form|state|aura|power|feature|traits?)\b|\bto do so\b|\bactivate\b/i.test(s.text));
  let held = null;
  let pushed = null;
  let para = 0;
  return sentences.map((s, at) => {
    if (s.para !== para) {
      para = s.para;
      if (held && /^(?:you|your|at|starting|beginning|additionally)\b/i.test(s.text)
        && !/\b(?:this|these|that|those|it|its|during|form|such|chosen|option)\b/i.test(s.text)) held = null;
    }
    const button = SPOKEN_ACTION.exec(s.text)?.[0];
    const own = limitIn(s.text) || button || null;
    // "In addition" after a button is a gift beside it, and not what the button does.
    if (held && held === pushed && /^(?:in addition|additionally|moreover|also|you also|furthermore)\b/i.test(s.text)) { held = null; pushed = null; }
    const offers = !/\bskills?\b|\btools?\b|\bcreatures?\b/i.test(s.text) && OFFERS.exec(s.text);
    const why = (whole && (back || at >= pressed) ? whole : null) || own || held || (offers && /:\s*\S/.test(s.text.slice(offers.index)) ? CHOSEN : null);
    if (!held) {
      if (LASTS.test(s.text.replace(NO_LIMIT, ' ')) || (FORM.test(s.text) && !GAINS_ALL.test(withoutOpeners(s.text))) || (own && /\b(?:while|during|as long as)\b/i.test(own))) held = (own || s.text).slice(0, 120).trim();
      else if (offers) held = CHOSEN;
      else if (button) { held = button; pushed = button; }
    }
    return why || null;
  });
}

/* ------------------------------------------------------------------ */
/* what is read whole                                                  */
/* ------------------------------------------------------------------ */

const NUMBERS = { a: 1, an: 1, one: 1, two: 2, twice: 2, three: 3, four: 4, five: 5, six: 6 };
const numberOf = (w) => NUMBERS[String(w).toLowerCase()] ?? parseInt(w, 10);
const SKILL_RE = Object.keys(SKILLS).sort((a, b) => b.length - a.length).join('|');
const CONDITION_RE = CONDITIONS.join('|');
const WEAPONS = ['Club', 'Dagger', 'Greatclub', 'Handaxe', 'Javelin', 'Light Hammer', 'Mace', 'Quarterstaff', 'Sickle', 'Spear', 'Dart',
  'Light Crossbow', 'Shortbow', 'Sling', 'Battleaxe', 'Flail', 'Glaive', 'Greataxe', 'Greatsword', 'Halberd', 'Lance', 'Longsword', 'Maul',
  'Morningstar', 'Pike', 'Rapier', 'Scimitar', 'Shortsword', 'Trident', 'Warhammer', 'War Pick', 'Whip', 'Blowgun', 'Hand Crossbow',
  'Heavy Crossbow', 'Longbow', 'Musket', 'Pistol'];
const WEAPON_RE = [...WEAPONS].sort((a, b) => b.length - a.length).join('|');
const TOOL_RE = "(?:[a-z][\\w-]*(?:'s|s')? ){1,2}(?:tools|supplies|utensils|kit)|bagpipes|drum|dulcimer|flute|horn|lute|lyre|pan flute|shawm|viol|dice set|playing card set|(?:land|water|sea|air) vehicles";
const caps = (s) => s.replace(/\s+/g, ' ').replace(/(^|[\s-])([a-z])/g, (_, g, c) => g + c.toUpperCase());
const capsSkill = (s) => (/^sleight/i.test(s) ? 'Sleight of Hand' : caps(s));

const RAGING = rx("\\bwhile (?:you(?:'re| are) )?raging\\b");
const STANCED = new Set(['resistance', 'immunity', 'condition_immunity', 'speed_grant', 'advantage_rule', 'speed_bonus', 'save_bonus', 'ac_bonus']);

/** A reader over one text: each pattern is held to the place it stands at. */
const at = (text, i, src) => { const re = rx(src, 'iy'); re.lastIndex = i; return re.exec(text); };
// Where a benefit may stop. Anything else after it is a condition nobody read.
const STOP = "(?= *(?:[,.;)!?]|- |$|\\n|and\\b|(?:if|unless) you (?:don't|do not|already)[^,.;]*(?:[,.;]|$)|\\(if|while (?:you(?:'re| are) )?raging *(?:[.,;]|$)))";
// "A creature within 5 feet of you has": that is not the hero.
const OWNER = "(?<!\\b(?:of|to|from|by|near|with|than|around|behind|against|for|toward|towards|on) )\\b(?:you(?:'re|'ve)?(?: also| now| always| permanently| additionally| each)?|this (?:grants|gives) you|(?:granting|giving) you)";

/**
 * "in the A skill, B, and with C's Tools" from place `i`: the rules it makes and
 * where it ends, or null. "A or B (your choice)" is one question and not two gifts.
 */
function proficiencies(text, i) {
  const got = { skill: [], save: [], armor: [], weapon: [], tool: [] };
  const asks = [];
  let p = i;
  let end = i;
  let either = false;
  for (let guard = 0; guard < 24; guard += 1) {
    const glue = at(text, p, "(?: *(?:,|\\bas well as\\b|\\balong with\\b|\\band\\b|\\bor\\b|\\bboth\\b|\\bin\\b|\\bwith\\b|\\ball\\b|\\bthe\\b|\\byour choice of\\b|\\beither\\b|\\btraining\\b|\\bproficiency\\b|\\byou (?:also )?gain\\b))* *")?.[0] || '';
    // "With shields, and in your choice of Arcana or Nature": what was named before it is no part of the choice.
    if (end > i && /either|your choice of/i.test(glue) && (got.armor.length || got.weapon.length || got.tool.length || got.save.length)) {
      const rest = proficiencies(text, p);
      return rest && { got, end: rest.end, asks: true, effects: [...Object.keys(got).filter((k) => got[k].length).map((kind) => ({ type: 'proficiency', kind, values: got[kind] })), ...asks, ...rest.effects] };
    }
    if (/\bor\b|either|your choice/i.test(glue)) either = true;
    const q = p + glue.length;
    let m;
    const list = () => {
      const from = q + m[0].length;
      const more = proficiencies(text, from);
      return more && !more.asks && Object.entries(more.got).every(([k, v]) => k === 'skill' || !v.length) ? more : null;
    };
    if ((m = at(text, q, "(one|two|three|four|five|\\d+)(?: additional| other| more)? (skill|tool)s? of your choice(?: from(?: among)?:? | from the following(?: list| skills)?:? |(?= ?[,.;)]|$| and\\b))"))) {
      const kind = m[2].toLowerCase();
      const from = /from/i.test(m[0]) ? list() : null;
      if (/from/i.test(m[0]) && (!from || kind !== 'skill')) return null;
      asks.push({ type: 'proficiency', kind, values: from ? from.got.skill : [], choose: numberOf(m[1]) });
      p = from ? from.end : q + m[0].length;
    } else if ((m = at(text, q, '(one|two|three) of the following(?: skills)?(?: of your choice)?:? '))) {
      const from = list();
      if (!from || !from.got.skill.length) return null;
      asks.push({ type: 'proficiency', kind: 'skill', values: from.got.skill, choose: numberOf(m[1]) });
      p = from.end;
    } else if ((m = at(text, q, `(${SKILL_RE})\\b(?: skills?\\b)?`))) {
      got.skill.push(capsSkill(m[1])); p = q + m[0].length;
    } else if ((m = at(text, q, `(${ABIL_RE})(?:(?:, | and |, and )(${ABIL_RE}))? (?:saving throws|saves)\\b`))) {
      got.save.push(...[m[1], m[2]].filter(Boolean).map(ab)); p = q + m[0].length;
    } else if ((m = at(text, q, '(light|medium|heavy)(?:(?: and |, )(medium|heavy))?(?:,? and (heavy))? armou?r\\b'))) {
      got.armor.push(...m.slice(1).filter(Boolean).map((x) => `${caps(x)} armor`)); p = q + m[0].length;
    } else if ((m = at(text, q, 'shields\\b'))) { got.armor.push('Shields'); p = q + m[0].length;
    } else if ((m = at(text, q, '(simple|martial)(?: and (simple|martial))? weapons\\b(?! (?:that|with|of)\\b)'))) {
      got.weapon.push(...[m[1], m[2]].filter(Boolean).map((x) => `${caps(x)} weapons`)); p = q + m[0].length;
    } else if ((m = at(text, q, 'improvised weapons\\b'))) { got.weapon.push('Improvised weapons'); p = q + m[0].length;
    } else if ((m = at(text, q, `(${WEAPON_RE})s?\\b`))) { got.weapon.push(caps(m[1])); p = q + m[0].length;
    } else if ((m = at(text, q, '(land|water|sea|air)(?: vehicles)? and (land|water|sea|air) vehicles\\b')) || (m = at(text, q, 'vehicles \\((land|water|sea|air)(?:(?:,| and|, and) (land|water|sea|air))?\\)'))) {
      got.tool.push(...[m[1], m[2]].filter(Boolean).map((x) => toolName(`${x} vehicles`))); p = q + m[0].length;
    } else if ((m = at(text, q, `(${TOOL_RE})\\b`)) && toolName(m[1])) { got.tool.push(toolName(m[1])); p = q + m[0].length;
    } else break;
    const mine = at(text, p, ' ?(?:skills?)? ?\\(your choice\\)|,? your choice\\b');
    if (mine) { p += mine[0].length; either = true; }
    end = p;
  }
  if (end === i) return null;
  const kinds = Object.keys(got).filter((k) => got[k].length);
  if (either) {
    if (kinds.join() !== 'skill' || asks.length) return kinds.length || !asks.length ? null : { got, asks: true, end, effects: asks };
    return { got, end, either, effects: [{ type: 'proficiency', kind: 'skill', values: got.skill, choose: 1 }] };
  }
  return { got, end, ...(asks.length ? { asks: true } : {}),
    effects: [...kinds.map((kind) => ({ type: 'proficiency', kind, values: got[kind] })), ...asks] };
}

/** One thing a hero has or gains, from place `i`: { effects, end }, or null. */
function gift(text, i, level, known) {
  const whole = (m, effects) => (m && effects ? { effects, end: i + m[0].length } : null);
  let m;
  if ((m = at(text, i, "(?:proficiency|proficient|training|trained)(?: (?:in|with))(?: the use of)? "))) {
    const got = proficiencies(text, i + m[0].length);
    if (!got) return null;
    const rest = at(text, got.end, " ?(?:if|unless) you (?:don't|do not) (?:already )?have (?:it|them|this proficiency)(?: already)?");
    return { effects: got.effects, end: got.end + (rest ? rest[0].length : 0) };
  }
  const types = (words) => [...words.matchAll(new RegExp(DMG_RE, 'gi'))].map((x) => x[0].toLowerCase());
  const TYPES = `((?:${DMG_RE})(?:(?: damage)?(?:,? and |, | or )(?:${DMG_RE}))*) damage`;
  // "All damage" is every type by its name, less the ones it leaves out.
  if ((m = at(text, i, `(?:resistance|resistant) to all (?:types of )?damage(?: types)?(?:,? (?:except|other than|apart from)(?: for)? ((?:${DMG_RE})(?:(?:,? and |, )(?:${DMG_RE}))*)(?: damage)?)?${STOP}`))) {
    const less = types(m[1] || '');
    return whole(m, [{ type: 'resistance', types: DMG_RE.toLowerCase().split('|').filter((t) => !less.includes(t)) }]);
  }
  if ((m = at(text, i, `(?:resistance|resistant) to(?: both)? ${TYPES}${STOP}`)) && !/\bor\b/i.test(m[0])) return whole(m, [{ type: 'resistance', types: types(m[0]) }]);
  // "Poison damage and the poisoned condition", either way round.
  const STATES = `((?:${CONDITION_RE})(?:(?:,? and |, )(?:${CONDITION_RE}))*)`;
  if ((m = at(text, i, `(?:immunity|immune) to(?: both)? ${TYPES},? and(?: to)? the ${STATES} conditions?${STOP}`) || at(text, i, `(?:immunity|immune) to(?: both)? the ${STATES} conditions?,? and(?: to)? ${TYPES}${STOP}`)) && !/\bor\b/i.test(m[0])) {
    const [harm, state] = new RegExp(`^(?:${CONDITION_RE})`, 'i').test(m[1]) ? [m[2], m[1]] : [m[1], m[2]];
    return whole(m, [{ type: 'immunity', types: types(harm) }, { type: 'condition_immunity', conditions: [...state.matchAll(new RegExp(CONDITION_RE, 'gi'))].map((x) => caps(x[0].toLowerCase())) }]);
  }
  if ((m = at(text, i, `(?:immunity|immune) to(?: both)? ${TYPES}${STOP}`)) && !/\bor\b/i.test(m[0])) return whole(m, [{ type: 'immunity', types: types(m[0]) }]);
  if ((m = at(text, i, `(?:immunity|immune) to(?: being)?(?: both)?(?: the)? ((?:${CONDITION_RE})(?:(?:,? and |, | or )(?:${CONDITION_RE}))*)(?: conditions?)?${STOP}`))) {
    return whole(m, [{ type: 'condition_immunity', conditions: [...m[1].matchAll(new RegExp(CONDITION_RE, 'gi'))].map((x) => caps(x[0].toLowerCase())) }]);
  }
  if ((m = at(text, i, `an? (?:magical )?(fly|climb|swim|burrow)(?:ing|ming)? speed(?: and an? (fly|climb|swim|burrow)(?:ing|ming)? speed)? (?:of (\\d+) (?:feet|ft\\.?)|equal to your(?: current)?(?: walking)? speed)${STOP}`))) {
    return whole(m, [m[1], m[2]].filter(Boolean).map((mode) => ({ type: 'speed_grant', mode: mode.toLowerCase(), value: m[3] ? Number(m[3]) : 'equal' })));
  }
  if ((m = at(text, i, '(dis)?advantage on (?:all |any )?'))) {
    // Saves against one thing: the sheet has no such roll, so it is a reminder that says against what.
    const foes = at(text, i + m[0].length, `(saving throws?|saves)(?: (?:that )?you make)? (against (?:(?:being |becoming )?(?:${CONDITION_RE})(?:(?:, | or |, or | and )(?:being |becoming )?(?:${CONDITION_RE}))*|(?:the )?(?:${CONDITION_RE}) condition|poisons?|spells?|magic|diseases?|spells and (?:other )?magical effects))${STOP}`);
    if (foes) return { effects: [{ type: 'advantage_rule', mode: m[1] ? 'disadvantage' : 'advantage', on: 'saving throws', when: `(${foes[2].replace(/\s+/g, ' ')})` }], end: i + m[0].length + foes[0].length };
    // The longest run of words the sheet can roll by. What follows must be the end of it.
    const rest = /^[^.;]*/.exec(text.slice(i + m[0].length))[0];
    const cuts = [rest.length, ...[...rest.matchAll(/,|\band\b/g)].map((x) => x.index)].sort((a, b) => b - a);
    for (const cut of cuts) {
      const on = rest.slice(0, cut).replace(/\s+/g, ' ').replace(/[\s,]+$/, '').trim();
      if (on && !/^(?:the|this|that|these|those|such|it)\b/i.test(on) && readRolls(on)) return { effects: [{ type: 'advantage_rule', mode: m[1] ? 'disadvantage' : 'advantage', on, when: '' }], end: i + m[0].length + rest.slice(0, cut).trimEnd().length };
    }
    return null;
  }
  if ((m = at(text, i, `(?:can't|cannot|can not|can no longer) be(?: knocked(?= prone))?((?: (?:${CONDITION_RE})(?:,|,? or)?)+)(?:${STOP}|(?=(?<=(?:or|,)) (?:be )?(?:moved|pushed|pulled|teleported|shoved)\\b[^.,;]*))`)) && (!/(?:or|,)$/.test(m[1]) || rx('^ (?:be )?(?:moved|pushed|pulled|teleported|shoved)\\b').test(text.slice(i + m[0].length)))) {
    const more = at(text, i + m[0].length, ' (?:be )?(?:moved|pushed|pulled|teleported|shoved)\\b[^.,;]*? (?:against|without) your (?:will|consent)');
    if (/(?:or|,)$/.test(m[1])) return more && { effects: [{ type: 'condition_immunity', conditions: [...m[1].matchAll(new RegExp(CONDITION_RE, 'gi'))].map((x) => caps(x[0].toLowerCase())) }], end: i + m[0].length + more[0].length };
    return whole(m, [{ type: 'condition_immunity', conditions: [...m[1].matchAll(new RegExp(CONDITION_RE, 'gi'))].map((x) => caps(x[0].toLowerCase())) }]);
  }
  const STATE = `(?:${CONDITION_RE}|possessed|put to sleep|surprised|mind-controlled|(?:magically )?aged|diseased)`;
  // "Can't be frightened or possessed", "can't be forcibly restrained": beside a condition there may stand what the sheet has no word for.
  if ((m = at(text, i, `(?:can't|cannot|can not|can no longer) be(?: (?:unwillingly|forcibly|involuntarily))?( ${STATE}(?:(?:, or |, | or )${STATE})*)(?: (?:against your will|without your consent))?(?: while you(?:'re| are) conscious)?${STOP}`))) {
    const states = [...m[1].matchAll(new RegExp(CONDITION_RE, 'gi'))].map((x) => caps(x[0].toLowerCase()));
    if (states.length) return whole(m, [{ type: 'condition_immunity', conditions: states }]);
  }
  // One of them, and the player says which.
  if ((m = at(text, i, `(?:immunity|immune) to(?: being)?(?: either)?(?: the)? ((?:${CONDITION_RE})(?:(?:, | or |, or )(?:${CONDITION_RE}))+)(?: conditions?)?,? \\(?(?:your choice|of your choice|you choose)\\b\\)?`))) {
    return { ...whole(m, [{ type: 'condition_immunity', conditions: [...m[1].matchAll(new RegExp(CONDITION_RE, 'gi'))].map((x) => caps(x[0].toLowerCase())) }]), doubt: CHOSEN };
  }
  const unlessKnown = (got) => {
    const rest = got && at(text, got.end, " (?:if|unless) you (?:don't|do not) (?:already )?(?:know|have) (?:it|them|that spell|this cantrip)(?: already)?");
    return rest ? { ...got, end: got.end + rest[0].length } : got;
  };
  // A spell or a cantrip by its name. Whether the app has it, the count asks.
  if ((m = at(text, i, `the (?:spell ([a-z][\\w'/-]*(?: [\\w'/-]+){0,4})|([a-z][\\w'/-]*(?: [\\w'/-]+){0,4}?) spell)(?: always)?(?: prepared)?${STOP}`))
    && !/\b(?:choice|chosen|one|any|a|an|another|extra|same|following|this|that|new)\b/i.test(m[1] || m[2])) {
    return unlessKnown(whole(m, [{ type: 'always_prepared_spells', byLevel: { [level]: [spellNow(m[1] || m[2], known)] } }]));
  }
  if ((m = at(text, i, `(?:the )?([a-z][\\w'/-]*(?: [\\w'/-]+){0,4}?)(?: and(?: the)? ([a-z][\\w'/-]*(?: [\\w'/-]+){0,4}?))?(?: \\((?:listed|see|described|detailed)[^().]*\\))? cantrips?${STOP}`))
    && !/\b(?:additional|choice|either|or|one|two|three|of|any|a|an|another|extra|wizard|cleric|druid|sorcerer|warlock|bard|artificer|this|that|already|same|chosen)\b/i.test(m[0].replace(/ of (?:the|light)\b/i, ''))) {
    return unlessKnown(whole(m, [{ type: 'always_prepared_spells', byLevel: { [level]: [m[1], m[2]].filter(Boolean).map((n) => spellNow(n, known)) } }]));
  }
  return null;
}

/** Every benefit that stands after "you have", "you gain" or the like, in one sentence. */
function giftsIn(s, level, known) {
  const out = [];
  const start = rx(`${OWNER} (?:have got|have|has|got|gain|get|learn|know|are|become|'re|always have|(?:can )?choose to (?:gain|learn)|)(?: also| now)? ?`, 'gi');
  for (const m of s.text.matchAll(start)) {
    let i = m.index + m[0].length;
    const list = [];
    let from = m.index;
    if (out.some((g) => m.index < g.to)) continue;
    for (let guard = 0; guard < 12; guard += 1) {
      const got = gift(s.text, i, level, known);
      if (!got) break;
      list.push({ effects: got.effects, from, to: got.end, ...(got.doubt ? { doubt: got.doubt } : {}) });
      const glue = at(s.text, got.end, `(?:, and |,? as well as |,? along with |, | and )(?:(?:you(?: also)?|also) )?(?:(?:have|gain|learn|are|become) )?`);
      if (!glue) break;
      from = got.end;
      i = got.end + glue[0].length;
    }
    out.push(...list);
  }
  // An aura that says what can't be done to the hero and to friends: the hero has it as well.
  const both = rx("(?<![\\w'] )\\byou and (?:(?:any|each|all|your|friendly|other|allied|willing|chosen) )*(?:allies|creatures|companions|friends)(?: (?:that are |who are )?within \\d+ (?:feet|ft[.]?) of you)? (?=(?:can't|cannot|can not) be )").exec(s.text);
  const got = both && !out.length && gift(s.text, both.index + both[0].length, level, known);
  if (got) out.push({ effects: got.effects, from: both.index, to: got.end });
  return out;
}

/* ---- numbers that are simply added ---- */
const MINE = "(?<!\\b(?:of|to|from|by|near|with|than|around|behind|against|for|toward|towards|on) )\\byou(?: also| now| always| can| may)*";
const HAVE = '(?:gain|have|get|receive|give yourself)';
// "(a minimum of +1)" stands before the roll or after it.
const FLOOR = '(?:,? \\(?(?:with )?(?:a )?(?:minimum|min\\.?)(?: bonus)?(?: of)? \\+?(?:\\d+|one)\\)?)?';
const VALUE = `((?:half )?your proficiency bonus(?:,? \\(?rounded down\\)?)?|your (?:${ABIL_RE}) modifier)${FLOOR}`;
const SAVES = `(?:all |any |every )?(?:of )?(?:your )?((?:(?:${ABIL_RE})(?:, and |, or |, | and | or )?)+ )?(?:saving throws?|saves)(?: (?:that )?you make)?`;
const WITH_WEAPON = '(?:(?: (?:that )?you make)?(?: with| made with| using) (?:a |your )?(?:(melee|ranged) )?weapons?(?: attacks?)?(?! (?:you|your|that|which|made|of)\\b))';
const BARE = "(?:while|when|if|as long as) you(?:'re| are|)(?: not|n't| aren't) wearing (?:any )?(heavy )?armou?r(?: or (?:wielding|using|carrying) (?:a )?(shield))?";
const SIZE = "(your (?:hit point maximum|hp maximum|maximum hit points|maximum number of hit points) (?:also )?(?:increases|is increased) by)";
const twiceFor = 'somebody who is proficient already would count it twice';
const FEET_MORE = 'your (?:walking |base |movement )*speed (?:also )?(?:increases|is increased) by (\\d+) (?:feet|ft\\.?)';
const CLASS_NAMES = 'barbarian|bard|cleric|druid|fighter|monk|paladin|ranger|rogue|sorcerer|warlock|wizard';
const TIMES = { twice: 2, 'two times': 2, 'two attacks': 2, 'three times': 3, 'three attacks': 3, 'four times': 4, 'four attacks': 4 };
const least = (m) => { const n = /\bmin[a-z.]*(?: bonus)?(?: of)?\s+\+?(\d+|one)\b/i.exec(m[0].replace(/\s+/g, ' '))?.[1]; return n ? { min: numberOf(n) } : {}; };
const savesIn = (words) => { const list = [...(words || '').matchAll(new RegExp(ABIL_RE, 'gi'))].map((x) => ab(x[0])); return list.length ? { abilities: list } : {}; };
const small = (n, most) => Number(n) >= 1 && Number(n) <= most;
const weaponsOf = (m) => (m ? m.toLowerCase() : 'any');
const skillsIn = (words) => [...words.matchAll(new RegExp(`\\b(?:${SKILL_RE})\\b`, 'gi'))].map((x) => x[0].toLowerCase());
const SKILL_LIST = `((?:${SKILL_RE})(?:(?:, and |, | and )(?:the )?(?:${SKILL_RE}))*)`;
/** Which skills count twice is asked of the hero, in Build. `only` where the words name them. */
const expertise = (o, n, only = null) => ({ type: 'choice', key: `expertise-${o.id}`, name: 'Expertise', from: 'expertise', count: [[o.level, n]], ...(only ? { only } : {}) });
/**
 * Whole sentences that add a number for good, each with the rules it makes of
 * its match: { effects, doubt? }, or null. What stands around it is judged as
 * for any other gift, so "until the end of your turn" holds it back.
 */
const ADDS = [
  // Initiative
  [`${MINE} add ${VALUE} to (?:your |any |all (?:of )?(?:your )?)?initiative(?: rolls?| checks?)?${FLOOR}`, (m) => [{ type: 'initiative_bonus', value: formulaOf(m[1]), ...least(m) }]],
  [`when(?:ever)? you (?:roll(?: for)? initiative|make an? initiative (?:roll|check)),? you (?:can |may )?(?:also )?add ${VALUE} to (?:the|that|your) (?:roll|check|total|result|initiative(?: roll)?)${FLOOR}`, (m) => [{ type: 'initiative_bonus', value: formulaOf(m[1]), ...least(m) }]],
  [`${MINE} add ${VALUE} to the (?:roll|result|total) when(?:ever)? you roll(?: for)? initiative${FLOOR}`, (m) => [{ type: 'initiative_bonus', value: formulaOf(m[1]), ...least(m) }]],
  [`${MINE} ${HAVE} a bonus to (?:your |all )?initiative(?: rolls?| checks?)? (?:that is |that equals |equal to )${VALUE}${FLOOR}`, (m) => [{ type: 'initiative_bonus', value: formulaOf(m[1]), ...least(m) }]],
  [`${MINE} ${HAVE} an? \\+?(\\d+) bonus to (?:your |all )?initiative(?: rolls?| checks?)?`, (m) => small(m[1], 20) && [{ type: 'initiative_bonus', value: Number(m[1]) }]],
  // saving throws
  [`${MINE} ${HAVE} an? \\+?(\\d+) bonus to ${SAVES}`, (m) => small(m[1], 5) && [{ type: 'save_bonus', value: Number(m[1]), ...savesIn(m[2]) }]],
  [`${MINE} ${HAVE} a bonus to ${SAVES} equal to ${VALUE}${FLOOR}`, (m) => [{ type: 'save_bonus', value: formulaOf(m[2]), ...savesIn(m[1]), ...least(m) }]],
  [`${MINE} add ${VALUE} to ${SAVES}${FLOOR}`, (m) => [{ type: 'save_bonus', value: formulaOf(m[1]), ...savesIn(m[2]), ...least(m) }], (m) => (/proficiency/i.test(m[1]) ? twiceFor : null)],
  // speed
  [`${BARE},? ${FEET_MORE}`, (m) => [{ type: 'speed_bonus', value: Number(m[3]), unless: m[2] ? 'armor or shield' : m[1] ? 'heavy' : 'armor' }], (m) => (m[1] && m[2] ? UNREAD : null)],
  [`${FEET_MORE}(?: ${BARE})?`, (m) => [{ type: 'speed_bonus', value: Number(m[1]), ...(rx(BARE).test(m[0]) ? { unless: m[3] ? 'armor or shield' : m[2] ? 'heavy' : 'armor' } : {}) }], (m) => (m[2] && m[3] ? UNREAD : null)],
  [`${MINE} ${HAVE} an? \\+?(\\d+)(?: |-)(?:foot|feet) (?:bonus|increase) to your (?:walking |base )?speed`, (m) => [{ type: 'speed_bonus', value: Number(m[1]) }]],
  // attacks with one action. Under the name Extra Attack the sheet reads the words by itself.
  [`${MINE} (?:attack|strike) (twice|two times|three times|four times),?(?: \\(?(?:instead of|rather than) (?:once|one)\\)?,?)? (?:with|as part of) (?:the|your) attack action(?: on your turns?)?`, (m) => [{ type: 'extra_attacks', value: TIMES[m[1].toLowerCase().replace(/\s+/g, ' ')] }]],
  [`when(?:ever)? you (?:take|use) the attack action(?: on your turns?)?,? you (?:can |may |now )?(?:attack|strike|make) (twice|two times|three times|four times|two attacks|three attacks|four attacks)(?: \\(?(?:instead of|rather than) (?:once|one)\\)?)?(?= ?[.,;]|$)`, (m) => [{ type: 'extra_attacks', value: TIMES[m[1].toLowerCase().replace(/\s+/g, ' ')] }]],
  [`${MINE} attack (twice|two times|three times|four times),?(?: (?:instead of|rather than) once,?)? when(?:ever)? you take the attack action(?: on your turns?)?`, (m, o) => !o.extra && [{ type: 'extra_attacks', value: TIMES[m[1].toLowerCase().replace(/\s+/g, ' ')] }]],
  [`${MINE} make (two attacks|three attacks|four attacks),?(?: (?:instead of|rather than) one,?)? when(?:ever)? you take the attack action(?: on your turns?)?`, (m, o) => !o.extra && [{ type: 'extra_attacks', value: TIMES[m[1].toLowerCase().replace(/\s+/g, ' ')] }]],
  // Hit Points. By the level of this class, so 3 at level 3 and one more at each is the level itself.
  [`${SIZE} (\\d+),? and (?:it )?(?:increases )?by (\\d+|one|an additional \\d+) (?:again |more )?(?:when(?:ever)?|each time|every time) you gain (?:a|another) (?:(${CLASS_NAMES}) )?level( in this class)?`, (m, o) => {
    const each = Number(/\d+/.exec(m[3])?.[0] ?? 1);
    const more = Number(m[2]) - each * o.level;
    return [{ type: 'hp_bonus', value: `${each === 1 ? '' : `${each} * `}level${more ? ` ${more > 0 ? '+' : '-'} ${Math.abs(more)}` : ''}` }];
  }, (m, o) => (m[5] || m[4]?.toLowerCase() === o.cls ? null : 'the words do not say which level')],
  [`${SIZE} (\\d+|one|two|three) (?:for (?:each|every)|per) (?:level you have in this class|level in this class|(${CLASS_NAMES}) level(?: you have)?)`, (m, o) => (!m[3] || m[3].toLowerCase() === o.cls) && [{ type: 'hp_bonus', value: numberOf(m[2]) === 1 ? 'level' : `${numberOf(m[2])} * level` }]],
  [`${SIZE} (?:an (?:amount|number) equal to )?(twice )?your ([a-z]+) level(?=[ .,;]|$)`, (m, o) => m[3].toLowerCase() === o.cls && [{ type: 'hp_bonus', value: m[2] ? '2 * level' : 'level' }]],
  [`${SIZE} (?:an (?:amount|number) equal to )?${VALUE}`, (m) => [{ type: 'hp_bonus', value: formulaOf(m[2]) }]],
  [`${SIZE} (\\d+)(?= ?(?:[.,;]|$))`, (m) => small(m[2], 200) && [{ type: 'hp_bonus', value: Number(m[2]) }], (m, o) => (rx('\\bgain (?:a|another) level|\\b(?:each|every|per) level').test(o.text) ? 'it grows by the level, in words nobody has checked' : null)],
  // Armor Class, attacks, damage, a save DC
  [`((?:while|when|if|as long as) you(?:'re| are) wearing (?:any )?armou?r,? )?${MINE} ${HAVE} an? \\+?(\\d+) bonus to (?:your )?(?:ac|armou?r class)\\b(?: (while|when|if|as long as) you(?:'re| are) wearing (?:any )?armou?r)?`, (m) => small(m[2], 5) && [{ type: 'ac_bonus', value: Number(m[2]), needsArmor: Boolean(m[1] || m[3]) }]],
  ['your (?:ac|armou?r class) (?:also )?(?:increases|is increased) by (\\d+)', (m) => small(m[1], 5) && [{ type: 'ac_bonus', value: Number(m[1]), needsArmor: false }]],
  [`${MINE} ${HAVE} an? \\+?(\\d+) bonus to (?:your |all )?(melee|ranged) weapon (attack|damage) rolls`, (m) => small(m[1], 10) && [{ type: `${m[3].toLowerCase()}_bonus`, value: Number(m[1]), weapons: weaponsOf(m[2]) }]],
  [`${MINE} make ((?:${ABIL_RE}) saving throws) with advantage`, (m) => [{ type: 'advantage_rule', mode: 'advantage', on: m[1].replace(/\s+/g, ' '), when: '' }]],
  [`${MINE} ${HAVE} an? \\+?(\\d+) bonus to (?:your |all )?(attack rolls?|damage rolls?|attack(?: rolls)? and damage rolls)${WITH_WEAPON}`, (m) => small(m[1], 10) && ['attack', 'damage'].filter((k) => rx(k).test(m[2])).map((k) => ({ type: `${k}_bonus`, value: Number(m[1]), weapons: weaponsOf(m[3]) }))],
  [`${MINE} ${HAVE} an? \\+?(\\d+) bonus to (?:your |all )?(attack rolls|damage rolls|attack(?: rolls)? and damage rolls)(?: you make)?(?= ?(?:[.,;]|$))`, (m) => small(m[1], 10) && ['attack', 'damage'].filter((k) => rx(k).test(m[2])).map((k) => ({ type: `${k}_bonus`, value: Number(m[1]) })), () => 'spells would stay as they are'],
  [`${MINE} add ${VALUE} to the damage(?: rolls?)?(?: you deal)?(?: of| with)(?: your)?(?: (melee|ranged))? weapons?(?: attacks?)?(?! (?:you|your|that|which|made|of)\\b)`, (m) => [{ type: 'damage_bonus', value: formulaOf(m[1]), weapons: weaponsOf(m[2]) }]],
  ['your spell save dc (?:also )?(?:increases|is increased) by (\\d+)', (m) => small(m[1], 5) && [{ type: 'spell_dc', value: Number(m[1]) }]],
  [`${MINE} ${HAVE} an? \\+?(\\d+) bonus to your spell save dc`, (m) => small(m[1], 5) && [{ type: 'spell_dc', value: Number(m[1]) }]],
  // proficiency, by half and twice
  [`${MINE} add half your proficiency bonus,? (?:\\(?rounded down\\)?,? )?to (?:any|all|every|each) ability checks?(?: (?:that )?you make)? (?:that|which) (?:(?:uses?|requires?) a skill proficiency you lack and that )?(?:doesn't|don't|does not|do not) (?:already |otherwise )(?:include|use|add) (?:that bonus|your proficiency bonus|it)`, () => [{ type: 'half_proficiency' }]],
  [`${MINE} ${HAVE} expertise in (one|two|three|four|\\d) (?:more |additional |other )?(?:of your skill proficiencies|(?:of your )?skills?(?: in which you(?:'re| are) proficient| (?:that )?you(?:'re| are) proficient in| you have proficiency (?:in|with)| in which you have proficiency| with which you have proficiency))(?: of your choice)?`, (m, o) => [expertise(o, numberOf(m[1]))]],
  [`${MINE} ${HAVE} expertise in (?:the )?${SKILL_LIST}\\b(?: skills?)?`, (m, o) => [expertise(o, skillsIn(m[1]).length, skillsIn(m[1]))]],
  [`${MINE} ${HAVE} expertise in (?:either )?(?:the )?(${SKILL_RE}) or (?:the )?(${SKILL_RE})(?: skills?)?(?: \\(your choice\\)|,? your choice)?`, (m, o) => [expertise(o, 1, skillsIn(m[0]))]],
  // "You gain proficiency in Stealth. Your bonus is doubled for a check that uses that proficiency."
  [`your proficiency bonus is doubled for (?:any|all|every) (?:ability )?checks?(?: (?:that )?you make)? (?:that uses?|using|with|made with) (?:(?:either|any|one|both|each) of )?(?:those|these|this|that|the) (?:proficienc(?:y|ies)|skills?)`, (m, o) => {
    const before = o.text.slice(0, o.text.indexOf(m[0]));
    const skills = skillsIn(sentencesOf(before).filter((s) => /\bproficien/i.test(s.text)).at(-1)?.text || '');
    return skills.length > 0 && skills.length < 5 && !/\b(?:choice|choose|or|one|two)\b/i.test(before.slice(before.search(/\bproficien/i)).replace(/\bone (?:musical|artisan|gaming|type)[^.]*/i, '')) && [expertise(o, skills.length, skills)];
  }],
  // "You add twice your proficiency bonus to Nature checks."
  [`${MINE} add (?:double|twice) your proficiency bonus (?:to|for|on) (?:any |all |your )?(?:ability checks? (?:using|with|that uses?) )?(?:the )?(?:(?:${ABIL_RE}) \\()?(${SKILL_RE})\\)?(?: (?:ability )?(?:checks?|skill)| rolls?)(?: (?:that )?you make)?`, (m, o) => [expertise(o, 1, skillsIn(m[1]))]],
  [`your proficiency bonus is doubled (?:for|on) (?:any |all |your )?(?:(?:${ABIL_RE}) \\()?(${SKILL_RE})\\)?(?: (?:ability )?checks?)(?: (?:that )?you make)?`, (m, o) => [expertise(o, 1, skillsIn(m[1]))]],
  // A score that is lifted to a number and left alone where it is higher. One that sinks is another rule.
  // Not "after you drink the brew": that passes. What comes with a level stays.
  [`(?:after you (?:increase|improve|raise|choose|take) [^.;]*?\\b(?:ability scores?(?:\\(s\\))?|feat)\\b[^.;,]*, |(?:when|once|after) you reach (?:(?:the )?(\\d+)\\w\\w level|level (\\d+)),? )?your ((?:(?:${ABIL_RE})(?:, and |, | and )?)+)(?: scores?)? (?:(?:increases?|rises?|changes?|is raised|are raised) to|becomes?) (\\d+),? (?:if (?:it is|it's|they are|they're|any of them is|yours is) (?:already |currently )?(?:below|lower(?: than)?|less than|under)|unless (?:it is|it's|they are|they're|you have|yours is) (?:already )?(?:higher(?: than)?|\\d+ or higher|above))(?: \\4| that)?(?= ?[.,;]|$)`, (m) => small(m[4], 30) && Number(m[4]) > 9 && savesIn(m[3]).abilities.map((ability) => ({ type: 'ability_set', ability, value: Number(m[4]), ...(m[1] || m[2] ? { minLevel: Number(m[1] || m[2]) } : {}) }))],
  [`your proficiency bonus is doubled for (?:any|all|every) (?:ability )?checks?(?: (?:that )?you make)? (?:that uses?|using|with|made with) (?:the )?${SKILL_LIST}\\b(?: skills?)?`, (m, o) => [expertise(o, skillsIn(m[1]).length, skillsIn(m[1]))]],
];
// "Choose two of your skill proficiencies. Your proficiency bonus is doubled for ...": one rule in two sentences.
const PICKS_OWN = rx('^[ ,]*(?:you (?:can )?)?choose (one|two|three|four) (?:more )?of your skill proficiencies(?: of your choice)?[.]$');
const DOUBLED = rx("^your proficiency bonus is doubled for any ability check you make that uses (?:either|any|one) of (?:the|those|these) (?:chosen )?(?:proficiencies|skills)[.]$");

/** The numbers a sentence adds, as giftsIn() gives the rest: [{ effects, from, to, alone, doubt }]. */
function addsIn(s, o) {
  const out = [];
  if (!/\d|modifier|proficiency|expertise|attack|hit point/i.test(s.text)) return out;
  for (const [src, rules, doubt] of ADDS) {
    for (const m of s.text.matchAll(rx(src, 'gi'))) {
      const to = m.index + m[0].length;
      const effects = !out.some((g) => m.index < g.to && to > g.from) && !/^[\w-]/.test(s.text.slice(to)) && rules(m, o);
      if (effects) out.push({ effects, from: m.index, to, alone: true, doubt: doubt?.(m, o) || null });
    }
  }
  return out;
}

/** All gifts of a sentence. "A +1 bonus to AC and a +2 bonus to initiative": the second has its "you gain" from the first. */
function allIn(s, o, known) {
  const given = giftsIn(s, o.level, known);
  const all = [...given, ...addsIn(s, o).filter((a) => !given.some((g) => a.from < g.to && a.to > g.from))].sort((a, b) => a.from - b.from);
  for (let i = 0; i < all.length && i < 24; i += 1) {
    const { to } = all[i];
    const glue = at(s.text, to, '(?:, and |,? as well as |,? along with |, | and )(?=an? \\+?\\d|an? (?:magical )?(?:fly|climb|swim|burrow)|resistance|immunity|proficiency|advantage|expertise)')?.[0];
    if (!glue || !/^you\b/i.test(s.text.slice(all[i].from)) && !all[i].joined) continue;
    const from = to + glue.length;
    if (all.some((g) => from >= g.from && from < g.to)) continue;
    const you = 'you gain ';
    const next = gift(s.text, from, o.level, known) || (() => {
      const [a] = addsIn({ text: you + s.text.slice(from) }, o).filter((g) => g.from === 0);
      return a && { ...a, end: from + a.to - you.length };
    })();
    if (next) all.splice(i + 1, 0, { effects: next.effects, from: to, to: next.end, joined: true, ...(next.alone ? { alone: true, doubt: next.doubt } : {}) });
  }
  return all;
}

const REST = '(short or long|long or short|short|long) rest';
const FORMULA = '(?:half (?:of )?|twice |(?:two|three) times )?your proficiency bonus(?:,? \\(?rounded up\\)?)?|(?:\\d+ (?:\\+|plus) |twice |(?:two|three) times )?your (?:Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma) modifier|(?:half (?:of )?|twice )?your (?!(?:proficiency|exhaustion|spell|slot|spell slot|challenge|threat|danger|corruption|madness|fatigue)\\b)(?:[a-z]+ )?level(?: in this class)?(?:,? \\(?rounded up\\)?)?';
const COUNT = `(?:(once|twice|(?:one|two|three|four|five|\\d+) (?:times?|uses?))|a number of times equal to (${FORMULA}))`;
// Where the words about a rest stop. What buys the use back is another rule.
const ENDS = '(?= *[.,;)]|$| (?:unless|or)(?: until)? (?:you )?(?:can |may )?(?:spend|expend)\\b| (?:to|before) (?:use|using|do|doing) (?:it|so|this)\\b)';
const LEAST = '(?:,? ?\\(?(?:a )?(?:minimum|min\\.?)(?: of)? (?:once|one|1)(?: time| use)?\\)?)?';
const THING = "(?:this|it|this (?:feature|ability|benefit|trait|power|action|bonus action|reaction|option)|these (?:features?|abilities)|the feature)";

/** Words of a use that is spent, for a count usesIn() does not know. */
const USE_TALK = rx(`\\b(?:once|after) you (?:use|have used) ${THING}\\b[^.]*\\brest\\b[^.]*|\\byou have (?:\\d+|one|two|three|four|five|six) uses\\b[^.]*|\\byou can(?:'t|not)? use ${THING} (?:only )?(?:again|once|twice|(?:\\d+|two|three|four|five|six) times|a number of times)\\b[^.]*|\\b(?:regain|recover)\\b[^.]*\\buses?\\b[^.]*`);
/** "You can expend one use of your power." and nothing that it buys: what follows is bought. */
const PAID_FIRST = rx('\\byou (?:can |may )?(?:expend|spend|pay|burn)\\b(?! (?:\\d+|an?|one|ten) (?:minutes?|hours?|days?|rounds?)\\b)(?![^.]* (?:to|and|on|for|in) )');
/** What uses may be for: "you can" do something, and not see, breathe or carry something. */
/** Words of a limit by the rest, for a button whose count nobody could read. */
// A limit for one creature ("it can't be affected again for 24 hours") is none on the button.
const SOMEONE = `(?:${FOES}|${NO_FOE}|persons?|people|willing creatures?)`;
// "That beast", "the wounded ally". "You can't turn a creature again" is said of every creature, and so of the button.
const HEAD_NAMED = new RegExp(`^(?:that|the|this|those|these) (?:[\\w'-]+ ){0,3}${SOMEONE}$`, 'i');
const CALLS = /^(?:call|summon|conjure|create|raise|wake|awaken|animate|manifest|make|form|shape|build|send|forge|invoke|become|turn|transform|change|shift|assume|take|play)$/i;
/** "You can't curse the same foe again until ...": do these words hold for one target alone? `earlier` are the words before them, for an "it". */
function forOneTarget(said, earlier) {
  if (/\bsame (?!(?:day|turn|round|time|hour|rest|way|manner|feature|ability|power|trait|action|reaction)\b)/i.test(said) || /\b(?:until|before|unless) (?:it|they|(?:that|the|a) (?:[\w'-]+ )?[\w'-]+) (?:finish|complete|take)(?:s|es)?\b/i.test(said)) return true;
  const [, verb, what] = /\b(?:can't|cannot|can not|may not|before you)\s+([a-z][\w'-]*) (?:.*? (?:on|against|with|to|at|for) )?(.*?) ?\bagain\b/i.exec(said) || [];
  if (!what || CALLS.test(verb)) return false;
  if (HEAD_NAMED.test(what.trim())) return true;
  if (!/^(?:it|them|him|her)$/i.test(what.trim()) || /^(?:use|do)$/i.test(verb)) return false;
  // "You ring the bell ... you can't ring it again" is said of the bell. Else of the creature, where one is named.
  const thing = [...earlier.matchAll(new RegExp(`\\b${verb.replace(/e$/i, '').replace(/[^\w]/g, '.')}\\w* (?:the|a|an|your|this|that) ((?:[\\w'-]+ ){0,2}?[\\w'-]+)`, 'gi'))].at(-1)?.[1];
  return thing ? new RegExp(`\\b${SOMEONE}\\b`, 'i').test(thing) : new RegExp(`\\b${SOMEONE}\\b`, 'i').test(earlier);
}
const GO_ON = "(?:(?!,? (?:and|but|or|so) (?:you|this|once)\\b)[^.;])*";
const ONE_IS = rx(`\\b(it|they|he|she|(?:a|an|the|that|each|any|no|one|such) (?:[\\w'-]+ ){0,2}?${SOMEONE}) (?:can't|cannot|can not|can|may not|must|is immune|are immune)\\b${GO_ON}`, 'gi');
// "It can't be used again", "it can't be rung again": the thing, whoever stands before it.
const OF_A_THING = new RegExp(`^\\w+ (?:can't|cannot|can not|may not|can|must) (?:only )?(?:be (?!(?:affected|targeted|chosen|healed|cured|cursed|marked|harmed|damaged|moved|touched|the target|subject|under|immune|${CONDITIONS.join('|')})\\b)[a-z]+|recharge|cool)`, 'i');
const YOU_NOT = rx(`\\b(?:you (?:can't|cannot|can not|may not|must)|you can only)\\b${GO_ON}`, 'gi');
/** The words without what limits the feature for one target only. */
const apartFromOne = (text) => text.replace(ONE_IS, (said, who, at) => (/^(?:it|they|he|she)$/i.test(who) && (OF_A_THING.test(said) || !new RegExp(`\\b${SOMEONE}\\b`, 'i').test(text.slice(0, at))) ? said : ' '.repeat(said.length)))
  .replace(YOU_NOT, (said, at) => (forOneTarget(said, text.slice(0, at)) ? ' '.repeat(said.length) : said));
// Words about a rest that limit no use: how many there may be at a time, who may see it, and when a choice may be changed.
const NO_USE = rx("\\b(?:only|no more than|can't have|cannot have|can have)\\b[^.;,]*\\bat (?:a time|once|the same time)\\b|\\bonly (?:you|one (?:[\\w'-]+ )?[\\w'-]+|the [\\w'-]+)(?: [\\w'-]+){0,3}? (?:can|may) (?:see|hear|sense|read|feel|hold|have|open|wear|carry)\\b[^.;]*|\\b(?:chang\\w*|swap\\w*|replac\\w*|switch\\w*)\\b(?: (?:the|this|that|your|which|what|its|it))?(?: [\\w'-]+)? (?:types?|choices?|kinds?|elements?|colou?rs?|options?|selections?|spells?|cantrips?|damage)\\b[^.;]*|\\b(?:types?|choices?|kinds?|elements?|colou?rs?|options?|selections?)\\b[^.;]*\\b(?:chang|swap|replac|switch)\\w*[^.;]*|\\bmust (?:be|stay|remain|stand) (?:within|near|in|on|at|inside|awake|wearing|holding)\\b[^.;]*", 'gi');
const USE_LIMIT = rx("\\b(?:can't|cannot|can not|may not|must|only)\\b[^.;]*\\bagain\\b[^.;]*\\b(?:dawn|dusk|day|midnight|sunrise|24 hours|hours?|days?|week)\\b|\\brecharges?\\b[^.;]*\\brests?\\b|\\b(?:once|twice|(?:one|two|three|four|five|\\d+) (?:times|uses))\\b[^.;]*\\b(?:before|after|when|on|between|until)\\b[^.;]*\\brests?\\b|\\b(?:can't|cannot|can not|may not|must|only)\\b[^.;]*\\b(?:until|before|after|unless)\\b[^.;]*\\brest\\b|\\b(?:must|need to|have to) (?:complete|finish|take) an? (?:short|long)[^.;]*\\brest\\b|\\b(?:once|twice|(?:two|three|four|\\d+) times) (?:per|every|each|between|a) (?:(?:short|long)[^.;]*\\brest\\b|day\\b)|\\b(?:a number of|\\w+) (?:times?|uses)\\b[^.;]*\\b(?:equal to|per|between|until|before)\\b[^.;]*\\b(?:rests?|modifier|bonus|level)\\b|\\b(?:shares?|same) (?:the )?(?:same )?(?:number of )?uses\\b");
const USED_FOR = rx("\\byou(?: also)? (?:can|may)(?: also)? (?!(?:not|only|do|use|be|see|hear|smell|sense|breathe|hold|speak|read|understand|walk|stand|climb|swim|fly|move|jump|carry|live|survive|sleep|eat|drink|end|always|still|never|hover)\\b)[a-z]+|\\byou can use (?:this|it)\\b[^.]* to (?!a |an |the |your )[a-z]+");

/** A text with these stretches blank, as long as it was. */
function blanked(text, spans) {
  let out = '';
  let at = 0;
  for (const [a, b] of [...spans].sort((x, y) => x[0] - y[0])) {
    if (b <= at) continue;
    out += text.slice(at, Math.max(a, at)) + ' '.repeat(b - Math.max(a, at));
    at = b;
  }
  return out + text.slice(at);
}

/** A formula the sheet can work out, for "your Wisdom modifier" and the like. */
function formulaOf(words) {
  const w = words.toLowerCase().replace(/\s+/g, ' ');
  const abil = new RegExp(ABIL_RE, 'i').exec(w);
  const plus = /^(\d+) (?:\+|plus)/.exec(w)?.[1];
  const one = abil ? ab(abil[0]) : /\blevel\b/.test(w) ? 'level' : 'pb';
  if (/^half/.test(w)) return /rounded up/.test(w) ? `(${one} + 1) / 2` : `${one} / 2`;
  if (/^(?:twice|two times)/.test(w)) return `${one} * 2`;
  if (/^three times/.test(w)) return `${one} * 3`;
  return plus ? `${plus} + ${one}` : one;
}

/**
 * How often a feature may be used and when that comes back, with every sentence
 * part that says so: { max, min, recharge, shortRest, spans }, or null while one
 * half is missing.
 */
function usesIn(sentences, name) {
  // The long patterns below only where there is something to find.
  if (!sentences.some((s) => /\brests?\b/i.test(s.text))) return null;
  const spans = [];
  let max = null;
  let min = null;
  let recharge = null;
  let shortRest = null;
  const own = `(?:${THING}|${String(name || 'x').replace(/[^\w' -]/g, '.')})`;
  const read = (s, src) => {
    const m = rx(src).exec(s.text);
    // "You can't curse the same foe again until ..." counts for that foe.
    // "Once a seal has been spent, you can't draw it again until ...": the seal rests, and not this feature.
    if (m && rx('\\b(?:once|after|when) (?:an?|any|each) (?!(?:use|feature|ability|power|trait|benefit|option)\\b)[^,;]*\\b(?:has been|is|was|have been|are) (?:expended|spent|used|used up|drained|emptied|consumed)\\b[^,;]*,? *$').test(s.text.slice(0, m.index))) return null;
    if (m && /\bagain\b/i.test(m[0]) && forOneTarget(m[0], `${sentences.slice(0, sentences.indexOf(s)).map((x) => x.text).join(' ')} ${s.text.slice(0, m.index)}`)) return null;
    if (m) spans.push([s.from + m.index, s.from + m.index + m[0].length]);
    return m;
  };
  for (const s of sentences) {
    if (!/\b(?:times?|uses|once|twice|after|again|before|regain\w*|recover\w*|until)\b/i.test(s.text)) continue;
    let m;
    // "Once you use this a number of times equal to ..., you can't" is that number, and never one.
    const many = max === null && rx(`(?:once|after) you(?: have|'ve)? (?:use|used) ${own} (?:${COUNT}|(a number of times)[^.;]*?)${LEAST},? you (?:can't|cannot|can not|may not|must) [^.;]*?\\ban? ${REST}`).exec(s.text);
    if (many) {
      if (many[3] || (many[1] && !/^(?:twice|\w+ (?:times|uses))$/i.test(many[1]))) return null;
      max = many[1] ? String(numberOf(many[1].split(/\s/)[0])) : formulaOf(many[2]);
      if (/min/i.test(many[0])) min = 1;
      recharge = /short/i.test(many[4]) ? 'short' : 'long';
      spans.push([s.from + many.index, s.from + many.index + many[0].length]);
      continue;
    }
    // "Each of them once per long rest" is a pool for each, and one pool is less.
    if (max === null && !/\beach\b[^.;]*\bonce\b(?! you\b)/i.test(s.text)) {
      if ((m = read(s, `(?:can|may)(?: also)? (?:use|cast|do) (?:it|${own}|the spell|this spell|that spell|so) (once|twice|(?:two|three|four|five|\\d+) times)(?: (?:with|using) ${own})?(?:,? (?:between|per|each|every|before finishing) (?:an? )?${REST}s?| and (?:you )?must (?:finish|complete|take) an? ${REST} before you can (?:use|cast|do) (?:it|so|this) again|,? (?:and )?(?:you )?regain(?:ing)? (?:the|its|your) (?:use|uses|ability to do so)(?: of (?:it|${own}))? (?:after|when|on|upon) (?:you )?(?:(?:finish(?:ing)?|complet(?:e|ing)|tak(?:e|ing)) )?an? ${REST})(?=[ ,.;]|$)`))) {
        max = String(numberOf(m[1].split(/\s/)[0].replace(/^once$/i, 'one')));
        recharge = /short/i.test(m[2] || m[3] || m[4]) ? 'short' : 'long';
      } else if ((m = read(s, `a number of (?:times|uses) (?:per|between|each|every) ${REST}s?,? equal to (${FORMULA})${LEAST}(?=[ ,.;]|$)`))) {
        max = formulaOf(m[2]);
        if (/min/i.test(m[0])) min = 1;
        recharge = /short/i.test(m[1]) ? 'short' : 'long';
      } else if ((m = read(s, `(?:you can (?:use|take|do) ${own}|(?:and )?you can do so|you have) ${COUNT}${LEAST}(?=[ ,.;]|$)(?! (?:per|on|a|each) (?:turn|round))`))) {
        max = m[1] ? String(numberOf(m[1].split(/\s/)[0].replace(/^once$/i, 'one'))) : formulaOf(m[2]);
        if (/min/i.test(m[0])) min = 1;
        const per = rx(`^(?:,? )(?:per|between|each|every) ${REST}s?`).exec(s.text.slice(m.index + m[0].length));
        if (per) { recharge = /short/i.test(per[1]) ? 'short' : 'long'; spans.push([s.from + m.index, s.from + m.index + m[0].length + per[0].length]); }
      } else if ((m = read(s, `(?:in this way |with ${own} |this way )?a number of (?:times|uses) equal to (${FORMULA})${LEAST}(?=[ ,.;]|$)(?! (?:per|on|a|each) (?:turn|round))`))) {
        max = formulaOf(m[1]);
        if (/min/i.test(m[0])) min = 1;
      } else if ((m = read(s, `(twice|(?:two|three|four|five|\\d+) times)(?=,? (?:and|then|after which) (?:you )?regain (?:all|any|the|your)\\b[^.;]*\\brest\\b)`))) {
        max = String(numberOf(m[1].split(/\s/)[0]));
      } else if ((m = rx(`^(?:(?:and|but|then|afterwards?),? |(?:once|after|when) you(?: have|'ve)? (?:use|used) ${own}(?: ${COUNT})?,? )?you can (?:use|do) (?:${own}|so) again after an? ${REST}(?= ?(?:[,.;]|$))`).exec(s.text.trimStart()))) {
        // Any other word before it, "if you pay ...", is a price or a case nobody read.
        max = m[1] ? String(numberOf(m[1].split(/\s/)[0].replace(/^once$/i, 'one'))) : m[2] ? formulaOf(m[2]) : '1';
        recharge = /short/i.test(m[3]) ? 'short' : 'long';
        spans.push([s.from, s.to]);
      } else if ((m = read(s, `once per ${REST}(?=[ ,.;]|$)`))) {
        max = '1';
        recharge = /short/i.test(m[1]) ? 'short' : 'long';
      } else if ((m = read(s, `(?:once|after) you (?:use|have used|do|do so|take|activate|make)(?: ${own})?,? you (?:can't|cannot|can not|must|have to|need to) (?:(?:use ${own}(?: again)?|do (?:so|it|this) again|again use ${own}) (?:until|unless|before) you (?:finish|complete|have finished|take)|wait until you (?:finish|complete|have finished|have completed)|finish) (?:an?|another) ${REST}(?: (?:before|in order to|to) (?:you can )?(?:use ${own}|do so) again)?${ENDS}`))
        || (m = read(s, `you (?:can't|cannot) (?:use ${own}|do so) again until you (?:finish|complete) an? ${REST}${ENDS}`))
        // A spell this gives, by its "it": of "one of these spells" there may be a use for each.
        || (m = read(s, `once you (?:do(?: so)?|cast|have cast)(?: (?:it|the spell|this spell|that spell))?(?: (?:in this way|this way|(?:with|using) ${own}))?,? you (?:can't|cannot|can not) (?:cast (?:it|the spell|this spell|that spell)(?: (?:in this way|this way|(?:with|using) ${own}))? again|do so again|cast it again (?:in this way|this way)) until you (?:finish|complete|have finished) an? ${REST}${ENDS}`))
        || (m = read(s, `${own} (?:can't|cannot|can not) be used again until you (?:finish|complete|have finished) an? ${REST}${ENDS}`))
        || (m = read(s, `you must (?:finish|complete) an? ${REST} before you can (?:use ${own}|do so) again${ENDS}`))
        || (m = read(s, `you (?:can't|cannot|can not) (?!(?:use|cast|do|be|take|regain|benefit|have|make|move)\\b)[a-z][\\w'-]*(?: [\\w'-]+){0,3} again (?:until|before) (?:you (?:finish|complete|have finished) an? ${REST}|the next dawn|dawn)${ENDS}`))
        || (m = read(s, `you must (?:finish|complete|take) an? ${REST} before you (?!can\\b)[^.,;]{2,30} again(?= ?[.,;)]|$)`))
        || (m = read(s, `(?:once|after) you(?: have|'ve)? (?:use|used) ${own},? you (?:must|have to|need to) (?:finish|complete|take) an? ${REST} before (?:using ${own}|doing so) again(?= ?[.,;)]|$)`))
        || (m = read(s, `(?:once|after) you(?: have|'ve)? (?:use|used) ${own},? you (?:must|have to|need to) (?:finish|complete|take) an? ${REST} to (?:regain|recover|get back) (?:your |the |its )?(?:use|uses|ability to use) ?(?:of )?(?:it|${own})(?= ?[.,;)]|$)`))
        || (m = read(s, `(?:once|after) you(?: have|'ve)? (?:use|used) ${own},? you (?:can't|cannot|can not|may not) (?:use ${own}|do so|do this) again (?:until|before) (?:after )?(?:you )?(?:finish|complete|finishing|completing|have finished|have completed|taking|you take|the end of) an? ${REST}${ENDS}`))
        // "Once you wake a stone with this feature, you can't do so again until ..."
        || (m = read(s, `(?:once|after) you [^.,;]{3,60} (?:with|using) ${THING},? you (?:can't|cannot|can not|may not) (?:use ${own}|do so) again until you (?:finish|complete|have finished) an? ${REST}${ENDS}`))
        // One cast without a slot, "and you regain the ability to do so when you finish a Long Rest".
        || (m = read(s, `you can(?: also)? cast (?:it|the spell|this spell|that spell) once (?:without (?:(?:using|expending|spending) )?an? spell slot|for free|at no cost),? and (?:you )?regain the ability to do so when you (?:finish|complete)(?: your [\\w' ]{3,40} over the course of)? an? ${REST}(?= ?[.,;)]|$)`))) {
        max = '1';
        recharge = /short/i.test(m[1] || '') ? 'short' : 'long';
      }
    }
    // Uses, and no Hit Dice: with the rest first the word has to be there.
    if ((m = rx(`(?:and )?(?:you )?(?:regain|recover)(?:ing)? (?:all|any|your|(?=(?:expended|spent) uses))(?: of)?(?: (?:its|your|the|these|them))? ?(?:expended|spent|used)?(?: uses?)?(?: of ${own}| of it| of them)? (?:(?:when(?:ever)?|after|each time|once|upon|as) (?:you )?(?:finish|complete|finishing|completing|taking)(?: your [\\w' ]{3,40} over the course of)?|on|upon|after|at the end of|with) an? ${REST}(?=[.,;)]|$)`).exec(s.text)
      || rx(`(?:when(?:ever)?|after|each time) you (?:finish|complete) an? ${REST},? you (?:regain|recover) (?:all|any)(?: of)?(?: (?:its|your|the|these))? ?(?:expended|spent|used)? uses?(?: of ${own}| of it)?(?=[.,;)]|$)`).exec(s.text))) {
      if (max !== null) {
        spans.push([s.from + m.index, s.from + m.index + m[0].length]);
        recharge = /short/i.test(m[1]) ? 'short' : 'long';
      }
    }
    if (max !== null && (m = read(s, '(?:you )?regain one(?: expended)? use when you finish a short rest(?=[ .,;])'))) shortRest = 1;
  }
  return max !== null && recharge ? { max, min, recharge: shortRest ? 'long' : recharge, shortRest, spans } : null;
}

// "until you use Rage", "unless you spend 3", "or expend one", "instead of expending": spoken of, and not paid for a press.
const NOT_PAID = rx("\\b(?:unless|until|while|when(?:ever)?|after|before|for example|instead of|rather than|without|or(?= (?:you (?:can |may )?|by )?$))\\b[^,;]*$");
const BACK = rx("^[^.]*?\\b(?:to (?:use|do|take|activate) (?:it|this|so|that)\\b[^.,;]*\\bagain|to (?:regain|restore|recover|replenish|reset) (?:(?:one|a|an|all|any|the|your|its) )*(?:expended |spent )?(?:uses?\\b|it\\b|this\\b)|to do so\\b(?=[ .,;]*$))");
/** Is this price in `text` the price of a press? Not where it buys back what was used, or only speaks of another feature. */
function paid(text, from, to) {
  const before = text.slice(0, from);
  // "When you hit, you can spend 1": what is allowed is the price, whatever it follows on.
  if ((/^you (?:can|may) /i.test(text.slice(from, to)) ? /\b(?:or|unless) $/i : NOT_PAID).test(before) || /\bno (?:more )?(?:\w+ )?uses\b/i.test(before)) return false;
  // "Using your Action Surge also lets you ...": what happens then, and no price of it.
  if (/^us(?:e|ing)\b/i.test(text.slice(from, to)) && /^\s*(?:also\s+)?(?:allows?|lets?|gives?|grants?|you regain|makes?)\b/i.test(text.slice(to))) return false;
  return !BACK.test(text.slice(to)) && !/^[^.]*\binstead\b/i.test(before);
}

const MORE_FOR_IT = rx("^\\W*(?:(?:when|if) you do(?: so| this)?, )?you (?:can|may) (?:(?:also|additionally) (?:expend|spend)\\b|(?:expend|spend)\\b[^.;]*?(?: to (?:add|increase|extend|double|raise|improve|boost|enlarge|deal (?:an )?(?:extra|additional))\\b|\\binstead\\b))");
/** The price in one sentence, in a pool a class has: { pool, amount, from, to }, or null. */
function priceIn(s) {
  for (const pool of CLASS_POOLS) {
    const points = /points/.test(pool.said);
    const re = points
      ? rx(`(?:you (?:can|may) )?(?:expend|spend|use|expending|spending|using) (one|two|three|four|five|six|\\d+|up to (?:one|two|three|four|five|six|\\d+)) (?:of your )?${pool.said}(?! (?:equal|or more|for each|per|times|up)\\b)(?=[ .,;:])`, 'gi')
      : rx(`(?:you (?:can|may) )?(?:expend|spend|use|expending|spending|using) (?:(one|a|two|three|\\d+)(?: expended)?(?: (?:of your |of the |additional )?uses? of| of)? )?(?:your |this class's |the )?(?:uses? of (?:your |this class's )?)?${pool.said}(?: (?:feature|dice|die|uses?|options?))?(?! (?:equal|or more|for each|per|damage)\\b)(?=[ .,;:])`, 'gi');
    // "Use your reaction and 15 points of your Lay on Hands pool".
    const drawn = rx(`(?:you (?:can|may) )?(?:(?:expend|spend|use|expending|spending|using) |(?<=\\b(?:use|take|using|taking|spend) (?:your|a) (?:reaction|bonus action|action) and ))(\\d+|one|two|three|four|five|six) (?:hit )?(?:points?|uses?) (?:from|of|in) (?:your |the )?${pool.said}(?: (?:pool|feature))?(?=[ .,;:])`, 'gi');
    for (const m of [...s.text.matchAll(re), ...s.text.matchAll(drawn)]) {
      const to = m.index + m[0].length;
      if (paid(s.text, m.index, to)) return { pool, amount: m[1] && !/^up to/i.test(m[1]) ? numberOf(m[1]) : 1, ...(/^up to/i.test(m[1] || '') ? { open: true } : {}), from: s.from + m.index, to: s.from + to };
    }
  }
  return null;
}

/** "Berries" for "Berry": the name a pool of such things goes by. */
const severalOf = (name) => (/(?:s|dice)$/i.test(name) ? name : /[^aeiou]y$/i.test(name) ? `${name.slice(0, -1)}ies` : /(?:ch|sh|x|z)$/i.test(name) ? `${name}es` : `${name}s`);
const NAMED_DIE = '(?:hit )?(?:dice|die) of (?:the )?[a-z][\\w\'-]*|(?!hit\\b|temporary\\b|death\\b|ability\\b|spell\\b|that\\b|those\\b|these\\b|this\\b|the\\b|more\\b|additional\\b|extra\\b|d\\d)[a-z][\\w\'-]*(?: (?!of\\b|the\\b|or\\b)[a-z][\\w\'-]*)? (?:points?|dice|die|charges?)|hit (?:dice|die)';
/**
 * A price in a pool of the page's own, "expend one battle die" or "spend two Points of Ash", in one
 * sentence: { resource, amount, from, to } or null. The name is the pool's as the page declares it.
 */
function ownPriceIn(s, brew) {
  // What is expended may be called anything: "expend a charged ember".
  for (const m of [...s.text.matchAll(rx(`(?:you (?:can|may|must) )?(?:expend|spend|give|sacrifice|expending|spending|sacrificing)s?(?: (?:it|them|that creature|the creature|the target|your ally|the ally))? (an?|one|two|three|four|five|six|\\d+)(?: of)?(?: (?:your|the|these|those))?(?: (?:unexpended|unspent|remaining|available))? (${NAMED_DIE}|points? of (?:the )?[a-z][\\w'-]*)(?! (?:equal|or more|for each|per|times|up|of)\\b)(?=[ .,;:]|$)`, 'gi')),
    ...s.text.matchAll(rx(`(?:you (?:can|may|must) )?expend(?:ing)? (an?|one|two|three|\\d+)(?: of your)? ((?!(?:use|uses|spell|slot|hit|minute|hour|day|round|turn|action|bonus|reaction|amount|number|additional|extra|foot|feet)\\b)[a-z][\\w'-]*(?: (?!(?:slots?|uses?|of|to|and|or|from|in|on|for)\\b)[a-z][\\w'-]*){0,2}?)(?= ?[.,;]| (?:to|and|from|in|on|for)\\b)`, 'gi'))]) {
    const to = m.index + m[0].length;
    const said = m[2].replace(/\s+/g, ' ').replace(/^(?:your|the) /i, '');
    if (poolCalled(said) || !paid(s.text, m.index, to)) continue;
    const many = caps(said.toLowerCase()).replace(/\bDie\b/, 'Dice').replace(/\b(Point|Charge)\b/, '$1s').replace(/ Of (?=\w)/g, ' of ');
    return { resource: poolNamed(/\b(?:Dice|Points|Charges)\b/.test(many) ? many : severalOf(many), brew), amount: numberOf(m[1]), from: s.from + m.index, to: s.from + to };
  }
  // "Expend one use of your Ember Song": the pool bears the name of the feature.
  const use = rx(`(?:you (?:can|may|must) )?expend(?:ing)? (an?|one|two|three|\\d+)(?: of your)? uses? of (?:your |the |its )(?!(?:feature|ability|power|trait|spell|item|weapon|magic)\\b)([a-z][\\w'-]*(?: (?!(?:of|to|and|or|from|in|on|for|when|feature|ability)\\b)[a-z][\\w'-]*){0,2}?)(?: (?:feature|ability))?(?= ?[.,;]| (?:to|and|from|in|on|for|when)\\b)`).exec(s.text);
  if (use && !poolCalled(use[2]) && paid(s.text, use.index, use.index + use[0].length)) return { resource: poolNamed(caps(use[2].toLowerCase()), brew), amount: numberOf(use[1]), from: s.from + use.index, to: s.from + use.index + use[0].length };
  return null;
}
const POOL_NAME = "(?!hit\\b|temporary\\b|spell\\b)([a-z][\\w'-]*(?: (?!of\\b)[a-z][\\w'-]*)? (?:points?|dice|charges?)|(?:points?|dice) of [a-z][\\w'-]*)";
/**
 * Pools a page declares by a name of their own: "You start with four soot points", and somewhere how a rest
 * brings the spent ones back. [{ effect, spans, doubt }]. Both halves must be there.
 */
function declaredPools(sentences, name) {
  const out = [];
  for (const s of sentences) {
    // "You can set a number of snares equal to ..., and you regain all expended snares when ...": both halves in one sentence, or
    // a name with capitals and the rest in the next: "You gain a number of Tide Marks equal to ... These Tide Marks recharge after ..."
    const own = rx(`\\byou (?:can [a-z]+|have|gain|get) (?:a )*(?:maximum )?(?:number|total|pool) of ((?!times\\b|uses\\b|temporary\\b|hit\\b|additional\\b|extra\\b|creatures?\\b|targets?\\b|spells?\\b|cantrips?\\b|feet\\b)[a-z][\\w'-]*(?: (?!equal\\b)[a-z][\\w'-]*)?) equal to (${FORMULA})${LEAST}`).exec(s.text);
    const rest = own && (rx(`^,? (?:and )?(?:you )?regain all (?:of )?(?:your |the )?(?:expended |spent |used )[a-z]+ (?:when(?:ever)? you (?:finish|complete)|after|on|at the end of) an? ${REST}`).exec(s.text.slice(own.index + own[0].length)));
    const later = own && !rest && /^[A-Z]/.test(own[1]) && sentences.map((x) => [x, rx(`\\b(?:these |those |the |your )?${own[1].replace(/[^\w' -]/g, '.')} (?:recharge|come back|return|are regained|refresh)s? (?:after|on|when you finish|with|at the end of) an? ${REST}`).exec(x.text)]).find(([, b]) => b);
    if (rest || later) {
      const to = s.from + own.index + own[0].length;
      out.push({ effect: { type: 'resource', name: caps(own[1].toLowerCase()), max: formulaOf(own[2]), ...(/min/i.test(own[0]) ? { min: 1 } : {}), recharge: /short/i.test((rest || later[1])[1]) ? 'short' : 'long' },
        spans: rest ? [[s.from + own.index, to + rest[0].length]] : [[s.from + own.index, to], [later[0].from + later[1].index, later[0].from + later[1].index + later[1][0].length]], doubt: null });
      continue;
    }
    const m = rx(`\\byou (?:have|begin with|start with|gain|get) (?:(?:a pool of )?(two|three|four|five|six|\\d+) ${POOL_NAME}|(?:a pool of|a number of) ${POOL_NAME},? equal to (${FORMULA}))(?= ?[.,;(]|$| which\\b)`).exec(s.text)
      || rx(`\\b(?:the )?number of (dice|points)() in (?:this|the|your) pool (?:is equal to|equals|is) (${FORMULA})(?= ?[.,;(]|$)`).exec(s.text);
    if (!m) continue;
    const plainPool = /^(?:dice|points)$/i.test(m[1] || '');
    const called = plainPool ? name : caps((m[2] || m[3]).toLowerCase().replace(/\bpoint\b/, 'points')).replace(/ Of /, ' of ');
    if (!called || poolCalled(called)) continue;
    const back = sentences.map((x) => [x, rx(`\\b(?:regains?|recovers?) all(?: of)?(?: (?:your|its|the))? ?(?:expended |spent |used )?(?:${plainPool ? 'dice|points' : called.replace(/s$/i, '')}s?|(?:dice|points|of them)) (?:when(?:ever)? you (?:finish|complete)|after|on|at the end of) an? ${REST}`).exec(x.text)]).find(([, b]) => b);
    if (!back) continue;
    const word = bareName(called).replace(/[^\w' -]/g, '.');
    const more = sentences.some((x) => x !== s && (rx(`\\b(?:another|additional|more|extra)\\b[^.]*\\b${word}\\b|\\b${word}\\b[^.]*\\b(?:increases?|more|additional|column|table)\\b`).test(x.text)) && rx('\\blevels?\\b|\\bcolumn\\b|\\btable\\b').test(x.text));
    out.push({ effect: { type: 'resource', name: called, max: plainPool || m[4] ? formulaOf(plainPool ? m[3] : m[4]) : String(numberOf(m[1])), recharge: /short/i.test(back[1][1]) ? 'short' : 'long' },
      spans: [[s.from + m.index, s.from + m.index + m[0].length], [back[0].from + back[1].index, back[0].from + back[1].index + back[1][0].length]], doubt: more ? 'it grows with the level' : null });
  }
  return out;
}
const SLOT_PAID = rx('\\b(?:expend|spend|use|expending|spending|using) (?:an?|one|two|your|any)(?: [\\w-]+){0,4}? spell slots?\\b');

// The words a list of spells is brought in with, and no others: "cast one of
// them without a slot" and "add them to the list you choose from" have more in them.
const SPELL_TALK = new Set(('you your gain gains learn have has are is get access to certain additional additionally extra the a an of these those this that them it they spell spells cantrip '
  + 'when at reach in on and as for with again also always once prepared prepare listed list shown noted table below following each day number total against count counts '
  + "don't doesn't do does not level levels class subclass known know that's which if already isn't aren't included thereafter from feature "
  + "starting lastly but or an access some again cantrips particular considered nonetheless appear appears new connection link noted total your you've "
  + 'oath domain circle patron archetype tradition college conclave school magic features grant grants granted by').split(' '));
const CLASS_WORDS = /^(?:barbarian|bard|cleric|druid|fighter|monk|paladin|ranger|rogue|sorcerer|warlock|wizard|artificer)'?s?$/i;
/** Is this sentence only the talk around a list of spells? Names with a capital are names of tables and spells. */
function isSpellTalk(sentence, names) {
  if (!/\b(?:prepared|spells?|cantrips?|table|count)\b/i.test(sentence)) return false;
  if (/\b(?:choose|choice|cast|instead|replace|once(?! (?:prepared|you|it)\b))\b/i.test(sentence) || /\b(?:in|at|on|during|by|under|with) [A-Z]/.test(sentence)
    || (/\bagainst\b/i.test(sentence) && !/\b(?:don't|doesn't|not)\b/i.test(sentence))) return false;
  return sentence.replace(/\b\d+(?:st|nd|rd|th)?\b/g, ' ').split(/[^A-Za-z']+/).filter(Boolean)
    .every((w, i) => SPELL_TALK.has(w.toLowerCase()) || CLASS_WORDS.test(w) || names.has(w.toLowerCase()) || (i > 0 && /^[A-Z]/.test(w)));
}
const LONGER_LIST = rx('\\b(?:expanded (?:list|spell)|choose from|added to the \\w+ spell list|are added to)');

const PLAIN_LIST = new Set('spell spells list lists table expanded additional bonus always prepared known granted circle domain oath patron conclave archetype origin college school tradition order path way pact bloodline subclass specialist class level the of and a an your for at magic innate extra learned new free cantrips cantrip'.split(' '));
const nameWords = (t) => plainly(t).toLowerCase().replace(/'s\b/g, '').split(/[^a-z]+/).filter((w) => w.length > 2 && !PLAIN_LIST.has(w)).map((w) => w.replace(/s$/, ''));
/** Is the table headed "Ash Warden Spells" in a feature of the Tide Warden? Then it is somebody else's. */
function ofAnother(raw, feature, brew) {
  if (!brew?.name) return false;
  const mine = new Set([...nameWords(brew.name), ...nameWords(feature.name || '')]);
  const heads = [...String(raw || '').matchAll(/(?:^|\n)[^\S\n]*(?:\*\*|#+ )([^*\n|]{4,60}?)\W*(?:\*\*)?[^\S\n]*(?=\n)/g)].filter((m) => /\bspells?(?: list)?$/i.test(m[1].trim()) && /^\s*\|/.test(raw.slice(m.index + m[0].length)));
  if (!heads.length || mine.size === 0) return false;
  // Names that are the hero's own, and those that name nobody.
  return heads.every((m) => anothers(m[1], mine));
}
/** Do these words name somebody, "Ash Warden Spells", and nobody of `mine`? */
function anothers(head, mine) {
  const words = nameWords(head);
  return words.length > 1 && /^[A-Z]/.test(head.trim()) && !words.some((w) => [...mine].some((x) => x.startsWith(w) || w.startsWith(x))) && !CLASS_WORDS.test(words[0]);
}
const NOT_MINE = 'the table bears the name of another';
/** Why a table of spells may not be a list the hero has, by the hero's own level: or null. */
function listDoubt(text, table, byLevel) {
  // "These are druid spells for you" makes them spells of the class, and gives the hero none.
  if (LONGER_LIST.test(text) || (rx('\\b(?:are|count as|become) (?:all )?[a-z]+ spells for you\\b').test(text) && !/\b(?:prepared|learn|gain|know|get)\b/i.test(text))) return 'it only makes the list to choose from longer';
  if (/\|\s*spell level\s*\|/i.test(table) || (/\bspell level\b/i.test(text) && Math.max(...Object.keys(byLevel).map(Number)) <= 5)) return 'by the level of the spell';
  const heads = [...table.matchAll(/^\s*\|.*\blevel\b.*\|\s*$/gim)].length;
  // "When you choose this oath" is how it arrives, and a cantrip to choose is beside the list.
  const asks = sentencesOf(text).some((s) => /\b(?:choose|choice|chosen|pick|select)\b/i.test(withoutOpeners(s.text)) && !/\b(?:cantrip|replace|another spell|one spell|a spell|one of (?:the|these|those) spells|one or more)\b/i.test(s.text));
  return heads > 1 || asks ? 'one table of several' : null;
}

/** The words of a feature that only say what its table of spells says. */
function spellSpans(text, sentences, byLevel, name, known) {
  const own = new Set(plainly(name).toLowerCase().split(/[^a-z']+/));
  const spells = Object.values(byLevel).flat().map((n) => n.toLowerCase());
  const spans = [];
  for (const s of sentences) {
    if (/^\|/.test(s.text)) { spans.push([s.from, s.to]); continue; }
    // A table that lost its lines: "3rd heat metal, magic weapon 5th ..."
    const left = s.text.replace(/[.\s]+$/, '').split(/[,]|\b\d+(?:st|nd|rd|th)\b/).map((x) => x.trim()).filter((x) => x && !spells.includes(spellNow(x, known).toLowerCase())).join(' ');
    if (!left || isSpellTalk(left, own)) spans.push([s.from, s.to]);
  }
  return spans.length ? spans : [[0, 0]];
}

/** Names or records, as a Set of names. */
const namesOf = (spells) => (spells ? new Set([...spells].map((s) => s?.name || s)) : null);

/** The pools that are there already: those of the page's own class, or of the table's own class it is for. */
const poolsThere = (brew) => new Set([...(brew.pools || []), ...(listsHere().classes.find((c) => c.custom && c.id === brew.class)?.features || [])
  .flatMap((f) => f.effects.filter((e) => e.type === 'resource').map((e) => e.name))].map((n) => bareName(n)));
const bareName = (n) => String(n || '').toLowerCase().replace(/\s+(?:points?|dice|die|uses?)$/, '').replace(/s$/, '');

/** The pool of these words as the page or the class calls it, "Grit Points" for "Grit Point", or as it was said. */
const poolNamed = (words, brew) => [...(brew.features || []), ...(listsHere().classes.find((c) => c.custom && c.id === brew.class)?.features || [])]
  .flatMap((f) => [...(f.effects || []), ...(f.suggestions || []).map((s) => s.effect)]).find((e) => e.type === 'resource' && bareName(e.name) === bareName(words))?.name || words;
/** Something is paid, or it goes only so often: "expend one", "it costs 1", "you can do so twice". Time that is spent is no price. */
const PAYS = rx("\\b(?:expend\\w*|spend(?:s|ing)?(?! (?:\\d+|an?|one|ten) (?:minutes?|hours?|days?|rounds?))|costs?|(?:can |may )(?:only )?do (?:so|this|that) (?:again|only|once|twice|(?:\\d+|one|two|three|four|five|six) times|a number of times)|no more than (?:once|twice|\\w+ times)|for (?:each|every) \\w+ (?:slot|level|point)|per (?:spell |slot )?(?:slot|level)\\b)");
/** For a rule that was taken before prices were read: free damage on every hit from words that name a price. Said on the bench, never changed by itself. */
export function unpaidWords(effect, feature) {
  if (effect.type !== 'damage_rider' || effect.cost) return null;
  const text = plainly(feature.text);
  return PAYS.test(text) || priceIn({ from: 0, text }) || usesIn(sentencesOf(text), feature.name)
    ? 'Its words name a price or a number of uses. The test fights add this damage to every hit, and nothing pays for it' : null;
}
/* ---- several powers in one feature ---- */
const PRESSED = new Set(['action_option', 'reaction_option', 'friend_help']);
const HEAD_AT = /(^|\n|[.!?:]["')]?\s)([ \t]*(?:[\u2022\u25cf-]\s*)?)(\*\*\*|\*\*_|\*\*|_)([^*_\n]{2,60}?)([.:]?)(\*\*\*|_\*\*|\*\*|_)([.:]?)(?=\s)/g;
const POWER_TABLE = /^\|\s*(?:abilit(?:y|ies)|powers?|actions?|techniques?|features?)\s*\|\s*(?:descriptions?|effects?|text)\s*\|$/i;
/**
 * The powers under headings of their own in one feature, "**Burn.** ..." or the
 * rows of a table "Ability | Description": { parts: [{ name, text, from }], leads }.
 * `leads` are the words that stand before them and are told of all. Null where
 * there are not two, or where a heading has a price or a need in it.
 */
function partsOf(feature) {
  const raw = String(feature.text || '');
  const marks = [];
  for (const m of raw.matchAll(HEAD_AT)) {
    const end = m.index + m[0].length;
    // Bold words in a sentence are no heading: it has a stop, or a line of its own.
    if (!(m[5] || m[7] || (m[3] !== '_' && raw[end] === '\n')) || (m[3] === '_' && !m[5])) continue;
    // The name of a picture and who made it.
    if (/^["'\u201c\u2018]|\bart(?:ist)?\b|\bcredits?\b/i.test(m[4])) continue;
    marks.push({ at: m.index + m[1].length, from: end, name: m[4].trim() });
  }
  let i = 0;
  let table = null;
  for (const line of raw.split('\n')) {
    const said = line.trim();
    if (!said.startsWith('|')) { if (table && said) { marks.push({ at: i, from: i, name: null }); table = null; } else if (said) table = null; }
    else if (POWER_TABLE.test(said)) { table = {}; marks.push({ at: i, from: i, name: null, skip: true }); }
    else if (table && !/^[|\s:-]+$/.test(said)) {
      const cells = /^(\s*\|([^|]*)\|)([^|]*)\|\s*$/.exec(line);
      if (!cells) return null;
      marks.push({ at: i, from: i + cells[1].length, to: i + cells[1].length + cells[3].length, name: cells[2].replace(/[*_]/g, '').replace(/[.:]$/, '').trim(), row: true });
    }
    i += line.length + 1;
  }
  marks.sort((a, b) => a.at - b.at);
  const parts = marks.map((m, n) => ({ ...m, text: m.skip ? '' : raw.slice(m.from, m.to ?? marks[n + 1]?.at ?? raw.length) }));
  const named = parts.filter((p) => p.name);
  if (named.length < 2 || named.some((p) => /[\d(]|\b(?:costs?|prerequisites?|requirements?|options?)\b/i.test(p.name)) || new Set(named.map((p) => p.name)).size < named.length) return null;
  // What stands before a table is told of its rows.
  const leads = [{ from: 0, text: raw.slice(0, marks[0].at) }, ...parts.filter((p, n) => p.name === null && !p.skip || marks[n + 1]?.skip)];
  return { parts: named, leads };
}
// Words before the powers that let the hero have only one, or that make things and no powers.
const ONE_ONLY = rx('\\b(?:cho(?:ose|ice|sen|osing)|pick|select\\w*|decid\\w*|either|one of|depend\\w*|based on|determin\\w*|roll|random\\w*|whichever|options? (?:that )?you know|(?:two|three|four|five|\\d+) (?:of|from) (?:the following|these|those))\\b');
// "You learn two of the following gifts", under a heading of its own: what comes after it is a list to choose from.
const SOME_OF = rx('\\b(?:one|two|three|four|five|six|\\d+) (?:of|from) (?:the following|these|those)\\b|\\b(?:one|two|three|four|five|six|\\d+) [^.;]{2,40} of your choice\\b[^.;]*\\b(?:below|following)\\b|\\b(?:choose|pick|select) (?:one|two|three|any)\\b[^.;]*\\b(?:below|following|options)\\b');
const THINGS = "(?:items?|objects?|things?|gear|equipment|infusions?|devices?|gadgets?|potions?|elixirs?|runes?|weapons?|tools|upgrades?|modifications?|blueprints?|schematics?|recipes?|inventions?|traps?|bombs?)";
const LISTED_THINGS = rx(`\\b(?:following|these|below|listed)\\b[^.:]*\\b${THINGS}\\b|\\b${THINGS}\\b[^.:]*(?:\\b(?:below|as follows|following)\\b|:\\s*$)|\\b(?:craft|make|build|create|brew|forge)\\b[^.:]*\\b${THINGS}\\b`);
const OF_ALL = rx('\\bthis feature\\b|\\b(?:these|those) (?:abilities|powers|options|features|benefits|effects|actions|techniques)\\b|\\b(?:either|any|each|both|one) (?:ability|power|option|technique)\\b');
/** What the words before the powers say of all of them: { cost?, pool? }, or null where they may not be told apart. */
function leadOf({ parts, leads }, feature, cls) {
  const said = leads.map((l) => withoutOpeners(plainly(l.text)));
  const flows = (t) => SPOKEN_ACTION.test(t) || LASTS.test(t) || /\b(?:while|during|as long as|until|unless|if)\b/i.test(t) || (FORM.test(t) && !GAINS_ALL.test(t));
  if (new RegExp(`^(?:[\\w']+ )*${THINGS}$`, 'i').test(feature.name || '') || parts.some((p) => OF_ALL.test(plainly(p.text)))) return null;
  const uses = leads.map((l) => usesIn(sentencesOf(plainly(l.text)), feature.name)).find(Boolean);
  const bare = uses ? said.map((t) => uses.spans.reduce((x, [a, b]) => x.slice(0, a) + ' '.repeat(b - a) + x.slice(b), t)) : said;
  if (uses && usesIn(sentencesOf(plainly(leads[0].text)), feature.name) === null) return null;
  if (bare.some((t) => ONE_ONLY.test(t) || LISTED_THINGS.test(t) || flows(t.replace(NO_LIMIT, ' ')))) return null;
  const mine = CLASS_POOLS.find((p) => (!cls || p.classes.includes(cls)) && (p.name === feature.name || said.some((t) => rx(`\\b${p.said} (?:options?|effects?)\\b`).test(t))));
  if (uses) {
    const { spans, max, min, recharge, shortRest } = uses;
    return mine ? null : { cost: { resource: feature.name, amount: 1 }, pool: { effect: { type: 'resource', name: feature.name, max, ...(min ? { min } : {}), recharge, ...(shortRest ? { shortRest } : {}) }, confidence: 0.85, evidence: plainly(leads[0].text).slice(...spans[0]), spans } };
  }
  if (mine) return { cost: { resource: mine.name, amount: 1 } };
  const price = said.map((t) => priceIn({ from: 0, text: t })).find(Boolean);
  if (price) return !cls || price.pool.classes.includes(cls) ? { cost: { resource: price.pool.name, amount: price.amount } } : null;
  return said.some((t) => PAYS.test(t)) ? null : {};
}

// The heading of a list to learn from, alone in its line: "Infusions", "Armor Upgrades".
const LIST_HEAD = /(?:^|\n)[^\S\n]*\*\*[^*\n]{0,40}\b(?:options|choices|upgrades|infusions|invocations|modifications|mutations|maneuvers|enhancements)\b[^*\n]{0,12}\*\*[^\S\n]*(?=\n|$)/i;
const RANKED = /\*\*[^\S\n]*\d{1,2}(?:st|nd|rd|th)[ -]level (?!(?:feature|ability|power|trait|benefit)s?\b)[a-z]+\.?[^\S\n]*(?=\n|$)/i;
const BOLD_NAME = /(?:^|\n)[^\S\n]*\*\*([^*\n]{2,60})\*\*/g;
/**
 * Where a catalogue begins, of things a hero has a few of: a heading that says so over two names or more, a word
 * that one of them may be taken, or the same heading again and again under each. -1 where there is none.
 */
function catalogueAt(raw) {
  const text = String(raw || '');
  const bold = [...text.matchAll(BOLD_NAME)];
  const times = new Map();
  for (const m of bold) { const name = m[1].toLowerCase().replace(/[.:\s]+$/, ''); times.set(name, (times.get(name) || 0) + 1); }
  // "**The Miller.** 2nd-level pact": such a line ranks the things of a list, as it ranks spells.
  if (RANKED.test(text)) return 0;
  // "Effect" and "Benefit" under each part tell of a page set in parts, and not that one of them is chosen.
  if ([...times].some(([name, n]) => n > 2 && !/^(?:effects?|benefits?|description|features?|passive|active|duration|range)$/.test(name))) return 0;
  const picks = [...text.matchAll(/\byou can (select|take|choose|apply|pick) this (?:[\w'-]+ )?(?:upgrade|option|infusion|invocation|mutation|modification)\b/gi)];
  const taken = picks.find((m) => !/^apply$/i.test(m[1]) || picks.length > 1 || bold.length > 1);
  const head = LIST_HEAD.exec(text);
  const listed = head && bold.filter((m) => m.index > head.index).length > 1;
  const from = [listed ? head.index : -1, taken ? Math.max(0, text.lastIndexOf('\n\n', taken.index)) : -1].filter((i) => i >= 0);
  return from.length ? Math.min(...from) : -1;
}
// What a hero has a few of, by the name of the list. The options of a pool a class has are there for all of its heroes.
const MENU_NAME = /\b(?:upgrades|infusions|invocations|modifications|metamagic|maledicts)\W*$/i;
// These may as well be there all at once: "Mutations", "Runes". Something has to say that a few are picked, or there are many.
const MAYBE_MENU = /\b(?:mutation|enhancement|curse|hex|gadget|invention|discover|formula|rune|trick|augment|augmentation|implant)(?:s|es|ies|e)\W*$/i;
const MANY = 4;
/** Where a list to pick from begins that a page tells by its name and lone headings, as pages out of a PDF have it, or -1. */
function menuAt(raw, name) {
  const text = String(raw || '');
  const lone = loneHeads(text);
  const heads = lone.length > 1 ? lone : [...text.matchAll(BOLD_NAME)].filter((m) => !PART_NAMES.test(m[1].trim())).map((m) => m.index);
  const asked = [...text.matchAll(/\bPrerequisites?\b *:/gi)];
  if (heads.length < 2 && !(heads.length && asked.length > 1)) return -1;
  const lead = plainly(text.slice(0, heads[0]));
  if (poolCalled(name || '') || HAS_ALL.test(lead)) return -1;
  if (rx('\\b(?:all|both|each|every one) of (?:them|these|your)\\b(?!.*\\b(?:choose|choice|one of)\\b)').test(lead)) return -1;
  // Maneuvers are learned a few at a time, where the words say so.
  const maybe = MAYBE_MENU.exec(plainly(name))?.[0].replace(/(?:s|es|ies|e)\W*$/i, '');
  const menu = MENU_NAME.test(plainly(name)) || (maybe && (heads.length >= MANY || A_CHOICE.test(lead) || rx(`\\b(?:this|that) ${maybe}`).test(text) || rx('\\b(?:you (?:learn|know|gain|pick) (?:one|two|three|four|five|\\d+)|of your choice)\\b').test(lead))) || (/\bmaneuvers\W*$/i.test(plainly(name)) && /\b(?:learn|know|choose|choice)\b/i.test(lead));
  // What stands over all of them is asked for the whole feature.
  const each = asked.filter((m) => m.index > heads[0]);
  return menu || each.length ? Math.min(heads[0], ...each.map((m) => m.index)) : -1;
}
/** Nothing of a catalogue is simply on. */
function onlyOffered(list, feature) {
  const starts = [catalogueAt(feature.text), menuAt(feature.text, feature.name)].filter((i) => i >= 0);
  if (!starts.length) return list;
  const from = Math.min(...starts);
  const text = plainly(feature.text);
  return list.map((s) => {
    const i = s.spans?.[0]?.[0] ?? text.indexOf(s.evidence);
    return i < from && i >= 0 ? s : { ...s, confidence: Math.min(s.confidence, 0.5), evidence: s.evidence.includes(CHOSEN) ? s.evidence : `${s.evidence} (${CHOSEN})`, held: s.held || CHOSEN, limit: s.limit || 'choice' };
  });
}

/** "An enemy that attacks one of your allies takes an extra 1d6": nothing the hero hits with. */
const NOT_BY_YOU = rx("\\b(?:enem(?:y|ies)|foes?|attackers?|(?:hostile )?creatures?|all(?:y|ies)|companions?) (?:[^.,;]*? )?(?:that|who|which|when(?:ever)? (?:it|they)) (?:[a-z]+ )?(?:attacks?|hits?|targets?|damages?|harms?|moves?|starts?|ends?|enters?)\\b[^.]*\\b(?:takes?|suffers?)\\b");

/**
 * Suggest effects for one feature. `spells` are those the app and the library have.
 * @returns {Suggestion[]}
 */
export function suggestForFeature(told, brew = {}, given = {}) {
  return onlyOffered(partsRead(told, brew, given), told);
}
function partsRead(told, brew, { spells = null } = {}) {
  // As long as it was, so the places read in it are those of the page.
  const feature = STAT_BLOCK.test(told.text || '') ? { ...told, text: withoutCreatures(told.text) } : told;
  const whole = stanceOf(feature, brew, spells, readFeature(feature, brew, spells));
  const got = partsOf(feature);
  const lead = got && leadOf(got, feature, String(brew.class || '').toLowerCase());
  if (!lead) return whole;
  const out = [];
  let among = false;
  for (const p of got.parts) {
    const listed = among;
    among ||= SOME_OF.test(plainly(p.text));
    const costs = (feature.costs || []).filter((c) => c.raw && plainly(p.text).toLowerCase().includes(plainly(c.raw).toLowerCase()));
    for (const s of readFeature({ ...feature, name: p.name, text: p.text, rawText: p.text, costs }, brew, spells)) {
      const e = s.effect;
      if (!PRESSED.has(e.type) && !(e.type === 'resource' && e.name === p.name)) continue;
      // A price told for all of them, and uses of its own as well: which one counts, no words say.
      if (lead.cost && e.type === 'resource') return whole;
      if (lead.cost && !e.cost) e.cost = { ...lead.cost };
      out.push({ ...s, ...(listed ? { confidence: Math.min(s.confidence, 0.5), held: s.held || CHOSEN, limit: s.limit || 'choice', evidence: `${s.evidence} (${CHOSEN})` } : {}), ...(s.spans ? { spans: s.spans.map(([a, b]) => [a + p.from, b + p.from]) } : {}) });
    }
  }
  if (!out.some((s) => PRESSED.has(s.effect.type))) return whole;
  // What the hero simply has is read with all the words around it, as before. Only the buttons are the parts' own.
  return [...whole.filter((s) => !PRESSED.has(s.effect.type) && !(s.effect.type === 'resource' && s.effect.name === feature.name)), ...out, ...(lead.pool ? [lead.pool] : [])];
}

/* ---- a stance of one minute ---- */
const MINUTE = '(?:1|one) minute';
const TIRED = "(?:(?:you(?:'re| are|r)? )?(?:become |are |have the |fall |is |drop to |are reduced to |reduced to )?(?:incapacitated(?: condition)?|unconscious|killed|die|dead|0 hit points|(?:dismiss|end) (?:it|this \\w+|the \\w+)(?: early)?(?: \\(?(?:no action (?:is )?required|as a bonus action)\\)?)?))";
const TIREDS = `${TIRED}(?:(?:,? or |, )${TIRED})*`;
// How such a thing ends for everybody: nothing a fight here would show.
const ENDS_SO = rx(`^(?:(?:it|this(?: [\\w'-]+)?|the [\\w'-]+) (?:also )?ends (?:early )?(?:if|when) ${TIREDS}|you can (?:dismiss|end) (?:it|this(?: [\\w'-]+)?|the [\\w'-]+)(?: early)?(?: at any time)?(?: \\(no action (?:is )?required\\)| as a bonus action)?) ?[.]$`);
const ENTERS = rx(`^(?:as an? (bonus action|magic action|action),? you (?:can |may )?|you (?:can |may )?(?:use|take) (?:a|an|your) (bonus action|magic action|action) to )`);
const UNTIL_SO = `(?:,? or until ${TIREDS}| \\(or until ${TIREDS}\\))?`;
const FOR_IT = rx(`(?:,? (?:for|lasting(?: for)?|which lasts(?: for)?) ${MINUTE}${UNTIL_SO})`);
const LASTS_IT = rx(`^(?:it|this(?: [\\w'-]+){0,2}|the [\\w'-]+(?: [\\w'-]+)?) lasts?(?: for)? ${MINUTE}${UNTIL_SO} ?[.]$`);
const FOLLOWS = rx(',? (?:(?:and|during which|while) )?(?:you )?(?:gain|gaining|have) (?:all (?:of )?)?the following (?:benefits|effects|traits) ?:?$');
// Words of the deed that are more than a look: somebody or something else, a choice, a number.
const NO_LOOK = /[\d:;]|\b(?:cast|cho(?:ose|osing|ice)|select|pick|or|creatures?|all(?:y|ies)|enem\w+|foes?|targets?|weapons?|objects?|items?|each|every|one|two|summon|conjure|spirit|companion|mount|beast|spells?|attack|move|teleport|dash|hide|heal|regain|concentrat\w*|another|if|when|until|unless)\b/i;
const THE_STATE = '(?:form|stance|state|shape|aspect|guise|transformation|mode)';
// What is asked for it, and what a sheet would then leave out: such a thing is offered as it was.
const ASKS_BACK = /\b(?:concentrat\w*|exhaust\w*|vulnerab\w*|can't|cannot|can not|lose|halved|instead|only|unless|must|you take|when it ends|after it ends|once it ends|when (?:this|the) [\w'-]+ ends)\b/i;
const DRAWBACK = rx(`\\b(?:your speed|your attacks?|(?:you(?:'re| are)|you (?:become|fall|have the)) (?:${CONDITIONS.join('|')})|you (?:have|make) [^.]*disadvantage|deals? no|no (?:longer|damage|actions?|reactions?)|not|never|none|nothing|\\w+n't|half|halved|fatigue|tired|drained|afterwards?)\\b|^[ ,]*(?:the|it|this|they|your)\\b[^.]*\\b(?:when|whenever|if|once|until|after)\\b`);
const IN_STANCE = new Set([...STANCE_FELT, 'condition_immunity', 'speed_grant', 'speed_bonus', 'advantage_rule']);

/**
 * "As a Bonus Action, you wreathe yourself in ash for 1 minute. While wreathed, ...":
 * a switch on the sheet, and what is read whole in it counts only while it is on.
 * `plain` is what readFeature() found, and is given back as it is wherever a word of
 * the way in, the price or the end is not known. What is not read stays offered.
 */
function stanceOf(feature, brew, spells, plain) {
  const text = plainly(feature.text);
  if (!/\bminute\b/i.test(text) || !/\baction\b/i.test(text)) return plain;
  const sentences = sentencesOf(text);
  const n = sentences.findIndex((s) => ENTERS.test(withoutOpeners(s.text).trim()));
  if (n < 0 || sentences.some((s, i) => i !== n && SPOKEN_ACTION.test(s.text) && !ENDS_SO.test(s.text))) return plain;
  const s = sentences[n];
  const bare = withoutOpeners(s.text);
  const lead = bare.search(/\S/);
  const enters = ENTERS.exec(bare.slice(lead));
  const lasts = FOR_IT.exec(s.text);
  const later = lasts ? null : sentences.slice(n + 1, n + 3).find((x) => LASTS_IT.test(x.text));
  if (!enters || !(lasts || later)) return plain;

  /* the price: its own uses, or one named in the way in */
  const uses = usesIn(sentences, feature.name);
  const cls = String(brew.class || '').toLowerCase();
  const price = priceIn(s);
  const clear = (t, from, spans) => spans.reduce((x, [a, b]) => (b <= from || a >= from + x.length ? x : x.slice(0, Math.max(0, a - from)) + ' '.repeat(Math.min(b - from, x.length) - Math.max(0, a - from)) + x.slice(b - from)), t);
  const known = [...(uses?.spans || []), ...(price ? [[price.from, price.to]] : [])];
  if ((uses && price) || (price && cls && !price.pool.classes.includes(cls)) || PAYS.test(clear(text, 0, known)) || (uses && CLASS_POOLS.some((p) => p.name === feature.name))) return plain;
  const cost = uses ? { resource: feature.name, amount: 1 } : price ? { resource: price.pool.name, amount: price.amount } : null;

  /* what is done, and where the gifts of it stand */
  let from = lead + enters[0].length;
  if (price) { const to = /^ *(?:to|and) /.exec(s.text.slice(price.to - s.from)); if (price.from - s.from > from + 1 || !to) return plain; from = price.to - s.from + to[0].length; }
  let deed = s.text.slice(from, lasts ? lasts.index : s.text.length).replace(/[.\s]+$/, '');
  let tail = lasts ? s.text.slice(lasts.index + lasts[0].length) : '';
  const lists = FOLLOWS.test(tail) || FOLLOWS.test(deed) || /^\s*(?:gain|have) the following (?:benefits|effects|traits)$/i.test(deed);
  deed = deed.replace(FOLLOWS, '');
  tail = tail.replace(FOLLOWS, '');
  if (/[\w]/.test(tail)) return plain;
  const stems = [...`${deed} ${feature.name || ''}`.toLowerCase().matchAll(/[a-z]{4,}/g)].map((m) => m[0]);
  const linked = (w) => { const stem = w.toLowerCase().replace(/(?:ed|ing|en|e|d)$/, ''); return stem.length > 3 && stems.some((x) => x.startsWith(stem)); };
  const WHILE = rx(`(?:while (?:you(?:'re| are) )?(?:in )?(?:this|that|the|your) ${THE_STATE}|(?:while|as long as) (?:it|(?:this|the) (?:${THE_STATE}|feature|effect|power|ability)) (?:lasts|is active|persists)|for the duration|for that (?:time|minute|duration)|during (?:this|that) (?:time|minute)|until (?:it|(?:this|the) (?:${THE_STATE}|feature|effect)) ends|in this ${THE_STATE}|(?:while|as long as) (?:you(?:'re| are) )?([a-z]+ed|[a-z]+en|[a-z]+ing)(?: (?:this way|in this way|so))?|while (?:the|this|your) ([\\w'-]+) (?:lasts|is active|persists))(?=[ ,.;:])`);
  const gaps = [];           // what is blank when the gifts are read: the way in, the price, the words that say how long
  const held = [];           // the sentences that hold in it
  let inList = lists;
  for (const [i, x] of sentences.entries()) {
    if (i === n) continue;
    if (x === later || ENDS_SO.test(x.text)) { gaps.push([x.from, x.to]); continue; }
    if (i < n) continue;
    const said = WHILE.exec(x.text);
    if (said && [said[1], said[2]].every((w) => !w || linked(w))) {
      gaps.push([x.from + said.index, x.from + said.index + said[0].length]);
      held.push(x);
      const list = FOLLOWS.exec(` ${x.text}`);
      if (list) { gaps.push([x.from, x.to]); inList = true; }
    } else if (inList && BULLET.test(x.text)) { gaps.push([x.from, x.from + BULLET.exec(x.text)[0].length]); held.push(x); } else inList = false;
  }
  // "You gain a +1 bonus to AC for 1 minute" says it in one breath. Else the deed is only how it looks.
  const gives = /^(?:gain|have)\b/i.test(deed.trim()) ? s : NO_LOOK.test(deed) ? false : null;
  if (gives === false || (gives === null && !held.length)) return plain;
  const rest = clear(text, 0, [...known, ...gaps, ...(gives ? [] : [[s.from, s.to]])]);
  if (ASKS_BACK.test(rest) || sentences.some((x) => ONE_ONLY.test(x.text))) return plain;
  if (gives) { gaps.push([s.from, s.from + from]); if (lasts) gaps.push([s.from + lasts.index, s.from + lasts.index + lasts[0].length]); held.push(s); } else gaps.push([s.from, s.to]);

  /* the gifts, read as if the hero simply had them */
  const letters = [...clear(text, 0, [...gaps, ...(uses?.spans || [])])];
  for (const x of held) if (!/[.!?]/.test(text[x.to - 1] || '') && /\s/.test(letters[x.to] || ' ')) letters[x.to] = '.';
  // "you" went with the way in, and the gift is still the hero's.
  if (gives) for (const [k, c] of [...'you '].entries()) letters[s.from + from - 4 + k] = c;
  const inside = readFeature({ ...feature, text: letters.join('').slice(0, text.length + 1), rawText: '', costs: [] }, brew, spells)
    .filter((g) => IN_STANCE.has(g.effect.type) && !g.held && isOn(g) && !g.effect.cost && !g.effect.requiresToggle && g.spans?.every(([a, b]) => held.some((x) => a >= x.from && b <= x.to + 1)));
  if (!inside.some((g) => STANCE_FELT.has(g.effect.type))) return plain;
  // "Your attacks deal no damage", "The stone crumbles when you move": what nobody read may be what it costs.
  const seen = [...known, ...gaps, ...(uses?.spans || []), ...inside.flatMap((g) => g.spans)];
  if (sentences.some((x) => x !== s && DRAWBACK.test(withoutOpeners(clear(text, 0, seen).slice(x.from, x.to))))) return plain;
  // A button that does more, or help for friends: two things, and one price.
  const button = plain.find((g) => g.effect.type === 'action_option');
  if (plain.some((g) => /^(?:friend_help|reaction_option|toggle|roll_table)$/.test(g.effect.type)) || !button || ['save', 'conditions', 'expectedDamage', 'forcedMove', 'helps'].some((k) => button.effect[k])) return plain;

  const key = `${slug(feature.id || feature.name)}-stance`;
  const twin = (g) => inside.some((x) => x.effect.type === g.effect.type && (!g.spans || g.spans.some(([a, b]) => x.spans.some(([c, d]) => a < d && b > c))));
  return [
    { effect: { type: 'toggle', key, name: feature.name, options: [{ key: 'off', label: 'Off' }, { key: 'on', label: 'On' }], default: 'off', endsOnRest: true,
      action: (enters[1] || enters[2]).toLowerCase().replace(/ action$/, ''), ...(cost ? { cost } : {}) },
    confidence: 0.75, evidence: s.text, spans: [gives ? [s.from, s.from + from] : [s.from, s.to], ...gaps.filter(([a]) => a < s.from || a >= s.to), ...(gives && lasts ? [[s.from + lasts.index, s.from + lasts.index + lasts[0].length]] : [])] },
    ...inside.map((g) => ({ ...g, effect: { ...g.effect, requiresToggle: `${key}:on` } })),
    ...plain.filter((g) => g !== button && !twin(g))];
}

/* ---- extra damage ---- */
/** Extra dice on any hit with a weapon, said whole and with nothing else about it. */
const EXTRA = `an (?:extra|additional) (\\d+d\\d+)(?: (${DMG_RE}))? damage(?: to (?:it|the target|the creature|that creature))?(?: (?:in addition to|on top of|beyond) the (?:weapon|attack)'s (?:normal |usual )?damage)?(?: on a hit)?(?= ?[.,;]|$)`;
const FOE = '(?:a creature|a target|an enemy|a foe)';
const WEAPON = '(?:weapon attack|attack with a weapon|attack roll(?: using a weapon)?|attack using a weapon|weapon|attack|melee or ranged weapon attack|(unarmed strike))(?: or (?:an? )?unarmed strike)?';
const strictHit = (words) => rx(`(?:(once (?:per turn|on each of your turns|a turn|during each of your turns),? )(?:when|if) |(?:when|whenever) )you hit (?:${FOE}|with) ?(?:with )?an? ${WEAPON},? (?:you (?:can )?(?:deal|cause)|(?:the|that) (?:attack|target|creature) (?:deals|takes)|you can cause the (?:attack|weapon|hit) to (?:deal|do)) (?:it )?${EXTRA}`).exec(words)
    || rx(`(the first time (?:on )?(?:each|every) (?:of your )?turns? )(?:that )?you hit (?:${FOE} )?with an? ${WEAPON},? (?:you (?:can )?deal|(?:the|that) (?:attack|target|creature) (?:deals|takes)) (?:it )?${EXTRA}`).exec(words)
    || rx(`(the first time )you hit ${FOE}(?: with an? ${WEAPON})? (?:on|during) (?:each|every) (?:of your )?turns?,? (?:you (?:can )?deal|(?:the|that) (?:attack|target|creature) (?:deals|takes)) (?:it )?${EXTRA}`).exec(words)
    || rx(`()()your (?:weapon attacks|attacks with weapons|hits with weapons)(?: now| also)? deal ${EXTRA}`).exec(words);

/** "You can expend one use of this feature to": what its own uses are for. */
const useOf = (name) => rx(`you (?:can|may) (?:(?:expend|spend|use) (?:(?:one|a) (?:expended )?use|one)(?: of (?:${THING}|your uses|${String(name || 'x').replace(/[^\\w' -]/g, '.')}))?|use (?:${THING}|${String(name || 'x').replace(/[^\\w' -]/g, '.')})) to (?:also )?(?:have (?:the|that) (?:attack|hit|weapon) )?(?=deal|cause)`);
/** "You can deal an extra 1d6 damage when you hit ..." the other way round, as strictHit() reads it. */
const hitFirst = (t) => t.replace(rx("^(you can deal an? [^.,;]*? damage(?: to (?:it|the target|that creature))?) ((?:when|whenever|once per turn,? when) you hit [^.,;]*)(?=[.]?$)"), (_, deal, hit) => `${hit}, ${deal}`);

const SLOT_PRICE = rx("you (?:can|may) (?:expend|spend|use) (?:one|a|an available) (?:(?:level (\\d)|(\\d)(?:st|nd|rd|th)[- ]level)(?:\\+| or higher)? )?spell slot(?: of (?:level (\\d)|(\\d)(?:st|nd|rd|th)[- ]level|(?:your|any) (level))(?:\\+| or higher)?)?(?= to )");
/**
 * The price a hero pays when a blow has hit, in the sentence that gives the dice: { at, text, cost },
 * with the sentence as it would stand without the price. `marked` is a price the page marked, in a pool
 * of its own. Null where any other price is told.
 */
function dearHit(text, sentences, { own, uses, prices, marked, there }) {
  const found = sentences.map((s) => {
    const slot = SLOT_PRICE.exec(s.text);
    const price = prices.find((p) => p.from >= s.from && p.to <= s.to);
    const raw = marked?.raw && !marked.variable && marked.amount && there.has(bareName(marked.resource)) ? s.text.toLowerCase().indexOf(plainly(marked.raw).toLowerCase()) : -1;
    const lead = raw > 0 && /\byou (?:can|may) $/i.exec(s.text.slice(0, raw));
    return slot ? { s, from: slot.index, to: slot.index + slot[0].length, cost: { slot: Number(slot[1] || slot[2] || slot[3] || slot[4]) || 1 } }
      : price && /^you (?:can|may) /i.test(text.slice(price.from, price.to)) ? { s, from: price.from - s.from, to: price.to - s.from, cost: { resource: price.pool.name, amount: price.amount } }
        : lead ? { s, from: lead.index, to: raw + plainly(marked.raw).length, cost: { resource: marked.resource, amount: marked.amount } } : null;
  }).filter(Boolean);
  if (own) {
    // Its own uses: the dice are what is used, and only where the hero may leave it.
    const oneUse = useOf(own.name);
    const mine = sentences.map((s) => ({ s, text: s.text.replace(oneUse, 'you can '), cost: { resource: own.name, amount: 1 } }))
      .filter((m) => /\byou can (?:deal|cause|have the)\b/i.test(m.text) && /\b(?:extra|additional)\b/i.test(m.text));
    const left = blanked(text, uses.spans).replace(oneUse, ' ');
    return found.length || mine.length !== 1 || PAYS.test(left) ? null : { ...mine[0], text: hitFirst(mine[0].text) };
  }
  const [one] = found;
  if (found.length !== 1 || PAYS.test(text.slice(0, one.s.from + one.from) + text.slice(one.s.from + one.to))) return null;
  const glue = /^ to (?:also )?(?:have (?:the|that) (?:attack|hit|weapon) )?/i.exec(one.s.text.slice(one.to));
  if (!glue) return null;
  const head = `${one.s.text.slice(0, one.from)}you can `;
  return { ...one, text: hitFirst(head + one.s.text.slice(one.to + glue[0].length)) };
}

/* ---- a save on a hit, and what the hero gives themselves ---- */
const ON_HIT = `(?:(once (?:per turn|a turn|each turn|every turn|on each of your turns|during each of your turns),? )(?:when|whenever|if) |(?:when|whenever|each time) )you hit (?:${FOE}|with) ?(?:with )?(?:an? ((?:melee|ranged) )?${WEAPON})?`;
const THE_FOE = '(?:it|(?:the|that) (?:target|creature|enemy|foe))';
const NAMED_STATE = `(?:${CONDITION_RE})`;
const LAID = `(?:is |be |becomes? |falls? |be knocked |is knocked |has |have |gains? |suffers? )(?:the )?(${NAMED_STATE}(?:(?:, and |, | and )(?:the )?${NAMED_STATE})*)(?: conditions?)?`;
const TILL = "(?: until the (?:start|end) of (?:your|its|their|(?:the|that) (?:target|creature)'s) next turn)";
const DC_SUM = `8 ?(?:\\+|plus) ?your (?:(${ABIL_RE}) modifier ?(?:\\+|plus|and) ?your proficiency bonus|proficiency bonus ?(?:\\+|plus|and) ?your (${ABIL_RE}) modifier)`;
const SAVE_OF = `(${ABIL_RE}) (?:saving throw|save)(?: against (your (?:[a-z'-]+ ){0,3}save DC)| \\(?(?:against (?:a )?)?(?:save )?DC (?:equal to |equals |of |= ?)?${DC_SUM}\\)?)?`;
const DC_LINE = `^(?:the )?(?:save )?DC (?:(?:for|of) (?:this|the) (?:save|saving throw) )?(?:equals|is(?: equal to)?) ${DC_SUM}[.]?$`;
const DOWN = `you (?:reduce (?:an? |the )?(?:hostile |enemy )?(?:creature|enemy|target|foe|monster) to 0 hit points|kill an? (?:hostile )?(?:creature|enemy|foe|monster))( with [^.,;]+)?`;
const MAY = '(?:can |may |also |immediately |instantly |then |magically |choose to )*';
const GAINED = `(?:(?:gain|receive|give yourself) (?:(?:a number of )?temporary hit points equal to ${AMOUNT}|${AMOUNT} temporary hit points)|((?:regain|recover|restore|heal)) (?:(?:a number of )?hit points equal to ${AMOUNT}|${AMOUNT} hit points))`;
const GAINED_TAIL = `(,? \\(?(?:with )?(?:a )?minimum (?:of )?\\+?(?:1|one)(?: (?:temporary )?hit points?)?\\)?)?(,? \\(?rounded (?:up|down)\\)?)?(?:,? (?:(?:which|that) )?(?:lasts? )?(?:for )?(?:up to )?(?:1|one|10|ten) (?:minutes?|hours?))?`;
/** Said beside such a rule, it is about whom it works on. */
const ABOUT_FOES = /\b(?:immun\w*|unaffected|affect\w*|effects?|sizes?|larger?|smaller?|targets?|creatures?|foes?|enem(?:y|ies)|undead|constructs?)\b/i;
/** Classes with a save DC of their own: where the words name none it is that one. */
const HAS_DC = new Set(CLASS_NAMES.split('|').filter((c) => !/barbarian|fighter|rogue/.test(c)));
/**
 * "When you hit a creature with a weapon attack, it must succeed on a Wisdom saving throw or be frightened until the
 * end of your next turn", and "When you reduce a creature to 0 Hit Points, you gain temporary Hit Points equal to
 * your level", with the price or the uses that go with them: { effect, from, to, spans, doubt } or null. The words are
 * read whole. Where more is said, `doubt` says why it is only offered.
 */
function ownGift(text, sentences, { own, uses, prices, name, cls, told, level }) {
  for (const [i, s] of sentences.entries()) {
    const next = sentences[i + 1];
    let said = withoutOpeners(s.text).replace(/^[\s,]+/, '').replace(/^on your turns?, (?=you )/i, '');
    let cost = own ? { resource: own.name, amount: 1 } : null;
    let paidFor = [];
    const price = prices.find((p) => p.from >= s.from && p.to <= s.to);
    if (price && !own) {
      const [a, b] = [price.from - s.from, price.to - s.from];
      const glue = /^ (?:to|and) /i.exec(s.text.slice(b));
      if (glue && /^you (?:can|may) /i.test(s.text.slice(a, b))) {
        said = `${withoutOpeners(s.text.slice(0, a))}you can ${s.text.slice(b + glue[0].length)}`.replace(/^[\s,]+/, '');
        cost = { resource: price.pool.name, amount: price.amount };
        paidFor = [[price.from, price.to]];
      }
    }
    const pair = next ? `${said} ${next.text}` : said;
    let got = null;
    let used = [s];
    let doubt = null;

    const one = rx(`^${ON_HIT},? (?:you can force )?${THE_FOE} (?:must|to) (?:succeed on|make) an? ${SAVE_OF} or ${LAID}(${TILL})?[.]?$`).exec(said);
    const two = one ? null : rx(`^${ON_HIT},? (?:(?:you can (?:force|make|cause) ${THE_FOE} (?:to )?|${THE_FOE} must )(?:make|attempt)|you can force) an? ${SAVE_OF}[.] (?:on a (?:failed save|failed saving throw|failure)|if it fails(?: the save)?),? ${THE_FOE} ${LAID}(${TILL})?[.]?$`).exec(pair);
    const m = one || two;
    if (m) {
      const [, once, reach, fist, ability, dc, a, b, states, till] = m;
      if (two) used = [s, next];
      const conditions = [...states.matchAll(new RegExp(NAMED_STATE, 'gi'))].map((x) => x[0].toLowerCase());
      const line = sentences.map((x) => rx(DC_LINE).exec(x.text) && [x, rx(DC_LINE).exec(x.text)]).find(Boolean);
      if (line) used = [...used, line[0]];
      const sum = ab(a || b || line?.[1][1] || line?.[1][2]);
      got = { type: 'hit_effect', save: { ability: ab(ability), dc: sum || 'spell' }, conditions, once: Boolean(once) };
      doubt = reach || fist ? 'only with some attacks' : !till && conditions.some((c) => c !== 'prone') ? 'it does not say that it ends with a turn'
        : !sum && !HAS_DC.has(cls) && !/spell save/i.test(dc || '') ? 'the words name no DC, and this class is not known to have one' : null;
    } else if (rx(`^${ON_HIT}`).test(said) && told.saves.length === 1 && told.conditions.length) {
      got = { type: 'hit_effect', save: { ability: told.saves[0], dc: 'spell' }, conditions: [...told.conditions], once: /^once\b/i.test(said) };
      doubt = 'more is said than this rule holds';
    } else {
      const WAYS = [['hit', `${ON_HIT},? you ${MAY}`], ['kill', `(?:(once (?:per turn|a turn|each turn|on each of your turns),? )(?:when|whenever|if) |(?:when|whenever|each time|if) )${DOWN},? you ${MAY}`],
        ['turn', `at the start of (?:each of )?your turns?,? you ${MAY}`], ['initiative', `(?:when|whenever) you roll (?:for )?initiative,? you ${MAY}`],
        ['press', `as an? (bonus action|magic action|action),? you ${MAY}`], ['press', '(?:you )?(?:can |may )(?:use|take) (?:an?|your) (bonus action|magic action|action) to ']];
      for (const [when, way] of WAYS) {
        const lead = rx(`^${way}`).exec(said);
        const whole = lead && rx(`^${GAINED}${GAINED_TAIL}${when === 'turn' ? '(?:,? if you have at least 1 hit point)?' : ''}[.]?$`).exec(said.slice(lead[0].length));
        const part = whole || (lead && rx(`^${GAINED}`).exec(said.slice(lead[0].length))) || (when === 'press' ? null : rx(`^${way.replace(/,\? you .*$/, '')}\\b[^.;]*?\\byou ${MAY}${GAINED}`).exec(said));
        if (!part) continue;
        const [p, q, heals, x, y] = (part === whole || lead) ? part.slice(1) : part.slice(-5);
        const amount = amountIn(p || q || x || y);
        got = { type: 'self_help', gives: heals ? 'heal' : 'temp', amount, when: when === 'press' ? (lead[1] || '').toLowerCase().replace(/ action$/, '') : when,
          ...(whole?.[6] ? { min: 1 } : {}), ...((when === 'hit' || when === 'kill') && /^once\b/i.test(said) ? { once: true } : {}) };
        doubt = !whole || /\bslot\b/.test(amount) ? 'more is said than this rule holds' : /up/i.test(whole[7] || '') ? 'it is rounded up'
          : (when === 'hit' && (lead[2] || lead[3])) || (when === 'kill' && lead[2]) ? 'only with some attacks' : null;
        // "The healing increases to 2d10 at 11th level."
        const first = whole && !doubt && /^\d*d?\d+(?= \+|$)/.exec(amount)?.[0];
        const grows = first && next && growsHere(next.text, 'self_help') ? stepsIn(next.text, level) : null;
        if (grows?.every(([, n]) => /d/.test(n) === /d/.test(first))) { got.amount = [[level, amount], ...grows.map(([l, n]) => [l, amount.replace(first, n)])]; used = [s, next]; }
        break;
      }
    }
    if (!got) continue;
    const spans = used.map((x) => [x.from, x.to]);
    // What is left of the feature may tell a story and declare the uses, and no more.
    const blank = [...spans, ...(uses?.spans || [])].reduce((t, [a, b]) => t.slice(0, a) + ' '.repeat(b - a) + t.slice(b), text);
    const unpaid = paidFor.reduce((t, [a, b]) => t.slice(0, a) + ' '.repeat(b - a) + t.slice(b), text);
    if (!doubt && sentences.some((x) => { const w = withoutOpeners(blank.slice(x.from, x.to)); return RULEY.test(w) || ABOUT_FOES.test(w); })) doubt = 'more is said than this rule holds';
    if (!doubt && PAYS.test((uses?.spans || []).reduce((t, [a, b]) => t.slice(0, a) + ' '.repeat(b - a) + t.slice(b), unpaid))) doubt = 'its words name a price nobody could read';
    if (cost && got.type === 'hit_effect') got.once = true;
    return { effect: { ...got, name, ...(cost ? { cost } : {}) }, from: s.from, to: used.at(-1) === s ? s.to : Math.max(...used.map((x) => x.to)), spans, doubt, s };
  }
  return null;
}

function readFeature(feature, brew, spells) {
  const known = namesOf(spells);
  const text = plainly(feature.text);
  const there = poolsThere(brew);
  const out = [];
  const sentences = sentencesOf(text);
  const items = itemsOf(sentences, feature.name, headsOf(feature.text));
  // "When you finish a long rest, choose one. You have ..."
  const chosen = sentences.map((s, i) => (i && /\b(?:choose|pick|select) (?:one|two|any)[.:]?$/i.test(sentences[i - 1].text)) || /^or\b/i.test(s.text) || /^or\b/i.test(sentences[i + 1]?.text || '')
    || sentences.slice(0, i).some((x) => /\b(?:gain|have|get) one (?:\w+ )?(?:benefit|boon|gift|trait)s?\b/i.test(x.text)) ? CHOSEN : null);
  const deeds = sentences.map((s, i) => (i && DEED.test(withoutOpeners(sentences[i - 1].text)) && !/\b(?:choose|pick|enter|follow)\b/i.test(sentences[i - 1].text) ? sentences[i - 1].text : null));
  const whyIn = (list, all = false) => heldBy(text, list).map((held, i) => held || (items[i] >= 0 && !all ? CHOSEN : null) || chosen[i] || deeds[i]);
  const why = whyIn(sentences);
  // What would still hold it back if rage were no limit.
  const calm = String(brew.class || '').toLowerCase() === 'barbarian' && RAGING.test(text)
    ? heldBy(text, sentences.map((s) => ({ ...s, text: s.text.replace(RAGING, ' ') }))) : null;
  const sentenceAt = (i) => sentences.findIndex((s) => i >= s.from && i < s.to);
  const level = Number(feature.level) || 1;
  // What holds only at times is offered and not taken: a sheet that has it on
  // all day is wrong without saying so. 0.7 is where a suggestion is accepted.
  const add = (effect, confidence, evidence, spans = null, gift = false, doubt = null, hold = why) => {
    const i = spans ? spans[0][0] : text.indexOf(evidence);
    const held = effect.requiresToggle ? null : ALWAYS_ON.has(effect.type) || (effect.type === 'advantage_rule' && (gift || !effect.when)) || (effect.type === 'always_prepared_spells' && gift) ? hold[sentenceAt(i)] || doubt : null;
    const said = held && !evidence.includes(held) ? `${evidence} (${held})` : evidence;
    // Ticked by a person it is a reminder: the sheet rolls by an advantage without a limit.
    out.push({ effect: held && effect.type === 'advantage_rule' ? { ...effect, when: `${effect.when ? `${effect.when} ` : ''}(${held})` } : effect, confidence: held ? Math.min(confidence, 0.5) : confidence, evidence: said,
      ...(spans ? { spans } : {}), ...(held ? { held, limit: held === CHOSEN ? 'choice' : held === UNREAD || held === GROWN || held === doubt || deeds.includes(held) ? 'limit' : 'time' } : {}) });
  };
  /** The words around a stretch of its sentence, and what a later sentence says of it. */
  const doubtOf = (from, to, others = [], type = null, bareAlready = null) => {
    const n = sentenceAt(from);
    const s = sentences[n];
    if (!s) return null;
    const bare = blanked(bareAlready ?? s.text, others);
    // How it grows is asked for by itself, below: here it is no limit.
    const tail = bare.slice(to - s.from);
    return around(bare.slice(0, from - s.from), growsHere(tail, type) && stepsIn(tail, level) ? '' : tail) || saidOf(n, type) || (grownIn(n, to, type).grows ? GROWN : null)
      || (sentences.slice(n + 1).some((x, i) => !/^if you already\b/i.test(x.text) && ((!i && /\byou can (?:only )?do (?:so|this|that)\b/i.test(x.text)) || (((!i && ON_IT.test(x.text)) || NAMED[type]?.test(x.text)) && TAKES_BACK.test(x.text)))) ? UNREAD : null);
  };
  const has = (type) => out.some((s) => s.effect.type === type);

  /* ---- what the other sentences say of a gift ----------------------- */
  const about = { level, text, cls: String(brew.class || '').toLowerCase(), id: slug(feature.name), extra: /^((Two|Three) )?Extra Attacks?\b/i.test(feature.name || '') };
  const allGifts = sentences.map((s) => allIn(s, about, known));

  /* ---- which deed is the button, and which words are about it ------ */
  const powers = powersOf(feature.text);
  /** The bullet or the named power a place stands in, or null. What closes the last one and speaks of "this feature" is said of the whole. */
  const partOfAt = (i) => {
    const head = holds(powers.heads, i);
    const whole = head && !head.run && head === powers.heads.at(-1) && /\n\s*\n/.test(text.slice(head.from + 1, i)) && /\b(?:this feature|these (?:features|options|abilities))\b/i.test(sentences[sentenceAt(i)]?.text || '');
    return holds(powers.bullets, i) || (whole ? null : head);
  };
  /** Is this sentence in one of several things the hero chooses from? Not what comes after the last bullet and speaks of the whole, nor what brings in a list. */
  const picked = (n) => chosen[n] === CHOSEN || (items[n] >= 0 && !/:$/.test(sentences[n].text)
    && !(BULLET.test(sentences[items[n]].text) && sentences[n].para !== sentences[items[n]].para && !sentences.slice(n).some((s) => BULLET.test(s.text)) && (sentences.slice(items[n] + 1, n).some((s) => HAS_ALL.test(s.text) && !BULLET.test(s.text)) || /\b(?:this|these) (?:feature|reaction|action|bonus action|ability|options|features|abilities)\b/i.test(sentences[n].text))));
  const found = DEEDS.flatMap((re, rank) => [...text.matchAll(re)].map((m) => ({ m, rank }))).map((d) => {
    const n = sentenceAt(d.m.index);
    const s = sentences[n];
    if (!s) return { ...d, does: false };
    const tail = text.slice(d.m.index + d.m[0].length, s.to);
    const next = sentences[n + 1]?.para === s.para ? sentences[n + 1].text : '';
    // "You can use a bonus action to" has its "you" in it.
    const does = d.rank === 1 || d.rank === COMMANDS ? !endsIt('', ` to${tail}`, next)
      : heroDoes(s.text.slice(0, d.m.index - s.from), tail, { before: text.slice(0, s.from), next, reaction: /^reaction$/i.test(d.m[1]) });
    // What is done when the beast has died comes after what is done in a fight.
    return { ...d, does, choice: picked(n), rank: (d.rank === COMMANDS ? 1 : 0) + (/^\W*(?:if|when) (?:your|the) [^,;]*\b(?:dies|is (?:dead|killed|destroyed|reduced to 0))/i.test(s.text) ? 10 : 0) };
  }).filter((d) => d.does).sort((a, b) => a.choice - b.choice || (a.does === MAYBE) - (b.does === MAYBE) || a.rank - b.rank || a.m.index - b.m.index);
  const actionM = found[0]?.m || null;
  const optional = Boolean(found[0]?.choice);
  const unsure = found[0]?.does === MAYBE ? MAYBE : null;
  const actionPart = actionM && partOfAt(actionM.index);
  /** Is this place in the words of the button? */
  const itsOwn = (i) => {
    if (!actionM) return true;
    if (actionPart) return i >= actionPart.from && i < actionPart.to;
    const p = partOfAt(i);
    return !p?.run && !picked(sentenceAt(i));
  };
  const near = sentences.filter((s) => itsOwn(s.from));
  /** Which sentences tell what the button does. One rule for its save, conditions, range, area, damage and feet. */
  const press = actionM ? deedSentences(sentences, sentenceAt(actionM.index), { deeds: new Set(found.map((d) => sentenceAt(d.m.index))), name: feature.name, level,
    heads: powers.heads.filter((h) => !PART_NAMES.test(plainly(feature.text.slice(h.from, h.to)).trim().split(/[.:\n]|\s{2}/)[0])) }) : null;
  const ofDeed = press?.of;
  const mineUses = actionPart ? usesIn(near, feature.name) : null;
  const uses = mineUses || usesIn(sentences, feature.name);
  // Told in one bullet or under one name, it is the limit of that alone.
  const usesPart = uses && !mineUses ? partOfAt(uses.spans[0][0]) : null;
  let usesDoubt = !uses ? null : picked(sentenceAt(uses.spans[0][0])) ? CHOSEN
    : usesPart && actionM && usesPart !== actionPart && powers.heads.length + powers.bullets.length > 1 ? 'it is told of one part of the feature' : null;
  /** What stands in a sentence beside its gifts and what tells how often. */
  const usesOf = (s) => (uses?.spans || []).filter(([a, b]) => a < s.to && b > s.from).map(([a, b]) => [Math.max(a, s.from) - s.from, Math.min(b, s.to) - s.from]);
  // A long page asks the same of the same sentence for each of its gifts.
  const answers = new Map();
  const once = (key, ask) => { if (!answers.has(key)) answers.set(key, ask()); return answers.get(key); };
  const limited = (words, how) => once(`${how.near}/${how.free}/${how.type}/${words}`, () => limits(words, how));
  const grows = (words, type) => once(`${type}/${words}`, () => growsHere(words, type));
  const others = sentences.map((s, i) => {
    const count = usesOf(s);
    const words = count.length ? blanked(s.text, count) : s.text;
    const other = allGifts[i].length ? blanked(words, allGifts[i].map((g) => [g.from, g.to])) : words;       // what stands beside its gifts
    return { words, gift: allGifts[i].length > 0, told: count.length > 0 && nothingElse(words), rule: isOther(other) && (RULEY.test(other) || rx('\\byou (?:can|may|learn|know|regain)\\b').test(other)), scene: setsScene(words),
      // "The amulet hums softly." is as short as a heading, and none.
      head: HEADING.test(s.text) && !ASKED.test(s.text) && (/(?:^|\n)[\s\u2022\u25cf-]*$/.test(text.slice(0, s.from)) || /^(?:\W*(?:[A-Z][\w'-]*|of|the|and|in|to|a))+\W*$/.test(s.text)) };
  });
  const early = others.findIndex((o) => o.gift || o.rule);
  // "Roll a d4 at dawn. 1. ... 2. ...": one of them is what the die says.
  const rolled = sentences.findIndex((s, i) => rx('(?:^|, |\\byou (?:must |can )?)rolls? (?:a |1)?d\\d+\\b(?! ?(?:and (?:add|subtract)|\\+))').test(s.text) && sentences.slice(i + 1).some((x) => /^(?:\d{1,2}[.):]|on an? \d|\|)/i.test(x.text)));
  // Uses, and no deed they could be for: then it is the gift that is used so often.
  const deed = (s, i) => { const t = blanked(s.text, [...allGifts[i].map((g) => [g.from, g.to]), ...usesOf(s)]); return SPOKEN_ACTION.test(t) || rx('\\b(?:cast|reactions?)\\b').test(t) || SAVED_FOR.test(t) || (others[i].rule && FIRST_IF.test(t)) || USED_FOR.test(t) || /\b(?:extra|additional) \d*d\d+/i.test(t) || PAYS.test(t); };
  // Whether the count was read or not: "you regain the use when you finish a rest" says there is one.
  const counted = sentences.find((s) => (uses ? usesOf(s).length : USE_TALK.test(s.text)));
  const idle = counted && !sentences.some((s, i) => deed(uses ? s : { ...s, text: s.text.replace(USE_TALK, (m) => ' '.repeat(m.length)) }, i)) ? counted : null;
  /** The sentence that takes a gift of sentence `n` back at times, cut short, or null. */
  const saidOf = (n, type, but = null, skip = []) => {
    // How a spell counts and is prepared is told of the spell, and what else there is of the whole feature.
    if (type === 'always_prepared_spells') {
      const i = others.findIndex((o, k) => k !== n && !o.told && !o.gift && !/\b(?:spells?|cantrips?|count\w*|cast|prepared?)\b/i.test(o.words) && limited(o.words, { near: false, free: false }));
      return i >= 0 ? sentences[i].text.slice(0, 120) : null;
    }
    const short = (s) => (s.text.length > 120 ? `${s.text.slice(0, 117)}...` : s.text);
    if (rolled >= 0 && rolled < n) return CHOSEN;
    if (idle) return short(idle);
    if (n && PAID_FIRST.test(others[n - 1].words) && !SPOKEN_ACTION.test(others[n - 1].words)) return short(sentences[n - 1]);
    // The moment the sentences before it set, up to a new paragraph or a rule of another kind.
    for (let i = n - 1; i >= 0 && sentences[i].para === sentences[n].para && !others[i].rule && !skip.includes(sentences[i]); i -= 1) if (others[i].scene && !others[i].told && !others[i].gift) return short(sentences[i]);
    for (let i = 0; i < n; i += 1) {
      if (others[i].told || others[i].gift && i !== early) continue;
      if (limited(others[i].words, { near: false, free: early < 0 || i < early }) || (i === n - 1 && rx('\\b(?:following|next) (?:effects?|benefits?) then\\b').test(others[i].words))) return short(sentences[i]);
    }
    let near = true;
    let free = true;
    for (let i = n + 1; i < sentences.length; i += 1) {
      const o = others[i];
      if (o.told || skip.includes(sentences[i]) || grows(o.words, type)) continue;
      if (limited(but ? o.words.replace(but, ' ') : o.words, { near, free: free && !o.gift, type })) return short(sentences[i]);
      if (o.gift) near = false;
      if (o.rule || o.head) { near = false; free = false; }
    }
    return null;
  };
  /** Is what grows in sentence `i` the gift of sentence `n`? "This" is the nearest one. `open` where another gift would fit as well. */
  const whose = (words, near, n, i, type) => {
    if (rx('\\b(?:both|these|those|each)\\b').test(words)) return { its: true, open: false };
    const fits = (kind) => Boolean(WHAT_GROWS[kind]) && rx(`\\b(?:${WHAT_GROWS[kind]})\\b`).test(words);
    const this_ = rx('^[ ,]*(?:[^,]*, )?(?:it|this|that)\\b|\\b(?:this|that) ').test(words);
    const named = WHAT_GROWS[type] && rx(`\\b(?:the|your) (?:${WHAT_GROWS[type]})\\b`).test(words);
    const rivals = allGifts.slice(this_ && !named ? n : 0, i).flat().filter((g) => grows(words, g.effects[0].type) && ((this_ && !named) || fits(g.effects[0].type)));
    return { its: near || ((!this_ || named) && fits(type)), open: new Set(rivals.map((g) => g.effects[0].type)).size > 1 };
  };
  /** How a gift of sentence `n` that ends at `to` grows: { grows, steps, spans }. `steps` is null where it does in words nobody has checked. */
  const grownIn = (n, to, type, after = level) => {
    const got = { grows: false, steps: [], spans: [] };
    const see = (words, from, end) => {
      const steps = stepsIn(words, got.steps?.at(-1)?.[0] ?? after);
      got.grows = true;
      got.steps = steps && got.steps ? [...got.steps, ...steps] : null;
      got.spans.push([from, end]);
    };
    const s = sentences[n];
    const tail = s ? s.text.slice(Math.max(0, to - s.from)) : '';
    if (grows(tail, type)) see(tail, to, s.to);
    let near = true;
    for (let i = n + 1; i < sentences.length; i += 1) {
      const o = others[i];
      const words = o.words;
const { its, open } = grows(words, type) ? whose(words, near, n, i, type) : {};
      if (its && (!o.gift || /\binstead\b/i.test(words))) { see(words, sentences[i].from, sentences[i].to); if (open) got.steps = null; }
      else if (o.gift || o.rule || o.head) near = false;
    }
    return got;
  };

  /* ---- what the hero has, read whole ------------------------------- */
  /** Why the sentences are held, without these stretches: "whenever you take the Attack action" is the rule itself and no limit of it. */
  const holdsBut = (...cuts) => whyIn(sentences.map((x) => cuts.filter((c) => c.s === x).reduce((y, c) => ({ ...y, text: y.text.slice(0, c.from) + ' '.repeat(c.to - c.from) + y.text.slice(c.to) }), x)));
  for (const [i, s] of sentences.entries()) {
    const n = sentences[i + 1];
    const [, many] = PICKS_OWN.exec(withoutOpeners(s.text)) || [];
    if (!many || !n || !DOUBLED.test(n.text)) continue;
    add(expertise(about, numberOf(many)), 0.9, s.text, [[s.from, s.to], [n.from, n.to]], true, doubtOf(n.from, n.to), holdsBut({ s, from: 0, to: s.text.length }, { s: n, from: 0, to: n.text.length }));
  }
  for (const [n, s] of sentences.entries()) {
    const gifts = allGifts[n];
    const bare = gifts.length ? blanked(s.text, gifts.map((o) => [o.from, o.to])) : s.text;
    for (const g of gifts) {
      const span = [[s.from + g.from, s.from + g.to]];
      // "When you reach 11th level" in a feature of level 3: not on before that.
      const later = Number([...s.text.slice(0, g.from).matchAll(/\b(?:(\d{1,2})(?:st|nd|rd|th) level|level (\d{1,2}))\b/gi)].map((m) => m[1] || m[2]).at(-1)) || level;
      // "It counts as a druid spell for you" says nothing beyond the spell.
      if (g.effects[0].type === 'always_prepared_spells') {
        const names = new Set();
        const tail = s.text.slice(g.to).replace(/[\s.]+$/, '');
        if (/\bcount|\bconsidered/i.test(tail) && isSpellTalk(tail.replace(/^,/, ''), names)) span.push([s.from + g.to, s.to]);
        for (const n of sentences.slice(sentences.indexOf(s) + 1)) {
          if (!/^(?:it|this|the|they|these|once you) /i.test(n.text) || !isSpellTalk(n.text, names)) break;
          span.push([n.from, n.to]);
        }
      }
      const rage = calm && RAGING.exec(s.text);
      const spelt = g.effects[0].type === 'always_prepared_spells';
      // What counts how against the spells of the hero is told of the spell, and is no limit.
      const talk = spelt && (span.some(([a]) => a === s.from + g.to) || isSpellTalk(`spell ${s.text.slice(g.to)}`, new Set()));
      let doubt = g.doubt || doubtOf(s.from + g.from, talk ? s.to : s.from + g.to, rage ? [[rage.index, rage.index + rage[0].length]] : [], g.effects[0].type, bare);
      // Its steps by level are part of it, where the kind can hold them.
      if (doubt === GROWN) {
        const { steps, spans } = grownIn(n, s.from + g.to, g.effects[0].type, later);
        const grown = steps && g.effects.map((e) => grownRules(e, steps, later));
        if (grown?.every(Boolean)) {
          doubt = null;
          for (const [i, rules] of grown.entries()) {
            g.effects[i] = rules[0];
            for (const more of rules.slice(1)) add(more, 0.9, text.slice(...spans[0]), spans, true, null, holdsBut({ s, from: g.from, to: g.to }));
          }
          if (g.effects.length === grown.length && grown[0].length === 1) span.push(...spans);
        }
      }
      for (const effect of g.effects) {
        if (later > level && effect.type === 'always_prepared_spells') add({ ...effect, byLevel: { [later]: Object.values(effect.byLevel).flat() } }, 0.9, s.text.slice(g.from, g.to), span, true, doubt);
        else if (effect.type === 'choice') add({ ...effect, ...(later > level ? { key: `${effect.key}-${later}` } : {}), count: [[later, effect.count[0][1]]] }, 0.9, s.text.slice(g.from, g.to), span, true, doubt, holdsBut({ s, from: g.from, to: g.to }));
        else {
          // "While you're raging" is a stance the sheet has, and no more than that may limit it.
          const rages = rage && !doubt && !calm[sentences.indexOf(s)]
            // Right before the gift or right after it: elsewhere it is about something else.
            && /^[\s,]*$/.test(rage.index < g.from ? s.text.slice(rage.index + rage[0].length, g.from) : s.text.slice(g.to, rage.index)) && STANCED.has(effect.type);
          add({ ...effect, ...(later > level ? { minLevel: later } : {}), ...(rages ? { requiresToggle: 'rage:raging' } : {}) }, 0.9, s.text.slice(g.from, g.to),
            rages ? [...span, [s.from + rage.index, s.from + rage.index + rage[0].length]] : span, true, doubt, g.alone ? holdsBut({ s, from: g.from, to: g.to }) : why);
        }
      }
    }
  }

  // "You gain one more skill from the same list at 6th and 11th level."
  for (const [n, s] of sentences.entries()) {
    const m = rx("^[ ,]*you (?:gain|learn|get) (?:an? [^.;,]{2,40}? and )?(?:proficiency (?:in|with) )?(?:an|one) (?:additional|extra|more|other) skill(?: proficiency)?(?: (?:from|on|of) (?:the (?:above|same) list|the list above|that list|this list|these skills))?(?: of your choice)? (?:at|when you reach) ((?:(?:\\d{1,2}(?:st|nd|rd|th)|level \\d{1,2}|\\d{1,2})(?:[ -]levels?)?(?:, and |, | and |))+)(?: in this class)?[.]?$").exec(s.text);
    const first = m && out.find((x) => x.effect.type === 'proficiency' && x.effect.kind === 'skill' && x.effect.choose && !x.held);
    const from = m && /\blist\b|these skills/i.test(m[0]);
    if (!m || (from && !first) || why[n]) continue;
    for (const l of [...m[1].matchAll(/\d+/g)].map((x) => Number(x[0])).filter((l) => l > level && l <= 20)) {
      add({ type: 'proficiency', kind: 'skill', values: from ? [...first.effect.values] : [], choose: 1, minLevel: l }, 0.9, m[0], [[s.from + m.index, s.from + m.index + m[0].length]], true);
    }
  }

  /* ---- AC formula ------------------------------------------------ */
  // "your base AC equals 13 + your Dexterity modifier", and "10 + A + B"
  const PLUS = '(?:\\+|\\bplus\\b)';
  const acM = rx(`(?:your )?(?:base )?(?:AC|Armou?r Class) (?:equals|is|becomes|equal to|is equal to) (\\d+) ?${PLUS} ?your (${ABIL_RE}) modifier(?: ?${PLUS} ?(your (${ABIL_RE}) modifier)?)?`).exec(text)
    || rx(`(?:your )?(?:base )?(?:AC|Armou?r Class) (?:equals|is|becomes|equal to|is equal to) (\\d+) ?${PLUS} ?your (${ABIL_RE})( and )(${ABIL_RE}) modifiers`).exec(text);
  if (acM) {
    const s = sentences[sentenceAt(acM.index)] || { text, from: 0 };
    const bare = rx("(?:while|when|if) you(?:'re| are|)(?: not|n't| aren't) wearing(?: any)? armou?r(?: or wielding a shield)?,? ?").exec(s.text);
    const shield = rx('you can (?:use|wield) a shield(?: and still (?:gain|have) this benefit)?').exec(text);
    // Something is added that is no ability: not a formula the sheet has.
    const open = /(?:\+|\bplus)\s*$/i.test(acM[0]) || /^\s*(?:\+|plus\b)/i.test(text.slice(acM.index + acM[0].length));
    const stretches = [[acM.index - s.from, acM.index - s.from + acM[0].length], ...(bare ? [[bare.index, bare.index + bare[0].length]] : []),
      ...(shield && shield.index >= s.from && shield.index < (s.to ?? 0) ? [[shield.index - s.from, shield.index - s.from + shield[0].length]] : [])];
    add({
      type: 'ac_formula',
      base: parseInt(acM[1], 10),
      ability: ab(acM[2]),
      ...(acM[4] ? { secondAbility: ab(acM[4]) } : {}),
      allowShield: Boolean(shield) || /use a Shield and still/i.test(text),
      requiresNoArmor: /(?:aren't|not|n't)\s+wearing(?:\s+any)?\s+armou?r/i.test(text),
    }, open ? 0.5 : 0.95, acM[0], open || !bare ? null : [[acM.index, acM.index + acM[0].length], [s.from + bare.index, s.from + bare.index + bare[0].length],
      ...(shield ? [[shield.index, shield.index + shield[0].length]] : [])], false, doubtOf(acM.index, acM.index + acM[0].length, stretches));
  }

  /* ---- unarmed strike -------------------------------------------- */
  // Only the die of the fist itself. Dice added to a hit, or dealt by something else, are no die of a fist.
  const fist = rx(`(?:damage die (?:of|for) your unarmed strikes? (?:is|becomes|are|changes to|increases to) an? ?|your unarmed strikes? (?:now )?(?:can )?(?:deals?|do|does|uses?(?: an?)?)(?! (?:an )?(?:extra|additional))(?: (?:${DMG_RE}) damage equal to| damage equal to)? ?)(\\d*d\\d+)((?: ?\\+ ?your (?:${ABIL_RE}) modifier)?(?: (?:${DMG_RE}))?(?: damage| for (?:its |the |their )?damage)?)`).exec(text);
  const fistFor = fist && rx(`(?:use )?(?:your )?(${ABIL_RE})(?: modifier)? for the attack`).exec(text);
  if (fist || /Unarmed Strikes? count as magical/i.test(text)) {
    const types = fist ? [...fist[0].matchAll(new RegExp(DMG_RE, 'gi'))].map((m) => m[0].toLowerCase()) : [];
    const die = fist ? (/^d/.test(fist[1]) ? `1${fist[1]}` : fist[1]) : null;
    // Say only what the text says: with no die named it stays what it was,
    // and with no ability named the hero uses the best they have.
    const fistGrows = fist && doubtOf(fist.index, fist.index + fist[0].length, [], 'unarmed_strike') === GROWN ? grownIn(sentenceAt(fist.index), fist.index + fist[0].length, 'unarmed_strike') : null;
    const grownFist = fistGrows?.steps && grownRules({ type: 'unarmed_strike', die, ...(types.length ? { types } : {}), ...(fistFor ? { ability: ab(fistFor[1]) } : {}), magical: /count as magical/i.test(text) }, fistGrows.steps, level);
    add({
      type: 'unarmed_strike',
      die: die || '1',
      ...(types.length ? { types } : {}),
      ...(fistFor ? { ability: ab(fistFor[1]) } : {}),
      magical: /count as magical/i.test(text),
    }, fist ? 0.9 : 0.55, fist?.[0] || 'Unarmed Strikes count as magical',
    fist && rx('^ ?(?:[.,;]|$)').test(text.slice(fist.index + fist[0].length)) ? [[fist.index, fist.index + fist[0].length]] : null, false, fist && (grownFist ? null : doubtOf(fist.index, fist.index + fist[0].length, [], 'unarmed_strike')));
    for (const more of grownFist?.slice(1) || []) add(more, 0.9, text.slice(...fistGrows.spans[0]), fistGrows.spans, true);
  }

  /* ---- ability substitution --------------------------------------- */
  // "use your Constitution modifier in place of your Wisdom modifier"
  const subM = rx(`(${ABIL_RE}) modifier (?:in place of|instead of) your (${ABIL_RE}) modifier`).exec(text)
    || (/\bunarmored defense\b/i.test(text) ? rx(`\\buse your (${ABIL_RE})(?: modifier)? (?:in place of|instead of|rather than) (?:your )?(${ABIL_RE})\\b`).exec(text) : null);
  if (subM) {
    // For what the words name. For checks there is no such rule on the sheet.
    const scope = [];
    const where = sentences[sentenceAt(subM.index)]?.text || text;
    if (/unarmored defense/i.test(text)) scope.push('unarmored_defense');
    if (/save dc|saving throw dc/i.test(text)) scope.push('save_dc');
    if (/\bspell attack/i.test(where)) scope.push('spell_attack');
    if (/\binitiative\b/i.test(where)) scope.push('initiative');
    const other = /\bchecks?\b/i.test(where) && !/\binitiative\b/i.test(where);
    if (scope.length) add({ type: 'ability_substitution', with: ab(subM[1]), replace: ab(subM[2]), scope }, other ? 0.5 : 0.9, subM[0]);
    else if (!other && !/\battack|\bdamage|\bsav/i.test(where)) {
      add({ type: 'ability_substitution', with: ab(subM[1]), replace: ab(subM[2]), scope: ['unarmored_defense', 'save_dc'] }, 0.5, subM[0]);
    }
  }

  if (subM && rx('\\battack and damage rolls (?:of|for|with|made with) your unarmed strikes\\b').test(sentences[sentenceAt(subM.index)]?.text || '') && !has('unarmed_strike')) add({ type: 'unarmed_strike', die: '1', ability: ab(subM[1]) }, 0.9, subM[0]);

  // "One musical instrument of your choice" is no name yet, and a rule beside it must not look like all of it.
  for (const s of sentences) {
    const m = rx("\\bproficien[^.;]*?\\b(one|two|three) (?:(?:type|kind)s? of |other )?(musical instruments?|artisan's tools?|gaming sets?)(?: of your choice)?").exec(s.text);
    if (m) add({ type: 'proficiency', kind: 'tool', values: [/^mus/i.test(m[2]) ? 'Musical Instrument' : /^gam/i.test(m[2]) ? 'Gaming Set' : "Artisan's Tools"] }, 0.5, `${m[0].slice(-60)} (which one is chosen)`);
  }

  /* ---- resistance / immunity -------------------------------------- */
  // Two eras of phrasing. 2024: "Resistance to Poison damage". 2014: "you are
  // resistant to fire damage" / "resistant to the damage type of your dragon".
  // Matching only the first missed every published 2014 subclass.
  const heroes = (m) => {
    // Whose is it? The last one named before it in its sentence.
    const s = sentences[sentenceAt(m.index)];
    const before = (s ? s.text.slice(0, m.index - s.from) : '').replace(/\b(?:of|to|from|by|near|with|than|around) you\b/gi, ' ');
    if (/\byou and (?:\w+ ){0,3}(?:allies|ally|creatures?|companions?)\b/i.test(before)) return true;
    const who = [...before.matchAll(/\b(you|your|it|its|they|their|the (?:target|creature|beast|spirit|attacker)|(?:the|this|that|an?) [a-z]+(?= (?:has|have|is|are|gains?|gets?)\b)|(?:each|a|that|another) (?:creature|target|ally)|allies|creatures|companions?)\b/gi)].at(-1)?.[1];
    if (/\b(?:not|never|no longer|would|cannot|\w+n't)\b[^,;]*$/i.test(before)) return false;
    return !who || /^your?$/i.test(who);
  };
  // What only these older patterns find is offered and not taken: nobody read what stands around it.
  const resM = new RegExp(
    `(?:Resistance to|resistant to)\\s+((?:${DMG_RE})(?:[,\\s]+(?:and|or)\\s+|,\\s+)?)+\\s*damage`, 'i',
  ).exec(text);
  if (!has('resistance')) {
    if (resM && heroes(resM)) {
      const types = [...resM[0].matchAll(new RegExp(DMG_RE, 'gi'))].map((m) => m[0].toLowerCase());
      // "Cold or fire" is one of them, and "damage from spells" is not all of it.
      const rest = text.slice(resM.index + resM[0].length);
      // "You and your allies within 10 feet of you have ...": the hero has it too.
      const s = sentences[sentenceAt(resM.index)] || { from: 0, to: text.length };
      const lead = withoutOpeners(text.slice(s.from, resM.index));
      const plain = !/\bor\b/i.test(resM[0]) && /^[\s,]*you and [^.,;:]*\b(?:have|gain)\s+$/i.test(lead) && !LIMITS.test(lead) && !around('', text.slice(resM.index + resM[0].length, s.to));
      add({ type: 'resistance', types }, plain ? 0.9 : /\bor\b/i.test(resM[0]) || !/^\s*(?:[.,;)]|$|and\b)/.test(rest) ? 0.45 : 0.5, resM[0]);
    } else if (/resistant to the damage type|resistance to (?:that|the chosen|this) (?:damage )?type/i.test(text)) {
      // "resistant to the damage type of your chosen dragon" - the type is a
      // player choice, so record the resistance without pretending to know which.
      add({ type: 'resistance', types: ['chosen'] }, 0.5,
        'resistant to the damage type (player choice)');
    }
  }

  const immM = /immune to\s+([^.]*?)\s+damage/i.exec(text);
  if (immM && !has('immunity') && heroes(immM)) {
    const types = [...immM[1].matchAll(new RegExp(DMG_RE, 'gi'))].map((m) => m[0].toLowerCase());
    if (types.length) add({ type: 'immunity', types }, 0.5, immM[0]);
  }

  const condM = /immune to the\s+([^.]*?)\s+conditions?/i.exec(text)
    || /you're immune to[^.]*?\band the\s+([^.]*?)\s+conditions?/i.exec(text);
  if (condM && !has('condition_immunity') && heroes(condM)) {
    const conds = condM[1].split(/,|\band\b/).map((s) => s.trim())
      .filter((s) => /^[A-Z]/.test(s));
    if (conds.length) add({ type: 'condition_immunity', conditions: conds }, 0.5, condM[0]);
  }

  /* ---- speeds ------------------------------------------------------ */
  for (const m of text.matchAll(/\b(Fly|Climb|Swim|Burrow)\s+Speed\s+equal to your Speed/gi)) {
    if (!out.some((s) => s.effect.type === 'speed_grant' && s.effect.mode === m[1].toLowerCase()) && heroes(m)) {
      add({ type: 'speed_grant', mode: m[1].toLowerCase(), value: 'equal' }, 0.5, m[0]);
    }
  }

  /* ---- proficiency / advantage ------------------------------------- */
  // What the strict reading above could not take whole: the names in it are
  // offered, and a bare count is a question of its own in Build.
  const profM = /gain(?:s)?\s+proficiency\s+(?:in|with)\s+([^.]+)/i.exec(text);
  if (profM && !has('proficiency') && heroes(profM)) {
    const parts = profM[1].split(/,|\bor\b|\band\b/).map((s) => s.trim()).filter(Boolean);
    const saves = [...profM[1].matchAll(new RegExp(`\\b(${ABIL_RE})\\b(?=[^.]*\\bsav)`, 'gi'))].map((m) => ab(m[1]));
    const tools = parts.filter((s) => !/^(?:one|two|three|four|five|\d+)\b/i.test(s)).map(toolName).filter(Boolean);
    const named = saves.length ? [] : parts.filter((s) => /^[A-Z]/.test(s) && !toolName(s) && !/\b(?:cantrips?|spells?|tools?)\b/i.test(s));
    const sure = 0.5;
    // "three skills of your choice" names no skills but still grants three.
    const countM = /\b(one|two|three|four|five|\d+)\s+(?:additional\s+)?(skills?|tools?)/i
      .exec(profM[1]);
    if (saves.length) add({ type: 'proficiency', kind: 'save', values: saves }, 0.5, profM[0]);
    if (named.length) add({ type: 'proficiency', kind: 'skill', values: named }, sure, profM[0]);
    if (tools.length) add({ type: 'proficiency', kind: 'tool', values: tools }, sure, profM[0]);
    if (!named.length && !tools.length && countM) {
      const words = { one: 1, two: 2, three: 3, four: 4, five: 5 };
      const n = words[countM[1].toLowerCase()] ?? parseInt(countM[1], 10) ?? 1;
      add({
        type: 'proficiency', kind: countM[2].startsWith('tool') ? 'tool' : 'skill',
        values: [], choose: n,
      }, 0.5, profM[0]);
    }
  }

  /* ---- expanded critical range ------------------------------------- */
  // Champion's defining feature, and previously unrepresentable: there was no
  // effect type for it, so the archetype mapped to literally nothing.
  const critM = rx('(your (?:weapon )?attacks?(?: rolls?)?(?: with weapons?)?(?: and unarmed strikes)? (?:can )?)?(?:now )?scores? a critical hit on a (?:roll|d20 roll|natural roll) of (?:an? )?(\\d+)((?:,? ?(?:or|and|to|-|,) ?\\d+)*)( or higher)?(?: on (?:the|a) d20)?').exec(text)
    || rx('()critical hit on a roll of (\\d+)((?:,? ?(?:or|and|to|-|,) ?\\d+)*)( or higher)?').exec(text);
  if (critM && !/\b(?:(?!your)\w+'s? (?:\w+ )?attacks?(?: rolls?)?|spell attacks?(?: rolls?)?|not|never|no longer|would|cannot|\w+n't) $/i.test(text.slice(Math.max(0, critM.index - 40), critM.index).replace(/\s+$/, ' '))) {
    const more = [...critM[3].matchAll(/\d+/g)].map((m) => Number(m[0]));
    const faces = [Number(critM[2]), ...more].sort((a, b) => a - b);
    const run = critM[4] || /to|-/.test(critM[3]) || faces.every((n, i) => !i || n === faces[i - 1] + 1);
    // "On a 4 or a 20" is no range: the sheet has no rule for it.
    if (run && (faces.at(-1) === 20 || critM[4]) && faces[0] >= 2 && faces[0] < 20) {
      add({ type: 'crit_range', range: faces[0] }, critM[1] ? 0.9 : 0.5, critM[0], critM[1] ? [[critM.index, critM.index + critM[0].length]] : null, false,
        critM[1] && doubtOf(critM.index, critM.index + critM[0].length, [], 'crit_range'));
    }
  }

  for (const advM of text.matchAll(/\b(dis)?advantage on\s+([^.]{3,80})/gi)) {
    if (!heroes(advM) || out.some((s) => s.effect.type === 'advantage_rule' && (s.spans?.[0][1] ?? -1) > advM.index && (s.spans?.[0][0] ?? Infinity) <= advM.index)) continue;
    // The sheet rolls by these words, so what limits them has to come along:
    // "While raging, ..." and "... made in dim light" are not always.
    const before = text.slice(0, advM.index).split(/[.!?:]\s|\n/).pop();
    const limit = /\b(?:if|when|whenever|while|until|unless|once|after|during|as long as|for the|for \d|on a|as an?|the (?:first|next))\b.*/i.exec(before);
    const later = !limit && why[sentenceAt(advM.index)];
    add({
      type: 'advantage_rule', mode: advM[1] ? 'disadvantage' : 'advantage', on: advM[2].trim(),
      when: limit ? `(${limit[0].replace(/,?\s*(?:and )?(?:you|they|it)?\s*(?:can |also |have |has |gain |make |with |,)*$/i, '').trim()})` : later ? `(${later})` : '',
    }, 0.6, advM[0]);
    break;
  }

  /* ---- per-rest uses ------------------------------------------------- */
  // "Once you use this feature, you can't use it again until you finish a long
  // rest" is how 2014 declares a 1/rest resource. Without it, a subclass whose
  // capstone is once-per-rest exposes no resource at all. `uses` is read above.
  // "At 11th level, you can use it three times."
  let usesGrow = null;
  if (uses && /^\d+$/.test(uses.max)) {
    // "Twice between rests" may have been read as the count itself. The first number is the one of now.
    const more = sentences.findIndex((s, i) => s.from >= uses.spans[0][0] - (s.to - s.from) && (growsHere(others[i].words, 'resource') || moreUses(others[i].words, feature.name, level, Number(uses.max))));
    const steps = more >= 0 && (moreUses(others[more].words, feature.name, level, Number(uses.max))
      || (/\b(?:additional|more|extra|another|temporary|hit points?)\b/i.test(others[more].words) ? null : stepsIn(others[more].words, level, feature.name)));
    if (more >= 0 && !steps) usesGrow = GROWN;
    const grown = steps && grownRules({ type: 'resource', max: uses.max }, steps, level);
    if (steps && !grown) usesGrow = GROWN;
    if (grown) { uses.max = grown[0].max; uses.spans.push([sentences[more].from, sentences[more].to]); }
  }
  if (usesGrow && !usesDoubt) usesDoubt = usesGrow;
  const pool = uses && !CLASS_POOLS.some((p) => p.name === feature.name) ? {
    type: 'resource', name: feature.name, max: uses.max, ...(uses.min ? { min: uses.min } : {}),
    recharge: uses.recharge, ...(uses.shortRest ? { shortRest: uses.shortRest } : {}),
  } : null;
  const own = usesDoubt ? null : pool;

  /* ---- actions and reactions ---------------------------------------- */
  // 2024 leads with "As a Bonus Action, ...". 2014 buries it mid-sentence:
  // "you can use a bonus action to make a melee attack", "you can use your
  // reaction to expend one of your uses of Bardic Inspiration".
  const cls = String(brew.class || '').toLowerCase();
  /** "You can also expend one to add it to the damage", after the deed: more for more, and no price of the button. */
  const extra = (s) => Boolean(actionM) && s.from > actionM.index && MORE_FOR_IT.test(s.text);
  const prices = sentences.map((s) => (extra(s) ? null : priceIn(s))).filter((p) => p && (!cls || p.pool.classes.includes(cls)));
  // A price the page marked, unless it is a pool of another class or half a sentence.
  const marked = (feature.costs || []).find((c) => c.resource && !/^(?:of|your|the)\b/i.test(c.resource)
    && (!poolCalled(c.resource) || !cls || poolCalled(c.resource).classes.includes(cls))
    && sentences.every((s) => { const i = c.raw ? s.text.toLowerCase().indexOf(plainly(c.raw).toLowerCase()) : -1; return i < 0 || (!extra(s) && paid(s.text, i, i + c.raw.length)); }));
  // Uses of its own are what a press costs, whatever else may be paid beside them.
  const poolFeature = Boolean(poolCalled(feature.name || ''));
  const price = own ? null : prices.find((p) => itsOwn(p.from)) || (actionPart && !poolFeature && prices[0] && partOfAt(prices[0].from) ? null : prices[0]);
  const named = own || price ? null : near.map((s) => (extra(s) ? null : ownPriceIn(s, brew))).find(Boolean) || null;
  // "You can use a bonus action to roll once and regain the use of it": what brings a use back does not take one.
  // "Hurl a star, and you regain the use if it falls": the star is paid for, whatever may come back.
  const givesBack = () => own && actionM && !told.saves.length && !Object.keys(actionPayload(deedWords, told, text).payload).length
    && rx(`(?:\\b(?:regain|recover|restore|get back)s? (?:(?:the|a|an|one|your|its|all|any) )*(?:expended |spent )?uses? (?:of )?(?:it|${THING}|${feature.name.replace(/[^\w' -]/g, '.')})\\b|\\b(?:regain|recover|restore)s? (?:(?:the|a|an|one) )?(?:expended |spent )?use\\b)(?![^.;]*\\b(?:if|when(?:ever)?|unless)\\b(?! you roll| the (?:roll|die|result)))`)
      .test(text.slice(actionM.index, sentences[sentenceAt(actionM.index)].to));
  const priceFor = () => (givesBack() ? null : own ? { resource: own.name, amount: 1 }
    : price ? { resource: price.pool.name, amount: price.amount, ...(price.open ? { variable: true } : {}) }
      : named ? { resource: named.resource, amount: named.amount }
      : marked?.amount ? { resource: poolCalled(marked.resource)?.name || marked.resource, amount: marked.amount, variable: marked.variable } : null);
  // What a reaction does for a further price, in a sentence after it, is no part of the reaction.
  const more = actionM && /reaction/i.test(actionM[1]) ? sentences.find((s) => s.from > actionM.index && (PAYS.test(s.text) || prices.some((p) => p.from >= s.from && p.to <= s.from + s.text.length))) : null;
  // Of the words before `more`, those of the button alone. An example is no rule.
  const mine = blanked(more ? text.slice(0, more.from) : text, actionM ? sentences.filter((s) => !itsOwn(s.from) || extra(s) || /^\W*for example\b/i.test(s.text)).map((s) => [s.from, s.to]) : []).slice(0, more ? more.from : text.length);
  // Of these again the ones that tell of this deed, and not of the next.
  const deedWords = !ofDeed ? mine : (() => {
    const s = sentences[sentenceAt(actionM.index)];
    const tail = actionM.index + actionM[0].length;
    const beside = besideAt(text.slice(tail, s.to), (said, at) => press.apart(said, sentenceAt(actionM.index), text.slice(s.from, tail + at)));
    return blanked(mine, [...sentences.filter((_, i) => !ofDeed[i]).map((x) => [x.from, x.to]), ...(beside >= 0 ? [[tail + beside, s.to]] : [])]).slice(0, mine.length);
  })();
  const told = toldOfFoes(deedWords);
  const dc = told.saves.length ? dcFor(deedWords, told.savesAt[0], brew) : 'spell';
  const dcDoubt = dc === false ? 'its words tell a save DC nobody could read' : null;
  const saveOf = (list) => (list.length ? { ability: list[0], dc: dc || 'spell' } : null);
  // A limit or a price that is told and was not read must not look like none.
  const limitDoubt = () => {
    const rest = blanked(mine, [...(uses?.spans || [])]);
    if (!own && USE_LIMIT.test(apartFromOne(rest).replace(NO_USE, ' '))) return 'its words limit how often, and nobody could read it';
    if (usesDoubt === GROWN) return 'how often it goes grows with the level, in words nobody has checked';
    const at = sentenceAt(actionM.index);
    const said = sentences.slice(at, at + 2).filter((s) => itsOwn(s.from) && !extra(s) && s.para === sentences[at].para);
    if (!own && !price && said.some((s) => [...s.text.matchAll(new RegExp(SLOT_PAID.source, 'gi'))].some((m) => paid(s.text, m.index, m.index + m[0].length)))) return 'it costs a spell slot, and a button has no place for that';
    const open = said.some((s) => [...s.text.matchAll(/\b(?:expend|spend|expending|spending)\b(?! (?:\d+|an?|one|ten|the|your|all|any|some|half|a few|a little)?(?: (?:of )?(?:the|your))? ?(?:minutes?|hours?|days?|rounds?|time|moments?|while|seconds?|weeks?|feet|movement|speed|turn|night|evening|(?:short|long) rest)\b)[^.,;]*/gi)].some((m) => paid(s.text, m.index, m.index + m[0].length)));
    return !own && !priceFor() && open ? 'its words name a price nobody could read' : null;
  };
  // Dice that are paid for with the hit, or go only so often: the price is on them, and no button stands beside them.
  const dear = actionM ? null : dearHit(text, sentences, { own, uses, prices, marked, there });
  const paidHit = dear && strictHit(dear.text);
  const dearRider = paidHit && nothingElse(dear.text.slice(0, paidHit.index)) && /^[ .]*$/.test(dear.text.slice(paidHit.index + paidHit[0].length))
    && !Object.keys(actionPayload(text, told).payload).length && !told.saves.length
    && !whyIn(sentences.map((s) => (s === dear.s ? { ...s, text: ' '.repeat(s.text.length) } : s)))[sentences.indexOf(dear.s)] ? paidHit : null;
  // Read whole, and another sentence says more: offered with its price, and still no button beside it.
  const dearDoubt = dearRider && (saidOf(sentences.indexOf(dear.s), 'damage_rider') || (grownIn(sentences.indexOf(dear.s), dear.s.to, 'damage_rider').grows ? GROWN : null)
    || (sentences.some((s) => s !== dear.s && !uses?.spans.some(([a, b]) => a < s.to && b > s.from) && TAKES_BACK.test(s.text)) ? 'more is said than this rule holds' : null));
  if (dearRider) {
    const said = dear.s.from + paidHit.index;
    add({ type: 'damage_rider', dice: paidHit[3], ...(paidHit[4] ? { damageType: paidHit[4].toLowerCase() } : {}), trigger: paidHit[2] ? 'unarmed_hit' : 'on_hit',
      ...(paidHit[1] ? { oncePerTurn: true } : {}), cost: dear.cost }, dearDoubt ? 0.5 : 0.75, `${text.slice(said, dear.s.to)}${dearDoubt ? ` (${dearDoubt})` : ''}`, [[said, dear.s.to]]);
  }
  const gift = /^reaction$/i.test(actionM?.[1] || '') ? null : ownGift(text, sentences, { own, uses, prices, name: feature.name, cls, told, level });
  const giftHeld = gift && (gift.doubt || saidOf(sentences.indexOf(gift.s), gift.effect.type, null, [...sentences.filter((x) => x !== gift.s && gift.spans.some(([a]) => a === x.from)), ...sentences.filter((x) => usesOf(x).length)]) || whyIn(sentences.map((x) => (gift.spans.some(([a]) => a === x.from) ? { ...x, text: ' '.repeat(x.text.length) } : x)))[sentences.indexOf(gift.s)]);
  if (gift) add(gift.effect, giftHeld ? 0.5 : 0.75, `${text.slice(...gift.spans[0])}${giftHeld ? ` (${giftHeld})` : ''}`, gift.spans);
  // It is a button of its own, with the price on it: no empty one stands beside it.
  if (gift && !giftHeld) { /* read whole */ } else if (actionM) {
    const kind = actionM[1].toLowerCase();
    const type = kind.includes('reaction') ? 'reaction_option' : 'action_option';
    // "Within 30 feet of the target" is no reach of the hero.
    const rangeM = [...deedWords.matchAll(/within\s+(\d+)\s*(?:feet|ft\b\.?)(?!\s+of\s+(?!you(?:rself)?\b|your (?:space|position|location)\b))/gi)][0];

    // What the action DOES (conditions, forced movement, aoe, dice) - and,
    // for reactions, WHEN it fires and HOW it answers. The schema reserved
    // the trigger field from day one; this finally populates it.
    let { payload, at } = actionPayload(deedWords, told, text);
    const mixed = mixes(feature.text, at, actionM.index, told.saves);
    // The reminder is right. What another power of the feature does is no part of it.
    let saves = told.saves;
    if (mixed && type === 'reaction_option') { payload = {}; saves = []; }
    // A fight would land it on two foes of three with no die against it.
    const doubt = optional ? CHOSEN : unsure || limitDoubt() || (saves.length ? dcDoubt : null) || (type !== 'action_option' ? null : mixed ? 'it holds more than one power'
      : payload.conditions && !told.saves.length && !ROLLS_TO_HIT.test(deedWords.replace(/\b(?:dis)?advantage on [^.,;]*?attack rolls?/gi, ' ')) ? 'no saving throw and no attack roll is told for the condition'
        : payload.conditions && !told.saves.length && rx('\\bsav(?:es?|ing throws?)\\b').test(deedWords) ? 'the saving throw against it was not read' : null);
    let reactionBits = {};
    if (type === 'reaction_option') {
      const win = windowsAround(text, actionM.index);
      const damageTypes = triggerDamageTypes(whenOf(win.trigger));
      reactionBits = {
        trigger: oneKind(whenOf(win.trigger)) && /^(?:hit_by_attack|takes_damage)$/.test(classifyTrigger(win.trigger)) ? 'other' : classifyTrigger(win.trigger),
        response: classifyResponse(ofDeed[sentenceAt(actionM.index) + 1] ? win.response : win.trigger),
        ...(damageTypes ? { damageTypes } : {}),
      };
    }
    // A reaction has no button, so nothing pays for it on the sheet. The simulated
    // fight pays: its own uses, or the price in the sentence that gives it.
    const said = type === 'reaction_option' && !own && (price || named) ? sentences.find((s) => actionM.index >= s.from && actionM.index < s.from + s.text.length) : null;
    const paidAt = price || named;
    // "You can use your Channel Divinity to hum along. When ..., you can use your reaction": of the pool's own feature it is the price.
    const cost = type === 'action_option' || own || (said && ((paidAt.from >= said.from && paidAt.to <= said.from + said.text.length) || (poolFeature && paidAt.from < said.from) || (named && named.from >= said.from && named.to <= (sentences[sentences.indexOf(said) + 1]?.to ?? 0)))) ? priceFor() : null;
    // Uses of its own and a price in another pool: a rule has room for one.
    const besides = own && !givesBack() ? [prices.find((p) => ofDeed[sentenceAt(p.from)]), ownPriceIn(sentences[sentenceAt(actionM.index)], brew)].find((p) => p && bareName(p.resource || p.pool.name) !== bareName(own.name)) : null;
    const paying = type === 'action_option' && cost && price ? [[price.from, price.to]] : [];
    add({
      type,
      name: feature.name,
      action: kind.includes('bonus') ? 'bonus'
        : kind.includes('magic') ? 'magic'
        : kind.includes('utility') ? 'utility'
        : kind.includes('reaction') ? 'reaction' : 'action',
      cost,
      range: rangeM ? `${rangeM[1]} feet` : null,
      save: saveOf(saves),
      ...payload,
      ...reactionBits,
      text: feature.text?.slice(0, 400) || '',
    }, doubt ? 0.5 : 0.75, `${actionM[0]}${doubt ? ` (${doubt})` : ''}${besides ? ` (it also costs ${besides.amount} of ${besides.resource || besides.pool.name}, and the rule holds one price)` : ''}`, [[actionM.index, actionM.index + actionM[0].length], ...paying]);
  } else if (price && !dearRider) {
    // "When you hit, you can expend one use of ..." takes no action, and still costs something.
    const { payload } = actionPayload(text, told);
    // A save is told and nobody read which: the button would lay it on a foe for certain.
    const doubt = payload.conditions && !told.saves.length && (/\bsav(?:e|es|ing)\b/i.test(text) || !ROLLS_TO_HIT.test(text)) ? 'the saving throw against it was not read' : dcDoubt;
    add({ type: 'action_option', name: feature.name, action: 'free', cost: priceFor(), range: null, save: saveOf(told.saves), ...payload,
      text: feature.text?.slice(0, 400) || '' }, doubt ? 0.5 : 0.75, `${text.slice(price.from, price.to)}${doubt ? ` (${doubt})` : ''}`, [[price.from, price.to]]);
  }

  /* ---- help for friends -------------------------------------------- */
  // For the test fights: a rule beside the button, which stays what it is.
  const lent = friendWords(text, { level, limited: Boolean(pool || price || marked || named), several: listed(feature.text) });
  // Not the price of the friend's own Reaction, nor of one of several things.
  const lentCost = lent.helps.length ? (own || price || marked || named ? priceFor() : lent.uses ? { resource: feature.name, amount: 1 } : lent.price && { ...lent.price, resource: poolNamed(lent.price.resource, brew) }) : null;
  // An aura that is there all day. That it needs the hero awake is so of every one.
  const aura = lent.helps.some((h) => h.when === 'always') ? sentences.findIndex((s) => lent.from.some((x) => plainly(x).includes(s.text))) : -1;
  // One that is there all day costs nothing. What it does so often is something else, or it is not there all day.
  const auraUses = lent.helps.some((h) => h.when === 'always') && lentCost && !(uses && !idle) ? 'its words name a price or a number of uses' : null;
  const auraDoubt = (aura >= 0 ? saidOf(aura, null, AWAKE) : null) || auraUses;
  for (const h of lent.helps) add({ type: 'friend_help', ...h, ...(lentCost && (h.when !== 'always' || auraDoubt) ? { cost: lentCost } : {}) }, auraDoubt && h.when === 'always' ? 0.5 : 0.75, `${lent.from[0]}${auraDoubt && h.when === 'always' ? ` (${auraDoubt})` : ''}`);
  if (lent.helps.length) {
    // "You and your allies": read whole for them, so it holds for the hero as well.
    const mine = lent.helps.find((h) => h.gives === 'sure' && h.self && h.when === 'always') && !lentCost && out.find((s) => s.effect.type === 'advantage_rule' && s.effect.mode === 'advantage' && !s.held && !s.effect.when && rx(`^(?:all |any |your |the )*(?:(?:${ABIL_RE})(?:,? and |,? or |, | ))*(?:saving throws?|saves)$`).test(s.effect.on));
    if (mine && !auraDoubt) mine.confidence = 0.75;
    if (lent.uses) add({ type: 'resource', name: feature.name, max: lent.uses.max, recharge: lent.uses.recharge }, 0.75, lent.from[0]);
    for (const { effect: e } of out) {
      if (e.type === 'action_option' && lent.uses && !e.cost) e.cost = { resource: feature.name, amount: 1 };
      // Its dice are the friend's, and no harm the hero does.
      if (e.type === 'action_option' && !e.save) delete e.expectedDamage;
    }
  }

  // Said of a friend, and not all of it understood: nothing of it is played, neither for them nor as the hero's own.
  if (lent.theirs.length) {
    for (const { effect: e } of out) {
      if (e.type === 'action_option' && !e.save) delete e.expectedDamage;
      if (e.type === 'reaction_option' && e.trigger === 'ally_damaged') e.response = { kind: 'other' };
    }
  }

  /* ---- damage riders ------------------------------------------------ */
  // Two orderings occur:
  //   "extra 2d8 Force damage"                 dice then type   (2024)
  //   "takes 1d6 extra fire damage"            dice, 'extra' in the middle
  // "Damage equal to 1d8" without an "extra" is the damage of the thing that is
  // told, a burst or a claw. As a rider it was free dice on every hit.
  // Whole, when it is any hit with a weapon and nothing else about it.
  const hit = strictHit(text);
  const riderM = hit ? [hit[0].slice(hit[0].search(/\b(?:extra|additional)\b/i)), hit[3], hit[4]]
    : new RegExp(`extra\\s+(\\d+d\\d+)\\s+(?:(${DMG_RE})\\s+)?damage`, 'i').exec(text)
    || new RegExp(`(\\d+d\\d+)\\s+extra\\s+(${DMG_RE})\\s+damage`, 'i').exec(text)
    || new RegExp(`additional\\s+(\\d+d\\d+)\\s+(?:(${DMG_RE})\\s+)?damage`, 'i').exec(text)
    || new RegExp(`(?:extra|additional)\\s+(${DMG_RE})\\s+damage equal to\\s+(\\d+d\\d+)`, 'i').exec(text);
  const ridden = sentences[sentenceAt(hit?.index ?? riderM?.index ?? -1)] || null;
  if (riderM && !dearRider && ![...lent.from, ...lent.theirs].some((x) => x.includes(riderM[0])) && !NOT_BY_YOU.test(ridden?.text || '')) {
    const [dice, type] = /^\d/.test(riderM[1]) ? [riderM[1], riderM[2]] : [riderM[2], riderM[1]];
    const steps = rx('(?:when|once) you reach (\\d+)(?:st|nd|rd|th) level(?: in this class)?,? (?:the|this) (?:extra |additional )?damage increases to (\\d+d\\d+)').exec(text)
      || rx('(?:the|this) (?:extra |additional )?damage increases to (\\d+d\\d+) (?:when|once) you reach (\\d+)(?:st|nd|rd|th) level(?: in this class)?').exec(text)?.map((x, i, m) => [x, m[2], m[1]][i]);
    const strike = steps && cls === 'cleric' && level === 8 && dice === '1d8' && steps[2] === '2d8' && Number(steps[1]) === 14;
    // Powers under names of their own, "Hot Edge. ... Cold Blood. ...", behind words of the hero that let nobody choose: all of them are there.
    const intro = text.slice(0, sentences[items.findIndex((i) => i >= 0)]?.from ?? 0);
    const all = /\byour?\b/i.test(intro) && !/\b(?:cho(?:ose|ice|sen)|pick|select|decid\w*|depend\w*|based|one|two|either|each|types?|kinds?|forms?|current\w*|roll)\b/i.test(intro);
    // Free dice on every hit only where nothing is paid, counted or waited for. The hit itself is no limit.
    const n = sentences.indexOf(ridden);
    const free = hit && whyIn(sentences.map((s, i) => (i === n ? { ...s, text: s.text.replace(hit[0], (m) => ' '.repeat(m.length)) } : s)), all)[n];
    const doubt = pool || price || marked || named || PAYS.test(text) ? 'its words name a price or a number of uses'
      : !hit ? 'not on every hit, or in words nobody has checked' : free || (strike ? null : doubtOf(hit.index, hit.index + hit[0].length, [], 'damage_rider'));
    const span = hit && !doubt ? [[hit.index, hit.index + hit[0].length], ...(strike ? [[text.indexOf(steps[0]), text.indexOf(steps[0]) + steps[0].length]] : [])] : null;
    add({
      type: 'damage_rider',
      dice: strike ? 'divineStrike' : dice,
      ...(type ? { damageType: type.toLowerCase() } : {}),       // with none it is that of the weapon
      trigger: (hit ? hit[2] : /\bunarmed strikes?\b/i.test(ridden?.text || '') && !/\bweapons?\b/i.test(ridden.text)) ? 'unarmed_hit' : 'on_hit',
      ...(hit?.[1] || /\bonce (?:per turn|a turn|on each of your turns)\b/i.test(ridden?.text || '') ? { oncePerTurn: true } : {}),
    }, doubt ? 0.5 : 0.75, `${riderM[0]}${doubt ? ` (${doubt})` : ''}`, span);
  }

  /* ---- the pool of its own ------------------------------------------- */
  if (pool) add(pool, usesDoubt ? 0.5 : 0.85, `${text.slice(...uses.spans[0])}${usesDoubt ? ` (${usesDoubt})` : ''}`, uses.spans);
  for (const p of declaredPools(sentences, feature.name)) {
    if (there.has(bareName(p.effect.name)) || out.some((x) => x.effect.type === 'resource' && bareName(x.effect.name) === bareName(p.effect.name))) continue;
    const doubt = p.doubt || (items[sentenceAt(p.spans[0][0])] >= 0 ? CHOSEN : null);
    add(p.effect, doubt ? 0.5 : 0.85, `${text.slice(...p.spans[0])}${doubt ? ` (${doubt})` : ''}`, p.spans);
  }

  /* ---- always-prepared spells (2014 phrasing + markdown table) -------- */
  // 2024 subclasses put their granted spells in an HTML table that ingest.js
  // reads. 2014 ones write a markdown pipe table and say "you always have it
  // prepared" in prose, so the whole grant was invisible - which is most of why
  // spell-list subclasses like Circle of the Land mapped at 17%.
  const grantsAlways = /you always have (?:it|them|these spells) prepared/i.test(text)
    || /always have (?:the|these) .{0,30}spells? prepared/i.test(text)
    || /don'?t count against the number of spells you can prepare/i.test(text);

  const raw = feature.rawText || feature.text || '';
  const byLevel = spellTableFrom(raw, known);
  if (Object.keys(byLevel).length) {
    const { sure, odd } = sorted(byLevel, known);
    if (Object.keys(odd).length) add({ type: 'always_prepared_spells', byLevel: odd }, 0.5, `${Object.values(odd).flat().join(', ')} (${MISREAD})`);
    if (Object.keys(sure).length) add({ type: 'always_prepared_spells', byLevel: sure },
      ofAnother(raw, feature, brew) || listDoubt(text, plainly(raw), byLevel) ? 0.5 : grantsAlways ? 0.9 : 0.7,
      `parsed ${Object.values(byLevel).flat().length} spells from a level table${ofAnother(raw, feature, brew) ? ` (${NOT_MINE})` : ''}`, spellSpans(text, sentences, byLevel, feature.name, known));
  } else if (grantsAlways && !has('always_prepared_spells')) {
    // The grant is real even when the spell names live in a table we could not
    // read - record it at low confidence rather than silently dropping it.
    add({ type: 'always_prepared_spells', byLevel: {}, unresolved: true }, 0.4,
      'grants always-prepared spells, but the list did not parse');
  }

  // "you learn one additional druid cantrip of your choice": which one is still
  // open, and an empty list gives nobody a cantrip.
  const cantripM = /learn(?:s)?\s+(one|two|three|\d+)\s+additional\s+(\w+)?\s*cantrip/i
    .exec(text);
  if (cantripM) {
    const words = { one: 1, two: 2, three: 3 };
    add({
      type: 'always_prepared_spells', byLevel: {},
      choose: words[cantripM[1].toLowerCase()] ?? parseInt(cantripM[1], 10) ?? 1,
      cantrips: true,
    }, 0.4, cantripM[0]);
  }

  /* ---- nat-roll triggers -------------------------------------------- */
  // "Whenever you roll a 1 on an attack roll..." / "triggers on a 1 or 2"
  const natM = /roll(?:s)?\s+a\s+(\d+)(?:\s+or\s+(\d+))?\s+on an attack roll/i.exec(text)
    || /now triggers on a\s+(\d+)\s+or\s+(\d+)/i.exec(text)
    || /triggers? on a\s+(\d+)(?:\s+or\s+(\d+))?/i.exec(text);
  if (natM) {
    const range = [parseInt(natM[1], 10)];
    if (natM[2]) range.push(parseInt(natM[2], 10));
    const table = (brew.rollTables || [])[0];
    add({
      type: 'trigger',
      on: 'nat_roll',
      natRange: range,
      action: 'roll_table',
      rollTable: table?.name || null,
    }, table ? 0.85 : 0.5, natM[0]);
  }

  /* ---- toggles ------------------------------------------------------ */
  // "It's set to either Attract or Repel, and you can switch it as a Bonus Action"
  const togM = /set to either\s+([A-Z]\w+)\s+or\s+([A-Z]\w+)/.exec(text);
  if (togM) {
    add({
      type: 'toggle',
      name: feature.name,
      key: feature.id,
      options: [
        { key: togM[1].toLowerCase(), label: togM[1] },
        { key: togM[2].toLowerCase(), label: togM[2] },
      ],
      default: togM[1].toLowerCase(),
    }, 0.85, togM[0]);
  }

  /* ---- explicitly declared pools -------------------------------------- */
  // "You gain a pool of Heat equal to your Proficiency Bonus" is the standard
  // way homebrew introduces its own resource. Without this the pool is never
  // declared, every action that costs it fails canAfford() forever, and the
  // subclass simulates as though its signature mechanic did not exist.
  const poolM = /(?:gain|have)\s+(?:a\s+)?(?:pool|number|reserve)\s+of\s+(?:\*{0,2})([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)?)(?:\*{0,2})\s*(?:points?\s*)?equal\s+to\s+(?:your\s+)?([^.]{2,60})/
    .exec(text);
  if (poolM && !there.has(bareName(poolM[1])) && !out.some((x) => x.effect.type === 'resource' && bareName(x.effect.name) === bareName(poolM[1]))) {
    const poolName = poolM[1].trim();
    const formula = poolM[2].toLowerCase();
    let max = 'level';
    if (/proficiency bonus/.test(formula)) max = 'proficiencyBonus';
    else if (/\b(charisma|cha)\b/.test(formula)) max = 'cha';
    else if (/\b(wisdom|wis)\b/.test(formula)) max = 'wis';
    else if (/\b(intelligence|int)\b/.test(formula)) max = 'int';
    else if (/\b(constitution|con)\b/.test(formula)) max = 'con';

    // "You regain all spent Heat when you finish a Short or Long Rest."
    const rechargeM =
      /regain\s+(?:all\s+)?(?:your\s+)?(?:spent|expended)?\s*[\w'-]*\s*(?:points?\s*)?when\s+you\s+finish\s+a\s+(short\s+or\s+long|long\s+or\s+short|short|long)\s+rest/i
        .exec(text);
    const recharge = rechargeM && /short/i.test(rechargeM[1]) ? 'short' : 'long';

    add({ type: 'resource', name: poolName, max, recharge }, 0.85, poolM[0]);
  }

  /* ---- resources from cost spans ------------------------------------- */
  for (const cost of feature.costs || []) {
    if (!cost.resource || cost !== marked || there.has(bareName(cost.resource))) continue;
    // Only *declare* a pool for resources the base class doesn't already own.
    if (poolCalled(cost.resource)) continue;
    if (poolM && cost.resource.toLowerCase() === poolM[1].trim().toLowerCase()) continue;
    add({
      type: 'resource', name: cost.resource, max: 'level', recharge: 'long',
    }, 0.35, cost.raw);
  }

  return out;
}

/* ------------------------------------------------------------------ */
/* whole-brew mapping                                                  */
/* ------------------------------------------------------------------ */

/**
 * Attach suggestions across a whole ingested homebrew.
 *
 * Structural effects (spell tables, roll tables) are attached at confidence 1
 * because they were parsed from structure, not guessed from prose.
 * `spells` are the names or records the app and the library have.
 */
export function suggestAll(brew, { spells = null } = {}) {
  const known = namesOf(spells);
  const features = (brew.features || []).map((f) => ({ ...f }));

  for (const f of features) {
    f.suggestions = suggestForFeature(f, brew, { spells: known });
  }

  // Always-prepared spells belong to the feature that owns the table - the one
  // whose name mentions spells, else the earliest feature.
  if (brew.spellTable) {
    // "Ember Spells" is the name of a list, and "Ember Spell" that of a power. Else the one with the table, or with words of such a list.
    const talks = (f) => rx('\\b(?:(?:following|listed|these|certain|additional|bonus|expanded|domain|oath|circle|patron) spells|spells? (?:list|table)|(?:spells|them|it) prepared|spells table)\\b').test(plainly(f.text));
    const LIST_NAME = /\bspells?(?: (?:list|table))$|\bspells$/i;
    // A table under the name of the subclass itself, or in the pages before its features, is its list.
    const head = String(brew.spellTable.heading || '').trim();
    const ofBrew = Boolean(brew.name) && normalise(head.replace(LIST_NAME, '')) === normalise(brew.name);
    const lists = features.find((f) => LIST_NAME.test(f.name.trim())) || features.find((f) => Object.keys(spellTableFrom(f.rawText || f.text || '', known)).length) || features.find(talks)
      || features.find((f) => /\b(?:spells|spellcasting|magic)\b/i.test(f.name));
    const host = lists || features[0];
    if (host) {
      const text = plainly(host.text);
      const all = Object.fromEntries(Object.entries(brew.spellTable.byLevel || {}).map(([l, names]) => [l, [...new Set(spellsIn(names, known))]]).filter(([, names]) => names.length));
      const { sure: byLevel, odd } = sorted(all, known);
      const has = (list, name) => Object.values(list).flat().includes(name);
      const own = (f) => spellTableFrom(f.rawText || f.text || '', known);
      // Several origins with a table each: which one the hero has is chosen, and one list of all of them is nobody's.
      const tables = features.map(own).filter((x) => Object.keys(x).length);
      const mixed = tables.length > 1 && tables.some((x) => Object.values(byLevel).flat().some((n) => !has(x, n)));
      // The same list, read out of the feature itself, is one list.
      const twin = (e) => e.type === 'always_prepared_spells' && !e.cantrips && (e.unresolved || JSON.stringify(e.byLevel) === JSON.stringify(byLevel) || JSON.stringify(e.byLevel) === JSON.stringify(odd)
        || (!mixed && tables.length && Object.keys(own(host)).length && Object.entries(e.byLevel || {}).every(([l, names]) => names.every((n) => byLevel[l]?.includes(n)))));
      if (Object.keys(all).length) host.suggestions = host.suggestions.filter((s) => !twin(s.effect));
      const doubt = mixed ? 'one table of several' : ofBrew ? null : !lists ? 'nothing on the page says whose list it is'
        : (brew.name && LIST_NAME.test(head) && anothers(head, new Set([...nameWords(brew.name), ...features.flatMap((f) => nameWords(f.name || ''))]))) || ofAnother(host.rawText || host.text, host, brew) ? NOT_MINE : listDoubt(text, plainly(host.rawText || ''), byLevel);
      if (Object.keys(odd).length) host.suggestions.unshift({ effect: { type: 'always_prepared_spells', byLevel: odd }, confidence: 0.5, evidence: `${Object.values(odd).flat().join(', ')} (${MISREAD})` });
      if (Object.keys(byLevel).length) host.suggestions.unshift({
        effect: { type: 'always_prepared_spells', byLevel },
        confidence: doubt ? 0.5 : 1,
        evidence: `parsed from the spell table${doubt ? ` (${doubt})` : ''}`,
        spans: spellSpans(text, sentencesOf(text), byLevel, host.name, known),
      });
    }
  }

  for (const table of brew.rollTables || []) {
    const host = features.find((f) => normalise(f.name) === normalise(table.name))
      || features.find((f) => table.name && normalise(table.name).includes(normalise(f.name)))
      || features[0];
    if (!host) continue;
    host.suggestions.unshift({
      effect: {
        type: 'roll_table', name: table.name, die: table.die, entries: table.entries,
      },
      confidence: 1,
      evidence: `parsed ${table.entries.length} numbered entries`,
    });
  }

  return { ...brew, features };
}

const normalise = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, '');

/** Is this rule taken? What a person ticked or unticked, else how sure the guess is. */
export const isOn = (s, least = 0.7) => s.on ?? s.confidence >= least;

/**
 * Accept suggestions above a threshold. Returns the brew with `effects`
 * populated, ready for derive.js.
 */
export function acceptSuggestions(brew, { minConfidence = 0.7 } = {}) {
  const features = (brew.features || []).map((f) => {
    const accepted = (f.suggestions || [])
      .filter((s) => isOn(s, minConfidence))
      .map((s) => s.effect);
    return {
      ...f,
      effects: accepted.length ? accepted : [{ type: 'narrative_only' }],
      mappingStatus: accepted.length ? 'auto' : 'unmapped',
    };
  });
  return { ...brew, features, mapped: true };
}

/** Counts for the ingest report: how much of this brew is actually live. */
export function mappingStats(brew) {
  const features = brew.features || [];
  const live = features.filter(
    (f) => (f.effects || []).some((e) => e.type !== 'narrative_only'),
  );
  const suggested = features.reduce((n, f) => n + (f.suggestions?.length || 0), 0);
  const effects = features.reduce(
    (n, f) => n + (f.effects || []).filter((e) => e.type !== 'narrative_only').length, 0,
  );
  return {
    features: features.length,
    // Has any rule at all. How much of the words is carried out, live.js counts.
    mapped: live.length,
    live: live.length,
    unmapped: features.length - live.length,
    suggestions: suggested,
    effects,
  };
}
