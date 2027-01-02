/**
 * Trades on a screen: the sheet where one is put together, the card that says
 * how one stands with what can be done about it, and the word that comes up on
 * a phone, or before the DM, when somebody has to answer.
 *
 * The same pieces for a player, the DM and one person alone. What each of them
 * may do is decided by the server; here it only decides which buttons are drawn.
 */

import { el, getState, inWords, setState, sources, toast } from '../core/store.js';
import { itemArt } from './art.js';
import { db } from '../core/db.js';
import { derive } from '../core/derive.js';
import { wearSays } from '../core/items.js';
import { fromCopper, pounds } from '../core/rules2024.js';
import { settingsOf } from '../core/tablerules.js';
import { activeCampaign } from '../core/campaign.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { isVeiled, UNSAID } from '../core/veil.js';
import { askSheet, giveBack, holdFocus } from './kit.js';
import { drop as dropCard, offer } from './cards.js';
import { CHEST, DM, COINS, copperOf, countOf, readChest, readTrades, running, sideSays, sideWords, swapHere, trade, wornIn, worthOf } from '../core/trade.js';

/* ---- who is looking ---- */

/** 'player' at a table, 'dm' at one, or 'alone'. */
export const seat = () => (!session.isOpen() ? 'alone' : session.isDm() ? 'dm' : 'player');
const speaksFor = (id) => (seat() === 'player' ? (session.me()?.characterIds || []).includes(id) : seat() === 'alone' && id !== DM);
const myside = (t) => t.sides.find((s) => speaksFor(s.hero));
const heroes = () => getState().characters || [];
/** Whose chest it is. At a table it is the table's, whatever a hero has written down. */
const campaignFor = async (hero) => (session.isOpen() ? session.current()?.campaignId
  : hero?.campaignId || (await activeCampaign().catch(() => null))?.id) || null;

/* ---- what is known, read once for every place that shows it ---- */

let known = [];
let asked = null;
let reads = 0;
let landed = 0;
const places = new Set();         // { node, fill, at }
const chests = new Map();         // campaign -> what its chest was said to hold; until something moves

/** Read them again and fill every place that shows them. */
export async function readAgain() {
  const mine = reads += 1;
  let now;
  try { now = await readTrades(); } catch { setTimeout(() => live.wake('trades'), 3000); return known; }
  // One asked for later is on its way, or was faster: this is the older answer.
  if (mine < landed) return known;
  landed = mine;
  known = now;
  chests.clear();
  // One made this moment is not on the page yet, and must not miss this.
  fillAll();
  return known;
}
function fillAll() {
  const back = holdFocus();
  for (const p of [...places]) { if (p.node.isConnected || Date.now() - p.at < 5000) p.fill(); else places.delete(p); }
  back();
}
export const trades = () => known;
/** A place that shows trades: `fill` runs now, and again whenever they changed while it is on the screen. */
export function shows(node, fill) {
  places.add({ node, fill, at: Date.now() });
  fill();
  asked ||= readAgain();
  return node;
}

/** Do one step from a button. True when it was done; when not, the words say why. */
export async function step(what, body, buttons = []) {
  const back = holdFocus();
  for (const b of buttons) b.disabled = true;
  try {
    const out = await trade(what, body);
    ours.add(`${out.id}/${out.state}`);
    if (what === 'change') made.set(out.id, out.rev);
    await afterwards();
    return out;
  } catch (err) {
    toast(err.message || String(err), 'bad');
    if (err.moved || err.gone) await readAgain();
    return null;
  } finally { for (const b of buttons) b.disabled = false; giveBack(back); }
}

/** Without a server nothing announces that heroes changed. */
async function afterwards() {
  if (db.mode !== 'server') {
    const characters = await db.list('characters');
    const { characterId } = getState();
    setState({ characters, character: characters.find((c) => c.id === characterId) || getState().character });
    live.wake('characters');
    live.wake('events');
  }
  await readAgain();
}

/* ---- the card ---- */

/** One side in words, with how worn a thing on it is where the table plays by that. */
export const sideTells = (side) => sideSays(side, (i) => wearSays(i, sources().tableRules));

const act = (words, onClick, look = '', keep = null) => el('button', { type: 'button', class: `act small ${look}`, 'data-keep': keep, onClick }, words);

function stateWords(t) {
  const mine = myside(t);
  const others = t.sides.filter((s) => s !== mine && !s.yes).map((s) => s.name);
  if (t.state === 'open') {
    if (mine && !mine.yes) return 'Your answer is needed.';
    return `Waiting for ${inWords(others.length ? others : t.sides.filter((s) => !s.yes).map((s) => s.name))}.`;
  }
  if (t.state === 'waiting') return seat() === 'dm' ? 'Both said yes. Your answer is needed.' : 'Waiting for the DM.';
  const by = t.endedBy === 'The DM' ? 'the DM' : t.endedBy;
  return { done: t.kind === 'move' ? 'Moved by the DM.' : t.kind === 'loot' ? 'Put there by the DM.' : 'Done.',
    refused: `Turned down${by ? ` by ${by}` : ''}.`, off: `Called off${by ? ` by ${by}` : ''}.`, back: 'Taken back.' }[t.state] || '';
}

/** What nobody has said yet of the things on one side, by name when there are more of them than one. */
const unsaid = (s) => s.items.filter((i) => i.veiled)
  .map((i) => el('small', { class: 'trade-unsaid' }, ` ${s.items.length > 1 ? `${i.name}: ` : ''}${UNSAID}.`));

/** What one side puts in; with its worth where the server gave that, which is to the DM. */
const sideLine = (s, verb) => el('p', { class: 'trade-side' }, el('strong', {}, `${verb}: `), sideTells(s),
  s.worth && s.items.length ? el('small', {}, ` (worth ${fromCopper(s.worth)})`) : null, unsaid(s));

/** Who would be slowed by it: ["Bob would be encumbered."]. The things are looked at as they are now. */
export function slowed(sides, bags) {
  let after;
  try { [after] = swapHere(sides, bags, 'look'); } catch { return []; }
  // Where the table counts a load by steps, the words for it are others.
  const steps = [['unencumbered'], ['encumbered', 'slowed'], ['heavily encumbered', 'heavily slowed'], ['over capacity']];
  const height = (word) => steps.findIndex((s) => s.includes(word));
  return sides.flatMap((s, i) => {
    if (s.hero === CHEST || !bags[i]?.classes) return [];
    const [was, now] = [bags[i], after[i]].map((h) => derive(h, sources()).encumbrance);
    return height(now) > height(was) ? [`${s.name} would be ${now}.`] : [];
  });
}

/** The heroes who carry for this chest: at a table those of its seats, else those of its campaign. */
function carriers(chest) {
  if (!session.isOpen()) return heroes().filter((h) => (h.campaignId || null) === (chest.campaignId || null));
  const here = new Set((session.current()?.profiles || []).flatMap((p) => p.characterIds || []));
  return heroes().filter((h) => here.has(h.id));
}

/** What the chest weighs, and what all of them could still carry: a hero with too much takes nothing off the others'. */
function chestRoom(chest, bags = []) {
  const src = sources();
  const spare = carriers(chest).map((h) => derive(bags.find((b) => b.id === h.id) || h, src)).map((d) => Math.max(0, d.capacity - d.carried));
  const tidy = (n) => Math.round(n * 100) / 100;
  return { holds: tidy((chest.inventory || []).reduce((n, i) => n + pounds(i.weight) * (i.qty || 1), 0)), most: tidy(spare.reduce((n, x) => n + x, 0)) };
}

const roomSays = (chest) => { const { holds, most } = chestRoom(chest); return `Holds ${holds} of ${most} lb. That is what all heroes together can still carry.`; };

/** Whether more would go into the chest than fits, in words, or ''. Only where the rule of the table is on. */
function chestFull(sides, bags) {
  const at = sides.findIndex((s) => s.hero === CHEST);
  if (at < 0 || !settingsOf(sources().tableRules, 'chest-limit')?.on) return '';
  let after;
  try { [after] = swapHere(sides, bags, 'look'); } catch { return ''; }
  const now = chestRoom(after[at], after);
  return now.holds > now.most && now.holds > chestRoom(bags[at]).holds
    ? `The party chest would hold ${now.holds} lb, and all heroes together can still carry ${now.most} lb.` : '';
}

const looked = new Map();         // trade -> its sides as seen here
const made = new Map();           // trade -> the rev made here
/** Changed since they looked? A yes is for what they saw. */
function changed(t) {
  const now = JSON.stringify(t.sides.map((s) => [s.items.map((i) => [i.id, i.qty]), s.coins]));
  if (!running(t) || !looked.has(t.id) || made.get(t.id) === t.rev) looked.set(t.id, now);
  return looked.get(t.id) !== now;
}

/** A trade with its buttons. `done` closes what it stands in. */
export function card(t, { done = () => {} } = {}) {
  const mine = myside(t);
  const at = seat();
  const [a, b] = t.sides;
  // By its trade: "Approve" on the next card is another button.
  const own = (words, onClick, look) => act(words, onClick, look, `trade:${t.id}:${words}`);
  const box = el('article', { class: `trade-card is-${t.state}`, 'data-trade': t.id });
  const other = changed(t);
  if (other) {
    box.append(el('div', { class: 'trade-warn', role: 'alert' }, el('p', {}, 'This trade was changed a moment ago. Look at both sides again.'),
      own('I have seen it', () => {
        looked.delete(t.id);
        if (word === t.id) dropWord();
        fillAll();
      })));
  }
  const yes = (words, onClick) => { const button = own(words, onClick); button.disabled = other; return button; };
  const go = (what, body, said) => async () => {
    if (box.dataset.busy) return;
    box.dataset.busy = 'yes';
    const out = await step(what, { trade: t.id, ...body }, box.querySelectorAll('button'));
    delete box.dataset.busy;
    if (!out) return;
    if (out.missing?.length) toast(`Taken back, but not there any more: ${out.missing.join(', ')}`, 'warn');
    else toast(typeof said === 'function' ? said(out) : said, 'ok');
    done();
  };
  const became = (out) => ({ done: 'Done. It has changed hands.', waiting: 'Agreed. Now the DM looks at it.' }[out.state] || `Waiting for ${(t.sides.find((s) => s !== mine) || b).name}.`);
  const first = mine && at === 'player' ? mine : a;
  const second = first === a ? b : a;
  box.append(el('p', { class: 'trade-state' }, el('strong', {}, `${a.name} and ${b.name}`), ' ', stateWords(t)));
  if (t.gone?.length) box.append(el('p', { class: 'trade-warn' }, `Nothing moved. Not there any more: ${t.gone.join('; ')}.`));
  if (t.note) box.append(el('p', { class: 'trade-note' }, `The DM says: ${t.note}`));
  box.append(sideLine(first, first === mine && at === 'player' ? 'You give' : `${first.name} gives`), sideLine(second, first === mine && at === 'player' ? 'You get' : `${second.name} gives`));
  if (running(t)) {
    const heavy = slowed(t.sides, t.sides.map((s) => heroes().find((h) => h.id === s.hero) || { inventory: [] }));
    if (heavy.length) box.append(el('p', { class: 'trade-warn' }, heavy.join(' ')));
  }
  const row = el('div', { class: 'btnrow' });
  const change = () => builder({ trade: t }).then((ok) => { if (ok) done(); });
  const rev = { rev: t.rev };
  if (running(t) && at === 'dm') {
    if (t.state === 'waiting') row.append(yes('Approve', go('approve', rev, became)));
    row.append(own('Change it', change, 'ghost'), own('Refuse', async () => {
      const note = await askNote();
      if (note !== null) await go('refuse', { note }, 'Refused. They can read why.')();
    }, 'ghost'));
  } else if (running(t) && db.mode !== 'server') {
    // It came with a copy of a table. One person at one screen agrees with nobody.
    row.append(own('Call it off', go('no', {}, 'Called off.'), 'ghost'));
  } else if (running(t) && mine) {
    if (!mine.yes) row.append(yes('Yes, trade', go('yes', rev, became)));
    if (mine.hero !== CHEST) row.append(own('Change my side', change, 'ghost'));
    row.append(speaksFor(t.by) ? own('Call it off', go('no', {}, 'Called off.'), 'ghost') : own('No', go('no', {}, 'Turned down.'), 'ghost'));
  } else if (t.state === 'done' && at !== 'player') row.append(own('Take it back', go('back', {}, 'Taken back.'), 'ghost'));
  if (row.children.length) box.append(row);
  return box;
}

const askNote = () => askSheet('Refuse this trade', (close) => {
  const say = el('input', { type: 'text', maxlength: '300', 'aria-label': 'Why, in a line' });
  return [el('label', { class: 'trade-why' }, el('span', { class: 'eyebrow' }, 'Why, in a line. They both read it.'), say),
    el('button', { type: 'button', class: 'act sheet-act', onClick: () => close(say.value.trim()) }, 'Refuse')];
});

/** One trade over the screen, as it stands now. */
export const openTrade = (id) => askSheet('A trade', (close) => {
  const box = el('div', { class: 'trade-one', tabindex: '-1' });
  return shows(box, () => {
    const t = known.find((x) => x.id === id);
    box.replaceChildren(t ? card(t, { done: () => close(true) }) : el('p', { class: 'muted' }, 'That trade is not here any more.'));
  });
}, 'Close');

/* ---- putting one together ---- */

const nameOf = (id, bag) => (id === CHEST ? 'Party chest' : bag?.name || 'Unnamed');

/** Who `a` can trade with: [[id, name]], the chest last. */
export function partners(a) {
  const me = heroes().find((h) => h.id === a);
  const taken = new Set((session.current()?.profiles || []).flatMap((p) => p.characterIds || []));
  return [...heroes().filter((h) => h.id !== a && !(h.campaignId && me?.campaignId && h.campaignId !== me.campaignId)
      && (seat() !== 'player' || taken.has(h.id))).map((h) => [h.id, h.name || 'Unnamed']),
    ...(a === CHEST ? [] : [[CHEST, 'Party chest']])];
}

/** One side to choose from: things with how many of them, and coins. What was picked beforehand (`first`) stands first. */
function picker(id, bag, name, had, changed, first = null) {
  const picked = new Map((had?.items || []).map((i) => [i.id, i.qty]));
  const coins = { ...(had?.coins || {}) };
  const box = el('div', { class: 'trade-pick' });
  const things = (bag.inventory || []).filter((x) => x && x.id);
  if (first) things.sort((x, y) => Number(y.id === first) - Number(x.id === first));
  if (!things.length) box.append(el('p', { class: 'muted' }, 'No things here.'));
  // What is gone since stands here too, to be taken out.
  const gone = (had?.items || []).filter((i) => !things.some((x) => x.id === i.id));
  for (const it of [...gone, ...things]) {
    const lost = gone.includes(it);
    const has = countOf(it);
    const n = has > 1 && !lost ? el('input', { type: 'number', min: '1', max: String(has), step: '1', inputmode: 'numeric', value: String(picked.get(it.id) || 1),
      'aria-label': `How many ${it.name}`, hidden: !picked.has(it.id), onInput: () => { picked.set(it.id, Number(n.value)); changed(); } }) : null;
    const worn = [it.equipped && 'in use', it.attuned && 'attuned'].filter(Boolean).join(' and ');
    const tick = el('input', { type: 'checkbox', checked: picked.has(it.id), onChange: () => {
      if (tick.checked) picked.set(it.id, n ? Number(n.value) : lost ? has : 1); else picked.delete(it.id);
      if (n) n.hidden = !tick.checked;
      changed();
    } });
    box.append(el('div', { class: 'trade-thing' }, el('label', {}, tick, itemArt(it), el('span', {}, it.name || 'Something', has > 1 ? ` x${has}` : '',
      lost ? el('small', {}, ' Not there any more. Untick it to take it out.') : null,
      isVeiled(it) || it.veiled ? el('small', {}, ` ${UNSAID}.`) : null,
      wearSays(it, sources().tableRules) ? el('small', { class: 'item-worn' }, ` ${wearSays(it, sources().tableRules)}.`) : null,
      worn ? el('small', {}, ` ${worn[0].toUpperCase()}${worn.slice(1)}. It arrives neither in use nor attuned.`) : null,
      !lost && seat() !== 'player' && worthOf(it) ? el('small', {}, ` ${fromCopper(worthOf(it))}${has > 1 ? ' each' : ''}`) : null)), n));
  }
  const purse = bag.currency || {};
  box.append(el('div', { class: 'trade-coins', role: 'group', 'aria-label': `Coins from ${name}` }, COINS.map((c) => el('label', {},
    el('span', {}, `${c.toUpperCase()} (${purse[c] || 0})`),
    el('input', { type: 'number', min: '0', step: '1', inputmode: 'numeric', value: coins[c] ? String(coins[c]) : '', placeholder: '0',
      'aria-label': `${c.toUpperCase()} from ${name}`, onInput: (e) => { coins[c] = Number(e.target.value); changed(); } })))));
  const side = () => ({ hero: id, name, coins: Object.fromEntries(Object.entries(coins).filter(([, v]) => v)),
    items: [...picked].map(([tid, qty]) => {
      const there = things.find((x) => x.id === tid);
      return { id: tid, qty, name: there?.name || had?.items.find((x) => x.id === tid)?.name || 'Something', ...(there ? wornIn(there) : {}) };
    }) });
  return { box, side };
}

/** What is wrong with a side before anybody is asked, or ''. */
function wrong(side, bag) {
  for (const i of side.items) {
    const there = (bag.inventory || []).find((x) => x?.id === i.id);
    if (!there) return `${i.name} is not there any more. Untick it to take it out.`;
    if (!Number.isInteger(i.qty) || i.qty < 1 || i.qty > countOf(there)) return `${side.name} has ${countOf(there)} ${i.name}.`;
  }
  if (Object.values(side.coins).some((n) => !Number.isInteger(n) || n < 0)) return 'Coins are whole numbers, and none of them below nothing.';
  return copperOf(side.coins) > copperOf(bag.currency) ? `${side.name} does not have that much coin.` : '';
}

/**
 * The sheet where a trade is made (`from`, and `to` if it is known) or changed
 * (`trade`). `thing` is one of the first side's, to begin with. It stays up, as it was filled in, until the thing was done or it
 * is shut. Resolves true when it was done.
 */
export function builder({ from = null, to = null, trade: t = null, thing = null }) {
  const at = seat();
  let [a, b] = t ? t.sides.map((s) => s.hero) : [from, to];
  const title = t ? 'Change the trade' : at === 'dm' ? 'Move things' : a === CHEST || b === CHEST ? 'Party chest' : 'Trade or give';
  return askSheet(title, (close) => {
    const form = el('div', { class: 'trade-form' });
    const say = el('div', { class: 'trade-sum', 'aria-live': 'polite' });
    const cols = el('div', { class: 'trade-cols' });
    const button = el('button', { type: 'button', class: 'act sheet-act', onClick: () => send() },
      // Before both sides are picked there is nothing to sum up, and a button has its words all the same.
      t ? 'Change it' : at !== 'player' ? 'Do it' : 'Offer this gift');
    let picks = [];
    let bags = [];
    let turn = 0;

    const readSides = () => picks.map((p) => p.side());
    const sum = () => {
      const sides = readSides();
      // The other side is not theirs to put right.
      const bad = sides.map((s, i) => (picks[i].fixed ? '' : wrong(s, bags[i]))).find(Boolean);
      const some = sides.some((s) => sideWords(s).length);
      const heavy = some && !bad ? slowed(sides, bags) : [];
      const full = some && !bad ? chestFull(sides, bags) : '';
      const lines = sides.map((s) => el('p', {}, el('strong', {}, `${s.name} gives: `), sideTells(s)));
      say.replaceChildren(...lines, ...(bad ? [el('p', { class: 'trade-warn' }, bad)] : []),
        ...(heavy.length ? [el('p', { class: 'trade-warn' }, heavy.join(' '))] : []),
        ...(full ? [el('p', { class: 'trade-warn' }, at === 'player' ? `${full} The DM can still put it in.` : full)] : []));
      // The DM may, whatever the limit says. So may who plays alone.
      button.disabled = Boolean(bad) || !some || Boolean(full && at === 'player');
      const both = speaksFor(a) && (speaksFor(b) || b === CHEST);
      button.textContent = t ? 'Change it' : at !== 'player' ? 'Do it' : both ? (session.trading() === 'free' ? 'Do it' : 'Ask the DM')
        : sides[1] && sideWords(sides[1]).length ? 'Offer this trade' : 'Offer this gift';
    };

    async function fill() {
      const mine = turn += 1;
      cols.replaceChildren(el('p', { class: 'muted' }, 'Reading the packs...'));
      button.disabled = true;
      if (!a || !b) { cols.replaceChildren(); say.replaceChildren(); return; }
      let now;
      try {
        const [ha, hb] = await Promise.all([a, b].map((id) => (id === CHEST ? null : db.get('characters', id))));
        const chest = a === CHEST || b === CHEST ? await readChest(t ? t.campaignId : await campaignFor(ha || hb)) : null;
        now = [ha || (a === CHEST ? chest : null), hb || (b === CHEST ? chest : null)];
        if (now.some((x) => !x)) throw new Error('That hero is not here any more.');
      } catch (err) {
        if (mine === turn) cols.replaceChildren(el('p', { class: 'trade-warn' }, err.message || String(err)), act('Try again', fill, 'ghost'));
        return;
      }
      if (mine !== turn) return;
      bags = now;
      picks = [a, b].map((id, i) => {
        const given = !t && !i && id === from && (bags[i].inventory || []).find((x) => x?.id === thing);
        const side = given ? { items: [{ id: thing, qty: 1, name: given.name }] } : t?.sides[i];
        const name = nameOf(id, bags[i]);
        // At a table each player changes their own side and the DM both.
        if (t && at === 'player' && !speaksFor(id) && id !== CHEST) {
          return { fixed: true, box: el('p', {}, sideTells(side)), side: () => ({ ...side, coins: side.coins || {} }) };
        }
        return picker(id, bags[i], name, side, sum, given ? thing : null);
      });
      cols.replaceChildren(...[a, b].map((id, i) => {
        const name = nameOf(id, bags[i]);
        const words = id === CHEST ? 'Out of the party chest' : i && !t && at !== 'dm' ? `Ask ${name} for something back` : `${name} gives`;
        return el('section', { 'aria-label': words }, el('h4', {}, words),
          id === CHEST && settingsOf(sources().tableRules, 'chest-limit')?.on ? el('p', { class: 'fine' }, roomSays(bags[i])) : null, picks[i].box);
      }));
      sum();
    }

    async function send() {
      if (button.disabled) return;
      const sides = readSides();
      const bare = (s) => ({ items: s.items.map(({ id, qty }) => ({ id, qty })), coins: s.coins });
      const out = t ? await step('change', { trade: t.id, rev: t.rev, sides: Object.fromEntries(sides.filter((_, i) => !picks[i].fixed).map((s) => [s.hero, bare(s)])) }, [button])
        : await step('offer', { from: a, to: b, give: bare(sides[0]), want: bare(sides[1]) }, [button]);
      if (!out) return;                 // what was filled in stays
      toast(out.state === 'done' ? 'Done. It has changed hands.' : out.state === 'waiting' ? 'Now the DM looks at it.'
        : t && at === 'dm' ? 'Changed. Both are asked again.' : `Offered to ${sides[1].name}.`, 'ok');
      close(true);
    }

    const pick = (words, value, options, set) => el('label', { class: 'trade-who' }, el('span', { class: 'eyebrow' }, words),
      el('select', { 'aria-label': words, onChange: (e) => { set(e.target.value || null); fill(); } },
        value ? null : el('option', { value: '' }, 'Pick one'),
        options.map(([id, name]) => el('option', { value: id, selected: id === value }, name))));
    const who = el('div', { class: 'trade-whos' });
    const asksBoth = !from;
    const askWho = () => {
      if (t) return;
      const all = [...heroes().map((h) => [h.id, h.name || 'Unnamed']), [CHEST, 'Party chest']];
      who.replaceChildren(...(asksBoth ? [pick('From', a, all, (v) => { a = v; if (b === a) b = null; askWho(); })] : []),
        pick(at !== 'player' ? 'To' : 'With', b, a ? partners(a) : all, (v) => { b = v; askWho(); }));
    };
    askWho();
    fill();
    if (session.trading() === 'approve' && at === 'player') form.append(el('p', { class: 'fine muted' }, 'The DM looks at a trade before things change hands.'));
    form.append(who, cols, say);
    return [form, button];
  }, 'Close').then((v) => v === true);
}

/* ---- in the pack ---- */

/** Under a hero's purse: trade, the chest, and the trades that wait for somebody. */
export function tradesOf(heroId) {
  const box = el('div', { class: 'trades' });
  return shows(box, () => {
    const mine = known.filter((t) => t.sides.some((s) => s.hero === heroId));
    const open = mine.filter(running);
    const over = seat() === 'player' ? mine.filter((t) => !running(t)) : [];
    const off = seat() === 'player' && session.trading() === 'off';
    box.replaceChildren(
      off ? el('p', { class: 'fine muted' }, 'The DM has trading switched off.')
        : el('div', { class: 'btnrow' },
          partners(heroId).length > 1 ? act('Trade or give', () => builder({ from: heroId })) : null,
          act('Party chest', () => builder({ from: heroId, to: CHEST }), 'ghost')),
      ...open.map((t) => card(t)),
      ...(over.length ? [el('details', { class: 'trade-over', 'data-keep': 'fold:trades-over' },
        el('summary', {}, `${over.length} finished today`), over.map((t) => card(t)))] : []));
  });
}

/** The one line of a hero's screen on a phone while a trade runs: whose, and who has to answer. Empty with none. */
export function tradeLine(heroId, onMany) {
  const box = el('div', { class: 'trade-waits' });
  return shows(box, () => {
    const open = known.filter((t) => running(t) && t.sides.some((s) => s.hero === heroId));
    const [t] = [...open].sort((a, b) => Number(waitsForMe(b)) - Number(waitsForMe(a)));
    const other = t?.sides.find((s) => s.hero !== heroId)?.name;
    box.replaceChildren(...(t ? [el('button', { type: 'button', class: 'f-row', 'data-keep': 'trade:line', onClick: () => (open.length > 1 ? onMany() : openTrade(t.id)) },
      el('span', { class: 'f-row-words' }, el('strong', {}, open.length > 1 ? `${open.length} trades are open` : `A trade with ${other}`), el('small', {}, stateWords(t))),
      el('span', { class: 'f-row-side' }, waitsForMe(t) ? 'Answer' : 'Look'))] : []));
  });
}

/** What is in the party chest, in a few words that keep themselves up to date. */
export function chestLine(hero) {
  const of = hero?.campaignId || null;
  const box = el('span', {}, chests.get(of) || 'What you all share');
  return shows(box, async () => {
    if (chests.has(of)) { box.textContent = chests.get(of); return; }
    try {
      const { inventory = [], currency = {} } = await readChest(await campaignFor(hero));
      const coin = sideWords({ coins: currency });
      const n = inventory.length;
      const words = n || coin.length ? [n ? `${n} thing${n === 1 ? '' : 's'}` : '', ...coin].filter(Boolean).join(', ') : 'Empty';
      chests.set(of, words);
      box.textContent = words;
    } catch { /* what it said stands */ }
  });
}

/* ---- the word that comes up ---- */

const ours = new Set();           // what this screen did itself, "id/state"
let before = null;                // how each stood when last heard: id -> state/rev
let word = null;                 // the trade the card at the foot is about

const dropWord = () => { word = null; dropCard('trade'); };
/** One line that stays until it is acted on, over whatever screen is up. */
function tell(words, id) {
  dropWord();
  word = id;
  offer({ id: 'trade', kind: 'trade', title: words, look: 'trade-word', data: { trade: id }, yes: { label: 'Look', run: () => { word = null; openTrade(id); } } });
}

const waitsForMe = (t) => (seat() === 'dm' ? t.state === 'waiting' : seat() === 'player' && t.state === 'open' && myside(t) && !myside(t).yes);

/** What came since the last time, said once. */
function hear(first) {
  const was = before;
  before = new Map(known.map((t) => [t.id, `${t.state}/${t.rev}`]));
  if (seat() === 'alone') { dropWord(); return; }
  if (word && !known.some((t) => t.id === word && (waitsForMe(t) || (seat() === 'dm' && t.state === 'done')))) dropWord();
  const news = known.filter((t) => was?.get(t.id) !== `${t.state}/${t.rev}` && !ours.has(`${t.id}/${t.state}`));
  const asks = news.filter(waitsForMe);
  if (asks.length) {
    const t = asks[0];
    const names = t.sides.map((s) => s.name);
    const other = t.sides.find((s) => s !== myside(t))?.name;
    tell(seat() === 'dm' ? `${inWords(names)} want to trade.` : t.gone ? `Your trade with ${other} did not happen.`
      : speaksFor(t.by) || t.rev > 1 ? `Your trade with ${other} was changed.` : `${other} offers you a trade.`, t.id);
    return;
  }
  if (first) return;              // what ended while nobody looked is in the pack and the Story
  const ended = news.find((t) => !running(t) && (seat() === 'dm' ? t.state === 'done' && t.kind === 'trade' : true));
  if (!ended) return;
  if (seat() === 'dm') { tell(`${inWords(ended.sides.map((s) => s.name))} have traded.`, ended.id); return; }
  const other = ended.sides.find((s) => s !== myside(ended))?.name;
  toast({ done: ended.kind === 'move' ? `The DM moved things between you and ${other}.` : `Your trade with ${other} is done.`,
    refused: ended.endedBy === 'The DM' ? `The DM turned down your trade with ${other}.` : `${other} turned down your trade.`,
    off: `${other} called the trade off.`, back: `The DM took back your trade with ${other}.` }[ended.state]);
}

/** Started once, by app.js. */
export async function listen() {
  const feed = live.fromHere();
  asked = readAgain();
  await asked;
  hear(true);
  feed.subscribe(['trades', 'chests', 'table', 'pages'], async (news) => {
    // The stream does not know whose phone this is, so it does not say that a
    // trade changed: it says what it says of any hidden page (serve.py).
    if (!news.gap && news.changes.every((c) => c.kind === 'pages' && c.id)) return;
    const at = `${seat()}/${(session.me()?.characterIds || []).join()}`;
    if (news.gap || news.changes.some((c) => c.kind === 'table')) await session.refresh();
    await readAgain();
    hear(at !== `${seat()}/${(session.me()?.characterIds || []).join()}`);
  });
}
