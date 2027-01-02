/**
 * The book's style, where it meets the campaign and the helper. What it is and
 * how it is said to a model is core/book-voice.js. This file
 *
 *   keeps it      keepVoice() works it out once, when a book comes in or when a
 *                 campaign has none yet, and saves it on the campaign
 *   sends it      along() is what goes with one request, in words for the DM too
 *   shows it      soundsLine() is the line on the helper's card, and its sheet
 *
 * It is worked out once and then read off the campaign, never at a redraw.
 */

import { el, toast } from '../../core/store.js';
import { booksHere, cameFrom, copiedWrong, howSure, inPlainWords, joinSystem, leavesWords, lookWords, makeVoice, readCorrection, sameBook, samplesFor, soundsLike, tidyVoice, voiceFor, whichBook } from '../../core/book-voice.js';
import { changeCampaign, castOf } from '../../core/campaign.js';
import { db } from '../../core/db.js';
import { allPages, pagesOf, partsOf } from '../../core/pages.js';
import { getAdventure } from '../../core/shelf.js';
import { lettersIn } from '../../core/providers.js';
import { notHere, realmFor, realmLeaves } from '../../core/realm.js';
import { showSheet } from '../../ui/kit.js';
import { packOf } from './realm-here.js';
import { booksOut, isHere } from './screen-model.js';
import { btn, fine, pick as choose } from './screen-parts.js';

/* ------------------------------------------------------------------ */
/* worked out once, and kept                                           */
/* ------------------------------------------------------------------ */

// It is read at each redraw, and is the same thing each time for the same campaign.
const tidied = new WeakMap();
/** How this campaign's book is written, or null: whatever stood in a file that was brought in. */
export function voiceOf(campaign) {
  const raw = campaign?.voice;
  if (!raw || typeof raw !== 'object') return null;
  if (!tidied.has(raw)) tidied.set(raw, tidyVoice(raw));
  return tidied.get(raw);
}
const fromBook = (v) => Boolean(v.book.key || v.book.name);
const lettersOf = (pages) => pages.reduce((n, p) => n + partsOf(p).reduce((m, x) => m + x.text.length, 0), 0);
const tried = new Set();      // `campaign:letters` that came to nothing, or are on their way: not asked for again at each news

/** Is there anything to work out? It looks at what is there and measures nothing. */
function wanted(campaign, mine) {
  const was = voiceOf(campaign);
  if (!was) return true;
  const at = whichBook(campaign, mine);
  if (!at) return false;
  // The DM's own pages: anew when there is a good deal more of them.
  return at.own ? at.letters > 2 * (was.letters || 0) + 2000 : !was.measured || at.key !== was.book.key;
}

async function fromShelf(from) {
  // A book that was only filed from is known by its name, and that is none of the shelf's.
  if (!from?.key || from.own || /\.pdf$|\s/i.test(from.key)) return null;
  const read = await getAdventure(from.key, from.name).catch(() => null);
  return read?.status === 200 ? read : null;
}

/**
 * Work out how this campaign's book is written, if that is not done, and save it. Resolves the campaign as
 * saved, or null when nothing was changed. It never throws: whoever brings in a book has done so whatever becomes of this.
 *
 *   read, of   a book that is in hand, and which one that is. Else the one on the shelf, else the pages that came in
 *   save       (change) -> the saved campaign, for a screen that has a save of its own
 *   again      the DM asked for it anew. What there is stays when now less can be read: the book may have left the shelf.
 *              Then a save that fails is thrown, for the DM to be told
 *   choose     { key, name } or { own }: the DM says which book it is, one of booksHere()
 */
export async function keepVoice(campaign, { pages = null, people = null, read = null, of = '', save = (change) => changeCampaign(campaign, change), again = false, choose: chosen = null } = {}) {
  if (!campaign?.id) return null;
  try {
    const mine = pagesOf(pages || await allPages(), campaign);
    if (!again && !wanted(campaign, mine)) return null;
    const had = voiceOf(campaign);
    const key = `${campaign.id}:${lettersOf(mine)}:${campaign.filed?.length || 0}:${read ? of : ''}:${had?.book.key || ''}`;
    if (!again && tried.has(key)) return null;
    tried.add(key);
    const cast = castOf((people || await db.list('npcs').catch(() => [])).filter((p) => !p._error), campaign);
    // Said by the DM, it is written down as the book it came from, with nothing known of it yet.
    const { said, off } = had || {};
    const asked = chosen ? { ...campaign, voice: { v: 1, book: { key: chosen.key || null, name: chosen.name || '' }, ...(chosen.own ? { own: true } : {}), said, off } } : campaign;
    const from = cameFrom(asked, mine, cast);
    if (!from) return null;
    const inHand = read ? { read, of } : { read: await fromShelf(from), of: from.key };
    const now = makeVoice(again && had && !chosen ? { ...campaign, voice: { ...had, measured: null } } : asked, mine, { people: cast, ...inHand });
    // A few words of the DM's own are nothing to go by yet. A book is written down all the same: it is the one, whatever comes later.
    if (!now || (!now.measured && !fromBook(now))) return null;
    if (!fromBook(now)) now.letters = whichBook(asked, mine).letters;
    if (!chosen && had?.measured && fromBook(had) && sameBook(had.book, now.book) && !((now.measured?.words || 0) >= (had.measured.words || 0))) return null;
    return await save((c) => {
      // What the DM chose and said may have been changed on another device meanwhile, and so may the whole of it.
      const was = tidyVoice(c.voice);
      if (!again && was?.measured && fromBook(was) && (sameBook(was.book, now.book) || !had || !sameBook(was.book, had.book))) return;
      const { picked, said: _said, off: _off, ...rest } = now;
      c.voice = { ...rest, ...(was?.picked && sameBook(was.book, now.book) ? { picked: was.picked } : {}), ...(was?.said ? { said: was.said } : {}), ...(was?.off ? { off: true } : {}) };
    }) || null;
  } catch (err) { if (again) throw err; console.warn('[voice] how the book is written was not worked out', err); return null; }
}

/* ------------------------------------------------------------------ */
/* what goes with one request                                          */
/* ------------------------------------------------------------------ */

const NONE = { system: (own) => own, samples: () => undefined, letters: (system, prompt) => lettersIn(system + prompt), leaves: '', wrong: () => '', said: null };
const MOST = 7900;          // bytes of passages: MOST_SAMPLES in tools/connectors.py, and a little room
const bytes = (text) => new TextEncoder().encode(text).length;

/**
 * What goes with a request of `job` in this campaign, or NONE. `more` is that of voiceFor().
 *
 * With it goes what is known of the world the campaign is set in (core/realm.js), about the names that stand in `prompt`:
 * leave it out and only the world itself is named.
 *
 *   system(own, prompt)      the system words of the work, with the manner and the world behind them
 *   samples(deal, prompt)    the passages and what the books say of the world, or nothing. The server decides whether they go, and here they are held back too
 *                    when the DM was not told of them: the switch may have been turned on elsewhere since
 *   letters(system, prompt)   for onTerms(): how long all of it is, as the switch stands then
 *   leaves           what to add to "Sends only ..."
 *   wrong(text, allow)        why an answer cannot be used, or ''
 */
export function along(campaign, job, more = {}, out = booksOut()) {
  const said = voiceFor(voiceOf(campaign), job, more);
  const pack = packOf(campaign);
  const world = realmLeaves(pack, job, { samples: out });
  if (!said && !world) return NONE;
  let lines = [];             // what the books say of the world, as it went
  let asked = '';             // and the words of the question: what the DM's own scene names may be named back
  const both = (prompt) => {
    const known = realmFor(pack, job, prompt);
    const all = [said?.samples, known?.samples].filter(Boolean).join('\n\n');
    const fits = bytes(all) <= MOST;
    return { system: [said?.system, known?.system].filter(Boolean).join('\n\n'), samples: fits ? all : said?.samples || '', lines: fits && known?.samples ? known.lines : [] };
  };
  return { said, system: (own, prompt = '') => { asked = prompt; return joinSystem(own, both(prompt)); },
    samples: (deal, prompt = '') => {
      const it = both(prompt);
      if (!it.samples || !(out || isHere(deal))) return undefined;
      lines = it.lines;
      return it.samples;
    },
    letters: (system, prompt) => (caps) => lettersIn(joinSystem(system, both(prompt), { samples: out && caps?.booksAway === true }) + prompt),
    leaves: leavesWords(said, { samples: out }) + world,
    wrong: (text, allow = '') => copiedWrong(text, { passages: [...(said?.passages || []), ...lines.map((t) => ({ text: t }))] }, { allow }) || (world ? notHere(pack, text, [allow, asked]) : '') };
}

// Every text of the book, for the lines of one person. The same pages are read once.
let mine = { pages: null, texts: [] };
/** Of the campaign that is on the screen. */
export function textsHere(S) {
  if (mine.of !== S.campaign?.id || mine.pages?.length !== S.pages.length || S.pages.some((p, i) => p !== mine.pages[i])) mine = { of: S.campaign?.id, pages: S.pages, texts: cameFrom(S.campaign, S.pages, S.people)?.texts || [] };
  return mine.texts;
}
/** The same where nobody has the pages in hand. */
export const textsOfBook = async (campaign) => (voiceOf(campaign) ? cameFrom(campaign, pagesOf(await allPages(), campaign), [])?.texts || [] : []);

// The card says it at each redraw. For the same campaign and the same scene it is the same.
const words = new WeakMap();
export function leavesToo(campaign, job, key, more) {
  const voice = voiceOf(campaign);
  const world = realmLeaves(packOf(campaign), job, { samples: booksOut() });
  if (!voice) return world;
  if (!words.has(voice)) words.set(voice, new Map());
  const at = `${job} ${key} ${booksOut()}`;
  const mine = words.get(voice);
  if (!mine.has(at)) mine.set(at, leavesWords(voiceFor(voice, job, more()), { samples: booksOut() }));
  return mine.get(at) + world;
}

/** Beside a button that draws: the words of ours that go into the picture, or null. */
export const lookLine = (campaign, job) => { const look = lookWords(voiceOf(campaign), job); return look ? fine(`For the picture the app adds: "${look}"`) : null; };

/* ------------------------------------------------------------------ */
/* the line on the card, and what it opens                             */
/* ------------------------------------------------------------------ */

export const soundsLine = (S) => (S.campaign ? btn(soundsLike(voiceOf(S.campaign)), () => openSounds(S), { keep: 'helper:sounds' }) : null);

const KINDS = { read: 'Read aloud', talk: 'Somebody speaks', text: 'The telling' };

function openSounds(S) {
  const host = el('div', { class: 'sounds' });
  // The campaign this was opened for. In another window the DM may go to another one, and that one is not changed from here.
  let mine = S.campaign;
  const at = () => { if (S.now()?.id === mine.id) mine = S.now(); return mine; };
  const took = (saved) => { mine = saved; if (S.now()?.id === saved.id) S.adopt(saved); };
  const typed = { words: voiceOf(mine)?.said?.text || '', busy: false };
  const save = async (change, done) => {
    try {
      took(await changeCampaign(at(), (c) => { const v = tidyVoice(c.voice); if (v) { change(v); c.voice = v; } }));
      if (done) toast(done, 'ok');
    } catch (err) { toast(err.message || String(err), 'bad'); }
    draw();
  };
  const anew = async (how, done, none) => {
    typed.busy = true;
    draw();
    try {
      const saved = await keepVoice(at(), { pages: S.pages, people: S.people, again: true, ...how });
      if (saved) took(saved);
      toast(saved ? done : none, saved ? 'ok' : 'warn');
    } catch (err) { toast(err.message || String(err), 'bad'); }
    typed.busy = false;
    draw();
  };
  const again = () => { const v = voiceOf(at());
    return anew({}, 'It is worked out again', v?.measured && fromBook(v) ? 'Less of the book can be read now than before, so it stays as it was. The book may have left the shelf.' : 'There was nothing to work it out of'); };
  /** Which book it is, where the app can have guessed wrong. */
  const which = (v) => {
    const all = booksHere(at(), S.pages);
    const own = 'Your own pages';
    return all.length < 2 ? null : choose('sounds:book', 'It takes its manner from', all.map((b, i) => [String(i), b.own ? own : b.name]), String(all.findIndex((b) => (fromBook(v) ? !b.own && sameBook(b, v.book) : b.own))),
      (i) => { const b = all[i]; anew({ choose: b }, `The helper goes by ${b.own ? own.toLowerCase() : b.name} now`, 'There is too little there to go by'); });
  };
  // With the passages that were kept: the book itself may be gone, and its words are to be known all the same.
  const bookNow = (c, v) => { const from = cameFrom(c, S.pages, S.people); return { ...from, texts: [...(from?.texts || []), ...(v.passages || [])] }; };
  const passages = (v) => {
    // Unless the DM picked some, the app's own choice has the ticks.
    const chosen = new Set((v.picked?.length ? v.picked : samplesFor(v).map((p) => p.id)));
    const goes = new Set(samplesFor(v).map((p) => p.id));
    const pick = (id, on) => save((x) => { const next = new Set(chosen); if (on) next.add(id); else next.delete(id); if (next.size) x.picked = [...next]; else delete x.picked; });
    return [el('h4', {}, 'Passages that show it'), fine(booksOut() ? 'You let a service read parts of your books, so the ticked ones go along with each request, also to a service. For a talk the app takes lines that somebody speaks.'
      : 'The ticked ones go only to a model on this computer. A service gets none of them, unless you let it read your books, in Settings under Helpers.'),
    el('ul', { class: 'sounds-list' }, v.passages.map((p) => el('li', {}, el('label', { class: 'talk-tick' },
      el('input', { type: 'checkbox', checked: chosen.has(p.id), 'data-keep': `sounds:${p.id}`, onChange: (e) => pick(p.id, e.target.checked) }),
      el('span', {}, el('span', { class: 'muted fine' }, `${KINDS[p.kind] || ''}${p.title ? `, ${p.title}` : ''}. `), p.text))))),
    v.picked?.some((id) => !goes.has(id)) ? el('p', { class: 'fine', role: 'status' }, 'At most four go, with about 150 words together. The first ones that fit are taken.') : null,
    v.picked?.length ? el('div', { class: 'btnrow' }, btn('Let the app choose', () => save((x) => { delete x.picked; }), { keep: 'sounds:own' })) : null];
  };
  function fill() {
    const v = voiceOf(at());
    if (!v) return [el('p', {}, 'The helper takes its style from the book this campaign came from. There is none yet, and too little on your own pages. Bring in a book, or write a few pages.'), el('div', { class: 'btnrow' }, btn(typed.busy ? 'Reading' : 'Look again', again, { off: typed.busy, keep: 'sounds:again' }))];
    const own = !fromBook(v);
    const says = inPlainWords(v);
    const field = el('textarea', { rows: '3', maxlength: '600', 'data-keep': 'sounds:said', 'aria-label': 'What the app got wrong, in your own words', placeholder: 'For example: grimmer than that, and in the past tense', onInput: (e) => { typed.words = e.target.value; } }, typed.words);
    const left = v.said?.left || '';
    return [el('p', {}, own ? `${booksHere(at(), S.pages).some((b) => !b.own) ? 'This campaign goes by your own pages and not by a book' : 'This campaign came from no book'}, so the helper writes as your own pages do.` : `This campaign came from ${v.book.name || 'a book'}. What the helper writes or draws for it takes its manner from there, and not its events or names.`), which(v),
      el('label', { class: 'talk-tick' }, el('input', { type: 'checkbox', checked: v.off !== true, 'data-keep': 'sounds:on', onChange: (e) => { const on = e.target.checked; save((x) => { if (on) delete x.off; else x.off = true; }, on ? 'The helper writes like that again' : 'The helper writes in its own way in this campaign'); } }),
        el('span', {}, own ? 'Write like my own pages in this campaign' : 'Write like this book in this campaign')),
      ...(v.off === true ? [] : [el('h4', {}, 'How it is written'), howSure(v) ? el('p', { class: 'fine' }, howSure(v)) : null, ...says.map((s) => el('p', { class: 'sounds-says' }, s)),
        left ? el('p', { class: 'sounds-says' }, `You say of it: ${left}`) : null,
        ...[...new Set([lookWords(v, 'dm_scene_picture'), lookWords(v, 'dm_scene_map')])].filter(Boolean).map((s, i) => fine(`${i ? 'For a map' : 'For a picture'}: "${s.replace(/^Mood and look: /, '')}"`)),
        fine('These words are the app\'s own. They go with every request that writes or draws, also to a service. The title and the sentences of the book are not in them.'),
        el('h4', {}, 'Is that wrong? Say it in your own words'), field,
        fine('What you write here goes along as well, also to a service. Write no names you want to keep here.'),
        v.said?.quotes ? el('p', { class: 'fine', role: 'status' }, 'Your words have a sentence of the book in them, so they go only where its passages may go.') : null,
        el('div', { class: 'btnrow' }, btn('Keep this', () => { const said = readCorrection(typed.words, bookNow(at(), v)); save((x) => { if (said.text) x.said = said; else delete x.said; }, said.text ? 'The helper goes by your words now' : 'The helper goes by the book alone'); }, { kind: 'small', keep: 'sounds:keep' }),
          btn(typed.busy ? 'Reading' : 'Work it out again', again, { off: typed.busy, keep: 'sounds:again' })),
        ...(v.passages?.length ? passages(v) : [fine(own ? 'No passage of your own pages goes along, for they may hold secrets.' : 'There was no passage in it that would do to show it.')])])].filter(Boolean);
  }
  function draw() {
    const hand = document.activeElement?.dataset?.keep;
    const { scrollTop } = host.closest('.action-sheet') || {};
    host.replaceChildren(...fill());
    if (hand && host.isConnected) host.querySelector(`[data-keep="${CSS.escape(hand)}"]`)?.focus({ preventScroll: true });
    if (scrollTop) host.closest('.action-sheet').scrollTop = scrollTop;
  }
  draw();
  showSheet('How the helper sounds', () => host);
  // It is long, and Close is at its foot: it is read from its top.
  host.querySelector('input, button')?.focus({ preventScroll: true });
  if (host.closest('.action-sheet')) host.closest('.action-sheet').scrollTop = 0;
}
