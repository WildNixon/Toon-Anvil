/**
 * LACKING - the creatures a book sends against the party without a stat block.
 *
 * "Three ember wardens stand here", and the book says nowhere what an ember
 * warden can do. lackingIn() finds those: a few words after a number or an "a"
 * that are no monster the app has, and that read like somebody who fights. It
 * asks nobody and saves nothing. standIns() gives the nearest the app has, and
 * blankFoe() and foeFrom() make a stat block of the DM's own (modes/dm/lacking-box.js).
 *
 * What the DM said about one is kept on the adventure's own page as `stands`:
 * [{ name, to }], `to` the id of a stat block, or null for "no creature".
 */

import { NUMBERS, countSaid, diceSaid, forms } from './adventure.js';
import { longHash } from './pages.js';
import { CR_XP } from './rules2024.js';

const list = (x) => (Array.isArray(x) ? x : []);
const str = (x) => (typeof x === 'string' ? x : '');
const plain = (s) => str(s).trim().toLowerCase().replace(/[\s-]+/g, ' ');

// Who fights, in any book: trades and kinds, no name out of one.
const FOLK = new Set(`acolyte ambusher archer assassin bandit basilisk bat bear beast beetle berserker bodyguard brawler brute captain centipede champion conjurer construct crab crawler crocodile cultist
  cutthroat defender demon devil dragon drake dretch druid dwarf eel elemental elf enforcer fanatic fiend flayer fungus gargoyle ghast ghost ghoul giant gladiator gnoll goblin golem guard guardian hag halfling
  harpy hound hunter hydra imp jailer jelly keeper killer knight kobold lizard lurker mage marauder mercenary mimic minotaur monk mummy necromancer nightmare ogre ooze orc phantom pirate priest
  priestess quartermaster raider ranger rat raven reaver robber rogue scorpion scout sentinel sentry serpent servant shaman shark skeleton slaver smuggler snake soldier sorcerer spawn specter spider
  spirit sprite spy squire stalker thief thug treant troll vampire veteran vine warden warlock warrior watcher watchman werewolf wight witch wizard wolf worm wraith wyrm zombie`.split(/\s+/));
const KIN = /(?:folk|kin|born|spawn|guard|blade|fiend)$/;
const NOBODY = new Set(`foot feet mile yard inch pound hundred thousand day night hour minute round turn week month year time level door room chamber tunnel passage way side wall pillar column step stair table chair bed barrel crate chest
  bottle flask vial potion scroll coin gem piece point charge die check save throw page area part section chapter map key copy set row pair group kind type thing other more or of and to in on at by with from per
  such few many copper silver gold electrum platinum statue corpse body torch lantern candle rope arrow bolt dagger sword shield suit spear spell slot hit result success failure character player adventurer
  party hero member child man woman person people villager word name sentence question hand finger leg eye arm head tooth claw floor shelf book tome letter note window hole pit trap bridge boat ship cart wagon tent
  house building shop tower gate lever statuette ring crystal stone rock boulder pool stream mushroom tree plant meal ration waterskin square cube cone bonus penalty action attack option choice chance sort bit number`.split(/\s+/));
const ADJ = new Set(`hungry wary angry sleeping hostile armed bored drunk drunken young old wounded loyal large small huge tiny nearby remaining additional other same dead hidden invisible single more surviving
  tired alert nervous cruel fierce mounted unarmed captive friendly local curious injured well lone very next but able visible heavily lightly newly second third first last different identical such`.split(/\s+/));
const FIGHTS = /^[^.;:!?\n]{0,30}?\b(?:attacks?|fights?|guards?|patrols?|lurks?|hides?|waits?|lairs?|sleeps?|charges?|ambush(?:es)?|defends?|stands? (?:watch|guard|here)|keeps? watch|pursues?|hunts?|feasts?|dwells?|(?:are|is) (?:here|posted|stationed|hiding|waiting|sleeping)|crouch(?:es)?|prowls?|roams?|nests?|emerges?|arrives?|surrenders?|flees?|demands?|snarls?|noncombatants?)\b/i;
const BLOCK = /\b(?:stat(?:istic)?s? blocks?|statistics|stats)\b/i;

/** One of several: "wardens" -> "warden", "wolves" -> "wolf". */
export function oneOf(word) {
  if (/men$/i.test(word)) return word.replace(/en$/i, 'an');
  if (/[^aeiou]ies$/i.test(word)) return word.replace(/ies$/i, 'y');
  if (/(?:l|ar|ea|oa)ves$/i.test(word)) return word.replace(/ves$/i, 'f');
  if (/(?:s|x|z|ch|sh)es$/i.test(word)) return word.replace(/es$/i, '');
  return /[^s]s$/i.test(word) ? word.slice(0, -1) : word;
}
const bare = (text) => text.replace(/\[([^[\]\n]*)\]\((?!monsters)[^()\n]*\)/g, '$1');
const folk = (w) => FOLK.has(w) || (KIN.test(w) && w.length > 6);

/**
 * texts: [{ text, page, at }], `at` whatever finds the place again. `known`: the
 * names the app has a stat block for. Answers [{ name, key, places, most, dice,
 * line, page, sure }], who stands in most places first.
 */
export function lackingIn(texts, known = [], { most = 60 } = {}) {
  const names = [...new Set(known.map(str).filter((n) => n.length > 2))].sort((a, b) => b.length - a.length);
  const has = names.length ? new RegExp(`(?:^|[\\s-])(?:${names.map(forms).join('|')})$`, 'i') : /(?!)/;
  const all = [];
  const word = "[a-zA-Z][a-z'\\u2019-]*[a-z]";
  const re = new RegExp(`\\b((?:\\d{1,2}d\\d{1,2}(?:\\s*[+\\u2212-]\\s*\\d{1,2})?|\\d{1,2}|${NUMBERS.join('|')}|an?|one|another|a single|a dozen|a pair of)\\s+)(\\*{0,3})((?:${word}\\s+){0,3}?${word})(?=(\\*{1,3})|[\\s.,;:!?)]|$)`, 'gi');
  for (const t of texts) {
    const text = bare(str(t.text));
    for (const m of text.matchAll(re)) {
      const [, before, , , shut] = m;
      const many = countSaid(before) > 1;
      const from = m.index + m[1].length + m[2].length;
      // As many words as go on: bold ends by itself, and else the words up to one that is somebody.
      const run = new RegExp(`^(?:${word}\\s+){0,3}${word}`).exec(text.slice(from))?.[0] || m[3];
      const words = (m[2] && shut ? text.slice(from).split(/\*{1,3}/)[0] : run).trim().split(/\s+/).slice(0, 4);
      const bold = Boolean(m[2] && shut) && words.length < 5;
      // "Ember wardens guard the gate": of several it is the first word that says several, and of one the words as long as they go on.
      let end = bold ? words.length : words.findIndex((w) => (many ? oneOf(w) !== w && folk(plain(oneOf(w))) : folk(plain(w))));
      if (end < 0) continue;
      if (!bold) end += 1;
      while (!bold && !many && words[end] && folk(plain(words[end]))) end += 1;
      const said = words.slice(0, end);
      const heads = plain(many ? oneOf(said.at(-1)) : said.at(-1));
      if (NOBODY.has(heads) || said.some((w, i) => i < said.length - 1 && /^(?:of|the|and|or|in|on|with|to|a|an|who|that|is|are|has|from|by|at|for|his|her|their|its)$/i.test(w))) continue;
      while (said.length > 1 && (ADJ.has(said[0].toLowerCase()) || /(?:ing|ly)$/.test(said[0]))) said.shift();
      const name = [...said.slice(0, -1), many ? oneOf(said.at(-1)) : said.at(-1)].join(' ');
      if (name.length < 3 || name.length > 50 || ADJ.has(name.toLowerCase())) continue;
      if (said.some((w) => /^(?:hundred|thousand|dozen)$/i.test(w))) continue;
      // "A dwarf commoner": the word after it is one the app has.
      if (has.test(said.join(' ')) || has.test(name) || (!many && words[end] && has.test(words.slice(0, end + 1).join(' ')))) continue;
      const rest = text.slice(from + words.slice(0, end).join(' ').length + (bold ? 2 : 0)).replace(/^\*+/, '');
      const score = (bold ? 3 : 0) + (folk(heads) ? 2 : 0) + (FIGHTS.test(rest) ? 2 : 0) + (BLOCK.test(rest.slice(0, 60)) ? 3 : 0) + (many ? 1 : 0);
      if (score < 3) continue;
      all.push({ name, key: plain(name), at: t.at ?? null, page: t.page ?? null, n: countSaid(before) || 1, dice: diceSaid(before), score, line: lineAt(text, m.index) });
    }
  }
  const groups = new Map();
  // "Three grim ember wardens" and "two ember wardens" are one kind: the shorter name that stands by itself too.
  const keys = new Set(all.map((x) => x.key));
  for (const x of all) {
    const parts = x.key.split(' ');
    const key = parts.map((_, i) => parts.slice(i).join(' ')).slice(1).filter((k) => keys.has(k) && k.includes(' ')).at(-1) || x.key;
    const had = groups.get(key) || { name: x.key === key ? x.name : x.name.split(/\s+/).slice(-key.split(' ').length).join(' '), key, where: new Set(), most: 0, dice: null, line: x.line, page: x.page, score: 0 };
    had.where.add(x.at ?? x.page);
    if (x.n > had.most) Object.assign(had, { most: x.n, dice: x.dice });
    if (x.score > had.score) Object.assign(had, { score: x.score, line: x.line, page: x.page });
    groups.set(key, had);
  }
  return [...groups.values()].map(({ where, score, name, ...g }) => ({ ...g, name: name[0].toUpperCase() + name.slice(1), places: where.size, sure: score > 4 }))
    .sort((a, b) => Number(b.sure) - Number(a.sure) || b.places - a.places || b.most - a.most || a.name.localeCompare(b.name)).slice(0, most);
}

function lineAt(text, at) {
  const from = at - /[^\n]*$/.exec(text.slice(0, at))[0].split(/(?<=[.!?]\s)/).pop().length;
  const end = text.slice(at).search(/[.!?](?:\s|$)|\n/);
  return text.slice(from, end < 0 ? undefined : at + end + 1).replace(/\[([^[\]\n]*)\]\([^()\n]*\)/g, '$1').replace(/[*_|]{1,3}/g, '').trim().slice(0, 240);
}

/* ------------------------------------------------------------------ */
/* who could stand in                                                  */
/* ------------------------------------------------------------------ */

const crOf = (m) => Number(m?.cr) || 0;
const pairs = (s) => { const t = plain(s).replace(/\s/g, ''); return new Set(Array.from({ length: Math.max(0, t.length - 1) }, (_, i) => t.slice(i, i + 2))); };
// What a trade is nearest to among the rules' own, where the word itself is not one of theirs.
const NEAR = { thug: 'tough', dwarf: 'guard', elf: 'scout', halfling: 'scout', orc: 'tough', demon: 'dretch', devil: 'imp', giant: 'ogre', minotaur: 'minotaur of baphomet', archer: 'scout', hunter: 'scout', ranger: 'scout', raider: 'bandit', robber: 'bandit', smuggler: 'bandit', pirate: 'bandit', slaver: 'bandit captain', thief: 'spy', cutthroat: 'tough', enforcer: 'tough', brawler: 'tough', brute: 'tough',
  jailer: 'guard', warden: 'guard', sentry: 'guard', sentinel: 'guard', watchman: 'guard', keeper: 'guard', soldier: 'warrior infantry', mercenary: 'warrior infantry', defender: 'warrior infantry', veteran: 'warrior veteran', captain: 'guard captain', champion: 'gladiator',
  bodyguard: 'guard captain', wizard: 'mage', sorcerer: 'mage', conjurer: 'mage', warlock: 'cultist', fanatic: 'cultist fanatic', priestess: 'priest', shaman: 'druid', hound: 'wolf', jelly: 'ochre jelly', ooze: 'gray ooze', worm: 'giant centipede',
  spirit: 'specter', phantom: 'ghost', servant: 'commoner', squire: 'guard', crawler: 'giant centipede', beetle: 'giant fire beetle', serpent: 'giant constrictor snake', snake: 'venomous snake', construct: 'animated armor' };

/** The nearest stat blocks for a name, the best first. `line` is what the book says of them. */
export function standIns(name, monsters, { line = '', level = 3, most = 3 } = {}) {
  const words = plain(name).split(' ').flatMap((w) => [w, oneOf(w)]);
  const hint = plain(NEAR[oneOf(words.at(-1))] || '');
  const mine = pairs(name);
  // "Use the polar bear statistics": then the book itself names who stands in.
  const uses = plain(/\buse(?:s)? (?:the )?([\w' -]{3,40}?) (?:stat|statistics)\b/i.exec(line)?.[1] || '');
  const beastly = /(?:bat|bear|beast|beetle|centipede|crab|crawler|crocodile|eel|hound|lizard|rat|raven|scorpion|shark|snake|serpent|spider|wolf|worm|toad|ooze|jelly|drake|dragon|fungus|vine|demon|devil|elemental|golem|construct)$/.test(oneOf(words.at(-1)));
  const told = new Set(plain(line).match(/[a-z]{4,}/g) || []);
  return list(monsters).filter((m) => m?.name && m.cr !== null && m.cr !== undefined).map((m) => {
    const theirs = plain(m.name).split(' ');
    const shared = theirs.filter((w) => words.includes(w)).length / theirs.length;
    const both = pairs(m.name);
    const near = [...both].filter((p) => mine.has(p)).length / Math.max(1, mine.size + both.size);
    const like = near > 0.2 ? near : 0;
    const sort = plain([m.type, ...list(m.tags)].join(' ')).split(/[^a-z]+/);
    const folkish = !beastly && /humanoid/i.test(str(m.type)) ? 0.8 : 0;
    const kind = (sort.some((w) => w.length > 3 && words.includes(w)) ? 1.5 : 0) + folkish + (theirs.concat(plain(m.type)).some((w) => w.length > 3 && told.has(w)) ? 0.5 : 0);
    return { m, by: shared * 4 + like * 3 + (plain(m.name) === hint ? 3 : 0) + (uses && plain(m.name) === uses ? 20 : 0) + kind - Math.abs(crOf(m) - Math.max(0.25, level / 3)) * 0.15 };
  }).sort((a, b) => b.by - a.by || crOf(a.m) - crOf(b.m)).slice(0, most).map((x) => x.m);
}

/* ------------------------------------------------------------------ */
/* one of the DM's own                                                 */
/* ------------------------------------------------------------------ */

const middle = (all) => { const s = all.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)] : 0; };
/** What an action says: { hit, harm }, the bonus to hit and the middle of the dice. */
function bite(action) {
  const text = str(action?.text);
  const hit = Number(/(?:Attack Roll:_?\s*|Attack:\s*)\+(\d+)/i.exec(text)?.[1]);
  const harm = [...text.matchAll(/(\d+) \(\d+d\d+/g)].reduce((n, m) => n + Number(m[1]), 0);
  return { hit, harm };
}
const TIMES = { two: 2, three: 3, four: 4, five: 5 };
/** What it does in a round when all of it lands. */
export function harmOf(m) {
  const acts = list(m.actions);
  const top = Math.max(0, ...acts.filter((a) => !/recharge|\/day/i.test(str(a.name))).map((a) => bite(a).harm));
  const times = TIMES[/\bmakes (two|three|four|five)\b/i.exec(str(acts.find((a) => /^multiattack/i.test(str(a.name)))?.text))?.[1]?.toLowerCase()] || 1;
  return top * times;
}
/** The middle of the rules' own monsters of each challenge: [{ cr, hp, ac, harm, hit }]. */
export function measures(monsters) {
  const by = new Map();
  for (const m of monsters) if (!m.custom && m.cr !== null && m.cr !== undefined) by.set(crOf(m), [...(by.get(crOf(m)) || []), m]);
  return [...by].sort((a, b) => a[0] - b[0]).map(([cr, all]) => ({ cr, hp: middle(all.map((m) => m.hp)), ac: middle(all.map((m) => m.ac)), harm: middle(all.map(harmOf).filter(Boolean)), hit: middle(all.flatMap((m) => list(m.actions).map((a) => bite(a).hit))) }));
}
/** The challenge of these numbers, by the rules' own monsters: the middle of what its defence and its attacks say. */
export function challengeOf({ hp, ac, harm, hit }, sizes) {
  const near = (key, value, other, have) => {
    const i = sizes.findIndex((s) => s[key] >= value);
    const at = i < 0 ? sizes.length - 1 : i;
    // Two points of armor or of the bonus to hit are about one step.
    return at + Math.trunc((have - sizes[at][other]) / 2);
  };
  const at = Math.round((near('hp', hp, 'ac', ac) + near('harm', harm, 'hit', hit)) / 2);
  return sizes[Math.max(0, Math.min(sizes.length - 1, at))]?.cr ?? 0;
}
const CR_WORDS = { 0.125: '1/8', 0.25: '1/4', 0.5: '1/2' };
export const crWords = (cr) => CR_WORDS[cr] || String(cr);

/** The form, filled from the monster it is like: plain fields that the DM changes. */
export function blankFoe(name, like) {
  const hits = list(like?.actions).filter((a) => bite(a).harm && bite(a).hit).slice(0, 2).map((a) => ({ name: a.name, hit: bite(a).hit, dice: (/\((\d+d\d+(?:\s*[+\u2212-]\s*\d+)?)\)/.exec(a.text)?.[1] || '1d6').replace(/\s/g, ''),
    type: /\)\s*(\w+) damage/i.exec(a.text)?.[1] || 'Bludgeoning', far: /range (\d+\/?\d*)/i.exec(a.text)?.[1] || '' }));
  const multi = TIMES[/\bmakes (two|three|four|five)\b/i.exec(str(list(like?.actions).find((a) => /^multiattack/i.test(str(a.name)))?.text))?.[1]?.toLowerCase()] || 1;
  return { name, like: like?.id || '', text: '', ac: like?.ac ?? 12, hp: like?.hp ?? 11, speed: str(like?.speed) || '30 ft.', times: multi, hits: hits.length ? hits : [{ name: 'Weapon', hit: 3, dice: '1d6+1', type: 'Bludgeoning', far: '' }] };
}
const DICE = /^(\d{1,2})d(\d{1,3})(?:([+\u2212-])(\d{1,2}))?$/;
export const middleOf = (dice) => { const [, n, d, sign, more = 0] = DICE.exec(str(dice).replace(/\s/g, '')) || []; return n ? Math.max(1, Math.floor((Number(n) * (Number(d) + 1)) / 2) + (sign && sign !== '+' ? -1 : 1) * Number(more)) : 0; };
/** The numbers of the form, for challengeOf(). */
export const numbersOf = (form) => ({ hp: Number(form.hp) || 1, ac: Number(form.ac) || 10, harm: Math.max(0, ...form.hits.map((h) => middleOf(h.dice))) * (Number(form.times) || 1), hit: Math.max(0, ...form.hits.map((h) => Number(h.hit) || 0)) });
/** Why it cannot be kept yet, or ''. */
export const foeWrong = (form) => (!form.name.trim() ? 'Give it a name.' : !(form.hp > 0 && form.hp < 1500) ? 'Hit points are a number from 1 on.' : !(form.ac > 4 && form.ac < 31) ? 'Armor Class is a number from 5 to 30.'
  : form.hits.some((h) => !DICE.test(str(h.dice).replace(/\s/g, ''))) ? 'Damage is dice, for example 2d6+3.' : '');

const AWAY = { two: 2, three: 3, four: 4, five: 5 };
/** The stat block of the form, over the one it is like. `campaign` is whose it is. */
export function foeFrom(form, like, sizes, campaign) {
  const cr = challengeOf(numbersOf(form), sizes);
  const { source, updatedAt, createdAt, shadowed, replaces, custom, ...rest } = structuredClone(like || {});
  const attacks = form.hits.map((h) => ({ name: h.name.trim() || 'Attack', text: `_${h.far ? 'Ranged' : 'Melee'} Attack Roll:_ +${Number(h.hit) || 0}, ${h.far ? `range ${h.far} ft.` : 'reach 5 ft.'} _Hit:_ ${middleOf(h.dice)} (${str(h.dice).replace(/\s/g, '').replace(/([+\u2212-])/, ' $1 ')}) ${str(h.type).replace(/^./, (c) => c.toUpperCase())} damage.` }));
  const many = Object.keys(AWAY).find((k) => AWAY[k] === Number(form.times));
  const old = new Set(list(like?.actions).filter((a) => bite(a).harm && bite(a).hit).map((a) => a.name));
  const kept = list(like?.actions).filter((a) => !old.has(a.name) && !/^multiattack/i.test(a.name));
  return { ...rest, id: `own-${longHash(`${campaign?.id || ''}\n${plain(form.name)}`)}`, name: form.name.trim().slice(0, 80), custom: true, dmOnly: true, madeFor: campaign?.id || null, ...(like ? { basedOn: like.id } : {}),
    size: rest.size || 'Medium', type: rest.type || 'humanoid', ac: Number(form.ac), hp: Number(form.hp), hitDice: Number(form.hp) === like?.hp ? rest.hitDice : null, speed: form.speed.trim() || '30 ft.', cr, crText: crWords(cr), xp: CR_XP[cr] || 0,
    traits: [...(form.text.trim() ? [{ name: 'What it is', text: form.text.trim().slice(0, 1200) }] : []), ...list(rest.traits)],
    actions: [...(many ? [{ name: 'Multiattack', text: `The ${form.name.trim().toLowerCase()} makes ${many} attacks.` }] : []), ...attacks, ...kept] };
}
