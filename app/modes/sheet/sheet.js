/**
 * The hero, on three screens: Now, Hero and Pack. They share one module since
 * they share every roll, and only one of them is on the page at a time.
 *
 * Everything clickable rolls, and every roll logs. That is the point: the
 * Chronicle is only rich because the sheet is honest about what happened.
 */

import { conditionLinks, spellLink } from '../../ui/spell-links.js';
import { cap, getState, el, inWords, listsHere, NEW_KINDS, notHere, notHereLine, sign, sources, md, toast, keeping, watch, whenTyped } from '../../core/store.js';
import * as sfx from '../../core/sfx.js';
import { log, logAfter, newFeatures, getContext } from '../../core/events.js';
import { carry } from '../shop/stock.js';
import { askMade, byName, entriesNamed, smithy, unmade } from '../shop/magic.js';
import { aboutItem } from '../shop/describe.js';
import { fmt, makesIt, roll, rollOwn } from '../../core/dice.js';
import {
  shortRest as engineShortRest, longRest as engineLongRest, nightDice, OUTLASTS_A_NIGHT,
  useSlot as engineUseSlot, pickSlot, pactLeft, useRecovery,
  keeps, suggestHitDice, gainTemp, setExhaustion, conditionEnds, savesDue,
} from '../../core/engine.js';
import * as acts from '../../core/heroacts.js';
import { noteOf } from '../../core/featurecards.js';
import { readRolls, slowedSays, tiltWords } from '../../core/tilts.js';
import { bringing, lowerWords } from '../../core/given.js';
import {
  ABILITIES, ABILITY_NAMES, columnsOf, fromCopper, CONDITIONS, isExhaustion, leapSays, subclassAt, ofClass,
} from '../../core/rules2024.js';
import { compendiumWithCustom, db } from '../../core/db.js';
import { buildMetric } from '../../core/chartdata.js';
import { derive, otherSpeeds, setChoice } from '../../core/derive.js';
import { chanceWords, checkChance } from '../../core/fight.js';
import { canAttune, countedWords, needsAttunement } from '../../core/items.js';
import { isVeiled, UNSAID } from '../../core/veil.js';
import { byFace, isOn, settingsOf, shownRules } from '../../core/tablerules.js';
import { craftsOf, skillLines, title as titled, toolFacts } from '../../core/feats.js';
import { saveCharacter, saveWorked, go } from '../../app.js';
import * as session from '../../core/session.js';
import { castScene } from '../../ui/cast-live.js';
import { tradesOf } from '../../ui/trade.js';
import { actionSheet, tabs, askSheet } from '../../ui/kit.js';
import { countNotes, countsPanel } from '../../ui/counts.js';
import { abilityShape, bars, draw as chart, flask, gems } from '../../ui/charts/index.js';
import { CLASSES, classOf, crest, otherClasses } from '../../ui/classes.js';
import { art, conditionArt, itemArt, scene } from '../../ui/art.js';
import { castNeeds } from '../../ui/forecast.js';
import { cardModel, pushRollCard } from '../../ui/components/rollcard.js';
import { oneAtATime, secondTap } from '../../ui/taps.js';
import { armed, onArmed, rollModeBar, takeRollMode } from './rollmode.js';
import { giveSlotBack } from '../../core/casting.js';
import { damageStep } from '../../ui/damage-step.js';
import { openTray } from '../../ui/dice-tray.js';
import { hitFirst, holdBlow } from '../../core/twostep.js';
import { gearLack } from '../../core/materials.js';
import { tonguesPart } from '../../ui/tongues.js';
import { paidFirst, pointChoices, pointsLack, pointsOf, pointWords } from '../../core/spellcast.js';
import { forgetTry } from './agree.js';
import { handsButton } from './heal.js';
import { castSpell, fontButton, holdSpell, otherTime, ritualButton } from './cast.js';
import { isPhone } from '../../ui/layers.js';
import { heroPhone } from './phone.js';
import { addedDice, deathAfterAll, extrasBar, hasMind, rollPayload, secondTry, smiteAfter, stand, swing } from './extras.js';
import { useRow } from './use.js';
import { grownLines, wearWords, wearRow } from './marks.js';
import { makeButton, makingPanel } from './craft.js';
import { safeRollPayload } from '../../ui/components/dicerail.js';
import * as live from '../../core/live.js';
import {
  LIVE_KINDS, refreshLive, refreshFeeds, railPanels, isMyTurn, liveRecord, fightWantsYou,
} from '../../ui/components/liveside.js';

export const title = 'Hero';

const SCREENS = ['now', 'sheet', 'pack', 'fight'];
let screen = 'sheet';
let room = null;            // who lays the parts out, in the encounter room (modes/fight/room.js)
let small = null;           // and on a phone, for that room and for Now (modes/fight/phone.js)

let container = null;
let unsubscribe = null;
// Which part of the Hero is open: Numbers (overview), Spells or Features. A trip to
// another screen does not lose the place, and a reload starts at Numbers.
let tab = 'overview';

/** Roll what the hero's own numbers say, with the armed mode. */
const rollNow = (own) => rollOwn(own, takeRollMode());

/**
 * One roll, three audiences: the card for this screen, the journal line for
 * the Chronicle, and a `roll` event for the shared dice rail - allow-listed,
 * because the event stream reaches every seat at the table. `settle` puts
 * right what hung on the total when a die is added to it, see offerDice().
 *
 * `more` is for this screen alone, and for secondTry(): the `dc` this player
 * knows, whose `floor` lifted the die, and what a death save does by itself
 * (`death`). None of it goes into an event. `hero` made the roll: another may
 * have been picked up since.
 */
function tellTable(kind, label, r, extra = null, why = null, because = [], settle = undefined, { dc = null, floor = null, death = null, hero = getState().characterId } = {}) {
  const as = death ? 'death' : kind;
  const said = { label, extra, why: [why, because.join(', ')].filter(Boolean).join(' · ') || null, kind: as, dc: death ? null : dc, floor,
    byFace: byFace(getState().tableRules, as) };
  const card = showCard(cardModel({ ...said, roll: r }), hero);
  secondTry({ card, hero, kind, label, roll: r, settle, dc, floor, said, ...death }, draw);
  log('roll', rollPayload(kind, label, r, as), { characterId: hero });
  return card;
}

function showCard(model, hero = getState().characterId) {
  const card = pushRollCard(model);
  const seat = session.colourOf(hero);
  if (!seat) return card;
  card.dataset.colour = seat;
  // A crit's gold border outranks identity - the moment beats the seat.
  if (!model.crit && !model.fumble) card.style.borderLeftColor = seat;
  return card;
}

/**
 * Where a modifier came from, in words.
 *
 * "+7" tells a player nothing they can check. "+7 = +3 DEX +2 prof x2"
 * tells them what to argue with when the DM says a different number, and
 * it costs no taps - which matters on a phone, where a tooltip is not a
 * thing and an extra tap mid-fight is an extra tap mid-fight.
 */
function breakdown(parts) {
  const bits = parts.filter((p) => p && p.n).map((p) => `${sign(p.n)} ${p.what}`);
  return bits.length > 1 ? bits.join(' ') : '';
}

let drawn = null;           // the last root render() finished drawing
let redrawRail = null;      // renews the side panels and leaves the hero alone

export const render = (root) => renderAs(root, 'sheet', null, heroPhone);

/** Is one of the three still on the page? */
const shown = () => SCREENS.includes(container?.dataset.rendered);

export async function renderAs(root, which, own = null, onPhone = null) {
  screen = which;
  room = own;
  small = onPhone;
  container = root;
  // The sheet is up already, and the hero in hand may be newer than it. The
  // side panels are read below, and a mark or a wound does not wait for them.
  if (drawn?.isConnected) { draw(); drawn = root; }
  // They come from another screen. An ability allowed for one check was for that moment.
  else instead = '';

  // Redraw when the DM moves the fight on. Drop the previous listener
  // first: this mode is re-rendered on every mode switch, and stacking
  // them paints this screen over whatever replaced it.
  //
  // Before the first read, not after the drawing. The last listener may have
  // let go already, and what changed while this one read was then told to
  // nobody: a save that was asked never came, and one that was settled stayed.
  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe(LIVE_KINDS, async (news) => {
    if (!shown()) {
      unsubscribe?.(); unsubscribe = null; return;
    }
    if (live.onlyEvents(news)) { refreshFeeds(container); countRests(); return; }
    await refreshLive(news).catch(() => {});
    // The Hero of a phone has nothing on it of what somebody else's hero is at.
    if (screen === 'sheet' && small && isPhone() && !news?.gap && news?.changes?.length
      && news.changes.every((c) => c.kind === 'events' || (c.kind === 'characters' && c.id && c.id !== getState().characterId))) return;
    // Only the side panels: the hero's own numbers move when the hero or the
    // table does, and the shell renders this screen again for both (app.js).
    // A render still on its way will draw this, and put back what was typed.
    // Drawing first showed the box at its starting 5 for a moment, and a tap
    // in that moment took 5 damage instead of the number typed.
    if (container === drawn) { (redrawRail || draw)(); if (redrawRail) countDown(); }
  });

  // The rail needs the table before it can draw it. Solo play skips the
  // fetch entirely - there is nothing to ask the server about.
  if (session.isOpen() && !session.isDm()) {
    await refreshLive().catch(() => { /* the rail simply stays empty */ });
    // A newer render took over while this one read. Carrying on marked the
    // wrong root as drawn, and the side panels then never moved again.
    if (container !== root) return;
  }
  await readOwnSpells();
  if (container !== root) return;
  draw();
  drawn = root;
}

/** The rules' spells with this table's own behind them, once a hero needs one. */
let allSpells = null;

/**
 * The spells of this hero: {byId, byName, lost}. A name two spells share is the
 * rules' own, and `lost` is what is written in the book and is nowhere to be found.
 */
function spellsOf({ spellcasting: sc }, list = allSpells || getState().compendium?.spells || []) {
  const byId = new Map(list.map((s) => [s.id, s]));
  const byName = new Map([...list].reverse().map((s) => [s.name, s]));
  return { byId, byName, lost: [...sc.known, ...sc.prepared].filter((id) => !byId.has(id)),
    missing: sc.alwaysPrepared.some((s) => !byName.has(s.name)) };
}

/** Homebrew spells are asked for only when the rules do not know one: most heroes wait for nothing. */
async function readOwnSpells() {
  const { derived } = getState();
  if (!derived?.spellcasting) { allSpells = null; return; }
  const { lost, missing } = spellsOf(derived, getState().compendium?.spells || []);
  // The old list stands until the new one is here: a draw in between would
  // say that a spell of this table's own is not found.
  allSpells = lost.length || missing ? await compendiumWithCustom('spells') : null;
}

/**
 * The hero, and beside them the table they are played at.
 *
 * On a wide screen the live table stands beside all three. On a phone only Now
 * has it, above the rest, and the other two are the hero alone (.hero-only in
 * design.css): the mark in the menu says when Now is wanted.
 */
function draw() { if (shown()) keeping(container, paint); }

function paint() {
  const { character, derived } = getState();
  container.innerHTML = '';
  redrawRail = null;
  effectsAt = null;
  // Who only watches has the fight all the same.
  const parts = { d: character && derived, character, redraw: draw, actBar, spendPanel, hpFlask, deathPanel, focusLine, effectsPanel, keptFailures, conditionsFold, checkParts, inspire, restButtons, houseRulesLine, countsPanel };
  if (small && isPhone() && (room ? liveRecord()?.started : character && derived)) {
    // The hero in hand may be somebody else's, for a seat that has none. Nobody plays that one here.
    if (parts.d && !session.mayEdit(character)) parts.d = null;
    container.append(small({ ...parts, which: screen, endTurn, grantPanel, powers: spendPanel, due: (c) => savesDue(c).length > 0, does: hands, ...more() }));
    redrawRail = draw;
    return;
  }
  if (room) {
    container.append(room({ ...parts, does: hands }));
    redrawRail = draw;
    return;
  }
  if (!character || !derived) {
    container.append(castPanel(), el('div', { class: 'empty' }, scene('empty', 'no-hero'),
      'No character selected. Build one first.'));
    container.append(el('div', { class: 'btnrow' },
      el('button', { class: 'act', onClick: () => go('build') }, 'Go to Build')));
    return;
  }

  const cockpit = el('div', { class: screen === 'now' ? 'cockpit is-now' : 'cockpit hero-only' });
  const main = el('div', { class: 'cockpit-main' });
  const rail = el('div', { class: 'cockpit-rail' });
  cockpit.append(main, rail);
  container.append(cockpit);

  main.append(...missingLines(character, derived));

  const playing = session.isOpen() && !session.isDm();
  // Beside the sheet there is a column, and out of a fight it is empty.
  const roomy = !playing && window.matchMedia('(min-width: 981px)').matches;
  // Armed is armed wherever you are: advantage nobody can see is a wrong roll.
  // So is a save that is due.
  const due = () => (savesDue(character).length ? focusLine(derived) : '');

  if (screen === 'now') paintNow(main, character, derived);
  else if (screen === 'pack') {
    if (armed()) main.append(rollModeBar());
    main.append(due(), inventoryPanel(derived));
  } else {
    main.append(tabs({
      items: [{ id: 'overview', label: 'Numbers' }, { id: 'spells', label: 'Spells' }, { id: 'features', label: 'Features' }],
      active: tab,
      onSelect: (id) => { tab = id; draw(); },
    }));
    if (tab !== 'overview') main.append(armed() ? rollModeBar() : '', due());
    if (tab === 'overview') paintNumbers(main, character, derived);
    else if (tab === 'spells') paintSpells(main, derived);
    else main.append(...[kitPanel(derived), readinessPanel(derived), remindPanel(derived), madeChoicesPanel(derived), featuresPanel(derived)].filter(Boolean));
  }

  // The rail. Which panels exist is railPanels' business - it omits the
  // table ones when there is no table, so solo play gets the rail for its
  // own roll history rather than nothing. It returns an empty list when it
  // has nothing to say, and an empty rail is a zero-height grid column.
  // The act bar is built HERE because attacks and spells are the sheet's
  // business, and placed by railPanels because where it sits relative to the
  // fight is the rail's. liveside.js must not import this module - it is
  // imported BY it, and a cycle between them is how a rail ends up rendering
  // a half-initialised sheet.
  const fillRail = () => {
    rail.replaceChildren(...railPanels(draw, { act: actBar, now: screen === 'now', does: hands }));
    if (roomy && screen !== 'pack') rail.append(tonightFold(getState().derived, true));
    // While the turn is yours, or the DM waits for your save.
    cockpit.classList.toggle('turn-first', session.isOpen() && !session.isDm() && fightWantsYou());
  };
  fillRail();
  redrawRail = () => {
    // What you can do on Now changes with the turn, and that stands in the middle.
    if (screen === 'now') draw(); else keeping(rail, fillRail);
  };
}

/** What this screen does not have of the hero is not counted, and not written down. */
function missingLines(character, derived) {
  const gone = notHere(character, listsHere(), getState().homebrew);
  return [gone.length ? el('p', { class: 'panel said not-here' },
    `${notHereLine(gone)} Hit points are left as they were until ${gone.length > 1 ? 'they are' : 'it is'}.`) : null,
  derived.missing ? el('p', { class: 'panel said not-here' }, `${inWords(derived.missing.map((m) => `${m.from} (${m.word})`))} ${derived.missing.length > 1 ? 'name numbers' : 'names a number'} that the class does not have any more, so what rests on ${
    derived.missing.length > 1 ? 'them' : 'it'} is not counted. The DM can put it right under Homebrew.`) : null].filter(Boolean);
}

/** A waiting grant is the one word of the DM that a player must not miss. */
function grantPanel(character) {
  const upTo = session.isOpen() && !session.isDm() ? session.myGrant(character.id) : null;
  return upTo === null ? '' : el('div', { class: 'panel accent rivets' }, el('span', { class: 'lvl accent' }, 'Level up'),
    el('p', { class: 'said' }, `The DM has granted a level-up - you can reach level ${upTo}.`),
    el('button', { class: 'act', onClick: () => go('build') }, 'To the forge'));
}

/** Failures the table keeps on a hero who is up again. Nothing where it does not, or while there are none. */
function keptFailures(d) {
  const kept = d.hp.current > 0 && d.deathSaves?.keep && keeps(settingsOf(getState().tableRules, 'dying')) ? d.deathSaves.failures : 0;
  return kept ? el('p', { class: 'hero-note is-bad' },
    `${kept} failed death save${kept === 1 ? '' : 's'} still count${kept === 1 ? 's' : ''}, until a ${d.deathSaves.keep} rest.`) : '';
}

/** The two rests, as many of the short one as the table allows, and what is left of them. */
function restButtons(heroId, look = 'act ghost') {
  const short = el('button', { type: 'button', class: look, onClick: () => rest('short') }, 'Short rest');
  const most = restRule()?.shortRests || 0;
  countRests = () => {};
  return [short, el('button', { type: 'button', class: look, onClick: () => rest('long') }, 'Long rest'), most ? restsLeft(heroId, most, short) : null];
}

/** The map the DM shows, while one is shown. Also for who has no hero yet. */
function castPanel() {
  const map = screen === 'now' ? castScene() : null;
  return map ? el('div', { class: 'cast-panel' }, map) : '';
}
watch('cast', () => { if (screen === 'now' && drawn && drawn === container) draw(); });

/** Your turn and the fight are in the rail. This is the rest: what a hero can do now, and what is on them. */
function paintNow(main, character, d) {
  const fighting = session.isOpen() && !session.isDm() && Boolean(liveRecord()?.combatants?.length);
  if (fighting && liveRecord().started) main.append(el('button', { type: 'button', class: 'act to-room', onClick: () => go('fight') }, 'To the encounter room'));
  main.append(castPanel());
  main.append(grantPanel(character));
  if (d.hp.max > 0) main.append(el('div', { class: 'panel rivets hero-hp is-now' }, hpFlask(d), ...lowered()));
  if (d.hp.current === 0 && d.hp.max > 0) main.append(el('div', { class: 'panel rivets' }, deathPanel(d)));
  main.append(effectsPanel(), keptFailures(d), ...countNotes(character.id));
  if (d.concentration || character.concentrationLast) main.append(focusLine(d));
  for (const { name, text } of d.condition.lines) main.append(el('p', { class: 'hero-note is-bad condition-note' }, el('strong', {}, `${name}: `), text));
  main.append(rollModeBar());
  if (!(fighting && isMyTurn())) main.append(actBar({ mine: false }) || '');
  main.append(spendPanel(d));
  const quiet = el('div', { class: 'panel rivets quiet' }, conditionsFold(d));
  if (!fighting) {
    const [short, long, left] = restButtons(character.id);
    quiet.append(el('div', { class: 'eyebrow' }, 'A quiet moment'), el('div', { class: 'btnrow' }, short, long,
      el('button', { type: 'button', class: 'act ghost', 'data-keep': 'inspire', onClick: () => inspire(!character.inspiration) },
        character.inspiration ? 'Use your Inspiration' : 'Gain Inspiration')), left || '');
  }
  main.append(quiet);
}

function paintNumbers(main, character, d) {
  main.append(grantPanel(character));
  // What is on them comes first. What they hold for others can wait below.
  const laid = effectsPanel();
  const first = character.effects?.some((e) => !e.over);
  main.append(...(first ? [laid, heroPanel(d)] : [heroPanel(d), laid]));
  // What is still to be chosen can wait for a quiet moment, and an attack
  // cannot, so it stands below the attacks with a way down to it.
  const undecided = choicesPanel(d, skillLines(character, d, listsHere().classes));
  if (undecided) {
    undecided.id = 'still-to-choose';
    main.append(el('button', { class: 'act ghost small to-choose', type: 'button',
      onClick: () => undecided.scrollIntoView({ block: 'start' }) }, 'You have choices still to make'));
  }
  main.append(rollModeBar(), el('div', { class: 'play-columns' },
    el('div', {}, abilitiesPanel(d), attacksPanel(d), spendPanel(d), countsPanel(character.id) || ''),
    el('div', {}, skillsPanel(d), defencesPanel(d))), ...subclassPanels());
  if (undecided) main.append(undecided);
  main.append(...houseRulesLine());
  if ((session.isOpen() && !session.isDm()) || !window.matchMedia('(min-width: 981px)').matches) main.append(tonightFold(d));
}

function paintSpells(main, d) {
  // A feat that brings spells brings none until they are picked.
  const asked = choicesPanel({ choices: d.choices.filter((c) => SPELL_PICK.test(c.key)) });
  if (asked) main.append(asked);
  if (d.spellcasting) main.append(spellPanel(d));
  else if (!asked) main.append(el('div', { class: 'empty' }, scene('empty', 'no-spells'), 'No spells here: this hero gets by without them.'));
}

/* ------------------------------------------------------------------ */

/** The way to what the DM plays in another way than the book. Nothing while there is none. */
function houseRulesLine() {
  const n = shownRules(getState().tableRules).length;
  return n ? [el('button', { class: 'act ghost small house-rules', type: 'button',
    onClick: async () => (await import('./houserules.js')).openHouseRules() }, `House rules at this table (${n})`)] : [];
}

/** "Level 5 Fighter, Champion", or every class with its own level. */
function classLine(d) {
  const { classes } = listsHere();
  const list = (d.classes || []).map((entry) => {
    const cls = classes.find(
      (x) => x.id === String(entry.class).toLowerCase());
    const sub = entry.subclass
      ? (cls?.subclasses || []).find((s) => s.id === entry.subclass)?.name
        || (getState().homebrew || []).find((h) => h.id === entry.subclass)?.name
        || entry.subclass
      : null;
    return { level: entry.level || 1, sub, name: cls?.name || cap(entry.class) };
  }).filter((x) => x.name);
  if (list.length < 2) {
    return [`Level ${d.level}`, list[0]?.name].filter(Boolean).join(' ')
      + (list[0]?.sub ? `, ${list[0].sub}` : '');
  }
  return `Level ${d.level}: ${list.map((x) => `${x.name} ${x.level}${x.sub ? ` (${x.sub})` : ''}`).join(', ')}`;
}

const NS = 'http://www.w3.org/2000/svg';
/** A small picture from one path. Decoration: the words are beside it. */
function picture(cls, box, ...paths) {
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', box);
  svg.setAttribute('class', cls);
  svg.setAttribute('aria-hidden', 'true');
  for (const [d, part] of paths) {
    const p = document.createElementNS(NS, 'path');
    p.setAttribute('d', d);
    p.setAttribute('class', part);
    svg.append(p);
  }
  return svg;
}
const shield = () => picture('hero-shield', '0 0 80 92',
  ['M40 2C52 9 65 11 77 9C80 46 68 76 40 90C12 76 0 46 3 9C15 11 28 9 40 2Z', 'is-body'],
  ['M40 9C51 15 61 16.500 71 15.500C72 46 62 70 40 82C18 70 8 46 9 15.500C19 16.500 29 15 40 9Z', 'is-rim']);
const spark = () => picture('hero-spark', '0 0 40 40',
  ['M20 1L25.500 14.500L39 20L25.500 25.500L20 39L14.500 25.500L1 20L14.500 14.500Z', 'is-body'],
  ['M20 1L20 20L14.500 14.500ZM39 20L20 20L25.500 14.500ZM20 39L20 20L25.500 25.500ZM1 20L20 20L14.500 25.500Z', 'is-lit']);

/** A number a player reads out, or taps to roll. */
function figure(k, v, sub, { cls = '', onClick = null } = {}) {
  return el(onClick ? 'button' : 'div', {
    class: `stat ${cls}${onClick ? ' clickable' : ''}`, ...(onClick ? { type: 'button', onClick } : {}),
  }, el('div', { class: 'k' }, k), el('div', { class: 'v' }, String(v)),
  sub ? el('div', { class: 'sub' }, sub) : null);
}

/** What weighs on them now, a line each. */
function heroNotes(d) {
  const bad = (...words) => el('p', { class: 'hero-note is-bad' }, ...words);
  return [
    d.exhaustion >= 6 ? bad('Exhaustion 6: dead.')
      : d.exhaustion > 0 ? bad(`Exhaustion ${d.exhaustion}: ${d.d20Penalty} on every d20 roll, speed ${-5 * d.exhaustion} feet`) : null,
    ...d.slowed.filter((x) => x.why !== 'exhaustion').map((x) => bad(slowedSays(x))),
    d.untrained.length ? bad(`Not trained in ${d.untrained.join(' or ')}: `
      + [d.hampered.length ? 'disadvantage on Strength and Dexterity rolls, and no spells' : '',
        d.shieldWorn && d.untrained.some((n) => /shield/i.test(n)) ? 'the shield adds nothing' : '',
      ].filter(Boolean).join('. ')) : null,
    ...lowered(),
    ...d.condition.lines.map(({ name, text }) => el('p', { class: 'hero-note is-bad condition-note' }, el('strong', {}, `${name}: `), text)),
  ].filter(Boolean);
}

function rollInitiative(d) {
  const r = rollNow({ mod: d.initiative, advantage: d.initiativeAdvantage, disadvantage: d.initiativeDisadvantage, dice: d.initiativeDice });
  log('initiative', { total: r.total, nat: r.nat });
  tellTable('initiative', 'Initiative', r, null, null, tiltWords(d.initiativeTilt), (total) => log('initiative', { total, nat: r.nat }));
}

/**
 * Who they are and how they are: the crest and the name, the flask with the
 * numbers a table asks for around it, and beside it everything that moves it.
 */
/** Why the most hit points are lower than they were. */
const lowered = () => lowerWords(getState().character?.effects).map((w) => el('p', { class: 'hero-note is-bad' }, w));
const hpFlask = (d) => flask({ id: `play-hp:${getState().characterId}`, title: '', value: d.hp.current, max: d.hp.max, temp: d.hp.temp });
function heroPanel(d) {
  const ch = getState().character || {};
  const mine = classOf(ch);
  const panel = el('div', { class: 'panel rivets hero' });

  const inspired = Boolean(ch.inspiration);
  panel.append(el('div', { class: 'hero-head' },
    el('div', { class: 'hero-crest' }, mine ? art('class', mine, 64) || crest(mine, { size: 78 })
      : el('span', { class: 'hero-initial', 'aria-hidden': 'true' }, (d.name || '?').trim().charAt(0))),
    el('div', { class: 'hero-who' },
      // A long word is set smaller before it is broken.
      el('h3', { class: /\S{13}/.test(d.name || '') ? 'long-name' : null }, d.name || 'Unnamed'),
      el('p', { class: 'hero-line' }, [classLine(d), ...columnsOf(d).map((c) => `${c.name} ${c.value}`), ch.pronouns].filter(Boolean).join(' · '),
        ...otherClasses(ch).map((id) => crest(id, { size: 20 }))),
      ch.blurb ? el('p', { class: 'hero-blurb' }, ch.blurb) : null),
    // You have it or you do not: there is never a second one waiting.
    el('div', { class: `hero-inspired${inspired ? ' is-lit' : ''}` },
      el('span', { class: 'vh' }, `Heroic Inspiration${inspired ? ': ready.' : ''}`),
      el('button', {
        type: 'button', title: 'Heroic Inspiration', 'data-keep': 'inspire',
        onClick: () => inspire(!inspired),
      }, art('rolls', 'inspiration', 32) || spark(), el('span', {}, inspired ? 'Use it' : 'Gain it')),
      el('small', { 'aria-hidden': 'true' }, 'Inspiration'))));

  // At 0 HP the sheet's job changes: the death-save pips ARE the moment.
  if (d.hp.current === 0 && d.hp.max > 0) panel.append(deathPanel(d));

  const body = el('div', { class: 'hero-body' });
  const vitals = el('div', { class: 'hero-vitals' });
  const ac = figure('AC', d.ac, d.acSource, { cls: 'is-ac' });
  ac.prepend(shield());
  const hp = el('div', { class: 'stat hero-hp' }, el('div', { class: 'k' }, 'HP'),
    hpFlask(d));
  // The maximum in force is a table's rolled number, not the rules' - said
  // out loud, since every other figure on this screen is derived.
  if (!d.hp.derived) hp.append(el('span', { class: 'chip accent' }, 'rolled'));
  const speed = figure('Speed', `${d.speeds.walk}`, d.condition.stop.length ? d.condition.stop[0].toLowerCase() : d.slowed.length ? 'feet, slowed' : 'feet', { cls: 'is-speed' });
  for (const other of otherSpeeds(d)) speed.append(el('div', { class: 'sub' }, other));
  const tilt = Number(d.initiativeAdvantage) - Number(d.initiativeDisadvantage);
  vitals.append(ac,
    speed, hp,
    figure('Initiative', sign(d.initiative), settingsOf(getState().tableRules, 'initiative')?.rolls === 'sides' ? 'one roll a side' : tilt ? (tilt > 0 ? 'advantage' : 'disadvantage') : 'tap to roll', {
      cls: 'is-init',
      onClick: () => rollInitiative(d),
    }),
    figure('Passive', d.passivePerception, 'perception', { cls: 'is-passive' }),
    figure('Proficiency', sign(d.proficiencyBonus), null, { cls: 'is-prof' }));
  body.append(vitals);

  const hands = el('div', { class: 'hero-hands' });
  const [short, long, left] = restButtons(ch.id);
  hands.append(el('div', { class: 'hero-rests' }, short, long), left || '');

  if (d.concentration || ch.concentrationLast) hands.append(focusLine(d));
  hands.append(keptFailures(d));
  hands.append(...heroNotes(d));
  const leap = isOn(getState().tableRules, 'hard-ground', true) && leapSays(d);
  if (leap) hands.append(el('p', { class: 'hero-note' }, leap));
  hands.append(conditionsFold(d), rareFold(d, ch));
  body.append(hands);
  panel.append(body);
  return panel;
}

// Fetched for the first hero who holds a spell.
let focus = null;

let fx = null;              // ui/components/effects.js, with the first effect
/** Fetch it, and draw again once it is here. */
function needEffects() {
  return import('../../ui/components/effects.js').then(async (m) => {
    await m.ready();
    if (!fx) { fx = m; if (shown()) draw(); }
    return m;
  });
}
const fightNow = () => (session.isOpen() ? liveRecord() : null);

/** What others gave them, and what they hold for others. In a frame, because the DM's turns count it down. */
let effectsAt = null;
function effectsPanel() {
  effectsAt = el('div', { class: 'effects-at' });
  countDown();
  return effectsAt;
}
function countDown() {
  const { character } = getState();
  if (!effectsAt || (!character?.effects?.length && !character?.concentration && !character?.toGive?.length)) return;
  if (fx) fx.fill(effectsAt, character, fightNow(), draw); else needEffects().catch(() => {});
}

/**
 * What a casting or a feature lays on somebody, or null. Asked before anything
 * is paid. A list that did not load must not stop a casting, so that is said.
 */
async function giftOf(what) {
  try { return await (await needEffects()).gift(what, getState().character, fightNow()); } catch (err) {
    toast(String(err.message || err), 'bad');
    return null;
  }
}

/** Use a feature: {name, n} of what it costs, when it costs anything. False when nothing was spent. */
async function useFeature(feature, cost) {
  const one = await giftOf({ feature });
  try {
    const said = one ? await fx.choose(one) : 'nobody';
    if (said === 'off') return false;
    if (cost) {
      forgetTry();
      const saved = await saveWorked((c, d) => {
        const r = d.resources.find((x) => x.name === cost.name);
        if (!r || r.current < cost.n) throw new Error(`No ${cost.name} left`);
        c.resourceState = { ...(c.resourceState || {}), [r.name]: r.current - cost.n };
        if (said !== 'nobody') Object.assign(c, fx.owe(c, { act: one.act, name: one.spec.name, feature, took: { use: r.name, n: cost.n, of: r.max } }));
      });
      forgetTry();
      if (!saved) return false;
      await log('resource_spent', { resource: cost.name, amount: cost.n });
      draw();
    }
    if (said !== 'nobody') await fx.finish(one, said);
    return true;
  } finally { fx?.release(one); draw(); }
}

/** What they concentrate on, the saves that are due for it, or how it ended. */
function focusLine(d) {
  const ch = getState().character;
  if (!focus) {
    import('../combat/focus.js').then((m) => { focus = m; if (shown()) draw(); }, () => {});
    return d.concentration ? el('p', { class: 'hero-note' }, 'Concentrating on ', spellLink(d.concentration, 'held')) : '';
  }
  return focus.focusNote({ key: ch.id, name: d.name, held: ch, save: focus.saveOf(d), up: d.hp.current > 0,
    act: answerFocus }) || '';
}

async function focusChange(work) {
  let done;
  await saveCharacter((c) => { done = work(c); return done.hero; });
  for (const ev of done.events) await logAfter(ev.type, ev.payload);
  return done;
}

async function answerFocus(kind, id, roll) {
  const out = await focus.respond(kind, id, { roll,
    mode: () => ({ advantage: armed() === 'adv', disadvantage: armed() === 'dis' }),
    change: focusChange });
  if (out?.rolled && out.counted) {
    takeRollMode();
    tellTable('save', `Save to keep ${out.spell}`, out.rolled, null, null, [],
      out.kept ? null : focus.saveAfterAll(out, focusChange), { dc: out.dc });
  }
  draw();
}

/** What is on them stands in the heading; the whole list is one tap away. */
function conditionsFold(d) {
  const on = [...(d.conditions || []), ...(d.exhaustion ? [`Exhaustion ${d.exhaustion}`] : [])];
  const from = (c) => (on.includes(c) ? bringing(getState().character?.effects, c).map((e) => e.name) : []);
  const fold = el('details', { class: 'fold', 'data-keep': 'fold:conditions', 'data-opened': 'false' });
  fold.append(el('summary', {}, 'Conditions',
    el('span', { class: 'fold-said' }, on.length
      ? on.map((c) => el('span', { class: 'chip bad' }, conditionArt(c), from(c).length ? `${c}, from ${inWords(from(c))}` : c)) : 'none')));
  fold.append(el('div', { class: 'tired' }, el('span', {}, 'Exhaustion'),
    stepper(d.exhaustion, 6, 'exhaustion', (step) => tire(step))));
  fold.append(el('div', { class: 'btnrow' }, CONDITIONS.filter((c) => !isExhaustion(c)).map((c) => el('button', {
    type: 'button', class: `chip${on.includes(c) ? ' bad' : ''}`,
    'aria-pressed': String(on.includes(c)), onClick: () => toggleCondition(c),
  }, conditionArt(c), from(c).length ? `${c}, from ${inWords(from(c))}` : c))));
  return fold;
}

/**
 * What changes once a campaign. The number box in here comes after the damage
 * field and has to stay after it.
 */
function rareFold(d, ch) {
  const id = getState().characterId;
  const fold = el('details', { class: 'fold', 'data-keep': 'fold:rare', 'data-opened': 'false' });
  fold.append(el('summary', {}, 'Pronouns and rolled maximum'));

  // Cosmetic identity is play, not build: deliberately outside the
  // frozen-field list, and editable at any table.
  const pron = el('input', {
    type: 'text', value: ch.pronouns || '', placeholder: 'pronouns', 'aria-label': 'Pronouns',
    'data-keep': `${id}:pronouns`,
  });
  const blurb = el('input', {
    type: 'text', value: ch.blurb || '', placeholder: 'a line about them',
    'aria-label': 'A line about them', 'data-keep': `${id}:blurb`,
  });
  const saveIdentity = async () => {
    await saveCharacter((c) => {
      c.pronouns = pron.value.trim() || null;
      c.blurb = blurb.value.trim() || null;
      return c;
    });
    draw();
  };
  whenTyped(pron, saveIdentity);
  whenTyped(blurb, saveIdentity);
  fold.append(el('div', { class: 'hero-identity' }, pron, blurb));
  const story = el('textarea', { rows: '6', maxlength: '60000', class: 'hero-story', placeholder: 'their story', 'aria-label': 'Their story', 'data-keep': `${id}:story` }, ch.story || '');
  whenTyped(story, () => saveCharacter((c) => { c.story = story.value.trim() || null; return c; }));
  fold.append(el('div', { class: 'eyebrow' }, 'Their story, for you and the DM'), story);

  // hp.override wins inside derive when set; clearing it hands the maximum
  // back to the 2024 fixed-value rule.
  const maxIn = el('input', {
    type: 'number', min: '1', placeholder: String(d.hp.max),
    'aria-label': 'Max HP override', 'data-keep': `${id}:max`,
  });
  const setMax = async (v) => {
    await saveCharacter((c) => {
      c.hp = { ...(c.hp || {}) };
      if (v) c.hp.override = v; else delete c.hp.override;
      return c;
    });
    toast(v ? `Maximum HP is ${v} now - the rules step aside`
      : 'Back to the rules - maximum HP derives again', 'ok');
    draw();
  };
  fold.append(el('div', { class: 'eyebrow' }, 'Max HP, if your table rolls for it'),
    el('div', { class: 'btnrow hero-max' }, maxIn,
      el('button', {
        class: 'act ghost small',
        onClick: () => {
          const v = Math.max(1, Math.floor(Number(maxIn.value)));
          if (!Number.isFinite(v) || !maxIn.value) { toast('Type the rolled maximum first', 'warn'); return; }
          maxIn.value = '';
          setMax(v);
        },
      }, 'Use rolled maximum'),
      d.hp.derived ? null : el('button', {
        class: 'act ghost small', onClick: () => setMax(null),
      }, 'Back to the rules')));
  return fold;
}

/** Minus, the number, plus. `onStep(-1 | 1)` does the changing. */
function stepper(value, max, what, onStep) {
  const button = (step, sign, word) => el('button', {
    type: 'button', class: 'act ghost small', 'aria-label': `${word} ${what}`,
    disabled: step < 0 ? value <= 0 : value >= max, onClick: () => onStep(step),
  }, sign);
  return el('span', { class: 'stepper' }, button(-1, '\u2212', 'Less'),
    el('strong', { 'aria-live': 'polite' }, `${value}`), button(1, '+', 'More'));
}

async function tire(step) {
  let now;
  let was;
  let ended;
  const saved = await saveWorked((c, d) => {
    was = d.exhaustion;
    ended = conditionEnds(setExhaustion(c, was + step), 'Exhaustion');
    Object.assign(c, ended.hero);
    now = c.exhaustion;
  });
  if (saved && now !== was) {
    await log(now > was ? 'condition_gained' : 'condition_cleared', { condition: 'Exhaustion', level: now });
    for (const ev of ended.events) await logAfter(ev.type, ev.payload);
  }
  draw();
}

export async function giveTemp(n) {
  if (!n) return;
  let had = 0;
  const saved = await saveWorked((c) => {
    had = c.hp?.temp || 0;
    Object.assign(c, gainTemp(c, n));
  }, { sure: ['hp'] });
  if (saved) {
    toast(had >= n ? `You keep the ${had} you have: temporary hit points do not add up`
      : `${n} temporary hit points`, 'ok');
  }
  draw();
}

export async function dropTemp() {
  await saveWorked((c) => { c.hp = { ...c.hp, temp: 0 }; });
  draw();
}

/** The rests as this table has them. */
const restRule = () => settingsOf(getState().tableRules, 'rests');

/** The short rests this hero took today, by the Story. Null when it cannot be read. */
async function restsToday(heroId) {
  const campaign = getContext().campaignId || null;
  const events = await db.queryEvents({ type: ['rest_short', 'rest_long', 'day_advanced'] }).catch(() => null);
  return events && acts.shortRestsToday(events, heroId, campaign);
}

/** What the table allows, and what is left of it. Counted anew when the sheet is drawn and when the Story has news. */
let restsRead = { id: null, n: 0 };
let countRests = () => {};      // the day may have turned: the line is written anew where it stands
function restsLeft(heroId, most, button) {
  const line = el('p', { class: 'hero-note hero-rests-said' });
  const paint = () => {
    const n = restsRead.id === heroId ? restsRead.n : 0;
    line.textContent = `The table allows ${most} short rest${most === 1 ? '' : 's'} a day.${
      !n ? '' : n >= most ? ` You have taken ${most === 1 ? 'it' : 'them'}.` : ` You have taken ${n}.`}`;
    button.disabled = n >= most;
  };
  paint();
  countRests = () => {
    restsToday(heroId).then((n) => { if (n !== null) { restsRead = { id: heroId, n }; paint(); } });
  };
  countRests();
  return line;
}

/**
 * "How many dice?", each class with its own. Resolves {fighter: 2}, or null
 * when the rest is called off. Not asked when there is nothing to gain by it.
 */
const EASES = ['Exhaustion does not ease.', 'Exhaustion eases by one level.', 'Exhaustion eases by two levels.'];
const LONGER = { slow: 'Is one of these over after a night?', quick: 'Is one of these over after 10 minutes?' };

/** The Hit Dice that can be spent at this rest, by class. None at full hit points, nor where a night heals by itself. */
function restDice(kind, d) {
  const long = kind === 'long';
  const rule = restRule();
  return (long && rule?.hitPoints !== 'none') || d.hp.current >= d.hp.max ? []
    : (long ? nightDice(d, rule) : d.hitDice.pools).filter((p) => p.die && p.left > 0);
}

/**
 * What a rest cannot know by itself: how many Hit Dice, and which conditions are
 * over. Asked only when there is something to ask. Null is "not now".
 */
function askRest(kind, d) {
  const long = kind === 'long';
  const rule = restRule();
  const dry = long && rule?.hitPoints === 'none';          // a night that heals nothing by itself
  const pools = restDice(kind, d);
  const eased = rule?.exhaustion ?? 1;
  const words = acts.restWords(rule, kind);
  if (dry) words.push(`A long rest gives no hit points back here.${pools.length ? ' You can spend Hit Dice at it.' : ''}`);
  // Those an effect brings end with it, and not by a tick here.
  const own = getState().character.conditions || [];
  const over = new Set(long ? own.filter((c) => !OUTLASTS_A_NIGHT.includes(c)) : []);
  if (!pools.length && !own.length && !words.length) return Promise.resolve({ dice: {}, over: [] });
  const pick = pools.length ? suggestHitDice({ ...d, hitDice: { pools } }) : {};
  const fades = () => (own.length ? el('fieldset', { class: 'rest-over' },
    el('legend', {}, long ? (rule?.length === 'slow' ? 'These are over when the week is' : rule?.length === 'quick' ? 'These are over after the rest' : 'These are over by morning')
      : LONGER[rule?.length] || 'Is one of these over after an hour?'),
    own.map((c) => el('label', {}, el('input', { type: 'checkbox', checked: over.has(c),
      onChange: (ev) => { if (ev.target.checked) over.add(c); else over.delete(c); } }), ` ${c}`)),
    el('p', { class: 'fine' }, long ? `Untick what lasts longer, such as a curse. ${EASES[eased] || EASES[1]}`
      : 'A short rest ends no condition by itself. Tick what has run out.')) : null);
  return askSheet(long ? 'Long rest' : 'Short rest', (done) => {
    const rows = el('div', { class: 'rest-dice' });
    const said = el('p', { class: 'fine' });
    const paint = () => {
      // Drawn again under the finger, so the focus goes back where it was.
      const at = rows.contains(document.activeElement) && document.activeElement.getAttribute('aria-label');
      rows.replaceChildren(...pools.map((p) => el('div', { class: 'tired' },
        el('span', {}, el('strong', {}, `${p.name} d${p.die}`), ` ${p.left} left`),
        stepper(pick[p.class] || 0, p.left, `${p.name} dice`, (step) => {
          pick[p.class] = (pick[p.class] || 0) + step;
          paint();
        }))));
      const n = pools.reduce((sum, p) => sum + (pick[p.class] || 0), 0);
      const mean = pools.reduce((sum, p) => sum
        + (pick[p.class] || 0) * Math.max(1, (p.die + 1) / 2 + d.mods.con), 0);
      said.textContent = n ? `Heals about ${Math.min(Math.round(mean), d.hp.max - d.hp.current)}.` : 'Heals nothing.';
      if (at) {
        const back = [...rows.querySelectorAll('button')].find((b) => b.getAttribute('aria-label') === at);
        (back.disabled ? rows.querySelector('button:enabled') : back)?.focus();
      }
    };
    if (pools.length) paint();
    return [scene('moments', long ? 'long-rest' : 'short-rest'), ...words.map((w) => el('p', {}, w)), ...(pools.length
      ? [el('p', {}, `Hit dice: how many do you spend? You are ${d.hp.max - d.hp.current} hit points down.`), rows, said] : []),
      fades(),
      el('button', { type: 'button', class: 'act sheet-act', onClick: () => done({ dice: pick, over: [...over] }) },
        'Take the rest')].filter(Boolean);
  });
}

/** Has the spell they hold run out after an hour, by its text? One nobody knows is left alone. */
function goneInAnHour(d) {
  const known = allSpells || getState().compendium?.spells || [];
  const lasts = d.concentration && known.find((s) => s.name === d.concentration)?.duration;
  return /\b(rounds?|minutes?|1 hour)\b/i.test(lasts || '');
}

/** What a rest gives back. A phone that is behind shows some of it as there already, so the server is asked about each. */
const RESTED = ['hp', 'hitDice', 'slotState', 'madeSlots', 'pactUsed', 'resourceState', 'exhaustion', 'conditions', 'deathSaves',
  'concentration', 'toggles', 'inspiration'];

async function rest(kind) {
  const { derived } = getState();
  const most = kind === 'short' ? restRule()?.shortRests || 0 : 0;
  if (most) {
    const n = await restsToday(derived.id);
    if (n >= most) { restsRead = { id: derived.id, n }; toast(`The table allows ${most} short rest${most === 1 ? '' : 's'} a day`, 'warn'); draw(); return; }
  }
  // What was laid on them runs out in that time as well.
  const { effects, toGive, concentrationClock } = getState().character;
  const over = effects?.length || toGive?.length || concentrationClock ? (await needEffects()).restOver(kind) : null;
  /** The hero without what a night takes off their maximum, before the healing is worked out. */
  const whole = (c, d) => { const bare = over?.lowered(c); return bare ? [Object.assign(c, bare), derive(c, sources())] : [c, d]; };
  // Said before anybody counts dice. The save below looks again.
  const shown = whole({ ...getState().character }, derived)[1];
  const knew = getState().character.conditions || [];
  const said = derived.hp.current > 0 ? await askRest(kind, shown) : { dice: {}, over: [] };
  if (!said) return;
  let res;
  let behind = false;
  const saved = await saveWorked((had, before) => {
    // This phone had not heard of a hit, or of a condition, so nobody was asked about it. They are asked now.
    const [, now] = whole(structuredClone(had), before);
    behind = now.hp.current > 0 && ((restDice(kind, now).length > 0 && !(derived.hp.current > 0 && restDice(kind, shown).length))
      || (kind === 'long' && (had.conditions || []).some((x) => !knew.includes(x) && !isExhaustion(x))));
    if (behind) throw Object.assign(new Error('Something happened to you that this phone had not heard of. Look again'), { stored: had });
    const [c, d] = whole(had, before);
    const how = { ...said, spellOver: over?.spell(c) ?? (kind === 'long' || goneInAnHour(d)), rest: restRule() };
    res = kind === 'long' ? engineLongRest(c, d, how) : engineShortRest(c, d, how);
    if (res.error) throw new Error(res.error);
    Object.assign(c, res.patch);
    // With no campaign to turn the day, a night's sleep is the dawn a wand waits for.
    if (kind === 'long') c.restDay = (Number(c.restDay) || 0) + 1;
    over?.from(c);
    // Whom to give a spell to is not still open an hour later, and its price may be back already.
    if (c.toGive) {
      if (fx) res.events.push(...c.toGive.flatMap(fx.nowOver));
      c.toGive = null;
    }
    // A Human wakes up inspired.
    if (kind === 'long' && !c.inspiration
        && d.features.some((f) => /gain Heroic Inspiration whenever you finish a Long Rest/i.test(f.text || ''))) {
      c.inspiration = true;
      res.events.push({ type: 'inspiration_gained', payload: {} });
    }
  }, { sure: RESTED });
  if (behind && getState().character?.id === derived.id) { await rest(kind); return; }
  if (!saved) return;
  for (const ev of res.events) await log(ev.type, ev.payload);
  toast((res.rolled?.length ? `${kind === 'long' ? 'Long' : 'Short'} rest taken: ${res.rolled.map((x) => x.face).join(' + ')} on the dice, ${res.healed} hit points back`
    : `${kind === 'long' ? 'Long' : 'Short'} rest taken`) + (await over?.tell() || ''), 'ok');
  // Arcane Recovery and its kind belong to the end of a short rest.
  const ready = kind === 'short' ? getState().derived.resources.filter((r) => r.gives && r.current > 0
    && /finish(?:es)? a Short Rest/i.test(getState().derived.features.find((f) => f.name === r.name)?.text || '')) : [];
  if (ready.length) toast(`You can use ${ready.map((r) => r.name).join(' and ')} now`, 'ok');
  draw();
}

async function inspire(gain) {
  let moved = false;
  await saveCharacter((c) => {
    moved = Boolean(c.inspiration) !== gain;
    c.inspiration = gain;
    return c;
  });
  if (moved) {
    await log(gain ? 'inspiration_gained' : 'inspiration_spent');
    toast(gain ? 'You have Heroic Inspiration'
      : 'Roll that die again, and keep the new roll', 'ok');
  }
  draw();
}

async function toggleCondition(cond) {
  const { character, derived } = getState();
  if (derived?.conditions?.includes(cond) && bringing(character?.effects, cond).length) {
    // Their own mark goes with it: two of one condition are one on the screen.
    if (!await (await needEffects()).takeOffWith(cond, { hero: character.id }, character.effects)
      || !(getState().character.conditions || []).includes(cond)) { draw(); return; }
  }
  // As it was on the screen when it was tapped: the DM may mark the same one
  // in the same moment, and two hands marking it must not cancel out.
  const had = (getState().derived?.conditions || []).includes(cond);
  let moved = false;
  let ended;
  await saveCharacter((c) => {
    const set = new Set(c.conditions || []);
    moved = set.has(cond) === had;
    if (had) set.delete(cond); else set.add(cond);
    c.conditions = [...set];
    const out = conditionEnds(c, moved && !had && cond);
    ended = out.events;
    return out.hero;
  });
  if (moved) await log(had ? 'condition_cleared' : 'condition_gained', { condition: cond });
  for (const ev of ended) await logAfter(ev.type, ev.payload);
  draw();
}

/* ------------------------------------------------------------------ */

/**
 * Death saves, on the sheet, at the moment they matter. Three circles a
 * side, filled as they land; the roll goes through the same card path as
 * every other d20, and death_save is a notable event - the Chronicle
 * remembers the night the dice went quiet.
 */
// The pips shown last time, so the one that JUST filled can be marked. A
// redraw for any other reason draws the same pips and animates nothing.
let lastPips = { s: 0, f: 0 };

function deathPanel(d) {
  const ds = d.deathSaves || { successes: 0, failures: 0 };
  const wrap = el('div', { class: 'death-panel', role: 'group',
    'aria-label': 'Death saves' });
  wrap.append(el('div', { class: 'eyebrow' }, 'Death saves'));

  const pips = el('div', { class: 'death-pips' });
  const row = (label, n, cls, before) => {
    const r = el('div', { class: 'death-row' });
    r.append(el('span', { class: 'death-k' }, label));
    for (let i = 0; i < 3; i += 1) {
      const fresh = i < n && i >= before;
      r.append(el('span', {
        class: `pip ${cls}${i < n ? ' filled' : ''}${fresh ? ' just' : ''}`,
        'aria-hidden': 'true',
      }));
    }
    return r;
  };
  pips.append(row('Successes', ds.successes, 'ok', lastPips.s));
  pips.append(row('Failures', ds.failures, 'bad', lastPips.f));
  lastPips = { s: ds.successes, f: ds.failures };
  wrap.append(pips);

  if (ds.failures >= 3) {
    wrap.append(el('p', { class: 'death-word bad' }, 'Fallen.'));
  } else if (ds.successes >= 3) {
    wrap.append(el('p', { class: 'death-word' },
      'Stable - unconscious, but the dice are done with you.'));
  } else {
    const edge = acts.deathEdge(d);
    const { dc = 10 } = settingsOf(getState().tableRules, 'dying') || {};
    if (dc !== 10) wrap.append(el('p', { class: 'death-word' }, `At this table a death save needs ${dc}.`));
    wrap.append(el('button', {
      class: 'act', onClick: () => { if (!secondTap('death')) oneAtATime('death', rollDeathSave); },
    }, `Death save${edge.advantage === edge.disadvantage ? '' : edge.advantage ? ', with advantage' : ', with disadvantage'}`));
  }
  return wrap;
}

async function rollDeathSave() {
  const res = acts.rollDeathSave(getState().derived, undefined, takeRollMode(), settingsOf(getState().tableRules, 'dying'));
  const change = (edit) => saveWorked((c) => Object.assign(c, edit(c)), { sure: ['hp'] });
  const { twenty } = acts.deathEdge(getState().derived);
  let added = 0;           // the circles that this save filled in, which may be fewer than it says
  tellTable('save', 'Death save', res.roll, null, null, tiltWords(acts.deathTilt(getState().derived)), deathAfterAll(res, change), { dc: res.dc,
    death: { passes: (r) => r.nat !== 1 && (r.nat >= twenty || r.total >= res.dc),
      again: res.failures ? (r) => deathAgain(r, twenty, added, change, res) : null } });
  let counted = false;
  await saveCharacter((c) => {
    const out = acts.takeDeathSave(c, res);
    counted = out.counted;
    added = counted ? (out.hero.deathSaves.failures || 0) - (c.deathSaves?.failures || 0) : 0;
    return out.hero;
  }, { sure: ['hp'] });
  if (counted) for (const ev of res.events) await log(ev.type, ev.payload);
  else toast('Already back up: that death save does not count', 'ok');
  draw();
}

/**
 * A failed death save that was rolled again: the circles it `added` are taken
 * back, and no other, for a blow may have added one since. The new one counts
 * in its place. Gives what a die added now would do, as deathAfterAll() does,
 * or false when it was not saved.
 */
async function deathAgain(r, twenty, added, change, { dc, keep }) {
  const [outcome, successes, failures] = r.nat >= twenty ? ['revive', 0, 0] : r.nat === 1 ? ['critical failure', 0, 2]
    : r.total >= dc ? ['success', 1, 0] : ['failure', 0, 1];
  const res = { outcome, successes, failures, roll: r, dc, keep };
  let counted = false;
  if (!await change((hero) => {
    // Healed in the meantime, there is nothing to save from any more.
    if (!added || !(hero.deathSaves?.failures > 0)) return hero;
    const out = acts.takeDeathSave({ ...hero, deathSaves: { ...hero.deathSaves, failures: Math.max(0, hero.deathSaves.failures - added) } }, res);
    counted = out.counted;
    return out.hero;
  })) return false;
  if (counted) await logAfter('death_save', { roll: r.nat, result: outcome });
  else toast('There is nothing to save from any more', 'ok');
  return counted ? deathAfterAll(res, change) : null;
}

/**
 * A plain ability check, with its parts. d20Penalty is folded into saves, skills,
 * attacks and initiative by derive(), and NOT into `mods` - so a raw ability check
 * was the one roll exhaustion never touched. Added here rather than in derive
 * because `mods` is the plain ability modifier that everything else is built from,
 * and moving the penalty into it would count it twice.
 */
const abilityOwn = (d, ab) => ({ ...d.checks[ab], mod: d.mods[ab] + d.checks[ab].bonus + (d.d20Penalty || 0),
  parts: [{ n: d.mods[ab], what: ab.toUpperCase() }, { n: d.checks[ab].bonus, what: 'bonus' }, { n: d.d20Penalty, what: 'exhausted' }] });
const saveOwn = (d, ab) => ({ ...d.saves[ab], parts: [{ n: d.mods[ab], what: ab.toUpperCase() },
  { n: d.saves[ab].proficient ? d.proficiencyBonus : 0, what: 'prof' }, { n: d.saves[ab].bonus, what: d.saves[ab].bonusFrom }, { n: d.d20Penalty, what: 'exhausted' }] });
/** `dc` is what this player typed: it says how it went on their own card, and goes nowhere. */
function rollAbility(d, ab, dc = null) {
  const own = abilityOwn(d, ab);
  const r = rollNow(own);
  log('journal', { text: `${ABILITY_NAMES[ab]} check: ${fmt(r)}` }, { now: true });
  tellTable('check', `${ABILITY_NAMES[ab]} check`, r, null, breakdown(own.parts), tiltWords(own.tilt), undefined, { dc });
}
function rollSave(d, ab, dc = null) {
  const own = saveOwn(d, ab);
  if (own.fails) {
    const why = `${ABILITY_NAMES[ab]} save fails: ${d.condition.fails.join(' and ')}`;
    log('journal', { text: why }, { now: true });
    toast(why, 'bad');
    return;
  }
  const r = rollNow(own);
  log('journal', { text: `${ABILITY_NAMES[ab]} save: ${fmt(r)}` }, { now: true });
  tellTable('save', `${ab.toUpperCase()} save`, r, null, breakdown(own.parts), tiltWords(own.tilt), undefined, { dc });
}
const scoreShape = (d) => abilityShape({ id: 'play-abilities', title: '', label: 'Your six ability scores',
  scores: ABILITIES.map((ab) => ({ label: ab.toUpperCase(), name: ABILITY_NAMES[ab], value: d.abilities[ab], mod: d.mods[ab] })) });

function abilitiesPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Abilities'));
  const side = el('div', { class: 'ability-side' });
  side.append(scoreShape(d));

  // One row to an ability: the check, and beside it the saving throw, which
  // is said at every table more often than any check.
  const rows = el('div', { class: 'ability-rows' });
  for (const ab of ABILITIES) {
    const save = d.saves[ab];
    const saveWhy = breakdown(saveOwn(d, ab).parts);
    const { mod } = abilityOwn(d, ab);
    rows.append(el('button', {
      type: 'button', class: 'stat clickable ability-check', onClick: () => rollAbility(d, ab),
    }, el('span', { class: 'k' }, ab.toUpperCase()), el('span', { class: 'sub' }, leaning(d.checks[ab]) || 'check'),
    el('span', { class: 'v' }, sign(mod))),
    el('button', {
      type: 'button', class: `stat clickable ability-save${save.proficient ? ' is-prof' : ''}`,
      'aria-label': `${ABILITY_NAMES[ab]} saving throw, ${sign(save.mod)}${save.proficient ? ', proficient' : ''}${leaning(save) && `, with ${leaning(save)}`}`,
      title: saveWhy || null,
      onClick: () => rollSave(d, ab),
    }, el('span', { class: 'sub' }, save.fails ? 'save fails'
      : [save.proficient ? 'save, prof' : 'save', leaning(save)].filter(Boolean).join(', ')),
    el('span', { class: 'v' }, sign(save.mod))));
  }
  side.append(rows);
  panel.append(side);

  if (Object.keys(d.substitutions).length) {
    panel.append(el('p', { class: 'hero-note' },
      Object.entries(d.substitutions)
        .map(([scope, s]) => `${s.with.toUpperCase()} replaces ${s.replace.toUpperCase()} for ${scope}`)
        .join(' · ')));
  }
  return panel;
}

/** Which way a roll leans by the hero's own rules, or ''. */
const leaning = (x) => (x.advantage === x.disadvantage ? '' : x.advantage ? 'advantage' : 'disadvantage');

/* A check, weighed. What is chosen here is for this page: nothing is saved, and no DC is sent. */
let against = '';           // the DC typed over the skills
let instead = '';           // another ability, for the next check only
const beside = new Map();   // tool -> the skill used with it
let weighed = null;         // the hero these three were chosen for
let notCounted = null;      // the line under them that names what no chance has in it
let spots = [];             // where a chance is shown: { at, own, dc, inHand }

const dcNow = () => (/^[1-9]\d?$/.test(against.trim()) ? Number(against) : null);

/** The place for a chance: against `dc`, or else against the one that is typed. */
function chance(own, dc = null, more = {}) {
  const at = el('span', { class: 'chance' });
  spots.push({ at, own, dc, ...more });
  return at;
}

/** Fill them in place: the DC is being typed, and a redraw would be in the way. */
function showChances() {
  const mode = { advantage: armed() === 'adv', disadvantage: armed() === 'dis' };
  const typed = dcNow();
  const naturals = byFace(getState().tableRules, 'check');
  const unsaid = [...new Set(spots.flatMap((x) => x.own.unsaid || []))];
  if (notCounted) {
    notCounted.hidden = typed === null || !unsaid.length;
    notCounted.textContent = `Not counted in the chances: ${inWords(unsaid)}.`;
  }
  for (const { at, own, dc: fixed, inHand } of spots) {
    const dc = fixed ?? typed;
    const of = (dice = []) => {
      const { figure, words } = chanceWords(checkChance({ ...own, naturals, dice: [...own.dice, ...dice] }, dc, mode));
      return [figure, el('span', { class: 'vh' }, `, ${words}`)];
    };
    at.hidden = dc === null;
    at.replaceChildren(...(dc === null ? [] : inHand
      ? inHand.flatMap((x) => [el('span', {}, `With ${x.from} `, ...of([x])), ' ']) : of()));
  }
}
onArmed(showChances);

/** Roll what checkFor() gave. The Story and the table hear of the total, and never of the DC. */
async function rollCheck(own, dc = dcNow()) {
  const hero = getState().characterId;
  if (own.next) {
    // Somebody helps with this one. It is used up before the dice fall.
    try { own = await (await needEffects()).withHelp(hero, own); } catch (err) { toast(String(err.message || err), 'bad'); return; }
    if (!own) return;
  }
  const r = rollNow(own);
  const missed = dc !== null && !makesIt(r, dc, byFace(getState().tableRules, 'check')) && own.unsaid;
  // Another hero may have been picked up while the Help was used up. The roll is still the first one's.
  log('journal', { text: `${own.label}: ${fmt(r)}` }, { characterId: hero, now: true });
  tellTable(own.tool ? 'tool' : 'skill', own.label, r, missed ? `Not counted: ${inWords(own.unsaid)}` : null,
    breakdown(own.parts), tiltWords(own.tilt), undefined, { dc, floor: own.floor, hero });
  // The DM allowed it for this one.
  if (instead && getState().characterId === hero) { instead = ''; draw(); }
}

/** "What are my chances", and an ability other than the usual one. */
function checkLine() {
  return el('div', { class: 'check-line' },
    el('label', {}, 'Against DC', el('input', { type: 'text', inputmode: 'numeric', maxlength: '2', autocomplete: 'off', value: against,
      'data-keep': 'check:dc',
      // Kept in `against` alone, so that no redraw brings it back for another hero.
      onInput: (e) => { against = e.target.value; e.target.defaultValue = against; showChances(); } })),
    el('label', {}, 'With', el('select', { 'aria-label': 'With another ability', 'data-keep': 'check:ability',
      onChange: (e) => { instead = e.target.value; draw(); } },
    el('option', { value: '', selected: !instead }, 'usual ability'),
    ABILITIES.map((ab) => el('option', { value: ab, selected: instead === ab }, ABILITY_NAMES[ab])))));
}

function skillsPanel(d) {
  spots = [];
  if (weighed !== d.id) { weighed = d.id; against = ''; instead = ''; beside.clear(); }
  notCounted = el('p', { class: 'fine', hidden: true });
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Skills'), checkLine(), notCounted);
  const list = el('div', { class: 'skills' });
  for (const [skill, info] of Object.entries(d.skills)) {
    const own = d.checkFor({ skill, ability: instead });
    // The sum, spelled out. An opaque +9 becomes something a player can
    // check against the DM's number without asking anyone. The roll card says
    // the same sentence, so the card can never disagree with the sheet.
    const why = breakdown(own.parts);
    const row = el('button', {
      type: 'button',
      class: `skill${info.expertise ? ' is-expert' : info.proficient ? ' is-prof' : ''}`,
      'data-keep': `skill:${skill}`,
      onClick: () => rollCheck(own),
    }, el('span', { class: 'skill-name' }, cap(skill), why || info.from || leaning(own)
      ? el('small', {}, [why, info.from && `from ${info.from}`, leaning(own)].filter(Boolean).join(' · ')) : null),
    el('span', { class: 'skill-mod' }, sign(own.mod), chance(own)));
    // "You can make it as a Strength check": theirs to choose at every roll.
    const other = !instead && info.other && d.checkFor({ skill, ability: info.other.ability });
    list.append(other ? el('div', { class: 'skill-two' }, row, el('button', { type: 'button', class: 'skill-other', 'data-keep': `skill-other:${skill}`,
      title: info.other.from, 'aria-label': `${other.label}, ${sign(other.mod)}${leaning(other) && ` with ${leaning(other)}`}, from ${info.other.from}`, onClick: () => rollCheck(other) },
    `as ${ABILITY_NAMES[info.other.ability]} `, el('strong', {}, sign(other.mod)), leaning(other) && ` ${leaning(other)} `, ' ', chance(other))) : row);
  }
  panel.append(list);
  panel.append(...toolLines(d), ...tongueLines(d));
  panel.append(helpButton() || '', trayButton());
  showChances();
  return panel;
}

/** Any die, and the place for real ones. */
const trayButton = () => el('button', { type: 'button', class: 'act ghost', 'data-keep': 'dice:tray', onClick: () => openTray(({ label, total, faces }) => {
  showCard({ ...cardModel({ label, roll: { total } }), faces: faces.length > 12 ? [] : faces.map((v) => ({ v, used: true })) });
  logAfter('roll', safeRollPayload({ kind: 'dice', label, total }));
}) }, 'Dice');

const helpButton = () => (getState().characters.length < 2 ? null : el('button', { type: 'button', class: 'act ghost help-out', 'data-keep': 'check:help',
  onClick: () => needEffects().then((m) => m.giveHelp(getState().character, getState().derived, fightNow())).then(draw)
    .catch((err) => toast(String(err.message || err), 'bad')) }, 'Help another hero'));

/** What they speak, and the two that are chosen when a hero is made, for one made before the app asked. */
const tongueLines = (d) => [el('h4', { class: 'sub-head' }, 'Languages'), tonguesPart(getState().character, d.languages,
  async (turn) => { await saveWorked((c) => { c.languages = turn(c).languages; }); draw(); }, { fixed: true })];

function toolLines(d) {
  const open = grouped(d.choices.filter((c) => c.tool && !c.value));
  // What is being made stands first, also when the tool it was begun with is no longer theirs.
  const making = makingPanel(draw);
  if (!d.tools.length && !open.length && !making) return [];
  return [el('h4', { class: 'sub-head' }, 'Tools'), making,
    d.tools.length ? el('ul', { class: 'tools' }, d.tools.map((t) => el('li', {}, toolFold(d, t)))) : null,
    ...open.map((g) => el('p', { class: 'fine' },
      `Still to choose: ${g[0].groupName.toLowerCase()}${g.length > 1 ? ` (${g.length} more)` : ''}, from ${g[0].from}.`)),
  ].filter(Boolean);
}

/** One tool: what it rolls, what the book does with it, and what it makes. */
function toolFold(d, t) {
  const { equipment } = getState().compendium || {};
  const facts = toolFacts(t.name, equipment);
  const skill = beside.get(t.name) || '';
  const own = d.checkFor({ tool: t.name, skill, ability: instead });
  const known = skill && (d.skills[skill].proficient || d.skills[skill].expertise);
  const fold = el('details', { class: 'fold tool', 'data-keep': `tool:${t.name}`, 'data-opened': 'false' },
    el('summary', {}, el('span', { class: 'tool-name' }, t.name, el('small', {}, t.from.join(', '))), own ? chance(own) : null));

  const pick = el('label', { class: 'tool-skill' }, 'With a skill', el('select', { 'data-keep': `tool:${t.name}:skill`,
    onChange: (e) => { beside.set(t.name, e.target.value); draw(); } },
  el('option', { value: '', selected: !skill }, 'none'),
  Object.entries(d.skills).map(([s, x]) => el('option', { value: s, selected: s === skill },
    `${titled(s)}${x.proficient || x.expertise ? ', gives advantage' : ''}`))));
  const says = skill ? el('p', { class: 'fine' }, known
    ? `Advantage, because you are proficient in ${titled(skill)} too. The DM says if the skill fits.`
    : `No advantage: you are not proficient in ${titled(skill)}.`) : null;

  if (!own) {
    fold.append(el('p', { class: 'fine' }, 'The book has no such tool, so it does not say which ability it takes. Choose an ability above the skills, or a skill here.'), pick);
    return fold;
  }
  const sum = breakdown(own.parts);
  const hand = [...d.offers.filter((o) => !o.less && o.keys.some((k) => k.split(':')[0] === 'check')),
    ...(hasMind(d) ? [{ from: 'Tactical Mind', dice: '1d10' }] : [])];
  fold.append(el('div', { class: 'tool-roll' },
    el('div', {}, el('strong', {}, ABILITY_NAMES[own.ability]), el('small', {}, [sum, leaning(own)].filter(Boolean).join(' · '))),
    el('button', { type: 'button', class: 'act', 'data-keep': `tool:${t.name}:roll`, 'aria-label': `Roll ${own.label}`, onClick: () => rollCheck(own) }, `Roll ${sign(own.mod)}`)));
  if (hand.length) {
    const more = chance(own, null, { inHand: hand });
    more.classList.add('in-hand');
    fold.append(more);
  }
  fold.append(pick, says || '');
  if (facts?.tasks.length) {
    fold.append(el('div', { class: 'tool-tasks', role: 'group', 'aria-label': `What the book does with ${t.name}` }, facts.tasks.map((x, i) => el('button',
      { type: 'button', class: 'tool-task', 'data-keep': `tool:${t.name}:task:${i}`, onClick: () => rollCheck(own, x.dc) },
      el('span', {}, x.what), el('span', { class: 'tool-dc' }, `DC ${x.dc} `, chance(own, x.dc))))));
  }
  const made = makes(t.name, equipment);
  const busy = Boolean(getState().character?.making);
  if (made.length) {
    fold.append(el('details', { class: 'fold tool-makes', 'data-keep': `tool:${t.name}:makes`, 'data-opened': 'false' },
      el('summary', {}, `What it can make (${made.length})`),
      el('p', { class: 'fine' }, 'Materials cost half the price. A day is 8 hours of work. One helper who is proficient with it too halves the time.'),
      // One thing at a time: the days of two would be counted twice.
      busy ? el('p', { class: 'fine' }, 'Finish what you are making first.') : null,
      el('dl', { class: 'makes' }, made.flatMap((x) => [el('dt', {}, x.name), el('dd', {}, [x.days
        ? `${fromCopper(x.materialsCp)} of materials, ${x.days} ${x.days === 1 ? 'day' : 'days'}` : null, x.note].filter(Boolean).join('. '),
      busy ? null : makeButton(x, t.name, draw))]))));
  }
  return fold;
}

/** craftsOf() goes through the whole price list, and this screen is drawn at every tap. */
let made = { from: null, by: new Map() };
function makes(name, equipment) {
  if (made.from !== equipment) made = { from: equipment, by: new Map() };
  if (!made.by.has(name)) made.by.set(name, craftsOf(name, equipment));
  return made.by.get(name);
}

/* ------------------------------------------------------------------ */

/**
 * What this character shrugs off.
 *
 * derive() has computed resistances, immunities and condition immunities
 * since the beginning, and not one of them has ever been rendered on this
 * sheet - a player literally could not find out what their own character
 * resists. Which is a strange thing to discover right after teaching the
 * DM's fight to honour exactly these fields.
 *
 * Hit dice ride along because they are the other number a player hunts for
 * between fights and the sheet has never shown them either.
 */
function defencesPanel(d) {
  const res = d.resistances || [];
  const imm = d.immunities || [];
  const cimm = d.conditionImmunities || [];
  const dice = d.hitDice.pools;
  if (!res.length && !imm.length && !cimm.length && !dice.length) return null;

  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Defences'));
  const list = el('dl', { class: 'facts' });
  const line = (label, items, kind) => {
    if (!items.length) return;
    list.append(el('dt', {}, label),
      el('dd', {}, items.map((t) => el('span', { class: `chip ${kind}` }, t))));
  };
  line('Resistant to', res, 'ok');
  line('Immune to', imm, 'accent');
  line('Cannot be', cimm, 'warn');
  if (dice.length) {
    list.append(el('dt', {}, 'Hit dice'),
      el('dd', {}, dice.map((p) => `${p.left} of ${p.max} left${p.die ? `, d${p.die}` : ''}`).join(' and ')));
  }
  panel.append(list);
  return panel;
}

/**
 * What you can do when it is not your turn, and when the dice tilt.
 *
 * Reactions and advantage rules are derived and were shown nowhere. At a
 * table the whole question between your turns is "can I do anything about
 * that", and the answer was buried in feature prose.
 */
function readinessPanel(d) {
  // One with a card has its button under Feature actions.
  const carded = new Set((d.actions || []).filter((a) => a.card).map((a) => `${a.from}:${a.name}`));
  const reactions = (d.reactions || []).filter((r) => !carded.has(`${r.from}:${r.name}`));
  const tilts = [['advantage', d.advantages], ['disadvantage', d.disadvantages]].filter(([, list]) => list?.length);
  if (!reactions.length && !tilts.length) return null;

  const panel = el('div', { class: 'panel rivets' });
  if (reactions.length) {
    panel.append(el('h3', {}, 'Reactions'));
    for (const r of reactions) {
      panel.append(el('div', { class: 'line' },
        el('strong', {}, r.name || r.trigger || 'Reaction'),
        r.from ? el('span', { class: 'muted' }, ` ${r.from}`) : null,
        r.text ? el('div', { class: 'muted' }, r.text) : null));
    }
  }
  for (const [way, list] of tilts) {
    panel.append(el('h3', {}, `You roll with ${way} on`));
    for (const a of list) {
      panel.append(el('div', { class: 'line' }, [a.on || a.scope || a.name || 'a roll', a.when].filter(Boolean).join(' '),
        a.from ? el('span', { class: 'muted' }, ` ${a.from}`) : null,
        // The rest wants somebody who knows what is going on.
        !a.when && readRolls(a.on) ? el('span', { class: 'feature-counted' }, 'counted') : null));
    }
  }
  return panel;
}

/**
 * Feature actions, stances and homebrew tables - at the table, not just
 * alone.
 *
 * These have always existed in the solo Combat tracker's quickPanel, and
 * Combat is soloOnly, so sitting down with friends SILENTLY took them away:
 * a homebrew subclass's whole point stopped being reachable the moment a
 * table opened. Same handlers, moved to the screen a player actually has.
 */
function kitPanel(d) {
  const actions = d.actions || [];
  const tables = d.rollTables || [];
  if (!actions.length && !tables.length) return null;

  const panel = el('div', { class: 'panel rivets' });
  if (actions.length) {
    panel.append(el('h3', {}, 'Feature actions'));
    // A long list to choose from (maneuvers, disciplines) stays shut: a hero knows a few of them.
    const folds = new Map();
    for (const a of actions) {
      if (a.card) {
        if (!a.card.chosen) { panel.append(cardRow(a, d)); continue; }
        if (!folds.has(a.from)) {
          folds.set(a.from, el('details', { class: 'feature', 'data-keep': `cards:${a.from}` }, el('summary', {}, el('strong', {}, `${a.from}: the ones you know`))));
          panel.append(folds.get(a.from));
        }
        folds.get(a.from).append(cardRow(a, d));
        continue;
      }
      panel.append(el('div', { class: 'deed' },
        el('div', { class: 'deed-what' }, el('strong', {}, a.name),
          a.cost ? el('span', { class: 'deed-cost' }, `${a.cost.amount} ${a.cost.resource}`) : null,
          acts.actionSays(a) || a.text ? el('div', { class: 'deed-text' }, acts.actionSays(a) || a.text) : null),
        el('button', { class: 'act small', 'aria-label': `Use ${a.name}`,
          onClick: () => useFeatureAction(a) }, 'Use')));
    }
  }
  if (tables.length) {
    panel.append(el('h3', {}, 'Homebrew tables'));
    panel.append(el('div', { class: 'btnrow' }, tables.map((t) => el('button', {
      class: 'act ghost small', onClick: () => tell(acts.rollTable(t)),
    }, `Roll ${t.name} (${t.die})`))));
  }
  return panel;
}

/** A feature read from its own words: what it does in short, and what presses it. */
function cardRow(a, d, { named = true } = {}) {
  const { card } = a;
  const lacks = acts.cardLacks(a, d);
  const own = card.pays.map((p) => d.resources.find((r) => r.name === p.resource)).find((r) => r && [a.name, a.from].includes(r.name));
  const kinds = card.rolls.find((r) => r.types)?.types;
  const kind = kinds && el('select', { 'aria-label': `Kind of damage of ${a.name}`, 'data-keep': `kind:${a.name}` }, kinds.map((k) => el('option', { value: k }, k)));
  const use = (how = {}) => useFeatureAction(a, { ...how, ...(kind ? { type: kind.value } : {}) });
  const again = lacks && card.again;
  return el('div', { class: 'deed' },
    el('div', { class: 'deed-what' }, named ? el('strong', {}, a.name) : null,
      own ? el('span', { class: 'deed-cost' }, `${own.current} of ${own.max} left`) : null,
      el('div', { class: 'deed-text' }, acts.cardSays(a, d).join(' \u00b7 ') || 'What it does is in its words'),
      named ? el('details', { class: 'deed-words', 'data-keep': `words:${a.from}:${a.name}` }, el('summary', {}, 'Its words'), el('div', { class: 'feature-text', html: md(a.text || '') })) : null),
    el('div', { class: 'btnrow' }, kind || null,
      again ? el('button', { class: 'act small', type: 'button', 'aria-label': `Use ${a.name} again for ${again.amount} ${again.resource}`, onClick: () => use({ again: true }) }, `Again: ${again.amount} ${again.resource}`)
        : el('button', { class: 'act small', type: 'button', 'aria-label': `Use ${a.name}`, disabled: Boolean(lacks), title: lacks ? `No ${lacks.resource} left` : null, onClick: () => use() }, 'Use')));
}

/** The features nothing presses and nothing counts, by the moment they matter. */
function remindPanel(d) {
  const by = new Map();
  for (const f of d.features) {
    const { remind } = noteOf(f);
    if (remind?.when) by.set(remind.when, [...(by.get(remind.when) || []), { name: f.name, words: remind.words }]);
  }
  if (!by.size) return null;
  return el('div', { class: 'panel rivets remind-panel' }, el('h3', {}, 'Keep in mind'),
    [...by].map(([when, list]) => [el('h4', {}, when), list.map((f) => el('div', { class: 'line' }, el('strong', {}, f.name), el('div', { class: 'muted' }, f.words)))]).flat(2));
}

/** Log what an act did, and say it. */
async function tell({ events, told, ask }) {
  try { for (const ev of events) await log(ev.type, ev.payload); }
  catch (err) { if (!ask) throw err; toast('The DM was not told. Say it at the table.', 'warn'); }
  for (const t of told) toast(t.text, t.tone);
}

async function useFeatureAction(a, how) {
  let res;
  const saved = await saveWorked((c, d) => {
    res = acts.useAction(a, c, d, undefined, how);
    if (res.error) throw new Error(res.error);
    Object.assign(c, res.patch);
  }, a.mends || a.card?.rolls.some((r) => r.mine && ['heal', 'temp'].includes(r.to)) ? { sure: ['hp'] } : undefined);
  if (!saved) return false;
  await tell(res);
  draw();
  return true;
}

function attackFacts(d) {
  const facts = [];
  if (d.attacksPerAction > 1) facts.push(`${d.attacksPerAction} attacks per action`);
  for (const a of d.attacks) {
    if (a.perAction > d.attacksPerAction) facts.push(`${a.perAction} attacks per action with your ${a.name}`);
  }
  for (const x of d.saveDcs.filter((s) => !s.spells)) facts.push(`${x.name} save DC ${x.saveDc}`);
  if (d.critRange < 20) facts.push(`crits on ${d.critRange}-20`);
  return facts;
}

function attacksPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Attacks'));

  // derive() has always worked these out and the sheet has never shown them,
  // so a Champion could not see their own crit range.
  const facts = attackFacts(d);
  if (facts.length) {
    panel.append(el('p', { class: 'attack-facts' }, facts.map((f) => el('span', {}, f))));
  }

  const extras = extrasBar(d, draw);
  if (extras) panel.append(extras);

  // Fists last: a hero with a sword reaches for the sword.
  const fists = (a) => (/^unarmed/i.test(a.name) ? 1 : 0);
  const seen = {};                    // two daggers are two rows
  for (const atk of [...d.attacks].sort((a, b) => fists(a) - fists(b))) {
    const dice = `${atk.damage}${atk.damageBonus ? sign(atk.damageBonus) : ''}`;
    seen[atk.name] = (seen[atk.name] || 0) + 1;
    const worn = [atk.wear?.attack, atk.wear?.damage].filter(Boolean)[0];
    const small = [worn ? `worn, \u2212${worn}${atk.wear.attack ? '' : ' damage'}` : '', atk.source === atk.name ? '' : atk.source,
      atk.proficient ? '' : 'not proficient'].filter(Boolean).join(' · ');
    panel.append(el('div', { class: 'attack' },
      el('div', { class: 'attack-name' }, el('strong', {}, atk.name),
        atk.magical ? el('span', { class: 'attack-magic', title: 'Magical' }, ' magical') : null,
        small ? el('small', {}, small) : null),
      el('div', { class: 'attack-hit' }, el('strong', {}, sign(atk.attackBonus)), el('small', {}, 'to hit')),
      el('div', { class: 'attack-dice' }, el('strong', {}, dice),
        el('small', {}, atk.damageTypes.join(' or ')), el('strong', {}, addedDice(atk, d))),
      el('button', {
        class: 'act', 'aria-label': `Roll ${atk.name}`, onClick: () => rollAttack(atk, d),
      }, 'Roll'),
      atk.mastery || atk.properties ? wordsUnder(atk, seen[atk.name], d) : null));
  }
  if (!d.attacks.length) panel.append(el('p', { class: 'muted' }, 'Nothing in hand. The Market sells things with edges.'));
  return panel;
}

/** words.js, asked for with the first attack: the first screen does not wait for it. */
let words = null;
let asked = null;

/** Plain words until words.js is here. */
function wordsUnder(atk, nth, d) {
  const row = () => words.wordRow(`${d.id}|${atk.name}|${nth}`, atk, d.choices);
  if (words) return row();
  const plain = el('div', { class: 'weapon-word' }, [atk.mastery
    && `${cap(atk.mastery)}${atk.masteryReady ? '' : ' (not practised)'}`, atk.properties].filter(Boolean).join(', '));
  asked ||= import('./words.js').then((m) => { words = m; }, () => { asked = null; });
  asked.then(() => { if (words) plain.replaceWith(row() || ''); });
  return plain;
}

/**
 * Your turn, and the things you can spend it on.
 *
 * The fight is beside you now, but until this bar the rail was read-only:
 * you could watch the initiative order and then had to scroll back up into
 * the sheet to actually do anything. On a phone that is the whole screen
 * twice, mid-turn, with four people waiting.
 *
 * Everything here is a shortcut to a control that already exists - the same
 * rollAttack and cast() the sheet calls - so there is one implementation
 * of an attack and one of a cast, and this cannot drift from them.
 *
 * End turn does NOT advance the initiative order. The server refuses a
 * player's write to the shared encounter and this stage does not touch that;
 * it logs an event instead, which is the honest shape of what a player does
 * at a real table: they say they are done, and the DM moves the fight on.
 */
function actBar({ mine = true } = {}) {
  const { derived: d } = getState();
  if (!d) return null;

  const box = el('div', { class: 'panel accent rivets act-bar' });
  box.append(el('span', { class: 'lvl accent' }, mine ? 'Your turn' : 'What you can do'));

  const row = (label) => {
    const wrap = el('div', { class: 'btnrow' });
    box.append(el('div', { class: 'eyebrow' }, label), wrap);
    return wrap;
  };

  // Attacks, with the bonus on the button - the number you are about to
  // roll should be readable before you commit to rolling it.
  const atks = (d.attacks || []).slice(0, 6);
  if (atks.length) {
    const wrap = row(d.attacksPerAction > 1
      ? `Attacks (${d.attacksPerAction} per action)` : 'Attacks');
    const extras = extrasBar(d, draw);
    if (extras) wrap.before(extras);
    for (const atk of atks) {
      wrap.append(el('button', {
        class: 'act small', onClick: () => rollAttack(atk, d),
      }, `${atk.name} ${sign(atk.attackBonus)}${addedDice(atk, d)}`
        + `${atk.perAction > d.attacksPerAction ? `, ${atk.perAction} per action` : ''}`));
    }
  }

  // Spells you could actually cast right now. Cantrips are always here;
  // a levelled spell only appears while a slot IT COULD USE remains - the
  // same upcast rule casting applies, asked per spell rather than as a
  // blanket "any slot free". Offering Fireball with only a level 1 slot
  // left would be a button whose whole job is to answer "no".
  const sc = d.spellcasting;
  if (sc) {
    const { byId, byName } = spellsOf(d);
    const always = new Set(sc.alwaysPrepared.map((s) => s.name));
    const castable = [...new Set([...[...sc.known, ...sc.prepared].map((id) => byId.get(id)),
      ...[...byName.values()].reverse().filter((s) => always.has(s.name))])].filter(Boolean)
      .filter((s) => s.level === 0 || freeCast(d, s.name) || paidFirst(d, s) !== null)
      .slice(0, 8);
    if (castable.length) {
      const wrap = row('Spells');
      for (const s of castable) {
        wrap.append(el('button', {
          class: 'act ghost small',
          title: s.concentration ? 'Concentration' : null,
          // The free casting first: it is there to save a slot.
          onClick: () => cast(s, (s.level && (freeCast(d, s.name) || (paidFirst(d, s) === 'points' && { points: true }))) || {}),
        }, s.level === 0 ? s.name : `${s.name} L${s.level}`));
      }
    }
  }

  if (!mine) return box.children.length > 1 ? box : null;
  box.append(el('button', { class: 'act end-turn', onClick: endTurn }, 'End turn'));
  box.append(el('p', { class: 'fine' },
    'Tells the DM you are done. They move the fight on.'));
  return box;
}

/** The spells this hero can cast, whatever is left to cast them with. */
function castable(d) {
  const sc = d.spellcasting;
  if (!sc) return [];
  const { byId, byName } = spellsOf(d);
  return [...new Set([...[...sc.known, ...sc.prepared].map((id) => byId.get(id)), ...sc.alwaysPrepared.map((s) => byName.get(s.name))])].filter(Boolean);
}
/** The panels that only one screen of a phone has: the Hero (modes/sheet/phone.js) or the Pack (modes/pack/phone.js). */
const more = () => ({ classLine, attackFacts, slots: (sc) => [slotHead(sc), slotStones(sc, 'phone-slots')], words: wordsUnder, heroNotes, rareFold,
  kitPanel, readinessPanel, remindPanel, madeChoicesPanel, featuresPanel, defencesPanel, subclassPanels,
  choices: (character, d) => choicesPanel(d, skillLines(character, d, listsHere().classes)), choicesLeft: (character, d) => grouped((d.choices || []).filter((c) => !c.value)).length + skillLines(character, d, listsHere().classes).length + subclassPanels().length,
  missing: (character, d) => missingLines(character, d),
  bag: { attune, drop: dropItem, note: noteItem, find: findRow, sayWhich, books: () => books, readBooks, panel: inventoryPanel } });
/** This hero's own evening, for the Story of a phone: their blows and their luck. */
export const myNight = () => { const { character, derived } = getState(); return character && derived ? tonightFold(derived, true) : null; };

/** What a hero does, for the screens of a phone: the same rolls, castings and checks as here. */
export const hands = { rollAttack, cast: (spell, how) => cast(spell, how), hold: holdSpell, useAction: useFeatureAction, stand,
  spend: (pool) => (pool.gives ? recover(pool) : pool.die || pool.most > 1 ? spendMany(pool) : spendResource(pool, 1)),
  // What a spell gives and how long it is held. Lost, the words say a little less.
  learn: () => needEffects().catch(() => null), alone: (id, level) => Boolean(fx?.lastsAlone(id, level)), spells: castable, lost: (d) => lostLines(spellsOf(d).lost), rollInitiative, rollCheck, abilityOwn, rollAbility, saveOwn, rollSave, toolLines, chart: scoreShape, help: () => helpButton() };

async function endTurn() {
  const { character, derived } = getState();
  await log('turn_done', { who: character?.name || derived?.name || 'A player', round: liveRecord()?.round || null });
  toast('The table has been told', 'ok');
}

/** For the quick button (ui/quick.js), which stands on every screen of a player: the same buttons as here. */
export const readyToRoll = readOwnSpells;
export const actParts = () => actBar({ mine: false });
export const checkParts = () => { const { derived: d } = getState(); return [armed() ? rollModeBar() : null, skillsPanel(d), abilitiesPanel(d)]; };

/** Solo Combat rolls the same attack: see core/heroacts.js. */
async function rollAttack(atk, d) {
  const res = await swing(atk, d);
  if (!res) return false;
  // The Story before the card, as with every other roll.
  // A line the Story misses must not cost the player the roll they paid for.
  const hold = hitFirst(getState().tableRules) && !res.fumble;
  const hero = getState().characterId;
  let written = null;
  for (const ev of hold ? holdBlow(res.events) : res.events) { const line = await logAfter(ev.type, ev.payload); if (ev.type === 'attack') written = line; }
  // The damage itemisation only earns its space when something other than
  // the weapon contributed - otherwise "9 damage" and "9 slashing" are the
  // same sentence twice.
  const parts = res.damageParts || [];
  const why = [
    attackWhy(atk, d),
    res.flank ? `Flanking: ${res.flank.words}` : '',
    ...(res.ticks?.said || []),
    !hold && parts.length > 1
      ? parts.map((p) => `${p.amount} ${p.type} (${p.source})`).join(' + ')
      : '',
  ].filter(Boolean).join(' · ');
  const card = tellTable('attack', `${atk.name} to hit`, res.roll, hold ? null : acts.harmWords(res), why, tiltWords(atk.tilt));
  if (hold) damageStep(card, { what: atk.name, parts, written, crit: res.crit, hero, after: smiteAfter(atk, d, res.crit) });
  await tell({ events: [], told: res.told });
  // The boxes that were used are empty again, and so is the slot.
  if (res.usedUp) draw();
  return true;
}

/**
 * What an attack bonus is made of - when we can prove it.
 *
 * derive() computes `attackBonus` through modFor(), which honours
 * substitutions ("WIS replaces STR for attacks"). Rebuilding the sum from
 * `mods[ability]` would then produce a confident sentence that disagrees
 * with the number beside it, so the reconstruction is CHECKED against the
 * real bonus and dropped when it does not add up. A missing breakdown is a
 * gap; a wrong one is a thing a player argues with the DM about.
 */
function attackWhy(atk, d) {
  const parts = [
    { n: d.mods[atk.ability], what: (atk.ability || '').toUpperCase() },
    { n: atk.proficient ? d.proficiencyBonus : 0, what: 'prof' },
    { n: atk.magic, what: 'magic' },
    { n: -(atk.wear?.attack || 0), what: 'worn' },
    { n: atk.extraToHit, what: 'bonus' },
    { n: d.d20Penalty, what: 'exhausted' },
  ];
  const sum = parts.reduce((n, p) => n + (p.n || 0), 0);
  return sum === atk.attackBonus ? breakdown(parts) : '';
}

/** The picks Magic Initiate asks for: its list, its ability, its three spells. */
const SPELL_PICK = /:(list|ability|cantrip-\d|spell)$/;

/** One pick, drawn as a list to choose from with its rules text below. */
function choiceField(c, d, onPick) {
  const byId = (id) => c.options.find((o) => o.key === id);
  const pick = el('select', { 'aria-label': c.name, 'data-keep': `choice:${c.key}` },
  el('option', { value: '' }, 'Not chosen yet'),
  ...c.options.map((o) => el('option', { value: o.key }, c.ticks && o.note ? `${o.label} (${o.note})` : o.label)));
  pick.value = c.value || '';
  const text = el('div', { class: 'choice-text' });
  const explain = () => { text.innerHTML = md(byId(pick.value)?.text || (c.options.length ? '' : c.problem) || ''); };
  pick.addEventListener('change', () => { explain(); onPick?.(pick.value); });
  explain();
  return { pick, text };
}

/** Choices by group: three weapon masteries are one question, asked thrice. */
function grouped(list) {
  const by = new Map();
  for (const c of list) {
    const k = c.group || c.key;
    by.set(k, [...(by.get(k) || []), c]);
  }
  return [...by.values()];
}

/**
 * Choices the rules ask for and nobody has made. Heroes from before the app
 * recorded them have a blank here, and no resistance until it is filled -
 * which the server allows even with the forge closed.
 *
 * Of a group, only the first open one is shown: a new level 5 warlock has
 * five invocations to pick, and five lists of 28 fill a phone.
 *
 * Build draws its own list, made picks included, and writes them down with
 * the same setChoice. `owed` is what only Build can put right.
 */
function choicesPanel(d, owed = []) {
  const list = (d.choices || []).filter((c) => !c.value);
  if (!list.length && !owed.length) return null;
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Still to choose'));

  // One question at a time. A hero built at level 9 has a dozen of them, and
  // the attacks are under this panel.
  const groups = grouped(list);
  const rest = el('details', { class: 'fold', 'data-keep': 'fold:choices', 'data-opened': 'false' },
    el('summary', {}, `${groups.length - 1} more to choose`));
  for (const mine of groups) {
    const whole = (d.choices || []).filter((c) => (c.group || c.key) === (mine[0].group || mine[0].key));
    const done = whole.filter((c) => c.value).length;
    const box = el('div', { class: 'choice' });
    box.append(el('h4', {},
      whole.length > 1 ? `${mine[0].groupName}: ${done} of ${whole.length} chosen` : mine[0].name));
    const [c] = mine;
    const f = choiceField(c, d);
    box.append(el('div', { class: 'choice-row' }, f.pick, el('button', {
      class: 'act',
      onClick: async () => {
        if (!f.pick.value) { toast(`Pick your ${c.name.toLowerCase()} first`, 'bad'); return; }
        const { value } = f.pick;
        await saveCharacter((next) => setChoice(next, c, value));
        draw();
      },
    }, 'Choose')), f.text);
    (mine === groups[0] ? panel : rest).append(box);
  }
  if (groups.length > 1) panel.append(rest);
  if (owed.length) {
    const { character } = getState();
    const open = session.ownedCharacterIds() === null || session.forgeOpen() || session.myGrant(character.id) !== null;
    panel.append(...owed.map((q) => el('p', { class: 'said owed' }, q.text)),
      el('p', { class: 'fine' }, open ? 'This is done in Build.' : 'Build does this when the DM opens it.'));
  }
  if (groups.length) panel.append(el('p', { class: 'fine' },
    'This is part of who they are. Changing it later is done in Build, '
    + `except what a rest can change: that is ${isPhone() ? 'behind Features' : 'on the Features tab'}.`));
  return panel;
}

/**
 * A subclass that opened at the table, asked where the player is. Only an
 * empty one: with the forge closed the server takes the first answer and no
 * second, so it waits for the button, and a slip of the thumb picks nothing.
 */
const lookedAt = new Map();
// Only when there is one to choose: the first screen of a phone does not wait for it.
const cards = (use) => import('../../ui/subclass.js').then(use, () => toast('That did not open. Try again.', 'bad'));
function subclassPanels() {
  const { character, homebrew } = getState();
  const { classes } = listsHere();
  return (character.classes || []).flatMap((entry, i) => {
    const id = String(entry.class).toLowerCase();
    const def = classes.find((x) => x.id === id);
    const all = [...(def?.subclasses || []), ...(homebrew || []).filter((h) => h.class === id && !NEW_KINDS.includes(h.kind))];
    if (entry.subclass || entry.level < (def?.custom ? subclassAt(def) : 3) || !all.length) return [];
    // At the table the first answer is taken from level 3 on, and before that at the forge only.
    if (entry.level < 3 && session.isOpen() && !session.isDm() && !session.forgeOpen()) {
      return [el('div', { class: 'panel rivets accent' }, el('span', { class: 'lvl accent' }, `${def.name} subclass`),
        el('p', {}, 'It is chosen at this level. Your DM opens the forge for this, and then it is chosen in Build.'))];
    }
    // Looked at and not chosen yet. It is kept while the page is drawn again.
    const key = `${character.id} ${id}`;
    const card = el('div', {});
    const show = (value) => {
      if (value) lookedAt.set(key, value); else lookedAt.delete(key);
      const s = all.find((x) => x.id === value);
      if (!s) { card.replaceChildren(); return; }
      cards((m) => { if (pick.value === value) card.replaceChildren(m.subclassCard(s, { look: CLASSES[id]?.id, now: entry.level })); });
    };
    const pick = el('select', { 'aria-label': `${def?.name || id} subclass`, onChange: () => show(pick.value) },
      el('option', { value: '' }, 'Not chosen yet'),
      ...all.map((s) => el('option', { value: s.id, selected: s.id === lookedAt.get(key) }, s.name)));
    show(pick.value);
    return [el('div', { class: 'panel rivets accent' },
      el('span', { class: 'lvl accent' }, `${def?.name || id} subclass`),
      el('div', { class: 'choice choice-row' }, pick, el('button', {
        class: 'act',
        onClick: async () => {
          if (!pick.value) { toast('Pick your subclass first', 'bad'); return; }
          const { value } = pick;
          const was = getState().derived;
          await saveCharacter((c) => {
            c.classes[i].subclass = value;
            return c;
          });
          const features = newFeatures(was, getState().derived);
          if (features.length) await log('feature_gained', { features });
          draw();
        },
      }, 'Choose')),
      card, all.length < 2 ? null : el('button', { type: 'button', class: 'act ghost small',
        onClick: () => cards((m) => m.compareSubclasses(all, { first: pick.value, hero: getState().character, index: i, look: CLASSES[id]?.id,
          onPick: (value) => { pick.value = value; show(value); } })) }, 'Compare two subclasses'),
      el('p', { class: 'fine' },
        'This is part of who they are. Changing it later is done in Build.'))];
  });
}

/** What they chose, and the picks a rest lets them change. */
function madeChoicesPanel(d) {
  const made = (d.choices || []).filter((c) => c.value);
  if (!made.length) return null;
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'What you chose'));
  const label = (c) => c.options.find((o) => o.key === c.value)?.label || c.value;
  const list = el('dl', { class: 'facts' });
  const open = [];
  for (const group of grouped(made)) {
    const head = group[0].groupName || group[0].name;
    if (!group[0].changes) {
      list.append(el('dt', {}, head), el('dd', {}, group.map(label).join(', ')));
      continue;
    }
    open.push(el('div', { class: 'choice' }, el('h4', {}, `${head} (can change on a rest)`),
      group.map((c) => choiceField(c, d, async (v) => {
        await saveCharacter((next) => setChoice(next, c, v));
        draw();
      }).pick)));
  }
  if (list.children.length) panel.append(list);
  panel.append(...open);
  return panel;
}

/**
 * Each power keeps its own cut of stone, so colour is never the only thing
 * that tells two of them apart. One that is not named here takes a cut from
 * its name, and so keeps it.
 */
const CUT = {
  Rage: 3, 'Second Wind': 4, 'Action Surge': 2, 'Focus Points': 0, 'Channel Divinity': 3,
  'Wild Shape': 4, 'Bardic Inspiration': 0, 'Lay On Hands': 4, 'Sorcery Points': 2,
  "Hunter's Mark": 2, 'Arcane Recovery': 1, 'Magical Cunning': 2, 'Innate Sorcery': 4,
};
const cutOf = (name) => CUT[name] ?? [...name].reduce((n, ch) => n + ch.charCodeAt(0), 0) % 5;

/**
 * Stones to spend, and beside each spent one the way back. The chart draws
 * the row and spends; the +1 is ours, because a slip of the thumb has to be
 * one tap to undo. `items` are { label, left, max, note, cut, colour, spend,
 * back }; spend answers false when nothing was spent.
 */
function stones(id, items, cls = '') {
  const fig = gems({ id, title: '', items, onSpend: (it) => it.spend() });
  fig.classList.add('stones');
  if (cls) fig.classList.add(cls);
  [...fig.querySelectorAll('.gem-row')].forEach((row, i) => {
    const it = items[i];
    const line = el('div', { class: 'stone-line' });
    row.replaceWith(line);
    line.append(row);
    if (it.left < it.max) {
      line.append(el('button', {
        type: 'button', class: 'stone-back', 'aria-label': `Give back one: ${it.label}`,
        title: 'Give one back', onClick: it.back,
      }, '+1'));
    }
  });
  return fig;
}

function slotStones(sc, id) {
  const items = sc.slots.map((max, i) => {
    const lvl = i + 1;
    const made = Number(sc.made?.[lvl]) || 0;
    return { id: `slot-${lvl}`, label: `Level ${lvl}`, note: made ? `${made} made, until a Long Rest` : null, left: max - (sc.slotState[lvl] || 0), max,
      cut: 1, colour: '--accent-2', spend: () => spendSlot(lvl, false), back: () => slotBack(lvl) };
  }).filter((it) => it.max > 0);
  if (sc.pact) {
    items.push({ id: 'pact', label: `Level ${sc.pact.lvl} pact`, left: pactLeft(sc), max: sc.pact.n, cut: 2,
      colour: '--accent-text', spend: () => spendSlot(sc.pact.lvl, true), back: () => slotBack(null) });
  }
  return stones(id, items, 'is-slots');
}

/** "Spell slots, 9 of 22 left": the one number a caster keeps in their head. */
function slotHead(sc) {
  const all = sc.slots.reduce((n, max) => n + max, 0) + (sc.pact?.n || 0);
  const left = sc.slots.reduce((n, max, i) => n + max - (sc.slotState[i + 1] || 0), 0) + pactLeft(sc);
  return el('h4', { class: 'slot-head' }, 'Spell slots', el('span', {}, `${left} of ${all} left`));
}

/** Everything this hero can run out of, and the stances they can be in. */
function spendPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'What you can spend'));
  const sc = d.spellcasting;
  const slots = sc && (sc.slots.some(Boolean) || sc.pact);

  if (d.resources.length) {
    panel.append(stones('play-spend', d.resources.map((r) => ({
      id: r.name, label: r.name, left: r.current, max: r.max,
      note: [r.most > 1 && r.most < r.max ? `${r.most} at once` : null, r.die ? `each a ${r.die.replace(/^1(?=d)/, '')}` : null, r.shortRest ? `${r.shortRest} back on a short rest`
        : r.recharge === 'short' ? 'Back on a short rest' : 'Back on a long rest'].filter(Boolean).join(' · '),
      cut: cutOf(r.name), colour: '--accent-text',
      spend: () => (r.gives ? recover(r) : r.die || r.most > 1 ? spendMany(r) : spendResource(r, 1)),
      back: () => spendResource(r, -1),
    }))));
    panel.append(fontButton(d, draw) || '', handsButton(d, draw) || '');
  }
  if (d.tablePools) {
    panel.append(stones('play-table-pools', d.tablePools.map((p) => ({ id: p.key, label: p.name, left: p.current, max: p.max,
      note: ['Table rule', { short: 'Back on a short rest', long: 'Back on a long rest', level: 'Back with a new level', never: 'They do not come back' }[p.back]].join(' \u00b7 '),
      cut: cutOf(p.name), colour: '--accent-text', spend: () => usePool(p, 1), back: () => usePool(p, -1) }))));
  }
  if (slots) panel.append(slotHead(sc), slotStones(sc, 'play-slots'));

  for (const t of d.toggles) {
    const active = d.toggleState[t.key] ?? t.default;
    panel.append(el('div', { class: 'stance' }, el('h4', {}, t.name),
      t.from && t.from !== t.name ? el('small', {}, t.from) : null,
      el('div', { class: 'joined', role: 'group', 'aria-label': t.name },
        (t.options || []).map((o) => el('button', {
          type: 'button', 'aria-pressed': String(active === o.key), onClick: () => setToggle(t.key, o.key),
          disabled: Boolean(t.blocked) && active !== o.key,
        }, o.label))),
      t.blocked || acts.stanceSays(t) ? el('small', {}, t.blocked || acts.stanceSays(t)) : null));
  }
  if (!d.resources.length && !slots && !d.toggles.length && !d.tablePools) {
    panel.append(el('p', { class: 'muted' },
      'Nothing to count yet. The first powers that run out arrive with the next levels.'));
  }
  return panel;
}

/** Spend one of the table's own points, or give it back. The app counts it; what it does is played. */
async function usePool(p, n) {
  let left = null;
  const saved = await saveWorked((c, d) => {
    const now = (d.tablePools || []).find((x) => x.key === p.key);
    if (!now || now.current < n) throw new Error(`No ${p.name} left`);
    left = Math.min(now.max, now.current - n);
    c.resourceState = { ...(c.resourceState || {}), [p.key]: left };
  });
  if (!saved) return false;
  if (n > 0) {
    sfx.play('spend-point');
    await log('resource_spent', { resource: p.name, amount: n });
    toast(p.use || p.says || `${p.name}: ${left} left`, 'ok');
  }
  draw();
  return true;
}

/** How many of a pool that is spent by the handful, and the dice when it is a pool of dice. */
async function spendMany(r) {
  const most = Math.min(r.current, r.most || r.current, 10);
  const pick = most < 2 ? most && '1' : await actionSheet({ title: `Spend ${r.name}: how many?`,
    actions: Array.from({ length: most }, (_, i) => ({ id: String(i + 1), label: r.die ? `${i + 1} (${r.die.replace(/^1(?=d)/, i + 1)})` : String(i + 1) })) });
  const n = Number(pick);
  if (!n || !await spendResource(r, n)) return false;
  if (r.die) {
    const got = roll(r.die.replace(/^1(?=d)/, n));
    tellSpell({ label: r.name, total: got.total, faces: got.rolls.flatMap((g) => g.values), extra: `on ${got.expr}`, why: null });
  }
  return true;
}

async function spendResource(r, amount) {
  if (amount > 0) return useFeature(r.name, { name: r.name, n: amount });
  forgetTry();
  await saveCharacter((c) => {
    const state = { ...(c.resourceState || {}) };
    const cur = state[r.name] ?? r.max;
    state[r.name] = Math.max(0, Math.min(r.max, cur - amount));
    c.resourceState = state;
    return c;
  });
  forgetTry();          // and again: a cast before it in the queue may only have failed now
  draw();
  return true;
}

/** Magical Cunning and its kind: use it, and the slots or points are back. */
async function recover(r) {
  let res;
  const saved = await saveWorked((c, d) => {
    res = useRecovery(c, d, r.name);
    if (res.error) throw new Error(res.error);
    Object.assign(c, res.patch);
  });
  if (!saved) return false;
  for (const ev of res.events) await log(ev.type, ev.payload);
  toast(`${r.name}: ${res.back} back`, 'ok');
  draw();
  return true;
}

async function setToggle(key, value) {
  if (await stand(key, value)) toast(`${key}: ${value}`);
  draw();
}

/* ------------------------------------------------------------------ */

/** What a spell does, written in only when somebody opens it. */
function spellName(s) {
  const box = el('details', { class: 'spell-name', 'data-keep': `spell:${s.id}`, 'data-opened': 'false' });
  box.append(el('summary', {}, art('schools', String(s.school || '').toLowerCase()), el('strong', {}, s.name),
    el('small', {}, [s.level === 0 ? 'Cantrip' : `Level ${s.level}`, s.school?.toLowerCase(),
      s.concentration ? 'concentration' : '', s.ritual ? 'ritual' : ''].filter(Boolean).join(', '))));
  box.addEventListener('toggle', () => {
    if (!box.open || box.children.length > 1) return;
    box.append(el('div', { class: 'spell-text' },
      el('p', { class: 'fine' }, [s.castingTime, s.range, s.duration].filter(Boolean).join(' · ')),
      otherTime(s) ? el('p', { class: 'fine' }, otherTime(s)) : null,
      el('p', { class: 'fine' }, `Casting needs: ${castNeeds(s)}`), conditionLinks(s),
      el('div', { html: md(s.text || 'No text came with this spell.') }),
      s.higherLevel ? el('div', { html: md(`_At higher levels:_ ${s.higherLevel}`) }) : null));
  });
  return box;
}

/** What stands in the book and is not found here. */
function lostLines(lost) {
  if (!lost.length) return [];
  if (allSpells?.partial) {
    return [el('p', { class: 'muted' }, 'Your homebrew spells could not be read just now, so '
      + `${lost.length === 1 ? 'one is' : `${lost.length} are`} missing from this list. They are still in your book.`),
    el('button', { class: 'act ghost small', type: 'button', onClick: async () => { await readOwnSpells(); draw(); } }, 'Look again')];
  }
  return [el('p', { class: 'muted' }, `Chosen, but not found here: ${lost.join(', ')}. `
    + 'A homebrew spell that was removed leaves its place in the book. Take it out in Build, under Spellbook.')];
}

function spellPanel(d) {
  const sc = d.spellcasting;
  const { byId, byName, lost } = spellsOf(d);

  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Spellcasting'));
  const casters = d.saveDcs.filter((x) => x.spells);
  // What a feat gives goes by its own ability, beside the class's or alone.
  const blocks = [...casters, ...(sc.gifts || []).filter((g) => !casters.some((x) => x.ability === g.ability))
    .map((g) => ({ ...g, name: g.from }))];
  for (const x of blocks.length ? blocks : [{ ...sc, name: '' }]) {
    if (blocks.length > 1) panel.append(el('div', { class: 'eyebrow' }, x.name));
    panel.append(el('div', { class: 'spell-facts' },
      figure('Save DC', x.saveDc), figure('To hit', sign(x.attackBonus)),
      figure('Cast with', x.ability.toUpperCase())));
  }
  // With two DCs on the page, each spell says which one is its own.
  const dcChip = (s) => (blocks.length > 1
    ? el('span', { class: 'chip' }, `DC ${acts.castingFor(d, s).saveDc}`) : null);
  if (sc.slots.some(Boolean) || sc.pact) panel.append(slotHead(sc), slotStones(sc, 'spell-slots'));

  const damageChip = (s) => {
    const plus = (sc.damageBonuses || []).filter((b) => b.spell === s.name
      || (s.level === 0 && ofClass(s, b.cantripsOf)));
    const n = plus.reduce((sum, b) => sum + b.bonus, 0);
    return n ? el('span', { class: 'chip ok', title: plus.map((b) => b.from).join(', ') },
      `${sign(n)} damage`) : null;
  };

  // How it can be cast. A warlock with a second caster class has two kinds of
  // slot and either will do, so when both would the choice is theirs.
  const castButtons = (s, granted) => {
    const gear = gearLack(s, d);
    if (gear?.shut) return [el('button', { class: 'act small', type: 'button', disabled: true, 'data-keep': `cast:${s.id}:Cast`, title: gear.says }, 'Cast'), el('small', { class: 'fine is-warn' }, gear.says)];
    const add = (label, how, quiet = false) => el('button', {
      class: `act small${quiet ? ' ghost' : ''}`, 'data-keep': `cast:${s.id}:${label}`, onClick: () => cast(s, how),
      // Said plainly rather than left to fail: there is no slot for it.
      disabled: label === 'Cast' && s.level > 0 && !pickSlot(sc, s.level),
    }, label);
    if (granted?.atWill && s.level) return [add('Cast free', { free: true })];
    // A class that pays with points. The slots of another class pay for what is in that one's book.
    const by = pointsOf(d, s);
    const cost = by?.cost(s.level);
    if (by) {
      const lack = pointsLack(d, s);
      const paid = [el('button', { class: 'act small', 'data-keep': `cast:${s.id}:points`, disabled: Boolean(lack), title: lack,
        onClick: () => cast(s, { points: true }) }, cost ? `Cast (${pointWords(by, cost)})` : 'Cast'),
      lack ? el('small', { class: 'fine' }, lack) : null].filter(Boolean);
      if (!sc.prepared.includes(s.id) || !pickSlot(sc, s.level)) return paid;
      return [...paid, add('Cast', {}, true)];
    }
    const pool = granted?.pool && d.resources.find((r) => r.name === granted.pool);
    const out = [];
    if (pool && pool.current > 0) out.push(add('Cast free', { pool: pool.name }));
    const both = s.level && sc.slots.length && pickSlot({ ...sc, slots: [] }, s.level)
      && pickSlot({ ...sc, pact: null }, s.level);
    if (both) out.push(add('Cast', { pact: false }), add('Cast (pact)', { pact: true }));
    else if (!out.length || pickSlot(sc, s.level)) out.push(add('Cast', {}, out.length > 0));
    return out;
  };

  const section = (label, list, granted) => {
    if (!list.length) return;
    panel.append(el('h4', { class: 'spell-head' }, label));
    for (const s of [...list].sort((a, b) => a.level - b.level || a.name.localeCompare(b.name))) {
      // The buttons stand in the row itself: the row is what names them.
      panel.append(el('div', { class: 'spell' }, spellName(s), dcChip(s), damageChip(s),
        castButtons(s, granted.get(s.name)), gearLack(s, d)?.shut ? null : ritualButton(d, s, cast)));
    }
  };
  const named = (ids) => ids.map((id) => byId.get(id)).filter(Boolean);
  const granted = new Map(sc.alwaysPrepared.map((s) => [s.name, s]));
  section('Cantrips', named(sc.known), granted);
  section('Prepared', named(sc.prepared), granted);
  if (sc.budget && !sc.known.length && !sc.prepared.length) {
    panel.append(el('p', { class: 'muted' },
      'No spells chosen yet - pick them in Build, under Spellbook.'));
  }

  // Prepared by a feature rather than picked. Castable like any other: they
  // were a row of names nobody could cast from.
  section(casters.length ? 'Always prepared' : `From ${[...new Set(sc.alwaysPrepared.map((s) => s.from))].join(' and ')}`, [...granted.keys()].map((n) => byName.get(n)).filter(Boolean), granted);
  panel.append(...lostLines(lost));
  return panel;
}

/** How to cast a granted spell without a slot, or null: at will, or its pool. */
function freeCast(d, name) {
  const granted = d.grantedSpells.find((s) => s.name === name);
  if (granted?.atWill) return { free: true };
  const pool = granted?.pool && d.resources.find((r) => r.name === granted.pool);
  return pool?.current > 0 ? { pool: pool.name } : null;
}

/** A tap on a slot's stones: it is spent on something unnamed. */
async function spendSlot(level, pact) {
  forgetTry();
  const saved = await saveWorked((c, d) => {
    const { error, events, ...spent } = engineUseSlot(c, d, level, { pact });
    if (error) throw new Error(error);
    Object.assign(c, spent);
  });
  forgetTry();
  if (!saved) return false;
  await log('spell_cast', { level, slotUsed: true });
  draw();
  return true;
}

/**
 * The slip of a thumb, undone: one slot of this level back, or a pact slot.
 * The casting was no casting, so this turn has not had its slot either.
 */
async function slotBack(level) {
  forgetTry();
  await saveCharacter((c) => giveSlotBack(c, level));
  forgetTry();
  draw();
}

/** Every Cast button there is: see cast.js. */
const cast = (spell, how = {}) => castSpell(spell, how, {
  rollMode: takeRollMode, rolled: tellSpell, tell, draw, gift: giftOf, fx: () => fx });

/** One thing a spell rolled, on the card and in the table's dice. */
function tellSpell(one) {
  if (one.d20) {
    const card = tellTable('spell', one.label, one.d20, one.hold ? null : one.extra, one.why);
    if (one.hold) damageStep(card, { what: one.label.replace(/ to hit$/, ''), crit: one.crit, hero: getState().characterId, ...one.hold });
    return;
  }
  // Damage is not a d20. Its faces stay off the record, where a 6 on a d6
  // would be counted among the d20s.
  const model = cardModel({ label: one.label, roll: { total: one.total ?? 'Save' }, extra: one.extra, why: one.why });
  showCard({ ...model, faces: one.faces.length > 12 ? [] : one.faces.map((v) => ({ v, used: true })) });
  if (one.total !== null) logAfter('roll', safeRollPayload({ kind: 'spell', label: one.label, total: one.total }));
}

/* ------------------------------------------------------------------ */

function featuresPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Features'));
  if (d.unmappedFeatures) {
    panel.append(el('p', { class: 'fine' },
      'The marked ones are counted for you on this sheet, or have a button. The others you play from their text.'));
  }
  for (const f of d.features) {
    const cards = d.actions.filter((a) => a.card && a.from === f.name);
    const counted = (f.effects || []).some((e) => e.type !== 'narrative_only' && !e.card && !e.made);
    panel.append(el('details', { class: 'feature', 'data-keep': `feature:${f.level}:${f.name}`, 'data-opened': 'false',
      // Some of them are for others: a paladin's aura, a stunning strike.
      onToggle: (e) => { const at = e.currentTarget; if (at.open) needEffects().then((m) => m.giveAt(at, f.name, fightNow(), () => useFeature(f.name, m.costOf(f.name, getState().derived))), () => {}); } },
      el('summary', {}, el('span', { class: 'feature-level' }, f.origin === 'Table rule' ? 'Table' : `Level ${f.level}`),
        el('strong', {}, f.name),
        f.origin === 'Table rule' ? el('small', { class: 'feature-from' }, f.origin) : null,
        counted || cards.length ? el('span', { class: 'feature-counted' }, counted ? 'counted' : 'has a button') : null),
      cards.map((a) => cardRow(a, d, { named: cards.length > 1 })),
      el('div', { class: 'feature-text', html: md(f.text || '') })));
  }
  if (!d.features.length) panel.append(el('p', { class: 'muted' }, 'None yet. The first ones come with a class.'));
  return panel;
}

/**
 * The books of gear, read once for a pack that holds something magic nobody
 * has yet said the make of. Without them the pack is as it always was.
 */
let books = null;
let reading = null;
const readBooks = () => {
  reading ||= smithy().then((b) => { books = b; return b; }).catch(() => { reading = null; return null; });
  return reading;
};

/** "Which weapon?": puts what was picked in the place of the bare entry. */
async function sayWhich(it) {
  const made = await askMade(it, books);
  if (!made || made === it) return;
  await saveCharacter((c) => {
    const i = c.inventory.findIndex((x) => x.id === it.id);
    // As it is now: it may have been equipped, or attuned to, meanwhile.
    if (i >= 0) c.inventory[i] = { ...c.inventory[i], ...made, equipped: c.inventory[i].equipped, attuned: c.inventory[i].attuned };
    return c;
  });
  toast(`${made.name} is ready to equip`, 'ok');
  draw();
}

function inventoryPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Inventory'));
  // Which worn things are in the numbers above, said beside each name.
  const counts = countedWords({ inventory: d.inventory }, d.itemEffects);
  const over = d.attuned - d.attunementLimit;
  const full = d.capacity > 0 ? Math.min(1, d.carried / d.capacity) : 0;
  const load = el('span', { class: `load${full > 0.66 ? ' is-heavy' : ''}`, 'aria-hidden': 'true' }, el('span', {}));
  load.firstChild.style.width = `${(full * 100).toFixed(0)}%`;
  panel.append(el('div', { class: 'pack-top' },
    el('div', {}, el('small', {}, 'Purse'), el('strong', {}, fromCopper(d.copper))),
    el('div', {}, el('small', {}, 'Carrying'), el('strong', {}, `${d.carried} of ${d.capacity} lb`), load,
      d.encumbrance && !/^(none|unencumbered|ok)$/i.test(d.encumbrance)
        ? el('div', { class: 'fine' }, cap(d.encumbrance)) : null),
    el('div', {}, el('small', {}, 'Attuned'), el('strong', {}, `${d.attuned} of ${d.attunementLimit}`),
      over > 0 ? el('div', { class: 'fine' }, `${over === 1 ? 'One' : over} more than this table allows. Nothing is taken off.`) : null)));

  if (getState().characterId) panel.append(tradesOf(getState().characterId));
  if (!d.inventory.length) panel.append(el('div', { class: 'art-none' }, scene('empty', 'empty-pack'), el('p', { class: 'muted' }, 'Nothing carried. Visit the Market.')));
  // The books say what each thing is, and what a magic one is made on.
  if (!books && d.inventory.length) {
    readBooks().then((b) => { if (b && panel.isConnected) draw(); });
  }
  for (const it of d.inventory) {
    const n = it.qty || 1;
    const could = books && unmade(it, books);
    panel.append(el('div', { class: `item${it.equipped ? ' is-on' : ''}` }, itemArt(it),
      el('div', { class: 'item-name' }, el('strong', {}, it.name), n > 1 ? ` x${n}` : '',
        it.weight ? el('small', {}, String(it.weight).replace(/^([\d./ ]+)$/, '$1 lb')) : null,
        it.bonus && it.attunement && !it.attuned ? el('small', {}, `+${it.bonus} once attuned`) : null,
        counts[it.id] ? el('small', { class: 'item-counted' }, counts[it.id]) : null,
        isVeiled(it) ? el('small', { class: 'item-unsaid' }, `${UNSAID}.`) : null,
        wearWords(it), ...grownLines(it)),
      could ? el('button', { class: 'act small', onClick: () => sayWhich(it) },
        could.bases.length > 1 || could.entries.length > 1 ? `Which ${could.what}?` : `Use as ${could.what === 'weapon' ? 'a weapon' : 'armour'}`) : null,
      el('label', { class: 'item-on' }, el('input', {
        type: 'checkbox', checked: Boolean(it.equipped), 'aria-label': `${it.name} equipped`,
        onChange: async () => {
          await saveCharacter((c) => {
            const target = c.inventory.find((x) => x.id === it.id);
            if (target) target.equipped = !target.equipped;
            return c;
          });
          draw();
        },
      }), 'Equipped'),
      needsAttunement(it) || it.attuned ? el('button', {
        class: `act small${it.attuned ? '' : ' ghost'}`, 'aria-pressed': String(Boolean(it.attuned)),
        onClick: () => attune(it),
      }, it.attuned ? 'Attuned' : 'Attune') : null,
      useRow(it, d, draw),
      wearRow(it, draw),
      el('button', {
        class: 'act ghost small', 'aria-label': `Drop ${it.name}`, onClick: () => dropItem(it),
      }, 'Drop'),
      aboutItem(`pack:${it.id}`, it, books, { onNote: (words) => noteItem(it, words) })));
  }
  panel.append(findRow());
  return panel;
}

/** What the holder knows of a thing, in their own words. Empty takes the note away. */
async function noteItem(it, words) {
  await saveCharacter((c) => {
    const mine = (c.inventory || []).find((x) => x.id === it.id);
    if (!mine) return c;
    if (words) mine.note = words.slice(0, 600); else delete mine.note;
    return c;
  });
  toast(words ? `Your note on ${it.name} is kept` : `Your note on ${it.name} is gone`, 'ok');
  draw();
}

/** Something found, given or looted, that no shop sold. */
function findRow() {
  const what = el('input', {
    type: 'text', placeholder: 'A silver key', 'aria-label': 'Something you found',
    'data-keep': `${getState().characterId}:found`,
  });
  return el('div', { class: 'found' },
    el('span', { class: 'eyebrow' }, 'Found something'), what,
    el('button', {
      class: 'act ghost',
      onClick: async () => {
        const name = what.value.trim();
        if (!name) { toast('Say what it is first', 'warn'); return; }
        // A sword is a sword, with its dice, when a book has one by that name.
        const b = await readBooks();
        const known = b && byName(name, b);
        const { entry } = known || {};
        const item = known?.item || (entry ? await askMade(carry({ ...entry, kind: 'magic' }), b) : carry({ name }));
        if (!item) return;
        what.value = '';
        await saveCharacter((c) => {
          c.inventory = [...(c.inventory || []), item];
          return c;
        });
        await logAfter('item_gained', { items: [item.name] });
        draw();
      },
    }, 'Add it'));
}

/* ------------------------------------------------------------------ */
/* tonight                                                             */
/* ------------------------------------------------------------------ */

// Only what the two charts count, so a long campaign's log is not carried to
// a phone for the sake of one fold: these types, and one day of them.
const COUNTED = ['session_start', 'session_end', 'damage_dealt', 'damage_taken', 'healed',
  'roll', 'attack', 'death_save'];
let tonight = null;       // { id, night, dice } as last worked out

/**
 * This hero's own evening. Asked for only when the fold is opened, and the
 * last answer stands while a fresh one is on its way, so nothing jumps.
 */
function tonightFold(d, open = false) {
  const { character } = getState();
  const box = el('div', { class: 'tonight-body' });
  const paint = () => {
    const now = tonight?.id === character.id ? tonight : null;
    if (!now) return;
    box.replaceChildren(now.night(), now.dice());
    box.classList.add('is-read');
  };
  const read = async () => {
    const campaign = { id: getContext().campaignId || character.campaignId || null };
    // One evening is within a day. inRange() finds where it begins.
    const events = await db.queryEvents({ type: COUNTED,
      since: new Date(Date.now() - 24 * 3600 * 1000).toISOString(),
      ...(campaign.id ? { campaignId: campaign.id } : {}) }).catch(() => null);
    if (!events || !box.isConnected) return;
    const ctx = { heroes: [{ id: character.id, name: d.name }], who: [character.id], range: 'tonight',
      ...(campaign.id ? { campaign } : { everything: true }) };
    const hurt = buildMetric('damage', events, ctx);
    const rows = hurt.series.map((q, i) => ({ id: q.label, label: q.label, value: q.values[0],
      colour: `--chart-${i + 1}` }));
    const any = rows.some((r) => r.value);
    const luck = buildMetric('d20', events, ctx);
    tonight = { id: character.id,
      night: () => bars({ id: 'tonight-blows', title: 'Your blows', rows: any ? rows : [],
        note: 'As it landed, after resistance.',
        empty: 'No blows with your name on them tonight. Long may it last.' }),
      dice: () => chart(luck, { id: 'tonight-dice', title: 'Your d20s',
        empty: 'You have not rolled a d20 tonight.', note: '' }) };
    paint();
  };
  const fold = el('details', { class: 'fold tonight', open: open || null, 'data-keep': 'fold:tonight', 'data-opened': String(open) });
  fold.append(el('summary', {}, 'Tonight', el('span', { class: 'fold-said' }, 'your blows and your luck')), box);
  fold.addEventListener('toggle', () => { if (fold.open) { paint(); read(); } });
  return fold;
}

async function attune(it) {
  const had = Boolean(it.attuned);
  // The books say who may attune to a thing ("by a Paladin"). Ending one asks nobody.
  const read = had ? null : books || await readBooks();
  const note = read ? entriesNamed(it.magic || it.name, read.items)[0]?.attunementNote || '' : '';
  let moved = false;
  const saved = await saveWorked((c, d) => {
    const item = c.inventory.find((x) => x.id === it.id);
    moved = Boolean(item) && Boolean(item.attuned) === had;
    if (!moved) return;
    if (!had) {
      const may = canAttune(c, item, d, note);
      if (!may.ok) throw new Error(may.says);
    }
    item.attuned = !had;
  });
  if (!saved || !moved) return;
  if (!had) await log('attuned', { item: it.name });
  toast(had ? `No longer attuned to ${it.name}` : `Attuned to ${it.name}`, 'ok');
  draw();
}

async function dropItem(it) {
  let gone = false;
  await saveCharacter((c) => {
    const i = c.inventory.findIndex((x) => x.id === it.id);
    gone = i >= 0;
    if (!gone) return c;
    const n = c.inventory[i].qty || 1;
    if (n > 1) c.inventory[i].qty = n - 1; else c.inventory.splice(i, 1);
    return c;
  });
  if (gone) await log('item_lost', { item: it.name });
  draw();
}

