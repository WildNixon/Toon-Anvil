/**
 * What there is to know of one fighter, for the DM's eyes: the numbers that
 * show when the pointer rests on a name, stand at the top of the small menu,
 * and stand in the bar under the list. One working for the three of them.
 */

import { el, sign } from '../../core/store.js';
import { againstWords } from '../../core/conditions.js';
import { readActions } from '../../core/fight.js';
import { nowOf, state } from './runner.js';
import { statOf } from './fightdesk.js';

let known = { monsters: [], heroes: [] };
/** What the open tab was drawn with: the stat blocks, and the heroes as they are worked out. */
export const tellFacts = (facts) => { known = facts; };

export const fighter = (id) => state.combatants.find((c) => c.id === id) || null;
export const heroOf = (c) => (c.kind === 'pc' && known.heroes.find((d) => d.id === c.characterId)) || null;

export const speedOf = (stat, d) => (stat ? stat.speed || '30 ft.'
  : d ? Object.entries(d.speeds || {}).filter(([, n]) => n).map(([how, n]) => `${how === 'walk' ? '' : `${how} `}${n} ft.`).join(', ') || '0 ft.' : null);

/** "HP 41/68, AC 11, Speed 40 ft.", and what lies on them. */
export function numbers(c) {
  const [stat, d] = [c.kind === 'pc' ? null : statOf(c, known.monsters), heroOf(c)];
  const now = nowOf(c);
  const speed = speedOf(stat, d);
  const has = [...(now.conditions || []).filter((x) => x !== 'Exhaustion'), ...(c.exhaustion ? [`Exhaustion ${c.exhaustion}`] : [])];
  return { says: [`HP ${c.hp}/${c.hpMax}${c.temp ? ` (+${c.temp})` : ''}`, `AC ${now.ac}`, speed && `Speed ${speed}`].filter(Boolean),
    has: [has.join(', '), againstWords(now.conditions), c.concentrating && `Concentrating on ${c.concentrating}`, c.reacted && 'Reaction used'].filter(Boolean) };
}

/** Attacks in a line each, "Greatclub +6, 2d8+4 bludgeoning", of a hero as derive() has them or of a stat block. */
export function attackLines({ d = null, stat = null }) {
  if (d) return (d.attacks || []).map((a) => `${a.name} ${sign(a.attackBonus)}, ${a.damage}${a.damageBonus ? sign(a.damageBonus) : ''}${a.damageTypes?.[0] ? ` ${a.damageTypes[0]}` : ''}`);
  return stat ? readActions(stat).filter((a) => a.kind === 'attack').map((a) => `${a.name} ${sign(a.bonus)}, ${a.parts.map((p) => `${p.dice} ${p.type}`).join(' and ')}`) : [];
}

export const attacks = (c) => attackLines({ d: heroOf(c), stat: c.kind === 'pc' ? null : statOf(c, known.monsters) });

/** "Spell slots: level 1, 3 of 4". */
export function slotsLeft(d) {
  const rows = (d.spellcasting?.slots || []).map((max, i) => ({ l: i + 1, max, left: Math.max(0, max - (Number(d.spellcasting.slotState?.[i + 1]) || 0)) })).filter((r) => r.max);
  return rows.length ? `Spell slots: ${rows.map((r) => `level ${r.l}, ${r.left} of ${r.max}`).join('; ')}` : '';
}

/** The numbers as they stand over a name and in the menu. */
export function card(c, { most = 3 } = {}) {
  const { says, has } = numbers(c);
  return [el('strong', {}, `${c.name}${c.hp <= 0 ? ' (down)' : ''}`), el('span', {}, says.join(' \u00b7 ')), ...has.map((t) => el('span', {}, t)),
    ...attacks(c).slice(0, most).map((t) => el('span', {}, t)), c.dmNote ? el('span', { class: 'who-note' }, `Your note: ${c.dmNote}`) : null].filter(Boolean);
}
