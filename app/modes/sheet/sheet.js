/**
 * Play mode - the live character sheet.
 *
 * Everything clickable rolls, and every roll logs. That is the point: the
 * Chronicle is only rich because the sheet is honest about what happened.
 */

import { cap, getState, el, inWords, sign, md, toast, keeping, whenTyped } from '../../core/store.js';
import { describe, log, logAfter, newFeatures, getContext } from '../../core/events.js';
import { carry } from '../shop/stock.js';
import { askMade, byName, smithy, unmade } from '../shop/magic.js';
import { fmt, rollOwn } from '../../core/dice.js';
import {
  shortRest as engineShortRest, longRest as engineLongRest, OUTLASTS_A_NIGHT,
  useSlot as engineUseSlot, slotForSpell, pickSlot, pactLeft, useRecovery,
  suggestHitDice, gainTemp, setExhaustion, conditionEnds, savesDue, startConcentration,
} from '../../core/engine.js';
import * as acts from '../../core/heroacts.js';
import { asInBook, bookEntry, howLong, isBare, itemState, needsMaking, rulesOn } from '../../core/items.js';
import { readRolls, tiltWords } from '../../core/tilts.js';
import { bringing } from '../../core/given.js';
import { payFor, planSpell, planWords, rollSpell, slotChoices } from '../../core/spellcast.js';
import {
  ABILITIES, ABILITY_NAMES, fromCopper, CONDITIONS, isExhaustion,
} from '../../core/rules2024.js';
import { compendiumWithCustom, dataFile, db } from '../../core/db.js';
import { buildMetric } from '../../core/chartdata.js';
import { otherSpeeds, setChoice } from '../../core/derive.js';
import { skillLines } from '../../core/feats.js';
import { saveCharacter, saveWorked, adjustHp as shellAdjustHp, go } from '../../app.js';
import * as session from '../../core/session.js';
import { tradesOf } from '../../ui/trade.js';
import { actionSheet, tabs, askSheet } from '../../ui/kit.js';
import { abilityShape, bars, draw as chart, flask, gems } from '../../ui/charts/index.js';
import { classOf, crest, otherClasses } from '../../ui/classes.js';
import { cardModel, pushRollCard } from '../../ui/components/rollcard.js';
import { damageKind } from '../../ui/ribbon.js';
import { armed, rollModeBar, takeRollMode } from './rollmode.js';
import { addedDice, deathAfterAll, extrasBar, newTap, offerDice, oneAtATime, secondTap, stand, swing } from './extras.js';
import { safeRollPayload } from '../../ui/components/dicerail.js';
import * as live from '../../core/live.js';
import {
  LIVE_KINDS, refreshLive, refreshFeeds, railPanels, isMyTurn, liveRecord,
} from '../../ui/components/liveside.js';

export const title = 'Play';

let container = null;
let unsubscribe = null;
// Which tab is open. Module-level so switching to Combat and back does not
// lose your place; a reload starts at Overview, which is also what the UI
// tests rely on (every frozen string lives there).
let tab = 'overview';

/** Roll what the hero's own numbers say, with the armed mode. */
const rollNow = (own) => rollOwn(own, takeRollMode());

/**
 * One roll, three audiences: the card for this screen, the journal line for
 * the Chronicle, and a `roll` event for the shared dice rail - allow-listed,
 * because the event stream reaches every seat at the table. `settle` puts
 * right what hung on the total when a die is added to it, see offerDice().
 */
function tellTable(kind, label, r, extra = null, why = null, because = [], settle = undefined) {
  const card = showCard(cardModel({ label, roll: r, extra, why: [why, because.join(', ')].filter(Boolean).join(' · ') || null }));
  offerDice(card, { kind, label, total: r.total, settle }, draw);
  log('roll', safeRollPayload({
    kind,
    label,
    faces: r.faces,
    nat: r.nat,
    total: r.total,
    advantage: r.advantage,
    disadvantage: r.disadvantage,
    crit: r.isCrit,
    fumble: r.isFumble,
  }));
}

function showCard(model) {
  const card = pushRollCard(model);
  const seat = session.colourOf(getState().characterId);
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

export async function render(root) {
  container = root;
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

  // Redraw when the DM moves the fight on. Drop the previous listener
  // first: this mode is re-rendered on every mode switch, and stacking
  // them paints this screen over whatever replaced it.
  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe(LIVE_KINDS, async (news) => {
    if (container?.dataset.rendered !== 'sheet') {
      unsubscribe?.(); unsubscribe = null; return;
    }
    if (live.onlyEvents(news)) { refreshFeeds(container); return; }
    await refreshLive(news).catch(() => {});
    // Only the side panels: the hero's own numbers move when the hero or the
    // table does, and the shell renders this screen again for both (app.js).
    // A render still on its way will draw this, and put back what was typed.
    // Drawing first showed the box at its starting 5 for a moment, and a tap
    // in that moment took 5 damage instead of the number typed.
    if (container === drawn) { (redrawRail || draw)(); if (redrawRail) countDown(); }
  });
}

/** The rules' spells with this table's own behind them, once a hero needs one. */
let allSpells = null;

/**
 * The spells of this hero: {byId, byName, lost}. A name two spells share is the
 * rules' own, and `lost` is what is written in the book and is nowhere to be found.
 */
function spellsOf({ spellcasting: sc }) {
  const list = allSpells || getState().compendium?.spells || [];
  const byId = new Map(list.map((s) => [s.id, s]));
  const byName = new Map([...list].reverse().map((s) => [s.name, s]));
  return { byId, byName, lost: [...sc.known, ...sc.prepared].filter((id) => !byId.has(id)),
    missing: sc.alwaysPrepared.some((s) => !byName.has(s.name)) };
}

/** Homebrew spells are asked for only when the rules do not know one: most heroes wait for nothing. */
async function readOwnSpells() {
  const { derived } = getState();
  allSpells = null;
  if (!derived?.spellcasting) return;
  const { lost, missing } = spellsOf(derived);
  if (lost.length || missing) allSpells = await compendiumWithCustom('spells');
}

/**
 * The sheet, and beside it the table it is being played at.
 *
 * The character and the fight used to be two screens, so the cause of a
 * thing and its effect were never visible together - you rolled here and
 * walked to Party to find out what it did. The rail fixes that by carrying
 * the live table alongside, the same shape the DM's Stage already uses.
 *
 * The rail is appended AFTER the character, always. The gym reads the first
 * `main input[type=number]` as the damage field and uses "Adjust HP" to
 * know this screen is loaded; putting anything with a number input above
 * the vitals breaks four flows at once. On a phone the fight belongs on top
 * when it is your turn - that is done with CSS `order`, never by moving it
 * up the document.
 */
function draw() { keeping(container, paint); }

function paint() {
  const { character, derived } = getState();
  container.innerHTML = '';
  redrawRail = null;
  effectsAt = null;
  if (!character || !derived) {
    container.append(el('div', { class: 'empty' },
      'No character selected. Build one first.'));
    container.append(el('div', { class: 'btnrow' },
      el('button', { class: 'act', onClick: () => go('build') }, 'Go to Build')));
    return;
  }

  // The cockpit: the character in the middle, the table beside it. At 980px
  // and below the grid collapses to one column and the rail falls under the
  // sheet, which is the phone case and the common one.
  const cockpit = el('div', { class: 'cockpit' });
  const main = el('div', { class: 'cockpit-main' });
  const rail = el('div', { class: 'cockpit-rail' });
  cockpit.append(main, rail);
  container.append(cockpit);

  // Overview keeps everything a turn needs - vitals, attacks, what can be
  // spent, abilities, skills - so mid-fight play never crosses a tab.
  main.append(tabs({
    items: [
      { id: 'overview', label: 'Overview' },
      { id: 'spells', label: 'Spells' },
      { id: 'features', label: 'Features' },
      { id: 'inventory', label: 'Inventory' },
    ],
    active: tab,
    onSelect: (id) => { tab = id; draw(); },
  }));

  // Armed is armed wherever you are: the act bar and the spells roll from
  // other tabs, and advantage nobody can see is a wrong roll.
  if (tab !== 'overview' && armed()) main.append(rollModeBar());
  // So is a save that is due.
  if (tab !== 'overview' && savesDue(character).length) main.append(focusLine(derived));

  // Beside the sheet there is a column, and out of a fight it is empty.
  const roomy = tab === 'overview' && window.matchMedia('(min-width: 981px)').matches
    && !(session.isOpen() && !session.isDm());

  if (tab === 'overview') {
    // A waiting grant is the one piece of DM state a player must not miss.
    const cap = session.isOpen() && !session.isDm()
      ? session.myGrant(character.id) : null;
    if (cap !== null) {
      main.append(el('div', { class: 'panel accent rivets' },
        el('span', { class: 'lvl accent' }, 'Level up'),
        el('p', { class: 'said' },
          `The DM has granted a level-up - you can reach level ${cap}.`),
        el('button', { class: 'act', onClick: () => go('build') }, 'To the forge')));
    }
    // Nothing with a number input may come before the damage field, which is
    // on the hero's own panel: the first one on this screen is the damage.
    // What is on them comes first. What they hold for others can wait below.
    const laid = effectsPanel();
    const first = character.effects?.some((e) => !e.over);
    main.append(...(first ? [laid, heroPanel(derived)] : [heroPanel(derived), laid]));
    // What is still to be chosen can wait for a quiet moment, and an attack
    // cannot, so it stands below the attacks with a way down to it.
    const undecided = choicesPanel(derived, skillLines(character, derived, getState().compendium?.classes));
    if (undecided) {
      undecided.id = 'still-to-choose';
      main.append(el('button', { class: 'act ghost small to-choose', type: 'button',
        onClick: () => undecided.scrollIntoView({ block: 'start' }) }, 'You have choices still to make'));
    }
    main.append(rollModeBar(), oddsSwitch());
    main.append(el('div', { class: 'play-columns' },
      el('div', {}, attacksPanel(derived), spendPanel(derived), defencesPanel(derived)),
      el('div', {}, abilitiesPanel(derived), skillsPanel(derived))));
    main.append(...subclassPanels());
    if (undecided) main.append(undecided);
    if (!roomy) main.append(tonightFold(derived));
  } else if (tab === 'spells') {
    // A feat that brings spells brings none until they are picked.
    const asked = choicesPanel({ choices: derived.choices.filter((c) => SPELL_PICK.test(c.key)) });
    if (asked) main.append(asked);
    if (derived.spellcasting) main.append(spellPanel(derived));
    else if (!asked) {
      main.append(el('div', { class: 'empty' },
        'No spells here: this hero gets by without them.'));
    }
  } else if (tab === 'features') {
    // What you can DO goes above what you can read. Features was the
    // thinnest tab in the app - prose and nothing else - while the things
    // that prose describes were derived and never rendered.
    const kit = kitPanel(derived);
    if (kit) main.append(kit);
    const ready = readinessPanel(derived);
    if (ready) main.append(ready);
    const made = madeChoicesPanel(derived);
    if (made) main.append(made);
    main.append(featuresPanel(derived));
  } else {
    main.append(inventoryPanel(derived));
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
    rail.replaceChildren(...railPanels(draw, { act: actBar }));
    if (roomy) rail.append(tonightFold(getState().derived, true));
    // On a narrow screen the rail paints above the character while the turn
    // is yours - see .cockpit.turn-first. Still after it in the document.
    cockpit.classList.toggle('turn-first', session.isOpen() && !session.isDm() && isMyTurn());
  };
  fillRail();
  redrawRail = () => keeping(rail, fillRail);
}

/* ------------------------------------------------------------------ */

/** "Level 5 Fighter, Champion", or every class with its own level. */
function classLine(d) {
  const { compendium } = getState();
  const list = (d.classes || []).map((entry) => {
    const cls = (compendium?.classes || []).find(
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

/**
 * Who they are and how they are: the crest and the name, the flask with the
 * numbers a table asks for around it, and beside it everything that moves it.
 */
function heroPanel(d) {
  const ch = getState().character || {};
  const mine = classOf(ch);
  const panel = el('div', { class: 'panel rivets hero' });

  const inspired = Boolean(ch.inspiration);
  panel.append(el('div', { class: 'hero-head' },
    el('div', { class: 'hero-crest' }, mine ? crest(mine, { size: 78 })
      : el('span', { class: 'hero-initial', 'aria-hidden': 'true' }, (d.name || '?').trim().charAt(0))),
    el('div', { class: 'hero-who' },
      // A long word is set smaller before it is broken.
      el('h3', { class: /\S{13}/.test(d.name || '') ? 'long-name' : null }, d.name || 'Unnamed'),
      el('p', { class: 'hero-line' }, [classLine(d), ch.pronouns].filter(Boolean).join(' · '),
        ...otherClasses(ch).map((id) => crest(id, { size: 20 }))),
      ch.blurb ? el('p', { class: 'hero-blurb' }, ch.blurb) : null),
    // You have it or you do not: there is never a second one waiting.
    el('div', { class: `hero-inspired${inspired ? ' is-lit' : ''}` },
      el('span', { class: 'vh' }, `Heroic Inspiration${inspired ? ': ready.' : ''}`),
      el('button', {
        type: 'button', title: 'Heroic Inspiration', 'data-keep': 'inspire',
        onClick: () => inspire(!inspired),
      }, spark(), el('span', {}, inspired ? 'Use it' : 'Gain it')),
      el('small', { 'aria-hidden': 'true' }, 'Inspiration'))));

  // At 0 HP the sheet's job changes: the death-save pips ARE the moment.
  if (d.hp.current === 0 && d.hp.max > 0) panel.append(deathPanel(d));

  const body = el('div', { class: 'hero-body' });
  const vitals = el('div', { class: 'hero-vitals' });
  const ac = figure('AC', d.ac, d.acSource, { cls: 'is-ac' });
  ac.prepend(shield());
  const hp = el('div', { class: 'stat hero-hp' }, el('div', { class: 'k' }, 'HP'),
    flask({ id: `play-hp:${ch.id}`, title: '', value: d.hp.current, max: d.hp.max, temp: d.hp.temp }));
  // The maximum in force is a table's rolled number, not the rules' - said
  // out loud, since every other figure on this screen is derived.
  if (!d.hp.derived) hp.append(el('span', { class: 'chip accent' }, 'rolled'));
  const speed = figure('Speed', `${d.speeds.walk}`, d.condition.stop.length ? d.condition.stop[0].toLowerCase() : d.slowed.length ? 'feet, slowed' : 'feet', { cls: 'is-speed' });
  for (const other of otherSpeeds(d)) speed.append(el('div', { class: 'sub' }, other));
  const tilt = Number(d.initiativeAdvantage) - Number(d.initiativeDisadvantage);
  vitals.append(ac,
    speed, hp,
    figure('Initiative', sign(d.initiative), tilt ? (tilt > 0 ? 'advantage' : 'disadvantage') : 'tap to roll', {
      cls: 'is-init',
      onClick: () => {
        const r = rollNow({ mod: d.initiative, advantage: d.initiativeAdvantage, disadvantage: d.initiativeDisadvantage, dice: d.initiativeDice });
        log('initiative', { total: r.total, nat: r.nat });
        tellTable('initiative', 'Initiative', r, null, null, tiltWords(d.initiativeTilt), (total) => log('initiative', { total, nat: r.nat }));
      },
    }),
    figure('Passive', d.passivePerception, 'perception', { cls: 'is-passive' }),
    figure('Proficiency', sign(d.proficiencyBonus), null, { cls: 'is-prof' }));
  body.append(vitals);

  const hands = el('div', { class: 'hero-hands' });
  const amount = el('input', {
    type: 'number', value: '5', id: 'hp-amount', inputmode: 'numeric', 'aria-label': 'Hit points to take or give',
    'data-keep': `${getState().characterId}:amount`,
  });
  // Used is used: the next hit is typed fresh, not repeated by accident.
  const take = () => {
    const n = Math.abs(+amount.value || 0);
    amount.value = '5';
    return n;
  };
  const kind = damageKind(d, `${getState().characterId}:kind`);
  // There is room here for what the ribbon has to leave out.
  if (kind) kind.options[0].textContent = 'Damage of any other type';
  hands.append(el('div', { class: 'eyebrow' }, 'Adjust HP'),
    el('div', { class: `hero-adjust${kind ? ' has-kind' : ''}` }, amount, kind,
      el('button', {
        class: 'act', onClick: () => {
          const type = kind?.value || null;
          if (kind) kind.value = '';
          adjustHp(-take(), type);
        },
      }, 'Damage'),
      el('button', { class: 'act ghost', onClick: () => adjustHp(take()) }, 'Heal'),
      el('button', { class: 'act ghost', title: 'Temporary hit points', onClick: () => giveTemp(take()) }, 'Temp')),
    el('div', { class: 'hero-rests' },
      el('button', { class: 'act ghost', onClick: () => rest('short') }, 'Short rest'),
      el('button', { class: 'act ghost', onClick: () => rest('long') }, 'Long rest')));

  if (d.concentration || ch.concentrationLast) hands.append(focusLine(d));
  if (d.hp.temp > 0) {
    hands.append(el('p', { class: 'hero-note' }, `${d.hp.temp} temporary, lost first. `,
      el('button', { type: 'button', class: 'act ghost small', onClick: dropTemp }, 'Clear')));
  }
  if (d.exhaustion >= 6) {
    hands.append(el('p', { class: 'hero-note is-bad' }, 'Exhaustion 6: dead.'));
  } else if (d.exhaustion > 0) {
    hands.append(el('p', { class: 'hero-note is-bad' },
      `Exhaustion ${d.exhaustion}: ${d.d20Penalty} on every d20 roll, speed ${-5 * d.exhaustion} feet`));
  }
  for (const { n, why } of d.slowed.filter((x) => x.why !== 'exhaustion')) {
    hands.append(el('p', { class: 'hero-note is-bad' }, `${why}: speed ${-n} feet`));
  }
  if (d.untrained.length) {
    hands.append(el('p', { class: 'hero-note is-bad' }, `Not trained in ${d.untrained.join(' or ')}: `
      + [d.hampered.length ? 'disadvantage on Strength and Dexterity rolls, and no spells' : '',
        d.shieldWorn && d.untrained.some((n) => /shield/i.test(n)) ? 'the shield adds nothing' : '',
      ].filter(Boolean).join('. ')));
  }
  for (const { name, text } of d.condition.lines) {
    hands.append(el('p', { class: 'hero-note is-bad condition-note' }, el('strong', {}, `${name}: `), text));
  }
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
    if (!fx) { fx = m; if (container?.dataset.rendered === 'sheet') draw(); }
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
      const saved = await saveWorked((c, d) => {
        const r = d.resources.find((x) => x.name === cost.name);
        if (!r || r.current < cost.n) throw new Error(`No ${cost.name} left`);
        c.resourceState = { ...(c.resourceState || {}), [r.name]: r.current - cost.n };
        if (said !== 'nobody') Object.assign(c, fx.owe(c, { act: one.act, name: one.spec.name, feature, took: { use: r.name, n: cost.n, of: r.max } }));
      });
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
    import('../combat/focus.js').then((m) => { focus = m; if (container?.dataset.rendered === 'sheet') draw(); }, () => {});
    return d.concentration ? el('p', { class: 'hero-note' }, 'Concentrating on ', el('strong', {}, d.concentration)) : '';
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
    tellTable('save', `Save to keep ${out.spell}`, out.rolled, `DC ${out.dc}`, null, [],
      out.kept ? null : focus.saveAfterAll(out, focusChange));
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
      ? on.map((c) => el('span', { class: 'chip bad' }, from(c).length ? `${c}, from ${inWords(from(c))}` : c)) : 'none')));
  fold.append(el('div', { class: 'tired' }, el('span', {}, 'Exhaustion'),
    stepper(d.exhaustion, 6, 'exhaustion', (step) => tire(step))));
  fold.append(el('div', { class: 'btnrow' }, CONDITIONS.filter((c) => !isExhaustion(c)).map((c) => el('button', {
    type: 'button', class: `chip${on.includes(c) ? ' bad' : ''}`,
    'aria-pressed': String(on.includes(c)), onClick: () => toggleCondition(c),
  }, from(c).length ? `${c}, from ${inWords(from(c))}` : c))));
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

// One HP rule for the whole app: the sheet and the hero ribbon call the
// same shell function, so they cannot disagree about what 7 damage does.
async function adjustHp(delta, type = null) {
  await shellAdjustHp(delta, type);
  draw();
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

async function giveTemp(n) {
  if (!n) return;
  let had = 0;
  const saved = await saveWorked((c) => {
    had = c.hp?.temp || 0;
    Object.assign(c, gainTemp(c, n));
  });
  if (saved) {
    toast(had >= n ? `You keep the ${had} you have: temporary hit points do not add up`
      : `${n} temporary hit points`, 'ok');
  }
  draw();
}

async function dropTemp() {
  await saveWorked((c) => { c.hp = { ...c.hp, temp: 0 }; });
  draw();
}

/**
 * "How many dice?", each class with its own. Resolves {fighter: 2}, or null
 * when the rest is called off. Not asked when there is nothing to gain by it.
 */
/**
 * What a rest cannot know by itself: how many Hit Dice, and which conditions are
 * over. Asked only when there is something to ask. Null is "not now".
 */
function askRest(kind, d) {
  const long = kind === 'long';
  const pools = long || d.hp.current >= d.hp.max ? [] : d.hitDice.pools.filter((p) => p.left > 0);
  // Those an effect brings end with it, and not by a tick here.
  const own = getState().character.conditions || [];
  const over = new Set(long ? own.filter((c) => !OUTLASTS_A_NIGHT.includes(c)) : []);
  if (!pools.length && !own.length) return Promise.resolve({ dice: {}, over: [] });
  const pick = pools.length ? suggestHitDice(d) : {};
  const fades = () => (own.length ? el('fieldset', { class: 'rest-over' },
    el('legend', {}, long ? 'These are over by morning' : 'Is one of these over after an hour?'),
    own.map((c) => el('label', {}, el('input', { type: 'checkbox', checked: over.has(c),
      onChange: (ev) => { if (ev.target.checked) over.add(c); else over.delete(c); } }), ` ${c}`)),
    el('p', { class: 'fine' }, long ? 'Untick what lasts longer, such as a curse. Exhaustion eases by one level.'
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
    return [...(pools.length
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

async function rest(kind) {
  const { derived } = getState();
  // Said before anybody counts dice. The save below looks again.
  const said = derived.hp.current > 0 ? await askRest(kind, derived) : { dice: {}, over: [] };
  if (!said) return;
  let res;
  // What was laid on them runs out in that time as well.
  const { effects, toGive, concentrationClock } = getState().character;
  const over = effects?.length || toGive?.length || concentrationClock ? (await needEffects()).restOver(kind) : null;
  const saved = await saveWorked((c, d) => {
    const how = { ...said, spellOver: over?.spell(c) ?? (kind === 'long' || goneInAnHour(d)) };
    res = kind === 'long' ? engineLongRest(c, d, how) : engineShortRest(c, d, how);
    if (res.error) throw new Error(res.error);
    Object.assign(c, res.patch);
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
  });
  if (!saved) return;
  for (const ev of res.events) await log(ev.type, ev.payload);
  toast((res.rolled?.length ? `Short rest taken: ${res.rolled.map((x) => x.face).join(' + ')} on the dice, ${res.healed} hit points back`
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
    wrap.append(el('button', {
      class: 'act', onClick: () => rollDeathSave(),
    }, `Death save${edge.advantage === edge.disadvantage ? '' : edge.advantage ? ', with advantage' : ', with disadvantage'}`));
  }
  return wrap;
}

async function rollDeathSave() {
  const res = acts.rollDeathSave(getState().derived, undefined, takeRollMode());
  const settle = deathAfterAll(res, (edit) => saveWorked((c) => Object.assign(c, edit(c))));
  tellTable('save', 'Death save', res.roll, null, null, tiltWords(acts.deathTilt(getState().derived)), settle);
  let counted = false;
  await saveCharacter((c) => {
    const out = acts.takeDeathSave(c, res);
    counted = out.counted;
    return out.hero;
  });
  if (counted) for (const ev of res.events) await log(ev.type, ev.payload);
  else toast('Already back up: that death save does not count', 'ok');
  draw();
}

function abilitiesPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Abilities'));
  const side = el('div', { class: 'ability-side' });
  side.append(abilityShape({ id: 'play-abilities', title: '', label: 'Your six ability scores',
    scores: ABILITIES.map((ab) => ({ label: ab.toUpperCase(), name: ABILITY_NAMES[ab],
      value: d.abilities[ab], mod: d.mods[ab] })) }));

  // One row to an ability: the check, and beside it the saving throw, which
  // is said at every table more often than any check.
  const rows = el('div', { class: 'ability-rows' });
  for (const ab of ABILITIES) {
    const save = d.saves[ab];
    const saveWhy = breakdown([
      { n: d.mods[ab], what: ab.toUpperCase() },
      { n: save.proficient ? d.proficiencyBonus : 0, what: 'prof' },
      { n: save.bonus, what: save.bonusFrom },
      { n: d.d20Penalty, what: 'exhausted' },
    ]);
    // d20Penalty is folded into saves, skills, attacks and initiative by
    // derive(), and NOT into `mods` - so a raw ability check was the one
    // roll exhaustion never touched. Added here rather than in derive
    // because `mods` is the plain ability modifier that everything else
    // is built from, and moving the penalty into it would count it twice.
    const mod = d.mods[ab] + d.checks[ab].bonus + (d.d20Penalty || 0);
    rows.append(el('button', {
      type: 'button', class: 'stat clickable ability-check', onClick: () => {
        const r = rollNow({ ...d.checks[ab], mod });
        log('journal', { text: `${ABILITY_NAMES[ab]} check: ${fmt(r)}` });
        tellTable('check', `${ABILITY_NAMES[ab]} check`, r, null, breakdown([
          { n: d.mods[ab], what: ab.toUpperCase() },
          { n: d.checks[ab].bonus, what: 'bonus' },
          { n: d.d20Penalty, what: 'exhausted' },
        ]), tiltWords(d.checks[ab].tilt));
      },
    }, el('span', { class: 'k' }, ab.toUpperCase()), el('span', { class: 'sub' }, leaning(d.checks[ab]) || 'check'),
    el('span', { class: 'v' }, sign(mod)), oddsUnder({ ...d.checks[ab], mod })),
    el('button', {
      type: 'button', class: `stat clickable ability-save${save.proficient ? ' is-prof' : ''}`,
      'aria-label': `${ABILITY_NAMES[ab]} saving throw, ${sign(save.mod)}${save.proficient ? ', proficient' : ''}${leaning(save) && `, with ${leaning(save)}`}`,
      title: saveWhy || null,
      onClick: () => {
        if (save.fails) {
          const why = `${ABILITY_NAMES[ab]} save fails: ${d.condition.fails.join(' and ')}`;
          log('journal', { text: why });
          toast(why, 'bad');
          return;
        }
        const r = rollNow(save);
        log('journal', { text: `${ABILITY_NAMES[ab]} save: ${fmt(r)}` });
        tellTable('save', `${ab.toUpperCase()} save`, r, null, saveWhy, tiltWords(save.tilt));
      },
    }, el('span', { class: 'sub' }, save.fails ? 'save fails'
      : [save.proficient ? 'save, prof' : 'save', leaning(save)].filter(Boolean).join(', ')),
    el('span', { class: 'v' }, sign(save.mod)), oddsUnder(save)));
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

/** odds.js, asked for with the button: the first screen does not wait for it. */
let odds = null;
let showOdds = false;

function oddsSwitch() {
  return el('div', { class: 'odds-switch' }, el('button', { type: 'button', class: 'act ghost small', 'aria-pressed': String(showOdds),
    onClick: async () => {
      if (!odds) try { odds = await import('../../core/odds.js'); } catch { toast('The odds did not open. Try again.', 'bad'); return; }
      showOdds = !showOdds;
      draw();
    } }, showOdds ? 'Hide the odds' : 'Show the odds'),
  showOdds ? el('span', { class: 'fine' }, 'How often a roll works out: easy is 10, medium 15, hard 20. It follows the next roll above.') : null);
}

/** The chances of one roll, under it, with whatever is armed for the next one. */
function oddsUnder(own, attack = false) {
  if (!showOdds || !odds) return null;
  const node = el('small', { class: 'roll-odds' });
  node.say = () => {
    const mode = { advantage: armed() === 'adv', disadvantage: armed() === 'dis' };
    node.textContent = odds.oddsWords(odds.oddsOf(own, mode, attack ? odds.FOES : odds.TASKS, attack));
  };
  node.say();
  return node;
}
document.addEventListener('rollmode', () => { for (const n of document.querySelectorAll('.roll-odds')) n.say(); });

/** Which way a roll leans by the hero's own rules, or ''. */
const leaning = (x) => (x.advantage === x.disadvantage ? '' : x.advantage ? 'advantage' : 'disadvantage');

function skillsPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Skills'));
  const list = el('div', { class: 'skills' });
  for (const [skill, info] of Object.entries(d.skills)) {
    // The sum, spelled out. An opaque +9 becomes something a player can
    // check against the DM's number without asking anyone. Computed before
    // the row because the roll card wants the same sentence the row shows -
    // one source, so the card can never disagree with the sheet.
    const why = breakdown([
      { n: d.mods[info.ability], what: (info.ability || '').toUpperCase() },
      { n: info.expertise ? d.proficiencyBonus * 2
        : info.proficient ? d.proficiencyBonus : 0,
      what: info.expertise ? 'expertise' : 'prof' },
      { n: info.half, what: 'half prof' },
      { n: info.bonus, what: info.bonusFrom },
      { n: d.d20Penalty, what: 'exhausted' },
    ]);
    list.append(el('button', {
      type: 'button',
      class: `skill${info.expertise ? ' is-expert' : info.proficient ? ' is-prof' : ''}`,
      onClick: () => {
        const r = rollNow(info);
        log('journal', { text: `${cap(skill)}: ${fmt(r)}` });
        tellTable('skill', cap(skill), r, null, why, tiltWords(info.tilt));
      },
    }, el('span', { class: 'skill-name' }, cap(skill), why || info.from || leaning(info)
      ? el('small', {}, [why, info.from && `from ${info.from}`, leaning(info)].filter(Boolean).join(' · ')) : null),
    el('span', { class: 'skill-mod' }, sign(info.mod)), oddsUnder(info)));
  }
  panel.append(list);
  panel.append(...toolLines(d));
  return panel;
}

function toolLines(d) {
  const open = grouped(d.choices.filter((c) => c.tool && !c.value));
  if (!d.tools.length && !open.length) return [];
  return [el('h4', { class: 'sub-head' }, 'Tools'),
    d.tools.length ? el('ul', { class: 'tools' }, d.tools.map((t) => el('li', {}, t.name,
      el('small', {}, t.from.join(', '))))) : null,
    ...open.map((g) => el('p', { class: 'fine' },
      `Still to choose: ${g[0].groupName.toLowerCase()}${g.length > 1 ? ` (${g.length} more)` : ''}, from ${g[0].from}.`)),
  ].filter(Boolean);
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
  const weak = d.vulnerabilities || [];
  if (!res.length && !imm.length && !cimm.length && !weak.length && !dice.length) return null;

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
  line('Vulnerable to', weak, 'bad');
  line('Cannot be', cimm, 'warn');
  if (dice.length) {
    list.append(el('dt', {}, 'Hit dice'),
      el('dd', {}, dice.map((p) => `${p.left} of ${p.max} left, d${p.die}`).join(' and ')));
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
  const reactions = d.reactions || [];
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
    panel.append(el('h3', {}, actions.some((a) => a.itemId) ? 'Feature and item actions' : 'Feature actions'));
    for (const a of actions) {
      panel.append(el('div', { class: 'deed' },
        el('div', { class: 'deed-what' }, el('strong', {}, a.name),
          a.cost ? el('span', { class: 'deed-cost' }, `${a.cost.amount} ${a.cost.resource}`) : null,
          a.saveDc ? el('span', { class: 'deed-cost' }, `${String(a.save?.ability || '').toUpperCase()} save, DC ${a.saveDc}`) : null,
          a.itemId && a.from !== a.name ? el('small', { class: 'deed-from' }, `From ${a.from}`) : null,
          a.text ? el('div', { class: 'deed-text' }, a.text) : null),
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

/** Log what an act did, and say it. */
async function tell({ events, told }) {
  for (const ev of events) await log(ev.type, ev.payload);
  for (const t of told) toast(t.text, t.tone);
}

async function useFeatureAction(a) {
  let res;
  const saved = await saveWorked((c, d) => {
    res = acts.useAction(a, c, d);
    if (res.error) throw new Error(res.error);
    Object.assign(c, res.patch);
  });
  if (!saved) return;
  await tell(res);
  draw();
}

function attacksPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Attacks'));

  // derive() has always worked these out and the sheet has never shown them,
  // so a Champion could not see their own crit range.
  const facts = [];
  if (d.attacksPerAction > 1) facts.push(`${d.attacksPerAction} attacks per action`);
  for (const a of d.attacks) {
    if (a.perAction > d.attacksPerAction) facts.push(`${a.perAction} attacks per action with your ${a.name}`);
  }
  for (const x of d.saveDcs.filter((s) => !s.spells)) facts.push(`${x.name} save DC ${x.saveDc}`);
  if (d.critRange < 20) facts.push(`crits on ${d.critRange}-20`);
  for (const a of d.attacks) if (a.critRange < d.critRange) facts.push(`crits on ${a.critRange}-20 with your ${a.name}`);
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
    const small = [atk.source === atk.name ? '' : atk.source,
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
      oddsUnder({ ...atk, mod: atk.attackBonus }, true),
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
 * rollAttack and castSpell the sheet calls - so there is one implementation
 * of an attack and one of a cast, and this cannot drift from them.
 *
 * End turn does NOT advance the initiative order. The server refuses a
 * player's write to the shared encounter and this stage does not touch that;
 * it logs an event instead, which is the honest shape of what a player does
 * at a real table: they say they are done, and the DM moves the fight on.
 */
function actBar() {
  const { derived: d, character } = getState();
  if (!d) return null;

  const box = el('div', { class: 'panel accent rivets act-bar' });
  box.append(el('span', { class: 'lvl accent' }, 'Your turn'));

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
  // same upcast rule castSpell applies, asked per spell rather than as a
  // blanket "any slot free". Offering Fireball with only a level 1 slot
  // left would be a button whose whole job is to answer "no".
  const sc = d.spellcasting;
  if (sc) {
    const { byId, byName } = spellsOf(d);
    const always = new Set(sc.alwaysPrepared.map((s) => s.name));
    const castable = [...new Set([...[...sc.known, ...sc.prepared].map((id) => byId.get(id)),
      ...[...byName.values()].reverse().filter((s) => always.has(s.name))])].filter(Boolean)
      .filter((s) => s.level === 0 || freeCast(d, s.name) || slotForSpell(sc, s.level) !== null)
      .slice(0, 8);
    if (castable.length) {
      const wrap = row('Spells');
      for (const s of castable) {
        wrap.append(el('button', {
          class: 'act ghost small',
          title: s.concentration ? 'Concentration' : null,
          // The free casting first: it is there to save a slot.
          onClick: () => castSpell(s, (s.level && freeCast(d, s.name)) || {}),
        }, s.level === 0 ? s.name : `${s.name} L${s.level}`));
      }
    }
  }

  box.append(el('button', {
    class: 'act end-turn',
    onClick: async () => {
      const rec = liveRecord();
      await log('turn_done', {
        who: character?.name || d.name || 'A player',
        round: rec?.round || null,
      });
      toast('The table has been told', 'ok');
    },
  }, 'End turn'));
  box.append(el('p', { class: 'fine' },
    'Tells the DM you are done. They move the fight on.'));
  return box;
}

/** Solo Combat rolls the same attack: see core/heroacts.js. */
async function rollAttack(atk, d) {
  const res = await swing(atk, d);
  if (!res) return;
  // The Story before the card, as with every other roll.
  // A line the Story misses must not cost the player the roll they paid for.
  for (const ev of res.events) await logAfter(ev.type, ev.payload);
  // The damage itemisation only earns its space when something other than
  // the weapon contributed - otherwise "9 damage" and "9 slashing" are the
  // same sentence twice.
  const parts = res.damageParts || [];
  const why = [
    attackWhy(atk, d),
    parts.length > 1
      ? parts.map((p) => `${p.amount} ${p.type} (${p.source})`).join(' + ')
      : '',
  ].filter(Boolean).join(' · ');
  tellTable('attack', `${atk.name} to hit`, res.roll, `${res.total} damage`, why, tiltWords(atk.tilt));
  await tell({ events: [], told: res.told });
  // The boxes that were used are empty again, and so is the slot.
  if (res.usedUp) draw();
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
    + 'except what a rest can change: that is on the Features tab.'));
  return panel;
}

/**
 * A subclass that opened at the table, asked where the player is. Only an
 * empty one: with the forge closed the server takes the first answer and no
 * second, so it waits for the button, and a slip of the thumb picks nothing.
 */
function subclassPanels() {
  const { character, compendium, homebrew } = getState();
  return (character.classes || []).flatMap((entry, i) => {
    const id = String(entry.class).toLowerCase();
    const def = (compendium?.classes || []).find((x) => x.id === id);
    const all = [...(def?.subclasses || []), ...(homebrew || []).filter((h) => h.class === id)];
    if (entry.subclass || entry.level < 3 || !all.length) return [];
    const pick = el('select', { 'aria-label': `${def?.name || id} subclass` },
      el('option', { value: '' }, 'Not chosen yet'),
      ...all.map((s) => el('option', { value: s.id }, s.name)));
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
    return { id: `slot-${lvl}`, label: `Level ${lvl}`, left: max - (sc.slotState[lvl] || 0), max,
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
      note: r.shortRest ? `${r.shortRest} back on a short rest`
        : r.recharge === 'short' ? 'Back on a short rest'
          : r.recharge === 'days' ? 'Put back by hand' : r.regain ? `${r.regain} back on a long rest` : 'Back on a long rest',
      cut: cutOf(r.name), colour: '--accent-text',
      spend: () => (r.gives ? recover(r) : spendResource(r, 1)),
      back: () => spendResource(r, -1),
    }))));
  }
  if (slots) panel.append(slotHead(sc), slotStones(sc, 'play-slots'));

  for (const t of d.toggles) {
    const active = d.toggleState[t.key] ?? t.default;
    panel.append(el('div', { class: 'stance' }, el('h4', {}, t.name),
      t.from && t.from !== t.name ? el('small', {}, t.from) : null,
      el('div', { class: 'joined', role: 'group', 'aria-label': t.name },
        (t.options || []).map((o) => el('button', {
          type: 'button', 'aria-pressed': String(active === o.key), onClick: () => setToggle(t.key, o.key, `${t.name}: ${o.label}`),
          disabled: Boolean(t.blocked) && active !== o.key,
        }, o.label))),
      t.blocked ? el('small', {}, t.blocked) : null));
  }
  if (!d.resources.length && !slots && !d.toggles.length) {
    panel.append(el('p', { class: 'muted' },
      'Nothing to count yet. The first powers that run out arrive with the next levels.'));
  }
  return panel;
}

async function spendResource(r, amount) {
  if (amount > 0) return useFeature(r.name, { name: r.name, n: amount });
  await saveCharacter((c) => {
    const state = { ...(c.resourceState || {}) };
    const cur = state[r.name] ?? r.max;
    state[r.name] = Math.max(0, Math.min(r.max, cur - amount));
    c.resourceState = state;
    return c;
  });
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

async function setToggle(key, value, words) {
  if (await stand(key, value)) toast(words);
  draw();
}

/* ------------------------------------------------------------------ */

/** What a spell does, written in only when somebody opens it. */
function spellName(s) {
  const box = el('details', { class: 'spell-name', 'data-keep': `spell:${s.id}`, 'data-opened': 'false' });
  box.append(el('summary', {}, el('strong', {}, s.name),
    el('small', {}, [s.level === 0 ? 'Cantrip' : `Level ${s.level}`, s.school?.toLowerCase(),
      s.concentration ? 'concentration' : '', s.ritual ? 'ritual' : ''].filter(Boolean).join(', '))));
  box.addEventListener('toggle', () => {
    if (!box.open || box.children.length > 1) return;
    box.append(el('div', { class: 'spell-text' },
      el('p', { class: 'fine' }, [s.castingTime, s.range, s.duration].filter(Boolean).join(' · ')),
      el('div', { html: md(s.text || 'No text came with this spell.') }),
      s.higherLevel ? el('div', { html: md(`_At higher levels:_ ${s.higherLevel}`) }) : null));
  });
  return box;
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
      || (s.level === 0 && (s.classes || []).includes(b.cantripsOf)));
    const n = plus.reduce((sum, b) => sum + b.bonus, 0);
    return n ? el('span', { class: 'chip ok', title: plus.map((b) => b.from).join(', ') },
      `${sign(n)} damage`) : null;
  };

  // How it can be cast. A warlock with a second caster class has two kinds of
  // slot and either will do, so when both would the choice is theirs.
  const castButtons = (s, granted) => {
    const add = (label, how, quiet = false) => el('button', {
      class: `act small${quiet ? ' ghost' : ''}`, 'data-keep': `cast:${s.id}:${label}`, onClick: () => castSpell(s, how),
      // Said plainly rather than left to fail: there is no slot for it.
      disabled: label === 'Cast' && s.level > 0 && !pickSlot(sc, s.level),
    }, label);
    if (granted?.atWill && s.level) return [add('Cast free', { free: true })];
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
        castButtons(s, granted.get(s.name))));
    }
  };
  const named = (ids) => ids.map((id) => byId.get(id)).filter(Boolean);
  const granted = new Map(sc.alwaysPrepared.map((s) => [s.name, s]));
  section('Cantrips', named(sc.known), granted);
  section('Prepared', named(sc.prepared), granted);
  if (casters.length && !sc.known.length && !sc.prepared.length) {
    panel.append(el('p', { class: 'muted' },
      'No spells chosen yet - pick them in Build, under Spellbook.'));
  }

  // Prepared by a feature rather than picked. Castable like any other: they
  // were a row of names nobody could cast from.
  section(casters.length ? 'Always prepared' : `From ${[...new Set(sc.alwaysPrepared.map((s) => s.from))].join(' and ')}`, [...granted.keys()].map((n) => byName.get(n)).filter(Boolean), granted);
  if (lost.length && allSpells?.partial) {
    panel.append(el('p', { class: 'muted' }, 'Your homebrew spells could not be read just now, so '
      + `${lost.length === 1 ? 'one is' : `${lost.length} are`} missing from this list. They are still in your book.`),
    el('button', { class: 'act ghost small', type: 'button', onClick: async () => { await readOwnSpells(); draw(); } }, 'Look again'));
  } else if (lost.length) {
    panel.append(el('p', { class: 'muted' }, `Chosen, but not found here: ${lost.join(', ')}. `
      + 'A homebrew spell that was removed leaves its place in the book. Take it out in Build, under Spellbook.'));
  }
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
  const saved = await saveWorked((c, d) => {
    const { error, events, ...spent } = engineUseSlot(c, d, level, { pact });
    if (error) throw new Error(error);
    Object.assign(c, spent);
  });
  if (!saved) return false;
  await log('spell_cast', { level, slotUsed: true });
  draw();
  return true;
}

/** The slip of a thumb, undone: one slot of this level back, or a pact slot. */
async function slotBack(level) {
  await saveCharacter((c) => {
    if (level === null) c.pactUsed = Math.max(0, (c.pactUsed || 0) - 1);
    else c.slotState = { ...(c.slotState || {}), [level]: Math.max(0, (c.slotState?.[level] || 0) - 1) };
    return c;
  });
  draw();
}

/**
 * What the spells do in numbers. A big file that only casting needs, so it is
 * asked for when there is something to cast and not when the page opens. When
 * it cannot be had, a spell is cast as its text and nothing is rolled.
 */
let mechanics = null;
function spellNumbers() {
  mechanics ||= dataFile('spell-mechanics.json').then((x) => x.mechanics)
    .catch(() => { mechanics = null; return null; });
  return mechanics;
}

/**
 * Cast a CHOSEN spell: pays for it, names it in the chronicle (which used to
 * read "Cast undefined"), takes up concentration when the spell asks for it,
 * and rolls what the caster rolls.
 *
 * `how` is empty for "whatever fits", {pact: true|false} for one kind of
 * slot, {pool} for a feature's own free casting, {free} for at will. When a
 * bigger slot is there and does more, the player says which.
 */
async function castSpell(spell, how = {}) {
  const tap = `cast:${spell.id}`;     // another spell right after is another spell
  if (secondTap(tap)) return;
  const numbers = await spellNumbers();
  const mech = numbers?.[spell.id];
  let pay = how;
  if (spell.level > 0 && !how.free && !how.pool) {
    const { derived: d } = getState();
    const slots = slotChoices(d.spellcasting, spell, how.pact ?? null);
    if (slots.length > 1) {
      const pick = await actionSheet({ title: `${spell.name}: which slot?`,
        actions: slots.map((slot, i) => ({ id: String(i), label: [`Level ${slot.level}${slot.pact ? ' pact' : ''}`,
          planWords(planSpell(spell, mech, d, { slotLevel: slot.level }))].filter(Boolean).join(': ') })) });
      newTap(tap);
      if (pick === null) return;
      pay = { slot: slots[Number(pick)] };
    }
  }
  // Who gets it is asked before anything is paid, unless the dice come first:
  // a spell against a foe has to hit it, or it saves.
  const one = await giftOf({ spell: spell.id });
  let said = one ? null : 'nobody';
  try {
    if (one && !one.harm) {
      const { character: c, derived: d } = getState();
      const would = payFor(c, d, spell, pay);
      if (!would.error) said = await fx.choose(one, would.level);
      newTap(tap);
      if (said === 'off') return;
    }
    await castIt(spell, pay, mech, { numbers, tap, one, said });
  } finally { fx?.release(one); draw(); }
}

/** Pay, roll, tell, and hand it over. `said` is what fx.choose() answered, or null when that comes after the dice. */
async function castIt(spell, pay, mech, { numbers, tap, one, said }) {
  let lvl;
  let hampered = false;
  let now;
  let ended = [];
  // Nothing is rolled until the slot is paid for: a refused casting that left
  // its dice on the screen would be played.
  const saved = await oneAtATime(tap, () => saveWorked((c, d) => {
    const paid = payFor(c, d, spell, pay);
    if (paid.error) throw new Error(paid.error);
    now = d;
    lvl = paid.level;
    hampered = d.hampered.length > 0;
    const alone = Boolean(spell.concentration && fx?.lastsAlone(spell.id, lvl));
    // Until it is given, the spell before it only waits to end. With nobody here to
    // get it, and no concentration to give it from later, it is owed as well.
    const owes = one ? said !== 'nobody' && { act: one.act, name: one.spec.name } : alone && { act: fx.newAct(), name: spell.name };
    const holds = spell.concentration && !alone;
    const before = owes && fx.before(c, pay, paid, d);
    Object.assign(c, paid.patch);
    ended = [];
    if (holds) {
      const held = startConcentration(c, spell.name, 'cast', lvl);
      ended = owes ? [] : held.events;
      Object.assign(c, held.hero);
    }
    if (owes) {
      Object.assign(c, fx.owe(c, { ...owes, spell: spell.id, level: lvl, took: before.took,
        ...(holds ? { was: before.was, held: c.concentrationId } : {}) }));
    }
  }));
  if (!saved) return;
  const plan = planSpell(spell, mech, now, { slotLevel: lvl });
  const res = plan && rollSpell(plan, now, plan.kind === 'attack' ? takeRollMode() : {});
  const payload = { spell: spell.name, level: lvl };
  await logAfter('spell_cast', res ? { ...payload, result: res.line } : payload,
    res ? { summary: `${describe('spell_cast', payload)}: ${res.line}` } : {});
  for (const ev of ended) await logAfter(ev.type, ev.payload);
  if (res) {
    for (const one of res.rolls) tellSpell(one);
    for (const ev of res.events) await logAfter(ev.type, ev.payload);
    await tell({ events: [], told: res.told });
  }
  toast(lvl ? `${spell.name} cast at level ${lvl}` : `${spell.name} cast`, 'ok');
  if (!numbers) toast('The app could not load what this spell rolls. Roll it by hand from its text.', 'warn');
  // Said, not refused: the table may have trained them some way we cannot read.
  if (now.condition.idle.length) toast(`${now.condition.idle[0]}: by the rules you can take no action`, 'warn');
  if (hampered) toast('By the rules nobody casts in armour they are not trained in', 'warn');
  draw();
  if (one && said !== 'nobody') await fx.finish(one, said || await fx.choose(one, lvl));
}

/** One thing a spell rolled, on the card and in the table's dice. */
function tellSpell(one) {
  if (one.d20) { tellTable('spell', one.label, one.d20, one.extra, one.why); return; }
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
      'The marked ones are counted for you on this sheet. The others you play from their text.'));
  }
  for (const f of d.features) {
    const counted = (f.effects || []).some((e) => e.type !== 'narrative_only');
    panel.append(el('details', { class: 'feature', 'data-keep': `feature:${f.level}:${f.name}`, 'data-opened': 'false',
      // Some of them are for others: a paladin's aura, a stunning strike.
      onToggle: (e) => { const at = e.currentTarget; if (at.open) needEffects().then((m) => m.giveAt(at, f.name, fightNow(), () => useFeature(f.name, m.costOf(f.name, getState().derived))), () => {}); } },
      el('summary', {}, el('span', { class: 'feature-level' }, `Level ${f.level}`),
        el('strong', {}, f.name),
        counted ? el('span', { class: 'feature-counted' }, 'counted') : null),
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

/** The words and rules of its entry in the book, for a thing from before it had them. */
async function fromTheBook(it) {
  const entry = bookEntry(it, books?.items || []);
  if (!entry || !await saveCharacter((c) => ({ ...c, inventory: c.inventory.map((x) => (x.id === it.id ? asInBook(x, entry) : x)) }))) return;
  toast(`${it.name} has its words and rules`, 'ok');
  draw();
}

/** effects.js says rules in words. Asked for with the first magic item: the first screen does not wait for it. */
let saying = null;
function inPlainWords(rules, shown) {
  saying ||= import('../../homebrew/effects.js').catch(() => { saying = null; });
  saying.then((m) => m && shown(rules.map((e) => {
    // One that hangs on a switch says which way it must stand.
    const at = e.requiresToggle && rules.find((t) => t.type === 'toggle' && t.key === e.requiresToggle.key);
    const way = at && (at.options || []).find((o) => o.key === e.requiresToggle.value);
    return m.describeEffect(e) + (at ? `, when "${at.name}" is ${way?.label || 'on'}` : '');
  })));
}

/** The words of a magic item, and whether its rules count now. */
function aboutItem(it, could) {
  const rules = rulesOn(it);
  if (!it.text && !rules.length) return null;
  // What is drunk or thrown works from the pack.
  const waits = rules.some((e) => e.type !== 'action_option' || !e.consumes) && {
    equip: `Does nothing until it is equipped${it.attunement && !it.attuned ? ' and attuned to' : ''}`, attune: 'Does nothing until you attune to it' }[itemState(it)];
  // An arrow is no weapon of its own, and the app does not know which is on the string.
  const ammo = needsMaking(it) && /\b(?:ammunition|arrow|bolt|bullet|needle)s?\b/i.test(it.itemKind || '');
  const [head, tone] = !rules.length || ammo ? ['Played from its words', ''] : could || needsMaking(it) ? [`Say which ${could?.what || 'weapon'} it is first`, 'is-waiting'] : waits ? [waits, 'is-waiting'] : ['Working', 'is-working'];
  const says = rules.length ? el('ul', {}) : null;
  if (says) inPlainWords(rules, (lines) => says.replaceChildren(...lines.map((l) => el('li', {}, l))));
  return el('details', { class: 'item-about', 'data-keep': `about:${it.id}` }, el('summary', { class: tone }, head),
    it.attunementNote ? el('p', { class: 'fine' }, `Attunement by ${it.attunementNote.replace(/^by /i, '')}`) : null,
    says,
    it.text ? el('div', { class: 'item-text', html: md(it.text) }) : null);
}

function inventoryPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Inventory'));
  const full = d.capacity > 0 ? Math.min(1, d.carried / d.capacity) : 0;
  const load = el('span', { class: `load${full > 0.66 ? ' is-heavy' : ''}`, 'aria-hidden': 'true' }, el('span', {}));
  load.firstChild.style.width = `${(full * 100).toFixed(0)}%`;
  panel.append(el('div', { class: 'pack-top' },
    el('div', {}, el('small', {}, 'Purse'), el('strong', {}, fromCopper(d.copper))),
    el('div', {}, el('small', {}, 'Carrying'), el('strong', {}, `${d.carried} of ${d.capacity} lb`), load,
      d.encumbrance && !/^(none|unencumbered|ok)$/i.test(d.encumbrance)
        ? el('span', { class: 'fine' }, cap(d.encumbrance)) : null),
    el('div', {}, el('small', {}, 'Attuned'), el('strong', {}, `${d.attuned} of ${d.attunementLimit}`))));

  if (getState().characterId) panel.append(tradesOf(getState().characterId));
  for (const t of d.taken || []) {
    const does = el('small', {}, `Works for ${howLong(t.minutes)} more`);
    inPlainWords(rulesOn(t), (lines) => { does.textContent = `Works for ${howLong(t.minutes)} more: ${lines.join(', ')}`; });
    panel.append(el('div', { class: 'item is-on' }, el('div', { class: 'item-name' }, el('strong', {}, t.name), does),
    el('button', { class: 'act ghost small', 'aria-label': `End ${t.name}`, onClick: async () => {
      await saveCharacter((c) => ({ ...c, taken: (c.taken || []).filter((x) => x.id !== t.id) }));
      draw();
    } }, 'It is over')));
  }
  if (!d.inventory.length) panel.append(el('p', { class: 'muted' }, 'Nothing carried. Visit the Market.'));
  if (!books && d.inventory.some((it) => it.kind === 'magic' || isBare(it))) {
    readBooks().then((b) => { if (b && panel.isConnected) draw(); });
  }
  for (const it of d.inventory) {
    const n = it.qty || 1;
    const could = books && unmade(it, books);
    const entry = books && bookEntry(it, books.items);
    const old = !could && entry && isBare(it);
    panel.append(el('div', { class: `item${it.equipped ? ' is-on' : ''}` },
      el('div', { class: 'item-name' }, el('strong', {}, it.name), n > 1 ? ` x${n}` : '',
        it.weight ? el('small', {}, String(it.weight).replace(/^([\d./ ]+)$/, '$1 lb')) : null,
        it.bonus && it.attunement && !it.attuned ? el('small', {}, `+${it.bonus} once attuned`) : null,
        aboutItem(it, could)),
      could ? el('button', { class: 'act small', onClick: () => sayWhich(it) },
        could.bases.length > 1 || could.entries.length > 1 ? `Which ${could.what}?` : `Use as ${could.what === 'weapon' ? 'a weapon' : 'armour'}`) : null,
      old ? el('button', { class: 'act small', 'aria-label': `Add the words and rules of ${it.name}`, onClick: () => fromTheBook(it) }, 'Add its rules') : null,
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
      it.attunement || it.attuned ? el('button', {
        class: `act small${it.attuned ? '' : ' ghost'}`, 'aria-pressed': String(Boolean(it.attuned)),
        onClick: () => attune(it),
      }, it.attuned ? 'Attuned' : 'Attune') : null,
      el('button', {
        class: 'act ghost small', 'aria-label': `Drop ${it.name}`, onClick: () => dropItem(it),
      }, 'Drop')));
  }
  panel.append(findRow());
  return panel;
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
  let moved = false;
  const saved = await saveWorked((c, d) => {
    const item = c.inventory.find((x) => x.id === it.id);
    moved = Boolean(item) && Boolean(item.attuned) === had;
    if (!moved) return;
    if (!had && d.attuned >= d.attunementLimit) {
      throw new Error(`Attuned to ${d.attuned} things already. End one first.`);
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

