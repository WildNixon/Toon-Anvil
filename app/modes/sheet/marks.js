/**
 * What the table counts on a thing in the pack: marks of wear, which whoever
 * owns the thing puts on and mends, and the heights of a thing that grows,
 * which the DM gives. What they do to the numbers is in core/items.js.
 */

import { el, getState, toast } from '../../core/store.js';
import * as sfx from '../../core/sfx.js';
import { canWear, wearSays } from '../../core/items.js';
import { isVeiled } from '../../core/veil.js';
import { settingsOf } from '../../core/tablerules.js';
import { doesAt, gone, heightAt, isGrowth, markOne, standOf, hasMark } from '../../core/trackers.js';
import { saveWorked } from '../../app.js';
import { secondTap } from '../../ui/taps.js';

const rules = () => getState().tableRules;
const ofWear = () => settingsOf(rules(), 'wear');
const plays = (it) => Boolean(rules()?.get('wear')?.state.on) && canWear(it);

/** "2 of 3 marks, -2 to attack rolls", under the name of a thing that has any. */
export function wearWords(it) {
  const said = wearSays(it, rules());
  return said ? el('small', { class: 'item-worn' }, said) : null;
}

/** One mark more, one mended. Of a stack one is taken off for it. */
export function wearRow(it, redraw) {
  if (!plays(it)) return null;
  if (isVeiled(it)) return el('small', { class: 'item-worn muted' }, 'Say first what it is, and marks of wear can be put on it.');
  const { most } = ofWear();
  const n = standOf(it, 'wear');
  const press = (by) => async () => {
    if (secondTap(`wear:${it.id}:${by}`)) return;
    const fresh = `it-${Math.random().toString(36).slice(2, 12)}`;
    let now = null;
    const saved = await saveWorked((c) => {
      now = markOne(c, it.id, 'wear', (had) => (by > 0 ? Math.max(had, Math.min(most, had + by)) : Math.max(0, had + by)), fresh);
      if (!now) throw new Error(`${it.name} is not in the pack any more`);
    });
    if (saved && by > 0 && standOf(now, 'wear') >= most) sfx.play('breaks');
    if (saved) toast(`${it.name}: ${standOf(now, 'wear') || 'no'} mark${standOf(now, 'wear') === 1 ? '' : 's'} of wear`, 'ok');
    redraw();
  };
  const button = (words, by, off) => el('button', { type: 'button', class: 'act ghost small', 'aria-label': `${it.name}: ${words.toLowerCase()}`, 'data-keep': `wear:${it.id}:${by}`,
    disabled: off || null, onClick: press(by) }, words);
  return el('span', { class: 'item-marks' }, button('One mark more', 1, n >= most), n ? button('Mend one', -1) : null);
}

/** A thing that grows: what it is called now, what stands at each height it has reached, and what it gives. */
export function grownLines(it) {
  if (isVeiled(it) || !it.marks) return [];
  return (rules()?.list || []).filter((r) => isGrowth(r) && r.state.on && hasMark(it, r.id)).flatMap((r) => {
    const n = standOf(it, r.id);
    const at = heightAt(r, n);
    return [
      el('small', { class: 'item-grown' }, el('strong', {}, `${r.name}: `), at ? `height ${n}` : 'nothing has woken yet'),
      ...(at ? gone(r, n).split('\n\n').map((x) => el('small', {}, x)) : []),
      doesAt(r, n).length ? el('small', { class: 'item-grown-does' }, `While it is in use: ${doesAt(r, n).join(', ')}.`) : null,
      r.says ? el('small', {}, r.says) : null].filter(Boolean);
  });
}
