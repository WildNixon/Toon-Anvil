/**
 * What makes a card, on whatever screen a seat is: a save or a check the DM asks for, a
 * level to take, a talk that opens, a word, a thing that came into the pack.
 * Trades (ui/trade.js), letters (ui/handout.js) and notes (modes/table/heard.js)
 * bring their own.
 */

import { el, getState, setState, sign, toast, watch } from '../core/store.js';
import * as sfx from '../core/sfx.js';
import { art, itemArt } from './art.js';
import { go, selectCharacter } from '../app.js';
import { listTogether } from '../core/db.js';
import { turnKeyOf } from '../core/fight.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { forMe, namesOf } from '../core/words.js';
import { dieLabel, diceWords, effectAt, readDieWord, throwDice } from '../core/dice-asks.js';
import { log } from '../core/events.js';
import { safeRollPayload } from './components/dicerail.js';
import { classOf } from './classes.js';
import { askTurn, drop, dropKind, has, lookAgain, offer } from './cards.js';
import { knock, onChecks, readChecks, wantsCheck } from './components/checkside.js';
import * as fightside from './components/fightside.js';
import { enter, fightNews } from './fight-begins.js';
import { write } from './words.js';
import { heroAskCards } from './seats.js';

let fight = null;
const heroIds = () => session.me()?.characterIds || [];
const player = () => session.isOpen() && session.me()?.role === 'player';
const onScreen = (what) => [...document.querySelectorAll(`main ${what}`)].some((n) => n.getClientRects().length);

askTurn(() => {
  const up = player() && fight?.started ? fight.combatants?.[fight.turn || 0] : null;
  return Boolean(up && heroIds().includes(up.characterId));
});

// An answer asked for earlier and back later is the older fight.
let reads = 0;
async function readFight() {
  if (!player()) { fight = null; dropKind('save'); turn(); fightNews(undefined); return; }
  reads += 1;
  const mine = reads;
  let now;
  try { now = await session.sharedFight(); } catch { return; }
  if (mine !== reads) return;
  fight = now;
  fightNews(now);
  turn();
  saves();
}

/**
 * "Your turn!" for who is on a screen that does not draw the fight. Whoever saw
 * the fight in this turn knows it, and may look into the pack without a card on
 * top of it. The menu has a dot on the fight for as long as the turn lasts.
 */
let knownTurn = null;
let saidOn = null;
function turn() {
  const up = fightside.myTurnRow(fight);
  fightside.turnCame(fight);
  const id = up && `turn:${turnKeyOf(fight) || `${fight.round}|${up.id}`}`;
  if (!id || !has(id)) dropKind('turn');
  const { marks = {} } = getState();
  if (Boolean(marks.now) !== Boolean(up)) setState({ marks: { ...marks, now: up ? { n: '', words: 'your turn' } : undefined } });
  // "The fight is on." may still be up: then that card says it, and there is one and not two.
  if (has('fight')) { offer({ id: 'fight', kind: 'fight', text: up && fightside.turnWords(fight), ...(up && saidOn !== id ? { late: 0 } : {}) }); saidOn = id; return; }
  if (!up) return;
  const seen = () => {
    if (['now', 'fight'].includes(getState().mode) || onScreen('.your-turn') || onScreen('[data-door="fight"]')) knownTurn = id;
    return knownTurn === id;
  };
  offer({ id, kind: 'turn', title: fightside.turnWords(fight), seen,
    yes: { label: 'To the fight', run: async () => {
      knownTurn = id;
      if (getState().characterId !== up.characterId) await selectCharacter(up.characterId);
      await enter(fight);
    } } });
}

function saves() {
  if (!fight || !fightside.isAsked(fight)) { dropKind('save'); lookAgain(); return; }
  offer({ id: 'save', kind: 'save', title: 'The DM asks for a save', sign: fight.call.id, seen: () => onScreen('.save-ask'),
    body: () => el('div', { class: 'card-body' }, fightside.savePanels(fight, saves).filter((n) => n.matches('.save-ask'))) });
  lookAgain();                  // the screen draws its own a moment later
}

/** A check is rolled on Now or in the fight that is on, where its own card stands. Anywhere else this says that one waits. */
function checks() {
  if (!player() || !wantsCheck()) { dropKind('check'); return; }
  knock();
  offer({ id: 'check', kind: 'check', title: 'The DM asks for a check', seen: () => !wantsCheck() || getState().mode === 'now' || (getState().mode === 'fight' && Boolean(fight?.started)) || onScreen('[data-check]'),
    yes: { label: 'Show it', run: () => go('now') } });
}

/** A level the DM granted, for a hero of this seat. */
function levels() {
  const grants = player() ? session.grants() : {};
  for (const hero of getState().characters || []) {
    const id = `level:${hero.id}`;
    const now = (hero.classes || []).reduce((n, c) => n + (Number(c.level) || 0), 0);
    if (!heroIds().includes(hero.id) || !(grants[hero.id] > now)) { drop(id); continue; }
    offer({ id, kind: 'level', title: `${hero.name || 'Your hero'} can reach level ${grants[hero.id]}.`, seen: () => ['build', 'now', 'sheet'].includes(getState().mode) && hero.id === getState().characterId,
      yes: { label: 'Level up now', run: async () => {
        if (getState().characterId !== hero.id) await (await import('../app.js')).selectCharacter(hero.id);
        go('build');
      } } });
  }
}

let held = null;                  // { seat, ids }: the heroes of this seat when it was last asked
/** The DM gave a hero to another player: both are told. `say` is false for what this page did itself. */
function hands(say = true) {
  const was = held;
  const me = player() ? session.me() : null;
  held = me && { seat: me.id, ids: [...heroIds()] };
  if (!me || was?.seat !== me.id) { dropKind('hero'); return; }
  const { characters = [] } = getState();
  const card = (id, more) => {
    const hero = characters.find((c) => c.id === id);
    drop(`hero:${id}`);
    if (say && hero) offer({ id: `hero:${id}`, kind: 'hero', art: () => art('class', classOf(hero), 32), ...more(hero.name || 'A hero') });
  };
  for (const id of held.ids.filter((x) => !was.ids.includes(x) && !session.tookMyself.has(x))) {
    card(id, (name) => ({ title: `${name} is yours to play now.`, yes: { label: 'Show me', run: async () => { await selectCharacter(id); go('sheet'); } } }));
  }
  for (const id of was.ids.filter((x) => !held.ids.includes(x))) {
    const to = (session.current()?.profiles || []).find((p) => p.characterIds?.includes(id));
    card(id, (name) => ({ title: to ? `${to.role === 'dm' ? 'The DM' : to.name || 'Another player'} plays ${name} now.` : `You do not play ${name} any more.`,
      ...(held.ids.length ? {} : { text: 'You have no hero now.', yes: { label: 'To the Lobby', run: () => go('lobby') } }) }));
  }
}

const heardOf = new Set();        // talks that were said, one card each
let talking = [];                 // the cards of those that are on
async function talks() {
  if (!player()) { dropKind('talk'); talking = []; return; }
  let all;
  try { all = await listTogether('scenes'); } catch { return; }
  const open = all.filter((s) => !s._error && s.state === 'live');
  // One that goes on keeps its card: put off is put off, and it is not said aloud again.
  const now = open.map((s) => `talk:${s.id}`);
  for (const id of talking) if (!now.includes(id)) drop(id);
  talking = now;
  for (const s of open) {
    offer({ id: `talk:${s.id}`, kind: 'talk', title: `A talk: ${s.title || 'no name'}`, seen: () => heardOf.has(s.id) || onScreen('.talk-card'),
      yes: { label: 'Join it', run: () => { heardOf.add(s.id); go('now'); } } });
  }
}

/** Roll the die the DM sent, for the hero it was sent to, and say what it does. */
function rollAsked(die, to) {
  const mine = heroIds();
  const hero = mine.includes(to) ? to : mine.includes(getState().characterId) ? getState().characterId : mine[0] || null;
  const r = throwDice(die.dice);
  const does = effectAt(die.effects, r.total);
  toast(`${diceWords(die.dice)}: ${r.total}.${does ? ` ${does}.` : ''}`, 'ok');
  log('roll', safeRollPayload({ kind: 'asked', label: dieLabel(die.dice), faces: r.faces, total: r.total }), { characterId: hero }).catch(() => toast('The roll did not reach the table. Tell the DM the number.', 'warn'));
}

const KEY = 'toonanvil.words';
const OLD = 12 * 3600 * 1000;     // what came last week is no news
let read = new Set();
try { read = new Set(JSON.parse(localStorage.getItem(KEY) || '[]')); } catch { /* none */ }
async function words() {
  // Whoever takes this phone next is not the one it was for.
  if (!session.isOpen() || !session.me()) { dropKind('word'); return; }
  const all = await forMe().catch(() => []);
  for (const ev of all) {
    if (read.has(ev.id) || Date.now() - new Date(ev.ts).getTime() > OLD) continue;
    const { from } = namesOf(ev, getState().characters || []);
    read.add(ev.id);
    try { localStorage.setItem(KEY, JSON.stringify([...read].slice(-200))); } catch { /* this page remembers */ }
    // A die the DM sent (core/dice-asks.js): the word has a button that rolls it, and the roll is in the log as every roll is.
    const die = ev.characterId ? null : readDieWord(ev.payload.text);
    offer({ id: `word:${ev.id}`, kind: 'word', title: from, text: ev.payload.text,
      yes: die ? { label: `Roll ${diceWords(die.dice)}`, run: () => rollAsked(die, ev.payload.to) } : { label: 'Answer', run: () => write(ev.characterId || 'dm') } });
  }
}

/** Somebody else changed the hero in hand. What came into the pack is said, and healing. */
/** What the DM or another player did to this hero, for the ear. One sound, the weightiest. */
let ending = null;
function heard(was, now) {
  const looks = new Map((was.inventory || []).filter((i) => i?.veil).map((i) => [i.id, i.veil]));
  const on = (h) => (h.effects || []).filter((e) => e?.id && !e.over).map((e) => e.id);
  const more = (key, name) => { const had = new Set((was[key] || []).map(name)); return (now[key] || []).some((x) => !had.has(name(x))); };
  const id = (now.hp?.current ?? 1) <= 0 && (was.hp?.current ?? 1) > 0 ? null
    : was.concentration && !now.concentration ? 'focus-lost'
      : more('conditions', (c) => String(c)) ? 'condition'
        : !was.inspiration && now.inspiration ? 'inspired'
          // It was a look only, and now it is itself. The pack shows that already.
          : (now.inventory || []).some((i) => looks.has(i?.id) && !i.veil) ? 'known'
            : more('effects', (e) => e?.id) ? 'blessing' : null;
  if (id) { clearTimeout(ending); sfx.play(id); return; }
  // What changes from one step to the next is taken off and laid anew: only what stays away has ended.
  const left = new Set(on(now));
  if (on(was).some((x) => !left.has(x))) { clearTimeout(ending); ending = setTimeout(() => sfx.play('effect-ends'), 900); }
}

export function heroMoved(was, now) {
  if (!player() || !was || was.id !== now.id || !heroIds().includes(now.id)) return;
  const healed = (Number(now.hp?.current) || 0) - (Number(was.hp?.current) || 0);
  if (healed > 0 && was.hp?.max === now.hp?.max) toast(`${now.name || 'You'}: ${sign(healed)} hit points`, 'ok');
  if (!was.inspiration !== !now.inspiration) toast(`${now.name || 'You'}: ${now.inspiration ? 'You have Heroic Inspiration' : 'Your Heroic Inspiration is gone'}`, 'ok');
  heard(was, now);
  const had = new Set((was.inventory || []).map((i) => i?.id));
  for (const it of now.inventory || []) {
    if (!it?.id || had.has(it.id)) continue;
    offer({ id: `item:${it.id}`, kind: 'item', art: () => itemArt(it), title: `New in your pack: ${it.name || 'something'}`, seen: () => getState().mode === 'pack',
      yes: { label: 'Look', run: () => go('pack') } });
  }
}

export function listen() {
  onChecks(checks);
  hands();
  const all = () => { readFight(); readChecks(); levels(); talks(); words(); heroAskCards(); };
  all();
  watch('characters', levels);
  watch('mode', turn);
  session.onOwnChange(() => { hands(false); heroAskCards(); return readFight(); });
  live.subscribe(['encounters', 'table', 'scenes', 'events', 'pages'], async (news) => {
    const { changes, gap } = news;
    const of = (...kinds) => gap || changes.some((c) => kinds.includes(c.kind));
    if (of('table')) await session.refresh().catch(() => {});
    if (of('encounters', 'table')) readFight();
    readChecks(news);             // it says itself which news is worth a read
    if (of('table')) { hands(); levels(); heroAskCards(); }
    if (of('scenes', 'table')) talks();
    // The stream does not know who listens: a word goes by as a page that is not there.
    if (of('events', 'pages', 'table')) words();
  });
}
