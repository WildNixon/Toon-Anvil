/** The six ability scores, and the four ways to set them. */

import { el, getState, sign, sources, toast } from '../../core/store.js';
import { log } from '../../core/events.js';
import { rollAbilityScores } from '../../core/dice.js';
import { movedWords, preview, setScore } from '../../core/moved.js';
import {
  ABILITIES, ABILITY_NAMES, POINT_BUY_BUDGET, POINT_BUY_COST, STANDARD_ARRAY,
  abilityMod, arrayAssignment, placeScores, pointBuySpend, suggestPointBuy,
} from '../../core/rules2024.js';
import { draw, lazyFold, sheet, update } from './bench.js';

let swapping = null;        // the ability whose score is about to change places

const costOf = (v) => (v >= 8 && v < 15 ? POINT_BUY_COST[v + 1] - POINT_BUY_COST[v] : null);
const points = (n) => `${n} ${n === 1 ? 'point' : 'points'}`;

/** Points not spent yet, for the bar and for Ready. 0 for a hero whose scores were set another way. */
export function pointsLeft(ch) {
  if ((ch.abilityMethod || 'pointbuy') !== 'pointbuy') return 0;
  const { spent, outOfRange } = pointBuySpend(ch.abilities || {});
  return outOfRange.length ? 0 : Math.max(0, POINT_BUY_BUDGET - spent);
}

/** One up or one down, from the score as it is when the save gets its turn. */
const step = (ab, by) => update((c) => {
  const v = (c.abilities?.[ab] ?? 10) + by;
  const next = { ...(c.abilities || {}), [ab]: v };
  return v < 8 || v > 15 || (by > 0 && pointBuySpend(next).spent > POINT_BUY_BUDGET) ? c : setScore(c, ab, v);
});

const swap = (a, b) => update((c) => {
  const s = c.abilities || {};
  c.abilities = { ...s, [a]: s[b] ?? 10, [b]: s[a] ?? 10 };
  return c;
});

function suggest(cls, method) {
  return update((c) => {
    c.abilities = method === 'pointbuy' ? suggestPointBuy(cls)
      : placeScores(method === 'array' ? STANDARD_ARRAY : ABILITIES.map((a) => c.abilities?.[a] ?? 10), cls);
    return c;
  });
}

/** What one more point in each ability does, worked out on a copy. */
function nextPoint(ch) {
  const before = sheet().derived;
  return el('ul', { class: 'next-point' }, ABILITIES.map((ab) => {
    const now = ch.abilities?.[ab] ?? 10;
    const cost = costOf(now);
    if (cost === null) return el('li', {}, el('b', {}, ABILITY_NAMES[ab]), ` is at ${now}, as far as points go.`);
    const { rows } = preview(ch, (c) => setScore(c, ab, now + 1), sources(), before);
    return el('li', {}, el('b', {}, `${ABILITY_NAMES[ab]} to ${now + 1}`), ` costs ${points(cost)}: `,
      rows.length > 1 ? `${movedWords(rows.slice(1), 5)}.` : 'nothing yet, only the score itself.');
  }));
}

export function abilitiesPanel(ch, compendium) {
  const panel = el('div', { class: 'panel rivets', 'data-choice': 'scores' });
  panel.append(el('h3', {}, 'Ability scores'));

  const method = ch.abilityMethod || 'pointbuy';
  const methods = el('div', { class: 'joined gap-below', role: 'group', 'aria-label': 'How the scores are set' });
  for (const [key, label] of Object.entries({
    pointbuy: 'Point buy', array: 'Standard array', roll: 'Roll 4d6', manual: 'Manual',
  })) {
    methods.append(el('button', {
      type: 'button', 'aria-pressed': String(method === key),
      onClick: () => { swapping = null; update({ abilityMethod: key }); },
    }, label));
  }
  panel.append(methods);

  const { spent, over, outOfRange } = pointBuySpend(ch.abilities);
  if (method === 'pointbuy') {
    const purse = el('span', { class: `points${over ? ' is-over' : ''}`, 'aria-hidden': 'true' }, el('span', {}));
    purse.firstChild.style.width = `${Math.min(100, (spent / POINT_BUY_BUDGET) * 100)}%`;
    panel.append(el('p', { class: `points-said${over ? ' is-bad' : ''}` },
      `${spent} / ${POINT_BUY_BUDGET} points spent${over ? ' - over budget' : ''}`), purse);
    if (outOfRange.length) {
      // Scores that predate enforcement (rolled, imported, manual). Named,
      // not silently priced at zero - and never auto-rewritten.
      panel.append(el('p', { class: 'fine is-warn' },
        `Outside point buy's 8-15: ${outOfRange.map((a) => a.toUpperCase())
          .join(', ')} - bring them into range, or Manual keeps them.`));
    }
  }

  const cls = (compendium.classes || []).find((c) => c.id === String(ch.classes?.[0]?.class).toLowerCase());
  const row = el('div', { class: 'btnrow gap-below' });
  if (method === 'array') {
    panel.append(el('p', { class: 'muted' },
      `Assign ${STANDARD_ARRAY.join(', ')} across the six abilities.`));
    row.append(
      el('button', {
        class: 'act ghost small',
        title: '15 to Strength down through 8 to Charisma - a starting point',
        onClick: () => update((c) => {
          ABILITIES.forEach((a, i) => { c.abilities[a] = STANDARD_ARRAY[i]; });
          return c;
        }),
      }, 'Assign in order'));
  }
  if (method === 'roll') {
    row.append(el('button', {
      class: 'act ghost small',
      onClick: async () => {
        const rolls = rollAbilityScores().map((r) => r.total);
        toast(`Rolled: ${rolls.join(', ')}`);
        const { id, name } = getState().character;
        await update((c) => {
          ABILITIES.forEach((a, i) => { c.abilities[a] = rolls[i]; });
          return c;
        });
        // Each roll is a line, so that a table sees how often it was done.
        await log('journal', { text: `${name} rolled ability scores: ${rolls.join(', ')}.` }, { characterId: id });
      },
    }, 'Roll 4d6 drop lowest'));
  }
  if (cls && method !== 'manual') {
    const name = `${/^[aeiou]/i.test(cls.name) ? 'an' : 'a'} ${cls.name}`;
    row.append(el('button', { type: 'button', class: 'act ghost small', onClick: () => suggest(cls, method) },
      method === 'pointbuy' ? `Suggest for ${name}` : `Arrange for ${name}`));
  }
  if (row.childNodes.length) panel.append(row);

  const grid = el('div', { class: 'scores' });
  const assign = method === 'array' ? arrayAssignment(ch.abilities) : null;
  if (!['array', 'roll'].includes(method)) swapping = null;
  for (const ab of ABILITIES) {
    const score = ch.abilities?.[ab] ?? 10;
    // Everything on top of the score itself: background, feats, by hand.
    const total = sheet().derived?.abilities?.[ab] ?? score;
    const bonus = total - score;
    const cell = el('div', { class: 'stat' });
    cell.append(el('div', { class: 'k' }, ABILITY_NAMES[ab]));

    if (method === 'array') {
      // The array is a multiset: each value assignable once. The select
      // offers only what remains (plus the current value), so duplicates
      // cannot be CREATED here - pre-existing ones show red, never
      // auto-rewritten.
      const sel = el('select', {
        'aria-label': `${ABILITY_NAMES[ab]} assigned value`,
      });
      const offered = [...new Set([score, ...assign.remaining])]
        .sort((a, b) => b - a);
      for (const v of offered) {
        sel.append(el('option', { value: String(v), selected: v === score },
          String(v)));
      }
      if (assign.duplicates.includes(ab) || assign.unassigned.includes(ab)) {
        sel.classList.add('is-bad');
        sel.title = 'Not available from the standard array';
      }
      sel.addEventListener('change', () => {
        update((c) => { c.abilities[ab] = Number(sel.value); return c; });
      });
      cell.append(sel);
    } else {
      const isPB = method === 'pointbuy';
      cell.append(el('input', {
        type: 'number', min: isPB ? '8' : '1', max: isPB ? '15' : '30',
        value: String(score),
        'aria-label': `${ABILITY_NAMES[ab]} score`,
        onChange: (e) => {
          let v = parseInt(e.target.value, 10);
          if (!Number.isFinite(v)) v = score;
          if (isPB) {
            // Enforce, don't advise: out-of-range and over-budget changes
            // revert. Manual is the named escape hatch. The proposal is
            // computed from the LATEST character, not this input's render
            // closure - rapid sequential edits otherwise judge against a
            // stale set and let a 28th point slip through.
            if (v < 8 || v > 15) {
              toast("Point buy runs 8-15 - Manual keeps anything.", 'warn');
              e.target.value = String(score);
              return;
            }
            const latest = sheet().character?.abilities || ch.abilities;
            const check = pointBuySpend({ ...latest, [ab]: v });
            if (check.spent > POINT_BUY_BUDGET) {
              toast(`That would spend ${check.spent} of ${POINT_BUY_BUDGET} points`, 'warn');
              e.target.value = String(score);
              return;
            }
          }
          v = Math.max(1, Math.min(30, v));
          update((c) => { c.abilities[ab] = v; return c; });
        },
      }));
    }

    cell.append(el('div', { class: 'sub' },
      `${sign(abilityMod(total))}${bonus ? ` (${sign(bonus)} bonus)` : ''}`));
    if (method === 'pointbuy') {
      const cost = costOf(score);
      cell.append(el('div', { class: 'score-steps' },
        el('button', { type: 'button', class: 'act ghost small', disabled: score <= 8, 'aria-label': `${ABILITY_NAMES[ab]} down`, onClick: () => step(ab, -1) }, '\u2212'),
        el('button', { type: 'button', class: 'act ghost small', disabled: cost === null || cost > POINT_BUY_BUDGET - spent,
          'aria-label': `${ABILITY_NAMES[ab]} up${cost ? `, costs ${points(cost)}` : ''}`, onClick: () => step(ab, 1) }, '+')),
      el('div', { class: 'sub' }, cost === null ? 'at the top' : `next: ${points(cost)}`));
    }
    if (method === 'array' || method === 'roll') {
      cell.append(el('button', { type: 'button', class: 'act ghost small score-swap', 'aria-pressed': String(swapping === ab),
        'aria-label': swapping && swapping !== ab ? `Swap ${ABILITY_NAMES[swapping]} with ${ABILITY_NAMES[ab]}` : `Swap ${ABILITY_NAMES[ab]}`,
        onClick: () => {
          const from = swapping;
          swapping = from ? null : ab;
          if (from && from !== ab) swap(from, ab); else draw();
        } }, swapping === ab ? 'Moving' : swapping ? 'Put here' : 'Swap'));
    }
    grid.append(cell);
  }
  panel.append(grid);
  if (swapping) panel.append(el('p', { class: 'fine' }, `Pick the ability that changes places with ${ABILITY_NAMES[swapping]}.`));
  if (method === 'pointbuy' && sheet().derived) panel.append(lazyFold('build:next-point', 'What the next point does', () => nextPoint(ch)));

  // The background's own increase is a choice, in the panel below. This box
  // is for what no rule here accounts for: a DM's gift, a tome, a curse.
  panel.append(el('label', { class: 'field' },
    'Other bonuses, on top of your background and feats (comma list, e.g. dex+2, con+1)'));
  panel.append(el('input', {
    type: 'text', 'aria-label': 'Other bonuses',
    value: Object.entries(ch.abilityBonuses || {})
      .filter(([, v]) => v).map(([k, v]) => `${k}+${v}`).join(', '),
    placeholder: 'dex+2, con+1',
    onChange: (e) => {
      const bonuses = {};
      for (const part of e.target.value.split(/[,;]/)) {
        const m = /([a-z]{3})\s*\+?\s*(-?\d+)/i.exec(part.trim());
        if (m && ABILITIES.includes(m[1].toLowerCase())) {
          bonuses[m[1].toLowerCase()] = parseInt(m[2], 10);
        }
      }
      update({ abilityBonuses: bonuses });
    },
  }));

  return panel;
}
