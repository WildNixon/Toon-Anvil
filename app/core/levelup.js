/**
 * What only Build asks of the rules in feats.js: what a level changed, what is
 * still open, and what goes when a background or a feat is changed. Apart, so
 * that the first screen of a phone does not wait for it.
 */

import { setChoice } from './derive.js';
import { backgroundGifts, skillLines } from './feats.js';
import { whatMoved } from './moved.js';
import {
  ABILITY_NAMES, POINT_BUY_BUDGET, STANDARD_ARRAY, arrayAssignment, multiclassShort, pointBuySpend, spellbookProblems, topSpellLevel,
} from './rules2024.js';

/** Answers that belonged to an answer being changed. */
export function forget(choices, key) {
  for (const k of Object.keys(choices)) if (k.startsWith(`${key}:`)) delete choices[k];
  return choices;
}

/** Another species: what the old one asked goes with it, feat and skill. */
export function pickSpecies(ch, id, derived) {
  const next = { ...ch, species: id, choices: { ...(ch.choices || {}) } };
  for (const c of derived?.choices || []) if (/^species:/.test(c.key)) setChoice(next, c, null);
  delete next.choices['feat:species'];
  forget(next.choices, 'feat:species');
  return { ...next, choices: forget({ ...next.choices }, 'species') };
}

/** A background is picked with its feat: there is only the one it gives. */
export function pickBackground(ch, id, sources) {
  const next = { ...ch, background: id, choices: { ...(ch.choices || {}) } };
  delete next.choices['background:increase'];
  delete next.choices['feat:background'];
  forget(next.choices, 'feat:background');
  const { feat } = backgroundGifts((sources.backgrounds || []).find((b) => b.id === id));
  if (feat) next.choices['feat:background'] = feat;
  return next;
}

/* ------------------------------------------------------------------ */
/* the level-up guide                                                  */
/* ------------------------------------------------------------------ */

/**
 * One level more, in the class at `at` or in `newClass`: { hero, index }.
 * `rolled` is a roll for hit points that was made before and stands.
 */
export function raise(ch, at = 0, newClass = null, rolled = null) {
  const classes = (ch.classes || []).map((c) => ({ ...c }));
  const index = newClass ? classes.length : at;
  if (newClass) classes.push({ class: newClass, subclass: null, level: 0 });
  const entry = classes[index];
  entry.level = Math.min(20, (Number(entry.level) || 0) + 1);
  if (rolled) entry.rolls = { ...(entry.rolls || {}), [entry.level]: rolled };
  return { hero: { ...ch, classes }, index };
}

/** What moved between two derived sheets of the same hero. */
export function levelChanges(before, after) {
  const key = (f) => `${f.origin}|${f.name}`;
  const had = new Set(before.features.map(key));
  return { from: before.level, to: after.level, rows: whatMoved(before, after).filter((r) => r.level),
    // "Fighter Subclass" and "Epic Boon" are headings over a choice, and the
    // choice is listed by itself.
    features: after.features.filter((f) => !had.has(key(f)) && (/^feat:/.test(f.id)
      || !/^(Ability Score Improvement|Epic Boon|\w+ Subclass)$/.test(f.name))) };
}

/**
 * Everything the rules ask of this hero that has no answer yet, as
 * { key, text }. `key` is where in Build the answer is given.
 */
export function openQuestions(ch, derived, compendium) {
  const out = [];
  if (!ch.species) out.push({ key: 'species', text: 'Species' });
  if (!ch.background) out.push({ key: 'background', text: 'Background' });
  (ch.classes || []).forEach((entry, i) => {
    const cls = (compendium.classes || []).find((c) => c.id === String(entry.class).toLowerCase());
    const at = Math.min(...(cls?.subclasses || []).flatMap((s) => s.features.map((f) => f.level)));
    if (cls && !entry.subclass && entry.level >= at) {
      out.push({ key: `subclass:${i}`, text: `${cls.name} subclass` });
    }
  });
  for (const c of derived?.choices || []) if (!c.value) out.push({ key: c.key, text: c.name });
  out.push(...skillLines(ch, derived, compendium.classes));

  const book = spellbookProblems(ch, compendium.classes || [], compendium.spells || [],
    (derived?.grantedSpells || []).map((s) => s.name));
  if (book.caster) {
    const left = (n, one, many) => n > 0 && out.push({ key: 'spells', text: `${n} ${n === 1 ? one : many}` });
    left(book.budget.cantrips - book.count.cantrips, 'cantrip', 'cantrips');
    left(book.budget.prepared - book.count.prepared, 'prepared spell', 'prepared spells');
  }
  return out;
}

/**
 * Where this hero does not follow the book, as { key, text }. Said and never
 * put right: a DM may have allowed it, and an old hero stays as they were made.
 */
export function rulesBroken(ch, derived, compendium) {
  const out = [];
  const say = (key, text) => out.push({ key, text });
  const names = (list) => list.map((a) => ABILITY_NAMES[a]).join(', ');
  if (ch.abilityMethod === 'pointbuy' || !ch.abilityMethod) {
    const { spent, over, outOfRange } = pointBuySpend(ch.abilities || {});
    if (over) say('scores', `${spent} points spent, and point buy has ${POINT_BUY_BUDGET}`);
    if (outOfRange.length) say('scores', `Outside point buy's 8 to 15: ${names(outOfRange)}`);
  }
  if (ch.abilityMethod === 'array') {
    const { duplicates, unassigned } = arrayAssignment(ch.abilities || {});
    if (duplicates.length || unassigned.length) say('scores', `The scores are not ${STANDARD_ARRAY.join(', ')}, each used once`);
  }
  if ((ch.classes || []).length > 1) {
    for (const e of ch.classes) {
      const cls = (compendium.classes || []).find((c) => c.id === String(e.class).toLowerCase());
      const short = cls ? multiclassShort(cls, derived?.abilities || {}) : '';
      if (short) say('classes', `To have two classes, ${cls.name} needs ${short}`);
    }
  }
  const spells = compendium.spells || [];
  const book = spellbookProblems(ch, compendium.classes || [], spells, (derived?.grantedSpells || []).map((s) => s.name));
  if (book.caster) {
    if (book.overCantrips) say('spells', `${book.count.cantrips} cantrips, and the class allows ${book.budget.cantrips}`);
    if (book.overPrepared) say('spells', `${book.count.prepared} prepared spells, and the class allows ${book.budget.prepared}`);
    const named = (ids) => ids.map((id) => spells.find((s) => s.id === id)?.name || id).join(', ');
    if (book.wrongClass.length) say('spells', `Not on your class lists: ${named(book.wrongClass)}`);
    const top = Math.max(0, ...(ch.classes || []).map(topSpellLevel));
    const high = (ch.spells?.prepared || []).filter((id) => (spells.find((s) => s.id === id)?.level || 0) > top);
    if (high.length) say('spells', `Above the level your class can prepare: ${named(high)}`);
  }
  for (const c of derived?.choices || []) if (c.problem) say(c.key, c.problem);
  return out;
}
