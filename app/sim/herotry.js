/**
 * A hero, tried in simulated fights before the first night.
 *
 * The same engine the workshop measures a subclass with, for one hero at the
 * level they are. Beside them stands the plain hero of their class: no
 * subclass, the usual scores and the usual weapon. The same seed gives the
 * same fights and the same numbers.
 */

import { derive } from '../core/derive.js';
import { runCampaign, makeCharacter } from './campaign.js';
import { executableSplit } from './executable.js';

export const SEEDS = 8;
/** Adventuring days for each seed. A day has more fights at a higher level, so fewer of them do. */
export const daysAt = (level) => (level < 5 ? 3 : level < 11 ? 2 : 1);

const mean = (list) => list.reduce((n, x) => n + x, 0) / list.length;
const total = (hero) => (hero.classes || []).reduce((n, c) => n + (Number(c.level) || 0), 0);

/** How many of the things a hero's features do the simulator runs: { runs, of }. */
export function coverageOf(derived) {
  const { counts } = executableSplit({ features: (derived.features || []).map((f) => ({ ...f,
    effects: (f.effects || []).filter((e) => !['narrative_only', 'choice'].includes(e.type)) })) });
  return { runs: counts.executed, of: counts.total };
}

/** The class a hero has the most levels in. They are measured against that one. */
const mainClass = (hero) => [...hero.classes].sort((a, b) => b.level - a.level)[0].class;

/** The average over the seeds, and what one more or less seed could move it by. */
function measured(runs) {
  const of = (k) => runs.map((r) => r.metrics[k]);
  return { damage: mean(of('dpr')), downRate: mean(of('downRate')), fights: of('encounters').reduce((a, b) => a + b, 0), list: of('dpr') };
}

/**
 * Try a hero. `rest` is awaited between campaigns, so a phone can draw, and
 * hears how far it is; when it gives false the trial stops and gives null.
 *
 * Gives { mine, plain, best, coverage }, or { none: true, coverage } for a
 * hero with nothing the simulator can run: no figure is better than a wrong one.
 */
export async function tryHero(hero, { sources, monsters, spells, mechanics, seeds = SEEDS, days = null, rest = async () => true }) {
  const derived = derive(hero, sources);
  const coverage = coverageOf(derived);
  if (!coverage.runs) return { none: true, coverage };
  const classId = mainClass(hero);
  const base = { classId, subclassId: null, sources, monsters, spells, mechanics, days: days || daysAt(total(hero)) };
  const own = { ...base, hero, ownSpells: true };
  // One feature is left out at a time, and the same fights are fought again.
  const parts = derived.features.filter((f) => coverageOf({ features: [f] }).runs);
  const steps = seeds * (2 + parts.length);
  let done = 0;
  const all = async (cfg) => {
    const runs = [];
    for (let seed = 1; seed <= seeds; seed += 1) {
      if (await rest(done / steps) === false) return null;
      runs.push(runCampaign({ ...cfg, seed }));
      done += 1;
    }
    return measured(runs);
  };

  const mine = await all(own);
  const plain = mine && await all({ ...base, hero: makeCharacter(classId, null, total(hero), sources) });
  if (!plain) return null;
  const worth = [];
  for (const f of parts) {
    const off = await all({ ...own, sources: { ...sources, mute: new Set([f.id]) } });
    if (!off) return null;
    const d = mine.list.map((x, i) => x - off.list[i]);
    const by = mean(d);
    const spread = Math.sqrt(mean(d.map((x) => (x - by) ** 2)) / Math.max(1, d.length - 1));
    // Twice the spread: less than that is luck, and luck has no name.
    if (by > 2 * spread && by >= 0.05) worth.push({ name: f.name, from: f.origin, damage: by });
  }
  worth.sort((a, b) => b.damage - a.damage);
  const { list, ...m } = mine;
  const { list: _, ...p } = plain;
  return { mine: m, plain: p, best: worth[0] || null, coverage, level: total(hero), classId };
}
