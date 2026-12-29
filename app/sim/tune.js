/**
 * Auto-tune loop.
 *
 * Searches the numeric knobs inside an ingested homebrew subclass until it
 * sits within a target band of its SRD sibling, using paired seeds so dice and
 * policy cancel.
 *
 * Safety is structural, not procedural:
 *   - The source .html files are READ-ONLY inputs. Nothing here writes to them.
 *   - A tuned value is kept only when somebody presses "Keep this version", and
 *     then beside the number it was (homebrew/rules.js), so it can go back.
 *   - Every step is reversible because the original record is never mutated.
 *
 * Two guards carried over from earlier tuning work that produced flapping
 * knobs: a DEADBAND (ignore improvements smaller than the noise floor) and
 * TWO-CONSECUTIVE CONFIRMATION (a change must win twice on different seed sets
 * before it is accepted).
 */

import { derive } from '../core/derive.js';
import { makeCharacter } from './campaign.js';
import { inert, notWeighed, ruled } from './executable.js';
import { playFitted } from './fitted.js';
import { byOf, CAMPAIGN, rulesFor, WRITTEN } from './measured.js';
import { inFight, spentBy, unweighed } from './ownhero.js';
import { scoreWritten } from './written.js';

/** SRD sibling each homebrew subclass is measured against. */
export const SIBLING = {
  sorcerer: 'draconic-sorcery',
  monk: 'warrior-of-the-open-hand',
  fighter: 'champion',
  barbarian: 'path-of-the-berserker',
  rogue: 'thief',
  cleric: 'life-domain',
  druid: 'circle-of-the-land',
  paladin: 'oath-of-devotion',
  ranger: 'hunter',
  bard: 'college-of-lore',
  warlock: 'fiend-patron',
  wizard: 'evoker',
};

/* ------------------------------------------------------------------ */
/* knobs                                                               */
/* ------------------------------------------------------------------ */

const DICE_STEPS = ['1d4', '1d6', '1d8', '1d10', '1d12', '2d6', '2d8', '2d10', '3d8'];

/**
 * Enumerate the tunable numbers inside a homebrew record.
 * Each knob knows how to read, step and write its own value. A number that no
 * fight weighs is none of them: whatever it did to the balance would be chance.
 *
 * `holds(pool, level)` says how many uses a pool has when a feature of that
 * level is gained. No price is raised above it, for then nobody could pay it.
 * `campaign` says which campaign is asked what it weighs.
 */
export function findKnobs(brew, holds = () => 6, campaign = null) {
  const knobs = [];
  brew.features.forEach((f, fi) => {
    (f.effects || []).forEach((eff, ei) => {
      const at = { featureIndex: fi, effectIndex: ei, feature: f.name };

      if (eff.type === 'ac_formula' && typeof eff.base === 'number') {
        knobs.push({
          ...at, id: `${f.id}.ac_base`, path: 'base', kind: 'int',
          label: `${f.name}: unarmoured AC base`,
          get: (b) => b.features[fi].effects[ei].base,
          set: (b, v) => { b.features[fi].effects[ei].base = v; },
          steps: (v) => [v - 1, v + 1].filter((x) => x >= 8 && x <= 18),
        });
      }
      if (eff.type === 'unarmed_strike' && eff.die) {
        knobs.push({
          ...at, id: `${f.id}.unarmed_die`, path: 'die', kind: 'dice',
          label: `${f.name}: unarmed strike die`,
          get: (b) => b.features[fi].effects[ei].die,
          set: (b, v) => { b.features[fi].effects[ei].die = v; },
          steps: (v) => {
            const i = DICE_STEPS.indexOf(v);
            return i < 0 ? [] : [DICE_STEPS[i - 1], DICE_STEPS[i + 1]].filter(Boolean);
          },
        });
      }
      if (eff.type === 'damage_rider' && eff.dice) {
        knobs.push({
          ...at, id: `${f.id}.rider_dice`, path: 'dice', kind: 'dice',
          label: `${f.name}: bonus damage`,
          get: (b) => b.features[fi].effects[ei].dice,
          set: (b, v) => { b.features[fi].effects[ei].dice = v; },
          steps: (v) => {
            const i = DICE_STEPS.indexOf(v);
            return i < 0 ? [] : [DICE_STEPS[i - 1], DICE_STEPS[i + 1]].filter(Boolean);
          },
        });
      }
      if (eff.type === 'action_option' && eff.cost?.amount && inert(eff, null, campaign) !== 'all') {
        knobs.push({
          ...at, id: `${f.id}.cost`, path: 'cost.amount', kind: 'int',
          label: `${f.name}: resource cost`,
          get: (b) => b.features[fi].effects[ei].cost.amount,
          set: (b, v) => { b.features[fi].effects[ei].cost.amount = v; },
          steps: (v) => [v - 1, v + 1].filter((x) => x >= 1 && x <= 6 && (x < v || x <= holds(eff.cost.resource, f.level || 1))),
        });
      }
    });
  });
  return knobs;
}

/* ------------------------------------------------------------------ */
/* scoring                                                             */
/* ------------------------------------------------------------------ */

/**
 * How much of a difference in falls counts as one unit: 25 of 100 fights.
 * The same as in sim/bars.json v3; tests/test_balance_sign.py holds them together.
 */
export const FALL_SCALE = 0.25;

/**
 * Composite distance from the sibling: the average of damage and toughness.
 * Positive means stronger than the sibling, on both.
 *
 * Damage is compared RELATIVELY - stDpr sits around 8-25, comfortably away
 * from zero, so a percentage is meaningful.
 *
 * Toughness is how often the hero goes down, as a share of the fights, on a
 * scaled-absolute basis. It is not how often the party is wiped out: the fight
 * ends when the hero falls, so whoever falls early saves the party, and a hero
 * with resistance to weapons came out weaker than one without.
 *
 * Control is no part of it. No fight plays what a condition or a push does, so
 * all that could be counted was how often a button is pressed, and a bonus
 * action that does nothing at all made a subclass "121% over". What is left out
 * so is named beside the number (notWeighed in executable.js), and neither side
 * is played with it (fitted.js).
 *
 * All that is the first campaign. Two of the written one (written.js) have
 * measures of their own, and three parts: scoreWritten().
 */
export function score(mine, sib) {
  if (mine.hits !== undefined && sib.hits !== undefined) return scoreWritten(mine, sib);
  const rel = (a, b) => (b === 0 ? (a === 0 ? 0 : 1) : (a - b) / Math.abs(b));
  const dDmg = rel(mine.stDpr, sib.stDpr);
  const dSurv = -(mine.fallRate - sib.fallRate) / FALL_SCALE;
  const axes = { dDmg, dSurv };
  const rms = Math.sqrt((dDmg ** 2 + dSurv ** 2) / 2);
  return { axes, rms, composite: (dDmg + dSurv) / 2 };
}

/**
 * The word for a number: 'over', 'level' or 'under', and 'atleast' for one that
 * comes out under while something in it is not weighed that its neighbour has
 * not. What is missing could make up for it, so nobody may call that weak.
 */
export const wordOf = (composite, left = [], band = HOW.band) => (Math.abs(composite) <= band ? 'level'
  : composite > 0 ? 'over' : left?.length ? 'atleast' : 'under');

/**
 * What no fight weighs in a subclass of one of the standard classes and its
 * sibling has not, what is only in words among it: a number made stronger would
 * make up for just that. `book` is { spells, mechanics }, and `campaign` the
 * one that is asked, or its id; without it the first.
 */
export function leftOut(brew, sources, book = null, campaign = null) {
  const classId = String(brew.class || '').toLowerCase();
  const its = (sources.classes || []).find((c) => c.id === classId)?.subclasses?.find((s) => s.id === SIBLING[classId]);
  const beside = its && ruled(its, classId, sources.srdEffects);
  const named = notWeighed(brew, beside, book, campaign);
  return [...named, ...(book ? unweighed(brew, beside, book, campaign).filter((x) => !named.some((n) => n.name === x.name)) : [])];
}

/**
 * How a subclass is balanced, on the bench and in "Balance all" alike: another
 * number here would be another answer there.
 */
export const HOW = { band: rulesFor(CAMPAIGN).band, seeds: 6, maxRounds: 4, check: 12 };
/** The same by the written campaign: its dice say more, so the band is narrower. */
export const HOW_WRITTEN = { band: rulesFor(WRITTEN).band, deadband: rulesFor(WRITTEN).deadband, seeds: 12, maxRounds: 8, check: 24, stride: true };

/** Why a neighbour is refused. */
export const OTHER = 'The neighbour was measured in another test campaign, so nothing can be said beside it.';

/** Average metrics over a seed set. `pause` is waited for after each campaign. */
async function measure(cfg, seeds, pause = null) {
  const runs = [];
  for (const seed of seeds) {
    runs.push(playFitted({ ...cfg, seed }));
    // eslint-disable-next-line no-await-in-loop
    if (pause) await pause();
  }
  const mean = (k) => runs.reduce((n, r) => n + r.metrics[k], 0) / runs.length;
  const got = {
    stDpr: mean('stDpr'), dpr: mean('dpr'),
    fallRate: mean('fallRate'), wipeRate: mean('wipeRate'), cpa: mean('cpa'),
    downRate: mean('downRate'),
    ...(cfg.campaign ? { hits: mean('hits'), hurt: mean('hurt'), helps: mean('helps') } : {}),
  };
  runsOf.set(got, runs.slice(0, SURE));
  return got;
}

/** A feature is called idle when it changed no fight with any of the dice its answer comes from. */
const SURE = HOW_WRITTEN.seeds;
/** The campaigns behind some means. They are no part of an answer, which is kept. */
const runsOf = new WeakMap();
/** Those of the subclass as it is, out of what tune() gave back, for idleIn(). */
export const runsBehind = (answer) => runsOf.get(answer.baseline) || [];
/**
 * The features of a subclass that a fight could show and that changed nothing in any, by their place: an
 * armour class for whoever wears better armour, a rule whose moment never came. A feature is taken out,
 * its name with it, for some are played by their name, and the same dice are thrown again. What is idle stays
 * out while the next is tried, so of two that do the same thing one is at work. It costs a campaign for each
 * that is at work, more for one that is seldom felt, and SURE for each idle one.
 */
export async function idleIn({ brew, runs = [], sources, monsters, spells, mechanics, maxLevel = 20, campaign = null, pause = null }) {
  const book = { spells, mechanics, notCast: campaign?.notCast?.spells };
  const spent = spentBy(brew.features, book, campaign);
  const idle = [];
  const three = ({ metrics: m }) => JSON.stringify([m.hits, m.hurt, m.helps]);
  for (const [i, f] of brew.features.entries()) {
    const rules = (f.effects || []).filter((e) => e.type !== 'narrative_only');
    if (!rules.some((e) => inFight(e, spent, book, campaign))) continue;
    const less = { ...brew, features: brew.features.map((x, k) => (k === i || idle.includes(k) ? { ...x, name: `(${k + 1})`, effects: [] } : x)) };
    let same = runs.length > 0;
    for (let seed = 0; same && seed < Math.min(SURE, runs.length); seed += 1) {
      same = three(playFitted({ classId: String(brew.class).toLowerCase(), subclassId: brew.id, seed, maxLevel, monsters, spells, mechanics, campaign, sources: { ...sources, homebrew: [less] } })) === three(runs[seed]);
      // eslint-disable-next-line no-await-in-loop
      if (pause) await pause();
    }
    if (same) idle.push(i);
  }
  return idle;
}

/* ------------------------------------------------------------------ */
/* the loop                                                            */
/* ------------------------------------------------------------------ */

/**
 * Coordinate descent over one homebrew subclass's knobs.
 *
 * @param {object} cfg {brew, sources, monsters, spells, mechanics, band,
 *                      seeds, maxRounds, deadband, onProgress, measured, pause}
 *   `measured` is {mine, sibling, siblingB}, for a caller who has some of them
 *   already, at seeds 0 to seeds - 1 and, for siblingB, 1000 and on: a campaign
 *   with the same seed comes out the same. The answer has the sibling's back.
 *   `check` is how many campaigns more, from seed 2000 on, are played with the
 *   first numbers and with the last when any moved. The search chose its
 *   numbers by its own seeds, so only these say what the change is worth:
 *   { before, after } in the answer's `check`, and siblingC is theirs.
 *   `left` is what no fight weighs in it (leftOut), found here when it is not
 *   given. With something in it a number is never made stronger: it could be
 *   making up for just that.
 *   `pause` is waited for after each campaign, so that a page can draw. When it
 *   throws, the whole search ends with that.
 *   `campaign` is a written campaign (written.js); without it, the first one.
 *   What was measured by one says nothing beside what was by the other.
 */
export async function tune(cfg) {
  const {
    brew, sources, monsters, spells, mechanics,
    seeds = 10, maxRounds = 6, check = 0,
    maxLevel = 20, onProgress = () => {}, measured = null, pause = null, campaign = null, stride = false,
  } = cfg;
  const by = byOf(campaign);
  const { band = rulesFor(campaign).band, deadband = rulesFor(campaign).deadband } = cfg;

  const classId = String(brew.class || '').toLowerCase();
  // `against` names what a subclass of your own class is measured against, the
  // level of that class. Its numbers come in `measured`, and `levelAt(seeds)`
  // measures it at others (across.js).
  const siblingId = cfg.against || SIBLING[classId];
  if (!siblingId) throw new Error(`no SRD sibling known for class "${classId}"`);

  const seedSetA = Array.from({ length: seeds }, (_, i) => i);
  const seedSetB = Array.from({ length: seeds }, (_, i) => 1000 + i);

  const base = { sources, monsters, spells, mechanics, maxLevel, ...(campaign ? { campaign } : {}) };
  // Without the user's homebrew: a subclass of theirs may have the sibling's id.
  const measureSibling = cfg.levelAt || ((set) => measure({ ...base, sources: { ...sources, homebrew: [] }, classId, subclassId: siblingId }, set, pause));
  const sibling = measured?.sibling || await measureSibling(seedSetA);
  if (Boolean(campaign) !== (sibling.hits !== undefined)) throw new Error(OTHER);
  let siblingB = measured?.siblingB || null;      // the sibling never changes, so once is enough
  let siblingC = measured?.siblingC || null;

  // Work on a deep copy. The stored record is never mutated.
  let current = structuredClone(brew);
  const left = cfg.left || leftOut(brew, sources, { spells, mechanics, notCast: campaign?.notCast?.spells }, campaign);
  const withBrew = (b) => ({
    ...base,
    sources: { ...sources, homebrew: [...sources.homebrew.filter((h) => h.id !== b.id), b] },
    classId, subclassId: b.id,
  });

  // How much each pool holds at a level, by the sheet: its own pools and those of its class.
  const sheets = new Map();
  const holds = (pool, level) => {
    if (!sheets.has(level)) { const { sources: s } = withBrew(brew); sheets.set(level, derive(makeCharacter(classId, brew.id, level, s), s).resources); }
    return sheets.get(level).find((r) => r.name.toLowerCase() === String(pool).toLowerCase())?.max || 0;
  };

  // The search comes back to numbers it has tried: a step up, and then the step
  // down again. The same numbers with the same seeds are the same campaigns.
  const tried = new Map();
  const at = (b, set) => {
    const key = JSON.stringify([set[0], findKnobs(b, undefined, campaign).map((k) => k.get(b))]);
    if (!tried.has(key)) tried.set(key, measure(withBrew(b), set, pause));
    return tried.get(key);
  };

  let currentMetrics = measured?.mine || await at(current, seedSetA);
  let currentScore = score(currentMetrics, sibling);

  const history = [{
    round: 0, knob: null, from: null, to: null,
    metrics: currentMetrics, score: currentScore, accepted: true,
  }];
  const applied = [];
  let converged = false;
  let reason = '';

  for (let round = 1; round <= maxRounds; round += 1) {
    if (Math.abs(currentScore.composite) <= band) {
      converged = true;
      reason = `inside the +/-${(band * 100).toFixed(0)}% band`;
      break;
    }

    if (wordOf(currentScore.composite, left, band) === 'atleast') {
      reason = 'something in it is not weighed, so no number is made stronger to make up for it';
      break;
    }

    const knobs = findKnobs(current, holds, campaign);
    if (!knobs.length) { reason = 'no tunable knobs found'; break; }

    let best = null;
    for (const knob of knobs) {
      const from = knob.get(current);
      for (const next of knob.steps(from)) {
        // With `stride` the step behind the next one is tried as well: 2d6 to
        // 1d12 is half a point of damage, and the search would stop before it.
        for (let to = next, more = stride; to !== undefined; more = false) {
          const candidate = structuredClone(current);
          knob.set(candidate, to);
          // eslint-disable-next-line no-await-in-loop
          const m = await at(candidate, seedSetA);
          const sc = score(m, sibling);
          const gain = Math.abs(currentScore.composite) - Math.abs(sc.composite);
          onProgress({ round, knob: knob.label, from, to, gain });
          if (gain > deadband && (!best || gain > best.gain)) {
            best = { knob, from, to, candidate, metrics: m, score: sc, gain };
          }
          to = more ? knob.steps(to).find((x) => JSON.stringify(x) !== JSON.stringify(from)) : undefined;
        }
      }
    }

    if (!best) {
      reason = `no knob improved the composite by more than the ${deadband} deadband`;
      break;
    }

    // TWO-CONSECUTIVE CONFIRMATION on an independent seed set. A change that
    // only wins on the seeds it was selected with is a selection artifact.
    /* eslint-disable no-await-in-loop */
    const confirmMetrics = await at(best.candidate, seedSetB);
    siblingB ||= await measureSibling(seedSetB);
    const confirmScore = score(confirmMetrics, siblingB);
    const baselineB = score(await at(current, seedSetB), siblingB);
    /* eslint-enable no-await-in-loop */
    const confirmed = Math.abs(baselineB.composite)
      - Math.abs(confirmScore.composite) > deadband;

    history.push({
      round, knob: best.knob.label, knobId: best.knob.id,
      from: best.from, to: best.to,
      gain: best.gain, metrics: best.metrics, score: best.score,
      confirmed, accepted: confirmed,
    });

    if (!confirmed) {
      reason = `best change (${best.knob.label} ${best.from} -> ${best.to}) `
        + 'won on its selection seeds but not on an independent set - rejected';
      break;
    }

    current = best.candidate;
    currentMetrics = best.metrics;
    currentScore = best.score;
    applied.push({
      knob: best.knob.label, knobId: best.knob.id,
      from: best.from, to: best.to,
      at: { featureIndex: best.knob.featureIndex, effectIndex: best.knob.effectIndex, path: best.knob.path },
      compositeAfter: best.score.composite,
    });
  }

  if (!converged && !reason) reason = `hit the ${maxRounds}-round limit`;

  let checked = null;
  if (check && applied.length) {
    const seedSetC = Array.from({ length: check }, (_, i) => 2000 + i);
    siblingC ||= await measureSibling(seedSetC);
    checked = { before: score(await at(brew, seedSetC), siblingC).composite, after: score(await at(current, seedSetC), siblingC).composite };
  }

  return {
    brewId: brew.id, brewName: brew.name, classId, siblingId,
    band, seeds, deadband,
    sibling, siblingB, siblingC, check: checked, baseline: history[0].metrics, baselineScore: history[0].score,
    final: currentMetrics, finalScore: currentScore,
    converged, reason, applied, history, left, by,
    variant: current,
  };
}
