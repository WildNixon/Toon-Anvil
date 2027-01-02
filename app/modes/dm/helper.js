/**
 * The helper: one card at the side of the DM's five tabs, and the drafts it
 * brings back.
 *
 * What it can do is a list of its own, helper-offers.js. This file shows at
 * most three that fit, a box for the DM's own words, and the ways that need no
 * service. It asks for one thing at a time, and lays down what comes.
 *
 * Nothing is sent without a press. Before a press the card says on which rung
 * it is done, for about how much, and what leaves this computer. onTerms()
 * holds the press to that, and asks when it is not so any more. The server has
 * the last word on limits and on what may leave.
 *
 * What comes back waits. A line for something open, and an idea, wait on their
 * scene (screen-parts.js, screen-things.js). Any other draft waits here, at
 * the top of its tab, in this tab of the browser, until the DM keeps it or
 * throws it away. Nothing of a draft is in the campaign or on a player's page.
 */

import { el, getState, repaint, selfPainting, toast } from '../../core/store.js';
import { go as openPlace } from '../../app.js';
import * as session from '../../core/session.js';
import { capabilitiesOn, costWords, dealName, generateText, inCents, onSpent, onTerms, spendSummary } from '../../core/providers.js';
import { TABS, oddNumber, wordsOf } from '../../core/screen.js';
import { newId } from '../../core/pages.js';
import { askSheet } from '../../ui/kit.js';
import * as life from '../../ui/life-row.js';
import { recapWaits, writeRecap } from '../lobby/close.js';
import { state as fight } from './runner.js';
import { btn, fine } from './screen-parts.js';
import { fillWith } from './screen-campaign.js';
import { canTell, tellPlayers } from './tell.js';
import { booksOut, canWrite, couldDo, hold, isHere, knowsModels, madeBy, rungName, stayHere, whoDoes, writingNow } from './screen-model.js';
import { smallName } from '../../core/play-works.js';
import { OFFERS, foeNow, isFast, offerOf, offersFor, openIn, recapHere, rolled, rungOf, smallOwn } from './helper-offers.js';
import { askLong, longOpen, longPart } from './long-work.js';
import { lookAtLot, lotAtWork, lotWords, onLot } from './lots.js';
import { cueNow } from './social.js';
import { along, leavesToo, soundsLine } from './voice.js';
import { lastNight } from './after.js';
import { asDraft, madeLine } from './draft-keys.js';
import { askIsHere, typing } from './desk-keys.js';

const CARD = 'data-helper';
const DRAFTS = 'data-helper-drafts';
const MOST = 3;
const LONG = 600;            // letters of a question

/* What this device remembers: folded or not, "do it on this computer", and what the DM does not want to read again. */
const KEY = 'toonanvil.helper';
const pref = { shut: false, here: false, quiet: [], ...(() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } })() };
const remember = (more) => { Object.assign(pref, more); try { localStorage.setItem(KEY, JSON.stringify(pref)); } catch { /* it is open the next time */ } };

stayHere(pref.here);

/* The drafts, for this tab of the browser: { id, offer, campaign, scene, tab, title, text, made, about, typed, seed, turn, cut } */
const KEPT = 'toonanvil.helper.drafts';
let drafts = (() => { try { const d = JSON.parse(sessionStorage.getItem(KEPT)); return Array.isArray(d) ? d.filter((x) => x?.id && offerOf(x.offer)) : []; } catch { return []; } })();
const setDrafts = (next) => { drafts = next; try { sessionStorage.setItem(KEPT, JSON.stringify(drafts)); } catch { /* until the page is loaded again */ } };

let now = null;              // the screen as it was drawn last: { S, tab }
const view = { more: false, asks: null, typed: {}, rung: '', busy: '', trouble: '' };
const said = new Map();      // rung -> what the server says of it


const listen = () => { life.onMove(() => repaint(CARD)); onLot(() => { repaint(CARD); }); lookAtLot(); onSpent(() => { said.clear(); repaint(CARD); lookAtNight(); }); };
let listening = false;

/* What this evening has cost of its limit. The server holds to it. The card only shows no press that it would refuse. */
const LOOK_MS = 60 * 1000;
let night = null;            // { spent, most }
let looked = 0;
async function lookAtNight() {
  looked = Date.now();
  const { eveningSpent: spent = 0, eveningCents: most = null } = (await spendSummary()).limits || {};
  if (night?.spent === spent && night?.most === most) return;
  night = { spent, most };
  repaint(CARD);
  repaint(DRAFTS);
}
const noRoom = (deal) => Boolean(deal?.paid && night && night.most !== null && (night.spent >= night.most || night.spent + (deal.cents || 0) > night.most));

/* ------------------------------------------------------------------ */
/* this moment, and who would do it                                    */
/* ------------------------------------------------------------------ */

function factsOf({ S, tab }, more = {}) {
  return { S, tab, run: S.run, step: life.board(), session: session.isOpen() && session.started(), scene: S.scene, open: openIn(S), recap: recapHere(S), cue: cueNow(),
    turn: fight.started ? fight.combatants[fight.turn] : null, fighters: fight.combatants, foe: foeNow(S), all: getState().characters || [],
    after: lastNight(S.campaign, () => repaint(CARD)), can: (job) => Boolean(whoDoes(job)), typed: '', kind: '', seed: '', here: false, ...more };
}

/**
 * The rung of a press: what the DM chose for it, else the one of the job. What may not leave has no choice.
 * Another one of a draft is on the rung that draft was asked on (`made`), whatever was chosen since for the next press.
 */
const rungFor = (o, made = null) => (rungOf(o) === 'here' ? null : (made ? made.on?.rung : view.rung) || (pref.here ? 'here' : null));
/** Who does it at this moment, or null for nobody, or undefined until the server has said. The app itself is nobody. */
function dealOf(o, made = null) {
  if (o.own) return null;
  const rung = rungFor(o, made);
  if (!rung) return whoDoes(o.job);
  if (!said.has(rung)) {
    said.set(rung, undefined);
    capabilitiesOn(rung).then((got) => { said.set(rung, got); repaint(CARD); });
  }
  const got = said.get(rung);
  if (got === undefined) return undefined;
  const deal = got?.willDo?.[o.job];
  return deal?.service ? deal : null;
}

/** The DM keeps to the model on this computer, and it is not running. Nothing goes to a service instead. */
const hereIsOff = () => pref.here && knowsModels() && !canWrite();

/** What of this moment has to do with how the book is written: the scene that goes along already is no sample of it. */
const mannerOf = (o, f) => ({ not: o.scene && f.scene ? wordsOf(f.scene) : '', ...(o.manner?.(f) || {}) });
/** "this scene of your book, and how your book is written, in a few words". What goes along stands before what else is said there. */
const sends = (o, f) => o.words(f).leaves.replace(/(?:\. .*)?$/, (rest) => leavesToo(f.S.campaign, o.job, o.scene ? `${f.scene?.id} ${f.scene?.updatedAt}` : '', () => mannerOf(o, f)) + rest);

/** [ "Quick, about 0.05 cents", "Sends only what you type" ] */
const terms = (o, f, deal) => (deal === undefined ? ['Asking what it costs', ''] : !deal ? [hereIsOff() && !view.rung ? 'You chose this computer\'s model, and it does not run now. Start it, or press its button again to use a service' : 'No model is set up for this', '']
  : noRoom(deal) ? [`Tonight's limit of $${(night.most / 100).toFixed(2)} has no room for this`, 'Settings can raise it']
  : deal.paid ? [`${rungName(deal)}, ${inCents(deal.cents)}`, `Sends only ${sends(o, f)}`] : !isHere(deal) ? ['Your Ollama on another computer, free', `Sends only ${sends(o, f)}`] : ['Here, free', 'Nothing leaves this computer']);

/* ------------------------------------------------------------------ */
/* one press                                                           */
/* ------------------------------------------------------------------ */

const costs = (got) => { const c = got.spend?.cents; return c ? ` It cost ${inCents(c)}.` : ''; };
const readFirst = (words, too) => (deal) => askSheet('Read what is sent', (done) => el('div', { class: 'helper-read' }, el('p', { class: 'fine' }, `These words go to ${dealName(deal)}. ${costWords(deal)}${deal.keptDays ? ` The company keeps them for up to ${deal.keptDays} days.` : ''}`),
  el('blockquote', {}, words), too ? fine(`With them goes ${too.replace(/^, and /, '')}.`) : null, el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(true) }, 'Send them')), 'Do not send');

/**
 * Ask for one thing. A second press while it is under way sends nothing. `old` is the draft it takes the place of,
 * with how that was `made`, what it is `about` and its `title`. The terms that were agreed for it are the ones another
 * one goes by, so a dearer one is asked about.
 */
async function run(id, { typed = '', old = null, made: was = null, about = null, title = '', only = null, kind = '', seed = newId('sd'), turn = 1, tab = now.tab, scene = now.S.scene } = {}) {
  const o = offerOf(id);
  const S = { ...now.S, scene };
  const home = S.campaign?.id || '';      // the answer belongs to it, whatever is open by then
  const anew = Boolean(old || only);
  const hand = handOn();
  const held = hold();
  if (!held) { toast('The model is still writing', 'warn'); return; }
  const f = (here) => factsOf({ S, tab }, { here, typed: typed.trim().slice(0, LONG), only, kind, seed, old, about, scene });
  const asks = {};
  const manners = {};
  // How the book is written, that of the campaign the press was in.
  const goes = (here) => (manners[here] ||= along(S.campaign, o.job, mannerOf(o, f(here))));
  const promptOf = (ask) => (turn > 1 ? `${ask.prompt}\n\nThis is try number ${turn}. Make it another one.` : ask.prompt);
  const askFor = async (here) => {
    const g = f(here);
    if (!g.typed && o.needs?.(g)) return { refusal: 'Type a few words first. Nothing was sent.' };
    asks[here] ||= await o.build(g);
    return asks[here];
  };
  const before = anew ? was || {} : null;
  const rung = rungFor(o, before);
  const shown = dealOf(o, before) || was?.on;
  view.busy = id;
  view.trouble = '';
  now.S.redraw();
  let to = null;
  try {
    let since = 0;
    let manner = null;
    let ask = await askFor(isHere(shown));
    if (ask.refusal) throw new Error(ask.refusal);
    const out = !isHere(shown) ? ask : await askFor(false);
    const got = await onTerms(o.job, async (agreed, deal) => {
      // Who does it was settled a moment ago. Only a model here is given what stands on a page.
      ask = await askFor(isHere(deal));
      if (ask.refusal) return { ok: false, reason: ask.refusal };
      since = Date.now();
      manner = goes(isHere(deal));
      return generateText({ capability: o.job, agreed, rung: rung || undefined, system: manner.system(ask.system, promptOf(ask)), samples: manner.samples(deal, promptOf(ask)), maxTokens: ask.maxTokens, temperature: ask.temperature, form: o.form,
        prompt: promptOf(ask) });
    }, { shown: anew ? was?.on || null : shown, rung, letters: out.refusal ? 0 : goes(false).letters(out.system, promptOf(out)), words: out.prompt || '', too: goes(false).leaves, always: o.always === true, ask: o.always ? readFirst(out.prompt, goes(false).leaves) : null });
    if (!got.ok) throw new Error(`${got.reason || 'The model did not answer.'}${costs(got)}`);
    const text = String(got.text || '').trim();
    // What the DM typed, and the notes a recap is made of, may come back as they went.
    const copied = manner.wrong(text, [typed, ask.known || '']);
    if (copied) throw new Error(`${copied}${costs(got)}`);
    const g = f(isHere(got.deal));
    const made = madeBy(got, Date.now() - since, ask.from || o.words(g).from, typed.trim(), rung);
    const place = o.where?.(g) || tab;
    if (o.lay) {
      to = await o.lay(text, made, ask, g);
      if (!to) throw new Error(`What it wrote could not be used.${costs(got)}`);
      to = typeof to === 'string' ? to : only || ask.gaps?.[0]?.id;
      if (place !== now.tab) toast(`It waits on ${TABS[place]}`, 'ok');
    } else {
      const odd = oddNumber(text, ask.known ?? '');
      if (odd) throw new Error(`The answer set ${odd.kind} of its own: "${odd.words}". The book and the app have those numbers, so it was thrown away.${costs(got)}`);
      const wrong = !text ? 'The model wrote nothing.' : o.wrong?.(text);
      if (wrong) throw new Error(`${wrong}${costs(got)}`);
      const parts = o.read ? o.read(text, ask, g) : [{ text: ask.before ? `${ask.before}\n${text}` : text }];
      if (typeof parts === 'string') throw new Error(`${parts}${costs(got)}`);
      if (parts.length > 1) made.from += `, ${parts.length} in one go`;
      const name = title || (kind ? smallName(kind) : o.words(g).title);
      // The last one first, so that they stand in the order they came in.
      for (const p of [...parts].reverse()) to = lay({ offer: id, tab: place, scene: scene?.id || null, title: name, made, about: ask.about || null, typed, seed, turn, cut: got.cut === true, ...p }, old, home);
      if (place !== now.tab) toast(`${parts.length > 1 ? `${parts.length} drafts wait` : 'It waits'} on ${TABS[place]}`, 'ok');
    }
    if (home !== (now.S.campaign?.id || '')) toast(`The answer waits in ${S.campaign?.name || 'the other campaign'}`, 'ok');
    if (!anew) { if (!kind) sent(id, typed); view.rung = ''; }
  } catch (err) {
    view.trouble = err.message || String(err);
    lookAtNight();
  } finally {
    held.free();
    view.busy = '';
  }
  now.S.redraw();
  if (to) takeHand(to, hand);
}

/** The words that were answered leave their field. What the DM typed there since stays. */
function sent(id, typed) {
  if ((view.typed[id] || '').trim() !== typed.trim()) return;
  delete view.typed[id];
  if (view.asks === id) view.asks = null;
  const field = document.querySelector(`[data-keep="helper:${id}"]`);
  if (field) field.value = '';
}

function lay(draft, old, campaign) {
  const mine = { ...draft, id: newId('dr'), campaign };
  setDrafts(drafts.some((d) => d.id === old) ? drafts.map((d) => (d.id === old ? mine : d)) : [mine, ...drafts]);
  return mine.id;
}

/** What has the focus, by its key. */
const handOn = () => document.activeElement?.dataset?.keep || '';
/**
 * The draft that came has the hand, so that its keys work: only when the hand is still where the press left it (`from`),
 * or on nothing. Whoever went on to another button means that one with Enter and Esc.
 */
function takeHand(id, from) {
  const at = document.activeElement;
  if (at && at !== document.body && !(from && handOn() === from)) return;
  const node = document.querySelector(`[data-draft="${CSS.escape(id)}"]`);
  if (!node || typing(document.activeElement) || document.querySelector('.sheet-backdrop, dialog[open]')) return;
  node.focus({ preventScroll: true });
  node.scrollIntoView({ block: 'nearest' });
}

/** Show what a long work would cost, on the card. `more` may name other `scenes` than those of the chapter played next. */
export function openLong(id, more = {}) {
  if (lotAtWork()) { toast(`One long thing at a time: ${lotWords()}`, 'warn'); return; }
  if (pref.shut) remember({ shut: false });
  askLong(id, factsOf(now, more), rungFor(offerOf(id)), () => repaint(CARD)).catch((err) => toast(err.message || String(err), 'bad'));
  document.querySelector(`[${CARD}]`)?.scrollIntoView({ block: 'nearest' });
  document.querySelector('[data-keep="helper:long:no"]')?.focus();
}

/** Another one, for a draft that stands on a page. */
export const again = (id, more = {}) => run(id, more);

/** What the app does by itself, best for this moment: { words, does }. */
function ownWay(f) {
  if (!f.run && f.open.length) return { words: 'The app\'s own lines', does: () => fillWith(f.S, [f.scene]) };
  if (recapWaits(f.S.campaign)) return { words: 'Write the recap yourself', does: writeRecap };
  return { words: 'Roll somebody', does: () => roll() };
}
async function roll(old = null) {
  const [home, hand] = [now.S.campaign?.id || '', handOn()];
  try {
    const seed = newId('sd');
    const who = await rolled(seed);
    const id = lay({ offer: 'npc', own: true, tab: 'talk', scene: null, title: 'Somebody new', text: `${who.name}. ${who.trait}. Wants ${who.want}.\nSecret: ${who.secret}.`,
      made: { rung: 'The app', from: 'its own lists', cents: 0 }, about: { name: who.name, want: who.want, note: who.trait }, typed: '', seed, turn: 1 }, old, home);
    now.S.redraw();
    if (now.tab !== 'talk') toast(`${who.name} waits on Talk`, 'ok');
    takeHand(id, hand);
  } catch (err) { toast(err.message || String(err), 'bad'); }
}

/** What the app has a list of its own for: no model, nothing sent. */
async function rollSmall(id, kind, { old = null, tab = now.tab, scene = now.S.scene?.id || null } = {}) {
  const [home, hand] = [now.S.campaign?.id || '', handOn()];
  try {
    const seed = newId('sd');
    const text = await smallOwn(kind, seed);
    const to = lay({ offer: id, own: true, tab, scene, title: smallName(kind), text, made: { rung: 'The app', from: 'its own lists', cents: 0 }, about: { kind }, typed: '', seed, turn: 1 }, old, home);
    now.S.redraw();
    takeHand(to, hand);
  } catch (err) { toast(err.message || String(err), 'bad'); }
}
/** A work the app does by itself. */
async function runOwn(o) {
  const f = factsOf(now);
  const [home, tab] = [f.S.campaign?.id || '', now.tab];
  const got = await o.own(f).catch((err) => ({ refusal: err.message || String(err) }));
  view.trouble = got.refusal || '';
  if (got.refusal) { repaint(CARD); return; }
  const hand = handOn();
  const place = o.where?.(f) || tab;
  // One of a kind waits: a second press puts what is so now in its place.
  const old = mineOf(f.S).find((d) => d.offer === o.id)?.id;
  const to = lay({ offer: o.id, own: true, tab: place, scene: f.S.scene?.id || null, title: o.words(f).title, text: got.text, made: { rung: 'The app', from: o.words(f).from, cents: 0 }, about: got.about, typed: '', seed: '', turn: 1 }, old, home);
  if (place !== now.tab) toast(`It waits on ${TABS[place]}`, 'ok');
  now.S.redraw();
  takeHand(to, hand);
}
/** Another one of what the app made, or null when there is no other. */
const ownAgain = (d) => (d.offer === 'npc' ? () => roll(d.id) : d.about?.kind ? () => rollSmall(d.offer, d.about.kind, { old: d.id, tab: d.tab, scene: d.scene }) : null);

/* ------------------------------------------------------------------ */
/* the drafts that wait                                                */
/* ------------------------------------------------------------------ */

const mineOf = (S) => drafts.filter((d) => d.campaign === (S.campaign?.id || ''));
const drop = (id) => { setDrafts(drafts.filter((d) => d.id !== id)); now.S.redraw(); };

function draftBox(d) {
  const { S } = now;
  const o = offerOf(d.offer);
  const node = el('section', { class: `panel rivets helper-draft${o.many ? ' is-line' : ''}` }, el('p', { class: 'scr-when' }, el('span', { class: 'chip warn' }, !d.own ? 'A model wrote this' : o.own ? 'The app worked this out' : 'The app rolled this'), ' ', d.title),
    d.offer.startsWith('ask') ? fine(`You asked: ${d.typed}`) : d.about?.did ? fine(`After: ${d.about.did}`) : null, o.says ? el('p', {}, el('strong', {}, o.says(d, S) || 'This is not there any more, or it is so already.')) : null, ...d.text.split(/\n+/).filter((t) => t.trim()).map((t) => el('p', {}, t)),
    d.cut ? fine('It stopped before the end, so something may be missing.') : null, madeLine(d.made));
  return asDraft(node, { key: d.id, name: d.title, busy: Boolean(writingNow()), drop: () => drop(d.id),
    // What was written for the players can go to them as it is, kept or not.
    more: d.offer.startsWith('tell') && canTell() ? [btn('Send to the players', () => tellPlayers(d.text), { name: `Send to the players: ${d.title}`, keep: `draft:tell:${d.id}` })] : [],
    keep: () => S.act(async () => {
      if (!drafts.some((x) => x.id === d.id)) return;
      const words = await o.put(d, now.S);
      if (!words) return;
      setDrafts(drafts.filter((x) => x.id !== d.id));
      toast(words, 'ok');
    }, `draft:${d.id}`),
    // The first one stays until another is there.
    another: d.own ? ownAgain(d) : o.many || noRoom(dealOf(o, d.made)) ? null : () => run(d.offer, { typed: d.typed, old: d.id, made: d.made, about: d.about, title: d.title, tab: d.tab, seed: o.id === 'npc' ? newId('sd') : d.seed, turn: d.turn + 1, scene: S.pages.find((p) => p.id === d.scene) || (d.scene ? null : S.scene) }) });
}

/** The drafts of this tab, at the top of the work. */
export const helperDrafts = (S, tab) => {
  now = { S, tab };
  return selfPainting(DRAFTS, () => mineOf(now.S).filter((d) => d.tab === now.tab).map(draftBox), { class: 'helper-drafts' });
};

/* ------------------------------------------------------------------ */
/* the card                                                            */
/* ------------------------------------------------------------------ */

const settings = (words = 'Settings') => btn(words, () => openPlace('settings'), { keep: 'helper:settings' });

/** A field for a few words. Enter sends them. Esc leaves it. */
function words(key, { label, go, off }) {
  const send = () => {
    const text = (view.typed[key] || '').trim();
    if (!text) { field.focus(); return; }
    if (writingNow()) { toast('The model is still writing', 'warn'); return; }
    if (off) return;       // the line under the field says why
    // The hand leaves the field, so that the draft can take it when it comes.
    field.closest(`[${CARD}]`)?.querySelector('[data-keep="helper:fold"]')?.focus({ preventScroll: true });
    go(text);
  };
  const field = el('input', { type: 'text', maxlength: String(LONG), 'data-keep': `helper:${key}`, 'aria-label': label, placeholder: label, autocomplete: 'off', value: view.typed[key] || '',
    onInput: (e) => { view.typed[key] = e.target.value; },
    onKeydown: (e) => {
      if (e.isComposing || e.repeat) return;
      if (e.key === 'Enter') { e.preventDefault(); send(); }
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); field.blur(); }
    } });
  return el('div', { class: 'helper-words' }, field, btn('Send', send, { kind: 'small', off, keep: `helper:send:${key}`, name: `Send: ${label}` }));
}

/**
 * The helper's question, on the tab itself: a field, and a few questions that are ready. `ready` is [[label, question]].
 * It is the question of the card, on the same terms: only a model on this computer is given the scene.
 * The answer waits under the tab as every draft does.
 */
/** Have a description written. `about` is { line, when } for one that belongs to a check. */
export const describe = (typed, about = null) => { if (writingNow()) { toast('The model is still writing', 'warn'); return; } run(onTab('tell'), { typed, about, title: about?.when ? `What they learn: ${about.when}` : '' }); };
/** Is there anybody to write one? */
/** On the Out of combat tab the scene goes along to a service too, once the DM let a service read the books (Settings, Helpers). The server holds the job to that. */
const onTab = (id) => (booksOut() ? `${id}-book` : id);
export const canDescribe = () => { const d = dealOf(offerOf(onTab('tell'))); return Boolean(d) && !noRoom(d); };

export function sceneAsk(S, tab, ready = []) {
  now = { S, tab };
  return selfPainting(CARD, () => {
    const f = factsOf(now);
    const ask = offerOf(onTab('ask'));
    const deal = dealOf(ask);
    if (!OFFERS.some((o) => o.job && couldDo(o.job))) {
      return [];       // the card beside the work says how to get one
    }
    const off = Boolean(writingNow()) || !deal || noRoom(deal);
    const [price, sent] = terms(ask, f, deal);
    const go = (typed) => { if (writingNow()) { toast('The model is still writing', 'warn'); return; } run(onTab(typed.startsWith('DESCRIBE ') ? 'tell' : 'ask'), { typed: typed.replace(/^DESCRIBE /, '') }); delete view.typed.scene; };
    const busy = ['ask', 'tell', 'ask-book', 'tell-book'].includes(view.busy);
    return [words('scene', { label: f.scene ? `Ask the helper about ${f.scene.name || 'this scene'}` : 'Ask the helper', off, go }),
      el('select', { class: 'helper-ready', 'aria-label': 'Questions that are ready', 'data-keep': 'helper:ready', disabled: off || null, onChange: (e) => { const typed = e.target.value; e.target.value = ''; if (typed) go(typed); } },
        el('option', { value: '' }, 'Ready questions'), ready.map(([label, typed]) => el('option', { value: typed, title: typed.replace(/^DESCRIBE /, 'Describe for the players: ') }, label))),
      el('span', { class: 'muted fine helper-here-terms', role: busy ? 'status' : null },
        busy ? 'The model writes.' : `${price}. ${!f.scene ? (sent ? `${sent}.` : '') : isHere(deal) ? 'It reads the scene too.' : booksOut() ? 'It is sent the scene too.' : `${sent ? `${sent}. ` : ''}Not the scene: see Settings, Helpers.`}`)];
  }, { class: 'helper-here', role: 'region', 'aria-label': 'Ask the helper about this scene' });
}

/** A few words if the DM likes, and a press for each kind. Under them the same off the app's own lists. */
const FLAVOURS = ['by the sea', 'a poor quarter', 'in the mountains', 'dwarven', 'grim', 'funny'];
function kindsPart(o, able) {
  const busy = Boolean(writingNow());
  const press = (own) => Object.entries(o.kinds).map(([kind, [name]]) => btn(name, () => (own ? rollSmall(o.id, kind) : run(o.id, { kind, typed: (view.typed[o.id] || '').trim() })),
    { off: !own && busy, keep: `helper:${own ? 'own' : 'kind'}:${kind}`, name: own ? `${name}, off the app's own list` : name }));
  const field = able ? el('input', { type: 'text', maxlength: '200', list: 'helper-flavours', 'data-keep': `helper:${o.id}`, 'aria-label': 'A flavour, if you like', placeholder: 'A flavour, if you like', autocomplete: 'off', value: view.typed[o.id] || '',
    onInput: (e) => { view.typed[o.id] = e.target.value; },
    onKeydown: (e) => {
      if (e.isComposing || e.repeat) return;
      if (e.key === 'Enter') { e.preventDefault(); field.closest('.helper-kinds').querySelector('button')?.focus(); }
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); field.blur(); }
    } }) : null;
  return el('div', { class: 'helper-kinds' },
    field && el('div', { class: 'helper-words' }, field, el('datalist', { id: 'helper-flavours' }, ...FLAVOURS.map((x) => el('option', { value: x })))),
    able ? el('div', { class: 'helper-free' }, ...press(false)) : null,
    el('div', { class: 'helper-free' }, el('span', { class: 'fine' }, 'Off the app\'s own lists:'), ...press(true)));
}

function offerRow(o, f, slow = false) {
  const { title } = o.words(f);
  if (o.own) {
    return el('div', { class: 'helper-offer', 'data-offer': o.id }, el('button', { type: 'button', class: 'helper-do', 'data-keep': `helper:do:${o.id}`, onClick: () => runOwn(o) },
      el('strong', {}, title), el('span', {}, 'The app\'s own sums, free. No model is asked.')));
  }
  const deal = dealOf(o);
  const needs = o.kinds ? 'a kind' : o.needs?.({ ...f, here: isHere(deal) }) || '';
  const open = view.asks === o.id;
  const busy = Boolean(writingNow());
  // The price of a long one goes by the book, so it is asked for with a press.
  const [price, sends] = o.long && deal && !noRoom(deal) ? [`${isHere(deal) ? 'Here, free' : rungName(deal)}. It says first what it costs and sends`, ''] : terms(o, f, deal);
  return el('div', { class: 'helper-offer', 'data-offer': o.id },
    el('button', { type: 'button', class: 'helper-do', 'data-keep': `helper:do:${o.id}`, disabled: busy || !deal || null, 'aria-expanded': o.long ? String(longOpen() === o.id) : needs ? String(open) : null,
      onClick: () => {
        if (o.long) { openLong(o.id); return; }
        if (!needs) { run(o.id); return; }
        view.asks = open ? null : o.id;
        repaint(CARD);
        if (!open) document.querySelector(`[data-keep="helper:${o.id}"]`)?.focus();
      } }, el('strong', {}, view.busy === o.id ? `${title}: it writes` : title), el('span', {}, `${price}.${sends ? ` ${sends}.` : ''}${slow && deal?.paid && !o.long && (view.rung || !isFast(rungOf(o))) ? ' It takes longer.' : ''}`)),
    o.kinds ? (open ? kindsPart(o, true) : null) : needs && open ? words(o.id, { label: needs, off: busy, go: (typed) => run(o.id, { typed }) }) : null);
}

/** Which rung the next press is on. In play the slower ones say so. */
function rungs(f) {
  const bigger = ['steady', 'deep'];
  const names = { steady: 'Steady', deep: 'Deep' };
  return el('div', { class: 'helper-rungs', role: 'group', 'aria-label': 'The next press' }, el('span', { class: 'fine' }, 'The next press on:'),
    btn('As it says', () => { view.rung = ''; repaint(CARD); }, { pressed: !view.rung, keep: 'helper:rung:' }),
    ...bigger.map((r) => btn(names[r], () => { view.rung = r; said.clear(); repaint(CARD); }, { pressed: view.rung === r, keep: `helper:rung:${r}` })),
    view.rung ? fine(`It takes longer than Quick${f.session ? ', and the table waits' : ''}. Each offer says now what it costs there.`) : null);
}

/** Who stands behind the paid presses that are shown, and that nobody chose them. */
function whoLine(offers) {
  const deals = offers.map((o) => dealOf(o)).filter((d) => d?.paid && !noRoom(d));
  if (!deals.length) return '';
  const kept = Math.max(0, ...deals.map((d) => d.keptDays || 0));
  const line = el('span', {}, ` By ${[...new Set(deals.map((d) => d.label))].join(' and ')}${deals.some((d) => d.automatic) ? ', chosen by itself' : ''}.${kept ? ` It keeps what is sent for up to ${kept} days.` : ''}`);
  line.title = `${[...new Set(deals.map(dealName))].join(', ')}. Settings can change it.`;
  return line;
}

const playing = (f) => Boolean(f.session || f.run);

/** How to get a model: once, until the DM says "Not now". */
function missing(kind, line) {
  if (pref.quiet.includes(kind)) return null;
  return el('div', { class: 'helper-missing' }, el('p', { class: 'muted fine' }, line, ' ', settings('How to get one'), ' ', btn('Not now', () => { remember({ quiet: [...pref.quiet, kind] }); repaint(CARD); }, { keep: 'helper:quiet' })));
}

function card() {
  const { S, tab } = now;
  const f = factsOf(now);
  const waits = mineOf(S).filter((d) => d.tab !== tab);
  const fold = el('button', { type: 'button', class: 'helper-fold', 'data-keep': 'helper:fold', 'aria-expanded': String(!pref.shut), 'aria-keyshortcuts': 'a', onClick: () => { remember({ shut: !pref.shut }); repaint(CARD); } },
    el('span', { 'aria-hidden': 'true', class: 'helper-mark' }, pref.shut ? '\u25b8' : '\u25be'), ' The helper ', el('kbd', { 'aria-hidden': 'true' }, 'A'));
  const head = el('h2', { class: 'desk-side-name' }, fold);
  const elsewhere = waits.length ? el('p', { class: 'fine' }, `${waits.length === 1 ? 'A draft waits' : `${waits.length} drafts wait`} on ${[...new Set(waits.map((d) => TABS[d.tab]))].join(' and ')}. `, btn('Go there', () => S.go(waits[0].tab), { keep: 'helper:there' })) : null;
  const writes = view.busy ? el('p', { class: 'fine', role: 'status' }, 'The model writes. You can go on.') : null;
  const trouble = view.trouble ? el('div', { class: 'strip is-trouble', role: 'alert' }, el('span', { class: 'grow' }, view.trouble), btn('Close', () => { view.trouble = ''; repaint(CARD); }, { name: 'Close this message', keep: 'helper:trouble' })) : null;
  const long = longPart(S, { paint: () => repaint(CARD), noRoom, settings });
  if (pref.shut) return [head, writes, trouble, ...long, elsewhere];

  const fit = offersFor(f).filter((o) => !o.long || !(lotAtWork() || longOpen() === o.id));
  const able = fit.filter((o) => o.own || (dealOf(o) !== null && !noRoom(dealOf(o))));
  // In play only what is fast. The rest is a press further, and says that it takes longer.
  const first = able.filter((o) => !f.session || o.own || isFast(rungOf(o))).slice(0, MOST);
  const rest = able.filter((o) => !first.includes(o));
  const ask = offerOf('ask');
  const deal = dealOf(ask);
  const any = OFFERS.some((o) => o.job && couldDo(o.job));
  const known = knowsModels();
  if (any) queueMicrotask(askIsHere);        // when it is drawn, and what had the hand has it again
  const lacking = fit.find((o) => rungOf(o) === 'here' && !dealOf(o));
  const lacks = !known ? null : !any ? missing('any', 'No model is set up. One on this computer is free and private. A key for a service makes it quick.')
    : lacking ? missing('here', `${lacking.words(f).title}: only with a model on this computer${lacking.book ? ', or when you let a service read your books' : ''}.`) : null;
  const own = ownWay(f);
  // Without anybody to write them the small things are here, off the app's own lists.
  const lists = playing(f) ? fit.find((o) => o.kinds && !able.includes(o)) : null;
  return [head, writes, trouble, ...long, elsewhere,
    ...first.map((o) => offerRow(o, f)),
    any ? words('ask', { label: 'Ask in your own words', off: Boolean(writingNow()) || !deal || noRoom(deal), go: (typed) => run('ask', { typed }) }) : null,
    any ? el('p', { class: 'muted fine helper-terms' }, `${terms(ask, f, deal).filter(Boolean).join('. ')}.`, isHere(deal) && f.scene ? ' It reads the scene too.' : '', whoLine([...first, ask])) : null,
    lacks,
    any ? el('div', { class: 'helper-sounds' }, soundsLine(S)) : null,
    el('div', { class: 'helper-free' }, el('span', { class: 'fine' }, 'No service:'),
      // It is there while it is chosen, also when that model is off: it is the way back.
      canWrite() || pref.here ? btn('This computer\'s model', () => { view.rung = ''; remember({ here: !pref.here }); said.clear(); repaint(CARD); stayHere(pref.here).then(() => now.S.redraw()); }, { pressed: pref.here, keep: 'helper:here' }) : null,
      btn(own.words, own.does, { keep: 'helper:own' }),
      lists ? btn(lists.words(f).title, () => { view.asks = view.asks === lists.id ? null : lists.id; repaint(CARD); }, { pressed: view.asks === lists.id, keep: 'helper:lists' }) : null,
      any ? btn('More', () => { view.more = !view.more; repaint(CARD); }, { pressed: view.more, keep: 'helper:more' }) : null),
    lists && view.asks === lists.id ? kindsPart(lists, false) : null,
    ...(view.more && any ? [...rest.map((o) => offerRow(o, f, true)), rungs(f), el('div', { class: 'btnrow' }, settings('Models and keys'))] : [])];
}

/** The card. It repaints itself when a price, a step or a draft changes. */
export function helperCard(S, tab) {
  now = { S, tab };
  if (!listening) { listening = true; listen(); }
  if (Date.now() - looked > LOOK_MS) lookAtNight();
  return selfPainting(CARD, card, { class: 'helper', role: 'region', 'aria-label': 'The helper' });
}
