/**
 * What a hero casts with: a spell with a material needs the thing itself, a
 * Component Pouch, or the focus of their class. How strictly the table takes it
 * is the rule "casting-needs": shut, ask, or not counted.
 *
 * derive() puts gearFor() on the sheet, so that a phone, the DM and a casting
 * say the same. Which spell it is about is asked in materials.js. Nothing here
 * reads or saves.
 */

import { settingsOf } from './tablerules.js';

const list = (x) => (Array.isArray(x) ? x : []);
const ARCANE = { name: 'an Arcane Focus', is: /\barcane focus\b|\b(?:wand|staff|orb|rod|crystal)\b/i };
const HOLY = { name: 'a Holy Symbol', is: /\bholy symbol\b|\b(?:amulet|emblem|reliquary)\b/i };
const DRUIDIC = { name: 'a Druidic Focus', is: /\bdruidic focus\b|\bmistletoe\b|\byew\b|\bwooden staff\b|\btotem\b/i };
const SONG = { name: 'a Musical Instrument', is: /\bmusical instrument\b|\b(?:bagpipes?|drum|dulcimer|flute|horn|lute|lyre|harp|viol|shawm|fiddle|pipes)\b/i };
const BOOK = { name: 'their spellbook', is: /\bspellbook\b/i };
const OF = { bard: [SONG], cleric: [HOLY], paladin: [HOLY], druid: [DRUIDIC], ranger: [DRUIDIC], sorcerer: [ARCANE], warlock: [ARCANE], wizard: [ARCANE, BOOK] };
const ANY = [ARCANE, HOLY, DRUIDIC, SONG];
const POUCH = /\bcomponent pouch\b/i;

/** The foci of a hero's classes. A class of one's own goes by the one it is based on, and else any will do. */
export function fociOf(hero, classes = []) {
  const ids = list(hero.classes).map((c) => String(c?.class || ''));
  const kinds = ids.flatMap((id) => OF[id] || OF[list(classes).find((c) => c.id === id)?.basedOn] || []);
  return kinds.length ? [...new Set(kinds)] : ANY;
}

const has = (entry) => entry && Math.floor(Number(entry.qty ?? 1)) > 0;
/** { how: 'shut'|'ask'|'off', lack: what is missing in words or null, pass: the DM lets the next one through } */
export function gearFor(hero, rules, classes) {
  const rule = settingsOf(rules, 'casting-needs');
  // A table that never laid down a rule is asked, as one that was going on before there was this one.
  const how = !rules ? 'ask' : rule?.on ? rule.how || 'shut' : 'off';
  if (how === 'off') return { how, lack: null, pass: false };
  const foci = fociOf(hero, classes);
  const held = list(hero.inventory).some((i) => has(i) && (i.focus || POUCH.test(i.name || '') || foci.some((f) => f.is.test(i.name || ''))));
  // "I have it" is an answer to a question, and a table that shuts asks none.
  const told = how === 'ask' && list(hero.hasMaterials).includes('focus');
  return { how, lack: held || told ? null : ['a Component Pouch', ...foci.map((f) => f.name)].join(' or '), pass: Boolean(hero.castPass) };
}
