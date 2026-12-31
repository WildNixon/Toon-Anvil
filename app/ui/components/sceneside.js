/**
 * A talk, on a player's phone: who it is with, how much patience they have,
 * what was said, what the party found out, and the hero's own turn.
 *
 * It draws what the server sent and no more. The DC, how they feel, and whether
 * a way was a good one are not in it, so nothing here can say them.
 *
 * A phone moves no clock. Its turn is a line in the Story ('social_move') that
 * only its player and the DM read, and the DM's screen uses it or puts it aside.
 *
 * THE DICE ARE ONE THROW. They fall once and stay as they fell, whatever is
 * sent with them, until the DM has used them or put them aside. So sending
 * another way instead is no way to throw again. They are kept for this tab, as
 * a save's roll is, and a page that loads anew throws nothing new.
 *
 * Both screens of a player ask for the card at every notice. What is typed is
 * kept here by talk and hero, and the card is handed back as it is when nothing
 * about it changed: a thumb is not left on a field that is gone.
 *
 * ON A PHONE the talk is a screen of its own (talkFrame): the person on the scene,
 * three ways to speak and More, and behind a way what goes with it and the roll.
 * Whoever leaves it finds one line of it on the scene of Now (talkDoor), and that
 * line is the way back. In a fight it begins as that line, and so it does for a hero
 * at 0 hit points: the fight and the death saves come first, and who is down only listens.
 */

import { cap, el, getState, inWords, keeping, sign, sources, staysInPlace, toast } from '../../core/store.js';
import { dataFile, db } from '../../core/db.js';
import { derive } from '../../core/derive.js';
import { roll } from '../../core/dice.js';
import { logAfter, logOf } from '../../core/events.js';
import { spendResource } from '../../core/engine.js';
import * as live from '../../core/live.js';
import { cryptoRng } from '../../core/rng.js';
import * as session from '../../core/session.js';
import { handOf, lift, ownRoll, sendMove } from '../../core/scenes.js';
import { talkFeatures, talkHelps, withHelps } from '../../core/talkhelp.js';
import { cardLacks, cardSays, useAction } from '../../core/heroacts.js';
import { opens } from '../../modes/table/bounce.js';
import { newTap, oneAtATime, secondTap } from '../taps.js';
import { currentRegion } from '../../core/campaign.js';
import { art, landScene } from '../art.js';
import { classOf, crest } from '../classes.js';
import { frame, liveSheet, scroller, sheetToo } from '../frame.js';
import { icon } from '../icons.js';
import { layer } from '../layers.js';
import { liveCampaign } from './liveside.js';

let rules = null;
/** The words of the ways and manners. Without them there is no card. */
export async function ready() { rules ??= await dataFile('social.json'); }

const LONG = 200;             // what the server takes of a text
const TOTAL = { least: -10, most: 60 };
const BANDS = { plenty: 'Plenty of patience', thin: 'Patience wearing thin', last: 'Last chance' };
const FINDS = [['motivation', 'What moves them'], ['pitfall', 'What puts them off'], ['objection', 'What they are not saying']];
const OF_HAND = ['secret_learned', 'secret_used', 'promise_kept', 'encounter_end'];
const text = (v) => (typeof v === 'string' ? v : '');
const stop = (s) => (/[.!?]$/.test(s.trim()) ? s.trim() : `${s.trim()}.`);
const randomText = () => [...crypto.getRandomValues(new Uint8Array(10))].map((b) => (b % 32).toString(32)).join('');

/* ------------------------------------------------------------------ */
/* what is kept: the draft for this page, the dice for this tab        */
/* ------------------------------------------------------------------ */

const drafts = new Map();     // <talk>|<hero> -> what they have put together so far
const opened = new Map();     // <talk> -> whether they opened or shut it
const speaking = new Map();   // <talk> -> which hero, for a seat with several
const speech = new Set();     // <talk>|<hero> whose way is picked on a phone, with its page open
const said = new Map();       // <talk>|<hero> -> what became of the last move, as it was last drawn

const fresh = () => ({ say: '', approach: '', stance: 'sincere', find: 'motivation', skill: '', help: false,
  claim: '', token: null, total: '', prep: '', hand: false, helps: {} });
const draftOf = (key) => {
  if (!drafts.has(key)) drafts.set(key, fresh());
  return drafts.get(key);
};

// { <talk>|<hero>: { throw, dice, total, added: { <die>: n }, bonus dice, sent: [ids], late } }
const KEPT = 'toonanvil.talkroll';
let kept = {};
try { kept = JSON.parse(sessionStorage.getItem(KEPT) || '{}') || {}; } catch { /* none */ }
function keep(key, thrown) {
  // Of this talk only: another one has other dice.
  kept = Object.fromEntries(Object.entries({ ...kept, [key]: thrown }).filter(([k]) => k.split('|')[0] === key.split('|')[0]));
  try { sessionStorage.setItem(KEPT, JSON.stringify(kept)); } catch { /* this page remembers */ }
}
const prepKey = (key) => `${key}|prep`;

/**
 * What became of what was sent: 'waits', 'used', 'older' (an earlier one of the
 * same dice was used), 'aside', or '' when nothing was sent. The DM can take a
 * step back, and then the move waits again: so it is read from the talk each time.
 */
function fate(thrown, scene) {
  const sent = thrown?.sent || [];
  if (!sent.length) return '';
  const what = new Map((scene.heard || []).map((h) => [h.id, h.what]));
  if (what.get(sent.at(-1)) === 'done') return 'used';
  if (sent.some((id) => what.get(id) === 'done')) return 'older';
  return what.get(sent.at(-1)) === 'passed' ? 'aside' : 'waits';
}
/** The dice that still count for this hero, or null: then the next press throws new ones. */
const lying = (key, scene) => (kept[key] && !['used', 'older', 'aside'].includes(fate(kept[key], scene)) ? kept[key] : null);

/* ------------------------------------------------------------------ */
/* the hero                                                            */
/* ------------------------------------------------------------------ */

function heroesHere() {
  const mine = session.ownedCharacterIds();
  return (getState().characters || []).filter((c) => mine?.has?.(c.id));
}
function heroFor(scene) {
  const all = heroesHere();
  const { characterId } = getState();
  return all.find((c) => c.id === speaking.get(scene.id)) || all.find((c) => c.id === characterId) || all[0] || null;
}
const sheetOf = (hero) => {
  const { character, derived } = getState();
  return character?.id === hero.id && derived ? derived : derive(hero, sources());
};

const skillsFor = (approach) => rules.approaches[approach]?.skills || [];
/** The skill that is picked, or the best of those the way can be rolled with. */
const skillOf = (draft, d) => {
  const all = skillsFor(draft.approach);
  return all.includes(draft.skill) ? draft.skill : [...all].sort((a, b) => ownRoll(d, b).mod - ownRoll(d, a).mod)[0];
};

/* ------------------------------------------------------------------ */
/* sending                                                             */
/* ------------------------------------------------------------------ */

const dieKey = (x) => `${x.from}|${x.less ? '-' : '+'}${x.dice}`;

/** The dice for this move: those that lie there, with any that this skill adds and nobody has thrown yet. */
function throwFor(key, scene, own, typed) {
  const was = lying(key, scene);
  const thrown = was ? structuredClone(was) : { throw: randomText(), dice: null, total: null, added: {}, die: null, sent: [] };
  if (typed !== null) thrown.total = typed;
  else {
    const rng = cryptoRng('talk');
    thrown.dice ??= [rng.die(20), rng.die(20)];
    for (const x of own.dice) thrown.added[dieKey(x)] ??= (x.less ? -1 : 1) * roll(x.dice, { rng }).total;
  }
  keep(key, thrown);
  return thrown;
}

/** What the features of this hero can lay on the roll, and which of it is on: what always holds is, until it is taken off. */
function helpsOf(key, d, skill) {
  const { helps } = draftOf(key);
  return talkHelps(d, skill, ownRoll(d, skill)).map((h) => ({ ...h, picked: (helps[h.id] ?? h.on) && !(h.lacks && !isPaid(key, h)) }));
}
/** The roll of this skill with what is laid on it. */
const rollWith = (key, d, skill) => withHelps(ownRoll(d, skill), helpsOf(key, d, skill).filter((h) => h.picked));

// What was paid for the dice that lie there, and in this talk for what lasts for minutes: it is not paid twice.
const paidFor = new Map();
const paidAt = (key, h) => `${key}|${h.id}|${h.lasting ? 'talk' : lying(key, full?.at.scene || card?.scene || {})?.throw || kept[key]?.throw || ''}`;
const isPaid = (key, h) => paidFor.has(paidAt(key, h));
/** Pay for what is picked and costs something. False when it could not be: then nothing is sent. */
async function payFor(key, d, skill, hero) {
  const due = helpsOf(key, d, skill).filter((h) => h.picked && h.pays && !isPaid(key, h));
  if (!due.length) return true;
  if (hero.id !== getState().character?.id) { toast(`Make ${hero.name || 'this hero'} the hero in hand first: ${due[0].name} costs something.`, 'warn'); return false; }
  const { saveWorked } = await import('../../app.js');
  const spent = [];
  const saved = await saveWorked((c, now) => {
    spent.length = 0;
    for (const h of due) {
      const r = spendResource(c, now, h.pays.resource, h.pays.amount);
      if (r.error) throw new Error(`No ${h.pays.resource} left`);
      c.resourceState = r.resourceState;
      spent.push(...r.events);
    }
  });
  if (!saved) return false;
  for (const h of due) paidFor.set(paidAt(key, h), true);
  for (const ev of spent) await logAfter(ev.type, ev.payload, { characterId: hero.id });
  return true;
}

/** What the added dice of this skill came to, with one that was spent: { n, from }. */
function addedBy(thrown, own) {
  const parts = [...own.dice.map((x) => ({ from: x.from, n: thrown.added[dieKey(x)] || 0 })), ...(own.extra || [])];
  if (thrown.die) parts.push({ from: thrown.die.from, n: thrown.die.n });
  return { parts, n: parts.reduce((a, p) => a + p.n, 0), from: cut([...new Set(parts.map((p) => p.from))].join(', ')) };
}

/** The first `n` letters, and never half of a sign that takes two (an emoji): the server reads no such text. */
const cut = (s, n = LONG) => String(s).slice(0, n).replace(/[\uD800-\uDBFF]$/, '');
const names = (list) => (list || []).slice(0, 8).map((n) => cut(n, 60)).filter((n) => n.trim());

/** The move as the DM is sent it. `thrown` is null for something prepared. */
function moveOf(scene, draft, own, skill, thrown) {
  const probe = draft.approach === 'probe';
  const lean = { up: names(own.up), down: names(own.down) };
  const byHand = thrown.total !== null;
  const added = byHand ? { parts: [], n: 0, from: '' } : addedBy(thrown, own);
  const { token } = draft;
  return {
    sceneId: scene.id, approach: draft.approach, stance: scene.simple ? 'sincere' : draft.stance, find: probe ? draft.find : null,
    help: draft.help && !scene.helped, skill, bonus: own.mod, dice: byHand ? null : lift(thrown.dice, own), total: thrown.total,
    token: token && !probe && !scene.simple ? { id: token.id, kind: token.kind, text: cut(token.text) } : null,
    claim: draft.approach === 'deceive' && draft.claim.trim() ? draft.claim.trim() : null, say: draft.say.trim() || null,
    lean: lean.up.length || lean.down.length ? lean : null,
    added: added.parts.length ? added.n : null, from: added.parts.length ? added.from : null, throw: thrown.throw,
  };
}

/**
 * Send it. A line that did not arrive is kept with its id: "Try again" sends the
 * same one, so the DM never has it twice. True when the server took it.
 */
async function send(key, scene, move, hero, thrown) {
  const { id = null, move: was = null } = thrown.late || {};
  const same = was && JSON.stringify(was) === JSON.stringify(move);
  const line = same ? id : `ev-${randomText()}${randomText()}`;
  keep(key, { ...thrown, late: { id: line, move, why: '' } });
  try {
    await sendMove(scene, { ...move, id: line }, hero);
  } catch (err) {
    keep(key, { ...thrown, late: { id: line, move, why: String(err.why || err.message || err).replace(/\.$/, '') } });
    // Refused: the talk may be over, or the DM has used these dice. The next read says which.
    if (err.status) live.wake('scenes');
    return false;
  }
  keep(key, { ...thrown, late: null, move, sent: [...thrown.sent, line].slice(-40) });
  return true;
}

const lateNote = (thrown) => (thrown?.late?.why ? el('p', { class: 'talk-late', role: 'alert' }, `Not sent: ${thrown.late.why}. Try again.`) : null);

/* ------------------------------------------------------------------ */
/* the card                                                            */
/* ------------------------------------------------------------------ */

let card = null;              // { sig, node }: the last one, handed back while it is still true

/** Whose turn is prepared here, with what became of the last one: { hero, d, key }. */
function whose(scene) {
  const hero = heroFor(scene);
  const d = hero && sheetOf(hero);
  const key = hero ? `${scene.id}|${hero.id}` : scene.id;
  const how = hero ? fate(kept[key], scene) : '';
  const all = hero ? [how, fate(kept[prepKey(key)], scene)].join() : '';
  // With the throw: used and used again are two.
  const now = `${all}|${kept[key]?.throw || ''}`;
  const was = said.get(key);
  if (was !== undefined && was !== now) {
    // Used or put aside while it was shut: that is news, so it opens.
    if (/used|older|aside/.test(all)) opened.set(scene.id, true);
    // On a phone what the person says now is back on the scene.
    if (/used|older|aside/.test(how)) speech.delete(key);
    // Said and done: the same words do not go with the next turn too.
    if (how === 'used') {
      const draft = draftOf(key);
      for (const part of ['say', 'claim']) if (draft[part].trim() && draft[part].trim() === kept[key].move?.[part]) draft[part] = '';
    }
  }
  said.set(key, now);
  return { hero, d, key };
}

/** What a drawing of it hangs on. */
const signOf = ({ updatedAt, ...told }, { key, d }, ...more) => JSON.stringify([told, key, heroesHere().map((h) => [h.id, h.name]), ...more, d && [d.skills, d.resources, (d.actions || []).filter((a) => a.card?.social).map((a) => a.name), (d.offers || []).map((o) => o.one)]]);

/** The card for the talk that is on, or null. `fight`: one is on, and it comes first. */
export function scenePanel(scene, redraw, { fight = false } = {}) {
  if (!scene || !rules) { card = null; return null; }
  const { hero, d, key } = whose(scene);
  const sig = signOf(scene, { key, d }, fight, opened.get(scene.id));
  if (card?.sig === sig) { card.redraw = redraw; return card.node; }
  const mine = { sig, scene, node: null, redraw };
  const at = { scene, hero, d, key, fight, redraw: () => mine.redraw(), paint: () => mine.paint() };
  const open = opened.get(scene.id) ?? !fight;
  const node = el('details', { class: 'panel talk-card rail-now', open, 'data-talk-card': scene.id, onToggle: () => {
    if (node.open === (opened.get(scene.id) ?? !fight)) return;
    opened.set(scene.id, node.open);
    mine.sig = null;
  } });
  mine.paint = () => keeping(node, () => node.replaceChildren(head(at), ...body(at)));
  node.append(head(at), ...body(at));
  mine.node = node;
  card = mine;
  return node;
}

function head({ scene, fight }) {
  const band = BANDS[scene.patienceBand];
  return el('summary', {}, el('span', { class: 'talk-title' }, `A talk: ${text(scene.title) || 'no name'}`),
    fight && band ? el('small', {}, `${band}.`) : null);
}

/** Three marks and the word: the marks alone would say it to nobody who cannot see them. */
function patience(scene) {
  const band = BANDS[scene.patienceBand];
  const full = { plenty: 3, thin: 2, last: 1 }[scene.patienceBand] || 0;
  return el('p', { class: 'talk-band' },
    band ? el('span', { class: 'talk-marks', 'aria-hidden': 'true' }, [1, 2, 3].map((n) => el('i', { class: n <= full ? 'is-on' : null }))) : null,
    band || '', Number.isInteger(scene.interest) ? el('span', { class: 'talk-interest' }, `Interest ${scene.interest} of 5`) : null);
}

function body(at) {
  const { scene, hero } = at;
  const cast = scene.cast || [];
  const who = cast.find((p) => p.speaking);
  const rest = cast.filter((p) => p !== who).map((p) => p.name);
  const heard = scene.objections || [];
  return [
    who || rest.length ? withWhom(who, rest) : null,
    patience(scene),
    heard.length ? el('h4', {}, 'What they said') : null,
    heard.length ? theySaid(heard) : null,
    ...known(scene),
    ...(hero ? yourTurn(at) : []),
  ].filter(Boolean);
}

const withWhom = (who, rest) => el('p', { class: 'talk-people' }, who ? ['You are talking to ', el('strong', {}, who.name), '.'] : null,
  rest.length ? ` ${cap(inWords(rest))} listen${rest.length === 1 ? 's' : ''}.` : null);
const theySaid = (heard) => el('ul', { class: 'talk-said' }, heard.map((o) => el('li', { class: o.answered ? 'is-answered' : null },
  o.answered ? el('s', {}, text(o.text)) : text(o.text), o.answered ? ' ' : null, o.answered ? el('span', { class: 'chip ok' }, 'Answered') : null)));
function known(scene) {
  const found = (scene.found || []).map((f) => el('li', {}, el('strong', {}, `${rules.approaches[f.approach]?.name || 'Something'} ${
    f.kind === 'pitfall' ? 'puts them off' : 'works on them'}: `), stop(text(f.text))));
  return found.length ? [el('h4', {}, 'What you know'), el('ul', { class: 'talk-known' }, found)] : [];
}

const press = (words, on, more, onClick) => el('button', { type: 'button', class: 'talk-pick', 'aria-pressed': String(on), onClick },
  el('strong', {}, words), more ? el('small', {}, more) : null);

function line(at, name, label, placeholder = '') {
  const draft = draftOf(at.key);
  return el('label', { class: 'talk-line' }, label, el('input', { type: 'text', maxlength: String(LONG), value: draft[name], placeholder,
    'data-keep': `talk:${name}:${at.key}`, onInput: (e) => { draft[name] = e.target.value; } }));
}

/** Everything a turn is put together from, each by its name: the card has it in one column, a phone in its rows. */
function pieces(at) {
  const { scene, hero, key } = at;
  const draft = draftOf(key);
  const set = (patch) => () => { Object.assign(draft, patch); at.paint(); };
  const probe = draft.approach === 'probe';
  const all = heroesHere();
  return {
    who: () => (all.length > 1 ? el('label', { class: 'talk-line' }, 'Who speaks', el('select', { 'data-keep': `talk:hero:${scene.id}`,
      onChange: (e) => { speaking.set(scene.id, e.target.value); at.redraw(); } },
    all.map((c) => el('option', { value: c.id, selected: c.id === hero.id }, c.name || 'Unnamed')))) : null),
    say: () => line(at, 'say', 'What do you say?', 'You can say it out loud instead'),
    ways: () => el('div', { class: 'talk-ways', role: 'group', 'aria-label': 'How you go about it' },
      waysOf(scene).map(([id, w]) => press(w.name, draft.approach === id, w.does, set({ approach: id, skill: '' })))),
    after: () => (probe ? el('div', { class: 'talk-row', role: 'group', 'aria-label': 'What are you after?' }, el('span', { class: 'talk-ask' }, 'What are you after?'),
      FINDS.map(([id, words]) => press(words, draft.find === id, '', set({ find: id })))) : null),
    claim: () => (draft.approach === 'deceive' && !scene.simple ? line(at, 'claim', 'What do you claim?', 'The thing that is not so') : null),
    manner: () => (scene.simple ? el('p', { class: 'fine' }, 'One roll decides this one.')
      : el('div', { class: 'talk-row is-manner', role: 'group', 'aria-label': 'Your manner' },
        Object.entries(rules.stances).map(([id, s]) => press(s.name, draft.stance === id, '', set({ stance: id }))),
        el('p', { class: 'fine' }, rules.stances[draft.stance]?.does))),
    play: () => (scene.simple || probe ? null : hand(at)),
    help: () => (scene.helped ? null : el('label', { class: 'talk-tick' }, el('input', { type: 'checkbox', checked: draft.help, 'data-keep': `talk:help:${key}`,
      onChange: (e) => { draft.help = e.target.checked; } }), 'Somebody helps me', el('small', {}, 'Once in a talk'))),
  };
}
const waysOf = (scene) => Object.entries(rules.approaches).filter(([id]) => !(scene.simple && id === 'probe'));

function yourTurn(at) {
  const is = pieces(at);
  return [el('h4', {}, 'Your turn'), is.who(), is.say(), is.ways(), is.after(), is.claim(), is.manner(), is.play(), is.help(),
    draftOf(at.key).approach ? rolling(at, at.d) : el('p', { class: 'fine' }, 'Pick a way to go on.'),
    featuresHere(at), prepared(at)];
}

/* ---- the roll ---- */

/** "Enhance Ability gives you Advantage." What lies on the person is not known here, and not hinted at. */
function leans(own) {
  const one = (list, what) => (list?.length ? `${inWords(list)} give${list.length === 1 ? 's' : ''} you ${what}.` : '');
  return [one(own.up, 'Advantage'), one(own.down, 'Disadvantage')].filter(Boolean).join(' ');
}

const SAYS = { waits: 'Sent. The DM has it.', used: 'The DM used it.', aside: 'The DM put it aside.' };

/** What became of what was sent, in words. */
const noteOf = (thrown, how) => (how === 'older' ? ['The DM used the one before your last change.', thrown.die ? `Your ${thrown.die.what} was not in it.` : ''].filter(Boolean).join(' ') : SAYS[how]);

function rolling(at, d) {
  const { scene, hero, key } = at;
  const draft = draftOf(key);
  const skill = skillOf(draft, d);
  const own = rollWith(key, d, skill);
  const thrown = kept[key];
  const how = fate(thrown, scene);
  const lies = lying(key, scene);
  const tap = `talkmove:${scene.id}:${hero.id}`;
  const box = el('div', { class: 'talk-roll' });
  const picks = skillsFor(draft.approach);
  if (picks.length > 1) {
    box.append(el('label', { class: 'talk-line' }, 'Skill', el('select', { 'data-keep': `talk:skill:${key}`,
      onChange: (e) => { draft.skill = e.target.value; at.paint(); } },
    picks.map((s) => el('option', { value: s, selected: s === skill }, `${cap(s)} ${sign(ownRoll(d, s).mod)}`)))));
  } else box.append(el('p', {}, `${cap(skill)} ${sign(own.mod)}`));
  const why = leans(own);
  if (why) box.append(el('p', { class: 'fine' }, why));
  const helps = helpTicks(at, skill);
  if (helps) box.append(helps);

  const go = (typed) => async () => {
    if (secondTap(tap)) return;
    await oneAtATime(tap, async () => {
      const now = throwFor(key, scene, own, typed?.() ?? null);
      if (!await payFor(key, d, skill, hero)) { at.paint(); return; }
      at.paint();
      await send(key, scene, moveOf(scene, draft, own, skill, now), hero, now);
    });
    newTap(tap);
    at.paint();
  };

  if (lies) {
    const added = addedBy(lies, own);
    const low = lies.dice ? lies.dice.filter((n) => n < (own.floor?.at || 0)) : [];
    const counts = lies.dice ? lift(lies.dice, own) : [];
    box.append(el('p', { class: 'talk-dice' }, lies.total !== null ? ['You rolled ', el('strong', {}, String(lies.total)), ' with your own dice.']
      : [el('strong', {}, String(counts[0])), `, and ${counts[1]} if the DM asks for a second. ${sign(own.mod)}`,
        added.parts.filter((p) => p.n).map((p) => `, and ${p.n} from ${p.from}`).join(''), '.']));
    if (low.length && lies.total === null) box.append(el('p', { class: 'fine' }, `${[...new Set(low)].join(' and ')} counts as ${own.floor.at}: ${own.floor.from}.`));
  }
  const note = noteOf(thrown, how);
  if (note) box.append(el('p', { class: 'talk-note', role: 'status' }, note));
  const late = lateNote(thrown);
  if (late) box.append(late);
  box.append(el('button', { type: 'button', class: 'act talk-send', onClick: go(lies?.total != null ? () => lies.total : null) },
    late ? 'Try again' : how === 'waits' ? 'Send this instead' : lies ? 'Send it' : 'Roll and send'));
  // Once the app's own dice lie there they stay: a typed total would be another throw.
  if (!lies?.dice) box.append(ownDice(at, go));
  if (lies?.dice && how === 'waits') offers(at, box, { lies, own, skill, d });
  return box;
}

/** The features that can be laid on this roll, each to tick. One that holds only sometimes says when, in its own words. */
function helpTicks(at, skill) {
  const { key, d } = at;
  const all = helpsOf(key, d, skill);
  if (!all.length) return null;
  const draft = draftOf(key);
  return el('div', { class: 'talk-helps', role: 'group', 'aria-label': 'What your features add' }, el('span', { class: 'talk-ask' }, 'What your features add'),
    all.map((h) => el('label', { class: 'talk-tick' }, el('input', { type: 'checkbox', checked: h.picked, disabled: h.lacks && !isPaid(key, h), 'data-keep': `talk:help:${key}:${h.id}`,
      onChange: (e) => { draft.helps = { ...draft.helps, [h.id]: e.target.checked }; at.paint(); } }), `${h.name}: ${h.says}`,
    el('small', {}, [h.pays ? (isPaid(key, h) ? 'Paid for' : h.lacks ? `No ${h.pays.resource} left` : `Costs ${h.pays.amount} ${h.pays.resource}, ${h.left} left`) : null, h.only].filter(Boolean).join('. ')))));
}

/**
 * What the hero's features do to whoever they talk to. Pressing one spends and rolls it as on the sheet,
 * and the DM is told in the talk, with the saving throw it asks for.
 */
function featuresHere(at) {
  const { scene, hero, d, key } = at;
  const { acts, told } = talkFeatures(d);
  if (!acts.length && !told.length) return null;
  const mine = hero.id === getState().character?.id;
  const use = async (a) => {
    const tap = `talkfeature:${key}:${a.name}`;
    if (secondTap(tap)) return;
    await oneAtATime(tap, async () => {
      const { saveWorked } = await import('../../app.js');
      let res;
      const saved = await saveWorked((c, now) => {
        const fresh = now.actions.find((x) => x.name === a.name && x.from === a.from);
        res = fresh ? useAction(fresh, c, now) : { error: `${a.name} is not on the sheet any more` };
        if (res.error) throw new Error(res.error);
        Object.assign(c, res.patch);
      });
      if (!saved) return;
      for (const ev of res.events) {
        const says = ['spell_cast', 'homebrew_trigger'].includes(ev.type);
        await logAfter(ev.type, says ? { ...ev.payload, feature: a.name, spell: a.name, talk: scene.id, ...(a.card.conditions ? { puts: a.card.conditions } : {}), ...(a.save && !Number.isInteger(a.saveDc) ? { asks: a.save.ability } : {}), ...(ev.type === 'spell_cast' ? { feature: true } : {}) } : ev.payload, { characterId: hero.id });
      }
      for (const t of res.told) toast(t.text, t.tone);
    });
    newTap(tap);
    at.redraw();
  };
  return el('details', { class: 'talk-fold', 'data-keep': `talk:features:${key}`, 'data-opened': 'false' }, el('summary', {}, 'Your features here'),
    acts.map((a) => { const lacks = cardLacks(a, d); return el('div', { class: 'talk-feature' }, el('strong', {}, a.name), el('small', {}, cardSays(a, d).join(' \u00b7 ')),
      el('button', { type: 'button', class: 'act ghost', 'aria-label': `Use ${a.name}`, disabled: Boolean(lacks) || !mine, title: lacks ? `No ${lacks.resource} left` : mine ? null : 'Make them the hero in hand first', onClick: () => use(a) }, 'Use'),
      el('details', { class: 'talk-fold', 'data-keep': `talk:words:${key}:${a.name}` }, el('summary', {}, 'Its words'), el('p', { class: 'fine' }, a.text))); }),
    told.map((f) => el('div', { class: 'talk-feature' }, el('strong', {}, f.name), el('small', {}, f.words))));
}

function ownDice(at, go) {
  const { key, scene } = at;
  const draft = draftOf(key);
  const field = el('input', { type: 'text', inputmode: 'numeric', maxlength: '4', value: draft.total, placeholder: 'Your total',
    'data-keep': `talk:total:${key}`, 'aria-label': 'What your dice came to, with everything added', onInput: (e) => { draft.total = e.target.value; } });
  const give = () => {
    const n = Number(field.value.trim());
    if (!field.value.trim() || !Number.isInteger(n) || n < TOTAL.least || n > TOTAL.most) {
      toast('Type what your dice came to, bonus and all', 'warn');
      return;
    }
    go(() => n)();
  };
  field.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); give(); } });
  return el('details', { class: 'talk-fold', 'data-keep': `talk:real:${key}`, 'data-opened': String(Boolean(lying(key, scene)?.total)), open: Boolean(lying(key, scene)?.total) },
    el('summary', {}, 'Rolled real dice?'), el('p', { class: 'fine' }, 'Ask the DM whether you roll twice.'),
    el('div', { class: 'talk-give' }, field, el('button', { type: 'button', class: 'act ghost', onClick: give }, 'Send my total')));
}

/**
 * A die that is spent by the roll, Bardic Inspiration, while the move waits. It
 * goes with the same dice as one more line. Before it is thrown the talk is read
 * once more: a die put to a roll the DM has used by now would be gone for nothing.
 */
function offers(at, box, { lies, own, skill, d }) {
  if (!d?.offers?.length || lies.die) return;
  const { scene, hero, key } = at;
  // With the way it was sent, not what was picked since and not sent.
  const sent = lies.move || moveOf(scene, draftOf(key), own, skill, lies);
  const was = sent.added || 0;
  const total = lift(lies.dice, rollWith(key, d, sent.skill))[0] + sent.bonus + was;
  const host = el('div', { class: 'talk-offer' });
  let looked = false;
  host.addEventListener('click', async (e) => {
    const button = e.target.closest('button');
    if (!button || looked) return;
    e.stopPropagation();
    e.preventDefault();
    const now = await db.list('scenes').then((all) => all.find((s) => s.id === scene.id), () => undefined);
    if (now === undefined) { toast('The table does not answer, so nothing was spent. Try again.', 'warn'); return; }
    if (!lying(key, now)) { toast('The DM has used that roll already. Your die was not spent.', 'warn'); live.wake('scenes'); return; }
    looked = true;
    button.click();
    looked = false;
  }, true);
  box.append(host);
  const die = d.offers.length === 1 ? String(d.offers[0].dice).replace(/^1d/, 'd') : 'extra die';
  import('../../modes/sheet/extras.js').then((m) => m.offerDice(host, { kind: 'skill', label: `A talk (${cap(sent.skill)})`, total, settle: async (to) => {
    const mine = lying(key, scene) || kept[key];
    const now = { ...mine, die: { n: to - total, what: die, from: d.offers[0]?.from || 'a die' } };
    keep(key, now);
    const from = cut([...new Set([sent.from, now.die.from].filter(Boolean))].join(', '));
    const took = await send(key, scene, { ...sent, added: was + now.die.n, from }, hero, now);
    at.paint();
    return took;
  } }, at.redraw, { character: hero, derived: d })).catch(() => {});
}

/* ---- the hand ---- */

const hands = new Map();      // <talk>|<hero> -> the tokens as last read

function hand(at) {
  const { scene, hero, key } = at;
  const draft = draftOf(key);
  const spent = new Set(scene.played || []);
  if (draft.token && spent.has(draft.token.id)) draft.token = null;
  const read = async () => {
    try {
      const [events, pages] = await Promise.all([logOf(OF_HAND, { own: hero.id }), db.list('pages')]);
      hands.set(key, handOf({ events, pages, heroId: hero.id, given: scene.tokens || [], played: scene.played || [] }));
    } catch { if (!hands.has(key)) hands.set(key, null); }
    list.replaceChildren(...rows());
  };
  const rows = () => {
    if (!hands.has(key)) return [el('p', { class: 'fine' }, 'Looking.')];
    const all = (hands.get(key) || []).filter((t) => !spent.has(t.id));
    if (!hands.get(key)) return [el('p', { class: 'fine' }, 'That could not be read. Shut it and open it again.')];
    if (!all.length) return [el('p', { class: 'fine' }, 'Nothing yet. Secrets you learn, promises you keep, handouts and a fight you won are played here.')];
    return all.map((t) => press(t.text, draft.token?.id === t.id, `${rules.tokens[t.kind]?.name || 'Token'}${
      t.onlyMine ? '. Only you know this. Playing it tells the DM.' : ''}`,
    () => { draft.token = draft.token?.id === t.id ? null : t; at.paint(); }));
  };
  const list = el('div', { class: 'talk-hand' });
  if (draft.hand) { list.append(...rows()); read(); }
  return el('details', { class: 'talk-fold', open: draft.hand, onToggle: (e) => {
    if (e.target.open === draft.hand) return;
    draft.hand = e.target.open;
    if (draft.hand) { list.replaceChildren(...rows()); read(); }
  } }, el('summary', {}, draft.token ? `Playing: ${draft.token.text}` : 'Play something'), list);
}

/* ---- something prepared ---- */

function prepared(at) {
  const { scene, hero, key } = at;
  if (scene.simple) return null;
  const draft = draftOf(key);
  const mine = prepKey(key);
  const thrown = kept[mine];
  const how = fate(thrown, scene);
  const tap = `talkmove:${scene.id}:${hero.id}:prep`;
  const go = async () => {
    const what = draft.prep.trim();
    if (!what) { toast('Write what you prepared', 'warn'); return; }
    if (secondTap(tap)) return;
    await oneAtATime(tap, async () => {
      const move = { sceneId: scene.id, approach: 'prepare', token: { kind: 'prep', text: cut(what) } };
      if (await send(mine, scene, move, hero, { sent: [], ...thrown })) draft.prep = '';
    });
    newTap(tap);
    at.paint();
  };
  const field = line(at, 'prep', 'What did you do before this?', 'One line. The DM decides if it counts');
  return el('details', { class: 'talk-fold', 'data-keep': `talk:prep-fold:${key}`, 'data-opened': 'false' },
    el('summary', {}, 'I prepared for this'), field,
    SAYS[how] ? el('p', { class: 'talk-note', role: 'status' }, { ...SAYS, used: 'The DM allowed it. It is under "Play something".' }[how]) : null, lateNote(thrown),
    el('button', { type: 'button', class: 'act ghost', onClick: go }, thrown?.late?.why ? 'Try again' : 'Send it to the DM'));
}

/* ------------------------------------------------------------------ */
/* a screen of its own, on a phone                                     */
/* ------------------------------------------------------------------ */

const isDown = (d) => d?.hp?.max > 0 && d.hp.current === 0;
/** What comes before the talk, if anything does: 'fight', 'down' (the hero in hand, or the one who speaks), or both. */
function before(scene, fight) {
  const { characterId, derived } = getState();
  const hero = heroFor(scene);
  const down = (hero && isDown(sheetOf(hero))) || (heroesHere().some((c) => c.id === characterId) && isDown(derived));
  return [fight && 'fight', down && 'down'].filter(Boolean).join();
}
const inFull = new Map();     // <talk>|<what comes first> -> whether it has the whole screen
const isFull = (scene, first) => inFull.get(`${scene.id}|${first}`) ?? !first;
const setFull = (scene, first, on) => inFull.set(`${scene.id}|${first}`, on);
/** Whoever comes from the Party for this talk sees it, and not the line that opens it. */
export const joinTalk = (id) => setFull({ id }, before({ id }, false), true);

let full = null;              // { sig, node, at }: the last one, handed back while it is still true
let turns = 0;                // each way that is picked begins at the top of its page
let backs = {};               // what the Back of the phone takes off: the way that is picked, then the talk
/** Back stands where the screen stands. Asked for with every drawing. */
function holdBacks({ scene, first, key }) {
  backs.talk ??= layer(() => { backs.talk = null; leave(scene, first); });
  if (speech.has(key)) backs.way ??= layer(() => { backs.way = null; speech.delete(key); full?.at.paint(); });
  else { backs.way?.(); backs.way = null; }
}
function dropBacks() { backs.way?.(); backs.talk?.(); backs = {}; }
// Another address, another line of Back. One that is still on the screen then takes its own again.
window.addEventListener('hashchange', () => { dropBacks(); setTimeout(() => { if (full?.node.isConnected) holdBacks(full.at); }); });

function leave(scene, first) {
  setFull(scene, first, false);
  const { redraw } = full?.at || {};
  dropBacks();
  full = null;
  redraw?.();
}

/** Who has left the talk, or has a fight on: one line that opens it. Null while it has the screen. */
export function talkDoor(scene, redraw, { fight = false } = {}) {
  const first = scene && rules && before(scene, fight);
  if (!scene || !rules || isFull(scene, first)) return null;
  const { key } = whose(scene);
  const news = noteOf(kept[key], fate(kept[key], scene));
  const open = (e) => { e.preventDefault(); setFull(scene, first, true); redraw(); };
  return el('details', { class: 'panel talk-card talk-door', 'data-talk-card': scene.id },
    el('summary', { 'data-keep': 'talk:open', onClick: open }, el('span', { class: 'talk-title' }, `A talk: ${text(scene.title) || 'no name'}`),
      el('small', {}, news || `${BANDS[scene.patienceBand] || 'It goes on'}.`), el('span', { class: 'talk-go', 'aria-hidden': 'true' }, '\u203a')));
}

/**
 * The whole screen of a phone for the talk that is on, or null: none is, or the
 * player has left it. `back` is what the way out is called, and `asks` what the
 * table wants meanwhile: a save lies over the talk as it lies over a fight.
 */
export function talkFrame(scene, redraw, { fight = false, back = 'Now', asks = null } = {}) {
  const first = scene && rules && before(scene, fight);
  if (!scene || !rules || !isFull(scene, first)) { full = null; dropBacks(); return null; }
  const { hero, d, key } = whose(scene);
  const down = isDown(d);
  if (down) speech.delete(key);
  const sig = signOf(scene, { key, d }, first, down, speech.has(key), back, partyHere().map((c) => [c.id, c.name]));
  if (full?.sig !== sig) {
    const at = { scene, hero: down ? null : hero, down, d, key, first, back, over: el('div', { class: 'talk-over' }), redraw, paint: () => paintFull(at) };
    full = { sig, at, node: drawFull(at) };
  } else {
    // It was off the page for a moment, and that takes a list back to its top.
    full.node.querySelectorAll('.f-scroll').forEach(staysInPlace);
  }
  full.at.redraw = redraw;
  full.at.over.replaceChildren(asks || '');
  holdBacks(full.at);
  queueMicrotask(sheetToo);
  return full.node;
}

function drawFull(at) {
  const node = at.hero && speech.has(at.key) ? wayFrame(at) : sceneFrame(at);
  node.classList.add('talk-card');
  node.dataset.talkCard = at.scene.id;
  return node;
}
/** Something was picked or sent. The rest of the page stays as it is. */
function paintFull(at) {
  // News came while it was on its way: the page that stands there now is drawn by its screen.
  if (full?.at !== at) { if (full) full.sig = null; at.redraw(); return; }
  const { parentNode } = full.node;
  const node = drawFull(at);
  if (parentNode) keeping(parentNode, () => full.node.replaceWith(node));
  // What was picked since is in it, so the next news compares with nothing older.
  Object.assign(full, { node, sig: null });
  holdBacks(at);
  sheetToo();
}

const backTo = (words, keep, onClick) => el('button', { type: 'button', class: 'f-back', 'data-keep': keep, onClick: opens(onClick) }, el('span', { 'aria-hidden': 'true' }, '\u2039 '), words);

/** Every hero somebody plays tonight, the one who speaks among them. */
function partyHere() {
  const taken = new Set((session.current()?.profiles || []).flatMap((p) => p.characterIds || []));
  return (getState().characters || []).filter((c) => taken.has(c.id)).slice(0, 6);
}

function person(p, big) {
  return el('li', { class: big ? 'is-speaking' : null }, el('span', { class: 'talk-figure' }, icon('hero', big ? 56 : 32)), el('span', { class: 'talk-name' }, p.name));
}

/** The person, what they said and what is known of them, over the place it happens in. */
function stageOf({ scene, hero }) {
  const cast = scene.cast || [];
  const who = cast.find((p) => p.speaking);
  const rest = cast.filter((p) => p !== who);
  const near = rest.slice(0, who ? 2 : 3);
  const heard = scene.objections || [];
  const party = partyHere();
  return el('div', { class: 'talk-stage' }, landScene(currentRegion(liveCampaign())?.terrain) || landScene('town'),
    scroller(`talk:${scene.id}`, { class: 'talk-look' },
      cast.length ? el('ul', { class: 'talk-cast', 'aria-label': 'Who you talk to' }, [near[0] && person(near[0]), who && person(who, true), ...near.slice(1).map((p) => person(p))].filter(Boolean)) : null,
      patience(scene),
      heard.length ? theySaid(heard) : null,
      known(scene).length ? el('div', { class: 'talk-found' }, known(scene)) : null,
      party.length ? el('ul', { class: 'talk-party', 'aria-label': 'Your side' }, party.map((c) => {
        const id = classOf(c);
        return el('li', { class: c.id === hero?.id ? 'is-speaking' : null }, (id && (art('class', id, 32) || crest(id, { size: 32 }))) || icon('hero', 32),
          el('span', { class: 'talk-name' }, c.id === hero?.id ? `${c.name || 'Unnamed'}, you` : c.name || 'Unnamed'));
      })) : null));
}

/** The best a hero can roll for each way, the best first: [id, the way, skill, bonus]. The order moves only when the hero does. */
const likeliest = ({ scene, d }) => waysOf(scene).map(([id, w]) => {
  const [skill, mod] = w.skills.map((s) => [s, ownRoll(d, s).mod]).sort((a, b) => b[1] - a[1])[0];
  return [id, w, skill, mod];
}).sort((a, b) => b[3] - a[3]);

function pickWay(at, id) {
  const draft = draftOf(at.key);
  if (draft.approach !== id) Object.assign(draft, { approach: id, skill: '' });
  if (!speech.has(at.key)) turns += 1;
  speech.add(at.key);
  at.paint();
}
const FOUND = { motivation: 'Works on them', pitfall: 'Puts them off' };
function wayButton(at, [id, w, skill, mod], does = false, first = null) {
  const found = (at.scene.found || []).find((f) => f.approach === id);
  return el('button', { type: 'button', class: 'talk-pick', 'data-keep': `talk:way:${id}`, onClick: opens(() => { first?.(); pickWay(at, id); }) },
    el('strong', {}, w.name), el('small', {}, `${cap(skill)} ${sign(mod)}`), found && FOUND[found.kind] ? el('small', { class: 'talk-knows' }, FOUND[found.kind]) : null, does ? el('small', {}, w.does) : null);
}

const moreSheet = () => liveSheet('More ways to speak', (done) => {
  const at = full?.at;
  // The talk is over, or a fight or a death save has the screen now. What was typed here is kept.
  if (!at?.hero) { queueMicrotask(() => done(null)); return null; }
  return [el('div', { class: 'talk-ways is-list', role: 'group', 'aria-label': 'How you go about it' }, likeliest(at).slice(3).map((x) => wayButton(at, x, true, () => done()))),
    featuresHere(at), prepared(at)];
});

function sceneFrame(at) {
  const { scene, hero, key } = at;
  const cast = scene.cast || [];
  const who = cast.find((p) => p.speaking);
  const rest = cast.filter((p) => p !== who).map((p) => p.name);
  const how = hero ? fate(kept[key], scene) : '';
  const note = hero && noteOf(kept[key], how);
  const late = hero && lateNote(kept[key]);
  const own = hero && draftOf(key).approach;
  const more = hero ? likeliest(at).length - 3 : 0;
  const ready = hero && { waits: 'What you prepared: sent', used: 'What you prepared: allowed', aside: 'What you prepared: put aside' }[fate(kept[prepKey(key)], scene)];
  return frame('talk', { label: 'The talk', scroll: false,
    top: [backTo(at.back, 'talk:leave', () => leave(scene, at.first)), el('h2', { class: 'f-title' }, `A talk: ${text(scene.title) || 'no name'}`)],
    look: [stageOf(at), at.over],
    say: [el('div', {}, late || (note ? el('p', { class: 'talk-note', role: 'status' }, note) : null), hero && (who || rest.length) ? withWhom(who, rest) : null,
      hero ? null : el('p', {}, `You are listening${who ? ` to ${who.name}` : ''}. ${at.down ? 'You are down, so somebody else has to speak now.' : 'A hero of your own could speak here.'}`)),
    (late || how === 'waits') && own ? el('button', { type: 'button', class: 'f-link', 'data-keep': 'talk:see', onClick: opens(() => pickWay(at, own)) }, 'See it') : null],
    act: hero ? [pieces(at).who(), el('div', { class: 'talk-ways is-four', role: 'group', 'aria-label': 'How you go about it' }, likeliest(at).slice(0, 3).map((x) => wayButton(at, x)),
      el('button', { type: 'button', class: 'talk-pick is-more', 'data-keep': 'talk:more', 'aria-haspopup': 'dialog', onClick: opens(() => moreSheet()) }, el('strong', {}, 'More'),
        el('small', {}, ready || `${more} other way${more === 1 ? '' : 's'}${scene.simple ? '' : ', and what you prepared'}`)))] : null,
  });
}

/** One way that is picked: what goes with it, and under the thumb the roll. */
function wayFrame(at) {
  const { scene, d, key } = at;
  const is = pieces(at);
  const lies = lying(key, scene);
  const box = rolling(at, d);
  const send = box.querySelector('.talk-send');
  // The dice and what became of them stand in the line over the button. What the DM used before is told on the scene.
  const told = [...box.querySelectorAll(':scope > :is(p.talk-dice, p.talk-note, p.talk-late, p.fine, p:not([class]))')];
  for (const n of told) n.remove();
  const words = told.filter((n) => lies || !n.matches('.talk-note'));
  const last = (scene.objections || []).filter((o) => !o.answered).at(-1);
  // A die that can still be put to the roll stands over the rest.
  return frame('talk-way', { label: 'Your turn to speak', scroll: false,
    top: [backTo('The talk', 'talk:back', () => { speech.delete(key); at.paint(); }), el('h2', { class: 'f-title' }, rules.approaches[draftOf(key).approach].name)],
    look: [scroller(`talk-way:${turns}`, { class: 'talk-turn' }, lies ? box : null, el('p', { class: 'fine' }, rules.approaches[draftOf(key).approach].does, '.'), patience(scene),
      last ? el('p', { class: 'talk-last' }, `They said: "${text(last.text)}"`) : null,
      is.say(), is.after(), is.claim(), is.manner(), is.play(), is.help(), lies ? null : box), at.over],
    say: el('div', {}, words, lies ? null : el('p', { class: 'fine' }, 'Nothing is sent until you press the button.')),
    foot: send });
}
