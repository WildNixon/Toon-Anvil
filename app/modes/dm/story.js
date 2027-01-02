/**
 * STORY - what has happened, as it happens.
 *
 * The whole party's event log in one live feed: every roll, purchase,
 * promise and journal line any player records, with the character's name on
 * each row. Plus the open threads - the promises unkept and secrets unused -
 * because "what did we leave dangling" is the question a DM asks between
 * sessions.
 *
 * Read-only by design. The story is what the table did; the DM shapes the
 * next scene on Stage and in World, not by editing the record.
 */

import { getState, setState, el, inWords, keeping, linked, plainLinks } from '../../core/store.js';
import { quote, saveRecord } from '../../core/export.js';
import {
  wholeLog, isAside, summarise, CATEGORIES, EVENT_TYPES,
  forCampaign, isUntracked, numberSessions, heldBack,
} from '../../core/events.js';
import { activeCampaign } from '../../core/campaign.js';
import { standingWords } from '../../core/regard.js';
import { db, listTogether } from '../../core/db.js';
import { buildMetric } from '../../core/chartdata.js';
import { draw as drawChart } from '../../ui/charts/index.js';
import { bookLink, chartHeroes, openRecap, wantedInStory } from './shared.js';
import { peopleQuestion } from './whose-people.js';
import { dmThreads, questsOf, readQuests } from './quests.js';
import { allPages } from '../../core/pages.js';
import { STATES } from '../../core/quests.js';
import { readEvents } from './days.js';
import { timelinePanel } from './timeline.js';
import { realmPanel } from './realm.js';
import { readPacks } from './realm-here.js';
import { worldHistoryPanel } from './worldhistory.js';
import { statTile } from '../../ui/kit.js';
import { effectLine } from './strikes.js';
import { heroName } from '../../core/reveal.js';
import { readSuggested, suggestedPanel } from './suggested.js';
import { tradesPanel } from './trades.js';

let box = null;
let campaign = null;
// Read once: this screen redraws on every roll, and portraits are heavy.
let people = null;
let all = [];            // the log as last read
const filter = { cat: null, notableOnly: false, everything: false, find: '' };
let around = null;       // one event, shown with what was written before and after it
const BESIDE = 12;
const PAGE = 200;
let shown = PAGE;

export async function render(root) {
  box = root;
  around = null;
  const want = wantedInStory();
  if (want) {
    Object.assign(filter, { cat: null, notableOnly: false, everything: false, find: '' });
    around = want;
  }
  const pages = allPages();
  await Promise.all([readQuests(true, pages), readEvents(true, pages), readPacks()]);
  await read();
  paint();
  if (!want || box !== root) return;
  const row = root.querySelector('.feed-row.is-found');
  row?.focus({ preventScroll: true });
  row?.scrollIntoView({ block: 'center' });
}

const here = () => box?.dataset.rendered === 'dm-story';

/** Only what the news can have changed is asked for again. */
export async function hear(news) {
  const of = (kind) => news.gap || news.changes.some((c) => c.kind === kind);
  around = null;
  await Promise.all([readQuests(), readEvents(), read({ world: of('campaigns'), asked: of('pages') }),
    of('characters') && listTogether('characters').then((list) => setState({ characters: list }), () => {})]);
  if (here()) paint();
}

/** A line that nobody was told of may have come since. */
export async function hearLate() {
  const last = all;
  all = await wholeLog();
  // The log only grows. A new one has other lines in it.
  if (!here() || (all.length === last.length && all.at(-1) === last.at(-1))) return;
  around = null;
  paint();
}

// All of the log. The headline says "on the record", and it used to mean the
// last thousand things that happened to anybody.
async function read({ world = true, asked = true } = {}) {
  await Promise.all([wholeLog().then((log) => { all = log; }),
    world && activeCampaign().then((c) => { campaign = c; }),
    people || db.list('npcs').then((list) => { people = list; }, () => {}),
    asked && readSuggested()]);
}

async function draw() {
  await read();
  paint();
}

function paint() {
  if (!box) return;
  const part = campaign ? forCampaign(all, campaign.id)
    : { events: all, untracked: 0, elsewhere: 0 };
  const events = (filter.everything ? all : part.events).filter((e) => !isAside(e));
  // Somebody may be halfway through a search when the next roll lands.
  keeping(box, () => {
    box.innerHTML = '';
    const ask = peopleQuestion({ people: people || [], campaign, after: () => { people = null; return draw(); } });
    if (ask) box.append(ask);
    const asked = suggestedPanel({ campaign, redraw: draw });
    if (asked) box.append(asked);
    box.append(headlinePanel(events, part));
    if (campaign || events.length) box.append(tradesPanel({ campaign, redraw: () => {} }));
    if (campaign) box.append(timelinePanel(() => ({ campaign, log: all.filter((e) => !isAside(e)) })));
    if (campaign) box.append(realmPanel(() => ({ campaign })));
    if (campaign) box.append(worldHistoryPanel(() => ({ campaign })));
    if (!events.length) return;   // nothing to chart, chase or search yet
    box.append(chartsRow(all));
    box.append(el('div', { class: 'story-body' }, threadsPanel(events), feedPanel(events)));
  });
}

/**
 * The line to show for one event.
 *
 * World events carry ids rather than names now, because the log is read by
 * every seat and a secret clock's label is the whole spoiler. The DM is
 * allowed to know, so this resolves the id back against the campaign record
 * the DM can already see - the name lives where it is safe, and only the
 * screen that may show it does the lookup.
 */
function storyLine(ev) {
  const p = ev.payload || {};
  const find = (list, id) => (campaign?.[list] || []).find((x) => x.id === id);
  if (ev.type === 'clock_advanced' && p.clockId) {
    const c = find('clocks', p.clockId);
    if (c) return `${c.label} struck (${p.filled}/${p.size})`;
  }
  if (ev.type === 'clock_effect') return effectLine(ev, campaign);
  if (ev.type === 'quest_state') {
    const q = questsOf(campaign).find((x) => x.id === p.questId);
    if (q) return `${q.name}: ${(STATES[p.state] || 'changed').toLowerCase()}`;
  }
  if (ev.type === 'faction_standing' && p.factionId) {
    const f = find('factions', p.factionId);
    if (f) return `${f.name}: ${standingWords(p.value)}`;
  }
  if (ev.type === 'word') {
    const to = p.to === 'dm' ? 'you' : p.to === 'party' ? 'everybody' : heroName(p.to, p);
    return `${ev.characterId ? `${heroName(ev.characterId, p)} wrote` : 'You wrote'} to ${to}${p.closed ? '. It is for them alone' : `: ${p.text}`}`;
  }
  if (ev.type === 'note_shown') {
    return `Told ${ev.for === 'party' ? 'everybody' : inWords([].concat(ev.for || []).map((id) => heroName(id, p)))}: ${p.name || 'a note'}`;
  }
  if ((ev.type === 'encounter_start' || ev.type === 'encounter_end') && p.difficulty) {
    // What the beaten foes were worth. Lines from before it was written down have none.
    const xp = p.earned ? `, ${p.unrated ? 'at least ' : ''}${p.earned.toLocaleString()} XP${p.heroes > 1 ? `, ${Math.floor(p.earned / p.heroes).toLocaleString()} for each hero` : ''}` : '';
    return `${ev.summary}, ${p.unrated ? 'at least ' : ''}${p.difficulty} difficulty${xp}`;
  }
  return ev.summary || EVENT_TYPES[ev.type]?.label || ev.type;
}

/** The same line, with the region or faction it names opening its entry. */
function linkedLine(ev) {
  const line = storyLine(ev);
  const { factionId, regionId, questId } = ev.payload || {};
  const [kind, list, id] = questId ? ['pages', questsOf(campaign), questId]
    : factionId ? ['factions', campaign?.factions, factionId] : ['places', campaign?.regions, regionId];
  const it = id && (list || []).find((x) => x.id === id);
  const at = it?.name ? line.indexOf(it.name) : -1;
  if (at < 0) return linked(line);
  return [line.slice(0, at), bookLink(kind, id, it.name), line.slice(at + it.name.length)];
}

/* ------------------------------------------------------------------ */

/** The shape of the campaign: what each night brought, and who was in it. */
function chartsRow(all) {
  const heroes = chartHeroes();
  const show = (metric, more) => el('div', { class: 'panel rivets' }, drawChart(buildMetric(metric, all,
    { campaign, heroes, seat: 'dm', everything: filter.everything }), { id: `story-${metric}`, ...more }));
  return el('div', { class: 'desk-pair is-even' }, show('nights', { title: 'Night by night' }),
    show('spotlight', { title: 'Who has had the attention' }));
}

const kindWord = (cat) => (cat ? cat[0].toUpperCase() + cat.slice(1) : 'Other');

const names = () => new Map((getState().characters || [])
  .map((c) => [c.id, c.name || 'Unnamed']));

function headlinePanel(events, { untracked, elsewhere }) {
  const s = summarise(events);
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Story'));
  if (campaign && elsewhere) {
    // Said, and one tap away: a total that leaves things out must not look
    // like a total that lost them.
    panel.append(el('div', { class: 'btnrow story-scope' },
      ...[[false, campaign.name || 'This campaign'], [true, 'Everything']]
        .map(([all, label]) => el('button', {
          class: 'act ghost small',
          'aria-pressed': String(filter.everything === all),
          onClick: () => { filter.everything = all; paint(); },
        }, label))));
  }
  panel.append(el('h3', {}, s.total
    ? `${s.total} moments on the record`
    : 'Nothing on the record yet'));
  const held = heldBack(filter.everything ? null : campaign?.id);
  if (held) {
    panel.append(el('p', { class: 'muted fine', 'data-held': held },
      held === 1 ? '1 private line is not shown.' : `${held} private lines are not shown.`));
  }
  if (!s.total) {
    panel.append(el('p', { class: 'muted fine' },
      'Everything the party does - rolls, purchases, promises, journal '
      + 'lines - lands here with their name on it, live.'));
    return panel;
  }
  const stats = el('div', { class: 'grid stats' });
  const add = (k, v) => stats.append(statTile(k, v));
  add('Moments', s.total);
  add('Sessions', s.sessions);
  add('Fights', s.fights);
  add('Kills', s.kills);
  add('Crits', s.crits);
  add('Spells', s.spellsCast);
  add('Dmg dealt', s.damageDealt);
  add('Dmg taken', s.damageTaken);
  add('NPCs met', s.npcsMet);
  panel.append(stats);
  if (campaign && !filter.everything && s.sessions) {
    panel.append(el('div', { class: 'btnrow' }, el('button', { class: 'act ghost', onClick: openRecap }, 'Recap for the players')));
  }
  const copies = el('details', { class: 'desk-fold', 'data-keep': 'story:copies', 'data-opened': 'false' },
    el('summary', {}, 'Keep a copy'));
  copies.append(el('div', { class: 'btnrow' },
    ...[['md', 'Export (Markdown)', ''], ['html', 'Printable HTML', 'ghost'],
      ['json', 'Raw JSON', 'ghost']].map(([format, label, look]) => el('button', {
      class: `act ${look}`, onClick: () => exportStory(format, events),
    }, label))));
  copies.append(el('p', { class: 'muted fine' },
    'The DM\'s copy: it holds secrets the players have not found.'));
  panel.append(copies);
  if (untracked) {
    panel.append(el('p', {
      class: 'muted fine', 'data-untracked': untracked,
    }, untracked === s.total
      ? 'All of this is from before campaigns were tracked, so some of it may '
        + 'belong to another campaign.'
      : `From before campaigns were tracked: ${untracked}. Some may belong to `
        + 'another campaign. They are marked in the feed.'));
  }
  return panel;
}

/** Before the DM says it out loud: the others at the table have not read it. */
const ONLY_YOU = ' (only they and you can read this)';
const onlyYou = (x) => (x.for === 'dm' ? ONLY_YOU : '');

function threadsPanel(events) {
  const threads = dmThreads(events, campaign);
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Open threads'));
  if (!threads.length) {
    panel.append(el('p', { class: 'muted fine' },
      'No open quests, dangling promises or unused secrets.'));
    return panel;
  }
  // The newest: an old campaign's twelve oldest promises are the ones
  // everybody has already forgotten on purpose.
  if (threads.length > 12) {
    panel.append(el('p', { class: 'muted fine' },
      `The newest 12 of ${threads.length}.`));
  }
  for (const t of threads.slice(-12).reverse()) {
    const row = el('div', { class: 'desk-row' });
    row.append(el('span', { class: 'chip' }, t.kind));
    row.append(el('span', { class: 'grow' }, t.summary || t.key || '',
      t.for === 'dm' ? el('small', { class: 'muted' }, ONLY_YOU) : null));
    panel.append(row);
  }
  return panel;
}

function feedPanel(events) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'The feed'));

  // Category chips + the notable toggle, same grammar as the Chronicle.
  const chips = el('div', { class: 'btnrow feed-filters' });
  chips.append(el('button', {
    class: 'act ghost small', 'aria-pressed': String(filter.cat === null),
    onClick: () => { around = null; filter.cat = null; paint(); },
  }, 'All'));
  for (const [cat, label] of Object.entries(CATEGORIES)) {
    chips.append(el('button', {
      class: 'act ghost small', 'aria-pressed': String(filter.cat === cat),
      onClick: () => { around = null; filter.cat = cat; paint(); },
    }, label));
  }
  chips.append(el('button', {
    class: 'act ghost small', 'aria-pressed': String(filter.notableOnly),
    onClick: () => { around = null; filter.notableOnly = !filter.notableOnly; paint(); },
  }, 'Notable only'));
  panel.append(chips);

  const search = el('input', {
    type: 'search', value: filter.find, 'data-keep': 'story-search',
    placeholder: 'Search what happened: a name, a place, a word',
    'aria-label': 'Search the feed', class: 'desk-search',
    onInput: (e) => {
      if (filter.find !== e.target.value) { shown = PAGE; around = null; }
      filter.find = e.target.value;
      fill();
    },
  });
  panel.append(search);
  const rows = el('div', {});
  panel.append(rows);

  const who = names();
  const night = numberSessions(events).of;
  const fill = () => rows.replaceChildren(...feedRows(events, who, night, fill));
  fill();
  return panel;
}

const nameOf = (ev, who) => (ev.characterId ? who.get(ev.characterId) || '' : '');

/** Every word typed has to be somewhere in the line, in any order. */
function matches(ev, who, words) {
  if (!words.length) return true;
  const text = [plainLinks(storyLine(ev)), nameOf(ev, who), EVENT_TYPES[ev.type]?.label,
    CATEGORIES[ev.cat], ev.payload?.text].join(' ').toLowerCase();
  return words.every((w) => text.includes(w));
}

/** The day it was HERE. The log is in UTC, and an evening's play often is not. */
function dayOf(ev) {
  const d = new Date(ev.ts);
  return Number.isNaN(d.getTime()) ? 'Undated' : d.toLocaleDateString([], {
    weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
  });
}

function timeOf(ev) {
  const d = new Date(ev.ts);
  return Number.isNaN(d.getTime()) ? '--:--'
    : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function feedRows(events, who, night, again) {
  const words = filter.find.toLowerCase().split(/\s+/).filter(Boolean);
  const isIt = (ev) => around && ev.id === around.id && ev.ts === around.ts && (ev.characterId || null) === (around.characterId || null);
  const at = around ? events.findIndex(isIt) : -1;
  const found = at >= 0 ? events.slice(Math.max(0, at - BESIDE), at + BESIDE + 1) : events.filter((ev) => (!filter.cat || ev.cat === filter.cat)
    && (!filter.notableOnly || EVENT_TYPES[ev.type]?.notable)
    && matches(ev, who, words));
  if (!found.length) {
    return [el('div', { class: 'empty' }, words.length
      ? `Nothing in the record matches "${filter.find.trim()}".`
      : 'Nothing matches this filter.')];
  }
  const list = found.slice(-shown).reverse();
  const out = [];
  if (at >= 0) {
    out.push(el('div', { class: 'btnrow' }, el('p', { class: 'muted fine', role: 'status' }, 'What was written around it.'),
      el('button', { class: 'act ghost small', onClick: () => { around = null; again(); } }, 'Show the whole feed')));
  } else if (words.length || found.length > list.length) {
    out.push(el('p', { class: 'muted fine', role: 'status' },
      found.length > list.length
        ? `The newest ${list.length} of ${found.length}${words.length ? ' found' : ''}.`
        : `${found.length} found.`));
  }
  let heading = null;
  for (const ev of list) {
    const n = night.get(ev.sessionId);
    const here = `${dayOf(ev)}${n ? ` · Session ${n}` : ''}`;
    if (here !== heading) {
      heading = here;
      out.push(el('h4', { class: 'eyebrow feed-day' }, here));
    }
    const row = el('div', { class: `feed-row${EVENT_TYPES[ev.type]?.notable ? ' is-notable' : ''}${isIt(ev) ? ' is-found' : ''}`,
      tabindex: isIt(ev) ? '-1' : null });
    row.append(el('span', { class: 'mono muted feed-time' }, timeOf(ev)));
    row.append(el('span', { class: 'feed-who' }, nameOf(ev, who) || '—'));
    row.append(el('span', { class: 'feed-what' }, linkedLine(ev),
      ev.for === 'dm' ? el('small', { class: 'muted' }, ONLY_YOU) : null));
    row.append(el('span', { class: 'feed-cat' }, CATEGORIES[ev.cat] || kindWord(ev.cat)));
    if (campaign && isUntracked(ev)) {
      row.append(el('span', {
        class: 'muted fine',
        title: 'From before campaigns were tracked',
      }, 'untracked'));
    }
    out.push(row);
  }
  if (found.length > list.length) {
    out.push(el('button', {
      class: 'act ghost small',
      onClick: () => { shown += PAGE; again(); },
    }, `Show ${Math.min(PAGE, found.length - list.length)} more`));
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* export                                                              */
/* ------------------------------------------------------------------ */

/**
 * The campaign as a document: what is still open, then night by night - how
 * each fight went, what mattered, and what people wrote. Dice and every
 * single hit are left to the raw export.
 */
function storyMarkdown(events) {
  const who = names();
  const s = summarise(events);
  const { of } = numberSessions(events);
  const by = (ev) => (nameOf(ev, who) ? `**${nameOf(ev, who)}:** ` : '');
  const lines = [`# ${title()}`, ''];
  if (s.first) lines.push(`_${dayOf({ ts: s.first })} to ${dayOf({ ts: s.last })}_`, '');
  lines.push('## In numbers', '',
    `- Sessions: **${s.sessions}**`,
    `- Fights: **${s.fights}** (${s.kills} foes defeated)`,
    `- Damage dealt / taken: **${s.damageDealt} / ${s.damageTaken}**`,
    `- Spells cast: **${s.spellsCast}**, critical hits: **${s.crits}**`,
    `- People met: **${s.npcsMet}**`, '');
  const old = campaign ? events.filter(isUntracked).length : 0;
  if (old) {
    lines.push(`${old} of ${events.length} events are from before campaigns were `
      + 'tracked, so some may belong to another campaign.', '');
  }

  lines.push('## Open threads', '');
  const threads = dmThreads(events, campaign);
  if (!threads.length) lines.push('Nothing currently unresolved.');
  for (const t of threads) lines.push(`- **[${t.kind}]** ${t.summary || t.key || ''}${onlyYou(t)}`);
  lines.push('');

  // A night is a session where there is one, and a calendar day where not.
  const nights = new Map();
  for (const ev of events) {
    const n = of.get(ev.sessionId);
    const key = n ? ev.sessionId : dayOf(ev);
    if (!nights.has(key)) {
      nights.set(key, { name: `${n ? `Session ${n} - ` : ''}${dayOf(ev)}`, events: [] });
    }
    nights.get(key).events.push(ev);
  }
  for (const night of nights.values()) {
    const told = night.events.filter((ev) => ev.type === 'encounter_end'
      || ev.type === 'journal' || EVENT_TYPES[ev.type]?.notable);
    if (!told.length) continue;
    lines.push(`## ${night.name}`, '');
    for (const ev of told) {
      if (ev.type === 'journal') {
        lines.push('', quote(`${nameOf(ev, who) ? `${nameOf(ev, who)}: ` : ''}${
          ev.payload?.text || ev.summary || ''}${onlyYou(ev)}`), '');
      } else lines.push(`- ${by(ev)}${storyLine(ev)}${onlyYou(ev)}`);
    }
    lines.push('');
  }
  lines.push('---', '', '_Generated by Toon Anvil._');
  return lines.join('\n');
}

const title = () => (filter.everything || !campaign ? 'The whole record'
  : campaign.name || 'The campaign');

function exportStory(format, events) {
  saveRecord(format, {
    title: title(),
    name: `${title()}-story`,
    markdown: () => storyMarkdown(events),
    data: () => ({
      campaign: filter.everything || !campaign ? null
        : { id: campaign.id, name: campaign.name, day: campaign.day },
      exported: new Date().toISOString(),
      summary: summarise(events), openThreads: dmThreads(events, campaign), events,
    }),
  });
}
