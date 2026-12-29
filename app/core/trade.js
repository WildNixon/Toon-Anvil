/**
 * Trades between heroes, and the party chest.
 *
 * The server decides (tools/trading.py, which says what is in a trade): it
 * changes both heroes in one act and writes the DM's log with it. A screen
 * only says what it wants, with an id, so a press whose answer was lost can be
 * said again and happens once.
 *
 * Without a server there is one person at one screen, who gives, takes back
 * and fills the chest. That is done here by the same rules, in one
 * transaction. tests/test_v37_trade.py gives both the same cases.
 */

import { authHeaders, CLIENT_ID, db, notSaved, serverBase } from './db.js';
import { describe } from './events.js';
import { COIN_CP } from './rules2024.js';
import { inWords } from './store.js';
import { isVeiled } from './veil.js';

// Sides that are no hero. No record can have such an id; tools/trading.py says the same.
export const CHEST = ':chest';
export const DM = ':dm';
export const COINS = ['pp', 'gp', 'ep', 'sp', 'cp'];
export const WAYS = [['approve', 'I approve each trade'], ['free', 'They trade freely, I am told'], ['off', 'No trading']];
export const running = (t) => t.state === 'open' || t.state === 'waiting';

/* ---- things and coins ---- */

const num = (n) => { const v = Number(n); return v >= 0 && v < 1e15 ? v : 0; };
export const countOf = (item) => Math.max(1, Math.floor(num(item.qty)));
export const worthOf = (item) => Math.round(num(item.valueGp) * 100 || num(item.costCp));
export const copperOf = (coins) => Math.round(COINS.reduce((n, c) => n + num(coins?.[c]) * COIN_CP[c], 0));
const thingsOf = (bag) => (Array.isArray(bag?.inventory) ? bag.inventory : []);
const chestName = 'Party chest';

/** What says how worn a thing is, for whoever is offered it, or {}. As worn() in tools/trading.py has it. */
export function wornIn(item) {
  const n = item.marks?.wear;
  if (isVeiled(item) || !Number.isInteger(n) || n < 1) return {};
  return { marks: { wear: n }, ...Object.fromEntries(['kind', 'base'].filter((k) => typeof item[k] === 'string').map((k) => [k, item[k]])) };
}

function wordsOf({ items = [], coins = {} }, more) {
  const cash = COINS.filter((c) => coins[c]).map((c) => `${coins[c]} ${c.toUpperCase()}`).join(', ');
  const said = (i) => { const also = more(i); return also ? ` (${also})` : ''; };
  return [...items.map((i) => (i.qty > 1 ? `${i.qty} x ${i.name}` : i.name) + said(i)), ...(cash ? [cash] : [])];
}
/** What is on one side, in words: ["2 x Rope", "5 GP"]. */
export const sideWords = (side) => wordsOf(side, () => '');
/** The same as one text. `more` says what else is to be read of a thing, or ''. */
export const sideSays = (side, more = () => '') => inWords(wordsOf(side, more)) || 'nothing';

const change = (cp) => {
  const out = { pp: 0, gp: 0, ep: 0, sp: 0, cp: 0 };
  let left = cp;
  for (const c of ['pp', 'gp', 'sp', 'cp']) { out[c] = Math.floor(left / COIN_CP[c]); left %= COIN_CP[c]; }
  return out;
};

/** The purse without these coins, changed as the Market does it, or null. */
export function pay(purse, coins) {
  if (COINS.every((c) => num(purse?.[c]) >= (coins[c] || 0))) {
    const out = { ...purse };
    for (const c of COINS) if (coins[c]) out[c] = num(out[c]) - coins[c];
    return out;
  }
  const left = copperOf(purse) - copperOf(coins);
  return left >= 0 ? change(left) : null;
}
const receive = (purse, coins) => {
  const out = { ...purse };
  for (const c of COINS) if (coins[c]) out[c] = num(out[c]) + coins[c];
  return out;
};

/* ---- asking the server ---- */

export const newAct = () => `tr${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
const asked = new Map();          // what was asked and never answered -> its id

/**
 * One step of a trade. Resolves what became of it; throws with words to show,
 * and with `moved` when the trade is another one by now.
 */
export async function trade(what, body = {}) {
  if (db.mode !== 'server') return hereDo(what, body);
  const said = JSON.stringify([what, body]);
  const act = asked.get(said) || newAct();
  asked.set(said, act);
  let res;
  for (let i = 0; ; i += 1) {
    try {
      // eslint-disable-next-line no-await-in-loop
      res = await fetch(`${serverBase()}/api/trade`, { method: 'POST', body: JSON.stringify({ ...body, act, do: what }),
        headers: { 'Content-Type': 'application/json', 'X-Toon-Client': CLIENT_ID, ...authHeaders() } });
      if (res.status < 500 || i > 1) break;
    } catch {
      if (i > 1) throw new Error('Not known if it was done: the server is not answering. Press again, it is done once.');
    }
    // eslint-disable-next-line no-await-in-loop
    await new Promise((r) => { setTimeout(r, 400 * (i + 1)); });
  }
  const out = await res.json().catch(() => ({}));
  if (res.status < 500) asked.delete(said);
  if (!res.ok) throw Object.assign(new Error(out.error || 'Nothing changed hands. Try again.'), out);
  return out;
}

/** The trades this reader may have, newest first. */
export async function readTrades() {
  const all = await db.list('trades');
  return all.filter((t) => Array.isArray(t.sides)).sort((a, b) => String(b.ended || b.startedAt).localeCompare(String(a.ended || a.startedAt)));
}

/** The chest of a campaign, empty when nobody put anything in yet. */
export async function readChest(campaignId = null) {
  const id = campaignId || 'party';
  return (await db.get('chests', id)) || { id, campaignId, inventory: [], currency: {} };
}

/* ---- without a server ---- */

/** Both sides out of their bags, and then in. Gives [bags, moved], or throws before anything is changed. */
export function swapHere(sides, bags, mark) {
  const out = sides.map((side, i) => {
    const inv = [...thingsOf(bags[i])];
    const went = side.items.map((want) => {
      const at = inv.findIndex((x) => x?.id === want.id);
      if (at < 0 || countOf(inv[at]) < want.qty) throw new Error(`Nothing changed hands. Not there any more: ${want.name}.`);
      const there = inv[at];
      const split = want.qty < countOf(there);
      if (split) inv[at] = { ...there, qty: countOf(there) - want.qty }; else inv.splice(at, 1);
      return { split, thing: { ...structuredClone(there), qty: want.qty, equipped: false, ...('attuned' in there ? { attuned: false } : {}) } };
    });
    const some = copperOf(side.coins) > 0;
    const purse = some ? pay(bags[i].currency, side.coins) : null;
    if (some && !purse) throw new Error('Nothing changed hands. There is not that much coin any more.');
    return { bag: { ...bags[i], inventory: inv, ...(some ? { currency: purse } : {}) }, went };
  });
  const put = (bag, went, coins, name) => {
    const inv = [...bag.inventory];
    const moved = went.map(({ thing, split }, i) => {
      const was = thing.id;
      if (split || inv.some((x) => x?.id === was)) thing.id = `it-${mark}-${name}-${i}`;
      inv.push(thing);
      return { id: thing.id, was, name: String(thing.name || 'Something').slice(0, 200), qty: thing.qty,
        ...(isVeiled(thing) ? { veil: true } : {}) };
    });
    return [{ ...bag, inventory: inv, ...(copperOf(coins) ? { currency: receive(bag.currency, coins) } : {}) }, moved];
  };
  const [b, toB] = put(out[1].bag, out[0].went, sides[0].coins, 'a');
  const [a, toA] = put(out[0].bag, out[1].went, sides[1].coins, 'b');
  return [[a, b], [toB, toA]];
}

/** As look() in tools/trading.py has it. */
export const sameThing = (a, b) => {
  const bare = ({ qty, equipped, attuned, note, ...rest }) => JSON.stringify(Object.keys(rest).sort().map((k) => [k, rest[k]]));
  return bare(a) === bare(b);
};

/** What is still there goes home: [bags, what went, what is missing]. A bag that is null takes no part. */
export function backHere(sides, moved, was) {
  const bags = [...was];
  const went = [[], []];
  const missing = [];
  [0, 1].forEach((home) => {
    const away = 1 - home;
    const { coins, name } = { coins: sides[home].coins, name: sides[away].name };
    if (!bags[away]) { missing.push(...sideWords(sides[home]).map((w) => `${w} (${name} is gone)`)); return; }
    const inv = [...thingsOf(bags[away])];
    for (const ref of moved[home]) {
      const at = inv.findIndex((x) => x?.id === ref.id
        // Told what it is since, it goes by its own name now.
        && (ref.veil || String(x.name || 'Something').slice(0, 200) === ref.name));
      const n = at < 0 ? 0 : Math.min(ref.qty, countOf(inv[at]));
      if (n < ref.qty) missing.push(ref.qty > 1 ? `${ref.qty - n} x ${ref.name}` : ref.name);
      if (!n) continue;
      const thing = { ...structuredClone(inv[at]), id: ref.was, qty: n, equipped: false, ...('attuned' in inv[at] ? { attuned: false } : {}) };
      if (n < countOf(inv[at])) inv[at] = { ...inv[at], qty: countOf(inv[at]) - n }; else inv.splice(at, 1);
      went[home].push({ name: ref.name, qty: n });
      if (!bags[home]) continue;
      const mine = [...thingsOf(bags[home])];
      const twin = mine.findIndex((x) => x?.id === thing.id);
      if (twin >= 0 && sameThing(mine[twin], thing)) mine[twin] = { ...mine[twin], qty: countOf(mine[twin]) + n };
      else mine.push(twin >= 0 ? { ...thing, id: ref.id } : thing);
      bags[home] = { ...bags[home], inventory: mine };
    }
    const some = copperOf(coins) > 0;
    let purse = bags[away].currency;
    if (some) {
      const bare = (cp) => Object.fromEntries(Object.entries(change(cp)).filter(([, v]) => v));
      let back = coins;
      const left = pay(purse, coins);
      if (!left) { missing.push(sideWords({ coins: bare(copperOf(coins) - copperOf(purse)) })[0]); back = bare(copperOf(purse)); }
      purse = left || change(0);
      if (copperOf(back)) went[home].push({ name: sideWords({ coins: back })[0], qty: 1, cp: copperOf(back) });
      if (bags[home]) bags[home] = { ...bags[home], currency: receive(bags[home].currency, back) };
    }
    bags[away] = { ...bags[away], inventory: inv, ...(some ? { currency: purse } : {}) };
  });
  return [bags, went, missing];
}

let turn = Promise.resolve();
/** One after the other: two quick presses must not read the same pack. */
const hereDo = (what, body) => {
  const mine = turn.then(() => hereNow(what, body));
  turn = mine.catch(() => {});
  return mine;
};

async function hereNow(what, body) {
  const now = new Date().toISOString();
  const [heroes, worlds] = await Promise.all([db.list('characters'), db.list('campaigns')]);
  const hero = (id) => heroes.find((h) => h.id === id) || null;
  const bagOf = async (id, campaignId) => (id === CHEST ? readChest(campaignId) : hero(id));
  const step = (t, did, note) => {
    const day = worlds.find((c) => c.id === t.campaignId)?.day;
    t.log = [...(t.log || []), { at: now, ...(Number.isInteger(day) ? { day } : {}), who: 'You', what: did,
      said: t.sides.map(sideWords), worth: t.sides.map((s) => s.worth), ...(note ? { note } : {}) }];
    return day;
  };
  const sideFrom = (part, bag, id, name) => {
    const items = (part?.items || []).map(({ id: tid, qty }) => {
      const there = thingsOf(bag).find((x) => x?.id === tid);
      if (!there || !Number.isInteger(qty) || qty < 1 || qty > countOf(there)) throw new Error(`${name} does not have that many any more.`);
      return { id: tid, name: String(there.name || 'Something').slice(0, 200), qty, worth: worthOf(there) * qty, ...(isVeiled(there) ? { veiled: true } : {}), ...wornIn(there) };
    });
    const coins = Object.fromEntries(Object.entries(part?.coins || {}).filter(([, n]) => n));
    if (Object.entries(coins).some(([c, n]) => !COINS.includes(c) || !Number.isInteger(n) || n < 0)) throw new Error('Coins are whole numbers, and none of them below nothing.');
    if (!pay(bag.currency, coins)) throw new Error(`${name} does not have that much coin.`);
    return { hero: id, name, items, coins, yes: true, worth: items.reduce((n, i) => n + i.worth, 0) + copperOf(coins) };
  };
  const lines = [];
  const tell = (t, went, cp, day, more = {}) => t.sides.forEach((side, i) => {
    if (side.hero === CHEST || side.hero === DM || !(went[0].length || went[1].length)) return;
    const payload = { with: t.sides[1 - i].name, gave: went[i], got: went[1 - i], delta: cp[1 - i] - cp[i],
      ...(Number.isInteger(day) ? { day } : {}), ...more };
    lines.push({ id: `${t.id}-${t.state}-${i}`, ts: now, type: 'traded', actor: 'table', characterId: side.hero, campaignId: t.campaignId,
      summary: describe('traded', payload), payload });
  });
  const keep = async (t, bags) => {
    const files = [['trades', t]];
    t.sides.forEach((s, i) => { if (bags[i] && s.hero !== DM) files.push([s.hero === CHEST ? 'chests' : 'characters', bags[i]]); });
    try { await db.putTogether(files, lines); } catch (err) { throw new Error(notSaved(err)); }
    return { ok: true, id: t.id, state: t.state, rev: t.rev, missing: t.missing || [] };
  };

  if (what === 'back') {
    const t = structuredClone(await db.get('trades', body.trade) || {});
    if (t.state !== 'done') throw new Error('That was taken back already.');
    const bags = await Promise.all(t.sides.map((s) => (s.hero === DM ? null : bagOf(s.hero, t.campaignId))));
    const [next, went, missing] = backHere(t.sides, t.moved, bags);
    if (!went[0].length && !went[1].length) throw new Error('Nothing of it is there any more, so nothing was taken back.');
    Object.assign(t, { state: 'back', ended: now, missing });
    const day = step(t, 'back', missing.length ? `Not there any more: ${missing.join(', ')}` : '');
    const said = went.map((w) => w.map((x) => (x.qty > 1 ? `${x.qty} x ${x.name}` : x.name)));
    const cp = went.map((w) => w.reduce((n, x) => n + (x.cp || 0), 0));
    tell(t, said.reverse(), cp.reverse(), day, { back: true });
    return keep(t, next);
  }

  // One that came with a copy of a table. Nobody here can answer it, so it can only end.
  if (body.trade) {
    if (what !== 'no') throw new Error('On this device a trade is done at once. Call this one off and make it again.');
    const t = structuredClone(await db.get('trades', body.trade) || {});
    if (!t.sides || !running(t)) throw new Error('That trade is over already.');
    Object.assign(t, { state: 'off', ended: now });
    step(t, 'off');
    return keep(t, []);
  }

  const id = `tr-${newAct()}`;
  const t = { id, kind: what === 'loot' ? 'loot' : 'trade', state: 'done', rev: 1, startedAt: now, ended: now, sides: [] };
  let bags;
  if (what === 'loot') {
    t.campaignId = body.campaign || null;
    const pile = { inventory: (body.items || []).map((x, i) => ({ ...x, id: `it-${id}-${i}`, qty: x.qty || 1, equipped: false })),
      currency: { ...body.coins } };
    bags = [pile, await readChest(t.campaignId)];
    t.sides = [sideFrom({ items: pile.inventory.map((x) => ({ id: x.id, qty: x.qty })), coins: body.coins }, pile, DM, 'The DM'),
      { hero: CHEST, name: chestName, items: [], coins: {}, yes: true, worth: 0 }];
  } else {
    const where = [body.from, body.to].map((h) => hero(h)?.campaignId).filter(Boolean);
    if (body.from === body.to) throw new Error('Pick somebody else to trade with.');
    if (new Set(where).size > 1) throw new Error('That hero is in another campaign.');
    t.campaignId = where[0] || worlds.find((c) => c.active)?.id || null;
    t.by = body.from;
    bags = await Promise.all([bagOf(body.from, t.campaignId), bagOf(body.to, t.campaignId)]);
    if (!bags[0] || !bags[1]) throw new Error('That hero is not here.');
    const nameOf = (h) => (h === CHEST ? chestName : String(hero(h).name || 'Somebody').slice(0, 60));
    t.sides = [sideFrom(body.give, bags[0], body.from, nameOf(body.from)), sideFrom(body.want, bags[1], body.to, nameOf(body.to))];
  }
  if (!t.sides.some((s) => sideWords(s).length)) throw new Error('Put something in first.');
  const [next, moved] = swapHere(t.sides, bags, id);
  t.moved = moved;
  const day = step(t, 'done');
  tell(t, t.sides.map(sideWords), t.sides.map((s) => copperOf(s.coins)), day);
  if (what === 'loot') next[0] = null;
  return keep(t, next);
}
