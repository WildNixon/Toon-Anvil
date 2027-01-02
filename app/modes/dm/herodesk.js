/**
 * Party, the sixth tab of the DM's Screen: a hero at a press, and on their page
 * what changes in the middle of an evening. Hit points, slots, conditions, the
 * pack and the spells are changed here, and a word is written to the player.
 *
 * Every change is asked of the hero as they are stored now, for their phone may
 * have moved first. Harm, healing and conditions are the runner's own, so a hero
 * who is in the fight and one who is not go the same way.
 */

import { readSpell } from '../../ui/spell-links.js';
import { el, getState, setState, sign, toast } from '../../core/store.js';
import { changeRecord, compendiumWithCustom, db } from '../../core/db.js';
import { derive } from '../../core/derive.js';
import { DAMAGE_TYPES } from '../../core/engine.js';
import { ABILITIES, ABILITY_NAMES, CONDITIONS, SKILLS, fromCopper, toCopper } from '../../core/rules2024.js';
import { title } from '../../core/feats.js';
import { partyOf, seatedNow } from '../../core/party.js';
import { readHeroes } from '../../core/hand.js';
import { countOf } from '../../core/trade.js';
import { isSeated } from '../../core/words.js';
import { pips } from '../../ui/forecast.js';
import { tonguesPart } from '../../ui/tongues.js';
import { write } from '../../ui/words.js';
import { removeButton } from '../../ui/remove-hero.js';
import { attackLines, speedOf } from './fighter.js';
import { fits, isLarge, tuck, work } from './desk-fit.js';
import { passive, partyRow } from './party.js';
import { hurt, markHero, mend, tempHero, tireHero } from './runner.js';
import { goTo, openPack } from './shared.js';
import { box, btn, fine } from './screen-parts.js';

let who = null;              // the hero whose page is open
let kind = '';               // the kind of harm that was chosen last
let marked = 'Poisoned';     // and the condition
let spells = null;           // the book's spells and the table's own, once a page needed them
let wanting = null;
let again = () => {};       // draws the tab once more, when it is open already

/** Open the page of one hero, from anywhere on the DM's side. */
export function openHero(id) { who = id; goTo('dm-screen/party'); again(); }

const heroOf = (id) => (getState().characters || []).find((h) => h.id === id);
const MARKS = CONDITIONS.filter((c) => c !== 'Exhaustion');

/** One change of the record. `turn` gets the hero of now and what their sheet says, and gives the hero back. */
async function change(S, id, turn) {
  await changeRecord('characters', { id }, (c) => turn(c, derive(c, S.ctx.sources())), { read: async () => {
    const now = await db.get('characters', id);
    if (!now || now._error) throw new Error('That hero is not here any more.');
    return now;
  } });
  await readHeroes();
}

/** A word to their player, or why it cannot be written now. */
export const writeTo = (id, name, { small = false, keep = `party:write:${id}` } = {}) => {
  const on = isSeated(id);
  const b = btn(small ? '\u2709' : 'Write to them', () => write(id), { name: small ? `Write to ${name}` : null, keep, off: !on });
  b.title = on ? `A word that only the player of ${name} reads` : 'No player sits at the table with this hero now';
  return b;
};

/* ---- hit points ---- */

function hitPoints(S, h, d) {
  const field = (keep, label, hint = '') => el('input', { type: 'text', inputmode: 'numeric', maxlength: '4', 'data-keep': keep, 'aria-label': label, placeholder: hint });
  const n = field(`hero:hp:${h.id}`, 'How much', '0');
  const t = field(`hero:temp:${h.id}`, 'Temporary hit points', String(d.hp.temp || 0));
  const press = (input, what, least = 1) => {
    const amount = Number(input.value.trim() || NaN);
    if (!Number.isInteger(amount) || amount < least) { toast(`Write a whole number, ${least} or more`, 'warn'); input.focus(); return; }
    input.value = '';
    S.act(() => what(amount));
  };
  const harm = () => press(n, (amount) => hurt({ hero: h.id }, [{ amount, type: kind || null }]));
  n.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); harm(); } });
  return box('Hit points', el('p', { class: 'hero-hp' }, el('strong', { class: 'num' }, `${d.hp.current} / ${d.hp.max}`), d.hp.temp ? ` and ${d.hp.temp} temporary` : null, d.concentration ? `. Concentrating on ${d.concentration}` : null),
    el('div', { class: 'hero-line' }, n, btn('Harm', harm, { kind: 'small', keep: `hero:harm:${h.id}` }), btn('Heal', () => press(n, (amount) => mend(h.id, amount)), { kind: 'small', keep: `hero:heal:${h.id}` }),
      el('select', { 'aria-label': 'Kind of harm', 'data-keep': `hero:kind:${h.id}`, onChange: (e) => { kind = e.target.value; } }, ['', ...DAMAGE_TYPES].map((k) => el('option', { value: k, selected: k === kind || null }, k ? title(k) : 'Any kind')))),
    el('div', { class: 'hero-line' }, t, btn('Set temporary', () => press(t, (amount) => tempHero(h.id, amount), 0), { keep: `hero:temp:put:${h.id}` }), fine('The higher number stays. 0 takes them away.')));
}

/* ---- conditions ---- */

function conditions(S, h, d) {
  const own = (h.conditions || []).filter((c) => c !== 'Exhaustion');
  const other = (d.conditions || []).filter((c) => !own.includes(c));
  const put = (c, on) => S.act(() => markHero(h.id, c, on));
  return box('Conditions', own.length ? el('div', { class: 'hero-chips' }, own.map((c) => el('button', { type: 'button', class: 'chip scr-mark', 'data-keep': `hero:off:${h.id}:${c}`, 'aria-label': `Take ${c} off`, onClick: () => put(c, false) }, `${c} \u00d7`))) : fine('None.'),
    other.length ? fine(`From an effect, and ends with it: ${other.join(', ')}.`) : null,
    el('div', { class: 'hero-line' }, el('select', { 'aria-label': 'Which condition', 'data-keep': `hero:mark:${h.id}`, onChange: (e) => { marked = e.target.value; } }, MARKS.map((c) => el('option', { value: c, selected: c === marked || null }, c))),
      btn('Put it on', () => put(marked, true), { kind: 'small', keep: `hero:mark:put:${h.id}` })),
    el('div', { class: 'hero-line' }, el('span', {}, `Exhaustion ${d.exhaustion || 0}`), btn('\u2212', () => S.act(() => tireHero(h.id, -1)), { name: 'One level of Exhaustion less', keep: `hero:tire:less:${h.id}`, off: !d.exhaustion }),
      btn('+', () => S.act(() => tireHero(h.id, 1)), { name: 'One level of Exhaustion more', keep: `hero:tire:more:${h.id}`, off: d.exhaustion >= 6 })));
}

/* ---- slots, and what else runs out ---- */

function pools(S, h, d) {
  const sc = d.spellcasting;
  const row = (key, name, left, most, set) => el('div', { class: 'hero-pool' }, el('span', { class: 'grow' }, name), most <= 9 ? pips(left, most) : null, el('span', { class: 'num' }, `${left} of ${most}`),
    btn('\u2212', () => S.act(() => change(S, h.id, (c, now) => set(c, now, -1))), { name: `${name}: one less`, keep: `hero:less:${h.id}:${key}`, off: left <= 0 }),
    btn('+', () => S.act(() => change(S, h.id, (c, now) => set(c, now, 1))), { name: `${name}: one back`, keep: `hero:back:${h.id}:${key}`, off: left >= most }));
  const within = (n, most) => Math.max(0, Math.min(most, n));
  const slots = (sc?.slots || []).map((most, i) => ({ l: i + 1, most })).filter((x) => x.most).map(({ l, most }) => row(`slot:${l}`, `Level ${l} slots`, most - within(Number(sc.slotState?.[l]) || 0, most), most,
    (c, now, by) => { const max = now.spellcasting?.slots?.[l - 1] || 0; return { ...c, slotState: { ...(c.slotState || {}), [l]: within((Number(c.slotState?.[l]) || 0) - by, max) } }; }));
  if (sc?.pact) slots.push(row('pact', `Pact slots, level ${sc.pact.lvl}`, sc.pact.n - sc.pact.used, sc.pact.n, (c, now, by) => ({ ...c, pactUsed: within((Number(c.pactUsed) || 0) - by, now.spellcasting?.pact?.n || 0) })));
  const rest = (d.resources || []).filter((r) => r.max > 0 && Number.isFinite(r.max)).map((r) => row(`pool:${r.name}`, r.name, r.current, r.max, (c, now, by) => {
    const pool = now.resources.find((x) => x.name === r.name);
    return pool ? { ...c, resourceState: { ...(c.resourceState || {}), [r.name]: within(pool.current + by, pool.max) } } : c;
  }));
  return slots.length || rest.length ? box('Slots and uses', ...slots, ...rest) : null;
}

/* ---- the pack ---- */

function pack(h) {
  const has = (h.inventory || []).filter((i) => i?.name);
  return box('Pack', fine(fromCopper(toCopper(h.currency || {})) || 'No coins', '. ', has.length ? has.map((i) => `${i.name}${countOf(i) > 1 ? ` \u00d7${countOf(i)}` : ''}${i.equipped ? ' (in use)' : ''}`).join(', ') : 'Nothing carried', '.'),
    el('div', { class: 'btnrow' }, btn('Open the pack: give, take, change', () => openPack(h.id), { kind: 'small', keep: `hero:pack:${h.id}` })));
}

/* ---- spells ---- */

function spellBox(S, h, d) {
  const sc = d.spellcasting;
  if (!sc) return null;
  if (!spells) wanting ||= compendiumWithCustom('spells').then((all) => { spells = all; S.redraw(); }, () => { wanting = null; });
  const byId = new Map((spells || []).map((s) => [s.id, s]));
  const own = [...new Set([...sc.known, ...sc.prepared])].map((id) => byId.get(id) || { id, name: id, level: 99 }).sort((a, b) => a.level - b.level || a.name.localeCompare(b.name));
  const given = sc.alwaysPrepared.map((g) => (spells || []).find((s) => s.name === g.name)).filter((s) => s && !own.some((o) => o.id === s.id));
  const word = (s) => (s.level === 99 ? el('span', {}, s.name) : el('button', { type: 'button', class: 'about-name', 'data-keep': `hero:spell:${h.id}:${s.id}`, onClick: () => readSpell(s) }, s.name));
  const line = (s, mine) => el('li', {}, word(s), ' ', el('small', { class: 'muted' }, s.level === 99 ? 'is in no book here' : s.level ? `level ${s.level}` : 'cantrip'),
    mine ? btn('\u00d7', () => S.act(() => change(S, h.id, (c) => ({ ...c, spells: { ...c.spells, known: (c.spells?.known || []).filter((x) => x !== s.id), prepared: (c.spells?.prepared || []).filter((x) => x !== s.id) } }))), { name: `Take ${s.name} away`, keep: `hero:unspell:${h.id}:${s.id}` })
      : el('small', { class: 'muted' }, ' always'));
  const name = el('input', { type: 'text', autocomplete: 'off', maxlength: '80', list: 'hero-spells', 'aria-label': 'Spell to add', placeholder: 'Name of a spell', 'data-keep': `hero:newspell:${h.id}` });
  name.setAttribute('list', 'hero-spells');
  const add = () => {
    const said = name.value.trim().toLowerCase();
    const s = (spells || []).find((x) => x.name.toLowerCase() === said);
    if (!s) { toast(said ? 'No book here has a spell of that name' : 'Write the name of a spell first', 'warn'); name.focus(); return; }
    name.value = '';
    const key = s.level ? 'prepared' : 'known';
    S.act(() => change(S, h.id, (c) => ({ ...c, spells: { known: [], prepared: [], ...c.spells, [key]: [...new Set([...(c.spells?.[key] || []), s.id])] } })));
  };
  name.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); add(); } });
  return box('Spells', fine(`Spell save DC ${sc.saveDc}, ${sign(sc.attackBonus)} to hit.`), spells ? el('ul', { class: 'hero-spells' }, own.map((s) => line(s, true)), given.map((s) => line(s, false))) : fine('The book is being read.'),
    el('div', { class: 'hero-line' }, el('datalist', { id: 'hero-spells' }, (spells || []).map((s) => el('option', { value: s.name }))), name, btn('Add it', add, { kind: 'small', keep: `hero:addspell:${h.id}` })));
}

/* ---- what a spell needs, and what they speak ---- */

function needs(S, h, d) {
  const gear = d.castGear;
  if (!d.spellcasting || !gear?.lack) return null;
  return box('What a spell needs', el('p', {}, `They have no ${gear.lack.replace(/^an? /, '').replace(/ or an? /g, ', no ').replace(/ or /g, ', no ')}. ${gear.how === 'shut' ? 'Spells with a material are shut.' : 'The app asks at each spell with a material.'}`),
    el('div', { class: 'btnrow' }, btn(gear.pass ? 'The next one goes through' : 'Let the next one through', () => S.act(() => change(S, h.id, (c) => { const { castPass, ...rest } = c; return castPass ? rest : { ...rest, castPass: true }; })), { kind: 'small', keep: `hero:pass:${h.id}`, pressed: gear.pass })));
}
const tongues = (S, h, d) => box('Languages', tonguesPart(h, d.languages, (turn) => S.act(() => change(S, h.id, turn)), { any: true }));

/* ---- what is read ---- */

function numbers(d) {
  const good = Object.keys(SKILLS).filter((s) => d.skills[s]?.proficient);
  return box('Numbers', el('dl', { class: 'hero-abilities' }, ABILITIES.map((a) => el('div', {}, el('dt', { title: ABILITY_NAMES[a] }, ABILITY_NAMES[a].slice(0, 3)), el('dd', {}, el('strong', { class: 'num' }, sign(d.mods[a])), el('small', {}, ` save ${sign(d.saves[a].mod)}`))))),
    fine(`Passive Perception ${passive(d, 'perception')}, Investigation ${passive(d, 'investigation')}, Insight ${passive(d, 'insight')}.`),
    good.length ? el('p', {}, el('strong', {}, 'Skills: '), good.map((s) => `${title(s)} ${sign(d.skills[s].mod)}`).join(', ')) : null,
    ...attackLines({ d }).map((t) => el('p', {}, t)));
}

/* ------------------------------------------------------------------ */

/** In this campaign or not. A hero who sits at the open table is in it, whatever was said. */
function belongs(S, h, plays) {
  if (!S.campaign || seatedNow().has(h.id)) return null;
  const aside = (c, out) => { c.aside = [...(c.aside || []).filter((id) => id !== h.id), ...(out ? [h.id] : [])]; };
  return plays ? btn('Not in this campaign', () => S.act(() => S.save((c) => aside(c, true))), { keep: `hero:aside:${h.id}` })
    : btn('They play here', () => S.act(async () => {
      if (h.campaignId !== S.campaign.id) {
        const now = await changeRecord('characters', { id: h.id }, (c) => ({ ...c, campaignId: S.campaign.id }), { read: async () => {
          const there = await db.get('characters', h.id);
          if (!there) throw new Error(`${h.name || 'That hero'} was removed on another screen.`);
          return there;
        } });
        setState({ characters: getState().characters.map((c) => (c.id === now.id ? now : c)) });
      }
      if ((S.campaign.aside || []).includes(h.id)) await S.save((c) => aside(c, false));
    }), { keep: `hero:aside:${h.id}` });
}

export function partyTab(S) {
  again = S.redraw;
  const { party, others } = partyOf(getState().characters, S.campaign);
  const heroes = [...party, ...others];
  if (!heroes.length) return box('The party', fine('No heroes yet. They come when a player makes one, or from Setup.'));
  const h = heroOf(who) || heroes[0];
  who = h.id;
  const d = S.everyone.find((x) => x.id === h.id) || derive(h, S.ctx.sources());
  const r = partyRow(h, S.ctx.sources(), d);
  const tabs = (some, name) => (some.length ? el('div', { class: 'hero-tabs', role: 'group', 'aria-label': name }, some.map((x) => {
    const now = S.everyone.find((y) => y.id === x.id);
    return el('button', { type: 'button', class: 'act ghost small', 'aria-pressed': String(x.id === h.id), 'data-keep': `hero:tab:${x.id}`, onClick: () => { who = x.id; S.redraw(); } }, x.name || 'Unnamed', now ? el('small', {}, ` ${now.hp.current}/${now.hp.max}`) : null);
  })) : null);
  const top = [tabs(party, 'Whose page'), others.length ? el('p', { class: 'muted fine hero-others' }, party.length ? 'Others on this computer. They do not count as the party.' : 'None of these is in this campaign yet, so all of them count.') : null, tabs(others, 'Others on this computer'),
    el('div', { class: 'hero-head' }, el('h3', {}, r.name), el('span', { class: 'muted' }, `${r.classes} \u00b7 AC ${d.ac} \u00b7 Speed ${speedOf(null, d)} \u00b7 Initiative ${sign(d.initiative)}`), writeTo(h.id, r.name, { keep: 'hero:write' }), belongs(S, h, party.includes(h)), removeButton(h, S.redraw))].filter(Boolean);
  const left = [hitPoints(S, h, d), conditions(S, h, d), pools(S, h, d)].filter(Boolean);
  const right = [pack(h), needs(S, h, d), spellBox(S, h, d), tongues(S, h, d)].filter(Boolean);
  if (fits(S)) return work('party', { about: h.id, top, left, right: [...right, ...(isLarge() ? [numbers(d)] : [])], folds: isLarge() ? [] : [tuck('numbers', 'Numbers', 'Saves, skills and attacks', numbers(d))] });
  return el('div', {}, ...top, el('div', { class: 'cockpit' }, el('div', { class: 'cockpit-main' }, ...left), el('div', { class: 'cockpit-rail' }, ...right, numbers(d))));
}
