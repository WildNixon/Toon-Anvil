/**
 * Where in a sentence a gift stands, and whose it is: for ask-check.js, which holds
 * what a model proposes against the words of a power.
 *
 *   giftIn(about, sentence)  the clauses of a sentence that give it, cut out of what stands
 *                         beside them: { text, clause, mains, leads, others }
 *   isTheHeros(clause)    "your raven gains" and "a creature you touch regains" are not
 *   tiedTo(kind, gift)    the words that tie a gift to a place, a foe or a weapon, or null
 *   laterThan(...)        the later level at which the words give it
 *
 * There is no list of all places, foes and weapons. So it goes the other way round: the
 * words that may follow a gift are known, and any other after "in", "from", "with" or
 * "to" is a limit. It takes folded words (small letters, straight quotes).
 *
 * Pure functions, no DOM.
 */

import { ABILITIES, ABILITY_NAMES, CONDITIONS, SKILLS } from '../core/rules2024.js';
import { DAMAGE } from './effects.js';
import { withoutOpeners } from './mapping.js';

const VERB = "(?:gains?|ha(?:ve|s)|gets?|adds?|is|are|becomes?|takes?|receives?|regains?|recovers?|deals?|learns?|knows?|can(?:'t|not)?|increases?|decreases?|equals?|makes?|scores?|rolls?|attacks?|uses?|counts?|treats?|may|must|do(?:es)?(?:n't)?|moves?|ignores?|grows?|casts?|(?:is|are)n't|gives?|grants?|lets?|lends?|provides?|allows?|lasts?|ends?|hits?|leaves?|carr(?:y|ies)|hears?|sees?|falls?|smells?|glows?|suffers?|drops?|makes?|turns?|feels?|needs?|require|breathe|sleep|loses?)";
const SOMEBODY = `(?:you|it|they|he|she|this|that|these|those|nothing|nobody|only \\w+|magic|(?:your|its|their|his|her|an?|the|one|each|every|any|all|another|no|some|up to \\w+)(?: [\\w'-]+){1,6}?|(?:\\w+ )?(?:enem(?:y|ies)|foes?|creatures?|all(?:y|ies)|friends?|others|undead))(?:'(?:re|ve))?`;
const LEVEL = '(?:\\d{1,2}(?:st|nd|rd|th)[ -]level|level \\d{1,2})';
const BEGINS = new RegExp(`^(?:then |also )?(?:${SOMEBODY}(?: \\w+ly| also| now| then)* ${VERB}\\b|you're\\b|you've\\b|(?:when(?:ever)?|if|while|once|as long as|until|unless|after|before)\\b|(?:starting |beginning )?(?:at|from) ${LEVEL})`);
const HAS_VERB = new RegExp(`\\b${VERB}\\b|\\w'(?:re|ve)\\b`);

/** The clauses of a sentence: "you gain X, and a friend gains Y" is two. What stands before a comma belongs to what follows it. */
export function clausesOf(said) {
  const out = [];
  let from = 0;
  for (const m of said.matchAll(/[;:]\s+|,?\s(?:and|but|so|yet)\s/g)) {
    const next = said.slice(m.index + m[0].length);
    const sofar = said.slice(from, m.index);
    // "Your allies and you have" is one.
    if (!HAS_VERB.test(sofar.replace(/^[^,]*, /, '')) || !(/^[;:]/.test(m[0]) || BEGINS.test(next))) continue;
    out.push(sofar);
    from = m.index + m[0].length;
  }
  return [...out, said.slice(from)].map((s) => s.trim().replace(/[.\s]+$/, '')).filter(Boolean);
}

const HEAD = "(?:also )?(?:(?:an?|the|your) )?(?:[+-]\\d+ |(?:\\w+ )?bonus (?:to|equal)|resistances? |immun|vulnerab|advantage |disadvantage |proficien|expertise|(?:fly|swim|climb|burrow|walk)(?:m?ing)? speed|darkvision|(?:add|gain|have|learn|get|deal|take|increase|regain|become|know|reduce|ignore|cast|use|make|roll|treat|can(?:'t|not)?)s? )";
const CUT = new RegExp(`,? (?:and|but) (?=${HEAD})|, (?=${HEAD})`);
/** "resistance to cold and immunity to poison": one after the other. */
const giftsOf = (clause) => clause.split(CUT);

const LIMITS = /^(?:when(?:ever)?|if|while|once|as long as|so long as|until|unless|during|after|before|within|in|on|at|near|under\w*|inside|outside|beside|against|between|every|each|fighting|standing)\b/;
const NO_PLACE = /^(?:on a (?:critical )?hit|on (?:each of )?your turns?|at all times|at will|in (?:return|exchange|general|time|turn|this way|the same way|your \w+)|under (?:the|its|your) \w+|at (?:this|that) (?:point|moment)|each time you (?:hit|make|roll))\b/;
/** How the hero came by a gift. Whatever else stands before its comma ("bearing the lamp", "in a forest") is when it holds. */
const BY_WAY_OF = /^(?:as (?!long)|thanks|because|since|through|by|with|from|like|also|and|but|so|then|now|moreover|finally|further(?:more)?|however|similarly|likewise|additionally|in addition|even|starting|beginning|though|although|having|once per turn|only once per turn|over (?:the|your) (?:years|time)|(?:instead|normally|naturally|therefore|thus)\b)/;
/** What stands before the first clause and holds for it, and for those after it when it is a limit. */
const leadOf = (clause) => {
  const left = withoutOpeners(clause).replace(/^[\s,]+/, '');
  const m = /^((?:[^,]+, )+?)(?=(?:you|your|it|they|an?|the|each|every|any|one|all|another|add|this|attacks?|creatures?|allies)\b)/.exec(left);
  return m ? { lead: m[1], main: left.slice(m[1].length) } : { lead: '', main: left };
};

/** The part of a sentence that gives a gift of this kind. `about` finds its words. Null when the sentence does not. */
export function giftIn(about, said) {
  const clauses = clausesOf(said);
  const all = clauses.map((clause, i) => ({ clause, i, ...leadOf(clause) }));
  const mine = all.filter((c) => about.test(c.main));
  if (!mine.length) return null;
  const first = LIMITS.test(all[0].lead) ? all[0].lead : '';
  return {
    about,
    clause: mine.map((c) => c.clause).join('. '),
    mains: mine.map((c) => c.main),
    leads: mine.map((c) => (c.i ? first : '') + c.lead),
    text: mine.flatMap((c) => { const got = giftsOf(c.main).filter((g) => about.test(g)); return got.length ? got : [c.main]; }).join('. '),
    others: all.filter((c) => !mine.includes(c)).map((c) => c.clause),
  };
}

/* ------------------------------------------------------------------ */
/* whose it is                                                         */
/* ------------------------------------------------------------------ */

/** What a hero has or does, as the words before the verb name it. */
const HIS_OWN = /\b(?:speed|ac|armou?r class|hit points?|maximum|scores?|initiative|dc|damage|attacks?|strikes?|hits?|fists?|checks?|sav(?:es?|ing throws?)|rolls?|spells?|cantrips?|weapons?|modifier|bonus|strength|dexterity|constitution|intelligence|wisdom|charisma|skin|body|flesh|hide|scales|bones?|blood|mind|soul|spirit|training|stud(?:y|ies)|form|eyes|hands|feet|legs|wings|proficiency|jump|reach|carrying capacity|critical|range|training|experience|connection|bond|faith|magic|gift|power|feature|benefit)\b/;
const CREATURES = /\b(?:all(?:y|ies)|creatures?|targets?|companions?|familiars?|foes?|enem(?:y|ies)|beasts?|mounts?|friends?|others|undead|humanoids?|persons?|people|someone|anyone)\b/;
const TO_YOU = /\b(?:gives?|grants?|lets?|lends?|provides?|allows?|offers?|makes?|leaves?|renders?|keeps?|teach(?:es)?|protects?|earns?|affords?|confers?|bestows?|harms?|affects?|puts?)(?: \w+)? you\b|\b(?:on|to|upon) you\b/;
// Without those that are things too: "your attack rolls can score".
const SUBJECT = new RegExp(`^(.*?)(?:\\b(?:${VERB.slice(3, -1).split('|').filter((v) => !/^(?:rolls|attacks|hits|uses|moves|falls|drops|turns|casts|counts|scores|sees|ends|suffers|leaves)\?$/.test(v)).join('|')}|scores? an?|(?:falls|leaves|ends|suffers|sees|counts|moves|turns))\\b|$)`);
/** Is it the hero who gets it? `main` is a clause without what stands before its comma. */
export function isTheHeros(main) {
  // "A creature you can see regains": the hero sees, and the creature gets it.
  const s = main.replace(/^(?:then|also|additionally|and) /, '').replace(/(?<=\b(?:an?|the|each|every|any|one|all|that|up to|\w+s|ally|enemy|friend|creature) (?:[\w-]+ ){0,3})(?:that |which |who |whom )?you (?:can (?:see|hear|touch|sense)|see|touch|choose|make|summon|control|select|conjure|create|hit|mark|designate)(?= (?!with\b|against\b|on\b|at\b|to\b|by\b|using\b|(?:an?|the|your)\b))/g, (m, at, whole) => (HIS_OWN.test(whole.slice(0, at)) ? m : 'there'));
  if (/^you\b/.test(s)) return true;
  // "While X, you gain" where the comma was lost: the hero is named right before the verb.
  if (new RegExp(`(?<!\\b(?:against|near|of|to|from|on|around|behind|with|for|beside) )\\byou(?:'re|'ve| (?:\\w+ly |also |now |both |each |always |never |no longer |can |may |instead |still )*${VERB})\\b`).test(s) && !CREATURES.test(SUBJECT.exec(s)[1]) && !/^(?:your|the|an?|its?|their) (?!.*\bthat you\b)/.test(s)) return true;
  const subject = SUBJECT.exec(s)[1].trim();
  if (subject === s || !subject) return true;                       // an order ("add your ...") or a heading
  if (/\b(?:its|their|his|her)\b|\w's\b|\bagainst (?:you|your)\b/.test(subject)) return false;
  if (/\byou(?:rs)?\b/.test(subject) && HIS_OWN.test(subject)) return true;
  if (TO_YOU.test(s.slice(subject.length))) return true;
  // "Stealth checks made to pass other creatures": whom it is about is not who makes it.
  return HIS_OWN.test(subject) && !CREATURES.test(subject.split(/ (?:made|to|against|with|on|for) /)[0]);
}

/* ------------------------------------------------------------------ */
/* what it is tied to                                                  */
/* ------------------------------------------------------------------ */

const KNOWN = new Set([...`a an the your you any all every each this that these those of and or its it them such other another one two three four five six seven eight nine ten which
  ac armor armour class classes save saves saving throw throws roll rolls rolled rolling initiative attack attacks damage hit hits point points maximum minimum max speed speeds walking flying swimming climbing burrowing hover hovering
  fly swim climb burrow walk feet foot ft ability abilities score scores modifier modifiers bonus bonuses proficiency proficient skill skills check checks weapon weapons unarmed strike strikes melee ranged critical condition
  conditions type types resistance immunity advantage disadvantage base total new current half twice double equal level levels dc d20 die dice d4 d6 d8 d10 d12 action actions made make use using used are is be being have has
  normal instead extra additional also both same either effect effects source sources whatever rounded up down spellcasting character number amount increase increases gain gains using with to by in on nonmagical magical
  turn turns not natural fear charm charms being following listed exhausted blindness paralysis can deal deals dealt first`.split(/\s+/), ...DAMAGE, ...CONDITIONS.map((c) => c.toLowerCase()), ...Object.values(ABILITY_NAMES).map((n) => n.toLowerCase()), ...ABILITIES, ...Object.keys(SKILLS).flatMap((s) => s.toLowerCase().split(' '))]);
const HITS = new Set(['damage_rider', 'attack_bonus', 'damage_bonus', 'crit_range', 'extra_attacks', 'unarmed_strike']);
const TARGET = new Set(['target', 'targets', 'creature', 'creatures', 'foe', 'enemy', 'opponent', 'finesse']);
/** Kinds whose own words are names that nobody can list: skills and tools, spells. */
const NAMED = new Set(['proficiency', 'always_prepared_spells', 'choice', 'half_proficiency', 'friend_help', 'ability_set']);
const ANYWAY = /\b(?:sometimes|occasionally|rarely|briefly|temporarily|momentarily|usually|often)\b|\b(?:one|next|single|this|that) (?:\w+ )?(?:saving throws?|attack rolls?|attack|checks?|save|weapon|blade)\b(?! equal)|\bunderwater\b|\bout(?:doors|side)\b|\bindoors\b|\bevery other\b|\bfor (?:the (?:rest|remainder|next|first)|each|every)\b|\bper\b(?! turn)|\bnonmagical\b|\bnon-magical\b|\b(?:first|last) (?:turn|round)\b/;
const REASON = /,? \b(?:because|since|thanks|making|as(?! (?:long|well|if))|which|like|so)\b.*$|, (?:for|a|an|the|its?|their)\b.*$/;
const WITH = /\b(in|on|within|near|inside|outside|under\w*|beneath|beside|by|from|with|to|during|at|against|among(?:st)?|amid(?:st)?|aboard|atop|above|below|beyond|behind|through|toward|towards|over|across|around|using)\s+/g;

/** The words that tie a gift of this kind to something, as they stand there, or null. `names` are the types of damage the rule has: "poison, and cold from nonmagical attacks" ties only the cold. */
export function tiedTo(kind, gift, names = []) {
  if (kind === 'friend_help' || kind === 'always_prepared_spells') return null;
  for (const lead of gift.leads) {
    for (const part of lead.split(', ').filter(Boolean)) if (!BY_WAY_OF.test(part) && !NO_PLACE.test(part) && !new RegExp(`^${VERB}\\b|^you\\b`).test(part) && !/^(?:when(?:ever)?|if|while|once|as long as|until|unless|after|before)\b/.test(part)) return part.trim();
  }
  const text = gift.text.replace(/ as well(?: as)?\b/g, ' and').replace(/ and$/, '').replace(/\bagainst (?:your|its|their) will\b/g, '').replace(/\b(?:even|not only)\b[^,.;]*/g, '');
  const notOurs = (upTo) => {
    const last = text.slice(0, upTo).split(/\b(?:and|as well as|immunity|resistance)\b(?: to)?/).filter((t) => DAMAGE.some((d) => t.includes(d))).at(-1);
    return names.length > 0 && last !== undefined && !names.some((n) => last.includes(n));
  };
  const any = ANYWAY.exec(text);
  if (any && !(/magical/.test(any[0]) && notOurs(any.index)) && !(kind === 'hp_bonus' && /\bfor (?:each|every)\b|\bper\b/.test(any[0]))) return text.slice(any.index).trim();
  if (NAMED.has(kind)) return null;
  for (const one of text.split('. ')) {
    // What stands before the gift itself is how the hero came by it.
    const from = (/^(?:resistance|immunity|condition_immunity)$/.test(kind) ? gift.about : /\b(?:bonus|advantage|disadvantage|speed|attacks?|strikes?|hits?|damage|checks?|sav(?:e|ing)|critical|can(?:'t|not)|no longer|never|initiative|ac\b|armou?r class|hit point|swim|fly|climb|burrow)/).exec(one)?.index ?? 0;
    const region = one.slice(from).replace(REASON, '');
    if (HITS.has(kind) && /\b(?:spells?|cantrips?)\b/.test(region) && !/\bweapons?\b/.test(region)) return region.trim();
    for (const m of region.matchAll(WITH)) {
      const rest = region.slice(m.index + m[0].length);
      const phrase = rest.split(/[,.;()]|\b(?:in|on|within|near|by|from|with|to|during|at|against|and|or|that|when|while|if|until)\b/)[0].trim();
      const odd = phrase.replace(/[\w'-]+ (?=levels?\b)/g, '').split(/[^a-z0-9'+-]+/).filter(Boolean).filter((w) => !KNOWN.has(w) && !/^[+-]?\d/.test(w) && !(HITS.has(kind) && TARGET.has(w)) && !(kind === 'spell_dc' && /^spells?$/.test(w)) && !/^(?:one|an|the)-/.test(w));
      // "Resistance to cold damage from spells", "can't be frightened by dragons": whoever or whatever it comes from.
      if (odd.length || (/immunity$|^resistance$/.test(kind) && /^(?:from|by)$/.test(m[1]) && !/^(?:any|all|every|being|the \w+ condition|\w+ damage)\b/.test(phrase) && !(m[1] === 'from' && notOurs(text.indexOf(region.slice(m.index)))))) return region.slice(m.index).replace(/ (?:can be|are|is|have|has) (?:made|rolled|with|at|advantage|disadvantage)\b.*$/, '').trim();
    }
  }
  return null;
}

/* ------------------------------------------------------------------ */
/* what it says of a number                                            */
/* ------------------------------------------------------------------ */

/** "You lose", "you forget", "you know who has": the hero has it no more, or never had it. */
export const NOT_HAD = /\byou (?:\w+ly |can |may |must |also )?(?:lose|forget|forgo|give up|trade|surrender|suppress|steal|sense|detect|envy|seek|can't help|cannot help)\b|\bcan(?:'t|not) help\b|\b(?:who|whoever|whose)\b[^,.;]*$|\bno (?:skill|weapon|tool|spell|armor) but\b|\bend (?:the|any|one)\b/;
/** "Reduced by 10", "a 2 point penalty", "2 lower": a loss, and no gift. */
export const LOSS = /\b(?:reduc\w+|decreas\w+|(?:drops?|falls?|sinks?|shrinks?) (?:by|to)|lower(?:s|ed)?|penalt\w+|minus|subtract\w*|less|los(?:es?|t|ing)|worse|slower|halved)\b|(?<![\w-])-\d/;
export const GROWN = /\b(?:increases?|rises?|grows?|improves?|goes up) to\b|\bbecomes? (?:a )?(?:\+|\d)/;
const ORDER = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth', 'thirteenth', 'fourteenth', 'fifteenth', 'sixteenth', 'seventeenth', 'eighteenth', 'nineteenth', 'twentieth'];
const AT_LEVEL = new RegExp(`(?<!\\b(?:cast|slots?|spells?|spell of) )\\b(?:at|from|by|upon reaching|(?:when|once|after) you (?:reach|are|gain)|reach(?:ing)?) (?:(\\d{1,2})(?:st|nd|rd|th)[ -]level|level (\\d{1,2})|(${ORDER.join('|')})[ -]level)(?! (?:or|spell|slot))`);
export const levelIn = (said) => { const m = AT_LEVEL.exec(said); return m ? Number(m[1] || m[2]) || ORDER.indexOf(m[3]) + 1 : null; };

/** The level above `level` at which the words give what sentence `at` gives, or null. `clause` is the part of it that gives it. */
export function laterThan(level, sentences, at, clause) {
  const here = levelIn(clause);
  if (here) return here > level ? here : null;
  // "At 10th level, your frost deepens. You gain ...": the sentences before it, in the same paragraph.
  for (let i = at - 1; i >= 0 && sentences[i].para === sentences[at].para; i -= 1) {
    const said = sentences[i].said.slice(0, 60);
    const found = levelIn(said);
    if (found && AT_LEVEL.exec(said).index < 12) return found > level ? found : null;
  }
  return null;
}
