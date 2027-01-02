/**
 * The DM's own hands in the fight: a save asked of many, a monster's actions
 * on its line, effects that end, what a boss has left, and foes and dice out
 * of nowhere.
 *
 * The runner draws the order for the DM and for every phone. These are the
 * parts only the DM has, so they are here and a phone never fetches them. The
 * Stage hands this module to runnerPanel() as `desk`; the runner knows
 * nothing of it beyond the three places it asks: top(), row() and build().
 *
 * The one rule for everything here: THE APP PROPOSES, THE DM PRESSES. A roll
 * shows what it would do and changes nobody's hit points. Every answer can
 * be turned over before it is applied.
 */

import { spellLink } from '../../ui/spell-links.js';
import { readyWords } from '../../core/ready.js';
import { hitFirst } from '../../core/twostep.js';
import { el, getState, inWords, sign, toast } from '../../core/store.js';
import * as arena from '../../core/arena.js';
import { derive } from '../../core/derive.js';
import { average, roll, rollOwn } from '../../core/dice.js';
import { cryptoRng } from '../../core/rng.js';
import { CONDITIONS } from '../../core/rules2024.js';
import { DAMAGE_TYPES } from '../../core/engine.js';
import { compendiumWithCustom, dataFile } from '../../core/db.js';
import * as live from '../../core/live.js';
import { settingsOf } from '../../core/tablerules.js';
import * as session from '../../core/session.js';
import * as sfx from '../../core/sfx.js';
import { actionSheet, sheetPrompt } from '../../ui/kit.js';
import { attacksAgainst, conditionRules } from '../../core/conditions.js';
import { bends } from '../../core/laid.js';
import { howItWorks } from '../../core/spellwork.js';
import { oddsDesk } from '../../core/foeodds.js';
import {
  ABILITY_NAMES, BY_THE_DM, QUICK_FOES, auraKeepers, callDamage, callFrom, callWaiting, critsOn, flankGives, foeEdge, heroEvades, tickedOn, ticksFor,
  hitChance, leftToDm, multiattack, readActions, rollEdge, saveMod, spread, timerWords, traitEdge, usualDamage,
} from '../../core/fight.js';
import { castsOf, damageOf, dayUses, resists, spellNamed, spellPuts, sureOf, usesLeft, workOf } from '../../core/foemagic.js';
import * as runner from './runner.js';
import * as lanes from './lanes.js';
import { openDice, rollHidden, rolledList, writeAttack } from './dm-dice.js';
import { marksOf, surpriseLines, wardAgainst } from './marks.js';
import { momentLines } from './ruletables.js';

const fight = runner.state;
const find = (id) => fight.combatants.find((c) => c.id === id) || null;
const isDown = (c) => Number(c.hp) <= 0;
const pct = (p) => `${Math.round(p * 100)}%`;
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
/** The stat block's own words, without the marks that set them in italics. */
const plain = (text) => String(text || '').replace(/[_*]/g, '');

/** A monster by its id, a quick foe's as well. */
export const monsterOf = (id, monsters = []) => (monsters || []).find((m) => m.id === id) || QUICK_FOES.find((m) => m.id === id) || null;

/** The stat block a line stands for: the book's, a homebrew one, or a quick foe's. */
export function statOf(c, monsters = []) {
  if (c.stat) return c.stat;
  return c.monsterId ? monsterOf(c.monsterId, monsters) : null;
}

const heroOf = (c, characters) => (c.kind === 'pc' && (characters || []).find((x) => x.id === c.characterId)) || null;

/* ------------------------------------------------------------------ */
/* players calling a reaction                                          */
/* ------------------------------------------------------------------ */

function reactionLines(redraw) {
  return runner.reactionCalls().map((r) => el('div', { class: 'react-call', role: 'alert', 'data-press': `react|${r.key}` },
    el('strong', {}, `${r.who} calls a reaction`), r.what ? el('span', {}, r.what) : null,
    el('span', { class: 'btnrow' },
      el('button', { class: 'act small', type: 'button', 'aria-label': `${r.who} reacts`,
        onClick: () => { runner.answerReaction(r.key); runner.setReacted(r.id, true); redraw(); } }, 'They react'),
      el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Not now, ${r.who}`,
        onClick: () => { runner.answerReaction(r.key); redraw(); } }, 'Not now'))));
}

/** What a hero has ready stands here until it happens or their next turn begins. */
function readyLines({ characters, redraw }) {
  return runner.readied(characters).map(({ c, r }) => el('div', { class: 'react-call ready-call', role: 'group', 'aria-label': `${c.name} is ready`, 'data-press': `ready|${c.id}|${r.round}` },
    el('span', {}, el('strong', {}, `${c.name} is ready`), ` ${readyWords(r)}${r.lost ? '. Their Concentration broke, and the spell is lost.' : r.now ? '. Now: they roll it.' : ''}`),
    r.now || r.lost ? null : el('span', { class: 'btnrow' }, el('button', { class: 'act small', type: 'button', disabled: Boolean(c.reacted), title: c.reacted ? 'Their Reaction is used' : null, 'aria-label': `${c.name}'s readied action happens`,
      onClick: () => { runner.readyGoes(c, r).then(redraw, (err) => toast(`Not sent: ${err.message || err}`, 'bad')); redraw(); } }, 'It happens'))));
}

/* ------------------------------------------------------------------ */
/* a hit a player rolled                                               */
/* ------------------------------------------------------------------ */

const HITS_SHOWN = 4;
const FOES_SHOWN = 6;

const kindWords = (parts) => parts.map((p) => `${p.amount}${p.type ? ` ${p.type}` : ''}`).join(' and ');

/** Put it on one of them, and say what became of it. */
function strike(hit, c, who, redraw) {
  runner.landHit(hit, c.id).then((res) => {
    if (!res) return;
    const how = res.mitigation ? ` (${res.mitigation.replace('+', ' and ')})` : '';
    toast([`${c.name} takes ${res.landed} from ${who}${how}`, res.downed ? `${c.name} is down` : '',
      res.concentrationDc ? `DC ${res.concentrationDc} Constitution save or ${c.concentrating || 'their spell'} ends` : '']
      .filter(Boolean).join('. '), res.downed ? 'bad' : 'ok');
    sfx.play(sfx.hitOf(hit.parts));
    redraw();
  }, (err) => { toast(`Nothing landed on ${c.name}: ${err.message || err}`, 'bad'); redraw(); });
  redraw();
}

/** The number rolled, large and first, so that it is read before the damage. The words say it again, so a screen reader passes it. */
const seen = (total) => (total === null ? null : el('b', { class: 'roll-seen', 'aria-hidden': 'true' }, String(total)));

/** Half Cover they had from that hit counts with their Armor Class, on the stage. */
const acFor = (hit, c) => runner.nowOf(c).ac + lanes.coverWas(hit.id, c.id);
const coverIn = (hit, c) => (lanes.coverWas(hit.id, c.id) ? ', half cover' : '');
/** Nobody wrote down their Armor Class. */
const acOf = (c) => (noAc(c) ? '?' : runner.nowOf(c).ac);
const noAc = (c) => !Number.isFinite(c.ac) && !(runner.nowOf(c).ac > 0);
/** Does that roll need it? A dart rolls nothing, and a critical hit always lands. */
const sure = (hit) => hit.total === null || hit.crit;
/** Does that roll get past their Armor Class? What rides on an attack nobody knows of is the DM's to say, and so is one on somebody with no Armor Class. */
const gets = (hit, c) => (hit.told?.hit && hit.told.on === c.id) || !hit.ifHit && (sure(hit) || (!noAc(c) && hit.total >= acFor(hit, c)));
// What the DM said of a hit that did not land by it: hit id -> { on: whom it was for, or null for the list of names, at: when }.
const short = new Map();
const SAME_PRESS_MS = 400;     // a double press on a name answers nothing

/** The DM said who it was for. It lands when the roll hits them, and otherwise the line says why not. */
function aimedAt(hit, c, who, redraw) {
  if (gets(hit, c)) { short.delete(hit.id); strike(hit, c, who, redraw); return; }
  short.set(hit.id, { on: c.id, at: performance.now() });
  redraw();
}

/** What is said of a hit that stands at somebody and does not land by itself. */
function whyNot(hit, c) {
  if (hit.ifHit) return `: did the attack it goes with hit ${c.name}?`;
  if (noAc(c)) return `: ${hit.total} to hit. What is the Armor Class of ${c.name}? Nobody wrote one down.`;
  return `: ${hit.total} to hit misses ${c.name}, AC ${acFor(hit, c)}${coverIn(hit, c)}. No damage.`;
}

/** The field for an Armor Class that nobody wrote down. With it the roll is read again. */
function acField(hit, c, who, redraw) {
  const field = el('input', { type: 'number', min: '1', max: '99', 'aria-label': `Armor Class of ${c.name}`, 'data-keep': `ac-of:${c.id}:${hit.id}` });
  const keep = () => {
    const ac = Math.round(Number(field.value));
    if (!(ac >= 1 && ac <= 99)) { field.focus(); return; }
    runner.setAc(c.id, ac);
    aimedAt(hit, c, who, redraw);
  };
  field.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); keep(); } });
  return [field, el('button', { type: 'button', class: 'act small', 'aria-label': `Keep the Armor Class of ${c.name}`, onClick: keep }, 'Keep it')];
}

/** A hit for somebody in particular: one button lands it. When it misses them it does no damage, unless the DM says that it hits after all. */
function aimedLine(hit, c, who, said, redraw) {
  // The second half of a double press on the name lands on one of these, and is no answer.
  const press = (work) => () => { if (performance.now() - (short.get(hit.id)?.at || 0) < SAME_PRESS_MS) return; short.delete(hit.id); work(); };
  const lands = gets(hit, c);
  const asks = !lands && !hit.ifHit && noAc(c);
  const total = runner.hitParts(hit).reduce((n, p) => n + p.amount, 0);
  return el('div', { class: `react-call cast-call hit-call${lands ? '' : ' is-short'}`, role: 'group', 'aria-label': said, 'data-press': `hit|${hit.id}|at|${c.id}` },
    el('span', { class: 'cast-said', role: 'status' }, seen(hit.total), el('strong', {}, said), lands
      ? `: ${hit.total === null ? '' : `${hit.total} to hit${hit.crit ? ', a critical hit' : `, hits AC ${acFor(hit, c)}${coverIn(hit, c)}`}${hit.flank ? `, with Flanking (${hit.flank})` : ''}${(hit.ticks || []).map((t) => `, ${t}`).join('')}. `}${harmOf(hit)}` : whyNot(hit, c)),
    el('span', { class: 'btnrow' }, asks ? acField(hit, c, who, redraw) : null,
      lands ? el('button', { type: 'button', class: 'act', 'data-press': `hit|${hit.id}|${c.id}`, 'data-keep': `land:${hit.id}`, 'aria-label': `Land ${total} on ${c.name}: ${said}`, onClick: press(() => strike(hit, c, who, redraw)) }, `Land ${total} on ${c.name}`) : null,
      el('button', { type: 'button', class: `act small${lands ? ' ghost' : ''}`, 'data-press': `hit|${hit.id}|missed`, 'aria-label': `${said} missed`, onClick: press(() => { runner.answerHits(runner.hitIds(hit)); redraw(); }) }, 'Missed'),
      lands ? null : el('button', { type: 'button', class: 'act ghost small', 'data-press': `hit|${hit.id}|after-all`, 'aria-label': `${said} hits ${c.name} after all`, onClick: press(() => strike(hit, c, who, redraw)) }, hit.ifHit ? 'It hit' : asks ? 'It hits' : 'It hits after all'),
      el('button', { type: 'button', class: 'act ghost small', 'aria-label': `${said} is for somebody else`, onClick: press(() => { short.set(hit.id, { on: null, at: 0 }); redraw(); }) }, 'Somebody else')));
}

/** "8 slashing, and 5 fire with Ember Edge" */
const harmOf = (hit) => [kindWords(hit.parts), ...(hit.riders || []).map((r) => `${kindWords(r.parts)} with ${r.what}`)].join(', and ');

const toldAt = new Map();      // hit id -> when the DM last said of it that it hits or not
/** The roll is in and the damage is not: the number, whom it gets past, and the word that it missed. */
function waitingLine(hit, on, foes, said, reaches, redraw) {
  const over = (on ? [on] : foes.slice(0, FOES_SHOWN)).filter((c) => reaches(c));
  const named = (how) => over.filter((c) => reaches(c) === how).map((c) => `${c.name}, AC ${acFor(hit, c)}${coverIn(hit, c)}`).join('; ');
  const says = hit.told && on ? `${hit.told.hit ? 'hits' : 'misses'} ${on.name}` : [hit.crit ? 'a critical hit' : '', !hit.crit && named('hits') && `hits ${named('hits')}`, !hit.crit && named('misses') && `misses ${named('misses')}`].filter(Boolean).join(', and ');
  const { told } = hit;
  // A second tap of the same press would meet the button that took its place.
  const tell = (c, lands) => () => { if (performance.now() - (toldAt.get(hit.id) || 0) < SAME_PRESS_MS) return; toldAt.set(hit.id, performance.now()); runner.tellHit(hit, c, lands); if (!lands && !told) runner.answerHits(runner.hitIds(hit)); redraw(); };
  const press = (words, c, lands, more = {}) => el('button', { type: 'button', class: `act small${lands ? '' : ' ghost'}`, onClick: tell(c, lands), ...more }, words);
  const open = told ? [] : foes.slice(0, FOES_SHOWN).filter((c) => !on && reaches(c));
  const line = told ? ` Their phone says so.${told.hit ? ' They roll the damage next.' : ''}` : ' Say if it hits. They roll the damage next.';
  return el('div', { class: `react-call cast-call hit-call is-waiting${told ? (told.hit ? '' : ' is-short') : on && reaches(on) === 'misses' ? ' is-short' : ''}`, role: 'group', 'aria-label': said, 'data-press': `hit|${hit.id}|waits` },
    el('span', { class: 'cast-said', role: 'status' }, seen(hit.total), el('strong', {}, said), `: ${hit.total} to hit${says ? `, ${says}` : told ? `, ${told.hit ? 'a hit' : 'a miss'}` : ''}.${line}`),
    el('span', { class: 'btnrow' },
      open.map((c) => press([c.name, el('small', {}, ` ${reaches(c)}${coverIn(hit, c)}`)], c, reaches(c) === 'hits', { 'aria-label': `${said} ${reaches(c)} ${c.name}: tell them`, 'data-press': `hit|${hit.id}|tell|${c.id}` })),
      told?.hit ? null : press(told ? 'Hits after all' : 'It hits', on, true, { class: 'act small ghost', 'aria-label': `${said} hits`, 'data-press': `hit|${hit.id}|hits` }),
      told && !told.hit ? el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Put ${said} away`, onClick: () => { runner.answerHits(runner.hitIds(hit)); redraw(); } }, 'Put away')
        : press('It missed', on, false, { 'aria-label': `${said} missed`, 'data-press': `hit|${hit.id}|missed` })));
}

/** One line for each hit that waits: who was it for? One tap answers, and it lands if it hits them. */
function hitLines({ characters, redraw }) {
  const all = runner.hitsWaiting();
  const foes = fight.combatants.filter((c) => !isDown(c) && sideOf(c) === 'enemy');
  const out = all.slice(0, HITS_SHOWN).map((hit) => {
    const who = heroCalled(hit.characterId, characters);
    const said = `${who}'s ${hit.what}`;
    const reaches = (c) => (hit.total === null || (!sure(hit) && noAc(c)) ? '' : gets(hit, c) ? 'hits' : 'misses');
    // Whom the DM said it was for, or else the foe the player tapped.
    const told = short.get(hit.id);
    const on = told ? find(told.on) : foes.find((c) => c.id === (hit.told?.on || hit.aim));
    if (hit.waits) return waitingLine(hit, on, foes, said, reaches, redraw);
    if (on) return aimedLine(hit, on, who, said, redraw);
    return el('div', { class: 'react-call cast-call hit-call', role: 'group', 'aria-label': said, 'data-press': `hit|${hit.id}` },
      el('span', { class: 'cast-said' }, seen(hit.total), el('strong', {}, said),
        `: ${hit.total === null ? '' : `${hit.total} to hit${hit.crit ? ', a critical hit' : ''}${hit.flank ? `, with Flanking (${hit.flank})` : ''}${(hit.ticks || []).map((t) => `, ${t}`).join('')}, `}${harmOf(hit)}${hit.ifHit ? ', only if the attack hit' : ''}`),
      el('span', { class: 'btnrow' },
        foes.slice(0, FOES_SHOWN).map((c) => el('button', { type: 'button',
          class: `act small${reaches(c) === 'misses' ? ' ghost' : ''}`, 'aria-label': `${said} ${reaches(c) === 'misses' ? 'was for' : 'lands on'} ${c.name}${reaches(c) === 'misses' ? ', and misses' : ''}`, 'data-press': `hit|${hit.id}|${c.id}`,
          onClick: () => aimedAt(hit, c, who, redraw) }, c.name, reaches(c) ? el('small', {}, ` ${reaches(c)}${coverIn(hit, c)}`) : null)),
        el('button', { type: 'button', class: 'act ghost small', 'aria-label': `${said} is for somebody else`, onClick: async () => {
          const others = fight.combatants.filter((c) => !foes.slice(0, FOES_SHOWN).includes(c));
          const id = await actionSheet({ title: `Who was ${said} for?`,
            actions: others.map((c) => ({ id: c.id, label: `${c.name}${isDown(c) ? ', down' : ''}${reaches(c) === 'misses' ? ', misses' : ''}` })) });
          if (id && find(id)) aimedAt(hit, find(id), who, redraw);
        } }, 'Somebody else'),
        el('button', { type: 'button', class: 'act ghost small', 'aria-label': `${said} missed`,
          onClick: () => { runner.answerHits(runner.hitIds(hit)); redraw(); } }, 'Missed')));
  });
  const more = all.length - out.length;
  if (all.length > 1) {
    out.push(el('div', { class: 'btnrow' }, more ? el('span', { class: 'muted fine' }, `${plural(more, 'more hit waits', 'more hits wait')}.`) : null,
      el('button', { type: 'button', class: 'act ghost small',
        onClick: () => { runner.answerHits(all.flatMap(runner.hitIds)); redraw(); } }, `Put all ${all.length} hits away`)));
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* a cast that asks for a save                                         */
/* ------------------------------------------------------------------ */

const heroCalled = (id, characters) => (id && ((characters || []).find((x) => x.id === id)?.name
  || fight.combatants.find((c) => c.characterId === id)?.name)) || 'A player';

// The book of spells and what reads it, fetched when the first cast waits:
// most fights open without them.
let book = null;

// The spells that lay an effect on somebody: { [spell id]: { key, spec, onFail } }.
let laying = null;
const readLaying = () => import('../../core/giving.js').then(async (m) => {
  const all = Object.entries(await m.catalogue()).filter(([, spec]) => spec.spell);
  laying = new Map(all.map(([key, spec]) => [spec.spell, { key, spec, onFail: m.byTheSave(key, spec) }]));
});
function gives(spellId, redraw) {
  if (!laying) {
    laying = new Map();
    readLaying().then(redraw, () => { laying = null; });
  }
  return (spellId && laying?.get(spellId)) || null;
}
const condsOf = (spec) => (spec.rules || []).filter((r) => r.type === 'condition').map((r) => r.condition);

/**
 * What whoever fails this form's save gets from the caster, or null: { key,
 * name, conds, act, by, level, held }. Only of a spell whose failed save is the
 * effect, and not when the DM took the tick away.
 */
function laysOf(d, redraw) {
  const from = d.open ? d.open.act && { spellId: d.open.ask.spellId, act: d.open.act, by: d.open.characterId, level: d.open.level } : d.cast;
  const it = from && gives(from.spellId, redraw);
  if (!it?.onFail) return null;
  const { spec, key } = it;
  const level = Math.max(spec.level || 0, from.level || 0);
  return { key, name: spec.name, conds: condsOf(spec), act: from.act || null, by: from.by, ...(level ? { level } : {}), ...(spec.only ? { only: spec.only } : {}),
    held: Boolean(spec.concentration) && !(spec.freeFrom && level >= spec.freeFrom) };
}

/** The DC on the caster's own sheet, when it is another than the one asked with. */
function sheetDc(open, characters, sources, redraw) {
  if (!book) {
    book = {};
    Promise.all([compendiumWithCustom('spells'), import('../../core/heroacts.js')])
      .then(([spells, { castingFor }]) => { book = { spells, castingFor }; redraw(); }, () => { book = null; });
  }
  const hero = (characters || []).find((x) => x.id === open.characterId);
  const spell = hero && book?.spells?.find((s) => s.id === open.ask.spellId);
  const dc = spell && book.castingFor(derive(hero, sources), spell)?.saveDc;
  return Number.isFinite(dc) && dc !== open.ask.dc ? dc : null;
}

/** One line for each cast that waits, until the DM asks for its save or says there is none. */
function castLines({ characters, sources, redraw }) {
  const busy = runner.callShown() || draft ? 'One save is asked at a time: finish this one first.' : null;
  return runner.castsWaiting().filter((open) => open.id !== draft?.open?.id).map((open) => {
    gives(open.ask.spellId, redraw);
    const who = heroCalled(open.characterId, characters);
    const { save, dc, targets } = open.ask;
    const did = open.feature ? 'used' : 'cast';
    const other = sheetDc(open, characters, sources, redraw);
    return el('div', { class: 'react-call cast-call', role: 'group', 'aria-label': `${open.spell}, ${did} by ${who}`, 'data-press': `cast|${open.id}` },
      el('span', { class: 'cast-said' }, el('strong', {}, `${who} ${did} `, open.feature ? open.spell : spellLink(open.spell, open.id)),
        `${open.early ? ' before the fight' : ''}: ${save.toUpperCase()} save DC ${dc}${targets ? `, ${plural(targets, 'target')}` : ''}`,
        other ? el('small', {}, ` ${who}'s sheet says DC ${other} now.`) : null,
        busy ? el('small', {}, ` ${busy}`) : null),
      el('span', { class: 'btnrow' },
        el('button', { class: 'act small', type: 'button', disabled: Boolean(busy), title: busy,
          'aria-label': `Ask for the save against ${open.spell}, ${did} by ${who}`,
          onClick: () => askFor(open, redraw) }, 'Ask for the save'),
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Nothing to ask for ${open.spell}, ${did} by ${who}`,
          onClick: () => { runner.answerCast(open.id); redraw(); } }, 'Nothing to ask')));
  });
}

/** What became of a cast that is seen to and stands open on its caster's sheet. */
function owedWords(who, { spell, ended }) {
  const close = 'Their sheet still asks who has it: "Give it", then "Nobody".';
  const { failed = null, names = [], has = [], never = [] } = ended || {};
  if (has.length) return `${who}'s ${spell}: the save put ${names.join(' and ')} on ${has.join(', ')}. ${close}`;
  if (failed && !failed.length) return `Nobody failed the save against ${who}'s ${spell}: it is spent, and nobody has it. ${close}`;
  if (failed?.length && failed.every((x) => never.includes(x))) {
    return `${who}'s ${spell}: ${failed.join(', ')} failed and cannot be ${names.join(' or ')}, so nobody has it. ${close}`;
  }
  return `${who}'s ${spell} is paid for, and nobody has it yet. ${failed ? `Failed: ${failed.join(', ')}. ` : ''}Their sheet has "Give it".`;
}
const owedLines = ({ characters, redraw }) => runner.castsOwed().map((x) => {
  const who = heroCalled(x.characterId, characters);
  return el('div', { class: 'btnrow cast-owed', 'data-press': `owed|${x.id}` }, el('span', { class: 'fine' }, owedWords(who, x)),
    el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Put away what became of ${x.spell}, cast by ${who}`,
      onClick: () => { runner.putCastAway(x.id); redraw(); } }, 'Put it away'));
});

/** The fight's own form, filled in. Nobody is ticked unless it can only be them, or the player aimed at them. */
function askFor(open, redraw) {
  const foes = fight.combatants.filter((c) => !isDown(c) && sideOf(c) === 'enemy');
  const { save, dc, half, damage = [], targets } = open.ask;
  const aimed = foes.filter((c) => c.id === open.aim).map((c) => c.id);
  const caster = fight.combatants.find((c) => c.kind === 'pc' && c.characterId === open.characterId);
  const spell = (spellBook.spells || getState().compendium?.spells || []).find((s) => s.id === open.ask.spellId);
  ask({ open, ...(caster && spell ? { burst: { by: caster.id, text: spell.text, range: arena.spellFeet(spell.range) } } : {}), ability: save, dc: String(dc), half: half === true, burstAt: aimed[0] || '', label: open.spell,
    parts: damage.map((p) => ({ damage: String(p.amount), type: p.type || '' })),
    targets: new Set(targets && foes.length <= targets ? foes.map((c) => c.id) : aimed) }, redraw);
}

/* ------------------------------------------------------------------ */
/* a save, asked of many                                               */
/* ------------------------------------------------------------------ */

// The form while it is being filled in. All of it is kept here: another save
// can come back to the desk, and the form is not drawn until that is done.
let draft = null;
let drafts = 0;               // each form has fields of its own: what was typed in one is not for the next
const newDraft = (more = {}) => ({ n: (drafts += 1), fight: fight.fightId, ability: 'dex', targets: new Set(), dc: '', parts: null, typed: {}, puts: [''], ends: '', by: null,
  half: true, label: '', said: false, open: null, cast: null, lay: true, repeats: false, next: null, burst: null, burstAt: '', cover: true, ...more });
const MOST_KINDS = 3;

/** When a condition ends, as the form has it: "end|self|10". `by` is whoever lays it. */
const endsOf = (ends, by) => (ends ? `${ends.at}|${ends.whose === 'source' ? by : 'self'}|${ends.turns}` : '');

/** What a failed save puts on them, as failureDoes() and spellPuts() have it, for the form. */
const putsOf = (puts, by) => (puts ? { puts: puts.names, ends: endsOf(puts.ends, by), repeats: Boolean(puts.again) && !puts.again.next, next: puts.again?.next || null } : {});

/** Start asking, filled in from a monster's own action when there is one. */
export function askSave(more = {}, redraw) { ask(more, redraw); }
function ask(more = {}, redraw) {
  if (fight.call) {
    toast(`Another save is open${fight.call.label ? `, against ${fight.call.label}` : ''}. Apply it or drop it first.`, 'warn');
    return;
  }
  draft = newDraft(more);
  const inside = draft.burst && lanes.blast(draft.burst, draft.burstAt || null);
  if (inside) draft.targets = new Set(inside.ids);
  redraw();
  queueMicrotask(() => document.querySelector('.call-form [data-keep^="call:dc"]')?.focus());
}

// Who stands within 10 feet of one with an aura, as the DM said it: it holds
// for the fight, for every save and attack, until they say otherwise. It is in the
// fight (`near`), so another window of the DM's has it too. No phone is told where a foe stands.
// With two of them "near" is near one, and nobody said which: when one of
// those falls or cannot act, it has to be said again.
/** Those with an aura who could help this one now: [{ id, name, side }]. */
const keepersOf = (c, monsters) => {
  const all = auraKeepers(fight.combatants, (x) => statOf(x, monsters), runner.lain);
  return all.some((k) => k.id === c.id) ? [] : all.filter((k) => k.side === sideOf(c));
};
// On the stage the feet say it, until the DM does. NOT_NEAR is a word no row has for an id: near nobody, whatever the feet say.
const NOT_NEAR = 'none';
const besideKeeper = (id, monsters) => Boolean(find(id)) && keepersOf(find(id), monsters).some((k) => lanes.besideNow(find(id), find(k.id)));
function nearNow(monsters) {
  const said = Object.entries(fight.near).filter(([id, was]) => {
    const now = find(id) && keepersOf(find(id), monsters).map((k) => k.id);
    return now && was.every((k) => now.includes(k));
  }).map(([id]) => id);
  return [...said, ...fight.combatants.map((c) => c.id).filter((id) => !fight.near[id] && besideKeeper(id, monsters))];
}
function turnNear(id, monsters) {
  const { [id]: was, ...others } = fight.near;
  fight.near = !nearNow(monsters).includes(id) ? { ...others, [id]: keepersOf(find(id), monsters).map((k) => k.id) }
    : besideKeeper(id, monsters) ? { ...others, [id]: [NOT_NEAR] } : others;
}

const sideOf = (c) => (c.side === 'enemy' ? 'enemy' : 'ally');

/* ------------------------------------------------------------------ */
/* the chances the players are shown                                   */
/* ------------------------------------------------------------------ */

// The spells, and what they do in numbers: a big file that only this asks for, so
// it comes once a fight is on, and the fight goes out again when it is here. Asked
// for in every fight anew, and when a spell of the table's own was saved meanwhile.
let spellBook = { fight: null, reading: null, spells: null, numbers: null };
let spellNews = 0;
live.subscribe(['custom-spells'], () => {
  spellNews += 1;
  spellBook.fight = null;
  if (fight.started && spellBook.numbers) readSpells();
});
function readSpells() {
  if (spellBook.fight === fight.fightId || spellBook.reading) return;
  const { fightId } = fight;
  const news = spellNews;
  spellBook.reading = Promise.all([compendiumWithCustom('spells'), dataFile('spell-mechanics.json'), readLaying()])
    .then(([spells, { mechanics }]) => { spellBook = { fight: news === spellNews ? fightId : null, reading: null, spells, numbers: mechanics }; return runner.publish(); })
    // The next redraw asks again.
    .catch(() => { spellBook.reading = null; });
}

/** core/foeodds.js, handed this page's fight: the same Armor Class, stat block and edge a roll here goes by. */
const chances = oddsDesk();
runner.oddsBy({
  forget: chances.forget,
  work(now, { monsters, ...about }) {
    readSpells();
    return chances.work(now, { ...about, spells: spellBook.spells, numbers: spellBook.numbers, inAura: nearNow(monsters), cover: lanes.isOn(),
      ready: Boolean(spellBook.numbers && monsters?.length), lain: runner.lain, acOf: (c) => runner.nowOf(c).ac, hasCover: lanes.coverSaid,
      statOf: (c) => statOf(c, monsters), modOf: saveMod });
  },
});

/** Ask, and roll at once for everybody the app rolls for. */
function openSave(spec, monsters) {
  const stat = (c) => statOf(c, monsters);
  runner.openCall(spec, (c) => saveMod(stat(c), spec.ability), (c, call) => foeEdge(c, call, { rows: fight.combatants, statOf: stat, lain: runner.lain }));
}

/** Who of those ticked has Half Cover from what asks for this save: ids. Only a Dexterity save has any use of it. */
function coveredNow(least = 2) {
  const { burst, burstAt, targets } = draft;
  if (!burst || draft.ability !== 'dex') return [];
  const it = lanes.blast(burst, burstAt || null);
  return it ? [...targets].filter((id) => find(id) && it.coverFor(id) >= least) : lanes.covered(burst.by, burst.text, [...targets], least);
}
const listed = (ids) => inWords(ids.map((id) => find(id)?.name).filter(Boolean));
/** On the stage: where it bursts, who stands in it, and who of them is a friend of whoever makes it. */
function burstLines(redraw) {
  const { burst, burstAt } = draft;
  const it = burst && lanes.blast(burst, burstAt || null);
  const cover = coveredNow();
  if (!it && !cover.length) return null;
  const box = el('div', { class: 'call-burst', role: 'group', 'aria-label': 'Where it bursts' });
  if (it) {
    const { shape, ft, range } = it.area;
    const where = el('select', { 'aria-label': range ? 'Where it bursts' : 'Which way it goes', 'data-keep': `call:burst:${draft.n}`,
      onChange: (e) => { draft.burstAt = e.target.value; draft.targets = new Set(lanes.blast(burst, e.target.value || null)?.ids || []); redraw(); } },
    el('option', { value: '' }, 'where it does best'),
    fight.combatants.filter((c) => c.id !== burst.by && !isDown(c)).map((c) => el('option', { value: c.id, selected: c.id === burstAt || null }, `${range ? 'at' : 'towards'} ${c.name}`)));
    const safe = it.friends.length ? lanes.sparing(burst.by) : [];
    box.append(el('label', {}, `${ft}-foot ${shape[0].toUpperCase()}${shape.slice(1)}`, where),
      el('p', { class: 'fine' }, it.ids.length ? `In it, from where they stand: ${listed(it.ids)}.` : 'Nobody it is meant for stands in reach of it.',
        it.far ? ` That is farther than its ${range} feet.` : ''),
      it.friends.length ? el('p', { class: 'fine is-bad' }, el('strong', {}, `Friends inside: ${listed(it.friends)}.`), safe.length ? ` ${inWords(safe)} may keep some of them safe: untick those.` : '') : null);
  }
  if (cover.length) {
    box.append(el('label', { class: 'check' }, el('input', { type: 'checkbox', checked: draft.cover || null, 'data-keep': `call:cover:${draft.n}`, onChange: (e) => { draft.cover = e.target.checked; } }),
      coveredNow(5).length ? `Cover, +2 on the save and +5 for ${listed(coveredNow(5))}: ${listed(cover)}` : `Half Cover, +2 on the save: ${listed(cover)}`));
  }
  return box;
}

function callForm({ characters, monsters, redraw }) {
  const box = el('div', { class: 'call call-form', role: 'group', 'aria-label': 'Call for a save' });
  box.append(el('h4', {}, draft.label ? `A save against ${draft.label}` : 'Call for a save'));

  box.append(el('div', { class: 'btnrow call-ability', role: 'group', 'aria-label': 'Which save' },
    Object.entries(ABILITY_NAMES).map(([id, name]) => el('button', { type: 'button', class: 'pick',
      'aria-pressed': String(draft.ability === id), 'aria-label': name,
      onClick: () => { draft.ability = id; redraw(); } }, name.slice(0, 3)))));

  // What was typed goes before what the form was filled in with.
  const { typed } = draft;
  const kept = (key, was) => ({ value: typed[key] ?? was, onInput: (e) => { typed[key] = e.target.value; } });
  const dc = el('input', { type: 'number', min: '1', max: '40', ...kept('dc', draft.dc), placeholder: '13',
    'data-keep': `call:dc:${draft.n}`, 'aria-label': 'DC' });
  // A line for each kind of damage: fire and radiant are resisted apart.
  const kinds = (draft.parts?.length ? draft.parts : [{ damage: '', type: '' }]).slice(0, MOST_KINDS).map((p, i) => {
    const nth = i ? ` ${i + 1}` : '';
    return { damage: el('input', { type: 'number', min: '0', ...kept(`damage${i}`, p.damage), placeholder: 'none',
      'data-keep': `call:damage${i || ''}:${draft.n}`, 'aria-label': `Damage on a failure${nth}` }),
    type: el('select', { onInput: (e) => { typed[`type${i}`] = e.target.value; }, 'data-keep': `call:type${i || ''}:${draft.n}`, 'aria-label': `Damage type${nth}` },
      el('option', { value: '' }, 'untyped'),
      ...DAMAGE_TYPES.map((t) => el('option', { value: t, selected: (typed[`type${i}`] ?? p.type) === t || null }, t))) };
  });
  const half = el('input', { type: 'checkbox', checked: draft.half || null });
  const said = el('input', { type: 'checkbox', checked: draft.said || null, 'data-call': 'said' });
  half.addEventListener('change', () => { draft.half = half.checked; });
  said.addEventListener('change', () => { draft.said = said.checked; });
  box.append(el('div', { class: 'call-line' },
    el('label', {}, 'DC', dc), el('label', {}, 'Damage on a failure', kinds[0].damage), el('label', {}, 'Type', kinds[0].type)),
  ...kinds.slice(1).map((k) => el('div', { class: 'call-line' },
    el('label', {}, 'And damage of another kind', k.damage), el('label', {}, 'Type', k.type))),
  el('div', { class: 'call-line' },
    el('label', { class: 'check' }, half, 'Half on a save'),
    session.isOpen() ? el('label', { class: 'check' }, said, 'Tell the players the DC') : null));

  // What a failure does besides. Two, where the monster's own text has two.
  const taken = draft.puts;
  const conds = taken.map((was, i) => el('select', { 'data-keep': `call:cond${i || ''}:${draft.n}`,
    'aria-label': `Condition on a failure${i ? ` ${i + 1}` : ''}`,
    onChange: (e) => { taken[i] = e.target.value; draft.next = null; if (e.target.value) draft.lay = false; redraw(); } },
  el('option', { value: '' }, 'none'),
  ...CONDITIONS.filter((x) => x !== 'Exhaustion').map((x) => el('option', { value: x, selected: x === was || null }, x))));
  const by = find(draft.by);
  const ends = el('select', { 'data-keep': `call:ends:${draft.n}`, 'aria-label': 'When the condition ends',
    onChange: (e) => { draft.ends = e.target.value; } },
  [['', 'until removed'], ['end|self|1', 'end of their next turn'], ['start|self|1', 'start of their next turn'],
    ...(by ? [[`end|${by.id}|1`, `end of the next turn of ${by.name}`], [`start|${by.id}|1`, `start of the next turn of ${by.name}`]] : []),
    ['end|self|10', 'a minute (10 of their turns)']]
    .map(([v, words]) => el('option', { value: v, selected: v === draft.ends || null }, words)));
  box.append(el('div', { class: 'call-line' }, conds.map((c, i) => el('label', {}, i ? 'And' : 'Condition on a failure', c)),
    taken.some(Boolean) ? el('label', {}, 'It ends', ends) : null,
    taken.some(Boolean) && !draft.next ? el('label', { class: 'check' }, el('input', { type: 'checkbox', checked: draft.repeats || null, 'data-keep': `call:repeats:${draft.n}`,
      onChange: (e) => { draft.repeats = e.target.checked; } }), 'They save again at the end of each of their turns') : null));
  if (draft.next) {
    box.append(el('p', { class: 'fine' }, `At the end of their next turn they save again, and a second failure is ${draft.next.names.join(' and ')}.`));
  }
  const lays = laysOf(draft, redraw);
  if (lays) {
    const from = draft.open ? heroCalled(draft.open.characterId, characters) : find(lays.by)?.name || 'its caster';
    box.append(el('div', { class: 'call-line' }, el('label', { class: 'check' }, el('input', { type: 'checkbox', checked: draft.lay || null, 'data-keep': `call:lays:${draft.n}`,
      onChange: (e) => { draft.lay = e.target.checked; if (draft.lay) draft.puts = ['']; redraw(); } }),
    `Whoever fails has ${lays.name} from ${from}${lays.conds.length ? `: ${lays.conds.join(' and ')}` : ''}`)));
  } else if (draft.open && gives(draft.open.ask.spellId, redraw)) {
    box.append(el('p', { class: 'fine' }, `${heroCalled(draft.open.characterId, characters)} says on their phone who has ${draft.open.spell}, and it is put on them there.`));
  }

  // Who is asked. The quick picks cover a breath and a fireball; the names
  // are for the one who was standing behind the pillar.
  const up = fight.combatants.filter((c) => !isDown(c));
  // A fireball does not pass over the dying. Only by name: nobody means them by "Everyone".
  const fallen = fight.combatants.filter((c) => isDown(c) && c.kind === 'pc');
  const pick = (label, list) => el('button', { class: 'act ghost small', type: 'button',
    onClick: () => { draft.targets = new Set(list.map((c) => c.id)); redraw(); } }, label);
  const groups = new Map();
  for (const c of up) if (c.group) groups.set(c.group, [...(groups.get(c.group) || []), c]);
  box.append(el('div', { class: 'btnrow call-picks' },
    el('span', { class: 'call-ask' }, 'Who'),
    pick('Every foe', up.filter((c) => sideOf(c) === 'enemy')),
    pick('Every hero and ally', up.filter((c) => sideOf(c) === 'ally')),
    pick('Everyone', up), pick('No one', [])));
  box.append(el('div', { class: 'btnrow call-who', role: 'group', 'aria-label': 'Who makes the save' },
    [...up, ...fallen].map((c) => el('button', { class: 'pick', type: 'button', 'aria-pressed': String(draft.targets.has(c.id)),
      onClick: () => {
        if (draft.targets.has(c.id)) draft.targets.delete(c.id); else draft.targets.add(c.id);
        redraw();
      } }, fallen.includes(c) ? `${c.name}, down` : c.name))));

  const burst = burstLines(redraw);
  if (burst) box.append(burst);

  // An aura helps whoever stands near, and the board has no scale.
  const stat = (c) => statOf(c, monsters);
  const beside = up.filter((c) => keepersOf(c, monsters).length);
  if (beside.length) {
    const words = `Who is within 10 feet of ${auraKeepers(up, stat, runner.lain).map((k) => k.name).join(' or ')}?`;
    box.append(el('div', { class: 'btnrow call-who call-near', role: 'group', 'aria-label': words },
      el('span', { class: 'call-ask' }, words),
      beside.map((c) => el('button', { class: 'pick', type: 'button', 'aria-pressed': String(nearNow(monsters).includes(c.id)),
        'aria-label': `${c.name} is within 10 feet`,
        onClick: () => { turnNear(c.id, monsters); redraw(); } }, c.name))));
  }

  box.append(el('div', { class: 'btnrow' },
    el('button', { class: 'act', type: 'button', disabled: !draft.targets.size,
      onClick: () => {
        const parts = kinds.map((k) => ({ amount: Number(k.damage.value) || 0, type: k.type.value || null }));
        const targets = [...draft.targets];
        const inAura = nearNow(monsters);
        const names = taken.filter(Boolean);
        const [at, whose, turns] = draft.ends.split('|');
        // What the DM typed over holds, for a cast as for any other.
        const spec = { ...(draft.open ? callFrom(draft.open, { targets, inAura }) : { label: draft.label, targets, inAura }),
          ability: draft.ability, dc: Number(dc.value) || 13, half: half.checked, showDc: said.checked,
          puts: names.length ? { names, ends: draft.ends ? { at, whose, turns: Number(turns) } : null,
            ...(draft.next ? { again: { next: draft.next } } : draft.repeats ? { again: { next: null } } : {}) } : null,
          lays: draft.lay ? laysOf(draft, redraw) : null,
          ...(draft.again ? { again: draft.again } : {}),
          ...(draft.parts ? { parts } : { damage: parts[0].amount || null, type: parts[0].type }) };
        if (draft.cover) { spec.cover = coveredNow(); spec.deep = coveredNow(5); }
        openSave(spec, monsters);
        if (draft.spends) spend(draft.spends);
        draft = null;
        redraw();
      } }, draft.targets.size ? `Ask ${draft.targets.size}` : 'Ask'),
    el('button', { class: 'act ghost', type: 'button', onClick: () => { draft = null; redraw(); } }, 'Cancel')));
  return box;
}

/** How one answer reads, to the DM. */
function answerWords(call, a) {
  if (!a) return 'has not answered';
  const how = { hand: 'real dice', player: 'their phone', app: null, dm: null }[a.by];
  const by = [how, a.why].filter(Boolean).join(', ');
  const total = Number.isFinite(a.total) ? `${a.total}${by ? `, ${by}` : ''}: ` : a.why ? `${a.why}: ` : '';
  return `${total}${a.pass ? 'made it' : 'failed'}`;
}

function callPanel({ characters, sources, monsters, redraw }) {
  const call = runner.callShown();
  const busy = runner.isApplying();
  const waiting = callWaiting(call);
  // What Apply does is this save with these answers, whatever else moves in the fight.
  const box = el('div', { class: 'call call-open', role: 'group', 'aria-label': 'The save being asked',
    'data-press': JSON.stringify(['save', call.id, call.targets, call.answers]) });
  const kinds = call.parts?.length > 1 ? call.parts.map((p) => `${p.amount} ${p.type || 'untyped'}`).join(' and ')
    : `${call.damage}${call.type ? ` ${call.type}` : ''}`;
  const puts = call.puts ? `${call.puts.names.join(' and ')} on a failure` : call.lays ? `${call.lays.name} on a failure` : call.again ? `${call.again.label} is over for who makes it` : null;
  const hurts = call.damage ? `${kinds}${call.half ? ', half on a save' : ', none on a save'}` : null;
  box.append(el('h4', {}, `${ABILITY_NAMES[call.ability]} save, DC ${call.dc}${call.label ? `: ${call.label}` : ''}`),
    el('p', { class: 'muted fine' }, [hurts, puts, session.isOpen()
      ? (call.showDc ? 'The players were told the DC.' : 'The players see which save, and not the DC.') : null]
      .filter(Boolean).join(' · ')));
  if (BY_THE_DM[call.from?.spellId]) {
    box.append(el('p', { class: 'fine call-words' }, `The spell says: "${BY_THE_DM[call.from.spellId]}" Say who made it, or roll for them.`));
  }
  const stat = (x) => statOf(x, monsters);
  const about = { rows: fight.combatants, statOf: stat, lain: runner.lain };

  const list = el('ul', { class: 'call-list' });
  for (const id of call.targets) {
    const c = find(id);
    if (!c) continue;
    const a = call.answers[id];
    // A hero's bonus is on their sheet, with what hampers them, and so is Evasion.
    const hero = heroOf(c, characters);
    const sheet = hero && derive(hero, sources);
    const evades = Boolean(sheet) && heroEvades(call, sheet);
    const takes = callDamage(call, id, { evades });
    const line = el('li', { class: `call-one${a ? (a.pass ? ' is-made' : ' is-failed') : ' is-waiting'}`,
      'data-press': JSON.stringify(['save', call.id, id, a || null]) },
      el('strong', {}, c.name),
      el('span', { class: 'call-said' }, c.kind === 'pc' && !a && session.isOpen()
        ? 'asked on their phone' : answerWords(call, a)),
      takes === null ? null : el('span', { class: 'call-takes' }, 
        `${takes ? `takes ${takes}` : 'takes nothing'}${evades ? ' (Evasion)' : ''}`));
    const acts = el('span', { class: 'btnrow' });
    const resist = c.kind === 'pc' ? null : resists(c, stat(c));
    if (a && !a.pass && resist?.left > 0) {
      acts.append(el('button', { class: 'act small', type: 'button', 'aria-label': `${c.name} uses Legendary Resistance`, title: 'It makes the save after all, and one use is gone',
        onClick: () => { runner.resistCall(id, resist.use); redraw(); } }, `Legendary Resistance, ${resist.left} left`));
    }
    if (!a) {
      // The app can roll for anybody whose bonus it knows.
      const save = sheet?.saves?.[call.ability] || null;
      const mod = hero ? save?.mod : saveMod(stat(c), call.ability);
      if (save?.fails) {
        acts.append(el('span', { class: 'muted fine' }, 'cannot make this save'));
      } else if (Number.isFinite(mod)) {
        acts.append(el('button', { class: 'act small', type: 'button', 'aria-label': `Roll for ${c.name}`,
          onClick: () => {
            // A hero's sheet has counted their conditions and their rules already.
            const r = save ? rollOwn(save, {}, cryptoRng('save')) : rollEdge(foeEdge(c, call, about), mod, cryptoRng('save'));
            runner.answerCall(id, { total: r.total, nat: r.nat, by: 'app', ...(save ? {} : { faces: r.faces, why: r.why }) });
            redraw();
          } }, `Roll ${sign(mod)}`));
      }
      acts.append(
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `${c.name} made it`,
          onClick: () => { runner.decideCall(id, true); redraw(); } }, 'Made it'),
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `${c.name} failed`,
          onClick: () => { runner.decideCall(id, false); redraw(); } }, 'Failed'));
    } else {
      acts.append(el('button', { class: 'act ghost small', type: 'button',
        'aria-label': `Turn it over for ${c.name}`, title: a.resisted ? 'It gets its use of Legendary Resistance back' : 'A reroll, or your own ruling',
        onClick: () => { if (a.resisted) runner.resistCall(id, resist.use, false); else runner.decideCall(id, !a.pass); redraw(); } }, a.pass ? 'Fails after all' : 'Makes it after all'));
    }
    // Legendary Resistance is counted, and has a button while there is one left.
    const yours = c.kind === 'pc' ? [] : leftToDm(c, call, about).filter((x) => !resist || !x.startsWith(resist.use.name));
    if (a && !a.pass && resist && resist.left <= 0) line.append(el('span', { class: 'call-yours' }, 'Its Legendary Resistance is used up'));
    if (yours.length) line.append(el('span', { class: 'call-yours' }, `Yours to settle: ${yours.join(', ')}`));
    const names = (call.puts?.names || call.lays?.conds || []).filter((n) => runner.cannotHave(c, stat(c)).includes(n.toLowerCase()));
    if (runner.notForIt(call.lays, c, stat(c))) line.append(el('span', { class: 'call-yours' }, `${call.lays.name} is only for a ${call.lays.only}, and does nothing to ${c.name}`));
    if (names.length) line.append(el('span', { class: 'call-yours' }, `${c.name} cannot be ${names.join(' or ')}`));
    // What is being applied is not changed any more.
    if (!a || !busy) line.append(acts);
    list.append(line);
  }
  box.append(list);

  const ready = call.targets.length - waiting.length;
  const foot = el('div', { class: 'btnrow' });
  foot.append(el('button', { class: 'act', type: 'button', disabled: !ready || busy,
    onClick: () => {
      // Drawn again when the fight is at the table: the save is off the desk
      // before the sheets are written.
      runner.applyCall(stat, redraw).then((done) => {
        if (!done) return;
        if (!done.length) { redraw(); return; }
        const failed = done.filter((d) => !d.pass).map((d) => d.name);
        const fell = done.filter((d) => d.downed).map((d) => d.name);
        const some = (names) => (names.length > 6 ? `${names.slice(0, 5).join(', ')} and ${names.length - 5} more` : names.join(', '));
        const made = done.length - failed.length;
        const never = done.filter((d) => d.puts?.never.length);
        const said = [failed.length ? `Failed: ${some(failed)}. ${made} made it` : made === 1 ? `${done[0].name} made it` : `All ${made} made it`,
          ...(call.puts?.names || []).map((name) => { const n = done.filter((d) => d.puts?.got.includes(name)).length; return n && `${name}: ${n}`; }),
          ...(call.lays && done.some((d) => d.laid) ? [`${call.lays.name}: ${done.filter((d) => d.laid).length}`] : []),
          ...done.filter((d) => d.ends).map((d) => `${d.ends} is over for ${d.name}`),
          ...never.map((d) => `${d.name} cannot be ${d.puts.never.join(' or ')}`),
          fell.length && `Down: ${fell.length > 4 ? `${fell.slice(0, 3).join(', ')} and ${fell.length - 3} more` : fell.join(', ')}`,
          ...done.filter((d) => d.healed > 0).map((d) => `${d.name} regains ${d.healed}`),
          ...done.filter((d) => d.stays).map((d) => (d.stays.saved
            ? `${d.name} stays up at 1: Undead Fortitude, ${d.stays.total} against DC ${d.stays.dc}`
            : `Undead Fortitude did not hold ${d.name}: ${d.stays.total} against DC ${d.stays.dc}`)),
          ...done.filter((d) => d.amount > 0 && d.hp === 0 && !d.downed && find(d.id)?.kind !== 'pc')
            .map((d) => `${d.name} is at 0, and what becomes of it is yours to say`)];
        toast(said.filter(Boolean).join('. '), fell.length ? 'bad' : 'ok');
        if (call.damage) sfx.play(sfx.hitOf(call.damage));
        redraw();
      }, (err) => { toast(String(err.message || err), 'bad'); redraw(); });
      redraw();
    } }, busy ? 'Applying' : call.damage || call.puts || call.lays ? `Apply to ${ready}` : 'Done'),
  el('button', { class: 'act ghost', type: 'button', title: 'Nobody takes anything', disabled: busy,
    onClick: () => { runner.closeCall(); redraw(); } }, 'Drop it'));
  if (waiting.length && ready) {
    foot.append(el('span', { class: 'muted fine' }, `${plural(waiting.length, 'has', 'have')} not answered and will stay asked.`));
  }
  box.append(foot);
  return box;
}

/** The save against that one: { ability, dc }, by the sheet or the stat block of who laid it. Nothing where the app cannot tell. */
function saveAgainst(e, { characters, sources, monsters }, redraw) {
  const spellId = [...(laying || [])].find(([, x]) => x.key === e.key)?.[0];
  const spell = spellId && spellBook.spells?.find((s) => s.id === spellId);
  const ability = spell && howItWorks(spell, spellBook.numbers)?.save?.ability;
  if (!spellBook.spells) { readSpells(); spellBook.reading?.then(() => { if (spellBook.spells) redraw(); }); }
  if (!ability) return {};
  const hero = e.from?.hero && (characters || []).find((x) => x.id === e.from.hero);
  if (hero) {
    sheetDc({ characterId: hero.id, ask: { spellId, dc: 0 } }, characters, sources, redraw);
    return { ability, dc: book?.castingFor?.(derive(hero, sources), spell)?.saveDc };
  }
  const foe = e.from?.row && find(e.from.row);
  const dc = foe && castsOf(statOf(foe, monsters)).find((x) => spellNamed(x.name, [spell]))?.dc;
  return { ability, dc };
}

/** Whose turn ended and who saves again: one press asks, and who makes it is rid of it. */
function againLines(ctx) {
  const { redraw, monsters } = ctx;
  const busy = runner.callShown() || draft ? 'One save is asked at a time: finish this one first.' : null;
  return runner.savesAgain().filter((x) => draft?.again?.id !== x.id).map((x) => {
    const c = find(x.on);
    const { ability, dc } = x.effect ? saveAgainst(x.of, ctx, redraw) : x;
    const known = ability && Number.isFinite(dc);
    const more = [x.next && `A failure is ${x.next.names.join(' and ')}.`, busy].filter(Boolean).join(' ');
    const again = { id: x.id, label: x.label, timers: x.timers || [], effect: x.effect || null, on: x.on };
    return el('div', { class: 'react-call cast-call again-call', role: 'group', 'aria-label': `${c.name} saves again against ${x.label}`, 'data-press': `again|${x.id}` },
      el('span', { class: 'cast-said' }, el('strong', {}, `${c.name} saves again`), ` against ${x.label}${known ? `: ${ability.toUpperCase()} save DC ${dc}` : ''}`,
        more ? el('small', {}, `. ${more}`) : null),
      el('span', { class: 'btnrow' },
        el('button', { class: 'act small', type: 'button', disabled: Boolean(busy), title: busy, 'aria-label': `Ask ${c.name} for the save against ${x.label}`,
          onClick: () => {
            const spec = { label: x.label, targets: [x.on], half: false, again };
            if (known) openSave({ ...spec, ability, dc, puts: x.next || null }, monsters);
            else { ask({ ...spec, targets: new Set([x.on]), ...(ability ? { ability } : {}) }, redraw); return; }
            redraw();
          } }, 'Ask for the save'),
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `No save for ${c.name} against ${x.label}`,
          onClick: () => { runner.dropAgain(x.id); redraw(); } }, 'Not this time')));
  });
}

/** A blow of half a hero's hit points: the save is offered, and what a failure does is the DM's to say. */
const shockLines = (redraw) => runner.shocksWaiting().map((x) => el('div', { class: 'react-call', role: 'group', 'aria-label': `System shock, ${x.name}`, 'data-press': `shock|${x.id}` },
  el('span', {}, el('strong', {}, x.name), ` took ${x.amount} in one blow, half their hit points or more: system shock, Constitution DC ${x.dc}.`),
  el('span', { class: 'btnrow' },
    el('button', { class: 'act small', type: 'button', onClick: () => {
      runner.dropShock(x.id);
      // The label goes to the phones, and a secret rule has no name there.
      ask({ ability: 'con', dc: String(x.dc), label: getState().tableRules?.get('system-shock')?.secret ? '' : 'System shock', targets: new Set([x.on]) }, redraw);
    } }, 'Ask for the save'),
    el('button', { class: 'act ghost small', type: 'button', onClick: () => { runner.dropShock(x.id); redraw(); } }, 'Not this time'))));

/** Who still plays by the rules as they were. The app tells it and stops nobody. */
export function phoneLines({ characters }) {
  const who = runner.phonesBehind().filter((id) => (characters || []).some((x) => x.id === id)).map((id) => heroCalled(id, characters));
  if (!who.length) return [];
  const one = who.length === 1;
  return [el('p', { class: 'fine', role: 'status' }, one ? `${who[0]}'s phone has not got the newest rules of this table yet.`
    : `The phones of ${inWords(who)} have not got the newest rules of this table yet.`,
  ` Their last roll was by the rules as they were. Ask ${one ? 'them' : 'each'} to load the app again.`)];
}

/** What stands above the order: calls from players, and the save. */
export function top(ctx) {
  lanes.know({ ...ctx, statOf });
  lanes.clearBlast();
  // Another window may have asked for it, or the fight has ended.
  if (draft?.open && !runner.castsWaiting().some((x) => x.id === draft.open.id)) draft = null;
  // Who left the fight is not asked, and a form does not outlive its fight.
  if (draft) {
    draft.targets = new Set([...draft.targets].filter(find));
    if (draft.fight && draft.fight !== fight.fightId) draft = null;
  }
  const out = [...surpriseLines(ctx), ...passingLines(ctx), ...groundLines(ctx), ...phoneLines(ctx), ...shockLines(ctx.redraw), ...momentLines(ctx.redraw), ...reactionLines(ctx.redraw), ...readyLines(ctx), ...hitLines(ctx), ...againLines(ctx), ...castLines(ctx), ...owedLines(ctx)];
  if (runner.callShown()) out.push(callPanel(ctx));
  else if (draft) out.push(callForm(ctx));
  else {
    out.push(el('div', { class: 'btnrow call-start' },
      el('button', { class: 'act ghost small', type: 'button', onClick: () => ask({}, ctx.redraw) }, 'Call for a save')));
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* what a monster does                                                 */
/* ------------------------------------------------------------------ */

// What was rolled for whoever is up, until the turn moves on: nobody's hit
// points change by it, so it is this screen's alone and no phone is sent it.
let swings = { at: null, list: [] };
const aims = new Map();       // who each line is aiming at
/** Whom it attacks: whoever the DM chose, and otherwise, on the stage, the one it trades blows with. */
function targetOf(c) {
  const chosen = aims.get(c.id);
  if (chosen === null || find(chosen)) return find(chosen);
  return lanes.isOn() ? (c.on || []).map(find).find((x) => x && !isDown(x) && sideOf(x) !== sideOf(c)) || null : null;
}
const edges = new Map();      // and whether with advantage or disadvantage
const flanks = new Map();     // and who of them has a foe between them and an ally, as the DM ticked it
const isFlanking = (c) => flanks.get(c.id) ?? lanes.flanksNow(c, targetOf(c)) ?? false;
// By who is up and not by their place: that moves when somebody comes in.
const turnKey = () => `${fight.fightId}|${fight.round}|${fight.started ? fight.combatants[fight.turn]?.id : ''}`;
const swingsNow = () => {
  if (swings.at !== turnKey()) swings = { at: turnKey(), list: [] };
  return swings.list;
};

/**
 * How it rolls by the rules: { mode, words }, from its own traits, what
 * hampers it and what others laid on it. No words: nothing bends its attacks.
 */
function ruleOf(c, monsters, more = [], less = [], act = null) {
  const stood = act ? lanes.tilt(c, targetOf(c), act) : { up: [], down: [] };
  const { attacks, attacksUp } = conditionRules(runner.nowOf(c).conditions);
  const laid = bends(runner.lain(c), 'attack');
  const up = [...traitEdge(c, { rows: fight.combatants, statOf: (x) => statOf(x, monsters), inAura: nearNow(monsters), lain: runner.lain }).attack, ...attacksUp, ...laid.up, ...stood.up, ...more];
  const down = [...attacks, ...laid.down, ...stood.down, ...less];
  if (!up.length && !down.length) return { mode: '', words: null };
  const mode = down.length ? (up.length ? '' : 'dis') : 'adv';
  return { mode, words: `by the rules: ${{ adv: 'advantage', dis: 'disadvantage', '': 'one d20' }[mode]} (${[...up, ...down].join(', ')})` };
}
/** What a tick on Flanking gives this attack of theirs, or null. */
const isMelee = (act) => /_Melee[^_]*Attack Roll/i.test(act.text || '');
const flankOf = (c, act) => (act && isFlanking(c) && isMelee(act) ? flankGives(getState().tableRules) : null);

// The other ticks of each of them, by their id: the same that a hero has beside their extra dice.
const ticks = new Map();
const swims = (c, monsters) => /\bswim\b/i.test(String(statOf(c, monsters)?.speed || ''));
const asHit = (c, act, monsters) => ({ ranged: !isMelee(act), weapon: Boolean(act.text), types: (act.parts || []).map((p) => p.type), pb: null, swims: swims(c, monsters) });
const ticksOf = (c, act, monsters) => (act && ticks.get(c.id)?.size ? tickedOn(getState().tableRules, asHit(c, act, monsters), ticks.get(c.id), { foe: true }) : null);

/** The DM's own choice in the box holds until they put it back. Flanking and the other ticks may turn that of one attack. */
const modeOf = (c, monsters, act = null) => {
  const chosen = edges.get(c.id) || '';
  if (chosen) return chosen === 'one' ? '' : chosen;
  const also = ticksOf(c, act, monsters);
  return ruleOf(c, monsters, [...(flankOf(c, act)?.advantage ? ['Flanking'] : []), ...(also?.advantage ? also.said : [])], also?.disadvantage ? also.said : [], act).mode;
};

/** The bonus and the dice of one attack. Whether two d20 are rolled is modeOf()'s to say. */
const plainly = (c, act, monsters) => ({ ...runner.ownRoll(c, act.bonus + (flankOf(c, act)?.plus || 0) + (ticksOf(c, act, monsters)?.plus || 0), 'attack'), advantage: false, disadvantage: false });

/** What a critical hit of theirs on that one does, by the rules of the table. */
const critsBy = (c, target) => critsOn(settingsOf(getState().tableRules, 'critical-hits'), c, target);

/** The critical hit of a plain roll: its dice as they fell, each kind with its own, and the ones on top new. */
export function critAgain(dice, plain, crits, rng) {
  const faces = plain.rolls.flatMap((g) => (crits === 'most' ? g.values : [...g.values, ...g.values.map(() => null)]));
  return roll(dice, { crit: true, crits, rng: { die: (n) => faces.shift() ?? rng.die(n) } });
}

function swing(c, act, monsters, passing = null) {
  const target = passing ? passing.on : targetOf(c);
  // As it stands before the roll. A strike in passing is made as they go by: nobody walks, and nobody is in the way.
  const at = passing ? null : lanes.look(c, target, act);
  const cover = Math.min(5, at?.cover || 0);
  const stood = at ? lanes.tilt(c, target, act) : null;
  const mode = modeOf(c, monsters, passing ? null : act);
  const rng = cryptoRng('monster');
  const r = rollOwn(passing ? runner.ownRoll(c, act.bonus, 'attack') : plainly(c, act, monsters), { advantage: mode === 'adv', disadvantage: mode === 'dis' }, rng);
  if (r.isFumble) runner.foeFumbled(c, act.name);
  const also = passing ? null : ticksOf(c, act, monsters);
  const ward = wardOf(target, act);
  const crits = critsBy(c, target);
  const fell = act.parts.map((p) => roll(p.dice, { crit: r.isCrit, crits, rng }));
  const parts = act.parts.map((p, i) => ({ type: p.type, amount: Math.max(0, fell[i].total) }));
  // The same dice again and more, for when the DM says that it was a hit from near on somebody who is down.
  const more = r.isCrit || crits === 'none' ? null : act.parts.map((p, i) => ({ type: p.type, amount: Math.max(0, critAgain(p.dice, fell[i], crits, rng).total) }));
  swingsNow().push({ id: Math.random().toString(36).slice(2), by: c.id, passing: passing?.id, cover, stood: stood && !edges.get(c.id) ? [...stood.up, ...stood.down].join(', ') : '', name: act.name, roll: r, parts, more, flank: passing ? undefined : flankOf(c, act)?.words, ticks: also?.said || [], spared: r.isCrit && crits === 'none', note: act.note, then: act.then,
    target: target?.id || null,
    waits: hitFirst(getState().tableRules) && !r.isFumble,
    hit: r.isCrit ? true : r.isFumble ? false : target && !noAc(target) ? r.total >= runner.nowOf(target).ac + cover + (ward?.plus || 0) : null, ward: ward?.words });
  // A called shot is for one attack.
  for (const t of also ? ticksFor(getState().tableRules, [asHit(c, act, monsters)]) : []) if (t.once) ticks.get(c.id).delete(t.id);
  // On the stage it walks up to whoever it attacks, hit or miss.
  if (at) lanes.foeSwung(c, target, at);
}

/** Who was left or run past: each may strike, for a Reaction. The DM says for each, and nobody does by themselves. */
function passingLines({ monsters, redraw, notSaved = (err) => toast(String(err?.message || err), 'bad') }) {
  const rolled = swingsNow().filter((s) => s.passing);
  return [...lanes.offers().map((o) => {
    const hero = o.by.kind === 'pc';
    const act = hero ? null : readActions(statOf(o.by, monsters)).filter((a) => a.kind === 'attack' && isMelee(a))
      .sort((a, b) => b.parts.reduce((n, p) => n + average(p.dice), 0) - a.parts.reduce((n, p) => n + average(p.dice), 0))[0];
    const said = `${o.on.name} ${o.left ? 'leaves' : 'runs past'} ${o.by.name}`;
    return el('div', { class: 'react-call passing-call', role: 'group', 'aria-label': `${said}: a strike in passing`, 'data-press': `passing|${o.id}` },
      el('span', {}, el('strong', {}, `${said}.`), ` ${o.by.name} may strike, for a Reaction${act ? `: ${act.name}` : ''}.`, o.slips ? el('small', {}, ` ${o.on.name} can Disengage: then there is none.`) : null),
      el('span', { class: 'btnrow' },
        el('button', { class: 'act small', type: 'button', 'aria-label': `${o.by.name} strikes ${o.on.name} in passing`, onClick: () => {
          lanes.answerOffer(o, true);
          if (act) swing(o.by, act, monsters, o); else toast(`${o.by.name} rolls one melee attack at ${o.on.name}`, 'ok');
          redraw();
        } }, hero ? 'They strike' : 'Strike'),
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `No strike by ${o.by.name}`, onClick: () => { lanes.answerOffer(o, false); redraw(); } }, 'Not this time')));
  }), rolled.length ? el('ul', { class: 'swings', 'aria-label': 'Strikes in passing' }, rolled.map((s) => swingLine(s, redraw, notSaved))) : null].filter(Boolean);
}

/** The ground bit somebody: fire, lava, ice, webs. The DM rolls it or asks the save, and nothing lands by itself. */
function groundLines({ redraw, notSaved = (err) => toast(String(err?.message || err), 'bad') }) {
  return lanes.burns().map((b) => {
    const { on, bites } = b;
    const said = `${on.name} is in ${bites.name}.`;
    return el('div', { class: 'react-call passing-call ground-call', role: 'group', 'aria-label': said, 'data-press': `ground|${b.id}` },
      el('span', {}, el('strong', {}, said), bites.save ? ` DC ${bites.dc} ${ABILITY_NAMES[bites.save]} save, or ${bites.puts}.` : ` ${bites.dice} ${bites.type} damage. ${bites.says}`),
      el('span', { class: 'btnrow' },
        el('button', { class: 'act small', type: 'button', 'aria-label': bites.save ? `Ask ${on.name} for the save` : `Roll ${bites.dice} for ${on.name}`, onClick: () => {
          if (bites.save) {
            if (fight.call) { ask({}, redraw); return; }
            lanes.answerBurn(b);
            ask({ ability: bites.save, dc: String(bites.dc), label: bites.name, targets: new Set([on.id]), half: false, puts: [bites.puts] }, redraw);
            return;
          }
          lanes.answerBurn(b);
          const amount = roll(bites.dice, { rng: cryptoRng('ground') }).total;
          runner.hurt({ row: on.id }, [{ amount, type: bites.type }]).then((n) => { toast(`${on.name} takes ${n} ${bites.type}`, 'ok'); redraw(); }, notSaved);
          redraw();
        } }, bites.save ? 'Ask the save' : `Roll ${bites.dice}`),
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Nothing happens to ${on.name}`, onClick: () => { lanes.answerBurn(b); redraw(); } }, 'Not this time')));
  });
}

/** The switch of the stage, for the fight's own row of buttons: lanes.js. */
export const stageSwitch = (redraw) => lanes.stageSwitch(redraw);
/** The dice of the DM, for the one that is picked. */
export const dice = (c, monsters) => openDice(c, c && c.kind !== 'pc' ? statOf(c, monsters) : null);
/** The rows of the fight in their lanes, or null when the stage is off. */
export const asLanes = (rowOf, ctx) => lanes.list(rowOf, { ...ctx, statOf });


/** A spell that hits without a roll: each dart is a line of its own. */
function lands(c, name, work) {
  const target = targetOf(c);
  for (const parts of sureOf(work)) {
    swingsNow().push({ id: Math.random().toString(36).slice(2), by: c.id, name, roll: null, parts, target: target?.id || null, hit: true, note: work.plan.note });
  }
}

/** The save inside an attack, for the one it hit. */
function askInside(s, target, redraw) {
  const rng = cryptoRng('monster');
  const { ability, dc, half, puts } = s.then;
  const parts = s.then.parts.map((p) => ({ damage: String(Math.max(0, roll(p.dice, { rng }).total)), type: p.type || '' }));
  ask({ ability, dc: String(dc), half, label: s.name, by: s.by, parts: parts.length ? parts : null, targets: new Set(target ? [target.id] : []),
    ...putsOf(puts, s.by), spends: { swing: s } }, redraw);
}

/** Counts as a critical hit: a 20, or a hit the DM said came from near (SRD 5.2.1: Unconscious, Paralyzed). */
const critical = (s) => Boolean((s.roll?.isCrit || s.near) && !s.spared);
/** A hit from within 5 feet on this one is critical. Who is at 0 hit points is Unconscious. */
const helpless = (target) => (runner.isLinked(target) && target.hp <= 0) || attacksAgainst(runner.nowOf(target).conditions || []).crit;

const partsWords = (parts) => parts.map((p) => `${p.amount} ${p.type}`).join(' + ');

function swingLine(s, redraw, notSaved) {
  const target = find(s.target);
  const total = s.parts.reduce((n, p) => n + p.amount, 0);
  const how = !s.roll ? null : s.spared ? 'a natural 20, and a plain hit against a hero of that level' : s.roll.isCrit ? 'a critical hit' : s.near ? 'a critical hit, from within 5 feet' : s.roll.isFumble ? 'a natural 1, misses'
    : s.hit === null ? null : s.hit ? 'hits' : 'misses';
  const line = el('li', { class: `swing${s.hit === false ? ' is-miss' : ''}${critical(s) ? ' is-crit' : ''}${s.done ? ' is-done' : ''}`, 'data-press': `swing|${s.id}` },
    el('span', {}, s.roll ? seen(s.roll.total) : null, el('strong', {}, s.name), s.roll ? ` ${s.roll.total} to hit` : ' hits without a roll', s.flank ? ` with Flanking (${s.flank})` : '', (s.ticks || []).map((t) => `, ${t}`).join(''), s.stood ? ` (${s.stood})` : '',
      target ? ` ${target.name}${s.roll ? `, AC ${noAc(target) ? 'not written down' : `${runner.nowOf(target).ac + (s.cover || 0)}${s.cover ? ' with half cover' : ''}${s.ward ? ` ${s.ward}` : ''}`}` : ''}` : '', how ? `: ${how}` : '',
      s.hit === false || s.waits ? '' : `. ${partsWords(s.parts)}${s.note ? `, ${s.note}` : ''}`));
  const acts = el('span', { class: 'btnrow' });
  if (s.done) acts.append(el('span', { class: 'muted fine' }, s.done));
  else if (s.waits && s.hit) {
    acts.append(el('button', { class: 'act small', type: 'button', 'data-keep': `dmg:${s.id}`, 'aria-label': `Roll the damage of ${s.name}${target ? ` on ${target.name}` : ''}`, onClick: () => { s.waits = false; redraw(); } }, 'Roll the damage'));
  } else if (target && s.hit) {
    // How near they stood is the DM's to say, so it is asked and not taken for granted.
    if (s.more && (s.near || helpless(target))) acts.append(el('button', { class: 'act ghost small', type: 'button', 'aria-pressed': String(Boolean(s.near)), 'data-keep': `near:${s.id}`,
      'aria-label': `${s.name} came from within 5 feet: a critical hit on ${target.name}`,
      onClick: () => { s.near = !s.near; [s.parts, s.more] = [s.more, s.parts]; redraw(); } }, s.near ? 'Critical: from near' : 'From within 5 feet?'));
    acts.append(el('button', { class: 'act small', type: 'button',
      'aria-label': `Apply ${total} to ${target.name}`,
      onClick: async () => {
        if (s.done) return;
        s.done = 'on its way';
        redraw();
        try {
          // Each kind of damage by itself: fire and slashing are resisted apart.
          const res = await runner.blow(target.id, -total, null, { quiet: true, parts: s.parts, crit: critical(s) });
          s.done = `${res?.landed || 0} landed on ${target.name}${res?.failedSave && !res.killed ? `: ${runner.failedWords(res)}` : ''}`;
          if (critical(s)) runner.critLanded(target);
          sfx.play(sfx.hitOf(s.parts));
          redraw();
        } catch (err) { s.done = null; notSaved(err); }
      } }, `Apply ${total} to ${target.name}`));
  } else if (target && !s.hit && !s.roll?.isFumble) {
    const open = s.hit === null;       // nobody knows their Armor Class
    acts.append(el('button', { class: 'act ghost small', type: 'button', 'aria-label': `${s.name} hits${open ? '' : ' after all'}`,
      onClick: () => { s.hit = true; redraw(); } }, open ? 'It hits' : 'It hits after all'));
  }
  // Whoever is hit saves against the rest of it. Ice Knife asks also when it misses.
  if (s.then && (s.then.always || s.hit !== false)) {
    const { ability, dc } = s.then;
    acts.append(el('button', { class: `act ${s.asked ? 'ghost ' : ''}small`, type: 'button', 'aria-label': `Ask ${target?.name || 'who was hit'} for the save against ${s.name}`,
      onClick: () => { askInside(s, target, redraw); } }, `${s.asked ? 'Asked. Again' : 'Save'}: DC ${dc} ${ABILITY_NAMES[ability].slice(0, 3)}`));
  }
  acts.append(el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Put away the ${s.name} roll`,
    onClick: () => { swings.list = swings.list.filter((x) => x !== s); redraw(); } }, '×'));
  line.append(acts);
  return line;
}

/** Armor that counts against this kind of attack alone. */
const wardOf = (target, act) => (target ? wardAgainst(target, !act.text ? 'spell' : isMelee(act) ? 'melee' : 'ranged') : null);

/** What one swing is worth against whoever is aimed at, in a few words. */
function oddsWords(c, act, target, mode, monsters) {
  const usual = act.parts.reduce((n, p) => n + spread(p.dice).mean, 0);
  if (!target) return `about ${Math.round(usual)}`;
  // With what lies on both of them: a die that is added counts as its average.
  const own = plainly(c, act, monsters);
  const m = { advantage: mode === 'adv', disadvantage: mode === 'dis', crits: critsBy(c, target) };
  const bonus = Math.round(own.mod + own.dice.reduce((n, x) => n + average(x.dice) * (x.less ? -1 : 1), 0));
  const from = lanes.tag(c, target, act);
  const far = from ? `, ${from}` : '';
  if (noAc(target)) return `about ${Math.round(usual)}${far}`;
  const ac = runner.nowOf(target).ac + lanes.coverOf(c, target, act) + (wardOf(target, act)?.plus || 0);
  return `${pct(hitChance(bonus, ac, m).hit)} to hit, about ${usualDamage({ ...act, bonus }, ac, m).toFixed(1)} a swing${far}`;
}

/* ---------- what it costs, and its spells ---------- */

/** What an action of theirs takes: { id, recharge, use }, or null for one it can take on every turn. */
function costOf(c, act, stat) {
  const use = dayUses(stat).find((x) => x.key === act.name) || null;
  return act.recharge || use ? { id: c.id, recharge: act.recharge ? act.name : null, use } : null;
}
/** It took that. `holds` is a spell it has to concentrate on from now. */
function spend(cost) {
  if (!cost) return;
  if (cost.swing) { cost.swing.asked = true; return; }
  if (cost.recharge) runner.setRecharge(cost.id, cost.recharge, false);
  if (cost.use) runner.useUp(cost.id, cost.use, 1);
  if (cost.holds) runner.setConcentration(cost.id, cost.holds);
}
/** " 1 left today", " not back yet", or nothing. */
function leftWords(c, cost) {
  if (cost?.recharge && c.recharge?.some((r) => r.name === cost.recharge && !r.ready)) return ' not back yet';
  if (!cost?.use) return '';
  const left = usesLeft(c, cost.use);
  return left > 0 ? ` ${left} left today` : ' none left today';
}

/** The spells its stat block names, with what a press on each does. None before the fight, or while the book of spells is on its way. */
function spellsOf(c, stat, redraw) {
  const all = fight.started ? castsOf(stat) : [];
  if (!all.length) return [];
  if (!spellBook.numbers) {
    readSpells();
    spellBook.reading?.then(() => { if (spellBook.numbers) redraw(); });
    return [];
  }
  return all.map((one) => {
    const spell = spellNamed(one.name, spellBook.spells);
    return { one, spell, work: workOf(one, stat, spell, spellBook.numbers),
      cost: { id: c.id, recharge: one.recharge, use: one.use, holds: spell?.concentration ? spell.name : null } };
  });
}

/** A press on one of its spells: the save is asked for, or the attack is rolled. Any other is its words, and is counted. */
function castFoe(c, { one, spell, work, cost }, { monsters, redraw }) {
  const by = c.id;
  const burst = spell ? { by, text: spell.text, range: arena.spellFeet(spell.range) } : null;
  if (work.kind === 'save') {
    const parts = damageOf(work).map((p) => ({ damage: String(p.amount), type: p.type || '' }));
    // A spell whose failed save is the effect is laid as one, held by its caster's Concentration.
    const cast = { spellId: spell.id, by, level: work.level };
    const puts = laysOf({ cast }, redraw) ? null : spellPuts(spell);
    ask({ ability: work.save, dc: String(work.dc), parts: parts.length ? parts : null, half: work.half, label: spell.name, by, spends: cost, targets: new Set([targetOf(c)?.id].filter(Boolean)), burst,
      cast, ...putsOf(puts, by) }, redraw);
    return;
  }
  if (work.kind === 'attack') {
    const { plan } = work;
    const act = { name: one.name, bonus: plan.toHit, text: '', far: lanes.spellFar(spell), note: plan.note, parts: [plan, plan.also].filter(Boolean).map((p) => ({ dice: p.dice, type: p.type || 'untyped' })),
      ...(plan.then ? { then: { always: true, ability: plan.then.save, dc: plan.then.dc, half: false, puts: null, parts: [{ dice: plan.then.dice, type: plan.then.type }] } } : {}) };
    for (let i = 0; i < plan.times; i += 1) swing(c, act, monsters);
  } else if (work.kind === 'sure') lands(c, one.name, work);
  else toast(`${c.name} casts ${one.name}. ${spell ? 'What it does is in its words.' : 'The app does not have that spell.'}`, 'ok');
  spend(cost);
  redraw();
}

function spellRow(c, spells, ctx) {
  // Those that roll or ask are what a turn is made of. The others are folded.
  const box = el('div', { class: 'acts-spells', role: 'group', 'aria-label': `Spells of ${c.name}` });
  const rows = [false, true].map(() => el('div', { class: 'btnrow acts-list' }));
  for (const s of spells) {
    const { one, work, spell } = s;
    const name = one.from && one.from !== one.name ? `${one.from}: ${one.name}` : one.name;
    const does = work.kind === 'save' ? `, DC ${work.dc} ${ABILITY_NAMES[work.save].slice(0, 3)}` : work.kind === 'attack' ? ` ${sign(work.plan.toHit)}` : '';
    const left = leftWords(c, s.cost);
    rows[work.kind === 'words' ? 1 : 0].append(el('button', { class: 'act ghost small', type: 'button', 'data-press': `foe-spell|${c.id}|${one.from || ''}|${one.name}`,
      title: [spell?.level ? `Level ${work.level}` : 'Cantrip', spell?.concentration ? 'Concentration' : ''].filter(Boolean).join(', '),
      'aria-label': `${name}: ${{ save: 'ask for the save', attack: 'roll the attack', sure: 'roll the damage', words: 'say it is cast' }[work.kind]}`,
      onClick: () => castFoe(c, s, ctx) }, `${name}${does}`, left ? el('small', { class: 'acts-odds' }, left) : null));
  }
  const [does, says] = rows;
  if (does.children.length) box.append(el('span', { class: 'fine' }, 'Spells'), does);
  if (says.children.length) {
    box.append(el('details', { class: 'acts-all', 'data-keep': `acts-spells:${c.id}`, 'data-opened': 'false' },
      el('summary', {}, does.children.length ? 'Its other spells' : 'Its spells'), says));
  }
  return box;
}

export function actsRow(c, { monsters, redraw, notSaved }) {
  const stat = statOf(c, monsters);
  const acts = stat ? readActions(stat) : [];
  const writes = () => el('button', { type: 'button', class: 'act ghost small', 'data-keep': `write-attack:${c.id}`, onClick: () => writeAttack(c, redraw) }, acts.length ? 'Another attack' : 'Write its attack');
  if (!acts.length) {
    return el('div', { class: 'acts', role: 'group', 'aria-label': `What ${c.name} can do` },
      el('div', { class: 'btnrow acts-list' }, el('span', { class: 'fine' }, 'No attack is written down for this one.'), writes()));
  }
  const box = el('div', { class: 'acts', role: 'group', 'aria-label': `What ${c.name} can do` });

  const attacks = acts.filter((a) => a.kind === 'attack');
  const target = targetOf(c);
  const spells = spellsOf(c, stat, redraw);
  if (attacks.length || spells.some((s) => ['attack', 'sure'].includes(s.work.kind))) {
    // A button and a sheet, not a list in the line: a line holds its own
    // name and nobody else's until the DM puts one there.
    const aim = el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Who ${c.name} attacks`,
      onClick: async () => {
        const others = fight.combatants.filter((x) => x.id !== c.id && (!isDown(x) || x.kind === 'pc'));
        const foes = others.filter((x) => sideOf(x) !== sideOf(c));
        const picked = await actionSheet({ title: `Who does ${c.name} attack?`, actions: [
          ...[...foes, ...others.filter((x) => !foes.includes(x))].map((x) => ({ id: x.id, label: `${x.name}${isDown(x) ? ', down' : ''}, AC ${acOf(x)}${lanes.feetTo(c, x)}` })),
          { id: 'none', label: 'No target' }] });
        if (!picked) return;
        aims.set(c.id, picked === 'none' ? null : picked);
        redraw();
      } }, target ? `At ${target.name}, AC ${acOf(target)}` : 'Choose a target');
    const plainRule = ruleOf(c, monsters).words;
    // On the stage each attack has a rule of its own, and says so on its button: the DM can still choose one for all.
    const rule = plainRule || (attacks.some((a) => lanes.look(c, target, a)) ? 'by where they stand' : null);
    const chosen = !rule && edges.get(c.id) === 'one' ? '' : edges.get(c.id) || '';
    const edge = el('select', { 'aria-label': `How ${c.name} rolls`, 'data-keep': `edge:${c.id}` },
      [...(rule ? [['', rule], ['one', 'one d20']] : [['', 'one d20']]), ['adv', 'advantage'], ['dis', 'disadvantage']]
        .map(([v, words]) => el('option', { value: v, selected: v === chosen || null }, words)));
    edge.addEventListener('change', () => { edges.set(c.id, edge.value); redraw(); });
    const mineOn = ticks.get(c.id) || new Set();
    const also = ticksFor(getState().tableRules, attacks.map((a) => asHit(c, a, monsters)));
    const flanked = attacks.some(isMelee) && flankGives(getState().tableRules);
    const by = keepersOf(c, monsters);
    const words = `within 10 feet of ${by.map((k) => k.name).join(' or ')}`;
    const stands = nearNow(monsters).includes(c.id);
    box.append(el('div', { class: 'acts-aim' }, aim, edge,
      flanked ? el('label', { class: 'check' }, el('input', { type: 'checkbox', checked: isFlanking(c), 'aria-label': `${c.name} flanks`,
        'data-keep': `flank:${c.id}`, onChange: (e) => { flanks.set(c.id, e.target.checked); redraw(); } }),
      `Flanking, ${flanked.words} in melee`) : null,
      also.map((t) => el('label', { class: 'check' }, el('input', { type: 'checkbox', checked: mineOn.has(t.id), 'aria-label': `${c.name}: ${t.foe}`,
        'data-keep': `tick:${t.id}:${c.id}`, onChange: (e) => { if (e.target.checked) mineOn.add(t.id); else mineOn.delete(t.id); ticks.set(c.id, mineOn); redraw(); } }),
      `${t.foe}, ${t.words}`)),
      by.length ? el('button', { class: `act ${stands ? '' : 'ghost '}small`, type: 'button', 'data-keep': `near:${c.id}`,
        'aria-pressed': String(stands), 'aria-label': `${c.name}: advantage ${words}`, title: 'Press it when they stand there. It holds until you press again, or until one of those named falls or cannot act.',
        onClick: () => { turnNear(c.id, monsters); redraw(); } }, `Advantage ${words}`) : null));
  }

  const buttons = el('div', { class: 'btnrow acts-list' });
  const byName = new Map(attacks.map((a) => [a.name, a]));
  for (const option of multiattack(stat, acts)) {
    const words = option.map((o) => `${o.n} × ${o.name}`).join(' and ');
    buttons.append(el('button', { class: 'act small', type: 'button', 'aria-label': `Multiattack: ${words}`,
      onClick: () => {
        for (const o of option) for (let i = 0; i < o.n; i += 1) swing(c, byName.get(o.name), monsters);
        redraw();
      } }, `Multiattack: ${words}`));
  }
  for (const a of attacks) {
    buttons.append(el('button', { class: 'act ghost small', type: 'button', title: oddsWords(c, a, target, modeOf(c, monsters, a), monsters),
      'aria-label': `${a.name}, ${sign(a.bonus)} to hit`,
      onClick: () => { swing(c, a, monsters); spend(costOf(c, a, stat)); redraw(); } },
    `${a.name} ${sign(a.bonus)}`, el('small', { class: 'acts-odds' }, ` ${oddsWords(c, a, target, modeOf(c, monsters, a), monsters)}${leftWords(c, costOf(c, a, stat))}`)));
  }
  for (const a of acts.filter((x) => x.kind === 'save')) {
    const cost = costOf(c, a, stat);
    buttons.append(el('button', { class: 'act ghost small', type: 'button',
      'aria-label': `${a.name}: ask for the save`,
      onClick: () => {
        const rng = cryptoRng('monster');
        const parts = a.parts.map((p) => ({ damage: String(Math.max(0, roll(p.dice, { rng }).total)), type: p.type || '' }));
        const up = fight.combatants.filter((x) => x.id !== c.id && !isDown(x) && sideOf(x) !== sideOf(c));
        ask({ ability: a.ability, dc: String(a.dc), parts: parts.length ? parts : null,
          half: a.half || !a.parts.length, label: a.name, targets: new Set(up.map((x) => x.id)),
          ...putsOf(a.puts, c.id), by: c.id, burst: { by: c.id, text: a.text },
          spends: cost }, redraw);
      } }, `${a.name}, DC ${a.dc} ${ABILITY_NAMES[a.ability].slice(0, 3)}`,
    leftWords(c, cost) ? el('small', { class: 'acts-odds' }, leftWords(c, cost)) : null));
  }
  // A press on an attack is about who swings, at whom and how, and not about the numbers that stand around.
  box.dataset.press = JSON.stringify(['acts', fight.fightId, c.id, target?.id || null, edges.get(c.id) || '', isFlanking(c), [...(ticks.get(c.id) || [])], nearNow(monsters).includes(c.id)]);
  if (stat.written) buttons.append(writes());
  if (buttons.children.length) box.append(buttons);
  if (spells.length) box.append(spellRow(c, spells, { monsters, redraw }));

  const mine = swingsNow().filter((s) => s.by === c.id && !s.passing);
  if (mine.length) {
    box.append(el('ul', { class: 'swings', 'aria-label': `What ${c.name} rolled` },
      mine.map((s) => swingLine(s, redraw, notSaved))));
  }

  // Everything it can do, in the book's own words: what could not be made
  // into a button is still here to read.
  const all = el('details', { class: 'acts-all', 'data-keep': `acts-all:${c.id}`, 'data-opened': 'false' },
    el('summary', {}, 'Everything it can do'));
  const from = { action: 'Action', bonus: 'Bonus action', reaction: 'Reaction', legendary: 'Legendary action' };
  for (const a of acts) {
    all.append(el('p', {}, el('strong', {}, `${a.name}${a.recharge ? ` (back on ${a.recharge.min}${a.recharge.min < 6 ? ' to 6' : ''})` : a.note ? ` (${a.note})` : ''}. `),
      a.from === 'action' ? null : el('em', {}, `${from[a.from]}. `), plain(a.text)));
  }
  box.append(all);
  return box;
}

/** Legendary actions as pips, what it has so often a day, and what must come back on a die. */
function usesRow(c, { monsters, redraw }) {
  const stat = c.kind === 'pc' ? null : statOf(c, monsters);
  const daily = stat ? dayUses(stat) : [];
  // A spell shows what is left on its own button, and stands here once it was cast.
  const cast = Object.entries(c.used || {}).filter(([key, n]) => n > 0 && key.startsWith('spell:'));
  if (!c.legendary && !c.recharge?.length && !daily.length && !cast.length) return null;
  const box = el('div', { class: 'uses' });
  if (c.legendary) {
    const { max, left } = c.legendary;
    const pips = el('span', { class: 'pips', role: 'img', 'aria-label': `${left} of ${max} legendary actions left` },
      Array.from({ length: max }, (_, i) => el('span', { class: `pip${i < left ? ' is-left' : ''}` })));
    box.append(el('span', { class: 'uses-one' }, el('span', {}, 'Legendary actions'), pips,
      el('button', { class: 'act ghost small', type: 'button', disabled: left <= 0,
        'aria-label': `${c.name} uses a legendary action`,
        onClick: () => { runner.useLegendary(c.id, -1); redraw(); } }, 'Use one'),
      left < max ? el('button', { class: 'act ghost small', type: 'button',
        'aria-label': `Give ${c.name} a legendary action back`,
        onClick: () => { runner.useLegendary(c.id, 1); redraw(); } }, 'Give back') : null));
  }
  for (const use of daily) {
    const left = usesLeft(c, use);
    const pips = el('span', { class: 'pips', role: 'img', 'aria-label': `${left} of ${use.max} left: ${use.name}` },
      Array.from({ length: Math.max(use.max, left) }, (_, i) => el('span', { class: `pip${i < left ? ' is-left' : ''}` })));
    box.append(el('span', { class: 'uses-one' }, el('span', {}, use.name), pips,
      el('button', { class: 'act ghost small', type: 'button', disabled: left <= 0, 'data-keep': `use:${c.id}:${use.key}`,
        'aria-label': `${c.name} uses ${use.name}`, onClick: () => { runner.useUp(c.id, use, 1); redraw(); } }, 'Spend one'),
      left < use.max + use.lair ? el('button', { class: 'act ghost small', type: 'button', 'data-keep': `unuse:${c.id}:${use.key}`,
        'aria-label': left < use.max ? `Give ${c.name} a use of ${use.name} back` : `${c.name} is in its lair: one more use of ${use.name}`,
        onClick: () => { runner.useUp(c.id, use, -1); redraw(); } }, left < use.max ? 'Give one back' : 'In its lair, one more') : null));
  }
  for (const [key, n] of cast) {
    const name = key.slice('spell:'.length);
    box.append(el('button', { class: 'chip warn', type: 'button', 'data-keep': `unuse:${c.id}:${key}`, title: 'Tap to give one back',
      'aria-label': `Give ${c.name} a casting of ${name} back`, onClick: () => { runner.useUp(c.id, { key, max: n }, -1); redraw(); } }, `${name}: cast ${n > 1 ? `${n} times` : 'once'}`));
  }
  for (const r of c.recharge || []) {
    box.append(el('button', { class: `chip ${r.ready ? 'ok' : 'warn'}`, type: 'button', 'aria-pressed': String(r.ready),
      title: `Comes back on a ${r.min}${r.min < 6 ? ' to 6' : ''}, rolled when its turn begins. Tap to change it.`,
      'aria-label': `${r.name} of ${c.name}: ${r.ready ? 'ready' : 'not back yet'}`,
      onClick: () => { runner.setRecharge(c.id, r.name, !r.ready); redraw(); } },
    `${r.name}: ${r.ready ? 'ready' : 'not back yet'}`));
  }
  return box;
}

/* ------------------------------------------------------------------ */
/* effects that end, the order, a tell                                 */
/* ------------------------------------------------------------------ */

// What a table says often enough to offer, beside the conditions.
const EFFECTS = ['Bless', 'Bane', 'Dodging', 'Hidden', 'Hunter\'s Mark', 'Hex', 'Guiding Bolt', 'Faerie Fire',
  'Raging', 'Slowed', 'Hasted', 'Marked', 'Helped'];

function effectsRow(c, { redraw, notSaved }) {
  const box = el('div', { class: 'effects', role: 'group', 'aria-label': `Effects on ${c.name}` });
  const up = fight.started ? fight.combatants[fight.turn] : null;
  const listId = `effect-names-${c.id}`;
  const name = el('input', { type: 'text', placeholder: 'Stunned, Bless...', list: listId,
    'data-keep': `effect-name:${c.id}`, 'aria-label': `An effect on ${c.name}` });
  const ends = el('select', { 'data-keep': `effect-ends:${c.id}`, 'aria-label': 'When it ends' },
    el('option', { value: '' }, 'until removed'),
    el('option', { value: `end|${c.id}|1` }, 'end of their next turn'),
    el('option', { value: `start|${c.id}|1` }, 'start of their next turn'),
    // Whoever is up now is usually who did it. Not by name: see the target above.
    ...(up && up.id !== c.id ? [
      el('option', { value: `end|${up.id}|1` }, 'end of the next turn of whoever is up now'),
      el('option', { value: `start|${up.id}|1` }, 'start of the next turn of whoever is up now')] : []),
    el('option', { value: `end|${c.id}|10` }, 'a minute (10 of their turns)'));
  const add = () => {
    if (!name.value.trim()) { toast('Say what the effect is', 'warn'); return; }
    const [at, whose, turns] = ends.value.split('|');
    const what = name.value;
    name.value = '';
    runner.addEffect(c.id, what, ends.value ? { at, whose, turns: Number(turns) } : null).then(redraw, notSaved);
  };
  name.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); add(); } });
  box.append(el('datalist', { id: listId }, [...(CONDITIONS || []).filter((x) => x !== 'Exhaustion'), ...EFFECTS]
    .map((x) => el('option', { value: x }))),
  // Not the bare word "Add": that is the builder's button, here and in every flow that looks for it.
  el('div', { class: 'effects-add' }, el('span', {}, 'Effect'), name, ends,
    el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Add the effect to ${c.name}`, onClick: add }, 'Add effect')));
  const mine = fight.timers.filter((t) => t.on === c.id && !runner.isLeftover(t));
  if (mine.length) {
    box.append(el('ul', { class: 'effects-list' }, mine.map((t) => el('li', {},
      el('span', {}, el('strong', {}, t.name), ` ${timerWords(t, (id) => (id === c.id ? null : find(id)?.name), up?.id)}`),
      el('button', { class: 'act ghost small', type: 'button', 'aria-label': `End ${t.name} on ${c.name}`,
        onClick: () => { runner.endEffect(t.id).then(redraw, notSaved); } }, 'End it')))));
  }
  return box;
}

function handRow(c, { redraw }) {
  const row = el('div', { class: 'btnrow hand-row' });
  if (fight.started) {
    const at = fight.combatants.indexOf(c);
    const move = (by, words) => el('button', { class: 'act ghost small', type: 'button', 'data-keep': `${words.toLowerCase()}:${c.id}`,
      'aria-label': `Move ${c.name} ${words.toLowerCase()} in the order`,
      disabled: at + by < 0 || at + by >= fight.combatants.length,
      onClick: () => { runner.moveInOrder(c.id, by); redraw(); } }, words);
    row.append(el('span', {}, 'Order'), move(-1, 'Earlier'), move(1, 'Later'));
  }
  row.append(el('button', { class: `act ${c.reacted ? '' : 'ghost '}small`, type: 'button', 'aria-pressed': String(Boolean(c.reacted)), 'data-keep': `reacted:${c.id}`,
    'aria-label': `Reaction used by ${c.name}`, title: 'It comes back when their own turn begins',
    onClick: () => { runner.setReacted(c.id, !c.reacted); redraw(); } }, 'Reaction used'));
  if (c.kind !== 'pc') {
    row.append(el('button', { class: 'act ghost small', type: 'button',
      'aria-label': `What the players see ${c.name} about to do`,
      onClick: async () => {
        const said = await sheetPrompt({ title: `What ${c.name} is about to do`, value: c.tell || '',
          label: 'What everyone can see coming. Leave it empty to take it away.' });
        if (said === null) return;
        runner.setTell(c.id, said);
        redraw();
      } }, c.tell ? 'Change the tell' : 'Tell'));
  }
  return row;
}

/**
 * What one line gets: `now` stands in the line itself, `more` under More.
 * A monster's actions are in the line while it is up, and what a boss has
 * left always is: legendary actions are taken on other people's turns.
 * `ctx.barred`: its actions stand in the bar under the list (fight-bar.js).
 */
export function row(c, ctx) {
  const acts = c.kind === 'pc' || ctx.barred ? null : actsRow(c, ctx);
  const uses = usesRow(c, ctx);
  const marks = marksOf(c, statOf(c, ctx.monsters), ctx, { ask, aim: targetOf(c)?.id || null });
  const line = (all, words) => (all.length ? el('div', { class: 'btnrow marks', role: 'group', 'aria-label': `${words} ${c.name}` }, all) : null);
  const now = [uses, line(marks.now, 'Say of'), ctx.active ? acts : null].filter(Boolean);
  return {
    now: now.length ? el('div', { class: 'c-now' }, now) : null,
    more: [ctx.active ? null : acts, line(marks.more, 'Marks on'), effectsRow(c, ctx), handRow(c, ctx)].filter(Boolean),
  };
}

/* ------------------------------------------------------------------ */
/* out of nowhere                                                      */
/* ------------------------------------------------------------------ */

function behindScreen(redraw) {
  const mod = el('input', { type: 'number', value: '0', 'data-keep': 'behind:mod', 'aria-label': 'Bonus for the hidden roll' });
  const what = el('input', { type: 'text', placeholder: 'Stealth, Perception...', 'data-keep': 'behind:what',
    'aria-label': 'What the hidden roll is for' });
  const go = (mode, words) => el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Hidden roll, ${words}`,
    onClick: () => {
      rollHidden(what.value.trim(), mod.value, mode);
      redraw();
    } }, words);
  const box = el('details', { class: 'behind', 'data-keep': 'fold:behind', 'data-opened': 'false' },
    el('summary', {}, 'Behind the screen'),
    el('p', { class: 'muted fine' }, 'A d20 that no player and no Story sees.'),
    el('div', { class: 'builder-line' }, el('label', { class: 'grow' }, 'For', what), el('label', {}, 'Bonus', mod)),
    el('div', { class: 'btnrow' }, go('', 'd20'), go('adv', 'advantage'), go('dis', 'disadvantage')));
  const last = rolledList();
  if (last) box.append(last);
  return box;
}

/** What the builder gets: a foe in two taps, and the hidden die. */
export function build({ redraw }) {
  const quick = el('details', { class: 'quick-foes', 'data-keep': 'fold:quick-foes', 'data-opened': 'false' },
    el('summary', {}, 'Quick foe'),
    el('p', { class: 'muted fine' }, 'For the fight nobody planned. Each comes with an attack and counts towards how hard this is.'),
    el('div', { class: 'btnrow' }, QUICK_FOES.map((q) => el('button', { class: 'act ghost small', type: 'button',
      title: `AC ${q.ac}, ${q.hp} hit points`,
      onClick: () => {
        runner.addMonsters(q, 1);
        redraw();
      } }, `${q.name}, CR ${q.crText}`))));
  return [quick, behindScreen(redraw)];
}
