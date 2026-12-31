/**
 * PAGES - what the DM has written down that is not a person, a region or a
 * faction: lore, places, quests and handouts, all one kind of record.
 *
 *   {
 *     id,          random ("pg-..."): never made out of the name, because ids
 *                  travel in links and in notices of change
 *     campaignId,
 *     kind,        'lore' | 'place' | 'quest' | 'handout' | 'event' | 'recap'
 *     name,
 *     shown,       `true` shows it, or a list of heroes shows it to them
 *                  alone. Anything else, and for a player it does not exist.
 *                  Ask shownTo(), never the field
 *     parts: [{
 *       id,        random too ("pt-..."): a number would say one is missing
 *       text,      plain, with the light Markdown md() in store.js draws
 *                  and links, whose form is at the top of ui/links.js. A
 *                  player is sent the name in place of each, or "..."
 *       who,       'dm', 'party', or a list of the heroes it is for. To open
 *                  it to somebody, use tell() in core/reveal.js, which says so
 *                  in the Story and can be undone
 *       names?,    { hero: name } of those in `who`, for when one has left.
 *                  The DM's alone
 *       tonight?,  true: on the DM's "Ready to reveal" list. The DM's alone
 *     }],
 *     picture?,    a data: address, as a map's `image` is. A server hands over
 *                  { v, type, url } instead, and a page saved with that in it
 *                  keeps the picture it has. null takes it away
 *     pictureWho?, who sees the picture, in the words of a part's `who`. It
 *                  does not follow the parts. Missing is the DM only
 *     given?,      { id, at, who }: when the DM last put it on the phones, and
 *                  whose. tell() and hideAgain() in core/reveal.js write it. A
 *                  player who is in it gets { id, at, ago }, `ago` in seconds
 *     names?,      { hero: name } of those in `shown`, as a part's. The DM's alone
 *     tonight?,    true: all of it is on the list, to be shown at once. The DM's alone
 *     regionId?,   a place's region, on the campaign
 *     source?,     where it came from. The DM's alone
 *     order?, createdAt, updatedAt
 *   }
 *
 * A QUEST has these as well (core/quests.js reads and changes them):
 *
 *     state,       'rumour' | 'open' | 'done' | 'failed'
 *     giverId?,    a person
 *     helpsId?, crossesId?   the factions it helps and crosses (core/moves.js).
 *                  The DM's alone
 *     regionId?,   where it is, a region; and `placeId?`, a page that is a place
 *     reward?,     in words
 *     steps: [{ id, text, done, shown }]
 *     told: [],    which of 'state', 'giver', 'where', 'reward' the players are
 *                  sent. A step is theirs when its own `shown` is `true`
 *     threads: [{ key, kind, characterId?, stepId? }]
 *                  the players' open threads that this quest is, by the key
 *                  openThreads() in events.js gives them, and whose a secret
 *                  is. One with a `stepId` is only that step of it
 *
 * An EVENT of the timeline has `day`, `year` or `when`: core/timeline.js. A
 * quest that a clock moved has `byClock`: core/strikes.js.
 *
 * A RECAP has `night`, the number of the night it tells of, and `sessionId`,
 * that session, which is the DM's alone, as is `shownIn`, the session it was
 * shown in. A player gets `opens`: true once another session is on
 * (core/recap.js).
 *
 * WHO READS IT is decided by the server, in redact_page in tools/table.py. A
 * player is sent the fields named in PAGE_FIELDS there and nothing else, the
 * parts that are for the party or for a hero of theirs, and no sign of the
 * others. A handout with nothing in it for them is not there at all, so a
 * letter to one hero is not announced to the rest. A page of another kind is
 * there by its name. `who` then says 'party' or their own heroes. A new field is
 * invisible to players until it is on that list. Heroes and not seats: a
 * player gets a new seat each time they join.
 *
 * CHANGING ONE goes through changePage() and changePart(), so that two screens
 * writing in two parts keep both. READING THEM on a screen that stays open
 * goes through keepPages(): the texts are read once, and then only what
 * changed. GET /api/pages?light=1 is the list without texts: id, kind, name,
 * shown, campaignId, `given` where there is one, and for the DM updatedAt.
 *
 * LORE was a list on the campaign until 3.0.1. moveLore() makes pages of it.
 */

import { changeRecord, db, listTogether } from './db.js';
import { castOf, changeCampaign } from './campaign.js';
import { toast } from './store.js';

export const PAGE_KINDS = ['lore', 'place', 'quest', 'handout', 'event', 'recap'];

const LETTERS = 'abcdefghijkmnpqrstuvwxyz23456789';   // 32, so each is as likely
const random = (n) => [...crypto.getRandomValues(new Uint8Array(n))].map((b) => LETTERS[b % 32]).join('');

/** Random, so that it says nothing: not a name, not how many there are. */
export const newId = (kind) => `${kind}-${random(10)}`;
export const newPart = (text = '', who = 'dm') => ({ id: `pt-${random(10)}`, text, who });

/** A page nobody has saved yet: hidden, and its text the DM's. */
export function newPage({ campaignId, kind = 'lore', name, text = '', ...more }) {
  return { id: `pg-${random(16)}`, campaignId, kind, name, shown: false, parts: [newPart(text)],
    ...more, createdAt: new Date().toISOString() };
}

/** Save a new one. Resolves it as saved. */
export const addPage = async (fields) => (await db.add('pages', newPage(fields))).record;

/** `fn` gets a copy as it is now and returns it changed, as in changeRecord. */
export const changePage = (page, fn) => changeRecord('pages', page, fn);

const GONE = 'That was removed on another screen.';

// As they are saved: what partsOf() cannot read is not thrown away either.
const saved = (page) => (Array.isArray(page.parts) ? page.parts : []);

/** Change the fields of one part named in `patch`. */
export const changePart = (page, partId, patch) => changePage(page, (now) => {
  if (!saved(now).some((p) => p?.id === partId)) throw new Error(GONE);
  return { ...now, parts: saved(now).map((p) => (p?.id === partId ? { ...p, ...patch } : p)) };
});

export const addPart = (page, part = newPart()) => changePage(page,
  (now) => (saved(now).some((p) => p?.id === part.id) ? now : { ...now, parts: [...saved(now), part] }));

export const removePart = (page, partId) => changePage(page,
  (now) => ({ ...now, parts: saved(now).filter((p) => p?.id !== partId) }));

export const removePage = (id) => db.del('pages', id);

/** Who can see that there is such a page: true for everybody, or the heroes. */
export const shownTo = (page) => (page?.shown === true ? true : Array.isArray(page?.shown) ? page.shown : []);
/** Can any player see it? */
export const isShownPage = (page) => shownTo(page) === true || shownTo(page).length > 0;

/** The parts of a page, whatever a damaged file holds. */
export const partsOf = (page) => (Array.isArray(page?.parts) ? page.parts : [])
  .filter((p) => p && typeof p === 'object' && typeof p.text === 'string');

/* ---- a handout ---- */

/** Has it a picture to show: one of its own, or the address of one? */
export const hasPicture = (page) => (typeof page.picture === 'string' ? page.picture.startsWith('data:image/')
  : Boolean(page.picture?.url));

/** Open one full screen. The viewer is read when somebody looks, and not before. */
export const lookAt = async (page) => {
  try { (await import('../ui/handout.js')).openHandout(page); } catch (err) {
    console.error(err);
    toast('That did not open. Try again.', 'bad');
  }
};

/** Names in the order a reader expects: 2 before 10, and no difference between a and A. */
export const sorter = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true });

/**
 * The pages of one campaign. One whose campaign is gone is in every one, as a
 * person is, so that no text is out of reach.
 */
export const pagesOf = castOf;

/** The recaps among them, the newest first. */
export const recapsIn = (pages) => pages.filter((p) => p.kind === 'recap' && !p._error)
  .sort((a, b) => (Number(b.night) || 0) - (Number(a.night) || 0) || String(b.createdAt).localeCompare(String(a.createdAt)));

/* ------------------------------------------------------------------ */
/* reading them, on a screen that stays open                           */
/* ------------------------------------------------------------------ */

const FEW = 20;          // more changed than this, and one whole list is less

let whole = null;        // the last such read: { mode, rows }

/**
 * All of them, read once for everything on a screen of the DM's that opens:
 * its quests, its days and what is ready to reveal.
 */
export function allPages() {
  const asked = listTogether('pages');
  asked.then((rows) => { whole = { mode: db.mode, rows }; }, () => {});
  return asked;
}

/**
 * The pages of one screen. read() asks for all of them the first time. Given
 * the news from live.js it asks for what changed: 2,000 pages are 4 MB, and
 * the DM saves one of them each time a field is left.
 *
 * With a `kind` it is the pages of that kind and no others.
 *
 * put() and drop() are for what this screen saved and removed itself: an
 * answer that was asked for before that does not undo it.
 */
export function keepPages({ kind = null } = {}) {
  const held = new Map();
  const gone = new Map();      // id -> when it was removed here
  let clock = 0;
  let ready = false;

  const take = (row, asked) => {
    if (gone.get(row.id) > asked) return;
    if (String(held.get(row.id)?.updatedAt || '') <= String(row.updatedAt || '')) held.set(row.id, row);
  };
  async function readAll(from = null) {
    const asked = clock += 1;
    const mine = new Map(held);
    const rows = from ? (await from).filter((p) => !kind || p.kind === kind) : !kind ? await db.list('pages') : db.pagesOfKind ? await db.pagesOfKind(kind)
      : (await db.list('pages')).filter((p) => p.kind === kind);
    const there = new Set(rows.map((r) => r.id));
    // Not one that was saved here since the question.
    for (const id of mine.keys()) if (!there.has(id) && held.get(id) === mine.get(id)) held.delete(id);
    for (const row of rows) take(row, asked);
    ready = true;
  }
  async function readThese(ids) {
    const asked = clock += 1;
    await Promise.all(ids.map(async (id) => {
      const had = held.get(id);
      const row = await db.get('pages', id);
      if (row && (!kind || row.kind === kind)) take(row, asked);
      // An answer that was asked for before this does not bring it back.
      else if (held.get(id) === had) { held.delete(id); gone.set(id, clock += 1); }
    }));
  }
  /** What changed, when the news does not say which. */
  async function compare() {
    const rows = db.lightPages ? (await db.lightPages()).filter((r) => !kind || r.kind === kind) : null;
    if (!rows || rows.some((r) => !r.updatedAt)) return null;
    const there = new Set(rows.map((r) => r.id));
    return [...rows.filter((r) => r.updatedAt !== held.get(r.id)?.updatedAt).map((r) => r.id),
      ...[...held.keys()].filter((id) => !there.has(id))];
  }

  return {
    all: () => [...held.values()],
    get: (id) => held.get(id),
    put(page) { held.set(page.id, page); return page; },
    drop(id) { held.delete(id); gone.set(id, clock += 1); },
    /** Begin with what a screen of the DM's has just read. The next read(gap) says what changed since. */
    seed() {
      if (ready || held.size || !db.lightPages || whole?.mode !== db.mode) return false;
      for (const row of whole.rows) held.set(row.id, row);
      whole = null;
      ready = true;
      return true;
    },
    /** `from` is allPages(), asked for in this same breath by a screen with several lists. */
    async read(news = null, from = null) {
      if (!ready || !news) { await readAll(from); return; }
      const named = news.changes.filter((c) => c.kind === 'pages').map((c) => c.id);
      const ids = news.gap || named.some((id) => !id) ? await compare() : [...new Set(named)];
      if (!ids || ids.length > FEW) await readAll(); else await readThese(ids);
    },
  };
}

/* ------------------------------------------------------------------ */
/* lore from before there were pages                                   */
/* ------------------------------------------------------------------ */

const isEntry = (e) => Boolean(e) && typeof e === 'object' && !Array.isArray(e);

function shortHash(s) {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i += 1) h = Math.imul(h ^ s.charCodeAt(i), 0x01000193);
  return (h >>> 0).toString(36);
}

/** 64 bits: an address is not enough reason for two texts to be one. */
export function longHash(s) {
  let a = 0xdeadbeef;
  let b = 0x41c6ce57;
  for (let i = 0; i < s.length; i += 1) {
    const c = s.charCodeAt(i);
    a = Math.imul(a ^ c, 2654435761);
    b = Math.imul(b ^ c, 1597334677);
  }
  const mix = (x, y) => Math.imul(x ^ (x >>> 16), 2246822507) ^ Math.imul(y ^ (y >>> 13), 3266489909);
  return [mix(a, b), mix(b, a)].map((n) => (n >>> 0).toString(36).padStart(7, '0')).join('');
}

/**
 * Entries were kept without ids until 3.0.1. Each gets one worked out from its
 * own words, the same one 3.0.1 gave it, so that two screens, or an old copy
 * put back, call an entry by the same id. Anything unknown stays as it is.
 */
export function withIds(lore) {
  const list = Array.isArray(lore) ? lore : [];
  const taken = new Set(list.filter(isEntry).map((e) => e.id).filter(Boolean));
  return list.map((e) => {
    if (!isEntry(e) || e.id) return e;
    const text = String(e.text || '');
    const base = `lore-${shortHash(`${e.title}\n${text.length}\n${text.slice(0, 400)}`)}`;
    let id = base;
    for (let n = 2; taken.has(id); n += 1) id = `${base}-${n}`;
    taken.add(id);
    return { ...e, id };
  });
}

/** Every lore entry still on a campaign: { id, title, text, source }. */
export const loreOf = (campaign) => withIds(campaign?.lore).filter(isEntry);

const says = (e) => JSON.stringify([e.id, e.title, e.text]);

/**
 * One entry as a page: hidden, its text the DM's. Its id comes from the entry,
 * so the second to try finds the first one's page and writes nothing.
 *
 * A page may be there and not hold these words: an older copy of the campaign
 * was put back, or somebody went back to 3.0.1 and wrote on. Nobody can tell
 * which wording is wanted, so this one is added to the page as a part the DM
 * reads. A part keeps its id when it is edited, and that is how words that
 * were moved once already are known again.
 */
async function makePage(campaignId, entry) {
  const text = String(entry.text ?? '');
  const part = { id: `pt-${longHash(text)}`, text, who: 'dm' };
  const { made, record } = await db.add('pages', {
    ...newPage({ campaignId, name: String(entry.title ?? ''), ...(entry.source ? { source: String(entry.source) } : {}) }),
    id: `pg-${longHash(`${campaignId}\n${entry.id}`)}`,
    parts: [part],
  });
  const has = (page) => partsOf(page).some((p) => p.id === part.id || p.text === text);
  if (!made && text.trim() && !has(record)) await changePage(record, (now) => (has(now) ? now : { ...now, parts: [...saved(now), part] }));
}

/**
 * Make pages of the lore on a campaign, then take it off the campaign. In that
 * order, and only what is on disk as a page is taken off: whoever stops half
 * way starts again and finds what is there. The server keeps a copy of the
 * campaign as it was. Resolves the campaign as saved. Throws when some could
 * not be moved, and those are still where they were.
 */
export async function moveLore(campaign) {
  let now = campaign;
  for (let left = loreOf(now); left.length; left = loreOf(now)) {
    const done = new Set();
    let failed = null;
    // A few at a time: one computer is answering, and there may be hundreds.
    for (let i = 0; i < left.length; i += 6) {
      // eslint-disable-next-line no-await-in-loop
      await Promise.all(left.slice(i, i + 6).map((e) => makePage(now.id, e)
        .then(() => done.add(says(e)), (err) => { failed = err; })));
    }
    if (done.size) {
      // eslint-disable-next-line no-await-in-loop
      now = await changeCampaign(now, (c) => {
        c.lore = withIds(c.lore).filter((e) => !isEntry(e) || !done.has(says(e)));
      });
    }
    if (failed) throw failed;
  }
  return now;
}
