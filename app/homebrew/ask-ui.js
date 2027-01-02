/**
 * Ask a model about the rest, on the screen: the press with its terms, how far
 * it is, and what came of it beside the rules of a power.
 *
 * There is one press in three places: at a power, at a subclass or class, and in
 * the list of "Balance all". It sends nothing. It opens a box that says who would
 * read the words, what leaves this computer and for how much, and that box has the
 * button that sends. The asking runs on the server (tools/lots.py), one at a time in
 * the whole app, and goes on when the DM is elsewhere.
 *
 * What a model said is held against the words by ask-rules.js and shown here to be
 * kept or put aside. Nothing of it counts before Keep. The answers lie on the server,
 * so they are there again after a reload; a kept rule is marked there once the bench
 * is saved, and is offered again where it was not.
 *
 * Players see nothing of this, and the server refuses them.
 */

import { classNamed, el, repaint, sources, toast } from '../core/store.js';
import { isDm } from '../core/session.js';
import { askLot, dealName, dealNotes, goesOut, inCents } from '../core/providers.js';
import { closeLot, lookAtLot, lotAtWork, lotEnded, lotNow, lotTerms, lotWords, onLot, startLot, stopLot } from '../modes/dm/lots.js';
import { go } from '../app.js';
import { afterPress } from './correct.js';
import { describeEffect, effectProblems } from './effects.js';
import { idleWords, ruleForm, ruleLine } from './rule-form.js';
import { askKey, isAbout, JOB, keep, keysOf, layBeside, letGo, markOf, MOST_TEXT, moreOf, readAnswer, refusedWords, restOf, switchOff, takenOver, waiting, waitingWords, workOf } from './ask-rules.js';

const HOST = 'data-ask';
const MOST = 400;                 // questions in one go, as tools/lots.py has it
const LONG = 60;                  // from here on it is said that it is a long job

/** { draw, redrawAt, benches(): the subclasses and classes on the bench, listed(): those of the list of Balance all, measure(uid) } */
let app = null;
export function useAsk(hooks) {
  app = hooks;
  onLot(moved);
  // Another window, or another device, may have asked or decided meanwhile.
  document.addEventListener('visibilitychange', () => { if (!document.hidden && isDm() && document.querySelector(`[${HOST}]`)) lookAgain(); });
}
/** What the server keeps by now, and whether a lot is at work. */
const lookAgain = () => Promise.all([read([...new Set(all().flatMap(keysOf))]), lookAtLot()]);

/* ------------------------------------------------------------------ */
/* what the server keeps                                               */
/* ------------------------------------------------------------------ */

const kept = new Map();           // key -> the answer, or null when there is none
let version = 0;                  // goes up with each answer and each mark
const wanted = new Set();         // the keys that are being asked for
let reading = null;
const laid = new WeakMap();       // one of the list -> the version that was laid beside it: its words never change

const some = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
/** The spells and classes there are, as ask-rules.js takes them. */
function here() {
  const { classes } = sources();
  return { classes, spells: classes.flatMap((c) => c.spellList || []).map((s) => s.name).filter(Boolean) };
}
const all = () => [...app.benches(), ...app.listed()];

/** Put what is known beside the powers, and ask the server for the rest. Called with every drawing. */
export function layAsked() {
  if (!isDm()) return;
  const known = here();
  for (const brew of app.benches()) layBeside(brew, answersFor(brew), known);
  for (const brew of app.listed()) if (laid.get(brew) !== version) { layBeside(brew, answersFor(brew), known); laid.set(brew, version); }
  const news = [...new Set(all().flatMap(keysOf))].filter((k) => !kept.has(k));
  if (news.length) read(news);
}

/** The answers about one subclass. What was kept on this bench and is not saved yet is marked here alone. */
function answersFor(brew) {
  const out = {};
  for (const f of brew.features || []) {
    const key = askKey(brew, f);
    const answer = kept.get(key);
    const mine = takenOver(f);
    if (answer) out[key] = mine.length ? { ...answer, marks: { ...answer.marks, ...Object.fromEntries(mine.map((id) => [markOf(brew, id), 'kept'])) } } : answer;
  }
  return out;
}

function read(keys) {
  for (const k of keys) { wanted.add(k); if (!kept.has(k)) kept.set(k, null); }       // what is on its way is not asked for twice
  reading ||= readAll().finally(() => { reading = null; });
  return reading;
}
async function readAll() {
  let news = false;
  while (wanted.size) {
    const now = [...wanted];
    wanted.clear();
    const was = version;
    // eslint-disable-next-line no-await-in-loop
    const got = await askLot({ do: 'asked', keys: now });
    if (!got.ok) { for (const k of now) if (!kept.get(k)) kept.delete(k); break; }       // the next drawing asks again
    // Something was decided meanwhile, and this answer is from before it.
    if (version !== was) { now.forEach((k) => wanted.add(k)); continue; }
    for (const k of now) {
      const is = got.asked?.[k] || null;
      if (JSON.stringify(is) !== JSON.stringify(kept.get(k))) { kept.set(k, is); news = true; }
    }
    if (news) version += 1;
  }
  if (news) afterPress(app.draw);
}

/** What the DM decided about parts of an answer for this subclass: here at once, and on the server. */
async function mark(brew, key, parts, how) {
  const ids = parts.map((id) => markOf(brew, id));
  const answer = kept.get(key);
  if (!answer) return;
  const marks = { ...answer.marks };
  for (const id of ids) if (how === null) delete marks[id]; else marks[id] = how;
  kept.set(key, { ...answer, marks });
  version += 1;
  const done = await Promise.all(ids.map((part) => askLot({ do: 'mark', key, part, how })));
  if (done.some((x) => !x.ok)) toast('That was not written down. It may be asked about again later.', 'warn');
}

/** The bench was saved: the rules that were kept there are not proposed again. */
export function keptIsSaved(brew) {
  for (const f of brew.features) {
    const ids = takenOver(f);
    if (ids.length) mark(brew, askKey(brew, f), ids, 'kept');
  }
}
/** Did the DM keep rules of a model on this bench? */
export const hasKept = (brew) => (brew.features || []).some((f) => takenOver(f).length);

/** A record was removed: what models said of its words goes too, unless another one has the same power. */
export function forgetAsked(record) {
  if (!isDm() || !record?.features) return;
  const others = new Set(all().filter((b) => b.id !== record.id).flatMap(keysOf));
  const keys = keysOf(record).filter((k) => !others.has(k) && !(app.saved?.() || []).some((b) => b.id !== record.id && b.features && keysOf(b).includes(k)));
  if (!keys.length) return;
  askLot({ do: 'forget', keys });
  for (const k of keys) kept.delete(k);
  version += 1;
}

/* ------------------------------------------------------------------ */
/* what is left                                                        */
/* ------------------------------------------------------------------ */

const rests = new WeakMap();      // features -> { sig, rest }: reading a subclass anew takes a moment, and a screen is drawn at every letter
function restFor(brew) {
  const sig = JSON.stringify([brew.class, (brew.features || []).map((f) => [f.name, f.level, f.text, (f.suggestions || []).map((s) => [s.on, s.accepted, s.confidence, s.own, s.effect])])]);
  const had = rests.get(brew.features);
  if (had?.sig === sig) return had.rest;
  const rest = restOf(brew, here());
  rests.set(brew.features, { sig, rest });
  return rest;
}
/** Every power with something left: [{ brew, at }]. `fresh`: only where no model was asked yet. */
const left = (brews, fresh = true) => brews.flatMap((brew) => restFor(brew).filter((r) => r.ask && !(fresh && kept.get(askKey(brew, brew.features[r.at])))).map((r) => ({ brew, at: r.at })));

/* ------------------------------------------------------------------ */
/* the press                                                           */
/* ------------------------------------------------------------------ */

let open = null;                  // { place, list, title, work, deal, trouble, setup, busy, at }: one box at a time
let shut = '';                    // the lot whose last words were closed
const mine = () => { const x = lotNow(); return x?.job === JOB ? x : null; };
const works = () => { const x = lotAtWork(); return x?.job === JOB ? x : null; };
const isAt = (place) => mine()?.about?.place === place;

let seen = '';
/** The lot went on: what came is fetched, and the boxes say how far it is. */
function moved() {
  const x = mine();
  const now = x ? `${x.id} ${x.done} ${x.how}` : '';
  if (now !== seen) {
    const goes = now && (seen || x.how === 'works');
    seen = now;
    if (goes && isDm()) read([...new Set(all().flatMap(keysOf))]);
  }
  afterPress(paintAsk);
}

/** The boxes alone. Who stood in one that is gone stands at what took its place. */
function paintAsk() {
  const at = document.activeElement?.closest?.(`[${HOST}]`);
  repaint(HOST);
  if (at?.isConnected && !at.contains(document.activeElement)) at.querySelector('[data-ask-head], button')?.focus({ preventScroll: true });
}

const focusOn = (place) => [...document.querySelectorAll(`[${HOST}]`)].find((n) => n.getAttribute(HOST) === place)?.querySelector('[data-ask-head]')?.focus();

/** `find()` says what is left at this moment: it is asked again once the server has said what was answered meanwhile. */
async function look(place, find) {
  const now = { place, find, list: [], over: 0, title: '', work: null, deal: null, trouble: '', setup: false, busy: false, at: 0 };
  open = now;
  paintAsk();
  focusOn(place);
  await lookAgain();
  if (open === now) await terms(now);
}

async function terms(now, deal = null) {
  const { list, title } = now.find();
  Object.assign(now, { list: list.slice(0, MOST), over: Math.max(0, list.length - MOST), title, deal: null, trouble: '', setup: false, at: 0 });
  now.work = { ...workOf(now.list, here(), title), about: { place: now.place } };
  if (!now.work.asks.length) { now.trouble = list.length ? 'There are no words in it to ask about.' : 'All of it was asked about meanwhile. The answers stand at the powers.'; paintAsk(); return; }
  paintAsk();
  const got = deal || await lotTerms(now.work);
  if (open !== now) return;
  if (got.ok) now.deal = got; else Object.assign(now, { trouble: got.reason, setup: Boolean(got.setup) });
  paintAsk();
}

async function send(now) {
  now.busy = true;
  now.trouble = '';
  paintAsk();
  const got = await startLot(now.work, null, now.deal);
  now.busy = false;
  if (got.ok) { if (open === now) open = null; shut = ''; } else {
    // Something is another way than it said here: the list and the terms are made anew, and the DM presses again.
    if (got.askAgain && open === now) { await lookAgain(); if (open === now) await terms(now); }
    now.trouble = [got.reason, now.trouble].filter(Boolean).join(' ');
    now.setup = now.setup || Boolean(got.setup) || got.status === 402;
  }
  paintAsk();
  focusOn(now.place);
}

const button = (name, onClick, more = {}) => el('button', { type: 'button', class: 'act ghost small', onClick, ...more }, name);
const line = (...words) => el('p', { class: 'fine' }, ...words);
// With a key, so that a redraw of the workshop finds the focus again.
const head = (words) => el('h4', { tabindex: '-1', 'data-ask-head': '', 'data-keep': 'ask:head' }, words);

/** Who reads it, what leaves, and for how much. */
function termLines({ deal, work, over, list }) {
  const n = deal.questions;
  const out = goesOut(deal);
  const cost = !deal.paid ? 'It costs nothing.' : deal.cents === null || deal.cents === undefined ? 'It gives no price, so nobody can say what it costs.'
    : `It costs ${inCents(deal.cents)}${deal.mostCents ? `, and ${inCents(deal.mostCents)} at the most` : ''}.`;
  return [
    line(el('strong', {}, some(n, 'question')), n > 1 ? ', one for each power, to ' : ' to ', el('strong', {}, deal.service === 'ollama' ? deal.name || deal.model : dealName(deal)),
      deal.service !== 'ollama' ? '.' : deal.away ? ' on another computer of yours.' : ' on this computer.', ` ${cost}`),
    line(out ? el('strong', {}, `The text of ${n > 1 ? 'these powers' : 'this power'} leaves this computer.`) : 'Nothing leaves this computer. It can take a while.', out && dealNotes(deal) ? ` ${dealNotes(deal)}` : ''),
    list.length > n ? line(`Of these ${list.length} powers some have the very same words. Those are asked about once.`) : null,
    deal.answered?.length ? line(n === 1 ? 'A model was asked about it before. A new answer takes the place of the old one.' : `${some(deal.answered.length, 'of them was', 'of them were')} asked before. A new answer takes the place of the old one.`) : null,
    deal.over ? el('p', { class: 'fine is-warn', role: 'alert' }, deal.over) : null,
    over ? line(`That is as many as go at a time. ${some(over, 'more power waits', 'more powers wait')} for the next press.`)
      : n > LONG ? line('That is a long job. You can go on meanwhile, and stop it at any time. What was answered is kept.') : null,
    exactly(work)];
}

/** The very words that go, one question after the other. */
function exactly(work) {
  const at = Math.min(open?.at || 0, work.asks.length - 1);
  const step = (by) => () => { open.at = at + by; paintAsk(); };
  return el('details', { 'data-keep': 'ask:exactly' }, el('summary', {}, 'Read exactly what is asked'),
    work.asks.length > 1 ? el('div', { class: 'btnrow' }, button('Back', step(-1), { disabled: at < 1, 'data-keep': 'ask:back' }), el('span', { class: 'fine' }, `Question ${at + 1} of ${work.asks.length}`),
      button('Next', step(1), { disabled: at >= work.asks.length - 1, 'data-keep': 'ask:next' })) : null,
    el('pre', { tabindex: '0', 'aria-label': 'The question' }, work.asks[at].prompt),
    line('The same words go before each question:'), el('pre', { tabindex: '0', 'aria-label': 'What goes before each question' }, work.system));
}

function box(place) {
  const now = open;
  const other = lotAtWork();
  const n = now.deal?.questions;
  const sends = n && !other && !now.deal.over ? button(now.busy ? 'Sending...' : goesOut(now.deal) ? `Send ${some(n, 'question')} to ${now.deal.away ? 'the other computer' : now.deal.label}` : `Ask ${some(n, 'question')}`, () => send(now),
    { class: 'act small', disabled: now.busy, 'data-keep': 'ask:send' }) : null;
  return el('div', { class: 'hb-askbox', role: 'group', 'aria-label': 'Ask a model' }, head('Ask a model'),
    line('A model reads the words and proposes rules. The app checks each against the words, and nothing counts until you keep it.'),
    ...(now.deal ? termLines(now) : now.trouble ? [] : [line('Looking up who would do it. Nothing is sent yet.')]),
    now.trouble ? el('p', { class: 'fine is-warn', role: 'alert' }, now.trouble) : null,
    now.deal && other ? line(`Another long work is under way: ${lotWords(other)}. Wait for it, or stop it first.`) : null,
    el('div', { class: 'btnrow' }, sends,
      now.setup || now.deal?.over ? button('Open Settings', () => go('settings/keys'), { class: 'act small', 'data-keep': 'ask:settings' }) : null,
      now.trouble && !now.deal && now.work?.asks.length ? button('Check again', () => terms(now), { 'data-keep': 'ask:again' }) : null,
      button('Not now', () => { open = null; paintAsk(); document.querySelector(`[data-keep="${CSS.escape(`ask:open:${place}`)}"]`)?.focus(); }, { 'data-keep': 'ask:no' })));
}

/** How far it is, with Stop. */
function progress(x) {
  return el('div', { class: 'hb-askbox', role: 'group', 'aria-label': 'A model is at work' }, head('A model is at work'),
    line('You can go on meanwhile. What was answered is kept.'),
    el('div', { class: 'hb-progress' }, el('progress', { max: String(x.of), value: String(x.done), 'aria-label': 'Answered' }),
      el('span', {}, `${x.done} of ${x.of} answered${x.lost ? `, and ${x.lost} of them brought nothing` : ''}`),
      button('Stop', stopLot, { 'data-keep': 'ask:stop', 'aria-label': 'Stop asking', title: x.deal.paid ? `${dealName(x.deal)} may count the question that is under way.` : null })));
}

/** How it ended, until that is closed. */
function endOf(x) {
  const how = x.how === 'stopped' ? `Stopped after ${x.done} of ${x.of}.${x.mayBePaid ? ' The last question was already sent and may be paid for.' : ''}${x.done ? ' What was answered is kept.' : ''}`
    : x.how === 'failed' ? `It ended after ${x.done} of ${x.of}. ${x.trouble}${x.done - x.lost > 0 ? ' What was answered is kept.' : ''}`
      : x.of === 1 ? 'The model has answered.' : `The model has answered ${x.done - x.lost} of ${x.of} questions.`;
  return el('div', { class: `hb-askbox is-over${x.how === 'failed' ? ' is-trouble' : ''}`, role: 'group', 'aria-label': 'What came of asking' },
    el('p', { class: 'fine', tabindex: '-1', 'data-ask-head': '' }, how, x.how === 'done' && x.lost ? ` ${some(x.lost, 'answer')} could not be used: ${x.trouble}` : ''),
    button('Close', () => { shut = x.id; closeLot(); }, { 'data-keep': 'ask:close', 'aria-label': 'Close this message' }));
}

/**
 * The press at one place, and what it opens. `words()` gives what stands there while
 * nothing is open: { say, press, name, list, title }, `list` as workOf() takes it.
 */
function askHost(place, words) {
  const paint = () => {
    const x = mine();
    const ended = x && x.how !== 'works' && isAt(place) && shut !== x.id && lotEnded();
    if (works() && isAt(place)) return [progress(x)];
    const { say, press, name, list, title } = words();
    return [ended ? endOf(x) : null, ...[].concat(say || []),
      open?.place === place ? box(place) : press && list.length ? el('div', { class: 'btnrow' }, button(press, () => look(place, words), { 'data-keep': `ask:open:${place}`, 'aria-label': name })) : null];
  };
  const host = el('div', { class: 'hb-model', [HOST]: place });
  const fill = () => host.replaceChildren(...paint().filter(Boolean));
  host.paint = () => { const keepIt = place && host.contains(document.activeElement) ? document.activeElement.dataset.keep : null; const folds = [...host.querySelectorAll('details[open]')].map((d) => d.dataset.keep);
    fill();
    for (const d of host.querySelectorAll('details')) if (folds.includes(d.dataset.keep)) d.open = true;
    if (keepIt) host.querySelector(`[data-keep="${CSS.escape(keepIt)}"]:not(:disabled)`)?.focus({ preventScroll: true }); };
  fill();
  return host;
}

/** The line at the head of the workshop while a model is at work for a place that is not in sight, such as after a reload. */
export function atWork() {
  if (!isDm()) return null;
  const host = el('div', { class: 'hb-model', [HOST]: 'top' });
  const inSight = (place) => [...document.querySelectorAll(`[${HOST}]`)].some((n) => n.getAttribute(HOST) === place && n.getClientRects().length);
  host.paint = () => { const x = works(); host.replaceChildren(...(x && !inSight(x.about?.place) ? [progress(x)] : [])); };
  // The rest of the screen is not there yet.
  queueMicrotask(() => { if (host.isConnected) host.paint(); });
  return host;
}

/* ------------------------------------------------------------------ */
/* at a power                                                          */
/* ------------------------------------------------------------------ */

const when = (at) => (at ? `, ${new Date(at * 1000).toLocaleDateString([], { day: 'numeric', month: 'long' })}` : '');
const who = (by) => (!by?.model ? 'a model' : by.service === 'ollama' ? `${by.name || by.model} on ${by.away ? 'another computer' : 'this computer'}` : dealName(by));

/** What came of asking about one power, in lines. */
function cameOf(brew, f, at) {
  const a = f._asked;
  if (!a) return [];
  const waits = a.proposals.length + a.doubts.length;
  const answer = kept.get(a.key);
  const aside = answer?.marks || {};
  const back = Object.values(aside).includes('no') ? readAnswer(answer.said, brew, at, here()).proposals.filter((p) => aside[markOf(brew, p.id)] === 'no').map((p) => p.id) : [];
  const nothing = a.broken ? 'What it said could not be read.' : waits || a.refused.length || back.length ? '' : a.known ? 'What it proposed is there already.'
    : takenOver(f).length ? '' : 'It found no more rule that the app can hold. The words stay on the sheet.';
  return [el('p', { class: 'muted fine' }, [`Asked: ${who(a.by)}${when(a.when)}.`, nothing, refusedWords(a.refused)].filter(Boolean).join(' '), ' ',
    back.length ? button(`Show ${back.length === 1 ? 'the one' : `the ${back.length}`} you put aside`, () => { mark(brew, a.key, back, null); app.draw(); }, { 'data-keep': `ask:aside:${a.key}` }) : null)];
}

/** The press under the rules of one power, and what came of the last one. `id` is that of its rules. */
export function askFeature(brew, f, at, id) {
  if (!isDm() || !String(f.text || '').trim()) return null;
  if (f.text.trim().length > MOST_TEXT) return line('This text is too long to be one power, so no model is asked about it.');
  return askHost(`power:${id}`, () => ({ say: cameOf(brew, f, at), press: f._asked ? 'Ask a model again' : 'Ask a model about this', name: `Ask a model about ${f.name || 'this power'}`, list: [{ brew, at }], title: brew.name || f.name }));
}

const proposalAt = (id, p) => `ask:${id}:${p.id}`;
/** The form of a proposal that is changed first, while there is one. */
export const changing = (f) => Boolean(f._change && f._asked?.proposals.some((p) => p.id === f._change.id));

/** Where the DM goes on after a decision: the next one, or the rule that was kept. */
function goOn(f, id, before, to = null) {
  const list = f._asked.proposals;
  const next = list[Math.min(before, list.length - 1)];
  app.redrawAt(next ? `${proposalAt(id, next)}:keep` : to ?? `rule:${id}:add`);
}

/** The words may have been changed since, and the press came before the screen was drawn anew. Then nothing is done, and that is said. */
function isOld(brew, f) {
  if (isAbout(brew, f)) return false;
  f._change = null;
  toast('The words of this power have changed, so what a model said of the old ones is put away. Nothing was kept or switched off.', 'warn');
  afterPress(app.draw);
  return true;
}

function keepIt(brew, f, id, p, effect = null) {
  if (isOld(brew, f)) return;
  const at = f._asked.proposals.indexOf(p);
  const ids = keep(f, p.id, effect);
  f._change = null;
  toast(`Kept${ids.length > 1 ? `, with ${some(ids.length - 1, 'rule')} it needs` : ''}. It counts once you save.`, 'ok');
  goOn(f, id, at, `rule:${id}:${f.suggestions.findIndex((s) => s.asked === p.id)}:change`);
}

/** What a model proposes for one power, above its rules: each with the words it rests on. */
export function proposals(brew, f, id, have) {
  const list = f._asked?.proposals || [];
  if (!isDm() || !list.length) return [];
  // A proposal may lean on a pool or a stance that is proposed beside it.
  const more = (type) => list.filter((p) => p.effect.type === type).map((p) => p.effect);
  const wide = { ...have, pools: [...new Set([...have.pools, ...more('resource').map((e) => e.name)])], toggles: [...have.toggles, ...more('toggle')], tables: [...have.tables, ...more('roll_table').map((e) => e.name)] };
  const small = (text, cls) => (text ? el('small', { class: cls }, text) : null);
  return [el('div', { class: 'hb-asked', role: 'group', 'aria-label': `What a model proposes for ${f.name || 'this power'}` }, list.map((p) => {
    const at = proposalAt(id, p);
    if (f._change?.id === p.id) {
      return ruleForm(f._change.form, { id: at, have: wide, isNew: true, done: (effect) => keepIt(brew, f, id, p, effect),
        cancel: () => { f._change = null; app.redrawAt(`${at}:change`); } });
    }
    const words = ruleLine(p.effect, wide);
    const press = (label, key, onClick, cls = 'act ghost small') => button(label, onClick, { class: cls, 'data-at': `${at}:${key}`, 'aria-label': `${label}: ${words}` });
    const needs = p.needs.map((n) => list.find((x) => x.id === n)).filter(Boolean).map((x) => describeEffect(x.effect));
    const old = p.mends === null ? null : f.suggestions?.[p.mends];
    const beside = p.beside.map((i) => f.suggestions?.[i]).filter(Boolean).map((s) => ruleLine(s.effect, have));
    return el('div', { class: 'rule-line is-proposed' }, el('div', { class: 'rule-say' },
      el('span', { class: 'chip accent' }, 'Proposed by a model'),
      el('div', { class: 'rule-what' }, words),
      small(moreOf(p.effect)),
      old ? small(`It takes the place of: ${ruleLine(old.effect, have)}${moreOf(old.effect) ? `. ${moreOf(old.effect)}` : ''}`) : null,
      small(`It rests on: "${p.quote}"`),
      ...p.notes.map((n) => small(n, 'is-idle')),
      needs.length ? small(`Keep takes along what it needs: ${needs.join('; ')}`) : null,
      p.offered !== null ? small('The app read this too and was not sure, so it stands below, switched off.') : null,
      beside.length ? small(`There is a rule of this kind already: ${beside.join('; ')}. Both would count.`, 'is-idle') : null,
      ...effectProblems(p.effect, have.columns).map((x) => small(x.say, 'is-wrong')),
      small(idleWords(p.effect, wide), 'is-idle')),
    el('div', { class: 'btnrow' },
      press('Keep', 'keep', () => keepIt(brew, f, id, p), 'act small'),
      press('Not this', 'no', () => {
        if (isOld(brew, f)) return;
        const was = list.indexOf(p);
        const { key } = f._asked;
        mark(brew, key, letGo(f, p.id), 'no');
        goOn(f, id, was);
      }),
      press('Change it first', 'change', () => {
        f._change = { id: p.id, form: { effect: structuredClone(p.effect), typed: {} } };
        app.draw();
        ([...document.querySelectorAll('.rule-form [data-keep]')].find((n) => n.dataset.keep.startsWith(`rule:${at}:`)) || document.querySelector('.rule-form button'))?.focus();
      })));
  }))];
}

/** A doubt about the rule at this place among those of a power, to stand under it. */
export function doubts(brew, f, i, id, words) {
  return (isDm() && f._asked?.doubts.filter((d) => d.at === i) || []).map((d) => el('div', { class: 'rule-clash hb-doubt', role: 'group', 'aria-label': `A doubt about: ${words}` },
    el('p', {}, el('strong', {}, 'A model doubts this: '), d.why, el('small', {}, ` It rests on: "${d.quote}"`)),
    el('div', { class: 'btnrow' },
      button('Switch it off', () => {
        if (isOld(brew, f) || !switchOff(f, d.id).length) return;
        app.redrawAt(`rule:${id}:${i}:${f.suggestions[i].own ? 'own' : 'on'}`);
      }, { 'data-at': `ask:${id}:${d.id}:off`, 'aria-label': `Switch it off: ${words}` }),
      button('It is right', () => {
        if (isOld(brew, f)) return;
        mark(brew, f._asked.key, letGo(f, d.id), 'right');
        app.redrawAt(`rule:${id}:${i}:change`);
      }, { 'data-at': `ask:${id}:${d.id}:right`, 'aria-label': `It is right: ${words}` }))));
}

/** The mark at the name of a power that has something to look over. */
export function chipOf(f) {
  const n = isDm() ? (f._asked?.proposals.length || 0) + (f._asked?.doubts.length || 0) : 0;
  return n ? el('span', { class: 'chip accent', style: 'margin-left:8px' }, `${n} to look over`) : null;
}

/* ------------------------------------------------------------------ */
/* at a subclass or a class, and in the list                           */
/* ------------------------------------------------------------------ */

const answered = (brew) => (brew.features || []).some((f) => kept.get(askKey(brew, f)));
/** The first thing to look over in a subclass: its place for redrawAt(). `idOf(i)` is the id of the rules of a feature. */
function firstOf(brew, idOf) {
  const i = brew.features.findIndex((f) => f._asked && f._asked.proposals.length + f._asked.doubts.length);
  if (i < 0) return null;
  const { proposals: [p], doubts: [d] } = brew.features[i]._asked;
  return p ? `${proposalAt(idOf(i), p)}:keep` : `ask:${idOf(i)}:${d.id}:off`;
}
/** Go to it, when there is one. */
export function toFirst(brew, idOf) {
  const at = firstOf(brew, idOf);
  if (at) app.redrawAt(at);
  return Boolean(at);
}

/** "Ask a model about the rest", for all powers of a subclass or class, with what waits and what was kept. */
export function askRest(brew, idOf, measures = true) {
  if (!isDm()) return null;
  return askHost(`all:${brew._uid}`, () => {
    const list = left([brew]);
    const waits = waitingWords(brew);
    const n = (brew.features || []).reduce((sum, f) => sum + takenOver(f).length, 0);
    const say = [
      waits ? el('div', { class: 'hb-found' }, el('span', { class: 'hb-info' }, el('strong', {}, waits), waiting(brew).rules ? ' What it proposes counts only once you keep it.' : ' A rule it doubts counts until you switch it off.'),
        button('Look at the first', () => toFirst(brew, idOf), { class: 'act small', 'data-keep': `ask:first:${brew._uid}` })) : null,
      n ? el('div', { class: 'hb-found' }, el('span', { class: 'hb-info' }, `You took over ${some(n, 'answer')} of a model here. Save, and the heroes have ${n === 1 ? 'it' : 'them'}.${measures ? ' More of it can be measured now, so its number may move. That is not a change in balance.' : ''}`),
        measures ? button('Measure it again', () => app.measure(brew), { 'data-keep': `ask:measure:${brew._uid}` }) : null) : null,
      list.length ? line(`${some(list.length, 'power has', 'powers have')} words the app could not read, or was not sure of. A model can look at ${list.length === 1 ? 'it' : 'them'}.`)
        : !waits && answered(brew) && left([brew], false).length ? line('A model was asked about all that is left. Each power says what came of it.') : null].filter(Boolean);
    return { say, press: 'Ask a model about the rest', name: `Ask a model about the rest of ${brew.name || 'this'}`, list, title: brew.name || classNamed(brew.class) };
  });
}

/** The same for all of a list whose measure is thin, or that could not be measured for want of rules. */
export function askList(brews) {
  if (!isDm() || !brews.length) return null;
  return askHost('list', () => {
    const list = left(brews);
    const of = new Set(list.map((x) => x.brew)).size;
    const waits = brews.filter((b) => waiting(b).features).length;
    return { say: [
      waits ? line(el('strong', {}, `A model proposes something for ${some(waits, 'subclass', 'subclasses')}.`), ' It stands at each of them below. Open one to look it over.') : null,
      list.length ? line(`Too little of ${some(of, 'subclass', 'subclasses')} could be measured. ${list.length} of ${of === 1 ? 'its' : 'their'} powers ${list.length === 1 ? 'has' : 'have'} words the app could not read, or was not sure of. A model can look at ${list.length === 1 ? 'it' : 'them'}.`) : null].filter(Boolean),
    press: 'Ask a model about the rest', name: 'Ask a model about the rest of those that were hardly measured', list, title: of === 1 ? list[0].brew.name : some(of, 'subclass', 'subclasses') };
  });
}

/** What a model has to say of one of a list: { words, waits }, or null. */
export function saysOf(brew) {
  if (!isDm() || !brew?.features?.some((f) => f._asked)) return null;
  const words = waitingWords(brew);
  return { words: words || 'A model was asked about it, and nothing of that waits for you.', waits: Boolean(words) };
}

/** Where the bench looks first: is a lot of this at work? */
export const beginAsk = () => { if (isDm()) lookAtLot(); };
