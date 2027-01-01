/**
 * The chances the players are shown against each foe, worked out on the DM's page.
 *
 * A phone never has a foe's Armor Class or saves, so it cannot work a chance out,
 * and asking the DM's page for one would take a second. So that page answers ahead:
 * for every blow the heroes in this fight have, against everybody who is no hero.
 * What goes out with the fight is
 *
 *   odds = { rows: { [combatant id]: n }, sheets: [{ [key]: answer }] }
 *
 * where equal sheets are kept once: six goblins have one. A key is blowKey() or
 * saveKey() of forecast.js and an answer is what shown() there makes, { p, need } or
 * { word }. Of a save it is the chance that the foe FAILS, with no `need`.
 *
 * Two spells may ask the same save of the same foe and not have the same chance
 * (Shatter against a Construct). The plain key then has the usual one, and the one
 * that differs stands under the key with the spell's id behind it. It is null where
 * the spell leaves the save to the DM. answerTo() knows that; ask it.
 *
 * Words go by a foe's numbers in steps of five, not by the numbers. A player may put
 * any bonus on their own sheet, and words that went by the real Armor Class would tell
 * it to the point: it is where Even becomes Likely. Now every word there can be, of
 * every bonus, says one thing: which step the foe is on. So a word may be the
 * neighbour of the right one, by two points at most.
 *
 * Pure: no page and no server in here. The DM's fightdesk.js hands it the fight.
 */

import { askOf } from './casting.js';
import { derive } from './derive.js';
import { flankGives, foeEdge, tickedOn, ticksFor } from './fight.js';
import { attackToHit, behindCover, blowKey, checkChance, landsOn, needs, outOfCover, saveKey, shown, spellToHit } from './forecast.js';
import { planSpell } from './spellcast.js';
import { howItWorks } from './spellwork.js';

const LEANS = [{}, { advantage: true }, { disadvantage: true }];
const melee = (atk) => atk.melee || atk.kind === 'unarmed';
const ownKey = (key, spellId) => `${key} ${spellId}`;

/** The answer a phone looks for, or null. `key` is blowKey() or saveKey(), `spellId` the spell that asks a save. */
export function answerTo(odds, id, key, spellId = null) {
  const sheet = odds?.sheets?.[odds.rows?.[id]];
  if (!sheet) return null;
  const own = spellId && ownKey(key, spellId);
  return (own && Object.hasOwn(sheet, own) ? sheet[own] : sheet[key]) || null;
}

/** The spells this hero can cast, as their sheet finds them: by id in the book they keep, by name where a feature gives one. */
function spellsOf(d, spells) {
  const sc = d.spellcasting;
  const ids = new Set([...(sc?.known || []), ...(sc?.prepared || [])]);
  const names = new Set((d.grantedSpells || []).map((s) => s.name));
  return (spells || []).filter((s) => ids.has(s.id) || names.has(s.name));
}

/**
 * What one hero can ask of a foe: { hits: [toHit], saves: [{ save, dc, spell }] }.
 * `numbers` is spell-mechanics.json's part of that name. Without it there are no spells yet.
 * `cover`: on the stage, where what is shot or thrown may meet Half Cover.
 */
export function blowsOf(d, { spells = null, numbers = null, flank = null, tableRules = null, cover = false } = {}) {
  const hits = [];
  const far = (toHit) => (cover ? [toHit, behindCover(toHit)] : [toHit]);
  const saves = [];
  for (const atk of d.attacks || []) {
    for (const by of flank && melee(atk) ? [null, flank] : [null]) {
      for (const lean of LEANS) hits.push(...(by ? [attackToHit(atk, d, { ...lean, flank: by })] : far(attackToHit(atk, d, lean))));
    }
    // A tick that takes something off, by itself. Two at once are rare, and the phone then says the bonus and no odds.
    const swing = { ranged: Boolean(atk.ranged), weapon: atk.kind === 'weapon', types: atk.damageTypes || [], pb: d.proficiencyBonus || 0, swims: d.speeds?.swim > 0 };
    for (const t of ticksFor(tableRules, [swing])) {
      const ticks = tickedOn(tableRules, swing, new Set([t.id]));
      if (ticks.plus) for (const lean of LEANS) hits.push(...far(attackToHit(atk, d, { ...lean, ticks })));
    }
  }
  for (const spell of numbers ? spellsOf(d, spells) : []) {
    const mech = howItWorks(spell, numbers);
    const plan = planSpell(spell, mech, d);
    if (plan?.kind === 'attack') for (const lean of LEANS) hits.push(...far(spellToHit(plan, d, lean)));
    const ask = askOf(spell, mech, plan, null, { d });
    if (ask) saves.push({ save: ask.save, dc: ask.dc, spell: spell.id });
  }
  return { hits, saves };
}

/** Everybody's together, each once: { hits: [[key, toHit]], saves: [[key, save, dc, [spell]]] }, in an order that does not move. */
function together(all) {
  const [hits, saves] = [new Map(), new Map()];
  for (const { hits: h, saves: s } of all) {
    for (const toHit of h) hits.set(blowKey(toHit), toHit);
    for (const x of s) {
      const key = saveKey(x.save, x.dc);
      if (!saves.has(key)) saves.set(key, [x.save, x.dc, new Set()]);
      saves.get(key)[2].add(x.spell);
    }
  }
  const order = ([a], [b]) => (a < b ? -1 : 1);
  return { hits: [...hits].sort(order), saves: [...saves].sort(order).map(([key, [save, dc, by]]) => [key, save, dc, [...by].sort()]) };
}

// 10 to 14 is one step of Armor Class and 15 to 19 the next, 3 to 7 is one of a save's
// bonus. Each goes by its middle, so that no word is further off than two points.
const STEP = 5;
const acStep = (ac) => Math.floor(ac / STEP) * STEP + 2;
const saveStep = (mod) => Math.round(mod / STEP) * STEP;

/** The chance that this foe fails that save: a number, or null when nobody can say. `edge` is foeEdge()'s, `inSteps` for words. */
export function failChance(edge, mod, dc, naturals = false, inSteps = false) {
  if (edge.waits) return null;
  if (edge.fails || edge.passes) return edge.fails ? 1 : 0;
  if (!Number.isFinite(mod)) return null;
  const own = mod + (edge.plus || 0);
  const made = checkChance({ mod: inSteps ? saveStep(own) : own, advantage: edge.advantage, disadvantage: edge.disadvantage, dice: edge.dice, naturals }, dc);
  return Math.round((1 - made) * 1e9) / 1e9;         // 1 - 0.35 is not quite 0.65, and a word hangs on it
}

/** One foe: { [key]: answer }. `about` is what oddsFor() is given. */
function sheetFor(row, { hits, saves }, { show, statOf, modOf, acOf, hasCover = () => false, lain, rows, inAura, naturals }) {
  const out = {};
  const words = show === 'words';
  const real = acOf(row);
  const ac = words && Number.isFinite(real) ? acStep(real) : real;
  // Its Armor Class has the cover the DM said in it, and two covers never add up.
  const covered = hasCover(row);
  for (const [key, blow] of Number.isFinite(ac) ? hits : []) {
    const toHit = covered ? outOfCover(blow) : blow;
    const need = needs(toHit, ac);
    out[key] = shown(landsOn(toHit, ac), need === null ? null : Math.min(need, toHit.critFrom), show);
  }
  const stat = statOf(row);
  for (const [key, save, dc, spells] of stat ? saves : []) {
    const say = (spellId) => {
      const edge = foeEdge(row, { ability: save, from: { spellId }, inAura }, { rows, statOf, lain });
      return shown(failChance(edge, modOf(stat, save), dc, naturals, words), null, show);
    };
    const plain = say(null);
    const same = JSON.stringify(plain);
    const by = spells.map((id) => [id, say(id)]);
    const usual = plain && by.some(([, a]) => JSON.stringify(a) === same);
    if (usual) out[key] = plain;
    for (const [id, a] of by) if (usual ? JSON.stringify(a) !== same : a) out[ownKey(key, id)] = a;
  }
  return out;
}

/**
 * The field as it goes out, or null when there is nothing to say. `blows` is a list
 * of blowsOf(), `rows` the fight's own rows. `acOf(row)` is the Armor Class as it
 * is now, `hasCover(row)` whether cover the DM said is in it, `statOf(row)` a stat block or null, `modOf(stat, ability)` its bonus,
 * `lain(row)` what others laid on it, `inAura` who stands near one with an aura
 * and `naturals` whether the face of a 20 or a 1 decides a save here.
 */
export function oddsFor(blows, about) {
  if (about.show === 'hidden') return null;
  const all = together(blows);
  const [rows, sheets, at] = [{}, [], new Map()];
  for (const row of about.rows) {
    if (row.kind === 'pc') continue;
    const sheet = sheetFor(row, all, about);
    if (!Object.keys(sheet).length) continue;
    const text = JSON.stringify(sheet);
    if (!at.has(text)) { at.set(text, sheets.length); sheets.push(sheet); }
    rows[row.id] = at.get(text);
  }
  return sheets.length ? { rows, sheets } : null;
}

const isAs = (odds, show) => JSON.stringify(odds).includes('"word":') === (show === 'words');

/**
 * The same, for a page that asks after every redraw: { work(fight, about), forget() }.
 *
 * It works again only when something it is made of is not as it was. While nothing
 * is, the odds the fight has stand, whoever wrote them: two windows of one DM that
 * each put their own back would write to each other for ever. `about.ready` false:
 * the spells or the stat blocks are still on their way, and what a window that had
 * them wrote is better than half of it. forget() is for a fight whose write was lost.
 */
export function oddsDesk() {
  const heroes = new WeakMap();      // hero -> { of, blows }
  const says = new WeakMap();        // stat block -> what a save reads of it
  let last = null;
  let mine = null;

  const blowsNow = (hero, { sources: s, spells, numbers, cover }) => {
    const of = [s.srdEffects, s.equipment, s.homebrew, s.tableRules, spells, numbers, Boolean(cover)];
    const had = heroes.get(hero);
    if (had && had.of.every((x, i) => x === of[i])) return had.blows;
    const blows = blowsOf(derive(hero, s), { spells, numbers, flank: flankGives(s.tableRules), tableRules: s.tableRules, cover });
    heroes.set(hero, { of, blows });
    return blows;
  };
  const read = (stat) => {
    if (!stat) return null;
    if (!says.has(stat)) says.set(stat, JSON.stringify([stat.id, stat.type, stat.size, stat.immunities, stat.abilities, stat.traits]));
    return says.get(stat);
  };

  return {
    forget() { last = null; },
    work(fight, about) {
      const was = fight.odds || null;
      const inIt = new Set(fight.combatants.filter((c) => c.kind === 'pc').map((c) => c.characterId));
      const blows = about.heroes.filter((h) => inIt.has(h.id)).map((h) => blowsNow(h, about));
      const all = together(blows);
      const now = JSON.stringify([fight.fightId, about.show, about.naturals, about.inAura, all,
        fight.combatants.filter((c) => c.kind !== 'pc').map((c) => [c.id, c.side, about.acOf(c), c.hp, c.hpMax, c.conditions, about.lain(c), read(about.statOf(c))])]);
      if (now === last) return was || mine;
      if (!about.ready && was && JSON.stringify(was) !== JSON.stringify(mine) && isAs(was, about.show)) return was;
      last = now;
      mine = oddsFor(blows, { ...about, rows: fight.combatants });
      return mine;
    },
  };
}
