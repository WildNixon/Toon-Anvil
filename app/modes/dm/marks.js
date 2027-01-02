/**
 * What the DM says of one line of the fight by the rules of the table: behind
 * cover, surprised, knocked out, lucky on loan, grabbed or shoved, and armor
 * that counts against one kind of attack. Drawn by fightdesk.js in each line.
 *
 * A mark is one of the DM's own effects, laid and taken off by the server's
 * door, so a hero's sheet has it too. There is one of each name on somebody:
 * the next cover takes the place of the one before.
 */

import { el, getState, inTurn, sources, toast } from '../../core/store.js';
import { changeRecord, db } from '../../core/db.js';
import { derive } from '../../core/derive.js';
import { campaignHere, dmRules, heardOwnRules } from '../../core/campaign.js';
import { newAct } from '../../core/hand.js';
import { isOn } from '../../core/tablerules.js';
import { mapForFight } from './map-desk.js';
import * as runner from './runner.js';
import { btn } from './screen-parts.js';

const played = () => getState().tableRules;
const toOf = (c) => (runner.isLinked(c) ? { hero: c.characterId } : { row: c.id });

/* ---------- laid on somebody ---------- */

const cover = (name, n) => ({ name: 'Cover', says: `${name} cover: +${n} to Armor Class and Dexterity saves.`, group: 'half-cover', amount: n,
  rules: [{ type: 'ac_bonus', value: n }, { type: 'save_bonus', value: n, abilities: ['dex'] }] });
const COVERS = { half: cover('Half', 2), three: cover('Three-quarters', 5) };
const SURPRISE = { name: runner.SURPRISED, says: 'You did not see it coming: Disadvantage on initiative.', harm: true, rules: [{ type: 'advantage_rule', mode: 'disadvantage', on: 'Initiative' }] };
const LUCK = 'Luck on loan';
const LENT = { name: LUCK, says: 'Your next roll has Advantage. The one after it has Disadvantage.', rules: [{ type: 'advantage_rule', mode: 'advantage', on: 'D20 Tests' }] };
const OWED = { name: LUCK, says: 'You pay it back: your next roll has Disadvantage.', harm: true, rules: [{ type: 'advantage_rule', mode: 'disadvantage', on: 'D20 Tests' }] };

// One after the other: a choice made while the last one is being saved waits for it, and looks then at what is there.
const oneByOne = inTurn();
/** Take what is there of that name off, and lay this. Null lays nothing. */
const mark = (c, name, own, { redraw, notSaved }) => oneByOne(async () => {
  try {
    const there = runner.ownOn(c, name);
    // One of the DM's own takes the place of the last by its name, so only the end of it needs a press of its own.
    if (own) await runner.layOwn(toOf(c), { act: newAct(), own, time: {} });
    else if (there) await runner.endOwn(toOf(c), there.id);
  } catch (err) { notSaved(err); } finally { redraw(); }
});

/** What the DM kept of the scene says who is surprised (core/lay.js): one press marks them all, before initiative. */
export function surpriseLines(ctx) {
  const who = !runner.state.started && isOn(played(), 'surprise') && runner.state.combatants.length ? mapForFight()?.surprised : null;
  const they = { party: 'ally', foes: 'enemy' }[who];
  const all = they ? runner.state.combatants.filter((c) => (c.side === 'enemy' ? 'enemy' : 'ally') === they && !runner.ownOn(c, runner.SURPRISED)) : [];
  return all.length ? [el('div', { class: 'strip' }, el('span', { class: 'grow' }, `The book has ${who === 'party' ? 'the party' : 'the foes'} surprised here.`),
    btn('Mark them surprised', () => { for (const c of all) mark(c, runner.SURPRISED, SURPRISE, ctx); }, { keep: 'surprise:all' }))] : [];
}

function coverPick(c, ctx) {
  const now = runner.ownOn(c, 'Cover')?.amount;
  const at = now === 5 ? 'three' : now === 2 ? 'half' : '';
  return el('label', { class: 'mark-pick' }, 'Cover', el('select', { 'data-keep': `cover:${c.id}`, 'aria-label': `Cover of ${c.name}`,
    onChange: (e) => { mark(c, 'Cover', COVERS[e.target.value] || null, ctx); } },
  [['', 'None'], ['half', 'Half, +2'], ['three', 'Three-quarters, +5']].map(([v, words]) => el('option', { value: v, selected: v === at || null }, words))));
}

function luckButton(c, ctx) {
  const e = runner.ownOn(c, LUCK);
  const owes = e?.harm;
  const [words, next] = !e ? ['Luck on loan', LENT] : owes ? ['The bad roll is made', null] : ['The lucky roll is made', OWED];
  return btn(words, () => mark(c, LUCK, next, ctx), { name: `${words}: ${c.name}`, keep: `luck:${c.id}`, pressed: Boolean(e) });
}

/* ---------- grab and shove ---------- */

/** What it takes to get away from this one: 8, their Strength and their proficiency bonus. Null where nobody wrote them. */
export function gripOf(c, stat) {
  const hero = runner.isLinked(c) && (getState().characters || []).find((h) => h.id === c.characterId);
  if (hero) { const d = derive(hero, sources()); return 8 + d.mods.str + d.proficiencyBonus; }
  const str = stat?.abilities?.str?.score ?? stat?.abilities?.str;
  return Number.isFinite(str) ? 8 + Math.floor((str - 10) / 2) + (stat.pb || 2) : null;
}

/* ---------- armor against one kind ---------- */

const KINDS = { melee: 'melee attacks', ranged: 'shots', spell: 'spell attacks' };
const wardsNow = () => (isOn(played(), 'armor-against-one') && dmRules(campaignHere())?.wards) || {};
/** What a hero's armor adds against this attack: { plus, words }, or null. `kind` is melee, ranged or spell. */
export function wardAgainst(c, kind) {
  const w = c?.characterId ? wardsNow()[c.characterId] : null;
  return w && w.kind === kind && w.plus > 0 ? { plus: w.plus, words: `+${w.plus} against ${KINDS[kind]}` } : null;
}
async function setWard(hero, ward) {
  const { id } = campaignHere();
  const base = await db.get('rules-dm', id) || (await db.add('rules-dm', { id })).record;
  await heardOwnRules(await changeRecord('rules-dm', base, (r) => { const { [hero]: was, ...rest } = r.wards || {}; return { ...r, wards: ward ? { ...rest, [hero]: ward } : rest }; }));
}
function wardPick(c, { redraw, notSaved }) {
  const now = wardsNow()[c.characterId] || null;
  const at = now ? `${now.kind}:${now.plus}` : '';
  return el('label', { class: 'mark-pick' }, 'Armor against', el('select', { 'data-keep': `ward:${c.id}`, 'aria-label': `Armor of ${c.name} against one kind of attack`,
    onChange: (e) => { const [kind, plus] = e.target.value.split(':'); setWard(c.characterId, kind ? { kind, plus: Number(plus) } : null).then(redraw, notSaved); } },
  el('option', { value: '' }, 'Nothing more'), Object.entries(KINDS).map(([k, words]) => el('optgroup', { label: words }, [1, 2, 3, 4, 5].map((n) => el('option', { value: `${k}:${n}`, selected: at === `${k}:${n}` || null }, `+${n} against ${words}`))))));
}

/* ---------- the row ---------- */

/**
 * { now, more }: what stands in the line itself, and what under More. `ask` opens
 * the save of the fight, filled in, and `aim` is whom this one is aiming at.
 */
export function marksOf(c, stat, ctx, { ask, aim }) {
  const { started } = runner.state;
  const down = (c.hp ?? 0) <= 0;
  const now = [];
  const more = [];
  if (isOn(played(), 'surprise') && !started) {
    const is = Boolean(runner.ownOn(c, runner.SURPRISED));
    now.push(btn('Surprised', () => mark(c, runner.SURPRISED, is ? null : SURPRISE, ctx), { name: `${c.name} is surprised`, keep: `surprised:${c.id}`, pressed: is }));
  }
  if (isOn(played(), 'knock-out') && started && down) {
    now.push(btn('Knocked out', () => runner.knockOut(c.id).then((did) => { if (did) toast(`${c.name} is out cold, with 1 hit point.`, 'ok'); ctx.redraw(); }, ctx.notSaved), { name: `${c.name} is knocked out, not killed`, keep: `spare:${c.id}` }));
  }
  if (down) return { now, more };
  if (isOn(played(), 'cover')) more.push(coverPick(c, ctx));
  if (isOn(played(), 'grapple-shove') && started) {
    const dc = gripOf(c, stat);
    const open = (label, puts) => () => ask({ ability: 'str', dc: dc === null ? '' : String(dc), label: `${c.name}: ${label}`, by: c.id, half: false, puts, targets: new Set(aim ? [aim] : []) }, ctx.redraw);
    more.push(btn('Grapple', open('grapple', ['Grappled']), { name: `${c.name} grapples somebody`, keep: `grapple:${c.id}` }),
      btn('Shove', open('shove', ['Prone']), { name: `${c.name} shoves somebody off their feet`, keep: `shove:${c.id}` }));
  }
  if (isOn(played(), 'luck-on-loan')) more.push(luckButton(c, ctx));
  if (isOn(played(), 'armor-against-one') && runner.isLinked(c)) more.push(wardPick(c, ctx));
  return { now, more };
}
