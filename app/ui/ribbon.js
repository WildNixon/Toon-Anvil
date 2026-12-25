/**
 * The hero ribbon - your character, on every screen that is about them.
 *
 * A sticky strip under the top bar: name, class, an HP bar with quick
 * damage/heal, AC, conditions, and a switcher so changing characters stops
 * being a trip to Build. It replaces the old text-only corner readout.
 *
 * Two deliberate quiet rules:
 *
 *   - The adjust buttons are "−" and "+" with aria-labels, NEVER the words
 *     Damage/Heal. The UI tests find buttons by their visible text and the
 *     ribbon sits before <main> in the document; a ribbon button named
 *     "Damage" would be found first and the tests would drive the wrong one.
 *     Condition chips are spans for the same reason.
 *
 *   - Damage here goes through the SAME shell adjustHp as the sheet's Damage
 *     button, so the two can never disagree about what 7 damage does.
 */

import { getState, watch, el, keeping } from '../core/store.js';
import { soundButton } from './soundtoggle.js';
import { classOf, crest, otherClasses } from './classes.js';

let host = null;
let deps = null;

/** Which modes show the ribbon - passed in from the shell's MODES table. */
let ribbonModes = new Set();

// What the bar showed last time, so THIS render can tell a hit from a heal
// from a redraw. Module-level because the ribbon renders twice per adjust
// (the character lands, then the derived sheet): one latch, one flash.
let last = { id: null, hp: null, max: null };

/**
 * What kind of damage, offered only to somebody it makes a difference to:
 * the types this character resists, ignores or is weak to, and what each does. Null for
 * everybody else, whose two-tap hit stays two taps.
 */
export function damageKind(derived, keep) {
  const immune = derived.immunities || [];
  const half = (derived.resistances || []).filter((t) => !immune.includes(t));
  const weak = (derived.vulnerabilities || []).filter((t) => !immune.includes(t) && !half.includes(t));
  if (!immune.length && !half.length && !weak.length) return null;
  return el('select', {
    'aria-label': 'Damage type', 'data-keep': keep,
  // Short on purpose: the ribbon's row on a phone has the room of one word.
  }, el('option', { value: '' }, 'any other'),
  ...half.map((t) => el('option', { value: t }, `${t}, half`)),
  ...weak.map((t) => el('option', { value: t }, `${t}, double`)),
  ...immune.map((t) => el('option', { value: t }, `${t}, none`)));
}

let used = null;     // the last typed number that was used up: { mult, at }

export function mount(hostEl, dependencies) {
  host = hostEl;
  deps = dependencies;
  ribbonModes = new Set(dependencies.ribbonModes || []);
  for (const key of ['character', 'derived', 'characters', 'mode', 'dataSource']) {
    watch(key, render);
  }
  render();
}

export function refresh() { render(); }

function render() { if (host) keeping(host, paint); }

function paint() {
  const { character, derived, characters, mode, dataSource, ephemeral } = getState();

  if (!ribbonModes.has(mode)) {
    host.hidden = true;
    return;
  }
  host.hidden = false;
  host.innerHTML = '';

  const src = ephemeral ? 'sandbox'
    : dataSource === 'server' ? 'shared' : 'this device';

  /* -------- identity (keeps the #who id: tests and tools read it) ---- */
  const who = el('div', { class: 'rb-who', id: 'who' });
  const hero = el('div', { class: 'rb-hero' });
  if (character) {
    const mine = classOf(character);
    if (mine) hero.append(crest(mine, { size: 32 }));
    // Pictures only: the line under the name already says every class.
    who.append(el('strong', {}, character.name || 'Unnamed',
      ...otherClasses(character).map((id) => crest(id, { size: 18 }))));
    who.append(el('span', { class: 'rb-line' },
      `${deps.describeClasses(character)} · ${src}`));
  } else {
    who.append(el('strong', {}, 'No character'));
    who.append(el('span', { class: 'rb-line' }, `Storage: ${src}`));
  }
  hero.append(who);
  if (character && (characters || []).length > 1) hero.append(switcher(characters, character));
  host.append(hero);

  if (!character || !derived) {
    host.append(el('button', {
      class: 'rb-ac', style: 'cursor:pointer',
      onClick: () => deps.go('build'),
    }, 'Create a character'));
    host.append(el('span', { class: 'rb-spacer' }));
    appendTry(ephemeral);
    return;
  }

  /* -------- hit points --------------------------------------------- */
  const hp = derived.hp;
  const frac = hp.max ? Math.max(0, Math.min(1, hp.current / hp.max)) : 0;
  const tempFrac = hp.max ? Math.min(1, (hp.temp || 0) / hp.max) : 0;

  // The juice. A hit washes the bar red and a heal green, once; the bar
  // itself slides from where it was. Both live on the ribbon (outside
  // <main>) and are motion only - the number beside the bar is still the
  // meaning, so reduced-motion loses nothing but the slide.
  const prev = last;
  last = { id: character.id, hp: hp.current, max: hp.max };
  const moved = prev.id === character.id && prev.hp !== null && prev.hp !== hp.current;
  if (moved) {
    const cls = hp.current < prev.hp ? 'rb-hit' : 'rb-heal';
    // Only a MOVE touches the wash classes: the ribbon also re-renders for
    // reasons that are not vitals (the roster, the mode), and clearing the
    // wash on those would cut it short or race it away before it showed.
    host.classList.remove('rb-hit', 'rb-heal');
    // Force a style flush so re-adding the class restarts the animation.
    void host.offsetWidth;
    host.classList.add(cls);
    const clear = () => host.classList.remove(cls);
    host.addEventListener('animationend', clear, { once: true });
    setTimeout(clear, 700);
  }
  // Persistent states, as classes: bloodied is half or less, down is zero.
  host.classList.toggle('rb-bloodied', hp.current > 0 && hp.current <= (hp.max || 0) / 2);
  host.classList.toggle('rb-down', hp.max > 0 && hp.current === 0);

  const bar = el('div', { class: 'hpbar', title: 'Hit points' });
  const fill = el('div', { class: 'fill', style: `width:${(frac * 100).toFixed(1)}%` });
  if (moved && prev.max) {
    // Start from the old width, flush, then let the CSS transition carry it.
    const was = Math.max(0, Math.min(1, prev.hp / prev.max));
    fill.style.width = `${(was * 100).toFixed(1)}%`;
    requestAnimationFrame(() => { fill.style.width = `${(frac * 100).toFixed(1)}%`; });
  }
  bar.append(fill);
  if (tempFrac > 0) {
    bar.append(el('div', {
      class: 'temp',
      style: `left:${(frac * 100).toFixed(1)}%;width:${(tempFrac * 100).toFixed(1)}%`,
    }));
  }
  const hpWrap = el('div', { class: 'rb-hp' });
  hpWrap.append(bar);
  hpWrap.append(el('span', { class: 'rb-num' },
    `${hp.current}/${hp.max}${hp.temp ? ` +${hp.temp}` : ''}`));
  hpWrap.append(el('span', { class: 'rb-ac' }, `AC ${derived.ac}`));
  host.append(hpWrap);

  /* -------- quick adjust ------------------------------------------- */
  const amount = el('input', {
    type: 'number', value: '1', min: '1', 'aria-label': 'Amount',
    'data-keep': `ribbon:${character.id}`,
  });
  const kind = damageKind(derived, `ribbon-kind:${character.id}`);
  amount.addEventListener('input', () => { used = null; });
  const adjust = async (mult) => {
    const n = Math.abs(Number(amount.value) || 0);
    if (!n) return;
    // Tap by tap, 1 at a time, is how this is used. A bounce after a typed
    // number is not one more.
    if (n === 1 && used?.mult === mult && performance.now() - used.at < 450) return;
    used = n === 1 ? null : { mult, at: performance.now() };
    amount.value = '1';
    const type = (mult < 0 && kind?.value) || null;
    if (kind) kind.value = '';
    await deps.adjustHp(mult * n, type, `ribbon:${character.id}`);
    // Modes render once; the store changing does not repaint them. The shell
    // re-renders the ones that display vitals - and only those, so a heal
    // never wipes a half-typed form in the Market or Roleplay.
    deps.rerenderVitals();
  };
  const row = el('div', { class: 'rb-adjust' });
  row.append(amount);
  if (kind) row.append(kind);
  row.append(el('button', {
    'aria-label': 'Damage', title: 'Damage', onClick: () => adjust(-1),
  }, '−'));
  row.append(el('button', {
    'aria-label': 'Heal', title: 'Heal', onClick: () => adjust(+1),
  }, '+'));
  host.append(row);

  /* -------- conditions (spans, never buttons) ----------------------- */
  const conditions = [...(derived.conditions || []),
    ...(derived.exhaustion ? [`Exhaustion ${derived.exhaustion}`] : [])];
  if (conditions.length) {
    const wrap = el('div', { class: 'rb-conds' });
    for (const name of conditions.slice(0, 3)) {
      wrap.append(el('span', { class: 'chip bad rb-cond' }, name));
    }
    if (conditions.length > 3) {
      wrap.append(el('span', { class: 'chip bad rb-over' },
        `+${conditions.length - 3}`));
    }
    // The phone-sized summary: one chip carrying the count.
    wrap.append(el('span', { class: 'chip bad rb-more' }, `${conditions.length}`,
      el('span', { class: 'rb-word' }, ' cond.')));
    host.append(wrap);
  }

  host.append(el('span', { class: 'rb-spacer' }));

  // The speaker, on every screen a player plays on. Outside <main>, so the
  // gym's text probes and number counts never see it; textless, so no label
  // lookup ever picks it up; 44px on a phone like the adjust buttons.
  const sound = soundButton({ compact: true });
  sound.classList.add('rb-sound');
  host.append(sound);

  appendTry(ephemeral);
}

/**
 * The name is the switcher: a clear select lies over it, so a tap on the hero
 * opens the phone's own list of heroes, and no name is squeezed into a menu
 * beside itself. The caret after the name says there is somewhere to go.
 */
function switcher(characters, character) {
  const sel = el('select', { 'aria-label': 'Active character', title: 'Change hero' });
  for (const c of characters) {
    sel.append(el('option', {
      value: c.id, ...(c.id === character.id ? { selected: 'selected' } : {}),
    }, c.name || 'Unnamed'));
  }
  sel.addEventListener('change', async () => {
    await deps.selectCharacter(sel.value);
    // Switching who you are re-renders the whole screen: every mode that
    // shows the ribbon shows character content, and keeping another
    // character's numbers on screen would be worse than losing a draft.
    deps.rerenderMode();
  });
  return el('div', { class: 'rb-switch' }, sel);
}

function appendTry(ephemeral) {
  if (ephemeral) return;
  const btn = el('button', {
    class: 'try',
    title: 'Open a throwaway session. Nothing you do in it is saved, and '
      + 'your real characters are untouched.',
    onClick: () => deps.startSandbox(),
  }, 'Try a sandbox');
  host.append(btn);
}
