/**
 * What is on somebody, and who gives it: "Effects" on Play and in both fights,
 * the question who gets a spell that was just cast, the DM's own sheet, and
 * the word on the bearer's phone. Fetched with the first effect.
 */

import { el, getState, inWords, sign, sources, toast, watch } from '../../core/store.js';
import { derive } from '../../core/derive.js';
import { logAfter } from '../../core/events.js';
import { roll } from '../../core/dice.js';
import { DAMAGE_TYPES } from '../../core/engine.js';
import { CONDITIONS, slug } from '../../core/rules2024.js';
import * as session from '../../core/session.js';
import * as g from '../../core/giving.js';
import { bringing, fromWords, givenWords } from '../../core/given.js';
import { counted } from '../../core/laid.js';
import { combatRows, hand, newAct, readHeroes, restEnds, shownFight } from '../../core/hand.js';
import { given, giveBack, nowOver, owe } from '../../core/owed.js';
import { db } from '../../core/db.js';
import { activeCampaign, changeCampaign } from '../../core/campaign.js';
import { saveWorked } from '../../app.js';
import { askSheet, holdFocus, keepFocus, loadSheet } from '../kit.js';
import { safeRollPayload } from './dicerail.js';
import { cardModel, pushRollCard } from './rollcard.js';

/** The list and the looks, before anything here is drawn. */
export const ready = () => Promise.all([g.catalogue().then((all) => { list = all; }),
  loadSheet(new URL('./effects.css', import.meta.url).href).catch(() => {})]);
let list = {};

/* ---------- words ---------- */

const some = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const lasting = (m) => (m % 1440 === 0 && m > 1440 ? some(m / 1440, 'day') : m % 60 === 0 ? some(m / 60, 'hour') : some(m, 'minute'));

/** "7 rounds left" in the fight it is counted in, and plain time outside one. */
export function timeLeft(e, fight) {
  const { time = {}, ends } = e;
  if (ends && g.running(fight) && fight.fightId === ends.fight) {
    if (time.turn) {
      const who = fight.combatants.find((c) => c.id === ends.of)?.name;
      return `until the ${ends.when} of ${who ? `${who}'s` : 'that'} turn`;
    }
    const n = g.roundsLeft(fight, ends);
    return n > 100 ? lasting(Math.round(n / 10)) : `${some(n, 'round')} left`;
  }
  if (e.left) return `${some(e.left, 'round')} left`;
  if (time.rounds) return time.rounds % 10 === 0 ? lasting(time.rounds / 10) : some(time.rounds, 'round');
  if (time.minutes) return lasting(time.minutes);
  if (time.turn) return time.wait > 0 ? `for ${lasting(time.wait)}` : 'about one round';
  if (time.rest) return `until a ${time.rest} rest`;
  return 'until it is taken off';
}

const plain = (on) => (on === 'D20 Tests' ? 'every d20 roll' : on);
const RULE_WORDS = {
  ac_bonus: (r) => `${sign(r.value)} AC`, ac_floor: (r) => `AC at least ${r.value}`,
  attack_bonus: (r) => `${sign(r.value)} to hit`, damage_bonus: (r) => `${sign(r.value)} damage`,
  save_bonus: (r) => `${sign(r.value)} to saves`, check_bonus: (r) => `${sign(r.value)} to checks`,
  speed_bonus: (r) => `${sign(r.value)} feet speed`,
  speed_times: (r) => ({ 0: 'no speed', 0.5: 'half speed', 2: 'double speed' }[r.value] || `speed times ${r.value}`),
  hp_max: (r) => `${sign(r.value)} maximum hit points`, hp_less: (r) => `most hit points ${r.value} lower`, temp_hp: (r) => `${r.value} temporary hit points`,
  roll_die: (r) => `${r.less ? 'subtract' : 'add'} ${r.dice} ${r.less ? 'from' : 'to'} ${plain(r.on)}`,
  advantage_rule: (r) => `${r.mode} on ${plain(r.on)}`, resistance: (r) => `resistance to ${inWords(r.types)}`,
  condition: (r) => r.condition,
};
const does = (e) => e.says || inWords((e.rules || []).map((r) => RULE_WORDS[r.type]?.(r)).filter(Boolean)) || 'Nothing the app counts';

/* ---------- sending ---------- */

/**
 * Send one act, and the same one again when nobody answered: it has a name,
 * so it happens once. {done}, or {words} when it was refused, and {lost} when
 * nobody can say: no answer came and they had enough of trying, or the server fell over it.
 */
async function sent(ask, rows) {
  ask.act = ask.act || newAct();
  for (let first = true; ; first = false) {
    try {
      // eslint-disable-next-line no-await-in-loop
      const done = await hand(ask, rows);
      // Done before it was ever sent from here: by another page, and maybe to others.
      return { done, had: first && done.again ? done.to : null };
    } catch (err) {
      // Only a request that got no answer is worth sending again (db.js marks it).
      if (err.status || err.refused || !err.why) return { words: String(err.message || err), lost: err.status >= 500 };
      // eslint-disable-next-line no-await-in-loop
      const more = await askSheet('No answer', (done) => [
        el('p', {}, 'It may not have arrived. Sent again, it still counts only once.'),
        el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(true) }, 'Try again')]);
      if (!more) return { lost: true };
    }
  }
}
/** The same, with the reason on the screen. Null when it did not happen. */
async function send(ask, rows) {
  const { done, words } = await sent(ask, rows);
  if (words) toast(words, 'bad');
  return done || null;
}

const busy = new Set();
/** One press, one act, however often a thumb bounces. */
async function once(key, fn) {
  if (busy.has(key)) return null;
  busy.add(key);
  try { return await fn(); } finally { busy.delete(key); }
}

/** Take it off, or use it up. */
const lift = (act, on, e, rows) => once(e.id, () => send({ do: act, on, effect: e.id }, rows));

/** The same by its id, for a menu. */
export const takeOff = (on, id, rows) => lift('end', on, { id }, rows);

/**
 * Somebody pressed a condition that an effect brings: say which, and offer to
 * take that off. Null when none brings it, true when one was taken off.
 */
export async function takeOffWith(condition, on, effects, rows) {
  const from = bringing(effects, condition);
  if (!from.length) return null;
  const id = await askSheet(condition, (done) => [
    el('p', {}, `${condition} comes from ${inWords(from.map((e) => `${e.name}, given by ${e.from?.name || 'somebody'}`))}. It goes when that goes.`),
    ...from.map((e) => el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(e.id) }, `Take off ${e.name}`))], 'Leave it');
  return id ? Boolean(await takeOff(on, id, rows)) : false;
}

/* ---------- who ---------- */

const fightOf = (rows, live) => rows?.fight || live || shownFight();
const isHero = (c) => c.characterId && getState().characters.some((x) => x.id === c.characterId);

/** Who can be given something: [{to, name, foe}], the giver first. */
function people(by, fight, { everybody = false } = {}) {
  const { characters = [] } = getState();
  const fighting = new Set((fight?.combatants || []).map((c) => c.characterId).filter(Boolean));
  const giver = characters.find((c) => c.id === by);
  let party;
  if (session.isOpen()) {
    const claimed = new Set((session.current()?.profiles || []).flatMap((p) => p.characterIds || []));
    party = characters.filter((c) => claimed.has(c.id) || fighting.has(c.id) || c.id === by);
  } else party = characters.filter((c) => !giver || fighting.has(c.id) || (c.campaignId || null) === (giver.campaignId || null));
  const out = party.sort((a, b) => (b.id === by) - (a.id === by) || fighting.has(b.id) - fighting.has(a.id))
    .map((c) => ({ to: { hero: c.id }, name: c.id === by && !everybody ? `${c.name || 'Unnamed'} (you)` : c.name || 'Unnamed', foe: false }));
  for (const c of fight?.combatants || []) if (!isHero(c)) out.push({ to: { row: c.id }, name: c.name, foe: c.side === 'enemy' });
  return out;
}

const amounts = (spec) => spec.dice || Array.from({ length: spec.amount[1] - spec.amount[0] + 1 }, (_, i) => spec.amount[0] + i);
const same = (a, b) => a.hero === b.hero && a.row === b.row;

/** Boxes to tick, `most` at most. `picked` is changed in place. */
function whoBoxes(all, picked, most, after = () => {}) {
  const box = el('fieldset', { class: 'give-who' }, el('legend', {}, most === 1 ? 'Who gets it?' : `Who gets it?${most < 20 ? ` Up to ${most}` : ''}`));
  const inputs = all.map((p) => {
    const input = el('input', { type: 'checkbox', checked: picked.some((t) => same(t, p.to)), onChange: () => {
      if (input.checked && most === 1) { picked.length = 0; for (const [, i] of inputs) i.checked = i === input; }
      const at = picked.findIndex((t) => same(t, p.to));
      if (input.checked && at < 0) picked.push(p.to);
      if (!input.checked && at >= 0) picked.splice(at, 1);
      limit();
      after();
    } });
    return [p, input];
  });
  const limit = () => { for (const [, i] of inputs) i.disabled = most > 1 && picked.length >= most && !i.checked; };
  for (const [p, input] of inputs) box.append(el('label', { class: 'give-one' }, input, el('span', {}, p.name)));
  limit();
  return box;
}

const field = (words, control) => el('label', { class: 'give-field' }, el('span', {}, words), control);
const picker = (options, value, onPick) => el('select', { onChange: (e) => onPick(e.target.value) },
  options.map(([v, words]) => el('option', { value: v, selected: String(v) === String(value) }, words)));

/** One of its choices. Where some are tools (Help), the skills and the tools stand apart. */
function choicePicker(choices, value, onPick) {
  if (!choices.some((c) => c.tool)) return picker(choices.map((c) => [c.key, c.label]), value, onPick);
  const group = (words, some_) => (some_.length ? el('optgroup', { label: words },
    some_.map((c) => el('option', { value: c.key, selected: c.key === value }, c.label))) : null);
  return el('select', { onChange: (e) => onPick(e.target.value) },
    group('Skills', choices.filter((c) => !c.tool)), group('Tools', choices.filter((c) => c.tool)));
}
/** What is asked over them. */
const whichWords = (spec) => (!spec.bySkill ? 'Which one?' : !spec.choices.some((c) => c.tool) ? 'With which skill?'
  : spec.choices.every((c) => c.tool) ? 'With which tool?' : 'With which skill or tool?');

/** The effect a spell, or a feature of one of the giver's classes, lays on somebody, or null. */
export const givenBy = (what, giver) => Object.entries(list).find(([, s]) => !s.hidden
  && (what.spell ? s.spell === what.spell : s.feature === what.feature
    && (giver.classes || []).some((c) => c.class === s.class)))?.[0] || null;

/** Who may get this from this giver: [{to, name, foe}]. A bad one is for foes. */
const takers = (spec, giver, fight) => people(giver.id, fight).filter((p) => (spec.harm ? !p.to.hero
  : (spec.any || !p.foe) && !(spec.others && p.to.hero === giver.id)));
const nobodyHere = (spec) => (spec.harm ? `${spec.name} can be given in a fight.` : `Nobody else is here to get ${spec.name}.`);

/* ---------- hit points ---------- */

/** Beyond healing: three death saves failed. */
const isDead = (hero) => Number(hero.hp?.current) <= 0 && Number(hero.deathSaves?.failures) >= 3;

/**
 * Who gets the hit points: { to, amount }, or 'off', or 'nobody' when it is for
 * somebody the app does not know. `most` is how many it reaches. With `left`,
 * what a pool still has, the healer says how much of it.
 */
export const healWho = (by, name, { most = 1, left = null, live = null, says = null, alone = 'Cast it for nobody here' } = {}) => once(`heal:${name}`, async () => {
  const { characters = [] } = getState();
  const all = people(by, fightOf(null, live)).filter((p) => !p.foe && (p.to.hero || session.isOpen())).flatMap((p) => {
    const hero = p.to.hero && characters.find((c) => c.id === p.to.hero);
    if (!hero) return [p];
    if (isDead(hero)) return [];
    const { hp } = derive(hero, sources());
    return [{ to: p.to, name: `${p.name}, ${hp.current} of ${hp.max}` }];
  });
  const picked = [];
  let amount = left && 1;
  const said = await askSheet(name, (done) => {
    const go = el('button', { type: 'button', class: 'act sheet-act', disabled: true, onClick: () => done('give') }, 'Heal');
    return [says ? el('p', { class: 'fine' }, says) : null,
      left ? field(`How many of the ${left}?`, el('input', { type: 'number', min: 1, max: left, value: 1, inputmode: 'numeric',
        onInput: (e) => { amount = Math.max(1, Math.min(left, Math.trunc(Number(e.target.value)) || 1)); } })) : null,
      whoBoxes(all, picked, most, () => { go.disabled = !picked.length; }), go,
      alone ? el('button', { type: 'button', class: 'act ghost sheet-act', onClick: () => done('nobody') }, alone) : null].filter(Boolean);
  });
  return said === 'give' ? { to: picked, amount } : said || 'off';
}).then((said) => said ?? 'off');

/**
 * Heal them: { by, to, amount, name }. It is paid for, so when it does not
 * arrive the player is told what to say. True when it did.
 */
export async function heal(ask) {
  // Only the browser has the rules for a hero's maximum: whoever they are picked by, it goes along.
  const { characters = [] } = getState();
  const to = ask.to.map((t) => {
    const hero = characters.find((c) => c.id === t.hero);
    return hero ? { hero: hero.id, max: derive(hero, sources()).hp.max } : t;
  });
  const out = await sent({ ...ask, to, do: 'heal' }, null);
  if (out.done) {
    const got = out.done.healed || [];
    toast(got.map((x) => (x.amount ? `${x.name} regains ${some(x.amount, 'hit point')}` : `${x.name} had no need of it`)).join('. ') || 'Healed already', 'ok');
    return true;
  }
  toast(`${out.words ? `${out.words.replace(/\.?$/, '.')} ` : 'Nobody knows if it arrived. '}Tell the DM: ${some(ask.amount, 'hit point')} from ${ask.name}`, 'bad');
  return false;
}

const inHand = new Set();         // acts this page is busy with; the panel is silent about them

/**
 * What a casting or the use of a feature lays on somebody: {key, spec, all, act,
 * harm}, or null when it lays nothing, or nobody the app knows of could get it.
 * `what` is {spell | feature, act}. Whoever has one gives it back with release().
 */
export async function gift(what, giver, live = null, rows = null) {
  await ready();
  const key = givenBy(what, giver);
  if (!key) return null;
  const spec = list[key];
  const fight = fightOf(rows, live);
  const all = spec.self ? null : takers(spec, giver, fight);
  if (all && !all.length) return null;
  const act = what.act || newAct();
  inHand.add(act);
  return { key, spec, all, act, what, giver, rows, harm: Boolean(spec.harm), onFail: g.byTheSave(key, spec) };
}
/** Does it need no concentration when cast from this slot? Bestow Curse from level 5. */
export const lastsAlone = (spell, level) => Object.values(list).some((s) => s.spell === spell && s.concentration && !g.isHeld(s, level));
export { combatRows, counted, newAct, nowOver, owe };
export const release = (one) => { if (one) inHand.delete(one.act); };
/** It was paid for under another act: this one goes on as that. */
export function goOnAs(one, act) {
  release(one);
  one.act = act;
  inHand.add(act);
}

/**
 * Ask who gets it. What to send; or 'off' when it was called off, and then
 * nothing may have been spent; or 'nobody' when it is for somebody the app does
 * not know, or for nobody after all. That is only offered with `alone`. With
 * `one.leave` the DM is asked for its save and lays it on who fails: 'leave' when
 * it is left to that, and the question goes away by itself when that has happened.
 */
export const choose = (one, level, { alone = true } = {}) => once(`ask:${one.key}`, async () => {
  const { key, spec, all, act, giver, what, note } = one;
  const ask = { act, do: 'give', key, by: giver.id, to: [{ hero: giver.id }], ...(spec.level ? { level: Math.max(spec.level, level || 0) } : {}) };
  if (!all) {
    if (!spec.choices) return ask;
    ask.choice = await askSheet(spec.name, (done) => spec.choices.map((c) => el('button', { type: 'button', class: 'act sheet-act',
      onClick: () => done(c.key) }, c.label)));
    return ask.choice ? ask : 'off';
  }
  const most = g.mostTargets(spec, ask.level);
  const picked = all.length === 1 ? [all[0].to] : [];
  if (spec.choices) ask.choice = spec.choices[0].key;
  const own = g.byLevel(spec, giver);
  // The aura of a paladin gives their Charisma modifier, "minimum bonus of +1".
  const aura = spec.byAbility ? Math.max(1, getState().derived?.mods?.[spec.byAbility] || 0) : null;
  if (spec.amount && own === null) ask.amount = aura ?? spec.amount[0];
  const said = await askSheet(spec.name, (done) => {
    const go = el('button', { type: 'button', class: 'act sheet-act', disabled: !picked.length, onClick: () => done('give') }, 'Give it');
    const says = el('p', { class: 'fine' });
    const tell = () => { says.textContent = does(g.fromList(key, spec, { ...ask, amount: own ?? ask.amount })); };
    tell();
    if (one.leave) {
      const gone = setInterval(() => {
        if (says.isConnected && owedNow(act)) return;
        clearInterval(gone);
        if (says.isConnected) done('leave');
      }, 400);
    }
    return [says, one.leave ? el('p', { class: 'fine' }, 'The DM is asked for the save, and that puts it on whoever fails.') : null,
      one.leave ? el('button', { type: 'button', class: 'act sheet-act', onClick: () => done('leave') }, 'Leave it to the save') : null, note ? el('p', { class: 'fine' }, note) : null,
      spec.choices ? field(whichWords(spec), choicePicker(spec.choices, ask.choice, (v) => { ask.choice = v; tell(); })) : null,
      ask.amount && !aura ? field('How much?', picker(amounts(spec).map((n) => [n, n]), ask.amount, (v) => { ask.amount = +v; tell(); })) : null,
      whoBoxes(all, picked, most, () => { go.disabled = !picked.length; }), go,
      alone ? el('button', { type: 'button', class: 'act ghost sheet-act', onClick: () => done('nobody') },
        spec.harm ? 'Nobody: it missed, or they saved' : what.feature ? 'Use it for nobody here' : 'Cast it for nobody here') : null].filter(Boolean);
  });
  return said === 'give' ? { ...ask, to: picked } : said || 'off';
}).then((said) => said ?? 'off');

/** The names of who has what this act gave, as far as this page knows. */
function whoGot(act, fight) {
  const from = (effects) => effects?.some((e) => e.id?.startsWith(`${act}-`));
  return [...getState().characters.filter((c) => from(c.effects)).map((c) => c.name || 'Unnamed'),
    ...Object.entries(fight?.effects || {}).filter(([, effects]) => from(effects))
      .map(([id]) => fight.combatants?.find((c) => c.id === id)?.name || 'Somebody')];
}
/**
 * Did it arrive after all, when no answer came? Who has it now, or null. What was
 * paid for is owed until the very act that gives it, so that tells, also when it
 * was used up since. Throws when that cannot be read either.
 */
async function landed(act, live, paid) {
  await readHeroes();
  const who = whoGot(act, session.isOpen() ? await db.get('encounters', 'current') || live : shownFight());
  return who.length || (paid && !owedNow(act)) ? who : null;
}
const owedNow = (act) => getState().character?.toGive?.some((x) => x.act === act);
const already = (name, who) => toast(who.length ? `${inWords(who)} ${who.length === 1 ? 'has' : 'have'} ${name} already` : 'That was already settled', 'ok');
const unknown = (name) => toast(`Nobody knows if ${name} arrived. Look under Effects when the server answers.`, 'warn');

/** What was paid for it goes back, exactly, and the Story hears of it. */
async function undo(act, why = '') {
  let out;
  if (!await saveWorked((c) => { out = giveBack(c, act); Object.assign(c, out.hero); })) return;
  if (out.back?.took) await logAfter('journal', { text: `${out.back.name} reached nobody, so what it cost is back`, back: act });
  const said = [why.replace(/\.?$/, why && '.'), out.back?.took ? `What ${out.back.name} cost is back.` : ''].filter(Boolean).join(' ');
  if (said) toast(said, why ? 'bad' : 'ok');
}
/** It is for nobody: only now the spell before it is over. What is given is closed by the gift itself. */
async function closed(act) {
  if (!owedNow(act)) return;
  let one;
  if (!await saveWorked((c) => { one = c.toGive?.find((x) => x.act === act); Object.assign(c, given(c, act)); })) return;
  for (const ev of nowOver(one)) await logAfter(ev.type, ev.payload); // eslint-disable-line no-await-in-loop
}

/**
 * Carry out what choose() said, for what may be paid for already: it arrives,
 * or it costs nothing. True when somebody has it.
 */
export async function finish(one, said) {
  const { act, spec, rows } = one;
  if (said === 'off') { await undo(act); return false; }
  if (said === 'nobody') { await closed(act); return false; }
  const paid = owedNow(act);
  const out = await once(`give:${act}`, () => sent(said, rows));
  if (!out) return false;
  if (!out.done && out.lost) {
    try { out.done = await landed(act, null, paid); } catch {
      unknown(spec.name);
      return false;
    }
  }
  if (!out.done) { await undo(act, out.words); return false; }
  if (out.had) already(spec.name, out.had); else toast(`${spec.name} given`, 'ok');
  return true;
}

/** "Give it" once more, for what is paid for or held and nobody has. */
const giveNow = (what, hero, live, level, owed) => once(`now:${what.spell || what.feature}`, async () => {
  const one = await gift(what, hero, live);
  if (!one) return;
  try {
    const said = await choose(one, level, { alone: owed });
    if (said !== 'off') await finish(one, said);
  } finally { release(one); }
});

/**
 * Help from this hero, with a skill or a tool of theirs, to another. Anybody
 * can, so it is under no feature. "Choose one of your skill or tool
 * proficiencies": a tool is one they are proficient with, a skill likewise.
 */
export const giveHelp = (hero, d, live) => keepFocus(async () => {
  await ready();
  const tools = new Set((d.tools || []).map((t) => slug(t.name)));
  const known = list.help.choices.filter((c) => {
    if (c.tool) return tools.has(c.tool);
    const s = d.skills[c.label.toLowerCase()];
    return Boolean(s && (s.proficient || s.expertise));
  });
  const spec = { ...list.help, choices: known };
  const all = takers(spec, hero, live || shownFight()).filter((p) => p.to.hero);
  if (!known.length || !all.length) { toast(known.length ? nobodyHere(spec) : 'You can only help with a skill or tool you are proficient in', 'warn'); return; }
  const one = { key: 'help', spec, all, act: newAct(), giver: hero, what: {},
    note: `In a fight it takes your action, and is gone at the start of your next turn. Outside a fight it is there for ${lasting(spec.time.wait)}. The DM says whether you are near enough, and whether it helps.${
      known.some((c) => c.tool) ? ' Help with a tool is for a check made with that tool.' : ''}` };
  const said = await choose(one, null, { alone: false });
  if (said !== 'off') await finish(one, said);
});

/**
 * `own` as it is rolled when a Help on this hero is for that check: the Help is
 * used up first, and only then the dice fall. Without its advantage when it had
 * ended meanwhile. Null when nobody can say, and then nothing is rolled.
 */
export const withHelp = (hero, own) => once(`next:${hero}`, async () => {
  const used = [];
  for (const x of own.next) {
    // eslint-disable-next-line no-await-in-loop
    const { done, lost } = await sent({ do: 'use', on: { hero }, effect: x.id });
    if (done) used.push(x.name);
    if (lost && !used.length) { toast(`Not rolled: nobody knows if ${x.name} was used up`, 'bad'); return null; }
  }
  if (!used.length) await readHeroes();
  const up = own.tilt.up.filter((n) => used.includes(n) || !own.next.some((x) => x.name === n));
  return { ...own, next: [], tilt: { ...own.tilt, up }, advantage: up.length > 0 };
});

const MINUTE = 60000;
const timers = new Map();        // effect -> the clock that ends it
/**
 * Where no turn ends a Help, minutes do, and the bearer's own page counts them.
 * At least one from when it is first seen here: a phone's clock may be ahead.
 */
function runOut(hero) {
  for (const { id, at, time, ends, over } of hero.effects || []) {
    if (!(time?.wait > 0) || ends || over || timers.has(id)) continue;
    const gone = Math.max(0, Date.now() - Date.parse(at)) || 0;
    timers.set(id, setTimeout(async () => {
      timers.delete(id);
      const e = getState().characters.find((c) => c.id === hero.id)?.effects?.find((x) => x.id === id);
      // Not reached, or used up just now: the next redraw counts again if it is still there.
      if (e && !e.ends && !e.over) await hand({ do: 'end', on: { hero: hero.id }, effect: id }).catch(() => {});
    }, Math.max(MINUTE, time.wait * MINUTE - gone)));
  }
}

/** Before what is owed is given or taken back: another page of theirs may have done it. True when there is nothing more to do. */
async function settled(x, live) {
  let who;
  try { who = await landed(x.act, live, true); } catch { unknown(x.name); return true; }
  if (who) already(x.name, who);
  return Boolean(who);
}

/** Features that cost something else than a use of their own. */
const COSTS = { 'Stunning Strike': ['Focus Points', 1], 'Quivering Palm': ['Focus Points', 4],
  'Abjure Foes': ['Channel Divinity', 1], "Nature's Sanctuary": ['Wild Shape', 1] };
/** What one use of a feature takes: {name, n, left, of}, or null for one that costs nothing. */
export function costOf(feature, d) {
  const [name, n] = COSTS[feature] || [feature, 1];
  const r = d.resources.find((x) => x.name === name);
  return r ? { name, n, left: r.current, of: r.max } : null;
}

/** "Give it" under an opened feature that lays something on somebody else. */
export async function giveAt(at, feature, live, press) {
  await ready();
  const { character, derived } = getState();
  const key = character && givenBy({ feature }, character);
  if (!key || at.querySelector('.give-at')) return;
  const spec = list[key];
  if (!spec.self && !takers(spec, character, live || shownFight()).length) { at.append(el('p', { class: 'fine give-at' }, nobodyHere(spec))); return; }
  const cost = costOf(feature, derived);
  const off = Boolean(cost) && cost.left < cost.n;
  at.append(...[el('button', { type: 'button', class: 'act small give-at', 'data-keep': `give-at:${feature}`, disabled: off, onClick: () => keepFocus(press) }, `Give ${spec.name}`),
    cost ? el('small', { class: 'give-cost' }, off ? ` No ${cost.name} left` : ` Costs ${cost.n} ${cost.name}, ${cost.left} left`) : null].filter(Boolean));
}

/* ---------- the DM's sheet ---------- */

const TIMES = [['', 'As its text says'], ['r', 'Some rounds'], ['m1', '1 minute'], ['m10', '10 minutes'], ['m60', '1 hour'], ['m480', '8 hours'],
  ['m1440', '1 day'], ['turn', 'Until the end of their next turn'], ['short', 'Until a short rest'], ['long', 'Until a long rest'],
  ['none', 'Until I take it off']];
const ROLLS = [['attack rolls', 'attack rolls'], ['saving throws', 'saving throws'], ['ability checks', 'ability checks'],
  ['attack rolls and saving throws', 'attack rolls and saves'], ['D20 Tests', 'every d20 roll']];
const NUMBERS = [['ac_bonus', 'AC', 10], ['attack_bonus', 'To hit', 10], ['damage_bonus', 'Damage', 20], ['save_bonus', 'Saves', 10],
  ['check_bonus', 'Checks', 10], ['speed_bonus', 'Speed, feet', 120], ['hp_max', 'Most hit points raised by', 200], ['hp_less', 'Most hit points lowered by', 999], ['temp_hp', 'Temporary HP', 500]];

/** What an effect of the DM's own may do with one tick: the words on it, and the rule it is. */
const DOES = {
  attack: ['Disadvantage on attacks', { type: 'advantage_rule', mode: 'disadvantage', on: 'attack rolls' }],
  check: ['Disadvantage on ability checks', { type: 'advantage_rule', mode: 'disadvantage', on: 'ability checks' }],
  dex: ['Disadvantage on Dexterity saves', { type: 'advantage_rule', mode: 'disadvantage', on: 'Dexterity saving throws' }],
  stop: ['Cannot move: speed 0', { type: 'speed_times', value: 0 }],
  half: ['Half speed', { type: 'speed_times', value: 0.5 }],
};
const AGAINST = 'Attacks against them have advantage.';
/** What one may start from, to change a thing or two: the ticks, and the line for what no tick does. */
const STARTS = {
  Shackled: { does: ['attack', 'dex'], says: `The feet are free: they can walk. ${AGAINST}` },
  Restrained: { does: ['attack', 'dex', 'stop'], says: AGAINST },
  Grappled: { does: ['stop'], says: 'Attacks against anybody but the grappler have disadvantage.' },
  Poisoned: { does: ['attack', 'check'], says: '' },
  Frightened: { does: ['attack', 'check'], says: 'Only while they can see what they fear. They cannot move closer to it.' },
  Blinded: { does: ['attack'], says: `Checks that need sight fail. ${AGAINST}` },
  Prone: { does: ['attack'], says: 'They crawl, or spend half their speed to stand up. Attacks from within 5 feet have advantage, from farther away disadvantage.' },
};

const KEPT_MOST = 40;
let kept = { of: null, list: [] };
/** What the DM wrote and keeps, for the campaign that is on: [{ name, says, rules, harm? }]. */
export const keptEffects = () => kept.list;
export async function readKept() {
  const c = await activeCampaign().catch(() => null);
  kept = { of: c, list: Array.isArray(c?.ownEffects) ? c.ownEffects.filter((e) => e && typeof e.name === 'string' && Array.isArray(e.rules)) : [] };
  return kept.list;
}
const sameName = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();
/** Keep it under its name, in place of one of that name. `own` null takes it out. */
async function keepOwn(name, own) {
  if (!kept.of) return;
  const saved = await changeCampaign(kept.of, (c) => ({ ...c, ownEffects: [...(c.ownEffects || []).filter((e) => !sameName(e.name, name)), ...(own ? [own] : [])].slice(-KEPT_MOST) }));
  kept = { of: saved, list: saved.ownEffects || [] };
}
/** The sheet as it was filled in for one that is kept. */
function formFor(own) {
  const out = { ...fresh(), name: own.name, says: own.says || '', numbers: {} };
  const ticked = new Set();
  for (const r of own.rules) {
    const tick = Object.entries(DOES).find(([k, [, rule]]) => !ticked.has(k) && JSON.stringify(Object.entries(rule).sort()) === JSON.stringify(Object.entries(r).sort()));
    if (tick) ticked.add(tick[0]);
    else if (r.type === 'roll_die') { out.die = `${r.less ? '-' : ''}${r.dice}`; out.dieOn = r.on; }
    else if (r.type === 'advantage_rule') { out.lean = r.mode; out.leanOn = r.on; }
    else if (r.type === 'resistance') [out.resist] = r.types;
    else if (r.type === 'condition') out.condition = r.condition;
    else out.numbers[r.type] = r.value;
  }
  return { ...out, does: [...ticked] };
}

const fresh = () => ({ start: '', does: [], keep: true, key: '', name: '', says: '', numbers: {}, die: '', dieOn: ROLLS[3][0], lean: '', leanOn: ROLLS[0][0], resist: '',
  condition: '', time: '', rounds: '3', by: '', level: null, amount: null, choice: null });
/** What the DM had filled in stays until it was given. */
let form = fresh();

function timeOf(f) {
  if (f.time === 'r') return { rounds: Math.max(1, Math.min(100, Math.trunc(+f.rounds) || 1)) };
  if (f.time === 'turn') return { turn: 'end', of: 'bearer' };
  if (f.time === 'short' || f.time === 'long') return { rest: f.time };
  const m = Number(f.time.slice(1));
  return f.time[0] === 'm' ? (m === 1 ? { rounds: 10 } : { minutes: m }) : {};
}

/** What stands in "How long?" while the DM has not chosen: what lowers the maximum lasts until a long rest. */
const spanOf = (f) => f.time || (f.key ? '' : f.numbers.hp_less > 0 ? 'long' : 'none');

function ownRules(f) {
  const rules = NUMBERS.filter(([t]) => Number(f.numbers[t])).map(([type]) => ({ type, value: Math.trunc(Number(f.numbers[type])) }));
  if (f.die) rules.push({ type: 'roll_die', dice: f.die.replace('-', ''), on: f.dieOn, ...(f.die[0] === '-' ? { less: true } : {}) });
  if (f.lean) rules.push({ type: 'advantage_rule', mode: f.lean, on: f.leanOn });
  if (f.resist) rules.push({ type: 'resistance', types: [f.resist] });
  if (f.condition) rules.push({ type: 'condition', condition: f.condition });
  for (const k of f.does) if (!rules.some((r) => JSON.stringify(r) === JSON.stringify(DOES[k][1]))) rules.push({ ...DOES[k][1] });
  return rules;
}

/** Does it only take away, or bring a condition nobody wants? Then it is shown as a bad one. */
function isBad(rules) {
  const takes = (r) => (r.type === 'condition' ? r.condition !== 'Invisible' : r.type === 'advantage_rule' ? r.mode === 'disadvantage'
    : r.type === 'hp_less' ? true : r.type === 'speed_times' ? r.value < 1 : r.type === 'roll_die' ? Boolean(r.less) : r.value < 0);
  return rules.length > 0 && rules.every(takes);
}

/**
 * The DM gives an effect of the list or their own. `to` is who was pressed.
 * `prepare(by, spell)` puts a foe's concentration on its row first.
 */
export async function dmGive({ to = [], live = null, rows = null, prepare = null } = {}) {
  await Promise.all([ready(), readKept()]);
  const fight = fightOf(rows, live);
  const all = people(null, fight, { everybody: true });
  const picked = [...to];
  const kinds = Object.entries(list).filter(([, s]) => !s.hidden).sort((a, b) => a[1].name.localeCompare(b[1].name));
  const group = (words, some_) => el('optgroup', { label: words }, some_.map(([k, s]) => el('option', { value: k, selected: form.key === k }, s.name)));
  for (;;) {
    // eslint-disable-next-line no-await-in-loop
    const said = await askSheet('Give an effect', (done) => {
      const body = el('div', { class: 'give-form' });
      const go = el('button', { type: 'button', class: 'act sheet-act' }, 'Give it');
      const check = () => { go.disabled = !picked.length || (!form.key && !form.name.trim()); };
      const typed = (k, attrs) => el('input', { type: 'text', value: form[k], ...attrs, onInput: (e) => { form[k] = e.target.value; check(); } });
      const paint = () => {
        const spec = list[form.key];
        body.replaceChildren(...(spec ? listed(spec) : own()), timing(), from());
        check();
      };
      const listed = (spec) => {
        form.level = spec.level ? Math.max(spec.level, form.level || 0) : null;
        const die = spec.byLevel || !spec.amount ? null : form.amount ?? spec.amount[0];
        if (spec.amount && form.amount === null) [form.amount] = spec.amount;
        if (spec.choices && !spec.choices.some((c) => c.key === form.choice)) form.choice = spec.choices[0].key;
        const span = spec.amount && amounts(spec);
        const says = el('p', { class: 'fine' });
        const say = () => { says.textContent = does(g.fromList(form.key, spec, askOf(spec))); };
        say();
        return [says,
          spec.choices ? field('Which one?', choicePicker(spec.choices, form.choice, (v) => { form.choice = v; say(); })) : null,
          spec.level ? field('Slot level', picker([1, 2, 3, 4, 5, 6, 7, 8, 9].filter((n) => n >= spec.level).map((n) => [n, n]), form.level, (v) => { form.level = +v; say(); })) : null,
          span ? field(spec.dice ? 'Die' : 'How much', picker(span.map((n) => [n, spec.dice ? `d${n}` : n]), die ?? form.amount, (v) => { form.amount = +v; say(); })) : null]
          .filter(Boolean);
      };
      const tick = (on, words, run, more = {}) => el('label', { class: 'check' }, el('input', { type: 'checkbox', checked: on, ...more, onChange: (e) => run(e.target.checked) }), words);
      const own = () => [field('Start from', picker([['', 'nothing'], ...Object.keys(STARTS).map((k) => [k, k])], form.start, (k) => {
        form.start = k;
        if (!STARTS[k]) return;
        form.does = [...STARTS[k].does];
        form.says = STARTS[k].says;
        if (!form.name.trim() || form.name in STARTS) form.name = k;
        paint();
      })), field('Name', typed('name', { maxLength: 60, placeholder: 'Blessing of the well' })),
        field('What it does, in a line', typed('says', { maxLength: 400 })),
        el('div', { class: 'give-does', role: 'group', 'aria-label': 'What it does' }, Object.entries(DOES).map(([k, [words]]) => tick(form.does.includes(k), words, (on) => { form.does = [...form.does.filter((x) => x !== k), ...(on ? [k] : [])]; }))),
        kept.of ? tick(form.keep, 'Keep it, for the next time', (on) => { form.keep = on; }, { 'data-keep': 'give:keep' }) : '',
        kept.list.some((e) => sameName(e.name, form.name)) ? el('button', { type: 'button', class: 'act ghost small', onClick: async () => {
          try { await keepOwn(form.name, null); form = fresh(); done(null); toast('Taken out of your list. Who has it keeps it', 'ok'); } catch (err) { toast(String(err.message || err), 'bad'); }
        } }, 'Take it out of your list') : '',
        el('div', { class: 'give-grid' }, NUMBERS.map(([k, words, most]) => field(words, el('input', { type: 'number', inputmode: 'numeric',
          min: /^(hp_|temp_)/.test(k) ? 0 : -most, max: most, value: form.numbers[k] || '', placeholder: '0', onInput: (e) => { form.numbers[k] = e.target.value; if (k === 'hp_less') lowering(); } })))),
        drained,
        el('div', { class: 'give-pair' }, field('A die', picker([['', 'none'], ...['1d4', '1d6', '1d8', '1d10', '1d12'].flatMap((x) => [[x, `+${x}`], [`-${x}`, `-${x}`]])], form.die, (v) => { form.die = v; })),
          field('The die counts on', picker(ROLLS, form.dieOn, (v) => { form.dieOn = v; }))),
        el('div', { class: 'give-pair' }, field('Advantage or disadvantage', picker([['', 'none'], ['advantage', 'advantage'], ['disadvantage', 'disadvantage']], form.lean, (v) => { form.lean = v; })),
          field('It counts on', picker(ROLLS, form.leanOn, (v) => { form.leanOn = v; }))),
        el('div', { class: 'give-pair' }, field('Resistance', picker([['', 'none'], ...DAMAGE_TYPES.map((t) => [t, t])], form.resist, (v) => { form.resist = v; })),
          field('Condition', picker([['', 'none'], ...CONDITIONS.filter((c) => c !== 'Exhaustion').map((c) => [c, c])], form.condition, (v) => { form.condition = v; })))];
      // A long rest brings the maximum back, so that is how long it lasts until the DM says otherwise.
      const drained = el('p', { class: 'fine', hidden: !(form.numbers.hp_less > 0) }, 'Laid again under the same name, it adds up. A long rest gives the most hit points back, unless it lasts until you take it off. They stay at 1 or more here: what happens at 0 is yours to say.');
      const lowering = () => {
        const on = form.numbers.hp_less > 0;
        drained.hidden = !on;
        if (!form.time) body.querySelector('.give-long select').value = spanOf(form);
      };
      const timing = () => {
        const rounds = field('Rounds', typed('rounds', { type: 'number', inputmode: 'numeric', min: 1, max: 100 }));
        rounds.hidden = form.time !== 'r';
        const pair = el('div', { class: 'give-pair' }, field('How long?', picker(form.key ? TIMES : TIMES.slice(1), spanOf(form),
          (v) => { form.time = v; rounds.hidden = v !== 'r'; })), rounds);
        pair.firstChild.classList.add('give-long');
        return pair;
      };
      const from = () => {
        const givers = [['', 'You, the DM'], ...(fight?.combatants || []).map((c) => [isHero(c) ? c.characterId : c.id, c.name])];
        return fight?.combatants?.length ? field('From', picker(givers, form.by, (v) => { form.by = v; })) : el('span', { hidden: true });
      };
      go.onclick = () => done(true);
      paint();
      return [field('What?', el('select', { class: 'give-what', onChange: (e) => { const mine = /^kept:/.test(e.target.value) && kept.list[+e.target.value.slice(5)];
        if (mine) { form = formFor(mine); paint(); return; }
        if (!e.target.value) form = fresh();
        form.key = e.target.value; form.time = ''; form.amount = null; form.level = null; form.choice = null; paint(); } },
        el('option', { value: '', selected: !form.key }, 'My own effect'),
        kept.list.length ? el('optgroup', { label: 'Yours' }, kept.list.map((e, i) => el('option', { value: `kept:${i}`, selected: (!form.key && sameName(e.name, form.name)) || null }, e.name))) : '',
        group('Good for them', kinds.filter(([, s]) => !s.harm)), group('Bad for them', kinds.filter(([, s]) => s.harm)))),
      body, whoBoxes(all, picked, 60, check), go];
    });
    if (!said) return false;
    const spec = list[form.key];
    const by = (fight?.combatants || []).some((c) => c.id === form.by || c.characterId === form.by) ? form.by : '';
    const rules = ownRules(form);
    const ask = { do: 'give', to: picked, ...(by ? { by } : {}), ...(spec ? askOf(spec)
      : { own: { name: form.name, says: form.says, rules, ...(isBad(rules) ? { harm: true } : {}) } }),
    ...(spec && !form.time ? {} : { time: timeOf({ ...form, time: spanOf(form) }) }) };
    // eslint-disable-next-line no-await-in-loop
    if (by && spec?.concentration && prepare) await prepare(by, spec.name);
    // eslint-disable-next-line no-await-in-loop
    if (await once('dm-give', () => send(ask, rows))) {
      toast(`${spec?.name || form.name.trim()} given`, 'ok');
      // It is given by now: a list that could not be written is said, and nothing is given twice.
      // eslint-disable-next-line no-await-in-loop
      if (!spec && form.keep && kept.of) await keepOwn(form.name, { name: form.name.trim(), says: form.says.trim(), rules, ...(isBad(rules) ? { harm: true } : {}) })
        .catch((err) => toast(`It is not in your list: ${err.message || err}`, 'warn'));
      form = fresh();
      return true;
    }
    // Refused: the sheet opens again as it was filled in.
  }
}

/** One of the DM's list laid on somebody with one press, until it is taken off. `who` is { row } or { hero }. */
export async function giveKept(own, who, rows) {
  const { name, says, rules, harm } = own;
  return once('dm-give', () => send({ do: 'give', to: [who], own: { name, says: says || '', rules, ...(harm ? { harm: true } : {}) }, time: {} }, rows));
}
/** Take every one of that name off somebody. */
export const endKept = (own, who, effects, rows) => Promise.all(keptOn(own, effects).map((e) => takeOff(who, e.id, rows)));
/** Those of that name that are on somebody. */
export const keptOn = (own, effects) => (effects || []).filter((e) => !e.over && e.key === `own:${own.name.trim().toLowerCase()}`);

const askOf = (spec) => ({ key: form.key, ...(spec.level ? { level: form.level } : {}),
  ...(spec.amount ? { amount: form.amount ?? spec.amount[0] } : {}), ...(spec.choices ? { choice: form.choice } : {}) });

/* ---------- showing ---------- */

/** Every effect on somebody, with its button. `act` is (what, effect), or null where one may only look. */
function lines(effects, fight, act) {
  const count = new Set(g.counting(effects));
  return el('ul', { class: 'given' }, effects.filter((e) => !e.over).map((e) => el('li', { class: `given-one${e.harm ? ' is-harm' : ''}` },
    el('div', { class: 'given-words' },
      el('strong', {}, e.name), el('span', { class: 'given-from' }, fromWords(e)),
      el('span', { class: 'given-time' }, timeLeft(e, fight)),
      el('p', {}, does(e), count.has(e) ? '' : ' A stronger one counts instead.')),
    act ? el('div', { class: 'given-hands' },
      e.one && count.has(e) ? el('button', { type: 'button', class: 'act small', 'data-keep': `use:${e.id}`, onClick: () => act('use', e) }, 'Use it') : null,
      el('button', { type: 'button', class: 'act ghost small', 'data-keep': `off:${e.id}`, 'aria-label': `Take off ${e.name}`, onClick: () => act('end', e) }, 'Take it off')) : null)));
}

/** Is there nobody any more whom this could go to? */
function gone(x, hero, fight) {
  const spec = list[givenBy(x, hero)];
  return !spec || (!spec.self && !takers(spec, hero, fight).length);
}

/** "Effects" on Play. Null when there is nothing to say. */
export function heroPanel(hero, live, redraw) {
  const has = (hero.effects || []).filter((e) => !e.over);
  const holds = hero.concentration && Object.entries(list).find(([, s]) => s.name === hero.concentration && s.concentration && !s.hidden);
  const fight = live || shownFight();
  const open = hero.toGive || [];
  const owed = open.filter((x) => !inHand.has(x.act));
  if (!has.length && !holds && !owed.length) return null;
  const panel = el('section', { class: 'panel rivets effects', 'aria-label': 'Effects' }, el('h3', { tabindex: '-1', 'data-keep': 'effects:head' }, 'Effects'));
  if (has.length) {
    panel.append(lines(has, fight, (what, e) => keepFocus(async () => {
      if (what === 'use') await useOne({ hero: hero.id }, e); else await lift('end', { hero: hero.id }, e);
      redraw();
    })));
  }
  for (const x of owed) {
    const button = (words, press, ghost = '') => el('button', { type: 'button', class: `act${ghost} small`, 'data-keep': `owed:${x.act}:${words}`,
      onClick: () => keepFocus(() => press().then(redraw)) }, words);
    panel.append(el('div', { class: 'given-mine' }, el('p', {}, `${x.name} is paid for, and nobody has it yet.`),
      gone(x, hero, fight) ? null : button('Give it', async () => await settled(x, live) || giveNow({ spell: x.spell, feature: x.feature, act: x.act }, hero, live, x.level, true)),
      button('Take it back', () => once(`back:${x.act}`, async () => {
        if (!await settled(x, live)) await undo(x.act);
      }), ' ghost')));
  }
  if (holds && !open.some((x) => x.name === hero.concentration)) {
    const mine = hero.concentrationId || hero.concentration;
    const on = getState().characters.filter((c) => (c.effects || []).some((e) => !e.over && e.hold?.id === mine)).map((c) => c.name)
      .concat(Object.entries(fight?.effects || {}).filter(([, es]) => es.some((e) => !e.over && e.hold?.id === mine))
        .map(([id]) => fight.combatants.find((c) => c.id === id)?.name).filter(Boolean));
    const spec = holds[1];
    const some_ = spec.self || takers(spec, hero, fight).length;
    const cast = hero.concentrationClock;         // which slot it was, for how many it is for
    panel.append(el('div', { class: 'given-mine' }, el('p', {}, on.length ? `Your ${hero.concentration} is on ${inWords(on)}.`
      : `Nobody has your ${hero.concentration} yet.${some_ ? '' : ` ${nobodyHere(spec)}`}`),
    on.length || !some_ ? null : el('button', { type: 'button', class: 'act small', 'data-keep': 'give:held', onClick: () => keepFocus(() => giveNow({ spell: spec.spell }, hero, live,
      cast?.id === mine ? cast.level ?? null : null, false).then(redraw)) }, 'Give it')));
  }
  return panel;
}

/** The panel in its frame on the sheet, again with each turn. */
export function fill(at, hero, live, redraw) {
  runOut(hero);
  const back = holdFocus();
  at.replaceChildren(heroPanel(hero, live, redraw) || '');
  back();
}

/** What a rest ends: taken from the hero in the same save as the rest, and told after it. */
export function restOver(kind) {
  let off = [];
  let first = [];
  return {
    /** Does the spell they hold end with it? A night ends all but what the DM timed. Null: its time is not known. */
    spell({ concentrationId: id, concentrationClock: clock }) {
      return id && clock?.id === id && clock.time ? restEnds(kind)(clock) || (kind === 'long' && !clock.said) : null;
    },
    /** The maximum is whole again before anybody counts what a long rest heals. */
    lowered(hero) {
      const out = kind === 'long' ? g.without(hero, (e) => restEnds(kind)(e) && (e.rules || []).some((r) => r.type === 'hp_less')) : { off: [] };
      first = out.off;
      return out.off.length ? out.hero : null;
    },
    from(hero) { const out = g.without(hero, restEnds(kind)); off = [...first, ...out.off]; Object.assign(hero, out.hero); },
    async tell() {
      for (const e of off) await logAfter('effect_ended', { name: e.name, from: e.from?.name, why: 'rest' }, { unmet: e.unmet }); // eslint-disable-line no-await-in-loop
      return off.length ? `. Over with it: ${inWords(off.map((e) => e.name))}` : '';
    },
  };
}

/** Add a one-use die: gone from the sheet first, and only then rolled. */
export async function useOne(on, e, { first = null, rows } = {}) {
  const die = e.rules.find((r) => r.type === 'roll_die');
  if (!await lift('use', on, e, rows)) return null;
  if (!die) return null;
  const r = roll(die.dice);
  const label = first ? `${first.label}, with ${e.name}` : e.name;
  const total = (first ? first.total : 0) + (die.less ? -r.total : r.total);
  pushRollCard({ ...cardModel({ label, roll: { total }, extra: first ? `${first.total} ${die.less ? '-' : '+'} ${r.total} (${die.dice})` : `Add it to your roll (${die.dice})` }),
    faces: r.rolls.flatMap((x) => x.values).map((v) => ({ v, used: true })) });
  // The die is spent: it counts whether or not the Story hears of it, and does not wait for that.
  logAfter('roll', safeRollPayload({ kind: 'effect', label, total }));
  return total;
}

/** A die that is spent or gone, by whatever hand, goes from every card that still offers it. */
function sweep() {
  for (const b of document.querySelectorAll('.rc-offers [data-one]')) {
    const [hid, id] = JSON.parse(b.dataset.one);
    const hero = getState().characters?.find((c) => c.id === hid);
    if (hero && !hero.effects?.some((e) => e.id === id && !e.over)) b.remove();
  }
}
watch('characters', sweep);

const KEYS = { attack: 'attack', spell: 'attack', save: 'save', initiative: 'initiative' };
/**
 * Under a roll just made: the dice this hero may add to it, once. What hung on
 * the total is put right by `settle(total)`, which is false when that was not saved.
 */
export function offerOn(card, { kind, label, total, settle }, hero, d, redraw) {
  const of = KEYS[kind] || 'check';
  const fits = (d.offers || []).filter((o) => o.keys.some((k) => k.split(':')[0] === of || (of === 'initiative' && k === 'check')));
  if (!fits.length) return;
  card.append(el('div', { class: 'rc-offers' }, fits.map((o) => {
    const e = hero.effects.find((x) => x.id === o.one);
    let sum = null;          // with the die, which falls once
    const one = JSON.stringify([hero.id, o.one]);
    const b = el('button', { type: 'button', class: 'act small', 'data-one': one, onClick: async () => {
      b.disabled = true;
      delete b.dataset.one;  // this one is not done yet when the die is gone
      try {
        sum ??= await useOne({ hero: hero.id }, e, { first: { label, total } });
        if (sum === null) {
          b.dataset.one = one;
          await readHeroes().catch(() => {});
          sweep();
          return;
        }
        if (settle && await settle(sum) === false) { b.textContent = 'Count it'; return; }
        b.remove();
        redraw();
      } finally { b.disabled = false; }
    } }, `${o.less ? 'Take off' : 'Add'} ${o.dice}: ${o.from}`);
    return b;
  })));
}

/** The effects of one in a fight. `rows` is {fight, keep}, and none for who may only look. */
export function rowPanel(c, fight, { rows = null, act = false, redraw } = {}) {
  const hero = isHero(c) && getState().characters.find((x) => x.id === c.characterId);
  const effects = (hero ? hero.effects : fight?.effects?.[c.id]) || [];
  if (!effects.some((e) => !e.over)) return null;
  return lines(effects, fight, act ? (what, e) => keepFocus(async () => {
    const on = hero ? { hero: hero.id } : { row: c.id };
    if (what === 'use') await useOne(on, e, { rows }); else await lift(what, on, e, rows);
    redraw();
  }) : null);
}

/** "Bless 7 rounds left", for a row that has no room for more. */
export const chips = (effects, fight) => g.counting(effects).map((e) => el('span', { class: `chip${e.harm ? ' bad' : ' ok'}`, title: does(e) },
  `${e.name}, ${timeLeft(e, fight)}`));

/** Hit points on a row follow its effects: Aid comes and goes, and hurts nobody. True when they moved. */
export function rowHp(c, effects) {
  const { more, less: asked, temp } = counted(c, effects);
  const had = c.given || { more: 0, temp: [] };
  // It takes no more than leaves 1, and that much comes back.
  const less = Math.min(asked, Math.max(0, c.hpMax - had.more + (had.less || 0) + more - 1));
  const lost = less - (had.less || 0);
  const late = temp.filter(([id]) => !had.temp.includes(id));
  if (more === had.more && !lost && !late.length && temp.length === had.temp.length) return false;
  const by = more - had.more;
  c.hpMax += by - lost;
  c.hp = Math.min(by > 0 ? c.hp + by : c.hp, by > 0 && lost <= 0 ? Infinity : c.hpMax);
  c.temp = Math.max(c.temp || 0, ...late.map(([, n]) => n));
  c.given = { more, ...(less ? { less } : {}), temp: temp.map(([id]) => id) };
  return true;
}

/* ---------- the word ---------- */

const ENDED = { concentration: (e) => `${e.name} has ended: ${e.from?.name || 'the giver'} stopped concentrating` };

/** What came and went between two copies of a hero: [words, kind] for each. */
function moved(was, now, whose) {
  const out = [];
  if (!was || !now || was.id !== now.id) return out;
  const had = new Map((was.effects || []).map((e) => [e.id, e]));
  for (const e of now.effects || []) {
    const old = had.get(e.id);
    had.delete(e.id);
    if (!old && !e.over) out.push([`${whose}${givenWords(e)}`, e.harm ? 'warn' : 'ok']);
    else if (old && !old.over && e.over) out.unshift([whose + (ENDED[e.over.why] || (() => `${e.name} has ended`))(e), 'warn']);
    else if (old?.over && !e.over) out.push([`${whose}${e.name} is still there`, 'ok']);
  }
  // Replaced by the same one, given again, is no end.
  for (const e of had.values()) if (!e.over && !(now.effects || []).some((x) => x.key === e.key)) out.unshift([`${whose}${e.name} has ended`, 'warn']);
  return out;
}

/** Say it, all at once: a second notice would take the place of the first. `pairs` is [was, now, whose]. */
export function tellMoved(...pairs) {
  const all = pairs.flatMap(([was, now, whose = '']) => moved(was, now, whose));
  if (all.length) toast(all.map(([words]) => words).join('. '), all.some(([, kind]) => kind === 'warn') ? 'warn' : 'ok');
}
