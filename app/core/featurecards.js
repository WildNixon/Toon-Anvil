/**
 * A feature of somebody's own, made into something to press, from its words.
 *
 * What the reader in homebrew/mapping.js is not sure of it leaves alone, and such
 * a feature was only text on the sheet. This is what still can be said of it: when
 * it is used, how often, what it costs, what is rolled, the saving throw and how
 * long it lasts. It is read whenever a sheet is worked out and is kept nowhere,
 * so a book that is long in the library has it too, and a rule that
 * somebody wrote or ticked by hand always comes before it.
 *
 * A card never changes a number of the sheet by itself. Somebody presses it,
 * sees what it does, and has the feature's own words beside it.
 *
 * Pure: nothing here reads, shows or saves anything.
 */

const ABILITY = { strength: 'str', dexterity: 'dex', constitution: 'con', intelligence: 'int', wisdom: 'wis', charisma: 'cha' };
const ABIL = Object.keys(ABILITY).join('|');
const TYPES = 'acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder';
const STATES = 'blinded|charmed|deafened|frightened|grappled|incapacitated|invisible|paralyzed|petrified|poisoned|prone|restrained|stunned|unconscious';
const CLASSES = 'artificer|barbarian|bard|cleric|druid|fighter|monk|paladin|psion|ranger|rogue|sorcerer|warlock|warlord|wizard';
const COUNT = { a: 1, an: 1, one: 1, once: 1, two: 2, twice: 2, three: 3, thrice: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
const NUMBER = `\\d+|${Object.keys(COUNT).filter((w) => !/^(?:once|twice|thrice|an?)$/.test(w)).join('|')}`;
const count = (word) => COUNT[String(word).toLowerCase()] ?? (/^\d+$/.test(word) ? Number(word) : null);
const re = (source, flags = 'i') => new RegExp(source, flags);

/** What a class spends, by the names of both editions, and the name the sheet has for it. */
const POOLS = [['Focus Points', '(?:ki|focus|discipline) points?|ki'], ['Sorcery Points', 'sorcery points?'], ['Channel Divinity', 'channel divinit(?:y|ies)'],
  ['Wild Shape', 'wild shapes?'], ['Bardic Inspiration', 'bardic inspirations?'], ['Rage', 'rages?'], ['Second Wind', 'second winds?'], ['Action Surge', 'action surges?']];

const tidy = (text) => String(text || '').replace(/[\u2018\u2019\u02bc]/g, "'").replace(/[\u201c\u201d]/g, '"').replace(/[\u2212\u2013\u2014]/g, '-')
  .replace(/\u00a0/g, ' ').replace(/(\d)\s+d\s?(\d+)\b/g, '$1d$2');

/* ------------------------------------------------------------------ */
/* an amount: "2d8 + your Wisdom modifier"                             */
/* ------------------------------------------------------------------ */

const TERM = re(`^(?:(\\d*d(?:4|6|8|10|12|20|100))\\b|(half|twice|two times|three times|five times|a third of|one third of)?\\s*(?:the |your )?(?:(${ABIL}) (?:modifier|mod)\\b|(proficiency bonus|pb)\\b`
  + `|(?:(?:${CLASSES}) level|levels? in this class|class level)\\b|(character level|level)\\b)|(\\d+)\\b(?! ?(?:feet|foot|minute|hour|round|day|level|or |st\\b|nd\\b|rd\\b|th\\b)))`);
const TIMES = { half: ['', '/2'], twice: ['2*', ''], 'two times': ['2*', ''], 'three times': ['3*', ''], 'five times': ['5*', ''], 'a third of': ['', '/3'], 'one third of': ['', '/3'] };
const LEAST = /^\s*\(?,?\s*(?:rounded (?:up|down)\)?,?\s*)?\(?(?:with )?(?:a )?(?:minimum|min\.?)(?: bonus| damage)?(?: of)? \+?(\d+|one|once)[^)]{0,30}\)?/i;

/** What stands at the start of `words`: { dice: ['2d8'], flat: 'wis+2', least, length }, or null. */
export function amountAt(words) {
  const got = { dice: [], flat: [], least: 0 };
  let at = 0;
  for (;;) {
    const rest = words.slice(at);
    const m = TERM.exec(rest);
    if (!m || !m[0].trim()) break;
    const [all, dice, times, ability, bonus, own, number] = [m[0], m[1], m[2], m[3], m[4], m[5], m[6]];
    if (dice) got.dice.push(/^d/.test(dice) ? `1${dice}` : dice.toLowerCase());
    else {
      const [before, after] = TIMES[times?.toLowerCase()] || ['', ''];
      got.flat.push(number ? number : `${before}${ability ? ABILITY[ability.toLowerCase()] : bonus ? 'pb' : own ? 'level' : 'classlevel'}${after}`);
    }
    at += all.length;
    const least = LEAST.exec(words.slice(at));
    if (least) { got.least = count(least[1]) || 0; at += least[0].length; }
    const and = /^\s*(?:\+|plus)\s*/i.exec(words.slice(at));
    if (!and || !TERM.test(words.slice(at + and[0].length))) break;
    at += and[0].length;
  }
  return at ? { dice: got.dice, flat: got.flat.join('+') || null, least: got.least, length: at } : null;
}

/* ------------------------------------------------------------------ */
/* what is rolled                                                      */
/* ------------------------------------------------------------------ */

const OTHERS = /\b(?:creatures?|all(?:y|ies)|targets?|companions?|they|it|beast|friend)\b[^.;]{0,30}$/i;
const NOT_MORE = /^\s*(?:long rests?|short rests?|days?|hours?|minutes?|rounds?|weeks?|miles?|feet|creatures?)\b/i;

/** Every amount of a part, in the order of its words: [{ to, dice, flat, least, type, mine, at }]. */
function rollsIn(text) {
  const out = [];
  const put = (to, amount, at, more = {}) => {
    if (!amount || (!amount.dice.length && !amount.flat) || out.some((r) => at < r.end && at + amount.length > r.at)) return;
    out.push({ to, dice: amount.dice, flat: amount.flat, least: amount.least, at, end: at + amount.length, ...more });
  };
  const mine = (at) => !OTHERS.test(text.slice(Math.max(0, at - 60), at).split(/[.;]/).at(-1).replace(/\byou\b.*$/i, ''));
  // "damage equal to 2d10 + your level", "Hit Points equal to your Wisdom modifier"
  for (const m of text.matchAll(re(`(?:(${TYPES}) )?(damage|temporary hit points|hit points?|bonus|penalty)(?: to [^.;,]{3,60}?)?,? (?:that is |is |are )?equal to (?:the (?:total|sum) of |a roll of |one roll of )?`, 'gi'))) {
    const from = m.index + m[0].length;
    const kind = m[2].toLowerCase();
    const lead = text.slice(Math.max(0, m.index - 50), m.index);
    if (kind === 'hit points' && !/\b(?:regain|restor|heal|recover|gain)\w*\b[^.;]*$/i.test(lead)) continue;
    put(kind === 'damage' ? 'damage' : kind.startsWith('temp') ? 'temp' : kind.startsWith('hit') ? 'heal' : 'add', amountAt(text.slice(from)), from,
      { ...(m[1] ? { type: m[1].toLowerCase() } : {}), ...(kind === 'damage' ? {} : { mine: mine(m.index) }) });
  }
  // "reduce the damage by 1d10 + your Dexterity modifier"
  for (const m of text.matchAll(/\breduc\w* (?:the |that |this |its |any )?(?:[a-z]+ )?damage[^.;]{0,50}? by (?:an amount equal to )?(?:a roll of )?/gi)) put('less', amountAt(text.slice(m.index + m[0].length)), m.index + m[0].length);
  // "2d8 fire damage", "1d6 temporary hit points", "roll a d6"
  for (const m of text.matchAll(/(?<![\w+])(?:\d*d\d+|\d+)(?=\b)/g)) {
    const amount = amountAt(text.slice(m.index));
    if (!amount) continue;
    const after = text.slice(m.index + amount.length);
    if (NOT_MORE.test(after)) continue;
    const what = re(`^\\)?\\s*(?:(?:extra|additional|bonus|points of) )?(?:(${TYPES})((?:, (?:${TYPES}))*,? or (?:${TYPES}))? )?damage\\b`).exec(after);
    if (what) {
      // "Cold, fire, or lightning damage" is for whoever rolls it to say.
      const some = what[2] ? [what[1], ...what[2].match(re(TYPES, 'gi'))].map((x) => x.toLowerCase()) : null;
      put('damage', amount, m.index, { ...(some ? { types: some } : what[1] ? { type: what[1].toLowerCase() } : {}), ...(/\byou (?:also |then )?(?:take|suffer) (?:an extra )?$/i.test(text.slice(0, m.index)) ? { mine: true } : {}) });
    }
    else if (/^\s*temporary hit points\b/i.test(after)) put('temp', amount, m.index, { mine: mine(m.index) });
    else if (/^\s*hit points?\b/i.test(after) && /\b(?:regain|restor|heal|recover)\w*\b[^.;]*$/i.test(text.slice(Math.max(0, m.index - 50), m.index))) put('heal', amount, m.index, { mine: mine(m.index) });
    else if (amount.dice.length) put('roll', amount, m.index);
  }
  out.sort((a, b) => a.at - b.at);
  // "increases to 2d8 at 11th level", "at 5th level (2d6)": the same die, more of them later.
  const steps = [...text.matchAll(/(\d+d\d+)\)?(?: damage)?,? (?:when you reach|once you reach|when you are|starting at|at|by) (?:level )?(\d+)/gi)].map((m) => [Number(m[2]), m[1], m.index])
    .concat([...text.matchAll(/(\d+)(?:st|nd|rd|th)(?: level)?,? \((\d+d\d+)\)/gi)].map((m) => [Number(m[1]), m[2], m.index + m[0].indexOf('(') + 1]))
    // "When you reach 14th level, the extra damage increases to 2d8."
    .concat([...text.matchAll(/(?:when you reach|at|starting at|beginning at) (?:level )?(\d+)(?:st|nd|rd|th)?(?: level)?,? (?:[^.;]{0,60}?)(?:increases?|becomes?|rises?|goes up)(?: to)? (\d+d\d+)/gi)].map((m) => [Number(m[1]), m[2], m.index + m[0].length - m[2].length]))
    .filter(([level]) => level > 1 && level <= 20);
  const first = out.find((r) => r.dice.length === 1 && !steps.some(([, , at]) => at === r.at));
  if (first && steps.length) {
    first.steps = steps.map(([level, dice]) => [level, dice]).sort((a, b) => a[0] - b[0]);
    return clean(out.filter((r) => !steps.some(([, , at]) => at === r.at)));
  }
  return clean(out);
}
/** The same amount told twice is one roll. */
const clean = (list) => {
  const seen = new Set();
  return list.filter((r) => { const key = JSON.stringify([r.to, r.dice, r.flat, r.type, r.types]); return !seen.has(key) && seen.add(key); }).map(({ at, end, ...r }) => r).slice(0, 6);
};

/* ------------------------------------------------------------------ */
/* when, how often, for what                                           */
/* ------------------------------------------------------------------ */

const WHEN = [['reaction', /\b(?:as a|use (?:a|your)|using (?:a|your)|take (?:a|your)|with your|expend(?:ing)? your|spend(?:ing)? your|you can use (?:this|your)) reaction\b/i],
  ['bonus', /\b(?:as (?:a|your)|use (?:a|your)|using (?:a|your)|take (?:a|your)|with (?:a|your)|requires a|spend(?:ing)? (?:a|your)) (?:free )?bonus action\b/i],
  ['action', /\b(?:as (?:an|a|your)|use (?:an|your)|using (?:an|your)|take (?:an?|the)|with (?:an|your)|requires an|spend(?:ing)? (?:an|your)) (?:magic |attack |utilize )?action\b/i]];

function whenIn(text) {
  const found = WHEN.map(([way, words]) => [way, text.search(words)]).filter(([, at]) => at >= 0).sort((a, b) => a[1] - b[1]);
  if (found.length) return found[0][0];
  if (/\b(?:when|whenever|if|once per turn,? when|each time) you (?:[a-z]+ ){0,3}(?:hit|damage|deal damage)\b/i.test(text)) return 'hit';
  return null;
}

const OWN_ATTACK = /\byou (?:can |may )?(?:\w+ )?make an? (?:\w+ ){0,3}attack\b|(?:^|[,.;:]\s*)make an? (?:\w+ ){0,3}attack\b/i;
const YOU_HIT = /\b(?:when(?:ever)?|if|after|time|turn) you (?!(?:are|were|get|would be) )(?:[a-z]+ ){0,3}hit\b(?! points?)/i;
/** Is it more on an attack that was rolled already: "when you hit"? One that makes an attack of its own is not. */
export const ridesOnHit = (text) => YOU_HIT.test(String(text || '')) && !OWN_ATTACK.test(String(text || ''));
/** Does what it does wait for an attack that hits: "when you hit", "on a hit", "make a melee spell attack"? Being hit does not count. */
export const waitsForHit = (text) => YOU_HIT.test(String(text || '')) || /\bon a hit\b|\bif (?:it|the attack|that attack|the \w+ attack) hits\b/i.test(String(text || '')) || OWN_ATTACK.test(String(text || ''));

const RESTS = '(?:finish|complete|take|finished)(?:ed|ing)? (?:an?|your next) ((?:short or long|short or a long|long or short|short|long)) rest';
const WHO = `(?:(half|twice) )?(?:your )?(?:(${ABIL}) (?:modifier|mod)|(proficiency bonus|pb)|(?:(?:${CLASSES}) level|level in this class)|(character level|level))`;

/** { max: a formula, recharge: 'short' | 'long' }, or null: it is not counted. `text` may be more than the part. */
export function usesIn(text) {
  const rest = re(`until you ${RESTS}`).exec(text) || re(`(?:when|after|whenever|each time) you ${RESTS}`).exec(text) || /\b(?:per|every|each|between) (short or long|short|long) rests?\b/i.exec(text)
    || /\bback on an? (short or long|short|long) rest/i.exec(text)
    || re(`\\b(?:must|have to|need to) ${RESTS}`).exec(text);
  const recharge = rest ? (/short/i.test(rest[1]) ? 'short' : 'long') : null;
  const many = re(`\\b(?:number of times|times|uses) (?:each day |per (?:short or long|short|long) rest )?equal to ${WHO}([^.;]{0,30})`).exec(text);
  if (many) {
    const [, times, ability, bonus, own] = many;
    const base = ability ? ABILITY[ability.toLowerCase()] : bonus ? 'pb' : own ? 'level' : 'classlevel';
    const flat = times ? (/half/i.test(times) ? `${base}/2` : `2*${base}`) : base;
    return { max: flat, min: 1, recharge: recharge || 'long' };
  }
  const said = re(`\\b(?:use|do|activate|invoke) (?:this(?: \\w+){0,3}|it|so) (once|twice|thrice|(?:${NUMBER}) times)\\b(?! (?:per|each|on (?:each|your)) turn)`).exec(text)
    || re(`\\b(once|twice|thrice|(?:${NUMBER}) times) (?:per|between|each) (?:short or long|short|long) rests?\\b`).exec(text);
  if (said && recharge) return { max: String(count(said[1].split(' ')[0]) || 1), recharge };
  if (recharge && re(`\\b(?:once|after|when) you(?:'ve| have)?(?: \\w+)? (?:use|used|do|done|activate|cast|revive|roll|make|gain|enter|create|summon|call|take|teleport|transform)\\w*\\b[^.]*\\b(?:can't|cannot|can not|must finish|must complete|until|before)\\b`).test(text)) return { max: '1', recharge };
  if (rest && /\b(?:can't|cannot|can not) (?:use|do|cast|activate|benefit|enter|take|invoke)\b[^.]*\buntil\b/i.test(text)) return { max: '1', recharge };
  if (rest && /\b(?:must|have to|need to) (?:finish|complete|take)\b/i.test(text)) return { max: '1', recharge };
  if (/\b(?:once (?:a|per|each) day|1\/day)\b/i.test(text)) return { max: '1', recharge: 'long' };
  return null;
}

const LEVELS = /\b(?:(?:at|reach(?:ing)?) )?(\d+)(?:st|nd|rd|th)(?: level)?\b/g;
/** "You have four superiority dice, which are d8s": { name, max, recharge, die }, or null. With "one more at 7th level" max goes by steps. */
export function poolIn(text, level = 1) {
  const m = re(`\\byou have (${NUMBER}) (?:(uses) of this (?:feature|ability)|((?:[a-z]+ ){0,2}(?:dice|points)))\\b(?:,? which are (d\\d+)s?)?`).exec(text);
  if (!m || /\bhit (?:dice|points)\b/i.test(m[0])) return null;
  const rest = re(`\\b(?:when|after|whenever|until) you ${RESTS}`).exec(text.slice(m.index));
  if (!rest) return null;
  const steps = [[level, count(m[1])]];
  for (const s of text.slice(m.index).split(/(?<=[.;])\s+/)) {
    if (!/\b(?:another|additional|one more|extra)\b/i.test(s) || !/\byou (?:gain|get|have)\b/i.test(s)) continue;
    for (const at of s.matchAll(LEVELS)) if (Number(at[1]) > steps.at(-1)[0] && Number(at[1]) <= 20) steps.push([Number(at[1]), steps.at(-1)[1] + 1]);
  }
  // Dice that grow are for the table to know the size of.
  const die = m[4] && !/\b(?:turn into|become|increase\w* to|change to) (?:a )?d\d+/i.test(text) ? { die: `1${m[4].toLowerCase()}` } : {};
  return { name: m[2] ? null : m[3].trim().replace(/\b[a-z]/g, (c) => c.toUpperCase()), max: steps.length > 1 ? steps : String(steps[0][1]), recharge: /short/i.test(rest[1]) ? 'short' : 'long', ...die };
}

/** What it costs each time: { resource, amount }, or null. "Unless you spend ..." is the price of one more, as `again`. */
function costIn(text, cls, name) {
  let cost = null;
  let again = null;
  let slot = false;
  for (const [pool, said] of POOLS) {
    const m = re(`\\b(?:spend|expend|using|use|cost(?:s|ing)?(?: of)?)(?:ing)? (?:up to )?(?:(${NUMBER}|an?) )?(?:or more )?(?:additional )?(?:uses? of |of )?(?:your )?(?:${said})\\b`).exec(text);
    if (!m || (/^use$/i.test(m[0].split(' ')[0]) && !/divinit|wild shape/i.test(m[0]))) continue;
    // A pool goes by the name of what one has: Channel Divinity and Rage are never a price in points.
    const price = { resource: pool, amount: count(m[1] || 1) || 1 };
    const around = `${text.slice(Math.max(0, m.index - 30), m.index)}|${text.slice(m.index + m[0].length, m.index + m[0].length + 50)}`;
    if (/\bunless you [^|]*\||\|[^.;]*\b(?:again|regain|restore)\b/i.test(around)) again ||= price; else cost ||= price;
  }
  if (!cost && /^channel divinity\b/i.test(name) && /cleric|paladin/.test(cls)) cost = { resource: 'Channel Divinity', amount: 1 };
  if (/\b(?:expend|spend)(?:ing)? (?:a|one|any)? ?(?:\d\w\w-level |level \d |warlock |sorcerer )?(?:spell slot|slot of)/i.test(text)) slot = true;
  const die = /\b(?:expend|spend)(?:ing)? (?:(\w+) )?(superiority|leadership|psionic(?: energy)?|psionic talent|exploit|maneuver) (?:die|dice)\b/i.exec(text)
    || /\b(?:expend|spend)(?:ing)? (?:(\w+) )?(psi|exploit|power|spirit|arcane|grit|fate|luck|blood) points?\b/i.exec(text);
  if (!cost && die) cost = { resource: `${die[2].replace(/\b[a-z]/g, (c) => c.toUpperCase())} ${/points?$/i.test(die[0]) ? 'Points' : 'Dice'}`, amount: count(die[1] || 1) || 1 };
  return { cost, again, slot };
}

/* ------------------------------------------------------------------ */
/* the saving throw of a foe                                           */
/* ------------------------------------------------------------------ */

const SAVE = re(`\\b(?:make|makes|making|succeeds?|succeeding|attempt|pass|roll)(?: on)?(?: with)? (?:an?|another|its|their)?\\s*(?:dc (\\d+) )?(${ABIL})(?:,? or (?:${ABIL}))?(?: \\([^)]*\\))? (?:saving throws?|saves?)\\b`, 'gi');

function saveIn(text) {
  for (const m of text.matchAll(SAVE)) {
    const before = text.slice(Math.max(0, m.index - 90), m.index).split(/[.;]/).at(-1);
    // "When you make a Constitution saving throw" is the hero's own.
    if (/\b(?:when(?:ever)?|if|each time|and|while|as|before|after|time) you (?:\w+ )?$|(?<!\b(?:of|to|from|by|near|with|see|against) )\byou (?:can |must |may |have to |would |automatically )?(?:\w+ )?$|\b(?:advantage|disadvantage|bonus) [^,]*$/i.test(before)) continue;
    const dc = re(`\\bDC\\b[^.;]{0,60}?8 ?\\+[^.;]*?(${ABIL})`).exec(text) || re(`\\b8 ?\\+[^.;)]*?(${ABIL}) mod`).exec(text);
    return { ability: ABILITY[m[2].toLowerCase()], dc: m[1] ? Number(m[1]) : dc ? ABILITY[dc[1].toLowerCase()] : 'spell',
      half: /\bhalf (?:as much|the|that|of the|of that|this)?\s*(?:\w+ )?damage\b/i.test(text) };
  }
  return null;
}

const SAVED = /\b(?:on a fail|fail(?:s|ed|ure)?|must (?:succeed|make))\b/i;
function statesIn(text) {
  const out = [];
  for (const s of text.split(/(?<=[.;])\s+/)) {
    if (/\b(?:immun\w*|advantage on|can't be|cannot be|resist)\b/i.test(s)) continue;
    // "Until you are incapacitated" says when it ends, not what it does.
    if (/\b(?:until|unless|ends? (?:early )?(?:if|when)|while|if|when) (?:you|it|they|the target|either)(?: \w+){0,2}(?:'re| are| is| fall| become)/i.test(s) && !SAVED.test(s)) continue;
    for (const m of s.matchAll(re(`\\b(?:be|is|are|become|becomes|becoming|and|or|knock(?:s|ed)?(?: it| them| the \\w+)?|falls?|has the|have the|you|being)(?: \\w+)? (${STATES})\\b`, 'gi'))) {
      const state = m[1].toLowerCase();
      if (!out.includes(state) && !/\b(?:already|not|isn't|aren't|while|if)\b/i.test(m[0])) out.push(state);
    }
  }
  return out;
}

function lastsIn(text) {
  const m = re(`\\b(?:for|lasts?(?: for)?) (?:up to )?(?:the next )?(${NUMBER}|a|an|minute|hour)? ?(round|minute|hour|day)s?\\b`).exec(text);
  if (m && !/\bfor (?:\w+ )?(?:rounds?|minutes?|hours?|days?) ago\b/.test(m[0])) return { n: count(m[1] || 1) || 1, unit: m[2].toLowerCase() };
  const turn = /\buntil the (start|end) of (your|its|their|the target's|the creature's|that creature's) (?:next )?turn\b/i.exec(text);
  return turn ? { until: turn[1].toLowerCase(), whose: /^your$/i.test(turn[2]) ? 'yours' : 'theirs' } : null;
}

/* ------------------------------------------------------------------ */
/* the parts of a feature                                              */
/* ------------------------------------------------------------------ */

const NAMED = /^\s*(?:[-*\u2022] )?(?:#{2,6} )?\*\*([^*\n]{2,70}?)[.:]?\*\*[.:]?\s*(.*)$/;

/** [{ name: null | string, text }], the first being what stands before any name. Tables are no words. */
function partsOf(text) {
  const parts = [{ name: null, text: [] }];
  for (const line of tidy(text).split(/\n+/)) {
    if (/^\s*\|/.test(line) || !line.trim()) continue;
    const m = NAMED.exec(line);
    if (m && /[a-z]/i.test(m[1]) && !/^(?:prerequisite|note|cost|requirement)s?$/i.test(m[1])) parts.push({ name: m[1].trim(), text: [m[2]] });
    else {
      const last = parts.at(-1);
      const said = line.replace(/\*\*|__|^\s*[-*\u2022] /g, '');
      // Another thing to do, in a paragraph of its own, is another button.
      if (last.text.some((t) => usable(t)) && WHEN.some(([, words]) => words.test(said)) && !/\b(?:ends?|dismiss|extinguish)\b/i.test(said.split(/[.]/)[0])) parts.push({ name: last.name, more: true, text: [said] });
      else last.text.push(said);
    }
  }
  return parts.map((p) => ({ ...p, text: p.text.join('\n').trim() })).filter((p) => p.text);
}
const usable = (t) => WHEN.some(([, words]) => words.test(t));

/**
 * The cards of one feature: [{ name, when, uses, cost, again, slot, rolls, save, conditions, lasts, range, area, targets, all, chosen, text }].
 * One that only tells something, or that the sheet counts by itself, has none.
 */
export function cardsOf(feature, cls = '') {
  // How a class casts at all is on the sheet as spell slots.
  if (/^(?:spellcasting|pact magic|expanded spell list)$/i.test(String(feature.name || '').trim())) return [];
  const parts = partsOf(feature.text);
  const plain = parts.filter((p) => !p.name).map((p) => p.text).join('\n');
  const shared = usesIn(plain);
  const named = parts.filter((p) => p.name).length;
  const chosen = named > 1 && /\b(?:one of the following|of your choice|choose|you learn|options?|select)\b/i.test(plain);
  const out = [];
  for (const p of parts) {
    const { text } = p;
    const when = whenIn(text);
    const { cost, again, slot } = costIn(text, String(cls).toLowerCase(), p.name || feature.name);
    const rolls = rollsIn(text);
    const save = saveIn(text);
    const uses = (p.name ? usesIn(text) : null) || shared;
    // The lead of a list says how often. What is done stands in the list.
    if (!(when && when !== 'hit') && !rolls.length && !save && !cost && !slot && !(uses && !named)) continue;
    const area = /\b(\d+)[- ](?:foot|feet)[- ](?:(?:radius|long|wide|tall)[, -]*(?:\d+[- ](?:foot|feet)[- ]\w+ )?)?(cone|cube|line|sphere|radius|cylinder|emanation|circle)\b/i.exec(text)
      || /\b(\d+)[- ](?:foot|feet)[- ](radius)\b/i.exec(text);
    const range = /\bwithin (\d+) feet\b/i.exec(text) || /\brange of (\d+) feet\b/i.exec(text);
    const targets = re(`\\b(?:up to )?(two|three|four|five|six|\\d+) (?:other |willing |different )*(?:creatures|targets|allies|enemies)\\b`).exec(text);
    const conditions = save || when ? statesIn(text) : [];
    const lasts = lastsIn(text);
    out.push({
      name: p.name ? p.name : feature.name, ...(p.more ? { more: true } : {}), when: when || 'free',
      ...(uses ? { uses, own: Boolean(p.name && usesIn(text)) } : {}), ...(cost ? { cost } : {}), ...(again ? { again } : {}), ...(slot ? { slot } : {}),
      rolls, ...(save ? { save } : {}), ...(conditions.length ? { conditions } : {}), ...(lasts ? { lasts } : {}),
      ...(range ? { range: Number(range[1]) } : {}), ...(area ? { area: { size: Number(area[1]), shape: area[2].toLowerCase() } } : {}),
      ...(targets ? { targets: count(targets[1]) } : {}), ...(/\beach (?:\w+ ){0,2}(?:creature|enemy|foe|ally)\b/i.test(text) ? { all: true } : {}),
      ...(chosen && p.name ? { chosen: true } : {}), text,
    });
  }
  // Two buttons never have one name.
  const seen = {};
  for (const c of out) { seen[c.name] = (seen[c.name] || 0) + 1; if (seen[c.name] > 1) c.name = `${c.name} (${seen[c.name]})`; delete c.more; }
  return out;
}

/* ------------------------------------------------------------------ */
/* the cards, as rules of the feature                                  */
/* ------------------------------------------------------------------ */

/* ---- in a talk ---- */

/** The skills somebody is talked round with (approaches in data/social.json), by the words of a book. */
const TALKS = { persuasion: 'persuasion', deception: 'deception', intimidation: 'intimidation', performance: 'performance', insight: 'insight',
  investigation: 'investigation', 'animal handling': 'animal handling' };
const OF_ABILITY = { charisma: ['persuasion', 'deception', 'intimidation', 'performance'], wisdom: ['insight', 'animal handling'], intelligence: ['investigation'] };
/** The skills whose checks a sentence speaks of. */
function skillsIn(s) {
  if (!/\bchecks?\b/i.test(s)) return [];
  const named = Object.keys(TALKS).filter((k) => re(`\\b${k}\\b`).test(s));
  if (named.length) return named;
  const all = Object.entries(OF_ABILITY).filter(([a]) => re(`\\b${a} (?:ability )?checks?\\b|\\b${a}(?:,| or| and) [^.]{0,40}\\bchecks?\\b`).test(s)).flatMap(([, list]) => list);
  if (all.length || !/\bability checks?\b(?! (?:using|with|made with))/i.test(s) || !/\byou\b|\byour ability check/i.test(s) || re(`\\b(?:${ABIL})\\b`).test(s)) return all;
  return Object.assign(Object.keys(TALKS), { any: true });
}
const ONLY_WHEN = /\b(?:if|while(?! you're a member)|related to|against|interact\w*|about|involving|but only|wearing|disguised?|to (?!the\b|your\b|a\b|any\b|all\b|half\b|double\b)[a-z]+|instead|for the next|made (?:to|with|against)|targeting|directed at)\b/i;

/**
 * What a feature brings to a check that a talk is rolled with: [{ name, skills, up, add, least, twice, only, cost }].
 * `add` is { dice, flat } or { pool } for one die of that pool, `least` what a low d20 counts as at least, `twice` is
 * "double your proficiency bonus", and `only` the sentence when it holds only sometimes: whether it does now is for the table to say.
 */
export function talkOf(feature, cls = '') {
  const out = [];
  for (const p of partsOf(feature.text)) {
    const { cost } = costIn(p.text, String(cls).toLowerCase(), p.name || feature.name);
    for (const s of p.text.replace(/\n+/g, ' ').split(/(?<=[.;])\s+/)) {
      const skills = skillsIn(s);
      // What somebody else rolls, or rolls against the hero, is none of theirs.
      if (!skills.length || /\b(?:contested|instead of|creatures? (?:has|have|makes?)|they (?:have|make)|it has|disadvantage)\b/i.test(s)) continue;
      const least = /\btreat (?:a|any|the)?[^.]{0,30}?\b(\d+) or (?:lower|less)[^.]{0,30}?\bas an? (\d+)/i.exec(s);
      const twice = /\b(?:double|twice) your proficiency bonus\b|\bproficiency bonus is doubled\b/i.test(s);
      const more = /\b(?:a|an additional|gain an?) bonus[^.]{0,60}?\bequal to (?:one roll of )?/i.exec(s) || /\badd (?:an extra |an additional )?(?=(?:your|half|twice|\d*d\d|a d\d))/i.exec(s);
      const plus = /\+(\d+) bonus to (?!your (?:armor|ac\b|attack|damage|sav))[^.;]{0,90}\b(?:checks?|rolls?)\b/i.exec(s);
      const pool = /\badd (?:the|a|one|that) (superiority|leadership|psionic|ember|exploit)(?: energy)? die\b/i.exec(s);
      const amount = plus ? { dice: [], flat: plus[1] } : more && !twice ? amountAt(s.slice(more.index + more[0].length).replace(/^(an?) (?=d\d)/i, '')) : null;
      const add = pool ? { pool: `${pool[1].charAt(0).toUpperCase()}${pool[1].slice(1).toLowerCase()} Dice` } : amount ? { dice: amount.dice, flat: amount.flat, ...(amount.least ? { least: amount.least } : {}) } : null;
      const up = /\b(?:gain|gaining|have|having|with|gives? you|giving you|granting you|grants? you) (?:\w+ )?advantage\b|\badvantage on\b/i.test(s);
      // Expertise in a skill that was chosen is on the sheet, and a check of no kind that is named is asked about.
      if ((!up && !add && !least && !twice) || (skills.any && twice)) continue;
      const said = s.replace(/^(?:when(?:ever)?|if) you make [^,]{0,140}checks?,? /i, '');
      out.push({ name: p.name || feature.name, skills, ...(up ? { up: true } : {}), ...(add ? { add } : {}), ...(least ? { least: Number(least[2]) } : {}), ...(twice ? { twice: true } : {}),
        ...(ONLY_WHEN.test(said) || skills.any ? { only: brief(s) } : {}), ...(cost ? { cost } : {}),
        ...(/\bfor (?:the next )?(?:\d+|one|an?) (?:minutes?|hours?)\b/i.test(s) ? { lasting: true } : {}) });
    }
  }
  return out;
}

/** Does it do something to whoever one talks to, or say something of them? For the list a talk shows. */
const SOCIAL = /\b(?:charm(?:ed|s)?|telepath\w*|surface thoughts|read (?:its|their|the \w+'s) (?:thoughts|mind|heart)|(?:deliberate )?lies?\b|lying|friendly (?:acquaintance|to you|toward)|hostile to you|attitude|persuade|convince|conversation|converse|rumou?rs?|speak (?:with|to) (?:it|them|any|the)|share a language|its alignment|disguise|appearance|learn (?:its|their|one|two) [^.]{0,40}(?:secret|emotion|fear|want|desire|motive))\b/i;
export const isSocial = (text) => SOCIAL.test(tidy(text).replace(/\b(?:immun\w+|can't be|cannot be|resist\w*|saving throws? (?:against|to (?:avoid|resist))) [^.;]{0,60}/gi, ''));

/** When somebody has to think of a feature that nothing on the sheet does for them. The first that fits. */
const MOMENTS = [['When you talk to somebody', /\b(?:telepath\w*|language|persuasion|deception|intimidation|insight|performance|charisma checks?|charm\w*|lying)\b/i], ['When you roll Initiative', /\broll (?:for )?initiative|\binitiative rolls?|first round|start of (?:a|the) (?:combat|fight)/i],
  ['When you attack or hit', /\bwhen(?:ever)? you (?:\w+ ){0,3}(?:hit|attack|miss|score|make an? (?:\w+ )?attack)|\byour (?:\w+ )?attacks?\b|\battack rolls? you make|\bweapons? (?:strikes?|attacks?)/i],
  ['When you cast a spell', /\bwhen(?:ever)? you (?:\w+ )?cast|\b(?:after|if) you cast|\bspells? you cast|\bcantrip/i],
  ['When you or a friend is hurt', /\b(?:reduced|drops?|fall) to (?:0|zero)|\b0 hit points|\bdeath sav|\bwhen(?:ever)? (?:you|a|an) [^.]{0,60}\b(?:takes? damage|is hit|are hit|would take)|\battacks? against you\b/i],
  ['When you make a check or a save', /\b(?:ability |skill )?checks?\b|\bsaving throws?\b/i],
  ['When you rest', /\b(?:finish|end of|complete|during) (?:an?|your|each) (?:short|long|short or long|long or short) rest/i],
  ['On your turn', /\b(?:on|at the start of|start) (?:each of )?your turns?\b|\bmove(?:ment)?\b|\bspeed\b/i]];
const STORY = /^(?:tenets?|oath tenets?|restrictions?|creed)\b|\btenets$/i;
const LEAD = re(`^(?:(?:starting|beginning|also|additionally)?,? ?(?:(?:at|by|from|when you reach|once you reach) (?:the )?\\d+(?:st|nd|rd|th)[- ]level|when you (?:choose|adopt|enter|select|take)[^,.]{0,60}|by the time[^,.]{0,60})(?: in this class)?,? )`);

/** { when, words } for one that is only told, { spells: true } for a list of spells, { story: true } for how somebody lives. */
export function remindOf(feature) {
  const text = tidy(feature.text);
  if (!text.trim()) return null;
  if (STORY.test(feature.name || '')) return { story: true };
  if (/^\s*\|.*\bspells?\b/im.test(text) || /\bspell list\b/i.test(feature.name || '')) return { spells: true };
  const plain = text.replace(/\*\*|__/g, '').split('\n').filter((l) => !/^\s*\|/.test(l)).join(' ').replace(/\s+/g, ' ').trim();
  const said = plain.split(/(?<=[.!?])\s+(?=[A-Z"(-])/);
  for (const [when, words] of MOMENTS) {
    const s = said.find((x) => words.test(x));
    if (s) return { when, words: brief(s) };
  }
  return { when: 'Always', words: brief(said.find((x) => /\byou (?:can|gain|have|learn|are|no longer|know|don't)\b/i.test(x)) || said[0]) };
}
const brief = (s) => {
  const x = s.replace(LEAD, '');
  const whole = x.charAt(0).toUpperCase() + x.slice(1);
  return whole.length > 240 ? `${whole.slice(0, 236).replace(/\s+\S*$/, '')} ...` : whole;
};

const PRESSED = new Set(['action_option', 'reaction_option', 'self_help', 'hit_effect', 'damage_rider', 'toggle']);
const squeeze = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, '');
const TIME = { action: 'action', bonus: 'bonus', reaction: 'reaction', hit: 'free', free: 'free' };

/** A feature with its cards among its rules. What is there already is kept, and not told a second time. */
export function withCards(feature, cls) {
  const had = (feature.effects || []).filter((e) => e && e.type !== 'narrative_only');
  if (feature.cards === false) return feature;
  const pressed = had.filter((e) => PRESSED.has(e.type));
  const effects = [...had];
  const talk = talkOf(feature, cls);
  const pools = had.filter((e) => e.type === 'resource');
  const kept = poolIn(tidy(feature.text), Number(feature.level) || 1);
  if (kept && !pools.length) {
    const own = { type: 'resource', ...kept, name: kept.name || feature.name, made: true };
    pools.push(own);
    effects.push(own);
  }
  for (const c of cardsOf(feature, cls)) {
    const twin = pressed.find((e) => /^(?:action|reaction)_option$/.test(e.type) && squeeze(e.name) === squeeze(c.name));
    const same = twin || (pressed.length === 1 ? pressed[0] : null);
    // A box beside the attacks, a switch or a button of its own does it already.
    if (same && !twin && (same.type === 'damage_rider' ? c.when === 'hit' && !c.save : same.type === 'toggle' ? !c.rolls.length && !c.save : true)
      && !/_option$/.test(same.type)) continue;
    const pays = [];
    if (c.uses) {
      const name = c.own ? c.name : feature.name;
      const pool = pools.find((e) => [c.name, feature.name].some((n) => squeeze(n) === squeeze(e.name)));
      if (!pool) {
        const made = { type: 'resource', name, max: c.uses.max, recharge: c.uses.recharge, ...(c.uses.min ? { min: c.uses.min } : {}), made: true };
        pools.push(made);
        effects.push(made);
      }
      pays.push({ resource: pool?.name || name, amount: 1 });
    }
    if (c.cost && !pays.some((x) => x.resource === c.cost.resource)) pays.push(c.cost);
    for (const cost of [twin?.cost].filter((x) => x?.resource)) if (!pays.some((x) => x.resource === cost.resource)) pays.push(cost);
    const { text, name, when, uses, own, cost, save, ...facts } = c;
    const rule = { ...(twin || {}), type: 'action_option', name: twin?.name || name, action: when, time: TIME[when], ...(pays.length ? { cost: pays[0] } : {}),
      ...(save || twin?.save ? { save: twin?.save || { ability: save.ability, dc: save.dc } } : {}), text, card: { ...facts, ...(isSocial(text) ? { social: true } : {}), when, pays, half: Boolean(save?.half) } };
    if (twin?.type === 'action_option') effects[effects.indexOf(twin)] = rule; else effects.push(rule);
  }
  const remind = effects.length ? null : remindOf(feature);
  const note = { ...(remind ? { remind } : {}), ...(talk.length ? { talk } : {}), ...(isSocial(feature.text) ? { social: true } : {}) };
  // The sheet hands on the rules of a feature and nothing else of it, so what is only said of it goes as one that does nothing.
  if (Object.keys(note).length) effects.push({ type: 'narrative_only', note });
  return effects.length ? { ...feature, effects } : feature;
}

/**
 * What the sheet makes of the words by itself, beside the rules that are ticked: { cards: [words], pools: [name], remind, talk }.
 * For the review and the library, where there is no hero to count with.
 */
export function madeOf(feature, cls = '') {
  const effects = withCards({ ...feature, cards: undefined }, cls).effects || [];
  const { remind, talk } = noteOf({ effects });
  const cards = effects.filter((e) => e.card && !e.card.more).map((e) => [e.name, PRESSED_AS[e.card.when], ...e.card.rolls.map((r) => rollWords(r)),
    e.save || e.card.save ? `${String((e.card.save || e.save).ability).toUpperCase()} save` : null, ...(e.card.conditions || [])].filter(Boolean));
  return { cards, pools: effects.filter((e) => e.type === 'resource' && e.made).map((e) => e.name), remind: remind || null, talk: talk || [] };
}
const PRESSED_AS = { action: 'Action', bonus: 'Bonus Action', reaction: 'Reaction', hit: 'On a hit' };
const GIVES = { damage: 'damage', heal: 'Hit Points back', temp: 'temporary Hit Points', less: 'off the damage', add: 'to add', roll: 'to roll' };
const rollWords = (r) => [r.dice.join('+') || null, r.type || r.types?.join(' or '), GIVES[r.to]].filter(Boolean).join(' ');

/** What was read of a feature on the sheet besides its rules: { remind, talk, social }. */
export const noteOf = (f) => (f.effects || []).find((e) => e?.note)?.note || {};

const made = new WeakMap();
/** The same record with its features as withCards() has them, worked out when somebody asks for them and once. */
export function enlivened(record) {
  if (!record || !Array.isArray(record.features)) return record;
  let out = made.get(record);
  if (!out) {
    let list = null;
    const cls = record.kind === 'class' ? record.name : record.class;
    out = Object.defineProperty({ ...record }, 'features', { enumerable: true, configurable: true,
      get: () => (list ||= record.features.map((f) => (f && typeof f === 'object' ? withCards(f, cls) : f))) });
    made.set(record, out);
  }
  return out;
}
