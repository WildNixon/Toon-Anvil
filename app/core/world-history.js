/**
 * A WORLD'S HISTORY - what the campaign remembers of one, and how its lines are
 * known again and put in few rows. The panel is modes/dm/worldhistory.js.
 *
 * ON THE CAMPAIGN is what was asked for, and not the answer: the same asking
 * gives the same history again.
 *
 *   campaign.worldHistory = { years, ends, seed, names: [the DM's own], rules }
 *
 * `ends` is the campaign's year that the last of them is. It is fixed when the
 * history is made: a line stays on its year when the campaign's day moves on.
 * `rules` is the name of the engine's rules then. NO PLAYER is sent any of it:
 * redact_campaign in tools/table.py.
 *
 * ON A KEPT LINE, a page of kind 'event':
 *
 *   page.fromHistory = { at, kind, subject, other, seed, names, line, secret? }
 *
 * `at` is the engine's own year. So a kept line is known by what it is, and not
 * by its date or its words, which the DM may change. `line` is what the engine
 * said: while the page still says it, it is not the DM's own writing. It is the
 * DM's alone: redact_page sends named fields, and this is none of them. Lines
 * kept before there was one have none, and nobody writes it on them.
 */

import { isObject } from './store.js';
import { lineOf } from './timeline.js';

export const MOST_YEARS = 1600;
export const MOST_SEED = 2 ** 31 - 1;
export const MOST_DATE = 9999999;
const MOST_NAMES = 8;

const within = (n, least, most) => Number.isInteger(n) && n >= least && n <= most;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/** What this campaign asked for, or null: never, or nobody can read it. */
export function askedOf(campaign) {
  const h = campaign?.worldHistory;
  if (!isObject(h) || !within(h.years, 1, MOST_YEARS) || !within(h.ends, -MOST_DATE, MOST_DATE) || !within(h.seed, 0, MOST_SEED)
    || !Array.isArray(h.names) || h.names.length > MOST_NAMES || !h.names.every((n) => typeof n === 'string' && n.trim())) return null;
  return { years: h.years, ends: h.ends, seed: h.seed, names: [...h.names], rules: typeof h.rules === 'string' ? h.rules : '' };
}

/** The same out of an answer, to be saved. */
export const toKeep = (made) => ({ years: made.years, ends: made.ends, seed: made.seed, names: [...made.names], rules: made.rules });

/** The campaign's year of a line. */
export const yearOf = (line, made) => made.ends - made.years + line.year;

/** What is written on the page of a kept line. */
export const markOf = (e, made) => ({ at: e.at, kind: e.kind, subject: e.subject, other: e.other, seed: made.seed, names: [...made.names],
  line: e.line, ...(e.secret ? { secret: true } : {}) });

const WHICH = ['at', 'kind', 'subject', 'other', 'seed', 'names'];

/** The page of this line, when it is on the timeline already. One kept before it had a mark is known by its words and year. */
export const keptAs = (pages, e, made) => pages.find((p) => (isObject(p.fromHistory)
  ? WHICH.every((k) => same(p.fromHistory[k], k in made ? made[k] : e[k]))
  : p.year === yearOf(e, made) && lineOf(p) === e.line));

/** Written by the engine, and not changed by the DM since. */
export const isEngines = (page) => isObject(page?.fromHistory) && lineOf(page) === page.fromHistory.line;

/** A kept line that says what only the DM should know. */
export const isSecret = (page) => isObject(page?.fromHistory) && page.fromHistory.secret === true;

/* ------------------------------------------------------------------ */
/* many lines in few rows                                              */
/* ------------------------------------------------------------------ */

const ROWS = 12;             // of the great events, and again of the rest: no more at first sight
const OFTEN = 3;
const WAR = new Set(['war', 'taking', 'peace', 'fight']);

const counted = (one, many) => (n) => `${n} ${n === 1 ? one : many}`;

/** What many great lines of one kind are called. Each kind is a row of its own. */
const GREAT = {
  war: counted('war began', 'wars began'), peace: counted('war ended', 'wars ended'), taking: counted('time a town was taken', 'times a town was taken'),
  'failed harvest': counted('harvest went on failing', 'harvests went on failing'), sickness: counted('great sickness', 'great sicknesses'),
  'house ends': counted('ruling house ended', 'ruling houses ended'), yard: counted('realm raised its first great shipyard', 'realms raised their first great shipyard'),
  'lesser craft': counted('realm found a craft that needs no Waste', 'realms found a craft that needs no Waste'),
};

/** What many of the other lines are called, by what they are about: the engine has some forty kinds. */
const BUILT = { walls: 'walls', academy: 'academies', yard: 'great shipyards', market: 'markets', granary: 'granaries', temple: 'temples', harbour: 'harbours', workshop: 'workshops' };
/** A town can lose its walls twice, and is one town. */
const built = (towns, all) => (n, kinds, places) => {
  const what = [...kinds].map((k) => BUILT[k.split(' ')[0]] || 'other buildings');
  return what.length === 1 && places === n ? `${n} towns ${towns} ${what[0]}` : `${n} ${all}: ${what.slice(0, 3).join(', ')}${what.length > 3 ? ' and more' : ''}`;
};
const OTHER = {
  raised: built('raised', 'buildings were raised'), ruined: built('lost their', 'buildings fell to ruin'),
  mended: built('raised again their', 'buildings were raised again'),
  harvest: counted('bad harvest', 'bad harvests and hungry years'), storm: counted('great storm', 'great storms, on land and at sea'),
  sickness: counted('sickness', 'sicknesses'), marriage: counted('marriage between houses', 'marriages between houses'),
  head: counted('change at the head of a house', 'changes at the head of a house'), blood: counted('child of the old blood', 'children of the old blood'),
  craft: counted('new craft or age of a realm', 'new crafts and ages of the realms'), road: counted('new road or digging', 'new roads and diggings in the Waste'),
  fight: counted('battle or siege', 'battles and sieges'), choice: counted('choice of a realm', 'choices of the realms'), other: counted('other line', 'other lines'),
};
const FAMILY = {
  'failed harvest': 'harvest', hunger: 'harvest', 'food from abroad': 'harvest', 'dust surge': 'storm', 'great gathering': 'storm', 'ships lost': 'storm',
  sickness: 'sickness', marriage: 'marriage', 'head falls': 'head', 'head ends': 'head', 'house in trust': 'head', 'house thins': 'head', 'seat passes': 'head',
  'house rises': 'head', 'why a head fell': 'head', 'old blood returns': 'blood', colonial: 'craft', refining: 'craft', ships: 'craft', fleet: 'craft',
  'lesser craft': 'craft', route: 'road', delvers: 'road', battle: 'fight', siege: 'fight', retreat: 'fight', 'claim pressed': 'fight', choice: 'choice',
};
const familyOf = (kind) => (Object.hasOwn(FAMILY, kind) ? FAMILY[kind] : /^\w+ (raised|ruined|mended)$/.exec(kind)?.[1] || 'other');

/** Lines as rows, in order of years: { line } or { key, lines, words }. What comes often is one row, and so is more when there are too many. */
function rowsOf(lines, part, groupOf, wordsOf) {
  const groups = new Map();
  for (const e of lines) { const key = groupOf(e.kind); if (!groups.has(key)) groups.set(key, []); groups.get(key).push(e); }
  // Wars are what a DM looks for: they are folded last.
  const order = [...groups].sort(([a, x], [b, y]) => WAR.has(a) - WAR.has(b) || y.length - x.length);
  const shut = new Set(order.filter(([key, all]) => all.length >= OFTEN && !WAR.has(key)).map(([key]) => key));
  const count = () => order.reduce((n, [key, all]) => n + (shut.has(key) ? 1 : all.length), 0);
  for (const [key, all] of order) if (count() > ROWS && all.length > 1) shut.add(key);
  const rows = order.flatMap(([key, all]) => (shut.has(key) ? [{ key: `${part}:${key}`, lines: all, words: wordsOf(key, all) }] : all.map((line) => ({ line }))));
  const first = (r) => r.line || r.lines[0];
  return rows.sort((a, b) => first(a).at - first(b).at || lines.indexOf(first(a)) - lines.indexOf(first(b)));
}

/** { great, rest }, the rows of both. */
export const folded = (events) => ({
  great: rowsOf(events.filter((e) => e.rank === 1), 'great', (kind) => kind,
    (kind, all) => (Object.hasOwn(GREAT, kind) ? GREAT[kind](all.length) : `${all.length} great events of one kind`)),
  rest: rowsOf(events.filter((e) => e.rank !== 1), 'rest', familyOf, (key, all) => OTHER[key](all.length, new Set(all.map((e) => e.kind)), new Set(all.map((e) => e.subject)).size)),
});
