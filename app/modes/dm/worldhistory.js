/**
 * A HISTORY FOR THE WORLD - an offer the DM keeps lines of.
 *
 * The server works the DM's own regions year by year, or eight made-up realms
 * (worldengine/, asked by tools/world_history.py): harvests, sickness, towns,
 * wars. Nothing is asked of any service. What comes back is a list of sentences with their
 * years. A line the DM keeps becomes an event of the timeline
 * (core/timeline.js), hidden from players like any other, and from then on it
 * is the DM's own: changed, shown and removed in the World book.
 *
 * MY REGIONS. What the engine has to know of them is worked out of the campaign
 * (core/world-land.js). Much of it is a guess, so "What the history goes by"
 * shows it and the DM puts it right. That is kept beside what was asked for.
 * Nothing here changes a region, a faction or anything else of the campaign.
 *
 * IT ENDS IN TODAY. Who is at war, a rival or an ally is read from the factions'
 * ties and shown there too, to be put right. A war of today has a beginning in
 * the history and is still on in its last year, and "How things stand" says so.
 *
 * WHAT IS REMEMBERED is what was asked for, on the campaign
 * (core/world-history.js). The same asking gives the same history on any
 * computer, so the list comes back by itself when the Story is opened.
 *
 * THE YEARS. The engine counts from 1. The DM says which year of the campaign
 * the history ends in, and every line is dated back from there, so that a
 * history of 300 years that ends in 999 begins in 700. That last year stays
 * when the campaign's day moves on.
 *
 * THE SEED is drawn by chance and is not the campaign's own: that one every
 * player is sent, for the weather, and whoever has the seed can work the whole
 * history for themselves, secret lines and all.
 *
 * IN THE DM'S HAND. A line can be opened, struck, and a war stated, and the years
 * after follow: history-lines.js. What a kept line is good for is on the page of
 * its region: region-history.js.
 *
 * FEW ROWS. The great events come first. What comes often is one row that opens.
 */

import { el, plainLinks, toast } from '../../core/store.js';
import { authHeaders, db, serverBase } from '../../core/db.js';
import * as live from '../../core/live.js';
import { changeCampaign, listMaps } from '../../core/campaign.js';
import { calendarOf, dateOf } from '../../core/calendar.js';
import { addEvent, lineOf } from '../../core/timeline.js';
import { askedOf, folded, keptAs, keptOtherwise, markOf, MOST_DATE, MOST_SEED, MOST_YEARS, remember, ruledOf, toKeep, toRule, yearOf } from '../../core/world-history.js';
import { forgetPlace, forgetStand, isRighted, landOf, mapOfRegions, MOST_PLACES, onMap, sameLand, setPlace, setStand, setTouch, SIZES } from '../../core/world-land.js';
import { bordersOf } from '../../core/realm.js';
import { packOf, readPacks } from './realm-here.js';
import { eventsOf, keepEvent, once, repaintDays, dayPanel } from './days.js';
import { didPart, gonePart, openButton, opened, ruledPart } from './history-lines.js';

const OLD = 900;             // the years that are always worked: LEAST_WORKED in tools/world_history.py
const STEP = 30;             // lines of an open row, before "Later"
const THIN = 4;              // fewer places than this have little to do with each other
const MANY = 40;             // regions on the list, before "Show all"
const FROM = { you: 'yours', file: 'from the map file', pins: 'from your pins', realm: 'from your world pack', guess: 'a guess' };
const STAND = [['war', 'At war'], ['rival', 'Rivals'], ['ally', 'Allies'], ['none', 'Nothing of note']];
const ABOUT = { all: 'Everything', war: 'Wars', land: 'Harvests and sickness', realm: 'Realms and towns', house: 'Houses' };

/** What the DM has asked for, what came back, and how it is looked at. It outlives a repaint. `was` is what the campaign remembers. */
const view = { campaignId: null, years: '300', seed: '', ends: '', realms: '', small: false, about: 'all',
  mine: false, open: new Map(), at: null, state: false, made: null, was: null, busy: false, said: '',      // at: the line that is open
  land: { open: false, at: null, all: false, stands: false } };      // what the history goes by: one region is open at a time
/** What the panel stands on, for what is not pressed on it. */
let desk = () => ({});
/** What is being worked, by campaign: { said, asked }. The DM may look at another campaign and come back before it is done. */
const doing = new Map();

const anySeed = () => String(crypto.getRandomValues(new Uint32Array(1))[0] % (MOST_SEED + 1));

const fieldOf = (keep) => [...document.querySelectorAll('.world-history-panel [data-keep]')].find((n) => n.dataset.keep === `worldhistory:${keep}`);

const whole = (text, least, most) => {
  const n = Number(String(text).trim());
  return String(text).trim() !== '' && Number.isInteger(n) && n >= least && n <= most ? n : null;
};

/** The year the history ends in, when the DM has not said: the year before this one, or its own last year. */
function lastYearOf(campaign, years) {
  const cal = calendarOf(campaign);
  return cal ? dateOf(cal, Number(campaign.day) || 1).year - 1 : years;
}

/* ---- the DM's own land ---- */

const hasRegions = (campaign) => (campaign.regions || []).some((r) => r?.id);

/** The DM's maps, for where the pins are. Nobody asks for them before a history of their regions is looked at. */
let sheet = { of: null, maps: new Map(), read: null, failed: false };
let hearing = false;
function readMaps(campaign, again = false) {
  if (!hearing) {
    hearing = true;
    live.subscribe(['maps'], () => { const { campaign: now } = desk(); if (now && sheet.of === now.id) readMaps(now, true); });
  }
  if (sheet.of === campaign.id && !again) return sheet.read;
  const mine = { of: campaign.id, maps: sheet.of === campaign.id ? sheet.maps : new Map(), read: null, failed: false };
  sheet = mine;
  mine.read = (async () => {
    const got = new Map();
    try {
      for (const { id, updatedAt } of await listMaps(campaign)) {
        const had = mine.maps.get(id);
        if (had?.updatedAt && had.updatedAt === updatedAt) { got.set(id, had); continue; }
        const map = await db.get('maps', id);            // one after the other: each comes with its picture, which can be 8 MB and is not kept
        if (map) got.set(id, { id, updatedAt, createdAt: map.createdAt, w: map.w, h: map.h, pins: map.pins });
      }
      mine.maps = got;
    } catch {                                            // said on the panel, and asked for again when the DM does something
      mine.maps = new Map([...mine.maps, ...got]);
      mine.failed = true;
    }
    if (sheet === mine) repaintDays();
  })();
  return mine.read;
}
const unread = (campaign) => sheet.of === campaign.id && sheet.failed;
const landNow = (campaign) => landOf(campaign, { ...onMap(sheet.of === campaign.id ? mapOfRegions([...sheet.maps.values()], campaign) : null, campaign), borders: bordersOf(packOf(campaign)) });

/** What the campaign says by now: a record that was read again is another object. */
const newest = (campaign) => { const now = desk().campaign; return now?.id === campaign.id ? now : campaign; };

async function ask(body) {
  let res;
  try {
    res = await fetch(`${serverBase()}/api/world/history`, { method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() }, body: JSON.stringify(body) });
  } catch {
    throw new Error('The server is not answering. A history is worked on the DM\'s computer: start it with "python run.py".');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `The history could not be made (${res.status}).`);
  return data;
}

/** `story()` is { campaign }, asked for at each paint. */
export function worldHistoryPanel(story) {
  desk = story;
  return dayPanel(() => {
    const { campaign } = story();
    if (!campaign) return [];
    if (view.campaignId !== campaign.id) {
      const was = askedOf(campaign);
      // What the DM asked for before they looked away comes into this view when it is done.
      const job = doing.get(campaign.id);
      const from = job?.asked ?? was;
      Object.assign(view, { campaignId: campaign.id, made: null, was, busy: Boolean(job), said: job?.said ?? '', small: false, about: 'all', open: new Map(), at: null, state: false,
        mine: from ? from.mine === true : true, land: { open: false, at: null, all: false, stands: false },
        years: String(from?.years ?? 300), ends: String(from?.ends ?? ''), realms: [from?.names ?? []].flat().join(', '), seed: String(from?.seed ?? anySeed()) });
      // Once: after that it is asked for again only by the DM.
      if (was?.mine && !job && !landNow(campaign).land.places.length) view.said = 'The history you made was of your regions, and there are none that somebody lives in now.';
      else if (was && !job) { Object.assign(view, { busy: true, said: 'Bringing your history back.' }); work('back', campaign, was); }
    }
    const own = hasRegions(campaign);
    const mine = own && view.mine;
    if (mine) readMaps(campaign);
    const keep = 'It is free and nothing leaves this computer. Keep the lines that suit your campaign. They go to the timeline, hidden from players.';
    return [el('span', { class: 'lvl' }, 'A history for this world'),
      own ? whose() : el('p', { class: 'muted fine' }, 'Add regions on Campaign, and the history can be of your own.'),
      el('p', { class: 'muted fine' }, mine ? 'The regions of your campaign and who holds them, worked year by year: harvests, sickness, towns and wars. '
        + `Nothing in your campaign is changed by it. ${keep}`
        : `Eight made-up realms, worked year by year: harvests, sickness, towns, houses and wars. ${keep}`),
      ...(mine ? landPart(campaign) : []), asking(campaign, mine), ...answer(campaign, mine), didPart(campaign, (saved) => take(campaign, saved))].filter(Boolean);
  }, { class: 'panel rivets world-history-panel' });
}

/** A button that stays where the keyboard is when it can do nothing: a disabled one would lose it at the next redraw. */
const button = (keep, label, press, { off = false, ...more } = {}) => el('button', { class: 'act ghost small', type: 'button',
  'data-keep': `worldhistory:${keep}`, 'aria-disabled': off ? 'true' : null, onClick: () => { if (!off) press(); }, ...more }, label);

/** My regions, or the made-up ones. */
const whose = () => el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Whose history' },
  [[true, 'My regions'], [false, 'Made-up realms']].map(([mine, label]) => button(`whose:${mine ? 'mine' : 'made-up'}`, label, () => {
    if (view.mine === mine) return;
    Object.assign(view, { mine, about: 'all' });
    repaintDays();
  }, { 'aria-pressed': String(view.mine === mine) })));

/* ---- what the history goes by ---- */

/** Save what the DM put right, and draw it. The list that is shown stays: it is made again when they say so. */
const right = (campaign, change, said) => once(`worldland:${Math.random()}`, async () => {
  const saved = await changeCampaign(newest(campaign), change);
  const now = newest(campaign);
  if (saved.worldHistory) now.worldHistory = saved.worldHistory; else delete now.worldHistory;
}, said);

/** The campaign as it was saved, on the one this screen holds. */
function take(campaign, saved) {
  const now = newest(campaign);
  Object.assign(now, saved);
  if (!saved.worldHistory) delete now.worldHistory;
}

/** "Land 8" before "Land 12". */
const byName = (a, b) => a.localeCompare(b, undefined, { numeric: true });
const cap = (s) => s[0].toUpperCase() + s.slice(1);
const from = (what) => el('span', { class: 'muted fine' }, FROM[what]);

function landPart(campaign) {
  const { land } = view;
  const got = landNow(campaign);
  const n = got.land.places.length;
  return [
    n && n < THIN ? el('p', { class: 'fine' }, `${n === 1 ? 'With one place' : `With ${n} places`} the history will be thin: there are few to trade with and few to fight.`) : null,
    unread(campaign) ? el('p', { class: 'warn fine', role: 'status' }, 'Your maps could not be read, so nothing here goes by your pins, and the history may not be the one you would get with them. '
      + 'They are read again when you make the history.') : null,
    got.left ? el('p', { class: 'fine' }, `The history takes ${MOST_PLACES} regions at most. ${count(got.left, 'region is', 'regions are')} left out, the smallest.`) : null,
    el('div', {}, button('land', ['What the history goes by', mark(land.open)], () => { land.open = !land.open; if (unread(campaign)) readMaps(campaign, true); repaintDays(); }, { 'aria-expanded': String(land.open) })),
    ...warsOf(got),
    land.open ? el('div', { class: 'world-land' }, standPart(campaign, got), el('p', { class: 'fine' }, 'How large a region is, whether it lies on the coast and who its neighbours are decide who trades with whom and who fights whom. '
      + 'Much of it may be a guess. Open a region and put it right. The region itself is not changed.'), regionList(campaign, got)) : null,
  ].filter(Boolean);
}
const mark = (open) => el('span', { 'aria-hidden': 'true' }, open ? '\u00a0\u25b4' : '\u00a0\u25be');

/** The wars of today at first sight: the history ends in them. */
function warsOf(got) {
  const wars = got.stands.filter((s) => s.how === 'war');
  const far = wars.filter((s) => !s.touch);
  const both = (s) => s.names.join(' and ');
  const some = (all) => `${all.slice(0, 3).map(both).join('; ')}${all.length > 3 ? `; and ${all.length - 3} more` : ''}`;
  return [wars.length ? el('p', { class: 'fine' }, `At war today: ${some(wars)}. The history ends with it still on.`) : null,
    far.length ? el('p', { class: 'fine' }, `The regions of ${some(far)} do not touch, so there may be no battle to tell. Their neighbours can be put right.`) : null];
}

/** How the factions stand today, and each can be put right. */
function standPart(campaign, got) {
  const { land } = view;
  const { stands, holders } = got;
  if (holders.length < 2) return null;
  const key = (s, name = '') => `stand:${s.a}|${s.b}${name}`;
  const some = land.stands || stands.length <= MANY ? stands : stands.slice(0, MANY);
  const options = (is) => STAND.map(([value, words]) => el('option', { value, selected: value === is }, words));
  const row = (s) => el('li', { class: 'world-land-line' }, el('span', { class: 'grow' }, s.names.join(' and ')),
    el('select', { 'data-keep': `worldhistory:${key(s)}`, 'aria-label': `How ${s.names.join(' and ')} stand today`,
      onChange: async (e) => {
        const chosen = e.target.value;
        if (await right(campaign, (c) => setStand(c, s.a, s.b, chosen))) return;
        const field = fieldOf(key(s));
        if (field) field.value = s.how;
      } }, options(s.how)),
    s.from === 'you' ? [from('you'), button(key(s, ':back'), 'Take back', async () => {
      await right(campaign, (c) => forgetStand(c, s.a, s.b), 'They stand as their ties say');
      fieldOf(key(s))?.focus({ preventScroll: true });
    }, { 'aria-label': `Take back how ${s.names.join(' and ')} stand` })]
      : el('span', { class: 'muted fine' }, s.from === 'tie' ? `you wrote "${s.words}"` : s.words ? `a guess from "${s.words}"` : 'a guess'));
  const who = (name, label) => el('select', { 'data-keep': `worldhistory:stand:${name}`, 'aria-label': label },
    el('option', { value: '' }, 'Choose a faction'), [...holders].sort((a, b) => byName(a.name, b.name)).map((f) => el('option', { value: f.id }, f.name)));
  const [one, two] = [who('one', 'A faction'), who('two', 'Another faction')];
  const how = el('select', { 'data-keep': 'worldhistory:stand:how', 'aria-label': 'How the two stand today' }, options('war'));
  return el('div', { role: 'group', 'aria-label': 'How your factions stand today' },
    el('p', { class: 'fine' }, 'How your factions stand today. ', stands.length ? 'It is read from their ties. Put right what is wrong: the ties themselves are not changed.'
      : 'No tie says that two of them are at war, rivals or allies. You can say so here.'),
    some.length ? el('ul', { class: 'world-land-stands' }, some.map(row)) : null,
    some.length < stands.length ? button('stand:all', `Show all ${stands.length}`, () => {
      land.stands = true;
      repaintDays();
      fieldOf(key(stands[some.length]))?.focus({ preventScroll: true });
    }) : null,
    el('div', { class: 'world-land-line' }, one, two, how, button('stand:add', 'Say how they stand', async () => {
      const [a, b, chosen] = [one.value, two.value, how.value];
      if (!a || !b || a === b) { toast('Choose two factions first', 'warn'); return; }
      one.value = '';                                    // used up, or the redraw would put them back
      two.value = '';
      await right(campaign, (c) => setStand(c, a, b, chosen), 'The history goes by it when you make it again');
    })));
}

function regionList(campaign, got) {
  const { land } = view;
  const rows = [...got.all].sort((a, b) => byName(a.name, b.name) || (a.id < b.id ? -1 : 1));
  const some = land.all || rows.length <= MANY ? rows : rows.filter((r, i) => i < MANY || r.id === land.at);
  return [el('ol', { class: 'world-land-rows' }, some.map((r) => regionRow(campaign, got, r))),
    some.length < rows.length ? button('land:all', `Show all ${rows.length}`, () => {
      const first = rows.find((r) => !some.includes(r));
      land.all = true;
      repaintDays();
      fieldOf(`land:${first.id}`)?.focus({ preventScroll: true });
    }) : null];
}

/** One region: a button that says all of it in a line, and below it what can be put right. */
function regionRow(campaign, got, r) {
  const { land } = view;
  const open = land.at === r.id;
  const near = Object.entries(got.guesses[r.id].touch);
  const says = r.wild ? 'nobody lives here' : [r.size, r.coast ? 'on the coast' : '', r.sent ? count(near.length, 'neighbour', 'neighbours') : 'left out'].filter(Boolean).join(', ');
  return el('li', {}, button(`land:${r.id}`, [`${r.name}: ${says}`, mark(open)], () => { land.at = open ? null : r.id; repaintDays(); }, { 'aria-expanded': String(open) }),
    open ? regionCard(campaign, got, r, near) : null);
}

function regionCard(campaign, got, r, near) {
  const { size, coast } = got.guesses[r.id];
  const called = new Map(got.all.map((x) => [x.id, x.name]));
  const key = (name) => `land:${r.id}:${name}`;
  const wild = r.held ? null : button(key('wild'), 'Nobody lives here', () => right(campaign, (c) => setPlace(c, r.id, { wild: !r.wild })), { 'aria-pressed': String(r.wild) });
  const back = isRighted(campaign, r.id) ? button(key('back'), 'Take back what I put right', async () => {
    await right(campaign, (c) => forgetPlace(c, r.id), `${r.name} is as it was before you put it right`);
    landAt(r.id);
  }) : null;
  const pick = (name, label, is, all, what) => el('select', { 'data-keep': `worldhistory:${key(name)}`, 'aria-label': label,
    onChange: async (e) => {
      const chosen = e.target.value;
      if (await right(campaign, (c) => setPlace(c, r.id, what(chosen)))) return;
      const field = fieldOf(key(name));                  // not saved: it says again what is so
      if (field) field.value = is;
    } }, all.map(([value, words]) => el('option', { value, selected: value === is }, words)));
  const holder = (campaign.factions || []).find((f) => f?.id === r.held);
  const more = got.all.filter((x) => x.sent && x.id !== r.id && !near.some(([id]) => id === x.id)).sort((a, b) => byName(a.name, b.name));
  const add = el('select', { 'data-keep': `worldhistory:${key('who')}`, 'aria-label': `Another neighbour of ${r.name}` },
    el('option', { value: '' }, 'Choose a region'), more.map((x) => el('option', { value: x.id }, x.name)));
  return el('div', { class: 'world-land-card', role: 'group', 'aria-label': r.name },
    r.wild ? null : el('p', { class: 'fine' }, holder ? `Held by ${holder.name || 'No name'}.` : 'Nobody holds it, so it stands for itself.'),
    r.wild ? el('p', { class: 'fine' }, 'It is not in the history.') : [
      el('div', { class: 'world-land-line' }, el('label', {}, el('span', { class: 'fine' }, 'Size'),
        pick('size', `How large ${r.name} is`, r.size, SIZES.map((s) => [s, cap(s)]), (s) => ({ size: s }))), from(size)),
      // Both are said in words: "On the coast, from the map file" beside a button that is not pressed reads as a yes.
      el('div', { class: 'world-land-line' }, el('label', {}, el('span', { class: 'fine' }, 'Sea'),
        pick('coast', `Is ${r.name} on the coast`, r.coast ? 'yes' : 'no', [['yes', 'On the coast'], ['no', 'Not on the coast']], (s) => ({ coast: s === 'yes' }))), from(coast))],
    wild ? el('div', { class: 'world-land-line' }, wild) : null,
    r.sent ? [el('p', { class: 'fine' }, near.length ? 'Its neighbours:' : 'It touches nobody.'),
      el('ul', { class: 'world-land-near' }, near.sort((a, b) => byName(called.get(a[0]), called.get(b[0]))).map(([id, why]) => el('li', {}, el('span', { class: 'grow' }, called.get(id), ' ', from(why)),
        button(key(`off:${id}`), 'Take off', async () => {
          await right(campaign, (c) => setTouch(c, r.id, id, false), `${r.name} and ${called.get(id)} no longer touch`);
          landAt(r.id);
        }, { 'aria-label': `Take off ${called.get(id)}` })))),
      more.length ? el('div', { class: 'world-land-line' }, add, button(key('add'), 'Add as a neighbour', async () => {
        const id = add.value;
        if (!id) { toast('Choose a region first', 'warn'); return; }
        add.value = '';                                  // used up, or the redraw would put it back
        await right(campaign, (c) => setTouch(c, r.id, id, true), `${r.name} and ${called.get(id)} are neighbours`);
        landAt(r.id);
      })) : null] : null,
    back);
}
/** What was pressed is gone: the keyboard goes back to the region's own row. */
const landAt = (id) => { if (!document.activeElement || document.activeElement === document.body) fieldOf(`land:${id}`)?.focus({ preventScroll: true }); };

/* ---- what is asked ---- */

function asking(campaign, mine) {
  const field = (key, label, attrs) => el('label', { class: 'world-history-field' }, el('span', { class: 'fine' }, label),
    el('input', { ...attrs, value: view[key], 'data-keep': `worldhistory:${key}`, 'aria-label': label,
      onInput: (e) => { view[key] = e.target.value; },
      onKeydown: (e) => { if (e.key === 'Enter' && !e.isComposing) make(campaign); } }));
  const years = whole(view.years, 1, MOST_YEARS);
  return el('div', { class: 'world-history-ask' },
    field('years', `How many years (1 to ${MOST_YEARS.toLocaleString('en')})`, { type: 'text', inputmode: 'numeric', maxlength: '4' }),
    field('ends', 'The year it ends in', { type: 'text', inputmode: 'numeric', maxlength: '7',
      placeholder: String(lastYearOf(campaign, years || 300)) }),
    field('seed', 'Seed: the same number gives the same history', { type: 'text', inputmode: 'numeric', maxlength: '10' }),
    mine ? null : field('realms', 'Your names for the realms, with commas between', { type: 'text', maxlength: '400',
      placeholder: 'Up to eight. Left empty: Amber, Birch, Cedar...' }),
    button('make', view.busy ? 'Working the years...' : isHere(mine) ? 'Make it again' : 'Make the history', () => make(campaign),
      { off: view.busy, class: 'act' }),
    el('p', { class: 'muted fine', role: 'status' }, view.said));
}

/** What stands in the fields, made and remembered. */
async function make(campaign) {
  if (view.busy) return;
  const years = whole(view.years, 1, MOST_YEARS);
  if (view.seed.trim() === '') {
    view.seed = anySeed();
    fieldOf('seed').value = view.seed;                   // a redraw keeps what stands in a field, also nothing
  }
  const seed = whole(view.seed, 0, MOST_SEED);
  const ends = view.ends.trim() === '' ? lastYearOf(campaign, years || 0) : whole(view.ends, -MOST_DATE, MOST_DATE);
  const mine = view.mine && hasRegions(campaign);
  const wrong = years === null ? `Write how many years, from 1 to ${MOST_YEARS.toLocaleString('en')}`
    : seed === null ? `The seed is a whole number from 0 to ${MOST_SEED.toLocaleString('en')}`
      : ends === null ? 'Write the year it ends in as a whole number'
        : mine && !landNow(campaign).land.places.length ? 'Nobody lives in any of your regions, so there is nothing to tell' : '';
  if (wrong) { toast(wrong, 'warn'); return; }
  view.busy = true;
  view.said = `Working the years. ${years > OLD ? 'A long history takes longer' : 'It takes a few seconds'}.`;
  repaintDays();
  await work('made', campaign, { years, ends, seed, names: mine ? [] : view.realms, mine });
}

/**
 * Strike, state or take back: the same history with `change` made to the list of what was ruled. Nothing is
 * saved before the years are worked. `fresh` is the mark of a new one: where that does not fit, all stays as it was, and it says why.
 */
async function rule(campaign, change, fresh = null, done = () => {}) {
  if (view.busy || !view.made) return;
  const now = askedOf(newest(campaign));
  if (now && ['seed', 'years', 'ends', 'mine'].some((k) => (now[k] ?? false) !== (view.made[k] ?? false))) {
    // To rule on the one that is open would put it back in place of the newer one.
    toast('Another screen has made another history since. Here it is: rule on that one', 'warn');
    Object.assign(view, { busy: true, was: now, made: null, at: null, open: new Map(), mine: now.mine === true, seed: String(now.seed), years: String(now.years), ends: String(now.ends), said: '' });
    repaintDays();
    await work('back', campaign, now);
    return;
  }
  Object.assign(view, { busy: true, said: 'Working the years again.' });
  repaintDays();
  if (!await work('ruled', campaign, view.made, view.small, { change, fresh })) return;
  done();
  toast('The years after are worked again', 'ok');
  // What was pressed is gone with its line.
  if (!document.activeElement || document.activeElement === document.body) (fieldOf('state') || fieldOf('make'))?.focus({ preventScroll: true });
}

/** Ask for one and show it. Only one that is 'made' or 'ruled' is remembered: what comes 'back', or with the 'small' things, is on the campaign already. Resolves if it was done. */
async function work(why, campaign, { years, ends, seed, names, mine = false, sent = null }, small = view.small, { change = (all) => all, fresh = null } = {}) {
  const here = () => view.campaignId === campaign.id;
  const job = { said: view.said, asked: { years, ends, seed, names, mine } };
  doing.set(campaign.id, job);
  let made = null;
  let ok = true;
  const show = () => {
    if (!made || !here() || view.made === made) return;
    // Another history has other rows: none of them is open yet.
    if (why === 'made') Object.assign(view, { open: new Map(), at: null });
    Object.assign(view, { made, small, said: '', ends: why === 'made' ? String(ends) : view.ends });
  };
  try {
    if (mine) await Promise.all([readMaps(newest(campaign), unread(campaign)), readPacks()]);
    // The small things are those of the history that is here, whatever was put right since.
    const land = mine ? sent || landNow(newest(campaign)).land : null;
    const rulings = mine ? toRule(change(ruledOf(newest(campaign)))) : [];
    const got = { ...await ask({ seed, years, small, ...(mine ? { land } : { realms: names }), ...(rulings.length ? { rulings } : {}) }), ends, ...(mine ? { sent: land } : {}) };
    const its = fresh && got.ruled?.find((r) => r.id === fresh);
    if (its && !its.fits) throw new Error(its.why);
    made = got;
    // What was ruled is saved first: a list that is shown without it could not be had again.
    if (why !== 'ruled') show();
    if (why === 'made' || why === 'ruled') {
      const keep = toKeep(made);
      campaign.worldHistory = (await changeCampaign(campaign, (c) => remember(c, keep, change(ruledOf(c))))).worldHistory;
      newest(campaign).worldHistory = campaign.worldHistory;
      if (here()) view.was = keep;
    }
  } catch (err) {
    const said = err.message || String(err);
    ok = false;
    if (why === 'ruled') made = null;
    // Nobody pressed anything for one that comes back, so it says it where it stands.
    if (here()) view.said = why === 'back' ? `Your history did not come back. ${said}` : '';
    if (why !== 'back') toast(said, 'bad');
  }
  doing.delete(campaign.id);
  show();                                                // they may have come back while it was being saved
  if (here()) {
    view.busy = false;
    // They looked away and came back, and the new one did not come: the one before it does.
    if (why !== 'back' && !view.made && view.was) { view.busy = true; work('back', campaign, view.was); }
  }
  repaintDays();
  return ok;
}

/** Why it happened, when the line does not already say so. */
function why(e) {
  const said = (c) => e.line.includes(c) || (c === 'an old rivalry' && e.line.includes('an old rival'));
  const causes = e.causes.filter((c) => c !== 'by chance' && !said(c));
  return causes.length ? el('span', { class: 'muted fine' }, ` Because: ${causes.join(', ')}.`) : null;
}

const count = (n, one, many) => `${n.toLocaleString('en')} ${n === 1 ? one : many}`;
const onlyYou = () => el('span', { class: 'chip' }, 'Only for you');

const idOf = (e) => [e.at, e.kind, e.subject, e.other].join(':');

const handOf = (campaign) => ({ campaign, made: view.made, view, button, busy: view.busy, redraw: repaintDays, rule: (...a) => rule(campaign, ...a) });

/** One line of the history, with its Keep, and what is in it. */
function lineRow(campaign, kept, e) {
  const { made } = view;
  const hand = handOf(campaign);
  const year = yearOf(e, made);
  const page = keptAs(kept, e, made);
  const done = Boolean(page);
  const before = done ? null : keptOtherwise(kept, e, made);
  const id = idOf(e);
  return el('li', {},
    el('span', { class: 'timeline-when' }, `Year ${year}`),
    el('span', { class: 'grow' }, e.secret ? [onlyYou(), ' '] : null, e.today ? [el('span', { class: 'chip' }, 'Still on'), ' '] : null,
      e.stated ? [el('span', { class: 'chip' }, 'Your word'), ' '] : null, e.line, why(e),
      done && Number.isInteger(page.year) && page.year !== year ? el('span', { class: 'muted fine' }, ` On the timeline it is in year ${page.year}.`) : null,
      before ? el('span', { class: 'muted fine' }, ` The line you kept of this says something else: "${plainLinks(lineOf(before))}"`) : null),
    openButton(hand, e, id),
    button(`keep:${id}`, done ? 'Kept' : 'Keep', () => once(`worldhistory:${id}`, async () => {
      keepEvent(await addEvent(campaign, e.line, { year, fromHistory: markOf(e, made) }));
    }, 'Kept on the timeline, hidden from players'),
    { off: done, 'aria-label': `${done ? 'Kept' : 'Keep'}: year ${year}, ${e.line.slice(0, 60)}` }),
    opened(hand, e, id));
}

/** Many lines of one sort: a button that opens them. */
function foldRow(campaign, kept, { key, lines, words }) {
  const { made, open } = view;
  const [from, to] = [lines[0], lines.at(-1)].map((e) => yearOf(e, made));
  const when = from === to ? `year ${from}` : `years ${from} to ${to}`;
  const shown = open.get(key) || 0;
  const have = lines.filter((e) => keptAs(kept, e, made)).length;
  const set = (n) => { if (n) open.set(key, n); else open.delete(key); repaintDays(); };
  // The last "Later" goes when it is pressed: the keyboard goes on at the first line that came.
  const later = () => {
    set(shown + STEP * 3);
    if (shown + STEP * 3 < lines.length) return;
    fieldOf(`keep:${idOf(lines[shown])}`)?.focus({ preventScroll: true });
  };
  return el('li', { class: 'world-history-fold' },
    button(`fold:${key}`, [`${words}, ${when}`, el('span', { 'aria-hidden': 'true' }, shown ? '\u00a0\u25b4' : '\u00a0\u25be')], () => set(shown ? 0 : STEP),
      { 'aria-expanded': String(Boolean(shown)) }),
    lines.every((e) => e.secret) ? onlyYou() : null,
    have ? el('span', { class: 'muted fine' }, `${have} kept`) : null,
    shown ? el('ol', { class: 'timeline-rows world-history-rows' }, lines.slice(0, shown).map((e) => lineRow(campaign, kept, e)),
      lines.length > shown ? el('li', {}, button(`more:${key}`, `Later: ${(lines.length - shown).toLocaleString('en')} more`, later)) : null) : null);
}

/** Is the list that is here of this choice? The other one waits until the DM comes back to it. */
const isHere = (mine) => Boolean(view.made) && (view.made.mine === true) === mine;

/** Whose years these are, in words: forty names are no sentence. */
const whoseYears = ({ realms, mine }) => (mine && realms.length > 8 ? `${realms.length} realms` : realms.join(', '));

/** What the list was made from, and what is so by now. */
function landMoved(campaign, { mine, land, sent }, was) {
  if (!mine || unread(campaign)) return null;            // the maps were not read: that is said, and nothing of this is known
  const now = landNow(campaign).land;
  const names = (l) => JSON.stringify([l.places, l.powers].map((all) => all.map((x) => x.name)));
  const words = !sameLand(sent, now) ? 'What the history goes by has changed since this list was made. Make it again, and the list follows. The lines you kept stay as they are.'
    : was?.mine && was.mark !== String(land || '') ? 'Your regions have changed since you made this history, so its lines may differ now. The lines you kept stay as they are.'
      : names(sent) !== names(now) ? 'A name has changed since this list was made. Make it again to read the new one.' : '';
  return words ? el('p', { class: 'fine' }, words) : null;
}

/** Who can be at war in this history: who holds a region in it, and each region that nobody holds. */
const sidesOf = ({ sent }) => (sent ? [...sent.powers.map((p) => ({ id: p.id, name: p.name })), ...sent.places.filter((p) => !p.power).map((p) => ({ id: p.id, name: `The people of ${p.name}` }))] : [])
  .sort((a, b) => byName(a.name, b.name));

/** How things are in the last year, in six lines at most. What is so for nobody is not there, and with no line there is no card. */
function standing({ stands = [], ends, years }) {
  return stands.length ? el('section', { class: 'world-history-stands', 'aria-label': 'How things stand' }, el('h3', { class: 'world-history-part' }, `How things stand in year ${ends}`),
    el('ul', {}, stands.slice(0, 6).map((s) => el('li', {}, s.line,
      s.year >= 1 ? el('span', { class: 'muted fine' }, ` Since year ${ends - years + s.year}.`) : null)))) : null;
}

function answer(campaign, mine) {
  const { made, was } = view;
  if (!isHere(mine)) return [];
  const kept = eventsOf(campaign);
  const { great, rest } = folded(view.about === 'all' ? made.events : made.events.filter((e) => e.about === view.about), mine);
  const part = (name, rows) => (rows.length ? [el('h3', { class: 'world-history-part' }, name),
    el('ol', { class: 'timeline-rows world-history-rows' }, rows.map((r) => (r.line ? lineRow(campaign, kept, r.line) : foldRow(campaign, kept, r))))] : []);
  const chips = el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Which lines' },
    Object.entries(ABOUT).filter(([about]) => !mine || about !== 'house').map(([about, label]) => button(`about:${about}`, label, () => { view.about = about; repaintDays(); },
      { 'aria-pressed': String(view.about === about) })),
    // Of the history that is here, whatever stands in the fields by now.
    button('small', 'The small things too', () => {
      Object.assign(view, { busy: true, said: '' });
      repaintDays();
      work('small', campaign, made, !view.small);
    }, { off: view.busy, 'aria-pressed': String(view.small) }));
  return [
    el('p', { class: 'fine' }, `${count(made.years, 'year', 'years')} of ${whoseYears(made)}, from year ${made.ends - made.years + 1} to ${made.ends}. `
      + `${count(made.events.length, 'line', 'lines')}${made.left_out ? `; ${count(made.left_out, 'small one is', 'small ones are')} left out` : ''}.`),
    made.years > OLD ? el('p', { class: 'fine' }, `Past ${OLD} years the world is worked on beyond where a shorter history stops. `
      + `So a line you know from a shorter one stands ${count(made.years - OLD, 'year', 'years')} earlier here. What you kept stays where it is on the timeline.`) : null,
    made.ends - made.years < 0 ? el('p', { class: 'fine' }, 'It begins before year 1, so some years have a minus or are 0. '
      + `With ${made.years} or more as the year it ends in, none has.`) : null,
    was && was.rules !== made.rules ? el('p', { class: 'fine' },
      'The world engine has changed since you made this history, so its lines may differ now. The lines you kept stay as they are.') : null,
    landMoved(campaign, made, was),
    made.faults ? el('p', { class: 'warn fine', role: 'alert' },
      `The engine's own checker found ${count(made.faults, 'fault', 'faults')} in this history. Its lines can still be kept, but try another seed.`) : null,
    standing(made), ruledPart(handOf(campaign), sidesOf(made)), gonePart(handOf(campaign), kept), chips, ...part('The great events', great), ...part('What else happened', rest),
    great.length || rest.length ? null : el('p', { class: 'muted fine' }, view.about === 'war'
      ? 'No war in these years. Another seed, or more years, may have one.'
      : 'No line of that kind in these years.'),
  ];
}
