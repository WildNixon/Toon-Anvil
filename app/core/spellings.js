/**
 * SPELLINGS - one name, written in more than one way.
 *
 * A reading program takes "rn" for "m", a line end cuts a name in two, and the
 * book itself has misprints. So "Thornwick" comes in as "Thomwick" on one page
 * and as "Thorn wick" on another. This finds such names and writes one of them
 * the way another is written. It asks nobody and saves nothing: the DM decides,
 * in modes/dm/names-check.js.
 *
 * alike(texts) answers groups:
 *
 *   { key, keep, forms: [{ text, n, pages, says, sure }] }
 *
 * `forms` has the one met most in front, which is `keep`. `sure` is true of
 * another one where the letters say so by themselves: a sign, a space or a
 * capital is all the difference, or a rare one is a known misreading of a
 * common one. Names that are only close may be two people, and so may short
 * ones, and two that differ in how they begin or end ("Alexandra" and
 * "Alexander"), so those are never called sure.
 *
 * It looks at words and not at whole names: "Elison" beside "Ellison Marsh" is
 * the first name written wrong, wherever it stands.
 *
 * A correction is { from, to }, with `word: true` for an ordinary word. They are kept on the adventure's own page as
 * `spellings`, in the order they were made, and `twoNames` has what the
 * DM said are different names. No player is sent either.
 */

const list = (x) => (Array.isArray(x) ? x : []);
const str = (x) => (typeof x === 'string' ? x : '');

export const MOST_GROUPS = 200;
const SHORTEST = 4;
const AROUND = 34;            // letters shown on each side of a name

const flat = (s) => s.normalize('NFD').replace(/\p{M}/gu, '');
/** The letters alone: no accent, no sign, no space, no capital. */
const letters = (s) => flat(s).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
/** What a reading program mixes up, all on one of the two. */
const looks = (s) => flat(s).replace(/[|!]/g, 'l').replace(/I/g, 'l').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '')
  .replace(/rn/g, 'm').replace(/vv/g, 'w').replace(/cl/g, 'd').replace(/[1i]/g, 'l').replace(/0/g, 'o').replace(/5/g, 's').replace(/8/g, 'b');

/* Words of the rules, which stand with a capital everywhere and are near each other: "Perception" and "Deception". */
const RULES = new Set(`armor class hit points speed challenge actions action bonus reaction reactions legendary lair multiattack melee ranged weapon attack
  strength dexterity constitution intelligence wisdom charisma acrobatics animal handling arcana athletics deception history insight intimidation investigation
  medicine nature perception performance persuasion religion sleight hand stealth survival initiative senses languages skills immunities resistances damage
  blinded charmed deafened exhaustion frightened grappled incapacitated invisible paralyzed petrified poisoned prone restrained stunned unconscious
  tiny small medium large huge gargantuan common uncommon rare very legendary artifact wondrous potion scroll ring wand staff saving throw check checks
  chapter part area room table map appendix level levels monday tuesday wednesday thursday friday saturday sunday january february march april june july august
  npc npcs pcs september october november december this that these those there their they then than when where what which while with from have here your each some
  north south east west northern southern eastern western treasure development encounter encounters features hook hooks quest quests`.split(/\s+/));

/** "Thornwick" and "Thornwicks", "Kestr" and "Kestrian": one is made of the other, and neither is wrong. */
/* The small words: two of them are joined at a line end, and no name is made of one. */
export const SMALL = new Set(`a an the of in on at to by for from with and or but is are was were be been it its he she they them their this that these those there then than
  when where which who while what if as not no all any each has have had will can into his her you your one some`.split(/\s+/));

const ENDS = /^(?:e?s|n|an|ian|en|er|ers|i|ic|y|ish|ese|ling|lings|ed|ing|ly)$/;
// "City" and "Cities", "Elf" and "Elves", "Guardsman" and "Guardsmen".
const stem = (w) => w.replace(/(?:ies|y)$/, 'y').replace(/(?:ves|fe?)$/, 'f').replace(/m[ae]n$/, 'man');
function madeOf(a, b, stemA, stemB) {
  if (a === b) return false;
  const [short, long] = a.length < b.length ? [a, b] : [b, a];
  if (long.startsWith(short) && ENDS.test(long.slice(short.length))) return true;
  return stemA === stemB;
}

/** The same but for the last two letters: a sister and a brother may be. */
function endsApart(a, b) {
  let i = 0;
  while (i < a.length && a[i] === b[i]) i += 1;
  return Math.max(a.length, b.length) - i <= 2;
}

/* Which letters are in a name, each a bit: far quicker to compare than the names. */
const bitsOf = (w) => [...w].reduce((all, c) => all | (1 << (c.codePointAt(0) % 31)), 0);
function bitCount(x) { let n = 0; for (let y = x; y; y &= y - 1) n += 1; return n; }

/** How many letters have to change, no further than `most`. Two that changed places are one. */
function apart(a, b, most) {
  if (Math.abs(a.length - b.length) > most) return most + 1;
  let before = [];
  let last = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i += 1) {
    const row = [i];
    for (let j = 1; j <= b.length; j += 1) {
      row[j] = Math.min(last[j] + 1, row[j - 1] + 1, last[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j], before[j - 2] + 1);
    }
    if (Math.min(...row) > most) return most + 1;
    before = last;
    last = row;
  }
  return last[b.length];
}

const WORD = /[\p{L}\p{N}](?:[\p{L}\p{M}\p{N}|]|['\u2019-](?=[\p{L}\p{N}]))*/gu;
const BIG = /^\p{Lu}/u;
const NAME = /^\p{Lu}.*\p{Ll}/u;               // "BARNABY" in a heading says nothing about its spelling
const own = (w) => w.replace(/['\u2019]s$/u, '');

/** A text without where its links lead and without its marks. */
const read = (text) => str(text).replace(/\]\([a-z]+\/[^()\s]+\)/g, ']').replace(/[*_[\]#>]+/g, ' ');

/** The sentences of `texts`, [{ said, page, title }]. The same line twice on a page, or as a title, is there once. */
export function linesOf(texts) {
  const seen = new Set();
  const out = [];
  for (const { text, page = null, title = false } of texts) {
    for (const said of read(text).split(/\n+|(?<=[.!?]["\u201d\u2019)]?)\s+(?=\p{Lu})/u)) {
      const once = `${title ? 't' : page} ${said}`;
      if (!said.trim() || seen.has(once)) continue;
      seen.add(once);
      out.push({ said, page, title });
    }
  }
  return out;
}

/** Two spellings that the DM said are two names. */
export const pairKey = (a, b) => [a, b].sort().join(' / ');

/**
 * `texts` is [{ text, page, title }]: `title` for a name that stands by itself.
 * `known` are names that are spelled right, those of the rules. `not` are the
 * pairKey() of what is two names. `real` is the Set of ordinary words: one of
 * them that is only close to a name is itself.
 */
export function alike(texts, { known = [], not = [], real = null } = {}) {
  const words = new Map();       // a name as it is written -> what is known of it
  const plain = new Set();       // words that stand without a capital too: they are no names
  const pairs = new Map();       // "Thorn wick" -> the same, for two words beside each other
  const right = new Set([...RULES, ...known.flatMap((n) => (str(n).match(WORD) || []).map(letters))]);
  const put = (all, text, where) => {
    const it = all.get(text) || { text, n: 0, inside: 0, pages: new Set(), says: '', with: new Set() };
    all.set(text, it);
    it.n += 1;
    it.inside += where.inside ? 1 : 0;
    if (where.page) it.pages.add(where.page);
    if (!it.says || (where.inside && !it.inside)) it.says = where.says;
    it.with.add(where.line);
  };
  linesOf(texts).forEach(({ said, page, title }, line) => {
    const found = [...said.matchAll(WORD)];
    // In a line where every word has a capital, a capital is no sign of a name.
    const loud = title || found.filter(([w]) => BIG.test(w)).length > found.length * 0.7;
    found.forEach((m, i) => {
      const word = own(m[0]);
      const says = said.slice(Math.max(0, m.index - AROUND), m.index + m[0].length + AROUND).replace(/\s+/g, ' ').trim();
      const where = { page, line, says, inside: i > 0 && !loud };
      if (NAME.test(word) && letters(word).length >= SHORTEST) put(words, word, where);
      else if (!BIG.test(word)) plain.add(letters(word));
      const next = found[i + 1];
      const between = next && said.slice(m.index + m[0].length, next.index);
      if (BIG.test(m[0]) && next && /^ +$/.test(between) && own(m[0]) === m[0]) put(pairs, `${m[0]} ${own(next[0])}`, where);
    });
  });

  const names = [...words.values()].filter((w) => !plain.has(letters(w.text)) && !right.has(letters(w.text)));
  names.sort((a, b) => b.n - a.n || b.inside - a.inside || a.text.localeCompare(b.text));
  // Every name goes to the commonest one it is a spelling of.
  const groups = new Map();
  const taken = new Set();
  const into = (main, form, sure) => {
    const g = groups.get(main.text) || { main, forms: [] };
    groups.set(main.text, g);
    g.forms.push([form, sure]);
    taken.add(form.text);
  };
  const together = (a, b) => [...b.with].some((x) => a.with.has(x));
  const rows = names.map((w) => { const l = letters(w.text); const k = looks(w.text); return { w, l, k, ls: stem(l), ks: stem(k), bits: bitsOf(l), away: false, heads: false }; });
  rows.forEach((a, i) => {
    if (a.away) return;
    const main = a.w;
    const joins = (b, sure) => { into(main, b.w, sure); a.heads = true; b.away = true; };
    const asks = main.n > 1 && main.inside;
    for (let j = i + 1; j < rows.length; j += 1) {
      const b = rows[j];
      const { w } = b;
      if (b.away || b.heads || Math.abs(a.l.length - b.l.length) > 2) continue;
      if (a.l === b.l) { joins(b, true); continue; }
      const len = Math.min(a.l.length, b.l.length);
      const alone = a.k === b.k;
      const most = len >= 8 ? 2 : 1;
      // The cheap questions come first: a big book has thousands of names, and each meets all the others.
      if (!alone && (!asks || len < 5 || w.n * 2 > main.n || bitCount(a.bits ^ b.bits) > most * 2)) continue;
      if (madeOf(a.l, b.l, a.ls, b.ls)) continue;
      if (madeOf(a.k, b.k, a.ks, b.ks)) continue;       // "Thomwicks" goes with "Thomwick", see finds()
      if (alone) {
        // "Marlan" and "Marian" look alike and are two people. A sign or a figure in a name is in none.
        const odd = /[\d|!]/.test(w.text) || (len >= 7 && a.l[0] === b.l[0] && !endsApart(a.l, b.l));
        joins(b, odd && w.n * 3 <= main.n && !together(main, w));
        continue;
      }
      // Only close. One that is met as often, or in the same breath, is somebody else.
      if (real?.has(b.l) || together(main, w)) continue;
      const far = apart(a.l, b.l, most);
      if (far > most || (far === 2 && a.l[0] !== b.l[0])) continue;
      joins(b, false);                     // "Rowland" may well be another than "Roland", however often he is met
    }
  });
  // A name with a space in it where it has none elsewhere. Both halves may be words, so the DM is asked.
  const whole = new Map();
  for (const w of names) if (!taken.has(w.text) && letters(w.text).length >= 6) whole.set(letters(w.text), whole.get(letters(w.text)) || w);
  for (const p of pairs.values()) {
    const main = whole.get(letters(p.text));
    const halves = p.text.split(' ');
    if (!main || letters(halves[1]).length < 2 || halves.some((h) => SMALL.has(h.toLowerCase()))) continue;
    // "CrowHouse" is two words that lost their space. "McTavish" is not.
    const [, before] = /^(.{3,}\p{Ll})\p{Lu}/u.exec(main.text) || [];
    if (before && before.length === halves[0].length && BIG.test(halves[1])) { if (!groups.has(main.text)) into(p, main, true); continue; }
    // "Black Fen" twenty times and "Blackfen" once: then the one with the space is the name.
    if (p.n > main.n && !groups.has(main.text)) into(p, main, false);
    else into(main, p, false);
  }

  const no = new Set(not);
  const some = (g) => g.forms.some((f) => f.sure);
  return [...groups.values()].map(({ main, forms }) => ({ key: main.text, keep: main.text,
    forms: [[main, false], ...forms.filter(([w]) => !no.has(pairKey(main.text, w.text)))]
      .map(([w, sure]) => ({ text: w.text, n: w.n, pages: [...w.pages].sort((a, b) => a - b), says: w.says, sure })) }))
    .filter((g) => g.forms.length > 1).sort((a, b) => Number(some(b)) - Number(some(a)) || b.forms[0].n - a.forms[0].n).slice(0, MOST_GROUPS);
}

/* ------------------------------------------------------------------ */
/* writing it one way                                                  */
/* ------------------------------------------------------------------ */

const safe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/['\u2019]/g, "['\u2019]").replace(/\s+/g, '\\s+');
/** The name, and more than one of it: "the Thomwicks". */
const finds = (from) => new RegExp(`(?<![\\p{L}\\p{N}])${safe(from)}(e?s|E?S)?(?![\\p{L}\\p{N}])`, 'gu');

/** The corrections that are any: a file can hold anything. */
export const tidyFixes = (fixes) => list(fixes).map((f) => ({ from: str(f?.from).trim(), to: str(f?.to).trim(), ...(f?.word === true ? { word: true } : {}) })).filter((f) => f.from && f.to && f.from !== f.to);

/**
 * A function that puts the corrections into a text, one after the other. Where
 * a link leads, an address and a picture stay as they are. The name in capitals is put
 * right as well: a heading may be written so.
 */
export function speller(fixes) {
  const every = tidyFixes(fixes);
  // Ordinary words (core/misread.js) can be hundreds, so they go in one pass, each exactly as it was written.
  const small = new Map(every.filter((f) => f.word).map((f) => [f.from, f.to]));
  const all = every.filter((f) => !f.word).flatMap(({ from, to }) => {
    const loud = from.toUpperCase();
    const row = (a, b) => [finds(a), b, b.indexOf(a)];
    return [row(from, to), ...(loud !== from && loud !== to.toUpperCase() ? [row(loud, to.toUpperCase())] : [])];
  });
  // "Thorn" to "Thorn Keep": where the Keep stands already nothing is put twice, so a press that was cut off can be pressed again.
  const plain = (text) => (small.size ? text.replace(/(?<![\p{L}\p{N}|])[\p{L}\p{N}|]+(?![\p{L}\p{N}|])/gu, (w) => small.get(w) ?? w) : text);
  const one = (text) => all.reduce((out, [re, to, at]) => out.replace(re, (was, more, i, whole) => (at >= 0 && i >= at && whole.slice(i - at, i - at + to.length).toLowerCase() === to.toLowerCase() ? was : to + (more || ''))), plain(text));
  return (text) => (typeof text !== 'string' || !every.length || text.startsWith('data:') ? text
    : text.split(/(\]\([a-z]+\/[^()\s]+\)|https?:\/\/[^\s)]+)/).map((x, i) => (i % 2 ? x : one(x))).join(''));
}

/** `keys` of a record, each through `put`. Only what is a text and changes. A new record, or the same one. */
function fields(rec, keys, put) {
  if (!rec || typeof rec !== 'object') return rec;
  let out = rec;
  for (const k of keys) {
    const to = put(rec[k]);
    if (to !== rec[k]) out = { ...out, [k]: to };
  }
  return out;
}
/**
 * The way back: `now` with the old words wherever a correction wrote the new
 * ones and nobody has written since. `was` and `after` are the record right
 * before and after it. Things are known by their id, and those without one by
 * their place, or by what they say where some have come or gone.
 */
export function unspell(was, after, now, put) {
  if (typeof now === 'string') return now === after && typeof was === 'string' && was !== after && put(was) === after ? was : now;
  if (!now || typeof now !== 'object' || !was || !after || Array.isArray(now) !== Array.isArray(was) || Array.isArray(now) !== Array.isArray(after)) return now;
  let changed = false;
  const one = (a, b, x) => { const to = unspell(a, b, x, put); changed = changed || to !== x; return to; };
  if (!Array.isArray(now)) {
    const out = Object.fromEntries(Object.entries(now).map(([k, x]) => [k, Object.hasOwn(was, k) && Object.hasOwn(after, k) ? one(was[k], after[k], x) : x]));
    return changed ? out : now;
  }
  // A correction makes no list longer. Where these two differ, somebody else wrote between them.
  if (was.length !== after.length) return now;
  const said = (x) => JSON.stringify(x);
  const out = now.map((x, i) => {
    if (x?.id) {
      const [a, b] = [was, after].map((all) => all.find((y) => y?.id === x.id));
      return a && b ? one(a, b, x) : x;
    }
    if (now.length === after.length) return one(was[i], after[i], x);
    const at = after.flatMap((y, n) => (said(y) === said(x) ? [n] : []));
    // Two that say the same now and said different things before: nobody knows which this one was.
    return at.length && at.every((n) => said(was[n]) === said(was[at[0]])) ? one(was[at[0]], x, x) : x;
  });
  return changed ? out : now;
}

/** A list on a record, each through `fn`. */
function each(rec, key, fn) {
  if (!Array.isArray(rec?.[key])) return rec;
  const to = rec[key].map(fn);
  return to.some((x, i) => x !== rec[key][i]) ? { ...rec, [key]: to } : rec;
}

const DEEDS = ['traits', 'actions', 'bonusActions', 'reactions', 'legendaryActions', 'lairActions'];
const tied = (rec, put) => each(rec, 'ties', (t) => fields(t, ['words'], put));

/** The words of one record, by its kind. What a player or a DM reads, and no id and no key. */
export function respell(kind, rec, put) {
  let r = rec;
  if (kind === 'pages') {
    r = fields(r, ['name', 'reward'], put);
    r = each(r, 'parts', (p) => fields(p, ['text'], put));
    r = each(r, 'steps', (s) => fields(s, ['text'], put));
    r = each(r, 'drafts', (d) => fields(d, ['text', 'when'], put));
    r = each(r, 'ideas', (d) => fields(d, ['text', 'title', 'name'], put));
    r = each(r, 'noticed', (d) => fields(d, ['text', 'quote'], put));
    const run = r.run && typeof r.run === 'object' ? each(r.run, 'lines', (l) => fields(l, ['text', 'when'], put)) : r.run;
    return run === r.run ? r : { ...r, run };
  }
  if (kind === 'npcs') return tied(each(fields(r, ['name', 'role', 'goal', 'secret'], put), 'notes', (x) => (typeof x === 'string' ? put(x) : fields(x, ['text'], put))), put);
  if (kind === 'custom-monsters' || kind === 'custom-items') {
    r = fields(r, ['name', 'text'], put);
    for (const k of DEEDS) r = each(r, k, (x) => fields(x, ['name', 'text'], put));
    return r;
  }
  if (kind === 'maps') return each(fields(r, ['name'], put), 'pins', (p) => fields(p, ['label', 'tell', 'note'], put));
  if (kind === 'campaigns') {
    r = each(r, 'factions', (f) => tied(fields(f, ['name', 'agenda'], put), put));
    r = each(r, 'regions', (x) => fields(x, ['name', 'note'], put));
    r = each(r, 'encounterTemplates', (x) => fields(x, ['name'], put));
    r = each(r, 'clocks', (x) => fields(x, ['label'], put));
    const voice = r.voice && typeof r.voice === 'object' ? each(r.voice, 'passages', (p) => fields(p, ['text', 'title', 'who'], put)) : r.voice;
    return voice === r.voice ? r : { ...r, voice };
  }
  return r;
}

/* ------------------------------------------------------------------ */
/* the list that is looked over before anything is saved               */
/* ------------------------------------------------------------------ */

/** Everything of a review (core/adventure.js) that has names in it. */
export function textsOfReview(review) {
  const out = [];
  const title = (text, page) => out.push({ text: str(text), page, title: true });
  for (const row of list(review.rows)) {
    title(row.title, row.page);
    for (const b of row.blocks) { if (b.title) title(b.title, row.page); out.push({ text: b.text, page: row.page }); }
  }
  for (const m of list(review.monsters)) title(m.record.name, m.page);
  for (const x of list(review.items)) { title(x.record.name, x.page); }
  return out;
}

const same = (a, b) => str(a).trim().toLowerCase() === str(b).trim().toLowerCase();

/** Two of one name in a list of the world are one: the first stays, and what spoke of the second speaks of it. */
function oneOf(world, kind) {
  const gone = new Map();
  const rows = [];
  for (const x of list(world[kind])) {
    const had = rows.find((r) => same(r.name, x.name));
    if (had) { gone.set(x.key, had.key); had.on = had.on || x.on; } else rows.push(x);
  }
  if (!gone.size) return;
  world[kind] = rows;
  const to = (key) => gone.get(key) ?? key;
  if (kind === 'regions') { for (const q of list(world.quests)) q.region = to(q.region); return; }
  for (const f of rows) {
    f.ties = list(f.ties).map((t) => ({ ...t, to: to(t.to) })).filter((t, i, all) => t.to !== f.key && all.findIndex((o) => o.to === t.to) === i);
  }
  for (const q of list(world.quests)) {
    q.helps = to(q.helps);
    q.crosses = to(q.crosses);
    if (q.helps && q.helps === q.crosses) q.helps = null;
  }
}

/** Put corrections into a review, where it stands. What the DM ticked, named and moved stays. */
export function correctReview(review, fixes) {
  const put = speller(fixes);
  review.title = put(review.title);
  for (const row of review.rows) {
    row.title = put(row.title);
    row.blocks = row.blocks.map((b) => fields(b, ['title', 'text'], put));
  }
  for (const m of review.monsters) { m.record = respell('custom-monsters', m.record, put); m.person = put(m.person); }
  for (const x of review.items) x.record = respell('custom-items', x.record, put);
  for (const p of list(review.people)) Object.assign(p, { name: put(p.name), names: p.names.map(put), role: put(p.role), want: put(p.want), said: p.said.map((s) => ({ ...s, text: put(s.text) })) });
  const { world } = review;
  // The keys stay: the ids of what is saved are worked out from them.
  for (const f of list(world?.factions)) Object.assign(f, { name: put(f.name), agenda: put(f.agenda) });
  for (const r of list(world?.regions)) Object.assign(r, { name: put(r.name), note: put(r.note) });
  for (const q of list(world?.quests)) Object.assign(q, { name: put(q.name), text: put(q.text), reward: put(q.reward) });
  if (world) { oneOf(world, 'factions'); oneOf(world, 'regions'); }
  review.spellings = [...tidyFixes(review.spellings), ...tidyFixes(fixes)];
  return review;
}

/** The reader's own answer with the corrections in it: the voice of the book is worked out from that. */
export function correctRead(answer, fixes) {
  const put = speller(fixes);
  if (!tidyFixes(fixes).length) return answer;
  return each(answer, 'sections', (s) => each(fields(s, ['title', 'text'], put), 'parts', (p) => fields(p, ['title', 'text', 'name'], put)));
}
