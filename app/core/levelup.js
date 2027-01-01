/**
 * What only Build asks of the rules in feats.js: what a level changed, what is
 * still open, and what goes when a background or a feat is changed. Apart, so
 * that the first screen of a phone does not wait for it.
 */

import { setChoice } from './derive.js';
import { backgroundGifts, skillLines } from './feats.js';
import { atSteps, columnsOf, spellbookProblems, subclassAt } from './rules2024.js';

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

/**
 * Written down by setChoice, as Play does it: a pick a rest can change goes
 * with the stances, and one that is part of who they are does not.
 */
export function answer(next, c, v) {
  setChoice(next, c, v || '');
  if (c.panel !== 'feats') return next;
  next.choices = { ...(next.choices || {}) };
  // Another feat asks other questions, and another spell list has other spells.
  if (c.feat) forget(next.choices, c.key);
  if (c.key.endsWith(':list')) {
    for (const part of ['cantrip-1', 'cantrip-2', 'spell']) {
      delete next.choices[`${c.parent}:${part}`];
    }
  }
  return next;
}

/* ------------------------------------------------------------------ */
/* the level-up guide                                                  */
/* ------------------------------------------------------------------ */

/** What moved between two derived sheets of the same hero. */
export function levelChanges(before, after) {
  const rows = [];
  const add = (name, a, b, show = String) => {
    if (a !== b) rows.push({ name, from: show(a ?? 0), to: show(b ?? 0) });
  };
  const plus = (n) => `+${n}`;
  add('Hit points', before.hp.max, after.hp.max);
  add('Proficiency', before.proficiencyBonus, after.proficiencyBonus, plus);
  const swings = (d) => Math.max(d.attacksPerAction, ...d.attacks.map((a) => a.perAction || 1));
  add('Attacks each turn', swings(before), swings(after));
  const [x, y] = [before.spellcasting, after.spellcasting];
  for (let i = 0; i < 9; i += 1) {
    add(`Level ${i + 1} spell slots`, x?.slots?.[i] || 0, y?.slots?.[i] || 0);
  }
  const pact = (s) => (s?.pact ? `${s.pact.n} at level ${s.pact.lvl}` : 'none');
  add('Pact Magic slots', pact(x), pact(y));
  add('Cantrips', x?.budget?.cantrips || 0, y?.budget?.cantrips || 0);
  add('Prepared spells', x?.budget?.prepared || 0, y?.budget?.prepared || 0);
  if (x && y) add('Spell save DC', x.saveDc, y.saveDc);
  for (const r of after.resources) {
    add(r.name, before.resources.find((o) => o.name === r.name)?.max || 0, r.max);
  }
  const old = columnsOf(before);
  for (const c of columnsOf(after)) add(c.name, old.find((o) => o.name === c.name && o.className === c.className)?.value || 'none', c.value);
  const key = (f) => `${f.origin}|${f.name}`;
  const had = new Set(before.features.map(key));
  // A list of a class of the table's own that lets one go at each new level.
  const grew = (f) => before.features.some((o) => key(o) === key(f) && o.classLevel < f.classLevel);
  const swaps = after.features.filter(grew).flatMap((f) => f.effects.filter((e) => e.type === 'choice' && e.swap
    && atSteps(e.count, before.features.find((o) => key(o) === key(f)).classLevel)).map((e) => e.name));
  return { from: before.level, to: after.level, rows, swaps: [...new Set(swaps)],
    // "Fighter Subclass" and "Epic Boon" are headings over a choice, and the
    // choice is listed by itself.
    features: after.features.filter((f) => !had.has(key(f)) && (/^feat:/.test(f.id)
      || !/^(Ability Score Improvement|Epic Boon|\w+ Subclass)$/.test(f.name))) };
}

/** What one hero has and the other has not: { rows: [{ name, from, to }], loses: [names], gets: [names] }. */
export function choiceChanges(before, after) {
  const names = (d) => new Set([
    ...d.resistances.map((t) => `resistance to ${t}`),
    ...d.grantedSpells.map((s) => s.name),
    // "Free Misty Step" is told by the spell.
    ...d.resources.map((r) => r.name).filter((n) => !/^Free /.test(n)),
    ...Object.entries(d.skills).filter(([, s]) => s.proficient).map(([k]) => `proficiency in ${k}`),
    ...d.features.filter((f) => /^feat:/.test(f.id)).map((f) => f.name)]);
  const [a, b] = [names(before), names(after)];
  const rows = [['Hit points', before.hp.max, after.hp.max], ['Armor Class', before.ac, after.ac],
    ...[...new Set([...Object.keys(before.speeds), ...Object.keys(after.speeds)])].map((m) => [m === 'walk' ? 'Speed' : `Speed (${m})`, before.speeds[m] || 0, after.speeds[m] || 0])];
  return { rows: rows.filter(([, x, y]) => typeof y === 'number' && x !== y).map(([name, from, to]) => ({ name, from, to })),
    loses: [...a].filter((n) => !b.has(n)), gets: [...b].filter((n) => !a.has(n)) };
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
    // One of the table's own has the subclasses that the table made for it, and may have none.
    const some = !cls?.custom || (compendium.homebrew || []).some((h) => h.kind === 'subclass' && h.class === cls.id);
    if (cls && some && !entry.subclass && entry.level >= subclassAt(cls)) {
      out.push({ key: `subclass:${i}`, text: `${cls.name} subclass` });
    }
  });
  for (const c of derived?.choices || []) if (!c.value) out.push({ key: c.key, text: c.name });
  out.push(...skillLines(ch, derived, compendium.classes));

  const book = spellbookProblems(ch, compendium.classes || [], compendium.spells || [],
    (derived?.grantedSpells || []).map((s) => s.name), compendium.homebrew);
  if (book.caster) {
    const left = (n, one, many) => n > 0 && out.push({ key: 'spells', text: `${n} ${n === 1 ? one : many}` });
    left(book.budget.cantrips - book.count.cantrips, 'cantrip', 'cantrips');
    left(book.budget.prepared - book.count.prepared, 'prepared spell', 'prepared spells');
  }
  return out;
}
