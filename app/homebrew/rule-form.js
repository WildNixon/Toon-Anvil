/**
 * The form for one rule: built from the `fields` of its kind in effects.js.
 *
 * The rule being written lives in `form` ({ effect, typed }) and not in the
 * boxes, so a redraw of the screen loses nothing. `have` is what a hero of this
 * subclass has to point at: pools, stances and tables, worked out by the sheet
 * itself, so a list never offers what the sheet does not know.
 *
 * A magic item's rules are written in the same form: then `have.item` is true.
 */

import { el, cap, inWords } from '../core/store.js';
import { derive } from '../core/derive.js';
import { ABILITIES, ABILITY_NAMES, CONDITIONS, SKILLS, slug, spellName } from '../core/rules2024.js';
import {
  ACTION_TYPES, EFFECT_TYPES, SUBSTITUTION_SCOPES, UNLESS, describeEffect, effectProblems, itemProblems, typeOf,
} from './effects.js';
import { settleNumbers } from './rules.js';
import { readGiven } from './item-rules.js';

const DAMAGE = ['acid', 'bludgeoning', 'cold', 'fire', 'force', 'lightning', 'necrotic', 'piercing',
  'poison', 'psychic', 'radiant', 'slashing', 'thunder'];
const pairs = (list, name = cap) => list.map((k) => [k, name(k)]);
const ABILITY = pairs(ABILITIES, (a) => ABILITY_NAMES[a] || a.toUpperCase());
const KINDS = { skill: 'Skills', save: 'Saving throws', weapon: 'Weapons', armor: 'Armour' };
const INSTRUMENTS = ['Bagpipes', 'Drum', 'Dulcimer', 'Flute', 'Horn', 'Lute', 'Lyre', 'Pan Flute', 'Shawm', 'Viol',
  'Dice', 'Dragonchess', 'Playing Cards', 'Three-Dragon Ante'];
const SPEEDS = [['walk', 'Walking'], ['fly', 'Flying'], ['climb', 'Climbing'], ['swim', 'Swimming'], ['burrow', 'Burrowing']];
const TRIGGERS = { on_hit: 'Any hit', unarmed_hit: 'A hit with an unarmed strike' };
const REACTS = { hit_by_attack: 'An attack hits you', takes_damage: 'You take damage', missed_by_attack: 'An attack misses you',
  ally_damaged: 'An ally is hurt', roll_made: 'Somebody rolls', spell_targeted: 'A spell is cast at you',
  targeted_pre_roll: 'You are attacked, before the roll', other: 'Something else' };
const ANSWERS = { halve: 'It halves the damage', dice: 'It takes dice off the damage', resist: 'It gives resistance',
  counterattack: 'It strikes back', other: 'Something else' };

const LABELS = {
  base: 'Starts from', ability: 'Ability', secondAbility: 'And a second ability', allowShield: 'A shield still counts',
  requiresNoArmor: 'Only without armour', die: 'Damage die', types: 'Types of damage', magical: 'Counts as magical',
  with: 'Use this ability', replace: 'In place of this one', scope: 'For', name: 'Name', max: 'How many',
  recharge: 'Comes back on', cost: 'It costs', save: 'The target saves with', text: 'What it does, in words',
  action: 'What it takes', conditions: 'Conditions', forcedMove: 'Feet it moves the target', aoe: 'It hits everybody in an area',
  expectedDamage: 'Damage on average', dice: 'Dice', damageType: 'Type of damage', oncePerTurn: 'Only once a turn',
  trigger: 'It counts on', range: 'Critical from', mode: 'Way of moving', value: 'Feet', kind: 'In', values: 'Which ones',
  on: 'On', natRange: 'When the d20 shows', byLevel: 'Spells by level', entries: 'Results', options: 'Ways it can stand',
  rollTable: 'Table', response: 'What it does', unless: 'When it counts', abilities: 'Only for', skills: 'Skills',
  limit: 'Up to, or down to', properties: 'Properties it gains', proficient: 'The hero counts as trained with it', nat: 'When the d20 shows at least',
  dc: 'Save DC', regain: 'How many come back', consumes: 'Using it uses it up', heals: 'Hit points it gives back', temp: 'Temporary hit points it gives', lays: 'What it gives for a time', attacks: 'Counts for', when: 'Only when, in words',
};
const labelOf = (field, kind, type) => (kind === 'rollMode' ? 'The hero rolls with' : kind === 'actionDc' ? 'Its save DC'
  : field === 'value' && type === 'ability_set' ? 'The score' : field === 'value' && !['speed_grant', 'speed_bonus'].includes(type) ? 'How much' : LABELS[field]);
const HELP = {
  max: 'A number, or level, pb (proficiency bonus), str to cha, with + - * /',
  die: 'Such as 1d8. Write 1 to leave the die as it is', dice: 'Such as 1d6',
  entries: 'One result on each line. The die has as many sides as there are lines',
  options: 'One on each line. A hero starts with the first',
  byLevel: 'One level on each line, such as 3: Magic Missile, Shield',
  natRange: 'One number, or some with a comma between them', on: 'Such as Stealth checks',
  regain: 'Dice such as 1d3. Empty means all of them', heals: 'Dice such as 2d4+2, for the hero who uses it', nat: 'Such as 20. Empty means at every hit', limit: 'Empty means no limit',
  dc: 'A number, or spell for the save DC of the hero', properties: 'Such as Finesse, Thrown', when: 'Then it is a box to tick. Such as: against undead',
  lays: 'One on each line, such as: resistance to fire damage',
  range: '19 means on 19 and 20', cost: 'Using it takes this from the pool',
};
const WIDE = new Set(['damageTypes', 'conditions', 'conditionsLower', 'scopeList', 'profValues', 'text', 'spellTable',
  'tableEntries', 'toggleOptions', 'skills', 'abilities', 'lays']);

/* ------------------------------------------------------------------ */
/* what this subclass has                                              */
/* ------------------------------------------------------------------ */

/** The same for a magic item: only what stands on the item itself. */
export function whatItemHas(effects, sources) {
  const of = (type) => effects.filter((e) => e.type === type);
  return { item: true, classPools: [], pools: of('resource').map((r) => r.name), toggles: of('toggle'), unarmoured: new Set(),
    tables: of('roll_table').map((t) => t.name),
    tools: [...(sources?.equipment?.gear || []).filter((g) => g.category === 'Tools'
      && !/^(gaming set|musical instrument|artisan)/i.test(g.name)).map((g) => g.name), ...INSTRUMENTS],
    weapons: (sources?.srdEffects?.lists?.weapons || []).map((w) => w.name), spells: new Set() };
}

/** Pools, stances, tables and spells a hero of `brew` (rules accepted) has by level 20. */
export function whatItHas(brew, sources) {
  const at20 = (homebrew, subclass) => derive({ abilities: {}, classes: brew.class
    ? [{ class: brew.class, level: 20, subclass }] : [] }, { ...sources, homebrew });
  const own = brew.features.flatMap((f) => (f.effects || []));
  const of = (type) => own.filter((e) => e.type === type);
  const base = at20([], null);
  const own20 = base.features.flatMap((f) => f.effects || []);
  return {
    classPools: base.resources.map((r) => r.name),
    pools: [...new Set([...base.resources, ...of('resource')].map((r) => r.name))],
    toggles: [...base.toggles, ...of('toggle')],
    // Each ability an armour class without armour is worked out from.
    unarmoured: new Set([...own20, ...own].filter((e) => e.type === 'ac_formula')
      .flatMap((e) => [e.ability || 'dex', e.secondAbility]).filter(Boolean)),
    tables: of('roll_table').map((t) => t.name),
    // Null while the sheet keeps no list of tools: then the form does not offer them.
    tools: Array.isArray(base.tools) ? [...(sources.equipment?.gear || []).filter((g) => g.category === 'Tools'
      && !/^(gaming set|musical instrument|artisan)/i.test(g.name)).map((g) => g.name), ...INSTRUMENTS] : null,
    weapons: (sources.srdEffects?.lists?.weapons || []).map((w) => w.name),
    spells: new Set((sources.classes || []).flatMap((c) => c.spellList || []).map((s) => s.name)),
  };
}

const stanceWords = (need, have) => {
  const [key, value] = String(need).split(':');
  const t = have.toggles.find((x) => x.key === key);
  const o = t && (t.options || []).find((x) => x.key === value);
  return t && (value === undefined || o) ? `${t.name}${o ? `: ${o.label}` : ''}` : null;
};

/** The rule in one line, with the stance it waits for. */
export function ruleLine(effect, have) {
  const when = effect.requiresToggle && stanceWords(effect.requiresToggle, have);
  return describeEffect(effect) + (when ? `, only in the stance ${when}` : '');
}

/** What the sheet does not do with this rule, in words, or null. */
export function idleWords(e, have) {
  if (!(have.item ? typeOf(e.type) : EFFECT_TYPES[e.type])) return 'This kind of rule cannot be changed here';
  if (e.requiresToggle && !stanceWords(e.requiresToggle, have)) return `It waits for a stance that this ${have.item ? 'item' : 'subclass'} does not have, so it does nothing`;
  switch (e.type) {
    case 'proficiency': {
      if (e.kind === 'tool' && have.tools) return null;
      if (!KINDS[e.kind]) return `The sheet does nothing with a ${e.kind} proficiency from homebrew. The words of the feature still say it`;
      const odd = e.kind === 'skill' ? (e.values || []).filter((v) => !SKILLS[String(v).toLowerCase()]) : [];
      return odd.length ? `The sheet has no skill called ${inWords(odd)}` : null;
    }
    case 'ability_substitution': {
      if (!(e.scope || []).includes('unarmored_defense') || have.unarmoured.has(e.replace)) return null;
      const no = `No armour class without armour here uses ${ABILITY_NAMES[e.replace] || 'that ability'}, so`;
      return `${no} ${e.scope.length > 1 ? 'for Unarmored Defense this changes nothing' : 'this changes nothing'}`;
    }
    case 'action_option': return e.cost?.resource && !have.pools.includes(e.cost.resource)
      ? `There is no pool called ${e.cost.resource}, so using it costs nothing` : null;
    case 'resource': return have.classPools.includes(e.name)
      ? `This class has ${e.name} already, so the sheet would show it twice` : null;
    case 'trigger':
      if (e.on !== 'nat_roll') return 'The sheet only acts on the d20 of an attack, so this does nothing';
      return have.tables.length ? null : 'This subclass has no table to roll on yet. Add one';
    case 'always_prepared_spells': {
      const odd = Object.values(e.byLevel || {}).flat().filter((n) => !have.spells.has(spellName(n)));
      return odd.length && have.spells.size
        ? `Not in the book that comes with the app: ${inWords(odd.slice(0, 5))}. The sheet shows only the name` : null;
    }
    default: return null;
  }
}

/* ------------------------------------------------------------------ */
/* the kinds                                                           */
/* ------------------------------------------------------------------ */

/** The list of kinds. `pick(type)` or `pick(null)` when it is called off. */
export function kindPicker(pick, types = EFFECT_TYPES) {
  return el('div', { class: 'rule-form', role: 'group', 'aria-label': 'Choose a kind of rule' },
    el('h4', {}, 'What should the sheet do?'),
    el('div', { class: 'rule-kinds' }, Object.entries(types).filter(([type]) => type !== 'narrative_only')
      .map(([type, t]) => el('button', { type: 'button', onClick: () => pick(type) }, el('strong', {}, t.label), el('small', {}, t.hint)))),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost small', onClick: () => pick(null) }, 'Cancel')));
}

/** A new rule of a kind, begun from its example and named for its feature. */
export function begin(type, feature, have) {
  const effect = { type, ...structuredClone((have.item ? typeOf(type) : EFFECT_TYPES[type]).example) };
  if ('name' in effect && !(have.item && type === 'resource')) effect.name = feature.name;
  if (type === 'action_option') effect.cost = null;
  if (type === 'action_option' || type === 'reaction_option') {
    effect.text = '';
    delete effect.range; delete effect.forcedMove;
    if (type === 'action_option') effect.save = null;
  }
  if (type === 'ability_substitution') effect.scope = ['save_dc'];
  if (type === 'resource' && !have.item) Object.assign(effect, { max: 'pb' });
  if (type === 'trigger') effect.rollTable = have.tables[0] || null;
  if (type === 'toggle') {
    // A stance is remembered by its key, so no two may share one.
    const base = slug(`${feature.id || feature.name}-stance`);
    let key = base;
    for (let n = 2; have.toggles.some((t) => t.key === key); n += 1) key = `${base}-${n}`;
    Object.assign(effect, { key, options: [{ key: 'on', label: 'On' }, { key: 'off', label: 'Off' }], default: 'on' });
  }
  return { effect, typed: {} };
}

/* ------------------------------------------------------------------ */
/* the form                                                            */
/* ------------------------------------------------------------------ */

const lines = (text) => String(text).split('\n').map((l) => l.trim()).filter(Boolean);

/** "3: Magic Missile, Shield" on each line -> { 3: [...] }, or what is wrong. */
export function readSpells(text) {
  const byLevel = {};
  for (const line of lines(text)) {
    const m = /^(?:level\s*)?(\d+)\s*[:.-]?\s+(.+)$/i.exec(line) || /^(\d+):(.+)$/.exec(line);
    if (!m || m[1] < 1 || m[1] > 20) return { wrong: `"${line.slice(0, 40)}" does not begin with a level from 1 to 20` };
    byLevel[+m[1]] = [...new Set([...(byLevel[+m[1]] || []), ...m[2].split(',').map((s) => spellName(s)).filter(Boolean)])];
  }
  return { byLevel };
}

/** "1, 2" or "1-3" -> [1, 2, 3]. What is no number stays in, to be refused. */
export function readNumbers(text) {
  const out = String(text).split(/[\s,]+|\bor\b|\band\b/i).filter(Boolean).flatMap((part) => {
    const [, from, to] = /^(\d{1,2})[-\u2013](\d{1,2})$/.exec(part) || [];
    return to >= 1 && +from <= +to ? Array.from({ length: to - from + 1 }, (_, i) => +from + i) : [Number(part)];
  });
  return [...new Set(out)].sort((a, b) => a - b);
}

/**
 * @param {object} form  { effect, typed, before } - kept by the caller
 * @param {object} o     { id, have, isNew, done(effect), cancel() }
 */
export function ruleForm(form, { id, have, isNew, done, cancel }) {
  const e = form.effect;
  const spec = have.item ? typeOf(e.type) : EFFECT_TYPES[e.type];
  const typed = form.typed;
  const slots = new Map();       // field -> { control, note }
  const box = el('form', { class: 'rule-form', novalidate: true, 'aria-label': spec.label });
  const said = el('p', { class: 'rule-live', role: 'status' });
  const idle = el('p', { class: 'is-idle fine' });

  const wrongs = () => {
    const out = new Map(Object.entries(typed.wrong || {}));
    for (const p of have.item ? itemProblems(e) : effectProblems(e)) if (!out.has(p.field)) out.set(p.field, p.say);
    if (e.type === 'toggle' && !String(e.name || '').trim()) out.set('name', 'Give it a name');
    if (e.type === 'roll_table' && !String(e.name || '').trim()) out.set('name', 'Give it a name');
    if (e.type === 'toggle' && e.options.length === 1) out.set('options', 'Write at least two ways it can stand');
    return out;
  };
  const check = () => {
    const bad = wrongs();
    for (const [field, { control, note }] of slots) {
      const say = bad.get(field);
      note.textContent = say || HELP[field] || '';
      note.className = say ? 'is-wrong' : 'muted';
      if (say) control.setAttribute('aria-invalid', 'true'); else control.removeAttribute('aria-invalid');
    }
    said.textContent = bad.size ? 'Not finished yet. See the notes beside the fields.' : ruleLine(e, have);
    idle.textContent = bad.size ? '' : idleWords(e, have) || '';
    idle.hidden = !idle.textContent;
    return bad;
  };
  const set = (field, value) => {
    if (value === undefined) delete e[field]; else e[field] = value;
    check();
  };

  const select = (options, value, onPick, attrs = {}) => {
    const known = options.some(([k]) => k === (value ?? ''));
    return el('select', { ...attrs, onChange: (ev) => onPick(ev.target.value) },
      (known ? options : [...options, [value, `${value} (not in this ${have.item ? 'item' : 'subclass'})`]])
        .map(([k, label]) => el('option', { value: k, selected: k === (value ?? '') }, label)));
  };
  const input = (attrs, onType) => el('input', { type: 'text', autocomplete: 'off', ...attrs,
    onInput: (ev) => onType(ev.target.value) });
  const number = (value, onType, attrs = {}) => input({ type: 'number', inputmode: 'numeric', value: value ?? '', ...attrs },
    (v) => onType(v === '' ? null : Number(v)));
  const checks = (options, chosen, onPick, label) => {
    const low = (v) => String(v).toLowerCase();
    const now = [...(chosen || [])];
    const extra = now.filter((v) => v !== 'chosen' && !options.some(([k]) => low(k) === low(v))).map((v) => [v, `${v} (not known)`]);
    return el('fieldset', { class: 'rule-checks' }, el('legend', { class: 'field' }, label),
      el('div', {}, [...options, ...extra].map(([k, name]) => el('label', { class: 'rule-check' },
        el('input', { type: 'checkbox', checked: now.some((v) => low(v) === low(k)), 'data-keep': `rule:${id}:${label}:${k}`,
          onChange: (ev) => {
            const rest = now.filter((v) => low(v) !== low(k) && v !== 'chosen');
            now.splice(0, now.length, ...rest, ...(ev.target.checked ? [k] : []));
            onPick([...now]);
          } }), name))));
  };
  const area = (field, text, read) => el('textarea', { rows: 5, onInput: (ev) => {
    typed[field] = ev.target.value;
    read(ev.target.value);
  } }, typed[field] ?? text);

  const profOptions = () => ({
    skill: pairs(Object.keys(SKILLS)),
    save: ABILITY,
    weapon: [['Simple weapons', 'Simple weapons'], ['Martial weapons', 'Martial weapons'], ...pairs(have.weapons)],
    tool: pairs(have.tools || []),
    armor: [['light', 'Light'], ['medium', 'Medium'], ['heavy', 'Heavy'], ['shield', 'Shields']],
  }[e.kind] || []);

  const control = (field, kind) => {
    const opt = (list, none = null, then = null) => select([...(none ? [['', none]] : []), ...list], e[field],
      (v) => { set(field, v || null); then?.(v); });
    switch (kind) {
      case 'amount': return input({ value: e[field] ?? '', autocapitalize: 'off' }, (v) => set(field, /^\s*[+-]?\d+\s*$/.test(v) ? Number(v) : v.trim() || undefined));
      case 'signed': return number(e[field], (v) => set(field, v ?? undefined));
      case 'dc': return input({ value: e[field] ?? '', autocapitalize: 'off' }, (v) => set(field, /^\s*\d+\s*$/.test(v) ? Number(v) : v.trim().toLowerCase() || undefined));
      case 'actionDc': return input({ value: e.save?.dc ?? '', autocapitalize: 'off' }, (v) => {
        typed.dc = /^\s*\d+\s*$/.test(v) ? Number(v) : v.trim().toLowerCase() || 'spell';
        if (e.save) e.save = { ...e.save, dc: typed.dc };
        check();
      });
      case 'dice?': return input({ value: e[field] ?? '', autocapitalize: 'off', spellcheck: 'false' }, (v) => set(field, v.trim() || undefined));
      case 'unless': return opt(Object.entries(UNLESS), 'Always');
      case 'attacks': return opt([['unarmed', 'Unarmed strikes only']], 'Every attack it is for');
      case 'itemRecharge': return opt([['dawn', 'Dawn, which is a long rest'], ['short', 'A short or long rest'], ['long', 'A long rest'], ['days', 'Put back by hand']]);
      case 'abilities': return checks(ABILITY, e.abilities, (v) => set('abilities', v.length ? v : undefined), 'Only for these. None ticked means all of them');
      case 'skills': return checks(pairs(Object.keys(SKILLS)), e.skills, (v) => set('skills', v), LABELS.skills);
      case 'lays': {
        const line = (x) => describeEffect(x);
        const had = e.lays?.effects || [];
        const minutes = number(e.lays?.minutes, (v) => { typed.minutes = v; give(); }, { min: 1, id: `rule:${id}:lays-lays`, 'aria-label': 'For how many minutes', 'data-keep': `rule:${id}:lays-minutes` });
        const what = el('textarea', { rows: 3, 'aria-label': 'What it gives, one on each line', 'data-keep': `rule:${id}:lays-what`,
          onInput: (ev) => { typed.lays = ev.target.value; give(); } }, typed.lays ?? had.map(line).join('\n'));
        const give = () => {
          const rows = lines(what.value);
          const kept = rows.map((r) => had.find((x) => line(x) === r)).filter(Boolean);
          const got = readGiven(rows.filter((r) => !had.some((x) => line(x) === r)).join('\n'));
          typed.wrong = got.odd.length ? { lays: `Not understood: ${inWords(got.odd)}. Write it the way a book does, such as: resistance to fire damage` } : undefined;
          const effects = [...kept, ...got.effects];
          set('lays', effects.length || typed.minutes ? { ...e.lays, minutes: typed.minutes ?? e.lays?.minutes ?? 60, effects } : undefined);
        };
        return el('div', { class: 'rule-lays' }, el('div', { class: 'rule-pair is-feet' }, minutes, el('span', {}, 'minutes')), what);
      }
      case 'number': case 'number?': return number(e[field], (v) => set(field, v ?? undefined), { min: 0 });
      case 'ability': return opt(ABILITY, e[field] ? null : 'Choose one');
      case 'ability?': return opt(ABILITY, field === 'ability' ? 'The best the hero has' : 'None');
      case 'damageType?': return opt(pairs(DAMAGE), 'The same as the weapon');
      case 'recharge': return opt([['short', 'A short or long rest'], ['long', 'A long rest']]);
      case 'actionType': return opt(Object.entries(ACTION_TYPES));
      case 'trigger': return opt(Object.entries(TRIGGERS));
      case 'reactionTrigger': return opt(Object.entries(REACTS), e[field] ? null : 'Choose one');
      case 'speedMode': return opt(SPEEDS, null, (v) => {
        const feet = slots.get('value').control;
        feet.querySelector('select').hidden = v === 'walk';
        // Nobody walks as far as they walk.
        if (v === 'walk' && e.value === 'equal') feet.querySelector('input').dispatchEvent(new Event('input'));
      });
      case 'speed': {
        const feet = number(e.value === 'equal' ? '' : e.value, (v) => { how.value = 'feet'; set('value', v ?? undefined); },
          { min: 0, id: `rule:${id}:value`, 'data-keep': `rule:${id}:value` });
        const how = select([['feet', 'feet'], ['equal', 'as far as walking']], e.value === 'equal' ? 'equal' : 'feet', (v) => {
          if (v === 'equal') feet.value = '';
          set('value', v === 'equal' ? 'equal' : Number(feet.value) || undefined);
        }, { hidden: e.mode === 'walk', 'aria-label': 'Counted how', 'data-keep': `rule:${id}:value-how` });
        return el('div', { class: 'rule-pair is-feet' }, feet, how);
      }
      case 'rollMode': return opt([['advantage', 'Advantage'], ['disadvantage', 'Disadvantage']]);
      case 'natNumbers': return input({ value: typed[field] ?? (e.natRange || [1]).join(', '), autocapitalize: 'off' }, (v) => {
        typed[field] = v;
        set(field, readNumbers(v));
      });
      case 'rollTable': return opt(have.tables.map((t) => [t, t]), have.tables.length ? 'The first there is' : 'None yet');
      case 'profKind': return select([...Object.entries(KINDS), ...(have.tools ? [['tool', 'Tools']] : [])], e.kind, (v) => {
        e.values = []; delete e.choose;
        set('kind', v);
        // Another kind is another list to choose from.
        slots.get('values').control.replaceWith(slots.get('values').control = control('values', 'profValues'));
        check();
      });
      case 'profValues': return checks(profOptions(), e.values, (v) => { if (v.length) delete e.choose; set('values', v); }, LABELS.values);
      case 'damageTypes': return checks(pairs(DAMAGE), e.types, (v) => set('types', v), LABELS.types);
      case 'conditions': return checks(pairs(CONDITIONS), e.conditions, (v) => set('conditions', v), LABELS.conditions);
      case 'conditionsLower': return checks(pairs(CONDITIONS.map((x) => x.toLowerCase())), e.conditions,
        (v) => set('conditions', v.length ? v : undefined), 'Conditions it gives');
      case 'scopeList': return checks(Object.entries(SUBSTITUTION_SCOPES), e.scope || Object.keys(SUBSTITUTION_SCOPES),
        (v) => set('scope', v), LABELS.scope);
      case 'die': case 'dice': case 'formula':
        return input({ value: e[field] ?? '', autocapitalize: 'off', spellcheck: 'false' }, (v) => set(field, v.trim()));
      case 'text': return el('textarea', { rows: 3, onInput: (ev) => set(field, ev.target.value) }, e[field] || '');
      case 'save': return select([['', 'Nothing'], ...ABILITY], e.save?.ability,
        (v) => set('save', v ? { dc: typed.dc || 'spell', ...(e.save || {}), ability: v } : null));
      case 'cost': {
        const amount = number(e.cost?.amount, (v) => { if (e.cost) { e.cost = { ...e.cost, amount: v }; check(); } },
          { min: 1, 'aria-label': 'How many it costs', 'data-keep': `rule:${id}:cost-amount`, disabled: !e.cost });
        const pool = select([['', 'Nothing'], ...have.pools.map((p) => [p, p])], e.cost?.resource, (v) => {
          amount.disabled = !v;
          if (v && !amount.value) amount.value = 1;
          set('cost', v ? { ...(e.cost || {}), resource: v, amount: Number(amount.value) } : null);
        }, { id: `rule:${id}:cost-cost`, 'data-keep': `rule:${id}:cost` });
        return el('div', { class: 'rule-pair' }, pool, amount);
      }
      case 'response': {
        const r = e.response || { kind: 'other' };
        const now = r.kind === 'reduce_damage' ? (r.halve ? 'halve' : r.resist ? 'resist' : 'dice') : r.kind;
        const dice = input({ value: r.dice || '1d6', 'aria-label': 'Dice it takes off', disabled: now !== 'dice',
          'data-keep': `rule:${id}:response-dice` }, (v) => { e.response = { kind: 'reduce_damage', dice: v.trim() }; check(); });
        return el('div', { class: 'rule-pair' }, select(Object.entries(ANSWERS), now, (v) => {
          dice.disabled = v !== 'dice';
          set('response', v === 'dice' ? { kind: 'reduce_damage', dice: dice.value } : v === 'halve' || v === 'resist'
            ? { kind: 'reduce_damage', [v]: true } : { kind: v });
        }, { id: `rule:${id}:response-response`, 'data-keep': `rule:${id}:response` }), dice);
      }
      case 'spellTable': return area(field, Object.entries(e.byLevel || {}).map(([l, n]) => `${l}: ${n.join(', ')}`).join('\n'), (text) => {
        const got = readSpells(text);
        typed.wrong = got.wrong ? { byLevel: got.wrong } : undefined;
        if (got.byLevel) { delete e.unresolved; set('byLevel', got.byLevel); } else check();
      });
      case 'tableEntries': {
        const tones = new Map((e.entries || []).map((x) => [x.text, x.tone]));
        return area(field, (e.entries || []).map((x) => x.text).join('\n'), (text) => {
          const list = lines(text);
          e.die = `d${list.length}`;
          set('entries', list.map((t, i) => ({ n: i + 1, text: t, tone: tones.get(t) || null })));
        });
      }
      case 'toggleOptions': {
        // The key is what heroes and other rules remember, so a new word for the same line keeps it.
        const had = structuredClone(form.before?.options || e.options || []);
        return area(field, (e.options || []).map((o) => o.label).join('\n'), (text) => {
          const list = lines(text);
          const used = new Set();
          const options = list.map((label, i) => {
            const old = had.find((o) => o.label === label) || (list.length === had.length ? had[i] : null);
            let key = old && !used.has(old.key) ? old.key : slug(label) || `way-${i + 1}`;
            while (used.has(key)) key += '-2';
            used.add(key);
            return { ...(old?.key === key ? old : {}), key, label };
          });
          e.default = options.some((o) => o.key === had.find((x) => x.key === form.before?.default)?.key)
            ? form.before.default : options[0]?.key;
          set('options', options);
        });
      }
      default: return input({ value: e[field] ?? '', maxlength: 120 }, (v) => set(field, v));
    }
  };

  const place = (field, kind) => {
    const key = `rule:${id}:${field}`;
    if (kind === 'boolean') {
      // Only without armour is what a rule that does not say means.
      const on = field === 'requiresNoArmor' || field === 'allowShield' ? e[field] !== false : Boolean(e[field]);
      return el('label', { class: 'rule-check' }, el('input', { type: 'checkbox', checked: on, 'data-keep': key,
        onChange: (ev) => set(field, ev.target.checked) }), LABELS[field]);
    }
    const ctl = control(field, kind);
    const note = el('small', { id: `${key}-note` });
    const slot = { control: ctl, note };
    slots.set(field, slot);
    const wide = WIDE.has(kind) ? 'is-wide' : '';
    if (ctl.matches('input, select, textarea')) {
      if (!ctl.dataset.keep) ctl.dataset.keep = key;
      ctl.id = key;
      ctl.setAttribute('aria-describedby', note.id);
      return el('div', { class: wide }, el('label', { class: 'field', for: key }, labelOf(field, kind, e.type)), ctl, note);
    }
    return el('div', { class: wide }, ctl.matches('fieldset') ? null : el('label', { class: 'field', for: ctl.querySelector('[id]').id }, LABELS[field]), ctl, note);
  };

  if (e.type === 'advantage_rule' && e.when) {   // the sheet reads one line, so the form has one
    e.on = `${e.on} ${e.when}`.trim();
    e.when = '';
  }
  const fields = el('div', { class: 'rule-fields' }, Object.entries(spec.fields).map(([f, kind]) => place(f, kind)));
  if (!spec.always && (have.toggles.length || e.requiresToggle)) {
    const waits = have.toggles.flatMap((t) => (t.options || []).map((o) => [`${t.key}:${o.key}`, `Only while ${t.name} stands on ${o.label}`]));
    fields.append(el('div', {}, el('label', { class: 'field', for: `rule:${id}:stance` }, 'When it counts'),
      select([['', 'Always'], ...waits], e.requiresToggle, (v) => set('requiresToggle', v || undefined),
        { id: `rule:${id}:stance`, 'data-keep': `rule:${id}:stance` })));
  }
  box.append(el('h4', {}, spec.label), el('p', { class: 'muted fine' }, spec.hint), fields);
  if (spec.measured) {
    box.append(el('details', { class: 'hb-changes', 'data-keep': `rule:${id}:measured` },
      el('summary', {}, 'For the balance measure only'),
      el('p', { class: 'muted fine' }, 'The sheet does not act on these. They help "Measure balance" to judge the rule.'),
      el('div', { class: 'rule-fields' }, Object.entries(spec.measured).map(([f, kind]) => place(f, kind)))));
  }
  box.append(said, idle, el('div', { class: 'btnrow' },
    el('button', { type: 'submit', class: 'act small' }, isNew ? 'Add this rule' : 'Use this rule'),
    el('button', { type: 'button', class: 'act ghost small', onClick: cancel }, 'Cancel')));
  box.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const [first] = check().keys();
    if (first) {
      const at = slots.get(first)?.control;
      const target = at?.matches('input, select, textarea') ? at : at?.querySelector('input, select');
      const fold = target?.closest('details');
      if (fold) fold.open = true;
      (target || box).focus();
      return;
    }
    done(form.before && !have.item ? settleNumbers(form.before, e) : e);
  });
  check();
  return box;
}
