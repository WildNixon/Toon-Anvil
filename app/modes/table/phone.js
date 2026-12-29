/**
 * The Party on a phone: one screen with a row for every hero, a line that says what is
 * on, and what else there is behind doors. A tap on a hero opens what can be done for them.
 *
 *   four doors     All numbers (with what the DM is showing), Dice at the table, Party
 *                  chest, Help a friend
 *   the top row    the day and the place open the world: its clocks, who regards the party
 *                  how, the next session, the timeline and who knows whom. Map and Notes
 *                  stand beside it: the quests, what the DM handed out, and words
 *   the line       the fight, or who is lined up for it, a talk, or a next session that waits for an answer
 *
 * table.js hands over its own panels as `parts`. What is given and who is helped goes
 * through the sheets of ui/trade.js and ui/components/effects.js: nothing is written here.
 */

import { el, getState, inWords, toast } from '../../core/store.js';
import { again, db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { consumable } from '../../core/charges.js';
import { fromCopper, toCopper } from '../../core/rules2024.js';
import { CHEST, readChest } from '../../core/trade.js';
import { isVeiled, UNSAID } from '../../core/veil.js';
import { go, selectCharacter } from '../../app.js';
import { art, itemArt } from '../../ui/art.js';
import { lookAgain } from '../../ui/cards.js';
import { classOf, crest } from '../../ui/classes.js';
import { door, doors, frame, isPhone, liveSheet, openPage, pageOf, pageTop, sheetToo } from '../../ui/frame.js';
import { builder, partners } from '../../ui/trade.js';
import { wordsPanel, write } from '../../ui/words.js';
import { rollRows } from '../../ui/components/dicerail.js';
import { dicePanel, fightAsks, fightIsOn, fightPanel, isMyTurn, liveCampaign, liveMap, liveRecord, talkPanel, turnBanner, worldNow } from '../../ui/components/liveside.js';
import { shape } from '../fight/room.js';
import { handsButton } from '../sheet/heal.js';
import { useRow } from '../sheet/use.js';
import { opens } from './bounce.js';
import { opened } from './heard.js';
import { knownPanel } from './known.js';
import { nextLine, nextPanel } from './next.js';
import { newNotes, notesPanel, questsPanel, shownEvents } from './notes.js';

const some = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const names = (c) => c?.name || 'Unnamed';
/** The hero of this player who gives and helps: the one in hand, or else their first. */
const giver = () => {
  const mine = session.ownedCharacterIds();
  const all = (getState().characters || []).filter((c) => mine?.has(c.id));
  return all.find((c) => c.id === getState().characterId) || all[0] || null;
};
/** The sheet is worked out for the hero in hand only, so what needs it is theirs. */
const inHand = () => { const hero = giver(); return hero?.id === getState().characterId && getState().derived ? hero : null; };

/* ---------- what is read for the doors ---------- */

let chest = null;             // the party chest as last read; undefined when that failed
let last = null;              // the newest roll at this table
// The newest question of each kind. Apart: a die that rolls while the chest is read does not make the chest old.
const asked = { chest: 0, rolls: 0 };
let draw = () => {};
const here = () => isPhone() && getState().mode === 'table';

async function readBox() {
  if (!here() || !session.isOpen()) return;
  asked.chest += 1;
  const mine = asked.chest;
  const now = await readChest(session.current()?.campaignId).catch(() => undefined);
  if (mine !== asked.chest) return;
  const was = JSON.stringify(chest);
  // Not read is not empty: the last one stays.
  chest = now === undefined && chest ? chest : now;
  if (JSON.stringify(chest) !== was && here()) draw();
}
async function readRolls() {
  if (!here() || !session.isOpen()) return;
  asked.rolls += 1;
  const mine = asked.rolls;
  const since = session.current()?.createdAt || null;
  // One that is lost is asked for again: the news that made us ask is not told twice.
  const rolls = await again(() => db.queryEvents({ type: 'roll', limit: 20 })).catch(() => null);
  if (mine !== asked.rolls || !rolls) return;
  [last = null] = rollRows(rolls, getState().characters || [], 1, since);
  // A die alone draws nothing again: a thumb may be on its way to a door.
  const at = document.querySelector('[data-last-roll]');
  if (at) at.textContent = lastWords();
}
live.subscribe(['trades', 'chests', 'table'], () => { readBox(); readRolls(); });
live.subscribe(['events'], () => { readRolls(); });

const lastWords = () => (last ? `Last: ${last.who}, ${/^(8|11|18)/.test(String(last.total)) ? 'an' : 'a'} ${last.total}` : 'No rolls yet');
const thingsIn = () => (chest?.inventory || []).filter((x) => x?.id);
function chestWords() {
  if (!chest) return chest === null ? 'What you share' : 'It could not be read';
  const coin = toCopper(chest.currency || {});
  const things = thingsIn().reduce((n, x) => n + (Number(x.qty) || 1), 0);
  return things || coin ? [things ? some(things, 'thing') : '', coin ? fromCopper(coin) : ''].filter(Boolean).join(', ') : 'Empty';
}

/* ---------- what can be done for somebody ---------- */

const effects = () => import('../../ui/components/effects.js');
const off = () => session.trading() === 'off';
const press = (id, label, sub, onClick) => el('button', { type: 'button', class: 'f-row', 'data-keep': `for:${id}`, 'data-for': id, onClick },
  el('span', { class: 'f-row-words' }, el('strong', {}, label), el('small', {}, sub)), el('span', { class: 'p-go', 'aria-hidden': 'true' }, '\u203a'));

/** Give, help, heal, write: for one of them, or for whoever is picked next. `done` shuts the sheet these stand in. */
function helpRows(hero, redraw, done) {
  const from = giver();
  if (!from) return [el('p', { class: 'fine' }, 'Pick a hero of your own first. Then you can give and help from here.')];
  const others = partners(from.id).filter(([id]) => id !== CHEST);
  const own = inHand();
  const { derived: d, characters = [] } = getState();
  // Another sheet opens in the place of this one.
  const then = (fn) => opens(() => { done(); fn(); });
  const drinks = own ? (own.inventory || []).filter((it) => it?.id && consumable(it)?.heal) : [];
  const hands = own && handsButton(d, redraw);
  if (!others.length) return [el('p', { class: 'fine' }, 'Nobody else is at the table yet. When they join, you can give and help from here.')];
  return [el('ul', { class: 'f-rows p-help' },
    el('li', {}, off() ? el('p', { class: 'fine' }, 'The DM has trading switched off.')
      : press('give', hero ? 'Give something' : 'Give or trade', `From ${names(from)}: things or coins, or ask for something back`, then(() => builder({ from: from.id, to: hero?.id || null })))),
    own && characters.length > 1 ? el('li', {}, press('help', 'Help with a check', 'Advantage on their next check, with a skill or tool of yours', then(() => effects().then((m) => m.giveHelp(getState().character, getState().derived, fightIsOn() ? liveRecord() : null))
      .then(redraw, (err) => toast(String(err.message || err), 'bad'))))) : null,
    el('li', {}, press('word', 'Write a word', hero ? 'To them, and nobody else' : 'To one person at the table', then(() => write(hero?.id || null))))),
  drinks.length || hands ? el('h4', { class: 'sub-head' }, 'Hit points') : null,
  hands ? el('div', { class: 'btnrow' }, hands) : null,
  ...drinks.map((it) => el('div', { class: 'p-drink' }, itemArt(it), el('strong', {}, it.name, (it.qty || 1) > 1 ? ` x${it.qty}` : ''), useRow(it, d, redraw)))].filter(Boolean);
}

const helpSheet = (redraw) => liveSheet('Help a friend', (done) => helpRows(null, redraw, done));

function heroSheet(id, { redraw, sheet, lineOf, playerOf, stateOf }) {
  const find = () => (getState().characters || []).find((c) => c.id === id);
  return liveSheet(names(find()), (done) => {
    const c = find();
    if (!c) return el('p', { class: 'fine' }, 'This hero is not here any more.');
    const d = sheet(c);
    const mine = session.ownedCharacterIds()?.has(id);
    const player = playerOf(c);
    const is = c.classes?.length && d.hp?.max > 0 ? shape({ hp: d.hp.current, hpMax: d.hp.max }) : null;
    const on = stateOf(c, d);
    return [el('p', {}, [lineOf(c), mine ? 'yours' : player ? `played by ${player.name}` : ''].filter(Boolean).join(', ')),
      el('p', { class: 'p-numbers' }, is ? [el('strong', {}, `${d.hp.current} of ${d.hp.max}`), ` hit points${d.hp.temp ? ` and ${d.hp.temp} temporary` : ''}, ${is.said.toLowerCase()}. `] : 'Still being made. ', `Armor Class ${d.ac}.`),
      on.length ? el('p', {}, `On them now: ${inWords(on)}.`) : null,
      ...(mine ? [el('button', { type: 'button', class: 'act f-main', onClick: async () => { done(); if (getState().characterId !== id) await selectCharacter(id); go('sheet'); } }, 'Open the sheet'),
        el('p', { class: 'fine' }, 'What you can do for somebody else is behind Help a friend, or a tap on them.')] : helpRows(c, redraw, done))];
  });
}

/* ---------- the hub ---------- */

function heroRow([c, own], up, parts) {
  const d = parts.sheet(c);
  const id = classOf(c);
  const made = c.classes?.length && d.hp?.max > 0;
  const is = made ? shape({ hp: d.hp.current, hpMax: d.hp.max }) : null;
  const on = parts.stateOf(c, d);
  const bar = is && el('span', { class: `room-bar is-${is.status}`, 'aria-hidden': 'true' }, el('i'));
  if (bar) bar.firstChild.style.width = `${Math.round(is.part * 100)}%`;
  return el('li', { class: own ? 'is-mine' : null }, el('button', { type: 'button', class: 'f-row p-hero', 'data-hero': c.id, 'data-keep': `party:${c.id}`, 'aria-haspopup': 'dialog', onClick: opens(() => heroSheet(c.id, parts)) },
    el('span', { class: 'p-face' }, (id && (art('class', id, 32) || crest(id, { size: 40 }))) || el('span', { class: 'room-letter' }, names(c).trim().charAt(0))),
    el('span', { class: 'f-row-words' }, el('strong', { class: 'p-name' }, names(c)), el('small', { class: 'p-line' }, [own ? 'You' : '', parts.lineOf(c)].filter(Boolean).join(', ')), bar),
    el('span', { class: 'f-row-side' }, up === c.id ? el('span', { class: 'f-tag' }, 'Up now') : null, el('span', {}, is ? is.said : 'Being made'),
      el('small', {}, is ? `${is.word}, ` : '', `AC ${d.ac}`), on.length ? el('small', { class: 'p-on' }, on.join(', ')) : null)));
}

/** The one line: the fight, then a talk, then a date that waits for an answer. */
function lineNow({ redraw, upNow }) {
  const to = (what, words, sub, onClick, more = '') => el('button', { type: 'button', class: `p-line-go ${more}`, 'data-door': what, 'data-keep': `door:${what}`, onClick: opens(onClick) },
    el('span', {}, el('strong', {}, words), sub ? el('small', {}, sub) : null), el('span', { class: 'p-go', 'aria-hidden': 'true' }, '\u203a'));
  // Asked for in every drawing: it buzzes at the moment the turn comes.
  const banner = turnBanner();
  if (liveRecord()?.started) {
    const [who, when] = [...(upNow()?.children || [])].map((n) => n.textContent);
    return to('fight', banner && isMyTurn() ? 'Your turn!' : who || 'A fight is on', [`Round ${liveRecord().round || 1}.`, banner ? '' : when, 'To the fight'].filter(Boolean).join(' '), () => go('fight'));
  }
  // Lined up and not begun: the heroes in it, and who can roll already.
  if (fightIsOn()) {
    return to('lined', 'The DM has not rolled initiative yet', liveRecord().combatants.some((c) => session.ownedCharacterIds()?.has(c.characterId)) ? 'You are in this fight. Have a look' : 'Who is in this fight',
      () => liveSheet('The fight', () => fightPanel(redraw)));
  }
  const talk = talkPanel(redraw);
  // .talk-card: it says what the card at the foot would say (ui/cards-live.js), so that one stays away.
  if (talk) {
    const join = () => import('../../ui/components/sceneside.js').then((m) => m.joinTalk(talk.dataset.talkCard)).finally(() => go('now'));
    return to('talk', talk.querySelector('.talk-title').textContent, inHand()?.hp && getState().derived.hp.current === 0 ? 'Listen to it' : 'Join it', join, 'talk-card');
  }
  const next = nextLine(liveCampaign());
  if (next) return to('next', `Next session: ${next.when}`, next.asks ? 'Are you coming?' : 'Who comes, and your calendar', () => liveSheet('Next session', () => nextPanel(liveCampaign(), redraw) || el('p', { class: 'fine' }, 'There is no date any more.')));
  return el('p', {}, 'No fight running. When one starts, this screen takes you to it.');
}

function hub(parts) {
  const { redraw, whoIsHere, nobodyYet, waitingLine } = parts;
  const { party, waiting, up } = whoIsHere();
  const world = worldNow();
  const to = (page) => opens(() => openPage('table', page, redraw));
  const fresh = newNotes(liveCampaign());
  // The line below says already who is next.
  const asks = fightAsks(redraw).filter((n) => !n.classList.contains('on-deck'));
  const quiet = (id, words, more = null) => el('button', { type: 'button', class: 'f-quiet', 'data-door': id, 'data-keep': `door:${id}`, onClick: to(id) }, words, more);
  return frame('party', { label: 'Party',
    top: [world ? el('button', { type: 'button', class: 'f-world', 'data-door': 'world', 'data-keep': 'door:world', onClick: to('world') }, el('small', {}, world.day), ' ', el('strong', {}, world.place), ' ', el('small', {}, world.sky))
      : el('h2', { class: 'f-title' }, 'Party'),
    liveMap() ? quiet('map', 'Map') : null, quiet('notes', 'Notes', fresh ? el('span', { class: 'p-new' }, `${fresh} new`) : null)],
    look: [asks, party.length ? el('ul', { class: `f-rows p-heroes${party.length > 4 ? ' is-many' : ''}`, 'aria-label': 'The party' }, party.map((p) => heroRow(p, up, parts))) : nobodyYet(), waitingLine(waiting)],
    say: lineNow(parts),
    act: doors(
      door({ id: 'numbers', label: 'All numbers', pic: 'main', sub: parts.board() ? 'And what the DM shows' : 'Side by side', onClick: to('numbers') }),
      door({ id: 'dice', label: 'Dice at the table', pic: 'die', sub: el('span', { 'data-last-roll': '' }, lastWords()), onClick: to('dice') }),
      door({ id: 'chest', label: 'Party chest', pic: 'pack', sub: chestWords(), onClick: () => { readBox(); to('chest')(); } }),
      door({ id: 'help', label: 'Help a friend', pic: 'heart', sub: 'Give or lend a hand', onClick: opens(() => helpSheet(redraw)) })) });
}

/* ---------- the pages ---------- */

function chestPage() {
  if (!chest) return el('p', { class: 'fine f-lead' }, chest === null ? 'Looking inside.' : 'The chest could not be read. It is asked for again with the next change.');
  const things = thingsIn();
  const coin = toCopper(chest.currency || {});
  return [el('p', { class: 'f-lead p-coin' }, 'Coins: ', el('strong', {}, coin ? fromCopper(coin) : 'none')),
    things.length ? el('ul', { class: 'f-rows' }, things.map((it) => el('li', {}, el('div', { class: 'f-row' }, itemArt(it),
      el('span', { class: 'f-row-words' }, el('strong', {}, it.name || 'Something'), isVeiled(it) || it.veiled ? el('small', {}, `${UNSAID}.`) : null), (it.qty || 1) > 1 ? el('span', { class: 'f-row-side' }, `x${it.qty}`) : null))))
      : el('p', { class: 'fine f-lead' }, 'No things in it. What you put in here is for everybody.')];
}
function chestFoot() {
  const from = giver();
  if (!from) return el('p', { class: 'fine' }, 'Whoever has a hero can put things in and take them out.');
  return off() ? el('p', { class: 'fine' }, 'The DM has trading switched off.')
    : el('button', { type: 'button', class: 'act f-main', 'data-keep': 'chest:open', onClick: opens(() => builder({ from: from.id, to: CHEST })) }, 'Put in or take out');
}

const PAGES = {
  numbers: ['All numbers', (p) => [p.board(), p.numbersPanel()]],
  dice: ['Dice at the table', () => dicePanel()],
  chest: ['Party chest', chestPage, chestFoot],
  world: ['The world', (p) => { for (const e of shownEvents(liveCampaign())) opened(e.id); return [p.worldPanel() || el('p', { class: 'fine f-lead' }, 'The DM has not chosen a campaign for this table.'), nextPanel(liveCampaign(), p.redraw), p.days(), knownPanel(liveCampaign())]; }],
  map: ['The map', (p) => (liveMap() ? p.mapPanel(liveMap()) : el('p', { class: 'fine f-lead' }, 'No map is on the table now.'))],
  notes: ['Notes', (p) => { const all = [questsPanel(liveCampaign()), notesPanel(liveCampaign(), p.redraw)];
    return [...all, all.some(Boolean) ? null : el('p', { class: 'fine f-lead' }, 'The DM has handed out nothing yet. What they show you stands here.'),
      session.isOpen() && !session.isDm() ? el('div', { class: 'panel' }, el('h3', {}, 'Words'), wordsPanel()) : null]; }],
};

export function partyPhone(parts) {
  draw = parts.redraw;
  if (chest === null && !asked.chest) { readBox(); readRolls(); }
  queueMicrotask(() => { sheetToo(); lookAgain(); });
  const page = PAGES[pageOf('table')];
  if (!page) return hub(parts);
  const [title, body, foot] = page;
  turnBanner();
  const asks = fightAsks(parts.redraw).filter((n) => !n.classList.contains('on-deck'));
  return frame(`party-${pageOf('table')}`, { label: title, at: `table:${pageOf('table')}`, top: pageTop('table', 'Party', title, opens(parts.redraw)), look: [asks, body(parts)], foot: foot?.() });
}
