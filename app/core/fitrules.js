/**
 * A hero who breaks the rules, made to fit them: what a sheet from elsewhere
 * has too much of goes, what is too high comes down, and each change is said.
 * Pure, and nothing is saved: the DM sees it and may take the hero as it was.
 *
 * Only what the rules count is touched. How strong a homebrew subclass is, is
 * for the balance test in the workshop (homebrew/balance-ui.js) to say.
 */

import { derive } from './derive.js';
import { settleScores } from './sheetread.js';
import { skillRoom } from './feats.js';
import { inWords } from './store.js';
import { ABILITIES, ABILITY_NAMES, POINT_BUY_BUDGET, POINT_BUY_COST, scoreOrder, spellbookProblems, spellReach, subclassAt } from './rules2024.js';

/** `lists` is { classes, spells, homebrew }. Returns { hero, changes: [{ part, text }], left: [text] }. */
export function fitToRules(from, sources, lists) {
  let hero = structuredClone(from);
  const changes = [];
  const left = [];
  const say = (part, text) => changes.push({ part, text });
  const clsOf = (id) => lists.classes.find((c) => c.id === String(id).toLowerCase());

  let room = 20;
  hero.classes = (hero.classes || []).map((c) => {
    const level = Math.max(1, Math.min(room, Math.trunc(Number(c.level)) || 1));
    if (level !== c.level) say('class', `${clsOf(c.class)?.name || c.class}: level ${c.level} is now ${level}. All levels together are 20 at most.`);
    room -= level;
    const at = subclassAt(clsOf(c.class));
    if (c.subclass && Number.isFinite(at) && level < at) {
      say('class', `The subclass waits until ${clsOf(c.class)?.name} level ${at}.`);
      return { ...c, level, subclass: null };
    }
    return { ...c, level };
  });

  // Scores: the first ones are 18 at most, as three dice make them, and with everything 20.
  // A background that nobody has named yet may have raised one by 2, and so may a feat that is still to be chosen.
  const first = hero.background && !derive(hero, sources).choices.some((c) => !c.value && /^feat:.*:\d+$/.test(c.key)) ? 18 : 20;
  for (const a of ABILITIES) {
    const v = hero.abilities[a];
    const fit = Math.max(3, Math.min(first, v));
    if (fit !== v) hero.abilities = { ...hero.abilities, [a]: fit };
  }
  const was = derive(from, sources).abilities;
  let now = derive(hero, sources).abilities;
  const top = Object.fromEntries(ABILITIES.filter((a) => now[a] > 20).map((a) => [a, 20]));
  const boon = hero.classes.some((c) => c.level >= 19);
  if (Object.keys(top).length && !boon) { hero = { ...settleScores(hero, top, sources), abilityMethod: hero.abilityMethod }; now = derive(hero, sources).abilities; }
  for (const a of ABILITIES) if (was[a] !== now[a]) say('scores', `${ABILITY_NAMES[a]} ${was[a]} is now ${now[a]}.`);

  let d = derive(hero, sources);
  const { from: may, held, n } = skillRoom(hero, d, lists.classes);
  if (n && held) {
    const given = new Set(Object.entries(derive({ ...hero, skills: [], expertise: [] }, sources).skills).filter(([, s]) => s.proficient).map(([k]) => k));
    const own = hero.skills.filter((s) => !given.has(s));
    // With homebrew that nobody can count, `may` is empty and any skill will do.
    const fits = own.filter((s) => !may.length || may.includes(s));
    // A background gives two, whichever it is, and a few species give one: those stay until somebody says which it was.
    const open = (hero.background ? 0 : 2) + (hero.species ? 0 : 1);
    const over = Math.max(0, skillRoom({ ...hero, skills: fits }, d, lists.classes).over);
    const spare = own.filter((s) => !fits.includes(s));
    const extra = Math.max(0, open - over);
    const kept = new Set([...(over > open ? fits.slice(0, fits.length - (over - open)) : fits), ...spare.slice(0, extra)]);
    const stay = own.filter((s) => kept.has(s));
    const gone = own.filter((s) => !stay.includes(s));
    if (gone.length) {
      hero.skills = stay;
      say('skills', `${inWords(gone.map(cap))} ${gone.length === 1 ? 'is' : 'are'} left out. ${n} skill${n === 1 ? '' : 's'} from the class, out of its list.`);
    }
  }
  d = derive(hero, sources);
  // Expertise is an answer to a question of the class. What nobody asked for is too much.
  const extra = (hero.expertise || []).filter((s) => !d.skills[s]?.proficient || !d.choices.some((c) => /expertise/i.test(c.key)));
  if (extra.length) { hero.expertise = hero.expertise.filter((s) => !extra.includes(s)); say('skills', `No expertise in ${inWords(extra.map(cap))}: nothing gives it.`); }

  fitSpells();

  for (const k of ['species', 'background']) if (!hero[k]) left.push(`The ${k} is not known, so what it gives could not be checked.`);
  d = derive(hero, sources);
  for (const c of d.choices) if (c.problem) left.push(c.problem);
  if (hero.classes.length > 1) {
    for (const c of hero.classes) {
      const say13 = String(clsOf(c.class)?.primaryAbility || '');
      const asked = ABILITIES.filter((a) => say13.includes(ABILITY_NAMES[a]));
      const good = asked.filter((a) => d.abilities[a] >= 13);
      if (asked.length && (/ or /.test(say13) ? !good.length : good.length < asked.length)) left.push(`${clsOf(c.class).name} beside another class asks for 13 in ${say13}.`);
    }
  }
  return { hero, changes, left };

  function fitSpells() {
    const all = lists.spells;
    const nameOf = (id) => all.find((s) => s.id === id)?.name || id;
    const gifts = (derive(hero, sources).grantedSpells || []).map((s) => s.name);
    const look = () => spellbookProblems(hero, lists.classes, all, gifts);
    let p = look();
    if (!p.caster) {
      const n = (hero.spells?.known || []).length + (hero.spells?.prepared || []).length;
      if (n) { hero.spells = { known: [], prepared: [] }; say('spells', `${n === 1 ? 'A spell is' : `${n} spells are`} left out. The class casts none.`); }
      return;
    }
    const drop = (ids, why) => {
      if (!ids.length) return;
      hero.spells = { known: hero.spells.known.filter((x) => !ids.includes(x)), prepared: hero.spells.prepared.filter((x) => !ids.includes(x)) };
      const names = ids.map(nameOf);
      say('spells', `${names.length > 6 ? `${names.slice(0, 5).join(', ')} and ${names.length - 5} more` : inWords(names)}: ${why}`);
    };
    drop([...new Set([...p.unknownIds, ...p.wrongClass])], 'not on the list of the class.');
    drop(p.wrongLevel, 'in the wrong list.');
    drop(hero.spells.prepared.filter((id) => { const s = all.find((x) => x.id === id); return s && !gifts.includes(s.name) && s.level > spellReach(hero, lists.classes, s, lists.homebrew); }), 'too high for this level.');
    p = look();
    const own = (ids) => ids.filter((id) => !gifts.includes(nameOf(id)));
    drop(own(hero.spells.known).slice(p.budget.cantrips), `more than the ${p.budget.cantrips} cantrips they may know.`);
    drop(own(hero.spells.prepared).slice(p.budget.prepared), `more than the ${p.budget.prepared} spells they may prepare.`);
  }
}

const cap = (s) => String(s).replace(/^./, (m) => m.toUpperCase());

/** The first scores brought down to what 27 points buy. What the class needs least gives way first. */
export function fitToPoints(from, sources, lists) {
  const abilities = Object.fromEntries(ABILITIES.map((a) => [a, Math.max(8, Math.min(15, from.abilities[a]))]));
  const cls = lists.classes.find((c) => c.id === String(from.classes?.[0]?.class).toLowerCase());
  const order = cls ? scoreOrder(cls, from.classes[0], lists.homebrew || []) : ABILITIES;
  const cost = () => ABILITIES.reduce((n, a) => n + POINT_BUY_COST[abilities[a]], 0);
  while (cost() > POINT_BUY_BUDGET) {
    // The highest of those that matter less than the first two, and of all of them once those are at 10.
    const some = [...order].reverse().filter((a) => order.indexOf(a) > 1 && abilities[a] > 10);
    const pick = (some.length ? some : [...order].reverse().filter((a) => abilities[a] > 8)).sort((a, b) => abilities[b] - abilities[a])[0];
    abilities[pick] -= 1;
  }
  const hero = { ...from, abilities };
  const [was, now] = [derive(from, sources).abilities, derive(hero, sources).abilities];
  return { hero, changes: ABILITIES.filter((a) => was[a] !== now[a]).map((a) => ({ part: 'scores', text: `${ABILITY_NAMES[a]} ${was[a]} is now ${now[a]}.` })) };
}
