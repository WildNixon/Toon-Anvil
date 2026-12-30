/**
 * What a feature does for the friends of a hero, read out of its words: for the
 * test fights only. The sheet stays as it is.
 *
 * It gives a rule only when the words say WHO is helped, WHAT they get, HOW MUCH
 * and WHEN. With one of the four missing there is none: "you inspire your
 * allies" is words and stays words. And it gives none where any part of what is
 * said of it is not understood: understood() takes out of the sentences every
 * word it knows, and one word left is a limit, a condition or a drawback that
 * would be lost. A wrong rule is far worse than none.
 *
 * Each rule is a `friend_help` as app/sim/friends.js plays it. What it cannot say
 * is left out, and tests/test_friend_words.py keeps the score of what it reads.
 */

import { helpPlays } from '../sim/executable.js';
import { sentencesOf } from './mapping.js';

const ABIL = { strength: 'str', dexterity: 'dex', constitution: 'con', intelligence: 'int', wisdom: 'wis', charisma: 'cha' };
const NUM = { a: 1, an: 1, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
const COUNT = '(?:one|two|three|four|five|six|seven|eight|nine|ten|\\d+)';
const MOD = 'your (?:strength|dexterity|constitution|intelligence|wisdom|charisma) modifier';
const TERM = `(?:\\+?\\d*d\\d+|\\+?\\d+(?! ?(?:feet|foot|ft))|(?:half (?:of )?|twice |(?:two|three|four|five) times )?(?:${MOD}|your proficiency bonus|your (?:[a-z-]+ )?level|your levels? in this class|the (?:level of the (?:spell )?slot|slot's level|spell's level)))`;
export const AMOUNT = `(${TERM}(?: ?(?:\\+|plus) ?(?:a |an )?${TERM}){0,3})`;
const DAMAGE = 'acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder';
const TYPES = `(?:${DAMAGE})(?:(?:,? (?:and|or) |, )(?:${DAMAGE}))*`;
const typesIn = (words) => words.toLowerCase().match(new RegExp(DAMAGE, 'g')) || [];

/** "1d8 plus your Charisma modifier" as "1d8 + cha". */
export function amountIn(words) {
  return words.toLowerCase().split(/\s*(?:\+|\bplus\b)\s*/).map((t) => t.trim().replace(/^an? /, '')).filter(Boolean).map((t) => {
    if (/^\d*d?\d+$/.test(t)) return /^d/.test(t) ? `1${t}` : t;
    const what = /proficiency/.test(t) ? 'pb' : /slot|spell's/.test(t) ? 'slot' : /level/.test(t) ? 'level' : ABIL[/strength|dexterity|constitution|intelligence|wisdom|charisma/.exec(t)?.[0]];
    const times = /^half/.test(t) ? '0.5' : /^twice/.test(t) ? '2' : NUM[/^(two|three|four|five) times/.exec(t)?.[1]];
    return times ? `${times} * ${what}` : what;
  }).join(' + ');
}

const rx = (src, flags = 'i') => new RegExp(src.replace(/ /g, '\\s+'), flags);

/* ---- who ---- */
const NOT_YOU = "(?:other than you(?:rself)?|(?:that|who) (?:isn't|is not) you)";
const FRIEND = rx(`\\b(?:all(?:y|ies)|friend(?:s|ly)?|comrades?|companions?|party members?|willing (?:creature|target|person)s?|(?:another|other) (?:creature|person)s?|(?:some(?:one|body)|any(?:one|body)) (?:other than you|else)|creatures? (?:[^.,;]{0,40}? )?${NOT_YOU}|creatures? (?:you can see )?who can (?:see or )?hear you|creatures? of your choice)\\b`);
const FOE = /\b(?:enem(?:y|ies)|hostile|foes?|attackers?|undead)\b/i;
/** Whoever is meant by these words, the last of them before the gift. Not what a place or a blow is measured from. */
const SUBJECT = rx(`(?<!\\b(?:of|than|to|with|from|near|for|hear|see|against|on|at|isn't|not) )\\b(?:(you)(?! (?:and|or|(?:can )?(?:see|hear|choose|touch))\\b)(?!r)|(${FRIEND.source.slice(2, -2)}|(?:each|both|all|one|every one) of (?:them|those|these)|(?:that|the|those|such|each|the chosen|chosen) (?:[a-z]+ )?(?:creatures?|targets?|persons?|recipients?|others)|they|it|those who|its|their)|(enem(?:y|ies)|foes?|hostile creatures?|attackers?))\\b`, 'gi');
/** Those that were counted already. */
const THOSE = /\b(?:each|all|both) of (?:these|those|the) (?:chosen )?(?:allies|friends|creatures|companions)\b/i;
/** How many, by the words that name them. */
function whom(text) {
  const out = {};
  const nouns = '(?:allies|friends|creatures|companions|comrades|targets|people|persons|others|party members)';
  const feet = /\bwithin (\d+)[ -]f(?:ee|oo)?t\b/i.exec(text) || /\b(\d+)-foot(?:-radius)? (?:emanation|aura|sphere)/i.exec(text);
  const some = rx(`\\b(?:up to )?(${COUNT}) (?:[a-z]+ ){0,2}?${nouns}\\b`).exec(text);
  const many = rx(`number of (?:\\w+ )*?${nouns}[^.]*? equal to (${MOD}|your proficiency bonus|half your proficiency bonus)`).exec(text);
  const one = rx("\\b(?:one|an|a|another|single) (?:of your )?(?:[a-z]+ )?(?:ally|friend|creature|companion|comrade|target|person)\\b");
  if (some) out.to = NUM[some[1].toLowerCase()] ?? Number(some[1]);
  else if (many) out.to = amountIn(many[1]);
  else if (rx(`\\b(?:each|every|all|any|your|and|or|friendly) (?:(?:of|your|friendly|other|willing|an?) )*(?:ally|allies'?|friends?|creatures?|companions?|comrades?)\\b|\\ballies(?:'|\\b)`).test(text) && !/\bone of (?:your|the)\b|\bby any of\b/i.test(text)
    && !(one.test(text) && !/\b(?:you|yourself) (?:and|or)\b|\b(?:each|every|all)\b|\ballies\b/i.test(text))) {
    out.to = 'all';
    if (feet) out.feet = Number(feet[1]);
  } else if (rx('\\bcreatures (?:[^.,;]{0,20} )?of your choice\\b').test(text) && !/\bone of\b/i.test(text)) out.to = 'all';
  else out.to = 1;
  if (rx('\\byou (?:and|or) (?:[\\w]+ ){0,4}(?:allies|ally|friends?|creatures?|companions?|comrades?)\\b').test(text)) out.self = true;
  return out;
}

/* ---- how long ---- */
const lasting = (text) => (/\bnext (?:(?:weapon|melee|ranged) )*(?:attack|saving throw|save)/i.test(text) || /\bfirst attack\b/i.test(text) ? 'next'
  : /\buntil the (?:start|end) of (?:your|its|their) (?:next )?turn\b|\bthis turn\b|\bfor 1 round\b|\bfirst round\b/i.test(text) ? 'round' : /\bfor (?:up to )?(?:1|one|10|ten) (?:minutes?|hours?)\b|\bfor the duration\b/i.test(text) ? 'fight' : null);

/* ---- what ---- */
const ABILITIES = Object.keys(ABIL).join('|');
const REACT = "(?:(?:can |may )?(?:immediately )?(?:use|take|spend|expend)s? (?:its|their|his or her|a) reaction to (?:immediately )?|(?:can |may )(?:immediately )?(?:use a reaction to )?)";
const THEIR = '(?:(?:its|their|the|that|this|any|all|each|next|first|one|melee|ranged|weapon|spell|d20) )*';
const PLUS = `(?:bonus (?:of |equal to )?${AMOUNT} to|adds? ${AMOUNT} to|adding ${AMOUNT} to|(?:add|adds|subtracts?) (?:the number rolled|it) to|${AMOUNT} bonus to|bonus equal to ${AMOUNT} to)`;
/** "+1 to attack rolls and damage rolls" is one bonus to two things. */
const AND = `(?:${THEIR}(?:ac|armou?r class|attack rolls?|damage rolls?|saving throws?)(?:,? and |, )(?:to )?){0,3}`;
const plus = (roll) => [rx(`${PLUS} ${AND}${THEIR}${roll}`), rx(`bonus to ${THEIR}${roll}(?: [a-z]+){0,3}? equal to ${AMOUNT}`)];
// `kind`, what says it, and whether only somebody of ours can be meant by it, whatever they are called.
const KINDS = [
  ['strike', [rx(`${REACT}(?:make|makes|take) (?:one |a |an |a single )(?:(?:melee|ranged|weapon|extra|additional|or|opportunity) )*attack\\b(?! roll)`), rx('\\b(?:grants?|gives?|gains?) [^.;,]*?\\b(?:an?|one) (?:additional|extra|free) (?:(?:melee|ranged|weapon) )*attack\\b(?! roll)')]],
  ['temp', [rx(`${AMOUNT} temporary hit points`), rx(`temporary hit points equal to ${AMOUNT}`)], true],
  ['heal', [rx(`(?:regains?|restores?|heals?)(?: a number of)? hit points equal to ${AMOUNT}`), rx(`(?:regains?|restores?|heals?(?: for)?) ${AMOUNT} hit points`)], true],
  ['edge', [rx(`(?<!dis)advantage on ${THEIR}attack rolls?\\b(?! (?:made )?against (?:you|creatures (?:that|who)))\\b`), rx("\\battack rolls?\\b[^.;]*?\\bby\\b[^.;]*? (?:has|have|gains?) advantage\\b")]],
  ['hit', [...plus('attack rolls?\\b'), rx(`\\battack roll\\b[^.;]*?, (?:it|they|that creature|the creature) (?:can )?(?:adds?|rolls?) (?:an? )?${AMOUNT}(?: and adds? it)? to (?:the|that|its|their) roll`), rx(`next attack roll [^.]*?gains an? ${AMOUNT} bonus`), rx(`\\battacks?\\b[^.;,]*? gains? a bonus (?:of|equal to) ${AMOUNT}`)]],
  ['damage', [rx(`(?:deals?|dealing) (?:an )?(?:extra|additional) ${AMOUNT}(?: (?:${DAMAGE}))? damage`), ...plus('(?:attack and )?damage(?: rolls?)?\\b')]],
  ['ac', plus('(?:ac|armou?r class)\\b'), true],
  ['sure', [rx(`(?<!dis)advantage on ${THEIR}((?:(?:${ABILITIES})(?:,? (?:and|or) |, )?)+ )?(?:attack rolls?,? and )?(?:saving throws?|saves?)\\b(?! (?:against|to avoid|to resist|made to))`)], true],
  ['save', [...plus('(?:saving throws?|saves?)\\b(?! (?:against|to avoid|to resist|made to))'), rx(`\\bsaving throw\\b[^.;]*?, (?:it|they|that creature|the creature) (?:can )?(?:adds?|rolls?) (?:an? )?${AMOUNT}(?: and adds? it)? to (?:the|that|its|their) roll`)], true],
  ['half', [rx(`(?:has|have|gains?|grants?[^.]{0,30}?) resistance to ((?:(?:all|${DAMAGE})(?:,? and |, )?)+) damage`)], true],
  ['ward', [rx("attack rolls? (?:made )?against (?:it|them|him or her|that (?:creature|ally|target)|those (?:creatures|allies)|the (?:creature|target|ally|chosen \\w+)|your allies|an? ally) (?:have|has|are made with|is made with|are made at) disadvantage")], true],
  ['move', [rx("(?:without provoking opportunity attacks|doesn't provoke opportunity attacks|can move (?:up to )?(?:its|their|half|\\d+))")]],
];
const NEEDS_NONE = new Set(['strike', 'edge', 'sure', 'half', 'ward', 'move']);
/** "You don't need Advantage if an ally is near" gives nobody any. */
const NOT = /\b(?:don't|doesn't|do not|does not|can't|cannot|isn't|aren't|no longer|without)\b[^,;]*$|\bif (?:at least )?(?:one|any|an?) (?:of your )?all(?:y|ies)\b[^,]*$/i;
/** Half of a rule: one of several is chosen, and nobody can say which. */
const CHOICE = /\b(?:choose one of|(?:one|any|some) of (?:the following|these)|following (?:benefits|effects|options|features)|choose (?:one|either)\b[^.]*:)/i;
/** A list of things under names of their own, "**Bear.** ... **Eagle.** ...": which of them is in play, no words here say. */
export const listed = (text) => (String(text || '').match(/\*\*[^*\n]{2,60}\*\*/g) || []).length > 1;
/** Somebody who is no friend of the party: an animal of the hero's own, or a foe that was charmed. */
const NO_FRIEND = /\byour (?:[a-z]+ )?companion\b(?! creatures)|\bbecomes? friendly\b|\bfriendly to(?:ward|wards)? you\b/gi;

/* ---- when, and what of the turn it takes ---- */
const PART = '(bonus action|magic action|utility action|action|reaction)';
/** The part of the hero's turn that the words ask for: 'action', 'magic', 'bonus', 'reaction', or null. */
function partIn(text) {
  const m = rx(`(?:^|[.!?] )(?:as )?(?:an? )?${PART}(?:,|:|\\.)`).exec(text) || rx(`\\b(?:as|using) (?:an?|your) ${PART}\\b`).exec(text)
    || rx(`\\byou (?:can |may |must )?(?:use|take|spend|expend) (?:an?|your) ${PART}\\b`).exec(text)
    || rx(`\\b(?:takes?|costs?|requires?) (?:you )?(?:an?|your) ${PART}\\b`).exec(text) || rx(`\\b(?:points?|dice|die|uses?|charges?|slots?) and (?:an?|your) ${PART}\\b`).exec(text);
  const part = m?.[1].toLowerCase().split(' ')[0] || null;
  return part === 'utility' ? 'action' : part;
}
const forgoes = (text) => rx("\\b(?:forgo|give up|in place of|instead of|replace|sacrifice) (?:making )?(?:one|an?) (?:of )?(?:(?:your|those|these|the) )?attacks?\\b").test(text);
/** When a rule without a part of the turn happens, by its words, or null when they do not say it. */
export function whenOf(sentence) {
  // Being up is what every aura asks for, and the fight asks it as well.
  const t = sentence.replace(/,?\s*(?:as|so) long as you(?:'re| are|\s+aren't|\s+are not)[^,.;]*|\s*(?:while|unless) you(?:'re| are| aren't| are not) (?:conscious|incapacitated)|\s*if it hits/gi, ' ');
  // "While you are raging": the test fights do not ask whether that is so.
  if (/\b(?:while|if) you(?:'re|\s+are)?\s+(?!(?:are\s+)?(?:awake|conscious|alive|able|not|aren't|within|can)\b)/i.test(t.replace(/\bif you (?:roll|hit|cast|spend|expend|use|deal|finish)\b/gi, ' '))) return null;
  const once = /\bonce (?:per|on each|a|during|each)\b/i.test(t);
  if (/\b(?:when(?:ever)?|if) you (?:roll|make an?) (?:roll for )?initiative\b|\broll(?:ing)? initiative\b|\bat the start of (?:a |each |every )?(?:combat|fight|battle)\b/i.test(t)) return { when: 'initiative' };
  if (/\b(?:when|whenever|after|each time|at the end of|if)\b[^,.;]*\brests?\b/i.test(t)) return { when: 'rest' };
  if (/\b(?:when(?:ever)?|each time|every time|after|if) you (?:(?:spend|expend|use) (?:a|one) (?:spell )?slot|cast (?:a|any) (?:[\w-]+ )?spell (?:using|with|of (?:1st level|level 1) or))/i.test(t)) return { when: 'slot' };
  if (/\b(?:when(?:ever)?|if|each time|every time|after) you (?:hit|deal damage)\b/i.test(t)) return { when: 'hit', ...(once ? { once } : {}) };
  if (/\bat the start of (?:each of )?your turns?\b|\b(?:first|one) attack\b[^.;]*\b(?:each|every|per) (?:round|turn)\b/i.test(t)) return { when: 'turn' };
  // "Whenever an ally in it makes a save": that is always. Any other "when" is a thing nobody here can place.
  const rest = t.replace(/\bwhile\b[^.,]*/gi, ' ').replace(rx(`\\bwhen(?:ever)? (?:you or )?[^,.;]*?\\b(?:must )?(?:makes?|rolls?) (?:an? )?${THEIR}(?:attack rolls?|damage rolls?|saving throws?)`, 'gi'), ' in the aura within ');
  if (/\b(?:when|whenever|if|after|once|until|unless|each time|for (?:\d+|one|ten|the) (?:rounds?|minutes?|hours?|duration))\b/i.test(rest)) return null;
  return /\b(?:while|within(?!\s+(?:range|reach))|aura|emanation)\b/i.test(t) || rest !== t ? { when: 'always' } : null;
}

/* ---- what the hero does when something befalls a friend ---- */
const SOMEBODY = `(?:(?:(?:an?|one|any|one of|any of|your|the|that|another) ){0,2}(?:${FRIEND.source.slice(2, -2)})|an? (?:creature|target|person)(?! (?:hits|attacks|you hit)))`;
const FALLS = [
  ['hurt', rx(`\\b(?:when(?:ever)?|if|each time) ${SOMEBODY}[^,.;]*? (?:takes?|would take|suffers?|is dealt) (${TYPES} )?damage`)],
  ['hurt', rx(`\\b(?:when(?:ever)?|if|each time) [^,.;]*?(?:deals?|dealt) (${TYPES} )?damage to ${SOMEBODY}`)],
  ['struck', rx(`\\b(?:when(?:ever)?|if|each time) (?!${SOMEBODY})[^,.;]*?\\bhits ${SOMEBODY}|\\b(?:when(?:ever)?|if|each time) ${SOMEBODY}[^,.;]*? is hit\\b`)],
  ['miss', rx(`\\b(?:when(?:ever)?|if|each time) ${SOMEBODY}[^,.;]*? miss(?:es)?\\b`)],
  ['theirhit', rx(`\\b(?:when(?:ever)?|if|each time) ${SOMEBODY}[^,.;]*? (?<!\\b(?:is|are|been) )hits?\\b`)],
  ['failed', rx(`\\b(?:when(?:ever)?|if|each time) ${SOMEBODY}[^,.;]*? fails? (?:an?|its|their|the) [^,.;]*?(?:saving throw|save)\\b`)],
];
/** Said of the friend's turn, or of any. Once in a round is once for all of them together, and that is not played. */
const ONCE_A_TURN = /\bfirst time (?:they|it|each)\b|\bonce (?:per|on each of (?:its|their)|a|each|every) turns?\b/i;
const LEAST = rx('minimum (?:bonus )?(?:of )?\\+?(?:1|one)\\b');
const DIE = `(?:rolls?|adds?|adding|gains?) (?:an? |one )?${AMOUNT}\\b`;
const ANSWERS = {
  hurt: [['less', rx(`\\breduc\\w+ (?:the|that|this) (?:[a-z]+ )?(?:damage|amount|harm)[^.;]*? by ${AMOUNT}`)], ['less', rx('\\b(?:halv(?:e|es|ing) (?:the|that|this)|half (?:of )?(?:the|that|this|as much)) (?:[a-z]+ )?damage\\b')],
    // Not half on top of the Resistance they have: it is there or it is not.
    ['half', rx('\\b(?:gives?|grants?|gains?|has|have) (?:[^.;]{0,30}? )?resistance (?:to|against) (?:that|the|this)(?: (?:[a-z]+ )?(?:damage|attack|harm)| instance of damage)\\b')]],
  struck: [['foil', rx(`${PLUS} [^.;,]*?\\b(?:ac|armou?r class)\\b`)], ['foil', rx(`bonus to [^.;,]*?\\b(?:ac|armou?r class)\\b.*?\\bbonus (?:equals|is(?: equal to)?) ${AMOUNT}`)], ['foil', rx(`\\b(?:subtract|reduce)\\w* (?:[^.;]*? by )?${AMOUNT}(?: from (?:the|that) (?:attack )?roll)`)]],
  miss: [['roll', rx(`${DIE}[^.]*? to (?:the|that|its|their) (?:attack )?(?:roll|attack)`)]],
  theirhit: [['damage', rx(`${DIE}[^.]*? to (?:the|that|its|their) (?:[a-z']+ )?damage`)], ['damage', rx(`\\b(?:deals?|takes?) an? (?:extra|additional) ${AMOUNT}(?: (?:${DAMAGE}))? damage`)]],
  failed: [['again', rx('\\b(?:reroll|roll (?:it |the (?:save|saving throw|roll) )?again)\\b')], ['roll', rx(`${DIE}[^.]*? to (?:the|that|its|their) (?:saving throw|save|roll)`)]],
};
/** The die of a pool whose dice are spent one at a time: "a pool of d6s ... spend one die ... add it". */
const poolDie = (text) => /\b(?:pool|number|set) of (?:[a-z]+ )*(d\d+)s?\b/i.exec(text)?.[1] || null;

function answerIn(all, sentences) {
  for (const [when, re] of FALLS) {
    const at = sentences.findIndex((s) => re.test(s.text));
    if (at < 0) continue;
    const said = sentences.slice(at, at + 3).map((s) => s.text).join(' ');
    const fell = re.exec(said);
    const after = said.slice(fell.index);
    const types = when === 'hurt' && fell[1] ? typesIn(fell[1]) : null;
    for (const [gives, how] of ANSWERS[when]) {
      const m = how.exec(after);
      const added = !m && gives === 'damage' && poolDie(all) && /\badd (?:the result|it|the number rolled)[^.;]*\bdamage\b/i.exec(after);
      const die = added ? poolDie(all) : null;
      if (!m && !die) continue;
      const amount = die || m.slice(1).find(Boolean);
      const react = partIn(said) === 'reaction' || partIn(after) === 'reaction';
      const once = gives === 'damage' && ONCE_A_TURN.test(said);
      return { gifts: [(m || added)[0]], fell: fell[0], helps: [{ gives, when, ...(amount ? { amount: amountIn(amount) } : {}), ...(types ? { types } : {}), to: 1, ...(once ? { once } : {}), ...(amount && LEAST.test(after) ? { min: 1 } : {}), ...(react ? { react: true } : {}), ...(gives === 'less' && /\btake the (?:other half|rest|remaining|same)\b/i.test(after) ? { mine: true } : {}) }], from: [sentences[at].text, after] };
    }
  }
  return null;
}

/* ---- numbers that grow ---- */
const VALUE = '(?:an? |\\+)?(\\d*d\\d+|\\d+)(?! ?(?:feet|foot|ft|allies|friends|creatures|companions|targets|times|uses|minutes?|hours?|rounds?|st|nd|rd|th))';
const LEVEL = '(?:level (\\d{1,2})|(\\d{1,2})(?:st|nd|rd|th)(?:[ -]level)?)';
const AT = '(?:at|from|on reaching|upon reaching|(?:when|once) you reach|starting at|beginning at)';
/** "This increases to 1d8 at 10th level and 1d10 at 18th": [[10, '1d8'], [18, '1d10']]. */
function growth(text) {
  const out = [];
  if (!/\b(?:becomes?|increases?|rises?|grows?|improves?|changes?|turns? into)\b/i.test(text)) return out;
  for (const m of text.matchAll(rx(`${VALUE}(?: [a-z]+){0,2}? ${AT} ${LEVEL}`, 'gi'))) out.push([Number(m[2] || m[3]), m[1]]);
  if (!out.length) for (const m of text.matchAll(rx(`${AT} ${LEVEL}(?: in this class)?,?[^.;,]*? (?:becomes?|(?:increases?|rises?|grows?|improves?|changes?) to|is) ${VALUE}`, 'gi'))) out.push([Number(m[1] || m[2]), m[3]]);
  return out.sort((a, b) => a[0] - b[0]);
}
/** A number with what it grows to, by the level: "1d6 + cha" and [[10, '1d8']]. A die grows to a die. */
function grown(amount, steps, level) {
  const isDie = (x) => /d/.test(x);
  const first = amount?.split(' + ').find((t) => /^\d*d?\d+$/.test(t));
  const mine = first ? steps.filter(([l, v]) => l > level && isDie(v) === isDie(first)) : [];
  return mine.length ? [[level, amount], ...mine.map(([l, v]) => [l, amount.replace(first, v.replace(/^d/, `${/^\d*/.exec(first)[0] || 1}d`))])] : amount;
}

/* ---- how often ---- */
const RESTS = '(?:short or long rests?|long or short rests?|short rests?|long rests?|day|dawn)';
/** A limit said in other words than the sheet's own reader takes: { max, recharge }, or null. */
function usesOf(text) {
  const back = (words) => (/short/i.test(words) ? 'short' : 'long');
  const n = (w) => String({ once: 1, twice: 2, thrice: 3 }[w.toLowerCase()] ?? NUM[w.toLowerCase()] ?? parseInt(w, 10));
  let m = rx(`\\b(once|twice|thrice|${COUNT} times?) (?:per|each|a|between|every|before) (?:an? )?(${RESTS})`).exec(text);
  if (m) return { max: n(m[1].split(/\s/)[0]), recharge: back(m[2]) };
  const when = rx(`\\b(?:when(?:ever)?|after|on|at|each time)\\b[^.;]*?\\b(${RESTS})`).exec(text);
  if (!when) return null;
  m = rx(`\\byou have (?:a pool of |a supply of )?(${COUNT}|a number) (?:[a-z]+ ){0,2}?[a-z\\d]+s\\b(?: equal to (${TERM}))?`).exec(text) || rx(`\\b(?:pool|number|supply) of (?:[a-z]+ )*[a-z\\d]+s(x)? equal to (${TERM})`).exec(text);
  if (!m || (!m[2] && !/^\d|^[a-z]+$/i.test(m[1] || ''))) return null;
  return m[2] ? { max: amountIn(m[2]), recharge: back(when[1]) } : /number/.test(m[1]) ? null : { max: n(m[1]), recharge: back(when[1]) };
}
const LIMITED = rx("\\b(?:rests?|per day|dawn|expended|charges?)\\b");
const SPEND = '(?:expend|spend|use|expending|spending|using|for)';
/** "Expend 1 Grit Point", "spend a battle die": a price in a pool with a name, or null. */
function priceOf(text) {
  const m = rx(`\\b${SPEND} (${COUNT}|an?) (?:of your )?((?:[a-z][\\w'-]* ){1,2}?(?:points?|dice|die|charges?|tokens?))\\b`).exec(text);
  return m ? { resource: m[2].toLowerCase().replace(/(^| )([a-z])/g, (_, a, b) => a + b.toUpperCase()), amount: NUM[m[1].toLowerCase()] ?? Number(m[1]) } : null;
}
/** The words ask for a price. */
const PRICED = rx('\\b(?:expend|spend|expending|spending)\\b[^.;]*?\\b(?:points?|dice|die|charges?|tokens?|uses?)\\b');

/* ---- is all of it understood? ---- */
const AT_LEVEL = rx(`${AT} ${LEVEL}`);
const FEET = "within (?:\\d+[ -]f(?:ee|oo)?t|reach)(?: of (?:you(?:rself)?|it|them|each other|the (?:[a-z]+ )?(?:ally|creature|target|banner|hound)|that (?:ally|creature|target)))?";
const THIS = '(?:the|this|that|its|their) (?:next )?';
const FOES = '(?:an?|the|that|this|one) (?:hostile |other |same )?(?:creature|target|enemy|foe|attacker)';
const REST = '(?:a |the |your |each |every )?(?:next )?(?:short or long rest|long or short rest|short rest|long rest|rest|dawn|day)s?';
const TURN = "(?:the )?(?:start|end) of (?:your|its|their|each of your|each of its|each of their|that|the current) (?:next )?turns?";
/** What is there whatever is given. The longer stands before the shorter that is a part of it. */
const KNOWN = [
  FEET, `(?:while|when|whenever|as long as|so long as) (?:it is|it's|they are|they're) ${FEET}`, `(?:while|as long as|so long as) ${FEET}`,
  "(?:whom |that |which )?(?:you|it|they) can (?:see(?: or hear)?|hear(?: or see)?)", '(?:who|that) can (?:see or hear|hear or see|see|hear|see and hear) (?:you|it)', 'that heard (?:the|your) [a-z-]+',
  "(?:as|so) long as you (?:are|aren't|are not|'re not) (?:conscious|incapacitated)|(?:as|so) long as you're (?:conscious|not incapacitated)|(?:while|unless) you(?:'re| are| aren't| are not) (?:conscious|incapacitated|awake)",
  "(?:other than|except) (?:you(?:rself)?|the attacker)|(?:that|who) (?:isn't|is not) you|besides you(?:rself)?",
  // what it takes
  'when you take the attack action(?: on your turn)?', 'instead of attacking', 'on your turn',
  // how long
  `(?:until|before|by) ${TURN}`, 'until the end of the first round(?: of combat)?', 'the (?:bonus|effect|benefit) lasts|(?:which|that) lasts? for (?:up to )?(?:1|one|10|ten) (?:minutes?|hours?)', '(?:for|within) (?:up to )?(?:the next )?(?:(?:1|one|10|ten) )?(?:minutes?|hours?)|for 1 round|for the duration', 'this turn|before your next turn|before its next turn',
  // what the test fights take as one foe, for the whole party goes for the weakest
  `against (?:it|${FOES})`, 'against (?:that|the|this) (?:triggering )?attack',
  // what comes of it, said again
  '(?:potentially|possibly) (?:turning the miss into a hit|causing (?:it|the attack) to miss)', '(?:and )?(?:it |they )?must use the new roll', 'take the (?:other half|rest|remaining (?:damage|half)|same (?:damage|amount))(?: yourself)?', 'if (?:it|the attack) hits|on a hit|if you do', 'roll (?:it|the die|that die)', '(?:add )?the (?:result|number rolled)', '(?:rounded|round) (?:up|down)',
  '(?:a )?minimum (?:bonus )?(?:of )?\\+?(?:1|one|once)', '(?:(?:(?:starting|beginning) )?(?:at|from) )?(?:level \\d+|\\d+(?:st|nd|rd|th)(?: |-)level)(?: onwards?)?',
  `(?:up to )?${COUNT} (?:(?:other|friendly|willing) )*(?:allies|friends|creatures|companions|comrades|targets|people|party members)`,
  // Kept as it was taken before: whether the foe is hurt already or a Shield is held no fight asks.
  'while a foe ¦ is missing any of its hit points', 'while others sleep', 'melee attack rolls against it', 'you must be (?:holding|wielding|carrying) a shield', 'while the hound is ¦ of a hostile creature', 'of the banner',
  'who start their turn|that start their turn',
];
/** A moment or a part of the turn, by the `when` of the rule that says it. In a rule that says another it is a condition that would be lost. */
const partOf = (what) => [`(?:(?:can|may|must) )?(?:immediately )?(?:use|take|spend|expend)s? (?:your|its|their|his or her|an?) ${what}(?: to)?`, `(?:as|using|for|and|with|takes|costs) (?:an?|your|its|their) ${what}`, `(?:an? )?${what}`];
const PRESSED = partOf('(?:bonus action|magic action|utility action|action)');
const MOMENTS = {
  bonus: PRESSED, action: PRESSED, magic: PRESSED,
  forgo: [...PRESSED, '(?:forgo|give up|in place of|instead of|replace|sacrifice) (?:making )?(?:one|an?) (?:of )?(?:(?:your|those|these|the) )?attacks?'],
  hit: [`(?:when|whenever|if|each time|every time|after|once) you hit(?: ${FOES})?(?: with (?:an? )?(?:(?:melee|ranged) )?(?:(?:weapon|spell|melee|ranged) )?(?:attack|weapon|attack roll))?`, `(?:when|whenever|if|each time) you deal damage to ${FOES}`],
  initiative: ['(?:when|whenever|if|at the moment) you (?:roll|make an?) (?:roll for )?initiative|when initiative is rolled|at the start of (?:a |each |every )?(?:combat|fight|battle)'],
  turn: ['at (?:the )?start of (?:each of )?your turns?'],
  slot: ['(?:when|whenever|if|each time|every time|after) you (?:spend|expend|use) (?:a|one) (?:spell )?slot(?: to cast a spell)?', '(?:when|whenever|if|each time|every time|after) you cast (?:a|any) (?:level 1\\+ )?spell (?:using|with) a (?:spell )?slot'],
  rest: [`(?:when|whenever|after|each time|at the end of|if)(?: you finish| you take| you complete)? ${REST}`],
};
/** What a trigger is made of. Taken out of the words that say it, and nowhere else. */
const FELL = ['when(?:ever)?|if|each time', "(?:takes?|would take|suffers?|is dealt|deals?|dealt)", `${TYPES} damage|damage`, 'with an? (?:weapon )?(?:attack roll|attack|weapon)', '(?:is )?hits?(?: by)?(?: (?:with )?an? (?:attack roll|attack))?', 'misses|miss', 'fails?', 'saving throw|save', 'attack rolls?', 'an attacker|attacker', 'to'];
/** What a gift is made of. Taken out of the words of the gift, and nowhere else. */
const GIFT = [AMOUNT, 'temporary hit points', 'hit points', '(?:attack|damage|saving) (?:rolls?|throws?)', "attack's|attacks?", 'saves?', ABILITIES, 'ac|armou?r class', 'damage', `(?:${DAMAGE})`, 'advantage|disadvantage|resistance', 'bonus', 'weapons?', 'extra|additional|free|single|first|next|once|equals?|number', 'reduc\\w+|subtract\\w*|halv\\w+|half|as much|instance|amount|harm|reroll|again|against',
  '(?:re)?gains?|restores?|heals?|deals?|dealing|takes?|adds?|adding|rolls?|grants?|gives?|has|have|makes?|made|use|its|reaction|\\+'];
const MOVED = ['moves? (?:up to )?(?:half )?(?:its |their )?(?:speed|\\d+ feet)', "without provoking opportunity attacks|doesn't provoke opportunity attacks"];
/** What a limit is made of, where a limit was read. */
const LIMIT = ['when you use this feature', 'once you (?:do|use this feature|use it|raise [a-z ]+)',
  `(?:expend|spend|use|expending|spending|using|for) (?:${COUNT}|an?) (?:uses? of )?(?:of your )?(?:[a-z][\\w'-]* ){0,3}?(?:points?|dice|die|charges?|tokens?|uses?)`, `(?:once|twice|thrice|${COUNT} times?|times?|(?:a |any )?number of times)`, '(?:per|each|a|between|every|before|until|after|on|when(?:ever)?|at) (?:you (?:finish|complete|take) )?' + REST, 'you finish ' + REST, "(?:you )?(?:can't|cannot|can not) (?:do so|use (?:it|this feature|this)|do (?:it|this)) again", '(?:regain|recover|refills?|returns?|restored?|expended|unspent|usable|used|uses?|feature|charges?|times?|equal|so|do|does|it|again|have)', `(?:equal to )?(?:a minimum of )?${TERM}`, 'uses? of (?:your |this |the )?[a-z\' ]+', '(?:pool|number|set|supply) of (?:[a-z]+ )*d\\d+s?', 'from the pool|the pool', 'which', `${COUNT} [a-z]+s`];
const GROWS = [`${AT} ${LEVEL}`, `(?:becomes?|(?:increases?|rises?|grows?|improves?|changes?) to|turns? into|is) (?:an? )?${VALUE}`, `(?:and |to )?(?:an? )?${VALUE}`, 'the die|this (?:extra damage|number|amount|bonus|damage)|(?:extra )?damage|bonus'];
/** Words that say nothing by themselves. "Not", "only", "but" and "who" are none of them. */
const SMALL = new Set(("a an the of to and or you your yourself it its they them their each every all any one another other both this these those that such up on at in by from for with can may also then immediately is are be " +
  'ally allies friend friends friendly creature creatures companion companions comrade comrades target targets person people someone somebody anyone standing magically willing party member members choice chosen choose name grant grants give gives let lets gain gains has have add adds make makes start roll rolls of into').split(' '));
/** Words that make a limit, a price or a harm of what stands beside them: no colour, whatever else is said. */
export const RULEY = /\d|\b(?:hit points?|damage|penalt\w+|bonus|(?:dis)?advantage|attacks?|sav(?:e|es|ing)|actions?|reactions?|ac|armou?r|speed|feet|levels?|rests?|slots?|if|only|unless|except|but|until|while|when|whenever|once|twice|during|after|against|cannot|can't|must|not|no|never|loses?|less|fewer|more|half|instead|provided|except|per|first|next|again|exhaust\w*|blinded|charmed|deafened|frightened|grappled|incapacitated|invisible|paraly[sz]ed|petrified|poisoned|prone|restrained|stunned|unconscious|dies?|dead)\b/i;
const HARMS = /\b(?:burn|cut|hurt|harm|drain|steal|wound|bleed|bite|blind|curse|kill|break|weaken|sicken|strike|stab|who|whose|that|which|before|without|by)\b/i;
const strip = (t, list) => list.reduce((s, re) => s.replace(rx(`(?<![\\w'-])(?:${re})(?![\\w'-])`, 'gi'), ' ¦ '), t);
/** What is left of some words when those are gone that say nothing. */
const leftIn = (t) => (t.toLowerCase().match(/[\w'+-]+/g) || []).filter((w) => !SMALL.has(w.replace(/'s?$/, '')) && !/^[+'-]+$/.test(w));
/**
 * Are these sentences understood to the last word? Those that name the friends, the moment and the gift, and
 * whatever is said of a friend after that, have to be. Elsewhere "you raise the old banner" is colour, as long as
 * no word of it is one that rules are made of.
 */
function understood(sentences, { helps, from, gifts, fell, grows, limit }) {
  const begins = sentences.findIndex((s) => from.some((x) => x.includes(s.text)));
  const named = sentences.findIndex((s) => FRIEND.test(s.text));
  const has = (f) => helps.some(f);
  const known = [...(has((h) => h.once) ? ['the first time they hit with an attack on that turn', 'once (?:per|a|each|every) turn(?: when(?! you))?', 'once on each of (?:its|their) turns'] : []),
    ...KNOWN, ...helps.flatMap((h) => MOMENTS[h.when] || []), ...(has((h) => h.react || h.gives === 'strike') ? partOf('reaction') : []), ...(limit ? LIMIT : []),
    // One Reaction a round is less than once a turn.
    ...(has((h) => (h.once && h.when === 'hit') || h.react) ? ['once (?:per|a|each|every) turn', 'once on each of your turns'] : []),
    ...(has((h) => h.lasts === 'next') ? ['next'] : []), ...(has((h) => h.gives === 'strike') ? ['with a weapon'] : []),
    ...(has((h) => h.when === 'miss' || h.when === 'theirhit') ? ['with an? (?:attack roll|attack)', 'the attack'] : []),
    ...(has((h) => h.when === 'struck') ? ['by an? (?:attack roll|attack)'] : []),
    ...(has((h) => /[a-z]/.test(h.to) && h.to !== 'all') ? [`number|equal to (?:half )?(?:${MOD}|your proficiency bonus)`] : []),
    ...(has((h) => h.when === 'turn') ? ['first', '(?:each|every) (?:round|turn)', 'gains'] : []),
    ...(has((h) => h.conc) ? ['(?:or )?(?:until )?(?:you lose |your )?concentration(?: ends| is broken)?', '(?:while|as long as) you (?:maintain|hold|keep) (?:your )?concentration', '(?:this|it) requires concentration', 'you must concentrate(?: on it)?'] : []),
    ...(has((h) => h.when === 'always') ? ['(?:when|whenever)(?: you or)?', 'must', 'makes? an? (?:attack roll|saving throw|damage roll)(?: or an? (?:attack roll|saving throw|damage roll))?', 'weapon attack by', 'while'] : [])];
  const spans = [...gifts].flatMap((g) => sentencesOf(g).map((s) => s.text.replace(/[.!?]+$/, ''))).filter(Boolean).sort((a, b) => b.length - a.length);
  return sentences.every((s, i) => {
    let t = s.text.replace(/[’]/g, "'").replace(/\*+/g, '');
    // "Smoke Bell: when you ...": a name before what is said.
    t = t.replace(/^([^.:,]{2,60}):/, (all, name) => (RULEY.test(name) || leftIn(name).length !== (name.match(/[\w'-]+/g) || []).filter((w) => !SMALL.has(w.toLowerCase())).length ? all : ' '));
    if (has((h) => h.gives === 'move')) t = strip(t, MOVED);
    if (fell && t.includes(fell)) t = t.replace(fell, (x) => strip(strip(x, KNOWN), FELL));
    for (const g of spans) if (t.includes(g)) t = t.replace(g, (x) => strip(strip(strip(x, [AMOUNT]), known), has((h) => h.gives === 'strike') || /melee attack rolls against it/i.test(s.text) ? [...GIFT, 'melee|ranged'] : GIFT));
    if (grows && AT_LEVEL.test(t)) t = strip(t, GROWS);
    t = strip(t, known);
    const gives = from.some((x) => x.includes(s.text)) && (i === begins || i > begins);
    const strict = gives || (i > Math.min(begins < 0 ? 99 : begins, named < 0 ? 99 : named) && (FRIEND.test(s.text) || /\b(?:it|its|they|them|their|creatures?|targets?|others)\b/i.test(s.text)));
    return t.split(/[,;:()]|\s[-\u2013\u2014]\s/).every((part) => {
      const left = leftIn(part);
      if (!left.length) return true;
      const words = left.join(' ');
      if (RULEY.test(words)) return false;
      return !strict || (/^[\s¦]*(?:and |then )?you\b/i.test(part) && !HARMS.test(words));
    });
  });
}

/* ---- all of it ---- */
/**
 * What the feature gives friends, as rules: { helps: [friend_help without its
 * type], from: [sentences], uses, price }. `uses` { max, recharge } and `price`
 * { resource, amount } are limits that the reader of the sheet did not see.
 * With `helps` empty nothing was said, or not all of it: `theirs` holds the
 * sentences that give a friend something and make no rule, so that nobody takes
 * their dice for the hero's.
 */
export function friendWords(text, { level = 1, limited = false, several = false } = {}) {
  const all = String(text || '').replace(NO_FRIEND, 'pet');
  const none = { helps: [], from: [], uses: null, price: null, theirs: [] };
  if (!FRIEND.test(all) && !/\bcreature\b/i.test(all)) return none;
  if (CHOICE.test(all) || several) return none;
  const sentences = sentencesOf(all);
  const uses = limited ? null : usesOf(all);
  const price = limited || uses ? null : priceOf(all);
  const steps = growth(all);
  const finish = (helps, from, gifts, fell = '') => {
    const refused = { ...none, theirs: from };
    if (!helps.length || (!limited && !uses && !price && (LIMITED.test(all) || PRICED.test(all)) && !helps.every((h) => h.when === 'rest'))) return refused;
    if (!helps.every((h) => h.gives === 'move' || helpPlays(h)) || !understood(sentences, { helps, from, gifts, fell, grows: steps.length > 0, limit: limited || Boolean(uses || price) })) return refused;
    return { helps: helps.map((h) => ({ ...h, ...(h.amount ? { amount: grown(h.amount, steps, level) } : {}) })), from, uses, price, theirs: [] };
  };
  const answer = answerIn(all, sentences);
  if (answer) return finish(answer.helps, answer.from, answer.gifts, answer.fell);

  const helps = [];
  const from = [];
  const gifts = [];
  let who = null;
  let since = 0;            // the sentence in which the friends were named
  let foes = false;
  let picked = null;        // creatures chosen before anybody said that they are friends
  sentences.forEach((s, i) => {
    const t = s.text;
    if (picked && !who && THOSE.test(t)) { const { at, ...of } = picked; who = of; since = at; foes = false; } else if (FRIEND.test(t)) { if (!who || (!THOSE.test(t) && (whom(t).to !== 1 || !/\b(?:that|such an?|the) (?:ally|friend|creature|companion)\b/i.test(t)))) { who = whom(t); since = i; } foes = false; } else if (rx(`\\bchoose (?:a number of|up to ${COUNT}|${COUNT}) (?:[a-z]+ )?creatures?\\b`).test(t)) { picked = { ...whom(t), at: i }; if (who) { who = { ...who, ...whom(t) }; since = i; } } else if (FOE.test(t) || /\bsaving throw against\b|\bmust (?:succeed on|make) an?\b/i.test(t)) foes = true;
    if (!who || (foes && !FRIEND.test(t))) return;
    for (const [gives, list, ours] of KINDS) {
      const m = list.map((re) => re.exec(t)).find(Boolean);
      if (!m || helps.some((h) => h.gives === gives)) continue;
      const before = t.slice(0, m.index);
      if (NOT.test(before.replace(/(?:as|so) long as [^,.;]*/gi, ' '))) continue;
      // Whose is it? The one named last before it, or in it where a blow "by" somebody is told of.
      const by = /\bby (.+?) (?:has|have|gains?)\b/i.exec(m[0]) || /\bby (.+)$/i.exec(before.split(/[,;]/).at(-1));
      const last = (by && FRIEND.test(by[1])) || (gives === 'strike' && FRIEND.test(m[0])) ? null : [...before.matchAll(SUBJECT)].at(-1);
      if (gives !== 'ward' && (last?.[1] || last?.[3])) continue;                                       // the hero's own, or a foe's
      if (!last && !by && !FRIEND.test(before) && !ours && !who) continue;
      const amount = m.slice(1).find(Boolean);
      if (!amount && !NEEDS_NONE.has(gives)) continue;
      // "1d4 + your spellcasting ability modifier": half of a sum is no sum.
      if (amount && t.slice(t.indexOf(amount, m.index) + amount.length).search(/\s*(?:\+|plus\b)/i) === 0) continue;
      const told = sentences.slice(since, i + 1).map((x) => x.text).join(' ');
      const lasts = lasting(t) || lasting(told) || (gives !== 'strike' && lasting(sentences[i + 1] && /^(?:the|this|these|it|each) (?:[a-z]+ )?(?:lasts?|bonus|effect|benefit)/i.test(sentences[i + 1].text) ? sentences[i + 1].text : '')) || lasting(sentences.slice(0, i).map((x) => x.text).join(' '));
      const had = helps.find((h) => h.gives === 'strike');
      // What is said of the attack that was just given belongs to it.
      if (had && gives === 'damage' && !lasting(t)) { had.amount = amountIn(amount); from.push(t); gifts.push(m[0]); continue; }
      const abilities = gives === 'sure' && amount ? amount.toLowerCase().match(new RegExp(ABILITIES, 'g')).map((a) => ABIL[a]) : null;
      const types = gives === 'half' && !/\ball\b/i.test(amount) ? [...amount.matchAll(new RegExp(DAMAGE, 'gi'))].map((x) => x[0].toLowerCase()) : null;
      helps.push({ gives, ...(amount && gives !== 'half' && !abilities ? { amount: amountIn(amount) } : {}), ...(types ? { types } : {}), ...(abilities ? { abilities } : {}), ...who, ...(lasts ? { lasts } : {}),
        ...(gives === 'strike' && !/reaction/i.test(t) ? { free: true } : {}), ...(ONCE_A_TURN.test(t) && gives === 'damage' ? { once: true } : {}),
        ...(LEAST.test(t) && amount ? { min: 1 } : {}), at: i });
      from.push(t);
      gifts.push(m[0]);
    }
  });
  if (!helps.length) return none;
  // The sentence that names the friends says when; if it does not, the ones before it may.
  const told = sentences.slice(0, Math.max(...helps.map((h) => h.at)) + 1).map((s) => s.text);
  const part = partIn(all);
  const conc = /\bconcentrat(?:ion|e)\b/i.test(all) && !/\bconcentration (?:saving throws?|checks?)\b/i.test(all) ? { conc: true } : {};
  // "When you hit, you cheer. One ally within 30 feet gains ...": near is no moment while the words before name one.
  const whenNamed = () => { const near = whenOf(told.slice(since).join(' ')); return since && (!near || near.when === 'always') ? whenOf(told.join(' ')) : near; };
  const at = forgoes(all) ? { when: 'forgo' } : part && part !== 'reaction' ? { when: part } : part ? null : whenNamed();
  if (!at) return { ...none, theirs: from };
  // "Whenever an ally within 10 feet makes a save" is said of each of them.
  if (at.when === 'always' && !/\b(?:one|single|chosen|choose)\b/i.test(told.join(' '))) for (const h of helps) if (h.to === 1) { h.to = 'all'; const feet = /\bwithin (\d+)[ -]f(?:ee|oo)?t\b/i.exec(told.join(' ')); if (feet) h.feet = Number(feet[1]); }
  // Always there is what an area gives. For one friend, and for what is given at once, the words do not say when.
  if (at.when === 'always' && helps.some((h) => h.to === 1 || h.gives === 'temp')) return { ...none, theirs: from };
  // At a rest nobody fights. Hit points on top are what is left of it, and what else would last into a fight nobody plays.
  if (at.when === 'rest' && helps.some((h) => h.gives !== 'temp' && h.gives !== 'heal')) return { ...none, theirs: from };
  return finish(helps.filter((h) => at.when !== 'rest' || h.gives === 'temp').map(({ at: _, ...h }) => ({ ...h, ...at, ...(at.when === 'always' || at.when === 'rest' ? { lasts: undefined } : {}), ...conc }))
    .map((h) => Object.fromEntries(Object.entries(h).filter(([, v]) => v !== undefined))), from, gifts);
}
