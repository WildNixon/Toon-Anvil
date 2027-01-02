/**
 * The map room: the living map of a scene or of the world, large, with everything
 * in it, what is scripted in it, and the two screens it can be shown on.
 *
 *   the row at the top   which map, Play, and where it is shown
 *   the map              drag somebody, press somebody
 *   the side             What happens, What is here, Sizes and places, Sound, The look
 *
 * It lies over the DM's screen and is its own small page: it redraws only itself.
 * What it does is map-desk.js. What the players see is the map that the button
 * "What they see" draws, and that is the very picture that is sent.
 */

import { el, getState, selfPainting, toast } from '../../core/store.js';
import { bedsHere } from '../../core/providers.js';
import { spoken } from '../../core/studio.js';
import { go as openPlace } from '../../app.js';
import * as session from '../../core/session.js';
import * as cast from '../../core/cast.js';
import { DRAWN, GROUNDS, HABITS, LIGHTS, SKIES, addThing, bringBack, changeRoom, changeThing, changeWhole, dmSees, takeOff, takenOff } from '../../core/living-map.js';
import { ACTS, EFFECTS, GROUPS, actWords } from '../../core/map-play.js';
import { giveBack, holdFocus, loadSheet, tabRound, tabs } from '../../ui/kit.js';
import { livingMap } from '../../ui/living-map.js';
import { state as fight } from './runner.js';
import { btn, fine, pick } from './screen-parts.js';
import * as desk from './map-desk.js';
import { layTab } from './lay-tab.js';
import { endGuide, guide, openGuide, shutGuide } from './scan-guide.js';
import { spotsOf } from '../../core/living-map.js';
import { inside as isIn, wallOf } from '../../core/map-shape.js';
import { FOOT } from '../../core/map-shape.js';

let room = null;           // { node, map, side, top, foot, back }
let S = null;
let tab = 'cues';
let picked = null;
let pickedRoom = null;     // a room of a whole place
let asPlayers = false;
let adding = null;         // what the next press on the map puts there
let measuring = null;      // what was pressed to measure from: [] when nothing yet
let writing = null;        // the cue that is being written

const makeId = (kind) => `${kind}-${Math.random().toString(36).slice(2, 12)}`;

const TABS = [{ id: 'cues', label: 'What happens' }, { id: 'things', label: 'What is here' }, { id: 'lay', label: 'Sizes and places' }, { id: 'sound', label: 'Sound' }, { id: 'look', label: 'The look' }];
const KINDS = { hero: 'The party', party: 'The party', person: 'People', foe: 'Foes', trap: 'Traps', item: 'To find', check: 'Checks', exit: 'Ways on', place: 'Places', sound: 'Sounds', prop: 'Things' };
const styles = () => Promise.all([loadSheet(new URL('../../ui/living-map.css', import.meta.url).href), loadSheet(new URL('./map-room.css', import.meta.url).href)]);

/* ---------- the way in ---------- */

export async function openMapRoom(from, which = null, on = null) {
  S = from;
  if (on) tab = on;
  desk.stand(S);
  if (!S.campaign) { toast('There is no campaign yet. One begins on Main.', 'warn'); return; }
  await styles().catch(() => {});
  // A map that the screens show already is not put out by opening another.
  const had = desk.desk();
  const found = await desk.resume();
  desk.open((!had && found && desk.desk()?.at) || which || (desk.desk()?.at ?? (S.scene ? S.scene.id : 'world')));
  if (room) return;
  build();
}

/** The screen behind it was drawn again. */
export function mapRoomStands(now) {
  S = now;
  desk.stand(now);
  // With another campaign there is no such map, and the screen is being drawn: the room goes after that.
  if (room) { if (desk.desk()) draw(); else queueMicrotask(draw); }
}

/** One line for the DM's screen: what is shown now, and the way to the room. */
export function mapStrip(from) {
  if (!from.campaign) return null;
  desk.stand(from);
  const open = (which) => () => openMapRoom(from, which);
  return selfPainting(desk.STRIP, () => stripRow(desk.desk(), from, open), { class: 'map-strip' });
}
function stripRow(d, from, open) {
  const row = [];
  if (d?.casting) row.push(el('span', { class: 'chip' }, d.playing ? 'Playing' : 'Shown'), el('strong', {}, nameOf(d)), btn('Open', open(d.at), { name: 'Open the map that is shown', keep: 'maproom:shown' }), btn('Stop', () => { desk.stop(); from.redraw(); }, { name: 'Stop showing the map', keep: 'maproom:stop' }));
  else {
    const place = from.scene && desk.placeFor(from.scene);
    row.push(from.scene ? btn('Map of this scene', open(from.scene.id), { kind: 'small', keep: 'maproom:scene' }) : null, place ? btn(`Map of ${place.name}`, open(place.id), { keep: 'maproom:place', name: `Map of the whole place: ${place.name}` }) : null, btn('World map', open('world'), { keep: 'maproom:world' }));
  }
  return row;
}
const nameOf = (d) => (d.at === 'world' ? 'The world' : d.page?.name || 'No name');

/* ---------- the room ---------- */

function build() {
  const back = holdFocus();
  const map = livingMap({ dim: 0.45, onPick: press, onMove: move, onEnter: (spot) => { if (adding) press(null, spot); }, mine: (t) => t.id === picked, label: 'The map with everything in it' });
  const theirs = livingMap({ follow: true, keys: false, label: 'What the players see' });
  const top = el('div', { class: 'mr-top' });
  const side = el('div', { class: 'mr-side' });
  const foot = el('p', { class: 'mr-foot', role: 'status' });
  const stage = el('div', { class: 'mr-stage' });
  // A recording begins or ends, or the list of them comes: lines.js and made-here.js tell everybody who has this mark.
  let first = true;
  const ears = selfPainting('data-lines', () => { if (!first) queueMicrotask(draw); first = false; return []; }, { hidden: true });
  const node = el('div', { class: 'map-room', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'The map room', tabindex: '-1' }, top, stage, foot, side, ears);
  const keys = (e) => {
    if (e.key === 'Tab') tabRound(e, node, 'button, input, select, textarea, [tabindex="0"]');
    if (e.key !== 'Escape' || document.querySelector('.sheet-backdrop')) return;
    e.stopPropagation();
    if (guide()) leaveGuide(); else if (measuring) { measuring = null; draw(); } else if (adding || writing) { adding = writing = null; room.side.replaceChildren(); draw(); } else shut();
  };
  node.addEventListener('keydown', keys);
  // While somebody types, the side is not drawn again. Once they are done it is, but not under the button they pressed.
  side.addEventListener('focusout', (e) => { if (isTyping(e.target)) setTimeout(() => { if (room) draw(); }, 0); });
  room = { node, map, theirs, stage, top, side, foot, back };
  desk.onDesk(draw);
  stopHearing = cast.onCast(() => draw());
  cast.readCast();
  document.body.append(node);
  draw();
  top.querySelector('select')?.focus();
}
let stopHearing = () => {};

export function shut() {
  if (!room) return;
  leaveGuide();
  const { node, map, theirs, back } = room;
  room = null;
  adding = writing = picked = pickedRoom = measuring = null;
  asPlayers = false;
  stopHearing();
  desk.onDesk(() => {});
  map.stop();
  theirs.stop();
  node.remove();
  giveBack(back);
  S?.redraw();
}
// Another place was opened: the room is not left lying over it.
addEventListener('hashchange', () => { if (room && !location.hash.startsWith('#dm-screen')) shut(); });

/* ---------- drawing ---------- */

const isTyping = (n) => n?.matches?.('textarea, input:not([type]), input[type="text"], .sg-side input[type="number"]') === true;
const spotIn = (n) => n.dataset?.keep || (n.getAttribute?.('role') === 'tab' ? `tab:${n.textContent}` : null);

function draw() {
  if (!room) return;
  const d = desk.desk();
  if (!d) { shut(); return; }
  const at = document.activeElement;
  const inside = room.node.contains(at);
  const key = inside ? spotIn(at) : null;
  const opened = new Set([...room.side.querySelectorAll('details[open]')].map((n) => n.dataset.more));
  const scroll = room.side.querySelector('.mr-list')?.scrollTop || 0;
  room.top.replaceChildren(...topRow(d));
  const g = guide();
  room.node.classList.toggle('is-guide', Boolean(g));
  if (g) {
    if (room.stage.firstChild !== g.stage) room.stage.replaceChildren(g.stage);
    room.foot.textContent = 'This is the book\u2019s page, for you alone. Press the picture where each one is. Escape leaves it, with what is placed.';
    if (!(room.side.contains(at) && isTyping(at))) {
      room.side.replaceChildren(el('div', { class: 'mr-list sg-side' }, ...g.side.filter(Boolean)));
      room.side.querySelector('.mr-list').scrollTop = scroll;
      if (key) [...room.side.querySelectorAll('[data-keep]')].find((n) => n.dataset.keep === key)?.focus({ preventScroll: true });
    }
    return;
  }
  const shown = asPlayers ? room.theirs : room.map;
  if (room.stage.firstChild !== shown.node) room.stage.replaceChildren(shown.node);
  if (asPlayers) room.theirs.draw(desk.seenByPlayers());
  else {
    const t = picked && d.now.things.find((x) => x.id === picked);
    if (!t) picked = null;
    const sees = dmSees(d.now, { fx: d.st.fx, say: d.st.say });
    // Where nobody gave a size the edge is broken, for the DM alone.
    if (d.at !== 'world' && (tab === 'lay' || d.now.squares)) sees.rooms = sees.rooms.map((r) => (r.sized ? r : { ...r, guess: true }));
    room.map.draw({ ...sees, playing: d.playing });
    room.map.pick(picked);
  }
  room.node.classList.toggle('is-adding', Boolean(adding));
  room.foot.textContent = measuring ? measured(d) : adding ? `Press the map where ${adding.name.toLowerCase()} stands, or Enter for the middle of it. Escape stops it.` : asPlayers ? 'This is what the players see. Nothing else is sent.'
    : d.begun ? 'It has begun. What you move or show now is for this time, and Stop puts it back.' : 'Drag anything to its place. Faint is what the players do not see.';
  // Not under the hand that types in it.
  const form = writing && room.side.querySelector('.mr-write');
  if (!form && !(room.side.contains(at) && isTyping(at))) {
    if (d.at === 'world' && tab === 'lay') tab = 'cues';
    const row = tabs({ items: TABS.filter((t) => t.id !== 'lay' || d.at !== 'world'), active: tab, onSelect: (id) => { tab = id; writing = null; draw(); } });
    room.side.replaceChildren(row, el('div', { class: 'mr-list' }, ...{ cues: cuesTab, things: thingsTab, lay: (x) => layTab({ page: x.page, map: x.map, keep: desk.keepLay, write: desk.writePage, redraw: draw, again: () => drawAgain(x) }), sound: soundTab, look: lookTab }[tab](d).filter(Boolean)));
    room.side.querySelector('.mr-list').scrollTop = scroll;
    for (const n of room.side.querySelectorAll('details')) if (opened.has(n.dataset.more)) n.open = true;
    if (writing) room.side.querySelector('.mr-write input')?.focus();
  }
  // Whoever goes by the keyboard stays where they were, or in the room at least, where Escape is heard.
  if (inside && !room.node.contains(document.activeElement)) ((key && [...room.node.querySelectorAll('[data-keep], [role="tab"]')].find((n) => spotIn(n) === key)) || room.node).focus({ preventScroll: true });
}

function topRow(d) {
  const { screens = 0 } = cast.castNow();
  // With a book open the scenes are that book's. A place of the DM's own has its map all the same.
  const own = S.pages.filter((p) => p.kind === 'place' && !p._error && !p.adventure && !p.within && !p.boxOf && p.id !== d.at && !S.scenes.some((s) => s.id === p.id));
  const wholes = desk.placesHere();
  const heads = new Set(wholes.map((p) => p.id));
  const choose = el('select', { 'aria-label': 'Which map', 'data-keep': 'mr:which', onChange: (e) => { leaveGuide(); picked = pickedRoom = null; writing = null; desk.open(e.target.value); } },
    el('option', { value: 'world', selected: d.at === 'world' || null }, 'The world'),
    el('optgroup', { label: 'Scenes' }, [...S.scenes, ...(d.page && !S.scenes.some((p) => p.id === d.at) ? [d.page] : [])].filter((p) => !heads.has(p.id)).map((p) => el('option', { value: p.id, selected: p.id === d.at || null }, `${'\u2003'.repeat(Math.max(0, (p.depth ?? 1) - 1))}${p.name || 'No name'}`))),
    wholes.length ? el('optgroup', { label: 'Whole places' }, wholes.map((p) => el('option', { value: p.id, selected: p.id === d.at || null }, `${p.name} (${p.rooms} rooms)`))) : null,
    own.length ? el('optgroup', { label: 'Your own places' }, own.map((p) => el('option', { value: p.id }, p.name || 'No name'))) : null);
  const waits = d.cues.some((c) => c.on === 'play' && !d.st.done.includes(c.id));
  const toggle = (what, words) => btn(words, () => desk.show(what, !d.on[what]), { kind: d.on[what] ? 'small' : 'ghost small', pressed: d.on[what], keep: `mr:${what}`, off: !cast.canCast() });
  return [el('h2', { class: 'vh' }, 'The map room'), choose,
    el('div', { class: 'btnrow' },
      d.playing ? btn('Pause', () => desk.pause(), { kind: 'small', keep: 'mr:play' }) : btn('Play', () => play(d), { kind: 'small', keep: 'mr:play' }),
      btn('Next', () => desk.next(), { keep: 'mr:next', off: !waits, name: 'Next: what comes now, without the wait' }),
      btn('Stop', () => desk.stop(), { keep: 'mr:stop', off: !d.begun && !d.casting })),
    el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Where it is shown' }, toggle('tv', screens ? `Big screen (${screens})` : 'Big screen'), toggle('phones', 'Phones'),
      btn(asPlayers ? 'My map' : 'What they see', () => { asPlayers = !asPlayers; adding = null; draw(); }, { pressed: asPlayers, keep: 'mr:theirs' }), btn('Put it on a screen', screensSheet, { keep: 'mr:screens' })),
    btn('Close', shut, { keep: 'mr:close', name: 'Close the map room' })];
}

/** Play: this scene is the one that is played, and everybody is out of combat with it. */
async function play(d) {
  const on = fight.started;
  desk.play();
  if (on) toast('A fight is on, so the phones stay with the fight. The big screen shows the map.', 'warn');
  else if (session.isOpen() && desk.desk()?.on.tv && !desk.desk()?.on.phones) toast('The phones are off: only the big screen shows it. Press Phones to show it there too.', 'warn');
  else if (!cast.canCast()) toast('It plays here. To show it on other screens the app has to run with its server.', 'warn');
  if (d.at !== 'world' && S.scenes.some((p) => p.id === d.at) && S.scene?.id !== d.at) await S.pickScene(d.at);
  if (!on && getState().part !== 'out') S.go('out');
}

/* ---------- what happens ---------- */

function cuesTab(d) {
  if (writing) return [cueForm(d)];
  const has = (c) => d.st.done.includes(c.id);
  const next = d.cues.find((c) => c.on === 'play' && !has(c));
  const setOn = (c, to) => desk.keep((p) => changeWhole(p, { cues: { ...p.cues, on: { ...p.cues?.on, [c.id]: to } } }));
  const row = (c) => el('li', { class: `mr-cue${has(c) ? ' is-done' : ''}${d.playing && c === next ? ' is-next' : ''}` },
    el('button', { type: 'button', class: 'mr-go', 'data-keep': `mr:cue:${c.id}`, onClick: () => desk.press(c.id) }, el('strong', {}, c.name), el('small', {}, c.acts.map((a) => actWords(d.map, a)).filter(Boolean).join('. '))),
    c.text && c.text !== c.name ? el('p', { class: 'muted fine' }, c.text) : null,
    el('details', { class: 'mr-more', 'data-more': c.id }, el('summary', { 'aria-label': `Change: ${c.name}`, 'data-keep': `mr:more:${c.id}` }, 'Change'), el('div', { class: 'btnrow' },
      btn(c.on === 'play' ? 'Wait for my press' : 'Goes by itself', () => setOn(c, c.on === 'play' ? 'press' : 'play'), { keep: `mr:on:${c.id}` }),
      btn('Copy and change', () => { writing = { ...structuredClone(c), id: c.own ? c.id : makeId('cue'), was: c.own ? null : c.id }; draw(); }, { keep: `mr:edit:${c.id}` }),
      btn('Take it out', () => desk.keep((p) => changeWhole(p, { cues: c.own ? { ...p.cues, own: (p.cues?.own || []).filter((x) => x.id !== c.id) } : { ...p.cues, out: [...(p.cues?.out || []), c.id] } })), { keep: `mr:out:${c.id}` }))));
  const group = (name, says, rows) => (rows.length ? [el('h3', {}, name), fine(says), el('ol', { class: 'mr-cues' }, rows.map(row))] : []);
  const out = d.patch.cues?.out?.length || 0;
  return [...group('When you press Play', 'These go one after another.', d.cues.filter((c) => c.on === 'play')), ...group('When it happens', 'Press one when the moment comes.', d.cues.filter((c) => c.on === 'press')),
    el('div', { class: 'btnrow' }, btn('Write a moment', () => { writing = { id: makeId('cue'), on: 'press', name: '', text: '', wait: 4, acts: [{ do: 'show', who: 'foes' }] }; draw(); }, { kind: 'small', keep: 'mr:write' }),
      out ? btn(`Bring back what I took out (${out})`, () => desk.keep((p) => changeWhole(p, { cues: { ...p.cues, out: [] } })), { keep: 'mr:back' }) : null)];
}

/** A moment of the DM's own: what it is called, and up to six things that it does. */
function cueForm(d) {
  const w = writing;
  const places = [...d.map.rooms.filter((r) => r.name), ...d.map.lands].map((r) => [r.id, r.name]);
  const things = d.map.things.filter((t) => !t.own).map((t) => [t.id, t.name || t.label]);
  const who = [...Object.entries(GROUPS).filter(([id]) => id !== 'all'), ...places, ...things];
  // What was chosen changes the fields after it. Whoever chose it stays on it.
  const controls = (f) => [...f.querySelectorAll('input, select, button')];
  const again = () => { const i = controls(form).indexOf(document.activeElement); const now = cueForm(d); form.replaceWith(now); const all = controls(now); all[Math.min(Math.max(i, 0), all.length - 1)]?.focus(); };
  const select = (label, options, value, on) => el('select', { 'aria-label': label, onChange: (e) => { on(e.target.value); again(); } }, options.map(([id, name]) => el('option', { value: id, selected: id === value || null }, name)));
  const first = { show: () => ({ who: 'foes' }), hide: () => ({ who: 'foes' }), move: () => ({ who: 'party', to: 'in' }), fx: () => ({ kind: 'burst', at: 'party' }), say: () => ({ who: null, text: '' }), light: () => ({ to: 'dark' }), sky: () => ({ to: 'storm' }), look: () => ({ at: 'all' }), does: () => ({ who: 'foes', to: 'patrol' }) };
  const more = (a) => ({
    show: () => [select('Who or what', who, a.who, (v) => { a.who = v; })], hide: () => [select('Who or what', who, a.who, (v) => { a.who = v; })],
    move: () => [select('Who', who, a.who, (v) => { a.who = v; }), select('Where to', [['in', 'further in'], ['party', 'to the party'], ['away', 'away'], ['step', 'a step closer'], ...places, ...things], a.to, (v) => { a.to = v; })],
    fx: () => [select('What', Object.entries(EFFECTS).map(([id, [name]]) => [id, name]), a.kind, (v) => { a.kind = v; }), select('Where', who, a.at, (v) => { a.at = v; })],
    say: () => [select('Who', [['', 'Read aloud'], ...things], a.who || '', (v) => { a.who = v || null; }), el('input', { type: 'text', 'aria-label': 'The words', maxlength: '1200', value: a.text || '', onInput: (e) => { a.text = e.target.value; } })],
    light: () => [select('Which', Object.entries(LIGHTS), a.to, (v) => { a.to = v; })], sky: () => [select('Which', Object.entries(SKIES), a.to, (v) => { a.to = v; })],
    look: () => [select('At', [['all', GROUPS.all], ...who], a.at, (v) => { a.at = v; })], does: () => [select('Who', who, a.who, (v) => { a.who = v; }), select('What', Object.entries(HABITS), a.to, (v) => { a.to = v; })],
  }[a.do] || (() => [el('span', { class: 'muted fine' }, actWords(d.map, a))]))();
  const done = () => { writing = null; room.side.replaceChildren(); draw(); };
  const form = el('form', { class: 'mr-write', onSubmit: async (e) => {
    e.preventDefault();
    if (!w.name.trim()) { toast('Give it a name first.', 'warn'); return; }
    if (w.acts.some((a) => a.do === 'say' && !String(a.text || '').trim())) { toast('Write the words that are said.', 'warn'); return; }
    const cue = { id: w.id, on: w.on, name: w.name.trim(), text: w.text, wait: w.wait, acts: w.acts };
    if (await desk.keep((p) => { const own = (p.cues?.own || []).filter((x) => x.id !== cue.id); return changeWhole(p, { cues: { ...p.cues, own: [...own, cue], ...(w.was ? { out: [...(p.cues?.out || []), w.was] } : {}) } }); })) done();
  } },
  el('h3', {}, 'A moment'), el('label', {}, 'What it is called', el('input', { type: 'text', maxlength: '90', value: w.name, onInput: (e) => { w.name = e.target.value; } })),
  el('label', { class: 'mr-check' }, el('input', { type: 'checkbox', checked: w.on === 'play' || null, onChange: (e) => { w.on = e.target.checked ? 'play' : 'press'; } }), 'It goes by itself after Play'),
  el('ol', { class: 'mr-acts' }, w.acts.map((a, i) => el('li', {}, select('What it does', [...Object.entries(ACTS).filter(([id]) => id !== 'say' || a.do === 'say' || !w.acts.some((x) => x.do === 'say')), ...(ACTS[a.do] ? [] : [[a.do, 'Plays a sound']])], a.do, (v) => { w.acts[i] = { do: v, ...first[v]?.() }; }), ...more(a),
    w.acts.length > 1 ? btn('\u00d7', () => { w.acts.splice(i, 1); again(); }, { name: 'Take this out' }) : null))),
  w.acts.length < 6 ? btn('And then', () => { w.acts.push({ do: 'look', at: 'all' }); again(); }) : null,
  el('div', { class: 'btnrow' }, el('button', { type: 'submit', class: 'act small' }, 'Keep it'), btn('Not now', done)));
  return form;
}

/* ---------- what is here ---------- */

const change = (d, id, what, kind = 'thing') => desk.keep((p) => (kind === 'room' ? changeRoom : changeThing)(p, id, what));
/** Who is seen: now, when it has begun, and otherwise for good. */
function setSeen(d, x, yes, kind) {
  if (d.begun) desk.forNow((st) => ({ seen: { ...st.seen, [x.id]: yes } })); else change(d, x.id, { seen: yes }, kind);
}

const plain = (all) => all.filter((x) => !x.seen && !x.own && !x.secret);
/** All of a kind at once. What may be a secret stays hidden, and is shown one by one. */
function showAll(d, all) {
  if (d.begun) desk.forNow((st) => ({ seen: { ...st.seen, ...Object.fromEntries(all.map((x) => [x.id, true])) } }));
  else desk.keep((p) => all.reduce((q, x) => changeThing(q, x.id, { seen: true }), p));
}

function thingsTab(d) {
  const eye = (x, kind) => (x.own ? el('span', { class: 'muted fine' }, 'yours') : btn(x.seen ? 'Seen' : 'Hidden', () => setSeen(d, x, !x.seen, kind), { kind: x.seen ? 'small' : 'ghost small', pressed: x.seen, keep: `mr:eye:${x.id}`, name: `${x.name || x.label}: ${x.seen ? 'the players see it' : 'hidden from the players'}` }));
  const row = (t) => el('li', { class: `mr-thing${t.id === picked ? ' is-picked' : ''}` },
    el('button', { type: 'button', class: 'mr-name', 'aria-expanded': String(t.id === picked), 'data-keep': `mr:thing:${t.id}`, onClick: () => { press(t.id === picked ? null : t.id, null, true); } }, t.name || t.label), eye(t, 'thing'),
    t.id === picked ? thingForm(d, t) : null);
  const groups = new Map();
  for (const t of d.now.things) { const name = KINDS[t.kind] || KINDS.prop; groups.set(name, [...(groups.get(name) || []), t]); }
  const order = [...new Set(Object.values(KINDS))].filter((n) => groups.has(n));
  const places = d.at === 'world' ? d.now.lands : d.now.rooms.length > 1 ? d.now.rooms : [];
  const off = takenOff(d.patch).length;
  return [d.map.undrawn ? fine(`There is more here than a map holds: ${d.map.undrawn} ${d.at === 'world' ? 'lands or places are' : 'things are'} not drawn. The players are not told.`) : null,
    el('div', { class: 'btnrow' }, el('select', { 'aria-label': 'Add something', 'data-keep': 'mr:add', onChange: (e) => { const [draw1, name] = DRAWN.find(([id]) => id === e.target.value) || []; adding = draw1 ? { draw: draw1, name } : null; asPlayers = false; draw(); } },
    el('option', { value: '' }, 'Add something'), DRAWN.map(([id, name]) => el('option', { value: id, selected: adding?.draw === id || null }, name))),
  off ? btn(`Bring back what I took off (${off})`, () => desk.keep(bringBack), { keep: 'mr:off' }) : null),
  places.length ? [el('h3', {}, d.at === 'world' ? 'Lands' : 'Rooms'), el('ul', { class: 'mr-things' }, places.map((r) => roomRow(d, r, eye(r, 'room'))))] : null,
  d.at === 'world' && d.map.lands.length > 1 ? el('div', { class: 'btnrow' }, btn('Put the lands where they belong', () => drawAgain(d), { keep: 'mr:lands' })) : null,
  ...order.map((name) => [el('h3', {}, name), name === KINDS.prop && plain(groups.get(name)).length > 1 ? btn(`Show all but the secret ones (${plain(groups.get(name)).length})`, () => showAll(d, plain(groups.get(name))), { keep: 'mr:showall' }) : null, el('ul', { class: 'mr-things' }, groups.get(name).map(row))])].flat().filter(Boolean);
}

/** A room or a land. Of a whole place a room has its scene, and the party can go there. */
function roomRow(d, r, eye) {
  if (!d.map.place) return el('li', { class: 'mr-thing' }, el('span', { class: 'mr-name' }, r.name || 'No name'), eye);
  const on = r.id === pickedRoom;
  const scene = S.scenes.some((p) => p.id === r.page) ? r.page : null;
  return el('li', { class: `mr-thing${on ? ' is-picked' : ''}`, 'data-room': r.id },
    el('button', { type: 'button', class: 'mr-name', 'aria-expanded': String(on), 'data-keep': `mr:room:${r.id}`, onClick: () => { pickedRoom = on ? null : r.id; draw(); if (!on) room.map.see(r.x, r.y, Math.min(room.map.view?.w || 1100, 1300)); } }, `${r.n}. ${r.name || 'No name'}`), eye,
    on ? el('div', { class: 'mr-form' }, r.text ? fine(r.text) : null, el('div', { class: 'btnrow' }, btn('The party goes here', () => desk.enter(r.id), { kind: 'small', keep: `mr:enter:${r.id}` }),
      scene ? btn('Open its scene', async () => { await S.pickScene(scene); shut(); }, { keep: `mr:open:${r.id}` }) : null)) : null);
}

/** "Draw this map again", and the lands of the world: the page of the book beside the list (scan-guide.js). */
function drawAgain(d) {
  const world = d.at === 'world';
  const pages = world ? S.scenes : [d.page, ...S.pages.filter((p) => p.within && p.within === d.page.within)];
  const maps = [...new Set(pages.flatMap((p) => (p.parts || []).flatMap((x) => [...String(x.text || '').matchAll(/\bmap is on page (\d+) of the book/gi)].map((m) => Number(m[1])))))].sort((a, b) => a - b);
  const from = world ? 1 : d.page.bookPage || 1;
  const near = maps.slice().sort((a, b) => Math.abs(a - from) - Math.abs(b - from));
  const lay = d.page?.run?.lay || {};
  const spots = world ? null : spotsOf(d.page);
  asPlayers = false;
  adding = measuring = writing = null;
  openGuide({ rooms: !world, title: world ? 'Where the lands are' : `Draw this map again: ${nameOf(d)}`, book: (world ? S.scenes.find((p) => p.book) : d.page)?.book || null, pages: near, page: near[0] || from, redraw: draw, away: draw,
    rows: world ? d.map.lands.map((l, i) => ({ n: i + 1, name: l.name })) : d.map.rooms.map((r) => ({ n: r.n, name: r.name || 'No name' })),
    start: world ? { at: Object.fromEntries(d.map.lands.flatMap((l, i) => (d.patch.at?.[l.region || l.id] ? [[i + 1, d.patch.at[l.region || l.id]]] : []))), scan: d.patch.scan } : { at: Object.fromEntries(spots.at), edge: Object.fromEntries(spots.edge), more: lay.more, scan: lay.scan },
    draw: async (out) => { if (await desk.putAgain(out)) { room?.map.all(); toast(world ? 'The lands lie as on your map.' : 'The map is drawn. Its walls, light and things are the app\u2019s own.', 'ok'); } draw(); } });
  draw();
}
/** Whatever way the guide is left, what was placed is drawn. */
function leaveGuide() { if (guide()?.changed) endGuide(); else if (guide()) { shutGuide(); draw(); } }

function thingForm(d, t) {
  const sizes = [[0.7, 'Small'], [1, 'Usual'], [1.4, 'Large'], [2, 'Huge']];
  const near = sizes.reduce((a, b) => (Math.abs(b[0] - t.big) < Math.abs(a[0] - t.big) ? b : a))[0];
  const heroish = ['hero', 'party'].includes(t.kind);
  const own = t.kind === 'person' ? desk.linesHere(t.id) : t.kind === 'sound' ? [...desk.heard(d).under, ...desk.heard(d).once].filter((x) => x.id === t.sound) : [];
  return el('div', { class: 'mr-form' }, t.note ? fine(t.note) : null,
    t.kind === 'place' && t.page ? el('div', { class: 'btnrow' }, btn('Open its map', () => { picked = null; desk.open(t.page); }, { kind: 'small', keep: `mr:itsmap:${t.id}` })) : null,
    own.length ? el('ul', { class: 'line-list', 'aria-label': 'What is recorded' }, own.map((x) => soundRow(x, x.name || spoken(x.text || '')))) : null,
    t.own || heroish ? null : el('label', {}, 'What the players call it', el('input', { type: 'text', maxlength: '60', value: t.label || '', placeholder: 'No name', 'data-keep': `mr:label:${t.id}`, onChange: (e) => change(d, t.id, { label: e.target.value.trim() }) })),
    heroish || t.own ? null : pick(`mr:does:${t.id}`, 'What it does by itself', Object.entries(HABITS), t.does, (v) => (d.begun ? desk.forNow((st) => ({ does: { ...st.does, [t.id]: v } })) : change(d, t.id, { does: v }))),
    heroish ? null : pick(`mr:big:${t.id}`, 'How large', sizes, near, (v) => change(d, t.id, { big: Number(v) })),
    stepRow(d, t),
    heroish ? null : btn('Take it off the map', () => { picked = null; desk.keep((p) => takeOff(p, t.id)); }, { keep: `mr:gone:${t.id}` }));
}

/** To another room or a step to one side, without a mouse. */
function stepRow(d, t) {
  const places = d.at === 'world' ? d.now.lands : d.now.rooms.length > 1 ? d.now.rooms : [];
  const step = (words, name, x, y) => btn(words, () => move(t.id, t.x + x, t.y + y), { name: `Move ${name}`, keep: `mr:step:${name}` });
  return el('div', {}, places.length ? pick(`mr:to:${t.id}`, 'Where it is', places.map((r) => [r.id, r.name || 'No name']), t.room, (v) => { const r = places.find((p) => p.id === v); if (r) move(t.id, Math.round(r.x), Math.round(r.y + r.h * 0.15)); }) : null,
    el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Move it' }, step('\u2190', 'left', -50, 0), step('\u2191', 'up', 0, -50), step('\u2193', 'down', 0, 50), step('\u2192', 'right', 50, 0)));
}

/* ---------- the sound ---------- */

const soundRow = (x, words, more = null) => {
  const on = desk.isHeard(x);
  return el('li', { class: `line-row${on ? ' is-on' : ''}` }, btn(on ? 'Stop' : 'Play', () => { desk.toggleSound(x); draw(); }, { kind: on ? 'small' : 'ghost small', pressed: on, keep: `mr:sound:${x.id}`, name: `${on ? 'Stop' : 'Play'}: ${words}` }), el('span', {}, words, more));
};
const rowsOf = (name, all) => (all.length ? [el('h3', {}, name), el('ul', { class: 'line-list' }, all)] : []);

/** Everything recorded for this scene, and what of it goes with Play by itself. */
function soundTab(d) {
  const h = desk.heard(d);
  const keepSound = (what) => desk.keep((p) => changeWhole(p, { sound: { ...p.sound, ...what } }));
  const any = h.under.length || h.once.length || h.aloud.length || h.people.length;
  return [el('div', { class: 'btnrow' }, btn('Quiet', () => { desk.silence(); draw(); }, { keep: 'mr:quiet' })),
    fine('Play starts the background. Read-aloud text and lines play at their moments, and the next moment waits for them. It all comes from this computer.'),
    pick('mr:bed', 'Background from the app', [['', 'None'], ...Object.entries(bedsHere()).map(([id, b]) => [id, b.label])], h.bed || '', async (v) => { if (await keepSound({ bed: v || null })) desk.changeBed(v || null); }),
    ...rowsOf('Background of this scene', h.under.map((x) => { const off = h.off.includes(x.id); return soundRow(x, x.name || 'A sound', el('label', { class: 'mr-check' }, el('input', { type: 'checkbox', checked: !off || null, 'data-keep': `mr:under:${x.id}`, onChange: (e) => keepSound({ off: e.target.checked ? h.off.filter((id) => id !== x.id) : [...h.off, x.id] }) }), 'starts with Play')); })),
    ...rowsOf('Read aloud', h.aloud.map((x) => soundRow(x, spoken(x.text || '')))),
    ...h.people.flatMap((p) => rowsOf(p.name, p.lines.map((x) => soundRow(x, spoken(x.text || ''))))),
    ...rowsOf('Sounds', h.once.map((x) => soundRow(x, x.name || 'A sound'))),
    any ? null : fine(d.at === 'world' ? 'Recordings belong to scenes. The world has a background.' : 'Nothing is recorded for this scene yet. Campaign, \u201cArt, voices and sounds\u201d makes its read-aloud text, lines and sounds, and they stand here by themselves.')].filter(Boolean);
}

/* ---------- the look ---------- */

function lookTab(d) {
  const whole = (key, label, options, value) => pick(`mr:${key}`, label, Object.entries(options).map(([id, x]) => [id, x.name || x]), value, (v) => {
    if (d.begun && key !== 'ground') desk.forNow(() => ({ [key]: v })); else desk.keep((p) => changeWhole(p, { [key]: v }));
  });
  return [el('label', { class: 'scr-line' }, el('span', { class: 'eyebrow' }, 'Title the players see'), el('input', { type: 'text', maxlength: '80', value: d.map.label || '', placeholder: 'None', 'data-keep': 'mr:title', onChange: (e) => desk.keep((p) => changeWhole(p, { label: e.target.value.trim() })) })),
    d.at === 'world' ? null : whole('ground', 'The ground', GROUNDS, d.now.ground), whole('light', 'The light', LIGHTS, d.now.light), whole('sky', 'The weather', SKIES, d.now.sky),
    d.at === 'world' ? null : el('div', {}, el('div', { class: 'btnrow' },
      btn('Squares', () => desk.keep((p) => changeWhole(p, { squares: !p.squares })), { pressed: d.now.squares === true, keep: 'mr:squares', name: 'Squares of 5 feet' }),
      btn('Measure', () => { measuring = measuring ? null : []; asPlayers = false; draw(); }, { pressed: Boolean(measuring), keep: 'mr:measure', name: 'Measure between two' })),
    fine(d.now.rooms.some((r) => r.sized) ? 'Squares of 5 feet lie over every room whose size you kept. The other screens show them too.' : 'Squares need a room whose size you kept: see Sizes and places.')),
    Object.keys(d.patch).some((k) => !['salt', 'seed'].includes(k)) ? btn('Put the map back as it came', () => desk.keep((p) => (p.salt ? { salt: p.salt } : {})), { keep: 'mr:reset' }) : null,
    fine(d.at === 'world' ? 'The lands are the regions of your campaign, where your own map has them pinned. Their weather is today\u2019s.' : 'The map is made from the words of the scene. Change the page and the map follows.')];
}

/* ---------- hands on the map ---------- */

/** The feet between two that were pressed, counted in squares as a fight counts them: a step to the side of a corner is 5 too. */
function measured(d) {
  const two = measuring.map((id) => d.now.things.find((t) => t.id === id)).filter(Boolean);
  if (two.length < 2) return two.length ? `From ${two[0].name}. Press the other one.` : 'Press one, and then another. Escape stops it.';
  const [a, b] = two;
  const rooms = new Map(d.now.rooms.map((r) => [r.id, r]));
  if (a.room !== b.room || !rooms.get(a.room)?.sized) return `${a.name} to ${b.name}: nobody knows. Both have to be in one room whose size you kept.`;
  const steps = (x, y) => Math.round(Math.abs(x - y) / (5 * FOOT));
  return `${a.name} to ${b.name}: ${5 * Math.max(1, steps(a.x, b.x), steps(a.y, b.y))} feet.`;
}

function press(id, at, fromList = false) {
  const d = desk.desk();
  if (measuring && id) { measuring = measuring.length > 1 ? [id] : [...measuring.filter((x) => x !== id), id]; draw(); return; }
  if (adding && at) {
    const a = adding;
    adding = null;
    const near = [...d.map.rooms, ...d.map.lands].sort((x, y) => Math.hypot(x.x - at[0], x.y - at[1]) - Math.hypot(y.x - at[0], y.y - at[1]))[0];
    desk.keep((p) => addThing(p, { id: makeId('own'), kind: 'prop', draw: a.draw, name: a.name, label: a.name, x: at[0], y: at[1], room: near?.id }));
    return;
  }
  // The floor of a room of a whole place was pressed.
  if (!id && at && d.map.place && !writing) {
    const r = d.now.rooms.find((x) => isIn(at, wallOf(x)));
    if (r) { picked = null; pickedRoom = r.id; tab = 'things'; draw(); room.side.querySelector(`[data-room="${r.id}"]`)?.scrollIntoView({ block: 'nearest' }); return; }
  }
  picked = id;
  if (id && !fromList && !writing) { tab = 'things'; }
  draw();
  if (id && !fromList) room.side.querySelector('.is-picked')?.scrollIntoView({ block: 'nearest' });
  if (id && fromList) { const t = d.now.things.find((x) => x.id === id); if (t) room.map.see(t.x, t.y, Math.min(room.map.view?.w || 900, 1100)); }
}
function move(id, x, y) {
  const d = desk.desk();
  picked = id;
  const to = [Math.min(d.map.w - 20, Math.max(20, x)), Math.min(d.map.h - 20, Math.max(20, y))];
  if (d.begun) desk.forNow((st) => ({ at: { ...st.at, [id]: to } })); else change(d, id, { x: to[0], y: to[1] });
}

/* ---------- other screens ---------- */

/** Three ways onto a television: a second window, the browser's own cast button, and a link or the code. */
function screensSheet() {
  const status = session.current() || {};
  const lan = (status.addresses || []).find((a) => !a.includes('127.0.0.1'));
  const url = new URL('./tv.html', location.href.split('#')[0]).href;
  const out = el('div', { class: 'mr-screens-link' });
  const says = (words) => { out.replaceChildren(fine(words)); };
  const box = el('div', { class: 'sheet-backdrop' });
  const close = () => { box.remove(); room?.node.querySelector('[data-keep="mr:screens"]')?.focus(); };
  const open = () => { if (!window.open(url, 'toonanvil-tv', 'popup,width=1280,height=720')) says('The browser did not open the window. Allow pop-ups for this page, and press it again.'); };
  const castIt = async () => {
    try { await new window.PresentationRequest([url]).start(); says('It is on that screen.'); } catch (err) { if (err?.name !== 'NotAllowedError' && err?.name !== 'AbortError') says('This browser found no screen to cast to. Use the second window, and the browser\u2019s own Cast in its menu.'); }
  };
  const link = async () => {
    try { const got = await cast.newScreen(); const at = `${lan || location.origin}/tv.html#t=${got.token}`; out.replaceChildren(el('label', {}, 'Open this on the other screen. It shows the map and nothing else.', el('input', { type: 'text', readonly: true, value: at, onFocus: (e) => e.target.select() }))); out.querySelector('input').focus(); } catch (err) { says(err.message); }
  };
  box.append(el('div', { class: 'action-sheet mr-screens', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Put the map on a screen', onKeydown: (e) => { if (e.key === 'Tab') { tabRound(e, e.currentTarget, 'button, input'); e.stopPropagation(); } if (e.key === 'Escape') { e.stopPropagation(); close(); } } },
    el('h3', {}, 'Put the map on a screen'),
    !cast.canCast() ? fine('This needs the app\u2019s server. Start it with "python run.py".') : null,
    el('button', { type: 'button', class: 'act', onClick: open }, 'Open a second window'), fine('Drag it to the television or the projector, and press Full screen.'),
    window.PresentationRequest ? el('button', { type: 'button', class: 'act ghost', onClick: castIt }, 'Cast to a television') : null,
    status.open && lan ? el('button', { type: 'button', class: 'act ghost', onClick: link }, 'Get a link for another device') : null,
    fine(status.open && lan ? `Or open ${lan}/tv.html there and type the code of the table${status.code ? `: ${status.code}` : ''}.` : status.open ? 'Only this computer can reach the app now. For a television with a browser of its own, start the app again with "python run.py --lan".'
      : 'For a television with a browser of its own, open the table first, so that other devices get in.'),
    out, el('button', { type: 'button', class: 'act ghost', onClick: close }, 'Close')));
  (document.body).append(box);
  box.querySelector('button')?.focus();
}
