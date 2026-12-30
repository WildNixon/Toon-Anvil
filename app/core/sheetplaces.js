/**
 * A hero out of a printed form: a sheet whose boxes were flattened into the
 * page, where the order of the words says nothing and their place everything.
 * Pure, like sheetwords.js, which reads what is written as words.
 *
 * tools/handin.py hands over each piece of text with where it stands. What
 * repeats is looked for first: the six abilities, and the skills, stand to
 * their numbers in the same way each, so the one distance that fits them all
 * and agrees with the rules is the right one. What stands alone, like the Armor
 * Class, is then given the number that is best for all the labels together,
 * and no number is given twice.
 *
 * A fact is sure only when something else on the page bears it out. The rest
 * comes back in `likely`, and the player is asked.
 */

import { ABILITIES, ABILITY_NAMES, abilityMod, proficiencyBonus, SKILLS } from './rules2024.js';
import { casedName, classRow, firstPerson, indexes, isProse, namesIn, oneSpace, readWords, storyCut } from './sheetwords.js';

const flat = (s) => s.toLowerCase().normalize('NFKD').replace(/&/g, 'and').replace(/[^a-z0-9]/g, '');

/* ------------------------------------------------------------------ */
/* labels and values                                                   */
/* ------------------------------------------------------------------ */

const LABELS = {
  name: 'charactername charname heroname nameofcharacter name',
  player: 'playername player playedby', classes: 'classandlevel classlevel classeslevels classesandlevels class classes characterclass', level: 'level characterlevel totallevel lvl',
  subclass: 'subclass archetype', species: 'species race ancestry speciesrace racespecies', background: 'background', alignment: 'alignment', xp: 'experiencepoints experience xp exp',
  hp: 'hitpointmaximum hitpointsmaximum maximumhitpoints maxhitpoints hitpointsmax maxhp hpmax hpmaximum maximumhp', hpAny: 'hitpoints hp', max: 'max maximum',
  now: 'currenthitpoints currenthp hpcurrent current', temp: 'temporaryhitpoints temphitpoints temphp hptemp temp temporary', dice: 'hitdice hitdie totalhitdice',
  ac: 'armorclass armourclass ac', speed: 'speed walkingspeed walkspeed walking', initiative: 'initiative init initiativebonus', prof: 'proficiencybonus profbonus proficiency prof',
  dc: 'spellsavedc savedc spelldc spellcastingsavedc', hit: 'spellattackbonus spellattack spellattackmodifier spellattackmod', passive: 'passiveperception passivewisdom passivewisdomperception', passive2: 'passiveinsight', passive3: 'passiveinvestigation',
  cp: 'cp copper', sp: 'sp silver', ep: 'ep electrum', gp: 'gp gold', pp: 'pp platinum',
};
const KEYS = new Map(Object.entries(LABELS).flatMap(([k, names]) => names.split(' ').map((n) => [n, k])));
for (const a of ABILITIES) for (const n of [a, flat(ABILITY_NAMES[a]), `${flat(ABILITY_NAMES[a])}${a}`, `${flat(ABILITY_NAMES[a])}score`, `${a}score`]) KEYS.set(n, a);
for (const [s, a] of Object.entries(SKILLS)) for (const n of [flat(s), `${flat(s)}${a}`, `${a}${flat(s)}`]) KEYS.set(n, `skill:${s}`);
const HEADS = {
  gear: /^(?:equipment|inventory|gear|pack|items|carriedgear|attunedmagicitems|magicitems|treasure|possessions|otherpossessions|weaponsandarmor|equipmentandtreasure|startingequipment)$/,
  spells: /^(?:spells?|cantrips|alwaysprepared|spellname|spellnames|spellsknown|knownspells|preparedspells|spellsprepared|cantripsandpreparedspells|cantripsandspells|spelllist|(?:\d(?:st|nd|rd|th))?level(?:spells)?\d?)$/,
  not: /proficien|training|trained|mastery|masteries|features|traits|languages|feats|actions/,
  attacks: /^(?:attacks?|weapons?|attacksandspellcasting|weaponsanddamagecantrips|weaponattacksandcantrips)$/,
  story: /^(?:characterbackstory|backstory|biography|story|personalitytraits|personality|ideals|bonds|flaws|appearance|characterappearance|backstoryandpersonality|notes|additionalnotes|alliesandorganizations)$/,
};
const ROWS = { name: /^(?:name|item|itemname|spell|spellname|weapon|attack|attackname|weaponname)$/, qty: /^(?:qty|quantity|no|count|amount)$/, gear: /^(?:weight|wt|lbs?|cost|value)$/,
  spell: /^(?:time|castingtime|casttime|range|duration|components?|comp|source|saveatk|savehit|prep|prepared|school|crm|concentration|ritual)$/, attack: /^(?:hit|atk|atkbonus|attackbonus|damage|damagetype|damageandtype|dmg|hitdc|atkbonusdc|bonus)$/, level: /^(?:level|lvl)$/ };

const signedIn = (t) => /^[+\-\u2212\u2013]\s?\d{1,2}$/.test(t) || t === '0';
const numberIn = (t) => (/^[+\-\u2212\u2013]?\s?\d{1,3}$/.test(t) ? Number(t.replace(/[\u2212\u2013]/, '-').replace(/[+\s]/g, '')) : null);
/** What a label takes: a cell's value, or null when it is no value for that label. */
const TAKES = {
  hp: (t) => { const m = /^(?:\d{1,3}\s*\/\s*)?(\d{1,3})$/.exec(t); return m && Number(m[1]) > 0 ? Number(m[1]) : null; },
  now: (t) => (/^\d{1,3}$/.test(t) ? Number(t) : null), dice: (t) => (/^\d{0,2}\s?d\d{1,2}$/i.test(t) ? t : null), xp: (t) => (/^[\d,.]{1,9}$/.test(t) ? t : null),
  ac: (t) => (/^\d{1,2}$/.test(t) && Number(t) >= 5 && Number(t) <= 40 ? Number(t) : null),
  speed: (t) => { const m = /^(\d{1,3})\s*(?:ft\.?|feet|')?\s*(?:\(?walk(?:ing)?\)?)?$/i.exec(t); return m && m[1] % 5 === 0 && m[1] >= 5 && m[1] <= 120 ? Number(m[1]) : null; },
  initiative: (t) => { const n = numberIn(t); return n !== null && Math.abs(n) <= 20 ? n : null; }, prof: (t) => { const n = numberIn(t); return n >= 2 && n <= 6 ? n : null; },
  dc: (t) => (/^\d{1,2}$/.test(t) && Number(t) >= 8 && Number(t) <= 30 ? Number(t) : null), hit: (t) => (signedIn(t) ? numberIn(t) : null), passive: (t) => (/^\d{1,2}$/.test(t) ? Number(t) : null),
  coin: (t) => (/^\d{1,3}(?:,\d{3})+$|^\d{1,6}$/.test(t) ? Number(t.replace(/,/g, '')) : null), level: (t) => (/^\d{1,2}$/.test(t) && Number(t) >= 1 && Number(t) <= 20 ? Number(t) : null),
};
Object.assign(TAKES, { hpAny: TAKES.hp, max: TAKES.hp, temp: TAKES.now, passive2: TAKES.passive, passive3: TAKES.passive });
for (const c of ['cp', 'sp', 'ep', 'gp', 'pp']) TAKES[c] = TAKES.coin;

const TEXT = new Set(['name', 'player', 'classes', 'subclass', 'species', 'background', 'alignment']);

/** The pieces of a page as cells: { x, y, w, s, t, r (right end), c (middle), key }. A label and its value in one piece are two. */
function cellsOf(page) {
  const out = [];
  const put = (x, y, w, s, t) => { const cell = { x, y, w, s, t, r: x + w, c: x + w / 2, f: flat(t) }; cell.key = KEYS.get(cell.f) || null; out.push(cell); return cell; };
  for (const row of page) {
    if (!Array.isArray(row) || row.length < 5) continue;
    const [x, y, w, s] = row.map(Number);
    const t = oneSpace(String(row[4]).replace(/[\u2212\u2012\u2013](?=\s?\d)/g, '-').replace(/[\u2018\u2019]/g, "'"))
      // "[x] Arcana +7 (expertise)"
      .replace(/^[[(][ xX*]?[\])]\s*(?=\p{L})/u, '').replace(/([+-]\d{1,2})\s*\((?:expertise|expert|proficient|prof\.?|e|p)\)$/i, '$1');
    if (![x, y, w, s].every(Number.isFinite) || !t || s <= 0) continue;
    // "16 (+3)", "Background: Soldier" and "310 gp" are two pieces each.
    const two = /^(\d{1,2})\s*[(/[]\s*([+-]\d{1,2})\s*[)\]]?$/.exec(t) || /^([\d,]{1,9})\s*([csegp]p)$/i.exec(t)
      || (([, a, b] = /^([^:]{2,24}):\s*(\S.*)$/.exec(t) || []) => (KEYS.has(flat(a || '')) ? [t, a, b] : null))();
    if (two) {
      const at = w * (t.lastIndexOf(two[2]) / t.length);
      const [a, b] = [put(x, y, w * (two[1].length / t.length), s, two[1]), put(x + at, y, w - at, s, two[2])];
      Object.assign(a, { split: true, twin: b });
      Object.assign(b, { split: true, twin: a });
      continue;
    }
    const cut = t.length < 48 && !KEYS.has(flat(t)) && (/^([+-]?\s?\d{1,3})\s+([A-Za-z].*)$/.exec(t) || /^(.*?[A-Za-z).])\s*[:.\s]\s*([+-]?\s?\d{1,3}(?:\s*ft\.?)?)$/.exec(t));
    if (cut) {
      const [front, back] = [cut[1], cut[2]];
      // "+7 Arcana INT": the ability after the skill is no part of its name.
      const word = /^[+-]?\s?\d/.test(front) ? back : front;
      if (KEYS.has(flat(word)) || KEYS.has(flat(word.replace(/\s+\(?(?:str|dex|con|int|wis|cha)\)?$/i, '')))) {
        const at = w * (front.length / t.length);
        const both = [];
        for (const [px, pw, pt] of [[x, at, front], [x + w - w * (back.length / t.length), w * (back.length / t.length), back]]) both.push(put(px, y, pw, s, pt === word ? pt.replace(/\s+\(?(?:str|dex|con|int|wis|cha)\)?$/i, '') : pt));
        both.forEach((c, i) => Object.assign(c, { split: true, twin: both[1 - i] }));
        continue;
      }
    }
    put(x, y, w, s, t);
  }
  // "ARMOR" over "CLASS" is one label.
  const words = out.filter((c) => /^[A-Za-z&()/ .-]{2,24}$/.test(c.t));
  for (const a of words) {
    for (const b of words) {
      if (a === b || a.gone || b.gone || b.y - a.y < 0.6 * a.s || b.y - a.y > 1.9 * a.s || Math.abs(a.s - b.s) > 0.25 * a.s || Math.min(a.r, b.r) - Math.max(a.x, b.x) < 0.3 * Math.min(a.w, b.w)) continue;
      const key = KEYS.get(a.f + b.f);
      // "Class" over "Level" are two rows.
      if (!key || a.key?.startsWith('skill:') || ABILITIES.includes(a.key) || TEXT.has(a.key) || TEXT.has(key)) continue;
      const [x, r] = [Math.min(a.x, b.x), Math.max(a.r, b.r)];
      b.gone = true;
      Object.assign(a, { x, r, w: r - x, c: (x + r) / 2, t: `${a.t} ${b.t}`, f: a.f + b.f, key, foot: b.y });
    }
  }
  return out.filter((c) => !c.gone);
}

/* ------------------------------------------------------------------ */
/* one distance for many labels                                        */
/* ------------------------------------------------------------------ */

const EDGE = [(c) => c.c, (c) => c.x, (c) => c.r];
const NEAR = 60;
/** The distances at which most of the labels have a value: [{ hits: Map(key -> { cell, label }), count }], the best first. */
function patterns(labels, values, { wide = 140, high = 80, tx = 5, ty = 3.5, least = 4 } = {}) {
  const keys = [...labels.keys()];
  const found = [];
  // A page made to be slow is given up, and says nothing.
  let work = 500_000;
  // What is near a label at all, whichever edges are measured.
  const around = new Map();
  for (const k of keys) for (const l of labels.get(k).slice(0, 8)) {
    const at = values.filter((v) => v !== l && v.y - l.y <= high && l.y - v.y <= high && v.x - l.r <= wide && l.x - v.r <= wide);
    if ((work -= at.length * 9) < 0) return [];
    const far = (v) => (v.c - l.c) ** 2 + (v.y - l.y) ** 2;
    around.set(l, at.length > NEAR ? at.map((v) => [far(v), v]).sort((a, b) => a[0] - b[0]).slice(0, NEAR).map((r) => r[1]) : at);
  }
  for (const edge of EDGE) for (const side of EDGE) {
    const near = keys.map((k) => {
      return labels.get(k).slice(0, 8).flatMap((l) => {
        const rows = [];
        for (const v of around.get(l)) {
          const dy = v.y - l.y, dx = side(v) - edge(l);
          if (dx <= wide && dx >= -wide) rows.push({ dx, dy, cell: v, label: l });
        }
        return rows;
      });
    });
    const tried = new Set();
    // The label with the fewest numbers around it first; with one more than may be missing, one of them has to be right.
    for (const from of near.filter((r) => r.length).sort((a, b) => a.length - b.length).slice(0, keys.length - least + 1)) for (const at of from) {
      const spot = Math.round(at.dx / 2) * 1000 + Math.round(at.dy / 2);
      if (tried.has(spot)) continue;
      tried.add(spot);
      const hits = new Map();
      const used = new Set();
      let off = 0;
      near.forEach((rows, i) => {
        work -= rows.length;
        let best = null;
        let least_ = Infinity;
        for (const r of rows) { const h = Math.abs(r.dx - at.dx), v = Math.abs(r.dy - at.dy); if (h <= tx && v <= ty && h + v < least_ && !used.has(r.cell)) { best = r; least_ = h + v; } }
        if (best) { hits.set(keys[i], best); used.add(best.cell); off += least_; }
      });
      if (work < 0) return [];
      if (hits.size >= least) found.push({ hits, count: hits.size, off, far: Math.hypot(at.dx, at.dy) });
    }
  }
  // "Arcana +7" in one piece: each has its own.
  const own = new Map();
  for (const k of keys) for (const l of labels.get(k)) if (!own.has(k) && l.twin && values.includes(l.twin)) own.set(k, { cell: l.twin, label: l });
  if (own.size >= least) found.push({ hits: own, count: own.size, off: 0, far: 0 });
  return found.sort((a, b) => b.count - a.count || a.off + a.far / 4 - b.off - b.far / 4).slice(0, 80);
}

const labelsOf = (cells, test) => { const out = new Map(); for (const c of cells) if (c.key && test(c.key)) { if (!out.has(c.key)) out.set(c.key, []); out.get(c.key).push(c); } return out; };

function readScores(cells) {
  const labels = labelsOf(cells, (k) => ABILITIES.includes(k));
  if (labels.size < 6) return null;
  const nums = cells.filter((c) => !c.key && numberIn(c.t) !== null);
  const scores = patterns(labels, nums.filter((c) => /^\d{1,2}$/.test(c.t) && numberIn(c.t) >= 1 && numberIn(c.t) <= 30), { least: 6, tx: 7 });
  const mods = patterns(labels, nums.filter((c) => signedIn(c.t)), { least: 5, tx: 8 });
  let best = null;
  for (const s of scores) for (const m of mods) {
    let fits = 0;
    for (const a of ABILITIES) if (m.hits.has(a) && abilityMod(numberIn(s.hits.get(a).cell.t)) === numberIn(m.hits.get(a).cell.t)) fits += 1;
    const value = fits * 100 - (s.off + m.off) - (s.far + m.far) / 4;
    if (fits >= 4 && (!best || value > best.value)) best = { s, m, fits, value };
  }
  const values = (p) => Object.fromEntries(ABILITIES.map((a) => [a, numberIn(p.hits.get(a).cell.t)]));
  if (best) {
    const all = values(best.s);
    const good = ABILITIES.filter((a) => best.m.hits.has(a) && abilityMod(all[a]) === numberIn(best.m.hits.get(a).cell.t));
    return { all, sure: good, cells: [...best.s.hits.values(), ...best.m.hits.values()].map((h) => h.cell), labels: [...best.s.hits.values()].map((h) => h.label) };
  }
  // No modifiers: all six in one way, and no other way that says something else.
  const sets = new Map(scores.map((p) => [JSON.stringify(values(p)), p]));
  if (!sets.size) return null;
  const [first] = scores;
  return { all: values(first), sure: sets.size === 1 && !mods.length && Object.values(values(first)).every((n) => n >= 3) ? ABILITIES : [], cells: [...first.hits.values()].map((h) => h.cell), labels: [] };
}

function readSkills(cells, scores, bonus) {
  const labels = labelsOf(cells, (k) => k.startsWith('skill:'));
  if (labels.size < 9) return null;
  const of = (k) => abilityMod(scores[SKILLS[k.slice(6)]]);
  const known = (k) => scores[SKILLS[k.slice(6)]] !== undefined;
  let best = null;
  for (const p of patterns(labels, cells.filter((c) => !c.key && /^[+-]?\s?\d{1,2}$/.test(c.t)), { wide: 260, high: 40, tx: 6, least: Math.max(6, Math.ceil(labels.size * 0.6)) })) {
    let good = 0, signed = 0;
    for (const [k, h] of p.hits) { const over = numberIn(h.cell.t) - of(k); if (known(k) && [0, bonus, 2 * bonus, Math.floor(bonus / 2)].includes(over)) good += 1; if (signedIn(h.cell.t)) signed += 1; }
    const value = good * 10 + signed - p.off / p.count - p.far / 50;
    if (!best || value > best.value) best = { p, good, value };
  }
  if (!best) return null;
  const { hits } = best.p;
  const out = { cells: [...hits.values()].map((h) => h.cell), skills: [], expertise: [], doubt: [], sure: best.good >= 6 && best.good >= hits.size * 0.8, quote: '' };
  for (const [k, h] of hits) {
    if (!known(k)) continue;
    const over = numberIn(h.cell.t) - of(k);
    const name = k.slice(6);
    if (over === bonus) out.skills.push(name);
    else if (over === 2 * bonus) { out.skills.push(name); out.expertise.push(name); } else if (over > 0 && over !== Math.floor(bonus / 2)) { out.doubt.push(name); out.quote ||= `${h.label.t} ${h.cell.t}`; }
  }
  if (!out.sure && best.good < hits.size / 2) return null;
  return out;
}

/* ------------------------------------------------------------------ */
/* one value for each label, the best for all of them                  */
/* ------------------------------------------------------------------ */

const FAR = 64;
const mid = (c) => c.y - 0.35 * c.s;
/** How far a value is from a label, and on which side of it: { cost, dir }, or null. */
function reach(l, v, cells) {
  const top = v.y - 0.75 * v.s, foot = v.y;
  const [ltop, lfoot] = [l.y - 0.75 * l.s, l.foot || l.y];
  const ways = [];
  const across = Math.min(Math.abs(v.c - l.c), Math.abs(v.x - l.x));
  const over = Math.min(v.r, l.r) - Math.max(v.x, l.x);
  if (over > 0 || across < 12) {
    if (foot <= ltop + 1.5) ways.push({ dir: 'up', cost: ltop - foot + 0.4 * across });
    else if (top >= lfoot - 1.5) ways.push({ dir: 'down', cost: top - lfoot + 0.4 * across });
  }
  const line = Math.abs(mid(v) - mid(l));
  if (line < 0.55 * Math.max(v.s, l.s)) {
    const [gap, dir] = v.x >= l.r - 1 ? [v.x - l.r, 'right'] : [l.x - v.r, 'left'];
    if (gap >= -1 && gap < 150) {
      const [a, b] = dir === 'right' ? [l.r, v.x] : [v.r, l.x];
      const between = cells.filter((o) => o !== l && o !== v && o.c > a && o.c < b && Math.abs(mid(o) - mid(l)) < 0.5 * Math.max(o.s, l.s)).length;
      ways.push({ dir, cost: (l.split && v.split && gap < 12 ? 0 : 1) * (gap * 0.55 + line) + between * 30 });
    }
  }
  ways.sort((a, b) => a.cost - b.cost);
  return ways[0]?.cost < FAR ? ways[0] : null;
}

/** The pairs with the least cost in all; a label may stay alone for `none`. cost[i][j] may be Infinity. */
function matched(cost, none) {
  const n = cost.length;
  const m = (cost[0]?.length || 0) + n;
  const at = (i, j) => (j < m - n ? Math.min(cost[i][j], 1e6) : none);
  const u = new Array(n + 1).fill(0), v = new Array(m + 1).fill(0), p = new Array(m + 1).fill(0), way = new Array(m + 1).fill(0);
  for (let i = 1; i <= n; i += 1) {
    p[0] = i;
    let j0 = 0;
    const low = new Array(m + 1).fill(Infinity), used = new Array(m + 1).fill(false);
    do {
      used[j0] = true;
      const i0 = p[j0];
      let delta = Infinity, j1 = 0;
      for (let j = 1; j <= m; j += 1) if (!used[j]) {
        const cur = at(i0 - 1, j - 1) - u[i0] - v[j];
        if (cur < low[j]) { low[j] = cur; way[j] = j0; }
        if (low[j] < delta) { delta = low[j]; j1 = j; }
      }
      for (let j = 0; j <= m; j += 1) if (used[j]) { u[p[j]] += delta; v[j] -= delta; } else low[j] -= delta;
      j0 = j1;
    } while (p[j0] !== 0);
    do { const j1 = way[j0]; p[j0] = p[j1]; j0 = j1; } while (j0);
  }
  const out = new Array(n).fill(-1);
  for (let j = 1; j <= m; j += 1) if (p[j] && j <= m - n && cost[p[j] - 1][j - 1] < none) out[p[j] - 1] = j - 1;
  return out;
}


/**
 * Each label of a page that stands alone with its value: [{ key, label, cell, value, dir, cost, others, agreed }]. `others` are the
 * values nobody has that would do nearly as well; `agreed` says that a pair which the rules bear out has its value on the same side.
 */
function pairs(cells, free, idx, bears, only = () => true) {
  const labels = cells.filter((c) => c.key && only(c.key) && (TAKES[c.key] || TEXT.has(c.key)) && !c.head).slice(0, 60);
  if (labels.length < 2) return [];
  const values = cells.filter((c) => !c.key && !c.head && free(c) && c.t.length <= 60);
  const know = { classes: idx.classes, species: idx.species, background: idx.backgrounds, subclass: idx.allSubs };
  const suits = (l, c) => {
    if (TAKES[l.key]) { const value = TAKES[l.key](c.t); return value === null ? null : { value, k: bears(l.key, value) === true ? 0.5 : bears(l.key, value) === false ? 1.5 : 1 }; }
    if (!/\p{L}{2}/u.test(c.t) || c.t.split(' ').length > 8 || HEADS.not.test(c.f) || HEADS.gear.test(c.f) || HEADS.story.test(c.f)) return null;
    const names = ['classes', 'species', 'background', 'subclass'].filter((k) => namesIn(c.t, know[k]).length);
    if (know[l.key]) return names.includes(l.key) ? { value: c.t, k: 0.5 } : names.length ? null : { value: c.t, k: 1.4 };
    if (l.key === 'alignment') return { value: c.t, k: /\b(?:good|evil|neutral|lawful|chaotic|unaligned)\b/i.test(c.t) ? 0.4 : 2 };
    return names.length && !/\p{L}+ \p{L}+ /u.test(c.t) || /\b(?:good|evil|neutral|lawful|chaotic)\b/i.test(c.t) || !/^\p{Lu}/u.test(c.t) || /[.;:]$|\d/.test(c.t) ? null : { value: c.t, k: l.key === 'player' ? 1.1 : 1 };
  };
  // For each label the values that are near enough, twenty at most; and only those values go into the matching.
  const near = labels.map((l) => {
    const rows = [];
    for (const v of values) {
      // Written as one, they belong together and to nobody else.
      if (l.twin ? v !== l.twin : v.twin?.key) continue;
      if (v.y - l.y > 90 || l.y - v.y > 90 || v.x > l.r + 160 || v.r < l.x - 160) continue;
      const way = reach(l, v, cells);
      const fit = way && suits(l, v);
      if (fit) rows.push({ ...way, ...fit, cell: v });
    }
    return rows.sort((a, b) => a.cost * a.k - b.cost * b.k).slice(0, 20);
  });
  const seats = new Map();
  for (const rows of near) for (const w of rows) if (!seats.has(w.cell)) seats.set(w.cell, seats.size);
  const ways = near.map((rows) => { const row = new Array(seats.size).fill(null); for (const w of rows) row[seats.get(w.cell)] = w; return row; });
  let side = new Map();                 // how the labels of one size have their values
  let out = [];
  const style = (l) => Math.round(l.s * 2);
  for (let turn = 0; turn < 3; turn += 1) {
    const factor = (l, w) => {
      const own = side.get(style(l)), all = side.get('all');
      const of = own?.size ? own : all;
      if (!of?.size) return 1;
      const most = Math.max(...of.values());
      return (of.get(w.dir) || 0) >= most * 0.7 ? 0.6 : of.has(w.dir) ? 0.9 : 1.5;
    };
    const cost = ways.map((row, i) => row.map((w) => (w ? (w.cost + 3) * w.k * factor(labels[i], w) : Infinity)));
    out = matched(cost, FAR).map((j, i) => {
      if (j < 0) return null;
      const w = ways[i][j];
      return { key: labels[i].key, label: labels[i], ...w, total: cost[i][j], rest: ways[i].map((o, h) => (o && h !== j ? { ...o, total: cost[i][h] } : null)).filter(Boolean) };
    }).filter(Boolean);
    const next = new Map();
    const before = JSON.stringify([...side].map(([s, m]) => [s, ...m]));
    for (const p of out) if (p.k === 0.5 && TEXT.has(p.key) || bears(p.key, p.value) === true || p.key === 'dice' || p.key === 'alignment' && p.k < 1) for (const s of [style(p.label), 'all']) { if (!next.has(s)) next.set(s, new Map()); next.get(s).set(p.dir, (next.get(s).get(p.dir) || 0) + 1); }
    side = next;
    if (turn && JSON.stringify([...side].map(([s, m]) => [s, ...m])) === before) break;
  }
  const taken = new Set(out.map((p) => p.cell));
  for (const p of out) {
    p.others = p.rest.filter((o) => !taken.has(o.cell) && o.total < p.total * 1.6 + 4 && o.value !== p.value);
    const own = side.get(style(p.label))?.size ? side.get(style(p.label)) : side.get('all');
    p.agreed = Boolean(own?.size && own.get(p.dir) >= Math.max(1, Math.max(...own.values()) * 0.5) && !(p.k === 0.5 && own.get(p.dir) === 1 && TEXT.has(p.key)));
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* lists and tables                                                    */
/* ------------------------------------------------------------------ */

const bareName = (t) => t.replace(/^[\s\u2022*\u25cf\u25cb\u25a1\u2610-]+/, '').replace(/\s*[[(](?:r|c|ritual|conc\.?|concentration|p)[\])]/gi, '').replace(/[\s*\u2020.,;]+$/, '');
/** The one name of the list that the words are, whole; or null. */
function whole(text, index) {
  const t = bareName(text);
  const [hit] = namesIn(t, index);
  return hit && /^\W*$/.test(t.slice(0, hit.at)) && /^\W*$/.test(t.slice(hit.end)) ? hit.x : null;
}
function thingIn(text, idx) {
  let t = bareName(text);
  let qty = 1;
  const front = /^(\d{1,3})\s*[x\u00d7]?\s+(?=\p{L})/iu.exec(t), back = /\s*(?:\(\s*[x\u00d7]?\s*(\d{1,3})\s*\)|[x\u00d7]\s*(\d{1,3}))$/i.exec(t);
  if (front) { qty = Number(front[1]); t = t.slice(front[0].length); } else if (back) { qty = Number(back[1] || back[2]); t = t.slice(0, back.index); }
  const plus = /^(.*?),?\s*\+[1-3]$/.exec(t);
  const hit = whole(t, idx.items) || (plus && whole(plus[1], idx.items) ? { name: t } : null) || (/\(/.test(t) ? whole(t.replace(/\s*\([^)]*\)\s*$/, ''), idx.items) : null);
  return { name: hit?.name || t, qty: qty || 1, known: Boolean(hit) };
}

const PURSE = /^([\d,]{1,9})\s*([csegp]p)$/i;
function tables(cells, idx, take) {
  const lines = new Map();
  for (const c of cells) { const kind = Object.keys(ROWS).find((k) => ROWS[k].test(c.f)); if (kind) { const y = [...lines.keys()].find((k) => Math.abs(k - c.y) < 2.5) ?? c.y; if (!lines.has(y)) lines.set(y, []); lines.get(y).push({ c, kind }); } }
  for (const row of lines.values()) {
    row.sort((a, b) => a.c.x - b.c.x);
    if (!row.some((h) => h.kind === 'name') || !row.some((h) => ['qty', 'gear', 'spell', 'attack'].includes(h.kind))) continue;
    for (const h of row) h.c.head = true;
    row.forEach((h, i) => {
      if (h.kind !== 'name') return;
      const more = [];
      for (let j = i + 1; j < row.length && row[j].kind !== 'name'; j += 1) more.push(row[j]);
      const next = row[i + 1]?.c.x ?? h.c.x + 220;
      const has = (k) => more.some((o) => o.kind === k) || (i > 0 && row.filter((o) => o.kind === 'name').length === 1 && row.some((o) => o.kind === k));
      const kind = /^spell/.test(h.c.f) || has('spell') && !has('qty') && !has('gear') ? 'spell' : has('attack') && !has('qty') ? 'attack' : 'gear';
      const count = more.find((o) => o.kind === 'qty') || (i > 0 && row[i - 1].kind === 'qty' ? row[i - 1] : null);
      let last = h.c.y;
      const under = cells.filter((c) => c.y > h.c.y + 3 && c.x >= h.c.x - 14 && c.x < next - 4).sort((a, b) => a.y - b.y);
      for (const c of under) {
        if (c.y - last > Math.max(34, 3.6 * c.s)) break;
        if (c.key && !whole(c.t, idx.spells) || HEADS.not.test(c.f) && c.t.length < 40) break;
        if (/^\W*\d*\W*$/.test(c.t)) continue;
        if (isProse(c.t)) break;
        last = c.y;
        if (/^=+|^-+$/.test(c.t)) continue;
        c.used = true;
        const n = count && cells.find((o) => Math.abs(o.y - c.y) < 3 && Math.abs(o.c - count.c.c) < 16 && /^\d{1,4}$/.test(o.t));
        if (n) n.used = true;
        take(kind, c, n ? Number(n.t) : null, true);
      }
    });
  }
}

/** "Gear: rope, a torch": what stands before the sign, when it is a word for a list; or ''. */
const FRONT = /^([A-Za-z &]{3,30}):\s+/;
const SKILLED = /^(?:skills?|skillproficienc(?:y|ies)|proficientskills|skillsproficient|trainedskills)$/;
const frontOf = (t) => { const f = flat(FRONT.exec(t)?.[1] || ''); return f && (SKILLED.test(f) ? 'skills' : Object.keys(HEADS).find((k) => HEADS[k].test(f)) || (/^(?:tools?|languages?|armou?r|savingthrows?)$/.test(f) ? 'not' : '')); };
const isHead = (c) => c.t.length <= 44 && (!c.key || c.split && c.key === 'level') && Object.values(HEADS).some((re) => re.test(c.f));
/** Lines that begin at one place, one under the other, up to the next heading: [[cell]]. */
function columns(cells) {
  const out = [];
  const byLeft = [...cells].sort((a, b) => a.y - b.y);
  const open = [];
  let first = 0;
  for (const c of byLeft) {
    while (first < open.length && c.y - open[first].at(-1).y > 2.6 * open[first].at(-1).s) first += 1;
    const at = !frontOf(c.t) && open.slice(first).find((col) => { const l = col.at(-1); return Math.abs(l.x - c.x) < 3 && Math.abs(l.s - c.s) < 0.12 * c.s && c.y - l.y > 0.5 * c.s && c.y - l.y < 2.6 * c.s; });
    if (isHead(c)) { const n = open.findIndex((col) => Math.abs(col.at(-1).x - c.x) < 3); if (n >= first) open.splice(n, 1); continue; }
    if (at) at.push(c); else { const col = [c]; open.push(col); out.push(col); }
  }
  return out;
}

const headings = new WeakMap();           // of a page: its headings
/** The heading that is nearest to a column, over it or under it: a word of HEADS, or ''. */
function headingOf(col, cells) {
  const [top, foot] = [col[0].y - col[0].s, col.at(-1).y];
  const [x, r] = [Math.min(...col.map((c) => c.x)), Math.max(...col.map((c) => c.r))];
  if (!headings.has(cells)) headings.set(cells, cells.flatMap((c) => { const kind = c.t.length <= 44 && /[a-z]{4}/.test(c.f) && !(c.key && !c.split) && Object.keys(HEADS).find((k) => HEADS[k].test(c.f)); return kind ? [{ c, kind }] : []; }).slice(0, 120));
  let best = null;
  for (const { c, kind } of headings.get(cells)) {
    const aside = Math.max(c.x, x) - Math.min(c.r, r);
    // A heading at the left stands over all the columns beside it, up to the next heading.
    const over = col.length > 1 && c.y <= top + 3 && c.x < x && !headings.get(cells).some((o) => o.c !== c && Math.abs(o.c.y - c.y) < 5 && o.c.x > c.x && o.c.x < r);
    if (col.includes(c) || aside > 30 && !over) continue;
    const far = c.y <= top + 3 ? top - c.y : c.y > foot ? c.y - foot : null;
    const cost = far + Math.max(0, aside) / 2;
    if (far !== null && far < 130 && (!best || cost < best.cost)) best = { cost, kind };
  }
  return best?.kind || '';
}

function lists(cells, idx, take) {
  const cols = columns(cells.filter((c) => !c.used && !c.head && c.t.length < 200));
  const waits = [];
  for (const col of cols) {
    const sp = col.filter((c) => whole(c.t, idx.spells)).length;
    const it = col.filter((c) => !c.key && thingIn(c.t, idx).known).length;
    if (!sp && !it) {
      // "Mace, shield, 3 torches" under its heading, over as many lines as it takes.
      const all = col.map((c) => c.t).join(' ');
      if (!/,|\s[\u00b7\u2022|]\s/.test(all) || all.length > 3000) continue;
      const front = FRONT.exec(all);
      const bits = all.slice(front?.[0].length || 0).split(/,(?!\s*\+\d)(?![^(]*\))|;|\s[\u00b7\u2022|]\s/).map((b) => b.trim()).filter(Boolean);
      const [a, b] = [bits.filter((w) => whole(w, idx.spells)).length, bits.filter((w) => PURSE.test(w) || thingIn(w, idx).known).length];
      const kind = front ? frontOf(all) : headingOf(col, cells);
      if (kind === 'skills') { const said = bits.map((w) => KEYS.get(flat(w.replace(/\s*[+-]\d+$/, '')))); if (said.every((k) => k?.startsWith('skill:'))) for (const k of said) take('skill', { t: k.slice(6) }); continue; }
      const most = kind === 'spells' ? a : kind === 'gear' ? b : 0;
      if (most >= Math.max(1, bits.length * 0.6)) for (const w of bits) take(kind === 'gear' ? 'gear' : 'spell', { ...col[0], t: w }, null, true);
      continue;
    }
    const head = headingOf(col, cells);
    if (head === 'not') { if (col.length < 2 || Math.max(sp, it) < col.length * 0.6) continue; waits.push([col, 'not']); continue; }
    const spell = sp > it || sp === it && head === 'spells';
    if (Math.max(sp, it) < col.length * 0.6 || col.length < 2 && !(spell ? head === 'spells' : head === 'gear')) { waits.push([col, spell ? 'spell' : 'gear']); continue; }
    // Under "Attacks" stand weapons with what they hit for. A list without that is the pack, whose own heading is farther off.
    const hits = head === 'attacks' && col.some((c) => cells.some((o) => signedIn(o.t) && Math.abs(o.y - c.y) < 3 && o.x > c.x));
    for (const c of col) take(spell ? 'spell' : hits ? 'attack' : 'gear', c, null, col.length > 2);
  }
  return waits;
}

/**
 * Where the spells stand beside a column with what each comes from, a class name in most rows, those of something
 * else are a feat's or a staff's, and not the hero's own: [{ id, spell, from }].
 */
function givenBy(rows, { classes }) {
  const names = new Set(classes.map((c) => flat(c.name)));
  const beside = rows.map(({ x, c, cells }) => {
    const [next] = cells.filter((o) => o !== c && Math.abs(o.y - c.y) < 3 && o.x > c.x).sort((a, b) => a.x - b.x);
    return { x, next };
  }).filter((r) => r.next);
  const at = beside.filter((r) => names.has(flat(r.next.t))).map((r) => r.next.x);
  const inColumn = beside.filter((r) => at.filter((x) => Math.abs(x - r.next.x) < 3).length > 1);
  const own = new Set(inColumn.filter((r) => names.has(flat(r.next.t))).map((r) => r.x.id));
  return inColumn.filter((r) => !own.has(r.x.id) && /^\p{L}/u.test(r.next.t)).map((r) => ({ id: r.x.id, spell: r.x.name, from: r.next.t }));
}

/* ------------------------------------------------------------------ */
/* all of it                                                           */
/* ------------------------------------------------------------------ */

/** The lines that tell of the hero, put together: what stands under a heading for it, or says I, she or he. Rules say "you". */
function storyOf(cells) {
  const out = [];
  for (const col of columns(cells.filter((c) => c.t.length > 14 || /[.!?]$/.test(c.t)))) {
    const text = oneSpace(col.map((c) => c.t).join(' '));
    const head = headingOf(col, cells);
    if (text.length < 24 || /\b(?:you|your)\b/i.test(text) && !/\b(?:I|my)\b/.test(text) || !/\p{Ll}/u.test(text)) continue;
    if (head === 'story' && isProse(text) || isProse(text) && (firstPerson(text) || /\b(?:she|he|her|his)\b/i.test(text)) && head !== 'not') out.push(text);
  }
  return out.join('\n\n');
}

/**
 * What the places say: null when the pages are no printed form, else { name, classes, species, background, scores,
 * skills, expertise, heard, spells, things, coins, said, story, likely, strange, sure }, as readWords has them.
 */
export function readPlaces(pages, lists_, words = null) {
  if (!Array.isArray(pages)) return null;
  const idx = indexes(lists_);
  const all = pages.slice(0, 12).map((p) => (Array.isArray(p) ? cellsOf(p.slice(0, 1000)) : []));
  const bare = new Set(all.flat().filter((c) => c.key && !c.split).map((c) => c.key));
  if (bare.size < 12) return null;
  // One column with a word to a line is no form.
  if (all.every((cells) => cells.filter((c) => Math.abs(c.x - cells[0].x) < 3).length > 0.85 * cells.length)) return null;

  const spells = new Map(), things = new Map(), waits = [];
  const swung = [], purseIn = {};
  const good = new Set(), cast = [];
  let page = null;
  const take = (kind, c, n, listed) => {
    if (kind === 'skill') { good.add(c.t); return; }
    if (kind === 'spell') { const x = whole(c.t, idx.spells); if (x) { spells.set(x.id, { x, s: c.s }); cast.push({ x, c, cells: page }); } return; }
    const coin = PURSE.exec(c.t);
    if (coin) { purseIn[coin[2].toLowerCase()] = Number(coin[1].replace(/,/g, '')); return; }
    const t = thingIn(c.t, idx);
    if (kind === 'attack') { if (t.known) swung.push(t); return; }
    if (!t.known && (!listed || !/^\p{L}[\p{L}\d' ,()+-]{2,50}$/u.test(t.name) || isProse(t.name))) return;
    const had = things.get(t.name.toLowerCase());
    if (had) had.qty += n ?? t.qty; else things.set(t.name.toLowerCase(), { name: t.name, qty: n ?? t.qty });
  };
  for (const cells of all) { page = cells; tables(cells, idx, take); waits.push(...lists(cells, idx, take).map((w) => [...w, cells])); }
  // One name alone counts when the page has a list of such, printed the same way.
  if (spells.size > 2) for (const [col, kind] of waits) if (kind === 'spell') for (const c of col) { const x = whole(c.t, idx.spells); if (x && !c.key && [...spells.values()].some((o) => Math.abs(o.s - c.s) < 0.3)) spells.set(x.id, { x, s: c.s }); }
  const gifts = givenBy(cast, lists_);
  for (const g of gifts) spells.delete(g.id);
  for (const t of swung) if (!things.has(t.name.toLowerCase())) things.set(t.name.toLowerCase(), t);

  const likely = {}, strange = [], scores = {}, said = {}, coins = purseIn, quotes = {};
  const used = new Set();
  // Scores: the page on which most of them are borne out.
  const got = all.map(readScores).filter(Boolean).sort((a, b) => b.sure.length - a.sure.length)[0];
  if (got) {
    for (const a of got.sure) scores[a] = got.all[a];
    const rest = ABILITIES.filter((a) => !got.sure.includes(a));
    if (rest.length) likely.scores = { value: Object.fromEntries(rest.map((a) => [a, got.all[a]])), quote: rest.map((a) => `${ABILITY_NAMES[a]} ${got.all[a]}`).join(', ') };
    for (const c of got.cells) used.add(c);
  }

  const whoIs = (classes) => {
    const level = classes.reduce((n, c) => n + (c.level || 0), 0);
    const bonus = level >= 1 && level <= 20 && classes.every((c) => c.level) ? proficiencyBonus(level) : 0;
    const con = scores.con === undefined ? null : abilityMod(scores.con);
    const range = () => {
      if (!bonus || con === null) return null;
      const dice = classes.map((c) => [Number(lists_.classes.find((x) => x.id === c.id)?.hitDie) || 0, c.level]);
      if (dice.some(([d]) => !d)) return null;
      const least = dice.reduce((n, [, l]) => n + l * Math.max(1, 1 + con), 0) + Math.min(...dice.map(([d]) => d)) - 1;
      // Tough gives two for each level, being a dwarf one, and a few subclasses one.
      return [least, dice.reduce((n, [d, l]) => n + l * (d + con + 4), 0)];
    };
    return (key, v) => {
      if (key === 'prof') return bonus ? v === bonus : null;
      if (key === 'initiative' && scores.dex !== undefined) return v === abilityMod(scores.dex) || (bonus && v === abilityMod(scores.dex) + bonus) || null;
      if (key === 'dc') return bonus && Object.keys(scores).length === 6 ? ['int', 'wis', 'cha'].some((a) => v === 8 + bonus + abilityMod(scores[a])) : null;
      if (key === 'hit') return bonus && Object.keys(scores).length === 6 ? ['int', 'wis', 'cha'].some((a) => v === bonus + abilityMod(scores[a])) : null;
      if (key === 'hp' || key === 'hpAny' || key === 'max') { const r = range(); return r ? (v >= r[0] && v <= r[1] ? null : false) : null; }
      return null;
    };
  };
  // "Wizard 5 \u00b7 level 5 \u00b7 Gnome": the part with the class.
  const rowOf = (t) => t.split(/\s[\u00b7\u2022|]\s/).map(rowIn).find((r) => r.length) || [];
  const rowIn = (t) => classRow(t.replace(/\s*\/\s*(?=\d)/g, ' '), lists_, idx).map((r) => ({ id: r.x.id, level: r.level, sub: r.sub }));
  const free = (c) => !used.has(c) && !c.used;
  // First who they are, then the numbers that hang on that.
  let who = all.map((cells) => pairs(cells, free, idx, () => null, (k) => TEXT.has(k) || ['level', 'prof', 'xp', 'dice', 'ac'].includes(k)));
  const text = (key) => who.flat().filter((p) => p.key === key);
  const single = (key, index) => {
    const good = text(key).filter((p) => p.k === 0.5);
    const names = [...new Set(good.map((p) => namesIn(p.value, index)[0]?.x.id))];
    if (names.length === 1 && !/\bhalf-/i.test(good[0].value)) { quotes[key] = `${good[0].label.t}: ${good[0].value}`; return names[0]; }
    if (names.length > 1) likely[key] = names.map((value) => ({ value, quote: good.find((p) => namesIn(p.value, index)[0]?.x.id === value).value }));
    else { const [odd] = text(key).filter((p) => p.agreed); if (odd) strange.push(`${key === 'species' ? 'Species' : 'Background'}: ${odd.value}`); }
    return null;
  };
  let species = single('species', idx.species);
  let background = single('background', idx.backgrounds);
  let classes = [];
  const rows = text('classes').filter((p) => p.k === 0.5).map((p) => rowOf(p.value));
  if (new Set(rows.map((r) => r.map((c) => c.id).join())).size === 1) [classes] = rows;
  // "Orc Paladin 6 (Oath of Devotion)" at the top of the first page needs no label.
  const top = (c) => c.y < 170 && !c.key && c.t.length < 90;
  const titled = classes.length ? [] : (all[0] || []).filter(top).map((c) => ({ c, row: rowOf(c.t) })).filter(({ row }) => row.length && row.every((r) => r.level));
  if (titled.length === 1 && !(words?.classes.length && !titled[0].row.some((r) => r.id === words.classes[0].class))) {
    const [{ c, row }] = titled;
    classes = row;
    quotes.classes = c.t;
    for (const r of classes) if (!r.sub) r.sub = namesIn(c.t, idx.subs({ id: r.id, ...lists_.classes.find((x) => x.id === r.id) }))[0]?.x || null;
    const [kin] = [...new Set(namesIn(c.t, idx.species).map((h) => h.x.id))].filter((_, n, own) => own.length === 1);
    if (!species && kin && !/\bhalf\b/i.test(c.t)) species = kin;
    const [from] = [...new Set(namesIn(c.t, idx.backgrounds).map((h) => h.x.id))].filter((_, n, own) => own.length === 1);
    if (!background && from) background = from;
  }
  if (classes.length === 1 && !classes[0].level) {
    // The hit dice say the level as well, and the proficiency bonus goes with it. A number under "Level" alone may be the next frame's.
    const levels = [...new Set(text('level').map((p) => p.value))];
    const dice = [...new Set(text('dice').map((p) => Number(/^\d+/.exec(p.value)?.[0]) || 0).filter(Boolean))];
    const profs = text('prof').map((p) => p.value);
    const borne = (n) => (dice.length ? dice.includes(n) : profs.length > 0 && profs.every((v) => v === proficiencyBonus(n)));
    if (levels.length === 1 && borne(levels[0])) [classes[0].level] = levels;
    else if (levels.length) likely.level = levels.slice(0, 3).map((value) => ({ value, quote: `Level: ${value}` }));
  }
  for (const c of classes) if (!c.sub) for (const p of text('subclass')) c.sub = namesIn(p.value, idx.subs({ id: c.id, ...lists_.classes.find((x) => x.id === c.id) }))[0]?.x || c.sub;
  const bears = whoIs(classes);
  const total = classes.reduce((n, c) => n + (c.level || 0), 0);
  let bonus = total ? proficiencyBonus(total) : 0;

  // The skills need the proficiency bonus: of the level, or as it stands on the page.
  if (!bonus) { const seen = [...new Set(text('prof').map((p) => p.value))]; if (seen.length === 1) [bonus] = seen; }
  const best = bonus ? all.map((cells) => readSkills(cells.filter((c) => !used.has(c)), scores, bonus)).filter(Boolean).sort((a, b) => b.sure - a.sure || b.cells.length - a.cells.length)[0] : null;
  if (best) for (const c of best.cells) used.add(c);
  // The saves stand beside the abilities once more: they are nobody else's.
  for (const cells of all) {
    const labels = labelsOf(cells, (k) => ABILITIES.includes(k));
    if (labels.size < 6 || !bonus) continue;
    const save = patterns(labels, cells.filter((c) => !used.has(c) && signedIn(c.t)), { least: 6 }).find((p) => [...p.hits].every(([a, h]) => scores[a] !== undefined && [0, bonus].includes(numberIn(h.cell.t) - abilityMod(scores[a]))));
    if (save) for (const h of save.hits.values()) used.add(h.cell);
  }

  who = all.map((cells) => pairs(cells, free, idx, bears));
  const odd = (key, p) => { if (!likely[key]) likely[key] = { value: p.value, quote: `${p.label.t}: ${p.cell.t}` }; };
  const settle = (key, rows_, sure) => {
    const good = rows_.filter(sure);
    const values = [...new Set(good.map((p) => p.value))];
    if (values.length === 1) said[key] = values[0]; else if (rows_.length) odd(key, good[0] || rows_[0]);
  };
  // A number that stands closer to an ability or a skill is most likely that one's.
  const theirs = (p) => all.some((cells) => cells.includes(p.cell) && cells.some((c) => (ABILITIES.includes(c.key) || c.key?.startsWith('skill:')) && Math.abs(c.y - p.cell.y) < 40 && reach(c, p.cell, cells)?.cost < p.cost));
  const clear = (p) => (p.agreed || !p.others.length) && !theirs(p);
  for (const key of ['prof', 'dc']) settle(key, text(key), (p) => bears(key, p.value) === true);
  settle('initiative', text('initiative'), (p) => bears('initiative', p.value) === true || clear(p));
  settle('ac', text('ac'), clear);
  settle('speed', text('speed').filter((p) => !/^(?:walking)$/.test(p.label.f)), (p) => (p.value >= 10 && p.value <= 80) && (/ft|feet/i.test(p.cell.t) || clear(p)));
  const most = text('hp').length ? text('hp') : text('hpAny').filter((p) => /\//.test(p.cell.t) || !text('now').length).concat(text('max').filter((p) => who.flat().some((o) => ['hpAny', 'now', 'temp'].includes(o.key) && Math.abs(o.label.y - p.label.y) < 70)));
  settle('hp', most, (p) => total > 0 && scores.con !== undefined && bears('hp', p.value) !== false && clear(p));
  if (said.hp === undefined && !likely.hp && text('now').length) odd('hp', text('now')[0]);
  const money = ['cp', 'sp', 'ep', 'gp', 'pp'].map((k) => text(k)[0]).filter(Boolean);
  const side = money.map((p) => p.dir).sort((a, b) => money.filter((p) => p.dir === b).length - money.filter((p) => p.dir === a).length)[0];
  const purse = money.length > 0 && all.find((cells) => cells.includes(money[0].cell));
  const kinds = purse ? purse.filter((c) => TAKES[c.key] === TAKES.coin) : [];
  // In a row of "0 cp 8 sp" one empty place moves all the others along: then only a number that is far from every other kind counts.
  const full = money.length === new Set(kinds.map((c) => c.key)).size && money.every((p) => p.dir === side);
  const adrift = [];
  for (const p of money) {
    if (!p.value || text(p.key).length > 1) continue;
    if (full && money.length > 1 || p.label.split || p.dir === side && !kinds.some((c) => c.key !== p.key && reach(c, p.cell, purse)?.cost < p.cost * 1.7 + 4)) coins[p.key] = p.value; else adrift.push(p.cell.t);
  }
  if (adrift.length) strange.push(`what kind these coins are: ${adrift.join(', ')}`);

  // The name: under or over its label as the others are, or alone there.
  let name = '';
  const called = text('name').filter((p) => p.value.length > 1);
  const strong = called.filter((p) => p.agreed || (p.cell.s > 1.2 * p.label.s && !p.others.length));
  const names = [...new Set(strong.map((p) => casedName(p.value)))];
  if (names.length === 1) [name] = names;
  else if (called.length) likely.name = [...new Map([...strong, ...called].map((p) => [p.value, { value: casedName(p.value), quote: `${p.label.t}: ${p.value}` }])).values()].slice(0, 3);

  if (!called.length) {
    // The largest words at the top of the first page. With what they are right under it, that is a name.
    const big = (all[0] || []).filter((c) => top(c) && /^\p{Lu}[\p{L}'-]*(?: [\p{L}'-]+){0,4}$/u.test(c.t) && !isHead(c) && !/sheet|character|dungeons|dragons|page/i.test(c.t) && ![idx.classes, idx.species, idx.backgrounds].some((x) => namesIn(c.t, x).length)).sort((a, b) => b.s - a.s);
    if (big.length && (big.length === 1 || big[0].s > 1.25 * big[1].s)) {
      const near_ = titled.some(({ c }) => Math.abs(c.x - big[0].x) < 12 && c.y > big[0].y && c.y - big[0].y < 2.5 * big[0].s);
      if (near_ && big[0].s > 1.25 * titled[0].c.s) name = casedName(big[0].t); else likely.name = [{ value: casedName(big[0].t), quote: big[0].t }];
    }
  }
  if (best && !best.sure && !good.size) likely.skills = { value: [...best.skills, ...best.doubt], quote: best.quote || `${best.skills[0]}` };
  else if (best?.doubt.length) likely.skills = { value: best.doubt, quote: best.quote };
  const story = storyOf(all.flat());
  // What the story says the hero has or casts is theirs as well.
  const told = story ? readWords(story, lists_) : null;
  for (const id of told?.spells || []) if (!spells.has(id)) spells.set(id, { x: { id } });
  for (const t of told?.things || []) if (!things.has(t.name.toLowerCase())) things.set(t.name.toLowerCase(), t);
  return {
    name, classes: classes.map((c) => ({ class: c.id, level: c.level || 1, subclass: c.sub && c.level >= 3 ? c.sub.id : null, ...(c.level ? {} : { unsure: true }) })), species, background, scores,
    skills: best?.sure ? best.skills : [...good], expertise: best?.sure ? best.expertise : [], heard: Boolean(best?.sure || good.size), spells: [...spells.keys()], gifts: gifts.map(({ spell, from }) => ({ spell, from })), things: [...things.values()], coins, said, story: storyCut(story), likely, strange, quotes,
    told, sure: all.flat().filter((c) => c.t.length < 44).map((c) => c.t).join('\n'),
  };
}

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
/**
 * The plain text, and what it left open out of the same pages with their columns kept apart. Where both are sure and
 * do not agree, nothing is filled in.
 */
export function readBoth(text, laid, lists, places = []) {
  const a = readWords(text, lists);
  const form = readPlaces(places, lists, a);
  if (form) return withForm(form, a, lists);
  if (!laid || !laid.trim()) return a;
  const b = readWords(laid, lists, { laid: true });
  const out = { ...a, likely: { ...a.likely }, said: { ...b.said, ...a.said }, coins: { ...b.coins, ...a.coins } };
  const ids = (list) => list.map((c) => [c.class, c.unsure ? 0 : c.level]);
  if (!a.classes.length || a.classes.some((c) => c.unsure) && same(a.classes.map((c) => c.class), b.classes.map((c) => c.class))) {
    // A story that names two is asked, whatever its columns say.
    if (b.classes.length && !(a.likely.classes?.length > 1)) { out.classes = b.classes; delete out.likely.classes; delete out.likely.level; if (b.likely.level) out.likely.level = b.likely.level; }
  } else if (b.classes.length && !b.classes.some((c) => c.unsure) && !same(ids(a.classes), ids(b.classes))) {
    out.classes = [];
    out.likely.classes = [a, b].map((r) => ({ value: r.classes[0].class, level: r.classes[0].level, subclass: r.classes[0].subclass, quote: r.quotes.classes || '' }));
  }
  for (const k of ['name', 'species', 'background']) {
    if (!a[k] && b[k] && !(a.likely[k]?.length > 1)) { out[k] = b[k]; out.quotes = { ...out.quotes, [k]: b.quotes[k] }; delete out.likely[k]; } else if (!a[k] && !a.likely[k] && b.likely[k]) out.likely[k] = b.likely[k];
  }
  const [x, y] = [a, b].map((r) => Object.keys(r.scores).length);
  const off = ABILITIES.some((k) => a.scores[k] !== undefined && b.scores[k] !== undefined && a.scores[k] !== b.scores[k]);
  if (off && y === 6) { out.scores = {}; out.likely.scores = { value: b.scores, quote: b.quotes.scores || '' }; } else if (y > x && !off) { out.scores = b.scores; delete out.likely.scores; if (b.likely.scores) out.likely.scores = b.likely.scores; }
  if (!a.heard && b.heard) { out.skills = b.skills; out.expertise = b.expertise; out.heard = true; delete out.likely.skills; if (b.likely.skills) out.likely.skills = b.likely.skills; }
  if (b.spells.length > a.spells.length) out.spells = b.spells;
  if (b.things.length > a.things.length) out.things = b.things;
  if (Object.keys(a.likely).length === 0 && !a.sure.trim()) out.sure = b.sure;
  out.strange = [...new Set([...a.strange, ...b.strange])].filter((s) => !(out.species && /^(?:Species|Race)/i.test(s)) && !(out.classes.length && /^Class/.test(s)) && !(out.background && /^Background/.test(s)));
  return out;
}

/** What a printed form says. Of its words by their order, only who they are is of use: the numbers would be anybody's. */
function withForm(form, words, lists) {
  const out = { ...form, likely: { ...form.likely }, quotes: { ...words.quotes, ...form.quotes } };
  if (!form.classes.length) {
    // The level stood beside the class by chance, unless one line has both.
    const row = words.classes.length ? classRow(words.quotes.classes || '', lists, indexes(lists)) : [];
    out.classes = words.classes.map((c) => (row.some((r) => r.x.id === c.class && r.level === c.level) ? c : { ...c, level: 1, subclass: null, unsure: true }));
    for (const k of ['classes', 'level']) if (words.likely[k]) out.likely[k] = words.likely[k];
  } else {
    out.classes = form.classes.map((c) => ({ ...c, subclass: c.subclass || words.classes.find((w) => w.class === c.class)?.subclass || null }));
    if (words.classes.length === 1 && form.classes.length === 1 && words.classes[0].class !== form.classes[0].class) {
      out.likely.classes = [form, words].map((r) => ({ value: r.classes[0].class, level: r.classes[0].level, subclass: r.classes[0].subclass, quote: r.quotes.classes || '' }));
      out.classes = [];
    }
  }
  if (!out.name && !out.likely.name) out.likely.name = words.name ? [{ value: words.name, quote: words.name }] : words.likely.name || [];
  if (!out.likely.name?.length) delete out.likely.name;
  for (const k of ['species', 'background']) {
    if (form[k] || form.likely[k]) continue;
    const seen = words[k] ? [{ value: words[k], quote: words.quotes[k] }] : words.likely[k] || form.told?.likely[k];
    if (seen) out.likely[k] = seen;
  }
  return out;
}
