/**
 * What a hero speaks. Everybody knows Common. Two more are chosen when a hero is
 * made, and stand on the hero as `languages`. What a class gives is asked with
 * its other choices, and is worked out with them. Nothing here reads or saves.
 */

/** The languages anybody can begin with, and those that are rare. */
export const STANDARD = ['Common Sign Language', 'Draconic', 'Dwarvish', 'Elvish', 'Giant', 'Gnomish', 'Goblin', 'Halfling', 'Orc'];
export const RARE = ['Abyssal', 'Celestial', 'Deep Speech', 'Druidic', 'Infernal', 'Primordial', 'Sylvan', "Thieves' Cant", 'Undercommon'];
/** So many are chosen at the beginning. */
export const TWO = 2;

const list = (x) => (Array.isArray(x) ? x : []);
const key = (s) => String(s || '').trim().toLowerCase();
const GIVEN = { druid: 'Druidic', rogue: "Thieves' Cant" };

/** [{ name, from }], Common first. `choices` is the sheet's list of what was chosen. */
export function spokenBy(hero, choices = []) {
  const out = [{ name: 'Common', from: 'Everybody' }];
  const add = (name, from) => { if (name && !out.some((x) => key(x.name) === key(name))) out.push({ name, from }); };
  for (const c of list(hero.classes)) add(GIVEN[c?.class], 'Class');
  for (const c of choices) if (/^language/.test(c.key) && c.value) add(c.options.find((o) => o.key === c.value)?.label, c.from);
  for (const name of list(hero.languages)) if (typeof name === 'string') add(name.trim().slice(0, 60), 'Chosen');
  return out;
}

/** How many of the two are still to be chosen. */
export const stillToChoose = (hero) => Math.max(0, TWO - list(hero.languages).length);
export const withTongue = (hero, name) => ({ ...hero, languages: [...list(hero.languages).filter((x) => key(x) !== key(name)), name] });
export const withoutTongue = (hero, name) => ({ ...hero, languages: list(hero.languages).filter((x) => key(x) !== key(name)) });

/** Who of the heroes speaks what a stat block names: [{ name, who: [names] }]. `heroes`: [{ name, languages }]. */
export function sharedWith(words, heroes) {
  const said = key(words);
  if (!said) return [];
  const names = [...new Set(['Common', ...STANDARD, ...RARE, ...heroes.flatMap((h) => list(h.languages).map((l) => l.name))])];
  const all = /\ball languages\b/.test(said);
  return names.filter((n) => all ? heroes.some((h) => list(h.languages).some((l) => l.name === n)) : new RegExp(`(?:^|[^a-z'])${key(n).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?![a-z'])(?! sign)`).test(said))
    .map((name) => ({ name, who: heroes.filter((h) => list(h.languages).some((l) => key(l.name) === key(name))).map((h) => h.name) }));
}
