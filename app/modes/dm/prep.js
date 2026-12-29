/**
 * PREP as a top-level mode: the sheet for the next session, who comes to it,
 * and the recap of the one before.
 *
 * Eight steps, and every one can be left empty: nothing here counts them, asks
 * for them or says what is missing. A line is a few words, with links by "@",
 * or something that is there already, picked from a list. The same sheet is on
 * the Stage at the table (tonight.js). The records are described in
 * core/prep.js, core/recap.js and core/nextsession.js.
 */

import {
  bothWordings, drafts, el, getState, giveBack, keeping, linkTo, savedField, settle, toast, whenTyped,
} from '../../core/store.js';
import { compendiumWithCustom, db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { activeCampaign, castOf, changeCampaign } from '../../core/campaign.js';
import { forCampaign, wholeLog } from '../../core/events.js';
import { allPages, changePart, changePage, keepPages, newId, pagesOf, partsOf, recapsIn } from '../../core/pages.js';
import { STEPS, addLine, changeLine, linesOf, lookAtHeroes, newLine, putBack, removeLine, sheetsOf } from '../../core/prep.js';
import { draftNight, keepRecap, nightsFor, opensNow, showRecap } from '../../core/recap.js';
import { HOURS, fieldsOf, hoursOf, momentOf, zoneHere } from '../../core/nextsession.js';
import { capabilities, dealFor, dealName, dealNotes, forget, generateText, inCents, lettersIn, onTerms } from '../../core/providers.js';
import { heroTag } from '../../ui/classes.js';
import { grow, linkable } from '../../ui/links.js';
import { bestBlow, titleOf } from '../chronicle/recap.js';
import { nextPanel, readAnswers } from '../table/next.js';
import { dmThreads, readQuests } from './quests.js';
import { allSheets, clueRow, endPrep, fightOf, onSheet, readPrep, sheetNow, tickButton } from './tonight.js';
import { keepUndo } from './reveal.js';
import { named, takeWanted } from './shared.js';

export const title = 'Prep';

const kept = keepPages();
let container = null;
let unsubscribe = null;
let campaign = null;
let events = [];
let people = [];
let maps = [];
let magic = [];
let night = null;            // the night the recap is about; null is the last one
let canSmooth = false;       // a model on this computer, or a service the DM let have recaps
let smoother = null;         // { id, text, by, cut }: what it made of the recap, not used yet
let smoothing = null;        // { id, ask }: at work; `ask` while the DM is asked { deal, text, answer }
let setting = false;         // the fields of the next session are open
let busy = false;

export async function render(root) {
  container = root;
  const want = takeWanted('dm-prep');
  if (want?.recap) night = null;
  const pages = allPages();
  await Promise.all([read(null, pages), readPrep(true), readQuests(true, pages), compendiumWithCustom('magic-items').then((list) => { magic = list || []; })]);
  draw();
  if (want?.recap) container.querySelector('.recap-write')?.scrollIntoView({ block: 'start' });
  // Asked anew: who does it may have been changed on another device.
  smoothing?.ask?.answer(false);
  forget();
  capabilities().then((c) => {
    const deal = dealFor(c, 'session_recap');
    canSmooth = Boolean(deal && (deal.paid || c.providers?.ollama?.configured));
    redraw();
  });

  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe(['campaigns', 'characters', 'npcs', 'pages', 'maps', 'table'], async (news) => {
    if (left()) { unsubscribe?.(); unsubscribe = null; return; }
    await read(news);
    if (!left()) draw();
  });
}
const left = () => container?.dataset.rendered !== 'dm-prep';
const redraw = () => { if (container && !left()) draw(); };

let log = [];

/** All of it, or what the news can have changed. */
async function read(news = null, pages = null) {
  const of = (...kinds) => !news || news.gap || news.changes.some((c) => kinds.includes(c.kind));
  // Most of what happens says so in the log too. A person or a map does not.
  const more = of('campaigns', 'characters', 'pages', 'table');
  await Promise.all([
    of('campaigns', 'table') && activeCampaign().then((c) => { campaign = c; }, () => {}),
    more && wholeLog().then((all) => { log = all; }, () => {}),
    of('npcs') && db.list('npcs').then((list) => { people = list; }, () => {}),
    of('maps') && (db.lightMaps ? db.lightMaps() : db.list('maps')).then((list) => { maps = list; }, () => {}),
    of('pages') && kept.read(news, pages).catch(() => {}),
    !of('pages') || !news || readQuests(),
  ]);
  if (more) await readAnswers(campaign);
  events = campaign ? forCampaign(log, campaign.id).events : [];
}

function draw() { saveWords(); keeping(container, paint); }

/** One thing at a time, and it says so when it was not saved. */
async function press(work, said = '') {
  if (busy) return false;
  busy = true;
  let did = true;
  try { await work(); if (said) toast(said, 'ok'); } catch (err) { did = false; toast(err.message || String(err), 'bad'); }
  busy = false;
  redraw();
  return did;
}

function paint() {
  container.innerHTML = '';
  if (!campaign) {
    container.append(el('div', { class: 'panel rivets' }, el('h3', {}, 'No campaign yet'),
      el('p', { class: 'muted' }, 'A prep sheet belongs to a campaign. Begin one in the Lobby or on the Deck.')));
    return;
  }
  container.append(el('div', { class: 'desk-pair' }, recapPanel(), nextSession()));
  const host = el('div', { class: 'prep-sheet', 'data-prep': '' });
  host.paint = () => { saveWords(); keeping(host, () => host.replaceChildren(...sheetParts())); };
  host.append(...sheetParts());
  container.append(host);
}

/* ------------------------------------------------------------------ */
/* the sheet                                                           */
/* ------------------------------------------------------------------ */

function sheetParts() {
  const sheet = sheetNow(campaign);
  const lines = linesOf(sheet);
  const old = sheetsOf(allSheets(), campaign).filter((s) => s.id !== sheet.id && linesOf(s).length).reverse();
  return [
    el('div', { class: 'prep-head' }, el('h3', {}, 'The prep sheet'),
      lines.length ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'prep:end', onClick: () => end(sheet.id) }, 'That session is over') : null),
    el('p', { class: 'muted fine' }, 'Fill in what helps you and leave the rest. Only you can read it. '
      + 'At the table one tap in Combat opens it.'),
    el('div', { class: 'prep-steps' }, STEPS.map((step) => stepPanel(step, lines.filter((l) => l.step === step.id)))),
    old.length ? el('details', { class: 'desk-fold', 'data-keep': 'prep:old', 'data-opened': 'false' }, el('summary', {}, 'Older sheets'), old.map(oldSheet)) : null,
    el('p', { class: 'muted fine' }, 'The eight steps are Sly Flourish\'s, from Return of the Lazy Dungeon Master, in our own words.'),
  ].filter(Boolean);
}

async function end(id) {
  let words;
  try { words = await endPrep(campaign, { id }); } catch (err) { toast(err.message || String(err), 'bad'); return; }
  toast(words ? `${words} carried over to the next sheet` : 'The next sheet is empty', 'ok');
  redraw();
}

function oldSheet(sheet) {
  return el('details', { class: 'desk-fold', 'data-keep': `prep:old:${sheet.id}`, 'data-opened': 'false' },
    el('summary', {}, sheet.over ? new Date(sheet.over).toLocaleDateString([], { day: 'numeric', month: 'long', year: 'numeric' }) : `Sheet ${sheet.n}`),
    STEPS.flatMap((step) => linesOf(sheet).filter((l) => l.step === step.id).map((l) => el('p', { class: 'fine' },
      el('strong', {}, `${step.name}: `), named(l.text), l.used ? ` (${step.used.toLowerCase()})` : ''))));
}

function stepPanel(step, lines) {
  return el('section', { class: 'panel rivets prep-step', 'data-step': step.id, 'aria-label': step.name },
    el('h4', {}, step.name), step.id === 'heroes' ? heroesNow() : null,
    lines.map((line) => lineRow(step, line)), removedRow(step), adder(step));
}

/** What the record says of each hero. What they want is for the DM to write. */
function heroesNow() {
  const all = (getState().characters || []).filter((c) => !c._error);
  const known = new Set(events.map((e) => e.characterId).filter(Boolean));
  for (const p of session.current()?.profiles || []) for (const id of p.characterIds || []) known.add(id);
  const mine = all.filter((c) => known.has(c.id) || c.campaignId === campaign.id);
  const heroes = (mine.length ? mine : all).slice(0, 12);
  if (!heroes.length) return el('p', { class: 'muted fine' }, 'No heroes yet.');
  const threads = dmThreads(events, campaign);
  return el('ul', { class: 'prep-heroes' }, lookAtHeroes(heroes, events, threads).map(({ hero, threads: open, least }) => el('li', { 'data-hero': hero.id },
    heroTag(hero), least ? el('span', { class: 'chip' }, 'Little to do lately') : null,
    open.length ? el('ul', {}, open.slice(-4).map((t) => el('li', {}, named(t.summary || ''),
      t.for === 'dm' ? el('small', { class: 'muted' }, ' (only they and you can read this)') : null))) : null)));
}

function lineRow(step, line) {
  const fight = line.fight ? fightOf(campaign, line) : null;
  const key = `prep:line:${line.id}`;
  let field = null;
  let body;
  if (line.fight) {
    body = el('div', {}, el('strong', {}, fight?.name || line.text), el('p', { class: 'muted fine' }, fight
      ? 'A prepared fight. In Combat, one tap sends it in.' : 'This fight is not prepared any more.'));
  } else {
    field = el('textarea', { rows: '1', 'data-keep': key, 'aria-label': `${step.name}: line` }, line.text);
    whenTyped(field, async (typed, was) => {
      let stored = typed;
      const did = await onSheet(campaign, key, (sheet) => {
        const now = linesOf(sheet).find((l) => l.id === line.id);
        stored = bothWordings(now?.text, was, typed);
        return changeLine(sheet, line.id, { text: stored });
      });
      if (did) { settle(key, typed, stored); return; }
      if (linesOf(sheetNow(campaign)).some((l) => l.id === line.id)) { giveBack(key, typed, was); return; }
      wordsBack(step.id, typed);
    });
    // Only what a clue says is ever told to somebody.
    body = el('div', { class: 'prep-text' }, field, linkable(field, { readers: () => step.id === 'clues', view: true, grow }));
  }
  return el('div', { class: `prep-line${line.used ? ' is-used' : ''}`, 'data-line': line.id }, tickButton(campaign, line, step.used),
    el('div', { class: 'grow' }, body, line.from ? el('small', { class: 'muted' }, 'Carried over') : null, step.id === 'clues' ? clueRow(campaign, line) : null),
    el('button', { type: 'button', class: 'act ghost small', title: 'Remove this line', 'aria-label': `Remove: ${(fight?.name || line.text).slice(0, 60)}`,
      onClick: () => remove(step, line) }, '×'));
}

/** A line was removed on another screen. What was typed in it here waits in the field below, to be added again. */
function wordsBack(step, typed) {
  const add = `prep:add:${step}`;
  const there = container.querySelector(`[data-keep="${add}"]`)?.value.trim();
  giveBack(add, [there, typed].filter(Boolean).join('\n'));
  toast(`That line was removed on another screen. Your words are in the field under ${STEPS.find((s) => s.id === step).name}.`, 'warn');
}

/** Before a redraw takes such a line away with somebody still typing in it. */
function saveWords() {
  if (!campaign) return;
  const there = new Set(linesOf(sheetNow(campaign)).map((l) => l.id));
  for (const field of container.querySelectorAll('.prep-line textarea')) {
    if (field.value === field.defaultValue || there.has(field.closest('[data-line]').dataset.line)) continue;
    const typed = field.value;
    field.value = field.defaultValue;
    drafts.delete(field.dataset.keep);
    wordsBack(field.closest('[data-step]').dataset.step, typed);
  }
}

const gone = new Map();        // step -> { line, at }: removed here, for ten seconds

async function remove(step, line) {
  const at = linesOf(sheetNow(campaign)).findIndex((l) => l.id === line.id);
  if (!await onSheet(campaign, line.id, (sheet) => removeLine(sheet, line.id))) return;
  keepUndo(gone, step.id, { line, at }, redraw);
  redraw();
}

function removedRow(step) {
  const was = gone.get(step.id);
  if (!was) return null;
  return el('div', { class: 'btnrow prep-tell', role: 'status' }, el('span', { class: 'grow' }, 'Removed: ', named(was.line.text)),
    el('button', { type: 'button', class: 'act small', 'data-keep': `prep:back:${step.id}`, onClick: async () => {
      if (!await onSheet(campaign, was.line.id, (sheet) => putBack(sheet, was.line, was.at))) return;
      if (gone.get(step.id) === was) gone.delete(step.id);
      redraw();
    } }, 'Undo'));
}

const byName = (list, kind) => list.filter((x) => x && !x._error && x.id && x.name)
  .sort((a, b) => a.name.localeCompare(b.name)).map((x) => ({ id: x.id, name: x.name, text: linkTo(kind, x.id, x.name) }));

/** What is there to pick for a step, in groups: [label, [{ id, name, text, fight? }]]. */
function picksFor(step) {
  const pages = pagesOf(kept.all(), campaign);
  const page = (...kinds) => byName(pages.filter((p) => kinds.includes(p.kind)), 'pages');
  return {
    heroes: () => [['Heroes', byName(getState().characters || [], 'heroes')]],
    start: () => [['Quests', page('quest')], ['Pages', page('lore', 'handout')]],
    scenes: () => [['Quests', page('quest')], ['People', byName(castOf(people, campaign), 'people')], ['Pages', page('lore', 'place', 'handout')]],
    clues: () => [['Pages', page('lore', 'handout', 'quest')]],
    places: () => [['Places', page('place')], ['Regions', byName(campaign.regions || [], 'places')],
      ['Maps', byName(maps.filter((m) => !m.campaignId || m.campaignId === campaign.id), 'maps')]],
    people: () => [['People', byName(castOf(people, campaign), 'people')], ['Factions', byName(campaign.factions || [], 'factions')]],
    monsters: () => [['Prepared fights', (campaign.encounterTemplates || []).map((t) => ({ id: t.id, name: t.name, text: t.name, fight: t.id }))]],
    treasure: () => [['Magic items', magic.map((m) => ({ id: m.name, name: m.name, text: m.name }))], ['Handouts', page('handout')]],
  }[step.id]().filter(([, list]) => list.length);
}

function adder(step) {
  const key = `prep:add:${step.id}`;
  const field = el('textarea', { rows: '1', 'data-keep': key, placeholder: step.hint, 'aria-label': `Add to ${step.name}` });
  const add = async (text, more = {}) => {
    if (!text.trim()) { field.focus(); return; }
    const line = newLine(step.id, text, more);
    if (await onSheet(campaign, key, (sheet) => addLine(sheet, line))) return;
    giveBack(key, text);
  };
  const groups = picksFor(step);
  const pick = groups.length ? el('select', { 'aria-label': `Pick for ${step.name}`, 'data-keep': `${key}:pick` },
    el('option', { value: '' }, 'Pick...'), groups.map(([label, list], g) => el('optgroup', { label },
      list.map((it) => el('option', { value: `${g}:${it.id}` }, it.name))))) : null;
  // What is picked waits for Add, like a line that is typed: the arrow keys go through a closed list one by one.
  const write = () => {
    const [g, ...id] = (pick?.value || '').split(':');
    const it = groups[g]?.[1].find((x) => x.id === id.join(':'));
    const typed = field.value.trim();
    field.value = '';
    if (pick) pick.value = '';
    // A hero is who the words are about. Anything else is a line of its own.
    const line = it && !it.fight && typed ? `${it.text}${step.id === 'heroes' ? ' wants ' : ': '}${typed}` : it?.text || typed;
    add(line, it?.fight ? { fight: it.fight } : {});
    if (it?.fight && typed) field.value = typed;
  };
  field.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !e.defaultPrevented) { e.preventDefault(); write(); } });
  return el('div', { class: 'prep-add' }, el('div', { class: 'prep-text' }, field, linkable(field, { readers: () => step.id === 'clues', offer: false, grow })),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Add to ${step.name}`, onClick: write }, 'Add'), pick));
}

/* ------------------------------------------------------------------ */
/* the next session                                                    */
/* ------------------------------------------------------------------ */

function nextSession() {
  const now = nextPanel(campaign, redraw);
  const box = now || el('section', { class: 'panel rivets next-session', 'aria-label': 'Next session' }, el('span', { class: 'lvl' }, 'Next session'));
  if (now && !setting) {
    box.querySelector('.btnrow:last-child').append(
      el('button', { type: 'button', class: 'act ghost small', onClick: () => { setting = true; redraw(); } }, 'Change it'),
      el('button', { type: 'button', class: 'act ghost small', onClick: () => press(async () => {
        campaign = await changeCampaign(campaign, (c) => { c.nextSession = null; });
      }, 'Taken off every screen') }, 'Take it off'));
    return box;
  }
  const had = campaign.nextSession && now ? campaign.nextSession : null;
  const was = had ? fieldsOf(had.at) : { date: '', time: '19:00' };
  const input = (key, label, attrs) => el('label', {}, el('span', {}, label), el('input', { 'data-keep': `next:${key}`, 'aria-label': label, ...attrs }));
  const date = input('date', 'Day', { type: 'date', value: was.date });
  const time = input('time', 'Time', { type: 'time', value: was.time });
  const hours = input('hours', 'Hours', { type: 'number', min: '1', max: '24', step: '0.5', value: String(had?.hours || HOURS) });
  const place = input('place', 'Where', { type: 'text', maxlength: '200', value: had?.place || '', placeholder: 'At Kim\'s, or a link' });
  const value = (label) => label.querySelector('input').value;
  const save = () => {
    const at = momentOf(value(date), value(time));
    if (!at) { toast('Choose a day and a time first', 'warn'); return; }
    if (Date.parse(at) < Date.now()) { toast('That moment is past already', 'warn'); return; }
    press(async () => {
      // Another moment is another question. Another place is not.
      const next = { id: had?.at === at ? had.id : newId('ns'), at, zone: zoneHere(), hours: hoursOf({ hours: value(hours) }), place: value(place).trim() };
      campaign = await changeCampaign(campaign, (c) => { c.nextSession = next; });
      setting = false;
      await readAnswers(campaign);
    }, 'Every player can see it in the Lobby and on Party');
  };
  box.append(el('div', { class: 'next-form' }, date, time, hours, place),
    el('p', { class: 'muted fine' }, `By this device's clock (${zoneHere().replace(/_/g, ' ')}). Every phone shows its own time.`),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act small', onClick: save }, had ? 'Save it' : 'Ask who comes'),
      now ? el('button', { type: 'button', class: 'act ghost small', onClick: () => { setting = false; redraw(); } }, 'Leave it as it is') : null));
  return box;
}

/* ------------------------------------------------------------------ */
/* the recap                                                           */
/* ------------------------------------------------------------------ */

const names = () => new Map((getState().characters || []).map((c) => [c.id, c.name]));

function recapPanel() {
  const panel = el('section', { class: 'panel rivets recap-write', 'aria-label': 'Recap' }, el('span', { class: 'lvl' }, 'Last time'));
  const nights = nightsFor(events, campaign);
  if (!nights.length) {
    panel.append(el('p', { class: 'muted fine' }, 'After a session, a recap for the players is drafted here out of the Story.'));
    return panel;
  }
  const at = nights.find((x) => x.n === night) || nights.at(-1);
  const pages = recapsIn(pagesOf(kept.all(), campaign));
  const page = pages.find((p) => (at.sessionId ? p.sessionId === at.sessionId : p.night === at.n));
  if (nights.length > 1) {
    panel.append(el('select', { 'aria-label': 'Which night', 'data-keep': 'recap:night', onChange: (e) => { night = Number(e.target.value); smoother = null; smoothing?.ask?.answer(false); redraw(); } },
      [...nights].reverse().map((x) => el('option', { value: String(x.n), selected: x.n === at.n },
        `Night ${x.n}, ${new Date(x.events[0].ts).toLocaleDateString([], { day: 'numeric', month: 'long' })}`))));
  }
  if (!page) {
    panel.append(el('p', { class: 'muted fine' }, 'The draft is made of what every player may read, so it gives nothing away. You change it, and then you show it.'),
      el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act small', 'data-keep': 'recap:make', onClick: () => press(async () => {
        const draft = await draftNight(at, campaign, names());
        if (!draft) toast('Without the server nobody can say what players may read, so there is no draft. Write it yourself.', 'warn');
        const words = draft ? [draft.text, bestBlow(draft.party, names())].filter(Boolean).join('\n\n') : '';
        kept.put(await keepRecap(campaign, at, { name: `Night ${at.n}${draft?.party.length ? `: ${titleOf(draft.party, names())}` : ''}`, text: words }));
      }) }, 'Write a recap')));
    return panel;
  }
  const part = partsOf(page)[0];
  const shown = page.shown === true;
  const name = el('input', { type: 'text', maxlength: '200', value: page.name || '', 'aria-label': 'Name of the recap', 'data-keep': `recap:name:${page.id}` });
  savedField(name, async (typed) => { kept.put(await changePage(page, (p) => ({ ...p, name: typed.trim() || p.name }))); return kept.get(page.id).name; });
  const text = el('textarea', { class: 'is-tall', 'aria-label': 'The recap', 'data-keep': `recap:text:${page.id}` }, part?.text || '');
  savedField(text, async (typed, was) => {
    let stored = typed;
    kept.put(await changePage(page, (p) => ({ ...p, parts: p.parts.map((x) => (x?.id === part.id ? { ...x, text: (stored = bothWordings(x.text, was, typed)) } : x)) })));
    return stored;
  });
  const offer = smoother?.id === page.id ? smoother : null;
  panel.append(name, text, linkable(text, { readers: () => true, offer: false, grow }),
    el('p', { class: 'muted fine', role: 'status' }, shown ? `It opens on each phone ${opensNow(page, session.current()) ? 'at the table' : 'at the next session'}, once. `
      + 'It is in their Chronicle too, and what you change here they read at once.' : 'Only you can read it.'),
    el('div', { class: 'btnrow' },
      el('button', { type: 'button', class: `act small${shown ? ' ghost' : ''}`, 'aria-pressed': String(shown), 'data-keep': 'recap:show',
        onClick: () => press(async () => {
          await session.refresh().catch(() => {});
          const now = await showRecap(kept.get(page.id) || page, !shown, session.started() ? session.current()?.sessionId || null : null);
          kept.put(now);
          toast(shown ? 'Hidden from players' : `It opens on each phone ${opensNow(now, session.current()) ? 'now' : 'at the next session'}`, 'ok');
        }) },
      shown ? 'Shown to players' : 'Show to players'),
      canSmooth && !offer ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'recap:smooth', disabled: Boolean(smoothing),
        onClick: () => smooth(page.id, text.value) }, smoothing && !smoothing.ask ? 'Smoothing...' : 'Smooth the words') : null));
  const ask = smoothing?.id === page.id ? smoothing.ask : null;
  if (ask) {
    panel.append(el('div', { class: 'recap-offer recap-ask', role: 'group', tabindex: '-1', 'aria-label': 'Send these words?' },
      el('p', {}, el('strong', {}, `These words go to ${dealName(ask.deal)}`)),
      el('p', { class: 'recap-words', tabindex: '0', role: 'region', 'aria-label': 'The words that are sent', style: 'max-height:40vh;overflow:auto' }, ask.text),
      el('p', { class: 'muted fine' }, `It costs: ${inCents(ask.deal.cents)}. ${dealNotes(ask.deal) || 'The company may keep a copy for a while.'}`),
      el('div', { class: 'btnrow' },
        el('button', { type: 'button', class: 'act small', 'data-keep': 'recap:send', onClick: () => ask.answer(true) }, 'Send them'),
        el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'recap:hold', onClick: () => ask.answer(false) }, 'Do not send'))));
  }
  if (offer) {
    panel.append(el('div', { class: 'recap-offer' }, el('p', { class: 'muted fine' }, `Written by ${offer.by}. Read it before you use it.`
      + (offer.cut ? ' It stopped before the end, so something may be missing.' : '')),
      el('p', {}, offer.text), el('div', { class: 'btnrow' },
        el('button', { type: 'button', class: 'act small', onClick: () => press(async () => {
          kept.put(await changePart(page, part.id, { text: offer.text }));
          smoother = null;
        }) }, 'Use this'),
        el('button', { type: 'button', class: 'act ghost small', onClick: () => { smoother = null; redraw(); } }, 'Keep mine'))));
  }
  return panel;
}

const SMOOTH = 'You rewrite the notes of a tabletop game master as a short "last time" that is read aloud. '
  + 'Keep every name and every fact as it stands. Add nothing that is not there. No headings.';
const LONGEST = 18000;       // in UTF-8: what the server lets a model write back

/**
 * Only when the DM asks, and only the words in the box. A model on this computer
 * just does it. Before they go to a service, which the DM must have let have
 * recaps in Settings, the DM reads them as they are sent, each time.
 */
async function smooth(id, text) {
  if (smoothing) return;
  if (!text.trim()) { toast('There are no words to smooth yet', 'warn'); return; }
  if (lettersIn(text) > LONGEST) { toast('This recap is too long to smooth in one go. Make it shorter first.', 'warn'); return; }
  const mine = { id, ask: null };
  smoothing = mine;
  redraw();
  const got = await onTerms('session_recap', (agreed) => generateText({ capability: 'session_recap', agreed,
    maxTokens: Math.max(500, Math.ceil(lettersIn(text) / 3)), temperature: 0.5, system: SMOOTH, prompt: text }), {
    always: true, letters: lettersIn(SMOOTH + text),
    ask: (deal) => (left() ? false : new Promise((done) => {
      mine.ask = { deal, text, answer: (yes) => { mine.ask = null; redraw(); done(yes); } };
      redraw();
      container.querySelector('.recap-ask')?.focus();
    })),
  });
  smoothing = null;
  if (got.ok) {
    const by = got.deal?.paid ? `${dealName(got.deal)}${got.spend ? `, for ${inCents(got.spend.cents)}` : ''}` : 'the model on this computer';
    smoother = { id, text: got.text.trim(), by, cut: got.cut === true };
  } else toast(got.reason || 'The model did not answer.', 'bad');
  redraw();
}
