/** The questions the rules ask of a hero, and their answers: used by Build and by the level-up page. */

import { cap, el, toast } from '../../core/store.js';
import { setChoice } from '../../core/derive.js';
import { forget } from '../../core/levelup.js';
import { field, picker, sheet, update } from './bench.js';

/** One question and its answer, wherever on the page it is asked. */
export function choiceField(c) {
  const box = field(c.name, picker(
    // What a score is today helps in choosing, and misleads once chosen.
    c.options.map((o) => ({ id: o.key,
      name: o.note && o.key !== c.value ? `${o.label} (${o.note})` : o.label })),
    c.value, (v) => {
      let lost = null;
      return update((next) => {
        const held = next.choices?.[c.key];
        const ticked = (list) => (list || []).some((s) => s.toLowerCase() === held);
        const before = ticked(next.skills);
        const out = answer(next, c, v);
        // Given up without a word: a tick from the class, or what another device answered.
        lost = c.ticks && held && held !== v && !c.ticks.given.includes(held) && !ticked(out.skills)
          && (before || held !== c.value) ? held : null;
        return out;
      }, () => lost && toast(`${cap(lost)} is given up.${v ? ` ${c.name}: ${cap(v)}.` : ''}`));
    }, 'Not chosen yet',
  ), c.key);
  box.querySelector('select').setAttribute('aria-label', c.name);
  if (c.problem) {
    box.append(el('p', { class: 'fine is-warn' },
      c.problem));
  }
  if (c.clear) {
    box.append(el('button', { class: 'act ghost small gap-above',
      onClick: () => update({ abilityBonuses: {} }) }, 'Clear the typed bonuses'));
  }
  return box;
}

/**
 * Written down by setChoice, as Play does it: a pick a rest can change goes
 * with the stances, and one that is part of who they are does not.
 */
function answer(next, c, v) {
  setChoice(next, c, v || '');
  if (c.panel !== 'feats') return next;
  next.choices = { ...(next.choices || {}) };
  // Another feat asks other questions, and another spell list has other spells.
  if (c.feat) forget(next.choices, c.key);
  if (c.key.endsWith(':list')) {
    for (const part of ['cantrip-1', 'cantrip-2', 'spell']) {
      delete next.choices[`${c.parent}:${part}`];
    }
  }
  return next;
}

export function featsPanel() {
  const { derived, compendium } = sheet();
  const all = (derived?.choices || []).filter((c) => c.panel === 'feats');
  if (!all.length) return null;
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Feats'));
  panel.append(el('p', { class: 'muted' }, 'What your background and levels give.'));

  const old = fileFeats();
  if (old) panel.append(old);
  for (const c of all.filter((x) => !x.parent)) {
    panel.append(featBox(c, all, compendium.feats || []));
  }
  // Questions left by a feat written into the old list by hand.
  const loose = all.filter((c) => c.parent && !all.some((x) => x.key === c.parent));
  if (loose.length) {
    panel.append(el('div', { class: 'grid two gap-above' },
      ...loose.map(choiceField)));
  }
  return panel;
}

/** One slot for a feat, with what the feat asks in turn. */
export function featBox(c, all, feats) {
  const box = el('div', { class: `feat-box${c.value ? '' : ' is-open'}` });
  const grid = el('div', { class: 'grid two' });
  grid.append(c.feat ? featField(c) : choiceField(c));
  for (const p of all.filter((x) => x.parent === c.key)) grid.append(choiceField(p));
  box.append(grid);
  const feat = c.feat && feats.find((f) => f.id === c.value);
  if (feat) box.append(featText(feat));
  if (c.feat && !c.value && c.blocked.length) {
    box.append(el('p', { class: 'fine' },
      `Not open to you here: ${notOpen(c.blocked, feats)}.`));
  }
  return box;
}

/**
 * Feats that came with the hero's file used to be a name and nothing more, so
 * some people typed what they do into the numbers. Nobody can tell which.
 */
export function fileFeats() {
  const { character, compendium } = sheet();
  const names = [...new Set(character?.feats || [])]
    .map((id) => (compendium.feats || []).find((f) => f.id === id)?.name).filter(Boolean);
  return names.length ? el('p', { class: 'fine' },
    `From this hero's file, and now counted: ${names.join(', ')}. `
    + 'If you had typed the bonus into the numbers by hand, take it out there.') : null;
}

/** A feat slot, with its feats under the headings the rules use. */
export function featField(c) {
  const box = choiceField(c);
  const sel = box.querySelector('select');
  for (const kind of [...new Set(c.options.map((o) => o.group))]) {
    const group = el('optgroup', { label: `${kind} feats` });
    c.options.forEach((o, i) => { if (o.group === kind) group.append(sel.options[i + 1]); });
    sel.append(group);
  }
  sel.value = c.value || '';
  return box;
}

/** Feats that are closed and why, a whole kind at once where one reason fits. */
export function notOpen(blocked, feats) {
  const kind = (b) => feats.find((f) => f.id === b.key).category;
  const out = [];
  for (const k of new Set(blocked.map(kind))) {
    const mine = blocked.filter((b) => kind(b) === k);
    const whole = mine.length === feats.filter((f) => f.category === k).length;
    const reasons = [...new Set(mine.map((b) => b.why))];
    if (whole && mine.length > 1 && reasons.length === 1) out.push(`${k} feats (${reasons[0]})`);
    else out.push(...mine.map((b) => `${b.label} (${b.why})`));
  }
  return out.join(', ');
}

export function featText(feat) {
  const fold = el('details', { class: 'fold' });
  fold.append(el('summary', {}, `What ${feat.name} does`));
  for (const para of feat.text.split('\n\n')) {
    fold.append(el('p', { class: 'fine' }, para.replaceAll('_', '')));
  }
  return fold;
}

/** The subclass of one class, the book's own and any homebrew written for it. */
export function subclassField(entry, index, compendium, homebrew, told = null) {
  const id = String(entry.class).toLowerCase();
  const cls = (compendium.classes || []).find((c) => c.id === id);
  const subs = [...(cls?.subclasses || []).map((x) => ({ id: x.id, name: x.name })),
    ...(homebrew || []).filter((h) => h.kind === 'subclass' && String(h.class || '').toLowerCase() === id)
      .map((h) => ({ id: h.id, name: `${h.name} (homebrew)` }))];
  return field('Subclass', picker(subs, entry.subclass, (v) => {
    const was = sheet().derived;
    return update((c) => { c.classes[index].subclass = v || null; return c; })
      .then(() => { if (v) told?.(was); });
  }, subs.length ? 'Choose...' : 'None available'), `subclass:${index}`);
}
