/**
 * What a foe of the written campaign can do, read once from its stat block:
 * its swings, the big thing it does now and then, what a hit or a failed save
 * leaves behind, and what it shrugs off. encounter.js reads the same text for
 * the first campaign, more narrowly, and is not used here.
 */

import { average, parse } from '../core/dice.js';
import { spellDice } from '../core/engine.js';
import { STATES, stateOf } from './executable.js';

const WORDS = Object.keys(STATES);

const NUM = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6 };
const HIT = /_(?:Melee|Ranged|Melee or Ranged) Attack Roll:_\s*\+(\d+)/i;
const DMG = /(\d+)(?:\s*\(([^)]*\d+d\d+[^)]*)\))?\s+(\w+)\s+damage/gi;
const SAVE = /_(\w+)\s+Saving Throw:_\s*DC\s*(\d+)/i;
const low = (s) => String(s || '').toLowerCase();

/** Dice as the fight throws them: [[n, sides], ...] and a flat part. */
export const dice = (expr) => {
  const p = parse(String(expr));
  return { sets: p.dice.map((d) => [d.n, d.sides]), flat: p.flat, mean: average(String(expr)) };
};
export function throwDice(d, rng, crit = false) {
  let n = d.flat;
  for (const [count, sides] of d.sets) for (let i = crit ? count * 2 : count; i > 0; i -= 1) n += 1 + Math.floor(rng.float() * sides);
  return Math.max(0, n);
}

const damageIn = (text) => [...text.matchAll(DMG)].map((m) => ({ dice: dice(m[2] || m[1]), type: low(m[3]) }));
/** What a hit does only now and then: after a run-up, with Advantage, or to one who is down already. */
const RARE = /straight toward|had Advantage|to 0 Hit Points/i;
const always = (text) => text.split(/(?<=\.)\s+/).filter((s) => !RARE.test(s)).join(' ');
const FAILED = /_(?:First )?Failure:_(.*?)(?=_(?:Second Failure|Success|Failure or Success|Failure by[^:]*):_|$)/is;
const statesIn = (text) => WORDS.filter((w) => new RegExp(`\\b${w} condition|\\b${w}\\b(?=[^.]*condition)`, 'i').test(text));

/** How many bodies an area reaches when they do not stand in a heap: a rule of thumb, a guess. */
export function reachOf(area) {
  if (!area) return 1;
  const by = { cone: 10, line: 30 }[area.shape] || 5;
  return Math.max(1, Math.min(6, Math.round((area.size || 5) / by)));
}

/** A spell list in a stat block: the ones that do damage, with how often. */
function castsOf(action, { spells, mechanics }, whole = false) {
  const dc = Number(/spell save DC (\d+)/i.exec(action.text)?.[1]) || 13;
  const out = [];
  for (const [, often, names] of action.text.matchAll(/\*\*(At Will|\d+\/Day(?: Each)?):\*\*([^\n]*)/gi)) {
    for (const m of names.matchAll(/([A-Z][\w' ]+?)_?\s*(?:\(level (\d) version\))?(?=[,_]|$)/g)) {
      const spell = spells.find((s) => s.name === m[1].trim());
      const mech = spell && mechanics[spell.id];
      if (!mech?.executable || !(mech.save || mech.attackRoll) || !spell.level || /minute|hour|Reaction/.test(spell.castingTime)) continue;
      if (!mech.damage) {
        // Hold Person and the like: no harm, and a turn lost.
        if (whole && mech.save && stateOf(mech.condition)) out.push({ name: spell.name, save: mech.save.ability, dc, half: false, area: reachOf(mech.area), parts: [], states: mech.condition, again: Boolean(mech.concentration), uses: /will/i.test(often) ? Infinity : Number(often[0]) });
        continue;
      }
      const got = spellDice(spell, mech, { slotLevel: Number(m[2]) || spell.level });
      out.push({ name: spell.name, save: mech.save?.ability || 'dex', dc, half: Boolean(mech.halfOnSave), area: reachOf(mech.area),
        parts: [{ dice: dice(got.dice), type: mech.damageType || 'force' }], states: mech.condition || [],
        uses: /will/i.test(often) ? Infinity : Number(often[0]) });
    }
  }
  return out;
}

/** 'Fire, Poison; Charmed' as sets of small words. */
const kinds = (text) => new Set(low(text).split(/[;,]\s*/).map((s) => s.trim()).filter(Boolean));

/** What only comes to one who is down or held already. */
const ONLY_IF = /(?:that has the|that is|has) (?:Prone|Grappled|Restrained|Incapacitated)|Grappled by/i;

/** One stat block, read. `whole`: its Bonus Actions as well, and what does no harm but takes a turn. */
export function readFoe(m, book, whole = false) {
  const attacks = [];
  const bigs = [];
  let multi = '';
  let unread = 0;
  for (const a of [...(m.actions || []), ...(whole ? (m.bonusActions || []).map((x) => ({ ...x, quick: true })) : [])]) {
    const text = a.text || '';
    if (a.quick && (HIT.test(text) || !SAVE.test(text) || ONLY_IF.test(text.split(/_(?:First )?Failure:_/i)[0]))) continue;
    if (/Multiattack/i.test(a.name)) { multi = text.split(/\.\s|, or it makes/)[0]; continue; }
    if (/^Spellcasting/i.test(a.name)) { bigs.push(...castsOf(a, book, whole)); continue; }
    const hit = HIT.exec(text);
    if (hit) {
      const after = text.split(/_Hit(?: or Miss)?:_/i)[1] || '';
      const first = after.split(/\. (?=[A-Z])|, or /)[0];
      const parts = damageIn(first);
      if (parts.length) {
        // A save against what the hit brings: only who fails it has it.
        const held = SAVE.exec(after);
        const then = held && { save: low(held[1]).slice(0, 3), dc: Number(held[2]), states: statesIn(FAILED.exec(after)?.[1] || '') };
        attacks.push({ name: a.name, bonus: Number(hit[1]), parts, states: statesIn(always(held ? after.slice(0, held.index) : after)), then: then?.states.length ? then : null });
        continue;
      }
    }
    const save = SAVE.exec(text);
    const failed = FAILED.exec(text)?.[1];
    if (save && failed) {
      const parts = damageIn(failed);
      const states = statesIn(failed);
      const area = /(\d+)-foot(?:-\w+)*[ -](Cone|Emanation|Sphere|Cube|Line|Cylinder)|(\d+)-foot-(?:long|radius)[^.]*?(Line|Sphere|Cylinder)/i.exec(text);
      if (parts.length || stateOf(states)) {
        bigs.push({ name: a.name, ...(a.quick ? { quick: true } : {}), save: low(save[1]).slice(0, 3), dc: Number(save[2]), half: /_Success:_\s*Half/i.test(text), parts, states,
          again: /repeats the save/i.test(text), frail: /ends[^.]*if it takes[^.]*damage/i.test(text),
          area: area ? reachOf({ size: Number(area[1] || area[3]), shape: low(area[2] || area[4]) }) : /each (?:creature|enemy)/i.test(text) ? 2 : 1,
          back: Number(/Recharge (\d)/i.exec(a.name)?.[1]) || null, uses: Number(/(\d+)\/Day/i.exec(a.name)?.[1]) || Infinity });
        continue;
      }
    }
    unread += 1;
  }
  // "two Claw attacks and one Bite attack" says which. "three attacks, using A or B" does not.
  const named = attacks.flatMap((a) => {
    const said = new RegExp(`\\b(one|two|three|four|five|six)\\s+${a.name.replace(/\s*\(.*$/, '').replace(/[^\w' -]/g, '.')} attack`, 'i').exec(multi);
    return said ? Array(NUM[low(said[1])]).fill(a) : [];
  });
  const count = NUM[low(/\b(one|two|three|four|five|six)\b/i.exec(multi)?.[1])] || 1;
  const mean = (a) => a.parts.reduce((n, p) => n + p.dice.mean, 0);
  const best = attacks.reduce((a, b) => (!a || mean(b) > mean(a) ? b : a), null);
  const swings = named.length ? named : best ? Array(count).fill(best) : [];
  const blow = swings.reduce((n, a) => n + mean(a), 0) * 0.6;
  for (const b of bigs) {
    b.worth = (b.parts.reduce((n, p) => n + p.dice.mean, 0) * (b.half ? 0.75 : 0.55) + (stateOf(b.states)?.lost ? blow : 0)) * Math.min(3, b.area);
  }
  const saves = Object.fromEntries(Object.entries(m.abilities || {}).map(([k, v]) => [k, v.save ?? v.mod ?? 0]));
  const immune = kinds(m.immunities);
  const trait = (what) => (m.traits || []).find((t) => what.test(t.name));
  const will = trait(/Legendary Resistance/i);
  const warded = trait(/Magic Resistance/i);
  return { id: m.id, name: m.name, type: m.type, cr: m.cr, xp: m.xp, ac: m.ac || 12, hp: m.hp || 10, saves,
    first: m.initiative ?? (m.abilities?.dex?.mod || 0), swings, bigs: bigs.filter((b) => b.worth > 0 || (whole && (b.back || b.uses < Infinity))).sort((a, b) => b.worth - a.worth), blow, unread,
    immune,
    // Failed saves it may turn into good ones, and what magic does to it: Advantage on the save, or nothing at all.
    will: will ? Number(/(\d+)\s*\/\s*Day/i.exec(will.name)?.[1]) || 3 : 0, wards: !warded ? null : /automatically succeeds/i.test(warded.text) ? 'all' : 'some',
    resists: kinds(m.resistances), weakTo: kinds(m.vulnerabilities),
    // Between the others' turns a legendary foe strikes twice more: a guess at what its list comes to.
    legend: best && (m.legendaryActions || []).length ? best : null };
}

/** Can it do nothing at all? Then it fails every Strength and Dexterity save. Who is only Incapacitated does not. */
export const helpless = (who) => Boolean(who.bad?.lost && who.bad.open);

/** How much of this kind of damage gets through. */
export const through = (foe, type) => (foe.immune.has(type) ? 0 : (foe.resists.has(type) ? 0.5 : 1) * (foe.weakTo.has(type) ? 2 : 1));
