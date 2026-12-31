/**
 * What a model proposes, held against the words of the power. Nothing it says is
 * trusted: not its form, not a number, not a word, and not that a rule holds all day.
 *
 *   KINDS      the kinds of rules it may propose, with the fields it is told of: from
 *              effects.js, so a kind that is added there is offered here too
 *   wordsIn()  the words of a power, cut and counted once, for the checks below
 *   ruleFrom() one proposal → { effect, notes, uses } or { why, say }
 *
 * A number has to stand in the words, as digits or in letters, and as the same
 * sort of number: the 30 of "30 feet" is no bonus. A name has to stand there too:
 * a type of damage, an ability, a condition, an action, a rest. What a yes or no
 * decides ("once a turn", "a shield still counts") the app reads out of the words
 * itself and never asks, and so it works out the average of dice.
 *
 * Where in its sentence a gift stands, whose it is and what ties it down is read by
 * ask-place.js.
 *
 * Better one too few than one too many: a rule refused here can still be added by hand.
 *
 * Pure functions, no DOM.
 */

import { ABILITIES, ABILITY_NAMES, CONDITIONS, SKILLS, slug, spellName } from '../core/rules2024.js';
import {
  ACTION_TYPES, ANSWERS, DAMAGE, EFFECT_TYPES, HELP_GIVES, HELP_LASTS, HELP_WHEN, REACTS, SELF_GIVES, SELF_WHEN, SPEEDS, SUBSTITUTION_SCOPES, TRIGGERS,
  UNLESS_WORN, WEAPONS_FOR, effectProblems,
} from './effects.js';
import { giftIn, GROWN, isTheHeros, laterThan, levelIn, LOSS, NOT_HAD, tiedTo } from './ask-place.js';
import { plainly, sentencesOf, spellNow, toolName, withoutOpeners } from './mapping.js';

/** Why a proposal did not hold, as the screens say it. */
export const REFUSED = {
  number: 'a number that is not in the text',
  dice: 'dice that are not in the text',
  word: 'something the text does not name',
  quote: 'words that are not in the text',
  kind: 'a kind of rule the app does not have',
  shape: 'not written so that the app can use it',
  about: 'the words it rests on are about something else',
  limit: 'it holds only at times, and the rule does not say so',
  uses: 'the text names uses or a price, and the rule has none',
  choice: 'the text lets the player choose',
  not: 'the text says that it is not so',
  others: 'the text gives it to somebody else, and not to the hero',
  pool: 'it is paid from something the hero does not have',
  stance: 'it waits for a stance that is not there',
};

const no = (why, say = REFUSED[why]) => { throw Object.assign(new Error(say), { why }); };
const low = (s) => String(s ?? '').toLowerCase().trim();
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/* ------------------------------------------------------------------ */
/* the words                                                           */
/* ------------------------------------------------------------------ */

/** Straight quotes, one blank for many, no marks, no capitals. */
export const fold = (s) => plainly(s).replace(/\s+/g, ' ').trim().toLowerCase();

const ONES = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen', 'twenty'];
const MORE = { thirty: 30, forty: 40, fifty: 50, sixty: 60, hundred: 100 };
const ORDER = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth', 'thirteenth', 'fourteenth', 'fifteenth', 'sixteenth', 'seventeenth', 'eighteenth', 'nineteenth', 'twentieth'];
const NUMBER_WORD = new RegExp(`\\b(${[...ONES, ...Object.keys(MORE)].join('|')})\\b`, 'g');

/**
 * The numbers of some words, by their sort: dice, feet, level, time and dc, and
 * `plain` for what is left. `count` has the words that count besides: once, a use, twice.
 */
export function numbersIn(text) {
  let t = fold(text);
  const out = { dice: new Set(), feet: new Set(), level: new Set(), time: new Set(), dc: new Set(), plain: new Set(), count: new Set(), times: new Set() };
  const take = (re, fn) => { t = t.replace(re, (...m) => { fn(m); return ' # '; }); };
  t = t.replace(new RegExp(`\\b(${ORDER.join('|')})(?=[ -]levels?\\b)`, 'g'), (w) => `${ORDER.indexOf(w) + 1}th`);
  if (/\bby one\b/.test(t)) out.plain.add(1);
  // "one creature" is no bonus of 1. As a count it will do.
  t = t.replace(NUMBER_WORD, (w) => { const n = MORE[w] ?? ONES.indexOf(w); if (n < 2) { out.count.add(n); return w; } return String(n); });
  take(/(?<![\w])(\d{0,2}) ?d(4|6|8|10|12|20|100)s?\b/g, (m) => out.dice.add(`${m[1] || 1}d${m[2]}`));
  take(/(\d+)(?:st|nd|rd|th)\b(?:[- ]levels?)?/g, (m) => out.level.add(Number(m[1])));
  take(/\blevels? (\d+)\b/g, (m) => out.level.add(Number(m[1])));
  // "10 or 20 feet", "10 feet"
  take(/(\d+)(?: (?:or|and|to) (\d+))?(?: |-)?(?:feet|foot|ft)\b/g, (m) => { for (const n of [m[1], m[2]]) if (n) out.feet.add(Number(n)); });
  take(/(\d+)[- ](?:rounds?|minutes?|hours?|days?|weeks?)\b/g, (m) => out.time.add(Number(m[1])));
  take(/\bdc(?: of| is| equal to| =|:)? (\d+)\b/g, (m) => out.dc.add(Number(m[1])));
  for (const m of t.matchAll(/(?<![\w.])\d+(?![\w])/g)) out.plain.add(Number(m[0]));
  for (const n of out.plain) out.count.add(n);
  if (/\b(?:once|an? (?:single )?(?:use|charge|\w+ (?:point|die))|(?:use (?:it|this \w+)|do so) again|the use)\b/.test(t)) out.count.add(1);
  if (/\b(?:twice|double[sd]?|a pair)\b/.test(t)) { out.count.add(2); out.times.add(2); }
  if (/\b(?:three times|thrice|triple[sd]?)\b/.test(t)) { out.count.add(3); out.times.add(3); }
  if (/\bhal(?:f|ves?|ved)\b/.test(t)) out.times.add(2);
  return out;
}

/** The words of one power: whole, in sentences, and its numbers. */
export function wordsIn(feature) {
  const sentences = sentencesOf(plainly(feature.text)).map((s) => ({ ...s, said: fold(s.text) })).filter((s) => s.said);
  let whole = '';
  for (const s of sentences) { s.at = whole.length; whole += `${s.said} `; s.end = whole.length; }
  // A list hangs on the words before it: their limit is its limit.
  let block = 0;
  sentences.forEach((s, i) => {
    const last = sentences[i - 1];
    if (last && s.para !== last.para && !/:$/.test(last.said) && !/^(?:[\u2022\u25cf-]|\d+[.)])\s/.test(s.said)) block += 1;
    s.block = block;
  });
  whole = whole.trim();
  return { name: fold(feature.name), level: Number(feature.level) || 1, whole, sentences, numbers: numbersIn(whole), table: whole.includes('|') };
}

/** Where a quote stands: the sentences it touches, as [first, last], or null. */
export function placeOf(quote, words) {
  const q = fold(quote).replace(/^[\s"'.,;:]+|[\s"'.,;:]+$/g, '');
  if (q.length < 8 || !q.includes(' ')) return null;
  for (let at = words.whole.indexOf(q); at >= 0; at = words.whole.indexOf(q, at + 1)) {
    // Not from the middle of a word: "sure of it" is no part of "pressure of it".
    if (/\w/.test(words.whole[at - 1] || '') || /\w/.test(words.whole[at + q.length] || '')) continue;
    const hit = words.sentences.map((s, i) => [s, i]).filter(([s]) => s.at < at + q.length && s.end - 1 > at).map(([, i]) => i);
    if (hit.length) return [hit[0], hit.at(-1)];
  }
  return null;
}

/** The sentences from the first to the last, as they stand in the text. */
export function wholeOf(words, [a, b]) {
  const all = words.sentences.slice(a, b + 1).map((s) => s.text.replace(/\s+/g, ' ').trim()).join(' ').replace(/[\s.;,]+$/, '');
  return all.length > 900 ? `${all.slice(0, 900)}...` : all;
}

/* ------------------------------------------------------------------ */
/* the fields                                                          */
/* ------------------------------------------------------------------ */

const any = (...res) => (t) => res.every((re) => re.test(t));
const FREE_OF = /\b(?:bonus action|(?<!attack )\baction\b|reaction)\b/;
const ACTION = (t) => /(?<!bonus |magic |the attack |utilize )\baction\b(?! surge)/.test(t);
const BONUS = any(/\bbonus action\b/);
const MAGIC = any(/\bmagic action\b/);
/** What the words have to say for each word that a rule may hold. A test holds these to effects.js. */
export const SIGNS = {
  actionType: { action: ACTION, bonus: BONUS, reaction: any(/\breaction\b/), magic: MAGIC, utility: any(/\butili[sz]e\b|\butility\b/), free: (t) => !FREE_OF.test(t) },
  stanceAction: { bonus: BONUS, action: ACTION, magic: MAGIC, free: (t) => !FREE_OF.test(t) },
  selfGives: { temp: any(/\btemporary\b/), heal: any(/\bhit points?\b/, /\b(?:regain\w*|heal\w*|restor\w*|recover\w*)\b/) },
  selfWhen: { bonus: BONUS, action: ACTION, magic: MAGIC, hit: any(/\bhits?\b|\bstrike\b/), kill: (t) => /\b(?:0|zero) hit points\b|\bkill\w*|\bslay\w*|\bdies\b|\bdrops? (?:a|an) (?:creature|foe|enemy)\b/.test(t.replace(/\byou(?:'re| are| would)? (?:drop|fall|be|reduced)\b[^.,;]*\b(?:0|zero) hit points\b/g, ' ')),
    turn: any(/\bstart of (?:each of )?your (?:next )?turns?\b|\beach of your turns\b/), initiative: any(/\binitiative\b|\bcombat (?:begins|starts)\b|\bstart of (?:a |each |every )?combat\b/) },
  helpGives: { strike: any(/\battacks?\b/), temp: any(/\btemporary\b/), heal: any(/\bhit points?\b/, /\b(?:regain\w*|heal\w*|restor\w*|recover\w*)\b/), hit: any(/\battack rolls?\b/), edge: any(/(?<!dis)\badvantage\b/), damage: any(/\bdamage\b/),
    ac: any(/\bac\b|\barmou?r class\b/), save: any(/\bsav(?:e|es|ing)\b/), sure: any(/(?<!dis)\badvantage\b/, /\bsav(?:e|es|ing)\b/), roll: any(/\brolls?\b|\bchecks?\b/), again: any(/\breroll\w*\b|\broll\w* (?:it |the \w+ )?again\b/),
    foil: any(/\b(?:attack|roll|hit)\w*\b/), less: any(/\b(?:reduc\w*|less|prevent\w*|lower\w*|halve\w*)\b/), half: any(/\bresistan\w*|\bhalf\b/), ward: any(/\bdisadvantage\b/), move: any(/\bmoves?\b|\bspeed\b|\bmovement\b/) },
  helpWhen: { bonus: BONUS, action: ACTION, magic: MAGIC, forgo: any(/\battacks?\b/, /\b(?:forgo|replace|in place of|instead of|give up)\b/), always: any(/./), hit: any(/\bhits?\b/), turn: any(/\bstart of (?:each of )?your (?:next )?turns?\b/),
    initiative: any(/\binitiative\b|\bcombat\b/), rest: any(/\brest\b/), slot: any(/\bspell slots?\b/), healing: any(/\b(?:heal\w*|restor\w*|regain\w*)\b/), cantrip: any(/\bcantrips?\b/), hurt: any(/\bdamage\b/), struck: any(/\bhits?\b/),
    miss: any(/\bmiss\w*\b/), theirhit: any(/\bhits?\b/), failed: any(/\bfail\w*\b/) },
  helpLasts: { next: any(/\bnext\b|\bone\b/), round: any(/\brounds?\b|\bturns?\b/), fight: any(/\bminutes?\b|\bhours?\b|\bcombat\b/) },
  speedMode: { walk: any(/\bspeed\b|\bwalk\w*\b/), fly: any(/\bfl(?:y|ying|ight)\b/), climb: any(/\bclimb\w*\b/), swim: any(/\bswim\w*\b/), burrow: any(/\bburrow\w*\b/) },
  rollMode: { advantage: any(/(?<!dis)\badvantage\b|\broll\w* twice\b/), disadvantage: any(/\bdisadvantage\b/) },
  recharge: { short: any(/\bshort (?:or (?:a )?long |or an? long |and long )?rests?\b/), long: any(/\blong rests?\b|\bdawn\b|\bper day\b|\beach day\b|\ba day\b/) },
  trigger: { on_hit: any(/\b(?:hits?|strikes?|attacks?)\b|\byou deal [^.;]{0,80}\bdamage\b/), unarmed_hit: any(/\bunarmed\b/) },
  weaponsFor: { any: any(/\b(?:attacks?|weapons?|hits?|strikes?)\b/), melee: any(/\bmelee\b/), ranged: any(/\branged\b/), '': any(/\b(?:attacks?|hits?|strikes?)\b/) },
  unlessWorn: { heavy: any(/\bheavy armou?r\b/), armor: any(/\barmou?r\b/), 'armor or shield': any(/\barmou?r\b/, /\bshield\b/) },
  scopeList: { unarmored_defense: any(/\barmou?r class\b|\bac\b|\bunarmou?red\b/), save_dc: any(/\bdc\b/), attack: any(/\battacks?\b/), spell_attack: any(/\bspell attacks?\b/), initiative: any(/\binitiative\b/), save: any(/\bsaving throws?\b|\bsaves?\b/) },
  reactionTrigger: { ...Object.fromEntries(Object.keys(REACTS).map((k) => [k, any(/./)])), takes_damage: any(/\bdamaged?\b/), missed_by_attack: any(/\bmiss\w*\b/), spell_targeted: any(/\bspell\b/), hit_by_attack: any(/\bhits?\b/) },
  profKind: { skill: any(/\bskills?\b|\bchecks?\b|\bproficien\w*\b/), save: any(/\bsav(?:e|es|ing)\b/), weapon: any(/\bweapons?\b|\bproficien\w*\b/), armor: any(/\barmou?r\b|\bshields?\b/), tool: any(/\btools?\b|\bkit\b|\bsupplies\b|\bvehicles?\b|\binstruments?\b|\bproficien\w*\b/) },
};
const NAMES = { actionType: ACTION_TYPES, stanceAction: { bonus: '', action: '', magic: '', free: 'nothing' }, selfGives: SELF_GIVES, selfWhen: SELF_WHEN, helpGives: HELP_GIVES, helpWhen: HELP_WHEN, helpLasts: HELP_LASTS,
  speedMode: Object.fromEntries(SPEEDS), rollMode: { advantage: '', disadvantage: '' }, recharge: { short: 'a short or long rest', long: 'a long rest only' }, trigger: TRIGGERS, weaponsFor: { ...WEAPONS_FOR, '': undefined, 'or fist': WEAPONS_FOR[''] },
  unlessWorn: UNLESS_WORN, scopeList: SUBSTITUTION_SCOPES, reactionTrigger: REACTS, profKind: { skill: '', save: '', weapon: '', armor: '', tool: '' } };
export const WORDS_FOR = NAMES;

const abilityOf = (v) => { const s = low(v); return ABILITIES.find((a) => s === a || s === low(ABILITY_NAMES[a])) || null; };
const namesAbility = (a, t) => new RegExp(`\\b(?:${a}|${low(ABILITY_NAMES[a])})\\b`).test(t);
const list = (v) => String(v).split(/\s*(?:,|;|\band\b|\n)\s*/i).map((x) => x.trim()).filter(Boolean);
/** Does it stand in the words, as itself or in the plural? */
const stands = (name, t) => new RegExp(`(?<!\\w)${esc(fold(name)).replace(/ /g, '[ -]')}(?:e?s)?(?!\\w)`).test(t);

/** A condition goes by other words too: "immune to being exhausted", "to charm effects". */
const FORMS_OF = { exhaustion: /\bexhaust(?:ion|ed)\b/, charmed: /\bcharm(?:ed|s|ing)?\b/, frightened: /\bfrighten(?:ed|ing)?\b|\bfear\b/, poisoned: /\bpoisoned\b/, paralyzed: /\bparaly[sz](?:ed|is)\b/, petrified: /\bpetrif(?:ied|ication)\b/, blinded: /\bblind(?:ed|ness)\b/, deafened: /\bdeaf(?:ened|ness)\b/ };
const ALL_DAMAGE = /\ball (?:types of |kinds of )?damage\b/;
const isNamed = (x, t) => stands(x, t) || Boolean(FORMS_OF[low(x)]?.test(t)) || (DAMAGE.includes(low(x)) && ALL_DAMAGE.test(t));

/** A whole number, from the words. `sort` is where it has to stand: plain, count, feet, dc. */
function numberOf(v, o, sort = 'plain') {
  const said = low(v).replace(/^\+/, '').replace(/ ?(?:feet|foot|ft\.?)$/, '');
  if (!/^\d{1,3}$/.test(said)) no('shape');
  const n = Number(said);
  if (!o.near[sort].has(n)) no('number');
  return n;
}

/** "pb + wis", "level / 2", "2": each number and each name of it stands in the words. */
function sumOf(v, o, { dice = false, sort = 'plain' } = {}) {
  let src = low(v).replace(/\bproficiency bonus\b/g, 'pb').replace(/\b(?:modifier|mod)\b/g, '').replace(/^\+/, '').replace(/\s+/g, ' ').trim();
  for (const a of ABILITIES) src = src.replace(new RegExp(`\\b${low(ABILITY_NAMES[a])}\\b`, 'g'), a);
  if (sort === 'feet') src = src.replace(/ ?(?:feet|foot|ft\.?)$/, '');
  if (!src || src.length > 80) no('shape');
  const bare = src.replace(/\b(\d{0,2})d(\d{1,3})\b/g, (_, n, sides) => {
    if (!dice) no('shape');
    if (!o.near.dice.has(`${n || 1}d${sides}`)) no('dice');
    return ' ';
  });
  for (const m of bare.matchAll(/([*/]) *(\d+)|(\d+) *(\*)|(\d+)/g)) {
    const n = Number(m[2] ?? m[3] ?? m[5]);
    if (m[1] || m[4] ? !(o.near.times.has(n) || o.near.plain.has(n)) : !o.near[sort].has(n)) no('number');
  }
  for (const w of bare.match(/[a-z_]+/g) || []) {
    if (w === 'pb' || w === 'prof') { if (!/\bproficiency bonus\b|\bpb\b/.test(o.around)) no('word'); }
    else if (w === 'level') { if (!/\b(?:your|half|twice|class|character|per|each|every|times|the|gain an?|gain another)\b[\w' -]{0,40}\blevels?\b/.test(o.around.replace(/\b(?:at|from|by|reach) (?:\d+(?:st|nd|rd|th)[ -]level|level \d+)\b/g, ' '))) no('word'); }
    else if (ABILITIES.includes(w)) { if (!namesAbility(w, o.around) && !(/\bspellcasting (?:ability|modifier)\b/.test(o.around) && o.casts === w)) no('word'); }
    else if (o.columns.some((c) => c.key === w)) { if (!stands(w.replace(/_/g, ' '), o.around) && !stands(o.columns.find((c) => c.key === w).name || w, o.around)) no('word'); }
    else no('shape');
  }
  const plus = src.replace(/\b1?d(?=\d)/g, '1d').replace(/ *([+*/-]) */g, ' $1 ').trim();
  return !dice && /^\d+$/.test(plus) ? Number(plus) : plus;
}

/** "1d8, 10: 1d10": a number that grows by the level. */
function growing(v, o, how) {
  const parts = String(v).split(/,|;/).map((s) => s.trim()).filter(Boolean);
  if (parts.length < 2 && !/^(?:level )?\d+\s*:/i.test(parts[0] || '')) return sumOf(v, o, how);
  // The steps may stand far from the first of them, in a table.
  const far = { ...o, near: { ...o.near, dice: o.numbers.dice, plain: o.numbers.plain, count: o.numbers.count, feet: o.numbers.feet } };
  return parts.map((p, i) => {
    const m = /^(?:level )?(\d{1,2})\s*:\s*(.+)$/i.exec(p);
    if (!m && i) no('shape');
    const level = m ? Number(m[1]) : o.level;
    if (level !== o.level && !o.numbers.level.has(level) && !(o.table && o.numbers.plain.has(level))) no('number');
    return [level, sumOf(m ? m[2] : p, far, how)];
  });
}

/** What the words say about the DC: a number, the ability of "8 + ...", 'spell', or null. */
function dcIn(t) {
  const sum = /\b8 ?(?:\+|plus)[^.]{0,60}?(strength|dexterity|constitution|intelligence|wisdom|charisma)/.exec(t);
  if (sum && /\bproficiency bonus\b/.test(t)) return abilityOf(sum[1]);
  const flat = /\bdc(?: of| is| equal to|:)? (\d+)\b(?! ?(?:\+|plus))/.exec(t);
  if (flat) return Number(flat[1]);
  return /\b(?:save|saving throw|spell(?:casting)?) dc\b/.test(t) ? 'spell' : null;
}

const chosen = (kind) => (v, o) => {
  const said = low(v);
  const key = Object.keys(SIGNS[kind]).find((k) => k === said || low(NAMES[kind][k]) === said) ?? (kind === 'weaponsFor' && said === 'or fist' ? '' : null);
  if (key === null) no('shape');
  // That it costs nothing is no word of the text: the sentence itself must name no action.
  if (!SIGNS[kind][key](key === 'free' ? o.quoted : o.around)) no('word');
  return key;
};
const someOf = (all, shape = (x) => x) => (v, o) => {
  const got = all === DAMAGE && /^all\b/.test(low(v)) ? [...DAMAGE] : [...new Set(list(v).map((x) => all.find((k) => low(k) === low(x)) || no('shape')))];
  if (!got.length) no('shape');
  // Of a foe's condition only the word itself: "your charm" is a thing of the hero's.
  for (const x of got) if (!(shape === low ? stands : isNamed)(x, o.around)) no('word');
  return got.map(shape);
};
const abilities = (v, o) => {
  const got = [...new Set(list(v).map((x) => abilityOf(x) || no('shape')))];
  if (got.some((a) => !namesAbility(a, o.around))) no('word');
  return got;
};
const ability = (v, o) => { const [a, ...more] = abilities(v, o); if (more.length || !a) no('shape'); return a; };

/** How each sort of field is told to the model, and how it is read: `null` is one the app works out from the words. */
export const FIELDS = {
  number: ['a whole number', (v, o) => numberOf(v, o)],
  'number?': ['feet', (v, o) => numberOf(v, o, 'feet')],
  formula: ['a SUM', (v, o) => growing(v, o, { sort: o.sort || 'plain' })],
  grows: ['dice and a SUM', (v, o) => growing(v, o, { dice: true })],
  // "Expertise in Athletics" is one, and says no number.
  picks: ['how many', (v, o) => [[o.level, Number(v) === o.named ? o.named : numberOf(v, o, 'count')]]],
  ability: ['an ABILITY', ability], 'ability?': ['an ABILITY', ability], abilities: ['ABILITIES', abilities],
  die: ['one die', (v, o) => { const d = low(v).replace(/^d/, '1d'); if (!o.near.dice.has(d) && !o.columns.some((c) => c.kind === 'die' && c.key === d)) no('dice'); return d; }],
  dice: ['dice', (v, o) => {
    const d = low(v).replace(/(^|[^\d])d(?=\d)/g, '$11d').replace(/\s*\+\s*/g, '+');
    if (o.columns.some((c) => c.kind === 'die' && c.key === d)) return d;
    for (const p of d.split('+')) if (/^\d+$/.test(p) ? !o.near.plain.has(Number(p)) : !o.near.dice.has(p)) no(/^\d+$/.test(p) ? 'number' : 'dice');
    return d;
  }],
  damageType: ['a TYPE', (v, o) => someOf(DAMAGE)(v, o)[0]], 'damageType?': ['a TYPE', (v, o) => someOf(DAMAGE)(v, o)[0]], damageTypes: ['TYPES', someOf(DAMAGE)],
  conditions: ['CONDITIONS', someOf(CONDITIONS)],
  // What the foe gets. "You are never charmed" beside it is about the hero.
  conditionsLower: ['CONDITIONS', (v, o) => someOf(CONDITIONS, low)(v, { ...o, around: o.around.replace(/\byou\b[^,.;]*\b(?:never|immun\w*|can't|cannot|no longer)\b[^.;]*/g, ' ') })],
  string: ['words of the text', (v) => String(v).replace(/\s+/g, ' ').trim().slice(0, 120) || no('shape')],
  speed: ['feet, or: equal (to walking)', (v, o) => (low(v) === 'equal' ? (/\bequal to\b[^.]*\bspeed\b|\bsame as\b[^.]*\bspeed\b/.test(o.around) ? 'equal' : no('word')) : numberOf(v, o, 'feet'))],
  cost: ['PRICE', (v, o) => priceOf(v, o)], costOrSlot: ['PRICE, or: slot 1 (a spell slot of that level or higher)', (v, o) => priceOf(v, o, true)],
  save: ['ABILITY of the save, then its DC: spell, a number, or the ability of 8 + pb + ability. "con, spell"', (v, o) => {
    const [who, dc] = low(v).split(/[\s,]+(?:dc )?/).filter(Boolean);
    const a = ability(who, o);
    if (!/\bsav(?:e|es|ing)\b/.test(o.around)) no('word');
    const there = dcIn(o.whole);
    const said = !dc ? null : /^\d+$/.test(dc) ? Number(dc) : abilityOf(dc) || (dc === 'spell' ? 'spell' : no('shape'));
    // "Your Strength or Dexterity modifier": the model may name either of them.
    if (said !== null && there !== null && said !== there && !(typeof there === 'string' && there !== 'spell' && abilityOf(said) && new RegExp(`\\b8 ?(?:\\+|plus)[^.]*\\b${low(ABILITY_NAMES[said])}\\b`).test(o.whole))) no('number', 'a save DC that is not the one in the text');
    if (said !== null && there === null && said !== 'spell') no('number', 'a save DC that is not in the text');
    if (there === null) o.notes.push('The text does not say the save DC. The rule takes that of the spells.');
    return { ability: a, dc: (there !== null && said === null ? there : said) ?? 'spell' };
  }],
  helpTo: ['how many friends: a number, a SUM, or all', (v, o) => (low(v) === 'all' ? (/\b(?:each|all|any|every|allies|creatures|friends)\b/.test(o.around) ? 'all' : no('word'))
    : /^1$/.test(low(v)) ? (/\b(?:an?|one|the|another|that)\b/.test(o.around) ? 1 : no('number')) : sumOf(v, o, { sort: 'count' }))],
  natNumbers: ['the numbers of the d20', (v, o) => list(v).map((x) => numberOf(x, o, 'count'))],
  rollTable: ['the name of a TABLE', (v, o) => o.tables.find((t) => low(t) === low(v)) || no('pool', 'a table that is not there')],
  profValues: ['which ones', null],                 // goes by the kind: see ruleFrom()
  spellTable: ['level: spells. "3: Bless, Shield; 5: Haste"', (v, o) => {
    const by = {};
    // Named in passing is not prepared: "a foe that casts Haste near you".
    const listed = o.sentences.filter((s, i) => (i >= o.place[0] && i <= o.place[1]) || /\||^[\u2022\u25cf-]|\b(?:prepared|learn|know|always|spell list|following|cantrips?)\b/.test(s.said) || /:$/.test(o.sentences[i - 1]?.said || ''));
    for (const part of String(v).split(/;|\n/).map((s) => s.trim()).filter(Boolean)) {
      const m = /^(?:level )?(\d{1,2})\s*:\s*(.+)$/i.exec(part) || no('shape');
      const at = Number(m[1]);
      if (at !== o.level && !o.numbers.level.has(at) && !(o.table && o.numbers.plain.has(at))) no('number');
      const names = m[2].split(',').map((s) => spellName(s)).filter(Boolean);
      if (names.some((n) => !stands(n, o.whole))) no('word', 'a spell that is not in the text');
      for (const n of names) {
        const there = listed.filter((s) => stands(n, s.said));
        if (!there.length) no('word', 'a spell the text only mentions');
        const later = there.every((s) => !s.said.includes('|') && levelIn(s.said) > at) ? levelIn(there[0].said) : null;
        if (later) o.notes.push(`${spellNow(n)} comes at level ${later}, so the rule has it from there.`);
        (by[later || at] ||= []).push(spellNow(n));
      }
    }
    for (const k of Object.keys(by)) by[k] = [...new Set(by[k])];
    return by;
  }],
  tableEntries: ['each result in the words of the text, with | between them', (v, o) => {
    const rows = String(v).split('|').map((s) => s.trim()).filter(Boolean);
    if (rows.length < 2 || rows.length > 100) no('shape');
    if (rows.some((r) => !o.whole.includes(fold(r).replace(/[.\s]+$/, '')))) no('quote');
    return rows.map((text, i) => ({ n: i + 1, text, tone: null }));
  }],
  toggleOptions: ['the ways it can stand, with | between them, if the text names them', (v, o) => {
    const rows = String(v).split('|').map((s) => s.trim()).filter(Boolean);
    if (rows.length < 2 || rows.length > 12 || new Set(rows.map(slug)).size < rows.length) no('shape');
    if (!/^off$/i.test(rows[0]) && rows.some((r) => !stands(r, o.whole))) no('word');
    return rows.map((label) => ({ key: slug(label) || 'way', label }));
  }],
  response: [`${Object.keys(ANSWERS).filter((k) => k !== 'dice').join(', ')}, or the dice and SUM it takes off the damage`, (v, o) => {
    const said = low(v);
    if (said === 'halve') return /\bhal(?:f|ve\w*)\b/.test(o.around) ? { kind: 'reduce_damage', halve: true } : no('word');
    if (said === 'resist') return /\bresistan\w*\b/.test(o.around) ? { kind: 'reduce_damage', resist: true } : no('word');
    if (said === 'counterattack') return /\battacks?\b/.test(o.around) ? { kind: 'counterattack' } : no('word');
    if (said === 'other') return { kind: 'other' };
    if (!/\b(?:reduc\w*|less|lower\w*|subtract\w*)\b/.test(o.around)) no('word');
    return { kind: 'reduce_damage', dice: String(sumOf(v, o, { dice: true })) };
  }],
  ...Object.fromEntries(Object.keys(SIGNS).filter((k) => k !== 'scopeList').map((k) => [k, [k, chosen(k)]])),
  scopeList: ['scopeList', (v, o) => list(v).map((x) => chosen('scopeList')(x, o))],
  text: null, boolean: null,
};

/** "2 Focus Points", "Focus Points" for one, "slot 1". */
function priceOf(v, o, slots = false) {
  const said = String(v).trim();
  const slot = /^(?:a )?(?:spell )?slot(?: of level)?\s*(\d)$|^(?:a )?level (\d) (?:spell )?slot$/i.exec(said);
  if (slot) {
    const n = Number(slot[1] ?? slot[2]);
    if (!slots) no('shape');
    if (!/\bspell slots?\b/.test(o.whole)) no('word');
    // "A spell slot" alone is one of any level.
    if (n !== 1 && !o.numbers.level.has(n)) no('number');
    return { slot: n };
  }
  const m = /^(\d{1,2})\s*x?\s+(.+)$/.exec(said) || (/^(.+?)[\s:,x]+(\d{1,2})$/.exec(said) || [said, said, '1']).map((x, i, all) => [all[0], all[2], all[1]][i]);
  const pool = o.poolOf(m[2]) || no('pool');
  const amount = Number(m[1]);
  if (amount !== 1 && !o.numbers.count.has(amount)) no('number');
  return { resource: pool, amount };
}

/* ------------------------------------------------------------------ */
/* the kinds                                                           */
/* ------------------------------------------------------------------ */

/** What the quoted words have to be about. A test holds this to effects.js. */
export const ABOUT = {
  ac_formula: /\bac\b|\barmou?r class\b/, ac_bonus: /\bac\b|\barmou?r class\b/, save_bonus: /\bsav(?:e|es|ing)\b/, initiative_bonus: /\binitiative\b/, extra_attacks: /\battacks?\b/,
  attack_bonus: /\battack\b|\bto hit\b/, damage_bonus: /\bdamage\b/, hp_bonus: /\bhit points?\b/, spell_dc: /\bdc\b/, speed_bonus: /\bspeed\b|\bfaster\b/, half_proficiency: /\bhalf\b.*\bproficien|\bproficien.*\bhalf\b/,
  choice: /\bexpertise\b|\bdoubled?\b|\btwice\b/, ability_set: /\bscores?\b|\bstrength\b|\bdexterity\b|\bconstitution\b|\bintelligence\b|\bwisdom\b|\bcharisma\b/, unarmed_strike: /\bunarmed\b|\bfists?\b/,
  ability_substitution: /\binstead\b|\bin place\b|\brather than\b|\buse your\b|\busing your\b/, resource: /\buses?\b|\btimes\b|\bonce\b|\btwice\b|\bagain\b|\brests?\b|\bpoints?\b|\bpool\b|\bdic?e\b|\bcharges?\b/,
  action_option: /\byou\b|\baction\b/, damage_rider: /\bdamage\b/, hit_effect: /\bsav(?:e|es|ing)\b/, self_help: /\bhit points?\b/, crit_range: /\bcrit\w*\b/, resistance: /\bresistan\w*|\bhal(?:f|ve\w*)\b/,
  immunity: /\bimmun\w*|\bno damage\b|\bcan(?:'t|not) be (?:harmed|damaged|hurt)\b/, condition_immunity: /\bimmun\w*|\bcan(?:'t|not| no longer)\b|\bnever\b|\bunaffected\b/, speed_grant: /\bspeed\b|\bfl(?:y|ying|ight)\b|\bclimb\w*|\bswim\w*|\bburrow\w*/,
  proficiency: /\bproficien\w*|\btrain\w*/, advantage_rule: /\badvantage\b|\bdisadvantage\b|\btwice\b/, always_prepared_spells: /\bspells?\b|\bprepared\b|\bcantrips?\b|\|/, roll_table: /\broll\b|\btable\b|\bd\d+\b|\|/,
  toggle: /\byou\b|\buntil\b|\bfor\b/, trigger: /\bnatural\b|\broll\w*\b|\b1\b/, reaction_option: /\breaction\b/, friend_help: /\ball(?:y|ies)\b|\bcreatures?\b|\bfriend\w*\b|\btargets?\b|\bcompanions?\b|\bhumanoids?\b|\b(?:persons?|people|someone|anyone|others)\b/,
};
/** What a hero presses, spends or waits for. Every other kind counts all day, and so would one that is added to effects.js. */
const PRESSED = new Set(['resource', 'action_option', 'hit_effect', 'self_help', 'roll_table', 'toggle', 'trigger', 'reaction_option', 'narrative_only']);
const allDay = (e) => !PRESSED.has(e.type) && !(e.type === 'friend_help' && e.when !== 'always') && !(e.type === 'damage_rider' && e.cost);
/** Fields that go with a kind and are not in its list there, or are not asked for: what the average says is worked out here. */
const EXTRA = { action_option: { range: 'range', damage: 'dice' }, reaction_option: { cost: 'cost', save: 'save', conditions: 'conditionsLower', range: 'range' }, proficiency: { choose: 'choose' }, choice: { only: 'skills' } };
const HIDDEN = { action_option: ['expectedDamage'], damage_rider: [], friend_help: [] };
const TOLD = { range: 'such as 60 feet, self or touch', choose: 'how many, when the player chooses from `values`', skills: 'the skills the player chooses from, if the text names them', stance: 'the name of a STANCE, when it holds only while that is on' };

/** The kinds a model may propose: { type: { label, hint, always, fields: { name: sort } } }. */
export const KINDS = Object.fromEntries(Object.entries(EFFECT_TYPES).filter(([type]) => type !== 'narrative_only').map(([type, t]) => [type, {
  label: t.label, hint: t.hint, day: !PRESSED.has(type),
  // What effects.js asks for, less what the app fills in by itself.
  needs: [...new Set(['resource'].includes(type) ? ['max', 'recharge'] : effectProblems({ type }).map((x) => x.field))],
  fields: Object.fromEntries([...Object.entries({ ...t.fields, ...t.measured, ...EXTRA[type] }).filter(([f, sort]) => FIELDS[sort] !== null && !HIDDEN[type]?.includes(f)), ...(t.always ? [] : [['stance', 'stance']])]),
}]));
export const toldOf = (sort) => TOLD[sort] || FIELDS[sort]?.[0] || sort;

/* ------------------------------------------------------------------ */
/* does it hold all day?                                               */
/* ------------------------------------------------------------------ */

const WHILE_AWAKE = /\b(?:as long as|while|if|unless) you(?:'re| are)(?:n't| not)? (?:conscious|incapacitated|unconscious|alive|dead)(?: or (?:incapacitated|unconscious|dead))?/g;
const NONE_OF_IT = [/\b(?:not )?even (?:if|when|while|though)\b[^,.;]*/g, WHILE_AWAKE, /\bif you (?:already|don't already|do not already)\b[^,.;]*/g, /\bnot only\b/g, /\binstead of (?:once|one)\b/g, /\bagainst (?:your|its|their) will\b/g, /\b(?:don't|do not|doesn't|does not) count (?:against|toward)[^.;]*/g, /\bas if\b[^,.;]*/g,
  /\bonce you (?:gain|have) [^,.;]*spell\b/g, /\b(?:when(?:ever)?|each time|every time) you gain (?:an?|another) (?:[\w'-]+ ){0,3}level\b[^,.;]*/g];
/** What a rule is about anyway, and no limit of it: "when you hit", "whenever you make a saving throw". */
const ITS_OWN = /\b(?:when(?:ever)?|each time|every time) you (?:make|roll|take|hit|score|deal|attack)\b(?:(?!\b(?:against|while|if|using|that|who|which|within|other than|two-handed|one-handed)\b)[^,.;])*/g;
const EVENTS = new Set(['save_bonus', 'initiative_bonus', 'attack_bonus', 'damage_bonus', 'damage_rider', 'extra_attacks', 'crit_range', 'unarmed_strike', 'advantage_rule', 'half_proficiency', 'choice', 'ability_substitution']);
const BARE = /\b(?:while|when|if|as long as) you(?:'re| are)?(?:n't| not)? (?:not )?(?:wearing (?:any |no )?armou?r|(?:unarmou?red|without armou?r))(?:,?(?: and| or| nor)(?: (?:are )?(?:not|n't))?(?: (?:wielding|using|carrying|holding|bearing|wearing|with|without))?(?: (?:an?|any|no))? shields?)?/g;
const A_WHILE = '(?:\\d+|one|two|ten|an?) (?:rounds?|minutes?|hours?|days?|turns?)';
const LIMIT = new RegExp(`\\b(?:while|when(?:ever)?|if|until|unless|as long as|so long as|during|once|twice per|only|except|provided|after|before|against|for (?:up to |the next )?${A_WHILE}|for the duration|at (?:night|dawn|dusk)|in (?:dim light|darkness|bright light|sunlight|the dark)|(?:that|who|which) (?:is|are|has|have|isn't|aren't) (?!proficien))\\b`);
const BEGINS = new RegExp(`\\bfor (?:up to |the next )?${A_WHILE}|\\buntil\\b|\\bfor the duration\\b|\\bas an? (?:bonus |magic )?action\\b|\\buse (?:your|a|an) (?:bonus |magic )?(?:action|reaction)\\b|\\b(?:expend|spend)\\w*\\b|\\bwhile\\b|\\bwhen(?:ever)? you (?:enter|activate|use|assume|cast|transform)\\b|\\b(?:transform|assume) `);
const OF_IT = /\b(?:this|these|those|the|your) (?:\w+ )?(?:bonus(?:es)?|benefits?|effects?|resistances?|immunit(?:y|ies)|speeds?|features?|abilit(?:y|ies)|gifts?|powers?|form|armou?r|state|advantage)\b|\bit (?:lasts?|ends?|remains?|fades?)\b|\bdo so\b|\bthis way\b/;
const ENDS = /\b(?:lasts?|ends?|fades?|vanish\w*|disappears?)\b/;
export const SPENDS = /\b(?:expend\w*|spend(?:s|ing)?(?! (?:\d+|an?|one|ten) (?:minutes?|hours?|days?|rounds?))|costs? \w+|number of times|(?:once|twice|\w+ times) (?:per|between|before|a day|each)(?! (?:turn|round))|(?:it|this|so|\w+) again (?:until|before)|until you (?:finish|complete|take) (?:a|an|your next) (?:short|long)|(?:regains?|recovers?) (?:all|both|one|any|its|\w+)(?: of)?(?: (?:your|its|the))?(?: expended| spent)? uses?|expended uses?|uses? equal to|(?:use|do|activate) (?:it|this|these|so|that)\b[^.;]{0,30} (?:once|twice|\w+ times)(?! (?:per|a|each|on) (?:turn|round)))\b/;
const PICKS = /\b(?:choose|chosen|select|pick)\b|\b(?:of|by) your choice\b|\byour choice of\b|\b(?:one|two|either|any) of the following\b|\bfollowing options\b/;
/** "When you choose this order at 3rd level": how the hero came by it, and no choice of its own. */
const ARRIVES = /\b(?:when|once|after|as) you (?:choose|chose|select|pick|take) (?:this|the|your) [^,.;]*,?/g;
const GROWS = /\b(?:damage|dic?e|this|it|extra)\b[^.]*\b(?:increases?|grows?|rises?|becomes?) (?:to|by|when|at|as)\b/;
const NOT_IMMUNE = /\b(?:not|never|\w+n't|no longer|lose|without)\b(?: \w+){0,2} immun/;
const NOT = /\b(?:no longer|not|cannot|\w+n't|without|loses?|never)\b/;

/** What limits a rule that would count all day, as { why, words }, or null. `type` is its kind, [a, b] the sentences it rests on. */
function heldBack(type, [a, b], words, gifts) {
  const strip = (t) => {
    let left = withoutOpeners(t);
    for (const re of NONE_OF_IT) left = left.replace(re, ' ');
    if (type === 'ac_formula' || type === 'unarmed_strike' || type === 'speed_bonus') left = left.replace(BARE, ' ');
    if (type === 'speed_bonus') left = left.replace(/\b(?:while|when|if|as long as) you(?:'re| are)?(?:n't| not)? wearing heavy armou?r/g, ' ');
    if (type === 'ac_bonus') left = left.replace(/\b(?:while|when|if|as long as) you(?:'re| are)? wearing (?:any )?armou?r\b/g, ' ');
    if (type === 'condition_immunity') left = left.replace(/\bagainst being\b/g, ' ');
    if (type === 'damage_rider') left = left.replace(/\bonce (?:per|a|each|on each of your|during each of your|on your) turns?\b/g, ' ');
    return EVENTS.has(type) ? left.replace(ITS_OWN, ' ') : left;
  };
  const { sentences } = words;
  const { block } = sentences[a];
  if (type !== 'choice') {
    for (let i = 0; i <= b; i += 1) {
      const t = withoutOpeners(sentences[i].said).replace(ARRIVES, ' ');
      if (PICKS.test(t) && !(i === a && /^when/.test(t) && !PICKS.test(gifts[0]?.clause || t)) && ((i >= a && type !== 'advantage_rule') || (sentences[i].block === block && /:$|\bfollowing\b/.test(t)))) return { why: 'choice', words: t };
    }
  }
  const spells = type === 'always_prepared_spells';
  for (let i = a; i <= b; i += 1) {
    // What a sentence says besides, "and you leave no tracks when you walk", limits nothing of this.
    const gift = gifts[i - a];
    const whole = strip(sentences[i].said);
    if (!gift && gifts.some(Boolean)) {
      // Quoted along with it, and about something else, unless it says so.
      const m = i < a + gifts.findIndex(Boolean) ? BEGINS.exec(whole) : OF_IT.test(whole) && (LIMIT.exec(whole) || ENDS.exec(whole));
      if (m) return { why: 'limit', words: whole.slice(m.index, m.index + 100) };
      if (!spells && SPENDS.test(whole)) return { why: 'uses', words: whole };
      continue;
    }
    const t = gift && !spells ? strip(gift.mains.map((c, k) => `${gift.leads[k]}${c}`).join('. ')) : whole;
    const beside = gift?.others.map(strip).find((c) => OF_IT.test(c) && (LIMIT.test(c) || ENDS.test(c)));
    if (beside && !spells) return { why: 'limit', words: beside.slice(0, 100) };
    const m = (spells ? /\b(?:while|unless|as long as|until|for (?:\d+|one|ten|an?) (?:minutes?|hours?))\b/ : LIMIT).exec(t);
    if (m) return { why: 'limit', words: t.slice(m.index).replace(/\s+/g, ' ').replace(/[\s.,;]+$/, '').slice(0, 100) };
    if (!spells && SPENDS.test(whole)) return { why: 'uses', words: whole };
  }
  for (let i = a - 1; i >= 0 && sentences[i].block === block; i -= 1) {
    const t = strip(sentences[i].said);
    const m = BEGINS.exec(t.replace(/\b(?:while|when|if|as long as) you[^,.;]*\bwearing [^,.;]*/g, ' '));
    if (m) return { why: SPENDS.test(t) ? 'uses' : 'limit', words: t.slice(m.index).replace(/[\s.,;:]+$/, '').slice(0, 100) };
  }
  for (let i = 0; i < sentences.length; i += 1) {
    if (i >= a && i <= b) continue;
    const t = strip(sentences[i].said);
    // "Your speed" is of this gift only when the gift is a speed.
    const its = OF_IT.exec(t);
    if (!its || (/^your (?!.*\b(?:features?|abilit|form|gifts?|powers?|state)\b)/.test(its[0]) && !ABOUT[type].test(its[0])) || (i < a && sentences[i].block !== block && !/\bthis (?:feature|ability)\b/.test(t))) continue;
    // The uses beside a spell are those of casting it without a slot.
    if (!spells && SPENDS.test(t)) return { why: 'uses', words: t.slice(0, 100) };
    if (!spells && i > b && sentences[i].block === block && (LIMIT.test(t) || ENDS.test(t))) return { why: 'limit', words: t.slice(0, 100) };
  }
  return null;
}

/* ------------------------------------------------------------------ */
/* one proposal                                                        */
/* ------------------------------------------------------------------ */

const averageOf = (dice) => String(dice).split('+').reduce((n, p) => { const [many, sides] = p.split('d').map(Number); return n + (sides ? (many * (sides + 1)) / 2 : many); }, 0);
const caps = (s) => s.replace(/(^|\s)(?!of\b)([a-z])/g, (_, gap, c) => gap + c.toUpperCase());
const first = (s) => s[0].toUpperCase() + s.slice(1);

/** Which skills, saves, weapons, armour or tools, by the names the reader gives them. */
function trainings(kind, v, o) {
  const got = list(v).map((x) => {
    const said = fold(x).replace(/^the /, '');
    if (kind === 'skill') { const k = Object.keys(SKILLS).find((s) => s === said) || no('shape'); return stands(k, o.around) ? caps(k) : no('word'); }
    if (kind === 'save') { const a = abilityOf(said.replace(/ sav(?:e|es|ing throws?)$/, '')) || no('shape'); return namesAbility(a, o.around) ? a : no('word'); }
    if (kind === 'armor') {
      const m = /^(?:(light|medium|heavy)(?: armou?r)?|shields?)$/.exec(said) || no('shape');
      if (!(m[1] ? new RegExp(`\\b${m[1]}\\b`) : /\bshields?\b/).test(o.around)) no('word');
      return m[1] ? `${first(m[1])} armor` : 'Shields';
    }
    if (kind === 'tool') { const t = toolName(x) || no('shape'); return stands(t.replace(/ vehicles$/i, ''), o.around) ? t : no('word'); }
    const w = said.replace(/^(simple|martial)$/, '$1 weapons');
    if (!stands(w.replace(/s$/, ''), o.around) && !(/ weapons$/.test(w) && new RegExp(`\\b${w.split(' ')[0]}\\b`).test(o.around))) no('word');
    return first(w);
  });
  return got.length ? [...new Set(got)] : no('shape');
}

/**
 * One rule a model proposed, as { kind, fields: { name: value }, quote }, held
 * against the words. `have` is { pools, classPools, toggles, tables, columns, casts },
 * `poolOf` and `stanceOf` find one of those by the name the model gave it.
 * → { effect, notes, place } or { why, say }.
 */
export function ruleFrom({ kind, fields, quote }, words, have, feature) {
  try {
    if (!Object.hasOwn(KINDS, kind)) no('kind');
    const place = placeOf(quote, words) || no('quote');
    const spec = KINDS[kind];
    const { sentences } = words;
    const quoted = sentences.slice(place[0], place[1] + 1).map((s) => s.said).join(' ');
    // A sentence before and one after, in the same part of it.
    const near = sentences.filter((s, i) => i >= place[0] - 1 && i <= place[1] + 1 && s.block === sentences[place[0]].block).map((s) => s.said).join(' ');
    const { block } = sentences[place[0]];
    // Uses that one point of a list names are its own.
    const pointOf = (i) => { let k = i; while (k >= 0 && sentences[k].block === block) { if (/^(?:[\u2022\u25cf-]|\d+[.)])\s/.test(sentences[k].said)) return k; k -= 1; } return null; };
    const point = pointOf(place[0]);
    const part = sentences.filter((s, i) => s.block === block && (point === null || pointOf(i) === null || pointOf(i) === point)).map((s) => s.said).join(' ');
    if (!ABOUT[kind].test(quoted) && !(kind === 'always_prepared_spells' && /[a-z]{4}/.test(String(fields.byLevel ?? '')) && list(fields.byLevel.replace(/\d+\s*:|;/g, ',')).some((n) => stands(n, quoted)))) no('about');
    const notes = [];
    const o = { ...have, whole: words.whole, around: near, near: numbersIn(near), numbers: words.numbers, level: words.level, table: words.table, notes, quoted, sentences, place, named: kind === 'choice' && fields.only && !PICKS.test(near) ? list(fields.only).length : null };
    // A row of a table, or a rest and a price, may stand further off.
    const far = { ...o, around: words.whole, near: words.numbers, sort: kind === 'resource' ? 'count' : 'plain' };
    const wide = kind === 'resource' || kind === 'always_prepared_spells' || kind === 'roll_table' || kind === 'toggle';
    const said = Object.fromEntries(Object.entries(fields).filter(([f, v]) => Object.hasOwn(spec.fields, f) && low(v) !== '' && !/^(?:none|null|n\/a|-)$/i.test(low(v))));
    const e = { type: kind };
    for (const [f, sort] of Object.entries(spec.fields)) {
      if (!Object.hasOwn(said, f) || ['stance', 'range', 'choose', 'skills', 'profValues'].includes(sort) || (kind === 'action_option' && f === 'damage')) continue;
      e[f] = FIELDS[sort][1](said[f], kind === 'speed_bonus' ? { ...o, sort: 'feet' } : kind === 'extra_attacks' && f === 'value' ? { ...o, near: { ...o.near, plain: o.near.count } } : wide || sort === 'actionType' || sort === 'selfWhen' || sort === 'helpWhen' ? { ...far, notes } : o);
    }
    settle(e, { said, o, far, near, part, quoted, words, feature });
    if (Object.hasOwn(said, 'stance')) {
      e.requiresToggle = have.stanceOf(said.stance) || no('stance');
      if (!LIMIT.test(words.whole)) no('limit', 'the text does not say that it waits for a stance');
    }
    const gifts = sentences.slice(place[0], place[1] + 1).map((s) => giftIn(aboutOf(e, quoted), s.said.replace(WHILE_AWAKE, ' ')));
    const own = (kind !== 'friend_help' && allDay(e)) || kind === 'self_help';
    // Of several only the hero's: "it loses 2d6 hit points, and you regain 1d4".
    const his = (g) => { const k = g.mains.map((m, i) => i).filter((i) => isTheHeros(g.mains[i])); return k.length && k.length < g.mains.length ? { ...g, mains: k.map((i) => g.mains[i]), leads: k.map((i) => g.leads[i]), text: k.map((i) => g.mains[i]).join('. ') } : g; };
    const all = gifts.filter(Boolean);
    const there = own && all.some((g) => g.mains.some(isTheHeros)) ? all.filter((g) => g.mains.some(isTheHeros)).map(his) : all;
    if (own && there.length && there.every((g) => g.mains.every((m) => !isTheHeros(m)))) no('others');
    if (own && there.length && there.every((g) => g.mains.every((m) => { const at = ABOUT[kind].exec(m)?.index ?? m.length; return NOT_HAD.test(kind === 'condition_immunity' ? m : m.slice(0, at)) || /\bno (?:\w+) but\b/.test(m); }))) no('not');
    if (e.save && /\b(?:you|your \w+|all(?:y|ies)|friends?) (?:must |can |may )?(?:makes?|succeeds?|rolls?) (?:on )?an? [\w ]{0,20}\bsav/.test(quoted) && !/\b(?:it|they|targets?|creatures?|foe|enemy|enemies|one) (?:\w+ ){0,8}?(?:must|makes?|succeeds?|has to|have to)\b/.test(quoted)) no('others');
    inItsPlace(e, said, there, quoted);
    if (/immunity$/.test(kind) && NOT_IMMUNE.test(quoted)) no('not');
    // "Your speed isn't reduced" gives no speed.
    if (allDay(e) && !['condition_immunity', 'ac_formula', 'immunity', 'unarmed_strike', 'always_prepared_spells', 'half_proficiency', 'choice'].includes(kind)) {
      const plain = NONE_OF_IT.reduce((t, re) => t.replace(re, ' '), quoted).replace(BARE, ' ').replace(/\b(?:while|when|if|as long as) you(?:'re| are)?(?:n't| not)? wearing[^,.;]*/g, ' ').replace(/\bnot? more than\b|\baren't proficient\b|\bnot proficient\b/g, ' ');
      // "You no longer need to breathe, and you gain resistance to cold": each part for itself.
      const parts = plain.split(/[;,.:]\s|\b(?:and|but) (?=(?:you|your)\b)/).filter((t) => ABOUT[kind].test(t));
      if (parts.length ? parts.every((t) => NOT.test(t)) : NOT.test(plain)) no('not');
    }
    const tied = allDay(e) && kind !== 'ac_formula' ? there.map((g) => tiedTo(kind, { ...g, mains: g.mains, text: tidy(kind, g.text) }, e.types)).find(Boolean) : null;
    const held = (allDay(e) && !e.requiresToggle ? heldBack(kind, place, words, gifts) : null) || (tied ? { why: 'limit', words: tied.slice(0, 100) } : null);
    if (tied && held.words === tied.slice(0, 100) && held.why === 'limit' && kind !== 'advantage_rule') no('limit', `the text ties it to something, and the rule does not: "${tied.slice(0, 60)}"`);
    if (held && kind === 'advantage_rule' && held.why !== 'choice') {
      // The sheet rolls by such a rule only when nothing limits it. With its limit beside it, it is a reminder.
      // The rolls and their limit, each in its own field: "saving throws", "(against poison)".
      const cut = low(e.on).indexOf(held.words);
      if (cut > 0) e.on = e.on.slice(0, cut).trim().replace(/ (?:that )?(?:you make|made)$/i, '');
      e.when = `(${held.words})`;
      notes.push('It holds only at times, so the sheet reminds you of it and does not roll by itself.');
    } else if (held && !(held.why === 'choice' && kind === 'proficiency' && e.choose)) no(held.why);
    if (!e.cost && (['self_help', 'hit_effect'].includes(kind) || (kind === 'friend_help' && e.when !== 'always')) && SPENDS.test(part)) no('uses');
    if (!e.cost && kind === 'action_option' && SPENDS.test(part)) notes.push('The text names uses or a price. This button takes none.');
    fromLevel(e, there, o);
    const wrong = effectProblems(e, have.columns)[0];
    if (wrong) no('shape', `not whole: ${wrong.say[0].toLowerCase()}${wrong.say.slice(1)}`);
    // The whole of the sentences, and not what a model cut out of them: that may leave out the very words that limit it.
    return { effect: e, notes, place, quote: wholeOf(words, place) };
  } catch (err) {
    if (err.why) return { why: err.why, say: err.message };
    // Whatever it was, it is no rule. An answer never stops the page.
    return { why: 'shape', say: REFUSED.shape };
  }
}

/** The words of this very gift: of a climbing speed and not of any speed, of the maximum and not of Hit Points that come back. */
const WAYS = { fly: /\bfl(?:y|ying|ight)\b/, climb: /\bclimb\w*\b/, swim: /\bswim\w*\b/, burrow: /\bburrow\w*\b/ };
const aboutOf = (e, quoted) => [e.type === 'speed_grant' && WAYS[e.mode], e.type === 'hp_bonus' && /\bmaximum\b/].find((re) => re && re.test(quoted)) || ABOUT[e.type];

/** A limit that has a check or a field of its own is none here. */
const tidy = (kind, t) => {
  let left = NONE_OF_IT.reduce((x, re) => x.replace(re, ' '), t);
  if (EVENTS.has(kind)) left = left.replace(ITS_OWN, ' ').replace(/\b(?:once|only once) (?:per|a|each|on each of your|during each of your|on your) turns?\b|\bwith the attack action\b/g, ' ');
  return left.replace(BARE, ' ').replace(/\b(?:while|when|if|as long as|unless) [^,.;]*\barmou?r\b/g, ' ');
};

const SUMS = { save_bonus: 'value', initiative_bonus: 'value', attack_bonus: 'value', damage_bonus: 'value', hp_bonus: 'value', spell_dc: 'value', speed_bonus: 'value', ac_bonus: 'value', self_help: 'amount', friend_help: 'amount', damage_rider: 'dice', speed_grant: 'value', ac_formula: 'base', ability_set: 'value' };
const ADDS_UP = new Set(['save_bonus', 'initiative_bonus', 'attack_bonus', 'damage_bonus', 'hp_bonus', 'spell_dc', 'speed_bonus', 'ac_bonus']);
/** What a sum adds, one after the other: "1d8 + your charisma modifier". */
const TERM = '(\\d{1,2}d\\d+|\\d+|proficiency bonus|strength|dexterity|constitution|intelligence|wisdom|charisma|(?:\\w+ )?level)(?: modifier)?';
const ADDED = new RegExp(`${TERM} ?(?:\\+|\\bplus\\b) ?(?:your |the )?(?=${TERM})`, 'g');
const holdsTerm = (term, value) => (/bonus$/.test(term) ? /\bpb\b|\bprof/.test(value) : /level$/.test(term) ? /\blevel\b/.test(value) : abilityOf(term) ? new RegExp(`\\b(?:${abilityOf(term)}|${term})\\b`).test(value) : value.includes(term));

/** Do the number, the type and the name stand where the gift stands, and not beside it? */
function inItsPlace(e, said, gifts, quoted) {
  if (!gifts.length) return;
  const own = gifts.map((g) => g.text).join('. ');
  const clause = gifts.map((g) => g.mains.join('. ')).join('. ');
  const field = SUMS[e.type];
  const value = low(said[field]);
  if (field && value && !Array.isArray(e[field])) {
    const here = numbersIn(e.type === 'friend_help' ? quoted : e.type === 'self_help' ? clause.replace(/\b(?:foe|enem(?:y|ies)|creature|target)s?\b[^,.;]*\btakes?\b.*$/, ' ') : own);
    for (const d of value.match(/\d*d\d+/g) || []) if (here.dice.size && !here.dice.has(d.replace(/^d/, '1d'))) no('dice', 'dice that belong to something else in the text');
    const plain = value.replace(/\d*d\d+/g, ' ').replace(/[*/] *\d+|\d+ *\*/g, ' ');
    const sort = /^speed/.test(e.type) ? 'feet' : 'plain';
    for (const n of plain.match(/\d+/g) || []) if (here[sort].size && !here[sort].has(Number(n))) no('number', 'a number that belongs to something else in the text');
    const amount = here.dice.size || here[sort].size || /\bmodifier\b/.test(own);
    if (e.type !== 'ac_formula' && e.type !== 'friend_help' && e.type !== 'self_help' && amount) for (const a of ABILITIES) if (new RegExp(`\\b(?:${a}|${low(ABILITY_NAMES[a])})\\b`).test(value) && !namesAbility(a, own) && !/\bspellcasting\b/.test(own)) no('word', 'an ability that belongs to something else in the text');
    for (const m of clause.replace(/\b8 ?(?:\+|plus)[^,.;)]*/g, ' ').matchAll(ADDED)) if ([m[1], m[2]].some((t) => !holdsTerm(t, e.type === 'ac_formula' ? [said.base, said.ability, said.secondAbility].map(low).join(' ') : value))) no('word', 'a part of the sum in the text is left out');
  }
  if (ADDS_UP.has(e.type) && LOSS.test(own)) no('not', 'the text takes something away, and the rule gives it');
  for (const [k, all] of [['types', DAMAGE], ['conditions', CONDITIONS], ['damageType', DAMAGE]]) {
    const got = [].concat(e[k] || []);
    if (['resistance', 'immunity', 'condition_immunity', 'damage_rider', 'unarmed_strike'].includes(e.type) && got.length && all.some((x) => isNamed(x, own)) && got.some((x) => !isNamed(x, own))) no('word', 'a name that belongs to something else in the text');
  }
  // "Cold or fire", "Nature or Survival": one of them, and nobody says which.
  const several = e.type === 'proficiency' ? e.values : e.type === 'resistance' || e.type === 'immunity' ? e.types : null;
  if (several?.length > 1 && !e.choose && /\bor\b/.test(own) && !/\bnot?\b|n't\b|\bnever\b|\bwhether\b/.test(own) && several.some((x) => new RegExp(`\\bor (?:the |to )?${esc(low(x).replace(/s$/, ''))}`).test(own))) no('choice');
  switch (e.type) {
    case 'ac_formula': {
      const named = ABILITIES.filter((a) => namesAbility(a, own.replace(/\binstead of\b.*$/, ' ')));
      if (named.some((a) => a !== e.ability && a !== e.secondAbility)) no('word', 'a part of the sum in the text is left out');
      if (/\bmax(?:imum)?\b/.test(clause)) no('limit');
      break;
    }
    case 'save_bonus':
      if (/\bdeath sav/.test(own)) no('limit', 'it is for death saving throws only, and the rule does not say so');
      if (!e.abilities?.length && ABILITIES.some((a) => new RegExp(`\\b${low(ABILITY_NAMES[a])}(?:,? (?:(?:and|or) )?(?:strength|dexterity|constitution|intelligence|wisdom|charisma))* sav`).test(own))) no('limit', 'it is for some saving throws only, and the rule does not say which');
      break;
    case 'ability_set': if (/\bincreas\w*|\bbonus\b|\badd\b|\bby \d/.test(own)) no('about', 'the text adds to the score, and the rule sets it'); break;
    case 'ability_substitution': {
      const m = /^(.*?)\b(?:instead of|in place of|rather than)\b(.*)$/.exec(own) || [];
      const [before, after] = [m[1], m[2]].map((t) => ABILITIES.filter((a) => namesAbility(a, t || '')));
      if (after?.length && (!after.includes(e.replace) || (after.includes(e.with) && !before.includes(e.with)) || (before.length && !before.includes(e.with)))) no('word', 'the two abilities are the other way round in the text');
      break;
    }
    default: break;
  }
}

/** A gift of a later level counts from there. Two kinds that add up cannot say "instead", so the later number of a gift that grows is none of its own. */
function fromLevel(e, gifts, o) {
  if (e.type === 'always_prepared_spells' || Object.values(e).some((v) => Array.isArray(v) && Array.isArray(v[0]) && e.type !== 'choice')) return;
  const i = o.place[1];
  const g = gifts.at(-1);
  const clause = g ? g.leads.map((l, k) => `${/\blevel\b/.test(l) ? l : ''}${g.clause.split('. ')[k] || ''}`).join('. ') : o.sentences[i].said;
  const grows = GROWN.exec(o.quoted);
  const field = SUMS[e.type] || { extra_attacks: 'value', unarmed_strike: 'die', crit_range: 'range', resource: 'max' }[e.type];
  if (grows && levelIn(o.quoted) && field) {
    const before = numbersIn(o.quoted.slice(0, grows.index));
    const had = (String(e[field]).match(/\d*d\d+|\d+/g) || []).every((n) => (n.includes('d') ? before.dice.has(n.replace(/^d/, '1d')) : [before.plain, before.feet, before.count].some((x) => x.has(Number(n)))));
    if (had) return;
    if (ADDS_UP.has(e.type) || ['damage_rider', 'resource', 'self_help', 'friend_help'].includes(e.type)) no('number', 'a number that comes only at a later level');
  }
  const later = laterThan(o.level, o.sentences, i, clause);
  if (!later) return;
  if (e.type === 'choice') e.count = e.count.map(([, n]) => [later, n]); else e.minLevel = later;
  o.notes.push(`The text gives it at level ${later}, so it counts from there.`);
}

/** What the app reads out of the words itself, and what a kind needs besides. */
function settle(e, { said, o, far, near, part, quoted, words, feature }) {
  const named = () => {
    const name = String(e.name || '').trim();
    // A name of its own only where the text has it.
    return name && (stands(name, words.whole) || fold(name) === words.name) ? name : feature.name;
  };
  const rangeOf = (v) => {
    const r = low(v);
    const feet = /^(\d+) ?(?:feet|foot|ft\.?)?$/.exec(r);
    if (feet ? !o.numbers.feet.has(Number(feet[1])) : !/^(?:self|touch)$/.test(r) || (r === 'touch' && !/\btouch/.test(words.whole))) no('number');
    return feet ? `${feet[1]} feet` : r;
  };
  const text = String(feature.text || '').slice(0, 400);
  const onceATurn = /\bonce (?:per|a|each|on each of your|during each of your|on your) turns?\b|\bonly once per turn\b/.test(part);
  switch (e.type) {
    case 'ac_formula': {
      const bare = part.match(BARE) || [];
      Object.assign(e, { allowShield: !bare.some((t) => /\bshields?\b/.test(t)) && !/\b(?:n't|not|no|nor|without)\b[^.;]*\bshields?\b/.test(quoted.replace(/\bshields? (?:does|do|counts?|still|works?)\b.*$/, ' ')), requiresNoArmor: true });
      break;
    }
    case 'ac_bonus': e.needsArmor = /\bwearing (?:any )?armou?r\b/.test(quoted) && !/(?:n't|not|without) wearing/.test(quoted); break;
    case 'attack_bonus': case 'damage_bonus':
      for (const only of ['melee', 'ranged']) if (new RegExp(`\\b${only}\\b`).test(quoted) && e.weapons !== only) no('limit', `it is for ${only} attacks only, and the rule does not say so`);
      break;
    case 'speed_bonus': if (!e.unless && /\bheavy armou?r\b/.test(quoted)) e.unless = 'heavy'; break;
    case 'unarmed_strike': e.magical = /\bmagical\b/.test(near); break;
    case 'choice': {
      const only = said.only ? trainings('skill', said.only, far).map(low) : null;
      Object.assign(e, { key: `expertise-${slug(feature.id || feature.name)}`, name: 'Expertise', from: 'expertise', ...(only ? { only } : {}) });
      break;
    }
    case 'resource':
      e.name = named();
      // "Three times" is how often, whatever else there are five of.
      if (/^\d+$/.test(String(e.max))) {
        const often = numbersIn((words.whole.match(/\b[\w-]+ (?:times|uses|charges)\b(?! (?:per|a|each|on each of your) turn)/g) || []).join(' ')).plain;
        if (often.size && !often.has(Number(e.max)) && !(Number(e.max) === 1 && /\bonce\b/.test(words.whole))) no('number', 'the text gives another number of uses');
      }
      if (/\b(?:per|an|each|every) (?:hour|minute)\b/.test(near)) no('limit', 'it comes back by the hour, and the sheet knows only rests');
      if (!words.sentences.some((s) => SIGNS.recharge[e.recharge](s.said) && /\b(?:regain|recover|again|until|per|a day|each day|use|restor|replenish|com(?:e|es) back|back|refill|refresh|reset|recharg|renew|return|finish|complet|after|between|dawn)/.test(s.said))) no('word', 'the text does not say that a rest brings it back');
      // "You regain 2 of these uses" is what comes back, and not how many there are.
      if (/^\d+$/.test(String(e.max)) && !numbersIn(words.whole.replace(/\b(?:regains?|recovers?) (?:up to )?(?!all\b|both\b)\w+\b/g, ' ')).count.has(Number(e.max))) no('number', 'that many come back, and the text gives another number of them');
      if (e.recharge === 'short' && /\b(?:regains?|recovers?) (?:one|an?|\d+|two|three|half)\b[^.]*\bshort\b/.test(words.whole) && /\ball\b[^.]*\blong rest\b/.test(words.whole)) no('word', 'a short rest gives back only some of it');
      if (e.recharge === 'long' && !SIGNS.recharge.long(words.whole.replace(/\bshort (?:or|and) (?:a |an )?long rests?\b/g, ' '))) no('word');
      if (e.max === 1 && /\b(?:number of (?:times|uses)|uses?) equal to\b/.test(words.whole)) no('number', 'one use, where the text gives more');
      if (!e.recharge) no('shape', 'it does not say when it comes back');
      if (/\bdawn\b|\bday\b/.test(near) && !/\brests?\b/.test(near)) o.notes.push('The text says a day. The sheet gives it back on a long rest.');
      break;
    case 'action_option': {
      Object.assign(e, { name: named(), text, save: e.save || null, cost: e.cost || null });
      if (said.range) e.range = rangeOf(said.range);
      if (/\b(?:each|all|every) creatures?\b/.test(near)) e.aoe = true;
      if (said.damage) {
        const dice = FIELDS.dice[1](said.damage, o);
        if (!/\bdamage\b/.test(near)) no('word');
        // One number is the damage at one level.
        if (GROWS.test(part)) o.notes.push('The damage grows with the level, so the balance measure leaves it out.');
        else if (e.save && /\dd\d/.test(dice)) e.expectedDamage = averageOf(dice);
      }
      break;
    }
    case 'damage_rider':
      if (GROWS.test(part)) o.notes.push('The words let the dice grow later. The rule has them as they are at first.');
      e.trigger ||= 'on_hit'; e.oncePerTurn = onceATurn; if (!SIGNS.trigger.on_hit(near)) no('about'); break;
    case 'hit_effect': e.once = onceATurn; if (!/\bhits?\b/.test(near)) no('about'); break;
    case 'self_help': if (/^(?:hit|kill)$/.test(e.when) && onceATurn) e.once = true; break;
    case 'extra_attacks':
      if (Number(e.value) < 2) no('number');
      if (!/\battack action\b|\bextra attack\b|\binstead of once\b/.test(near)) no('about');
      break;
    case 'crit_range': e.range = Number(e.range); break;
    case 'proficiency':
      e.values = said.values ? trainings(e.kind || no('shape'), said.values, o) : [];
      if (said.choose) {
        if (!/^(?:tool|skill)$/.test(e.kind)) no('choice');
        const either = low(said.choose) === '1' && /\bor\b/.test(quoted);
        if (!either && !PICKS.test(near)) no('word');
        e.choose = either ? 1 : numberOf(said.choose, o, 'count');
      }
      break;
    case 'advantage_rule': {
      const words_ = low(e.on).match(/[a-z]{4,}/g) || no('shape');
      if (words_.some((w) => !new RegExp(`\\b${w.replace(/s$/, '')}`).test(near) && !['made', 'make', 'checks', 'saves', 'rolls'].includes(w))) no('word');
      break;
    }
    case 'always_prepared_spells':
      // "You can cast Bless once" is a use of its own, and does not prepare it.
      if (!/\b(?:prepared?|learn|know|known|gain|always|adds?|added|cantrips?|spell list|spells|list|domain|oath|circle|patron)\b|\|/.test(quoted) || NOT_HAD.test(quoted)) no('about');
      break;
    case 'roll_table': e.name = named(); e.die = `d${(e.entries || []).length}`; break;
    case 'toggle': {
      e.name = named();
      e.key = freeKey(o, slug(`${feature.id || feature.name}-stance`));
      e.options ||= [{ key: 'off', label: 'Off' }, { key: 'on', label: 'On' }];
      e.default = e.options[0].key;
      if (new RegExp(`\\bfor (?:up to )?${A_WHILE}|\\buntil\\b|\\blasts?\\b`).test(words.whole)) e.endsOnRest = true;
      break;
    }
    case 'trigger': Object.assign(e, { on: 'nat_roll', action: 'roll_table', rollTable: e.rollTable || o.tables[0] || no('pool', 'a table that is not there') }); e.natRange ||= [1]; break;
    case 'reaction_option': Object.assign(e, { name: named(), text, trigger: e.trigger || 'other', response: e.response || { kind: 'other' }, ...(said.range ? { range: rangeOf(said.range) } : {}) }); break;
    case 'friend_help':
      if (/\breaction\b/.test(near)) e.react = true;
      if (/\bconcentrat\w*\b/.test(near)) e.conc = true;
      if (onceATurn) e.once = true;
      if (/\byou and (?:each|all|any|every|up to|your|one|friendly|allies)\b|\b(?:yourself and|including you(?:rself)?|you or an? (?:ally|creature))\b/.test(near)) e.self = true;
      break;
    default: break;
  }
}
/** A stance is remembered by its key, so no two may share one. */
const freeKey = (o, base) => { let key = base; for (let n = 2; o.toggles.some((t) => t.key === key); n += 1) key = `${base}-${n}`; return key; };
