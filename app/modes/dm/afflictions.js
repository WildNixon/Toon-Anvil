/**
 * What clings to a hero, on the DM's screens: "Afflictions" beside every tab
 * of the Screen, what is due under "Waiting for you", and the part of the page
 * Mechanics where they are read and written. What one is: core/afflictions.js.
 *
 * The app says that a save is due and moves nobody by itself. One press says
 * how it went. The step it stands on is then on the hero's sheet, as an effect
 * with its name and words, and the one before it is gone.
 */

import { el, getState, sources, toast } from '../../core/store.js';
import * as sfx from '../../core/sfx.js';
import { changeRecord, dataFile, db } from '../../core/db.js';
import { derive } from '../../core/derive.js';
import { logAfter, query } from '../../core/events.js';
import { newAct, readHeroes } from '../../core/hand.js';
import * as live from '../../core/live.js';
import { campaignHere, dmRules } from '../../core/campaign.js';
import { heroesHere } from '../../core/session.js';
import { settingsOf } from '../../core/tablerules.js';
import * as aff from '../../core/afflictions.js';
import { callButton } from './callit.js';
import * as runner from './runner.js';
import { btn, fine, fold } from './screen-parts.js';

let file = null;
let asked = null;
/** The app's own, read when a rule wants them. Null until they are here, and then `redraw` is called. */
function things(redraw) {
  if (!file && !asked) asked = dataFile(aff.THING_FILE).then((f) => { file = f; redraw(); }, () => {}).finally(() => { asked = null; });
  return file;
}
const last = new Map();         // campaign -> the DM's record as it was read last: it is away for a moment while it is read again
function recordOf(campaign) {
  const now = dmRules(campaign);
  if (now) last.set(campaign.id, now);
  return now || last.get(campaign.id) || null;
}

const clings = (r) => Array.isArray(r.hooks) && r.hooks.includes('dm:cling');
const inPlay = () => (getState().tableRules?.list || []).filter((r) => r.state.on && clings(r));
const remedy = () => settingsOf(getState().tableRules, 'too-much-remedy');
const drains = () => { const r = settingsOf(getState().tableRules, 'slots-drained'); return r?.on ? r : null; };
const heroOf = (id) => (getState().characters || []).find((h) => h.id === id) || null;
const nameOf = (h) => h?.name || 'Unnamed';
const heroes = () => heroesHere(getState().characters || [], runner.state.started ? (runner.state.combatants || []).map((c) => c.characterId).filter(Boolean) : []).heroes;
const dayOf = (campaign) => (Number.isInteger(campaign.day) ? campaign.day : 1);

/* ------------------------------------------------------------------ */
/* the nights                                                          */
/* ------------------------------------------------------------------ */

// The times of every long rest, by hero, out of the Story. Read when something waits for one, and again when a line comes.
let nights = { of: null, by: new Map() };
let hearing = null;
let redrawAll = () => {};

async function readNights(campaign) {
  const lines = (await query({ type: 'rest_long' })).filter((e) => e.characterId && (!e.campaignId || e.campaignId === campaign.id));
  const by = new Map();
  for (const e of lines) by.set(e.characterId, [...(by.get(e.characterId) || []), e.ts]);
  const moved = nights.of !== campaign.id || JSON.stringify([...nights.by]) !== JSON.stringify([...by]);
  nights = { of: campaign.id, by };
  return moved;
}
const byNight = (x) => x.thing.every === 'long' || x.thing.ebb?.at === 'long';
/** Listen for rests, from the first time that something waits for one. */
function hearNights(campaign, all) {
  if (!all.some(byNight)) return;
  const read = () => readNights(campaignHere() || campaign).then((moved) => { if (moved) redrawAll(); }, () => {});
  if (!hearing) hearing = live.subscribe(['events'], () => { const c = campaignHere(); if (c && aff.illOf(recordOf(c)).some(byNight)) read(); });
  if (nights.of !== campaign.id) { nights = { of: campaign.id, by: new Map() }; read(); }
}
const nowFor = (campaign, hero) => ({ day: dayOf(campaign), nights: nights.by.get(hero) || [] });
/** The same with the Story as it is now: what is saved goes by that. */
async function freshFor(campaign, hero) {
  await readNights(campaign);
  return nowFor(campaignHere()?.id === campaign.id ? campaignHere() : campaign, hero);
}

/* ------------------------------------------------------------------ */
/* the presses                                                         */
/* ------------------------------------------------------------------ */

let busy = false;
async function once(redraw, work) {
  if (busy) return;
  busy = true;
  try { await work(); } catch (err) { toast(err.message || String(err), 'bad'); } finally { busy = false; redraw(); }
}

/** Make the sheet say what the record says: the step before goes, and the one now comes. Pressed again it does what is left. */
async function settle(campaign, ill, over = false) {
  const hero = await db.get('characters', ill.hero);
  if (!hero) return;
  const want = over ? { ...ill, step: 0 } : ill;
  const { off = [], lay = null } = aff.owes(want, hero) || {};
  for (const id of off) {
    // eslint-disable-next-line no-await-in-loop
    await runner.endOwn(hero.id, id);
  }
  if (lay) await runner.layOwn({ hero: hero.id }, { act: ill.act, ...lay });
  if (lay && ill.thing.time) await aff.wasLaid(campaign, ill);
}

const SAID = { made: 'holds out', failed: 'gets worse', ebb: 'gets better', better: 'gets better', worse: 'gets worse' };
/** The room hears the DM's computer, so a step that only the DM knows makes no sound. */
const loud = (step, id) => { if (step && !step.quiet) sfx.play(id); };
const move = (campaign, ill, what, redraw) => once(redraw, async () => {
  const who = nameOf(heroOf(ill.hero));
  const rules = ill.thing.rule === 'too-much-remedy' ? remedy() : null;
  const got = await aff.moveThing(campaign, ill, what, await freshFor(campaign, ill.hero), rules ? { free: rules.doses } : {});
  if (got.late) { toast('Another screen of yours was first.', 'warn'); return; }
  const { was, now } = got;
  if (!now) { await settle(campaign, was, true); loud(aff.stepOf(was), 'mends'); toast(`${who}: ${was.thing.name} is over.`, 'ok'); return; }
  if (what === 'right') await settle(campaign, now);
  else if (now.step !== was.step) { await settle(campaign, now); if (now.step > was.step) loud(aff.stepOf(now), 'worsens'); else loud(aff.stepOf(was), 'mends'); toast(`${who} ${now.step > was.step ? SAID.worse : SAID.better}: ${aff.stepOf(now)?.says || ''}`, 'ok'); }
});

const mostOf = (hero) => derive({ ...hero, effects: (hero.effects || []).filter((e) => !e?.rules?.some?.((r) => r.type === 'hp_less')) }, sources()).hp.max;

const draft = { hero: '', thing: '', ability: 'str', number: '10' };
const give = (campaign, thing, hero, redraw) => once(redraw, async () => {
  const number = Number(draft.number);
  if (thing.asks === 'number' && !(Number.isInteger(number) && number >= 1 && number <= 999)) { toast('How many? A number from 1 to 999.', 'warn'); return; }
  const made = await aff.giveThing(campaign, aff.madeFor(thing, { ability: draft.ability, number, most: mostOf(hero) }), hero, await freshFor(campaign, hero.id));
  if (!made) { toast(`${nameOf(hero)} has it already.`, 'warn'); return; }
  await settle(campaign, made);
});

/** For the world that moves (news.js): what a region's sickness can be, the app's and the DM's own. Empty while the rule is off or the file is on its way. */
export function sicknesses(campaign, redraw) {
  if (!inPlay().some((r) => r.id === 'diseases')) return [];
  return aff.thingsOf(things(redraw), recordOf(campaign), 'diseases');
}
export const hasIt = (campaign, thing, hero) => aff.illOf(recordOf(campaign)).some((x) => x.hero === hero && x.thing.name === thing.name);
/** Somebody caught it. It stands under "Afflictions" from now on. False: they have it already. */
export async function catches(campaign, thing, hero) {
  const made = await aff.giveThing(campaign, aff.madeFor(thing, { most: mostOf(hero) }), hero, await freshFor(campaign, hero.id));
  if (made) await settle(campaign, made);
  return Boolean(made);
}

const drain = (campaign, rule, hero, redraw) => once(redraw, async () => {
  let what = null;
  await changeRecord('characters', hero, (h) => { const out = aff.drainedOf(h, derive(h, sources()), { which: rule.which, die: rule.die }); what = out?.what || null; return out ? out.hero : h; });
  if (!what) { toast(`${nameOf(hero)} has nothing left to take.`, 'warn'); return; }
  await readHeroes();
  await logAfter('resource_spent', { resource: what, amount: 1 }, { campaignId: campaign.id, characterId: hero.id });
  toast(`${nameOf(hero)} lost one ${what}.`, 'ok');
});

/** The one hit with a coated weapon: what it does to whoever was hit, and the coating is gone. */
const hits = new Map();         // ill -> the row that was picked, and the act of the gift
const landed = (campaign, ill, redraw) => once(redraw, async () => {
  const { to, act } = hits.get(ill.id);
  const { name, rules, time, says } = ill.thing.hit;
  const c = (runner.state.combatants || []).find((x) => x.id === to);
  if (!c) throw new Error('Nobody by that name is in the fight.');
  await runner.layOwn(runner.isLinked(c) ? { hero: c.characterId } : { row: c.id }, { act, own: { name, says: says.slice(0, 300), rules, harm: true }, time });
  hits.delete(ill.id);
  const got = await aff.moveThing(campaign, ill, 'over', await freshFor(campaign, ill.hero));
  if (!got.late) await settle(campaign, got.was, true);
  toast(`${c.name} has it: ${name}`, 'ok');
});

/* ------------------------------------------------------------------ */
/* one line                                                            */
/* ------------------------------------------------------------------ */

const many = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;
const WHY = { day: (n) => (n === 1 ? 'A new day.' : `${n} new days: one save for each.`), long: (n) => (n === 1 ? 'After a long rest.' : `After ${n} long rests: one save for each.`), press: () => '' };

function line(campaign, ill, redraw) {
  const hero = heroOf(ill.hero);
  const who = nameOf(hero);
  const { thing } = ill;
  const step = aff.stepOf(ill);
  const due = aff.dueOf(ill, nowFor(campaign, ill.hero));
  const press = (what, words, more = {}) => btn(words, () => move(campaign, ill, what, redraw), { keep: `ill:${ill.id}:${what}`, name: `${words}: ${who}, ${thing.name}`, ...more });
  const gone = aff.ranOut(ill, hero);
  const dc = thing.rule === 'too-much-remedy' ? remedy()?.dc ?? thing.save?.dc : thing.save?.dc;
  const doses = ill.doses?.day === dayOf(campaign) ? ill.doses.n : 0;
  return el('div', { class: 'ill', role: 'group', 'aria-label': `${who}, ${thing.name}`, 'data-ill': ill.id },
    el('p', {}, el('strong', {}, `${who}: ${thing.name}`), el('span', { class: 'muted fine' }, step ? ` step ${ill.step} of ${aff.topOf(ill)}` : ' nothing yet'),
      step?.quiet ? el('span', { class: 'chip warn' }, 'Only you know') : null),
    step ? el('p', { class: 'ill-says' }, step.says) : null,
    ill.good && thing.passes > 1 ? fine(`${ill.good} of ${thing.passes} good saves in a row.`) : null,
    doses ? fine(`${many(doses, 'time')} today.`) : null,
    due?.does === 'save' ? el('div', { class: 'ill-due' }, el('p', {}, `${WHY[due.at](due.n)} ${aff.abilityName(thing.save.ability)} save, DC ${dc}.`),
      el('div', { class: 'btnrow' }, callButton({ save: thing.save.ability }, dc), press('made', 'Made it'), press('failed', 'Failed it'))) : null,
    due?.does === 'ebb' ? el('div', { class: 'btnrow ill-due' }, press('ebb', thing.ebb.by * due.n >= ill.step ? 'They slept: it is over' : 'They slept: it gets better')) : null,
    gone ? el('div', { class: 'btnrow' }, fine('It has run out.'), press('over', 'Put it away')) : null,
    !gone && hero && aff.owes(ill, hero) ? el('div', { class: 'btnrow' }, fine('Their sheet does not show it as it is now.'),
      press('right', 'Put it right')) : null,
    !gone && thing.hit ? hitRow(campaign, ill, redraw) : null,
    gone ? null : el('div', { class: 'btnrow' },
      thing.press && !(due?.does === 'save') ? press('press', thing.press) : null,
      step && ill.step < aff.topOf(ill) ? press('worse', 'Worse') : null,
      step && ill.step > 1 ? press('better', 'Better') : null,
      press('over', 'It is over')),
    thing.cure ? el('p', { class: 'fine muted' }, thing.cure) : null);
}

function hitRow(campaign, ill, redraw) {
  const rows = runner.state.started ? (runner.state.combatants || []).filter((c) => c.characterId !== ill.hero) : [];
  const at = hits.get(ill.id) || { to: '', act: newAct() };
  hits.set(ill.id, at);
  if (!rows.some((c) => c.id === at.to)) at.to = '';
  return el('div', {}, fine(ill.thing.hit.says), !rows.length ? null : el('div', { class: 'btnrow' },
    pickOne('Who was hit?', [['', 'Nobody yet'], ...rows.map((c) => [c.id, c.name])], at.to, (v) => { at.to = v; at.act = newAct(); redraw(); }, `ill:hit:${ill.id}`),
    at.to ? btn('Give it to them', () => landed(campaign, ill, redraw), { keep: `ill:land:${ill.id}` }) : null));
}

const pickOne = (label, options, value, on, keep) => el('label', { class: 'table-who' }, el('span', {}, label),
  el('select', { 'data-keep': keep, onChange: (e) => on(e.target.value) }, options.map(([v, words]) => el('option', { value: v, selected: v === value || null }, words))));

/** Everybody who has something by a rule that is on, those with something due first. */
function here(campaign, redraw) {
  redrawAll = redraw;
  const on = new Set(inPlay().map((r) => r.id));
  const all = on.size ? aff.illOf(recordOf(campaign)).filter((x) => on.has(x.thing.rule) && heroOf(x.hero)) : [];
  hearNights(campaign, all);
  return { all, due: all.filter((x) => aff.dueOf(x, nowFor(campaign, x.hero))) };
}

/** What is due, for "Waiting for you". */
export function dueLines(redraw) {
  const campaign = campaignHere();
  return campaign ? here(campaign, redraw).due.map((x) => line(campaign, x, redraw)) : [];
}

/** "Afflictions" on the side of the Screen: who has what, and giving somebody one. Null while no such rule is on. */
export function clingFold(campaign, redraw) {
  const rules = campaign ? inPlay() : [];
  if (!rules.length) return null;
  const f = things(redraw);
  const { all, due } = here(campaign, redraw);
  const party = heroes();
  if (!party.some((h) => h.id === draft.hero)) draft.hero = party[0]?.id || '';
  const hero = party.find((h) => h.id === draft.hero);
  const rest = all.filter((x) => !due.includes(x));
  const had = rules.map((r) => [r, f ? aff.thingsOf(f, recordOf(campaign), r.id) : []]).filter(([, t]) => t.length);
  const thing = had.flatMap(([, t]) => t).find((t) => t.id === draft.thing) || null;
  const slots = drains();
  return fold('cling', `Afflictions${all.length ? ` (${all.length})` : ''}`, [
    due.length ? fine(`${many(due.length, 'thing')} due, under "Waiting for you".`) : null,
    ...rest.map((x) => line(campaign, x, redraw)),
    !party.length ? fine('No hero is here.') : !f ? fine('They are on their way.') : el('div', { class: 'ill-give' },
      pickOne('Hero', party.map((h) => [h.id, nameOf(h)]), draft.hero, (v) => { draft.hero = v; redraw(); }, 'ill:hero'),
      had.length ? el('label', { class: 'table-who' }, el('span', {}, 'What'), el('select', { 'data-keep': 'ill:thing', onChange: (e) => { draft.thing = e.target.value; redraw(); } },
        el('option', { value: '' }, 'Choose one'), had.map(([r, t]) => el('optgroup', { label: r.name }, t.map((x) => el('option', { value: x.id, selected: x.id === draft.thing || null }, x.name)))))) : null,
      thing ? fine(thing.says) : null,
      thing?.asks === 'ability' ? pickOne('Which score', ['str', 'dex', 'con', 'int', 'wis', 'cha'].map((a) => [a, aff.abilityName(a)]), draft.ability, (v) => { draft.ability = v; }, 'ill:ability') : null,
      thing?.asks === 'number' ? el('label', { class: 'table-who' }, el('span', {}, 'How many'), el('input', { type: 'text', inputmode: 'numeric', maxlength: '3', value: draft.number, 'data-keep': 'ill:number', onInput: (e) => { draft.number = e.target.value; } })) : null,
      el('div', { class: 'btnrow' },
        thing && hero ? btn(`Give ${nameOf(hero)} "${thing.name}"`, () => give(campaign, thing, hero, redraw), { kind: 'small', keep: 'ill:give' }) : null,
        slots && hero ? btn(`Take a spell slot from ${nameOf(hero)}`, () => drain(campaign, slots, hero, redraw), { keep: 'ill:drain' }) : null)),
  ].filter(Boolean));
}

/* ------------------------------------------------------------------ */
/* on the page Mechanics                                               */
/* ------------------------------------------------------------------ */

let form = null;                // what is typed, until it is kept or dropped
let going = null;               // the one that is asked about before it goes
const NEW = (rule) => ({ rule, name: '', says: '', cure: '', ability: 'con', dc: '12', every: 'day', passes: '2', steps: [{ says: '', does: '', quiet: false }, { says: '', does: '', quiet: false }] });
const EVERY = { day: 'each new day', long: 'after each long rest', press: 'when the DM says so' };

const saveSays = (t) => (!t.save ? 'No save. It stays until it is lifted.' : `${aff.abilityName(t.save.ability)} save, DC ${t.save.dc}, ${EVERY[t.every]}.${t.passes ? ` ${t.passes === 1 ? 'A made save takes' : `${t.passes} made in a row take`} it one step back.` : ''}${t.worse === false ? ' A failed one makes it no worse.' : ' A failed one makes it worse.'}`);

/** What somebody can have by this rule, to read and to write. `page` is what mechanics.js lends. Null for any other rule. */
export function clingPart(page, rule) {
  if (!clings(rule) || rule.id === 'slots-drained') return null;
  const { campaign, dm } = page.desk();
  const f = things(page.redraw);
  if (!f) return page.part('What there is', fine('They are on their way.'));
  const keep = (work, said) => page.act(async () => { await work(); return page.again(); }, said);
  const write = (t, copy) => { form = aff.formOf(t, copy); page.redraw(); };
  // One with a time of its own, a hit or a question is more than the form can say.
  const plain = (t) => !t.asks && !t.hit && !t.time && !t.ebb && !t.press;
  const one = (t) => el('details', { class: 'table-read', 'data-keep': `aff:${t.id}` },
    el('summary', {}, t.name, el('small', {}, ` ${many(t.steps.length, 'step')}${t.own ? ', your own' : ''}`)),
    t.says ? el('p', {}, t.says.replaceAll('{Ability}', 'The score')) : null,
    el('dl', {}, t.steps.flatMap((s, i) => [el('dt', {}, String(i + 1)), el('dd', {}, s.says.replaceAll('{Ability}', 'The score').replaceAll('{N}', 'So many'), s.quiet ? el('small', {}, 'Only you know.') : null)])),
    t.time ? null : fine(saveSays(t)), t.cure ? fine(t.cure) : null,
    !t.own ? (plain(t) ? el('div', { class: 'btnrow' }, page.small('Make one like it', () => write(t, true), { 'aria-label': `Make one like ${t.name}` })) : null)
      : going === t.id ? el('div', { class: 'btnrow' }, el('span', {}, 'Remove it? Who has it keeps it.'),
        page.small('Remove it for good', () => { going = null; return keep(() => aff.dropThing(campaign, t.id), 'It is gone.'); }), page.small('Keep it', () => { going = null; page.redraw(); }))
        : el('div', { class: 'btnrow' }, page.small('Change it', () => write(t, false), { 'aria-label': `Change ${t.name}` }), page.small('Remove it', () => { going = t.id; page.redraw(); }, { 'aria-label': `Remove ${t.name}` })));
  return page.part('What there is', ...aff.thingsOf(f, dm, rule.id).map(one),
    form?.rule === rule.id ? formPart(page, campaign, keep) : page.small('Write one of your own', () => { form = NEW(rule.id); page.redraw(); }));
}

function formPart(page, campaign, keep) {
  const wrong = el('p', { class: 'mech-no', role: 'status' });
  const field = (key, label, long) => el('label', { class: 'form-field' }, el('span', {}, label), el('input', { type: 'text', maxlength: String(long), value: form[key], 'data-keep': `aff:${key}`, onInput: (e) => { form[key] = e.target.value; } }));
  const choose = (key, label, options) => pickOne(label, options, form[key], (v) => { form[key] = v; page.redraw(); }, `aff:${key}`);
  const save = () => {
    const { thing, wrong: why } = aff.thingFrom(form);
    if (why) { wrong.textContent = why; return null; }
    const { id } = form;
    return keep(async () => { await aff.saveThing(campaign, { id, ...thing }); form = null; }, 'It is kept. Give it to somebody from Afflictions on the Screen.');
  };
  return el('div', { class: 'mech-form table-form' },
    field('name', 'Its name. The player reads it', 60), field('says', 'What it is, for you', 300), field('cure', 'What ends it, for you', 300),
    choose('ability', 'The save', [['', 'None'], ...['str', 'dex', 'con', 'int', 'wis', 'cha'].map((a) => [a, aff.abilityName(a)])]),
    form.ability ? [field('dc', 'Its DC', 2), choose('every', 'It is due', Object.entries(EVERY)),
      choose('passes', 'One step back after', [['1', 'One made save'], ['2', 'Two in a row'], ['3', 'Three in a row']])] : null,
    ...form.steps.map((s, i) => el('fieldset', { class: 'ill-step' }, el('legend', {}, `Step ${i + 1}`),
      el('label', { class: 'form-field' }, el('span', {}, i ? 'What the player reads when it is worse' : 'What the player reads at first'),
        el('input', { type: 'text', maxlength: '300', value: s.says, 'data-keep': `aff:says:${i}`, onInput: (e) => { s.says = e.target.value; } })),
      pickOne('It does', [...(s.does === null ? [['same', 'What it did in the one this was made from']] : []), ...aff.DOES.map((d) => [d.id, d.says])], s.does === null ? 'same' : s.does, (v) => { if (v !== 'same') s.does = v; }, `aff:does:${i}`),
      el('label', { class: 'talk-tick' }, el('input', { type: 'checkbox', checked: s.quiet, 'data-keep': `aff:quiet:${i}`, onChange: (e) => { s.quiet = e.target.checked; } }), el('span', {}, 'Only you know')))),
    form.steps.length < aff.STEPS_MOST ? page.small('One more step', () => { form.steps.push({ says: '', does: '', quiet: false }); page.redraw(); }) : null,
    wrong,
    el('div', { class: 'btnrow' }, page.button('Keep it', save, 'small'), page.small('Leave it', () => { form = null; page.redraw(); })));
}
