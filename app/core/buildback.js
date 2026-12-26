/**
 * What was changed in Build, so that it can be taken back.
 *
 * Only the choices that make a hero, each by itself: hit points, coin and the
 * pack are play, and going back to an old hero whole would undo an evening.
 * Kept in this browser, the last twenty for each hero.
 */

import { ABILITY_NAMES } from './rules2024.js';

export const MOST = 20;
const KEY = 'toonanvil.buildback';
const WHOLE = ['name', 'species', 'background', 'abilityMethod', 'abilityBonuses', 'classes', 'skills', 'expertise', 'feats', 'campaignId'];
const PARTS = ['abilities', 'choices', 'toggles', 'spells'];

const same = (a, b) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
const at = (ch, path) => path.reduce((o, k) => o?.[k], ch);

/** What differs between two versions of a hero: [{ path, from, to }]. `asked` are the keys of the questions, so a stance is left alone. */
export function buildDiff(before, after, asked = []) {
  const out = [];
  const add = (path) => {
    const [from, to] = [at(before, path), at(after, path)];
    if (!same(from, to)) out.push({ path, from, to });
  };
  for (const f of WHOLE) add([f]);
  for (const part of PARTS) {
    for (const k of new Set([...Object.keys(before[part] || {}), ...Object.keys(after[part] || {})])) {
      if (part !== 'toggles' || asked.includes(k)) add([part, k]);
    }
  }
  return out;
}

/** The hero with each `path` set to its `want`, or null when one of them no longer says `expect`. */
function put(ch, diff, expect, want) {
  if (diff.some((d) => !same(at(ch, d.path), d[expect]))) return null;
  const next = structuredClone(ch);
  for (const d of diff) {
    const last = d.path.at(-1);
    let box = next;
    for (const k of d.path.slice(0, -1)) { box[k] = { ...(box[k] || {}) }; box = box[k]; }
    if (d[want] !== undefined && d[want] !== null) box[last] = structuredClone(d[want]);
    else if (d.path.length === 1) box[last] = null;
    else delete box[last];
  }
  return next;
}

/** These changes taken back, or null when one of them has been changed again since. */
export const takenBack = (ch, diff) => put(ch, diff, 'to', 'from');
/** These changes made to the hero as they are now, or null when the ground has moved. */
export const applied = (ch, diff) => put(ch, diff, 'from', 'to');

/** One line for a list: "Dexterity 15 to 16", "Species: Elf to Orc". `label` names an id. */
export function diffWords(diff, label = (_, id) => id) {
  const words = diff.map(({ path: [field, part], from, to }) => {
    const said = (v) => (v === null || v === undefined || v === '' ? 'none' : label(part || field, v));
    if (field === 'abilities') return `${ABILITY_NAMES[part]} ${from ?? 10} to ${to ?? 10}`;
    if (field === 'classes') return `Classes: ${classWords(from, label)} to ${classWords(to, label)}`;
    if (['skills', 'expertise'].includes(field)) {
      const [a, b] = [from || [], to || []];
      const gone = a.filter((s) => !b.includes(s)); const come = b.filter((s) => !a.includes(s));
      return `${field === 'skills' ? 'Skills' : 'Expertise'}: ${[...come.map((s) => `${s} added`), ...gone.map((s) => `${s} dropped`)].join(', ')}`;
    }
    if (field === 'spells') return `${part === 'known' ? 'Cantrips' : 'Prepared spells'}: ${(from || []).length} to ${(to || []).length}`;
    if (field === 'choices' || field === 'toggles') return `${label('question', part)}: ${said(from)} to ${said(to)}`;
    if (field === 'abilityBonuses') return 'Other bonuses';
    if (field === 'abilityMethod') return 'How the scores are set';
    return `${{ name: 'Name', species: 'Species', background: 'Background', feats: 'Feats', campaignId: 'Campaign' }[field]}: ${said(from)} to ${said(to)}`;
  });
  // A species or a class takes its old answers with it. The first thing is what was pressed.
  const lead = words.findIndex((w) => /^(Species|Background|Classes)/.test(w));
  if (lead >= 0) return words[lead];
  return words.slice(0, 2).join('; ') + (words.length > 2 ? ` and ${words.length - 2} more` : '');
}

const classWords = (list, label) => (list || []).map((c) => `${label('class', c.class)} ${c.level}${c.subclass ? ` (${label('subclass', c.subclass)})` : ''}`).join(' and ') || 'none';

/* ------------------------------------------------------------------ */
/* in this browser                                                     */
/* ------------------------------------------------------------------ */

let kept = null;
function all() {
  if (!kept) { try { kept = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch { kept = {}; } }
  return kept;
}
function save() { try { localStorage.setItem(KEY, JSON.stringify(kept)); } catch { /* for as long as the page is open */ } }

/** The changes of one hero, the newest first: [{ at, words, diff }]. */
export const changesOf = (id) => all()[id] || [];

export function remember(id, words, diff, when = Date.now()) {
  if (!diff.length) return;
  all()[id] = [{ at: when, words, diff }, ...changesOf(id)].slice(0, MOST);
  // Ten heroes are plenty. The one that was changed longest ago goes.
  const ids = Object.keys(kept).sort((a, b) => (kept[b][0]?.at || 0) - (kept[a][0]?.at || 0));
  for (const old of ids.slice(10)) delete kept[old];
  save();
}

export function forgetChange(id, entry) {
  all()[id] = changesOf(id).filter((e) => e !== entry);
  save();
}
