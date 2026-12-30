/**
 * How much of a homebrew subclass is live: its words cut into rules, and for
 * each rule who carries it out.
 *
 *   self     works by itself: the sheet's numbers have it
 *   press    has a button, a box or a counter on the sheet, with its price
 *   table    the table does it: moving, seeing, ground. No number to remember
 *   words    nothing to count: how the feature arrives, or a person said so
 *   missing  not live yet, with the reason
 *
 * A feature is live when no rule of it is missing. What nobody has read is
 * missing and never live: a rule counts only when every word of it is accounted
 * for, by a rule on the sheet that is switched on, whole and able to act, or by
 * a person's answer. So a new way to say a thing should make the count too low
 * and not too high; tests/test_live_count.py holds the wordings that were tried.
 * That a sentence is only a story, a person says and never the app.
 *
 * A person's answers stand in `feature.said`, beside `effects`: { key: 'words' |
 * 'table' | { by: { type, name } } }, the key being that of the clause. New
 * words are a new key, and so a new question.
 *
 * Pure functions, no DOM.
 */

import { CONDITIONS, SKILLS } from '../core/rules2024.js';
import { keyOf } from '../core/spellshelf.js';
import { effectProblems, EFFECT_TYPES } from './effects.js';
import { CLASS_POOLS, isOn, nothingElse, plainly, sentencesOf, spellNow, suggestAll, withoutOpeners } from './mapping.js';
import { ownBack, same } from './rules.js';

/** Why a rule is not live yet, as the screens say it. */
export const REASONS = {
  price: 'its price',
  uses: 'its uses',
  dice: 'its dice',
  save: 'its saving throw',
  time: 'how long it lasts',
  amend: 'it changes another feature',
  choice: 'it lets you choose',
  companion: 'a companion with its own numbers',
  making: 'making things',
  spell: 'a spell the app does not have',
  limit: 'when it holds',
  yes: 'waits for your yes',
  class: 'its class is not in the app',
  sheet: 'the sheet has no rule for this yet',
  unread: 'nobody has read this yet',
};
/**
 * What a missing rule waits for: 'yes', a tick; 'words', a person who says that
 * there is nothing to count in it, since no word of the rules is in it; 'write',
 * a person who writes the rule or says what the words are; or 'app'. A hint for
 * the button beside it, no promise.
 */
const NEXT = { yes: 'yes', unread: 'write', limit: 'write', price: 'write', uses: 'write', time: 'write', spell: 'write' };
const next = (r) => (r.state === 'missing' ? { ...r, next: r.next || NEXT[r.why] || 'app' } : r);
export const STATES = { self: 'Works by itself', press: 'Has a button', table: 'You and the DM do this', words: 'Nothing to count', missing: 'Not live yet' };

const CLASSES = ['barbarian', 'bard', 'cleric', 'druid', 'fighter', 'monk', 'paladin', 'ranger', 'rogue', 'sorcerer', 'warlock', 'wizard'];

const rx = (src, flags = 'i') => new RegExp(src.replace(/ ([?*]?)/g, (_, few) => (few ? '\\s*' : '\\s+')), flags);

/* ------------------------------------------------------------------ */
/* the clauses                                                         */
/* ------------------------------------------------------------------ */

/** The key of a clause: its words, whatever its capitals and blanks. */
export function clauseKey(text) {
  const s = plainly(text).toLowerCase().replace(/\s+/g, ' ').trim();
  let a = 0x811c9dc5;
  let b = 5381;
  for (let i = 0; i < s.length; i += 1) {
    a = Math.imul(a ^ s.charCodeAt(i), 0x01000193) >>> 0;
    b = (Math.imul(b, 33) + s.charCodeAt(i)) >>> 0;
  }
  return `${a.toString(36)}${b.toString(36)}`;
}

// Where one sentence says two things. The word after it opens a rule of its own.
const PARTS = rx("[;:] (?=\\S)|,? (?:and|but) (?=(?:you(?:'re|'ve)?|your|it|the (?:target|creature|attack|spell)|each|any) \\S)|, (?=you (?:can|gain|have|regain|take|must)\\b)", 'gi');
const ROW = /^(?:\||\d{1,2}(?:st|nd|rd|th)\s+[a-z])/i;

/** The clauses of a text through plainly(): [{ from, to, text }]. A table is one clause. */
export function clausesOf(text) {
  const out = [];
  let row = null;
  for (const s of sentencesOf(text)) {
    if (ROW.test(s.text) && !/\blevel\b/i.test(s.text.replace(/^\|.*$/gm, ''))) {
      if (row) row.to = s.to;
      else { row = { from: s.from, to: s.to }; out.push(row); }
      continue;
    }
    row = null;
    let from = s.from;
    for (const m of s.text.matchAll(PARTS)) {
      const to = s.from + m.index;
      // "When A, you can B" is one rule, and so is a name before a colon.
      if (/^,\s+(?!and|but)/i.test(m[0]) && /^(?:when|while|if|once|as|at|after|before|until|starting|beginning|by|during|in|on|for|with)\b/i.test(text.slice(from, to))) continue;
      if (to - from > 3) { out.push({ from, to }); from = to + m[0].length; }
    }
    out.push({ from, to: s.to });
  }
  return out.map((c) => ({ ...c, text: text.slice(c.from, c.to).trim() })).filter((c) => /[a-z0-9]/i.test(c.text));
}

/* ------------------------------------------------------------------ */
/* what is left of a clause when the rules on the sheet are taken out  */
/* ------------------------------------------------------------------ */

// "You gain the ability to infuse your strikes with frost." and then the damage
// that means. No rule by itself, where the feature has that damage.
const LEAD = rx("^you (?:gain the ability|learn how|learn) to (?:infuse|channel|imbue|weave|focus) (?:(?!\\b(?:that|which|who|whose|and|so|or|to|if|when|while)\\b)[^\\d.,;]){0,60}?\\byour (?:weapon(?:s|'s)?(?: strikes?| attacks?)?|strikes|attacks)(?: with (?:(?!\\b(?:that|which|who|whose|and|so|or|to|if|when|while)\\b)[^\\d.,;]){1,60})?$");

// What a map or a pair of eyes settles. Each word of such a clause is one of these.
const MAP = new Set(("you your yourself can may could be is are able to up feet foot ft a an the of or and in into onto from within any that which on at by through across over under along between around "
  + 'unoccupied occupied space spaces square creature creatures object objects willing friendly hostile see hear line sight teleport teleports teleporting swap places move moves moving movement walk walking climb jump leap '
  + 'step distance normal difficult nonmagical magical terrain ground surface surfaces ceiling ceilings wall walls vertical upside down liquid liquids air float hover touch touching other another anywhere direction straight '
  + "toward towards away closer farther point area bright dim light darkness shed sheds shedding radius it its this instantly immediately magically also then instead doesn't does not doors door barrier barriers solid opening small tiny no larger than one inch wide").split(' '));
const MOVES = /\b(?:teleport\w*|mov(?:e|es|ing|ement)|climb|jump|leap|terrain|light|darkness|swap|hover|float|step|space|surfaces?)\b/i;
const LIGHTS = rx('(?:shed )?bright light (?:in|out to) an? \\d+-foot[ -]radius,? and dim light for an additional \\d+ feet(?: beyond that)?', 'gi');
const FEET = /\b\d+(?:\s+|-)(?:feet|foot|ft\.?)(?![\w])/gi;

const CONDITION_RE = CONDITIONS.join('|');
const SKILL_RE = Object.keys(SKILLS).join('|');
// What makes a clause ask for a rule, and what it asks for, the first that fits.
const CUES = [
  ['companion', /\b(?:stat(?:istics)? block|companions?|summon\w*|familiars?|steeds?|mounts?|construct|its (?:hit points|armor class|ac)|obeys?)\b/i],
  ['making', /\b(?:craft\w*|infusions?|forge an?|gold pieces?|\d+ gp|brew\w*|recipes?|schematics?)\b/i],
  ['save', /\b(?:saving throws?|sav(?:e|es) dc|(?:failed|successful|successful) saves?|must (?:make|succeed)|succeeds? on|fails?)\b/i],
  ['price', /\b(?:expend\w*|spend\w*|spent|sacrific\w+|costs?|spell slots?|hit (?:dice|die)|(?:ki|focus|sorcery|psi\w*) points?)\b/i],
  ['uses', rx('\\b(?:(?:once|twice|\\d+ times|\\w+ times) (?:per|between|before|equal)|times equal|times per|number of times|expended uses?|uses? (?:of|equal|when)|again until|(?:short|long) rests?|per (?:short|long)|can\'t (?:use|do) (?:it|so|this)|at dawn|next dawn)\\b')],
  ['dice', /\b(?:\d*d\d+s?|dice|die|damage|hit points?|temporary|heal\w*|regains?|roll(?:s|ed|ing)?|reroll\w*)\b/i],
  ['choice', rx('\\b(?:your choice|of the following|following (?:options|benefits)|options?|(?:choose|select|pick)(?! (?:a|an|one|up to \\w+|any|another|the|\\w+) (?:\\w+ )?(?:creatures?|targets?|points?|spaces?|objects?|foes?|enem\\w+|all(?:y|ies))))\\b')],
  ['amend', rx('\\b(?:increases? (?:to|by)|instead|when(?:ever)? you use (?:your|this)|(?:using|with) your \\w+ feature|also (?:applies|affects)|now|no longer|your \\w+(?: \\w+)? feature)\\b')],
  ['time', rx('\\b(?:while|when(?:ever)?|until|during|duration|for (?:up to )?(?:\\w+|\\d+) (?:rounds?|minutes?|hours?|days?)|as long as|if|at the (?:start|end) of|turns?|rounds?|minutes?|hours?|ends?)\\b')],
  ['sheet', new RegExp(`\\b(?:advantage|disadvantage|resistan\\w+|resistant|immun\\w+|proficien\\w+|expertise|bonus|speed|languages?|darkvision|blindsight|truesight|tremorsense|initiative|armou?r class|ac|critical|cantrips?|spells?|modifier|checks?|reactions?|${CONDITION_RE}|${SKILL_RE})\\b`, 'i')],
];
// A word of the rules without a cue: somebody has to say what it is.
const RULE_WORDS = rx("\\d|\\b(?:you (?:can|may|could|must)|must|should|learn\\w*|know\\w*|gains?|gained|equal\\w*|cannot|can't|counts?|consider\\w*|ignor\\w+|treat\\w*|cast\\w*|attacks?|attacking|doubl\\w+|halve\\w*|half|twice|once|thrice|within|creatures?|targets?|foes?|enem\\w+|all(?:y|ies)|actions?|abilit\\w+|scores?|levels?|features?|require\\w*|need\\w*|benefits?|effects?|unable|able|only|other than|maximum|minimum|feet|foot|weapons?|armou?r|shields?|tools?|items?|magical\\w*|concentrat\\w+|surpris\\w+|hidden|hide|invisible|size|reach|range|understand|speak|breathe|sleep|age|die|dies|dying|dead|death|kill\\w*|harm\\w*|protect\\w*|move\\w*|fly|flying|climb|swim|teleport\\w*|see|sense\\w*|detect\\w*|chang\\w+|becom\\w+|transform\\w*|creat\\w+|grant\\w*|giv\\w+|allow\\w*|let|lets|reduc\\w+|increas\\w+|add\\w*|extra|additional|more|less|each|every|any|never|always)\\b");

const tokens = (s) => s.toLowerCase().split(/[^a-z0-9']+/).filter(Boolean);

/**
 * What the words left over ask for: null (nothing), 'map', or the name of a
 * reason. 'words' is what holds no word of the rules at all. It may be a story,
 * and it may be a rule in a wording nobody listed: a person says which.
 */
function asksFor(rest, lead = false) {
  const left = withoutOpeners(rest);
  if (nothingElse(left) || (lead && LEAD.test(left.replace(/^[\s,]+|[.\s]+$/g, '')))) return null;
  const onMap = left.replace(LIGHTS, ' light ').replace(FEET, ' feet ');
  if (MOVES.test(onMap) && tokens(onMap).every((w) => MAP.has(w)) && !/\bno\b(?!\s+larger)/i.test(onMap) && !/\bsee\s+(?:in|through|into|at)\b/i.test(onMap)) return 'map';
  // The damage somebody resists is no dice of theirs.
  const asks = left.replace(/\b(?:resistan\w+|immun\w+|vulnerab\w+) to [^.,;]*?\bdamage\b/gi, 'resistance');
  const cue = CUES.find(([, re]) => re.test(asks));
  if (cue) return cue[0];
  return RULE_WORDS.test(left) ? 'unread' : 'words';
}

/** May a person say that the table does this? Not where somebody has to remember a number. */
export function tableFits(text) {
  const left = withoutOpeners(plainly(text)).replace(LIGHTS, ' ').replace(FEET, ' ');
  return !['making', 'save', 'price', 'uses', 'dice'].some((k) => CUES.find(([n]) => n === k)[1].test(left))
    && !rx('\\d|\\bbonus (?:to|equal)|\\bequal to|\\bmodifier\\b|\\b(?:for|per|each) (?:\\w+ )?(?:rounds?|minutes?|hours?)|\\bdoubled?\\b|\\bhal(?:f|ved?)\\b|\\btwice\\b').test(left);
}

/* ------------------------------------------------------------------ */
/* the rules that stand on the sheet                                   */
/* ------------------------------------------------------------------ */

// Help for friends is for the test fights: no rule of the sheet, so it makes no feature live.
const live = (effects) => (effects || []).filter((e) => e && e.type !== 'narrative_only' && e.type !== 'friend_help');
/** The rules of a feature that count: ticked on the bench, or saved. */
const rulesOn = (f) => live(f.suggestions ? f.suggestions.filter((s) => isOn(s)).map((s) => s.effect) : f.effects);

/** Is a spell there, or did the DM leave it out for good? Nothing waits for that one. */
const isHere = (n, have) => have.spells.has(spellNow(n, have.spells)) || have.leftOut.has(keyOf(n));
/** Those of a rule that are not. */
const notHere = (e, have) => Object.values(e.byLevel).flat().filter((n) => !isHere(n, have)).map((n) => spellNow(n, have.spells));

/** Why a rule on the sheet does nothing, by the name of a reason, or null when it acts. */
function idle(e, have, level) {
  if (!EFFECT_TYPES[e.type]) return 'sheet';
  if (effectProblems(e).length) return e.type === 'always_prepared_spells' ? 'choice' : 'unread';
  if (e.requiresToggle && !have.toggles.has(String(e.requiresToggle).split(':')[0])) return 'time';
  // The sheet goes by the level of the whole hero there, and not by that of the class.
  if (e.minLevel > (level || 1)) return 'sheet';
  switch (e.type) {
    case 'always_prepared_spells':
      return Object.values(e.byLevel).flat().every((n) => isHere(n, have)) ? null : 'spell';
    case 'action_option': case 'damage_rider': case 'hit_effect': case 'self_help': case 'toggle': return e.cost?.resource && !have.pools.has(e.cost.resource) ? 'price' : null;
    // A second pool of the class's own name would stand on the sheet twice.
    case 'resource': return have.classPools.has(e.name) ? 'uses' : null;
    case 'proficiency': return (e.kind === 'skill' && (e.values || []).some((v) => !SKILLS[String(v).toLowerCase()]))
      || !/^(?:skill|tool|save|armor|weapon)$/.test(e.kind) ? 'sheet' : null;
    case 'ability_substitution': return (e.scope || []).join() === 'unarmored_defense' && !have.formulas.has(e.replace) ? 'sheet' : null;
    case 'trigger': return e.on === 'nat_roll' && have.tables ? null : 'sheet';
    case 'advantage_rule': return e.when ? 'time' : null;
    default: return null;
  }
}

/** Does it work by itself, or does somebody press? A button with no price is only its words. */
const stateOf = (e) => (e.type === 'reaction_option' || (e.type === 'action_option' && !e.cost) ? 'table'
  : ['action_option', 'resource', 'roll_table', 'toggle', 'damage_rider', 'hit_effect', 'self_help'].includes(e.type) ? 'press' : 'self');

const called = (e) => e.key || e.name || null;
/** The rule an answer points at: that kind and name, else the only one of its kind. */
function pointedAt(by, rules) {
  const kin = rules.filter((e) => e.type === by?.type);
  return kin.find((e) => by.name && called(e) === by.name) || (kin.length === 1 && (!by.name || !called(kin[0]) || by.renamed) ? kin[0] : null);
}

const TWICE = rx('(?:you can )?attack (?:twice|three times|four times),? (?:instead of once,? |rather than once,? )?when(?:ever)? you take the attack action(?: on your turn)?(?=[.,;]|$)');
/**
 * What the sheet does from a feature's own words, with no rule beside it:
 * derive.js, attacksPerAction and trainingOf(). It looks at the name alone and
 * gives the attacks all day, so nothing else may stand in the sentence.
 */
function fromWords(f, text) {
  if (!/^((Two|Three) )?Extra Attacks?\b/i.test(f.name || '')) return [];
  return sentencesOf(text).flatMap((s) => {
    const m = TWICE.exec(s.text);
    return m && nothingElse(s.text.replace(m[0], ' ')) ? [[s.from + m.index, s.from + m.index + m[0].length]] : [];
  });
}
/** Lists of spells under the names of today, so that a record of an older reader is still the same. */
const oneName = (e) => (e?.type === 'always_prepared_spells' && e.byLevel
  ? { ...e, byLevel: Object.fromEntries(Object.entries(e.byLevel).map(([l, names]) => [l, [].concat(names).map((n) => spellNow(n))])) } : e);
const trains = (e) => e.type === 'proficiency' && (e.kind === 'armor' || e.kind === 'weapon');

/* ------------------------------------------------------------------ */
/* the count                                                           */
/* ------------------------------------------------------------------ */

/**
 * What this subclass and its class have to point at. A class is named by its
 * id, or given as its record: a class of the table's own (store.js sources())
 * brings the pools and the switches of its own features, as the sheet has them.
 */
function whatThereIs(brew, { spells = [], classes = CLASSES, leftOut = [] } = {}) {
  const id = String(brew.class || '').toLowerCase();
  const rules = (brew.features || []).flatMap(rulesOn);
  const own = [...classes].find((c) => c && typeof c === 'object' && c.custom && c.id === id);
  const ownRules = (Array.isArray(own?.features) ? own.features : []).flatMap((f) => (Array.isArray(f?.effects) ? f.effects : [])).filter((e) => e && typeof e === 'object');
  const classPools = new Set([...CLASS_POOLS.filter((p) => p.classes.includes(id)).map((p) => p.name), ...ownRules.filter((e) => e.type === 'resource').map((e) => e.name)]);
  return {
    known: [...classes].some((c) => (c && typeof c === 'object' ? c.id : c) === id),
    spells: new Set([...spells].map((s) => s?.name || s)),
    leftOut: new Set([...leftOut].map(keyOf)),
    classPools,
    pools: new Set([...classPools, ...rules.filter((e) => e.type === 'resource').map((e) => e.name)]),
    toggles: new Set([...[...rules, ...ownRules].filter((e) => e.type === 'toggle').map((e) => e.key), ...(id === 'barbarian' ? ['rage'] : [])]),
    tables: rules.some((e) => e.type === 'roll_table'),
    formulas: new Set([...rules.filter((e) => e.type === 'ac_formula').flatMap((e) => [e.ability || 'dex', e.secondAbility]),
      ...({ monk: ['dex', 'wis'], barbarian: ['dex', 'con'] }[id] || [])].filter(Boolean)),
  };
}

function rulesIn(f, guesses, have) {
  const text = plainly(f.text);
  const rules = rulesOn(f);
  const own = rules.map(ownBack);
  const said = f.said && typeof f.said === 'object' ? f.said : {};
  // Each reading, beside the rule on the sheet that came of it.
  const readings = guesses.filter((g) => g.spans).map((g) => {
    const i = own.findIndex((e) => same(oneName(e), oneName(g.effect)));
    const effect = i >= 0 ? rules[i] : trains(g.effect) && !g.held ? g.effect : null;
    const why = g.held ? g.limit : effect ? idle(effect, have, f.level) : g.confidence >= 0.5 ? 'yes' : 'unread';
    return { ...g, effect: effect || g.effect, on: Boolean(effect), why };
  });
  const meets = (c, [a, b]) => a < c.to && b > c.from;
  const without = (c, spans) => {
    const letters = [...text.slice(c.from, c.to)];
    for (const [a, b] of spans) for (let i = Math.max(a, c.from); i < Math.min(b, c.to); i += 1) letters[i - c.from] = ' ';
    return letters.join('');
  };
  const words = fromWords(f, text);

  const judge = (c, i, all) => {
    const answer = said[c.key];
    if (answer?.by) {
      const e = pointedAt(answer.by, rules);
      const bad = e ? idle(e, have, f.level) : null;
      if (e && !bad) return { state: stateOf(e), by: e.type };
      if (bad) return { state: 'missing', why: bad };
    }
    const mine = readings.filter((r) => r.spans.some((s) => meets(c, s)));
    const good = mine.filter((r) => r.on && !r.why);
    const bad = mine.filter((r) => !good.includes(r));
    // One stretch of words that makes two rules is covered by both or not at all.
    const covers = (list) => list.flatMap((r) => r.spans).filter((s) => !bad.some((r) => !list.includes(r) && r.spans.some((t) => t[0] < s[1] && t[1] > s[0])));
    const spans = [...covers(good), ...words].filter((s) => meets(c, s));
    const rest = asksFor(without(c, spans), i < all.length - 1 && rules.some((e) => e.type === 'damage_rider'));
    const by = good.filter((r) => r.spans.some((s) => spans.includes(s) && meets(c, s))).map((r) => r.effect);
    const states = [...by.map(stateOf), ...(words.some((s) => meets(c, s)) ? ['self'] : [])];
    // A place beside a rule that is always on is a limit of it: "In darkness, you have ...".
    if (rest === null || (rest === 'map' && !states.includes('self'))) {
      if (!states.length) return { state: rest === 'map' ? 'table' : 'words' };
      return { state: states.includes('press') ? 'press' : states.includes('table') ? 'table' : 'self', by: by[0]?.type };
    }
    // Asked of a person only where nothing in it counts.
    if (answer === 'words' || (answer === 'table' && tableFits(c.text))) return { state: answer };
    const spell = bad.find((r) => r.on && r.why === 'spell');
    if (spell) {
      return { state: 'missing', why: 'spell', spells: notHere(spell.effect, have) };
    }
    const then = asksFor(without(c, mine.filter((r) => r.why !== 'unread').flatMap((r) => r.spans)));
    if (bad.length && (then === null || then === 'map' || then === 'words' || bad[0].why === 'limit' || then === bad[0].why)) return { state: 'missing', why: bad.find((r) => r.why !== 'yes')?.why || bad[0].why };
    if (rest === 'words') return { state: 'missing', why: 'unread', ...(states.length ? {} : { next: 'words' }) };
    return { state: 'missing', why: rest === 'map' ? 'limit' : rest };
  };

  const clauses = clausesOf(text).map((c) => ({ ...c, key: clauseKey(c.text) }));
  const judged = clauses.map(judge);
  // Uses beside a rule that is always on, and no button that spends them: the rule has them all day.
  const spends = rules.some((e) => ['action_option', 'reaction_option', 'damage_rider', 'toggle', 'hit_effect', 'self_help'].includes(e.type));
  const always = judged.some((r) => r.state === 'self');
  const out = clauses.map((c, i) => {
    const got = always && !spends && judged[i].by === 'resource' && !said[c.key] ? { state: 'missing', why: 'uses' } : judged[i];
    const mute = got.state !== 'words' && got.next !== 'words' && !have.known;
    return { key: c.key, text: c.text, ...(mute ? { state: 'missing', why: 'class' } : got) };
  });
  // A table that came beside the words is a rule of its own.
  for (const r of readings) {
    if (clauses.some((c) => r.spans.some((s) => meets(c, s)))) continue;
    const why = r.on ? r.why : r.why || 'yes';
    const spells = why === 'spell' ? notHere(r.effect, have) : null;
    out.push({ key: clauseKey(r.evidence), text: r.evidence, ...(!have.known ? { state: 'missing', why: 'class' }
      : why ? { state: 'missing', why, ...(spells ? { spells } : {}) } : { state: stateOf(r.effect), by: r.effect.type }) });
  }
  // A feature with a name and no words: there is nothing to go by.
  return (out.length ? out : [{ key: clauseKey(f.name || ''), text: '', state: 'missing', why: 'unread' }]).map(next);
}

/**
 * The rules of one feature of `brew`: [{ key, text, state, why?, next?, by?, spells? }].
 * `why` is a key of REASONS, `next` 'yes', 'words', 'write' or 'app', `by` the kind of the rule that carries it.
 * @param {object} sources  { spells: names or records the app has, classes: ids it has, or their records,
 *     leftOut: names of spells this table does without, core/spellshelf.js leftOut() }
 */
export function rulesOf(brew, index, sources) {
  return liveCount(brew, sources).each[index].rules;
}

const none = () => ({ self: 0, press: 0, table: 0, words: 0, missing: 0 });

/**
 * The count of one subclass, on the bench or saved.
 * → { features, live, mapped, rules: { self, press, table, words, missing },
 *     next: { yes, words, write, app }, left: [{ at, feature, key, clause, why, reason, next, spells? }], each: [{ name, live, rules }] }
 */
export function liveCount(brew, sources) {
  const have = whatThereIs(brew, sources);
  const list = Array.isArray(brew.features) ? brew.features : [];
  // Read anew, so that a record saved by an older reader is not trusted for it.
  const read = suggestAll({ ...brew, features: list.map((f) => ({ ...f, text: String(f.text ?? '') })) }, { spells: have.spells.size ? have.spells : null }).features;
  const rules = none();
  const waits = { yes: 0, words: 0, write: 0, app: 0 };
  const left = [];
  const each = list.map((f, at) => {
    const own = rulesIn(f, read[at].suggestions, have);
    for (const r of own) {
      rules[r.state] += 1;
      if (r.state !== 'missing') continue;
      waits[r.next] += 1;
      left.push({ at, feature: f.name, key: r.key, clause: r.text, why: r.why, reason: REASONS[r.why], next: r.next, ...(r.spells ? { spells: r.spells } : {}) });
    }
    return { name: f.name, live: own.every((r) => r.state !== 'missing'), rules: own };
  });
  return { features: list.length, live: each.filter((f) => f.live).length, mapped: list.filter((f) => rulesOn(f).length).length, rules, next: waits, left, each };
}

/**
 * A whole book, or the whole library:
 * → { subclasses, ready, features, live, mapped, rules, next, why: { reason: how many },
 *     spells: { name: how many subclasses wait for it }, each: [{ id, name, ready, ...the count }] }
 */
export function bookCount(brews, sources) {
  const each = (brews || []).map((b) => {
    const count = liveCount(b, sources);
    return { id: b.id, name: b.name, ready: count.features > 0 && count.live === count.features, ...count };
  });
  const sum = (k) => each.reduce((n, c) => n + c[k], 0);
  const rules = none();
  const waits = { yes: 0, words: 0, write: 0, app: 0 };
  const why = {};
  const spells = {};
  for (const c of each) {
    for (const k of Object.keys(rules)) rules[k] += c.rules[k];
    for (const k of Object.keys(waits)) waits[k] += c.next[k];
    for (const l of c.left) why[l.why] = (why[l.why] || 0) + 1;
    for (const n of new Set(c.left.flatMap((l) => l.spells || []))) spells[n] = (spells[n] || 0) + 1;
  }
  return { subclasses: each.length, ready: each.filter((c) => c.ready).length, features: sum('features'), live: sum('live'), mapped: sum('mapped'), rules, next: waits, why, spells, each };
}
