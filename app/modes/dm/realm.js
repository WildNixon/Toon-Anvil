/**
 * THE WORLD IT IS SET IN - the DM makes a pack of it (core/realm.js) and looks after it.
 *
 * Three places to get facts from, and each is pressed for:
 *
 *   free       Wikidata and Wikipedia, by way of the DM's own server (tools/realm_facts.py)
 *   a book     one on the DM's shelf, read on this computer
 *   the DM     a few lines typed or pasted, with where they are from
 *
 * What came in waits. It is used from "Use it" on, and each fact can be left out. The pack is the DM's alone and stays
 * on this computer. It goes by four things: the history of the DM's regions (worldhistory.js) takes who borders whom
 * from it, the helper the facts about the names it is given (voice.js), a place or a faction can be brought into the
 * campaign, and a dated event onto the timeline. Each hidden from the players.
 */

import { el, inWords, toast } from '../../core/store.js';
import { authHeaders, changeRecord, db, serverBase } from '../../core/db.js';
import { changeCampaign } from '../../core/campaign.js';
import { addEvent, lineOf } from '../../core/timeline.js';
import { getAdventure, listShelf } from '../../core/shelf.js';
import { addOwn, bordersOf, bring, canBring, countsOf, factsIn, factsOf, found, inCampaign, KINDS, leftOut, MOST_FACTS, MOST_LETTERS, newPack, plain, saysOf, SETTINGS, tidyPack, withoutSource, withSource, yearIn } from '../../core/realm.js';
import { dayPanel, eventsOf, keepEvent, once, repaintDays } from './days.js';
import { onShelf } from './founding.js';
import { allPacks, chosenOf, dropPack, keepPack } from './realm-here.js';

const OTHER = 'other';
/** What is open and half typed. It outlives a repaint, and another campaign begins anew. */
const fresh = (campaignId = null) => ({ campaignId, making: false, setting: 'forgotten-realms', name: '', look: '', book: '', busy: '', said: '', own: { kind: 'place', name: '', text: '', from: '', official: false }, ownOpen: false });
let view = fresh();
let shelf = null;            // the books, once they were asked for
let desk = () => ({});

const key = (name) => `realm:${name}`;
const button = (name, label, press, { off = false, ...more } = {}) => el('button', { class: 'act ghost small', type: 'button', 'data-keep': key(name), 'aria-disabled': off ? 'true' : null, onClick: () => { if (!off) press(); }, ...more }, label);
const fine = (...kids) => el('p', { class: 'fine' }, ...kids);
const newest = (campaign) => { const now = desk().campaign; return now?.id === campaign.id ? now : campaign; };

async function savePack(pack, change) {
  const saved = await changeRecord('realms', pack, (p) => {
    const now = change(tidyPack(p));
    if (JSON.stringify(now).length > MOST_LETTERS) throw new Error('The pack is too large to be saved. Remove a source first. Nothing was changed.');
    return now;
  });
  keepPack(saved);
  return saved;
}
/** For what was typed: each is saved after the one before, and none is passed over as a second press of the same. */
let typing = 0;
const eachOnce = (work, said) => once(key(`typed:${typing += 1}`), work, said);
/** Say which world the campaign is set in. The record in hand is told too: its news comes later. */
async function setRealm(campaign, realm) {
  const saved = await changeCampaign(newest(campaign), (c) => { if (realm) c.realm = realm; else delete c.realm; });
  const now = newest(campaign);
  if (saved.realm) now.realm = saved.realm; else delete now.realm;
}

const field = (name, label, attrs, is, typed) => el('label', { class: 'realm-field' }, el('span', { class: 'fine' }, label),
  attrs.rows ? el('textarea', { maxlength: 300, ...attrs, 'data-keep': key(name), 'aria-label': label, ...typed }, is)
    : el('input', { maxlength: 300, ...attrs, value: is, 'data-keep': key(name), 'aria-label': label, ...typed }));
const select = (name, label, rows, is, pick) => el('label', { class: 'realm-field' }, el('span', { class: 'fine' }, label),
  el('select', { 'data-keep': key(name), 'aria-label': label, onChange: (e) => pick(e.target.value) }, rows.map(([value, words]) => el('option', { value, selected: value === is }, words))));

/** `story()` is { campaign }, asked for at each paint. */
export function realmPanel(story) {
  desk = story;
  return dayPanel(() => {
    const { campaign } = story();
    if (!campaign) return [];
    if (view.campaignId !== campaign.id) view = fresh(campaign.id);
    const pack = chosenOf(campaign);
    return [el('span', { class: 'lvl' }, 'The world it is set in'),
      el('p', { class: 'muted fine' }, 'A pack of facts about the world of your campaign: its places, factions, people, gods and dates. The history and the helper go by it. '
        + 'It comes out of your own books and free sources, it stays on this computer, and players never see it.'),
      ...(pack ? packPart(campaign, pack) : choosePart(campaign))];
  }, { class: 'panel rivets realm-panel' });
}

/* ---- which one ---- */

function choosePart(campaign) {
  const packs = allPacks();
  const made = view.setting === OTHER ? view.name.trim() : SETTINGS.find((s) => s.id === view.setting)?.name;
  return [campaign.realm?.id ? fine('The pack this campaign was set in is not here any more.') : null,
    packs.length ? el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Packs you have' }, packs.map((p) => button(`take:${p.id}`, `Use ${p.name}`, () => once(key('take'), () => setRealm(campaign, { id: p.id }), `The campaign is set in ${p.name}`)))) : null,
    el('div', { class: 'realm-ask' }, select('setting', 'The world', [...SETTINGS.map((s) => [s.id, s.name]), [OTHER, 'Another world']], view.setting, (v) => { view.setting = v; repaintDays(); }),
      view.setting === OTHER ? field('name', 'What it is called', { maxlength: 80 }, view.name, { onInput: (e) => { view.name = e.target.value; } }) : null,
      button('make', 'Start a pack', () => {
        const name = view.setting === OTHER ? view.name.trim() : made;
        if (!name) { toast('Say what the world is called', 'warn'); return; }
        once(key('make'), async () => {
          const { record } = await db.add('realms', newPack(name, view.setting === OTHER ? null : view.setting));
          keepPack(record);
          await setRealm(campaign, { id: record.id });
        }, `The pack of ${name} is there. It is empty until you fill it.`);
      }))].filter(Boolean);
}

/* ---- the pack ---- */

function packPart(campaign, pack) {
  const facts = factsOf(pack);
  const off = campaign.realm?.off === true;
  const touch = bordersOf(pack).length;
  const counts = countsOf(facts);
  return [el('h3', { class: 'realm-name' }, pack.name),
    fine(counts.length ? `In use: ${inWords(counts)}${touch ? `, and ${touch.toLocaleString('en')} ${touch === 1 ? 'border' : 'borders'}` : ''}.` : 'Nothing in it is in use yet.'),
    ownWords(pack), sourceList(pack), addPart(pack), lookPart(campaign, pack),
    el('div', { class: 'btnrow' },
      button('off', off ? 'Not used in this campaign' : 'Used in this campaign', () => once(key('off'), () => setRealm(campaign, { id: pack.id, ...(off ? {} : { off: true }) }), off ? 'The history and the helper go by it' : 'Nothing goes by it now'), { 'aria-pressed': String(!off) }),
      button('leave', 'Choose another world', () => once(key('leave'), () => setRealm(campaign, null), 'The pack stays. You can use it again.')),
      button('drop', 'Delete this pack', () => {
        if (!window.confirm(`Delete the pack of ${pack.name}?\n\nAll its facts go, for every campaign that is set in it. What you brought into a campaign stays there.`)) return;
        once(key('drop'), async () => { await db.del('realms', pack.id); dropPack(pack.id); await setRealm(campaign, null); }, 'The pack is deleted');
      }, { class: 'act ghost small danger' }))].filter(Boolean);
}

/** What only the DM can say. It goes with what the helper is asked. */
function ownWords(pack) {
  const say = (name, label, placeholder) => field(name, label, { placeholder }, pack[name] || '', { onChange: (e) => {
    const text = e.target.value.trim();
    eachOnce(() => savePack(pack, (p) => ({ ...p, [name]: text })), 'Saved');
  } });
  const now = yearIn(pack.year);
  return el('div', { class: 'realm-ask' }, say('year', 'The year it is', 'for example 1492'), say('tone', 'Its mood, in a few words', 'for example grim, and magic is feared'),
    say('without', 'What is not in this world, with commas between', 'for example guns, orcs'),
    pack.year && el('p', { class: 'muted fine realm-year' }, now === null ? 'There is no number in that year, so the helper may be told of events that are still to come.' : `The helper is told of no event after the year ${now}.`));
}

const WHAT = (s) => (s.kind === 'free' ? 'free source' : s.kind === 'own' ? 'your own words' : s.official === true ? 'official' : 'unofficial');

function sourceList(pack) {
  const all = pack.sources || [];
  if (!all.length) return null;
  const many = (id) => pack.facts.filter((f) => saysOf(f).some((s) => s.from === id)).length;
  return el('ul', { class: 'realm-sources', 'aria-label': 'Where the facts are from' }, all.map((s) => {
    const n = many(s.id);
    return el('li', {}, el('span', { class: 'grow' }, el('strong', {}, s.name), ' ', el('span', { class: 'chip' }, WHAT(s)), ' ', el('span', { class: 'muted fine' }, `${n.toLocaleString('en')} ${n === 1 ? 'fact' : 'facts'}${s.on ? '' : ', waiting for you'}`)),
      s.kind === 'book' ? button(`official:${s.id}`, 'Official', () => once(key(`official:${s.id}`), () => savePack(pack, (p) => ({ ...p, sources: p.sources.map((x) => (x.id === s.id ? { ...x, official: x.official !== true } : x)) }))), { 'aria-pressed': String(s.official === true), 'aria-label': `${s.name} is an official book` }) : null,
      button(`on:${s.id}`, s.on ? 'In use' : 'Use it', () => once(key(`on:${s.id}`), () => savePack(pack, (p) => ({ ...p, sources: p.sources.map((x) => (x.id === s.id ? { ...x, on: !x.on } : x)) })), s.on ? 'It is not used now' : 'It is in use'), { 'aria-pressed': String(s.on === true), 'aria-label': `Use ${s.name}` }),
      button(`gone:${s.id}`, 'Remove', () => {
        if (window.confirm(`Remove ${s.name} from the pack?\n\nThe facts that only it has go with it.`)) once(key(`gone:${s.id}`), () => savePack(pack, (p) => withoutSource(p, s.id)), 'Removed from the pack');
      }, { 'aria-label': `Remove ${s.name}` }));
  }));
}

/* ---- more of them ---- */

/** One thing at a time. The pack it is for may not be on the screen any more when it is done. */
async function gather(pack, name, work) {
  if (view.busy) return;
  const mine = view;
  Object.assign(mine, { busy: name, said: '' });
  repaintDays();
  try {
    const { source, rows, said } = await work();
    if (!rows.length) mine.said = said || 'Nothing was found in it that looks like a place, a faction, a person, a god or a date.';
    else {
      const out = leftOut(await savePack(pack, (p) => withSource(p, source, rows)), rows);
      mine.said = `${said}${out ? ` ${out.toLocaleString('en')} did not fit: a pack holds ${MOST_FACTS.toLocaleString('en')}.` : ''}`;
    }
  } catch (err) { mine.said = err.message || String(err); }
  mine.busy = '';
  repaintDays();
}

async function askFree(setting) {
  let res;
  try {
    res = await fetch(`${serverBase()}/api/realm/facts`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeaders() }, body: JSON.stringify({ setting }) });
  } catch { throw new Error('The server is not answering. Free facts come by way of the DM\'s computer: start it with "python run.py".'); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `The free facts did not come (${res.status}).`);
  return data;
}

const free = (pack) => gather(pack, 'free', async () => {
  const got = await askFree(pack.setting);
  // Lines that came the last time and not now stay.
  const had = new Map(((await db.get('realms', pack.id)) || pack).facts.flatMap((f) => saysOf(f).filter((s) => s.from === 'free' && s.text).map((s) => [`${f.kind}\n${plain(f.name)}`, s])));
  return { source: { id: 'free', kind: 'free', name: 'Wikidata and Wikipedia', at: new Date().toISOString() }, rows: got.facts.map((f) => { const was = f.text ? null : had.get(`${f.kind}\n${plain(f.name)}`); return { ...f, text: f.text || was?.text || '', url: f.textUrl || was?.link || f.url }; }),
    said: `${got.facts.length.toLocaleString('en')} facts came. ${got.whole ? '' : 'Wikipedia asked to be left alone for a while, so some have only a name. Ask again later for the rest. '}Look at a few below, then press "Use it".` };
});

const readBook = (pack, book) => gather(pack, 'book', async () => {
  const read = await getAdventure(book.slug, book.name);
  if (read.status !== 200) throw new Error(read.error || 'The book could not be read.');
  const rows = factsIn(read);
  return { source: { id: `book-${book.slug}`, kind: 'book', doc: book.slug, name: book.name, at: new Date().toISOString() }, rows,
    said: `${rows.length.toLocaleString('en')} facts were found by the headings of ${book.name}. Look at a few below. Say whether the book is official, then press "Use it".` };
});

function wantShelf() {
  if (shelf) return;
  shelf = [];
  listShelf().then((got) => { shelf = onShelf(got).filter((b) => b.slug); repaintDays(); }, () => { shelf = null; });
}

function addPart(pack) {
  wantShelf();
  const books = [...(shelf || [])].sort((a, b) => (b.category === 'settings') - (a.category === 'settings') || a.name.localeCompare(b.name));
  const book = books.find((b) => b.slug === view.book) || books[0];
  const canFree = SETTINGS.find((s) => s.id === pack.setting)?.free;
  const busy = Boolean(view.busy);
  return el('div', { class: 'realm-add' },
    books.length ? el('div', { class: 'realm-ask' }, select('book', 'A book on your shelf', books.map((b) => [b.slug, b.name]), book.slug, (v) => { view.book = v; }),
      button('read', view.busy === 'book' ? 'Reading' : 'Take its facts', () => readBook(pack, books.find((b) => b.slug === view.book) || books[0]), { off: busy }))
      : fine('Add a book of this world under Books, and its places, factions and dates can be taken from it.'),
    canFree ? el('div', {}, button('free', view.busy === 'free' ? 'Asking. This can take a minute.' : 'Get the free facts', () => free(pack), { off: busy }),
      el('p', { class: 'muted fine' }, 'Asks Wikidata and Wikipedia for names and a few lines about each. They are told which world it is, and nothing of your campaign.')) : null,
    el('p', { class: 'fine', role: 'status' }, view.said),
    button('own', ['Write a fact yourself', el('span', { 'aria-hidden': 'true' }, view.ownOpen ? '\u00a0\u25b4' : '\u00a0\u25be')], () => { view.ownOpen = !view.ownOpen; repaintDays(); }, { 'aria-expanded': String(view.ownOpen) }),
    view.ownOpen ? ownPart(pack) : null);
}

function ownPart(pack) {
  const { own } = view;
  const typed = (name) => ({ onInput: (e) => { own[name] = e.target.value; } });
  return el('div', { class: 'realm-ask' }, select('own:kind', 'It is a', Object.entries(KINDS).map(([k, [one]]) => [k, one]), own.kind, (v) => { own.kind = v; }),
    field('own:name', 'Its name', { maxlength: 120 }, own.name, typed('name')), field('own:text', 'What is so', { rows: 3, maxlength: 420 }, own.text, typed('text')),
    field('own:from', 'Where it is from, if not from you', { maxlength: 80, placeholder: 'for example a wiki, or a book on paper' }, own.from, typed('from')),
    button('own:add', 'Add it', () => {
      if (!own.name.trim()) { toast('Give it a name first', 'warn'); return; }
      const row = { kind: own.kind, name: own.name, text: [own.text.trim(), own.from.trim() ? `(${own.from.trim()})` : ''].filter(Boolean).join(' ') };
      const year = own.kind === 'event' ? yearIn(own.name) : null;
      if (year !== null) row.year = year;
      // Taken out of the boxes at once: the next one can be typed while this is saved, and a redraw puts back what stands in them.
      const typedNow = { name: own.name, text: own.text };
      const boxes = (to) => { Object.assign(own, to); for (const k of ['name', 'text']) { const box = document.querySelector(`.realm-panel [data-keep='${key(`own:${k}`)}']`); if (box) box.value = own[k]; } };
      boxes({ name: '', text: '' });
      eachOnce(() => savePack(pack, (p) => addOwn(p, row, { name: 'You', at: new Date().toISOString() })), 'Added to the pack')
        .then((did) => { if (!did && view.own === own && !own.name && !own.text) boxes(typedNow); });
    }));
}

/* ---- looking things up ---- */

function lookPart(campaign, pack) {
  if (!pack.facts?.length) return null;
  const { rows, more } = found(pack, view.look);
  const live = new Map(factsOf(pack).map((f) => [f.id, f]));
  return el('div', { class: 'realm-look' },
    field('look', 'Look something up', { type: 'search', maxlength: 80, placeholder: 'a few letters of a name' }, view.look, { onInput: (e) => { view.look = e.target.value; repaintDays(); } }),
    el('p', { class: 'fine', role: 'status' }, view.look.trim() ? (rows.length ? more ? `The first ${rows.length}. There are ${more.toLocaleString('en')} more: type more letters.` : '' : 'Nothing of that name.') : ''),
    rows.length ? el('ul', { class: 'realm-facts' }, rows.map((f) => factRow(campaign, pack, f, live.get(f.id)))) : null);
}

function factRow(campaign, pack, f, used) {
  const out = pack.off?.[f.id] === true;
  const source = (id) => (pack.sources || []).find((s) => s.id === id);
  const says = (s) => {
    const from = source(s.from);
    const where = [from?.name, s.page ? `page ${s.page}` : ''].filter(Boolean).join(', ');
    return el('p', {}, [s.is, s.in?.length ? `in ${s.in.join(', ')}` : '', s.near?.length ? `next to ${s.near.join(', ')}` : ''].filter(Boolean).join(', '), s.is || s.in || s.near ? '. ' : '', s.text || '', ' ',
      el('span', { class: 'muted fine' }, s.link ? el('a', { href: s.link, target: '_blank', rel: 'noopener noreferrer' }, s.link.includes('wikipedia.org') ? 'Wikipedia, CC BY-SA 4.0' : 'Wikidata') : where));
  };
  const there = used && canBring(used) && inCampaign(campaign, used);
  const told = used && f.kind === 'event' && Number.isInteger(used.year) ? used.says.map((s) => s.text).find(Boolean) || f.name : '';
  const onLine = told && eventsOf(campaign).some((p) => lineOf(p) === told);
  return el('li', {}, el('div', { class: 'grow' }, el('strong', {}, f.name), ' ', el('span', { class: 'chip' }, KINDS[f.kind]?.[0] || 'fact'), saysOf(f).map(says)),
    used && canBring(used) ? button(`bring:${f.id}`, there ? 'In your campaign' : 'Bring into the campaign', () => once(key(`bring:${f.id}`), async () => {
      const saved = await changeCampaign(newest(campaign), (c) => bring(c, used));
      Object.assign(newest(campaign), { regions: saved.regions, factions: saved.factions });
    }, `${f.name} is in your campaign, hidden from players`), { off: there, 'aria-label': `${there ? 'In your campaign' : 'Bring into the campaign'}: ${f.name}` }) : null,
    told ? button(`event:${f.id}`, onLine ? 'On the timeline' : 'Put on the timeline', () => once(key(`event:${f.id}`), async () => keepEvent(await addEvent(campaign, told, { year: used.year })), 'On the timeline, hidden from players'),
      { off: onLine, 'aria-label': `${onLine ? 'On the timeline' : 'Put on the timeline'}: ${f.name}` }) : null,
    button(`out:${f.id}`, out ? 'Left out' : 'Leave out', () => once(key(`out:${f.id}`), () => savePack(pack, (p) => { const now = { ...p.off }; if (out) delete now[f.id]; else now[f.id] = true; return { ...p, off: now }; }), out ? `${f.name} is used again` : `${f.name} is not used`),
      { 'aria-pressed': String(out), 'aria-label': `Leave out ${f.name}` }));
}
