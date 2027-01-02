/**
 * An adventure, looked over before it comes into the campaign: its parts as a
 * tree with ticks, its stat blocks, its items and the people among them. It
 * takes the place of the Deck while it is open. What each becomes is in
 * core/adventure.js.
 *
 * All that is changed here is in `open`, from the moment it is typed, so a
 * redraw, news or a save that failed loses nothing of it.
 */

import { el, inWords, keepsPlace, toast } from '../../core/store.js';
import { getAdventure } from '../../core/shelf.js';
import { AIMS, FOLK } from '../../core/moves.js';
import { correctRead, correctReview, speller, textsOfReview } from '../../core/spellings.js';
import { beastsFor, bringIn, canStand, linkAgain, tidyStands, hasOf, heldOf, joined, mapPages, moved, reviewOf, settle, span, takeBack } from '../../core/adventure.js';
import { sheetPrompt, showSheet } from '../../ui/kit.js';
import { prose } from '../../ui/prose.js';
import { cleanTitle, foundCampaign } from './founding.js';
import { openInBook } from './shared.js';
import { benchBehind } from './bench.js';
import { castOf, changeCampaign } from '../../core/campaign.js';
import { db } from '../../core/db.js';
import { allPages } from '../../core/pages.js';
import { openGaps, scenesIn, screenOf } from '../../core/screen.js';
import { go as openPlace, runScreen } from '../../app.js';
import { forgetBook } from '../../core/books-read.js';
import * as life from '../../ui/life-row.js';
import { keepVoice } from './voice.js';
import { checked, namesBlock, rightWords } from './names-check.js';
import { lackingBox, lackingOf } from './lacking-box.js';
import { asOne } from '../../core/people-found.js';
import { frameIt, offerIn, unframe } from '../../core/read-aloud.js';
import { answersIn, answersOf, asFound, inWordsOf, keepOf, layAnswers, withChanges } from '../../core/book-answers.js';

let open = null;     // { book, name, review, held, error, into, title, row, busy, done }
let draws = () => {};

export const reviewing = () => open !== null;
const n = (count, one, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;

/** The list of a book that is not open, to be counted (bring-in.js). `read` is the answer of getAdventure(). */
export const countBook = (read, { doc, name }) => reviewOf(read, { book: doc, name: cleanTitle(name || doc) });

/** Open the review of one book. `redraw` paints the Deck. */
export async function openReview({ book, name, campaign, redraw }) {
  draws = redraw;
  benchBehind();
  // Come back to while it is being looked over: as it was left.
  if (open?.book === book && !open.error && !open.done) { redraw(); return; }
  const mine = { book, name: cleanTitle(name || book), review: null, into: campaign ? 'here' : 'new', title: '', row: null };
  open = mine;
  redraw();
  try {
    const read = await getAdventure(book, mine.name);
    if (read.status !== 200) throw new Error(read.error === 'not found' ? 'That book is not on the shelf any more.' : read.error || 'The book could not be read.');
    mine.read = read;
    mine.review = await reviewOf(read, { book, name: mine.name });
    mine.title = mine.review.title;
    mine.held = await heldOf(campaign, book);
    const { root } = mine.held;
    // What was said of this book before holds again: with the book, and on the page of it in this campaign.
    mine.found = asFound(mine.review);
    // When they cannot be read nothing is kept either, or the few of today would stand in their place.
    const kept = await answersOf(book).catch(() => { mine.unread = true; return null; });
    // The later one wins: what is kept with the book has what was said on the page too.
    const both = (k) => [...(root?.[k] || []), ...(kept?.[k] || [])];
    Object.assign(mine, layAnswers(mine.review, { ...kept, spellings: [...new Map(both('spellings').map((f) => [`${f.from}\n${f.to}`, f])).values()], twoNames: both('twoNames'), stands: both('stands') }));
    mine.kept = JSON.stringify(toKeep(mine));
    // After the corrections: the pages have them too.
    settle(mine.review.rows, mine.held);
    mine.met = new Set(castOf(await db.list('npcs'), campaign).map((p) => String(p.name || '').toLowerCase()));
    mine.beasts = await beastsFor(campaign, book);
    mine.right = await rightWords();
    lookAtNames(mine);
    lookForLacking(mine);
  } catch (err) { mine.error = err.message || String(err); }
  if (open === mine) draws();
}

/* ---- what the DM says of it is kept with the book ---- */

const toKeep = ({ review, found, lost }) => ({ answers: [...answersIn(review, found), ...(lost || [])], spellings: review.spellings || [], twoNames: review.twoNames || [], stands: review.stands || [] });
/** Keep it, if anything is new. It is a help for the next time, so nothing waits for it. */
function remember(mine) {
  clearTimeout(mine?.soon);
  if (!mine?.review || !mine.found || mine.busy || mine.unread) return Promise.resolve();
  const now = toKeep(mine);
  const text = JSON.stringify(now);
  if (text === mine.kept) return Promise.resolve();
  const was = mine.kept;
  mine.kept = text;
  return keepOf(mine.book, mine.name, (there) => withChanges(there, JSON.parse(was), now)).catch(() => { mine.kept = was; });
}
function rememberSoon() {
  const mine = open;
  if (!mine?.found || mine.done) return;
  clearTimeout(mine.soon);
  mine.soon = setTimeout(() => remember(mine), 700);
}

function answersPart({ fits, lost, book, name, busy, unread }) {
  if (unread) return [el('p', { role: 'alert', class: 'adv-lacks' }, 'What you said about this book before could not be read, so nothing you say now is kept for the next time. Close this and open it again.')];
  if (!fits && !lost?.length) return [];
  const again = async () => { await keepOf(book, name, () => ({ answers: [], spellings: [], twoNames: [], stands: [] })); const was = open; clearTimeout(was.soon); open = null; openReview({ ...was, redraw: draws }); };
  return [fits ? el('div', { class: 'strip', 'data-answers': String(fits) }, el('span', { class: 'grow' }, `${n(fits, 'answer')} you gave about this book before ${fits === 1 ? 'is' : 'are'} on it already.`),
    el('button', { type: 'button', class: 'act ghost small', disabled: Boolean(busy), 'data-keep': 'adv-forget', onClick: () => { if (window.confirm('Forget all you said about this book? The review begins anew. What is in your campaigns stays.')) again().catch((err) => toast(err.message || String(err), 'bad')); } }, 'Forget them')) : null,
  lost?.length ? el('details', { class: 'desk-fold', 'data-keep': 'adv-lost', 'data-opened': 'false' }, el('summary', {}, `No longer fits (${lost.length})`),
    el('p', { class: 'muted fine' }, 'The book was read anew, and these are not in it as they were.'), el('ul', {}, lost.map((a) => el('li', { class: 'fine' }, inWordsOf(a)))),
    el('button', { type: 'button', class: 'act ghost small', disabled: Boolean(busy), onClick: () => { open.lost = []; draws(); } }, 'Let go of these')) : null].filter(Boolean);
}

function shut() { remember(open); open = null; draws(); }

/* ---- creatures without a stat block ---- */

function lookForLacking(mine) {
  const { rows, monsters } = mine.review;
  const own = monsters.flatMap((m) => [m.record.name, m.person].filter(Boolean));
  mine.lacking = lackingOf(rows.filter((r) => !r.front).flatMap((r) => r.blocks.map((b) => ({ text: b.text, at: r.key, page: r.page }))), mine.beasts, own);
}
function lackingPart({ review, lacking, beasts }, campaign) {
  const own = review.monsters.filter((m) => m.on).map((m) => m.record);
  if (!lacking?.length && !review.stands?.length) return [];
  const level = Number(/\d+/.exec(review.levels)?.[0]) || 3;
  return [el('h4', {}, 'Creatures without a stat block'), lackingBox({ rows: lacking, beasts: [...own, ...beasts], stands: review.stands || [], level, campaign: open.into === 'here' ? campaign : null,
    busy: Boolean(open.busy), all: open.allLacking, redraw: draws, onAll: () => { open.allLacking = true; draws(); },
    onPick: (r, to, made) => { if (made) open.beasts = [made, ...open.beasts.filter((m) => m.id !== made.id)]; review.stands = tidyStands([...(review.stands || []), { name: r.name, to }]); draws(); } })];
}

/* ---- names that are written in more than one way ---- */

function lookAtNames(mine) { mine.names = checked(textsOfReview(mine.review), mine.right, mine.review.twoNames); }

/** Put names right in all of the review. The one before stays in hand, for "Undo". */
function putRight(fixes) {
  const mine = open;
  if (!mine || mine.busy) return;
  const was = structuredClone(mine.review);
  const title = mine.title === was.title;
  correctReview(mine.review, fixes);
  if (title) mine.title = mine.review.title;
  lookAtNames(mine);
  mine.before = { was, now: JSON.stringify(mine.review) };
  draws();
}

function undoNames() {
  const { was, now } = open.before;
  if (JSON.stringify(open.review) !== now && !window.confirm('Undo the last correction? What you ticked and changed since goes with it.')) return;
  if (open.title === open.review.title) open.title = was.title;
  open.review = was;
  open.before = null;
  lookAtNames(open);
  draws();
}

/** A new name for one thing, and the question whether the rest of the book should follow. */
async function renamed(old) {
  const name = (await sheetPrompt({ title: 'Rename', label: 'New name', value: old }))?.trim().slice(0, 120);
  if (!name || name === old) return null;
  const fix = [{ from: old, to: name }];
  const put = speller(fix);
  const places = textsOfReview(open.review).filter((t) => put(t.text) !== t.text).length;
  const all = places > 1 && window.confirm(`Write ${name} for ${old} in the rest of the book too? The old name stands in ${places} places.`);
  if (all) { putRight(fix); return null; }
  return name;
}

/* ------------------------------------------------------------------ */

const inNow = (row) => open.into === 'here' && Boolean(open.held) && row.holds.every((k) => open.held.keys.has(k));

/** Tick a part, and all that is inside it. */
function tick(i, on) {
  const { rows } = open.review;
  for (let j = i; j < i + span(rows, i); j += 1) rows[j].on = on;
  draws();
}

/** Another list of rows, with the row that was open still open. */
function put(rows, row) {
  if (!rows) return;
  open.review.rows = rows;
  open.row = row;
  draws();
}

const block = (b) => el('div', { class: b.kind === 'text' ? 'adv-text' : `adv-box is-${b.kind}` },
  b.kind === 'text' ? null : el('span', { class: 'eyebrow' }, b.kind === 'read' ? 'Read aloud' : 'Aside'), b.title ? el('strong', {}, b.title) : null, prose(b.text));

function rowOf(row, i, rows) {
  const id = `adv-${i}`;
  const isOpen = open.row === row.key;
  const here = inNow(row);
  const boxes = row.blocks.filter((b) => b.kind === 'read').length;
  const box = el('li', { class: `adv-row${row.on ? '' : ' is-out'}`, style: `--in:${Math.min(row.depth, 5)}`, 'data-row': row.key },
    el('div', { class: 'adv-head' },
      el('label', { class: 'adv-tick' }, el('input', { type: 'checkbox', checked: row.on, disabled: open.busy, 'data-keep': `${id}-on`,
        onChange: (e) => { const { checked } = e.target; e.target.defaultChecked = checked; tick(i, checked); } }), el('span', {}, row.title)),
      el('span', { class: 'muted fine' }, [here && `In the World book already${open.held.inside?.has(row.holds[0]) ? `, on ${open.held.inside.get(row.holds[0]).name}` : ''}`, row.page && `page ${row.page}`, boxes && `${n(boxes, 'box', 'boxes')} to read aloud`].filter(Boolean).join(', ')),
      el('button', { type: 'button', class: 'act ghost small', 'aria-expanded': String(isOpen), 'aria-label': `${isOpen ? 'Close' : 'Look at'} ${row.title}`,
        disabled: open.busy, onClick: () => { open.row = isOpen ? null : row.key; draws(); } }, isOpen ? 'Close' : 'Look')));
  if (!isOpen) return box;
  const act = (words, can, fn) => el('button', { type: 'button', class: 'act ghost small', disabled: !can || open.busy, onClick: fn }, words);
  const stand = (way) => { for (let j = i + span(rows, i) - 1; j >= i; j -= 1) rows[j].depth += way; draws(); };
  // Main is drawn again with every page of another book that is read: whoever reads here stays at their line.
  const text = row.blocks.length ? keepsPlace(`adv-read:${open.book}:${row.key}`, el('div', { class: 'adv-read', tabindex: '0', role: 'region', 'aria-label': `The text of ${row.title}`, 'data-keep': `adv-read:${row.key}` }, row.blocks.map(block)))
    : el('p', { class: 'muted fine' }, row.bare ? 'A heading with nothing under it, so it is not ticked.' : 'A title with no text of its own.');
  const offer = row.aloud ? null : offerIn(row);
  box.append(el('div', { class: 'adv-more' },
    el('label', { class: 'field', for: `${id}-name` }, 'Name'),
    el('input', { id: `${id}-name`, type: 'text', maxlength: '200', value: row.title, 'data-keep': `adv-name:${row.key}`, disabled: open.busy,
      onInput: (e) => { if (!e.target.value.trim()) return; row.title = e.target.value; box.querySelector('.adv-tick span').textContent = row.title; } }),
    el('div', { class: 'btnrow' },
      act('Move up', moved(rows, i, -1), () => put(moved(rows, i, -1), row.key)), act('Move down', moved(rows, i, 1), () => put(moved(rows, i, 1), row.key)),
      act('Put inside the one above', canStand(rows, i, 1), () => stand(1)), act('Take out one step', canStand(rows, i, -1), () => stand(-1)),
      act('Join with the one above', i > 0, () => put(joined(rows, i), rows[i - 1].key))),
    offer ? el('div', { class: 'strip' }, el('span', { class: 'grow fine' }, 'The first words speak to the players. Was there a frame round them in the book?'), act('Read aloud', true, () => { frameIt(row); draws(); })) : null,
    row.aloud ? el('div', { class: 'btnrow' }, act('Not to read aloud', true, () => { unframe(row); draws(); })) : null,
    text));
  return box;
}

function foeOf(m, i) {
  const { record: r } = m;
  const says = [r.crText !== '?' && `CR ${r.crText}`, r.ac !== null && `AC ${r.ac}`, r.hp !== null && `${r.hp} hit points`, m.page && `page ${m.page}`].filter(Boolean).join(', ');
  return el('li', { class: `adv-row${m.on ? '' : ' is-out'}` }, el('div', { class: 'adv-head' },
    el('label', { class: 'adv-tick' }, el('input', { type: 'checkbox', checked: m.on, disabled: open.busy, 'data-keep': `adv-foe-${i}`,
      onChange: (e) => { m.on = e.target.checked; draws(); } }), el('span', {}, r.name)),
    el('span', { class: 'muted fine' }, says),
    el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Look at ${r.name}`, onClick: async () => {
      const { statBlock } = await import('./world.js');
      showSheet(r.name, () => statBlock(r));
    } }, 'Look'),
    el('button', { type: 'button', class: 'act ghost small', disabled: open.busy, 'aria-label': `Rename ${r.name}`, onClick: async () => {
      const name = await renamed(r.name);
      if (!name) return;
      r.name = name;
      draws();
    } }, 'Rename')),
  m.missing.length ? el('p', { class: 'fine adv-lacks' }, `The book did not say, or it could not be read: ${m.missing.join(', ')}.`) : null,
  m.person ? el('label', { class: 'adv-tick is-under' }, el('input', { type: 'checkbox', checked: m.asPerson && m.on, disabled: open.busy || !m.on,
    'data-keep': `adv-person-${i}`, onChange: (e) => { m.asPerson = e.target.checked; draws(); } }),
  el('span', {}, `Also among your people: ${m.person}`)) : null);
}

/** All the front matter, in or out, in one go. */
function frontLine(rows) {
  const front = rows.filter((r) => r.front);
  if (!front.length) return null;
  const on = front.some((r) => r.on);
  return el('div', { class: 'strip' }, el('span', { class: 'grow' }, `${n(front.length, 'part is', 'parts are')} about running the book and not the story: ${
    on ? 'some are ticked.' : 'left out.'}`), el('button', { type: 'button', class: 'act ghost small', disabled: open.busy,
    onClick: () => { for (const r of front) r.on = !on; draws(); } }, on ? 'Leave them out' : 'Bring them in too'));
}

/** Parts that begin with words to the players and have no frame: each has its own press, and here is one for all. */
function aloudLine(rows) {
  const some = rows.filter((r) => r.on && !r.aloud && offerIn(r));
  if (!some.length) return null;
  return el('div', { class: 'strip', 'data-aloud': String(some.length) }, el('span', { class: 'grow' }, `${n(some.length, 'part begins', 'parts begin')} with words that speak to the players, and the frame round them was not found: ${
    inWords(some.slice(0, 3).map((r) => r.title))}${some.length > 3 ? ' and more' : ''}.`),
  el('button', { type: 'button', class: 'act ghost small', disabled: Boolean(open.busy), 'data-keep': 'adv-aloud', onClick: () => { some.forEach(frameIt); draws(); } }, some.length > 1 ? 'Make them read aloud' : 'Make it read aloud'));
}

/* ---- the people ---- */

function personRow(p, i) {
  const { people } = open.review;
  const had = open.into === 'here' && open.met?.has(p.name.toLowerCase());
  const busy = Boolean(open.busy);
  const other = people.find((x) => x !== p && p.maybe.includes(x.key));
  const at = open.review.rows.find((r) => r.holds.includes(p.where[0]));
  return el('li', { class: `adv-row${p.on ? '' : ' is-out'}`, 'data-person': p.key }, el('div', { class: 'adv-head' },
    el('label', { class: 'adv-tick' }, el('input', { type: 'checkbox', checked: p.on, disabled: busy, 'data-keep': `adv-who-${p.key}`, onChange: (e) => { p.on = e.target.checked; draws(); } }), el('span', {}, p.name)),
    el('span', { class: 'muted fine' }, [had && 'You have one of this name, and they stay as they are', p.role, at && `in ${at.title}`, p.foe && `stat block: ${p.foe.name}`].filter(Boolean).join(', ')),
    el('button', { type: 'button', class: 'act ghost small', disabled: busy, 'aria-label': `Rename ${p.name}`, onClick: async () => { const name = await renamed(p.name); if (name) { p.name = name; draws(); } } }, 'Rename')),
  p.on || i < 0 ? p.said.slice(0, 2).map((s) => el('p', { class: 'fine' }, s.text, s.page ? el('span', { class: 'muted' }, ` Page ${s.page}.`) : null)) : null,
  other ? el('div', { class: 'strip' }, el('span', { class: 'grow fine' }, `Is ${p.name} the same as ${other.name}?`),
    el('button', { type: 'button', class: 'act ghost small', disabled: busy, 'data-keep': `adv-one-${p.key}`, onClick: () => {
      const [keep, gone] = other.name.split(' ').length > p.name.split(' ').length ? [other, p] : [p, other];
      open.review.people = people.filter((x) => x !== gone).map((x) => (x === keep ? asOne(keep, gone) : { ...x, maybe: x.maybe.filter((k) => k !== gone.key) }));
      draws();
    } }, 'One person'),
    el('button', { type: 'button', class: 'act ghost small', disabled: busy, 'data-keep': `adv-two-${p.key}`, onClick: () => {
      p.maybe = p.maybe.filter((k) => k !== other.key); other.maybe = other.maybe.filter((k) => k !== p.key); draws();
    } }, 'Two people')) : null);
}

function peoplePart({ people, morePeople }, any) {
  if (!people?.length) return any ? [el('h4', {}, 'The people'), el('p', { class: 'fine' }, 'Nobody was found by name. You can add people in the World book.')] : [];
  const sure = people.filter((p) => p.sure);
  const rest = people.filter((p) => !p.sure);
  const fold = rest.length ? el('details', { class: 'desk-fold', 'data-keep': 'adv-unsure', 'data-opened': String(Boolean(open.unsure)) }, el('summary', {}, `Not sure (${rest.length})`),
    el('p', { class: 'muted fine' }, 'Some of these are gods, places or words. Tick who is somebody.', morePeople ? ` ${morePeople} more were hardly spoken of and are not listed.` : ''), el('ul', { class: 'adv-rows' }, rest.map((p) => personRow(p, -1)))) : null;
  if (fold) { fold.open = Boolean(open.unsure); fold.addEventListener('toggle', () => { open.unsure = fold.open; }); }
  return [el('h4', {}, 'The people'), el('p', { class: 'muted fine' }, 'Found by how the book speaks of them, the surest first. Each becomes one of your people, with these lines in your notes, and is linked in every scene that names them. Players see nobody until you show them.'),
    el('ul', { class: 'adv-rows' }, sure.map(personRow)), fold].filter(Boolean);
}

/* ---- the factions, the regions and the quests ---- */

const cap = (s) => s[0].toUpperCase() + s.slice(1);

/** One row of these: a tick, its name, what is said of it, and what can be chosen. */
function worldRow(kind, x, i, about, ...more) {
  const key = `adv-${kind}-${i}`;
  const had = kind !== 'quests' && open.into === 'here' && hasOf(open.campaign, kind, x.name);
  return el('li', { class: `adv-row${x.on ? '' : ' is-out'}`, 'data-world': x.key }, el('div', { class: 'adv-head' },
    el('label', { class: 'adv-tick' }, el('input', { type: 'checkbox', checked: x.on, disabled: Boolean(open.busy), 'data-keep': `${key}-on`,
      onChange: (e) => { x.on = e.target.checked; draws(); } }), el('span', {}, x.name)),
    el('span', { class: 'muted fine' }, [had && 'You have one of this name, and it stays as it is', about, x.page && `page ${x.page}`].filter(Boolean).join(', ')),
    el('button', { type: 'button', class: 'act ghost small', disabled: Boolean(open.busy), 'aria-label': `Rename ${x.name}`, onClick: async () => {
      const name = await renamed(x.name);
      if (!name) return;
      x.name = name;
      draws();
    } }, 'Rename')), x.on ? more : null);
}

function choose(key, label, options, x, field) {
  return el('label', { class: 'moves-field' }, el('span', { class: 'fine' }, label), el('select', { 'aria-label': `${label}: ${x.name}`, 'data-keep': key, disabled: Boolean(open.busy),
    onChange: (e) => { x[field] = e.target.value || null; draws(); } }, options.map(([v, words]) => el('option', { value: v, selected: v === (x[field] || '') }, words))));
}

function worldBlock({ factions, regions, quests }, any, review) {
  if (!factions.length && !regions.length && !quests.length) {
    return any ? [el('p', { class: 'fine' }, 'No factions, regions or quests were found by their headings or names. You can add them in the World book.')] : [];
  }
  const nameOf = (key) => factions.find((f) => f.key === key)?.name || key;
  const sides = [['', 'No faction'], ...factions.filter((f) => f.on).map((f) => [f.key, f.name])];
  const out = [el('h4', {}, 'The world'), el('p', { class: 'muted fine' }, 'Found by headings and names, so look it over. What a faction wants and who fights for it is where "The world moves" on the Deck begins. '
    + 'Players see none of it: a region is hidden until the party is there.')];
  const rows = (title, kind, all, row) => {
    if (!all.length) return;
    const line = (x) => row(x, all.indexOf(x));
    const less = all.filter((x) => x.sure === false);
    out.push(el('h5', { class: 'eyebrow' }, title), el('ul', { class: 'adv-rows' }, all.filter((x) => x.sure !== false).map(line)));
    if (!less.length) return;
    const seen = (open.less ||= new Set());
    const fold = el('details', { class: 'desk-fold', 'data-keep': `adv-less-${kind}`, 'data-opened': String(seen.has(kind)) }, el('summary', {}, `Less sure (${less.length})`), el('ul', { class: 'adv-rows' }, less.map(line)));
    fold.open = seen.has(kind);
    fold.addEventListener('toggle', () => { if (fold.open) seen.add(kind); else seen.delete(kind); });
    out.push(fold);
  };
  rows('Factions', 'factions', factions, (f, i) => worldRow('factions', f, i, f.ties.map((t) => `${t.words} ${nameOf(t.to)}`).join(', '),
    f.agenda ? el('p', { class: 'fine' }, f.agenda) : null,
    el('div', { class: 'moves-fields' }, choose(`adv-aim-${i}`, 'What it wants', Object.entries(AIMS), f, 'aim'), choose(`adv-folk-${i}`, 'Who fights for it', FOLK.map((k) => [k, cap(k)]), f, 'folk'))));
  rows('Regions', 'regions', regions, (r, i) => worldRow('regions', r, i, r.terrain));
  rows('Quests', 'quests', quests, (q, i) => worldRow('quests', q, i, [q.giver && `asked by ${review?.people?.find((p) => p.key === q.giver)?.name || q.giver}`, q.region && `in ${regions.find((r) => r.key === q.region)?.name || q.region}`, q.reward && 'with a reward'].filter(Boolean).join(', '),
    q.text ? el('p', { class: 'fine' }, q.text.length > 240 ? `${q.text.slice(0, 240)}\u2026` : q.text) : null,
    factions.length ? el('div', { class: 'moves-fields' }, choose(`adv-helps-${i}`, 'Doing it helps', sides, q, 'helps'), choose(`adv-crosses-${i}`, 'Doing it crosses', sides, q, 'crosses')) : null));
  return out;
}

/* ------------------------------------------------------------------ */

async function bring(campaign, after) {
  if (open.busy) return;
  const mine = open;
  const kept = remember(mine);
  mine.busy = 'Beginning...';
  mine.failed = null;
  draws();
  try {
    await kept;
    let into = mine.made || campaign;
    if (mine.into === 'new' && !mine.made) {
      const name = mine.title.trim();
      if (!name) throw new Error('Give the new campaign a name first.');
      into = mine.made = await foundCampaign({ name, existingCount: campaign ? 1 : 0 });
    }
    const got = await bringIn(mine.review, into, (done, of) => {
      mine.busy = `${done} of ${of} saved...`;
      const line = document.querySelector('.adv-busy');
      if (line) line.textContent = mine.busy;
    });
    // The first book of a campaign is the one it sounds like. A second one changes nothing.
    into = await keepVoice(into, { read: correctRead(mine.read, mine.review.spellings), of: mine.book }) || into;
    mine.done = { ...got, campaign: into };
    forgetBook(mine.review.book);
    await after(into);
  } catch (err) {
    mine.failed = err.message || String(err);
    if (mine.made) await after(mine.made).catch(() => {});
  }
  mine.busy = false;
  if (open === mine) draws();
}

/** People who came with a book that was in the campaign before: its pages are linked to them. Not a word changes. */
async function linkPeople(done, after) {
  const mine = open;
  mine.linking = true;
  draws();
  try {
    const { links, changed } = await linkAgain(done.campaign, await db.get('pages', done.root.id) || done.root);
    done.old = false;
    toast(`${n(links, 'new link')} on ${n(changed, 'page')}.`, 'ok');
    await after(done.campaign);
  } catch (err) { toast(err.message || String(err), 'bad'); }
  mine.linking = false;
  draws();
}

const rowsOf = (title, names) => (names.length ? [el('h4', {}, title), el('ul', {}, names.map((name) => el('li', {}, name)))] : []);

async function back(root, campaign) {
  if (!window.confirm(`Take ${root.name} out of ${campaign.name} again? Its pages, quests, monsters, items, people, factions and regions go, also from the players' notes. Whatever you changed or added to stays.`)) return null;
  const { gone, kept, needed } = await takeBack(root);
  const few = kept.length + needed.length < 3;
  toast(`${n(gone, 'entry is', 'entries are')} gone again.${kept.length ? ` ${kept.length} you changed stayed.${few ? ` Still here: ${inWords(kept)}.` : ''}` : ''}${
    needed.length && few ? ` A fight you prepared needs ${inWords(needed)}, so ${needed.length > 1 ? 'they stay' : 'it stays'}.` : ''}`, 'ok');
  // Too many for a line that is gone in a moment.
  if (!few) showSheet('What stayed', () => [...rowsOf('You changed these', kept), ...rowsOf('A fight you prepared needs these', needed)]);
  return kept.length;
}
export { back as takeItBack };

/** To the Screen, at the first scene of this adventure that wants something, with what the book leaves open. Set up shows that, and Run does not. */
export async function seeOpen({ root, campaign }, after) {
  try {
    const scene = scenesIn(await allPages(), root.id).scenes.find((p) => openGaps(p).length)?.id || null;
    const at = screenOf(campaign);
    if (at.root !== root.id || (scene && at.scene !== scene)) await changeCampaign(campaign, (c) => { c.screen = { ...(c.screen || {}), root: root.id, scene }; });
    await after(campaign);
  } catch (err) { toast(err.message || String(err), 'bad'); return; }
  open = null;
  runScreen(false);
  life.see('get-ready');
  openPlace('dm-screen/main');
}

/** The whole review, or null when none is open. `after(campaign)` once something was saved. `redraw` paints the screen it
    stands on now, which may be another one than it was opened on, and `home` is what that one is called. */
export function reviewPanel({ campaign, after, redraw = draws, home = 'Back to the world' }) {
  if (!open) return null;
  draws = redraw;
  open.campaign = campaign;
  rememberSoon();
  const panel = el('div', { class: 'panel rivets accent adv' }, el('span', { class: 'lvl accent' }, open.review?.places ? 'Places out of a book' : 'An adventure'),
    el('h3', {}, open.review?.title || open.name));
  const leave = (words = 'Leave it') => el('button', { type: 'button', class: 'act ghost', disabled: Boolean(open.busy), onClick: shut }, words);
  if (open.error) {
    panel.append(el('p', { role: 'alert' }, open.error), el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act',
      onClick: () => { const was = open; open = null; openReview({ ...was, campaign, redraw: draws }); } }, 'Try again'), leave()));
    return panel;
  }
  if (!open.review) { panel.append(el('p', { class: 'muted', role: 'status' }, 'Reading the book. A big one takes a minute.')); return panel; }

  const { review, done } = open;
  if (done) {
    const got = [[done.pages, 'page'], [done.monsters, 'monster'], [done.items, 'item'], [done.people, 'person', 'people'],
      [done.factions, 'faction'], [done.regions, 'region'], [done.quests, 'quest']]
      .filter(([c]) => c).map((x) => n(...x)).join(', ');
    panel.append(el('p', { role: 'status' }, got ? `In ${done.campaign.name} now: ${got}.` : `All of it was in ${done.campaign.name} already.`,
      ' Only you can see any of it until you show it.', done.factions ? ' What the factions do next is worked out on Campaign, under Factions, "The world moves".' : ''),
    done.old ? el('p', {}, 'The pages you had already do not lead to the new people yet. ', el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'adv-link-people', disabled: Boolean(open.linking), onClick: () => linkPeople(done, after) }, 'Link them')) : null,
    el('p', {}, 'Next, Main lists what the book leaves open, chapter by chapter, and can fill it for you.'),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act', 'data-keep': 'adv-open', onClick: () => seeOpen(done, after) }, 'See what is open'),
      el('button', { type: 'button', class: 'act ghost', onClick: () => { open = null; openInBook('pages', done.root.id); } }, 'Open it in the World book'),
      el('button', { type: 'button', class: 'act ghost', onClick: async () => {
        try { if (await back(done.root, done.campaign) !== null) { open = null; await after(done.campaign); draws(); } } catch (err) { toast(err.message || String(err), 'bad'); }
      } }, 'Take it all back'), leave(home)));
    return panel;
  }

  const { rows } = review;
  const count = (all) => all.filter((x) => x.on).length;
  const people = new Set([...review.monsters.filter((m) => m.on && m.person && m.asPerson).map((m) => m.person), ...(review.people || []).filter((p) => p.on).map((p) => p.name)].map((x) => x.toLowerCase())).size;
  const what = [[count(rows), 'part'], [count(review.monsters), 'monster'], [count(review.items), 'item'], [people, 'person', 'people'],
    [count(review.world.factions), 'faction'], [count(review.world.regions), 'region'], [count(review.world.quests), 'quest']]
    .filter(([c]) => c).map((x) => n(...x)).join(', ');
  const already = rows.filter((r) => inNow(r)).length;
  const go = () => el('button', { type: 'button', class: 'act', disabled: Boolean(open.busy) || !what, onClick: () => bring(campaign, after) }, what ? `Bring in ${what}` : 'Nothing is ticked');

  panel.append(el('p', { class: 'muted' }, [review.levels && `${review.levels}.`, 'Untick what you do not want. Each part becomes a page in the World book, in this order, and only you can see it.'].filter(Boolean).join(' ')));
  if (review.ocr) panel.append(el('p', { class: 'fine' }, 'The pages were pictures, and a program read the letters. Look the words over.'));
  if (review.flat) panel.append(el('p', { class: 'fine' }, 'This book was read before the app knew parts and boxes, so they stand one under the other. Put it on the shelf again to have it read anew.'));

  const pick = el('select', { 'aria-label': 'Which campaign it goes into', 'data-keep': 'adv-into', disabled: Boolean(open.busy || open.made) },
    campaign ? el('option', { value: 'here', selected: open.into === 'here' }, `Into ${campaign.name}`) : null, el('option', { value: 'new', selected: open.into === 'new' }, 'Into a new campaign'));
  pick.addEventListener('change', () => { open.into = pick.value; pick.querySelectorAll('option').forEach((o) => { o.defaultSelected = o.value === pick.value; }); draws(); });
  panel.append(el('div', { class: 'btnrow adv-into' }, pick, open.into === 'new' ? el('input', { type: 'text', value: open.title, maxlength: '80', 'aria-label': 'Name of the new campaign',
    'data-keep': 'adv-campaign', disabled: Boolean(open.busy || open.made), onInput: (e) => { open.title = e.target.value; } }) : null));
  if (open.into === 'new') panel.append(el('p', { class: 'fine' }, 'Players see the name of the campaign.'));
  if (already) panel.append(el('p', { class: 'fine' }, `${n(already, 'part is', 'parts are')} in ${campaign.name} already. They stay as they are, with what you wrote in them.`));
  if (open.into === 'here' && open.held?.inside?.size) panel.append(el('p', { class: 'fine', 'data-inside': String(open.held.inside.size) }, 'The book is read in smaller parts now than when it came in, so some of them stand together on one page. To have each on its own page, bring it into a new campaign.'));
  if (open.failed) panel.append(el('p', { role: 'alert', class: 'adv-lacks' }, `Not all of it was saved. ${open.failed} Press again and it goes on where it stopped.`));
  panel.append(el('div', { class: 'btnrow' }, go(), leave()), el('p', { class: 'fine adv-busy', role: 'status' }, open.busy || ''));

  panel.append(...answersPart(open), namesBlock({ ...open.names, busy: Boolean(open.busy), id: 'adv', onFix: putRight, undo: open.before ? undoNames : null,
    onRight: (words) => { review.twoNames = [...(review.twoNames || []), ...words]; lookAtNames(open); draws(); },
    onApart: (keys) => { review.twoNames = [...(review.twoNames || []), ...keys]; lookAtNames(open); draws(); } }));
  panel.append(...peoplePart(review, rows.length > 0), ...worldBlock(review.world, rows.length > 0, review));
  if (rows.length) panel.append(el('h4', {}, 'The parts'), ...[frontLine(rows), aloudLine(rows)].filter(Boolean), el('ul', { class: 'adv-rows' }, rows.map(rowOf)));
  if (review.maps.length) {
    panel.append(el('p', { class: 'fine' }, `Maps are on ${mapPages(review.maps)} of the book. Add them as pictures under Maps, on Campaign.`));
  }
  if (review.monsters.length) panel.append(el('h4', {}, 'The monsters'), el('p', { class: 'muted fine' }, 'They go to your bestiary, and players cannot look them up.'), el('ul', { class: 'adv-rows' }, review.monsters.map(foeOf)));
  panel.append(...lackingPart(open, campaign));
  if (review.items.length) {
    panel.append(el('h4', {}, 'The items'), el('ul', { class: 'adv-rows' }, review.items.map((x, i) => el('li', { class: `adv-row${x.on ? '' : ' is-out'}` }, el('div', { class: 'adv-head' },
      el('label', { class: 'adv-tick' }, el('input', { type: 'checkbox', checked: x.on, disabled: Boolean(open.busy), 'data-keep': `adv-item-${i}`,
        onChange: (e) => { x.on = e.target.checked; draws(); } }), el('span', {}, x.record.name)),
      el('span', { class: 'muted fine' }, [x.record.category || x.record.kind, x.record.rarity, x.page && `page ${x.page}`].filter(Boolean).join(', ')))))));
  }
  if (rows.length > 8) panel.append(el('div', { class: 'btnrow' }, go(), leave()));
  return panel;
}
