/**
 * Who does each job: Automatic, or a service and one of its models.
 *
 * OpenRouter has hundreds of models, so the list is asked for when somebody
 * wants to choose, searched by name, and shown a few at a time.
 */

import { el, toast } from '../../core/store.js';
import { chooseFor, inCents, letRecapsAway, modelsFor } from '../../core/providers.js';
import { drop, held, isBusy, once, whyNoKeys } from './keys.js';

const AT_FIRST = 8;         // until something is typed: the page goes on below
const AT_ONCE = 20;
const LOCAL = ['ollama', 'sd-local'];
const NO_MODELS = ['sd-local', 'freesound'];
const AUTOMATIC = {
  image: 'Automatic: only this computer',
  sfx: 'Automatic: find at Freesound, make at ElevenLabs',
};
const USE = { llm: 'a use', image: 'a picture', sfx: 'a sound' };

const RECAP = 'session_recap';
// The same switch: they read the record of the evenings too. What each of them sends:
const RECORD = { what_changed: 'the record of the evening, and the names of your open clocks, quests and steps', campaign_fates: 'the record of all evenings, and the names, ties and standings of your people and factions' };
const WHOLE = 'campaign_check';      // reads the book as well: both switches
/** What such a job says of itself. */
const recordWords = (what, on) => (on ? `This reads ${what}. You let a service have that, with the switch for recaps.` : `This reads ${what}, so only a model on this computer may do it. The switch for recaps counts for it too.`);
let picking = null;        // { job, service, rows, error }: a list that is open

const keptLine = (days) => `The company keeps what is sent for up to ${days} days`;
const per = (cents, kind) => (cents === null || cents === undefined || cents === 0 ? inCents(cents) : `${inCents(cents)} ${USE[kind]}`);

/** Open the list of a service. `cap` is a job, or a rung of helpers.js with a `list` of its own. */
export async function openList(cap, service, ctx) {
  const job = cap.id;
  drop('find-model');
  const mine = { job, service, rows: null, error: '' };
  picking = mine;
  ctx.redraw();
  const got = await (cap.list ? cap.list(service) : modelsFor(job, service));
  if (picking !== mine) return;                 // another was opened meanwhile
  if (got.ok) mine.rows = got.models; else mine.error = got.reason;
  ctx.redraw();
}

function close(ctx) { picking = null; drop('find-model'); ctx.redraw(); }
/** Settings is opened anew: no list stands open. */
export function forgetList() { picking = null; }
/** The list that stands open for this job or rung, or null. */
export const listFor = (id) => (picking?.job === id ? picking : null);

export async function choose(cap, service, model, ctx) {
  await once(`job:${cap.id}`, ctx.redraw, async () => {
    const r = await (cap.save ? cap.save(service, model) : chooseFor(cap.id, service, model));
    if (r.ok) { picking = null; drop('find-model'); }
    await ctx.recheck();
    toast(r.ok ? `Saved: ${cap.title}` : `Not saved. ${r.reason}`, r.ok ? 'ok' : 'bad');
  });
}

/** Every word somebody typed is in the name or the id. Pure. */
export function matching(rows, typed) {
  const words = String(typed || '').toLowerCase().split(/\s+/).filter(Boolean);
  return rows.filter((m) => { const t = `${m.name} ${m.id}`.toLowerCase(); return words.every((w) => t.includes(w)); });
}

export function modelList(cap, ctx) {
  const { service, rows, error } = picking;
  const label = ctx.caps.providers[service]?.label || service;
  const box = el('div', { class: 'model-list', style: 'margin-top:8px;padding-left:12px;border-left:3px solid var(--etch)' });
  const say = (text) => box.append(el('p', { class: 'muted', style: 'font-size:14px;margin:6px 0' }, text));
  const cancel = el('button', { type: 'button', class: 'act ghost small', 'data-act': `close:${cap.id}`, onClick: () => close(ctx) }, 'Cancel');
  if (!rows && !error) { say(`Reading the list of ${label}...`); box.append(cancel); return box; }

  if (error) {
    say(`The list cannot be read. ${error} You can type the model's id as ${label} writes it.`);
    const typed = held('find-model', () => el('input', { type: 'text', autocapitalize: 'off', autocomplete: 'off', spellcheck: 'false',
      placeholder: 'company/model', 'aria-label': 'Model id', 'data-act': 'find-model', style: 'flex:1 1 200px;min-width:0' }));
    box.append(el('div', { class: 'btnrow' }, typed,
      el('button', { type: 'button', class: 'act small', 'data-act': `type:${cap.id}`, disabled: isBusy(),
        onClick: () => choose(cap, service, typed.value.trim(), ctx) }, 'Use it'), cancel));
    return box;
  }
  if (service === 'openrouter' && cap.kind === 'image') say('The price of a picture shows once you have chosen, if the service gives one.');
  const found = el('div', { class: 'model-rows' });
  const count = el('p', { class: 'muted', role: 'status', style: 'font-size:13px;margin:6px 0' });
  const field = held('find-model', () => el('input', { type: 'search', autocapitalize: 'off', autocomplete: 'off', spellcheck: 'false',
    placeholder: 'Find a model by name', 'aria-label': 'Find a model by name', 'data-act': 'find-model' }));
  const fill = () => {
    const hits = matching(rows, field.value);
    const most = field.value.trim() ? AT_ONCE : AT_FIRST;
    found.replaceChildren(...hits.slice(0, most).map((m) => el('button', {
      type: 'button', class: 'act ghost small model-row', 'data-act': `model:${m.id}`, disabled: isBusy(),
      style: 'display:flex;gap:10px;width:100%;text-align:left;justify-content:space-between;align-items:center;margin:0 0 6px;white-space:normal',
      onClick: () => choose(cap, service, m.id, ctx),
    }, el('span', { style: 'min-width:0;overflow-wrap:anywhere' }, m.name,
      m.keptDays ? el('span', { class: 'muted', style: 'display:block;font-size:13px' }, keptLine(m.keptDays)) : null),
    service === 'openrouter' && cap.kind === 'image' ? null
      : el('span', { class: 'muted', style: 'flex:0 0 auto;max-width:45%;text-align:right' }, per(m.cents, cap.kind)))));
    count.textContent = !hits.length ? 'No model is called that.'
      : hits.length > most ? `${most} of ${hits.length}. Type part of a name to find another.`
        : `${hits.length} ${hits.length === 1 ? 'model' : 'models'}.`;
  };
  field.oninput = fill;
  fill();
  if (!rows.length) say(service === 'ollama' ? 'No model is pulled yet. Pull one in Ollama first.' : `${label} offers this key no model for this.`);
  else box.append(field, count, found);
  box.append(cancel);
  return box;
}

/** The one job with the DM's own words that may go out, and only when this is on. */
function recapSwitch(cap, chosen, ctx) {
  const on = ctx.caps.recapAway === true;
  const flip = () => once('recap-away', ctx.redraw, async () => {
    const was = on && chosen && !LOCAL.includes(chosen.service) ? ctx.caps.providers[chosen.service]?.label || chosen.service : '';
    const r = await letRecapsAway(!on);
    if (r.ok) { picking = null; drop('find-model'); }
    await ctx.recheck();
    toast(!r.ok ? `Not saved. ${r.reason}` : !on ? 'Now choose who smooths recaps, who says what changed, and who tries what became of them. Until then nothing leaves.'
      : `Recaps stay on this computer.${was ? ` ${was} is not used for them any more.` : ''}`, r.ok ? 'ok' : 'bad');
  });
  return [el('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(on), 'data-act': 'recap-away',
    disabled: isBusy(), style: 'display:flex;margin-top:8px;text-align:left', onClick: flip }, 'Let a service outside this computer read recaps and the record of the evenings'),
  el('p', { class: 'muted', style: 'font-size:14px;margin:2px 0 0' },
    'The words of a recap are yours, and they can hold what the players have not found out. What changed also sends the names of your open clocks, quests and steps, and what became of them the names and ties of your people. With this on, and a service chosen below, '
    + 'they go to that company each time you say yes, and it may keep a copy for a while. OpenRouter is asked not to use services that '
    + 'train on them. What Anthropic and OpenAI do with them is in their own terms. Turned off, only a model on this computer may do it.')];
}

/** Who does a job when nobody was chosen for it. */
function automatic(cap, caps) {
  if (cap.contentClass === 'user' && !(cap.book && caps.booksAway === true && (cap.id !== WHOLE || caps.recapAway === true))) return 'Automatic: this computer';
  if (cap.kind !== 'llm') return AUTOMATIC[cap.kind];
  const rung = caps.rungs?.find((r) => r.id === cap.rung);
  return `Automatic: ${rung ? `${rung.name}${rung.service ? `, ${rung.modelName}` : ''}` : 'see Helpers above'}`;
}

/** One job, and who does it. */
export function jobRow(cap, ctx) {
  const { caps } = ctx;
  const chosen = caps.jobs?.[cap.id] || null;
  const list = listFor(cap.id);
  const now = list?.service || chosen?.service || 'auto';
  const row = el('div', { class: 'job-row', 'data-card': `job-${cap.id}`, tabindex: '-1', style: 'padding:12px 0;border-bottom:1px solid var(--etch)' });
  row.append(el('strong', {}, cap.title));
  const label = (id) => caps.providers[id]?.label || id;

  if (whyNoKeys(ctx)) {
    if (caps.jobs) row.append(el('p', { style: 'font-size:14px;margin:6px 0 0' }, `Done by: ${chosen ? label(chosen.service) : 'Automatic'}${chosen?.name ? `, ${chosen.name}` : ''}`));
    if (caps.jobs && cap.id === RECAP) {
      row.append(el('p', { class: 'muted', style: 'font-size:14px;margin:6px 0 0' }, caps.recapAway === true
        ? 'A service outside this computer may smooth recaps.' : 'Recaps stay on this computer.'));
    }
    return row;
  }
  const pick = el('select', { 'data-act': `job:${cap.id}`, 'aria-label': `Done by, for: ${cap.title}`, disabled: isBusy(), style: 'flex:1 1 200px;min-width:0' },
    el('option', { value: 'auto' }, automatic(cap, caps)),
    ...[...new Set([...cap.providers, now])].filter((id) => id !== 'auto').map((id) => {
      // A chosen service whose key is gone stays in the list: it is still the choice.
      const no = !LOCAL.includes(id) && !caps.providers[id]?.configured;
      return el('option', { value: id, disabled: no && now !== id }, `${label(id)}${no ? ' (no key)' : ''}`);
    }));
  pick.value = now;
  pick.addEventListener('change', () => {
    const id = pick.value;
    if (id === 'auto') { picking = null; choose(cap, null, null, ctx); } else if (NO_MODELS.includes(id)) choose(cap, id, null, ctx);
    else openList(cap, id, ctx);
  });
  if (cap.id === RECAP) row.append(...recapSwitch(cap, chosen, ctx));
  row.append(el('div', { class: 'btnrow', style: 'margin-top:8px;align-items:center' }, el('span', {}, 'Done by'), pick));
  if (chosen && !list && !cap.providers.includes(chosen.service)) {
    row.append(el('p', { style: 'font-size:14px;margin:6px 0 0;color:var(--accent-text)' },
      `${label(chosen.service)} may not do this, so it is not used. Choose another.`));
    return row;
  }
  if (cap.contentClass === 'user' && cap.id !== RECAP) {
    row.append(el('p', { class: 'muted', style: 'font-size:14px;margin:6px 0 0' },
      RECORD[cap.id] ? recordWords(RECORD[cap.id], caps.recapAway === true)
        : cap.id === WHOLE ? `This reads your book and the record of all evenings. ${caps.booksAway === true && caps.recapAway === true ? 'You let a service do that, with both switches.' : 'A service may do it only with both switches on: the one for books, further up under Helpers, and the one for recaps.'}`
        : !cap.book ? 'This sends your own writing, so only a model on this computer may do it.'
        : cap.id === 'homebrew_effects' ? `This reads the text of your homebrew${caps.booksAway === true ? '. You let a service do that, further up under Helpers.' : ', so only a model on this computer may do it. The switch for that is further up, under Helpers.'}`
        : caps.booksAway === true ? 'This reads your book. You let a service do that, further up under Helpers.'
          : 'This reads your book, so only a model on this computer may do it. The switch for that is further up, under Helpers.'));
  }
  if (list) { row.append(modelList(cap, ctx)); return row; }
  if (chosen) {
    const gone = !LOCAL.includes(chosen.service) && !caps.providers[chosen.service]?.configured;
    if (gone) {
      row.append(el('p', { style: 'font-size:14px;margin:6px 0 0;color:var(--accent-text)' },
        `${label(chosen.service)} has no key any more, so this does not work. Add the key or choose another.`));
    }
    if (chosen.model && ctx.spend?.budgetCents && (chosen.cents === null || chosen.cents === undefined)) {
      row.append(el('p', { style: 'font-size:14px;margin:6px 0 0;color:var(--accent-text)' },
        'This model gives no price, so it is not used while you have a cap. Choose another, or remove the cap.'));
    }
    if (chosen.model) {
      row.append(el('div', { class: 'btnrow', style: 'margin-top:8px;align-items:center' },
        el('span', { class: 'job-model', style: 'flex:1 1 180px;min-width:0;overflow-wrap:anywhere;font-size:14px' }, `${chosen.name || chosen.model}, ${per(chosen.cents, cap.kind)}`),
        gone ? null : el('button', { type: 'button', class: 'act ghost small', 'data-act': `list:${cap.id}`, disabled: isBusy(),
          onClick: () => openList(cap, chosen.service, ctx) }, 'Change the model')));
    }
  }
  const days = caps.willDo?.[cap.id]?.keptDays;
  if (days) row.append(el('p', { style: 'font-size:14px;margin:6px 0 0;color:var(--accent-text)' }, `${keptLine(days)}.`));
  return row;
}
