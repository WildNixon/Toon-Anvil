/**
 * MARKDOWN - the world as a folder of notes, and notes as entries of the world.
 *
 * Nothing here saves or draws anything: modes/dm/notes-io.js does. A copy is
 * one note for each person, page, region and faction, that Obsidian opens:
 *
 *   ---
 *   toonanvil: 1                 it is one of ours, in form 1
 *   entry: "page"                or person, region, faction
 *   id: "pg-..."
 *   ...                          EVERY field of the record, each as JSON, which
 *                                YAML can read. None is named here, so one that
 *                                is added later is carried and comes back
 *   sections: [{"id":"pt-...","who":"dm"}]
 *   was: {"name":"1x9...",...}   a mark of each field as it was that day, so
 *                                that only what is edited in the file comes
 *                                back: core/notes-merge.js
 *   aliases: ["The Flood"]       for Obsidian; not read back
 *   tags: ["lore"]               the same
 *   ---
 *   ###### Only the DM reads this ^part-1
 *
 *   The water came at night, sent by [[Baron Vex]].
 *
 * The long texts are under such a line each: the parts of a page, and of the
 * others what TEXTS names. `sections` says what each is, in order. A line of a
 * text that looks like one has a backslash put in front, and so has a "[["
 * that is no link of ours; reading takes one off again.
 *
 * LINKS of ours (ui/links.js) to an entry in the copy are [[File name|Name]].
 * No two files have one name, whatever the folder, so each leads to one. A
 * link to a hero, a map or something gone stays in our own form.
 *
 * PICTURES held in a record are files under Pictures/, and the field says
 * "[[Pictures/...]]".
 *
 * ANYTHING ELSE that is Markdown is somebody's own note. It becomes one page,
 * one person or one faction, whichever its front matter, tags or folder say.
 *
 * WHO MAY READ is taken from a file only when it is ours and the DM asked for
 * that. Otherwise whatever comes in is hidden (hideAll).
 */

import { LINK, bothWordings, linkTo } from './store.js';
import { PAGE_KINDS, longHash } from './pages.js';
import { castOf, newFaction, newRegion } from './campaign.js';
import { HIDDEN, hideAll, marksOf, markOf, mergeNote, same } from './notes-merge.js';

export const FORM = 1;
const isObject = (v) => Boolean(v) && typeof v === 'object' && !Array.isArray(v);
const goodId = (id) => typeof id === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(id) && !id.includes('..');
const fold = (s) => String(s ?? '').normalize('NFC').trim().toLowerCase();

/** Each group of the World book: its word in a file, its folder, its long texts. */
const KINDS = {
  people: { entry: 'person', folder: 'People', texts: { where: 'Where', want: 'Wants', notes: 'Note' } },
  pages: { entry: 'page', folder: 'Pages', texts: {} },
  places: { entry: 'region', folder: 'Regions', texts: { note: 'Note' } },
  factions: { entry: 'faction', folder: 'Factions', texts: { agenda: 'Agenda' } },
};
const FOLDER = { lore: 'Lore', place: 'Places', quest: 'Quests', handout: 'Handouts' };
const groupOf = (entry) => Object.keys(KINDS).find((g) => KINDS[g].entry === entry);

/* ------------------------------------------------------------------ */
/* front matter: as much of YAML as notes use                          */
/* ------------------------------------------------------------------ */

const NEVER = new Set(['__proto__', 'constructor', 'prototype']);
/** The same value without a key that could reach into the program. */
function clean(v) {
  if (Array.isArray(v)) return v.map(clean);
  if (!isObject(v)) return v;
  return Object.fromEntries(Object.entries(v).filter(([k]) => !NEVER.has(k)).map(([k, x]) => [k, clean(x)]));
}
const no = () => { throw new Error('not YAML'); };

function scalar(raw) {
  const s = raw.trim();
  if (s === '' || s === '~') return null;
  if (s[0] === "'") return /^'(?:[^']|'')*'$/.test(s) ? s.slice(1, -1).replace(/''/g, "'") : no();
  if ('"[{'.includes(s[0])) {
    try { return JSON.parse(s); } catch { return s[0] === '"' ? no() : flow(s); }
  }
  if (/^(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)$/.test(s)) return JSON.parse(s);
  if (/^[&*!%@`|>]/.test(s)) no();
  return s;
}

/** [a, "b"] and {a: 1}, one inside the other. */
function flow(s) {
  let i = 0;
  const space = () => { while (/\s/.test(s[i] || '')) i += 1; };
  const word = (stops) => {
    space();
    const from = i;
    if (s[i] === '"' || s[i] === "'") {
      const q = s[i];
      for (i += 1; i < s.length && s[i] !== q; i += 1) if (q === '"' && s[i] === '\\') i += 1;
      i += 1;
    } else while (i < s.length && !stops.includes(s[i])) i += 1;
    return scalar(s.slice(from, i));
  };
  const one = () => {
    space();
    const list = s[i] === '[';
    if (!list && s[i] !== '{') return word(',]}');
    const shut = list ? ']' : '}';
    const out = [];
    for (i += 1; ;) {
      space();
      if (i >= s.length) no();
      if (s[i] === shut) { i += 1; return list ? out : Object.fromEntries(out); }
      if (list) out.push(one());
      else {
        const key = word(':');
        if (s[i] !== ':') no();
        i += 1;
        out.push([String(key), one()]);
      }
      space();
      if (s[i] === ',') i += 1; else if (s[i] !== shut) no();
    }
  };
  const v = one();
  space();
  return i === s.length ? v : no();
}

const KEY = /^("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s"'[\]{}#&*!|>%@`,-][^:]{0,200}?|-[^\s:][^:]{0,200}?)\s{0,20}:(?:\s+(.*))?$/;

/** The front matter as an object, or undefined when it is not that. */
export function yaml(text) {
  const lines = text.split('\n').map((line) => ({ at: line.search(/[^ ]/), line }));
  let i = 0;
  const skip = () => { while (i < lines.length && (lines[i].at < 0 || lines[i].line[lines[i].at] === '#')) i += 1; };
  /** What follows a key or a dash: on this line, further in, or below. */
  function value(rest, at, deep) {
    const s = rest.trim();
    const block = s.match(/^([|>])([+-]?)\d?([+-]?)(?:\s+#.*)?$/);
    if (block) {
      const own = [];
      for (; i < lines.length && (lines[i].at < 0 || lines[i].at > at); i += 1) own.push(lines[i]);
      const by = Math.min(...own.filter((l) => l.at >= 0).map((l) => l.at));
      while (own.length && own.at(-1).at < 0) own.pop();
      const said = own.map((l) => (l.at < 0 ? '' : l.line.slice(by))).join('\n');
      const all = block[1] === '|' ? said : said.replace(/\n+/g, (n) => n.slice(1) || ' ');
      return block[2] === '-' || block[3] === '-' || !all ? all : `${all}\n`;
    }
    if (!s || s[0] === '#') {
      skip();
      const next = lines[i];
      if (next && (next.at > at || (next.at === at && /^- |^-$/.test(next.line.slice(at)) && deep.key))) return node(next.at, deep.n + 1);
      return null;
    }
    // A long one goes on, further in.
    let whole = s;
    for (; i < lines.length && lines[i].at > at; i += 1) whole += ` ${lines[i].line.trim()}`;
    return scalar('"\'[{'.includes(whole[0]) ? whole.replace(/(["'\]}])\s+#[^"'\]}]*$/, '$1') : whole.replace(/\s#.*$/, ''));
  }
  function node(at, n) {
    if (n > 40) no();
    const list = /^-(?: |$)/.test(lines[i].line.slice(at));
    const out = [];
    for (skip(); i < lines.length && lines[i].at >= at; skip()) {
      const { line } = lines[i];
      if (lines[i].at !== at || /^ *\t/.test(line)) no();
      const s = line.slice(at).trimEnd();
      if (list !== /^-(?: |$)/.test(s)) { if (n && !list) no(); if (list) break; no(); }
      if (list) {
        const inner = s.slice(1);
        const by = inner.search(/\S/);
        if (by >= 0 && !/^\s*["'[{]/.test(inner) && KEY.test(inner.trim())) {
          // "- a: 1" is an object that begins on the line of its dash.
          lines[i] = { at: at + 1 + by, line: ' '.repeat(at + 1 + by) + inner.trim() };
          out.push(node(at + 1 + by, n + 1));
        } else { i += 1; out.push(value(inner, at, { n })); }
      } else {
        const m = s.match(KEY) || no();
        i += 1;
        out.push([String(scalar(m[1])), value(m[2] || '', at, { n, key: true })]);
      }
    }
    return list ? out : Object.fromEntries(out);
  }
  try {
    skip();
    if (i >= lines.length) return {};
    const out = node(lines[i].at, 0);
    return i >= lines.length && isObject(out) ? clean(out) : undefined;
  } catch { return undefined; }
}

/* ------------------------------------------------------------------ */
/* out                                                                 */
/* ------------------------------------------------------------------ */

const RESERVED = new Set(['toonanvil', 'entry', 'sections', 'was', 'aliases', 'tags', 'more']);
const PLAIN_KEY = /^[A-Za-z_][A-Za-z0-9_]*$/;
const NOT_KEPT = ['campaignId', 'updatedAt'];
const PICTURE = /^data:image\/(png|jpeg|webp|gif|avif|svg\+xml);base64,([A-Za-z0-9+/]+={0,2})$/;

/** A name every computer can have as a file, and Obsidian as a link. */
export function fileName(name) {
  let s = String(name ?? '').normalize('NFC').replace(/[\ud800-\udfff]/gu, '')
    // eslint-disable-next-line no-control-regex
    .replace(/[\\/:*?"<>|#^[\]\u0000-\u001f\u007f-\u009f\u200e\u200f\u202a-\u202e\u2066-\u2069]+/g, ' ')
    .replace(/%%+/g, '%').replace(/\s+/g, ' ');
  s = [...s.trim()].slice(0, 60).join('').replace(/^[. ]+|[. ]+$/g, '') || 'No name';
  return /^(?:con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)(?:\.|$)/i.test(s) ? `_${s}` : s;
}

const inWords = (list) => (list.length < 2 ? list.join('') : `${list.slice(0, -1).join(', ')} and ${list.at(-1)}`);
function whoReads(who, heroes) {
  if (who === 'party') return 'The whole party reads this';
  if (!Array.isArray(who) || !who.length) return 'Only the DM reads this';
  return `${inWords(who.map((id) => heroes.get(id) || 'a hero'))} ${who.length === 1 ? 'reads' : 'read'} this`.replace(/^a/, 'A');
}
const ONE_LINE = /[\r\n^]+/g;
const MARKED = /^(\\*)(###### .*\^part-(\d+)[ \t]*)$/;

/** A record as { fields, sections: [{ meta, text, head }] }. */
function apart(group, rec, heroes) {
  const fields = Object.fromEntries(Object.entries(rec).filter(([k]) => !NOT_KEPT.includes(k)));
  const sections = [];
  if (group === 'pages') {
    if (Array.isArray(rec.parts)) {
      delete fields.parts;
      for (const part of rec.parts) {
        if (isObject(part) && typeof part.text === 'string') {
          const { text, ...meta } = part;
          sections.push({ meta, text, head: whoReads(part.who, heroes) });
        } else sections.push({ meta: { raw: part } });
      }
    }
    return { fields, sections };
  }
  for (const [field, word] of Object.entries(KINDS[group].texts)) {
    const v = rec[field];
    const texts = typeof v === 'string' ? [v] : Array.isArray(v) && v.every((t) => typeof t === 'string') ? v : [];
    if (!texts.length || (typeof v === 'string' && !v)) continue;
    delete fields[field];
    const open = group === 'people' && field !== 'notes';
    for (const text of texts) sections.push({ meta: { field }, text, head: `${word}. ${open ? 'Players who know them read this' : 'Only the DM reads this'}` });
  }
  return { fields, sections };
}

/**
 * The whole world as files: [{ path, data }]. `people` and `pages` are those
 * of this campaign, `heroes` a Map of names by id.
 */
export function worldToFiles({ campaign, people, pages, heroes = new Map(), when = new Date() }) {
  const all = [...people.map((rec) => ['people', rec]), ...pages.map((rec) => ['pages', rec]),
    ...(campaign.regions || []).filter(isObject).map((rec) => ['places', rec]),
    ...(campaign.factions || []).filter(isObject).map((rec) => ['factions', rec])];
  const about = 'About this copy';
  const taken = new Set([fold(about)]);
  const unique = (name) => {
    const base = fileName(name);
    let out = base;
    for (let n = 2; taken.has(fold(out)); n += 1) out = `${base} (${n})`;
    taken.add(fold(out));
    return out;
  };
  const names = all.map(([, rec]) => unique(rec.name));
  const called = new Map(all.map(([group, rec], i) => [`${group}/${rec.id}`, names[i]]));

  // Every pattern here takes a run of backslashes whole: a million in a row is one step.
  const plain = (s) => s.replace(/\\+(?:\[\[)?|\[\[/g, (m) => (m.endsWith('[[') ? `\\${m}` : m));
  function text(s) {
    let out = '';
    let at = 0;
    for (const m of s.matchAll(LINK)) {
      const base = called.get(`${m[2]}/${m[3]}`);
      // Right after "[" or "\" it would be read as something else.
      if (!base || /[\\[]/.test(s[m.index - 1] || '')) continue;
      out += `${plain(s.slice(at, m.index))}[[${base}${m[1] === base ? '' : `|${m[1]}`}]]`;
      at = m.index + m[0].length;
    }
    return (out + plain(s.slice(at))).split('\n').map((l) => (MARKED.test(l) ? `\\${l}` : l)).join('\n');
  }

  const files = [];
  const pictures = [];
  all.forEach(([group, rec], i) => {
    const { fields, sections } = apart(group, rec, heroes);
    const front = [['toonanvil', FORM], ['entry', KINDS[group].entry]];
    const more = {};
    for (const [k, was] of Object.entries(fields)) {
      let v = was;
      const pic = typeof v === 'string' && v.match(PICTURE);
      if (pic) {
        const bytes = fromBase64(pic[2]);
        if (bytes && toBase64(bytes) === pic[2]) {
          const path = `Pictures/${unique(`${names[i]} ${k}`)}.${pic[1].replace('jpeg', 'jpg').replace('+xml', '')}`;
          pictures.push({ path, data: bytes });
          v = `[[${path}]]`;
        }
      }
      if (RESERVED.has(k) || !PLAIN_KEY.test(k)) more[k] = v; else front.push([k, v]);
    }
    front.push(['sections', sections.map((s) => s.meta)], ['aliases', [String(rec.name ?? '')]],
      ['tags', [group === 'pages' ? String(rec.kind || 'lore') : KINDS[group].entry]]);
    if (Object.keys(more).length) front.push(['more', more]);
    const at = front.push(['was', undefined]) - 1;
    const body = sections.map((s, n) => (s.head === undefined ? null
      : `###### ${s.head.replace(ONE_LINE, ' ')} ^part-${n + 1}\n\n${text(s.text)}\n`)).filter((s) => s !== null).join('\n');
    const folder = (group === 'pages' && FOLDER[rec.kind]) || KINDS[group].folder;
    const path = `${folder}/${names[i]}.md`;
    const note = () => `---\n${front.filter(([, v]) => v !== undefined).map(([k, v]) => `${k}: ${JSON.stringify(v)}\n`).join('')}---\n${body}`;
    // The marks are of what reading this very note gives, its pictures in it.
    const read = readNote(path, note()).rec;
    if (read) front[at][1] = marksOf(rec, { ...read, ...Object.fromEntries(Object.keys(rec).filter((k) => typeof rec[k] === 'string' && PICTURE.test(rec[k])).map((k) => [k, rec[k]])) });
    files.push({ path, data: note() });
  });
  files.unshift({ path: `${about}.md`, data: `---\ntoonanvil: ${FORM}\nentry: "about"\n---\n# ${String(campaign.name || 'The world').replace(ONE_LINE, ' ')}\n\n`
    + '**This is the DM\'s copy. It has every secret in it, so do not hand it to a player.**\n\n'
    + `Taken out of Toon Anvil on ${when.toISOString().slice(0, 10)}: ${all.length.toLocaleString()} notes on people, pages, regions and factions. `
    + 'The Story, the heroes, the maps and the fights are not in it. A backup, in Settings, has everything.\n\n'
    + 'To bring it back, choose "Bring in notes" in the World book. The lines at the top of a note, and the small headings that say who reads a text, are how Toon Anvil knows it again.\n' });
  return { files: [...files, ...pictures], count: all.length };
}

export function toBase64(bytes) {
  let s = '';
  for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768));
  return btoa(s);
}
function fromBase64(text) {
  try { return Uint8Array.from(atob(text), (c) => c.charCodeAt(0)); } catch { return null; }
}

/* ------------------------------------------------------------------ */
/* in: one note                                                        */
/* ------------------------------------------------------------------ */

/** A path in a zip or a folder as its names. "..", drives and dots are no names. */
export const pathOf = (path) => String(path).normalize('NFC').split(/[\\/]+/)
  .filter((s) => s && s !== '.' && s !== '..' && !/^[A-Za-z]:$/.test(s));

/**
 * [{ names }] without the folder they all lie in: a vault chosen as a folder has
 * its own name in front, and in a zip it may not. One that says what is in it stays.
 */
export function topless(files) {
  const top = files[0]?.names[0];
  if (files.length && files.every((f) => f.names.length > 1 && f.names[0] === top) && !means(top)) files.forEach((f) => { f.names = f.names.slice(1); });
}

/** What the words in front matter, tags and folders mean. */
const WORDS = {
  people: 'person people npc npcs character characters villain villains ally allies',
  factions: 'faction factions organization organizations organisation organisations guild guilds',
  place: 'place places location locations region regions city cities town towns village villages settlement settlements dungeon dungeons',
  quest: 'quest quests mission missions',
  handout: 'handout handouts letter letters',
  lore: 'lore history myth myths legend legends',
};
const MEANS = new Map(Object.entries(WORDS).flatMap(([kind, s]) => s.split(' ').map((w) => [w, kind])));
const means = (v) => MEANS.get(fold(v).replace(/^#/, '').split('/')[0]) || (typeof v === 'string' && MEANS.get(fold(v).split('/').at(-1)));
const listOf = (v) => (Array.isArray(v) ? v : typeof v === 'string' ? v.split(/[,\s]+/) : []).filter((x) => typeof x === 'string' || typeof x === 'number').map(String).filter(Boolean);
const TYPE = ['type', 'kind', 'category'];

function guess(front, folders) {
  for (const k of TYPE) for (const v of [front[k]].flat()) { const m = means(v); if (m) return m; }
  for (const t of [...listOf(front.tags), ...listOf(front.tag)]) { const m = means(t); if (m) return m; }
  for (const f of [...folders].reverse()) { const m = means(f.replace(/^[\d\s._-]+/, '')); if (m) return m; }
  return 'lore';
}

const sayField = (v) => (Array.isArray(v) ? v.map(sayField).join(', ') : isObject(v) ? JSON.stringify(v) : String(v));

/**
 * One file read. `lines` of ours are kept to the letter; of anybody else's,
 * Windows line ends and control characters go.
 * { path, own, group, rec, body } or { path, title, kind, text, aliases, badFront }
 */
export function readNote(path, raw) {
  let text = raw.replace(/^\ufeff/, '');
  if (/^---[ \t]*\r\n/.test(text)) text = text.replace(/\r\n/g, '\n');
  const head = text.match(/^---[ \t]*\n(?:([\s\S]*?)\n)??---[ \t]*(?:\n|$)/);
  let front = head ? yaml(head[1] || '') : {};
  if (front && typeof front.toonanvil === 'number' && typeof front.entry === 'string') {
    if (front.entry === 'about') return { path, about: true };
    if (front.toonanvil > FORM) return { path, left: 'it was made by a newer Toon Anvil' };
    const group = groupOf(front.entry);
    if (group && goodId(front.id) && Array.isArray(front.sections)) return { path, own: true, group, was: isObject(front.was) ? front.was : null, ...together(group, front, text.slice(head[0].length)) };
  }
  const badFront = front === undefined;
  let body = badFront || !head ? text : text.slice(head[0].length);
  front ||= {};
  // eslint-disable-next-line no-control-regex
  const tidy = (s) => s.replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '');
  const names = pathOf(path);
  const base = names.at(-1).replace(/\.(?:md|markdown)$/i, '');
  const title = tidy(typeof front.title === 'string' && front.title.trim() ? front.title : base).replace(/\s+/g, ' ').trim().slice(0, 120) || 'No name';
  // What else the front matter says is somebody's work: it goes under the text.
  const rest = Object.entries(front).filter(([k, v]) => !['title', 'aliases', 'alias', 'cssclass', 'cssclasses', 'position', ...TYPE].includes(k)
    && v !== null && !(Array.isArray(v) && !v.length)).map(([k, v]) => `${k}: ${sayField(v)}`);
  body = tidy(body).trim();
  return { path, title, kind: guess(front, names.slice(0, -1)), badFront,
    aliases: [front.aliases, front.alias].flat().filter((a) => typeof a === 'string'),
    text: [body, tidy(rest.join('\n'))].filter(Boolean).join('\n\n') };
}

/** One of ours: the fields, and each text where `sections` says it belongs. */
function together(group, front, body) {
  const rec = { ...(isObject(front.more) ? front.more : {}) };
  for (const [k, v] of Object.entries(front)) if (!RESERVED.has(k)) rec[k] = v;
  if (typeof rec.name !== 'string') rec.name = 'No name';
  for (const k of ['picture', 'portrait', 'image']) if (typeof rec[k] === 'string' && !/^(?:data:image\/|\[\[Pictures\/)/.test(rec[k])) delete rec[k];
  const { sections } = front;
  const lines = body.split('\n');
  const found = [];
  const loose = [];
  let into = loose;
  const seen = new Set();
  for (const line of lines) {
    const m = line.match(MARKED);
    const n = m && !m[1] ? Number(m[3]) : 0;
    if (n && n <= sections.length && !seen.has(n)) {
      seen.add(n);
      into = [];
      found.push({ n: n - 1, lines: into });
    } else into.push(m?.[1] ? line.slice(1) : line);
  }
  const textOf = (ls) => {
    // The empty line under the heading and the one after the text are not in it.
    const own = ls[0] === '' ? ls.slice(1) : [...ls];
    if (own.length > 1 && own.at(-1) === '') own.pop();
    return own.join('\n');
  };
  const texts = found.map((f) => ({ meta: isObject(sections[f.n]) ? sections[f.n] : {}, text: textOf(f.lines) }));
  const typed = loose.join('\n').trim();
  if (group === 'pages') {
    if (!Array.isArray(rec.parts)) {
      rec.parts = texts.map(({ meta, text }) => ({ ...meta, text }));
      sections.forEach((s, i) => { if (isObject(s) && 'raw' in s) rec.parts.splice(i, 0, s.raw); });
      for (const p of rec.parts) if (isObject(p) && typeof p.text === 'string' && !goodId(p.id)) p.id = `pt-${longHash(p.text)}`;
    }
    if (typed) rec.parts.unshift({ id: `pt-${longHash(typed)}`, text: typed, who: 'dm' });
    if (!PAGE_KINDS.includes(rec.kind)) rec.kind = 'lore';
  } else {
    const has = KINDS[group].texts;
    for (const { meta, text } of texts) {
      if (!Object.hasOwn(has, meta.field)) continue;
      if (meta.field === 'notes') rec.notes = [...(Array.isArray(rec.notes) ? rec.notes : []), text]; else rec[meta.field] = text;
    }
    if (typed) {
      const field = Object.keys(has).at(-1);
      if (field === 'notes') rec.notes = [...(Array.isArray(rec.notes) ? rec.notes : []), typed];
      else rec[field] = [typed, rec[field]].filter(Boolean).join('\n\n');
    }
  }
  return { rec };
}

/** The pictures a note of ours names: [[field, path]]. */
export const picturesOf = (note) => (note.own ? Object.entries(note.rec) : [])
  .map(([k, v]) => [k, typeof v === 'string' && v.match(/^\[\[(Pictures\/[^[\]|]+)\]\]$/)?.[1]]).filter(([, p]) => p);
const TYPES = { png: 'png', jpg: 'jpeg', webp: 'webp', gif: 'gif', avif: 'avif', svg: 'svg+xml' };
export function asPicture(path, bytes) {
  const type = TYPES[path.split('.').at(-1).toLowerCase()];
  return type ? `data:image/${type};base64,${toBase64(bytes)}` : null;
}

/* ------------------------------------------------------------------ */
/* in: what each becomes                                               */
/* ------------------------------------------------------------------ */

const hidden = (group, rec) => ({ ...hideAll(rec), ...HIDDEN[group] });

/** Every string that is exactly an id with a new one gets it, and links too. */
function renamed(v, ids) {
  if (typeof v === 'string') return ids.get(v) || v.replace(LINK, (all, name, kind, id) => (ids.has(id) ? `[${name}](${kind}/${ids.get(id)})` : all));
  if (Array.isArray(v)) return v.map((x) => renamed(x, ids));
  return isObject(v) ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, renamed(x, ids)])) : v;
}

const WIKI = /(\\+(?:\[\[)?)|(!?)\[\[([^[\]|\n]+)(?:\|([^\]\n]*))?\]\]/g;
const MD_LINK = /(!?)\[([^[\]\n]*)\]\((?:<([^<>\n]*)>|([^()\s]+))\)/g;
const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/;
const IMAGE = /\.(?:png|jpe?g|webp|gif|avif|svg|bmp|tiff?|heic)$/i;
export const isImage = (path) => IMAGE.test(path);
/** The most a person or a faction holds: every tap on a clock sends the campaign. */
const MOST_KEPT = 20000;
const PREFIX = { people: 'npc', pages: 'pg', factions: 'fac', places: 'reg' };

/**
 * What would happen. `notes` come from readNote(), `world` is { campaign,
 * campaigns, people, pages }, all of them and not only this campaign's.
 * `readers`: who can read what comes from the file. `as` is a Map of what the
 * DM made of a file: a kind, or 'skip'.
 *
 * { rows: [{ path, name, group, kind, state, rec, had, why, apply,
 *   does }], links,
 *   lost: [{ name, in }], images }. `state` is new, same, changed or left, and
 *   `does` what mergeNote() says of one that is here already.
 */
export function planNotes(notes, world, { readers = false, as = new Map() } = {}) {
  const { campaign } = world;
  const lists = { people: castOf(world.people, campaign), pages: castOf(world.pages, campaign),
    places: (campaign.regions || []).filter(isObject), factions: (campaign.factions || []).filter(isObject) };
  const byId = Object.fromEntries(Object.entries(lists).map(([g, l]) => [g, new Map(l.map((r) => [r.id, r]))]));
  const elsewhere = { people: new Set(world.people.map((r) => r.id)), pages: new Set(world.pages.map((r) => r.id)) };
  const byName = (g) => { const m = new Map(); for (const r of lists[g]) if (!m.has(fold(r.name))) m.set(fold(r.name), r); return m; };
  const people = byName('people');
  const factions = byName('factions');
  const pagesNamed = new Map();
  for (const p of lists.pages) pagesNamed.set(fold(p.name), [...(pagesNamed.get(fold(p.name)) || []), p]);
  const hash = (s) => longHash(`${campaign.id}\n${s}`);
  const words = (t) => t.replace(LINK, '$1').replace(WIKI, (all, slashes, bang, to, alias) => (slashes ? all : alias ?? to)).replace(/\s+/g, ' ').trim();

  const rows = [];
  const ids = new Map();
  const used = new Set();
  const made = { people: new Set(), factions: new Set() };
  for (const note of [...notes].sort((a, b) => (a.path < b.path ? -1 : 1))) {
    if (note.about) continue;
    if (note.left) { rows.push({ path: note.path, name: note.path, state: 'left', why: note.left }); continue; }
    const chosen = as.get(note.path);
    const row = { path: note.path, note };
    rows.push(row);
    if (note.own) {
      const { group } = note;
      let { id } = note.rec;
      if (used.has(`${group}/${id}`)) id = `${PREFIX[group]}-${hash(`copy\n${note.path}`)}`;
      else if (!byId[group].has(id) && elsewhere[group]?.has(id)) {
        // Another campaign on this computer has that one.
        id = `${PREFIX[group]}-${hash(`from\n${id}`)}`;
        ids.set(note.rec.id, id);
      }
      used.add(`${group}/${id}`);
      Object.assign(row, { group, kind: group === 'pages' ? note.rec.kind : group, id, name: note.rec.name, had: byId[group].get(id) });
    } else {
      const h = hash(`note\n${pathOf(note.path).join('/').toLowerCase()}`);
      const key = fold(note.title);
      // Brought in before from this very file, as whatever it was then.
      const before = ['pages', 'people', 'factions'].find((g) => byId[g].has(`${PREFIX[g]}-${h}`));
      let kind = chosen && chosen !== 'skip' ? chosen : note.kind;
      let group = before || (kind === 'people' || kind === 'factions' ? kind : 'pages');
      let had = before && byId[before].get(`${PREFIX[before]}-${h}`);
      if (!had && group !== 'pages') {
        const word = group === 'people' ? 'person' : 'faction';
        if (note.text.length > MOST_KEPT) row.why = `It is too long for a ${word}, so it is a page.`;
        else if (made[group].has(key)) row.why = `There is another ${word} of this name in the files, so this one is a page.`;
        if (row.why) { group = 'pages'; kind = 'lore'; } else had = (group === 'people' ? people : factions).get(key);
      }
      if (!had && group === 'pages') had = (pagesNamed.get(key) || []).find((p) => (p.parts || []).some((x) => typeof x?.text === 'string' && words(x.text) === words(note.text)));
      if (made[group]) made[group].add(key);
      if (group === 'pages' && !PAGE_KINDS.includes(kind)) kind = 'lore';
      if (!had && group === 'pages' && pagesNamed.has(key)) row.why ||= 'There is already a page of this name.';
      Object.assign(row, { group, kind: group === 'pages' ? had?.kind || kind : group, h, id: had?.id || `${PREFIX[group]}-${h}`, name: note.title, had });
    }
    if (row.had?._error) Object.assign(row, { state: 'left', why: 'The one that is here is damaged. A daily copy can be put back in Settings.' });
    else if (chosen === 'skip') Object.assign(row, { state: 'left', why: 'You left it out.', id: note.own ? row.id : row.had?.id });
    else if (note.own && note.group === 'places' && !row.had && !readers) {
      Object.assign(row, { state: 'left', why: 'Players see the name of every region, so it comes only with who can read what.' });
    }
  }

  // Where a [[name]] leads: this path, the end of a path, a file name, another
  // name it goes by, or one entry that is here already.
  const to = new Map();
  const put = (key, row, weight) => { const had = to.get(key); if (!had || weight < had.weight) to.set(key, { row, weight }); };
  for (const row of rows) {
    if (!row.id) continue;
    const names = pathOf(row.path).map(fold);
    names[names.length - 1] = names.at(-1).replace(/\.(?:md|markdown)$/, '');
    for (let i = 0; i < names.length; i += 1) put(names.slice(i).join('/'), row, i ? names.length : 0);
    for (const a of row.note.aliases || []) put(fold(a), row, 1000);
  }
  const here = new Map();
  for (const [group, list] of Object.entries(lists)) {
    for (const r of list) { const k = fold(r.name); here.set(k, here.has(k) ? null : { group, id: r.id, name: r.name }); }
  }
  const find = (target, from) => {
    const names = pathOf(target.replace(/[#^].*$/, '')).map(fold);
    if (!names.length) return target.trim().startsWith('#') ? from : null;
    names[names.length - 1] = names.at(-1).replace(/\.(?:md|markdown)$/, '');
    const near = [...pathOf(from.path).slice(0, -1).map(fold), ...names].join('/');
    return (to.get(near) || to.get(names.join('/')))?.row || here.get(names.at(-1)) || null;
  };
  const lost = new Map();
  let links = 0;
  let images = 0;
  function join(text, row) {
    if (row.note.own) {
      return text.replace(WIKI, (all, slashes, bang, target, alias) => {
        if (slashes) return all.endsWith('[[') ? all.slice(1) : all;
        const it = find(target, row);
        if (!it) { lost.set(target, [...(lost.get(target) || []), row.path]); return all; }
        links += 1;
        return `${bang}[${alias ?? target}](${it.group}/${it.id})`;
      });
    }
    const link = (all, bang, target, alias) => {
      if (IMAGE.test(target)) { images += 1; return `(picture: ${alias && !/^\d+(x\d+)?$/.test(alias) ? alias : pathOf(target).at(-1) || target})`; }
      const it = find(target, row);
      if (!it) { const name = target.replace(/[#^].*$/, '').trim() || target; lost.set(name, [...(lost.get(name) || []), row.path]); return all; }
      links += 1;
      const name = String(it.name || '');
      const part = target.match(/#\^?([^#]+)$/)?.[1];
      const own = linkTo(it.group, it.id, name);
      const said = alias?.trim() || '';
      // The app shows the name a target has now, so other words stay beside it.
      const known = !said || fold(name) === fold(said) || fold(said) === fold(target) || fold(said) === fold(pathOf(target).at(-1));
      return known ? `${own}${part && !target.includes('^') ? ` (${part.trim()})` : ''}` : `${said} (${own})`;
    };
    return text.split(CODE).map((bit, i) => (i % 2 ? bit : bit
      .replace(WIKI, (all, slashes, bang, target, alias) => (slashes ? all : link(all, bang, target, alias)))
      .replace(MD_LINK, (all, bang, alias, wrapped, bare) => {
        let target = wrapped ?? bare;
        if (/^[a-z][a-z0-9+.-]*:/i.test(target)) {
          if (bang) { images += 1; return `(picture: ${alias || 'on the web'})`; }
          return all;
        }
        try { target = decodeURIComponent(target); } catch { /* as it is written */ }
        return IMAGE.test(target) || /\.(?:md|markdown)(?:#|$)/i.test(target) ? link(all, bang, target, alias) : all;
      }))).join('');
  }

  for (const row of rows) {
    if (row.state || !row.note) continue;
    if (row.note.own) {
      const { group } = row;
      let rec = ids.size ? renamed(row.note.rec, ids) : { ...row.note.rec };
      rec.id = row.id;
      if (group === 'pages') rec.parts = rec.parts.map((p) => (isObject(p) && typeof p.text === 'string' ? { ...p, text: join(p.text, row) } : p));
      else {
        for (const f of Object.keys(KINDS[group].texts)) {
          if (typeof rec[f] === 'string') rec[f] = join(rec[f], row);
          else if (Array.isArray(rec[f])) rec[f] = rec[f].map((t) => (typeof t === 'string' ? join(t, row) : t));
        }
      }
      const asRead = rec;
      if (!readers) rec = hidden(group, rec);
      const texts = group === 'pages' ? ['parts'] : Object.keys(KINDS[group].texts);
      const meet = (now) => mergeNote({ group, now, raw: row.note.rec, rec: asRead, was: row.note.was, readers, texts });
      const { rec: met, ...does } = row.had ? meet(row.had) : {};
      if (row.had) row.does = does;
      row.state = !row.had ? 'new' : same(row.had, met) ? 'same' : 'changed';
      // Fields it cannot do without, for a note somebody took them out of.
      if (group === 'places') rec = { ...newRegion(rec.name), ...rec };
      if (group === 'factions') rec = { ...newFaction(rec.name), ...rec };
      row.rec = rec;
      row.apply = (now) => meet(now).rec;
      continue;
    }
    const text = join(row.note.text, row);
    const { h, had, group } = row;
    if (group === 'pages') {
      const part = { id: `pt-${h}`, text, who: 'dm' };
      const parts = (p) => (Array.isArray(p.parts) ? p.parts : []);
      // What the file said, and what that was here, when it last came in.
      const broughtIn = `${markOf(row.note.text)}.${markOf(text)}`;
      row.rec = { id: row.id, kind: row.kind, name: row.name, shown: false, parts: [part], source: row.path, broughtIn };
      const meet = (now) => {
        const ours = parts(now).find((p) => p?.id === part.id);
        const [a, b] = typeof now.broughtIn === 'string' ? now.broughtIn.split('.') : [];
        const mine = !ours || markOf(ours.text) !== b;                 // changed here, or removed
        if (!now.id.endsWith(h) || parts(now).some((p) => p?.text === text) || (a === markOf(row.note.text) && mine)) return { rec: now };
        const said = ours && mine ? bothWordings(ours.text, null, text) : text;
        if (said === ours?.text) return { rec: now };
        return { rec: { ...now, broughtIn, parts: ours ? parts(now).map((p) => (p === ours ? { ...p, text: said, who: 'dm' } : p)) : [...parts(now), part] },
          [ours && mine ? 'both' : 'took']: ['parts'], hid: Boolean(ours && ours.who !== 'dm') };
      };
      const { rec: met, ...does } = had ? meet(had) : {};
      if (had) row.does = does;
      row.state = !had ? 'new' : met === had ? 'same' : 'changed';
      row.apply = (now) => meet(now).rec;
    } else if (group === 'people') {
      const has = (n) => !text || (n.notes || []).includes(text);
      row.rec = { id: row.id, name: row.name, disposition: 0, notes: text ? [text] : [], shown: false };
      row.state = !had ? 'new' : has(had) ? 'same' : 'changed';
      row.does = { took: ['notes'] };
      row.apply = (now) => (has(now) ? now : { ...now, notes: [...(now.notes || []), text] });
    } else {
      const has = (f) => !text || String(f.agenda || '').includes(text);
      row.rec = { ...newFaction(row.name, rows.indexOf(row)), id: row.id, agenda: text };
      row.state = !had ? 'new' : has(had) ? 'same' : 'changed';
      row.does = { took: ['agenda'] };
      row.apply = (now) => (has(now) ? now : { ...now, agenda: [now.agenda, text].filter(Boolean).join('\n\n') });
    }
  }
  return { rows, links, images, lost: [...lost].map(([name, paths]) => ({ name, in: paths })) };
}
