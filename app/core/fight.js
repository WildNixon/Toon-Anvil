/**
 * The fight's own rules: the turn as one loop, effects that end, a save asked
 * of many, what a stat block says a monster can do, and the odds.
 *
 * PURE, like engine.js: no DOM, no storage, no network. The DM's fight
 * (modes/dm/runner.js) plays these on its own record and a phone reads the
 * same answers out of the copy it was sent. A "fight" here is anything shaped
 * like that record: { combatants, turn, round, timers, call }. Functions that
 * change one say so, and change it in place, as the runner does.
 *
 * Why it is its own file: "whose turn is it, and what does that end" was a
 * marker and nothing else, and every screen would have grown its own answer.
 */

import { conditionRules } from './conditions.js';
import { parse, rollOwn } from './dice.js';
import { counted, laidOn } from './laid.js';
import { defaultRng } from './rng.js';

/* ------------------------------------------------------------------ */
/* the odds                                                            */
/* ------------------------------------------------------------------ */

const both = (p, { advantage = false, disadvantage = false } = {}) => (
  advantage && !disadvantage ? 1 - (1 - p) ** 2
    : disadvantage && !advantage ? p ** 2 : p);

/**
 * The chance that an attack lands, and that it is a critical hit.
 *
 * A d20 is flat, so one die is a count of faces: a 1 never hits, a 20 always
 * does, and between them the face and the bonus must reach the Armor Class.
 * Two dice are the same count twice: the better of two misses only when both
 * miss, the worse hits only when both hit.
 */
export function hitChance(bonus, ac, mode = {}) {
  const critFrom = Math.min(20, Math.max(2, mode.critRange || 20));
  let faces = 0;
  for (let f = 2; f <= 20; f += 1) if (f >= critFrom || f + bonus >= ac) faces += 1;
  return { hit: both(faces / 20, mode), crit: both((21 - critFrom) / 20, mode) };
}

/** The chance to make a save. No face decides a save by itself. */
export function saveChance(mod, dc, mode = {}) {
  return both(Math.max(0, Math.min(20, 21 - (dc - mod))) / 20, mode);
}

/**
 * Every total a damage roll can come to, with its chance: { min, max, mean,
 * chances: Map(total -> p) }.
 *
 * Worked out and not thrown. Each die is laid over what the dice before it
 * could already make, so 17d6 is seventeen small sums and the answer is
 * exact. `crit` doubles the dice and never the flat bonus, as roll() does.
 */
export function spread(expr, { crit = false } = {}) {
  const spec = parse(expr);
  let chances = new Map([[spec.flat, 1]]);
  for (const g of spec.dice) {
    for (let i = 0; i < (crit ? g.n * 2 : g.n); i += 1) {
      const next = new Map();
      for (const [total, p] of chances) {
        for (let face = 1; face <= g.sides; face += 1) {
          const t = total + g.sign * face;
          next.set(t, (next.get(t) || 0) + p / g.sides);
        }
      }
      chances = next;
    }
  }
  let mean = 0;
  for (const [t, p] of chances) mean += Math.max(0, t) * p;
  const totals = [...chances.keys()];
  return { min: Math.max(0, Math.min(...totals)), max: Math.max(0, ...totals), mean, chances };
}

/** What one swing does on the whole: misses count as nothing, crits as more. */
export function usualDamage(act, ac, mode = {}) {
  const { hit, crit } = hitChance(act.bonus, ac, mode);
  let plain = 0;
  let doubled = 0;
  for (const part of act.parts || []) {
    plain += spread(part.dice).mean;
    doubled += spread(part.dice, { crit: true }).mean;
  }
  return (hit - crit) * plain + crit * doubled;
}

/* ------------------------------------------------------------------ */
/* what a stat block says                                              */
/* ------------------------------------------------------------------ */

const ABILITY = { strength: 'str', dexterity: 'dex', constitution: 'con',
  intelligence: 'int', wisdom: 'wis', charisma: 'cha' };
export const ABILITY_NAMES = { str: 'Strength', dex: 'Dexterity', con: 'Constitution',
  int: 'Intelligence', wis: 'Wisdom', cha: 'Charisma' };

// "13 (1d10 + 8) Slashing damage" or "1 Piercing damage": the dice if there
// are any, else the number.
const PART = String.raw`(\d+)\s*(?:\(([^)]+)\))?\s*([A-Za-z]+)\s+damage`;
const PARTS_RE = new RegExp(`^\\s*${PART}((?:\\s+plus\\s+${PART})*)`, 'i');
const MORE_RE = new RegExp(`\\s+plus\\s+${PART}`, 'gi');

/**
 * The damage after "_Hit:_" or "_Failure:_". Parts joined by a bare "plus"
 * always land together. One after a comma ("..., plus 2 (1d4) if the attack
 * roll had Advantage") depends on something, and is left for the DM.
 */
function damageParts(text) {
  const m = PARTS_RE.exec(text || '');
  if (!m) return [];
  const one = (flat, dice, type) => ({ dice: (dice || flat).replace(/\s+/g, ''), type: type.toLowerCase() });
  const out = [one(m[1], m[2], m[3])];
  for (const more of (m[4] || '').matchAll(MORE_RE)) out.push(one(more[1], more[2], more[3]));
  return out;
}

const after = (text, mark) => {
  const at = text.search(mark);
  return at < 0 ? '' : text.slice(at).replace(mark, '');
};

/** "Fire Breath (Recharge 5-6)" is Fire Breath, back on a 5 or a 6. */
function nameAndUse(raw) {
  const m = /^(.*?)\s*\(([^)]*)\)\s*$/.exec(raw || '');
  if (!m) return { name: raw || '', recharge: null, note: null };
  const r = /Recharge\s+(\d)(?:\s*-\s*\d)?$/i.exec(m[2]);
  return { name: m[1], recharge: r ? { min: Number(r[1]) } : null, note: r ? null : m[2] };
}

/**
 * Everything a monster can do, as far as its prose can be read:
 *   { key, name, from, kind, text, recharge, note, ... }
 * kind 'attack' has { bonus, parts }, 'save' has { ability, dc, parts, half },
 * 'multi' and 'other' have the words only. Nothing is left out: what cannot
 * be read can still be read by the DM.
 */
export function readActions(monster) {
  const out = [];
  const lists = [['action', monster?.actions], ['bonus', monster?.bonusActions],
    ['reaction', monster?.reactions], ['legendary', monster?.legendaryActions]];
  for (const [from, list] of lists) {
    for (const a of list || []) {
      const text = String(a.text || '');
      const use = nameAndUse(a.name);
      const act = { key: `${from}:${a.name}`, from, text, ...use, kind: 'other' };
      const atk = /_(?:Melee or Ranged|Melee|Ranged)\s+Attack Roll:_\s*([+-]\s*\d+)/i.exec(text);
      const save = /_(\w+)\s+Saving Throw:_\s*DC\s*(\d+)/i.exec(text);
      if (/^Multiattack$/i.test(use.name)) act.kind = 'multi';
      else if (atk) {
        act.kind = 'attack';
        act.bonus = Number(atk[1].replace(/\s+/g, ''));
        act.parts = damageParts(after(text, /_Hit:_/i));
      } else if (save && ABILITY[save[1].toLowerCase()]) {
        act.kind = 'save';
        act.ability = ABILITY[save[1].toLowerCase()];
        act.dc = Number(save[2]);
        act.parts = damageParts(after(text, /_(?:First )?Failure:_/i));
        act.half = /_Success:_\s*Half damage/i.test(text);
      }
      out.push(act);
    }
  }
  return out;
}

const COUNT = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6 };

/**
 * The ways to take a Multiattack: a list of options, each [{ name, n }].
 * "Two Tentacle attacks" is one option. "Three attacks, using Shortsword or
 * Light Crossbow in any combination" is one for each weapon, and the DM can
 * still roll them singly. Empty when there is none or it cannot be read.
 */
export function multiattack(monster, acts = readActions(monster)) {
  const multi = acts.find((a) => a.kind === 'multi');
  if (!multi) return [];
  const attacks = acts.filter((a) => a.kind === 'attack' && a.from === 'action');
  const named = [];
  for (const m of multi.text.matchAll(/\b(one|two|three|four|five|six)\s+([A-Z][\w' -]*?)\s+attacks?\b/g)) {
    const hit = attacks.find((a) => a.name.toLowerCase() === m[2].trim().toLowerCase());
    if (hit) named.push({ name: hit.name, n: COUNT[m[1].toLowerCase()] });
  }
  if (named.length) return [named];
  const any = /\bmakes\s+(one|two|three|four|five|six)\s+attacks?\b/i.exec(multi.text);
  if (!any) return [];
  const n = COUNT[any[1].toLowerCase()];
  const said = attacks.filter((a) => multi.text.includes(a.name));
  return (said.length ? said : attacks).map((a) => [{ name: a.name, n }]);
}

/** How many legendary actions it has between its turns. */
export function legendaryUses(monster) {
  if (!monster?.legendaryActions?.length) return 0;
  const m = /Legendary Action Uses:\s*(\d+)/i.exec(monster.legendaryLead || '');
  return m ? Number(m[1]) : 3;
}

/** What it has that must come back on a die: [{ name, min, ready }]. */
export const recharges = (monster) => readActions(monster).filter((a) => a.recharge)
  .map((a) => ({ name: a.name, min: a.recharge.min, ready: true }));

/** Its bonus to a save, or null when nobody wrote one down. */
export function saveMod(monster, ability) {
  const a = monster?.abilities?.[ability];
  const n = a?.save ?? a?.mod;
  return Number.isFinite(n) ? n : null;
}

/**
 * Foes for the fight nobody planned. Each is a stat block like the book's, so
 * everything that reads one reads these. The numbers follow the rulebook's
 * table for a monster of that challenge.
 */
const block = (id, name, crText, cr, xp, ac, hp, mods, actions) => ({
  id: `quick-${id}`, name, cr, crText, xp, ac, hp, initiative: mods[1], quick: true,
  abilities: Object.fromEntries(['str', 'dex', 'con', 'int', 'wis', 'cha']
    .map((ab, i) => [ab, { mod: mods[i], save: mods[i] }])),
  actions, bonusActions: [], reactions: [], legendaryActions: [], traits: [],
});
const strike = (name, bonus, avg, dice, type, reach = 'reach 5 ft.') => ({ name,
  text: `_${/range/.test(reach) ? 'Ranged' : 'Melee'} Attack Roll:_ +${bonus}, ${reach} _Hit:_ ${avg} (${dice}) ${type} damage.` });
export const QUICK_FOES = [
  block('weak', 'Weakling', '1/8', 0.125, 25, 12, 9, [0, 1, 0, 0, 0, 0],
    [strike('Strike', 3, 4, '1d6 + 1', 'Slashing')]),
  block('skirmisher', 'Skirmisher', '1/4', 0.25, 50, 13, 13, [0, 2, 1, 0, 0, 0],
    [strike('Blade', 4, 5, '1d6 + 2', 'Slashing'), strike('Shot', 4, 5, '1d6 + 2', 'Piercing', 'range 80/320 ft.')]),
  block('soldier', 'Soldier', '1', 1, 200, 14, 30, [2, 1, 2, 0, 0, 0],
    [strike('Strike', 5, 10, '2d6 + 3', 'Slashing')]),
  block('caster', 'Caster', '2', 2, 450, 12, 40, [0, 2, 1, 3, 1, 0],
    [strike('Bolt', 5, 8, '1d10 + 3', 'Force', 'range 120 ft.'),
      { name: 'Burst (Recharge 5-6)', text: '_Dexterity Saving Throw:_ DC 13, each creature in a 20-foot-radius Sphere. '
        + '_Failure:_ 13 (3d8) Fire damage. _Success:_ Half damage.' }]),
  block('brute', 'Brute', '3', 3, 700, 14, 75, [4, 0, 3, -1, 0, -1],
    [{ name: 'Multiattack', text: 'The brute makes two Smash attacks.' },
      strike('Smash', 6, 13, '2d8 + 4', 'Bludgeoning')]),
  block('champion', 'Champion', '5', 5, 1800, 16, 110, [4, 2, 3, 0, 1, 1],
    [{ name: 'Multiattack', text: 'The champion makes two Greatblade attacks.' },
      strike('Greatblade', 7, 16, '2d10 + 5', 'Slashing')]),
];

/* ------------------------------------------------------------------ */
/* the order                                                           */
/* ------------------------------------------------------------------ */

/**
 * Initiative, highest first. Then a place the DM gave by hand, then the
 * better modifier, then the name: the same order however often it is sorted.
 */
export function sortOrder(list) {
  return list.sort((a, b) => (b.init ?? -99) - (a.init ?? -99)
    || (a.ord || 0) - (b.ord || 0)
    || ((b.initMod || 0) - (a.initMod || 0))
    || String(a.name).localeCompare(String(b.name)));
}

/**
 * One place earlier (-1) or later (+1). Whoever moves takes the number of
 * the one they pass, and everybody on that number is given a place by hand,
 * so the next sort leaves them where the DM put them. False at either end.
 */
export function moveInOrder(list, id, by) {
  const i = list.findIndex((c) => c.id === id);
  const j = i + (by < 0 ? -1 : 1);
  if (i < 0 || j < 0 || j >= list.length) return false;
  const mover = list[i];
  const passed = list[j];
  if (mover.init == null || passed.init == null) return false;
  list[i] = passed;
  list[j] = mover;
  mover.init = passed.init;
  mover.initBy = 'dm';
  let n = 0;
  for (const c of list) if (c.init === passed.init) c.ord = (n += 1);
  return true;
}

/* ------------------------------------------------------------------ */
/* the turn                                                            */
/* ------------------------------------------------------------------ */

/** No turn for a foe at 0 hit points. A hero there makes death saves. */
export const passes = (c) => c.kind !== 'pc' && !c.hpHidden && Number(c.hp) <= 0;
const passesFor = (c) => passes(c) || (c.hpHidden && c.band === 'down' && c.kind !== 'pc');

/** The place of whoever acts after `from`, or `from` when nobody else can. */
function placeAfter(list, from, by = 1) {
  const n = list.length;
  for (let k = 1; k <= n; k += 1) {
    const at = (((from + by * k) % n) + n) % n;
    if (!passesFor(list[at])) return at;
  }
  return from;
}

/** Who is up after the one who is up now, or null before the fight. */
export function nextUp(fight) {
  const list = fight?.combatants || [];
  if (!fight?.started || list.length < 2) return null;
  const at = placeAfter(list, fight.turn || 0);
  return at === (fight.turn || 0) ? null : list[at];
}

const newId = () => Math.random().toString(36).slice(2, 10);

/**
 * An effect with an end: { id, on, name, at, whose, turns, cond }. It ends
 * at the start or the end ('at') of the turn of `whose`, the `turns`-th time
 * that comes. With 'never' for `at` it is a name that stays until removed. `cond` says the name is a condition on the one it is `on`, to
 * be taken off them when it ends.
 */
export function addTimer(fight, { on, name, at = 'end', whose = on, turns = 1, cond = false }) {
  const timer = { id: `t${newId()}`, on, name: String(name).trim(), at: ['start', 'end', 'never'].includes(at) ? at : 'end',
    whose, turns: Math.max(1, Math.floor(Number(turns) || 1)), cond: Boolean(cond) };
  // The same thing on the same one again starts over: it does not stack.
  fight.timers = [...(fight.timers || []).filter((t) => !(t.on === on && t.name === timer.name)), timer];
  return timer;
}

/** Take timers away without their ending: the condition was lifted by hand. */
export function dropTimers(fight, match) {
  fight.timers = (fight.timers || []).filter((t) => !match(t));
}

/**
 * Somebody left the fight. What was on them goes with them. What was counted
 * by their turns is counted by the turns of the one it is on instead: "until
 * the end of the lich's next turn" still ends, a round later at most.
 */
export function timersWithout(fight, id) {
  fight.timers = (fight.timers || []).filter((t) => t.on !== id)
    .map((t) => (t.whose === id ? { ...t, whose: t.on } : t));
}

/** Count down what this moment counts, and give back what ended. */
function expire(fight, at, whose) {
  const ended = [];
  fight.timers = (fight.timers || []).flatMap((t) => {
    if (t.at !== at || t.whose !== whose) return [t];
    if (t.turns > 1) return [{ ...t, turns: t.turns - 1 }];
    ended.push(t);
    return [];
  });
  for (const t of ended) {
    const c = t.cond && fight.combatants.find((x) => x.id === t.on);
    if (c) c.conditions = (c.conditions || []).filter((x) => x !== t.name);
  }
  return ended;
}

/**
 * When an effect ends, in the words the list of them uses. `up` is who is up
 * now: the end of their own turn that is under way is counted and is not
 * their "next".
 */
export function timerWords(t, nameOf, up = null) {
  if (t.at === 'never') return 'until removed';
  const name = nameOf(t.whose);
  const whose = name ? `${name}'s` : 'their';
  const more = t.turns - (t.at === 'end' && up === t.whose ? 1 : 0);
  if (more <= 0) return `until the end of ${whose} turn`;
  return more > 1 ? `for ${more} more of ${whose} turns` : `until the ${t.at} of ${whose} next turn`;
}

/**
 * The turn of `to` begins: what ends at its start ends, their legendary
 * actions and their reaction come back, and each thing they have that
 * recharges is rolled for. `had` is what stepBack() needs of before.
 */
function begin(fight, to, rng) {
  const had = { left: to.legendary?.left, reacted: Boolean(to.reacted) };
  const ended = expire(fight, 'start', to.id);
  let legendary = false;
  if (to.legendary && to.legendary.left < to.legendary.max) {
    to.legendary = { ...to.legendary, left: to.legendary.max };
    legendary = true;
  }
  if (to.reacted) delete to.reacted;
  const recharged = [];
  if (to.recharge?.some((r) => !r.ready)) {
    to.recharge = to.recharge.map((r) => {
      if (r.ready) return r;
      const roll = rng.die(6);
      recharged.push({ name: r.name, roll, ready: roll >= r.min });
      return { ...r, ready: roll >= r.min };
    });
  }
  return { ended, legendary, recharged, had };
}

/**
 * Next turn, as one step. In order: what ends at the end of this turn ends;
 * the marker moves on, past foes who are down, and round the end of the list
 * into a new round; then the turn of the one who is now up begins.
 *
 * Changes `fight` in place and answers what it did:
 *   { from, to, round, ended: [timer], recharged: [{ name, roll, ready }],
 *     legendary, undo }
 * `undo` given to stepBack() takes the step back.
 */
export function step(fight, { rng = defaultRng } = {}) {
  const list = fight.combatants || [];
  if (!list.length) return null;
  const from = list[fight.turn] || null;
  const was = fight.round;
  const ended = from ? expire(fight, 'end', from.id) : [];
  const at = placeAfter(list, fight.turn);
  const round = at <= fight.turn;
  fight.turn = at;
  if (round) fight.round += 1;

  const to = list[at];
  const began = begin(fight, to, rng);
  ended.push(...began.ended);
  const { legendary, recharged, had } = began;
  return { from, to, round, ended, recharged, legendary,
    undo: { from: from?.id ?? null, to: to.id, round: was, ended, recharged, legendary, had } };
}

/**
 * Take a step back, and nothing that was done since: a condition given, a
 * legendary action spent, a place changed by hand all stay. Answers the
 * effects that are on again.
 */
export function stepBack(fight, undo) {
  const list = fight.combatants || [];
  const at = list.findIndex((c) => c.id === undo.from);
  if (at >= 0) fight.turn = at;
  fight.round = undo.round;
  // What the step counted is to come again, also for an effect begun since.
  const now = (fight.timers || []).map((t) => ((t.at === 'end' && t.whose === undo.from)
    || (t.at === 'start' && t.whose === undo.to) ? { ...t, turns: t.turns + 1 } : t));
  const back = undo.ended.filter((t) => list.some((c) => c.id === t.on)
    && !now.some((x) => x.on === t.on && x.name === t.name));
  fight.timers = [...back, ...now];
  for (const t of back) {
    const c = t.cond && list.find((x) => x.id === t.on);
    if (c && !(c.conditions || []).includes(t.name)) c.conditions = [...(c.conditions || []), t.name];
  }
  const to = list.find((c) => c.id === undo.to);
  if (!to) return back;
  if (undo.legendary && to.legendary) {
    const spent = to.legendary.max - to.legendary.left;
    to.legendary = { ...to.legendary, left: Math.max(0, undo.had.left - spent) };
  }
  if (undo.had.reacted) to.reacted = true;
  const rolled = undo.recharged.filter((r) => r.ready).map((r) => r.name);
  if (rolled.length && to.recharge) {
    to.recharge = to.recharge.map((r) => (rolled.includes(r.name) ? { ...r, ready: false } : r));
  }
  return back;
}

/**
 * Somebody leaves the fight. The marker stays on whoever is up. When that is
 * the one who left, the next in the order is up and their turn begins, in a
 * new round when the list came round. Answers what that did, as step() does,
 * or null when nobody's turn began.
 */
export function leave(fight, id, { rng = defaultRng } = {}) {
  const at = fight.combatants.findIndex((c) => c.id === id);
  if (at < 0) return null;
  const up = fight.combatants[fight.turn]?.id ?? null;
  const list = fight.combatants.filter((c) => c.id !== id);
  fight.combatants = list;
  fight.timers = (fight.timers || []).filter((t) => t.on !== id);
  let did = null;
  if (up !== id || !fight.started || !list.length) {
    fight.turn = Math.max(0, list.findIndex((c) => c.id === up));
  } else {
    const next = placeAfter(list, at - 1);
    const to = list[next];
    fight.turn = to ? next : 0;
    if (to && !passesFor(to)) {
      const round = next < at;
      if (round) fight.round += 1;
      did = { from: null, to, round, ...begin(fight, to, rng) };
    }
  }
  timersWithout(fight, id);
  return did;
}

/** One turn back and nothing else: the marker, past foes who are down. */
export function markerBack(fight) {
  const list = fight.combatants || [];
  if (!list.length) return;
  const at = placeAfter(list, fight.turn, -1);
  if (at >= fight.turn) {
    if (fight.round <= 1) return;        // nobody was up before the first
    fight.round -= 1;
  }
  fight.turn = at;
}

/**
 * What the top of the fight says about a step, in plain lines. `still(t)` names
 * what else keeps the condition on them, if anything does.
 */
export function stepLines(did, nameOf = (id) => id, still = () => null) {
  const lines = [];
  for (const t of did.ended) {
    const by = t.cond && still(t);
    lines.push(by ? `${t.name} ends on ${nameOf(t.on)}, who still has it from ${by}` : `${t.name} ends on ${nameOf(t.on)}`);
  }
  if (did.legendary) lines.push(`${did.to.name} has its legendary actions back`);
  for (const r of did.recharged) {
    lines.push(r.ready ? `${r.name} is back (rolled ${r.roll})` : `${r.name} is not back yet (rolled ${r.roll})`);
  }
  return lines;
}

/* ------------------------------------------------------------------ */
/* a save, asked of many                                               */
/* ------------------------------------------------------------------ */

/**
 * What a condition does to a save: { fails } when it cannot be made at all,
 * { disadvantage } when it is harder. Strength and Dexterity only.
 */
export function saveEdge(conditions, ability) {
  const does = conditionRules(conditions);
  if ((ability === 'str' || ability === 'dex') && does.fails.length) return { fails: true };
  return ability === 'dex' && does.dexSave.length ? { disadvantage: true } : {};
}

/**
 * One save for many: { id, ability, dc, label, showDc, damage, type, half,
 * also: [{ amount, type }] when it hurts in more ways than one,
 * targets: [combatant id], answers: { id: { total, nat, by, pass } } }.
 * `by` is who gave the answer: 'app' (rolled here), 'player' (their phone
 * rolled), 'hand' (real dice, typed) or 'dm' (decided, with no total).
 */
export function newCall({ ability, dc, targets, label = '', showDc = false, damage = null, type = null, half = true, also = [] }) {
  const n = Math.floor(Number(damage));
  const more = also.map((p) => ({ amount: Math.floor(Number(p.amount)), type: p.type || null })).filter((p) => p.amount > 0);
  return { id: `s${newId()}`, ability, dc: Math.max(1, Math.min(40, Math.floor(Number(dc) || 10))),
    label: String(label || '').trim().slice(0, 60), showDc: Boolean(showDc),
    damage: Number.isFinite(n) && n > 0 ? n : null, type: type || null, half: Boolean(half),
    ...(more.length ? { also: more } : {}),
    targets: [...new Set(targets)], answers: {} };
}

/** A total came in. The first one stands: a second is not a second try. */
export function answerCall(call, id, { total, nat = null, by = 'app' }) {
  if (!call.targets.includes(id) || call.answers[id] || !Number.isFinite(total)) return false;
  call.answers[id] = { total, nat, by, pass: total >= call.dc };
  return true;
}

/** The DM says how it went, or turns an answer over. */
export function decideCall(call, id, pass) {
  if (!call.targets.includes(id)) return;
  call.answers[id] = { ...(call.answers[id] || { by: 'dm' }), pass: Boolean(pass) };
}

/**
 * Roll for everybody the app can roll for: `modOf(row)` gives the bonus, or
 * null for one whose save nobody knows, and `lain(row)` the effects on it, so
 * Bane counts here too. Heroes are left to their players.
 */
export function rollCall(call, rows, modOf, rng = defaultRng, lain = () => null) {
  for (const c of rows) {
    if (!call.targets.includes(c.id) || call.answers[c.id] || c.kind === 'pc') continue;
    const effects = lain(c);
    if (saveEdge(counted(c, effects).conditions, call.ability).fails) { call.answers[c.id] = { by: 'dm', pass: false, why: 'cannot move' }; continue; }
    const mod = modOf(c);
    if (mod === null || mod === undefined) continue;
    const r = rollOwn(laidOn(mod, { effects, conditions: c.conditions }, 'save', `save:${call.ability}`), {}, rng);
    answerCall(call, c.id, { total: r.total, nat: r.nat, by: 'app' });
  }
}

/** Who has not answered yet. */
export const callWaiting = (call) => call.targets.filter((id) => !call.answers[id]);

/** What each one takes: all of it, half of it or none. Null with no damage. */
export function callDamage(call, id) {
  const parts = callParts(call, id);
  return parts && parts.reduce((n, p) => n + p.amount, 0);
}

/** Every kind of damage this call does on a failure: [{ amount, type }]. */
export const callHurts = (call) => [{ amount: call.damage || 0, type: call.type || null }, ...(call.also || [])]
  .filter((p) => p.amount > 0);

/** The same for one of them, by how they did. Half is half of the whole. */
export function callParts(call, id) {
  const a = call.answers[id];
  const all = callHurts(call);
  if (!all.length || !a) return null;
  if (!a.pass) return all;
  let left = call.half ? Math.floor(all.reduce((n, p) => n + p.amount, 0) / 2) : 0;
  return all.map((p, i) => {
    const amount = i === all.length - 1 ? left : Math.min(left, Math.floor(p.amount / 2));
    left -= amount;
    return { ...p, amount };
  });
}

/**
 * The heroes of `mine` who are asked and have not answered, in the fight as
 * a phone was sent it: [{ id, characterId, name }].
 */
export function askedOf(fight, mine) {
  const call = fight?.call;
  if (!call || !mine) return [];
  return (fight.combatants || []).filter((c) => c.kind === 'pc' && mine.has(c.characterId)
    && call.targets.includes(c.id) && !call.answers?.[c.id]);
}
