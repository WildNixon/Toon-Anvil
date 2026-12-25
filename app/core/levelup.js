/**
 * What only Build asks of the rules in feats.js: what a level changed, what is
 * still open, and what goes when a background or a feat is changed. Apart, so
 * that the first screen of a phone does not wait for it.
 */

import { setChoice } from './derive.js';
import { backgroundGifts, classSkills } from './feats.js';
import { spellbookProblems } from './rules2024.js';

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
  const key = (f) => `${f.origin}|${f.name}`;
  const had = new Set(before.features.map(key));
  return { from: before.level, to: after.level, rows,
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
  // A species' skill that the background gives too is one short: another may be named.
  for (const c of derived?.choices || []) if (!c.value || (c.ticks && c.problem)) out.push({ key: c.key, text: c.name });

  const skills = skillsOwed(ch, derived, compendium);
  if (skills) out.push({ key: 'skills', text: skills });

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
 * The class skills a hero is short of, in words, or null when all are ticked.
 * One ticked that the background, the species or a feat gives as well is not one of
 * them: by the rules another is picked in its place. The species' own skill
 * is a question by itself.
 */
function skillsOwed(ch, derived, compendium) {
  const cls = (compendium.classes || []).find((c) => c.id === String(ch.classes?.[0]?.class).toLowerCase());
  const given = new Set([
    ...(derived?.choices || []).filter((c) => /^species:/.test(c.key)).map((c) => c.value),
    ...(derived?.features || []).filter((f) => /^feat:/.test(f.id) || /^(Species|Background)\b/.test(f.origin))
      .flatMap((f) => (f.effects || []).filter((e) => e.type === 'proficiency' && e.kind === 'skill'))
      .flatMap((e) => (e.values || []).map((s) => s.toLowerCase()))]);
  const own = new Set((ch.skills || []).map((s) => s.toLowerCase()).filter((s) => !given.has(s)));
  const short = classSkills(cls).n - own.size;
  return short > 0 ? `${short} more ${short === 1 ? 'skill' : 'skills'}` : null;
}
