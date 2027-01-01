/**
 * THE RULES A TABLE PLAYS BY - what each is, how it stands, and what a player
 * may know of it. The plan is docs/ACTION-PLAN-MECHANICS.md.
 *
 * A RULE is a record of app/data/table-rules.json, or one the DM made (id
 * "own-..."):
 *
 *   id, family, name, kind, source, says, onSays, offSays, note, also (words to find it by)
 *   tells        what a player has to do for it, on the players' page
 *   acts         for a rule that moves no number on a sheet: what it does change, for the DM's page
 *   carried      how far the app carries it: a key of CARRIED
 *   waits        the packet that builds it. Until then it is "Not built yet",
 *                it is off, and there is nothing to press. `today` says in a
 *                sentence what the app does do now
 *   switchWaits  the app does it, and only the switch is not built yet
 *   range        [least, most] of what it counts; `starts` where it begins; `steps` its heights: [{ from, says, rules, level }]
 *   on           whose count it is: 'hero' each hero's, 'table' the whole table's, 'item' one thing's in a pack
 *   whose        who moves it: 'dm', or 'player' for a pool that is spent. Such a one comes `back`: short, long, level or never
 *   lowers       [{ at: 'long'|'day', by }]: what the DM's screen takes off it by itself
 *   makes        this row is no rule in play but a way to make one: what the form of modes/dm/rule-form.js begins with.
 *                What came of it says so in `like`
 *   lock         'always': no switch and no settings. 'stays': settings, no switch
 *   kept         'giving', 'trading', 'haggling': its state is kept elsewhere
 *   settings     [{ key, kind: switch|choice|number|dice, says, carried, waits, dm,
 *                options: [{ v, says }], least, most, none, bookSays }]. `none` is what
 *                a 0 is called. `dm` never leaves the DM's screens
 *   book         { on, settings }: the 2024 rules
 *   before       the same for what the app did before it had the rule, where that
 *                differs. A campaign older than the rule (`seen` < `since`) plays so
 *
 * HOW IT STANDS is in the campaign, `tableRules`: { v, seen, set: { id: { on,
 * settings, only, not } }, own: [records] }, and holds only what players are
 * shown. What the DM keeps to themselves is in a `rules-dm` record: core/ruledesk.js.
 *
 * joinRules() lays the one over the other. That is what the store holds as
 * `tableRules`: undefined while nobody knows yet, null where no rule of a table
 * is in play. Nothing is imported: this file is on every first screen.
 *
 * playerView() and mayBeSecret() are twins of player_rules() and
 * may_be_secret() in tools/table.py. tests/test_tablerules.py holds them equal.
 */

/** The version of the file. A campaign founded now starts from the book as of this one. */
export const RULES_VERSION = 9;
export const RULE_FILE = 'table-rules.json';

/** How far the app carries a rule or a setting, the furthest first. */
export const CARRIED = {
  self: 'Works by itself',
  press: 'Has a button',
  table: 'You and the DM do this',
  words: 'Nothing to count',
  later: 'Not built yet',
};
const FAR = Object.keys(CARRIED);

const dict = (v) => Boolean(v) && typeof v === 'object' && !Array.isArray(v);
const dicts = (v) => (Array.isArray(v) ? v.filter(dict) : []);
const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
const figure = (v) => typeof v === 'number' && Number.isFinite(v) && Math.abs(v) <= 1e9;
const OWN = /^own-[a-z0-9]{4,24}$/;
const WORD = /^[A-Za-z0-9][A-Za-z0-9:_-]{0,59}$/;
const ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;
export const isOwn = (id) => typeof id === 'string' && OWN.test(id);

/* ------------------------------------------------------------------ */
/* one setting                                                         */
/* ------------------------------------------------------------------ */

/** Can this setting hold this value? */
export function fits(setting, v) {
  if (setting.kind === 'switch') return typeof v === 'boolean';
  if (setting.kind === 'number') return figure(v) && v >= (setting.least ?? v) && v <= (setting.most ?? v);
  return dicts(setting.options).some((o) => o.v === v);
}

/** The value brought into the bounds of the setting, or undefined when it is none at all. */
export function bounded(setting, v) {
  if (setting.kind !== 'number' || !figure(v)) return fits(setting, v) ? v : undefined;
  return Math.min(setting.most ?? v, Math.max(setting.least ?? v, Math.round(v)));
}

/** A value in words: "+2 to hit", "No limit", "on". */
export function valueSays(setting, v) {
  if (setting.kind === 'switch') return v ? 'on' : 'off';
  if (setting.kind === 'number') return v === 0 && setting.none ? setting.none : String(v);
  return dicts(setting.options).find((o) => o.v === v)?.says ?? String(v ?? '');
}

const plainest = (s) => (s.kind === 'switch' ? false : s.kind === 'number' ? s.least ?? 0 : dicts(s.options)[0]?.v);

/* ------------------------------------------------------------------ */
/* the records and the state, together                                 */
/* ------------------------------------------------------------------ */

/** What a rule is while nobody has touched it, in a campaign that has `seen` that version. */
function atHome(rule, seen) {
  const settings = {};
  for (const s of dicts(rule.settings)) {
    const v = rule.book?.settings?.[s.key];
    settings[s.key] = fits(s, v) ? v : plainest(s);
  }
  const book = { on: rule.book?.on === true, settings };
  // Not built: the app plays as it did, whatever the book says.
  const old = rule.before && (rule.waits || !(seen >= (rule.since ?? Infinity)));
  const home = old ? { on: rule.before.on ?? book.on, settings: { ...settings, ...rule.before.settings } } : book;
  return { book, home, old: Boolean(old) && !rule.waits };
}

function joinOne(rule, laid, seen, more = {}) {
  const { book, home, old } = atHome(rule, seen);
  const set = dict(laid) ? laid : null;
  // A ready one that others are made from has no switch: each that is made has its own.
  const pressable = !rule.waits && rule.lock !== 'always' && !rule.makes;
  const mayTurn = pressable && !rule.lock && !rule.switchWaits;
  const settings = dicts(rule.settings).map((s) => {
    const press = pressable && !s.waits;
    const v = set?.settings?.[s.key];
    const now = press && fits(s, v) ? v : home.settings[s.key];
    return { ...s, now, book: book.settings[s.key], press, differs: press && now !== book.settings[s.key] };
  });
  const on = rule.waits ? false : mayTurn && typeof set?.on === 'boolean' ? set.on : home.on;
  const own = isOwn(rule.id);
  const offer = old && !set && (home.on !== book.on || settings.some((s) => s.differs));      // the book has it, and this table has not used it, or in another way
  const words = [rule.waits ? 'later' : rule.carried || (own ? 'table' : 'later'), ...settings.filter((s) => s.press).map((s) => s.carried || 'table')];
  return {
    ...rule, settings, own, offer,
    state: { on, settings: Object.fromEntries(settings.map((s) => [s.key, s.now])),
      only: Array.isArray(set?.only) ? set.only : null, not: Array.isArray(set?.not) ? set.not : [] },
    home,
    goes: FAR[Math.max(...words.map((w) => FAR.indexOf(w)))] || 'later',
    mayTurn,
    mayPress: mayTurn || settings.some((s) => s.press),
    differs: rule.waits || offer || (old && !set) ? false : own ? on : on !== book.on || settings.some((s) => s.differs),
    ...more,
  };
}

const joined = new WeakMap();   // book -> state -> the two together: a screen asks many times

/**
 * The rules as this table has them. `book` is the file, `laid` a campaign's
 * `tableRules`. `dm` is the DM's own record, whose rules join as `secret` and
 * win over what the campaign says of them. `kept` is the state of rules that
 * are kept elsewhere: { trading: { on, settings, says } }.
 *
 * { version, seen, families, sets, list, get(id) }. An item is its record with
 * state { on, settings, only, not }, goes (a key of CARRIED), mayTurn (it has a
 * switch), mayPress (that, or a setting), differs (from the book), offer (the
 * book has it, this table has not used it), own, secret, waiting { fightId, to },
 * keptSays, and each setting with now, book, press and differs.
 */
export function joinRules(book, laid, { dm = null, kept = null } = {}) {
  const plain = !dm && !kept && dict(laid);
  const had = plain && joined.get(book)?.get(laid);
  if (had) return had;
  const state = dict(laid) ? laid : {};
  const hidden = dict(dm?.hidden) ? dm.hidden : {};
  const setOf = (x) => (dict(x?.set) ? x.set : {});
  const at = (sets, id) => (has(sets, id) ? sets[id] : null);
  const seen = figure(state.seen) ? state.seen : 0;
  const more = (id, secret) => ({ secret, waiting: (dict(dm?.wait) && at(dm.wait, id)) || null });
  const list = dicts(book?.rules).map((r) => {
    const secret = has(setOf(hidden), r.id);
    const one = joinOne(r, at(secret ? setOf(hidden) : setOf(state), r.id), seen, more(r.id, secret));
    const elsewhere = r.kept && kept?.[r.kept];
    if (!elsewhere) return one;
    const settings = one.settings.map((s) => ({ ...s, now: elsewhere.settings?.[s.key] ?? s.now }));
    return { ...one, settings, keptSays: elsewhere.says, state: { ...one.state, on: elsewhere.on,
      settings: Object.fromEntries(settings.map((s) => [s.key, s.now])) } };
  });
  const names = new Set(list.map((r) => r.id));
  for (const [from, secret] of [[hidden, true], [state, false]]) {
    for (const r of dicts(from.own)) {
      if (!isOwn(r.id) || names.has(r.id)) continue;
      names.add(r.id);
      list.push(joinOne(r, at(setOf(from), r.id), seen, more(r.id, secret)));
    }
  }
  const byId = new Map(list.map((r) => [r.id, r]));
  const out = { version: book?.version, seen, families: dicts(book?.families), sets: dicts(book?.sets), list, get: (id) => byId.get(id) };
  if (plain) {
    if (!joined.has(book)) joined.set(book, new WeakMap());
    joined.get(book).set(laid, out);
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* asking                                                              */
/* ------------------------------------------------------------------ */

/**
 * How a rule stands, for the code that carries it out: { on, <setting>: value },
 * or undefined when no rule of a table is in play. Whoever is handed undefined
 * plays by the book as the app always has.
 */
export function settingsOf(rules, id) {
  const r = rules?.get(id);
  return r ? { ...r.state.settings, on: r.state.on } : undefined;
}

export const isOn = (rules, id, otherwise = false) => rules?.get(id)?.state.on ?? otherwise;

/** Does the face of a 20 or a 1 decide this roll here? `kind` as on a roll's card: check, skill, tool or save. No other has it. */
export function byFace(rules, kind) {
  const r = settingsOf(rules, 'natural-rolls');
  return Boolean(r?.on && (kind === 'save' ? r.saves : ['check', 'skill', 'tool'].includes(kind) && r.checks));
}

/**
 * What a check came to, for a table that knows more than passed and failed:
 * 'well', 'price' (it failed by so little that it passes at a price), or null.
 * `own` is heroCheck()'s. Where a 20 or a 1 decided, by how much says nothing.
 */
export function degreeOf(rules, passed, { total, nat = null }, dc, naturals = false) {
  const r = settingsOf(rules, 'degrees');
  if (!r?.on || !Number.isFinite(total) || !Number.isFinite(dc)) return null;
  if (passed) return r.well > 0 && total - dc >= r.well ? 'well' : null;
  return r.price > 0 && dc - total > 0 && dc - total <= r.price && !(naturals && nat === 1) ? 'price' : null;
}

/** The words after "passed" and "failed". */
export const DEGREE = { well: 'well', price: 'by a little: it can pass at a price' };

/** Is this rule for that hero? */
export const reaches = (rule, heroId) => (!rule.state.only || rule.state.only.includes(heroId)) && !rule.state.not.includes(heroId);

/** The word on a closed row. */
export function stateSays(rule) {
  if (rule.waiting) return 'Waiting for the fight to end';
  if (rule.lock === 'always') return 'Always on';
  if (rule.waits) return CARRIED.later;
  if (rule.makes) return 'You make it';
  if (rule.lock === 'stays') return rule.differs ? 'Changed' : 'On';
  return rule.state.on ? 'On' : 'Off';
}

/**
 * The rules under their families, in the order of the file: [{ id, name, says,
 * rules, on, changed, secret, later }]. What can be played comes before what is
 * not built yet. A family with nothing in it is left out. Both pages use it.
 */
export function byFamily(rules, list = rules.list) {
  const known = new Set(rules.families.map((f) => f.id));
  const last = rules.families.at(-1)?.id;
  return rules.families.map((f) => {
    const mine = list.filter((r) => (known.has(r.family) ? r.family : last) === f.id);
    const count = (is) => mine.filter(is).length;
    return { ...f, rules: [...mine.filter((r) => !r.waits), ...mine.filter((r) => r.waits)],
      on: count((r) => r.state.on), changed: count((r) => r.differs), secret: count((r) => r.secret), later: count((r) => r.waits) };
  }).filter((f) => f.rules.length);
}

/** What this table made its own: changed, its own, waiting, secret, or offered once. */
export const inUse = (rules) => rules.list.filter((r) => r.differs || r.own || r.waiting || r.secret || r.offer);

/** For the players' page: what is shown and differs from the book, also a rule of the book that is off. */
export const shownRules = (rules) => (rules ? rules.list.filter((r) => r.differs && !r.secret) : []);

/** Rules that have every word of `text` somewhere, in every family. */
export function searchRules(rules, text) {
  const words = String(text || '').toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return rules.list;
  const family = new Map(rules.families.map((f) => [f.id, f.name]));
  return rules.list.filter((r) => {
    const all = [r.name, r.says, family.get(r.family), ...(Array.isArray(r.also) ? r.also : []),
      ...r.settings.flatMap((s) => [s.says, ...dicts(s.options).map((o) => o.says)])].join(' ').toLowerCase();
    // "crits" finds "crit".
    return words.every((w) => all.includes(w) || (w.length > 3 && w.endsWith('s') && all.includes(w.slice(0, -1))));
  });
}

/* ------------------------------------------------------------------ */
/* the lines of the Story                                              */
/* ------------------------------------------------------------------ */

/** What a line about a rule says. Its name is not in the line: whoever may know it has the rule. `who` is the hero whose count moved. */
export function ruleLine(type, p, rules, who = '') {
  const rule = rules?.get(p?.rule);
  const name = rule?.name || 'a rule of the table';
  const round = p?.round ? `, round ${p.round}` : '';
  if (type === 'rule_step') return `${name === rule?.name ? name : 'A rule of the table'}${who ? `, ${who}` : ''}: ${p.from ?? 0} to ${p.to ?? 0}${round}`;
  if (type === 'rule_roll') return `${name === rule?.name ? name : 'A rule of the table'}: rolled ${p.total}${p.dice ? ` on ${p.dice}` : ''}${who ? ` for ${who}` : ''}${round}${p.says ? `. ${p.says}` : ''}`;
  const said = dicts(rule?.settings).filter((s) => p?.settings && has(p.settings, s.key)).map((s) => `${s.says}: ${valueSays(s, p.settings[s.key])}`);
  const more = said.length ? ` (${said.join('; ')})` : '';
  if (typeof p?.on === 'boolean') return `The DM turned ${name} ${p.on ? 'on' : 'off'}${more}${round}`;
  return `The DM changed ${name}${more}${round}`;
}

/* ------------------------------------------------------------------ */
/* what a rule does on a sheet: core/derive.js puts it in              */
/* ------------------------------------------------------------------ */

const wholeCount = (n) => (Number.isInteger(n) && n > 0 ? n : 0);

/** Where a rule's count stands for this hero, or for the whole table. `counts` is the `rule-counts` record. */
export function countOf(rule, heroId, counts) {
  const c = dict(counts?.counts) && has(counts.counts, rule.id) ? counts.counts[rule.id] : null;
  const n = rule.on === 'table' ? c?.table : dict(c?.heroes) && has(c.heroes, heroId) ? c.heroes[heroId] : undefined;
  return wholeCount(n ?? rule.starts);
}

/**
 * The effects of a rule at this count, as a feature has them: `each` times the
 * count is its number, and the effects of every height that is reached join in.
 * They are read as a player is sent them, so that the DM's copy of a sheet and
 * the phone's are the same, and none reaches a score, a DC or the most hit points.
 */
export function effectsFor(rule, count) {
  const n = wholeCount(count);
  const steps = dicts(rule.steps).filter((s) => figure(s.from) && s.from <= n);
  return effectsSeen([...dicts(rule.rules), ...steps.flatMap((s) => dicts(s.rules))]).flatMap(({ each, ...e }) => {
    if (figure(each)) e.value = (figure(e.value) ? e.value : 0) + each * n;
    if (figure(each) && !e.value) return [];
    // A feature's bonus to Armor Class is for whoever wears armor. A table's is for all.
    return [e.type === 'ac_bonus' ? { needsArmor: false, ...e } : e];
  });
}

/**
 * Points that a player spends: [{ key, name, max, current, back, says }]. What is
 * left of them is in the hero's `resourceState` under `key`, the rule's id and
 * never its name. One that comes back with a new level has the level in its
 * key, so a new level finds nothing spent, and nobody has to clear it.
 */
export const poolsOnSheet = (rules, hero, level) => (rules?.list || [])
  .filter((r) => r.whose === 'player' && r.state.on && !r.secret && reaches(r, hero.id)).map((r) => {
    const said = r.state.settings.back ?? r.back;
    const back = ['short', 'long', 'level', 'never'].includes(said) ? said : 'long';
    const key = `rule:${r.id}${back === 'level' ? `:${level}` : ''}`;
    const max = Math.min(COUNT_MOST, Math.max(0, Math.trunc(Number(r.state.settings.most ?? r.range?.[1]) || 0)));
    const left = hero.resourceState?.[key];
    return { key, name: r.name, max, current: figure(left) ? Math.max(0, Math.min(max, left)) : max, back, says: r.says || '', ...(r.use ? { use: r.use } : {}) };
  }).filter((p) => p.max > 0);

/** The pools of the table after a night, in a `resourceState`: those that come back are not in it. One of a rule that is off stays as it was spent. */
export const poolsAfterRest = (state, pools, back) => {
  const gone = new Set((pools || []).filter((p) => back.includes(p.back)).map((p) => p.key));
  return Object.fromEntries(Object.entries(state || {}).filter(([k]) => k.startsWith('rule:') && !gone.has(k)));
};

/** The rules of the table that count on this hero's sheet: [{ id, name, text, effects }]. A secret one is not among them. */
export const rulesOnSheet = (rules, heroId, counts) => (rules?.list || [])
  .filter((r) => r.state.on && !r.secret && r.on !== 'item' && r.whose !== 'player' && (r.rules || r.steps) && reaches(r, heroId))
  .map((r) => ({ id: `rule:${r.id}`, name: r.name, text: r.says || '', effects: effectsFor(r, countOf(r, heroId, counts)) }))
  .filter((f) => f.effects.length);

/* ------------------------------------------------------------------ */
/* what a player may know: twins of tools/table.py                     */
/* ------------------------------------------------------------------ */

const KINDS = ['variant', 'subsystem', 'gate', 'effect', 'tracker', 'words'];
const SETTINGS = ['switch', 'choice', 'number', 'dice'];
const SOURCES = ['srd', 'house', 'book', 'own'];
const NEVER = ['ability_set', 'ability_increase', 'spell_dc', 'hp_max', 'hp_bonus'];
const SCOPES = ['unarmored_defense', 'attack', 'spell_attack', 'initiative', 'save'];     // and no other: see RULE_SCOPES in tools/table.py
const EFFECT_FIELDS = new Set(['type', 'v', 'name', 'text', 'says', 'value', 'each', 'base', 'ability', 'secondAbility', 'allowShield',
  'requiresNoArmor', 'requiresNoShield', 'needsArmor', 'die', 'dice', 'types', 'magical', 'monkWeapons', 'with', 'replace', 'scope', 'max',
  'min', 'recharge', 'action', 'cost', 'resource', 'amount', 'range', 'save', 'dc', 'damageType', 'oncePerTurn', 'trigger', 'on',
  'condition', 'conditions', 'forcedMove', 'aoe', 'expectedDamage', 'mode', 'kind', 'values', 'key', 'options', 'label', 'default',
  'natRange', 'rollTable', 'response', 'halve', 'resist', 'damageTypes', 'requiresToggle', 'minLevel', 'less', 'skills', 'weapons',
  'abilities', 'unless', 'uses', 'usesPool', 'once', 'when', 'roll', 'lay', 'rules', 'time', 'minutes', 'onFail', 'concentration', 'replaces', 'gives', 'count', 'endsOnRest']);

/** Something is there, as Python asks it: an empty list is nothing. */
const filled = (v) => (Array.isArray(v) ? v.length > 0 : dict(v) ? Object.keys(v).length > 0 : Boolean(v));
/** Cut by letters and not by halves of one. */
const cut = (v, most) => (typeof v !== 'string' ? null : v.length <= most ? v : [...v].slice(0, most).join(''));

/** No rule of a table reaches a score, a spell save DC or the most hit points. */
export function changesAScore(effect) {
  if (NEVER.includes(effect.type)) return true;
  return effect.type === 'ability_substitution' && !(Array.isArray(effect.scope) && effect.scope.length
    && effect.scope.every((s) => SCOPES.includes(s)));
}

/**
 * May the DM keep this rule to themselves? Only when it changes no number on a
 * hero's sheet and no player can press it. Worked out, and never believed from
 * the record.
 */
export function mayBeSecret(record) {
  if (['rules', 'spend', 'lock'].some((k) => filled(record[k])) || record.whose === 'player') return false;
  if (dicts(record.steps).some((s) => filled(s.rules))) return false;
  const hooks = filled(record.hooks) ? record.hooks : [];
  if (!Array.isArray(hooks) || hooks.some((h) => typeof h !== 'string' || !h.startsWith('dm:'))) return false;
  return ['effect', 'tracker', 'words'].includes(record.kind) || hooks.length > 0;
}

function effectSeen(x, deep = 0) {
  if (dict(x)) {
    if (deep > 6 || changesAScore(x)) return null;
    const out = {};
    for (const [k, v] of Object.entries(x)) {
      const seen = EFFECT_FIELDS.has(k) ? effectSeen(v, deep + 1) : null;
      if (seen !== null) out[k] = seen;
    }
    return out;
  }
  if (Array.isArray(x)) return deep > 6 ? null : x.slice(0, 40).map((v) => effectSeen(v, deep + 1)).filter((v) => v !== null);
  return typeof x === 'boolean' || figure(x) ? x : cut(x, 400);
}

/** What a rule counts, from closed lists and whole numbers within bounds: _count_seen() in tools/table.py. */
const COUNT = { shape: ['score', 'points', 'die'], on: ['hero', 'table', 'item'], whose: ['dm', 'player'], back: ['short', 'long', 'level', 'never'] };
const DICE = ['d4', 'd6', 'd8', 'd10', 'd12', 'd20'];
export const COUNT_MOST = 100;
/** How long the words of a rule may be. One that is nothing but words may be a page of a book. */
export const wordsMost = (kind) => (kind === 'words' ? 3000 : 600);
function countSeen(r) {
  const small = (n) => Number.isInteger(n) && n >= 0 && n <= COUNT_MOST;
  const out = {};
  for (const [k, may] of Object.entries(COUNT)) if (may.includes(r[k])) out[k] = r[k];
  if (Array.isArray(r.range) && r.range.length === 2 && r.range.every(small) && r.range[0] <= r.range[1]) out.range = [...r.range];
  if (small(r.starts)) out.starts = r.starts;
  const dice = Array.isArray(r.dice) ? r.dice.slice(0, 6).filter((d) => DICE.includes(d)) : [];
  if (dice.length) out.dice = dice;
  const falls = dicts(r.lowers).slice(0, 4).filter((x) => ['long', 'day'].includes(x.at) && small(x.by)).map(({ at, by }) => ({ at, by }));
  if (falls.length) out.lowers = falls;
  return out;
}

const effectsSeen = (rules) => dicts(rules).slice(0, 40).map((r) => effectSeen(r)).filter((e) => filled(e) && typeof e.type === 'string');

const plainValue = (v) => typeof v === 'boolean' || figure(v) || (typeof v === 'string' && WORD.test(v));

function settingsSeen(settings) {
  return dicts(settings).slice(0, 40).filter((s) => (s.dm === undefined || s.dm === null || s.dm === false)
    && typeof s.key === 'string' && WORD.test(s.key) && SETTINGS.includes(s.kind)).map((s) => ({
    key: s.key, kind: s.kind,
    ...(typeof s.says === 'string' ? { says: cut(s.says, 200) } : {}),
    ...(figure(s.least) ? { least: s.least } : {}), ...(figure(s.most) ? { most: s.most } : {}),
    ...(typeof s.carried === 'string' && WORD.test(s.carried) ? { carried: s.carried } : {}),
    ...(Array.isArray(s.options) ? { options: dicts(s.options).slice(0, 40).filter((o) => plainValue(o.v))
      .map((o) => ({ v: o.v, ...(typeof o.says === 'string' ? { says: cut(o.says, 200) } : {}) })) } : {}),
  }));
}

function valuesSeen(values, settings) {
  const from = dict(values) ? values : {};
  return Object.fromEntries(settings.filter((s) => has(from, s.key) && fits(s, from[s.key])
    && (s.kind === 'number' || s.kind === 'switch' || plainValue(from[s.key]))).map((s) => [s.key, from[s.key]]));
}

function ownSeen(r, reached) {
  if (!isOwn(r.id) || typeof r.name !== 'string' || !KINDS.includes(r.kind) || filled(r.hidden) || filled(r.secret) || r.seen === 'secret') return null;
  const out = { id: r.id, name: cut(r.name, 80), kind: r.kind };
  for (const k of ['family', 'scope']) if (typeof r[k] === 'string' && WORD.test(r[k])) out[k] = r[k];
  for (const k of ['says', 'onSays', 'offSays']) if (typeof r[k] === 'string') out[k] = cut(r[k], k === 'says' ? wordsMost(r.kind) : 600);
  if (dict(r.source) && SOURCES.includes(r.source.from)) out.source = { from: r.source.from };
  if (Array.isArray(r.hooks)) out.hooks = r.hooks.slice(0, 40).filter((h) => typeof h === 'string' && WORD.test(h));
  Object.assign(out, countSeen(r));
  const [settings, rules] = [settingsSeen(r.settings), effectsSeen(r.rules)];
  if (settings.length) out.settings = settings;
  if (rules.length) out.rules = rules;
  const steps = reached === null ? [] : dicts(r.steps).slice(0, 40).filter((s) => figure(s.from) && s.from <= reached(r)).map((s) => {
    const does = effectsSeen(s.rules);
    return { from: s.from, says: cut(s.says, 400) || '', ...(does.length ? { rules: does } : {}) };
  });
  if (steps.length) out.steps = steps;
  return out;
}

function countsOf(counts, id) {
  const c = dict(counts) && has(counts, id) ? counts[id] : null;
  if (!dict(c)) return [];
  return [...(dict(c.heroes) ? Object.entries(c.heroes).filter(([h, n]) => ID.test(h) && figure(n)).map(([, n]) => n) : []),
    ...(figure(c.table) ? [c.table] : [])];
}

/**
 * A campaign's `tableRules` as its players are sent them, built up from known
 * fields. `dm` is the DM's own record, whose rules are secret whatever the
 * campaign says; `counts` the counts of the shown rules.
 */
export function playerView(campaign, book, { dm = null, counts = null } = {}) {
  const laid = campaign?.tableRules;
  const hidden = dm?.hidden === undefined ? {} : dm.hidden;
  if (!dict(laid) || (laid.set !== undefined && !dict(laid.set)) || (laid.own !== undefined && !Array.isArray(laid.own))
    || !dict(hidden) || (hidden.set !== undefined && !dict(hidden.set)) || (hidden.own !== undefined && !Array.isArray(hidden.own))) return {};
  const secret = new Set([...Object.keys(hidden.set || {}), ...dicts(hidden.own).map((r) => String(r.id))]);
  const reached = (r) => Math.max(...countsOf(counts?.counts, r.id), figure(r.starts) ? r.starts : 0);
  const own = new Map();
  for (const r of dicts(laid.own)) {
    const seen = ownSeen(r, reached);
    if (seen && !secret.has(seen.id) && !own.has(seen.id)) own.set(seen.id, seen);
  }
  const known = new Map(dicts(book?.rules).map((r) => [r.id, r]));
  const set = {};
  for (const [id, state] of Object.entries(laid.set || {})) {
    if (secret.has(id) || !dict(state) || (!own.has(id) && !known.has(id))) continue;
    const settings = own.has(id) ? own.get(id).settings || [] : settingsSeen(known.get(id).settings);
    set[id] = { ...(typeof state.on === 'boolean' ? { on: state.on } : {}),
      ...(dict(state.settings) ? { settings: valuesSeen(state.settings, settings) } : {}) };
    for (const k of ['only', 'not']) {
      if (state[k] === null) set[id][k] = null;
      else if (Array.isArray(state[k])) set[id][k] = state[k].slice(0, 100).filter((h) => typeof h === 'string' && ID.test(h));
    }
  }
  const whole = (n) => Number.isInteger(n) && n >= 0 && n <= 1e9;
  return { ...(whole(laid.v) ? { v: laid.v } : {}), ...(whole(laid.seen) ? { seen: laid.seen } : {}), set, own: [...own.values()] };
}
