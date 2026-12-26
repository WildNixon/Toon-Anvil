/**
 * The drawer on the DM's desk: make a thing, keep it, hand it over as itself
 * or as its look, and say what it is.
 *
 * Handing over is two saves, and this file is where their order is kept: the
 * record that would let a thing be given twice first, the pack second, the
 * Story last. When the second fails, somebody looks before anything is put
 * back, because the save may have landed and only its answer been lost. Each
 * of these gives { ok, say, kind }: whether it was done, and the words for it.
 */

import { el, getState, inTurn, keeping, setState, toast } from '../../core/store.js';
import { changeRecord, db, notSaved } from '../../core/db.js';
import { logAfter, logOf } from '../../core/events.js';
import { COIN_CP } from '../../core/rules2024.js';
import { activeCampaign } from '../../core/campaign.js';
import * as session from '../../core/session.js';
import { CHEST, trade } from '../../core/trade.js';
import { COVER_WORDS, canVeil, coverProblems, itemKnownEvent, sayWhatItIs, veiledEntry } from '../../core/veil.js';
import { askSheet, field } from '../../ui/kit.js';
import { asPrice } from '../shop/pricing.js';
import { RARITIES } from '../shop/stock.js';
import { entriesNamed, smithy } from '../shop/magic.js';
import { aboutItem } from '../shop/describe.js';
import { callButtons } from './callit.js';
import { MAKING, PROBLEM_WORDS, basesOf, madeName, makeItem, rollRecipe } from '../shop/making.js';
import { homeOf } from './trades.js';
import {
  chestTo, chestsWith, countHeld, drawerOf, handTo, heldBy, moveDrawer, newRecord, newToken, sayTo, soldAs, unreadOf,
} from './drawer.js';

/* ------------------------------------------------------------------ */
/* doing it                                                            */
/* ------------------------------------------------------------------ */

const LEFT = 'It has left the drawer already';
const good = (say) => ({ ok: true, say, kind: 'ok' });
const bad = (say, kind = 'bad') => ({ ok: false, say, kind });
const nameOf = (hero) => hero?.name || 'Unnamed';

/** The campaign a gift belongs to. An open table has its own, or none, whatever else is being played. */
export async function giftCampaign() {
  const camp = await activeCampaign().catch(() => null);
  if (!session.isOpen()) return camp;
  const id = homeOf(camp);
  return !id ? null : camp?.id === id ? camp : db.get('campaigns', id).catch(() => null);
}

/**
 * Save one hero's new pack. The hero in hand goes through saveCharacter, so
 * their derived sheet follows; anybody else is a plain write.
 */
export async function intoPack(now, put, saveCharacter) {
  if (getState().characterId === now.id) { await saveCharacter(put); return; }
  const next = await changeRecord('characters', now, put);
  setState({ characters: (getState().characters || []).map((c) => (c.id === next.id ? next : c)) });
}

/** One move of a record, asked of the record as it is stored now. Null when there is none any more. */
export async function changeThing(id, turn) {
  const there = await db.get('drawer', id);
  if (!there) return null;
  let out = null;
  // Asked again of whatever another screen left there first.
  await changeRecord('drawer', there, (now) => { out = turn(now); return out.record; }, { read: async () => (await db.get('drawer', id)) || there });
  return out;
}

/** Every pack and every party chest as they are now. One that did not load is null. */
const everyBag = async () => {
  const read = (kind) => db.list(kind).catch(() => null);
  const [heroes, chests] = await Promise.all([read('characters'), read('chests')]);
  return { heroes, chests };
};

/** Is it in some pack or chest? True, false, or null while one of them cannot be read. */
async function landed(entry) {
  const { heroes, chests } = await everyBag();
  const it = (i) => i && (entry.veil ? i.veil === entry.veil : i.id === entry.id);
  if ([...(heroes || []), ...(chests || [])].some((bag) => Array.isArray(bag?.inventory) && bag.inventory.some(it))) return true;
  return unreadOf(heroes, chests).length ? null : false;
}

/** The gift was never made: the thing is put back, if the record still says what was written for it. */
async function putBack(id, was, why) {
  try {
    const out = await changeThing(id, (now) => (now.to === was.to && now.veil === was.veil && now.shopId === was.shopId
      ? moveDrawer(now, { op: 'back', held: 0 }) : { record: now, ok: false, why: 'state' }));
    if (out?.ok) return bad(`${why} It is still in the drawer.`);
  } catch { /* said below */ }
  return bad('The gift was not saved, and it is listed as given. Take it back into the drawer.');
}

/**
 * A look lies in somebody's bag, so the record that says what it is has to be
 * there. Another window may have taken it back or thrown it away while nobody
 * held the look yet. Whoever writes looks after it has written, this one at
 * the record and the other at the bags, so one of the two always sees it.
 */
async function keepTruth(record) {
  const same = (now) => JSON.stringify(now.thing) === JSON.stringify(record.thing);
  const out = await changeThing(record.id, (now) => (['veiled', 'known'].includes(now.state) && now.veil === record.veil && now.to !== BIN ? { record: now, ok: true }
    : now.state === 'waiting' && same(now) ? { record, ok: true } : { record: now, ok: false }));
  if (out?.ok) return;
  // Thrown away, it comes back. Gone to somebody else, that gift stands, and this one has a record of its own.
  await putIn(out ? { ...record, id: newRecord(record).id } : record);
}

/** Who a thing is for in the moment before it is deleted: nobody can give it any more. */
const BIN = ':bin';

const NOT_KNOWN = 'It is not known if it is in the drawer. Press again.';
const unsent = new Map(); // records whose save nobody can say the end of, by what they hold

/** Save a new record. When no answer comes, somebody looks before it is said that it was not saved. */
async function putIn(record) {
  try { return (await db.add('drawer', record)).record; } catch (err) {
    const there = await db.get('drawer', record.id).catch(() => { throw Object.assign(err, { unknown: true }); });
    if (there) return there;
    throw err;
  }
}

/** A new thing into the drawer. The same thing, pressed again after a save that failed, is the same record: it is never there twice. */
async function putNew(record) {
  const { id: _, createdAt: __, ...what } = record;
  const key = JSON.stringify(what);
  const again = unsent.get(key);
  unsent.set(key, again || record);
  let there = await putIn(again || record);
  // It had landed, and has been given or changed since: this press asks for one more.
  if (again && (there.state !== 'waiting' || JSON.stringify(there.thing) !== JSON.stringify(record.thing))) { unsent.set(key, record); there = await putIn(record); }
  unsent.delete(key);
  return there;
}
const notIn = (err) => bad(err.unknown ? NOT_KNOWN : notSaved(err));

/** An answer of the server to a trade that says no, and not that something went wrong on the way. */
export const saidNo = (err) => db.mode !== 'server' || Boolean(err.error && !/^(not saved|unreadable|\w+(Error|Exception)\b)/i.test(err.error));

/**
 * Hand one thing out of the drawer to a hero, or put it in the party chest
 * (`to` is CHEST): as itself, or as its look when there is a `cover`.
 */
export async function giveOut(id, to, { cover = null, books = null, saveCharacter = null } = {}) {
  let hero = null;
  let out;
  let asked = false;
  const campaign = await giftCampaign();
  try {
    if (to !== CHEST) {
      hero = await db.get('characters', to);
      if (!hero || hero._error) return bad(hero ? 'That hero cannot be read just now, so nothing was given' : 'That hero is gone');
    }
    const more = { campaign, cover, token: cover ? newToken() : null, equipment: (books || await smithy()).equipment };
    // 1. It leaves the drawer first: nobody can give it a second time.
    out = await changeThing(id, (now) => {
      const next = hero ? handTo(now, hero, more) : chestTo(now, more);
      asked = next.ok;
      return next;
    });
  } catch (err) {
    // No answer, and nobody could look: it may be listed as given, with nothing in any pack.
    if (asked && !err.stored && !err.refused && !err.whole) {
      return bad('It is not known if it left the drawer, and nobody has it yet. If it is under "Out in the world", take it back into the drawer.', 'warn');
    }
    return bad(notSaved(err));
  }
  if (!out || out.why === 'state') return bad(LEFT, 'warn');
  if (!out.ok) {
    return bad(out.why === 'cover' ? COVER_WORDS[coverProblems(out.record.thing, cover)[0]] || 'Give it another name' : 'It was not given');
  }
  const { record, entry, event } = out;
  const who = hero ? nameOf(hero) : 'the party chest';

  // 2. Then it goes in.
  try {
    if (hero) {
      await intoPack(hero, (c) => ((c.inventory || []).some((i) => i?.id === entry.id) ? c
        : { ...c, inventory: [...(c.inventory || []), entry] }), saveCharacter);
    } else {
      const { id: _, ...item } = entry;
      const home = homeOf(campaign);
      await trade('loot', { items: [item], coins: {}, ...(home ? { campaign: home } : {}) });
    }
  } catch (err) {
    const why = err.told ? 'The gift was not saved.' : hero ? notSaved(err) : err.message;
    if (hero || !saidNo(err)) {
      // In the chest a thing has another id. One given as itself has nothing to be known by.
      const there = !hero && !cover ? null : await landed(entry);
      if (there === null) {
        if (cover) await keepTruth(record).catch(() => {});
        return bad(hero ? `It is not known if ${who} got it. Look in their pack. If it is not there, take it back into the drawer.`
          : 'It is not known if it is in the party chest. Look there. If it is not, take it back into the drawer.', 'warn');
      }
      if (!there) return putBack(id, record, why);
    } else return putBack(id, record, why);
  }
  let behind = '';
  if (cover) {
    try { await keepTruth(record); } catch { behind = `. The drawer could not be looked at again: see that ${record.thing.name} is under "Out in the world"`; }
  }
  // 3. And the Story says so. The chest's own story is the trade log.
  if (event) await logAfter(event.type, event.payload, { characterId: event.characterId, campaignId: campaign?.id });
  return { ok: true, say: `${entry.name} to ${who}${cover ? ', and nobody is told what it is' : ''}${behind}`, kind: behind ? 'warn' : 'ok' };
}

/** A thing that was not in the drawer, veiled: it goes in first, and then out of it like any other. `kept` runs once it is in. */
export async function giveVeiled(thing, to, { kept = () => {}, ...more }) {
  let record = newRecord({ thing, campaignId: (await giftCampaign())?.id || null });
  if (!record) return bad('That cannot be veiled');
  try { record = await putNew(record); } catch (err) { return notIn(err); }
  kept();
  return giveOut(record.id, to, more);
}

const list = (names) => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`);
const once = (names) => [...new Set(names)];

/**
 * Say what a veiled thing is, to everybody who holds it now. Pressed again it
 * tells only those who were not told: a told entry has no token.
 */
export async function sayOut(id, { saveCharacter = null } = {}) {
  const missed = [];
  const told = [];
  const lines = [];
  let total = 0;
  let record;
  const campaign = await giftCampaign();
  try { record = await db.get('drawer', id); } catch (err) { return bad(notSaved(err)); }
  if (!['veiled', 'known'].includes(record?.state)) return bad('There is nothing to say about it any more', 'warn');
  const { heroes, chests } = await everyBag();
  const unread = unreadOf(heroes, chests);

  const tell = async (bag, name, work) => {
    try {
      const n = await work();
      if (n) { total += n; told.push(name); }
      return n;
    } catch { missed.push(name); return 0; }
  };
  for (const hero of (heroes || []).filter((h) => heldBy(record, [h]).length)) {
    let out = null;
    // eslint-disable-next-line no-await-in-loop
    await tell(hero, nameOf(hero), async () => {
      await intoPack(hero, (c) => { out = sayTo(record, c, campaign); return out.hero; }, saveCharacter);
      if (out?.event) lines.push(out.event);
      return out?.said || 0;
    });
  }
  for (const chest of (chests || []).filter((c) => chestsWith(record, [c]).length)) {
    let said = [];
    // eslint-disable-next-line no-await-in-loop
    const n = await tell(chest, 'the party chest', async () => {
      await changeRecord('chests', chest, (c) => { const out = sayWhatItIs(c, record); said = out.said; return out.character; });
      return said.length;
    });
    if (n) lines.push(itemKnownEvent(null, record, Number.isInteger(campaign?.day) ? campaign : null));
  }
  const notTold = once([...missed, ...unread]);
  const but = notTold.length ? ` Not told: ${list(notTold)}. Press again in a moment.` : '';
  if (!total) {
    return but ? bad(`Nobody was told.${but}`)
      : bad(record.state === 'known' ? 'Everybody who holds it knows already' : 'Nobody holds it any more', 'warn');
  }
  let behind = '';
  try {
    await changeThing(id, (now) => (now.veil === record.veil ? moveDrawer(now, { op: 'known', said: total, day: campaign?.day })
      : { record: now, ok: false, why: 'state' }));
  } catch { behind = ' The drawer still lists it as veiled: that was not saved.'; }
  for (const line of lines) {
    // eslint-disable-next-line no-await-in-loop
    await logAfter(line.type, line.payload, { characterId: line.characterId, campaignId: campaign?.id });
  }
  return { ok: true, say: `${list(once(told))} ${once(told).length > 1 ? 'know' : 'knows'} it now: ${record.thing.name}.${but}${behind}`,
    kind: but || behind ? 'warn' : 'ok' };
}

/** Why a thing cannot be taken back or thrown away: somebody still holds its look, or could not be looked at. Null when it can. */
async function stillHeld(record) {
  if (!['veiled', 'known'].includes(record?.state)) return { op: {}, no: null };
  const { heroes, chests } = await everyBag();
  const { held, unread } = countHeld(record, heroes, chests);
  if (unread.length) return { op: {}, no: `Nobody knows who holds it: ${list(once(unread))} cannot be read just now.` };
  const who = once([...heldBy(record, heroes).map((h) => h.name || 'Unnamed'), ...chestsWith(record, chests).map(() => 'the party chest')]);
  return { op: { held }, no: held ? `${list(who)} still ${who.length > 1 ? 'hold' : 'holds'} it. Say what it is first.` : null };
}

/** Back into the drawer. What lies in a pack stays there: this only makes the thing the DM's to give again. */
export async function takeBack(id) {
  try {
    const was = await db.get('drawer', id);
    const { op, no } = await stillHeld(was);
    if (no) return bad(no, 'warn');
    // Given anew since, it has another token, and nobody has looked who holds that.
    const out = await changeThing(id, (now) => (now.state !== 'waiting' && now.veil !== was?.veil ? { record: now, ok: false, why: 'held' }
      : moveDrawer(now, { op: 'back', ...op })));
    if (!out?.ok) return bad(out?.why === 'state' ? 'It is in the drawer already' : 'It has changed since. Look again.', 'warn');
    // Another window may have put the look in a pack between the look and the save.
    const late = await stillHeld(was);
    if (late.no) { await keepTruth(was); return bad(late.no, 'warn'); }
    return good(`${out.record.thing.name} is in the drawer again`);
  } catch (err) { return bad(notSaved(err)); }
}

export async function throwAway(id) {
  try {
    const record = await db.get('drawer', id);
    if (!record) return bad('It is gone already', 'warn');
    const { op, no } = await stillHeld(record);
    if (no) return bad(no, 'warn');
    const changed = () => bad('It has changed since. Look again.', 'warn');
    if (!moveDrawer(record, { op: 'throw', ...op }).ok) return changed();
    // A delete asks nothing. So first it is put where nobody can give it, and only if it is still as it was looked at.
    const out = await changeThing(id, (now) => (now.state === record.state && now.veil === record.veil && now.to === record.to && now.shopId === record.shopId
      ? { record: { ...now, state: now.state === 'waiting' ? 'given' : now.state, to: BIN }, ok: true } : { record: now, ok: false }));
    if (!out) return bad('It is gone already', 'warn');
    if (!out.ok) return changed();
    const restore = () => changeThing(id, (now) => ({ record: now.to === BIN ? record : now }));
    const late = await stillHeld(record);
    if (late.no) { await restore(); return bad(late.no, 'warn'); }
    try { await db.del('drawer', id); } catch (err) {
      // Null: it is gone, and only the answer was lost.
      if (await restore().catch(() => true)) throw err;
    }
    return good(`${record.thing.name} is thrown away`);
  } catch (err) { return bad(notSaved(err)); }
}

/* ------------------------------------------------------------------ */
/* the look                                                            */
/* ------------------------------------------------------------------ */

/** What anybody can see that it is: the plain thing it is made on, or the kind the book has it under. */
function plainName(thing, books) {
  if (thing.base) return thing.base;
  const kind = entriesNamed(thing.magic || thing.name, books?.items || [])[0]?.kind || '';
  return /^(ring|potion|rod|staff|wand|scroll|weapon|armor|shield)\b/i.exec(kind)?.[0] || '';
}

/** Does every player have it among the DM's own things? What an adventure brought is not sent to them. */
const inTheirBooks = (thing, books) => {
  const entry = entriesNamed(thing.magic || thing.name, books?.items || [])[0];
  return Boolean(entry?.custom && !entry.dmOnly);
};

/**
 * An amount and a coin as copper, or undefined for an empty box. What is no
 * number, or has a part smaller than a copper piece, is not rounded: it comes
 * out as no whole number, and coverProblems() refuses it. `unread` is what the
 * browser says of a box whose words are no number: its value is empty too.
 */
export function worthFrom(amount, coin, unread = false) {
  if (unread) return NaN;
  if (!String(amount).trim()) return undefined;
  const cp = Number(amount) * COIN_CP[coin];
  // 0.29 x 100 is 28.999999999999996 to a computer.
  return Math.abs(cp - Math.round(cp)) < 1e-6 ? Math.round(cp) : cp;
}

/** Ask what the players see of it. Resolves the cover, or null when it was called off. */
export const askCover = (thing, books) => askSheet('What do the players see?', (done) => {
  const name = el('input', { type: 'text', maxlength: '80', value: plainName(thing, books), 'aria-label': 'What it looks like, in a name' });
  const text = el('textarea', { rows: '3', maxlength: '600', 'aria-label': 'What they see of it',
    placeholder: 'A plain band, scratched on the inside. You may leave this empty.' });
  const says = el('p', { class: 'drawer-wrong', role: 'status' });
  const worth = el('input', { type: 'number', min: '0', step: 'any', inputmode: 'decimal', 'aria-label': 'What it looks to be worth' });
  const coin = el('select', { 'aria-label': 'In which coin' }, ['cp', 'sp', 'gp', 'pp'].map((c) => el('option', { value: c, selected: c === 'gp' }, c.toUpperCase())));
  const plain = veiledEntry(thing, null, books?.equipment, null);
  const now = () => {
    const worthCp = worthFrom(worth.value, coin.value, worth.validity.badInput);
    return { name: name.value, text: text.value, ...(worthCp === undefined ? {} : { worthCp }) };
  };
  const give = el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(now()) }, 'Give it as this');
  const look = () => {
    const wrong = coverProblems(thing, now());
    says.textContent = name.value.trim() || wrong[0] !== 'name' ? wrong.map((w) => COVER_WORDS[w]).join(' ') : 'Give it a name to go by.';
    give.disabled = wrong.length > 0;
  };
  for (const box of [name, text, worth, coin]) box.addEventListener('input', look);
  look();
  return [el('p', { class: 'muted' }, `It is ${thing.name}. The players see this instead, and that nobody has said what it is.`),
    field('A name for what it looks like', name), field('What they see of it', text),
    field('What it looks to be worth', el('div', { class: 'cover-worth' }, worth, coin)),
    el('p', { class: 'muted' }, `A shop pays half of this, as for anything, and every player can read the number. Left empty, ${
      plain.costCp ? `it is the price of a plain ${plain.base}: ${asPrice(plain.costCp)}` : 'no shop buys it'}.`), says,
    inTheirBooks(thing, books) ? el('p', { class: 'muted' },
      'This one is your own, and every player can read your own things in their books. Their pack will not say it is this one.') : null,
    give].filter(Boolean);
});

/** Can this be given as a look at all? */
export const mayVeil = (thing) => canVeil(thing) && !['gem', 'art'].includes(thing?.kind);

const ask = (title, words, yes) => askSheet(title, (done) => [el('p', {}, words),
  el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(true) }, yes)], 'Leave it');

/* ------------------------------------------------------------------ */
/* reading it                                                          */
/* ------------------------------------------------------------------ */

let read = null;          // { records, shops, heroes, chests, campaign, books, sales }, or null before the first time
const chosen = new Map(); // who was chosen for each thing, by its record
const run = inTurn();

export async function readDrawer() {
  const [records, shops, bags, campaign, books, sales] = await Promise.all([db.list('drawer'), db.list('shops').catch(() => []), everyBag(),
    giftCampaign(), smithy().catch(() => null), logOf(['sale']).catch(() => [])]);
  read = { records, shops, ...bags, campaign, books, sales };
}

/** What waits in the drawer of a campaign: for the shelf of a shop. */
export async function waitingThings(campaign) {
  return drawerOf(await db.list('drawer'), campaign).waiting.filter((r) => r.thing?.name);
}

/* ------------------------------------------------------------------ */
/* the maker                                                           */
/* ------------------------------------------------------------------ */

const blank = () => ({ base: '', first: '', second: '', types: {}, quirk: '', words: '', name: '', record: null, rarity: '', fits: '' });
let form = blank();

/** What the form asks for, as making.js reads it. */
const recipeOf = (f) => ({ base: f.base,
  properties: [f.first, f.second].filter(Boolean).map((id) => ({ id, ...(needsType(id) ? { type: f.types[id] || '' } : {}) })),
  quirk: f.quirk === 'own' ? { words: f.words } : f.quirk ? { id: f.quirk } : null,
  ...(f.name.trim() ? { name: f.name } : {}) });

const propertyOf = (id) => (MAKING.properties || []).find((p) => p.id === id);
const needsType = (id) => Boolean(propertyOf(id)?.types);
const capital = (s) => s.replace(/^./, (c) => c.toUpperCase());

/** A recipe back in the form, to be changed or to be looked at first. */
function intoForm(recipe, record = null) {
  const [first, second] = recipe.properties || [];
  form = { ...blank(), rarity: form.rarity, fits: form.fits, record, base: recipe.base, first: first?.id || '', second: second?.id || '',
    types: Object.fromEntries((recipe.properties || []).filter((p) => p.type).map((p) => [p.id, p.type])),
    quirk: recipe.quirk?.id || 'own', words: recipe.quirk?.words || '', name: recipe.name || '' };
}

const GROUPS = [['weapon', 'Weapons'], ['armor', 'Armour'], ['shield', 'Shields'], ['worn', 'Things to wear']];
const AT = { base: 'base', none: 'properties', many: 'properties', unknown: 'properties', fit: 'properties', twice: 'properties', type: 'properties',
  quirk: 'quirk', name: 'name', taken: 'name' };

/** One line on what a thing is worth and asks. */
const worth = (thing) => [thing.rarity, thing.costCp ? asPrice(thing.costCp) : 'no price', thing.attunement ? 'asks for attunement' : null]
  .filter(Boolean).join(', ');

function makerPanel(act, redraw) {
  const { books } = read;
  const box = el('section', { class: 'panel rivets drawer-make', 'aria-label': 'Make a thing' },
    el('h3', {}, form.record ? 'Change the thing' : 'Make a thing'));
  if (!books?.equipment || !MAKING.properties?.length) {
    box.append(el('p', { class: 'empty' }, 'The list of what a thing can do could not be read, so nothing can be made just now. Load the page again.'));
    return box;
  }
  const bases = basesOf(books.equipment);
  const base = bases.find((b) => b.id === form.base);
  const wrong = Object.fromEntries(['base', 'properties', 'quirk', 'name'].map((k) => [k, el('p', { class: 'drawer-wrong', role: 'status' })]));
  const comes = el('div', { class: 'drawer-comes', 'data-comes': '' });
  const pick = (label, value, set, ...options) => el('select', { 'aria-label': label, 'data-keep': `drawer:${label}`,
    onChange: (e) => { set(e.target.value); redraw(); } }, ...options);
  const option = (value, words, is) => el('option', { value, selected: value === is }, words);

  const what = pick('What it is', form.base, (v) => { form.base = v; }, option('', 'Choose ...', form.base),
    ...GROUPS.map(([fits, label]) => el('optgroup', { label }, bases.filter((b) => b.fits === fits).map((b) => option(b.id, b.name, form.base)))));
  // One picked for another base stays, and says that it does not fit: nothing is dropped without a word.
  const property = (key, label) => {
    const other = propertyOf(form[key === 'first' ? 'second' : 'first']);
    const can = MAKING.properties.filter((p) => p.id === form[key] || ((!base || p.fits.includes(base.fits)) && p.family !== other?.family));
    const select = pick(label, form[key], (v) => { form[key] = v; }, option('', key === 'first' ? 'Choose ...' : 'Nothing more', form[key]),
      ...can.map((p) => option(p.id, `${capital(p.front.replace('{Type}', ''))}: ${capital(saysOf(p))}${
        base && !p.fits.includes(base.fits) ? ' (does not fit)' : ''}`, form[key])));
    const type = needsType(form[key]) ? field('Against what', pick(`${label}: against what`, form.types[form[key]] || '',
      (v) => { form.types[form[key]] = v; }, option('', 'Choose ...', form.types[form[key]] || ''),
      ...propertyOf(form[key]).types.map((t) => option(t, capital(t), form.types[form[key]])))) : null;
    return [field(label, select), type];
  };
  const quirk = pick('Its quirk', form.quirk, (v) => { form.quirk = v; }, option('', 'Choose ...', form.quirk), option('own', 'In your own words', form.quirk),
    ...(MAKING.quirks || []).map((q) => option(q.id, q.words, form.quirk)));
  const words = form.quirk === 'own' ? el('textarea', { rows: '2', maxlength: '200', 'aria-label': 'The quirk, in your own words',
    'data-keep': 'drawer:words', onInput: (e) => { form.words = e.target.value; e.target.defaultValue = form.words; say(); } }, form.words) : null;
  const name = el('input', { type: 'text', 'aria-label': 'Its name', 'data-keep': 'drawer:name', autocomplete: 'off',
    onInput: (e) => { form.name = e.target.value; e.target.defaultValue = form.name; say(); }, onBlur: () => { if (!form.name.trim()) form.name = ''; say(true); } });
  const save = el('button', { type: 'button', class: 'act', 'data-put': '', onClick: () => act('make', () => keepMade(recipeOf(form), form.record)) },
    form.record ? 'Keep the change' : 'Put it in the drawer');

  function say(left = false) {
    const recipe = recipeOf(form);
    const { item, problems } = makeItem(recipe, books);
    // The made name stands in the box until something else is typed over it.
    // Not while somebody is in the box, or they could never empty it.
    if (form.name || left || document.activeElement !== name) {
      name.value = form.name || (form.base && form.first ? madeName(recipe, books) || '' : '');
      name.defaultValue = name.value;
    }
    for (const [at, line] of Object.entries(wrong)) {
      // A field nobody has touched is not a mistake yet: it only keeps the button shut.
      const mine = problems.filter((p) => AT[p] === at && !untouched(p));
      line.textContent = mine.map((p) => PROBLEM_WORDS[p]).join(' ');
    }
    save.disabled = problems.length > 0;
    comes.replaceChildren(...(item ? [el('p', {}, el('strong', {}, item.name)), el('p', { 'data-worth': '' }, `${worth(item)}.`),
      aboutItem('drawer:making', item, books)] : [el('p', { class: 'muted' }, 'Choose what it is, what it does and its quirk. What it is worth stands here then.')]));
  }
  const untouched = (p) => (p === 'base' && !form.base) || (p === 'none' && !form.first && !form.second) || (p === 'quirk' && !form.quirk);

  const rarity = el('select', { 'aria-label': 'Rarity to roll for', 'data-keep': 'drawer:rarity', onChange: (e) => { form.rarity = e.target.value; } },
    option('', 'Any rarity', form.rarity), ...RARITIES.map((r) => { const said = r.replace(/\b\w/g, (c) => c.toUpperCase()); return option(said, said, form.rarity); }));
  const kinds = el('select', { 'aria-label': 'What to roll', 'data-keep': 'drawer:fits', onChange: (e) => { form.fits = e.target.value; } },
    option('', 'Any thing', form.fits), ...GROUPS.map(([id, label]) => option(id, label, form.fits)));
  box.append(el('div', { class: 'drawer-roll' }, field('Roll one', kinds), field('Of what rarity', rarity),
    el('button', { type: 'button', class: 'act ghost', 'data-keep': 'drawer:roll', onClick: () => {
      const seed = crypto.getRandomValues(new Uint32Array(1))[0];
      const recipe = rollRecipe({ seed, fits: form.fits || null, rarity: form.rarity || null }, books);
      if (!recipe) { toast('No such thing can be made: none of these comes to that rarity', 'warn'); return; }
      intoForm(recipe, form.record);
      redraw();
    } }, 'Roll one')),
  field('What it is', what), wrong.base,
  el('div', { class: 'drawer-does' }, ...property('first', 'What it does'), ...property('second', 'And')), wrong.properties,
  field('Its quirk', quirk), words || '', wrong.quirk, field('Its name', name), wrong.name, comes,
  el('div', { class: 'btnrow' }, save, form.record || form.base || form.first ? el('button', { type: 'button', class: 'act ghost',
    onClick: () => { form = { ...blank(), rarity: form.rarity, fits: form.fits }; redraw(); } }, form.record ? 'Leave it as it was' : 'Start again') : null));
  say();
  return box;
}

/** What a property does, short enough for a list. */
const saysOf = (p) => String(p.says || '').replace(/\{N\}/g, p.bonus ?? p.effects?.[0]?.value ?? '').replace('{Type} ', '')
  .replace(/ (made with this magic weapon|while (you|wearing|holding) .*|, in addition to .*|It has no effect .*)$/, '').replace(/\. It has no effect.*$/, '')
  .replace(/^While (holding this Shield|you hold or wear it),? /, '').replace(/^You (have|gain) (a |an )?/i, '').replace(/^you (have|always) (a |an )?/i, '')
  .replace(/\.$/, '');

export async function keepMade(recipe, id = null) {
  const { books } = read;
  if (id) {
    try {
      const out = await changeThing(id, (now) => moveDrawer(now, { op: 'change', recipe }, books));
      if (!out?.ok) return bad(!out || out.why === 'state' ? LEFT : 'Nothing was changed', 'warn');
      form = { ...blank(), rarity: form.rarity, fits: form.fits };
      return good(`${out.record.thing.name} is changed`);
    } catch (err) { return bad(notSaved(err)); }
  }
  const { item } = makeItem(recipe, books);
  if (!item) return bad('Something about it is not right yet');
  const record = newRecord({ thing: item, made: recipe, campaignId: (await giftCampaign())?.id || null });
  try { await putNew(record); } catch (err) { return notIn(err); }
  form = { ...blank(), rarity: form.rarity, fits: form.fits };
  return good(`${item.name} is in the drawer`);
}

/* ------------------------------------------------------------------ */
/* the panel                                                           */
/* ------------------------------------------------------------------ */

/** Its card, while it waits. */
function waitingCard(record, act, { onShelf, redraw, saveCharacter }) {
  const { thing } = record;
  const { books } = read;
  const heroes = (getState().characters || []).filter((h) => !h._error);
  const quirk = (MAKING.quirks || []).find((q) => q.id === record.made?.quirk?.id)?.words || record.made?.quirk?.words;
  const who = el('select', { 'aria-label': `Give ${thing.name} to`, 'data-give-out': record.id, onChange: (e) => chosen.set(record.id, e.target.value) },
    el('option', { value: '' }, 'Give to ...'),
    ...heroes.map((h) => el('option', { value: h.id, selected: chosen.get(record.id) === h.id }, nameOf(h))),
    el('option', { value: CHEST, selected: chosen.get(record.id) === CHEST }, 'The party chest'));
  const give = (veiled) => async () => {
    if (!who.value) { toast('Choose who gets it first', 'warn'); who.focus(); return; }
    const to = who.value;
    const cover = veiled ? await askCover(thing, books) : null;
    if (veiled && !cover) return;
    act(record.id, () => giveOut(record.id, to, { cover, books, saveCharacter }));
  };
  const button = (words, onClick, more = {}) => el('button', { type: 'button', class: 'act ghost', 'aria-label': `${words}: ${thing.name}`,
    'data-keep': `drawer:${record.id}:${words}`, ...more, onClick }, words);
  return el('li', { class: 'drawer-thing', 'data-thing': record.id },
    el('h4', { tabindex: '-1' }, thing.name), el('p', { class: 'drawer-worth' }, `${worth(thing)}.`), quirk ? el('p', { class: 'muted' }, quirk) : null,
    aboutItem(`drawer:${record.id}`, thing, books, { after: callButtons }),
    el('div', { class: 'loot-give' }, who, button('Give', give(false)), mayVeil(thing) ? button('Give veiled', give(true)) : null),
    el('div', { class: 'btnrow' },
      record.made ? button('Change', () => { intoForm(record.made, record.id); redraw(); document.querySelector('.drawer-make')?.scrollIntoView({ block: 'nearest' }); }) : null,
      button('Put on a shelf', () => onShelf(record.id)),
      button('Throw away', async () => {
        if (await ask(`Throw away ${thing.name}?`, 'It cannot be got back, but out of a daily copy in Settings.', 'Throw it away')) act(record.id, () => throwAway(record.id));
      })));
}

/** Where a thing went, in one line. */
function whereabouts(record) {
  const { heroes, chests, shops } = read;
  const name = (id) => (id === CHEST ? 'the party chest' : nameOf((heroes || []).find((h) => h.id === id) || { name: 'a hero who is gone' }));
  const day = record.day === null ? '' : ` on day ${record.day}`;
  if (record.state === 'given' && record.to === BIN) return 'Thrown away, but it could not be taken off this list. Throw it away again';
  if (record.state === 'given') return record.to === CHEST ? `Put in the party chest${day}` : `Given to ${name(record.to)}${day}`;
  if (record.state === 'shelf') {
    const shop = shops.find((s) => s.id === record.shopId);
    return shop ? `On the shelf of ${shop.name}${day}` : 'Put on the shelf of a shop that is not there now';
  }
  const who = once([...heldBy(record, heroes).map((h) => h.name || 'Unnamed'), ...chestsWith(record, chests).map(() => 'the party chest')]);
  const unread = once(unreadOf(heroes, chests));
  const cannot = unread.length ? `. ${capital(list(unread))} cannot be read just now` : '';
  const has = `${list(who)} ${who.length > 1 ? 'have' : 'has'} "${record.cover?.name || 'its look'}"`;
  if (record.state === 'known') return `Said what it is${day}${who.length ? `. Not told yet: ${has}` : ''}${cannot}`;
  const sold = who.length ? null : soldAs(record, read.sales);
  if (sold) {
    return `Sold as "${record.cover?.name}"${sold.vendor ? ` at ${sold.vendor}` : ''}${sold.day === null ? '' : ` on day ${sold.day}`}${
      sold.price ? ` for ${sold.price}` : ''}${cannot || '. Nobody holds it'}`;
  }
  return `Veiled: ${who.length ? has : cannot ? `"${record.cover?.name}"` : `nobody holds "${record.cover?.name}" any more`}${cannot}`;
}

/** Its row, once it is out. */
function outRow(record, act, { saveCharacter }) {
  const { thing } = record;
  const button = (words, onClick) => el('button', { type: 'button', class: 'act ghost', 'aria-label': `${words}: ${thing.name}`,
    'data-keep': `drawer:${record.id}:${words}`, onClick }, words);
  const veiled = ['veiled', 'known'].includes(record.state);
  return el('li', { class: 'drawer-thing', 'data-thing': record.id }, el('h4', { tabindex: '-1' }, thing.name), el('p', { 'data-where': '' }, `${whereabouts(record)}.`),
    aboutItem(`drawer:${record.id}`, thing, read.books, { after: callButtons }),
    el('div', { class: 'btnrow' },
      veiled ? button('Say what it is', async () => {
        const curse = /\bcurse/i.test(thing.text || entriesNamed(thing.magic || thing.name, read.books?.items || [])[0]?.text || '');
        if (curse && !await ask(`Say that it is ${thing.name}?`, 'This tells all of its words, a curse too.', 'Say what it is')) return;
        act(record.id, () => sayOut(record.id, { saveCharacter }));
      }) : null,
      button('Take it back into the drawer', async () => {
        const words = record.state === 'shelf' ? 'This does not take it off the shelf. The shop still has it, and so has whoever bought it.'
          : 'This does not take it out of anybody\'s pack. It only lies in the drawer again, to be given once more.';
        if (await ask(`Take back ${thing.name}?`, words, 'Take it back')) act(record.id, () => takeBack(record.id));
      }),
      button('Throw away', async () => {
        if (await ask(`Throw away ${thing.name}?`, 'This takes it off your list. What is in a pack or on a shelf stays there.', 'Throw it away')) act(record.id, () => throwAway(record.id));
      })));
}

const broken = (r) => r._error || !r.thing?.name;

/**
 * The whole tab. `onShelf(id)` is what "Put on a shelf" does: the shelf desk
 * is another panel. `draw` paints the World screen again.
 */
export function drawerPanel({ draw, onShelf, saveCharacter }) {
  const page = el('div', { class: 'drawer' });
  const redraw = () => (page.parentNode ? keeping(page.parentNode, draw) : null);
  if (!read) {
    page.append(el('p', { class: 'empty' }, 'The drawer could not be opened. Choose this tab again.'));
    return page;
  }
  // One press at a time, and the same one twice is one press.
  const act = (what, work) => {
    const mine = run(work, what);
    if (!mine) { toast('That is still being saved', 'warn'); return; }
    mine.catch((err) => bad(notSaved(err))).then(async (out) => {
      toast(out.say, out.kind);
      await readDrawer().catch(() => {});
      redraw();
    });
  };
  const { waiting, out } = drawerOf(read.records.filter((r) => !broken(r)), read.campaign);
  const lost = read.records.filter(broken);
  const more = { onShelf, redraw, saveCharacter };
  page.append(makerPanel(act, redraw), el('section', { class: 'panel rivets', 'aria-label': 'In the drawer' },
    el('h3', {}, 'In the drawer'),
    el('p', { class: 'muted' }, 'Only you see these. A player sees one when you hand it over or open it in a shop. Veiled, they get what it looks like, until you say what it is.'),
    waiting.length ? el('ul', { class: 'drawer-list' }, waiting.map((r) => waitingCard(r, act, more))) : el('p', { class: 'empty' }, 'Nothing is in the drawer. Make a thing, and it waits here.'),
    lost.length ? el('ul', { class: 'drawer-list' }, lost.map((r) => el('li', { class: 'drawer-thing' }, el('h4', {}, 'A thing that cannot be read'),
      el('p', {}, `Its file (${r.id}) is damaged. A daily copy can be put back in Settings.`)))) : null,
    out.length ? el('details', { class: 'desk-fold', 'data-keep': 'fold:drawer-out', 'data-opened': 'false' }, el('summary', {}, `Out in the world (${out.length})`),
      el('ul', { class: 'drawer-list' }, out.map((r) => outRow(r, act, more)))) : null));
  return page;
}
