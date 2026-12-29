/**
 * Two tabs of the DM's one screen: Out of combat, for what is in the scene that
 * is no fight, and Talk, which is the talk of the Stage (social.js) with the
 * people of the scene beside it, and over it who is tied to whom (talk-web.js).
 */

import { el, keepsPlace, toast } from '../../core/store.js';
import { PACE, dayOnRoad, milesIn, roadOf } from '../../core/screen.js';
import { turnDay } from '../../core/strikes.js';
import { lines } from '../../ui/charts/index.js';
import { prose } from '../../ui/prose.js';
import { partsOf } from '../../core/pages.js';
import { boxField } from './adventure-pages.js';
import { readyList } from './reveal.js';
import { bookLink } from './shared.js';
import { readyTalkWith, socialPanel } from './social.js';
import { soundboard } from './soundboard.js';
import { talkWeb } from './talk-web.js';
import { thingsBox } from './screen-things.js';
import { showOdds } from './screen-main.js';
import { SKILLS } from '../../core/rules2024.js';
import { callIt } from './callit.js';
import { box, btn, checkName, fine, fold, gapList, keptLines, line, noticedList, oddsLine, ownLine } from './screen-parts.js';

/* ------------------------------------------------------------------ */
/* Out of combat                                                       */
/* ------------------------------------------------------------------ */

function aloud(S) {
  const parts = S.found.aloud;
  if (!parts.length) return null;
  const host = { pages: () => S.pages, put: S.put, press: (work) => S.act(work) };
  return box('Read aloud', parts.map((p) => el('div', { class: 'scr-aloud' }, ...prose(p.text), boxField(S.scene, p, { savedText: () => p.text }, null, host))));
}

/** The usual ability of a skill is not said: that is what the phones are asked. */
const plainAsk = (ask) => ({ ...ask, ability: ask.skill && SKILLS[ask.skill] === ask.ability ? '' : ask.ability });
const checkRow = (S, c) => el('div', { class: 'scr-check' }, el('div', { class: 'scr-check-head' }, el('strong', {}, checkName(c)),
  btn('Odds', () => showOdds(S, c.ask, c.dc), { name: `The odds of ${checkName(c)}` }),
  // Fills "A check" beside the scene, where the DM asks the phones for it. It asks nobody by itself.
  btn('Call it', () => callIt(plainAsk(c.ask), c.dc), { name: `Call it: ${checkName(c)}` })), oddsLine(S, c.ask, c.dc),
c.text ? el('p', { class: 'fine' }, c.text) : null, c.cost && c.cost !== c.text ? el('p', { class: 'scr-cost' }, el('span', { class: 'chip bad' }, 'Failed'), ' ', c.cost) : null);

function trapRow(S, t) {
  const row = (name, c) => (c ? el('div', {}, el('span', { class: 'eyebrow' }, name), ' ', el('strong', {}, checkName(c)), oddsLine(S, c.ask, c.dc)) : null);
  return el('div', { class: 'scr-check is-trap' }, el('div', { class: 'scr-pair' }, row('To see it', t.spot), row('To make it safe', t.disarm), row('Once it goes off', t.save),
    t.harm ? el('div', {}, el('span', { class: 'eyebrow' }, 'It does'), ' ', el('strong', {}, t.harm)) : null), fold(`trap:${t.text.slice(0, 40)}`, 'What the book says of it', el('p', { class: 'fine' }, t.text), S.run === false));
}

function checksBox(S) {
  const { checks } = S.found;
  const more = [...keptLines(S, 'out', ['cost', 'shut']), ...gapList(S, 'out', ['cost', 'shut'])];
  if (!checks.length && !more.length) return null;
  return box('Checks here', checks.map((c) => checkRow(S, c)), more);
}

function trapsBox(S) {
  const kinds = ['trap-spot', 'trap-disarm', 'trap-trigger', 'trap-harm'];
  const more = [...keptLines(S, 'out', kinds), ...gapList(S, 'out', kinds)];
  if (!S.found.traps.length && !more.length) return null;
  return box('Traps', S.found.traps.map((t) => trapRow(S, t)), more);
}

function ifsBox(S) {
  const kinds = ['if', 'own', 'hole-door', 'hole-thread'];
  return box('If they...', S.found.ifs.map((i) => el('div', { class: 'scr-if' }, el('p', { class: 'scr-when' }, `If ${i.when}`), el('p', {}, i.text.charAt(0).toUpperCase() + i.text.slice(1)))),
    keptLines(S, 'out', kinds), noticedList(S, 'out'), gapList(S, 'out', kinds), S.found.ifs.length || !S.run ? null : keptLines(S, 'out', kinds).length ? null : fine('Nothing is written down. Let it work, and let it cost them time.'), ownLine(S, 'out'));
}

/* ---- the road ---- */

let form = null;

const saveRoad = (S, change) => S.save((c) => { c.screen = { ...(c.screen || {}), road: change(roadOf(c)) }; });

export function roadBox(S) {
  if (!S.campaign) return null;
  const road = roadOf(S.campaign);
  const more = [...keptLines(S, 'out', ['road']), ...gapList(S, 'out', ['road'])];
  if (form) {
    const set = (k) => (v) => { form[k] = v; };
    return box('On the road', line('road:to', 'Where to', form.to, set('to'), { long: 80 }), el('div', { class: 'scr-pair' },
      line('road:miles', 'Miles', form.miles, set('miles'), { type: 'number', long: 4 }), line('road:water', 'Days of water, for one', form.water, set('water'), { type: 'number', long: 3 }),
      line('road:food', 'Days of food, for one', form.food, set('food'), { type: 'number', long: 3 })),
    el('div', { class: 'btnrow' }, btn('Set out', async () => {
      if (!(Number(form.miles) > 0)) { toast('Say how many miles it is', 'warn'); return; }
      const next = { to: form.to.trim(), miles: Number(form.miles), done: 0, pace: road?.pace || 'normal', water: Number(form.water) || 0, food: Number(form.food) || 0 };
      if (await saveRoad(S, () => next)) { form = null; S.redraw(); }
    }, { kind: 'small', keep: 'scr:road:go' }), btn('Never mind', () => { form = null; S.redraw(); })));
  }
  const start = btn(road ? 'Another way' : 'Plan a journey', () => { const miles = S.scene ? milesIn(S.scene) : 0;
    form = { to: '', miles: miles ? String(miles) : '', water: '', food: '' }; S.redraw(); }, { keep: 'scr:road:new' });
  if (!road) return more.length || S.found.road || !S.run ? box('On the road', more, start) : null;
  const n = S.heroes.length || 1;
  const left = road.miles - road.done;
  const days = Math.ceil(left / PACE[road.pace].miles);
  const points = Array.from({ length: Math.min(days, 40) + 1 }, (_, d) => ({ x: d, y: Math.min(road.miles, road.done + d * PACE[road.pace].miles) }));
  const store = (word, held) => { const last = Math.floor(held / n); return `${word} for ${last} day${last === 1 ? '' : 's'}${last < days ? ', which is not enough' : ''}`; };
  return box(road.to ? `On the road to ${road.to}` : 'On the road', lines({ id: 'scr-road', title: 'Miles behind them', xLabel: 'In days', yMin: 0, yMax: road.miles, guessFrom: 0, series: [{ label: 'Miles', colour: '--chart-1', points }],
    answer: left ? `${left} of ${road.miles} miles to go, ${days} day${days === 1 ? '' : 's'} at this pace.` : 'They are there.' }),
  el('p', { class: 'fine' }, `${store('Water', road.water)}. ${store('Food', road.food)}. ${PACE[road.pace].says}`),
  el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Pace' }, Object.entries(PACE).map(([id, p]) => btn(p.name, () => saveRoad(S, (r) => ({ ...r, pace: id })), { pressed: road.pace === id, keep: `scr:pace:${id}` }))),
  el('div', { class: 'btnrow' }, left ? btn('One day on', () => roadDay(S, n), { kind: 'small', keep: 'scr:road:day' }) : null, start,
    btn('Done with it', () => saveRoad(S, () => null), { name: 'Done with this journey' })), more);
}

/** The miles, the stores and the day itself go in one save. */
async function roadDay(S, n) {
  let struck = [];
  let out = null;
  const saved = await S.save((c) => {
    const road = roadOf(c);
    if (!road) { out = null; return; }
    out = dayOnRoad(road, n);
    c.screen = { ...(c.screen || {}), road: out.road };
    struck = turnDay(c);
  });
  if (!saved || !out) return;
  await S.dayTurned(struck);
  if (out.short.length) toast(`Not enough ${out.short.join(' and ')} for everybody today`, 'bad');
}

export function outTab(S) {
  if (!S.scene) return el('div', { class: 'cockpit' }, el('div', { class: 'cockpit-main' }, noScene(S)), el('div', { class: 'cockpit-rail' }, roadBox(S)));
  const rest = partsOf(S.scene).filter((p) => p.as !== 'read');
  return el('div', { class: 'cockpit' }, el('div', { class: 'cockpit-main' }, aloud(S), S.found.road ? roadBox(S) : null, checksBox(S), trapsBox(S), ifsBox(S), thingsBox(S, 'map')),
    el('div', { class: 'cockpit-rail' }, S.found.road ? null : roadBox(S), thingsBox(S, 'item'), box('A sound for this', soundboard(S.redraw)),
      box('The scene', rest.length ? fold(`text:${S.scene.id}`, 'What the book says', keepsPlace(`text:${S.scene.id}`, el('div', { class: 'scr-text' }, ...rest.flatMap((p) => prose(p.text)))), true) : fine('No text on this page.'),
        S.scene.bookPage ? fine(`Page ${S.scene.bookPage} of the book`) : null, bookLink('pages', S.scene.id, 'Open it in the World book')),
      S.campaign ? readyList(S.campaign) : null));
}

export const noScene = (S) => box('No scene yet', fine('A scene is a part of an adventure you brought in, or a page of your own. Its checks, traps, foes and people come onto this screen by themselves.'),
  el('div', { class: 'btnrow' }, btn('Bring in an adventure', () => S.toBoard('bring-in'), { kind: 'small' }), btn('Write a page', () => S.ctx.goToLens('book'))));

/* ------------------------------------------------------------------ */
/* Talk                                                                */
/* ------------------------------------------------------------------ */

export function talkTab(S) {
  const here = S.found.people.map((id) => S.people.find((p) => p.id === id)).filter(Boolean);
  const asks = S.found.checks.filter((c) => ['persuasion', 'deception', 'intimidation', 'insight', 'performance'].includes(c.ask.skill));
  const rest = S.people.filter((p) => !here.includes(p));
  const talkTo = (p) => btn('Get a talk ready', () => {
    if (!readyTalkWith([p.id])) toast('A talk is on already. End it first.', 'warn');
  }, { name: `Get a talk ready with ${p.name || 'nobody by name'}`, keep: `scr:talk:${p.id}` });
  const row = (p) => el('div', { class: 'desk-row' }, el('div', { class: 'grow' }, bookLink('people', p.id, p.name || 'No name'), p.notes?.length ? el('p', { class: 'muted fine' }, String(p.notes.at(-1)).replace(/\[([^\]]*)\]\([^)]*\)/g, '$1').slice(0, 140)) : null), talkTo(p));
  const kept = [...keptLines(S, 'talk'), ...noticedList(S, 'talk'), ...gapList(S, 'talk')];
  return el('div', { class: 'cockpit' }, el('div', { class: 'cockpit-main' }, talkWeb(S), socialPanel({ campaign: S.campaign, open: true }),
    kept.length || (S.scene && !S.run) ? box('If they ask for more', kept, ownLine(S, 'talk')) : null),
  el('div', { class: 'cockpit-rail' }, box('People here', here.length ? here.map(row) : fine(S.scene ? 'The scene names nobody the World book knows.' : 'With a scene, the people it names stand here.'),
    rest.length ? fold('everybody', `Everybody else (${rest.length})`, rest.slice(0, 60).map(row)) : null),
  asks.length ? box('What the book asks for', asks.map((c) => checkRow(S, c))) : null));
}
