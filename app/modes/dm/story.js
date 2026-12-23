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

import { getState, el } from '../../core/store.js';
import {
  wholeLog, openThreads, summarise, CATEGORIES, EVENT_TYPES,
  forCampaign, isUntracked,
} from '../../core/events.js';
import { activeCampaign } from '../../core/campaign.js';

let box = null;
let campaign = null;
const filter = { cat: null, notableOnly: false, everything: false };

export async function render(root) {
  box = root;
  await draw();
}

async function draw() {
  if (!box) return;
  // All of it. The headline says "on the record", and it used to mean the
  // last thousand things that happened to anybody.
  const all = await wholeLog();
  campaign = await activeCampaign();
  const part = campaign ? forCampaign(all, campaign.id)
    : { events: all, untracked: 0, elsewhere: 0 };
  const events = filter.everything ? all : part.events;
  box.innerHTML = '';
  box.append(headlinePanel(events, part));
  box.append(threadsPanel(events));
  box.append(feedPanel(events));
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
  if (ev.type === 'faction_standing' && p.factionId) {
    const f = find('factions', p.factionId);
    if (f) return `${f.name}: standing ${p.value}`;
  }
  if ((ev.type === 'encounter_start' || ev.type === 'encounter_end') && p.difficulty) {
    return `${ev.summary}, ${p.unrated ? 'at least ' : ''}${p.difficulty} difficulty`;
  }
  return ev.summary || EVENT_TYPES[ev.type]?.label || ev.type;
}

/* ------------------------------------------------------------------ */

const names = () => new Map((getState().characters || [])
  .map((c) => [c.id, c.name || 'Unnamed']));

function headlinePanel(events, { untracked, elsewhere }) {
  const s = summarise(events);
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Story'));
  if (campaign && elsewhere) {
    // Said, and one tap away: a total that leaves things out must not look
    // like a total that lost them.
    panel.append(el('div', { class: 'btnrow', style: 'margin-bottom:8px' },
      ...[[false, campaign.name || 'This campaign'], [true, 'Everything']]
        .map(([all, label]) => el('button', {
          class: `act ${filter.everything === all ? '' : 'ghost'} small`,
          'aria-pressed': String(filter.everything === all),
          onClick: () => { filter.everything = all; draw(); },
        }, label))));
  }
  panel.append(el('h3', {}, s.total
    ? `${s.total} moments on the record`
    : 'Nothing on the record yet'));
  if (!s.total) {
    panel.append(el('p', { class: 'muted', style: 'font-size:14px;margin:0' },
      'Everything the party does - rolls, purchases, promises, journal '
      + 'lines - lands here with their name on it, live.'));
    return panel;
  }
  const stats = el('div', { class: 'grid stats' });
  const add = (k, v) => {
    const c = el('div', { class: 'stat' });
    c.append(el('div', { class: 'k' }, k));
    c.append(el('div', { class: 'v' }, String(v)));
    stats.append(c);
  };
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
  if (untracked) {
    panel.append(el('p', {
      class: 'muted', 'data-untracked': untracked, style: 'font-size:13px;margin:10px 0 0',
    }, untracked === s.total
      ? 'All of this is from before campaigns were tracked, so some of it may '
        + 'belong to another campaign.'
      : `From before campaigns were tracked: ${untracked}. Some may belong to `
        + 'another campaign. They are marked in the feed.'));
  }
  return panel;
}

function threadsPanel(events) {
  const threads = openThreads(events);
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Open threads'));
  if (!threads.length) {
    panel.append(el('p', { class: 'muted', style: 'margin:0' },
      'No dangling promises or unused secrets.'));
    return panel;
  }
  // The newest: an old campaign's twelve oldest promises are the ones
  // everybody has already forgotten on purpose.
  if (threads.length > 12) {
    panel.append(el('p', { class: 'muted', style: 'font-size:13px;margin:0 0 6px' },
      `The newest 12 of ${threads.length}.`));
  }
  for (const t of threads.slice(-12).reverse()) {
    const row = el('div', {
      style: 'display:flex;gap:10px;align-items:baseline;padding:5px 0;'
        + 'border-bottom:1px solid var(--etch)',
    });
    row.append(el('span', { class: 'chip' }, t.kind));
    row.append(el('span', { style: 'flex:1' }, t.summary || t.key || ''));
    panel.append(row);
  }
  return panel;
}

function feedPanel(events) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'The feed'));

  // Category chips + the notable toggle, same grammar as the Chronicle.
  const chips = el('div', { class: 'btnrow', style: 'margin-bottom:10px' });
  chips.append(el('button', {
    class: `act ${filter.cat === null ? '' : 'ghost'} small`,
    onClick: () => { filter.cat = null; draw(); },
  }, 'All'));
  for (const [cat, label] of Object.entries(CATEGORIES)) {
    chips.append(el('button', {
      class: `act ${filter.cat === cat ? '' : 'ghost'} small`,
      onClick: () => { filter.cat = cat; draw(); },
    }, label));
  }
  chips.append(el('button', {
    class: `act ${filter.notableOnly ? '' : 'ghost'} small`,
    onClick: () => { filter.notableOnly = !filter.notableOnly; draw(); },
  }, 'Notable only'));
  panel.append(chips);

  const who = names();
  let list = events;
  if (filter.cat) list = list.filter((ev) => ev.cat === filter.cat);
  if (filter.notableOnly) {
    list = list.filter((ev) => EVENT_TYPES[ev.type]?.notable);
  }
  const matching = list.length;
  list = list.slice(-200).reverse();
  if (matching > list.length) {
    panel.append(el('p', { class: 'muted', style: 'font-size:13px;margin:0 0 6px' },
      `The newest ${list.length} of ${matching}. The totals above count them all.`));
  }

  if (!list.length) {
    panel.append(el('div', { class: 'empty' }, 'Nothing matches this filter.'));
    return panel;
  }
  for (const ev of list) {
    const row = el('div', {
      style: 'display:flex;gap:10px;align-items:baseline;padding:4px 0;'
        + 'border-bottom:1px solid var(--etch);font-size:14px',
    });
    row.append(el('span', { class: 'mono muted', style: 'font-size:11px;width:52px' },
      String(ev.ts || '').slice(11, 16) || '--:--'));
    row.append(el('span', {
      class: 'mono', style: 'font-size:11px;min-width:80px',
    }, ev.characterId ? (who.get(ev.characterId) || '—') : '—'));
    row.append(el('span', { class: 'chip' }, ev.cat || '?'));
    row.append(el('span', { style: 'flex:1' }, storyLine(ev)));
    if (campaign && isUntracked(ev)) {
      row.append(el('span', {
        class: 'mono muted', style: 'font-size:11px',
        title: 'From before campaigns were tracked',
      }, 'untracked'));
    }
    panel.append(row);
  }
  return panel;
}
