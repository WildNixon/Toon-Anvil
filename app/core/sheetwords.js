/**
 * A hero out of words: a homemade sheet, a page of notes, a stat block or a
 * story, where no box says what is what. Pure; nothing here asks a server or a
 * model.
 *
 * The text is read in small pieces, a sentence or a part of a line, and each
 * piece may give evidence for a fact: a label with its value is the best, then
 * a set phrase ("8th-level wizard"), then a sentence about the hero, and last a
 * hint. Only the first three fill something in. What is a hint, and what two
 * pieces say differently, comes back in `likely` with the words it was found
 * in, and the player is asked.
 *
 * Most of the work is to know whose fact it is. "Her brother is a wizard" says
 * nothing of her class, and neither does "she used to be a fighter": a sentence
 * counts when the hero is its subject and no word turns it round.
 *
 * The text is a stranger's. Every pattern here has bounded repeats, and names
 * out of the lists are compared word by word and never made into a pattern.
 */

import { ABILITIES, ABILITY_NAMES, abilityMod, proficiencyBonus, SKILLS } from './rules2024.js';

const MOST = 120_000;              // letters read
const MOST_STORY = 60_000;         // letters kept as a story
const LABEL = 4, PHRASE = 3, SENTENCE = 2, HINT = 1;

/* ------------------------------------------------------------------ */
/* words, numbers and names                                            */
/* ------------------------------------------------------------------ */

const NUMBERS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen', 'twenty'];
const ORDINALS = ['', 'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth', 'thirteenth', 'fourteenth', 'fifteenth', 'sixteenth', 'seventeenth', 'eighteenth', 'nineteenth', 'twentieth'];
const NUM = `\\d{1,2}|${NUMBERS.slice(1).sort((a, b) => b.length - a.length).join('|')}`;
const ORD = `\\d{1,2}(?:st|nd|rd|th)|${ORDINALS.slice(1).sort((a, b) => b.length - a.length).join('|')}`;
function numberOf(word) {
  const w = String(word || '').toLowerCase();
  if (/^\d/.test(w)) return parseInt(w, 10);
  const n = NUMBERS.indexOf(w);
  return n > 0 ? n : Math.max(0, ORDINALS.indexOf(w)) || null;
}

const plain = (s) => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
/** The words of a text with where they stand: [{ w, at, end }]. */
function wordsOf(text) {
  const out = [];
  for (const m of text.matchAll(/[\p{L}\p{N}]+(?:'\p{L}+)*/gu)) out.push({ w: plain(m[0]), at: m.index, end: m.index + m[0].length });
  return out;
}
const one = (w) => { const v = w === 'armour' ? 'armor' : w; return v.length < 4 ? v : /(?:ch|sh|x)es$/.test(v) ? v.slice(0, -2) : /[^s']s$/.test(v) ? v.slice(0, -1) : v; };

/** A list to look names up in: the first word of each leads to the whole ones, the longest first. `single` takes plurals too. */
function indexOf(list, { single = false, also = () => [] } = {}) {
  const map = new Map();
  for (const x of list || []) {
    if (!x?.name) continue;
    for (const name of [x.name, ...also(x)]) {
      const key = wordsOf(String(name)).map((t) => (single ? one(t.w) : t.w));
      if (!key.length || key.join('').length < 2) continue;
      if (!map.has(key[0])) map.set(key[0], []);
      map.get(key[0]).push({ key, x });
    }
  }
  for (const rows of map.values()) rows.sort((a, b) => b.key.length - a.key.length);
  return { map, single };
}
/** Where names of the list stand in the text: [{ x, at, end, text }]. */
function namesIn(text, { map, single }) {
  if (!map.size) return [];
  const words = wordsOf(text);
  const w = single ? words.map((t) => one(t.w)) : words.map((t) => t.w);
  const out = [];
  for (let i = 0; i < words.length; i += 1) {
    const hit = (map.get(w[i]) || []).find(({ key }) => key.every((k, n) => w[i + n] === k));
    if (!hit) continue;
    const last = words[i + hit.key.length - 1];
    out.push({ x: hit.x, at: words[i].at, end: last.end, text: text.slice(words[i].at, last.end) });
    i += hit.key.length - 1;
  }
  return out;
}

const oneSpace = (s) => s.replace(/\s+/g, ' ').trim();
/** A few words of the page around what was found. */
function quoteOf(text, at = 0) {
  const from = at > 110 ? text.indexOf(' ', at - 90) + 1 : 0;
  const cut = text.slice(from, from + 170);
  const words = oneSpace(cut.length < 170 ? cut : cut.replace(/\s\S*$/, ''));
  return `${from ? '...' : ''}${words}${from + 170 < text.length ? '...' : ''}`;
}

/* ------------------------------------------------------------------ */
/* the labels of a sheet                                               */
/* ------------------------------------------------------------------ */

const LABELS = {
  name: ['character name', 'char name', 'hero name', 'name of character', 'name'],
  classes: ['class and level', 'class & level', 'class / level', 'class/level', 'classes and levels', 'class & levels', 'class (level)', 'character class', 'class(es)', 'classes', 'class'],
  level: ['character level', 'total level', 'level', 'lvl', 'lv'],
  subclass: ['subclass', 'sub class', 'sub-class', 'archetype'],
  species: ['species', 'race', 'ancestry', 'species / race', 'race / species', 'race/species', 'species/race'],
  background: ['background'],
  hp: ['hit point maximum', 'hit points maximum', 'maximum hit points', 'max hit points', 'max. hit points', 'hit points max', 'hp max', 'max hp', 'max. hp', 'hit points', 'hp', 'health'],
  ac: ['armor class', 'armour class', 'ac'],
  speed: ['walking speed', 'speed', 'movement'],
  skills: ['skill proficiencies', 'proficient skills', 'trained skills', 'class skills', 'skills & proficiencies', 'skills and proficiencies', 'skills', 'proficiencies', 'proficient in', 'proficient with'],
  expertise: ['expertise in', 'expertise'],
  spells: ['spells known', 'known spells', 'prepared spells', 'spells prepared', 'prepared', 'memorized', 'spell list', 'spellbook', 'spells', 'cantrips known', 'cantrips', 'cantrip', 'magic'],
  gear: ['equipment', 'inventory', 'gear', 'items', 'magic items', 'backpack', 'pack', 'possessions', 'belongings', 'weapons and armor', 'weapons & armor', 'weapons', 'weapon', 'armor worn', 'armor', 'armour', 'carrying', 'carries', 'in the bag', 'in her bag', 'in his bag', 'in their bag', 'in my bag', 'treasure', 'loot', 'stuff', 'attacks', 'tools'],
  coins: ['coins', 'coin', 'money', 'currency', 'purse', 'wealth', 'gold'],
  others: ['allies & organizations', 'allies and organizations', 'allies', 'party', 'party members', 'friends', 'enemies', 'enemy', 'rivals', 'rival', 'family', 'companions', 'companion', 'npcs', 'contacts', 'familiar', 'pet', 'mount', 'mother', 'father', 'brother', 'sister', 'mentor', 'patron', 'nemesis', 'villain'],
  story: ['backstory', 'back story', 'character backstory', 'story', 'biography', 'bio', 'personality traits', 'personality', 'ideals', 'ideal', 'bonds', 'bond', 'flaws', 'flaw', 'appearance', 'looks', 'description', 'goals', 'goal', 'secrets', 'secret', 'notes', 'motivation', 'quirks', 'fears'],
  concept: ['character concept', 'concept', 'pitch', 'character', 'hero', 'playing', 'pc'],
  about: ['alignment', 'languages', 'age', 'height', 'weight', 'eyes', 'hair', 'skin', 'gender', 'pronouns', 'deity', 'faith', 'home', 'homeland', 'size'],
  other: ['player name', 'player', 'played by', 'dungeon master', 'dm', 'gm', 'campaign', 'experience points', 'experience', 'xp', 'initiative bonus', 'initiative', 'init', 'proficiency bonus', 'prof. bonus', 'prof bonus', 'hit dice', 'hit die', 'spell save dc', 'spell dc', 'save dc', 'spell attack bonus',
    'spell attack', 'spellcasting ability', 'spellcasting class', 'spellcasting', 'passive perception', 'passive wisdom', 'passive wisdom (perception)', 'saving throws', 'saving throw proficiencies', 'saves', 'senses', 'resistances', 'inspiration', 'heroic inspiration', 'temporary hit points', 'current hit points',
    'temp hp', 'current hp', 'death saves', 'successes', 'failures', 'features & traits', 'features and traits', 'features', 'feats', 'feat', 'traits', 'actions', 'bonus actions', 'reactions', 'damage', 'dmg', 'atk', 'attack', 'attacks & spellcasting', 'spell slots', 'slots', 'range', 'date', 'page', 'cp', 'sp', 'ep', 'gp', 'pp', 'other proficiencies & languages',
    'other proficiencies and languages', 'faction', 'symbol', 'cr', 'challenge', 'total', 'expended', 'score', 'modifier', 'character sheet', 'mod', 'save'],
};
const SKILL_NAMES = Object.keys(SKILLS);
const KEY_OF = new Map(Object.entries(LABELS).flatMap(([k, names]) => names.map((n) => [n, k])));
for (const a of ABILITIES) { KEY_OF.set(a, a); KEY_OF.set(ABILITY_NAMES[a].toLowerCase(), a); }
const asPattern = (names) => names.sort((a, b) => b.length - a.length).map((n) => n.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&').replace(/ /g, '\\s+')).join('|');
const ANY_LABEL = asPattern([...KEY_OF.keys()]);
const MARKS = '[\\s*#>_\\u2022\\u25aa\\u2013\\u2014-]*';
const AT_START = new RegExp(`^${MARKS}(${ANY_LABEL})(?![\\p{L}\\p{N}'])[*_]*\\s*(:|=|\\.(?=\\s)|[-\\u2013\\u2014](?=\\s)|)[*_]*\\s*(.*)$`, 'iu');
const INSIDE = new RegExp(`(?<![\\p{L}'-])(?:${ANY_LABEL})\\s*[:=]`, 'giu');
const HEAD_LABEL = /\s(?=(?:Class|Level|Lvl|Species|Race|Background|Subclass|Alignment|Player|Armor Class|Hit Points|Speed|Initiative)\b)/g;
const SPELL_LEVEL = new RegExp(`^${MARKS}(?:(?:${ORD})[- ]level|level\\s+(?:[1-9]))(?:\\s+(?:spells?|slots?))?(?:\\s*\\([^)]{0,30}\\))?\\s*[:\\u2013\\u2014-]?\\s*(.*)$`, 'i');

const KIN = 'father|mother|parents?|brothers?|sisters?|siblings?|twin|uncle|aunt|cousins?|grand(?:father|mother|son|daughter|parents|child)|sons?|daughters?|child(?:ren)?|wife|husband|spouse|lover|fianc[e\u00e9]e?|friends?|rivals?|enem(?:y|ies)|nemesis|mentors?|teachers?|masters?|tutors?|apprentices?|students?|captains?|commanders?|bosse?s?|patrons?|partners?|companions?|allies|ally|famil(?:y|iar)|king|queen|lord|lady|neighbou?rs?|guards?|village|clan|tribe|people|party|crew|ancestors?|horse|dog|pet|player|dm';
const KIN_RE = new RegExp(`\\b(?:my|her|his|their|our|the|an?|\\p{Lu}[\\p{L}'-]{1,30}'s)\\s+(?:[\\p{L}-]{1,20}\\s+){0,3}(?:${KIN})\\b`, 'iu');
const ANY_KIN = new RegExp(`\\b(?:${KIN})\\b`, 'i');
/** Words that make a sentence say the opposite, or say it of another time, or only as a wish. */
const TURNED = /\b(?:not|never|no|nor|neither|cannot|without|hardly|almost|nearly|former(?:ly)?|once|ex|failed|would-be|aspiring|future|fake|false|supposed(?:ly)?|so-called|self-styled|wannabe|want(?:s|ed)?|wish(?:es|ed)?|hopes?|hoped|dreams?|dreamed|pretend(?:s|ed|ing)?|poses?|posed|posing|disguised?|mistaken|if|unless|would|could|might|will|refuse[sd]?|hates?|hated|used to|no longer|anymore|any more|isn't|wasn't|aren't|don't|doesn't|didn't|won't|can't)\b/i;
/** Somebody says or thinks it. */
const HEARSAY = /\b(?:think(?:s|ing)?|thought|believes?|believed|says?|said|tells?|told|claims?|claimed|calls?|called|imagines?|assumes?|assumed|suspects?|rumou?rs?|if|unless|until|wish(?:es)?|as though|pretends?|pretending|dreams?|dreamed|insists?|swears?)\b/i;
/** What makes of "wizard" another word: a wizard hunter is no wizard. */
const AFTER_NAME = /^(?:\s+(?:hunter|slayer|killer|hater|friend|lover|trainee|apprentice|wannabe|student|sympathi[sz]er|expert|impostor|tower|guild|school|academy|lord|king|queen|clan|village|city|town|war|blood|half|ancestry|ancestor|heritage|parents?|father|mother|family|friends?|to be|in training|in name|in disguise|at heart|once|long ago|before)\b|-\p{L}|\s+or\b)/iu;

/* ------------------------------------------------------------------ */
/* cutting the text up                                                 */
/* ------------------------------------------------------------------ */

const tidy = (text) => String(text ?? '').slice(0, MOST).replace(/\r\n?/g, '\n').normalize('NFKC').replace(/[\u2018\u2019\u02bc\u00b4`]/g, "'").replace(/[\u201c\u201d\u201e\u00ab\u00bb]/g, '"')
  .replace(/\u2212/g, '-').replace(/[\u00ad\u200b-\u200f\u2028-\u202e\ufeff]/g, '').replace(/[^\S\n\t]/g, ' ').replace(/[\u0000-\u0008\u000b-\u001f]/g, ' ')
  // "What class are you? Barbarian" is a label and its value too.
  .replace(/^[ \t]*wh(?:at|ich)\b[^?\n]{0,40}\b(name|class|level|species|race|background)\b[^?\n]{0,40}\?[ \t]*(?=\S)/gim, '$1: ')
  // "Class ....... Druid": dots that lead the eye.
  .replace(/([^\s.])[ \t]*\.(?:[ \t]?\.){1,80}[ \t]*(?=[^\s.])/g, (all, a) => (/^.\.{3}[ \t]*$/.test(all) ? all : `${a}: `));

/** One word to a line, as some makers of PDFs leave it: put together again, with a new line for each label. */
function together(lines) {
  const full = lines.filter((l) => l.trim());
  // Numbers stand alone on many a sheet, so only lines with letters are counted.
  const worded = full.filter((l) => /\p{L}/u.test(l));
  if (worded.length < 10 || worded.filter((l) => !/\s/.test(l.trim())).length < worded.length * 0.9) return lines;
  const all = oneSpace(full.join(' '));
  const start = new RegExp(`(?<![\\p{L}\\p{N}'-])(?:${ANY_LABEL}|${asPattern([...SKILL_NAMES])})(?![\\p{L}\\p{N}'-])`, 'giu');
  let out = '';
  let at = 0;
  for (const m of all.matchAll(start)) {
    if (!/^\p{Lu}/u.test(m[0])) continue;
    out += `${all.slice(at, m.index)}\n${m[0]} `;
    at = m.index + m[0].length;
  }
  return (out + all.slice(at)).split('\n').map((l) => l.replace(/ {2,}/g, ' '));
}

const pageLine = (l) => /^\W*(?:page\s*)?\d{1,3}(?:\s*(?:\/|of)\s*\d{1,3})?\W*$/i.test(l) || /^\W*$/.test(l);
const SMALL = new Set(['the', 'a', 'is', 'was', 'i', 'he', 'she', 'they', 'his', 'her', 'my', 'their', 'and', 'by', 'to', 'in', 'on', 'had', 'has', 'that', 'who', 'but', 'when', 'not', 'it']);
function isProse(line) {
  const words = line.match(/\p{L}[\p{L}'-]*/gu) || [];
  if (words.length < 6) return false;
  const low = words.filter((w) => /^\p{Ll}/u.test(w)).length;
  return low >= words.length * 0.5 && (words.filter((w) => SMALL.has(w.toLowerCase())).length > 1 || /[.!?]["')]*\s*$/.test(line) || words.length >= 9);
}

/** The label that a part of a line begins with: { key, sep, rest }, or null. */
function labelOf(part) {
  const m = AT_START.exec(part);
  if (!m) return null;
  return { key: KEY_OF.get(oneSpace(m[1]).toLowerCase()), word: m[1], sep: m[2], rest: m[3].replace(/[*_]+$/, '').trim() };
}

/** The parts of a line that stand beside each other. */
function partsOf(line, prose) {
  const out = [];
  for (const wide of line.split(/\s{3,}|\t+|\s*\|\s*|\s+\u2022\s+/)) {
    if (!wide.trim()) continue;
    let at = 0;
    const cuts = [];
    if (!prose) {
      for (const m of wide.matchAll(INSIDE)) {
        const before = wide.slice(at, m.index);
        // "Her dog's name: Biscuit" is one label, and none of the hero's.
        if (before.trim() && !/'s?\s*$|\d(?:st|nd|rd|th)[- ]?$/i.test(before) && !ANY_KIN.test(before) && !(/^name/i.test(m[0]) && /\p{L}\s?$/u.test(before))) { cuts.push(m.index); at = m.index; }
      }
      if (!cuts.length && labelOf(wide)) for (const m of wide.matchAll(HEAD_LABEL)) if (m.index > 3 && !/(?:armou?r|and|&|\/|spellcasting)\s*$/i.test(wide.slice(0, m.index))) cuts.push(m.index);
    }
    [0, ...cuts].forEach((c, i) => { const p = wide.slice(c, cuts[i] ?? undefined).trim(); if (p) out.push(p); });
  }
  return out.slice(0, 60);
}

/** "hes" and "im", as people type them. Only for reading: the story keeps the player's own letters. */
const typed = (s) => s.replace(/\b(he|she|it|there)s\b/gi, "$1's").replace(/\bim\b/g, "I'm").replace(/\bive\b/g, "I've").replace(/\btheyre\b/gi, "they're").replace(/(?<![\p{L}'.])i(?=\s|'m\b|'ve\b)/gu, 'I');
const SHORT_FORM = /\b(?:mr|mrs|ms|dr|st|ft|lb|lbs|vs|etc|e\.g|i\.e|no|max|prof|approx)\.$/i;
function sentencesOf(paragraph) {
  const out = [];
  let had = '';
  for (const s of paragraph.split(/(?<=[.!?]["')]?)\s+(?=["'(]?[\p{Lu}\d])|\n+/u)) {
    had = had ? `${had} ${s}` : s;
    if (SHORT_FORM.test(had) && had.length < 400) continue;
    if (had.trim()) out.push(had.trim());
    had = '';
  }
  if (had.trim()) out.push(had.trim());
  // Nobody writes a sentence of 1500 letters, and each is looked at from many sides.
  return out.flatMap((s) => (s.length <= 1500 ? [s] : s.match(/[^]{1,1500}(?=\s|$)|[^]{1500}/g) || []));
}

/**
 * The text as pieces: { parts: [{ text, line, label, own }], sentences: [text], story }.
 * `own` is false in a list of other people. A line of prose is in the sentences, any other in the parts.
 */
function cutUp(text, { laid = false } = {}) {
  const lines = together(tidy(text).split('\n'));
  const rows = lines.map((raw) => {
    const line = raw.trimEnd();
    const label = labelOf(line);
    // "Skills: Arcana and history" is a list, however many small words it has. A label without a sign may be the first word of a sentence.
    const told = label?.sep && label.key === 'story' && label.rest.split(/\s+/).length > 3;
    const listed = label && label.sep && !['story', 'concept'].includes(label.key);
    return { line, label, prose: told || !listed && !pageLine(line) && isProse(label?.sep ? label.rest : line), blank: !line.trim() };
  });
  // The rest of a sentence that was broken off at the end of a line.
  for (let i = 1; i < rows.length; i += 1) {
    const [a, b] = [rows[i - 1], rows[i]];
    if (!b.prose && !b.blank && a.prose && !/[.!?:]["')]*$/.test(a.line) && !(b.label?.sep) && !pageLine(b.line) && /^\s*[\p{Ll}\d("']|[.!?]["')]*$|^\s*\S+$/u.test(b.line)) b.prose = true;
  }
  // And the beginning of one: "The bells," and the next line goes on in small letters.
  for (let i = rows.length - 2; i >= 0; i -= 1) {
    const [a, b] = [rows[i], rows[i + 1]];
    if (!a.prose && !a.blank && !a.label && b.prose && /^\s*\p{Ll}/u.test(b.line) && a.line.trim().split(/\s+/).length > 3 && !/[.!?:]["')]*$|\d\s*$/.test(a.line)) a.prose = true;
  }
  // "History" is a skill, and over a story it is a heading.
  rows.forEach((r, i) => { if (/^\W*(?:history|life)\W*$/i.test(r.line) && rows.slice(i + 1).find((x) => !x.blank)?.prose) r.label = { key: 'story', word: 'history', sep: ':', rest: '' }; });
  // Where columns are kept apart, a line runs across them: its parts are good, and no sentence is.
  if (laid) for (const r of rows) r.prose = false;
  const parts = [];
  const paragraphs = [];
  const story = [];
  let open = null;
  let section = '';
  let title = '';                       // a heading waits until something stands under it
  const tell = (s) => { if (title) story.push(title); title = ''; story.push(s); };
  rows.forEach((r, i) => {
    if (r.blank) { open = null; if (section !== 'story') section = ''; if (story.length && story.at(-1) !== '') story.push(''); return; }
    if (pageLine(r.line)) {
      // A number alone may be a score, and is no part of a story.
      if (/^\s*[+-]?\d{1,3}\s*$/.test(r.line)) parts.push({ text: r.line.trim(), line: i, label: null, own: section !== 'others', section });
      return;
    }
    const key = r.label && (r.label.sep || !r.label.rest) ? r.label.key : null;
    if (key) section = key;
    if (r.prose) {
      const words = r.label?.sep ? r.label.rest : r.line.trim();
      const about = key === 'others' || (section === 'others' && !key);
      if (open && open.others === about && !/[.!?:]["')]*$/.test(open.text)) open.text += open.text.endsWith('-') && /^\p{Ll}/u.test(words) ? `\b${words}` : ` ${words}`;
      else { open = { text: words, others: about, label: r.label?.sep ? r.label.key : null }; paragraphs.push(open); }
      open.text = open.text.replace(/-\u0008/, '');
      const before = story.at(-1);
      if (before && open.told && open.text !== words) story[story.length - 1] = open.text === words ? before : `${before}${before.endsWith('-') && /^\p{Ll}/u.test(words) ? '' : ' '}${words}`;
      else tell(oneSpace(r.line));
      open.told = true;
      return;
    }
    open = null;
    if (parts.length > 5000) return;
    const next = rows.slice(i + 1, i + 3).find((x) => !x.blank);
    if (key && !r.label.rest) { if (['story', 'others', 'about'].includes(key)) title = oneSpace(r.line); else title = ''; }
    else if (section === 'story' || key === 'others' || key === 'about' || (!key && section === 'others')) tell(oneSpace(r.line));
    else if (!r.label && next?.prose && !/\d.*\d/.test(r.line)) tell(oneSpace(r.line));
    for (const p of partsOf(r.line, false)) if (!laid || labelOf(p) || !isProse(p) && !/^\p{Ll}/u.test(p)) parts.push({ text: p, line: i, label: r.label?.word === 'history' ? r.label : labelOf(p), own: section !== 'others', section });
  });
  for (const p of paragraphs) p.text = typed(p.text);
  return { rows, parts, paragraphs, story: story.join('\n').replace(/\n{3,}/g, '\n\n').trim() };
}

/* ------------------------------------------------------------------ */
/* evidence                                                            */
/* ------------------------------------------------------------------ */

class Evidence {
  constructor() { this.rows = new Map(); this.no = new Set(); }
  add(kind, value, weight, quote, at = 0) {
    if (value === null || value === undefined || value === '') return;
    if (!this.rows.has(kind)) this.rows.set(kind, []);
    this.rows.get(kind).push({ value, weight, quote: quoteOf(quote, at) });
  }
  /** What the pieces agree on, or what to ask: { value, quote, sure, likely: [{ value, quote }] }. */
  settle(kind) {
    const best = new Map();
    for (const r of this.rows.get(kind) || []) {
      // "Ingrith" and "Ingrith Stonebraid" are one.
      if (kind === 'name') { const long = (this.rows.get(kind) || []).map((o) => o.value).filter((v) => ` ${v} `.includes(` ${r.value} `)).sort((a, b) => b.length - a.length)[0]; r.value = long; }
      const had = best.get(r.value);
      if (!had) best.set(r.value, { ...r, sum: r.weight });
      else { had.sum += r.weight; if (r.weight > had.weight) Object.assign(had, { weight: r.weight, quote: r.quote }); }
    }
    const all = [...best.values()].sort((a, b) => b.weight - a.weight || b.sum - a.sum);
    const strong = all.filter((r) => r.weight >= SENTENCE);
    // Two pieces that are both about the hero and say something else: nobody chooses here.
    if (strong.length === 1) return { ...strong[0], sure: true, likely: [] };
    return { value: null, sure: false, likely: (strong.length ? strong : all).slice(0, 4).map(({ value, quote }) => ({ value, quote })) };
  }
}

/* ------------------------------------------------------------------ */
/* who the page is about                                               */
/* ------------------------------------------------------------------ */

const NAME_WORD = "\\p{Lu}[\\p{L}]*(?:['-]\\p{L}+)*";
const NAME = `(?:${NAME_WORD})(?: {1,2}(?:(?:of|the|de|van|von|der|den|al|la|le|du|af|av|zu) ){0,2}(?:${NAME_WORD})| "[^"\\n]{1,24}"){0,5}`;
const NO_NAME = new Set(['half', 'people', 'nobody', 'everybody', 'everyone', 'many', 'few', 'two', 'three', 'only', 'here', 'never', 'maybe', 'perhaps', 'together', 'instead', 'during', 'under', 'over', 'the', 'a', 'an', 'i', 'my', 'her', 'his', 'their', 'our', 'she', 'he', 'they', 'it', 'we', 'you', 'this', 'that', 'these', 'when', 'while', 'then', 'there', 'after', 'before', 'as', 'in', 'on', 'at', 'to', 'for', 'from', 'with', 'by', 'and', 'but', 'or', 'if', 'now', 'today', 'once', 'born',
  'tonight', 'one', 'every', 'someday', 'years', 'both', 'since', 'until', 'although', 'though', 'because', 'despite', 'even', 'still', 'yet', 'so', 'not', 'no', 'later', 'long', 'some', 'most', 'all', 'last', 'next', 'raised', 'who', 'what', 'where', 'why', 'how', 'character', 'sheet', 'hero', 'level', 'class', 'race', 'species',
  'background', 'proficient', 'carries', 'speed', 'skills', 'armor', 'hit', 'spells', 'medium', 'small', 'humanoid', 'page', 'player', 'campaign', 'name', 'unknown', 'none', 'biography', 'backstory', 'pitch', 'notes', 'story', 'fifth', 'edition', 'chapter', 'part', 'our', 'its', 'dear', 'journal', 'diary', 'stats', 'about', 'alignment', 'equipment', 'inventory']);
const TITLES = new Set(['sister', 'brother', 'sir', 'dame', 'lady', 'lord', 'captain', 'old', 'young', 'father', 'mother', 'master', 'mistress', 'doctor', 'dr', 'sergeant', 'saint', 'matron', 'poor', 'little', 'big', 'uncle', 'aunt']);

const casedName = (s) => { const v = oneSpace(s); return /\p{Ll}/u.test(v) ? v : v.toLowerCase().replace(/(?<![\p{L}'])\p{L}/gu, (c) => c.toUpperCase()).replace(/ (Of|The|De|Van|Von|Der|Den) /g, (w) => w.toLowerCase()); };

/** A name that stands at the beginning of the words, or ''. */
function nameAt(words, known, { whole = false } = {}) {
  const m = new RegExp(`^\\s*(${NAME})`, 'u').exec(words);
  if (!m) return '';
  const name = m[1].trim();
  if (whole && words.slice(m[0].length).trim()) return '';
  const all = wordsOf(name).map((t) => t.w);
  if (NO_NAME.has(all[0]) || name.length < 2 || name.length > 60 || all.every((w) => NO_NAME.has(w))) return '';
  // "Elf Wizard" is what they are and not who.
  if (known(name).length || KEY_OF.has(name.toLowerCase())) return '';
  return casedName(name);
}

function readName(cut, known, ev) {
  const { rows, parts, paragraphs } = cut;
  const body = paragraphs.map((p) => p.text).join('\n');
  // Label and value, and the sheets that write the value over the label.
  const heads = parts.filter((p) => p.own && p.label);
  let below = 0, above = 0;
  const lineOf = (p, step) => { const at = parts.indexOf(p); const o = parts[at + step]; return o && !o.label ? o.text : ''; };
  for (const p of heads) {
    if (!['classes', 'species', 'background'].includes(p.label.key) || p.label.rest) continue;
    if (known(lineOf(p, 1)).length) below += 1;
    if (known(lineOf(p, -1)).length) above += 1;
  }
  cut.above = above > below;
  for (const p of heads.filter((x) => x.label.key === 'name')) {
    const { sep, rest } = p.label;
    if (rest) {
      if (sep || !/^(?:is|was|of)\b/i.test(rest)) { const n = sep ? oneSpace(rest).slice(0, 80) : nameAt(rest, known, { whole: true }); if (n && !labelOf(n) && !/^[_.\-\s]*$/.test(n)) ev.add('name', casedName(n), LABEL, p.text); }
    } else {
      const own = lineOf(p, cut.above ? -1 : 1);
      const n = nameAt(own, known, { whole: true });
      if (n) ev.add('name', n, below + above ? LABEL : HINT, `${p.label.word}: ${own}`);
    }
  }
  if (ev.settle('name').value) return;

  for (const s of paragraphs.filter((p) => !p.others).flatMap((p) => sentencesOf(p.text))) {
    for (const [re, weight] of [[/\bmy (?:full |real |whole )?name is\s+/iu, PHRASE], [/\bmy character(?:'s name)? is\s+/iu, SENTENCE], [/\bi(?: am|'m) (?:called|named)\s+/iu, PHRASE], [/\bmy (?:character|hero|pc|guy|girl|dude|lad)(?: is|'s) (?:called|named)\s+/iu, PHRASE], [/\b(?:they|people|friends|everyone|everybody)(?: \w+)? call me\s+/iu, HINT], [/^i(?: am|'m)\s+(?=\p{Lu})/iu, SENTENCE],
      [/\bname's\s+/iu, PHRASE], [/^I,\s+(?=\p{Lu}[^,]{1,60},)/u, PHRASE],
      [/^(?:his|her|their) (?:full |real )?name is\s+/iu, SENTENCE]]) {
      const m = re.exec(s);
      const n = m && !/\bnot\b/i.test(m[0]) && nameAt(s.slice(m.index + m[0].length), known);
      if (n) ev.add('name', n, weight, s);
    }
  }
  const own = paragraphs.filter((p) => !p.others).flatMap((p) => sentencesOf(p.text));
  own.forEach((s, i) => {
    const m = /^[^.]{0,60}\b(?:i am|i'm)\b[^.]{3,90}\b(?:called|named)\s+(?=\p{Lu})/iu.exec(s);
    const n = m && !ANY_KIN.test(m[0]) && nameAt(s.slice(m[0].length), known);
    if (n) ev.add('name', n, SENTENCE, s);
    // "I would like to bring Marrow Finch. She is a quiet goliath cleric."
    const bring = /\b(?:bring|play|playing|meet|introduce|is|about|this is)\s+(?=\p{Lu})/u.exec(s);
    const who = bring && nameAt(s.slice(bring.index + bring[0].length), known);
    if (who && s.replace(/[.!\s]+$/, '').endsWith(who) && /^(?:She|He|They)\s(?:is|are)\s/.test(own[i + 1] || '') && known(own[i + 1].slice(0, 90)).length) ev.add('name', who, SENTENCE, s);
  });
  if (ev.settle('name').value) return;

  // The title of the page, or the name before what they are: "Pell Underbough / Halfling Rogue 3".
  const top = rows.filter((r) => !r.blank).slice(0, 8);
  top.forEach((r, i) => {
    const line = r.line.replace(/^[\s*#>_-]+|[\s*_#]+$/g, '').replace(/^(?:(?:the )?(?:biography|story|tale|history|life|backstory|character sheet|sheet|notes|diary|journal)(?: of| for|:)|(?:pitch|concept|character|hero|pc|playing)\s*[:-])\s+/i, '');
    const n = nameAt(line, known);
    if (!n) return;
    const rest = line.slice(line.search(/\p{Lu}/u) + n.length);
    const after = known(rest.slice(0, 80));
    let name = n;
    // "Old Matron Ingrith Stonebraid" is Ingrith in every line below.
    const bits = n.split(' ');
    const used = bits.findIndex((b) => b.length > 2 && !TITLES.has(plain(b)) && new RegExp(`(?<!\\p{L})${b.replace(/[^\p{L}'-]/gu, '.')}(?!\\p{L})`, 'u').test(body));
    if (used > 0 && bits.slice(0, used).every((b) => TITLES.has(plain(b)) || !body.includes(b))) name = bits.slice(used).join(' ');
    if (after.length && (i === 0 || !/^\s*:/.test(rest)) && /^\s{3,}|^\s*(?:\([^)]{0,30}\)\s*)?(?:[,/|:-]|\u2013|\u2014|the\b|\()/.test(rest)) ev.add('name', name, PHRASE, line);
    else if (!rest.trim() && i < 3 && !r.prose) {
      const stat = rows.slice(0, 14).some((x) => /\b(?:humanoid|armor class|armour class)\b/i.test(x.line));
      if (used >= 0 || (stat && i === 0)) ev.add('name', name, SENTENCE, line);
      else if (bits.length <= 4) ev.add('name', name, HINT, line);
    }
  });
  if (ev.settle('name').value) return;
  // "Amaranth Voss is a tiefling paladin", unless the page is told by somebody who says "I".
  if (firstPerson(body)) return;
  const said = new Set();
  for (const s of paragraphs.filter((p) => !p.others).flatMap((p) => sentencesOf(p.text))) {
    const n = nameAt(s, known);
    if (n && new RegExp(`^.{0,${s.search(/\p{Lu}/u) + n.length + 2}}(?:\\s*\\([^)]{0,30}\\))?\\s*(?:,|is\\b|was\\b)`, 'u').test(s) && known(s.slice(n.length, n.length + 90)).length) said.add(`${n}\n${s}`);
    const m = new RegExp(`^(?:An?|The|This)\\s.{3,80}?\\b(?:named|called)\\s+(?=\\p{Lu})`, 'u').exec(s);
    const other = m && known(m[0]).length && !ANY_KIN.test(m[0]) && nameAt(s.slice(m[0].length), known);
    if (other) said.add(`${other}\n${s}`);
  }
  const [begin = '', ...then] = own;
  // "Mattis is a human wizard and Lena is an elf rogue": two of them, and nobody says whose page it is.
  for (const s of own) for (const m of s.matchAll(new RegExp(`(?<![\\p{L}'-])(${NAME})(?=,? (?:is|was) an? )`, 'gu'))) {
    const n = nameAt(m[1], known);
    if (n && !ANY_KIN.test(s.slice(Math.max(0, m.index - 20), m.index)) && known(s.slice(m.index + m[0].length, m.index + m[0].length + 60)).length && ![...said].some((x) => x.startsWith(n))) said.add(`${n}\n${s}`);
  }
  const n = nameAt(begin, known);
  if (n && !said.size && /^\s+\p{Ll}{2,}/u.test(begin.slice(begin.search(/\p{Lu}/u) + n.length))) ev.add('name', n, / /.test(n) && then.slice(0, 3).some((s) => /\b(?:she|he|they)\b/i.test(s)) ? SENTENCE : HINT, begin);
  for (const row of said) { const [n, s] = row.split('\n'); ev.add('name', n, SENTENCE, s); }
}

const noSpeech = (s) => s.replace(/"[^"\n]{0,600}"/g, (q) => (q.trim().split(/\s+/).length > 2 ? '~'.repeat(q.length) : q));
const firstPerson = (body) => (noSpeech(body).match(/\bI\b(?!\.)/g) || []).length > 1;

/** Knows of each sentence whether it is about the hero, about somebody else, or says neither. */
const HE_SHE = (w) => ({ she: 'she', her: 'she', hers: 'she', he: 'he', his: 'he', him: 'he', they: 'they', their: 'they', them: 'they' })[String(w).toLowerCase()] || '';
const OF_KIN = (w) => (/\b(?:father|brother|uncle|grandfather|grandson|son|husband|king|lord)\b/i.test(w) ? 'he' : /\b(?:mother|sister|aunt|grandmother|granddaughter|daughter|wife|queen|lady)\b/i.test(w) ? 'she' : '');
function readerOf(name, first, known, body) {
  const own = new Set(wordsOf(name || '').map((t) => t.w).filter((w) => w.length > 2 && !NO_NAME.has(w) && !TITLES.has(w)));
  const mine = (run) => {
    const w = wordsOf(run).map((t) => t.w);
    while (w.length && (TITLES.has(w[0]) || NO_NAME.has(w[0]))) w.shift();
    return w.length > 0 && w.every((x) => own.has(x) || /^(?:of|the|de|van|von)$/.test(x)) && w.some((x) => own.has(x));
  };
  let last = 'self';
  let hers = HE_SHE(/\((she|he|they)\s*\/\s*\w+/i.exec(body)?.[1]);        // what the hero is called
  let theirs = '';                                                     // and the last of the others
  /** The subjects of a sentence in the order they stand: [{ at, end, who }]. */
  const subjects = (s) => {
    const out = [];
    for (const m of s.matchAll(/(?<![\p{L}'-])(?:I|(?:my|this|the|our) (?:character|hero|pc|guy|girl|dude|lad))(?![\p{L}-]|'s)/giu)) if (m[0] !== 'i') out.push({ at: m.index, end: m.index + m[0].length, who: 'self', name: m[0].length > 1 });
    for (const m of s.matchAll(/(?<![\p{L}'-])(?:she|he|they)(?![\p{L}-])/giu)) out.push({ at: m.index, end: m.index + m[0].length, who: 'pronoun', word: HE_SHE(m[0]) });
    for (const m of s.matchAll(new RegExp(`(?<![\\p{L}'-])${NAME}`, 'gu'))) {
      let at = m.index;
      let run = m[0].replace(/'s$/, '');
      const possessed = run !== m[0];
      const lead = /^\p{L}+/u.exec(run)?.[0] || '';
      if (NO_NAME.has(plain(lead)) || (at === 0 && run === lead && !own.has(plain(lead)) && !known(run).length && /^\s+\p{Ll}/u.test(s.slice(run.length)) && !/^\s+(?:is|was|has|had|and|are)\b/.test(s.slice(run.length)))) { at += lead.length + 1; run = run.slice(lead.length + 1); }
      if (!run || known(run).length || /^(?:Str|Dex|Con|Int|Wis|Cha|AC|HP|Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma|Level|DC)$/i.test(run)) continue;
      out.push({ at, end: at + run.length, who: mine(run) && !possessed ? 'self' : 'other', name: true, possessed });
    }
    const kin = KIN_RE.exec(s);
    if (kin && (kin.index < 3 || !/^(?:the|an?)\s/i.test(kin[0]))) out.push({ at: kin.index, end: kin.index + kin[0].length, who: 'other', kin: true });
    const the = /^(?:\W*(?:the|an?|one|some|this)\s+)/i.exec(s);
    const thing = the && !/^\W*(?:the|this) (?:character|hero)\b/i.test(s) && /^(?:[\p{L}-]+\s+){0,3}[\p{L}-]+/u.exec(s.slice(the[0].length));
    if (thing && known(thing[0]).length && /^[^,.]{0,60}\b(?:who|runs?|killed|took|says?|said|told|is|was|came|found|raised|taught)\b/i.test(s.slice(the[0].length))) out.push({ at: 0, end: the[0].length + thing[0].length, who: 'other' });
    return out.sort((a, b) => a.at - b.at || b.end - a.end).slice(0, 40);
  };
  return {
    own,
    /** One sentence after the other: { subs, who }. */
    next(s) {
      const subs = subjects(s);
      const meant = last;
      let now = meant;
      for (const x of subs) {
        if (x.who !== 'pronoun') { now = x.who; if (x.who === 'other') theirs = OF_KIN(s.slice(x.at, x.end)); continue; }
        if (first && !this.named) x.who = 'other';
        else if (!hers) { x.who = now; if (now === 'self') hers = x.word; else theirs = x.word; }
        else if (x.word !== hers) { x.who = 'other'; theirs = x.word; } else x.who = now === 'other' && !(theirs && theirs !== hers) ? 'other' : 'self';
      }
      // "Her mentor" says how the hero is called as well.
      const of = !hers && !first && meant === 'self' && /^\W*(her|his|their)\b/i.exec(s);
      if (of) hers = HE_SHE(of[1]);
      const main = subs[0];
      if (main) { last = main.who; this.named = main.who === 'self' && Boolean(main.name || this.named); }
      return { subs, who: main ? main.who : null };
    },
    fresh() { last = 'self'; },
    named: false,
  };
}

/* ------------------------------------------------------------------ */
/* class, species, background                                          */
/* ------------------------------------------------------------------ */

const LEVEL_AFTER = new RegExp(`^\\s*(?:\\([^)]{0,50}\\)\\s*)?[,:-]?\\s*(?:(?:of\\s+)?(?:the\\s+)?(?:(?:at\\s+)?(?:level|lvl|lv)\\.?\\s*(${NUM})\\b|(${ORD})[- ]level\\b|\\(?(?:level|lvl|lv)?\\.?\\s*(\\d{1,2})(?:st|nd|rd|th)?\\)?(?=\\s*(?:$|[/,.;:|)&+(]|and\\b|who\\b|with\\b|level\\b|-\\s)|\\s{2,}|\\s+\\p{Lu})))`, 'iu');
const LEVEL_BEFORE = new RegExp(`(?:\\b(?:level|lvl|lv)\\.?\\s*(${NUM})|\\b(${ORD}|${NUM})[- ]level|(?:^|[/,;+&(]|\\band)\\s*(\\d{1,2}))\\s*,?\\s*(?:[\\p{L}'-]{2,20}[\\s,]+){0,4}$`, 'iu');
const LEVEL_ANY = new RegExp(`\\b(?:(?:level|lvl)\\s*(${NUM})|(${ORD})[- ]level)\\b(?!\\s*(?:spells?|slots?|cantrips?|features?|:))`, 'giu');

const hyphened = (s, m) => /-$/.test(s.slice(0, m.at)) || /^-\p{L}/u.test(s.slice(m.end));
const halved = (s, m) => /\bhalf[- ]$/i.test(s.slice(0, m.at));

/** The classes in a few words that say nothing else: [{ x, level, sub }]. */
function classRow(s, lists, idx) {
  const hits = namesIn(s, idx.classes).filter((m) => !hyphened(s, m) || /^-\p{L}/u.test(s.slice(m.end)) && !AFTER_NAME.test(s.slice(m.end)));
  return hits.map((m, i) => {
    const until = hits[i + 1]?.at ?? s.length;
    const from = i ? hits[i - 1].end : 0;
    const a = LEVEL_AFTER.exec(s.slice(m.end, until + (hits[i + 1] ? 1 : 0)));
    const b = a ? null : LEVEL_BEFORE.exec(s.slice(from, m.at));
    const n = numberOf(a ? a[1] || a[2] || a[3] : b && (b[1] || b[2] || b[3]));
    const subs = idx.subs(m.x);
    const sub = namesIn(s.slice(from, until), subs)[0]?.x || null;
    return { x: m.x, at: m.at, end: m.end, level: n >= 1 && n <= 20 ? n : null, sub };
  });
}

function readWho(cut, lists, idx, known, ev, name) {
  const { parts, paragraphs } = cut;
  const strange = [];
  const levels = new Evidence();
  const subs = new Map();
  const rowOf = (rows) => rows.map((r) => r.x.id).join('/');
  const levelOf = new Map();
  const addClasses = (rows, weight, quote) => {
    if (!rows.length) return;
    ev.add('classes', rowOf(rows), weight, quote, rows[0].at);
    for (const r of rows) {
      if (r.level) levels.add(r.x.id, r.level, weight, quote, r.at);
      if (r.sub) subs.set(r.x.id, r.sub);
    }
    levelOf.set(rowOf(rows), rows);
  };
  const one1 = (s, index) => { const m = namesIn(s, index).filter((h) => !halved(s, h) && !hyphened(s, h)); return new Set(m.map((h) => h.x.id)).size === 1 ? m[0] : null; };
  const labelled = (key, value, quote) => {
    if (!value || /^[_.\-\s]*$/.test(value) || labelOf(value) && !['story', 'others', 'concept'].includes(labelOf(value).key)) return false;
    if (key === 'classes') {
      const rows = classRow(value, lists, idx);
      if (rows.length) { addClasses(rows, LABEL, quote); return true; }
    } else if (key === 'level') {
      const all = [...value.matchAll(/\d{1,2}|\p{L}+/gu)].map((m) => numberOf(m[0])).filter((n) => n >= 1 && n <= 20);
      if (all.length) { levels.add('*', all.length === 1 ? all[0] : all.join('/'), LABEL, quote); return true; }
    } else if (key === 'subclass') {
      const hit = lists.classes.map((c) => [c, namesIn(value, idx.subs(c))[0]]).find(([, h]) => h);
      if (hit) subs.set(hit[0].id, hit[1].x); else strange.push(`Subclass: ${value.slice(0, 60)}`);
      return true;
    } else {
      const index = key === 'species' ? idx.species : idx.backgrounds;
      const hit = one1(value, index);
      if (hit) { ev.add(key, hit.x.id, LABEL, quote); if (key === 'species') return true; return true; }
    }
    if (value.split(/\s+/).length <= 6 && /\p{L}{3}/u.test(value)) strange.push(`${{ classes: 'Class', species: 'Species', background: 'Background', level: 'Level' }[key]}: ${value.slice(0, 60)}`);
    return false;
  };

  /* labels, and the rows of a table */
  const five = ['classes', 'level', 'subclass', 'species', 'background'];
  parts.forEach((p, i) => {
    if (!p.own || !p.label) return;
    const { key, rest, sep, word } = p.label;
    if (!five.includes(key)) return;
    if (rest) {
      if (key === 'level' && (!sep && !/^\d{1,2}\b\s*(?:$|[(,/|])/.test(rest) || namesIn(rest, idx.spells).length)) return;
      if (!sep && key !== 'level' && !known(rest).length && !namesIn(rest, idx.allSubs).length) return;
      if (/^spell|^\w+ spell/i.test(rest)) return;
      labelled(key, rest, p.text);
      return;
    }
    // Beside each other in one line, and their values in the next.
    const row = parts.filter((o) => o.line === p.line);
    if (row.length > 1 && row.every((o) => o.label && !o.label.rest)) {
      const under = parts.filter((o) => o.line > p.line);
      const values = under.filter((o) => o.line === under[0]?.line);
      if (values.length === row.length) { labelled(key, values[row.indexOf(p)].text, `${word}: ${values[row.indexOf(p)].text}`); return; }
    }
    for (const step of cut.above ? [-1, 1] : [1, -1]) {
      const o = parts[i + step];
      if (o && !o.label && (key === 'level' ? /^\D{0,3}\d{1,2}\D{0,3}$/.test(o.text) : known(o.text).length || step === (cut.above ? -1 : 1) && namesIn(o.text, idx.allSubs).length)) { labelled(key, o.text, `${word}: ${o.text}`); return; }
    }
    const o = parts[i + (cut.above ? -1 : 1)];
    if (o && !o.label && key !== 'level' && key !== 'subclass' && /^\p{Lu}[\p{L}' -]{2,30}$/u.test(o.text)) strange.push(`${word}: ${o.text}`);
  });

  /* short lines with nothing but what they are: "Halfling Rogue 3 (Thief)" */
  const short = parts.filter((p) => p.own && (!p.label || p.label.key === 'concept' || !p.label.sep && p.label.rest) && !p.section.match(/^(?:gear|spells|skills|expertise|story|others|other)$/));
  short.forEach((p) => {
    const s = p.label?.sep ? p.label.rest : p.text;
    if (s.length > 160 || ANY_KIN.test(s) || TURNED.test(s) || /\b(?:initiate|spellcasting|spell|feat)\b/i.test(s)) return;
    const hits = known(s);
    if (!hits.length) return;
    const left = wordsOf(s).filter((w) => !hits.some((h) => w.at >= h.at && w.end <= h.end)).filter((w) => !/^(?:\d+|\d+(?:st|nd|rd|th)|level|lvl|lv|and|the|a|an|of|male|female|she|her|he|him|they|them|humanoid|medium|small|lawful|neutral|chaotic|good|evil)$/.test(w.w));
    const named = wordsOf(name || '').map((w) => w.w);
    const others = left.filter((w) => !named.includes(w.w));
    const heading = others.length <= 4 && (p.line < 25 || p.label);
    const rows = classRow(s, lists, idx).filter((r) => !/^\([^)]*$/.test(s.slice(0, r.at).split(')').at(-1).trim().slice(0, 1)) || r.level);
    if (rows.length && !rows.some((r) => AFTER_NAME.test(s.slice(r.end)))) addClasses(rows, rows.every((r) => r.level) ? PHRASE : heading ? SENTENCE : HINT, s);
    const sp = one1(s, idx.species);
    if (sp && !AFTER_NAME.test(s.slice(sp.end)) && heading) ev.add('species', sp.x.id, rows.length || /humanoid/i.test(s) || others.length < 2 ? PHRASE : HINT, s, sp.at);
    const half = namesIn(s, idx.species).find((h) => halved(s, h));
    if (half) strange.push(`Species: half-${half.x.name.toLowerCase()}`);
    const bg = one1(s, idx.backgrounds);
    const beside = () => parts.some((o) => o !== p && o.line === p.line && o.own && (namesIn(o.text, idx.classes).length || namesIn(o.text, idx.species).length));
    if (bg && heading && others.length < 2 && beside()) ev.add('background', bg.x.id, PHRASE, cut.rows[p.line].line);
    else if (bg && heading && (rows.length || sp || others.length < 1) && !rows.some((r) => bg.at < r.end && bg.end > r.at)) ev.add('background', bg.x.id, rows.length || sp ? PHRASE : HINT, s, bg.at);
  });

  /* sentences */
  const body = paragraphs.map((p) => p.text).join('\n');
  const first = firstPerson(body);
  const reader = readerOf(name, first, (x) => [...known(x), ...namesIn(x, idx.allSubs)], body);
  const about = [];                     // [{ s, who, subs, own }]
  for (const p of paragraphs) {
    if (p.others) { for (const s of sentencesOf(p.text)) about.push({ s, who: 'other', subs: [] }); continue; }
    for (const s of sentencesOf(p.text)) {
      const { subs: who, who: main } = reader.next(noSpeech(s));
      about.push({ s, who: main, subs: who });
    }
  }
  const good = new Set();
  const take = (s, np, from, weight, { past = false } = {}) => {
    // `np` is what the hero is said to be. Every name in it was looked at with what stands around it.
    const at0 = from;
    const rows = classRow(np, lists, idx).filter((r) => {
      const before = np.slice(0, r.at);
      if (AFTER_NAME.test(np.slice(r.end)) || AFTER_NAME.test(s.slice(at0 + r.end)) || halved(np, r) || /-$/.test(before) && !/level-$/i.test(before)) return false;
      if (TURNED.test(before) || /\b(?:retired|born)\b/i.test(before)) { ev.no.add(`classes:${r.x.id}`); return false; }
      return true;
    });
    if (rows.length) { addClasses(rows.map((r) => ({ ...r, at: r.at + at0 })), past ? HINT : weight, s); good.add(s); }
    const kinds = namesIn(np, idx.species).filter((h) => !AFTER_NAME.test(np.slice(h.end)) && !AFTER_NAME.test(s.slice(at0 + h.end)) && !(/-$/.test(np.slice(0, h.at)) && !halved(np, h)));
    for (const h of kinds) {
      if (halved(np, h)) { strange.push(`Species: half-${h.x.name.toLowerCase()}`); continue; }
      if (TURNED.test(np.slice(0, h.at).replace(/\bonce\b/gi, ''))) continue;
      ev.add('species', h.x.id, weight, s, at0 + h.at);
      good.add(s);
    }
    if (!rows.length) {
      for (const h of namesIn(np, idx.backgrounds)) if (!TURNED.test(np.slice(0, h.at).replace(/\b(?:former(?:ly)?|once|ex)\b/gi, ''))) ev.add('background', h.x.id, HINT * 1.5, s, at0 + h.at);
      const m = new RegExp(`(?:\\b(?:level|lvl)\\s*(?:${NUM})|\\b(?:${ORD})[- ]level)\\s+((?:[\\p{L}-]{3,20}\\s*){1,3})`, 'iu').exec(np);
      if (m && !known(m[1]).length && !/^(?:spell|slot|adventurer|character|hero|feature)/i.test(m[1])) strange.push(`Class: ${oneSpace(m[1])}`);
    }
  };
  const STOP = /[.;:!?]|,(?=\s*(?:her|his|my|their|the|and|but|who|whose|which|while|though|yet|an? (?!\p{L}+ (?:level))))|\b(?:who|that|which|whose|by|of|from|for|under|named|called|because|until|when|while|but|since|though|than|to|like|among|with|at|in|on|after|before|into|against|trained|raised|and(?! (?:an? )?(?:level|\d|\p{L}+ \d)))\b/iu;
  const IS = /^(?:\s*\([^)]{0,40}\))?(?:,[^,.]{0,80},)?\s*(?:(?:now|still|currently|also|really|just|today|always|indeed|truly|simply)\s+)*('m|'s|'re|am|is|are|was|were|became|becomes|has become|have become|remains?|has been|have been|had become|(?:was|were|am|is) born)\s+(?:(?:now|still|currently|also|really|just|today|always|indeed|truly|simply|both)\s+)*/i;
  about.forEach((row, n) => {
    const { s, subs: who } = row;
    if (row.who === 'other' && !who.some((x) => x.who === 'self')) return;
    const clear = noSpeech(s);
    for (const x of who) {
      if (x.who !== 'self') continue;
      const before = clear.slice(Math.max(0, x.at - 45), x.at);
      const doubt = HEARSAY.test(before.split(/[.,;]/).at(-1));
      const rest = clear.slice(x.end);
      const is = IS.exec(rest);
      const aside = /^\s*,\s*(?=(?:an?|the|\d|level|\p{L}+[- ]level)\b)|^\s*[(:/\u2013\u2014-]\s*|^\s+(?=the\s)/iu.exec(rest) || (x.name ? /^\s*,\s*/.exec(rest) : null);
      for (const [m, link] of [[is, true], [aside, false]]) {
        if (!m) continue;
        const from = x.end + m[0].length;
        const tail = clear.slice(from, from + 160);
        const stop = STOP.exec(tail);
        // "human fighter, of the fifth level": what is said of the level stands behind.
        const np = tail.slice(0, stop ? stop.index : undefined).replace(/~+/g, ' ');
        const lead = /^\s*(?:an?|the|both|one|level|lvl|\d|\p{L}+[- ]level)\b/iu.test(np);
        const early = known(np).some((h) => np.slice(0, h.at).trim().split(/\s+/).filter(Boolean).length <= 1);
        if (!np.trim() || !(lead || early)) { if (/^\s*(?:not|no|never)\b/i.test(np)) for (const h of namesIn(np, idx.classes)) ev.no.add(`classes:${h.x.id}`); continue; }
        if (!link && known(np)[0] && /\b(?:is|are|was|were|says?|said|has|had|who)\b/i.test(np.slice(0, known(np)[0].at))) continue;
        // "Mira, the wizard and the thief" is a list of people.
        if (!link && !doubt && /^\s*(?:the|and)\b/i.test(np) && /^,/.test(m[0].trim())) continue;
        const word = is && link ? is[1].toLowerCase() : '';
        const past = /^(?:was|were)$/.test(word);
        take(s, np, from, doubt ? HINT : SENTENCE, { past });
      }
      const wish = /\b(?:used to be|wants? to (?:be|become)|once was|was once|wanted to (?:be|become)|dreams? of (?:being|becoming)|no longer|not)\b[^.;]{0,50}/i.exec(rest);
      if (wish) for (const h of namesIn(wish[0], idx.classes)) ev.no.add(`classes:${h.x.id}`);
    }
    // "As a wizard, I ..."
    const as = /^\W*as an?\s+([^,.]{2,60}),?\s+(?=(?:i|she|he|they)\b)/iu.exec(clear);
    if (as && row.who === 'self') take(s, as[1], as[0].indexOf(as[1]), SENTENCE);
    // The first lines may say it with no verb at all: "A dwarf cleric with a limp."
    const bare = n < 3 && !who.some((x) => x.who === 'other') && /^\W*(?:(?:an?|this is an?|meet|playing an?|i play an?|i'm playing an?)\s+)([^.,]{2,70}?)(?=\s+(?:with|named|called|from|who)\b|[.,]|$)/iu.exec(clear);
    if (bare && !ANY_KIN.test(bare[1]) && !TURNED.test(bare[1])) {
      const [last] = known(bare[1]).slice(-1);
      const more = clear.slice(bare[0].length);
      if (last && bare[1].slice(last.end).trim().split(/\s+/).filter(Boolean).length <= 2) take(s, bare[1], bare[0].indexOf(bare[1]), /^\s*who\b/i.test(more) && !/\b(?:has|have|is)\b/.test(more.slice(0, 20)) ? HINT : SENTENCE);
    }
    if (row.who !== 'other' && !ANY_KIN.test(s) && !TURNED.test(s)) {
      const tight = classRow(clear, lists, idx).filter((r) => r.level && !AFTER_NAME.test(clear.slice(r.end)) && !halved(clear, r));
      if (tight.length && !good.has(s)) {
        const sure = !row.who && !/\b(?:kill|fought|met|hunt|slew|defeat|against|versus|vs)/i.test(s) ? SENTENCE : HINT;
        addClasses(tight, sure, s);
        // "Level 11 dwarf fighter"
        const kind = namesIn(clear.slice(0, tight[0].at), idx.species).at(-1);
        if (kind && /^\s+(?:\p{L}+\s+)?$/u.test(clear.slice(kind.end, tight[0].at)) && !halved(clear, kind)) ev.add('species', kind.x.id, sure, s, kind.at);
      }
    }
    // "criminal background", "her background is Sage"
    for (const h of namesIn(clear, idx.backgrounds)) {
      const near = /^\s+background\b/i.test(clear.slice(h.end)) || /\bbackground\s*(?:is|of|as|:|-)?\s*(?:an?\s+|the\s+)?$/i.test(clear.slice(0, h.at));
      if (near && row.who !== 'other' && !TURNED.test(clear.slice(Math.max(0, h.at - 40), h.at))) { ev.add('background', h.x.id, PHRASE, s, h.at); good.add(s); }
    }
    // "Her species is orc"
    for (const m of row.who === 'other' ? [] : clear.matchAll(/\b(species|race|ancestry|class)\s+(?:is|=)\s+(?:an?\s+)?/gi)) {
      const words = clear.slice(m.index + m[0].length).split(/[.,;]|\band\b/)[0];
      if (TURNED.test(words) || ANY_KIN.test(clear.slice(0, m.index))) continue;
      const hit = known(words)[0];
      if (hit && hit.at < 12 && !halved(words, hit) && !AFTER_NAME.test(words.slice(hit.end))) { if (/class/i.test(m[1])) addClasses(classRow(words, lists, idx), PHRASE, s); else ev.add('species', hit.x.id, PHRASE, s, m.index); good.add(s); }
    }
    if (row.who !== 'other' && !HEARSAY.test(clear.slice(0, 40))) {
      for (const m of clear.matchAll(LEVEL_ANY)) {
        const before = clear.slice(Math.max(0, m.index - 40), m.index);
        if (!TURNED.test(before) && !namesIn(clear.slice(m.index), idx.classes).some((h) => h.at < 40 && !good.has(s)) && !/\b(?:when|at|since|until|after|before|by)\s*$/i.test(before)) levels.add('*', numberOf(m[1] || m[2]), row.who === 'self' || good.has(s) ? SENTENCE : HINT, s, m.index);
      }
    }
    // Several words are the name of a subclass and nothing else. One word may be a word.
    if (row.who !== 'other') for (const h of namesIn(clear, idx.allSubs)) if (/\s/.test(h.x.name) && !TURNED.test(clear.slice(0, h.at))) { if (!subs.has(idx.classOf.get(h.x))) subs.set(idx.classOf.get(h.x), h.x); good.add(s); }
  });
  for (const p of parts) if (p.own) for (const h of namesIn(p.text, idx.allSubs)) if (/\s/.test(h.x.name) && !subs.has(idx.classOf.get(h.x))) subs.set(idx.classOf.get(h.x), h.x);
  hints(about, idx, ev, first);
  return { strange, levels, subs, about, levelOf, good };
}

/** What a life sounds like, for the backgrounds of the free rules and the classes. Never more than a hint. */
const LIFE = {
  background: {
    acolyte: /\b(?:temples?|monaster(?:y|ies)|church|shrine|altar|abbey|convent|prayers?|priests?|priestess|cloister|holy orders|acolyte|chapel)\b/gi,
    criminal: /\b(?:thie(?:f|ves)|stole|stealing|smugg\w{1,6}|gang|pickpockets?|picked pockets|picking pockets|burglar\w{0,4}|heists?|prison|jail|con artist|swindl\w{1,4}|robb\w{1,4}|crimes?|criminals?|fence)\b/gi,
    sage: /\b(?:librar(?:y|ies|ian)|scholars?|books|studied|academy|university|scrolls|archives?|research\w{0,3}|scribe|tomes?|star charts|manuscripts?|lectures?)\b/gi,
    soldier: /\b(?:soldiers?|army|regiment|mercenar(?:y|ies)|militia|garrison|sergeant|enlisted|battalion|barracks|marched|the war|the front|battlefields?|deserted)\b/gi,
  },
  classes: {
    barbarian: /\b(?:my|her|his|their) rage\b|\b(?:i|she|he|they) (?:rages?|flies? into a rage|fly into a rage)\b/gi,
    druid: /\bwild ?shape\w{0,3}\b|\b(?:turns?|changes?) into (?:a|an) (?:bear|wolf|hawk|cat|owl)\b/gi,
    warlock: /\b(?:made|struck|signed|sealed) a (?:pact|bargain|deal) with (?:a|an|the|something)\b|\beldritch blast\b/gi,
    wizard: /\b(?:my|her|his|their) spell ?book\b/gi,
    paladin: /\b(?:swore|took|taken|sworn) (?:a|an|the|her|his|my|their) (?:holy |sacred )?oath\b|\blay on hands\b/gi,
    sorcerer: /\bmagic (?:is|was|runs?|ran) in (?:my|her|his|their) blood\b|\bwild magic\b/gi,
    rogue: /\bsneak attacks?\b/gi,
    monk: /\bmonastery\b[^.]{0,60}\bfists?\b|\bmartial arts\b/gi,
  },
};
function hints(about, idx, ev) {
  for (const [kind, table] of Object.entries(LIFE)) {
    const found = new Map();
    const note = (id, words, s, at) => { const had = found.get(id) || { words: new Set(), s, at }; for (const w of words) had.words.add(w); found.set(id, had); };
    for (const { s, who, subs } of about) {
      const text = noSpeech(s);
      const mine = (at) => { const near = (subs || []).filter((x) => x.at < at).at(-1); return !near || near.who !== 'other'; };
      const doubt = /\b(?:never|not|no|hates?|hated|wants? to|wanted|wish(?:es)?|if|avoids?)\b/i;
      for (const [id, re] of Object.entries(table)) {
        const hits = [...text.matchAll(re)].filter((m) => mine(m.index) && !doubt.test(text.slice(Math.max(0, m.index - 40), m.index)));
        if (hits.length) note(id, hits.map((m) => m[0].toLowerCase()), s, hits[0].index);
      }
      if (kind === 'background') for (const h of namesIn(text, idx.backgrounds)) if (mine(h.at) && !doubt.test(text.slice(Math.max(0, h.at - 40), h.at))) note(h.x.id, [`!${h.x.name}`, 'its name'], s, h.at);
    }
    const index = kind === 'background' ? idx.backgrounds : idx.classes;
    const ids = new Set([...index.map.values()].flat().map((r) => r.x.id));
    const rows = [...found].filter(([id]) => ids.has(id)).sort((a, b) => b[1].words.size - a[1].words.size);
    for (const [id, { words, s, at }] of rows.slice(0, 3)) ev.add(kind, id, Math.min(HINT * 1.4, 0.5 + words.size / 10), s, at);
  }
}

/* ------------------------------------------------------------------ */
/* scores                                                              */
/* ------------------------------------------------------------------ */

const AB_WORD = ABILITIES.flatMap((a) => [a, ABILITY_NAMES[a].toLowerCase()]).sort((a, b) => b.length - a.length).join('|');
const TOKENS = new RegExp(`(?<![\\p{L}])(${AB_WORD})(?![\\p{L}'])\\.?|(?<![\\p{L}\\d.,+-])([+-]\\s?\\d{1,2})(?![\\d%])|(?<![\\p{L}\\d.,/])(\\d{1,2})(?![\\p{L}\\d%]|[.,]\\d|/\\d|[ \\t]*(?:ft|feet|gp|sp|cp|lbs?|hp|hit|years?|min|rounds?|x)\\b)|(?<!\\p{L})(${NUMBERS.slice(3).sort((a, b) => b.length - a.length).join('|')})(?!\\p{L})|(\\p{L}[\\p{L}'-]*|\\d[\\p{L}\\d.,/%]*)`, 'giu');
const BETWEEN = new Set(['score', 'scores', 'is', 'of', 'a', 'an', 'mod', 'modifier', 'and', 'are', 'my', 'her', 'his', 'the', 'save', 'saving', 'throw', 'bonus', 'at', 'has', 'str', 'dex', 'con', 'int', 'wis', 'cha', 'ability', 'abilities', 'stats', 'stat', 'prof', 'was', 'only', 'just']);

function readScores(cut, text, about) {
  const wrong = about.filter((r) => r.who === 'other').map((r) => r.s);
  let clean = text;
  for (const s of wrong) if (new RegExp(`\\b(?:${AB_WORD})\\b`, 'i').test(s)) clean = clean.split(s).join('\n');
  const t = [];
  let words = 0;
  for (const m of clean.matchAll(TOKENS)) {
    const [, ab, mod, num, word, other] = m;
    const w = other?.toLowerCase();
    if (ab) {
      const before = clean.slice(Math.max(0, m.index - 14), m.index);
      const after = clean.slice(m.index + m[0].length, m.index + m[0].length + 24);
      // A save, a check and what a thing asks for are no scores.
      const bad = /(?:\bdc\s*\d{1,2}|\bneeds?|\brequires?|\bminimum)[ ]$/i.test(before) || (/^\s*(?:saving throws?|saves?|checks?|based)\b/i.test(after) && !/^\s*save\s/i.test(after)) || /^\s*\(\s*\p{Lu}\p{Ll}{4,}/u.test(after);
      const id = ABILITIES.find((a) => a === ab.toLowerCase() || ABILITY_NAMES[a].toLowerCase() === ab.toLowerCase());
      // "Strength (STR) 14" is one label. "Con" and "int" in small letters are words.
      if (ab.length === 3 && ab === ab.toLowerCase() && !/^\W*\d/.test(after)) { words += 1; continue; }
      if (t.at(-1)?.ab === id && m.index - t.at(-1).at < 20) continue;
      if (bad) { words += 6; continue; }
      t.push({ ab: id, at: m.index, words });
    } else if (mod && /\bsav(?:e|es|ing throw)\s*[:=]?\s*$/i.test(clean.slice(Math.max(0, m.index - 16), m.index))) continue;
    else if (mod) t.push({ mod: parseInt(mod.replace(/\s/g, ''), 10), at: m.index, words, end: m.index + m[0].length, paren: /\(\s*$/.test(clean.slice(Math.max(0, m.index - 3), m.index)) });
    else if (num || word) { const n = num ? Number(num) : numberOf(word); t.push({ n, at: m.index, words, end: m.index + m[0].length }); }
    else if (!BETWEEN.has(w)) words += 1;
  }
  const marks = t.map((x, i) => (x.ab ? i : -1)).filter((i) => i >= 0);
  const found = [];                 // [{ scores, fits, bad, at, end, first }]
  const fit = (n, mods) => mods.some((m) => abilityMod(n) === m);
  const ok = (n) => n >= 1 && n <= 30;

  // Six labels in a row, and their numbers after them, in one row or two.
  for (let k = 0; k + 5 < marks.length; k += 1) {
    const six = marks.slice(k, k + 6);
    if (six[5] - six[0] !== 5 || new Set(six.map((i) => t[i].ab)).size !== 6) continue;
    const start = t[six[5]];
    const rest = [];
    for (let i = six[5] + 1; i < t.length && !t[i].ab && rest.length < 18 && t[i].words - start.words < 5 + rest.length; i += 1) rest.push(t[i]);
    const nums = rest.filter((x) => x.n !== undefined);
    const mods = rest.filter((x) => x.mod !== undefined);
    let row = null;
    // Line by line, where a line has six of them: the scores are the row that the other one fits.
    const lines = [];
    for (const x of rest) { const n = clean.slice(start.at, x.at).split('\n').length; (lines[n] ??= []).push(x); }
    const rows6 = lines.filter((l) => l?.length === 6).map((l) => l.map((x) => x.n ?? x.mod));
    const whole = lines.filter((l) => l?.length === 6);
    const right = rows6.findIndex((l, i) => l.every((n, j) => ok(n) && (rows6.length < 2 || rows6.some((o, h) => h !== i && abilityMod(n) === o[j]))));
    if (right >= 0 && whole[right].every((x) => x.n !== undefined)) row = whole[right];
    else if (nums.length >= 6 && mods.length >= 6 || nums.length === 6 || nums.length > 6 && nums.length < 12) row = nums.slice(0, 6);
    else if (nums.length >= 12) {
      // Both rows without a sign: the modifiers are those that fit the others.
      const [a, b] = [nums.slice(0, 6), nums.slice(6, 12)];
      const under = a.every((x, i) => abilityMod(x.n) === b[i].n) || !b.every((x, i) => abilityMod(x.n) === a[i].n);
      row = under ? a : b;
      const pairs = [0, 2, 4, 6, 8, 10].map((i) => [nums[i], nums[i + 1]]);
      if (pairs.every(([x, y]) => abilityMod(x.n) === y.n)) row = pairs.map(([x]) => x);
    }
    if (!row || !row.every((x) => ok(x.n))) {
      // Before the labels, as some sheets have it.
      const over = [];
      for (let i = six[0] - 1; i >= 0 && !t[i].ab && over.length < 12 && t[six[0]].words - t[i].words < 5; i -= 1) over.unshift(t[i]);
      const n = over.filter((x) => x.n !== undefined).slice(-6);
      if (n.length === 6 && n.every((x) => ok(x.n))) row = n; else continue;
    }
    const six6 = Object.fromEntries(six.map((i, j) => [t[i].ab, row[j].n]));
    const seen = six.map((i, j) => (mods.length >= 6 ? fit(row[j].n, mods.length >= 12 ? [mods[j].mod, mods[2 * j].mod] : [mods[j].mod]) : null));
    found.push({ scores: six6, fits: seen.filter(Boolean).length, bad: six.filter((i, j) => seen[j] === false).map((i) => t[i].ab), at: t[six[0]].at, end: row[5].end, row: true });
  }

  // A label and its number, before it or after it.
  const near = (dir) => {
    const out = [];
    marks.forEach((i, k) => {
      const got = [];
      for (let j = i + dir; j >= 0 && j < t.length && !t[j].ab && got.length < 4; j += dir) {
        if (Math.abs(t[j].words - t[i].words) > (dir > 0 ? 0 : 0) || Math.abs(t[j].at - t[i].at) > 60) break;
        got.push(t[j]);
      }
      // The number of the line above is not this label's when its own line has one.
      if (dir < 0 && got.length && clean.slice(got[0].at, t[i].at).includes('\n') && /^[^\n]*\d/.test(clean.slice(t[i].at))) return;
      const nums = got.filter((x) => x.n !== undefined);
      const mods = got.filter((x) => x.mod !== undefined);
      if (!nums.length) { if (mods.length && dir > 0) out.push({ k, ab: t[i].ab, mod: mods[0].mod, at: t[i].at, end: mods[0].end }); return; }
      let n = nums[0];
      // "STR 3 17": a modifier without its sign stands first.
      if (nums[1] && !mods.length && abilityMod(nums[1].n) === n.n && n.n <= 5) n = nums[1];
      if (!ok(n.n) || (n.n < 3 && !fit(n.n, mods.map((x) => x.mod)))) return;
      const gap = clean.slice(Math.min(t[i].at, n.at), Math.max(t[i].at, n.at));
      out.push({ k, ab: t[i].ab, n: n.n, loose: /[,;\n]/.test(gap), at: Math.min(t[i].at, n.at), end: Math.max(n.end, t[i].at + 3), fit: mods.length ? fit(n.n, mods.map((x) => x.mod)) : null });
    });
    return out;
  };
  const group = (list) => {
    // Those that stand together: a gap of more than 260 letters begins another.
    let now = null;
    const groups = [];
    for (const x of list) {
      if (!now || x.at - now.end > 260 || now.scores[x.ab] !== undefined && now.scores[x.ab] !== x.n && Object.keys(now.scores).length === 6) { now = { scores: {}, twice: new Set(), fits: 0, loose: 0, bad: [], at: x.at, end: x.end }; groups.push(now); }
      if (now.scores[x.ab] !== undefined && now.scores[x.ab] !== x.n) now.twice.add(x.ab); else now.scores[x.ab] = x.n;
      if (x.loose) now.loose += 1;
      if (x.fit) now.fits += 1; else if (x.fit === false) now.bad.push(x.ab);
      now.end = Math.max(now.end, x.end);
    }
    return groups;
  };
  const after = near(1), before = near(-1);
  const A = group(after.filter((x) => x.n !== undefined));
  const B = group(before.filter((x) => x.n !== undefined)).filter((g) => Object.keys(g.scores).length >= 4);
  const size = (g) => Object.keys(g.scores).length;
  const value = (g) => size(g) * 2 + g.fits - g.bad.length * 2 - g.twice?.size * 2 + (g.row ? 1 : 0) || size(g) * 2 + g.fits;
  const rowed = found.filter((g) => g.row);
  let all = [...rowed, ...A.filter((g) => !rowed.some((r) => g.at < r.end && g.end > r.at)), ...B.filter((b) => !rowed.some((r) => b.at < r.end + 40 && b.end > r.at - 40)
    // The number before the label only when the one after it does not do.
    && !A.some((a) => a.at < b.end && a.end > b.at && (size(a) > size(b) || size(a) === size(b) && a.fits >= b.fits && (a.loose < b.loose || t.find((x) => (x.ab || x.n !== undefined) && x.at >= Math.min(a.at, b.at))?.ab))))];
  all = all.filter((g) => !all.some((o) => o !== g && o.at < g.end && o.end > g.at && value(o) > value(g))).sort((a, b) => value(b) - value(a));
  const best = all[0];
  if (!best) {
    // Only modifiers: what the scores can be is worked out, and asked.
    const mods = after.filter((x) => x.mod !== undefined);
    if (new Set(mods.map((x) => x.ab)).size < 5) return { scores: {}, likely: null };
    return { scores: {}, likely: { value: Object.fromEntries(mods.map((x) => [x.ab, 10 + 2 * x.mod])), quote: quoteOf(clean.slice(mods[0].at, mods.at(-1).end)) } };
  }
  const quote = quoteOf(clean.slice(best.at, best.end));
  const few = size(best) < 3;
  const line = clean.slice(clean.lastIndexOf('\n', best.at) + 1, best.at);
  if (few && !/^\W*$/.test(line) && !/\b(?:my|her|his|their|has|have|with|a)\s+(?:\w+\s+)?$/i.test(line)) return { scores: {}, likely: null };
  const second = all.slice(1).find((g) => size(g) >= 5 && Object.entries(g.scores).some(([a, n]) => best.scores[a] !== undefined && best.scores[a] !== n));
  if (second && value(second) >= value(best) - 6) return { scores: {}, likely: { value: best.scores, quote } };
  const unsure = new Set([...best.bad, ...(best.twice || [])]);
  const scores = Object.fromEntries(Object.entries(best.scores).filter(([a]) => !unsure.has(a)));
  return { scores, likely: unsure.size ? { value: Object.fromEntries([...unsure].map((a) => [a, best.scores[a]])), quote } : null, quote };
}

/* ------------------------------------------------------------------ */
/* the other numbers                                                   */
/* ------------------------------------------------------------------ */

function readNumbers(text, about) {
  let clean = text;
  for (const r of about) if (r.who === 'other' && /\d/.test(r.s)) clean = clean.split(r.s).join('\n');
  const said = {};
  const put = (key, most, tries) => {
    for (const [re, pick] of tries) {
      const all = new Set();
      for (const m of clean.matchAll(re)) { const n = pick(m); if (n !== null && n >= (key === 'initiative' ? -5 : 1) && n <= most) all.add(n); }
      if (all.size === 1) { [said[key]] = all; return; }
      if (all.size > 1) return;
    }
  };
  const LINK = '\\s*(?:\\*{0,2}\\s*[:=.-]?\\s*\\*{0,2}|(?:is|of|at|are)\\s)\\s*(?:is\\s+)?';
  const no = /(?:temp(?:orary)?|current|regains?|heals?|lost|lose|takes?|deal\w{0,2}|bonus|extra|gains?|down to|half|for)\s*(?:\w+\s+)?$/i;
  const max = (m) => { const [a, b] = [Number(m[1]), m[2] ? Number(m[2]) : 0]; return no.test(clean.slice(Math.max(0, m.index - 24), m.index)) ? null : Math.max(a, b); };
  const HP = '(?:hit\\s+points?|hp|health)';
  put('hp', 999, [
    [new RegExp(`\\b(?:max(?:imum|\\.)?\\s+${HP}|${HP}\\s+max(?:imum|\\.)?|hit\\s+point\\s+maximum)${LINK}(\\d{1,3})(?![\\dd])`, 'gi'), (m) => Number(m[1])],
    [new RegExp(`\\b${HP}(?:\\s*\\((?:max|current)[^)]{0,14}\\))?${LINK}(\\d{1,3})(?!\\d|d\\d)(?:\\s*(?:/|of|out of)\\s*(\\d{1,3}))?`, 'gi'), max],
    [new RegExp(`(?<![\\d+d/.-])(\\d{1,3})\\s*(?:max(?:imum)?\\s+)?${HP}\\b(?!\\s*(?:\\d|left|of damage|damage|each|per))`, 'gi'), max],
  ]);
  const AC = '(?:armou?r\\s+class|\\bac)';
  put('ac', 40, [[new RegExp(`(?<!\\p{L})${AC}${LINK}(\\d{1,2})(?!\\d|/\\d)`, 'giu'), (m) => Number(m[1])], [new RegExp(`(?<![\\d+d/.-])(\\d{1,2})\\s*${AC}\\b(?!\\s*:?\\s*\\d)`, 'gi'), (m) => Number(m[1])]]);
  put('speed', 120, [[new RegExp(`(?<!(?:fly|flying|swim|swimming|climb|climbing|burrow)\\s)\\b(?:walking\\s+)?speed${LINK}(?:walk(?:ing)?\\s*)?(\\d{1,3})(?!\\d)`, 'gi'), (m) => Number(m[1])], [/(?<!\d)(\d{2,3})[- ]*(?:ft\.?|feet|foot)\s+(?:walking\s+)?speed\b/gi, (m) => Number(m[1])]]);
  put('initiative', 20, [[new RegExp(`\\binitiative(?:\\s+bonus)?${LINK}\\+?(-?\\d{1,2})(?!\\d)`, 'gi'), (m) => Number(m[1])]]);
  put('prof', 6, [[new RegExp(`\\bprof(?:iciency|\\.)?\\s*bonus${LINK}\\+?(\\d)(?!\\d)`, 'gi'), (m) => Number(m[1])]]);
  put('dc', 30, [[new RegExp(`\\b(?:spell\\s+(?:save\\s+)?dc|save\\s+dc)${LINK}(\\d{1,2})(?!\\d)`, 'gi'), (m) => Number(m[1])]]);
  return said;
}

/* ------------------------------------------------------------------ */
/* lists: skills, spells, things, coins                                */
/* ------------------------------------------------------------------ */

const LISTS = new Set(['skills', 'expertise', 'spells', 'gear', 'coins']);
/** What stands under each label that begins a list: [{ key, text }], a line each. */
function listsIn(cut, idx) {
  const out = [];
  let key = null, line = -9;
  for (const p of cut.parts) {
    const { text, label } = p;
    const level = SPELL_LEVEL.exec(text);
    if (level && p.own && (/spell|slot/i.test(text) || key === 'spells' || namesIn(level[1], idx.spells).length)) { key = 'spells'; line = p.line; if (level[1]) out.push({ key, text: level[1] }); continue; }
    // "Armor Class" is no armour, and "Longsword +1" under a label is no label.
    const own = label && (label.sep || !label.rest || LISTS.has(label.key) && /^(?:skills|equipment|inventory|gear|spells|cantrips|expertise|coins|money)$/i.test(label.word)) ? label.key : null;
    if (own && LISTS.has(own)) {
      const words = label.rest;
      if (own === 'coins' && !label.sep && !/\d/.test(words)) continue;
      key = p.own ? own : null;
      line = p.line;
      if (key && words) out.push({ key, text: own === 'coins' && /^gold$/i.test(label.word) && /^\d+$/.test(words) ? `${words} gp` : words });
      continue;
    }
    // A score or a level under a list is not one more of it.
    if (key && label && /^[+-]?\d/.test(label.rest) && !LISTS.has(label.key) && label.key !== 'other') { key = null; continue; }
    if (own && !(key === 'coins' && /^[csegp]p$/i.test(label.word))) { key = null; continue; }
    if (!key || p.line - line > 2) { key = null; continue; }
    line = p.line;
    out.push({ key, text });
  }
  return out;
}

const SKILL_IDX = indexOf(SKILL_NAMES.map((name) => ({ name })));
const TICK_ON = /(?:\[\s*[xX*\u2713\u2714]\s*\]|\([xX*]\)|[\u25cf\u25c9\u2611\u2612\u2713\u2714\u2b24\u26ab])\s*$/;
const TICK_OFF = /(?:\[\s*\]|\(\s\)|[\u25cb\u2610\u25ef\u26aa])\s*$/;
const EXPERT = /^\s*(?:[+-]?\s?\d{0,2}\s*)?(?:\((?:e|ex|exp|expert|expertise|x2|2x|double)\)|\[e\]|,?\s*expertise\b)/i;

function readSkills(cut, lists, about, scores, total) {
  const skills = new Set(), expertise = new Set(), doubt = new Map(), none = new Set();
  const bonus = proficiencyBonus(total || 1);
  const add = (s, expert) => { skills.add(s); if (expert) expertise.add(s); };
  let ticks = false, heard = false;
  // Every skill with its number, wherever it stands.
  const numbered = [];
  const rows = [...cut.parts.filter((p) => p.own).map((p) => p.text), ...about.filter((r) => r.who !== 'other').map((r) => r.s)];
  for (const s of rows) {
    const hits = namesIn(s, SKILL_IDX);
    if (!hits.length) continue;
    const front = /^\W{0,3}[+-]\s?\d{1,2}\s/.test(s);
    hits.forEach((h, i) => {
      const before = s.slice(i ? hits[i - 1].end : 0, h.at);
      const after = s.slice(h.end, hits[i + 1]?.at);
      if (/\bpassive\s*(?:wisdom)?\W*$/i.test(before)) return;
      const on = TICK_ON.test(before), off = TICK_OFF.test(before);
      const m = front ? /([+-]\s?\d{1,2})\s*$/.exec(before) : /^\s*(?:\([A-Za-z]{3,12}\)|[*\u2020])?\s*[:.\u2026_ -]{0,60}?([+-]\s?\d{1,2}|(?<=[:.\s])\d{1,2})(?![\d/])/.exec(after);
      if (on || off) ticks = true;
      if (m || on || off) numbered.push({ s: h.x.name, n: m ? parseInt(m[1].replace(/\s/g, ''), 10) : null, on, off, expert: EXPERT.test(after), quote: s });
    });
  }
  const many = new Set(numbered.map((r) => r.s)).size > 9;
  for (const r of numbered) {
    if (r.n === null && !r.on && !r.off) continue;
    heard = true;
    const score = scores[SKILLS[r.s]];
    const over = r.n === null || score === undefined ? null : r.n - abilityMod(score);
    if (r.off) { none.add(r.s); if (over >= bonus) { none.delete(r.s); doubt.set(r.s, r.quote); } continue; }
    if (r.on) { add(r.s, r.expert || over !== null && over >= 2 * bonus); continue; }
    if (r.expert) { add(r.s, true); continue; }
    if (over === null) { if (!many && !ticks) add(r.s, false); else doubt.set(r.s, r.quote); continue; }
    if (total && over >= 2 * bonus) add(r.s, true);
    else if (over >= bonus) add(r.s, !total ? false : false);
    else if (over <= 0) { none.add(r.s); }
    else if (!many) doubt.set(r.s, r.quote);
  }
  // Named in a list.
  for (const { key, text } of lists.filter((l) => l.key === 'skills' || l.key === 'expertise')) {
    const hits = namesIn(text, SKILL_IDX);
    hits.forEach((h, i) => {
      const before = text.slice(i ? hits[i - 1].end : 0, h.at);
      if (numbered.some((r) => r.s === h.x.name && r.n !== null) && !EXPERT.test(text.slice(h.end)) && key === 'skills') { heard = true; return; }
      if (TICK_OFF.test(before) || /\b(?:not|no|bad at|poor at|never|except|without|weak at|passive)\b/i.test(before)) return;
      heard = true;
      add(h.x.name, key === 'expertise' || EXPERT.test(text.slice(h.end)));
    });
  }
  // "Proficient in Stealth and Arcana, with expertise in Arcana."
  for (const s of [...about.filter((r) => r.who !== 'other').map((r) => r.s), ...cut.parts.filter((p) => p.own && (!p.label || p.label.key === 'skills')).map((p) => p.text)]) {
    for (const m of s.matchAll(/\b(proficien(?:t|cy|cies)|expertise|trained|expert)\s+(?:in|with|at)\s+((?:(?!expertise|proficien)[^.;:]){3,200})/gi)) {
      const lead = s.slice(Math.max(0, m.index - 24), m.index);
      if (/\b(?:not|no|never|without|lacks?|wants?|isn't)\b/i.test(lead)) continue;
      const words = m[2].split(/\b(?:but not|except|expertise|proficien\w{1,4})\b/i)[0];
      const hits = namesIn(words, SKILL_IDX);
      for (const h of hits) { heard = true; add(h.x.name, /^exper/i.test(m[1])); }
    }
  }
  for (const s of skills) doubt.delete(s);
  // What two places say differently is asked.
  for (const s of none) if (skills.has(s) && !expertise.has(s)) { skills.delete(s); doubt.set(s, numbered.find((r) => r.s === s)?.quote || s); }
  const [first] = doubt;
  return { skills: SKILL_NAMES.filter((s) => skills.has(s)), expertise: SKILL_NAMES.filter((s) => expertise.has(s)), heard: heard && (skills.size > 0 || none.size > 0),
    likely: first ? { value: SKILL_NAMES.filter((s) => doubt.has(s)), quote: quoteOf(first[1]) } : null };
}

const CAST = /\b(?:casts?|knows?|prepares?|prepared|learned|learnt|spells? (?:like|such as|are|include)|favou?rite spells? (?:is|are)|cantrips? (?:are|is|like))\b/i;
function readSpells(cut, lists, about, idx) {
  const out = new Map();
  for (const l of lists.filter((x) => x.key === 'spells')) for (const h of namesIn(l.text, idx.spells)) out.set(h.x.id, h.x);
  // A row of names with a comma between them is a list of spells, label or not.
  for (const p of cut.parts) {
    if (!p.own || p.label || p.section === 'gear') continue;
    const hits = namesIn(p.text, idx.spells).filter((h) => /\s/.test(h.x.name));
    if (hits.length > 1 && /,/.test(p.text)) for (const h of namesIn(p.text, idx.spells)) out.set(h.x.id, h.x);
  }
  for (const { s, who } of about) {
    if (who === 'other') continue;
    const m = CAST.exec(s);
    if (!m || TURNED.test(s.slice(Math.max(0, m.index - 30), m.index))) continue;
    const rest = s.slice(m.index);
    // In a sentence a spell has a capital letter: she casts Light, and not light on a riddle.
    for (const h of namesIn(rest, idx.spells)) if (/^\p{Lu}/u.test(h.text) && !/\b(?:not|never|against|by)\b[^,]{0,20}$/i.test(rest.slice(0, h.at))) out.set(h.x.id, h.x);
  }
  return [...out.values()];
}

const COIN = /(?<![\d.,+-])(\d{1,3}(?:,\d{3})+|\d{1,6})\s*(gp|sp|cp|ep|pp|(?:gold|silver|copper|electrum|platinum)(?:\s+(?:pieces?|coins?))?)\b/gi;
const COIN_BACK = /\b(gp|sp|cp|ep|pp|gold|silver|copper|electrum|platinum)\s*[:=]\s*(\d{1,3}(?:,\d{3})+|\d{1,6})\b/gi;
const coinKey = (w) => ({ g: 'gp', s: 'sp', c: 'cp', e: 'ep', p: 'pp' })[w[0].toLowerCase()];
const NOT_MINE = /\b(?:worth|costs?|price[sd]?|paid|pay|owes?|owed|debt|stole|stolen|reward|bounty|sold|bought|lost|for|each|earns?|needs?|every|per)\b/i;
const HOLDS = /\b(?:carr(?:y|ies|ying)|wields?|wielding|wears?|wearing|owns?|has|have|with|fights? with|armed with|packs?|holds?|holding|brings?|keeps?)\b/i;

function readThings(cut, lists, about, idx) {
  const things = [];
  const coins = {};
  const had = new Set();
  const coin = (s) => {
    let left = s;
    for (const [re, n, k] of [[COIN_BACK, 2, 1], [COIN, 1, 2]]) {
      left = left.replace(re, (...m) => {
        const at = m.at(-2);
        const before = left.slice(Math.max(0, at - 24), at);
        if (NOT_MINE.test(before) || /\([^)]*$/.test(before)) return ' ';
        coins[coinKey(m[k])] ??= Number(m[n].replace(/,/g, ''));
        return ' ';
      });
    }
    return left;
  };
  const put = (raw, listed) => {
    let s = oneSpace(raw).replace(/^[\s\-*\u2022]+|[\s.;:]+$/g, '').replace(/^(?:and|plus|with|also)\s+/i, '');
    let qty = 1;
    const m = /^(?:(\d{1,3})\s*(?:x\s+|\u00d7\s*)?|(a pair of|a|an|the|some|his|her|my|their|one|two|three|four|five|six|seven|eight|nine|ten|twenty|several)\s+)(?=\S)/i.exec(s);
    if (m) { qty = numberOf(m[1] || m[2]) || 1; s = s.slice(m[0].length); }
    const feet = /^(?:feet|foot|ft\.?|days?|flasks?|vials?|sets?|pieces?|bags?|sticks?)\s+(?:worth\s+)?of\s+/i.exec(s);
    if (feet) { if (/^f(?:ee|oo)?t|^days?/i.test(feet[0])) qty = /^day/i.test(feet[0]) ? qty : 1; s = s.slice(feet[0].length); }
    if (/^(?:feet|ft)\b/i.test(s)) return;
    const back = /\s*(?:\(\s*x?\s*(\d{1,3})\s*x?\s*\)|\s[x\u00d7]\s*(\d{1,3}))\s*$/i.exec(s);
    if (back) { qty = Number(back[1] || back[2]) || 1; s = s.slice(0, back.index); }
    s = s.replace(/\s*[-+]?\d{1,2}d\d{1,2}.*$/, '').replace(/\s+\+\d{1,2}\s+to hit.*$/i, '').replace(/^(?:old|trusty|small|sharp|rusty|battered|worn|fine|good|plain|new|simple|heavy old)\s+/i, (w) => (listed ? w : '')).trim();
    if (s.length < 3 || s.length > 60 || !/\p{L}{3}/u.test(s)) return;
    const hits = namesIn(s, idx.items).filter((h) => !hyphened(s, h));
    const whole = hits.find((h) => h.at === 0 && h.end >= s.length - 1) || (/^[^(,]*\(/.test(s) ? hits.find((h) => h.at === 0 && /^\s*\($/.test(s.slice(h.end, s.indexOf('(') + 1))) : null);
    const hit = whole || (listed ? null : hits.find((h) => !/^\s+\p{L}/u.test(s.slice(h.end)) || /^\s+(?:and|on|in|at|from|that|which|of|with|for)\b/.test(s.slice(h.end))));
    if (!hit && !listed) return;
    const name = hit ? hit.x.name : s;
    if (had.has(name.toLowerCase()) || things.length >= 200) return;
    had.add(name.toLowerCase());
    things.push({ name, qty });
  };
  const each = (s, listed) => { for (const bit of s.split(/\n|;|,(?!\s*\+\d)(?![^(]*\))|\s+(?:and|as well as|plus)\s+(?=(?:an?|the|some|\d|his|her|my|their)\b)/i)) {
    const two = !listed || namesIn(bit, idx.items).length > 1 ? bit.split(/\s+and\s+/) : [bit];
    for (const b of two) put(b, listed);
  } };
  for (const l of lists) {
    if (l.key === 'coins') coin(/^\d+$/.test(l.text.trim()) ? `${l.text} gp` : l.text);
    if (l.key !== 'gear') continue;
    // A row of attacks has the weapon first and then its numbers.
    each(coin(l.text).replace(/^([\p{L}' ,]{3,30}?)\s*[:.]?\s+(?:[+]\d{1,2}\b.*)$/u, (all, w) => (/\d+d\d+|to hit|damage/i.test(all) || !/^\s*\+[123]\s*$/.test(all.slice(w.length)) ? w : all)), true);
  }
  for (const p of cut.parts) {
    if (!p.own) continue;
    if (!lists.some((l) => p.text.endsWith(l.text)) && !/\b(?:tier|xp|hit dice)\b/i.test(p.text)) coin(p.text);
    // A line that is one thing and nothing else: "Arrows x40".
    if (!p.label && !lists.some((l) => p.text.endsWith(l.text)) && !/^(?:spells|skills|expertise)$/.test(p.section) && !namesIn(p.text, idx.spells).length) {
      const left = p.text.replace(/^\W*(?:\d{1,3}\s*x?\s+)?|[\s.]*(?:\(?x?\s*\d{1,3}\)?)?\W*$/gi, '');
      const [whole] = namesIn(left, idx.items);
      if (whole && whole.at === 0 && whole.end >= left.length) put(p.text, false);
    }
    // "Greataxe. Melee Attack Roll: +7", and "Armor Class 16 (chain shirt, shield)".
    const [h] = namesIn(p.text, idx.items);
    if (h && h.x.kind === 'weapon' && /^\W*$/.test(p.text.slice(0, h.at)) && /^\W{0,4}(?:(?:melee|ranged)\b|[+]?\d{1,2}(?:d\d|\b.*\d{1,2}d\d))/i.test(p.text.slice(h.end))) put(h.text, false);
    const worn = /\b(?:armou?r class|ac)\b\D{0,4}\d{1,2}\s*\(([^)]{3,60})\)/i.exec(p.text);
    if (worn) for (const w of namesIn(worn[1], idx.items)) if (w.x.kind === 'armor') put(w.text, false);
  }
  for (const { s, who, subs } of about) {
    if (who === 'other') continue;
    const m = /\b(?:carr(?:y|ies|ying)|wields?|wielding|wears?|wearing|fights? with|leads? with|armed with|in (?:my|her|his|their) (?:bag|pack|backpack)|owns?|has|have)\b:?\s*/i.exec(s);
    // A row of things with commas and no verb.
    if (!m && !who && s.split(',').length > 4 && !NOT_MINE.test(s)) { each(coin(s), false); continue; }
    if (!m || TURNED.test(s.slice(0, m.index)) || subs.some((x) => x.who === 'other' && x.at < m.index)) continue;
    const rest = s.slice(m.index + m[0].length).split(/\b(?:but|because|that|which|who|when|while|until|from|against|since)\b/i)[0];
    if (/^(?:never|no|not|been|lost|to)\b/i.test(rest)) continue;
    each(coin(rest), false);
  }
  return { things, coins };
}

/* ------------------------------------------------------------------ */
/* all of it                                                           */
/* ------------------------------------------------------------------ */

const kept = new WeakMap();
/** The lists made ready to look names up in. The same lists are asked again and again while a hero is looked over. */
function indexes(lists) {
  if (kept.has(lists)) return kept.get(lists);
  const own = new Map();
  const subsOf = (c) => [...(c.subclasses || []), ...(lists.homebrew || []).filter((h) => h.kind === 'subclass' && h.class === c.id)];
  const swap = (x) => { const m = /^([^,(]+), ([^,(]+)$/.exec(x.name); return [...(m ? [`${m[2]} ${m[1]}`] : []), ...(/^\S+ \S+ Armor$/.test(x.name) ? [x.name.replace(/ Armor$/, '')] : [])]; };
  const idx = {
    classes: indexOf(lists.classes), species: indexOf(lists.species, { also: (x) => (x.id === 'elf' ? ['Drow'] : []) }), backgrounds: indexOf(lists.backgrounds), spells: indexOf(lists.spells),
    items: indexOf(lists.items, { single: true, also: swap }), allSubs: indexOf((lists.classes || []).flatMap(subsOf)), classOf: new Map((lists.classes || []).flatMap((c) => subsOf(c).map((x) => [x, c.id]))),
    subs: (c) => { if (!own.has(c.id)) own.set(c.id, indexOf(subsOf(c))); return own.get(c.id); },
  };
  kept.set(lists, idx);
  return idx;
}

/** Letters as they are saved: some take six. */
const weight = (s) => { let n = 0; for (let i = 0; i < s.length; i += 1) n += s.charCodeAt(i) > 126 ? 6 : 1; return n; };
export function storyCut(story) {
  let s = story.slice(0, MOST_STORY);
  while (weight(s) > MOST_STORY * 2) s = s.slice(0, Math.floor(s.length * 0.8));
  return s.length < story.length ? `${s.replace(/\s\S*$/, '')}...` : s;
}

/**
 * What the words say: { name, classes, species, background, scores, skills, expertise, spells, things, coins, said,
 * story, heard, likely, strange, sure }. `likely` has for a fact that was not filled in what it may be, the best first:
 * { classes: [{ value, level, quote }], level, species, background, name: [{ value, quote }], scores, skills: { value, quote } }.
 * `sure` are the words that stand in lists and in sentences about the hero: other questions may be answered out of them.
 */
export function readWords(text, lists, { laid = false } = {}) {
  const idx = indexes(lists);
  const known = (s) => [...namesIn(s, idx.classes), ...namesIn(s, idx.species), ...namesIn(s, idx.backgrounds)].sort((a, b) => a.at - b.at);
  const cut = cutUp(text, { laid });
  const ev = new Evidence();
  readName(cut, known, ev);
  const named = ev.settle('name');
  // "Garrick" in one line, and "Garrick Moss" in another.
  for (const n of named.value ? [named] : named.likely.slice(0, 1)) {
    if (!/^\p{L}+$/u.test(n.value)) continue;
    const whole = new Set([...cut.paragraphs.filter((p) => !p.others).map((p) => p.text).join('\n').matchAll(new RegExp(`(?<![\\p{L}'-])${n.value}(?:\\s+(?:${NAME_WORD})){1,3}`, 'gu'))].map((m) => m[0].replace(/'s$/, '')).filter((w) => !known(w).length));
    if (whole.size === 1) [n.value] = whole;
  }
  const who = readWho(cut, lists, idx, known, ev, named.value || (named.likely.length === 1 ? named.likely[0].value : ''));
  const { about, levels, subs, strange } = who;
  // The sentences as they were put together, so that what others have can be taken out of it.
  const flowing = [...cut.rows.map((r, i) => (r.prose ? '' : cut.parts.filter((p) => p.line === i && p.own).map((p) => p.text).join('\n'))), ...about.filter((r) => r.who !== 'other').map((r) => r.s)].join('\n').replace(/\n{3,}/g, '\n\n');

  const likely = {};
  const ask = (key, rows) => { if (rows.length) likely[key] = rows; };
  if (!named.value) ask('name', named.likely);

  const cls = ev.settle('classes');
  const total = levels.settle('*');
  let classes = [];
  // "Rogue" in one place and "Rogue 3 / Fighter 2" in another do not say something else.
  let ids = cls.value;
  if (!ids && cls.likely.length > 1) { const long = cls.likely.map((l) => l.value).sort((a, b) => b.length - a.length)[0]; const strong = (ev.rows.get('classes') || []).filter((r) => r.weight >= SENTENCE); if (strong.length && strong.every((r) => r.value.split('/').every((id) => long.split('/').includes(id)))) ids = long; }
  const quotes = { classes: cls.quote || cls.likely[0]?.quote || '' };
  if (ids) {
    classes = ids.split('/').map((id, i, all) => {
      const own = levels.settle(id);
      const split = typeof total.value === 'string' ? total.value.split('/').map(Number) : null;
      let level = own.value ?? (split?.length === all.length ? split[i] : all.length === 1 ? total.value : null);
      // Two levels for one class, each with good words for it: neither.
      if (all.length === 1 && own.value && total.value && own.value !== total.value) { level = null; ask('level', [{ value: total.value, quote: total.quote }, { value: own.value, quote: own.quote }]); }
      if (!level && all.length === 1 && !likely.level) ask('level', [...own.likely, ...total.likely].filter((l) => Number(l.value)));
      const sub = subs.get(id);
      const good = Number(level) >= 1 && Number(level) <= 20 ? Number(level) : null;
      return { class: id, subclass: sub && (good || 1) >= 3 ? sub.id : null, level: good || 1, ...(good ? {} : { unsure: true }) };
    });
  } else {
    ask('classes', cls.likely.filter((l) => !ev.no.has(`classes:${l.value}`)).map((l) => {
      const [id] = l.value.split('/');
      return { value: id, quote: l.quote, level: levels.settle(id).value || (Number(total.value) || null), subclass: subs.get(id)?.id || null };
    }));
  }
  const pick = (kind) => { const got = ev.settle(kind); if (!got.value) ask(kind, got.likely); else quotes[kind] = got.quote; return got.value; };
  const species = pick('species');
  const background = pick('background');

  const { scores, likely: some, quote: seen } = readScores(cut, flowing, about);
  quotes.scores = seen || '';
  if (some) likely.scores = some;
  const lines = listsIn(cut, idx);
  const sum = classes.some((c) => c.unsure) ? 0 : classes.reduce((n, c) => n + c.level, 0);
  const got = readSkills(cut, lines, about, scores, sum);
  if (got.likely) likely.skills = got.likely;
  const { things, coins } = readThings(cut, lines, about, idx);
  // A species that was not known in one place and is in another needs no word.
  const odd = [...new Set(strange)].filter((s) => !(species && /^(?:Species|Race)/i.test(s)) && !(classes.length && /^Class/.test(s)) && !(background && /^Background/.test(s))).slice(0, 8);
  // A half-elf is no elf and no human, so nothing is offered for that.
  const sure = [...cut.parts.filter((p) => p.own).map((p) => p.text), ...about.filter((r) => who.good.has(r.s)).map((r) => r.s)].join('\n');
  return { name: named.value || '', classes, species, background, scores, skills: got.skills, expertise: got.expertise, heard: got.heard, spells: readSpells(cut, lines, about, idx).map((x) => x.id), things, coins,
    said: readNumbers(flowing, about), story: storyCut(cut.story), cut: cut.story.length > MOST_STORY, likely, strange: odd, sure, quotes };
}

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
/**
 * The plain text, and what it left open out of the same pages with their columns kept apart. Where both are sure and
 * do not agree, nothing is filled in.
 */
export function readBoth(text, laid, lists) {
  const a = readWords(text, lists);
  if (!laid || !laid.trim()) return a;
  const b = readWords(laid, lists, { laid: true });
  const out = { ...a, likely: { ...a.likely }, said: { ...b.said, ...a.said }, coins: { ...b.coins, ...a.coins } };
  const ids = (list) => list.map((c) => [c.class, c.unsure ? 0 : c.level]);
  if (!a.classes.length || a.classes.some((c) => c.unsure) && same(a.classes.map((c) => c.class), b.classes.map((c) => c.class))) {
    // A story that names two is asked, whatever its columns say.
    if (b.classes.length && !(a.likely.classes?.length > 1)) { out.classes = b.classes; delete out.likely.classes; delete out.likely.level; if (b.likely.level) out.likely.level = b.likely.level; }
  } else if (b.classes.length && !b.classes.some((c) => c.unsure) && !same(ids(a.classes), ids(b.classes))) {
    out.classes = [];
    out.likely.classes = [a, b].map((r) => ({ value: r.classes[0].class, level: r.classes[0].level, subclass: r.classes[0].subclass, quote: r.quotes.classes || '' }));
  }
  for (const k of ['name', 'species', 'background']) {
    if (!a[k] && b[k] && !(a.likely[k]?.length > 1)) { out[k] = b[k]; out.quotes = { ...out.quotes, [k]: b.quotes[k] }; delete out.likely[k]; } else if (!a[k] && !a.likely[k] && b.likely[k]) out.likely[k] = b.likely[k];
  }
  const [x, y] = [a, b].map((r) => Object.keys(r.scores).length);
  const off = ABILITIES.some((k) => a.scores[k] !== undefined && b.scores[k] !== undefined && a.scores[k] !== b.scores[k]);
  if (off && y === 6) { out.scores = {}; out.likely.scores = { value: b.scores, quote: b.quotes.scores || '' }; } else if (y > x && !off) { out.scores = b.scores; delete out.likely.scores; if (b.likely.scores) out.likely.scores = b.likely.scores; }
  if (!a.heard && b.heard) { out.skills = b.skills; out.expertise = b.expertise; out.heard = true; delete out.likely.skills; if (b.likely.skills) out.likely.skills = b.likely.skills; }
  if (b.spells.length > a.spells.length) out.spells = b.spells;
  if (b.things.length > a.things.length) out.things = b.things;
  if (Object.keys(a.likely).length === 0 && !a.sure.trim()) out.sure = b.sure;
  out.strange = [...new Set([...a.strange, ...b.strange])].filter((s) => !(out.species && /^(?:Species|Race)/i.test(s)) && !(out.classes.length && /^Class/.test(s)) && !(out.background && /^Background/.test(s)));
  return out;
}
