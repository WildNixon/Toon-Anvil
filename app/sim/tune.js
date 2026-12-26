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

import { runCampaign } from './campaign.js';
import { notWeighed, ruled } from './executable.js';
import { MEASURED_BY } from './measured.js';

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
 * Each knob knows how to read, step and write its own value.
 */
export function findKnobs(brew) {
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
      if (eff.type === 'action_option' && eff.cost?.amount) {
        knobs.push({
          ...at, id: `${f.id}.cost`, path: 'cost.amount', kind: 'int',
          label: `${f.name}: resource cost`,
          get: (b) => b.features[fi].effects[ei].cost.amount,
          set: (b, v) => { b.features[fi].effects[ei].cost.amount = v; },
          steps: (v) => [v - 1, v + 1].filter((x) => x >= 1 && x <= 6),
        });
      }
      if (eff.type === 'trigger' && Array.isArray(eff.natRange)) {
        knobs.push({
          ...at, id: `${f.id}.nat_range`, path: 'natRange', kind: 'range',
          label: `${f.name}: trigger range`,
          get: (b) => b.features[fi].effects[ei].natRange,
          set: (b, v) => { b.features[fi].effects[ei].natRange = v; },
          steps: (v) => {
            const hi = Math.max(...v);
            const out = [];
            if (hi > 1) out.push(Array.from({ length: hi - 1 }, (_, i) => i + 1));
            if (hi < 5) out.push(Array.from({ length: hi + 1 }, (_, i) => i + 1));
            return out;
          },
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
 * so is named beside the number (notWeighed in executable.js).
 */
export function score(mine, sib) {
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

/** What no fight weighs in a subclass of one of the standard classes and its sibling has not. */
export function leftOut(brew, sources) {
  const classId = String(brew.class || '').toLowerCase();
  const its = (sources.classes || []).find((c) => c.id === classId)?.subclasses?.find((s) => s.id === SIBLING[classId]);
  return notWeighed(brew, its && ruled(its, classId, sources.srdEffects));
}

/**
 * How a subclass is balanced, on the bench and in "Balance all" alike: another
 * number here would be another answer there.
 */
export const HOW = { band: 0.10, seeds: 6, maxRounds: 4, check: 12 };

/** Average metrics over a seed set. `pause` is waited for after each campaign. */
async function measure(cfg, seeds, pause = null) {
  const runs = [];
  for (const seed of seeds) {
    runs.push(runCampaign({ ...cfg, seed }));
    // eslint-disable-next-line no-await-in-loop
    if (pause) await pause();
  }
  const mean = (k) => runs.reduce((n, r) => n + r.metrics[k], 0) / runs.length;
  return {
    stDpr: mean('stDpr'), dpr: mean('dpr'),
    fallRate: mean('fallRate'), wipeRate: mean('wipeRate'), cpa: mean('cpa'),
    downRate: mean('downRate'),
  };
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
 */
export async function tune(cfg) {
  const {
    brew, sources, monsters, spells, mechanics,
    band = 0.10, seeds = 10, maxRounds = 6, deadband = 0.02, check = 0,
    maxLevel = 20, onProgress = () => {}, measured = null, pause = null,
  } = cfg;

  const classId = String(brew.class || '').toLowerCase();
  // `against` names what a subclass of your own class is measured against, the
  // level of that class. Its numbers come in `measured`, and `levelAt(seeds)`
  // measures it at others (across.js).
  const siblingId = cfg.against || SIBLING[classId];
  if (!siblingId) throw new Error(`no SRD sibling known for class "${classId}"`);

  const seedSetA = Array.from({ length: seeds }, (_, i) => i);
  const seedSetB = Array.from({ length: seeds }, (_, i) => 1000 + i);

  const base = { sources, monsters, spells, mechanics, maxLevel };
  // Without the user's homebrew: a subclass of theirs may have the sibling's id.
  const measureSibling = cfg.levelAt || ((set) => measure({ ...base, sources: { ...sources, homebrew: [] }, classId, subclassId: siblingId }, set, pause));
  const sibling = measured?.sibling || await measureSibling(seedSetA);
  let siblingB = measured?.siblingB || null;      // the sibling never changes, so once is enough
  let siblingC = measured?.siblingC || null;

  // Work on a deep copy. The stored record is never mutated.
  let current = structuredClone(brew);
  const left = cfg.left || leftOut(brew, sources);
  const withBrew = (b) => ({
    ...base,
    sources: { ...sources, homebrew: [...sources.homebrew.filter((h) => h.id !== b.id), b] },
    classId, subclassId: b.id,
  });

  // The search comes back to numbers it has tried: a step up, and then the step
  // down again. The same numbers with the same seeds are the same campaigns.
  const tried = new Map();
  const at = (b, set) => {
    const key = JSON.stringify([set[0], findKnobs(b).map((k) => k.get(b))]);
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

    const knobs = findKnobs(current);
    if (!knobs.length) { reason = 'no tunable knobs found'; break; }

    let best = null;
    for (const knob of knobs) {
      const from = knob.get(current);
      for (const to of knob.steps(from)) {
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
    converged, reason, applied, history, left, by: MEASURED_BY,
    variant: current,
  };
}
