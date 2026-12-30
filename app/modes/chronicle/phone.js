/**
 * The Story on a phone: tonight's newest four things, one button to write, and four
 * doors. Behind them are the loose ends, the deeds, this hero's own night, and the
 * whole story with its filters. When a campaign is over and the DM gave them something
 * to keep of it, that stands on top. What the DM showed has a button of its own beside
 * Tonight, while there is any.
 *
 * chronicle.js reads the lines and hands over what is counted, saved and exported, so
 * nothing is worked out twice. What is kept here is only what somebody is writing.
 */

import { el, getState } from '../../core/store.js';
import { again } from '../../core/db.js';
import { CATEGORIES, READERS } from '../../core/events.js';
import { awardedDeeds, earnedDeeds } from '../../core/deeds.js';
import { nightsOf } from '../../core/chartdata.js';
import { handoutsOf, shownRecaps } from '../table/notes.js';
import { scene } from '../../ui/art.js';
import { classOf, crest } from '../../ui/classes.js';
import { door, doors, frame, isPhone, liveSheet, openPage, pageOf, pageTop, partsSwitch, scroller, sheetToo, switcher } from '../../ui/frame.js';
import { icon } from '../../ui/icons.js';
import { suggestForm, suggestedList } from '../../ui/suggest.js';
import { go } from '../../app.js';
import { endRow, endWords, plate } from './marks.js';
import { changeReaders, hasChoice, NOT_LOCKED, ownHero, readersOf, SHARED_BEFORE } from './readers.js';

export const storySwitch = () => partsSwitch('Story', [['chronicle', 'Chronicle'], ['rp', 'Roleplay']]);
const many = (n, one, more = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : more}`;
const readerName = (id) => READERS.find(([x]) => x === id)?.[1] || '';

/** The keyboard of a phone lies over the page and does not shrink it: a sheet with words to type stands on top of it. */
export function overTheKeys(sheet) {
  const box = [...document.querySelectorAll('.sheet-backdrop')].at(-1);
  const glass = window.visualViewport;
  if (!box || !glass) return sheet;
  const fit = () => { box.style.bottom = `${Math.max(0, Math.round(window.innerHeight - glass.height - glass.offsetTop))}px`; };
  glass.addEventListener('resize', fit);
  glass.addEventListener('scroll', fit);
  fit();
  return sheet.finally(() => { glass.removeEventListener('resize', fit); glass.removeEventListener('scroll', fit); });
}

/* ---------- the journal ---------- */

const drafts = new Map();         // hero -> { text, for }: a sheet can be shut by a slip of the thumb
const draftOf = (id) => drafts.get(id) || { text: '', for: 'dm' };
/** The same for the field of a wide screen, so that a tablet can be turned while somebody writes. */
export const journalDraft = { of: draftOf, keep: (id, what) => { drafts.set(id, { ...draftOf(id), ...what }); }, drop: (id) => { drafts.delete(id); } };
window.addEventListener('beforeunload', (e) => {
  if (![...drafts.values()].some((d) => d.text.trim())) return;
  e.preventDefault();
  e.returnValue = '';
});

const readersSwitch = (on, pick) => [
  el('div', { class: 's-readers' }, el('span', { class: 's-label' }, 'Who can read it?'), switcher('Who can read it', READERS, on, pick)),
  on === 'me' ? el('p', { class: 'fine readers-note', role: 'status' }, NOT_LOCKED) : null];

function write(p) {
  const id = getState().characterId;
  let busy = false;
  const keep = (what) => drafts.set(id, { ...draftOf(id), ...what });
  const sheet = liveSheet('Journal', (done) => {
    const draft = draftOf(id);
    const words = el('textarea', { class: 's-words', rows: '4', placeholder: 'What will you want to remember?', 'aria-label': 'Journal entry',
      'data-keep': 'chronicle:journal', onInput: (e) => { keep({ text: e.target.value }); add.disabled = busy || !e.target.value.trim(); } }, draft.text);
    const add = el('button', { type: 'button', class: 'act f-main', 'data-keep': 'journal:add', disabled: busy || !draft.text.trim(), onClick: async () => {
      busy = true;
      add.disabled = true;
      await p.record('journal', { text: draftOf(id).text.trim() }, 'Added to the chronicle', () => { drafts.delete(id); done(true); }, { for: draftOf(id).for });
      busy = false;
      sheetToo();
    } }, 'Add to tonight');
    return [words, ...readersSwitch(draft.for, (to) => { keep({ for: to }); sheetToo(); }), add, suggestedList()];
  });
  document.querySelector('.action-sheet .s-words')?.focus();
  overTheKeys(sheet).then(() => p.redraw());       // the button says that something is half written
}

/* ---------- one thing that happened ---------- */

/** Deeds by the line that earned them. The DM's word names no line, so it is looked for: the same hero's, in the same night. */
function deedsOn(events, story, hero) {
  const on = new Map();
  if (!hero) return on;
  const night = new Map(nightsOf(story).flatMap((n) => n.events.map((e) => [e.id, n.n])));
  const own = events.filter((e) => e.characterId === hero && e.type !== 'deed_awarded');
  const given = events.filter((e) => e.type === 'deed_awarded' && e.characterId === hero);
  const when = new Map(earnedDeeds(own).map((d) => [d.id, d.earnedAt]));
  for (const d of awardedDeeds(events, hero)) {
    const award = given.find((e) => e.payload?.deed === d.id);
    const n = night.get(award?.id);
    const at = own.filter((e) => e.ts === when.get(d.id) && e.ts <= award.ts && n && night.get(e.id) === n);
    const by = at.find((e) => e.type === 'kill') || at.at(-1);
    if (by) on.set(by.id, { ...d, award: award.id });
  }
  return on;
}

/** One swing writes a line for the attack, the damage and the kill. On the first page that is one thing: the last word of it. */
const BLOW_MS = 2000;
const loudness = (ev, notable) => (notable(ev) ? 3 : ['damage_dealt', 'damage_taken', 'healed'].includes(ev.type) ? 2 : ev.type === 'attack' || ev.type === 'spell_cast' ? 1 : 0);
function thingsOf(list, p) {
  const out = [];
  for (const x of p.handfuls(list)) {               // newest first
    const was = out.at(-1);
    const { ev } = x;
    if (ev?.cat === 'combat' && was?.ev?.cat === 'combat' && ev.type !== 'roll' && was.ev.type !== 'roll' && ev.characterId === was.ev.characterId
      && Math.abs(Date.parse(was.of.at(-1).ts) - Date.parse(ev.ts)) <= BLOW_MS) {
      was.of.push(ev);
      if (loudness(ev, p.isNotable) > loudness(was.ev, p.isNotable)) was.ev = ev;
    } else out.push({ ...x, of: x.rolls || [ev] });
  }
  return out;
}

/** The newest `most`, without the news of a deed that stands on one of them already. */
function newest(things, on, most) {
  for (let n = most; ; n += 1) {
    const some = things.slice(0, n);
    const told = new Set(some.flatMap((x) => x.of).map((e) => on.get(e.id)?.award));
    const left = some.filter((x) => !(x.of.length === 1 && told.has(x.of[0].id)));
    if (left.length >= most || n >= things.length) return left;
  }
}

/** All that was written: the line's own words are cut at some length. */
const wordsOf = (ev, p) => (ev.type === 'journal' && ev.payload?.text ? String(ev.payload.text) : p.say(ev));
const READ = ['journal', 'word', 'secret_learned', 'secret_used'];
/** A line of words opens: all of it, and who may read it. Whoever wrote it may change that here. */
function openLine(ev, p) {
  const mine = hasChoice(ev) && ev.characterId === ownHero();
  let to = readersOf(ev);
  let busy = false;
  const name = { journal: 'Journal', word: 'A word' }[ev.type] || 'A secret';
  const sheet = liveSheet(name, (done) => {
    const save = mine && el('button', { type: 'button', class: 'act f-main', 'data-keep': 'line:save', disabled: busy || to === readersOf(ev), onClick: async () => {
      busy = true;
      save.disabled = true;
      if (await changeReaders(ev, to)) { done(true); await p.again(); }
      busy = false;
      sheetToo();
    } }, 'Change who can read it');
    return [el('p', { class: 's-whole' }, wordsOf(ev, p)),
      ...(mine ? [...readersSwitch(to, (x) => { to = x; sheetToo(); }), ev.for ? null : el('p', { class: 'fine' }, SHARED_BEFORE), save] : []),
      ...(mine && ev.type === 'journal' ? [suggestForm({ key: `${ev.id}:${ev.ts}`, label: 'Suggest this to the DM', text: String(ev.payload?.text || ''), after: p.redraw }), suggestedList()] : [])];
  });
  overTheKeys(sheet);
}

/** One row. `brief`: a handful of rolls is not a fold. */
function thingRow(x, p, { on, people, hero, brief = false }) {
  const first = x.rolls?.[0] || x.ev;
  const other = first.characterId && first.characterId !== hero ? people.get(first.characterId) : null;
  const best = x.rolls && Math.max(...x.rolls.map((r) => Number(r.payload?.total) || 0));
  const words = x.rolls ? `${x.rolls.length} rolls, the best ${best}` : wordsOf(x.ev, p);
  const deeds = x.of.map((e) => on.get(e.id)).filter(Boolean);
  const opens = !x.rolls && READ.includes(x.ev.type) && (x.ev.type !== 'journal' || hasChoice(x.ev));
  const said = other?.name && !x.rolls && String(words).startsWith(other.name);
  const row = el(opens ? 'button' : 'div', { class: `f-row s-thing${p.isNotable(first) && !x.rolls ? ' is-notable' : ''}`, 'data-type': first.type,
    ...(opens ? { type: 'button', 'aria-haspopup': 'dialog', 'data-keep': `line:${x.ev.id}`, onClick: () => openLine(x.ev, p) } : {}) },
  plate(x.rolls ? 'roll' : first.type, first.cat),
  el('span', { class: 'f-row-words' },
    el('span', { class: `s-said${opens ? ' is-brief' : ''}` }, other && !said ? el('strong', {}, `${other.name}: `) : null, words),
    ...deeds.map((d) => el('span', { class: 's-deed' }, `Deed: ${d.title}`)),
    el('small', {}, [p.clock(first.ts), !x.rolls && hasChoice(x.ev) && readerName(readersOf(x.ev))].filter(Boolean).join(', '))));
  if (!x.rolls || brief) return el('li', {}, row);
  return el('li', {}, el('details', { class: 's-rolls', 'data-keep': `rolls:${x.rolls.at(-1).ts}`, 'data-opened': 'false' }, el('summary', {}, row),
    el('ul', {}, x.rolls.map((r) => el('li', {}, p.say(r))))));
}

const peopleNow = () => new Map((getState().characters || []).map((c) => [c.id, c]));

/* ---------- the first page ---------- */

const WHEN = { tonight: 'Tonight', last: 'Last night' };

function hub(p) {
  const { hero, story, range, part } = p.newest;
  const people = peopleNow();
  // Their own evening, what the world did, and what mattered of everybody else's.
  const mine = part.filter((e) => !hero || e.characterId === hero || (e.characterId ? p.isNotable(e) : e.cat === 'session' || (e.cat === 'world' && p.isNotable(e))));
  const on = deedsOn(p.events, story, hero);
  // What they keep of a campaign that is over takes the place of one of the four.
  const four = newest(thingsOf([...mine].reverse(), p), on, p.kept.length ? 3 : 4);
  const night = range === 'all' ? null : nightsOf(story).find((n) => n.events.includes(part[0]));
  const ends = p.threads();
  const deeds = awardedDeeds(p.events, hero);
  const numbers = p.numbers();
  const { length: count } = p.events;
  const from = shownRecaps(p.campaign).length + handoutsOf(p.campaign).length;
  const to = (id) => () => openPage('chronicle', id, p.redraw);
  const half = draftOf(hero).text.trim();
  const may = !hero || Boolean(ownHero());
  return frame('story', { label: 'Story',
    top: [el('h2', { class: 'f-title' }, 'Story'), storySwitch()],
    look: [
      p.kept.length ? el('button', { type: 'button', class: 'f-row s-kept', 'data-door': 'kept', 'data-keep': 'door:kept', onClick: to('kept') }, icon('scroll', 22),
        el('span', { class: 'f-row-words' }, el('span', { class: 's-said' }, el('strong', {}, 'What you keep')), el('small', {}, p.kept.join(', ')))) : null,
      el('div', { class: 's-head' }, el('h3', { class: 'f-head' }, WHEN[range] || 'Lately', ' ',
        el('small', {}, [night && `Session ${night.n}.`, four.length ? 'Newest first' : ''].filter(Boolean).join(' '))),
      from ? el('button', { type: 'button', class: 'f-quiet', 'data-door': 'dm', 'data-keep': 'door:dm', onClick: to('dm') }, 'From the DM', el('span', { class: 's-count' }, String(from))) : null),
      four.length ? el('ul', { class: 'f-rows' }, four.map((x) => thingRow(x, p, { on, people, hero, brief: true })))
        : el('div', { class: 'art-none s-none' }, scene('empty', 'no-record'), el('p', { class: 'fine' }, 'Nothing here yet. What you do in the app is written down by itself.')),
      mine.length > four.length || story.length > part.length ? el('div', { class: 's-more' }, el('button', { type: 'button', class: 'f-link', 'data-keep': 'story:earlier', onClick: to('whole') }, 'Earlier')) : null],
    act: [
      may ? el('button', { type: 'button', class: 's-write', 'data-keep': 'story:write', 'aria-haspopup': 'dialog', onClick: () => write(p) }, icon('pen', 22),
        half ? el('span', {}, el('strong', {}, 'Go on writing: '), half) : el('span', {}, 'Write in your journal'))
        : el('p', { class: 'fine s-other' }, 'Only the player of this hero writes here. You can read it.'),
      doors(
        door({ id: 'ends', label: 'Loose ends', pic: 'knot', sub: ends.length ? `Newest: ${endWords(ends[0])[0]}` : 'Nothing open', mark: ends.length || null, onClick: to('ends') }),
        door({ id: 'deeds', label: 'Deeds', pic: 'medal', sub: deeds.length ? `Newest: ${deeds.at(-1).title}` : 'None earned yet', mark: deeds.length || null, onClick: to('deeds') }),
        door({ id: 'night', label: 'Your night', pic: 'die', sub: numbers.slice(0, 2).map((n) => `${n.value.toLocaleString()} ${n.label}`).join(', ') || 'Nothing to count tonight', onClick: to('night') }),
        door({ id: 'whole', label: 'Whole story', pic: 'scroll', sub: `${many(count, 'thing')}, and Share`, onClick: to('whole') }))],
  });
}

/* ---------- behind the doors ---------- */

/** A choice from a list, in a sheet. A press makes it and shuts the sheet. */
function choose(title, items, on, pick) {
  liveSheet(title, (done) => el('ul', { class: `f-rows s-choose${items.length > 6 && items.every((x) => !x[2]) ? ' is-two' : ''}` }, items.map(([id, words, pic]) => el('li', {},
  el('button', { type: 'button', class: 'f-row', 'aria-pressed': String(id === on), onClick: () => { done(id); pick(id); } }, pic || null, el('span', { class: 'f-row-words' }, words),
    id === on ? el('span', { class: 'f-tag' }, 'Now') : null)))));
  document.querySelector('.s-choose [aria-pressed="true"]')?.focus();
}

const EXPORTS = [['md', 'Export for DM (Markdown)', 'It leads with the loose ends, because each one is a hook.'], ['html', 'Printable HTML', 'The same, to print or to read in a browser.'], ['json', 'Raw JSON', 'Every line as it is stored, for a computer.']];
const share = (p) => liveSheet('Share your story', (done) => [
  el('p', { class: 'fine' }, 'Each makes a file on this phone. Lines that only you may read are left out.'),
  ...EXPORTS.flatMap(([id, words, sub]) => [el('button', { type: 'button', class: `act f-main${id === 'md' ? '' : ' ghost'}`, onClick: () => { done(true); p.exportAs(id); } }, words), el('p', { class: 'fine' }, sub)])]);

/** Another choice is another list, and it begins at its newest line. The scroll is told at once, for the place is kept by it. */
function fromTheTop(change) {
  const list = document.querySelector('.s-list');
  if (list) { list.scrollTop = 0; list.dispatchEvent(new Event('scroll')); }
  change();
}

function wholePage(p) {
  const { shown, total, groups } = p.whole();
  const { who, filter } = p;
  const people = peopleNow();
  const name = who.on === who.everyone ? 'Everyone' : people.get(who.on)?.name || 'This hero';
  const hero = who.on === who.everyone ? null : who.on;
  const on = deedsOn(p.events, p.newest.story, getState().characterId);
  const told = new Set(shown.map((e) => on.get(e.id)?.award).filter(Boolean));
  const kinds = [['', 'All'], ...Object.entries(CATEGORIES)];
  const pickWho = () => choose('Whose story', [...who.heroes.map((h) => [h.id, h.name, crest(classOf(people.get(h.id)), { size: 28 })]), [who.everyone, 'Everyone']], who.on, (id) => fromTheTop(() => who.pick(id)));
  const mark = (type, words, said) => el('button', { type: 'button', class: 'f-quiet', onClick: () => p.record(type, { at: new Date().toISOString() }, said) }, words);
  return [
    el('div', { class: 's-filters', role: 'group', 'aria-label': 'Show' },
      el('button', { type: 'button', class: 'f-quiet', 'aria-pressed': String(filter.notableOnly), 'data-keep': 'story:notable', onClick: () => fromTheTop(() => p.filterBy({ notableOnly: !filter.notableOnly })) }, 'Notable only'),
      el('button', { type: 'button', class: 'f-quiet', 'aria-haspopup': 'dialog', 'data-keep': 'story:kind', onClick: () => choose('Kind', kinds, filter.cat || '', (id) => fromTheTop(() => p.filterBy({ cat: id || null }))) }, `Kind: ${filter.cat ? CATEGORIES[filter.cat] : 'all'}`),
      el('button', { type: 'button', class: 'f-quiet s-whose', 'aria-haspopup': 'dialog', 'aria-label': `Whose story: ${name}`, 'data-keep': 'story:whose', onClick: pickWho }, name)),
    scroller('chronicle:whole', { class: 's-list' },
      ownHero() || !getState().characterId ? el('div', { class: 's-marks' }, mark('session_start', 'Mark session start', 'Session marked'), mark('session_end', 'Mark session end', 'Session closed')) : null,
      shown.length ? null : el('div', { class: 'art-none s-none' }, scene('empty', 'no-record'), el('p', { class: 'fine' }, filter.cat || filter.notableOnly ? 'Nothing of this kind.' : 'Nothing logged yet.')),
      groups.flatMap((g) => [el('h3', { class: 'f-head s-session' }, g.n ? `Session ${g.n}` : g.day || 'No date', ' ', g.n && g.day ? el('small', {}, g.day) : null),
        el('ul', { class: 'f-rows' }, p.handfuls(g.list.filter((e) => !told.has(e.id))).map((x) => thingRow({ ...x, of: x.rolls || [x.ev] }, p, { on, people, hero })))]),
      total > shown.length ? el('div', { class: 's-more' }, el('button', { type: 'button', class: 'act ghost f-main', 'data-keep': 'story:more', onClick: p.earlier }, `Show earlier (${(total - shown.length).toLocaleString()} more)`)) : null)];
}

let sheet = null;                 // modes/sheet/sheet.js, which draws a hero's own evening
function nightPage(p) {
  const { tonight, panel } = p.recapPanel();
  const box = el('div', { class: 's-night' }, sheet?.myNight());
  if (!sheet) {
    again(() => import('../sheet/sheet.js')).then((m) => { sheet = m; box.replaceChildren(m.myNight() || ''); })
      .catch(() => box.replaceChildren(el('p', { class: 'fine' }, 'Your blows and your luck did not load. Open this page again.')));
  }
  // With tonight on, those two charts are in the box already.
  return [panel(tonight ? ['d20', 'damage'] : []), box];
}

function endsPage(p) {
  const ends = p.threads();
  return ends.length ? [el('p', { class: 'fine f-lead' }, 'Begun and not ended. Settling one is done in Roleplay.'), el('ul', { class: 'f-rows' }, ends.map((t) => endRow(t)))]
    : el('p', { class: 'fine f-lead' }, 'Nothing open. Make a promise or meet someone in Roleplay.');
}

const PAGES = {
  kept: ['What you keep', (p) => p.keptPage() || el('p', { class: 'fine f-lead' }, 'The DM has taken it back.')],
  ends: ['Loose ends', endsPage, (p) => el('button', { type: 'button', class: 'act f-main', onClick: () => go('rp') }, p.threads().length ? 'Settle one in Roleplay' : 'Go to Roleplay')],
  deeds: ['Deeds', (p) => p.deedsPanel()],
  night: ['Your night', nightPage],
  whole: ['Whole story', wholePage, null, (p) => el('button', { type: 'button', class: 'f-quiet', 'aria-haspopup': 'dialog', onClick: () => share(p) }, 'Share')],
  dm: ['From the DM', (p) => [p.lastTimePanel(), p.handoutsPanel()].some(Boolean) ? [p.lastTimePanel(), p.handoutsPanel()] : el('p', { class: 'fine f-lead' }, 'The DM shows nothing here now.')],
};

export function storyPhone(p) {
  const id = pageOf('chronicle');
  queueMicrotask(sheetToo);
  if (!PAGES[id]) return hub(p);
  const [title, body, foot, side] = PAGES[id];
  const own = id === 'whole';
  return frame(`chronicle:${id}`, { label: title, top: pageTop('chronicle', 'Story', title, p.redraw, side?.(p)), scroll: !own,
    look: own ? el('div', { class: 'f-board' }, body(p)) : id === 'ends' ? body(p) : el('div', { class: 's-page' }, body(p)), foot: foot?.(p) || null });
}
