/**
 * Combat mode - full encounter tracker.
 *
 * Tracks the whole initiative order (PCs, allies, enemies), not just your turn.
 * Concentration prompts automatically on damage, death saves are tracked, and
 * homebrew triggers fire here - an attack whose d20 shows one of their numbers
 * runs the ingested Fool's Fortune table without anyone remembering to.
 *
 * A hero's row is a window on the hero as saved, never a copy. It used to be
 * a copy, and the first hit in here undid whatever had happened on Play.
 */

import { damageStep } from '../../ui/damage-step.js';
import { hitFirst, holdBlow } from '../../core/twostep.js';
import { tiltWords } from '../../core/tilts.js';
import { getState, setState, sources, el, inWords, sign, toast } from '../../core/store.js';
import { bringing } from '../../core/given.js';
import { changeRecord, compendium } from '../../core/db.js';
import { log, logAfter } from '../../core/events.js';
import { fmt, rollOwn } from '../../core/dice.js';
import { laidOn } from '../../core/laid.js';
import {
  applyDamage, conditionEnds, deathSave, oweSave, setExhaustion, DAMAGE_TYPES,
} from '../../core/engine.js';
import { asHolder, fromHolder } from '../../core/combatant.js';
import * as acts from '../../core/heroacts.js';
import { derive } from '../../core/derive.js';
import { CONDITIONS, isExhaustion } from '../../core/rules2024.js';
import { saveCharacter, saveWorked } from '../../app.js';
import { actionSheet, sheetPrompt } from '../../ui/kit.js';
import { cardModel, pushRollCard } from '../../ui/components/rollcard.js';
import { damageKind } from '../../ui/ribbon.js';
import { critTick } from '../../ui/crit-tick.js';
import { byFace, settingsOf } from '../../core/tablerules.js';
import { byHand, rowNote, saveAfterAll } from './focus.js';
import { armed, takeRollMode, rollModeBar } from '../sheet/rollmode.js';
import { addedDice, deathAfterAll, extrasBar, offerDice, smiteAfter, stand, swing } from '../sheet/extras.js';
import { classOf, crest } from '../../ui/classes.js';

export const title = 'Combat';

let container = null;
let monsters = null;

export async function render(root) {
  container = root;
  draw();
}

const enc = () => getState().encounter;

let fx = null;      // ui/components/effects.js, for the first who needs it
const needEffects = () => import('../../ui/components/effects.js').then(async (m) => { await m.ready(); fx = m; return m; });
const effectsOf = (c) => (c.hero ? c.hero.effects : enc()?.effects?.[c.id]) || [];
/** What lies on a row that has no sheet, as laidOn() reads it. */
const laidHere = (c) => ({ effects: effectsOf(c), conditions: c.conditions });
/** A d20 test of somebody in this fight, and what they may still add to it. */
function offerFor(c, model, roll) {
  if (c.derived?.offers?.length && roll.settle !== null) offerDice(pushRollCard(model), roll, draw, { character: c.hero, derived: c.derived });
}

/** With no table open this screen is the clock of its own fight. */
let clocked = false;   // the server was told of it, so its end is told too
function runClock() {
  const some = Object.keys(enc()?.effects || {}).length || (getState().characters || []).some((c) => c.effects?.length || c.concentrationId);
  if (!some && !clocked) return;
  if (some && !fx) needEffects().then(() => draw(), () => {});
  import('../../core/hand.js').then(async (m) => {
    const before = JSON.stringify(enc()?.effects);
    const { fight, keep } = m.combatRows();
    clocked = fight.started;
    if ((await m.tick('combat', fight, keep) || JSON.stringify(enc()?.effects) !== before)
      && container?.dataset.rendered === 'combat') draw();
  }).catch((err) => toast(String(err.message || err), 'bad'));
}

async function giveEffect(to = []) {
  try {
    const m = await needEffects();
    await m.dmGive({ to, rows: m.combatRows(), async prepare(by, spell) {
      // It ends with the giver's concentration, so the giver has to have one.
      const c = enc()?.combatants.find((x) => x.id === by);
      if (c && !heroOf(c) && c.concentrating !== spell) await changeHeld(c, byHand(spell));
    } });
  } catch (err) { toast(String(err.message || err), 'bad'); }
  draw();
}

/** The hero a row stands for, as saved, or null for everybody else. */
function heroOf(c) {
  const { characters, character } = getState();
  return (c.characterId
    && [character, ...(characters || [])].find((x) => x?.id === c.characterId)) || null;
}

/** A row as it is right now: a hero's numbers come from their record. */
function now(c) {
  const hero = heroOf(c);
  if (!hero) {
    if (!fx) return c;
    fx.rowHp(c, enc()?.effects?.[c.id]);
    const { ac, conditions, resistances, immunities } = fx.counted(c, enc()?.effects?.[c.id]);
    const own = (name) => (c.conditions || []).find((x) => (x.name || x) === name);
    return { ...c, ac, resistances, immunities, conditions: conditions.map((name) => own(name) || { name, rounds: null }) };
  }
  const d = derive(hero, sources());
  const left = (name) => (c.conditions || []).find((x) => x.name === name)?.rounds;
  return { ...c, hero, derived: d, name: d.name || c.name, ac: d.ac,
    hp: d.hp.current, hpMax: d.hp.max, temp: d.hp.temp, ...fromHolder({ ...hero, concentration: d.concentration }),
    resistances: d.resistances, immunities: d.immunities,
    conditions: [...d.conditions.map((name) => ({ name, rounds: left(name) ?? null })),
      ...(d.exhaustion ? [{ name: `Exhaustion ${d.exhaustion}`, rounds: null }] : [])] };
}

/**
 * Change a hero's record from their row. `edit` gets the hero as they are when
 * the save's turn comes. False when it was refused, and the reason is on
 * screen by then. This page may be behind: another window hit them, and a heal
 * changes nothing on a hero who still stands here at full. So it always asks.
 */
const SURE = { sure: ['hp', 'conditions', 'deathSaves'] };

async function changeHero(c, edit) {
  const { character } = getState();
  if (character?.id === c.characterId) {
    return saveCharacter(edit, SURE).then(Boolean, (err) => { if (err.told) return false; throw err; });
  }
  try {
    const next = await changeRecord('characters', heroOf(c), edit, SURE);
    setState({ characters: (getState().characters || []).map((x) => (x.id === next.id ? next : x)) });
    return true;
  } catch (err) {
    toast(String(err.message || err), 'bad');
    return false;
  }
}

/**
 * Change what somebody in the list concentrates on. Resolves to what `work`
 * did, or null when it was refused. A hero's lines go to the Story.
 */
async function changeHeld(c, work) {
  let out;
  if (heroOf(c)) {
    if (!await changeHero(c, (hero) => { out = work(hero); return out.hero; })) return null;
    for (const ev of out.events) await logAfter(ev.type, ev.payload, { characterId: c.characterId });
    return out;
  }
  const row = enc()?.combatants.find((x) => x.id === c.id);
  if (!row) return null;
  out = work(asHolder(row));
  Object.assign(row, fromHolder(out.hero));
  setState({ encounter: { ...enc() } });
  return out;
}

/** The held spell of one of them, with the saves that are due. */
function heldNote(c) {
  if (!c.concentrating && !c.concentrationLast) return null;
  const yours = c.characterId && c.characterId === getState().characterId;
  return rowNote(c, c.derived, { laid: laidHere(c), change: (work) => changeHeld(c, work),
    mode: () => (yours ? { advantage: armed() === 'adv', disadvantage: armed() === 'dis' } : {}) }, (out) => {
    if (yours && out?.rolled && out.counted) takeRollMode();
    if (out?.rolled && out.kept === false) {
      const label = `${c.name}: save to keep ${out.spell}`;
      offerFor(c, cardModel({ label, roll: out.rolled, extra: `DC ${out.dc}`, kind: 'save', byFace: byFace(getState().tableRules, 'save') }),
        { kind: 'save', label, total: out.rolled.total, settle: saveAfterAll(out, (work) => changeHeld(c, work)) });
    }
    draw();
  });
}

function newEncounter() {
  return {
    id: `enc-${Date.now().toString(36)}`,
    name: 'Encounter',
    round: 0,
    turn: 0,
    started: false,
    combatants: [],
  };
}

function draw() {
  container.innerHTML = '';
  container.append(controlPanel());
  if (enc()?.combatants.length) container.append(trackerPanel());
  container.append(addPanel());
  const { derived } = getState();
  if (derived) container.append(quickPanel(derived));
  runClock();
}

/* ------------------------------------------------------------------ */

function controlPanel() {
  const e = enc();
  const active = e?.started ? e.combatants[e.turn] : null;
  const panel = el('div', { class: 'panel rivets accent fight-top' });
  const words = el('div', { class: 'fight-now' },
    el('span', { class: 'lvl accent' }, e?.started ? `Round ${e.round}` : 'Encounter'),
    el('h3', {}, active ? `${active.name} to act`
      : e ? 'Who is in this fight?' : 'No encounter running'));
  if (active && e.combatants.length > 1) {
    const next = e.combatants[(e.turn + 1) % e.combatants.length];
    words.append(el('p', { class: 'fight-next' }, `Then ${next.name}`));
  }
  panel.append(words);

  const row = el('div', { class: 'btnrow' });
  if (!e) {
    row.append(el('button', {
      class: 'act', onClick: () => { setState({ encounter: newEncounter() }); draw(); },
    }, 'New encounter'));
  } else {
    if (!e.started) {
      row.append(el('button', {
        class: 'act', disabled: !e.combatants.length, onClick: startEncounter,
      }, 'Roll initiative & start'));
    } else {
      row.append(el('button', { class: 'act', onClick: nextTurn }, 'Next turn'));
    }
    row.append(el('button', { class: 'act ghost', onClick: endEncounter }, 'End encounter'));
  }
  panel.append(row);
  return panel;
}

async function startEncounter() {
  const e = { ...enc() };
  const rolled = [];
  for (const c of e.combatants) {
    if (c.initiative === null || c.initiative === undefined) {
      const seen = now(c);
      const d = seen.derived;
      const r = rollOwn(d ? { mod: d.initiative, advantage: d.initiativeAdvantage, disadvantage: d.initiativeDisadvantage, dice: d.initiativeDice }
        : laidOn(c.initiativeMod, laidHere(c), 'initiative', 'check', 'check:dex'));
      c.initiative = r.total;
      rolled.push([seen, r]);
    }
  }
  e.combatants.sort((a, b) => b.initiative - a.initiative);
  e.started = true;
  e.round = 1;
  e.turn = 0;
  setState({ encounter: e });
  await log('encounter_start', {
    name: e.name, combatants: e.combatants.map((c) => c.name),
  });
  toast(`Initiative: ${e.combatants.map((c) => `${c.name} ${c.initiative}`).join(', ')}`);
  draw();
  for (const [c, r] of rolled) {
    const label = `${c.name}: initiative`;
    offerFor(c, cardModel({ label, roll: r, kind: 'initiative' }), { kind: 'initiative', label, total: r.total, settle: (total) => moveUp(c.id, total) });
  }
}

/**
 * A die was added to somebody's initiative: they stand elsewhere. Once somebody
 * has acted they stay on their side of whoever acts now, or the round would
 * pass them over, or give others a second turn.
 */
function moveUp(id, total) {
  const e = { ...enc() };
  if (!e.combatants?.some((c) => c.id === id)) return true;
  const { turn } = e;
  const from = e.combatants.findIndex((c) => c.id === id);
  const others = e.combatants.filter((c) => c.id !== id);
  let [at, last] = [0, others.length];
  if (e.round > 1 || turn > 0) {
    if (from < turn) last = turn - 1; else if (from > turn) at = turn + 1; else at = last = turn;
  }
  while (at < last && others[at].initiative >= total) at += 1;
  e.combatants = [...others.slice(0, at), { ...e.combatants[from], initiative: total }, ...others.slice(at)];
  setState({ encounter: e });
  return true;
}

async function nextTurn() {
  const e = { ...enc() };
  e.turn += 1;
  if (e.turn >= e.combatants.length) { e.turn = 0; e.round += 1; }
  // Tick down timed conditions at the top of each combatant's turn.
  const active = e.combatants[e.turn];
  if (active?.conditions?.length) {
    const had = active.conditions;
    active.conditions = had
      .map((c) => (typeof c === 'string' ? { name: c, rounds: null } : c))
      .map((c) => (c.rounds ? { ...c, rounds: c.rounds - 1 } : c))
      .filter((c) => c.rounds === null || c.rounds > 0);
    const over = had.map((c) => c.name).filter((n) => !active.conditions.some((c) => c.name === n));
    if (over.length && heroOf(active)) {
      // The turn has passed already: what is done while the sheet is being saved stays done.
      setState({ encounter: e });
      draw();
      await changeHero(active, (hero) => ({ ...hero,
        conditions: (hero.conditions || []).filter((n) => !over.includes(n)) }));
      draw();
      return;
    }
  }
  setState({ encounter: e });
  draw();
}

async function endEncounter() {
  const e = enc();
  const all = e.combatants.map(now);
  const up = (side) => all.filter((c) => c.side === side && c.hp > 0).length;
  const had = (side) => e.combatants.some((c) => c.side === side);
  let outcome = 'ended';
  if (had('enemy') && !up('enemy')) outcome = 'won';
  else if (had('pc') && !up('pc')) outcome = 'lost';
  if (e.started) await log('encounter_end', {
    name: e.name, rounds: e.round, outcome, standing: up('enemy'),
    survivors: all.filter((c) => c.hp > 0).map((c) => c.name),
  });
  setState({ encounter: null });
  toast(e.started ? 'Encounter ended and logged' : 'Encounter cleared', 'ok');
  draw();
}

/* ------------------------------------------------------------------ */

/** A bar and its numbers: green, amber from half, red from a quarter. */
function life(c) {
  const left = c.hpMax ? Math.max(0, Math.min(1, c.hp / c.hpMax)) : 0;
  const bar = el('span', { class: `life-bar${left <= 0.25 ? ' is-bad' : left <= 0.5 ? ' is-warn' : ''}`,
    'aria-hidden': 'true' }, el('span', {}));
  bar.firstChild.style.width = `${(left * 100).toFixed(1)}%`;
  return el('div', { class: 'life' }, bar, el('span', { class: 'life-said' },
    el('strong', {}, `${c.hp}/${c.hpMax}`), c.temp ? ` +${c.temp}` : '',
    c.derived?.exhaustion >= 6 || c.derived?.deathSaves.failures >= 3 ? ' Dead' : c.hp <= 0 ? ' Down' : ''));
}

function trackerPanel() {
  const e = enc();
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Initiative'));
  const list = el('ol', { class: 'fighters' });

  for (const [i, row] of e.combatants.entries()) {
    const c = now(row);
    const isActive = e.started && i === e.turn;
    // A hero stands in their own colours; everybody else in the page's.
    const look = c.hero ? classOf(c.hero) : null;
    const kind = damageKind(c, `fight-kind:${c.id}`);
    const crit = critTick(c.derived, c.name, `fight-crit:${c.id}`);

    const amount = el('input', { type: 'number', value: '', placeholder: '0', 'aria-label': `Hit points for ${c.name}` });
    list.append(el('li', {
      class: `fighter class-card${isActive ? ' is-now' : ''}${c.hp <= 0 ? ' is-down' : ''}${c.side === 'pc' ? ' is-hero' : ''}`,
      ...(look ? { 'data-class': look } : {}), ...(isActive ? { 'aria-current': 'true' } : {}),
    },
    el('span', { class: 'fighter-at', title: 'Initiative' }, c.initiative ?? '-'),
    look ? crest(look, { size: 38 }) : null,
    el('div', { class: 'fighter-who' },
      el('strong', { class: 'fighter-name' }, c.name),
      isActive ? el('span', { class: 'fighter-now' }, 'Acting now') : null,
      el('span', { class: 'fighter-ac' }, `AC ${c.ac}`),
      life(c),
      c.conditions?.length || (c.hero && c.hp <= 0) ? el('div', { class: 'fighter-marks' },
        c.hero && c.hp <= 0 ? el('span', { class: 'chip warn' },
          `Death saves: ${c.derived.deathSaves.successes} made, ${c.derived.deathSaves.failures} failed`) : null,
        (c.conditions || []).map((cond) => {
          const from = bringing(effectsOf(c), cond.name || cond).map((x) => x.name);
          return el('span', { class: 'chip bad' }, `${cond.name || cond}${cond.rounds ? ` ${cond.rounds}r` : ''}${from.length ? `, from ${inWords(from)}` : ''}`);
        })) : null,
      fx && effectsOf(c).length ? el('div', { class: 'fighter-marks' }, fx.chips(effectsOf(c), fx.combatRows().fight)) : null,
      heldNote(c)),
    el('div', { class: 'fighter-hands' }, amount, kind,
      el('button', {
        class: 'act dark small', 'aria-label': `Hit ${c.name}`, onClick: () => damageCombatant(i, -Math.abs(+amount.value || 0), kind?.value || null, crit.take()),
      }, 'Hit'),
      el('button', {
        class: 'act ghost small', 'aria-label': `Heal ${c.name}`, onClick: () => damageCombatant(i, Math.abs(+amount.value || 0)),
      }, 'Heal'),
      el('button', {
        class: 'act ghost small', 'aria-label': `More for ${c.name}`, onClick: () => editCombatant(i),
      }, '...'), crit.node)));
  }
  panel.append(list);
  return panel;
}

async function damageCombatant(index, delta, damageType = null, crit = false) {
  if (!delta) return;
  const c = now(enc().combatants[index]);
  if (c.hero) {
    await strike(c, delta, damageType, crit);
    draw();
    return;
  }

  const e = { ...enc() };
  const res = applyDamage(c, delta, { name: c.name, damageType, resistances: c.resistances,
    immunities: c.immunities, vulnerabilities: c.vulnerabilities });
  // The row as it is, not as its effects make it look.
  e.combatants[index] = { ...e.combatants[index], hp: res.hp, temp: res.temp,
    // At 0 HP concentration simply ends - no save to ask for.
    ...(res.downed ? fromHolder({})
      : res.concentrationDc ? fromHolder(oweSave(asHolder(c), res.concentrationDc)) : {}) };
  setState({ encounter: e });

  if (delta < 0) {
    // An enemy losing HP is damage WE dealt; a PC losing HP is damage taken.
    const { amount } = res.events[0].payload;
    await log(c.side === 'pc' ? 'damage_taken' : 'damage_dealt', { target: c.name, amount, damageType });
    sayMitigated(c, res, damageType);
    if (res.downed) {
      if (c.side === 'pc') await log('downed', { name: c.name });
      else await log('kill', { target: c.name });
    }
    sayHurt(c, res);
  } else {
    await log('healed', { target: c.name, amount: delta });
  }
  draw();
}

/** A blow or a healing on a saved hero, by the one rule every screen uses. */
async function strike(c, delta, damageType, crit = false) {
  const { strikeHero, failedWords } = await import('../dm/runner.js');
  let res = null;
  const saved = await changeHero(c, (hero) => {
    const out = strikeHero(hero, sources(), delta, damageType, null, { crit });
    res = out.res;
    return out.hero;
  });
  if (!saved) return;
  for (const ev of res.events) await log(ev.type, ev.payload, { characterId: c.characterId });
  sayMitigated(c, res, damageType);
  sayHurt(c, res, failedWords);
}

function sayMitigated(c, res, damageType) {
  const took = res.events.find((ev) => ev.type === 'damage_taken')?.payload;
  if (took?.mitigation) {
    toast(`${c.name}, ${took.mitigation.replace('+', ' and ')} to ${damageType}: ${took.amount} of ${took.raw} lands`, 'ok');
  }
}

function sayHurt(c, res, failedWords) {
  if (res.killed) toast(res.killed, 'bad');
  else if (res.downed) toast(`${c.name} is down`, c.side === 'pc' ? 'bad' : 'ok');
  else if (res.failedSave) toast(`${c.name} was hit while down: ${failedWords(res)}`, 'bad');
  else if (res.concentrationDc) {
    toast(`${c.name} must make a DC ${res.concentrationDc} Constitution save `
      + `or lose ${c.concentrating}`, 'warn');
  }
}

async function editCombatant(index) {
  const e = { ...enc() };
  const c = e.combatants[index];
  const seen = now(c);
  // Was a numbered window.prompt menu - untappable on a phone and
  // invisible to the UI tests. The action sheet is both.
  const edge = seen.hero ? acts.deathEdge(seen.derived) : {};
  const tilt = Boolean(edge.advantage) === Boolean(edge.disadvantage) ? '' : edge.advantage ? 'advantage' : 'disadvantage';
  const choice = await actionSheet({
    title: seen.name,
    actions: [
      { id: 'effect', label: 'Give an effect' },
      ...(fx ? effectsOf(seen).filter((x) => !x.over).flatMap((x) => [...(x.one ? [{ id: `use:${x.id}`, label: `Use ${x.name}` }] : []),
        { id: `off:${x.id}`, label: `Take off ${x.name}` }]) : []),
      { id: 'condition', label: 'Add condition' },
      { id: 'clear', label: 'Clear conditions' },
      { id: 'conc', label: 'Set concentration' },
      { id: 'death', label: `Death save${tilt ? `, with ${tilt}` : ''}` },
      ...['advantage', 'disadvantage'].filter((m) => m !== tilt)
        .map((m) => ({ id: `death:${m}`, label: `Death save: give it ${m}` })),
      { id: 'remove', label: 'Remove from encounter' },
    ],
  });
  if (!choice) return;
  const on = seen.hero ? { hero: c.characterId } : { row: c.id };
  if (choice.startsWith('off:') || choice.startsWith('use:')) {
    const e = effectsOf(seen).find((x) => x.id === choice.slice(4));
    if (choice.startsWith('off:')) await fx.takeOff(on, e.id, fx.combatRows()); else await fx.useOne(on, e, { rows: fx.combatRows() });
    draw();
    return;
  }
  if (choice === 'effect') { await giveEffect([on]); return; }
  if (choice === 'condition') {
    const name = await actionSheet({
      title: 'Condition',
      // A creature's exhaustion has no level here; a hero's goes up by one.
      actions: CONDITIONS.map((n) => ({ id: n, label: n })),
    });
    if (!name) return;
    if (seen.hero && isExhaustion(name)) {
      let ended;
      if (await changeHero(c, (hero) => {
        ended = conditionEnds(setExhaustion(hero, derive(hero, sources()).exhaustion + 1), name);
        return ended.hero;
      })) {
        await log('condition_gained', { target: seen.name, condition: name }, { characterId: c.characterId });
        for (const ev of ended.events) await logAfter(ev.type, ev.payload, { characterId: c.characterId });
      }
      draw();
      return;
    }
    const roundsStr = await sheetPrompt({
      title: name, type: 'number',
      label: 'Lasts how many rounds? (blank = until removed)',
    });
    if (roundsStr === null) return;
    const rounds = parseInt(roundsStr, 10);
    const over = await changeHeld(c, (who) => conditionEnds(seen.hero ? { ...who,
      conditions: [...(who.conditions || []).filter((x) => x !== name), name] } : who, name));
    if (!over) return;
    c.conditions = [...(c.conditions || []).filter((x) => x.name !== name),
      { name, rounds: Number.isFinite(rounds) ? rounds : null }];
    log('condition_gained', { target: c.name, condition: name });
  } else if (choice === 'clear') {
    if (seen.hero && !await changeHero(c, (hero) => ({ ...hero,
      conditions: (hero.conditions || []).filter(isExhaustion) }))) return;
    c.conditions = [];
    setState({ encounter: e });
    // What an effect brings goes with the effect, and that is their choice.
    for (const name of new Set(seen.conditions.map((x) => x.name || x).filter((x) => bringing(effectsOf(seen), x).length))) {
      await fx.takeOffWith(name, on, effectsOf(now(c)), fx.combatRows()); // eslint-disable-line no-await-in-loop
    }
    draw();
    return;
  } else if (choice === 'conc') {
    const what = await sheetPrompt({
      title: 'Concentration',
      label: 'Concentrating on what? (blank to clear)',
      value: seen.concentrating || '',
    });
    if (what === null) return;
    await changeHeld(c, byHand(what));
  } else if (choice.startsWith('death')) {
    const mode = { [choice.split(':')[1]]: true };
    const own = seen.hero ? null : laidOn(0, laidHere(c), 'save', 'death');
    const rule = settingsOf(getState().tableRules, 'dying');
    const res = seen.hero ? acts.rollDeathSave(seen.derived, undefined, mode, rule)
      : deathSave(undefined, { ...own, dc: rule?.dc ?? 10, advantage: own.advantage || mode.advantage, disadvantage: own.disadvantage || mode.disadvantage });
    if (seen.hero) {
      let counted = false;
      const saved = await changeHero(c, (hero) => {
        const out = acts.takeDeathSave(hero, res);
        counted = out.counted;
        return out.hero;
      });
      if (!saved) return;
      if (!counted) { toast(`${seen.name} is up: there is nothing to save from`, 'ok'); return; }
    }
    for (const ev of res.events) {
      await log(ev.type, { ...ev.payload, name: seen.name },
        c.characterId ? { characterId: c.characterId } : {});
    }
    toast(`${seen.name} death save: ${res.roll.total} - ${res.outcome}`,
      res.successes || res.outcome === 'revive' ? 'ok' : 'bad');
    const label = `${seen.name}: death save`;
    offerFor(seen, cardModel({ label, roll: res.roll, kind: 'death' }), { kind: 'save', label, total: res.roll.total,
      settle: deathAfterAll(res, (edit) => changeHero(c, edit), { characterId: c.characterId }) });
  } else if (choice === 'remove') {
    e.combatants.splice(index, 1);
    if (e.turn >= e.combatants.length) e.turn = 0;
  }
  setState({ encounter: e });
  draw();
}

/* ------------------------------------------------------------------ */

function addPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Add combatants'));

  const row = el('div', { class: 'btnrow' });
  const { character, derived } = getState();
  if (derived) {
    row.append(el('button', {
      class: 'act', onClick: () => addCombatant({
        name: character.name, side: 'pc', ac: derived.ac,
        // Only for the day the record is gone; until then the row reads it.
        hp: derived.hp.current, hpMax: derived.hp.max, temp: derived.hp.temp,
        initiativeMod: derived.initiative, characterId: character.id,
      }),
    }, `Add ${character.name}`));
  }
  row.append(el('button', { class: 'act ghost', onClick: addCustom }, 'Custom combatant'));
  row.append(el('button', { class: 'act ghost', onClick: addFromMonsters }, 'From SRD monsters'));
  panel.append(row);

  const search = el('input', {
    type: 'text', placeholder: 'Search 330 SRD monsters, then press Enter',
    'aria-label': 'Search monsters', class: 'gap-above',
  });
  search.addEventListener('keydown', async (ev) => {
    if (ev.key !== 'Enter') return;
    monsters = monsters || await compendium('monsters');
    const q = search.value.trim().toLowerCase();
    const hits = monsters.filter((m) => m.name.toLowerCase().includes(q)).slice(0, 8);
    if (!hits.length) return toast('No monster matched', 'bad');
    const list = el('div', { class: 'btnrow' });
    for (const m of hits) {
      list.append(el('button', {
        class: 'act ghost small',
        onClick: () => addCombatant({
          name: m.name, side: 'enemy', ac: m.ac || 10,
          hp: m.hp || 10, hpMax: m.hp || 10,
          initiativeMod: m.initiative ?? (m.abilities?.dex?.mod || 0),
          conSave: m.abilities?.con?.save ?? m.abilities?.con?.mod ?? null,
          monsterId: m.id,
          resistances: types(m.resistances), immunities: types(m.immunities),
          vulnerabilities: types(m.vulnerabilities),
        }),
      }, m.name, el('small', { class: 'hit-facts' }, ` CR ${m.crText || m.cr}, AC ${m.ac}, ${m.hp} HP`)));
    }
    const old = panel.querySelector('.hits');
    if (old) old.remove();
    list.className = 'btnrow hits gap-above';
    panel.append(list);
  });
  panel.append(search);
  return panel;
}

/** The damage types in a stat block's line, which can name conditions too. */
const types = (line) => String(line || '').toLowerCase().split(/[,;]/).map((x) => x.trim())
  .filter((x) => DAMAGE_TYPES.includes(x));

async function addFromMonsters() {
  monsters = monsters || await compendium('monsters');
  toast(`${monsters.length} SRD monsters loaded - search below`);
}

function addCustom() {
  const name = prompt('Name?', 'Bandit');
  if (!name) return;
  const hp = parseInt(prompt('Hit points?', '11'), 10) || 1;
  const ac = parseInt(prompt('AC?', '12'), 10) || 10;
  addCombatant({ name, side: 'enemy', ac, hp, hpMax: hp, initiativeMod: 0 });
}

function addCombatant(spec) {
  const e = enc() || newEncounter();
  e.combatants = [...e.combatants, {
    id: `c-${Date.now().toString(36)}-${e.combatants.length}`,
    initiative: null, conditions: [], concentrating: null, temp: 0, ...spec,
  }];
  setState({ encounter: { ...e } });
  draw();
}

/* ------------------------------------------------------------------ */

/** Your character's own options, rolled from inside combat so they log. */
function quickPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Your turn'));
  panel.append(el('h3', {}, d.name));
  for (const { name, text } of d.condition.lines) panel.append(el('p', { class: 'fine' }, el('strong', {}, `${name}: `), text));

  panel.append(rollModeBar());
  const extras = extrasBar(d, draw);
  if (extras) panel.append(extras);
  const atk = el('div', { class: 'btnrow' });
  for (const a of d.attacks) {
    atk.append(el('button', {
      class: 'act ghost small', onClick: () => rollAttack(a, d),
    }, `${a.name} ${sign(a.attackBonus)}${addedDice(a, d)}`));
  }
  panel.append(atk);

  if (d.actions.length) {
    panel.append(el('div', { class: 'eyebrow act-head' },
      'Feature actions'));
    const row = el('div', { class: 'btnrow' });
    for (const a of d.actions) {
      const label = `${a.name}${a.cost ? ` (${a.cost.amount} ${a.cost.resource})` : ''}`;
      row.append(el('button', {
        class: 'act ghost small', title: (a.card ? acts.cardSays(a, d).join(' \u00b7 ') : acts.actionSays(a)) || a.text || '',
        onClick: () => useAction(a),
      }, label));
    }
    panel.append(row);
  }

  if (d.toggles.length) {
    panel.append(el('div', { class: 'eyebrow act-head' }, 'Stances'));
    for (const t of d.toggles) {
      const active = d.toggleState[t.key] ?? t.default;
      panel.append(el('div', { class: 'stance' }, el('h4', {}, t.name),
        el('div', { class: 'joined', role: 'group', 'aria-label': t.name },
          (t.options || []).map((o) => el('button', {
            type: 'button', 'aria-pressed': String(active === o.key),
            disabled: Boolean(t.blocked) && active !== o.key,
            onClick: async () => {
              if (await stand(t.key, o.key)) toast(`${t.name}: ${o.label}`);
              draw();
            },
          }, o.label))),
        t.blocked || acts.stanceSays(t) ? el('small', {}, t.blocked || acts.stanceSays(t)) : null));
    }
  }

  if (d.rollTables.length) {
    panel.append(el('div', { class: 'eyebrow act-head' },
      'Homebrew tables'));
    const tabs = el('div', { class: 'btnrow' });
    for (const t of d.rollTables) {
      tabs.append(el('button', {
        class: 'act ghost small', onClick: () => tell(acts.rollTable(t)),
      }, `Roll ${t.name} (${t.die})`));
    }
    panel.append(tabs);
  }
  return panel;
}

/** Log what an act did, and say it. */
async function tell({ events, told }) {
  for (const ev of events) await logAfter(ev.type, ev.payload);
  for (const t of told) toast(t.text, t.tone);
}

async function rollAttack(a, d) {
  const res = await swing(a, d);
  if (!res) return;
  if (hitFirst(getState().tableRules) && !res.fumble) {
    const label = `${a.name} to hit`;
    const card = pushRollCard(cardModel({ label, roll: res.roll, kind: 'attack', why: [res.flank ? `Flanking: ${res.flank.words}` : '', ...(res.ticks?.said || []), ...tiltWords(a.tilt)].filter(Boolean).join(' \u00b7 ') }));
    offerDice(card, { kind: 'attack', label, total: res.roll.total }, draw);
    let written = null;
    for (const ev of holdBlow(res.events)) { const line = await logAfter(ev.type, ev.payload); if (ev.type === 'attack') written = line; }
    damageStep(card, { what: a.name, parts: res.damageParts, written, crit: res.crit, hero: getState().characterId, after: smiteAfter(a, d, res.crit) });
    for (const t of res.told) toast(t.text, t.tone);
    if (res.usedUp) draw();
    return;
  }
  toast(`${a.name}: ${fmt(res.roll)} to hit · ${acts.harmWords(res)}`
    + `${res.crit ? ' (CRIT)' : ''}${res.flank ? ` · Flanking: ${res.flank.words}` : ''}${(res.ticks?.said || []).map((x) => ` · ${x}`).join('')}${tiltWords(a.tilt).map((x) => ` · ${x}`).join('')}`, res.crit ? 'ok' : 'info');
  if (d.offers.length) {
    const label = `${a.name} to hit`;
    offerDice(pushRollCard(cardModel({ label, roll: res.roll, extra: acts.harmWords(res) })), { kind: 'attack', label, total: res.roll.total }, draw);
  }
  await tell(res);
  if (res.usedUp) draw();
}

async function useAction(a) {
  let res;
  const saved = await saveWorked((c, d) => {
    res = acts.useAction(a, c, d);
    if (res.error) throw new Error(res.error);
    Object.assign(c, res.patch);
  }, a.mends || a.card?.rolls.some((r) => r.mine && ['heal', 'temp'].includes(r.to)) ? { sure: ['hp'] } : undefined);
  if (!saved) return;
  await tell(res);
  draw();
}
