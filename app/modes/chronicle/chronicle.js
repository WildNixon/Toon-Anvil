/**
 * Chronicle mode - the log, and the export that goes to your DM.
 *
 * It opens with what the night came to, under one row of filters: whose
 * story, and which nights. The charts are drawn by the same code as the DM's,
 * from the events this seat may read.
 *
 * This is a VIEW over the event stream, not a separate diary. Everything here
 * was written by the other modes as it happened.
 *
 * The export's value is the open-threads section: because promises, secrets
 * and introductions are typed events with a thread key, we can compute what
 * was opened and never closed. That is the difference between handing a DM a
 * transcript and handing them a list of hooks.
 */

import { namesOf } from '../../core/words.js';
import { classNamed, getState, el, keeping, md, toast } from '../../core/store.js';
import { quote, saveRecord } from '../../core/export.js';
import {
  openThreads, summarise, bySession, newestLines, wholeLog, isAside, EVENT_TYPES, CATEGORIES, log,
} from '../../core/events.js';
import { fromCopper } from '../../core/rules2024.js';
import { deedArt, deedBadge, scene } from '../../ui/art.js';
import { awardedDeeds, dateInWords, countInWords } from '../../core/deeds.js';
import { activeCampaign } from '../../core/campaign.js';
import { inRange, nightsOf } from '../../core/chartdata.js';
import { classOf, crest, heroTag } from '../../ui/classes.js';
import { chartHeroes, chartWall } from '../table/board.js';
import { notSaved } from '../../core/db.js';
import * as session from '../../core/session.js';
import { shownQuests } from '../../core/quests.js';
import { mark, THREAD_MARK } from './marks.js';
import * as live from '../../core/live.js';
import { handoutsOf, readNotes, shownRecaps } from '../table/notes.js';
import { hasPicture, lookAt, partsOf } from '../../core/pages.js';
import { suggestForm, suggestedList } from '../../ui/suggest.js';
import { hasChoice, ownHero, readersField, readersPick, SHARED_BEFORE } from './readers.js';
import {
  storyOf, rangesOf, firstRange, titleOf, numbersOf, bestBlow, chartsOf, isHeard,
} from './recap.js';
import { isPhone } from '../../ui/layers.js';
import { pageOf } from '../../ui/frame.js';
import { journalDraft, storyPhone } from './phone.js';
import { keptOf, keptPage, readKept } from './kept.js';

export const title = 'Chronicle';

let container = null;
let unsubscribe = null;
let events = [];
// Session starts the whole seat can see - the DM marks them, so they do not
// carry this character's id and the scoped query above would miss them.
let whole = [];
let campaign = null;
let quests = [];         // the DM's, as this seat may read them
let filter = { cat: null, notableOnly: false };
// Whose story and which nights. null is the hero in hand, and the newest
// night there is: what somebody opens this screen to look at.
let who = null;
let when = null;
let lastHero = null;
let again = 0;
let soon = 0;
let stale = false;       // something happened that the lines above do not hold yet
const PAGE = 80;
let page = PAGE;

const EVERYONE = '*';

export async function render(root) {
  container = root;
  const feed = live.fromHere();
  const { characterId } = getState();
  // Another hero in hand is another story.
  if (lastHero !== characterId) { who = null; when = null; lastHero = characterId; }
  page = PAGE;
  await reload();
  // What the DM shows, closes or takes back, and what became of a suggestion.
  // Dice and blows wait: the story stands still while somebody reads it.
  // On a phone the first page is the newest four things, and those do not wait.
  if (unsubscribe) unsubscribe();
  const stop = feed.subscribe(['pages', 'events', 'campaigns'], async (news) => {
    const left = () => root !== container || root.dataset.rendered !== 'chronicle';
    if (left()) { stop(); return; }
    // A gap does not say what was missed, so the lines are read again too.
    if (news.gap || news.changes.some((c) => c.kind === 'events')) { stale = true; catchUp(500); }
    // The DM gave them something to keep, or took it back.
    if ((news.gap || news.changes.some((c) => c.kind === 'campaigns')) && await readKept() && !left()) draw();
    if (!news.gap && !news.changes.some((c) => c.kind === 'pages')) return;
    if (!await readNotes() || left()) return;
    draw();
    readLine(() => left() || unsubscribe !== stop);
  });
  unsubscribe = stop;
}

/** Read what came, for the first page of a phone. Behind a door it waits: paint() asks again on the way back. */
function catchUp(wait) {
  const root = container;
  const now = () => stale && isPhone() && !pageOf('chronicle') && root === container && root.dataset.rendered === 'chronicle';
  if (!now()) return;
  clearTimeout(soon);
  soon = setTimeout(() => { if (now()) reload().catch(() => {}); }, wait);
}

// The line that says so is written a moment after the page, and nothing
// announces it, because that would tell the others. On slow wifi the moment is
// long, so it is looked for again, and the story moves only when one has come.
// Every look is taken: the first line to come may be that of the page before.
const LINE_AFTER = [1500, 3000, 6000, 12000];
const told = (log) => log.filter((e) => e.type === 'note_shown').map((e) => `${e.id}|${e.ts}`);

function readLine(left, n = 0) {
  clearTimeout(again);
  const mine = setTimeout(async () => {
    if (left()) return;
    const had = new Set(told(whole));
    const came = (log) => told(log).some((line) => !had.has(line));
    try {
      const own = session.isDm() ? null : getState().characterId;
      if (!n || came(await wholeLog({ own }))) await reload();
    } catch { /* the next look may be answered */ }
    if (again === mine && !left() && n + 1 < LINE_AFTER.length) readLine(left, n + 1);
  }, LINE_AFTER[n]);
  again = mine;
}

/** The newest lines, drawn while the whole log is on its way, and said to be no more than that. */
async function firstLook(own, late) {
  await new Promise((go) => { setTimeout(go, 250); });
  if (late()) return;
  const root = container;
  const [lines, camp] = await Promise.all([newestLines(300, { own }), activeCampaign().catch(() => null)]);
  if (late() || root !== container || !lines) return;
  const mine = lines.filter((e) => !isAside(e) && (!own || e.characterId === own) && EVENT_TYPES[e.type]?.notable).slice(-12).reverse();
  if (!mine.length) return;
  campaign = camp;
  container.replaceChildren(el('div', { class: 'panel', role: 'status' }, el('h3', {}, 'What happened last'),
    ...mine.map((e) => el('p', {}, say(e))), el('p', { class: 'hint' }, 'The older nights are being read...')));
}

async function reload() {
  const { characterId } = getState();
  stale = false;                 // from here on: what comes while this reads is news again
  const own = session.isDm() ? null : characterId;
  // A log of two years takes seconds on a phone. Until it is here, what happened last stands there.
  let all = false;
  if (!container.querySelector('*')) firstLook(own, () => all || container.querySelector('*')).catch(() => {});
  try {
    [whole, campaign] = await Promise.all([
      wholeLog({ own }), activeCampaign().catch(() => null), readNotes({ first: true }), readKept()]);
  } catch (err) { stale = true; throw err; } finally { all = true; }
  whole = whole.filter((e) => !isAside(e));
  quests = await shownQuests(campaign).catch(() => quests);
  events = characterId ? whole.filter((e) => e.characterId === characterId) : whole;
  draw();
}

/** Write one line and show it. What was typed stays until it is saved. */
async function record(type, payload, said, used = () => {}, opts = {}) {
  try { await log(type, payload, opts); } catch (err) { toast(notSaved(err), 'bad'); return; }
  used();
  toast(said, 'ok');
  await reload().catch(() => draw());
}

function draw() { if (container) keeping(container, paint); }

/** What the filters ask for: whose story, and which nights of it. */
function viewNow() {
  const hero = who === EVERYONE ? null : who || getState().characterId;
  const story = storyOf(whole, { hero, campaign });
  const ranges = rangesOf(story);
  const range = ranges.includes(when) ? when : firstRange(story);
  return { hero, story, ranges, range, part: inRange(story, range, Date.now()) };
}

function paint() {
  if (isPhone()) { container.replaceChildren(storyPhone(phoneParts())); catchUp(0); return; }
  const view = viewNow();
  container.innerHTML = '';
  container.append(...[keptPage(whole)].filter(Boolean), recapPanel(view));
  container.append(el('div', { class: 'chron-cols' },
    el('div', { class: 'chron-side' }, journalPanel(), lastTimePanel(), handoutsPanel(), threadsPanel(), deedsPanel()),
    timelinePanel(view)));
}

/** For phone.js, which lays the same story out for a phone: what there is, and what a press does. */
function phoneParts() {
  const { characterId } = getState();
  const own = storyOf(whole, { hero: characterId, campaign });
  const range = firstRange(own);
  const hero = who === EVERYONE ? null : who || characterId;
  const story = hero === characterId ? own : storyOf(whole, { hero, campaign });
  const tonight = inRange(own, 'tonight', Date.now());
  return {
    events, campaign, redraw: draw, record, exportAs, say, isNotable, handfuls, clock,
    threads: () => openThreads(whole.filter((e) => (e.type === 'rumour_heard' ? isHeard(e, campaign) : !characterId || e.characterId === characterId)), quests).reverse(),
    // The hub is the hero in hand, whoever the filters of a page are on.
    newest: { hero: characterId, story: own, range, part: inRange(own, range, Date.now()) },
    numbers: () => {
      const heroes = chartHeroes(getState().characters || [], own, characterId ? [characterId] : []);
      const { built, held } = chartsOf(tonight, { heroes, hero: characterId, campaign });
      return numbersOf(built, characterId ? tonight.filter((e) => e.characterId === characterId) : tonight, held);
    },
    whole: () => linesOf({ hero, story, part: story }),
    earlier: () => { page += PAGE * 2; draw(); },
    filter, filterBy: (what) => { Object.assign(filter, what); page = PAGE; draw(); },
    who: { on: hero || EVERYONE, everyone: EVERYONE, heroes: chartHeroes(getState().characters || [], story, hero ? [hero] : []),
      pick: (id) => { who = id === characterId ? null : id; page = PAGE; draw(); } },
    deedsPanel, lastTimePanel, handoutsPanel, kept: keptOf(), keptPage: () => keptPage(whole),
    recapPanel: () => { const view = viewNow(); return { tonight: view.range === 'tonight' && view.hero === characterId, panel: (drawn) => recapPanel(view, drawn) }; },
    again: () => reload().catch(() => draw()),
  };
}

/* ------------------------------------------------------------------ */
/* the recap                                                           */
/* ------------------------------------------------------------------ */

const NAMES = { tonight: 'Tonight', last: 'Last night', last3: 'Last three', all: 'All of it' };
const dayOf = (ts) => new Date(ts).toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' });

/** `drawn` are the charts that stand beside it already, and are not drawn twice. */
function recapPanel({ hero, story, ranges, range, part }, drawn = []) {
  const { characters, characterId } = getState();
  const heroes = chartHeroes(characters || [], story, hero ? [hero] : []);
  const names = new Map((characters || []).map((c) => [c.id, c.name]));
  const mine = hero ? part.filter((e) => e.characterId === hero) : part;
  const { built, full, held, wait } = chartsOf(part, { heroes, hero, campaign });

  const panel = el('div', { class: 'panel rivets accent recap' });
  panel.append(el('div', { class: 'recap-over' },
    el('span', { class: 'lvl accent' }, 'Chronicle'),
    el('span', { class: 'recap-count' }, `${events.length} recorded events`)));

  const nights = nightsOf(story);
  const one = range === 'tonight' || range === 'last';
  const night = one ? nights.find((n) => n.events.includes(part[0])) : null;
  const head = one ? titleOf(part, names) : range === 'last3' ? 'The last three nights' : 'The story so far';
  panel.append(el('h3', { class: 'recap-title' }, head));
  const dated = part.filter((e) => e.ts);
  const under = one
    ? [night && `${isPhone() ? 'Session' : 'Night'} ${night.n}`, dated[0] && dayOf(dated[0].ts), campaign?.name]
    : [nights.length && `${nights.length} ${nights.length === 1 ? 'night' : 'nights'} at the table`, campaign?.name];
  if (under.some(Boolean)) panel.append(el('p', { class: 'recap-under' }, under.filter(Boolean).join(' · ')));

  // --- one row of filters over everything that follows ---
  const row = el('div', { class: 'recap-filters' });
  if (heroes.length > 1 || (heroes.length && !hero)) {
    const pick = el('select', { 'aria-label': 'Whose story', onChange: (e) => {
      who = e.target.value === characterId ? null : e.target.value;
      page = PAGE; draw();
    } });
    const order = [...heroes].sort((a, b) => (b.id === characterId) - (a.id === characterId));
    for (const h of order) pick.append(el('option', { value: h.id, selected: h.id === hero }, h.name));
    pick.append(el('option', { value: EVERYONE, selected: !hero }, 'Everyone'));
    row.append(pick);
  }
  if (ranges.length > 1) {
    row.append(el('div', { class: 'seg', role: 'group', 'aria-label': 'Which nights' },
      ranges.map((r) => el('button', {
        type: 'button', 'aria-pressed': String(r === range), 'data-keep': `when:${r}`,
        onClick: () => { when = r; page = PAGE; draw(); },
      }, NAMES[r]))));
  }
  if (row.childNodes.length) panel.append(row);

  const numbers = numbersOf(built, mine, held);
  if (numbers.length) {
    panel.append(el('dl', { class: 'recap-numbers' }, numbers.map((n) => el('div', {},
      el('dd', {}, n.value.toLocaleString()), el('dt', {}, n.label)))));
    const more = numbersOf(built, mine, held, Infinity).filter((n) => !numbers.some((x) => x.label === n.label));
    if (more.length) {
      panel.append(el('details', { class: 'more', 'data-keep': 'fold:recap-more', 'data-opened': 'false' },
        el('summary', {}, 'More numbers'),
        el('p', { class: 'recap-quiet' }, more.map((n) => `${n.value.toLocaleString()} ${n.label}`).join(', '))));
    }
  }
  const blow = bestBlow(mine, names);
  if (blow) panel.append(el('p', { class: 'recap-blow' }, blow));

  const waiting = wait ? el('p', { class: 'recap-quiet' }, wait) : null;
  const left = full.filter((id) => !drawn.includes(id));
  if (drawn.length && !left.length) return panel;
  if (!full.length) {
    panel.append(waiting || el('p', { class: 'recap-quiet' }, one && hero && !mine.length
      ? `${names.get(hero) || 'This hero'} sat this one out.`
      : 'No dice, no blows and no coin here yet. Play, and the charts draw themselves.'));
    return panel;
  }
  panel.append(chartWall(left.map((id) => [`chronicle:${id}`, built[id]])));
  if (waiting && !drawn.length) panel.append(waiting);
  return panel;
}

/* ------------------------------------------------------------------ */

/**
 * Deeds: achievements, earned only by what the record says. No locked rows
 * to want, no numbers at all (dates and counts come out as words, on
 * purpose - the phone gym counts the digits on a screen).
 */
function deedsPanel() {
  const earned = awardedDeeds(events, getState().characterId);
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Deeds'));
  panel.append(el('h3', {}, earned.length
    ? isPhone() ? `${earned.length} earned` : `${countInWords(earned.length)} earned`
    : isPhone() ? 'None earned yet' : 'none earned yet'));

  if (!earned.length) {
    panel.append(el('p', { class: 'muted' },
      'Deeds come from what actually happened: a first foe down, a natural '
      + 'twenty, a promise kept, a long rest taken. Play, and your DM sends them.'));
  } else {
    panel.append(el('ul', { class: 'deeds' }, earned.map((d) => el('li', { class: `is-${d.tier}` }, deedArt(d.id),
      el('strong', {}, d.title, ' ', deedBadge(d.tier)), ' ',
      el('span', {}, d.line), ' ',
      el('small', {}, `earned ${dateInWords(d.earnedAt)}`)))));
  }
  panel.append(el('p', { class: 'welcome-fine' },
    'What you do while your DM runs the game can earn a deed. Your DM gives the word. A foe is yours when the DM credits your hero with the last blow.'));
  return panel;
}

/* ------------------------------------------------------------------ */

function threadsPanel() {
  const threads = openThreads(events, quests);
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Open threads'));
  panel.append(el('h3', {}, threads.length === 1 ? '1 loose end' : `${threads.length} loose ends`));

  if (!threads.length) {
    panel.append(el('p', { class: 'muted' },
      'Nothing open. Make a promise or meet someone in Roleplay.'));
  }
  const line = (t) => el('li', {}, el('span', { class: 'mark-disc' }, mark(THREAD_MARK[t.kind], { size: 16 })),
    el('span', {}, t.summary, el('small', {},
      `${t.kind === 'npc' ? 'person' : t.kind}${t.since ? `, since ${new Date(t.since).toLocaleDateString([], { day: 'numeric', month: 'short' })}` : ''}`)));
  // The newest are the ones somebody still remembers opening.
  const recent = [...threads].reverse();
  if (threads.length) panel.append(el('ul', { class: 'thread-lines' }, recent.slice(0, 5).map(line)));
  if (recent.length > 5) {
    panel.append(el('details', { class: 'more', 'data-keep': 'chronicle:threads', 'data-opened': 'false' },
      el('summary', {}, `${recent.length - 5} more`),
      el('ul', { class: 'thread-lines' }, recent.slice(5).map(line))));
  }

  panel.append(el('p', { class: 'muted give-dm' },
    'Hand the DM your story. It leads with these, because each one is a hook.'));
  panel.append(el('div', { class: 'btnrow' },
    el('button', { class: 'act', onClick: () => exportAs('md') }, 'Export for DM (Markdown)'),
    el('button', { class: 'act ghost', onClick: () => exportAs('html') }, 'Printable HTML'),
    el('button', { class: 'act ghost', onClick: () => exportAs('json') }, 'Raw JSON')));
  return panel;
}

/* ------------------------------------------------------------------ */

function journalPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Journal'));
  const hero = getState().characterId;
  const begun = journalDraft.of(hero);
  const input = el('textarea', {
    onInput: (e) => journalDraft.keep(hero, { text: e.target.value }),
    placeholder: 'What will you want to remember?', 'aria-label': 'Journal entry',
    'data-keep': `chronicle:journal:${hero}`,        // the next hero in hand has words of their own
  }, begun.text);
  panel.append(input);
  const readers = readersField({ keep: `chronicle:readers:${hero}`, value: begun.for });
  readers.select.addEventListener('change', () => journalDraft.keep(hero, { for: readers.select.value }));
  panel.append(el('label', { class: 'journal-readers' }, el('span', { class: 'eyebrow' }, 'Who can read it?'),
    readers.select, readers.note));
  panel.append(el('div', { class: 'btnrow' },
    el('button', {
      class: 'act',
      onClick: async () => {
        const text = input.value.trim();
        if (!text) return toast('Write something first', 'bad');
        return record('journal', { text }, 'Added to the chronicle', () => {
          journalDraft.drop(hero);
          // The one on the screen now: a redraw may have replaced this one.
          const field = container.querySelector(`[data-keep="chronicle:journal:${hero}"]`);
          if (field) field.value = '';
          // A new line starts with you and the DM again, whatever this one was.
          const choice = container.querySelector(`[data-keep="chronicle:readers:${hero}"]`);
          if (choice) choice.value = 'dm';
        }, { for: readers.select.value });
      },
    }, 'Add entry'),
    el('button', {
      class: 'act ghost',
      onClick: () => record('session_start', { at: new Date().toISOString() }, 'Session marked'),
    }, 'Mark session start'),
    el('button', {
      class: 'act ghost',
      onClick: () => record('session_end', { at: new Date().toISOString() }, 'Session closed'),
    }, 'Mark session end')));
  const sent = suggestedList();
  if (sent) panel.append(sent);
  return panel;
}

/** What the DM told of the nights before, the newest open and the older ones to read again. */
function lastTimePanel() {
  const all = shownRecaps(campaign);
  if (!all.length) return null;
  return el('div', { class: 'panel rivets chron-recaps' }, el('span', { class: 'lvl' }, 'Last time'),
    all.map((p, i) => el('details', { class: 'more', open: i === 0, 'data-keep': `recap:${p.id}`, 'data-opened': String(i === 0) },
      el('summary', {}, p.name || 'A night'),
      el('div', { class: 'note-text', html: partsOf(p).map((x) => md(x.text)).join('') }))));
}

/** What the DM handed out and this reader may still see, or null. */
function handoutsPanel() {
  const all = handoutsOf(campaign);
  if (!all.length) return null;
  return el('div', { class: 'panel rivets chron-handouts' }, el('span', { class: 'lvl' }, 'Handouts'),
    el('h3', {}, all.length === 1 ? '1 from the DM' : `${all.length} from the DM`),
    el('ul', { class: 'handout-list' }, all.map((p) => el('li', {},
      el('button', { class: 'act ghost', onClick: () => lookAt(p) }, p.name || 'No name'),
      el('small', {}, [hasPicture(p) && 'Picture', p.given?.at && `shown ${dayOf(p.given.at)}`].filter(Boolean).join(', '))))));
}

/* ------------------------------------------------------------------ */
/* the timeline                                                        */
/* ------------------------------------------------------------------ */

const clock = (ts) => (ts ? new Date(ts).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : '');
/** Who wrote it, and to whom. */
function wordLine(ev) {
  const { from, to } = namesOf(ev, getState().characters || []);
  return ev.payload?.closed ? `${from} wrote to ${to}. It is for them alone` : `${from} to ${to}: ${ev.payload?.text || ''}`;
}
/** A roll's own summary only says that dice were rolled. */
const say = (ev) => (ev.type === 'roll' && ev.payload?.total !== undefined
  ? `${ev.payload.label || 'Rolled'}: ${ev.payload.total}` : ev.type === 'word' ? wordLine(ev) : ev.summary || EVENT_TYPES[ev.type]?.label || ev.type);
const LOUD = new Set(['level_up', 'encounter_start', 'encounter_end']);
const isNotable = (ev) => Boolean(EVENT_TYPES[ev.type]?.notable);

/** Rolls come in handfuls. Three or more with nothing between are one line. */
function handfuls(list) {
  const out = [];
  for (const ev of list) {
    const was = out.at(-1);
    if (ev.type === 'roll' && was?.rolls && was.rolls[0].characterId === ev.characterId) was.rolls.push(ev);
    else out.push(ev.type === 'roll' ? { rolls: [ev] } : { ev });
  }
  return out.flatMap((x) => (x.rolls && x.rolls.length < 3 ? x.rolls.map((ev) => ({ ev })) : [x]));
}

/** The lines the filters leave, newest first, in groups of one night or one day. */
function linesOf({ hero, story, part }) {
  // A hero's own page also says when the days turned and the nights began.
  let shown = hero ? part.filter((e) => e.characterId === hero
    || (!e.characterId && (e.cat === 'session' || (e.cat === 'world' && isNotable(e))))) : part;
  if (filter.cat) shown = shown.filter((e) => e.cat === filter.cat);
  if (filter.notableOnly) shown = shown.filter(isNotable);
  const total = shown.length;
  shown = shown.slice(-page).reverse();
  const nightOf = new Map(nightsOf(story).flatMap((n) => n.events.map((e) => [e, n.n])));
  const groups = [];
  for (const ev of shown) {
    const n = nightOf.get(ev);
    const day = ev.ts ? dayOf(ev.ts) : '';
    const key = n ? `n${n}` : day;
    if (groups.at(-1)?.key !== key) groups.push({ key, n, day, list: [] });
    groups.at(-1).list.push(ev);
  }
  return { shown, total, groups };
}

function timelinePanel({ hero, story, part }) {
  const panel = el('div', { class: 'panel rivets timeline' });
  panel.append(el('span', { class: 'lvl' }, 'Timeline'));

  const filters = el('div', { class: 'time-filters', role: 'group', 'aria-label': 'Show' });
  const chip = (label, on, act) => filters.append(el('button', {
    class: 'time-chip', 'aria-pressed': String(on), 'data-keep': `time:${label}`,
    onClick: () => { act(); page = PAGE; draw(); },
  }, label));
  chip('All', filter.cat === null, () => { filter.cat = null; });
  chip('Notable only', filter.notableOnly, () => { filter.notableOnly = !filter.notableOnly; });
  for (const [key, label] of Object.entries(CATEGORIES)) {
    chip(label, filter.cat === key, () => { filter.cat = filter.cat === key ? null : key; });
  }
  panel.append(filters);

  const mineToChange = ownHero();
  const { shown, total, groups } = linesOf({ hero, story, part });

  if (!shown.length) {
    panel.append(el('div', { class: 'art-none' }, scene('empty', 'no-record'), el('p', { class: 'muted' }, 'Nothing logged yet.')));
    return panel;
  }

  const people = new Map((getState().characters || []).map((c) => [c.id, c]));
  // Said once, for the hero whose lines these are.
  if (mineToChange && shown.some((e) => hasChoice(e) && !e.for && e.characterId === mineToChange)) {
    panel.append(el('p', { class: 'muted shared-before' }, SHARED_BEFORE));
  }
  for (const g of groups) {
    panel.append(el('h4', { class: 'time-head' }, g.n ? `Night ${g.n}` : g.day || 'Undated',
      g.n && g.day ? el('small', {}, g.day) : null));
    panel.append(el('ol', { class: 'time-list' }, handfuls(g.list).map((x) => (
      x.rolls ? rollsRow(x.rolls, hero, people) : eventRow(x.ev, hero, people)))));
  }
  if (total > shown.length) {
    panel.append(el('button', { class: 'act ghost', onClick: () => { page += PAGE * 2; draw(); } },
      `Show earlier (${(total - shown.length).toLocaleString()} more)`));
  }
  return panel;
}

/** Whose it was, in everybody's story. The crest alone where the words say it. */
function whose(ev, hero, people) {
  const c = !hero && people.get(ev.characterId);
  if (!c) return null;
  const said = c.name && ev.type !== 'roll' && String(ev.summary || '').startsWith(c.name);
  return el('span', { class: 'time-who' }, said ? crest(classOf(c), { size: 16 }) : heroTag(c, { size: 16 }));
}

function eventRow(ev, hero, people) {
  const pick = hasChoice(ev) && ev.characterId === ownHero()
    ? readersPick(ev, () => reload().catch(() => draw())) : null;
  return el('li', { class: `${isNotable(ev) ? 'is-notable' : ''}${LOUD.has(ev.type) ? ' is-loud' : ''}`,
    'data-cat': ev.cat },
  el('span', { class: 'mark-disc' }, mark(ev.type, { size: 16 })),
  el('span', { class: 'time-what' }, whose(ev, hero, people), say(ev), pick,
    ev.type === 'journal' && pick ? suggestForm({ key: `${ev.id}:${ev.ts}`, label: 'Suggest this to the DM',
      text: String(ev.payload?.text || ''), after: draw }) : null),
  el('time', {}, clock(ev.ts)));
}

function rollsRow(rolls, hero, people) {
  const best = rolls.reduce((a, b) => ((Number(b.payload?.total) || 0) > (Number(a.payload?.total) || 0) ? b : a));
  return el('li', { 'data-cat': 'combat' },
    el('span', { class: 'mark-disc' }, mark('roll', { size: 16 })),
    el('details', { class: 'time-what', 'data-keep': `rolls:${rolls.at(-1).ts}`, 'data-opened': 'false' },
      el('summary', {}, whose(rolls[0], hero, people),
        `${rolls.length} rolls, the best ${best.payload?.total ?? 'unknown'}`),
      el('ul', {}, rolls.map((r) => el('li', {}, say(r))))),
    el('time', {}, clock(rolls[0].ts)));
}

/* ------------------------------------------------------------------ */
/* export                                                              */
/* ------------------------------------------------------------------ */

/** What goes to the DM: not the lines only their writer may read. */
// A word between two players is not the DM's to read, in a file either.
const between = (e) => e.type === 'word' && Boolean(e.characterId) && e.payload?.to !== 'dm';
const forTheDm = () => events.filter((e) => e.for !== 'me' && !between(e));

function buildMarkdown() {
  const { character, derived } = getState();
  const events = forTheDm();
  const s = summarise(events);
  const threads = openThreads(events, quests);
  const sessions = bySession(events);

  const lines = [];
  lines.push(`# ${character?.name || 'Character'} - chronicle for the DM`);
  lines.push('');
  if (derived) {
    lines.push(`**${(derived.classes || []).map((c) => `${classNamed(c.class)} ${c.level}`).join(' / ')}**`
      + ` · AC ${derived.ac} · HP ${derived.hp.current}/${derived.hp.max}`);
    lines.push('');
  }
  lines.push(`_${s.total} events`
    + `${s.first ? ` from ${new Date(s.first).toLocaleDateString()}` : ''}`
    + `${s.last ? ` to ${new Date(s.last).toLocaleDateString()}` : ''}._`);
  lines.push('');

  lines.push('## Where things stand');
  lines.push('');
  lines.push(`- Foes defeated: **${s.kills}** (${s.crits} critical hits)`);
  lines.push(`- Damage dealt / taken: **${s.damageDealt} / ${s.damageTaken}**`);
  lines.push(`- Spells cast: **${s.spellsCast}**`);
  lines.push(`- People met: **${s.npcsMet}**`);
  lines.push(`- Spent: **${fromCopper(s.copperSpent)}**`);
  lines.push('');

  // The section that makes this worth reading.
  lines.push('## Open threads');
  lines.push('');
  if (!threads.length) {
    lines.push('_Nothing currently unresolved._');
  } else {
    lines.push('Things this character started and has not finished. '
      + 'Each one is a hook you can pull on.');
    lines.push('');
    for (const t of threads) {
      lines.push(`- **[${t.kind}]** ${t.summary}`
        + ` _(since ${new Date(t.since).toLocaleDateString()})_`);
    }
  }
  lines.push('');

  const notable = events.filter((e) => EVENT_TYPES[e.type]?.notable);
  if (notable.length) {
    lines.push('## Moments that mattered');
    lines.push('');
    for (const ev of notable.slice(-40)) {
      lines.push(`- \`${new Date(ev.ts).toLocaleDateString()}\` ${ev.summary}`);
    }
    lines.push('');
  }

  if (sessions.length > 1) {
    lines.push('## By session');
    lines.push('');
    let night = 0;
    for (const sess of sessions) {
      const ss = summarise(sess.events);
      const name = sess.id === 'unsessioned' ? 'No session recorded'
        : `Session ${night += 1}`;
      lines.push(`### ${name} - ${new Date(sess.start).toLocaleDateString()}`);
      lines.push('');
      lines.push(`${ss.total} events · ${ss.kills} defeated · `
        + `${ss.damageDealt} damage dealt · ${ss.npcsMet} met`);
      lines.push('');
      for (const ev of sess.events.filter((e) => EVENT_TYPES[e.type]?.notable).slice(0, 15)) {
        lines.push(`- ${ev.summary}`);
      }
      lines.push('');
    }
  }

  const journal = events.filter((e) => e.type === 'journal');
  if (journal.length) {
    lines.push('## In their own words');
    lines.push('');
    for (const ev of journal.slice(-25)) {
      lines.push(quote(ev.payload?.text || ev.summary));
      lines.push('');
    }
  }

  lines.push('---');
  lines.push('');
  lines.push('_Generated by Toon Anvil._');
  return lines.join('\n');
}

function exportAs(format) {
  const { character } = getState();
  const given = forTheDm();
  const kept = events.length - given.length;
  if (kept) toast(`${kept === 1 ? '1 line the DM may not read is' : `${kept} lines the DM may not read are`} not in it.`, 'info');
  saveRecord(format, {
    title: character?.name || 'Chronicle',
    name: `${character?.name || 'character'}-chronicle`,
    markdown: buildMarkdown,
    data: () => ({
      character: character?.name, exported: new Date().toISOString(),
      summary: summarise(given), openThreads: openThreads(given, quests), events: given,
    }),
  });
}
