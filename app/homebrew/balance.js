/**
 * "Balance all": many subclasses measured one after another, and what is said
 * of each. The campaigns are in sim/judge.js, the screen in balance-ui.js, and
 * between them is this, which knows neither.
 *
 * A thing to measure is { key, id, name, brew, where, ... }, `brew` as it lies
 * on the bench, and its `status` goes from 'waits' over 'runs' to 'done',
 * 'cannot' (with `why`) or 'failed' (with `why`). 'old' is one that has only an
 * answer of the first campaign or of an older measure, `was`: it is shown by itself, and measured when
 * somebody asks for just that. Its `result` is judge()'s:
 * { against, before, after, axes, applied, check, left, by, sibling, own? }, `left` being what no fight weighs in it
 * and `by` the campaign and the measure it came from. An answer of the written
 * campaign has its own `band`. Nothing here changes a brew.
 *
 * `campaign` of a thing is the test campaign it is measured in, or its id;
 * without it that is the first one. Each says what it weighs, and how far off is
 * still level.
 *
 * Pure but for the lanes and the spells it is given.
 */

import { acceptSuggestions, isOn } from './mapping.js';
import { cap, inWords, ownOf } from '../core/store.js';
import { fingerprint, numberName, readAt, same, withOwnNumbers, writeAt } from './rules.js';
import { notWeighed, notWeighedWords } from '../sim/executable.js';
import { bandOf, byOfKey, idOf, inPoints, isKeptKey, isOlder, isWritten, markOf, olderMarks, rulesFor, WRITTEN } from '../sim/measured.js';
import { hashString } from '../core/rng.js';
import { mainAbilities, traitsOf } from '../sim/closest.js';
import { inFight, spentBy } from '../sim/ownhero.js';
import { BARE, BARE_DOUBT, bareWords, CASTERS, weaponWords } from '../sim/scales/how-good.js';
import { readRolls } from '../core/tilts.js';

/** The band of the first campaign, and of an answer kept without one. Every other answer brings its own: bandOf(). */
export const BAND = bandOf(null);

const many = (n, one, more) => `${n} ${n === 1 ? one : more}`;

/* ------------------------------------------------------------------ */
/* before the measure                                                  */
/* ------------------------------------------------------------------ */

const mapped = (f) => (f.effects || []).filter((e) => e.type !== 'narrative_only');
/**
 * What the simulator knows of spells, { spells, mechanics, notCast? }. Until it is told, no spell counts: Light and Knock are in no fight.
 * `notCast` is only for a written campaign, and only who asks for one says it: the first takes it from nobody.
 */
let book = { spells: [], mechanics: {} };
export const useSpells = (known) => { book = { ...known, notCast: known.notCast || book.notCast }; };

/** Of how many features the measure knows something: { all, mapped, counted }. `idle`, out of an answer: those that changed nothing when they were played, by their place. */
export function countsOf(brew, campaign = null, idle = []) {
  const { features } = acceptSuggestions(brew);
  const spent = spentBy(features, book, campaign);
  return { all: features.length, mapped: features.filter((f) => mapped(f).length).length,
    counted: features.filter((f, i) => !idle.includes(i) && mapped(f).some((e) => inFight(e, spent, book, campaign))).length };
}
/** So little of it was in the measure that its answer says little about the subclass. */
export const isThin = ({ all, counted }) => counted * 2 < all;

/**
 * Blow for blow the same campaigns as its sibling: no rule of it was ever used,
 * such as an armour class for whoever wears no armour, on somebody who does.
 */
export const isUnseen = ({ after, axes }) => after === 0 && Object.values(axes || { none: 1 }).every((n) => n === 0);

/** Every fight went as it goes for its class without it: judge() played it so, feature by feature. */
const isIdle = ({ brew, result, campaign }) => Boolean(result.idle?.length) && !countsOf(brew, campaign, result.idle).counted;

const ON_WEAPONS = new Set(['damage_rider', 'attack_bonus', 'damage_bonus', 'extra_attack', 'extra_attacks', 'crit_range', 'unarmed_strike']);
const onWeapons = (e) => ON_WEAPONS.has(e.type) || (e.type === 'ability_substitution' && Boolean(e.scope?.length) && e.scope.every((s) => s === 'attack')) ||
  (e.type === 'advantage_rule' && (readRolls(e.on) || []).every((k) => k.startsWith('attack')));
/** Does its hero cast spells in a fight and seldom strike? `own` holds a class of the user's own. */
const isCaster = (brew, own) => (own?.cls ? ['full', 'short'].includes(traitsOf(own.cls).magic) && Boolean(own.cls.spellList?.length)
  : CASTERS.includes(String(brew.class).toLowerCase()));
/**
 * What it does to attacks with a weapon, where the written campaign hardly sees
 * it: on a spellcaster. { names: the features, most: is so little left without
 * them that the answer says little }.
 */
function weaponsOf({ brew, campaign, own }) {
  if (!isWritten(campaign) || !isCaster(brew, own)) return { names: [], most: false };
  const { features } = acceptSuggestions(brew);
  const spent = spentBy(features, book, campaign);
  const felt = features.map((f) => ({ name: f.name, rules: mapped(f).filter((e) => inFight(e, spent, book, campaign)) }));
  const some = felt.filter((f) => f.rules.some(onWeapons));
  const other = felt.filter((f) => f.rules.some((e) => e.type !== 'resource' && !onWeapons(e))).length;
  return { names: some.map((f) => f.name), most: some.length > 0 && other * 2 < features.length };
}
const isOver = (result) => result.after > bandOf(result) || result.before > bandOf(result);
/** Is most of it attacks with a weapon that were hardly seen? One that came out strong was seen well enough. */
const isHardlySeen = (item) => !isOver(item.result) && weaponsOf(item).most;

/** Was it measured beside a hero with no subclass, because no fight shows what the standard one gives? */
const standsBare = ({ brew, result, campaign }) => !result.own && isWritten(campaign) && BARE.includes(String(brew.class).toLowerCase());
/**
 * What else is to be known of its answer: that its rules for weapons are hardly
 * seen, and that it stood beside a hero with no subclass. Sentences, or none. The
 * list, the bench, the printed page and the guide all say them, beside thinWords().
 */
export function cautionsOf(item) {
  const { result } = item;
  const { names } = weaponsOf(item);
  const strong = isOver(result);
  return [names.length && weaponWords(inWords(names), names.length, strong),
    standsBare(item) && bareWords(result.against, strong)].filter(Boolean);
}

/** Why its answer says little about it, in words, or ''. The list and the bench say the same. */
export function thinWords(item) {
  const { brew, result, campaign } = item;
  if (!result.own && isUnseen(result)) return 'It played every fight just as the other did, so no rule of it was ever used. This does not say that it is balanced.';
  if (isIdle(item)) return 'It played every fight just as its class does without it, so no rule of it was ever used. This does not say that it is balanced.';
  return isThin(countsOf(brew, campaign, result.idle)) ? 'Less than half of it was measured, so this does not say that it is balanced.'
    : isHardlySeen(item) ? 'Most of it is hardly seen in these fights.' : '';
}

/** Why nobody can play it, whatever its features are, in words, or null. */
export function whyNoClass(brew, siblings, own = null) {
  const other = brew.class ? null : brew._otherClass;      // one the page names, and Build does not have
  if (!brew.class && !other) return 'Its class is not known. Open it and choose the class.';
  if (own && !mainAbilities(own.cls).length) return `Its class ${own.cls.name} does not say its main ability, so nobody can play it.`;
  if (!own && !siblings[String(other || brew.class).toLowerCase()]) {
    return `Its class is ${other ? classTitle(other) : cap(String(brew.class))}, and the rules of the app have no subclass of that class to measure it against.`;
  }
  return null;
}

/** A class's name without its article, its capitals and its marks, in any letters. */
const bareClass = (s) => String(s || '').normalize('NFC').toLowerCase().replace(/^\s*the\s+/, '').replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '');
/** Is this name, as a book writes it, that of this class? "The Soot Reaver" and `soot-reaver` are one. `bookName` is what a saved class was called where it was read, whatever the DM calls it. */
export const isThatClass = (name, cls) => Boolean(bareClass(name)) && [cls?.id, cls?.name, cls?.title, cls?.bookName].some((x) => x && bareClass(x) === bareClass(name));
/**
 * The name of a missing class as people read it: the title it has in its book, or else the
 * name the subclass gives with one capital to each word. That one may come from door.js as "King'S Hand".
 */
export function classTitle(name, rows = []) {
  const row = rows.find((c) => c && isThatClass(name, c));
  const said = String(row?.title || row?.name || name || '').normalize('NFC').trim();
  if (row) return cap(said.replace(/^the\s+/i, ''));
  return said.replace(/(?<=\p{L}['\u2019])[A-Z](?!\p{L})|(?<=(?![A-Za-z])\p{L})[A-Z](?!\p{Lu})/gu, (c) => c.toLowerCase())
    .replace(/(?<![\p{L}\p{N}'\u2019])\p{Ll}/gu, (c) => c.toUpperCase());
}
/** Those a list could not measure because the app does not have their class: [{ name, doc, items }], one for each class of each book. */
export function missingClasses(items) {
  const all = new Map();
  for (const x of items.filter((i) => i.status === 'cannot' && i.whyCode === 'class')) {
    const key = `${bareClass(x.brew._otherClass)}|${x.doc || ''}`;
    if (!all.has(key)) all.set(key, { name: classTitle(x.brew._otherClass, [x.classRow]), doc: x.doc || null, items: [] });
    all.get(key).items.push(x);
  }
  return [...all.values()];
}
/** Those whose class is saved and does not say its main ability: [{ id, items }], one for each class. */
export function withoutMain(items) {
  const all = new Map();
  for (const x of items.filter((i) => i.status === 'cannot' && i.whyCode === 'main')) all.set(x.own.cls.id, [...(all.get(x.own.cls.id) || []), x]);
  return [...all].map(([id, its]) => ({ id, items: its }));
}
/** One of a list as it was asked for, without what became of it there. */
export const askedFor = ({ status, why, whyCode, isShort, own, campaign, ...item }) => item;
/** The class of a page is only a guess from its words, and nobody has said yes to it. */
export const isClassGuess = (brew) => brew._classSure === false && Boolean(brew.class) && (!brew._was || brew._was.class === brew.class);

/** Why there is nothing to measure, in words, or null. `siblings` is SIBLING of sim/tune.js, `own` what withOwn() gives. */
export function whyNot(brew, siblings, own = null, campaign = null) {
  if (!brew.features?.length) return 'There is no feature in it.';
  const why = whyNoClass(brew, siblings, own);
  if (why) return why;
  const n = countsOf(brew, campaign);
  if (!n.mapped) return `${n.all === 1 ? 'Its one feature is' : `None of its ${n.all} features is`}${n.all === 1 ? ' not' : ''} mapped to a rule, so there is nothing to measure. Open it to add rules by hand.`;
  const left = n.counted ? [] : notWeighed(acceptSuggestions(brew), null, book, campaign);
  const fresh = n.counted ? '' : newRules(brew).words;
  if (left.length || fresh) return leftWords(brew, left);
  if (!n.counted) return `${many(n.mapped, 'feature is', 'features are')} mapped, but only to rules no fight shows, such as a skill.`;
  return null;
}

/**
 * What an answer belongs to. The dice go by the seed alone: a subclass and its
 * sibling meet the same foes with the same dice, and two of the same rules under
 * two ids come out the same. The id is in it because it is the same thing that
 * is looked for again, and kept or gone back from.
 */
export function keyOf(brew) {
  const text = `${brew.id}|${fingerprint(brew)}`;
  return `${hashString(text).toString(36)}-${hashString(`${text}|again`).toString(36)}-${text.length}`;
}

/**
 * The user's own class with this name or id, or null: the record as Build and
 * the sheet have it (store.js ownOf), so that what is measured is what is played.
 * One with the id of a class of the rules is none of the user's own. The very name
 * comes first, then one that isThatClass() takes for it, and then one that was given another name than its book has.
 */
export function ownClassOf(name, homebrew) {
  if (!name) return null;
  const mine = ownOf((homebrew || []).filter((h) => h?.features), 'class');
  return mine.find((h) => [h.id, String(h.name).toLowerCase()].includes(String(name).toLowerCase()))
    || mine.find((h) => isThatClass(name, { id: h.id, name: h.name })) || mine.find((h) => isThatClass(name, h)) || null;
}

/**
 * A subclass of a class of the user's own is measured by the level of that
 * class, so it takes the class with it and all its subclasses, those of the
 * list and those saved, with the numbers their author wrote. `mark` says which
 * class and which subclasses an answer was for.
 */
export function withOwn(items, homebrew, siblings) {
  const known = new Map();
  const ownOf = (id) => {
    const cls = siblings[id] ? null : ownClassOf(id, homebrew);
    if (!cls) return null;
    const mine = [...items.map((x) => x.brew), ...homebrew].filter((b) => b && (b.kind || 'subclass') === 'subclass' && !b._error && b.features && String(b.class).toLowerCase() === id);
    const subs = [...new Map(mine.reverse().map((b) => [b.id, b])).values()].sort((a, b) => (a.id < b.id ? -1 : 1))
      .map((b) => withOwnNumbers(b.features.some((f) => f.suggestions) ? acceptSuggestions(b) : b));
    const text = JSON.stringify([cls, subs.map((s) => [s.id, s.features.map((f) => [f.name, f.level, f.text, f.effects])])]);
    return { cls, subs, mark: `${hashString(text).toString(36)}-${hashString(`${text}|again`).toString(36)}` };
  };
  return items.map((item) => {
    const id = String(item.brew?.class || '').toLowerCase();
    if (!known.has(id)) known.set(id, id ? ownOf(id) : null);
    return known.get(id) ? { ...item, own: known.get(id) } : item;
  });
}
/** What its answer is kept under: with the campaign and the measure, so that another of either is another answer. */
export const answerKey = (item, mark = markOf(item.campaign)) => `${mark}-${item.own ? `${item.key}-${item.own.mark}` : item.key}`;

/** What a fight cannot show of one of a class of the user's own, with its reason: sentences, or none. Not judged is not weak. */
export const notJudgedWords = (own) => [own.notJudged, !own.judged && 'So nothing is said of it: this does not mean that it is weak, or strong.'].filter(Boolean);

/** What was said of an item by the measure it had before, in one sentence. Its number is its own: it goes by the band of then, and offers nothing. */
export function oldWords({ was }) {
  if (was.own) return was.own.line;
  return `Then, against ${was.against}: ${offWords(was.before, was.left, bandOf(was))}. Within ${Math.round(bandOf(was) * 100)}% counted as no large difference.`;
}

/* ------------------------------------------------------------------ */
/* after it                                                            */
/* ------------------------------------------------------------------ */

const ruleAt = (brew, at) => brew.features[at.featureIndex].suggestions.filter((s) => isOn(s))[at.effectIndex];

/** Did a person write this number, and not the page? */
function byHand(brew, at) {
  const feature = brew.features[at.featureIndex];
  const rule = ruleAt(brew, at);
  // Read from words a person wrote: the page said something else, or nothing.
  const written = feature.byHand?.text || feature.byHand?.added || feature._new || (feature._was && (feature.text ?? null) !== feature._was.text);
  if (rule.effect.ownNumbers && at.path in rule.effect.ownNumbers) return false;     // the last balance did
  if (rule.was || written) return true;                                                       // changed on the bench just now
  if (feature.mappingStatus !== 'hand') return Boolean(rule.own && rule.added);
  return !rule.guess ? Boolean(rule.own) : !same(readAt(rule.guess, at.path), readAt(rule.effect, at.path));
}

/** Each number that would move, once, from where it is to where it ends: [{ feature, what, from, to, hand }]. */
export function changesOf(brew, result) {
  const out = new Map();
  for (const { at, from, to } of result.applied) {
    const key = JSON.stringify(at);
    if (out.has(key)) { out.get(key).to = to; continue; }
    out.set(key, { feature: brew.features[at.featureIndex].name, what: numberName(at.path), from, to, hand: byHand(brew, at) });
  }
  // Up and down again is no change.
  return [...out.values()].filter((c) => !same(c.from, c.to));
}

/** What withBalance() of rules.js asks for. */
export function tunedOf(brew, result) {
  const variant = structuredClone(acceptSuggestions(brew));
  for (const { at, to } of result.applied) writeAt(variant.features[at.featureIndex].effects[at.effectIndex], at.path, to);
  return { applied: result.applied, variant, by: result.by };
}

/** Does this number make a subclass stronger as it grows? Average of the dice, and a cost counts the other way. */
function strength(path, value) {
  if (path === 'cost.amount') return -value;
  if (Array.isArray(value)) return value.length;
  const dice = /^(\d+)d(\d+)$/.exec(value);
  return dice ? (dice[1] * (Number(dice[2]) + 1)) / 2 : Number(value);
}
/** Too strong and made stronger, or too weak and made weaker. The dice of a few campaigns do that. */
export const isWrongWay = ({ before, applied }) => {
  const ends = new Map();
  for (const { at, from, to } of applied) { const key = JSON.stringify(at); ends.set(key, { path: at.path, from: ends.get(key)?.from ?? from, to }); }
  return [...ends.values()].some((c) => (strength(c.path, c.to) - strength(c.path, c.from)) * before > 0);
};
/** Nearer by no more than this is the dice, in the campaign the answer came from. */
const deadbandOf = (result) => (rulesFor(result.by?.campaign) || rulesFor()).deadband;
/**
 * Did the change do any good in campaigns the search never saw? It was off
 * there too, the same way, and is nearer to level with the new numbers.
 */
export const isConfirmed = (result) => Boolean(result.check) && Math.abs(result.check.before) > bandOf(result) && result.check.before * result.before > 0
  && Math.abs(result.check.before) - Math.abs(result.check.after) > deadbandOf(result);
export const isStillOff = (result) => Math.max(Math.abs(result.after), Math.abs(result.check?.after || 0)) > bandOf(result);

/**
 * Where a thing stands in the list:
 *   change    numbers would move
 *   unsure    numbers moved in the search, and played again it did no good
 *   level     balanced already, and enough of it was in the measure to say so
 *   atleast   under, but something in it is not weighed that its sibling has not, so
 *             nobody can say that it is weak, and no number is made stronger for it
 *   thin      nothing to move, and too little of it was measured, or none, to call it balanced
 *   off       not level, and no number that would help
 *   held      not level, and no number was tried: across.js says why
 *   unjudged  of a class of the user's own, and no fight can play it as itself, or it
 *             is the only subclass, with nothing to be balanced against
 *   cannot, failed, waits
 *   old       it has an answer of the first campaign or of an older measure, and none of today's
 */
export function groupOf(item) {
  if (['cannot', 'failed', 'old'].includes(item.status)) return item.status;
  if (item.status !== 'done') return 'waits';
  const { own } = item.result;
  if (own && (!own.judged || own.hold === 'alone')) return 'unjudged';
  if (changesOf(item.brew, item.result).length) return isConfirmed(item.result) ? 'change' : 'unsure';
  if (isThin(countsOf(item.brew, item.campaign, item.result.idle)) || (!own && isUnseen(item.result)) || isHardlySeen(item)) return 'thin';
  if (Math.abs(item.result.after) <= bandOf(item.result)) return 'level';
  if (isFloor(item.result)) return 'atleast';
  return own?.hold ? 'held' : 'off';
}

/** Under, and something in it is not weighed that its sibling has not: at least level, then. */
export const isFloor = (result) => result.after < -bandOf(result) && Boolean(result.left?.length);

/** Why a change is for a person to look at, and not for "Keep all": sentences, or none. */
export function doubtsOf(item) {
  const { brew, result, campaign } = item;
  return [
    isClassGuess(brew) && 'Its class is a guess from the words on the page.',
    result.back && 'You went back to your own numbers.',
    changesOf(brew, result).some((c) => c.hand) && 'A number in it is your own.',
    isThin(countsOf(brew, campaign, result.idle)) && 'Less than half of it was measured, so the change may only make up for what is missing.',
    result.before > 0 && standsBare(item) && BARE_DOUBT,
    result.before < 0 && weaponsOf(item).names.length && 'What it does to attacks with a weapon is hardly seen here, so the change may only make up for that.',
    isWrongWay(result) && (result.before > 0 ? 'It came out too strong, and this should make it stronger still.' : 'It came out too weak, and this should make it weaker still.'),
    isStillOff(result) && 'It is still not level after the change.',
  ].filter(Boolean);
}
/** May "Keep all" take it? */
export const inKeepAll = (item) => !item.kept && groupOf(item) === 'change' && !doubtsOf(item).length;

/**
 * 0.39 -> "39% over". The average of damage and toughness, so it is no 39% more damage.
 * With something `left` that is not weighed it is never called under. Near its `band`, when that is told, with a decimal.
 */
export function offWords(n, left = [], band = null) {
  const by = Number(inPoints(n, band));
  if (by && n < 0 && left?.length) return `at least level (${by}% under without what is not weighed)`;
  return by ? `${by}% ${n > 0 ? 'over' : 'under'}` : 'level';
}

const AXES = { dDmg: ['it does less damage', 'it does more damage'], dSurv: ['the hero goes down more often', 'the hero goes down less often'] };
/** The written campaign has three parts, and its toughness is the harm that lands on the hero. */
const AXES_WRITTEN = { dDmg: AXES.dDmg, dSurv: ['the hero takes more harm', 'the hero takes less harm'], dCtl: ['it keeps less harm off its friends', 'it keeps more harm off its friends'] };
/** What most of a difference comes from, or null when it is level. */
export function mostly(result) {
  if (Math.abs(result.after) <= bandOf(result) || !result.axes) return null;
  const [axis, n] = Object.entries(result.axes).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))[0];
  return `Mostly because ${('dCtl' in result.axes ? AXES_WRITTEN : AXES)[axis][n > 0 ? 1 : 0]}.`;
}

/**
 * A subclass saved by an older version, in whose words the app now finds help for friends: that rule is
 * offered on the bench, and not ticked unasked. { names, words }, words '' when there is none.
 */
export function newRules(brew) {
  const names = (brew.features || []).filter((f) => f.mappingStatus !== 'hand' && (f.suggestions || []).some((s) => s.on === false && s.effect.type === 'friend_help')
    && !f.suggestions.some((s) => isOn(s) && s.effect.type === 'friend_help')).map((f) => f.name);
  return { names, words: names.length ? `A new rule was found for ${inWords(names)}: help for friends. Open it and tick it.` : '' };
}
/** What no fight weighs, without those of which the reason is only that their new rule is not ticked, and those after it. */
export function leftWords(brew, left) {
  const { names, words } = newRules(brew);
  return [notWeighedWords((left || []).filter((x) => !names.includes(x.name))), words].filter(Boolean).join(' ');
}

/** What the measure saw of it: "3 of its 6 features are in the measure. 2 are not mapped..." */
export function seenWords(brew, campaign = null, idle = []) {
  const { all, mapped: known, counted: could } = countsOf(brew, campaign);
  const { counted } = countsOf(brew, campaign, idle);
  if (counted === all) return `${all === 1 ? 'Its one feature is' : `All ${all} features are`} in the measure.`;
  const left = [all - known ? `${all - known} not mapped` : '', known - could ? `${known - could} with rules no fight shows` : '', could - counted ? `${could - counted} that changed nothing in any fight` : ''].filter(Boolean);
  return `${counted} of its ${all} features ${counted === 1 ? 'is' : 'are'} in the measure. Left out: ${inWords(left)}.`;
}

/* ------------------------------------------------------------------ */
/* the run                                                             */
/* ------------------------------------------------------------------ */

/** What a lane throws when it was stopped, and when it can do no more. */
export const STOPPED = 'stopped';
export const CLOSED = 'closed';

/**
 * What is still good of the answers a device kept: [[key, result]], each by the
 * mark of its own key. Neither another version of the app nor another campaign
 * throws an answer away, and one of an older measure of a written campaign stays
 * as an old one. What has no mark goes, or a measure of the first campaign from
 * before its last.
 */
export const currentRows = (rows) => (Array.isArray(rows) ? rows : []).filter((r) => Array.isArray(r) && r[1] && isKeptKey(r[0]));

/** Those of the kept rows that are old for whoever measures in `campaign`, and have no answer of today there. */
export function oldAnswers(rows, campaign) {
  const all = new Set(rows.map(([key]) => key));
  const today = `${markOf(campaign)}-`;
  return rows.filter(([key]) => { const mark = olderMarks(campaign).find((m) => key.startsWith(`${m}-`)); return mark && !all.has(today + key.slice(mark.length + 1)); });
}

/** Keep `result` in this Map. When there is room for `most` only, the oldest of an older measure goes first, and then the oldest of a campaign that is not the chosen one. */
export function keepRow(rows, key, result, most, campaign = null) {
  rows.delete(key);
  rows.set(key, result);
  const mark = `${markOf(campaign)}-`;
  const past = olderMarks(campaign);
  const isPast = (k) => past.some((m) => k.startsWith(`${m}-`)) || Boolean(byOfKey(k) && isOlder(byOfKey(k)));
  while (rows.size > most) {
    const old = [...rows.keys()].filter((k) => k !== key);
    rows.delete(old.find(isPast) ?? old.find((k) => !k.startsWith(mark)) ?? old[0]);
  }
}

/**
 * A list that is worked off. `openLanes()` gives [{ measure(brew, sibling, own,
 * campaign), close() }]; `cache` has get and set, by answerKey(); `changed(what)` is told of
 * every step. Stopped and started again it goes on where it was.
 *
 * What is added is measured in the first campaign, or in the one add() is told.
 * One of a class of the user's own is measured in the written campaign where a
 * DM's own is chosen: the bands between classes are worked out for no DM's own.
 * Its answer says so in `by`.
 *
 * One that has only an answer of the first campaign, or of an older measure of
 * this one, is not measured by that: it is 'old', with the newest of them, until again() is called, or it is added with `anew`. What still
 * waited after a stop is `put off` meanwhile, until start() or add() asks for it. `each` is how
 * long one takes, in milliseconds, till this run knows better.
 */
export function makeRun({ openLanes, siblings, cache, changed = () => {}, each: guess = null }) {
  const items = [];
  const known = new Map();      // campaign and class -> what its sibling came to there, and it is measured once
  const asking = new Set();     // the classes whose sibling is being measured now
  let lanes = null;
  let waiting = [];
  let took = [];                // milliseconds of each, for the time that is left
  const classOf = (item) => `${markOf(item.campaign)}|${item.own?.mark || String(item.brew.class).toLowerCase()}`;
  const wake = () => { const all = waiting; waiting = []; all.forEach((go) => go()); };

  const before = (item) => olderMarks(item.campaign).map((mark) => cache.get(answerKey(item, mark))).find(Boolean) || null;

  function add(more, chosen = null, anew = false) {
    for (const one of more) {
      const { campaign: _, ...rest } = one;
      const item = chosen ? { ...rest, campaign: one.own && isWritten(chosen) ? WRITTEN : chosen } : rest;
      const twice = items.find((x) => x.key === item.key && x.where === item.where && idOf(x.campaign) === idOf(item.campaign));
      const why = item.why || whyNot(item.brew, siblings, item.own, item.campaign);
      // Its class says its main ability by now, or was put right in another way.
      if (twice?.status === 'cannot' && !why) items.splice(items.indexOf(twice), 1);
      else if (twice) { twice.putOff = false; if (anew && twice.status === 'old') Object.assign(twice, item, { status: 'waits' }); continue; }
      const forClass = why && !item.why && why === whyNoClass(item.brew, siblings, item.own);
      const whyCode = !forClass ? null : item.own ? 'main' : item.brew._otherClass ? 'class' : null;
      const isShort = Boolean(why) && !forClass && !item.why;       // it has too few rules to be measured
      // Its class was saved since, or it was opened and given one: what stood here for want of a class is over.
      const old = items.findIndex((x) => x.whyCode === 'class' && x.id === item.id && x.where === item.where && x.doc === item.doc && x.key !== item.key);
      if (old >= 0) items.splice(old, 1);
      const had = why ? null : cache.get(answerKey(item));
      const was = why || had ? null : before(item);
      items.push({ ...item, ...(was ? { was } : {}), ...(why ? { status: 'cannot', why, ...(whyCode ? { whyCode } : {}), ...(isShort ? { isShort } : {}) } : had ? { status: 'done', result: had } : { status: was && !anew ? 'old' : 'waits' }) });
    }
    wake();
  }

  const isNext = (x) => x.status === 'waits' && !x.putOff;
  /** The next one whose class is known or that nobody asks for: the second lane need not do it too. */
  const next = () => items.find((x) => isNext(x) && (known.has(classOf(x)) || !asking.has(classOf(x))));

  async function work(lane, mine) {
    while (lanes === mine) {
      const item = next();
      if (!item) {
        if (!items.some(isNext)) return;
        // eslint-disable-next-line no-await-in-loop
        await new Promise((go) => { waiting.push(go); });
        continue;
      }
      const cls = classOf(item);
      const asks = !known.has(cls);
      if (asks) asking.add(cls);
      // An answer goes by the rules it was asked for, so they may not move under it.
      const moved = () => keyOf(item.brew) !== item.key && Object.assign(item, { status: 'failed', why: 'It was changed while the list was worked off. Balance it again.' });
      if (moved()) { if (asks) asking.delete(cls); wake(); changed('step'); continue; }
      item.status = 'runs';
      changed('step');
      const t0 = Date.now();
      try {
        // eslint-disable-next-line no-await-in-loop
        const { sibling, ...result } = await lane.measure(acceptSuggestions(item.brew), known.get(cls) || null, item.own ? { cls: item.own.cls, subs: item.own.subs } : null, item.campaign || null);
        const had = known.get(cls);
        if (sibling) known.set(cls, { ...sibling, b: sibling.b || had?.b || null, c: sibling.c || had?.c || null });
        took.push(Date.now() - t0);
        if (!moved()) {
          // Who went back to the own numbers did so whatever measured them.
          if (item.was?.back) result.back = true;
          cache.set(answerKey(item), result);
          Object.assign(item, { status: 'done', result });
        }
      } catch (err) {
        if (err.message === STOPPED || err.message === CLOSED) item.status = 'waits';
        else Object.assign(item, { status: 'failed', why: `The measure broke off: ${err.message}` });
        if (err.message === CLOSED) { mine.splice(mine.indexOf(lane), 1); if (asks) asking.delete(cls); wake(); return; }
      }
      if (asks) asking.delete(cls);
      wake();
      changed('step');
    }
  }

  async function go() {
    if (lanes || !items.some(isNext)) return;
    const mine = openLanes();
    lanes = mine;
    took = [];
    changed('start');
    await Promise.all([...mine].map((lane) => work(lane, mine)));
    if (lanes !== mine) return;           // stopped, and perhaps begun again
    mine.forEach((lane) => lane.close());
    lanes = null;
    changed('end');
  }

  const run = {
    items,
    add,
    /** `now` takes the place of `item`, which has other rules since, and only that is measured. */
    swap(item, now, chosen) {
      if (!lanes) for (const x of items) if (x.status === 'waits') x.putOff = true;
      const at = items.indexOf(item);
      if (at >= 0) items.splice(at, 1);
      add([now], chosen, true);
      return go();
    },
    get running() { return Boolean(lanes); },
    /** Those with an old answer alone are measured now, for somebody asked for just that: what was stopped before stays so. */
    again() {
      if (!lanes) for (const x of items) if (x.status === 'waits') x.putOff = true;
      for (const x of items) if (x.status === 'old') x.status = 'waits';
      wake();
      return go();
    },
    /** Milliseconds for each so far, when there were enough to say. */
    get each() { return took.length > 2 ? took.reduce((a, b) => a + b, 0) / took.length : null; },
    /** { n, of, now: [names], left: milliseconds or null }: how far it is, of those that are to be measured. */
    progress() {
      const of = items.filter((x) => x.status !== 'cannot' && x.status !== 'old');
      const n = of.filter((x) => x.status === 'done' || x.status === 'failed').length;
      const each = run.each || guess;
      return { n, of: of.length, now: of.filter((x) => x.status === 'runs').map((x) => x.name),
        left: each && lanes ? (of.filter((x) => x.status === 'runs' || isNext(x)).length * each) / Math.max(1, lanes.length) : null };
    },
    async start() {
      if (lanes) return undefined;
      for (const x of items) x.putOff = false;
      return go();
    },
    /** What is done stays. What was running is not done, and waits. */
    stop() {
      const mine = lanes;
      if (!mine) return;
      lanes = null;
      mine.forEach((lane) => lane.close());
      asking.clear();
      for (const x of items) if (x.status === 'runs') x.status = 'waits';
      wake();
      changed('stop');
    },
  };
  return run;
}

/* ------------------------------------------------------------------ */
/* a new book                                                          */
/* ------------------------------------------------------------------ */

/**
 * Which books of the library are new, and what to remember of it. `seen` is
 * null the first time: then the shelf that was there already is not news, but
 * what was read just now is (`fresh`, by the book's or its file's name), and what the card asked about
 * before, `asked`: { name: was it answered }. News is not seen before somebody
 * answers the card.
 */
export function newBooks(seen, documents, fresh = [], asked = {}) {
  const isNew = ({ document: d, source }) => asked[d] !== true && (seen ? !seen.includes(d) : fresh.includes(d) || fresh.includes(source) || d in asked);
  const news = documents.filter((d) => isNew(d) && d.subclasses?.length);
  return { news, seen: documents.filter((d) => !news.includes(d)).map((d) => d.document) };
}
