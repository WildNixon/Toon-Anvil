/**
 * One small mark for each kind of thing on the record, so that a timeline can
 * be read down its edge. Drawn here, in the colour of the text beside it. A
 * mark is decoration: the words next to it always say the same.
 */

import { el } from '../../core/store.js';

const M = {
  sword: '<path d="M16.500 3.500 8 12M5 11l4 4M7 13l-3.500 3.500M16.500 3.500l-.5 3.500M16.500 3.500 13 4"/>',
  burst: '<path d="m10 2 1.900 4.900L17 5l-1.900 4.900L20 12l-4.900 1.200L16 18l-4.500-2.600L8 19l-.6-5L2 13.500l4-3.300L3.500 5.500l5 1.300z" transform="scale(.92) translate(-.4 0)"/>',
  drop: '<path d="M10 2.500c3 4 5 6.300 5 9a5 5 0 0 1-10 0c0-2.700 2-5 5-9z"/>',
  heart: '<path d="M10 16.500C5 13 3 10.500 3 7.700A3.700 3.700 0 0 1 10 6a3.700 3.700 0 0 1 7 1.700c0 2.800-2 5.300-7 8.800z"/>',
  fallen: '<path d="M10 2.500v9M6.500 8.500 10 12l3.500-3.500M3.500 16.500h13"/>',
  crown: '<path d="M3 6l3.500 3.500L10 4l3.500 5.500L17 6l-1.500 9.500h-11z"/>',
  die: '<path d="M10 2l7 4v8l-7 4-7-4V6zM10 6.500 6 13h8zM10 2v4.500M3 6l3.500 6.500M17 6l-3 7"/>',
  spark: '<path d="M10 2.500c.6 4.600 2.900 6.900 7.500 7.500-4.600.6-6.900 2.900-7.500 7.500-.6-4.600-2.900-6.900-7.500-7.500 4.600-.6 6.900-2.900 7.500-7.500z"/>',
  gem: '<path d="M6 3.500h8l3.500 4.500L10 17 2.500 8zM2.500 8h15M7.500 8 10 17l2.500-9"/>',
  coin: '<circle cx="10" cy="10" r="7"/><circle cx="10" cy="10" r="4"/>',
  bag: '<path d="M7.500 6.500h5c3 2.500 4 5 4 7 0 2-1.500 3-3.500 3H7c-2 0-3.500-1-3.500-3 0-2 1-4.500 4-7zM7.500 6.500 6 3.500h8l-1.500 3"/>',
  person: '<circle cx="10" cy="6.500" r="3.300"/><path d="M3.500 17c.5-3.700 3-5.500 6.500-5.500s6 1.800 6.500 5.500"/>',
  speech: '<path d="M3 4h14v9H9l-4 3.500V13H3z"/>',
  ribbon: '<path d="M10 2.500a4.500 4.500 0 1 1 0 9 4.500 4.500 0 0 1 0-9zM7 10.500 5.500 17.500l4.500-2.500 4.500 2.500-1.500-7"/>',
  torn: '<path d="M4 3h12v7l-3-2-3 3-3-3-3 2zM4 14l3-2 3 3 3-3 3 2v3H4z"/>',
  eye: '<path d="M2 10c4.500-6 11.500-6 16 0-4.500 6-11.500 6-16 0z"/><circle cx="10" cy="10" r="2.500"/>',
  key: '<circle cx="6.500" cy="7" r="3.500"/><path d="m9 9.500 7 7M13 13.500l2-2M15 15.500l1.500-1.500"/>',
  flag: '<path d="M5 18V3c4-1.500 6 2 11 .5v8c-5 1.500-7-2-11-.5"/>',
  fork: '<path d="M10 18v-6M10 12 4.500 6M10 12l5.500-6M4 9.500V5h4.500M16 9.500V5h-4.500"/>',
  pin: '<path d="M10 18c-4-5-5.500-7.300-5.500-9.700a5.500 5.500 0 0 1 11 0C15.500 10.700 14 13 10 18z"/><circle cx="10" cy="8.300" r="2"/>',
  quill: '<path d="M4 17.500C6 9 10 4 17 2.500 16.500 9 13 13 6.500 13.500M9.500 9.500 4 17.500"/>',
  moon: '<path d="M15.500 12.500A7 7 0 1 1 8.500 3a6 6 0 0 0 7 9.500z"/>',
  sun: '<circle cx="10" cy="10" r="3.500"/><path d="M10 2v2.500M10 15.500V18M2 10h2.500M15.500 10H18M4.300 4.300 6 6M14 14l1.700 1.700M15.700 4.300 14 6M6 14l-1.700 1.700"/>',
  up: '<path d="M10 17V4M4.500 9.500 10 4l5.500 5.500"/>',
  bell: '<path d="M4 14.500c1.500-1.500 1.500-3 1.500-5a4.500 4.500 0 0 1 9 0c0 2 0 3.500 1.500 5zM8.500 17h3M10 5V3"/>',
  glass: '<path d="M5 2.500h10M5 17.500h10M6 2.500c0 4 4 5 4 7.500s-4 3.500-4 7.500M14 2.500c0 4-4 5-4 7.500s4 3.500 4 7.500"/>',
  haze: '<path d="M3 6.500c2.300-2 4.700 2 7 0s4.700-2 7 0M3 11c2.300-2 4.700 2 7 0s4.700-2 7 0M3 15.500c2.300-2 4.700 2 7 0s4.700-2 7 0"/>',
};

const OF = {
  session_start: 'bell', session_end: 'bell', level_up: 'up', deed_awarded: 'crown', feature_gained: 'up',
  rest_short: 'moon', rest_long: 'moon', inspiration_gained: 'spark', inspiration_spent: 'spark',
  encounter_start: 'sword', encounter_end: 'sword', initiative: 'die', roll: 'die', attack: 'sword',
  crit: 'burst', fumble: 'torn', damage_dealt: 'sword', damage_taken: 'drop', healed: 'heart',
  kill: 'crown', downed: 'fallen', death_save: 'glass', spell_cast: 'spark', resource_spent: 'gem',
  condition_gained: 'haze', condition_cleared: 'haze', concentration_broken: 'haze', concentration_back: 'haze',
  magic_converted: 'gem',
  effect_given: 'spark', effect_gained: 'spark', effect_ended: 'haze', effect_back: 'spark',
  homebrew_trigger: 'spark', turn_done: 'glass', save_rolled: 'die', reaction_called: 'burst', stepped: 'glass', readied: 'glass', ready_goes: 'burst', attack_damage: 'sword', hit_told: 'sword',
  purchase: 'coin', sale: 'coin', haggle: 'speech', gold_change: 'coin', item_gained: 'bag', item_known: 'bag', item_lost: 'bag',
  attuned: 'gem',
  npc_met: 'person', npc_relationship: 'person', dialogue_beat: 'speech', choice_made: 'fork',
  promise_made: 'ribbon', promise_kept: 'ribbon', promise_broken: 'torn', secret_learned: 'eye',
  secret_used: 'key', quest_step: 'flag', quest_complete: 'flag', location_visited: 'pin',
  journal: 'quill', day_advanced: 'sun', clock_advanced: 'glass', faction_standing: 'flag',
  region_moved: 'pin', campaign_founded: 'flag', section_filed: 'quill', price_changed: 'coin', note_shown: 'eye',
};

/** The mark for an event type, as an <svg>. */
export function mark(type, { size = 18 } = {}) {
  const box = document.createElement('template');
  box.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" width="${Number(size)}" height="${Number(size)}" `
    + 'fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" '
    + `class="mark" aria-hidden="true">${M[OF[type]] || M.quill}</svg>`;
  return box.content.firstChild;
}

/* ---------- on a phone (chronicle/phone.js, rp/phone.js) ---------- */

/** What an open thread is opened by, so that it wears the same mark. */
export const THREAD_MARK = { promise: 'promise_made', secret: 'secret_learned', quest: 'quest_step', rumour: 'dialogue_beat', npc: 'npc_met' };
const LIKE = { rumour_heard: 'dialogue_beat', social_end: 'dialogue_beat', word: 'dialogue_beat', quest_state: 'quest_step', traded: 'gold_change',
  item_used: 'item_gained', making_begun: 'item_gained', making_done: 'item_gained', session_answer: 'session_start' };
/** The mark in its plate. The plate has a shape for each kind of thing, so the colour is never all there is. */
export const plate = (type, cat = 'rp') => el('span', { class: 'mark-disc s-plate', 'data-cat': cat, 'aria-hidden': 'true' }, mark(LIKE[type] || type, { size: 18 }));

const onDay = (ts) => (ts ? new Date(ts).toLocaleDateString([], { day: 'numeric', month: 'short' }) : '');
/** What a loose end says: what it is about, and under it which kind it is and since when. */
export function endWords({ kind, key, payload: p = {}, summary, since }) {
  const [what, more] = {
    promise: [p.what || summary, p.to ? `A promise to ${p.to}` : 'A promise'],
    secret: [p.what || summary, p.from ? `A secret, from ${p.from}` : 'A secret'],
    quest: [p.quest || summary, p.step ? `A quest: ${p.step}` : 'A quest'],
    rumour: [p.what || summary, 'A rumour'],
    npc: [key, 'Met once, and not since'],
  }[kind] || [summary, kind];
  return [what, [more, onDay(since)].filter(Boolean).join(', ')];
}
/** One of them in a list. With `onClick` it is a button. */
export function endRow(t, onClick = null) {
  const [what, more] = endWords(t);
  return el('li', {}, el(onClick ? 'button' : 'div', { class: 'f-row', 'data-end': t.kind, ...(onClick ? { type: 'button', 'aria-haspopup': 'dialog', 'data-keep': `end:${t.kind}:${t.key}`, onClick } : {}) },
    plate(THREAD_MARK[t.kind], t.kind), el('span', { class: 'f-row-words' }, el('strong', {}, what), el('small', {}, more))));
}
