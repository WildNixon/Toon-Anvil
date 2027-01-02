/**
 * The encounter room: one screen for a player while the DM's fight is on.
 *
 * At the top the fight itself, with whoever is up first in the line and the rest
 * in the order they come. Under it what the table wants of this player now, the
 * hero's hit points, and everything the hero can do.
 *
 * It holds no rule and no roll. The fight is what liveside.js was sent, asks and
 * reactions are fightside.js, and attacks, spells and what is spent are the
 * sheet's own panels, handed in as `parts`. So nothing here can disagree with
 * the Hero screen, and nothing here writes the fight.
 */

import { readyPart } from '../../ui/readying.js';
import { el, getState } from '../../core/store.js';
import { currentRegion } from '../../core/campaign.js';
import { chargeSpec, consumable } from '../../core/charges.js';
import { againstWords } from '../../core/conditions.js';
import { db } from '../../core/db.js';
import { nextUp } from '../../core/fight.js';
import { isVeiled } from '../../core/veil.js';
import { lowerWords } from '../../core/given.js';
import { slowedSays } from '../../core/tilts.js';
import * as session from '../../core/session.js';
import { go, selectCharacter } from '../../app.js';
import { art, conditionArt, fightScene, itemArt, scene } from '../../ui/art.js';
import { hurt } from '../../ui/charts/things.js';
import { classOf, crest } from '../../ui/classes.js';
import { cameFrom } from '../../ui/fight-begins.js';
import { icon } from '../../ui/icons.js';
import { tabs } from '../../ui/kit.js';
import { openHp } from '../../ui/ribbon.js';
import {
  dicePanel, doneStrip, fightAsItIs, fightAsks, fightPanel, isMyTurn, liveCampaign, liveRecord, talkPanel, turnBanner,
} from '../../ui/components/liveside.js';
import { betweenTurns, leftPanel } from '../../ui/components/fightside.js';
import { rollModeBar } from '../sheet/rollmode.js';
import { grownLines } from '../sheet/marks.js';
import { useRow } from '../sheet/use.js';
import { arenaBox, arenaNow } from './arena.js';
import { betweenWords, closeWords, feetWords, onSquares, onStage, setAim, strip } from './stage.js';

let show = 'act';         // which of the hero's four panels a phone shows
let aimAt = { fight: null, id: null };   // the foe a blow is meant for, on the stage
let picked = null;        // whose line stands open under the order
let last = null;          // the fight that was on when this was last drawn
let report = null;        // how it ended, once the Story has said so
/** The phone's screen draws the fight itself, and this file its end. */
export const remember = (fight) => { last = fight; };

export const isMine = (c) => Boolean(c.kind === 'pc' && session.ownedCharacterIds()?.has?.(c.characterId));
const heroOf = (c) => (getState().characters || []).find((x) => x.id === c.characterId) || null;
const BANDS = { unhurt: ['Unhurt', 1, 'good'], hurt: ['Hurt', 0.75, 'good'], bloodied: ['Bloodied', 0.4, 'warn'], down: ['Down', 0, 'bad'] };

/** How somebody is doing, as much as this phone was told: { word, part, status }. */
export function shape(c) {
  if (c.hpHidden) { const [word, part, status] = BANDS[c.band] || BANDS.unhurt; return { word, part, status }; }
  const { word, status } = hurt(c.hp, c.hpMax);
  return { word: `${c.hp}/${c.hpMax}`, said: word, part: Math.max(0, Math.min(1, c.hp / (c.hpMax || 1))), status };
}

/** One of them on the list over the arena: a name, and how they are. */
export const chipOf = (c, { up, open, aimed, onClick }) => {
  const is = shape(c);
  return el('button', { type: 'button', class: `arena-chip${c.side === 'enemy' ? ' is-foe' : ''}${up ? ' is-up' : ''}${aimed ? ' is-aim' : ''}${is.part <= 0 ? ' is-down' : ''}`, 'data-keep': `arena:${c.id}`, 'aria-pressed': String(Boolean(c.side === 'enemy' ? aimed : open)),
    'aria-label': [c.name, c.side === 'enemy' ? 'foe' : '', up ? 'is up' : '', is.said || '', is.word, ...(c.conditions || [])].filter(Boolean).join(', '), onClick }, el('span', {}, c.name), el('i', { class: `is-${is.status}`, style: `width:${Math.round(is.part * 100)}%` }));
};

export function face(c) {
  if (c.kind === 'pc') {
    const id = classOf(heroOf(c));
    return (id && (art('class', id, 32) || crest(id, { size: 30 }))) || el('span', { class: 'room-letter' }, c.name.trim().charAt(0));
  }
  return icon(c.side === 'enemy' ? 'claws' : 'party', 30);
}

function token(c, { up, redraw }) {
  const is = shape(c);
  const mine = isMine(c);
  const conds = c.conditions || [];
  const bar = el('span', { class: `room-bar is-${is.status}`, 'aria-hidden': 'true' }, el('i'));
  bar.firstChild.style.width = `${Math.round(is.part * 100)}%`;
  const said = [c.name, mine ? 'you' : c.kind === 'pc' ? '' : c.side === 'ally' ? 'ally' : 'foe', up ? 'is up now' : '', is.said || '', is.word, ...conds].filter(Boolean).join(', ');
  return el('li', {}, el('button', {
    type: 'button', 'aria-label': said, 'aria-expanded': String(picked === c.id), 'data-keep': `room:${c.id}`,
    class: `room-one${up ? ' is-up' : ''}${mine ? ' is-me' : ''}${c.side === 'enemy' ? ' is-foe' : ''}${is.part <= 0 ? ' is-down' : ''}`,
    onClick: () => { picked = picked === c.id ? null : c.id; redraw(); },
  }, el('span', { class: 'room-face' }, face(c)), el('span', { class: 'room-name' }, c.name), bar, el('span', { class: 'room-word' }, is.word),
  conds.length ? el('span', { class: 'room-conds' }, conds.slice(0, 3).map((x) => conditionArt(x) || el('span', {}, String(x).charAt(0)))) : null));
}

/** What a press on one of them says: the names of what is on them, and what that means for a blow. */
function closer(c, fight, list) {
  const is = shape(c);
  const conds = c.conditions || [];
  const against = againstWords(conds);
  const me = onStage(fight) ? list.find((x) => isMine(x) && x.characterId === getState().characterId) : null;
  const where = onStage(fight) ? [feetWords(me, c), closeWords(c, list), betweenWords(me, c, list)].filter(Boolean).join(' ') : '';
  return el('div', { class: 'room-closer', role: 'status' },
    el('strong', {}, c.name), ` ${is.said ? `${is.said.toLowerCase()}, ` : ''}${is.word}${is.said ? ' hit points' : ''}`,
    where ? el('span', { class: 'room-where' }, where) : null,
    conds.length ? el('span', {}, conds.join(', ')) : null, against ? el('small', {}, against) : null,
    c.concentrating ? el('span', {}, `Concentrating on ${c.concentrating}`) : null,
    isMine(c) && c.characterId !== getState().characterId ? el('button', { type: 'button', class: 'act small', onClick: () => selectCharacter(c.characterId) }, `Play ${c.name}`) : null);
}

function stage(fight, redraw) {
  const list = fight.combatants || [];
  const at = Math.min(fight.turn || 0, Math.max(0, list.length - 1));
  const up = list[at];
  const mine = isMyTurn();
  const next = nextUp(fight);
  const box = el('section', { class: `room-stage${mine ? ' is-mine' : ''}`, 'aria-label': 'The fight' },
    fightScene(fight.where, currentRegion(liveCampaign())?.terrain));
  const head = el('div', { class: 'room-head' }, el('span', { class: 'room-round' }, `Round ${fight.round || 1}`));
  // The banner buzzes and sounds at the moment the turn comes, so it is asked for in every drawing.
  const banner = turnBanner();
  head.append(banner && list.filter(isMine).length < 2 ? banner
    : el('strong', { class: banner ? 'your-turn' : 'room-up', role: 'status' }, banner ? `${up.name}: your turn!` : `${up?.name || 'Somebody'} is up`));
  if (next && !mine) head.append(el('span', { class: 'room-next' }, isMine(next) ? 'You are next' : `Then ${next.name}`));
  box.append(head);

  // Whoever is up stands first, so nobody has to look for the place.
  const order = el('ol', { class: 'room-order', 'aria-label': 'Turn order, from whoever is up' });
  list.forEach((_, i) => {
    const c = list[(at + i) % list.length];
    if (i && (at + i) % list.length === 0) order.append(el('li', { class: 'room-turnover', 'aria-label': `Round ${(fight.round || 1) + 1} begins` }, el('span', { 'aria-hidden': 'true' }, `Round ${(fight.round || 1) + 1}`)));
    order.append(token(c, { up: i === 0, redraw }));
  });
  box.append(order);
  // On the stage: who stands where. A press on a foe aims at it, as on a phone.
  if (onStage(fight)) {
    const foes = list.filter((c) => c.side === 'enemy' && shape(c).part > 0);
    if (aimAt.fight !== fight.fightId || !foes.some((c) => c.id === aimAt.id)) aimAt = { fight: fight.fightId, id: foes.length === 1 ? foes[0].id : null };
    setAim(list.some((c) => isMine(c) && c.characterId === getState().characterId) ? fight : null, aimAt.id, foes, (id) => { aimAt = { fight: fight.fightId, id }; picked = id; redraw(); });
    const take = (c) => { if (c.side === 'enemy' && shape(c).part > 0) aimAt = { fight: fight.fightId, id: c.id }; picked = c.id; redraw(); };
    arenaNow(fight);
    box.append((onSquares(fight) ? arenaBox(fight, { aim: aimAt.id, redraw, onPick: take, chip: (c) => chipOf(c, { up: c === list[fight.turn], open: picked === c.id, aimed: aimAt.id === c.id, onClick: () => take(c) }) }) : strip(fight, { isMine, aim: aimAt.id, onPick: take })) || '');
    if (foes.length > 1 && !aimAt.id) box.append(el('p', { class: 'room-tell room-whom' }, el('strong', {}, 'At whom? '), 'Tap a foe before you attack, and the DM sees who it is for.'));
  } else {
    // Off the stage whoever they looked at last is whom the next roll is for.
    const foes = list.filter((c) => c.side === 'enemy' && shape(c).part > 0);
    const at_ = foes.length === 1 ? foes[0].id : foes.find((c) => c.id === picked)?.id || null;
    setAim(list.some((c) => isMine(c) && c.characterId === getState().characterId) ? fight : null, at_, foes);
  }
  const one = list.find((c) => c.id === picked);
  if (one) box.append(closer(one, fight, list));
  // What everyone can see coming.
  for (const c of list.filter((x) => x.tell)) box.append(el('p', { class: 'room-tell' }, el('strong', {}, `${c.name}: `), c.tell));
  return box;
}

const number = (k, v) => (v === undefined || v === null ? null : el('div', { class: 'room-number' }, el('strong', {}, String(v)), el('span', {}, k)));

/** The hero: how they are, and what is on them. */
function you({ d, character, hpFlask, focusLine, effectsPanel, keptFailures, conditionsFold, inspire, countsPanel }) {
  const box = el('section', { class: 'room-you panel rivets', 'aria-label': 'Your hero' });
  box.append(el('div', { class: 'room-vitals' },
    el('button', { type: 'button', class: 'room-hp', 'aria-label': `Hit points: ${d.hp.current} of ${d.hp.max}. Change them`, onClick: openHp }, hpFlask(d)),
    el('div', { class: 'room-numbers' }, number('AC', d.ac), number('Speed', d.speeds?.walk), number('Spell DC', d.spellcasting?.saveDc),
      character.inspiration ? el('button', { type: 'button', class: 'act small room-inspired', 'data-keep': 'inspire', onClick: () => inspire(false) }, art('rolls', 'inspiration', 32), 'Use Inspiration') : null)));
  for (const w of lowerWords(character.effects)) box.append(el('p', { class: 'hero-note is-bad' }, w));
  if (d.concentration || character.concentrationLast) box.append(focusLine(d));
  for (const { name, text } of d.condition.lines) box.append(el('p', { class: 'hero-note is-bad condition-note' }, el('strong', {}, `${name}: `), text));
  for (const x of d.slowed.filter((s) => s.rule)) box.append(el('p', { class: 'hero-note is-bad' }, slowedSays(x)));
  box.append(effectsPanel(), keptFailures(d), conditionsFold(d), countsPanel(character.id, 'room-counts') || '');
  return box;
}

const panelOf = (id, ...inside) => el('div', { class: 'room-panel', 'data-room': id }, ...inside.filter(Boolean));

export function itemsPanel(d, redraw) {
  const things = (d.inventory || []).filter((it) => !isVeiled(it) && (chargeSpec(it) || consumable(it)));
  return things.length ? el('div', { class: 'panel rivets' }, el('h3', {}, 'What you can use'), things.map((it) => el('div', { class: 'item' }, itemArt(it),
    el('div', { class: 'item-name' }, el('strong', {}, it.name), (it.qty || 1) > 1 ? ` x${it.qty}` : '', ...grownLines(it)), useRow(it, d, redraw)))) : null;
}

/** Attacks and spells, what is spent, what is used, checks and saves: four panels, of which a phone shows one. */
function deeds({ d, actBar, spendPanel, checkParts }, redraw) {
  const mine = isMyTurn() && getState().characterId === upNow()?.characterId;
  const items = itemsPanel(d, redraw);
  const parts = [
    ['act', 'Act', actBar({ mine })],
    ['powers', 'Powers', d.resources.length || d.tablePools || d.toggles.length || d.spellcasting ? spendPanel(d) : null],
    ['items', 'Items', items],
    ['checks', 'Checks', el('div', {}, checkParts().slice(1).filter(Boolean))],
  ].filter(([, , body]) => body);
  if (!parts.some(([id]) => id === show)) show = parts[0][0];
  return el('section', { class: 'room-do', 'data-show': show, 'aria-label': 'What you can do' },
    tabs({ items: parts.map(([id, label]) => ({ id, label })), active: show, onSelect: (id) => { show = id; redraw(); } }), rollModeBar(),
    el('div', { class: 'room-panels' }, parts.map(([id, , body]) => panelOf(id, body))));
}
const upNow = () => { const f = liveRecord(); return f?.combatants?.[f.turn || 0] || null; };

const fold = (label, body, open) => el('details', { class: 'rail-fold', open: open || null, 'data-keep': `room-fold:${label}`, 'data-opened': String(Boolean(open)) },
  el('summary', {}, label), body);

const ENDS = { won: ['The fight is won!', 'back-up'], lost: ['The party is down.', 'down'] };
const NAMES = { sheet: 'the hero', pack: 'the pack', shop: 'the Market', chronicle: 'the Story', rp: 'the Story', table: 'the party' };

/** How it ended is told by the DM's screen, a moment after the fight has left. */
async function readEnd(fight, redraw, tries = 4) {
  const lines = await db.queryEvents({ type: 'encounter_end', limit: 10 }).catch(() => []);
  const line = (lines || []).filter((e) => e.type === 'encounter_end' && e.fightId === fight.fightId).at(-1);
  if (last !== fight) return;
  if (line) { report = { ...line.payload, of: fight }; redraw(); } else if (tries) setTimeout(() => readEnd(fight, redraw, tries - 1), 700);
}

/** Nobody fights: how the last one went, and the way back to where they were. */
function quiet({ d, character, restButtons }, redraw) {
  if (last && !last.asked) { last.asked = true; readEnd(last, redraw); }
  const [title, picture] = last ? ENDS[report?.of === last ? report.outcome : ''] || ['The fight is over.', 'short-rest'] : ['Nobody is fighting.', 'short-rest'];
  const back = cameFrom();
  const [short, , left] = d && last ? restButtons(character.id, 'act ghost') : [];
  const rounds = report?.of === last ? report?.rounds : last?.round;
  return el('div', { class: 'room is-quiet' }, el('section', { class: 'room-end panel rivets', role: 'status' }, scene('moments', picture),
    el('h3', {}, title),
    el('p', {}, !last ? 'When the DM starts a fight, this room opens by itself.' : [rounds ? `It took ${rounds} ${rounds === 1 ? 'round' : 'rounds'}.` : '',
      d ? ` You have ${d.hp.current} of ${d.hp.max} hit points.` : ''].join('').trim()),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act', onClick: () => go(back || 'now') }, NAMES[back] ? `Back to ${NAMES[back]}` : 'Back to Now'),
      short || null), left || null));
}

/** Called by the sheet for every drawing. `parts` are its own panels. */
export function room({ redraw, ...parts }) {
  // The hero in hand may be somebody else's, for a seat that has none. Nobody plays that one here.
  if (parts.d && !session.mayEdit(parts.character)) parts.d = null;
  const fight = liveRecord();
  const { d } = parts;
  if (!fight?.started) return quiet(parts, redraw);
  if (last?.fightId !== fight.fightId) { picked = null; show = 'act'; }
  last = fight;
  const mine = (fight.combatants || []).filter(isMine);
  const wants = el('section', { class: 'room-wants', 'aria-label': 'What the table wants of you' });
  // "You are next" stands in the head already.
  wants.append(...fightAsks(redraw).filter((n) => !n.matches('.on-deck')));
  const other = isMyTurn() && upNow().characterId !== getState().characterId ? upNow() : null;
  if (other) wants.append(el('button', { type: 'button', class: 'act', onClick: () => selectCharacter(other.characterId) }, `Play ${other.name}`));
  else if (isMyTurn()) wants.append(leftPanel(fight, redraw) || '');
  wants.append(readyPart(fight, { does: parts.does, mine: !other && isMyTurn(), redraw }) || '', ...betweenTurns(fight, redraw), talkPanel(redraw) || '');

  const box = el('div', { class: `room${isMyTurn() ? ' is-mine' : ''}${mine.length ? '' : ' is-watching'}` }, stage(fightAsItIs(), redraw));
  if (!mine.length) box.append(el('p', { class: 'room-watch' }, 'You are watching this one. The DM can bring your hero in at any time.'));
  // Two columns on a wide screen. On a phone they are not there, and the parts stand in the order of the style sheet.
  const main = el('div', { class: 'room-col' }, wants);
  const side = el('div', { class: 'room-col' });
  box.append(main, side);
  if (d && d.hp.max > 0) {
    // At nothing left there is one thing to do, and it comes first.
    if (d.hp.current === 0) main.append(el('div', { class: 'room-dying panel rivets' }, parts.deathPanel(d)));
    main.append(deeds(parts, redraw));
    side.append(you(parts));
  }
  const wide = window.matchMedia('(min-width: 981px)').matches;
  const done = doneStrip(fight.round || 0, fight.fightId);
  side.append(el('section', { class: 'room-side', 'aria-label': 'The table' }, fold('Everyone in the fight', fightPanel(redraw), wide),
    fold('Dice at the table', dicePanel(), wide), ...parts.houseRulesLine(), done || ''));
  return box;
}
