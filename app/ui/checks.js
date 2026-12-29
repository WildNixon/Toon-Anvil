/**
 * Checks on a phone: skills, abilities, saves and tools, a page to each, and one sheet
 * that makes a roll ready. The sheet says the chance and what it is made of, takes a DC
 * the DM said, another ability, and Advantage; then one button rolls.
 *
 * It rolls nothing itself: `does` is the sheet's own { rollCheck, rollAbility, rollSave,
 * toolLines, help, chart, weigh }, so this is the same check as on a wide screen.
 */

import { cap, el, getState, inWords, sign } from '../core/store.js';
import { chanceWords, checkChance, ABILITY_NAMES } from '../core/fight.js';
import { ABILITIES } from '../core/rules2024.js';
import { tiltWords } from '../core/tilts.js';
import { byFace } from '../core/tablerules.js';
import { hasMind } from '../modes/sheet/extras.js';
import { arm, armed } from '../modes/sheet/rollmode.js';
import { scroller, switcher } from './frame.js';
import { askSheet } from './kit.js';

let page = 'skills';
const PAGES = [['skills', 'Skills'], ['abilities', 'Abilities'], ['saves', 'Saves'], ['tools', 'Tools']];

/** The hero as they are now: a Help may arrive while a roll is being made ready. */
const fresh = (d) => { const now = getState().derived; return now?.id === d.id ? now : d; };
/** The dice in this hero's hand that could still be added after it: what somebody gave them, and Tactical Mind. */
const inHand = (d, kind) => (!d ? [] : [...(d.offers || []).filter((o) => !o.less && o.keys.some((k) => k.split(':')[0] === kind)), ...(kind === 'check' && hasMind(d) ? [{ from: 'Tactical Mind', dice: '1d10' }] : [])]);

const partWords = (parts) => (parts || []).filter((p) => p?.n).map((p) => `${sign(p.n)} ${p.what}`).join(', ');

/**
 * The sheet that makes a roll ready. `make(ability)` gives what is rolled, `roll(own, dc)`
 * rolls it. `abilities` is false for a roll that has only its own. `note` is said under it.
 */
export async function readyCheck(title, { make, roll, kind = 'check', abilities = false, dc = null, note = '' }) {
  // A tool that no book has says no ability of its own.
  const usual = Boolean(make(''));
  let ability = usual ? '' : ABILITIES[0];
  let own = make(ability);
  let against = dc === null ? '' : String(dc);
  const now = () => (/^[1-9]\d?$/.test(against.trim()) ? Number(against) : null);
  const yes = await askSheet(title, (done) => {
    const odds = el('div', { class: 'f-odds' });
    const words = el('div', { class: 'f-cast-words' });
    const go = el('button', { type: 'button', class: 'act f-main sheet-act', onClick: () => done(true) });
    const lean = el('div', {});
    const paint = () => {
      const target = now();
      const mode = { advantage: armed() === 'adv', disadvantage: armed() === 'dis' };
      const pull = Number(Boolean(own.advantage || mode.advantage)) - Number(Boolean(own.disadvantage || mode.disadvantage));
      const naturals = byFace(getState().tableRules, kind);
      const chance = (...dice) => checkChance({ ...own, dice: [...(own.dice || []), ...dice], naturals }, target, mode);
      const p = target === null || own.fails ? null : chance();
      const hand = p === null || p >= 1 ? [] : inHand(getState().derived, kind).map((x) => `${chanceWords(chance(x)).figure} with ${x.from}`);
      const said = p === null ? null : chanceWords(p);
      // Where the face of a 20 or a 1 decides, it is 2 to 20. What cannot fail needs nothing.
      const need = p === null || p >= 1 || own.dice?.length ? null : naturals ? Math.min(20, Math.max(2, target - own.mod)) : Math.max(1, target - own.mod);
      odds.replaceChildren(el('strong', {}, own.fails ? 'Fails' : said ? said.figure : sign(own.mod)), said ? el('span', { class: 'vh' }, `, ${said.words},`) : '', el('span', {}, own.fails ? inWords(getState().derived?.condition.fails || []) || 'by the rules' : said ? `against DC ${target}` : 'on the d20'));
      words.replaceChildren(...[need !== null && need <= 20 ? el('p', {}, el('b', { class: 'f-need' }, `${need}+`), pull > 0 ? ' on either die' : pull < 0 ? ' on both dice' : ' on the die')
        : need !== null ? el('p', { class: 'is-bad' }, `It needs ${need}, more than the die has.`) : null,
      el('p', {}, partWords(own.parts) || 'Nothing is added.', (own.dice || []).map((x) => ` ${x.less ? '-' : '+'}${x.dice} ${x.from}`).join('')),
      pull || tiltWords(own.tilt).length ? el('p', { class: pull < 0 ? 'is-bad' : '' }, [pull > 0 ? 'Advantage' : pull < 0 ? 'Disadvantage' : 'Neither', tiltWords(own.tilt).join(', ')].filter(Boolean).join(': ')) : null,
      hand.length ? el('p', {}, `To add after it: ${hand.join(', ')}.`) : null,
      own.unsaid?.length ? el('p', { class: 'fine' }, `Not counted: ${inWords(own.unsaid)}.`) : null,
      note ? el('p', { class: 'fine' }, note) : null].filter(Boolean));
      go.textContent = own.fails ? 'Say that it fails' : `Roll ${title} ${sign(own.mod)}`;
      lean.replaceChildren(switcher('How it is rolled', [['', 'Normal'], ['adv', 'Advantage'], ['dis', 'Disadvantage']], armed() || '', (m) => { arm(m || null); paint(); }));
    };
    const typed = el('input', { type: 'text', inputmode: 'numeric', maxlength: '2', autocomplete: 'off', value: against, 'data-keep': 'check:dc', placeholder: 'If the DM said it',
      onInput: (e) => { against = e.target.value; paint(); }, onKeydown: (e) => { if (e.key === 'Enter') { e.preventDefault(); done(true); } } });
    paint();
    return el('div', { class: 'f-check' }, el('div', { class: 'f-cast' }, odds, words),
      el('div', { class: 'f-check-more' }, el('label', {}, 'Against DC', typed),
        abilities ? el('label', {}, 'With', el('select', { 'aria-label': 'With another ability', 'data-keep': 'check:ability', onChange: (e) => { ability = e.target.value; own = make(ability); paint(); } },
          usual ? el('option', { value: '' }, 'usual ability') : null, ABILITIES.map((ab) => el('option', { value: ab }, ABILITY_NAMES[ab])))) : null), lean, go);
  }, 'Back');
  if (yes) await roll(make(ability) || own, now()); else arm(null);
}

const line = (cls, keep, name, small, mod, onClick, label = null) => el('button', { type: 'button', class: `f-check-one ${cls}`, 'data-keep': keep, 'aria-label': label, onClick },
  el('span', { class: 'f-dot', 'aria-hidden': 'true' }), el('span', { class: 'f-check-name' }, name, small ? el('small', {}, small) : null), el('strong', {}, sign(mod)));
const leaning = (x) => (x.advantage === x.disadvantage ? '' : x.advantage ? 'advantage' : 'disadvantage');

function skills(d, does) {
  return el('div', { class: 'f-checks' }, Object.entries(d.skills).map(([skill, info]) => {
    const own = d.checkFor({ skill, ability: '' });
    return line(`skill${info.expertise ? ' is-expert' : info.proficient ? ' is-prof' : ''}`, `skill:${skill}`, cap(skill), info.other ? `or as ${ABILITY_NAMES[info.other.ability]}` : leaning(own), own.mod,
      () => readyCheck(cap(skill), { make: (ability) => fresh(d).checkFor({ skill, ability }), roll: does.rollCheck, abilities: true,
        note: [info.from ? `Trained in it by ${info.from}.` : '', info.other ? `You can make it as a ${ABILITY_NAMES[info.other.ability]} check: ${info.other.from}.` : ''].filter(Boolean).join(' ') }));
  }));
}

const abilityRows = (d, does) => el('div', { class: 'f-checks is-wide' }, ABILITIES.map((ab) => {
  const own = does.abilityOwn(d, ab);
  return line('ability-check', `ability:${ab}`, ABILITY_NAMES[ab], `score ${d.abilities[ab]}${leaning(own) ? `, ${leaning(own)}` : ''}`, own.mod,
    () => readyCheck(`${ABILITY_NAMES[ab]} check`, { make: () => does.abilityOwn(fresh(d), ab), roll: (o, dc) => does.rollAbility(fresh(d), ab, dc) }));
}));

const saves = (d, does) => el('div', { class: 'f-checks is-wide' }, ABILITIES.map((ab) => {
  const own = does.saveOwn(d, ab);
  return line(`ability-save${own.proficient ? ' is-prof' : ''}`, `save:${ab}`, `${ABILITY_NAMES[ab]} save`, own.fails ? 'fails by the rules' : [own.proficient ? 'proficient' : '', leaning(own)].filter(Boolean).join(', '), own.mod,
    () => readyCheck(`${ABILITY_NAMES[ab]} save`, { kind: 'save', make: () => does.saveOwn(fresh(d), ab), roll: (o, dc) => does.rollSave(fresh(d), ab, dc) }),
    `${ABILITY_NAMES[ab]} saving throw, ${sign(own.mod)}${own.proficient ? ', proficient' : ''}${leaning(own) && `, with ${leaning(own)}`}`);
}));

/**
 * The tools as a wide screen has them. There the DC and another ability stand over the
 * skills; here every roll of a tool is made ready in the same sheet as a skill.
 */
function toolRows(d, does) {
  const rows = does.toolLines(d);
  for (const fold of rows.flatMap((n) => [...n.querySelectorAll('details.tool')])) {
    const tool = fold.dataset.keep.slice('tool:'.length);
    const skill = fold.querySelector('.tool-skill select')?.value || '';
    const make = (ability) => fresh(d).checkFor({ tool, skill, ability });
    const ready = (dc) => readyCheck(make('')?.label || tool, { make, roll: does.rollCheck, abilities: true, dc });
    if (!fold.querySelector('.tool-roll')) {
      const said = fold.querySelector('p.fine');
      if (said) said.textContent = 'The book has no such tool, so it does not say which ability it takes. Choose one as you roll, or a skill here.';
      said?.after(el('div', { class: 'tool-roll' }, el('div', {}), el('button', { type: 'button', class: 'act', 'data-keep': `tool:${tool}:roll`, 'aria-label': `Roll ${tool}` }, 'Roll')));
    }
    fold.addEventListener('click', (e) => {
      const at = e.target.closest?.('.tool-roll button, .tool-task');
      if (!at) return;
      e.stopPropagation();
      ready(at.matches('.tool-task') ? Number(/\d+/.exec(at.querySelector('.tool-dc').textContent)[0]) : null);
    }, true);
  }
  // The chance beside each task is filled in when the roll mode is told, and that is now.
  arm(armed());
  return rows;
}

/** "WIS replaces STR for attacks", under the scores it is about. */
const swaps = (d) => Object.entries(d.substitutions || {}).map(([scope, s]) => `${ABILITY_NAMES[s.with]} replaces ${ABILITY_NAMES[s.replace]} for ${scope}`).join('. ');

/** The row that picks a page, and the page. `name` is where it stands, for its scroll. */
export function checksBoard(name, d, does, redraw) {
  const tools = page === 'tools' ? toolRows(d, does) : [];
  const body = page === 'skills' ? skills(d, does) : page === 'abilities' ? [abilityRows(d, does), swaps(d) ? el('p', { class: 'hero-note' }, `${swaps(d)}.`) : null, does.chart(d)] : page === 'saves' ? saves(d, does)
    : [tools.length ? el('div', { class: 'f-tools' }, tools) : el('p', { class: 'fine' }, 'No tools in this hero\'s hands.'), does.help()];
  return [el('div', { class: 'f-pages' }, switcher('What to check', PAGES, page, (id) => { page = id; redraw(); })),
    scroller(`${name}:checks:${page}`, { class: 'f-checks-page' }, body)];
}
