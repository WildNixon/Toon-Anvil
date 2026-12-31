/**
 * What the tabs of the DM's one screen are made of. `S` is the screen as it
 * stands (screen-mode.js): the campaign, the scene, the heroes, and the ways to
 * save. Each function here takes it and gives back something to put on a tab.
 *
 * A gap is a thing the book leaves open. While the DM sets up it has the app's
 * line or a model's under it, to keep, to change or to leave out. While the
 * screen runs only what was kept is there.
 */

import { el, getState, sources, toast } from '../../core/store.js';
import { HOLES, offerFor, keepLine, dropLine, skipGap, dropDraft, linesOf, askWords, oddsOf, oddsWords, noticedWaits, keepNoticed, dropNoticed } from '../../core/screen.js';
import { newId } from '../../core/pages.js';
import { asDraft, madeLine } from './draft-keys.js';

export const btn = (words, onClick, { kind = 'ghost small', name = null, keep = null, off = false, pressed = null } = {}) => el('button', {
  type: 'button', class: `act ${kind}`, 'aria-label': name, 'data-keep': keep, disabled: off || null,
  'aria-pressed': pressed === null ? null : String(pressed), onClick }, words);
export const fine = (...words) => el('p', { class: 'muted fine' }, ...words);
export const box = (name, ...inside) => el('section', { class: 'panel rivets scr-box', 'aria-label': name }, el('span', { class: 'lvl' }, name), ...inside.flat().filter(Boolean));
export const fold = (key, name, inside, open = false) => el('details', { class: 'desk-fold', 'data-keep': `scr:fold:${key}`, open: open || null, 'data-opened': String(open) },
  el('summary', {}, name), ...[inside].flat().filter(Boolean));
/** One thing to have ready: done or not, a line about it, what to press. */
export const checkRow = (done, name, says, ...controls) => el('li', { class: `check-row${done ? ' is-done' : ''}` },
  el('span', { class: 'check-mark', 'aria-hidden': 'true' }, done ? '✓' : ''),
  el('div', { class: 'check-words' }, el('strong', {}, name, el('span', { class: 'vh' }, done ? ' (done)' : ' (to do)')), el('p', { class: 'muted fine' }, says)),
  el('div', { class: 'btnrow' }, ...controls));
export const area = (key, label, value, on, long = 1200) => el('label', { class: 'scr-line' }, el('span', { class: 'eyebrow' }, label),
  el('textarea', { rows: '3', maxlength: String(long), 'data-keep': `scr:${key}`, onInput: (e) => on(e.target.value) }, value));
export const line = (key, label, value, on, { type = 'text', long = 200, hint = '' } = {}) => el('label', { class: 'scr-line' }, el('span', { class: 'eyebrow' }, label),
  el('input', { type: type === 'number' ? 'text' : type, inputmode: type === 'number' ? 'numeric' : null, maxlength: String(long), value, placeholder: hint, 'data-keep': `scr:${key}`, onInput: (e) => on(e.target.value) }));
export const pick = (key, label, options, value, on) => el('label', { class: 'scr-line' }, el('span', { class: 'eyebrow' }, label),
  el('select', { 'data-keep': `scr:${key}`, onChange: (e) => on(e.target.value) }, options.map(([id, words]) => el('option', { value: id, selected: id === value || null }, words))));

export const percent = (p) => `${Math.round(p * 100)}%`;
/** A chance as a bar with its number: never the colour alone. */
export const chance = (p, words = percent(p)) => el('span', { class: 'scr-chance' }, el('span', { class: 'scr-chance-bar', 'aria-hidden': 'true' }, el('span', { style: `width:${percent(p)}` })), el('span', { class: 'num' }, words));

/** What the party's chances are at one check, in a line. */
export function oddsLine(S, ask, dc) {
  if (!S.heroes.length) return null;
  const odds = oddsOf(S.heroes, ask, dc, getState().tableRules, sources().equipment);
  const best = odds.best;
  return el('div', { class: 'scr-odds' }, chance(best.p), el('span', { class: 'muted fine' },
    ask.save ? `${best.name} is the likeliest to make it.${odds.each.length > 1 ? ` ${odds.worst.name}: ${percent(odds.worst.p)}.` : ''}` : `${best.name}. ${oddsWords(odds)}${odds.each.length > 1 ? `. One of them making it: ${percent(odds.any)}` : ''}.`));
}
export const checkName = (c) => `DC ${c.dc} ${askWords(c.ask)}`;

/* ------------------------------------------------------------------ */
/* the lines that were kept, and the gaps                              */
/* ------------------------------------------------------------------ */

const BY = { app: 'The app wrote this', ai: 'A model wrote this' };
const view = { edit: null, text: '', when: '', turn: new Map() };       // what is being written, and how often "Another" was pressed

/** What the DM kept for this tab: "If ...", and what then. */
export function keptLines(S, tab, kinds = null) {
  if (!S.scene) return [];
  return linesOf(S.scene).filter((l) => l.tab === tab && (!kinds || kinds.includes(l.kind))).map((l) => {
    if (view.edit === l.id) return editor(S, { ...l }, l.when);
    return el('div', { class: 'scr-if', 'data-line': l.id }, l.when ? el('p', { class: 'scr-when' }, `If ${l.when}`) : null, el('p', {}, l.text),
      S.run ? null : el('div', { class: 'btnrow' }, BY[l.by] ? el('span', { class: 'chip' }, BY[l.by]) : null,
        btn('Change', () => { Object.assign(view, { edit: l.id, text: l.text, when: l.when }); S.redraw(); }, { name: `Change: ${l.text.slice(0, 60)}` }),
        btn('Take it off', () => S.page((now) => dropLine(now, l.id)), { name: `Take it off: ${l.text.slice(0, 60)}` })));
  });
}

function editor(S, to, when = '') {
  const own = !to.gap;
  return el('div', { class: 'scr-gap is-editing' }, own ? line(`when:${to.id}`, 'If', view.when, (v) => { view.when = v; }, { hint: 'they ring the bell' }) : el('p', { class: 'scr-when' }, `If ${when}`),
    area(`text:${to.id}`, 'What happens', view.text, (v) => { view.text = v; }),
    el('div', { class: 'btnrow' }, btn('Keep it', async () => {
      if (!view.text.trim()) { toast('Write what happens first', 'warn'); return; }
      const kept = { id: to.id, tab: to.tab, kind: to.kind, when: own ? view.when : when, text: view.text, by: 'dm' };
      if (await S.page((now) => keepLine(now, kept))) { view.edit = null; S.redraw(); }
    }, { kind: 'small', keep: `scr:keep:${to.id}` }), btn('Never mind', () => { view.edit = null; S.redraw(); })));
}

/** The gaps of a tab, while the DM sets up. `kinds` keeps to some of them. */
export function gapList(S, tab, kinds = null) {
  if (S.run || !S.scene) return [];
  return S.gaps.filter((g) => g.tab === tab && (!kinds || kinds.includes(g.kind))).map((g) => {
    if (view.edit === g.id) return editor(S, { ...g, gap: true }, g.when);
    const draft = S.drafts.find((d) => d.id === g.id);
    const n = view.turn.get(g.id) || 0;
    const text = draft?.text || offerFor(g, { level: S.level, n });
    const keep = () => S.page((now) => keepLine(now, { ...g, text, by: draft ? 'ai' : 'app' }));
    const body = el('div', { class: 'scr-gap', 'data-gap': g.kind }, el('p', { class: 'scr-when' }, `If ${g.when}`), fine(g.why),
      el('p', { class: 'scr-offer' }, el('span', { class: 'chip warn' }, draft ? 'A model wrote this' : 'The app suggests'), ' ', text));
    const more = [btn('Write my own', () => { Object.assign(view, { edit: g.id, text: draft ? text : '', when: g.when }); S.redraw(); }, { name: `Write my own: if ${g.when}` }),
      btn('Not needed', () => S.page((now) => skipGap(now, g.id)), { name: `Not needed: if ${g.when}` })];
    if (draft) {
      body.append(...[madeLine(draft.made)].filter(Boolean));
      return asDraft(body, { key: g.id, name: text.slice(0, 60), keep, drop: () => S.page((now) => dropDraft(now, g.id)), more, busy: S.writing,
        // The first one stays until another is there.
        another: S.canFill ? () => S.again('fill', { only: g.id }) : null });
    }
    body.append(el('div', { class: 'btnrow' }, btn('Keep', keep, { kind: 'small', name: `Keep: ${text.slice(0, 60)}`, keep: `scr:gap:${g.id}` }),
      btn('Another', () => { view.turn.set(g.id, n + 1); S.redraw(); }, { name: `Another idea: if ${g.when}`, keep: `scr:another:${g.id}` }), ...more));
    return body;
  });
}

/** What a model found missing when it read the book: a draft like the others. Kept, it is a thing that is open here. */
export function noticedList(S, tab) {
  if (S.run || !S.scene) return [];
  return noticedWaits(S.scene).filter((x) => HOLES[x.kind].tab === tab).map((x) => {
    const body = el('div', { class: 'scr-gap', 'data-noticed': x.kind }, el('p', { class: 'scr-when' }, HOLES[x.kind].name),
      el('p', { class: 'scr-offer' }, el('span', { class: 'chip warn' }, 'A model noticed this'), ' ', x.text), ...[madeLine(x.made)].filter(Boolean),
      fine('Kept, it is one more open thing here, for you or the helper to fill.'));
    return asDraft(body, { key: x.id, name: x.text.slice(0, 60), keep: () => S.page((now) => keepNoticed(now, x.id)), drop: () => S.page((now) => dropNoticed(now, x.id)) });
  });
}

/** One of the DM's own, on any tab. */
export function ownLine(S, tab) {
  if (S.run || !S.scene) return null;
  const id = `new:${tab}`;
  if (view.edit?.startsWith(id)) return editor(S, { id: view.edit.slice(id.length + 1), tab, kind: 'own' });
  return btn('Add a line of my own', () => { Object.assign(view, { edit: `${id}:${newId('ln')}`, text: '', when: '' }); S.redraw(); }, { keep: `scr:own:${tab}` });
}
export const forgetWriting = () => { view.edit = null; };
