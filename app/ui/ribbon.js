/**
 * The hero's bar: who you are and how you are, in one row, on every screen.
 *
 * Three things on it open: the name (another hero, Build, the Lobby, Find,
 * Settings), the hit points, and the cards. Hit points are changed here and
 * nowhere else, so there is one place to look for it, from every screen.
 *
 * The change goes through the shell's adjustHp, which runs the DM's own fight.
 * Conditions are spans and never buttons: they say, and do nothing.
 */

import { getState, watch, el, keeping } from '../core/store.js';
import { savesDue } from '../core/engine.js';
import { isPhone } from './layers.js';
import { icon } from './icons.js';
import { logo } from './logo.js';
import { critTick } from './crit-tick.js';
import { soundButton } from './soundtoggle.js';
import { classOf, crest, otherClasses } from './classes.js';

let host = null;
let deps = null;

/** Which fold stands open: 'menu', 'hp' or none. */
let open = null;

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
  for (const key of ['character', 'derived', 'characters', 'mode', 'dataSource']) {
    watch(key, render);
  }
  watch('mode', () => { open = null; });
  host.addEventListener('pointerdown', () => { clearTimeout(finger); finger = setTimeout(lifted, 700); });
  // After the click, which comes right behind the finger.
  for (const up of ['pointerup', 'pointercancel']) document.addEventListener(up, () => { if (finger) { clearTimeout(finger); finger = setTimeout(lifted, 0); } });
  document.addEventListener('pointerdown', (e) => {
    if (open && !host.contains(e.target)) { open = null; render(); }
  });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !open) return;
    const was = open;
    open = null;
    render();
    host.querySelector(`[aria-controls="rb-${was}"]`)?.focus();
  });
  render();
}

/** Open the hit points from somewhere else: the quick button. */
export function openHp() {
  open = 'hp';
  render();
  const box = host.querySelector('#rb-hp input');
  box?.focus();
  box?.select();
}

/** A button that opens a fold under the bar. */
const opens = (what, attrs, ...inside) => el('button', { type: 'button', 'aria-expanded': String(open === what), 'aria-controls': `rb-${what}`,
  'data-keep': `rb:${what}`, onClick: () => { open = open === what ? null : what; render(); }, ...attrs }, ...inside);
const fold = (what, label, ...inside) => el('div', { id: `rb-${what}`, class: 'rb-fold', role: 'group', 'aria-label': label, hidden: open !== what }, ...inside);

export function refresh() { render(); }

// A tap is down and up on the same button. Drawn again in between, by a hit the
// DM gives, the browser drops the tap: so that waits for the finger, a moment.
let finger = 0;
let owed = false;
function lifted() {
  clearTimeout(finger);
  finger = 0;
  if (owed) render();
}
function render() {
  if (!host) return;
  owed = Boolean(finger);
  if (!owed) keeping(host, paint);
}

function paint() {
  const { character, derived, characters, dataSource, ephemeral } = getState();
  host.hidden = !deps.shown();
  host.innerHTML = '';
  if (host.hidden) return;

  const src = ephemeral ? 'sandbox'
    : dataSource === 'server' ? 'shared' : 'this device';

  /* -------- identity (keeps the #who id: tests and tools read it) ---- */
  const mine = character && classOf(character);
  // Pictures only: the line under the name already says every class.
  host.append(opens('menu', { class: 'rb-who', id: 'who', title: 'Your heroes, and the rest of the app' },
    mine ? crest(mine, { size: 32 }) : isPhone() ? logo('mark', { 'aria-hidden': 'true' }) : icon('hero', 28),
    el('span', { class: 'rb-name' }, el('strong', {}, character ? character.name || 'Unnamed' : 'No character',
      ...(character ? otherClasses(character).map((id) => crest(id, { size: 18 })) : [])),
    el('span', { class: 'rb-line' }, character ? `${deps.describeClasses(character)} · ${src}` : `Storage: ${src}`)),
    el('span', { class: 'rb-caret', 'aria-hidden': 'true' })),
  menu(characters || [], character, ephemeral));

  if (!character || !derived) {
    host.append(el('button', { class: 'rb-ac', onClick: () => deps.go('build') }, 'Create a character'), el('span', { class: 'rb-spacer' }));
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
  host.append(opens('hp', { class: 'rb-hp', title: 'Hit points: tap to change them' },
    el('span', { class: 'rb-num' }, `${hp.current}/${hp.max}${hp.temp ? ` +${hp.temp}` : ''}`), bar));

  /* -------- quick adjust ------------------------------------------- */
  const amount = el('input', {
    type: 'number', value: '1', min: '1', id: 'hp-amount', inputmode: 'numeric', 'aria-label': 'Hit points to take or give',
    'data-keep': `ribbon:${character.id}`,
  });
  const kind = damageKind(derived, `ribbon-kind:${character.id}`);
  const crit = critTick(derived, character.name || 'you', `ribbon-crit:${character.id}`);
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
    const owed = () => savesDue(getState().character || {}).length;
    const before = owed();
    await deps.adjustHp(mult * n, type, `ribbon:${character.id}`, { crit: crit.take() && mult < 0 });
    // On a phone this box lies over what the hit asks for next: a save, or a death save.
    if (mult < 0 && isPhone() && (owed() > before || getState().derived?.hp.current === 0)) open = null;
    // Modes render once; the store changing does not repaint them. The shell
    // re-renders the ones that display vitals - and only those, so a heal
    // never wipes a half-typed form in the Market or Roleplay.
    deps.rerenderVitals();
  };
  const temp = async () => {
    const n = Math.abs(Number(amount.value) || 0);
    amount.value = '1';
    (await import('../modes/sheet/sheet.js')).giveTemp(n);
  };
  const press = (label, cls, onClick) => el('button', { type: 'button', class: `act${cls}`, onClick }, label);
  host.append(fold('hp', 'Change hit points',
    el('div', { class: 'rb-adjust' }, amount, kind,
      press('Damage', '', () => adjust(-1)), press('Heal', ' ghost', () => adjust(+1)), press('Temp', ' ghost', temp), crit.node),
    hp.temp ? el('p', { class: 'rb-said' }, `${hp.temp} temporary, lost first. `, press('Clear', ' ghost small', async () => (await import('../modes/sheet/sheet.js')).dropTemp())) : null),
  el('span', { class: 'rb-ac' }, `AC ${derived.ac}`));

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

  // The speaker. Textless, so no label lookup ever picks it up.
  const sound = soundButton({ compact: true });
  sound.classList.add('rb-sound');
  host.append(sound);
}

/** What stands behind the hero's name: the other heroes, and the screens a game seldom needs. */
function menu(characters, character, ephemeral) {
  const line = (label, onClick, more = {}) => el('button', { type: 'button', onClick: () => { open = null; render(); onClick(); }, ...more }, label);
  const seat = deps.seat();
  return fold('menu', 'Your heroes, and the rest of the app',
    character && characters.length > 1 ? switcher(characters, character) : null,
    ...deps.behind().map(({ id, label }) => line(label, () => deps.go(id), { 'data-mode': id })),
    line('Find', deps.find),
    seat ? line("Go to the DM's desk", seat) : null,
    ephemeral ? null : line('Try a sandbox', deps.startSandbox, { class: 'try', title: 'Open a throwaway session. Nothing you do in it is saved, and your real characters are untouched.' }));
}

/** The heroes of this seat, in the phone's own list. */
function switcher(characters, character) {
  const sel = el('select', { 'aria-label': 'Active character', title: 'Change hero' });
  for (const c of characters) {
    sel.append(el('option', {
      value: c.id, ...(c.id === character.id ? { selected: 'selected' } : {}),
    }, c.name || 'Unnamed'));
  }
  sel.addEventListener('change', async () => {
    open = null;
    await deps.selectCharacter(sel.value);
    // Switching who you are re-renders the whole screen: every mode that
    // shows the ribbon shows character content, and keeping another
    // character's numbers on screen would be worse than losing a draft.
    deps.rerenderMode();
  });
  return el('label', { class: 'rb-switch' }, 'Play as', sel);
}
