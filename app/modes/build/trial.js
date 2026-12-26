/** Try the hero in simulated fights, from Build. The engine is sim/herotry.js, fetched when it is asked for. */

import { cap, el, getState, sources } from '../../core/store.js';
import { draw } from './bench.js';

// What was measured, and for which hero as they were then. A hero who has
// changed since has no figure: an old one would be about somebody else.
let last = null;         // { print, result, error }
let running = null;      // { print, share, stopped }

const print = (ch) => JSON.stringify([ch.id, ch.species, ch.background, ch.classes, ch.abilities, ch.abilityBonuses, ch.skills, ch.feats,
  ch.choices, ch.toggles, ch.spells, ch.hp?.override, (ch.inventory || []).filter((i) => i.equipped)]);

async function run(ch) {
  const job = { print: print(ch), share: 0, stopped: false };
  running = job;
  draw();
  try {
    const { compendia, dataFile } = await import('../../core/db.js');
    const { tryHero } = await import('../../sim/herotry.js');
    const [{ monsters, spells }, { mechanics }] = [await compendia('monsters', 'spells'), await dataFile('spell-mechanics.json')];
    const result = await tryHero(ch, { sources: sources(), monsters, spells, mechanics, rest: async (share) => {
      job.share = share;
      const bar = document.querySelector('.trial-bar');
      if (bar) bar.value = share;
      await new Promise((r) => { setTimeout(r, 0); });
      return !job.stopped;
    } });
    if (result) last = { print: job.print, result };
  } catch (err) {
    last = { print: job.print, error: err.message };
  }
  if (running === job) running = null;
  draw();
}

const oneIn = (rate) => (rate < 0.005 ? 'almost never' : `1 fight in ${Math.max(1, Math.round(1 / rate))}`);

function answer({ none, mine, plain, best, coverage, classId, level }, caster) {
  const said = `The trial runs ${coverage.runs} of the ${coverage.of} things this hero's features do. Skills, movement and talk are not in it.`;
  if (none) return [el('p', {}, 'None of this hero\'s features can be tried in a fight yet, so there is no figure.'), el('p', { class: 'fine' }, said)];
  const row = (what, a, b) => el('tr', {}, el('th', { scope: 'row' }, what), el('td', {}, a), el('td', {}, b));
  return [
    el('table', { class: 'trial' }, el('thead', {}, el('tr', {}, el('td', {}, ''), el('th', { scope: 'col' }, 'This hero'), el('th', { scope: 'col' }, `Plain ${cap(classId)} ${level}`))),
      el('tbody', {}, row('Damage each turn', mine.damage.toFixed(1), plain.damage.toFixed(1)),
        row('Drops to 0', oneIn(mine.downRate), oneIn(plain.downRate)))),
    el('p', {}, best ? [el('b', {}, `${best.name} did the most: `), `${best.damage.toFixed(1)} of that damage each turn.`]
      : 'No single feature stood out from the luck of the dice.'),
    el('p', { class: 'fine' }, `${said} ${mine.fights} fights each, always the same ones, with three others in the party. `
      + `The plain hero has no subclass, the usual scores and the usual weapon${caster ? ', and may cast every spell on the class list, so a caster with few spells looks weaker here' : ''}.`)];
}

export function trialPanel(ch) {
  const now = print(ch);
  const panel = el('div', { class: 'panel rivets', id: 'hero-trial' }, el('h3', {}, 'Try the hero'));
  const mine = running?.print === now ? running : null;
  if (mine) {
    panel.append(el('p', {}, 'Fighting...'), el('progress', { class: 'trial-bar', max: '1', value: String(mine.share), 'aria-label': 'How far the trial is' }),
      el('div', { class: 'btnrow gap-above', 'data-reads': '' }, el('button', { type: 'button', class: 'act ghost small', onClick: () => { mine.stopped = true; } }, 'Stop')));
    return panel;
  }
  if (last?.print === now) {
    panel.append(...(last.error ? [el('p', { class: 'fine is-warn' }, `The trial did not run: ${last.error}`)]
      : answer(last.result, Boolean(getState().derived?.spellcasting))));
    if (!last.error) return panel;
  } else {
    panel.append(el('p', {}, 'Simulated fights at this level, beside a plain hero of the same class. It takes a few seconds and changes nothing.'));
  }
  if (running) running.stopped = true;
  panel.append(el('div', { class: 'btnrow', 'data-reads': '' }, el('button', { type: 'button', class: 'act ghost', onClick: () => run(ch) }, 'Try it in fights')));
  return panel;
}
