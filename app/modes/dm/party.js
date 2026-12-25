/**
 * The party, at a glance.
 *
 * The numbers a DM looks up constantly and currently cannot see at all: every
 * character's AC, passive Perception, passive Investigation, passive Insight,
 * saving throws, senses and speeds, side by side.
 *
 * Passive scores are the point. "Do they notice?" is asked several times a
 * session and answering it means opening each player's sheet in turn. One
 * table settles it.
 *
 * Everything comes from derive() - the same engine the player's own sheet and
 * the simulator use - so the DM's copy of a number can never disagree with the
 * player's.
 */

import { el, inWords, keeping, sign, toast } from '../../core/store.js';
import { derive } from '../../core/derive.js';
import { countedWords } from '../../core/items.js';
import { ABILITIES, ABILITY_NAMES, SKILLS, fromCopper, slug, toCopper } from '../../core/rules2024.js';
import { title, toolFacts } from '../../core/feats.js';
import { DC_LADDER, chanceWords, checkChance, groupChance } from '../../core/fight.js';
import { tiltWords } from '../../core/tilts.js';
import { query, subscribe as onLogged } from '../../core/events.js';
import * as live from '../../core/live.js';
import { isVeiled } from '../../core/veil.js';
import { aboutItem } from '../shop/describe.js';
import { smithy } from '../shop/magic.js';
import { colourOf } from '../../core/session.js';
import { classOf, crest } from '../../ui/classes.js';

/**
 * The passive score of a skill, as derive() has it: the +5 of advantage and
 * the -5 of disadvantage are in it. Nothing is worked out a second time here,
 * because two routes to one number is how a DM's copy and a player's copy end
 * up disagreeing.
 */
export const passive = (d, skill) => d.skills?.[skill]?.passive ?? 10;

/** derive() reports senses as an object or not at all; normalise for display. */
function sensesList(d) {
  const s = d.senses;
  if (!s) return [];
  if (Array.isArray(s)) return s.map(String);
  return Object.entries(s)
    .filter(([, v]) => v)
    .map(([k, v]) => (typeof v === 'number' ? `${k} ${v}ft` : String(k)));
}

export function partyRow(character, sources, d = derive(character, sources)) {
  return {
    id: character.id,
    name: character.name || 'Unnamed',
    classes: (character.classes || [])
      .map((c) => `${c.class} ${c.level}`).join(' / ') || 'level 0',
    level: d.level,
    ac: d.ac,
    hp: d.hp,
    initiative: d.initiative,
    speed: d.speeds?.walk ?? 30,
    perception: passive(d, 'perception'),
    investigation: passive(d, 'investigation'),
    insight: passive(d, 'insight'),
    saves: Object.fromEntries(ABILITIES.map((a) => [a, d.saves[a].mod])),
    senses: sensesList(d),
    resistances: d.resistances || [],
    conditions: d.conditions || [],
    exhaustion: d.exhaustion || 0,
  };
}


const part = (hp) => (hp.max ? hp.current / hp.max : 1);

function heroCell(character, r) {
  const seat = colourOf(r.id);
  const look = classOf(character);
  const cell = el('th', {
    scope: 'row', class: 'party-who', dataset: seat ? { colour: seat } : {}, title: r.classes,
  }, el('span', { class: 'hero-tag', 'data-class': look }, look && crest(look, { size: 20 }), r.name));
  if (seat) cell.style.setProperty('--seat', seat);
  return cell;
}

/**
 * The party in one narrow table: who, how hurt, how hard to hit, and what
 * they notice. The rest is under it, for the moment somebody needs it.
 */
export function partyPanel(characters, sources, { packs = false } = {}) {
  const panel = el('div', { class: 'panel rivets party' });
  panel.append(el('span', { class: 'lvl' }, 'The party'));

  if (!characters.length) {
    panel.append(el('div', { class: 'empty' },
      'No characters yet. Anything built in Build shows up here - including '
      + 'the players\' characters if you share a server.'));
    return panel;
  }

  const sheets = characters.map((c) => derive(c, sources));
  const rows = characters.map((c, i) => partyRow(c, sources, sheets[i]));
  const main = el('table', { class: 'party-now' });
  main.append(
    el('caption', { class: 'vh' }, `${rows.length} character${rows.length === 1 ? '' : 's'}`),
    el('tr', {}, el('td', { colspan: '3' }), el('th', { colspan: '3', scope: 'colgroup', class: 'party-passive',
      title: 'What you check without asking anyone to roll' }, 'Passive')),
    el('tr', {}, el('th', { scope: 'col' }, 'Hero'), el('th', { scope: 'col' }, 'HP'), el('th', { scope: 'col' }, 'AC'),
      ...[['Perc', 'Perception'], ['Inv', 'Investigation'], ['Ins', 'Insight']].map(([short, long]) =>
        el('th', { scope: 'col', title: `Passive ${long}` }, el('span', { class: 'vh' }, 'Pass. '), short))),
  );
  rows.forEach((r, i) => {
    const frac = part(r.hp);
    // The same words and the same edges as a row of the fight.
    const state = r.hp.current <= 0 ? 'down' : frac <= 0.5 ? 'bloodied' : frac < 1 ? 'hurt' : 'unhurt';
    const fill = el('span', { class: `hp-fill is-${state}` });
    fill.style.width = `${Math.max(0, Math.min(100, frac * 100))}%`;
    const said = [...r.conditions, r.exhaustion ? `exhaustion ${r.exhaustion}` : null].filter(Boolean);
    const who = heroCell(characters[i], r);
    if (said.length) who.append(el('div', { class: 'party-said' }, said.join(', ')));
    main.append(el('tr', {}, who,
      el('td', { class: 'party-hp' }, el('span', { class: `mono hp-${state}` }, `${r.hp.current}/${r.hp.max}`),
        el('span', { class: 'hp-track is-still', 'aria-hidden': 'true' }, fill)),
      el('td', { class: 'mono' }, String(r.ac)),
      el('td', { class: 'mono is-key' }, String(r.perception)),
      el('td', { class: 'mono' }, String(r.investigation)),
      el('td', { class: 'mono' }, String(r.insight))));
  });
  panel.append(main);
  const party = rows.map((r, i) => ({ id: r.id, name: r.name, d: sheets[i] }));
  if (packs) panel.append(passiveLine(party));

  // Looked up in a different moment ("everyone make a Dex save").
  const saves = el('table', { class: 'party-saves' });
  saves.append(el('tr', {}, el('th', { scope: 'col' }, 'Hero'),
    ...ABILITIES.map((a) => el('th', { scope: 'col', title: ABILITY_NAMES[a] }, ABILITY_NAMES[a].slice(0, 3)))));
  for (const r of rows) {
    saves.append(el('tr', {}, el('th', { scope: 'row' }, r.name),
      ...ABILITIES.map((a) => el('td', { class: 'mono' }, sign(r.saves[a])))));
  }
  panel.append(el('details', { class: 'desk-fold', open: true, 'data-keep': 'party:saves', 'data-opened': 'true' },
    el('summary', {}, 'Saving throws'), saves));
  if (packs) panel.append(checkFold(party, sources?.equipment));

  const about = el('dl', { class: 'party-about' });
  for (const r of rows) {
    about.append(el('dt', {}, r.name), el('dd', {}, [
      r.classes, `initiative ${sign(r.initiative)}`, `speed ${r.speed} ft`, ...r.senses,
      r.resistances.length ? `resists ${r.resistances.join(', ')}` : null,
    ].filter(Boolean).join(' · ')));
  }
  panel.append(el('details', { class: 'desk-fold', 'data-keep': 'party:about', 'data-opened': 'false' },
    el('summary', {}, 'Speed, senses and defences'), about));
  // For the DM's desk. The players' Party screen draws this panel too.
  if (packs) panel.append(packsFold(characters));
  return panel;
}

/**
 * What each hero carries, and what each thing does: the DM is asked "what does
 * my cloak do again?" as often as the player wonders. The books are read once,
 * and the fold draws itself again when they have come.
 */
let books = null;
function packsFold(characters) {
  const fold = el('details', { class: 'desk-fold', 'data-keep': 'party:packs', 'data-opened': 'false' },
    el('summary', {}, 'What they carry'));
  const fill = () => {
    fold.querySelector('.party-packs')?.remove();
    const body = el('div', { class: 'party-packs' });
    for (const c of characters) {
      const pack = (c.inventory || []).filter((i) => i?.name);
      const counts = countedWords(c);
      body.append(el('h4', {}, c.name || 'Unnamed', el('small', {}, ` ${fromCopper(toCopper(c.currency || {}))}`)));
      if (!pack.length) { body.append(el('p', { class: 'muted' }, 'Nothing carried.')); continue; }
      body.append(el('ul', { class: 'party-pack' }, pack.map((it, n) => el('li', {},
        el('strong', {}, it.name), (it.qty || 1) > 1 ? ` ×${it.qty}` : '',
        [it.equipped ? 'in use' : null, it.attuned ? 'attuned' : null, counts[it.id], it.rarity, isVeiled(it) ? 'veiled' : null].filter(Boolean)
          .map((w) => el('small', {}, ` ${w}`)),
        aboutItem(`party-pack:${c.id}:${it.id || n}`, it, books)))));
    }
    fold.append(body);
  };
  fill();
  if (!books) smithy().then((b) => { books = b; if (fold.isConnected) fill(); }, () => {});
  return fold;
}

/** One more passive score, of whatever skill the DM asks about just now. */
const IN_THE_TABLE = ['perception', 'investigation', 'insight'];
let alsoPassive = 'stealth';
function passiveLine(party) {
  const said = el('span', { class: 'grow', 'aria-live': 'polite' });
  const fill = () => { said.textContent = party.map((h) => `${h.name} ${passive(h.d, alsoPassive)}`).join(', '); };
  const pick = el('select', { 'data-keep': 'party:passive', onChange: () => { alsoPassive = pick.value; fill(); } },
    Object.keys(SKILLS).filter((s) => !IN_THE_TABLE.includes(s)).map((s) => el('option', { value: s, selected: s === alsoPassive }, title(s))));
  fill();
  return el('div', { class: 'desk-row' }, el('label', {}, 'Passive: ', pick), said);
}

/* ------------------------------------------------------------------ */
/* a check                                                             */
/* ------------------------------------------------------------------ */

// The check the DM is thinking of. It is in this module and nowhere else: a DC
// that was kept is in no roll, no record and no address, and is gone on reload.
const check = { skill: 'perception', tool: null, ability: '', dc: '15', out: new Set(), open: false, curve: false };
// The check that was asked aloud: { mark, seen, got: Map(hero -> { total, note }) }.
let watch = null;
let asking = false;     // the press is on its way
let atDesk = [];        // the heroes as the desk last drew them
let gear = null;
let shown = null;       // the fold on the screen, and how to bring it up to date
let stops = [];
let charts = null;

const dcNow = () => (/^\s*\d{1,2}\s*$/.test(check.dc) && Number(check.dc) > 0 ? Number(check.dc) : null);
const usualAbility = (ask, equipment) => (ask.tool && toolFacts(ask.tool, equipment)?.ability) || SKILLS[ask.skill] || null;

/** What the DM says aloud: "Thieves' Tools with Sleight of Hand". */
function askWords(ask, equipment) {
  const beside = [ask.tool && ask.skill && title(ask.skill),
    ask.ability && ask.ability !== usualAbility(ask, equipment) && ABILITY_NAMES[ask.ability]].filter(Boolean).join(' and ');
  return `${ask.tool || title(ask.skill)}${beside ? ` with ${beside}` : ''}`;
}

/**
 * One hero at a check { skill, tool, ability }: { own, lacks, names }, or null
 * when no ability is known for it. `own` is what checkChance() and rollOwn()
 * take. Who is not proficient with the tool tries with the same ability and
 * whatever the skill gives, and the tool adds nothing. `names` are the rolls of
 * the sheet that are this check. Which of two abilities is the better one goes
 * by the `dc`, where there is one: a higher bonus reaches what advantage cannot.
 */
export function heroCheck(d, ask, equipment, dc = null) {
  const { skill = null, tool = null, ability = '' } = ask;
  const usual = usualAbility(ask, equipment);
  let own = tool ? d.checkFor({ skill, tool, ability }) : null;
  const lacks = Boolean(tool) && !own;
  own = own || d.checkFor({ skill, ability: ability || usual });
  if (!own) return null;
  const ways = [own];
  // Rage lets five skills be rolled with Strength. They will, when it is better.
  const other = !tool && !ability && d.skills[skill]?.other;
  if (other) {
    ways.push(d.checkFor({ skill, ability: other.ability }));
    const worth = (w) => (dc ? checkChance(w, dc) : w.passive);
    if (worth(ways[1]) > worth(own)) [, own] = ways;
  }
  return { own, lacks, names: ways.map((w) => ({ kind: w.tool ? 'tool' : w.skill ? 'skill' : 'check', label: w.label })) };
}

/**
 * Is this roll the check that was asked? 'roll' for the roll itself, the words
 * after it for a die added to one ("Stealth, with Bardic Inspiration"), else null.
 */
export function isCheck(payload, names) {
  const said = String(payload?.label || '').toLowerCase();
  for (const { kind, label } of names) {
    const want = label.toLowerCase();
    if (said === want && payload.kind === kind) return 'roll';
    if (said.startsWith(`${want}, `) && [kind, 'effect'].includes(payload.kind)) return String(payload.label).slice(want.length + 2);
  }
  return null;
}

/**
 * Take in the rolls of the log, oldest first. `namesOf(hero id)` is what that
 * hero's check is called. The order of the log says what came after the press,
 * not the clocks, because every phone has its own. True when a total changed.
 */
export function takeCheckRolls(w, events, namesOf) {
  let changed = false;
  // Not found: so much was rolled since that it is further back than was read.
  for (const ev of events.slice(events.findIndex((e) => e.id === w.mark) + 1)) {
    if (w.seen.has(ev.id)) continue;
    w.seen.add(ev.id);
    const total = ev.payload?.total;
    const how = Number.isFinite(total) && isCheck(ev.payload, namesOf(ev.characterId) || []);
    const had = w.got.get(ev.characterId);
    // A die added to a roll from before the press belongs to that roll.
    if (!how || (how !== 'roll' && !had)) continue;
    w.got.set(ev.characterId, { total, note: [had && 'rolled again', how !== 'roll' && how].filter(Boolean).join(', ') });
    changed = true;
  }
  return changed;
}

const inIt = () => atDesk.filter((h) => !check.out.has(h.id));
const checkNames = (id) => { const h = atDesk.find((x) => x.id === id); return h && heroCheck(h.d, check, gear)?.names; };

async function hear() {
  const mine = watch;
  if (!mine) return;
  const events = await query({ type: 'roll', limit: 200 }).catch(() => null);
  // Not read: the next roll reads it as well.
  if (events && watch === mine && takeCheckRolls(mine, events, checkNames)) shown?.fresh();
}

async function startWatch() {
  if (asking || watch) return;
  asking = true;
  try {
    const [last] = (await query({ type: 'roll', limit: 1 })).slice(-1);
    watch = { mark: last?.id ?? null, seen: new Set(), got: new Map() };
    // The players' rolls, and those made in this very window.
    stops = [live.subscribe(['events'], hear), onLogged((ev) => { if (ev.type === 'roll') hear(); })];
  } catch (err) { toast(`Not watching yet. ${err.message}`, 'bad'); }
  asking = false;
  shown?.paint();
}

function stopWatch() {
  stops.forEach((stop) => stop());
  stops = [];
  watch = null;
  shown?.paint();
}

/** "55% about even": the figure, and what it means. */
const chanceSaid = (p) => { const { figure, words } = chanceWords(p); return [el('strong', { class: 'mono' }, figure), el('small', {}, ` ${words}`)]; };

/** The DC, by typing. In both halves of the fold, because the DM may think again. */
const dcField = (then) => el('label', {}, 'DC', el('input', { type: 'text', inputmode: 'numeric', maxlength: '2', autocomplete: 'off', class: 'is-short',
  value: check.dc, 'aria-label': 'DC of the check', 'data-keep': 'party:check:dc',
  onInput: (e) => { check.dc = e.target.value; e.target.defaultValue = check.dc; then(); } }));

/** The words under a name: what is in the number, and what is not. */
const besideName = ({ own, lacks }) => [lacks && 'not proficient with the tool, so no bonus from it', ...tiltWords(own.tilt),
  ...own.dice.map((x) => `${x.less ? '-' : '+'}${x.dice} ${x.from}`), own.floor && `${own.floor.from}: at least ${own.floor.at} on the die`,
  own.unsaid && `not counted: ${inWords(own.unsaid)}`,
  own.skill && !check.ability && own.ability !== usualAbility(check, gear) && `with ${ABILITY_NAMES[own.ability]}`].filter(Boolean).join(', ');

/** The part that follows the DC: each hero, the group, and the ladder. */
function oddsPart(setDc) {
  const box = el('div', { class: 'call-picks' });
  const paint = () => {
    const dc = dcNow();
    const here = inIt().map((h) => ({ ...h, at: heroCheck(h.d, check, gear, dc) }));
    const able = here.filter((h) => h.at);
    if (!able.length) {
      box.replaceChildren(el('p', { class: 'fine' }, here.length ? 'Choose an ability: no book says which one this tool uses.' : 'Nobody tries it.'));
      return;
    }
    const table = el('table', { class: 'party-saves' }, el('caption', { class: 'vh' }, `${askWords(check, gear)}${dc ? `, DC ${dc}` : ''}`),
      el('tr', {}, ['Hero', 'Bonus', 'Chance'].map((w) => el('th', { scope: 'col' }, w))),
      able.map((h) => {
        const beside = besideName(h.at);
        return el('tr', { 'data-hero': h.id }, el('th', { scope: 'row' }, h.name, beside ? el('div', { class: 'muted fine' }, beside) : null),
          el('td', { class: 'mono' }, sign(h.at.own.mod)), el('td', {}, dc ? chanceSaid(checkChance(h.at.own, dc)) : 'no DC'));
      }));
    const parts = [table];
    if (!dc) parts.push(el('p', { class: 'fine' }, 'Type a DC from 1 to 99, or choose one below.'));
    else if (able.length > 1) {
      parts.push(el('p', { 'data-group': '' }, `At least half pass (${Math.ceil(able.length / 2)} of ${able.length}): `,
        chanceSaid(groupChance(able.map((h) => checkChance(h.at.own, dc))))));
    }
    parts.push(el('div', { class: 'btnrow call-who', role: 'group', 'aria-label': 'How hard it is' }, DC_LADDER.map((step) => {
      const ps = able.map((h) => checkChance(heroCheck(h.d, check, gear, step.dc).own, step.dc));
      const [best, worst] = [Math.max(...ps), Math.min(...ps)].map((p) => chanceWords(p).figure);
      return el('button', { class: 'act ghost small', type: 'button', 'aria-pressed': String(step.dc === dc), onClick: () => setDc(step.dc) },
        `${step.words}, DC ${step.dc}`, el('small', {}, best === worst ? ` ${best}` : ` best ${best}, worst ${worst}`));
    })));
    box.replaceChildren(...parts);
  };
  paint();
  return { box, paint: () => keeping(box, paint) };
}

/** Every hero's chance at every DC. A sum that is not sure is drawn a hair off the edge. */
const drawnAt = (p) => (p <= 0 ? 0 : p >= 1 ? 100 : Math.max(1, Math.min(99, Math.round(p * 100))));
function curveFold() {
  const fold = el('details', { class: 'desk-fold', open: check.curve, 'data-keep': 'party:check:curve', 'data-opened': String(check.curve) },
    el('summary', {}, 'The curve'));
  const fill = () => {
    fold.querySelector('figure')?.remove();
    const dcs = Array.from({ length: 26 }, (_, i) => i + 5);
    // Two who have the same chances are one line: the second would hide the first.
    const curves = new Map();
    for (const h of inIt()) {
      if (!heroCheck(h.d, check, gear)) continue;
      const points = dcs.map((dc) => ({ x: dc, y: drawnAt(checkChance(heroCheck(h.d, check, gear, dc).own, dc)) }));
      const key = points.map((p) => p.y).join();
      curves.set(key, { points, who: [...(curves.get(key)?.who || []), h] });
    }
    fold.append(charts.lines({ id: 'party-check-curve', title: `${askWords(check, gear)}: the chance at each DC`,
      xLabel: 'DC', unit: '%', yMin: 0, yMax: 100, empty: 'Nobody tries it.',
      series: [...curves.values()].map(({ who, points }) => ({ label: inWords(who.map((h) => h.name)), colour: colourOf(who[0].id), points })) }));
  };
  if (check.curve && charts) fill();
  fold.addEventListener('toggle', () => {
    check.curve = fold.open;
    if (!fold.open || fold.querySelector('figure')) return;
    // Read for the first who opens it: a player's Party screen draws none.
    import('../../ui/charts/index.js').then((m) => { charts = m; if (fold.isConnected && !fold.querySelector('figure')) fill(); },
      () => toast('The chart did not load. Close the fold and open it again.', 'bad'));
  });
  return fold;
}

/** Before it is asked: which check, how hard, and who tries. */
function weighPart(paint) {
  const tools = [...new Map(atDesk.flatMap((h) => h.d.tools || []).map((t) => [slug(t.name), t.name])).values()].sort();
  // The last hero with it may have left. Skills are always there.
  if (check.tool && !tools.some((t) => slug(t) === slug(check.tool))) Object.assign(check, { tool: null, skill: check.skill || 'perception', ability: '' });
  const option = (value, words, on) => el('option', { value, selected: on }, words);
  const what = el('select', { 'data-keep': 'party:check:what', onChange: () => {
    const [kind, name] = [what.value.slice(0, 1), what.value.slice(2)];
    Object.assign(check, { skill: kind === 's' ? name : null, tool: kind === 't' ? name : null, ability: '' });
    paint();
  } }, el('optgroup', { label: 'Skills' }, Object.keys(SKILLS).map((s) => option(`s:${s}`, title(s), !check.tool && check.skill === s))),
  tools.length ? el('optgroup', { label: 'Tools somebody is proficient with' }, tools.map((t) => option(`t:${t}`, t, check.tool === t))) : null);
  const withSkill = check.tool ? el('select', { 'data-keep': 'party:check:skill', onChange: () => { check.skill = withSkill.value || null; paint(); } },
    option('', 'No skill', !check.skill), Object.keys(SKILLS).map((s) => option(s, title(s), check.skill === s))) : null;
  const usual = usualAbility(check, gear);
  const ability = el('select', { 'data-keep': 'party:check:ability', onChange: () => { check.ability = ability.value; paint(); } },
    option('', usual ? `${ABILITY_NAMES[usual]}, as usual` : 'Choose one', !check.ability),
    ABILITIES.filter((a) => a !== usual).map((a) => option(a, ABILITY_NAMES[a], check.ability === a)));

  const odds = oddsPart((dc) => {
    check.dc = String(dc);
    const field = typed.querySelector('input');
    field.value = check.dc;
    field.defaultValue = check.dc;
    odds.paint();
  });
  const typed = dcField(() => odds.paint());
  const who = atDesk.length < 2 ? null : el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Who tries' }, atDesk.map((h) => {
    const on = !check.out.has(h.id);
    return el('button', { class: 'act ghost small', type: 'button', 'aria-pressed': String(on), 'aria-label': `${h.name} tries`, style: 'min-width:44px',
      onClick: () => { if (on) check.out.add(h.id); else check.out.delete(h.id); paint(); } }, h.name);
  }));
  const parts = [el('div', { class: 'call-line' }, el('label', {}, 'Skill or tool', what),
    withSkill && el('label', {}, 'With a skill', withSkill), el('label', {}, 'Ability', ability), typed),
  who && el('p', { class: 'fine' }, 'Who tries'), who, odds.box,
  el('div', { class: 'btnrow call-who' }, el('button', { class: 'act small', type: 'button', disabled: !inIt().length, onClick: startWatch }, 'Watch for it')),
  el('p', { class: 'fine' }, 'Ask for the roll aloud, then watch. Each total is weighed here, and no player is sent the DC.'),
  curveFold()];
  return { parts, fresh: () => {} };
}

/** After it is asked: who rolled what, and whether that is enough. */
function watchPart(paint) {
  const rows = inIt().map((h) => {
    const said = el('span', { class: 'call-said' });
    const line = el('li', { 'data-hero': h.id });
    const field = el('input', { type: 'text', inputmode: 'numeric', maxlength: '3', autocomplete: 'off', class: 'is-short', placeholder: 'Total',
      'aria-label': `Total ${h.name} rolled with real dice`, 'data-keep': `party:check:total:${h.id}`,
      onKeydown: (e) => { if (e.key === 'Enter') { e.preventDefault(); count(); } } });
    const count = () => {
      const n = field.value.trim();
      if (!/^-?\d+$/.test(n)) { toast('Type the total as a number', 'warn'); field.focus(); return; }
      field.value = '';
      watch.got.set(h.id, { total: Number(n), note: 'typed by you' });
      fresh();
    };
    line.append(el('strong', {}, h.name), said, el('span', { class: 'btnrow' }, field,
      el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Count the total typed for ${h.name}`, onClick: () => count() }, 'Count it'),
      el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Take ${h.name} out of the check`,
        onClick: () => { check.out.add(h.id); paint(); } }, 'Take out')));
    return { h, line, said };
  });
  const tally = el('p', { role: 'status', 'data-tally': '' });
  // Words are changed where they stand, so that a roll coming in takes nothing
  // from the field the DM is typing in.
  const fresh = () => {
    const dc = dcNow();
    let [made, missed] = [0, 0];
    for (const { h, line, said } of rows) {
      const got = watch.got.get(h.id);
      const pass = got && dc ? got.total >= dc : null;
      if (pass) made += 1; else if (pass === false) missed += 1;
      line.className = `call-one ${pass ? 'is-made' : pass === false ? 'is-failed' : 'is-waiting'}`;
      said.replaceChildren(...(got ? [el('strong', { class: 'mono' }, String(got.total)), [pass === null ? '' : pass ? ' passed' : ' failed', got.note].filter(Boolean).join(', ')]
        : [`still to roll ${checkNames(h.id)?.[0].label || ''}`]));
    }
    const need = Math.ceil(rows.length / 2);
    const left = rows.length - made - missed;
    tally.textContent = !dc ? 'With no DC only the totals are shown.' : rows.length < 2 ? ''
      : `${made} of ${rows.length} passed. ${made >= need ? 'At least half: the group passes.'
        : made + left < need ? 'Fewer than half: the group fails.' : `At least half is ${need}, and ${left} still to roll.`}`;
  };
  const back = atDesk.filter((h) => check.out.has(h.id));
  const parts = [el('h4', {}, `Watching for ${askWords(check, gear)}`), el('div', { class: 'call-line' }, dcField(() => fresh())),
    rows.length ? el('ul', { class: 'call-list' }, rows.map((r) => r.line)) : el('p', { class: 'fine' }, 'Nobody is left in it.'), tally,
    back.length ? el('div', { class: 'btnrow' }, back.map((h) => el('button', { class: 'act ghost small', type: 'button',
      onClick: () => { check.out.delete(h.id); paint(); } }, `Put ${h.name} back`))) : null,
    el('div', { class: 'btnrow' }, el('button', { class: 'act small', type: 'button', onClick: stopWatch }, 'Stop watching'))];
  fresh();
  return { parts, fresh };
}

/**
 * A check, weighed before it is asked and scored after. The fold draws itself
 * again, and the Stage around it stays as it is.
 */
function checkFold(party, equipment) {
  atDesk = party;
  gear = equipment;
  const fold = el('details', { class: 'desk-fold', open: check.open, 'data-keep': 'party:check', 'data-opened': String(check.open) });
  fold.addEventListener('toggle', () => { check.open = fold.open; });
  const mine = { fresh: () => {}, paint: () => {
    const inside = fold.contains(document.activeElement);
    keeping(fold, draw);
    // The button that was pressed may be gone with its half of the fold.
    if (inside && !fold.contains(document.activeElement)) fold.querySelector('summary').focus({ preventScroll: true });
  } };
  const draw = () => {
    const { parts, fresh } = (watch ? watchPart : weighPart)(mine.paint);
    mine.fresh = fresh;
    fold.replaceChildren(el('summary', {}, watch ? `A check: watching for ${askWords(check, gear)}` : 'A check'),
      el('div', { class: watch ? 'call' : '' }, parts));
  };
  draw();
  shown = mine;
  return fold;
}
