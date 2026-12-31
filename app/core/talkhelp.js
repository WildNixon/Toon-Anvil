/**
 * What a hero's features bring to a talk (core/social.js), read from their words by
 * talkOf() in featurecards.js.
 *
 * The rules of a talk take from a phone the names of what helps a roll, and a number
 * that is added with the name of what it comes from. The DM sees both beside the
 * roll and can leave any of them out. So nothing here changes a talk by itself: it
 * says what could be laid on this roll, and what it would cost.
 *
 * Pure: nothing here reads, shows or saves anything.
 */
import { resolveFormula } from './formula.js';
import { noteOf } from './featurecards.js';

const sign = (n) => `${n >= 0 ? '+' : ''}${n}`;
const levelOf = (f, d) => f.classLevel ?? d.level;
const flatOf = (f, d, flat) => (flat ? flat.split('+').reduce((n, part) => n + resolveFormula(part,
  { abilities: d.abilities, proficiencyBonus: d.proficiencyBonus, level: levelOf(f, d) }), 0) : 0);

/** What a skill gains when the proficiency bonus is doubled for it: a hero who is proficient has one of the two already. */
const doubled = (own, pb) => (own?.expertise ? 0 : own?.proficient ? pb : 2 * pb);

/**
 * What can be laid on a roll of `skill`: [{ id, name, says, only, on, up, n, dice, least, pays, lacks, lasting }].
 * `on` says it always holds and costs nothing, so it is on until somebody takes it off; `only` is the sentence that
 * says when it holds. What the sheet counts already (`own` is ownRoll() of that skill) is not among them.
 */
export function talkHelps(d, skill, own) {
  const out = [];
  const counted = new Set([...(own?.up || []), own?.floor?.from, ...(own?.dice || []).map((x) => x.from)].filter(Boolean));
  for (const f of d?.features || []) {
    for (const [i, t] of (noteOf(f).talk || []).entries()) {
      if (!t.skills.includes(skill)) continue;
      const up = Boolean(t.up) && !counted.has(f.name) && !counted.has(t.name);
      const pool = t.add?.pool ? d.resources.find((r) => r.name === t.add.pool) : null;
      const n = (t.twice ? doubled(d.skills?.[skill], d.proficiencyBonus) : 0) + (t.add && !t.add.pool ? Math.max(t.add.least || 0, flatOf(f, d, t.add.flat)) : 0);
      const dice = t.add?.pool ? pool?.die || null : t.add?.dice?.join('+') || null;
      const least = counted.has(f.name) || !(t.least > (own?.floor?.at || 0)) ? 0 : t.least;
      if (!up && !n && !dice && !least) continue;
      const cost = t.cost || (t.only && d.resources.some((r) => r.name === f.name) ? { resource: f.name, amount: 1 } : null);
      const has = cost && d.resources.find((r) => r.name === cost.resource);
      const says = [up ? 'Advantage' : null, n ? sign(n) : null, dice ? `+${dice}` : null, least ? `a low die counts as ${least}` : null].filter(Boolean).join(', ');
      out.push({ id: `${f.id || f.name}:${i}`, name: t.name, says, only: t.only || null, on: !t.only && !cost, up, n, dice, least,
        pays: has ? cost : null, lacks: Boolean(has && has.current < cost.amount), left: has ? has.current : null, lasting: Boolean(t.lasting) });
    }
  }
  return out;
}

/** The roll of the hero with those laid on it: ownRoll() again, with `extra` for the plain numbers. */
export function withHelps(own, helps) {
  const best = helps.filter((h) => h.least).sort((a, b) => b.least - a.least)[0];
  return { ...own, up: [...new Set([...own.up, ...helps.filter((h) => h.up).map((h) => h.name)])],
    dice: [...own.dice, ...helps.filter((h) => h.dice).map((h) => ({ dice: h.dice, from: h.name }))],
    extra: helps.filter((h) => h.n).map((h) => ({ from: h.name, n: h.n })),
    ...(best && best.least > (own.floor?.at || 0) ? { floor: { at: best.least, from: best.name } } : {}) };
}

/** The features that do something to whoever one talks to, or tell something of them: { acts, told }. */
export function talkFeatures(d) {
  const acts = (d?.actions || []).filter((a) => a.card?.social);
  const told = (d?.features || []).filter((f) => { const { social, remind } = noteOf(f); return remind?.words && !noteOf(f).talk && (social || remind.when === 'When you talk to somebody'); });
  return { acts, told: told.map((f) => ({ name: f.name, words: noteOf(f).remind.words })) };
}
