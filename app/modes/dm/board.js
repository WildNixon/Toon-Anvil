/**
 * The chart board: which questions the charts answer, and which of them the
 * players see.
 *
 * It is one list on the campaign (`campaign.board`), cleaned by boardOf() in
 * core/chartdata.js. What a player receives of it is decided by the server
 * (player_board() in tools/table.py), from the same record. This screen says
 * beforehand what that will be; it is not what keeps a secret.
 */

import { el, toast, whenTyped } from '../../core/store.js';
import {
  METRICS, RANGES, boardOf, buildMetric, isRange, newEntry, nightsOf, rangeLabel,
} from '../../core/chartdata.js';
import { forCampaign } from '../../core/events.js';
import { draw } from '../../ui/charts/index.js';

// Somebody on another screen asked for the board: the Deck brings it into view.
let wanted = false;
export function openBoard() { wanted = true; }
export function boardWanted() { const was = wanted; wanted = false; return was; }

// Whose settings are open, on this screen. Not a <details>: the button is one
// of a row of buttons and its panel is under the chart.
const open = new Set();

const FORM_WORDS = {
  flasks: 'Flasks', dials: 'Clock faces', bars: 'Bars', lines: 'Lines over the days',
  diverging: 'Bars, hostile to friendly', columns: 'Columns', histogram: 'Columns, one a face',
};

const SUBJECTS = {
  heroes: { all: 'Every hero', from: (d) => d.heroes },
  factions: { all: 'Every faction', from: (d) => d.campaign.factions || [], secret: 'faction' },
  clocks: { all: 'Every clock', from: (d) => (d.campaign.clocks || []).map((c) => ({ ...c, name: c.label })),
    secret: 'clock' },
  regions: { all: 'Every region', from: (d) => d.campaign.regions || [] },
};

const titleOf = (e) => e.title || METRICS[e.metric].question;
const list = (names) => (names.length < 2 ? names.join('')
  : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`);

/**
 * What the players will make of a chart that is on: '' when they get what the
 * DM sees, or a sentence. The server's own rules, said in advance.
 */
export function playerCaveat(entry, campaign) {
  const metric = METRICS[entry.metric];
  const hidden = [...(campaign.clocks || []).map((c) => ({ ...c, name: c.label })), ...(campaign.factions || [])]
    .filter((x) => !x.public);
  const words = entry.title.toLowerCase();
  if (hidden.some((x) => x.name && words.includes(String(x.name).trim().toLowerCase()))) {
    return 'The title names something the players may not know of, so they are not sent this chart.';
  }
  const kind = SUBJECTS[metric.subject]?.secret;
  if (!kind) return '';
  const things = SUBJECTS[metric.subject].from({ campaign });
  const mine = things.filter((x) => entry.who === 'all' || entry.who.includes(x.id));
  const secret = mine.filter((x) => !x.public);
  if (!secret.length) return '';
  if (entry.who !== 'all') return `It names a ${kind} the players do not know of, so they are not sent this chart.`;
  if (secret.length === mine.length) return `Every ${kind} is still secret, so the players get an empty chart.`;
  return `The players get it without ${list(secret.map((x) => x.name))}.`;
}

/**
 * @param {object} d  campaign, heroes, events, encounter; save(board) to keep
 *   a new list; redraw(); edits(entry), what the chart may change, or null
 */
export function boardPanel(d) {
  const board = boardOf(d.campaign, { seat: 'dm' });
  const panel = el('section', { class: 'panel rivets board', id: 'chart-board' });
  panel.append(el('span', { class: 'lvl' }, 'Chart board'),
    el('h3', { tabindex: '-1' }, 'Charts for the players'));

  const shown = board.filter((e) => e.shown);
  panel.append(el('p', { class: `board-now${shown.length ? ' is-on' : ''}`, role: 'status' },
    shown.length ? `The players see ${shown.length === 1 ? 'one chart' : `${shown.length} charts`}: ${
      list(shown.map(titleOf))}.`
      : 'The players see none of these. Turn one on when you want it on their phones.'));

  const grid = el('div', { class: 'board-grid' });
  board.forEach((entry, i) => grid.append(card(d, board, entry, i)));
  panel.append(grid);
  if (!board.length) panel.append(el('p', { class: 'empty' }, 'No charts here. Pick a question and add one.'));
  panel.append(adder(d, board));
  return panel;
}

function adder(d, board) {
  const pick = el('select', { 'aria-label': 'Question for a new chart', 'data-keep': 'board:new' });
  for (const [id, m] of Object.entries(METRICS)) {
    pick.append(el('option', { value: id }, `${m.question}${m.playerSafe ? '' : ' (only you)'}`));
  }
  return el('div', { class: 'board-add' }, el('label', {}, 'Ask another question', pick),
    el('button', {
      class: 'act', onClick: async () => {
        const entry = newEntry(pick.value);
        open.add(entry.id);
        await d.save((now) => [...now, entry]);
        document.querySelector(`[data-entry="${entry.id}"] [data-title]`)?.focus();
      },
    }, 'Add the chart'));
}

function card(d, board, entry, i) {
  const metric = METRICS[entry.metric];
  const name = titleOf(entry);
  const change = (patch) => d.save((now) => now.map((e) => (e.id === entry.id ? { ...e, ...patch } : e)));
  const node = el('article', { class: `board-card${entry.shown ? ' is-shown' : ''}`, 'data-entry': entry.id });

  const edit = d.edits(entry);
  let figure;
  try {
    figure = draw(buildMetric(entry.metric, d.events, {
      campaign: d.campaign, heroes: d.heroes, encounter: d.encounter, seat: 'dm',
      form: entry.form, who: entry.who, range: entry.range, title: entry.title,
    }), { id: `board-${entry.id}`, ...(edit ? { edit } : {}) });
  } catch (err) {
    console.error(err);
    figure = el('p', { class: 'chart-empty' }, 'This chart could not be drawn.');
  }
  node.append(figure);

  const bar = el('div', { class: 'board-bar' });
  if (metric.playerSafe) {
    bar.append(el('button', {
      class: 'switch', role: 'switch', type: 'button', 'aria-checked': String(entry.shown),
      'aria-label': `Show the players: ${name}`, 'data-keep': `board:show:${entry.id}`,
      onClick: async () => {
        await change({ shown: !entry.shown });
        toast(entry.shown ? `${name} is off the players' phones` : `The players can see: ${name}`, 'ok');
      },
    }, 'Show the players'));
  } else {
    bar.append(el('span', { class: 'board-private' }, 'Only for you. This one cannot be shown.'));
  }
  const isOpen = open.has(entry.id);
  const settings = el('div', { class: 'board-set', hidden: !isOpen });
  const toggle = el('button', {
    class: 'act ghost small', 'aria-expanded': String(isOpen), 'data-keep': `board:set:${entry.id}`,
    'aria-label': `Change the chart: ${name}`,
    onClick: () => {
      const now = !open.has(entry.id);
      if (now) open.add(entry.id); else open.delete(entry.id);
      settings.hidden = !now;
      toggle.setAttribute('aria-expanded', String(now));
    },
  }, 'Change');
  const move = (to) => {
    const past = board[to].id;
    return d.save((now) => {
      const next = now.filter((e) => e.id !== entry.id);
      const at = next.findIndex((e) => e.id === past);
      const me = now.find((e) => e.id === entry.id);
      if (!me || at < 0) return now;
      next.splice(to > i ? at + 1 : at, 0, me);
      return next;
    });
  };
  const step = (label, to) => {
    const off = to < 0 || to >= board.length;
    // Not `disabled`: the one that reached the end keeps the focus.
    return el('button', {
      class: 'act ghost small', 'aria-label': `Move ${label}: ${name}`, 'aria-disabled': String(off),
      'data-keep': `board:${label}:${entry.id}`, onClick: () => (off ? null : move(to)),
    }, label === 'earlier' ? 'Earlier' : 'Later');
  };
  bar.append(el('span', { class: 'board-steps' }, step('earlier', i - 1), step('later', i + 1), toggle));
  node.append(bar);
  const caveat = entry.shown && playerCaveat(entry, d.campaign);
  if (caveat) node.append(el('p', { class: 'board-caveat' }, caveat));

  fill(settings, { d, entry, metric, change, remove: () => {
    open.delete(entry.id);
    return d.save((now) => now.filter((e) => e.id !== entry.id));
  } });
  node.append(settings);
  return node;
}

const labelled = (label, control) => el('label', { class: 'board-field' }, label, control);

function options(select, pairs, value) {
  for (const [v, label] of pairs) select.append(el('option', { value: v, selected: v === value }, label));
  return select;
}

function fill(box, { d, entry, metric, change, remove }) {
  const question = options(el('select', { 'aria-label': 'Question', 'data-keep': `board:question:${entry.id}` }),
    Object.entries(METRICS).map(([id, m]) => [id, `${m.question}${m.playerSafe ? '' : ' (only you)'}`]), entry.metric);
  question.addEventListener('change', () => {
    const next = METRICS[question.value];
    // The names picked are of another kind of thing now.
    change({ metric: question.value, form: next.forms[0],
      who: next.subject === metric.subject ? entry.who : 'all', shown: entry.shown && next.playerSafe });
  });
  box.append(labelled('Question', question));

  const title = el('input', { type: 'text', maxlength: '80', placeholder: metric.question,
    value: entry.title, 'data-title': '', 'data-keep': `board:title:${entry.id}` });
  whenTyped(title, (text) => change({ title: text }));
  box.append(labelled('Title', title));

  if (metric.forms.length > 1) {
    const form = options(el('select', { 'data-keep': `board:form:${entry.id}` }), metric.forms.map((f) => [f, FORM_WORDS[f] || f]), entry.form);
    form.addEventListener('change', () => change({ form: form.value }));
    box.append(labelled('Drawn as', form));
  }
  if (metric.timed) {
    const nights = nightsOf(forCampaign(d.events, d.campaign.id).events).map(({ n }) => `night:${n}`);
    // A night chosen before the log was cut short is still what was chosen.
    if (!Object.hasOwn(RANGES, entry.range) && isRange(entry.range) && !nights.includes(entry.range)) nights.push(entry.range);
    const range = options(el('select', { 'data-keep': `board:range:${entry.id}` }), [...Object.keys(RANGES), ...nights.reverse()]
      .map((r) => [r, rangeLabel(r)]), entry.range);
    range.addEventListener('change', () => change({ range: range.value }));
    box.append(labelled('Nights', range));
  }
  const subject = SUBJECTS[metric.subject];
  if (subject) {
    const things = subject.from(d);
    const picked = entry.who === 'all' ? null : new Set(entry.who);
    const who = el('div', { class: 'board-who', role: 'group', 'aria-label': 'Whose numbers' },
      el('button', { class: 'pick', type: 'button', 'aria-pressed': String(!picked),
        'data-keep': `board:who:${entry.id}:all`, onClick: () => change({ who: 'all' }) }, subject.all));
    for (const x of things) {
      who.append(el('button', { class: 'pick', type: 'button', 'aria-pressed': String(Boolean(picked?.has(x.id))),
        'data-keep': `board:who:${entry.id}:${x.id}`,
        onClick: () => {
          const next = new Set(picked || []);
          if (next.has(x.id)) next.delete(x.id); else next.add(x.id);
          change({ who: next.size ? [...next] : 'all' });
        } }, x.name || 'Unnamed'));
    }
    box.append(el('div', { class: 'board-field is-wide' }, el('span', {}, 'Whose numbers'), who));
  }
  box.append(el('div', { class: 'btnrow is-wide' }, el('button', { class: 'act ghost small',
    'aria-label': `Remove the chart: ${titleOf(entry)}`, onClick: remove }, 'Remove the chart')));
}
