/**
 * The boxes for the extra dice, and the attack that takes them: on Play, in
 * the bar for your turn, and in solo Combat. What is ticked on one is ticked
 * on the others, like the roll mode beside it.
 *
 * A box says what it needs and leaves the judging to the table: the app does
 * not know who stands beside whom.
 */

import { defaultRng } from '../../core/rng.js';
import { takeFace } from '../../ui/dice-tray.js';
import { el, getState, inTurn, inWords, toast, watch } from '../../core/store.js';
import { logAfter } from '../../core/events.js';
import * as acts from '../../core/heroacts.js';
import { SMITE, smites } from '../../core/spellcast.js';
import { castEvent } from '../../core/casting.js';
import * as sfx from '../../core/sfx.js';
import { fmt, makesIt, roll } from '../../core/dice.js';
import { spendResource } from '../../core/engine.js';
import { chanceWords, flankGives, spread, tickedOn, ticksFor } from '../../core/fight.js';
import { settingsOf } from '../../core/tablerules.js';
import { hitFirst } from '../../core/twostep.js';
import { actionSheet } from '../../ui/kit.js';
import { saveWorked } from '../../app.js';
import { counts, edgeOf, standing, weaponFar } from '../fight/stage.js';
import { askFirst, payCast } from './agree.js';
import { oneAtATime, secondTap } from '../../ui/taps.js';
import { amendCard, cardModel, dropCard, facesDecide, fitCards } from '../../ui/components/rollcard.js';
import { safeRollPayload } from '../../ui/components/dicerail.js';
import { armed, takeRollMode } from './rollmode.js';

const SMITING = 'smite';
const FLANK = 'flank';         // stays ticked: whoever flanks a foe strikes it more than once
let ticked = new Set();
let smiteWith = null;       // the key of the slot picked for it
let whose = null;

/** Another hero in hand starts with nothing ticked. */
function own(d) {
  if (whose !== d.id) { whose = d.id; ticked = new Set(); smiteWith = null; }
}

export const melee = (atk) => atk.melee || atk.kind === 'unarmed';

/** What goes with this attack as the boxes stand now. */
function chosen(atk, d) {
  own(d);
  // Where the hit comes first, the smite is offered on its card: smiteAfter().
  const ways = ticked.has(SMITING) && !hitFirst(getState().tableRules) && melee(atk) ? smites(d) : null;
  // One slot goes with one hit: beside a smite no other dice are paid with a second.
  const extras = acts.extrasFor(d).filter((x) => (x.always || ticked.has(x.key)) && !x.off && !(x.cost?.slot && ways?.length) && x.fits(atk));
  const smite = ways?.length ? ways.find((w) => w.key === smiteWith) || ways[0] : null;
  return { extras: smite ? [...extras, { ...smite, key: SMITING, name: SMITE.name, type: 'radiant', once: true }]
    : extras, smite };
}

/**
 * What rollAttack() is given for this attack as everything stands now: the boxes, the
 * armed mode, the table's rules. swing() rolls it and a forecast is worked out from it,
 * so the two start from the same.
 */
export function swingTerms(atk, d) {
  const { extras, smite } = chosen(atk, d);
  const flank = flanking(atk);
  const ticks = tickedOn(getState().tableRules, asHit(atk, d), ticked);
  // On the stage: how they stand to the foe they aim at.
  const place = edgeOf(weaponFar(atk));
  return { extras, smite, flank, ticks, place: standing(weaponFar(atk)), how: { advantage: armed() === 'adv' || Boolean(place?.advantage), disadvantage: armed() === 'dis' || Boolean(place?.disadvantage), stood: place?.words, flank, ticks,
    crits: settingsOf(getState().tableRules, 'critical-hits')?.damage, extraDamage: acts.asDamage(atk, extras) } };
}

/** " + 3d6 + 2d8" for beside the weapon's own dice, or nothing. */
export const addedDice = (atk, d) => chosen(atk, d).extras.map((x) => ` + ${x.dice}`).join('');

/** What flanking gives this attack as its box stands now, or null. */
const flanking = (atk) => (ticked.has(FLANK) && melee(atk) ? flankGives(getState().tableRules) : null);

/** An attack as the ticks of core/fight.js read it. */
const asHit = (atk, d) => ({ ranged: Boolean(atk.ranged), weapon: atk.kind === 'weapon', types: atk.damageTypes || [], pb: d.proficiencyBonus || 0, swims: d.speeds?.swim > 0 });

/** One box. `hint` says what it needs. */
function box({ name, says = name, dice, hint, on, off = false, more = null, onTick }) {
  return el('div', { class: `extra${on ? ' is-on' : ''}` },
    el('label', {}, el('input', { type: 'checkbox', checked: on, disabled: off, 'aria-label': says,
      onChange: (e) => onTick(e.target.checked) }),
    el('span', {}, el('strong', {}, name), dice ? ` ${dice}` : '', el('small', {}, hint))), more);
}

/** The boxes this hero has, or null. `redraw` draws the screen they are on. */
export function extrasBar(d, redraw) {
  own(d);
  const flip = (key) => (on) => { if (on) ticked.add(key); else ticked.delete(key); redraw(); };
  const later = hitFirst(getState().tableRules);
  const smiting = !later && ticked.has(SMITING) && smites(d)?.length > 0;
  const all = acts.extrasFor(d);
  const boxes = all.map((x) => {
    if (x.always) return el('p', { class: 'fine' }, `${x.name} ${x.dice}: added for you ${x.when}`);
    const off = Boolean(x.off || (x.cost?.slot && smiting));
    // Two of one feature have the same name, and their dice tell them apart.
    const says = all.some((y) => y !== x && y.name === x.name) ? `${x.name}, ${x.dice}${x.cost ? ', with a price' : ''}` : x.name;
    return box({ name: x.name, says, dice: x.dice, hint: off && !x.off ? 'not in the same hit as a smite: that takes a slot already' : x.when, on: ticked.has(x.key) && !off, off, onTick: flip(x.key) });
  });

  const flank = d.attacks.some(melee) && flankGives(getState().tableRules);
  if (flank) {
    boxes.unshift(box({ name: 'Flanking', dice: flank.words, on: ticked.has(FLANK), onTick: flip(FLANK),
      hint: 'to hit in melee, when an ally stands on the other side of the foe. Untick it when that ends' }));
  }

  const place = counts();
  if (place) {
    boxes.unshift(box({ name: 'Where you stand', on: place.on, onTick: (on) => { place.flip(on); redraw(); },
      hint: 'long range, a foe on you or a foe that is down counts in your attacks on this foe. Untick it when the DM says otherwise' }));
  }

  // Where they stand and how they strike: folded, for most evenings need none of it.
  const about = ticksFor(getState().tableRules, d.attacks.map((a) => asHit(a, d)));
  if (about.length) {
    const on = about.filter((t) => ticked.has(t.id));
    boxes.push(el('details', { class: 'extras-more', 'data-keep': 'extras:ticks', open: on.length > 0 || null, 'data-opened': String(on.length > 0) },
      el('summary', {}, 'More about this attack', on.length ? el('small', {}, ` ${on.map((t) => t.name).join(', ')}`) : null),
      about.map((t) => box({ name: t.name, dice: t.words, hint: t.hint, on: ticked.has(t.id), onTick: flip(t.id) }))));
  }

  const ways = smites(d);
  if (ways && later) boxes.push(el('p', { class: 'fine' }, ways.length ? `${SMITE.name}: offered on the roll, once a melee attack hits` : `${SMITE.name}: no slot left`));
  else if (ways) {
    const on = ticked.has(SMITING) && ways.length > 0;
    const now = ways.find((w) => w.key === smiteWith) || ways[0];
    const pick = on && ways.length > 1 ? el('select', { 'aria-label': 'Slot for Divine Smite',
      onChange: (e) => { smiteWith = e.target.value; redraw(); } },
    ways.map((w) => el('option', { value: w.key, selected: w === now },
      wayWords(w)))) : null;
    boxes.push(box({ name: SMITE.name, dice: now?.dice, on, off: !ways.length, more: pick, onTick: flip(SMITING),
      hint: ways.length ? 'after a melee hit, as your bonus action. Rolling with it spends the slot. To wait for the hit, cast it from Spells'
        : 'no slot left' }));
  }

  const rage = d.toggles.find((t) => t.key === 'rage');
  if (rage) {
    const on = (d.toggleState.rage ?? rage.default) === 'raging';
    const left = d.resources.find((r) => r.name === 'Rage')?.current ?? 0;
    boxes.unshift(box({ name: 'Rage', on, off: !on && (Boolean(rage.blocked) || left < 1),
      hint: rage.blocked || (on ? 'the bonus is in your Strength attacks already' : left ? `spends 1 of the ${left} left` : 'none left'),
      onTick: async (want) => {
        if (!secondTap('rage')) await oneAtATime('rage', () => stand('rage', want ? 'raging' : 'calm'));
        redraw();
      } }));
  }
  return boxes.length ? el('div', { class: 'extras', role: 'group', 'aria-label': 'Extra dice' }, boxes) : null;
}

/**
 * Under a roll just made, {kind, label, total, settle}: the dice they may still
 * add, once. `settle` puts right what hung on the total; null when no die can.
 */
export function offerDice(card, roll, redraw, { character, derived } = getState()) {
  if (!derived?.offers?.length || roll.settle === null) return;
  import('../../ui/components/effects.js').then(async (m) => { await m.ready(); m.offerOn(card, roll, character, derived, redraw); }).catch(() => {});
}

/**
 * For offerDice(): what a die does to a death save that is counted already.
 * Null for one that no die changes: a 1, a 20 and a success stay what they are.
 * `change(edit)` saves the hero, and answers nothing when that was refused.
 */
export const deathAfterAll = (res, change, whose = {}) => (res.outcome !== 'failure' ? null : async (total) => {
  if (total < (res.dc ?? 10)) { toast('It stays a failure', 'bad'); return true; }
  let counted = false;
  if (!await change((hero) => { const out = acts.turnDeathSave(hero); counted = out.counted; return out.hero; })) return false;
  if (counted) await logAfter('journal', { text: `The death save is a success after all, with ${total}` }, whose);
  toast(counted ? 'That makes it a success' : 'There is nothing to save from any more', 'ok');
  return true;
});

/* ---------- a second try at a check or a save that is on its card ---------- */

const TRIED = ['check', 'skill', 'tool', 'save'];
const MIND = { name: 'Tactical Mind', dice: '1d10', pool: 'Second Wind' };
const HEROIC = 'Heroic Inspiration';
const tries = new Set();        // the rolls whose cards may still change

const windLeft = (d) => d.resources.find((r) => r.name === MIND.pool)?.current || 0;
/** Can they add its d10 to a check that failed? */
export const hasMind = (d) => d.features.some((f) => f.name === MIND.name) && windLeft(d) > 0;

/** What a roll puts on the record. A 20 is a critical only where the faces decide. */
export const rollPayload = (kind, label, r, as = kind) => safeRollPayload({ kind, label, faces: r.faces, nat: r.nat, total: r.total,
  advantage: r.advantage, disadvantage: r.disadvantage, crit: facesDecide(as) && r.isCrit, fumble: facesDecide(as) && r.isFumble });

/**
 * The roll with its lowest d20 fallen again on `face`. Which die counts is
 * asked anew, and the floor holds as before. All that was added stays.
 */
export function fallenAgain(r, face, floor = null) {
  const faces = [...r.faces];
  faces[faces.indexOf(Math.min(...faces))] = face;
  const nat = r.advantage ? Math.max(...faces) : r.disadvantage ? Math.min(...faces) : faces[0];
  const { lifted: was, ...rest } = r;
  const lifted = floor && nat < floor.at ? { from: nat, to: floor.at } : null;
  return { ...rest, faces, nat, isCrit: nat === 20, isFumble: nat === 1, ...(lifted ? { lifted } : {}),
    total: r.total - (was?.to ?? r.nat) + (lifted?.to ?? nat) };
}

const plus = (r, die) => ({ ...r, total: r.total + die.n, added: [...(r.added || []), die] });
const without = (r, die) => ({ ...r, total: r.total - die.n, added: r.added.filter((x) => x !== die) });

/**
 * Put a roll on its card with what may still change it. `one` is:
 *   kind, label, roll, floor
 *   card      the card it is on; `said` is what cardModel() was given for it
 *   hero      whose roll it is, when that is not who is in hand by now
 *   dc        the DC, or null when this player does not know it
 *   settle    as in offerDice(): what hung on the total
 *   passes(r) for a death save, where a 1 and a 20 are more than a number
 *   again(r)  puts a death save right that was rolled again. False when that was not saved.
 *   heard(total, nat, words)  for a check the DM asked for: told each time the
 *             total on the card has become another one, by whatever way, with
 *             what it was changed by ("Tactical Mind and Heroic Inspiration").
 *             `settle` is not for that: it is never asked by Tactical Mind.
 */
export function secondTry(one, redraw) {
  if (!TRIED.includes(one.kind)) { offerDice(one.card, { ...one, total: one.roll.total }, redraw); return; }
  const st = { ...one, redraw, hero: one.hero ?? getState().character?.id, names: [], lines: [], mind: null, told: one.roll.total };
  if (st.settle === null && !st.again) return;
  tries.add(st);
  // Another roll has been made: a thumb on its way to a skill must not spend something here.
  st.card.addEventListener('older', () => paintTries(st));
  show(st);
}

const passed = (st, r = st.roll) => (st.passes ? st.passes(r) : st.dc === null ? Boolean(st.yes) : makesIt(r, st.dc, st.said?.byFace));

/** The card as it stands now: one total, and under it what may still be done. */
function show(st) {
  const { mind } = st;
  if (st.changed) {
    amendCard(st.card, cardModel({ ...st.said, roll: st.roll, label: [st.label, inWords(st.names)].filter(Boolean).join(', with '),
      lines: [...st.lines, mind?.on && (mind.paid ? `One use of ${MIND.pool} is spent` : !asking(st) && `No use of ${MIND.pool} is spent: it still fails`)].filter(Boolean) }));
  }
  // Dice others gave are offered anew, on the total as it is now. In a frame
  // of its own, because that file is fetched and may come after the next change.
  st.offers?.remove();
  if (st.settle !== null && !passed(st) && getState().character?.id === st.hero) {
    st.offers = el('div', {});
    st.card.append(st.offers);
    const given = st.roll.total;
    offerDice(st.offers, { kind: st.kind, label: st.label, total: given, settle: (sum) => dieFell(st, sum, given) }, st.redraw);
  }
  paintTries(st);
  // Every way a total changes ends here: a die added, a die fallen again, and
  // Tactical Mind taken off again when it could not be paid for.
  if (st.heard && st.roll.total !== st.told) {
    st.told = st.roll.total;
    try {
      st.heard(st.roll.total, st.roll.nat, inWords([...st.names, ...(st.redone ? [HEROIC] : [])]) || 'nothing added after all');
    } catch (err) { console.error('[extras] heard threw', err); }
  }
}

/** With no DC, only the player hears whether that was enough. */
const asking = (st) => Boolean(st.mind?.on && !st.mind.paid && st.dc === null && st.no !== st.roll.total);

/** The dice of others that they hold for a roll like this one. */
const lentTo = (st, d) => (st.settle === null ? []
  : d.offers.filter((o) => !o.less && o.keys.some((k) => k.split(':')[0] === (st.kind === 'save' ? 'save' : 'check'))));

/** Could it pass with everything in hand at its best? Where it cannot, nothing is offered that would be spent for nothing. */
function hopeful(st, mind, heroic, d) {
  if (st.dc === null) return true;
  const r = heroic ? fallenAgain(st.roll, 20, st.floor) : st.roll;
  const more = [...(mind ? [MIND] : []), ...lentTo(st, d)].reduce((n, x) => n + spread(x.dice).max, 0);
  return passed(st, { ...r, total: r.total + more });
}

/** A chance to pass with each thing in hand, for a DC that is known: ["55% with Heroic Inspiration"]. */
function odds(st, mind, heroic, d) {
  if (st.dc === null) return [];
  const die = (dice) => [...spread(dice).chances].reduce((sum, [n, p]) => sum + (passed(st, { ...st.roll, total: st.roll.total + n }) ? p : 0), 0);
  return [mind && [die(MIND.dice), MIND.name],
    heroic && [Array.from({ length: 20 }, (_, i) => passed(st, fallenAgain(st.roll, i + 1, st.floor))).filter(Boolean).length / 20, HEROIC],
    ...lentTo(st, d).map((o) => [die(o.dice), o.from])].filter(Boolean).map(([p, name]) => {
    const { figure, words } = chanceWords(p);
    return [`${figure}`, el('span', { class: 'vh' }, ` (${words})`), ` with ${name}`];
  });
}

function paintTries(st) {
  const { character, derived: d } = getState();
  const had = st.area?.contains(document.activeElement) || document.activeElement === st.card;
  st.area?.remove();
  // What was spent hangs on a card that asks, is at work or has something to count: that one stays up.
  if (st.busy || st.unsaved) st.card.dataset.asks = ''; else delete st.card.dataset.asks;
  const mine = d && character?.id === st.hero;
  const button = (words, work) => el('button', { type: 'button', class: 'act small', disabled: Boolean(st.busy), onClick: () => press(st, work) }, words);
  let inside = [];
  if (st.unsaved) inside = [button('Count it', count)];
  else if (mine && asking(st)) {
    st.card.dataset.asks = '';
    inside = [el('p', {}, 'Did that make it?'), button('Yes', () => answer(st, true)), button('No', () => answer(st, false))];
  } else if (mine && !passed(st) && st.card === st.card.parentElement?.lastElementChild) {
    let mind = st.kind !== 'save' && !st.mind?.on && hasMind(d);
    let heroic = !st.redone && Boolean(character.inspiration);
    // A 20 that lies there already falls no better.
    const best = fallenAgain(st.roll, 20, st.floor);
    if (st.dc !== null && best.total <= st.roll.total && !passed(st, best)) heroic = false;
    if (!hopeful(st, mind, heroic, d)) mind = heroic = false;
    const said = odds(st, mind, heroic, d);
    if (said.length) inside.push(el('p', {}, 'To pass: ', ...said.flatMap((x, i) => [i ? ', ' : '', ...x])));
    else if (mind) inside.push(el('p', {}, 'If that failed:'));
    if (mind) inside.push(button(`Add ${MIND.dice}: ${MIND.name}`, addMind));
    if (heroic) inside.push(button(`Roll again: ${HEROIC}`, rollAgain));
    if (!st.open && (mind || heroic)) {
      inside.unshift(el('button', { type: 'button', class: 'act ghost small rc-more', 'aria-expanded': 'false',
        onClick: () => { st.open = true; paintTries(st); } }, 'A second try'));
    }
  }
  st.area = el('div', { class: 'rc-tries' }, inside);
  if (inside.length) { st.card.append(st.area); fitCards(st.card); }
  if (had) {
    st.card.tabIndex = -1;
    ([...st.card.querySelectorAll('.rc-tries button:enabled, .rc-offers button:enabled')].find((b) => b.offsetWidth) || st.card).focus({ preventScroll: true });
  }
}
// Spent on another screen, or by another card: it is offered nowhere any more.
watch('character', () => {
  for (const st of tries) if (st.card.isConnected) paintTries(st); else tries.delete(st);
});

/** One press at a time on a card, however often a thumb bounces. */
async function press(st, work) {
  if (st.busy) return;
  st.busy = true;
  paintTries(st);
  try { await work(st); } finally { st.busy = false; if (st.card.isConnected) paintTries(st); }
}

const tellAgain = (st, words, r) => {
  logAfter('journal', { text: `${st.label}, ${words}` }, { characterId: st.hero });
  // Only a d20 that fell just now goes on the record as a face: they are counted.
  logAfter('roll', r || safeRollPayload({ kind: st.kind, label: st.label, total: st.roll.total }), { characterId: st.hero });
};

/** The d10 is paid for by a check that passes with it, and by no other. False when it could not be paid. */
async function pay(st) {
  let out;
  // Another hero may have been picked up since, and their Second Wind is not this one's.
  const saved = getState().character?.id === st.hero && await saveWorked((c, d) => {
    out = spendResource(c, d, MIND.pool);
    if (out.error) throw new Error(`No use of ${MIND.pool} left`);
    c.resourceState = out.resourceState;
  });
  if (!saved) {
    // The die is off the total again. It has fallen, though, and does not fall better next time.
    st.roll = without(st.roll, st.mind.die);
    st.names = st.names.filter((n) => n !== MIND.name);
    st.mind.on = false;
    return false;
  }
  st.mind.paid = true;
  for (const ev of out.events) await logAfter(ev.type, ev.payload, { characterId: st.hero });
  return true;
}
const mindDue = (st) => st.mind?.on && !st.mind.paid && st.dc !== null && passed(st);

async function addMind(st) {
  st.mind ||= { die: { n: roll(MIND.dice).total, from: MIND.name, dice: MIND.dice } };
  st.mind.on = true;
  st.changed = true;
  st.roll = plus(st.roll, st.mind.die);
  st.names.push(MIND.name);
  if (mindDue(st) && !await pay(st)) { show(st); return; }
  tellAgain(st, `with ${MIND.name}: ${st.roll.total}`);
  show(st);
  st.redraw();
}

async function answer(st, yes) {
  if (yes) {
    if (!await pay(st)) { tellAgain(st, `without ${MIND.name} after all: ${st.roll.total}`); show(st); return; }
    st.yes = true;
  } else st.no = st.roll.total;
  show(st);
  st.redraw();
}

/** Spent first, and only then the die falls: a roll that is on the screen is played. */
async function rollAgain(st) {
  const saved = await saveWorked((c) => {
    if (!c.inspiration) throw new Error(`Your ${HEROIC} is spent already`);
    c.inspiration = false;
  });
  if (!saved) return;
  const face = roll('1d20').total;
  const was = Math.min(...st.roll.faces);
  st.roll = fallenAgain(st.roll, face, st.floor);
  st.redone = true;
  st.changed = true;
  st.lines.push(`${HEROIC}: the ${was} became ${face === was ? `another ${face}` : `a ${face}`}`);
  await logAfter('inspiration_spent', undefined, { characterId: st.hero });
  if (mindDue(st)) await pay(st);
  tellAgain(st, `rolled again with ${HEROIC}: ${fmt(st.roll)}`,
    { ...rollPayload(st.kind, st.label, st.roll, st.said.kind), faces: [face] });
  st.owed = st.again ? async () => {
    const next = await st.again(st.roll);
    if (next === false) return false;
    st.settle = next;
    return true;
  } : st.settle ? () => st.settle(st.roll.total, st.roll) : null;
  await count(st);
}

/** Put right what hung on the total. When that was not saved, the button for it stays. */
async function count(st) {
  st.unsaved = false;
  show(st);
  st.unsaved = Boolean(st.owed) && await st.owed() === false;
  show(st);
  if (st.unsaved) return;
  st.owed = null;
  st.redraw();
}

/**
 * A die of somebody else's was added, by offerDice(). It put a card of its own
 * up: that one goes, and this card has the die. False when what hung on it was not saved.
 */
async function dieFell(st, sum, given) {
  const before = st.roll;
  const start = `${st.label}, with `;
  const theirs = [...document.querySelectorAll('#rollcards .rollcard')].reverse()
    .find((c) => ![...tries].some((x) => x.card === c) && c.querySelector('.rc-label')?.textContent.startsWith(start));
  const name = theirs?.querySelector('.rc-label').textContent.slice(start.length) || 'a die';
  st.roll = plus(before, { n: sum - given, from: name });
  if (st.settle && await st.settle(st.roll.total, st.roll) === false) { st.roll = before; return false; }
  st.names.push(name);
  st.changed = true;
  if (theirs) dropCard(theirs);
  if (mindDue(st)) await pay(st);
  // The die told its own total. When another came in between, that is not the one that counts.
  if (st.roll.total !== sum) tellAgain(st, `with ${inWords(st.names)}: ${st.roll.total}`);
  show(st);
  return true;
}

/** Change a stance, and pay for it. False when it was refused. */
export async function stand(key, value) {
  let res;
  const saved = await saveWorked((c, d) => {
    res = acts.setStance(c, d, key, value);
    if (res.error) throw new Error(res.error);
    Object.assign(c, res.patch);
  });
  if (!saved) return false;
  for (const ev of res.events) await logAfter(ev.type, ev.payload);
  return true;
}

/** The smite as the book has it, for what a casting asks. */
const smiteSpell = () => (getState().compendium?.spells || []).find((s) => s.name === SMITE.name)
  || { ...SMITE, id: 'divine-smite', castingTime: 'Bonus Action' };

/**
 * Roll an attack with whatever is ticked. Null when a smite could not be paid
 * for, or was called off: then nothing was rolled as far as anybody knows.
 *
 * What the smite asks is asked before the dice fall, because a roll that is on
 * the screen is played. They fall before the slot is spent, because a natural
 * 1 is a miss and a miss smites nobody.
 */
export async function swing(atk, d) {
  const what = atk.key || atk.id || atk.name;
  if (paidFor === what && performance.now() - paidLast < BOUNCE_MS) return null;
  const res = await swings(() => swingNow(atk, d, what), what);
  // An attack roll ends hiding, after it: this one had its advantage. The next
  // attack waits until that is known, and this one is not held up by it.
  if (res) swings(() => comeOut('attack').catch(() => {}));
  return res;
}

const HIDDEN = 'own:hidden';
const WHY_SEEN = { attack: 'you made an attack roll', words: 'that spell has words' };

/**
 * The hero in hand hid with the Hide action (the DM laid "Hidden" on them),
 * and has now made an attack roll ('attack') or cast a spell with a Verbal
 * component ('words'): "You stop being hidden immediately after" either. It
 * does nothing for who is not hidden, and for any other reason.
 */
export async function comeOut(why) {
  const { character, derived } = getState();
  const on = WHY_SEEN[why] && (character?.effects || []).find((e) => e && e.key === HIDDEN && !e.over);
  if (!on) return;
  // Thief 9: a Stealth Attack "doesn't end that condition on you if you end the
  // turn behind Three-Quarters Cover or Total Cover". Where they end it, the app cannot know.
  if (why === 'attack' && derived?.features?.some((f) => f.name === 'Supreme Sneak')) {
    toast('Supreme Sneak: the DM says if you are still hidden.', 'info');
    return;
  }
  const fx = await import('../../ui/components/effects.js');
  if (await fx.takeOff({ hero: character.id }, on.id)) toast(`You are not hidden any more: ${WHY_SEEN[why]}.`, 'warn');
}
/** Another weapon while the first is being paid for is the next attack. */
const swings = inTurn();

/** When a smite was last paid for: a bounce after it is no second attack. */
const BOUNCE_MS = 450;
let paidLast = 0;
let paidFor = null;

/** The smite is paid for: its spell, with what casting it asks. Null when it was called off or could not be paid. */
async function paySmite(spell, smite, yes) {
  const paid = await payCast(spell, smite.how, undefined, yes);
  if (!paid) return null;
  sfx.spellIs(spell);
  const line = castEvent(paid.hero, spell, paid, { res: null, ask: null });
  await logAfter(line.type, line.payload, { characterId: line.characterId });
  return paid;
}

const wayWords = (w) => `${w.key === 'free' ? 'Free' : `Level ${w.level} slot`}: ${w.dice}`;

/**
 * "As a Bonus Action, immediately after hitting": what the card of a melee hit
 * offers, for damageStep(). Null for who has no smite, or no slot for one.
 */
export function smiteAfter(atk, d, crit) {
  if (!melee(atk) || !smites(d)?.length) return null;
  const hero = d.id;
  return { name: SMITE.name, add: async () => {
    // The sheet as it is now: a slot may be gone since the roll.
    const ways = getState().characterId === hero ? smites(getState().derived) : null;
    if (!ways?.length) { toast('No slot is left for the smite', 'warn'); return null; }
    const key = ways.length === 1 ? ways[0].key : await actionSheet({ title: `${SMITE.name}: with which slot?`, actions: ways.map((w) => ({ id: w.key, label: wayWords(w) })) });
    const smite = ways.find((w) => w.key === key);
    if (!smite) return null;
    const spell = smiteSpell();
    const yes = await askFirst(spell, smite.how);
    if (!yes || !await paySmite(spell, smite, yes)) return null;
    const { total } = roll(smite.dice, { crit, crits: settingsOf(getState().tableRules, 'critical-hits')?.damage });
    return { amount: total, type: 'radiant', source: SMITE.name, says: `${SMITE.name}, ${smite.dice}` };
  } };
}

async function swingNow(atk, d, what) {
  const { smite } = chosen(atk, d);
  const spell = smite && smiteSpell();
  const yes = smite && await askFirst(spell, smite.how);
  if (smite && !yes) return null;
  const { extras, flank, ticks, how } = swingTerms(atk, d);
  const face = takeFace();
  const res = acts.rollAttack(atk, d, face ? { ...how, rng: { ...defaultRng, die: (sides) => (sides === 20 ? face : defaultRng.die(sides)) } } : how);
  if (smite && !res.fumble) {
    if (!await paySmite(spell, smite, yes)) return null;
    paidLast = performance.now();
    paidFor = what;
  }
  // The rest of what was ticked and has a price: paid with the roll, as a smite is. The app does not know the foe's
  // Armor Class here, so only a natural 1 is a miss it can be sure of, and the box says so.
  const dear = res.fumble ? [] : extras.filter((x) => x.cost);
  if (dear.length) {
    let paid;
    const saved = await saveWorked((c, now) => {
      paid = acts.payExtras(c, now, dear);
      if (paid.error) throw new Error(paid.error);
      Object.assign(c, paid.patch);
    });
    if (!saved) return null;
    paidLast = performance.now();
    paidFor = what;
    for (const ev of paid.events) await logAfter(ev.type, ev.payload);
  }
  takeRollMode();
  // Said, not refused: the DM may have ended it a moment ago.
  if (d.condition.idle.length) toast(`${d.condition.idle[0]}: by the rules you can take no action`, 'warn');
  const used = res.fumble ? [] : extras.filter((x) => x.once);
  for (const x of used) ticked.delete(x.key);
  // A called shot was for this one attack, whatever became of it.
  const spent = ticksFor(getState().tableRules, [asHit(atk, d)]).filter((t) => t.once && ticks?.ids.includes(t.id));
  for (const t of spent) ticked.delete(t.id);
  if (res.fumble && smite) toast('A miss, so no slot was spent on the smite', 'info');
  else if (res.fumble && extras.some((x) => x.cost)) toast('A natural 1 misses, so nothing was spent on the extra dice', 'info');
  return { ...res, flank, ticks, usedUp: used.length > 0 || spent.length > 0 };
}
