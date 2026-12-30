/**
 * The Pack on a phone: what is carried, one line a thing, and a sheet for each that
 * says what it would do now and gives its likeliest use as the big button.
 *
 * sheet.js hands over what a press does (`parts.bag`), sheet/use.js draws how a thing is
 * used, and ui/trade.js gives and keeps trades. Here it is only put in its place.
 */

import { cap, el, getState, sign, sources } from '../../core/store.js';
import { average, parse } from '../../core/dice.js';
import { chargeSpec, consumable } from '../../core/charges.js';
import { derive } from '../../core/derive.js';
import { itemKind } from '../../core/itemkind.js';
import { canAttune, countedWords, needsAttunement } from '../../core/items.js';
import * as session from '../../core/session.js';
import { CHEST, countOf } from '../../core/trade.js';
import { isVeiled } from '../../core/veil.js';
import { go, saveCharacter } from '../../app.js';
import { itemArt, scene } from '../../ui/art.js';
import { frame, openPage, pageOf, pageTop, sheetToo, switcher } from '../../ui/frame.js';
import { builder, partners, tradeLine, tradesOf } from '../../ui/trade.js';
import { armed, rollModeBar } from '../sheet/rollmode.js';
import { useRow } from '../sheet/use.js';
import { grownLines, wearRow, wearWords } from '../sheet/marks.js';
import { aboutItem } from '../shop/describe.js';
import { unmade } from '../shop/magic.js';
import { fewWords, ownSheet, packTop } from '../shop/phone.js';

let show = 'all';
const SHOWN = {
  all: ['All', () => true, 'Nothing carried. Visit the Market.'],
  worn: ['Worn', (it) => it.equipped || it.attuned, 'Nothing worn, in hand or attuned.'],
  use: ['To use', (it) => chargeSpec(it) || consumable(it), 'Nothing here is used up, or used from a charge.'],
};

const openPurse = (redraw) => async () => (await import('../shop/shop.js')).purseSheet(redraw);

/* ---------- one thing ---------- */

const ON_THE_BODY = ['armor-heavy', 'armor-medium', 'armor-light', 'cloak', 'clothes', 'amulet', 'ring', 'pack'];
const isWorn = (it) => ON_THE_BODY.includes(itemKind(it));
/** What its picture cannot tell either: a grey band may be a ring, or a hoop. */
const isEither = (it) => itemKind(it) === 'trinket';
const marks = (it) => [it.equipped && (isEither(it) ? 'In use' : isWorn(it) ? 'Worn' : 'In hand'), it.attuned && 'Attuned'].filter(Boolean);

/** What it counts for, where that needs saying: "counted" is what anybody expects. */
const counts = (it, d) => { const said = countedWords({ inventory: d.inventory }, d.itemEffects)[it.id]; return said && said !== 'counted' ? said : ''; };

/** How the thing is used, as sheet/use.js has it, without its buttons: they are in the sheet. */
function charges(it, d, redraw) {
  const row = useRow(it, d, redraw);
  row?.querySelectorAll('button').forEach((b) => b.remove());
  return row;
}

const line = ({ d, bag, redraw }, it, open) => {
  const n = countOf(it);
  const left = charges(it, d, redraw);
  return el('li', {}, el('button', { type: 'button', class: `f-row p-thing${it.equipped ? ' is-on' : ''}`, 'data-thing': it.id, 'data-keep': `thing:${it.id}`, 'aria-haspopup': 'dialog', onClick: () => open(it) },
    itemArt(it), el('span', { class: 'f-row-words' }, el('strong', {}, it.name, n > 1 ? ` \u00d7${n}` : ''),
      left, left?.textContent && !left.hidden ? null : el('small', { class: 'p-few' }, counts(it, d) || fewWords(it, bag.books())), wearWords(it)),
    el('span', { class: 'p-marks' }, marks(it).map((m) => el('span', { class: 'f-tag' }, m)))));
};

/** The numbers with this thing the other way round: taken up, or put away. */
function otherWay(it) {
  const { character } = getState();
  return derive({ ...character, inventory: character.inventory.map((x) => (x.id === it.id ? { ...x, equipped: !x.equipped } : x)) }, sources());
}

/** What it would do right now, in lines. Of a thing nobody has named, only what is seen. */
function rightNow(it, d) {
  const out = [];
  const { heal, harm } = consumable(it) || {};
  if (heal) {
    const { dice, flat } = parse(heal);
    const [low, high] = [dice.reduce((s, g) => s + g.n, flat), dice.reduce((s, g) => s + g.n * g.sides, flat)];
    const { current, max } = d.hp;
    out.push([el('strong', {}, `Heals ${low} to ${high}`), `, about ${Math.round(average(heal))}. You are at ${current} of ${max}${current >= max ? ', so it would be wasted on you now' : ''}.`]);
  }
  if (harm) out.push([el('strong', {}, `It harms you: ${harm}`), '.']);
  if (!isVeiled(it)) {
    const other = otherWay(it);
    const [on, off] = it.equipped ? [d, other] : [other, d];
    if (on.ac !== off.ac) out.push(it.equipped ? `Armor Class ${on.ac} with it, ${off.ac} without.` : `Armor Class ${off.ac} now, ${on.ac} with it.`);
    const atk = on.attacks.find((a) => a.name === it.name && a.kind !== 'unarmed');
    if (atk) out.push(`${it.equipped ? '' : 'In hand: '}${sign(atk.attackBonus)} to hit, ${atk.damage}${atk.damageBonus ? sign(atk.damageBonus) : ''} ${atk.damageTypes.join(' or ')}.`);
    if (needsAttunement(it) && !it.attuned) {
      const may = canAttune(getState().character, it, d);
      out.push(may.ok ? `It wants attunement. You are attuned to ${d.attuned} of ${d.attunementLimit}.` : may.says);
    }
  }
  const said = counts(it, d);
  // That it waits for attunement has just been said.
  if (said && !/^Attune/.test(said)) out.push(`${said}.`);
  return out;
}

/** Up it goes, or away. The same as the "Equipped" box of a wide screen. */
async function wear(it, redraw) {
  await saveCharacter((c) => {
    const mine = (c.inventory || []).find((x) => x.id === it.id);
    if (mine) mine.equipped = !it.equipped;
    return c;
  }).catch((err) => { if (!err.told) throw err; });
  redraw();
}

function thingSheet(parts, thing) {
  const { redraw } = parts;
  return ownSheet(thing.name, (done) => {
    // As it is now: it may have been used, given away or named since.
    const { derived: d, characterId } = getState();
    const { bag } = parts;
    const it = d?.inventory.find((x) => x.id === thing.id);
    if (!it) return el('p', { role: 'status' }, 'It is not in your pack any more.');
    const books = bag.books();
    const n = countOf(it);
    // What a press does may ask something in a sheet of its own, and says how it went over the screen.
    const press = (words, name, run, more = {}) => el('button', { type: 'button', class: 'act ghost', 'aria-label': name, ...more, onClick: () => { done(true); run(); } }, words);
    const use = useRow(it, d, redraw);
    const [drink, pour] = use ? [...use.querySelectorAll('button')] : [];
    for (const b of [drink, pour]) b?.addEventListener('click', () => done(true));
    if (drink && n > 1 && consumable(it)) drink.textContent += ' one';
    if (pour) pour.textContent = 'Somebody else drinks it';
    const could = books && unmade(it, books);
    const attunes = needsAttunement(it) || it.attuned;
    const gear = isWorn(it);
    const likely = [
      could && press(could.bases.length > 1 || could.entries.length > 1 ? `Which ${could.what}?` : `Use as ${could.what === 'weapon' ? 'a weapon' : 'armour'}`, null, () => bag.sayWhich(it)),
      attunes && !it.attuned && press('Attune', null, () => bag.attune(it), { 'aria-pressed': 'false' }),
      drink,
      // Nobody goes about with a potion in hand; one that is can be put away.
      (it.equipped || !consumable(it)) && press(it.equipped ? (gear ? 'Take it off' : 'Put it away') : gear ? 'Put it on' : isEither(it) ? 'Wear or hold it' : 'Hold it', `${it.name} equipped`, () => wear(it, redraw), { 'aria-pressed': String(Boolean(it.equipped)) }),
      it.attuned && press('End attunement', null, () => bag.attune(it), { 'aria-pressed': 'true' }),
      pour,
    ].filter(Boolean);
    const big = likely.find((b) => !b.disabled) || likely[0];
    if (big) big.className = 'act sheet-act f-main';
    const rest = likely.filter((b) => b !== big);
    rest.forEach((b) => { b.className = 'act ghost'; });
    use?.querySelectorAll('button').forEach((b) => b.remove());
    const off = session.isOpen() && session.trading() === 'off';
    const others = partners(characterId).filter(([id]) => id !== CHEST);
    return [
      n > 1 || marks(it).length ? el('p', { class: 'p-says' }, [n > 1 ? `You have ${n}` : '', ...marks(it)].filter(Boolean).join('. '), '.') : null,
      rightNow(it, d).map((words) => el('p', { class: 'f-now' }, words)),
      wearWords(it), ...grownLines(it),
      use?.textContent && !use.hidden && !consumable(it) ? use : null,
      big || null,
      rest.length ? el('div', { class: 'btnrow p-more' }, rest) : null,
      wearRow(it, redraw),
      el('div', { class: 'btnrow p-away' },
        others.length && !off ? press('Give', `Give ${it.name}`, () => builder({ from: characterId, to: others.length === 1 ? others[0][0] : null, thing: it.id })) : null,
        off ? null : press('To the chest', `${it.name} to the party chest`, () => builder({ from: characterId, to: CHEST, thing: it.id })),
        press(n > 1 ? 'Drop one' : 'Drop', `Drop ${it.name}`, () => bag.drop(it))),
      off ? el('p', { class: 'fine' }, 'The DM has trading switched off.') : null,
      consumable(it)?.heal ? null : el('p', {}, fewWords(it, books)),
      aboutItem(`pack:${it.id}`, it, books, { onNote: (words) => bag.note(it, words) })];
  });
}

/* ---------- the rows ---------- */

const number = (label, is) => el('div', {}, el('dt', {}, label), el('dd', {}, is));

function hub(parts) {
  const { d, character, redraw, bag, missing, due, focusLine } = parts;
  const things = d.inventory;
  const [, fits, none] = SHOWN[show];
  const rows = things.filter(fits);
  const open = (it) => thingSheet(parts, it);
  const trades = () => openPage('pack', 'trades', redraw);
  const box = frame('pack', { label: 'Pack', top: packTop(d.copper, openPurse(redraw)),
    look: [missing(character, d), due(character) ? focusLine(d) : null,
      rows.length ? el('ul', { class: 'f-rows' }, rows.map((it) => line(parts, it, open)))
        : el('div', { class: 'p-none' }, things.length ? null : scene('empty', 'empty-pack'), el('p', {}, none)),
      show === 'all' ? bag.find() : null],
    say: tradeLine(character.id, trades),
    foot: [switcher('What is shown', Object.entries(SHOWN).map(([id, [words]]) => [id, words]), show, (id) => { show = id; redraw(); }),
      el('button', { type: 'button', class: 'f-quiet p-give', 'data-door': 'trades', 'data-keep': 'door:trades', onClick: trades }, 'Give or trade')] });
  const over = d.attuned - d.attunementLimit;
  const heavy = d.encumbrance && d.encumbrance !== 'unencumbered';
  box.querySelector('.f-top').after(el('dl', { class: 'p-numbers' },
    number(heavy ? cap(d.encumbrance) : 'Carrying', `${d.carried} of ${d.capacity} lb`), number('Attuned', `${d.attuned} of ${d.attunementLimit}`), number('Things', String(things.length))));
  if (over > 0) box.querySelector('.p-numbers').after(el('p', { class: 'fine p-over' }, `You are attuned to ${d.attuned}. ${over === 1 ? 'One' : over} more than this table allows. Nothing is taken off.`));
  box.querySelector('.p-numbers > div').classList.toggle('is-heavy', Boolean(heavy));
  // Armed is armed wherever you are: advantage nobody can see is a wrong roll.
  if (armed()) box.querySelector('.p-numbers').after(el('div', { class: 'h-mode p-mode' }, rollModeBar()));
  // The books say what each thing is, and what a magic one is made on.
  if (!bag.books() && things.length) bag.readBooks().then((b) => { if (b && box.isConnected) redraw(); });
  return box;
}

const tradePage = ({ character, redraw }) => frame('trades', { label: 'Give or trade', at: 'pack:trades', top: pageTop('pack', 'Pack', 'Give or trade', redraw),
  look: [el('p', { class: 'fine f-lead' }, 'Hand something to another hero, ask for something back, or put it in the chest you all share.'), tradesOf(character.id)] });

/** Nobody's pack to look into. `more` is what can be done about it. */
const nobody = (words, ...more) => frame('pack', { label: 'Pack', top: packTop(null), look: el('div', { class: 'p-none' }, scene('empty', 'no-hero'), el('p', {}, words), more) });
export const noHero = () => nobody('No character selected. Build one first.', el('button', { type: 'button', class: 'act f-main', onClick: () => go('build') }, 'Go to Build'));

export function packPhone(parts) {
  // Somebody else's hero may be looked at, and nobody goes through their pack from here.
  if (!parts.d) return nobody('No hero of yours is in hand.');
  queueMicrotask(sheetToo);
  return pageOf('pack') === 'trades' ? tradePage(parts) : hub(parts);
}
