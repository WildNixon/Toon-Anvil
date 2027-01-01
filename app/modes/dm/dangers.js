/**
 * What a place does to somebody, and what it offers: "Dangers and moves" beside
 * every tab of the Screen, and the part of the page Mechanics where they are
 * read and written. What one is: core/dangers.js.
 *
 * "It happens" rolls the dice once and lands nothing. What came stands there
 * with everybody who is in it, and a press on each says how it went for them.
 * All of it is on this screen alone: a player learns of a trap from the DM, or
 * from their own sheet when it is on it.
 */

import { el, getState, sources, toast } from '../../core/store.js';
import * as sfx from '../../core/sfx.js';
import { dataFile } from '../../core/db.js';
import { askWords } from '../../core/checks.js';
import { derive } from '../../core/derive.js';
import { newAct } from '../../core/hand.js';
import { cryptoRng } from '../../core/rng.js';
import { DAMAGE_TYPES } from '../../core/engine.js';
import { dmRules } from '../../core/campaign.js';
import { settingsOf } from '../../core/tablerules.js';
import { ABILITY_NAMES } from '../../core/fight.js';
import * as D from '../../core/dangers.js';
import { callButton } from './callit.js';
import { askSave } from './fightdesk.js';
import { people } from './ruletables.js';
import * as runner from './runner.js';
import { btn, fine, fold } from './screen-parts.js';

let file = null;
let asked = null;
/** The app's own, read when a rule wants them. Null until they are here, and then `redraw` is called. */
function dangers(redraw) {
  if (!file && !asked) asked = dataFile(D.DANGER_FILE).then((f) => { file = f; redraw(); }, () => {}).finally(() => { asked = null; });
  return file;
}
const last = new Map();         // campaign -> the DM's record as it was read last: it is away for a moment while it is read again
function recordOf(campaign) {
  const now = dmRules(campaign);
  if (now) last.set(campaign.id, now);
  return now || last.get(campaign.id) || null;
}

const has = (r) => Array.isArray(r.hooks) && r.hooks.includes('dm:danger');
const inPlay = () => (getState().tableRules?.list || []).filter((r) => r.state.on && has(r));
const toOf = (value) => { const [kind, ...id] = value.split(':'); return { [kind]: id.join(':') }; };
const rowOf = (value) => { const to = toOf(value); return runner.state.started ? (runner.state.combatants || []).find((c) => (to.hero ? c.characterId === to.hero : c.id === to.row)) || null : null; };
const sheetOf = (value) => { const hero = (getState().characters || []).find((h) => h.id === toOf(value).hero); return hero ? derive(hero, sources()) : null; };
const mostDice = () => settingsOf(getState().tableRules, 'falling')?.most ?? 20;

/* ------------------------------------------------------------------ */
/* what came                                                           */
/* ------------------------------------------------------------------ */

// What is chosen, and what happened until it is put away. A reload forgets it.
const now = { id: '', tier: 0, hour: 1, feet: '20', who: new Set(), material: 'wood', size: 'medium', weak: false, thing: '' };
let came = [];
const KEPT = 6;
let broken = [];                // things that are hit: { id, name, ac, hp, most, least, blow, type }
const breathless = new Map();   // hero -> so many levels from having no air
let tiring = Promise.resolve(); // the Exhaustion that is on its way to a sheet
const used = new Set();         // the moves of a place that worked in this fight already

function happen(campaign, danger, redraw) {
  const each = people().filter((p) => now.who.has(p.value)).map((p) => ({ ...p, act: newAct(), did: {}, said: null }));
  if (!each.length) { toast('Tick who is in it first.', 'warn'); return; }
  const feet = Number(now.feet);
  if (danger.feet && !(Number.isInteger(feet) && feet >= 10 && feet <= 10000)) { toast('How far, in feet? From 10 on.', 'warn'); return; }
  const got = D.happens(danger, { feet, most: mostDice(), rng: cryptoRng('danger') });
  came = [{ id: newAct(), campaign: campaign.id, danger, ...got, each }, ...came].slice(0, KEPT);
  sfx.play('dice');
  redraw();
}

const sum = (parts) => parts.reduce((n, p) => n + p.amount, 0);
const partsSay = (parts) => parts.map((p) => `${p.amount} ${p.type}`).join(' + ');

/** Land it on one of them. `half`: they made the save. What is done already is not done again when a part of it failed. */
async function land(x, p, half, redraw) {
  if (p.said) return;
  p.said = 'On its way';
  redraw();
  const { danger } = x;
  const to = toOf(p.value);
  const parts = half ? D.halfOf(x.parts) : x.parts;
  try {
    if (sum(parts) && p.did.hurt === undefined) p.did.hurt = await runner.hurt(to, parts);
    // Who takes nothing from a fall lands on their feet.
    const spared = danger.feet && !p.did.hurt;
    if (x.lay && !half && !spared && !p.did.lay) {
      await runner.layOwn(to, { act: p.act, own: { name: x.lay.name, says: x.lay.says || '', rules: x.lay.rules || [], ...(x.lay.harm ? { harm: true } : {}) }, time: x.lay.time });
      p.did.lay = true;
    }
    if (danger.tired && !half && to.hero && !p.did.tired) {
      const work = runner.tireHero(to.hero, danger.tired).then((now_) => {
        if (danger.eases) breathless.set(to.hero, (breathless.get(to.hero) || 0) + danger.tired);
        return now_;
      });
      tiring = Promise.allSettled([tiring, work]);
      p.did.tired = await work || true;
    }
    const said = [p.did.hurt !== undefined ? `${p.did.hurt} landed` : '', p.did.lay ? x.lay.name : '', p.did.tired ? `Exhaustion ${p.did.tired}` : ''].filter(Boolean);
    p.said = said.join(', ') || 'Nothing happens to them';
  } catch (err) { p.said = null; toast(err.message || String(err), 'bad'); }
  redraw();
}

/** They breathe again: what the want of air gave them goes, and no more. */
async function breathe(id, redraw) {
  await tiring;      // or a level that is being written now would stay
  const n = breathless.get(id);
  if (!n) return;
  breathless.delete(id);
  redraw();
  try { await runner.tireHero(id, -n); } catch (err) { breathless.set(id, n); toast(err.message || String(err), 'bad'); }
  redraw();
}

function cameCard(x, redraw) {
  const { danger } = x;
  const does = [x.parts.length ? partsSay(x.parts) : '', x.lay ? x.lay.name : '', danger.tired ? `${danger.tired} Exhaustion` : ''].filter(Boolean).join(', ');
  return el('div', { class: 'table-came danger-came', role: 'group', 'aria-label': `${danger.name}: what came`, 'data-press': `danger|${x.id}` },
    el('p', { role: 'status' }, el('strong', {}, danger.name), x.hit ? ` ${x.hit.total} to hit${x.hit.nat === 20 ? ', a natural 20' : x.hit.nat === 1 ? ', a natural 1' : ''}` : '', does ? `: ${does}` : ''),
    danger.save ? el('div', { class: 'btnrow' }, callButton({ save: danger.save.ability }, danger.save.dc)) : null,
    el('ul', { class: 'danger-each' }, x.each.map((p) => el('li', {}, el('span', {}, el('strong', {}, p.name), acSays(x, p)),
      p.said ? el('span', { class: 'muted fine' }, p.said) : el('span', { class: 'btnrow' }, pressesFor(x, p, redraw))))),
    el('div', { class: 'btnrow' }, btn('Put it away', () => { came = came.filter((c) => c !== x); redraw(); }, { name: `Put away ${danger.name}`, keep: `danger:away:${x.id}` })));
}
const acOf = (p) => { const c = rowOf(p.value); return c ? runner.nowOf(c).ac : sheetOf(p.value)?.ac ?? null; };
const acSays = (x, p) => { if (!x.hit) return ''; const ac = acOf(p); return ac === null ? '' : `, AC ${ac}: ${D.strikes(x.hit, ac) ? 'hit' : 'missed'}`; };

function pressesFor(x, p, redraw) {
  const { danger } = x;
  const go = (words, half, kind) => btn(words, () => land(x, p, half, redraw), { kind, name: `${words}: ${p.name}`, keep: `danger:${half ? 'made' : 'failed'}:${x.id}:${p.value}` });
  const nothing = (words) => btn(words, () => { p.said = words; redraw(); }, { name: `${words}: ${p.name}`, keep: `danger:no:${x.id}:${p.value}` });
  // Exhaustion is on a hero's sheet, and a foe has none.
  if (danger.tired && !x.parts.length && !x.lay && !toOf(p.value).hero) return fine('Exhaustion is counted on heroes only.');
  if (danger.save || danger.failed) return [go(danger.failed || 'Failed it', false, 'small'), danger.half ? go(danger.made || 'Made it', true, 'ghost small') : nothing('Made it')];
  const missed = x.hit && !D.strikes(x.hit, acOf(p) ?? 0);
  return [go(x.parts.length ? `${sum(x.parts)} to ${p.name}` : `Give it to ${p.name}`, false, missed ? 'ghost small' : 'small'), nothing('Not them')];
}

/* ------------------------------------------------------------------ */
/* something to break                                                  */
/* ------------------------------------------------------------------ */

function thingLine(t, redraw) {
  const hit = () => {
    const n = Number(t.blow);
    if (!(Number.isInteger(n) && n >= 1 && n <= 9999)) { toast('How much damage? A number from 1.', 'warn'); return; }
    const was = t.hp;
    t.hp = D.thingAfter(t, n, t.type);
    t.blow = '';
    if (t.hp === was) toast('It does nothing to it.', 'info');
    redraw();
  };
  return el('div', { class: 'table-came', role: 'group', 'aria-label': t.name, 'data-press': `thing|${t.id}` },
    el('p', { role: 'status' }, el('strong', {}, t.name), t.hp ? `: AC ${t.ac}, ${t.hp} of ${t.most} hit points` : ': broken'),
    t.hp ? el('div', { class: 'btnrow' },
      el('label', { class: 'table-who' }, el('span', {}, 'Damage'), el('input', { type: 'text', inputmode: 'numeric', maxlength: '4', value: t.blow, 'data-keep': `thing:blow:${t.id}`, onInput: (e) => { t.blow = e.target.value; } })),
      pick('Kind', ['', ...DAMAGE_TYPES].map((d) => [d, d || 'any']), t.type, (v) => { t.type = v; }, `thing:type:${t.id}`),
      btn('It takes it', hit, { kind: 'small', keep: `thing:hit:${t.id}` })) : null,
    el('div', { class: 'btnrow' },
      t.hp ? btn('Put it in the fight', () => { runner.addCustom({ name: t.name, ac: t.ac, hp: t.hp, immunities: ['poison', 'psychic'] }); broken = broken.filter((x) => x !== t); toast(`${t.name} is in the fight.`, 'ok'); redraw(); }, { keep: `thing:fight:${t.id}` }) : null,
      btn('Put it away', () => { broken = broken.filter((x) => x !== t); redraw(); }, { name: `Put away ${t.name}`, keep: `thing:away:${t.id}` })));
}

function thingForm(f, redraw) {
  const made = D.thingOf(f, now);
  return [pick('Made of', f.things.materials.map((m) => [m.id, m.name]), now.material, (v) => { now.material = v; redraw(); }, 'danger:material'),
    pick('How big', f.things.sizes.map((s) => [s.id, s.name]), now.size, (v) => { now.size = v; redraw(); }, 'danger:size'),
    el('label', { class: 'talk-tick' }, el('input', { type: 'checkbox', checked: now.weak, 'data-keep': 'danger:weak', onChange: (e) => { now.weak = e.target.checked; redraw(); } }), el('span', {}, 'Fragile')),
    typed('What it is', now.thing, (v) => { now.thing = v; }, 'danger:thing', { long: 40, wide: true, hint: 'The cellar door' }),
    typed('Blows of less than this do nothing', now.least || '', (v) => { now.least = v; }, 'danger:least', { long: 2 }),
    fine(`AC ${made.ac}, ${made.hp} hit points. Poison and psychic damage do nothing to it. A huge thing is a few large pieces.`),
    el('div', { class: 'btnrow' }, btn('Count what it takes', () => {
      broken = [{ id: newAct(), ...made, most: made.hp, name: now.thing.trim() || made.name, least: Number(now.least) || 0, blow: '', type: '' }, ...broken].slice(0, KEPT);
      now.thing = '';
      redraw();
    }, { kind: 'small', keep: 'danger:count' }))];
}

/* ------------------------------------------------------------------ */
/* beside every tab                                                    */
/* ------------------------------------------------------------------ */

const pick = (label, options, value, on, keep) => el('label', { class: 'table-who' }, el('span', {}, label),
  el('select', { 'data-keep': keep, onChange: (e) => on(e.target.value) }, options.map(([v, words]) => el('option', { value: v, selected: v === String(value) || null }, words))));
const typed = (label, value, on, keep, { long = 5, wide = false, hint = null } = {}) => el('label', { class: 'table-who' }, el('span', {}, label),
  el('input', { type: 'text', inputmode: wide ? null : 'numeric', class: wide ? 'is-wide' : null, maxlength: String(long), value, placeholder: hint, 'data-keep': keep, onInput: (e) => on(e.target.value) }));

/** What it does, in one line for the DM. */
function doesSay(d) {
  const dice = d.feet ? `1d6 for each 10 feet, ${mostDice()}d6 at most` : D.hurtSays(d.hurt);
  const rest = [d.lay ? d.lay.says : '', d.tired ? `${d.tired === 1 ? 'One level' : `${d.tired} levels`} of Exhaustion.` : ''].filter(Boolean).join(' ');
  return [d.save ? `${ABILITY_NAMES[d.save.ability]} save, DC ${d.save.dc}.` : '', d.hit !== undefined ? `+${d.hit} to hit.` : '',
    dice ? `${dice[0].toUpperCase()}${dice.slice(1)}${d.half ? ', and half when it is made' : ''}.` : '', rest].filter(Boolean).join(' ');
}

const usedKey = (d, i) => `${runner.state.fightId}|${d.id}|${i}`;
function callRow(d, redraw) {
  if (!d.calls?.length) return null;
  return el('ul', { class: 'danger-calls' }, d.calls.map((c, i) => {
    const gone = c.once && runner.state.started && used.has(usedKey(d, i));
    return el('li', {}, el('span', {}, c.says, c.once ? el('small', { class: 'muted' }, gone ? ' (used in this fight)' : ' (once a fight)') : null),
      gone ? btn('It can be used again', () => { used.delete(usedKey(d, i)); redraw(); }, { name: `It can be used again: ${c.says}`, keep: `danger:again:${d.id}:${i}` })
        : callButton(c.ask, c.dc, { then: () => { if (c.once && runner.state.started) { used.add(usedKey(d, i)); redraw(); } } }));
  }));
}

/** The save as a form of the fight, filled in: the foes' saves are rolled there, and the phones are asked. */
function askInFight(d, redraw) {
  const rng = cryptoRng('danger');
  const got = D.happens(d, { rng });
  const names = (d.lay?.rules || []).filter((r) => r.type === 'condition').map((r) => r.condition);
  const { turn, minutes } = got.lay?.time || {};
  askSave({ ability: d.save.ability, dc: String(d.save.dc), half: Boolean(d.half), label: d.name, parts: got.parts.length ? got.parts.map((p) => ({ damage: String(p.amount), type: p.type })) : null,
    targets: new Set(people().filter((p) => now.who.has(p.value)).map((p) => rowOf(p.value)?.id).filter(Boolean)),
    ...(names.length ? { puts: names, ends: turn ? 'end|self|1' : minutes === 1 ? 'end|self|10' : '', repeats: Boolean(d.repeats) } : {}) }, redraw);
}
/** Does the form of the fight say all of it? It knows damage and conditions. */
const fitsForm = (d) => d.save && !d.tired && !d.feet && (d.lay?.rules || []).every((r) => r.type === 'condition');

/** "Dangers and moves" on the side of the Screen. Null while no such rule is on. */
export function dangerFold(campaign, redraw) {
  const rules = campaign ? inPlay() : [];
  if (!rules.length) return null;
  const f = dangers(redraw);
  const dm = recordOf(campaign);
  const groups = f ? rules.map((r) => [r, D.dangersOf(f, dm, r.id)]).filter(([, all]) => all.length) : [];
  const chosen = groups.flatMap(([, all]) => all).find((d) => d.id === now.id) || null;
  const d = chosen && D.hardAs(chosen, now);
  const all = people();
  for (const v of now.who) if (!all.some((p) => p.value === v)) now.who.delete(v);
  const mine = came.filter((x) => x.campaign === campaign.id);
  const does = d && (d.hurt || d.lay || d.tired);
  const fight = runner.state.started;
  const gasping = [...breathless].filter(([, n]) => n > 0).map(([id, n]) => [id, n, (getState().characters || []).find((h) => h.id === id)?.name]).filter(([, , name]) => name);
  return fold('danger', `Dangers and moves${mine.length ? ` (${mine.length})` : ''}`, [
    ...mine.map((x) => cameCard(x, redraw)),
    ...broken.map((t) => thingLine(t, redraw)),
    ...gasping.map(([id, n, name]) => el('div', { class: 'btnrow' }, fine(`${name} has ${n} Exhaustion from having no air.`), btn(`${name} breathes again`, () => breathe(id, redraw), { kind: 'small', keep: `danger:air:${id}` }))),
    !f ? fine('They are on their way.') : el('div', { class: 'ill-give danger-pick' },
      el('label', { class: 'table-who' }, el('span', {}, 'What'), el('select', { 'data-keep': 'danger:what', onChange: (e) => { now.id = e.target.value; now.tier = 0; now.hour = 1; redraw(); } },
        el('option', { value: '' }, 'Choose one'), groups.map(([r, some]) => el('optgroup', { label: r.name }, some.map((x) => el('option', { value: x.id, selected: x.id === now.id || null }, x.name)))))),
      d ? [fine(d.says), does ? el('p', { class: 'danger-does' }, doesSay(d)) : null,
        d.lay && rules.find((r) => r.id === d.rule)?.secret ? fine('This rule is a secret. What it leaves on a hero stands on their sheet all the same, by its name.') : null,
        d.tiers ? pick('How hard', d.tiers.map((t, i) => [String(i), t.name]), now.tier, (v) => { now.tier = Number(v); redraw(); }, 'danger:tier') : null,
        d.climbs ? pick('Which hour', [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12].map((n) => [String(n), String(n)]), now.hour, (v) => { now.hour = Number(v); redraw(); }, 'danger:hour') : null,
        callRow(d, redraw),
        ...(d.thing ? thingForm(f, redraw) : []),
        d.feet ? typed('How far, in feet', now.feet, (v) => { now.feet = v; }, 'danger:feet') : null,
        d.breath ? el('ul', { class: 'danger-calls' }, all.map((p) => [p, sheetOf(p.value)]).filter(([, s]) => s).map(([p, s]) => el('li', {}, `${p.name} holds their breath for ${D.breathSays(s.mods.con)}.`))) : null,
        does ? el('div', { class: 'danger-who', role: 'group', 'aria-label': 'Who is in it' }, all.length ? all.map((p) => el('label', { class: 'talk-tick' },
          el('input', { type: 'checkbox', checked: now.who.has(p.value), 'data-keep': `danger:who:${p.value}`, onChange: (e) => { if (e.target.checked) now.who.add(p.value); else now.who.delete(p.value); } }), el('span', {}, p.name))) : fine('Nobody is here.')) : null,
        does ? el('div', { class: 'btnrow' }, btn('It happens', () => happen(campaign, d, redraw), { kind: 'small', keep: 'danger:happen' }),
          fight && fitsForm(d) ? btn('Ask for the save in the fight', () => askInFight(d, redraw), { keep: 'danger:ask' }) : null) : null] : null),
  ].filter(Boolean));
}

/* ------------------------------------------------------------------ */
/* on the page Mechanics                                               */
/* ------------------------------------------------------------------ */

let form = null;                // what is typed, until it is kept or dropped
let going = null;               // the one that is asked about before it goes

/** What there is by this rule, to read and to write. `page` is what mechanics.js lends. Null for any other rule. */
export function dangerPart(page, rule) {
  if (!has(rule)) return null;
  const { campaign, dm } = page.desk();
  const f = dangers(page.redraw);
  if (!f) return page.part('What there is', fine('They are on their way.'));
  const keep = (work, said) => page.act(async () => { await work(); return page.again(); }, said);
  const write = (t, copy) => { form = D.formOf(t, copy); page.redraw(); };
  const one = (t) => el('details', { class: 'table-read', 'data-keep': `dgr:${t.id}` },
    el('summary', {}, t.name, t.own ? el('small', {}, ' your own') : null),
    t.says ? el('p', {}, t.says) : null,
    t.thing ? el('dl', {}, f.things.materials.flatMap((m) => [el('dt', {}, `AC ${m.ac}`), el('dd', {}, m.name)])) : null,
    t.tiers ? el('ul', {}, t.tiers.map((x, i) => el('li', {}, `${x.name}: ${doesSay(D.hardAs(t, { tier: i }))}`))) : t.hurt || t.lay || t.tired ? fine(doesSay(t)) : null,
    t.calls ? el('ul', {}, t.calls.map((c) => el('li', {}, `${c.says}: ${askWords(c.ask, sources()?.equipment)}, DC ${c.dc}${c.once ? ', once a fight' : ''}`))) : null,
    !t.own ? (D.plain(t) ? el('div', { class: 'btnrow' }, page.small('Make one like it', () => write(t, true), { 'aria-label': `Make one like ${t.name}` })) : null)
      : going === t.id ? el('div', { class: 'btnrow' }, el('span', {}, 'Remove it?'),
        page.small('Remove it for good', () => { going = null; return keep(() => D.dropDanger(campaign, t.id), 'It is gone.'); }), page.small('Keep it', () => { going = null; page.redraw(); }))
        : el('div', { class: 'btnrow' }, page.small('Change it', () => write(t, false), { 'aria-label': `Change ${t.name}` }), page.small('Remove it', () => { going = t.id; page.redraw(); }, { 'aria-label': `Remove ${t.name}` })));
  return page.part('What there is', ...D.dangersOf(f, dm, rule.id).map(one),
    rule.id === 'objects' ? null : form?.rule === rule.id ? formPart(page, campaign, keep) : page.small('Write one of your own', () => { form = D.newForm(rule.id); page.redraw(); }));
}

function formPart(page, campaign, keep) {
  const wrong = el('p', { class: 'mech-no', role: 'status' });
  const field = (of, key, label, long, at = '') => el('label', { class: 'form-field' }, el('span', {}, label), el('input', { type: 'text', maxlength: String(long), value: of[key], 'data-keep': `dgr:${at}${key}`, onInput: (e) => { of[key] = e.target.value; } }));
  const choose = (key, label, options) => pick(label, options, form[key], (v) => { form[key] = v; page.redraw(); }, `dgr:${key}`);
  const save = () => {
    const { danger, wrong: why } = D.dangerFrom(form);
    if (why) { wrong.textContent = why; return null; }
    const { id } = form;
    return keep(async () => { await D.saveDanger(campaign, { ...(id ? { id } : {}), ...danger }); form = null; }, 'It is kept. You find it under Dangers and moves on the Screen.');
  };
  return el('div', { class: 'mech-form table-form' },
    field(form, 'name', 'Its name', 60), field(form, 'says', 'What it is, for you', 300),
    choose('ability', 'The save', [['', 'None'], ...Object.entries(ABILITY_NAMES)]),
    form.ability ? field(form, 'dc', 'Its DC', 2) : null,
    field(form, 'dice', 'Damage, as dice. Empty for none', 6), choose('type', 'Of what kind', DAMAGE_TYPES.map((t) => [t, t])),
    form.ability ? el('label', { class: 'talk-tick' }, el('input', { type: 'checkbox', checked: form.half, 'data-keep': 'dgr:half', onChange: (e) => { form.half = e.target.checked; } }), el('span', {}, 'A made save takes half')) : null,
    choose('leaves', 'It leaves them', [['', 'As they are'], ...D.LEAVES.map((c) => [c, c])]),
    form.leaves ? choose('lasts', 'It lasts', D.LASTS) : null,
    choose('tired', 'Levels of Exhaustion', ['0', '1', '2', '3'].map((n) => [n, n])),
    ...form.calls.map((c, i) => el('fieldset', { class: 'ill-step' }, el('legend', {}, `What they can try, ${i + 1}`),
      field(c, 'says', 'In words', 120, `${i}:`), pick('The check', D.ASKS, c.ask, (v) => { c.ask = v; }, `dgr:${i}:ask`), field(c, 'dc', 'Its DC', 2, `${i}:`))),
    form.calls.length < D.CALLS_MOST ? page.small('One more', () => { form.calls.push({ says: '', ask: 'skill:athletics', dc: '13' }); page.redraw(); }) : null,
    wrong,
    el('div', { class: 'btnrow' }, page.button('Keep it', save, 'small'), page.small('Leave it', () => { form = null; page.redraw(); })));
}
