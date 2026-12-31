/**
 * The rules of a talk: a social scene that is settled turn by turn.
 *
 * Every rule here is in foundry-gym/contracts/G5-artifacts.md, with its
 * amendments; the numbers in the parts of this file are the numbers of its
 * rules. Why they are what they are: docs/foundry/research/3.12-numbers.md.
 *
 * NOTHING HERE READS A STORE, A CLOCK OR A SCREEN, and nothing writes into
 * what it is given: a step gives back a new scene. The words and tables
 * (app/data/social.json) are handed in as `rules`, always last. What is
 * picked at random is picked from a text, so the same scene gives the same
 * answer on every device.
 *
 * WHAT IS IN HERE IS THE DM'S. A DC, a feeling, an objection nobody has said:
 * the server builds what a phone is sent, and no phone loads this file.
 */

import { seededRng } from './rng.js';

const held = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
const whole = Number.isInteger;
const list = (x) => (Array.isArray(x) ? x : []);
const some = (x) => list(x).length > 0;
const missing = (x) => x === undefined || x === null;
const blank = (x) => typeof x !== 'string' || x.trim() === '';

/** The four feelings. Suspicion stands beside them and is never under 0. */
export const AXES = ['trust', 'respect', 'fear', 'affection'];
/** In this order of equal ones the first is the strongest. */
const BY_STRENGTH = ['fear', 'suspicion', 'trust', 'respect', 'affection'];
const FINDS = ['motivation', 'pitfall', 'objection'];
/** What a step can change, and so what a step back puts back. */
const STEP = ['interest', 'patience', 'helped', 'objections', 'people', 'facts', 'claims', 'speaker'];
/** The extras a scene of one roll does without (rule "A simple scene"). */
const SIMPLE = ['approaches', 'stances', 'margins', 'probe', 'tokens', 'suspicion', 'objections'];
const TALKS_KEPT = 20;

/* ------------------------------------------------------------------ */
/* reading a scene                                                     */
/* ------------------------------------------------------------------ */

/**
 * The tags a token gets from its kind and its words, in the order of the file.
 * A word counts as it is, or with one `s` after it.
 */
export function tagsOf(kind, text, rules) {
  const words = new Set(String(text ?? '').toLowerCase().split(/[^a-z]+/));
  const own = list(rules.tokens[kind]?.tags);
  return Object.keys(rules.tags).filter((tag) => own.includes(tag)
    || rules.tags[tag].some((w) => words.has(w) || words.has(`${w}s`)));
}

/** Trust and Affection together. */
const warmth = (person) => held((person.trust || 0) + (person.affection || 0), -5, 5);

/** @returns {'friendly'|'indifferent'|'hostile'} */
export function attitudeOf(person) {
  const w = warmth(person);
  if (w >= 3) return 'friendly';
  return w <= -3 ? 'hostile' : 'indifferent';
}

/** The objections that were said and not answered, in the list's order. */
export const standing = (scene) => list(scene.objections).filter((o) => o.shown && !o.answered);
/** Those they hold back still. */
export const hidden = (scene) => list(scene.objections).filter((o) => !o.shown && !o.answered);
/** The clocks have run out. The scene stays live until the DM ends it. */
export const isOver = (scene) => scene.interest >= 5 || scene.patience <= 0;

/** Which parts of the rules are passed over for this scene. */
const without = (scene, off) => new Set([...list(off), ...(scene.simple ? SIMPLE : [])]);
const nextN = (scene) => (list(scene.turns).at(-1)?.n || 0) + 1;

/* ------------------------------------------------------------------ */
/* opening                                                             */
/* ------------------------------------------------------------------ */

/** The archetype of that name, or the careful keeper's. */
const kindOf = (id, rules) => (Object.hasOwn(rules.archetypes, id ?? '') ? id : 'keeper');

/** One person as they come into the scene, out of their record of `npcs`. */
function personIn(record, rules) {
  const social = record.social && typeof record.social === 'object' ? record.social : {};
  const archetype = kindOf(social.archetype, rules);
  const own = rules.archetypes[archetype];
  const read = (key) => list(social[key]).map((x) => ({ id: x.id, text: x.text, approach: x.approach, found: x.found === true }));
  const filled = (key, letter) => {
    const mine = read(key);
    return mine.length ? mine : own[key].map((x, i) => ({ id: `${letter}${i + 1}`, text: x.text, approach: x.approach, found: false }));
  };
  const motivations = filled('motivations', 'm');
  const moved = motivations.map((m) => m.approach);
  // The regard players can see decides how a talk starts; only how it is made up is remembered.
  const start = held(record.disposition || 0, -5, 5);
  const trust = held(start - (social.affection || 0), -5, 5);
  return {
    name: record.name, archetype, int: missing(social.int) ? 10 : social.int,
    trust, respect: social.respect || 0, fear: social.fear || 0, affection: start - trust, suspicion: social.suspicion || 0, start,
    motivations, pitfalls: filled('pitfalls', 'p').filter((p) => !moved.includes(p.approach)),
    gates: list(social.gates).map((g) => ({ id: g.id, axis: g.axis, at: g.at, text: g.text, open: false })),
    reply: null,
  };
}

/**
 * A ready scene goes live, with the people as they are now.
 *
 * @param {Object} persons  id to the record of `npcs`; one who is gone is not in it
 * @returns {{ scene, refused: null|'not_ready'|'nobody' }}
 */
export function openScene(scene, persons, rules) {
  if (scene.state !== 'ready') return { scene, refused: 'not_ready' };
  const cast = list(scene.cast).filter((id) => persons?.[id]);
  if (!cast.length) return { scene, refused: 'nobody' };
  const speaker = cast.includes(scene.speaker) ? scene.speaker : cast[0];
  const people = Object.fromEntries(cast.map((id) => [id, personIn(persons[id], rules)]));

  let objections = list(scene.objections).map((o) => ({ ...o, tags: list(o.tags), shown: o.shown === true, answered: o.answered === true }));
  if (!objections.length) {
    objections = rules.archetypes[people[speaker].archetype].objections
      .map((o, i) => ({ id: `o${i + 1}`, text: o.text, tags: [...o.tags], shown: false, answered: false }));
  }
  if (!objections.some((o) => o.shown)) objections[0].shown = true;
  if (scene.simple) objections = [];

  return { refused: null, scene: { ...scene, state: 'live', cast, speaker, people, objections,
    interest: scene.simple ? 3 : scene.interest ?? 2, patience: scene.simple ? 1 : scene.patience ?? 3,
    helped: scene.helped === true, facts: list(scene.facts), claims: list(scene.claims), turns: list(scene.turns),
    // One that was live before, and put back: its last step is not to be taken back out of this opening.
    ...(scene.before ? { before: null } : {}) } };
}

/* ------------------------------------------------------------------ */
/* a turn: before the dice                                             */
/* ------------------------------------------------------------------ */

/** What of the find is still to be found out. */
function leftToFind(scene, find) {
  if (find === 'objection') return hidden(scene);
  return list(scene.people[scene.speaker][`${find}s`]).filter((x) => !x.found);
}

/** Rule 2: the standing objection this token answers, or null. `answers` is the DM's word on it: an id, or false for none. */
function answeredBy(scene, token) {
  const open = standing(scene);
  if (!missing(token.answers)) return open.find((o) => o.id === token.answers) || null;
  return open.find((o) => list(o.tags).some((t) => list(token.tags).includes(t))) || null;
}

/** Rule 1, all of it but the dice. */
function refusal(scene, move, skip, rules) {
  if (scene.state !== 'live') return 'not_live';
  if (isOver(scene)) return 'over';
  const probe = move.approach === 'probe';
  if (!Object.hasOwn(rules.approaches, move.approach ?? '') || (probe && skip.has('probe'))) return 'approach';
  if (!Object.hasOwn(rules.stances, move.stance ?? '')) return 'stance';
  if (probe && !FINDS.includes(move.find)) return 'find';
  if (probe && !leftToFind(scene, move.find).length) return 'nothing_left';
  const token = skip.has('tokens') ? null : move.token;
  if (token && probe) return 'token_on_probe';
  if (token && list(scene.turns).some((t) => t.token && t.token.id === token.id)) return 'token_spent';
  if (move.help && scene.helped) return 'help_spent';
  return null;
}

/** Rules 3 and 4, as far as they go without dice. */
function target(scene, move, skip) {
  const who = scene.people[scene.speaker];
  const probe = move.approach === 'probe';
  const guarded = move.stance === 'guarded' && !skip.has('stances');
  const fits = (x) => x.approach === move.approach;
  const moves = skip.has('approaches') || probe ? [] : list(who.motivations).filter(fits);
  const known = moves.some((m) => m.found);
  const stumbled = moves.length > 0 && !known;
  const pitfall = !skip.has('approaches') && !probe && !moves.length && list(who.pitfalls).some(fits);
  const token = skip.has('tokens') ? null : move.token;

  const base = scene.flat ? 15 : Math.max(15, who.int || 0);
  const parts = [
    ['suspicion', skip.has('suspicion') ? 0 : who.suspicion || 0],
    ['guarded', probe && guarded ? -2 : 0],
    ['objection', !probe && !skip.has('objections') && standing(scene).length ? 2 : 0],
    ['motivation', known ? -5 : 0],
    ['stumbled', stumbled ? -2 : 0],
    ['pitfall', pitfall ? 2 : 0],
    ['token', token ? -2 : 0],
  ].filter(([, by]) => by !== 0).map(([why, by]) => ({ why, by }));

  // The 2024 rule: any number of reasons for and any number against is one plain die.
  const attitude = skip.has('attitude') ? 'indifferent'
    : ['friendly', 'indifferent', 'hostile'].includes(move.attitude) ? move.attitude : attitudeOf(who);
  const up = attitude === 'friendly' || !!move.help || some(move.lean?.up);
  const down = attitude === 'hostile' || some(move.lean?.down);
  return { base, parts, dc: parts.reduce((sum, p) => sum + p.by, base), known,
    mode: up === down ? 'flat' : up ? 'advantage' : 'disadvantage' };
}

/** Which of the four can come up at all, whatever the dice say. */
function canCome(move, skip) {
  if (move.approach === 'probe' || skip.has('margins')) return ['won', 'lost'];
  return move.stance === 'guarded' && !skip.has('stances') ? ['won', 'lost', 'lost5'] : ['won5', 'won', 'lost', 'lost5'];
}

/** Rule 5, the clocks and what is said and answered: what each result comes to, held to the ends of the clocks. */
function effect(scene, move, result, known, skip) {
  const probe = move.approach === 'probe';
  const stance = skip.has('stances') ? 'sincere' : move.stance;
  const open = skip.has('objections') ? [] : standing(scene);
  const back = skip.has('objections') ? [] : hidden(scene);
  const failed = result === 'lost' || result === 'lost5';
  const out = { interest: 0, patience: 0, suspicion: 0, answers: null, says: null };
  if (failed) {
    out.patience = stance === 'pressing' ? -2 : -1;
    if (result === 'lost5') {
      if (back.length) out.says = back[0].id;
      else out.interest = -1;
    }
    if (move.approach === 'deceive' && stance !== 'guarded' && !skip.has('suspicion')) out.suspicion = 2;
  } else if (probe) {
    if (move.find === 'objection') out.says = back[0]?.id ?? null;
  } else {
    out.interest = stance === 'pressing' && known ? 2 : 1;
    out.patience = result === 'won5' && !open.length ? 0 : -1;
    if (result === 'won5' && open.length) {
      out.answers = open[0].id;
      out.says = back[0]?.id ?? null;
    }
  }
  const step = (now, by, hi) => held(now + by, 0, hi) - now;
  const suspicion = scene.people[scene.speaker].suspicion || 0;
  return { ...out, interest: step(scene.interest, out.interest, 5), patience: step(scene.patience, out.patience, 5),
    suspicion: step(suspicion, out.suspicion, 5) };
}

/** Rule 2, the same for a token that matches. From Interest 3 on it takes them no further: somebody has to ask. */
function tokenEffect(scene, objection) {
  const early = scene.interest <= 2;
  return { interest: early ? 1 : 0, patience: 0, suspicion: 0, answers: objection.id,
    says: early ? hidden(scene)[0]?.id ?? null : null };
}

const NO_ROLL = { dc: null, base: null, parts: null, mode: null };

/**
 * What a move would come to, before anything is rolled.
 *
 * @returns {{ refused, dc, base, parts, mode, on }} `on` has for each result that
 *   can come up `{ interest, patience, suspicion, answers, says }`: what really changes
 */
export function preview(scene, move, rules) {
  const skip = without(scene);
  const refused = refusal(scene, move, skip, rules);
  if (refused) return { refused, ...NO_ROLL, on: null };
  const match = move.token && !skip.has('tokens') ? answeredBy(scene, move.token) : null;
  if (match) return { refused: null, ...NO_ROLL, on: { token: tokenEffect(scene, match) } };
  const { known, ...seen } = target(scene, move, skip);
  return { refused: null, ...seen,
    on: Object.fromEntries(canCome(move, skip).map((r) => [r, effect(scene, move, r, known, skip)])) };
}

/* ------------------------------------------------------------------ */
/* a turn: the dice, and what comes of them                            */
/* ------------------------------------------------------------------ */

/** Rule 1, the last of it. */
function diceAreSound(dice) {
  if (!missing(dice.total)) return whole(dice.total);
  const face = (d) => whole(d) && d >= 1 && d <= 20;
  return face(dice.dice?.[0]) && face(dice.dice?.[1]) && whole(dice.skill) && (missing(dice.added) || whole(dice.added));
}

/** Rule 4: the die that counts, the total, and by how much. */
function thrown(dice, mode, dc) {
  if (!missing(dice.total)) return { nat: null, total: dice.total, margin: dice.total - dc };
  const [a, b] = dice.dice;
  const nat = { advantage: Math.max(a, b), disadvantage: Math.min(a, b), flat: a }[mode];
  const total = nat + dice.skill + (dice.added || 0);
  return { nat, total, margin: total - dc };
}

/** Rule 7: a list of changes, one after the other, each held before the next. */
function felt(person, changes, warm = false) {
  const out = { ...person };
  for (const [axis, by] of Object.entries(changes || {})) {
    const twice = warm && by > 0 && (axis === 'trust' || axis === 'affection');
    out[axis] = held((out[axis] || 0) + (twice ? by * 2 : by), -5, 5);
  }
  return out;
}

/** Rule 8. A gate that opened stays open; the DM is told, and nothing else happens by itself. */
function gatesOf(person) {
  if (!some(person.gates)) return person;
  const at = (g) => {
    const x = person[g.axis] || 0;
    return (g.at > 0 && x >= g.at) || (g.at < 0 && x <= g.at);
  };
  return { ...person, gates: person.gates.map((g) => (!g.open && at(g) ? { ...g, open: true } : g)) };
}

/** Those two marks on the objections: one answered, one said. */
const marked = (objections, answers, says) => list(objections).map((o) => {
  if (o.id === answers) return { ...o, answered: true };
  return o.id === says ? { ...o, shown: true } : o;
});

const withPerson = (scene, id, person) => ({ ...scene, people: { ...scene.people, [id]: person } });

/** The clocks and the objections of `scene` after an effect, and the Suspicion of the one who speaks. */
function moved(scene, by) {
  const who = scene.people[scene.speaker];
  return withPerson({ ...scene, interest: scene.interest + by.interest, patience: scene.patience + by.patience,
    objections: by.answers || by.says ? marked(scene.objections, by.answers, by.says) : scene.objections },
  scene.speaker, { ...who, suspicion: (who.suspicion || 0) + by.suspicion });
}

/** The list for a result; five or more over reads the plain one when it has none of its own. */
const feelingsFor = (person, approach, result, rules) => {
  const lists = rules.archetypes[kindOf(person.archetype, rules)].feels[approach] || {};
  return lists[result] ?? (result === 'won5' ? lists.won : result === 'lost5' ? lists.lost : null);
};

/**
 * One move and its dice: rules 1 to 8. Nobody answers, and no line is written:
 * that is `playTurn()`. This is what the simulator plays with.
 *
 * @param {Object} dice  { dice: [a, b], skill, total, added }
 * @param {{ rules: Object, off?: string[] }} how  `off`: parts of the rules to pass over
 * @returns {{ scene, refused, result, nat, total, dc, base, parts, mode, margin }}
 */
export function resolve(scene, move, dice, { rules, off }) {
  const skip = without(scene, off);
  const nothing = { result: null, nat: null, total: null, ...NO_ROLL, margin: null };
  const refused = refusal(scene, move, skip, rules);
  if (refused) return { scene, refused, ...nothing };
  const n = nextN(scene);
  const token = skip.has('tokens') ? null : move.token || null;
  const done = (next, out) => ({ scene: withPerson(next, next.speaker, gatesOf(next.people[next.speaker])), refused: null, ...nothing, ...out });

  const match = token && !skip.has('objections') ? answeredBy(scene, token) : null;
  if (match) {
    const next = moved(scene, tokenEffect(scene, match));
    return done({ ...withPerson(next, next.speaker, felt(next.people[next.speaker], rules.tokens[token.kind]?.feel)),
      facts: [...list(scene.facts), { id: token.id, kind: token.kind, text: token.text, turn: n }] }, { result: 'token' });
  }

  if (!diceAreSound(dice || {})) return { scene, refused: 'dice', ...nothing };
  const { known, ...aim } = target(scene, move, skip);
  const roll = thrown(dice, aim.mode, aim.dc);
  const far = roll.margin >= 5 || roll.margin <= -5;
  const side = roll.margin >= 0 ? 'won' : 'lost';
  const result = far && canCome(move, skip).includes(`${side}5`) ? `${side}5` : side;

  let next = moved(scene, effect(scene, move, result, known, skip));
  let who = next.people[next.speaker];
  if (move.approach === 'probe') {
    if (result === 'won' && move.find !== 'objection') {
      const first = leftToFind(scene, move.find)[0];
      const key = `${move.find}s`;
      who = { ...who, [key]: who[key].map((x) => (x.id === first.id ? { ...x, found: true } : x)) };
    }
  } else if (!skip.has('approaches')) {
    const met = (xs) => (list(xs).some((x) => x.approach === move.approach && !x.found)
      ? xs.map((x) => (x.approach === move.approach ? { ...x, found: true } : x)) : xs);
    who = { ...who, motivations: met(who.motivations), pitfalls: met(who.pitfalls) };
    if (token) who = felt(who, rules.tokens[token.kind]?.feel);
    who = felt(who, feelingsFor(who, move.approach, result, rules), move.stance === 'sincere' && !skip.has('stances'));
  }
  next = withPerson(next, next.speaker, who);
  if (move.help) next.helped = true;
  if (move.approach === 'deceive' && side === 'won' && !blank(move.claim) && !skip.has('suspicion')) {
    next.claims = [...list(scene.claims), { id: `c${n}`, npcId: scene.speaker, text: move.claim, turn: n, caught: false }];
  }
  return done(next, { result, ...roll, ...aim });
}

/** The scene with one line more, and what it was before, for `takeBack()`. */
const written = (was, next, line) => ({ ...next, turns: [...list(was.turns), { n: nextN(was), ...line }],
  before: Object.fromEntries(STEP.map((k) => [k, was[k]])) });

/**
 * A whole turn: `resolve()`, then everybody in the cast answers (rule 9), and
 * the turn is written down (rule 10).
 */
export function playTurn(scene, move, dice, rules) {
  const out = resolve(scene, move, dice, { rules });
  if (out.refused) return out;
  const n = nextN(scene);
  const replies = {};
  const people = { ...out.scene.people };
  for (const id of out.scene.cast) {
    // Ranked on the scene as it is now, with the reply each gave last time.
    const seed = `${scene.id}:${n}:${id}`;
    const best = rankReplies(out.scene, id, seed, rules)[0].move;
    replies[id] = { move: best, cue: cueFor(out.scene, id, best, seed, rules) };
    people[id] = { ...people[id], reply: best };
  }
  const token = move.token && !scene.simple ? { id: move.token.id, kind: move.token.kind, text: move.token.text } : null;
  return { ...out, scene: written(scene, { ...out.scene, people }, {
    heroId: move.heroId ?? null, approach: move.approach, stance: move.stance, find: move.approach === 'probe' ? move.find : null,
    token, claim: move.approach === 'deceive' && !scene.simple && !blank(move.claim) ? move.claim : null,
    result: out.result, dc: out.dc, total: out.total, moveId: move.id ?? null, replies }) };
}

/* ------------------------------------------------------------------ */
/* by the DM's hand                                                    */
/* ------------------------------------------------------------------ */

const HAND = ['interest', 'patience', 'suspicion', 'feel', 'speaker', 'say', 'answer', 'find'];

/**
 * The DM changes the scene without a turn. All of `change` or none of it.
 *
 * @param {Object} change  { interest, patience, suspicion, feel: { axis: by }, speaker, say, answer, find }
 * @returns {{ scene, refused: null|'not_live'|'change' }}
 */
export function byHand(scene, change) {
  if (scene.state !== 'live') return { scene, refused: 'not_live' };
  const no = { scene, refused: 'change' };
  const asked = Object.entries(change || {}).filter(([, v]) => !missing(v));
  const want = Object.fromEntries(asked);
  if (asked.some(([k]) => !HAND.includes(k))) return no;
  if (['interest', 'patience', 'suspicion'].some((k) => k in want && !whole(want[k]))) return no;
  if ('feel' in want && Object.entries(want.feel).some(([axis, by]) => !AXES.includes(axis) || !whole(by))) return no;

  const first = scene.speaker;
  let next = { ...scene, interest: held(scene.interest + (want.interest || 0), 0, 5), patience: held(scene.patience + (want.patience || 0), 0, 5) };
  let who = felt(scene.people[first], want.feel);
  if (want.suspicion) who.suspicion = held((who.suspicion || 0) + want.suspicion, 0, 5);
  next = withPerson(next, first, who);
  if ('speaker' in want) {
    if (!list(scene.cast).includes(want.speaker) || !scene.people[want.speaker]) return no;
    next.speaker = want.speaker;
  }
  if ('say' in want) {
    if (!hidden(next).some((o) => o.id === want.say)) return no;
    next.objections = marked(next.objections, null, want.say);
  }
  if ('answer' in want) {
    if (!list(next.objections).some((o) => o.id === want.answer && !o.answered)) return no;
    const after = marked(next.objections, want.answer, null);
    next.objections = marked(after, null, hidden({ objections: after })[0]?.id ?? null);
  }
  if ('find' in want) {
    // Only the one who speaks by now: what another of the cast has is not there.
    who = next.people[next.speaker];
    const key = ['motivations', 'pitfalls'].find((k) => list(who[k]).some((x) => x.id === want.find));
    if (!key) return no;
    next = withPerson(next, next.speaker, { ...who, [key]: who[key].map((x) => (x.id === want.find ? { ...x, found: true } : x)) });
  }
  for (const id of new Set([first, next.speaker])) next = withPerson(next, id, gatesOf(next.people[id]));
  return { scene: written(scene, next, { hand: want }), refused: null };
}

/**
 * A fact that was shown makes a lie of something that was claimed before it.
 * The DM says so; no rule can read two sentences.
 *
 * @returns {{ scene, refused: null|'not_live'|'no_claim'|'caught'|'no_fact'|'earlier_fact' }}
 */
export function catchClaim(scene, claimId, factId) {
  const claim = list(scene.claims).find((c) => c.id === claimId);
  const fact = list(scene.facts).find((f) => f.id === factId);
  const refused = scene.state !== 'live' ? 'not_live' : !claim ? 'no_claim' : claim.caught ? 'caught'
    : !fact ? 'no_fact' : fact.turn > claim.turn ? null : 'earlier_fact';
  if (refused) return { scene, refused };
  const who = scene.people[claim.npcId];
  const next = withPerson(scene, claim.npcId, gatesOf({ ...who, suspicion: held((who.suspicion || 0) + 2, 0, 5) }));
  next.claims = scene.claims.map((c) => (c === claim ? { ...c, caught: true } : c));
  return { scene: written(scene, next, { hand: { claim: claimId, fact: factId } }), refused: null };
}

/**
 * The last step taken back: what a step can change is as it was, and all else
 * stays as it is now. The move of that turn waits again.
 *
 * @returns {{ scene, refused: null|'not_live'|'nothing_before' }}
 */
export function takeBack(scene) {
  if (scene.state !== 'live') return { scene, refused: 'not_live' };
  if (!scene.before || !some(scene.turns)) return { scene, refused: 'nothing_before' };
  const { moveId } = scene.turns.at(-1);
  const was = Object.fromEntries(STEP.map((k) => [k, scene.before[k]]));
  return { refused: null, scene: { ...scene, ...was, turns: scene.turns.slice(0, -1), before: null,
    ...(!missing(moveId) && scene.heard ? { heard: scene.heard.filter((h) => h.id !== moveId) } : {}) } };
}

/* ------------------------------------------------------------------ */
/* what they answer                                                    */
/* ------------------------------------------------------------------ */

const zone = (interest) => (interest <= 1 ? 0 : interest <= 3 ? 1 : 2);

/** Whether an answer can be given now. `when` is all of it; `or` is another way to the same. */
function possible(scene, move) {
  const holds = (when) => (missing(when.interest) || scene.interest >= when.interest)
    && (missing(when.interestMost) || scene.interest <= when.interestMost)
    && (missing(when.patienceMost) || scene.patience <= when.patienceMost)
    && (!when.clear || !standing(scene).length)
    && (!when.standing || standing(scene).length > 0);
  return !move.when || holds(move.when) || (!!move.or && holds(move.or));
}

/**
 * Every answer this person can give now, the likeliest first. They move no
 * clock and no feeling: they tell the DM how to play the next minute.
 *
 * @returns {{ move: string, score: number }[]}
 */
export function rankReplies(scene, npcId, seed, rules) {
  const who = scene.people[npcId];
  const kind = rules.archetypes[kindOf(who.archetype, rules)];
  const rng = seededRng(String(seed)).stream('reply');
  return Object.entries(rules.moves).filter(([, m]) => possible(scene, m)).map(([move, m]) => {
    const feel = AXES.reduce((sum, axis) => sum + (m.feel[axis] || 0) * (who[axis] || 0), 0);
    const score = 10 * kind.weights.goal * m.goal[zone(scene.interest)] + 2 * kind.weights.feel * feel
      - 2 * kind.weights.risk * m.cost * (who.suspicion || 0) + 10 * (kind.lean[move] || 0) - (who.reply === move ? 10 : 0);
    return { move, score: score + 0, draw: rng.float() };
  }).sort((a, b) => b.score - a.score || a.draw - b.draw).map(({ move, score }) => ({ move, score }));
}

/** The feeling that shows: `fear+`, `trust-`, or `none` when nothing is 2 from nothing. */
export function strongest(person) {
  let best = 'none';
  let far = 1;
  for (const axis of BY_STRENGTH) {
    const x = person[axis] || 0;
    if (Math.abs(x) > far) { far = Math.abs(x); best = `${axis}${x > 0 ? '+' : '-'}`; }
  }
  return best;
}

/** How much patience is left, in words. @returns {{ id: string, name: string }} */
export function bandOf(patience, rules) {
  const { id, name } = rules.patience.find((b) => patience >= b.from) || rules.patience.at(-1);
  return { id, name };
}

/** One line for the DM: how they look, what they do, and how long they will stay. */
export function cueFor(scene, npcId, move, seed, rules) {
  const rng = seededRng(String(seed)).stream('cue');
  const look = rng.pick(rules.looks[strongest(scene.people[npcId])]);
  const says = rng.pick(rules.moves[move].says);
  const close = rng.pick(rules.closes[bandOf(scene.patience, rules).id]);
  return `${look}. ${says[0].toUpperCase()}${says.slice(1)}, ${close}.`;
}

/* ------------------------------------------------------------------ */
/* the same line in other words                                        */
/* ------------------------------------------------------------------ */

/** So many letters of a line are kept with a turn. */
const CUE_LONG = 300;
const oneLine = (text) => String(text ?? '').trim().replace(/\s+/g, ' ');

/**
 * What a model on the DM's computer is asked, to say `cue` another way. It has
 * how the person feels, in words, and none of the DC, the clocks, or what they
 * have not said. tools/cue_trial.mjs asks the very same.
 */
export function cueAsk(scene, npcId, cue, rules) {
  const person = scene.people[npcId] || {};
  const feel = inWords(person);
  const kind = Object.hasOwn(rules.archetypes, person.archetype ?? '') ? rules.archetypes[person.archetype].name.toLowerCase() : 'stranger';
  return { system: 'You write short stage directions for a tabletop game master. No rules, no dice, no numbers.',
    prompt: `${person.name || 'Somebody'}, a ${kind} in a talk. They are: ${feel.mood}. ${feel.text} `
      + `What they do now: ${cue} Write that as one or two short lines for the game master to play them by.`,
    maxTokens: 120 };
}

/** The words as they are kept: one line that fits, with no half letter at its end. '' for none. */
export const cueKept = (text) => oneLine(text).slice(0, CUE_LONG).replace(/[\uD800-\uDBFF]$/, '');
/** Is there more of it than is kept? */
export const cueTooLong = (text) => oneLine(text).length > CUE_LONG;

const FAULTS = {
  empty: (t) => !t,
  number: (t) => /\d/.test(t),
  long: cueTooLong,
  thinking: (t) => /<\/?think/i.test(t),
  preface: (t) => /^\W*(sure|okay|ok)\b/i.test(t) || /^\W*here(['\u2019]s| is| are|:)/i.test(t) || /^[^,.;:!?]*:/.test(t),
  list: (t) => /^([-*]\s|\d+\.)/.test(t),
};
/**
 * What is wrong with an answer, for a person who reads many: 'empty', 'number',
 * 'long', 'thinking' (the model's own thoughts are in it), 'preface' ("Sure!",
 * or an opening that ends in a colon), 'list'. A guide and no judge: a fair
 * line may have a colon of its own.
 */
export const cueFaults = (text) => Object.keys(FAULTS).filter((f) => FAULTS[f](oneLine(text)));

/* ------------------------------------------------------------------ */
/* the end                                                             */
/* ------------------------------------------------------------------ */

/**
 * How a scene ends, and what goes with it. Nothing is saved here, so asking
 * costs nothing: the DM's card shows this before it is pressed.
 *
 * @param {{ how: 'over'|'stopped', deal: ?number, faction: ?string, who: ?string }} end
 *   `who` is the name the rumour may use
 * @returns {{ refused, scene, by, faction, rumour }} `by`: person to -1, 0 or 1
 */
export function endOf(scene, { how, deal = null, faction = null, who = null } = {}, rules) {
  if (scene.state !== 'live') return { refused: 'not_live', scene, by: null, faction: null, rumour: null };
  // A scene of one roll is a yes or a no, and nothing between.
  const own = scene.simple ? (scene.interest >= 4 ? 4 : 1) : scene.interest;
  const step = whole(deal) && rules.deals[deal] ? deal : own;
  const { id, faction: standingBy } = rules.deals[step];
  const by = {};
  for (const npc of scene.cast) {
    const person = scene.people[npc];
    const change = warmth(person) - (person.start || 0);
    by[npc] = change >= 2 ? 1 : change <= -2 ? -1 : 0;
    if (!by[npc] && npc === scene.speaker) by[npc] = step === 0 ? -1 : step === 5 ? 1 : 0;
  }
  const line = seededRng(`${scene.id}:end`).stream('rumour').pick(rules.rumours[id]);
  return { refused: null, scene: { ...scene, state: 'done', end: { how, deal: step, id } }, by,
    faction: faction && standingBy ? { id: faction, by: standingBy } : null,
    rumour: line.split('{who}').join(blank(who) ? 'somebody' : who) };
}

/**
 * A person's record after a talk: their regard, how they feel, what was found
 * out. A talk that is written already changes nothing. One that is older than
 * another written there is late: their feelings are the newer talk's.
 */
export function settlePerson(record, scene, by) {
  const person = scene.people?.[record.id];
  const social = record.social && typeof record.social === 'object' ? record.social : {};
  const talks = list(social.talks);
  if (!person || talks.some((t) => t.id === scene.id)) return record;
  const at = scene.liveAt ?? null;
  const late = talks.some((t) => t.at > at);
  const found = (key) => {
    const mine = list(social[key]);
    const now = list(person[key]);
    if (!mine.length) return now.some((x) => x.found) ? { [key]: now.map((x) => ({ ...x })) } : {};
    const known = new Set(now.filter((x) => x.found).map((x) => x.id));
    return { [key]: mine.map((x) => (known.has(x.id) ? { ...x, found: true } : x)) };
  };
  const feelings = late ? {} : Object.fromEntries([...AXES, 'suspicion'].map((k) => [k, person[k] || 0]));
  const d = record.disposition || 0;
  const regard = by > 0 ? { disposition: Math.max(d, Math.min(5, d + 1)) } : by < 0 ? { disposition: Math.min(d, Math.max(-5, d - 1)) } : {};
  return { ...record, ...regard, social: { ...social, ...feelings, ...found('motivations'), ...found('pitfalls'),
    talks: [...talks, { id: scene.id, at }].slice(-TALKS_KEPT) } };
}

/* ------------------------------------------------------------------ */
/* words for the DM, and the DM's words                                */
/* ------------------------------------------------------------------ */

const MOODS = { friendly: 'Friendly', indifferent: 'Neither for nor against you', hostile: 'Hostile' };
const FEELS = {
  trust: ['trusting', 'distrustful'], respect: ['respectful', 'scornful'], fear: ['afraid', 'unafraid'],
  affection: ['fond of you', 'cold to you'], suspicion: ['suspicious', 'suspicious'],
};

/**
 * How they feel, in words. No feeling is ever a number on a screen.
 *
 * @returns {{ mood: string, feelings: string[], text: string }} `feelings` has one
 *   for each that is not 0, the strongest first; `text` is the sentence made of them
 */
export function inWords(person) {
  const feelings = BY_STRENGTH.map((axis) => ({ axis, x: person[axis] || 0 })).filter(({ x }) => x)
    .sort((a, b) => Math.abs(b.x) - Math.abs(a.x))
    .map(({ axis, x }) => `${Math.abs(x) <= 2 ? 'a little ' : Math.abs(x) >= 5 ? 'deeply ' : ''}${FEELS[axis][x > 0 ? 0 : 1]}`);
  const said = feelings.join(', ');
  return { mood: MOODS[attitudeOf(person)], feelings,
    text: said ? `${said[0].toUpperCase()}${said.slice(1)}.` : 'Nothing yet to read in them.' };
}

const NOT_UNDERSTOOD = 'That was not understood. Try: appeal 17, or patience -1.';
const NUDGES = { warmer: { affection: 1 }, colder: { affection: -1 }, afraid: { fear: 1 }, calmer: { fear: -1 } };

/**
 * One line of shorthand. It only reads; the panel acts. It gives one of
 *
 *     { do: 'turn', approach, stance, find, total }   stance null: the one that is picked
 *     { do: 'stance', stance }
 *     { do: 'token', kind, text, tags }
 *     { do: 'hand', change }                          as `byHand()` takes it
 *     { do: 'back' }    { do: 'end', deal }           deal null: none was said
 *     { why }                                         a sentence for the DM
 */
export function readShort(text, scene, rules) {
  const typed = String(text ?? '').replace(/_/g, ' ').trim().replace(/\s+/g, ' ');
  const words = typed.toLowerCase().split(' ');
  const [first, second] = words;
  const no = { why: NOT_UNDERSTOOD };
  const number = (w) => (/^[+-]?\d{1,3}$/.test(w ?? '') ? Number(w) + 0 : null);
  const alone = words.length === 1;

  if (alone && first === 'back') return { do: 'back' };
  if (alone && Object.hasOwn(NUDGES, first)) return { do: 'hand', change: { feel: { ...NUDGES[first] } } };
  if (first === 'end') {
    if (alone) return { do: 'end', deal: null };
    return words.length === 2 && /^[0-5]$/.test(second) ? { do: 'end', deal: Number(second) } : no;
  }
  if (first === '+token') {
    const kind = Object.hasOwn(rules.tokens, second ?? '') ? second : null;
    const rest = typed.split(' ').slice(kind ? 2 : 1).join(' ');
    return rest ? { do: 'token', kind: kind || 'evidence', text: rest, tags: tagsOf(kind || 'evidence', rest, rules) } : no;
  }
  if (first === 'stance') return words.length === 2 && Object.hasOwn(rules.stances, second) ? { do: 'stance', stance: second } : no;
  if (['interest', 'patience', 'suspicion'].includes(first)) {
    const by = words.length === 2 ? number(second) : null;
    return by ? { do: 'hand', change: { [first]: by } } : no;
  }
  if (first === 'answer' || first === 'say') {
    const o = words.length === 2 && /^\d$/.test(second) ? list(scene?.objections)[Number(second) - 1] : null;
    if (!o) return no;
    if (o.answered) return { why: 'That one is answered already.' };
    if (first === 'say' && o.shown) return { why: 'They have said that already.' };
    return { do: 'hand', change: { [first]: o.id } };
  }

  // A turn: the way first, then the manner and what a Probe is after in any order, and the total last.
  const rest = first === 'present' ? words.slice(1) : words;
  const approach = Object.hasOwn(rules.approaches, rest[0]) ? rest[0] : null;
  const total = rest.length > 1 ? number(rest.at(-1)) : null;
  if (!approach || total === null) return no;
  const between = rest.slice(1, -1);
  const stance = between.find((w) => Object.hasOwn(rules.stances, w)) ?? null;
  const find = approach === 'probe' ? between.find((w) => FINDS.includes(w)) ?? null : null;
  if (between.length !== (stance ? 1 : 0) + (find ? 1 : 0)) return no;
  if (approach === 'probe' && !find) return { why: 'What is the Probe after? Try: probe motivation 14.' };
  return { do: 'turn', approach, stance, find, total };
}
