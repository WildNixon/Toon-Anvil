/**
 * Which model does which work, and how much it may spend.
 *
 * Five rungs from the smallest model to the largest. A job names its rung, so
 * the DM chooses five models at most and not one for every job; a choice made
 * for one job, further down, still wins for that job. The rungs, the limits
 * and who may change them all come from the server: this only shows them.
 */

import { el } from '../../core/store.js';
import { chooseRung, inCents, modelsOnRung, money } from '../../core/providers.js';
import { amountField, isBusy, whyNoKeys } from './keys.js';
import { choose, listFor, modelList, openList } from './jobs.js';

const line = (text, style = '') => el('p', { class: 'muted', style: `font-size:14px;margin:6px 0 0;${style}` }, text);
const warning = (text) => line(text, 'color:var(--accent-text)');

/** "Claude Opus 5.6 and Claude Fable 5.2" */
const and = (names) => names.join(', ').replace(/, ([^,]*)$/, ' and $1');

function rungRow(rung, ctx) {
  const { caps } = ctx;
  const label = (id) => caps.providers[id]?.label || id;
  // To the list of models a rung is a job like any other.
  const it = { id: `rung-${rung.id}`, title: rung.name, kind: 'llm',
    save: (service, model) => chooseRung(rung.id, service, model), list: (service) => modelsOnRung(rung.id, service) };
  const list = listFor(it.id);
  const row = el('div', { class: 'rung-row', 'data-card': it.id, tabindex: '-1', style: 'padding:12px 0;border-bottom:1px solid var(--etch)' });
  row.append(el('div', { style: 'display:flex;gap:4px 10px;align-items:baseline;flex-wrap:wrap' },
    el('strong', {}, rung.name),
    el('span', { class: 'rung-model', style: 'flex:1 1 180px;min-width:0;overflow-wrap:anywhere' },
      rung.service ? `${rung.modelName}, ${rung.service === 'ollama' ? 'on this computer' : `at ${rung.label}`}` : 'No model yet'),
    rung.service ? el('span', { class: 'muted', style: 'font-size:14px' }, rung.cents === 0 ? 'free' : `${inCents(rung.cents)} a press`) : null));
  row.append(line(rung.for));
  if (rung.refusal) row.append(warning(rung.refusal));
  else if (!rung.service) row.append(line(rung.id === 'here' ? 'Start Ollama and pull a model to have one.' : 'Add a key below, or start Ollama.'));
  if (whyNoKeys(ctx)) return row;

  const now = list?.service || rung.choice?.service || 'auto';
  const pick = el('select', { 'data-act': `rung:${rung.id}`, 'aria-label': `The model for ${rung.name}`, disabled: isBusy(), style: 'flex:1 1 200px;min-width:0' },
    el('option', { value: 'auto' }, rung.first ? `As it came: ${rung.first} first` : 'As it came'),
    ...rung.services.map((id) => {
      const no = id !== 'ollama' && !caps.providers[id]?.configured;
      return el('option', { value: id, disabled: no && now !== id }, `${label(id)}${no ? ' (no key)' : ''}`);
    }));
  pick.value = now;
  pick.addEventListener('change', () => (pick.value === 'auto' ? choose(it, null, null, ctx) : openList(it, pick.value, ctx)));
  row.append(el('div', { class: 'btnrow', style: 'margin-top:8px;align-items:center' }, pick,
    rung.choice && !list ? el('button', { type: 'button', class: 'act ghost small', 'data-act': `list:${it.id}`, disabled: isBusy(),
      onClick: () => openList(it, rung.choice.service, ctx) }, 'Change the model') : null));
  if (list) row.append(modelList(it, ctx));
  return row;
}

function limitRow(which, ctx, { title, now, own, outside, more, example }) {
  const row = el('div', { 'data-card': `limit-${which}`, tabindex: '-1', style: 'padding:12px 0;border-bottom:1px solid var(--etch)' },
    el('div', { style: 'display:flex;gap:10px;justify-content:space-between;flex-wrap:wrap' }, el('strong', {}, title), el('span', { class: 'limit-now' }, now)),
    line(more));
  if (outside) row.append(line('It is set on this computer outside the app, so it is changed there.'));
  else if (!whyNoKeys(ctx)) row.append(amountField(which, ctx, { label: title, example, set: 'Change', un: own ? `Back to $${example}` : '' }));
  return row;
}

function limits(ctx) {
  const has = ctx.spend?.limits;
  if (!has) return [];
  const dollars = (cents) => `$${(cents / 100).toFixed(2)}`;
  const spent = has.eveningSpent ? money(has.eveningSpent) : 'Nothing';
  return [el('h3', { style: 'margin-top:18px' }, 'Limits'),
    limitRow('evening', ctx, { title: 'Most to spend in one evening', now: dollars(has.eveningCents), own: has.eveningOwn, outside: has.eveningOutside, example: '1.00',
      more: `${spent} was spent in the last 12 hours. An evening is the last 12 hours, whether or not the table was open. At the limit the app asks no paid service any more. `
        + 'It can go over by one call that turns out dearer than its price said.' }),
    limitRow('press', ctx, { title: 'Most for one press without asking twice', now: dollars(has.pressCents), own: has.pressOwn, outside: has.pressOutside, example: '0.25',
      more: 'A press that costs more, or gives no price, asks you a second time before anything is sent.' }),
    ctx.spend.budgetCents ? line(`Your cap of ${dollars(ctx.spend.budgetCents)} for everything stays as well. It is further down, under What you have spent.`) : null].filter(Boolean);
}

export function helpersPanel(ctx) {
  const kept = ctx.caps.rungs.filter((r) => r.keptDays);
  const names = [...new Set(kept.map((r) => r.modelName))];
  return el('div', { class: 'panel rivets', 'data-card': 'helpers', tabindex: '-1' },
    el('span', { class: 'lvl' }, 'Helpers'),
    el('h3', {}, 'Which model does which work'),
    line('Small work goes to a small model and hard work to a large one. The price is for a usual press. Each press shows its own before anything is sent.'),
    line('Automatic takes the first service that has a key: Anthropic first, then OpenAI. The model on this computer comes last, and works when there is no key. '
      + 'If you want it to do a work although you have a key, choose Ollama for that rung here, or for one job further down.'),
    ...ctx.caps.rungs.map((r) => rungRow(r, ctx)),
    line('Your books stay on this computer. Every work that reads them uses Here, whatever you choose for the others.'),
    kept.length ? line(`${and(names)}: the company keeps what is sent for up to ${Math.max(...kept.map((r) => r.keptDays))} days.`) : null,
    ...limits(ctx));
}
