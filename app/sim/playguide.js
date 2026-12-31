/**
 * Play guide generator.
 *
 * The rule this module is built around: **every line of advice carries the
 * basis it came from**, and nothing is asserted that isn't measured or quoted.
 *
 *   measured    computed by the simulator on this specific subclass
 *   quoted      lifted verbatim from the brew's own text
 *   derived     a mechanical fact restated as a play implication
 *   comparative positioned against the corpus or the SRD sibling
 *
 * Without that discipline a "playstyle guide" degenerates into the same
 * paragraph for every subclass. If a section has no evidence, it is omitted
 * rather than padded.
 */

import { derive } from '../core/derive.js';
import { expectedDamage } from './engine.js';
import { makeCharacter } from './campaign.js';
import { playFitted } from './fitted.js';
import { leftOut, score, SIBLING, wordOf } from './tune.js';
import { AXES, project, nearest, axisGaps, FAR } from './vectors.js';
import { executableSplit, danglingCosts, notWeighedWords } from './executable.js';
import { byOf, inPoints, nameOf, rulesFor } from './measured.js';
import { inFight, spentBy } from './ownhero.js';

const TIERS = [
  { name: 'Tier 1', levels: [1, 4], at: 3 },
  { name: 'Tier 2', levels: [5, 10], at: 8 },
  { name: 'Tier 3', levels: [11, 16], at: 13 },
  { name: 'Tier 4', levels: [17, 20], at: 18 },
];

const insight = (basis, headline, detail, extra = {}) =>
  ({ basis, headline, detail, ...extra });

/* ------------------------------------------------------------------ */
/* combat - measured                                                   */
/* ------------------------------------------------------------------ */

/**
 * Build the character the guide reasons about.
 *
 * Uses the SAME constructor the simulator does, which means it gets the class's
 * starting kit. Rolling a bespoke character here with an empty inventory made
 * the guide advise a greataxe Barbarian to "lead with Unarmed Strike", because
 * a fist was the only weapon it owned.
 */
function characterAt(brew, level, sources) {
  return makeCharacter(brew.class, brew.id, level, sources);
}

/** Best opening action at each tier, by expected damage against a typical AC. */
function openings(brew, sources) {
  const out = [];
  for (const tier of TIERS) {
    const d = derive(characterAt(brew, tier.at, sources),
      { ...sources, homebrew: withBrew(sources, brew) });
    const ac = 12 + Math.floor(tier.at / 3);

    const options = d.attacks.map((a) => ({
      label: a.name,
      value: expectedDamage(a, ac) * (a.perAction || 1),
      swings: a.perAction || 1,
      kind: 'attack',
    }));
    for (const act of d.actions) {
      options.push({
        label: act.name,
        value: null,
        kind: 'feature',
        cost: act.cost ? `${act.cost.amount} ${act.cost.resource}` : 'free',
      });
    }
    if (!options.length) continue;

    const best = options.filter((o) => o.value !== null)
      .sort((a, b) => b.value - a.value)[0];
    const feature = options.find((o) => o.kind === 'feature');

    if (best) {
      out.push(insight(
        'measured',
        `${tier.name} (level ${tier.at}): lead with ${best.label}`,
        `About ${best.value.toFixed(1)} expected damage per action against AC ${ac}`
        + `${best.swings > 1 ? `, across ${best.swings} attacks` : ''}.`
        + (feature ? ` ${feature.label} is your bonus-action play (${feature.cost}).` : ''),
        { level: tier.at, expected: +best.value.toFixed(2) },
      ));
    }
  }
  return out;
}

/** Where the class jumps, and where it is thin, from per-level sim metrics. */
function powerCurve(runs) {
  const byLevel = {};
  for (const run of runs) {
    for (const lvl of run.perLevel) {
      byLevel[lvl.level] ||= { dmg: 0, actions: 0, falls: 0, encounters: 0 };
      // The written campaign names them otherwise: all that came off a foe, and the fights the hero went down in.
      byLevel[lvl.level].dmg += lvl.singleTargetDealt ?? lvl.dealt;
      byLevel[lvl.level].actions += lvl.pcActions ?? lvl.turns;
      byLevel[lvl.level].falls += lvl.fell ?? lvl.falls;
      byLevel[lvl.level].encounters += lvl.encounters ?? lvl.fights;
    }
  }
  const curve = Object.entries(byLevel).map(([lvl, v]) => ({
    level: Number(lvl),
    dpa: v.actions ? v.dmg / v.actions : 0,
    fallRate: v.encounters ? v.falls / v.encounters : 0,
  })).sort((a, b) => a.level - b.level);

  const out = [];
  let biggest = null;
  for (let i = 1; i < curve.length; i += 1) {
    const jump = curve[i].dpa - curve[i - 1].dpa;
    if (!biggest || jump > biggest.jump) {
      biggest = { level: curve[i].level, jump, from: curve[i - 1].dpa, to: curve[i].dpa };
    }
  }
  if (biggest && biggest.jump > 0.5) {
    out.push(insight(
      'measured',
      `Your biggest power spike is level ${biggest.level}`,
      `Damage per action goes from ${biggest.from.toFixed(1)} to `
      + `${biggest.to.toFixed(1)} - a jump of ${biggest.jump.toFixed(1)}. `
      + 'Worth planning a campaign beat around.',
      { level: biggest.level },
    ));
  }

  const risky = [...curve].sort((a, b) => b.fallRate - a.fallRate)[0];
  const usual = curve.reduce((n, c) => n + c.fallRate, 0) / Math.max(1, curve.length);
  if (risky && risky.fallRate - usual > 0.1) {
    out.push(insight(
      'measured',
      `Level ${risky.level} is where you are most fragile`,
      `You went down in ${Math.round(risky.fallRate * 100)} of 100 simulated fights at that level, `
      + `and in ${Math.round(usual * 100)} of 100 on the average of all levels. Bank a healing resource going in.`,
      { level: risky.level },
    ));
  }
  return out;
}

/** Resource economy across an adventuring day. */
function resourceEconomy(brew, sources, runs) {
  const out = [];
  const d = derive(characterAt(brew, 10, sources),
    { ...sources, homebrew: withBrew(sources, brew) });
  if (!d.resources.length) return out;

  const spends = runs.reduce((n, r) => n + (r.coverage.eventTypes?.resource_spent || 0), 0);
  const encounters = runs.reduce((n, r) => n + r.metrics.encounters, 0);

  for (const res of d.resources) {
    // The written campaign counts each pool by itself, over all twenty levels; the first one counts every spend alike.
    const spent = runs.every((r) => r.coverage.pools) ? runs.reduce((n, r) => n + (r.coverage.pools[res.name] || 0), 0) : spends;
    const perEncounter = encounters ? spent / encounters : 0;
    const runsDry = perEncounter > 0
      ? Math.max(1, Math.round(res.max / Math.max(0.1, perEncounter)))
      : null;
    out.push(insight(
      'measured',
      `${res.name}: ${res.max} at level 10, back on a ${res.recharge} rest`,
      perEncounter > 0
        ? `Simulation spends about ${perEncounter.toFixed(2)} per encounter, so you `
          + `run dry around encounter ${runsDry} of the day. `
          + (res.recharge === 'short'
            ? 'Short rests refill it, so push for them.'
            : 'Nothing refills it until a long rest - pace accordingly.')
        : 'The simulator never spent it. What it pays for is weighed in no fight, '
          + 'or does less than just attacking.',
      { resource: res.name, max: res.max },
    ));
  }
  return out;
}

/** What each feature is worth, from paired ablation. */
function featureValues(ablations) {
  const out = [];
  for (const a of ablations) {
    if (!a.detectable) continue;
    const worth = Math.abs(a.dDpr);
    out.push(insight(
      'measured',
      `${a.label.split(':').slice(1).join(':').trim() || a.label} is load-bearing`,
      `Removing it moves damage per action by ${a.dDpr.toFixed(2)} `
      + `(95% CI ${a.ciDpr[0].toFixed(2)} to ${a.ciDpr[1].toFixed(2)}). `
      + (worth > 2
        ? 'This is the feature the subclass is built on - protect the conditions it needs.'
        : 'A real but modest contribution.'),
      { delta: a.dDpr, ci: a.ciDpr },
    ));
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* roleplay - quoted and derived                                       */
/* ------------------------------------------------------------------ */

/** Mechanical facts that have obvious dramatic consequences. */
const DRAWBACK_PATTERNS = [
  {
    re: /counts? as (?:a )?(?:creature made of )?metal/i,
    headline: 'You are metal, and enemies can use that',
    detail: 'Heat Metal, rust, lightning, magnets - a clever DM has levers on '
      + 'you that other characters do not have. Play the dread rather than '
      + 'hiding it.',
  },
  {
    re: /disadvantage on (?:Dexterity \()?Stealth/i,
    headline: 'You are bad at being quiet',
    detail: 'Lean into it. A character who cannot sneak has to talk, bluff or '
      + 'smash, and that shapes every infiltration the party plans.',
  },
  {
    re: /no longer need to (?:eat|drink)|stopped? (?:eating|needing)/i,
    headline: 'You have stopped needing what people need',
    detail: 'Meals are social. A character who no longer eats has to decide '
      + 'whether to keep pretending - that is a quiet, recurring character beat.',
  },
  {
    re: /you (?:take|suffer)[^.]*damage[^.]*when you use/i,
    headline: 'Your power costs you something',
    detail: 'Self-damage is a dial for desperation. Save it for moments that '
      + 'should feel expensive.',
  },
  {
    re: /reduced? by 10 feet|Speed is reduced/i,
    headline: 'Sometimes you trade speed for safety',
    detail: 'Deciding when to slow down is a visible tactical choice at the '
      + 'table - narrate it.',
  },
];

function roleplay(brew) {
  const out = [];
  const allText = (brew.features || []).map((f) => f.text).join('\n');

  if (brew.flavor?.quote) {
    out.push(insight('quoted', 'Your character in one line',
      `"${brew.flavor.quote}" - the brew's own epigraph. Worth keeping on your `
      + 'sheet as a tone check.'));
  }
  for (const lede of (brew.flavor?.lede || []).slice(0, 2)) {
    if (lede.length > 60) {
      out.push(insight('quoted', 'The premise', lede));
    }
  }

  for (const table of brew.rollTables || []) {
    out.push(insight('quoted',
      `${table.name} is a roleplay engine, not just a mechanic`,
      `${table.entries.length} entries on a ${table.die}. Roll it in downtime as `
      + 'a story prompt, not only when the rules force it. Results like '
      + `"${(table.entries[0]?.text || '').slice(0, 90)}..." are scenes.`,
      { table: table.name, die: table.die }));
  }

  for (const p of DRAWBACK_PATTERNS) {
    if (p.re.test(allText)) {
      out.push(insight('derived', p.headline, p.detail));
    }
  }

  for (const f of brew.features || []) {
    for (const e of f.effects || []) {
      if (e.type === 'toggle') {
        out.push(insight('derived',
          `${e.name} is a decision you make every round`,
          `Switching between ${(e.options || []).map((o) => o.label).join(' and ')} `
          + 'is free and constant. Give it a physical tell - a hum, a pull on '
          + 'loose nails - so the table can read your state.',
          { toggle: e.key }));
      }
      if (e.type === 'trigger') {
        out.push(insight('derived',
          'Your bad rolls are everyone\'s entertainment',
          `A natural ${(e.natRange || [1]).join(' or ')} fires ${e.rollTable || 'your table'} `
          + 'automatically. Failure is your subclass\'s best moment, so play the '
          + 'fumble with commitment rather than apologising for it.'));
      }
    }
  }

  for (const note of (brew.designNotes || []).slice(0, 4)) {
    if (note.name === 'Open question') {
      out.push(insight('quoted', 'Worth asking your DM before session one',
        note.text));
    }
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* comparative                                                         */
/* ------------------------------------------------------------------ */

/** Nearest neighbours in the corpus on the measured vector. */
function comparative(metrics, sibling, corpus, brew, left, { cannot = null, thin = '', like = metrics, campaign = null } = {}) {
  if (cannot) return [insight('comparative', 'Cannot be measured', cannot)];
  const out = [];
  // A corpus entry can BE the SRD sibling (the Open5e Champion is the SRD
  // Champion). Comparing it to itself yields a confident "about the same on
  // every axis", which looks like a finding and is really a tautology.
  const selfCompare = sibling && (sibling.id === brew.id
    || String(sibling.name).toLowerCase() === String(brew.name).toLowerCase());

  if (selfCompare) {
    out.push(insight('comparative',
      'This IS the reference subclass for its class',
      `${brew.name} is the SRD baseline other ${brew.class} subclasses are `
      + 'measured against, so there is no meaningful comparison to draw here.'));
  } else if (sibling) {
    const s = score(metrics, sibling.metrics);
    const { band } = rulesFor(campaign);
    const near = Math.round(band * 100);
    const axis = (v, hi, lo) => (v > band ? hi : v < -band ? lo : 'about the same');
    out.push(insight('comparative',
      `Against ${sibling.name}, the SRD subclass for your class`,
      `Damage ${axis(s.axes.dDmg, 'higher', 'lower')}, `
      + `toughness ${axis(s.axes.dSurv, 'better', 'worse')}${'dCtl' in s.axes ? `, help for its friends ${axis(s.axes.dCtl, 'more', 'less')}` : ''}. `
      + `Measured in ${nameOf(byOf(campaign))}. `
      + `Composite ${s.composite >= 0 ? '+' : '-'}${inPoints(s.composite, band)}%, `
      + ({ level: `which is inside the ±${near}% band: no large difference was seen.`,
        atleast: 'without what is not weighed, so call it at least level and not weaker.' }[wordOf(s.composite, left, band)]
        || `which is outside the ±${near}% band - ${s.composite > 0 ? 'stronger' : 'weaker'} `
          + 'than the baseline by more than the band allows.')
      + [thin, notWeighedWords(left)].filter(Boolean).map((words) => ` ${words}`).join(''),
      { composite: s.composite, axes: s.axes, left }));
  }

  out.push(...playsLike(like, corpus, brew));
  return out;
}

/**
 * "Plays most like", on measured behaviour.
 *
 * The previous version compared effect COUNTS and returned the same three
 * neighbours for Path of the Dragon and for Champion - subclasses that play
 * nothing alike. It also took a raw Euclidean distance over axes on wildly
 * different scales, which made it a ranking by damage wearing a disguise.
 *
 * This projects into the corpus's own z-scored space and refuses to answer in
 * two cases where an answer would be worse than silence:
 *   - the nearest neighbour is FAR away: nothing resembles this, and naming
 *     the least-unlike thing would invent a resemblance;
 *   - the nearest neighbours are TIED at distance ~0: the simulator cannot
 *     tell them apart, which is a measurement limit, not a similarity.
 */
function playsLike(metrics, corpus, brew) {
  if (!corpus?.vectors?.length || !corpus.stats) return [];
  let vec;
  try {
    vec = project(metrics, corpus.stats);
  } catch (err) {
    // Say nothing rather than something wrong. The cached corpus was built
    // against a different axis set, so the honest answer is "rebuild it".
    return [insight('comparative',
      'Positioning unavailable',
      `The cached corpus vectors do not match the current axes (${err.message}). `
      + 'Rebuild them from the emulator page to restore "plays most like".')];
  }
  const near = nearest(vec, corpus.vectors, { k: 3, excludeId: brew.id });
  if (!near.length) return [];

  const meta = {
    neighbours: near.map((n) => ({ id: n.id, name: n.name, d: +n.distance.toFixed(2) })),
    corpusSize: corpus.vectors.length,
    axes: corpus.axes,
  };

  if (near[0].distance > FAR) {
    return [insight('comparative',
      'Nothing in the corpus plays much like this',
      `The closest of ${corpus.vectors.length} measured subclasses is `
      + `${near[0].name} (${near[0].class}), and it is still `
      + `${near[0].distance.toFixed(1)} standard deviations away. That is a `
      + 'genuinely unusual combination of damage, toughness and use of its actions - '
      + 'which is a compliment, but it also means nobody at the table will '
      + 'have a frame of reference for it.',
      meta)];
  }

  const tied = near.filter((n) => n.tied);
  if (tied.length) {
    return [insight('comparative',
      'The simulator cannot separate this from its neighbours',
      `${tied.map((n) => n.name).join(', ')} measure identically to this one. `
      + 'That is a limit of the instrument, not a statement that they play the '
      + 'same: whatever distinguishes them lives in mechanics the simulator '
      + 'does not execute - usually reactions, or the specific effect of a '
      + 'feature action rather than the fact that it has one.',
      meta)];
  }

  // How it differs from its nearest neighbour, so the comparison is useful
  // rather than just a name.
  const gaps = axisGaps(vec, near[0].vec);
  const top = gaps[0];
  const direction = top.gap > 0 ? 'more' : 'less';

  return [insight('comparative',
    'Plays most like',
    `${near.map((n) => `${n.name} (${n.class}, ${n.distance.toFixed(2)})`).join(', ')}. `
    + `Closest is ${near[0].name}; the biggest difference is ${top.label} - `
    + `this one has ${direction} of it. Distances are in standard deviations `
    + `across ${corpus.vectors.length} measured subclasses, so under 1.0 means `
    + 'genuinely similar. All of them were played in the first test campaign.',
    { ...meta, differsMostOn: top.axis })];
}

/* ------------------------------------------------------------------ */
/* driver                                                              */
/* ------------------------------------------------------------------ */

const withBrew = (sources, brew) =>
  [...(sources.homebrew || []).filter((h) => h.id !== brew.id), brew];

/** How it plays in the campaign the reference subclasses were measured in (vectors.js), and with as many dice. */
function likeOf(cfg) {
  const runs = Array.from({ length: 6 }, (_, seed) => playFitted({ ...cfg, seed }).metrics);
  return Object.fromEntries(AXES.map((k) => [k, runs.reduce((n, m) => n + m[k], 0) / runs.length]));
}

/**
 * Build the guide.
 *
 * @param {object} cfg {brew, sources, monsters, spells, mechanics, seeds,
 *                      ablations, corpus, runs, siblingRuns, compared, campaign}
 *   `campaign` is the written campaign that is played; without it, the first.
 *   What it plays most like is always looked for in the first, for that is where
 *   the reference subclasses were measured, and two campaigns are never compared.
 *   `runs` and `siblingRuns` are the campaigns of seeds 0 to seeds - 1, for a
 *   caller who has run them: the same seed gives the same campaign.
 *   `compared` when the caller has another measure to show beside the guide,
 *   as across.js is for a class of the user's own. `cannot` says why there is
 *   nothing to compare, and `thin` why the answer says little.
 */
export function buildGuide(cfg) {
  const {
    brew, sources, monsters, spells, mechanics,
    seeds = 8, ablations = [], corpus = null, maxLevel = 20, campaign = null,
  } = cfg;

  const srcs = { ...sources, homebrew: withBrew(sources, brew) };
  const base = { sources: srcs, monsters, spells, mechanics, maxLevel, ...(campaign ? { campaign } : {}) };

  const runs = cfg.runs || Array.from({ length: seeds }, (_, s) => playFitted({
    classId: brew.class, subclassId: brew.id, seed: s, ...base,
  }));
  const metricsOf = (list) => {
    const of = (k) => list.reduce((n, r) => n + r.metrics[k], 0) / list.length;
    return { stDpr: of('stDpr'), dpr: of('dpr'), fallRate: of('fallRate'), wipeRate: of('wipeRate'), cpa: of('cpa'), downRate: of('downRate'),
      ...(campaign ? { hits: of('hits'), hurt: of('hurt'), helps: of('helps') } : { dtpr: of('dtpr') }) };
  };
  // Must cover every axis in vectors.js AXES - a missing key projects to NaN,
  // and NaN sorts arbitrarily, so "plays most like" silently returns whatever
  // order the corpus happened to be in.
  const metrics = metricsOf(runs);
  const like = campaign && corpus?.vectors?.length ? likeOf({ ...base, campaign: null, classId: brew.class, subclassId: brew.id }) : metrics;

  // Sibling measured the same way, so the comparison is apples to apples.
  let sibling = null;
  const sibId = SIBLING[brew.class];
  if (sibId) {
    const sibRuns = cfg.siblingRuns || Array.from({ length: seeds }, (_, s) => playFitted({
      classId: brew.class, subclassId: sibId, seed: s, ...base,
    }));
    sibling = {
      id: sibId,
      name: (sources.classes.find((c) => c.id === brew.class)?.subclasses || [])
        .find((s) => s.id === sibId)?.name || sibId,
      metrics: metricsOf(sibRuns),
    };
  }

  const combat = [
    ...openings(brew, sources),
    ...powerCurve(runs),
    ...resourceEconomy(brew, sources, runs),
    ...featureValues(ablations),
  ];
  const rp = roleplay(brew);
  const book = { spells, mechanics, notCast: campaign?.notCast?.spells };
  const compare = comparative(metrics, sibling, corpus, brew, leftOut(brew, sources, book, campaign), { ...cfg, like });

  // Measured at a mid tier, where every feature but the capstone is online.
  const spent = campaign && spentBy(brew.features || [], book, campaign);
  const execution = executableSplit(brew, campaign ? (e) => e.type === 'resource' || inFight(e, spent, book, campaign) : null);
  const dangling = danglingCosts(
    derive(characterAt(brew, Math.min(maxLevel, 12), sources), srcs),
  );

  return {
    brewId: brew.id,
    brewName: brew.name,
    class: brew.class,
    generated: new Date().toISOString(),
    seeds,
    by: byOf(campaign),
    metrics,
    sibling,
    combat,
    roleplay: rp,
    comparative: compare,
    // So a reader can see how much of this is measurement versus reading.
    basisCounts: [...combat, ...rp, ...compare].reduce((acc, i) => {
      acc[i.basis] = (acc[i.basis] || 0) + 1;
      return acc;
    }, {}),
    // What the simulator ran versus what the mapper merely understood. These
    // are different numbers and quoting only the second one flatters the
    // result - a subclass whose mechanics are all reactions maps at 100% and
    // measures as a plain member of its class.
    execution,
    danglingCosts: dangling,
    // Stated rather than implied: this is what the guide could NOT tell you.
    limits: [
      combat.length === 0 && 'No combat advice: nothing measurable fired in simulation.',
      rp.length === 0 && 'No roleplay advice: the brew carries no flavour text or tables.',
      !sibling && !cfg.compared && 'The rules have no subclass of this class, so it is not compared with one.',
      !corpus?.vectors?.length
        && 'What it plays most like is not said: the reference subclasses were measured in an older way.',
      execution.counts.inert > 0
        && `${execution.counts.inert} mapped effect(s) the simulator does not run `
          + `(${Object.entries(execution.reasons).map(([t, why]) => `${t}: ${why}`)
            .join('; ') || Object.keys(execution.inert).join(', ')}). `
          + 'They are real at the table but invisible to every number here.',
      dangling.length > 0
        && `${dangling.map((d) => `"${d.action}" costs ${d.resource}`).join(', ')}, `
          + 'but nothing grants that resource - so it never fired in simulation. '
          + 'Either the subclass never says where the pool comes from, or the '
          + 'sentence that says so was not understood. Every number below '
          + 'excludes it.',
    ].filter(Boolean),
  };
}
