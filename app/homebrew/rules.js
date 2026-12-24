/**
 * What a person decided about a subclass, kept apart from what was guessed.
 *
 * On the bench every feature has `suggestions`: { effect, confidence, evidence }
 * from the mapper, and here also
 *   on       ticked or unticked by a person; left out, the confidence decides
 *   guess    the mapper's own reading, when the saved rule says something else
 *   own      the rule belongs to no guess, so it can be removed
 * A saved record holds only `effects`. A feature somebody decided about has
 * mappingStatus 'hand', and a new import of the same page leaves its rules be.
 *
 * A balanced number sits where the sheet reads it, and the number it was sits
 * beside it in `ownNumbers`: { 'cost.amount': 2 }. So it moves with the rule,
 * goes when the rule goes, and can go back in any store and with no network.
 *
 * Pure functions, no DOM.
 */

import { acceptSuggestions, isOn, suggestAll } from './mapping.js';

/** JSON with its keys in order, so that two rules that say the same are the same. */
const stable = (v) => JSON.stringify(v, (_, x) => (x && typeof x === 'object' && !Array.isArray(x)
  ? Object.fromEntries(Object.keys(x).sort().filter((k) => x[k] !== null).map((k) => [k, x[k]])) : x));
export const same = (a, b) => stable(a) === stable(b);

const live = (effects) => (effects || []).filter((e) => e.type !== 'narrative_only');

/** One name for each feature; two of one id are told apart by their order. */
export function keysOf(features) {
  const seen = {};
  return (features || []).map((f) => {
    const id = f.id || f.name;
    seen[id] = (seen[id] || 0) + 1;
    return seen[id] > 1 ? `${id}|${seen[id]}` : id;
  });
}

/* ------------------------------------------------------------------ */
/* onto the bench                                                      */
/* ------------------------------------------------------------------ */

/** A feature's saved rules, each beside the guess it came from. */
function withSaved(f, effects) {
  const guesses = [...(f.suggestions || [])];
  const take = (fits) => { const i = guesses.findIndex(fits); return i < 0 ? null : guesses.splice(i, 1)[0]; };
  const rules = live(effects).map((effect) => ({ effect, from: take((g) => same(g.effect, ownBack(effect))) }));
  const saved = rules.map(({ effect, from }) => {
    if (from) return { ...from, effect, on: true };
    const near = take((g) => g.effect.type === effect.type);
    return near ? { ...near, effect, guess: near.effect, on: true }
      : { effect, confidence: 1, evidence: '', own: true, on: true };
  });
  return { ...f, suggestions: [...saved, ...guesses.map((g) => ({ ...g, on: false }))] };
}

/** The rules on the bench now, as they would be saved. */
const taken = (f) => acceptSuggestions({ features: [f] }).features[0].effects;
const marked = (brew) => ({ ...brew, features: brew.features.map((f) => ({ ...f, asOpened: taken(f) })) });

/** A saved subclass, opened again with its own rules and not with new guesses. */
export function reopen(saved) {
  const guessed = suggestAll(saved);
  return marked({ ...guessed, _saved: true,
    features: guessed.features.map((f, i) => withSaved(f, saved.features[i].effects)) });
}

/**
 * A page just read. `had` is the subclass of that id in the library: what
 * somebody decided there stays. `_lost` names the features whose rules made by
 * hand have no place on the new page.
 */
export function stage(brew, had = null) {
  const guessed = suggestAll(brew);
  if (!had?.features) return marked(guessed);
  const before = new Map(keysOf(had.features).map((k, i) => [k, had.features[i]]));
  const keys = keysOf(guessed.features);
  const features = guessed.features.map((f, i) => {
    const was = before.get(keys[i]);
    return was?.mappingStatus === 'hand'
      ? { ...withSaved(f, was.effects.map(ownBack)), mappingStatus: 'hand', kept: true } : f;
  });
  const lost = had.features.filter((f, i) => f.mappingStatus === 'hand' && live(f.effects).length
    && !keys.includes(keysOf(had.features)[i])).map((f) => f.name);
  return marked({ ...guessed, features, _replaces: true, _lost: lost, _wasBalanced: balancedNumbers(had).length > 0 });
}

/** Does this feature say something else than when it was opened? */
export const isChanged = (f) => Boolean(f.asOpened) && !same(taken(f), f.asOpened);
export const anyChange = (brew) => Boolean(brew.batch) || !brew._saved || brew.features.some(isChanged);

/* ------------------------------------------------------------------ */
/* into the library                                                    */
/* ------------------------------------------------------------------ */

/** The record to save, without what only the bench needs. */
export function finished(brew) {
  const { _saved, _replaces, _lost, _wasBalanced, ...rest } = acceptSuggestions(brew);
  return { ...rest, features: rest.features.map((f, i) => {
    const { suggestions, asOpened, adding, kept, ...clean } = f;
    // A number the balance moved is nobody's decision about what the words mean.
    const decided = asOpened && !same(f.effects.map(ownBack), asOpened.map(ownBack));
    return decided || brew.features[i].mappingStatus === 'hand' ? { ...clean, mappingStatus: 'hand' } : clean;
  }) };
}

/**
 * The record as it is in the library `now`, with this bench's work on it.
 * Only the features touched here are written, so that somebody else's work on
 * another one stays. A new page replaces the rest, but no rule made by hand.
 */
export function mergedInto(now, brew) {
  const record = finished(brew);
  const keys = keysOf(record.features);
  const touched = new Set(keys.filter((_, i) => isChanged(brew.features[i])));
  const theirs = keysOf(now.features);
  if (!brew._saved) {
    return { ...record, features: record.features.map((f, i) => {
      const had = (now.features || [])[theirs.indexOf(keys[i])];
      return had?.mappingStatus === 'hand' && !touched.has(keys[i])
        ? { ...f, effects: had.effects.map(ownBack), mappingStatus: 'hand' } : f;
    }) };
  }
  for (const key of touched) {
    if (!theirs.includes(key)) {
      const { name } = record.features[keys.indexOf(key)];
      throw new Error(`Not saved: "${name}" is no longer in this subclass. It was changed on another screen.`);
    }
  }
  return { ...now, features: now.features.map((f, i) => {
    if (!touched.has(theirs[i])) return f;
    const mine = record.features[keys.indexOf(theirs[i])];
    return { ...f, effects: mine.effects, mappingStatus: mine.mappingStatus };
  }) };
}

/* ------------------------------------------------------------------ */
/* balanced numbers                                                    */
/* ------------------------------------------------------------------ */

const read = (e, path) => path.split('.').reduce((o, k) => o?.[k], e);
function write(e, path, value) {
  const keys = path.split('.');
  const last = keys.pop();
  const at = keys.reduce((o, k) => o?.[k], e);
  if (at) at[last] = value;
}
function withOwn(e, own) {
  const { ownNumbers, ...rest } = e;
  return Object.keys(own).length ? { ...rest, ownNumbers: own } : rest;
}

/** A rule with the numbers its author gave it. */
export function ownBack(effect) {
  if (!effect?.ownNumbers) return effect;
  const back = structuredClone(effect);
  for (const [path, value] of Object.entries(back.ownNumbers)) write(back, path, value);
  return withOwn(back, {});
}

/** A number moved by the balance. The first one it had is the one to go back to. */
function moved(effect, path, to) {
  const next = structuredClone(effect);
  const own = { ...(next.ownNumbers || {}) };
  if (!(path in own)) own[path] = read(next, path);
  write(next, path, to);
  if (same(own[path], to)) delete own[path];
  return withOwn(next, own);
}

/** After an edit: a number set by hand is the person's own from then on. */
export function settleNumbers(before, after) {
  if (!after.ownNumbers) return after;
  return withOwn(after, Object.fromEntries(Object.entries(after.ownNumbers)
    .filter(([path]) => same(read(before, path), read(after, path)))));
}

/**
 * The bench with the numbers auto-balance found. `applied` and `variant` are
 * tune()'s, made from this same bench. The bench itself is left as it was: a
 * save that fails must not balance it twice.
 */
export function withBalance(brew, { applied, variant }) {
  const features = brew.features.map((f) => ({ ...f, suggestions: (f.suggestions || []).map((s) => ({ ...s })) }));
  for (const { at } of applied) {
    const rule = features[at.featureIndex].suggestions.filter((s) => isOn(s))[at.effectIndex];
    rule.effect = moved(rule.effect, at.path,
      read(variant.features[at.featureIndex].effects[at.effectIndex], at.path));
  }
  return { ...brew, features };
}

/** Back to the author's numbers, in a saved record or on the bench. */
export const withOwnNumbers = (brew) => ({ ...brew, features: (brew.features || []).map((f) => ({ ...f,
  ...(f.effects ? { effects: f.effects.map(ownBack) } : {}),
  ...(f.asOpened ? { asOpened: f.asOpened.map(ownBack) } : {}),
  ...(f.suggestions ? { suggestions: f.suggestions.map((s) => ({ ...s, effect: ownBack(s.effect),
    ...(s.was ? { was: { ...s.was, effect: ownBack(s.was.effect) } } : {}) })) } : {}) })) });

const NUMBER_NAMES = { base: 'the armour class starts at', die: 'the unarmed strike is', dice: 'the extra damage is',
  'cost.amount': 'it costs', natRange: 'it happens on' };

/** What differs from the author's numbers: [{ feature, what, now, own }]. */
export function balancedNumbers(brew) {
  return (brew.features || []).flatMap((f) => (f.effects || []).flatMap((e) => Object.entries(e.ownNumbers || {})
    .map(([path, own]) => ({ feature: f.name, what: NUMBER_NAMES[path] || path,
      now: String(read(e, path)), own: String(own) }))));
}

/** What a measurement belongs to: the same rules give the same answer. */
export const fingerprint = (brew) => stable([brew.class, acceptSuggestions(brew).features.map((f) => [f.level, f.effects])]);
