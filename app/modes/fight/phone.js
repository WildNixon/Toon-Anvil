/**
 * Now and the encounter room on a phone: one screen in rows, the same for both, so
 * that nothing moves when a fight begins.
 *
 *   the turn      or, with no fight, the day and the place
 *   the scene     who is there, and over it what the table wants of this player
 *   a line        what just happened, or what a press on somebody means
 *   four tabs     Act, Powers, Items, Checks
 *   four buttons  the three commands and More (ui/commands.js)
 *   the last row  End turn with what is left, or A check and Rest
 *
 * Like room.js it holds no rule and no roll: the fight is what liveside.js was sent,
 * what is asked is fightside.js and checkside.js, and everything the hero does is the
 * sheet's own, handed in as `parts`.
 */

import { el, getState } from '../../core/store.js';
import { currentRegion } from '../../core/campaign.js';
import { againstWords } from '../../core/conditions.js';
import { lowerWords } from '../../core/given.js';
import { nextUp } from '../../core/fight.js';
import { slowedSays } from '../../core/tilts.js';
import * as session from '../../core/session.js';
import { go, selectCharacter } from '../../app.js';
import { art, conditionArt, fightScene as backdrop } from '../../ui/art.js';
import { lookAgain } from '../../ui/cards.js';
import { castScene } from '../../ui/cast-live.js';
import { checksBoard } from '../../ui/checks.js';
import { commandRows, isReady, unready } from '../../ui/commands.js';
import { frame, liveSheet, scroller, sheetToo } from '../../ui/frame.js';
import { icon } from '../../ui/icons.js';
import { tabs } from '../../ui/kit.js';
import { readyPart } from '../../ui/readying.js';
import { countNotes } from '../../ui/counts.js';
import { rollHistory } from '../../ui/components/rollcard.js';
import {
  dicePanel, doneStrip, fightAsItIs, fightAsks, fightIsOn, fightPanel, isMyTurn, liveCampaign, liveRecord, talkDoor, talkScreen, turnBanner, worldNow, worldStrip,
} from '../../ui/components/liveside.js';
import { betweenTurns, leftPanel, usedNow, useUp } from '../../ui/components/fightside.js';
import { extrasBar } from '../sheet/extras.js';
import { armed, rollModeBar } from '../sheet/rollmode.js';
import { onThem, restSheet } from '../sheet/phone.js';
import { chipOf, face, isMine, itemsPanel, remember, shape } from './room.js';
import { arenaBox, arenaNow } from './arena.js';
import { betweenWords, closeWords, feetWords, onSquares, onStage, placesOf, setAim } from './stage.js';

let tab = 'act';
let picked = null;        // whose line is told
let aim = null;           // the foe a blow is meant for
let of = null;            // the fight these two are of
let before = null;          // the last roll from before it, which says nothing of it
let wide = null;          // the place of the stage whose crowd stands open
const TABS = [['act', 'Act'], ['powers', 'Powers'], ['items', 'Items'], ['checks', 'Checks']];

/* ---------- what changed since it was drawn last ---------- */

const POP_MS = 5000;
let was = new Map();      // combatant -> { hp, band }
let landed = [];          // { id, words, short, bad, until }
/** What the DM's screen did to somebody: a number where it is known, a word where it is not. */
function compare(list, redraw) {
  const now = Date.now();
  landed = landed.filter((x) => x.until > now);
  for (const c of list) {
    const old = was.get(c.id);
    if (!old) continue;
    const by = c.hpHidden || old.hp === undefined || c.hp === undefined ? null : c.hp - old.hp;
    const word = c.hpHidden && old.band !== c.band ? shape(c).word.toLowerCase() : null;
    if (!by && !word) continue;
    landed = [...landed.filter((x) => x.id !== c.id), { id: c.id, until: now + POP_MS, bad: by === null || by < 0, short: by ? (by > 0 ? `+${by}` : String(-by)) : '!',
      words: by ? `${c.name} ${by > 0 ? `gets ${by} back` : `takes ${-by}`}.${c.hp <= 0 ? ' Down!' : ''}` : `${c.name} is ${word} now.` }];
    setTimeout(redraw, POP_MS + 50);
  }
  was = new Map(list.map((c) => [c.id, { hp: c.hpHidden ? undefined : c.hp, band: c.band }]));
}

/* ---------- the scene ---------- */

/** One line under a small picture. What gets cut is the kind, never the number that tells two of a kind apart. */
function shortName(name) {
  const [, kind, no] = /^(.*\S)(\s+(?:#?\d{1,3}|[A-Z]))$/.exec(name) || [];
  return kind ? [el('span', { class: 'room-kind' }, kind), el('span', { class: 'room-no' }, no)] : name;
}

function figure(c, { up, mine, foe, conds, is, name, open, onClick }) {
  const pop = landed.find((x) => x.id === c.id);
  const bar = is && el('span', { class: `room-bar is-${is.status}`, 'aria-hidden': 'true' }, el('i'));
  if (bar) bar.firstChild.style.width = `${Math.round(is.part * 100)}%`;
  const said = [name, mine ? 'you' : foe ? 'foe' : c.kind === 'npc' ? 'ally' : '', up ? 'is up now' : '', is?.said || '', is?.word, foe && aim === c.id ? 'aimed at' : '', ...conds].filter(Boolean).join(', ');
  return el('li', {}, el('button', { type: 'button', 'aria-label': said, 'aria-expanded': String(open), 'data-keep': `room:${c.id}`, onClick,
    class: `room-one${up ? ' is-up' : ''}${mine ? ' is-me' : ''}${foe ? ' is-foe' : ''}${is && is.part <= 0 ? ' is-down' : ''}${foe && aim === c.id ? ' is-aim' : ''}${pop?.bad ? ' is-struck' : ''}` },
  el('span', { class: 'room-face' }, face(c)), el('span', { class: 'room-name' }, mine ? 'You \u203a' : shortName(name)), bar, is ? el('span', { class: 'room-word' }, is.word) : null,
  conds.length ? el('span', { class: 'room-conds' }, conds.slice(0, 3).map((x) => conditionArt(x) || el('span', {}, String(x).charAt(0)))) : null,
  pop ? el('span', { class: `room-pop${pop.bad ? '' : ' is-good'}`, 'aria-hidden': 'true' }, pop.short) : null));
}

/** The hero in hand: a press on them opens what is on them. */
const isHeld = (c) => isMine(c) && c.characterId === getState().characterId;

/** A fight: whoever stands against the party on the left, the party on the right. */
function fightScene(fight, list, up, asks, on, openYou, redraw) {
  const press = (c) => () => {
    if (isHeld(c)) { openYou(); return; }
    if (c.side === 'enemy' && c.id !== aim) { aim = c.id; picked = c.id; } else picked = picked === c.id ? null : c.id;
    redraw();
  };
  const token = (c) => figure(c, { up: c === up, mine: isHeld(c), foe: c.side === 'enemy', conds: [...(c.conditions || []), ...(isHeld(c) ? on : [])], is: shape(c), name: c.name, open: picked === c.id, onClick: press(c) });
  const foes = list.filter((c) => c.side === 'enemy');
  const party = list.filter((c) => c.side !== 'enemy');
  const box = el('div', { class: 'scene' }, backdrop(fight.where, currentRegion(liveCampaign())?.terrain));
  arenaNow(fight);
  const arena = onSquares(fight) ? arenaBox(fight, { aim, redraw, onPick: (c) => press(c)(), chip: (c) => chipOf(c, { up: c === up, open: picked === c.id, aimed: aim === c.id, onClick: press(c) }) }) : null;
  if (arena) return el('div', { class: 'scene is-cast is-arena' }, arena, asks || '');
  if (onStage(fight) && !onSquares(fight)) return stageScene(box, fight, list, up, token, asks, redraw);
  // The more of them, the smaller each: a hero's number stays as long as it has the room.
  const crowd = (some) => (some.length > 4 ? ' is-full' : some.length > 2 ? ' is-many' : '');
  box.append(el('ul', { class: `scene-side is-foes${crowd(foes)}`, 'aria-label': 'Foes' }, foes.map(token)), el('ul', { class: `scene-side${crowd(party)}`, 'aria-label': 'Your side' }, party.map(token)));
  // Wide enough for as many as there are: 6 against 4 is not half and half.
  box.style.setProperty('--foes', String(Math.max(1, Math.min(3, Math.ceil(foes.length / 3)))));
  box.style.setProperty('--party', String(Math.max(1, Math.min(3, Math.ceil(party.length / 3)))));
  box.append(asks || '');
  return box;
}

/** Three stand in a place at 360 pixels. With more, whoever is up, aimed at or the player's own stays, and the rest open on a tap. */
const SHOWN = 3;
/** The stage: their back, their front, your front and your back, each drawn where their feet are. */
function stageScene(box, fight, list, up, token, asks, redraw) {
  box.classList.add('is-stage');
  if (wide && !placesOf(fight, list).some(([place, , here]) => place === wide && here.length > SHOWN)) wide = null;
  for (const [place, name, here] of placesOf(fight, list)) {
    const first = (c) => (c === up ? 0 : c.id === aim || isHeld(c) ? 1 : isMine(c) ? 2 : shape(c).part <= 0 ? 4 : 3);
    const sorted = here.slice().sort((a, b) => first(a) - first(b));
    const open = wide === place;
    const shown = open || sorted.length <= SHOWN ? sorted : sorted.slice(0, SHOWN - 1);
    const rest = sorted.length - shown.length;
    box.append(el('div', { class: `stage-place is-${place}${open ? ' is-open' : ''}${sorted.length > SHOWN ? ' is-crowd' : ''}`, role: 'group', 'aria-label': name },
      el('small', { class: 'stage-name', 'aria-hidden': 'true' }, name),
      el('ul', {}, shown.map(token), rest || open ? el('li', {}, el('button', { type: 'button', class: 'stage-more', 'data-keep': `stage-more:${place}`, 'aria-expanded': String(open),
        'aria-label': open ? `Show fewer in ${name.toLowerCase()}` : `${rest} more in ${name.toLowerCase()}: ${sorted.slice(shown.length).map((c) => c.name).join(', ')}`,
        onClick: () => { wide = open ? null : place; redraw(); } }, open ? 'Fewer' : `+${rest}`)) : null)));
  }
  box.append(asks || '');
  return box;
}

/** No fight: the place, and who is on the road together. */
function campScene(heroes, asks, on, openYou) {
  // The map the DM shows takes the place of the camp. What the table asks of this player still lies on it.
  const shown = castScene();
  if (shown) return el('div', { class: 'scene is-cast' }, shown, asks || '');
  const world = worldNow();
  const box = el('div', { class: 'scene is-camp' }, backdrop(null, world?.terrain));
  box.append(el('ul', { class: 'scene-party', 'aria-label': 'The party' }, heroes.map((h) => {
    const mine = h.id === getState().characterId;
    const hp = h.hp || {};
    const is = Number.isFinite(hp.current) && hp.max > 0 ? shape({ hp: hp.current, hpMax: hp.max }) : null;
    return figure({ id: h.id, kind: 'pc', characterId: h.id, name: h.name || 'Unnamed' }, { mine, conds: mine ? on : h.conditions || [], is, name: h.name || 'Unnamed', open: false,
      onClick: () => { if (mine) openYou(); else go('table'); } });
  })), asks || '');
  return box;
}

/* ---------- the line of words ---------- */

/** "14 + 7 = 21". The faces that count, what is added, and the total. */
function sumOf(r) {
  const used = r.faces.filter((f) => f.used).map((f) => f.v);
  // Eight dice are no sum anybody adds up again.
  if (!used.length || used.length > 4 || !Number.isFinite(r.total)) return '';
  const rest = r.total - used.reduce((a, b) => a + b, 0);
  return `${used.join(' + ')}${rest ? ` ${rest < 0 ? '-' : '+'} ${Math.abs(rest)}` : ''} = ${r.total}`;
}
const rollLine = (r) => [el('strong', {}, `${r.label}: `), sumOf(r) || String(r.total), r.verdict ? `, ${r.verdict.passed ? 'made it' : 'failed'}` : '', r.crit ? '. A critical!' : r.fumble ? '. A 1.' : '', r.extra ? `. ${r.extra}` : '', '.'];
const allRolls = () => liveSheet('Your rolls', () => el('ul', { class: 'f-rows' }, rollHistory().slice().reverse().map((r) => el('li', {}, el('div', { class: 'f-row' },
  el('span', { class: 'f-row-words' }, el('strong', {}, r.label), el('small', {}, [sumOf(r), r.why, r.extra].filter(Boolean).join('. '))), el('span', { class: 'f-row-side' }, String(r.total)))))));

/** What a press on one of them says. */
function closer(c, fight, list) {
  const is = shape(c);
  const me = fight && onStage(fight) ? list.find(isHeld) : null;
  const where = fight && onStage(fight) ? [me ? feetWords(me, c, fight) : '', closeWords(c, list), me ? betweenWords(me, c, list) : ''].filter(Boolean).join(' ') : '';
  const conds = c.conditions || [];
  const against = againstWords(conds);
  return el('p', { class: 'room-closer', role: 'status' }, el('strong', {}, c.name), `: ${is.said ? `${is.said.toLowerCase()}, ` : ''}${is.word}${is.said ? ' hit points' : ''}. `,
    // Sent only when the DM shows it.
    c.side === 'enemy' && Number.isFinite(c.ac) ? `Armor Class ${c.ac}. ` : '',
    where ? `${where} ` : '', conds.length ? `${conds.join(', ')}. ` : '', against ? `${against} ` : '', c.concentrating ? `Concentrating on ${c.concentrating}.` : '');
}

/** The one thing worth a line now. */
function words({ d, fight, list, watching }) {
  // Whom this player pressed is what they ask about; a hit still stands on whoever took it.
  const one = list.find((c) => c.id === picked);
  if (one) return closer(one, fight, list);
  const hit = landed.at(-1);
  if (hit) return el('p', { role: 'status', class: 'say-hit' }, el('strong', {}, hit.words));
  const tell = list.find((c) => c.tell);
  if (tell) return el('p', { class: 'room-tell' }, el('strong', {}, `${tell.name}: `), tell.tell);
  if (watching) return el('p', { class: 'room-watch' }, 'You are watching this one. The DM can bring your hero in at any time.');
  const last = rollHistory().at(-1);
  if (d?.hp.current === 0 && d.hp.max > 0) return el('p', {}, el('strong', {}, 'You are down. '), 'Healing brings you back.');
  if (last && last !== before) return el('p', { class: 'say-roll' }, rollLine(last));
  const note = d?.condition.lines[0];
  if (note) return el('p', { class: 'condition-note is-bad' }, el('strong', {}, `${note.name}: `), note.text);
  // What the table counts, where it moves a number of theirs, and why they are slower or weaker than their sheet was.
  const [weighs] = d ? [...countNotes(d.id), ...[...lowerWords(getState().character?.effects), ...d.slowed.filter((x) => x.rule).map(slowedSays)].map((x) => el('p', { class: 'hero-note is-bad' }, x))] : [];
  if (weighs) return weighs;
  return el('p', {}, fight ? 'Tap somebody to see how they are. Tap a foe to aim at it.' : 'Tap a command to see what it will do. Nothing is spent until you tap again.');
}

/* ---------- the sheets ---------- */

function changeSheet({ redraw }) {
  return liveSheet('Change the next roll', () => {
    const bar = rollModeBar();
    // The panel under this sheet says another chance now.
    bar.addEventListener('click', () => redraw());
    return [bar, extrasBar(getState().derived, redraw) || el('p', { class: 'fine' }, 'Nothing else changes a roll of yours now.')];
  }, 'Done');
}

/** The hero: what is on them, and what it means. */
const youSheet = ({ focusLine, effectsPanel, keptFailures, conditionsFold, inspire, houseRulesLine, countsPanel }) => liveSheet('You', () => {
  const { character, derived: d } = getState();
  const { speeds, spellcasting } = d;
  const fold = conditionsFold(d);
  return [el('p', { class: 'you-numbers' }, [`Armor Class ${d.ac}`, speeds?.walk ? `Speed ${speeds.walk}` : '', spellcasting?.saveDc ? `Spell save DC ${spellcasting.saveDc}` : ''].filter(Boolean).join(', ')),
    ...[...lowerWords(character.effects), ...d.slowed.filter((x) => x.rule).map(slowedSays)].map((x) => el('p', { class: 'hero-note is-bad' }, x)),
    d.concentration || character.concentrationLast ? focusLine(d) : null,
    ...d.condition.lines.map(({ name, text }) => el('p', { class: 'hero-note is-bad condition-note' }, el('strong', {}, `${name}: `), text)),
    effectsPanel(), keptFailures(d), countsPanel(character.id),
    el('button', { type: 'button', class: 'act ghost', 'data-keep': 'inspire', onClick: () => inspire(!character.inspiration) }, art('rolls', 'inspiration', 32), character.inspiration ? 'Use Inspiration' : 'Gain Inspiration'),
    fold, ...houseRulesLine()];
});

const fightSheet = (redraw) => liveSheet('The fight', () => {
  const now = liveRecord();
  return [fightPanel(redraw), el('h4', { class: 'sub-head' }, 'Dice at the table'), dicePanel(), doneStrip(now?.round || 0, now?.fightId)];
});

/* ---------- the rows ---------- */

function turnRow(fight, list, up, redraw) {
  const mine = isMyTurn();
  const next = nextUp(fight);
  const at = list.indexOf(up);
  // The banner buzzes and sounds at the moment the turn comes, so it is asked for in every drawing.
  const banner = turnBanner();
  const many = list.filter(isMine).length > 1;
  const strip = el('ol', { class: 'room-order', 'aria-label': 'Turn order, from whoever is up' }, list.map((_, i) => list[(at + i) % list.length]).filter((c) => !(shape(c).part <= 0 && c.side === 'enemy')).slice(0, banner ? 5 : 4)
    .map((c, i) => el('li', { class: `order-one${i ? '' : ' is-up'}${c.side === 'enemy' ? ' is-foe' : ''}${isMine(c) ? ' is-me' : ''}` }, face(c), el('span', { class: 'vh' }, c.name))));
  return [el('button', { type: 'button', class: 'f-round', 'aria-haspopup': 'dialog', 'data-keep': 'room:fight', onClick: () => fightSheet(redraw) }, `Round ${fight.round || 1}`),
    banner && !many ? banner : el('strong', { class: banner ? 'your-turn' : `room-up${next && isMine(next) ? ' on-deck' : ''}`, role: 'status' }, banner ? `${up.name}: your turn!` : next && isMine(next) ? (many ? `${next.name} is next` : 'You are next') : `${up?.name || 'Somebody'} is up`),
    mine ? null : el('span', { class: 'vh' }, `${up?.name} is up`), strip];
}

function worldRow() {
  const world = worldNow();
  if (!world) return [el('h2', { class: 'f-title' }, 'Now'), el('small', {}, session.isOpen() ? '' : 'On your own')];
  return [el('button', { type: 'button', class: 'f-world', 'data-keep': 'now:world', 'aria-haspopup': 'dialog', onClick: () => liveSheet('The world', () => worldStrip()) },
    el('small', {}, world.day), ' ', el('strong', {}, world.place), ' ', el('small', {}, world.sky))];
}

/** What the table wants of this player, to be answered on the scene. */
function wants({ d, character, fight, redraw, grantPanel, focusLine, effectsPanel, due }) {
  const all = fightAsks(redraw);
  const asks = all.filter((n) => n.matches('.save-ask'));
  const said = all.filter((n) => n.matches('.save-said'));
  const up = fight?.combatants?.[fight.turn || 0];
  const other = isMyTurn() && up.characterId !== getState().characterId ? up : null;
  if (other) asks.push(el('div', { class: 'panel accent' }, el('h3', {}, `It is ${other.name}'s turn`), el('button', { type: 'button', class: 'act', onClick: () => selectCharacter(other.characterId) }, `Play ${other.name}`)));
  // How the last spell ended waits for an answer too: it was extended, or they still have it.
  if (d && (due(character) || (!d.concentration && character.concentrationLast))) asks.push(el('div', { class: 'panel accent' }, focusLine(d)));
  if (character?.toGive?.length) asks.push(effectsPanel());
  const grant = character && grantPanel(character);
  if (grant) asks.push(grant);
  const talk = talkDoor(redraw);
  if (talk) asks.push(talk);
  return { asks, said, other };
}

const FEW = (n) => (n === 1 ? 'One thing waits on you.' : `${n} things wait on you.`);

/** Called by the sheet for every drawing on a phone, for Now and for a fight that runs. */
export function phone(parts) {
  const { character, redraw, which } = parts;
  // The hero in hand may be somebody else's, for a seat that has none. Nobody plays that one here.
  const d = parts.d && session.mayEdit(character) ? parts.d : null;
  const fight = liveRecord()?.started && fightIsOn() ? fightAsItIs() : null;
  if (fight) remember(liveRecord());
  if (of !== (fight?.fightId || null)) { of = fight?.fightId || null; picked = null; aim = null; wide = null; tab = 'act'; was = new Map(); landed = []; before = fight ? rollHistory().at(-1) : null; unready(); }
  const list = fight?.combatants || [];
  const up = list[Math.min(fight?.turn || 0, Math.max(0, list.length - 1))];
  compare(list, redraw);
  const foes = list.filter((c) => c.side === 'enemy' && shape(c).part > 0);
  if (!foes.some((c) => c.id === aim)) aim = foes.length === 1 ? foes[0].id : null;
  const target = foes.find((c) => c.id === aim) || null;
  // On the stage the next attack says whom it is for, and the DM's page walks the hero there.
  setAim(fight, target?.id, foes, (id) => { aim = id; picked = id; redraw(); });
  const watching = Boolean(fight) && !list.some(isMine);
  const playing = Boolean(d && d.hp.max > 0);
  const dying = playing && d.hp.current === 0;
  const mine = isMyTurn() && up?.characterId === getState().characterId;

  const { asks, said, other } = wants({ ...parts, d, fight });
  const over = asks.length ? scroller(`${which}:asks`, { class: 'frame-asks', role: 'group', 'aria-label': 'What the table wants of you' }, asks) : null;
  // A talk has the screen until the player leaves it. With a hero who is down it starts as the line (sceneside.js).
  const talk = talkScreen(redraw, { asks: over, back: isMyTurn() ? 'Your turn!' : fight ? 'Fight' : 'Now' });
  if (talk) {
    if (fight) turnBanner();
    queueMicrotask(lookAgain);
    return talk;
  }
  const on = playing ? onThem(character, d) : [];
  const openYou = () => youSheet(parts);

  // The numbers of the hero in hand come first; the others are as the table has them.
  const party = (session.isOpen() ? getState().characters || [] : []).filter((h) => h.id !== character?.id);
  const heroes = character ? [{ ...character, hp: d?.hp || character.hp }, ...party].slice(0, 6) : party.slice(0, 6);
  const scene = () => (fight ? fightScene(fight, list, up, over, on.filter((x) => !(d?.conditions || []).includes(x)), openYou, redraw) : campScene(heroes, over, on, openYou));

  const top = fight ? turnRow(fight, list, up, redraw) : worldRow();
  const row = tabs({ items: TABS.map(([id, label]) => ({ id, label })), active: tab, onSelect: (id) => { tab = id; unready(); redraw(); } });
  row.classList.add('f-tabs');
  const change = () => changeSheet(parts);
  const mode = armed();
  const changing = playing ? el('button', { type: 'button', class: `f-link${mode ? ' is-armed' : ''}`, 'data-keep': 'now:change', onClick: change }, mode ? (mode === 'adv' ? 'Advantage' : 'Disadvantage') : 'Change') : null;
  const rolls = !fight && rollHistory().length ? el('button', { type: 'button', class: 'f-link', 'data-keep': 'now:rolls', onClick: allRolls }, 'All rolls') : null;

  let foot = null;
  if (mine && playing) {
    foot = [el('button', { type: 'button', class: 'act end-turn', 'data-keep': 'end-turn', 'data-press': `end|${character?.id}|${fight?.id}|${fight?.startedAt}|${fight?.round}|${fight?.turn}`, onClick: parts.endTurn }, 'End turn'), leftPanel(fight, redraw)];
  } else if (fight) foot = betweenTurns(fight, redraw);
  else if (playing && !dying) {
    foot = [el('button', { type: 'button', class: 'act ghost', 'data-keep': 'now:check', onClick: () => { tab = 'checks'; unready(); redraw(); } }, icon('die', 20), 'A check'),
      el('button', { type: 'button', class: 'act ghost', 'data-keep': 'now:rest', 'aria-haspopup': 'dialog', onClick: () => restSheet(parts.restButtons) }, icon('moon', 20), 'Rest')];
  }

  const ready = fight && playing && !dying ? readyPart(fight, { does: parts.does, mine, redraw }) : null;
  const waits = ready?.classList.contains('ready-row') ? ready : null;
  if (waits) said.unshift(waits);
  const label = fight ? 'The fight' : 'Now';
  const rows = { label, top, foot, scroll: false };
  let box;
  if (!playing || dying || watching || other) {
    box = frame('play', { ...rows, look: scene(), say: [...said, words({ d, fight, list, watching }), dying ? changing : null], act: dying ? el('div', { class: 'room-dying' }, parts.deathPanel(d)) : null });
  } else if (tab !== 'act') {
    const body = tab === 'powers' ? scroller('play:powers', { class: 'f-pad' }, parts.powers(d))
      : tab === 'items' ? scroller('play:items', { class: 'f-pad' }, itemsPanel(d, redraw) || el('p', { class: 'fine' }, 'Nothing in the pack that is used up or used from a charge.'))
        : el('div', { class: 'f-board' }, checksBoard('play', d, parts.does, redraw));
    // What is asked is asked on every tab.
    box = frame('play', { ...rows, look: el('div', { class: 'f-under' }, over || '', body), say: said, look2: row });
  } else {
    const { say, act } = commandRows({ d, does: { ...parts.does, done: (c) => { if (fight && ['action', 'bonus'].includes(c.time) && !(c.kind === 'attack' && d.attacksPerAction > 1)) { useUp(fight, getState().characterId, c.time); redraw(); } } },
      pins: character.pins, fight, at: target && { id: target.id, name: target.name }, foes: foes.length, used: usedNow(fight, character.id), redraw, change });
    box = frame('play', { ...rows, look: scene(), act, look2: say ? null : row,
      say: say || [waits, asks.length > 1 ? el('p', {}, el('strong', {}, FEW(asks.length))) : waits ? null : said[0] || words({ d, fight, list, watching }), rolls, changing, waits ? null : ready] });
  }
  box.classList.add('room');
  box.classList.toggle('is-mine', isMyTurn());
  box.classList.toggle('is-watching', watching);
  box.classList.toggle('is-ready', isReady());
  queueMicrotask(() => { sheetToo(); lookAgain(); });
  return box;
}
