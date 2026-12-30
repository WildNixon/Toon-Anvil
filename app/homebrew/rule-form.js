/**
 * The form for one rule: built from the `fields` of its kind in effects.js.
 *
 * The rule being written lives in `form` ({ effect, typed }) and not in the
 * boxes, so a redraw of the screen loses nothing. `have` is what a hero of this
 * subclass has to point at: pools, stances and tables, worked out by the sheet
 * itself, so a list never offers what the sheet does not know.
 */

import { el, cap, inWords } from '../core/store.js';
import { derive } from '../core/derive.js';
import { ABILITIES, ABILITY_NAMES, CONDITIONS, SKILLS, slug, spellName } from '../core/rules2024.js';
import {
  ACTION_TYPES, EFFECT_TYPES, HELP_GIVES, HELP_LASTS, HELP_WHEN, SELF_GIVES, SELF_WHEN, SUBSTITUTION_SCOPES, UNLESS_WORN, WEAPONS_FOR, describeEffect, effectProblems,
} from './effects.js';
import { settleNumbers } from './rules.js';
import { helpPlays } from '../sim/executable.js';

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
  requiresNoArmor: 'Only without armour', needsArmor: 'Only while armour is worn', die: 'Damage die', types: 'Types of damage', magical: 'Counts as magical',
  with: 'Use this ability', replace: 'In place of this one', scope: 'For', name: 'Name', max: 'How many',
  recharge: 'Comes back on', cost: 'It costs', save: 'The target saves with', text: 'What it does, in words',
  action: 'What it takes', conditions: 'Conditions', forcedMove: 'Feet it moves the target', aoe: 'It hits everybody in an area',
  expectedDamage: 'Damage on average', dice: 'Dice', damageType: 'Type of damage', oncePerTurn: 'Only once a turn',
  trigger: 'It counts on', range: 'Critical from', mode: 'Way of moving', value: 'Feet', kind: 'In', values: 'Which ones',
  on: 'On', natRange: 'When the d20 shows', byLevel: 'Spells by level', entries: 'Results', options: 'Ways it can stand',
  rollTable: 'Table', response: 'What it does', replaces: 'In place of the pool of that name that the class has',
  gives: 'What the friends get', amount: 'How much', to: 'How many friends', feet: 'Within this many feet', when: 'When it happens', lasts: 'How long it lasts',
  react: "It takes the hero's Reaction", once: 'Only on the first hit of each turn', self: 'The hero gets it too', conc: 'Only while the hero concentrates on it',
  endsOnRest: 'It lasts a short time only, and a rest ends it',
  abilities: 'Only these saves. None ticked means all', weapons: 'For', unless: 'Only when', count: 'How many skills',
};
const labelOf = (field, kind, type) => (kind === 'rollMode' ? 'The hero rolls with'
  : type === 'self_help' && field === 'gives' ? 'What the hero gets' : type === 'self_help' && field === 'once' ? 'At most once a turn'
  : field === 'value' && type === 'ability_set' ? 'The score'
    : field === 'value' && type === 'extra_attacks' ? 'Attacks'
      : field === 'value' && /_bonus$|^spell_dc$/.test(type) ? (type === 'speed_bonus' ? 'Feet' : 'How much') : LABELS[field]);
const HELP = {
  max: 'A number, or level, pb (proficiency bonus), str to cha, with + - * /',
  die: 'Such as 1d8. Write 1 to leave the die as it is', dice: 'Such as 1d6',
  entries: 'One result on each line. The die has as many sides as there are lines',
  options: 'One on each line. A hero starts with the first',
  byLevel: 'One level on each line, such as 3: Magic Missile, Shield',
  natRange: 'One number, or some with a comma between them', on: 'Such as Stealth checks',
  amount: 'Such as 1d6 + cha. For a number that grows: 1d8, 10: 1d10, 18: 1d12', to: 'A number, a sum such as pb, or the word all',
  range: '19 means on 19 and 20', cost: 'Using it takes this from the pool',
};
/** [[3, '1d8'], [10, '1d10']] as it is typed, "1d8, 10: 1d10", and back. */
export const growsWords = (v) => (Array.isArray(v) ? v.map(([l, n], i) => (i ? `${l}: ${n}` : n)).join(', ') : v ?? '');
export function readGrows(text, first = 1) {
  const parts = String(text).split(',').map((s) => s.trim()).filter(Boolean);
  if (parts.length < 2) return parts[0];
  return parts.map((p, i) => { const m = /^(?:level )?(\d{1,2})\s*:\s*(.+)$/i.exec(p); return m ? [Number(m[1]), m[2]] : [i ? NaN : first, p]; });
}
const WIDE = new Set(['damageTypes', 'abilities', 'conditions', 'conditionsLower', 'scopeList', 'profValues', 'text', 'spellTable',
  'tableEntries', 'toggleOptions']);

/* ------------------------------------------------------------------ */
/* what this subclass has                                              */
/* ------------------------------------------------------------------ */

/** Pools, stances, tables and spells a hero of `brew` (rules accepted) has by level 20. */
export function whatItHas(brew, sources) {
  const at20 = (homebrew, subclass) => derive({ abilities: {}, classes: brew.class
    ? [{ class: brew.class, level: 20, subclass }] : [] }, { ...sources, homebrew });
  const own = brew.features.flatMap((f) => (f.effects || []));
  const of = (type) => own.filter((e) => e.type === type);
  const base = at20([], null);
  const own20 = base.features.flatMap((f) => f.effects || []);
  return {
    // What a class of the table's own has by level.
    columns: (sources.classes || []).find((c) => c.id === brew.class)?.columns || [],
    classPools: base.resources.map((r) => r.name),
    // Does its class ask for a saving throw anywhere?
    saveDc: base.saveDcs.length > 0,
    slots: Boolean(base.spellcasting),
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
  if (!EFFECT_TYPES[e.type] || (e.type === 'choice' && e.from !== 'expertise')) return 'This kind of rule cannot be changed here';
  if (e.requiresToggle && !stanceWords(e.requiresToggle, have)) return `It waits for a stance that this ${have.called || 'subclass'} does not have, so it does nothing`;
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
    case 'damage_rider': return e.cost?.slot && !have.slots ? 'This class has no spell slots of its own, so only a hero with another class can pay for it' : e.cost?.resource && !have.pools.includes(e.cost.resource)
      ? `There is no pool called ${e.cost.resource}, so on the sheet it costs nothing, and in the test fights it never happens` : null;
    case 'hit_effect': case 'self_help': return e.cost?.resource && !have.pools.includes(e.cost.resource)
      ? `There is no pool called ${e.cost.resource}, so on the sheet it costs nothing, and in the test fights it never happens`
      : e.type === 'hit_effect' && !have.saveDc && (e.save?.dc ?? 'spell') === 'spell' ? 'This class has no save DC of its own, so the sheet leaves the DC to the DM' : null;
    case 'spell_dc': return have.saveDc ? null : 'This class has no save DC of its own, so it counts only where the hero gets spells of this class';
    case 'toggle': return e.cost?.resource && !have.pools.includes(e.cost.resource) ? `There is no pool called ${e.cost.resource}, so on the sheet it costs nothing, and in the test fights nobody enters it`
      : (e.cost || e.action) && !e.endsOnRest ? 'In the test fights nobody enters a stance that no rest ends. The sheet has it all the same' : null;
    case 'resource': return have.classPools.includes(e.name) && !e.replaces
      ? `This class has ${e.name} already, so the sheet would show it twice` : e.replaces && !have.classPools.includes(e.name)
      ? `This class has no pool called ${e.name}, so it is a new one` : null;
    case 'trigger':
      if (e.on !== 'nat_roll') return 'The sheet only acts on the d20 of an attack, so this does nothing';
      return have.tables.length ? null : 'This subclass has no table to roll on yet. Add one';
    case 'always_prepared_spells': {
      const odd = Object.values(e.byLevel || {}).flat().filter((n) => !have.spells.has(spellName(n)));
      return odd.length && have.spells.size
        ? `Not in the book that comes with the app: ${inWords(odd.slice(0, 5))}. The sheet shows only the name` : null;
    }
    case 'friend_help': {
      const only = 'The sheet does nothing with it. It counts in the test fights of "Measure balance" and "Balance all"';
      if (e.gives === 'move') return 'The test fights have no map, so a move counts for nothing there, and the sheet does nothing with it';
      return e.cost?.resource && !have.pools.includes(e.cost.resource) ? `There is no pool called ${e.cost.resource}, so in the test fights it never happens` : only;
    }
    default: return null;
  }
}

/* ------------------------------------------------------------------ */
/* the kinds                                                           */
/* ------------------------------------------------------------------ */

/** The list of kinds, or only `kinds` of them. `pick(type)` or `pick(null)` when it is called off. */
export function kindPicker(pick, kinds = null) {
  return el('div', { class: 'rule-form', role: 'group', 'aria-label': 'Choose a kind of rule' },
    el('h4', {}, 'What should the sheet do?'),
    el('div', { class: 'rule-kinds' }, Object.entries(EFFECT_TYPES).filter(([type]) => type !== 'narrative_only' && (!kinds || kinds.includes(type)))
      .map(([type, t]) => el('button', { type: 'button', onClick: () => pick(type) }, el('strong', {}, t.label), el('small', {}, t.hint)))),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost small', onClick: () => pick(null) }, 'Cancel')));
}

/** A new rule of a kind, begun from its example and named for its feature. */
export function begin(type, feature, have) {
  const effect = { type, ...structuredClone(EFFECT_TYPES[type].example) };
  if ('name' in effect) effect.name = feature.name;
  if (type === 'action_option') effect.cost = null;
  if (type === 'action_option' || type === 'reaction_option') {
    effect.text = '';
    delete effect.range; delete effect.forcedMove;
    if (type === 'action_option') effect.save = null;
  }
  // Two features that ask the same are two questions.
  if (type === 'choice') Object.assign(effect, { key: `expertise-${slug(feature.id || feature.name)}`, name: 'Expertise', count: [[Number(feature.level) || 1, 2]] });
  if (type === 'ability_substitution') effect.scope = ['save_dc'];
  if (type === 'resource') Object.assign(effect, { max: 'pb' });
  if (type === 'trigger') effect.rollTable = have.tables[0] || null;
  if (type === 'toggle') {
    // A stance is remembered by its key, so no two may share one.
    const base = slug(`${feature.id || feature.name}-stance`);
    let key = base;
    for (let n = 2; have.toggles.some((t) => t.key === key); n += 1) key = `${base}-${n}`;
    Object.assign(effect, { key, options: [{ key: 'off', label: 'Off' }, { key: 'on', label: 'On' }], default: 'off' });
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
  const spec = EFFECT_TYPES[e.type];
  const asked = (have.thing && spec.thing) || spec.fields;     // a thing of the DM's own takes plain numbers (core/items.js)
  const typed = form.typed;
  const slots = new Map();       // field -> { control, note }
  const box = el('form', { class: 'rule-form', novalidate: true, 'aria-label': spec.label });
  const said = el('p', { class: 'rule-live', role: 'status' });
  const idle = el('p', { class: 'is-idle fine' });

  /** The columns of the class that this field may name. */
  const columnHelp = (field) => {
    const some = (have.columns || []).filter((c) => (field === 'max' || (field === 'value' && asked.value === 'formula') ? c.kind === 'number' : /^dic?e$/.test(field) && c.kind === 'die')).map((c) => c.key);
    return some.length ? `Of this class: ${some.join(', ')}` : '';
  };
  const wrongs = () => {
    const out = new Map(Object.entries(typed.wrong || {}));
    for (const p of effectProblems(e, have.columns)) if (!out.has(p.field)) out.set(p.field, p.say);
    if (e.type === 'toggle' && !String(e.name || '').trim()) out.set('name', 'Give it a name');
    if (e.type === 'roll_table' && !String(e.name || '').trim()) out.set('name', 'Give it a name');
    if (e.type === 'toggle' && e.options.length === 1) out.set('options', 'Write at least two ways it can stand');
    return out;
  };
  const check = () => {
    const bad = wrongs();
    for (const [field, { control, note }] of slots) {
      const say = bad.get(field);
      note.textContent = say || [field === 'value' && asked.value === 'formula' ? HELP.max : HELP[field], columnHelp(field)].filter(Boolean).join('. ') || '';
      note.className = say ? 'is-wrong' : 'muted';
      if (say) control.setAttribute('aria-invalid', 'true'); else control.removeAttribute('aria-invalid');
    }
    // Types of damage are asked where Resistance is given, and nowhere else.
    if (e.type === 'friend_help') { const types = slots.get('types')?.control.parentElement; if (types) types.hidden = e.gives !== 'half' && e.when !== 'hurt';
      const only = slots.get('abilities')?.control.parentElement; if (only) only.hidden = e.gives !== 'sure';
      const once = said.closest('.rule-form')?.querySelector(`[data-keep="rule:${id}:once"]`)?.closest('label');
      if (once) once.hidden = e.when !== 'hit' && e.gives !== 'damage';
      // What no fight plays at that moment cannot be chosen, but for what stands there already.
      for (const o of slots.get('when')?.control.querySelectorAll('option') || []) o.disabled = e.gives !== 'move' && !helpPlays({ ...e, when: o.value }) && o.value !== e.when; }
    // Only what comes of a blow can come twice in one turn.
    if (e.type === 'self_help') { const once = said.closest('.rule-form')?.querySelector(`[data-keep="rule:${id}:once"]`)?.closest('label'); if (once) once.hidden = !/^(?:hit|kill)$/.test(e.when); }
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
      (known ? options : [...options, [value, `${value} (not in this ${have.called || 'subclass'})`]])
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
      case 'number': case 'number?': return number(e[field], (v) => set(field, v ?? undefined), { min: 0 });
      case 'picks': return number(e.count?.at(-1)[1], (v) => { delete e.only; set('count', [[e.count?.[0][0] || 1, v]]); }, { min: 1 });
      case 'ability': return opt(ABILITY, e[field] ? null : 'Choose one');
      case 'ability?': return opt(ABILITY, field === 'ability' ? 'The best the hero has' : 'None');
      case 'damageType?': return opt(pairs(DAMAGE), 'The same as the weapon');
      case 'recharge': return opt([['short', 'A short or long rest'], ['long', 'A long rest']]);
      case 'helpGives': return opt(Object.entries(HELP_GIVES));
      case 'selfGives': return opt(Object.entries(SELF_GIVES));
      case 'selfWhen': return opt(Object.entries(SELF_WHEN));
      case 'helpWhen': return opt(Object.entries(HELP_WHEN));
      case 'helpLasts': return select([['', 'As usual for it'], ...Object.entries(HELP_LASTS)], e.lasts, (v) => set('lasts', v || undefined));
      case 'helpTo': return input({ value: e.to ?? '', autocapitalize: 'off' }, (v) => set('to', /^\d+$/.test(v.trim()) ? Number(v) : /^all$/i.test(v.trim()) ? 'all' : v.trim() || undefined));
      case 'grows': return input({ value: growsWords(e[field]), autocapitalize: 'off', spellcheck: 'false' }, (v) => set(field, readGrows(v, Array.isArray(form.before?.[field]) ? form.before[field][0][0] : 1)));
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
        return input({ value: e[field] ?? '', autocapitalize: 'off', spellcheck: 'false' }, (v) => set(field, field === 'value' && /^\d+$/.test(v.trim()) ? Number(v) : v.trim()));
      case 'weaponsFor': return select(Object.entries(WEAPONS_FOR), e.weapons, (v) => set('weapons', v || undefined));
      case 'unlessWorn': return select([['', 'Always'], ...Object.entries(UNLESS_WORN).map(([k, name]) => [k, cap(name)])], e.unless, (v) => set('unless', v || undefined));
      case 'abilities': return checks(ABILITY, e.abilities, (v) => set('abilities', v.length ? v : undefined), LABELS.abilities);
      case 'text': return el('textarea', { rows: 3, onInput: (ev) => set(field, ev.target.value) }, e[field] || '');
      case 'save': return select([['', 'Nothing'], ...ABILITY], e.save?.ability,
        (v) => set('save', v ? { dc: 'spell', ...(e.save || {}), ability: v } : null));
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
      case 'costOrSlot': {
        // A pool and how much of it, or a spell slot and its level.
        const SLOT = ' slot';
        const amount = number(e.cost?.slot ?? e.cost?.amount, (v) => { if (e.cost) { e.cost = e.cost.slot !== undefined ? { slot: v } : { ...e.cost, amount: v }; check(); } },
          { min: 1, 'data-keep': `rule:${id}:cost-amount`, disabled: !e.cost });
        const name = () => amount.setAttribute('aria-label', e.cost?.slot !== undefined ? 'The lowest level of the slot' : 'How many it costs');
        const pool = select([['', 'Nothing'], ...have.pools.map((p) => [p, p]), [SLOT, 'A spell slot of this level or higher']], e.cost?.slot !== undefined ? SLOT : e.cost?.resource, (v) => {
          amount.disabled = !v;
          if (v && !amount.value) amount.value = 1;
          set('cost', v === SLOT ? { slot: Number(amount.value) } : v ? { resource: v, amount: Number(amount.value) } : undefined);
          name();
        }, { id: `rule:${id}:cost-cost`, 'data-keep': `rule:${id}:cost` });
        name();
        return el('div', { class: 'rule-pair' }, pool, amount);
      }
      case 'stanceAction': return select([['', 'Nothing is said'], ['bonus', 'A Bonus Action'], ['action', 'An action'], ['magic', 'A Magic action'], ['free', 'Nothing']], e.action, (v) => set('action', v || undefined));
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
  const fields = el('div', { class: 'rule-fields' }, Object.entries(asked).map(([f, kind]) => place(f, kind)));
  if (!spec.always && (have.toggles.length || e.requiresToggle)) {
    const waits = have.toggles.flatMap((t) => (t.options || []).map((o) => [`${t.key}:${o.key}`, `Only while ${t.name} stands on ${o.label}`]));
    fields.append(el('div', {}, el('label', { class: 'field', for: `rule:${id}:when` }, 'When it counts'),
      select([['', 'Always'], ...waits], e.requiresToggle, (v) => set('requiresToggle', v || undefined),
        { id: `rule:${id}:when`, 'data-keep': `rule:${id}:when` })));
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
    done(form.before ? settleNumbers(form.before, e) : e);
  });
  check();
  return box;
}
