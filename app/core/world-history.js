/**
 * A WORLD'S HISTORY - what the campaign remembers of one, and how its lines are
 * known again and put in few rows. The panel is modes/dm/worldhistory.js.
 *
 * ON THE CAMPAIGN is what was asked for, and not the answer: the same asking
 * gives the same history again.
 *
 *   campaign.worldHistory = { years, ends, seed, names: [the DM's own], rules,
 *                             mine?, mark?, land?, rulings?, did? }
 *
 * `mine` is true for a history of the campaign's own regions. `mark` is then
 * the server's short mark of the land it was made from, without the names: with
 * another one the regions have changed since. `land` is what the DM put right of
 * it (core/world-land.js). It may stand there alone, before anything was made.
 *
 * `rulings` is what the DM struck and stated of the history of their regions, in
 * the order they did: the years after follow from it, each time it is worked.
 *
 *   { id, do: 'strike', at, kind, subject, other, line }      it never happened
 *   { id, do: 'state', ago, subject, other }                  a war that did, so many years before the last
 *
 * One that no longer fits stays here until the DM takes it back, and does
 * nothing. `did` is what a kept line changed of the campaign (core/history-use.js).
 *
 * `ends` is the campaign's year that the last of them is. It is fixed when the
 * history is made: a line stays on its year when the campaign's day moves on.
 * `rules` is the name of the engine's rules then. NO PLAYER is sent any of it:
 * redact_campaign in tools/table.py.
 *
 * ON A KEPT LINE, a page of kind 'event':
 *
 *   page.fromHistory = { at, kind, subject, other, seed, names, line, secret?, mine?, who?, says?, why?, told? }
 *
 * `at` is the engine's own year. So a kept line is known by what it is, and not
 * by its date or its words, which the DM may change. With `mine` the subject and
 * the other are the ids of regions and factions, so a new name changes nothing.
 * Two more come with it. `who` is the ids of everybody the line names, and `says`
 * the server's mark of what it says of them. When the DM puts a size right, the
 * same two may make peace in the same year, and the other side has won: that is
 * another line.
 * `why` is the causes, which are for the DM, and `told` the campaign day on which
 * the players heard it as a rumour.
 * `line` is what the engine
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
export const MOST_RULED = 40;           // as in tools/world_bridge.py

const within = (n, least, most) => Number.isInteger(n) && n >= least && n <= most;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/** What this campaign asked for, or null: never, or nobody can read it. */
export function askedOf(campaign) {
  const h = campaign?.worldHistory;
  if (!isObject(h) || !within(h.years, 1, MOST_YEARS) || !within(h.ends, -MOST_DATE, MOST_DATE) || !within(h.seed, 0, MOST_SEED)
    || !Array.isArray(h.names) || h.names.length > MOST_NAMES || !h.names.every((n) => typeof n === 'string' && n.trim())) return null;
  return { years: h.years, ends: h.ends, seed: h.seed, names: [...h.names], rules: typeof h.rules === 'string' ? h.rules : '',
    ...(h.mine === true ? { mine: true, mark: typeof h.mark === 'string' ? h.mark : '' } : {}) };
}

/** The same out of an answer, to be saved. */
export const toKeep = (made) => ({ years: made.years, ends: made.ends, seed: made.seed, names: [...made.names], rules: made.rules,
  ...(made.mine ? { mine: true, mark: String(made.land || '') } : {}) });

/** Write it on the campaign. What the DM put right of the land stays, and what they struck and stated, and what a kept line changed. */
export function remember(c, keep, rulings = ruledOf(c)) {
  const { land = null, did = null } = isObject(c.worldHistory) ? c.worldHistory : {};
  c.worldHistory = { ...keep, ...(isObject(land) ? { land } : {}), ...(rulings.length ? { rulings } : {}), ...(Array.isArray(did) && did.length ? { did } : {}) };
}

const isId = (v, least = 1) => typeof v === 'string' && v.length >= least && v.length <= 100;
/** What the DM struck and stated, without what nobody can read. */
export const ruledOf = (campaign) => (Array.isArray(campaign?.worldHistory?.rulings) ? campaign.worldHistory.rulings : []).filter((r) => isObject(r) && isId(r.id) && isId(r.subject)
  && (r.do === 'strike' ? within(r.at, 1, MOST_YEARS) && typeof r.kind === 'string' && r.kind.trim() && isId(r.other, 0) : r.do === 'state' && within(r.ago, 0, MOST_YEARS) && isId(r.other)))
  .slice(0, MOST_RULED);
/** The same for the server, which needs no words. */
export const toRule = (rulings) => rulings.map(({ line: _line, ...r }) => r);

/** What can be struck (STRIKES in tools/world_bridge.py). A war of today is not: how the two stand is put right in place of it. */
const STRUCK = new Set(['war', 'battle', 'siege', 'taking', 'retreat', 'sickness', 'hunger', 'failed harvest']);
export const canStrike = (e, made) => made.mine === true && e.today !== true && e.stated !== true && (STRUCK.has(e.kind) || / ruined$/.test(e.kind));

/** The campaign's year of a line. */
export const yearOf = (line, made) => made.ends - made.years + line.year;

/** What is written on the page of a kept line. */
export const markOf = (e, made) => ({ at: e.at, kind: e.kind, subject: e.subject, other: e.other, seed: made.seed, names: [...made.names],
  line: e.line, ...(e.secret ? { secret: true } : {}), ...(made.mine ? { mine: true, who: [...(e.who || [])], says: e.says, ...(e.causes?.length ? { why: [...e.causes] } : {}) } : {}) });

const WHICH = ['at', 'kind', 'subject', 'other', 'seed', 'names'];
const alike = (had, e, made) => (had.mine === true) === (made.mine === true) && WHICH.every((k) => same(had[k], k in made ? made[k] : e[k]));
/** Of the made-up world the seed and the names say it all: there is no mark, and no need of one. */
const saysSo = (had, e, made) => made.mine !== true || had.says === e.says;

/** The page of this line, when it is on the timeline already. One kept before it had a mark is known by its words and year. */
export const keptAs = (pages, e, made) => pages.find((p) => (isObject(p.fromHistory)
  ? alike(p.fromHistory, e, made) && saysSo(p.fromHistory, e, made)
  : p.year === yearOf(e, made) && lineOf(p) === e.line));

/** The page of a line that was kept when the history told this same thing otherwise, or null. */
export const keptOtherwise = (pages, e, made) => pages.find((p) => isObject(p.fromHistory) && alike(p.fromHistory, e, made) && !saysSo(p.fromHistory, e, made)) || null;

/** The pages kept of this history whose line is not in it any more: the DM ruled, or the regions have changed. The small ones that are left out are still there. */
export function goneFrom(pages, made) {
  const quiet = new Set((made.quiet || []).map((q) => JSON.stringify(q)));
  return pages.filter((p) => {
    const h = p.fromHistory;
    if (!isObject(h) || h.mine !== true || made.mine !== true || h.seed !== made.seed || p._error) return false;
    return !made.events.some((e) => alike(h, e, made) && saysSo(h, e, made)) && !quiet.has(JSON.stringify([h.at, h.kind, h.subject, h.other, h.says]));
  });
}

/** Written by the engine, and not changed by the DM since. */
export const isEngines = (page) => isObject(page?.fromHistory) && lineOf(page) === page.fromHistory.line;

/** A kept line that says what only the DM should know. */
export const isSecret = (page) => isObject(page?.fromHistory) && page.fromHistory.secret === true;

const LETTER = /[\p{L}\p{N}]/u;
/** `text` without `name` where it stands as words of its own, or null where it does not. */
function without(text, name) {
  let out = '';
  let from = 0;
  let found = false;
  for (let at = text.indexOf(name); at >= 0; at = text.indexOf(name, at + name.length)) {
    const [before, after] = [[...text.slice(0, at)].at(-1), [...text.slice(at + name.length, at + name.length + 2)][0]];
    if ((before && LETTER.test(before)) || (after && LETTER.test(after))) continue;
    out += `${text.slice(from, at)}\n`;
    from = at + name.length;
    found = true;
  }
  return found ? out + text.slice(from) : null;
}
const plain = (v) => String(v ?? '').normalize('NFC').toLowerCase().replace(/\s+/g, ' ').trim();

/**
 * The factions and regions in a kept line that no player has heard of, by its text
 * and by what the engine said it is about: [{ what: 'faction' | 'region', name }].
 * Which they are is as in tools/table.py, redact_campaign and region_hidden. The
 * ids find one that has another name by now, which the line does not say. One that
 * is gone from the campaign is { what: 'gone' }: nobody can tell any more.
 */
export function unheardIn(page, campaign) {
  if (!isObject(page?.fromHistory) || !campaign) return [];
  const rows = [...(campaign.factions || []).filter(isObject).map((f) => ({ what: 'faction', id: f.id, name: f.name, hidden: !f.public })),
    ...(campaign.regions || []).filter(isObject).map((r) => ({ what: 'region', id: r.id, name: r.name, hidden: r.shown === false && r.id !== campaign.currentRegionId }))];
  const { mine, who, subject, other } = page.fromHistory;
  const whole = Array.isArray(who) ? who : [];
  const about = mine === true ? [subject, other, ...whole] : [];
  let text = plain(lineOf(page));
  const named = new Set();
  // The longest first, and of two of one name the one they know: "Salt March" is not a hidden "Salt".
  for (const x of [...rows].sort((a, b) => plain(b.name).length - plain(a.name).length || a.hidden - b.hidden)) {
    const rest = plain(x.name) ? without(text, plain(x.name)) : null;
    if (rest === null) continue;
    text = rest;
    named.add(x);
  }
  const gone = mine === true && isEngines(page) && whole.some((id) => !rows.some((x) => x.id === id));
  return [...rows.filter((x) => x.hidden && (named.has(x) || about.includes(x.id))).map(({ what, name }) => ({ what, name: String(name || '').trim() || 'No name' })),
    ...(gone ? [{ what: 'gone', name: '' }] : [])];
}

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
const built = (towns, all, who = 'towns') => (n, kinds, places) => {
  const what = [...kinds].map((k) => BUILT[k.split(' ')[0]] || 'other buildings');
  return what.length === 1 && places === n ? `${n} ${who} ${towns} ${what[0]}` : `${n} ${all}: ${what.slice(0, 3).join(', ')}${what.length > 3 ? ' and more' : ''}`;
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
/** Of the DM's own regions fewer kinds are told, and in other words (tools/world_bridge.py). One of them may be a kingdom, and is no town. */
const GREAT_MINE = { ...GREAT, taking: counted('time a region opened its gates', 'times a region opened its gates') };
const OTHER_MINE = { ...OTHER, raised: built('raised', 'buildings were raised', 'regions'), ruined: built('lost their', 'buildings fell to ruin', 'regions'),
  mended: built('raised again their', 'buildings were raised again', 'regions'), storm: counted('great storm', 'great storms'),
  learning: counted('age of learning began', 'ages of learning began'), opened: counted('time the way to other lands was opened', 'times the way to other lands was opened'),
  food: counted('change in who feeds whom', 'changes in who feeds whom'), people: counted('time land was left or settled', 'times land was left or settled') };
const FAMILY_MINE = { ...FAMILY, colonial: 'learning', ships: 'opened', 'food from abroad': 'food', 'trade cut': 'food', leaving: 'people', settled: 'people', emptied: 'people' };
const familyOf = (kinds) => (kind) => (Object.hasOwn(kinds, kind) ? kinds[kind] : /^\w+ (raised|ruined|mended)$/.exec(kind)?.[1] || 'other');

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

/** { great, rest }, the rows of both. `mine` is a history of the DM's own regions. */
export function folded(events, mine = false) {
  const [great, other, family] = mine ? [GREAT_MINE, OTHER_MINE, FAMILY_MINE] : [GREAT, OTHER, FAMILY];
  return {
    great: rowsOf(events.filter((e) => e.rank === 1), 'great', (kind) => kind,
      (kind, all) => (Object.hasOwn(great, kind) ? great[kind](all.length) : `${all.length} great events of one kind`)),
    rest: rowsOf(events.filter((e) => e.rank !== 1), 'rest', familyOf(family), (key, all) => other[key](all.length, new Set(all.map((e) => e.kind)), new Set(all.map((e) => e.subject)).size)),
  };
}
