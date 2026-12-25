/**
 * A stat block made into somebody who can be fought. The DM's fight and the
 * simulator (sim/encounter.js) both use it, and a phone needs nothing else of
 * the simulator.
 */

import { CR_XP } from './rules2024.js';

/** Turn a stat block into a live combatant. */
export function instantiate(monster, index, rng) {
  return {
    id: `${monster.id}-${index}`,
    name: index > 0 ? `${monster.name} ${index + 1}` : monster.name,
    side: 'enemy',
    ac: monster.ac || 12,
    hp: monster.hp || 10,
    hpMax: monster.hp || 10,
    temp: 0,
    cr: monster.cr,
    xp: monster.xp || CR_XP[monster.cr] || 0,
    initiativeMod: monster.initiative ?? (monster.abilities?.dex?.mod || 0),
    abilities: monster.abilities || {},
    actions: monster.actions || [],
    legendaryActions: monster.legendaryActions || [],
    conditions: [],
    concentrating: null,
    stat: monster,
  };
}

/** A row that is nobody's sheet, as the concentration rules in engine.js read it, and back. */
export const asHolder = (row) => ({ ...row, concentration: row.concentrating });
export const fromHolder = (h) => ({ concentrating: h.concentration || null, concentrationId: h.concentrationId || null,
  concentrationSaves: h.concentrationSaves || null, concentrationLast: h.concentrationLast || null });
