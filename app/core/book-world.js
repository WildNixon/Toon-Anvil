/**
 * THE WORLD OF A BOOK - the factions, regions and quests in an adventure or a
 * setting, found by how such books are written: what a heading says, what it
 * stands under, and what a name is called in the text. No service is asked.
 *
 * It is a FIRST GUESS and is never saved as more. The DM looks it over with the
 * rest of the adventure (modes/dm/adventure.js), and what is ticked is brought
 * in by bringIn() in core/adventure.js: factions and regions on the campaign,
 * quests as pages. What a faction wants, who fights for it and who its enemies
 * are is what "The world moves" (core/moves.js) begins from.
 *
 * What it cannot do: tell a faction that is never called one, or a quest that
 * is only told as a story. Then nothing is found, and the screen says so.
 */

const plain = (x) => String(x || '').trim().toLowerCase().replace(/\s+/g, ' ');
const MOST = 40;                     // more of a kind is a list and not a world
const LONG = 600;

/* ---- what words say ---- */

const GROUP = 'Guild|Cult|Order|Clan|Brotherhood|Sisterhood|Circle|Company|League|Council|Covenant|Coven|Church|Legion|Syndicate|Cartel|Gang|Crew|Tribe|Knights|Cabal|Society|Consortium|Alliance|Resistance|Conclave|Watch|Court|Collective|Rebels|Smugglers';
const PLACE = 'Village|Town|City|Hamlet|Port|Island|Isle|Forest|Kingdom|Duchy|Barony|County|Province|Realm|Valley|Vale';
const LAND = 'Forest|Woods?|Vale|Valley|Marsh(?:es)?|Swamp|Fens?|Moors?|Hills|Mountains|Peaks|Desert|Wastes?|Coast|Isles?|Islands?|Bay|Kingdom|Barony|Duchy|Highlands|Lowlands|Jungle|Plains';
const UNDER = {
  factions: /\b(factions|organi[sz]ations|power groups|power players)\b/i,
  regions: /^(?:(?:the|key|major|important|other) )*(locations|places|gazetteer|regions?|geography|settlements|lands|towns(?: and villages)?)$/i,
  quests: /\b(quests|adventure hooks?|story hooks?|plot hooks?|hooks|missions|jobs|contracts)$/i,
};
const ROOM = /^(?:area |room )?[A-Z]?\d+[a-z]?\s*[.:)]/i;
const NOT_A_GROUP = /\b(chamber|room|hall|headquarters|hideout|lair|house rules|order of|in order|quarters|camp|tower|gate|yard|treasure|encounter|(?:legendary|magic|fire|cold) resistance|(?:marching|law and|initiative|turn|pecking) order|forging an alliance)\b/i;
const NOT_A_PLACE = /\b(map|encounter|features|events?|random|history|table)\b/i;

const FOLK = [['undead', /\b(undead|vampires?|lich(?:es)?|skeletons?|zombies|ghouls?|wights?|necromancers?)\b/gi], ['fiend', /\b(devils?|demons?|fiends?|infernal|abyssal)\b/gi],
  ['fey', /\b(fey|hags?|archfey|satyrs?|pixies)\b/gi], ['dragon', /\b(dragons?|kobolds?|wyrms?)\b/gi], ['giant', /\b(giants?|ogres?|trolls?)\b/gi],
  ['elemental', /\b(elementals?|genies?|djinn|efreet)\b/gi], ['construct', /\b(constructs?|golems?|automatons?)\b/gi],
  ['aberration', /\b(aberrations?|aboleths?|far realm)\b/gi], ['celestial', /\b(celestials?|angels?)\b/gi], ['beast', /\b(wolves|bears|beasts)\b/gi]];
const AIM = [['secret', /\b(rituals?|summon\w*|awaken\w*|forbidden|relics?|artifacts?|secret\w*|cult\w*|necromanc\w*|portal)\b/gi],
  ['war', /\b(revenge|vengeance|destroy\w*|war|wipe out|enem(?:y|ies)|slaughter\w*|blood feud)\b/gi],
  ['wealth', /\b(gold|trade\w*|smuggl\w*|profits?|thie(?:f|ves|ving)|merchants?|wealth\w*|riches|debts?|guilds?|syndicate|cartel)\b/gi],
  ['faith', /\b(gods?|goddess|temples?|worship\w*|prayers?|church\w*|faithful|priests?|holy|convert\w*)\b/gi],
  ['order', /\b(laws?|protect\w*|peace|guards?|justice|watch|patrols?|defend\w*|knights?)\b/gi],
  ['power', /\b(thrones?|rules?|crown\w*|control\w*|conquer\w*|overthrow\w*|seize\w*|power|council|nobles?)\b/gi]];
const HOSTILE = /\b(rivals?|enem(?:y|ies)|war with|at war|hates?|hatred|feud\w*|oppos(?:e|es|ed)|against|destroy|betray\w*|hunts?|fights?)\b/i;
const FRIENDLY = /\b(all(?:y|ies|ied)|friends?|serves?|support\w*|works? (?:with|for)|pact|loyal)\b/i;
const AGAINST = /\b(stop\w*|defeat\w*|kill\w*|slay|destroy\w*|foil\w*|thwart\w*|driv(?:e|ing) out|steal\w* from|rescue\w*|escape\w*|expos\w*|captured by|kidnapped by|taken by|raid\w*)\b/i;
const FOR = /\b(hir(?:e|es|ed|ing)|asks?|asked|offers?|requests?|on behalf|pays?|works? for|help\w*|needs?|sends?)\b/i;

/** The word of `table` that is met most, or `other`. The heading weighs three times. */
function most(table, title, text, other, least = 1) {
  let best = [other, least - 1];
  for (const [what, re] of table) {
    const n = (text.match(re) || []).length + 3 * (title.match(re) || []).length;
    if (n > best[1]) best = [what, n];
  }
  return best[0];
}

/** A light keyword nudge for the terrain of a region: a default, not a verdict. */
export function guessTerrain(text) {
  const hints = [
    ['mountain', 'mountain|peak|ridge|cliff|highland'],
    ['coast', 'coast|harbou?r|port|seaport|shore|bay|island|isle|sea'],
    ['swamp', 'swamp|marsh(?:es)?|bog|mire|fen'],
    ['desert', 'desert|dune|sand|waste'],
    ['arctic', 'ice|icy|frozen|tundra|glacier|snow|snowy'],
    ['urban', 'city|cities|town|street|market|district'],
    ['underdark', 'cave|cavern|underground|deep|tunnel'],
    ['grave', 'grave|graveyard|tomb|crypt|barrow|dead'],
  ];
  for (const [terrain, words] of hints) if (new RegExp(`\\b(?:${words})s?\\b`, 'i').test(text)) return terrain;
  return 'forest';
}

/** What a text says a faction is: { aim, folk, strength }, as core/moves.js keeps it. */
export function powerIn(title, text, beasts = []) {
  const strength = /\b(army|armies|legions?|hundreds|thousands|kingdom|empire)\b/i.test(text) ? 4
    : /\b(handful|remnants?|last few|only a few|half a dozen)\b/i.test(text) ? 1
      : /\b(dozens|city|cities|across the|many members|influence)\b/i.test(text) ? 3 : 2;
  let folk = most(FOLK, title, text, '', 2);
  // The book's own stat blocks say what they are.
  for (const b of folk ? [] : beasts) {
    const kind = FOLK.find(([k]) => plain(b.type).split(/\W+/).includes(k))?.[0];
    if (kind && kind !== 'beast' && new RegExp(`(?<![\\p{L}])${safe(b.name)}s?(?![\\p{L}])`, 'iu').test(text)) { folk = kind; break; }
  }
  return { aim: most(AIM, title, text, 'power'), folk: folk || 'humanoid', strength };
}

const sentences = (text) => String(text).replace(/\s+/g, ' ').match(/[^.!?]+(?:[.!?]+["”']?|$)/g)?.map((s) => s.trim()).filter(Boolean) || [];
const WANTS = /\b(wants?|seeks?|plans?|plots?|goals?|aims?|hopes?|intends?|wish(?:es)?|schem\w+|dreams?)\b/i;

/** What they are after, in the book's own words: the sentences that say so, or the first two. */
export function agendaIn(text) {
  const all = sentences(text);
  const say = all.filter((s) => WANTS.test(s)).slice(0, 3);
  let out = '';
  for (const s of say.length ? say : all.slice(0, 2)) if (`${out} ${s}`.length <= LONG) out = `${out} ${s}`.trim();
  return out;
}

const REWARD = /[^.!?\n]*\b(?:rewards?|pays?|offers?|worth)\b[^.!?\n]*\b\d[\d,]*\s?(?:gp|sp|pp|gold|silver|platinum)\b[^.!?\n]*/i;

/* ---- names ---- */

const safe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
/** Is it named in the text? `short` is a name without its first article. */
const names = (name) => new RegExp(`(?<![\\p{L}\\p{N}])${safe(name.replace(/^the /i, ''))}(?![\\p{L}\\p{N}])`, 'iu');
const key = (name) => plain(name).replace(/^the /, '');
/** "Chapter 2: The Black Fen" is about the Black Fen. A numbered room stays numbered. */
const bare = (title) => title.replace(/^(?:chapter|part|act|episode)\s+[\w]+\s*[.:–-]\s*/i, '').trim();
const few = (title, n) => title.split(/\s+/).length <= n;

/** Names in running text that say themselves what they are, with how often: Map(key -> { name, n }). */
function called(texts, patterns) {
  const out = new Map();
  for (const text of texts) {
    for (const [re, trim] of patterns) {
      for (const m of text.matchAll(re)) {
        const name = (trim ? m[1].replace(trim, '') : m[1]).trim();
        const k = key(name);
        out.set(k, { name: out.get(k)?.name || name, n: (out.get(k)?.n || 0) + 1 });
      }
    }
  }
  return out;
}

const W1 = "[A-Z][\\p{L}'’-]+";
const GROUPS_IN_TEXT = [
  [new RegExp(`\\b((?:${W1} ){1,3}(?:${GROUP}))\\b(?! of\\b)`, 'gu'), /^(?:The|A|An|Their|His|Her|Its|This|That|In|On|At|For|When|If|But|And|While|Since) /],
  [new RegExp(`\\b((?:${GROUP}) of (?:the )?${W1}(?: ${W1})?)`, 'gu')], [new RegExp(`\\b(House ${W1})\\b`, 'gu')]];
const PLACES_IN_TEXT = [[new RegExp(`\\b((?:${PLACE.split('|').flatMap((w) => [w, w.toLowerCase()]).join('|')}) of ${W1}(?: ${W1})?)`, 'gu')]];
const PLACE_OF = new RegExp(`^(?:The )?(?:${PLACE}) of (?=[A-Z])`, 'i');

// What people do, and no time, thing or place does: a group is spoken of like this.
const ACTS = 'seeks?|wants?|plans?|controls?|rules?|patrols?|guards?|protects?|hunts?|sends?|hires?|asks?|offers?|believes?|worships?|serves?|attacks?|raids?|smuggles?|trades?|meets?|hates?|opposes?|fights?|knows?|claims?|recruits?|gathers?|operates?|works?|is led|are led|leads?|pays?|has (?:agents|members|spies|taken|sent)|have (?:agents|members|spies|taken|sent)|and the [^.]{3,40} are at war|is at war|are at war';
const acts = (name) => new RegExp(`(?:\\b(?:members?|agents?|leaders?|head|spies|soldiers|enem(?:y|ies)|allies|ally|followers|captain|warriors|joins?|joined|loyal|sent|hired|attacked|rivals?|against|serves?|works? (?:for|with)|belongs?) (?:\\w+ )?(?:of |by |to |from )?(?:the )?${safe(name.replace(/^the /i, ''))}(?![\\p{L}\\p{N}]))|(?:${safe(name.replace(/^the /i, ''))}(?: \\w+ly)? (?:${ACTS})\\b)`, 'iu');

/* ---- what somebody asks of the party ---- */

const US = '(?:the )?(?:party|characters?|adventurers|heroes|player characters)';
const PLEA = [new RegExp(`\\b(?:asks?|begs?|urges?|implores?|tasks?|charges?|commissions?|hires?|enlists?|orders?|sends?|wants?|requests?|encourages?|directs?|needs?|pleads with|would like) (?:that )?${US} (?:to |should |must |with |for )(?:help(?: (?:him|her|them|it))? (?:to )?)?([^.;:!?]{6,160})`, 'i'),
  new RegExp(`\\b(?:offers?|promises?|will pay|pays?|agrees to pay) ${US} [^.;!?]{2,80}? (?:if they(?: can| will)?|to|for) ([^.;:!?]{6,160})`, 'i')];
const SMALL_TASK = /^(?:be|go away|leave|stay|wait|stop|sit|follow|come|enter|surrender|lay down|drop|hand over|roll|make|succeed|choose|decide|know|see|think|notice|speak|talk|tell|answer|identify|state|explain|prove|pay|keep|turn|don['\u2019]t|do|not|have|deviate|need|get closer|feel|believe|trust|understand)\b/i;
/** "find the lost seal, which was stolen" -> "Find the lost seal". */
const asTitle = (task) => {
  const cut = task.replace(/\s+(?:,|and (?:then |to )?(?:return|report|bring)|which|who|that|because|before|after|so that|in exchange|in return|if|when|while|as well)\b.*$/i, '').split(/[,(\u2014]/)[0].trim().split(/\s+/);
  while (cut.length > 9 || /^(?:the|a|an|of|to|in|on|at|from|and|or|with|by|for|his|her|their|its|him|them)$/i.test(cut.at(-1) || 'x')) cut.pop();
  const say = cut.join(' ');
  return say && say[0].toUpperCase() + say.slice(1);
};
/** A name that is an ordinary word belongs to what stands before it: the City of Bells, and not Bells. */
const keepsWhole = (rest, all) => {
  const last = rest.split(' ').at(-1);
  return new RegExp(`(?<![\\p{L}])${safe(last.toLowerCase())}(?![\\p{L}])`, 'u').test(all)
    || (!/ /.test(rest) && /[^sui]s$/.test(rest) && !new RegExp(`(?<! of )(?<! of the )(?<![\\p{L}])${safe(rest)}(?![\\p{L}])`, 'u').test(all));
};

/** Whom a quest helps and whom it crosses, out of the names of the factions. */
export function sidesIn(title, text, groups) {
  const side = { helps: null, crosses: null };
  for (const line of sentences(`${title}. ${text}`)) {
    for (const name of groups.filter((g) => key(g) && names(g).test(line))) {
      // "The Watch asks you to stop the Black Guild": the one before the verb asks.
      const before = line.slice(0, line.search(names(name)));
      if (AGAINST.test(before)) side.crosses ||= name;
      else if (FOR.test(line)) side.helps ||= name;
    }
  }
  if (side.helps === side.crosses) side.helps = null;
  return side;
}

/**
 * `sections` in reading order: [{ key, title, text, depth, page, front }].
 * Answers { factions, regions, quests }, each a row for the DM to look over:
 *
 *   faction { name, agenda, aim, folk, strength, ties: [{ to, feeling, words }], page, on }
 *   region  { name, terrain, note, page, on }
 *   quest   { name, text, reward, region, helps, crosses, from, page, on }
 *
 * `to`, `region`, `helps` and `crosses` are names out of the same lists. `from`
 * is the key of the section it stands in.
 *
 * `people`, [{ name, names }], are who can give a quest: its `giver` is one of those names.
 * What is less sure has `on: false`: a group or a place that is hardly spoken of, and a
 * quest that is only a sentence in which somebody asks the party for something.
 *
 * `most` is how many of a kind: a whole setting has more than an adventure (core/realm.js).
 * `beasts` are the book's stat blocks, [{ name, type }]: who fights for whom.
 */
export function worldOf(sections, beasts = [], most = MOST, people = []) {
  const all = [];
  const up = [];
  for (const s of sections) {
    while (up.length && up.at(-1).depth >= s.depth) up.pop();
    const row = { ...s, title: String(s.title || '').trim(), text: String(s.text || ''), above: up.map((x) => x.title), under: [] };
    if (up.length) up.at(-1).under.push(row);
    if (!s.front) all.push(row);
    up.push(row);
  }
  const whole = (s) => [s.text, ...s.under.map(whole)].join('\n').trim();
  const texts = all.map((s) => s.text);
  const words = [...texts, ...all.map((s) => s.title)].join('\n');
  const doing = (name) => acts(name).test(words);
  const about = (name) => texts.flatMap((t) => sentences(t).filter((x) => names(name).test(x)));
  const factions = new Map();
  const regions = new Map();
  const heads = { factions: new Set(), regions: new Set() };

  /* what a heading says */
  for (const s of all) {
    const title = bare(s.title);
    const parent = s.above.at(-1) || '';
    if (ROOM.test(title) || !few(title, 7)) continue;
    const group = !NOT_A_GROUP.test(title) && !UNDER.factions.test(title)
      && (UNDER.factions.test(parent) || (few(title, 6) && new RegExp(`\\b(?:${GROUP})\\b`).test(title)) || /^House [A-Z]\w+$/.test(title));
    const place = !group && !NOT_A_PLACE.test(title) && !Object.values(UNDER).some((re) => re.test(title))
      && (UNDER.regions.test(parent) || new RegExp(`^(?:The )?(?:${PLACE}) of [A-Z]`).test(title) || new RegExp(` (?:${LAND})$`).test(title));
    if (group && !factions.has(key(title))) { factions.set(key(title), { name: title, text: whole(s), page: s.page || null, on: UNDER.factions.test(parent) || doing(title) || (!/ of | the /i.test(title) && whole(s).length > 80 && !/^(?:night|day|last|first) /i.test(title)) }); heads.factions.add(s.key); }
    if (place) {
      const rest = title.replace(PLACE_OF, '');
      const name = rest !== title && keepsWhole(rest, words) ? title : rest;
      if (!regions.has(key(name))) { regions.set(key(name), { name, text: whole(s), note: s.text.trim(), title, page: s.page || null, on: true }); heads.regions.add(s.key); }
    }
  }
  /* what is only spoken of, and more than once */
  for (const [k, { name, n }] of called(texts, GROUPS_IN_TEXT)) {
    // "Black Guild" inside "the Old Black Guild" is the same one.
    if (n < 2 || NOT_A_GROUP.test(name) || [...factions.keys()].some((x) => x.includes(k) || k.includes(x))) continue;
    factions.set(k, { name, text: about(name).join(' '), page: all.find((s) => names(name).test(s.text))?.page || null, on: doing(name) });
  }
  for (const [, { name: full, n }] of called(texts, PLACES_IN_TEXT)) {
    const rest = full.replace(PLACE_OF, '');
    const name = keepsWhole(rest, words) ? full[0].toUpperCase() + full.slice(1) : rest;
    const k = key(name);
    if (n < 2 || factions.has(k) || [...regions.keys()].some((x) => x.includes(k) || k.includes(x))) continue;
    const said = about(name).join(' ');
    regions.set(k, { name, text: said, note: said, page: all.find((s) => names(name).test(s.text))?.page || null, on: true });
  }
  // The sure ones first, each kind in the order of the book.
  const sorted = (m) => [...m.values()].sort((a, b) => Number(b.on) - Number(a.on));
  const groups = sorted(factions).slice(0, most);
  const places = sorted(regions).slice(0, most);

  /* who stands with whom */
  const ties = new Map(groups.map((f) => [f.name, []]));
  for (const line of texts.flatMap(sentences)) {
    const here = groups.filter((f) => names(f.name).test(line));
    if (here.length !== 2) continue;       // three in one sentence: nobody can say who is meant
    const feeling = HOSTILE.test(line) ? -1 : FRIENDLY.test(line) ? 1 : 0;
    const [a, b] = here;
    const had = ties.get(a.name).find((t) => t.to === b.name);
    // A grudge outweighs a friendly word somewhere else.
    if (feeling && !had) ties.get(a.name).push({ to: b.name, feeling, words: feeling < 0 ? 'rival of' : 'friend of' });
    else if (feeling < 0 && had) Object.assign(had, { feeling, words: 'rival of' });
  }

  /* what is asked of the heroes */
  const quests = [];
  const giverIn = (text, at = Infinity) => {
    let best = null;
    for (const p of people) for (const n of p.names || [p.name]) {
      const i = text.search(new RegExp(`(?<![\\p{L}])${safe(n)}(?![\\p{L}])`, 'u'));
      if (i >= 0 && i < at && (!best || i > best[0])) best = [i, p.name];
    }
    return best?.[1] || null;
  };
  const quest = (name, text, s, more = {}) => {
    const said = name.replace(/[*_.:\s]+$/, '').trim();
    if (!said || quests.length >= Math.max(MOST, most) || quests.some((q) => plain(q.name) === plain(said))) return;
    const side = sidesIn(said, text, groups.map((g) => g.name));
    quests.push({ name: said.slice(0, 120), text: text.trim(), reward: (REWARD.exec(text)?.[0] || '').trim(),
      region: places.find((r) => names(r.name).test(`${said} ${text}`))?.name || places.find((r) => s.above.some((t) => names(r.name).test(t)))?.name || null,
      ...side, from: s.key, page: s.page || null, giver: giverIn(text), on: true, ...more });
  };
  for (const s of all) {
    const title = bare(s.title);
    const [, own] = /^(?:(?:side|main|optional|personal) )?(?:quest|mission|job|contract|hook)\s*(?:\d+)?\s*[:.–-]\s*(.+)$/i.exec(title) || [];
    if (own) { quest(own, whole(s), s); continue; }
    if (UNDER.quests.test(s.above.at(-1) || '') && !ROOM.test(title)) { quest(title, whole(s), s); continue; }
    if (!UNDER.quests.test(title) || s.under.length) continue;
    // Hooks without headings: a list, or paragraphs that begin with a name.
    for (const para of s.text.split(/\n+/)) {
      const [, item] = /^\s*(?:[-•*]|\d+[.)])\s+(.+)$/.exec(para) || [];
      const [, lead, rest] = /^\**([A-Z][^.:*]{2,60})[.:]\**\s+(.+)$/.exec(item || para) || [];
      if (lead && few(lead, 7)) quest(lead, rest, s);
      else if (item) quest(`${item.split(/\s+/).slice(0, 7).join(' ')}${few(item, 7) ? '' : '\u2026'}`, item, s);
    }
  }

  /* what somebody asks for in the middle of a text */
  const spoken = all.flatMap((s) => {
    const lines = sentences(s.text);
    return lines.flatMap((line, i) => {
      const said = PLEA.map((re) => re.exec(line)).find(Boolean);
      const name = said && !SMALL_TASK.test(said[1]) && asTitle(said[1]);
      if (!name || name.split(' ').length < 2) return [];
      const near = lines.slice(Math.max(0, i - 1), i + 3).join(' ');
      const reward = (REWARD.exec(near)?.[0] || '').trim();
      // Who is named in the sentence, before the asking, or "she" of the one before.
      const giver = giverIn(line, said.index) || (/^(?:he|she|they)\b/i.test(line) && lines[i - 1] ? giverIn(lines[i - 1]) : null);
      const place = places.some((r) => names(r.name).test(said[1]));
      const weight = (reward ? 2 : 0) + (giver ? 1 : 0) + (place ? 1 : 0);
      return weight ? [{ name, line, reward, giver, s, weight }] : [];
    });
  }).sort((a, b) => b.weight - a.weight);
  const ownWords = (t) => new Set(plain(t).split(/\W+/).filter((w) => w.length > 3));
  for (const q of spoken) {
    // The same errand again, in other words of the same text, is one.
    const mine = ownWords(q.name);
    if (quests.some((x) => (x.from === q.s.key && plain(x.text).includes(plain(q.line))) || (() => { const o = ownWords(x.name); const same = [...mine].filter((w) => o.has(w)).length; return same && same >= Math.min(mine.size, o.size) * 0.7; })())) continue;
    quest(q.name, q.line, q.s, { reward: q.reward, giver: q.giver, on: q.weight >= 3, spoken: true });
  }

  // What the name says counts before what the text speaks of. "The City of Bells" is a town, whoever is called Marsh in it.
  const terrainOf = (r) => { const by = guessTerrain(r.title || r.name); return by === 'forest' ? guessTerrain(r.text) : by; };
  return {
    factions: groups.map((f) => ({ name: f.name, agenda: agendaIn(f.text), ...powerIn(f.name, f.text, beasts), ties: ties.get(f.name), page: f.page, on: f.on })),
    regions: places.map((r) => ({ name: r.name, terrain: terrainOf(r), note: r.note.slice(0, 4000), page: r.page, on: r.on })),
    quests,
  };
}

/** What one section by itself looks like: 'faction', 'region', 'quest' or null. */
export function looksLike(title, text) {
  const got = worldOf([{ key: 'one', title, text: '', depth: 0 }]);
  return got.factions.length ? 'faction' : got.regions.length ? 'region' : got.quests.length || /^(?:side |main )?quest\b/i.test(title) ? 'quest'
    : null;
}

/**
 * Which region each part is in: Map(key of a section -> name of a region). The
 * one its heading names, or for a whole chapter the one it speaks of by far the
 * most. What lies inside takes it from there, so only where it is said is written.
 */
export function regionsOfParts(sections, regions) {
  const out = new Map();
  const marks = regions.map((r) => [r.name, new RegExp(names(r.name).source, 'giu')]);
  sections.forEach((s, i) => {
    if (s.front) return;
    const title = marks.find(([name]) => names(name).test(s.title))?.[0];
    if (title) { out.set(s.key, title); return; }
    if (s.depth) return;
    let end = i + 1;
    while (end < sections.length && sections[end].depth > s.depth) end += 1;
    const text = sections.slice(i, end).map((x) => `${x.title}\n${x.text}`).join('\n');
    const counts = marks.map(([name, re]) => [name, (text.match(re) || []).length]).sort((a, b) => b[1] - a[1]);
    if (counts[0]?.[1] >= 4 && counts[0][1] >= 2 * (counts[1]?.[1] || 0)) out.set(s.key, counts[0][0]);
  });
  return out;
}
