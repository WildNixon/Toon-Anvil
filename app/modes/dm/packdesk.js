/**
 * The heroes' packs in the DM's hand: give a thing or coins, take them away, and
 * change what is there. One window, and every road to it opens this one: the party
 * on the desk, a hero's numbers, Find, Treasure and Trades.
 *
 * What a change does to a hero is core/packhand.js. Here it is asked of the hero
 * as they are stored now, saved, and written in the Story unless the DM says not to.
 */

import { el, getState, selfPainting, sources, toast, watch } from '../../core/store.js';
import { changeRecord, db, notSaved } from '../../core/db.js';
import { logAfter } from '../../core/events.js';
import { derive } from '../../core/derive.js';
import { stampDay } from '../../core/campaign.js';
import { readHeroes } from '../../core/hand.js';
import { canAttune, needsAttunement } from '../../core/items.js';
import { fromCopper } from '../../core/rules2024.js';
import { chargeSpec } from '../../core/charges.js';
import { COINS, countOf } from '../../core/trade.js';
import { isVeiled } from '../../core/veil.js';
import { MOST, chargesOn, editThing, moveCoins, putBack, putThing, takeThing } from '../../core/packhand.js';
import { field, showSheet } from '../../ui/kit.js';
import { isPhone } from '../../ui/layers.js';
import { builder } from '../../ui/trade.js';
import { saveCharacter } from '../../app.js';
import { aboutItem } from '../shop/describe.js';
import { askMade, byName, smithy } from '../shop/magic.js';
import { carry, findInCatalog, loadCatalog } from '../shop/stock.js';
import { dayIsKnown, today } from '../sheet/use.js';
import { callButtons } from './callit.js';
import { askCover, giftCampaign, giveVeiled, mayVeil } from './drawer-panel.js';
import { itemGivenEvent } from './loot.js';
import { openInWorld } from './shared.js';

const heroes = () => (getState().characters || []).filter((h) => h && !h._error);
const nameOf = (h) => h?.name || 'Unnamed';
const plural = (it) => (countOf(it) > 1 ? `${it.name} x${countOf(it)}` : it.name);

const WHY = { gone: 'It is not in the pack any more, so nothing changed.', name: 'It needs a name.', poor: 'They do not have that much coin.',
  count: 'Write a whole number, 1 or more.', charges: 'It does not hold that many charges.' };

let books = null;
let inStory = true;          // for as long as this page is open

/** One change, asked of the hero as they are stored now. What came of it, or null when nothing did; that has been said. */
async function change(id, turn) {
  let out = null;
  try {
    await changeRecord('characters', { id }, (c) => { out = turn(c); return out.hero; }, { read: async () => {
      const now = await db.get('characters', id);
      if (!now || now._error) throw new Error('That hero is not here any more.');
      return now;
    } });
    await readHeroes();
  } catch (err) { toast(notSaved(err), 'bad'); return null; }
  if (!out.done) { toast(WHY[out.why] || 'Nothing changed.', 'warn'); return null; }
  return out;
}

/** And the Story says so. A line that is lost does not undo the change, and the next press does not wait for it. */
async function tell(line) {
  if (!inStory) return;
  const camp = await giftCampaign();
  const { type, payload, characterId } = line(camp);
  await logAfter(type, payload, { characterId, campaignId: camp?.id });
}
const tellGiven = (id, words) => tell((camp) => itemGivenEvent(id, [words], camp));
const tellLost = (id, words) => tell((camp) => ({ type: 'item_lost', characterId: id, payload: stampDay({ item: words, by: 'dm' }, camp) }));

/* ---------- give ---------- */

/** What was typed, as a thing for a pack: { thing }, { plain } when no book has it, or null when a question was called off. */
async function thingNamed(typed) {
  books = await smithy();
  const listed = findInCatalog(await loadCatalog({ unpriced: true }), typed);
  const known = listed ? null : byName(typed, books);
  if (!listed && !known) return { plain: carry({ name: typed }) };
  const thing = known?.item || await askMade(carry(listed || { ...known.entry, kind: 'magic' }), books);
  return thing && { thing };
}

function giveForm(S) {
  const hero = heroes().find((h) => h.id === S.id);
  const name = el('input', { type: 'text', autocomplete: 'off', maxlength: '120', placeholder: 'Rope, Longsword +1, a silver key', 'data-keep': 'packdesk:name',
    // A redraw puts the words back, and that is no typing.
    onInput: () => { if (S.plain && name.value.trim() !== S.plain.name) { S.plain = null; S.host.paint(); } } });
  name.setAttribute('list', 'pack-names');
  const many = el('input', { type: 'number', min: '1', max: String(MOST), step: '1', inputmode: 'numeric', value: '1', 'data-keep': 'packdesk:many' });
  const done = () => { S.plain = null; S.clear('packdesk:name', 'packdesk:many'); };
  const put = async (thing) => {
    const n = Number(many.value);
    const out = await change(S.id, (c) => putThing(c, thing, n));
    if (!out) return;
    const words = plural({ ...thing, qty: n });
    done();
    toast(`${words} to ${nameOf(hero)}`, 'ok');
    tellGiven(S.id, words);
  };
  const press = (veiled) => S.once(async () => {
    const typed = name.value.trim();
    if (!typed) { toast('Write what it is first', 'warn'); name.focus(); return; }
    const found = await thingNamed(typed);
    if (!found) return;
    if (!veiled) {
      // A name no book has may be a slip of the keys, so it is asked about and not guessed.
      if (found.plain) { S.plain = found.plain; S.host.paint(); } else await put(found.thing);
      return;
    }
    if (!found.thing || !mayVeil(found.thing)) { toast(`There is nothing to keep back about ${(found.thing || found.plain).name}: it is a plain thing`, 'warn'); return; }
    if (Number(many.value) !== 1) { toast('A veiled thing is given one at a time', 'warn'); return; }
    const cover = await askCover(found.thing, books);
    if (!cover) return;
    const out = await giveVeiled(found.thing, S.id, { cover, books, saveCharacter });
    if (out.ok) done();
    toast(out.say, out.kind);
  });
  name.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); press(false); } });
  return el('section', { class: 'pd-give', 'aria-label': 'Give a thing' }, el('h4', {}, 'Give a thing'),
    el('div', { class: 'pd-line' }, field('What', name), field('How many', many),
      el('button', { type: 'button', class: 'act', 'data-keep': 'packdesk:give', onClick: () => press(false) }, 'Give'),
      el('button', { type: 'button', class: 'act ghost', 'data-keep': 'packdesk:veil', title: 'They get what it looks like, and nobody is told what it is', onClick: () => press(true) }, 'Give veiled')),
    S.plain ? el('div', { class: 'pd-ask', role: 'status' }, el('p', {}, `No book has "${S.plain.name}". Give it as a plain thing? You can write what it is afterwards.`),
      el('button', { type: 'button', class: 'act small', 'data-keep': 'packdesk:plain', onClick: () => S.once(() => put(S.plain)) }, 'Give it as it is')) : null);
}

function coinForm(S, hero) {
  const fields = COINS.map((c) => [c, el('input', { type: 'number', min: '0', step: '1', inputmode: 'numeric', placeholder: '0', 'data-keep': `packdesk:coin:${c}`, 'aria-label': `${c.toUpperCase()} to give or take` })]);
  const press = (out) => S.once(async () => {
    const coins = Object.fromEntries(fields.map(([c, f]) => [c, Number(f.value) || 0]));
    const did = await change(S.id, (c) => moveCoins(c, coins, out));
    if (!did) return;
    S.clear(...COINS.map((c) => `packdesk:coin:${c}`));
    toast(out ? `${fromCopper(-did.cp)} taken from ${nameOf(hero)}` : `${fromCopper(did.cp)} to ${nameOf(hero)}`, 'ok');
    tell((camp) => ({ type: 'gold_change', characterId: S.id, payload: stampDay({ delta: did.cp, by: 'dm' }, camp) }));
  });
  return el('section', { class: 'pd-coins', 'aria-label': 'Coins' }, el('h4', {}, 'Coins'),
    el('div', { class: 'pd-line' }, el('div', { class: 'trade-coins' }, fields.map(([c, f]) => el('label', {}, el('span', {}, `${c.toUpperCase()} (${hero.currency?.[c] || 0})`), f))),
      el('button', { type: 'button', class: 'act', 'data-keep': 'packdesk:coins:give', onClick: () => press(false) }, 'Give coins'),
      el('button', { type: 'button', class: 'act ghost', 'data-keep': 'packdesk:coins:take', onClick: () => press(true) }, 'Take coins')));
}

/* ---------- what is there ---------- */

/** Everything about one thing that can be changed, saved together. Only what the DM changed is sent, so a potion drunk meanwhile stays drunk. */
function changeFold(S, hero, it) {
  const key = `packdesk:${hero.id}:${it.id}`;
  const box = (what, on) => el('input', { type: 'checkbox', checked: Boolean(on), 'data-keep': `${key}:${what}` });
  const name = el('input', { type: 'text', maxlength: '120', value: it.name || '', 'data-keep': `${key}:name` });
  const qty = el('input', { type: 'number', min: '1', max: String(MOST), step: '1', inputmode: 'numeric', value: String(countOf(it)), 'data-keep': `${key}:qty` });
  const text = el('textarea', { rows: '3', maxlength: '4000', placeholder: 'The player reads this. Left empty, they read what the book says.', 'data-keep': `${key}:text` }, it.text || '');
  const worn = box('worn', it.equipped);
  const tuned = needsAttunement(it) || it.attuned ? box('tuned', it.attuned) : null;
  // Charges stand on a day, and the campaign may not have said yet which it is.
  const at = chargeSpec(it) && today(hero);
  if (chargeSpec(it) && !at) S.day ||= dayIsKnown().then((sure) => { if (sure) S.host.paint(); });
  const has = at && chargesOn(it, at.day);
  const left = has ? el('input', { type: 'number', min: '0', max: String(has.max), step: '1', inputmode: 'numeric', value: String(has.left), 'data-keep': `${key}:left` }) : null;
  const save = () => S.once(async () => {
    const to = {};
    if (name.value.trim() !== (it.name || '')) to.name = name.value;
    if (Number(qty.value) !== countOf(it)) to.qty = Number(qty.value);
    if (text.value.trim() !== (it.text || '').trim()) to.text = text.value;
    if (worn.checked !== Boolean(it.equipped)) to.equipped = worn.checked;
    if (tuned && tuned.checked !== Boolean(it.attuned)) to.attuned = tuned.checked;
    if (left && Number(left.value) !== has.left) {
      if (!await dayIsKnown({ now: true })) return;
      to.charges = { left: left.value === '' ? NaN : Number(left.value), ...today(hero) };
    }
    if (!Object.keys(to).length) { toast('Nothing was changed yet', 'warn'); return; }
    const inBook = to.name !== undefined && Boolean(findInCatalog(await loadCatalog({ unpriced: true }), it.name));
    // The DM may, whatever the number is. They are told, as the sheet tells the player.
    const may = to.attuned ? canAttune(hero, it, derive(hero, sources())) : { ok: true };
    const out = await change(hero.id, (c) => editThing(c, it.id, to, { inBook }));
    if (!out) return;
    toast(may.ok ? `${out.it.name} is changed` : `${out.it.name} is attuned all the same. ${may.says}`, may.ok ? 'ok' : 'warn');
  });
  return el('details', { class: 'more pd-change', 'data-keep': key, 'data-opened': 'false' }, el('summary', {}, 'Change', el('span', { class: 'vh' }, `: ${it.name}`)),
    el('div', { class: 'pd-form' }, el('div', { class: 'pd-line' }, field(isVeiled(it) ? 'What it looks like' : 'Name', name), field('How many', qty), left ? field(`Charges left, of ${has.max}`, left) : null),
      field('What it is, in your words', text),
      el('div', { class: 'pd-line' }, el('label', { class: 'pd-tick' }, worn, ' In use'), tuned ? el('label', { class: 'pd-tick' }, tuned, ' Attuned') : null,
        el('button', { type: 'button', class: 'act small', 'data-keep': `${key}:save`, onClick: save }, 'Save'))));
}

function thingRow(S, hero, it) {
  const n = countOf(it);
  const take = (many) => S.once(async () => {
    const out = await change(hero.id, (c) => takeThing(c, it.id, many));
    if (!out) return;
    S.taken.unshift({ id: hero.id, took: out.took });
    S.host.paint();
    toast(`${plural(out.took)} taken from ${nameOf(hero)}`, 'ok');
    tellLost(hero.id, plural(out.took));
  });
  const marks = [it.equipped && 'In use', it.attuned && 'Attuned', it.rarity, isVeiled(it) && 'Veiled'].filter(Boolean);
  const button = (words, name, many) => el('button', { type: 'button', class: 'act ghost small', 'aria-label': name, 'data-keep': `packdesk:take:${it.id}:${many ?? 'all'}`, onClick: () => take(many) }, words);
  return el('li', { 'data-thing': it.id }, el('div', { class: 'pd-thing' },
    el('div', { class: 'pd-name' }, el('strong', {}, it.name, n > 1 ? ` x${n}` : ''), marks.length ? el('small', {}, marks.join(', ')) : null),
    n > 1 ? button('Take one', `Take one ${it.name}`, 1) : null, button(n > 1 ? 'Take all' : 'Take away', n > 1 ? `Take all ${it.name}` : `Take ${it.name} away`, null)),
  el('div', { class: 'pd-folds' }, changeFold(S, hero, it), aboutItem(`packdesk:about:${hero.id}:${it.id}`, it, books, { after: callButtons })));
}

/** What was taken while this window is open, with the way back. */
function takenLine(S) {
  const [last] = S.taken.filter((t) => t.id === S.id);
  if (!last) return null;
  return el('div', { class: 'pd-ask', role: 'status' }, el('p', {}, `You took ${plural(last.took)}.`), el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'packdesk:back', onClick: () => S.once(async () => {
    const out = await change(last.id, (c) => putBack(c, last.took));
    if (!out) return;
    S.taken = S.taken.filter((t) => t !== last);
    S.host.paint();
    toast(`${plural(last.took)} is back`, 'ok');
    tellGiven(last.id, plural(last.took));
  }) }, 'Put it back'));
}

/* ---------- the window ---------- */

function inside(S, close) {
  const all = heroes();
  const hero = all.find((h) => h.id === S.id);
  const who = el('div', { class: 'pd-who', role: 'group', 'aria-label': 'Whose pack' }, all.map((h) => el('button', { type: 'button', class: `act small${h.id === S.id ? '' : ' ghost'}`, 'aria-pressed': String(h.id === S.id),
    'data-keep': `packdesk:who:${h.id}`, onClick: () => { S.id = h.id; S.plain = null; S.host.paint(); } }, nameOf(h))));
  if (!hero) return [who, el('p', { role: 'status' }, all.length ? 'That hero is not here any more. Choose another.' : 'There is no hero here yet.')];
  const d = derive(hero, sources());
  const things = (hero.inventory || []).filter((i) => i?.id && i.name);
  const away = (words, go) => el('button', { type: 'button', class: 'act ghost small', onClick: () => { close(null); go(); } }, words);
  const story = el('input', { type: 'checkbox', checked: inStory, 'data-keep': 'packdesk:story', onChange: () => { inStory = story.checked; } });
  return [all.length > 1 ? who : null,
    el('p', { class: 'pd-sum' }, el('strong', {}, nameOf(hero)), ` has ${fromCopper(d.copper)}, carries ${d.carried} of ${d.capacity} lb and is attuned to ${d.attuned} of ${d.attunementLimit}.`),
    giveForm(S), coinForm(S, hero),
    el('section', { class: 'pd-has', 'aria-label': `What ${nameOf(hero)} carries` }, el('h4', {}, `What ${nameOf(hero)} carries`), takenLine(S),
      things.length ? el('ul', {}, things.map((it) => thingRow(S, hero, it))) : el('p', { class: 'muted' }, 'Nothing carried.')),
    el('label', { class: 'pd-tick' }, story, ' Write in the Story what I give and take'),
    el('p', { class: 'fine' }, 'The player has every change at once, and is shown a new thing. What you take is not announced to them, but they can read the Story.'),
    el('div', { class: 'btnrow' }, all.length > 1 ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'packdesk:move', onClick: () => builder({ from: S.id }) }, 'Hand on to another hero') : null,
      away('Roll treasure', () => openInWorld('loot', {})), away('Make a thing in the drawer', () => openInWorld('drawer', {})))];
}

/** Open the packs at one hero, or at the first. Shut again, it resolves. */
export async function openPack(id = null) {
  const S = { id: id || heroes()[0]?.id || null, plain: null, taken: [], busy: false, host: null };
  // A second press while the first is on its way would give a thing twice.
  S.once = async (work) => {
    if (S.busy) { toast('The change before this one is still being saved. Press again in a moment.', 'warn'); return; }
    S.busy = true;
    try { await work(); } catch (err) { toast(notSaved(err), 'bad'); } finally { S.busy = false; }
  };
  // The fields may have been drawn again while it was saved, so they are looked for.
  S.clear = (...keeps) => { for (const f of S.host.querySelectorAll('[data-keep]')) if (keeps.includes(f.dataset.keep)) f.value = f.defaultValue; S.host.paint(); };
  const names = el('datalist', { id: 'pack-names' });
  loadCatalog({ unpriced: true }).then((all) => names.append(...[...new Set(all.map((i) => i.name))].sort().map((value) => el('option', { value }))), () => {});
  if (!books) smithy().then((b) => { books = b; S.host?.paint(); }, () => {});
  const off = watch('characters', () => { if (S.host?.isConnected) S.host.paint(); });
  try {
    const shown = showSheet("The heroes' packs", (close) => {
      S.host = selfPainting('data-packdesk', () => inside(S, close), { class: 'packdesk' });
      return [names, S.host];
    });
    // The button at the foot has the focus of a sheet, and this one is long: it opens at its top, ready to type.
    if (!isPhone()) S.host.querySelector('[data-keep="packdesk:name"]')?.focus({ preventScroll: true });
    S.host.closest('.action-sheet').scrollTop = 0;
    await shown;
  } finally { off(); }
}
