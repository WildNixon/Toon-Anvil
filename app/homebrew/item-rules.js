/**
 * From the words of a magic item to rules the sheet can act on.
 *
 * It only suggests. The DM ticks what is right, and until then the item is
 * words. So a rule that would be wrong is worse than one that is missing: a
 * sentence with a condition ("against fey", "for 1 minute") never becomes
 * something that always counts. It becomes a box to tick, a switch, a button,
 * or stays words.
 */

import { ABILITY_NAMES, SKILLS } from '../core/rules2024.js';
import { itemProblems } from './effects.js';
import { plusUnder } from './parse-content.js';

const TYPE = 'acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder';
const AB = Object.fromEntries(Object.entries(ABILITY_NAMES).map(([k, v]) => [v.toLowerCase(), k]));
const ABILITY = Object.keys(AB).join('|');
const WORDS = { a: 1, an: 1, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, ten: 10 };
const count = (w) => Number(w) || WORDS[String(w).toLowerCase()] || 1;
const rx = (s, f = 'i') => new RegExp(s, f);
const DICE = '\\d*d\\d+(?:\\s*\\+\\s*\\d+)?';
const tidy = (dice) => dice.replace(/\s+/g, '').replace(/^d/, '1d');
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
/** "ice storm" -> "Ice Storm", "wall of stone" -> "Wall of Stone" */
const title = (s) => s.split(' ').map((w, i) => (i && /^(?:of|the|and|or|to|in|from|with)$/.test(w) ? w : cap(w))).join(' ');
const typesIn = (s) => [...new Set((s.toLowerCase().match(rx(`\\b(?:${TYPE})\\b`, 'g')) || []))];

/** While it only says that the thing is worn, held or attuned to, it is no condition. */
const ALWAYS = /\b(?:while|when|as long as|once)\s+(?:you(?:['\u2019]re| are)?\s+)?(?:(?:wearing|holding|wielding|carrying|attuned(?: to)?|wear|hold|wield|carry|bearing)\b(?: (?:and|or) (?:are )?(?:attuned to|holding|wearing|carrying))?(?:\s+(?:this|the|it|to|your|these|an?)\b)*(?:\s+[\w'\u2019-]+){0,4}?)(?=[,.;]|\s+(?:as well as|and)\b|\s+you\b|\s+your\b|$)|\b(?:you have on|worn on [\w ]+?)(?=[,.])/gi;
const IF = /\b(?:if|as long as|caused by|the first|when|whenever|while|until|unless|during|between|against|except|instead of|only|once|first|after|before|as an? (?:bonus )?action|for (?:up to |the next )?(?:\d+|an?|one) ?(?:minute|hour|day|round|turn)s?)\b/i;
export const isPlain = (s) => !IF.test(s.replace(/\(unless [^)]*\)/gi, '').replace(/\bas if\b/gi, '').replace(/\bwhile (?:you(?:'re| are) )?cursed\b/gi, '').replace(ALWAYS, ' '));

export const sentencesOf = (text) => String(text || '').replace(/\u2019/g, "'").split('\n').map((p) => p.trim()).filter(Boolean)
  .map((p) => (/ \| /.test(p) ? [p] : p.split(/(?<=[.!?]["\u201d)]?)\s+(?=["\u201c(]?[A-Z0-9])/)).map((s) => s.trim()).filter(Boolean));

/** "Geomancy." at the head of a paragraph names what follows. */
const HEAD = /^\**((?!.*\b(?:has|have|is|are|[Yy]ou|can)\b)[A-Z0-9][\w' -]{2,40})\.\**$/;

const ONCE = /\b(?:can(?:'|\/)?t|cannot|can not)\b[^.]*?\b(?:again|used again|another one)\b[^.]*?\b(?:until|for|before)\b([^.]*)|\bonce (?:per|a|each) (day|dawn)\b/i;
function backWhen(words) {
  if (/dawn|dusk|\bday\b(?!s)|24 hours|long rest(?!.*short)/i.test(words) && !/short/i.test(words)) return 'dawn';
  if (/short/i.test(words)) return 'short';
  return 'days';
}

/** The save it asks for: {ability, dc}, dc a number, a formula, or 'spell' for the hero's own. */
function saveIn(s, all) {
  const m = rx(`(?:DC (\\d+) )?\\b(${ABILITY})\\b(?: or (${ABILITY}))? (?:saving throw|save)\\b`).exec(s);
  if (!m) return null;
  const made = rx(`DC [^.]{0,60}?equal to 8 \\+ your proficiency bonus \\+ your (${ABILITY}) modifier`).exec(all);
  const spent = /\bDC [^.]{0,60}?equal to 8 \+ your proficiency bonus \+ the number of charges/i.test(all) && rx('\\bexpend (\\d+)').exec(all);
  const dc = m[1] ? Number(m[1]) : spent ? `8 + pb + ${spent[1]}` : made ? `8 + pb + ${AB[made[1].toLowerCase()]}` : Number(/\bDC (?:of )?(\d+)/i.exec(all)?.[1]) || 'spell';
  return { ability: AB[m[2].toLowerCase()], dc };
}

const minutesIn = (s) => {
  const m = /\bfor (?:up to |the next )?(\d+|an?|one) (minute|hour|day)s?\b/i.exec(s) || /\blasts? (?:for )?(?:up to )?(\d+|an?|one) (minute|hour|day)s?\b/i.exec(s);
  return m ? count(m[1]) * { minute: 1, hour: 60, day: 1440 }[m[2].toLowerCase()] : null;
};

/* ------------------------------------------------------------------ */
/* what simply counts                                                  */
/* ------------------------------------------------------------------ */

const SOMEBODY = "allies|ally|enemies|enemy|foes?|creatures?|targets?|undead|fiends?|companions?|mount|steed|familiar";
/**
 * Is what stands at `at` said of somebody else, or of the thing itself? "Allies
 * near you gain a +1 bonus" is not the wearer's, nor is "the chain has AC 20,
 * 30 hit points, and immunity to poison damage".
 */
function notTheirs(s, at) {
  // "The wearer has" says "you have".
  const head = s.slice(0, at).replace(/\b(?:the|any) (?:wearer|wielder|bearer|user|owner|holder)(?: of (?:this|the) [a-z]+)?\b|\b(?:a|any|the) creature (?:wearing|holding|wielding|attuned to) (?:this|the) [a-z]+\b/gi, 'you');
  if (/\bignor\w*\b[^.]*$|\bAC \d+\b[^.]*\b(?:hit points|HP)\b[^.]*$|\b(?:the|this) [a-z]+ (?:itself )?(?:has|is) (?:\w+ )?$/i.test(head)) return true;
  const you = [...head.matchAll(/(?<!\b(?:of|to|from|near|with|by|against|than|around|other than) )\byou\b(?! (?:choose|can see))/gi)].at(-1)?.index ?? -1;
  const who = [...head.matchAll(rx(`(?<!\\b(?:be|as|are|considered) )\\b(?:${SOMEBODY})\\b(?! types?\\b| (?:that|who) (?:eat|drink|swallow|consume|wear|hold|wield)s?\\b| (?:wearing|holding|wielding|attuned)\\b)(?:(?!(?<!\\b(?:of|to|from|near|with|by|than|around)) you (?:gain|have|are)\\b)[^.;])*?\\b(?:gains?|has|have|is|are|becomes?|suffers?)\\b`, 'gi'))].filter((x) => {
    // "You can speak with undead and have resistance": they are only spoken of, and the having is yours.
    const pre = head.slice(0, x.index);
    return !(/\band (?:gains?|has|have|is|are|becomes?|suffers?)$|\b(?:that|who) are$/i.test(x[0]) && /\b(?:you|can)\b[^,]*$/i.test(pre)
      && !/\blet\b[^,]*$|\byou and [\w ]{0,40}$/i.test(pre) && /\band (?:\w+ )?(?:gain|have|are) (?:an? )?$/i.test(head));
  }).at(-1);
  return Boolean(who) && who.index + who[0].length > you && !/\byou and [\w ]{0,40}$/i.test(head.slice(0, who.index));
}

/** Rules in one sentence that count as long as it is worn, as if it had no condition. */
/** A bonus of these arrows is not one of every attack. */
const AMMO = /\b(?:arrows?|bolts?|bullets?|needles?|ammunition)\b/i;
const TOOLS = [['Vehicles (Water)', /\bwater vehicles?\b/i], ['Vehicles (Land)', /\bland vehicles?\b/i], ["Navigator's Tools", /\bnavigator's tools\b/i], ["Thieves' Tools", /\bthieves' tools\b/i],
  ...['Bagpipes', 'Drum', 'Dulcimer', 'Flute', 'Harp', 'Horn', 'Lute', 'Lyre', 'Shawm', 'Viol'].map((n) => [n, new RegExp(`\\bproficient with (?:this|the) ${n}\\b`, 'i')])];

function standing(s, { weapon, armour }) {
  const out = [];
  const add = (e) => out.push(e);
  let m;
  const mine = (re) => [...s.matchAll(rx(re, 'gi'))].find((x) => !notTheirs(s, x.index));
  const plus = /([+-]\d+) (?:magical )?(?:bonus|penalty) to ([^.;]*)/gi;
  while ((m = plus.exec(s))) {
    if (notTheirs(s, m.index)) continue;
    const value = Number(m[1]);
    const to = m[2].toLowerCase();
    if (/\b(?:ac|armou?r class)\b/.test(to) && !armour) add({ type: 'ac_bonus', value });
    // Of this bonus, and not of the clause after it.
    const own = to.split(/,? including\b|,? and (?:you )?(?:have|gain|are|can)\b/)[0];
    if (/\bsaving throws?\b(?! dcs?\b)|\bsaves\b/.test(own) && !/\bdeath sav|\bconcentration\b/.test(own)) {
      const only = [...own.matchAll(rx(`\\b(${ABILITY})\\b`, 'g'))].map((x) => AB[x[1]]);
      add({ type: 'save_bonus', value, ...(only.length ? { abilities: only } : {}) });
    }
    const skills = Object.keys(SKILLS).filter((k) => rx(`\\b${k}\\b`).test(to));
    if (skills.length && /checks?/.test(to) && !/\b(?:it|they|the creature) makes?\b/.test(to)) add({ type: 'skill_bonus', value, skills });
    else if (/\bability checks\b/.test(to)) add({ type: 'check_bonus', value });
    if (/\binitiative\b/.test(to)) add({ type: 'initiative_bonus', value });
    if (/\bspell attack(?:s| rolls?| bonus| and damage rolls?)?\b/.test(to)) add({ type: 'spell_attack', value });
    if (/\bspell save dcs?\b|\b(?:save|saving throw) dcs? of (?:your|the)\b/.test(to)) add({ type: 'spell_dc', value });
    const fists = /\bunarmed\b/.test(own) && !/(?<!natural )\bweapons?\b/.test(own) ? { attacks: 'unarmed' } : {};
    if (/\battack (?:rolls )?and damage rolls\b/.test(to) && !weapon && !/\bspells?\b|\bcantrips?\b/.test(to) && !AMMO.test(to)) add({ type: 'attack_bonus', value, ...fists }, add({ type: 'damage_bonus', value, ...fists }));
    else if (/\bdamage rolls\b/.test(to) && !/attack/.test(to) && !weapon && !/\bspells?\b|\bcantrips?\b/.test(to) && !AMMO.test(to)) add({ type: 'damage_bonus', value, ...fists });
  }
  // "Your spell save DC and spell attack bonus each increase by 2"
  if ((m = /\byour spell (save dcs?|attack (?:bonus|rolls?))(?: and (?:your )?spell (?:save dcs?|attack (?:bonus|rolls?)))?(?: each| both)? (?:increases?|(?:is|are) increased) by (\d)\b/i.exec(s)) && !notTheirs(s, m.index)) {
    if (/save dc/i.test(m[0])) add({ type: 'spell_dc', value: Number(m[2]) });
    if (/attack/i.test(m[0])) add({ type: 'spell_attack', value: Number(m[2]) });
  }
  if ((m = mine(`\\bresistan(?:ce|t) to ((?:(?:${TYPE})\\b[, ]*(?:and |or )?)+)`))) add({ type: 'resistance', types: typesIn(m[1]) });
  if ((m = mine(`\\bimmun(?:e|ity) to (?:the )?((?:(?:${TYPE})\\b[, ]*(?:and |or )?)+)damage`))) add({ type: 'immunity', types: typesIn(m[1]) });
  if ((m = mine(`\\bvulnerab(?:le|ility) to ((?:(?:${TYPE})\\b[, ]*(?:and |or )?)+)`))) add({ type: 'vulnerability', types: typesIn(m[1]) });
  if ((m = /\byou (?:can't|cannot) be ((?:(?:blinded|charmed|deafened|frightened|paralyzed|petrified|poisoned|stunned)[, ]*(?:and |or )?)+)|\bimmun(?:e|ity) to (?:being |the )?((?:(?:blinded|charmed|deafened|frightened|paralyzed|petrified|poisoned|stunned)[, ]*(?:and |or )?)+)/i.exec(s)) && (m[1] || !notTheirs(s, m.index))) {
    add({ type: 'condition_immunity', conditions: (m[1] || m[2]).toLowerCase().match(/blinded|charmed|deafened|frightened|paralyzed|petrified|poisoned|stunned/g).map(cap) });
  }
  const WAYS = { flying: 'fly', fly: 'fly', climbing: 'climb', climb: 'climb', swimming: 'swim', swim: 'swim', burrowing: 'burrow', burrow: 'burrow', walking: 'walk' };
  for (const x of s.matchAll(/\b(?:you (?:also |magically |then )*(?:gain|have)|gives? you|grants? you)\b[^.]*?\b(flying|fly|climbing|climb|swimming|swim|burrowing|burrow|walking) speed (?:of (\d+) feet|equal to your)/gi)) {
    add({ type: 'speed_grant', mode: WAYS[x[1].toLowerCase()], value: Number(x[2]) || 'equal' });
  }
  if ((m = /\bspeed (?:is )?(increases?|increased|reduced|decreases?|decreased) by (\d+) feet/i.exec(s)) && /\byour\b/i.test(s)) add({ type: 'speed_bonus', value: /^inc/i.test(m[1]) ? Number(m[2]) : -m[2] });
  if ((m = /\bincreases? your (?:movement |walking )?speed by (\d+) feet/i.exec(s))) add({ type: 'speed_bonus', value: Number(m[1]) });
  if ((m = rx(`\\byour (${ABILITY})(?: score)? (?:is|becomes) (\\d+)\\b`).exec(s))) add({ type: 'ability_set', ability: AB[m[1].toLowerCase()], value: Number(m[2]) });
  if ((m = rx(`\\byour (${ABILITY})(?: score)? (?:is )?(increase[sd]?|reduced|decrease[sd]?) by (\\d+)(?:[^.]*?\\b(?:maximum|minimum|up to|max|min)(?: of)? (\\d+))?`).exec(s))) {
    add({ type: 'ability_change', ability: AB[m[1].toLowerCase()], value: /^inc/i.test(m[2]) ? Number(m[3]) : -m[3], ...(m[4] ? { limit: Number(m[4]) } : {}) });
  }
  if ((m = /\bhit point maximum (?:increases|is increased) by (\d+)((?: for (?:each|every) (?:character )?level\b| per level\b| times your (?:character )?level\b)?)( for (?:each|every)\b)?/i.exec(s)) && !m[3] && !notTheirs(s, m.index)) {
    add({ type: 'hp_max', value: m[2] ? (Number(m[1]) === 1 ? 'level' : `${m[1]} * level`) : Number(m[1]) });
  }
  if ((m = /\b(?:gain|have) proficiency (?:in|with) (?:the )?([^.]*)/i.exec(s))) {
    const values = Object.keys(SKILLS).filter((k) => rx(`\\b${k}\\b`).test(m[1])).map(title);
    if (values.length) add({ type: 'proficiency', kind: 'skill', values });
  }
  if (/\bproficien(?:t|cy) (?:in|with)\b/i.test(s) && !/^if\b/i.test(s)) {
    const values = TOOLS.filter(([, r]) => r.test(s)).map(([name]) => name);
    if (values.length) add({ type: 'proficiency', kind: 'tool', values });
  }
  // "A bonus to your AC equal to your Wisdom modifier (max 2)": at least nought, as a bonus is.
  if ((m = rx(`\\bbonus to your (?:AC|armou?r class) equal to your (${ABILITY}) modifier(?: \\(max(?:imum)?(?: of)? (\\d)\\))?`).exec(s))) {
    add({ type: 'ac_bonus', value: m[2] ? `min(${m[2]}, max(0, ${AB[m[1].toLowerCase()]}))` : `max(0, ${AB[m[1].toLowerCase()]})` });
  }
  for (const x of s.matchAll(/(?<!\b(?:from|of|to|than|near|against) )\b(?:you (?:also |then )?(?:have|gain)|giving you|a creature that (?:eats|drinks)[\w ]* gains) (advantage|disadvantage) on ((?:any |all )?[^.;]*?\b(?:checks?|saving throws?|saves?|rolls?|initiative)\b[^.;]*)/gi)) {
    add({ type: 'advantage_rule', mode: x[1].toLowerCase(), on: cap(x[2].replace(/^(?:any|all) /i, '').replace(/,? (?:and|as well as) (?:an? )?[+-]\d.*$/, '').replace(/\bcheck you make$/, 'checks').trim()).slice(0, 118) });
  }
  if ((m = rx(`\\bunarmed (?:attacks|strikes)\\b[^.]*?\\bdeals? (${DICE}) (${TYPE}) damage(?: in place| instead)`).exec(s))) add({ type: 'unarmed_strike', die: tidy(m[1]), types: [m[2]], magical: /magical/i.test(s) });
  if ((m = rx(`\\bincreases? your unarmed (?:strike )?damage to (${DICE})`).exec(s))) add({ type: 'unarmed_strike', die: tidy(m[1]) });
  return out;
}

const unlessIn = (s) => (/\bif you (?:are|'re) (?:wearing|using) no armor and (?:using |wielding )?no shield|\bnot wearing armor or (?:wielding|using) a shield/i.test(s) ? 'armor or shield'
  : /\bif you (?:are|'re) (?:wearing no|not wearing(?: any)?) armor\b|\bwhile unarmou?red\b/i.test(s) ? 'armor' : null);

/* ------------------------------------------------------------------ */
/* all of it                                                           */
/* ------------------------------------------------------------------ */

/** Short words for when extra dice count, from the sentence that gives them. */
function whenIn(s) {
  const dragon = /^(?:in addition, )?(?:when(?:ever)?|if) you hit (an? (?!(?:creature|target|enemy|foe|opponent|object)\b)[^,]*?)(?: (?:with|using) (?:it|this|the|an?)\b[^,]*)?, (?:the|that|it|you|this)\b/i.exec(s)?.[1];
  if (dragon) return `against ${dragon.toLowerCase()}`;
  const size = /\bfor each ((?!charge|expended)[^.(]*)/i.exec(s)?.[1];
  if (size) return `once for each ${size.trim()}`.slice(0, 90);
  const each = /\bfor each charge\b/i.test(s) ? 'for each charge' : '';
  const said = s.replace(/^(?:when|whenever|if) you hit (?:a |any )?(?:creature|target)(?: with (?:this|the|a|an) [\w ]+)?,?\s*(?=you\b)/i, '');
  // "Creatures made of stone that are hit by it", "to any construct hit by it": whom it is for.
  const whom = /^(?:any |an? )?((?:creatures?|targets?|objects?)\b[^,]*?) (?:that (?:are|is) )?hit (?:by|with)\b/i.exec(s)?.[1] || /\bto any ([^,.]*?) hit by (?:it|this|the)\b/i.exec(s)?.[1];
  if (whom && !/^(?:creatures?|targets?|objects?)(?: (?:or|and) (?:creatures?|targets?|objects?))?$/i.test(whom)) return `against ${/^(?:creature|target|object)/i.test(whom) ? '' : 'any '}${whom.toLowerCase()}`.slice(0, 90);
  const both = /^(?:in addition, )?if you hit (the same target with [^,]*)/i.exec(s)?.[1];
  if (both) return `on hitting ${both}`.slice(0, 90);
  const m = /\b(?:if|as long as|when|whenever|while|against|the (?:first|next) (?:\w+ )?(?:time|target|creature)|once|after)\b[^,.;:]*/i.exec(said.replace(rx(`^.*?\\btargets? hit by\\b[^,]*?\\btake`), ''));
  const words = m && !/^(?:when|whenever|if) you (?:hit|make|channel)\b[^,]*$/i.test(m[0]) ? m[0].toLowerCase().replace(/ takes? an? (?:extra|additional) .*$/, '').replace(/\bon your turn with this weapon with\b/, 'a turn with') : '';
  if (/^when you do$/.test(words)) return each;
  return [words.replace(/^(?:when|if|whenever) (?:you hit )/, 'on hitting '), each].filter(Boolean).join(', ').slice(0, 90);
}

/**
 * What an item's words could be as rules.
 * @returns {{ rules: {effect, evidence, sure, note?}[], words: string[] }}
 *   `sure` false for one the DM should read twice; `words` are the sentences
 *   that say something for the game and became no rule.
 */
export function suggestForItem(record) {
  const kind = String(record?.kind || '');
  const at = { kind, weapon: /^weapon\b/i.test(kind) || (/^staff\b/i.test(kind) && /\bmagic quarterstaff\b/i.test(record.text || '')) || /\bfunctions as a magic [a-z]+ that grants\b/i.test(record.text || ''), armour: /^armou?r\b/i.test(kind) };
  const plain = read(record?.text, at, record, false);
  const curse = record?.curse ? read(record.curse, at, record, true) : { rules: [], words: [] };
  return { rules: [...plain.rules, ...curse.rules], words: [...plain.words, ...curse.words] };
}

function read(text, at, record, cursed) {
  const { kind } = at;
  const rules = [];
  const words = [];
  const known = new Set();
  const all = String(text || '').replace(/\u2019/g, "'");
  const add = (effect, evidence, { sure = true, note } = {}) => {
    const e = cursed ? { ...effect, curse: true } : effect;
    const key = JSON.stringify(e);
    if (known.has(key) || itemProblems(e).length) return null;
    known.add(key);
    rules.push({ effect: e, evidence, sure, ...(note ? { note } : {}) });
    return e;
  };

  const covered = new Set();          // said already, by the rule before it
  let priced = [];                    // spells whose price stands in a table

  /* ---- what there is to spend ---- */
  let pool = null;
  const holds = /\b(?:has|have|holds?|contains?|total of|hold up to) (?:a total of |up to )?(\d+) (?:magical )?(charges?|uses?)\b/i.exec(all);
  if (holds) {
    const back = /\b(?:regains?|recharges?|recovers?)\b ((?:all|\d*d\d+(?:\s*\+\s*\d+)?|\d+))?[^.]*?\b(?:charges|uses|them|all|expended)\b[^.]*/i.exec(all);
    const daily = !back && /\bwhich (?:it|they) regains?\b([^.]*)/i.exec(all);
    const dice = back?.[1] && /d/i.test(back[1]) ? tidy(back[1]) : null;
    const flat = back?.[1] && /^\d+$/.test(back[1]) ? Number(back[1]) : null;
    pool = add({ type: 'resource', name: /use/i.test(holds[2]) ? 'Uses' : 'Charges', max: Number(holds[1]), recharge: back || daily ? backWhen((back || daily)[0]) : 'days',
      ...(dice ? { regain: dice } : flat && flat < holds[1] ? { regain: `${flat}d1` } : {}) }, back && back.index > holds.index + 200 ? `${holds[0]} ... ${back[0]}` : sentenceAt(all, holds.index),
    { note: back || daily ? null : 'The words do not say when they come back, so they are put back by hand' });
  }
  /** "Can't be used again until dawn": a pool of one, under a name nothing here has yet. */
  const oneUse = (name, once) => {
    const has = (n) => rules.some((r) => r.effect.type === 'resource' && r.effect.name === n);
    let called = name;
    for (let n = 2; has(called); n += 1) called = `${name} ${n}`;
    covered.add(once.input);
    return add({ type: 'resource', name: called, max: 1, recharge: backWhen(once[1] || once[2] || '') }, once.input);
  };
  const price = (s) => {
    if (!pool) return null;
    if (/\bexpend (?:the|its) (?:(?!last\b)[\w'-]+ ){0,2}charge\b/i.test(s)) return { resource: pool.name, amount: 1 };
    // "Using 1 use takes a minute" and "expend 1 or more": the least it takes.
    const m = /\b(?:expend(?:ing)?|spend(?:ing)?|us(?:e|ing))\b (?:up to |any number |another )?(a|an|one|two|three|\d+|)(?:, \d+)*(?:,? or \d+| to \d+)?(?: or more)? ?(?:of (?:the |its |your )?(?:[\w'-]+ ){0,3}?)?(?:additional |second )?(?:charges?|uses?)\b/i.exec(s);
    return m ? { resource: pool.name, amount: /up to|any number/i.test(m[0]) ? 1 : count(m[1] || 1) } : null;
  };
  if (pool) {
    priced = pricesIn(all);
    const dc = Number(/\bsave DC (\d+)/i.exec(all)?.[1]) || null;
    for (const c of priced) {
      const cost = { resource: pool.name, amount: c.amount };
      add({ type: 'action_option', name: `Cast ${title(c.name)}`, action: 'action', cost, save: null,
        text: `${title(c.name)}${[c.level && `at level ${c.level}`, dc ? `save DC ${dc}` : /\byour spell save DC\b/i.test(all) && 'your spell save DC'].filter(Boolean).map((x) => `, ${x}`).join('')}.`, ...lastOf(all, cost) }, c.said);
    }
  }
  /** What a failed save does: "or be blinded", "or catch fire", or the sentence after it. */
  const failing = (words) => {
    const m = /\bor (?=(?:be|take|have|fall|suffer|its)\b)|\b(?=on a fail)/i.exec(words) || /\b(?:saving throw|save)\b[^.]*?,? or (?=[a-z])/i.exec(words);
    return cap(m ? words.slice(m.index + m[0].length) : words);
  };

  const parts = sentencesOf(text);
  const table = eatenTable(parts, record, at);
  for (const x of table) add(x.effect, x.evidence, { sure: false, note: 'One row of the table. Give the hero the ones that were rolled' });
  for (const [at4, paragraph] of parts.entries()) {
    const first = HEAD.exec(paragraph[0])?.[1];
    const heading = first && !/^curse/i.test(first) ? first : null;
    let last = null;                 // the button this paragraph has made
    let i = heading || /^\**curse/i.test(paragraph[0]) ? 1 : 0;
    const start = i;
    for (; i < paragraph.length; i += 1) {
      let s = paragraph[i];
      if (covered.has(s) || table.some((x) => x.evidence === s || x.by === s)) continue;
      // Another table: its rows hold for one roll or one choice, so they stay words.
      if (/ \| /.test(s)) { if (GAME.test(s)) words.push(s); continue; }
      // "You can expend a charge. It deals an extra 1d4 for each": one thing in two sentences.
      if (at.weapon && price(s) && !/\bextra\b/.test(s) && !saveIn(s, all) && /\bextra \d*d\d/.test(paragraph[i + 1] || '')) { covered.add(paragraph[i + 1]); s = `${s} ${paragraph[i + 1]}`; }
      // A table that came without its lines: each cell stands alone, and the rows are read already.
      if (priced.length && (/\bfollowing table\b|^The table indicates\b/i.test(s) || priced.some((c) => c.said === s))) continue;
      const rest = paragraph.slice(i).join(' ');
      const before = rules.length;
      const name = (what) => heading || what || cap(String(record.name || 'Use it'));
      if (pool && sentenceAt(all, all.indexOf(holds[0])).includes(s) && !/\byou can\b/i.test(s)) continue;

      /* spells out of it */
      const cast = spellsIn(s, pool);
      // "No more than 3 charges ... by 1 for each additional charge": a button for each price.
      const most = pool && cast.length === 1 && Number(/\bexpend (?:up to|no more than) ([2-5]) charges to cast\b/i.exec(s)?.[1]);
      const lowest = most && /\bFor 1 charge, you cast (?:the level (\d)|the (\d)(?:st|nd|rd|th)[- ]level) version\b[^.]*\.[^.]*\bby (?:1|one) for each additional charge\b/i.exec(rest);
      if (lowest) {
        const dc = Number(/\bDC (?:of )?(\d+)/i.exec(all)?.[1]) || null;
        for (let n = 1; n <= most; n += 1) {
          const cost = { resource: pool.name, amount: n };
          const level = Number(lowest[1] || lowest[2]) + n - 1;
          add({ type: 'action_option', name: `Cast ${title(cast[0].name)} (level ${level})`, action: 'action', cost, save: null,
            text: `${title(cast[0].name)}, at level ${level}${dc ? `, save DC ${dc}` : ''}.`, ...lastOf(all, cost) }, s);
        }
        for (const x of paragraph.slice(i + 1)) if (/^For 1 charge\b|\bfor each additional charge\b/i.test(x)) covered.add(x);
        continue;
      }
      // "Expend 1 or more charges to cast it" has its price in other words.
      if (cast.length && cast.every((c) => !c.cost && !c.free) && price(s)) for (const c of cast) c.cost = price(s);
      const next = parts[at4 + 1] || [];
      const once = paragraph.slice(i, i + 6).map((x) => ONCE.exec(x)).find(Boolean)
        // "Once this property has been used" may stand in a paragraph of its own.
        || (next.some((x) => PRESS.test(x) || /\bcast\b|\bDC \d|\bhit(?:s|ting)?\b/i.test(x)) ? null : next.map((x) => /\bthis (?:property|effect|feature)\b|^Once the [\w' -]+? has been\b/i.test(x) && ONCE.exec(x)).find(Boolean));
      if (cast.length) {
        const dc = Number(/\bDC (?:of )?(\d+)/i.exec(all)?.[1]) || null;
        const as = /\bas an? (bonus action|reaction)|\bus(?:e|ing) an? (bonus action|reaction)|\b(reaction|bonus action) to cast\b/i.exec(s);
        const action = /reaction/i.test(as?.[0] || '') ? 'reaction' : /bonus/i.test(as?.[0] || '') ? 'bonus' : 'action';
        const back = cast.every((c) => !c.cost) && once;
        // "It can't be used to cast that spell again" is one use of each; otherwise one for them all.
        const shared = back && cast.filter((c) => !c.free).length > 1 && !/\bthat spell\b|\bthe same spell\b|\beach spell\b/i.test(once.input) ? oneUse(name(null), once) : null;
        for (const c of cast) {
          const uses = shared && !c.free ? shared : back && !c.free ? oneUse(title(c.name), once) : null;
          const extra = [heading && /^[^a-z]*[A-Z][\w' -]* \(\d+ charges?\)/.test(s) && `with ${heading}`, c.level && `at level ${c.level}`, dc && `save DC ${dc}`].filter(Boolean).join(', ');
          add({ type: 'action_option', name: `Cast ${title(c.name)}`, action, cost: c.cost || (uses ? { resource: uses.name, amount: 1 } : null), save: null,
            text: `${title(c.name)}${extra ? `, ${extra}` : ''}.${paragraph.slice(i).filter((x) => x !== s && /last charge/i.test(x)).join(' ')}`, ...lastOf(all, c.cost) }, s, { sure: !/\bfollowing spells\b/i.test(s) || Boolean(c.cost) });
        }
        continue;
      }

      if (/\bone of the following spells\b/i.test(s)) continue;      // the list comes after it

      /* what follows a hit */
      const hit = at.weapon && /\bhit(?:s|ting)?\b|\broll(?:s)? (?:of |an? )?(?:19|20|natural 20)\b|\bcritical hit\b/i.test(s) || /\bunarmed (?:strike|attack)/i.test(s);
      const dieRule = rx(`\\b(?:extra|additional) (${DICE}) (?:(${TYPE})(?: or \\d*d\\d+ (${TYPE}))?|necrotic|(?:(?:${TYPE}),? (?:or )?){2,})? ?damage(?: of the ([^.]*types?[^.]*))?|\\btakes? both (fire) and (cold)`).exec(s);
      const extra = dieRule || rx(`\\bdeals? (${DICE}) (${TYPE}) damage to the target in addition`).exec(s);
      const cost = price(s);
      const twenty = /\b(?:roll(?:s|ed)? (?:of )?an? (?:natural )?20 (?:on|for)|on a (?:natural )?20\b|(?:score|land) a critical hit|roll of 20)\b/i.exec(s) && !/\b(?<!DC )19\b/.test(s);
      const save = saveIn(s, all);
      if (extra?.[1] && !/\bon a failed save\b/i.test(s) && (at.weapon || /unarmed|\bfist/i.test(s) || /\bweapon attacks?\b/i.test(s))) {
        if (!extra[2] && extra[4] && /correspond/i.test(s)) {
          // One of each type a day, as runes on a handle.
          const types = typesIn(paragraph.find((x) => /damage types?:/i.test(x)) || '');
          for (const t of types) {
            const one = add({ type: 'resource', name: cap(t), max: 1, recharge: 'dawn' }, s);
            if (one) add({ type: 'damage_rider', trigger: 'on_hit', dice: tidy(extra[1]), damageType: t, cost: { resource: one.name, amount: 1 } }, s);
          }
          continue;
        }
        const dice = { type: 'damage_rider', trigger: /unarmed|\bfist/i.test(rest) && !at.weapon ? 'unarmed_hit' : 'on_hit', dice: tidy(extra[1]), damageType: extra[2] || null };
        if (dice.trigger === 'unarmed_hit') dice.attacks = 'unarmed';
        const more = rx(`,? or (\\d*d\\d+)(?: (?:${TYPE}))? if ([^.]*)`).exec(s);
        const two = extra[3];
        let when = more ? '' : last?.type === 'action_option' && last.action === 'reaction' && /^if you hit, the attack\b/i.test(s) ? `with the attack ${last.name} gives` : whenIn(s);
        if (save) when = `on a failed ${ABILITY_NAMES[save.ability]} save, DC ${save.dc}`;
        else if (/\bbecomes? shrouded|\bthird charge\b/i.test(s) || (/\b(?:that|the) creature\b/i.test(s) && /^if\b/i.test(s))) when = whenIn(s);
        if (/\branged attack\b/i.test(s) && !/ranged/.test(when)) when = [when, 'with a ranged attack'].filter(Boolean).join(', ');
        const upTo = Number(/\bup to (\d+) charges\b/i.exec(s)?.[1]) || null;
        if (cost && /for each charge/i.test(s)) when = `for each charge${upTo ? `, up to ${upTo}` : ''}`;
        last = add({ ...dice, ...(when ? { when } : {}), ...(cost ? { cost } : {}), ...(/^the first time\b/i.test(when) || /once (?:per|a|each) turn|\bthe first (?:\w+ )?(?:time|target|creature)\b[^.]*\bturns?\b/i.test(s) ? { oncePerTurn: true } : {}) }, s,
          !dice.damageType ? { sure: false, note: 'The words do not name the type. Choose it' }
            : cost && /for each charge/i.test(s) ? { sure: false, note: 'The box spends one charge. For more, roll the rest by hand and take them off the pool' } : {});
        if (two) add({ ...dice, dice: tidy(/ or (\d*d\d+)/i.exec(s)[1]), damageType: two, ...(when ? { when } : {}) }, s);
        if (more) add({ ...dice, dice: moreThan(more[1], extra[1]), when: `more if ${more[2]}`.slice(0, 90) }, s, { note: 'Ticked, this comes on top of the usual extra dice' });
        if (save && !cost) add({ type: 'hit_save', ...save, text: failing(rest) }, s, { sure: false });
        continue;
      }
      const grows = at.weapon && last && last.type === 'damage_rider' && rx(`\\bextra damage (?:increases to|becomes) (\\d*d\\d+) (?:when|if|against) ([^,.]*)`).exec(s);
      if (grows) {
        const whom = /\b(?:attack|hit|target is) (an? [^,.]*)$/i.exec(grows[2])?.[1];
        add({ ...last, dice: moreThan(grows[1], last.dice), when: `more if ${whom ? `the target is ${whom}` : grows[2]}`.slice(0, 90) }, s, { note: 'Ticked, this comes on top of the usual extra dice' });
        continue;
      }
      if (at.weapon) {
        let m = rx(`\\bdeals? (?:only )?(${TYPE}) damage instead of (?:its normal |the normal |the usual |the weapon's normal )?(?:${TYPE}|damage)`).exec(s);
        if (m && isPlain(s.replace(/\binstead of\b/, '').replace(/^(?:when|once) fired,/i, ''))) add({ type: 'weapon_change', damageType: m[1].toLowerCase() }, s);
        m = rx(`\\bdeals? (${DICE}) (?:(${TYPE}) )?damage instead of`).exec(s);
        // "This greatsword deals", on a lance that folds into one, is not about the lance.
        const other = /\bthis ([a-z]+) deals?\b/i.exec(s)?.[1];
        if (m && (!other || /weapon/i.test(other) || rx(`\\b${other}\\b`).test(kind))) add({ type: 'weapon_change', dice: tidy(m[1]), ...(m[2] ? { damageType: m[2].toLowerCase() } : {}) }, s);
        const under = plusUnder(s);
        if (under) {
          const key = `${record.id || 'item'}-plus`;
          add({ type: 'toggle', name: `${record.name}: +${under.value} ${under.when}`.slice(0, 118), key, options: [{ key: 'no', label: 'No' }, { key: 'yes', label: 'Yes' }], default: 'no' }, s, { note: 'The app cannot see this for itself, so it is a switch' });
          for (const type of ['attack_bonus', 'damage_bonus']) add({ type, value: under.value, requiresToggle: `${key}:yes` }, s);
        }
        m = /\bhas the ((?:(?:two-handed|heavy|reach|light|finesse|thrown|versatile|loading|returning)\b(?: \(range [\d/]+\))?[, ]*(?:and )?)+)propert(?:y|ies)/i.exec(s);
        if (m) add({ type: 'weapon_change', properties: m[1].split(/,| and /).map((x) => x.replace(/^and /, '').trim()).filter(Boolean).map(cap).join(', ') }, s);
        m = rx(`\\bcan use (?:their|your) (${ABILITY}) modifier for[^.]*\\battack and damage rolls`).exec(s);
        const skilled = /\b(?:are|you're|you are)(?: nevertheless)? proficient with (?:the|this|it)\b/i.test(s);
        const strings = skilled && !m && TOOLS.some(([, r]) => r.test(s));
        if ((m || skilled) && !strings) {
          const who = /\b(druids?|clerics?|bards?|monks?|rogues?|wizards?|warlocks?|sorcerers?|paladins?|rangers?|fighters?|barbarians?)\b/i.exec(s)?.[1];
          add({ type: 'weapon_change', ...(m ? { ability: AB[m[1].toLowerCase()] } : {}), ...(skilled ? { proficient: true } : {}) }, s,
            who ? { sure: false, note: `Only for a ${who.toLowerCase().replace(/s$/, '')}. The sheet does not check that, so take it only for one` } : {});
        }
        m = /\b(?:score a critical hit|critical hit)s? on a (?:roll of )?(1[5-9])\b/i.exec(s);
        if (m && !/\bagainst\b/i.test(s)) add({ type: 'crit_range', range: Number(m[1]) }, s);
        m = /\bbonus to attack and damage rolls [^.]*?\bequal to the number of charges\b/i.exec(s);
        const most = Number(/\bmaximum of (\d) charges\b/i.exec(all)?.[1]);
        if (m && most) {
          const options = Array.from({ length: Math.min(3, most) + 1 }, (_, n) => ({ key: `c${n}`, label: String(n) }));
          add({ type: 'toggle', name: `${record.name}: charges`, key: `${record.id || 'item'}-charges`, options, default: 'c0' }, s);
          for (let n = 1; n < options.length; n += 1) for (const t of ['attack_bonus', 'damage_bonus']) add({ type: t, value: n, requiresToggle: `${record.id || 'item'}-charges:c${n}` }, s);
        }
      }
      if (hit && (twenty || /\bwhen(?:ever)? you hit\b|\bafter hitting\b|\bhits a creature\b/i.test(s)) && (save || (twenty && !extra)) && !/\bcritical hit\b[^.]*doesn't/i.test(s)) {
        const next = [s, ...followers(paragraph, i)].join(' ');
        const whom = /\bagainst (an? [^,]*? creature)\b/i.exec(s)?.[1];
        const then = save ? `${whom ? `${cap(whom)}: ` : ''}${failing(next)}` : next;
        if (cost) {
          last = add({ type: 'action_option', name: name(null), action: 'free', cost, save, text: next }, s);
        } else if (twenty) add({ type: 'hit_save', nat: 20, ...(save || {}), text: then }, s);
        else if (once) {
          const uses = oneUse(name(null), once);
          last = add({ type: 'action_option', name: name(null), action: 'free', cost: uses ? { resource: uses.name, amount: 1 } : null, save, text: next }, s);
        } else add({ type: 'hit_save', ...save, text: then }, s, { sure: false });
        if (rules.length > before) { for (const x of followers(paragraph, i)) covered.add(x); continue; }
      }

      /* what simply counts, and what counts only at night */
      const steady = standing(s, at);
      const unless = unlessIn(s);
      const night = /\bbetween dusk and dawn\b|\bat night\b|\bduring the night\b/i.test(s);
      if (steady.length && (unless || isPlain(s) || (steady.every((e) => e.type === 'proficiency') && !/^(?:if|when)\b/i.test(s)))) {
        for (const e of steady) {
          if (!unless) add(e, s);
          else if (['ac_bonus', 'speed_bonus', 'save_bonus'].includes(e.type)) add({ ...e, unless }, s);
          else add(e, s, { sure: false, note: 'It counts with armour on too: the sheet does not check that for this one' });
        }
      } else if (steady.length && night) {
        const key = `${record.id || 'item'}-night`;
        add({ type: 'toggle', name: 'Night', key, options: [{ key: 'day', label: 'Day' }, { key: 'night', label: 'Night' }], default: 'day' }, s, { note: 'The app does not know the hour, so this is a switch' });
        for (const e of [...steady, ...(at.armour ? standing(s, { ...at, armour: false }) : [])]) add({ ...e, requiresToggle: `${key}:night` }, s);
      } else if (at.armour && night && /\+(\d) bonus to (?:your )?AC/i.test(s)) {
        const key = `${record.id || 'item'}-night`;
        add({ type: 'toggle', name: 'Night', key, options: [{ key: 'day', label: 'Day' }, { key: 'night', label: 'Night' }], default: 'day' }, s, { note: 'The app does not know the hour, so this is a switch' });
        add({ type: 'ac_bonus', value: Number(/\+(\d) bonus to (?:your )?AC/i.exec(s)[1]), requiresToggle: `${key}:night` }, s);
      } else if (steady.length && !minutesIn(s)) {
        // Advantage with a condition is a reminder on the sheet, and says the condition.
        for (const e of steady.filter((x) => x.type === 'advantage_rule')) {
          const cond = /^(?:while|when|if)\b[^,]*/i.exec(s)?.[0];
          add(cond && !isPlain(s) ? { ...e, on: `${e.on} ${cond.toLowerCase()}`.slice(0, 118) } : e, s);
        }
      }
      if (at.armour && /\+1 bonus to your armor class instead of a shield's normal bonus/i.test(s)) add({ type: 'ac_bonus', value: -1 }, s, { note: 'A shield gives 2 of itself, so this takes one off' });
      if (/\bproficient with all musical instruments\b/i.test(s)) {
        add({ type: 'proficiency', kind: 'tool', values: ['Bagpipes', 'Drum', 'Dulcimer', 'Flute', 'Horn', 'Lute', 'Lyre', 'Pan Flute', 'Shawm', 'Viol'] }, s);
      }
      if (rules.length > before && !/\bas an? (?:bonus )?action\b/i.test(s)) continue;

      const arrows = !at.weapon && /\+([1-3]) bonus to attack (?:rolls )?and damage rolls [^.]*?\b(?:arrows?|bolts?|bullets?|needles?|ammunition)\b/i.exec(s);
      if (arrows) {
        const key = `${record.id || 'item'}-ammo`;
        add({ type: 'toggle', name: `${record.name}: its ammunition is on the string`.slice(0, 118), key, options: [{ key: 'no', label: 'No' }, { key: 'yes', label: 'Yes' }], default: 'no' }, s, { note: 'The app does not know which arrow is shot, so this is a switch' });
        for (const type of ['attack_bonus', 'damage_bonus']) add({ type, value: Number(arrows[1]), requiresToggle: `${key}:yes` }, s);
        continue;
      }

      /* a button to press */
      const press = /\b(?:as|use|uses|using|take|takes) (?:an?|your|another) (bonus action|reaction|action|magic action)\b(?! that\b)|\bas a reaction\b|\bimmediately use your (reaction)\b/i.exec(s)
        || (cost && [null, 'free'])
        || (once && /\byou can speak [^.]*\bcommand word\b|^(?:if|when) you\b[^.]*\byou can choose to\b/i.test(s) && !/\battack\b/i.test(s) && [null, 'free'])
        // A potion is drunk, wherever in the words it says so.
        || (/^potion\b/i.test(at.kind) && EATEN.test(s) && [null, 'action']) || (i === start && EATEN.test(s) && [null, 'action']);
      const theirs = /\b(?:affected|restrained|unwilling|target or another|adjacent) (?:creature|target|ally)\b[^.]*\b(?:can use|must use)\b[^.]*\baction\b/i.test(s);
      if (press && !theirs && !/\b(?:can't|cannot) use\b/i.test(s) && !/\b(?:extinguish|dismiss|end (?:it|this)[\w ]* early|return to your back)\b/i.test(s)) {
        const act = String(press[1] || press[2] || (/as a reaction/i.test(press[0] || '') ? 'reaction' : 'action')).toLowerCase();
        const all4 = [s, ...followers(paragraph, i, true, at.weapon)];
        const body = all4.join(' ');
        const eaten = EATEN.test(body) && !/\bchew\b/i.test(body);
        const minutes = minutesIn(body);
        // What it gives for a time: every standing rule in these sentences.
        const paid = cost || (pool?.name === 'Uses' && !once ? { resource: 'Uses', amount: 1 } : null);
        const lasting = minutes ? all4.flatMap((x) => standing(x.replace(IF, ' '), at).filter((e) => !['hp_max'].includes(e.type))) : [];
        const uses = !paid && !eaten && once ? oneUse(name(null), once) : null;
        const saves = all4.map((x) => saveIn(x, all)).find(Boolean) || null;
        const nth = rules.filter((r) => r.effect.type === 'action_option' && r.effect.name.startsWith(name(null))).length;
        last = add({ type: 'action_option', name: nth ? `${name(null)} ${nth + 1}` : name(null), action: /bonus/.test(act) ? 'bonus' : /reaction/.test(act) ? 'reaction' : act === 'free' ? 'free' : 'action',
          cost: paid || (uses ? { resource: uses.name, amount: 1 } : null), save: saves, text: body, ...lastOf(all, cost), ...(eaten ? { consumes: true } : {}), ...healsIn(body),
          ...(lasting.length ? { lays: { minutes, effects: lasting } } : {}) }, s, { sure: !lasting.length });
        if (last) { i += all4.length - 1; continue; }
      }
      /* "Eating one gives ... for an hour", "you gain a flying speed for a minute" */
      const minutes = minutesIn(s) || (EATEN.test(s) && minutesIn(rest));
      const given = minutes && !press ? standing(s.replace(IF, ' '), at) : [];
      if (given.length) {
        const eaten = EATEN.test(s);
        const uses = once && !eaten ? oneUse(name(null), once) : null;
        last = add({ type: 'action_option', name: name(null), action: 'action', cost: uses ? { resource: uses.name, amount: 1 } : null, save: null, text: rest,
          ...(eaten ? { consumes: true } : {}), lays: { minutes, effects: given, ...(/\beach additional\b[^.]*\bincreases the duration\b/i.test(rest) ? { adds: true } : {}) } }, s, { sure: false });
        if (last) continue;
      }
      if (/\blast charge(?: from (?:the|this) \w+)?, roll (?:a |1)d20|^The (?:save )?DC for|^The save DC\b/i.test(s)) continue;
      if (rules.length === before && GAME.test(s) && !(pool && /\b(?:has|holds?|contains?|regains?)\b[^.]*\bcharges\b/i.test(s) && !/\b(?:you|when|if)\b/i.test(s)) && !(last && ONCE.test(s)) && !(at.weapon ? /\+\d bonus to attack and damage rolls (?:made with|you make with)/i : at.armour ? /\+\d bonus to (?:your )?(?:AC|armou?r class)\b/i : /$^/).test(s)) words.push(s);
    }
  }
  return { rules, words };
}

const PRESS = /\bas an? (?:bonus )?action\b|\buse (?:an?|your) (?:bonus action|reaction|action)\b/i;
const EATEN = /\b(?:you|can|action to) (?:can )?(?:eat|drink|swallow|crush|consume|ingest)\b|^(?:Eating|Drinking|Swallowing)\b|\bcreature that (?:eats|drinks)\b|\b(?:when|once|after|can be) (?:eaten|drunk|swallowed|ingested)\b/i;
/** Words that mean a sentence says something for the game, and is not there for its beauty. */
const GAME = /\b(?:advantage|disadvantage|DC|saving throw|damage|actions?|speed|hit points?|AC|bonus|charges?|attacks?|wielded|resistance|immun\w+|cast|spells?|checks?|exhaustion|feet|proficien\w+|darkvision|rest|breathe)\b/;

/** The sentences after this one that still speak of it: up to the next button or the next bonus. */
function followers(paragraph, i, press = false, weapon = false) {
  const out = [];
  for (const s of paragraph.slice(i + 1)) {
    if (weapon && press && /\b(?:it|weapon|attacks?) deals? an? (?:extra|additional) \d*d\d/i.test(s)) break;
    if (/^(?:In addition|Alternatively|Additionally)\b/.test(s) || (press && /^(?:When(?:ever)?|Immediately after|If) you (?:hit|make|roll)|^Immediately after/.test(s)) || (press && /\b(?:as an? (?:bonus )?action|use an? (?:bonus )?action|using a bonus action)\b/i.test(s) && !/\b(?:target|creature|end|dismiss)\b/i.test(s))) break;
    if (ONCE.test(s) || /\blast charge\b/i.test(s)) continue;
    out.push(s);
  }
  return out;
}

function sentenceAt(text, i) {
  const from = Math.max(text.lastIndexOf('. ', i) + 2, text.lastIndexOf('\n', i) + 1, 0);
  const to = text.slice(i).search(/\.(?:\s|$)/);
  return text.slice(i < 2 ? 0 : from > i ? 0 : from, to < 0 ? undefined : i + to + 1).trim();
}

/**
 * A table of things to eat, each with what it does "for 1 minute": one button a
 * row. {effect, evidence, by}, `by` the sentence that says it is eaten.
 */
function eatenTable(parts, record, at) {
  const rows = parts.flat().filter((s) => / \| /.test(s)).slice(0, 13);
  const said = parts.flat().filter((s) => !/ \| /.test(s));
  const by = said.find((s) => EATEN.test(s) && !/sugarbomb that/.test(s));
  const minutes = said.filter((s) => /\beach\b[^.]*\beffect\b/i.test(s)).map(minutesIn).find(Boolean);
  if (rows.length < 2 || !by || !minutes) return [];
  const action = /bonus action/i.test(by) ? 'bonus' : 'action';
  return rows.filter((r) => !/\b(?:effect|result)$/i.test(r)).map((row) => {
    const [called, ...rest] = row.split(' | ');
    const does = rest.join('. ');
    const effects = standing(does, at);
    return { evidence: row, by, effect: { type: 'action_option', name: `${record.name}: ${called}`.slice(0, 78), action, cost: null, save: null, text: does, consumes: true, ...(effects.length ? { lays: { minutes, effects } } : {}) } };
  });
}

/** Rules somebody writes as words, a line each: "resistance to fire". Those not understood come back in `odd`. */
export function readGiven(text) {
  const effects = [];
  const odd = [];
  for (const line of String(text || '').split('\n').map((l) => l.trim()).filter(Boolean)) {
    const found = [line, `You have ${line}`, `You gain a ${line}`, `Your ${line}`].map((s) => standing(s.replace(/\u2019/g, "'"), {})).find((x) => x.length);
    if (found) effects.push(...found); else odd.push(line);
  }
  return { effects, odd };
}

/** "2d8 if the target is a structure", where 1d8 is there already: one more. */
function moreThan(big, small) {
  const [a, die] = big.split('d').map(Number);
  const [b, same] = tidy(small).split('d').map(Number);
  return die === same && a > b ? `${a - b}d${die}` : tidy(big);
}

/** "You regain 2d4 + 2 hit points", "you gain 10 temporary hit points": for the one who uses it. */
function healsIn(s) {
  const m = rx(`\\byou (?:can |magically |immediately )*regain (${DICE}) hit points\\b(?! at| each| every)`).exec(s);
  const t = rx(`\\byou (?:can |magically |immediately )*(?:gain|have) (${DICE}|\\d+) temporary hit points\\b(?! at| each| every)`).exec(s);
  return { ...(m ? { heals: tidy(m[1]) } : {}), ...(t ? { temp: tidy(t[1]) } : {}) };
}

/** "If you expend the last charge, roll a d20. On a 1, the staff turns to dust." */
function lastOf(all, cost) {
  const m = cost && /\blast charge(?: from (?:the|this) \w+)?, roll (?:a |1)d20\. On a 1, ([^.]*)/i.exec(all);
  return m ? { lastCharge: cap(m[1]) } : {};
}

/** "Fireball", "3" under "Spell", "Charge Cost": {name, level?, amount, said}. The cells may be a line each or a row. */
function pricesIn(all) {
  if (!/\bcharge cost\b/i.test(all)) return [];
  return [...all.matchAll(/^\W{0,2}([A-Z][A-Za-z'/ -]{2,40}?)[*_]*(?: \((?:level (\d)|(\d)(?:st|nd|rd|th)[- ]level)[^)\n]*\))?[*_]*(?:\n| \| )(\d{1,2})$/gm)]
    .map((m) => ({ name: m[1], level: Number(m[2] || m[3]) || null, amount: Number(m[4]), said: m[0].split('\n')[0] }));
}

const NOT_SPELLS = /^(?:it|a|an|the|this|these|those|spells?|one|following|that|as if|using|any|spell attack|from it)\b|\bspells?\b/i;
/** The spells a sentence lets them cast: {name, cost?, level?, free?}. */
function spellsIn(s, pool) {
  const list = pool && /^[^a-z]*[A-Z][\w' -]* \(\d+ charges?\),/.test(s);
  if ((!list && !/\bcast(?:ing)?\b/i.test(s)) || /\bwhen you cast\b|\bcreatures that know\b|\bas if (?:you'd|cast)\b|\bwhile the effect\b|\bif you cast\b/i.test(s)) return [];
  const out = [];
  const add = (name, more = {}) => {
    const n = name.trim().toLowerCase().replace(/^(?:either|or|and|the) /, '');
    if (n.length > 2 && n.length < 34 && n.split(' ').length < 6 && !NOT_SPELLS.test(n) && !out.some((x) => x.name === n)) out.push({ name: n, ...more });
  };
  // A book sets the name of a spell in italics: then it is that and no more.
  const set = [...s.matchAll(/(?<![\w*_])[_*]([A-Z][A-Za-z'/ -]{2,40})[_*](?![\w*_])/g)].map((m) => m[1]);
  if (set.length && !EATEN.test(s) && /\b(?:you|can|and|to|or) cast\b/i.test(s)) {
    const paid = pool && /\bexpend (?:up to |no more than )?(\d+|an?|one) (?:of (?:its|the [\w']+) )?charges?\b/i.exec(s);
    const up = /\((?:level (\d) version)\)/i.exec(s)?.[1];
    for (const n of set) add(n, { ...(paid ? { cost: { resource: pool.name, amount: /more than|up to/.test(paid[0]) ? 1 : count(paid[1]) } } : {}), ...(up ? { level: Number(up) } : {}), ...(/\bat will\b/i.test(s) ? { free: true } : {}) });
    if (out.length) return out;
  }
  if (pool) {
    for (const m of s.matchAll(/([a-z][a-z' /-]{2,32}?) \((\d+) charges?(?:, [^)]*)?\)/gi)) add(m[1].replace(/^.*\b(?:following spells[^:]*|cast)\s*:?\s*/i, ''), { cost: { resource: pool.name, amount: Number(m[2]) } });
    if (!out.length) {
      for (const m of s.matchAll(/\b(\d+) (?:to \d+ )?(?:of (?:its|the [\w']+) )?charges? (?:as an? (?:bonus )?action )?to cast (?:either )?(?:the )?([a-z][a-z' /,-]+?)(?= or \d+ charge| (?:spell|cantrip)\b| \(|[.]|$| using| on yourself|, regardless)/gi)) {
        for (const n of m[2].split(/, (?:or |and )?| or /)) add(n.replace(/ spell$/, ''), { cost: { resource: pool.name, amount: Number(m[1]) } });
      }
    }
  }
  if (out.length) return out;
  const each = (words) => words.split(/, (?:or |and )?| or (?:the )?/);
  for (const m of s.matchAll(/\bcast(?:ing)? ([a-z][a-z' /-]+?) at will\b/gi)) for (const n of each(m[1].replace(/^the | (?:spell|cantrip)s?$/g, ''))) add(n, { free: true });
  if (out.length) return out;
  for (const m of s.matchAll(/\bcast(?:ing)? (?:either )?the ([a-z][a-z' /,-]+?) (spell|cantrip)\b(?:[^.]*?\bat (\d)(?:st|nd|rd|th) level)?/gi)) for (const n of each(m[1])) {
    add(n, { free: /\bat will\b/i.test(s), ...(m[3] ? { level: Number(m[3]) } : {}) });
  }
  return out;
}
