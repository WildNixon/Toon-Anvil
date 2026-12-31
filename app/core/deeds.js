/**
 * DEEDS - what a hero did, and what the DM gave for it.
 *
 * A deed is never guessed and never teased: the log must say that it happened,
 * while the DM ran the game, and then the DM must say so too. One that was not
 * given is not shown as a locked box to want. At a table a kill is written by
 * the DM's runner, for the hero the DM credits with the blow.
 *
 *   earnedDeeds   what some lines earn
 *   owedDeeds     what waits for the DM's word (ui/deeds-desk.js)
 *   awardedDeeds  what was given: the Story and the player's phone read this
 *
 * Everything the panel prints comes out as WORDS - dates, counts, ordinals -
 * because the phone gym counts distinct numbers on the screen and this panel
 * has no business spending that budget.
 */

const nth = (n) => (list, pred) => {
  let seen = 0;
  for (const e of list) {
    if (pred(e)) { seen += 1; if (seen === n) return e.ts; }
  }
  return null;
};
const first = nth(1);

// What the d20 showed. A 20 on a check is no critical, and the die came up
// twenty all the same; a critical on a 19 is one, and it did not. Lines from
// before the face was kept only say which it was.
const D20 = new Set(['roll', 'attack', 'initiative', 'death_save']);
const face = (e, n, said) => D20.has(e.type) && (Number.isFinite(e.payload?.nat ?? NaN) ? e.payload.nat === n
  : e.type === 'death_save' ? Number(e.payload?.roll) === n : e.type === 'roll' && !!e.payload?.[said]);

// What the app writes into the journal by itself is no entry of the player's.
const APP_WROTE = /^(?:Created |Starting equipment|The death save is a success|.{1,60} (?:check|save): |.{1,60} save fails: |.{1,60}: .*d20)/;
const wrote = (e) => e.type === 'journal' && !e.payload?.back && !APP_WROTE.test(String(e.payload?.text || ''));

/** A feature that asks the DM for a save is written like a spell, and is none. */
const isSpell = (e) => e.type === 'spell_cast' && !e.payload?.feature;
const LIVED = new Set(['roll', 'attack', 'initiative', 'spell_cast', 'damage_taken', 'damage_dealt', 'healed', 'downed',
  'kill', 'rest_short', 'rest_long', 'npc_met', 'promise_made', 'quest_complete', 'purchase', 'encounter_end']);
/**
 * A level reached by playing. A hero made at the fifth level has not become
 * seasoned in Build: something must have happened to them first.
 */
const level = (n) => (ev) => {
  let lived = false;
  for (const e of ev) {
    if (LIVED.has(e.type)) lived = true;
    else if (lived && e.type === 'level_up' && Number(e.payload?.level) >= n) return e.ts;
  }
  return null;
};

/** The day it was where the table sits, which is what "five evenings" counts. */
const day = (ts) => { const d = new Date(ts); return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`; };

/**
 * How hard a deed is to come by, easiest first. What comes on a first evening
 * is Easy; Fair takes a few; Hard asks for luck or a season; Heroic for a long
 * campaign; Legendary for most of one that few tables ever finish.
 */
export const TIERS = ['easy', 'fair', 'hard', 'heroic', 'legendary'];
export const TIER_NAMES = { easy: 'Easy', fair: 'Fair', hard: 'Hard', heroic: 'Heroic', legendary: 'Legendary' };

/** The nth time somebody went down and was healed back up. */
const upAgain = (n) => (ev) => {
  let down = null;
  let times = 0;
  for (const e of ev) {
    const p = e.payload || {};
    if (e.type === 'downed') down = e;
    // Up again some other way: the next healing is only healing.
    else if (e.type === 'rest_long' || (e.type === 'death_save' && (p.result === 'revive' || Number(p.roll) === 20))) down = null;
    else if (e.type === 'healed' && down && p.amount !== 0
      && !(p.target && down.payload?.name && p.target !== down.payload.name)) {
      down = null;
      times += 1;
      if (times === n) return e.ts;
    }
  }
  return null;
};

const hurt = (points) => (ev) => {
  let sum = 0;
  for (const e of ev) {
    if (e.type !== 'damage_taken') continue;
    sum += Number(e.payload?.amount) || 0;
    if (sum >= points) return e.ts;
  }
  return null;
};

/** A table closed and opened again is the same evening. */
const evenings = (n) => (ev) => {
  const days = new Set();
  for (const e of ev) {
    if (!LIVED.has(e.type)) continue;
    days.add(day(e.ts));
    if (days.size >= n) return e.ts;
  }
  return null;
};

/** Two running. Only `roll` lines: an attack writes the same die down twice. */
function twiceTwenty(ev) {
  let last = false;
  for (const e of ev) {
    if (e.type !== 'roll' || !Number.isFinite(e.payload?.nat ?? NaN)) continue;
    const now = e.payload.nat === 20;
    if (now && last) return e.ts;
    last = now;
  }
  return null;
}

export const DEEDS = [
  { id: 'natural_twenty', tier: 'easy', title: 'Natural twenty', line: 'The die came up twenty.',
    earn: (ev) => first(ev, (e) => face(e, 20, 'crit')) },
  { id: 'natural_one', tier: 'easy', title: 'Natural one', line: 'The die came up one, and everyone saw.',
    earn: (ev) => first(ev, (e) => face(e, 1, 'fumble')) },
  { id: 'twice_blessed', tier: 'heroic', title: 'Twice blessed', line: 'Two natural twenties, one straight after the other.',
    earn: twiceTwenty },
  { id: 'first_blood', tier: 'easy', title: 'First blood', line: 'The first foe brought down.',
    earn: (ev) => first(ev, (e) => e.type === 'kill') },
  { id: 'slayer', tier: 'hard', title: 'Slayer', line: 'Ten foes brought down.',
    earn: (ev) => nth(10)(ev, (e) => e.type === 'kill') },
  { id: 'scourge', tier: 'legendary', title: 'Scourge of monsters', line: 'A hundred foes brought down.',
    earn: (ev) => nth(100)(ev, (e) => e.type === 'kill') },
  { id: 'back_from_the_brink', tier: 'hard', title: 'Back from the brink',
    line: 'A natural twenty on a death save.',
    earn: (ev) => first(ev, (e) => e.type === 'death_save' && Number(e.payload?.roll) === 20) },
  { id: 'stood_back_up', tier: 'fair', title: 'Stood back up', line: 'Went down, and was healed back up.',
    earn: upAgain(1) },
  { id: 'nine_lives', tier: 'heroic', title: 'Nine lives', line: 'Went down and was healed back up, nine times.', earn: upAgain(9) },
  { id: 'took_a_beating', tier: 'fair', title: 'Took a beating', line: 'A hundred points of damage taken, all told.',
    earn: hurt(100) },
  { id: 'carved_from_stone', tier: 'heroic', title: 'Carved from stone', line: 'A thousand points of damage taken, all told.', earn: hurt(1000) },
  { id: 'quick_draw', tier: 'hard', title: 'Quick draw', line: 'A natural twenty on Initiative.',
    earn: (ev) => first(ev, (e) => (e.type === 'initiative' || e.payload?.kind === 'initiative') && face(e, 20, 'crit')) },
  { id: 'first_spell', tier: 'easy', title: 'First spell', line: 'The first spell cast.',
    earn: (ev) => first(ev, isSpell) },
  { id: 'spellslinger', tier: 'hard', title: 'Spellslinger', line: 'Twenty-five spells cast.',
    earn: (ev) => nth(25)(ev, isSpell) },
  { id: 'storm_of_spells', tier: 'heroic', title: 'Storm of spells', line: 'Two hundred spells cast.',
    earn: (ev) => nth(200)(ev, isSpell) },
  { id: 'a_new_chapter', tier: 'fair', title: 'A new chapter', line: 'The first level gained in play.', earn: level(2) },
  { id: 'seasoned', tier: 'hard', title: 'Seasoned', line: 'Played on to the fifth level.', earn: level(5) },
  { id: 'legend_in_the_making', tier: 'heroic', title: 'Legend in the making', line: 'Played on to the tenth level.', earn: level(10) },
  { id: 'living_legend', tier: 'legendary', title: 'Living legend', line: 'Played on to the twentieth level.', earn: level(20) },
  { id: 'well_rested', tier: 'easy', title: 'Well rested', line: 'The first long rest taken.',
    earn: (ev) => first(ev, (e) => e.type === 'rest_long') },
  { id: 'word_kept', tier: 'fair', title: 'Word kept', line: 'A promise made, and kept.',
    earn: (ev) => first(ev, (e) => e.type === 'promise_kept') },
  { id: 'job_done', tier: 'fair', title: 'Job done', line: 'A quest seen through to its end.',
    earn: (ev) => first(ev, (e) => e.type === 'quest_complete') },
  { id: 'trusted_hand', tier: 'hard', title: 'Trusted hand', line: 'Five quests seen through to their end.',
    earn: (ev) => nth(5)(ev, (e) => e.type === 'quest_complete') },
  { id: 'well_met', tier: 'fair', title: 'Well met', line: 'Five different people met.',
    earn: (ev) => {
      const names = new Set();
      for (const e of ev) {
        const name = e.type === 'npc_met' && String(e.payload?.name || '').trim().toLowerCase();
        if (!name) continue;
        names.add(name);
        if (names.size >= 5) return e.ts;
      }
      return null;
    } },
  { id: 'first_bargain', tier: 'easy', title: 'First bargain', line: 'The first thing bought at a market.',
    earn: (ev) => first(ev, (e) => e.type === 'purchase') },
  { id: 'chronicler', tier: 'fair', title: 'Chronicler', line: 'Ten journal entries in your own words.',
    earn: (ev) => nth(10)(ev, wrote) },
  { id: 'regular', tier: 'hard', title: 'Regular', line: 'Five evenings at the table.',
    earn: evenings(5) },
  { id: 'pillar_of_the_table', tier: 'legendary', title: 'Pillar of the table', line: 'Fifty evenings at the table.', earn: evenings(50) },
];

/** Events sorted by time - the log is append-only but a merge is not. */
function inOrder(events) {
  return [...(events || [])].sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
}

/**
 * The deeds these lines earn, each stamped with the time of the one that did
 * it, oldest first. Nothing here that the events do not say.
 */
export function earnedDeeds(events) {
  const ev = inOrder(events);
  const out = [];
  for (const d of DEEDS) {
    const ts = d.earn(ev);
    if (ts) out.push({ id: d.id, title: d.title, line: d.line, tier: d.tier, earnedAt: ts });
  }
  return out.sort((a, b) => String(a.earnedAt).localeCompare(String(b.earnedAt)));
}

/* ------------------------------------------------------------------ */
/* the DM's word                                                       */
/* ------------------------------------------------------------------ */

// The log in the order it was written, not by its times: two phones' clocks differ.
const turns = (e) => (e.type === 'play_marked' ? Boolean(e.payload?.on) : null);

/** Whether the DM has the game running, as the log last said. */
export const isRunning = (log) => (log || []).reduce((was, e) => turns(e) ?? was, false);

/**
 * The lines that were written while the DM ran the game. Only those earn a deed.
 * A page that is loaded anew says that it closed and, a moment later, that it
 * runs `again`: what the players did in between counts.
 */
export function inPlay(log) {
  let running = false;
  let gap = [];
  const out = [];
  for (const e of log || []) {
    const now = turns(e);
    if (now && !running && e.payload.again) out.push(...gap);
    if (now !== null) { running = now; gap = []; }
    (running ? out : gap).push(e);
  }
  return out;
}

/** What the DM gave this hero, once each, in the order it was given. */
export function awardedDeeds(log, hero) {
  const out = new Map();
  for (const e of log || []) {
    const d = e.type === 'deed_awarded' && e.characterId === hero && DEEDS.find((x) => x.id === e.payload?.deed);
    if (d && !out.has(d.id)) out.set(d.id, { id: d.id, title: d.title, line: d.line, tier: d.tier, earnedAt: e.ts });
  }
  return [...out.values()];
}

/** What waits for the DM's word: { hero, deed }. One that was turned down is not asked again. */
export function owedDeeds(log, heroes) {
  const settled = new Set((log || []).filter((e) => e.type === 'deed_awarded' || e.type === 'deed_passed')
    .map((e) => `${e.characterId}:${e.payload?.deed}`));
  const played = inPlay(log);
  return (heroes || []).flatMap((hero) => earnedDeeds(played.filter((e) => e.characterId === hero))
    .filter((d) => !settled.has(`${hero}:${d.id}`)).map((deed) => ({ hero, deed })));
}

/* ------------------------------------------------------------------ */
/* words, not digits                                                   */
/* ------------------------------------------------------------------ */

const ONES = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven',
  'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen',
  'sixteen', 'seventeen', 'eighteen', 'nineteen'];
const TENS = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy',
  'eighty', 'ninety'];
const ORDINAL_ONES = ['zeroth', 'first', 'second', 'third', 'fourth', 'fifth',
  'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth',
  'thirteenth', 'fourteenth', 'fifteenth', 'sixteenth', 'seventeenth',
  'eighteenth', 'nineteenth'];
const ORDINAL_TENS = ['', '', 'twentieth', 'thirtieth', 'fortieth', 'fiftieth',
  'sixtieth', 'seventieth', 'eightieth', 'ninetieth'];
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
  'August', 'September', 'October', 'November', 'December'];

/** 0..99 in words. */
export function numberInWords(n) {
  const v = Math.max(0, Math.min(99, Math.floor(Number(n) || 0)));
  if (v < 20) return ONES[v];
  const tens = Math.floor(v / 10);
  const ones = v % 10;
  return ones ? `${TENS[tens]}-${ONES[ones]}` : TENS[tens];
}

/** 1..31 as an ordinal in words: "twenty-first". */
export function ordinalInWords(n) {
  const v = Math.max(1, Math.min(31, Math.floor(Number(n) || 1)));
  if (v < 20) return ORDINAL_ONES[v];
  const tens = Math.floor(v / 10);
  const ones = v % 10;
  return ones ? `${TENS[tens]}-${ORDINAL_ONES[ones]}` : ORDINAL_TENS[tens];
}

/** A count as a word, with "none" and "many" at the ends. */
export function countInWords(n) {
  const v = Math.floor(Number(n) || 0);
  if (v <= 0) return 'none';
  if (v > 30) return 'many';
  return numberInWords(v);
}

/** A year as two pairs of words: 2026 -> "twenty twenty-six". */
function yearInWords(y) {
  const hi = Math.floor(y / 100);
  const lo = y % 100;
  if (lo === 0) return hi === 20 ? 'two thousand' : `${numberInWords(hi)} hundred`;
  if (lo < 10) return `${numberInWords(hi)} oh-${numberInWords(lo)}`;
  return `${numberInWords(hi)} ${numberInWords(lo)}`;
}

/** "the twenty-first of August, twenty twenty-six" - no digit anywhere. */
export function dateInWords(ts) {
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return 'a day the record does not date';
  return `the ${ordinalInWords(d.getDate())} of ${MONTHS[d.getMonth()]}, `
    + `${yearInWords(d.getFullYear())}`;
}
