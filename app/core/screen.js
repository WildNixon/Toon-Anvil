/**
 * SCREEN - what the DM's one screen works out, and nothing it draws.
 *
 * The screen (modes/dm/screen-mode.js) has six tabs: Main, Combat, Out of
 * combat, Talk, Campaign, Party. What stands on them comes from three hands, always in
 * this order:
 *
 *   the book   sceneOf(page) reads the checks, traps, "if they ..." and foes
 *              out of a page's own words, each time. Nothing of it is saved.
 *   the app    offerFor(gap) has a plain line for each thing the book leaves
 *              open, and forecast(), oddsOf(), duels() work out the numbers.
 *   a model    readDraft() takes what a model wrote.
 *
 * What the DM keeps of the last two is on the page, and is the DM's alone:
 *
 *   page.run = {
 *     lines: [{ id, tab, kind, when, text, by }]   `by` is 'dm', 'app' or 'ai',
 *                  `id` the gap it fills, or random for one of the DM's own
 *     skip:  [gap id]          left out: the DM needs nothing there
 *     opens?                   the tab this scene opens on, when the DM chose
 *     joins?: true | false     whether the DM put it in with the scene above it, or said that it stands alone
 *     counts?: { monster id: how many }      where the DM fitted the fight to the party
 *   }
 *   page.drafts = [{ id, text }]    what a model wrote and nobody has kept.
 *                  Never shown while the screen runs.
 *   page.noticed = [{ id, kind, text, kept? }]    a hole in the story that a model
 *                  found when it read the book. Kept, it is a gap like the others.
 *
 * and for the whole campaign, on the campaign:
 *
 *   campaign.screen = { root?, scene?, house: [{ id, text, on }],
 *                       road: { to, miles, done, pace, water, food } }
 *
 * A PLAYER IS SENT NONE OF IT. redact_page in tools/table.py sends the fields it
 * names and no other, and redact_campaign takes `screen` out.
 *
 * An `ask` has the shape { skill, tool, ability, save }, so that whatever asks
 * the heroes to roll can be handed one as it is.
 */

import { ABILITIES, ABILITY_NAMES, CR_XP, SKILLS, fightDifficulty } from './rules2024.js';
import { critsOn, hitChance, multiattack, readActions, spread, usualDamage } from './fight.js';
import { byFace, settingsOf } from './tablerules.js';
import { askedIn, bare, chanceOf, heroCheck, sentences } from './checks.js';
import { foesOn, wasChanged } from './adventure.js';
import { longHash, partsOf } from './pages.js';

const list = (x) => (Array.isArray(x) ? x : []);
const str = (x) => (typeof x === 'string' ? x : '');
const held = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
const sum = (a) => a.reduce((n, x) => n + x, 0);

export const TABS = { main: 'Main', combat: 'Combat', out: 'Out of combat', talk: 'Talk', campaign: 'Campaign', party: 'Party' };
export const isTab = (t) => Object.hasOwn(TABS, t);

export { bare };

/* ------------------------------------------------------------------ */
/* the checks in a text                                                */
/* ------------------------------------------------------------------ */

const FAILED = /\b(?:on a fail(?:ed|ure)|if (?:the|this|that|a|it|they|she|he|nobody|no one|everyone)\b[^.]{0,60}\bfails?|a fail(?:ed|ure)\b|fails? (?:the|this|by)|failing|otherwise)\b/i;
const HARM = /(?:\b\d+\s*\(\d+d\d+(?:\s*[+-]\s*\d+)?\)|\b\d+d\d+(?:\s*[+-]\s*\d+)?)\s+\w+ damage\b/i;

/** Every check and save a text asks for with a number: [{ ask, dc, text, cost }]. `cost` is what it says of failing, or ''. */
export function checksIn(text) {
  const out = [];
  const seen = new Set();
  for (const para of str(text).split(/\n{2,}/)) {
    const said = sentences(para);
    said.forEach((s, n) => {
      askedIn(s).forEach(({ ask, dc }, at) => {
        const key = JSON.stringify([ask, dc]);
        if (seen.has(key)) return;
        seen.add(key);
        // What failing does stands in the same sentence or in the next ones, up to the next check.
        const rest = [];
        for (let i = n; i < said.length && i <= n + 3; i += 1) {
          if (i > n && askedIn(said[i]).length) break;
          rest.push(said[i]);
        }
        const cost = rest.find((x) => FAILED.test(x)) || (ask.save && rest.find((x) => HARM.test(x) || /\bor (?:be|take|have|fall|become)\b/i.test(x))) || '';
        out.push({ ask, dc, text: at ? '' : s, cost });
      });
    });
  }
  return out;
}

/** "Wisdom (Perception)" is Perception, "a Dexterity save" is that. */
export function askWords(ask) {
  if (ask.save) return `${ABILITY_NAMES[ask.save]} save`;
  const skill = ask.skill && ask.skill.replace(/^./, (c) => c.toUpperCase()).replace(/ Of | Handling/g, (w) => (w === ' Of ' ? ' of ' : ' Handling'));
  const ability = ask.ability && ABILITY_NAMES[ask.ability];
  return [ask.tool, skill, ability].filter(Boolean).join(', ') || 'A check';
}

/* ------------------------------------------------------------------ */
/* how likely it is                                                    */
/* ------------------------------------------------------------------ */

/** What a hero (out of derive()) adds to it. */
export function modOf(d, ask) {
  if (ask.save) return d.saves?.[ask.save]?.mod ?? 0;
  if (ask.skill && !ask.ability && !ask.tool) return d.skills?.[ask.skill]?.mod ?? 0;
  const own = typeof d.checkFor === 'function' ? d.checkFor({ skill: ask.skill, ability: ask.ability || SKILLS[ask.skill] || undefined, tool: ask.tool }) : null;
  return own?.mod ?? d.skills?.[ask.skill]?.mod ?? d.mods?.[ask.ability] ?? 0;
}

const sign = (n) => `${n >= 0 ? '+' : ''}${n}`;
const howOf = (own) => [...(own.dice || []).map((x) => ` ${x.less ? '-' : '+'}${x.dice}`),
  Boolean(own.advantage) === Boolean(own.disadvantage) ? '' : own.advantage ? ' with advantage' : ' with disadvantage'].join('');
/** "+5 with advantage, needs 10", of one of `each`. */
export const needWords = (h) => (h.fails ? 'fails by the rules' : `${sign(h.mod)}${h.how}, needs ${h.needs > 20 ? 'more than 20' : h.needs}`);

/**
 * The chances of all of them at one check: { each: [{ name, mod, p, needs }],
 * any, all, group, best, worst }. `group` is that at least half make it, as the
 * rules have a group do it. `rules` are the table's: a 20 and a 1 may decide.
 * Advantage, a die that is added and a save the rules fail count, as they do
 * on the player's phone. `how` says so in words, for behind the bonus.
 */
export function oddsOf(heroes, ask, dc, rules = null, equipment = null) {
  const naturals = byFace(rules, ask.save ? 'save' : 'check');
  const each = heroes.map((d) => {
    const at = (ask.save || typeof d.checkFor === 'function' ? heroCheck(d, ask, equipment, dc, rules) : null) || { own: { mod: modOf(d, ask), naturals } };
    const { own } = at;
    const least = own.floor && dc - own.mod <= own.floor.at ? 1 : dc - own.mod;
    return { name: d.name, mod: own.mod, p: chanceOf(at, dc), fails: Boolean(own.fails), how: howOf(own), needs: naturals ? held(least, 2, 20) : held(least, 1, 21) };
  });
  if (!each.length) return { each, any: 0, all: 0, group: 0, best: null, worst: null };
  let made = [1];                       // how likely it is that so many made it
  for (const { p } of each) made = [...made, 0].map((x, i) => x * (1 - p) + (i ? made[i - 1] * p : 0));
  const by = [...each].sort((a, b) => b.p - a.p || b.mod - a.mod);
  return { each, any: 1 - made[0], all: made.at(-1), group: sum(made.slice(Math.ceil(each.length / 2))), best: by[0], worst: by.at(-1) };
}

/** "Fair for the best of them". */
export const oddsWords = (odds) => {
  const p = odds.best?.p ?? 0;
  return p >= 0.8 ? 'Easy for the best of them' : p >= 0.55 ? 'Fair for the best of them' : p >= 0.3 ? 'Hard for the best of them'
    : p > 0 ? 'Hard for anybody' : 'Nobody can make this';
};

/** The DC a book of this level usually asks: the middle of 540 of them. */
export const usualDc = (level) => (level >= 17 ? 18 : level >= 5 ? 15 : 14);

/* ------------------------------------------------------------------ */
/* the fight, before it is over                                        */
/* ------------------------------------------------------------------ */

const swingsOf = (d) => list(d.attacks).map((a) => ({ name: a.name, bonus: a.attackBonus, n: a.perAction || 1,
  parts: [{ dice: `${a.damage}${a.damageBonus ? `${a.damageBonus > 0 ? '+' : ''}${a.damageBonus}` : ''}` }] }));

/** What a caster's cantrip is worth when nothing in hand is better: a d8, and more dice at levels 5, 11 and 17. */
function cantrip(d) {
  const s = d.spellcasting;
  if (!s || !Number.isFinite(s.attackBonus)) return null;
  const n = 1 + [5, 11, 17].filter((l) => d.level >= l).length;
  return { name: 'A cantrip', bonus: s.attackBonus, n: 1, parts: [{ dice: `${n}d8` }] };
}

const worth = (act, ac, mode) => { try { return act.n * usualDamage(act, ac, mode); } catch { return 0; } };
/** What a natural 20 of theirs does at this table: `mode` of usualDamage() in fight.js. */
const critsAt = (rules, by, level = null) => ({ crits: critsOn(settingsOf(rules, 'critical-hits'), { side: by }, level === null ? null : { kind: 'pc', level }) });

/** The best a hero has against this AC: { name, hit, dealt }, `dealt` in one turn with the misses counted. */
export function heroHits(d, ac, rules = null) {
  const mode = critsAt(rules, 'ally');
  const all = [...swingsOf(d), cantrip(d)].filter(Boolean);
  const best = all.reduce((b, a) => (!b || worth(a, ac, mode) > worth(b, ac, mode) ? a : b), null);
  return best ? { name: best.name, hit: hitChance(best.bonus, ac).hit, dealt: worth(best, ac, mode) } : { name: '', hit: 0, dealt: 0 };
}

/** The best a foe has: its Multiattack, one attack, or something with a save. { name, hit, dealt } against this hero.
    `by` is the side it is on, and `level` the hero's: a table may spare the young. */
export function foeHits(stat, ac, saves = {}, { rules = null, by = 'enemy', level = null } = {}) {
  const mode = critsAt(rules, by, level);
  const naturals = byFace(rules, 'save');
  const acts = readActions(stat || {}).filter((a) => a.from === 'action');
  const one = (a) => { try { return usualDamage(a, ac, mode); } catch { return 0; } };
  const ways = acts.filter((a) => a.kind === 'attack').map((a) => ({ name: a.name, hit: hitChance(a.bonus, ac).hit, dealt: one(a) }));
  for (const way of multiattack(stat || {}, acts)) {
    const found = way.map((w) => ({ n: w.n, a: acts.find((x) => x.name === w.name) })).filter((x) => x.a);
    if (found.length) ways.push({ name: found.map((x) => x.a.name).join(', '), hit: hitChance(found[0].a.bonus, ac).hit, dealt: sum(found.map((x) => x.n * one(x.a))) });
  }
  for (const a of acts.filter((x) => x.kind === 'save' && list(x.parts).length)) {
    const own = saves[a.ability] || { mod: 0 };
    const p = 1 - chanceOf({ own: { ...own, naturals } }, a.dc);
    let whole = 0;
    try { whole = sum(a.parts.map((x) => spread(x.dice).mean)); } catch { /* it is left to the DM */ }
    // Back on a 5 or a 6 is about every third turn.
    ways.push({ name: a.name, hit: p, dealt: whole * (p + (a.half ? (1 - p) / 2 : 0)) * (a.recharge ? 0.4 : 1) });
  }
  return ways.reduce((b, w) => (w.dealt > b.dealt ? w : b), { name: ways[0]?.name || '', hit: 0, dealt: 0 });
}

const MOST_ROUNDS = 12;

/**
 * How it goes if it goes on like this: { points: [{ round, us, them }], won,
 * lost, rounds, costs, usMax, themMax }. Everybody up does what they are best
 * at, with the misses counted; the heroes take the foe nearest to falling
 * first, and the blows of the foes fall evenly on whoever stands. No dice are
 * thrown, so the same fight gives the same line.
 *
 * `heroes` are [{ d or stat, hp, max, ac }], `foes` [{ stat, hp, max, ac }]:
 * somebody on the party's side with a stat block has `stat`. One with neither
 * stands there and hits nobody. `rules` are the table's.
 */
export function forecast(heroes, foes, from = 0, rules = null) {
  const us = heroes.map((h) => ({ ...h, hp: Math.max(0, h.hp) }));
  const them = foes.map((f) => ({ ...f, hp: Math.max(0, f.hp) }));
  const usMax = sum(us.map((h) => h.max)) || 1;
  const themMax = sum(them.map((f) => f.max)) || 1;
  const was = sum(us.map((h) => h.hp));
  const now = (round) => ({ round, us: sum(us.map((h) => h.hp)) / usMax, them: sum(them.map((f) => f.hp)) / themMax });
  const points = [now(from)];
  const up = (side) => side.filter((x) => x.hp > 0.5);
  let rounds = 0;
  while (rounds < MOST_ROUNDS && up(us).length && up(them).length) {
    for (const h of up(us)) {
      const left = up(them).sort((a, b) => a.hp - b.hp);
      if (left.length) left[0].hp = Math.max(0, left[0].hp - (h.d ? heroHits(h.d, left[0].ac, rules) : foeHits(h.stat, left[0].ac, {}, { rules, by: 'ally' })).dealt);
    }
    for (const f of up(them)) {
      const stand = up(us);
      for (const h of stand) h.hp = Math.max(0, h.hp - foeHits(f.stat, h.ac, h.d?.saves, { rules, level: h.d?.level }).dealt / stand.length);
    }
    rounds += 1;
    points.push(now(from + rounds));
  }
  const won = !up(them).length;
  return { points, won, lost: !won && !up(us).length, rounds, costs: Math.max(0, Math.round(was - sum(us.map((h) => h.hp)))), usMax, themMax };
}

export function forecastWords(f) {
  if (!f.rounds) return f.won ? 'No foe is standing.' : 'Nobody is standing.';
  const n = `${f.rounds} more round${f.rounds === 1 ? '' : 's'}`;
  if (f.won) return `About ${n}, and it costs the party ${f.costs} hit points.`;
  return f.lost ? `The party falls in about ${n}. Have a way out ready.` : `Still going after ${n}. Something has to change.`;
}

/** Who hits whom, and how hard: a row for each hero against one foe. */
export const duels = (heroes, foe, rules = null) => heroes.map((h) => {
  const us = heroHits(h.d, foe.ac, rules);
  const them = foeHits(foe.stat, h.ac, h.d?.saves, { rules, level: h.d?.level });
  return { name: h.d.name, with: us.name, us: us.hit, dealt: us.dealt, them: them.hit, taken: them.dealt, act: them.name };
});

/** How hard these foes are for these levels, by the 2024 budget: { xp, word }. */
export const hardness = (foes, levels) => {
  const xp = sum(foes.map((f) => (Number(f.stat?.xp) || CR_XP[f.stat?.cr] || 0) * (f.count || 1)));
  return { xp, word: { low: 'Low', moderate: 'Moderate', high: 'High', 'beyond high': 'Past high' }[fightDifficulty(xp, levels)] || 'Not rated' };
};

/* ------------------------------------------------------------------ */
/* a scene, out of the words of its page                               */
/* ------------------------------------------------------------------ */

const IF = /^if (?!you\b)(.{4,160}?),\s*(?:then )?(.{6,})$/is;
const THEY = /\b(?:characters?|part(?:y|ies)|they|them|heroes|adventurers|players?|anyone|anybody|someone|somebody|nobody|no one)\b/i;
const TRAP = /\b(?:traps?|trapped|tripwire|trip wire|pressure plate|pit falls?|spiked pit|poison(?:ed)? needle|glyph of warding|deadfall)\b/i;
const WAVE = /\b(?:reinforcements?|second wave|alarm|join(?:s)? the (?:fight|fray|battle)|arrives? (?:in|after|on|at the)|after \d+ rounds?|(?:on|at the (?:start|end) of) (?:the )?(?:round|second|third|fourth))\b/i;
const WAY_OUT = /\b(?:surrenders?|flees?|flee|parley|negotiat\w+|brib\w+|retreats?|talked? (?:down|round|out)|peaceful\w*|avoid(?:s|ed)? (?:the |a )?(?:fight|combat)|let(?:s)? them (?:go|pass)|stops? fighting)\b/i;
const SHUT = /\b(?:locked|barred|sealed|secret door|hidden (?:door|passage|compartment|latch))\b/i;
const ROAD = /\b(?:\d+ miles|days? of travel|days?' (?:travel|journey|march|walk)|random encounters?|navigat\w+|get(?:s|ting)? lost|forced march)\b/i;
const SPEECH = /["“][^"“”]{12,}["”]/;

/** A trap's parts, and which of them the book leaves out. */
function trapOf(para) {
  const text = bare(para).trim();
  const checks = checksIn(para);
  const said = sentences(para);
  const spot = checks.find((c) => ['perception', 'investigation'].includes(c.ask.skill)) || null;
  const disarm = checks.find((c) => c !== spot && (c.ask.tool || /disarm|disable|jam/i.test(c.text))) || null;
  const save = checks.find((c) => c.ask.save) || null;
  const trigger = said.find((s) => /\b(?:steps?|opens?|touch(?:es)?|trigger(?:s|ed)?|sets? (?:it |off)|when|whenever|pull(?:s|ed)?)\b/i.test(s) && !/\bDC\b/.test(s)) || '';
  const harm = HARM.exec(text)?.[0] || '';
  return { text, spot, disarm, save, trigger, harm,
    missing: [!spot && 'spot', !disarm && 'disarm', !trigger && 'trigger', !(save || harm) && 'harm'].filter(Boolean) };
}

const runOf = (page) => (page?.run && typeof page.run === 'object' ? page.run : {});
/** What the DM kept for this scene. A damaged line is no line. */
export const linesOf = (page) => list(runOf(page).lines).filter((l) => l && typeof l === 'object' && isTab(l.tab) && str(l.text).trim());

const read = new WeakMap();       // a saved page is replaced and never changed, so one reading of it holds
/** Everything a tab can show of a page, out of its own words. */
export function sceneOf(page) {
  if (!read.has(page)) read.set(page, readScene(page));
  return read.get(page);
}

function readScene(page) {
  const parts = partsOf(page);
  const aloud = parts.filter((p) => p.as === 'read');
  const rest = parts.filter((p) => p.as !== 'read');
  const paras = rest.flatMap((p) => p.text.split(/\n{2,}/)).filter((p) => p.trim());
  const traps = paras.filter((p) => TRAP.test(p) && (checksIn(p).length || HARM.test(p) || /\btrap\b/i.test(p.slice(0, 80)))).map(trapOf).slice(0, 6);
  const inTraps = new Set(traps.flatMap((t) => [t.spot, t.disarm, t.save]).filter(Boolean).map((c) => JSON.stringify([c.ask, c.dc])));
  const text = paras.join('\n\n');
  const all = paras.flatMap(sentences);
  const checks = checksIn(text).filter((c) => !inTraps.has(JSON.stringify([c.ask, c.dc])));
  const ifs = all.map((s) => IF.exec(s)).filter((m) => m && THEY.test(m[1]) && !FAILED.test(m[1])).map((m) => ({ when: m[1].trim(), text: m[2].trim() }));
  const foes = foesOn(page);
  const fights = foes.filter((f) => !f.named);
  const waves = fights.length ? all.filter((s) => WAVE.test(s)) : [];
  const ways = fights.length ? all.filter((s) => WAY_OUT.test(s) && !waves.includes(s)) : [];
  const shut = all.filter((s) => SHUT.test(s));
  const people = [...new Set([...parts.map((p) => p.text).join('\n').matchAll(/\]\(people\/([^()[\] \n]+)\)/g)].map((m) => m[1]))];
  const road = ROAD.test(text) && /\b(?:travel|journey|road|trail|wilderness|sea|desert|march|miles)\b/i.test(text);
  const speech = SPEECH.test(text) || people.length > 0;
  const kind = fights.length ? 'fight' : road ? 'road' : speech ? 'talk' : 'explore';
  return { aloud, checks, traps, ifs: ifs.slice(0, 10), foes, fights, waves: waves.slice(0, 5), ways: ways.slice(0, 5), shut, people, road, kind,
    looks: rest.some((p) => /\bmap is on page\b/i.test(p.text)) };
}

const OPENS = { fight: 'combat', road: 'out', talk: 'talk', explore: 'out' };
/** The tab a scene opens on: what the DM chose, else by what is in it. */
export const opensOn = (page, scene = sceneOf(page)) => (isTab(runOf(page).opens) ? page.run.opens : OPENS[scene.kind]);

/* ------------------------------------------------------------------ */
/* what the book leaves open                                           */
/* ------------------------------------------------------------------ */

const gapId = (page, kind, about = '') => `gap-${longHash(`${page.id}\n${kind}\n${about}`)}`;
const short = (s, n = 90) => (s.length > n ? `${s.slice(0, n - 1).trimEnd()}...` : s);

/**
 * The gaps of a scene: [{ id, tab, kind, when, why, about }]. The id is made of
 * the page and what is missing, so a gap that was filled stays filled when the
 * page is read again.
 */
export function gapsOf(page, scene = sceneOf(page)) {
  const out = [];
  const gap = (tab, kind, when, why, about = '') => out.push({ id: gapId(page, kind, about), tab, kind, when, why, about });
  if (scene.fights.length) {
    if (!scene.ways.length) gap('combat', 'way-out', 'they do not want to fight', 'The book has no other way past these foes.');
    if (!scene.waves.length) gap('combat', 'turn', 'the fight is half over', 'The book does not say what changes in it.');
    gap('combat', 'lost', 'the party loses', 'The book does not say what happens then.');
  }
  for (const c of scene.checks) {
    if (!c.cost) gap('out', 'cost', `they fail the DC ${c.dc} ${askWords(c.ask)}${c.ask.save ? '' : ' check'}`, 'The book gives failing no cost.', JSON.stringify([c.ask, c.dc]));
  }
  scene.traps.forEach((t) => {
    const names = { spot: 'how it is seen', disarm: 'how it is made safe', trigger: 'what sets it off', harm: 'what it does' };
    if (t.missing.length) gap('out', `trap-${t.missing[0]}`, `they meet the trap: ${short(t.text.replace(/^traps?[.:]\s*/i, ''), 60)}`, `The book does not say ${t.missing.map((m) => names[m]).join(', or ')}.`, t.text.slice(0, 200));
  });
  // A door with a number beside it is a check, and that is found above.
  for (const s of scene.shut) if (!/\bDC \d/.test(s) && !/\bkey\b/i.test(s)) gap('out', 'shut', `they try it anyway: ${short(s, 70)}`, 'The book gives no number for it.', s);
  if (scene.road) gap('out', 'road', 'they lose the way', 'The book does not say what getting lost costs.');
  // A page of background is no scene, and has nothing to fill.
  if (!scene.ifs.length && !scene.fights.length && (scene.aloud.length || scene.checks.length || scene.traps.length)) gap('out', 'if', 'they do something else', 'The book has only one way through here.');
  if (scene.people.length) gap('talk', 'talk', 'they ask for more than the book has', 'The book does not say what these people would trade for it.');
  for (const x of noticedOf(page)) if (x.kept) out.push({ id: x.id, tab: HOLES[x.kind].tab, kind: x.kind, when: HOLES[x.kind].when, why: x.text, about: '' });
  return out;
}

/** What can be missing in the story itself, and the tab where it is felt. */
export const HOLES = {
  'hole-who': { tab: 'talk', name: 'Somebody without a name', when: 'they ask who that is' },
  'hole-door': { tab: 'out', name: 'A way that leads nowhere', when: 'they go that way' },
  'hole-thread': { tab: 'out', name: 'A thread without an end', when: 'they follow it up' },
};
/** What a model found missing here. A damaged one is none. */
export const noticedOf = (page) => list(page?.noticed).filter((x) => x && typeof x === 'object' && typeof x.id === 'string' && Object.hasOwn(HOLES, x.kind) && str(x.text).trim());
/** Of a model's word, so it waits until the DM keeps it. */
export const noticedWaits = (page) => noticedOf(page).filter((x) => !x.kept);

/** What is still open: not filled, and not left out. */
export function openGaps(page, scene = sceneOf(page)) {
  const have = new Set([...linesOf(page).map((l) => l.id), ...list(runOf(page).skip)]);
  return gapsOf(page, scene).filter((g) => !have.has(g.id));
}

// The app's own words, for when there is no model and no time. Three or four
// for each, so that two doors in a row are not the same door.
const OFFERS = {
  'way-out': ['Their leader will talk, if somebody lowers a weapon first. They want one thing the party carries, or knows.',
    'They are paid to stand here, and not enough to die. A quarter more than their wage and they look the other way.',
    'They have not seen the party yet. A group Stealth check, DC {dc}, and the party is past them. Failed: they start with the foes near.'],
  turn: ['The one who gives the orders falls back to a better place, and the others cover the way.',
    'Something in the room gives way: a light goes out, a stair falls, water comes in. Everybody has to move.',
    'Half of them are down. The rest try to get away, and one of them runs for help.'],
  lost: ['They are taken alive, and wake without their weapons. Whoever holds them wants something, and says so.',
    'They are left for dead. The foes have what they came for, and are a day ahead.',
    'Somebody drags them out. That somebody will ask for it back.'],
  cost: ['It works, but it takes ten minutes, and somebody hears it.', 'It works at a price: one of them loses 1 Hit Die or something they carry.',
    'It does not work, and that way is shut now. There is a longer one.', 'They get part of it, and one thing they believe is wrong. Say it as if it were true.'],
  shut: ['A Dexterity check with Thieves\' Tools, DC {dc}. Failed: it opens, and whoever is inside knows.',
    'A Strength (Athletics) check, DC {dc}. Failed: it opens on the second try, with noise.',
    'A Wisdom (Perception) check, DC {dc}, to find it. Without that, somebody here tells them for a favour.'],
  road: ['Half a day is gone, and one day\'s water. Then they know where they are.', 'They come out at a place that is not on their way. Something lives there.',
    'They find the road again by nightfall, with no time to make camp well. A short rest is all they get.'],
  if: ['Let it work, and let it take time. Move one counter on by one.', 'Somebody here saw them do it. That person comes to them later.',
    'It leads to the same place by another door. They come in where nobody is looking.'],
  talk: ['They would say more for a favour that costs the party a day.', 'They say it to one of the party alone, and ask that nobody else is told.',
    'They do not know, but they know who does, and that person does not like visitors.'],
  'hole-who': ['They have a plain name, and give it only when they are asked twice. Say the first one that comes to you, and write it down.',
    'Everybody here calls them by their trade. The real name is worth something to somebody.'],
  'hole-door': ['It goes ten steps and ends at a fall of rock. Somebody has been digging here, and has stopped.',
    'It leads back to a place they know, by a way nobody guards.'],
  'hole-thread': ['It ends with somebody they have met already. That person was hoping nobody would ask.',
    'It was settled before they came, and badly. One person here still pays for it.'],
  'trap-spot': ['A Wisdom (Perception) check, DC {dc}, or a passive score as high, shows a line too straight to be a crack.'],
  'trap-disarm': ['A Dexterity check with Thieves\' Tools, DC {dc}, makes it safe. Failed by 5 or more: it goes off.', 'Weight on it before anybody steps there sets it off with nobody near.'],
  'trap-trigger': ['It goes off for the first one through who weighs as much as a grown person.'],
  'trap-harm': ['A Dexterity save, DC {dc}, or {harm} piercing damage. Made: half as much.'],
};
// What the rules have a trap do that hurts and does not kill, by level.
const harmAt = (level) => (level >= 17 ? '10d10' : level >= 11 ? '4d10' : level >= 5 ? '2d10' : '1d10');

/** The app's own line for a gap. `n` counts on for another one. The same gap starts with the same line. */
export function offerFor(gap, { level = 1, n = 0 } = {}) {
  const all = OFFERS[gap.kind] || OFFERS.if;
  const start = parseInt(longHash(gap.id).replace(/[^0-9a-f]/gi, '').slice(0, 6) || '0', 16) || 0;
  return all[(start + n) % all.length].replace(/\{dc\}/g, String(usualDc(level))).replace(/\{harm\}/g, harmAt(level));
}

/* ------------------------------------------------------------------ */
/* writing it on the page                                              */
/* ------------------------------------------------------------------ */
// Each takes a page as it is saved now and returns it changed, for changePage().

const without = (all, id) => list(all).filter((x) => x?.id !== id);
const withRun = (page, patch) => ({ ...page, run: { ...runOf(page), ...patch } });
const cut = (s, n) => str(s).replace(/\s+/g, ' ').trim().slice(0, n);

/** Keep a line for a gap, or one of the DM's own. The draft it was made of goes. */
export const keepLine = (page, { id, tab, kind = 'if', when, text, by = 'dm' }) => {
  const line = { id, tab, kind, when: cut(when, 200), text: cut(text, 1200), by };
  if (!line.text || !isTab(tab)) return page;
  const at = list(runOf(page).lines).findIndex((l) => l?.id === id);
  const lines = at < 0 ? [...list(runOf(page).lines), line] : runOf(page).lines.map((l, i) => (i === at ? line : l));
  return { ...withRun(page, { lines, skip: list(runOf(page).skip).filter((x) => x !== id) }), drafts: without(page.drafts, id) };
};
export const dropLine = (page, id) => withRun(page, { lines: without(runOf(page).lines, id) });
/** The DM needs nothing there. */
export const skipGap = (page, id) => ({ ...withRun(page, { skip: [...list(runOf(page).skip).filter((x) => x !== id), id] }), drafts: without(page.drafts, id) });
export const unskipAll = (page) => withRun(page, { skip: [] });
export const setOpens = (page, tab) => withRun(page, { opens: isTab(tab) ? tab : null });
/** How many of each foe are in the fight, where the DM fitted it to the party. */
export const setCounts = (page, counts) => withRun(page, { counts });
export const withCounts = (page, foes) => {
  const own = runOf(page).counts;
  return own && typeof own === 'object' ? foes.map((f) => (Number.isInteger(own[f.id]) && own[f.id] >= 0 && own[f.id] <= 20 ? { id: f.id, count: own[f.id] } : f)) : foes;
};
const holeId = (page, kind, text) => `hole-${longHash(`${page.id}\n${kind}\n${cut(text, 300).toLowerCase()}`)}`;
/** What a model noticed: it waits beside what waits already. Of what waits the oldest goes when there is too much. What the DM kept stays. */
export const putNoticed = (page, found, made = null) => {
  const had = noticedOf(page);
  const mine = found.filter((x) => Object.hasOwn(HOLES, x.kind) && cut(x.text, 300)).map((x) => ({ id: holeId(page, x.kind, x.text), kind: x.kind, text: cut(x.text, 300), ...madeOf(made) }));
  const all = [...had, ...mine.filter((x, i) => ![...had, ...mine.slice(0, i)].some((h) => h.id === x.id))];
  const waits = all.filter((x) => !x.kept).slice(-MOST_NOTICED);
  return { ...page, noticed: all.filter((x) => x.kept || waits.includes(x)) };
};
const MOST_NOTICED = 20;
/**
 * `page` is `was` under another id: a copy. The ids of what is open are made of the page's, so they are worked
 * out anew, and what was filled, left out, drafted or noticed there stays so. The links in its words may
 * have changed with it, so the first gap of the one is the first of the other, and not the one with the same words.
 */
export function gapsMoved(was, page) {
  const to = new Map();
  const other = (x) => (to.has(x?.id) ? { ...x, id: to.get(x.id) } : x);
  const now = { ...page };
  const seen = noticedOf(page);
  noticedOf(was).forEach((x, i) => { if (x.id === holeId(was, x.kind, x.text)) to.set(x.id, holeId(page, seen[i].kind, seen[i].text)); });
  if (Array.isArray(page.noticed)) now.noticed = page.noticed.map(other);
  const mine = gapsOf(now);
  gapsOf(was).forEach((g, i) => { if (mine[i]?.kind === g.kind) to.set(g.id, mine[i].id); });
  if (Array.isArray(page.drafts)) now.drafts = page.drafts.map(other);
  const { lines, skip } = runOf(page);
  if (Array.isArray(lines) || Array.isArray(skip)) now.run = { ...page.run, ...(Array.isArray(lines) ? { lines: lines.map(other) } : {}), ...(Array.isArray(skip) ? { skip: skip.map((id) => to.get(id) || id) } : {}) };
  return now;
}
export const keepNoticed = (page, id) => ({ ...page, noticed: noticedOf(page).map((x) => (x.id === id ? { ...x, kept: true } : x)) });
export const dropNoticed = (page, id) => ({ ...page, noticed: without(noticedOf(page), id) });
export const draftsOf = (page) => list(page?.drafts).filter((d) => d && typeof d === 'object' && typeof d.id === 'string' && str(d.text).trim());
export const dropDraft = (page, id) => ({ ...page, drafts: without(page.drafts, id) });
/** What a model wrote, for gaps that are still open now. */
/** How a draft was made, to say beside it: which rung, in how long, for how much, and from what. `words` are what the DM typed for it, `on` the terms it was asked on. */
export const madeOf = (m) => (m && typeof m === 'object' ? { made: { rung: cut(m.rung, 60), from: cut(m.from, 200), ...(Number.isFinite(m.ms) ? { ms: m.ms } : {}),
  ...(Number.isFinite(m.cents) ? { cents: m.cents } : {}), ...(m.about ? { about: true } : {}), ...(m.words ? { words: cut(m.words, 400) } : {}), ...(m.on?.service ? { on: agreedOf(m.on) } : {}) } } : {});
const agreedOf = ({ rung, service, model, cents, paid }) => ({ rung: rung ? cut(rung, 20) : null, service: cut(service, 40), ...(model ? { model: cut(model, 200) } : {}), cents: cents ?? null, paid: paid === true });
export const putDrafts = (page, drafts, made = null) => {
  const open = new Set(openGaps(page).map((g) => g.id));
  const mine = drafts.filter((d) => open.has(d.id));
  return { ...page, drafts: [...list(page.drafts).filter((x) => !mine.some((d) => d.id === x?.id)), ...mine.map(({ id, text }) => ({ id, text: cut(text, 600), ...madeOf(made) }))] };
};

/* ------------------------------------------------------------------ */
/* a model                                                             */
/* ------------------------------------------------------------------ */

const MOST_TEXT = 9000;
export const DRAFT_MOST = 6;       // so many gaps in one question

/** All that stands on a page, for a model. */
export const wordsOf = (page) => partsOf(page).map((p) => bare(p.text)).join('\n\n').slice(0, MOST_TEXT);

/**
 * The question for one scene: { system, prompt, gaps }. It holds a page of the book, so it stays on this
 * computer until the DM lets books out (`book` in the catalogue). `form`: the answer is asked for as a form.
 */
export function draftAsk(page, gaps, { level = 1, about = '', form = false } = {}) {
  const mine = gaps.slice(0, DRAFT_MOST);
  const words = wordsOf(page);
  return { gaps: mine,
    system: 'You help a Dungeon Master get one scene of an adventure ready to play. Fill each numbered gap in one or two short sentences, said to the Dungeon Master. '
      + 'Use only people, places and things that are in the scene. Do not contradict it. Do not decide what the players do. '
      + `If you name a check, its Difficulty Class is ${usualDc(level)}. Name no hit points and no prices. `
      + (form ? 'Answer as JSON: {"lines": [{"gap": 1, "text": "..."}], "opens": "combat"}, with one line for each gap by its number. "opens" is "combat", "out" or "talk", for what the scene is mostly about.'
        : 'Answer with one line for each gap, starting with its number and a full stop. Then one last line: "OPENS: combat", "OPENS: out" or "OPENS: talk", for what the scene is mostly about.'),
    prompt: `${about ? `The adventure: ${cut(about, 300)}\n\n` : ''}THE SCENE: ${cut(page.name, 120)}\n${words}\n\nTHE GAPS\n${mine.map((g, i) => `${i + 1}. If ${g.when}: ${g.why}`).join('\n')}` };
}

// The numbers that are the app's or the book's to give, as they are written.
// The number stands right after the name, or after a few words that end in one that gives it:
// "DC 14", "the DC is 14", "the DC for the climb equals 14", "raise its hit points by 30".
const GIVES = String.raw`(?:(?:\s+(?!(?:and|or|but|then|if|when|while|who|that)\b)[^\s\d.,;:!?()]+){0,6}?\s+(?:of|to|is|are|was|be|at|by|equals?|becomes?|now|about|around|only))?\s*[:=(]?\s*`;
const NUMBERS = [['a DC', new RegExp(String.raw`\b(?:DCs?|difficulty class(?:es)?)\b${GIVES}(\d{1,3})\b`, 'gi')],
  ['hit points', new RegExp(String.raw`\b(\d[\d,]*)\s*(?:(?:more|extra|additional|temporary|fewer)\s+)?(?:hit points?|HP)\b|\b(?:hit points?|HP)\b${GIVES}(\d[\d,]*)`, 'gi')],
  ['a price', /\b(\d[\d,]*)\s*(?:(?:cp|sp|ep|gp|pp)\b|(?:copper|silver|electrum|gold|platinum)\b)/gi]];
const numbersIn = (text, how) => [...str(text).matchAll(how)].map((m) => ({ n: Number((m[1] || m[2]).replace(/,/g, '')), words: m[0].trim() }));

/**
 * The first DC, hit points or price in a draft that does not stand in what the
 * app or the book says: { kind, words }, or null. A model may word a thing. It
 * sets none of these. A number written out in letters is not seen.
 */
export function oddNumber(draft, known = '') {
  for (const [kind, how] of NUMBERS) {
    const have = new Set(numbersIn(known, how).map((x) => x.n));
    // Nobody's hit points are set by "drops to 0 hit points".
    const odd = numbersIn(draft, how).find((x) => !have.has(x.n) && !(x.n === 0 && kind === 'hit points'));
    if (odd) return { kind, words: odd.words };
  }
  return null;
}
/** Those numbers alone, in few words: ["DC 14", "200 gp"]. */
export const numbersSaid = (text) => [...new Set(NUMBERS.flatMap(([kind, how]) => numbersIn(text, how).map(({ n }) => (kind === 'a DC' ? `DC ${n}` : kind === 'a price' ? `${n} gp` : `${n} hit points`))))];
/** What a draft for this scene may say of them: what the page has, what the DM kept, and the usual DC. */
export const numbersOf = (page, level = 1) => [`DC ${usualDc(level)}`, page ? wordsOf(page) : '', ...linesOf(page).map((l) => l.text)].join('\n');

/** The lines of an answer that came as a form, by the number of their gap: [{ id, text }]. One for each gap, and no gap that was not asked about. */
export function linesFrom(lines, gaps) {
  const out = [];
  for (const l of list(lines)) {
    const gap = Number.isInteger(l?.gap) ? gaps[l.gap - 1] : null;
    if (gap && typeof l.text === 'string' && !out.some((d) => d.id === gap.id)) out.push({ id: gap.id, text: l.text });
  }
  return tidy(out);
}
const tidy = (drafts) => drafts.map((d) => ({ ...d, text: cut(d.text.replace(/\*\*/g, '').replace(/^\s*If [^:]{4,200}:\s*/, ''), 600) })).filter((d) => d.text.length > 7);

/** What came back, by gap: { drafts: [{ id, text }], opens }. What is not in the asked form is left out. */
export function readDraft(answer, gaps) {
  if (/^\s*(?:```(?:json)?\s*)?\{/.test(str(answer))) {
    try {
      const got = JSON.parse(str(answer).slice(answer.indexOf('{'), answer.lastIndexOf('}') + 1));
      return { drafts: linesFrom(got.lines, gaps), opens: ['combat', 'out', 'talk'].includes(got.opens) ? got.opens : null };
    } catch { return { drafts: [], opens: null }; }
  }
  const drafts = [];
  let opens = null;
  let now = null;
  for (const raw of str(answer).split(/\n+/)) {
    const line = raw.replace(/\*\*/g, '').trim();
    const o = /^opens:\s*(combat|out|talk)\b/i.exec(line);
    if (o) { opens = o[1].toLowerCase(); now = null; continue; }
    const m = /^(\d{1,2})[.):]\s*(.+)$/.exec(line);
    if (m) {
      const gap = gaps[Number(m[1]) - 1];
      now = gap && !drafts.some((d) => d.id === gap.id) ? { id: gap.id, text: m[2].trim() } : null;
      if (now) drafts.push(now);
    } else if (line && now) now.text = `${now.text} ${line}`;
  }
  return { drafts: tidy(drafts), opens };
}

/* ------------------------------------------------------------------ */
/* the whole campaign                                                  */
/* ------------------------------------------------------------------ */

export const screenOf = (campaign) => (campaign?.screen && typeof campaign.screen === 'object' ? campaign.screen : {});

/** The adventures of a campaign: the page each came in with, the newest last. */
export const adventuresIn = (pages) => pages.filter((p) => p.adventure && !p.within && !p.boxOf && !p._error)
  .sort((a, b) => str(a.createdAt).localeCompare(str(b.createdAt)));

/* ---- short headings ---- */

/** So few words are no scene of their own, and no more than so many are put in with one. */
const FEW = 90;
const MANY = 700;
const wordsOn = (page) => partsOf(page).reduce((n, p) => n + (p.text.match(/\S+/g) || []).length, 0);
/** What the DM did with it, or what stands in it, makes it a scene. */
const holdsNothing = (page) => { const s = sceneOf(page); return ![s.aloud, s.checks, s.traps, s.ifs, s.foes, s.waves, s.ways, s.shut, s.people].some((x) => x.length) && !s.road && !s.looks; };
/** "2. The Wheel", "Area B4": a place of the map, which the book sends people to by its number. */
const NUMBERED = /^(?:area |room )?[A-Z]{0,2}\d{1,3}[a-z]?(?:[.:)]|\s*$|\s+-)/i;
const untouched = (page) => !NUMBERED.test(page.name || '') && !page.run && !draftsOf(page).length && !list(page.noticed).length && !page.mapId && !list(page.foes).length && !wasChanged(page);

const joinedOf = new WeakMap();      // head -> { parts, page }: the same pages give the same scene, for much goes by that
function withParts(head, parts) {
  if (!parts.length) return head;
  const was = joinedOf.get(head);
  if (was && was.parts.length === parts.length && was.parts.every((p, i) => p === parts[i])) return was.page;
  const own = (p) => [{ id: `${p.id}:title`, text: `**${p.name || 'No name'}**`, who: 'dm' }, ...partsOf(p)].map((x) => ({ ...x, of: p.id }));
  const page = { ...head, parts: [...partsOf(head), ...parts.filter((p) => partsOf(p).length).flatMap(own)], foes: [...new Set([...list(head.foes), ...parts.flatMap((p) => list(p.foes))])], joined: parts };
  joinedOf.set(head, { parts, page });
  return page;
}

/**
 * An adventure book has a heading every few lines, and each of them came in as
 * a page. A short one with nothing in it to play is a part of the scene above
 * it, in the same chapter. The pages themselves are not touched, so the DM can
 * say otherwise at any time: page.run.joins. Of a scene made so, `joined` has
 * the pages that are in it.
 */
export function joinShort(pages) {
  const out = [];
  let full = 0;
  for (const page of pages) {
    const at = out.at(-1);
    const n = wordsOn(page);
    const said = runOf(page).joins;
    const deep = (page.depth ?? 1) > 1;       // a chapter begins a scene, unless the DM says otherwise
    if (at && (said === true || (deep && said !== false && page.adventure && n <= FEW && full + n <= MANY && untouched(page) && holdsNothing(page)))) { at.parts.push(page); full += n; } else { out.push({ head: page, parts: [] }); full = n; }
  }
  return out.map(({ head, parts }) => withParts(head, parts));
}
/** The scene that a page is played in: itself, or the one it was put in with. */
export const sceneWith = (scenes, id) => scenes.find((p) => p.id === id) || scenes.find((p) => p.joined?.some((x) => x.id === id)) || null;
/** Put it in with the scene above it, or let it stand alone. */
export const setJoins = (page, joins) => withRun(page, { joins });

/**
 * The scenes of the screen, in order: the parts of the adventure that is open,
 * or, where none came in, the DM's own places and lore.
 */
export function scenesIn(pages, rootId = null) {
  const roots = adventuresIn(pages);
  const root = roots.find((r) => r.id === rootId) || roots.at(-1) || null;
  if (rootId !== 'own' && root) {
    return { root, scenes: joinShort(pages.filter((p) => p.within === root.id && !p.boxOf && !p._error).sort((a, b) => (a.order ?? 0) - (b.order ?? 0) || a.id.localeCompare(b.id))) };
  }
  return { root: null, scenes: pages.filter((p) => ['lore', 'place'].includes(p.kind) && !p.adventure && !p._error)
    .sort((a, b) => str(a.createdAt).localeCompare(str(b.createdAt))) };
}

/** The chapter a scene is in: the last one above it that stands further out, up to depth 1. */
export function chapterOf(scenes, id) {
  let at = scenes.findIndex((p) => p.id === id);
  if (at < 0) return null;
  while (at > 0 && (scenes[at].depth ?? 1) > 1) at -= 1;
  return scenes[at];
}

/** How far it is ready: { book, app, dm, ai, open, waiting } over these pages. */
export function readiness(pages) {
  const n = { book: 0, app: 0, dm: 0, ai: 0, open: 0, waiting: 0 };
  for (const page of pages) {
    const s = sceneOf(page);
    n.book += s.checks.length + s.traps.length + s.ifs.length + s.waves.length + s.ways.length + s.fights.length + s.aloud.length;
    for (const l of linesOf(page)) n[['app', 'ai'].includes(l.by) ? l.by : 'dm'] += 1;
    const open = openGaps(page, s);
    n.open += open.length;
    n.waiting += draftsOf(page).filter((d) => open.some((g) => g.id === d.id)).length;
  }
  return n;
}

/* ---- on the road ---- */

/** Miles in a day, and what the pace does (SRD 5.2.1, Travel Pace). */
export const PACE = {
  fast: { name: 'Fast', miles: 30, says: 'Disadvantage on Perception, Survival and Stealth checks.' },
  normal: { name: 'Normal', miles: 24, says: 'Disadvantage on Stealth checks.' },
  slow: { name: 'Slow', miles: 18, says: 'Advantage on Perception and Survival checks.' },
};
const whole = (n, most) => held(Math.round(Number(n)) || 0, 0, most);
export function roadOf(campaign) {
  const r = screenOf(campaign).road;
  if (!r || typeof r !== 'object') return null;
  return { to: str(r.to), miles: whole(r.miles, 9999), done: whole(r.done, 9999), pace: Object.hasOwn(PACE, r.pace) ? r.pace : 'normal',
    water: whole(r.water, 999), food: whole(r.food, 999) };
}

/** How far it is, as a page says it: "60 miles". */
export const milesIn = (page) => Math.max(0, ...partsOf(page).flatMap((p) => [...bare(p.text).matchAll(/\b(\d{1,4}) miles\b/g)].map((m) => Number(m[1]))).filter((n) => n > 5));

/** One day on the road for so many heroes: the miles, and a day of water and food for each. `short` is what ran out. */
export function dayOnRoad(road, heroes) {
  const done = Math.min(road.miles, road.done + PACE[road.pace].miles);
  const short_ = [road.water < heroes && 'water', road.food < heroes && 'food'].filter(Boolean);
  return { road: { ...road, done, water: Math.max(0, road.water - heroes), food: Math.max(0, road.food - heroes) }, short: short_, there: done >= road.miles };
}

