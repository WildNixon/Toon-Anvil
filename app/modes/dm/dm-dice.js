/**
 * The DM's own dice: any die, a check or a save of the fighter that is picked,
 * and an attack for a foe that came with no stat block. Nobody else sees a roll
 * of these: it is not in the Story, not on a phone, and gone on reload.
 */

import { el, sign, toast } from '../../core/store.js';
import { d20, parse, roll, rollOwn } from '../../core/dice.js';
import { cryptoRng } from '../../core/rng.js';
import { DAMAGE_TYPES } from '../../core/engine.js';
import { ABILITIES, ABILITY_NAMES } from '../../core/rules2024.js';
import { askSheet } from '../../ui/kit.js';
import * as runner from './runner.js';

const KEPT = 6;
const DICE = [4, 6, 8, 10, 12, 20, 100];
/** What was rolled, the newest first: [{ total, words }]. */
const rolled = [];
const keep = (total, words) => { rolled.unshift({ total, words }); rolled.length = Math.min(rolled.length, KEPT); };

const facesOf = (r) => `d20 ${r.faces.length > 1 ? `${r.faces.join(' and ')}, took ${r.nat}` : r.nat}${r.mod ? ` ${sign(r.mod)}` : ''}${
  (r.added || []).map((a) => `, ${a.n < 0 ? '' : '+'}${a.n} ${a.from}`).join('')}`;

/** One d20 that nobody else sees. */
export function rollHidden(what, mod, mode = '') {
  const r = d20({ mod: Number(mod) || 0, advantage: mode === 'adv', disadvantage: mode === 'dis', rng: cryptoRng('hidden') });
  keep(r.total, `${what ? `${what}: ` : ''}${facesOf(r)}`);
}

/** The last rolls as a list, or null. */
export const rolledList = () => (rolled.length ? el('ul', { class: 'behind-list', 'aria-live': 'polite' }, rolled.map(({ total, words }, i) => el('li', { class: i ? 'muted' : '' },
  el('strong', { class: 'mono' }, String(total)), ` ${words}`))) : null);

/**
 * The dice as a sheet. `c` is the fighter it is for, or null, and `stat` its
 * stat block, whose bonuses are then on the buttons.
 */
export function openDice(c = null, stat = null) {
  const form = { mode: '', mod: 0, n: 1 };
  return askSheet(c ? `Roll for ${c.name}` : 'Roll dice', () => {
    const out = el('div', { class: 'dm-dice-out' });
    const show = () => out.replaceChildren(rolledList() || el('p', { class: 'muted fine' }, 'Only you see these.'));
    const number = (k, words, min, max) => el('label', {}, words, el('input', { type: 'number', inputmode: 'numeric', min, max, value: form[k],
      onInput: (e) => { form[k] = Math.max(min, Math.min(max, Math.trunc(Number(e.target.value)) || 0)); } }));
    const ways = [['', 'Normal'], ['adv', 'Advantage'], ['dis', 'Disadvantage']].map(([id, words]) => el('button', { type: 'button', class: 'act ghost small', 'aria-pressed': String(!id),
      onClick: (e) => { form.mode = id; ways.forEach((b) => b.setAttribute('aria-pressed', String(b === e.currentTarget))); } }, words));
    const die = (sides) => el('button', { type: 'button', class: 'act small', 'aria-label': `Roll d${sides}`, onClick: () => {
      const n = Math.max(1, form.n);
      if (sides === 20 && n === 1) rollHidden('', form.mod, form.mode);
      else {
        const r = roll(`${n}d${sides}`, { rng: cryptoRng('hidden') });
        keep(r.total + form.mod, `${n}d${sides}: ${r.rolls[0].values.join(', ')}${form.mod ? ` ${sign(form.mod)}` : ''}`);
      }
      show();
    } }, `d${sides}`);
    const own = (ability, kind, mod) => el('button', { type: 'button', class: 'act ghost small', 'aria-label': `${ABILITY_NAMES[ability]} ${kind}, ${sign(mod)}`, onClick: () => {
      const r = rollOwn(runner.ownRoll(c, mod + form.mod, kind, `${kind}:${ability}`), { advantage: form.mode === 'adv', disadvantage: form.mode === 'dis' }, cryptoRng('hidden'));
      keep(r.total, `${c.name}, ${ABILITY_NAMES[ability]} ${kind}: ${facesOf(r)}`);
      show();
    } }, `${kind === 'save' ? 'Save' : 'Check'} ${sign(mod)}`);
    const rows = c && stat?.abilities ? ABILITIES.filter((a) => Number.isFinite(stat.abilities[a]?.mod)).map((a) => el('div', { class: 'dm-dice-own' },
      el('span', {}, ABILITY_NAMES[a]), own(a, 'check', stat.abilities[a].mod), own(a, 'save', stat.abilities[a].save ?? stat.abilities[a].mod))) : [];
    show();
    return [out, el('div', { class: 'dm-dice-how' }, number('n', 'How many', 1, 40), number('mod', 'Add', -99, 99)),
      el('div', { class: 'btnrow', role: 'group', 'aria-label': 'How a d20 is rolled' }, ways),
      el('div', { class: 'btnrow dm-dice-all', role: 'group', 'aria-label': 'Dice' }, DICE.map(die)),
      rows.length ? el('div', { class: 'dm-dice-owns', role: 'group', 'aria-label': `What ${c.name} rolls` }, rows) : ''];
  }, 'Close');
}

/** An attack for one that has no stat block: written once, and a button from then on. */
export async function writeAttack(c, redraw) {
  const form = { name: 'Strike', bonus: '4', dice: '1d8+2', type: 'slashing', far: false };
  const said = await askSheet(`An attack for ${c.name}`, (done) => {
    const wrong = el('p', { class: 'fine', role: 'alert' });
    const field = (k, words, attrs) => el('label', {}, words, el('input', { value: form[k], ...attrs, onInput: (e) => { form[k] = e.target.value; } }));
    const good = () => {
      if (!form.name.trim()) return 'Give it a name.';
      if (!/^[+-]?\d{1,2}$/.test(form.bonus.trim())) return 'To hit is a number, like 4.';
      try { if (!/^\d{1,2}d\d{1,3}(\s*[+-]\s*\d{1,3})?$/i.test(form.dice.trim()) || !parse(form.dice)) throw new Error(); } catch { return 'Damage reads like 1d8+2.'; }
      return '';
    };
    return [el('div', { class: 'dm-dice-write' }, field('name', 'Name', { type: 'text', maxLength: 40 }), field('bonus', 'To hit', { type: 'text', inputmode: 'numeric' }), field('dice', 'Damage', { type: 'text' }),
      el('label', {}, 'Kind of damage', el('select', { onChange: (e) => { form.type = e.target.value; } }, DAMAGE_TYPES.map((t) => el('option', { value: t, selected: t === form.type || null }, t))))),
    el('label', { class: 'check' }, el('input', { type: 'checkbox', onChange: (e) => { form.far = e.target.checked; } }), 'From a distance'), wrong,
    el('button', { type: 'button', class: 'act sheet-act', onClick: () => { wrong.textContent = good(); if (!wrong.textContent) done(true); } }, 'Keep it')];
  });
  if (!said) return;
  runner.writeAttack(c.id, { ...form, bonus: Number(form.bonus), name: form.name.trim(), dice: form.dice.replace(/\s+/g, '') });
  toast(`${c.name} has ${form.name.trim()}`, 'ok');
  redraw();
}
