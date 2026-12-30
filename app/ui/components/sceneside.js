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
 */

import { cap, el, getState, inWords, keeping, sign, sources, toast } from '../../core/store.js';
import { dataFile, db } from '../../core/db.js';
import { derive } from '../../core/derive.js';
import { roll } from '../../core/dice.js';
import { logOf } from '../../core/events.js';
import * as live from '../../core/live.js';
import { cryptoRng } from '../../core/rng.js';
import * as session from '../../core/session.js';
import { handOf, lift, ownRoll, sendMove } from '../../core/scenes.js';
import { newTap, oneAtATime, secondTap } from '../taps.js';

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
const said = new Map();       // <talk>|<hero> -> what became of the last move, as it was last drawn

const fresh = () => ({ say: '', approach: '', stance: 'sincere', find: 'motivation', skill: '', help: false,
  claim: '', token: null, total: '', prep: '', hand: false });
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

/** What the added dice of this skill came to, with one that was spent: { n, from }. */
function addedBy(thrown, own) {
  const parts = own.dice.map((x) => ({ from: x.from, n: thrown.added[dieKey(x)] || 0 }));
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

/** The card for the talk that is on, or null. `fight`: one is on, and it comes first. */
export function scenePanel(scene, redraw, { fight = false } = {}) {
  if (!scene || !rules) { card = null; return null; }
  const hero = heroFor(scene);
  const d = hero && sheetOf(hero);
  const key = hero ? `${scene.id}|${hero.id}` : scene.id;
  const now = hero ? [fate(kept[key], scene), fate(kept[prepKey(key)], scene)].join() : '';
  // Used or put aside while it was shut: that is news, so it opens.
  if (said.has(key) && said.get(key) !== now && /used|older|aside/.test(now)) opened.set(scene.id, true);
  // Said and done: the same words do not go with the next turn too.
  if (said.has(key) && said.get(key) !== now && fate(kept[key], scene) === 'used') {
    const draft = draftOf(key);
    for (const part of ['say', 'claim']) if (draft[part].trim() && draft[part].trim() === kept[key].move?.[part]) draft[part] = '';
  }
  said.set(key, now);
  const { updatedAt, ...told } = scene;
  const sig = JSON.stringify([told, key, heroesHere().map((h) => [h.id, h.name]), fight, opened.get(scene.id), d && [d.skills, (d.offers || []).map((o) => o.one)]]);
  if (card?.sig === sig) { card.redraw = redraw; return card.node; }
  const mine = { sig, node: null, redraw };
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
  const found = (scene.found || []).map((f) => el('li', {}, el('strong', {}, `${rules.approaches[f.approach]?.name || 'Something'} ${
    f.kind === 'pitfall' ? 'puts them off' : 'works on them'}: `), stop(text(f.text))));
  const heard = scene.objections || [];
  return [
    who || rest.length ? el('p', { class: 'talk-people' }, who ? ['You are talking to ', el('strong', {}, who.name), '.'] : null,
      rest.length ? ` ${cap(inWords(rest))} listen${rest.length === 1 ? 's' : ''}.` : null) : null,
    patience(scene),
    heard.length ? el('h4', {}, 'What they said') : null,
    heard.length ? el('ul', { class: 'talk-said' }, heard.map((o) => el('li', { class: o.answered ? 'is-answered' : null },
      o.answered ? el('s', {}, text(o.text)) : text(o.text), o.answered ? ' ' : null, o.answered ? el('span', { class: 'chip ok' }, 'Answered') : null))) : null,
    found.length ? el('h4', {}, 'What you know') : null,
    found.length ? el('ul', { class: 'talk-known' }, found) : null,
    ...(hero ? yourTurn(at) : []),
  ].filter(Boolean);
}

const press = (words, on, more, onClick) => el('button', { type: 'button', class: 'talk-pick', 'aria-pressed': String(on), onClick },
  el('strong', {}, words), more ? el('small', {}, more) : null);

function line(at, name, label, placeholder = '') {
  const draft = draftOf(at.key);
  return el('label', { class: 'talk-line' }, label, el('input', { type: 'text', maxlength: String(LONG), value: draft[name], placeholder,
    'data-keep': `talk:${name}:${at.key}`, onInput: (e) => { draft[name] = e.target.value; } }));
}

function yourTurn(at) {
  const { scene, hero, d, key } = at;
  const draft = draftOf(key);
  const set = (patch) => () => { Object.assign(draft, patch); at.paint(); };
  const ways = Object.entries(rules.approaches).filter(([id]) => !(scene.simple && id === 'probe'));
  const probe = draft.approach === 'probe';
  const all = heroesHere();
  return [
    el('h4', {}, 'Your turn'),
    all.length > 1 ? el('label', { class: 'talk-line' }, 'Who speaks', el('select', { 'data-keep': `talk:hero:${scene.id}`,
      onChange: (e) => { speaking.set(scene.id, e.target.value); at.redraw(); } },
    all.map((c) => el('option', { value: c.id, selected: c.id === hero.id }, c.name || 'Unnamed')))) : null,
    line(at, 'say', 'What do you say?', 'You can say it out loud instead'),
    el('div', { class: 'talk-ways', role: 'group', 'aria-label': 'How you go about it' },
      ways.map(([id, w]) => press(w.name, draft.approach === id, w.does, set({ approach: id, skill: '' })))),
    probe ? el('div', { class: 'talk-row', role: 'group', 'aria-label': 'What are you after?' }, el('span', { class: 'talk-ask' }, 'What are you after?'),
      FINDS.map(([id, words]) => press(words, draft.find === id, '', set({ find: id })))) : null,
    draft.approach === 'deceive' && !scene.simple ? line(at, 'claim', 'What do you claim?', 'The thing that is not so') : null,
    scene.simple ? el('p', { class: 'fine' }, 'One roll decides this one.')
      : el('div', { class: 'talk-row is-manner', role: 'group', 'aria-label': 'Your manner' },
        Object.entries(rules.stances).map(([id, s]) => press(s.name, draft.stance === id, '', set({ stance: id }))),
        el('p', { class: 'fine' }, rules.stances[draft.stance]?.does)),
    scene.simple || probe ? null : hand(at),
    scene.helped ? null : el('label', { class: 'talk-tick' }, el('input', { type: 'checkbox', checked: draft.help, 'data-keep': `talk:help:${key}`,
      onChange: (e) => { draft.help = e.target.checked; } }), 'Somebody helps me', el('small', {}, 'Once in a talk')),
    draft.approach ? rolling(at, d) : el('p', { class: 'fine' }, 'Pick a way to go on.'),
    prepared(at),
  ];
}

/* ---- the roll ---- */

/** "Enhance Ability gives you Advantage." What lies on the person is not known here, and not hinted at. */
function leans(own) {
  const one = (list, what) => (list?.length ? `${inWords(list)} give${list.length === 1 ? 's' : ''} you ${what}.` : '');
  return [one(own.up, 'Advantage'), one(own.down, 'Disadvantage')].filter(Boolean).join(' ');
}

const SAYS = { waits: 'Sent. The DM has it.', used: 'The DM used it.', aside: 'The DM put it aside.' };

function rolling(at, d) {
  const { scene, hero, key } = at;
  const draft = draftOf(key);
  const skill = skillOf(draft, d);
  const own = ownRoll(d, skill);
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

  const go = (typed) => async () => {
    if (secondTap(tap)) return;
    await oneAtATime(tap, async () => {
      const now = throwFor(key, scene, own, typed?.() ?? null);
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
  const older = how === 'older' && ['The DM used the one before your last change.', thrown.die ? `Your ${thrown.die.what} was not in it.` : ''].filter(Boolean).join(' ');
  const note = older || SAYS[how];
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
  const total = lift(lies.dice, ownRoll(d, sent.skill))[0] + sent.bonus + was;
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
