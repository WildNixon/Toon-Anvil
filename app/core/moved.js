/**
 * What one change does to a hero's numbers.
 *
 * Both sheets come from derive(), so this knows no rule of its own. It only
 * says where the two differ, in the names a player reads on the sheet.
 */

import { derive } from './derive.js';
import { ABILITIES, ABILITY_NAMES } from './rules2024.js';

const plus = (n) => (n < 0 ? String(n) : `+${n}`);
const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);

/**
 * Every number that differs, most wanted first: { key, name, from, to, level }.
 * `from` is null for something new and `to` for something gone. `level` marks
 * the few that the level-up guide lists.
 */
export function whatMoved(before, after) {
  const rows = [];
  const add = (key, name, a, b, { show = String, level = false } = {}) => {
    const [from, to] = [a, b].map((v) => (v === null || v === undefined ? null : show(v)));
    if (from !== to) rows.push({ key, name, from, to, level });
  };
  for (const ab of ABILITIES) add(`score:${ab}`, ABILITY_NAMES[ab], before.abilities[ab], after.abilities[ab]);
  add('hp', 'Hit points', before.hp.max, after.hp.max, { level: true });
  add('ac', 'AC', before.ac, after.ac);
  add('initiative', 'Initiative', before.initiative, after.initiative, { show: plus });
  add('pb', 'Proficiency', before.proficiencyBonus, after.proficiencyBonus, { show: plus, level: true });
  const swings = (d) => Math.max(d.attacksPerAction, ...d.attacks.map((a) => a.perAction || 1));
  add('swings', 'Attacks each turn', swings(before), swings(after), { level: true });

  const [x, y] = [before.spellcasting, after.spellcasting];
  for (let i = 0; i < 9; i += 1) add(`slots:${i + 1}`, `Level ${i + 1} spell slots`, x?.slots?.[i] || 0, y?.slots?.[i] || 0, { level: true });
  const pact = (s) => (s?.pact ? `${s.pact.n} at level ${s.pact.lvl}` : 'none');
  add('pact', 'Pact Magic slots', pact(x), pact(y), { level: true });
  add('cantrips', 'Cantrips', x?.budget?.cantrips || 0, y?.budget?.cantrips || 0, { level: true });
  add('prepared', 'Prepared spells', x?.budget?.prepared || 0, y?.budget?.prepared || 0, { level: true });
  add('dc', 'Spell save DC', x?.saveDc, y?.saveDc, { level: Boolean(x && y) });
  add('spell-hit', 'Spell attack', x?.attackBonus, y?.attackBonus, { show: plus });
  const had = new Map(before.resources.map((r) => [r.name, r.max || 0]));
  for (const r of after.resources) add(`pool:${r.name}`, r.name, had.get(r.name) || 0, r.max, { level: true });
  for (const r of before.resources) if (!after.resources.some((o) => o.name === r.name)) add(`pool:${r.name}`, r.name, r.max || 0, 0);

  const weapons = (d) => {
    const seen = {};
    return new Map(d.attacks.map((a) => {
      const id = a.itemId || a.name;
      seen[id] = (seen[id] || 0) + 1;                      // two daggers are two rows
      return [`${id}#${seen[id]}`, a];
    }));
  };
  const [held, holds] = [weapons(before), weapons(after)];
  const hurt = (a) => `${a.damage}${a.damageBonus ? plus(a.damageBonus) : ''}`;
  for (const [id, a] of holds) {
    const old = held.get(id);
    add(`hit:${id}`, `${a.name} to hit`, old?.attackBonus, a.attackBonus, { show: plus });
    if (old) add(`hurt:${id}`, `${a.name} damage`, hurt(old), hurt(a));
  }
  for (const [id, a] of held) if (!holds.has(id)) add(`hit:${id}`, `${a.name} to hit`, a.attackBonus, null, { show: plus });

  for (const ab of ABILITIES) add(`save:${ab}`, `${ABILITY_NAMES[ab]} save`, before.saves[ab].mod, after.saves[ab].mod, { show: plus });
  for (const [skill, s] of Object.entries(after.skills)) add(`skill:${skill}`, capital(skill), before.skills[skill]?.mod, s.mod, { show: plus });
  add('passive', 'Passive Perception', before.passivePerception, after.passivePerception);
  for (const way of new Set([...Object.keys(before.speeds), ...Object.keys(after.speeds)])) {
    const feet = (n) => `${n} ft`;
    add(`speed:${way}`, way === 'walk' ? 'Speed' : `${capital(way)} speed`, before.speeds[way] || 0, after.speeds[way] || 0, { show: feet });
  }
  add('carry', 'Can carry', before.capacity, after.capacity, { show: (n) => `${n} lb` });
  return rows;
}

/** "AC 14 to 15" */
export const movedLine = (r) => (r.from === null ? `${r.name} ${r.to}, new`
  : r.to === null ? `${r.name} gone` : `${r.name} ${r.from} to ${r.to}`);

/** The first few in one line, and how many more there are: "Dexterity 15 to 16: AC 14 to 15 and 7 more" */
export function movedWords(rows, most = 3) {
  const scores = rows.filter((r) => r.key.startsWith('score:'));
  const lead = scores.length && rows.length > scores.length ? scores : null;
  const rest = lead ? rows.slice(lead.length) : rows;
  const said = rest.slice(0, most).map(movedLine).join(', ');
  const more = rest.length - most;
  return `${!lead ? '' : lead.length > 1 ? `${lead.length} scores moved: ` : `${movedLine(lead[0])}: `}${said}${more > 0 ? ` and ${more} more` : ''}`;
}

/** What `change(copy)` would do to a hero, tried on a copy: { rows, gained, lost, hero, after }. */
export function preview(ch, change, sources, before = derive(ch, sources)) {
  const copy = structuredClone(ch);
  const hero = change(copy) || copy;
  const after = derive(hero, sources);
  const names = (d) => new Set(d.features.map((f) => f.name));
  const [had, has] = [names(before), names(after)];
  return { hero, after, rows: whatMoved(before, after),
    gained: [...has].filter((n) => !had.has(n)), lost: [...had].filter((n) => !has.has(n)) };
}

/* ------------------------------------------------------------------ */
/* the changes themselves, for the press and for the preview of it     */
/* ------------------------------------------------------------------ */

/** Another class in this row. Its subclass and its rolled hit points go with the old one. */
export function setClass(ch, at, id) {
  const { rolls, ...entry } = ch.classes[at];
  ch.classes[at] = { ...entry, class: id, subclass: null };
  return ch;
}

export function setScore(ch, ab, value) {
  ch.abilities = { ...(ch.abilities || {}), [ab]: value };
  return ch;
}

export function addClass(ch, id) {
  ch.classes = [...(ch.classes || []), { class: id, subclass: null, level: 1 }];
  return ch;
}
