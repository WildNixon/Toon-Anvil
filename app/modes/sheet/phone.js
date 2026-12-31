/**
 * The Hero on a phone: one screen that says who they are and what is behind each of six
 * doors, and a page behind every door. sheet.js hands its own panels and hands over as
 * `parts`, so what is rolled, cast and chosen here is what a wide screen does.
 */

import { el, getState, inWords, sign } from '../../core/store.js';
import { go } from '../../app.js';
import { commandsOf } from '../../core/commands.js';
import { otherSpeeds } from '../../core/derive.js';
import { ABILITIES, columnsOf, leapSays } from '../../core/rules2024.js';
import { isOn, settingsOf, shownRules } from '../../core/tablerules.js';
import { art } from '../../ui/art.js';
import { checksBoard } from '../../ui/checks.js';
import { classOf, crest } from '../../ui/classes.js';
import { openSpell, readyAttack } from '../../ui/commands.js';
import { countsOf, countsPanel } from '../../ui/counts.js';
import { pips } from '../../ui/forecast.js';
import { door, doors, frame, liveSheet, openPage, pageOf, pageTop, sheetToo } from '../../ui/frame.js';
import { liveRecord } from '../../ui/components/liveside.js';
import { ABILITY_NAMES } from '../../core/fight.js';
import { extrasBar } from './extras.js';
import { armed, rollModeBar } from './rollmode.js';

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const best = (list) => [...list].sort((a, b) => b[1] - a[1])[0];

/** What is on this hero now, by name: conditions, what others gave, and what they hold. */
export const onThem = (character, d) => [...new Set([...(d.conditions || []), ...(d.exhaustion ? [`Exhaustion ${d.exhaustion}`] : []),
  ...(d.concentration ? [d.concentration] : []), ...(character.effects || []).filter((e) => !e.over).map((e) => e.name)])];

/** The two rests, on Now and behind the door of the Hero. */
export const restSheet = (restButtons) => liveSheet('Rest', () => {
  const [short, long, left] = restButtons(getState().characterId, 'act');
  return [el('p', { class: 'fine' }, 'A short rest spends hit dice, and gives back what says "short rest". A long rest gives back hit points, slots and the rest. Each says what it will do before it is taken.'),
    el('div', { class: 'btnrow rest-row hero-rests' }, short, long), left];
});

/** What is said under Initiative: how it is rolled here, and which way it leans. */
function howInitiative(d) {
  if (settingsOf(getState().tableRules, 'initiative')?.rolls === 'sides') return 'one roll a side';
  const tilt = Number(d.initiativeAdvantage) - Number(d.initiativeDisadvantage);
  return tilt ? `with ${tilt > 0 ? 'advantage' : 'disadvantage'}` : 'tap to roll';
}
/** Advantage that nobody can see is a wrong roll, and a save that is due may be given it here. */
const modeBar = (wanted) => (armed() || wanted ? el('div', { class: 'h-mode' }, rollModeBar()) : null);

/** What the table counts, in as few words as it goes, and the whole of it a tap away. */
function countsLine(heroId) {
  const list = countsOf(heroId);
  return list.length ? el('button', { type: 'button', class: 'act ghost small h-counts', 'data-keep': 'counts',
    onClick: () => liveSheet('Counts', () => countsPanel(heroId, 'f-counts') || el('p', { role: 'status' }, 'The table counts nothing now.')) },
  list.map((c) => `${c.rule.name} ${c.n} of ${c.top}`).join(', ')) : null;
}

const number = (label, sub, value, onClick = null) => el(onClick ? 'button' : 'div', { class: 'h-number', ...(onClick ? { type: 'button', 'data-keep': `hero:${label}`, onClick } : {}) },
  el('span', {}, label, el('small', {}, sub)), el('strong', {}, String(value)));

function hub({ d, character, redraw, classLine, inspire, choicesLeft, does, grantPanel, focusLine, due, restButtons, rareFold, heroNotes, houseRulesLine, missing, deathPanel, effectsPanel }) {
  const id = classOf(character);
  const top = Math.max(...ABILITIES.map((a) => d.mods[a]));
  const who = () => liveSheet(d.name || 'Your hero', () => [el('p', {}, [classLine(d), character.pronouns].filter(Boolean).join(', ')),
    [...otherSpeeds(d).map((x) => `Speed ${x} feet`), isOn(getState().tableRules, 'hard-ground', true) ? leapSays(d) : null, ...columnsOf(d).map((c) => `${c.name} ${c.value}`)].filter(Boolean).map((x) => el('p', { class: 'fine' }, x)), character.blurb ? el('p', { class: 'hero-blurb' }, character.blurb) : null,
    ...heroNotes(d), ...houseRulesLine(), rareFold(d, getState().character)]);
  const rules = shownRules(getState().tableRules).length;
  const page = el('div', { class: 'h-page' },
    el('button', { type: 'button', class: 'h-figure', 'aria-label': `${d.name}: more about them`, 'data-keep': 'hero:who', onClick: who }, (id && (art('class', id, 64) || crest(id, { size: 84 }))) || el('span', { class: 'room-letter' }, (d.name || '?').trim().charAt(0))),
    el('div', { class: 'h-numbers hero-vitals' }, number('Initiative', howInitiative(d), sign(d.initiative), () => does.rollInitiative(getState().derived)),
      number('Speed', d.condition.stop.length ? d.condition.stop[0].toLowerCase() : d.slowed.length ? 'feet, slowed' : 'feet', d.speeds.walk), number('Proficiency', 'bonus', sign(d.proficiencyBonus)), number('Passive', 'Perception', d.passivePerception)),
    el('dl', { class: 'h-abilities' }, ABILITIES.map((a) => el('div', { class: d.mods[a] === top ? 'is-best' : '' }, el('dt', {}, el('abbr', { title: ABILITY_NAMES[a] }, a.toUpperCase())), el('dd', {}, sign(d.mods[a]), el('small', {}, String(d.abilities[a])))))));

  const left = choicesLeft(character, d);
  const dying = d.hp.current === 0 && d.hp.max > 0;
  const wants = [...missing(character, d), due(character) || (!d.concentration && character.concentrationLast) ? focusLine(d) : null, character.toGive?.length ? effectsPanel() : null, grantPanel(character) || null, dying ? deathPanel(d) : null, modeBar(dying || due(character))].filter(Boolean);
  const [skill, bonus] = best(Object.entries(d.skills).map(([k]) => [k, d.checkFor({ skill: k }).mod]));
  const atk = [...d.attacks].sort((a, b) => Number(a.kind === 'unarmed') - Number(b.kind === 'unarmed'))[0];
  const sc = d.spellcasting;
  const slots = sc ? sc.slots.reduce((n, most, i) => [n[0] + Math.max(0, most - (sc.slotState[i + 1] || 0)), n[1] + most], sc.pact ? [sc.pact.n - (sc.pact.used || 0), sc.pact.n] : [0, 0]) : [0, 0];
  const pools = [...d.resources, ...(d.tablePools || [])].reduce((n, r) => [n[0] + r.current, n[1] + r.max], [0, 0]);
  const dice = d.hitDice.pools.reduce((n, p) => [n[0] + p.left, n[1] + p.max], [0, 0]);
  const on = onThem(character, d);
  const to = (page_) => () => openPage('sheet', page_, redraw);
  const counts = countsLine(character.id);
  return frame('hero', { label: 'Hero',
    top: [el('h2', { class: 'f-title' }, d.name || 'Unnamed', ' ', el('small', {}, classLine(d))),
      el('button', { type: 'button', class: `f-quiet h-inspired${character.inspiration ? ' is-lit' : ''}`, 'data-keep': 'inspire', 'aria-label': character.inspiration ? 'Heroic Inspiration: ready. Use it' : 'Gain Heroic Inspiration', onClick: () => inspire(!character.inspiration) }, art('rolls', 'inspiration', 32), character.inspiration ? 'Use it' : 'Gain it')],
    look: [wants, page, rules ? el('p', { class: 'fine h-rules' }, houseRulesLine()) : null],
    say: [left ? el('button', { type: 'button', class: 'h-choices', 'data-door': 'choices', 'data-keep': 'door:choices', onClick: to('choices') }, el('strong', {}, `${left} choice${left === 1 ? '' : 's'} to make`), ' ', counts ? null : el('small', {}, 'It is part of who they are')) : null, counts],
    act: doors(
      door({ id: 'checks', label: 'Checks', pic: 'die', sub: `Best: ${cap(skill)} ${sign(bonus)}`, onClick: to('checks') }),
      door({ id: 'attacks', label: 'Attacks', pic: 'combat', sub: atk ? `${atk.name} ${sign(atk.attackBonus)}` : 'Nothing in hand', onClick: to('attacks') }),
      door({ id: 'spells', label: 'Spells', pic: 'spell', sub: !sc ? 'None: this hero gets by without' : slots[1] ? `${slots[0]} of ${slots[1]} slots` : 'No slots', onClick: to('spells') }),
      door({ id: 'features', label: 'Features', pic: 'star', sub: pools[1] ? `${pools[0]} of ${pools[1]} to spend` : `${d.features.length} of them`, onClick: to('features') }),
      door({ id: 'defences', label: 'Defences', pic: 'shield', sub: on.length ? inWords(on.slice(0, 2)) : `Saves, hit dice ${dice[0]} of ${dice[1]}`, mark: on.length || null, onClick: to('defences') }),
      door({ id: 'rest', label: 'Rest', pic: 'moon', sub: 'Short or long', onClick: () => restSheet(restButtons) })),
    foot: null });
}

const levelHead = (n) => (n ? `Level ${n}` : 'Cantrips');

function attacks({ d, redraw, attackFacts, words, does }, ctx) {
  const all = commandsOf(d, []).filter((c) => c.kind === 'attack');
  const facts = attackFacts(d);
  return [facts.length ? el('p', { class: 'fine f-lead' }, `${cap(facts.join(', '))}.`) : null,
    el('ul', { class: 'f-rows' }, all.map((c) => el('li', {}, el('button', { type: 'button', class: 'f-row attack', 'data-keep': `atk:${c.name}`, 'aria-label': `Roll ${c.name}`, onClick: () => readyAttack(c, { ...ctx, does: { ...does, wordsOf: (atk, own) => words(atk, 1, own) }, extras: extrasBar, redraw }) },
      el('span', { class: 'f-row-words' }, el('strong', {}, c.name), el('small', {}, [`${c.atk.damage}${c.atk.damageBonus ? sign(c.atk.damageBonus) : ''} ${c.atk.damageTypes.join(' or ')}`, c.atk.proficient ? '' : 'not proficient', c.atk.mastery ? cap(c.atk.mastery) : ''].filter(Boolean).join(', '))),
      el('span', { class: 'f-row-side' }, sign(c.atk.attackBonus), el('small', {}, 'to hit'))))))];
}

function spells({ d, slots, does, choices }, ctx) {
  const sc = d.spellcasting;
  // A feat that brings spells brings none until they are picked.
  const picks = (d.choices || []).filter((c) => !c.value && /:(list|ability|cantrip-\d|spell)$/.test(c.key));
  const asked = picks.length ? choices(getState().character, { ...d, choices: picks }) : null;
  if (!sc) return [asked || el('p', { class: 'fine f-lead' }, 'No spells here: this hero gets by without them.')];
  const all = commandsOf(d, does.spells(d)).filter((c) => c.kind === 'spell');
  const levels = [...new Set(all.map((c) => c.spell.level))];
  return [asked, el('p', { class: 'fine f-lead' }, `Save DC ${sc.saveDc}, ${sign(sc.attackBonus)} to hit, cast with ${ABILITY_NAMES[sc.ability] || 'its own ability'}.`),
    sc.slots.some(Boolean) || sc.pact ? el('details', { class: 'fold h-slots', 'data-keep': 'fold:slots', 'data-opened': 'false' }, el('summary', {}, 'Slots', el('span', { class: 'fold-said' }, sc.slots.flatMap((most, i) => (most ? [` ${i + 1}: `, pips(most - (sc.slotState[i + 1] || 0), most)] : [])), sc.pact ? [' Pact: ', pips(sc.pact.n - (sc.pact.used || 0), sc.pact.n)] : null)), slots(sc)) : null,
    ...levels.flatMap((n) => [el('h3', { class: 'f-head' }, levelHead(n)), el('ul', { class: 'f-rows' }, all.filter((c) => c.spell.level === n).map((c) => el('li', {},
      el('button', { type: 'button', class: `f-row spell${c.off ? ' is-off' : ''}`, 'data-keep': `spell:${c.spell.id}`, 'aria-haspopup': 'dialog', onClick: () => openSpell(c, ctx) },
        art('schools', String(c.spell.school || '').toLowerCase()), el('span', { class: 'f-row-words' }, el('strong', {}, c.name), el('small', {}, [String(c.spell.castingTime || '').split(',')[0], c.spell.range, c.spell.concentration ? 'Concentration' : '', c.spell.ritual ? 'Ritual' : ''].filter(Boolean).join(', '))),
        c.off ? el('span', { class: 'f-row-side' }, el('small', {}, c.off)) : null))))]),
    all.length ? null : el('p', { class: 'fine f-lead' }, 'No spells chosen yet. They are picked in Build, under Spellbook.'), ...does.lost(d)];
}

const PAGES = {
  checks: ['Checks', ({ d, does, redraw }) => checksBoard('sheet:checks', d, does, redraw)],
  attacks: ['Attacks', attacks],
  spells: ['Spells', spells],
  features: ['Features', (p) => [p.d.resources.length || p.d.tablePools || p.d.toggles.length ? p.powers(p.d) : null, p.kitPanel(p.d), p.readinessPanel(p.d), p.remindPanel(p.d), p.madeChoicesPanel(p.d), p.featuresPanel(p.d)]],
  defences: ['Defences', (p) => [p.effectsPanel(), p.keptFailures(p.d), p.d.concentration || p.character.concentrationLast ? p.focusLine(p.d) : null, ...p.heroNotes(p.d), p.conditionsFold(p.d),
    el('p', { class: 'fine f-lead' }, `Armor Class ${p.d.ac}${p.d.acSource ? `, from ${p.d.acSource}` : ''}.`), p.defencesPanel(p.d)]],
  choices: ['To choose', (p) => [p.choices(p.character, p.d), ...p.subclassPanels()]],
};

export function heroPhone(parts) {
  const { d, character, redraw, does } = parts;
  // Somebody else's hero may be looked at, and is not played from here.
  if (!d) {
    return frame('hero-none', { label: 'Hero', look: el('div', { class: 'empty' }, 'No hero of yours is in hand.'),
      act: el('button', { type: 'button', class: 'act', onClick: () => go('lobby') }, 'Pick a hero') });
  }
  const id = pageOf('sheet');
  queueMicrotask(sheetToo);
  if (!PAGES[id]) return hub(parts);
  const [title, body] = PAGES[id];
  const ctx = { d, does, fight: liveRecord()?.started ? liveRecord() : null, redraw };
  const inside = body(parts, ctx);
  const own = id === 'checks';
  return frame(`hero-${id}`, { label: title, at: `sheet:${id}`, top: pageTop('sheet', 'Hero', title, redraw), scroll: !own,
    look: own ? el('div', { class: 'f-board' }, inside) : [parts.due(character) && id !== 'defences' ? parts.focusLine(d) : null, modeBar(parts.due(character)), inside] });
}
