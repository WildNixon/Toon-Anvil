/**
 * Roleplay mode - people, promises, and the things you know.
 *
 * The typed events here (npc_met, promise_made, secret_learned) are what let
 * the Chronicle compute open threads. Logging a promise as a PROMISE rather
 * than as free text is the whole reason the DM export is useful.
 */

import { getState, el, keeping, toast } from '../../core/store.js';
import { scene } from '../../ui/art.js';
import { changeRecord, db, notSaved } from '../../core/db.js';
import { endedByDm, shownQuests } from '../../core/quests.js';
import { log, logOf, openThreads, questKey, EVENT_TYPES, READERS } from '../../core/events.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { activeCampaign, castOf, writePerson } from '../../core/campaign.js';
import { mark } from '../chronicle/marks.js';
import { readersField } from '../chronicle/readers.js';
import { isHeard } from '../chronicle/recap.js';
import { liveSheet, sheetToo, switcher } from '../../ui/frame.js';
import { isPhone } from '../../ui/layers.js';
import { overTheKeys } from '../chronicle/phone.js';
import { rolePhone } from './phone.js';

export const title = 'Roleplay';

let container = null;
let npcs = [];
let campaign = null;
let events = [];
let quests = [];               // the DM's, as this seat may read them
let unsubscribe = null;

export async function render(root) {
  container = root;
  const feed = live.fromHere();
  await reload();

  // Somebody the DM has just written down belongs on an open screen too. Only
  // the People panel is renewed: a half-written beat above it is left alone.
  if (unsubscribe) unsubscribe();
  unsubscribe = feed.subscribe(['npcs', 'pages'], async (news) => {
    const left = () => container.dataset.rendered !== 'rp';
    if (left()) { unsubscribe?.(); unsubscribe = null; return; }
    // A gap does not say what was missed: on a phone the loose ends are read again too.
    if (news.gap && isPhone()) { await again(); return; }
    if (news.gap || news.changes.some((c) => c.kind === 'pages')) {
      const now = await shownQuests(campaign).catch(() => quests);
      if (left()) return;
      quests = now;
      const old = !isPhone() && container.querySelector('[data-threads]');
      if (isPhone()) draw();
      else if (old) keeping(container, () => old.replaceWith(threadPanel()));
    }
    if (!news.gap && !news.changes.some((c) => c.kind === 'npcs')) return;
    const known = await db.list('npcs').catch(() => null);
    if (!known || left()) return;
    npcs = met(known);
    if (isPhone()) { draw(); return; }
    container.querySelector('[data-people]')?.replaceWith(npcPanel());
  });
}

// All this screen draws. The dice of two years stay on the server. A rumour is
// the world's and nobody's own, and it is a loose end of every hero.
const BEATS = [...Object.keys(EVENT_TYPES).filter((t) => EVENT_TYPES[t].cat === 'rp'), 'rumour_heard'];

/**
 * This campaign's people, without those the party has not met. At a table the
 * server has left those out already; on the DM's own computer nobody has.
 */
const met = (people) => castOf(people, campaign).filter((n) => n.shown !== false);

/** Whose lines marked "only me" this screen may ask for: the hero in hand. */
const own = () => (session.isDm() ? null : getState().characterId || null);

async function reload() {
  const { characterId } = getState();
  const [people, all, now] = await Promise.all([db.list('npcs'), logOf(BEATS, { own: own() }),
    activeCampaign().catch(() => campaign)]);
  campaign = now;
  quests = await shownQuests(campaign).catch(() => quests);
  npcs = met(people);
  events = all.filter((e) => (e.type === 'rumour_heard' ? isHeard(e, campaign) : !characterId || e.characterId === characterId));
  draw();
}

/** After a save: what was saved stands, even if it cannot be read back yet. */
const again = () => reload().catch(() => draw());

function draw() { keeping(container, paint); }

function paint() {
  if (isPhone()) {
    container.replaceChildren(rolePhone(phoneParts()));
    // A tablet that was turned: the form goes on in a sheet.
    if (openForm) { const spec = openForm; openForm = null; queueMicrotask(() => beatForm(spec)); }
    return;
  }
  container.innerHTML = '';
  container.append(actionsPanel());
  // The beat form sits directly under the buttons that opened it, rather than
  // over the page as a modal, so you can still read what you have already
  // recorded while typing the next thing.
  if (openForm) container.append(formPanel(openForm));
  container.append(threadPanel());
  container.append(npcPanel());
  container.append(beatsPanel());
}

/** For phone.js, which lays the same things out for a phone. */
const phoneParts = () => ({
  redraw: draw,
  threads: openThreads(events, quests).reverse(),
  over: settled(),
  people: people(),
  beats: [['npc_met', 'Met someone', metSomeone], ['promise_made', 'Made a promise', madePromise], ['secret_learned', 'Learned a secret', learnedSecret],
    ['quest_step', 'Quest progress', () => questStep()], ['choice_made', 'Made a choice', madeChoice], ['location_visited', 'Visited somewhere', visited]],
  settle: (t) => (t.kind === 'npc' ? talkTo(people().find((n) => n.name === t.key) || { name: t.key }) : COLUMNS.find((c) => c.kind === t.kind)?.close?.(t.key)),
  npcPanel, beatsPanel, day,
});

/* ------------------------------------------------------------------ */

function actionsPanel() {
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Record'));
  panel.append(el('h3', {}, 'What just happened?'));

  const tile = (type, label, onClick) => el('button', { class: 'beat-tile', onClick }, mark(type, { size: 22 }), label);
  panel.append(el('div', { class: 'beat-tiles' },
    tile('npc_met', 'Met someone', metSomeone),
    tile('promise_made', 'Made a promise', madePromise),
    tile('secret_learned', 'Learned a secret', learnedSecret),
    tile('quest_step', 'Quest progress', () => questStep()),
    tile('choice_made', 'Made a choice', madeChoice),
    tile('location_visited', 'Visited somewhere', visited)));
  panel.append(el('div', { class: 'beat-close' }, el('span', {}, 'Settle something:'),
    el('button', { class: 'act ghost small', onClick: () => keptPromise() }, 'Kept a promise'),
    el('button', { class: 'act ghost small', onClick: () => usedSecret() }, 'Used a secret'),
    el('button', { class: 'act ghost small', onClick: () => questDone() }, 'Finished a quest')));
  return panel;
}

/* ------------------------------------------------------------------ */
/* the beat form                                                       */
/* ------------------------------------------------------------------ */

/**
 * Recording a beat opens a small inline form.
 *
 * This used to be a chain of native prompt() dialogs. They worked, but they
 * are modal, unstyled, one question at a time with no way back, and blocked
 * outright in embedded contexts and in automated tests. A form you can see all
 * of, correct before committing, and cancel is better on every count.
 *
 * `openForm` is the only place a beat collects input, so every beat gets the
 * same behaviour: Escape cancels, Enter submits, the first field is focused,
 * and required fields are enforced before anything is written. `onSubmit`
 * saves, and returns what to say about it; the form closes when it has.
 */
let openForm = null;
// What was typed and could not be saved, by its hero and the title of its form.
// On a phone also what was typed in a form that was shut.
const unsaved = new Map();
const nameOf = (spec) => `${spec.hero}|${spec.id || spec.title}`;
window.addEventListener('beforeunload', (e) => {
  if (!isPhone() || ![...unsaved.values(), ...(inSheet ? [typedIn(inSheet)] : [])].some((v) => v && Object.values(v).some(Boolean))) return;
  e.preventDefault();
  e.returnValue = '';
});

let inSheet = null;            // the form of a phone, while its sheet is up
/** What somebody typed in it, or null. */
const typedIn = (spec) => (spec.fields.some((f) => f.typed) ? Object.fromEntries(spec.fields.map((f) => [f.key, f.value || null])) : null);

/** On a phone the same form is in a sheet, over what it is about. */
function formSheet(spec) {
  inSheet = spec;
  const sheet = liveSheet(spec.title, (done) => { spec.done = done; return formPanel(spec, true); });
  document.querySelector('.action-sheet .beat-form input:not([type="hidden"])')?.focus();
  overTheKeys(sheet).then((saved) => {
    if (inSheet === spec) inSheet = null;
    const words = !saved && typedIn(spec);
    if (words) unsaved.set(nameOf(spec), words);
  });
}

function beatForm(spec) {
  spec.hero ??= getState().characterId || '';
  const was = unsaved.get(nameOf(spec));
  if (isPhone()) {
    formSheet(!was ? spec : { ...spec, fields: spec.fields.map((f) => (f.typed || f.type === 'select' || f.type === 'either' ? f : { ...f, value: was[f.key] || f.value, typed: true })) });
    return;
  }
  openForm = !was ? spec : { ...spec, fields: spec.fields.map((f) => (
    f.type === 'select' ? f : { ...f, value: was[f.key] || f.value })) };
  draw();
  // Focus the first field so you can just start typing.
  setTimeout(() => {
    const form = container.querySelector('form');
    if (form && !form.contains(document.activeElement)) form.querySelector('input, select')?.focus();
  }, 0);
}

function closeForm() {
  if (openForm) unsaved.delete(nameOf(openForm));
  openForm = null;
  draw();
}

/** `sheet`: it stands in one, which has the title and the way back. */
function formPanel(spec, sheet = false) {
  const panel = el('div', { class: sheet ? 'beat-form' : 'panel rivets beat-form' });
  if (!sheet) panel.append(el('h3', {}, spec.title));
  if (spec.hint) panel.append(el('p', { class: 'muted' }, spec.hint));

  const inputs = [];
  const form = el('form', {});

  for (const f of spec.fields) {
    const wrap = el(f.type === 'either' ? 'div' : 'label', {});
    wrap.append(el('span', { class: 'eyebrow' },
      f.label + (f.required || f.type === 'readers' || f.type === 'either' ? '' : ' (optional)')));
    let input;
    if (f.type === 'readers') {
      const { select, note } = readersField({ keep: `beat:${spec.title}:${f.key}`, value: f.value });
      input = select;
      wrap.append(select, note);
    } else if (f.type === 'either') {
      input = el('input', { type: 'hidden', value: f.value || f.options[0].value });
      wrap.append(switcher(f.label, f.options.map((o) => [o.value, o.label]), input.value, (to) => { f.value = to; sheetToo(); }), input);
    } else if (f.type === 'select') {
      input = el('select', {});
      for (const o of f.options) {
        input.append(el('option', { value: o.value, selected: o.value === f.value }, o.label));
      }
    } else {
      input = el('input', { type: 'text', placeholder: f.placeholder || '', value: f.value || '' });
      if (f.suggest?.length) {
        const list = el('datalist', { id: `beat-${f.key}` },
          ...f.suggest.map((value) => el('option', { value })));
        input.setAttribute('list', list.id);
        wrap.append(list);
      }
    }
    input.dataset.keep = `beat:${spec.title}:${f.key}`;
    if (!input.parentNode) wrap.append(input);
    // A sheet can be shut by a slip of the thumb, and is filled again with every drawing. A tablet that is turned goes on in one.
    input.addEventListener('input', () => { if (input.value !== (f.value || '')) { f.value = input.value; f.typed = true; } });
    form.append(wrap);
    inputs.push({ f, input });
  }

  const err = el('p', { class: 'form-err', role: 'alert' }, spec.failed);
  form.append(err);

  const row = el('div', { class: 'btnrow' });
  const submit = el('button', { type: 'submit', class: `act${sheet ? ' f-main' : ''}`, disabled: Boolean(spec.busy) }, spec.submit || 'Record');
  row.append(submit);
  if (!sheet) {
    row.append(el('button', {
      type: 'button', class: 'act ghost', onClick: closeForm,
    }, 'Cancel'));
  } else if (spec.instead) {
    row.append(el('button', { type: 'button', class: 'act ghost f-main', onClick: () => { spec.done(null); spec.instead[1](); } }, spec.instead[0]));
  }
  form.append(row);

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const missing = inputs.filter(({ f, input }) => f.required && !input.value.trim());
    if (missing.length) {
      err.textContent = `${missing[0].f.label} is needed.`;
      missing[0].input.focus();
      return;
    }
    const out = {};
    for (const { f, input } of inputs) out[f.key] = input.value.trim() || null;
    if (spec.busy) return;
    spec.busy = true;
    submit.disabled = true;
    let said;
    try { said = await spec.onSubmit(out); } catch (fault) {
      // The form stays as it is, with the reason under it.
      unsaved.set(nameOf(spec), out);
      spec.failed = notSaved(fault);
      spec.busy = false;
      if (openForm === spec) draw(); else if (inSheet === spec) sheetToo(); else toast(spec.failed, 'bad');
      return;
    }
    unsaved.delete(nameOf(spec));
    if (openForm === spec) openForm = null;
    spec.done?.(true);
    if (said) toast(...said);
    await again();
  });

  // Escape cancels, the way every other dialog on earth behaves.
  if (!sheet) form.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeForm(); });

  panel.append(form);
  return panel;
}

/* ------------------------------------------------------------------ */
/* beats                                                               */
/* ------------------------------------------------------------------ */

function metSomeone() {
  beatForm({
    title: 'Met someone',
    hint: 'Recorded as an NPC, so they can come back later.',
    submit: 'Record the meeting',
    fields: [
      { key: 'name', label: 'Who did you meet?', required: true,
        placeholder: 'Dockmaster Ilse' },
      { key: 'where', label: 'Where?', placeholder: 'The winch house' },
      { key: 'want', label: 'What do they want?', placeholder: 'A favour owed' },
    ],
    async onSubmit({ name, where, want }) {
      // The EVENT is the beat and always lands - /api/events is ungated.
      // The npcs RECORD is the world's ledger, which at a table belongs to
      // the DM (a shared kind, so the server refuses players). Best-effort:
      // solo and DM writes succeed; a player's beat still shows in People
      // because that panel also reads the events. Somebody already known is
      // only filled in: their standing, notes and portrait stay.
      await log('npc_met', { name, where, want, threadKey: name });
      let said = [`Met ${name}`, 'ok'];
      await writePerson({ name, where, want }, {}, { met: true }).catch((err) => { said = ledger(err, name) || said; });
      return said;
    },
  });
}

/** At a table the list is the DM's: for a player the event carries it all. */
const ledger = (err, name) => (err.refused ? null
  : [`The Story has it, but ${name} was not changed in People: ${err.why || err.message}.`, 'bad']);

/** Which of the open ones a form starts on. */
const pick = (open, key) => String(Math.max(0, open.findIndex((t) => t.key === key)));
/** On a phone a press on the thing itself says which one it is: { id, hint, one } for its form, and there is no list to pick from. */
const only = (open, key, title) => {
  const one = isPhone() && key !== null ? open.find((t) => t.key === key) : null;
  return one ? { one, id: `${title}:${key}`, hint: one.summary || key } : {};
};

function madePromise() {
  beatForm({
    title: 'Made a promise',
    hint: 'This stays on your open threads until you close it.',
    submit: 'Record the promise',
    fields: [
      { key: 'to', label: 'Promised to whom?', required: true,
        placeholder: 'Dockmaster Ilse' },
      { key: 'what', label: 'Promised what?', required: true,
        placeholder: 'To return the ledger before the tide' },
    ],
    async onSubmit({ to, what }) {
      await log('promise_made', { to, what, threadKey: `${to}:${what}` });
      return ['Promise recorded - it will show as an open thread', 'ok'];
    },
  });
}

/** `key` picks one of them, for the button on the promise itself. */
function keptPromise(key = null) {
  const open = openThreads(events, quests).filter((t) => t.kind === 'promise');
  if (!open.length) return toast('No open promises', 'warn');
  // Choosing from a list beats "type the number of the promise you mean",
  // which is what the prompt() version asked for.
  const { one, ...about } = only(open, key, 'Close a promise');
  beatForm({
    title: 'Close a promise',
    submit: 'Close it',
    ...about,
    fields: [
      !one && { key: 'which', label: 'Which promise?', type: 'select',
        value: pick(open, key),
        options: open.map((t, i) => ({ value: String(i), label: t.summary || t.key })) },
      { key: 'outcome', label: 'How did it end?', type: one ? 'either' : 'select',
        options: [{ value: 'kept', label: 'Kept it' },
          { value: 'broken', label: 'Broke it' }] },
    ].filter(Boolean),
    async onSubmit({ which, outcome }) {
      const chosen = one || open[Number(which)];
      if (!chosen) return;
      const kept = outcome === 'kept';
      await log(kept ? 'promise_kept' : 'promise_broken', {
        to: chosen.payload?.to, what: chosen.payload?.what, threadKey: chosen.key,
      });
      return [kept ? 'Promise closed' : 'Marked as broken', kept ? 'ok' : 'bad'];
    },
  });
  return null;
}

function learnedSecret() {
  beatForm({
    title: 'Learned a secret',
    hint: 'Secrets stay open until you use them for something.',
    submit: 'Record the secret',
    fields: [
      { key: 'what', label: 'What did you learn?', required: true,
        placeholder: 'The harbourmaster is being blackmailed' },
      { key: 'from', label: 'From whom?', placeholder: 'A drunk pilot' },
      { key: 'for', label: 'Who can read it?', type: 'readers' },
    ],
    async onSubmit({ what, from, for: readers }) {
      await log('secret_learned', { what, from, threadKey: what }, { for: readers });
      return ['Secret recorded', 'ok'];
    },
  });
}

/** Closes a secret the way keptPromise closes a promise. */
function usedSecret(key = null) {
  const open = openThreads(events, quests).filter((t) => t.kind === 'secret');
  if (!open.length) return toast('No open secrets', 'warn');
  const { one, ...about } = only(open, key, 'Use a secret');
  beatForm({
    title: 'Use a secret',
    submit: 'Close it',
    ...about,
    fields: [
      !one && { key: 'which', label: 'Which secret?', type: 'select',
        value: pick(open, key),
        options: open.map((t, i) => ({ value: String(i), label: t.summary || t.key })) },
      { key: 'how', label: 'What did you do with it?',
        placeholder: 'Told the harbourmaster we know' },
    ].filter(Boolean),
    async onSubmit({ which, how }) {
      const chosen = one || open[Number(which)];
      if (!chosen) return;
      const what = chosen.payload?.what || chosen.key;
      await log('secret_used', { what, how, threadKey: chosen.key },
        // It says the secret again, so whoever may read that may read this.
        { summary: `Used a secret: ${what}${how ? ` - ${how}` : ''}`, for: chosen.for });
      return ['Secret closed', 'ok'];
    },
  });
  return null;
}

function madeChoice() {
  beatForm({
    title: 'Made a choice',
    submit: 'Record the choice',
    fields: [
      { key: 'what', label: 'What did you decide?', required: true,
        placeholder: 'Let the smuggler go rather than turn her in' },
    ],
    async onSubmit({ what }) {
      await log('choice_made', { what });
      return ['Choice recorded', 'ok'];
    },
  });
}

const openQuests = () => openThreads(events, quests).filter((t) => t.kind === 'quest');

/** `quest` is the one it is about, when it was opened from there. */
function questStep(quest = '') {
  beatForm({
    title: 'Quest progress',
    hint: 'A quest stays on your open threads until you finish it.',
    ...(quest ? { id: `Quest progress:${quest}` } : {}),
    fields: [
      { key: 'quest', label: 'Which quest?', required: true,
        placeholder: 'The missing lighthouse keeper', value: quest,
        suggest: openQuests().map((t) => t.payload.quest) },
      { key: 'step', label: 'What happened?', required: true,
        placeholder: 'Found the keeper\'s boat' },
    ],
    async onSubmit({ quest, step }) {
      await log('quest_step', { quest, step, threadKey: questKey(quest) });
      return ['Quest noted', 'ok'];
    },
  });
}

function questDone(key = null) {
  const open = openQuests();
  if (!open.length) return toast('No open quests', 'warn');
  const { one, ...about } = only(open, key, 'Finish a quest');
  beatForm({
    title: 'Finish a quest',
    submit: 'Finish it',
    ...about,
    ...(one ? { instead: ['Not over: note a step', () => questStep(one.payload.quest)] } : {}),
    fields: [
      !one && { key: 'which', label: 'Which quest?', type: 'select',
        value: pick(open, key),
        options: open.map((t, i) => ({ value: String(i), label: t.payload.quest })) },
      { key: 'how', label: 'How did it end?', placeholder: 'The keeper is home' },
    ].filter(Boolean),
    async onSubmit({ which, how }) {
      const chosen = one || open[Number(which)];
      if (!chosen) return;
      await log('quest_complete', { quest: chosen.payload.quest, how, threadKey: chosen.key });
      return ['Quest finished', 'ok'];
    },
  });
  return null;
}

function visited() {
  const regions = (campaign?.regions || []).map((r) => r?.name).filter(Boolean);
  beatForm({
    title: 'Visited somewhere',
    submit: 'Record the place',
    fields: [
      { key: 'name', label: 'Where did you go?', required: true,
        placeholder: 'The drowned quarter', suggest: regions },
    ],
    async onSubmit({ name: typed }) {
      // As the DM has it, so that the Story says one place in one way.
      const name = regions.find((r) => r.toLowerCase() === typed.toLowerCase()) || typed;
      await log('location_visited', { name });
      return [`Logged ${name}`, 'ok'];
    },
  });
}

/* ------------------------------------------------------------------ */
/* people                                                              */
/* ------------------------------------------------------------------ */

/**
 * Everybody this hero knows of: the list the DM keeps, and whoever the hero
 * wrote down themselves. At a table a player may not write that list, so
 * somebody they met is only on the record, and so is what they think of them.
 */
function people() {
  const here = (ev) => !campaign || !ev.campaignId || ev.campaignId === campaign.id;
  const told = new Map();
  // As writePerson() reads them: "old tom" is Old Tom.
  const key = (s) => String(s || '').trim().toLowerCase();
  for (const ev of events) {
    const name = ev.payload?.name || ev.payload?.npc;
    if (!name || ev.cat !== 'rp' || ev.type === 'location_visited' || !here(ev)) continue;
    const was = told.get(key(name)) || {};
    told.set(key(name), {
      name: was.name || name,
      last: ev,
      met: ev.type === 'npc_met' ? ev : was.met,
      mood: ev.type === 'npc_relationship' && Number.isFinite(Number(ev.payload.disposition)) ? ev : was.mood,
    });
  }
  const list = npcs.map((n) => {
    const { last, mood } = told.get(key(n.name)) || {};
    const newer = mood && String(mood.ts) > String(n.updatedAt || n.firstMet || '');
    return { ...n, last, disposition: newer ? Number(mood.payload.disposition) : Number(n.disposition) || 0 };
  });
  const known = new Set(npcs.map((n) => key(n.name)));
  for (const [id, { name, met, last, mood }] of told) {
    if (known.has(id) || !met) continue;
    list.push({ name, where: met.payload.where, want: met.payload.want, last, own: true,
      disposition: Number(mood?.payload.disposition) || 0 });
  }
  const when = (n) => String(n.last?.ts || n.updatedAt || n.firstMet || '');
  return list.sort((a, b) => when(b).localeCompare(when(a)));
}

const feels = (n) => (n >= 5 ? 'A true friend' : n > 0 ? 'Friendly' : n === 0 ? 'Neutral' : n > -5 ? 'Wary of you' : 'Hostile');

function npcPanel() {
  const list = people();
  const panel = el('div', { class: 'panel rivets', 'data-people': '' });
  panel.append(el('span', { class: 'lvl' }, 'People'));
  if (!list.length) {
    panel.append(el('div', { class: 'art-none' }, scene('empty', 'nobody-met'), el('p', { class: 'muted' }, 'Nobody yet. Tap "Met someone" when you do.')));
    return panel;
  }
  panel.append(el('h3', {}, list.length === 1 ? '1 person you know' : `${list.length} people you know`));
  const shown = 9;
  panel.append(el('div', { class: 'people' }, list.slice(0, shown).map(personCard)));
  if (list.length > shown) {
    panel.append(el('details', { class: 'more', 'data-keep': 'rp:people', 'data-opened': 'false' },
      el('summary', {}, `${list.length - shown} more`),
      el('div', { class: 'people' }, list.slice(shown).map(personCard))));
  }
  return panel;
}

function personCard(npc) {
  const n = npc.disposition;
  const face = /^data:image\//.test(npc.portrait || '')
    ? el('img', { class: 'person-face', src: npc.portrait, alt: `Portrait of ${npc.name}`, width: '76', height: '76' })
    : el('span', { class: 'person-face', 'aria-hidden': 'true' }, String(npc.name || '?').replace(/^(the|a|an)\s+/i, '')
      .split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase());
  const track = el('span', { class: 'mood-track', 'aria-hidden': 'true' }, el('i', {}));
  track.style.setProperty('--at', `${(Math.max(-5, Math.min(5, n)) + 5) * 10}%`);

  const card = el('article', { class: 'person', 'data-mood': n > 0 ? 'ok' : n < 0 ? 'bad' : null });
  card.append(face, el('div', { class: 'person-who' },
    el('strong', {}, npc.name),
    npc.where ? el('span', {}, npc.where) : null,
    npc.want ? el('span', { class: 'person-want' }, `Wants: ${npc.want}`) : null));
  card.append(el('div', { class: 'person-mood' },
    el('button', { class: 'act ghost small', 'aria-label': `${npc.name} likes you less`, onClick: () => shift(npc, -1) }, '-'),
    el('div', {}, el('span', {}, feels(n), n ? el('b', {}, ` ${n > 0 ? '+' : ''}${n}`) : ''), track),
    el('button', { class: 'act ghost small', 'aria-label': `${npc.name} likes you more`, onClick: () => shift(npc, 1) }, '+')));
  if (npc.last) card.append(el('p', { class: 'person-last' }, `${day(npc.last.ts)}: ${npc.last.payload?.what || npc.last.summary}`));
  const row = el('div', { class: 'person-acts' });
  row.append(el('button', { class: 'act ghost small', onClick: () => talkTo(npc) }, 'Talked to them'));
  card.append(row);
  return card;
}

async function shift(npc, delta) {
  const disposition = npc.disposition + delta;
  await log('npc_relationship', {
    name: npc.name, delta, disposition, threadKey: npc.name,
  }, { summary: `${npc.name} thinks ${delta > 0 ? 'better' : 'worse'} of you` });
  const record = npcs.find((n) => n.id && n.id === npc.id);
  if (record) {
    // From where they stand now. The DM may have moved them on another screen.
    const ahead = npc.disposition - (Number(record.disposition) || 0);
    await changeRecord('npcs', record, (n) => ({ ...n,
      disposition: (Number(n.disposition) || 0) + ahead + delta }))
      .catch((err) => { const said = ledger(err, npc.name); if (said) toast(...said); });
  }
  await again();
}

function talkTo(npc) {
  beatForm({
    title: `Talked to ${npc.name}`,
    submit: 'Record the talk',
    fields: [{ key: 'what', label: 'What did you talk about?', required: true,
      placeholder: 'What the ledger is worth to them' }],
    async onSubmit({ what }) {
      await log('dialogue_beat', { name: npc.name, npc: npc.name, what, threadKey: npc.name },
        { summary: `Talked to ${npc.name}: ${what}` });
      return ['Conversation recorded', 'ok'];
    },
  });
}

/* ------------------------------------------------------------------ */
/* threads                                                             */
/* ------------------------------------------------------------------ */

const day = (ts) => (ts ? new Date(ts).toLocaleDateString([], { day: 'numeric', month: 'short' }) : 'Some time ago');
const keyOf = (ev) => ev.payload?.threadKey || ev.payload?.what || ev.payload?.name || ev.id;
const ENDS = { promise_kept: 'Kept', promise_broken: 'Broken', secret_used: 'Used', quest_complete: 'Finished' };

/** What a thread is about, without the words that only say its kind. */
function wordsOf(kind, p = {}, summary = '') {
  if (kind === 'quest') return [p.quest || summary, p.how || p.step || ''];
  if (kind === 'secret') return [p.what || summary, p.how || (p.from ? `From ${p.from}` : '')];
  return [p.what || summary, p.to ? `To ${p.to}` : ''];
}

/** Threads that ended, newest first. */
function settled() {
  const opened = new Map();
  const out = new Map();
  for (const ev of events) {
    const key = keyOf(ev);
    if (['promise_made', 'secret_learned', 'quest_step'].includes(ev.type)) opened.set(key, ev);
    if (!ENDS[ev.type]) continue;
    const kind = ev.type === 'secret_used' ? 'secret' : ev.type === 'quest_complete' ? 'quest' : 'promise';
    out.set(key, { kind, end: ENDS[ev.type], bad: ev.type === 'promise_broken', ts: ev.ts,
      words: wordsOf(kind, { ...opened.get(key)?.payload, ...ev.payload }, ev.summary) });
  }
  // The DM ended these, and the phone of whoever wrote them down says so.
  for (const [key, { quest, step }] of endedByDm(events, quests)) {
    if (out.has(key) || !opened.has(key)) continue;
    const ev = opened.get(key);
    const kind = ev.type === 'secret_learned' ? 'secret' : ev.type === 'quest_step' ? 'quest' : 'promise';
    const failed = quest.state === 'failed';
    out.set(key, { kind, end: failed ? 'Failed' : 'Finished', bad: failed, ts: quest.updatedAt,
      words: [wordsOf(kind, ev.payload, ev.summary)[0], `${step && !failed ? 'A step of' : 'The quest'} ${quest.name}`] });
  }
  return [...out.values()].reverse();
}

const COLUMNS = [
  { kind: 'promise', head: 'Promises', type: 'promise_made', act: 'Settle it', close: keptPromise, none: 'You owe nobody your word.' },
  { kind: 'secret', head: 'Secrets', type: 'secret_learned', act: 'Used it', close: usedSecret, none: 'Nothing you should not know.' },
  { kind: 'quest', head: 'Quests', type: 'quest_step', act: 'Finish it', close: questDone, none: 'No quest under way.' },
  // Nothing to press: it is over when the DM says so, or makes a quest of it.
  { kind: 'rumour', head: 'Rumours', type: 'dialogue_beat', none: 'Nobody is talking about you yet.' },
];

function threadPanel() {
  const threads = openThreads(events, quests);
  const over = settled();
  const panel = el('div', { class: 'panel rivets', 'data-threads': '' });
  panel.append(el('span', { class: 'lvl' }, 'Unfinished'));
  panel.append(el('h3', {}, `${threads.length} open threads`));

  const cols = el('div', { class: 'thread-cols' });
  for (const { kind, head, type, act, close, none } of COLUMNS) {
    const open = threads.filter((t) => t.kind === kind).reverse();
    const done = over.filter((t) => t.kind === kind);
    const col = el('section', { class: 'threads' },
      el('h4', {}, mark(type), head, open.length ? el('b', {}, String(open.length)) : null));
    if (open.length) {
      col.append(el('ul', {}, open.map((t) => {
        const [what, more] = wordsOf(kind, t.payload, t.summary);
        const readers = kind === 'secret' && READERS.find(([id]) => id === (t.for || 'party'))[1];
        return el('li', {}, el('div', {}, el('strong', {}, what),
          el('small', {}, [more, day(t.since), readers].filter(Boolean).join(' · '))),
        close ? el('button', { class: 'act ghost small', onClick: () => close(t.key) }, act) : null);
      })));
    } else col.append(el('p', { class: 'muted' }, none));
    if (done.length) {
      col.append(el('details', { class: 'more', 'data-keep': `rp:done:${kind}`, 'data-opened': 'false' },
        el('summary', {}, `${done.length} settled`),
        el('ul', { class: 'is-over' }, done.map((t) => el('li', {}, el('div', {}, el('span', {}, t.words[0]),
          el('small', {}, el('b', { class: t.bad ? 'is-bad' : 'is-ok' }, t.end), ` ${[t.words[1], day(t.ts)].filter(Boolean).join(' · ')}`)))))));
    }
    cols.append(col);
  }
  panel.append(cols);
  const once = threads.filter((t) => t.kind === 'npc').map((t) => t.key);
  if (once.length) {
    panel.append(el('p', { class: 'met-once' }, el('strong', {}, 'Met once, and not since: '),
      `${once.slice(-6).reverse().join(', ')}${once.length > 6 ? ` and ${once.length - 6} more` : ''}.`));
  }
  return panel;
}

function beatsPanel() {
  const rp = events.filter((e) => e.cat === 'rp').slice(-40).reverse();
  const panel = el('div', { class: 'panel rivets timeline' });
  panel.append(el('span', { class: 'lvl' }, 'Recent'));
  if (!rp.length) {
    panel.append(el('p', { class: 'muted' }, 'What you record lands here.'));
    return panel;
  }
  const line = (ev) => el('li', { class: EVENT_TYPES[ev.type]?.notable ? 'is-notable' : '' },
    el('span', { class: 'mark-disc' }, mark(ev.type, { size: 16 })),
    el('span', { class: 'time-what' }, ev.summary), el('time', {}, day(ev.ts)));
  panel.append(el('ol', { class: 'time-list' }, rp.slice(0, 8).map(line)));
  if (rp.length > 8) {
    panel.append(el('details', { class: 'more', 'data-keep': 'rp:recent', 'data-opened': 'false' },
      el('summary', {}, `${rp.length - 8} more`), el('ol', { class: 'time-list' }, rp.slice(8).map(line))));
  }
  return panel;
}
