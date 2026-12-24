/**
 * What a person decided about a subclass, kept apart from what was guessed.
 *
 * On the bench every feature has `suggestions`: { effect, confidence, evidence }
 * from the mapper, and here also
 *   on       ticked or unticked by a person; left out, the confidence decides
 *   guess    the mapper's own reading, when the saved rule says something else
 *   own      the rule belongs to no guess, so it can be removed
 *   opened   the rule as it was when the bench was opened; left out, it was not there
 *   clash    { theirs } when another screen changed this rule too; null means removed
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

const marked = (brew) => ({ ...brew, features: brew.features.map((f) => ({ ...f,
  suggestions: (f.suggestions || []).map((s) => (isOn(s) ? { ...s, opened: s.effect } : s)) })) });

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

/** What was done here to one rule since the bench was opened: { from, to }, or null. */
function step(s) {
  const to = isOn(s) ? s.effect : null;
  const from = s.opened || null;
  return same(from, to) ? null : { from, to };
}

/** Does this feature say something else than when it was opened? */
export const isChanged = (f) => (f.suggestions || []).some(step);
export const anyChange = (brew) => Boolean(brew.batch) || !brew._saved || brew.features.some(isChanged);

/* ------------------------------------------------------------------ */
/* into the library                                                    */
/* ------------------------------------------------------------------ */

/** The record to save, without what only the bench needs. */
export function finished(brew) {
  const { _saved, _replaces, _lost, _wasBalanced, ...rest } = acceptSuggestions(brew);
  return { ...rest, features: rest.features.map((f, i) => {
    const { suggestions, adding, kept, ...clean } = f;
    // A number the balance moved is nobody's decision about what the words mean.
    const decided = (suggestions || []).map(step).some((x) => x && !(x.from && x.to && same(ownBack(x.from), ownBack(x.to))));
    return decided || brew.features[i].mappingStatus === 'hand' ? { ...clean, mappingStatus: 'hand' } : clean;
  }) };
}

/**
 * Which rule of `now` each rule of `old` has become. The same rule first, then
 * one of that kind and name, then one of that kind. Null: it is not there now.
 */
function becameOf(old, now) {
  const left = [...now];
  const out = old.map(() => null);
  const named = (e) => e.key || e.name;
  for (const fits of [same, (a, b) => a.type === b.type && named(a) === named(b), (a, b) => a.type === b.type]) {
    old.forEach((e, i) => {
      const at = out[i] ? -1 : left.findIndex((n) => fits(e, n));
      if (at >= 0) [out[i]] = left.splice(at, 1);
    });
  }
  return out;
}

/**
 * The rules another screen left in a feature, with what was done here put on
 * top, one rule at a time. A rule that both changed, each in its own way, is a
 * clash: { index, theirs }, for a person to settle.
 */
function mergedRules(effects, f) {
  const out = live(effects);
  const rules = f.suggestions || [];
  const known = rules.filter((s) => s.opened);
  const became = becameOf(known.map((s) => s.opened), out);
  const clashes = [];
  const added = [];
  rules.forEach((s, index) => {
    const mine = step(s);
    if (!mine) return;
    if (!mine.from) { added.push(mine.to); return; }
    const theirs = became[known.indexOf(s)];
    if (same(theirs, mine.to)) return;                    // both did the same, or this was saved already
    if (!same(theirs, mine.from)) { clashes.push({ index, theirs }); return; }
    out.splice(out.indexOf(theirs), 1, ...(mine.to ? [mine.to] : []));
  });
  for (const e of added) if (!out.some((x) => same(x, e))) out.push(e);
  return { effects: out.length ? out : [{ type: 'narrative_only' }], clashes };
}

/**
 * The record as it is in the library `now`, with this bench's work on it.
 * Only the rules touched here are written, so that somebody else's work stays,
 * in the same feature too. A new page replaces the rest, but no rule made by
 * hand. Throws in words, with `clashes`, when a person has to choose.
 */
export function mergedInto(now, brew) {
  const record = finished(brew);
  const keys = keysOf(record.features);
  const theirs = keysOf(now.features);
  const clashes = [];
  const joined = (i, effects) => {
    const got = mergedRules(effects, brew.features[i]);
    clashes.push(...got.clashes.map((c) => ({ ...c, feature: i })));
    return got.effects;
  };
  let next;
  if (!brew._saved) {
    next = { ...record, features: record.features.map((f, i) => {
      const had = (now.features || [])[theirs.indexOf(keys[i])];
      return had?.mappingStatus === 'hand'
        ? { ...f, effects: joined(i, had.effects.map(ownBack)), mappingStatus: 'hand' } : f;
    }) };
  } else {
    const gone = keys.findIndex((k, i) => isChanged(brew.features[i]) && !theirs.includes(k));
    if (gone >= 0) {
      throw new Error(`Not saved: "${record.features[gone].name}" is no longer in this subclass. It was changed on another screen.`);
    }
    next = { ...now, features: now.features.map((f, at) => {
      const i = keys.indexOf(theirs[at]);
      if (i < 0 || !isChanged(brew.features[i])) return f;
      const effects = joined(i, f.effects);
      const own = record.features[i].mappingStatus;
      return { ...f, effects, mappingStatus: f.mappingStatus === 'hand' ? 'hand' : own };
    }) };
  }
  if (clashes.length) {
    const names = [...new Set(clashes.map((c) => `"${brew.features[c.feature].name}"`))];
    throw Object.assign(new Error(`Not saved yet: another screen changed a rule in ${names.join(' and ')} too. `
      + 'Choose which one to keep, then save again.'), { clashes });
  }
  return next;
}

/** The bench with a mark on each rule a person has to choose about. */
export function withClashes(brew, clashes) {
  return { ...brew, features: brew.features.map((f, i) => ({ ...f, suggestions: (f.suggestions || []).map((s, index) => {
    const { clash, ...rest } = s;
    const hit = clashes.find((c) => c.feature === i && c.index === index);
    return hit ? { ...rest, clash: { theirs: hit.theirs } } : rest;
  }) })) };
}

/** The choice: what stands here, or what the other screen made of it. */
export function settle(s, mine) {
  const { theirs } = s.clash;
  const was = mine && theirs ? { effect: theirs, on: true } : null;
  if (!mine && theirs) s.effect = theirs;
  if (!mine) s.on = Boolean(theirs);
  Object.assign(s, { opened: theirs, was, clash: null });
}

/** Is there more in the saved record than this bench knew of? */
export function hasMore(record, brew) {
  const all = (r) => r.features.map((f) => live(f.effects).map(stable).sort());
  return !same(all(record), all(finished(brew)));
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
  ...(f.suggestions ? { suggestions: f.suggestions.map((s) => ({ ...s, effect: ownBack(s.effect),
    ...(s.opened ? { opened: ownBack(s.opened) } : {}),
    ...(s.was ? { was: { ...s.was, effect: ownBack(s.was.effect) } } : {}) })) } : {}) })) });

const NUMBER_NAMES = { base: 'the armour class starts at', die: 'the unarmed strike is', dice: 'the extra damage is',
  'cost.amount': 'it costs', natRange: 'it happens on' };

/** What differs from the author's numbers: [{ feature, what, now, own }]. */
export function balancedNumbers(brew) {
  return (brew.features || []).flatMap((f) => (f.effects || []).flatMap((e) => Object.entries(e.ownNumbers || {})
    .map(([path, own]) => ({ feature: f.name, what: NUMBER_NAMES[path] || path,
      now: String(read(e, path)), own: String(own) }))));
}

/**
 * The newest record with the author's numbers back, from a screen that showed
 * `shown`. A number set by hand somewhere else since then is no longer a
 * balanced one: `answers` holds what the person said about it, by its key.
 * Throws with `asks` for what was not asked yet.
 */
export function goneBack(now, shown, answers = new Map()) {
  const next = withOwnNumbers(now);
  const keys = keysOf(now.features);
  const asks = [];
  keysOf(shown.features).forEach((key, i) => {
    const at = keys.indexOf(key);
    if (at < 0) return;
    const there = now.features[at].effects || [];
    const old = shown.features[i].effects || [];
    becameOf(old, there).forEach((e, n) => {
      for (const [path, own] of Object.entries((e && old[n].ownNumbers) || {})) {
        const value = read(e, path);
        if (path in (e.ownNumbers || {}) || value === undefined || same(value, own)) continue;
        const ask = stable([key, n, path, value]);
        if (!answers.has(ask)) {
          asks.push({ key: ask, feature: now.features[at].name, what: NUMBER_NAMES[path] || path, now: String(value), own: String(own) });
        } else if (answers.get(ask)) {
          const back = structuredClone(next.features[at].effects[there.indexOf(e)]);
          write(back, path, own);
          next.features[at].effects[there.indexOf(e)] = back;
        }
      }
    });
  });
  if (asks.length) throw Object.assign(new Error('Another screen set a number by hand.'), { asks });
  return next;
}

/** What a measurement belongs to: the same rules give the same answer. */
export const fingerprint = (brew) => stable([brew.class, acceptSuggestions(brew).features.map((f) => [f.level, f.effects])]);
