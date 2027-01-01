/**
 * The party, at a glance.
 *
 * The numbers a DM looks up constantly and currently cannot see at all: every
 * character's AC, passive Perception, passive Investigation, passive Insight,
 * saving throws, senses and speeds, side by side.
 *
 * Passive scores are the point. "Do they notice?" is asked several times a
 * session and answering it means opening each player's sheet in turn. One
 * table settles it.
 *
 * Everything comes from derive() - the same engine the player's own sheet and
 * the simulator use - so the DM's copy of a number can never disagree with the
 * player's.
 */

import { classNamed, el, getState, inTurn, inWords, keeping, sign, toast } from '../../core/store.js';
import { derive } from '../../core/derive.js';
import { countedWords } from '../../core/items.js';
import { ABILITIES, ABILITY_NAMES, SKILLS, fromCopper, slug, toCopper } from '../../core/rules2024.js';
import { title, toolFacts } from '../../core/feats.js';
import { DC_LADDER, chanceWords, groupChance } from '../../core/fight.js';
import {
  CHECK_TYPES, askWords, callLines, chanceOf, closeLine, heroCheck, isCheck, madeIt, newCall, readCalls, takeCheckRolls, tally, usualAbility,
} from '../../core/checks.js';
import { tiltWords } from '../../core/tilts.js';
import { DEGREE, degreeOf, isOn } from '../../core/tablerules.js';
import { standingAt } from '../../core/trackers.js';
import { changeRecord, db } from '../../core/db.js';
import { readHeroes } from '../../core/hand.js';
import { logAfter, logAll, logOf, query, subscribe as onLogged } from '../../core/events.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { isVeiled } from '../../core/veil.js';
import { aboutItem } from '../shop/describe.js';
import { smithy } from '../shop/magic.js';
import { callButtons, onCall, takeCall } from './callit.js';
import { HIDE_DC, endHiding, hideAs, hideOf } from './hidden.js';
import { classOf, crest } from '../../ui/classes.js';
import { keepFocus } from '../../ui/kit.js';

/**
 * The passive score of a skill, as derive() has it: the +5 of advantage and
 * the -5 of disadvantage are in it. Nothing is worked out a second time here,
 * because two routes to one number is how a DM's copy and a player's copy end
 * up disagreeing.
 */
export const passive = (d, skill) => d.skills?.[skill]?.passive ?? 10;

/** derive() reports senses as an object or not at all; normalise for display. */
function sensesList(d) {
  const s = d.senses;
  if (!s) return [];
  if (Array.isArray(s)) return s.map(String);
  return Object.entries(s)
    .filter(([, v]) => v)
    .map(([k, v]) => (typeof v === 'number' ? `${k} ${v}ft` : String(k)));
}

export function partyRow(character, sources, d = derive(character, sources)) {
  return {
    id: character.id,
    name: character.name || 'Unnamed',
    classes: (character.classes || [])
      .map((c) => `${classNamed(c.class)} ${c.level}`).join(' / ') || 'level 0',
    level: d.level,
    ac: d.ac,
    hp: d.hp,
    initiative: d.initiative,
    speed: d.speeds?.walk ?? 30,
    perception: passive(d, 'perception'),
    investigation: passive(d, 'investigation'),
    insight: passive(d, 'insight'),
    saves: Object.fromEntries(ABILITIES.map((a) => [a, d.saves[a].mod])),
    senses: sensesList(d),
    resistances: d.resistances || [],
    conditions: d.conditions || [],
    exhaustion: d.exhaustion || 0,
  };
}


const part = (hp) => (hp.max ? hp.current / hp.max : 1);

function heroCell(character, r) {
  const seat = session.colourOf(r.id);
  const look = classOf(character);
  const cell = el('th', {
    scope: 'row', class: 'party-who', dataset: seat ? { colour: seat } : {}, title: r.classes,
  }, el('span', { class: 'hero-tag', 'data-class': look }, look && crest(look, { size: 20 }), r.name));
  if (seat) cell.style.setProperty('--seat', seat);
  return cell;
}

/**
 * The party in one narrow table: who, how hurt, how hard to hit, and what
 * they notice. The rest is under it, for the moment somebody needs it.
 */
export function partyPanel(characters, sources, { packs = false, saves: open = true } = {}) {
  const panel = el('div', { class: 'panel rivets party' });
  panel.append(el('span', { class: 'lvl' }, 'The party'));

  if (!characters.length) {
    panel.append(el('div', { class: 'empty' },
      'No characters yet. Anything built in Build shows up here - including '
      + 'the players\' characters if you share a server.'));
    return panel;
  }

  const sheets = characters.map((c) => derive(c, sources));
  const rows = characters.map((c, i) => partyRow(c, sources, sheets[i]));
  const main = el('table', { class: 'party-now' });
  main.append(
    el('caption', { class: 'vh' }, `${rows.length} character${rows.length === 1 ? '' : 's'}`),
    el('tr', {}, el('td', { colspan: '3' }), el('th', { colspan: '3', scope: 'colgroup', class: 'party-passive',
      title: 'What you check without asking anyone to roll' }, 'Passive')),
    el('tr', {}, el('th', { scope: 'col' }, 'Hero'), el('th', { scope: 'col' }, 'HP'), el('th', { scope: 'col' }, 'AC'),
      ...[['Perc', 'Perception'], ['Inv', 'Investigation'], ['Ins', 'Insight']].map(([short, long]) =>
        el('th', { scope: 'col', title: `Passive ${long}` }, el('span', { class: 'vh' }, 'Pass. '), short))),
  );
  rows.forEach((r, i) => {
    const frac = part(r.hp);
    // The same words and the same edges as a row of the fight.
    const state = r.hp.current <= 0 ? 'down' : frac <= 0.5 ? 'bloodied' : frac < 1 ? 'hurt' : 'unhurt';
    const fill = el('span', { class: `hp-fill is-${state}` });
    fill.style.width = `${Math.max(0, Math.min(100, frac * 100))}%`;
    const said = [...r.conditions, r.exhaustion ? `exhaustion ${r.exhaustion}` : null].filter(Boolean);
    const stands = standingAt(getState().tableRules, r.id, getState().ruleCounts);
    const who = heroCell(characters[i], r);
    if (said.length) who.append(el('div', { class: 'party-said' }, said.join(', ')));
    // What they stand at may be a good thing, so it is not in the colour of harm.
    if (stands.length) who.append(el('div', { class: 'party-stands muted' }, stands.join(', ')));
    main.append(el('tr', {}, who,
      el('td', { class: 'party-hp' }, el('span', { class: `mono hp-${state}` }, `${r.hp.current}/${r.hp.max}`),
        el('span', { class: 'hp-track is-still', 'aria-hidden': 'true' }, fill)),
      el('td', { class: 'mono' }, String(r.ac)),
      el('td', { class: 'mono is-key' }, String(r.perception)),
      el('td', { class: 'mono' }, String(r.investigation)),
      el('td', { class: 'mono' }, String(r.insight))));
  });
  panel.append(main);
  const party = rows.map((r, i) => ({ id: r.id, name: r.name, d: sheets[i] }));
  // First under the numbers: what a hero carries is looked for here.
  if (packs) panel.append(packsRow(characters), passiveLine(party));

  // Looked up in a different moment ("everyone make a Dex save").
  const saves = el('table', { class: 'party-saves' });
  saves.append(el('tr', {}, el('th', { scope: 'col' }, 'Hero'),
    ...ABILITIES.map((a) => el('th', { scope: 'col', title: ABILITY_NAMES[a] }, ABILITY_NAMES[a].slice(0, 3)))));
  for (const r of rows) {
    saves.append(el('tr', {}, el('th', { scope: 'row' }, r.name),
      ...ABILITIES.map((a) => el('td', { class: 'mono' }, sign(r.saves[a])))));
  }
  panel.append(el('details', { class: 'desk-fold', open: open || null, 'data-keep': 'party:saves', 'data-opened': String(open) },
    el('summary', {}, 'Saving throws'), saves));
  if (packs) panel.append(checkFold(party, sources?.equipment), inspiredFold(characters));

  const about = el('dl', { class: 'party-about' });
  for (const r of rows) {
    about.append(el('dt', {}, r.name), el('dd', {}, [
      r.classes, `initiative ${sign(r.initiative)}`, `speed ${r.speed} ft`, ...r.senses,
      r.resistances.length ? `resists ${r.resistances.join(', ')}` : null,
    ].filter(Boolean).join(' · ')));
  }
  panel.append(el('details', { class: 'desk-fold', 'data-keep': 'party:about', 'data-opened': 'false' },
    el('summary', {}, 'Speed, senses and defences'), about));
  // For the DM's desk. The players' Party screen draws this panel too.
  if (packs) panel.append(packsFold(characters));
  return panel;
}

const oneByOne = inTurn();
/** Heroic Inspiration from the DM's hand. The hero is read as they are now: a phone may have moved first. */
async function inspire(id, give) {
  let moved = false;
  const next = await changeRecord('characters', { id }, (c) => {
    moved = Boolean(c.inspiration) !== give;
    return { ...c, inspiration: give };
  }, { sure: ['inspiration'], read: async () => {
    const now = await db.get('characters', id);
    if (!now) throw new Error('That hero is not here any more.');
    return now;
  } });
  if (moved) await logAfter(give ? 'inspiration_gained' : 'inspiration_spent', { by: 'dm' }, { characterId: id });
  await readHeroes();
  if (!moved) toast(give ? `${next.name} has it already, and can have only one` : `${next.name} has none any more`, 'warn');
}

/** Who has Heroic Inspiration, with a button for each to give it or take it back. */
function inspiredFold(heroes) {
  const fold = el('details', { class: 'desk-fold', 'data-keep': 'party:inspired', 'data-opened': 'false' });
  const draw = () => {
    const now = heroes.map((h) => heroOf(h.id) || h);
    const [have, lack] = [now.filter((h) => h.inspiration), now.filter((h) => !h.inspiration)];
    const name = (h) => h.name || 'Unnamed';
    fold.replaceChildren(el('summary', {}, `Heroic Inspiration: ${have.length ? inWords(have.map(name)) : 'nobody'}`),
      el('div', { class: 'btnrow' }, now.map((h) => el('button', { class: 'act ghost small', type: 'button', 'data-keep': `party:inspire:${h.id}`,
        onClick: () => press(h, !h.inspiration) }, h.inspiration ? `Take it back from ${name(h)}` : `Give it to ${name(h)}`))),
      ...(have.length && lack.length ? [el('p', { class: 'fine' }, 'A hero can have only one. Who would get a second can pass it on to a hero who has none.')] : []));
  };
  const press = async (h, give) => {
    try { await oneByOne(() => inspire(h.id, give), h.id); } catch (err) { toast(`Nothing changed for ${h.name || 'that hero'}. ${err.message}`, 'bad'); }
    if (fold.isConnected) keeping(fold, draw);
  };
  draw();
  return fold;
}

/**
 * What each hero carries, and what each thing does: the DM is asked "what does
 * my cloak do again?" as often as the player wonders. The books are read once,
 * and the fold draws itself again when they have come.
 */
let books = null;
/** Read when it is pressed: these numbers are asked for without a screen too. */
const openPack = (id) => import('./shared.js').then((m) => m.openPack(id));
/** The way into each pack, in sight: the fold at the foot only tells. */
const packsRow = (characters) => el('div', { class: 'party-open', role: 'group', 'aria-label': 'Open a pack' },
  el('span', {}, 'Open a pack, to give, take or change things:'),
  characters.map((c) => el('button', { type: 'button', class: 'act ghost small', 'data-keep': `party:pack:${c.id}`, 'aria-haspopup': 'dialog',
    'aria-label': `Open the pack of ${c.name || 'Unnamed'}`, onClick: () => openPack(c.id) }, c.name || 'Unnamed')));
function packsFold(characters) {
  const fold = el('details', { class: 'desk-fold', 'data-keep': 'party:packs', 'data-opened': 'false' },
    el('summary', {}, 'What they carry'));
  const fill = () => {
    fold.querySelector('.party-packs')?.remove();
    const body = el('div', { class: 'party-packs' });
    for (const c of characters) {
      const pack = (c.inventory || []).filter((i) => i?.name);
      const counts = countedWords(c);
      body.append(el('h4', {}, c.name || 'Unnamed', el('small', {}, ` ${fromCopper(toCopper(c.currency || {}))}`),
        ' ', el('button', { type: 'button', class: 'act ghost small', 'data-keep': `party:change:${c.id}`, 'aria-label': `Change what ${c.name || 'Unnamed'} carries`, onClick: () => openPack(c.id) }, 'Change')));
      if (!pack.length) { body.append(el('p', { class: 'muted' }, 'Nothing carried.')); continue; }
      body.append(el('ul', { class: 'party-pack' }, pack.map((it, n) => el('li', {},
        el('strong', {}, it.name), (it.qty || 1) > 1 ? ` ×${it.qty}` : '',
        [it.equipped ? 'in use' : null, it.attuned ? 'attuned' : null, counts[it.id], it.rarity, isVeiled(it) ? 'veiled' : null].filter(Boolean)
          .map((w) => el('small', {}, ` ${w}`)),
        aboutItem(`party-pack:${c.id}:${it.id || n}`, it, books, { after: callButtons })))));
    }
    fold.append(body);
  };
  fill();
  if (!books) smithy().then((b) => { books = b; if (fold.isConnected) fill(); }, () => {});
  return fold;
}

/** One more passive score, of whatever skill the DM asks about just now. */
const IN_THE_TABLE = ['perception', 'investigation', 'insight'];
let alsoPassive = 'stealth';
function passiveLine(party) {
  const said = el('span', { class: 'grow', 'aria-live': 'polite' });
  const fill = () => { said.textContent = party.map((h) => `${h.name} ${passive(h.d, alsoPassive)}`).join(', '); };
  const pick = el('select', { 'data-keep': 'party:passive', onChange: () => { alsoPassive = pick.value; fill(); } },
    Object.keys(SKILLS).filter((s) => !IN_THE_TABLE.includes(s)).map((s) => el('option', { value: s, selected: s === alsoPassive }, title(s))));
  fill();
  return el('div', { class: 'desk-row' }, el('label', {}, 'Passive: ', pick), said);
}

/* ------------------------------------------------------------------ */
/* a check                                                             */
/* ------------------------------------------------------------------ */

// Worked out in core/checks.js, with what the phones do. Asked for here by the tests.
export { heroCheck, isCheck, takeCheckRolls };

// What this tab keeps of a check, until the tab is closed: whether the DC is
// told, and the DC of the call that is out. A DC the DM keeps is in no roll, no
// record, no address and no request: it is here and on this screen, no more.
const KEPT = 'toonanvil.kept';
const keptRead = () => { try { return JSON.parse(sessionStorage.getItem(KEPT)) || {}; } catch { return {}; } };
const keptWrite = (patch) => { try { sessionStorage.setItem(KEPT, JSON.stringify({ ...keptRead(), ...patch })); } catch { /* a tab that keeps nothing */ } };

// The check the DM is thinking of.
const check = { skill: 'perception', tool: null, ability: '', save: null, dc: '15', out: new Set(), open: false, curve: false,
  said: keptRead().tell === true, group: true };
// The check that was asked: { mark, seen, got: Map(hero -> { total, note }) } for
// the rolls of the log. Asked of the phones it has as well { call, said, dc,
// group, asked: [hero], calls: Map(hero -> what readCalls() says), gone: Set }.
let watch = null;
let pressed = null;     // { key, call }: the call's name, kept until its lines are through
let looked = null;      // the table whose open calls were read
let asking = false;     // the press is on its way
let atDesk = [];        // the heroes as the desk last drew them
let gear = null;
let shown = null;       // the fold on the screen, and how to bring it up to date
let stops = [];
let charts = null;

const dcNow = () => (/^\s*\d{1,2}\s*$/.test(check.dc) && Number(check.dc) > 0 ? Number(check.dc) : null);
/** The DC totals are weighed against: the one that was told, or the one the DM holds. */
const dcOf = (w) => (w?.said ? w.dc : dcNow());
/** This server takes the lines of a check, and a table is open: the phones can be asked. */
const phones = () => session.isOpen() && session.current()?.checks === true;
const played = (id) => (session.current()?.profiles || []).some((p) => p.role !== 'dm' && (p.characterIds || []).includes(id));
const heroOf = (id) => (getState().characters || []).find((c) => c.id === id) || null;

const goneFrom = (w, id) => w.gone.has(id) || (w.calls.get(id)?.call === w.call && w.calls.get(id).closed);
const inIt = () => (watch?.call ? atDesk.filter((h) => watch.asked.includes(h.id) && !goneFrom(watch, h.id)) : atDesk.filter((h) => !check.out.has(h.id)));
const checkNames = (id) => { const h = atDesk.find((x) => x.id === id); return h && heroCheck(h.d, check, gear)?.names; };

/** What the phones say of this call. 'rows' when somebody left it, true when a total moved. */
function takeCalls(w, lines) {
  const was = JSON.stringify([...w.calls]);
  const out = w.asked.filter((id) => goneFrom(w, id)).length;
  const now = readCalls(lines, { heroes: w.asked, since: session.current()?.createdAt || null });
  w.calls = new Map(now.map((c) => [c.hero, c]));
  // Out of it for good: asked something else later, they do not come back into this one.
  for (const c of now) if (c.call === w.call && c.closed) w.gone.add(c.hero);
  if (w.asked.filter((id) => goneFrom(w, id)).length !== out) return 'rows';
  return JSON.stringify([...w.calls]) !== was;
}

async function hear() {
  const mine = watch;
  if (!mine) return;
  const [events, lines] = await Promise.all([query({ type: 'roll', limit: 200 }).catch(() => null),
    mine.call ? logOf(CHECK_TYPES).catch(() => null) : null]);
  // Not read: the next roll reads it as well.
  if (watch !== mine) return;
  const rolled = Boolean(events) && takeCheckRolls(mine, events, checkNames);
  const said = lines ? takeCalls(mine, lines) : false;
  if (said === 'rows') shown?.paint();
  else if (rolled || said) shown?.fresh();
}

// The players' rolls and answers, and what is written in this very window. A
// line of a check is one that not everybody may read, and the stream knows no
// seat: there it is told as `pages` with no name, as every hidden page is.
function listen() {
  stops.forEach((stop) => stop());
  stops = [live.subscribe(['events', 'pages'], (news) => { if (news.gap || news.changes.some((c) => c.kind === 'events' || !c.id)) hear(); }),
    onLogged((ev) => { if (ev.type === 'roll' || CHECK_TYPES.includes(ev.type)) hear(); })];
}

const lastRoll = async () => (await query({ type: 'roll', limit: 1 })).slice(-1)[0]?.id ?? null;

async function startWatch() {
  if (asking || watch) return;
  asking = true;
  try {
    watch = { mark: await lastRoll(), seen: new Set(), got: new Map(), call: null, group: true };
    listen();
  } catch (err) { toast(`Not watching yet. ${err.message}`, 'bad'); }
  asking = false;
  shown?.paint();
  // One that fell between the last roll that was read and the first that is heard.
  if (watch) hear();
}

/** One call to the phones of everybody who tries. The DC goes with it only when it is told. */
async function askPhones() {
  if (asking || watch) return;
  const dc = dcNow();
  if (check.said && !dc) { toast('Type the DC first, or do not tell it.', 'warn'); return; }
  const asked = inIt().filter((h) => heroCheck(h.d, check, gear)).map((h) => h.id);
  if (!asked.length) return;
  const ask = { skill: check.skill, tool: check.tool, ability: check.ability, save: check.save };
  const group = check.group && asked.length > 1;
  // The same press again, after a reply that was lost, sends the same lines: the
  // server leaves out what it has. Anything changed is another call.
  const key = JSON.stringify([ask, asked, check.said, check.said ? dc : null, group]);
  if (pressed?.key !== key) pressed = { key, call: newCall() };
  const { call } = pressed;
  asking = true;
  try {
    const mark = await lastRoll();
    await logAll(callLines(call, ask, asked, { dc, said: check.said, group }));
    pressed = null;
    watch = { mark, seen: new Set(), got: new Map(), call, said: check.said, dc: check.said ? dc : null, group, asked, calls: new Map(), gone: new Set() };
    keptWrite({ call, dc: check.dc, group });
    listen();
  } catch (err) { toast(`Nobody was asked. ${err.message}`, 'bad'); }
  asking = false;
  shown?.paint();
  if (watch) hear();
}

function stopWatch() {
  stops.forEach((stop) => stop());
  stops = [];
  watch = null;
  shown?.paint();
}

/** The check is over, for everybody still in it. If the phones cannot be told, the next call takes its place. */
async function finishCheck() {
  const mine = watch;
  if (!mine?.call) { stopWatch(); return; }
  if (asking) return;
  asking = true;
  const still = mine.asked.filter((id) => !goneFrom(mine, id) && (mine.calls.get(id)?.call ?? mine.call) === mine.call);
  try {
    if (still.length) await logAll(still.map((id) => closeLine(mine.call, id)));
  } catch (err) { toast(`The phones were not told that it is over. ${err.message}`, 'warn'); }
  asking = false;
  keptWrite({ call: null, dc: null, group: null });
  if (watch === mine) stopWatch();
}

/**
 * The DM left with a check out, or loaded the page again: it is taken up
 * where it was. Once for each table. The DC of a kept one is in this tab or
 * nowhere.
 */
function takeUp() {
  const at = session.current()?.createdAt || '';
  if (!phones() || watch || asking || looked === at) return;
  looked = at;
  (async () => {
    const lines = await logOf(CHECK_TYPES);
    const open = readCalls(lines, { since: at || null }).filter((c) => !c.closed);
    const names = new Set(open.map((c) => c.call));
    const last = [...lines].reverse().find((e) => e.type === 'check_called' && names.has(e.payload?.call));
    if (!last || watch || asking) return;
    const mine = open.filter((c) => c.call === last.payload.call);
    const [{ call, ask, said, dc, group }] = mine;
    const mark = await lastRoll();
    if (watch || asking) return;
    const kept = keptRead();
    Object.assign(check, ask, { dc: said ? String(dc) : kept.call === call && kept.dc ? String(kept.dc) : '', open: true });
    watch = { mark, seen: new Set(), got: new Map(), call, said, dc, group, asked: mine.map((c) => c.hero),
      calls: new Map(mine.map((c) => [c.hero, c])), gone: new Set(), again: true };
    listen();
    shown?.paint();
  })().catch(() => { looked = null; });
}

/** A check out of a book ("Call it"): into the fold, and asked of nobody. */
function fillFrom(called) {
  if (!called || watch) return false;
  Object.assign(check, called.ask, { open: true, out: new Set() });
  if (called.dc) check.dc = String(called.dc);
  return true;
}

let toBring = false;             // filled as a screen opened, and not shown yet
/** Open the fold and bring it into view, with whatever folds it away. */
function bringUp(fold) {
  document.dispatchEvent(new Event('side-wanted'));        // on the Screen the side may be folded (columns.js)
  for (let at = fold; at; at = at.parentElement?.closest('details')) at.open = true;
  // Under the bar that stays at the top is not in view. A fold taller than the
  // screen is shown from its heading, so the DM reads what was filled in.
  const bar = document.querySelector('.chrome')?.getBoundingClientRect().bottom || 0;
  fold.style.scrollMarginTop = `${Math.ceil(bar) + 8}px`;
  fold.scrollIntoView({ block: fold.getBoundingClientRect().height > window.innerHeight - bar - 8 ? 'start' : 'nearest' });
  fold.querySelector('summary').focus({ preventScroll: true });
}

onCall(() => {
  if (watch || asking) return false;
  if (shown?.fold.isConnected && fillFrom(takeCall())) { shown.paint(); bringUp(shown.fold); }
  return true;
});

/** "55% about even": the figure, and what it means. */
const chanceSaid = (p) => { const { figure, words } = chanceWords(p); return [el('strong', { class: 'mono' }, figure), el('small', {}, ` ${words}`)]; };

/** The DC, by typing. In both halves of the fold, because the DM may think again. */
const dcField = (then) => el('label', {}, 'DC', el('input', { type: 'text', inputmode: 'numeric', maxlength: '2', autocomplete: 'off', class: 'is-short',
  value: check.dc, 'aria-label': 'DC of the check', 'data-keep': 'party:check:dc',
  onInput: (e) => { check.dc = e.target.value; e.target.defaultValue = check.dc; then(); } }));

/** The words under a name: what is in the number, and what is not. */
const besideName = ({ own, lacks }) => [lacks && 'not proficient with the tool, so no bonus from it', ...tiltWords(own.tilt),
  ...(own.dice || []).map((x) => `${x.less ? '-' : '+'}${x.dice} ${x.from}`), own.floor && `${own.floor.from}: at least ${own.floor.at} on the die`,
  own.unsaid && `not counted: ${inWords(own.unsaid)}`,
  own.skill && !check.ability && own.ability !== usualAbility(check, gear) && `with ${ABILITY_NAMES[own.ability]}`].filter(Boolean).join(', ');

/** The part that follows the DC: each hero, the group, and the ladder. */
function oddsPart(setDc) {
  const box = el('div', { class: 'call-picks' });
  const paint = () => {
    const dc = dcNow();
    const here = inIt().map((h) => ({ ...h, at: heroCheck(h.d, check, gear, dc, getState().tableRules) }));
    const able = here.filter((h) => h.at);
    if (!able.length) {
      box.replaceChildren(el('p', { class: 'fine' }, here.length ? 'Choose an ability: no book says which one this tool uses.' : 'Nobody tries it.'));
      return;
    }
    const table = el('table', { class: 'party-saves' }, el('caption', { class: 'vh' }, `${askWords(check, gear)}${dc ? `, DC ${dc}` : ''}`),
      el('tr', {}, ['Hero', 'Bonus', 'Chance'].map((w) => el('th', { scope: 'col' }, w))),
      able.map((h) => {
        const beside = besideName(h.at);
        return el('tr', { 'data-hero': h.id }, el('th', { scope: 'row' }, h.name, beside ? el('div', { class: 'muted fine' }, beside) : null),
          el('td', { class: 'mono' }, sign(h.at.own.mod)),
          el('td', {}, h.at.own.fails ? 'fails by the rules' : dc ? chanceSaid(chanceOf(h.at, dc)) : 'no DC'));
      }));
    const parts = [table];
    // With time enough there is no roll: a 10 or a 20 counts.
    if (!check.save && isOn(getState().tableRules, 'take-ten')) {
      parts.push(el('ul', { class: 'fine take-ten', 'aria-label': 'With time enough' }, able.filter((h) => !h.at.own.fails).map((h) => {
        const [ten, twenty] = [10, 20].map((n) => n + h.at.own.mod);
        const enough = (n) => (dc ? (n >= dc ? ', enough' : ', not enough') : '');
        return el('li', { 'data-take': h.id }, `${h.name} takes 10 for ${ten}${enough(ten)}. Takes 20 for ${twenty}${enough(twenty)}.`);
      })));
    }
    if (!dc) parts.push(el('p', { class: 'fine' }, 'Type a DC from 1 to 99, or choose one below.'));
    else if (able.length > 1) {
      parts.push(el('p', { 'data-group': '' }, `At least half pass (${Math.ceil(able.length / 2)} of ${able.length}): `,
        chanceSaid(groupChance(able.map((h) => chanceOf(h.at, dc))))));
    }
    parts.push(el('div', { class: 'btnrow call-who', role: 'group', 'aria-label': 'How hard it is' }, DC_LADDER.map((step) => {
      const ps = able.map((h) => chanceOf(heroCheck(h.d, check, gear, step.dc, getState().tableRules), step.dc));
      const [best, worst] = [Math.max(...ps), Math.min(...ps)].map((p) => chanceWords(p).figure);
      return el('button', { class: 'act ghost small', type: 'button', 'aria-pressed': String(step.dc === dc), onClick: () => setDc(step.dc) },
        `${step.words}, DC ${step.dc}`, el('small', {}, best === worst ? ` ${best}` : ` best ${best}, worst ${worst}`));
    })));
    box.replaceChildren(...parts);
  };
  paint();
  return { box, paint: () => keeping(box, paint) };
}

/** Every hero's chance at every DC. A sum that is not sure is drawn a hair off the edge. */
const drawnAt = (p) => (p <= 0 ? 0 : p >= 1 ? 100 : Math.max(1, Math.min(99, Math.round(p * 100))));
function curveFold() {
  const fold = el('details', { class: 'desk-fold', open: check.curve, 'data-keep': 'party:check:curve', 'data-opened': String(check.curve) },
    el('summary', {}, 'The curve'));
  const fill = () => {
    fold.querySelector('figure')?.remove();
    const dcs = Array.from({ length: 26 }, (_, i) => i + 5);
    // Two who have the same chances are one line: the second would hide the first.
    const curves = new Map();
    for (const h of inIt()) {
      if (!heroCheck(h.d, check, gear)) continue;
      const points = dcs.map((dc) => ({ x: dc, y: drawnAt(chanceOf(heroCheck(h.d, check, gear, dc, getState().tableRules), dc)) }));
      const key = points.map((p) => p.y).join();
      curves.set(key, { points, who: [...(curves.get(key)?.who || []), h] });
    }
    fold.append(charts.lines({ id: 'party-check-curve', title: `${askWords(check, gear)}: the chance at each DC`,
      xLabel: 'DC', unit: '%', yMin: 0, yMax: 100, empty: 'Nobody tries it.',
      series: [...curves.values()].map(({ who, points }) => ({ label: inWords(who.map((h) => h.name)), colour: session.colourOf(who[0].id), points })) }));
  };
  if (check.curve && charts) fill();
  fold.addEventListener('toggle', () => {
    check.curve = fold.open;
    if (!fold.open || fold.querySelector('figure')) return;
    // Read for the first who opens it: a player's Party screen draws none.
    import('../../ui/charts/index.js').then((m) => { charts = m; if (fold.isConnected && !fold.querySelector('figure')) fill(); },
      () => toast('The chart did not load. Close the fold and open it again.', 'bad'));
  });
  return fold;
}

/** Before it is asked: which check, how hard, and who tries. */
function weighPart(paint) {
  const held = [...new Map(atDesk.flatMap((h) => h.d.tools || []).map((t) => [slug(t.name), t.name])).values()].sort();
  // One out of a book, that nobody here is proficient with, may be tried all the same.
  const known = check.tool && !held.some((t) => slug(t) === slug(check.tool)) ? toolFacts(check.tool, gear)?.name : null;
  // The last hero with it may have left. Skills are always there.
  if (check.tool && !known && !held.some((t) => slug(t) === slug(check.tool))) Object.assign(check, { tool: null, skill: check.skill || 'perception', ability: '' });
  else if (known) check.tool = known;
  const option = (value, words, on) => el('option', { value, selected: on }, words);
  const what = el('select', { 'data-keep': 'party:check:what', onChange: () => {
    const [kind, name] = [what.value.slice(0, 1), what.value.slice(2)];
    Object.assign(check, { skill: kind === 's' ? name : null, tool: kind === 't' ? name : null, save: kind === 'v' ? name : null, ability: '' });
    paint();
  } }, el('optgroup', { label: 'Skills' }, Object.keys(SKILLS).map((s) => option(`s:${s}`, title(s), !check.save && !check.tool && check.skill === s))),
  held.length ? el('optgroup', { label: 'Tools somebody is proficient with' }, held.map((t) => option(`t:${t}`, t, !check.save && check.tool === t))) : null,
  known ? el('optgroup', { label: 'A tool nobody here is proficient with' }, option(`t:${known}`, known, !check.save)) : null,
  el('optgroup', { label: 'Saving throws' }, ABILITIES.map((a) => option(`v:${a}`, `${ABILITY_NAMES[a]} save`, check.save === a))));
  const withSkill = check.tool && !check.save ? el('select', { 'data-keep': 'party:check:skill', onChange: () => { check.skill = withSkill.value || null; paint(); } },
    option('', 'No skill', !check.skill), Object.keys(SKILLS).map((s) => option(s, title(s), check.skill === s))) : null;
  const usual = usualAbility(check, gear);
  const ability = check.save ? null : el('select', { 'data-keep': 'party:check:ability', onChange: () => { check.ability = ability.value; paint(); } },
    option('', usual ? `${ABILITY_NAMES[usual]}, as usual` : 'Choose one', !check.ability),
    ABILITIES.filter((a) => a !== usual).map((a) => option(a, ABILITY_NAMES[a], check.ability === a)));

  const setDc = (dc) => {
    check.dc = String(dc);
    const field = typed.querySelector('input');
    field.value = check.dc;
    field.defaultValue = check.dc;
    odds.paint();
  };
  const odds = oddsPart(setDc);
  const typed = dcField(() => odds.paint());
  const who = atDesk.length < 2 ? null : el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Who tries' }, atDesk.map((h) => {
    const on = !check.out.has(h.id);
    return el('button', { class: 'act ghost small', type: 'button', 'aria-pressed': String(on), 'aria-label': `${h.name} tries`, style: 'min-width:44px',
      onClick: () => { if (on) check.out.add(h.id); else check.out.delete(h.id); paint(); } }, h.name);
  }));
  // What the book does with the tool, each with its DC.
  const tasks = check.tool && !check.save ? toolFacts(check.tool, gear)?.tasks || [] : [];
  const fromBook = tasks.length ? el('div', { class: 'btnrow call-who', role: 'group', 'aria-label': 'What the book does with it' },
    el('span', { class: 'fine' }, 'What the book does with it:'),
    tasks.map((t) => el('button', { class: 'act ghost small', type: 'button', onClick: () => setDc(t.dc) }, `${t.what}, DC ${t.dc}`))) : null;
  // To hide at all takes 15. The total is then what it takes to find them.
  const hide = !check.save && check.skill === 'stealth' ? [el('div', { class: 'btnrow call-who' },
    el('button', { class: 'act ghost small', type: 'button', onClick: () => setDc(HIDE_DC) }, `Hide: DC ${HIDE_DC}`)),
  el('p', { class: 'fine' }, "Only while Heavily Obscured or behind Three-Quarters or Total Cover, and out of every enemy's sight.")] : [];
  const able = inIt().filter((h) => heroCheck(h.d, check, gear)).length;
  // The box keeps its own width and the words stay on one line (dm.css, .call-tick).
  const tick = (key, words, on, set) => el('label', { class: 'call-tick' },
    el('input', { type: 'checkbox', checked: on, 'data-keep': key, onChange: (e) => set(e.target.checked) }), words);
  const toPhones = phones();
  const parts = [el('div', { class: 'call-line' }, el('label', {}, 'Skill, tool or save', what),
    withSkill && el('label', {}, 'With a skill', withSkill), ability && el('label', {}, 'Ability', ability), typed),
  fromBook, ...hide,
  who && el('p', { class: 'fine' }, 'Who tries'), who, odds.box,
  toPhones ? el('div', { class: 'btnrow call-who' },
    tick('party:check:said', 'Tell them the DC', check.said, (on) => { check.said = on; keptWrite({ tell: on }); }),
    atDesk.length > 1 ? tick('party:check:group', 'As a group', check.group, (on) => { check.group = on; }) : null) : null,
  el('div', { class: 'btnrow call-who' },
    toPhones ? el('button', { class: 'act small', type: 'button', disabled: !able, onClick: askPhones }, 'Ask their phones') : null,
    el('button', { class: toPhones ? 'act ghost small' : 'act small', type: 'button', disabled: !inIt().length, onClick: startWatch }, 'Watch for it')),
  toPhones ? el('p', { class: 'fine' }, 'A DC you do not tell stays on this screen. Asked aloud instead, watch for it: each roll of theirs is weighed here.')
    : el('p', { class: 'fine' }, 'Ask for the roll aloud, then watch. Each total is weighed here, and no player is sent the DC.'),
  curveFold()];
  return { parts, fresh: () => {} };
}

/**
 * What stands behind a total: "was 12, with Tactical Mind", "typed by you". A
 * phone whose second try came off again says "nothing added after all"
 * (modes/sheet/extras.js), which reads without a "with".
 */
const answerNote = (a) => [a.first !== a.total && `was ${a.first}`, a.with && (/^nothing /.test(a.with) ? a.with : `with ${a.with}`),
  a.by === 'dm' && 'typed by you'].filter(Boolean).join(', ');

/** What this hero's total is: the answer of the call, or else their roll in the log. */
function heardOf(mine, h) {
  const sent = Boolean(mine.call);
  const one = sent ? mine.calls.get(h.id) : null;
  if (one && one.call !== mine.call) return { other: true };
  if (one?.answer) return { total: one.answer.total, nat: one.answer.nat, note: answerNote(one.answer) };
  const rolled = mine.got.get(h.id) || null;
  if (!sent || !rolled) return rolled;
  // The phones were asked, and this is a roll of the log and no answer. The
  // server lets nobody roll for another player's hero, but a hero nobody
  // plays is anybody's to write a roll for: that one is typed in by the DM.
  // For the others it is said where the total is from.
  return played(h.id) ? { total: rolled.total, nat: rolled.nat, note: [rolled.note, 'rolled on their sheet'].filter(Boolean).join(', ') } : null;
}

/* ---- the same check, for a tab that asks with one press (screen-out.js) ---- */

const ears = new Set();
/** Hear whenever a check is asked, answered or over. Gives back how to stop hearing. */
export function onAnswers(fn) { ears.add(fn); return () => ears.delete(fn); }
const tell = () => { for (const fn of ears) { try { fn(); } catch { /* a tab that is gone */ } } };
/** Can the phones be asked, or does the DM type the totals? */
export const canAskPhones = () => phones();
export const checkIsOut = () => Boolean(watch || asking);

/**
 * Ask this check now on the phones, of everybody or of `only` these heroes.
 * False when it could not: no table, another check is out, or the party's
 * panel is not on this screen.
 */
export async function askNow(ask, dc, only = null) {
  if (watch || asking) { toast('Finish the check that is on first.', 'warn'); return false; }
  if (!shown || !atDesk.length || !phones()) return false;
  // One press never tells the DC: whoever wants it told ticks that in the fold and asks from there.
  const was = { out: check.out, said: check.said };
  Object.assign(check, { skill: ask.save ? null : ask.skill || null, tool: ask.save ? null : ask.tool || null, ability: ask.save ? '' : ask.ability || '', save: ask.save || null,
    open: true, said: false, out: new Set(only ? atDesk.filter((h) => !only.includes(h.id)).map((h) => h.id) : []) });
  check.dc = Number.isInteger(dc) ? String(dc) : '';
  await askPhones();
  // Whom the DM took out by hand, and what they chose about the DC, is theirs for the next check of the fold.
  Object.assign(check, was);
  if (watch) shown?.paint();
  tell();
  return Boolean(watch);
}

/** No table: watch the rolls made on this computer for the check that "Call it" put into the fold. Nothing is sent. */
export async function watchNow(only = null) {
  if (watch || asking || !shown) return false;
  check.out = new Set(only ? atDesk.filter((h) => !only.includes(h.id)).map((h) => h.id) : []);
  await startWatch();
  tell();
  return Boolean(watch);
}

/** The check that is out, to show anywhere: who rolled what, and whether that is enough. Null with none. */
export function answersNow() {
  const mine = watch;
  if (!mine) return null;
  const dc = dcOf(mine);
  const sent = Boolean(mine.call);
  const rows = inIt().map((h) => {
    const got = heardOf(mine, h);
    const has = Boolean(got) && !got.other;
    const own = has && dc ? heroCheck(h.d, check, gear, dc, getState().tableRules)?.own : null;
    return { id: h.id, name: h.name, total: has ? got.total : null, pass: has && dc ? madeIt(own, got, dc) : null,
      note: has ? got.note || '' : got?.other ? 'asked something else since' : sent && !played(h.id) ? 'nobody plays them here' : 'still to roll' };
  });
  const t = tally(rows.map((r) => r.pass));
  return { words: askWords(check, gear), ask: { skill: check.skill, tool: check.tool, ability: check.ability, save: check.save }, dc, told: Boolean(mine.said), sent, rows,
    made: t.made, asked: t.asked, group: mine.group && dc && rows.length > 1 ? t.group : null };
}
/** Over, for everybody still in it. */
export const finishNow = () => finishCheck();
/** The fold "A check" itself, where a total is typed and somebody is taken out. */
export const showCheck = () => { if (shown?.fold.isConnected) { check.open = true; shown.paint(); bringUp(shown.fold); } };

/** After it is asked: who rolled what, and whether that is enough. */
function watchPart(paint) {
  const mine = watch;
  const sent = Boolean(mine.call);
  const stealth = !check.save && check.skill === 'stealth';
  const rows = inIt().map((h) => {
    const said = el('span', { class: 'call-said' });
    const hides = el('span', { class: 'btnrow', 'data-hide': '' });
    const line = el('li', { 'data-hero': h.id });
    const field = el('input', { type: 'text', inputmode: 'numeric', maxlength: '3', autocomplete: 'off', class: 'is-short', placeholder: 'Total',
      'aria-label': `Total ${h.name} rolled with real dice`, 'data-keep': `party:check:total:${h.id}`,
      onKeydown: (e) => { if (e.key === 'Enter') { e.preventDefault(); count(); } } });
    const count = async () => {
      const n = field.value.trim();
      if (!/^-?\d+$/.test(n)) { toast('Type the total as a number', 'warn'); field.focus(); return; }
      if (!sent) {
        field.value = '';
        mine.got.set(h.id, { total: Number(n), note: 'typed by you' });
        fresh();
        return;
      }
      if (Number(n) < -20 || Number(n) > 99) { toast('A total is from -20 to 99', 'warn'); field.focus(); return; }
      // Written down, so that their phone stops asking for it.
      try {
        await logAll([['check_answered', { call: mine.call, throw: null, n: 0, total: Number(n), nat: null, by: 'dm', with: null },
          { id: `ans-${newCall().slice(4)}`, characterId: h.id }]]);
        if (field.value.trim() === n) field.value = '';
      } catch (err) { toast(`Not counted. ${err.message}`, 'bad'); }
    };
    const takeOut = async () => {
      if (!sent) { check.out.add(h.id); paint(); return; }
      // Their newest call is another desk's: only this list lets go of them.
      if (gotOf(h)?.other) { mine.gone.add(h.id); paint(); return; }
      try {
        await logAll([closeLine(mine.call, h.id)]);
      } catch (err) { toast(`${h.name} is still asked. ${err.message}`, 'bad'); return; }
      mine.gone.add(h.id);
      if (watch === mine) paint();
    };
    const counts = el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Count the total typed for ${h.name}`, onClick: () => count() }, 'Count it');
    line.append(el('strong', {}, h.name), said, hides, el('span', { class: 'btnrow' }, field, counts,
      el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Take ${h.name} out of the check`, onClick: takeOut }, 'Take out')));
    return { h, line, said, hides, typing: [field, counts] };
  });
  const gotOf = (h) => heardOf(mine, h);
  /** A Stealth total of 15 or more may be kept as what it takes to find them. Never by itself. */
  const hideButtons = (h, got) => {
    if (!stealth || !got || got.other) return [];
    const hero = heroOf(h.id);
    const now = hero && hideOf(hero);
    // One key for whichever of them stands here, so the focus goes from one to
    // the next. When none is left it waits on the heading of the check (ui/kit.js).
    const button = (words, go) => el('button', { class: 'act ghost small', type: 'button', 'aria-label': `${h.name}: ${words}`,
      'data-keep': `party:check:hide:${h.id}`, onClick: () => keepFocus(go) }, words);
    if (got.total < HIDE_DC) return now ? [button(`Under ${HIDE_DC}: they are not hidden`, () => endHiding(hero))] : [];
    if (got.total > 99 || !hero) return [];
    if (now?.dc === got.total) return [el('small', {}, `hidden, DC ${now.dc} to find`)];
    return [button(now ? `Keep ${got.total}` : `They are hidden, with ${got.total}`, () => hideAs(hero, got.total))];
  };
  const count = el('p', { role: 'status', 'data-tally': '' });
  // Words are changed where they stand, so that a roll coming in takes nothing
  // from the field the DM is typing in.
  const fresh = () => {
    const dc = dcOf(mine);
    const marks = [];
    for (const { h, line, said, hides, typing } of rows) {
      const got = gotOf(h);
      const has = got && !got.other;
      // Asked something else since: a total for this check would be refused.
      for (const node of typing) node.hidden = Boolean(got?.other);
      const own = has && dc ? heroCheck(h.d, check, gear, dc, getState().tableRules)?.own : null;
      const pass = has && dc ? madeIt(own, got, dc) : null;
      const degree = pass === null || check.save ? null : DEGREE[degreeOf(getState().tableRules, pass, got, dc, own?.naturals)];
      marks.push(pass);
      line.className = `call-one ${pass ? 'is-made' : pass === false ? 'is-failed' : 'is-waiting'}`;
      // "13, was 7, with Tactical Mind" where no DC says more: the number never runs into the words.
      said.replaceChildren(...(has ? [el('strong', { class: 'mono' }, String(got.total)), `${pass === null ? '' : pass ? ' passed' : ' failed'}${degree ? ` ${degree}` : ''}${got.note ? `, ${got.note}` : ''}`]
        : [got?.other ? 'asked for something else since' : sent && !played(h.id) ? `nobody plays ${h.name} here: type the total`
          : `still to roll ${checkNames(h.id)?.[0].label || ''}`]));
      hides.replaceChildren(...hideButtons(h, got));
    }
    const t = tally(marks);
    count.textContent = !dc ? (mine.again && !mine.said ? 'The DC was kept on another screen. Type it here to see who passed.' : 'With no DC only the totals are shown.')
      : rows.length < 2 ? '' : `${t.made} of ${t.asked} passed.${!mine.group ? '' : t.group === 'passes' ? ' At least half: the group passes.'
        : t.group === 'fails' ? ' Fewer than half: the group fails.' : ` At least half is ${t.need}, and ${t.left} still to roll.`}`;
  };
  const back = sent ? [] : atDesk.filter((h) => check.out.has(h.id));
  const parts = [el('h4', {}, `Watching for ${askWords(check, gear)}`),
    // A DC that was told is told: the phones weigh their totals against it.
    el('div', { class: 'call-line' }, mine.said ? el('p', {}, `DC ${mine.dc}, told to the players`)
      : dcField(() => { if (sent) keptWrite({ call: mine.call, dc: check.dc }); fresh(); })),
    rows.length ? el('ul', { class: 'call-list' }, rows.map((r) => r.line)) : el('p', { class: 'fine' }, 'Nobody is left in it.'), count,
    back.length ? el('div', { class: 'btnrow' }, back.map((h) => el('button', { class: 'act ghost small', type: 'button',
      onClick: () => { check.out.delete(h.id); paint(); } }, `Put ${h.name} back`))) : null,
    el('div', { class: 'btnrow' }, sent ? el('button', { class: 'act small', type: 'button', onClick: finishCheck }, 'Finish the check')
      : el('button', { class: 'act small', type: 'button', onClick: stopWatch }, 'Stop watching')),
    sent ? el('p', { class: 'fine' }, 'Who is taken out is asked no more. To ask somebody again, finish this check and ask anew.') : null];
  fresh();
  return { parts, fresh };
}

/**
 * A check, weighed before it is asked and scored after. The fold draws itself
 * again, and the Stage around it stays as it is.
 */
function checkFold(party, equipment) {
  atDesk = party;
  gear = equipment;
  const came = fillFrom(takeCall());
  const fold = el('details', { class: 'desk-fold', open: check.open, 'data-keep': 'party:check', 'data-opened': String(check.open) });
  fold.addEventListener('toggle', () => { check.open = fold.open; });
  const mine = { fold, fresh: () => {}, paint: () => {
    const inside = fold.contains(document.activeElement);
    fold.open = check.open || fold.open;
    keeping(fold, draw);
    // The button that was pressed may be gone with its half of the fold.
    if (inside && !fold.contains(document.activeElement)) fold.querySelector('summary').focus({ preventScroll: true });
    tell();
  } };
  const draw = () => {
    const { parts, fresh } = (watch ? watchPart : weighPart)(mine.paint);
    mine.fresh = () => { fresh(); tell(); };
    fold.replaceChildren(el('summary', {}, watch ? `A check: watching for ${askWords(check, gear)}` : 'A check'),
      el('div', { class: watch ? 'call' : '' }, parts));
  };
  draw();
  shown = mine;
  takeUp();
  // Called from a book on another screen: the fold is opened and shown once it is on this one.
  // A screen that opens may draw twice in one breath: the fold that stayed is the one to show.
  if (came) toBring = true;
  if (toBring) requestAnimationFrame(() => { if (toBring && fold.isConnected) { toBring = false; bringUp(fold); } });
  return fold;
}
