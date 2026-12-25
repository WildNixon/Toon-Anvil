/**
 * The DM's own hands in the fight: a save asked of many, a monster's actions
 * on its line, effects that end, what a boss has left, and foes and dice out
 * of nowhere.
 *
 * The runner draws the order for the DM and for every phone. These are the
 * parts only the DM has, so they are here and a phone never fetches them. The
 * Stage hands this module to runnerPanel() as `desk`; the runner knows
 * nothing of it beyond the three places it asks: top(), row() and build().
 *
 * The one rule for everything here: THE APP PROPOSES, THE DM PRESSES. A roll
 * shows what it would do and changes nobody's hit points. Every answer can
 * be turned over before it is applied.
 */

import { el, sign, toast } from '../../core/store.js';
import { derive } from '../../core/derive.js';
import { average, d20, roll, rollOwn } from '../../core/dice.js';
import { cryptoRng } from '../../core/rng.js';
import { CONDITIONS } from '../../core/rules2024.js';
import { DAMAGE_TYPES } from '../../core/engine.js';
import * as session from '../../core/session.js';
import * as sfx from '../../core/sfx.js';
import { actionSheet, sheetPrompt } from '../../ui/kit.js';
import {
  ABILITY_NAMES, QUICK_FOES, callDamage, callHurts, callWaiting, hitChance, multiattack, readActions,
  saveMod, spread, timerWords, usualDamage,
} from '../../core/fight.js';
import * as runner from './runner.js';

const fight = runner.state;
const find = (id) => fight.combatants.find((c) => c.id === id) || null;
const isDown = (c) => Number(c.hp) <= 0;
const pct = (p) => `${Math.round(p * 100)}%`;
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
/** The stat block's own words, without the marks that set them in italics. */
const plain = (text) => String(text || '').replace(/[_*]/g, '');

/** A monster by its id, a quick foe's as well. */
export const monsterOf = (id, monsters = []) => (monsters || []).find((m) => m.id === id) || QUICK_FOES.find((m) => m.id === id) || null;

/** The stat block a line stands for: the book's, a homebrew one, or a quick foe's. */
export function statOf(c, monsters = []) {
  if (c.stat) return c.stat;
  return c.monsterId ? monsterOf(c.monsterId, monsters) : null;
}

const heroOf = (c, characters) => (c.kind === 'pc' && (characters || []).find((x) => x.id === c.characterId)) || null;

/* ------------------------------------------------------------------ */
/* players calling a reaction                                          */
/* ------------------------------------------------------------------ */

function reactionLines(redraw) {
  return runner.reactionCalls().map((r) => el('div', { class: 'react-call', role: 'alert' },
    el('strong', {}, `${r.who} calls a reaction`), r.what ? el('span', {}, r.what) : null,
    el('span', { class: 'btnrow' },
      el('button', { class: 'act small', type: 'button', 'aria-label': `${r.who} reacts`,
        onClick: () => { runner.answerReaction(r.key); runner.setReacted(r.id, true); redraw(); } }, 'They react'),
      el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Not now, ${r.who}`,
        onClick: () => { runner.answerReaction(r.key); redraw(); } }, 'Not now'))));
}

/* ------------------------------------------------------------------ */
/* a save, asked of many                                               */
/* ------------------------------------------------------------------ */

// The form while it is being filled in. Numbers and words are in the fields
// themselves (their data-keep carries them over a redraw); what is pressed
// rather than typed is kept here.
let draft = null;
let drafts = 0;               // each form has fields of its own: what was typed in one is not for the next
const newDraft = (more = {}) => ({ n: (drafts += 1), fight: fight.fightId, also: [], ability: 'dex', targets: new Set(), dc: '', damage: '', type: '', half: true,
  label: '', said: false, ...more });

/** Start asking, filled in from a monster's own action when there is one. */
function ask(more = {}, redraw) {
  if (fight.call) {
    toast(`Another save is open${fight.call.label ? `, against ${fight.call.label}` : ''}. Apply it or drop it first.`, 'warn');
    return;
  }
  draft = newDraft(more);
  redraw();
  queueMicrotask(() => document.querySelector('.call-form [data-keep^="call:dc"]')?.focus());
}

const sideOf = (c) => (c.side === 'enemy' ? 'enemy' : 'ally');

function callForm({ monsters, redraw }) {
  const box = el('div', { class: 'call call-form', role: 'group', 'aria-label': 'Call for a save' });
  box.append(el('h4', {}, draft.label ? `A save against ${draft.label}` : 'Call for a save'));

  box.append(el('div', { class: 'btnrow call-ability', role: 'group', 'aria-label': 'Which save' },
    Object.entries(ABILITY_NAMES).map(([id, name]) => el('button', { type: 'button', class: 'pick',
      'aria-pressed': String(draft.ability === id), 'aria-label': name,
      onClick: () => { draft.ability = id; redraw(); } }, name.slice(0, 3)))));

  const dc = el('input', { type: 'number', min: '1', max: '40', value: draft.dc, placeholder: '13',
    'data-keep': `call:dc:${draft.n}`, 'aria-label': 'DC' });
  const damage = el('input', { type: 'number', min: '0', value: draft.damage, placeholder: 'none',
    'data-keep': `call:damage:${draft.n}`, 'aria-label': 'Damage on a failure' });
  const type = el('select', { 'data-keep': `call:type:${draft.n}`, 'aria-label': 'Damage type' },
    el('option', { value: '' }, 'untyped'),
    ...DAMAGE_TYPES.map((t) => el('option', { value: t, selected: draft.type === t || null }, t)));
  // A bite that is venom too: each kind is resisted by itself.
  const also = draft.also.map((p, i) => ({
    amount: el('input', { type: 'number', min: '0', value: p.amount, 'data-keep': `call:also:${draft.n}:${i}`, 'aria-label': 'More damage on a failure' }),
    kind: el('select', { 'data-keep': `call:alsotype:${draft.n}:${i}`, 'aria-label': 'Type of the other damage' },
      ...DAMAGE_TYPES.map((t) => el('option', { value: t, selected: p.type === t || null }, t))) }));
  // A tick is pressed and not typed: the draft keeps it over a redraw.
  const half = el('input', { type: 'checkbox', checked: draft.half || null });
  const said = el('input', { type: 'checkbox', checked: draft.said || null, 'data-call': 'said' });
  half.addEventListener('change', () => { draft.half = half.checked; });
  said.addEventListener('change', () => { draft.said = said.checked; });
  box.append(el('div', { class: 'call-line' },
    el('label', {}, 'DC', dc), el('label', {}, 'Damage on a failure', damage), el('label', {}, 'Type', type)),
  ...also.map(({ amount, kind }) => el('div', { class: 'call-line' }, el('label', {}, 'And', amount), el('label', {}, 'Type', kind))),
  el('div', { class: 'call-line' },
    el('label', { class: 'check' }, half, 'Half on a save'),
    session.isOpen() ? el('label', { class: 'check' }, said, 'Tell the players the DC') : null));

  // Who is asked. The quick picks cover a breath and a fireball; the names
  // are for the one who was standing behind the pillar.
  const up = fight.combatants.filter((c) => !isDown(c));
  // A fireball does not pass over the dying. Only by name: nobody means them by "Everyone".
  const fallen = fight.combatants.filter((c) => isDown(c) && c.kind === 'pc');
  const pick = (label, list) => el('button', { class: 'act ghost small', type: 'button',
    onClick: () => { draft.targets = new Set(list.map((c) => c.id)); redraw(); } }, label);
  const groups = new Map();
  for (const c of up) if (c.group) groups.set(c.group, [...(groups.get(c.group) || []), c]);
  box.append(el('div', { class: 'btnrow call-picks' },
    el('span', { class: 'call-ask' }, 'Who'),
    pick('Every foe', up.filter((c) => sideOf(c) === 'enemy')),
    pick('Every hero and ally', up.filter((c) => sideOf(c) === 'ally')),
    pick('Everyone', up), pick('No one', [])));
  box.append(el('div', { class: 'btnrow call-who', role: 'group', 'aria-label': 'Who makes the save' },
    [...up, ...fallen].map((c) => el('button', { class: 'pick', type: 'button', 'aria-pressed': String(draft.targets.has(c.id)),
      onClick: () => {
        if (draft.targets.has(c.id)) draft.targets.delete(c.id); else draft.targets.add(c.id);
        redraw();
      } }, fallen.includes(c) ? `${c.name}, down` : c.name))));

  box.append(el('div', { class: 'btnrow' },
    el('button', { class: 'act', type: 'button', disabled: !draft.targets.size,
      onClick: () => {
        const spec = { ability: draft.ability, dc: Number(dc.value) || 13, damage: Number(damage.value) || null,
          type: type.value || null, half: half.checked, showDc: said.checked, label: draft.label,
          also: also.map(({ amount, kind }) => ({ amount: amount.value, type: kind.value })), targets: [...draft.targets] };
        runner.openCall(spec, (c) => saveMod(statOf(c, monsters), spec.ability));
        if (draft.spends) runner.setRecharge(draft.spends.id, draft.spends.name, false);
        draft = null;
        redraw();
      } }, draft.targets.size ? `Ask ${draft.targets.size}` : 'Ask'),
    el('button', { class: 'act ghost', type: 'button', onClick: () => { draft = null; redraw(); } }, 'Cancel')));
  return box;
}

/** How one answer reads, to the DM. */
function answerWords(call, a) {
  if (!a) return 'has not answered';
  const how = { hand: 'real dice', player: 'their phone', app: null, dm: null }[a.by];
  const total = Number.isFinite(a.total) ? `${a.total}${how ? `, ${how}` : ''}: ` : a.why ? `${a.why}: ` : '';
  return `${total}${a.pass ? 'made it' : 'failed'}`;
}

function callPanel({ characters, sources, monsters, redraw }) {
  const call = fight.call;
  const waiting = callWaiting(call);
  const box = el('div', { class: 'call call-open', role: 'group', 'aria-label': 'The save being asked' });
  const all = callHurts(call).map((p) => `${p.amount}${p.type ? ` ${p.type}` : ''}`);
  const hurts = all.length ? `${all.join(' and ')}${call.half ? ', half on a save' : ', none on a save'}` : null;
  box.append(el('h4', {}, `${ABILITY_NAMES[call.ability]} save, DC ${call.dc}${call.label ? `: ${call.label}` : ''}`),
    el('p', { class: 'muted fine' }, [hurts, session.isOpen()
      ? (call.showDc ? 'The players were told the DC.' : 'The players see which save, and not the DC.') : null]
      .filter(Boolean).join(' · ')));

  const list = el('ul', { class: 'call-list' });
  for (const id of call.targets) {
    const c = find(id);
    if (!c) continue;
    const a = call.answers[id];
    const takes = callDamage(call, id);
    const line = el('li', { class: `call-one${a ? (a.pass ? ' is-made' : ' is-failed') : ' is-waiting'}` },
      el('strong', {}, c.name),
      el('span', { class: 'call-said' }, c.kind === 'pc' && !a && session.isOpen()
        ? 'asked on their phone' : answerWords(call, a)),
      takes === null ? null : el('span', { class: 'call-takes' }, takes ? `takes ${takes}` : 'takes nothing'));
    const acts = el('span', { class: 'btnrow' });
    if (!a) {
      // The app can roll for anybody whose bonus it knows. A hero's is on
      // their sheet, with what hampers them.
      const hero = heroOf(c, characters);
      const save = hero ? derive(hero, sources).saves?.[call.ability] : null;
      const mod = hero ? save?.mod : saveMod(statOf(c, monsters), call.ability);
      if (save?.fails) {
        acts.append(el('span', { class: 'muted fine' }, 'cannot make this save'));
      } else if (Number.isFinite(mod)) {
        acts.append(el('button', { class: 'act small', type: 'button', 'aria-label': `Roll for ${c.name}`,
          onClick: () => {
            // A hero's sheet has counted their conditions and their rules already.
            const r = rollOwn(save || runner.ownRoll(c, mod, 'save', `save:${call.ability}`), {}, cryptoRng('save'));
            runner.answerCall(id, { total: r.total, nat: r.nat, by: 'app' });
            redraw();
          } }, `Roll ${sign(mod)}`));
      }
      acts.append(
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `${c.name} made it`,
          onClick: () => { runner.decideCall(id, true); redraw(); } }, 'Made it'),
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `${c.name} failed`,
          onClick: () => { runner.decideCall(id, false); redraw(); } }, 'Failed'));
    } else {
      acts.append(el('button', { class: 'act ghost small', type: 'button',
        'aria-label': `Turn it over for ${c.name}`, title: 'Legendary Resistance, a reroll, or your own ruling',
        onClick: () => { runner.decideCall(id, !a.pass); redraw(); } }, a.pass ? 'Fails after all' : 'Makes it after all'));
    }
    line.append(acts);
    list.append(line);
  }
  box.append(list);

  const ready = call.targets.length - waiting.length;
  const busy = runner.isApplying();
  const foot = el('div', { class: 'btnrow' });
  foot.append(el('button', { class: 'act', type: 'button', disabled: !ready || busy,
    onClick: () => {
      runner.applyCall().then((out) => {
        if (!out) return;
        const { done, missed } = out;
        const failed = done.filter((d) => !d.pass).length;
        const fell = done.filter((d) => d.downed).map((d) => d.name);
        if (done.length) toast(`${plural(failed, 'failed', 'failed')}, ${done.length - failed} made it`
          + `${fell.length ? `. Down: ${fell.length > 4 ? `${fell.slice(0, 3).join(', ')} and ${fell.length - 3} more` : fell.join(', ')}` : ''}`, fell.length ? 'bad' : 'ok');
        if (missed.length) toast(`Not saved for ${missed.map((m) => m.name).join(', ')}, still asked: ${missed[0].why}. Try again.`, 'bad');
        if (all.length && done.length) sfx.play('hit');
        redraw();
      }, (err) => { toast(String(err.message || err), 'bad'); redraw(); });
      redraw();
    } }, busy ? 'Applying' : all.length ? `Apply to ${ready}` : 'Done'),
  el('button', { class: 'act ghost', type: 'button', title: 'Nobody takes anything', disabled: busy,
    onClick: () => { runner.closeCall(); redraw(); } }, 'Drop it'));
  if (waiting.length && ready) {
    foot.append(el('span', { class: 'muted fine' }, `${plural(waiting.length, 'has', 'have')} not answered and will stay asked.`));
  }
  box.append(foot);
  return box;
}

/** What stands above the order: calls from players, and the save. */
export function top(ctx) {
  const out = reactionLines(ctx.redraw);
  // Who left the fight is not asked, and a form does not outlive its fight.
  if (draft) {
    draft.targets = new Set([...draft.targets].filter(find));
    if (draft.fight && draft.fight !== fight.fightId) draft = null;
  }
  if (fight.call) out.push(callPanel(ctx));
  else if (draft) out.push(callForm(ctx));
  else {
    out.push(el('div', { class: 'btnrow call-start' },
      el('button', { class: 'act ghost small', type: 'button', onClick: () => ask({}, ctx.redraw) }, 'Call for a save')));
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* what a monster does                                                 */
/* ------------------------------------------------------------------ */

// What was rolled for whoever is up, until the turn moves on: nobody's hit
// points change by it, so it is this screen's alone and no phone is sent it.
let swings = { at: null, list: [] };
const aims = new Map();       // who each line is aiming at
const edges = new Map();      // and whether with advantage or disadvantage
// By who is up and not by their place: that moves when somebody comes in.
const turnKey = () => `${fight.fightId}|${fight.round}|${fight.started ? fight.combatants[fight.turn]?.id : ''}`;
const swingsNow = () => {
  if (swings.at !== turnKey()) swings = { at: turnKey(), list: [] };
  return swings.list;
};

function swing(c, act) {
  const target = find(aims.get(c.id));
  const mode = edges.get(c.id) || '';
  const rng = cryptoRng('monster');
  const r = rollOwn(runner.ownRoll(c, act.bonus, 'attack'), { advantage: mode === 'adv', disadvantage: mode === 'dis' }, rng);
  const parts = act.parts.map((p) => ({ type: p.type, amount: Math.max(0, roll(p.dice, { crit: r.isCrit, rng }).total) }));
  swingsNow().push({ id: Math.random().toString(36).slice(2), by: c.id, name: act.name, roll: r, parts,
    target: target?.id || null,
    hit: r.isCrit ? true : r.isFumble ? false : target ? r.total >= runner.nowOf(target).ac : null });
}

const partsWords = (parts) => parts.map((p) => `${p.amount} ${p.type}`).join(' + ');

function swingLine(s, redraw, notSaved) {
  const target = find(s.target);
  const total = s.parts.reduce((n, p) => n + p.amount, 0);
  const how = s.roll.isCrit ? 'a critical hit' : s.roll.isFumble ? 'a natural 1, misses'
    : s.hit === null ? null : s.hit ? 'hits' : 'misses';
  const line = el('li', { class: `swing${s.hit === false ? ' is-miss' : ''}${s.roll.isCrit ? ' is-crit' : ''}${s.done ? ' is-done' : ''}` },
    el('span', {}, el('strong', {}, s.name), ` ${s.roll.total} to hit`,
      target ? ` ${target.name}, AC ${runner.nowOf(target).ac}` : '', how ? `: ${how}` : '',
      s.hit === false ? '' : `. ${partsWords(s.parts)}`));
  const acts = el('span', { class: 'btnrow' });
  if (s.done) acts.append(el('span', { class: 'muted fine' }, s.done));
  else if (target && s.hit) {
    acts.append(el('button', { class: 'act small', type: 'button',
      'aria-label': `Apply ${total} to ${target.name}`,
      onClick: async () => {
        if (s.done) return;
        s.done = 'on its way';
        redraw();
        try {
          // Each kind of damage by itself: fire and slashing are resisted apart.
          const res = await runner.blow(target.id, -total, null, { quiet: true, parts: s.parts });
          s.done = `${res?.landed || 0} landed on ${target.name}`;
          sfx.play('hit');
          redraw();
        } catch (err) { s.done = null; notSaved(err); }
      } }, `Apply ${total} to ${target.name}`));
  } else if (target && s.hit === false && !s.roll.isFumble) {
    acts.append(el('button', { class: 'act ghost small', type: 'button', 'aria-label': `${s.name} hits after all`,
      onClick: () => { s.hit = true; redraw(); } }, 'It hits after all'));
  }
  acts.append(el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Put away the ${s.name} roll`,
    onClick: () => { swings.list = swings.list.filter((x) => x !== s); redraw(); } }, '×'));
  line.append(acts);
  return line;
}

/** What one swing is worth against whoever is aimed at, in a few words. */
function oddsWords(c, act, target, mode) {
  const usual = act.parts.reduce((n, p) => n + spread(p.dice).mean, 0);
  if (!target) return `about ${Math.round(usual)}`;
  // With what lies on both of them: a die that is added counts as its average.
  const own = runner.ownRoll(c, act.bonus, 'attack');
  const m = { advantage: own.advantage || mode === 'adv', disadvantage: own.disadvantage || mode === 'dis' };
  const bonus = Math.round(own.mod + own.dice.reduce((n, x) => n + average(x.dice) * (x.less ? -1 : 1), 0));
  const { ac } = runner.nowOf(target);
  return `${pct(hitChance(bonus, ac, m).hit)} to hit, about ${usualDamage({ ...act, bonus }, ac, m).toFixed(1)} a swing`;
}

function actsRow(c, { monsters, redraw, notSaved }) {
  const stat = statOf(c, monsters);
  if (!stat) return null;
  const acts = readActions(stat);
  if (!acts.length) return null;
  const box = el('div', { class: 'acts', role: 'group', 'aria-label': `What ${c.name} can do` });

  const attacks = acts.filter((a) => a.kind === 'attack');
  const target = find(aims.get(c.id));
  const mode = edges.get(c.id) || '';
  if (attacks.length) {
    // A button and a sheet, not a list in the line: a line holds its own
    // name and nobody else's until the DM puts one there.
    const aim = el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Who ${c.name} attacks`,
      onClick: async () => {
        const others = fight.combatants.filter((x) => x.id !== c.id && (!isDown(x) || x.kind === 'pc'));
        const foes = others.filter((x) => sideOf(x) !== sideOf(c));
        const picked = await actionSheet({ title: `Who does ${c.name} attack?`, actions: [
          ...[...foes, ...others.filter((x) => !foes.includes(x))].map((x) => ({ id: x.id, label: `${x.name}${isDown(x) ? ', down' : ''}, AC ${runner.nowOf(x).ac}` })),
          { id: 'none', label: 'No target' }] });
        if (!picked) return;
        aims.set(c.id, picked === 'none' ? null : picked);
        redraw();
      } }, target ? `At ${target.name}, AC ${runner.nowOf(target).ac}` : 'Choose a target');
    const edge = el('select', { 'aria-label': `How ${c.name} rolls`, 'data-keep': `edge:${c.id}` },
      [['', 'one d20'], ['adv', 'advantage'], ['dis', 'disadvantage']]
        .map(([v, words]) => el('option', { value: v, selected: v === mode || null }, words)));
    edge.addEventListener('change', () => { edges.set(c.id, edge.value); redraw(); });
    box.append(el('div', { class: 'acts-aim' }, aim, edge));
  }

  const buttons = el('div', { class: 'btnrow acts-list' });
  const byName = new Map(attacks.map((a) => [a.name, a]));
  for (const option of multiattack(stat, acts)) {
    const words = option.map((o) => `${o.n} × ${o.name}`).join(' and ');
    buttons.append(el('button', { class: 'act small', type: 'button', 'aria-label': `Multiattack: ${words}`,
      onClick: () => {
        for (const o of option) for (let i = 0; i < o.n; i += 1) swing(c, byName.get(o.name));
        redraw();
      } }, `Multiattack: ${words}`));
  }
  for (const a of attacks) {
    buttons.append(el('button', { class: 'act ghost small', type: 'button', title: oddsWords(c, a, target, mode),
      'aria-label': `${a.name}, ${sign(a.bonus)} to hit`,
      onClick: () => { swing(c, a); redraw(); } },
    `${a.name} ${sign(a.bonus)}`, el('small', { class: 'acts-odds' }, ` ${oddsWords(c, a, target, mode)}`)));
  }
  for (const a of acts.filter((x) => x.kind === 'save')) {
    const spent = c.recharge?.find((r) => r.name === a.name && !r.ready);
    buttons.append(el('button', { class: 'act ghost small', type: 'button',
      'aria-label': `${a.name}: ask for the save`,
      onClick: () => {
        const rng = cryptoRng('monster');
        const [first, ...rest] = a.parts.map((p) => ({ type: p.type, amount: Math.max(0, roll(p.dice, { rng }).total) }));
        const up = fight.combatants.filter((x) => x.id !== c.id && !isDown(x) && sideOf(x) !== sideOf(c));
        ask({ ability: a.ability, dc: String(a.dc), damage: first?.amount ? String(first.amount) : '', type: first?.type || '', also: rest,
          half: a.half || !a.parts.length, label: a.name, targets: new Set(up.map((x) => x.id)),
          spends: a.recharge ? { id: c.id, name: a.name } : null }, redraw);
      } }, `${a.name}, DC ${a.dc} ${ABILITY_NAMES[a.ability].slice(0, 3)}`,
    spent ? el('small', { class: 'acts-odds' }, ' not back yet') : null));
  }
  if (buttons.children.length) box.append(buttons);

  const mine = swingsNow().filter((s) => s.by === c.id);
  if (mine.length) {
    box.append(el('ul', { class: 'swings', 'aria-label': `What ${c.name} rolled` },
      mine.map((s) => swingLine(s, redraw, notSaved))));
  }

  // Everything it can do, in the book's own words: what could not be made
  // into a button is still here to read.
  const all = el('details', { class: 'acts-all', 'data-keep': `acts-all:${c.id}`, 'data-opened': 'false' },
    el('summary', {}, 'Everything it can do'));
  const from = { action: 'Action', bonus: 'Bonus action', reaction: 'Reaction', legendary: 'Legendary action' };
  for (const a of acts) {
    all.append(el('p', {}, el('strong', {}, `${a.name}${a.recharge ? ` (back on ${a.recharge.min}${a.recharge.min < 6 ? ' to 6' : ''})` : a.note ? ` (${a.note})` : ''}. `),
      a.from === 'action' ? null : el('em', {}, `${from[a.from]}. `), plain(a.text)));
  }
  box.append(all);
  return box;
}

/** Legendary actions as pips, and what must come back on a die. */
function usesRow(c, { redraw }) {
  if (!c.legendary && !c.recharge?.length) return null;
  const box = el('div', { class: 'uses' });
  if (c.legendary) {
    const { max, left } = c.legendary;
    const pips = el('span', { class: 'pips', role: 'img', 'aria-label': `${left} of ${max} legendary actions left` },
      Array.from({ length: max }, (_, i) => el('span', { class: `pip${i < left ? ' is-left' : ''}` })));
    box.append(el('span', { class: 'uses-one' }, el('span', {}, 'Legendary actions'), pips,
      el('button', { class: 'act ghost small', type: 'button', disabled: left <= 0,
        'aria-label': `${c.name} uses a legendary action`,
        onClick: () => { runner.useLegendary(c.id, -1); redraw(); } }, 'Use one'),
      left < max ? el('button', { class: 'act ghost small', type: 'button',
        'aria-label': `Give ${c.name} a legendary action back`,
        onClick: () => { runner.useLegendary(c.id, 1); redraw(); } }, 'Give back') : null));
  }
  for (const r of c.recharge || []) {
    box.append(el('button', { class: `chip ${r.ready ? 'ok' : 'warn'}`, type: 'button', 'aria-pressed': String(r.ready),
      title: `Comes back on a ${r.min}${r.min < 6 ? ' to 6' : ''}, rolled when its turn begins. Tap to change it.`,
      'aria-label': `${r.name} of ${c.name}: ${r.ready ? 'ready' : 'not back yet'}`,
      onClick: () => { runner.setRecharge(c.id, r.name, !r.ready); redraw(); } },
    `${r.name}: ${r.ready ? 'ready' : 'not back yet'}`));
  }
  return box;
}

/* ------------------------------------------------------------------ */
/* effects that end, the order, a tell                                 */
/* ------------------------------------------------------------------ */

// What a table says often enough to offer, beside the conditions.
const EFFECTS = ['Bless', 'Bane', 'Dodging', 'Hidden', 'Hunter\'s Mark', 'Hex', 'Guiding Bolt', 'Faerie Fire',
  'Raging', 'Slowed', 'Hasted', 'Marked', 'Helped'];

function effectsRow(c, { redraw, notSaved }) {
  const box = el('div', { class: 'effects', role: 'group', 'aria-label': `Effects on ${c.name}` });
  const up = fight.started ? fight.combatants[fight.turn] : null;
  const listId = `effect-names-${c.id}`;
  const name = el('input', { type: 'text', placeholder: 'Stunned, Bless...', list: listId,
    'data-keep': `effect-name:${c.id}`, 'aria-label': `An effect on ${c.name}` });
  const ends = el('select', { 'data-keep': `effect-ends:${c.id}`, 'aria-label': 'When it ends' },
    el('option', { value: '' }, 'until removed'),
    el('option', { value: `end|${c.id}|1` }, 'end of their next turn'),
    el('option', { value: `start|${c.id}|1` }, 'start of their next turn'),
    // Whoever is up now is usually who did it. Not by name: see the target above.
    ...(up && up.id !== c.id ? [
      el('option', { value: `end|${up.id}|1` }, 'end of the next turn of whoever is up now'),
      el('option', { value: `start|${up.id}|1` }, 'start of the next turn of whoever is up now')] : []),
    el('option', { value: `end|${c.id}|10` }, 'a minute (10 of their turns)'));
  const add = () => {
    if (!name.value.trim()) { toast('Say what the effect is', 'warn'); return; }
    const [at, whose, turns] = ends.value.split('|');
    const what = name.value;
    name.value = '';
    runner.addEffect(c.id, what, ends.value ? { at, whose, turns: Number(turns) } : null).then(redraw, notSaved);
  };
  name.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); add(); } });
  box.append(el('datalist', { id: listId }, [...(CONDITIONS || []).filter((x) => x !== 'Exhaustion'), ...EFFECTS]
    .map((x) => el('option', { value: x }))),
  // Not the bare word "Add": that is the builder's button, here and in every flow that looks for it.
  el('div', { class: 'effects-add' }, el('span', {}, 'Effect'), name, ends,
    el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Add the effect to ${c.name}`, onClick: add }, 'Add effect')));
  const mine = fight.timers.filter((t) => t.on === c.id && !runner.isLeftover(t));
  if (mine.length) {
    box.append(el('ul', { class: 'effects-list' }, mine.map((t) => el('li', {},
      el('span', {}, el('strong', {}, t.name), ` ${timerWords(t, (id) => (id === c.id ? null : find(id)?.name), up?.id)}`),
      el('button', { class: 'act ghost small', type: 'button', 'aria-label': `End ${t.name} on ${c.name}`,
        onClick: () => { runner.endEffect(t.id).then(redraw, notSaved); } }, 'End it')))));
  }
  return box;
}

function handRow(c, { redraw }) {
  const row = el('div', { class: 'btnrow hand-row' });
  if (fight.started) {
    const at = fight.combatants.indexOf(c);
    const move = (by, words) => el('button', { class: 'act ghost small', type: 'button',
      'aria-label': `Move ${c.name} ${words.toLowerCase()} in the order`,
      disabled: at + by < 0 || at + by >= fight.combatants.length,
      onClick: () => { runner.moveInOrder(c.id, by); redraw(); } }, words);
    row.append(el('span', {}, 'Order'), move(-1, 'Earlier'), move(1, 'Later'));
  }
  row.append(el('button', { class: `act ${c.reacted ? '' : 'ghost '}small`, type: 'button', 'aria-pressed': String(Boolean(c.reacted)),
    'aria-label': `Reaction used by ${c.name}`, title: 'It comes back when their own turn begins',
    onClick: () => { runner.setReacted(c.id, !c.reacted); redraw(); } }, 'Reaction used'));
  if (c.kind !== 'pc') {
    row.append(el('button', { class: 'act ghost small', type: 'button',
      'aria-label': `What the players see ${c.name} about to do`,
      onClick: async () => {
        const said = await sheetPrompt({ title: `What ${c.name} is about to do`, value: c.tell || '',
          label: 'What everyone can see coming. Leave it empty to take it away.' });
        if (said === null) return;
        runner.setTell(c.id, said);
        redraw();
      } }, c.tell ? 'Change the tell' : 'Tell'));
  }
  return row;
}

/**
 * What one line gets: `now` stands in the line itself, `more` under More.
 * A monster's actions are in the line while it is up, and what a boss has
 * left always is: legendary actions are taken on other people's turns.
 */
export function row(c, ctx) {
  const acts = c.kind === 'pc' ? null : actsRow(c, ctx);
  const uses = usesRow(c, ctx);
  const now = [uses, ctx.active ? acts : null].filter(Boolean);
  return {
    now: now.length ? el('div', { class: 'c-now' }, now) : null,
    more: [ctx.active ? null : acts, effectsRow(c, ctx), handRow(c, ctx)].filter(Boolean),
  };
}

/* ------------------------------------------------------------------ */
/* out of nowhere                                                      */
/* ------------------------------------------------------------------ */

// Rolls nobody else sees: not in the Story, not on a phone, gone on reload.
const hidden = [];

function behindScreen(redraw) {
  const mod = el('input', { type: 'number', value: '0', 'data-keep': 'behind:mod', 'aria-label': 'Bonus for the hidden roll' });
  const what = el('input', { type: 'text', placeholder: 'Stealth, Perception...', 'data-keep': 'behind:what',
    'aria-label': 'What the hidden roll is for' });
  const go = (mode, words) => el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Hidden roll, ${words}`,
    onClick: () => {
      const r = d20({ mod: Number(mod.value) || 0, advantage: mode === 'adv', disadvantage: mode === 'dis', rng: cryptoRng('hidden') });
      hidden.unshift({ what: what.value.trim(), r });
      hidden.length = Math.min(hidden.length, 6);
      redraw();
    } }, words);
  const box = el('details', { class: 'behind', 'data-keep': 'fold:behind', 'data-opened': 'false' },
    el('summary', {}, 'Behind the screen'),
    el('p', { class: 'muted fine' }, 'A d20 that no player and no Story sees.'),
    el('div', { class: 'builder-line' }, el('label', { class: 'grow' }, 'For', what), el('label', {}, 'Bonus', mod)),
    el('div', { class: 'btnrow' }, go('', 'd20'), go('adv', 'advantage'), go('dis', 'disadvantage')));
  if (hidden.length) {
    box.append(el('ul', { class: 'behind-list', 'aria-live': 'polite' }, hidden.map(({ what: w, r }, i) => el('li', { class: i ? 'muted' : '' },
      el('strong', { class: 'mono' }, String(r.total)),
      ` ${w ? `${w}: ` : ''}d20 ${r.faces.length > 1 ? `${r.faces.join(' and ')}, took ${r.nat}` : r.nat}${r.mod ? ` ${sign(r.mod)}` : ''}`))));
  }
  return box;
}

/** What the builder gets: a foe in two taps, and the hidden die. */
export function build({ redraw }) {
  const quick = el('details', { class: 'quick-foes', 'data-keep': 'fold:quick-foes', 'data-opened': 'false' },
    el('summary', {}, 'Quick foe'),
    el('p', { class: 'muted fine' }, 'For the fight nobody planned. Each comes with an attack and counts towards how hard this is.'),
    el('div', { class: 'btnrow' }, QUICK_FOES.map((q) => el('button', { class: 'act ghost small', type: 'button',
      title: `AC ${q.ac}, ${q.hp} hit points`,
      onClick: () => {
        runner.addMonsters(q, 1);
        redraw();
      } }, `${q.name}, CR ${q.crText}`))));
  return [quick, behindScreen(redraw)];
}
