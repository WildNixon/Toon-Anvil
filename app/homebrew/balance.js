/**
 * "Balance all": many subclasses measured one after another, and what is said
 * of each. The campaigns are in sim/judge.js, the screen in balance-ui.js, and
 * between them is this, which knows neither.
 *
 * A thing to measure is { key, id, name, brew, where, ... }, `brew` as it lies
 * on the bench, and its `status` goes from 'waits' over 'runs' to 'done',
 * 'cannot' (with `why`) or 'failed' (with `why`). Its `result` is judge()'s:
 * { against, before, after, axes, applied, check, left, by, sibling, own? }, `left` being what no fight weighs in it
 * and `by` the campaign and the measure it came from. Nothing here changes a brew.
 *
 * Pure but for the lanes and the spells it is given.
 */

import { acceptSuggestions, isOn } from './mapping.js';
import { cap, inWords, ownOf } from '../core/store.js';
import { fingerprint, numberName, readAt, same, withOwnNumbers, writeAt } from './rules.js';
import { inert, NOT_EXECUTED, notWeighed, notWeighedWords } from '../sim/executable.js';
import { MARK } from '../sim/measured.js';
import { hashString } from '../core/rng.js';
import { mainAbilities } from '../sim/closest.js';
import { playable } from '../sim/ownhero.js';

/** As in tune.js: this far from its sibling is as good as level with it. */
export const BAND = 0.10;
/** And this much nearer is no more than the dice. */
const DEADBAND = 0.02;

const many = (n, one, more) => `${n} ${n === 1 ? one : more}`;

/* ------------------------------------------------------------------ */
/* before the measure                                                  */
/* ------------------------------------------------------------------ */

const mapped = (f) => (f.effects || []).filter((e) => e.type !== 'narrative_only');
/** Does a simulated fight weigh this rule? A skill is a rule, and no fight asks for it. A pool counts when something that is weighed is paid from it: `spent`. */
const inFights = (e, spent) => (e.type === 'resource' ? spent.has(String(e.name).toLowerCase()) : ['reaction_option', 'action_option'].includes(e.type) ? inert(e) !== 'all'
  : e.type === 'always_prepared_spells' ? Object.values(e.byLevel || {}).flat().some((name) => playable(name, book))
    : !(e.type in NOT_EXECUTED));
/** What the simulator knows of spells, { spells, mechanics }. Until it is told, no spell counts: Light and Knock are in no fight. */
let book = { spells: [], mechanics: {} };
export const useSpells = (known) => { book = known; };

/** Of how many features the measure knows something: { all, mapped, counted }. */
export function countsOf(brew) {
  const { features } = acceptSuggestions(brew);
  const spent = new Set(features.flatMap(mapped).filter((e) => e.cost?.resource && inert(e) !== 'all').map((e) => String(e.cost.resource).toLowerCase()));
  return { all: features.length, mapped: features.filter((f) => mapped(f).length).length,
    counted: features.filter((f) => mapped(f).some((e) => inFights(e, spent))).length };
}
/** So little of it was in the measure that its answer says little about the subclass. */
export const isThin = ({ all, counted }) => counted * 2 < all;

/**
 * Blow for blow the same campaigns as its sibling: no rule of it was ever used,
 * such as an armour class for whoever wears no armour, on somebody who does.
 */
export const isUnseen = ({ after, axes }) => after === 0 && Object.values(axes || { none: 1 }).every((n) => n === 0);

/** Why its answer says little about it, in words, or ''. The list and the bench say the same. */
export function thinWords({ brew, result }) {
  if (!result.own && isUnseen(result)) return 'It played every fight just as the other did, so no rule of it was ever used. This does not say that it is balanced.';
  return isThin(countsOf(brew)) ? 'Less than half of it was measured, so this does not say that it is balanced.' : '';
}

/** Why nobody can play it, whatever its features are, in words, or null. */
export function whyNoClass(brew, siblings, own = null) {
  const other = brew.class ? null : brew._otherClass;      // one the page names, and Build does not have
  if (!brew.class && !other) return 'Its class is not known. Open it and choose the class.';
  if (own && !mainAbilities(own.cls).length) return `Its class ${own.cls.name} does not say its main ability, so nobody can play it.`;
  if (!own && !siblings[String(other || brew.class).toLowerCase()]) {
    return `Its class is ${cap(String(other || brew.class))}, and the rules of the app have no subclass of that class to measure it against.`;
  }
  return null;
}

/** Why there is nothing to measure, in words, or null. `siblings` is SIBLING of sim/tune.js, `own` what withOwn() gives. */
export function whyNot(brew, siblings, own = null) {
  if (!brew.features?.length) return 'There is no feature in it.';
  const why = whyNoClass(brew, siblings, own);
  if (why) return why;
  const n = countsOf(brew);
  if (!n.mapped) return `${n.all === 1 ? 'Its one feature is' : `None of its ${n.all} features is`}${n.all === 1 ? ' not' : ''} mapped to a rule, so there is nothing to measure. Open it to add rules by hand.`;
  const left = n.counted ? [] : notWeighed(acceptSuggestions(brew), null, book);
  if (left.length) return notWeighedWords(left);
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
 * One with the id of a class of the rules is none of the user's own.
 */
export const ownClassOf = (name, homebrew) => (name && ownOf((homebrew || []).filter((h) => h?.features), 'class')
  .find((h) => [h.id, String(h.name).toLowerCase()].includes(String(name).toLowerCase()))) || null;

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
export const answerKey = (item) => `${MARK}-${item.own ? `${item.key}-${item.own.mark}` : item.key}`;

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
  return { applied: result.applied, variant };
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
/**
 * Did the change do any good in campaigns the search never saw? It was off
 * there too, the same way, and is nearer to level with the new numbers.
 */
export const isConfirmed = ({ before, check }) => Boolean(check) && Math.abs(check.before) > BAND && check.before * before > 0
  && Math.abs(check.before) - Math.abs(check.after) > DEADBAND;
export const isStillOff = ({ after, check }) => Math.max(Math.abs(after), Math.abs(check?.after || 0)) > BAND;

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
 */
export function groupOf(item) {
  if (item.status === 'cannot' || item.status === 'failed') return item.status;
  if (item.status !== 'done') return 'waits';
  const { own } = item.result;
  if (own && (!own.judged || own.hold === 'alone')) return 'unjudged';
  if (changesOf(item.brew, item.result).length) return isConfirmed(item.result) ? 'change' : 'unsure';
  if (isThin(countsOf(item.brew)) || (!own && isUnseen(item.result))) return 'thin';
  if (Math.abs(item.result.after) <= BAND) return 'level';
  if (isFloor(item.result)) return 'atleast';
  return own?.hold ? 'held' : 'off';
}

/** Under, and something in it is not weighed that its sibling has not: at least level, then. */
export const isFloor = ({ after, left }) => after < -BAND && Boolean(left?.length);

/** Why a change is for a person to look at, and not for "Keep all": sentences, or none. */
export function doubtsOf({ brew, result }) {
  return [
    result.back && 'You went back to your own numbers.',
    changesOf(brew, result).some((c) => c.hand) && 'A number in it is your own.',
    isThin(countsOf(brew)) && 'Less than half of it was measured, so the change may only make up for what is missing.',
    isWrongWay(result) && (result.before > 0 ? 'It came out too strong, and this should make it stronger still.' : 'It came out too weak, and this should make it weaker still.'),
    isStillOff(result) && 'It is still not level after the change.',
  ].filter(Boolean);
}
/** May "Keep all" take it? */
export const inKeepAll = (item) => !item.kept && groupOf(item) === 'change' && !doubtsOf(item).length;

/**
 * 0.39 -> "39% over". The average of damage and toughness, so it is no 39% more damage.
 * With something `left` that is not weighed it is never called under.
 */
export function offWords(n, left = []) {
  const by = Math.round(Math.abs(n) * 100);
  if (by && n < 0 && left?.length) return `at least level (${by}% under without what is not weighed)`;
  return by ? `${by}% ${n > 0 ? 'over' : 'under'}` : 'level';
}

const AXES = { dDmg: ['it does less damage', 'it does more damage'], dSurv: ['the hero goes down more often', 'the hero goes down less often'] };
/** What most of a difference comes from, or null when it is level. */
export function mostly(result) {
  if (Math.abs(result.after) <= BAND || !result.axes) return null;
  const [axis, n] = Object.entries(result.axes).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))[0];
  return `Mostly because ${AXES[axis][n > 0 ? 1 : 0]}.`;
}

/** What the measure saw of it: "3 of its 6 features are in the measure. 2 are not mapped..." */
export function seenWords(brew) {
  const { all, mapped: known, counted } = countsOf(brew);
  if (counted === all) return `${all === 1 ? 'Its one feature is' : `All ${all} features are`} in the measure.`;
  const left = [all - known ? `${all - known} not mapped` : '', known - counted ? `${known - counted} with rules no fight shows` : ''].filter(Boolean);
  return `${counted} of its ${all} features ${counted === 1 ? 'is' : 'are'} in the measure. Left out: ${inWords(left)}.`;
}

/* ------------------------------------------------------------------ */
/* the run                                                             */
/* ------------------------------------------------------------------ */

/** What a lane throws when it was stopped, and when it can do no more. */
export const STOPPED = 'stopped';
export const CLOSED = 'closed';

/**
 * A list that is worked off. `openLanes()` gives [{ measure(brew, sibling, own),
 * close() }]; `cache` has get and set, by answerKey(); `changed(what)` is told of
 * every step. Stopped and started again it goes on where it was.
 */
export function makeRun({ openLanes, siblings, cache, changed = () => {} }) {
  const items = [];
  const known = new Map();      // class -> what its sibling came to, and it is measured once
  const asking = new Set();     // the classes whose sibling is being measured now
  let lanes = null;
  let waiting = [];
  let took = [];                // milliseconds of each, for the time that is left
  const classOf = (item) => item.own?.mark || String(item.brew.class).toLowerCase();
  const wake = () => { const all = waiting; waiting = []; all.forEach((go) => go()); };

  function add(more) {
    for (const item of more) {
      if (items.some((x) => x.key === item.key && x.where === item.where)) continue;
      const why = item.why || whyNot(item.brew, siblings, item.own);
      const had = why ? null : cache.get(answerKey(item));
      items.push({ ...item, ...(why ? { status: 'cannot', why } : had ? { status: 'done', result: had } : { status: 'waits' }) });
    }
    wake();
  }

  /** The next one whose class is known or that nobody asks for: the second lane need not do it too. */
  const next = () => items.find((x) => x.status === 'waits' && (known.has(classOf(x)) || !asking.has(classOf(x))));

  async function work(lane, mine) {
    while (lanes === mine) {
      const item = next();
      if (!item) {
        if (!items.some((x) => x.status === 'waits')) return;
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
        const { sibling, ...result } = await lane.measure(acceptSuggestions(item.brew), known.get(cls) || null, item.own ? { cls: item.own.cls, subs: item.own.subs } : null);
        const had = known.get(cls);
        if (sibling) known.set(cls, { ...sibling, b: sibling.b || had?.b || null, c: sibling.c || had?.c || null });
        took.push(Date.now() - t0);
        if (!moved()) {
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

  const run = {
    items,
    add,
    get running() { return Boolean(lanes); },
    /** { n, of, now: [names], left: minutes or null }: how far it is, of those that can be measured. */
    progress() {
      const of = items.filter((x) => x.status !== 'cannot');
      const n = of.filter((x) => x.status === 'done' || x.status === 'failed').length;
      const each = took.length > 2 ? took.reduce((a, b) => a + b, 0) / took.length : null;
      return { n, of: of.length, now: of.filter((x) => x.status === 'runs').map((x) => x.name),
        left: each && lanes ? Math.max(1, Math.ceil(((of.length - n) * each) / Math.max(1, lanes.length) / 60000)) : null };
    },
    async start() {
      if (lanes || !items.some((x) => x.status === 'waits')) return;
      const mine = openLanes();
      lanes = mine;
      took = [];
      changed('start');
      await Promise.all([...mine].map((lane) => work(lane, mine)));
      if (lanes !== mine) return;           // stopped, and perhaps begun again
      mine.forEach((lane) => lane.close());
      lanes = null;
      changed('end');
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
