/**
 * Casting from the sheet, and the Font of Magic beside it.
 *
 * The rules are core/casting.js and core/sorcery.js. What is asked and how it
 * is paid for is agree.js. This is the way from the tap to the line in the
 * Story: which slot, what there is to agree to, the payment, the dice, the
 * line, and what the player is told.
 */

import { el, getState, toast } from '../../core/store.js';
import { describe, logAfter } from '../../core/events.js';
import { dataFile } from '../../core/db.js';
import { gainTemp } from '../../core/engine.js';
import { settingsOf } from '../../core/tablerules.js';
import { howItWorks } from '../../core/spellwork.js';
import { gearLack } from '../../core/materials.js';
import { hitFirst, holdBlow, holdHits } from '../../core/twostep.js';
import { payFor, planSpell, pointChoices, pointsLack, pointsOf, pointWords, rollSpell, slotChoices } from '../../core/spellcast.js';
import * as sfx from '../../core/sfx.js';
import {
  askOf, askWords, canRitual, castEvent, castWords, loadMaterials, needsFocus, ritualMinutes, targetsAt,
} from '../../core/casting.js';
import { MADE, fontEvent, fontOffers, pointsFromSlot, slotFromPoints } from '../../core/sorcery.js';
import { saveWorked } from '../../app.js';
import { actionSheet, askSheet } from '../../ui/kit.js';
import { askFirst, fightRuns, paidAlready, payCast } from './agree.js';
import { heal, healWho, reaches } from './heal.js';
import { newTap, oneAtATime, secondTap, stillBusy, tapped } from '../../ui/taps.js';
import { comeOut } from './extras.js';
import { edgeOf, spellFar } from '../fight/stage.js';

/**
 * What the spells do in numbers. A big file that only casting needs, so it is
 * asked for when there is something to cast and not when the page opens. When
 * it cannot be had, a spell is cast as its text and nothing is rolled.
 */
let mechanics = null;
let numbersNow = null;
export function spellNumbers() {
  mechanics ||= dataFile('spell-mechanics.json').then((x) => { numbersNow = x.mechanics; return numbersNow; })
    .catch(() => { mechanics = null; return null; });
  return mechanics;
}

/**
 * What a casting at this level would do, by the numbers as far as they are here:
 * { plan, ask, targets, known }. `plan` is what is rolled and may be null, `ask` is the
 * save the DM is asked for. A forecast starts here and castIt() ends here.
 */
export function castPlan(spell, d, level = spell.level) {
  const mech = howItWorks(spell, numbersNow);
  const plan = planSpell(spell, mech, d, { slotLevel: level });
  const targets = targetsAt(spell, level);
  return { plan, targets, ask: askOf(spell, mech, plan, null, { d, targets }), known: Boolean(numbersNow || spell.custom) };
}
/** What rollSpell() is given besides the plan. */
export function castHow(plan, mode, spell = null) {
  if (plan?.kind !== 'attack') return {};
  const chosen = mode();
  // On the stage: how the caster stands to the foe they aim at.
  const place = spell && edgeOf(spellFar(spell));
  return { ...chosen, advantage: Boolean(chosen?.advantage || place?.advantage), disadvantage: Boolean(chosen?.disadvantage || place?.disadvantage), ...(place ? { stood: place.words } : {}),
    crits: settingsOf(getState().tableRules, 'critical-hits')?.damage };
}

/**
 * Cast a CHOSEN spell: pays for it, names it in the chronicle, takes up
 * Concentration when the spell asks for it, and rolls what the caster rolls.
 *
 * `how` is empty for "whatever fits", {pact: true|false} for one kind of slot,
 * {pool} for a feature's own free casting, {free} for at will, {ritual} for a
 * Ritual, {points} for a class that pays with points. When a bigger slot is there and does more, the player says which.
 * `screen` is the sheet's part: {rollMode, rolled, tell, draw, gift, fx}.
 * `gift` says what the spell lays on somebody and `fx` is ui/components/effects.js
 * once it is here.
 *
 * One tap is one casting. The spell's buttons are deaf from the tap to the
 * line in the Story, however long a slow phone takes over any part of it.
 */
export async function castSpell(spell, how, screen) {
  const tap = `cast:${spell.id}`;     // another spell right after is another spell
  if (stillBusy(tap)) toast(`Still casting ${spell.name}`, 'info');
  if (secondTap(tap)) return;
  // Called off, the next tap is a new one. Cast, a thumb may still be bouncing.
  const cast = await oneAtATime(tap, () => castOnce(spell, how, screen));
  if (cast) tapped(tap); else newTap(tap);
  return Boolean(cast);
}

/**
 * True when it was cast. In order: which slot, what there is to agree to, who
 * gets it, and only then the payment, once. A spell against a foe has to hit
 * it, or it saves, so who gets that one is asked after the dice.
 */
async function castOnce(spell, how, screen) {
  // The prices of the materials too. Without that file nothing is asked about them.
  const [numbers] = await Promise.all([spellNumbers(), loadMaterials()]);
  const mech = howItWorks(spell, numbers);
  const gear = how.held ? null : gearLack(spell, getState().derived);
  if (gear?.shut) { toast(`${spell.name} needs ${gear.what}. There is none in your pack.`, 'bad'); return false; }
  const before = paidAlready(spell);       // the last press, whose answer was lost
  let pay = how;
  if (how.points && before) pay = { pool: pointsOf(getState().derived, spell)?.pool, level: before.level };
  else if (how.points) {
    const { derived: d } = getState();
    const levels = pointChoices(d, spell);
    if (!levels.length) { toast(pointsLack(d, spell), 'bad'); return false; }
    const by = pointsOf(d, spell);
    const pick = levels.length === 1 ? '0' : await actionSheet({ title: `${spell.name}: at which level?`,
      actions: levels.map((x, i) => ({ id: String(i), label: [`Level ${x.level}, ${pointWords(by, x.n)}`,
        castWords(planSpell(spell, mech, d, { slotLevel: x.level }), targetsAt(spell, x.level))].filter(Boolean).join(': ') })) });
    if (pick === null) return false;
    pay = { pool: by.pool, level: levels[Number(pick)].level };
  }
  if (spell.level > 0 && !how.slot && !how.points && !how.free && !how.pool && !how.ritual && !how.held && !before) {
    const { derived: d } = getState();
    const slots = slotChoices(d.spellcasting, spell, how.pact ?? null);
    if (slots.length > 1) {
      const pick = await actionSheet({ title: `${spell.name}: which slot?`,
        actions: slots.map((slot, i) => ({ id: String(i), label: [`Level ${slot.level}${slot.pact ? ' pact' : ''}`,
          castWords(planSpell(spell, mech, d, { slotLevel: slot.level }), targetsAt(spell, slot.level))]
          .filter(Boolean).join(': ') })) });
      if (pick === null) return false;
      pay = { slot: slots[Number(pick)] };
    }
  }
  const one = await screen.gift({ spell: spell.id, ...(before?.owed ? { act: before.owed } : {}) });
  const fx = screen.fx();
  const alone = (level) => Boolean(fx?.lastsAlone(spell.id, level));
  try {
    const yes = await askFirst(spell, pay, mech, { alone });
    if (!yes) return false;
    let said = one ? null : 'nobody';
    if (one && !one.harm) {
      const { character, derived } = getState();
      const would = before || payFor(character, derived, spell, pay);
      if (!would.error) said = await fx.choose(one, would.level);
      if (said === 'off') {
        if (before?.owed) await fx.finish(one, said);
        return false;
      }
    }
    // Hit points: who gets them is asked before they are paid for as well.
    const heals = planSpell(spell, mech, getState().derived)?.kind === 'healing';
    let whom = null;
    if (heals && !one) {
      whom = await healWho(spell.name, { most: reaches(spell) });
      if (whom === 'off') return false;
    }
    const act = one?.act || fx?.newAct();
    // With nobody here to get it, and no Concentration to give it from later, it is owed as well.
    const owes = (level) => (one ? said !== 'nobody' && { act, name: one.spec.name }
      : spell.concentration && alone(level) && { act, name: spell.name });
    const done = await castIt(spell, pay, mech, yes, { numbers, screen, how, alone, owes });
    if (!done) return false;
    // The last press had paid after all, and only the save could tell. What it
    // wrote down as owed is given, and from the slot that it took.
    if (one && done.owed && done.owed !== one.act) {
      fx.goOnAs(one, done.owed);
      if (said?.act) {
        const took = Math.max(one.spec.level || 0, done.level || 0);
        said = said.level === undefined || said.level === took ? { ...said, act: done.owed } : null;
      }
    }
    // The DM is asked for the save, and it puts the spell on whoever fails. Left to that, it stays owed until then.
    if (one) one.leave = one.onFail && Boolean(done.owed) && done.asked;
    if (one && (said !== 'nobody' || done.owed)) {
      said ||= await fx.choose(one, done.level);
      if (said !== 'leave') await fx.finish(one, said);
    }
    // False Life: the caster's own, and they do not add up.
    const lasts = !one && spell.range === 'Self' && planSpell(spell, mech, getState().derived)?.kind === 'temp' && done.rolled?.sum;
    if (lasts) await saveWorked((c) => { Object.assign(c, gainTemp(c, lasts)); }, { sure: ['hp'] });
    const to = whom?.to || (heals && one && said?.to);
    if (to && done.rolled?.sum > 0) await heal(to, done.rolled.sum, spell.name);
    return true;
  } finally { fx?.release(one); screen.draw(); }
}

/** Ready a spell: it is paid for now and held, and nothing is rolled. True when it is. */
export async function holdSpell(spell, ready) {
  await loadMaterials();
  const gear = gearLack(spell, getState().derived);
  if (gear?.shut) { toast(`${spell.name} needs ${gear.what}. There is none in your pack.`, 'bad'); return false; }
  const slots = spell.level ? slotChoices(getState().derived.spellcasting, spell, null) : [];
  const pick = slots.length > 1 ? await actionSheet({ title: `${spell.name}: which slot?`, actions: slots.map((s, i) => ({ id: String(i), label: `Level ${s.level}${s.pact ? ' pact' : ''}` })) }) : '0';
  if (pick === null) return false;
  const how = { ...(slots.length ? { slot: slots[Number(pick)] } : {}), ready };
  const yes = await askFirst(spell, how, null);
  const done = yes && await payCast(spell, how, null, yes);
  if (!done) return false;
  for (const ev of done.events) await logAfter(ev.type, ev.payload);
  return true;
}

/**
 * Does casting this end hiding? 'words' for a spell with a Verbal component,
 * 'attack' for one that makes an attack roll, else null. (SRD, Hide: "you make
 * an attack roll, or you cast a spell with a Verbal component".)
 */
export const spokenOrAimed = (spell, plan) => (/(^|[^A-Za-z])V([^A-Za-z]|$)/.test(String(spell?.components || '')) ? 'words'
  : plan?.kind === 'attack' ? 'attack' : null);

/** Pay, roll and tell. Resolves what payCast() did, or null. */
async function castIt(spell, pay, mech, yes, { numbers, screen, how, alone, owes }) {
  // Nothing is rolled until it is paid for: a refused casting that left its
  // dice on the screen would be played.
  const done = await payCast(spell, pay, mech, yes, { alone, owes });
  if (!done) return null;

  const { was, level, targets } = done;
  const plan = planSpell(spell, mech, was, { slotLevel: level });
  const res = plan && rollSpell(plan, was, castHow(plan, screen.rollMode, spell));
  const ask = askOf(spell, mech, plan, res, { d: was, targets });
  const hold = Boolean(res?.hits.length) && plan.kind === 'attack' && hitFirst(getState().tableRules);
  const told = hold ? holdHits(res) : res;
  sfx.spellIs(spell);
  const line = castEvent(done.hero, spell, done, { res: told, ask });
  // Asked before the line is sent: the turn may move on while it travels.
  const fight = fightRuns();
  const written = await logAfter(line.type, line.payload, { characterId: line.characterId,
    ...(res ? { summary: `${describe(line.type, line.payload)}: ${told.line}` } : {}) });
  for (const ev of done.events) await logAfter(ev.type, ev.payload);
  if (res) {
    // Each ray that may hit holds its damage back. A natural 1 is not among the hits.
    let at = -1;
    for (const one of res.rolls) {
      const waits = hold && one.d20 && !one.d20.isFumble;
      if (waits) at += 1;
      screen.rolled(waits ? { ...one, hold: { parts: res.hits[at].parts, written, at } } : one);
    }
    for (const ev of hold ? holdBlow(res.events) : res.events) await logAfter(ev.type, ev.payload);
    await screen.tell({ events: [], told: res.told });
  }
  const said = how.ritual ? `${spell.name} cast as a Ritual, ${done.minutes} minutes`
    : `${spell.name} cast${level ? ` at level ${level}` : ''}`;
  // The number stands in what the DM is asked, when anything is.
  const many = !ask && targets ? `, ${castWords(null, targets)}` : '';
  toast([`${said}${many}`, dmWords(ask, written, fight)].filter(Boolean).join('. '), ask && !written ? 'warn' : 'ok');
  if (!numbers && !spell.custom) toast('The app could not load what this spell rolls. Roll it by hand from its text.', 'warn');
  // Said, not refused: the table may have trained them some way we cannot read.
  if (was.condition.idle.length) toast(`${was.condition.idle[0]}: by the rules you can take no action`, 'warn');
  if (was.hampered.length) toast('By the rules nobody casts in armour they are not trained in', 'warn');
  // After the dice: an attack made from hiding has its advantage.
  const seen = spokenOrAimed(spell, plan);
  if (seen) comeOut(seen).catch(() => {});
  screen.draw();
  return { ...done, rolled: res, asked: Boolean(ask && written && fight) };
}

/** Who asks for the save: the DM has the line, or has to be told. */
function dmWords(ask, written, fight) {
  if (!ask) return '';
  if (written) return askWords(ask, { fight });
  return `The DM was not told. ${askWords(ask, { fight: false }).replace(/^Tell the DM/, 'Say it')}`;
}

/** "Ritual, no slot, 10 minutes", for a prepared spell with the tag, or null. */
export function ritualButton(d, spell, cast) {
  if (!canRitual(d, spell)) return null;
  return el('button', { type: 'button', class: 'act small ghost cast-ritual', onClick: () => cast(spell, { ritual: true }) },
    'Ritual ', el('small', {}, `no slot, ${ritualMinutes(spell)} minutes`));
}

/** What a second casting time in the book asks for, when the app casts the first. */
export function otherTime(spell) {
  const other = /\bor (\d+ (?:minute|hour)s?)\b/.exec(spell.castingTime || '');
  return other && !needsFocus(spell) ? `Cast from here in its first way. Its ${other[1]} need Concentration all the while.` : null;
}

/* ------------------------------------------------------------------ */
/* Font of Magic                                                       */
/* ------------------------------------------------------------------ */

const points = (n) => (n === 1 ? '1 point' : `${n} points`);

/** One exchange as its button says it, with why when it cannot be had. */
function offerWords(o, d) {
  const pool = d.resources.find((r) => r.name === 'Sorcery Points');
  const why = {
    'no points': 'you have no Sorcery Points',
    'no slot': 'none left',
    full: 'your points are full',
    level: `from sorcerer level ${MADE[o.level]?.min}`,
    points: `you have ${pool?.current ?? 0}`,
  }[o.reason];
  const what = toPoints(o)
    ? `Level ${o.level}${o.pact ? ' pact' : ''} slot into ${o.ok ? points(o.gained) : 'points'}${
      o.lost ? ` (${o.lost} ${o.lost === 1 ? 'is' : 'are'} lost: ${pool?.max} is your most)` : ''}`
    : `Make a level ${o.level} slot: ${points(o.cost ?? MADE[o.level]?.cost)}, a Bonus Action`;
  return o.ok ? what : `${what}. Not now: ${why}`;
}
const toPoints = (o) => o.do === 'to points';

/**
 * The button under the Sorcery Points. One sheet, one exchange, worked out
 * again on the hero as they are when it is saved.
 */
export function fontButton(d, draw) {
  if (!d.resources.some((r) => r.name === 'Sorcery Points')) return null;
  return el('button', { type: 'button', class: 'act ghost font-of-magic', onClick: () => {
    if (!secondTap('font')) oneAtATime('font', () => exchange(draw)).finally(() => newTap('font'));
  } }, 'Font of Magic');
}

async function exchange(draw) {
  const { character, derived: d } = getState();
  const offers = fontOffers(character, d);
  const pick = await askSheet('Font of Magic', (done) => [
    el('p', { class: 'fine' }, 'A slot you make is gone after a Long Rest.'),
    ...offers.map((o) => el('button', { type: 'button', class: 'act sheet-act', disabled: !o.ok,
      onClick: () => done(o) }, offerWords(o, d))),
  ], 'Not now');
  if (!pick) return;
  let did;
  const saved = await saveWorked((c, now) => {
    const out = toPoints(pick) ? pointsFromSlot(c, now, pick.level, { pact: pick.pact })
      : slotFromPoints(c, now, pick.level);
    if (!out.ok) throw new Error(`${offerWords({ ...pick, ...out }, now)}`);
    did = { ...pick, ...out };
    Object.assign(c, out.hero);
  });
  if (!saved) return;
  const ev = fontEvent(saved, did);
  await logAfter(ev.type, ev.payload, { characterId: ev.characterId });
  toast(describe(ev.type, ev.payload), 'ok');
  draw();
}
