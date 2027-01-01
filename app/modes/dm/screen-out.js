/**
 * What the Out of combat tab of the DM's one screen is made of, for a scene
 * that is played: where the party is in the story, the checks and saves of the
 * scene with one press to ask the players and their answers beside them, and
 * the people who are here with a line to say.
 *
 * A check is asked through the party's panel (party.js), which knows the phones
 * and hears the rolls. This file asks it and shows what it heard. It keeps no
 * roll and no DC of its own.
 */

import { el, getState, plainLinks, repaint, selfPainting, sources, toast } from '../../core/store.js';
import { askWords, dropLine, keepLine, oddsOf } from '../../core/screen.js';
import { newId } from '../../core/pages.js';
import { askSheet } from '../../ui/kit.js';
import { canTell, freeTells, listeners, tellFor as tellOf, tellId as idOf, tellPlayers } from './tell.js';
import { diceIn, diceSpan, diceWords, dieLabel, dieWord, effectAt, readDice, readEffects } from '../../core/dice-asks.js';
import { query, subscribe as onLogged } from '../../core/events.js';
import * as live from '../../core/live.js';
import { ABILITIES, ABILITY_NAMES, CONDITIONS, SKILLS } from '../../core/rules2024.js';
import { changeRecord, db } from '../../core/db.js';
import { conditionEnds } from '../../core/engine.js';
import { logAfter } from '../../core/events.js';
import { readHeroes } from '../../core/hand.js';
import { stateOf, stepsOf } from '../../core/quests.js';
import { fits } from './desk-fit.js';
import { callIt } from './callit.js';
import { canDescribe, describe, sceneAsk } from './helper.js';
import { quickLines } from './lines.js';
import { answersNow, askNow, canAskPhones, checkIsOut, finishNow, onAnswers, showCheck, watchNow } from './party.js';
import { mapStrip } from './map-room.js';
import { nameOf, personName } from './pointing.js';
import { questsOf } from './quests.js';
import { countFoe, fightHands, foeIn, foesListed, showOdds } from './screen-main.js';
import { readyTalkWith } from './social.js';
import { box, btn, chance, checkName, fine, fold, gapList, keptLines, oddsLine, percent } from './screen-parts.js';

const MARK = 'data-asked';
let wasOut = false;
// The rows say which of them is asked, so they are drawn again when a check goes out or is over.
onAnswers(() => { const out = Boolean(answersNow()); if (out !== wasOut) { wasOut = out; seen?.redraw(); } repaint(MARK); });

/* ---- asking ---- */

let who = 'all';            // whom the next press asks: everybody, or one hero
const form = { what: 'perception', dc: '15' };

/** The usual ability of a skill is not said: that is what the phones are asked. */
const plainAsk = (ask) => ({ ...ask, ability: ask.skill && SKILLS[ask.skill] === ask.ability ? '' : ask.ability });
const same = (a, b) => ['skill', 'tool', 'save'].every((k) => (a[k] || null) === (b[k] || null)) && (a.ability || '') === (b.ability || '');
/** Is this the check that is out now? */
const isOut = (ask, dc) => { const now = answersNow(); return Boolean(now) && same(now.ask, plainAsk(ask)) && (now.dc === null || now.dc === dc); };

/** Ask the players, or whoever was picked. Where nobody can be asked from here, it is put into "A check" beside the work, as before. */
async function ask(a, dc, { c = null, everybody = false } = {}) {
  const plain = plainAsk(a);
  const only = everybody || who === 'all' ? null : [who];
  asked = c;
  if (checkIsOut()) { toast('Finish the check that is on first.', 'warn'); return; }
  if (canAskPhones() && await askNow(plain, dc, only)) return;
  if (checkIsOut()) return;
  // No table, or nobody could be asked: it goes into "A check" beside the work, and the rolls made here are watched.
  callIt(plain, dc);
  if (!canAskPhones()) await watchNow(only);
}

/** One press: "Ask" with a table open, "Call it" without one, where the DM counts the totals. */
const askKey = (name, a, dc, more = {}) => (isOut(a, dc) && (!more.c || !asked || asked === more.c) ? el('span', { class: 'chip scr-asked-chip' }, 'Asked')
  : btn(canAskPhones() ? 'Ask' : 'Call it', () => ask(a, dc, more), { kind: canAskPhones() ? 'small' : 'ghost small', name: `${canAskPhones() ? 'Ask' : 'Call it'}: ${name}` }));

/** Whom a press asks. One control for the whole tab. */
function whoPick(S) {
  if (who !== 'all' && !S.heroes.some((h) => h.id === who)) who = 'all';
  if (S.heroes.length < 2) { who = 'all'; return null; }
  return el('label', { class: 'scr-who' }, el('span', { class: 'eyebrow' }, canAskPhones() ? 'Ask' : 'For'),
    el('select', { 'data-keep': 'scr:ask:who', 'aria-label': 'Whom a check is asked of', onChange: (e) => { who = e.target.value; } },
      el('option', { value: 'all', selected: who === 'all' || null }, 'Everybody'), S.heroes.map((h) => el('option', { value: h.id, selected: who === h.id || null }, h.name))));
}

/** The description of the check that is out, for those who passed it. */
function learned(now) {
  const S = seen;
  const fits = (x) => same(now.ask, plainAsk(x.ask)) && (now.dc === null || now.dc === x.dc);
  const c = S?.found.checks.includes(asked) && fits(asked) ? asked : S?.found.checks.find(fits);
  const l = c && tellFor(S.scene, c);
  const ids = now.rows.filter((r) => r.pass === true).map((r) => r.id);
  if (c && !l) return el('p', { class: 'scr-tell' }, btn('+ What they learn', () => tellSheet(S, forCheck(c), ids.length ? ids : null), { keep: 'scr:asked:learn', name: `Write what they learn: ${checkName(c)}` }));
  if (!l || !ids.length || !canTell()) return null;
  return el('p', { class: 'scr-tell' }, el('span', { class: 'chip' }, 'They learn'), ' ', l.text, ' ', btn('Send to who passed', () => tellPlayers(l.text, ids), { kind: 'small', keep: 'scr:asked:tell' }));
}

const unplayed = (r) => r.total === null && r.note === 'nobody plays them here';

/** What was asked, and what came of it: a total for each hero as it comes in. */
export function askedBox() {
  return selfPainting(MARK, () => {
    const now = answersNow();
    if (!now) return [];
    const dc = now.dc === null ? 'no DC' : `DC ${now.dc}${now.told ? ', told' : ', kept from them'}`;
    const word = (r) => (r.total === null ? r.note : `${r.pass === null ? '' : r.pass ? 'passed' : 'failed'}${r.note ? `${r.pass === null ? '' : ', '}${r.note}` : ''}`);
    const sum = now.dc === null || now.rows.length < 2 ? '' : `${now.made} of ${now.asked} passed.${now.group === 'passes' ? ' The group passes.' : now.group === 'fails' ? ' The group fails.' : ''}`;
    return [el('section', { class: 'panel rivets scr-box scr-asked', 'aria-label': 'Asked now' },
      el('div', { class: 'scr-asked-head' }, el('span', { class: 'lvl' }, now.sent ? 'Asked of the players' : 'Watching the rolls'), el('strong', {}, now.words), el('span', { class: 'muted fine' }, dc),
        btn('Type a total', showCheck, { keep: 'scr:asked:type' }), btn('Finish', finishNow, { kind: 'small', keep: 'scr:asked:finish', name: 'Finish the check' })),
      // Those nobody plays here stand in one line: their totals are typed.
      el('ul', { class: 'scr-answers', 'aria-live': 'polite' }, now.rows.filter((r) => !unplayed(r)).map((r) => el('li', { class: r.pass ? 'is-made' : r.pass === false ? 'is-failed' : r.total === null ? 'is-waiting' : '' },
        el('strong', {}, r.name.split(' ')[0]), ' ', r.total === null ? null : el('span', { class: 'mono scr-total' }, String(r.total)), ' ', el('span', { class: 'fine' }, word(r))))),
      now.rows.some(unplayed) ? el('p', { class: 'muted fine scr-tally' }, `${now.rows.filter(unplayed).map((r) => r.name.split(' ')[0]).join(', ')}: nobody plays them here. Type their totals.`) : null,
      sum ? el('p', { class: 'fine scr-tally', role: 'status' }, sum) : null, learned(now))];
  }, { class: 'scr-asked-host' });
}

/* ---- what the players are told ---- */

let seen = null;            // the screen as the tab last drew it, for the box that paints itself
let asked = null;           // the check of the scene that the last press asked, so that two that ask the same are told apart
const tellId = (c) => idOf(c, seen?.found.checks || []);
const tellFor = (scene, c) => tellOf(scene, c, seen?.found.checks || []);

/** Those who passed the check that is out, when it is this one. Null when it is another, or nobody has. */
function passedAt(c) {
  const now = answersNow();
  if (!now || !isOut(c.ask, c.dc)) return null;
  const ids = now.rows.filter((r) => r.pass === true).map((r) => r.id);
  return ids.length ? ids : null;
}
const sendTo = () => (who === 'all' ? null : [who]);

/** Write one, or change it. `to` is { id, when, text }. A model writes it when there is one. */
function tellSheet(S, to, only = null) {
  return askSheet(`Tell the players: ${to.when || 'this place'}`, (close) => {
    const says = el('textarea', { rows: '4', maxlength: '600', 'aria-label': 'What you tell them' }, to.text || '');
    const keep = async (send) => {
      const text = says.value.trim();
      if (!text) { says.focus(); return; }
      if (!await S.page((now) => keepLine(now, { id: to.id, tab: 'out', kind: 'tell', when: to.when, text, by: 'dm' }))) return;
      if (send) await tellPlayers(text, only);
      close(true);
    };
    return [says, fine('Speak to the characters: what they see, hear or find out. It stays with the scene. Sent, it goes to their phones as words.'),
      el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act sheet-act', onClick: () => keep(false) }, 'Keep it'),
        canTell() ? el('button', { type: 'button', class: 'act ghost', onClick: () => keep(true) }, only ? 'Keep and send to who passed' : 'Keep and send') : null,
        canDescribe() ? el('button', { type: 'button', class: 'act ghost', onClick: () => { describe(to.ask || to.when || 'this place, as they come in', to.line ? { line: to.id, when: to.when } : null); close(true); } }, 'Write it for me') : null)];
  }, 'Never mind');
}
const forCheck = (c) => ({ id: tellId(c), line: true, when: checkName(c), ask: `what a character finds out who succeeds at the ${askWords(c.ask)} check` });

/** One that is kept: its words, and the ways to send and change it. */
function tellLine(S, l, { to = null, c = null } = {}) {
  // Who passed is read at the press: the answers come in while the row stands. With the check out and nobody through yet, nobody is told.
  const send = () => {
    if (c && isOut(c.ask, c.dc)) { const ids = passedAt(c); if (!ids) { toast('Nobody has passed it yet.', 'warn'); return null; } return tellPlayers(l.text, ids); }
    return tellPlayers(l.text, sendTo());
  };
  return el('p', { class: 'scr-tell', 'data-tell': l.id }, el('span', { class: 'chip' }, to ? 'They learn' : 'Tell them'), ' ', l.text, ' ',
    canTell() ? btn('Send', send, { kind: 'small', name: `Send to ${c ? 'who passed, or before the roll to whom you ask' : 'the players'}: ${l.text.slice(0, 60)}`, keep: `scr:tell:send:${l.id}` }) : null,
    btn('Change', () => tellSheet(S, to || { id: l.id, when: l.when, text: l.text }, c ? passedAt(c) : null), { name: `Change: ${l.text.slice(0, 60)}`, keep: `scr:tell:change:${l.id}` }),
    S.run ? null : btn('Take it off', () => S.page((now) => dropLine(now, l.id)), { name: `Take it off: ${l.text.slice(0, 60)}` }));
}
/** Under a check: what they learn, or nothing. The button of the row writes one. */
const learnLine = (S, c) => { const l = tellFor(S.scene, c); return l ? tellLine(S, l, { to: { ...forCheck(c), text: l.text }, c }) : null; };
// While a session runs a row stays two lines, so that every check is in sight: then one is written from the answers of the check.
const learnKey = (S, c) => (S.run || tellFor(S.scene, c) ? null : btn('+ Tell', () => tellSheet(S, forCheck(c), passedAt(c)), { name: `Write what they learn: ${checkName(c)}`, keep: `scr:tell:new:${tellId(c)}` }));

/** The descriptions of the place itself, and the way to add one. */
export function tellsBox(S) {
  if (!S.scene) return [];
  const mine = freeTells(S.scene);
  return [el('span', { class: 'eyebrow scr-sub' }, 'Tell the players'), ...mine.map((l) => tellLine(S, l)),
    el('div', { class: 'btnrow' }, btn('Add a description', () => tellSheet(S, { id: newId('ln'), when: '', text: '' }, null), { keep: 'scr:tell:add' }))];
}

/* ---- conditions, outside a fight ---- */

// Exhaustion has levels, and the hero's sheet counts them.
const MARKS = CONDITIONS.filter((c) => c !== 'Exhaustion');
let mark = 'Poisoned';

/** Put a condition on a hero or take it off. The hero is read as they are now: their phone may have moved first. */
async function setCondition(id, cond, on) {
  let moved = false;
  let ended = [];
  try {
    await changeRecord('characters', { id }, (c) => {
      const has = (c.conditions || []).includes(cond);
      moved = has !== on;
      if (!moved) return c;
      const next = { ...c, conditions: on ? [...(c.conditions || []), cond] : (c.conditions || []).filter((x) => x !== cond) };
      if (!on) return next;
      // What a sheet does when it gains one: concentration and stances may end.
      const out = conditionEnds(next, cond);
      ended = out.events;
      return out.hero;
    }, { sure: ['conditions'], read: async () => { const now = await db.get('characters', id); if (!now) throw new Error('That hero is not here any more.'); return now; } });
  } catch (err) { toast(err.message || String(err), 'bad'); return false; }
  if (moved) {
    await logAfter(on ? 'condition_gained' : 'condition_cleared', { condition: cond, by: 'dm' }, { characterId: id }).catch(() => {});
    for (const ev of ended) await logAfter(ev.type, ev.payload, { characterId: id }).catch(() => {});
  }
  return moved;
}

/** One condition for whoever the tab asks. */
function markSheet(S) {
  const to = () => (who === 'all' ? S.heroes : S.heroes.filter((h) => h.id === who));
  return askSheet('Put a condition on', (close) => {
    const what = el('select', { 'aria-label': 'Which condition', 'data-keep': 'scr:mark:what', onChange: (e) => { mark = e.target.value; } }, MARKS.map((c) => el('option', { value: c, selected: c === mark || null }, c)));
    const put = async () => {
      const done = (await Promise.all(to().map((h) => setCondition(h.id, mark, true)))).filter(Boolean).length;
      await readHeroes();
      toast(done ? `${mark}: ${who === 'all' && S.heroes.length > 1 ? 'everybody' : to().map((h) => h.name.split(' ')[0]).join(', ')}` : `They have ${mark} already`, done ? 'ok' : 'warn');
      close(true);
      S.redraw();
    };
    return [el('label', { class: 'field' }, 'Condition', what), fine(`On ${who === 'all' ? 'everybody' : to()[0]?.name || 'them'}. Their sheet has it at once, with what it does to their rolls. Exhaustion is counted on the sheet itself.`),
      el('button', { type: 'button', class: 'act sheet-act', 'data-keep': 'scr:mark:put', onClick: put }, 'Put it on')];
  }, 'Never mind');
}
/** What each hero has now: a press takes it off. Nothing when nobody has one. */
function marksRow(S) {
  // Only what stands on the hero's own record: one that an effect brings ends with that effect, on the sheet.
  const own = new Map((getState().characters || []).map((ch) => [ch.id, ch.conditions || []]));
  const have = S.heroes.flatMap((h) => (own.get(h.id) || []).filter((c) => MARKS.includes(c)).map((c) => [h, c]));
  return have.length ? el('div', { class: 'scr-any scr-marks' }, have.map(([h, c]) => el('button', { type: 'button', class: 'chip scr-mark', 'data-keep': `scr:mark:off:${h.id}:${c}`, 'aria-label': `Take ${c} off ${h.name}`, title: 'Press to take it off',
    onClick: async () => { await setCondition(h.id, c, false); await readHeroes(); S.redraw(); } }, `${h.name.split(' ')[0]}: ${c} \u00d7`))) : null;
}

/* ---- a die for a player to roll ---- */

const DIE = 'data-die-sent';
let sent = null;            // { dice, why, effects, to: [[id, name]], mark, got: Map(id -> total) }
let hears = false;

async function hearDice() {
  const mine = sent;
  if (!mine) return;
  const rolls = await query({ type: 'roll', limit: 200 }).catch(() => null);
  if (!rolls || sent !== mine) return;
  const after = mine.mark ? rolls.slice(rolls.findIndex((e) => e.id === mine.mark) + 1) : rolls;
  for (const e of after) if (e.payload?.label === dieLabel(mine.dice) && mine.to.some(([id]) => id === e.characterId) && Number.isFinite(e.payload.total)) mine.got.set(e.characterId, e.payload.total);
  repaint(DIE);
}
function listenDice() {
  if (hears) return;
  hears = true;
  live.subscribe(['events'], () => hearDice());
  onLogged((ev) => { if (ev.type === 'roll') hearDice(); });
}

async function sendDie({ dice, why, effects }) {
  const here = listeners();
  const to = who === 'all' ? here : here.filter(([id]) => id === who);
  if (!to.length) { toast('Nobody to send it to: no player has that hero at the table.', 'warn'); return false; }
  const mark = (await query({ type: 'roll', limit: 1 }).catch(() => [])).slice(-1)[0]?.id ?? null;
  const word = dieWord({ dice, why, effects });
  if (word.length > 300) { toast(`That is ${word.length} letters, and a word holds 300. Say it shorter.`, 'warn'); return false; }
  if (!await tellPlayers(word, who === 'all' ? null : [who])) return false;
  sent = { dice, why, effects, to, mark, got: new Map() };
  listenDice();
  repaint(DIE);
  return true;
}

/** Which die, what for, and what each result does. The dice the scene names are a press away. */
function dieSheet(S) {
  const found = [...S.found.checks.flatMap((c) => diceIn(c.cost || c.text).map((x) => ({ ...x, from: `${checkName(c)}, failed` }))),
    ...S.found.traps.flatMap((t) => diceIn(`${t.harm || ''} ${t.text || ''}`).slice(0, 1).map((x) => ({ ...x, from: 'the trap' })))];
  return askSheet('Send a die to roll', (close) => {
    const dice = el('input', { type: 'text', maxlength: '8', value: 'd20', 'aria-label': 'Which dice, as 2d6 or d20+2' });
    const why = el('input', { type: 'text', maxlength: '60', placeholder: 'the fall', 'aria-label': 'What it is for' });
    const does = el('textarea', { rows: '4', maxlength: '220', 'aria-label': 'What each result does, one to a line', placeholder: '2-6: you catch the rope\n7-12: you fall' });
    const go = async () => {
      const d = readDice(dice.value);
      if (!d) { toast('Write the dice as 2d6, d20 or d8+2', 'warn'); dice.focus(); return; }
      const effects = readEffects(does.value);
      const [low, high] = diceSpan(d);
      if (does.value.trim() && !effects.length) { toast('Begin each line with its numbers: 2-6: what happens', 'warn'); does.focus(); return; }
      if (effects.some((e) => e.to < low || e.from > high)) { toast(`${diceWords(d)} gives ${low} to ${high}. One line is outside that.`, 'warn'); does.focus(); return; }
      if (await sendDie({ dice: d, why: why.value, effects })) close(true);
    };
    return [found.length ? el('div', { class: 'btnrow', role: 'group', 'aria-label': 'The dice this scene names' }, found.map((x) => el('button', { type: 'button', class: 'act ghost small',
      onClick: () => { dice.value = diceWords(x.dice); why.value = x.why || x.from; } }, `${diceWords(x.dice)} ${x.why || ''} (${x.from})`))) : null,
      el('label', { class: 'field' }, 'Dice', dice), el('label', { class: 'field' }, 'What for', why), el('label', { class: 'field' }, 'What each result does', does),
      fine(`It goes to ${who === 'all' ? 'everybody at the table' : S.heroes.find((h) => h.id === who)?.name || 'them'} as a word with a button to roll. What they roll comes back here, and everybody sees it among the dice.`),
      el('button', { type: 'button', class: 'act sheet-act', onClick: go }, 'Send it')];
  }, 'Never mind');
}

/** The die that is out: who rolled what, and what that does. */
export function dieBox() {
  return selfPainting(DIE, () => {
    if (!sent) return [];
    return [el('section', { class: 'panel rivets scr-box scr-asked', 'aria-label': 'The die that was sent' },
      el('div', { class: 'scr-asked-head' }, el('span', { class: 'lvl' }, 'A die was sent'), el('strong', {}, `${diceWords(sent.dice)}${sent.why.trim() ? `, ${sent.why.trim()}` : ''}`),
        btn('Done', () => { sent = null; repaint(DIE); }, { kind: 'small', keep: 'scr:die:done', name: 'Done with this die' })),
      el('ul', { class: 'scr-answers', 'aria-live': 'polite' }, sent.to.map(([id, name]) => { const total = sent.got.get(id); const does = total === undefined ? '' : effectAt(sent.effects, total);
        return el('li', { class: total === undefined ? 'is-waiting' : '' }, el('strong', {}, name.split(' ')[0]), ' ', total === undefined ? el('span', { class: 'fine' }, 'still to roll') : el('span', { class: 'mono scr-total' }, String(total)), does ? el('span', { class: 'fine' }, ` ${does}`) : null); })))];
  }, { class: 'scr-asked-host' });
}

/* ---- the checks of the scene ---- */

/** At the table a check is two lines, so that all of them are in sight. All the words of it are behind its name (pointing.js). */
const isShort = (S) => fits(S);
const bestOf = (S, c) => { const odds = S.heroes.length ? oddsOf(S.heroes, c.ask, c.dc, getState().tableRules, sources().equipment) : null; return odds && chance(odds.best.p, `${percent(odds.best.p)} ${odds.best.name.split(' ')[0]}`); };
const checkKeys = (S, c, everybody) => [askKey(checkName(c), c.ask, c.dc, { c, everybody }), btn('Odds', () => showOdds(S, c.ask, c.dc), { name: `The odds of ${checkName(c)}` })];
const shortCheck = (S, c, everybody) => el('div', { class: 'scr-check is-short' }, el('div', { class: 'scr-check-head' }, el('strong', {}, nameOf('check', S.found.checks.indexOf(c), checkName(c))), bestOf(S, c), ...checkKeys(S, c, everybody)),
  // What the book says of it, in one line, and at its end the way to write what they learn.
  el('p', { class: 'fine' }, c.cost ? [el('span', { class: 'chip bad' }, 'Failed'), ` ${c.cost.replace(/^On a failed check, (?:the character )?/, '')} `] : null, c.text !== c.cost ? c.text : null),
  learnKey(S, c) ? el('div', { class: 'btnrow' }, learnKey(S, c)) : null, learnLine(S, c));
const longCheck = (S, c, everybody) => el('div', { class: 'scr-check' }, el('div', { class: 'scr-check-head' }, el('strong', {}, nameOf('check', S.found.checks.indexOf(c), checkName(c))), ...checkKeys(S, c, everybody), learnKey(S, c)), oddsLine(S, c.ask, c.dc),
  c.text ? el('p', { class: 'fine' }, c.text) : null, c.cost && c.cost !== c.text ? el('p', { class: 'scr-cost' }, el('span', { class: 'chip bad' }, 'Failed'), ' ', c.cost) : null, learnLine(S, c));
/** `everybody`: on a tab that has no control for whom, it is asked of all. */
export const checkRow = (S, c, everybody = false) => { seen = S; return isShort(S) ? shortCheck(S, c, everybody) : longCheck(S, c, everybody); };

function trapRow(S, t) {
  const row = (name, c, part) => (c ? el('div', {}, el('span', { class: 'eyebrow' }, name), ' ', el('strong', {}, nameOf('check', `${S.found.traps.indexOf(t)}.${part}`, checkName(c))), isShort(S) ? [' ', bestOf(S, c)] : oddsLine(S, c.ask, c.dc),
    ' ', askKey(`${checkName(c)}, ${name.toLowerCase()}`, c.ask, c.dc)) : null);
  return el('div', { class: `scr-check is-trap${isShort(S) ? ' is-short' : ''}` }, el('div', { class: 'scr-pair' }, row('To see it', t.spot, 'spot'), row('To make it safe', t.disarm, 'disarm'), row('Once it goes off', t.save, 'save'),
    t.harm ? el('div', {}, el('span', { class: 'eyebrow' }, 'It does'), ' ', el('strong', {}, t.harm)) : null), fold(`trap:${t.text.slice(0, 40)}`, 'What the book says of it', el('p', { class: 'fine' }, t.text), S.run === false));
}

/** Any check or save the book did not write down: what, how hard, and the same press. */
function anySheet() {
  const options = [...Object.keys(SKILLS).map((k) => [k, k.replace(/^./, (c) => c.toUpperCase())]), ...ABILITIES.map((a) => [`save:${a}`, `${ABILITY_NAMES[a]} save`]), ...ABILITIES.map((a) => [`raw:${a}`, `${ABILITY_NAMES[a]} check`])];
  return askSheet('Another check or save', (close) => {
    const what = el('select', { 'aria-label': 'Which check or save', 'data-keep': 'scr:any:what', onChange: (e) => { form.what = e.target.value; } }, options.map(([id, words]) => el('option', { value: id, selected: id === form.what || null }, words)));
    const dc = el('input', { type: 'text', inputmode: 'numeric', maxlength: '2', value: form.dc, 'data-keep': 'scr:any:dc', 'aria-label': 'The DC', onInput: (e) => { form.dc = e.target.value; } });
    const go = () => {
      const n = /^\s*\d{1,2}\s*$/.test(form.dc) ? Number(form.dc) : null;
      if (!n) { toast('Type the DC as a number', 'warn'); dc.focus(); return; }
      const [kind, id] = form.what.includes(':') ? form.what.split(':') : ['skill', form.what];
      close(true);
      ask(kind === 'save' ? { save: id } : kind === 'raw' ? { ability: id } : { skill: id, ability: SKILLS[id] }, n);
    };
    return [el('label', { class: 'field' }, 'Which', what), el('label', { class: 'field' }, 'DC', dc), fine(`It is asked of ${who === 'all' ? 'everybody' : 'the hero you picked'}, as the checks of the scene are.`),
      el('button', { type: 'button', class: 'act sheet-act', 'data-keep': 'scr:any:go', onClick: go }, canAskPhones() ? 'Ask' : 'Call it')];
  }, 'Never mind');
}

export function checksBox(S) {
  seen = S;
  const { checks, traps } = S.found;
  const kinds = ['cost', 'shut', 'trap-spot', 'trap-disarm', 'trap-trigger', 'trap-harm'];
  const more = [...keptLines(S, 'out', kinds), ...gapList(S, 'out', kinds)];
  const hint = canAskPhones() ? 'Ask sends it to their phones, and their rolls come back here.' : 'No table is open: Call it puts it beside the work, and you type what they rolled.';
  // Its name and its tools share a line, so that every check stays in sight.
  const made = el('section', { class: 'panel rivets scr-box', 'aria-label': 'Checks and saves' }, el('div', { class: 'scr-ask-bar', title: hint }, el('span', { class: 'lvl' }, 'Checks and saves'), whoPick(S),
    btn('Another', () => anySheet(), { keep: 'scr:any:new', name: 'Another check or save' }), btn('Condition', () => markSheet(S), { keep: 'scr:mark:new', name: 'Put a condition on' }),
    canTell() ? btn('Send a die', () => dieSheet(S), { keep: 'scr:die:new', name: 'Send a die to roll' }) : null),
    ...[marksRow(S), checks.map((c) => checkRow(S, c)), traps.length && !isShort(S) ? el('span', { class: 'eyebrow scr-sub' }, traps.length > 1 ? 'Traps' : 'A trap') : null, traps.map((t) => trapRow(S, t)), more].flat(3).filter(Boolean));
  made.classList.add('scr-checks');
  return made;
}

/* ---- the people here ---- */

const FIRST = (p) => String(p.name || '').split(' ')[0];
/** The checks of the scene that name somebody: their first name, or all of it. */
const checksWith = (S, p) => (p.name ? S.found.checks.filter((c) => new RegExp(`\\b(${[p.name, FIRST(p)].map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})\\b`, 'i').test(c.text || '')) : []);

function personRow(S, p) {
  const note = p.notes?.length ? plainLinks(String(p.notes.at(-1))).slice(0, 140) : p.role || '';
  const mine = checksWith(S, p);
  return el('div', { class: 'scr-person', 'data-person': p.id },
    el('div', { class: 'scr-person-head' }, el('div', { class: 'grow' }, personName(S, p), note ? el('span', { class: 'muted fine' }, ` ${note}`) : null),
      btn('Talk', () => { if (readyTalkWith([p.id])) S.go('talk'); else toast('A talk is on already. End it first.', 'warn'); }, { name: `Get a talk ready with ${p.name || 'them'}`, keep: `scr:out:talk:${p.id}` })),
    quickLines(() => ({ key: `npc:${p.id}`, name: p.name, person: p.id, it: { name: p.name, role: p.role, about: (p.notes || []).slice(0, 4).join(' ') } })),
    mine.length ? el('div', { class: 'scr-person-checks' }, mine.map((c) => el('span', {}, el('strong', {}, checkName(c)), ' ', askKey(`${checkName(c)}, with ${p.name}`, c.ask, c.dc)))) : null);
}

export function peopleBox(S) {
  const here = S.found.people.map((id) => S.people.find((p) => p.id === id)).filter(Boolean);
  if (!here.length) return S.run ? null : box('People here', fine('The scene names nobody the World book knows. Link a person in its text, and they stand here with their lines.'));
  const made = box('People here', here.map((p) => personRow(S, p)));
  made.classList.add('scr-people');
  return made;
}

/* ---- the foes of the scene, on their way into a fight ---- */

/** Who may turn on the party here, with the way to put each into the fight. Nothing when the scene has none. */
export function foesBox(S) {
  const foes = foesListed(S);
  if (!foes.length) return null;
  const wait = foes.filter((f) => !f.in && f.n);
  const open = foes.filter((f) => !f.in && !f.n);
  const made = box('Foes here', el('div', { class: 'scr-foes-head' }, fine(wait.length ? 'If it comes to blows, they are a press from the fight.' : open.length ? 'The scene names them and not how many. Say how many.' : 'All of them are in the fight.'),
    wait.length ? btn(wait.length === foes.length ? 'Bring them all in' : 'Bring the rest in', () => fightHands(S).foes(), { kind: 'small', keep: 'scr:out:foes', name: 'Bring the foes of the scene into the fight, on Combat' })
      : open.length ? null : btn('Go to the fight', () => S.go('combat'), { kind: 'small', keep: 'scr:out:fight' })),
  foes.map((f) => el('div', { class: 'scr-foe', 'data-foe': f.m.id }, el('span', { class: 'grow' }, f.n > 1 ? `${f.n} \u00d7 ` : '', nameOf('foe', f.m.id, f.m.name),
    el('span', { class: 'muted fine' }, ` AC ${f.m.ac} \u00b7 HP ${f.m.hp} \u00b7 CR ${f.m.crText ?? f.m.cr ?? '?'}`)),
  f.in ? el('span', { class: 'chip' }, `${f.in} in the fight`) : !f.n ? el('span', { class: 'scr-foe-n' }, [1, 2, 3, 4].map((n) => btn(String(n), () => countFoe(S, f, n), { name: `${n} ${f.m.name}`, keep: `scr:out:foe:${f.m.id}:${n}` }))) : btn('Add', () => foeIn(S, f).then(() => S.redraw()), { name: `Add ${f.n > 1 ? `${f.n} ` : ''}${f.m.name} to the fight`, keep: `scr:out:foe:${f.m.id}` }))));
  made.classList.add('scr-foes');
  return made;
}

/* ---- the helper, with the scene ---- */

/** The helper's field on the tab, and what is asked most at a table. A button says all that it sends. */
export function helperBar(S) {
  return sceneAsk(S, 'out', [
    ['What they notice', 'What do the characters notice first here? Three short things.'],
    ['If they fail', 'Something interesting that happens when a check fails here. Two ideas.'],
    ['A twist', 'One small twist that fits here.'],
    ['Describe it', 'DESCRIBE this place, as they come in']]);
}

/* ---- where the party is in the story ---- */

const nextStep = (q) => stepsOf(q).find((s) => s.text.trim() && s.done !== true)?.text || '';

/** The quests that are open here: of this scene first, then of its chapter, then any. */
export function questsHere(S) {
  if (!S.campaign || !S.scene) return [];
  const open = questsOf(S.campaign).filter((q) => stateOf(q) === 'open');
  const chapter = new Set(S.chapter.scenes.map((p) => p.id));
  const people = new Set(S.found.people);
  const near = (q) => (q.placeId === S.scene.id ? 0 : people.has(q.giverId) ? 1 : chapter.has(q.placeId) ? 2 : 3);
  return open.map((q) => ({ q, near: near(q) })).sort((a, b) => a.near - b.near);
}

/** Story, chapter, scene, and the quest that runs through it: one line over the work. */
export function whereStrip(S) {
  seen = S;       // the first part of the tab that is made: the boxes that paint themselves read the scene as it is now
  if (!S.scene) return null;
  const { top, scenes } = S.chapter;
  const at = scenes.findIndex((p) => p.id === S.scene.id);
  const trail = [S.root?.name, top && top.id !== S.scene.id ? top.name : null].filter(Boolean);
  const quests = questsHere(S);
  const tied = quests.filter((x) => x.near < 3);
  const shown = (tied.length ? tied : quests).slice(0, 2);
  return el('div', { class: 'scr-top' }, el('nav', { class: 'scr-where', 'aria-label': 'Where the party is in the story' },
    el('p', { class: 'scr-trail' }, ...trail.flatMap((name) => [el('span', { class: 'muted' }, name), el('span', { class: 'muted', 'aria-hidden': 'true' }, ' \u203a ')]), el('strong', {}, S.scene.name || 'No name'),
      scenes.length > 1 ? el('span', { class: 'muted fine' }, ` scene ${at + 1} of ${scenes.length}`) : null),
    scenes.length > 1 ? el('ol', { class: 'scr-scenes', 'aria-label': 'The scenes of this chapter' }, scenes.map((p, i) => el('li', {}, el('button', { type: 'button', class: `scr-scene-dot${i === at ? ' is-now' : i < at ? ' is-past' : ''}`,
      'aria-current': i === at ? 'step' : null, 'aria-label': `${i + 1}. ${p.name || 'No name'}${i === at ? ', playing now' : ''}`, title: p.name || null, 'data-keep': `scr:where:${p.id}`,
      onClick: i === at ? null : () => S.pickScene(p.id) }, String(i + 1))))) : null,
    shown.length ? el('p', { class: 'scr-quest' }, shown.map(({ q, near }) => el('span', {}, el('span', { class: 'chip' }, near < 3 ? 'Quest here' : 'Quest'), ' ', el('strong', {}, q.name || 'No name'),
      nextStep(q) ? el('span', { class: 'muted fine' }, ` Next: ${plainLinks(nextStep(q)).slice(0, 80)}`) : null)),
    quests.length > shown.length ? el('span', { class: 'muted fine' }, ` and ${quests.length - shown.length} more`) : null) : null), mapStrip(S), helperBar(S));
}
