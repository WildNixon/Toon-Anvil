/**
 * What others laid on a creature: which of it counts now, and how long it has.
 *
 * The entries are written by the server (tools/giving.py, which says what is in
 * one) or, without one, by core/giving.js. derive() takes their rules in with
 * every other source, so there is no second place where AC is added up.
 */

const whole = (n) => Math.max(0, Math.trunc(Number(n)) || 0);
const stronger = (a, b) => (whole(a.level) - whole(b.level)) || (whole(a.amount) - whole(b.amount));

const dict = (x) => Boolean(x) && typeof x === 'object' && !Array.isArray(x);
const line = (x) => typeof x === 'string';
const count = (n) => typeof n === 'number' && Math.abs(n) < 1e9;
const all = (keys, fits) => (x) => dict(x) && keys.every((k) => x[k] === undefined || fits(x[k]));
const FITS = {
  key: line, name: line, says: line, at: line, after: line, group: line,
  level: Number.isInteger, amount: Number.isInteger, left: Number.isInteger, day: Number.isInteger,
  from: all(['name', 'hero', 'row'], line),
  time: (x) => all(['rounds', 'minutes', 'more'], count)(x) && all(['turn', 'of', 'rest'], line)(x),
  ends: (x) => dict(x) && line(x.fight) && count(x.round),
  longer: dict, calmed: dict,
  hold: (x) => dict(x) && line(x.by) && line(x.id),
  over: (x) => dict(x) && line(x.why) && (x.day === undefined || count(x.day)),
  rules: (x) => Array.isArray(x) && x.every((r) => dict(r) && line(r.type)),
};

/**
 * Who an effect is from, in the words that follow its name: "from Ann". A hero
 * who is Hidden hides from foes, and "Hidden from the DM" reads as its
 * opposite: that one is "as the DM says".
 */
const hides = (e) => e?.key === 'own:hidden' || e?.name === 'Hidden';
export const fromWords = (e) => (hides(e) ? `as ${e.from?.name || 'somebody'} says` : `from ${e?.from?.name || 'somebody'}`);
/** "Bless from Ann", "Hidden, as the DM says". */
export const givenWords = (e) => `${e?.name}${hides(e) ? ',' : ''} ${fromWords(e)}`;

/** The entries that can be read, and of an odd one what can be: one hero from anywhere stops no screen. */
export function sound(effects) {
  return (Array.isArray(effects) ? effects : []).filter((e) => dict(e) && line(e.id)).map((e) => {
    const odd = Object.keys(FITS).filter((k) => e[k] !== undefined && !(FITS[k](e[k]) && !(e[k] > 1e9)));
    return odd.length ? Object.fromEntries(Object.entries(e).filter(([k]) => !odd.includes(k))) : e;
  });
}

/**
 * Those that count: the same one twice does not add up, and neither do two
 * that give the same thing (`group`: Half Cover). The stronger counts, and of
 * two alike the later.
 */
export function counting(effects) {
  const best = new Map();
  for (const e of sound(effects)) {
    const what = e.group || e.key;
    if (!e.over && (!best.has(what) || stronger(e, best.get(what)) >= 0)) best.set(what, e);
  }
  return [...best.values()];
}

const binds = (r) => (r.type === 'condition' && /^(Paralyzed|Restrained)$/.test(r.condition))
  || (r.type === 'speed_times' && r.value < 1) || (r.type === 'speed_bonus' && r.value < 0);

/** [[entry, its rules]]. Under Freedom of Movement no other magic slows, paralyzes or restrains. */
function together(effects) {
  const now = counting(effects);
  const free = now.some((e) => e.free);
  return now.map((e) => [e, (e.rules || []).filter((r) => !(free && e.magic && binds(r)))]);
}

/** What they do together, for somebody without a sheet. */
export const rulesNow = (effects) => together(effects).flatMap(([, rules]) => rules);

/** The conditions they bring, without those that one of them keeps off. */
export function conditionsNow(effects) {
  const rules = rulesNow(effects);
  const off = rules.filter((r) => r.type === 'condition_immunity' && Array.isArray(r.conditions))
    .flatMap((r) => r.conditions.map((c) => String(c).toLowerCase()));
  return [...new Set(rules.filter((r) => r.type === 'condition' && line(r.condition) && !off.includes(r.condition.toLowerCase()))
    .map((r) => r.condition))];
}

/** What makes the most hit points lower now, in words: "Most hit points 12 lower: Grave bite. Until a long rest." */
export const lowerWords = (effects) => counting(effects).flatMap((e) => {
  const n = (e.rules || []).reduce((sum, r) => sum + (r.type === 'hp_less' ? whole(r.value) : 0), 0);
  const till = e.time?.rest ? ` Until a ${e.time.rest} rest.` : Object.keys(e.time || {}).length || e.left || e.ends ? '' : ' Until it is taken off.';
  return n ? [`Most hit points ${n} lower: ${e.name}.${till}`] : [];
});

/** The entries of it by one name, as what `derive` collects from. */
export const asFeatures = (effects) => together(effects).map(([e, rules]) => ({ id: `given:${e.id}`, name: e.name, given: e,
  effects: rules.map((r) => (e.one ? { ...r, one: true } : r)) }));

/** The effects that bring a condition, none of them when another keeps it off. */
export const bringing = (effects, condition) => (conditionsNow(effects).includes(condition)
  ? together(effects).filter(([, rules]) => rules.some((r) => r.type === 'condition' && r.condition === condition)).map(([e]) => e) : []);
