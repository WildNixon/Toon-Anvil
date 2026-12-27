/**
 * The written campaign: the second test campaign of the balancer, beside the
 * one in campaign.js, which is not changed by this one. The app measures in this one.
 *
 *   runCampaign({ ...cfg, campaign })   campaign is data/test-campaign.json, or
 *                                       one that owncampaign.js made
 *
 * The fights, the days and the rests are written, so the thing measured and its
 * sibling meet the same foes on the same days. What differs from campaign.js:
 *
 *   the fight goes on when the hero falls, and the party's rests are written
 *   and not earned by being hurt: else a sturdy hero scored as frail
 *   a condition costs a foe something, and a foe's condition the hero too
 *   healing heals, cantrips grow, Rage is on, a spell of an hour is not cast
 *   the hero grows (hero.js), and the three allies are worth a hero each
 *   every fight, round and foe has dice of its own (`dice`), so one more roll
 *   of the hero's does not change what the foes throw for the rest of the day
 *
 * One spell slot a turn, so the hero weighs the spell of the action against that
 * of the bonus action. Action Surge is no Magic action. A foe with Legendary
 * Resistance spends it on a failed save that would leave a condition on it, and
 * one with Magic Resistance has Advantage against spells and Magic actions. The
 * hero sees the first one spent, and lays no more conditions on that foe until
 * it has none left. What the spell of the action would do is weighed against a
 * smite after the blows as well.
 *
 * Not in it: distance, sight, terrain, weapon masteries, feats, what a feature
 * does for the allies other than healing, a spell that strikes again on later
 * turns without a new slot, Disadvantage of the Restrained on Dexterity saves,
 * and the Critical Hit on a Paralyzed or Unconscious creature from within 5 feet.
 */

import { d20, average } from '../core/dice.js';
import { CR_XP, encounterBudget } from '../core/rules2024.js';
import { hashString, seededRng } from '../core/rng.js';
import {
  concentrationDc, longRest, mitigate, pactLeft, shortRest, spellDice, suggestHitDice, useRecovery, useSlot,
} from '../core/engine.js';
import { canAfford } from './engine.js';
import { castable, stateOf } from './executable.js';
import { checkAll } from './invariants.js';
import { chooseReaction, priceOf } from './policy.js';
import { ablateEffect } from './newhero.js';
import { dice, helpless, readFoe, reachOf, throwDice, through } from './foes.js';
import { heroOf } from './hero.js';

const MAX_ROUNDS = 20;
const bump = (o, k, n = 1) => { if (k) o[k] = (o[k] || 0) + n; };
const alive = (list) => list.filter((x) => x.hp > 0);
const chance = (need) => Math.min(0.95, Math.max(0.05, (21 - need) / 20));

/** What was read once is kept: stat blocks, and dice as they are written. */
const read = new WeakMap();
const foeOf = (m, book) => { if (!read.has(m)) read.set(m, readFoe(m, book)); return read.get(m); };
const thrown = new Map();
const diceOf = (expr) => { if (!thrown.has(expr)) thrown.set(expr, dice(expr)); return thrown.get(expr); };

/** A row of the allies' table, by its names. */
const allyRow = (campaign, level) => {
  const r = campaign.allies.rows.find((x) => x[0] === level) || campaign.allies.rows.at(-1);
  const [, ac, hp, save, hit, swings, damage, burst, bursts, dc, heal, heals] = r;
  return { ac, hp, save, hit, swings, damage, burst, bursts, dc, heal, heals };
};

/* ------------------------------------------------------------------ */
/* what the hero can do                                                */
/* ------------------------------------------------------------------ */

/** The spells that can be played, read once for a level: what each does and to how many. */
function spellsOf(sheet, hero, { spells, mechanics }, notCast = []) {
  const sc = sheet.spellcasting;
  if (!sc) return [];
  const top = Math.max((sc.slots || []).length, sc.pact?.lvl || 0);
  const names = [...(sc.alwaysPrepared || []), ...(hero.classDef?.spellList || []).filter((s) => s.level !== null && s.level <= top)];
  const seen = new Set();
  const out = [];
  for (const entry of names) {
    const key = `${entry.name}|${entry.pool || ''}|${entry.atWill || ''}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const spell = spells.find((s) => s.name === entry.name);
    const mech = spell && mechanics[spell.id];
    const when = spell?.castingTime || '';
    if (!castable(spell, mech, notCast)) continue;
    const mark = mech.rider && /Bonus/.test(when) ? mech.rider : null;
    const state = stateOf(mech.condition);
    // Some are only conjured with the Bonus Action, and a Magic action throws them: they take both.
    const conjured = !mark && /Bonus/.test(when) && /(?:can take|As) a Magic action/.test(spell.text || '');
    out.push({ entry, spell, mech, mark, state, conjured, bonus: /Bonus/.test(when) && !conjured, smite: /immediately after hitting/.test(when),
      plus: (sc.damageBonuses || []).filter((b) => b.spell === spell.name || (spell.level === 0 && (spell.classes || []).includes(b.cantripsOf))).reduce((n, b) => n + b.bonus, 0),
      reach: reachOf(mech.area), type: String(mech.damageType || mech.damageTypes?.[0] || 'force').toLowerCase(),
      only: /^[^.]*\b(Humanoid|Beast)\b/.exec(spell.text || '')?.[1]?.toLowerCase() || null,
      frail: /takes (?:any )?damage/.test(spell.text || ''), at: {} });
  }
  return out;
}

/** Its dice at the level it is cast at. */
function castAt(s, slot, level) {
  return s.at[slot] ||= (() => {
    const got = spellDice(s.spell, s.mech, { slotLevel: slot, casterLevel: level });
    return { harm: got.dice ? diceOf(s.plus ? `${got.dice} + ${s.plus}` : got.dice) : null, heal: got.healDice && got.healDice !== 'mod' ? diceOf(got.healDice) : null, shots: got.projectiles };
  })();
}

/* ------------------------------------------------------------------ */
/* one fight                                                           */
/* ------------------------------------------------------------------ */

function fight(F) {
  const { hero, level, party, allies, step, monsters, book, tally, cov, seed, where, table } = F;
  const { character } = hero;
  const pc = party[0];
  const stream = (...who) => seededRng(hashString(`${seed}:${where}:${who.join(':')}`));
  const budget = encounterBudget([level, level, level, level], 'moderate');
  let nth = 0;
  const bring = (list) => list.flatMap(([id, count]) => {
    const block = monsters.get(id);
    if (!block) return [];
    const kit = foeOf(block, book);
    return Array.from({ length: count }, () => ({ n: nth += 1, kit, hp: kit.hp, max: kit.hp, ac: kit.ac, bad: null, waits: new Map(), used: {}, will: kit.will, shown: false, xp: kit.xp || CR_XP[kit.cr] || 0 }));
  });
  const foes = bring(step.foes);
  let wave = step.wave ? { round: step.wave.round, foes: bring(step.wave.foes) } : null;
  if (!foes.length) return;

  let sheet = hero.sync();
  let conc = null;            // what the hero concentrates on: { key, held: [foes], mark }
  let round = 0;
  let saves = { won: 0, lost: 0 };
  let did = [];               // what the hero did in this turn, for whoever asked for a log
  pc.bad = null;
  for (const a of allies) a.bad = null;
  const danger = () => alive(foes).reduce((n, f) => n + f.xp, 0) / budget;
  /** Dice again after some of the foes are gone would let a hero's kill change them: each has a place of its own. */
  const first = stream('first');
  const begins = (mod, up) => d20({ mod, advantage: up, rng: first }).total;
  const order = [[pc, begins(sheet.initiative, sheet.initiativeAdvantage)],
    ...allies.map((a) => [a, begins(2 + Math.floor(level / 6))]), ...[...foes, ...(wave?.foes || [])].map((f) => [f, begins(f.kit.first)])]
    .sort((a, b) => b[1] - a[1]).map(([x]) => x);

  /* ---- what is laid on somebody ---- */
  const lit = new Set();      // cantrips conjured in this fight: they last longer than it does
  let slotSpent = false;      // one spell slot a turn, and this is whether it is gone
  let bonusLeft = true;
  const drop = () => { if (conc) for (const f of conc.held) if (f.bad?.held) f.bad = null; conc = null; };
  const lay = (on, state, more) => { if (state && !(on.bad?.lost && !state.lost)) on.bad = { ...state, turns: 1, ...more }; };
  /** `made(b)`: does this save, against what is laid on them, come out? */
  const endTurn = (who, made) => {
    const b = who.bad;
    if (!b) return;
    if (b.dc && b.turns > 1 && made(b)) { who.bad = null; return; }
    b.turns -= 1;
    if (b.turns <= 0) who.bad = null;
  };

  /* ---- hurting a foe ---- */
  const hurt = (foe, amount, type, mine) => {
    const real = Math.min(foe.hp, Math.floor(amount * through(foe.kit, type)));
    foe.hp -= real;
    if (real && foe.bad?.frail) foe.bad = null;
    if (mine) tally.dealt += real;
    return real;
  };
  /** Does this foe make its save? `magic`: against a spell or a Magic action. `leaves`: a failure would leave a condition on it. */
  const foeSaves = (foe, ab, dc, rng, magic = false, leaves = false) => {
    if (magic && foe.kit.wards === 'all') return true;
    const rolled = d20({ mod: foe.kit.saves[ab] || 0, advantage: magic && Boolean(foe.kit.wards), rng }).total;
    if (rolled >= dc && !(helpless(foe) && /str|dex/.test(ab))) return true;
    if (!leaves || foe.will <= 0) return false;
    foe.will -= 1;
    foe.shown = true;
    return true;
  };
  /** How likely it is to fail, as the hero reckons. That it may choose to succeed instead nobody knows before it has. */
  const fails = (foe, ab, dc, magic = false) => {
    if (magic && foe.kit.wards === 'all') return 0;
    if (helpless(foe) && /str|dex/.test(ab)) return 1;
    const p = chance((foe.kit.saves[ab] || 0) + 22 - dc);
    return magic && foe.kit.wards ? p * p : p;
  };
  /** Seen to choose so, it will again: a condition would be lost on it. */
  const shrugs = (foe) => foe.shown && foe.will > 0;
  /** Who sleeps wakes when hurt, so they are left alone while another stands. */
  const awake = () => { const all = alive(foes); const up = all.filter((f) => !(f.bad?.lost && f.bad.frail)); return up.length ? up : all; };
  const weakest = () => awake().reduce((a, b) => (b.hp < a.hp ? b : a));
  /** The one worth holding: the hardest hitter of those a condition can be laid on. */
  const worst = () => { const all = awake(); const open = all.filter((f) => !shrugs(f)); return (open.length ? open : all).reduce((a, b) => (b.kit.blow > a.kit.blow ? b : a)); };

  /* ---- paying ---- */
  const points = hero.own?.points || null;      // a class of your own may pay for its magic from a pool
  const spend = (name, n) => {
    const r = sheet.resources.find((x) => x.name === name);
    if (!r || r.current < n) return false;
    r.current -= n;
    character.resourceState = { ...character.resourceState, [name]: r.current };
    bump(cov.pools, name, n);
    return true;
  };
  /** The part of its slots, each counted by its level, that the hero still has today; or of the pool a class of your own pays from. */
  const unspent = () => {
    if (points) { const r = sheet.resources.find((x) => x.name === points.pool); return r?.max ? r.current / r.max : 0; }
    const slots = sheet.spellcasting?.slots || [];
    const all = slots.reduce((n, x, i) => n + x * (i + 1), 0);
    return all ? 1 - Object.entries(character.slotState || {}).reduce((n, [l, used]) => n + l * used, 0) / all : 0;
  };
  const cap = () => {
    // Who has more left than the day still has fights is less careful.
    const d = danger() * (unspent() > F.togo ? 2 : 1);
    const top = Math.max(points ? [1, 2, 3, 4, 5, 6, 7, 8, 9].filter((l) => points.cost(l) <= points.most).length : (sheet.spellcasting?.slots || []).length, 1);
    return d < 0.25 ? 0 : d < 0.6 ? Math.ceil(top / 3) : d < 1.1 ? Math.ceil((top * 2) / 3) : top;
  };
  /** The slot this spell would be cast with now: { level, pay }, or null. The 2024 rule is one spell slot a turn. */
  const price = (s, most, over = 2) => { const p = priceNow(s, most, over); return slotSpent && slotted(p) ? null : p; };
  const priceNow = (s, most, over) => {
    if (s.spell.level === 0) return { level: 0, pay: { amount: 0 } };
    if (s.entry.atWill) return { level: s.spell.level, pay: { amount: 0 } };
    // What has a pool of its own is paid from that, and is as good as free.
    if (s.entry.pool && s.entry.pool !== points?.pool) return priceOf({ character, derived: sheet, own: {} }, s.entry, s.spell, over);
    // Points are saved for a hard fight as slots are. When they were not, the same magic came out 27 to 34 points stronger for being paid with points.
    if (points) {
      for (let l = Math.min(9, s.spell.level + over, most); l >= s.spell.level; l -= 1) {
        const pay = { resource: points.pool, amount: points.cost(l) };
        if (pay.amount <= points.most && canAfford(sheet, pay)) return { level: l, pay };
      }
      return null;
    }
    const slots = sheet.spellcasting.slots || [];
    for (let l = Math.min(slots.length, s.spell.level + over, most); l >= s.spell.level; l -= 1) {
      if ((character.slotState?.[l] || 0) < slots[l - 1]) return { level: l, pay: null };
    }
    const { pact } = sheet.spellcasting;
    return most > 0 && pactLeft(sheet.spellcasting) > 0 && pact.lvl >= s.spell.level ? { level: pact.lvl, pay: null } : null;
  };
  /** Is it paid with a spell slot? A cantrip, a pool and a free casting are not. */
  const slotted = (p) => Boolean(p?.level && !p.pay);
  const pay = ({ level: l, pay: p }) => {
    if (p?.resource) spend(p.resource, p.amount);
    else if (!p && l) {
      const { events, error, ...spent } = useSlot(character, sheet, l);
      if (!error) { Object.assign(character, spent); hero.sync(sheet); slotSpent = true; }
    }
  };

  /* ---- what an act is worth, in hit points of a foe ---- */
  const sway = (state, foe, turns) => (!state || foe.bad?.lost || shrugs(foe) ? 0 : (state.lost ? 1 : state.weak ? 0.4 : 0) * foe.kit.blow * turns);
  const bite = (s, foe, rolled) => {
    const { mech } = s;
    const get = Math.min(foe.hp, rolled.mean * through(foe.kit, s.type));
    if (mech.attackRoll) return foe.kit.wards === 'all' ? 0 : get * chance(foe.ac - sheet.spellcasting.attackBonus);
    if (!mech.save) return get;
    const p = fails(foe, mech.save.ability, sheet.spellcasting.saveDc, true);
    return get * (p + (mech.halfOnSave ? (1 - p) / 2 : 0));
  };
  const swayOf = (s, foe) => {
    const state = s.state && stateOf(s.mech.condition, foe.kit.immune);
    if (!state || (s.only && s.only !== foe.kit.type)) return 0;
    return sway(state, foe, s.mech.concentration ? 1.6 : 0.8) * fails(foe, s.mech.save?.ability, sheet.spellcasting.saveDc, true);
  };
  const riders = () => sheet.damageRiders || [];
  const worthOf = (atk, foe) => {
    const p = chance(foe.ac - atk.attackBonus);
    const type = atk.damageTypes?.[0] || 'bludgeoning';
    let each = (average(String(atk.damage)) + (atk.damageBonus || 0)) * through(foe.kit, type);
    let once = 0;
    for (const r of riders()) {
      if (r.trigger === 'unarmed_hit' ? atk.kind !== 'unarmed' : r.trigger !== 'on_hit') continue;
      const v = average(String(r.dice)) * through(foe.kit, String(r.damageType || type).toLowerCase());
      if (r.oncePerTurn) once += v; else each += v;
    }
    const n = atk.perAction || 1;
    return n * p * each + (1 - (1 - p) ** n) * once;
  };
  const bestAttack = (foe) => sheet.attacks.reduce((a, b) => { const w = worthOf(b, foe); return !a || w > a.worth ? { kind: 'attack', atk: b, worth: w } : a; }, null);
  const dcOf = (a) => (typeof a.save?.dc === 'number' ? a.save.dc : a.saveDc) || 8 + sheet.proficiencyBonus + Math.max(...Object.values(sheet.mods));
  const actWorth = (a, foe) => {
    const list = a.aoe ? awake().slice(0, 3) : [foe];
    return list.reduce((n, f) => {
      const p = a.save ? fails(f, a.save.ability, dcOf(a), a.magic) : 0.65;
      return n + p * (Math.min(f.hp, a.expectedDamage || 0) + sway(stateOf(a.conditions, f.kit.immune), f, 0.8));
    }, 0);
  };
  /** What a mark adds to the blows of the next three turns. */
  const markWorth = (mark) => average(mark.dice) * 0.65 * 3 * Math.max(...sheet.attacks.map((a) => a.perAction || 1));
  const better = (a, b) => (b && (!a || b.worth > a.worth) ? b : a);
  /**
   * The best spells of this economy, each less what its slot would be worth
   * later: `slot` the best that takes a slot, `free` the best that takes none,
   * `mark` one that adds to the blows of a weapon, and `both` the best that is
   * conjured first and so takes the bonus action too.
   */
  const bestSpells = (bonus, foe) => {
    const most = cap();
    const best = { slot: null, free: null, mark: null, both: null };
    if (!sheet.spellcasting) return best;
    for (const s of F.spells) {
      if (s.bonus !== bonus || s.smite || s.mech.healing) continue;
      if (s.mark && conc) continue;
      const both = s.conjured && !lit.has(s.spell.id);
      if (both && !bonusLeft) continue;
      const p = price(s, most);
      if (!p) continue;
      const rolled = castAt(s, p.level, level);
      let worth = 0;
      const on = [];
      if (s.mark) worth = markWorth(s.mark);
      else if (rolled.shots > 1 && rolled.harm) worth = rolled.shots * bite(s, foe, rolled.harm);
      else {
        const list = awake();
        const picks = s.reach > 1 ? list.slice(0, s.reach) : [s.state && !rolled.harm ? worst() : foe];
        for (const f of picks) { on.push(f); worth += (rolled.harm ? bite(s, f, rolled.harm) : 0) + swayOf(s, f); }
      }
      // Holding something already, a new thing to hold lets the old one go.
      if (s.mech.concentration && conc) worth -= (conc.mark ? markWorth(conc.mark) : 0) + conc.held.reduce((n, f) => n + (f.hp > 0 && f.bad ? f.kit.blow : 0), 0);
      if (!s.entry.atWill) worth -= p.level * 1.5;
      const kind = both ? 'both' : s.mark ? 'mark' : slotted(p) ? 'slot' : 'free';
      if (worth > 0 && (!best[kind] || worth > best[kind].worth)) best[kind] = { kind: 'spell', s, p, rolled, on, worth, both };
    }
    return best;
  };
  const bestAct = (economy, foe) => {
    let best = null;
    const hard = danger() >= 0.4;
    for (const a of sheet.actions || []) {
      if ((a.action || 'action') !== economy || (surge && a.magic) || (a.cost && !hard) || !canAfford(sheet, a.cost)) continue;
      const worth = actWorth(a, foe);
      if (worth > 0 && (!best || worth > best.worth)) best = { kind: 'act', act: a, worth };
    }
    return best;
  };

  /** More unarmed strikes with the bonus action, by the class. */
  const fists = (foe) => {
    const strikes = F.moves.filter((x) => x.strikes && level >= (x.from || 1) && (!x.cost || (danger() >= 0.4 && canAfford(sheet, { resource: x.cost[0], amount: x.cost[1] })))).at(-1);
    const fist = strikes && sheet.attacks.find((a) => a.kind === 'unarmed');
    return fist ? { kind: 'fists', fist, strikes, worth: strikes.strikes * worthOf({ ...fist, perAction: 1 }, foe) } : null;
  };
  /** The smite there is a slot for, and what comes of it when a blow has hit: { kind, s, p, worth }. */
  const smiteNow = (foe) => {
    const got = F.spells.filter((s) => s.smite && s.mech.damage).map((s) => ({ s, p: price(s, cap()) })).find((x) => x.p);
    return got ? { kind: 'smite', ...got, worth: castAt(got.s, got.p.level, level).harm.mean * through(foe.kit, got.s.type) - got.p.level * 1.5 } : null;
  };
  /** The same before the blows are struck: it needs one that hits. */
  const smiteAfter = (blows, foe) => {
    const got = blows && smiteNow(foe);
    return got ? { ...got, worth: got.worth * (1 - (1 - chance(foe.ac - blows.atk.attackBonus)) ** (blows.atk.perAction || 1)) } : null;
  };
  /**
   * What the action is to do, and with it the bonus action: `slot` when both
   * want the one spell slot is given to the one where it does more. Of Action
   * Surge no spell comes and no Magic action.
   */
  const plan = (foe) => {
    const blows = bestAttack(foe);
    const plain = better(blows, bestAct('action', foe));
    if (surge) return { pick: plain, side: null };
    const mine = bestSpells(false, foe);
    const free = better(plain, mine.free);
    if (!bonusLeft) return { pick: better(free, mine.slot), side: null };
    const by = bestSpells(true, foe);
    const quiet = better(better(bestAct('bonus', foe), fists(foe)), by.free);
    const any = better(quiet, by.slot);
    return [[free, any], [blows, better(better(any, by.mark), smiteAfter(blows, foe))], [mine.slot, quiet], [mine.both, null]].filter(([a]) => a)
      .map(([pick, side]) => ({ pick, side, worth: pick.worth + (side?.worth || 0) })).reduce(better, null) || { pick: null, side: any };
  };

  /* ---- doing it ---- */
  const swing = (atk, foe, turn, rng) => {
    const open = Boolean(foe.bad?.open);
    const r = d20({ mod: atk.attackBonus, advantage: open || atk.advantage, disadvantage: Boolean(pc.bad?.weak) || atk.disadvantage, critRange: sheet.critRange || 20, rng });
    if (r.isFumble || !(r.isCrit || r.total >= foe.ac)) return 0;
    const type = String(atk.damageTypes?.[0] || 'bludgeoning').toLowerCase();
    let got = hurt(foe, Math.max(0, throwDice(diceOf(String(atk.damage)), rng, r.isCrit) + (atk.damageBonus || 0)), type, true);
    for (const x of riders()) {
      if (x.trigger === 'unarmed_hit' ? atk.kind !== 'unarmed' : x.trigger !== 'on_hit') continue;
      if (x.oncePerTurn && turn.riders.has(x)) continue;
      turn.riders.add(x);
      got += hurt(foe, throwDice(diceOf(String(x.dice)), rng, r.isCrit), String(x.damageType || type).toLowerCase(), true);
      bump(cov.effectTypes, 'damage_rider');
      bump(cov.features, x.source);
    }
    if (conc?.mark) got += hurt(foe, throwDice(diceOf(conc.mark.dice), rng, r.isCrit), conc.mark.damageType || type, true);
    turn.hit = foe;
    bump(cov.features, atk.source);
    return got;
  };
  const strike = (atk, times, turn, rng) => { for (let i = 0; i < times && alive(foes).length; i += 1) swing(atk, weakest(), turn, rng); };
  const heal = (who, amount, mine = true) => {
    const real = Math.min(who.max - who.hp, Math.max(0, Math.round(amount)));
    who.hp += real;
    if (who === pc) saves = { won: 0, lost: 0 };
    if (mine) tally[who === pc ? 'mended' : 'healed'] += real;
    return real;
  };
  const cast = ({ s, p, rolled, on }, foe, rng) => {
    pay(p);
    // Once a flame burns, only the action throws it.
    if (s.conjured && !lit.has(s.spell.id)) { bonusLeft = false; if (s.spell.level === 0) lit.add(s.spell.id); }
    did.push({ spell: s.spell.name, slot: slotted(p) });
    bump(cov.spells, s.spell.name);
    const sc = sheet.spellcasting;
    if (s.mech.concentration) { drop(); conc = { key: s.spell.id, held: [], mark: s.mark }; }
    if (s.mark) return;
    const each = rolled.shots > 1 && rolled.harm ? Array(rolled.shots).fill(foe) : on;
    const all = rolled.harm && !s.mech.attackRoll && rolled.shots <= 1 ? throwDice(rolled.harm, rng) : null;
    for (let f of each) {
      if (f.hp <= 0) { if (!alive(foes).length) return; f = weakest(); }
      let part = 1;
      let crit = false;
      if (s.mech.attackRoll) {
        const r = d20({ mod: sc.attackBonus, advantage: Boolean(f.bad?.open), disadvantage: Boolean(pc.bad?.weak), rng });
        crit = r.isCrit;
        part = f.kit.wards !== 'all' && (crit || (!r.isFumble && r.total >= f.ac)) ? 1 : 0;
      }
      // A spell that has to hit asks for no save against its damage.
      const leaves = s.mech.save && s.state && (!s.only || s.only === f.kit.type) && stateOf(s.mech.condition, f.kit.immune);
      if (!s.mech.attackRoll && s.mech.save) part = foeSaves(f, s.mech.save.ability, sc.saveDc, rng, true, Boolean(leaves)) ? (s.mech.halfOnSave ? 0.5 : 0) : 1;
      if (rolled.harm && part) hurt(f, Math.floor((all ?? throwDice(rolled.harm, rng, crit)) * part) + (s.mech.damageFlat || 0), s.type, true);
      const state = part === 1 && leaves;
      if (state && f.hp > 0) {
        lay(f, state, { mine: true, magic: true, frail: s.frail, ...(s.mech.concentration ? { turns: 10, held: true, dc: sc.saveDc, ability: s.mech.save.ability } : {}) });
        if (conc) conc.held.push(f);
        bump(cov.effectTypes, 'condition_applied');
      }
    }
  };
  let surge = false;
  const act = (a, foe, rng) => {
    if (a.cost && !spend(a.cost.resource, a.cost.amount || 0)) return;
    did.push({ act: a.name, surge });
    bump(cov.features, a.name);
    bump(cov.effectTypes, 'action_option');
    for (const f of a.aoe ? awake().slice(0, 3) : [foe]) {
      const lands = a.save ? !foeSaves(f, a.save.ability, dcOf(a), rng, a.magic, Boolean(stateOf(a.conditions, f.kit.immune))) : rng.float() < 0.65;
      if (!lands) continue;
      if (a.expectedDamage) hurt(f, a.expectedDamage, String(a.damageType || 'force').toLowerCase(), true);
      if (f.hp > 0) lay(f, stateOf(a.conditions, f.kit.immune), { mine: true });
    }
  };

  /** Somebody of the party is down, or nearly: is there a way to help them? True when it took that part of the turn, null when the slot is kept for something else. */
  const help = (bonus, rng) => {
    const down = allies.find((a) => a.hp <= 0) || null;
    const who = down || party.filter((x) => x.hp < x.max * 0.25).sort((a, b) => a.hp / a.max - b.hp / b.max)[0];
    if (!who || (!bonus && !down)) return false;
    let best = null;
    for (const s of F.spells) {
      if (!s.mech.healing || s.bonus !== bonus) continue;
      const p = price(s, Math.max(1, cap()), 1);
      const rolled = p && castAt(s, p.level, level);
      if (rolled?.heal && (!best || rolled.heal.mean > best.rolled.heal.mean)) best = { s, p, rolled };
    }
    if (!best) return false;
    // The one slot of the turn may do more in a spell of the action. Somebody back on their feet is worth their turn too.
    if (bonus && slotted(best.p) && alive(foes).length) {
      const foe = weakest();
      const mine = bestSpells(false, foe);
      const plain = better(better(bestAttack(foe), bestAct('action', foe)), mine.free)?.worth || 0;
      const back = Math.min(who.max - who.hp, best.rolled.heal.mean) + (down ? table.swings * table.damage * 0.65 : 0);
      if ((mine.slot?.worth || 0) - plain > back) return null;
    }
    pay(best.p);
    did.push({ spell: best.s.spell.name, slot: slotted(best.p) });
    bump(cov.spells, best.s.spell.name);
    heal(who, throwDice(best.rolled.heal, rng) + (best.s.mech.healingAddsMod ? sheet.spellcasting.mod : 0));
    return true;
  };

  let lostNow = false;
  function heroTurn() {
    lostNow = false;
    const rng = stream('hero', round);
    pc.reacted = false;
    slotSpent = false;
    bonusLeft = true;
    if (pc.hp <= 0) {
      // Three good ones, and they are stable: down, and in no danger.
      if (pc.dead || saves.won >= 3) return;
      const n = d20({ rng }).nat;
      if (n === 20) { pc.hp = 1; saves = { won: 0, lost: 0 }; } else if (n >= 10) saves.won += 1; else saves.lost += n === 1 ? 2 : 1;
      if (saves.lost >= 3) { pc.dead = true; tally.deaths += 1; }
      if (pc.hp <= 0) return;
    }
    lostNow = pc.bad?.lost;
    if (lostNow) { tally.lostTurns += 1; endTurn(pc, (b) => partySaves(pc, b.ability, b.dc, rng)); return; }
    tally.turns += 1;
    // Stances: on when the fight is worth it, and paid for.
    if (danger() >= 0.4) {
      for (const t of sheet.toggles) {
        const on = t.endsOnRest && !t.blocked && (t.options || []).find((o) => o.key !== t.default);
        if (!on || (character.toggles?.[t.key] ?? t.default) !== t.default) continue;
        const said = F.stances[t.key];
        if (said === null) continue;
        const cost = said || (sheet.resources.some((r) => r.name === t.name) ? [t.name, 1] : null);
        if (cost && !spend(cost[0], cost[1])) continue;
        character.toggles = { ...character.toggles, [t.key]: on.key };
        sheet = hero.sync();
        bonusLeft = false;
        bump(cov.features, t.name);
        break;
      }
    }
    const turn = { riders: new Set(), hit: null };
    const helped = bonusLeft ? help(true, rng) : false;
    if (helped) bonusLeft = false;
    const mainLeft = !(bonusLeft && helped !== null && help(false, rng));
    const main = () => {
      if (!alive(foes).length) return;
      const foe = weakest();
      const { pick, side } = plan(foe);
      // A mark goes on before the blows it adds to.
      if (side?.s?.mark) { cast(side, foe, rng); bonusLeft = false; }
      if (pick?.kind === 'attack') strike(pick.atk, pick.atk.perAction || 1, turn, rng);
      else if (pick?.kind === 'spell') cast(pick, foe, rng);
      else if (pick) act(pick.act, foe, rng);
    };
    if (mainLeft) main();
    const moves = F.moves;
    const again = moves.find((x) => x.again && level >= (x.from || 1));
    if (again && round <= 2 && danger() >= 0.8 && alive(foes).length && spend(...again.cost)) { surge = true; main(); surge = false; }
    if (bonusLeft) {
      const own = stream('bonus', round);
      const pool = moves.find((x) => x.pool);
      const second = moves.find((x) => x.heals);
      const down = party.find((x) => x.hp <= 0 && x !== pc) || (pc.hp < pc.max * 0.3 ? pc : null);
      const has = pool && sheet.resources.find((r) => r.name === pool.pool)?.current;
      if (down && has) {
        const n = heal(down, Math.min(has, down === pc ? Math.ceil(pc.max * 0.4) : level * 2));
        spend(pool.pool, n);
      } else if (second && pc.hp < pc.max * 0.5 && spend(...second.cost)) {
        heal(pc, throwDice(diceOf(second.heals), own) + level * second.perLevel);
      } else if (alive(foes).length) {
        const foe = weakest();
        const by = bestSpells(true, foe);
        // A mark comes before the blows, and not after them.
        const pick = [bestAct('bonus', foe), by.slot, by.free, fists(foe),
          turn.hit?.hp > 0 && smiteNow(turn.hit)].reduce(better, null);
        if (pick?.kind === 'spell') cast(pick, foe, own);
        else if (pick?.kind === 'act') act(pick.act, foe, own);
        else if (pick?.kind === 'fists') { const { fist, strikes } = pick; if (strikes.cost) spend(...strikes.cost); strike(fist, strikes.strikes, turn, own); }
        else if (pick) { const { s, p } = pick; pay(p); did.push({ spell: s.spell.name, slot: slotted(p) }); hurt(turn.hit, throwDice(castAt(s, p.level, level).harm, own), s.type, true); bump(cov.spells, s.spell.name); }
      }
    }
    const rolls = stream('end', round);
    endTurn(pc, (b) => partySaves(pc, b.ability, b.dc, rolls));
  }

  function allyTurn(a, i) {
    if (a.hp <= 0) return;
    const rng = stream('ally', i, round);
    const made = (b) => partySaves(a, b.ability, b.dc, rng);
    if (a.bad?.lost) { endTurn(a, made); return; }
    if (i === 0 && a.heals > 0) {
      const down = party.find((x) => x.hp <= 0 && !x.dead) || party.find((x) => x.hp < x.max * 0.2);
      if (down) { a.heals -= 1; heal(down, table.heal, false); }
    }
    if (i === 2 && a.bursts > 0 && alive(foes).length >= 3 && danger() >= 0.25) {
      a.bursts -= 1;
      for (const f of awake().slice(0, 4)) {
        const held = foeSaves(f, 'dex', table.dc, rng, true);
        tally.allied += hurt(f, table.burst * (held ? 0.5 : 1), 'force', false);
      }
    } else {
      for (let k = 0; k < table.swings && alive(foes).length; k += 1) {
        const f = weakest();
        const r = d20({ mod: table.hit, advantage: Boolean(f.bad?.open), disadvantage: Boolean(a.bad?.weak), rng });
        if (r.isCrit || (!r.isFumble && r.total >= f.ac)) tally.allied += hurt(f, table.damage * (r.isCrit ? 1.6 : 1), 'force', false);
      }
    }
    endTurn(a, made);
  }

  /* ---- being hurt ---- */
  const wound = (who, parts, kind, foe) => {
    if (who !== pc) {
      const n = parts.reduce((s, p) => s + p.amount, 0);
      tally.pain += Math.min(who.hp, n);
      who.hp = Math.max(0, who.hp - n);
      return;
    }
    let back = null;
    let list = parts;
    let half = false;
    let less = 0;
    let shrug = null;
    if (!pc.reacted && !pc.bad?.lost) {
      const hit = { type: parts[0].type, kind };
      const re = (kind === 'attack' && chooseReaction(sheet, { bucket: 'hit_by_attack', hit })) || chooseReaction(sheet, { bucket: 'takes_damage', hit });
      if (re && (!re.cost || spend(re.cost.resource, re.cost.amount || 0))) {
        pc.reacted = true;
        tally.reactions += 1;
        bump(cov.effectTypes, 'reaction_option');
        bump(cov.features, re.from || re.name);
        const does = re.response || {};
        const rng = stream('react', round);
        if (does.kind === 'counterattack') back = rng;
        else if (does.halve) half = true;
        else if (does.dice) less = throwDice(diceOf(does.dice), rng);
        else if (does.resist) shrug = hit.type;
      }
    }
    const guards = { resistances: shrug ? [...sheet.resistances, shrug] : sheet.resistances, immunities: sheet.immunities, vulnerabilities: sheet.vulnerabilities || [] };
    if (half || less) list = parts.map((p) => { const cut = Math.min(p.amount, less); less -= cut; const a = p.amount - cut; return { ...p, amount: half ? Math.floor(a / 2) : a }; });
    let landed = 0;
    for (const p of list) {
      const m = mitigate(p.amount, p.type, guards);
      landed += m.amount;
      if (m.applied) bump(cov.effectTypes, `mitigated:${m.applied}`);
    }
    tally.hurt += landed;
    tally.pain += Math.min(pc.hp, landed);
    const held = Math.min(pc.temp || 0, landed);
    pc.temp = (pc.temp || 0) - held;
    pc.hp = Math.max(0, pc.hp - landed + held);
    if (pc.hp <= 0) { tally.falls += 1; drop(); return; }
    if (conc && landed && d20({ mod: sheet.saves.con?.mod || 0, rng: stream('hold', round, foe.n) }).total < concentrationDc(landed)) drop();
    if (back && foe.hp > 0) {
      const best = bestAttack(foe);
      if (best) swing(best.atk, foe, { riders: new Set(), hit: null }, back);
    }
  };
  const victim = (rng) => {
    const list = alive(party);
    const r = rng.float();
    const s = rng.float();
    if (!list.length) return null;
    // Mostly anybody, now and then the one who is nearly down.
    return r < 0.35 ? list.reduce((a, b) => (b.hp / b.max < a.hp / a.max ? b : a)) : list[Math.floor(s * list.length)];
  };
  const saveOf = (who, ab, rng) => (who === pc
    ? d20({ mod: sheet.saves[ab]?.mod || 0, advantage: Boolean(sheet.saves[ab]?.advantage), disadvantage: Boolean(sheet.saves[ab]?.disadvantage), rng })
    : d20({ mod: table.save, rng })).total;
  /** Do they make it? Who is helpless fails with Strength and Dexterity, whatever the dice say. */
  const partySaves = (who, ab, dc, rng) => saveOf(who, ab, rng) >= dc && !(helpless(who) && /str|dex/.test(ab));
  const afflict = (who, states, more) => {
    lay(who, stateOf(states, who === pc ? F.immune : null), more);
    // Who is Incapacitated holds no spell.
    if (who === pc && pc.bad?.lost) drop();
  };
  const blowAt = (foe, a, rng) => {
    const reaches = rng.float() < F.reach;
    const who = victim(rng);
    if (!who || !reaches) return;
    const weak = Boolean(foe.bad?.weak);
    const r = d20({ mod: a.bonus, disadvantage: weak, advantage: Boolean(who.bad?.open), rng });
    if (r.isFumble || !(r.isCrit || r.total >= (who === pc ? sheet.ac : who.ac))) return;
    wound(who, a.parts.map((p) => ({ amount: throwDice(p.dice, rng, r.isCrit), type: p.type })), 'attack', foe);
    if (who.hp > 0) afflict(who, a.states);
    if (who.hp > 0 && a.then && !partySaves(who, a.then.save, a.then.dc, rng)) afflict(who, a.then.states);
  };

  function foeTurn(foe) {
    if (foe.hp <= 0) return;
    const rng = stream('foe', foe.n, round);
    tally.foeTurns += 1;
    if (foe.bad?.mine) tally.spared += F.reach * foe.kit.blow * (foe.bad.lost ? 1 : foe.bad.weak ? 0.4 : 0);
    const made = (b) => foeSaves(foe, b.ability, b.dc, rng, b.magic);
    // "Recharge 5-6": a die at the start of each of its turns, one for each thing that waits.
    for (const [name, back] of foe.waits) if (1 + Math.floor(rng.float() * 6) >= back) foe.waits.delete(name);
    if (foe.bad?.lost) { endTurn(foe, made); return; }
    const near = rng.float() < F.reach;
    const big = near && foe.kit.bigs.find((b) => b.worth > foe.kit.blow * 0.9 && !foe.waits.has(b.name) && (foe.used[b.name] || 0) < b.uses);
    if (big) {
      if (big.back) foe.waits.set(big.name, big.back);
      foe.used[big.name] = (foe.used[big.name] || 0) + 1;
      const amounts = big.parts.map((p) => ({ amount: throwDice(p.dice, rng), type: p.type }));
      const caught = new Set();
      for (let i = 0; i < Math.min(3, big.area); i += 1) { const who = victim(rng); if (who) caught.add(who); }
      for (const who of caught) {
        const held = partySaves(who, big.save, big.dc, rng);
        if (amounts.length && (!held || big.half)) wound(who, amounts.map((p) => ({ ...p, amount: held ? Math.floor(p.amount / 2) : p.amount })), 'save', foe);
        if (!held && who.hp > 0) afflict(who, big.states, big.again ? { turns: 4, dc: big.dc, ability: big.save } : {});
      }
    } else for (const a of foe.kit.swings) if (foe.hp > 0) blowAt(foe, a, rng);
    if (foe.kit.legend) for (let i = 0; i < 2; i += 1) if (foe.hp > 0) blowAt(foe, foe.kit.legend, rng);
    endTurn(foe, made);
  }

  /* ---- the rounds ---- */
  const before = tally.falls;
  while (round < MAX_ROUNDS) {
    round += 1;
    if (wave && (round >= wave.round || !alive(foes).length)) { foes.push(...wave.foes); wave = null; }
    for (const who of order) {
      if (!alive(foes).length || !alive(party).length) break;
      if (who === pc) {
        did = [];
        heroTurn();
        F.log?.({ where, turn: round, did, down: pc.hp <= 0, lost: Boolean(lostNow), saves: { ...saves }, holds: conc?.key || null });
      }
      else if (who.ally) allyTurn(who, who.i);
      else if (foes.includes(who)) foeTurn(who);
    }
    character.hp = { ...character.hp, current: pc.hp, temp: pc.temp || 0 };
    F.violations.push(...checkAll({ character, derived: hero.sync(sheet) }, { level, fight: where, round }));
    if (!alive(party).length || (!alive(foes).length && !wave)) break;
  }

  /* ---- after it ---- */
  tally.fights += 1;
  F.log?.({ where, step, round, fell: tally.falls > before, wiped: !alive(party).length, left: party.map((x) => x.hp / x.max) });
  tally.rounds += round;
  if (round >= MAX_ROUNDS) tally.roundCaps += 1;
  if (tally.falls > before) tally.fell += 1;
  if (!alive(party).length) {
    // The party is beaten. It is counted, and the campaign goes on: they come round, hurt.
    tally.wipes += 1;
    for (const x of party) x.hp = Math.max(1, Math.floor(x.max / 2));
  }
  for (const x of party) { if (x.hp <= 0) x.hp = 1; x.dead = false; x.bad = null; }
  character.hp = { ...character.hp, current: pc.hp, temp: 0 };
  pc.temp = 0;
  // A stance ends with the fight.
  character.toggles = {};
  hero.sync();
}

/* ------------------------------------------------------------------ */
/* the campaign                                                        */
/* ------------------------------------------------------------------ */

const NEW_TALLY = { fights: 0, rounds: 0, turns: 0, dealt: 0, allied: 0, hurt: 0, pain: 0, spared: 0, healed: 0, mended: 0, falls: 0, fell: 0, deaths: 0, wipes: 0,
  lostTurns: 0, foeTurns: 0, reactions: 0, roundCaps: 0 };

/** One hero through the whole of it, at one set of dice. The answer has the shape runCampaign() gives, and three measures more (summary). */
export function runWritten(cfg) {
  const { classId, subclassId, seed, monsters, spells, mechanics, campaign, ablate = null, maxLevel = 20, fit = undefined } = cfg;
  const sources = ablate ? { ...cfg.sources, homebrew: ablateEffect(cfg.sources.homebrew, ablate) } : cfg.sources;
  const book = { spells, mechanics };
  const hero = heroOf({ classId, subclassId, sources, campaign, spells, mechanics, fit });
  const { character } = hero;
  const byId = new Map([...monsters, ...(campaign.monsters || [])].map((m) => [m.id, m]));
  const cov = { effectTypes: {}, features: {}, spells: {}, eventTypes: {}, triggers: {}, rollTables: {}, pools: {} };
  const perLevel = [];
  const notes = [];
  const violations = [];

  for (const { level, days } of campaign.levels.filter((l) => l.level <= maxLevel)) {
    let sheet = hero.to(level);
    const row = allyRow(campaign, level);
    const tally = { ...NEW_TALLY };
    let [shorts, longs] = [0, 0];
    const F = { hero, level, monsters: byId, book, tally, cov, seed, table: row, stances: campaign.stances || {}, moves: campaign.moves?.[classId] || [],
      log: cfg.log, reach: campaign.foes?.reach ?? 1, violations, spells: spellsOf(sheet, hero, book, campaign.notCast?.spells), immune: new Set(sheet.conditionImmunities.map((c) => c.toLowerCase())) };
    days.forEach((day, d) => {
      if (hero.mageArmor) character.slotState = { 1: 1 };
      hero.sync();
      const pc = { hp: sheet.hp.current, max: sheet.hp.max, temp: 0, bad: null, dead: false, reacted: false };
      const allies = [0, 1, 2].map((i) => ({ ally: true, i, ac: row.ac, hp: row.hp, max: row.hp, bad: null, heals: i === 0 ? row.heals : 0, bursts: i === 2 ? row.bursts : 0 }));
      let mended = 0;
      const fights = day.steps.filter((s) => s.foes).length;
      let fought = 0;
      day.steps.forEach((step, n) => {
        if (step.foes) fight({ ...F, togo: 1 - fought++ / fights, party: [pc, ...allies], allies, step, where: `${level}.${d}.${n}` });
        else if (step.rest === 'short') {
          sheet = hero.sync();
          for (const r of sheet.resources) if (r.gives && r.current > 0) { const got = useRecovery(character, sheet, r.name); if (!got.error) { Object.assign(character, got.patch); hero.sync(sheet); } }
          const rest = shortRest(character, sheet, { dice: suggestHitDice(sheet), rng: seededRng(hashString(`${seed}:${level}.${d}.${n}:rest`)) });
          Object.assign(character, rest.patch, { toggles: {} });
          sheet = hero.sync();
          pc.hp = character.hp.current;
          // The allies have Hit Dice as well: about one whole set of hit points in a day.
          const share = Math.min(0.45, 0.9 - mended);
          mended += share;
          for (const a of allies) a.hp = Math.min(a.max, a.hp + Math.round(a.max * share));
          shorts += 1;
        }
      });
      sheet = hero.sync();
      Object.assign(character, longRest(character, sheet).patch, { toggles: {}, exhaustion: 0, conditions: [] });
      sheet = hero.sync();
      longs += 1;
    });
    if (tally.fights) perLevel.push({ level, ...tally, max: sheet.hp.max, worth: row.swings * row.damage * 0.65, shortRests: shorts, longRests: longs });
    else notes.push(`level ${level}: no fight could be played`);
  }
  return { classId, subclassId, seed, ablate, campaign: campaign.id, completed: true, reachedLevel: perLevel.at(-1)?.level || 0, perLevel, coverage: cov,
    violations, notes, wipes: perLevel.reduce((n, l) => n + l.wipes, 0), metrics: summary(perLevel) };
}

/**
 * Three measures, each of them kept level by level and then averaged, so that
 * level 3 counts as much as level 17:
 *
 *   hits   damage that really came off a foe, for each round of the fights, as
 *          a share of what one ally does. Rounds on the ground count: who falls
 *          does no damage.
 *   hurt   what landed on the hero in a fight, less what they healed on
 *          themselves, as a share of their hit points. Lower is better.
 *   helps  of all the harm the foes would have done to the party, the share
 *          that the hero kept off it, or healed on others.
 *
 * The rest is told and not scored. wipeRate, stDpr, dpr, cpa and downRate have
 * the names the first campaign gives them, for whoever reads both.
 */
function summary(levels) {
  const sum = (k) => levels.reduce((n, l) => n + l[k], 0);
  const mean = (f) => (levels.length ? levels.reduce((n, l) => n + f(l), 0) / levels.length : 0);
  const per = (a, b) => (b ? a / b : 0);
  return {
    hits: mean((l) => per(l.dealt / l.rounds, l.worth)),
    hurt: mean((l) => per(Math.max(l.hurt * 0.1, l.hurt - l.mended) / l.max, l.fights)),
    helps: mean((l) => per(l.spared + l.healed, l.pain + l.spared + l.healed)),
    encounters: sum('fights'), rounds: sum('rounds'), damageDealt: sum('dealt'), damageTaken: sum('hurt'), reactionsUsed: sum('reactions'),
    roundCaps: sum('roundCaps'), shortRests: sum('shortRests'), longRests: sum('longRests'), pcActions: sum('turns'),
    fallRate: per(sum('fell'), sum('fights')), deaths: sum('deaths'), wipes: sum('wipes'), wipeRate: per(sum('wipes'), sum('fights')), downRate: per(sum('wipes'), sum('fights')),
    stDpr: per(sum('dealt'), sum('turns')), dpr: per(sum('dealt'), sum('turns')), cpa: per(sum('spared'), sum('turns')),
  };
}

/**
 * How far one hero is from another by these measures. Above 0 is stronger on
 * every part. The two of them are compared as shares, so half the harm is +100%
 * as twice the damage is. What is kept off the party is four heroes' worth.
 */
export function scoreWritten(mine, sib) {
  const rel = (a, b) => (b > 0 && a > 0 ? a / b - 1 : 0);
  const axes = { dDmg: rel(mine.hits, sib.hits), dSurv: rel(sib.hurt, mine.hurt), dCtl: 4 * (mine.helps - sib.helps) };
  const parts = Object.values(axes);
  return { axes, rms: Math.sqrt(parts.reduce((n, x) => n + x * x, 0) / 3), composite: parts.reduce((n, x) => n + x, 0) / 3 };
}
