/**
 * FIND, what there is to find: every record this seat may read, as entries.
 *
 * It is built out of what the server answers THIS seat, and thrown away the
 * moment the seat is another one: on a shared computer the DM's people must not
 * be found from a player's chair. A player's is built anew each time the box
 * opens. The DM's is kept, and what changed is asked for again.
 *
 * Events are the strict part. A line may have become "only me" since it was
 * read, so none is found until the log has been asked again, and a DM's log is
 * read without a name, which is how the store leaves those lines out.
 */

import { classNamed, getState, plainLinks, refs, sources, watch } from '../core/store.js';
import { compendium, compendiumWithCustom, db } from '../core/db.js';
import { CAMPAIGN_KEY, castOf, listMaps, mapIsShown } from '../core/campaign.js';
import { CATEGORIES, describe, EVENT_TYPES, forCampaign, OF_A_RULE, wholeLog } from '../core/events.js';
import { isShownPage, keepPages, pagesOf, partsOf, shownTo } from '../core/pages.js';
import { QUICK_FOES } from '../core/fight.js';
import { asSeen, STATES, stepsOf } from '../core/quests.js';
import { lineOf as lineOfEvent } from '../core/timeline.js';
import { derive } from '../core/derive.js';
import { standingWords } from '../core/regard.js';
import { isVeiled } from '../core/veil.js';
import { shownRules, stateSays, valueSays } from '../core/tablerules.js';
import { countsHere } from '../core/trackers.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { makeFinder } from './find-index.js';

/** The groups, in the order they come in when they fit equally well. */
export const GROUPS = {
  people: 'People', pages: 'Pages', places: 'Regions', factions: 'Factions', maps: 'Maps and pins',
  fights: 'Prepared fights', heroes: 'Heroes', monsters: 'Monsters', spells: 'Spells',
  items: 'Magic items', house: 'Rules of this table', rules: 'Rules', events: 'What happened',
};
const PAGE = { lore: 'Lore', place: 'Place', quest: 'Quest', handout: 'Handout', event: 'On the timeline', recap: 'Recap' };
const CUSTOM = { 'custom-monsters': 'monsters', 'custom-items': 'items', 'custom-spells': 'spells' };
const KINDS = ['campaigns', 'npcs', 'pages', 'maps', 'events', 'table', ...Object.keys(CUSTOM)];

const some = (list) => (Array.isArray(list) ? list : []).filter((x) => x && typeof x === 'object' && x.id && !x._error);
const words = (...parts) => parts.flat().filter((s) => typeof s === 'string' && s.trim()).join('\n');
const said = (s) => (typeof s === 'string' ? s : '');
const cap = (s) => said(s).replace(/^./, (c) => c.toUpperCase());
const rest = () => new Promise((r) => { setTimeout(r); });

/** Whose answers these are. Anything in here changing means starting over. */
const seatNow = () => JSON.stringify([db.mode, session.isDm(), session.isOpen(), session.token(),
  session.me()?.id, session.me()?.role, session.me()?.characterIds,
  session.isDm() ? null : getState().characterId]);

/** True when nobody but this screen would keep the DM's things from a player:
    with no table open the server answers this computer as its owner. */
const ownerPlays = () => !session.isDm() && session.me()?.role !== 'player';

let held = null;

/** `changed()` is called each time there is more, or something else, to find. */
export function openFinds(changed) {
  if (held?.seat !== seatNow()) held = makeHeld(seatNow());
  const mine = held;
  mine.told.add(changed);
  mine.start();
  const stop = live.subscribe(KINDS, (news) => {
    // Another seat, or the table shut: the box closes and this is forgotten.
    if (mine.seat !== seatNow()) { forgetFinds(); changed({ gone: true }); } else mine.read(news);
  });
  const stopOwn = session.onOwnChange(() => { if (mine.seat !== seatNow()) { forgetFinds(); changed({ gone: true }); } });
  const stopRules = watch('tableRules', () => { if (mine.seat === seatNow()) mine.rules(); });
  const stopCounts = watch('ruleCounts', () => { if (mine.seat === seatNow()) mine.rules(); });
  const stopHeroes = watch('characters', () => { if (mine.seat === seatNow()) mine.heroes(); });
  return {
    finder: mine.finder,
    /** Groups still being read, and those that could not be. */
    state: () => mine.state(),
    record: mine.record,
    known: mine.known,
    /** This screen saved one of these kinds itself, so no news will come of it. */
    again: (...kinds) => mine.read({ changes: kinds.map((kind) => ({ kind })) }),
    names: () => ({ campaign: mine.campaign, heroes: heroNames() }),
    close() {
      stop();
      stopOwn();
      stopHeroes();
      stopRules();
      stopCounts();
      mine.told.delete(changed);
      if (held === mine && !mine.told.size && !session.isDm()) forgetFinds();
      if (held?.seat !== seatNow()) forgetFinds();
    },
  };
}

export function forgetFinds() {
  if (held) held.over = true;
  held = null;
}

// Links in a text say the name their target has now. See core/store.js.
refs.known = (kind, id) => (held?.seat === seatNow() ? held.known(kind, id) : null);

const heroNames = () => new Map((getState().characters || []).map((c) => [c.id, c.name || 'Unnamed']));

function makeHeld(seat) {
  const dm = session.isDm();
  const trim = ownerPlays();
  const finder = makeFinder(Object.keys(GROUPS));
  const pages = keepPages();
  const records = new Map();       // group -> id -> what the preview shows
  const waiting = new Map();       // group -> how many reads are out for it
  const lost = new Set();
  let people = [];
  let light = null;                // the pages by name, until the texts are here
  let maps = [];                   // each whole but for its picture
  let log = null;
  let warming = null;

  const me = { seat, finder, campaign: null, told: new Set(), over: false };
  me.changed = (news) => { for (const fn of [...me.told]) fn(news); };

  const put = (group, list, opts) => {
    if (me.over) return;
    const kept = new Map();
    for (const e of list) { e.group = group; kept.set(e.id, e.record); delete e.record; }
    records.set(group, kept);
    finder.set(group, list, opts);
    me.changed({ group });
  };
  me.record = (group, id) => records.get(group)?.get(id) ?? null;
  me.known = (kind, id) => {
    const it = me.record(kind, id);
    if (!it || it.pin) return null;
    return said((it.map || it.hero || it).name) || (kind === 'heroes' ? 'Unnamed' : 'No name');
  };
  me.state = () => ({ reading: [...waiting.keys()], lost: [...lost] });

  /** One read. What it says is dropped when the seat changed while it was out. */
  async function reading(group, read, use) {
    waiting.set(group, (waiting.get(group) || 0) + 1);
    try {
      const got = await read();
      if (me.over) return;
      lost.delete(group);
      await use(got);
    } catch (err) {
      if (!me.over) lost.add(group);
      console.warn('[find]', group, err?.detail || err);
    } finally {
      const left = waiting.get(group) - 1;
      if (left) waiting.set(group, left); else waiting.delete(group);
      if (!me.over) me.changed({ group });
    }
  }

  /* ---- records into entries ---- */

  function drawPeople() {
    put('people', castOf(some(people), me.campaign).filter((p) => dm || p.shown !== false).map((p) => ({
      id: p.id, name: said(p.name) || 'No name', about: said(p.where), hidden: dm && p.shown === false,
      text: () => plainLinks(words(p.where, p.want, dm ? p.notes || [] : [])),
      record: dm || !trim ? p : { ...p, notes: [] } })));
  }

  function drawPages() {
    const all = pagesOf(some(light || pages.all()), me.campaign);
    put('pages', (dm ? all : asSeen(all)).map((p) => {
      const parts = partsOf(p);
      // An event has no name: its line is what it is called.
      return { id: p.id, name: said(p.name) || (p.kind === 'event' && plainLinks(lineOfEvent(p)).slice(0, 90)) || 'No name', about: p.kind === 'quest' && STATES[p.state] ? `Quest, ${STATES[p.state].toLowerCase()}` : PAGE[p.kind] || 'Page', hidden: dm && !isShownPage(p), some: dm && shownTo(p) !== true && isShownPage(p),
        text: () => plainLinks(words(parts.map((x) => x.text), p.kind === 'quest' ? [p.reward, ...stepsOf(p).map((s) => s.text)] : [])), record: { ...p, parts, reading: Boolean(light) } };
    }));
  }

  function drawCampaign() {
    const c = me.campaign;
    put('places', some(c?.regions).map((r) => ({ id: r.id, name: said(r.name) || 'No name', about: cap(r.terrain),
      text: () => plainLinks(words(r.terrain, dm ? r.note : '')), record: dm ? r : { ...r, note: '' } })));
    put('factions', some(c?.factions).filter((f) => dm || f.public).map((f) => ({ id: f.id, name: said(f.name) || 'No name',
      about: standingWords(f.standing), hidden: dm && !f.public, text: () => plainLinks(words(dm ? f.agenda : '')),
      record: dm ? f : { ...f, agenda: '' } })));
    put('fights', dm ? some(c?.encounterTemplates).map((t) => ({ id: t.id, name: said(t.name) || 'No name',
      about: fightLine(t), text: () => fightLine(t), record: t })) : []);
  }

  const fightLine = (t) => (t.monsters || []).map((m) => `${m.count} x ${
    (me.record('monsters', m.monsterId) || QUICK_FOES.find((q) => q.id === m.monsterId))?.name || m.monsterId}`).join(', ');

  function drawMaps() {
    const nameOf = (map) => said(map.name) || 'The map';
    put('maps', maps.flatMap((map) => [
      { id: map.id, name: nameOf(map), about: 'Map', hidden: dm && !mapIsShown(map), record: { map } },
      ...some(map.pins).filter((p) => (dm || p.revealed) && said(p.label)).map((p) => ({ id: `${map.id}/${p.id}`, name: p.label,
        about: `Pin on ${nameOf(map)}`, hidden: dm && !(p.revealed && mapIsShown(map)),
        text: () => plainLinks(words(p.tell, dm ? p.note : '')), record: { map, pin: dm ? p : { ...p, note: '' } } }))]));
  }

  /** Every map of the campaign, the one on the table first. */
  async function readMaps() {
    const list = me.campaign ? await listMaps(me.campaign) : [];
    const mine = list.filter((m) => dm || mapIsShown(m)).sort((a, b) => (b.id === me.campaign.mapId) - (a.id === me.campaign.mapId));
    return (await Promise.all(mine.map((m) => db.get('maps', m.id)))).filter((m) => m && !m._error);
  }

  function drawHeroes() {
    const own = getState().characterId;
    put('heroes', (getState().characters || []).map((c) => ({ id: c.id, name: said(c.name) || 'Unnamed',
      about: (c.classes || []).map((k) => `${classNamed(k.class)} ${k.level}`).join(' / ') || 'Still being made',
      record: { hero: c, own: !dm && (session.isOpen() ? session.mayEdit(c) : c.id === own) } })));
  }

  /**
   * The rules the table plays by. A player finds what the DM plays in another way
   * and has shown, which is what their own page "House rules" has: shownRules().
   */
  /** Where a count stands, for its line: ", Kim 3, Bo 0". */
  const standing = (r) => countsHere({ list: [r] }, getState().characters || [], getState().ruleCounts, { secret: dm })
    .flatMap((c) => c.rows.map((x) => `, ${x.hero ? `${x.hero.name} ` : ''}${x.n} of ${x.top}`)).join('');

  function drawHouse() {
    const rules = getState().tableRules;
    if (!rules) { put('house', []); return; }
    const page = dm ? { id: 'all', name: 'Mechanics', about: 'Every rule of this table, and what a change would do' }
      : { id: 'all', name: 'House rules at this table', about: 'What your DM plays in another way than the book' };
    const family = new Map(rules.families.map((f) => [f.id, f.name]));
    put('house', [{ ...page, record: { page: page.about } }, ...(dm ? rules.list : shownRules(rules)).map((r) => ({
      id: r.id, name: r.state.on || dm ? r.name : r.offName || r.name, about: `${family.get(r.family) || 'Rule'}, ${stateSays(r).toLowerCase()}${standing(r)}`, hidden: dm && r.secret,
      text: () => words(r.says, r.also || [], r.settings.filter((s) => dm || !s.dm).map((s) => `${s.says}: ${valueSays(s, s.now)}`)), record: r }))]);
  }

  const spellLine = (s) => `${s.level ? `Level ${s.level}` : 'Cantrip'}, ${s.school || 'spell'}`;
  const spellEntry = (s) => ({ id: s.id, name: s.name, about: spellLine(s), text: s.text, record: s });
  const itemEntry = (i) => ({ id: i.id, name: said(i.name) || 'No name', about: [i.rarity, i.kind].filter(Boolean).join(' '),
    text: said(i.text), record: i });

  async function readBooks(only = null) {
    const want = (g) => !only || only.includes(g);
    const jobs = [];
    if (want('rules')) {
      jobs.push(reading('rules', () => compendium('glossary'), (list) => put('rules', list.map((g) => ({
        id: g.id, name: g.name, about: g.tag || 'Rule', text: g.text, record: g })))));
    }
    if (dm) {
      if (want('monsters')) {
        jobs.push(reading('monsters', () => compendiumWithCustom('monsters'), (list) => {
          put('monsters', list.map((m) => ({ id: m.id, name: m.name, about: `CR ${m.crText}, ${said(m.size)} ${said(m.type)}`,
            text: () => words(m.type, [m.traits, m.actions, m.bonusActions, m.reactions, m.legendaryActions]
              .flatMap((x) => (x || []).map((a) => `${a.name}. ${a.text}`))), record: m })));
          drawCampaign();          // a prepared fight names its monsters
        }));
      }
      if (want('spells')) jobs.push(reading('spells', () => compendiumWithCustom('spells'), (list) => put('spells', list.map(spellEntry))));
      if (want('items')) jobs.push(reading('items', () => compendiumWithCustom('magic-items'), (list) => put('items', list.map(itemEntry))));
    } else if (want('spells') || want('items')) jobs.push(readOwn());
    await Promise.all(jobs);
  }

  /** What the hero in hand can cast, and what is in their pack. */
  const readOwn = () => reading('items', () => Promise.all([compendiumWithCustom('spells'), compendiumWithCustom('magic-items')]), ([spells, magic]) => {
    const hero = getState().character;
    const mine = hero && (!session.isOpen() || session.mayEdit(hero));
    const d = mine ? derive(hero, sources()) : null;
    const has = new Set([...(d?.spellcasting?.known || []), ...(d?.spellcasting?.prepared || [])]);
    const given = new Set([...(d?.spellcasting?.alwaysPrepared || []), ...(d?.grantedSpells || [])].map((s) => s.name));
    put('spells', spells.filter((s) => has.has(s.id) || given.has(s.name)).map(spellEntry));
    const book = new Map(magic.map((m) => [m.name, m]));
    put('items', (mine ? hero.inventory || [] : []).filter((i) => i?.name).map((i, n) => {
      // A veiled thing is not the book's thing of that name.
      const known = isVeiled(i) ? null : book.get(i.name);
      return { ...itemEntry({ ...known, ...i, id: `${i.id || 'item'}-${n}`, text: i.text || known?.text || '' }), about: 'In your pack' };
    }));
  });

  /* ---- the log ---- */

  function lineOf(ev) {
    const p = ev.payload || {};
    const find = (list, id) => some(me.campaign?.[list]).find((x) => x.id === id);
    if (ev.type === 'clock_advanced' && find('clocks', p.clockId)) return `${find('clocks', p.clockId).label} struck`;
    if (ev.type === 'faction_standing' && find('factions', p.factionId)) return `${find('factions', p.factionId).name}: ${standingWords(p.value)}`;
    return said(ev.summary) || EVENT_TYPES[ev.type]?.label || said(ev.type);
  }

  /** On the owner's own computer, what the server would have kept from a player. */
  function openToPlayers(ev) {
    if (['section_filed', 'clock_effect', 'social_turn', 'play_marked', 'deed_passed'].includes(ev.type)) return false;
    // A line of a rule goes with the rule: one that is secret now takes its old lines with it.
    const named = [ev.rule, ev.payload?.rule].filter((r) => r !== undefined && r !== null);
    const known = (r) => Boolean(getState().tableRules?.get(r) && !getState().tableRules.get(r).secret);
    if ((named.length || OF_A_RULE.includes(ev.type)) && !(named.length && named.every(known))) return false;
    const list = { clock_advanced: 'clocks', faction_standing: 'factions' }[ev.type];
    return !list || some(me.campaign?.[list]).some((x) => x.public
      && x.id === (list === 'clocks' ? ev.payload?.clockId : ev.payload?.factionId));
  }

  /** And of a line that they do get, what the server would have cut: a talk is over, but not how it ended. */
  function asPlayersGet(ev) {
    if (ev.type !== 'social_end') return ev;
    const payload = { sceneId: ev.payload?.sceneId, title: ev.payload?.title };
    return { ...ev, payload, summary: describe(ev.type, payload) };
  }

  const rulesInSight = () => some(getState().tableRules?.list).filter((r) => !r.secret).map((r) => r.id);

  async function takeLog(all) {
    const who = heroNames();
    const says = JSON.stringify([me.campaign?.id, [...who], some(me.campaign?.clocks).map((c) => [c.id, c.label, c.public]),
      some(me.campaign?.factions).map((f) => [f.id, f.name, f.public]), trim && rulesInSight()]);
    // The same log with more at its end: only that is new.
    const goesOn = log && log.says === says && log.n <= all.length && (!log.n || all[log.n - 1] === log.last);
    const next = goesOn ? { ...log } : { says, n: 0, last: null, list: [], kept: new Map() };
    const fresh = [];
    for (let i = next.n; i < all.length; i += 4000) {
      const some_ = all.slice(i, i + 4000);
      for (const kept of me.campaign ? forCampaign(some_, me.campaign.id).events : some_) {
        if (trim && !openToPlayers(kept)) continue;
        const ev = trim ? asPlayersGet(kept) : kept;
        const hero = who.get(ev.characterId) || '';
        const line = lineOf(ev);
        const more = said(ev.payload?.text);
        const id = `${ev.characterId || ''}|${ev.id}|${ev.ts}`;
        const loud = EVENT_TYPES[ev.type]?.notable || ['journal', 'rp', 'world'].includes(ev.cat);
        const e = { group: 'events', id, name: line, about: '', small: !loud, ts: ev.ts, hero,
          text: `${hero} ${more === line ? '' : more}`.trim() };
        next.kept.set(id, { ev, hero, line, cat: CATEGORIES[ev.cat] || '' });
        fresh.push(e);
      }
      // eslint-disable-next-line no-await-in-loop
      if (i + 4000 < all.length) { await rest(); if (me.over) return; }
    }
    next.list = fresh.length ? [...fresh.reverse(), ...next.list] : next.list;
    next.n = all.length;
    next.last = all.at(-1) ?? null;
    log = next;
    records.set('events', next.kept);
    finder.set('events', next.list, { sentences: true });
    me.changed({ group: 'events' });
  }

  let logTurn = Promise.resolve();
  /** One at a time, or two answers would both be put on the end. */
  const readLog = () => { logTurn = logTurn.then(() => reading('events',
    () => wholeLog({ own: dm ? null : getState().characterId || null }), takeLog)); return logTurn; };

  // Where this screen holds the lines back itself, a rule made secret takes its old ones out.
  me.rules = () => { drawHouse(); if (trim) readLog(); };

  function hideLog() {
    finder.set('events', [], { sentences: true });
    records.set('events', new Map());
  }

  /* ---- reading ---- */

  async function readCampaign() {
    await reading('places', () => db.list('campaigns'), (all) => {
      // As activeCampaign() picks it, but never from a list read before.
      let last = null;
      try { last = localStorage.getItem(CAMPAIGN_KEY); } catch { /* private mode */ }
      const list = some(all);
      me.campaign = list.find((c) => c.active) || list.find((c) => c.id === last) || list[0] || null;
      drawCampaign();
      drawPeople();
      drawPages();
    });
    if (!me.over) {
      await reading('maps', readMaps, (list) => { maps = list; drawMaps(); });
    }
  }

  const readPeople = () => reading('people', () => db.list('npcs'), (list) => { people = list; drawPeople(); });
  const readPages = (news) => reading('pages', () => pages.read(news), () => { light = null; drawPages(); });

  let begun = false;
  me.start = () => {
    hideLog();
    drawHeroes();
    drawHouse();
    const first = !begun;
    begun = true;
    // The Deck has just read them all.
    const had = first && dm && pages.seed();
    if (had) drawPages();
    // The names are here long before the texts of two thousand pages.
    if (first && !had && dm && db.lightPages) {
      reading('pages', () => db.lightPages(), (rows) => { if (!pages.all().length) { light = rows; drawPages(); } });
    }
    const world = readCampaign();
    // A gap: this screen's own saves are never in the news, so compare.
    Promise.all([readPeople(), readPages(first && !had ? null : { gap: true, changes: [] }),
      first && readBooks(), world.then(() => !me.over && readLog())]).then(warm);
  };

  const warm = () => {
    warming ??= finder.warm(async () => { await rest(); return !me.over; }).finally(() => { warming = null; });
    return warming;
  };

  // The heroes in the store are the shell's to read.
  me.heroes = () => { drawHeroes(); if (!dm) readBooks(['items']); };

  me.read = (news) => {
    const has = (kind) => news.gap || news.changes.some((c) => c.kind === kind);
    if (has('npcs')) readPeople();
    if (has('pages') || (!dm && has('table'))) readPages(dm ? news : null);
    const books = Object.entries(CUSTOM).filter(([kind]) => has(kind)).map(([, group]) => group);
    if (books.length) readBooks(books);
    if (has('campaigns') || has('maps')) readCampaign().then(() => !me.over && readLog());
    else if (has('events')) readLog();
  };
  return me;
}
