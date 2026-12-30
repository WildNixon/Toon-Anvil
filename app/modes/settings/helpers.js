/**
 * Which model does which work, and how much it may spend.
 *
 * Five rungs from the smallest model to the largest. A job names its rung, so
 * the DM chooses five models at most and not one for every job; a choice made
 * for one job, further down, still wins for that job. The rungs, the limits
 * and who may change them all come from the server: this only shows them.
 */

import { el, toast } from '../../core/store.js';
import { chooseRung, inCents, letBooksAway, modelsOnRung, money } from '../../core/providers.js';
import { amountField, isBusy, once, whyNoKeys } from './keys.js';
import { choose, listFor, modelList, openList } from './jobs.js';
import { programs } from './free.js';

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
      rung.service ? `${rung.modelName}, ${rung.service === 'ollama' ? (ctx.caps.ollamaElsewhere ? `on another computer, ${ctx.caps.ollamaElsewhere}` : 'on this computer') : `at ${rung.label}`}` : 'No model yet'),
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
      more: `${spent} was spent in the last 12 hours.${has.overnight ? ` ${money(has.overnight)} of it is for work that is out overnight.` : ''} An evening is the last 12 hours, whether or not the table was open. At the limit the app asks no paid service any more. `
        + 'It can go over by one call that turns out dearer than its price said.' }),
    limitRow('press', ctx, { title: 'Most for one press without asking twice', now: dollars(has.pressCents), own: has.pressOwn, outside: has.pressOutside, example: '0.25',
      more: 'A press that costs more, or gives no price, asks you a second time before anything is sent.' }),
    ctx.spend.budgetCents ? line(`Your cap of ${dollars(ctx.spend.budgetCents)} for everything stays as well. It is further down, under What you have spent.`) : null].filter(Boolean);
}

/** May a service read the DM's books? Off until the DM says so, and what it means stands beside it. */
function books(ctx) {
  const { caps } = ctx;
  const on = caps.booksAway === true;
  const kept = [...new Set(caps.rungs.filter((r) => r.keptDays).map((r) => r.modelName))];
  const flip = () => once('books-away', ctx.redraw, async () => {
    const r = await letBooksAway(!on);
    await ctx.recheck();
    toast(!r.ok ? `Not saved. ${r.reason}` : on ? 'Your books and your homebrew stay on this computer.' : 'A service may read parts of your books and the text of your homebrew now. Each press says who, and for how much.', r.ok ? 'ok' : 'bad');
  });
  return [el('h3', { style: 'margin-top:18px' }, 'Your books and homebrew'),
    line(on ? 'You let a service read parts of your books and the text of your homebrew. Every press names the company and the price before anything is sent.'
      : 'Your books stay on this computer. So does the text of your homebrew. Every work that reads them uses Here, whatever you choose for the others.'),
    whyNoKeys(ctx) ? null : el('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(on), 'data-act': 'books-away', disabled: isBusy(),
      style: 'display:flex;margin-top:8px;text-align:left', onClick: flip }, 'Let a service read parts of my books and the text of my homebrew'),
    line(`With this on, parts of the book leave this computer and go to that company: a scene, a chapter, or the whole book, by what you press. The text of your homebrew goes when you ask a model about its rules: the powers you ask about, one by one. With the whole book go the lines you kept in its scenes, your own too. A few short passages of the book a campaign came from go along with the other written works too, to show how it is written.${kept.length ? ` ${and(kept)} ${kept.length === 1 ? 'keeps' : 'keep'} it for up to ${Math.max(...caps.rungs.map((r) => r.keptDays || 0))} days.` : ''} `
      + 'Many books may not be passed on. Whether you may is for you to know. Turned off, every service that was chosen for these works is let go.'),
    caps.ollamaElsewhere ? warning(`Your Ollama runs on another computer (${caps.ollamaElsewhere}), so this switch counts for it too.`)
      : line('A model in Ollama that runs at its own service, and an Ollama on another computer, count as leaving this one.')].filter(Boolean);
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
    ...programs(ctx),
    ...books(ctx),
    kept.length ? line(`${and(names)}: the company keeps what is sent for up to ${Math.max(...kept.map((r) => r.keptDays))} days.`) : null,
    ...limits(ctx));
}
