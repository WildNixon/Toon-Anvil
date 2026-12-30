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
 * One pool may pay for several things. A use of it waits when the same pool still has
 * something better for its price to pay for before it comes back (`wanted`), and of what
 * could follow one hit, or answer one blow, the best goes and not the first of the list.
 *
 * What the hero gives the allies is played (friends.js), and only what came of
 * it is counted. Three guesses are in that: the allies are three equal ones, the
 * Reaction one of them spends for it costs them nothing, and an area reaches as
 * many of them as the rule of thumb for spells says.
 *
 * Not in it: distance, sight, terrain, weapon masteries, feats, moving an ally
 * without a blow, a spell that strikes again on later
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
import { castable, economyOf, forFriend, lendsOfSpell, reactionVerdict, stateOf } from './executable.js';
import { checkAll } from './invariants.js';
import { priceOf } from './policy.js';
import { amountOf } from './friends.js';
import { ablateEffect } from './newhero.js';
import { dice, helpless, readFoe, reachOf, throwDice, through } from './foes.js';
import { heroOf } from './hero.js';

const MAX_ROUNDS = 20;
const bump = (o, k, n = 1) => { if (k) o[k] = (o[k] || 0) + n; };
const alive = (list) => list.filter((x) => x.hp > 0);
const chance = (need) => Math.min(0.95, Math.max(0.05, (21 - need) / 20));

/** What was read once is kept: stat blocks, and dice as they are written. */
const read = new WeakMap();
const readWhole = new WeakMap();
const foeOf = (m, book, whole) => { const kept = whole ? readWhole : read; if (!kept.has(m)) kept.set(m, readFoe(m, book, whole)); return kept.get(m); };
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
function spellsOf(sheet, hero, { spells, mechanics }, notCast = [], friends = false) {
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
    if (!castable(spell, mech, notCast, friends)) continue;
    const lend = friends ? lendsOfSpell(mech) : null;
    const mark = mech.rider && /Bonus/.test(when) ? mech.rider : null;
    const state = stateOf(mech.condition);
    // Some are only conjured with the Bonus Action, and a Magic action throws them: they take both.
    const conjured = !mark && /Bonus/.test(when) && /(?:can take|As) a Magic action/.test(spell.text || '');
    out.push({ entry, spell, mech, lend: lend && { ...lend, list: lend.list.map((h) => ({ ...h, name: spell.name, conc: true, amount: diceOf(String(h.amount === 'mod' ? sc.mod : h.amount)) })) }, mark, state, conjured, bonus: /Bonus/.test(when) && !conjured, smite: /immediately after hitting/.test(when),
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
    const kit = foeOf(block, book, F.whole);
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
  for (const a of allies) { a.bad = null; a.temp ||= 0; a.boons = (a.boons || []).filter((b) => b.gives === 'roll'); a.struck = -1; a.added = new Map(); a.ghost = false; }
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
  const drop = () => {
    if (conc) for (const f of conc.held) if (f.bad?.held) f.bad = null;
    if (conc?.lent) for (const a of allies) a.boons = a.boons.filter((b) => !b.conc);
    conc = null;
  };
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
    if (mine && real && foe.hp <= 0) mends('kill');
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
      if (!error) { Object.assign(character, spent); hero.sync(sheet); slotSpent = true; for (const h of rules) if (h.when === 'slot') given(h.slots ? { ...h, amount: h.slots[l - 1] } : h); }
    }
  };

  /* ---- help for friends ----
   * Only what came of it is counted. A roll is made as it would have been without the help, and then
   * with it: what is between the two is the hero's. The dice of the help are its own, so whoever gets
   * none meets the same dice as before. */
  const rules = sheet.friends || [];
  let lent = 0;
  const lendRng = () => stream('lend', round, lent += 1);
  const stands = () => pc.hp > 0 && !pc.bad?.lost;
  const boonsOf = (a, kind) => (a.boons || []).filter((b) => b.gives === kind && (!b.aura || stands()));
  const sumOf = (a, kind, rng) => boonsOf(a, kind).reduce((n, b) => n + throwDice(b.amount, rng), 0);
  const spendBoons = (a, lasts, kinds = null) => { a.boons = a.boons.filter((b) => b.lasts !== lasts || (kinds && !kinds.includes(b.gives))); };
  /** What the hero does when something befalls a friend: paid for, and the Reaction with it. */
  const answers = (when, gives, fits = () => true) => rules.find((h) => h.when === when && h.gives === gives && stands() && !(h.react && pc.reacted) && payable(h.cost) && fits(h) && !wanted(h.cost, () => answerWorth(h), h));
  const answer = (h) => {
    if (h.cost && !spend(h.cost.resource, h.cost.amount || 1)) return false;
    if (h.react) { pc.reacted = true; tally.reactions += 1; }
    bump(cov.effectTypes, `friend:${h.gives}`);
    bump(cov.features, h.name);
    return true;
  };
  /** The die for a roll that failed. By how much it failed nobody is told, so it is thrown at the first failure. */
  const turnsIt = (a, short, rng, when = null) => {
    const b = boonsOf(a, 'roll')[0];
    if (!b) { const h = when && answers(when, 'roll'); return h && answer(h) ? throwDice(h.amount, rng) >= short : false; }
    a.boons = a.boons.filter((x) => x !== b);
    return throwDice(b.amount, rng) >= short;
  };
  /** One swing of a friend. `granted`: it would not have been without the hero. */
  const allySwing = (a, rng, granted = false, more = 0) => {
    const f = weakest();
    const open = Boolean(f.bad?.open);
    const weak = Boolean(a.bad?.weak);
    const r = d20({ mod: table.hit, advantage: open, disadvantage: weak, rng });
    const plain = r.isCrit || (!r.isFumble && r.total >= f.ac) ? table.damage * (r.isCrit ? 1.6 : 1) : 0;
    let now = plain + (plain ? more : 0);
    if (a.boons.length || rules.some((h) => h.when === 'miss' || h.when === 'theirhit')) {
      const own = lendRng();
      let { nat, isCrit } = r;
      if (!open && boonsOf(a, 'edge').length) { nat = weak ? r.faces[0] : Math.max(nat, 1 + Math.floor(own.float() * 20)); isCrit = nat === 20; }
      const total = nat + table.hit + sumOf(a, 'hit', own);
      const lands = isCrit || (nat !== 1 && (total >= f.ac || turnsIt(a, f.ac - total, own, 'miss')));
      const adds = lands ? boonsOf(a, 'damage').filter((b) => !b.once || b.used !== round) : [];
      now = lands ? table.damage * (isCrit ? 1.6 : 1) + more + adds.reduce((n, b) => n + throwDice(b.amount, own), 0) : 0;
      for (const b of adds) if (b.once) b.used = round;
      // "Once per turn": once in a round for each of them, for each has a turn.
      const h = lands && answers('theirhit', 'damage', (x) => !x.once || a.added.get(x) !== round);
      if (h && answer(h)) { now += throwDice(h.amount, own); a.added.set(h, round); }
      spendBoons(a, 'next', ['hit', 'edge', 'damage']);
    }
    const real = now ? hurt(f, now, 'force', false) : 0;
    const without = granted ? 0 : Math.min(real, Math.floor(plain * through(f.kit, 'force')));
    tally.allied += without;
    tally.lent += real - without;
  };
  /** How much harm comes to one of them in a round, as the hero reckons. */
  const coming = () => (alive(foes).reduce((n, f) => n + f.kit.blow, 0) * F.reach) / Math.max(1, alive(party).length);
  /** How many blows come to each of them in a round. */
  const blows = () => (alive(foes).reduce((n, f) => n + Math.max(1, f.kit.swings.length), 0) * F.reach * 0.65) / Math.max(1, alive(party).length);
  /** How many turns the fight still has, as the hero reckons: what the foes have left by what the party does in a round. `mine` is the hero's part of it, where that is known. */
  const turnsLeft = (mine = null) => Math.max(1, (alive(foes).reduce((n, f) => n + f.hp, 0) + (wave ? wave.foes.reduce((n, f) => n + f.hp, 0) : 0))
    / ((mine === null ? alive(party).length * table.swings * table.damage * 0.65 : (alive(party).length - 1) * table.swings * table.damage * 0.65 + mine) || 1));
  /** Whom it is given: { a, worth } of each friend that has something of it, the best first. */
  const receivers = (h, foe, to = h.to) => {
    const m = h.amount?.mean || 0;
    // What is held by concentration is reckoned as a condition held so is: it is lost early as often as not.
    const LASTS = h.conc ? 1.6 : turnsLeft();
    const p = foe ? chance(foe.ac - table.hit) : 0.65;
    const swings = h.lasts === 'next' ? 1 : (h.once ? 1 : table.swings) * (h.lasts === 'fight' ? LASTS : 1);
    const rounds = h.lasts === 'fight' ? LASTS : 1;
    const worth = (a) => {
      if (h.gives === 'heal') return a.hp < a.max * 0.5 ? Math.min(a.max - a.hp, m) + (a.hp <= 0 ? table.swings * table.damage * 0.65 : 0) : 0;
      if (a.hp <= 0 || a.bad?.lost) return 0;
      if (h.gives === 'strike') return a.struck === round || !foe ? 0 : p * Math.min(foe.hp, table.damage + m);
      if (h.gives === 'temp') return h.each ? rounds * Math.min(m * Math.min(1, blows()), coming()) : Math.min(Math.max(0, m - a.temp), LASTS * coming());
      if (a.boons.some((b) => b.gives === h.gives && b.name === h.name)) return 0;
      if (h.gives === 'hit') return Math.min(m / 20, 1 - p) * table.damage * swings;
      if (h.gives === 'edge') return p * (1 - p) * table.damage * swings;
      if (h.gives === 'damage') return m * p * swings;
      if (h.gives === 'roll') return (1 - (1 - m / 20) ** table.swings) * table.damage;
      if (h.gives === 'ac') return (m / 20) * coming() * rounds;
      if (h.gives === 'save') return (m / 20) * coming() * 0.25 * rounds;
      if (h.gives === 'sure') return 0.2 * coming() * 0.25 * rounds * (h.abilities?.length ? h.abilities.length / 6 : 1);
      if (h.gives === 'half') return 0.5 * coming() * rounds;
      if (h.gives === 'ward') return 0.3 * coming() * rounds;
      return 0;
    };
    return allies.map((a) => ({ a, worth: worth(a) })).filter((x) => x.worth > 0).sort((x, y) => y.worth - x.worth || x.a.i - y.a.i).slice(0, to);
  };
  const lendWorth = (list, foe) => (list || []).reduce((n, h) => {
    const got = receivers(h, foe);
    const all = got.reduce((t, x) => t + x.worth, 0);
    // What is shared out is no more than there is, and who stands again has a turn.
    return n + (h.shared ? Math.min(all, h.amount.mean + got.filter((x) => x.a.hp <= 0).length * table.swings * table.damage * 0.65) : all);
  }, 0);
  const lend = (h, foe, to = h.to) => {
    let left = h.amount && h.shared ? throwDice(h.amount, lendRng()) : 0;
    for (const { a } of receivers(h, foe, to)) {
      bump(cov.effectTypes, `friend:${h.gives}`);
      bump(cov.features, h.name);
      if (h.gives === 'strike') { if (!alive(foes).length) return; if (!h.free) a.struck = round; allySwing(a, lendRng(), true, h.amount ? throwDice(h.amount, lendRng()) : 0); }
      else if (h.gives === 'heal') { const room = Math.floor(h.half ? a.max / 2 - a.hp : a.max - a.hp); const n = h.shared ? Math.min(left, room) : throwDice(h.amount, lendRng()); if (h.shared) left -= n; heal(a, Math.min(n, room)); }
      else if (h.gives === 'temp' && !h.each) a.temp = Math.max(a.temp, throwDice(h.amount, lendRng()));
      // "Once a turn" of what comes of the hero's blow is of the hero's turn, and no limit on the friend's hits.
      else a.boons.push({ ...h, once: h.when !== 'hit' && h.once });
    }
    if (h.self && h.gives === 'temp' && h.amount) pc.temp = Math.max(pc.temp || 0, throwDice(h.amount, lendRng()));
  };
  /** The slot a blow would be paid with: the lowest that will do and that this fight is worth, as for a spell. It is the one slot of the turn. */
  const slotFor = (least) => {
    if (slotSpent || points || !sheet.spellcasting) return null;
    const [most, slots, { pact }] = [cap(), sheet.spellcasting.slots || [], sheet.spellcasting];
    for (let l = least; l <= Math.min(slots.length, most); l += 1) if ((character.slotState?.[l] || 0) < slots[l - 1]) return l;
    return most > 0 && pactLeft(sheet.spellcasting) > 0 && pact.lvl >= least ? pact.lvl : null;
  };
  const payable = (cost) => !cost || (danger() >= 0.4 && (cost.slot ? slotFor(cost.slot) !== null : canAfford(sheet, cost)));
  /** Pay for a blow. No spell is cast with this slot, so nothing that waits for a spell happens. */
  const payFor = (cost) => {
    if (!cost.slot) return spend(cost.resource, cost.amount || 1);
    const { events, error, ...spent } = useSlot(character, sheet, slotFor(cost.slot));
    if (error) return false;
    Object.assign(character, spent);
    hero.sync(sheet);
    slotSpent = true;
    return true;
  };
  /** Given, and paid for, when there is somebody to have it and the price is there. */
  const given = (h) => {
    const foe = alive(foes).length ? weakest() : null;
    if (!payable(h.cost) || (!receivers(h, foe).length && !h.self) || wanted(h.cost, () => lentWorth(h, foe), h) || (h.cost && !spend(h.cost.resource, h.cost.amount || 1))) return false;
    lend(h, foe);
    return true;
  };
  /** What comes of itself: when a blow hits, when the fight begins, at the start of a turn. */
  const happens = (when, turn = null) => {
    for (const h of rules) {
      if (h.when !== when || (h.once && turn?.riders.has(h))) continue;
      if (given(h)) turn?.riders.add(h);
    }
  };

  /* ---- what the hero gets of their own ---- */
  const mendMean = (a) => Math.max(a.min || 0, diceOf(a.mends).mean);
  /** What it does for the hero now: what is missing, or temporary Hit Points that the rest of the fight would take. They do not add up. */
  const mendWorth = (a) => {
    const mean = mendMean(a);
    return pc.hp <= 0 ? 0 : a.gives === 'temp' ? Math.min(Math.max(0, mean - (pc.temp || 0)), turnsLeft() * coming()) : Math.min(mean, pc.max - pc.hp);
  };
  const mendNow = (a) => {
    if (a.cost && !spend(a.cost.resource, a.cost.amount || 1)) return;
    const n = Math.max(a.min || 0, throwDice(diceOf(a.mends), lendRng()));
    if (a.gives === 'temp') pc.temp = Math.max(pc.temp || 0, n); else heal(pc, n);
    bump(cov.effectTypes, 'self_help');
    bump(cov.features, a.name);
  };
  let mended = new Set();       // what may come once a turn, and came
  /** What comes of itself. What costs something waits until most of it is of use, and goes once a turn as every price does. */
  const mends = (when) => {
    const list = [...(sheet.actions || []).entries()].filter(([, a]) => a.mends && !a.action && a.when === when);
    // First what is free, then the best of what has a price: temporary Hit Points do not add up.
    if (list.some(([, a]) => a.cost)) list.sort(([, a], [, b]) => Number(Boolean(a.cost)) - Number(Boolean(b.cost)) || (a.cost ? mendMean(b) - mendMean(a) : 0));
    for (const [i, a] of list) {
      if (((a.once || a.cost) && mended.has(i)) || !payable(a.cost)) continue;
      const worth = mendWorth(a);
      if (worth <= 0 || (a.cost && worth < mendMean(a) / 2) || wanted(a.cost, () => CARE * worth, a)) continue;
      mended.add(i);
      mendNow(a);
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
  /**
   * What dice paid with a slot are worth above the slot, or 0 when a spell would do more with it: who has
   * few slots and big ones, as a Warlock, came out weaker for a power nobody has to use.
   */
  let weighing = false;
  const slotGives = (r, harm, foe) => {
    if (weighing) return 0;
    weighing = true;
    const mine = bestSpells(false, foe);
    const spell = (mine.slot?.worth || 0) - Math.max(bestAttack(foe)?.worth || 0, mine.free?.worth || 0);
    weighing = false;
    // A spell grows by a die for each level of the slot, and these dice do not.
    const slot = slotFor(r.cost.slot);
    const gives = Math.min(foe.hp, harm) - slot * 1.5 - (slot - r.cost.slot) * 4.5;
    return gives > Math.max(0, spell) ? gives : 0;
  };
  /** What dice are worth on this foe. */
  const diceWorth = (r, foe, type) => average(String(r.dice)) * through(foe.kit, String(r.damageType || type).toLowerCase());
  /** What a save asked for by a blow is worth. */
  const laidWorth = (a, foe) => fails(foe, a.save.ability, dcOf(a)) * sway(stateOf(a.conditions, foe.kit.immune), foe, 0.8);
  /** Is this condition worse for the foe than the one it has? What is held by concentration is left there. */
  const worse = (state, foe) => !foe.bad || (state.lost && !foe.bad.lost && !foe.bad.held);
  /** The saves a blow of the hero asks for, the best first: only for a condition that is worse than what is laid on the foe. */
  const onHit = (foe) => (foe.bad?.lost || shrugs(foe) ? [] : (sheet.actions || []).filter((a) => a.hits && payable(a.cost) && !(a.cost && a.cost.resource === reckoning)).map((a) => ({ a, state: stateOf(a.conditions, foe.kit.immune) }))
    .filter((x) => x.state && worse(x.state, foe)).map((x) => ({ ...x, worth: laidWorth(x.a, foe) })).filter((x) => !wanted(x.a.cost, () => CARE * x.worth, x.a))
    .sort((x, y) => y.worth - x.worth || Number(Boolean(x.a.cost)) - Number(Boolean(y.a.cost))));
  const worthOf = (atk, foe) => {
    const one = chance(foe.ac - atk.attackBonus);
    const p = Boolean(atk.advantage) === Boolean(atk.disadvantage) ? one : atk.advantage ? 1 - (1 - one) ** 2 : one * one;
    const type = atk.damageTypes?.[0] || 'bludgeoning';
    let each = (average(String(atk.damage)) + (atk.damageBonus || 0)) * through(foe.kit, type);
    let once = 0;
    for (const r of riders()) {
      if (r.trigger === 'unarmed_hit' ? atk.kind !== 'unarmed' : r.trigger !== 'on_hit') continue;
      if (r.cost && (!payable(r.cost) || r.cost.resource === reckoning)) continue;
      const v = diceWorth(r, foe, type);
      if (wanted(r.cost, () => Math.min(foe.hp, v), r)) continue;
      if (r.cost?.slot) once += slotGives(r, v, foe); else if (r.oncePerTurn || r.cost) once += v; else each += v;
    }
    // Two saves of one blow do not add up: the best of them counts.
    if (foe.hp > 0) once += onHit(foe)[0]?.worth || 0;
    const n = atk.perAction || 1;
    return n * p * each + (1 - (1 - p) ** n) * once;
  };
  const bestAttack = (foe) => sheet.attacks.reduce((a, b) => { const w = worthOf(b, foe); return !a || w > a.worth ? { kind: 'attack', atk: b, worth: w } : a; }, null);
  const dcOf = (a) => (typeof a.save?.dc === 'number' ? a.save.dc : a.saveDc) || 8 + sheet.proficiencyBonus + Math.max(...Object.values(sheet.mods));
  // What needs concentration is not begun while the hero holds something else.
  const actWorth = (a, foe) => (conc && a.lends?.some((h) => h.conc) ? 0 : harmWorth(a, foe) + lendWorth(a.lends, foe));
  const harmWorth = (a, foe) => {
    if (a.mends) return mendWorth(a);
    if (a.lends?.length && !a.expectedDamage && !a.conditions) return 0;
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
      // Three friends are all there are: a higher slot that reaches a fourth is lost.
      const p = price(s, most, s.lend ? Math.max(0, s.lend.more ? Math.ceil((3 - s.lend.to) / s.lend.more) : 0) : 2);
      if (!p) continue;
      const rolled = castAt(s, p.level, level);
      let worth = 0;
      const on = [];
      if (s.mark) worth = markWorth(s.mark);
      else if (s.lend) worth = s.lend.list.reduce((n, h) => n + receivers(h, foe, s.lend.to + s.lend.more * (p.level - s.spell.level)).reduce((t, x) => t + x.worth, 0), 0);
      else if (rolled.shots > 1 && rolled.harm) worth = rolled.shots * bite(s, foe, rolled.harm);
      else {
        const list = awake();
        const picks = s.reach > 1 ? list.slice(0, s.reach) : [s.state && !rolled.harm ? worst() : foe];
        for (const f of picks) { on.push(f); worth += (rolled.harm ? bite(s, f, rolled.harm) : 0) + swayOf(s, f); }
      }
      // Holding something already, a new thing to hold lets the old one go.
      if (s.mech.concentration && conc) worth -= (conc.mark ? markWorth(conc.mark) : 0) + (conc.lent || 0) + conc.held.reduce((n, f) => n + (f.hp > 0 && f.bad ? f.kit.blow : 0), 0);
      if (!s.entry.atWill) worth -= p.level * 1.5;
      const kind = both ? 'both' : s.mark ? 'mark' : slotted(p) ? 'slot' : 'free';
      if (worth > 0 && (!best[kind] || worth > best[kind].worth)) best[kind] = { kind: 'spell', s, p, rolled, on, worth, both, foe };
    }
    return best;
  };
  const bestAct = (economy, foe) => {
    let best = null;
    const hard = danger() >= 0.4;
    for (const a of sheet.actions || []) {
      if (a.lends?.some((h) => h.forgo)) continue;
      // One that comes of itself, after a hit or a kill, takes no part of the turn and is never pressed: its action is null.
      if ((a.action === undefined ? 'action' : a.action) !== economy || (surge && a.magic) || (a.cost && !hard) || !canAfford(sheet, a.cost)) continue;
      const worth = actWorth(a, foe);
      if (worth > 0 && wanted(a.cost, () => worth * (a.mends ? CARE : 1) - (economy === 'action' ? bestAttack(foe)?.worth || 0 : 0), a)) continue;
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
  /** One of the hero's own blows given up for something a friend does. */
  const instead = (blows, foe) => {
    const n = blows?.atk.perAction || 1;
    const got = (sheet.actions || []).filter((a) => a.lends?.some((h) => h.forgo) && payable(a.cost)).map((a) => ({ a, worth: lendWorth(a.lends, foe) })).reduce(better, null);
    return blows && got?.worth > 0 ? { kind: 'attack', atk: { ...blows.atk, perAction: n - 1 }, lends: got.a, worth: (blows.worth * (n - 1)) / n + got.worth } : null;
  };
  /**
   * What the action is to do, and with it the bonus action: `slot` when both
   * want the one spell slot is given to the one where it does more. Of Action
   * Surge no spell comes and no Magic action.
   */
  const plan = (foe) => {
    const blows = bestAttack(foe);
    const plain = better(better(blows, bestAct('action', foe)), instead(blows, foe));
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

  /** Of the Reactions that answer this harm the one that does most: { re, worth }, or null. Of two alike the first, and first those that answer a blow. */
  const answerTo = (type, kind, n, foe) => {
    const does = ({ response: r }) => (r.kind === 'counterattack' ? (bestAttack(foe) ? worthOf({ ...bestAttack(foe).atk, perAction: 1 }, foe) : 0) + (r.dice ? diceOf(r.dice).mean * 0.65 : 0)
      : r.halve || (r.resist && !sheet.resistances.includes(type)) ? n / 2 : r.dice ? Math.min(n, diceOf(r.dice).mean) : 0);
    const list = (sheet.reactions || []).filter((r) => (r.trigger === 'takes_damage' || (kind === 'attack' && r.trigger === 'hit_by_attack')) && reactionVerdict(r).executable
      && (!r.damageTypes?.length || r.damageTypes.includes(type)) && canAfford(sheet, r.cost));
    if (kind === 'attack') list.sort((a, b) => Number(a.trigger === 'takes_damage') - Number(b.trigger === 'takes_damage'));
    if (list.length === 1 && !list[0].cost) return { re: list[0], worth: does(list[0]) };
    return list.map((re) => ({ re, worth: does(re) })).filter(({ re, worth }) => !wanted(re.cost, () => worth * (re.response.kind === 'counterattack' ? 1 : CARE), re)).reduce(better, null);
  };
  /** What one round of the foes' blows and areas would take off the hero, as they stand on this sheet. */
  const harmTo = () => {
    const guards = { resistances: sheet.resistances, immunities: sheet.immunities, vulnerabilities: sheet.vulnerabilities || [] };
    const gets = (parts) => parts.reduce((n, p) => n + mitigate(p.dice.mean, p.type, guards).amount, 0);
    return (alive(foes).reduce((n, f) => {
      const big = f.kit.bigs.find((b) => b.parts.length && b.worth > f.kit.blow * 0.9);
      if (!big) return n + f.kit.swings.reduce((t, a) => t + chance(sheet.ac - a.bonus) * gets(a.parts), 0);
      const { mod = 0, advantage, disadvantage } = sheet.saves[big.save] || {};
      const one = chance(mod + 22 - big.dc);
      const p = Boolean(advantage) === Boolean(disadvantage) ? one : advantage ? one * one : 1 - (1 - one) ** 2;
      return n + gets(big.parts) * (p + (big.half ? (1 - p) / 2 : 0));
    }, 0) * F.reach) / Math.max(1, alive(party).length);
  };
  /** What comes of itself in a turn, and what a Reaction takes off or strikes back, for a hero who does `pick` and loses `harm` in a round. */
  const besides = (pick, harm, care) => {
    const foe = weakest();
    const n = pick?.kind === 'attack' ? pick.atk.perAction || 1 : 0;
    const hit = n ? 1 - (1 - chance(foe.ac - pick.atk.attackBonus)) ** n : 0;
    const often = { turn: 1, hit, kill: hit * Math.min(1, alive(foes).length / turnsLeft()) };
    let [temp, back] = [0, 0];
    for (const a of sheet.actions || []) {
      if (!a.mends || a.action || !often[a.when] || !payable(a.cost)) continue;
      if (a.gives === 'temp') temp = Math.max(temp, often[a.when] * mendMean(a)); else back += often[a.when] * mendMean(a);
    }
    const guard = Math.min(harm, temp) + Math.min(Math.max(0, harm - temp) + (pc.max - pc.hp) / turnsLeft(), back);
    const blow = coming() / Math.max(1, blows());
    const striker = alive(foes).find((f) => f.kit.swings.length);
    const answer = striker ? answerTo(striker.kit.swings[0].parts[0]?.type, 'attack', blow, foe) : null;
    return care * guard + (answer ? Math.min(1, blows()) * answer.worth * (answer.re.response.kind === 'counterattack' ? 1 : care) : 0);
  };
  /**
   * What a stance gives in the rest of this fight above what it takes: the turn, or the part of it, in
   * which it is entered. In hit points, those of a foe and those of the hero alike. One of which nothing
   * is weighed gives nothing, and is not entered.
   */
  const stanceGives = (key, on, takes, care = 1) => {
    const [before, was, bonus] = [character.toggles, sheet, bonusLeft];
    const worth = () => {
      const { pick, side } = plan(weakest());
      // Nobody reckons with a critical hit elsewhere. Here it may be all there is.
      const crits = pick?.kind === 'attack' ? ((21 - (sheet.critRange || 20)) / 20) * average(String(pick.atk.damage)) * (pick.atk.perAction || 1) : 0;
      return (pick?.worth || 0) + (side?.worth || 0) + crits + besides(pick, harmTo(), care);
    };
    const [does, harm] = [worth(), harmTo()];
    const stay = does - care * harm;
    // Who strikes hard ends the fight sooner, and who falls has no more turns. Reckoned as an ally, a hero with two stances saw 8 turns
    // where there were 5, and a third that nobody had to enter made them weaker (48 dice).
    const turns = Math.max(1, Math.min(10, turnsLeft(does), (pc.hp + (pc.temp || 0)) / (harm || 1)));
    character.toggles = { ...before, [key]: on };
    sheet = hero.sync();
    const then = worth() - care * harmTo();
    if (then === stay) { character.toggles = before; sheet = hero.sync(was); return 0; }
    if (takes === 'bonus') bonusLeft = false;
    const now = (takes === 'action' ? Math.max(0, bestAct('bonus', weakest())?.worth || 0) : worth()) - care * harmTo();
    bonusLeft = bonus;
    character.toggles = before;
    sheet = hero.sync(was);
    return now + then * (turns - 1) - stay * turns;
  };

  /* ---- what else the same pool pays for ---- */
  /**
   * A hit point of harm kept off or healed, in hit points of a foe, where a pool can pay for either. All of the foes together do
   * less harm to the party than one hero does to them: over the campaign one of the first counts 3 to 6 times as much
   * in the measure (12 standard heroes, 6 dice).
   */
  const CARE = 3;
  const GUARDS = new Set(['heal', 'temp', 'ac', 'save', 'sure', 'half', 'ward', 'foil', 'less', 'again']);
  const lentWorth = (h, foe) => lendWorth([h], foe) * (GUARDS.has(h.gives) ? CARE : 1);
  /** The stances that could be entered now: { t, on, takes, cost, weighed }. */
  const stances = () => sheet.toggles.map((t) => {
    const on = t.endsOnRest && !t.blocked && (t.options || []).find((o) => o.key !== t.default);
    const said = F.stances[t.key];
    if (!on || said === null || (character.toggles?.[t.key] ?? t.default) !== t.default) return null;
    const cost = said ? { resource: said[0], amount: said[1] } : t.cost ? { ...t.cost, amount: t.cost.amount || 1 } : sheet.resources.some((r) => r.name === t.name) ? { resource: t.name, amount: 1 } : null;
    return { t, on, takes: economyOf({ action: t.action || 'bonus' }), cost, weighed: Boolean(t.action || t.cost) };
  }).filter(Boolean);
  /** What a Reaction for a friend is worth, as the hero reckons. */
  const answerWorth = (h) => {
    const m = h.amount?.mean || 0;
    const blow = coming() / Math.max(1, blows());
    if (h.when === 'theirhit') return m;
    if (h.when === 'miss') return Math.min(1, m / 10) * table.damage;
    return CARE * (h.gives === 'roll' || h.gives === 'foil' ? Math.min(1, m / 10) * blow : h.gives === 'less' && m ? Math.min(m, blow) : blow / 2);
  };
  /**
   * All that a pool pays for: [{ of, inside, cost, worth, need }]. `worth` is what one use does, in hit points as an act is
   * weighed, and `need` how many of them there will be until the pool comes back. A later hard fight is taken for three turns.
   */
  const usesOf = (r) => {
    const out = [];
    const add = (of, cost, worth, need, inside = null) => { if (worth > 0 && need > 0) out.push({ of, inside, cost: cost.amount || 1, worth, need }); };
    const mine = (x) => x.cost?.resource === r.name;
    const foe = weakest();
    const rest = r.recharge === 'short' ? 'short' : 'long';
    const later = F.later[rest];
    const now = Math.min(10, turnsLeft());
    const turns = now + later * 3;
    // What the hero will do is reckoned with all they have, and what a use is worth beside it without the others of this pool.
    const { pick, side } = plan(foe);
    reckoning = r.name;
    const plain = bestAttack(foe);
    const strikes = [pick?.kind === 'attack' && pick.atk, side?.kind === 'fists' && { ...side.fist, perAction: side.strikes.strikes }].filter(Boolean);
    const hits = (list) => 1 - list.reduce((n, a) => n * (1 - chance(foe.ac - a.attackBonus)) ** (a.perAction || 1), 1);
    const hit = hits(strikes);
    const loss = pc.max - pc.hp + turns * coming();
    const of = (on, inside) => {
      const here = (x) => mine(x) && (!inside || String(x.requiresToggle || '').startsWith(`${inside}:`));
      for (const x of (on.damageRiders || []).filter(here)) add(x, x.cost, Math.min(foe.max, diceWorth(x, foe, 'force')), turns * (x.trigger === 'unarmed_hit' ? hits(strikes.filter((a) => a.kind === 'unarmed')) : hit), inside);
      for (const a of (on.actions || []).filter(here)) {
        if (a.hits) { const state = stateOf(a.conditions, foe.kit.immune); if (state) add(a, a.cost, CARE * fails(foe, a.save.ability, dcOf(a)) * (state.lost ? 1 : state.weak ? 0.4 : 0) * foe.kit.blow * 0.8, turns * hit, inside); continue; }
        const often = !a.mends || a.action ? turns : { turn: turns, hit: turns * hit, kill: Math.min(turns * hit, alive(foes).length + later * 2), initiative: later + (round ? 0 : 1) }[a.when] || 0;
        const takes = a.action === 'bonus' || (a.mends && !a.action) ? 0 : plain?.worth || 0;
        if (a.mends) add(a, a.cost, CARE * Math.min(mendMean(a), loss) - takes, Math.min(often, loss / (mendMean(a) || 1)), inside);
        else add(a, a.cost, actWorth(a, foe) - (a.lends?.some((h) => h.forgo) ? takes / (plain?.atk.perAction || 1) : takes), often, inside);
      }
      // A blow is answered in an easy fight as well.
      const blow = coming() / Math.max(1, blows());
      for (const x of (on.reactions || []).filter(here)) if (reactionVerdict(x).executable) add(x, x.cost, x.response.kind === 'counterattack' ? plain?.worth || 0 : CARE * (x.response.dice ? Math.min(blow, diceOf(x.response.dice).mean) : blow / 2), (now + F.later[`${rest}Any`] * 3) * Math.min(1, blows()), inside);
    };
    of(sheet, null);
    for (const h of rules.filter(mine)) add(h, h.cost, /^(?:miss|theirhit|failed|struck|hurt)$/.test(h.when) || h.gives === 'foil' ? answerWorth(h) : lentWorth(h.when === 'always' ? { ...h, lasts: 'fight' } : h, foe), /^(?:always|initiative|rest)$/.test(h.when) && h.gives !== 'foil' ? later + (round ? 0 : 1) : turns);
    // What waits in a stance is paid for as well.
    const [before, was] = [character.toggles, sheet];
    for (const x of stances()) {
      if (x.cost?.resource === r.name) add(x.t, x.cost, x.weighed ? stanceGives(x.t.key, x.on.key, x.takes, CARE) : Infinity, 1 + later);
      if (x.cost && !canAfford(sheet, x.cost)) continue;
      character.toggles = { ...before, [x.t.key]: x.on.key };
      sheet = hero.sync();
      of(sheet, x.t.key);
      character.toggles = before;
      sheet = hero.sync(was);
    }
    for (const x of F.moves) {
      if (x.pool === r.name) add(x, { amount: 1 }, CARE, level * 2);
      if (x.cost?.[0] !== r.name || level < (x.from || 1)) continue;
      const fist = x.strikes && sheet.attacks.find((a) => a.kind === 'unarmed');
      if (fist) add(x, { amount: x.cost[1] }, x.strikes * worthOf({ ...fist, perAction: 1 }, foe), turns);
      else if (x.again) add(x, { amount: x.cost[1] }, plain?.worth || 0, later + (round <= 2 ? 1 : 0));
      else if (x.heals) add(x, { amount: x.cost[1] }, CARE * (diceOf(x.heals).mean + level * x.perLevel), Math.min(1, loss / pc.max) * (1 + later));
    }
    const spell = [false, true].map((bonus) => bestSpells(bonus, foe).free).filter((x) => x?.p.pay?.resource === r.name && x.p.pay.amount > 0);
    for (const x of spell) add(x.s, x.p.pay, x.worth - (x.s.bonus ? 0 : plain?.worth || 0), turns);
    return out;
  };
  /** The pools that pay for two things or more, one of them out of homebrew. Nothing is weighed for the others. */
  let several = null;
  const shared = () => {
    if (several) return several;
    const payers = {};
    const count = (name) => bump(payers, name);
    const [before, was] = [character.toggles, sheet];
    const all = new Set();
    for (const on of [{}, ...sheet.toggles.map((t) => (t.options || []).find((o) => o.key !== t.default) && { [t.key]: t.options.find((o) => o.key !== t.default).key }).filter(Boolean)]) {
      character.toggles = on;
      sheet = hero.sync();
      for (const x of [...(sheet.damageRiders || []), ...(sheet.actions || []), ...(sheet.reactions || [])]) if (x.cost?.resource) all.add(JSON.stringify(x));
    }
    character.toggles = before;
    sheet = hero.sync(was);
    for (const x of all) count(JSON.parse(x).cost.resource);
    for (const h of rules) count(h.cost?.resource);
    for (const t of sheet.toggles) count(F.stances[t.key]?.[0] || t.cost?.resource);
    for (const x of F.moves) count(x.pool || x.cost?.[0]);
    for (const x of F.spells) count(x.entry.pool);
    if (points) bump(payers, points.pool, 2);
    several = new Set(Object.keys(payers).filter((k) => payers[k] > 1 && hero.brewed(k)));
    return several;
  };
  let reckoning = null;         // the pool whose uses are being weighed: what a blow gets from it is one of them, and no part of the blow
  let known = { at: null, uses: [] };
  /** How much better the other has to be. Both are reckoned and not known, and who waits for what is no better goes home with a full pool. */
  const CLEARLY = 1.5;
  /** Would the pool have something better to pay for than this, until it comes back? `worth()`: what this use does, `me`: the rule itself. Of what the pool holds beyond that anything may be paid. */
  const wanted = (cost, worth, me) => {
    const r = cost?.resource && reckoning === null && alive(foes).length ? sheet.resources.find((x) => x.name === cost.resource) : null;
    if (!r || !shared().has(r.name)) return false;
    const foe = weakest();
    const at = [r.name, round, r.current, foe.n, foe.hp, pc.hp, JSON.stringify(character.toggles)].join('|');
    if (known.at !== at) { reckoning = ''; known = { at, uses: usesOf(r) }; reckoning = null; }
    const amount = cost.amount || 1;
    const each = worth() / amount;
    // What asks for more than is left is not to be had now, whatever becomes of this.
    const better = known.uses.filter((u) => u.of !== me && (!u.inside || u.inside !== me?.key) && u.cost <= r.current && u.worth / u.cost > each * CLEARLY);
    return r.current - better.reduce((n, u) => n + Math.min(Math.ceil(u.need), Math.floor(r.current / u.cost)) * u.cost, 0) < amount;
  };

  /* ---- doing it ---- */
  const swing = (atk, foe, turn, rng) => {
    const open = Boolean(foe.bad?.open);
    const r = d20({ mod: atk.attackBonus, advantage: open || atk.advantage, disadvantage: Boolean(pc.bad?.weak) || atk.disadvantage, critRange: sheet.critRange || 20, rng });
    if (r.isFumble || !(r.isCrit || r.total >= foe.ac)) return 0;
    const type = String(atk.damageTypes?.[0] || 'bludgeoning').toLowerCase();
    let got = hurt(foe, Math.max(0, throwDice(diceOf(String(atk.damage)), rng, r.isCrit) + (atk.damageBonus || 0)), type, true);
    // First what is free, then the strongest of what has a price: a turn has one spell slot, and a foe that is down asks for no more.
    const list = riders().some((x) => x.cost) ? [...riders()].sort((a, b) => Number(Boolean(a.cost)) - Number(Boolean(b.cost)) || (a.cost ? diceWorth(b, foe, type) - diceWorth(a, foe, type) : 0)) : riders();
    for (const x of list) {
      if (x.trigger === 'unarmed_hit' ? atk.kind !== 'unarmed' : x.trigger !== 'on_hit') continue;
      // What has a price goes with one hit of a turn, or one turn would drink the whole pool. Nothing is paid for who is down.
      if ((x.oncePerTurn || x.cost) && turn.riders.has(x)) continue;
      if (x.cost && !(foe.hp > 0 && payable(x.cost) && (x.cost.slot ? slotGives(x, diceWorth(x, foe, type), foe) > 0 : !wanted(x.cost, () => Math.min(foe.hp, diceWorth(x, foe, type)), x)) && payFor(x.cost))) continue;
      turn.riders.add(x);
      got += hurt(foe, throwDice(diceOf(String(x.dice)), rng, r.isCrit), String(x.damageType || type).toLowerCase(), true);
      bump(cov.effectTypes, 'damage_rider');
      bump(cov.features, x.source);
    }
    if (conc?.mark) got += hurt(foe, throwDice(diceOf(conc.mark.dice), rng, r.isCrit), conc.mark.damageType || type, true);
    for (const { a, state } of foe.hp > 0 ? onHit(foe) : []) {
      if (!worse(state, foe) || ((a.once !== false || a.cost) && turn.riders.has(a)) || (a.cost && !spend(a.cost.resource, a.cost.amount || 1))) continue;
      turn.riders.add(a);
      bump(cov.effectTypes, 'hit_effect');
      bump(cov.features, a.name);
      if (!foeSaves(foe, a.save.ability, dcOf(a), lendRng(), false, true)) lay(foe, state, { mine: true });
    }
    turn.hit = foe;
    mends('hit');
    happens('hit', turn);
    bump(cov.features, atk.source);
    return got;
  };
  const strike = (atk, times, turn, rng) => { for (let i = 0; i < times && alive(foes).length; i += 1) swing(atk, weakest(), turn, rng); };
  const heal = (who, amount, mine = true) => {
    const real = Math.min(who.max - who.hp, Math.max(0, Math.round(amount)));
    who.hp += real;
    if (!mine && who !== pc) who.plain = Math.min(who.max, who.plain + Math.max(0, Math.round(amount)));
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
    const before = tally.dealt;
    if (s.mark) return;
    if (s.lend) {
      const to = s.lend.to + s.lend.more * (p.level - s.spell.level);
      if (conc) conc.lent = s.lend.list.reduce((n, h) => n + receivers(h, foe, to).reduce((t, x) => t + x.worth, 0), 0);
      for (const h of s.lend.list) lend(h, foe, to);
      return;
    }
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
    if (s.spell.level === 0 && tally.dealt > before) happens('cantrip');
  };
  let surge = false;
  const act = (a, foe, rng) => {
    if (a.mends) { did.push({ act: a.name, surge }); mendNow(a); for (const h of a.lends || []) lend(h, foe); return; }
    if (a.cost && !spend(a.cost.resource, a.cost.amount || 0)) return;
    did.push({ act: a.name, surge });
    bump(cov.features, a.name);
    bump(cov.effectTypes, 'action_option');
    if (a.lends?.some((h) => h.conc)) { drop(); conc = { key: a.name, held: [], lent: Math.max(0.1, lendWorth(a.lends, foe)) }; }
    for (const h of a.lends || []) lend(h, foe);
    if (a.lends?.length && !a.expectedDamage && !a.conditions) return;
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
    // What a class adds to its healing with a slot, on whom it is cast or on the hero.
    const more = !best.p.level || best.p.pay ? [] : rules.filter((h) => h.when === 'healing' && !(h.self && who === pc) && payable(h.cost) && (!h.cost || spend(h.cost.resource, h.cost.amount || 1)));
    const add = (h) => throwDice(h.amount, lendRng()) + (h.perSlot ? best.p.level : 0);
    heal(who, throwDice(best.rolled.heal, rng) + (best.s.mech.healingAddsMod ? sheet.spellcasting.mod : 0) + more.filter((h) => !h.self).reduce((n, h) => n + add(h), 0));
    for (const h of more.filter((x) => x.self)) heal(pc, add(h));
    return true;
  };

  let lostNow = false;
  function heroTurn() {
    lostNow = false;
    for (const a of allies) spendBoons(a, 'round');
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
    let stood = false;          // one took the action of this turn
    if (danger() >= 0.4) {
      // One that says what it takes or costs is weighed first, and the best of those is entered: the standard ones always are worth it.
      const could = stances();
      const best = could.some((x) => x.weighed) ? could.filter((x) => x.weighed && (!x.cost || canAfford(sheet, x.cost))).map((x) => ({ ...x, worth: stanceGives(x.t.key, x.on.key, x.takes) }))
        .filter((x) => x.worth > 0 && !wanted(x.cost, () => stanceGives(x.t.key, x.on.key, x.takes, CARE), x.t)).reduce(better, null) : null;
      for (const { t, on, takes, cost } of [...could.filter((x) => !x.weighed), best].filter(Boolean)) {
        if (cost && !spend(cost.resource, cost.amount)) continue;
        character.toggles = { ...character.toggles, [t.key]: on.key };
        sheet = hero.sync();
        if (takes === 'bonus') bonusLeft = false;
        stood = takes === 'action';
        bump(cov.features, t.name);
        break;
      }
    }
    const turn = { riders: new Set(), hit: null };
    mended = new Set();
    mends('turn');
    happens('turn');
    const helped = bonusLeft ? help(true, rng) : false;
    if (helped) bonusLeft = false;
    const mainLeft = !stood && !(bonusLeft && helped !== null && help(false, rng));
    const main = () => {
      if (!alive(foes).length) return;
      const foe = weakest();
      const { pick, side } = plan(foe);
      // A mark goes on before the blows it adds to.
      if (side?.s?.mark) { cast(side, foe, rng); bonusLeft = false; }
      if (pick?.kind === 'attack') { strike(pick.atk, pick.atk.perAction ?? 1, turn, rng); if (pick.lends && alive(foes).length) act(pick.lends, weakest(), rng); }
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
    const made = (b) => { const ok = partySaves(a, b.ability, b.dc, rng); if (a.turned && b.lost) a.ghost = true; return ok; };
    const [had, free] = [tally.allied, a.ghost];
    a.ghost = false;
    for (const b of boonsOf(a, 'temp')) a.temp = Math.max(a.temp, throwDice(b.amount, lendRng()));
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
        allySwing(a, rng);
      }
    }
    // This turn would have been lost but for the hero.
    if (free) { tally.lent += tally.allied - had; tally.allied = had; }
    endTurn(a, made);
  }

  /** A Reaction of the hero for a friend who is hurt: how much is left of the harm. */
  const lessen = (who, n, part, foe) => {
    if (!sheet.friends || !stands() || n <= 0) return n;
    const fits = (h) => !h.types?.length || h.types.includes(part.type);
    const own = answers('hurt', 'less', fits);
    if (own && answer(own)) {
      const left = own.amount ? Math.max(0, n - throwDice(own.amount, lendRng())) : Math.floor(n / 2);
      if (own.mine && n > left) wound(pc, [{ amount: n - left, type: part.type }], 'shared', foe);
      return left;
    }
    // Resistance is there or it is not: who has it against this gets no more of it.
    const has = boonsOf(who, 'half').some(fits);
    const wards = !has && answers('hurt', 'half', fits);
    if (wards && answer(wards)) return Math.floor(n / 2);
    if (pc.reacted) return n;
    const re = (sheet.reactions || []).find((x) => forFriend(x) && !(x.response.resist && has) && !rules.some((h) => h.when === 'hurt' && h.name === x.from) && (!x.damageTypes?.length || x.damageTypes.includes(part.type)) && payable(x.cost));
    if (!re || (re.cost && !spend(re.cost.resource, re.cost.amount || 1))) return n;
    pc.reacted = true;
    tally.reactions += 1;
    bump(cov.effectTypes, 'friend:lessen');
    bump(cov.features, re.from || re.name);
    const does = re.response;
    if (does.halve || does.resist) return Math.floor(n / 2);
    const less = does.amount ?? does.dice;
    return Math.max(0, n - throwDice(amountOf(less, { level, sheet, columns: hero.own?.columns }), lendRng()));
  };

  /* ---- being hurt ---- */
  const wound = (who, parts, kind, foe) => {
    if (who !== pc) {
      const n = parts.reduce((s, p) => s + p.amount, 0);
      bare(who, n);
      let now = lessen(who, n, parts[0], foe);
      const halves = boonsOf(who, 'half');
      if (halves.length && now) now = Math.floor(now * (1 - parts.reduce((s, p) => s + (halves.some((b) => !b.types?.length || b.types.includes(p.type)) ? p.amount : 0), 0) / n / 2));
      const held = Math.min(who.temp, now);
      who.temp -= held;
      now -= held;
      tally.kept += Math.min(who.hp, n) - Math.min(who.hp, now);
      tally.pain += Math.min(who.hp, now);
      who.hp = Math.max(0, who.hp - now);
      return;
    }
    let back = null;
    let list = parts;
    let half = false;
    let less = 0;
    let shrug = null;
    if (!pc.reacted && !pc.bad?.lost) {
      const { type } = parts[0];
      const re = answerTo(type, kind, parts.reduce((n, p) => n + p.amount, 0), foe)?.re;
      if (re && (!re.cost || spend(re.cost.resource, re.cost.amount || 0))) {
        pc.reacted = true;
        tally.reactions += 1;
        bump(cov.effectTypes, 'reaction_option');
        bump(cov.features, re.from || re.name);
        const does = re.response || {};
        const rng = stream('react', round);
        if (does.kind === 'counterattack') back = { rng, dice: does.dice };
        else if (does.halve) half = true;
        else if (does.dice) less = throwDice(diceOf(does.dice), rng);
        else if (does.resist) shrug = type;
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
    tally.mended += held;
    pc.hp = Math.max(0, pc.hp - landed + held);
    if (pc.hp <= 0) { tally.falls += 1; drop(); return; }
    if (conc && landed && d20({ mod: sheet.saves.con?.mod || 0, rng: stream('hold', round, foe.n) }).total < concentrationDc(landed)) drop();
    if (back && foe.hp > 0) {
      const best = bestAttack(foe);
      if (best && swing(best.atk, foe, { riders: new Set(), hit: null }, back.rng) && back.dice) hurt(foe, throwDice(diceOf(back.dice), back.rng), String(best.atk.damageTypes?.[0] || 'bludgeoning').toLowerCase(), true);
    }
  };
  /** The harm a friend would have had but for the hero: see `plain` in runWritten(). */
  const bare = (who, n) => { who.plain = Math.max(0, who.plain - n); };
  /**
   * Whom a foe takes for nearly down: the one who would be, had the hero helped nobody. Going by the hit
   * points they have, whoever guards friends stood there as the weakest of the party and was struck
   * more for it: with armour class +4, saves +6 and temporary hit points for all three, a Fighter who
   * lost nothing came out 13 points less tough (24 dice). Who stands only by the hero's help
   * is no more aimed at than anybody: without it they were down. Letting them draw such blows as well
   * would give the hero the better of both, 2 to 5 points of toughness more, so it is not done.
   * It holds for every hero in a campaign where friends are helped, also one whose help is healing alone and
   * who has no rule in `sheet.friends`: healing is help. Were it asked of those with such a rule only, a gift
   * worth nothing would change whom the foes strike. By it the Druid stands 0.2 points lower and the Ranger 0.6.
   */
  const share = (x) => (x === pc || !sheet.friends ? x.hp : x.plain) / x.max;
  const victim = (rng) => {
    const list = alive(party);
    const r = rng.float();
    const s = rng.float();
    if (!list.length) return null;
    // Mostly anybody, now and then the one who is nearly down.
    if (r >= 0.35) return list[Math.floor(s * list.length)];
    const there = list.filter((x) => share(x) > 0);
    return (there.length ? there : list).reduce((a, b) => (share(b) < share(a) ? b : a));
  };
  const saveOf = (who, ab, rng) => { if (who === pc) tally.asked += 1; return rollSave(who, ab, rng); };
  const rollSave = (who, ab, rng) => (who === pc
    ? d20({ mod: sheet.saves[ab]?.mod || 0, advantage: Boolean(sheet.saves[ab]?.advantage), disadvantage: Boolean(sheet.saves[ab]?.disadvantage), rng })
    : d20({ mod: table.save, rng })).total;
  /** Do they make it? Who is helpless fails with Strength and Dexterity, whatever the dice say. */
  const partySaves = (who, ab, dc, rng) => {
    const total = saveOf(who, ab, rng);
    if (who !== pc) who.turned = false;
    if (helpless(who) && /str|dex/.test(ab)) return false;
    if (total >= dc) return true;
    if (who === pc || !(who.boons.length || rules.some((h) => h.when === 'failed'))) return false;
    const own = lendRng();
    const now = (boonsOf(who, 'sure').some((b) => !b.abilities?.length || b.abilities.includes(ab)) ? Math.max(total, rollSave(who, ab, own)) : total) + sumOf(who, 'save', own);
    spendBoons(who, 'next', ['save', 'sure']);
    who.turned = now >= dc || turnsIt(who, dc - now, own, 'failed');
    const h = !who.turned && answers('failed', 'again');
    if (h && answer(h)) who.turned = rollSave(who, ab, own) + (now - total) >= dc;
    return who.turned;
  };
  /** A friend whose save came out only through the hero: what the other half of the harm was is kept off. */
  const turnedBy = (who, amounts, half) => {
    if (who === pc || !who.turned) return;
    const all = amounts.reduce((n, p) => n + p.amount, 0);
    tally.kept += Math.min(who.hp, all) - (half ? Math.min(who.hp, Math.floor(all / 2)) : 0);
    // Half of it lands all the same, and wound() takes that off.
    bare(who, half ? all - Math.floor(all / 2) : all);
  };
  const afflict = (who, states, more) => {
    lay(who, stateOf(states, who === pc ? F.immune : null), more);
    // Who is Incapacitated holds no spell.
    if (who === pc && pc.bad?.lost) drop();
  };
  /** A blow that would have hit, and does not through what the hero gave or does now. `over`: by how much it hit. */
  const kept = (who, a, over, rng) => {
    if (!sheet.friends) return false;
    let off = who === pc ? 0 : sumOf(who, 'ac', lendRng());
    const foil = off <= over && !pc.reacted && stands() && rules.find((h) => h.gives === 'foil' && (who !== pc || h.when !== 'struck') && payable(h.cost) && !wanted(h.cost, () => answerWorth(h), h));
    if (foil && (!foil.cost || spend(foil.cost.resource, foil.cost.amount || 1))) {
      pc.reacted = true;
      tally.reactions += 1;
      bump(cov.effectTypes, 'friend:foil');
      bump(cov.features, foil.name);
      off += throwDice(foil.amount, lendRng());
    }
    if (off <= over) return false;
    const n = a.parts.reduce((t, p) => t + throwDice(p.dice, rng), 0);
    if (who !== pc) { tally.kept += Math.min(who.hp, n); bare(who, n); }
    return true;
  };
  const blowAt = (foe, a, rng) => {
    const reaches = rng.float() < F.reach;
    const who = victim(rng);
    if (!who || !reaches) return;
    const weak = Boolean(foe.bad?.weak);
    const r = d20({ mod: a.bonus, disadvantage: weak, advantage: Boolean(who.bad?.open), rng });
    if (r.isFumble || !(r.isCrit || r.total >= (who === pc ? sheet.ac : who.ac))) return;
    let { total } = r;
    if (who !== pc && !weak && boonsOf(who, 'ward').length) {
      // The same blow with Disadvantage. With Advantage too it is one die.
      const nat = r.advantage ? r.faces[0] : Math.min(r.nat, 1 + Math.floor(lendRng().float() * 20));
      spendBoons(who, 'next', ['ward']);
      if (nat === 1 || (nat !== 20 && nat + a.bonus < who.ac)) {
        const n = a.parts.reduce((t, p) => t + throwDice(p.dice, rng, r.isCrit), 0);
        tally.kept += Math.min(who.hp, n);
        bare(who, n);
        return;
      }
      total = nat + a.bonus;
    }
    if (!r.isCrit && kept(who, a, total - (who === pc ? sheet.ac : who.ac), rng)) return;
    wound(who, a.parts.map((p) => ({ amount: throwDice(p.dice, rng, r.isCrit), type: p.type })), 'attack', foe);
    if (who.hp > 0) afflict(who, a.states);
    if (who.hp > 0 && a.then) {
      if (!partySaves(who, a.then.save, a.then.dc, rng)) afflict(who, a.then.states);
      else if (who.turned && stateOf(a.then.states)?.lost) who.ghost = true;
    }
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
    const lash = (big) => {
      if (big.back) foe.waits.set(big.name, big.back);
      foe.used[big.name] = (foe.used[big.name] || 0) + 1;
      const amounts = big.parts.map((p) => ({ amount: throwDice(p.dice, rng), type: p.type }));
      const caught = new Set();
      for (let i = 0; i < Math.min(3, big.area); i += 1) { const who = victim(rng); if (who) caught.add(who); }
      for (const who of caught) {
        const held = partySaves(who, big.save, big.dc, rng);
        if (held) { turnedBy(who, amounts, big.half); if (who.turned && stateOf(big.states)?.lost) who.ghost = true; }
        if (amounts.length && (!held || big.half)) wound(who, amounts.map((p) => ({ ...p, amount: held ? Math.floor(p.amount / 2) : p.amount })), 'save', foe);
        if (!held && who.hp > 0) afflict(who, big.states, big.again ? { turns: 4, dc: big.dc, ability: big.save } : {});
      }
    };
    const near = rng.float() < F.reach;
    // What comes back or is there once a day is used when it is there, also when it does no harm.
    const ready = (b) => !foe.waits.has(b.name) && (foe.used[b.name] || 0) < b.uses;
    const big = near && foe.kit.bigs.find((b) => !b.quick && (b.worth > foe.kit.blow * 0.9 || (F.whole && !b.parts.length && (b.back || b.uses < Infinity))) && !foe.waits.has(b.name) && (foe.used[b.name] || 0) < b.uses);
    if (big) lash(big);
    else for (const a of foe.kit.swings) if (foe.hp > 0) blowAt(foe, a, rng);
    const quick = F.whole && foe.hp > 0 && foe.kit.bigs.find((b) => b.quick && ready(b));
    if (quick && rng.float() < F.reach) lash(quick);
    if (foe.kit.legend) for (let i = 0; i < 2; i += 1) if (foe.hp > 0) blowAt(foe, foe.kit.legend, rng);
    endTurn(foe, made);
  }

  /* ---- the rounds ---- */
  const before = tally.falls;
  // What is always there and has a price is paid for the whole fight. A foil is paid when it is used: kept().
  for (const h of rules) if (h.when === 'always' && h.gives !== 'foil' && payable(h.cost) && !wanted(h.cost, () => lentWorth({ ...h, lasts: 'fight' }, null), h) && (!h.cost || spend(h.cost.resource, h.cost.amount || 1))) for (const { a } of receivers({ ...h, lasts: 'fight' }, null)) a.boons.push({ ...h, lasts: 'fight', aura: true });
  if (F.rested) happens('rest');
  happens('initiative');
  mends('initiative');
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
    for (const x of party) x.hp = x.plain = Math.max(1, Math.floor(x.max / 2));
  }
  for (const x of party) { if (x.hp <= 0) x.hp = 1; if (x.plain <= 0) x.plain = 1; x.dead = false; x.bad = null; }
  character.hp = { ...character.hp, current: pc.hp, temp: 0 };
  pc.temp = 0;
  // A stance ends with the fight.
  character.toggles = {};
  hero.sync();
}

/* ------------------------------------------------------------------ */
/* the campaign                                                        */
/* ------------------------------------------------------------------ */

const NEW_TALLY = { fights: 0, rounds: 0, turns: 0, dealt: 0, allied: 0, hurt: 0, pain: 0, spared: 0, healed: 0, lent: 0, kept: 0, asked: 0, mended: 0, falls: 0, fell: 0, deaths: 0, wipes: 0,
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
      log: cfg.log, reach: campaign.foes?.reach ?? 1, whole: Boolean(campaign.foes?.whole), violations, spells: spellsOf(sheet, hero, book, campaign.notCast?.spells, Boolean(campaign.friends)), immune: new Set(sheet.conditionImmunities.map((c) => c.toLowerCase())) };
    days.forEach((day, d) => {
      if (hero.mageArmor) character.slotState = { 1: 1 };
      hero.sync();
      // `plain`: the hit points a friend would have without any help of the hero's. Only victim() asks for them.
      const pc = { hp: sheet.hp.current, max: sheet.hp.max, temp: 0, bad: null, dead: false, reacted: false };
      const allies = [0, 1, 2].map((i) => ({ ally: true, i, ac: row.ac, hp: row.hp, plain: row.hp, max: row.hp, bad: null, heals: i === 0 ? row.heals : 0, bursts: i === 2 ? row.bursts : 0 }));
      let mended = 0;
      const fights = day.steps.filter((s) => s.foes).length;
      // The hard fights still to come before a rest gives a pool back: what is spent on an easy one is little.
      const hard = (s) => s.foes && [...s.foes, ...(s.wave?.foes || [])].reduce((n, [id, count]) => { const m = byId.get(id); const kit = m && foeOf(m, book, F.whole); return n + (kit ? (kit.xp || CR_XP[kit.cr] || 0) * count : 0); }, 0) >= 0.4 * encounterBudget([level, level, level, level], 'moderate');
      const laterOf = (n) => { const left = day.steps.slice(n + 1); const rest = left.findIndex((s) => s.rest === 'short'); const near = left.slice(0, rest < 0 ? left.length : rest); const any = (s) => s.foes; return { short: near.filter(hard).length, long: left.filter(hard).length, shortAny: near.filter(any).length, longAny: left.filter(any).length }; };
      let fought = 0;
      let rested = true;
      day.steps.forEach((step, n) => {
        if (step.foes) { fight({ ...F, later: laterOf(n), rested, togo: 1 - fought++ / fights, party: [pc, ...allies], allies, step, where: `${level}.${d}.${n}` }); rested = false; }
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
          for (const a of allies) for (const k of ['hp', 'plain']) a[k] = Math.min(a.max, a[k] + Math.round(a.max * share));
          for (const a of allies) a.boons = [];
          rested = true;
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
    violations, notes, wipes: perLevel.reduce((n, l) => n + l.wipes, 0), metrics: summary(perLevel, Boolean(campaign.friends)) };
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
function summary(levels, friends = false) {
  const sum = (k) => levels.reduce((n, l) => n + l[k], 0);
  const mean = (f) => (levels.length ? levels.reduce((n, l) => n + f(l), 0) / levels.length : 0);
  const per = (a, b) => (b ? a / b : 0);
  return {
    hits: mean((l) => per((l.dealt + l.lent) / l.rounds, l.worth)),
    hurt: mean((l) => per(Math.max(l.hurt * 0.1, l.hurt - l.mended) / l.max, l.fights)),
    helps: mean((l) => per(l.spared + l.kept + l.healed, l.pain + l.spared + l.kept + l.healed)),
    encounters: sum('fights'), rounds: sum('rounds'), damageDealt: sum('dealt'), damageTaken: sum('hurt'), reactionsUsed: sum('reactions'),
    roundCaps: sum('roundCaps'), shortRests: sum('shortRests'), longRests: sum('longRests'), pcActions: sum('turns'),
    fallRate: per(sum('fell'), sum('fights')), deaths: sum('deaths'), wipes: sum('wipes'), wipeRate: per(sum('wipes'), sum('fights')), downRate: per(sum('wipes'), sum('fights')),
    stDpr: per(sum('dealt'), sum('turns')), dpr: per(sum('dealt'), sum('turns')), cpa: per(sum('spared'), sum('turns')),
    ...(friends ? Object.fromEntries(['asked', 'lostTurns', 'lent', 'kept', 'healed', 'mended', 'spared', 'pain', 'allied'].map((k) => [k, sum(k)])) : {}),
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
