/**
 * What a casting asks before it is paid for, and what it leaves behind.
 *
 * castNow() is the one function that casts. It looks at the hero as they are
 * when the save's turn comes, and answers either "done", with the hero
 * afterwards, or "ask", with every question at once. A question is never a
 * refusal: each has a `key`, the person says yes to the keys they were shown,
 * and castNow() is called again with those. When another device changed the
 * hero meanwhile there is a key nobody agreed to, and that one is asked. Until
 * everything is agreed nothing is paid, rolled or written. Only what is still to
 * be agreed comes back, so the keys of an earlier yes are handed over again.
 *
 * Pure: nothing here shows or saves anything. The rules behind each question
 * are in docs/foundry/research/3.10-design.md.
 */

import { endConcentration, startConcentration } from './engine.js';
import { castingFor } from './heroacts.js';
import { gearLack, loadMaterials, materialsFor, takeMaterials, worthOf } from './materials.js';
import { heldNow } from './owed.js';
import { payFor, planWords } from './spellcast.js';

export { loadMaterials };

/* ------------------------------------------------------------------ */
/* the spell's own words                                               */
/* ------------------------------------------------------------------ */

const LONG = /^(\d+)\s*(minute|hour)s?\b/i;

/** Does casting it need Concentration? A spell that takes a minute or more does while it is cast, and so does a Ritual. */
export const needsFocus = (spell, { ritual = false } = {}) => (
  Boolean(spell.concentration || ritual) || LONG.test(spell.castingTime || ''));

/** May this hero cast it as a Ritual? It has the tag, and they have it prepared. */
export function canRitual(d, spell) {
  const sc = d.spellcasting;
  if (!spell.ritual || !sc) return false;
  return [...(sc.prepared || []), ...(sc.known || [])].includes(spell.id)
    || (sc.alwaysPrepared || []).some((s) => s.name === spell.name);
}

/** How long the Ritual takes: ten minutes more than the spell does. */
export function ritualMinutes(spell) {
  const m = LONG.exec(spell.castingTime || '');
  return 10 + (m ? Number(m[1]) * (m[2].toLowerCase() === 'hour' ? 60 : 1) : 0);
}

/** How many it reaches from a slot of this level, or null when the spell does not say it takes more from a bigger one. */
export function targetsAt(spell, slotLevel) {
  const up = Math.max(0, slotLevel - spell.level);
  // A made spell says it in numbers, and also when it is the same from every slot.
  if (spell.custom && spell.how) {
    const n = (spell.how.targets || 1) + (spell.how.up?.targets || 0) * up;
    return !spell.how.words && (n > 1 || spell.how.up?.targets) ? n : null;
  }
  // "One additional bolt leaps ... to another target": the first and three more.
  if (spell.id === 'chain-lightning') return 4 + up;
  if (!/\b(target|affect) one additional [^.]* for each spell slot level above \d/i.test(spell.higherLevel || '')) return null;
  return (/\bup to three creatures\b/i.test(spell.text || '') ? 3 : 1) + up;
}

const targetWords = (n) => `${n} target${n === 1 ? '' : 's'}`;

/** What stands beside a slot in the choice: "2 targets, WIS save DC 15". */
export const castWords = (plan, targets) => [targets ? targetWords(targets) : '', planWords(plan)].filter(Boolean).join(', ');

/* ------------------------------------------------------------------ */
/* one casting                                                         */
/* ------------------------------------------------------------------ */

/** The spells cast from a slot on this turn of the fight, oldest first. */
const slotsThisTurn = (hero, turn) => (
  turn && hero.slotTurn?.turn === turn && Array.isArray(hero.slotTurn.spells) ? hero.slotTurn.spells : []);

/**
 * Cast it, or say what has to be asked first.
 *
 * `d` is derive() of this very hero. `how` is as payFor() takes it: {} for the
 * lowest slot that fits, {slot}, {pact}, {pool}, {free} or {ritual: true}.
 * {ready: what readyOf() made} beside one of those holds the spell with
 * Concentration and nothing happens yet, {held: true, level} lets it go off.
 * `turn` is the fight's own mark (turnKeyOf() in fight.js), null outside one.
 * `agreed` are the keys somebody said yes to, and `remember` says that they
 * have the material that is only shown and do not want to be asked again.
 * `alone(level)`: from this slot the spell lasts without Concentration.
 *
 * { ok, reason: 'ok' | 'ask' | 'ritual' | 'no slot' | 'pool' | 'gear', questions, hero,
 *   level, paid: 'slot' | 'pact' | 'pool' | 'free' | 'ritual' | 'cantrip' |
 *   null, n, minutes, targets, used, took, without, events }, `n` of how many a pool
 *   gave, and `say` with a refusal: why, in words
 * `took` is the entries of the pack that `used` names, as they were.
 * Unless `ok`, `hero` is the one that was given, untouched.
 */
export function castNow(hero, d, spell, how = {}, { turn = null, agreed = [], remember = false, alone = null } = {}) {
  const no = (reason, questions = []) => ({ ok: false, reason, questions, hero, level: null, paid: null, minutes: null,
    targets: null, used: [], took: [], without: [], events: [] });
  if (how.ritual && !canRitual(d, spell)) return no('ritual');
  const pay = payFor(hero, d, spell, how);
  if (pay.error) return { ...no(how.pool ? 'pool' : 'no slot'), say: pay.error };
  const paid = how.ritual ? 'ritual' : how.held ? 'held' : how.pool ? 'pool' : !spell.level ? 'cantrip' : how.free ? 'free'
    : 'pactUsed' in pay.patch ? 'pact' : 'slot';
  const gear = how.held ? null : gearLack(spell, d);
  if (gear?.shut) return { ...no('gear'), say: `${spell.name} needs ${gear.what}. There is none in your pack.` };
  const fromSlot = paid === 'slot' || paid === 'pact';

  const questions = [];
  // What they concentrate on is this very spell, held until now.
  const own = Boolean(how.held) && hero.readied?.spell?.id === spell.id && hero.concentration === spell.name;
  const held = own ? null : hero.concentration || null;
  // A feature may cast it in a time of its own (Pact of the Chain), and only without a slot.
  const granted = (d.grantedSpells || []).find((s) => s.name === spell.name);
  const time = (paid === 'free' && granted?.castingTime) || spell.castingTime;
  const holds = Boolean(how.ready) || (Boolean(spell.concentration) && !alone?.(pay.level));
  const focus = needsFocus({ ...spell, castingTime: time, concentration: holds }, { ritual: Boolean(how.ritual) });
  if (focus && held) {
    questions.push({ kind: 'concentration', key: `concentration:${held}`, on: held, long: !holds });
  }
  const before = slotsThisTurn(hero, turn);
  if (fromSlot && before.length) questions.push({ kind: 'slot', key: `slot:${turn}:${before.length}`, spells: [...before] });

  const parts = how.held || granted?.noMaterial ? [] : materialsFor(spell);
  const taken = takeMaterials(hero.inventory, parts);
  const waved = Array.isArray(hero.hasMaterials) && hero.hasMaterials.includes(spell.id);
  const without = [];
  if (gear && !gear.pass) {
    if (!remember) without.push(gear.what);
    questions.push({ kind: 'gear', key: 'gear', what: gear.what });
  }
  let shown = false;      // something that is only shown is missing
  parts.forEach((part, i) => {
    const hit = taken.found[i];
    if (hit && part.used) {
      // Of several heaps a yes is to how much of each: that changes with what is in the pack.
      const heaps = [hit, ...hit.more].map((h) => `${h.entry.id ?? h.entry.name}${hit.more.length ? `*${h.units}` : ''}`);
      questions.push({ kind: 'material', state: 'uses', key: `material:uses:${heaps.join('+')}`, part, item: hit.entry, units: hit.units, more: hit.more });
    } else if (!hit && (part.used || !waved)) {
      shown ||= !part.used;
      // "I have it" is an answer for this casting too, not only for the next.
      if (part.used || !remember) without.push(part.what);
      questions.push({ kind: 'material', state: 'missing', key: `material:missing:${i}`, part, item: null });
    }
  });
  const open = questions.filter((q) => !agreed.includes(q.key));
  if (open.length) return no('ask', open);

  let next = { ...hero, ...pay.patch };
  let events = [];
  if (how.held) delete next.readied;
  if (own) next = { ...next, concentration: null, concentrationId: null, concentrationSaves: null };
  if (focus) {
    ({ hero: next, events } = holds ? startConcentration(next, spell.name, 'cast', how.ready ? null : pay.level)
      : endConcentration(next, 'cast', { to: spell.name }));
  }
  if (how.ready) next = { ...next, readied: { ...how.ready, spell: { id: spell.id, name: spell.name, level: pay.level } } };
  if (fromSlot && turn) next = { ...next, slotTurn: { turn, spells: [...before, spell.name] } };
  if (gear?.pass) { next = { ...next }; delete next.castPass; }
  if (remember && gear && !gear.pass) next = { ...next, hasMaterials: [...(next.hasMaterials || []), 'focus'] };
  if (taken.used.length) next = { ...next, inventory: taken.pack };
  if (remember && shown) next = { ...next, hasMaterials: [...(next.hasMaterials || []), spell.id] };
  return { ok: true, reason: 'ok', questions: [], hero: next, level: pay.level, paid, ...(pay.n ? { n: pay.n } : {}), minutes: how.ritual ? ritualMinutes(spell) : null,
    targets: targetsAt(spell, pay.level), used: taken.used, took: taken.took, without, events };
}

/**
 * All that this casting took from `hero`, as giveBack() in owed.js puts it
 * back when nobody got the spell: { slot | pact | use, n, of, turn, things,
 * ended }, or null for nothing. `done` is castNow()'s answer.
 */
export function tookBy(hero, done, how, d) {
  const took = done.paid === 'slot' ? { slot: done.level } : done.paid === 'pact' ? { pact: true }
    : done.paid === 'pool' ? { use: how.pool, n: done.n || 1, of: d.resources.find((r) => r.name === how.pool)?.max } : {};
  if (done.hero.slotTurn !== hero.slotTurn && done.hero.slotTurn) {
    took.turn = { turn: done.hero.slotTurn.turn, spell: done.hero.slotTurn.spells.at(-1) };
  }
  if (done.took.length) took.things = done.took;
  // A minute of casting ended what they held, and nothing took its place.
  if (hero.concentration && !done.hero.concentration) took.ended = { held: heldNow(hero), last: done.hero.concentrationLast?.id };
  return Object.keys(took).length ? took : null;
}

/**
 * The slip of a thumb, undone: one slot of this level back, or a Pact Magic
 * slot for null. The casting did not happen, so it does not count for the turn.
 */
export function giveSlotBack(hero, level = null) {
  const back = level === null ? { pactUsed: Math.max(0, (hero.pactUsed || 0) - 1) }
    : { slotState: { ...(hero.slotState || {}), [level]: Math.max(0, (hero.slotState?.[level] || 0) - 1) } };
  return { ...hero, ...back, ...(hero.slotTurn ? { slotTurn: null } : {}) };
}

const listed = (names) => (names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names.at(-1)}` : names[0]);

/** One question, as the sheet says it. */
export function questionWords(q, spell) {
  if (q.kind === 'concentration') {
    if (q.long) return `You are concentrating on ${q.on}. Casting this takes a minute or more, and ends ${q.on}.`;
    return `You are concentrating on ${q.on}. Casting ${q.on === spell.name ? 'it again ends the first one' : `${spell.name} ends it`}.`;
  }
  if (q.kind === 'slot') {
    return `You cast ${listed(q.spells)} with ${q.spells.length > 1 ? 'slots' : 'a slot'} this turn. The 2024 rule is one spell slot a turn.`;
  }
  if (q.kind === 'gear') return `${spell.name} has a material. For that you need ${q.what}, and there is none in your pack.`;
  if (q.state === 'missing') {
    return `${spell.name} asks for ${q.part.what}${q.part.used ? ', which the spell uses up' : ''}. There is none in your pack.`;
  }
  const heap = (item, units) => {
    const worth = worthOf(item);
    const said = /\bGP\b/i.test(item.name) || worth === null ? ''
      : ` (${(worth / 100).toLocaleString('en-US')} GP${units > 1 ? ' each' : ''})`;
    return `${units > 1 ? `${units} x ` : ''}${item.name}${said}`;
  };
  // Of several heaps each has a worth: one nobody knows it of is never among them.
  return `This uses up: ${listed([heap(q.item, q.units), ...(q.more || []).map((h) => heap(h.entry, h.units))])}.${
    worthOf(q.item) === null ? ' The app does not know what it is worth.' : ''}`;
}

/* ------------------------------------------------------------------ */
/* what the DM and the Story are told                                  */
/* ------------------------------------------------------------------ */

/** Not worked out in spell-mechanics.json, though each asks for a save at once. */
const ALSO_ASKS = new Set(['animal-messenger', 'calm-emotions', 'confusion', 'counterspell', 'enlarge-reduce', 'enthrall',
  'faerie-fire', 'gust-of-wind', 'hideous-laughter', 'levitate', 'polymorph', 'ray-of-enfeeblement', 'resilient-sphere',
  'reverse-gravity', 'scrying', 'slow', 'true-polymorph']);

/**
 * The save this casting asks of the DM's foes, or null: { spellId, save, dc,
 * half, damage: [{ amount, type }], targets? }. `plan` and `res` are what
 * planSpell() and rollSpell() gave.
 */
export function askOf(spell, mech, plan, res, { d, targets = null } = {}) {
  const by = plan?.save ? plan : plan?.then?.save ? plan.then : null;
  const more = targets ? { targets } : {};
  if (by) return { spellId: spell.id, save: by.save, dc: by.dc, half: Boolean(by.half), damage: res?.asked || [], ...more };
  if (plan || !ALSO_ASKS.has(spell.id) || !mech?.save) return null;
  const dc = castingFor(d, spell)?.saveDc;
  return dc ? { spellId: spell.id, save: mech.save.ability, dc, half: false, damage: [], ...more } : null;
}

/** "The DM is asked: WIS save DC 15, 2 targets." In a fight; without one the player says it. */
export function askWords(ask, { fight = false } = {}) {
  if (!ask) return null;
  return `${fight ? 'The DM is asked' : 'Tell the DM'}: ${ask.save.toUpperCase()} save DC ${ask.dc}${ask.targets ? `, ${targetWords(ask.targets)}` : ''}.`;
}

/** The Story's line of a casting. `done` is castNow()'s answer, `res` rollSpell()'s and `ask` askOf()'s. */
export function castEvent(hero, spell, done, { res = null, ask = null } = {}) {
  return { type: 'spell_cast', characterId: hero.id, payload: {
    spell: spell.name, level: done.level,
    ...(done.paid === 'ritual' ? { ritual: true, minutes: done.minutes } : {}),
    ...(done.targets ? { targets: done.targets } : {}),
    ...(done.used?.length ? { used: done.used } : {}),
    ...(done.without?.length ? { without: done.without } : {}),
    ...(res ? { result: res.line } : {}),
    ...(ask ? { ask } : {}),
    ...(res?.hits?.length ? { hits: res.hits } : {}),
    // Its caster may still take it back, and then the DM is asked nothing.
    ...((ask || res?.hits?.length) && done.owed ? { act: done.owed } : {}),
  } };
}
