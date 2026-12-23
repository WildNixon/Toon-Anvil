/**
 * The chart kit. Every function takes one object and returns a
 * `figure.chart`: title, picture, legend, and a table of the same numbers.
 *
 * All of them also take:
 *   id      a name that stays the same across redraws. Give one whenever the
 *           screen rebuilds: the focus, an open table and a half-made edit
 *           are found again by it. Two charts on a screen may not share one.
 *   answer  a sentence under the title that says what the chart shows
 *   note    a line below the picture: what was counted, and what was not
 *   empty   the sentence to show instead when there is nothing to draw
 *
 * A row's `colour` is a token ('--chart-2'), a status ('good', 'warn', 'bad')
 * or a stored colour ('#2f5d50'). Left out, series take --chart-1 to 6.
 *
 * edit = { min, max, step, label: (row) => string,
 *          onCommit: async (row, value) => {}, valueText?: (row, value) => string }
 * onCommit gets the row that was passed in (with its `id`). If it throws, or
 * returns false, the old value comes back.
 */

import { flask, flasks, gems, dial, dials, gauge, abilityShape, hurt } from './things.js';
import { bars, diverging } from './rows.js';
import { lines, columns, histogram } from './plots.js';

export {
  flask, flasks, gems, dial, dials, gauge, abilityShape, hurt,
  bars, diverging, lines, columns, histogram,
};

const FORMS = {
  flask, flasks, gems, dial, dials, gauge, abilityShape, bars, diverging, lines, columns, histogram,
};

/** Draw what buildMetric() made; `more` adds an edit, an id, or a title. */
export function draw(built, more = {}) {
  const { form, ...rest } = { ...built, ...more };
  if (!FORMS[form]) throw new Error(`no chart called "${form}"`);
  return FORMS[form](rest);
}
