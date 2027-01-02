/**
 * "Wind down" and "Put away" on Main: the end of a campaign.
 *
 * Wind down is five things in order, and each can be left out: the last evening
 * is closed, a line on what became of those who mattered, a last word, what the
 * players keep, and a file of this campaign alone. Which are done is worked out
 * in core/life.js, and what a press does is in campaign-acts.js. "Play on" puts
 * the campaign back, and what was written stays.
 *
 * A FIRST TRY OF A MODEL HAS ITS PLACE HERE. Each line on somebody and the last
 * word stand with an `.end-draft` under their field, which draftAt() makes and
 * names: `fate:<kind>/<id>` and `word`. What waits there is on the campaign
 * (core/campaign-works.js). Only Keep puts it into the field, and never over
 * words of the DM's own, typed or saved.
 */

import { el, keepsPlace } from '../../core/store.js';
import { db } from '../../core/db.js';
import { wholeLog } from '../../core/events.js';
import { inPlay } from '../../core/deeds.js';
import { countOf } from '../../core/transfer.js';
import { isAway } from '../../core/campaign.js';
import { FATE_LONG, WORD_LONG, endOf, fateFor, fatesOf, setFate, whoMattered, winding } from '../../core/life.js';
import { dropFate, dropWord, fateTry, fatesWanted, wordTry, wordWanted } from '../../core/campaign-works.js';
import { statTile } from '../../ui/kit.js';
import * as life from '../../ui/life-row.js';
import { askAndClose, recapWaits, writeRecap } from '../lobby/close.js';
import * as session from '../../core/session.js';
import { go } from '../../app.js';
import * as acts from './campaign-acts.js';
import { box, btn, checkRow, fine, fold } from './screen-parts.js';
import { asDraft, madeLine } from './draft-keys.js';
import { writingNow } from './screen-model.js';
import { checkBox } from './whole-check.js';

const FEW = 8;                        // of those who mattered: the rest is folded

/** Where a model's first try stands, beside the DM's own field. `had` is what waits there, or null. */
export function draftAt(key, had = null, { name = '', keep, another, drop } = {}) {
  if (!had) return el('div', { class: 'end-draft', 'data-draft': key, hidden: true });
  // A press leaves the cursor in the field beside it: leaving saves, and the redraw after that took the button away under the press.
  return asDraft(el('div', { class: 'end-draft', onMousedown: (e) => { if (e.target.closest('button')) e.preventDefault(); } }, el('p', { class: 'scr-when' }, el('span', { class: 'chip warn' }, 'A model wrote this')),
    ...had.text.split(/\n+/).filter((t) => t.trim()).map((t) => el('p', {}, t)), madeLine(had.made)), { key, name, keep, another, drop, busy: Boolean(writingNow()) });
}
const YOURS = 'Your own words stand there. Empty the field first if you want this in it.';

const when = (iso) => {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return '';
  const time = at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  return at.toDateString() === new Date().toDateString() ? `today, ${time}` : `${at.toLocaleDateString([], { day: 'numeric', month: 'long', year: 'numeric' })}, ${time}`;
};

/* ------------------------------------------------------------------ */
/* what is asked for once, and drawn when it is there                  */
/* ------------------------------------------------------------------ */

const asked = new Map();              // what -> { key, value, wait }
/** What `read` gave for this key, or null until it is there. A new key is asked for anew, and the old answer stands until then. */
function kept(what, key, read, S) {
  const had = asked.get(what);
  if (had?.key === key) return had.value;
  const mine = { key, value: had?.of === S.campaign.id ? had.value : null, of: S.campaign.id };
  asked.set(what, mine);
  read().then((value) => { mine.value = value; }, (err) => { mine.value = { error: err.message || String(err) }; })
    .then(() => { if (asked.get(what) === mine) S.redraw(); });
  return mine.value;
}

const stamp = (S) => `${S.campaign.id} ${S.campaign.updatedAt}`;
const heldNow = (S) => kept('held', stamp(S), () => acts.holds(S.campaign), S);
/** How much was played: the sessions, the fights and the deeds of this campaign. */
const playedNow = (S) => kept('played', stamp(S), async () => {
  const mine = (await wholeLog()).filter((e) => e.campaignId === S.campaign.id);
  return { nights: new Set(mine.filter((e) => e.type === 'session_start').map((e) => e.sessionId || e.id)).size,
    // A fight that was only tried out is none, where the log knows the one from the other.
    fights: (mine.some((e) => e.type === 'play_marked') ? inPlay(mine) : mine).filter((e) => e.type === 'encounter_end').length, deeds: mine.filter((e) => e.type === 'deed_awarded').length };
}, S);

function tiles(S) {
  const n = playedNow(S) || {};
  const say = (v) => (Number.isFinite(v) ? v.toLocaleString() : '...');
  return el('div', { class: 'scr-tiles' }, statTile('Sessions', say(n.nights), 'played'), statTile('Days', (S.campaign.day || 1).toLocaleString(), 'in the world'),
    statTile('Fights', say(n.fights), 'to their end'), statTile('Deeds', say(n.deeds), 'given'));
}

/* ------------------------------------------------------------------ */
/* wind down                                                           */
/* ------------------------------------------------------------------ */

const change = (S, work) => S.save((c) => { c.life = work({ ...endOf(c) }); });
const skip = (S, id) => change(S, (l) => ({ ...l, skip: [...new Set([...(Array.isArray(l.skip) ? l.skip : []), id])] }));

/** Go to a part of the board, with the cursor in its first field. */
export function openPart(part) {
  const at = document.querySelector(`[data-end-part="${part}"]`);
  at?.scrollIntoView({ block: 'start' });
  at?.querySelector('textarea, input, button')?.focus({ preventScroll: true });
}

/** How much of the adventure lies behind the scene the screen is at, where most of it is still to come. */
function stillToCome(S) {
  const n = S.scenes.length;
  const at = S.scenes.findIndex((p) => p.id === S.scene?.id);
  return S.root && n > 5 && at >= 0 && at < n / 2 ? el('p', { class: 'end-first' }, `The screen is at scene ${at + 1} of ${n}. Was it only the evening that ended? Then press "Not yet".`) : null;
}

function askFirst(S) {
  return el('div', { class: 'board board-wind' }, box(`Is ${S.campaign.name || 'this campaign'} finished?`,
    el('p', {}, 'When it is, five things wait here: close the last evening, write what became of them, a last word, what the players keep, and a file for you. You can leave out any of them.'),
    stillToCome(S), fine('Nothing is lost and nothing is locked. You can play on whenever you like.'),
    el('div', { class: 'btnrow' }, btn('It is finished', () => S.act(() => acts.finish(S.campaign)), { kind: 'small', keep: 'end:finish' }),
      btn('Not yet', () => { life.see(null); S.redraw(); }, { keep: 'end:not-yet' }))));
}

function closedRow(S, { done, left }) {
  const open = session.isOpen();
  const n = playedNow(S)?.nights;
  const says = open ? 'The table is open. Closing it ends the evening for everybody.' : recapWaits(S.campaign) ? 'It is closed, and its recap is not written.'
    : `${n ? `Session ${n}, day` : 'Day'} ${S.campaign.day || 1}.`;
  return checkRow(done, 'The last session is closed', left ? 'Left out.' : says, ...(open ? [btn('Close the table', () => S.act(() => askAndClose(S.campaign, 'screen')), { kind: 'small', keep: 'end:close' })]
    : done ? [] : [btn('Write the recap', () => writeRecap(), { kind: 'small', keep: 'end:recap' })]), ...(done || left ? [] : [skipButton(S, 'closed', 'the last session')]));
}
const skipButton = (S, id, name) => btn('Skip', () => skip(S, id), { name: `Skip: ${name}`, keep: `end:skip:${id}` });

function rows(S) {
  const by = new Map(winding(S.campaign, { open: session.isOpen(), ended: recapWaits(S.campaign) }).map((x) => [x.id, x]));
  const { fileAt, kept: keep } = endOf(S.campaign);
  const n = fatesOf(S.campaign).length;
  const row = (id, name, says, buttons, label) => {
    const { done, left } = by.get(id);
    return checkRow(done, name, left ? `Left out. ${says}` : says, ...buttons, ...(done || left ? [] : [skipButton(S, id, label)]));
  };
  return el('ul', { class: 'checks' }, closedRow(S, by.get('closed')),
    row('fates', 'What became of them', n ? `${n} ${n === 1 ? 'line' : 'lines'} written.` : 'One line for each person and faction that mattered.',
      [btn(n ? 'Go on' : 'Write it', () => openPart('fates'), { name: 'Write what became of them', keep: 'end:to:fates' })], 'what became of them'),
    row('word', 'The last word', by.get('word').done ? 'It is written.' : 'A page you write, or read aloud.', [btn(by.get('word').done ? 'Change' : 'Write it', () => openPart('word'), { name: 'Write the last word', keep: 'end:to:word' })], 'the last word'),
    row('kept', 'What the players keep', keep === true ? 'It is on their Story place: the story, their deeds, and their hero as they are now.' : 'The story, their deeds, their hero as they are now. They have it when you turn it on.',
      [btn(keep === true ? 'Take it back' : 'Give it to them', () => change(S, (l) => ({ ...l, kept: l.kept !== true })), { kind: keep === true ? 'ghost small' : 'small', name: keep === true ? 'Take back what the players keep' : 'Give the players what they keep', keep: 'end:kept' }), lookRow(S)].filter(Boolean), 'what the players keep'),
    row('file', 'A copy for you', fileAt ? `Last saved ${when(fileAt)}.` : 'One file with this campaign alone.', [btn(fileAt ? 'Save it again' : 'Save the file', () => S.act(() => acts.saveToFile(S.campaign)), { kind: fileAt ? 'ghost small' : 'small', keep: 'end:file' })], 'the file'));
}

function lookRow(S) {
  if (db.mode !== 'server' || !S.heroes.length || endOf(S.campaign).kept !== true) return null;
  return btn('Look at it as a player', () => S.act(async () => (await import('../../ui/lookas.js')).open('chronicle')), { keep: 'end:look' });
}

// What stands in a field and is not saved: `campaign key` -> text. It outlives the field, which goes when
// another window puts the campaign away or plays on.
const typed = new Map();
const mark = (S, key) => `${S.campaign.id} ${key}`;

/** A field to write in. `write` saves what it is given, and says whether it did. */
function field(S, key, had, write, attrs) {
  const at = mark(S, key);
  return el('textarea', { ...attrs, 'data-keep': `end:${key}`, onInput: (e) => typed.set(at, e.target.value),
    onChange: async (e) => {
      const text = e.target.value;
      if (await acts.onItsWay(write(text)) && typed.get(at) === text) typed.delete(at);
    } }, typed.get(at) ?? had);
}

/** What stands in a field now, saved or not. */
const standing = (S, key, had) => String(typed.get(mark(S, key)) ?? had ?? '').trim();
/** Keep a first try. `had` (campaign) is what the DM's own field has there, and `put` writes it on the campaign as it is saved now, and throws where words of the DM's stand by then. */
const keepTry = (S, key, had, put) => S.act(async () => {
  // The press left the cursor in the field. What was typed there, or emptied, is saved first, and this comes after it.
  const field = document.activeElement;
  if (field?.dataset?.keep === `end:${key}`) field.blur();
  await acts.allIn();
  if (standing(S, key, had(S.now()))) throw new Error(YOURS);
  if (await S.save(put)) typed.delete(mark(S, key));
  S.redraw();
}, `end:draft:${key}`);

/** What was typed here and did not get in any more. */
function lostWords(S) {
  const mine = [...typed].filter(([at, text]) => at.startsWith(`${S.campaign.id} `) && text.trim());
  if (!mine.length) return null;
  return box('Not saved', el('p', {}, 'The campaign was put away before this was saved. Take it out again and finish it, and it stands in its field. Or copy it.'), mine.map(([, text]) => el('p', { class: 'end-word' }, text)));
}

/** One of them: a line, and whether the players read it. It is saved when the DM leaves the field. */
function fateRow(S, who) {
  const key = `${who.to.kind}/${who.to.id}`;
  const had = fateFor(S.campaign, who.to);
  const write = (more) => S.save((c) => { const now = fateFor(c, who.to); setFate(c, { to: who.to, name: who.name, words: now?.words || '', shown: now?.shown === true, ...more }); });
  const words = field(S, `fate:${key}`, had?.words || '', (text) => write({ words: text }), { rows: '2', maxlength: String(FATE_LONG), 'aria-label': `What became of ${who.name}`, placeholder: 'What became of them?' });
  // The tick takes the words along. They may not be saved yet, and without words there is nothing to show.
  const tick = el('input', { type: 'checkbox', checked: had?.shown === true || null, 'data-keep': `end:shown:${key}`, onChange: (e) => acts.onItsWay(write({ words: words.value, shown: e.target.checked })) });
  const able = () => { tick.disabled = !words.value.trim(); };
  words.addEventListener('input', able);
  able();
  // Pressed with the mouse it leaves the cursor in the field: leaving saves, and the redraw after that took the box away under the press.
  const label = el('label', { class: 'talk-tick', onMousedown: (e) => e.preventDefault() }, tick, el('span', {}, 'The players read this', who.known ? '' : '. They have not met them, and will read the name'));
  return el('li', { class: 'end-who', 'data-fate': key }, el('div', { class: 'end-name' }, el('strong', {}, who.name), fine(who.kind === 'people' ? 'Person' : 'Faction')),
    el('div', { class: 'end-line' }, words, tryFor(S, who, had), label));
}
function tryFor(S, who, had) {
  const key = `fate:${who.to.kind}/${who.to.id}`;
  const waits = fateTry(S.campaign, who.to);
  return draftAt(key, waits, { name: `what became of ${who.name}`,
    keep: () => keepTry(S, key, (c) => fateFor(c, who.to)?.words, (c) => {
      const now = fateFor(c, who.to);
      if (now?.words) throw new Error(YOURS);
      setFate(c, { to: who.to, name: who.name, words: waits.text, shown: false });
      dropFate(c, who.to);
    }),
    // One who has a line of the DM's gets no other one.
    another: had?.words ? null : () => S.again('fates', { only: who.to, made: waits.made, turn: (waits.turn || 1) + 1 }),
    drop: () => S.save((c) => dropFate(c, who.to)) });
}

function fatesBox(S) {
  const all = whoMattered(S.campaign, S.people);
  const first = all.filter((w) => w.matters > 0);
  // Nobody goes from the fold to the front by being written about, so nothing moves while the DM writes.
  const near = (first.length ? first : all).slice(0, FEW);
  const rest = all.filter((w) => !near.includes(w));
  const written = rest.filter((w) => w.had).length;
  const list = (who) => el('ul', { class: 'end-list' }, who.map((w) => fateRow(S, w)));
  const wait = rest.filter((w) => fateTry(S.campaign, w.to)).length;
  const more = [written && `${written} with a line`, wait && `${wait} with a first try`].filter(Boolean).join(', ');
  const open = fatesWanted(S.campaign, S.people).length;
  return el('div', { 'data-end-part': 'fates' }, box('What became of them', all.length ? fine('Those the campaign has the most of stand first. A line is saved when you leave its field.') : fine('Nobody is written down in this campaign.'),
    open && S.can('campaign_fates') ? el('div', { class: 'btnrow' }, btn(open === 1 ? 'A first try for one of them' : `A first try for ${open} of them`, () => S.again('fates'), { off: Boolean(writingNow()), keep: 'end:try:fates' }), fine('A model writes it from the record of the evenings. You see first what goes and what it costs. Each waits beside its field.')) : null,
    near.length ? list(near) : null, rest.length ? fold('end-more', `${rest.length} more${more ? `, ${more}` : ''}`, list(rest)) : null));
}

function wordBox(S) {
  const { lastWord } = endOf(S.campaign);
  return el('div', { 'data-end-part': 'word' }, box('The last word', el('label', { class: 'scr-line' }, el('span', { class: 'fine muted' }, 'How it ended, in your words. The players read it when you give them what they keep.'),
    field(S, 'word', typeof lastWord === 'string' ? lastWord : '', (text) => change(S, (l) => ({ ...l, lastWord: text.trim() })), { rows: '7', maxlength: String(WORD_LONG), 'aria-label': 'The last word' })),
  wordDraft(S, lastWord)));
}
function wordDraft(S, lastWord) {
  const waits = wordTry(S.campaign);
  return draftAt('word', waits, { name: 'the last word', keep: () => keepTry(S, 'word', (c) => endOf(c).lastWord, (c) => {
    if (typeof c.life?.lastWord === 'string' && c.life.lastWord.trim()) throw new Error(YOURS);
    c.life = { ...endOf(c), lastWord: waits.text };
    dropWord(c);
  }), another: S.can('campaign_check') && wordWanted(S.campaign) ? () => S.long('check') : null, drop: () => S.save(dropWord) });
}

export function windDownBoard(S) {
  if (isAway(S.campaign)) return putAwayBoard(S);
  if (!endOf(S.campaign).finishedAt) return askFirst(S);
  const five = winding(S.campaign, { open: session.isOpen(), ended: recapWaits(S.campaign) });
  const through = five.every((x) => x.done || x.left);
  return el('div', { class: 'board board-wind' }, tiles(S),
    el('div', { class: 'end-top' }, box(`Finishing ${S.campaign.name || 'the campaign'}`, rows(S)),
      el('div', { class: 'end-side' },
        box('Put it away', el('p', {}, through ? 'All of it is done.' : 'You can do this now, too. What is not done can wait.'), fine('It can still be read then, and nothing in it changes. You can take it out again.'),
          acts.canPutAway() ? el('div', { class: 'btnrow' }, btn('Put it away', () => S.act(() => acts.putAway(S.campaign)), { kind: through ? 'small' : 'ghost small', keep: 'end:away' })) : noServer()),
        box('Not done after all?', el('div', { class: 'btnrow' }, btn('Play on', () => S.act(async () => { await acts.playOn(S.campaign); life.see(null); }), { keep: 'end:play-on' })), fine('It puts the campaign back to Play. Nothing is lost.')))),
    checkBox(S), fatesBox(S), wordBox(S));
}

const noServer = () => fine('That needs the Toon Anvil server. This device is working by itself now.');

/* ------------------------------------------------------------------ */
/* put away                                                            */
/* ------------------------------------------------------------------ */

let asks = { of: null, name: '' };       // the name, typed before it is deleted

/** 3 pages, 2 maps and so on, out of what the server counted. */
const inWords = (counts) => Object.entries(counts).filter(([k]) => k !== 'campaigns').map(([k, n]) => countOf(k, n)).join(', ');

function deleteBox(S) {
  const held = heldNow(S);
  const { campaign } = S;
  if (asks.of !== campaign.id) asks = { of: campaign.id, name: '' };
  if (!held) return box('Delete it for good', fine('Counting what belongs to it...'));
  if (held.error) return box('Delete it for good', el('p', { class: 'end-first' }, held.error));
  const name = (campaign.name || '').trim();
  const ofNone = S.people.filter((p) => p.campaignId !== campaign.id).length;
  const press = btn('Delete it for good', () => S.act(async () => {
    if (await acts.deleteForGood(campaign, asks.name)) { asks = { of: null, name: '' }; life.see(null); }
  }), { kind: 'small', keep: 'end:delete', off: !held.saved || asks.name.trim() !== name });
  return box('Delete it for good',
    el('p', {}, el('strong', {}, 'What goes: '), `the campaign${Object.keys(held.counts).length > 1 ? `, ${inWords(held.counts)}` : ''}, and ${countOf('events', held.events)}.`),
    el('p', {}, el('strong', {}, 'What stays: '), `${held.heroes ? `${countOf('characters', held.heroes)}, in no campaign then` : 'the heroes'}, ${ofNone ? `${countOf('npcs', ofNone)} of no campaign, ` : ''}your homebrew, and the books on the shelf.`),
    fine('The computer keeps its daily copies of the records for 14 days. The Story is not in them.'),
    held.saved ? el('div', { class: 'end-delete' }, el('label', { class: 'scr-line' }, el('span', {}, `Look that the file is in your downloads. Then type the name: ${name}`),
      el('input', { type: 'text', autocomplete: 'off', value: asks.name, 'data-keep': 'end:name', 'aria-label': 'The name of the campaign', onInput: (e) => { asks.name = e.target.value; press.disabled = asks.name.trim() !== name; } })), press)
      : el('p', { class: 'end-first' }, held.fileAt ? 'Something changed since the last file. Save it again first.' : 'Save a file of it first.'));
}

export function putAwayBoard(S) {
  const { campaign } = S;
  if (!isAway(campaign)) return windDownBoard(S);
  const { fileAt } = endOf(campaign);
  const row = (name, says, button) => el('li', { class: 'check-row is-plain' }, el('div', { class: 'check-words' }, el('strong', {}, name), fine(says)), el('div', { class: 'btnrow' }, button));
  return el('div', { class: 'board board-away' }, lostWords(S), tiles(S),
    el('div', { class: 'end-top' }, box(`${campaign.name} is put away`,
      el('p', {}, 'It can be read, and nothing in it can be changed. It is out of the lists you pick from when you host. The heroes stay on the table and can go into another campaign.'),
      el('ul', { class: 'checks' }, row('Begin another campaign', 'From a book, or from a name.', btn('Begin', () => go('lobby'), { kind: 'small', keep: 'end:begin' })),
        row('Take it out again', 'Back to Play, as it was.', btn('Take it out', () => S.act(async () => { await acts.takeOut(campaign); life.see(null); }), { keep: 'end:back' })),
        row(fileAt ? 'Save the file again' : 'Save a file of it', fileAt ? `Last saved ${when(fileAt)}.` : 'One file with this campaign alone.', btn('Save the file', () => S.act(() => acts.saveToFile(campaign)), { keep: 'end:file' })))),
    keepsPlace('end-delete', deleteBox(S))), readBox(S));
}

/** What was written for its end, to read. */
function readBox(S) {
  const { lastWord } = endOf(S.campaign);
  const fates = fatesOf(S.campaign);
  if (!fates.length && !lastWord) return null;
  return box('How it ended', lastWord ? el('p', { class: 'end-word' }, lastWord) : null, fates.length ? el('ul', { class: 'end-read' }, fates.map((f) => el('li', {}, el('strong', {}, `${f.name}. `), f.words))) : null);
}

/** Back into play, from wherever it is offered. */
export const takeOutButton = (S, keep) => btn('Take it out again', () => S.act(async () => { await acts.takeOut(S.campaign); life.see(null); }), { kind: 'small', keep });

/** On every tab but the board of the end itself: it is finished, and how to play on. */
export function finishedNotice(S) {
  const at = endOf(S.campaign || {}).finishedAt;
  if (!at || isAway(S.campaign) || S.board === 'wind-down') return null;
  return el('div', { class: 'panel rivets away-notice', role: 'status' }, el('p', {}, el('strong', {}, `${S.campaign.name} is marked as finished`), `, ${when(at)}.`),
    el('div', { class: 'btnrow' }, btn('Play on', () => S.act(async () => { await acts.playOn(S.campaign); life.see(null); }), { kind: 'small', keep: 'finished:play-on' })));
}

/** On every tab: why nothing here can be changed. Null for a campaign that is in play. */
export function awayNotice(S) {
  if (!isAway(S.campaign)) return null;
  return el('div', { class: 'panel rivets away-notice', role: 'status' }, el('p', {}, el('strong', {}, `${S.campaign.name} is put away.`), ' You can read it, and nothing in it can be changed.'),
    el('div', { class: 'btnrow' }, takeOutButton(S, 'away:back')));
}
