/**
 * Levels and names as people write them (import layer 1).
 *
 * Every reader asks here, so that "Whistle (7th level)" is one and the same
 * thing on a page, in Markdown and in plain text. Pure: words in, facts out.
 */

/** Bold and italic marks off, one space between words. */
const bare = (s) => String(s ?? '').replace(/\*\*|__/g, '').replace(/(^|[\s("])[*_](?=\S)|(\S)[*_](?=[\s).,:;"!?]|$)/g, '$1$2').replace(/\s+/g, ' ').trim();

const SMALL = /^(of|the|and|a|an|in|on|to|with|for|or|at|as|into|over|under|than|not|but|from|by|de|la|le|du|des|del|der|die|das|und|et|y|e|von|il|di)$/i;
/** A short line in capitals or Title Case, with no end to it. */
export function looksLikeName(line) {
  const t = line.trim();
  if (t.length < 3 || t.length > 64 || /[.,;!?]$/.test(t) || !/^["'(]?[A-Z\u00c0-\u00de0-9]/.test(t) || /\t|\|/.test(t)) return false;
  const words = t.replace(/[^\p{L}\p{N}' -]/gu, ' ').split(/\s+/).filter(Boolean);
  if (!words.length || words.length > 9) return false;
  const big = words.filter((w) => /^[\p{Lu}\p{N}]/u.test(w) || SMALL.test(w)).length;
  return big / words.length >= 0.75;
}

/* ------------------------------------------------------------------ */
/* levels                                                              */
/* ------------------------------------------------------------------ */

const ORDINALS = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh',
  'twelfth', 'thirteenth', 'fourteenth', 'fifteenth', 'sixteenth', 'seventeenth', 'eighteenth', 'nineteenth', 'twentieth'];
const TH = '(?:st|nd|rd|th|\\.|\u00b0|\u00ba|er|e|\u00e8me|eme|o)';
export const WORD = '(?:level|lvl\\.?|lv\\.?|niveau|nivel|n\u00edvel|livello|stufe)';
export const digits = (text) => String(text).replace(new RegExp(`\\b(${ORDINALS.join('|')})(?=[ -]level)`, 'gi'),
  (w) => { const n = ORDINALS.indexOf(w.toLowerCase()) + 1; return `${n}${{ 1: 'st', 2: 'nd', 3: 'rd' }[n] || 'th'}`; });
export const inRange = (n) => (Number(n) >= 1 && Number(n) <= 20 ? Number(n) : null);

const N = `(?:${WORD}\\s*(\\d{1,2})|(\\d{1,2})\\s*${TH}?[ -]?\\s*${WORD})`;
const LINE = new RegExp(`^(?:prerequisite|requires|available|gained|unlocks?|voraussetzung)?[:\\s]*(?:at|ab)?\\s*(?:\\p{L}+\\s+)?${N}\\b(?<tail>[^.]*)$`, 'iu');
/** "3rd-level Way of the Ember feature", "(Level 3)", "Monk level 6": a line that only says a level. */
export function levelLine(text) {
  const t = digits(bare(text)).replace(/^[\s([]+|[\s)\].:]+$/g, '');
  if (!t || t.length > 90) return null;
  const m = LINE.exec(t);
  if (!m) return null;
  const tail = m.groups.tail.trim();
  if (tail && !/\b(feature|features|ability|required|or higher|merkmal|aptitude|rasgo|privilegio|capacit\u00e9)s?$/i.test(tail)) return null;
  return inRange(m[1] || m[2]);
}

const SAID = new RegExp(`\\b(?:at|by|from|on|when|once|after|reach(?:ing|es)?|starting|beginning|upon|until|ab|auf|mit|erreichst|au|du|\u00e0|partir|al|a|en|dal|del|no|do)\\s+`
  + `(?:(?:the|you|der|dem|your|le|la|el|il|\\p{L}+er|\\p{L}+)\\s+){0,2}${N}(?!\\s*(?:or (?:lower|higher)\\s+(?:spell|slot)|spell|slot))`, 'giu');
/** The level a text gives itself: "At 3rd level, ...", "When you reach level 6 ...". */
export function levelSaid(text) {
  const t = digits(text).slice(0, 420);
  for (const m of t.matchAll(SAID)) {
    const n = inRange(m[1] || m[2]);
    if (n && !/\b(spells?|slots?)\b[^.]{0,20}$/i.test(t.slice(Math.max(0, m.index - 24), m.index))) return n;
  }
  return inRange(/^\s*level\s+(\d{1,2})\s*[:.+]/i.exec(t)?.[1]);
}

/** A heading's own words apart from the level in them. */
export function nameAndLevel(text) {
  const t = digits(bare(text)).replace(/\s+/g, ' ').trim();
  const before = new RegExp(`^${N}\\s*[:.\\u2013\\u2014-]\\s*(\\S.*)$`, 'iu').exec(t);
  if (before) return { name: before[3], level: inRange(before[1] || before[2]) };
  const after = new RegExp(`^(.+?)\\s*[([,:\\u2013\\u2014-]+\\s*(?:at\\s+|\\p{L}+\\s+)?(?:${N}|(\\d{1,2})(?:st|nd|rd|th))(?:\\s+(?:[\\p{L} ]+\\s)?(?:feature|ability))?\\s*[)\\]]?$`, 'iu').exec(t);
  if (after) return { name: after[1].trim(), level: inRange(after[2] || after[3] || after[4]) };
  const within = new RegExp(`^(.+?)\\s*\\((?:at\\s+)?${N}\\b[^)]*\\)$`, 'iu').exec(t);
  if (within) return { name: within[1], level: inRange(within[2] || within[3]) };
  return { name: t.replace(/[.:]+$/, ''), level: null };
}


/* ------------------------------------------------------------------ */
/* a name with its level, in a line of its own or before its text      */
/* ------------------------------------------------------------------ */

const FEATURE = /\b(?:feature|ability|merkmal|aptitude|rasgo|privilegio|capacit\u00e9)s?$/i;

/**
 * A text that begins with a line about its level and goes on after it:
 * "3rd-level feature. Your hand is stone." -> { level: 3, rest: 'Your hand is stone.' }
 */
export function levelOpens(text) {
  const t = String(text || '').trim();
  for (const m of t.slice(0, 110).matchAll(/[.:;)\]\u2013\u2014\n]|\s-\s|\bfeature(?=\s+[\p{Lu}"])/gu)) {
    const end = m.index + (/^f/i.test(m[0]) ? m[0].length : /[)\]]/.test(m[0]) ? 1 : 0);
    const said = t.slice(0, end);
    // "2nd level Channel Divinity. You push": the rest of it is a name, and no sentence.
    const level = levelLine(said) || (m[0] === '.' ? levelLine(said.replace(/((?:level|lvl)) (?:\p{Lu}[\p{L}']*\s?){1,3}$/u, '$1')) : null);
    const rest = t.slice(m.index + m[0].length).replace(/^[\s.:;)\]_*\u2013\u2014-]+/, '');
    if (level && rest) return { level, rest };
  }
  return null;
}

const LV = `(?:${N}|(\\d{1,2})(?:st|nd|rd|th))`;
const AFTER = new RegExp(`^([^.!?:;()[\\]]{2,70}?)\\s*[([]\\s*(?:at\\s+|\\p{L}+\\s+)?${LV}[^)\\]]{0,40}[)\\]]\\s*(?:[.:\\u2013\\u2014-]+\\s*)?(\\S.*)?$`, 'iu');
const BESIDE = new RegExp(`^([^.!?:;()[\\]]{2,70}?)\\s*(?:[,:|\\u2013\\u2014]|\\s-)\\s*(?:at\\s+)?${LV}(?:\\s+(?:feature|ability))?\\s*(?:[.:]\\s*(\\S.*)?)?$`, 'iu');
const BEFORE = new RegExp(`^[([]?${LV}[)\\]]?\\s*(?:[:.)|\\u2013\\u2014]|-(?=\\s))\\s*([^.!?:;,()[\\]]{2,60})(?:[.:]\\s+(\\S.*))?$`, 'iu');
const STUCK = new RegExp(`^${LV}\\s+(\\p{Lu}[^.!?:;,()[\\]]{1,60})$`, 'u');
const SAYS = /^(?:prerequisites?|requires?|available|gained|levels?|class|subclass|you|your|when|whenever|if|as|at|this|these|it|its|each|once|while|until|the (?:damage|target|range|bonus|number)|starting|beginning|damage|cantrips?|spells?)\b/i;
const NOT_NAME = /\b(?:spells?|slots?|levels?|feature|features|hero|character|party)$/i;
const CLASSY = /^(?:barbarian|bard|cleric|druid|fighter|monk|paladin|ranger|rogue|sorcerer|warlock|wizard)$/i;

/**
 * "Whistle (7th level)", "Whistle, 7th level: You whistle.", "7th: Whistle. You
 * whistle." -> { name, level, rest }. Null for a sentence that names a level.
 */
export function headOf(line, { spells = false } = {}) {
  // Bold around the name says where it ends: "**2nd level - Night Eyes** You see far."
  const thick = /^(?:\u2022\s*|\d{1,2}[.)]\s+)?\*\*_?([^*]{2,90}?)_?\*\*[.:]?\s+(\S.*)$/.exec(String(line ?? ''));
  const inside = thick && !/[.:]\s*_?$/.test(thick[1]) ? headOf(thick[1], { spells }) : null;
  if (inside && !inside.rest) return { ...inside, rest: bare(thick[2]) };
  const raw = bare(line).replace(/^(?:\u2022\s*|\d{1,2}[.)]\s+)/, '');
  if (!raw || !/\d|level/i.test(raw.slice(0, 130))) return null;
  const t = digits(raw);
  const good = (name, level, rest, strict) => {
    const called = String(name || '').trim();
    const n = inRange(level);
    if (!n || !/^["'\p{Lu}]/u.test(called) || SAYS.test(called) || NOT_NAME.test(called) || CLASSY.test(called)) return null;
    if (called.split(' ').length > 8 || (strict && !looksLikeName(called))) return null;
    if (rest && !/^["'(\p{Lu}\d]/u.test(rest)) return null;
    return { name: called, level: n, rest: rest || '' };
  };
  const after = AFTER.exec(t);
  if (after && !(spells && !after[5])) return good(after[1], after[2] || after[3] || after[4], after[5]);
  const beside = BESIDE.exec(t);
  if (beside) return good(beside[1], beside[2] || beside[3] || beside[4], beside[5], Boolean(beside[5]) || beside[1].split(' ').length > 4);
  if (levelLine(t)) return null;
  const before = BEFORE.exec(t);
  // "3rd: Fly" below "Expanded spells" is a spell, and no feature.
  if (before && !(spells && !before[5])) return good(before[4], before[1] || before[2] || before[3], before[5], true);
  const stuck = spells ? null : STUCK.exec(t);
  if (stuck && !FEATURE.test(stuck[4])) return good(stuck[4], stuck[1] || stuck[2] || stuck[3], '', true);
  return null;
}
