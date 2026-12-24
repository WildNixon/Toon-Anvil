/**
 * The prep sheet at the table: one fold on the Stage with what is on it for
 * tonight. One tap sends a prepared fight in, ticks a clue or a scene, and two
 * tell a clue to everybody or to one hero.
 *
 * The Stage reads this file and nothing of the screen the sheet is written on
 * (prep.js) or of the links, which it does without. Buttons only: the first
 * number field of the Stage is the damage field. The record is in core/prep.js.
 */

import { el, keeping, toast, LINK } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { heroesFor } from '../../core/reveal.js';
import { STEPS, changeLine, countLeft, endSheet, leftOver, linesOf, openSheet, setUsed, sheetsOf, tellClue } from '../../core/prep.js';

export const UNDO_MS = 10000;
let sheets = [];
let ready = false;
let hearing = false;
const busy = new Set();
const undos = new Map();       // line -> { undo, words }, for ten seconds
let telling = null;            // the clue that asks who learns it

/** Read them once, and hear of every change from then on, as readQuests() does. */
export async function readPrep(again = false) {
  if (!hearing) {
    hearing = true;
    session.onOwnChange(() => { ready = false; });
    // Of anything, not only of a sheet: with a table open the stream names no
    // sheet (serve.py), and news that came after one may have gone past it.
    live.subscribe(null, async () => {
      if (!ready || !session.isDm()) return;
      if (!document.querySelector('[data-prep]')) { ready = false; return; }
      const was = said();
      await read();
      if (said() !== was) repaintPrep();
    });
  }
  if (ready && !again) return;
  await read();
}
const said = () => JSON.stringify(sheets.map((s) => [s.id, s.updatedAt]));
async function read() {
  try { sheets = await db.list('preps'); ready = true; } catch { /* the last list stands */ }
}

export const allSheets = () => sheets;
export const sheetNow = (campaign) => openSheet(sheets, campaign);
export const hasPrep = (campaign) => linesOf(sheetNow(campaign)).length > 0;
const keep = (sheet) => { if (sheet) sheets = [...sheets.filter((s) => s.id !== sheet.id), sheet]; };

const repaintPrep = () => document.querySelectorAll('[data-prep]').forEach((host) => host.paint?.());

/** `work(sheet)` resolves the sheet as saved. One at a time for each `key`. True when it is saved. */
export async function onSheet(campaign, key, work) {
  if (busy.has(key)) return false;
  busy.add(key);
  let did = true;
  try { keep(await work(sheetNow(campaign))); } catch (err) {
    did = false;
    toast(err.message || String(err), 'bad');
    await read();
  }
  busy.delete(key);
  repaintPrep();
  return did;
}

const EVENING = 6 * 3600000;       // as SESSION_GAP in tools/table.py

/**
 * The session is over. Resolves the words for what is on the next sheet, or ''.
 * `id` is the sheet on the screen where it was pressed. Without one it is the
 * table that closes, open since `since`: a sheet that was ended while it was
 * open was tonight's, and the one there now is for next time.
 */
export async function endPrep(campaign, { id = null, since = null } = {}) {
  await readPrep(true);
  const sheet = sheetNow(campaign);
  const last = Date.parse(sheetsOf(sheets, campaign).filter((s) => s.over).at(-1)?.over);
  const done = id ? sheet.id !== id : last > Math.max(Date.parse(since) || 0, Date.now() - EVENING);
  if (done) return countLeft(linesOf(sheet));
  const saved = await endSheet(sheet);
  keep(saved);
  repaintPrep();
  return saved ? countLeft(leftOver(saved)) : '';
}

/** A line with the names in it. What finds them is read only when there are any. */
export function named(text) {
  const node = el('span', {}, text.replace(LINK, '$1'));
  if (text.match(LINK)) import('../../ui/links.js').then((m) => m.linkedIn(node, text), () => {});
  return node;
}

/** Tell it, tick it as found, and keep the way back for ten seconds. */
function reveal(campaign, line, who, words) {
  return onSheet(campaign, line.id, async (sheet) => {
    const names = Object.fromEntries(who === 'party' ? [] : heroesFor(campaign).filter((h) => who.includes(h.id)).map((h) => [h.id, h.name]));
    const done = await tellClue(campaign, line, who, names);
    telling = null;
    const mine = { words, undo: async () => {
      await done.undo(done.page);
      undos.delete(line.id);
      return changeLine(sheetNow(campaign), line.id, { used: line.used || null, told: line.told || null }).catch(() => {
        throw new Error(`Taken back from ${words}. Only the tick on your sheet was not saved.`);
      });
    } };
    undos.set(line.id, mine);
    setTimeout(() => { if (undos.get(line.id) === mine) { undos.delete(line.id); repaintPrep(); } }, UNDO_MS);
    const told = who === 'party' || !line.told ? words : [...new Set([...line.told.split(', '), words])].join(', ');
    return changeLine(sheet, line.id, { used: line.used || new Date().toISOString(), told }).catch(() => {
      throw new Error(`${words} can read this now. Only the tick on your sheet was not saved.`);
    });
  });
}

/** What stands under a clue: told whom, the way back, or who learns it. */
export function clueRow(campaign, line, where = '') {
  const undo = undos.get(line.id);
  if (undo) {
    return el('div', { class: 'btnrow prep-tell', role: 'status' }, el('span', { class: 'grow' }, `${undo.words} can read this now.`),
      el('button', { type: 'button', class: 'act small', 'data-keep': `prep:undo:${line.id}${where}`,
        onClick: () => onSheet(campaign, line.id, () => undo.undo()) }, 'Undo'));
  }
  const open = telling === line.id;
  const row = el('div', { class: 'btnrow prep-tell' },
    line.told ? el('span', { class: 'muted fine' }, `Told: ${line.told}`) : null,
    el('button', { type: 'button', class: 'act ghost small', 'aria-expanded': String(open), 'data-keep': `prep:tell:${line.id}${where}`,
      'aria-label': `Reveal: ${line.text.replace(LINK, '$1').slice(0, 60)}`, onClick: () => { telling = open ? null : line.id; repaintPrep(); } }, 'Reveal'));
  if (open) {
    row.append(el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Who learns it' },
      [['party', 'Everybody'], ...heroesFor(campaign).filter((h) => h.here).map((h) => [[h.id], h.name])].map(([who, name]) => el('button', {
        type: 'button', class: 'act small', onClick: () => reveal(campaign, line, who, name) }, name))));
  }
  return row;
}

/** Played, found, met: the tick in front of a line. */
export function tickButton(campaign, line, say, where = '') {
  const used = Boolean(line.used);
  return el('button', { type: 'button', class: 'prep-tick', 'aria-pressed': String(used), 'data-keep': `prep:tick:${line.id}${where}`,
    'aria-label': `${say}: ${line.text.replace(LINK, '$1').slice(0, 60)}`,
    onClick: () => onSheet(campaign, line.id, (sheet) => setUsed(sheet, line.id, !used)) },
  el('span', { class: 'quest-tick', 'aria-hidden': 'true' }, used ? '✓' : ''));
}

/** The fight of a line, while the campaign still has it prepared. */
export const fightOf = (campaign, line) => (campaign.encounterTemplates || []).find((t) => t.id === line.fight) || null;

/** `deploy(fight)` puts a prepared fight on the Stage and says whether any of it landed. */
export function stagePrep(campaign, deploy) {
  const host = el('div', { class: 'panel rivets prep-stage', 'data-prep': '' });
  const paint = () => {
    const lines = linesOf(sheetNow(campaign));
    return [el('span', { class: 'lvl' }, 'Prep sheet'), ...STEPS.flatMap((step) => {
      const mine = lines.filter((l) => l.step === step.id);
      if (!mine.length) return [];
      return [el('h4', { class: 'eyebrow' }, step.name), ...mine.map((line) => {
        const fight = line.fight ? fightOf(campaign, line) : null;
        return el('div', { class: `prep-line${line.used ? ' is-used' : ''}`, 'data-line': line.id },
          tickButton(campaign, line, step.used, ':stage'), el('div', { class: 'grow' }, named(line.text),
            step.id === 'clues' ? clueRow(campaign, line, ':stage') : null),
          fight ? el('button', { type: 'button', class: 'act small', 'aria-label': `To the fight: ${fight.name}`, 'data-keep': `prep:fight:${line.id}`,
            onClick: () => { if (deploy(fight)) onSheet(campaign, line.id, (sheet) => setUsed(sheet, line.id, true)); } }, 'To the fight') : null);
      })];
    })];
  };
  host.paint = () => keeping(host, () => host.replaceChildren(...paint()));
  host.append(...paint());
  return host;
}
