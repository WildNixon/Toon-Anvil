/**
 * WHAT A CLOCK DOES, on the Deck: said under the clock before it strikes,
 * changed there, and taken back there. How it is done once is at the top of
 * core/strikes.js.
 */

import { el, toast } from '../../core/store.js';
import { calendarOf, dayWords } from '../../core/calendar.js';
import { readWhen } from '../../core/calendar-text.js';
import { finishStrikes, strikesOf, undoStrike, canUndo, tellStrike, isFull } from '../../core/strikes.js';
import { logAfter } from '../../core/events.js';
import * as sfx from '../../core/sfx.js';
import { show as showMoment, strikeMoment } from '../../ui/moments.js';
import { STATES } from '../../core/quests.js';
import { standingWords } from '../../core/regard.js';
import { clampRepute } from '../shop/pricing.js';
import { questsOf } from './quests.js';
import { landMade } from './landing.js';
import { once, readEvents, repaintDays } from './days.js';

const signed = (n) => `${n > 0 ? '+' : ''}${n}`;
const factionOf = (campaign, id) => (campaign.factions || []).find((f) => f.id === id);
const questOf = (campaign, id) => questsOf(campaign).find((q) => q.id === id);

/** What one of them will do, with the numbers as they are now. */
function says(s, campaign) {
  if (s.kind === 'standing') {
    const f = factionOf(campaign, s.factionId);
    if (!f) return 'A faction that was removed: nothing happens';
    return `${f.name}: standing ${signed(s.by)}, from ${standingWords(f.standing)} to ${standingWords(clampRepute(f.standing) + s.by)}`;
  }
  if (s.kind === 'quest') {
    const q = questOf(campaign, s.questId);
    return q ? `${q.name}: ${(STATES[s.state] || '').toLowerCase()}` : 'A quest that was removed: nothing happens';
  }
  return `Reminds you${s.after ? ` ${s.after} day${s.after === 1 ? '' : 's'} later` : ''}: ${s.text}`;
}

const did = (fired, campaign) => [
  ...(fired.standing || []).filter((s) => s.by).map((s) => `${factionOf(campaign, s.factionId)?.name || 'A faction'}: standing ${signed(s.by)}, to ${standingWords(s.value)}`),
  ...(fired.did || []).filter((d) => !d.failed).map((d) => (d.kind === 'quest' ? `${questOf(campaign, d.questId)?.name || 'A quest'}: ${(STATES[d.state] || '').toLowerCase()}`
    : 'a reminder was written'))].join('. ');

/** What the server would not do, for the DM to do by hand. */
const undoable = (fired, campaign) => (fired.did || []).filter((d) => d.failed).map((d) => (d.kind === 'quest'
  ? `${questOf(campaign, d.questId)?.name || 'A quest'} could not be set to ${(STATES[d.state] || '').toLowerCase()}. Its file may be damaged.`
  : `This reminder could not be written: ${d.text}`));

/** What was left alone when a strike was taken back. */
export const stayed = (stays, campaign) => stays.map((d) => {
  if (d.kind === 'clock') return `${d.label || 'A clock'} was changed since, so it stays as it is.`;
  const name = d.kind === 'quest' ? questOf(campaign, d.questId)?.name || 'A quest' : 'The reminder';
  if (d.failed) return `${name} could not be ${d.kind === 'quest' ? 'put back' : 'removed'}.`;
  return `${name} was changed since, so it stays as it is.`;
}).join(' ');

/** The Story's line about a strike, for the DM alone. */
export function effectLine(ev, campaign) {
  const p = ev.payload || {};
  const clock = (campaign?.clocks || []).find((c) => c.id === p.clockId)?.label || 'A clock that was removed';
  const what = [...(p.standing || []).map((s) => `${factionOf(campaign, s.factionId)?.name || 'a faction'} ${signed(s.by)}, now ${standingWords(s.value)}`),
    ...(p.quests || []).map((q) => `${questOf(campaign, q.questId)?.name || 'a quest'}: ${(STATES[q.state] || '').toLowerCase()}`),
    p.reminders ? 'a reminder' : ''].filter(Boolean).join('; ');
  return `${clock}${p.undone ? ' was taken back' : ' did its work'}${what ? `: ${what}` : ''}`;
}

let finishing = null;
/** Do what strikes have left to do, whichever screen they struck on. */
export function finishThem(campaign, keep) {
  finishing = finishing || finishStrikes(campaign).then(async (saved) => {
    if (!saved) return;
    keep(saved);
    await readEvents(true);
  }).catch((err) => {
    // Silence is said by the app itself. The next news or visit tries again.
    if (err.status) toast(`What a clock does is not all done yet. ${err.message}`, 'bad');
  }).finally(() => { finishing = null; repaintDays(); });
  return finishing;
}

/** After a save in which clocks struck: the Story, and the rest of the work. */
export async function strikesSaved(campaign, struck, keep) {
  for (const { clock, fired } of struck) {
    // eslint-disable-next-line no-await-in-loop
    if (fired) await tellStrike(campaign, clock, fired);
  }
  await finishThem(campaign, keep);
}

/**
 * The rest of setting a clock by hand, once that is saved: `did` is what
 * fillClock() answered. The Deck and the DM's one screen both do it here.
 */
export async function clockSet(campaign, { clock, struck, fired }, keep) {
  sfx.play('clock-tick');
  if (!struck) return;
  // The id, not the label. The event log is read by every seat, and "the
  // ritual completes" is the whole spoiler. The MOMENT names the clock,
  // because it is drawn on this screen and nowhere else.
  showMoment(strikeMoment(clock.label));
  sfx.play('clock-strike');
  await logAfter('clock_advanced', { clockId: clock.id, public: !!clock.public, filled: clock.filled, size: clock.size, struck: true },
    { campaignId: campaign.id });
  await strikesSaved(campaign, [{ clock, fired }], keep);
}

/** The rest of a day that was turned and saved: `struck` is what turnDay()
    answered. True when something a hero was making is finished and in their pack. */
export async function dayTurned(campaign, struck, keep, { jumped = false } = {}) {
  const { day } = campaign;
  const here = { campaignId: campaign.id };
  // One moment per clock that struck: only the ones that came to full on THIS
  // tick are handed back.
  for (const s of struck) showMoment(strikeMoment(s.clock.label));
  sfx.play(struck.length ? 'clock-strike' : 'day-turns');
  const named = dayWords(calendarOf(campaign), day);
  toast(struck.length ? `${named}: ${struck.map((s) => s.clock.label).join(', ')}` : `${named} dawns`, struck.length ? 'warn' : 'ok');
  await logAfter('day_advanced', jumped ? { day, jumped: true } : { day }, here);
  for (const { clock: s } of struck) {
    // eslint-disable-next-line no-await-in-loop
    await logAfter('clock_advanced', { clockId: s.id, public: !!s.public,
      filled: s.filled, size: s.size, struck: true, day }, here);
  }
  await strikesSaved(campaign, struck, keep);
  return landMade(campaign);
}

/**
 * The part under a clock. `desk` is { campaign, change(patch), keep(saved),
 * redraw } and `change` saves some fields of this clock.
 */
export function strikePart(clock, { campaign, change, keep, redraw }) {
  const plan = strikesOf(clock);
  const cal = calendarOf(campaign);
  const due = Number.isInteger(clock.dueDay) ? clock.dueDay : null;
  // Nothing comes to a day that is over: the DM set the date past it, or took the strike back.
  const passed = due !== null && due <= (Number(campaign.day) || 1);
  const put = (strikes) => change({ strikes });
  const out = [];
  const failed = canUndo(clock) ? undoable(clock.fired, campaign) : [];
  if (canUndo(clock) && (did(clock.fired, campaign) || failed.length)) {
    const done = did(clock.fired, campaign);
    out.push(el('div', { class: 'strike-did' }, el('p', { class: 'fine' }, el('strong', {}, 'It struck. '), done ? `${done}.` : ''),
      failed.map((words) => el('p', { class: 'fine strike-failed' }, words)),
      el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Take back what ${clock.label} did`, 'data-keep': `strike:undo:${clock.id}`,
        onClick: () => once(`undo:${clock.id}`, async () => {
          const back = await undoStrike(campaign, clock.id, clock.fired.id);
          if (!back) { toast('Another screen has taken it back already', 'warn'); return; }
          if (back.stays.length) toast(stayed(back.stays, campaign), 'warn');
          keep(back.saved);
          await readEvents(true);
          await redraw();
        }, '') }, 'Take it back')));
  }
  // Struck, and neither taken back nor emptied since: it does not strike twice.
  const spent = clock.fired && !clock.fired.again && !clock.fired.undone;
  if (spent && plan.length && !isFull(clock)) {
    out.push(el('p', { class: 'fine strike-plan' }, 'It has done its work. Empty it to let it strike again.'));
  } else if ((plan.length || due !== null) && !isFull(clock)) {
    out.push(el('p', { class: 'fine strike-plan' }, el('strong', {}, due === null || passed ? 'When it strikes: ' : `Strikes on ${dayWords(cal, due)}: `),
      plan.length ? `${plan.map((s) => says(s, campaign)).join('. ')}.` : 'you are told.'));
    if (passed) {
      out.push(el('p', { class: 'fine strike-passed' }, `${dayWords(cal, due)} has passed, so it does not strike by itself. `,
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Choose a new day for ${clock.label}`,
          onClick: () => { on.closest('details').open = true; on.focus(); } }, 'Choose a new day')));
    }
  }

  /* ---- changing it ---- */
  const rows = plan.map((s) => el('div', { class: 'strike-row' }, el('span', { class: 'grow' }, says(s, campaign)),
    el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Remove: ${says(s, campaign)}`, onClick: () => put(plan.filter((x) => x !== s)) }, '×')));
  const factions = campaign.factions || [];
  const quests = questsOf(campaign);
  const kinds = [factions.length && ['standing', 'A standing changes'], quests.length && ['quest', 'A quest changes'], ['reminder', 'It reminds me']].filter(Boolean);
  const keyed = (name) => ({ 'data-keep': `strike:${clock.id}:${name}` });
  const select = (name, label, options) => el('select', { 'aria-label': label, ...keyed(name) }, options.map(([v, words]) => el('option', { value: v }, words)));
  const kind = select('kind', `What ${clock.label} does`, kinds);
  const faction = select('faction', 'Which faction', factions.map((f) => [f.id, f.name]));
  const by = el('input', { type: 'number', min: '-20', max: '20', step: '1', class: 'is-short', value: '-1', 'aria-label': 'By how much', ...keyed('by') });
  const quest = select('quest', 'Which quest', quests.map((q) => [q.id, q.name || 'No name']));
  const state = select('state', 'What it becomes', Object.entries(STATES));
  const text = el('input', { type: 'text', maxlength: '300', placeholder: 'The tax collector comes', 'aria-label': 'What to remind you of', ...keyed('text') });
  const after = el('input', { type: 'number', min: '0', max: '999', step: '1', class: 'is-short', value: '0', 'aria-label': 'How many days later', ...keyed('after') });
  const parts = { standing: [faction, by], quest: [quest, state], reminder: [text, after, el('span', { class: 'fine' }, 'days later')] };
  const boxes = Object.entries(parts).map(([k, fields]) => el('div', { class: 'strike-fields', 'data-kind': k }, fields));
  const show = () => boxes.forEach((b) => { b.hidden = b.dataset.kind !== kind.value; });
  kind.addEventListener('change', show);
  const add = () => {
    const id = `sk-${Math.random().toString(36).slice(2, 10)}`;
    const n = Math.max(-20, Math.min(20, Math.round(Number(by.value))));
    if (kind.value === 'standing') {
      if (!n) { toast('Say by how much, up or down', 'warn'); return; }
      put([...plan, { id, kind: 'standing', factionId: faction.value, by: n }]);
    } else if (kind.value === 'quest') put([...plan, { id, kind: 'quest', questId: quest.value, state: state.value }]);
    else {
      const said = text.value.trim();
      if (!said) { toast('Write what to remind you of', 'warn'); return; }
      text.value = '';
      put([...plan, { id, kind: 'reminder', text: said, after: Math.max(0, Math.min(999, Math.round(Number(after.value)) || 0)) }]);
    }
  };
  const on = el('input', { type: 'text', maxlength: '60', placeholder: 'No day of its own', value: due === null || passed ? '' : dayWords(cal, due),
    'aria-label': `The day ${clock.label} strikes`, ...keyed('due'),
    onChange: (e) => {
      const typed = e.target.value.trim();
      const at = readWhen(cal, typed, Number(campaign.day) || 1);
      if (typed && !Number.isInteger(at?.day)) { toast('Write a day, such as day 20 or in 3 days', 'warn'); return; }
      if (typed && at.day <= campaign.day) { toast('That day has come already', 'warn'); return; }
      change({ dueDay: typed ? at.day : null });
    } });
  out.push(el('details', { class: 'desk-fold strike-edit', 'data-keep': `strike:${clock.id}:edit`, 'data-opened': 'false' },
    el('summary', {}, plan.length || due !== null ? 'Change what it does' : 'When it strikes...'),
    rows, el('div', { class: 'strike-add' }, kind, boxes, el('button', { class: 'act ghost small', type: 'button', onClick: add }, 'Add')),
    el('label', { class: 'strike-due' }, el('span', {}, 'Strikes by itself on'), on)));
  show();
  // What was picked before a redraw is put back after this returns.
  queueMicrotask(show);
  return el('div', { class: 'strike-part' }, out);
}
