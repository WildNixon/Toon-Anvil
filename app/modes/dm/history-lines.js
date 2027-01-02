/**
 * THE HISTORY, TAKEN IN HAND: three parts of the panel in worldhistory.js.
 *
 * A LINE, OPENED. A battle is told in a few sentences, with whoever led in it. A
 * building shows the town it stands in. Either can be saved, a hidden page that is
 * the DM's own from then on: saving it again writes nothing over it.
 *
 * IT NEVER HAPPENED, IT HAPPENED. The DM strikes a line, or states a war, and the
 * years after are worked again. What was ruled is a list, and each can be taken
 * back. One that no longer fits the regions says so and why, and stays on the list.
 *
 * WHAT IS LEFT OVER: lines that were kept and are not in the history any more. They
 * are marked here and not changed.
 *
 * `hand` is what the panel gives: { campaign, made, view, button, busy, rule }.
 * `rule(change, fresh)` works the years with `change` made to the list of rulings.
 */

import { el, plainLinks, toast } from '../../core/store.js';
import { buildingIn, didOf, placeIn, saveBattle, savePlace, townWords } from '../../core/history-use.js';
import { newId } from '../../core/pages.js';
import { lineOf } from '../../core/timeline.js';
import { canStrike, goneFrom, MOST_RULED, ruledOf, yearOf } from '../../core/world-history.js';
import { once } from './days.js';
import { didRow } from './region-history.js';
import { bookLink } from './shared.js';

const WORKED = 900;          // the years that are always worked: LEAST_WORKED in tools/world_history.py
const MOST = 12;             // kept lines that are gone, at first sight
const INVENTED = 'Everything inside the town is invented by rule.';
const list = (v) => (Array.isArray(v) ? v : []);
const regionOf = (campaign, id) => list(campaign.regions).find((r) => r?.id === id) || null;
const factionOf = (campaign, id) => list(campaign.factions).find((f) => f?.id === id) || null;
/** Who an id is: a faction, or a region that nobody holds. */
const whoIs = (campaign, id) => factionOf(campaign, id)?.name || (regionOf(campaign, id) ? `the people of ${regionOf(campaign, id).name || 'No name'}` : 'somebody who is gone');
/** The campaign's year of the engine's. */
const yearAt = (made) => (at) => made.ends - Math.max(WORKED, made.years) + at;

/* ---- a line, opened ---- */

const saved = new Map();     // a line of one history -> the page it became, in this window
const led = new Map();       // the same with a side -> who led it, as the DM typed it
const mark = (hand, id) => [hand.campaign.id, hand.made.seed, id].join('|');

const opens = (e, made) => Boolean(e.told?.length || (buildingIn(e) && made.towns?.[e.subject]) || canStrike(e, made));

/** The button of a line that opens it, or null where there is nothing in it. */
export function openButton(hand, e, id) {
  const { made, view, button } = hand;
  if (!opens(e, made)) return null;
  const open = view.at === id;
  return button(`open:${id}`, [open ? 'Close' : 'Open', el('span', { 'aria-hidden': 'true' }, open ? '\u00a0\u25b4' : '\u00a0\u25be')], () => { view.at = open ? null : id; hand.redraw(); },
    { 'aria-expanded': String(open), 'aria-label': `${open ? 'Close' : 'Open'}: year ${yearOf(e, made)}, ${e.line.slice(0, 60)}` });
}

/** Save what is open as a page, once. The button stays, for a page can be taken away again, and it writes over nothing. */
const saveButton = (hand, id, words, work) => el('div', { class: 'world-land-line' }, hand.button(`save:${id}`, words, () => once(`worldhistory:save:${id}`, async () => {
    const { page, was } = await work();
    saved.set(mark(hand, id), page.id);
    toast(was ? `"${page.name}" was there already. Nothing was written over it` : `"${page.name}" is in your World book, hidden from players`, was ? 'warn' : 'ok');
  })), saved.has(mark(hand, id)) ? bookLink('pages', saved.get(mark(hand, id)), 'Open it in the World book') : null);

function battle(hand, e, id) {
  const { campaign, made } = hand;
  const region = regionOf(campaign, e.subject);
  // Who held it in the land this was worked from, whoever holds it by now.
  const sides = [e.other, list(made.sent?.places).find((p) => p.id === e.subject)?.power || e.subject];
  const field = (who, i) => el('label', { class: 'world-history-field' }, el('span', { class: 'fine' }, `Who led ${whoIs(campaign, who)}?`),
    el('input', { type: 'text', maxlength: '80', value: led.get(mark(hand, `${id}:${i}`)) || '', 'data-keep': `worldhistory:led:${id}:${i}`, placeholder: 'Left empty: nobody is named', onInput: (ev) => led.set(mark(hand, `${id}:${i}`), ev.target.value) }));
  const words = () => [`Year ${yearOf(e, made)}. ${e.line}`, sides.map((who, i) => [led.get(mark(hand, `${id}:${i}`))?.trim(), who]).filter(([name]) => name)
    .map(([name, who]) => `${name} led ${whoIs(campaign, who)}.`).join(' '), e.told.join(' ')].filter(Boolean);
  return [el('p', { class: 'world-history-told' }, e.told.join(' ')), el('div', { class: 'world-history-ask' }, sides.map(field)),
    saveButton(hand, id, 'Save the battle as a page', () => saveBattle(campaign, made, e, { name: `The battle of ${region?.name || 'No name'}, year ${yearOf(e, made)}`, regionId: region?.id, words: words() }))];
}

function town(hand, e, id) {
  const { campaign, made } = hand;
  const region = regionOf(campaign, e.subject);
  if (!region) return [];
  const its = made.towns[e.subject];
  const place = placeIn(e, its, region);
  const says = townWords(its, yearAt(made));
  return [el('p', { class: 'fine' }, `The chief town of ${region.name || 'No name'} in year ${made.ends}. ${says.join(' ')}`), el('p', { class: 'muted fine' }, INVENTED),
    saveButton(hand, id, place.what === 'town' ? 'Save the town as a place' : 'Save the ruin as a place', () => savePlace(campaign, made, region, place,
      [`Year ${yearOf(e, made)}. ${e.line}`, `The town around it: ${says.join(' ')}`, INVENTED]))];
}

/** What stands under an open line. */
export function opened(hand, e, id) {
  const { made, view, button, busy } = hand;
  if (view.at !== id || !opens(e, made)) return null;
  return el('div', { class: 'world-history-open', role: 'group', 'aria-label': e.line.slice(0, 60) },
    e.told?.length ? battle(hand, e, id) : buildingIn(e) && made.towns?.[e.subject] ? town(hand, e, id) : null,
    canStrike(e, made) ? el('div', { class: 'world-land-line' }, button(`strike:${id}`, 'It never happened', () => {
      const ruling = { id: newId('ru'), do: 'strike', at: e.at, kind: e.kind, subject: e.subject, other: e.other, line: e.line.slice(0, 300) };
      hand.rule((all) => [...all, ruling], ruling.id);
    }, { off: busy }), el('span', { class: 'muted fine' }, e.kind === 'war' ? 'The war goes, with its battles and its peace, and the years after are worked again.' : 'The years after are worked again.')) : null);
}

/* ---- what the DM ruled ---- */

function ruledRow(hand, r) {
  const { campaign, made, button, busy } = hand;
  const got = list(made.ruled).find((x) => x.id === r.id);
  // The same year of the engine is another one in a shorter history, and may lie after its end.
  const year = r.do === 'state' ? made.ends - r.ago : r.at <= Math.max(WORKED, made.years) ? yearAt(made)(r.at) : null;
  const words = r.do === 'strike' ? `It never happened: ${r.line || r.kind}` : `It happened: war between ${whoIs(campaign, r.subject)} and ${whoIs(campaign, r.other)}.`;
  return el('li', { 'data-ruling': r.id }, el('span', { class: 'timeline-when' }, year === null ? '' : `Year ${year}`),
    el('span', { class: 'grow' }, words, got && !got.fits ? el('span', { class: 'warn fine' }, ` It no longer fits, so it does nothing now. ${got.why}`) : null),
    button(`lift:${r.id}`, 'Take back', () => hand.rule((all) => all.filter((x) => x.id !== r.id)), { off: busy, 'aria-label': `Take back: ${words.slice(0, 80)}` }));
}

function stateForm(hand, sides) {
  const { made, button, busy } = hand;
  const who = (key, label) => el('select', { 'data-keep': `worldhistory:state:${key}`, 'aria-label': label }, el('option', { value: '' }, 'Choose who'), sides.map((s) => el('option', { value: s.id }, s.name)));
  const [one, two] = [who('one', 'Who was at war'), who('two', 'With whom')];
  const [least, most] = [made.ends - made.years + 1, made.ends];
  const year = el('input', { type: 'text', inputmode: 'numeric', maxlength: '8', 'data-keep': 'worldhistory:state:year', 'aria-label': 'The year the war began', placeholder: `${least} to ${most}` });
  return el('div', { class: 'world-land-line', role: 'group', 'aria-label': 'A war of your own' }, one, el('span', { class: 'fine' }, 'and'), two, el('span', { class: 'fine' }, 'went to war in year'), year,
    button('state:add', 'It happened', () => {
      const at = year.value.trim() === '' ? NaN : Number(year.value.trim());
      if (!one.value || !two.value || one.value === two.value) { toast('Choose two who were at war', 'warn'); return; }
      if (!Number.isInteger(at) || at < least || at > most) { toast(`Write the year the war began, from ${least} to ${most}`, 'warn'); return; }
      const ruling = { id: newId('ru'), do: 'state', ago: most - at, subject: one.value, other: two.value };
      hand.rule((all) => [...all, ruling], ruling.id, () => {
        // The fields on the screen by then are others, drawn while it was worked.
        for (const key of ['one', 'two', 'year']) document.querySelectorAll(`[data-keep='worldhistory:state:${key}']`).forEach((f) => { f.value = ''; });
      });
    }, { off: busy }));
}

/** The list of what was struck and stated, and the way to state a war. `sides` is who can be at war: [{ id, name }]. */
export function ruledPart(hand, sides) {
  const { campaign, made, view, button } = hand;
  if (!made.mine) return null;
  const all = ruledOf(campaign);
  const unfit = all.filter((r) => list(made.ruled).some((x) => x.id === r.id && !x.fits)).length;
  const same = (a, b) => a.length === b.length && a.every((r) => b.some((x) => x.id === r.id));
  return el('section', { class: 'world-history-ruled', 'aria-label': 'What you ruled' },
    hand.busy || same(all, list(made.ruled)) ? null : el('p', { class: 'warn fine', role: 'status' }, 'This list was changed on another screen. Make the history again, and the lines follow it.'),
    all.length ? [el('h3', { class: 'world-history-part' }, 'What you ruled'),
      unfit ? el('p', { class: 'warn fine', role: 'status' }, `${unfit === 1 ? 'One of these no longer fits' : `${unfit} of these no longer fit`} the history of your regions as they are now.`) : null,
      el('ol', { class: 'timeline-rows world-history-rows' }, all.map((r) => ruledRow(hand, r)))] : null,
    sides.length > 1 && all.length < MOST_RULED ? el('div', {}, button('state', ['A war of your own', el('span', { 'aria-hidden': 'true' }, view.state ? '\u00a0\u25b4' : '\u00a0\u25be')], () => { view.state = !view.state; hand.redraw(); },
      { 'aria-expanded': String(Boolean(view.state)) }), view.state ? stateForm(hand, sides) : null) : null);
}

/* ---- what is left over ---- */

/** Lines that were kept and are not in this history any more. Those from before its first year are only out of sight. */
export function gonePart(hand, kept) {
  const { made } = hand;
  const first = Math.max(WORKED, made.years) - made.years;
  const gone = goneFrom(kept, made).filter((p) => p.fromHistory.at > first);
  return gone.length ? el('section', { class: 'world-history-gone', 'aria-label': 'Kept, and not in this history' }, el('h3', { class: 'world-history-part' }, 'Kept, and not in this history any more'),
    el('p', { class: 'muted fine' }, 'They stay on your timeline as they are. Take one away there if it does not fit.'),
    el('ul', {}, gone.slice(0, MOST).map((p) => el('li', { class: 'fine', 'data-gone': p.id }, `${Number.isInteger(p.year) ? `Year ${p.year}: ` : ''}${plainLinks(lineOf(p))}`)),
      gone.length > MOST ? el('li', { class: 'muted fine' }, `And ${gone.length - MOST} more.`) : null)) : null;
}

/** What kept lines changed of the campaign, each with its Undo. */
export function didPart(campaign, keep) {
  const all = didOf(campaign);
  return all.length ? el('section', { class: 'world-history-did', 'aria-label': 'What your kept lines changed' }, el('h3', { class: 'world-history-part' }, 'What your kept lines changed'),
    all.map((d) => el('div', {}, el('p', { class: 'muted fine' }, d.line), didRow(campaign, d, keep)))) : null;
}
