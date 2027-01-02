/**
 * A check the DM asks for: what it is, what a hero rolls for it, and the lines
 * of the log that carry it to the phones and back.
 *
 * Three kinds of line, one for each hero asked:
 *   check_called    id "<call>.<hero>"       { call, skill, tool, ability, save, said, dc, group }
 *   check_answered  id "ans-<random>"        { call, throw, n, total, nat, by, with }
 *   check_closed    id "<call>.<hero>.end"   { call }
 *
 * A DC the DM keeps is in none of them: it stays in the DM's own tab, and
 * tools/table.py refuses a kept call that holds one. Whether a total passed is
 * worked out on the DM's screen and is in no line either.
 *
 * Nothing here draws anything, and nothing here is asked of a screen.
 */

import { ABILITIES, ABILITY_NAMES, SKILLS } from './rules2024.js';
import { title, toolFacts } from './feats.js';
import { makesIt } from './dice.js';
import { checkChance } from './fight.js';
import { byFace } from './tablerules.js';

export const CHECK_TYPES = ['check_called', 'check_answered', 'check_closed'];

/** The ability a check goes by when nobody says another. A save has its own. */
export const usualAbility = (ask, equipment) => ask.save
  || (ask.tool && toolFacts(ask.tool, equipment)?.ability) || SKILLS[ask.skill] || null;

/** What the DM says aloud: "Thieves' Tools with Sleight of Hand", "Constitution save". */
export function askWords(ask, equipment) {
  if (ask.save) return `${ABILITY_NAMES[ask.save] || 'A'} save`;
  const beside = [ask.tool && ask.skill && title(ask.skill),
    ask.ability && ask.ability !== usualAbility(ask, equipment) && ABILITY_NAMES[ask.ability]].filter(Boolean).join(' and ');
  return `${ask.tool || title(ask.skill)}${beside ? ` with ${beside}` : ''}`;
}

/**
 * One hero at a check { skill, tool, ability, save }: { own, lacks, names }, or
 * null when no ability is known for it. `own` is what checkChance() and
 * rollOwn() take. Who is not proficient with the tool tries with the same
 * ability and whatever the skill gives, and the tool adds nothing. `names` are
 * the rolls of the sheet that are this check. Which of two abilities is the
 * better one goes by the `dc`, where there is one: a higher bonus reaches what
 * advantage cannot.
 *
 * A save is the hero's own save. `own.fails` says that the rules fail it, and
 * its two names are the two a save is logged by: the fight's and the sheet's.
 * `rules` are the rules of the table: `own.naturals` says that a 20 and a 1 decide.
 */
export function heroCheck(d, ask, equipment, dc = null, rules = null) {
  const { skill = null, tool = null, ability = '', save = null } = ask;
  const naturals = byFace(rules, save ? 'save' : 'check') ? { naturals: true } : {};
  if (save) {
    const own = d.saves?.[save];
    if (!own || !ABILITIES.includes(save)) return null;
    const label = `${ABILITY_NAMES[save]} save`;
    return { own: { ...own, ...naturals, ability: save, label }, lacks: false,
      names: [{ kind: 'save', label }, { kind: 'save', label: `${save.toUpperCase()} save` }] };
  }
  const usual = usualAbility(ask, equipment);
  let own = tool ? d.checkFor({ skill, tool, ability }) : null;
  const lacks = Boolean(tool) && !own;
  // Not proficient with it: the ability alone, and still a check with that tool
  // for whoever helped with it (SRD 5.2.1, Help: only the helper needs the proficiency).
  own = own || d.checkFor({ skill, ability: ability || usual, ...(lacks ? { tried: tool } : {}) });
  if (!own) return null;
  own = { ...own, ...naturals };
  const ways = [own];
  // Rage lets five skills be rolled with Strength. They will, when it is better.
  const other = !tool && !ability && d.skills[skill]?.other;
  if (other) {
    ways.push({ ...d.checkFor({ skill, ability: other.ability }), ...naturals });
    const worth = (w) => (dc ? checkChance(w, dc) : w.passive);
    if (worth(ways[1]) > worth(own)) [, own] = ways;
  }
  return { own, lacks, names: ways.map((w) => ({ kind: w.tool ? 'tool' : w.skill ? 'skill' : 'check', label: w.label })) };
}

/** Did this total make it? `own` is heroCheck()'s: a low die that a rule of theirs lifts is no 1 any more. */
export const madeIt = (own, { total, nat = null }, dc) => makesIt({ total, nat,
  lifted: own?.floor && nat !== null && nat < own.floor.at ? { to: own.floor.at } : null }, dc, own?.naturals);

/** The chance of what heroCheck() gave against a DC. What the rules fail has none. */
export const chanceOf = (at, dc) => (at.own.fails ? 0 : checkChance(at.own, dc));

/**
 * Is this roll the check that was asked? 'roll' for the roll itself, the words
 * after it for a die added to one ("Stealth, with Bardic Inspiration"), else null.
 */
export function isCheck(payload, names) {
  const said = String(payload?.label || '').toLowerCase();
  for (const { kind, label } of names) {
    const want = label.toLowerCase();
    if (said === want && payload.kind === kind) return 'roll';
    if (said.startsWith(`${want}, `) && [kind, 'effect'].includes(payload.kind)) return String(payload.label).slice(want.length + 2);
  }
  return null;
}

/**
 * Take in the rolls of the log, oldest first. `namesOf(hero id)` is what that
 * hero's check is called. The order of the log says what came after the press,
 * not the clocks, because every phone has its own. True when a total changed.
 */
export function takeCheckRolls(w, events, namesOf) {
  let changed = false;
  // Not found: so much was rolled since that it is further back than was read.
  for (const ev of events.slice(events.findIndex((e) => e.id === w.mark) + 1)) {
    if (w.seen.has(ev.id)) continue;
    w.seen.add(ev.id);
    const total = ev.payload?.total;
    const how = Number.isFinite(total) && isCheck(ev.payload, namesOf(ev.characterId) || []);
    const had = w.got.get(ev.characterId);
    // A die added to a roll from before the press belongs to that roll.
    if (!how || (how !== 'roll' && !had)) continue;
    const nat = how === 'roll' ? ev.payload.nat ?? null : had.nat;
    w.got.set(ev.characterId, { total, ...(nat === null || nat === undefined ? {} : { nat }), note: [had && 'rolled again', how !== 'roll' && how].filter(Boolean).join(', ') });
    changed = true;
  }
  return changed;
}

/* ------------------------------------------------------------------ */
/* the lines                                                           */
/* ------------------------------------------------------------------ */

// Digits, as the ids of the log are: no letters that could spell something.
const digits = (n) => [...crypto.getRandomValues(new Uint8Array(n))].map((b) => b % 10).join('');

/** A name for one press: one call, however many heroes are asked. */
export const newCall = () => `chk-${digits(12)}`;

const isDc = (dc) => Number.isInteger(dc) && dc >= 1 && dc <= 99;

/**
 * The lines that ask these heroes: [[type, payload, { id, characterId }]], what
 * logAll() of core/events.js takes. One line a hero, so nobody is told who else
 * was asked. The DC goes in ONLY when it is said: anything but `said: true`
 * with a whole DC from 1 to 99 writes a kept call, `said: false` and null,
 * whatever `dc` holds.
 *
 * Sending them: the server puts its own time on a line of a check, so after a
 * lost reply logAll() cannot tell that they were written and throws. Send the
 * SAME lines (the same ids) again: the server leaves out what it has and
 * answers ok. So keep the call's name until the reply is there.
 */
export function callLines(call, ask, heroIds, { dc = null, said = false, group = false } = {}) {
  // Said, with a DC that can be said. With none (15.5, "15", 0, nothing) the
  // call is a kept one: the server refuses `said` without a whole DC from 1 to
  // 99, and a refusal takes every line of the request with it.
  const told = said === true && isDc(dc);
  const payload = {
    call,
    skill: ask.save ? null : ask.skill || null,
    tool: ask.save ? null : ask.tool || null,
    ability: ask.save ? '' : ask.ability || '',
    save: ask.save || null,
    said: told,
    dc: told ? dc : null,
    group: group === true,
  };
  return heroIds.map((hero) => ['check_called', { ...payload }, { id: `${call}.${hero}`, characterId: hero }]);
}

/** The line that ends a call for one hero. */
export const closeLine = (call, heroId) => ['check_closed', { call }, { id: `${call}.${heroId}.end`, characterId: heroId }];

/**
 * What is asked of each hero now. `lines` are those of CHECK_TYPES in the order
 * of the log. Out comes the NEWEST call of each hero, and none from before
 * `since` (a time as the server writes it: when the table was opened):
 *
 *   [{ call, hero, ask, said, dc, group, closed, answer: null | { total, nat, by, with, first, throw, n } }]
 *
 * The answer is folded in the order of the log. What the DM typed is taken. A
 * phone's line is taken when its `n` is above every `n` of a phone taken so
 * far: 0 is the throw, 1, 2... are second tries of the same throw. So a late
 * old line changes nothing, and an honest second try stands over what the DM
 * typed before it. `first` is the total of the first line taken.
 */
export function readCalls(lines, { heroes = null, since = null } = {}) {
  const from = since ? Date.parse(since) : NaN;
  const now = new Map();
  for (const ev of lines || []) {
    const p = ev?.payload;
    const hero = ev?.characterId;
    if (!p || typeof p !== 'object' || typeof hero !== 'string' || typeof p.call !== 'string') continue;
    if (heroes && !heroes.includes(hero)) continue;
    if (ev.type === 'check_called') {
      // One from before this table was opened is not asked any more. The newest
      // may be such a one: then nothing is asked of this hero.
      if (Number.isFinite(from) && !(Date.parse(ev.ts) >= from)) { now.delete(hero); continue; }
      now.set(hero, {
        call: p.call, hero,
        ask: { skill: p.skill ?? null, tool: p.tool ?? null, ability: p.ability || '', save: p.save ?? null },
        said: p.said === true, dc: p.said === true && isDc(p.dc) ? p.dc : null, group: p.group === true,
        closed: false, answer: null, top: -1,
      });
      continue;
    }
    const one = now.get(hero);
    if (!one || one.call !== p.call || one.closed) continue;
    if (ev.type === 'check_closed') { one.closed = true; continue; }
    if (ev.type !== 'check_answered' || !Number.isFinite(p.total)) continue;
    const n = Number.isInteger(p.n) ? p.n : 0;
    if (p.by !== 'dm') {
      if (n <= one.top) continue;
      one.top = n;
    }
    one.answer = { total: p.total, nat: p.nat ?? null, by: p.by, with: p.with ?? null,
      first: one.answer ? one.answer.first : p.total, throw: p.throw ?? null, n };
  }
  const out = [...now.values()].map(({ top, ...one }) => one);
  return heroes ? out.sort((a, b) => heroes.indexOf(a.hero) - heroes.indexOf(b.hero)) : out;
}

/**
 * How a group stands. `marks` has one for each hero asked: true made it, false
 * did not, null has not rolled. At least half must make it; `group` says
 * 'passes' or 'fails' as soon as that cannot change, else null.
 */
export function tally(marks) {
  const asked = marks.length;
  const made = marks.filter((m) => m === true).length;
  const left = marks.filter((m) => m !== true && m !== false).length;
  const need = Math.ceil(asked / 2);
  return { made, asked, left, need, group: !asked ? null : made >= need ? 'passes' : made + left < need ? 'fails' : null };
}

/* ------------------------------------------------------------------ */
/* a check in a book's words                                           */
/* ------------------------------------------------------------------ */

const str = (x) => (typeof x === 'string' ? x : '');

/** The words of a page's text without its links and its marks. */
export const bare = (text) => str(text).replace(/\[([^[\]\n]*)\]\([a-z]+\/[^()[\] \n]+\)/g, '$1').replace(/[*_]{1,3}(?=\S)|(?<=\S)[*_]{1,3}/g, '')
  .replace(/\u2019/g, "'");

// Not after "ft." or "Mr.", and not inside "(1d6 + 2)."
export const sentences = (text) => bare(text).split(/(?<=[.!?]["”']?)(?<!\b(?:ft|vs|Mr|Mrs|Dr|St|p|pp|etc)\.)\s+(?=["“'(]?[\p{Lu}\d])|\n+/u).map((s) => s.trim()).filter(Boolean);

const LONG = `(?:${Object.values(ABILITY_NAMES).join('|')})`;
const SKILL = `(?:${Object.keys(SKILLS).join('|')})`;
// "Dexterity", "Dexterity (Stealth)", "Intelligence (Arcana or Religion)", and two of them.
const ONE = `${LONG}(?: \\([^()]{3,60}\\))?`;
const KIND = '(check|saving throw|save)\\b';
// The number before or after, and the skill with or without its ability.
const ASKED = [`\\bDC (\\d{1,2}) (?:group )?(${ONE}(?: or ${ONE})?|${SKILL}(?: or ${SKILL})?) ${KIND}`,
  `\\b(${ONE}(?: or ${ONE})?|${SKILL}(?: or ${SKILL})?) ${KIND} \\(DC (\\d{1,2})\\)`].map((x) => new RegExp(x, 'gi'));
const PARTS = new RegExp(`\\b(${LONG})\\b(?: \\(([^()]*)\\))?|\\b(${SKILL})\\b`, 'gi');
const EACH = new RegExp(`\\b${SKILL}\\b`, 'gi');
const TOOL_LIKE = /(tools|kit|supplies|utensils)$/i;
const TOOL = /\b((?:thieves'|tinker's|smith's|cook's|healer's|navigator's|forgery|disguise|herbalism|poisoner's|climber's)\s+(?:tools|kit|utensils|supplies))\b/i;
const abilityOf = (word) => ABILITIES.find((a) => ABILITY_NAMES[a].toLowerCase() === word.toLowerCase());

/**
 * Every check and save that one sentence asks for with a number, in the order
 * they stand: [{ ask, dc }]. This is the one reader of such words: the buttons
 * "Call it" and the Screen both go by it. `tools`: see asksIn().
 */
export function askedIn(sentence, tools = []) {
  const low = sentence.toLowerCase();
  let tool = null;
  for (const t of tools) {
    const at = low.indexOf(t.name.toLowerCase());
    if (at >= 0 && (!tool || at < tool.at)) tool = { ...t, at };
  }
  const plain = tool ? null : TOOL.exec(sentence)?.[1];
  if (plain) tool = { name: plain };
  const found = ASKED.flatMap((re, n) => [...sentence.matchAll(re)].map((m) => (
    { at: m.index, dc: Number(n ? m[3] : m[1]), what: n ? m[1] : m[2], save: /^sav/i.test(n ? m[2] : m[3]) })));
  return found.filter((m) => m.dc > 0).sort((a, b) => a.at - b.at).flatMap(({ dc, what, save }) => [...what.matchAll(PARTS)].flatMap(([, long, inner, alone]) => {
    const ability = long ? abilityOf(long) : null;
    if (save) return ability ? [{ ask: { skill: null, tool: null, ability: '', save: ability }, dc }] : [];
    const skills = alone ? [alone] : [...str(inner).matchAll(EACH)].map((m) => m[0]);
    return (skills.length ? skills : [null]).map((said) => {
      const skill = said && said.toLowerCase();
      const usual = plain ? SKILLS[skill] : tool ? tool.ability : SKILLS[skill];
      return { ask: { skill, tool: tool ? tool.name : null, ability: !ability || ability === usual ? '' : ability, save: null }, dc };
    });
  }));
}

export const FAILED = /\b(?:on a fail(?:ed|ure)|if (?:the|this|that|a|it|they|she|he|nobody|no one|everyone)\b[^.]{0,60}\bfails?|a fail(?:ed|ure)\b|fails? (?:the|this|by)|failing|otherwise)\b/i;
export const HARM = /(?:\b\d+\s*\(\d+d\d+(?:\s*[+-]\s*\d+)?\)|\b\d+d\d+(?:\s*[+-]\s*\d+)?)\s+\w+ damage\b/i;

/**
 * Every check and save a text asks for with a number: [{ ask, dc, text, cost }]. `text` is
 * the sentence it stands in, and `cost` what it says of failing, or ''. The one reader: the
 * Screen, the World book and the buttons that call a check all go by it.
 *
 * `tools` are the names a tool may go by. One counts when it ends in tools,
 * kit, supplies or utensils and stands in the same sentence as the check. An
 * entry may also be { name, ability } where the tool's own ability is known;
 * without it the ability is always written out beside a tool.
 */
export function checksIn(text, tools = []) {
  const known = tools.map((t) => (typeof t === 'string' ? { name: t, ability: null } : t))
    .filter((t) => t && typeof t.name === 'string' && TOOL_LIKE.test(t.name))
    .sort((a, b) => b.name.length - a.name.length);
  const out = [];
  const seen = new Set();
  for (const para of (typeof text === 'string' ? text : '').split(/\n{2,}/)) {
    const said = sentences(para);
    said.forEach((s, n) => {
      askedIn(s, known).forEach(({ ask, dc }, at) => {
        const key = JSON.stringify([ask, dc]);
        if (seen.has(key)) return;
        seen.add(key);
        // What failing does stands in the same sentence or in the next ones, up to the next check.
        const rest = [];
        for (let i = n; i < said.length && i <= n + 3; i += 1) {
          if (i > n && askedIn(said[i], known).length) break;
          rest.push(said[i]);
        }
        const cost = rest.find((x) => FAILED.test(x)) || (ask.save && rest.find((x) => HARM.test(x) || /\bor (?:be|take|have|fall|become)\b/i.test(x))) || '';
        out.push({ ask, dc, text: at ? '' : s, cost });
      });
    });
  }
  return out;
}

/** The checks among them, without the saves: [{ ask, dc }]. A check is called for from the page; a save is the fight's. */
export const asksIn = (text, tools = []) => checksIn(text, tools).filter((one) => !one.ask.save).map(({ ask, dc }) => ({ ask, dc }));
