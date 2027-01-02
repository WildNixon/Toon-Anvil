/**
 * The place for keys: paste one, try it, replace it, remove it.
 *
 * A key goes from the field to the server and nowhere else. The field is not
 * kept by the app (no data-keep), it is emptied the moment the key is saved,
 * and the answer only says that there is one. Who may use this is the server's
 * decision (_no_keys in serve.py); this only shows what it said.
 */

import { el, toast } from '../../core/store.js';
import { inCents, money, removeKey, saveKey, tryKey } from '../../core/providers.js';

/**
 * Where each company gives out its keys, for those whose address was checked.
 * `cost` is what one try takes.
 */
const SERVICES = {
  anthropic: { who: 'Anthropic', page: 'https://platform.claude.com/docs/en/get-api-key', cost: 'a small part of a cent' },
  openai: { who: 'OpenAI', page: 'https://platform.openai.com/api-keys', cost: 'a small part of a cent' },
  openrouter: { who: 'OpenRouter', cost: '' },
  retrodiffusion: { who: 'Retro Diffusion', page: 'https://www.retrodiffusion.ai/app/devtools', cost: '' },
  elevenlabs: { who: 'ElevenLabs', page: 'https://elevenlabs.io/app/settings/api-keys', cost: 'less than a cent' },
  freesound: { who: 'Freesound', page: 'https://freesound.org/apiv2/apply', cost: '', free: true },
};
const OWN_PRICES = { openrouter: 'model', retrodiffusion: 'style' };
const CAP = 'TOON_ANVIL_BUDGET_CENTS';

/* ---- fields that outlive a redraw ---- */

// Settings is drawn again when an answer lands. A field with something typed
// in it is put back as it was, the very same one, and never by its words.
const fields = new Map();

/** The field called `id`, made once. */
export function held(id, make) {
  if (!fields.has(id)) fields.set(id, make());
  return fields.get(id);
}
export function drop(id) {
  const f = fields.get(id);
  if (f) f.value = '';
  fields.delete(id);
}

/** On the way in: what was typed on an earlier visit is gone. True when a repaint of the screen keeps it. */
export function fresh() {
  if ([...fields.values()].some((f) => f.isConnected)) return true;
  for (const id of [...fields.keys()]) drop(id);
  open.clear();
  said.clear();
  return false;
}

/** Draw, and leave the keyboard where it was: on the same field or button, or on its card. */
export function keepingFocus(root, draw) {
  const was = document.activeElement;
  const act = root?.contains(was) ? was.dataset.act : null;
  const card = root?.contains(was) ? was.closest('[data-card]')?.dataset.card : null;
  const keep = root?.contains(was) ? was.dataset.keep : null;
  const at = keep && was.matches('input') ? [was.selectionStart, was.selectionEnd] : null;
  draw();
  if (!was || was === document.activeElement) return;
  const now = (was.isConnected && was)
    || (act && root.querySelector(`[data-act="${CSS.escape(act)}"]:not(:disabled)`))
    || (keep && root.querySelector(`[data-keep="${CSS.escape(keep)}"]`))
    || (card && root.querySelector(`[data-card="${CSS.escape(card)}"]`));
  if (!now) return;
  now.focus({ preventScroll: true });
  // In the middle of a word it goes on where it was.
  if (at && at[0] !== null && now.dataset.keep === keep) now.setSelectionRange(...at);
}

/* ---- one key ---- */

const open = new Set();      // services whose key is being replaced
const said = new Map();      // service -> { text, bad }: how the last try went
let busy = '';               // "save:openai"; one thing at a time

const p = (text, cls = 'muted') => el('p', { class: cls, style: 'font-size:14px;margin:6px 0 0' }, text);

function button(act, label, onClick, ghost = true) {
  return el('button', { type: 'button', class: `act small${ghost ? ' ghost' : ''}`, 'data-act': act,
    disabled: Boolean(busy), onClick }, label);
}

/** Do one slow thing; a second quick tap finds it busy. */
export async function once(act, redraw, work) {
  if (busy) return;
  busy = act;
  redraw();
  try { await work(); } finally { busy = ''; redraw(); }
}
export const isBusy = (act) => (act ? busy === act : Boolean(busy));

async function save(id, prov, ctx) {
  const field = fields.get(`key:${id}`);
  const typed = field?.value.trim();
  if (!typed) { toast('Paste the key first', 'warn'); field?.focus(); return; }
  await once(`save:${id}`, ctx.redraw, async () => {
    const r = await saveKey(prov.keyName, typed);
    // Gone at once, before anything else is waited for. A refused one stays to be mended.
    if (r.ok) { drop(`key:${id}`); open.delete(id); }
    const had = prov.keyState;
    const caps = await ctx.recheck();
    // The answer can be lost on its way back and the key be there all the same.
    const there = !r.ok && !r.status && had === 'none' && caps?.providers?.[id]?.keyState === 'saved';
    if (there) drop(`key:${id}`);
    if (r.ok || there) {
      said.set(id, { text: 'Saved.' });
      toast(`The ${SERVICES[id].who} key is saved`, 'ok');
    } else {
      said.set(id, { text: `Not saved. ${r.reason}`, bad: true });
      toast('The key was not saved', 'bad');
    }
  });
}

async function remove(id, prov, ctx) {
  if (busy || !confirm(`Remove the ${SERVICES[id].who} key from this computer?\n\n`
    + `What needs it stops working here. The key itself stays good at ${SERVICES[id].who} until you delete it there.`)) return;
  await once(`remove:${id}`, ctx.redraw, async () => {
    const r = await removeKey(prov.keyName);
    await ctx.recheck();
    said.set(id, r.ok ? { text: 'Removed.' } : { text: `Not removed. ${r.reason}`, bad: true });
    toast(r.ok ? `The ${SERVICES[id].who} key is removed` : 'The key was not removed', r.ok ? 'ok' : 'bad');
  });
}

async function attempt(id, ctx) {
  await once(`try:${id}`, ctx.redraw, async () => {
    said.delete(id);
    const r = await tryKey(id);
    let text = r.reason;
    if (r.ok) {
      text = 'The key works.';
      if (id === 'openrouter' || id === 'retrodiffusion') {
        text += r.leftCents === null || r.leftCents === undefined ? ' It has no limit of its own.'
          : ` $${(r.leftCents / 100).toFixed(2)} is left on it.`;
      } else if (r.text) text += ` It wrote: "${r.text.slice(0, 160)}"`;
    }
    said.set(id, { text, bad: !r.ok });
    await ctx.recheck();
  });
}

function keyField(id, ctx, prov) {
  return held(`key:${id}`, () => el('input', {
    // No name, no form, and the one word a browser's password keeper leaves alone.
    type: 'password', autocomplete: 'one-time-code', autocapitalize: 'off', spellcheck: 'false',
    'data-1p-ignore': 'true', 'data-lpignore': 'true', 'data-bwignore': 'true',
    placeholder: 'Paste your key', 'aria-label': `${SERVICES[id].who} key`, 'data-act': `key:${id}`,
    style: 'flex:1 1 200px;min-width:0',
    onKeydown: (e) => { if (e.key === 'Enter') { e.preventDefault(); save(id, prov, ctx); } },
  }));
}

/** What a key at this service gives, with about what one use costs: from the catalogue. */
function worth(id, caps) {
  const mine = (caps.capabilities || []).filter((c) => c.status === 'built' && !c.internal && c.providers?.includes(id));
  if (!mine.length) return null;
  return mine.map((c) => (OWN_PRICES[id] ? c.title : `${c.title}: ${inCents(c.estCents?.[id])} each time`)).join('. ')
    + (OWN_PRICES[id] ? `. Each ${OWN_PRICES[id]} has its own price.` : '.');
}

export function keyCard(id, ctx) {
  const { caps } = ctx;
  const prov = caps.providers?.[id];
  if (!prov) return null;
  const about = SERVICES[id];
  const card = el('div', { class: 'key-card', 'data-card': id, tabindex: '-1',
    style: 'padding:12px 0;border-bottom:1px solid var(--etch)' });
  card.append(el('div', { style: 'display:flex;gap:8px;align-items:baseline;flex-wrap:wrap' },
    el('strong', { style: 'flex:1;min-width:150px' }, prov.label),
    about?.free || prov.free ? el('span', { class: 'chip ok' }, 'no cost') : null,
    el('span', { class: 'chip' }, prov.configured ? 'ready' : 'not set up')));
  card.append(p(prov.note));
  if (!about) return card;                       // runs on this computer: nothing to paste
  const gives = worth(id, caps);
  if (gives) card.append(p(gives));

  const mayChange = caps.keys?.mayChange && !ctx.sandbox;
  if (prov.keyState === 'outside') {
    card.append(p('The key is set on this computer outside the app, so it is changed there.', ''));
  } else if (prov.keyState === 'saved') card.append(p('A key is saved.', ''));

  if (mayChange && prov.keyState !== 'outside') {
    if (prov.keyState === 'none' || open.has(id)) {
      card.append(el('div', { class: 'btnrow', style: 'margin-top:8px' }, keyField(id, ctx, prov),
        button(`save:${id}`, isBusy(`save:${id}`) ? 'Saving...' : 'Save', () => save(id, prov, ctx), false),
        open.has(id) ? button(`cancel:${id}`, 'Cancel', () => { drop(`key:${id}`); open.delete(id); ctx.redraw(); }) : null));
      card.append(el('p', { class: 'muted', style: 'font-size:13px;margin:0' }, 'You get a key from ',
        about.page ? el('a', { href: about.page, target: '_blank', rel: 'noopener noreferrer',
          style: 'display:inline-block;padding:12px 0' }, `${about.who} (opens their site)`) : `${about.who}, on their site`, '.'));
    } else {
      drop(`key:${id}`);
      card.append(el('div', { class: 'btnrow', style: 'margin-top:8px' },
        button(`try:${id}`, isBusy(`try:${id}`) ? 'Trying...' : 'Try it', () => attempt(id, ctx), false),
        button(`replace:${id}`, 'Replace', () => {
          open.add(id); said.delete(id); ctx.redraw(); fields.get(`key:${id}`)?.focus();
        }),
        button(`remove:${id}`, isBusy(`remove:${id}`) ? 'Removing...' : 'Remove', () => remove(id, prov, ctx))));
    }
  } else if (prov.keyState === 'outside' && mayChange) {
    card.append(el('div', { class: 'btnrow', style: 'margin-top:8px' },
      button(`try:${id}`, isBusy(`try:${id}`) ? 'Trying...' : 'Try it', () => attempt(id, ctx), false)));
  }
  if (mayChange && prov.keyState !== 'none' && !open.has(id)) {
    card.append(p(about.cost ? `Trying it asks for the smallest thing there is, for ${about.cost}.` : 'Trying it costs nothing.'));
  }
  const last = said.get(id);
  if (last) {
    card.append(el('p', { role: 'status', class: 'key-said',
      style: `font-size:14px;margin:8px 0 0;overflow-wrap:anywhere${last.bad ? ';color:var(--accent-text)' : ''}` }, last.text));
  }
  return card;
}

/** Why there is no field here, or null when there is one. */
export function whyNoKeys(ctx) {
  if (ctx.sandbox) return 'This is a sandbox, where nothing is saved. Open the app without it to add a key.';
  if (!ctx.caps?.available) return 'Keys need the app started on a computer. This page is working on its own.';
  if (ctx.caps.secretsDamaged) {
    return 'The file secrets.json in the app\'s folder is damaged, so no key can be read or saved. Mend it or move it away, then press Check again.';
  }
  return ctx.caps.keys?.mayChange ? null
    : ctx.caps.keys?.why || 'Keys are added on the computer that runs Toon Anvil.';
}

/* ---- the cap ---- */

/** What each amount is called in secrets.json, and what is said when it is set or taken away. */
const AMOUNTS = {
  cap: { name: CAP, saved: 'The cap is saved', gone: 'There is no cap now' },
  evening: { name: 'TOON_ANVIL_EVENING_CENTS', saved: 'The limit is saved', gone: 'The limit is as it came' },
  press: { name: 'TOON_ANVIL_PRESS_CENTS', saved: 'The limit is saved', gone: 'The limit is as it came' },
};

async function setAmount(which, ctx, remove = false) {
  const field = fields.get(which);
  const { name, saved, gone } = AMOUNTS[which];
  const dollars = Number(String(field?.value || '').trim().replace(/^\$/, '').replace(',', '.'));
  if (!remove && !(dollars > 0)) { toast('Type an amount in dollars, such as 5', 'warn'); field?.focus(); return; }
  await once(which, ctx.redraw, async () => {
    const r = remove ? await removeKey(name) : await saveKey(name, Math.round(dollars * 10000) / 100);
    if (r.ok) drop(which);
    await ctx.recheck();
    toast(r.ok ? (remove ? gone : saved) : `Not saved. ${r.reason}`, r.ok ? 'ok' : 'bad');
  });
}

/** The field and the buttons for one amount in dollars. `un` takes it away again. */
export function amountField(which, ctx, { label, example, set, un = '' }) {
  const field = held(which, () => el('input', { type: 'text', inputmode: 'decimal', autocomplete: 'off',
    placeholder: example, 'aria-label': `${label} in dollars`, 'data-act': `${which}-field`, style: 'flex:0 1 110px;min-width:0',
    onKeydown: (e) => { if (e.key === 'Enter') { e.preventDefault(); setAmount(which, ctx); } } }));
  return el('div', { class: 'btnrow', style: 'margin-top:8px;align-items:center' }, el('span', {}, '$'), field,
    button(which, set, () => setAmount(which, ctx), false),
    un ? button(`un${which}`, un, () => setAmount(which, ctx, true)) : null);
}

/** A limit on what the app may spend, beside what it has spent. */
export function capBox(ctx) {
  const spent = ctx.spend || {};
  const box = el('div', { class: 'cap-box', 'data-card': 'cap', tabindex: '-1' });
  box.append(p(spent.budgetCents
    ? `Your cap is $${(spent.budgetCents / 100).toFixed(2)}. At that sum the app stops asking paid services. `
      + 'It counts everything this app has ever spent. It can go over by one call that turns out dearer than its price said. '
      + 'A model that gives no price is not used while there is a cap.'
    : 'You have set no cap. With one, the app stops asking paid services at that sum. '
      + `It counts everything this app has ever spent${spent.calls ? `, ${money(spent.cents)} so far` : ''}.`, ''));
  if (spent.budgetOutside) box.append(p('It is set on this computer outside the app, so it is changed there.'));
  else if (!whyNoKeys(ctx)) {
    box.append(amountField('cap', ctx, { label: 'Spending cap', example: '5.00',
      set: spent.budgetCents ? 'Change the cap' : 'Set a cap', un: spent.budgetCents ? 'Remove the cap' : '' }));
  }
  return box;
}
