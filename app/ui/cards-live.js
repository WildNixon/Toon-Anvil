/**
 * What makes a card, on whatever screen a seat is: a save or a check the DM asks for, a
 * level to take, a talk that opens, a word, a thing that came into the pack.
 * Trades (ui/trade.js), letters (ui/handout.js) and notes (modes/table/heard.js)
 * bring their own.
 */

import { el, getState, sign, toast, watch } from '../core/store.js';
import * as sfx from '../core/sfx.js';
import { itemArt } from './art.js';
import { go } from '../app.js';
import { listTogether } from '../core/db.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { forMe, namesOf } from '../core/words.js';
import { askTurn, drop, dropKind, lookAgain, offer } from './cards.js';
import { knock, onChecks, readChecks, wantsCheck } from './components/checkside.js';
import * as fightside from './components/fightside.js';
import { fightNews } from './fight-begins.js';
import { write } from './words.js';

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
  if (!player()) { fight = null; dropKind('save'); fightNews(undefined); return; }
  reads += 1;
  const mine = reads;
  let now;
  try { now = await session.sharedFight(); } catch { return; }
  if (mine !== reads) return;
  fight = now;
  fightNews(now);
  saves();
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

const heardOf = new Set();        // talks that were said, one card each
async function talks() {
  if (!player()) { dropKind('talk'); return; }
  let all;
  try { all = await listTogether('scenes'); } catch { return; }
  const open = all.filter((s) => !s._error && s.state === 'live');
  dropKind('talk');
  for (const s of open) {
    offer({ id: `talk:${s.id}`, kind: 'talk', title: `A talk: ${s.title || 'no name'}`, seen: () => heardOf.has(s.id) || onScreen('.talk-card'),
      yes: { label: 'Join it', run: () => { heardOf.add(s.id); go('now'); } } });
  }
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
    offer({ id: `word:${ev.id}`, kind: 'word', title: from, text: ev.payload.text, yes: { label: 'Answer', run: () => write(ev.characterId || 'dm') } });
  }
}

/** Somebody else changed the hero in hand. What came into the pack is said, and healing. */
/** What the DM or another player did to this hero, for the ear. One sound, the weightiest. */
function heard(was, now) {
  const more = (key, name) => { const had = new Set((was[key] || []).map(name)); return (now[key] || []).some((x) => !had.has(name(x))); };
  const id = (now.hp?.current ?? 1) <= 0 && (was.hp?.current ?? 1) > 0 ? null
    : was.concentration && !now.concentration ? 'focus-lost'
      : more('conditions', (c) => String(c)) ? 'condition'
        : !was.inspiration && now.inspiration ? 'inspired'
          : more('effects', (e) => e?.id) ? 'blessing' : null;
  if (id) sfx.play(id);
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
  const all = () => { readFight(); readChecks(); levels(); talks(); words(); };
  all();
  watch('characters', levels);
  session.onOwnChange(readFight);
  live.subscribe(['encounters', 'table', 'scenes', 'events', 'pages'], async (news) => {
    const { changes, gap } = news;
    const of = (...kinds) => gap || changes.some((c) => kinds.includes(c.kind));
    if (of('table')) await session.refresh().catch(() => {});
    if (of('encounters', 'table')) readFight();
    readChecks(news);             // it says itself which news is worth a read
    if (of('table')) levels();
    if (of('scenes', 'table')) talks();
    // The stream does not know who listens: a word goes by as a page that is not there.
    if (of('events', 'pages', 'table')) words();
  });
}
