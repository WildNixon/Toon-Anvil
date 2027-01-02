/**
 * PEOPLE FOUND - who is in a book, found by how books speak of people: what
 * stands beside a name, and what the name does. No service is asked.
 *
 * It is a FIRST GUESS. The DM looks it over with the rest of the adventure
 * (modes/dm/adventure.js), the surest first, and what is not sure is not
 * ticked. Nobody in it is shown to a player, and nobody gets a picture or a
 * voice by it.
 *
 * What it cannot do: find somebody who has no name, or tell two people of one
 * name apart. Two names for one person are asked and not decided.
 */

import { SMALL } from './spellings.js';

const str = (x) => (typeof x === 'string' ? x : '');
const list = (x) => (Array.isArray(x) ? x : []);
const plain = (x) => str(x).trim().toLowerCase().replace(/\s+/g, ' ');
const safe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/['\u2019]/g, "['\u2019]");

export const MOST_PEOPLE = 120;
const SURE = 5;

/* ---- what words say ---- */

const RANK = 'captain|commander|lieutenant|sergeant|general|admiral|king|queen|prince|princess|lord|lady|baron|baroness|count|countess|duke|duchess|earl|sir|dame|chief|chieftain|elder|mayor|governor|warden|steward|master|mistress|matron|mother|father|brother|sister|high priest|high priestess|archpriest|archmage|archdruid|emperor|empress|abbot|abbess|professor|doctor|uncle|aunt|old|young|magistrate|burgomaster|warlord|foreman|headman|boss';
const TRADE = `${RANK}|priest(?:ess)?|acolyte|cleric|druid|monk|paladin|ranger|wizard|sorcerer|sorceress|warlock|witch|hag|bard|rogue|thief|assassin|spy|scout|guard|knight|squire|soldier|mercenary|veteran|hunter|guide|sailor|pirate|smuggler|bandit|cultist|prophet|seer|oracle|healer|alchemist|herbalist|apothecary|merchant|trader|shopkeeper|innkeeper|barkeep|bartender|brewer|baker|cook|butcher|smith|blacksmith|weaponsmith|armou?rer|jeweler|weaver|tailor|carpenter|mason|miner|miller|farmer|fisher(?:man|woman)?|ferry(?:man|woman)|shepherd|scholar|sage|librarian|scribe|historian|cartographer|explorer|inventor|artisan|sculptor|painter|musician|minstrel|jester|noble(?:man|woman)?|servant|slave|prisoner|captive|orphan|urchin|beggar|gravedigger|leader|ruler|owner|keeper|advisor|counselor|ambassador|envoy|emissary|agent|messenger|apprentice|champion|hero|villain|ghost|vampire|lich|dragon|wife|husband|widow|widower|son|daughter|cousin|twin|nephew|niece|friend|rival|lover|man|woman|boy|girl|child`;
const FOLK = 'human|elf|half-elf|dwarf|halfling|gnome|half-orc|orc|tiefling|dragonborn|goliath|goblin|hobgoblin|bugbear|kobold|drow|duergar|svirfneblin|myconid|giant|ogre|troll|satyr|centaur|merfolk|lizardfolk|tabaxi|kenku|aarakocra|genasi|aasimar|minotaur|gnoll|derro|quaggoth|kuo-toa';
const KIN = `(?:${TRADE}|${FOLK})`;
const SAYS = 'says|asks|tells|whispers|shouts|explains|replies|answers|warns|greets|begs|promises|offers|agrees|refuses|demands|insists|suggests|claims|admits|lies|speaks|knows|believes|thinks|suspects|remembers|hopes|fears|wants|wishes|seeks|plans|intends|plots|hates|loves|trusts|distrusts|despises|worships|serves|leads|rules|commands|runs|owns|sells|buys|lives|works|waits|sits|stands|sleeps|hides|flees|fights|attacks|surrenders|joins|accompanies|travels|carries|wears|wields|keeps|needs|pays|hires|smiles|laughs|nods|invites|introduces|negotiates|has (?:been|a|an|no|lost|taken|seen|heard)|is (?:willing|eager|afraid|a|an|the|not|in|here|too|one|known|friendly|hostile|indifferent|convinced|interested|loyal)';
const WANTS = /\b(?:wants?|wish(?:es)?|hopes?|seeks?|plans?|intends?|plots?|longs?|yearns?|needs?|desires?|dreams? of|would like|goal is|is looking for|asks? the (?:party|characters|adventurers|heroes))\b/i;
const HERE = /\b(?:is here|are here|sits|sit|stands|stand|waits|wait|greets|greet|works|sells|lives|sleeps|runs|lurks|hides|paces|lies|kneels|guards|dwells|resides|rests|tends|is (?:held|kept|chained|locked|found|imprisoned) (?:here|in)|can be found|occup(?:y|ies)|meets?|welcomes?|holds court|attacks?|approach(?:es)?)\b/i;
const AWAY = /\b(?:was|were|had|once|long ago|years ago|ago|died|dead|slain|killed|buried|left|fled|departed|formerly|in the (?:past|old days)|sent by|sent the|served|wrote|written by|told of|heard of|rumou?r|legend)\b/i;
const NO_ONE = new Set(('he she they it we you i his her their its our your this that these those who what when where which why how if then there here a an the and but or nor for so yet as at by in of on to with from into onto after before during while until since unless although though because however meanwhile '
  + 'each every any all some many most few several both either neither no not nothing none one two three four five six seven eight nine ten once twice now today tomorrow yesterday '
  + 'characters character party adventurers players player dm dungeon master npc npcs chapter part appendix page table map area room level treasure creature creatures development hit points actions action bonus reaction reactions languages common challenge senses speed armor class '
  + 'strength dexterity constitution intelligence wisdom charisma perception persuasion deception intimidation insight investigation arcana history nature religion medicine survival stealth athletics acrobatics '
  + 'additionally alternatively finally eventually suddenly similarly attitude attitudes ideal ideals bond bonds flaw flaws boon boons trait traits roleplaying objective objectives rewards reward '
  + 'north south east west northern southern eastern western monday tuesday wednesday thursday friday saturday sunday dc ac hp xp gp sp cp pp cr large small medium huge tiny gargantuan neutral lawful chaotic good evil '
  + 'common undercommon elvish dwarvish giant gnomish goblin halfling draconic orc infernal abyssal celestial sylvan primordial druidic deep speech abyss hells underdark feywild shadowfell').split(/\s+/));
// What a name has in it that is a place, a thing, a time or a group.
const THING = /\b(?:(?:city|town|village|port|fort|castle|keep|tower|temple|shrine|hall|house|inn|tavern|gate|bridge|road|street|river|lake|sea|bay|coast|isle|islands?|forest|woods?|hills?|mountains?|peaks?|valley|vale|marsh|swamp|desert|caverns?|caves?|tunnels?|mines?|depths|deep|library|market|square|district|quarter|garden|grove|tomb|crypt|vault|maze|labyrinth|pit|pool|falls|spire|throne|realm|kingdom|empire|plane|world|sword|blade|axe|staff|wand|ring|cloak|amulet|book|scroll|tome|potion|stone|orb|crown|mask|shield|hammer|bow|dagger|armor|guild|order|cult|clan|brotherhood|council|circle|company|league|legion|watch|church|war|battle|day|night|festival|year|age|ritual|rite|chapter|appendix|encounters?|manual|guide|monsters?|magic|spell|check|throw|attack|ship|deck)s?)$/i;
const DIVINE = '(?:god|goddess|deity|demigod|demon lord|demon prince|prince of demons|archdevil|archfey|patron)';

/* ---- names ---- */

const W = "\\p{Lu}[\\p{Ll}\\p{M}]+(?:['\u2019-]\\p{L}[\\p{Ll}\\p{M}]+)*|\\p{Lu}['\u2019]\\p{Lu}?[\\p{Ll}\\p{M}]+(?:['\u2019-]\\p{L}[\\p{Ll}\\p{M}]+)*";
const NAME = new RegExp(`(?<![\\p{L}\\p{N}'\u2019-])(?:${W})(?: (?:["\u201c](?:${W})["\u201d] |(?:of|the|von|van|de|del|di|al|ibn) )?(?:${W})){0,3}(?![\\p{L}\\p{N}])`, 'gu');
const own = (w) => w.replace(/['\u2019]s$/u, '');
const ONLY_TITLE = new RegExp(`^(?:${RANK})$`, 'i');
const TITLE = new RegExp(`^(?:(?:${RANK}) )+`, 'i');

const sentencesOf = (text) => str(text).replace(/\b(Mr|Mrs|Ms|Dr|St)\./g, '$1').split(/\n+|(?<=[.!?]["\u201d\u2019)]?)\s+(?=["\u201c(]?\p{Lu})/u).map((s) => s.trim()).filter(Boolean);
const unmarked = (t) => str(t).replace(/\[([^[\]\n]*)\]\([^()\n]*\)/g, '$1').replace(/[*_#>]+/g, '').replace(/[ \t]+/g, ' ');
const word = (name) => new RegExp(`(?<![\\p{L}\\p{N}])${safe(name)}(?![\\p{L}\\p{N}])`, 'u');

const MID = "(?:(?!(?:if|by|see|who|that|when|and|or|with|is|are)\\b)[\\w'\u2019-]+ )";
const PLACED = "(?: (?:of|from|in) (?:the )?[\\p{L}'\u2019-]+(?: \\p{Lu}[\\p{L}'\u2019-]+)?)?";
const AFTER = {
  paren: new RegExp("^,? \\((?!see\\b)([^()]{2,90})\\)", 'iu'),
  apposed: new RegExp(`^, (?:an?|the|their|his|her|its|once an?|now an?) (${MID}{0,4}${KIN}\\b${PLACED})`, 'iu'),
  is: new RegExp(`^ (?:is|was) (?:an?|the|their|his|her) (${MID}{0,4}${KIN}\\b${PLACED})`, 'iu'),
  does: new RegExp(`^ (?:\\w+ly )?(?:${SAYS})\\b`, 'iu'),
  who: /^(?:, who\b| (?:him|her)self\b)/iu,
  has: /^['\u2019]s? (?:\w+ )?(?:wife|husband|brother|sister|son|daughter|father|mother|face|eyes|voice|plans?|orders?|guards?|men|followers|body|trust|life|death|help|goal|spirit|ghost)\b/iu,
  god: new RegExp(`^,? (?:is )?(?:the |an? )?(?:[\\w-]+ ){0,2}${DIVINE}\\b`, 'iu'),
  place: /^['\u2019]s (?:streets?|gates?|walls?|people|citizens|districts?|harbou?r|taverns?|outskirts|inhabitants|market|populace|members|agents)\b/iu,
};
const BEFORE = {
  named: new RegExp(`(?:^|[^\\p{L}-])(${MID}{0,2}${KIN})(?: (?:is|was))?,? (?:named|called|by the name of) $`, 'iu'),
  trade: new RegExp(`(?:^|[^\\p{L}-])((?:\\p{Ll}[\\w-]+ )?${KIN}),? $`, 'iu'),
  met: /\b(?:asks?|tells?|helps?|convinces?|persuades?|meets?|speaks? (?:with|to)|talks? (?:with|to)|attacks?|kills?|rescues?|frees?|trusts?|questions?|follows?|according to|loyal to|allied with|sent by|led by|ruled by|owned by|run by|held by) $/iu,
  god: new RegExp(`\\b(?:${DIVINE},?|(?:temple|shrine|worship(?:s|ers?)?|priest(?:s|ess|esses)?|clerics?|altar|faithful|symbol|image|statues?|aspect|avatar) (?:of|to)) $`, 'iu'),
  place: /\b(?:in|to|into|near|from|toward|towards|outside|inside|around|within|reach(?:es)?|leaves?|leaving|arrives? (?:in|at)|returns? to|travels? to|way to|road to|city of|town of|village of|(?:members?|agents?|forces|ranks) of) $/iu,
};
const KIND_WORD = new RegExp(`\\b(?:male|female|nonbinary|${KIN})\\b`, 'iu');
const MADE = /^(?:[LNC][GNE]|N|(?:lawful|neutral|chaotic)(?: (?:good|neutral|evil))?|unaligned)\b,? ?/i;

/** What the words beside a name say: { score, role: [weight, words], god, place }. Each says something only once in a sentence. */
function evidence(line, at, name) {
  const before = line.slice(Math.max(0, at - 70), at);
  const after = line.slice(at + name.length, at + name.length + 120);
  const out = { score: 0, role: null, god: AFTER.god.test(after) || BEFORE.god.test(before), place: AFTER.place.test(after) || BEFORE.place.test(before) };
  const say = (n, role = '') => { out.score += n; if (role && (!out.role || out.role[0] < n)) out.role = [n, role]; };
  // "Tilda Marsh (NE female human priest)", the way a book brings somebody in.
  const paren = AFTER.paren.exec(after)?.[1];
  if (paren && KIND_WORD.test(paren)) { if (MADE.test(paren) || /\b(?:male|female|nonbinary)\b/i.test(paren)) say(5, paren.replace(MADE, '')); else say(3, paren); }
  for (const how of ['apposed', 'is']) { const m = AFTER[how].exec(after); if (m) say(3, m[1]); }
  const named = BEFORE.named.exec(before);
  const trade = !named && BEFORE.trade.exec(before);
  if (named) say(4, named[1].replace(/^.*\b(?:an?|the|is)\s+/i, '')); else if (trade) say(2.5, trade[1].replace(/^.*\b(?:an?|the|of|to|is|from|by|with|as)\s+/i, ''));
  const rank = TITLE.exec(name);
  if (rank) say(3, rank[0].trim());
  if (AFTER.does.test(after)) say(2);
  if (AFTER.who.test(after) || AFTER.has.test(after)) say(2);
  if (BEFORE.met.test(before)) say(2);
  return out;
}

/** One sentence of the book, short enough for a card. */
const short = (s, n = 240) => (s.length > n ? `${s.slice(0, n).replace(/\s+\S*$/, '')}\u2026` : s);

/**
 * `sections` in reading order: [{ key, title, text, page, front }]. What is
 * known already: `kinds` the names of stat blocks [{ id, name }], `not` names
 * that are no people (the factions, the regions, items, spells), `title` of the book.
 *
 * Answers [{ key, name, names, role, where: [section keys], want, said: [{ text, page }],
 * foe: { id, name } or null, n, score, sure, maybe: [keys] }], the surest first.
 * `names` are all the ways the text calls them. `maybe` are others who may be the same one.
 */
export function peopleFound(sections, { kinds = [], not = [], title = '' } = {}) {
  const rows = sections.filter((s) => !s.front).map((s) => ({ ...s, lines: sentencesOf(unmarked(s.text)) }));
  const all = rows.flatMap((s) => s.lines).join('\n');
  // A word that stands small too is a word.
  const small = new Map();
  for (const [w] of all.matchAll(/(?<![\p{L}\p{N}'\u2019-])\p{Ll}[\p{Ll}\p{M}]+/gu)) small.set(w, (small.get(w) || 0) + 1);
  const big = new Map();
  for (const [w] of all.matchAll(/(?<![\p{L}\p{N}'\u2019-])\p{Lu}[\p{Ll}\p{M}]+/gu)) big.set(w, (big.get(w) || 0) + 1);
  const taken = new Set([...not, title, ...kinds.map((k) => k.name)].filter(Boolean).flatMap((n) => [plain(n), plain(n).replace(/^the /, '')]));
  const wordy = (w) => NO_ONE.has(w.toLowerCase()) || SMALL.has(w.toLowerCase()) || (small.get(w.toLowerCase()) || 0) * 10 >= (big.get(w) || 1);
  /** "When Captain Vane" -> "Captain Vane": words before and after that are no names go. */
  const trimmed = (said) => {
    let parts = own(said).split(' ');
    while (parts.length && wordy(parts[0]) && !TITLE.test(`${parts[0]} `)) parts = parts.slice(1);
    while (parts.length && (wordy(parts.at(-1)) && !/["\u201d]$/.test(parts.at(-1)) && !(parts.length > 2 && /^(?:the|of)$/.test(parts.at(-2))))) parts = parts.slice(0, -1);
    while (/^(?:of|the|von|van|de|del|di|al|ibn)$/.test(parts.at(-1) || '')) parts = parts.slice(0, -1);
    return parts.join(' ');
  };

  const found = new Map();
  rows.forEach((row) => row.lines.forEach((line) => {
    for (const m of line.matchAll(NAME)) {
      const name = trimmed(m[0]);
      if (name.length < 3 || ONLY_TITLE.test(name) || /^of /.test(name.replace(TITLE, '')) || taken.has(plain(name))) continue;
      const it = found.get(name) || { name, n: 0, score: 0, god: 0, place: 0, inside: 0, roles: [], seen: [] };
      found.set(name, it);
      const at = m.index + m[0].indexOf(name);
      const e = evidence(line, at, name);
      it.n += 1;
      it.inside += /[\p{L},] $/u.test(line.slice(0, at)) ? 1 : 0;
      it.score += e.score;
      it.god += e.god ? 1 : 0;
      it.place += e.place ? 1 : 0;
      if (e.role) it.roles.push(e.role);
      it.seen.push({ row, line, score: e.score });
    }
  }));

  /* one person, called in more than one way */
  const bare = (name) => name.replace(TITLE, '').replace(/ ?["\u201c][^"\u201d]*["\u201d]/, '');
  const people = new Map();      // the full name -> all that was found under it
  const into = (key, it) => {
    const had = people.get(key) || { key, name: key, names: new Set(), n: 0, score: 0, god: 0, place: 0, inside: 0, roles: [], seen: [], titles: [] };
    people.set(key, had);
    had.names.add(it.name);
    for (const k of ['n', 'score', 'god', 'place', 'inside']) had[k] += it[k];
    had.roles.push(...it.roles);
    had.seen.push(...it.seen);
    const t = TITLE.exec(it.name);
    if (t) had.titles.push(t[0].trim());
  };
  const whole = [...found.values()].filter((it) => bare(it.name).includes(' '));
  const ones = [...found.values()].filter((it) => !bare(it.name).includes(' '));
  for (const it of whole) into(bare(it.name), it);
  const wholes = [...people.values()].filter((p) => p.n > 1 || p.score >= 3).map((p) => p.key);
  for (const it of ones) {
    const b = bare(it.name);
    // "Vane" is Osric Vane when nobody else is called so.
    const of = wholes.filter((k) => { const w = k.split(' '); return w[0] === b || w.at(-1) === b; });
    into(of.length === 1 ? of[0] : b, it);
  }
  const keys = [...people.keys()];

  const blocks = kinds.filter((k) => k.name.length > 2).sort((a, b) => b.name.length - a.name.length).map((k) => ({ ...k, re: new RegExp(`(?<![\\p{L}-])${safe(k.name)}s?(?![\\p{L}-])`, 'iu') }));
  const out = [];
  for (const p of people.values()) {
    if (p.n < 2 && p.score < SURE) continue;
    // Only ever the first word of a sentence: no name, unless something else says so.
    if (!p.score || (!p.inside && p.score < SURE) || p.god * 3 > p.n || p.place * 2 > p.n || (p.place && p.place * 3 > p.score)) continue;
    // "Tilda Marsh" is somebody, and "Long Marsh" is not: a trade or a rank has to stand beside such a name.
    if (THING.test(p.name) && (p.score < 4 || !(p.roles.length || p.titles.length))) continue;
    const lines = p.seen;
    const met = lines.filter((x) => HERE.test(x.line) && !AWAY.test(x.line));
    const count = new Map();
    for (const x of met.length ? met : lines) count.set(x.row.key, (count.get(x.row.key) || 0) + 1 + x.score);
    // Where a heading has the name, there they are.
    for (const r of rows) if ([...p.names].some((n) => word(n).test(r.title))) count.set(r.key, (count.get(r.key) || 0) + 20);
    const where = [...count].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k]) => k);
    const roles = [...p.roles].sort((a, b) => b[0] - a[0] || Math.min(b[1].length, 40) - Math.min(a[1].length, 40)).map(([, r]) => r.trim());
    const role = (roles[0] || p.titles[0] || '').replace(/^(?:this|that|an?|the|his|her|their|its|most|typical|characters['\u2019]?) /i, '').replace(/ (?:and|of|from|in)(?: chapter)?$/i, '');
    // "(female dwarf smith)" behind a name is how a book brings somebody in: once is enough.
    const formal = p.roles.some(([w]) => w >= 5);
    const any = new RegExp([...p.names, p.name].map((n) => word(n).source).join('|'), 'u');
    const want = lines.find((x) => { const at = x.line.search(any); return at >= 0 && WANTS.test(x.line.slice(at)); })?.line || '';
    const best = [...new Map(lines.map((x) => [x.line, x])).values()].sort((a, b) => b.score - a.score).slice(0, 2);
    // The stat block that is in the role, the longest name first, or the one the text says to use.
    const uses = lines.map((x) => /\b(?:uses?|has|with) the (?:game )?(?:statistics|stat block|stats) (?:of|for) (?:an? |the )?([^.,;()]{3,60})/i.exec(x.line)?.[1]).filter(Boolean);
    const foe = [...uses, ...roles].map((r) => blocks.find((k) => k.re.test(r))).find(Boolean) || null;
    out.push({ key: p.name, name: p.name, names: [...p.names], role: short(role, 80), where, want: short(want), said: best.map((x) => ({ text: short(x.line), page: x.row.page || null })),
      foe: foe && { id: foe.id, name: foe.name }, n: p.n, score: p.score, sure: (p.n > 1 || formal) && p.score >= SURE && !p.god && p.score * 4 >= p.n, maybe: [] });
  }
  out.sort((a, b) => Number(b.sure) - Number(a.sure) || b.score - a.score || b.n - a.n);
  const kept = out.slice(0, MOST_PEOPLE);

  /* who may be one and the same: the book says so, or a name alone fits two */
  const pair = (a, b) => { if (a && b && a !== b) { a.maybe = [...new Set([...a.maybe, b.key])]; b.maybe = [...new Set([...b.maybe, a.key])]; } };
  const byName = (n) => kept.find((p) => p.key === bare(n) || p.names.includes(n));
  const ALSO = new RegExp(`(${NAME.source})[^.]{0,40}?(?:,? (?:also|better) (?:known|called) as|,? (?:whose real name is|alias|calls? (?:him|her|them)sel(?:f|ves)|disguised as|posing as|goes by(?: the name)?)) (?:the )?["\u201c]?(${NAME.source})`, 'gu');
  for (const m of all.matchAll(ALSO)) pair(byName(trimmed(m[1])), byName(trimmed(m[2])));
  for (const k of keys.filter((x) => !x.includes(' '))) for (const p of kept) if (p.key !== k && p.key.split(' ').includes(k)) pair(byName(k), p);
  return { people: kept, more: out.length - kept.length };
}

/** Two that are one: the first takes what was found of the second. */
export function asOne(a, b) {
  return { ...a, names: [...new Set([...a.names, b.name, ...b.names])], role: a.role || b.role, where: [...new Set([...a.where, ...b.where])].slice(0, 3), want: a.want || b.want,
    said: [...a.said, ...b.said].slice(0, 3), foe: a.foe || b.foe, n: a.n + b.n, on: a.on || b.on, maybe: a.maybe.filter((k) => k !== b.key) };
}

/**
 * A function that makes a link of each person's name in a text, once in each
 * paragraph. `all`: [{ id, names }]. What is a link already stays one. The
 * longest name goes first, so "Osric Vane" is not two.
 */
export function personLinker(all) {
  const names = all.flatMap((p) => p.names.map((n) => [n, p.id])).filter(([n]) => n.length > 2).sort((a, b) => b[0].length - a[0].length);
  const whose = new Map();
  for (const [n, id] of names) whose.set(n, whose.has(n) && whose.get(n) !== id ? null : id);      // a name of two is nobody's
  const mine = [...whose].filter(([, id]) => id);
  if (!mine.length) return (text) => text;
  const any = new RegExp(`(?<![\\p{L}\\p{N}\\[/-])(?:${mine.map(([n]) => safe(n)).join('|')})(?![\\p{L}\\p{N}\\]-])`, 'gu');
  const of = new Map(mine.map(([n, id]) => [n.replace(/\u2019/g, "'"), id]));
  return (text) => text.split(/(\n{2,})/).map((para) => {
    const had = new Set([...para.matchAll(/\]\(people\/([^()[\]\s]+)\)/g)].map((m) => m[1]));
    return para.split(/(\[[^[\]\n]*\]\([^()\n]*\))/).map((bit, i) => (i % 2 ? bit : bit.replace(any, (words) => {
      const id = of.get(words.replace(/\u2019/g, "'"));
      if (!id || had.has(id)) return words;
      had.add(id);
      return `[${words}](people/${id})`;
    }))).join('');
  }).join('');
}

