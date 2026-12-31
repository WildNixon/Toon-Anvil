/**
 * What a player does in the DM's fight besides watching it: answers a save
 * that was asked, hears that they are next, calls a reaction, and keeps what
 * they have left this turn.
 *
 * A phone never writes the fight; the server refuses it. So an answer and a
 * call are lines in the Story ('save_rolled', 'reaction_called') for the
 * player's own hero, and the DM's screen takes them in. What a player has
 * left is nobody's business but theirs, and stays on the phone.
 *
 * Every function takes the fight as the phone was sent it (liveside.js keeps
 * the one copy) and gives back elements, or nothing when there is nothing to
 * say.
 */

import { el, getState, inWords, sign, sources, toast } from '../../core/store.js';
import { derive } from '../../core/derive.js';
import { rollOwn } from '../../core/dice.js';
import { byFace } from '../../core/tablerules.js';
import { log } from '../../core/events.js';
import * as session from '../../core/session.js';
import * as sfx from '../../core/sfx.js';
import { ABILITY_NAMES, askedOf, nextUp, turnKeyOf } from '../../core/fight.js';
import { tiltWords } from '../../core/tilts.js';
import { buzz } from '../buzz.js';
import { isPhone } from '../layers.js';
import { cardModel, pushRollCard } from './rollcard.js';
import { safeRollPayload } from './dicerail.js';

const mine = () => session.ownedCharacterIds();
const isMine = (c) => Boolean(c && c.kind === 'pc' && mine()?.has?.(c.characterId));
const upNow = (fight) => (fight?.started ? (fight.combatants || [])[fight.turn || 0] : null);
/** This seat's hero in the fight: the one who is up if that is one of them. */
const myRow = (fight) => {
  const rows = (fight?.combatants || []).filter(isMine);
  return rows.find((c) => c === upNow(fight)) || rows[0] || null;
};
/** Which hero, for a seat that has more than one in this fight. */
const many = (fight) => (fight?.combatants || []).filter(isMine).length > 1;

/* ------------------------------------------------------------------ */
/* your turn                                                           */
/* ------------------------------------------------------------------ */

const MARK = '\u25cf ';        // before the name of the page, for a laptop
let told = { fight: null, at: '', mine: false };
let titled = '';
const turnOver = () => { if (titled && document.title.startsWith(MARK)) document.title = titled; titled = ''; };

/**
 * The buzz, the sound and the title for the moment a turn of this seat begins.
 * It is asked from every screen that draws the fight and from the card that
 * says it elsewhere (ui/cards-live.js), each with its own read of the fight.
 * So the moment is known here, once, and a read older than the last says nothing.
 */
export function turnCame(fight) {
  if (!fight?.started) { turnOver(); return; }
  const id = fight.fightId || fight.id;
  const at = String(fight.updatedAt || '');
  const same = told.fight === id;
  if (same && at && at < told.at) return;
  const now = isMine(upNow(fight));
  const was = same && told.mine;
  told = { fight: id, at, mine: now };
  if (!now) { turnOver(); return; }
  if (was) return;
  buzz(160);
  sfx.play('your-turn');
  titled = document.title;
  document.title = `${MARK}Your turn \u00b7 Toon Anvil`;
}

/** The row that is up when it is one of this seat's, or null; and "Your turn!", with the name when they play more than one here. */
export const myTurnRow = (fight) => (isMine(upNow(fight)) ? upNow(fight) : null);
export const turnWords = (fight) => (many(fight) ? `${upNow(fight).name}: your turn!` : 'Your turn!');

/* ------------------------------------------------------------------ */
/* you are next                                                        */
/* ------------------------------------------------------------------ */

let wasNext = false;

/** Is this seat's hero the one after whoever is up? */
export function isOnDeck(fight) {
  return isMine(nextUp(fight)) && !isMine(upNow(fight));
}

/**
 * "You are next", a turn early. The buzz is for the moment it becomes true
 * and not for every redraw, as with the turn itself.
 */
export function onDeck(fight) {
  const next = isOnDeck(fight);
  if (next && !wasNext) buzz(60);
  wasNext = next;
  if (!next) return null;
  const who = nextUp(fight);
  return el('div', { class: 'on-deck rail-now', role: 'status' },
    many(fight) ? `${who.name} is next` : 'You are next', el('small', {}, `after ${upNow(fight).name}`));
}

/* ------------------------------------------------------------------ */
/* a save the DM asks for                                              */
/* ------------------------------------------------------------------ */

// What this phone has sent and the DM's screen has not shown back yet.
const sent = new Map();
let wasAsked = false;
// By the hero and not by the row: before the start a row has another id here than after it.
const sentKey = (call, c) => `${call.id}|${c.characterId}`;

// The app's roll for a save, from the moment it falls until it is sent. It is
// their roll: when it cannot be sent it is sent again, and not rolled again,
// also after the page was loaded anew.
const KEPT = 'toonanvil.saveroll';
const kept = new Map();
try { for (const [k, v] of JSON.parse(sessionStorage.getItem(KEPT) || '[]')) kept.set(k, v); } catch { /* none */ }
const keepRoll = (key, roll) => {
  if (roll) kept.set(key, roll); else kept.delete(key);
  for (const k of [...kept.keys()]) if (k.split('|')[0] !== key.split('|')[0]) kept.delete(k);
  try { sessionStorage.setItem(KEPT, JSON.stringify([...kept])); } catch { /* this page remembers */ }
};
const sending = new Set();

/** The heroes of this seat who still owe an answer. */
function owing(fight) {
  const call = fight?.call;
  return call ? askedOf(fight, mine()).filter((c) => !sent.has(sentKey(call, c))) : [];
}

/** Does the fight want something of this player now, besides their turn? */
export const isAsked = (fight) => owing(fight).length > 0;

const sheetOf = (c) => {
  const { character, derived, characters } = getState();
  if (character?.id === c.characterId && derived) return derived;
  const hero = (characters || []).find((x) => x.id === c.characterId);
  return hero ? derive(hero, sources()) : null;
};

async function send(fight, c, { total, nat = null, by }, redraw) {
  const call = fight.call;
  try {
    await log('save_rolled', { call: call.id, total, nat, by, who: c.name }, { characterId: c.characterId });
  } catch (err) {
    toast(`Not sent: ${err.why || err.message || err}. Try again.`, 'bad');
    return;
  }
  sent.set(sentKey(call, c), total);
  redraw();
}

function askCard(fight, c, redraw) {
  const call = fight.call;
  const ability = ABILITY_NAMES[call.ability] || 'A';
  const d = sheetOf(c);
  const save = d?.saves?.[call.ability];
  const box = el('div', { class: 'panel accent save-ask', role: 'group', 'aria-label': `${ability} save for ${c.name}` });
  box.append(el('span', { class: 'lvl accent' }, 'The DM asks'),
    el('h3', {}, `${many(fight) ? `${c.name}: ` : ''}${ability} save${call.showDc && call.dc ? `, DC ${call.dc}` : ''}`));
  if (call.label) box.append(el('p', { class: 'fine' }, `Against ${call.label}.`));

  // One answer, however it is tapped: a second total would be a second try.
  const key = sentKey(call, c);
  const once = (work) => async () => {
    if (sending.has(key)) return;
    sending.add(key);
    try { await work(); } finally { sending.delete(key); }
    redraw();
  };
  const sendRoll = async () => {
    await send(fight, c, kept.get(key), redraw);
    if (sent.has(key)) keepRoll(key, null);
  };
  if (kept.has(key)) {
    const busy = sending.has(key);
    box.append(el('p', {}, `${c.name} rolled `, el('strong', {}, String(kept.get(key).total)),
      busy ? '. On its way to the DM.' : '. It has not reached the DM yet.'),
    el('div', { class: 'btnrow' }, el('button', { class: 'act', type: 'button', disabled: busy,
      onClick: once(sendRoll) }, 'Send it again')));
    return box;
  }
  const row = el('div', { class: 'btnrow' });
  if (save?.fails) {
    box.append(el('p', { class: 'fine' }, `By the rules this one fails: ${d.condition.fails.join(' and ')}. The DM decides.`));
  } else if (save) {
    const leans = save.advantage === save.disadvantage ? '' : save.advantage ? ', with advantage' : ', with disadvantage';
    row.append(el('button', { class: 'act', type: 'button',
      onClick: once(async () => {
        const r = rollOwn(save);
        const label = `${ability} save`;
        pushRollCard(cardModel({ label, roll: r, kind: 'save', byFace: byFace(getState().tableRules, 'save'), why: tiltWords(save.tilt).join(', ') || null }));
        // The table's dice show it like any other roll of theirs.
        log('roll', safeRollPayload({ kind: 'save', label, faces: r.faces, nat: r.nat, total: r.total,
          advantage: r.advantage, disadvantage: r.disadvantage, crit: false, fumble: false }),
        { characterId: c.characterId }).catch(() => {});
        keepRoll(key, { total: r.total, nat: r.nat, by: 'player' });
        redraw();
        await sendRoll();
      }) }, `Roll it ${sign(save.mod)}${(save.dice || []).map((x) => ` ${x.less ? '-' : '+'}${x.dice}`).join('')}${leans}`));
  }
  const typed = el('input', { type: 'number', inputmode: 'numeric', placeholder: 'Your total',
    'data-keep': `save-total:${sentKey(call, c)}`, 'aria-label': `What ${c.name}'s real dice came to, with the bonus` });
  const give = once(async () => {
    const total = Math.round(Number(typed.value));
    if (typed.value.trim() === '' || !Number.isFinite(total) || total < -20 || total > 99) {
      toast('Type what your dice came to, bonus and all', 'warn');
      return;
    }
    await send(fight, c, { total, by: 'hand' }, redraw);
  });
  typed.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); give(); } });
  box.append(row, el('div', { class: 'save-hand' },
    el('label', {}, 'Rolled real dice?', typed),
    el('button', { class: 'act ghost', type: 'button', 'aria-label': `Send ${c.name}'s total`, onClick: give }, 'Send')));
  return box;
}

/** How it went, once it is answered: a line and not a panel. */
function answeredLine(fight, c) {
  const call = fight.call;
  const a = call.answers?.[c.id];
  const total = a?.total ?? sent.get(sentKey(call, c));
  if (total === undefined && !a) return null;
  const ability = ABILITY_NAMES[call.ability] || 'The';
  const how = !a ? 'sent to the DM' : a.pass === true ? 'made it' : a.pass === false ? 'failed' : 'the DM has it';
  return el('div', { class: 'strip save-said', role: 'status' },
    `${many(fight) ? `${c.name}: ` : ''}${ability} save${Number.isFinite(total) ? `: ${total}` : ''}, ${how}`);
}

/**
 * What a save asks of this seat: a card for each hero who owes an answer, and
 * a line for each who gave one. The buzz is for the asking.
 */
export function savePanels(fight, redraw) {
  const call = fight?.call;
  if (!call) { wasAsked = false; sent.clear(); return []; }
  // Another save by now: what was sent for the last one is history.
  for (const key of sent.keys()) if (!key.startsWith(`${call.id}|`)) sent.delete(key);
  const owed = owing(fight);
  if (owed.length && !wasAsked) {
    buzz([90, 60, 90]);
    sfx.play('dm-asks');
  }
  wasAsked = owed.length > 0;
  const rows = (fight.combatants || []).filter(isMine).filter((c) => call.targets.includes(c.id));
  return rows.map((c) => (owed.includes(c) ? askCard(fight, c, redraw) : answeredLine(fight, c))).filter(Boolean);
}

/* ------------------------------------------------------------------ */
/* what you have left, and "I react"                                   */
/* ------------------------------------------------------------------ */

// On this phone only: what each hero of this seat has used, and how many turns
// of theirs had begun by then. One more has begun and all of it is back, also
// when that was while another screen was open, or the page was loaded anew.
const LEFT = 'toonanvil.turnused';
let left = {};
try { left = JSON.parse(sessionStorage.getItem(LEFT) || '{}') || {}; } catch { /* none */ }

/** How many turns of theirs have begun in this fight. */
const begun = (fight, c) => fight.round - ((fight.combatants || []).indexOf(c) > (fight.turn || 0) ? 1 : 0);

/** Its `used`, and a way to turn one of them over. */
function leftFor(fight, c) {
  const turns = begun(fight, c);
  const its = left[c.id];
  const now = its && its.fight === fight.fightId && its.turns >= turns ? its : { fight: fight.fightId, turns, used: [] };
  return { used: new Set(now.used), flip(id) {
    const used = now.used.includes(id) ? now.used.filter((x) => x !== id) : [...now.used, id];
    // Of this fight only: what was used in the last one is nobody's question.
    left = Object.fromEntries(Object.entries({ ...left, [c.id]: { ...now, used } }).filter(([, x]) => x.fight === fight.fightId));
    try { sessionStorage.setItem(LEFT, JSON.stringify(left)); } catch { /* this page remembers */ }
  } };
}

// The last word is for a phone, where four of them stand in half a line.
const PARTS = [['action', 'Action', 'Action'], ['bonus', 'Bonus action', 'Bonus'], ['move', 'Movement', 'Move'], ['reaction', 'Reaction', 'Reaction']];

/**
 * The spells this hero has cast from a slot this turn, for the bar to say. It
 * is what the hero's own record holds (core/casting.js), so it is told on every
 * device of theirs, and there is nothing to tap: "+1 back" on the slot undoes it.
 */
function slotSaid(fight, c) {
  const { character, characters } = getState();
  const { slotTurn } = [character, ...(characters || [])].find((x) => x?.id === c.characterId) || {};
  const spells = slotTurn && slotTurn.turn === turnKeyOf(fight) ? slotTurn.spells || [] : [];
  return spells.length ? el('span', { class: 'left-slot' }, `Spell slot: used on ${inWords(spells)}`) : null;
}

/** What the hero in hand has used by now: 'action', 'bonus', 'move', 'reaction'. Nothing outside their turn but the reaction. */
export function usedNow(fight, heroId) {
  const c = fight?.started ? (fight.combatants || []).find((x) => isMine(x) && x.characterId === heroId) : null;
  if (!c) return new Set();
  const { used } = leftFor(fight, c);
  if (c.reacted) used.add('reaction');
  return c === upNow(fight) ? used : new Set(used.has('reaction') ? ['reaction'] : []);
}
/** They did something that takes it. A tap on the row still gives it back. */
export function useUp(fight, heroId, id) {
  const c = fight?.started ? upNow(fight) : null;
  if (!c || !isMine(c) || c.characterId !== heroId) return;
  const { used, flip } = leftFor(fight, c);
  if (!used.has(id)) flip(id);
}

/** What is left of this turn, to tap as it is spent. */
export function leftPanel(fight, redraw) {
  const c = myRow(fight);
  if (!c || upNow(fight) !== c) return null;
  const { used, flip } = leftFor(fight, c);
  return el('div', { class: 'left-bar', role: 'group', 'aria-label': 'Used this turn' },
    el('span', { class: 'left-ask' }, 'Used'),
    PARTS.map(([id, words, short]) => el('button', { class: 'left-one', type: 'button', 'aria-label': words, 'aria-pressed': String(used.has(id)),
      onClick: () => { flip(id); redraw(); } }, isPhone() ? short : words)),
    slotSaid(fight, c));
}

const calledAt = new Map();
const CALL_AGAIN_MS = 4000;

/**
 * Between turns, for each hero of this seat who is not up: the button that says
 * "wait, I react" on the DM's screen, and whether the reaction is spent. The DM
 * may have marked it spent too, and then it is the DM's to give back.
 */
export function betweenTurns(fight, redraw) {
  if (!fight?.started) return [];
  return (fight.combatants || []).filter((c) => isMine(c) && c !== upNow(fight)).map((c) => reactBar(fight, c, redraw));
}

function reactBar(fight, c, redraw) {
  const { used, flip } = leftFor(fight, c);
  const spent = used.has('reaction') || Boolean(c.reacted);
  const whose = many(fight) ? `${c.name}: ` : '';
  const box = el('div', { class: `panel react-bar rail-now${spent ? ' is-spent' : ''}`, role: 'group', 'aria-label': whose ? `Reaction of ${c.name}` : 'Your reaction' });
  box.append(el('button', { class: 'act react', type: 'button', disabled: spent,
    onClick: async () => {
      if (Date.now() - (calledAt.get(c.id) || 0) < CALL_AGAIN_MS) return;
      calledAt.set(c.id, Date.now());
      try {
        await log('reaction_called', { who: c.name, round: fight.round || null }, { characterId: c.characterId });
      } catch (err) {
        calledAt.delete(c.id);
        toast(`Not sent: ${err.why || err.message || err}. Say it out loud.`, 'bad');
        return;
      }
      buzz(40, { quiet: true });
      toast('The DM has been told', 'ok');
    } }, `${whose}Reaction!`),
  el('button', { class: 'left-one', type: 'button', 'aria-pressed': String(spent), disabled: Boolean(c.reacted),
    onClick: () => { flip('reaction'); redraw(); } }, 'Reaction used'),
  el('p', { class: 'fine' }, c.reacted ? 'The DM has it as used. It comes back when your turn begins.'
    : spent ? 'It comes back when your turn begins.' : 'Tells the DM you want to react. They decide when.'));
  return box;
}
