/**
 * Writes app/data/test-campaign.json, the written test campaign of "Balance all".
 *
 *   node tools/write_test_campaign.mjs           writes it, and says how near it is to its shares
 *   node tools/write_test_campaign.mjs <file>    writes it there, for a comparison
 *
 * The file is not changed by hand: what is changed is this program or
 * test_campaign_parts.json, and then it is written again. A test does that and
 * compares. A change that moves an answer needs a new id, or a measure more in
 * app/sim/measured.js. It holds only numbers added up over many adventures, our
 * own guesses, and monsters of the free rules.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { CR_XP, encounterBudget, fightDifficulty } from '../app/core/rules2024.js';
import { seededRng } from '../app/core/rng.js';

const APP = new URL('../app/', import.meta.url);
const FILE = process.argv[2] || new URL('data/test-campaign.json', APP);
const monsters = JSON.parse(readFileSync(new URL('data/compendium/monsters.json', APP)));
const parts = JSON.parse(readFileSync(new URL('test_campaign_parts.json', import.meta.url)));
const rng = seededRng(20);

/* ---- what the days are: [shape, how hard, second wave] for each fight ---- */
const [L, M, H, X] = ['low', 'moderate', 'high', 'beyond high'];
const DAYS = {
  town: (n) => [[[ 'group', L], ['pair', M], ['group', L]][n % 3]],
  journey: (n) => [[['one', X], ['pair', X], ['one', H], ['boss', X]][n % 4]],
  wild: (n) => [['one', L], [n % 2 ? 'crowd' : 'group', L], [['pair', L], ['group', M], ['one', M]][n % 3]],
  boss: (n) => [[n % 2 ? 'crowd' : 'group', n % 2 ? M : L], ['boss', [H, X, M, X][n % 4], true]],
  delve: (n) => [['group', L], [n % 2 ? 'one' : 'pair', L], [n % 2 ? 'group' : 'crowd', L, n % 2 === 0], ['pair', n % 2 ? L : M], ['group', L], ['boss', [M, H, L, M][n % 4]]],
};
const TITLES = { town: 'A day of talks and one fight', journey: 'A journey with one hard fight', wild: 'A day in the wild',
  boss: 'The day of the boss', delve: 'One push through a whole stronghold' };
/** Fights in a level: 3 to 6 at levels 1-4, 5 to 7 at 5-10, 4 to 6 above. */
const LEVELS = [['town', 'wild'], ['journey', 'boss'], ['delve'], ['town', 'journey', 'boss'],
  ['delve', 'town'], ['wild', 'journey', 'boss'], ['delve', 'journey'], ['town', 'wild', 'boss'], ['delve', 'town'], ['journey', 'wild', 'boss'],
  ['delve'], ['town', 'journey', 'boss'], ['wild', 'boss'], ['delve', 'town'], ['journey', 'town', 'wild'], ['delve'],
  ['wild', 'boss'], ['delve'], ['town', 'journey', 'boss'], ['delve', 'journey']];
const PLACES = ['The mill road', 'The old quarry', 'The flooded cellar', 'The hill farms', 'The bandit fort', 'The long marsh', 'The salt mine',
  'The river town', 'The broken tower', 'The high pass', 'The grey wood', 'The harbour', 'The glass desert', 'The sunken temple', 'The giants\' stair',
  'The iron keep', 'The burning coast', 'The buried city', 'The court of storms', 'The last gate'];

/* ---- the foes ---- */
const tierOf = (level) => (level <= 4 ? 0 : level <= 10 ? 1 : 2);
const usable = monsters.filter((m) => m.cr !== null && m.cr < 25 && m.hp > 0 && m.xp !== 0 && (m.actions || []).some((a) => /_Hit:_|_Failure:_/.test(a.text)));
const kindOf = (m) => (/^swarm/i.test(m.name) ? 'beast' : m.type);
// Many dragons in the free rules and few giants: a kind has its share however many there are of it.
const ofKind = {};
for (const m of usable) ofKind[kindOf(m)] = (ofKind[kindOf(m)] || 0) + 1;
const xp = (m) => CR_XP[m.cr] || 0;
const used = new Map();
const weight = (m, tier) => (parts.kinds.shares[tier][kindOf(m)] ?? 1) / Math.sqrt(ofKind[kindOf(m)]) / (1 + 3 * (used.get(m.id) || 0));
const pickBy = (list, w) => {
  const all = list.reduce((n, x) => n + w(x), 0);
  let r = rng.float() * all;
  return list.find((x) => (r -= w(x)) <= 0) || list.at(-1);
};
/** How many foes, and the strongest one as a share of the level: the middle half of each shape. */
const RECIPE = { one: [[1], 0.5, 1.4], pair: [[2], 0.45, 1.05], boss: [[3, 4, 4, 5, 6, 7], 0.5, 1.2], group: [[3, 4, 4, 5, 6], 0.12, 0.65], crowd: [[8, 9, 10, 12, 14], 0.03, 0.4] };
const single = { one: 1, pair: 0.6, boss: 0, group: 0.75, crowd: 0.75 };

function foesFor(level, shape, hard, humans) {
  const party = [level, level, level, level];
  const mod = encounterBudget(party, M);
  const [counts, lo, hi] = RECIPE[shape];
  const tier = tierOf(level);
  const near = (m, a, b) => m.cr >= a * level && m.cr <= Math.max(b * level, shape === 'crowd' || shape === 'group' ? 0.125 : 0.25);
  let best = null;
  for (let n = 0; n < 4000; n += 1) {
    const count = rng.pick(counts);
    const loose = n > 1500 ? 1.6 : 1;
    const tops = usable.filter((m) => near(m, lo / loose, hi * loose * (hard === X && shape !== 'crowd' ? 1.25 : 1)) && (!humans || m.type === 'humanoid'));
    if (!tops.length) continue;
    const top = pickBy(tops, (m) => weight(m, tier));
    let foes = [[top, count]];
    if (shape === 'boss' || rng.float() > single[shape]) {
      const less = usable.filter((m) => m.id !== top.id && m.cr <= top.cr * (shape === 'boss' ? 0.5 : 1) && m.cr >= top.cr * (shape === 'boss' ? 0.1 : 0.4)
        && xp(m) * 2 <= (shape === 'boss' ? xp(top) : Infinity) && (rng.float() > 0.7 || kindOf(m) === kindOf(top)));
      if (!less.length || count < 2) continue;
      const other = pickBy(less, (m) => weight(m, tier));
      const tops1 = shape === 'boss' ? 1 : Math.ceil(count / 2);
      foes = [[top, tops1], [other, count - tops1]];
    }
    const sum = foes.reduce((s, [m, c]) => s + xp(m) * c, 0);
    if (fightDifficulty(sum, party) !== hard || (hard === X && sum > 1.5 * encounterBudget(party, H))) continue;
    if (hard === L && rng.float() < 0.5 && sum < 0.2 * mod) continue;
    best = foes;
    break;
  }
  if (!best) throw new Error(`no foes for level ${level}: ${shape}, ${hard}`);
  for (const [m] of best) used.set(m.id, (used.get(m.id) || 0) + 1);
  return best.map(([m, c]) => [m.id, c]);
}

/** Half of the lesser foes come later. */
function withWave(foes) {
  const last = foes.at(-1);
  const later = Math.max(1, Math.floor(last[1] / 2));
  const first = foes.map(([id, c], i) => (i === foes.length - 1 ? [id, c - later] : [id, c])).filter(([, c]) => c > 0);
  return first.length ? { foes: first, wave: { round: 3, foes: [[last[0], later]] } } : { foes };
}

/**
 * The first draft had checks, saves and talks between the fights, drawn with the
 * same dice. Nothing plays them, so they are out. As many dice are still thrown
 * for each day, so that the fights stay the ones that were looked through and proved.
 */
const DICE_OF_SCENES = { town: 6, journey: 6, wild: 6, boss: 2, delve: 12 };

const NAMES = { one: 'one foe', pair: 'a pair', boss: 'a boss with helpers', group: 'a group', crowd: 'a crowd' };
const seen = {};
const levels = LEVELS.map((kinds, i) => ({ level: i + 1, place: PLACES[i], days: kinds.map((kind) => {
  const n = seen[kind] = (seen[kind] ?? -1) + 1;
  for (let k = DICE_OF_SCENES[kind]; k > 0; k -= 1) rng.float();
  const fights = DAYS[kind](n);
  const steps = [];
  fights.forEach(([shape, asked, wave], f) => {
    // Above level 10 the books have 5 in 100 above the high budget: two of ours are, and none after level 16.
    const hard = asked === X && i >= 16 ? H : asked;
    const foes = foesFor(i + 1, shape, hard, kind === 'town');
    steps.push({ fight: NAMES[shape], hard, ...(wave ? withWave(foes) : { foes }) });
    // Two short rests in a long day, one in a day of two or three fights.
    if (f < fights.length - 1 && (fights.length === 2 || f % 2 === 1)) steps.push({ rest: 'short' });
  });
  return { kind, name: TITLES[kind], steps };
}) }));

/* ---- the allies: the middle one of the twelve standard heroes, by their sheets ---- */
globalThis.fetch = async (url) => ({ ok: true, json: async () => JSON.parse(readFileSync(new URL(url))), text: async () => String(readFileSync(new URL(url))) });
const { heroOf } = await import('../app/sim/hero.js');
const { SIBLING } = await import('../app/sim/tune.js');
const data = (f) => JSON.parse(readFileSync(new URL(`data/${f}.json`, APP)));
const book = { spells: data('compendium/spells'), mechanics: data('spell-mechanics').mechanics };
const sources = { homebrew: [], srdEffects: data('srd-effects'), ...Object.fromEntries(['classes', 'species', 'backgrounds', 'feats', 'equipment'].map((n) => [n, data(`compendium/${n}`)])) };
const heroes = Object.entries(SIBLING).map(([classId, subclassId]) => heroOf({ classId, subclassId, sources, campaign: { ...parts, levels }, ...book }));
const middle = (list) => { const s = [...list].sort((a, b) => a - b); return Math.round((s[5] + s[6]) / 2); };
parts.allies.rows = parts.allies.rows.map(([level, , , , , ...rest]) => {
  const sheets = heroes.map((h) => h.to(level));
  return [level, middle(sheets.map((d) => d.ac)), middle(sheets.map((d) => d.hp.max)), middle(sheets.map((d) => Object.values(d.saves).reduce((n, s) => n + s.mod, 0) / 6)),
    middle(sheets.map((d) => Math.max(d.spellcasting?.attackBonus || 0, ...d.attacks.map((a) => a.attackBonus)))), ...rest];
});

/* ---- written so that a person can read it: one line for each step ---- */
const { kinds, ...rest } = parts;
rest.numbersFrom.kinds = kinds.from;
const line = (x) => JSON.stringify(x);
const top = Object.entries(rest).map(([k, v]) => (k === 'allies'
  ? ` "allies": {\n${Object.entries(v).map(([a, b]) => (a === 'rows' ? `  "rows": [\n${b.map((r) => `   ${line(r)}`).join(',\n')}\n  ]` : `  ${line(a)}: ${line(b)}`)).join(',\n')}\n }`
  : ` ${line(k)}: ${v && typeof v === 'object' && !Array.isArray(v) ? `{\n${Object.entries(v).map(([a, b]) => `  ${line(a)}: ${line(b)}`).join(',\n')}\n }` : line(v)}`));
const text = `{\n${top.join(',\n')},\n "levels": [\n${levels.map((l) => `  {"level": ${l.level}, "place": ${line(l.place)}, "days": [\n${l.days.map((d) => (
  `   {"kind": ${line(d.kind)}, "name": ${line(d.name)}, "steps": [\n${d.steps.map((s) => `    ${line(s)}`).join(',\n')}\n   ]}`)).join(',\n')}\n  ]}`).join(',\n')}\n ]\n}\n`;
JSON.parse(text);
writeFileSync(FILE, text);

/* ---- how near it is ---- */
const all = levels.flatMap((l) => l.days.flatMap((d) => d.steps.filter((s) => s.fight).map((s) => ({ ...s, level: l.level, all: [...s.foes, ...(s.wave?.foes || [])] }))));
const share = (f) => `${Math.round(100 * all.filter(f).length / all.length)}%`;
const byId = new Map(monsters.map((m) => [m.id, m]));
console.log(`${all.length} fights, ${levels.reduce((n, l) => n + l.days.length, 0)} days, ${new Set(all.flatMap((f) => f.all.map(([id]) => id))).size} different monsters`);
console.log('how hard   ', [L, M, H, X].map((h) => `${h} ${share((f) => f.hard === h)}`).join(', '));
console.log('shapes     ', Object.values(NAMES).map((n) => `${n} ${share((f) => f.fight === n)}`).join(', '));
console.log('one block  ', share((f) => new Set(f.all.map(([id]) => id)).size === 1), ' more than 3 foes', share((f) => f.all.reduce((n, [, c]) => n + c, 0) > 3), ' second wave', share((f) => f.wave));
console.log('top foe    ', 'above 0.7 x level', share((f) => Math.max(...f.all.map(([id]) => byId.get(id).cr)) > 0.7 * f.level));
const types = {};
for (const f of all) for (const t of new Set(f.all.map(([id]) => kindOf(byId.get(id))))) types[t] = (types[t] || 0) + 1;
console.log('kinds      ', Object.entries(types).sort((a, b) => b[1] - a[1]).map(([t, n]) => `${t} ${Math.round(100 * n / all.length)}%`).join(', '));
