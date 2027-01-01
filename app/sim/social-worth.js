/**
 * What a subclass is worth in a talk, for "Balance all" and the bench: a score
 * of its own beside the one of the fights, which it neither reads nor moves.
 *
 * The same hero is played with the subclass, with none, and with the one of the
 * rules that its class is measured against. What the hero brings to a roll is
 * what the sheet says (ownRoll() of core/scenes.js) and what the phone lays on
 * it unasked (talkHelps() of core/talkhelp.js), and every turn is resolve()
 * of the core/social.js that ships. So IT HOLDS NO RULE of a talk. The person
 * they face is the band's own (sim/social.js): neither for nor against, one
 * thing that moves them and one that puts them off.
 *
 * Two heroes are asked, for a gift can be wasted on one of them: one who was
 * trained in no skill for talks, and one trained in Persuasion and Insight, on
 * whom a second training is wasted and Expertise is not. The one it helps more
 * is what is told.
 *
 * Pure: the rules and the words of a talk are given to it.
 */

import { derive } from '../core/derive.js';
import { average, roll } from '../core/dice.js';
import { seededRng } from '../core/rng.js';
import { lift, ownRoll } from '../core/scenes.js';
import { openScene, resolve } from '../core/social.js';
import { enlivened } from '../core/featurecards.js';
import { inWords } from '../core/store.js';
import { talkHelps, withHelps } from '../core/talkhelp.js';
import { abilitiesAt } from './hero.js';
import { makeCharacter, ownClass, PRIORITY } from './newhero.js';
import { priorityOf, withClass, withOwnRules } from './ownhero.js';
import { WON } from './social.js';

export const LEVELS = [5, 11, 17];
/** Talks for each hero, level and way of playing. The same ones for all that are compared, so most of the luck falls out. */
export const TALKS = 2000;
/** Fewer wins in 100 than this are no difference anybody would notice, and near what the dice do. */
export const SMALL = 3;
/** This many times what being trained in Persuasion gives is called a lot, when the one of the rules gives less. A judgement and no measure. */
export const LOT = 1.5;

/** What a player picks when a feature lets them choose, for a hero who is to talk. */
const WISHES = ['persuasion', 'insight', 'deception', 'intimidation', 'performance', 'investigation', 'animal handling'];
const HEROES = { fresh: [], trained: ['persuasion', 'insight'] };
const NOBODY = 'npc-sim';

const asksOf = (rules) => Object.keys(rules.approaches).filter((id) => id !== 'probe');

/* ------------------------------------------------------------------ */
/* the hero                                                            */
/* ------------------------------------------------------------------ */

/** The sheet of this hero at `level`, with what the subclass lets them pick picked for talking. */
function sheetOf({ classId, subclassId, level, skills, sources, grows }) {
  const own = ownClass(classId, sources);
  const known = own ? withOwnRules(sources, own) : sources;
  const sub = own && (sources.homebrew || []).find((h) => h.id === subclassId);
  const hero = { ...makeCharacter(classId, subclassId, level, known), skills: [...skills], choices: {},
    abilities: abilitiesAt(own ? priorityOf(own, sub) : PRIORITY[classId], level, grows) };
  let sheet = derive(hero, known);
  if (!subclassId) return sheet;
  // The picks of the class are not the subclass's gift. Trained in all of them, for a class asks for Expertise only where there is a skill for it.
  const without = new Set(derive({ ...hero, skills: WISHES, classes: [{ ...hero.classes[0], subclass: null }] }, known).choices.map((c) => c.key));
  // One at a time, because one answer can open or close another.
  for (let n = 0; n < 30; n += 1) {
    let pick = null;
    for (const c of sheet.choices) {
      if (c.value || without.has(c.key)) continue;
      const key = WISHES.map((w) => c.options.find((o) => String(o.key).toLowerCase() === w)?.key).find(Boolean);
      if (key) { pick = [c.key, key]; break; }
    }
    if (!pick) break;
    hero.choices = { ...hero.choices, [pick[0]]: pick[1] };
    sheet = derive(hero, known);
  }
  return sheet;
}

/** How good a roll is, to choose between two of them: the average of the d20 and what is added. */
const worthOf = (r) => r.mod + 3.3 * (Number(r.up.length > 0) - Number(r.down.length > 0)) + r.dice.reduce((n, d) => n + (d.less ? -1 : 1) * average(d.dice), 0);

/**
 * A roll of this skill as the phone offers it: with what a feature always adds and takes nothing for. What holds
 * only sometimes, or has a price, waits for a tick there and is not in it.
 */
function rollOf(sheet, skill) {
  const own = ownRoll(sheet, skill);
  const { extra, ...roll } = withHelps(own, talkHelps(sheet, skill, own).filter((h) => h.on));
  return { ...roll, mod: roll.mod + extra.reduce((n, x) => n + x.n, 0) };
}

/** { approach: the best roll this sheet has for it }. */
export function rollsOf(sheet, rules) {
  return Object.fromEntries(Object.entries(rules.approaches).map(([id, a]) => {
    // A skill is written in small letters and with its space on the sheet too.
    const all = a.skills.map((s) => rollOf(sheet, s));
    return [id, all.reduce((x, y) => (worthOf(y) > worthOf(x) ? y : x))];
  }));
}

/* ------------------------------------------------------------------ */
/* the talks                                                           */
/* ------------------------------------------------------------------ */

function facing(seed, rules, rng) {
  const [moves, stops] = rng.shuffle(asksOf(rules));
  const ready = { id: `scn-${seed}`, state: 'ready', cast: [NOBODY], speaker: NOBODY, interest: 2, patience: 3,
    flat: false, simple: false, showInterest: false, helped: false, objections: [], facts: [], claims: [], turns: [] };
  return openScene(ready, { [NOBODY]: { id: NOBODY, name: 'Somebody', disposition: 0, social: { archetype: 'keeper', int: 10,
    motivations: [{ id: 'a1', text: 'What moves them', approach: moves, found: false }],
    pitfalls: [{ id: 'b1', text: 'What puts them off', approach: stops, found: false }] } } }, rules).scene;
}

/**
 * One talk: is it won? They stay with what works and leave what failed, as the
 * band's plain party does, and of what is open they take what they are best at.
 * With `probe` they find out first what moves the person.
 */
function talk(rolls, probe, seed, rules) {
  const rng = seededRng(seed);
  const [faces, mind] = [rng.stream('dice'), rng.stream('party')];
  let scene = facing(seed, rules, rng.stream('person'));
  let last = null;
  while (scene.interest < WON && scene.patience > 0) {
    const who = scene.people[scene.speaker];
    const known = who.motivations.find((m) => m.found);
    const met = who.pitfalls.filter((p) => p.found).map((p) => p.approach);
    const move = { id: null, heroId: 'hero-sim', approach: null, stance: 'sincere', find: null, token: null, help: false, claim: null, lean: null, attitude: null };
    if (probe && !known && scene.patience >= 2) Object.assign(move, { approach: 'probe', stance: 'guarded', find: 'motivation' });
    else if (known) move.approach = known.approach;
    else if (last?.won && !met.includes(last.approach)) move.approach = last.approach;
    else {
      const open = asksOf(rules).filter((id) => !met.includes(id) && !(last && !last.won && last.approach === id));
      const most = Math.max(...open.map((id) => worthOf(rolls[id])));
      move.approach = mind.pick(open.filter((id) => worthOf(rolls[id]) === most));
    }
    const own = rolls[move.approach];
    if (own.up.length || own.down.length) move.lean = { up: own.up, down: own.down };
    const dice = lift([faces.die(20), faces.die(20)], own);
    const added = own.dice.reduce((n, d) => n + (d.less ? -1 : 1) * roll(d.dice, { rng: faces }).total, 0);
    const out = resolve(scene, move, { dice, skill: own.mod, total: null, added }, { rules, off: [] });
    if (out.refused) throw new Error(`the hero was refused: ${out.refused}`);
    last = move.approach === 'probe' ? null : { approach: move.approach, won: out.result === 'won' || out.result === 'won5' };
    scene = out.scene;
  }
  return scene.interest >= WON;
}

/** Wins in 100 with these rolls, in whichever of the two ways goes better for this hero. */
export function winsWith(rolls, rules, n = TALKS) {
  return Math.max(...[false, true].map((probe) => {
    let wins = 0;
    for (let i = 0; i < n; i += 1) if (talk(rolls, probe, `worth:${i}`, rules)) wins += 1;
    return (100 * wins) / n;
  }));
}

/* ------------------------------------------------------------------ */
/* the score                                                           */
/* ------------------------------------------------------------------ */

/** Words that are about talking with somebody. What has them and moves no roll is named, and not counted. */
const SOCIAL = /\b(persuasion|deception|intimidation|insight|charisma checks?|(?:tell|telling|speak|speaking|hear)[^.]{0,30}\b(?:lies?|truth)|is lying)\b|ability checks?\b/i;

/** Wins by the rolls they were won with: every subclass of a class begins at the same hero. */
const played = new Map();
const mean = (list) => list.reduce((a, b) => a + b, 0) / list.length;

/**
 * `brew` has its effects (acceptSuggestions). `sources` are the rules of the
 * app, `own` the record of its class when that is one of the user's own,
 * `sibling` the id of the subclass of the rules it is measured against, `grows`
 * the `hero` of the test campaign, `rules` the words of a talk.
 *
 * @returns {{ gain: number, hero: 'fresh'|'trained', before: number, after: number, levels: Array, training: number,
 *   sibling: { name, gain }|null, left: string[], sometimes: string[] }}
 *   wins in 100, on average over LEVELS. `training` is what Persuasion gives the first hero, `left` the features
 *   that speak of talking and change no roll, `sometimes` those that wait for a tick, for they hold only now and then or have a price
 */
export async function socialWorth(asWritten, { sources: given, own = null, sibling = null, grows, rules, talks = TALKS, pause = null }) {
  const brew = enlivened(asWritten);
  const classId = own?.id || String(brew.class).toLowerCase();
  const base = own ? withClass(given, own) : given;
  const cls = base.classes.find((c) => c.id === classId);
  const bare = { ...base, homebrew: [] };
  // The same rolls win the same talks, so they are played once: a subclass with nothing for a talk costs none.
  const wins = async (rolls) => {
    const key = JSON.stringify([talks, rules.version ?? null, Object.values(rolls).map((r) => [r.mod, r.up.length > 0, r.down.length > 0, r.floor?.at || 0, r.dice.map((d) => [d.dice, d.less])])]);
    if (!played.has(key)) { await pause?.(); played.set(key, winsWith(rolls, rules, talks)); }
    return played.get(key);
  };
  const rolls = (level, skills, subclassId, sources) => rollsOf(sheetOf({ classId, subclassId, level, skills, sources, grows }), rules);
  const against = async (subclassId, sources) => {
    const all = [];
    for (const [hero, skills] of Object.entries(HEROES)) {
      const levels = [];
      for (const level of LEVELS) {
        // eslint-disable-next-line no-await-in-loop
        levels.push({ level, before: await wins(rolls(level, skills, null, bare)), after: await wins(rolls(level, skills, subclassId, sources)) });
      }
      const [before, after] = [mean(levels.map((x) => x.before)), mean(levels.map((x) => x.after))];
      all.push({ hero, levels, before, after, gain: after - before });
    }
    return all.reduce((x, y) => (Math.abs(y.gain) > Math.abs(x.gain) ? y : x));
  };
  const mine = await against(brew.id, { ...base, homebrew: [brew] });
  const beside = sibling && (cls?.subclasses || []).find((s) => s.id === sibling);
  const trained = [];
  // eslint-disable-next-line no-await-in-loop
  for (const level of LEVELS) trained.push(await wins(rolls(level, ['persuasion'], null, bare)) - await wins(rolls(level, [], null, bare)));
  const training = mean(trained);

  // A feature that speaks of talking, and without which every roll is as it was.
  const at = (sub) => JSON.stringify(Object.values(HEROES).map((skills) => rolls(20, skills, sub.id, { ...base, homebrew: [sub] })));
  const whole = at(brew);
  const left = (brew.features || []).filter((f) => SOCIAL.test(f.text || '')
    && at({ ...brew, features: brew.features.filter((x) => x !== f) }) === whole).map((f) => f.name);
  // What the phone offers beside a roll and does not tick by itself.
  const sheet = sheetOf({ classId, subclassId: brew.id, level: 20, skills: HEROES.fresh, sources: { ...base, homebrew: [brew] }, grows });
  // Half proficiency is in the numbers of the sheet already.
  const names = new Set(brew.features.filter((f) => !(f.effects || []).some((e) => e.type === 'half_proficiency')).map((f) => f.name));
  const sometimes = [...new Set(Object.values(rules.approaches).flatMap((a) => a.skills)
    .flatMap((s) => talkHelps(sheet, s, ownRoll(sheet, s)).filter((h) => !h.on && names.has(h.name)).map((h) => h.name)))];
  return { ...mine, training, sibling: beside ? { name: beside.name, gain: (await against(sibling, bare)).gain } : null, left: left.filter((name) => !sometimes.includes(name)), sometimes };
}

const round = (n) => Math.round(n);
const signed = (n) => `${round(n) > 0 ? '+' : ''}${round(n)}`;

/** 'none', 'small', 'some', 'lot' or 'worse': how much it does in a talk. */
export function sizeOf({ gain, training, sibling }) {
  if (gain === 0) return 'none';
  if (gain <= -SMALL) return 'worse';
  if (gain < SMALL) return 'small';
  return gain > training * LOT && gain > (sibling?.gain || 0) + SMALL ? 'lot' : 'some';
}

/** What is said of it: { size, words, more, warn }. `more` are the numbers level by level, null when nothing moved. */
export function worthWords(worth) {
  const { gain, before, after, levels, hero, training, sibling, left, sometimes = [] } = worth;
  const size = sizeOf(worth);
  const missed = left.length ? ` ${inWords(left)} ${left.length === 1 ? 'speaks' : 'speak'} of talking or of ability checks, and moved no roll here. So nothing is counted for it, and it may be worth something at the table.` : '';
  const now = sometimes.length ? ` ${inWords(sometimes)} ${sometimes.length === 1 ? 'is' : 'are'} offered beside a roll for the player to tick, so that is not counted.` : '';
  const beside = sibling && Math.abs(sibling.gain) >= SMALL ? ` ${sibling.name} gives ${signed(sibling.gain)}.` : '';
  if (size === 'none') return { size, more: null, warn: false, words: `In talks: nothing in it changes a roll.${now}${missed}${beside}` };
  const who = hero === 'fresh' ? 'a hero with no skill for talks' : 'a hero trained in Persuasion and Insight';
  const said = { worse: 'It makes them worse at talking.', small: 'That is no large difference.',
    some: `Being trained in Persuasion gives ${signed(training)}.`,
    lot: `That is a lot: being trained in Persuasion gives ${signed(training)}.` }[size];
  return { size, warn: size === 'lot' || size === 'worse',
    words: `In talks: ${who} wins ${round(after)} of 100 with it, and ${round(before)} without (${signed(gain)}). ${said}${beside}${now}${missed}`,
    more: levels.map((x) => `level ${x.level}: ${round(x.before)} to ${round(x.after)}`).join(', ') };
}
