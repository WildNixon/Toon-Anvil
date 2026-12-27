/**
 * What a feature does for the friends of a hero, read out of its words: for the
 * test fights only. The sheet stays as it is.
 *
 * It gives a rule only when the words say WHO is helped, WHAT they get, HOW MUCH
 * and WHEN. With one of the four missing there is none: "you inspire your
 * allies" is words and stays words. Nor is there one where the words say a limit
 * that nobody could read: help without its price would count for too much.
 *
 * Each rule is a `friend_help` as app/sim/friends.js plays it. What it cannot say
 * is left out, and tests/test_friend_words.py keeps the score of what it reads.
 */

import { sentencesOf } from './mapping.js';

const ABIL = { strength: 'str', dexterity: 'dex', constitution: 'con', intelligence: 'int', wisdom: 'wis', charisma: 'cha' };
const NUM = { a: 1, an: 1, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
const COUNT = '(?:one|two|three|four|five|six|seven|eight|nine|ten|\\d+)';
const MOD = 'your (?:strength|dexterity|constitution|intelligence|wisdom|charisma) modifier';
const TERM = `(?:\\+?\\d*d\\d+|\\+?\\d+(?! ?(?:feet|foot|ft))|(?:half (?:of )?|twice |(?:two|three|four|five) times )?(?:${MOD}|your proficiency bonus|your (?:[a-z-]+ )?level|the (?:level of the (?:spell )?slot|slot's level|spell's level)))`;
const AMOUNT = `(${TERM}(?: ?(?:\\+|plus) ?(?:a |an )?${TERM}){0,3})`;
const DAMAGE = 'acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder';

/** "1d8 plus your Charisma modifier" as "1d8 + cha". */
function amountIn(words) {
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
const REACT = "(?:(?:can |may )?(?:immediately )?(?:use|take|spend|expend)s? (?:its|their|his or her|a) reaction to (?:immediately )?|(?:can |may )(?:immediately )?(?:use a reaction to )?)";
const THEIR = '(?:(?:its|their|the|that|this|any|all|each|next|first|one|melee|ranged|weapon|spell|d20) )*';
const PLUS = `(?:bonus (?:of |equal to )?${AMOUNT} to|adds? ${AMOUNT} to|adding ${AMOUNT} to|(?:add|adds|subtracts?) (?:the number rolled|it) to|${AMOUNT} bonus to|bonus equal to ${AMOUNT} to)`;
const plus = (roll) => [rx(`${PLUS} ${THEIR}${roll}`), rx(`bonus to ${THEIR}${roll}(?: [a-z]+){0,3}? equal to ${AMOUNT}`)];
// `kind`, what says it, and whether only somebody of ours can be meant by it, whatever they are called.
const KINDS = [
  ['strike', [rx(`${REACT}(?:make|makes|take) (?:one |a |an |a single )(?:(?:melee|ranged|weapon|extra|additional|or|opportunity) )*attack\\b(?! roll)`), rx('\\b(?:grants?|gives?|gains?) [^.;,]*?\\b(?:an?|one) (?:additional|extra|free) (?:(?:melee|ranged|weapon) )*attack\\b(?! roll)')]],
  ['temp', [rx(`${AMOUNT} temporary hit points`), rx(`temporary hit points equal to ${AMOUNT}`)], true],
  ['heal', [rx(`(?:regains?|restores?|heals?)(?: a number of)? hit points equal to ${AMOUNT}`), rx(`(?:regains?|restores?|heals?(?: for)?) ${AMOUNT} hit points`)], true],
  ['edge', [rx(`(?<!dis)advantage on ${THEIR}attack rolls?\\b(?! (?:made )?against (?:you|creatures (?:that|who)))\\b`), rx("\\battack rolls?\\b[^.;]*?\\bby\\b[^.;]*? (?:has|have|gains?) advantage\\b")]],
  ['hit', [...plus('attack rolls?\\b'), rx(`\\battack roll\\b[^.;]*?, (?:it|they|that creature|the creature) (?:can )?(?:adds?|rolls?) (?:an? )?${AMOUNT}(?: and adds? it)? to (?:the|that|its|their) roll`), rx(`next attack roll [^.]*?gains an? ${AMOUNT} bonus`), rx(`\\battacks?\\b[^.;,]*? gains? a bonus (?:of|equal to) ${AMOUNT}`)]],
  ['damage', [rx(`(?:deals?|dealing) (?:an )?(?:extra|additional) ${AMOUNT}(?: (?:${DAMAGE}))? damage`), ...plus('(?:attack and )?damage(?: rolls?)?\\b')]],
  ['ac', plus('(?:ac|armou?r class)\\b'), true],
  ['sure', [rx(`(?<!dis)advantage on ${THEIR}(?:attack rolls?,? and )?(?:saving throws?|saves?)\\b(?! (?:against|to avoid|to resist|made to))`)], true],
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
  if (/\b(?:when(?:ever)?|if|each time|every time|after) you (?:hit|deal damage)\b/i.test(t)) return { when: 'hit', ...(once ? { oncePerTurn: true } : { oncePerTurn: false }) };
  if (/\bat the start of (?:each of )?your turns?\b|\b(?:first|one) attack\b[^.;]*\b(?:each|every|per) (?:round|turn)\b/i.test(t)) return { when: 'turn' };
  // "Whenever an ally in it makes a save": that is always. Any other "when" is a thing nobody here can place.
  const rest = t.replace(/\bwhile\b[^.,]*/gi, ' ').replace(rx(`\\bwhen(?:ever)? (?:you or )?[^,.;]*?\\b(?:must )?(?:makes?|rolls?) (?:an? )?${THEIR}(?:attack rolls?|damage rolls?|saving throws?)`, 'gi'), ' in the aura within ');
  if (/\b(?:when|whenever|if|after|once|until|unless|each time|for (?:\d+|one|ten|the) (?:rounds?|minutes?|hours?|duration))\b/i.test(rest)) return null;
  return /\b(?:while|within(?!\s+(?:range|reach))|aura|emanation)\b/i.test(t) || rest !== t ? { when: 'always' } : null;
}

/* ---- what the hero does when something befalls a friend ---- */
const SOMEBODY = `(?:(?:(?:an?|one|any|one of|any of|your|the|that|another) ){0,2}(?:${FRIEND.source.slice(2, -2)})|an? (?:creature|target|person)(?! (?:hits|attacks|you hit)))`;
const FALLS = [
  ['hurt', rx(`\\b(?:when(?:ever)?|if|each time) ${SOMEBODY}[^,.;]*? (?:takes?|would take|suffers?|is dealt) (?:[a-z]+ )?damage`)],
  ['hurt', rx(`\\b(?:when(?:ever)?|if|each time) [^,.;]*?(?:deals?|dealt) (?:[a-z]+ )?damage to ${SOMEBODY}`)],
  ['struck', rx(`\\b(?:when(?:ever)?|if|each time) (?!${SOMEBODY})[^,.;]*?\\bhits ${SOMEBODY}|\\b(?:when(?:ever)?|if|each time) ${SOMEBODY}[^,.;]*? is hit\\b`)],
  ['miss', rx(`\\b(?:when(?:ever)?|if|each time) ${SOMEBODY}[^,.;]*? miss(?:es)?\\b`)],
  ['theirhit', rx(`\\b(?:when(?:ever)?|if|each time) ${SOMEBODY}[^,.;]*? (?<!\\b(?:is|are|been) )hits?\\b`)],
  ['failed', rx(`\\b(?:when(?:ever)?|if|each time) ${SOMEBODY}[^,.;]*? fails? (?:an?|its|their|the) [^,.;]*?(?:saving throw|save)\\b`)],
];
const DIE = `(?:rolls?|adds?|adding|gains?) (?:an? |one )?${AMOUNT}\\b`;
const ANSWERS = {
  hurt: [['less', rx(`\\breduc\\w+ (?:the|that|this) (?:[a-z]+ )?(?:damage|amount|harm)[^.;]*? by ${AMOUNT}`)], ['less', rx('\\b(?:halv(?:e|es|ing) (?:the|that|this)|half (?:of )?(?:the|that|this|as much)) (?:[a-z]+ )?damage\\b')],
    ['less', rx('\\b(?:gives?|grants?|gains?|has) (?:[^.;]{0,30}? )?resistance (?:to|against) (?:that|the|this)\\b')]],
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
    const after = said.slice(re.exec(said).index);
    for (const [gives, how] of ANSWERS[when]) {
      const m = how.exec(after);
      const die = !m && gives === 'damage' && poolDie(all) && /\badd (?:the result|it|the number rolled)[^.;]*\bdamage\b/i.test(after) ? poolDie(all) : null;
      if (!m && !die) continue;
      const amount = die || m.slice(1).find(Boolean);
      const react = partIn(after) === 'reaction';
      return { helps: [{ gives, when, ...(amount ? { amount: amountIn(amount) } : {}), to: 1, ...(react ? { react: true } : {}), ...(gives === 'less' && /\btake the (?:other half|rest|remaining|same)\b/i.test(after) ? { mine: true } : {}) }], from: [sentences[at].text, after] };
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

/* ---- all of it ---- */
/**
 * What the feature gives friends, as rules: { helps: [friend_help without its
 * type], from: [sentences], uses, price }. `uses` { max, recharge } and `price`
 * { resource, amount } are limits that the reader of the sheet did not see.
 * With `helps` empty nothing was said, or not all of it.
 */
export function friendWords(text, { level = 1, limited = false, several = false } = {}) {
  const all = String(text || '').replace(NO_FRIEND, 'pet');
  const none = { helps: [], from: [], uses: null, price: null };
  if (!FRIEND.test(all) && !/\bcreature\b/i.test(all)) return none;
  if (CHOICE.test(all) || several) return none;
  const sentences = sentencesOf(all);
  const uses = limited ? null : usesOf(all);
  const price = limited || uses ? null : priceOf(all);
  const steps = growth(all);
  const finish = (helps, from) => {
    if (!helps.length || (!limited && !uses && !price && (LIMITED.test(all) || PRICED.test(all)) && !helps.every((h) => h.when === 'rest'))) return none;
    return { helps: helps.map((h) => ({ ...h, ...(h.amount ? { amount: grown(h.amount, steps, level) } : {}) })), from, uses, price };
  };
  const answer = answerIn(all, sentences);
  if (answer) return finish(answer.helps, answer.from);

  const helps = [];
  const from = [];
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
      const lasts = lasting(t) || lasting(told) || (gives !== 'strike' && lasting(sentences[i + 1] && /^(?:the|this|these|it|each) (?:[a-z]+ )?(?:lasts?|bonus|effect|benefit)/i.test(sentences[i + 1].text) ? sentences[i + 1].text : ''));
      const had = helps.find((h) => h.gives === 'strike');
      // What is said of the attack that was just given belongs to it.
      if (had && gives === 'damage' && !lasting(t)) { had.amount = amountIn(amount); from.push(t); continue; }
      const types = gives === 'half' && !/\ball\b/i.test(amount) ? [...amount.matchAll(new RegExp(DAMAGE, 'gi'))].map((x) => x[0].toLowerCase()) : null;
      helps.push({ gives, ...(amount && gives !== 'half' ? { amount: amountIn(amount) } : {}), ...(types ? { types } : {}), ...who, ...(lasts ? { lasts } : {}),
        ...(gives === 'strike' && !/reaction/i.test(t) ? { free: true } : {}), ...(/\bfirst time (?:they|it|each)\b|\bonce (?:per|on each of (?:its|their)|a) turns?\b/i.test(t) && gives === 'damage' ? { once: true } : {}),
        ...(rx('minimum (?:bonus )?(?:of )?\\+?(?:1|one)\\b').test(t) && amount ? { min: 1 } : {}), at: i });
      from.push(t);
    }
  });
  if (!helps.length) return none;
  // The sentence that names the friends says when; if it does not, the ones before it may.
  const told = sentences.slice(0, Math.max(...helps.map((h) => h.at)) + 1).map((s) => s.text);
  const part = partIn(all);
  const conc = /\bconcentrat(?:ion|e)\b/i.test(all) && !/\bconcentration (?:saving throws?|checks?)\b/i.test(all) ? { conc: true } : {};
  const at = forgoes(all) ? { when: 'forgo' } : part && part !== 'reaction' ? { when: part } : part ? null : whenOf(told.slice(since).join(' ')) || (since ? whenOf(told.join(' ')) : null);
  if (!at) return none;
  // "Whenever an ally within 10 feet makes a save" is said of each of them.
  if (at.when === 'always' && !/\b(?:one|single|chosen|choose)\b/i.test(told.join(' '))) for (const h of helps) if (h.to === 1) { h.to = 'all'; const feet = /\bwithin (\d+)[ -]f(?:ee|oo)?t\b/i.exec(told.join(' ')); if (feet) h.feet = Number(feet[1]); }
  // At a rest nobody fights. Hit points on top are what is left of it.
  return finish(helps.filter((h) => at.when !== 'rest' || h.gives === 'temp').map(({ at: _, ...h }) => ({ ...h, ...at, ...(at.when === 'always' || at.when === 'rest' ? { lasts: undefined } : {}), ...conc }))
    .map((h) => Object.fromEntries(Object.entries(h).filter(([, v]) => v !== undefined))), from);
}
