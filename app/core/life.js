/**
 * LIFE - where a campaign stands, and the one thing to do next.
 *
 *   bring-in    a book is being read, or lies there and is not in yet
 *   get-ready   before the first session: what the book leaves open, the players
 *   play        from the first session on, before, during and after each
 *   wind-down   the DM said it is finished
 *   put-away    the DM put it away
 *
 * The first three are WORKED OUT, each time, from what is there. They are saved
 * nowhere, so they cannot fall out of step with it. The last two are the DM's
 * word, on the campaign:
 *
 *   campaign.life  = { finishedAt?, putAwayAt?,
 *                      fates?: [{ to: { kind, id }, name, words, shown }],
 *                      lastWord?, kept?, skip?: [the steps of ENDING left out],
 *                      fileAt?, fileMark? }
 *
 * `putAwayAt`, `fileAt` and `fileMark` are written by the server alone
 * (tools/ending.py). Which of the five things of the end are done is worked out
 * in winding() below. Beside it on the campaign is which sections of a book the DM filed, and as what:
 *
 *   campaign.filed = [{ book, id, as, ref }]     `id` is sectionId() below
 *
 * A PLAYER IS SENT NEITHER, but for this: of a campaign that is finished, once
 * `kept` is on, the last word and the fates that are `shown`. player_life() in
 * tools/table.py puts that together, and it says { over, lastWord, fates }.
 *
 * Pure: ui/life-row.js draws what lifeOf() says, and does what it names.
 */

import { HOLES, TABS, chapterOf, adventuresIn, draftsOf, noticedWaits, isTab, openGaps, opensOn, scenesIn, sceneWith, sceneOf, screenOf } from './screen.js';
import { isObject } from './store.js';
import { longHash } from './pages.js';

export const STEPS = [['bring-in', 'Bring in'], ['get-ready', 'Get ready'], ['play', 'Play'], ['wind-down', 'Wind down'], ['put-away', 'Put away']];

const list = (x) => (Array.isArray(x) ? x : []);

/* ---- the end of it ---- */

/** The five things of "Wind down", in order. Each can be left out. */
export const ENDING = ['closed', 'fates', 'word', 'kept', 'file'];
export const FATE_LONG = 600;
export const WORD_LONG = 8000;
const said = (x) => typeof x === 'string' && x.trim() !== '';
export const endOf = (campaign) => (isObject(campaign?.life) ? campaign.life : {});
/** What the DM wrote about somebody: { to, name, words, shown }. A damaged one is none. */
export const fatesOf = (campaign) => list(endOf(campaign).fates).filter((f) => isObject(f) && isObject(f.to) && said(f.to.id) && said(f.words));
const sameEnd = (a, b) => a?.kind === b.kind && a?.id === b.id;
export const fateFor = (campaign, to) => fatesOf(campaign).find((f) => sameEnd(f.to, to)) || null;

/** Write down what became of one of them, on the campaign as it is saved now. Without words there is none. It may run twice. */
export function setFate(campaign, { to, name, words, shown }) {
  const life = endOf(campaign);
  const one = { to: { kind: to.kind, id: to.id }, name: String(name || '').slice(0, 120), words: String(words || '').trim().slice(0, FATE_LONG), shown: shown === true };
  const at = list(life.fates).findIndex((f) => sameEnd(f?.to, to));
  const fates = [...list(life.fates)];
  if (at < 0) fates.push(one); else fates[at] = one;
  campaign.life = { ...life, fates: fates.filter((f) => said(f?.words)) };
}

/** The five, each { id, done, left }. `left`: the DM went on without it. `ended`: the last evening's recap waits. */
export function winding(campaign, { open = false, ended = false } = {}) {
  const life = endOf(campaign);
  const done = { closed: !open && !ended, fates: fatesOf(campaign).length > 0, word: said(life.lastWord), kept: life.kept === true, file: said(life.fileAt) };
  return ENDING.map((id) => ({ id, done: done[id], left: !done[id] && list(life.skip).includes(id) }));
}

/**
 * Whose end matters: [{ to, name, kind, known, matters, had }], by how much the campaign has of them. Who has a
 * line already (`had`) stays where they are: a list that is sorted anew while somebody writes in it moves under
 * their hands. `people` are the campaign's. `known`: the players know there is such a one.
 */
export function whoMattered(campaign, people) {
  const ends = new Map();
  const tie = (kind, id) => ends.set(`${kind}/${id}`, (ends.get(`${kind}/${id}`) || 0) + 1);
  const all = [...people.filter((p) => p?.id && !p._error).map((r) => ({ kind: 'people', r })), ...list(campaign?.factions).filter((f) => isObject(f) && f.id).map((r) => ({ kind: 'factions', r }))];
  for (const { kind, r } of all) for (const t of list(r.ties)) if (isObject(t?.to)) { tie(kind, r.id); tie(t.to.kind, t.to.id); }
  const weight = ({ kind, r }) => (ends.get(`${kind}/${r.id}`) || 0) + (kind === 'people'
    ? (r.firstMet || r.met ? 3 : 0) + Math.min(3, Math.abs(Number(r.disposition) || 0)) : (r.public ? 3 : 0) + Math.min(3, Math.abs(Number(r.standing) || 0)));
  return all.map((x, i) => ({ to: { kind: x.kind, id: x.r.id }, name: x.r.name || 'No name', kind: x.kind, known: x.kind === 'people' ? x.r.shown !== false : x.r.public === true, matters: weight(x), i }))
    .map((x) => ({ ...x, had: Boolean(fateFor(campaign, x.to)) }))
    .sort((a, b) => b.matters - a.matters || a.i - b.i).map(({ i, ...x }) => x);
}

/* ---- what came in out of a book ---- */

export const sectionId = (s) => longHash(`${s.title}\n${s.body}`);
/** What the DM filed out of this book: id -> { as, ref }. */
export const filedOf = (campaign, book) => new Map(list(campaign?.filed).filter((f) => isObject(f) && f.book === book).map((f) => [f.id, f]));
/** Write one down, on the campaign as it is saved now. It may run twice. */
export function keepFiled(campaign, { book, id, as, ref }) {
  campaign.filed = [...list(campaign.filed).filter((f) => !(isObject(f) && f.book === book && f.id === id)), { book, id, as, ref }];
}

/** Is anything of a book in this campaign? `pages` are its own. */
export const broughtIn = (campaign, pages) => adventuresIn(pages).length > 0 || list(campaign?.regions).length > 0 || list(campaign?.filed).length > 0;

/**
 * The book to look through next, for the row and for Main alike: the one that
 * was read last (`found`, core/books-read.js), and else the one the campaign was
 * begun from, while nothing of it is in. `own` says that it is that one.
 */
export function bookNext(campaign, pages, found = null) {
  const own = campaign?.sourceSlug && !broughtIn(campaign, pages) ? { doc: campaign.sourceSlug, name: campaign.sourceName || campaign.sourceSlug } : null;
  if (found && found.doc !== own?.doc) return { ...found, own: false };
  return own && { ...found, ...own, own: true };
}

/* ---- the scene that is played next ---- */

/** Its scenes, the one the screen is at, and the chapter that one is in. */
function whereAt(campaign, pages) {
  const at = screenOf(campaign);
  const { scenes } = scenesIn(pages, at.root);
  const scene = sceneWith(scenes, at.scene) || scenes[0] || null;
  const top = scene ? chapterOf(scenes, scene.id) : null;
  return { scenes, scene, chapter: top ? scenes.filter((p) => chapterOf(scenes, p.id) === top) : [] };
}

/** What is open in the chapter played next: in this scene first, and then in the first one that has something. */
function openNext({ scene, chapter }) {
  for (const page of [scene, ...chapter.filter((p) => p !== scene)].filter(Boolean)) {
    const open = openGaps(page);
    if (open.length) return { page, open, drafts: open.filter((g) => draftsOf(page).some((d) => d.id === g.id)) };
  }
  return null;
}

/* ---- the one next thing ---- */

const next = (words, button, does, more = {}) => ({ words, button, does, ...more });
const named = (page) => page.name || 'the scene';
const things = (n) => `${n} open thing${n === 1 ? '' : 's'}`;

function bringing({ campaign, pages, reading, found }) {
  if (reading) return next(`${reading.name || 'a book'} is being read${reading.pages ? `, page ${reading.page || 1} of ${reading.pages}` : ''}`, 'See how far', 'reading');
  const book = bookNext(campaign, pages, found);
  return next(`look through ${book?.name ? book.name.replace(/\.pdf$/i, '') : 'the book'}`, 'Look through', 'book', { book });
}

function readying(at, where) {
  // Only the chapter played next has to be ready. It comes first: the players can wait, and it cannot.
  const gaps = openNext(where);
  if (gaps) {
    const { page, open, drafts } = gaps;
    // A draft is the model's word, and only the DM's own press keeps it.
    if (drafts.length === open.length) return next(`look at ${drafts.length} draft${drafts.length === 1 ? '' : 's'} for ${named(page)}`, 'Look at them', 'drafts', { scene: page.id, tab: open[0].tab });
    return next(`fill ${things(open.length - drafts.length)} in ${named(page)}`, open.length - drafts.length === 1 ? 'Fill it' : 'Fill them', 'fill', { scene: page.id });
  }
  const noted = [where.scene, ...where.chapter].find((p) => p && noticedWaits(p).length);
  if (noted) {
    const notes = noticedWaits(noted);
    return next(`read ${notes.length} note${notes.length === 1 ? '' : 's'} on ${named(noted)}`, 'Look at them', 'drafts', { scene: noted.id, tab: HOLES[notes[0].kind].tab });
  }
  if (!at.table.open) return next('ask the players in', 'Open the table', 'host');
  if (!at.players) return next('give the players the code', 'Show the code', 'code');
  return next(`${at.players === 1 ? 'one player is' : `${at.players} players are`} in`, 'Start the session', 'start');
}

const KIND = { fight: 'a fight', road: 'a road', talk: 'a talk', explore: 'a place to look around' };
/** What the scene is, in words. Where the DM chose its tab, that tab is what counts, and not what the book makes of it. */
const sort = (scene, read) => (opensOn(scene, read) === opensOn({ ...scene, run: null }, read) ? `the scene is ${KIND[read.kind]}` : `the scene is played on ${TABS[opensOn(scene, read)]}`);

function playing(at, { scenes, scene }) {
  const { fight, tab } = at;
  if (fight.on) return next(`${fight.who || 'the next one'}'s turn`, 'Next turn', 'turn');
  const read = scene && sceneOf(scene);
  const opens = scene && opensOn(scene, read);
  const fought = Boolean(scene) && fight.done === scene.id;
  const fights = opens === 'combat' && !fought;
  // The foes come first: with only the heroes in, it would be a fight against nobody.
  if (fights && fight.wait && isTab(tab)) return next(sort(scene, read), 'Bring the foes in', 'foes');
  if (fight.foes) return next(`${fight.in} in the fight, and nobody has rolled`, 'Start the fight', 'fight');
  if (!scene) return next('there is no scene. End the evening when you are done', 'Close the table', 'close');
  if (!isTab(tab) || (tab !== opens && !fought)) return next(sort(scene, read), `Open ${TABS[opens]}`, 'tab', { tab: opens });
  // A fight nobody can be brought into from here must not hold up the evening.
  const alone = fights ? 'no foes to bring in. Add one here, or ' : '';
  const then = scenes[scenes.indexOf(scene) + 1];
  return then ? next(`${alone}go on to ${named(then)}`, 'Next scene', 'scene', { scene: then.id })
    : next(alone ? `${alone}end the evening` : 'that was the last scene', 'Close the table', 'close');
}

/**
 * Where it stands: { step, night, next: { words, button, does, scene?, tab?, book? } }.
 * `night` is the number of the session that runs, or null.
 *
 *   campaign   the campaign, or null
 *   pages      its pages
 *   reading    the book being read now: { name, page, pages }, or null
 *   found      a book that was read here and nobody looked through yet: { doc, name }, or null
 *   players    how many have joined
 *   table      { open, started }
 *   nights     how many sessions of it were ever started, the one that runs with them
 *   goesOn     the last of them goes on when the table opens now: it is the same evening
 *   ended      a session of it was closed just now, and its recap is not written
 *   fight      { in, foes, wait, on, who, done }: how many are in it, how many of
 *              those are foes, how many of the scene's foes can still be brought
 *              in, whether it is on, whose turn it is, and the scene whose fight is over
 *   helper     how far a long work of the helper is, in words, or ''
 *   tab        which tab of the Screen is open. Any other word is another place
 */
export function lifeOf({ campaign = null, pages = [], reading = null, found = null, players = 0, table = {}, nights = 0, goesOn = false, ended = false, fight = {}, tab = 'main', helper = '' } = {}) {
  const at = { campaign, pages, reading, found, players, table, nights, ended, fight, tab };
  if (!campaign) return { step: 'bring-in', night: null, next: reading || found ? bringing(at) : next('name a campaign, or begin from a book', 'Begin', 'begin') };
  const life = isObject(campaign.life) ? campaign.life : {};
  const say = (step, what, night = null) => ({ step, night, next: what });
  // An open table with players at it comes before any other end.
  const shut = table.started ? next('the table is still open', 'Close the table', 'close') : null;
  if (life.putAwayAt) return say('put-away', shut || next('begin another campaign', 'Begin', 'begin'));
  if (life.finishedAt) {
    const due = winding(campaign, { open: table.open, ended }).find((x) => !x.done && !x.left)?.id;
    if (helper && !shut) return say('wind-down', next(helper, 'See how far', 'helper'));
    return say('wind-down', shut || { closed: ended ? next('write down how it went', 'Write the recap', 'recap') : next('the table is still open', 'Close the table', 'close'),
      fates: next('write what became of them', 'Write it', 'wind', { part: 'fates' }), word: next('write the last word, or skip it', 'Write it', 'wind', { part: 'word' }),
      kept: next('give the players what they keep', 'Look at it', 'wind', { part: 'kept' }), file: next('save a file of this campaign', 'Save the file', 'file') }[due] || next('all of it is done. Put the campaign away', 'Put it away', 'away'));
  }
  const where = whereAt(campaign, pages);
  if (table.started) return say('play', playing(at, where), Math.max(1, nights));
  if (nights) return say('play', ended ? next('write down how it went', 'Write the recap', 'recap') : next(`${goesOn ? `go on with session ${nights}` : `begin session ${nights + 1}`}${helper ? `. Meanwhile ${helper}` : ''}`, 'Start the session', 'start'));
  // With pages to play, another book is not what comes next.
  const another = Boolean(reading || found) && !where.scenes.length;
  if (another || bookNext(campaign, pages)) return say('bring-in', bringing(at));
  return say('get-ready', helper ? next(helper, 'See how far', 'helper') : readying(at, where));
}
