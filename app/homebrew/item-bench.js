/**
 * The bench for one magic item: what its words were read as, what the DM lets
 * count, and how strong it is.
 *
 * The record is the only truth here. `record.effects` is what counts, and the
 * list of what could count is read out of the words again at every drawing. So
 * a number turned below, a word typed above and a rule written by hand cannot
 * drift apart.
 */

import { el, getState, inWords, saveJson, setState, sources, toast } from '../core/store.js';
import { changeRecord, compendium, db, notSaved } from '../core/db.js';
import { logAfter } from '../core/events.js';
import { ruled, settleCharges } from '../core/items.js';
import { slug } from '../core/rules2024.js';
import { plainBonus, plusUnder } from './parse-content.js';
import { itemFile } from './read-json.js';
import { chargesSay } from './charges.js';
import { alike } from './item-weights.js';
import { actionSheet } from '../ui/kit.js';
import { saveCharacter } from '../app.js';
import { ITEM_TYPES, itemProblems } from './effects.js';
import { suggestForItem } from './item-rules.js';
import { FORM_NAMES, RARITIES, THEME_NAMES, asRarity, knobs, makeItem, nextDice, AIMS, CAN_AIM, makeSeveral, shift, tally, turn, verdictWords, weigh } from './item-maker.js';
import { begin, idleWords, kindPicker, ruleForm, ruleLine, whatItemHas } from './rule-form.js';

const canon = (e) => JSON.stringify(e, (_, v) => (v && typeof v === 'object' && !Array.isArray(v)
  ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, v[k]])) : v));
const button = (label, onClick, more = {}) => el('button', { type: 'button', class: 'act ghost small', onClick, ...more }, label);

/** The first look: what is sure is ticked, what the DM should read twice is not. */
export function openItem(x) {
  if (x.looked) return;
  x.looked = true;
  x.record.effects ||= suggestForItem(x.record).rules.filter((r) => r.sure).map((r) => r.effect);
}

/** Its words were changed: what they said before goes, what they say now comes, and what was written by hand stays. */
export function reread(x, before) {
  const { record } = x;
  // The weapon's own plus goes with its words. One that was never in them stays.
  const plus = (r) => plainBonus(r.kind, r.text || '') || (/^weapon\b/i.test(r.kind || '') && plusUnder(r.text) ? 0 : null);
  if (plus(before) !== plus(record)) { if (plus(record) === null) delete record.bonus; else record.bonus = plus(record); }
  if (!x.looked) return;
  const old = suggestForItem(before).rules.map((r) => r.effect);
  const now = suggestForItem(record).rules;
  const was = new Set((record.effects || []).map(canon));
  const known = new Set(old.map(canon));
  const own = (record.effects || []).filter((e) => !known.has(canon(e)));
  // A new name or a mended comma makes no new rule: each is paired with the one
  // it was, exactly, then but for name and words, then as the only one of its type.
  const bare = (r) => (e) => canon({ ...e, text: null }).replaceAll(JSON.stringify(r.name || '').slice(1, -1), '\u0000').replaceAll(`"${r.id}-`, '"\u0000-');
  const spare = new Set(old.keys());
  const partner = new Map();
  const pair = (a, b) => now.forEach((r, i) => {
    if (partner.has(i)) return;
    const j = [...spare].find((n) => a(old[n]) === b(r.effect));
    if (j !== undefined) { spare.delete(j); partner.set(i, j); }
  });
  pair(canon, canon);
  pair(bare(before), bare(record));
  now.forEach((r, i) => {
    const alike = [...spare].filter((n) => old[n].type === r.effect.type);
    if (!partner.has(i) && alike.length === 1 && now.filter((y, k) => !partner.has(k) && y.effect.type === r.effect.type).length === 1) { spare.delete(alike[0]); partner.set(i, alike[0]); }
  });
  record.effects = [...own, ...now.filter((r, i) => (partner.has(i) ? was.has(canon(old[partner.get(i)])) : r.sure)).map((r) => r.effect)];
}

/** Tick or untick. A rule that hangs on a switch or on charges brings them along. */
function put(record, effect, on, all) {
  const has = (e) => record.effects.some((y) => canon(y) === canon(e));
  if (!on) {
    const key = effect.type === 'toggle' ? `${effect.key}:` : null;
    record.effects = record.effects.filter((e) => canon(e) !== canon(effect) && !(key && String(e.requiresToggle || '').startsWith(key)));
    return;
  }
  const needs = all.filter((e) => (e.type === 'toggle' && String(effect.requiresToggle || '').startsWith(`${e.key}:`))
    || (e.type === 'resource' && effect.cost?.resource === e.name));
  for (const e of [...needs, effect]) if (!has(e)) record.effects.push(e);
}

/** Everything under the fields of an item. `at` names it for the boxes that keep their typing. */
export function itemBench(x, { draw, at }) {
  openItem(x);
  const { record } = x;
  const found = suggestForItem(record);
  const have = whatItemHas(record.effects, sources());
  const seen = new Set(found.rules.map((r) => canon(r.effect)));
  const own = record.effects.filter((e) => !seen.has(canon(e)));
  const all = [...found.rules.map((r) => r.effect), ...own];
  const box = el('div', { class: 'item-bench' });

  /* ---- what it is ---- */
  const tick = (label, on, set) => el('label', { class: 'rule-check' }, el('input', { type: 'checkbox', checked: Boolean(on), 'data-keep': `${at}:${label}`,
    onChange: (ev) => { set(ev.target.checked); draw(); } }), label);
  box.append(el('div', { class: 'item-is' }, tick('Requires attunement', record.attunement, (v) => { record.attunement = v; }),
    record.curse ? tick('The players know the curse', record.curseTold, (v) => { if (v) record.curseTold = true; else delete record.curseTold; }) : null));
  if (record.curse) {
    box.append(el('p', { class: 'fine' }, el('strong', {}, 'Curse. '), record.curse.replace(/^\**curse\**[.:]\s*/i, '')),
      el('p', { class: 'muted fine' }, record.curseTold ? 'It goes along when the item is given.' : 'It stays with you. The hero who gets the item gets neither the words nor the rules of the curse.'));
  }

  /* ---- what the sheet does ---- */
  box.append(el('h4', {}, 'What the sheet will do'),
    el('p', { class: 'muted fine' }, all.length ? 'Read from the words. Only what is ticked counts, once the item is worn, and attuned to if it asks for that.'
      : 'Nothing in the words is a rule the sheet knows. The hero sees the words. You can add a rule yourself.'));
  const row = (effect, i, r) => {
    const on = record.effects.some((e) => canon(e) === canon(effect));
    const words = ruleLine(effect, { ...have, toggles: all.filter((e) => e.type === 'toggle') });
    const idle = on ? idleWords(effect, have) : null;
    return el('div', { class: 'rule-line' },
      el('label', { class: 'rule-tick' }, el('input', { type: 'checkbox', checked: on, 'aria-label': words, 'data-keep': `${at}:rule:${canon(effect)}`,
        onChange: (ev) => { put(record, effect, ev.target.checked, all); draw(); } })),
      el('div', { class: 'rule-say' }, el('span', { class: 'rule-what' }, `${effect.curse ? 'Curse: ' : ''}${words}`),
        r ? el('small', {}, `"${r.evidence}"`) : el('small', {}, 'Written by you'),
        r && !r.sure && !on ? el('small', { class: 'is-idle' }, 'Not sure about this one. Read the sentence, and tick it if it is right') : null,
        r?.note ? el('small', { class: 'is-idle' }, r.note) : null, idle ? el('small', { class: 'is-idle' }, idle) : null),
      el('div', { class: 'btnrow' }, button('Change', () => { x.form = { effect: structuredClone(effect), before: effect, typed: {}, i }; draw(); }, { 'aria-label': `Change: ${words}` })));
  };
  const form = (key, isNew) => ruleForm(x.form, { id: `${at}:${key}`, have, isNew,
    done: (effect) => {
      const { before } = x.form;
      if (before?.curse) effect.curse = true;
      const where = before ? record.effects.findIndex((e) => canon(e) === canon(before)) : -1;
      if (where >= 0) record.effects[where] = effect; else record.effects.push(effect);
      // Another name for the charges is another name on everything that spends them.
      if (before?.type === 'resource' && before.name !== effect.name) {
        record.effects = record.effects.map((e) => (e.cost?.resource === before.name ? { ...e, cost: { ...e.cost, resource: effect.name } } : e));
      }
      x.form = null; draw();
    },
    cancel: () => { x.form = null; draw(); } });
  all.forEach((effect, i) => box.append(x.form?.i === i ? form(i, false) : row(effect, i, found.rules[i])));
  if (x.form && x.form.i === undefined) {
    box.append(x.form.effect ? form('new', true) : kindPicker((type) => { x.form = type ? begin(type, record, have) : null; draw(); }, ITEM_TYPES));
  } else box.append(el('div', { class: 'btnrow' }, button('Add a rule', () => { x.form = {}; draw(); })));
  if (found.words.length) {
    box.append(el('details', { class: 'hb-changes', 'data-keep': `${at}:words` }, el('summary', {}, `${found.words.length} more to play from the words`),
      el('ul', {}, found.words.map((w) => el('li', {}, w)))));
  }

  /* ---- how strong ---- */
  const change = (next) => { for (const k of Object.keys(record)) if (!(k in next)) delete record[k]; Object.assign(record, next); x.form = null; draw(); };
  const dials = knobs(record);
  const w = weigh(record);
  box.append(el('h4', {}, 'How strong it is'), ...verdictWords(record, w).map((line) => el('p', { class: /^Strong for/.test(line) ? 'is-warn' : 'fine' }, line)));
  box.append(w.verdict === 'words' ? '' : besides(record), forHero(record, { draw, at }));
  const often = chargesSay(record.effects);
  if (often) box.append(el('p', { class: 'fine' }, often));
  const step = (k, by) => (k.kind === 'dice' ? nextDice(k.value, by) : k.value + by);
  const can = (k, to) => to !== k.value && (k.kind === 'dice' ? Boolean(to) : to >= k.min && to <= k.max);
  if (dials.length) {
    box.append(el('div', { class: 'item-dials' }, dials.map((k) => el('div', { class: 'item-dial' }, el('span', {}, k.label),
      button('\u2212', () => change(turn(record, k.key, step(k, -1))), { 'aria-label': `${k.label}: less`, disabled: !can(k, step(k, -1)) }),
      el('strong', {}, k.kind === 'plus' ? `+${k.value}` : String(k.value)),
      button('+', () => change(turn(record, k.key, step(k, 1))), { 'aria-label': `${k.label}: more`, disabled: !can(k, step(k, 1)) })))));
  }
  box.append(el('div', { class: 'btnrow' },
    dials.length ? button('All a step weaker', () => change(shift(record, -1))) : null,
    dials.length ? button('All a step stronger', () => change(shift(record, 1))) : null,
    dials.length ? el('select', { 'aria-label': 'Turn the whole item into', onChange: (ev) => { if (ev.target.value) change(asRarity(record, ev.target.value)); } },
      el('option', { value: '' }, 'Make it...'), RARITIES.filter((r) => r !== record.rarity).map((r) => el('option', { value: r }, r))) : null),
  dials.length ? el('p', { class: 'muted fine' }, 'This turns the number in the words and in the rules together. The strength is a rough guess, not a rule.') : '');
  return box;
}

let books = null;          // the official items, with their rules

/** Three official items of about the same powers, to judge by. */
function besides(record) {
  const says = el('p', { class: 'fine' }, '');
  books ||= compendium('magic-items').catch(() => { books = null; return []; });
  books.then((all) => {
    const near = alike(record, all || []);
    if (near.length) says.textContent = `Nearest in the official book: ${near.map((b) => `${b.name} (${b.rarity.toLowerCase()})`).join(', ')}.`;
  });
  return says;
}

/** For whom it is worked out: a hero of this app, or one of two plain ones. */
const whom = { id: 'fighter', level: 5 };
let shop = null;           // the books of gear, for the weapon it is made on

/** "What it does for": hits, damage, armour class, for one hero. Filled in when the books are there. */
function forHero(record, { draw, at }) {
  const heroes = (getState().characters || []).filter((h) => (h.classes || []).length);
  const hero = heroes.find((h) => h.id === whom.id);
  const says = el('p', { class: 'fine' }, '');
  const box = el('div', { class: 'item-for' }, el('div', { class: 'btnrow' },
    el('label', { class: 'fine' }, 'What it changes in a fight for ', el('select', { 'data-keep': `${at}:whom`, 'aria-label': 'For whom', onChange: (ev) => { whom.id = ev.target.value; draw(); } },
      [...heroes.map((h) => [h.id, h.name || 'Unnamed']), ['fighter', 'a plain fighter'], ['wizard', 'a plain wizard']].map(([id, label]) => el('option', { value: id, selected: id === (hero?.id || whom.id) }, label)))),
    hero ? null : el('label', { class: 'fine' }, ' of level ', el('select', { 'data-keep': `${at}:level`, 'aria-label': 'Level', onChange: (ev) => { whom.level = Number(ev.target.value); draw(); } },
      [1, 5, 11, 17].map((n) => el('option', { value: n, selected: n === whom.level }, String(n)))))), says);
  shop ||= Promise.all([import('./item-measure.js'), compendium('equipment')]).catch(() => { shop = null; });
  shop.then((got) => {
    if (!got) return;
    const [m, equipment] = got;
    const { lines } = m.measure(record, hero || (m.SAMPLES[whom.id] || m.SAMPLES.fighter)(whom.level), { sources: sources(), equipment });
    const { not } = tally(record);
    says.textContent = `${lines.length ? `${lines.join('; ')}.` : 'No number of a fight changes.'} ${not.length || !lines.length ? 'Not measured: what is played from its words, and what is done with a button.' : ''}`.trim();
  }).catch(() => { says.textContent = 'This could not be worked out for that hero.'; });
  return box;
}

/** What stops it from being saved, in words, or null. */
export function itemWrong(x) {
  if (x.form) return 'Finish the rule you are writing first, or press Cancel on it.';
  const bad = (x.record.effects || []).flatMap((e) => itemProblems(e));
  return bad.length ? `One of its rules is not finished: ${bad[0].say}.` : null;
}

/* ------------------------------------------------------------------ */
/* making one                                                          */
/* ------------------------------------------------------------------ */

const wish = { form: '', rarity: '', theme: '', aim: '', seed: null, x: null, six: null };

/** "Make a magic item". `row(x)` draws what was made, with its bench. */
export function makerPanel({ draw, row }) {
  const choice = (label, key, options) => el('label', { class: 'field' }, label, el('select', { 'data-keep': `maker:${key}`, onChange: (ev) => { wish[key] = ev.target.value; if (key === 'form' || key === 'rarity') draw(); } },
    el('option', { value: '' }, 'Any'), options.map(([k, name]) => el('option', { value: k, selected: wish[key] === k }, name))));
  const seed = el('input', { type: 'number', inputmode: 'numeric', value: wish.seed ?? '', placeholder: 'Any', 'data-keep': 'maker:seed', onInput: (ev) => { wish.seed = ev.target.value === '' ? null : Number(ev.target.value); } });
  const make = (n) => {
    wish.x = { kind: 'magic-item', record: makeItem({ seed: n, ...asked() }), open: true };
    wish.six = null;
    draw();
  };
  // Only some kinds can be asked for as light or strong; the others do not come out near enough.
  const aims = wish.rarity !== 'Common' && (!wish.form || CAN_AIM.includes(wish.form));
  const asked = () => ({ form: wish.form || null, rarity: wish.rarity || null, theme: wish.theme || null, aim: (aims && wish.aim) || null });
  const any = () => wish.seed ?? Math.floor(Math.random() * 1e6);
  const panel = el('div', { class: 'panel rivets hb-maker' }, el('span', { class: 'lvl' }, 'Forge'), el('h3', {}, 'Make a magic item'),
    el('p', { class: 'muted' }, 'Say what you want, or leave it to chance. You get the words and the rules, and can change both before you save it.'),
    el('div', { class: 'hb-head' }, choice('What', 'form', Object.entries(FORM_NAMES)), choice('How rare', 'rarity', RARITIES.map((r) => [r, r])),
      choice('Theme', 'theme', Object.entries(THEME_NAMES)), aims ? choice('How strong', 'aim', Object.entries(AIMS)) : null, el('label', { class: 'field' }, 'Number, to get the same one again', seed)),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act', onClick: () => make(any()) }, wish.x ? 'Make another' : 'Make one'),
      button('Six different ones', () => { wish.six = makeSeveral({ seed: any(), ...asked() }); wish.x = null; draw(); })));
  if (wish.six) {
    if (wish.six.length < 6) panel.append(el('p', { class: 'muted fine' }, 'There are no more that differ in what they do.'));
    panel.append(el('div', { class: 'hb-six' }, wish.six.map((r) => el('div', { class: 'rule-line' }, el('div', { class: 'rule-say' },
      el('strong', {}, r.name), el('small', {}, `${r.kind}, ${r.rarity.toLowerCase()}`),
      el('small', {}, tally(r).counted.slice(0, 4).join('; ') || r.text.split('\n').at(-1))),
    el('div', { class: 'btnrow' }, button('Take this one', () => { wish.x = { kind: 'magic-item', record: r, open: true }; draw(); }, { 'aria-label': `Take ${r.name}` }))))));
  }
  if (wish.x) panel.append(row(wish.x), wish.x.record.made ? el('p', { class: 'muted fine' }, `Made with the number ${wish.x.record.made.seed}.`) : '');
  return panel;
}

/* ------------------------------------------------------------------ */
/* giving it out                                                       */
/* ------------------------------------------------------------------ */

const heroSave = (hero, edit) => (getState().characterId === hero.id ? saveCharacter(edit)
  : changeRecord('characters', hero, (c) => settleCharges({ inventory: structuredClone(c.inventory) }, edit(c))));

/** Into the pack of a hero, as the weapon it is to be when it could be several. */
export async function giveItem(record) {
  const heroes = await db.list('characters').catch(() => []);
  if (!heroes.length) { toast('There is no hero to give it to yet.', 'warn'); return; }
  const who = heroes.length === 1 ? heroes[0].id : await actionSheet({ title: `${record.name}: who gets it?`, actions: heroes.map((h) => ({ id: h.id, label: h.name || 'Unnamed' })) });
  const hero = heroes.find((h) => h.id === who);
  if (!hero) return;
  try {
    const [{ askMade }, { carry, packId }, equipment] = await Promise.all([import('../modes/shop/magic.js'), import('../modes/shop/stock.js'), compendium('equipment')]);
    const item = await askMade({ ...carry({ ...record, kind: 'magic', itemKind: record.kind, magical: true }), id: packId() }, { equipment, items: [record] });
    if (!item) return;
    if (!await heroSave(hero, (c) => ({ ...c, inventory: [...(c.inventory || []), item] }))) return;
    setState({ characters: await db.list('characters') });
    await logAfter('item_gained', { items: [item.name] }, { characterId: hero.id, campaignId: hero.campaignId });
    toast(`${item.name} is in the pack of ${hero.name || 'the hero'}. It counts once it is equipped${record.attunement ? ' and attuned to' : ''}.`, 'ok');
  } catch (err) { toast(notSaved(err), 'bad'); }
}

/** One item as a file, for a friend who has the app. They open it where homebrew is read. */
export async function sendItem(record) {
  const cursed = Boolean(record.curse) || (record.effects || []).some((e) => e.curse);
  const along = cursed ? await actionSheet({ title: `${record.name} has a curse. Send that along?`, actions: [
    { id: 'yes', label: 'With the curse' }, { id: 'no', label: 'Without it: the file does not say there is one' }] }) : 'yes';
  if (!along) return;
  // An item from before the app read rules gets them now, as when it is opened.
  const whole = record.effects ? record : { ...record, effects: suggestForItem(record).rules.filter((r) => r.sure).map((r) => r.effect) };
  saveJson(`${slug(record.name) || 'item'}.json`, itemFile(whole, { curse: along === 'yes' }));
  toast(`${record.name} is saved as a file. Your friend reads it in under Homebrew.`, 'ok');
}

/** A thing in a pack is a copy, so a change to the item asks after the copies. */
export async function changeCopies(before, record) {
  const isIt = (i) => (i.from ? i.from === before.id : !i.inBook && (i.magic === before.name || i.name === before.name));
  const heroes = (await db.list('characters').catch(() => [])).filter((h) => (h.inventory || []).some(isIt));
  if (!heroes.length) return;
  if (!window.confirm(`${inWords(heroes.map((h) => h.name || 'Somebody'))} ${heroes.length === 1 ? 'has' : 'have'} "${before.name}" already. Change it in the pack too?`)) return;
  const [{ madeOn }, equipment] = await Promise.all([import('../modes/shop/magic.js'), compendium('equipment')]);
  // As the forge reads it: an item from before there was a box for the plus has it in its words.
  const plus = madeOn(record, equipment)?.bonus;
  const over = (i) => {
    const { text, effects, attunementNote, ...rest } = i;
    return { ...rest, ...ruled(record), attunement: record.attunement, rarity: record.rarity, name: i.name.replace(before.name, () => record.name),
      ...(i.magic ? { magic: record.name } : {}), ...(i.base ? { bonus: plus ?? i.bonus ?? 0 } : {}), ...(record.attunement ? {} : { attuned: false }) };
  };
  for (const h of heroes) await heroSave(h, (c) => ({ ...c, inventory: (c.inventory || []).map((i) => (isIt(i) ? over(i) : i)) }));
  setState({ characters: await db.list('characters') });
  toast(`Changed for ${inWords(heroes.map((h) => h.name || 'somebody'))}`, 'ok');
}
