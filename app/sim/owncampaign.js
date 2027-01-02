/**
 * A DM's own campaign in the form of the written one, so that a thing can be
 * balanced against the fights of that table. A simple version.
 *
 * It takes a list of fights: [{ name?, level, foes: [{ id or name, count }],
 * wave?: { round, foes }, day? }]. Three places in the app have one:
 *
 *   an imported adventure   fightsOfPages(): each page that stands beside a stat
 *                           block or speaks of one with a number. The book says
 *                           no level for a page, so the levels are spread over
 *                           the pages in their order: a GUESS
 *   prepared fights         fightsPrepared(): the foes and the counts are exact,
 *                           and the level is for the DM to say
 *   the log of the campaign fightsPlayed(): only the fights a player ran on the
 *                           combat screen name their foes. The DM's own fight
 *                           writes how many and how hard, and not who
 *
 * Scenes outside the fights, days and rests are in none of them. Days are made
 * here: three fights, and a short rest after the second. How the hero grows and
 * what the allies are comes from the written campaign.
 */

import { foesOn } from '../core/adventure.js';
import { hashString } from '../core/rng.js';
import { CR_XP, encounterBudget, fightDifficulty } from '../core/rules2024.js';

const plain = (s) => String(s || '').toLowerCase().replace(/\s+/g, ' ').trim();
const between = (n, low, high) => Math.max(low, Math.min(high, n));

/**
 * Its id is a fingerprint of all that moves an answer: the fights, their levels
 * and their order, the DM's stat blocks in them, and the written campaign the
 * hero comes from. So a changed campaign is another campaign. No name is in it,
 * and the id says none: it goes with a subclass that is shared.
 *
 * @param {object} what { name?, fights, monsters, own?, base, perDay? }
 *   `monsters` the compendium, `own` the DM's stat blocks (custom-monsters),
 *   `base` the written campaign
 * @returns {{ campaign, left }} `left`: what could not be used, in words, for
 *   the DM to see. The campaign has only the levels that have a fight
 */
export function campaignOf({ name = 'My campaign', fights, monsters, own = [], base, perDay = 3 }) {
  const all = [...own, ...monsters];
  const byId = new Map([...all].reverse().map((m) => [m.id, m]));
  const byName = new Map([...all].reverse().map((m) => [plain(m.name), m]));
  const left = [];
  const used = new Set();
  const read = (foes, where) => (foes || []).flatMap((f) => {
    const m = byId.get(f.id) || byName.get(plain(f.name || f.id));
    const fits = m && m.hp > 0 && (m.actions || []).length;
    if (!fits) { left.push(`${where}: ${f.name || f.id} ${m ? 'has no hit points or no actions' : 'is no monster known here'}`); return []; }
    used.add(m.id);
    return [[m.id, between(Math.round(Number(f.count) || 1), 1, 20)]];
  });
  const levels = new Map();
  fights.forEach((f, i) => {
    const where = f.name || `Fight ${i + 1}`;
    const level = Math.round(Number(f.level));
    if (!(level >= 1 && level <= 20)) { left.push(`${where}: no level from 1 to 20`); return; }
    const foes = read(f.foes, where);
    if (!foes.length) return;
    const party = [level, level, level, level];
    const later = f.wave ? read(f.wave.foes, where) : [];
    const xp = [...foes, ...later].reduce((n, [m, c]) => n + (byId.get(m).xp || CR_XP[byId.get(m).cr] || 0) * c, 0);
    if (xp > 3 * encounterBudget(party, 'high')) { left.push(`${where}: more than three times the budget of a high fight at level ${level}, so it is no fight this party has`); return; }
    if (!levels.has(level)) levels.set(level, []);
    levels.get(level).push({ day: f.day ?? null, step: { fight: where, hard: fightDifficulty(xp, party) || 'unknown', foes,
      ...(later.length ? { wave: { round: f.wave.round || 3, foes: later } } : {}) } });
  });
  const daysOf = (list) => {
    const days = [];
    let last;
    for (const { day, step } of list) {
      const now = days.at(-1);
      if (!now || (day === null ? now.length >= perDay : day !== last)) days.push([step]); else now.push(step);
      last = day;
    }
    return days.map((steps, i) => ({ kind: 'own', name: `Day ${i + 1}`, steps: steps.flatMap((s, n) => (n % 2 === 1 && n < steps.length - 1 ? [s, { rest: 'short' }] : [s])) }));
  };
  const { hero, allies, foes, stances, moves, friends, notCast } = base;
  const made = [...levels].sort((a, b) => a[0] - b[0]).map(([level, list]) => ({ level, place: name, days: daysOf(list) }));
  const blocks = own.filter((m) => used.has(m.id));
  const says = JSON.stringify([base.id, made.map((l) => [l.level, l.days.map((d) => d.steps.map((s) => s.rest || [s.foes, s.wave || null]))]),
    blocks.map(({ name: _, ...block }) => block)]);
  const id = `own-${hashString(says).toString(36)}${hashString(`${says}|again`).toString(36)}`;
  return { left, campaign: { id, name, numbersFrom: { fights: 'The DM\'s own campaign.', hero: base.name }, hero, allies, foes, stances, moves, friends, notCast, monsters: blocks, levels: made } };
}

/** The fights of an imported adventure: its pages (core/adventure.js) and the levels it is for. */
export function fightsOfPages(pages, { low = 1, high = low } = {}) {
  const with_ = [...pages].sort((a, b) => (a.order || 0) - (b.order || 0)).map((p) => ({ p, foes: foesOn(p).filter((f) => !f.with) })).filter((x) => x.foes.length);
  return with_.map(({ p, foes }, i) => ({ name: p.name, foes, level: Math.min(high, low + Math.floor((i * (high - low + 1)) / with_.length)) }));
}

/** The prepared fights of a campaign, all for one level or each for what `level` says. */
export const fightsPrepared = (campaign, level) => (campaign?.encounterTemplates || []).map((t) => ({ name: t.name,
  level: typeof level === 'function' ? level(t) : level, foes: (t.monsters || []).map((m) => ({ id: m.monsterId, count: m.count })) }));

/** The fights of the log that name their foes. `heroes`: names that are no foes. */
export function fightsPlayed(events, { level, heroes = [] }) {
  const ours = new Set(heroes.map(plain));
  return events.filter((e) => e.type === 'encounter_start' && Array.isArray(e.payload?.combatants)).map((e, i) => {
    const foes = {};
    for (const n of e.payload.combatants) {
      // "Goblin 3" is one more Goblin.
      const who = String(n).replace(/\s+\d+$/, '');
      if (!ours.has(plain(n)) && !ours.has(plain(who))) foes[who] = (foes[who] || 0) + 1;
    }
    return { name: e.payload.name || `Fight ${i + 1}`, level: typeof level === 'function' ? level(e) : level, foes: Object.entries(foes).map(([name, count]) => ({ name, count })) };
  });
}
