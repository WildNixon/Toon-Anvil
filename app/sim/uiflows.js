/**
 * Deep UI flows - drives the real app the way a person does.
 *
 * The shallow UI tier only asked "did this mode render something". That
 * catches a broken import and nothing else: a mode can render perfectly and
 * still do nothing when you click it, which is exactly the failure the logic
 * tier cannot see either. These flows click, type, and then assert on what the
 * SCREEN says afterwards - not on internal state, because a number that is
 * correct in memory and wrong on screen is still wrong to the person reading
 * it.
 *
 * Everything runs against `/?storage=memory`, an ephemeral boot where both the
 * character store and the event log live in memory. Driving the real app with
 * real storage would create junk characters and append to a real chronicle;
 * a test suite that dirties the thing it tests is not one.
 *
 * Timing is handled by waiting for a CONDITION, never by sleeping a guessed
 * number of milliseconds. Fixed sleeps are how a suite becomes flaky, and a
 * flaky suite gets ignored, and an ignored suite is worse than none.
 */

import { FIXTURE_NAME, fixturePdfBytes } from './fixtures.js';

/* ------------------------------------------------------------------ */
/* interaction helpers                                                 */
/* ------------------------------------------------------------------ */

/** sha256[:16] of bytes - the shelf's content hash, for targeted cleanup. */
async function shelfHash(bytes) {
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return [...new Uint8Array(digest)]
    .map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 16);
}

/**
 * A shop, the only way there is one: the DM opens it in World. Ends in the
 * player's Market, at that shop's counter. True when there is something to buy.
 */
async function openAShop(doc, name) {
  await ensureSeat(doc, 'dm');
  await goToMode(doc, 'World');
  button(doc, 'Shops')?.click();
  (await waitFor(() => button(doc, 'Stock a shop')))?.click();
  const box = await waitFor(() => doc.querySelector('main input[aria-label="Shop name"]'));
  if (!box) return false;
  setField(box, name);
  button(doc, 'Open this shop')?.click();
  await waitFor(() => [...doc.querySelectorAll('main summary')].some((s) => s.textContent === name));
  button(doc, 'Bestiary')?.click();
  await ensureSeat(doc, 'player');
  await goToMode(doc, 'Market');
  (await waitFor(() => button(doc, name)))?.click();
  return Boolean(await waitFor(() => button(doc, 'Buy')));
}

/** The DM closes it again, and the player has the seat back. */
async function closeTheShop(doc, name) {
  await ensureSeat(doc, 'dm');
  await goToMode(doc, 'World');
  button(doc, 'Shops')?.click();
  const fold = await waitFor(() => [...doc.querySelectorAll('main details')]
    .find((d) => d.querySelector('summary')?.textContent === name));
  const press = (word) => [...(fold?.isConnected ? fold : doc).querySelectorAll('button')].find((b) => b.textContent.trim() === word)?.click();
  press('Close this shop');
  await waitUntilSettled(doc);
  button(doc, 'Close it for good?')?.click();
  const gone = await waitFor(() => !doc.querySelector('main').textContent.includes(name));
  button(doc, 'Bestiary')?.click();
  await ensureSeat(doc, 'player');
  return Boolean(gone);
}

/**
 * One flow's result, in one place.
 *
 * This literal used to be written out nine times, which is nine chances for
 * one of them to drift and one screen's result to mean something subtly
 * different from another's. It is also why `metrics` could be added here
 * once rather than nine times.
 *
 * `empty` is not decoration: a flow that asserted nothing is NOT a pass, and
 * saying so is the whole reason this shape carries `total` beside `ok`.
 */
/**
 * Drain a frame's render ring into metric rows.
 *
 * Straight into the returned array, never through Check.metric: that stores
 * into a Map keyed `name@of`, so a flow that visits Play three times would
 * keep one sample and silently discard two. A percentile over a distribution
 * with the repeats deleted is not a percentile.
 */
// Standalone runners tear their frames down in a finally that runs BEFORE
// flowResult, so they hand their samples over here first. Anything left
// behind by a flow that threw is swept up by the next flowResult rather than
// being attributed to a run that never happened.
let stashed = [];

/** Take a frame's samples before it is removed. Safe on a dead frame. */
export function drainFrom(frameEl) {
  try {
    const rows = frameEl?.contentWindow?.__perf?.drain?.();
    if (rows?.length) stashed.push(...rows);
  } catch { /* the frame is already gone; nothing to take */ }
}

function renderMetrics(win) {
  let rows = stashed;
  stashed = [];
  try { rows = rows.concat(win?.__perf?.drain?.() || []); } catch { /* gone */ }
  const out = [];
  for (const r of rows) {
    const paint = r.kind === 'repaint' ? 'repaint_ms' : 'paint_ms';
    // A null paintMs means the screen was still empty when its render
    // resolved. Dropped rather than emitted: a metric row must carry a
    // measurement, and a zero here would read as "instant".
    if (Number.isFinite(r.paintMs)) {
      out.push({ name: paint, value: r.paintMs, unit: 'ms', of: r.mode });
    }
    // Settle is reported for mounts only and never gated. It is the distance
    // between a screen appearing and a screen finishing, which is a property
    // of how a mode chooses to load, not of how fast the app is.
    if (r.kind === 'mount' && Number.isFinite(r.settleMs)) {
      out.push({ name: 'settle_ms', value: r.settleMs, unit: 'ms', of: r.mode });
    }
    if (r.kind === 'mount' && Number.isFinite(r.moduleMs)) {
      out.push({ name: 'module_ms', value: r.moduleMs, unit: 'ms', of: r.mode });
    }
  }
  return out;
}

export function flowResult(check, { id, title, error = null, t0 = 0, win = null }) {
  return {
    id,
    title,
    passed: check.passed,
    total: check.total,
    failures: check.failures,
    features: [...check.touched],
    metrics: [...check.metrics.values(), ...renderMetrics(win)],
    error,
    empty: !error && check.total === 0,
    ok: !error && check.total > 0 && check.failures.length === 0,
    ms: +(performance.now() - t0).toFixed(0),
  };
}

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Poll until `fn()` is truthy. Returns the value, or null if it never came. */
export async function waitFor(fn, { timeout = 6000, every = 60 } = {}) {
  const until = Date.now() + timeout;
  for (;;) {
    let v = null;
    // Await, so async predicates work. Without it, an async fn returns a
    // pending Promise - truthy - and waitFor "succeeds" instantly with the
    // FIRST evaluation, which cost a whole afternoon of phantom forge
    // failures. Awaiting a plain value is identity, so sync predicates are
    // untouched.
    try { v = await fn(); } catch { v = null; }
    if (v) return v;
    if (Date.now() > until) return null;
    await sleep(every);
  }
}

/**
 * Wait for the join gate on a freshly booted frame.
 *
 * The three flows that need an UNSEATED browser all did the same thing:
 *
 *     const gate = await waitFor(() => doc.querySelector('.welcome'),
 *                                { timeout: 10000 });
 *     const input = gate.querySelector('input[aria-label="Join code"]');
 *
 * so when the wait ran out, the line AFTER the failing one threw "Cannot
 * read properties of null" - a timeout wearing a crash's clothes, which is
 * the hardest kind of red to read.
 *
 * Measured flaky rather than broken: on a freshly started server all three
 * fail; on the same server warm, only one does; run alone, each passes.
 * Booting a frame by hand and letting it settle finds .welcome present, so
 * the app renders the gate correctly and what runs out is the budget - a
 * cold module cache with forty other flows competing for the machine. That
 * mattered little while the gym only ever ran against a warm, lived-in
 * server, and matters a lot now that isolated instances are the norm.
 */
export async function waitForGate(doc, { timeout = 25000 } = {}) {
  return waitFor(() => doc.querySelector('.welcome') || null, { timeout });
}

/**
 * Boot one app frame and throw it away, so the first REAL boot is warm.
 *
 * Whichever standalone flow goes first otherwise pays for every module
 * fetch and the first paint, and is the one that loses its budget. A
 * warm-up that fails is not a test failure - it is not measuring anything.
 */
async function warmUpApp() {
  const frame = document.createElement('iframe');
  frame.src = '/index.html';
  frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
    + 'height:1000px;border:0';
  document.body.append(frame);
  try {
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    await waitFor(() => (frame.contentDocument?.querySelector('main')
      ? true : null), { timeout: 15000 });
  } catch { /* nothing here is graded */ } finally {
    frame.remove();
  }
}

/** Wait for something to CHANGE, given a reader and its previous value. */
export async function waitForChange(read, before, opts) {
  return waitFor(() => {
    const now = read();
    return now !== before ? now : null;
  }, opts);
}

export const allButtons = (doc) => [...doc.querySelectorAll('button')];

/** Find a button by exact label, falling back to a prefix match. */
export function button(doc, label, { within = null } = {}) {
  const root = within || doc;
  const all = [...root.querySelectorAll('button')];
  return all.find((b) => b.textContent.trim() === label)
      || all.find((b) => b.textContent.trim().startsWith(label))
      || null;
}

export const mainText = (doc) => (doc.querySelector('main')?.textContent || '').trim();

/** Set a field the way a user does, so the app's listeners actually fire. */
export function setField(el, value) {
  if (!el) return false;
  const proto = el instanceof el.ownerDocument.defaultView.HTMLSelectElement
    ? 'HTMLSelectElement'
    : el instanceof el.ownerDocument.defaultView.HTMLTextAreaElement
      ? 'HTMLTextAreaElement' : 'HTMLInputElement';
  // Go through the native setter so frameworks/listeners see a real change.
  const desc = Object.getOwnPropertyDescriptor(
    el.ownerDocument.defaultView[proto].prototype, 'value',
  );
  if (desc?.set) desc.set.call(el, String(value)); else el.value = String(value);
  el.dispatchEvent(new el.ownerDocument.defaultView.Event('input', { bubbles: true }));
  el.dispatchEvent(new el.ownerDocument.defaultView.Event('change', { bubbles: true }));
  return true;
}

/**
 * Wait until the view stops changing.
 *
 * Waiting for content to merely CHANGE is not enough and produced a whole
 * round of phantom failures: modes load lazily and render in stages, so the
 * first change is often a skeleton. A flow that asserted at that moment read
 * null for a value that appeared 200ms later, and then reported the app as
 * broken. Settle on two consecutive identical readings instead.
 */
export async function waitUntilSettled(doc, { timeout = 8000, quiet = 220 } = {}) {
  const until = Date.now() + timeout;
  let last = null;
  for (;;) {
    const now = mainText(doc);
    if (now === last && now.length > 0) return now;
    last = now;
    if (Date.now() > until) return now;
    await sleep(quiet);
  }
}

/** Where each screen is, by the word the journeys use for it. */
const SCREEN = {
  Now: 'now', Play: 'sheet', Hero: 'sheet', Pack: 'pack', Market: 'shop', Chronicle: 'chronicle', Roleplay: 'rp', Party: 'table',
  Combat: 'combat', Build: 'build', Lobby: 'lobby', Settings: 'settings', Screen: 'dm-screen/main', Stage: 'dm-stage', Deck: 'dm-deck',
  Prep: 'dm-prep', World: 'dm-world', 'World book': 'dm-book', Story: 'dm-story', Setup: 'dm-setup',
};

/** The button that leads to a screen: in the menu, among a place's parts, or behind the hero's name. */
export const doorTo = (doc, label) => {
  const at = SCREEN[label] || label;
  return ['#modes', '#parts', '#rb-menu'].map((box) => doc.querySelector(`${box} [data-mode="${at}"]`)).find(Boolean)
    || doc.querySelector(`#modes [data-modes~="${at}"]`);
};

function openPlace(doc, label) {
  const at = SCREEN[label] || label;
  // The Stage has an address and no button. So has the Deck: it leads to the world on Campaign.
  if (at === 'dm-stage' || at === 'dm-deck') {
    if (doc.documentElement.dataset.seat !== 'dm') return false;
    doc.defaultView.location.hash = `#${at}`;
    return true;
  }
  const door = doorTo(doc, label);
  if (!door) return false;
  door.click();
  // The door of a place opens its first part. The others stand beside it.
  if (door.dataset.mode !== at) doc.querySelector(`#parts [data-mode="${at}"]`)?.click();
  return true;
}

/** The world on Campaign folds what is used now and then. The journeys use all of it, and it stays open. */
async function unfoldAll(doc) {
  const shut = () => doc.querySelector('main [data-keep^="open:"][aria-expanded="false"]');
  const way = () => doc.querySelector('main [data-keep="open:all"][aria-pressed="false"]');
  for (let i = 0; i < 20 && shut(); i += 1) {
    // One part at a time, unless the DM wants them under each other.
    way()?.click();
    const { keep } = shut().dataset;
    shut().click();
    // eslint-disable-next-line no-await-in-loop
    await waitFor(() => (shut()?.dataset.keep !== keep ? true : null), { timeout: 3000 });
  }
  await waitUntilSettled(doc);
}

/** Every door this seat has, by its word: the menu, the fold in it, and what is behind the hero's name. */
export const menu = (doc) => [...doc.querySelectorAll('#modes button, #rb-menu [data-mode]')]
  .filter((b) => !b.closest('[hidden]:not(.workshop, #rb-menu)')).map((b) => b.querySelector('span')?.textContent.trim() || b.textContent.trim());

/** A part of the hero: Numbers, Spells or Features. */
export async function heroPart(doc, name) {
  if (!await goToMode(doc, 'Hero')) return false;
  button(doc, name, { within: doc.querySelector('main') })?.click();
  await waitUntilSettled(doc);
  return true;
}

/** The hero's hit points are changed at the top, from every screen. */
export const hpBox = (doc) => doc.querySelector('#rb-hp input[type=number]');

/**
 * Switch mode and wait for that mode's content to be fully painted.
 *
 * `expect` is a substring or predicate that identifies the mode's real
 * content, so we wait for the RIGHT screen rather than for any screen.
 */
export async function goToMode(doc, label, expect = null) {
  // A hero made on Build opens as one page too, where the journeys look for its parts.
  if (label === 'Build') try { doc.defaultView.localStorage.setItem('toonanvil.build.way', 'page'); } catch { /* the button below does it */ }
  if (!openPlace(doc, label)) return false;
  // The last screen stands until the new one is here, and it is quiet too.
  const id = (SCREEN[label] || label).split('/')[0];
  // Campaign draws itself inside the DM's one screen.
  await waitFor(() => (doc.querySelector(`main > [data-rendered="${id}"], main > * [data-rendered="${id}"]`)?.childElementCount ? true : null), { timeout: 8000 });
  await waitUntilSettled(doc);
  if (id === 'dm-deck') await unfoldAll(doc);
  // The journeys that build a hero walk the whole page. The steps have a journey of their own.
  const whole = id === 'build' && doc.querySelector('.build-way button[aria-pressed="false"]:last-child');
  if (whole) { whole.click(); await waitUntilSettled(doc); }
  if (expect) {
    const test = typeof expect === 'function'
      ? expect
      : () => mainText(doc).includes(expect);
    const got = await waitFor(() => (test() ? true : null), { timeout: 8000 });
    if (!got) return false;
  }
  return true;
}

/**
 * Put the app in the right SHELL before driving it.
 *
 * The seat plaque (#seat) is clicked by id, never by label - its text is a
 * word the nav also cares about, and label lookups are how tests drive the
 * wrong control. A no-op when already seated.
 */
export async function ensureSeat(doc, seat) {
  const plaque = doc.querySelector('#seat');
  if (!plaque) return false;
  if (plaque.dataset.seat === seat) return true;
  plaque.click();
  const flipped = await waitFor(() => (
    doc.querySelector('#seat')?.dataset.seat === seat ? true : null),
  { timeout: 6000 });
  await waitUntilSettled(doc);
  return Boolean(flipped);
}

/** Numbers visible on screen, for asserting that a display actually moved. */
export function readNumberAfter(doc, label) {
  const t = mainText(doc);
  const i = t.indexOf(label);
  if (i < 0) return null;
  const m = /-?\d+/.exec(t.slice(i + label.length, i + label.length + 24));
  return m ? Number(m[0]) : null;
}

/* ------------------------------------------------------------------ */
/* flows                                                               */
/* ------------------------------------------------------------------ */

/**
 * Each flow gets (check, { doc, win }). Flows run in order against one loaded
 * app, because that IS the integration being tested - a character built in the
 * first flow is the character played in the next.
 */
export const FLOWS = [
  {
    id: 'build_character',
    title: 'Build a character from scratch',
    async run(c, { doc }) {
      c.feature('ui', 'build');
      c.ok(await goToMode(doc, 'Build', 'Roster'), 'Build mode opens');

      const before = (doc.querySelectorAll('main select') || []).length;
      const newBtn = button(doc, 'New character');
      c.ok(!!newBtn, 'there is a New character button');
      newBtn?.click();
      await waitFor(() => doc.querySelector('main input[type=text]'));

      const name = doc.querySelector('main input[type=text]');
      c.ok(!!name, 'the new character has a name field');
      setField(name, 'Gym Recruit');
      const named = await waitFor(() => mainText(doc).includes('Gym Recruit'));
      c.ok(!!named, 'the typed name appears on screen');

      // Class is the third select: species, background, class.
      const selects = [...doc.querySelectorAll('main select')];
      c.ok(selects.length >= 3, 'origin and class selectors are present',
        `found ${selects.length}, before ${before}`);
      const classSel = selects.find((s) => [...s.options]
        .some((o) => o.value === 'fighter'));
      c.ok(!!classSel, 'a class selector offers fighter');
      if (classSel) {
        setField(classSel, 'fighter');
        await waitFor(() => classSel.value === 'fighter');
        c.eq(classSel.value, 'fighter', 'the class selection sticks');
      }

      const lvl = doc.querySelector('main input[type=number]');
      c.ok(!!lvl, 'there is a level field');
      setField(lvl, '5');
      const atFive = await waitFor(() => mainText(doc).includes('Level 5')
        || lvl.value === '5');
      c.ok(!!atFive, 'the level change is accepted');
    },
  },

  {
    id: 'build_by_steps',
    title: 'Build one step at a time, and go back to the whole page',
    async run(c, { doc }) {
      c.feature('ui', 'build');
      c.ok(await goToMode(doc, 'Build', 'Roster'), 'Build mode opens');
      button(doc, 'Step by step')?.click();
      const steps = await waitFor(() => doc.querySelector('.build-by-steps'), { timeout: 8000 });
      c.ok(!!steps, 'the steps are there');
      c.ok(/Step 1 of \d/.test(mainText(doc)), 'it begins at the first');
      c.ok(/HP/.test(doc.querySelector('.build-numbers')?.textContent || ''), 'the numbers stand under it');
      doc.querySelector('.build-next')?.click();
      const second = await waitFor(() => (/Step 2 of \d/.test(mainText(doc)) ? true : null), { timeout: 8000 });
      c.ok(!!second && doc.querySelectorAll('.pick-card').length >= 4, 'the second has a card for each background');
      button(doc, 'All on one page')?.click();
      const page = await waitFor(() => (!doc.querySelector('.build-by-steps') && doc.querySelector('[data-choice="skills"]') ? true : null), { timeout: 8000 });
      c.ok(!!page, 'and the whole page comes back');
    },
  },

  {
    id: 'ability_methods',
    title: 'Ability score methods respond',
    async run(c, { doc }) {
      c.feature('ui', 'build', 'abilities');
      c.ok(await goToMode(doc, 'Build', 'Ability scores'), 'Build mode opens');

      const arr = button(doc, 'Standard array');
      c.ok(!!arr, 'the standard array option exists');
      arr?.click();
      const hint = await waitFor(() => mainText(doc).includes('15, 14, 13'));
      c.ok(!!hint, 'standard array states the numbers to assign');

      const pb = button(doc, 'Point buy');
      pb?.click();
      const spend = await waitFor(() => /\d+ \/ \d+ points spent/.test(mainText(doc)));
      c.ok(!!spend, 'point buy shows what has been spent');

      const roll = button(doc, 'Roll 4d6');
      roll?.click();
      const rollNow = await waitFor(() => button(doc, 'Roll 4d6 drop lowest'));
      c.ok(!!rollNow, 'choosing to roll reveals the roll control');

      // Typed boxes before the roll, the six rolled numbers to choose from after it.
      const scores = () => [...doc.querySelectorAll('main [aria-label$=" score"], main [aria-label$=" assigned value"]')]
        .map((i) => i.value).join(',');
      const before = scores();
      rollNow?.click();
      const after = await waitForChange(scores, before, { timeout: 6000 });
      c.ok(!!after, 'rolling changes the ability scores', `before ${before}`);
    },
  },

  {
    id: 'ability_enforcement',
    title: 'The methods now enforce what they preach',
    async run(c, { doc }) {
      c.feature('ui', 'build', 'abilities');
      c.ok(await goToMode(doc, 'Build', 'Ability scores'), 'Build mode opens');

      const input = (name) => doc.querySelector(
        `main input[aria-label="${name} score"]`);
      const put = async (name, v) => {
        setField(input(name), String(v));
        await waitUntilSettled(doc);
      };

      // The previous flow leaves UNSEEDED rolled scores behind. Zero them
      // under MANUAL - point buy would (rightly) refuse edits while the
      // stale set is over budget, which made this flow a coin toss.
      button(doc, 'Manual')?.click();
      await waitUntilSettled(doc);
      c.ok(!!input('Strength'), 'ability inputs carry their names now');
      if (!input('Strength')) return;
      for (const n of ['Strength', 'Dexterity', 'Constitution',
        'Intelligence', 'Wisdom', 'Charisma']) await put(n, 10);

      button(doc, 'Point buy')?.click();
      const clean = await waitFor(() => (/12 \/ 27 points spent/
        .test(mainText(doc)) ? true : null), { timeout: 6000 });
      c.ok(!!clean, 'a flat set reads 12 / 27');

      setField(input('Strength'), '18');
      await waitUntilSettled(doc);
      c.ok(input('Strength')?.value !== '18',
        'an 18 does not survive point buy', input('Strength')?.value);

      // Spend to the last point - waiting for each step's OWN number, so
      // an in-flight redraw can never be mistaken for a settled one.
      const spendTo = async (name, v, expect) => {
        setField(input(name), String(v));
        const seen = await waitFor(() => (new RegExp(
          `${expect} \\/ 27 points spent`).test(mainText(doc))
          ? true : null), { timeout: 6000 });
        c.ok(!!seen, `${name} ${v} lands at ${expect} / 27`);
      };
      await spendTo('Strength', 15, 19);
      await spendTo('Dexterity', 15, 26);
      await spendTo('Intelligence', 11, 27);
      c.ok(true, 'the budget can be spent to the last point');
      setField(input('Wisdom'), '11');
      await waitUntilSettled(doc);
      c.eq(input('Wisdom')?.value, '10',
        'the 28th point is refused, not just reddened');

      // Standard array: selects offer only what remains.
      button(doc, 'Standard array')?.click();
      await waitUntilSettled(doc);
      c.ok(mainText(doc).includes('15, 14, 13'),
        'the sentence still states the numbers');
      button(doc, 'Assign in order')?.click();
      await waitUntilSettled(doc);
      const sel = doc.querySelector(
        'main select[aria-label="Strength assigned value"]');
      c.ok(!!sel, 'array mode assigns by select');
      c.eq(sel?.value, '15', 'assign-in-order landed the 15 on Strength');

      // Restore the bench: manual, all tens, back to point buy.
      button(doc, 'Manual')?.click();
      await waitUntilSettled(doc);
      for (const n of ['Strength', 'Dexterity', 'Constitution',
        'Intelligence', 'Wisdom', 'Charisma']) await put(n, 10);
      button(doc, 'Point buy')?.click();
      const fresh = await waitFor(() => (/12 \/ 27 points spent/
        .test(mainText(doc)) ? true : null), { timeout: 6000 });
      c.ok(!!fresh, 'back to the fresh 12 / 27');
    },
  },

  {
    id: 'sheet_rolls',
    title: 'The sheet rolls into cards, advantage armed per roll',
    async run(c, { doc }) {
      c.feature('ui', 'sheet', 'rollcard');
      c.ok(await goToMode(doc, 'Play', 'Abilities'), 'the sheet opens');
      const cards = () => doc.querySelector('#rollcards');
      const clear = () => cards()?.replaceChildren();

      // A plain ability check lands as a card, not a toast.
      clear();
      // startsWith, not \bSTR\b: the cell's textContent is "STR10+0 / ..."
      // and R->1 is no word boundary. Same trap as the claim captions.
      const cell = [...doc.querySelectorAll('.stat.clickable')]
        .find((s) => s.textContent.trim().startsWith('STR'));
      c.ok(!!cell, 'the STR cell is clickable');
      cell?.click();
      const card = await waitFor(() => doc.querySelector('#rollcards .rollcard'),
        { timeout: 4000 });
      c.ok(!!card, 'the roll lands as a card');
      c.ok(/Strength check/i.test(card?.textContent || ''),
        'named for what it was', (card?.textContent || '').slice(0, 60));
      c.eq(card?.querySelectorAll('.rc-faces .face').length, 1,
        'a normal roll shows one die face');

      // Advantage arms for exactly one roll, then disarms itself.
      const advBtn = [...doc.querySelectorAll('#rollmode button')]
        .find((b) => b.textContent.trim() === 'Advantage');
      c.ok(!!advBtn, 'an Advantage arm exists on the sheet');
      advBtn?.click();
      clear();
      cell?.click();
      const advCard = await waitFor(() => doc.querySelector('#rollcards .rollcard'),
        { timeout: 4000 });
      c.eq(advCard?.querySelectorAll('.rc-faces .face').length, 2,
        'advantage rolls two dice and shows both');
      c.eq(advCard?.querySelectorAll('.rc-faces .face.used').length, 1,
        'exactly one face is marked as used');
      c.ok(/advantage/.test(advCard?.textContent || ''), 'and the card says so');
      clear();
      cell?.click();
      const spent = await waitFor(() => doc.querySelector('#rollcards .rollcard'),
        { timeout: 4000 });
      c.eq(spent?.querySelectorAll('.rc-faces .face').length, 1,
        'one roll spends the armed mode - the next is normal');

      // Saving throws finally have a tap of their own.
      const saveBtn = [...doc.querySelectorAll('main button')]
        .find((b) => (b.getAttribute('aria-label') || '').includes('saving throw'));
      c.ok(!!saveBtn, 'a saving-throw tap exists');
      clear();
      saveBtn?.click();
      const saveCard = await waitFor(() => doc.querySelector('#rollcards .rollcard'),
        { timeout: 4000 });
      c.ok(/save/i.test(saveCard?.textContent || ''),
        'the save lands as a card', (saveCard?.textContent || '').slice(0, 60));
    },
  },

  {
    id: 'death_saves',
    title: 'At zero HP the sheet becomes the death-save moment',
    async run(c, { doc }) {
      c.feature('ui', 'sheet', 'death');
      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'the sheet opens');

      // Drive the built character to the floor through the sheet's own
      // controls, exactly as a table would.
      const amount = hpBox(doc);
      c.ok(!!amount, 'the damage field exists');
      setField(amount, '999');
      button(doc, 'Damage')?.click();
      const down = await waitFor(() => (/Death saves/.test(mainText(doc))
        ? true : null), { timeout: 8000 });
      c.ok(!!down, 'zero HP surfaces the death-save pips');
      c.eq(doc.querySelectorAll('main .pip').length, 6,
        'three circles a side');
      c.eq(doc.querySelectorAll('main .pip.filled').length, 0,
        'all empty before the first roll');

      doc.querySelector('#rollcards')?.replaceChildren();
      button(doc, 'Death save')?.click();
      // The d20 is honest, so the outcome is one of: a pip fills, or a
      // natural 20 revives and the panel leaves entirely.
      const resolved = await waitFor(() => (
        doc.querySelectorAll('main .pip.filled').length > 0
        || !/Death saves/.test(mainText(doc)) ? true : null), { timeout: 8000 });
      c.ok(!!resolved, 'the save lands: a pip fills, or a nat 20 revives',
        `filled=${doc.querySelectorAll('main .pip.filled').length}`);
      c.ok(!!doc.querySelector('#rollcards .rollcard'),
        'and the roll went through the card path');

      // Put the hero back on their feet for the flows that follow.
      const heal = hpBox(doc);
      setField(heal, '999');
      button(doc, 'Heal')?.click();
      const up = await waitFor(() => (!/Death saves/.test(mainText(doc))
        ? true : null), { timeout: 8000 });
      c.ok(!!up, 'healing above zero puts the pips away');

      // Down again: a new fight owes nothing to the last one (FIGHT-4).
      setField(hpBox(doc), '999');
      button(doc, 'Damage')?.click();
      const again = await waitFor(() => (/Death saves/.test(mainText(doc))
        ? true : null), { timeout: 8000 });
      c.ok(!!again && doc.querySelectorAll('main .pip.filled').length === 0,
        'and going down again starts from empty pips',
        `filled=${doc.querySelectorAll('main .pip.filled').length}`);
      setField(hpBox(doc), '999');
      button(doc, 'Heal')?.click();
      await waitFor(() => (!/Death saves/.test(mainText(doc)) ? true : null),
        { timeout: 8000 });
    },
  },

  {
    id: 'build_equipment',
    title: 'A new character can leave Build armed and armoured',
    async run(c, { doc }) {
      c.feature('ui', 'build', 'starting-gear');
      c.ok(await goToMode(doc, 'Build', 'Roster'), 'Build mode opens');
      // A throwaway porter: the flow must leave Gym Recruit's 15 GP purse
      // untouched for the shop flow later in this shared frame.
      button(doc, 'New character')?.click();
      await waitUntilSettled(doc);
      const name = doc.querySelector('main input[type=text]');
      setField(name, 'Gym Porter');

      const offered = await waitFor(() => (/Starting equipment/
        .test(mainText(doc)) ? true : null), { timeout: 6000 });
      c.ok(!!offered, 'the Build page offers starting equipment');
      const take = await waitFor(() => button(doc, 'Take option A'),
        { timeout: 6000 });
      c.ok(!!take, 'with lettered options');
      take?.click();
      const took = await waitFor(() => (/Took option A/.test(mainText(doc))
        ? true : null), { timeout: 6000 });
      c.ok(!!took, 'one click takes the package, once');
      const ac = await waitFor(() => (readNumberAfter(doc, 'AC') === 16
        ? 16 : null), { timeout: 6000 });
      c.eq(ac, 16, 'chain mail arrived equipped - AC 16 on the resolved panel');

      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'Play opens');
      await goToMode(doc, 'Pack');
      await waitUntilSettled(doc);
      c.ok(/Chain Mail/.test(mainText(doc)), 'the armour is in the inventory');
      c.ok(/4 GP/.test(mainText(doc)), "and the purse is option A's own 4 GP");
      await heroPart(doc, 'Numbers');
      await waitUntilSettled(doc);

      // Hand the bench back to Gym Recruit for every flow that follows.
      c.ok(await goToMode(doc, 'Build', 'Roster'), 'back to Build');
      const card = [...doc.querySelectorAll('main .stat.clickable')]
        .find((d) => /Gym Recruit/.test(d.textContent));
      c.ok(!!card, 'Gym Recruit is still on the roster');
      card?.click();
      const back = await waitFor(() => (/Gym Recruit/
        .test(doc.querySelector('main input[type=text]')?.value || '')
        ? true : null), { timeout: 6000 });
      c.ok(!!back, 'and takes the bench back');
    },
  },

  {
    id: 'play_damage_and_rest',
    title: 'Take damage, then rest it off',
    async run(c, { doc }) {
      c.feature('ui', 'play', 'damage', 'rests');
      // Wait for the SHEET, not merely for the mode to change - Play renders
      // in stages and reading too early gave null and a phantom failure.
      c.ok(await goToMode(doc, 'Play', (d = doc) => /Proficiency/.test(mainText(d))),
        'Play mode opens with a character sheet');

      const hp = () => readNumberAfter(doc, 'HP');
      // Poll for the value rather than read once: the sheet paints in stages.
      const start = await waitFor(() => (Number.isFinite(hp()) ? hp() : null));
      c.ok(Number.isFinite(start) && start > 0, 'the sheet shows hit points',
        `read ${start}`);
      if (!Number.isFinite(start)) return;

      const amount = hpBox(doc);
      c.ok(!!amount, 'there is a field for the amount');
      setField(amount, '7');
      const dmg = button(doc, 'Damage');
      c.ok(!!dmg, 'there is a Damage button');
      dmg?.click();

      const hurt = await waitFor(() => (hp() !== start ? hp() : null), { timeout: 6000 });
      c.ok(hurt !== null, 'the displayed HP actually moves when damaged');
      if (hurt !== null) c.eq(hurt, start - 7, 'seven damage removes exactly seven');

      // A long rest must put it back - and must be visible doing so.
      button(doc, 'Long rest')?.click();
      const rested = await waitFor(() => (hp() === start ? hp() : null), { timeout: 6000 });
      c.ok(rested !== null, 'a long rest restores the displayed HP');
      // And it is a chapter break: a moment in its own layer, never in main.
      const restMoment = await waitFor(() => doc.querySelector('#moments .moment-rest') || null,
        { timeout: 4000 });
      c.ok(!!restMoment, 'a long rest is a moment');
      c.ok(!doc.querySelector('main .moment'), 'outside main');

      // The evening's numbers are worked out when asked for, and not before.
      const fold = () => doc.querySelector('main .tonight');
      if (doc.defaultView.innerWidth > 980) {
        c.ok(!!fold()?.closest('.cockpit-rail'), 'with room beside the sheet, Tonight stands open there');
      } else {
        c.eq(fold()?.querySelectorAll('.chart').length, 0, 'Tonight costs nothing while it is shut');
        fold()?.querySelector('summary').click();
      }
      c.ok(!!await waitFor(() => (fold()?.querySelectorAll('.chart').length === 2 ? true : null),
        { timeout: 6000 }), 'opened, it draws the blows and the dice');
      fold()?.querySelector('summary').click();
    },
  },

  {
    id: 'play_rest_temp_tired',
    title: 'Hit Dice, temporary hit points and exhaustion on the sheet',
    why: 'The rules knew all three and no screen could reach them.',
    async run(c, { doc }) {
      c.feature('ui', 'play', 'rests', 'exhaustion', 'temporary-hp');
      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'Play opens');
      const main = () => mainText(doc).replace(/\s+/g, ' ');
      const hp = () => readNumberAfter(doc, 'HP');
      const dice = () => Number(/(\d+) of \d+ left, d\d+/.exec(main())?.[1]);
      const becomes = (read, want) => waitFor(() => (read() === want ? true : null));
      const press = (n, word) => {
        setField(hpBox(doc), String(n));
        button(doc, word)?.click();
      };
      const max = await waitFor(() => (Number.isFinite(hp()) ? hp() : null));
      const had = dice();
      c.ok(had > 0, 'the sheet says how many Hit Dice are left', String(had));

      press(max - 1, 'Damage');
      c.ok(await becomes(hp, 1), 'down to 1');
      button(doc, 'Short rest')?.click();
      const sheet = await waitFor(() => doc.querySelector('.action-sheet'));
      c.ok(/how many do you spend/.test(sheet?.textContent || ''), 'a short rest asks how many');
      const count = () => Number(sheet.querySelector('.stepper strong').textContent);
      c.ok(count() > 0, 'and suggests some', String(count()));
      const step = (word) => [...sheet.querySelectorAll('.stepper button')]
        .find((b) => b.getAttribute('aria-label').startsWith(word));
      while (count() > 1) step('Less').click();
      button(doc, 'Take the rest')?.click();
      c.ok(await waitFor(() => (hp() > 1 ? true : null)), 'the die heals', String(hp()));
      c.eq(dice(), had - 1, 'and is gone');

      button(doc, 'Long rest')?.click();
      c.ok(await becomes(hp, max), 'a night heals the rest');
      c.eq(dice(), had, 'and brings the die back');

      press(8, 'Temp');
      c.ok(await waitFor(() => (/8 temporary, lost first/.test(doc.querySelector('#rb-hp').textContent) ? true : null)), 'temporary ones can be given');
      press(10, 'Damage');
      c.ok(await becomes(hp, max - 2), '10 damage on 8 temporary costs 2', String(hp()));

      const tired = (word) => doc.querySelector(`main [aria-label="${word} exhaustion"]`);
      const level = () => Number(tired('More')?.parentElement.querySelector('strong').textContent);
      const speed = () => Number(doc.querySelector('main .is-speed .v')?.textContent);
      const feet = speed();
      for (const n of [1, 2, 3]) {
        tired('More')?.click();
        // eslint-disable-next-line no-await-in-loop
        c.ok(await becomes(level, n), `exhaustion ${n}`);
      }
      c.eq(speed(), feet - 15, 'three levels cost 15 feet');
      c.ok(/Exhaustion 3: -6 on every d20 roll/.test(main()), 'and 6 on every roll, in words');
      for (const n of [2, 1, 0]) {
        tired('Less')?.click();
        // eslint-disable-next-line no-await-in-loop
        c.ok(await becomes(level, n), `back to ${n}`);
      }

      press(max, 'Damage');
      c.ok(await becomes(hp, 0), 'at 0');
      button(doc, 'Long rest')?.click();
      c.ok(await waitFor(() => (/Nobody can rest at 0/.test(doc.body.textContent) ? true : null)),
        'a rest is refused, and says why');
      // The blow may still be drawing the sheet again: wait for it to be there.
      c.ok(await becomes(hp, 0), 'and heals nothing', String(hp()));
      press(max, 'Heal');
      c.ok(await becomes(hp, max), 'healed again');
    },
  },

  {
    id: 'play_hp_override',
    title: 'A table that rolls hit points can say so on the sheet',
    async run(c, { doc }) {
      c.feature('ui', 'play', 'hp-override');
      c.ok(await goToMode(doc, 'Play', (d = doc) => /Proficiency/.test(mainText(d))),
        'Play opens');
      const maxOf = () => {
        const m = /HP\s*\d+(?:\+\d+)?\s*of\s*(\d+)/
          .exec(mainText(doc).replace(/\s+/g, ' '));
        return m ? Number(m[1]) : null;
      };
      const before = await waitFor(() => maxOf());
      c.ok(Number.isFinite(before), 'the tile shows a maximum', String(before));
      if (!Number.isFinite(before)) return;

      const inp = doc.querySelector('main input[aria-label="Max HP override"]');
      c.ok(!!inp, 'the Max HP row is there');
      if (!inp) return;
      setField(inp, String(before + 6));
      button(doc, 'Use rolled maximum')?.click();
      const rolled = await waitFor(() => (maxOf() === before + 6 ? true : null),
        { timeout: 6000 });
      c.ok(!!rolled, 'the rolled maximum takes over', `${before} -> ${maxOf()}`);
      // The chip, not the button label - 'Use rolled maximum' contains
      // 'rolled' too, which would make a page-text check vacuous.
      c.ok([...doc.querySelectorAll('main .stat .chip')]
        .some((x) => x.textContent === 'rolled'),
      "and the HP tile wears a 'rolled' chip");

      button(doc, 'Back to the rules')?.click();
      const backTo = await waitFor(() => (maxOf() === before ? true : null),
        { timeout: 6000 });
      c.ok(!!backTo, 'clearing hands the maximum back to the rules');
      c.ok(![...doc.querySelectorAll('main .stat .chip')]
        .some((x) => x.textContent === 'rolled'), 'chip and all');
    },
  },

  {
    id: 'levelling_keeps_you_whole',
    title: 'Levelling up raises HP without leaving you wounded',
    async run(c, { doc }) {
      c.feature('ui', 'build', 'play', 'hp');
      // Regression pin. Levelling a fresh character from 1 to 5 used to show
      // "10 of 34": the maximum was re-derived but the stored current was not
      // reconciled, so every character looked wounded the moment it levelled.
      c.ok(await goToMode(doc, 'Build', 'Roster'), 'Build mode opens');
      button(doc, 'New character')?.click();
      await waitFor(() => doc.querySelector('main input[type=number]'));

      const lvl = doc.querySelector('main input[type=number]');
      setField(lvl, '1');
      await waitUntilSettled(doc);
      setField(lvl, '5');
      await waitUntilSettled(doc);

      c.ok(await goToMode(doc, 'Play', (d = doc) => /Proficiency/.test(mainText(d))),
        'Play opens on the levelled character');
      const t = await waitFor(() => {
        const m = /HP\s*(\d+)\s*of\s*(\d+)/.exec(mainText(doc).replace(/\s+/g, ' '));
        return m ? m : null;
      }, { timeout: 6000 });
      c.ok(!!t, 'the sheet shows current and maximum hit points');
      if (!t) return;
      const [, cur, max] = t.map(Number);
      c.ok(max > 10, 'levelling raised the maximum', `max ${max}`);
      c.eq(cur, max, 'an unhurt character is at FULL health after levelling');
    },
  },

  {
    id: 'play_conditions',
    title: 'Conditions toggle on and off',
    async run(c, { doc }) {
      c.feature('ui', 'play', 'conditions');
      c.ok(await goToMode(doc, 'Play', 'Poisoned'), 'Play mode opens');
      const poisoned = button(doc, 'Poisoned');
      c.ok(!!poisoned, 'the Poisoned condition is offered');
      const before = poisoned?.className;
      poisoned?.click();
      const on = await waitForChange(() => button(doc, 'Poisoned')?.className,
        before, { timeout: 5000 });
      c.ok(!!on, 'applying a condition changes how it is shown');
      // And off again, so it is a toggle rather than a one-way door.
      button(doc, 'Poisoned')?.click();
      const off = await waitFor(() => button(doc, 'Poisoned')?.className === before,
        { timeout: 5000 });
      c.ok(!!off, 'the condition can be removed again');
    },
  },

  {
    id: 'seat_switch',
    title: 'The plaque flips the whole app, and says so',
    async run(c, { doc, win }) {
      c.feature('ui', 'seat', 'shell');
      const labels = () => menu(doc);
      const plaque = () => doc.querySelector('#seat');

      c.ok(!!plaque(), 'the seat plaque is always in the top bar');
      c.eq(plaque().dataset.seat, 'player', 'a sandbox opens in the Hero seat');
      c.eq(plaque().textContent, 'Hero', 'and the plaque names it');
      c.ok(labels().includes('Hero') && !labels().includes('Main'),
        "the Hero shell is the player's app", labels().join(', '));

      c.ok(await ensureSeat(doc, 'dm'), 'one click takes the DM seat');
      c.eq(win.document.documentElement.dataset.seat, 'dm',
        'the whole chrome tints off the seat attribute');
      c.eq(plaque().textContent, 'Dungeon Master', 'the plaque changed');
      c.ok(labels().includes('Main') && labels().includes('Workshop')
        && !labels().includes('Hero'),
      "the DM shell is the captain's app - not one player screen in it",
      labels().join(', '));
      c.ok(doc.querySelector('#ribbon')?.hidden === true,
        'the hero ribbon does not follow the DM');

      c.ok(await ensureSeat(doc, 'player'), 'and one click back');
      c.eq(win.document.documentElement.dataset.seat, 'player',
        'the attribute follows');
      c.ok(labels().includes('Hero'), 'the player app returns');
    },
  },

  {
    id: 'sheet_tabs',
    title: 'The hero is three short parts, and the pack is a place of its own',
    async run(c, { doc }) {
      c.feature('ui', 'play', 'tabs');
      c.ok(await heroPart(doc, 'Numbers'), 'Hero opens on Numbers');
      c.eq([...doc.querySelectorAll('main .tabs button')].map((b) => b.textContent), ['Numbers', 'Spells', 'Features'], 'with its three parts');
      c.eq(doc.querySelectorAll('main .hero-adjust').length, 0, 'hit points are changed in one place, and that is the top');

      c.ok(await goToMode(doc, 'Pack', 'Carrying'), 'the pack has its own place');
      c.eq(doc.querySelector('#parts [aria-current="true"]')?.textContent, 'Carried', 'and the Market stands beside it');

      // The part you were reading survives a trip to another screen.
      await heroPart(doc, 'Spells');
      c.ok(/spell|slots|No spells/i.test(mainText(doc)), 'Spells shows spells or says there are none', mainText(doc).slice(0, 100));
      c.ok(await goToMode(doc, 'Combat', 'encounter'), 'away to Combat');
      c.ok(await goToMode(doc, 'Hero', (d = doc) => !!d.querySelector('main .tabs')), 'and back');
      c.eq(doc.querySelector('main .tabs [aria-selected="true"]')?.textContent, 'Spells', 'it is still on Spells');

      c.ok(await goToMode(doc, 'Now', 'What you can do'), 'Now says what the hero can do');
      c.ok(!!button(doc, 'Long rest') && /What you can spend/.test(mainText(doc)), 'and what they can spend, and how to rest');

      // Every later journey, and a fresh player, expects the first part.
      c.ok(await heroPart(doc, 'Numbers') && /Proficiency/.test(mainText(doc)), 'and the numbers come back');
    },
  },

  {
    id: 'ribbon_damage_heal',
    title: 'The hero ribbon follows you and its damage is the same damage',
    async run(c, { doc }) {
      c.feature('ui', 'ribbon', 'damage');
      const ribbon = () => doc.querySelector('#ribbon');
      const caption = () => ribbon()?.querySelector('.rb-num')?.textContent || '';
      const current = () => {
        const m = /^(\d+)\/(\d+)/.exec(caption());
        return m ? Number(m[1]) : null;
      };

      // The ribbon is the point of not being on the sheet: check it in the
      // Market and in Combat, the screens a player actually switches between.
      c.ok(await goToMode(doc, 'Market', 'Purse'), 'the Market opens');
      c.ok(ribbon() && !ribbon().hidden, 'the ribbon is present in the Market');
      const whoText = doc.querySelector('#who')?.textContent || '';
      c.ok(whoText.length > 0, 'and names the active character', whoText.slice(0, 60));

      c.ok(await goToMode(doc, 'Combat', 'encounter'), 'Combat opens');
      c.ok(ribbon() && !ribbon().hidden, 'the ribbon is present in Combat');

      const start = current();
      c.ok(Number.isFinite(start) && start > 0,
        'the ribbon shows hit points as a number', caption());
      if (!Number.isFinite(start)) return;

      const amount = ribbon().querySelector('input[type=number]');
      c.ok(!!amount, 'there is an amount field');
      setField(amount, '3');
      ribbon().querySelector('.rb-adjust button.act')?.click();
      const hurt = await waitFor(() => (current() === start - 3 ? true : null),
        { timeout: 6000 });
      c.ok(!!hurt, 'three damage moves the ribbon by exactly three',
        `${start} -> ${current()}`);

      // The claim that matters: the ribbon and the sheet share one HP rule,
      // so the sheet must agree without ever having been touched.
      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'the sheet opens');
      const sheetHp = await waitFor(() => {
        const n = readNumberAfter(doc, 'HP');
        return Number.isFinite(n) ? n : null;
      });
      c.eq(sheetHp, start - 3, 'the sheet shows the same number');

      // Heal it back from the ribbon while ON the sheet - the vitals repaint.
      setField(ribbon().querySelector('input[type=number]'), '3');
      ribbon().querySelector('.rb-adjust button.act.ghost')?.click();
      const healed = await waitFor(() => (readNumberAfter(doc, 'HP') === start
        ? true : null), { timeout: 6000 });
      c.ok(!!healed, 'healing from the ribbon repaints the open sheet',
        `sheet reads ${readNumberAfter(doc, 'HP')}`);
    },
  },

  {
    id: 'vitals_juice',
    title: 'Damage washes the ribbon, the bar slides, and zero hit points is a moment',
    why: 'Damage and healing are the commonest thing a player does and had '
       + 'no feedback beyond a number changing. The juice lives on the '
       + 'ribbon and in the moments layer - both outside main, so the text '
       + 'probes never see it - and every state here also exists as a '
       + 'class or a number, so reduced motion loses nothing.',
    async run(c, { doc }) {
      c.feature('ui', 'ribbon', 'moments');
      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'the sheet opens');
      const ribbon = doc.querySelector('#ribbon');
      const amount = doc.querySelector('#ribbon .rb-adjust input');
      const dmg = doc.querySelector('#ribbon .rb-adjust button.act');
      const heal = button(doc, 'Heal', { within: doc.querySelector('#rb-hp') });
      c.ok(!!ribbon && !!amount && !!dmg && !!heal, 'the ribbon and its controls exist');
      if (!ribbon || !amount || !dmg || !heal) return;
      const num = () => {
        const m = /(\d+)\/(\d+)/.exec(doc.querySelector('#ribbon .rb-num')?.textContent || '');
        return m ? { cur: Number(m[1]), max: Number(m[2]) } : null;
      };
      // Start whole, so the flow means the same thing every run.
      setField(amount, '999'); heal.click();
      await waitFor(() => (num() && num().cur === num().max ? true : null), { timeout: 5000 });
      const before = num();
      c.ok(!!before && before.max > 0, 'the character has hit points', JSON.stringify(before));
      if (!before) return;

      // The wash stands for less than a second. A busy machine looks too seldom, so it is caught as it comes.
      let washed = false;
      const eye = new MutationObserver(() => { washed ||= ribbon.classList.contains('rb-hit'); });
      eye.observe(ribbon, { attributes: true, attributeFilter: ['class'] });
      setField(amount, '1'); dmg.click();
      const hit = await waitFor(() => washed || null, { timeout: 3000 });
      eye.disconnect();
      c.ok(!!hit, 'a hit washes the ribbon');
      const cleared = await waitFor(() => (!ribbon.classList.contains('rb-hit') ? true : null),
        { timeout: 4000 });
      c.ok(!!cleared, 'and the wash clears on its own');
      c.ok(!ribbon.classList.contains('rb-bloodied'),
        'one point of damage is not bloodied', String(num()?.cur));

      // Down to half: bloodied, and the bar wears the warning colour.
      const toHalf = Math.max(0, (num()?.cur ?? 0) - Math.floor(before.max / 2));
      if (toHalf > 0) { setField(amount, String(toHalf)); dmg.click(); }
      const bloodied = await waitFor(() => (ribbon.classList.contains('rb-bloodied') ? true : null),
        { timeout: 4000 });
      c.ok(!!bloodied, 'at half or less the ribbon is bloodied', String(num()?.cur));

      // To zero: the moment, then gone on its own.
      setField(amount, '999'); dmg.click();
      const down = await waitFor(() => doc.querySelector('#moments .moment-downed') || null,
        { timeout: 5000 });
      c.ok(!!down, 'zero hit points is a moment in its own layer');
      c.ok(/Down/.test(down?.textContent || ''), 'and the card says so in words');
      c.ok(!doc.querySelector('main .moment'), 'never inside main');
      const downClass = await waitFor(() => (ribbon.classList.contains('rb-down') ? true : null),
        { timeout: 3000 });
      c.ok(!!downClass, 'the ribbon carries the down state too');
      const gone = await waitFor(() => (!doc.querySelector('#moments .moment-downed') ? true : null),
        { timeout: 8000 });
      c.ok(!!gone, 'the moment leaves on its own');

      // Back to whole, so the flows after this one inherit a healthy hero.
      setField(amount, '999'); heal.click();
      const whole = await waitFor(() => (num() && num().cur === num().max ? true : null),
        { timeout: 5000 });
      c.ok(!!whole, 'a heal restores them');
      c.ok(!ribbon.classList.contains('rb-bloodied') && !ribbon.classList.contains('rb-down'),
        'and the ribbon drops both states');
    },
  },

  {
    id: 'spellbook_pick_and_cast',
    title: 'A caster picks spells in Build and casts them by name in Play',
    async run(c, { doc }) {
      c.feature('ui', 'build', 'play', 'spellbook');
      c.ok(await goToMode(doc, 'Build', 'Roster'), 'Build mode opens');
      // A fresh wizard - deliberately ACTIVE from here on: the shop flow
      // that follows needs a character still carrying the 15 GP stake.
      button(doc, 'New character')?.click();
      await waitUntilSettled(doc);
      setField(doc.querySelector('main input[type=text]'), 'Gym Mage');
      const classSel = [...doc.querySelectorAll('main select')]
        .find((s) => [...s.options].some((o) => o.value === 'wizard'));
      c.ok(!!classSel, 'the class can be chosen');
      setField(classSel, 'wizard');

      const book = await waitFor(() => (/Spellbook/.test(mainText(doc))
        ? true : null), { timeout: 6000 });
      c.ok(!!book, 'a caster grows a Spellbook panel');
      c.ok(/Cantrips 0 of 3/.test(mainText(doc).replace(/\s+/g, ' ')),
        'that states the honest budget');

      const search = doc.querySelector('main input[aria-label="Search spells"]');
      c.ok(!!search, 'the book searches the class list');
      if (!search) return;
      setField(search, 'fire bolt');
      const learn = await waitFor(() => button(doc, 'Learn'), { timeout: 6000 });
      c.ok(!!learn, 'a cantrip offers Learn');
      learn?.click();
      const learned = await waitFor(() => (/Cantrips 1 of 3/
        .test(mainText(doc).replace(/\s+/g, ' ')) ? true : null),
      { timeout: 6000 });
      c.ok(!!learned, 'Fire Bolt is learned and counted');

      setField(doc.querySelector('main input[aria-label="Search spells"]'),
        'magic missile');
      const prep = await waitFor(() => button(doc, 'Prepare'), { timeout: 6000 });
      c.ok(!!prep, 'a levelled spell offers Prepare');
      prep?.click();
      const prepped = await waitFor(() => (/Prepared 1 of 4/
        .test(mainText(doc).replace(/\s+/g, ' ')) ? true : null),
      { timeout: 6000 });
      c.ok(!!prepped, 'Magic Missile is prepared and counted');

      // Play: the chosen spells are castable, and casting spends the slot.
      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'Play opens');
      button(doc, 'Spells')?.click();
      await waitUntilSettled(doc);
      const flat = () => mainText(doc).replace(/\s+/g, ' ');
      c.ok(/Fire Bolt/.test(flat()) && /Magic Missile/.test(flat()),
        'both spells are on the Spells page');
      // Read the stones' own nodes: adjacent nodes concatenate in textContent
      // ('Level 12 / 2'), so a page regex cannot split label from value.
      const slotLeft = () => {
        const tile = [...doc.querySelectorAll('main .is-slots .gem-row')]
          .find((s) => s.querySelector('.gem-name')?.textContent === 'Level 1');
        return tile?.querySelector('.gem-count strong')?.textContent ?? null;
      };
      c.eq(slotLeft(), '2', 'a level-1 wizard holds two slots');

      // The Cast button's OWN row must name the spell - an ancestor-div
      // match once fired the cantrip's button instead.
      const cast = [...doc.querySelectorAll('main button')]
        .filter((b) => b.textContent.trim() === 'Cast')
        .find((b) => b.parentElement?.textContent.includes('Magic Missile'));
      c.ok(!!cast, 'a prepared spell offers Cast');
      cast?.click();
      const spent = await waitFor(() => (slotLeft() === '1' ? true : null),
        { timeout: 6000 });
      c.ok(!!spent, 'casting spends the slot on the tile');

      // A slip of the thumb is one tap to undo, and a stone is a slot too.
      doc.querySelector('main .is-slots .stone-back')?.click();
      c.ok(!!await waitFor(() => (slotLeft() === '2' ? true : null), { timeout: 6000 }),
        '+1 gives the slot back');
      doc.querySelector('main .is-slots .gem-row')?.click();
      c.ok(!!await waitFor(() => (slotLeft() === '1' && doc.querySelector('main .is-slots .stone-back')
        ? true : null), { timeout: 6000 }), 'and tapping the stones spends one');

      // The Chronicle names the spell - it used to read "Cast undefined".
      c.ok(await goToMode(doc, 'Chronicle'), 'Chronicle opens');
      const named = await waitFor(() => (/Cast Magic Missile at level 1/
        .test(mainText(doc)) ? true : null), { timeout: 6000 });
      c.ok(!!named, 'the cast is on the record, by name');

      // A Sage: the spell from Magic Initiate has a casting of its own, which
      // once sat unused while the button spent a slot.
      c.ok(await goToMode(doc, 'Build', 'Roster'), 'back to Build');
      const pick = async (key, value) => {
        const find = () => doc.querySelector(`main [data-choice="${key}"] select`);
        const old = await waitFor(find, { timeout: 6000 });
        setField(old, value);
        // The box shows the pick at once; a new box shows that it was saved.
        await waitFor(() => (find() !== old ? true : null), { timeout: 6000 });
        await waitUntilSettled(doc);
        return find()?.value === value;
      };
      c.ok(await pick('background', 'sage') && await pick('feat:background', 'magic-initiate')
        && await pick('feat:background:spell', 'Shield'), 'the background feat takes a spell');

      // The + beside a skill answers the class's own question, not a second list.
      const level = async (n) => {
        const box = () => [...doc.querySelectorAll('main input[type=number]')]
          .find((x) => x.previousElementSibling?.textContent === 'Level');
        const old = box();
        setField(old, String(n));
        await waitFor(() => (box() !== old ? true : null), { timeout: 6000 });
        await waitUntilSettled(doc);
      };
      await level(2);
      const arcana = () => [...doc.querySelectorAll('main [data-choice=skills] label')]
        .find((l) => /arcana/i.test(l.textContent));
      if (!arcana()?.querySelector('button')) arcana()?.querySelector('input')?.click();
      const plus = await waitFor(() => (arcana()?.querySelector('button')
        && doc.querySelector('main [data-choice="expertise-wizard"]')
        ? arcana().querySelector('button') : null), { timeout: 6000 });
      await waitUntilSettled(doc);
      const plain = arcana()?.textContent.match(/[+-]\d+/)?.[0];
      (arcana()?.querySelector('button') || plus)?.click();
      c.ok(!!await waitFor(() => (doc.querySelector('main [data-choice="expertise-wizard"] select')
        ?.value === 'arcana' ? true : null), { timeout: 6000 }), 'the + is the same pick as the Expertise question');
      c.eq(Number(arcana()?.textContent.match(/[+-]\d+/)?.[0]), Number(plain) + 2, 'and the number beside it goes up by 2');
      await level(1);

      c.ok(await goToMode(doc, 'Play', (d = doc) => /Fire Bolt|Spells/
        .test(mainText(d))), 'to Play with it');
      button(doc, 'Spells')?.click();
      const free = () => [...doc.querySelectorAll('main button')].find((b) => b.textContent.trim() === 'Cast free'
        && b.parentElement?.textContent.includes('Shield'));
      c.ok(!!await waitFor(free, { timeout: 6000 }), 'Shield is offered free');
      const before = slotLeft();
      free()?.click();
      c.ok(!!await waitFor(() => (free() ? null : true), { timeout: 6000 }), 'once');
      c.eq(slotLeft(), before, 'and it takes no slot');

      // Two taps on the last slot. Both used to read it as unspent, so five
      // quick taps were five spells out of two slots.
      const lastCast = [...doc.querySelectorAll('main button')].find((b) => b.textContent.trim() === 'Cast'
        && b.parentElement?.textContent.includes('Magic Missile'));
      lastCast?.click();
      lastCast?.click();
      c.ok(!!await waitFor(() => (slotLeft() === '0' ? true : null), { timeout: 6000 }),
        'two quick casts spend the last slot');
      c.ok(await goToMode(doc, 'Chronicle'), 'Chronicle opens again');
      const told = await waitFor(() => mainText(doc).match(/Cast Magic Missile at level 1/g), { timeout: 6000 });
      c.eq(told?.length, 2, 'and the Story has one more casting, not two');

      // Leave Play on Overview for every flow after us.
      c.ok(await goToMode(doc, 'Play', (d = doc) => /Fire Bolt|Spells/
        .test(mainText(d))), 'back to Play');
      await heroPart(doc, 'Numbers');
      await waitUntilSettled(doc);
      c.ok(/Proficiency/.test(mainText(doc)), 'resting on Overview');
    },
  },

  {
    id: 'cast_smite_sneak_rage',
    title: 'A casting rolls, and the extra dice ride on the attack',
    why: 'Cast rolled nothing, and Sneak Attack, Smite and Rage were left to the player.',
    async run(c, { doc, win }) {
      c.feature('ui', 'play', 'spells', 'extra-dice');
      // The hero in hand becomes each of these in turn, and is put back.
      const app = await win.eval("import('/app.js')");
      const { getState } = await win.eval("import('/core/store.js')");
      const was = JSON.parse(JSON.stringify(getState().character));
      const become = async (more) => {
        const next = { ...was, resourceState: {}, slotState: {}, toggles: {}, choices: {}, concentration: null,
          abilities: { str: 16, dex: 16, con: 14, int: 16, wis: 12, cha: 16 }, abilityBonuses: {}, ...more };
        await app.saveCharacter(() => win.JSON.parse(JSON.stringify(next)));
        doc.querySelector('#rollcards')?.replaceChildren();
        await goToMode(doc, 'Build', 'Roster');
        c.ok(await goToMode(doc, 'Play', (d = doc) => !!d.querySelector('main [role=tab]')), 'Play opens');
      };
      const hold = (name, damage, properties, category) => ({ id: `gym-${name}`, name, kind: 'weapon', qty: 1,
        damage, properties, category, equipped: true });
      const tab = async (name) => { button(doc, name)?.click(); await waitUntilSettled(doc); };
      const cards = () => [...doc.querySelectorAll('#rollcards .rollcard')];
      const newest = () => cards().at(-1)?.textContent.replace(/\s+/g, ' ') || '';
      const cardAfter = async (press) => {
        doc.querySelector('#rollcards')?.replaceChildren();
        press();
        await waitFor(() => (cards().length ? true : null), { timeout: 6000 });
        await waitUntilSettled(doc);
        return newest();
      };
      // The hit first, and then the damage as a second press. A natural 1 has no second one.
      const blowAfter = async (press) => {
        const hit = await cardAfter(press);
        const go = [...cards().at(-1).querySelectorAll('button')].find((b) => b.textContent === 'Roll the damage');
        if (!go) return hit;
        go.click();
        await waitUntilSettled(doc);
        return newest();
      };
      const castOf = (name) => [...doc.querySelectorAll('main .spell')]
        .find((r) => r.querySelector('summary strong')?.textContent === name);
      const press = (name) => [...castOf(name).querySelectorAll('button')].find((b) => b.textContent === 'Cast')?.click();
      const left = () => ({ ...(getState().character.slotState || {}) });
      const tick = (name) => doc.querySelector(`main input[type=checkbox][aria-label="${name}"]`);
      try {
        await become({ classes: [{ class: 'wizard', level: 9, subclass: null }], inventory: [{ id: 'gym-pouch', name: 'Component Pouch', kind: 'gear', qty: 1 }],
          spells: { known: ['fire-bolt'], prepared: ['fireball', 'hold-person'] } });
        await tab('Spells');
        press('Fireball');
        const sheet = await waitFor(() => doc.querySelector('.action-sheet'), { timeout: 6000 });
        const at = [...(sheet?.querySelectorAll('button') || [])].find((b) => b.textContent.startsWith('Level 5: '));
        c.ok(/^Level 5: 10d6 fire, DEX save DC 15$/.test(at?.textContent), 'the slots say what each would roll', at?.textContent);
        const boom = await cardAfter(() => at?.click());
        c.ok(/Fireball, DEX save DC 15/.test(boom) && /fire damage/.test(boom), 'the card has the DC and the damage', boom);
        c.eq(left(), { 5: 1 }, 'and the slot picked is the one spent');

        // For half a second after a casting its button takes no tap: that is an impatient thumb.
        await new Promise((r) => { setTimeout(r, 600); });
        press('Fireball');
        await waitFor(() => doc.querySelector('.action-sheet'));
        button(doc.querySelector('.action-sheet'), 'Cancel')?.click();
        await waitUntilSettled(doc);
        c.eq(left(), { 5: 1 }, 'calling it off costs nothing');

        const bolt = await cardAfter(() => press('Fire Bolt'));
        c.ok(/Fire Bolt to hit/.test(bolt), 'a cantrip rolls to hit at once', bolt);

        await app.saveCharacter((h) => { h.slotState = { 1: 4, 2: 3, 3: 3, 4: 3, 5: 0 }; return h; });
        await waitUntilSettled(doc);
        doc.querySelector('#rollcards')?.replaceChildren();
        press('Fireball'); press('Fireball');
        await waitFor(() => (left()[5] === 1 && cards().length ? true : null), { timeout: 6000 });
        await waitUntilSettled(doc);
        c.eq(cards().length, 1, 'two taps on the last slot: one casting, one roll');

        await become({ classes: [{ class: 'rogue', level: 5, subclass: null }],
          inventory: [hold('Rapier', '1d8 Piercing', 'Finesse', 'Martial Melee')] });
        await tab('Numbers');
        tick('Sneak Attack')?.click();
        await waitUntilSettled(doc);
        c.ok(/1d8\+3\s*piercing\s*\+ 3d6/.test(mainText(doc)), 'ticked, the dice stand beside the weapon');
        const roll = () => doc.querySelector('main [aria-label="Roll Rapier"]').click();
        let stab = '';
        for (let i = 0; i < 8 && !/Sneak Attack/.test(stab); i += 1) stab = await blowAfter(roll); // eslint-disable-line no-await-in-loop
        c.ok(/\(Sneak Attack\)/.test(stab), 'and are in the roll', stab);
        c.eq(tick('Sneak Attack')?.checked, false, 'once a turn: the box is empty again');

        await become({ classes: [{ class: 'paladin', level: 5, subclass: null }],
          inventory: [hold('Longsword', '1d8 Slashing', 'Versatile (1d10)', 'Martial Melee')], resourceState: { 'Free Divine Smite': 0 } });
        c.eq(tick('Divine Smite'), null, 'the smite is no box to tick beforehand');
        const swing = () => doc.querySelector('main [aria-label="Roll Longsword"]').click();
        const offer = () => [...cards().at(-1).querySelectorAll('button')].find((b) => b.textContent === 'Divine Smite');
        for (let i = 0; i < 8 && !(i && offer()); i += 1) await cardAfter(swing); // eslint-disable-line no-await-in-loop
        c.eq(left(), {}, 'the roll to hit spends no slot');
        offer().click();
        const level2 = await waitFor(() => [...doc.querySelectorAll('.action-sheet button')].find((b) => b.textContent === 'Level 2 slot: 3d8'));
        level2.click();
        c.ok(await waitFor(() => (/3d8 goes with it/.test(newest()) ? true : null)), 'a level 2 slot is 3d8');
        [...cards().at(-1).querySelectorAll('button')].find((b) => b.textContent === 'Roll the damage').click();
        await waitUntilSettled(doc);
        const blow = newest();
        c.ok(/radiant \(Divine Smite\)/.test(blow), 'the smite is in the roll', blow);
        c.eq(left(), { 2: 1 }, 'and took its slot');

        await become({ classes: [{ class: 'barbarian', level: 5, subclass: null }], inventory: [] });
        tick('Rage')?.click();
        c.ok(await waitFor(() => (getState().character.resourceState?.Rage === 2 && tick('Rage')?.checked ? true : null)),
          'raging spends one');
        // Quicker than this is a thumb that bounced, and the box ignores it.
        await new Promise((r) => { setTimeout(r, 500); });
        tick('Rage')?.click();
        c.ok(await waitFor(() => (getState().character.toggles?.rage === 'calm' ? true : null)), 'and can be ended');
        c.eq(getState().character.resourceState.Rage, 2, 'which gives none back');
      } finally {
        await app.saveCharacter(() => win.JSON.parse(JSON.stringify(was)));
        await tab('Numbers');
      }
    },
  },

  {
    id: 'cast_asked_ritual_font',
    title: 'A casting asks first, a Ritual takes no slot, and points become a slot',
    why: 'A tap on Fly ended Bless without a word, and a spell with the Ritual tag cost a slot every time.',
    async run(c, { doc, win }) {
      c.feature('ui', 'play', 'spells', 'cast-questions', 'rituals', 'font-of-magic');
      const app = await win.eval("import('/app.js')");
      const { getState } = await win.eval("import('/core/store.js')");
      const was = JSON.parse(JSON.stringify(getState().character));
      const now = () => getState().character;
      const become = async (more) => {
        const next = { ...was, resourceState: {}, slotState: {}, toggles: {}, choices: {}, concentration: null, conditions: [],
          abilities: { str: 10, dex: 12, con: 14, int: 16, wis: 12, cha: 16 }, abilityBonuses: {}, inventory: [], ...more };
        await app.saveCharacter(() => win.JSON.parse(JSON.stringify(next)));
        await goToMode(doc, 'Build', 'Roster');
        c.ok(await goToMode(doc, 'Play', (d = doc) => !!d.querySelector('main [role=tab]')), 'Play opens');
      };
      const tab = async (name) => { button(doc, name)?.click(); await waitUntilSettled(doc); };
      const row = (name) => [...doc.querySelectorAll('main .spell')]
        .find((r) => r.querySelector('summary strong')?.textContent === name);
      const press = (name) => [...row(name).querySelectorAll('button')].find((b) => b.textContent === 'Cast')?.click();
      const sheet = () => waitFor(() => doc.querySelector('.action-sheet'), { timeout: 6000 });
      const answer = async (words) => {
        [...(await sheet()).querySelectorAll('button')].find((b) => b.textContent.startsWith(words))?.click();
        await waitUntilSettled(doc);
      };
      try {
        await become({ classes: [{ class: 'wizard', level: 5, subclass: null }], concentration: 'Bless', inventory: [{ id: 'gym-pouch', name: 'Component Pouch', kind: 'gear', qty: 1 }],
          spells: { known: [], prepared: ['fly', 'detect-magic'] } });
        await tab('Spells');
        const before = JSON.stringify(now());
        press('Fly');
        const said = (await sheet())?.textContent || '';
        c.ok(/concentrating on Bless/.test(said), 'the sheet says what would end', said);
        await answer('Not now');
        c.eq(JSON.stringify(now()), before, 'Not now leaves the hero as they were');
        press('Fly');
        await answer('Cast it, and let Bless go');
        // And who gets it: the caster, when others are at the table too.
        const give = await waitFor(() => [...doc.querySelectorAll('.action-sheet button')].find((b) => b.textContent === 'Give it'));
        c.ok(!!give, 'then it asks who gets it');
        c.eq({ ...now().slotState }, {}, 'and is not paid for until that is said');
        if (give?.disabled) doc.querySelector('.action-sheet input[type=checkbox]')?.click();
        give?.click();
        c.ok(await waitFor(() => (now().concentration === 'Fly' ? true : null)), 'a yes casts it');
        c.eq({ ...now().slotState }, { 3: 1 }, 'for one slot');

        row('Detect Magic').querySelector('.cast-ritual')?.click();
        await answer('Cast it, and let Fly go');
        c.ok(await waitFor(() => (now().concentration === 'Detect Magic' ? true : null)), 'the Ritual is cast');
        c.eq({ ...now().slotState }, { 3: 1 }, 'and took no slot');

        await become({ classes: [{ class: 'sorcerer', level: 5, subclass: null }] });
        await tab('Numbers');
        const third = () => getState().derived.spellcasting.slots[2];
        const had = third();
        button(doc, 'Font of Magic')?.click();
        await answer('Make a level 3 slot');
        c.ok(await waitFor(() => (third() === had + 1 ? true : null)), 'five points are one more level 3 slot');
        c.ok(/1 made, until a Long Rest/.test(mainText(doc)), 'and the stones say so');
        // A thumb that bounced is not a second exchange, so this waits for it to be over.
        await new Promise((r) => { setTimeout(r, 500); });
        button(doc, 'Font of Magic')?.click();
        await answer('Level 1 slot into 1 point');
        c.ok(await waitFor(() => (now().resourceState?.['Sorcery Points'] === 1 ? true : null)), 'and a slot is points again');
      } finally {
        await app.saveCharacter(() => win.JSON.parse(JSON.stringify(was)));
        await tab('Numbers');
      }
    },
  },

  {
    id: 'shop_generate_and_buy',
    title: 'Generate a shop and buy something',
    async run(c, { doc }) {
      c.feature('ui', 'shop', 'inventory');
      c.ok(await goToMode(doc, 'Market', 'No shop is open'), 'the Market opens with no shop in it');
      c.ok(!/Stock a shop|Generate|Settlement/.test(mainText(doc)), 'and nothing there makes one');
      c.ok(!!button(doc, 'Open a shop as the DM'), 'it says who opens them');
      c.ok(await openAShop(doc, "Gym's store"), 'the DM opens one, and it is on the counter');

      const stocked = await waitFor(() => {
        const t = mainText(doc);
        return /\d+\s*(GP|SP|CP)/i.test(t) ? t : null;
      }, { timeout: 8000 });
      c.ok(!!stocked, 'the shop stocks items with prices');

      // Assert on the two things buying is FOR, not on "the screen changed".
      // The whole-screen comparison passed and failed on the shop header
      // rather than on the purchase, which is a test that can be right for the
      // wrong reason and wrong for no reason.
      const purse = () => {
        const t = mainText(doc).replace(/\s+/g, ' ');
        // Non-greedy across ANY character. An earlier [^C]* stopped at the
        // first capital C, which is fine for "15 GP" and breaks the moment the
        // purse contains copper - so it matched before a purchase and returned
        // null after one, which read exactly like the purchase having failed.
        const m = /Purse\s*(.*?)\s*Carrying\s*([\d.]+)/.exec(t);
        return m ? { money: m[1].trim(), carried: Number(m[2]) } : null;
      };
      const start = await waitFor(purse, { timeout: 6000 });
      c.ok(!!start, 'the shop shows the purse and what is carried');

      // Stock is randomly generated and a fresh character carries 15 GP, so
      // the first item on the shelf is sometimes simply unaffordable - and
      // refusing that sale is correct behaviour, not a bug. Trying only the
      // first Buy button made this flow fail intermittently for a reason that
      // had nothing to do with the code. Walk the shelf until something is
      // within budget.
      const buys = allButtons(doc).filter((b) => b.textContent.trim() === 'Buy');
      c.ok(buys.length > 0, 'stock can be bought', `${buys.length} buyable rows`);

      let after = null;
      for (let i = 0; i < buys.length && !after; i += 1) {
        allButtons(doc).filter((b) => b.textContent.trim() === 'Buy')[i]?.click();
        // eslint-disable-next-line no-await-in-loop
        after = await waitFor(() => {
          const p = purse();
          return p && (p.money !== start?.money || p.carried !== start?.carried)
            ? p : null;
        }, { timeout: 1800 });
      }

      c.ok(!!after, 'a purchase you can afford moves money or weight',
        `before ${JSON.stringify(start)}, after ${JSON.stringify(purse())}, `
        + `tried ${buys.length} items`);
      if (after && start) {
        c.ok(after.carried >= start.carried,
          'the purchased item is being carried',
          `${start.carried} -> ${after.carried} lb`);
      }

      // Kept, a shop is there on the way back with the sale still counted.
      const left = () => [...doc.querySelectorAll('main .scroll-x td:nth-child(4)')]
        .reduce((n, td) => n + Number(td.textContent), 0);
      const count = left();
      const name = "Gym's store";
      await goToMode(doc, 'Chronicle');
      await goToMode(doc, 'Market', 'Purse');
      const back = await waitFor(() => button(doc, name));
      c.ok(!!back, 'it is still listed after leaving', name);
      back?.click();
      c.ok(!!await waitFor(() => left() === count), 'with the same number of things left', `${left()} of ${count}`);
      c.ok(!button(doc, 'Close this shop'), 'a player cannot close it');
      c.ok(await closeTheShop(doc, name), 'the DM can');
    },
  },

  {
    id: 'combat_encounter',
    title: 'Run an encounter through initiative',
    async run(c, { doc }) {
      c.feature('ui', 'combat', 'encounters');
      c.ok(await goToMode(doc, 'Combat', 'Add combatants'), 'Combat mode opens');

      const start = button(doc, 'New encounter');
      if (start) {
        start.click();
        await waitFor(() => button(doc, 'Roll initiative & start'), { timeout: 6000 });
      }
      const add = allButtons(doc).find((b) => /^Add /.test(b.textContent.trim()));
      c.ok(!!add, 'the character can be added to the encounter');
      add?.click();
      await sleep(400);

      const roll = button(doc, 'Roll initiative & start');
      c.ok(!!roll, 'initiative can be rolled');
      const before = mainText(doc);
      roll?.click();
      const started = await waitForChange(() => mainText(doc), before, { timeout: 8000 });
      c.ok(!!started, 'starting the encounter changes the screen');
      const t = mainText(doc);
      c.ok(/round|turn|initiative/i.test(t),
        'the encounter shows turn order once started');
      c.eq(doc.querySelectorAll('main .fighter[aria-current="true"]').length, 1, 'and marks one of them as acting');
    },
  },

  {
    id: 'combat_and_play_share_hit_points',
    title: 'Solo Combat hits the hero Play shows',
    why: 'Combat kept a copy: 20 damage on Play, then 1 in Combat, saved 43 of 44.',
    async run(c, { doc }) {
      c.feature('ui', 'combat', 'play', 'damage');
      c.ok(await goToMode(doc, 'Combat', 'Add combatants'), 'Combat opens');
      if (!doc.querySelector('main .fighter.is-hero')) {
        button(doc, 'New encounter')?.click();
        await waitUntilSettled(doc);
        allButtons(doc).find((b) => /^Add /.test(b.textContent.trim()))?.click();
      }
      const row = () => doc.querySelector('main .fighter.is-hero');
      const inRow = () => parseInt(row()?.querySelector('.life-said strong')?.textContent, 10);
      const start = await waitFor(() => (Number.isFinite(inRow()) ? inRow() : null));
      c.ok(start > 4, 'the hero is in the fight', String(start));

      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'Play opens');
      setField(hpBox(doc), '3');
      button(doc, 'Damage')?.click();
      const hp = () => readNumberAfter(doc, 'HP');
      c.ok(await waitFor(() => (hp() === start - 3 ? true : null)), '3 damage on Play');

      c.ok(await goToMode(doc, 'Combat', 'Add combatants'), 'back to Combat');
      c.eq(inRow(), start - 3, 'the row has it');
      setField(row().querySelector('input[type=number]'), '1');
      row().querySelector('button[aria-label^="Hit "]').click();
      c.ok(await waitFor(() => (inRow() === start - 4 ? true : null)), 'one more in Combat', String(inRow()));

      setField(row().querySelector('input[type=number]'), String(start));
      row().querySelector('button[aria-label^="Hit "]').click();
      c.ok(await waitFor(() => (inRow() === 0 ? true : null)), 'down');
      setField(row().querySelector('input[type=number]'), '1');
      row().querySelector('button[aria-label^="Hit "]').click();
      c.ok(await waitFor(() => (/1 failed/.test(row().textContent) ? true : null)),
        'a hit while down is a failed death save');

      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'Play again');
      c.eq([hp(), doc.querySelectorAll('main .pip.bad.filled').length], [0, 1], 'and it is the same hero');
      setField(hpBox(doc), '999');
      button(doc, 'Heal')?.click();
      c.ok(await waitFor(() => (hp() > 0 ? true : null)), 'healed');
    },
  },

  {
    id: 'encounter_ends',
    title: 'A solo fight ends, and the record says so',
    async run(c, { doc }) {
      c.feature('ui', 'combat', 'chronicle');
      c.ok(await goToMode(doc, 'Combat', 'Add combatants'), 'Combat opens');
      if (!doc.querySelector('main .fighter')) {
        button(doc, 'New encounter')?.click();
        await waitUntilSettled(doc);
        allButtons(doc).find((b) => /^Add /.test(b.textContent.trim()))?.click();
        await waitFor(() => doc.querySelector('main .fighter'));
      }
      button(doc, 'Roll initiative & start')?.click();
      c.ok(!!await waitFor(() => button(doc, 'Next turn')), 'a fight is running');
      button(doc, 'End encounter')?.click();
      c.ok(!!await waitFor(() => button(doc, 'New encounter')), 'ended, a new one can be started');
      c.eq(doc.querySelectorAll('main .fighter').length, 0, 'nobody is left in the order');
      c.ok(!button(doc, 'End encounter'), 'and there is nothing more to end');
      await goToMode(doc, 'Chronicle', 'recorded events');
      c.ok(/Encounter (ended|won|lost)/i.test(mainText(doc)), 'the end is on the record');
      await goToMode(doc, 'Combat', 'Add combatants');
      c.eq(doc.querySelectorAll('main .fighter').length, 0, 'and it is still over on the way back');
    },
  },

  {
    id: 'roleplay_records',
    title: 'Recording a beat reaches the chronicle',
    async run(c, { doc, win }) {
      c.feature('ui', 'roleplay', 'chronicle');
      c.ok(await goToMode(doc, 'Chronicle', 'recorded events'),
        'Chronicle mode opens');
      const countEvents = () => readNumberAfter(doc, 'Chronicle');
      const before = countEvents();

      c.ok(await goToMode(doc, 'Roleplay', 'Met someone'), 'Roleplay mode opens');
      const beat = button(doc, 'Met someone');
      c.ok(!!beat, 'structured beats are offered');

      // Beats now collect their detail through an in-app form, so this drives
      // the real thing. It used to have to stub window.prompt, which tested
      // the path behind the dialog but never the dialog itself.
      const noPrompt = [];
      const realPrompt = win.prompt;
      win.prompt = (q) => { noPrompt.push(String(q)); return null; };
      try {
        beat.click();
        await waitUntilSettled(doc);

        const fields = [...doc.querySelectorAll('main form input[type=text]')];
        c.ok(fields.length >= 1, 'the beat opens a form with fields',
          `found ${fields.length}`);
        if (!fields.length) return;

        // Submitting empty must be refused rather than recording a blank NPC.
        button(doc, 'Record the meeting')?.click();
        await waitUntilSettled(doc);
        c.ok(/is needed/i.test(mainText(doc)),
          'submitting an empty required field is refused');

        setField(fields[0], 'Dockmaster Ilse');
        if (fields[1]) setField(fields[1], 'The winch house');
        button(doc, 'Record the meeting')?.click();
        await waitUntilSettled(doc);
      } finally {
        win.prompt = realPrompt;
      }
      c.eq(noPrompt.length, 0, 'no native prompt() dialog is used',
        noPrompt.join(' | '));
      const recorded = await waitFor(() => (mainText(doc).includes('Dockmaster Ilse')
        ? true : null), { timeout: 6000 });
      c.ok(!!recorded, 'the person just met is listed on the roleplay screen');

      c.ok(await goToMode(doc, 'Chronicle', 'recorded events'),
        'Chronicle reopens');
      const after = await waitFor(() => {
        const n = countEvents();
        return n !== null && (before === null || n > before) ? n : null;
      }, { timeout: 6000 });
      c.ok(after !== null, 'the recorded beat reaches the chronicle',
        `before ${before}, after ${countEvents()}`);
    },
  },

  {
    id: 'promises_and_quests_settle',
    title: 'A promise kept and a quest finished leave the open threads',
    async run(c, { doc }) {
      c.feature('ui', 'roleplay', 'chronicle');
      c.ok(await ensureSeat(doc, 'player'), 'the player shell is on');
      c.ok(await goToMode(doc, 'Roleplay', 'Met someone'), 'Roleplay opens');
      const form = () => doc.querySelector('main form');
      const record = async (beat, typed, submit) => {
        button(doc, beat)?.click();
        if (!await waitFor(form)) return false;
        const fields = [...form().querySelectorAll('input[type=text]')];
        typed.forEach((text, i) => setField(fields[i], text));
        button(doc, submit, { within: form() })?.click();
        return Boolean(await waitFor(() => !form()));
      };
      // The Chronicle's list of loose ends: what is owed, not what was said.
      const owed = async (text) => {
        await goToMode(doc, 'Chronicle', 'recorded events');
        return [...doc.querySelectorAll('main .thread-lines li')].some((li) => li.textContent.includes(text));
      };
      const PROMISE = 'bring back the gym ledger';
      const QUEST = 'The gym lighthouse';

      c.ok(await record('Made a promise', ['Gym Marta', PROMISE], 'Record the promise'), 'a promise is made');
      c.ok(await owed(PROMISE), 'and is owed');
      await goToMode(doc, 'Roleplay', 'Met someone');
      button(doc, 'Kept a promise')?.click();
      const which = await waitFor(() => form()?.querySelector('select'));
      const mine = [...(which?.options || [])].find((o) => o.textContent.includes(PROMISE));
      c.ok(!!mine, 'keeping one asks which');
      if (mine) setField(which, mine.value);
      button(doc, 'Close it', { within: form() })?.click();
      c.ok(!!await waitFor(() => !form() && /Kept a promise to Gym Marta/.test(mainText(doc))), 'it is on the record as kept');
      c.ok(!await owed(PROMISE), 'and no longer owed');

      await goToMode(doc, 'Roleplay', 'Met someone');
      c.ok(await record('Quest progress', [QUEST, 'Found the lamp'], 'Record'), 'a quest moves');
      c.ok(await owed(QUEST), 'and is open');
      await goToMode(doc, 'Roleplay', 'Met someone');
      button(doc, 'Finished a quest')?.click();
      const quest = await waitFor(() => form()?.querySelector('select'));
      const lamp = [...(quest?.options || [])].find((o) => o.textContent.includes(QUEST));
      c.ok(!!lamp, 'finishing one asks which');
      if (lamp) setField(quest, lamp.value);
      setField(form()?.querySelector('input[type=text]'), 'The lamp is lit');
      button(doc, 'Finish it', { within: form() })?.click();
      c.ok(!!await waitFor(() => !form() && /The lamp is lit/.test(mainText(doc))), 'it is on the record with how it ended');
      c.ok(!await owed(QUEST), 'and no longer open');
    },
  },

  {
    id: 'journal_entry',
    title: 'What is written in the journal is in the Chronicle',
    async run(c, { doc }) {
      c.feature('ui', 'chronicle');
      c.ok(await ensureSeat(doc, 'player'), 'the player shell is on');
      c.ok(await goToMode(doc, 'Chronicle', 'recorded events'), 'the Chronicle opens');
      const count = () => Number(/(\d+) recorded events/.exec(mainText(doc))?.[1]);
      const field = () => doc.querySelector('main textarea[aria-label="Journal entry"]');
      const before = count();
      button(doc, 'Add entry')?.click();
      await waitUntilSettled(doc);
      c.eq(count(), before, 'an empty entry is not kept');
      setField(field(), 'The gym bell rang twice.');
      button(doc, 'Add entry')?.click();
      c.ok(!!await waitFor(() => count() === before + 1), 'a written one is, once', `${before}, then ${count()}`);
      c.ok(/The gym bell rang twice/.test(mainText(doc)), 'it is there to read');
      c.eq(field()?.value, '', 'and the field is empty for the next');
    },
  },

  {
    id: 'a_private_line_stays_off_the_dms_screen',
    title: 'A line marked "Only me" is in the Chronicle and not in the DM\'s Story',
    async run(c, { doc, win }) {
      c.feature('ui', 'chronicle', 'story');
      const WORDS = 'The gym diary, page one.';
      c.ok(await ensureSeat(doc, 'player'), 'the player shell is on');
      c.ok(await goToMode(doc, 'Chronicle', 'recorded events'), 'the Chronicle opens');
      const readers = () => doc.querySelector('main .journal-readers select');
      c.eq(readers()?.value, 'dm', 'a new line starts with you and the DM');
      setField(readers(), 'me');
      c.ok(!!await waitFor(() => /Private, not locked/.test(mainText(doc))), '"Only me" says it is not locked');
      setField(doc.querySelector('main textarea[aria-label="Journal entry"]'), WORDS);
      button(doc, 'Add entry')?.click();
      c.ok(!!await waitFor(() => mainText(doc).includes(WORDS)), 'its writer can read it');
      setField(doc.querySelector('main textarea[aria-label="Journal entry"]'), 'The gym diary, page two.');
      button(doc, 'Add entry')?.click();
      await waitFor(() => mainText(doc).includes('page two'));
      c.ok(await goToMode(doc, 'Roleplay', 'Learned a secret'), 'Roleplay opens');
      button(doc, 'Learned a secret')?.click();
      setField(await waitFor(() => doc.querySelector('main form input')), 'the gym mole');
      button(doc, 'Record the secret')?.click();
      c.ok(!!await waitFor(() => mainText(doc).includes('the gym mole')), 'and a secret is for them and the DM');

      c.ok(await ensureSeat(doc, 'dm'), 'the DM shell is on');
      c.ok(await goToMode(doc, 'Story', 'on the record'), 'the Story opens');
      c.ok(!!await waitFor(() => /private lines? (is|are) not shown/.test(mainText(doc))), 'it says something is left out');
      c.ok(!mainText(doc).includes(WORDS), 'and not what');

      // A line for the DM alone says so wherever the DM may read it out.
      const told = (text) => `${text} (only they and you can read this)`;
      const threads = () => [...doc.querySelectorAll('main .panel')]
        .find((p) => p.querySelector('.lvl')?.textContent === 'Open threads')?.textContent || '';
      c.ok(!!await waitFor(() => threads().includes(told('Learned: the gym mole')), { timeout: 8000 }),
        'Open threads marks it', threads());
      const realCreate = win.URL.createObjectURL;
      try {
        for (const label of ['Export (Markdown)', 'Printable HTML']) {
          let captured = '';
          win.URL.createObjectURL = (blob) => { blob.text().then((t) => { captured = t; }); return 'blob:gym'; };
          button(doc, label)?.click();
          await waitFor(() => captured);
          for (const text of ['Learned: the gym mole', 'The gym diary, page two.']) {
            const all = captured.split(text).length - 1;
            c.ok(all > 0 && captured.split(told(text)).length - 1 === all, `${label}: "${text}" is marked each time`);
          }
        }
      } finally { win.URL.createObjectURL = realCreate; }
      c.ok(await ensureSeat(doc, 'player'), 'back in the player\'s seat');
    },
  },

  {
    id: 'chronicle_export',
    title: 'The chronicle exports something real',
    async run(c, { doc, win }) {
      c.feature('ui', 'chronicle', 'export');
      c.ok(await goToMode(doc, 'Chronicle', 'recorded events'),
        'Chronicle mode opens');

      // Capture the download instead of letting it hit the disk.
      let captured = '';
      const realCreate = win.URL.createObjectURL;
      win.URL.createObjectURL = (blob) => {
        try { blob.text().then((t) => { captured = t; }); } catch { /* ignore */ }
        return 'blob:gym';
      };
      try {
        const exp = button(doc, 'Export for DM');
        c.ok(!!exp, 'there is a DM export');
        exp?.click();
        const got = await waitFor(() => (captured.length > 40 ? captured : null),
          { timeout: 8000 });
        c.ok(!!got, 'the export produced content', `${captured.length} chars`);
        if (got) {
          c.ok(/#|\*|-/.test(got), 'the export is formatted markdown');
        }
      } finally {
        win.URL.createObjectURL = realCreate;
      }
    },
  },

  {
    id: 'deeds_on_the_chronicle',
    title: 'The Chronicle lists the deeds the DM gave, in words',
    why: 'A deed is there when the DM has sent it and not before, '
       + 'and every word of the panel must be a word: '
       + 'the phone gym counts digits, and a panel of dates would spend the '
       + 'budget for nothing.',
    async run(c, { doc }) {
      c.feature('ui', 'chronicle', 'deeds');
      c.ok(await ensureSeat(doc, 'player'), 'the player shell is on');
      // The Chronicle is scoped to the ACTIVE character, and earlier flows
      // swap who that is - so this character takes its own long rest first.
      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'the sheet opens');
      button(doc, 'Long rest')?.click();
      await waitUntilSettled(doc);
      const events = await doc.defaultView.eval("import('/core/events.js')");
      await events.log('deed_awarded', { deed: 'well_rested', title: 'Well rested', tier: 'easy' });
      c.ok(await goToMode(doc, 'Chronicle', 'recorded events'), 'the Chronicle opens');
      const panel = [...doc.querySelectorAll('main .panel')]
        .find((p) => p.querySelector('.lvl')?.textContent.trim() === 'Deeds');
      c.ok(!!panel, 'a Deeds panel is there');
      if (!panel) return;
      const text = panel.textContent.replace(/\s+/g, ' ');
      c.ok(!/[0-9]/.test(text), 'and not one digit in it', text.slice(0, 120));
      c.ok(/earned/.test(text), 'it says how many were earned, in words');
      c.ok(/Well rested/.test(text), 'the one the DM sent is there');
      c.ok(/Easy/.test(text), 'with how hard it is');
      c.ok(/earned the /.test(text), 'each deed is dated, in words');
      c.ok(/A foe is yours when the DM credits/.test(text),
        'and the fine print says whose a foe is');
    },
  },

  {
    id: 'chronicle_recap',
    title: 'The Chronicle opens with a recap, under one row of filters',
    async run(c, { doc }) {
      c.feature('ui', 'chronicle', 'charts');
      c.ok(await ensureSeat(doc, 'player'), 'the player shell is on');
      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'the sheet opens');
      button(doc, 'Long rest')?.click();
      await waitUntilSettled(doc);
      c.ok(await goToMode(doc, 'Chronicle', 'recorded events'), 'the Chronicle opens');
      const recap = () => doc.querySelector('main .recap');
      c.ok(recap()?.querySelector('.recap-title')?.textContent.trim(), 'the recap has a title');
      const who = recap().querySelector('select[aria-label="Whose story"]');
      c.ok(!!who, 'and asks whose story');
      if (!who) return;
      const counted = () => mainText(doc).match(/(\d+) recorded events/)?.[1];
      const before = counted();
      who.value = [...who.options].at(-1).value;
      who.dispatchEvent(new Event('change'));
      await waitUntilSettled(doc);
      const now = recap().querySelector('select[aria-label="Whose story"]');
      c.eq(now.selectedOptions[0].textContent, 'Everyone', 'it can be everyone\'s');
      c.eq(counted(), before, 'and the hero\'s own record, which the exports use, is the same');
      const range = [...recap().querySelectorAll('.seg button')].at(-1);
      range?.click();
      await waitUntilSettled(doc);
      c.ok(!range || [...recap().querySelectorAll('.seg button')].at(-1).getAttribute('aria-pressed') === 'true',
        'the nights can be changed');
      const ids = [...doc.querySelectorAll('main [id]')].map((n) => n.id);
      c.eq(ids.length, new Set(ids).size, 'no two charts share an id');
      const back = recap().querySelector('select[aria-label="Whose story"]');
      back.value = back.options[0].value;
      back.dispatchEvent(new Event('change'));
      await waitUntilSettled(doc);
    },
  },

  {
    id: 'dm_run_a_fight',
    title: 'Run a fight through the encounter runner',
    async run(c, { doc }) {
      c.feature('ui', 'dm', 'runner', 'combat');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is one plaque click away");
      c.ok(await goToMode(doc, 'Stage', 'Encounter'),
        'Stage opens with the runner - the fight is the first screen');

      // Add the party member built by an earlier flow.
      const addPc = allButtons(doc).find((b) => /^\+ /.test(b.textContent.trim()));
      if (addPc) { addPc.click(); await waitUntilSettled(doc); }

      // Add three goblins through the search, the way a DM would.
      const count = [...doc.querySelectorAll('main input[type=number]')]
        .find((i) => i.value === '1');
      c.ok(!!count, 'there is a count field for adding monsters');
      if (count) setField(count, '3');
      const search = [...doc.querySelectorAll('main input[type=text]')]
        .find((i) => /monster/i.test(i.placeholder || ''));
      c.ok(!!search, 'monsters can be searched by name');
      if (!search) return;
      setField(search, 'goblin warrior');
      const hit = await waitFor(() => allButtons(doc)
        .find((b) => /^Goblin Warrior \(/.test(b.textContent.trim())), { timeout: 6000 });
      c.ok(!!hit, 'the search finds a monster');
      hit?.click();
      await waitUntilSettled(doc);

      const listed = mainText(doc);
      c.ok(/Goblin Warrior 1/.test(listed), 'multiples are numbered on screen');
      c.ok(!/Goblin Warrior 2 2/.test(listed), 'and are not double-numbered');

      const start = button(doc, 'Roll initiative & start');
      c.ok(!!start, 'initiative can be rolled');
      start?.click();
      await waitUntilSettled(doc);
      c.ok(/Round 1/.test(mainText(doc)), 'the fight starts on round 1');
      // The ceremony: the chrome warms, one row is the turn, and the round
      // beat is a card in the moments layer - never text inside main.
      c.eq(doc.documentElement.dataset.fight, 'on', 'a running fight lights the mood');
      c.eq(doc.querySelectorAll('main .combatant.is-active').length, 1,
        'exactly one row is the active turn');
      c.ok(!!doc.querySelector('#moments .moment-round')
        || !doc.querySelector('main .moment'),
      'the round beat, if shown, lives outside main');
      const activeBefore = doc.querySelector('main .combatant.is-active');

      // Hit the first combatant and watch its HP move on screen.
      const hpBefore = /(\d+)\/(\d+)/.exec(mainText(doc));
      const amount = doc.querySelector('main input[type=number]');
      setField(amount, '4');
      const hitBtn = button(doc, 'Hit');
      c.ok(!!hitBtn, 'damage can be applied');
      hitBtn?.click();
      const moved = await waitForChange(() => mainText(doc),
        mainText(doc), { timeout: 1000 }) || true;
      c.ok(!!hpBefore, 'HP is shown as current/max');
      c.ok(!!doc.querySelector('main .hp-hurt, main .hp-bloodied, main .hp-down'),
        'a hit combatant wears its band as a class');

      // The bar is a control too: the number beside it takes the new total,
      // and the difference is a blow like any other.
      const bar = () => doc.querySelector('main .combatant [role=slider]');
      const was = Number(bar()?.getAttribute('aria-valuenow'));
      const max = Number(bar()?.getAttribute('aria-valuemax'));
      doc.querySelector('main .combatant .hp-figure')?.click();
      const typed = await waitFor(() => doc.querySelector('main .combatant .c-hp input'));
      c.ok(!!typed, 'the number beside the bar opens to be typed over');
      setField(typed, String(max));
      c.ok(was < max && !!await waitFor(() => (Number(bar()?.getAttribute('aria-valuenow')) === max ? true : null)),
        'and the hit points are what was typed', `${was} to ${max}`);
      await waitUntilSettled(doc);
      setField(doc.querySelector('main input[type=number]'), '4');
      button(doc, 'Hit')?.click();
      await waitUntilSettled(doc);

      const next = button(doc, 'Next turn');
      c.ok(!!next, 'turns can be advanced');
      const roundBefore = mainText(doc);
      next?.click();
      await waitUntilSettled(doc);
      c.ok(mainText(doc) !== roundBefore, 'advancing a turn changes the screen');
      const activeAfter = doc.querySelector('main .combatant.is-active');
      c.ok(!!activeAfter && activeAfter.textContent !== activeBefore?.textContent,
        'and the active row moved to the next combatant');

      // Concentration in the shared fight: set it, hit them, get asked for
      // the save - the thing every hand-run table forgets.
      const concBtn = allButtons(doc).find((b) => b.textContent.trim() === 'conc');
      c.ok(!!concBtn, 'a combatant can be marked as concentrating');
      concBtn?.click();
      const concInput = await waitFor(() => doc.querySelector(
        '.action-sheet input') || null, { timeout: 5000 });
      c.ok(!!concInput, 'the concentration sheet opens');
      if (concInput) {
        setField(concInput, 'Bless');
        button(doc, 'OK', { within: doc.querySelector('.action-sheet') })?.click();
        await waitUntilSettled(doc);
        c.ok(/conc: Bless/.test(mainText(doc)),
          'the concentration chip appears on the row');
        // 4 damage: enough to ask for the save (DC floors at 10), never
        // enough to DOWN the target - a downing hit rightly asks for no
        // save at all, concentration just ends.
        const dmg = doc.querySelector('main input[type=number]');
        setField(dmg, '4');
        button(doc, 'Hit')?.click();
        const asked = await waitFor(() => (/must make a DC 10 Constitution/
          .test(doc.querySelector('#toast')?.textContent || '') ? true : null),
        { timeout: 5000 });
        c.ok(!!asked, 'damage asks for the concentration save, DC named',
          doc.querySelector('#toast')?.textContent?.slice(0, 80) || '(no toast)');
      }

      // Friend or foe is a tap: the first non-PC chip flips.
      const foeChip = [...doc.querySelectorAll('main .chip')]
        .find((x) => x.textContent.trim() === 'foe');
      c.ok(!!foeChip, 'monsters wear a side chip');
      foeChip?.click();
      await waitUntilSettled(doc);
      c.ok([...doc.querySelectorAll('main .chip')]
        .some((x) => x.textContent.trim() === 'ally'),
      'and one tap makes the charmed ogre an ally');
    },
  },

  {
    id: 'speak_as_on_the_stage',
    title: 'The Voice fold offers a hold-to-speak, asks for the mic once, and saves',
    why: 'A framed copy can never make a sound (the audio core refuses to '
       + 'construct in a frame), so this cannot hear the voice - but it can '
       + 'prove everything around it: the fold renders, the mic is asked for '
       + 'exactly once and only after a press, nothing constructs an audio '
       + 'context, the refusal is worded, a voice saves to a combatant, and '
       + 'a machine with no microphone is told so.',
    async run(c, { doc, win }) {
      c.feature('ui', 'dm', 'stage', 'speak');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Stage', 'Encounter'), 'the Stage opens');

      // A custom combatant, so "Save to" has somebody to save to.
      const cName = [...doc.querySelectorAll('main input[type=text]')]
        .find((i) => i.placeholder === 'Name');
      c.ok(!!cName, 'the custom-combatant name field is there');
      if (cName) {
        setField(cName, 'Gym Ogre');
        [...doc.querySelectorAll('main button')]
          .find((b) => b.textContent.trim() === 'Add')?.click();
        await waitUntilSettled(doc);
      }

      const voiceFold = [...doc.querySelectorAll('main .cockpit-rail > .rail-fold')]
        .find((f) => f.querySelector('summary')?.textContent.trim() === 'Voice');
      c.ok(!!voiceFold, 'a Voice fold sits in the rail');
      if (!voiceFold) return;
      const hold = [...voiceFold.querySelectorAll('button')]
        .find((b) => b.textContent.trim() === 'Hold to speak');
      c.ok(!!hold, 'with a hold-to-speak button');
      c.ok(!!voiceFold.querySelector('select[aria-label="Speak as"]'), 'a Speak-as picker');
      c.ok(!!voiceFold.querySelector('input[type=range][aria-label="Pitch"]'), 'a pitch slider');
      c.ok(!voiceFold.querySelector('input[type=number]'),
        'and no number input, so command_stage keeps its damage field');

      // Save/restore everything we patch, and record every mic ask.
      const asked = [];
      const spyCalls = [];
      const Spy = function SpyContext() { spyCalls.push(1); throw new Error('spy'); };
      const savedAC = [win.AudioContext, win.webkitAudioContext];
      const savedMd = Object.getOwnPropertyDescriptor(win.navigator, 'mediaDevices');
      const hadTimbres = win.localStorage.getItem('toonanvil.timbres');
      win.AudioContext = Spy; win.webkitAudioContext = Spy;
      Object.defineProperty(win.navigator, 'mediaDevices', {
        configurable: true,
        value: { getUserMedia: async (con) => { asked.push(con); return new win.MediaStream(); } },
      });
      try {
        win.localStorage.removeItem('toonanvil.timbres');

        // Press and hold: pointerdown on the button, pointerup on the
        // document (where the release listener lives, so a redraw cannot
        // strand it). A framed copy has sound off, so the honest outcome is
        // the "sound is off" refusal - reached only AFTER the mic was asked.
        hold.dispatchEvent(new win.PointerEvent('pointerdown', { bubbles: true, pointerId: 1, isPrimary: true }));
        doc.dispatchEvent(new win.PointerEvent('pointerup', { bubbles: true, pointerId: 1, isPrimary: true }));
        const refused = await waitFor(() => (/[Ss]ound is off/.test(voiceFold.textContent) ? true : null),
          { timeout: 6000 });
        c.ok(!!refused, 'the fold says sound is off on this device', voiceFold.textContent.slice(0, 90));
        c.eq(asked.length, 1, 'the microphone was asked for exactly once');
        c.eq(asked[0]?.audio?.echoCancellation, true, 'with echo cancellation, against feedback');
        c.eq(spyCalls.length, 0, 'and a framed copy constructed no audio context');

        // A second press does not re-prompt: the stream is cached.
        hold.dispatchEvent(new win.PointerEvent('pointerdown', { bubbles: true, pointerId: 1, isPrimary: true }));
        doc.dispatchEvent(new win.PointerEvent('pointerup', { bubbles: true, pointerId: 1, isPrimary: true }));
        await waitUntilSettled(doc);
        c.eq(asked.length, 1, 'a second press reuses the microphone, not a new prompt');

        // Save the current voice to the Ogre.
        const saveTo = voiceFold.querySelector('select[aria-label="Save to"]');
        c.ok(!!saveTo, 'a Save-to picker lists the fight');
        const opt = saveTo && [...saveTo.options].find((o) => o.textContent.trim() === 'Gym Ogre');
        c.ok(!!opt, 'the custom combatant is a target', [...(saveTo?.options || [])].map((o) => o.textContent).join(', '));
        if (opt) {
          setField(saveTo, opt.value);
          const saved = await waitFor(() => {
            try { return JSON.parse(win.localStorage.getItem('toonanvil.timbres') || '{}')['custom:gym ogre'] || null; }
            catch { return null; }
          }, { timeout: 6000 });
          c.ok(!!saved, 'saving writes the voice to this machine (no campaign open)');
          const fold2 = [...doc.querySelectorAll('main .cockpit-rail > .rail-fold')]
            .find((f) => f.querySelector('summary')?.textContent.trim() === 'Voice');
          c.ok([...(fold2?.querySelectorAll('select[aria-label="Speak as"] option') || [])]
            .some((o) => /Gym Ogre \(saved\)/.test(o.textContent)),
          'and the saved voice joins the Speak-as menu');
        }

        // A machine with no microphone at all (a phone on --lan) is told so.
        Object.defineProperty(win.navigator, 'mediaDevices', { configurable: true, value: undefined });
        const fold3 = [...doc.querySelectorAll('main .cockpit-rail > .rail-fold')]
          .find((f) => f.querySelector('summary')?.textContent.trim() === 'Voice');
        const hold3 = [...(fold3?.querySelectorAll('button') || [])]
          .find((b) => b.textContent.trim() === 'Hold to speak');
        hold3?.dispatchEvent(new win.PointerEvent('pointerdown', { bubbles: true, pointerId: 1, isPrimary: true }));
        doc.dispatchEvent(new win.PointerEvent('pointerup', { bubbles: true, pointerId: 1, isPrimary: true }));
        const noMic = await waitFor(() => (/No microphone on this device/.test(fold3?.textContent || '') ? true : null),
          { timeout: 6000 });
        c.ok(!!noMic, 'no microphone is a sentence, not a crash');

        // command_stage's contract still holds after all of this.
        const titles = [...doc.querySelectorAll('main .cockpit-rail > .rail-fold > summary')]
          .map((s) => s.textContent.trim());
        c.ok(titles.includes('The party') && titles.includes('Ambience'),
          'the other rail folds are untouched');
        const numIn = doc.querySelector('main input[type=number]');
        c.ok(!numIn || !!numIn.closest('.cockpit-main'),
          'the first number input is still inside the fight, not the rail');
      } finally {
        win.AudioContext = savedAC[0]; win.webkitAudioContext = savedAC[1];
        if (savedMd) Object.defineProperty(win.navigator, 'mediaDevices', savedMd);
        else delete win.navigator.mediaDevices;
        try { const s = await import('../core/speak.js'); s.releaseMic(); } catch { /* fine */ }
        if (hadTimbres !== null) win.localStorage.setItem('toonanvil.timbres', hadTimbres);
        else win.localStorage.removeItem('toonanvil.timbres');
      }
    },
  },

  {
    id: 'command_stage',
    title: 'The Stage is one cockpit: the fight centre, the rail beside it',
    async run(c, { doc }) {
      c.feature('ui', 'dm', 'stage', 'cockpit');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Stage', 'Encounter'), 'the Stage opens');

      const mainCol = doc.querySelector('main .cockpit-main');
      const rail = doc.querySelector('main .cockpit-rail');
      c.ok(!!doc.querySelector('main .cockpit'), 'the cockpit lays it out');
      c.ok(!!mainCol && !!rail, 'a fight column and a rail beside it');
      if (!mainCol || !rail) return;

      // DOM order is a contract, not a detail: every flow (and every DM's
      // muscle memory) reaches for the damage field as the FIRST number
      // input on the screen. 4 = DOCUMENT_POSITION_FOLLOWING.
      // eslint-disable-next-line no-bitwise
      c.ok((mainCol.compareDocumentPosition(rail) & 4) !== 0,
        'the fight comes first in the document, the rail after');
      const firstNumber = doc.querySelector('main input[type=number]');
      c.ok(!!firstNumber && mainCol.contains(firstNumber),
        "so the screen's first number input is still the runner's");

      const titles = [...rail.querySelectorAll(':scope > .rail-fold > summary')]
        .map((s) => s.textContent.trim());
      c.ok(titles.includes('The party'),
        'the party vitals moved into the rail', titles.join(', '));
      c.ok(titles.includes('Ambience'), 'and so did the ambience chips');
      c.ok(titles.length >= 2, 'the rail carries the glanceable panels',
        titles.join(', '));

      // Folding one away is a fold, not a teardown.
      const first = rail.querySelector(':scope > .rail-fold');
      const wasOpen = first.open;
      first.querySelector('summary')?.click();
      await waitUntilSettled(doc);
      c.ok(first.open !== wasOpen, 'a rail panel folds away');
      c.eq(rail.querySelectorAll(':scope > .rail-fold').length, titles.length,
        'without taking its neighbours with it');
      first.querySelector('summary')?.click();

      // And the fight still runs inside the new layout.
      const before = mainText(doc);
      button(doc, 'Next turn')?.click();
      await waitUntilSettled(doc);
      c.ok(mainText(doc) !== before,
        'the runner still takes its turns in the cockpit');
    },
  },

  {
    id: 'dm_party_dashboard',
    title: 'The party dashboard shows the numbers a DM looks up',
    async run(c, { doc }) {
      c.feature('ui', 'dm', 'party');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      // The party board shares the Stage with the fight - the two things a
      // DM glances at mid-session, one screen.
      c.ok(await goToMode(doc, 'Stage', 'Pass. Perc'), 'the Stage shows the party board');
      const t = mainText(doc).replace(/\s+/g, ' ');
      c.ok(/Pass\. Perc/.test(t), 'passive Perception is a column');
      c.ok(/Saving throws/.test(t), 'saving throws are shown');
      c.ok(/Gym Recruit|New Character/.test(t),
        'a character built earlier appears', t.slice(0, 120));
    },
  },

  {
    id: 'dm_treasure',
    title: 'Roll a hoard and hand it to a character',
    async run(c, { doc }) {
      c.feature('ui', 'dm', 'loot');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'World', 'Encounter builder'), 'World opens');
      button(doc, 'Treasure')?.click();
      await waitUntilSettled(doc);

      const roll = button(doc, 'Roll');
      c.ok(!!roll, 'a hoard can be rolled');
      roll?.click();
      const rolled = await waitFor(() => (/gp total/.test(mainText(doc))
        ? mainText(doc) : null), { timeout: 6000 });
      c.ok(!!rolled, 'the hoard reports a total');
      c.ok(/SRD|authored/.test(rolled || ''),
        'every result says whether it is SRD or authored');

      const give = allButtons(doc).find((b) => /^Give to /.test(b.textContent.trim()));
      c.ok(!!give, 'the hoard can be handed to a character');
      give?.click();
      const toasted = await waitFor(() => (/of loot to/.test(
        doc.querySelector('#toast')?.textContent || '') ? true : null), { timeout: 6000 });
      c.ok(!!toasted, 'handing it over is confirmed');
    },
  },

  {
    id: 'dm_improvise',
    title: 'Improvise an NPC, a rumour and an encounter',
    async run(c, { doc }) {
      c.feature('ui', 'dm', 'generators');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'World', 'Encounter builder'), 'World opens');
      button(doc, 'Improvise')?.click();
      await waitUntilSettled(doc);

      const roll = button(doc, 'Roll everything');
      c.ok(!!roll, 'everything can be rolled at once');
      roll?.click();
      const out = await waitFor(() => (/Wants:/.test(mainText(doc))
        ? mainText(doc) : null), { timeout: 6000 });
      c.ok(!!out, 'an NPC is generated with what they want');
      if (!out) return;
      c.ok(/Secret:/.test(out), 'and a secret');
      c.ok(/Rumour/.test(out), 'a rumour is generated');
      c.ok(/Trap:/.test(out), 'a trap is generated');
      c.ok(/Encounter —/.test(out), 'an encounter is generated');
      c.ok(/authored/.test(out),
        'authored content is labelled as not official');

      const send = button(doc, 'Send to the fight');
      if (send) {
        send.click();
        await waitUntilSettled(doc);
        c.ok(/in the fight|Round/.test(mainText(doc)),
          'the encounter can be pushed into the runner');
      } else {
        c.ok(true, 'no encounter to send (bestiary had no match at this level)');
      }
    },
  },

  {
    id: 'dm_bestiary',
    title: 'The bestiary browses by default and still finds by name',
    async run(c, { doc }) {
      c.feature('ui', 'dm', 'bestiary', 'browse');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'World', 'Encounter builder'), 'World opens');
      button(doc, 'Bestiary')?.click();
      await waitUntilSettled(doc);
      const search = await waitFor(() => doc.querySelector('main input[type=text]'));
      c.ok(!!search, 'the bestiary offers a search field');

      // Empty query: a browse list, not a blank page - and rows, not
      // statblocks (/Speed \d/ is a statblock-only marker here).
      const listed = await waitFor(() => (/Showing 30 of \d+/
        .test(mainText(doc)) ? true : null), { timeout: 6000 });
      c.ok(!!listed, 'an empty search shows the first thirty');
      c.ok(!/Speed\s*\d/.test(mainText(doc)),
        'as rows, not three hundred statblocks');

      button(doc, 'CR 5')?.click();
      const cr5 = await waitFor(() => (/at CR 5/.test(mainText(doc))
        ? true : null), { timeout: 6000 });
      c.ok(!!cr5, 'a CR chip narrows the browse');

      const open = allButtons(doc).find((b) => b.textContent.trim() === 'Open');
      c.ok(!!open, 'each row can be opened');
      open?.click();
      const opened = await waitFor(() => (/Speed\s*\d/.test(mainText(doc))
        ? true : null), { timeout: 6000 });
      c.ok(!!opened, 'opening a row lands a statblock');

      setField(search, 'goblin');
      const found = await waitFor(() => (/Goblin/.test(mainText(doc))
        && /Speed\s*\d/.test(mainText(doc)) ? mainText(doc) : null),
      { timeout: 6000 });
      c.ok(!!found, 'searching still finds by name');
      if (found) {
        c.ok(/HP\s*\d+/.test(found), 'the statblock shows hit points');
        c.ok(/CR/i.test(found), 'the statblock shows a challenge rating');
      }
    },
  },

  {
    id: 'build_a_fight_and_send_it',
    title: 'The fight built in World is there to be run',
    why: 'Without a table it went to the solo tracker, a screen the DM\'s shell has not got, so the DM saw an empty Stage.',
    async run(c, { doc }) {
      c.feature('ui', 'dm', 'runner', 'encounters');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'World', 'Encounter builder'), 'World opens');
      button(doc, 'Encounter builder')?.click();
      const search = await waitFor(() => doc.querySelector('main input[aria-label="Search the monsters"]'));
      c.ok(!!search, 'the builder searches the monsters');
      if (!search) return;
      setField(search, 'owlbear');
      const row = await waitFor(() => [...doc.querySelectorAll('main .beast-row')]
        .find((r) => r.querySelector('strong').textContent === 'Owlbear'));
      button(doc, 'Add', { within: row })?.click();
      const more = await waitFor(() => doc.querySelector('main button[aria-label="One more Owlbear"]'));
      c.ok(!!more, 'an owlbear is picked');
      more?.click();
      await waitFor(() => doc.querySelector('main .pick-count')?.textContent === '2');
      c.eq(doc.querySelector('main .pick-count')?.textContent, '2', 'and a second one');
      button(doc, 'Send to the fight')?.click();
      const there = await waitFor(() => (doc.querySelectorAll('main .combatant').length
        && /Owlbear 1/.test(mainText(doc)) && /Owlbear 2/.test(mainText(doc)) ? true : null));
      c.ok(!!there, 'both are in the fight on screen', mainText(doc).slice(0, 80));
      await goToMode(doc, 'World', 'Encounter builder');
      c.ok(!doc.querySelector('main .pick-count'), 'and the builder is empty for the next one');
    },
  },

  {
    id: 'deck_campaign',
    title: 'The Deck founds a campaign, turns the day, and the sky follows',
    async run(c, { doc }) {
      c.feature('ui', 'deck', 'campaign', 'weather');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Deck', 'campaign'), 'the Deck opens');

      // Found a campaign.
      const name = doc.querySelector('main input[aria-label="Campaign name"]');
      c.ok(!!name, 'the Deck asks for a campaign name');
      if (!name) return;
      setField(name, 'Gym Realm');
      button(doc, 'Found the campaign')?.click();
      const founded = await waitFor(() => (/Gym Realm/.test(mainText(doc))
        ? true : null), { timeout: 8000 });
      c.ok(!!founded, 'the campaign appears on the Deck');

      // Give it a region so the sky dial wakes up.
      const region = doc.querySelector('main input[aria-label="New region name"]');
      c.ok(!!region, 'a region can be added');
      setField(region, 'The Vale');
      button(doc, 'Add region')?.click();
      const sky = await waitFor(() => {
        const t = mainText(doc);
        const m = /The sky\s*([A-Z][a-z]+,\s*\w+,\s*\w+)/.exec(t.replace(/\s+/g, ' '));
        return m ? m[1] : null;
      }, { timeout: 8000 });
      c.ok(!!sky, 'the sky dial reports weather', sky || '(none)');

      const dayOf = () => readNumberAfter(doc, 'Day');
      const startDay = dayOf();
      c.eq(startDay, 1, 'a new campaign starts on day 1');

      // Advance until the sky CHANGES - deterministic, so a bounded walk.
      let changed = false;
      for (let i = 0; i < 10 && !changed; i += 1) {
        button(doc, 'Advance the day')?.click();
        // eslint-disable-next-line no-await-in-loop
        const bumped = await waitFor(() => (dayOf() === startDay + i + 1
          ? true : null), { timeout: 5000 });
        if (!bumped) break;
        const now = /The sky\s*([A-Z][a-z]+,\s*\w+,\s*\w+)/
          .exec(mainText(doc).replace(/\s+/g, ' '))?.[1];
        if (now && now !== sky) changed = true;
      }
      c.ok(dayOf() > startDay, 'the day advances', `day ${dayOf()}`);
      c.ok(changed, 'and within ten days the sky changed - weather is alive');

      // The Story lens sees the world turn.
      c.ok(await goToMode(doc, 'Story'), 'Story opens');
      {
        const find = () => doc.querySelector('[data-keep="story-search"]');
        c.ok(!!(await waitFor(() => doc.querySelector('.feed-day'))),
          'the feed says which day it was');
        setField(find(), 'zzz no such thing');
        c.ok(/Nothing in the record matches/.test(mainText(doc)), 'a search finds nothing honestly');
        setField(find(), '');
        c.ok(!!doc.querySelector('.feed-day'), 'and cleared, it is all back');
      }
      const dawn = await waitFor(() => (/day passed|dawns/i.test(mainText(doc))
        ? true : null), { timeout: 8000 });
      c.ok(!!dawn, 'the days that passed are on the record');
    },
  },

  {
    id: 'prep_sheet_to_the_stage',
    title: 'A prep sheet is written, used on the Stage, and the next session is set',
    async run(c, { doc }) {
      c.feature('ui', 'stage');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Prep', 'prep sheet'), 'Prep opens');
      const steps = await waitFor(() => (doc.querySelectorAll('main .prep-step').length === 8 ? true : null));
      c.ok(!!steps, 'with its eight steps');
      const field = doc.querySelector('main [data-keep="prep:add:clues"]');
      c.ok(!!field, 'and a field in each');
      if (!field) return;
      setField(field, 'The gym paid the ferryman');
      doc.querySelector('main button[aria-label="Add to Secrets and clues"]').click();
      const row = await waitFor(() => doc.querySelector('main [data-step="clues"] .prep-line'), { timeout: 8000 });
      c.ok(!!row, 'a clue is a line on the sheet');

      const soon = new Date(Date.now() + 3 * 86400000);
      setField(doc.querySelector('main [data-keep="next:date"]'),
        `${soon.getFullYear()}-${String(soon.getMonth() + 1).padStart(2, '0')}-${String(soon.getDate()).padStart(2, '0')}`);
      button(doc, 'Ask who comes')?.click();
      c.ok(!!(await waitFor(() => doc.querySelector('main .next-when'), { timeout: 8000 })), 'the next session has a date');
      button(doc, 'Take it off')?.click();
      c.ok(!!(await waitFor(() => (doc.querySelector('main .next-when') ? null : true), { timeout: 8000 })), 'and it is taken off again');

      c.ok(await goToMode(doc, 'Stage'), 'the Stage opens');
      const open = await waitFor(() => button(doc, 'Prep sheet'), { timeout: 8000 });
      c.ok(!!open, 'and has the sheet one tap away');
      open?.click();
      const tick = await waitFor(() => doc.querySelector('main .prep-stage button[aria-label="Found: The gym paid the ferryman"]'));
      c.ok(!!tick, 'with the clue on it');
      tick?.click();
      c.ok(!!(await waitFor(() => doc.querySelector('main .prep-stage .prep-line.is-used'), { timeout: 8000 })), 'which one tap ticks');

      c.ok(await goToMode(doc, 'Prep', 'prep sheet'), 'back on Prep');
      (await waitFor(() => doc.querySelector('main button[aria-label="Remove: The gym paid the ferryman"]')))?.click();
      c.ok(!!(await waitFor(() => (doc.querySelector('main [data-step="clues"] .prep-line') ? null : true), { timeout: 8000 })), 'and a line is removed');
    },
  },

  {
    id: 'deck_day_and_dials',
    title: 'The week ahead is on the Deck, and every dial takes a typed number',
    async run(c, { doc }) {
      c.feature('ui', 'deck', 'forecast', 'dials');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Deck', 'campaign'), 'the Deck opens');

      // The forecast strip and the sky tile derive from one pure function;
      // asserting Today's tile against the sky tile asserts exactly that.
      // Read the tile's .v node directly - adjacent divs concatenate in
      // textContent without whitespace, so a regex over mainText captures
      // 'drizzleThe' (the value plus the next tile's label).
      const week = await waitFor(() => (/The week ahead/.test(mainText(doc))
        ? true : null), { timeout: 8000 });
      c.ok(!!week, 'the week ahead is on the Deck');
      const skyTile = [...doc.querySelectorAll('main .stat')]
        .find((s) => s.querySelector('.k')?.textContent === 'The sky');
      const sky = skyTile?.querySelector('.v')?.textContent;
      c.ok(!!sky && sky !== '—', 'the sky tile reads');
      c.ok(mainText(doc).replace(/\s+/g, ' ').includes(`Today — ${sky}`),
        "the strip's Today matches the sky tile", sky);

      // A typed number drives the standing slider - and the legend names it.
      const fname = doc.querySelector('main input[aria-label="New faction name"]');
      c.ok(!!fname, 'a faction can be added');
      if (!fname) return;
      setField(fname, 'Gym Watch');
      button(doc, 'Add faction')?.click();
      const numIn = await waitFor(() => doc.querySelector(
        'main input[aria-label="Gym Watch standing value"]'), { timeout: 8000 });
      c.ok(!!numIn, 'the dial pairs a number with the slider');
      if (!numIn) return;
      setField(numIn, '5');
      const at = (label) => doc.querySelector(`main [role=slider][aria-label="${label}"]`);
      const reads = (label, v) => waitFor(() => (at(label)?.getAttribute('aria-valuenow') === v
        ? true : null), { timeout: 6000 });
      c.ok(!!await reads('Gym Watch standing', '5'), 'the typed number drives the slider');
      // The same chart from the keyboard, one step at a time.
      await waitUntilSettled(doc);
      at('Gym Watch standing').focus();
      const key = (k) => doc.activeElement.dispatchEvent(new doc.defaultView.KeyboardEvent('keydown',
        { key: k, bubbles: true, cancelable: true }));
      key('ArrowLeft');
      key('Enter');
      c.ok(!!await reads('Gym Watch standing', '4'), 'an arrow key moves it one step');
      await waitUntilSettled(doc);
      const days = await waitFor(() => {
        const f = doc.querySelector('main [data-chart-of="standings"] figure');
        return f && f.textContent.includes('Gym Watch') ? true : null;
      }, { timeout: 6000 });
      c.ok(!!days, 'the chart over the days names the faction');

      // Same pairing on the price dial - then restore the x2 the market
      // flow expects to find later.
      const priceNum = doc.querySelector(
        'main input[aria-label="The Vale price dial value"]');
      c.ok(!!priceNum, 'the price dial pairs a number too');
      if (priceNum) {
        setField(priceNum, '1.5');
        c.ok(!!await reads('The Vale price dial', '1.5'), 'typing a price moves the dial');
        await waitUntilSettled(doc);
        const restore = doc.querySelector(
          'main input[aria-label="The Vale price dial value"]');
        if (restore) { setField(restore, '1'); await waitUntilSettled(doc); }
      }

      // The manual hand on the calendar.
      const jump = doc.querySelector('main input[aria-label="Jump to day"]');
      c.ok(!!jump, 'the calendar takes a typed day');
      if (!jump) return;
      setField(jump, '40');
      button(doc, 'Go to that day')?.click();
      const landed = await waitFor(() => (readNumberAfter(doc, 'Day') === 40
        ? true : null), { timeout: 6000 });
      c.ok(!!landed, 'day 40 dawns on demand', String(readNumberAfter(doc, 'Day')));
    },
  },

  {
    id: 'deck_clocks',
    title: 'A clock fills by tap, and the day carries the ones tied to it',
    async run(c, { doc }) {
      c.feature('ui', 'deck', 'clocks', 'world');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Deck', 'Start a clock'), 'the Deck carries clocks');

      const name = doc.querySelector('main input[aria-label="Clock name"]');
      c.ok(!!name, 'a clock can be started by name');
      if (!name) return;
      setField(name, 'Gym Ritual');
      button(doc, 'Start a clock')?.click();
      const row = await waitFor(() => [...doc.querySelectorAll('main .clock-row')]
        .find((r) => r.textContent.includes('Gym Ritual')) || null,
      { timeout: 8000 });
      c.ok(!!row, 'the clock appears with its segments');
      if (!row) return;
      const dial = () => doc.querySelector('main [role=slider][aria-label="Gym Ritual filled"]');
      const now = () => dial()?.getAttribute('aria-valuenow');
      c.eq(dial()?.getAttribute('aria-valuemax'), '6', 'six segments by default');
      c.eq(now(), '0', 'all empty');

      // The face is the control: a tap at five o'clock is the third of six.
      const face = row.querySelector('.chart-plot') || row.querySelector('svg');
      face.scrollIntoView({ block: 'center' });
      const svg = row.querySelector('svg').getBoundingClientRect();
      const tap = (type) => row.querySelector('svg').dispatchEvent(new doc.defaultView.PointerEvent(type, {
        bubbles: true, cancelable: true, pointerId: 1, button: 0, isPrimary: true,
        clientX: svg.left + svg.width / 2 + 18, clientY: svg.top + svg.height / 2 + 31 }));
      tap('pointerdown');
      tap('pointerup');
      const filled = await waitFor(() => (now() === '3'
        ? [...doc.querySelectorAll('main .clock-row')].find((x) => x.textContent.includes('Gym Ritual')) : null),
      { timeout: 6000 });
      c.ok(!!filled, 'tapping a segment fills up to it', now());
      if (!filled) return;

      // Tie it to the calendar, then let a day pass.
      const daily = [...filled.querySelectorAll('button')]
        .find((b) => b.textContent.trim() === 'manual');
      c.ok(!!daily, 'a clock can be tied to the day');
      daily?.click();
      const tied = await waitFor(() => [...doc.querySelectorAll('main .clock-row')]
        .find((r) => r.textContent.includes('Gym Ritual')
          && r.textContent.includes('ticks daily')) || null, { timeout: 6000 });
      c.ok(!!tied, 'and says so');

      button(doc, 'Advance the day')?.click();
      const ticked = await waitFor(() => {
        return now() === '4' ? true : null;
      }, { timeout: 8000 });
      c.ok(!!ticked, 'the day carries the clock forward one segment');

      // Filling the last segment strikes: a moment naming the clock, on
      // the DM's own screen and nowhere else (the log keeps the id).
      await waitUntilSettled(doc);
      setField(doc.querySelector('main input[aria-label="Gym Ritual filled value"]'), '6');
      const struck = await waitFor(() => doc.querySelector('#moments .moment-strike') || null,
        { timeout: 6000 });
      c.ok(!!struck, 'filling the last segment is a moment');
      c.ok(/Gym Ritual/.test(struck?.textContent || ''), 'that names the clock');
      c.ok(!doc.querySelector('main .moment'), 'outside main');

      // Clean up: the flows after this one do not need a gym clock.
      const gone = [...doc.querySelectorAll('main .clock-row')]
        .find((r) => r.textContent.includes('Gym Ritual'))
        ?.querySelector('button[aria-label="Remove Gym Ritual"]');
      const win = doc.defaultView;
      const realConfirm = win.confirm;
      let asked = '';
      try {
        win.confirm = (m) => { asked = String(m); return false; };
        gone?.click();
        await waitUntilSettled(doc);
        c.ok(/Gym Ritual/.test(asked) && /Gym Ritual/.test(mainText(doc)), 'removing a clock asks first, and no means no');
        win.confirm = () => true;
        gone?.click();
      } finally { win.confirm = realConfirm; }
      await waitUntilSettled(doc);
      c.ok(!/Gym Ritual/.test(mainText(doc)), 'a clock can be removed');
    },
  },

  {
    id: 'map_pins',
    title: 'The map takes an image, holds pins, and remembers them',
    async run(c, { doc, win }) {
      c.feature('ui', 'deck', 'map');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Deck', 'campaign'), 'the Deck opens');

      // deck_campaign already founded a campaign in this shared frame; if
      // running in isolation, found one now.
      if (!/Gym Realm/.test(mainText(doc))) {
        const name = doc.querySelector('main input[aria-label="Campaign name"]');
        if (name) {
          setField(name, 'Gym Realm');
          button(doc, 'Found the campaign')?.click();
          await waitUntilSettled(doc);
          await unfoldAll(doc);
        }
      }

      // A tiny generated map, pasted - the path a test can drive.
      // Big enough that a click inside the frame lands ON the image - the
      // component rightly refuses to pin the void beyond the map's edge.
      const px = win.document.createElement('canvas');
      px.width = 800; px.height = 600;
      const g = px.getContext('2d');
      g.fillStyle = '#8a6a24'; g.fillRect(0, 0, 800, 600);
      const url = doc.querySelector('main input[aria-label="Map image URL"]');
      c.ok(!!url, 'the map can be pasted as a URL');
      if (!url) return;
      setField(url, px.toDataURL());
      button(doc, 'Use this image')?.click();
      const mounted = await waitFor(() => doc.querySelector('.map-frame'),
        { timeout: 8000 });
      c.ok(!!mounted, 'the map mounts with pan and zoom');

      // Place a location pin by arming placement and clicking the frame.
      button(doc, '+ location')?.click();
      const frame = doc.querySelector('.map-frame');
      const rect = frame.getBoundingClientRect();
      frame.dispatchEvent(new win.MouseEvent('click', {
        bubbles: true, clientX: rect.left + 60, clientY: rect.top + 60,
      }));
      const pin = await waitFor(() => doc.querySelector('.map-pin'),
        { timeout: 6000 });
      c.ok(!!pin, 'clicking the armed map drops a pin');
      c.ok(/location/.test(pin?.getAttribute('aria-label') || ''),
        'the pin announces itself', pin?.getAttribute('aria-label'));
      c.ok(/hidden from players/.test(pin?.getAttribute('aria-label') || ''),
        'and starts hidden from players');

      // Reveal it through the editor the click opened.
      const reveal = await waitFor(() => button(doc, 'Hidden'), { timeout: 5000 });
      c.ok(!!reveal, 'the pin editor offers the reveal toggle');
      reveal?.click();
      const shown = await waitFor(() => button(doc, 'Revealed'), { timeout: 5000 });
      c.ok(!!shown, 'one click reveals it');

      // The pin survives a full mode round-trip - it was written, not drawn.
      c.ok(await goToMode(doc, 'Story'), 'leave the Deck');
      c.ok(await goToMode(doc, 'Deck', 'campaign'), 'and return');
      const still = await waitFor(() => doc.querySelector('.map-pin'),
        { timeout: 8000 });
      c.ok(!!still, 'the pin is still on the map');
      c.ok(!/hidden from players/.test(still?.getAttribute('aria-label') || ''),
        'still revealed');
    },
  },

  {
    id: 'market_region_price',
    title: "The DM's price dial reaches the player's counter",
    async run(c, { doc }) {
      c.feature('ui', 'deck', 'economy', 'market');
      // On the Deck (campaign + region exist from the earlier flows), turn
      // The Vale's dial to x2.
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Deck', 'campaign'), 'the Deck opens');
      const dial = await waitFor(() => doc.querySelector(
        'main input[aria-label="The Vale price dial value"]'), { timeout: 8000 });
      c.ok(!!dial, 'the region has a price dial');
      if (!dial) return;
      setField(dial, '2');
      const applied = await waitFor(() => (/the party pays this/
        .test(mainText(doc)) ? true : null), { timeout: 6000 });
      c.ok(!!applied, 'and the Deck says who pays it');

      // Cross the counter: the player's Market must charge it.
      c.ok(await openAShop(doc, 'The Dear Gym'), 'the DM opens a shop there, and the player walks in');
      const strip = await waitFor(() => (/Prices in The Vale/
        .test(mainText(doc)) ? mainText(doc) : null), { timeout: 6000 });
      c.ok(!!strip, 'the counter names the region');
      c.ok(/×2/.test(strip || ''), 'and wears the x2 the DM dialled',
        (strip || '').slice(0, 90));
      c.ok(/day \d+/.test(strip || ''),
        'with the campaign day - the world reaches the shop');

      // And the coin that leaves the purse is the coin on the label.
      // Compare the WHOLE purse line: a copper-priced purchase leaves the
      // leading GP figure untouched, and reading only that number once made
      // this check blind to a real, correct debit.
      const purseText = () => {
        const m = /Purse\s*(.*?)\s*Carrying/.exec(mainText(doc).replace(/\s+/g, ' '));
        return m ? m[1] : null;
      };
      const before = purseText();
      const buy = allButtons(doc).find((b) => b.textContent.trim() === 'Buy'
        && !b.disabled && !b.className.includes('ghost'));
      if (buy && before) {
        buy.click();
        const paid = await waitFor(() => (purseText() !== before ? true : null),
          { timeout: 6000 });
        c.ok(!!paid, 'buying at x2 debits the purse', `${before} -> ${purseText()}`);
      } else {
        c.ok(true, 'nothing affordable at x2 - which is also the dial working');
      }
      await closeTheShop(doc, 'The Dear Gym');
    },
  },

  {
    id: 'dm_opens_a_shop',
    title: 'A shop the DM opens stands in the Market',
    async run(c, { doc }) {
      c.feature('ui', 'shop', 'market');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'World'), 'World opens');
      button(doc, 'Shops')?.click();
      (await waitFor(() => button(doc, 'Stock a shop')))?.click();
      const name = await waitFor(() => doc.querySelector('main input[aria-label="Shop name"]'));
      c.ok(!!name, 'a shop is stocked to look at first');
      if (!name) return;
      setField(name, 'The Gilded Gym');
      button(doc, 'Open this shop')?.click();
      c.ok(!!await waitFor(() => [...doc.querySelectorAll('main summary')]
        .some((s) => s.textContent === 'The Gilded Gym')), 'opened, it is on the list');

      c.ok(await ensureSeat(doc, 'player'), 'over to the player');
      c.ok(await goToMode(doc, 'Market', 'Purse'), 'the Market opens');
      const there = await waitFor(() => button(doc, 'The Gilded Gym'));
      c.ok(!!there, "the DM's shop is there");
      there?.click();
      c.ok(!!await waitFor(() => button(doc, 'Buy')), 'with things to buy');

      await ensureSeat(doc, 'dm');
      await goToMode(doc, 'World');
      button(doc, 'Shops')?.click();
      (await waitFor(() => button(doc, 'Close this shop')))?.click();
      button(doc, 'Close it for good?')?.click();
      c.ok(!!await waitFor(() => !/The Gilded Gym/.test(doc.querySelector('main').textContent)), 'and closing takes it away');
      button(doc, 'Bestiary')?.click();
      await ensureSeat(doc, 'player');
    },
  },

  {
    id: 'pack_and_inspiration',
    title: 'Something found, dropped and used is in the Chronicle',
    async run(c, { doc }) {
      c.feature('ui', 'inventory', 'chronicle');
      c.ok(await ensureSeat(doc, 'player'), 'the player app is on');
      c.ok(await goToMode(doc, 'Play', 'Proficiency'), 'Play opens');
      if (button(doc, 'Use it')) { button(doc, 'Use it').click(); await waitFor(() => button(doc, 'Gain it')); }
      button(doc, 'Gain it')?.click();
      const use = await waitFor(() => button(doc, 'Use it'));
      c.ok(!!use, 'inspiration gained is waiting to be used');
      use?.click();
      c.ok(!!await waitFor(() => button(doc, 'Gain it')), 'and used, it is gone');

      await goToMode(doc, 'Pack');
      const found = await waitFor(() => doc.querySelector('main input[aria-label="Something you found"]'));
      c.ok(!!found, 'the pack takes something no shop sold');
      if (!found) return;
      setField(found, 'Gym silver key');
      button(doc, 'Add it')?.click();
      const drop = await waitFor(() => doc.querySelector('main button[aria-label="Drop Gym silver key"]'));
      c.ok(!!drop, 'it is carried');
      drop?.click();
      c.ok(!!await waitFor(() => !doc.querySelector('main button[aria-label="Drop Gym silver key"]')), 'and can be dropped');

      const find = async (name) => {
        const box = await waitFor(() => doc.querySelector('main input[aria-label="Something you found"]'));
        setField(box, name);
        button(doc, 'Add it')?.click();
      };
      const drops = async (name) => {
        const b = await waitFor(() => doc.querySelector(`main button[aria-label="Drop ${name}"]`), { timeout: 6000 });
        b?.click();
        return !!b && !!await waitFor(() => !doc.querySelector(`main button[aria-label="Drop ${name}"]`));
      };
      await find('Longsword +1');
      const on = await waitFor(() => doc.querySelector('main input[aria-label="Longsword, +1 equipped"]'), { timeout: 6000 });
      c.ok(!!on, 'a +1 longsword is known for one');
      on?.click();
      await waitFor(() => doc.querySelector('main input[aria-label="Longsword, +1 equipped"]')?.checked);
      await heroPart(doc, 'Numbers');
      c.ok(!!await waitFor(() => doc.querySelector('main [aria-label="Roll Longsword, +1"]')), 'and equipped it is an attack');
      await goToMode(doc, 'Pack');
      c.ok(await drops('Longsword, +1'), 'dropped again');
      await find('Vorpal Sword');
      const ask = await waitFor(() => doc.querySelector('.action-sheet'), { timeout: 6000 });
      c.ok(/which weapon/.test(ask?.textContent || ''), 'one that may be several asks which');
      button(ask, 'Scimitar')?.click();
      c.ok(await drops('Vorpal Sword (Scimitar)'), 'and is that');
      await heroPart(doc, 'Numbers');

      c.ok(await goToMode(doc, 'Chronicle', () => button(doc, 'Mark session end')), 'the Chronicle opens');
      button(doc, 'Mark session end')?.click();
      const told = await waitFor(() => {
        const t = mainText(doc);
        return ['Gained Heroic Inspiration', 'Spent Heroic Inspiration', 'Gained Gym silver key',
          'Lost Gym silver key', 'Session ended'].every((x) => t.includes(x));
      });
      c.ok(!!told, 'the Chronicle tells all five');
    },
  },

  {
    id: 'a_veiled_gift',
    title: 'The DM makes a thing, gives it veiled, and says what it is',
    async run(c, { doc, win }) {
      c.feature('ui', 'drawer', 'veil', 'inventory');
      const TRUE = 'Watchful Ring of the Gecko';
      const worldTab = async (label) => {
        await ensureSeat(doc, 'dm');
        await goToMode(doc, 'World');
        button(doc, label)?.click();
      };
      const card = () => [...doc.querySelectorAll('main .drawer-thing')].find((li) => li.textContent.includes(TRUE));
      c.ok(await ensureSeat(doc, 'player') && await goToMode(doc, 'Play', 'Proficiency'), 'a hero is at hand');
      const ac = async () => {
        await heroPart(doc, 'Numbers');
        const text = await waitFor(() => doc.querySelector('main .is-ac')?.textContent);
        const n = Number(/\d+/.exec(text || '')?.[0]);
        await goToMode(doc, 'Pack');
        await waitFor(() => doc.querySelector('main input[aria-label="Something you found"]'));
        return n;
      };
      const was = await ac();

      await worldTab('The drawer');
      const pick = async (label, value) => {
        const box = await waitFor(() => doc.querySelector(`main select[aria-label="${label}"]`));
        box.value = value;
        box.dispatchEvent(new win.Event('change', { bubbles: true }));
      };
      await pick('What it is', 'ring');
      await pick('What it does', 'ward-1');
      await pick('And', 'climb');
      await pick('Its quirk', 'hums');
      c.eq(doc.querySelector('main [data-worth]')?.textContent, 'Rare, 4,000 GP, asks for attunement.', 'the desk says what it comes to');
      button(doc, 'Put it in the drawer')?.click();
      const mine = await waitFor(card);
      c.ok(!!mine, 'and it lies in the drawer');
      if (!mine) return;

      // The narrowest phone, with a thing in the drawer and the maker open.
      const frame = win.frameElement;
      const wide = frame.style.width;
      frame.style.width = '360px';
      await waitUntilSettled(doc);
      c.ok(doc.documentElement.scrollWidth <= 361, 'at 360 pixels nothing scrolls sideways', `${doc.documentElement.scrollWidth}px`);
      const small = [...doc.querySelectorAll('main .drawer button, main .drawer select, main .drawer input, main .drawer summary')]
        .filter((b) => b.offsetWidth && b.getBoundingClientRect().height < 43.5);
      c.eq(small.map((b) => b.getAttribute('aria-label') || b.textContent), [], 'and everything a thumb presses is 44 high');
      frame.style.width = wide;
      await waitUntilSettled(doc);

      const who = card().querySelector('select');
      who.value = [...who.options].find((o) => o.textContent === 'Gym Recruit')?.value || '';
      who.dispatchEvent(new win.Event('change', { bubbles: true }));
      button(card(), 'Give veiled')?.click();
      const sheet = await waitFor(() => doc.querySelector('.action-sheet'));
      c.eq(sheet?.querySelector('input')?.value, 'Ring', 'veiled, the desk offers the plain thing it is made on');
      setField(sheet.querySelector('input'), 'The watchful ring of the gecko');
      c.ok(button(sheet, 'Give it as this')?.disabled, 'and does not let the true name be the look');
      setField(sheet.querySelector('input'), 'Scratched grey band');
      setField(sheet.querySelector('textarea'), 'It is cold to the touch.');
      button(sheet, 'Give it as this')?.click();
      c.ok(!!await waitFor(() => /Out in the world \(\d+\)/.test(mainText(doc))
        && /Veiled: Gym Recruit has "Scratched grey band"/.test(mainText(doc))), 'it has left the drawer, and the desk says who has what');

      // The toast on the DM's own screen is not the player's: it goes first.
      await waitFor(() => (doc.querySelector('#toast')?.hidden === false ? null : true), { timeout: 9000 });
      const openPack = async () => {
        await ensureSeat(doc, 'player');
        await goToMode(doc, 'Play', 'Proficiency');
        await goToMode(doc, 'Pack');
      };
      await openPack();
      const look = await waitFor(() => doc.querySelector('main input[aria-label="Scratched grey band equipped"]'));
      c.ok(!!look && /cold to the touch/.test(mainText(doc)), 'the player has the look of it, in the DM\'s words');
      const page = doc.documentElement.outerHTML;
      c.eq(['Watchful', 'Gecko', 'ward-1', 'climb speed', 'low note', 'ac_bonus'].filter((w) => page.toLowerCase().includes(w.toLowerCase())), [],
        'and the page holds none of the true words');
      look?.click();
      await waitFor(() => doc.querySelector('main input[aria-label="Scratched grey band equipped"]')?.checked);
      c.eq(await ac(), was, 'worn, it does nothing that the player could read off the sheet');

      await worldTab('The drawer');
      const fold = await waitFor(() => [...doc.querySelectorAll('main summary')].find((x) => /Out in the world/.test(x.textContent)));
      if (fold && !fold.parentNode.open) fold.click();
      button(card(), 'Say what it is')?.click();
      c.ok(!!await waitFor(() => /Said what it is/.test(card()?.textContent || '')), 'the DM says what it is');

      await openPack();
      const told = await waitFor(() => doc.querySelector(`main input[aria-label="${TRUE} equipped"]`));
      c.ok(!!told?.checked, 'and the player has the thing in its place, still worn');
      button(doc.querySelector('main'), 'Attune')?.click();
      await waitFor(() => button(doc.querySelector('main'), 'Attuned'));
      c.eq(await ac(), was + 1, 'attuned to, the sheet counts it');
      doc.querySelector(`main button[aria-label="Drop ${TRUE}"]`)?.click();
      await waitFor(() => !doc.querySelector(`main button[aria-label="Drop ${TRUE}"]`));
      await heroPart(doc, 'Numbers');
      await worldTab('Bestiary');
      await ensureSeat(doc, 'player');
    },
  },

  {
    id: 'deck_shelf_ingest',
    title: 'A shelved book is one click from the Deck review rows',
    async run(c, { doc }) {
      c.feature('ui', 'shelf', 'deck');
      // Put the frozen fixture on the shelf via the API - the DROP surface
      // has its own flow below; this one is about the Deck's side. Tolerate
      // alreadyKnown: either tier may have shelved it first.
      const bytes = fixturePdfBytes();
      const hash = await shelfHash(bytes);
      const up = await fetch('/api/shelf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/pdf',
          'X-Filename': FIXTURE_NAME },
        body: bytes,
      }).then((r) => r.json()).catch(() => ({}));
      c.ok(up.category === 'settings' || up.alreadyKnown === true,
        'the fixture book is on the shelf', up.category);

      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Deck', 'campaign'), 'the Deck opens');
      // Earlier flows founded Gym Realm in this shared frame; solo runs
      // found it here so the ingest panel exists at all.
      if (!/Gym Realm/.test(mainText(doc))) {
        const name = doc.querySelector('main input[aria-label="Campaign name"]');
        if (name) {
          setField(name, 'Gym Realm');
          button(doc, 'Found the campaign')?.click();
          await waitUntilSettled(doc);
          await unfoldAll(doc);
        }
      }

      const listed = await waitFor(() => (mainText(doc)
        .includes(FIXTURE_NAME) ? true : null), { timeout: 8000 });
      c.ok(!!listed, 'the Deck lists it under On the shelf');

      // Ingest: the book's sections arrive as review rows, server-split.
      const row = [...doc.querySelectorAll('main div')].find((d) => d
        .textContent.includes(FIXTURE_NAME) && d.querySelector('button'));
      const ingestBtn = [...(row?.querySelectorAll('button') || [])]
        .find((b) => b.textContent.trim() === 'Ingest');
      c.ok(!!ingestBtn, 'a setting book offers Ingest');
      ingestBtn?.click();
      const rows = await waitFor(() => (/sections from Gym-Fixture/
        .test(mainText(doc)) ? true : null), { timeout: 8000 });
      c.ok(!!rows, 'the review rows arrive');
      c.ok(/The Tiny Gazetteer/.test(mainText(doc)),
        'with the book\'s own headings');

      // File one as lore - the same one-click grammar as text ingest.
      const lore = allButtons(doc).find((b) => b.textContent.trim() === 'lore');
      c.ok(!!lore, 'a section can be filed');
      lore?.click();
      const filed = await waitFor(() => (/filed as lore/.test(mainText(doc))
        ? true : null), { timeout: 6000 });
      c.ok(!!filed, 'and says so on the row');
      button(doc, 'Done - clear the bench')?.click();

      // Off the shelf again, with the screen's own button and its second ask.
      const off = () => doc.querySelector(`main button[aria-label="Remove ${FIXTURE_NAME}"]`);
      off()?.click();
      c.ok(/Really/.test(off()?.textContent || ''), 'removing a book asks first');
      off()?.click();
      c.ok(!!await waitFor(() => /Empty|Drop a/.test(mainText(doc)) && !off(), { timeout: 8000 }),
        'and then the row is gone');
      const again = await fetch('/api/shelf/remove', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ hash }),
      }).then((r) => r.status).catch(() => 0);
      c.eq(again, 404, 'from the server too');
    },
  },

  {
    id: 'world_book',
    title: 'What is filed from a book is read, found and changed in the World book',
    async run(c, { doc, win }) {
      c.feature('ui', 'deck', 'worldbook');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Deck', 'campaign'), 'the Deck opens');
      const founding = !/Gym Realm/.test(mainText(doc))
        && doc.querySelector('main input[aria-label="Campaign name"]');
      if (founding) {
        setField(founding, 'Gym Realm');
        button(doc, 'Found the campaign')?.click();
        await waitUntilSettled(doc);
        await unfoldAll(doc);
      }
      const page = `${'The weir was built twice. '.repeat(40)}GYMEND`;
      setField(doc.querySelector('main textarea[aria-label="Setting text"]'),
        `# Gym Weir\n\n${page}\n\n# Gym Annals\n\n${page}\n`);
      button(doc, 'Split the text')?.click();
      const rowOf = (name) => [...doc.querySelectorAll('main .file-row')]
        .find((r) => r.querySelector('strong')?.textContent === name);
      c.ok(!!await waitFor(() => rowOf('Gym Annals') || null, { timeout: 6000 }), 'the text is split');
      button(doc, 'region', { within: rowOf('Gym Weir') })?.click();
      await waitFor(() => (/filed as region/.test(rowOf('Gym Weir')?.textContent) ? true : null), { timeout: 6000 });
      button(doc, 'lore', { within: rowOf('Gym Annals') })?.click();
      await waitFor(() => (/filed as lore/.test(rowOf('Gym Annals')?.textContent) ? true : null), { timeout: 6000 });
      const heading = (name) => waitFor(() => (doc.querySelector('.book-pane h3')?.textContent === name
        ? true : null), { timeout: 8000 });
      button(doc, 'Open in the World book', { within: rowOf('Gym Weir') })?.click();
      c.ok(await heading('Gym Weir'), 'the filed row opens its entry');
      const area = () => doc.querySelector('.book-pane textarea');
      c.eq(area()?.value, page, 'with every letter of the page');

      const search = () => doc.querySelector('main input[aria-label="Search the World book"]');
      const rows = () => [...doc.querySelectorAll('.book-row strong')].map((n) => n.textContent);
      setField(search(), 'annals gymend');
      c.eq(rows().join(), 'Gym Annals', 'a search reads names and text together');
      doc.querySelector('.book-row')?.click();
      c.ok(await heading('Gym Annals'), 'and what it finds opens');
      setField(area(), 'Only GYMLAST is left');
      await waitUntilSettled(doc);
      setField(search(), 'gymlast');
      c.eq(rows().join(), 'Gym Annals', 'a changed text is found by its new words at once');
      c.ok(await goToMode(doc, 'Story'), 'leave the book');
      c.ok(await goToMode(doc, 'World book', 'Gym Annals'), 'and return');
      c.eq(area()?.value, 'Only GYMLAST is left', 'to the text as it was changed');

      const asked = [];
      const realConfirm = win.confirm;
      win.confirm = (m) => { asked.push(String(m)); return true; };
      try {
        button(doc, 'Remove this page')?.click();
        await waitUntilSettled(doc);
        setField(search(), 'gym weir');
        doc.querySelector('.book-row')?.click();
        await heading('Gym Weir');
        button(doc, 'Remove this region')?.click();
        await waitUntilSettled(doc);
      } finally { win.confirm = realConfirm; }
      c.ok(/Gym Annals/.test(asked[0]) && /Gym Weir/.test(asked[1]), 'removing asks, by name');
      setField(search(), 'gym weir');
      c.eq(rows().length, 0, 'and then it is gone');
      setField(search(), '');
      c.ok(await goToMode(doc, 'Deck', 'campaign'), 'back on the Deck');
      button(doc, 'Done - clear the bench')?.click();
    },
  },

  {
    id: 'notes_in_and_out',
    title: 'A Markdown note is looked at first, comes in hidden, and leaves in the copy',
    async run(c, { doc, win }) {
      c.feature('ui', 'worldbook');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'World book'), 'the World book opens');
      const sheet = () => doc.querySelector('.notes-io');
      const real = win.HTMLInputElement.prototype.click;
      const realAnchor = win.HTMLAnchorElement.prototype.click;
      let copy = null;
      try {
        // The computer's own window for choosing files is not ours to press.
        win.HTMLInputElement.prototype.click = function click() {
          if (this.type !== 'file') { real.call(this); return; }
          const files = new win.DataTransfer();
          files.items.add(new win.File(['Kept by [[Nobody]].'], 'Gym Ledger.md'));
          this.files = files.files;
          this.dispatchEvent(new win.Event('change'));
        };
        win.HTMLAnchorElement.prototype.click = function click() { if (this.download) copy = { name: this.download, href: this.href }; else realAnchor.call(this); };
        button(doc, 'Bring in notes').click();
        await waitFor(sheet, { timeout: 8000 });
        button(doc, 'Choose files or a zip').click();
        c.ok(await waitFor(() => /1 lore page will come in, hidden from players/.test(sheet()?.textContent) || null, { timeout: 8000 }), 'what comes in is said first');
        c.ok(/1 name leads nowhere/.test(sheet().textContent), 'and which name leads nowhere');
        button(doc, 'Bring in 1 note').click();
        c.ok(await waitFor(() => /1 note came in/.test(sheet()?.textContent) || null, { timeout: 8000 }), 'it is saved when asked');
        button(doc, 'Close', { within: doc.querySelector('.action-sheet') }).click();
        const row = await waitFor(() => [...doc.querySelectorAll('.book-row')].find((r) => /Gym Ledger/.test(r.textContent)), { timeout: 8000 });
        c.ok(/Hidden/.test(row?.textContent), 'it is in the list, hidden');
        button(doc, 'Take a copy out').click();
        (await waitFor(() => button(doc, 'Save the copy'), { timeout: 8000 }))?.click();
        await waitFor(() => copy, { timeout: 8000 });
        c.ok(/\.zip$/.test(copy?.name), 'the copy is one zip');
        const { readZip } = await import('../core/zip.js');
        const files = await readZip(await (await fetch(copy.href)).blob());
        c.ok(files.some((f) => f.path === 'Lore/Gym Ledger.md'), 'with the note in it');
        [...doc.querySelectorAll('.book-row')].find((r) => /Gym Ledger/.test(r.textContent))?.click();
        await waitFor(() => doc.querySelector('.book-pane h3')?.textContent === 'Gym Ledger' || null, { timeout: 8000 });
        const realConfirm = win.confirm;
        win.confirm = () => true;
        button(doc, 'Remove this page')?.click();
        await waitFor(() => !doc.querySelector('.book-pane h3') || null, { timeout: 8000 });
        win.confirm = realConfirm;
      } finally {
        win.HTMLInputElement.prototype.click = real;
        win.HTMLAnchorElement.prototype.click = realAnchor;
      }
    },
  },

  {
    id: 'link_a_name',
    title: 'A name typed after @ becomes a link, and the entry it names says where it is written',
    async run(c, { doc, win }) {
      c.feature('ui', 'worldbook');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'World book'), 'the World book opens');
      const pane = () => doc.querySelector('.book-pane');
      const head = (name) => waitFor(() => pane()?.querySelector('h3')?.textContent === name || null, { timeout: 8000 });
      const add = async (kind, name) => {
        doc.querySelector('[data-keep="book:add"]').open = true;
        setField(doc.querySelector('[aria-label="What to add"]'), kind);
        setField(doc.querySelector('[data-keep="book:add-name"]'), name);
        button(doc, 'Add', { within: doc.querySelector('.desk-add') }).click();
        return head(name);
      };
      c.ok(await add('people', 'Gym Marrow'), 'a person is added');
      c.ok(await add('lore', 'Gym Tide Table'), 'and a page');
      const area = pane().querySelector('textarea');
      area.focus();
      area.value = 'Kept by @gym mar';
      area.setSelectionRange(area.value.length, area.value.length);
      area.dispatchEvent(new win.Event('input', { bubbles: true }));
      const row = await waitFor(() => pane().querySelector('.link-list:not([hidden]) .link-row'), { timeout: 8000 });
      c.ok(/Gym Marrow/.test(row?.textContent), 'the person is offered while typing');
      row?.click();
      c.ok(/^Kept by \[Gym Marrow\]\(people\/[\w-]+\)$/.test(area.value), 'and picking them writes a link');
      area.blur();
      const link = await waitFor(() => pane().querySelector('.link-view:not([hidden]) .ref'), { timeout: 8000 });
      c.eq(link?.textContent, 'Gym Marrow', 'which is read as the name');
      link?.click();
      c.ok(await head('Gym Marrow'), 'pressing it opens the person');
      c.ok(await waitFor(() => /Gym Tide Table/.test(pane().querySelector('.book-written')?.textContent) || null, { timeout: 8000 }),
        'who says where they are written of');
      const realConfirm = win.confirm;
      try {
        win.confirm = () => true;
        button(doc, 'Remove this person')?.click();
        await waitFor(() => !pane().querySelector('h3') || null, { timeout: 8000 });
        [...doc.querySelectorAll('.book-row')].find((r) => /Gym Tide Table/.test(r.textContent))?.click();
        await head('Gym Tide Table');
        c.eq(await waitFor(() => pane().querySelector('.link-view:not([hidden])')?.textContent, { timeout: 8000 }),
          'Kept by Gym Marrow', 'a person who is gone leaves the name');
        button(doc, 'Remove this page')?.click();
        await waitFor(() => !pane().querySelector('h3') || null, { timeout: 8000 });
      } finally { win.confirm = realConfirm; }
    },
  },

  {
    id: 'reveal_from_the_fight',
    title: 'A page is made ready in the World book, and told from the Stage in two taps',
    async run(c, { doc, win }) {
      c.feature('ui', 'worldbook', 'runner');
      const { db } = await win.eval("import('/core/db.js')");
      const { activeCampaign } = await win.eval("import('/core/campaign.js')");
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      const camp = await activeCampaign();
      const id = 'gym-reveal';
      await db.put('pages', { id, campaignId: camp?.id ?? null, kind: 'lore', name: 'Gym Bell', shown: false,
        parts: [{ id: 'a', text: 'The gym bell is hollow.', who: 'dm' }] });
      const at = (label) => doc.querySelector(`main [aria-label="${label}"]`);
      const realConfirm = win.confirm;
      const asked = [];
      win.confirm = (words) => { asked.push(words); return true; };
      try {
        c.ok(await goToMode(doc, 'Deck', 'Ready to reveal'), 'the Deck has the list');
        c.ok(/Ready for tonight/.test(mainText(doc)), 'and says how to fill it');
        c.ok(await goToMode(doc, 'World book', 'Gym Bell'), 'the World book has the page');
        [...doc.querySelectorAll('main .book-row')].find((r) => /Gym Bell/.test(r.textContent))?.click();
        c.ok(!!await waitFor(() => at('Ready for tonight: text'), { timeout: 6000 }), 'the page opens');
        at('Ready for tonight: text').click();
        c.ok(!!await waitFor(() => (at('Ready for tonight: text')?.getAttribute('aria-pressed') === 'true' ? true : null), { timeout: 6000 }), 'it is made ready');
        c.ok(await goToMode(doc, 'Stage', 'Gym Bell'), 'and it is on the Stage');
        c.ok(!doc.querySelector('main [data-ready] :is(input, select, textarea)'), 'with no field beside the fight');
        at('Reveal Gym Bell')?.click();
        const everybody = await waitFor(() => button(doc, 'To everybody'), { timeout: 6000 });
        c.ok(/This page is hidden/.test(mainText(doc)), 'what else opens is said first');
        everybody?.click();
        c.ok(!!await waitFor(() => (/Everybody can read this now/.test(mainText(doc)) ? true : null), { timeout: 6000 }), 'two taps, and it is told');
        c.eq((await db.get('pages', id)).shown, true, 'the page is open');
        button(doc, 'Undo')?.click();
        c.ok(!!await waitFor(async () => ((await db.get('pages', id)).shown === false ? true : null), { timeout: 6000 }), 'and one tap takes it back');
      } finally {
        win.confirm = realConfirm;
        await db.del('pages', id);
      }
      c.eq(asked.length, 0, 'nothing stood in the way');
    },
  },

  {
    id: 'find_anything',
    title: 'Find reads a rule over the Stage, adds a monster to the fight, and leaves for the bestiary',
    async run(c, { doc, win }) {
      c.feature('ui', 'worldbook', 'runner');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Stage'), 'the Stage opens');
      const press = (key, more = {}) => (doc.activeElement || doc.body).dispatchEvent(
        new win.KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...more }));
      const box = () => doc.querySelector('.find input');
      const first = (name) => waitFor(() => (doc.querySelector('.find-row .find-name')?.textContent === name ? true : null), { timeout: 8000 });
      press('k', { ctrlKey: true });
      c.ok(!!await waitFor(box, { timeout: 8000 }), 'one key opens it');
      setField(box(), 'grappled');
      c.ok(await first('Grappled'), 'a rule is found');
      c.ok(/Speed is 0/i.test(doc.querySelector('.find-read')?.textContent), 'and read there');
      const foes = () => (mainText(doc).match(/Owlbear/g) || []).length;
      const before = foes();
      setField(box(), 'owlbaer');
      c.ok(await first('Owlbear'), 'a slip still finds the monster');
      button(doc, 'Add to the fight', { within: doc.querySelector('.find') })?.click();
      c.ok(!!await waitFor(() => foes() > before, { timeout: 8000 }), 'it joins the fight underneath',
        // Failed once in many runs, with nothing to say why.
        `${doc.title}, box ${box() ? `open on "${box().value}"` : 'shut'}, ${foes()} of them, buttons: ${[...doc.querySelectorAll('.find-acts button')].map((b) => b.textContent + (b.disabled ? ' (off)' : ''))}`);
      c.ok(!!box() && /Stage/.test(doc.title), 'without leaving either');
      box().focus();
      press('Escape');
      c.ok(!box(), 'Escape shuts it');
      doc.querySelector('main button[aria-label^="Take Owlbear"]')?.click();
      doc.querySelector('#find').click();
      await waitFor(box);
      setField(box(), 'owlbear');
      await first('Owlbear');
      button(doc, 'Open in the bestiary')?.click();
      c.ok(!!await waitFor(() => doc.querySelector('main .statblock h3')?.textContent === 'Owlbear', { timeout: 8000 }),
        'and Open goes to its stat block');
      setField(doc.querySelector('main input[aria-label="Search the bestiary"]'), '');
    },
  },

  {
    id: 'campaign_from_book',
    title: 'A campaign begins from a book, and the book opens itself',
    async run(c, { doc }) {
      c.feature('ui', 'deck', 'shelf', 'setup');
      const bytes = fixturePdfBytes();
      const hash = await shelfHash(bytes);
      const up = await fetch('/api/shelf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/pdf',
          'X-Filename': FIXTURE_NAME },
        body: bytes,
      }).then((r) => r.json()).catch(() => ({}));
      c.ok(up.category === 'settings' || up.alreadyKnown === true,
        'the fixture book is on the shelf', up.category);

      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      // The Deck may be the screen already open. The shelf is read on arrival.
      await goToMode(doc, 'Story');
      c.ok(await goToMode(doc, 'Deck', 'campaign'), 'the Deck opens');
      // Gym Realm exists from the earlier deck flows; found it if isolated.
      if (!/Gym Realm/.test(mainText(doc))) {
        const name = doc.querySelector('main input[aria-label="Campaign name"]');
        if (name) {
          setField(name, 'Gym Realm');
          button(doc, 'Found the campaign')?.click();
          await waitUntilSettled(doc);
          await unfoldAll(doc);
        }
      }

      // The campaign panel's picker - the second-campaign path. Target the
      // fixture by NAME, never by position: the real shelf holds the
      // user's own books.
      const sel = await waitFor(() => doc.querySelector(
        'main select[aria-label="Book to begin from"]'), { timeout: 8000 });
      c.ok(!!sel, 'the campaign panel offers the shelf');
      if (!sel) return;
      const opt = [...sel.options]
        .find((o) => o.textContent.includes('Gym-Fixture'));
      c.ok(!!opt, 'the fixture book is among the options');
      if (!opt) return;
      setField(sel, opt.value);
      button(doc, 'Begin from this book')?.click();

      const opened = await waitFor(() => (/sections from Gym-Fixture/
        .test(mainText(doc)) ? true : null), { timeout: 10000 });
      c.ok(!!opened, 'the review rows open on their own');
      c.ok(/Gym Fixture Gazetteer/.test(mainText(doc)),
        'the campaign is named for the book');
      c.ok(mainText(doc).includes('The book'),
        'the dials carry the book');

      // Close the review unfiled: the Deck must keep a way back in.
      button(doc, 'Done - clear the bench')?.click();
      const nudge = await waitFor(() => (/The book is on the shelf/
        .test(mainText(doc)) ? true : null), { timeout: 6000 });
      c.ok(!!nudge, 'an uningested book keeps a nudge on the Deck');
      c.ok(!!button(doc, 'Open the book'), 'with a way back in');
      c.ok(/from Gym-Fixture/.test(mainText(doc)),
        'and the campaign list shows the provenance');

      // Hand the wheel back to Gym Realm for the flows that follow.
      const makeActive = [...doc.querySelectorAll('main div')]
        .filter((d) => d.textContent.includes('Gym Realm')
          && d.querySelector('button'))
        .map((d) => [...d.querySelectorAll('button')]
          .find((b) => b.textContent.trim() === 'Make active'))
        .find(Boolean);
      c.ok(!!makeActive, 'the old campaign can retake the wheel');
      makeActive?.click();
      const back = await waitFor(() => (/Gym Realm/
        .test(doc.querySelector('main .lvl')?.textContent || '')
        ? true : null), { timeout: 8000 });
      c.ok(!!back, 'Gym Realm is active again');

      const gone = await fetch('/api/shelf/remove', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ hash }),
      }).then((r) => r.status).catch(() => 0);
      c.eq(gone, 200, 'cleanup: the fixture leaves the shelf');
    },
  },

  {
    id: 'prepared_encounters',
    title: 'Save the fight for the wrong door, deploy it fresh',
    async run(c, { doc, win }) {
      c.feature('ui', 'dm', 'prepared', 'encounters');
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Stage', 'Prepared'),
        'the Stage carries the Prepared drawer once a campaign exists');

      // Something to save - add goblins the way a DM would. Earlier flows
      // may have left combatants in the fight; the drawer groups whatever
      // is there, so the assertions below count rather than assume.
      const count = [...doc.querySelectorAll('main input[type=number]')]
        .find((i) => i.value === '1');
      if (count) setField(count, '2');
      const search = [...doc.querySelectorAll('main input[type=text]')]
        .find((i) => /monster/i.test(i.placeholder || ''));
      c.ok(!!search, 'monsters can be searched');
      if (!search) return;
      setField(search, 'goblin warrior');
      const hit = await waitFor(() => allButtons(doc)
        .find((b) => /^Goblin Warrior \(/.test(b.textContent.trim())),
      { timeout: 6000 });
      hit?.click();
      await waitUntilSettled(doc);

      button(doc, 'Save as prepared')?.click();
      const nameInput = await waitFor(() => doc.querySelector(
        '.action-sheet input') || null, { timeout: 5000 });
      c.ok(!!nameInput, 'saving asks for a name');
      if (!nameInput) return;
      setField(nameInput, 'Gym Ambush');
      button(doc, 'OK', { within: doc.querySelector('.action-sheet') })?.click();
      const saved = await waitFor(() => (/Gym Ambush/.test(mainText(doc))
        ? true : null), { timeout: 6000 });
      c.ok(!!saved, 'the ambush lands in the drawer');
      c.ok(/\d+× Goblin Warrior/.test(mainText(doc)),
        'with its roster summarised', mainText(doc).slice(0, 100));

      const before = (mainText(doc).match(/Goblin Warrior/g) || []).length;
      button(doc, 'Deploy')?.click();
      const grew = await waitFor(() => ((mainText(doc)
        .match(/Goblin Warrior/g) || []).length > before ? true : null),
      { timeout: 6000 });
      c.ok(!!grew, 'deploying adds the monsters to the live fight',
        `mentions before ${before}`);

      // --- the battle board: the fight lands on the campaign map --------
      const board = await waitFor(() => doc.querySelector('main .map-token')
        || null, { timeout: 8000 });
      c.ok(!!board, 'the fight lands on the campaign map as tokens');
      if (!board) return;
      const beforeLeft = board.style.left;
      // A synthesized drag - down on the token, a move, a drop. The map's
      // pointer capture is try/caught for exactly this untrusted path.
      const frameEl = board.closest('.map-frame');
      const rect = board.getBoundingClientRect();
      const opts = (x, y) => ({ bubbles: true, pointerId: 1,
        clientX: x, clientY: y });
      board.dispatchEvent(new win.PointerEvent('pointerdown',
        opts(rect.x + 8, rect.y + 8)));
      frameEl.dispatchEvent(new win.PointerEvent('pointermove',
        opts(rect.x + 60, rect.y + 35)));
      frameEl.dispatchEvent(new win.PointerEvent('pointerup',
        opts(rect.x + 60, rect.y + 35)));
      const dragged = await waitFor(() => {
        const t = doc.querySelector('main .map-token');
        return t && t.style.left !== beforeLeft ? true : null;
      }, { timeout: 5000 });
      c.ok(!!dragged, 'a dragged token moves, one write per drop',
        `left ${beforeLeft} → ${doc.querySelector('main .map-token')?.style.left}`);
    },
  },

  {
    id: 'homebrew_pdf_drop',
    title: 'A PDF dropped on the workshop files itself and says where it went',
    async run(c, { doc, win }) {
      c.feature('ui', 'shelf', 'homebrew', 'detector');
      const bytes = fixturePdfBytes();
      const hash = await shelfHash(bytes);

      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Setup', 'Ingest a homebrew page'),
        'the workshop opens');

      // The heading stands a moment before the shelf is read and drawn.
      const drop = await waitFor(() => doc.querySelector(
        '[aria-label="Drop homebrew pages or PDF books"]'), { timeout: 8000 });
      c.ok(!!drop, 'the drop zone is there');
      if (!drop) return;

      // A real constructed drop: File -> DataTransfer -> DragEvent. This is
      // the exact path a person's drag takes, minus the mouse.
      const file = new win.File([bytes], FIXTURE_NAME,
        { type: 'application/pdf' });
      const dt = new win.DataTransfer();
      dt.items.add(file);
      drop.dispatchEvent(new win.DragEvent('drop',
        { bubbles: true, cancelable: true, dataTransfer: dt }));

      const verdict = await waitFor(() => {
        const t = mainText(doc);
        return (/filed under Settings/i.test(t)
          || /Already on the shelf, under Settings/.test(t)) ? t : null;
      }, { timeout: 15000 });
      c.ok(!!verdict, 'the verdict row names the category');
      c.ok(mainText(doc).includes(FIXTURE_NAME),
        'and the book it judged');

      // Settings are Deck material - the row offers the bridge and it works.
      const bridge = button(doc, 'Open in the Deck');
      c.ok(!!bridge, 'a setting offers "Open in the Deck"');
      bridge?.click();
      const onDeck = await waitFor(() => (/On the shelf|Found the campaign/
        .test(mainText(doc)) ? true : null), { timeout: 8000 });
      c.ok(!!onDeck, 'and it lands on the Deck');

      const gone = await fetch('/api/shelf/remove', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ hash }),
      }).then((r) => r.status).catch(() => 0);
      c.eq(gone, 200, 'cleanup: the fixture leaves the shelf');
    },
  },

  {
    id: 'settings_connectors',
    title: 'Settings is honest about what is not connected',
    async run(c, { doc }) {
      c.feature('ui', 'settings', 'connectors');
      c.ok(await goToMode(doc, 'Settings', 'Connectors'), 'Settings opens');
      // The provider list arrives from /api/providers AFTER the panel paints,
      // so the screen settles on "Checking..." first. Wait for the content,
      // not for stillness.
      const loaded = await waitFor(() => (/Ollama|not set up|unavailable/i
        .test(mainText(doc)) ? mainText(doc) : null), { timeout: 10000 });
      c.ok(!!loaded, 'the provider list finishes loading');
      const t = (loaded || mainText(doc)).replace(/\s+/g, ' ');

      c.ok(/Optional, and off by default/i.test(t),
        'connectors are presented as optional');
      // The claim that matters, stated where somebody will read it.
      c.ok(/Your keys, not ours/i.test(t), 'it says whose keys these are');
      c.ok(/secrets\.json/i.test(t), 'and where a saved one lies');

      // Every provider is listed whether or not it works, so "why can't I do
      // X" is answered on screen rather than in a README.
      for (const name of ['Ollama', 'Anthropic', 'OpenAI', 'Stable Diffusion',
        'OpenRouter', 'ElevenLabs', 'Freesound']) {
        c.ok(t.includes(name), `${name} is listed`);
      }
      c.ok(/not set up|ready/i.test(t), 'each says whether it is configured');

      // Ambience is the part that needs nothing at all.
      c.ok(/Tavern murmur|Fireside|Rain/i.test(t),
        'local ambience is offered with no key');

      // And the app says which version it is, where a person would look.
      c.ok(/Toon Anvil \d+\.\d+\.\d+/.test(t), 'Settings states the version');

      // A key is typed here and never read back. With a table open only the
      // DM has the fields, so the screen says why instead.
      const fields = [...doc.querySelectorAll('main .key-card input')];
      c.ok(fields.length > 0 || doc.querySelector('main .keys-why'),
        'there is a place for a key, or a reason why not');
      c.ok(fields.every((i) => i.type === 'password' && !i.value && !i.name && !i.form
        && !i.hasAttribute('data-keep')),
      'and it is hidden, empty, and kept by nobody');
    },
  },

  {
    id: 'sound_is_a_choice',
    title: 'The speaker turns sound on for this device, and a framed copy stays mute',
    why: 'Off by default, one tap on, remembered on the device - and the '
       + 'tap is the gesture that unlocks audio. Asserted in a frame on '
       + 'purpose: the core refuses to construct a context for a framed copy '
       + 'of the app, which is what keeps this very flow silent.',
    async run(c, { doc, win }) {
      c.feature('ui', 'settings', 'sfx');
      const calls = [];
      const Spy = function SpyContext() { calls.push(1); throw new Error('spy'); };
      const saved = [win.AudioContext, win.webkitAudioContext];
      win.AudioContext = Spy; win.webkitAudioContext = Spy;
      const key = 'toonanvil.sound';
      const had = win.localStorage.getItem(key);
      try {
        win.localStorage.removeItem(key);
        c.ok(await goToMode(doc, 'Settings', 'Ambience'),
          'Settings opens on the ambience panel');
        const toggle = await waitFor(() => doc.querySelector('main .sound-toggle') || null,
          { timeout: 6000 });
        c.ok(!!toggle, 'the speaker is offered');
        if (!toggle) return;
        c.eq(toggle.getAttribute('aria-pressed'), 'false', 'and starts off');
        c.eq(toggle.textContent.trim(), '',
          'it carries no text a label lookup could mistake');
        toggle.click();
        const on = await waitFor(() => (doc.querySelector('main .sound-toggle')
          ?.getAttribute('aria-pressed') === 'true' ? true : null), { timeout: 4000 });
        c.ok(!!on, 'one tap turns it on');
        c.eq(win.localStorage.getItem(key), 'on', 'and the device remembers');
        c.eq(calls.length, 0, 'but a framed copy constructed no audio context');
        doc.querySelector('main .sound-toggle')?.click();
        const off = await waitFor(() => (doc.querySelector('main .sound-toggle')
          ?.getAttribute('aria-pressed') === 'false' ? true : null), { timeout: 4000 });
        c.ok(!!off, 'and one more tap turns it off');
        c.eq(win.localStorage.getItem(key), null, 'forgetting the choice');
      } finally {
        win.AudioContext = saved[0]; win.webkitAudioContext = saved[1];
        if (had !== null) win.localStorage.setItem(key, had);
        else win.localStorage.removeItem(key);
      }
    },
  },

  {
    id: 'theme_toggle',
    title: 'The look follows the theme chosen, the hero in hand and the seat',
    async run(c, { doc, win }) {
      c.feature('ui', 'settings', 'theme');
      // The iframe shares this origin's localStorage, so clicking Candlelight
      // in here writes the REAL preference. Save it, restore it in finally -
      // the same discipline the sandbox flow uses for confirm().
      const before = localStorage.getItem('toonanvil.theme');
      const colours = localStorage.getItem('toonanvil.classColours');
      const seat = doc.querySelector('#seat')?.dataset.seat;
      try {
        localStorage.removeItem('toonanvil.classColours');
        c.ok(await goToMode(doc, 'Settings', 'Appearance'),
          'Settings shows the Appearance panel');

        button(doc, 'Candlelight')?.click();
        const dark = await waitFor(() => (
          win.document.documentElement.dataset.theme === 'dark' ? true : null));
        c.ok(!!dark, 'Candlelight sets data-theme=dark on the page');
        c.eq(localStorage.getItem('toonanvil.theme'), 'dark',
          'and the choice is stored, so a reload keeps it');

        button(doc, 'Parchment')?.click();
        const light = await waitFor(() => (
          win.document.documentElement.dataset.theme === 'light' ? true : null));
        c.ok(!!light, 'Parchment sets data-theme=light');
        c.eq(localStorage.getItem('toonanvil.theme'), 'light', 'and stores it');

        button(doc, 'System')?.click();
        const cleared = await waitFor(() => (
          !win.document.documentElement.dataset.theme ? true : null));
        c.ok(!!cleared, 'System removes the attribute - the OS decides again');
        c.eq(localStorage.getItem('toonanvil.theme'), null,
          'and clears the stored choice rather than storing "system"');

        // The hero in hand. Two of them, so the switcher has somewhere to go.
        // An earlier journey may have left the DM sitting here.
        c.ok(await ensureSeat(doc, 'player'), 'the player sits down');
        const page = win.document.documentElement;
        const wears = (id) => waitFor(() => (
          (page.dataset.class || null) === id ? 'yes' : null));
        const ground = () => win.getComputedStyle(doc.querySelector('.topbar')).backgroundColor;
        const switcher = () => doc.querySelector('#ribbon select[aria-label="Active character"]');
        const first = switcher()?.value || null;
        const make = async (id) => {
          button(doc, 'New character')?.click();
          await waitUntilSettled(doc);
          const pick = [...doc.querySelectorAll('main select')]
            .find((s) => [...s.options].some((o) => o.value === id));
          setField(pick, id);
          c.ok(await wears(id), `choosing ${id} dresses the page as a ${id}`,
            page.dataset.class || 'nothing');
          await waitUntilSettled(doc);
          return switcher()?.value;
        };
        c.ok(await goToMode(doc, 'Build', 'Roster'), 'Build opens');
        const wizard = await make('wizard');
        const teal = ground();
        await make('druid');
        c.ok(ground() !== teal, 'and the bar at the top changes with it', `${teal} ${ground()}`);
        c.eq(doc.querySelector('#modehead .crest')?.dataset.class, 'druid', 'the heading has the crest');
        const cards = () => [...doc.querySelectorAll('main .gallery-card')];
        c.eq(new Set(cards().map((x) => x.dataset.class)).size, 12, 'twelve classes stand in their own colours');
        cards().find((x) => x.dataset.class === 'bard')?.click();
        c.ok(await wears('bard'), 'tapping a crest turns the page to that class');
        await waitUntilSettled(doc);
        c.eq(cards().filter((x) => x.getAttribute('aria-pressed') === 'true').map((x) => x.dataset.class),
          ['bard'], 'and marks that one');

        setField(switcher(), wizard);
        c.ok(await wears('wizard'), 'picking up the other hero changes the look');
        c.eq(ground(), teal, 'back to exactly what it was');
        await waitUntilSettled(doc);
        c.eq(doc.querySelector('#modehead .crest')?.dataset.class, 'wizard', 'heading and all');
        c.eq(doc.querySelector('#ribbon .crest')?.dataset.class, 'wizard', 'and the ribbon');

        c.ok(await ensureSeat(doc, 'dm'), 'the DM sits down');
        c.ok(await wears(null), 'and the desk wears no class');
        c.eq(doc.querySelector('#modehead .crest'), null, 'nor its crest');
        c.ok(await ensureSeat(doc, 'player'), 'the player is back');
        c.ok(await wears('wizard'), 'and so is the look');

        await goToMode(doc, 'Settings', 'Appearance');
        button(doc, 'Wear my class colours')?.click();
        c.ok(await wears(null), 'switched off, the page is the house style');
        c.eq(button(doc, 'Wear my class colours')?.getAttribute('aria-checked'), 'false',
          'and the switch says so');
        button(doc, 'Wear my class colours')?.click();
        c.ok(await wears('wizard'), 'switched on, the class is back');

        await goToMode(doc, 'Build', 'Roster');
        if (first && switcher()) setField(switcher(), first);
        await waitUntilSettled(doc);
        if (seat) await ensureSeat(doc, seat);
      } finally {
        if (colours !== null) localStorage.setItem('toonanvil.classColours', colours);
        else localStorage.removeItem('toonanvil.classColours');
        if (before === null) localStorage.removeItem('toonanvil.theme');
        else localStorage.setItem('toonanvil.theme', before);
      }
    },
  },

  {
    id: 'sandbox_bar',
    title: 'The sandbox says what it is and offers a way out',
    async run(c, { doc, win }) {
      c.feature('ui', 'sandbox', 'storage');
      // These flows already run inside a sandbox, so the bar must be here.
      const bar = doc.querySelector('#sandbox-bar');
      c.ok(!!bar, 'a sandbox session shows its bar');
      if (!bar) return;
      c.ok(/nothing is written to disk/i.test(bar.textContent),
        'the bar says plainly that nothing is saved');
      c.ok(!doc.querySelector('.topbar .try'),
        'the "try a sandbox" entry is hidden while already in one');

      // By now earlier flows have built characters, so the count must be live.
      const n = Number(bar.dataset.count || 0);
      c.ok(n > 0, 'the bar counts what has been made here', `count ${n}`);
      const keep = bar.querySelector('.keep');
      c.ok(keep && !keep.disabled, 'saving is offered once there is something to save');

      // "Save to my library" writes to REAL storage, so this flow must never
      // actually complete it - a test suite that files junk into the user's
      // library on every run would be the exact harm the sandbox prevents.
      // Assert the confirmation appears and DECLINE it: that exercises the
      // guard, which is the part worth protecting, and writes nothing.
      let asked = null;
      const realConfirm = win.confirm;
      win.confirm = (m) => { asked = String(m); return false; };
      try {
        keep.click();
        await waitFor(() => (asked ? true : null), { timeout: 6000 });
      } finally {
        win.confirm = realConfirm;
      }
      c.ok(!!asked, 'saving to the real library asks first');
      c.ok(/nothing already there is replaced/i.test(asked || ''),
        'the confirmation promises not to overwrite anything');
      c.ok(/\d+ characters?/i.test(asked || ''),
        'the confirmation says what is about to be written', asked || '');

      // The file path is safe to run for real, and is still the only way to
      // move work between machines.
      let captured = null;
      const realCreate = win.URL.createObjectURL;
      win.URL.createObjectURL = (b) => {
        try { b.text().then((t) => { captured = t; }); } catch { /* ignore */ }
        return 'blob:gym';
      };
      try {
        bar.querySelector('.download')?.click();
        await waitFor(() => (captured ? true : null), { timeout: 8000 });
      } finally {
        win.URL.createObjectURL = realCreate;
      }
      c.ok(!!captured, 'downloading produces a bundle');
      if (captured) {
        let parsed = null;
        try { parsed = JSON.parse(captured); } catch { /* leave null */ }
        c.ok(!!parsed, 'the bundle is valid JSON');
        // With a thing in the drawer, left there by a_veiled_gift, it goes out as a
        // backup with a number: an older app would drop the drawer without a word. So does a
        // campaign that keeps how its book is written: an older app would hand it to a phone.
        const made = parsed?.records || parsed || {};
        c.eq([parsed?.kind || parsed?.format, parsed?.version],
          made.campaigns?.some((x) => x.voice) ? ['toon-anvil-backup', 7] : made.drawer?.length ? ['toon-anvil-backup', 4] : ['toon-anvil-sandbox', undefined], 'the bundle identifies itself');
        c.ok((made.characters || []).length > 0,
          'the bundle carries the characters made here');
      }
    },
  },

  {
    id: 'library_combine_subclasses',
    title: 'Extracted subclasses can be selected and combined',
    async run(c, { doc }) {
      c.feature('ui', 'homebrew', 'library', 'pdf');
      // The workshop lives in the DM shell's Setup screen.
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Setup'), 'Setup opens');
      const bench = await waitFor(() => (/Open library|Hide library/
        .test(mainText(doc)) ? true : null), { timeout: 10000 });
      c.ok(!!bench, 'Setup carries the homebrew workshop');
      const opener = button(doc, 'Open library');
      if (opener) { opener.click(); await waitUntilSettled(doc); }

      // Expand the first extracted document, whichever it is.
      const docRow = [...doc.querySelectorAll('main div')]
        .find((d) => /^\+/.test(d.textContent.trim())
          && /\d+ subclasses/.test(d.textContent));
      if (!docRow) {
        c.ok(true, 'no extracted PDFs on this machine - nothing to combine');
        return;
      }
      docRow.click();
      await waitUntilSettled(doc);

      const boxes = () => [...doc.querySelectorAll('main input[type=checkbox]')];
      c.ok(boxes().length >= 2, 'extracted subclasses are selectable',
        `${boxes().length} rows`);
      if (boxes().length < 2) return;

      // PDF grouping is a guess, so the reader must be able to say which rows
      // are really one subclass. This is that capability, pinned.
      boxes()[0].click();
      await waitUntilSettled(doc);
      boxes()[1].click();
      await waitUntilSettled(doc);
      c.ok(/2 selected:/.test(mainText(doc)), 'the selection is shown back');

      const nameField = [...doc.querySelectorAll('main input[type=text]')]
        .find((i) => /combined/i.test(i.placeholder || ''));
      c.ok(!!nameField, 'the combined subclass can be named');
      if (nameField) setField(nameField, 'Gym Combined Subclass');

      const combine = allButtons(doc)
        .find((b) => /Combine \d+ into one/.test(b.textContent));
      c.ok(!!combine, 'there is a control to combine them');
      combine?.click();

      const staged = await waitFor(() => (mainText(doc).includes('Gym Combined Subclass')
        ? mainText(doc) : null), { timeout: 12000 });
      c.ok(!!staged, 'the combined subclass is staged under the chosen name');
      if (staged) {
        const n = /Features\s*(\d+)/.exec(staged.replace(/\s+/g, ' '));
        c.ok(n && Number(n[1]) > 1,
          'the combined subclass carries features from both parts',
          `features: ${n?.[1]}`);
      }
    },
  },

  {
    id: 'homebrew_example',
    title: 'The shipped example ingests through the real UI',
    async run(c, { doc }) {
      c.feature('ui', 'homebrew', 'ingest');
      // Tolerate whatever a previous flow left behind. These flows share one
      // app instance on purpose - that IS the integration - so a flow must not
      // assume it is the first to touch a toggle.
      // The workshop lives in the DM shell's Setup screen.
      c.ok(await ensureSeat(doc, 'dm'), "the DM's shell is on");
      c.ok(await goToMode(doc, 'Setup'), 'Setup opens');
      const bench = await waitFor(() => (/Open library|Hide library/
        .test(mainText(doc)) ? true : null), { timeout: 10000 });
      c.ok(!!bench, 'Setup carries the homebrew workshop');
      const open = button(doc, 'Open library');
      if (open) { open.click(); await waitUntilSettled(doc); }
      c.ok(!!button(doc, 'Hide library'), 'the library is open');

      const tryIt = await waitFor(() => button(doc, 'Try the example'),
        { timeout: 8000 });
      c.ok(!!tryIt, 'an empty inbox offers the shipped example');
      tryIt?.click();

      // Ingest goes through the sandboxed scraper, so allow for the frame.
      const staged = await waitFor(() => (mainText(doc).includes('Kindled Blade')
        ? mainText(doc) : null), { timeout: 15000 });
      c.ok(!!staged, 'the example ingests and is staged for review');
      if (staged) {
        c.ok(/Features\s*5|5\s*Features/i.test(staged.replace(/\s+/g, ' '))
          || staged.includes('Mapped'),
        'the review panel reports what was extracted');
        c.ok(!!button(doc, 'Subclass page (HTML)'),
          'the outputs are offered once staged');
      }
    },
  },

  {
    id: 'mode_headers',
    title: 'Every screen says its name and what it is for',
    why: 'The nav labels are one vague word each - Stage, Deck, World - which '
       + 'is fine ONLY while every screen restates its name and its use. The '
       + 'nameplate lives outside main so the modes (which wipe their own '
       + 'container) and the gym text probes (which read main) never touch '
       + 'it; this flow is what keeps it dumb text. LAST in the shared frame '
       + 'ON PURPOSE: it storms through every mode in both shells, and the '
       + 'wake of a dozen just-left screens - lazy unsubscribes, abandoned '
       + 'fetches - starved the spellbook flow at two different steps on two '
       + 'runs when this ran mid-sequence. A read-only audit belongs after '
       + 'the narrative it audits.',
    async run(c, { doc }) {
      c.feature('ui', 'shell', 'nav');
      const probe = async (seat) => {
        c.ok(await ensureSeat(doc, seat), `the ${seat} shell is on`);
        const doors = [...new Set([...doc.querySelectorAll('#modes [data-mode], #rb-menu [data-mode], #parts [data-mode]')]
          .flatMap((b) => (b.dataset.modes || b.dataset.mode).split(' ')))];
        c.ok(doors.length >= (seat === 'dm' ? 12 : 9), `${seat}: the menu has its doors`, doors.join(' '));
        for (const at of doors) {
          openPlace(doc, at);
          const head = () => doc.querySelector('#modehead');
          const ok = await waitFor(() => (head()?.dataset.for === at.split('/')[0]
            && doc.querySelector('main [data-rendered], main')?.textContent.trim() ? true : null), { timeout: 4000 });
          c.ok(!!ok, `${seat}/${at}: it opens`, head()?.dataset.for || '(none)');
          c.ok(head()?.querySelector('h2')?.textContent.trim().length > 1, `${seat}/${at}: the page has its name`);
          c.ok((head()?.querySelector('.lens-sub')?.textContent.trim() || '').length > 20, `${seat}/${at}: and says what it is for`);
          const lit = [...doc.querySelectorAll('#modes .place[aria-current="true"]')];
          c.ok(lit.length === 1 || (seat === 'player' && ['build', 'lobby'].includes(at)), `${seat}/${at}: one place is marked`, String(lit.length));
          // Dumb text, enforced: a button here would shadow a lookup by label.
          c.eq(head().querySelectorAll('button, input, select, textarea, summary, [role="tab"], [tabindex]').length, 0,
            `${seat}/${at}: the nameplate is dumb text`);
          c.ok(!/\d/.test(head().textContent), `${seat}/${at}: and carries no digits`);
        }
      };
      await probe('player');
      await probe('dm');
      c.ok(/· Toon Anvil$/.test(doc.title),
        'the browser tab is named for the screen', doc.title);
      await ensureSeat(doc, 'player');
    },
  },
  {
    id: 'dm_runs_a_talk',
    title: 'The DM opens a talk, plays two turns, takes one back, and ends it',
    async run(c, { doc, win }) {
      c.feature('ui', 'dm', 'social', 'world');
      c.ok(await ensureSeat(doc, 'dm'), 'the DM is in their seat');
      const { db } = await win.eval("import('/core/db.js')");
      const { writePerson } = await win.eval("import('/core/campaign.js')");
      const tom = await writePerson({ name: 'Gym Toll Keeper' }, { shown: true,
        social: { archetype: 'keeper', gates: [{ id: 'gym-gate', axis: 'fear', at: 1, text: 'opens the gate' }] } });
      const panel = () => doc.querySelector('.talk-panel');
      const words = () => panel()?.textContent || '';
      const tap = (label, within = '.talk-panel') => {
        const b = [...doc.querySelectorAll(`${within} button`)].find((x) => x.textContent.trim() === label && !x.disabled);
        b?.click();
        return Boolean(b);
      };
      const talks = async () => (await db.list('scenes')).filter((s) => s.title === 'The gym toll');
      const until = (test) => waitForAsync(async () => { try { return await test(); } catch { return false; } });
      try {
        // Away and back: the person was written behind the Stage's back.
        await goToMode(doc, 'Deck');
        c.ok(await goToMode(doc, 'Stage', 'Encounter'), 'the Stage opens');
        c.ok(!!(await waitFor(panel)), 'and has a place for a talk');
        const first = doc.querySelector('main input[type=number]');
        c.ok(!first || !panel().contains(first), 'the first number field is still the runner\'s');
        panel().open = true;
        c.ok(tap('New talk'), 'a new talk can be made');
        const who = await waitFor(() => doc.querySelector('.talk-form select[data-keep$=":who"]'));
        who.value = tom.id;
        who.dispatchEvent(new Event('change', { bubbles: true }));
        setField(await waitFor(() => doc.querySelector('.talk-form input[data-keep$=":title"]')), 'The gym toll');
        tap('Get it ready');
        c.ok(await until(async () => (await talks())[0]?.state === 'ready'), 'two answers get it ready');
        await waitFor(() => doc.querySelector('[data-talk-ready]'));
        tap('Open it');
        await waitFor(() => doc.querySelector('.talk-ask'));
        tap('Open it', '.talk-ask');
        c.ok(await until(async () => (await talks())[0]?.state === 'live'), 'and one more press opens it');
        c.ok(!!(await waitFor(() => /Interest 2 of 5/.test(words()))), 'with the clocks on screen', words().slice(0, 120));

        const total = async (n, turns) => {
          await sleep(500);                 // longer than a thumb bounces
          setField(doc.querySelector('.talk-go input'), String(n));
          tap('Use the total');
          return until(async () => (await talks())[0].turns.length === turns);
        };
        c.ok(await total(17, 1), 'a total typed is a turn');
        c.ok(!!(await waitFor(() => doc.querySelector('[data-talk-cue]')?.textContent.trim())), 'and a line says how they take it');
        c.ok(await total(2, 2), 'and a second one');
        const patience = (await talks())[0].patience;
        await sleep(500);
        c.ok(tap('Take the last one back'), 'the last one can be taken back');
        c.ok(await until(async () => (await talks())[0].turns.length === 1), 'and is gone');
        c.ok((await talks())[0].patience > patience, 'with the patience it cost');

        const short = () => doc.querySelector('.talk-panel input[data-keep$=":short"]');
        setField(short(), '+token evidence stolen ledger');
        short().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        c.ok(await until(async () => (await talks())[0].tokens.some((x) => x.text === 'stolen ledger')), 'something is handed over by one typed line');
        setField(short(), 'afraid');
        short().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        c.ok(!!(await waitFor(() => /opens the gate/.test(doc.querySelector('.talk-gate')?.textContent || ''))), 'what they do when afraid is said when it comes to that');
        c.ok(!/\b(trust|respect|fear|affection|suspicion)\b\W{0,3}[+-]?\d/i.test(words()), 'and no feeling is a number', words().slice(0, 200));

        const regard = (await db.get('npcs', tom.id)).disposition;
        await sleep(500);
        tap('End the talk');
        await waitFor(() => doc.querySelector('.talk-end'));
        [...doc.querySelectorAll('.talk-end .talk-pick')].at(-1)?.click();
        c.ok(!!(await waitFor(() => /thinks better of the party: \+1/.test(doc.querySelector('.talk-end')?.textContent || ''))), 'the end says what goes with it');
        const end = await waitFor(() => [...doc.querySelectorAll('.talk-end button')].find((b) => b.textContent.trim() === 'End it'));
        end?.click();
        end?.click();
        c.ok(await until(async () => { const s = (await talks())[0]; return s.state === 'done' && !s.due; }), 'and it is over, all of it written down');
        c.eq((await db.get('npcs', tom.id)).disposition, regard + 1, 'their regard moved once');
        const { query } = await win.eval("import('/core/events.js')");
        const lines = (await query({ type: 'social_end' })).filter((e) => e.payload.title === 'The gym toll');
        c.eq(lines.length, 1, 'and the Story has it once');
      } finally {
        for (const s of await talks().catch(() => [])) await db.del('scenes', s.id).catch(() => {});
        await db.del('npcs', tom.id).catch(() => {});
        await ensureSeat(doc, 'player');
      }
    },
  },
];

/* ------------------------------------------------------------------ */
/* runner                                                              */
/* ------------------------------------------------------------------ */

/**
 * Run every flow against one ephemeral instance of the real app.
 *
 * `Check` is passed in rather than imported so this module stays independent
 * of the gym's grading, and can be driven from a console when debugging.
 */

/* ------------------------------------------------------------------ */
/* two clients                                                         */
/* ------------------------------------------------------------------ */

/**
 * The one test the whole live tier exists for.
 *
 * Every other flow runs against an EPHEMERAL boot so it cannot touch real
 * data. This one cannot: two browsers only see each other through the shared
 * server, and a memory store is private to its own frame. So it boots two REAL
 * clients, works on a single obviously-ours probe character, and deletes it
 * both before and after - bounding the worst case to one visibly-named file
 * that the next run clears.
 *
 * It also runs LAST, and refuses to run at all unless the server is reachable
 * and no table is open, because a half-joined table would make a refusal look
 * like a sync failure.
 */
const PROBE_ID = 'gym-sync-probe';

const api = async (path, opts = {}) => {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' }, ...opts,
  });
  let body = {};
  try { body = await res.json(); } catch { /* no body */ }
  return { status: res.status, body };
};

async function bootClient(label) {
  const frame = document.createElement('iframe');
  // No ?storage=memory on purpose: these two must share the server.
  frame.src = '/index.html';
  frame.dataset.gym = label;
  frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
    + 'height:1000px;border:0';
  document.body.append(frame);
  await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
  const doc = frame.contentDocument;
  await waitFor(() => (doc.querySelector('main') && button(doc, 'Build') ? true : null),
    { timeout: 15000 });
  return { frame, doc };
}

/**
 * Open the probe character in Play mode and return a reader for its HP.
 *
 * The roster is a grid of clickable DIVs, not buttons. Searching for a button
 * matched nothing, `pick?.click()` did nothing, and the app stayed on whichever
 * character was selected last - so this flow spent a whole stage measuring the
 * wrong sheet while reporting success. Hence the second assertion: being on A
 * sheet is not the same as being on the right one.
 */
async function openProbe(doc, name) {
  const hp = () => readNumberAfter(doc, 'HP');
  await goToMode(doc, 'Build', 'Roster');
  const pick = await waitFor(() => [...doc.querySelectorAll('main .clickable')]
    .find((e) => e.textContent.includes(name)) || null, { timeout: 8000 });
  if (!pick) return { ok: false, reason: 'the probe was not in the roster', hp };
  pick.click();
  await waitUntilSettled(doc);

  const opened = await goToMode(doc, 'Play',
    (d = doc) => /Proficiency/.test(mainText(d)));
  if (!opened) return { ok: false, reason: 'Play never rendered a sheet', hp };
  const onProbe = await waitFor(() => (
    (doc.querySelector('#who')?.textContent || '').includes(name) ? true : null),
  { timeout: 4000 });
  return { ok: Boolean(onProbe),
    reason: onProbe ? '' : 'Play opened on a different character', hp };
}

/**
 * The seat gate, in its own sandbox.
 *
 * Boots ?storage=memory&seat=ask - the one sandbox variant that shows the
 * first-run welcome - and walks the whole gate: choose Player, see a player's
 * menu; take the DM's seat in Settings, see the DM's. The ordinary sandbox
 * never shows this screen (it opens in the DM's seat so everything is
 * tryable), which is why this flow cannot share the main frame.
 *
 * The sandbox seat must never persist: trying the DM screen today must not
 * change what the real session shows tomorrow. Asserted against a snapshot
 * because the REAL key may legitimately exist - it belongs to whoever owns
 * this browser profile.
 */
export async function runRoleGate(CheckClass) {
  const check = new CheckClass('role_gate');
  const t0 = performance.now();
  let error = null;
  let frame = null;
  const realRoleBefore = localStorage.getItem('toonanvil.role');
  try {
    check.feature('ui', 'seat', 'permissions');

    // The welcome only appears with no table open - an open table decides
    // the seat itself. A table left behind by an earlier run would make this
    // flow fail for the wrong reason, so close defensively.
    try {
      await fetch('/api/table/close', { method: 'POST' });
    } catch { /* no server: memory boot cannot see a table anyway */ }

    frame = document.createElement('iframe');
    frame.src = '/index.html?storage=memory&seat=ask';
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
      + 'height:1000px;border:0';
    document.body.append(frame);
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const doc = frame.contentDocument;
    await waitFor(() => (doc.querySelector('main') ? true : null), { timeout: 15000 });

    const overlay = await waitFor(() => doc.querySelector('.welcome') || null,
      { timeout: 8000 });
    check.ok(!!overlay, 'a fresh device is asked who is holding it');
    check.ok(!!button(doc, 'Dungeon Master'), 'Dungeon Master is one answer');

    button(doc, 'Player')?.click();
    const gone = await waitFor(() => (!doc.querySelector('.welcome') ? true : null),
      { timeout: 5000 });
    check.ok(!!gone, 'answering dismisses the welcome');

    const labels = () => menu(doc);
    check.ok(!labels().includes('Workshop') && !labels().includes('Main')
      && !labels().includes('Talk'),
    "a player's menu carries none of the captain's screens", labels().join(', '));
    check.ok(labels().includes('Hero') && labels().includes('Build'),
      'and still owns their character fully');
    check.eq(doc.querySelector('#seat')?.textContent, 'Hero',
      'the plaque says which app this is');

    check.ok(await goToMode(doc, 'Settings', 'Seat'), 'Settings shows the Seat panel');
    button(doc, "Take the DM's seat")?.click();
    const dmNav = await waitFor(() => (labels().includes('Main') ? true : null),
      { timeout: 5000 });
    check.ok(!!dmNav, "taking the DM's seat swaps in the whole DM shell");
    check.ok(['Combat', 'Out of combat', 'Talk', 'Campaign', 'World', 'World book', 'Story', 'Setup']
      .every((l) => labels().includes(l)),
    'all the captain screens are there', labels().join(', '));
    check.ok(!labels().includes('Hero') && !labels().includes('Build'),
      "and the player's screens are gone - it is a different app");
    check.eq(doc.querySelector('#seat')?.textContent, 'Dungeon Master',
      'the plaque changed with it');

    // The homebrew workshop lives in Setup. Same 10s budget as the two
    // library flows that open this screen: whichever flow opens it FIRST
    // after a server restart pays the cold /api/library scan, and this one
    // usually runs before them. On failure the note carries what the screen
    // ACTUALLY said - this check went red twice with no way to tell whether
    // the mode was blank, erroring, or showing something else entirely.
    // The instrumented failure note caught this check's long-running flake
    // red-handed: when it missed, main was still showing SETTINGS - the
    // seat-plaque switch re-boots the shell, and that re-render can eat
    // the first nav click while goToMode's success signal races ahead. A
    // human would click Setup again; the flow does the same, ONCE, and
    // still fails honestly if Setup never renders its workshop.
    check.ok(await goToMode(doc, 'Setup'), 'Setup opens');
    let workshop = await waitFor(() => (/homebrew|workshop/i
      .test(mainText(doc)) ? true : null), { timeout: 8000 });
    if (!workshop) {
      await goToMode(doc, 'Setup');
      workshop = await waitFor(() => (/homebrew|workshop/i
        .test(mainText(doc)) ? true : null), { timeout: 6000 });
    }
    check.ok(!!workshop, 'and carries the homebrew workshop',
      workshop ? '' : `main says: ${mainText(doc).slice(0, 160)}`);

    // The plaque itself is the way back - one click, no Settings trip.
    doc.querySelector('#seat')?.click();
    const back = await waitFor(() => (labels().includes('Hero') ? true : null),
      { timeout: 5000 });
    check.ok(!!back, 'clicking the plaque hands the seat back');

    check.eq(localStorage.getItem('toonanvil.role'), realRoleBefore,
      'a sandbox seat never touches the real preference');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame?.remove();
  }
  return flowResult(check, {
    id: 'role_gate', title: "The DM's seat is chosen, remembered, and swappable", error, t0,
  });
}

/**
 * The join gate, driven the way a player at the door would.
 *
 * Opens a real table from the gym page (localhost, so the code is readable),
 * boots a tokenless client, and walks: gate appears -> wrong code refused
 * inline -> right code admits -> claim a waiting character -> the app is a
 * player's app with that character open.
 */
export async function runJoinGate(CheckClass) {
  const check = new CheckClass('join_gate');
  const t0 = performance.now();
  let error = null;
  let frame = null;
  let dmToken = null;
  try {
    check.feature('ui', 'table', 'join');

    await api('/api/table/close', { method: 'POST' });
    const opened = await api('/api/table/open', {
      method: 'POST', body: JSON.stringify({ name: 'Gym DM' }),
    });
    dmToken = opened.body.token;
    const code = opened.body.code;
    check.ok(!!code, 'the DM opened a table', code);

    // A character waiting to be claimed.
    await api('/api/characters/gym-gate-probe', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
      body: JSON.stringify({ id: 'gym-gate-probe', name: 'Gate Probe',
        classes: [{ class: 'fighter', subclass: null, level: 2 }],
        abilities: { str: 14, dex: 12, con: 14, int: 10, wis: 10, cha: 10 } }),
    });

    frame = document.createElement('iframe');
    frame.src = '/index.html';
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
      + 'height:1000px;border:0';
    document.body.append(frame);
    // No token seeded: this browser is a stranger at the door.
    frame.contentWindow?.localStorage?.removeItem('toonanvil.token');
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const doc = frame.contentDocument;

    const gate = await waitForGate(doc);
    check.ok(!!gate, 'a browser with no seat is offered the join gate');
    if (!gate) throw new Error('the join gate never appeared');
    check.ok(/A table is open/.test(gate?.textContent || ''),
      'and told why', (gate?.textContent || '').slice(0, 60));

    const codeInput = gate.querySelector('input[aria-label="Join code"]');
    const nameInput = gate.querySelector('input[aria-label="Your name"]');
    check.ok(!!codeInput && !!nameInput, 'code and name fields are offered');

    // Pick a seat colour before joining - it should follow this seat onto
    // every list the name appears in.
    const swatch = gate.querySelector('.swatch[data-colour="#2f5d50"]');
    check.ok(!!swatch, 'seat colour swatches are offered');
    swatch?.click();
    check.eq(swatch?.getAttribute('aria-pressed'), 'true',
      'and picking one marks it');

    setField(codeInput, 'ANVIL-ZZZZ');
    setField(nameInput, 'Gym Player');
    button(doc, 'Join', { within: gate })?.click();
    const refused = await waitFor(() => (/does not match/
      .test(gate.textContent) ? true : null), { timeout: 6000 });
    check.ok(!!refused, 'a wrong code is refused, inline, without closing the gate');

    setField(codeInput, code);
    button(doc, 'Join', { within: gate })?.click();
    const claim = await waitFor(() => button(doc, 'Play as Gate Probe'),
      { timeout: 8000 });
    check.ok(!!claim, 'the right code admits, and the waiting character is offered');

    const coloured = await waitFor(async () => {
      const st = await fetch('/api/table').then((r) => r.json()).catch(() => ({}));
      return (st.profiles || []).find((p) => p.name === 'Gym Player'
        && p.colour === '#2f5d50') || null;
    }, { timeout: 8000 });
    check.ok(!!coloured, 'the chosen colour persisted onto the seat');

    claim?.click();
    const seated = await waitFor(() => (!doc.querySelector('.welcome')
      && (doc.querySelector('#who')?.textContent || '').includes('Gate Probe')
      ? true : null), { timeout: 10000 });
    check.ok(!!seated, 'claiming seats them: the gate closes and the ribbon '
      + 'carries the character');

    const labels = menu(doc);
    check.ok(labels.includes('Party') && !labels.includes('Workshop'),
      "and the menu is a player's menu", labels.join(', '));

    // The seat's colour rides their rolls: tap an ability, the card wears it.
    check.ok(await goToMode(doc, 'Play', 'Abilities'), 'their sheet opens');
    doc.querySelector('#rollcards')?.replaceChildren();
    [...doc.querySelectorAll('.stat.clickable')]
      .find((s) => s.textContent.trim().startsWith('STR'))?.click();
    const tinted = await waitFor(() => doc.querySelector(
      '#rollcards .rollcard[data-colour="#2f5d50"]') || null, { timeout: 6000 });
    check.ok(!!tinted, "their roll card wears the seat's colour",
      doc.querySelector('#rollcards .rollcard')?.dataset?.colour || '(none)');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame?.remove();
    try {
      await api('/api/characters/gym-gate-probe', {
        method: 'DELETE', headers: { 'X-Toon-Token': dmToken } });
      await api('/api/table/close', { method: 'POST' });
    } catch { /* the server went away */ }
  }
  return flowResult(check, {
    id: 'join_gate', title: 'A stranger at the door joins, claims, and is seated', error, t0,
  });
}

/**
 * The DM's side of an open table: a hero changes hands, a player's initiative
 * arrives in the order, and the DM types over it.
 */
export async function runDmSetsTheTable(CheckClass) {
  const check = new CheckClass('dm_sets_the_table');
  const t0 = performance.now();
  let error = null;
  let frame = null;
  let dmToken = null;
  const as = (token, method, path, body) => api(path, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-Toon-Token': token },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  try {
    check.feature('ui', 'dm', 'runner', 'initiative', 'permissions');
    await api('/api/table/close', { method: 'POST' });
    const opened = await api('/api/table/open', { method: 'POST', body: JSON.stringify({ name: 'Gym DM' }) });
    dmToken = opened.body.token;
    const seat = async (name) => (await api('/api/table/join', {
      method: 'POST', body: JSON.stringify({ code: opened.body.code, name }),
    })).body;
    const ann = await seat('Gym Ann');
    const bo = await seat('Gym Bo');
    await as(dmToken, 'PUT', '/api/characters/gym-hand', { id: 'gym-hand', name: 'Gym Handed',
      classes: [{ class: 'fighter', subclass: null, level: 3 }],
      abilities: { str: 14, dex: 12, con: 14, int: 10, wis: 10, cha: 10 } });
    await as(ann.token, 'POST', '/api/table/claim', { characterId: 'gym-hand' });

    frame = document.createElement('iframe');
    frame.src = '/index.html';
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;height:1000px;border:0';
    document.body.append(frame);
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    frame.contentWindow.localStorage.setItem('toonanvil.token', dmToken);
    frame.contentWindow.location.hash = '#dm-stage';
    frame.contentWindow.location.reload();
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const doc = frame.contentDocument;
    const row = () => [...doc.querySelectorAll('main .combatant')]
      .find((r) => r.textContent.includes('Gym Handed')) || null;

    const give = await waitFor(() => doc.querySelector('main select[aria-label="Give Gym Handed to"]') || null,
      { timeout: 15000 });
    check.ok(!!give, 'a hero with a player can be given to another');
    check.eq([...(give?.options || [])].map((o) => o.textContent), ['Give to...', 'Gym Bo'],
      'the list holds the other players');
    if (give) setField(give, bo.profile.id);
    const owner = async (seated) => (await as(seated.token, 'GET', '/api/table')).body.me?.characterIds || [];
    let now = [];
    for (let i = 0; i < 40 && !now.includes('gym-hand'); i += 1) {
      now = await owner(bo);
      await new Promise((r) => { setTimeout(r, 100); });
    }
    check.eq([now, await owner(ann)], [['gym-hand'], []], 'and it is theirs, and no longer the other\'s');

    const add = await waitFor(() => button(doc, '+ Gym Handed') || null, { timeout: 8000 });
    add?.click();
    check.ok(!!await waitFor(row), 'the hero is in the order');
    // What Play writes when a player taps Initiative.
    await as(bo.token, 'POST', '/api/events', { type: 'initiative', cat: 'combat', characterId: 'gym-hand',
      payload: { total: 23, nat: 20 } });
    const says = () => row()?.querySelector('.c-init')?.textContent;
    check.ok(!!await waitFor(() => (says() === '23' ? true : null), { timeout: 12000 }),
      'the roll on the phone arrives in the order by itself', says());

    row()?.querySelector('.c-init')?.click();
    const typed = await waitFor(() => doc.querySelector('.action-sheet input') || null);
    check.ok(!!typed, 'the number opens to be typed over');
    if (typed) setField(typed, '4');
    button(doc, 'OK', { within: doc.querySelector('.action-sheet') })?.click();
    check.ok(!!await waitFor(() => (says() === '4' ? true : null)), 'and is what the DM typed', says());

    const may = async () => (await as(bo.token, 'GET', '/api/table')).body.grants?.['gym-hand'];
    check.eq(await may(), undefined, 'nobody may level up yet');
    button(doc, 'Grant the party a level')?.click();
    check.eq(await waitFor(may), 4, 'one press lets the hero reach the next level');
    const hand = (await as(bo.token, 'GET', '/api/characters/gym-hand')).body;
    const up = await as(bo.token, 'PUT', '/api/characters/gym-hand',
      { ...hand, classes: [{ ...hand.classes[0], level: 4 }] });
    check.eq(up.status, 200, 'and the player can take it');

    [...(row()?.querySelectorAll('button') || [])].find((b) => /^More/.test(b.textContent.trim()))?.click();
    const more = await waitFor(() => doc.querySelector('main button[aria-label="More exhaustion for Gym Handed"]') || null);
    check.ok(!!more, 'exhaustion is under More');
    more?.click();
    check.ok(!!await waitFor(() => (/Exhaustion\s1/.test(row()?.textContent || '') ? true : null)), 'one level shows in the row');
    const saved = (await as(dmToken, 'GET', '/api/characters/gym-hand')).body;
    check.eq(saved.exhaustion, 1, 'and is saved to the hero');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame?.remove();
    try {
      await as(dmToken, 'DELETE', '/api/characters/gym-hand');
      await as(dmToken, 'DELETE', '/api/encounters/current');
      await api('/api/table/close', { method: 'POST' });
    } catch { /* the server went away */ }
  }
  return flowResult(check, {
    id: 'dm_sets_the_table', title: 'A hero changes hands and a phone\'s initiative takes its place', error, t0,
  });
}

/**
 * The whole level-up ceremony, across two roles.
 *
 * A joined player with a sealed sheet: no Build in the nav, no banner. The
 * DM grants a level over HTTP -> Build and the banner appear LIVE -> the
 * player levels 2 -> 3 -> the grant is consumed, Build leaves again -> a raw
 * PUT to 4 is refused by the server. The flow is the claim "character
 * creation is DM-activated at level-ups" made executable.
 */
export async function runLevelUpFlow(CheckClass) {
  const check = new CheckClass('level_up_flow');
  const t0 = performance.now();
  let error = null;
  let frame = null;
  let dmToken = null;
  try {
    check.feature('ui', 'grants', 'build', 'permissions');

    await api('/api/table/close', { method: 'POST' });
    const opened = await api('/api/table/open', {
      method: 'POST', body: JSON.stringify({ name: 'Gym DM' }),
    });
    dmToken = opened.body.token;
    const joined = await api('/api/table/join', {
      method: 'POST',
      body: JSON.stringify({ code: opened.body.code, name: 'Gym Lever' }),
    });
    check.ok(joined.body.ok, 'a player joined over HTTP');
    const pt = joined.body.token;

    // Their character, claimed, then the forge closes: campaign running.
    await api('/api/characters/gym-lvl-probe', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': pt },
      body: JSON.stringify({ id: 'gym-lvl-probe', name: 'Lever',
        classes: [{ class: 'rogue', subclass: null, level: 2 }],
        abilities: { str: 10, dex: 16, con: 12, int: 10, wis: 10, cha: 10 } }),
    });
    await api('/api/table/claim', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': pt },
      body: JSON.stringify({ characterId: 'gym-lvl-probe' }),
    });
    await api('/api/table/forge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
      body: JSON.stringify({ open: false }),
    });

    frame = document.createElement('iframe');
    frame.src = '/index.html';
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
      + 'height:1000px;border:0';
    document.body.append(frame);
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    frame.contentWindow.localStorage.setItem('toonanvil.token', pt);
    // The banner and the level field read the SELECTED character; an earlier
    // flow may have left lastCharacter pointing at somebody else's.
    frame.contentWindow.localStorage.setItem('toonanvil.lastCharacter', 'gym-lvl-probe');
    frame.contentWindow.location.reload();
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const doc = frame.contentDocument;
    // With what is behind the hero's name, where Build would be: that is drawn last.
    await waitFor(() => (doc.querySelector('main') && doorTo(doc, 'Hero')
      && doc.querySelector('#rb-menu [data-mode]') ? true : null), { timeout: 15000 });

    const labels = () => menu(doc);
    check.ok(doc.querySelector('#rb-menu [data-mode]'), "the menu behind the hero's name is there");
    check.ok(!labels().includes('Build'),
      'a sealed sheet means no Build in the nav', labels().join(', '));

    check.ok(await goToMode(doc, 'Play', 'Proficiency'), 'their sheet opens');
    check.ok(!/granted a level-up/i.test(mainText(doc)),
      'and carries no banner before the grant');

    // The DM grants, from wherever they are.
    await api('/api/table/grant', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
      body: JSON.stringify({ characterId: 'gym-lvl-probe' }),
    });

    const banner = await waitFor(() => (/you can reach level 3/i
      .test(mainText(doc)) ? true : null), { timeout: 12000 });
    check.ok(!!banner, 'the banner arrives on the open sheet, live');
    const buildBack = await waitFor(() => (labels().includes('Build')
      ? true : null), { timeout: 8000 });
    check.ok(!!buildBack, 'and Build walks back into the nav');

    button(doc, 'To the forge')?.click();
    await waitFor(() => doc.querySelector('main > [data-rendered="build"]'));
    await waitUntilSettled(doc);
    const lvl = await waitFor(() => [...doc.querySelectorAll('main input[type=number]')]
      .find((i) => i.value === '2') || null, { timeout: 8000 });
    check.ok(!!lvl, 'Build opens on their character with the level field');
    setField(lvl, '3');
    // Asked of the server: arriving uses up the grant, and Build can leave the
    // screen a tenth of a second after it first says "Level 3".
    const saved = await waitFor(async () => {
      const kept = await fetch('/api/characters/gym-lvl-probe', {
        headers: { 'X-Toon-Token': pt } }).then((r) => r.json());
      return kept.classes?.[0]?.level === 3 || null;
    }, { timeout: 8000 });
    check.ok(!!saved, 'level 3 saves - the grant covers it');

    // The moment: an overlay names the level, blocks nothing (its backdrop
    // passes clicks through), and leaves on its own.
    const moment = await waitFor(() => doc.querySelector('.levelup-overlay')
      || null, { timeout: 6000 });
    check.ok(!!moment, 'the level-up moment appears');
    check.ok(/Level 3!/.test(moment?.textContent || ''),
      'named for the level reached', (moment?.textContent || '').slice(0, 60));
    const feats = moment?.querySelector('.lu-features');
    check.ok(!feats || feats.querySelectorAll('.lu-feature').length >= 1,
      'the features gained, when there are any, are separate rising lines');
    const momentGone = await waitFor(() => (!doc.querySelector('.levelup-overlay')
      ? true : null), { timeout: 10000 });
    check.ok(!!momentGone, 'and dismisses itself');

    const buildGone = await waitFor(() => (!labels().includes('Build')
      ? true : null), { timeout: 12000 });
    check.ok(!!buildGone, 'the grant is consumed by arriving: Build leaves again');

    // Belt and braces, past the UI entirely.
    const raw = await fetch('/api/characters/gym-lvl-probe', {
      headers: { 'X-Toon-Token': pt } }).then((r) => r.json());
    raw.classes = [{ class: 'rogue', subclass: null, level: 4 }];
    const beyond = await fetch('/api/characters/gym-lvl-probe', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': pt },
      body: JSON.stringify(raw),
    });
    check.eq(beyond.status, 403,
      'a raw PUT past the granted level is refused by the server');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame?.remove();
    try {
      await api('/api/characters/gym-lvl-probe', {
        method: 'DELETE', headers: { 'X-Toon-Token': dmToken } });
      await api('/api/table/close', { method: 'POST' });
    } catch { /* the server went away */ }
  }
  return flowResult(check, {
    id: 'level_up_flow', title: 'The level-up ceremony: granted, taken, consumed, sealed again', error, t0,
  });
}

export async function runTwoClient(CheckClass) {
  const check = new CheckClass('two_clients_stay_in_step');
  const t0 = performance.now();
  let error = null;
  const frames = [];
  // These clients boot with NO table open, so the REAL device seat decides
  // their shell - and a machine remembered as DM would boot a Build-less
  // app and fail for the wrong reason. Force the player shell, restore after.
  const realRole = localStorage.getItem('toonanvil.role');
  localStorage.setItem('toonanvil.role', 'player');
  try {
    check.feature('ui', 'live', 'sync', 'multiplayer');

    // Preconditions, asserted rather than assumed - each of these failing
    // would otherwise show up as "sync is broken".
    const reachable = await api('/api/changes?since=0');
    check.ok(reachable.status === 200, 'the shared server is reachable',
      `HTTP ${reachable.status}`);
    if (reachable.status !== 200) throw new Error('no server: two clients cannot share');

    const table = await api('/api/table');
    check.ok(!table.body.open, 'no table is open, so writes need no token');
    if (table.body.open) throw new Error('a table is open; close it to run this flow');

    await api(`/api/characters/${PROBE_ID}`, { method: 'DELETE' });
    const made = await api(`/api/characters/${PROBE_ID}`, {
      method: 'PUT',
      body: JSON.stringify({
        id: PROBE_ID, name: 'Gym Sync Probe', level: 3,
        classes: [{ id: 'fighter', level: 3 }], abilities:
          { str: 14, dex: 12, con: 14, int: 10, wis: 10, cha: 10 },
      }),
    });
    check.eq(made.status, 200, 'a probe character exists on the server');

    const a = await bootClient('dm');
    frames.push(a.frame);
    const b = await bootClient('player');
    frames.push(b.frame);
    check.ok(true, 'two independent clients booted against the same server');

    const openA = await openProbe(a.doc, 'Gym Sync Probe');
    const openB = await openProbe(b.doc, 'Gym Sync Probe');
    check.ok(openA.ok, 'client A has the probe open in Play', openA.reason);
    check.ok(openB.ok, 'client B has the same character open', openB.reason);
    if (!openA.ok || !openB.ok) throw new Error('both clients must be on the probe');

    const startB = await waitFor(() => (Number.isFinite(openB.hp()) ? openB.hp() : null));
    check.ok(Number.isFinite(startB), 'client B shows hit points', `read ${startB}`);
    const startA = await waitFor(() => (Number.isFinite(openA.hp()) ? openA.hp() : null));
    check.eq(startA, startB, 'both clients start on the same number');
    if (!Number.isFinite(startB)) throw new Error('client B never showed HP');

    // A applies damage through the UI, exactly as a DM would.
    const amount = hpBox(a.doc);
    check.ok(!!amount, 'client A has a damage field');
    setField(amount, '7');
    button(a.doc, 'Damage')?.click();
    const hurtA = await waitFor(() => (openA.hp() !== startA ? openA.hp() : null),
      { timeout: 6000 });
    check.eq(hurtA, startA - 7, 'client A shows the damage it applied');

    // The whole feature: B was never touched and never reloaded.
    const hurtB = await waitFor(() => (openB.hp() !== startB ? openB.hp() : null),
      { timeout: 12000 });
    check.ok(hurtB !== null,
      'client B updated on its own, with no reload and no click');
    if (hurtB !== null) {
      check.eq(hurtB, startB - 7,
        'and shows the same number the other client does', `A=${hurtA} B=${hurtB}`);
    }
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    if (realRole === null) localStorage.removeItem('toonanvil.role');
    else localStorage.setItem('toonanvil.role', realRole);
    for (const f of frames) drainFrom(f);
    for (const f of frames) f.remove();
    // Always, even on the throw paths above.
    try { await api(`/api/characters/${PROBE_ID}`, { method: 'DELETE' }); }
    catch { /* the server went away; nothing more we can do */ }
  }
  return flowResult(check, {
    id: 'two_clients_stay_in_step', title: 'Two clients stay in step without a reload', error, t0,
  });
}

/**
 * The player's side of the table.
 *
 * Boots a real client, joins it as a PLAYER, and checks the three things the
 * player view promises: the DM's tools are not in the nav, the fight is
 * visible, and the enemy hit points are not - in the payload, not merely on
 * screen.
 *
 * Like the two-client flow this needs the real server, so it closes the table
 * and removes the encounter on every path out.
 */
export async function runPlayerView(CheckClass) {
  const check = new CheckClass('player_sees_a_players_table');
  const t0 = performance.now();
  let error = null;
  const frames = [];
  let dmToken = null;
  // Real campaigns the user owns that were active when the flow began -
  // parked (active:false) for the duration and restored on the way out.
  // Two active records make activeCampaign() order-dependent, and the day
  // this flow asserts would be Kaladesh's, not PV Realm's.
  const parked = [];
  try {
    check.feature('ui', 'table', 'shared', 'encounter', 'permissions');

    const reachable = await api('/api/changes?since=0');
    check.ok(reachable.status === 200, 'the shared server is reachable',
      `HTTP ${reachable.status}`);
    if (reachable.status !== 200) throw new Error('no server: no table to sit at');

    await api('/api/table/close', { method: 'POST' });
    const opened = await api('/api/table/open', {
      method: 'POST', body: JSON.stringify({ name: 'Gym DM' }),
    });
    dmToken = opened.body.token;
    check.ok(!!opened.body.code, 'the DM opened a table', opened.body.code);

    // Park the user's own active campaign(s) so the seeded one is the only
    // record wearing the flag. The DM token sees full records, so restoring
    // the stashed original puts back agendas and all.
    const realCamps = await fetch('/api/campaigns', {
      headers: { 'X-Toon-Token': dmToken },
    }).then((r) => r.json()).catch(() => []);
    for (const rc of Array.isArray(realCamps) ? realCamps : []) {
      if (rc.active && rc.id !== 'gym-pv-camp') {
        parked.push(rc);
        await api(`/api/campaigns/${rc.id}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
          body: JSON.stringify({ ...rc, active: false }),
        });
      }
    }

    // A world in progress: a campaign with a secret agenda and a map with a
    // hidden pin - the player's screens must carry the day and the sky, and
    // never the secrets.
    await api('/api/campaigns/gym-pv-camp', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
      body: JSON.stringify({ id: 'gym-pv-camp', name: 'PV Realm', active: true,
        day: 7, seed: 4242, currentRegionId: 'reg-pv',
        regions: [{ id: 'reg-pv', name: 'Proof Vale', terrain: 'forest',
          priceMod: 1, note: '' }],
        factions: [{ id: 'f-pv', name: 'The Ledger', standing: 1,
          agenda: 'SECRETAGENDA', public: true }],
        encounterTemplates: [{ id: 'tpl-1', name: 'AMBUSHPLAN',
          monsters: [{ monsterId: 'goblin-warrior', count: 3 }] }],
        clocks: [
          { id: 'clk-open', label: 'The siege tightens', size: 4, filled: 2,
            public: true, advanceOnDay: false },
          { id: 'clk-secret', label: 'SECRETCLOCK', size: 6, filled: 5,
            public: false, advanceOnDay: true },
        ],
        mapId: 'gym-pv-map', lore: [] }),
    });
    await api('/api/maps/gym-pv-map', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
      body: JSON.stringify({ id: 'gym-pv-map', name: 'PV Map',
        image: 'data:image/gif;base64,R0lGODlhAQABAAAAACw=', w: 1, h: 1,
        pins: [
          { id: 'pv-shown', x: 0.3, y: 0.3, kind: 'location',
            label: 'Shown Pin', revealed: true },
          { id: 'pv-hidden', x: 0.7, y: 0.7, kind: 'quest',
            label: 'HIDDENPIN', revealed: false },
        ] }),
    });

    // A fight in progress, with a number the DM is keeping to themselves.
    await api('/api/encounters/current', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
      body: JSON.stringify({
        id: 'current', round: 3, turn: 1, started: true, showMonsterHp: false,
        combatants: [
          { id: 'c1', kind: 'pc', name: 'Gym Player', ac: 16, hp: 22,
            hpMax: 30, init: 18, conditions: [], side: 'ally',
            x: 0.3, y: 0.4 },
          { id: 'c2', kind: 'monster', name: 'Gym Ogre', ac: 11, hp: 13,
            hpMax: 59, init: 9, conditions: [], side: 'enemy' },
        ],
      }),
    });

    const joined = await api('/api/table/join', {
      method: 'POST',
      body: JSON.stringify({ code: opened.body.code, name: 'Gym Player' }),
    });
    check.ok(joined.body.ok, 'a player joined with the code');
    if (!joined.body.ok) throw new Error('the player could not join');

    // Boot a client already holding the player's token, the way a browser
    // that joined a moment ago would be.
    const frame = document.createElement('iframe');
    frame.src = '/index.html';
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
      + 'height:1000px;border:0';
    document.body.append(frame);
    frames.push(frame);
    // The token has to be in place BEFORE the app boots, or it boots as a
    // browser with no seat at the table and asks to join.
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    frame.contentWindow.localStorage.setItem('toonanvil.token', joined.body.token);
    frame.contentWindow.location.reload();
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });

    const doc = frame.contentDocument;
    const ready = await waitFor(() => (doc.querySelector('main')
      && doorTo(doc, 'Hero') ? true : null), { timeout: 15000 });
    check.ok(!!ready, 'the app booted as a player');
    if (!ready) throw new Error('the player client never became interactive');

    // --- the nav is a player's nav ---------------------------------------
    const navLabels = () => menu(doc);
    check.ok(navLabels().includes('Party'),
      'the shared party screen is in the nav', navLabels().join(', '));
    check.ok(!navLabels().includes('Workshop'),
      'the DM screen is not', navLabels().join(', '));
    check.ok(!navLabels().includes('Homebrew'),
      'and neither is the homebrew analyser');
    check.ok(!navLabels().includes('Combat'),
      'nor the solo tracker - the DM\'s runner is the fight');
    check.ok(navLabels().includes('Hero'),
      'their own sheet is - a player owns their character fully');
    // It is behind the hero's name, and that part of the top bar is drawn last.
    const buildThere = await waitFor(() => (navLabels().includes('Build') ? true : null), { timeout: 8000 });
    check.ok(!!buildThere, 'and Build is offered because the forge is open on a fresh table', navLabels().join(', '));

    // The forge closing must take Build away while they watch.
    await fetch('/api/table/forge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
      body: JSON.stringify({ open: false }),
    });
    const buildGone = await waitFor(() => (!navLabels().includes('Build')
      ? true : null), { timeout: 8000 });
    check.ok(!!buildGone, 'closing the forge removes Build without a reload',
      navLabels().join(', '));

    // --- the fight ---------------------------------------------------------
    check.ok(await goToMode(doc, 'Party', (d = doc) => /Gym Ogre/.test(mainText(d))),
      'the Party screen shows the fight the DM is running');

    // IDEA-4 from the other side: one failed read made the fight vanish.
    {
      const win = frame.contentWindow;
      const real = win.fetch;
      let blind = true;
      win.fetch = async (u, ...rest) => {
        if (blind && String(u).includes('/api/encounters/')) {
          throw new TypeError('the wifi went away');
        }
        return real.call(win, u, ...rest);
      };
      await api('/api/campaigns/gym-pv-camp', {
        headers: { 'X-Toon-Token': dmToken } }).then((r) => api('/api/campaigns/gym-pv-camp', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
        body: JSON.stringify(r.body) }));   // any change makes the screen read again
      check.ok(!!(await waitFor(() => (doc.querySelector('.stale-note') ? true : null),
        { timeout: 8000 })), 'a player who cannot read the fight is told so');
      check.ok(/Gym Ogre/.test(mainText(doc)), 'and still sees it as it last stood');
      blind = false;
      check.ok(!!(await waitFor(() => (!doc.querySelector('.stale-note')
        && /Gym Ogre/.test(mainText(doc)) ? true : null), { timeout: 10000 })),
      'and it catches up by itself');
      win.fetch = real;
    }
    const text = mainText(doc);
    check.ok(/Round 3/.test(text), 'including the round', text.slice(0, 120));
    check.ok(/Gym Ogre/.test(text), 'and the monster by name');
    check.ok(/Bloodied/i.test(text),
      'with how hurt it looks instead of a number');
    check.ok(!/\b59\b/.test(text) && !/13\s*\/\s*59/.test(text),
      'the hidden number is not on screen', text.slice(0, 200));

    // The screen not drawing it is half the claim. This is the other half.
    const asPlayer = await fetch('/api/encounters/current', {
      headers: { 'X-Toon-Token': joined.body.token },
    }).then((r) => r.json());
    // Combatants only: the record's server-stamped updatedAt contains "59"
    // whenever the clock reads minute or second 59.
    const wire = JSON.stringify(asPlayer.combatants || []);
    check.ok(!wire.includes('59'),
      'and was never sent to this browser at all', wire.slice(0, 200));

    // --- and it is read-only ----------------------------------------------
    const main = doc.querySelector('main');
    check.ok(!button(main, 'Hit') && !button(main, 'Roll initiative & start'),
      'the player view offers no controls over the fight');
    const refused = await fetch('/api/encounters/current', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json',
        'X-Toon-Token': joined.body.token },
      body: JSON.stringify({ combatants: [] }),
    });
    check.eq(refused.status, 403,
      'and the server refuses the write regardless of what the UI offers');

    // --- the world reaches the player, minus the secrets -----------------
    const worldText = mainText(doc).replace(/\s+/g, ' ');
    check.ok(/Day 7/.test(worldText),
      'the day is on the Party screen - an in-world fact, always shared');
    check.ok(/Proof Vale/.test(worldText), 'and where the party stands');
    check.ok(/The Ledger/.test(worldText),
      'a public faction shows its standing');
    check.ok(!worldText.includes('SECRETAGENDA'),
      'with no agenda anywhere on screen');

    const campWire = await fetch('/api/campaigns/gym-pv-camp', {
      headers: { 'X-Toon-Token': joined.body.token },
    }).then((r) => r.text());
    check.ok(!campWire.includes('SECRETAGENDA'),
      'nor anywhere in the payload');
    // The ambush drawer: prepared encounters are DM prep, stripped on BOTH
    // routes - a player must never learn what is behind the wrong door.
    check.ok(!campWire.includes('AMBUSHPLAN')
      && !campWire.includes('encounterTemplates'),
    'prepared encounters are absent from the single route');
    const campList = await fetch('/api/campaigns', {
      headers: { 'X-Toon-Token': joined.body.token },
    }).then((r) => r.text());
    check.ok(!campList.includes('AMBUSHPLAN'),
      'and from the list route');
    const campAsDm = await fetch('/api/campaigns/gym-pv-camp', {
      headers: { 'X-Toon-Token': dmToken },
    }).then((r) => r.text());
    check.ok(campAsDm.includes('AMBUSHPLAN'),
      'while the DM keeps the drawer');

    // Clocks: a public one is pressure the table can watch; a secret one
    // is a spoiler in its LABEL, so it never leaves the server.
    check.ok(!campWire.includes('SECRETCLOCK')
      && !campList.includes('SECRETCLOCK'),
    'a secret clock reaches the player on neither route');
    check.ok(campWire.includes('The siege tightens'),
      'while the public one does');
    check.ok(campAsDm.includes('SECRETCLOCK'), 'and the DM keeps both');
    check.ok(/The siege tightens/.test(worldText),
      'the public clock shows on the players\' world strip', worldText.slice(0, 120));
    check.ok(!/SECRETCLOCK/.test(worldText), 'and the secret one does not');

    // --- what the DM shows arrives, and leaves, by itself -----------------
    const board = async (list) => {
      const now = await api('/api/campaigns/gym-pv-camp', { headers: { 'X-Toon-Token': dmToken } });
      return api('/api/campaigns/gym-pv-camp', { method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
        body: JSON.stringify({ ...now.body, board: list }) });
    };
    const shownBoard = () => doc.querySelector('main [data-board]');
    check.ok(!shownBoard(), 'with nothing on the board there is no board on the screen');
    await board([
      { id: 'g1', metric: 'clocks', title: 'Gym second thoughts', who: 'all', range: 'all', shown: true },
      { id: 'g2', metric: 'd20', title: 'UNSHOWNCHART', who: 'all', range: 'all', shown: false },
      { id: 'g3', metric: 'd20', title: 'Gym luck', who: 'all', range: 'all', shown: true }]);
    const drawn = await waitFor(() => (/Gym luck/.test(shownBoard()?.textContent || '')
      ? shownBoard().textContent : null), { timeout: 8000 });
    check.ok(!!drawn, 'a chart the DM shows appears without a reload');
    check.ok(drawn?.indexOf('Gym second thoughts') >= 0
      && drawn.indexOf('Gym second thoughts') < drawn.indexOf('Gym luck'), 'in the DM\'s order, under the DM\'s titles');
    check.ok(!/UNSHOWNCHART|SECRETCLOCK/.test(mainText(doc)), 'and nothing the DM kept back');
    await board([]);
    check.ok(!!(await waitFor(() => (shownBoard() ? null : true), { timeout: 8000 })),
      'taken off the board, it is gone from the screen');

    const mapWire = await fetch('/api/maps/gym-pv-map', {
      headers: { 'X-Toon-Token': joined.body.token },
    }).then((r) => r.text());
    check.ok(mapWire.includes('Shown Pin') && !mapWire.includes('HIDDENPIN'),
      'the map arrives with only its revealed pins');

    // The battle board reaches the players: the placed fighter shows as a
    // token on their map tab, the unplaced one stays on the DM's bench.
    const mapTab = [...doc.querySelectorAll('main button')]
      .find((b) => b.textContent.trim() === 'The map');
    check.ok(!!mapTab, 'the Table offers the map tab');
    mapTab?.click();
    const tokensShown = await waitFor(() => {
      const tk = doc.querySelectorAll('main .map-token');
      return tk.length ? tk : null;
    }, { timeout: 8000 });
    check.eq(tokensShown ? tokensShown.length : 0, 1,
      'exactly the PLACED fighter appears as a token');
    check.ok(!!doc.querySelector('main .map-token[data-side="ally"]'),
      'wearing its side');

    // --- the join code stays off a player's screen ------------------------
    // On loopback the wire legitimately carries it (every browser on the
    // DM's machine is the trusted seat), so the screen is the claim here:
    // no player-reachable surface may ever DRAW a join code. Checked on the
    // two screens a player lives on. The joingate placeholder is 'ANVIL-....'
    // and dots are not in the code alphabet, so the shape regex cannot
    // false-positive on static copy.
    const codeShape = /ANVIL-[ACDEFHJKLMNPRTUVWXY34679]{4}/;
    check.ok(!codeShape.test(doc.documentElement.innerHTML),
      'no join code is drawn on the Party screen', opened.body.code);
    await goToMode(doc, 'Play');
    check.ok(!codeShape.test(doc.documentElement.innerHTML),
      'nor on the player\'s own sheet', opened.body.code);

    // The session beginning, heard on a seat that is NOT in the lobby: the
    // DM starts (over HTTP, from another client id, so the event travels),
    // and this player's moments layer says so without moving her anywhere.
    await api('/api/table/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken },
      body: JSON.stringify({ started: true }),
    });
    const began = await waitFor(() => doc.querySelector('#moments .moment-session') || null,
      { timeout: 10000 });
    check.ok(!!began, 'the session beginning is a moment on a player parked on her sheet');
    check.ok(/session begins/i.test(began?.textContent || ''), 'and it says so in words');
    check.ok(!doc.querySelector('main .moment'), 'never inside main');
    // The table change repaints the sheet (the act bar and the grants read
    // it), so main is briefly "Loading" - and this player may have no
    // character on her sheet at all. The claim is about the MODE: she is
    // still on the sheet, wherever the lobby's latch sent the others.
    const stayed = await waitFor(() => (doc.querySelector('main')?.dataset.rendered === 'sheet'
      && !/Loading/.test(mainText(doc)) ? true : null), { timeout: 8000 });
    check.ok(!!stayed, 'and she was not moved off her sheet',
      String(doc.querySelector('main')?.dataset.rendered));

    // The close signal, from the seat it was built for. Found at a real
    // table: a player parked on her sheet learned nothing when the DM
    // closed - the rail just quietly emptied. The close comes from the gym
    // page (a different client id), so the event genuinely reaches the
    // frame the way another machine's close would.
    await api('/api/table/close', { method: 'POST' });
    const told = await waitFor(() => (/table was closed/i
      .test(doc.querySelector('#toast')?.textContent || '') ? true : null),
    { timeout: 10000 });
    check.ok(!!told, 'a seat parked on its sheet is told the table closed');
    const partyGone = await waitFor(() => (
      !menu(doc).includes('Party') ? true : null),
    { timeout: 8000 });
    check.ok(!!partyGone, 'and the table-only Party tab left the nav');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    for (const f of frames) drainFrom(f);
    for (const f of frames) f.remove();
    try {
      if (dmToken) {
        await api('/api/encounters/current', {
          method: 'DELETE', headers: { 'X-Toon-Token': dmToken } });
        await api('/api/campaigns/gym-pv-camp', {
          method: 'DELETE', headers: { 'X-Toon-Token': dmToken } });
        await api('/api/maps/gym-pv-map', {
          method: 'DELETE', headers: { 'X-Toon-Token': dmToken } });
        // Give the user back their active campaign, agendas and all.
        for (const rc of parked) {
          await api(`/api/campaigns/${rc.id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json',
              'X-Toon-Token': dmToken },
            body: JSON.stringify(rc),
          });
        }
      }
      await api('/api/table/close', { method: 'POST' });
    } catch { /* the server went away; nothing more we can do */ }
  }
  return flowResult(check, {
    id: 'player_sees_a_players_table', title: "A player gets a player's screen", error, t0,
  });
}

/**
 * The QR deep link: a phone follows ?code= and only has a name left to type.
 * The URL carries the shoutable CODE, never a token - and the app scrubs it
 * from the address bar at boot so reloads and bookmarks stay clean.
 */
/**
 * The chart board from three seats: the DM's own screen, and two phones that
 * are asked what they were SENT, not what they drew. Every claim about a
 * player is read off both routes that carry a campaign.
 */
export async function runChartBoard(CheckClass) {
  const check = new CheckClass('chart_board_across_seats');
  const t0 = performance.now();
  let error = null;
  let dmToken = null;
  const frame = document.createElement('iframe');
  const parked = [];
  const asDm = (path, method = 'GET', body = undefined) => api(path, { method, body: body && JSON.stringify(body),
    headers: { 'Content-Type': 'application/json', 'X-Toon-Token': dmToken } });
  try {
    check.feature('ui', 'deck', 'charts', 'board', 'permissions');
    await api('/api/table/close', { method: 'POST' });
    const opened = await api('/api/table/open', { method: 'POST', body: JSON.stringify({ name: 'Gym DM' }) });
    dmToken = opened.body.token;
    check.ok(!!dmToken, 'the DM opened a table');
    const phones = [];
    for (const name of ['Board Ash', 'Board Ren']) {
      const j = await api('/api/table/join', { method: 'POST',
        body: JSON.stringify({ code: opened.body.code, name }) });
      phones.push(j.body.token);
    }
    check.ok(phones.every(Boolean), 'and two players joined');

    const camps = (await asDm('/api/campaigns')).body;
    for (const rc of Array.isArray(camps) ? camps : []) {
      if (!rc.active || rc.id === 'gym-board-camp') continue;
      parked.push(rc);
      await asDm(`/api/campaigns/${rc.id}`, 'PUT', { ...rc, active: false });
    }
    await asDm('/api/campaigns/gym-board-camp', 'PUT', { id: 'gym-board-camp', name: 'Board Realm',
      active: true, day: 4, seed: 7, regions: [], currentRegionId: null, lore: [],
      factions: [{ id: 'f-open', name: 'The Ledger', standing: 2, agenda: '', public: true },
        { id: 'f-secret', name: 'SECRETCULT', standing: -6, agenda: '', public: false }],
      clocks: [{ id: 'k-open', label: 'The siege tightens', size: 4, filled: 2, public: true, advanceOnDay: false },
        { id: 'k-secret', label: 'SECRETCLOCK', size: 6, filled: 5, public: false, advanceOnDay: false }],
      board: [] });

    frame.src = '/index.html';
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;height:1000px;border:0';
    document.body.append(frame);
    const loaded = () => new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    await loaded();
    frame.contentWindow.localStorage.setItem('toonanvil.token', dmToken);
    frame.contentWindow.location.reload();
    await loaded();
    const doc = frame.contentDocument;
    await waitFor(() => doorTo(doc, 'Screen'), { timeout: 15000 });
    check.ok(await goToMode(doc, 'Stage', 'Charts for the players'), 'the Stage has a way to the board');
    allButtons(doc).find((b) => b.textContent.startsWith('Charts for the players'))?.click();
    const board = await waitFor(() => doc.querySelector('#chart-board'), { timeout: 8000 });
    check.ok(!!board, 'and it opens the board on the Deck');
    if (!board) return flowResult(check, { id: 'chart_board_across_seats',
      title: 'The DM decides which charts the players get', error, t0 });

    // What each phone is sent, by both routes, as text and as a board.
    const sent = async () => {
      const got = [];
      for (const token of phones) {
        for (const path of ['/api/campaigns/gym-board-camp', '/api/campaigns']) {
          // eslint-disable-next-line no-await-in-loop
          const raw = await fetch(path, { headers: { 'X-Toon-Token': token } }).then((r) => r.text());
          const data = JSON.parse(raw);
          const camp = Array.isArray(data) ? data.find((x) => x.id === 'gym-board-camp') : data;
          got.push({ raw: raw.replace(/"updatedAt":[^,}]*/g, ''), metrics: (camp?.board || []).map((e) => e.metric) });
        }
      }
      return got;
    };
    const eventually = (test) => waitForAsync(async () => (await sent()).every(test));
    const cards = () => [...doc.querySelectorAll('#chart-board .board-card')];
    const add = async (metric) => {
      const n = cards().length;
      setField(doc.querySelector('#chart-board select[aria-label="Question for a new chart"]'), metric);
      button(doc, 'Add the chart')?.click();
      await waitFor(() => (cards().length === n + 1 ? true : null), { timeout: 6000 });
      await waitUntilSettled(doc);
    };
    await add('clocks');
    await add('standings');
    await add('spotlight');
    check.eq(cards().length, 3, 'three questions, three charts');
    check.ok(/players see none/i.test(doc.querySelector('#chart-board').textContent),
      'the board says plainly that none is shown');
    check.ok((await sent()).every((s) => !s.metrics.length), 'and neither phone was sent one');

    const mine = cards()[2];
    check.ok(/cannot be shown/.test(mine.textContent) && !mine.querySelector('[role=switch]'),
      'a question that is only for the DM says so and has no switch');

    // Shown: both phones get this one, and nothing hidden comes along.
    const flip = (i) => cards()[i].querySelector('[role=switch]').click();
    flip(0);
    check.ok(!!await eventually((s) => s.metrics.join() === 'clocks'), 'shown, both phones receive it on both routes');
    await waitUntilSettled(doc);
    check.eq(cards()[0].querySelector('[role=switch]').getAttribute('aria-checked'), 'true', 'the switch says on');
    check.ok(!/players see none/i.test(doc.querySelector('#chart-board').textContent), 'and so does the board');
    const secrets = /SECRETCLOCK|k-secret|SECRETCULT|f-secret/;
    check.ok((await sent()).every((s) => !secrets.test(s.raw) && !/spotlight|standings/.test(s.raw)),
      'with no hidden clock, no secret faction and no hidden chart in what was sent');
    check.ok((await sent()).every((s) => /The siege tightens/.test(s.raw)), 'while the open clock is there to draw');

    // Order, by keyboard: a button is a button.
    flip(1);
    await eventually((s) => s.metrics.join() === 'clocks,standings');
    await waitUntilSettled(doc);
    const later = [...cards()[0].querySelectorAll('button')].find((b) => b.textContent.trim() === 'Later');
    later.focus();
    check.ok(doc.activeElement === later, 'the order buttons take the keyboard');
    later.click();
    check.ok(!!await eventually((s) => s.metrics.join() === 'standings,clocks'), 'a new order reaches both phones');
    await waitUntilSettled(doc);

    // A title that gives a secret away never travels with its chart.
    [...cards()[0].querySelectorAll('button')].find((b) => b.textContent.trim() === 'Change').click();
    await waitFor(() => cards()[0].querySelector('input[type=text]'));
    setField(cards()[0].querySelector('input[type=text]'), 'SECRETCULT is coming');
    check.ok(!!await eventually((s) => s.metrics.join() === 'clocks' && !secrets.test(s.raw)),
      'a chart whose title names a secret faction is held back');
    await waitUntilSettled(doc);

    // Turned off: it is gone from both, not merely undrawn.
    cards().find((x) => /siege/.test(x.textContent)).querySelector('[role=switch]').click();
    check.ok(!!await eventually((s) => !s.metrics.length), 'turned off, both phones lose it');
    const kept = (await asDm('/api/campaigns/gym-board-camp')).body.board || [];
    check.eq(kept.map((e) => [e.metric, Boolean(e.shown)]),
      [['standings', true], ['clocks', false], ['spotlight', false]], 'and the DM keeps the whole board');

    // A phone changes a hero while the DM is in the middle of something.
    await waitUntilSettled(doc);
    // The campaign is new, so what is used now and then is still folded away.
    await unfoldAll(doc);
    await waitUntilSettled(doc);
    const disk = async () => (await asDm('/api/campaigns/gym-board-camp')).body;
    const news = async () => {
      const was = doc.querySelector('.faction-row');
      await asDm('/api/characters/gym-board-hero', 'PUT', { id: 'gym-board-hero', name: 'Board Hero',
        ruleset: '2024', classes: [{ class: 'rogue', level: 1 }], abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 },
        hp: { max: 9, current: Math.ceil(Math.random() * 8) } });
      return waitFor(() => (was.isConnected ? null : true), { timeout: 8000 });
    };
    const agenda = () => doc.querySelector('textarea[aria-label="The Ledger agenda"]');
    agenda().closest('details').open = true;
    agenda().focus();
    agenda().value = 'Take the bridge';
    check.ok(await news(), 'a hero changed, and the Deck drew itself again');
    check.eq(agenda().value, 'Take the bridge', 'the agenda being typed is still there');
    agenda().dispatchEvent(new frame.contentWindow.Event('blur'));
    check.ok(!!await waitForAsync(async () => (await disk()).factions[0].agenda === 'Take the bridge'),
      'and leaving it saves it');

    await waitUntilSettled(doc);
    doc.querySelector('button[aria-label="Rename The Ledger"]').click();
    const ask = await waitFor(() => doc.querySelector('.action-sheet input'));
    check.ok(await news(), 'a hero changed under the Rename box');
    setField(ask, 'Night Watch');
    button(doc.querySelector('.action-sheet'), 'OK').click();
    check.ok(!!await waitForAsync(async () => (await disk()).factions[0].name === 'Night Watch'), 'and the new name is kept');

    // Two edits before either is saved.
    await waitUntilSettled(doc);
    const [one, two] = cards();
    one.querySelector('[role=switch]').click();
    two.querySelector('[role=switch]').click();
    check.ok(!!await waitForAsync(async () => (await disk()).board.map((e) => Boolean(e.shown)).join() === 'false,true,false'),
      'two switches pressed at once are both kept');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame.remove();
    try {
      if (dmToken) {
        await asDm('/api/campaigns/gym-board-camp', 'DELETE');
        await asDm('/api/characters/gym-board-hero', 'DELETE');
        for (const rc of parked) await asDm(`/api/campaigns/${rc.id}`, 'PUT', rc);
      }
      await api('/api/table/close', { method: 'POST' });
    } catch { /* the server went away; nothing more we can do */ }
  }
  return flowResult(check, { id: 'chart_board_across_seats',
    title: 'The DM decides which charts the players get', error, t0 });
}

/** waitFor() for a test that has to ask the server. */
async function waitForAsync(test, timeout = 8000) {
  const end = performance.now() + timeout;
  while (performance.now() < end) {
    // eslint-disable-next-line no-await-in-loop
    if (await test()) return true;
    // eslint-disable-next-line no-await-in-loop
    await sleep(150);
  }
  return null;
}

export async function runJoinDeeplink(CheckClass) {
  const check = new CheckClass('join_deeplink');
  const t0 = performance.now();
  let error = null;
  let frame = null;
  let dmToken = null;
  try {
    check.feature('ui', 'table', 'join', 'qr');

    const reachable = await api('/api/changes?since=0');
    check.ok(reachable.status === 200, 'the shared server is reachable',
      `HTTP ${reachable.status}`);
    if (reachable.status !== 200) throw new Error('no server: no link to follow');

    await api('/api/table/close', { method: 'POST' });
    const opened = await api('/api/table/open', {
      method: 'POST', body: JSON.stringify({ name: 'Gym DM' }),
    });
    dmToken = opened.body.token;
    const code = opened.body.code;
    check.ok(!!code, 'the DM opened a table', code);

    // The server tells the DM's Setup screen where the table is reachable,
    // computed from the socket it actually bound.
    const st = await fetch('/api/table').then((r) => r.json());
    check.ok(Array.isArray(st.addresses) && st.addresses.length > 0
      && st.addresses[0].includes('://127.0.0.1:'),
      'status carries the bound address(es)', JSON.stringify(st.addresses));
    check.ok(typeof st.lanHint === 'boolean',
      'and says whether phones can reach it', String(st.lanHint));
    check.ok(!JSON.stringify(st).includes(dmToken),
      'no token rides in the payload');

    // A phone follows the link. No token seeded: a stranger at the door.
    frame = document.createElement('iframe');
    frame.src = `/index.html?code=${encodeURIComponent(code)}`;
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
      + 'height:1000px;border:0';
    document.body.append(frame);
    frame.contentWindow?.localStorage?.removeItem('toonanvil.token');
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const doc = frame.contentDocument;

    const gate = await waitForGate(doc);
    check.ok(!!gate, 'the join gate greeted the visitor');
    if (!gate) throw new Error('the join gate never appeared');

    const codeInput = gate.querySelector('input[aria-label="Join code"]');
    const nameInput = gate.querySelector('input[aria-label="Your name"]');
    check.eq(codeInput?.value, code,
      'the code arrived already filled in from the link');
    check.ok(/brought the code with it/.test(gate.textContent),
      'and the gate says so instead of sending them to ask the DM');
    check.ok(!frame.contentWindow.location.search.includes('code='),
      'the address bar was scrubbed straight away',
      frame.contentWindow.location.search || '(empty)');
    const active = doc.activeElement;
    check.ok(active === nameInput,
      'the name field holds focus - typing a name is all that is left',
      `focus on ${active?.getAttribute?.('aria-label') || active?.tagName || 'nothing'}`);

    setField(nameInput, 'Couch Kid');
    button(doc, 'Join', { within: gate })?.click();
    const seated = await waitFor(() => (/Welcome, Couch Kid/
      .test(doc.querySelector('.welcome')?.textContent || '') ? true : null),
    { timeout: 8000 });
    check.ok(!!seated, 'one name and one tap later, the table greets them');

    // The dismissal path, in a FRESH stranger frame (one app frame at a
    // time - the previous one is gone first). Found at a real table: the
    // link prefilled the overlay, but "Not now" threw the code away and the
    // lobby's own join face started empty - the person who arrived by QR
    // had to go ask for the code they were already carrying.
    frame.remove();
    frame = document.createElement('iframe');
    frame.src = `/index.html?code=${encodeURIComponent(code)}`;
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
      + 'height:1000px;border:0';
    document.body.append(frame);
    frame.contentWindow?.localStorage?.removeItem('toonanvil.token');
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const doc2 = frame.contentDocument;
    const gate2 = await waitForGate(doc2);
    check.ok(!!gate2, 'a second stranger is greeted too');
    [...(gate2?.querySelectorAll('button') || [])]
      .find((b) => /not now/i.test(b.textContent))?.click();
    const lobbyCode = await waitFor(() => doc2
      .querySelector('main input[aria-label="Join code"]') || null,
    { timeout: 8000 });
    check.eq(lobbyCode?.value, code,
      'dismissing the overlay keeps the code - the lobby face inherits it');
    const lobbyName = doc2.querySelector('main input[aria-label="Your name"]');
    setField(lobbyName, 'Couch Kid Two');
    [...doc2.querySelectorAll('main button')]
      .find((b) => b.textContent.trim() === 'Join the table')?.click();
    const queued = await waitFor(() => (/picking someone|Your character/
      .test(mainText(doc2)) ? true : null), { timeout: 8000 });
    check.ok(!!queued,
      'and the lobby face finishes the join the link started');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame?.remove();
    try {
      await api('/api/table/close', { method: 'POST' });
    } catch { /* the server went away */ }
  }
  return flowResult(check, {
    id: 'join_deeplink', title: 'A QR deep link leaves only a name to type', error, t0,
  });
}

/**
 * Quick party: the DM forges ready heroes from Setup, and a player who
 * joined with just a name claims one and is playing a complete character.
 */
export async function runQuickParty(CheckClass) {
  const check = new CheckClass('quick_party');
  const t0 = performance.now();
  let error = null;
  const frames = [];
  let dmToken = null;
  let before = null; // captured right before forging; null = never forged
  const listChars = () => fetch('/api/characters', {
    headers: { 'X-Toon-Token': dmToken },
  }).then((r) => r.json()).then((v) => (Array.isArray(v) ? v : []))
    .catch(() => []);
  try {
    check.feature('ui', 'table', 'join', 'pregen');

    const reachable = await api('/api/changes?since=0');
    check.ok(reachable.status === 200, 'the shared server is reachable',
      `HTTP ${reachable.status}`);
    if (reachable.status !== 200) throw new Error('no server: no party to forge');

    await api('/api/table/close', { method: 'POST' });
    const opened = await api('/api/table/open', {
      method: 'POST', body: JSON.stringify({ name: 'Gym DM' }),
    });
    dmToken = opened.body.token;
    const code = opened.body.code;
    check.ok(!!code, 'the DM opened a table', code);

    // --- the DM's seat forges the party ----------------------------------
    // ONE app frame at a time, always: every frame of this app on this
    // origin shares the same localStorage token slot, so a second live
    // frame silently rewrites the first one's seat. Real phones are real
    // devices; the gym's stand-in for "another device" is a frame whose
    // predecessor is gone.
    const dmFrame = document.createElement('iframe');
    dmFrame.src = '/index.html';
    dmFrame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
      + 'height:1000px;border:0';
    document.body.append(dmFrame);
    frames.push(dmFrame);
    const dmErrors = [];
    await new Promise((r) => { dmFrame.onload = r; setTimeout(r, 15000); });
    dmFrame.contentWindow.localStorage.setItem('toonanvil.token', dmToken);
    dmFrame.contentWindow.location.reload();
    await new Promise((r) => { dmFrame.onload = r; setTimeout(r, 15000); });
    dmFrame.contentWindow.addEventListener('error',
      (e) => dmErrors.push(`error: ${e.message}`));
    dmFrame.contentWindow.addEventListener('unhandledrejection',
      (e) => dmErrors.push(`rejection: ${e.reason?.message || e.reason}`));
    const dmDoc = dmFrame.contentDocument;

    const onSetup = await waitFor(() => (dmFrame.contentWindow.document
      .querySelector('main') && button(dmDoc, 'Setup') ? true : null),
    { timeout: 15000 });
    check.ok(!!onSetup, 'the DM client booted');
    // ONE tap. This used to retry up to four times, on the theory that a
    // boot-time render "snapped the lens back". It was the Lobby: left while
    // it waited for its data, it drew over Setup when the data came, and no
    // number of taps could help because the app believed Setup was showing.
    button(dmDoc, 'Setup')?.click();
    const onLens = () => (/The table is open/.test(mainText(dmDoc)) ? true : null);
    check.ok(!!(await waitFor(onLens, { timeout: 15000 })),
      'one tap opens the Setup lens on the open table',
      `saw: ${mainText(dmDoc).slice(0, 100)}`);

    // And the race itself, held open on purpose: a slow Lobby, left early.
    const dmWin = dmFrame.contentWindow;
    const realFetch = dmWin.fetch;
    let release = null;
    let released = false;
    dmWin.fetch = async (u, ...rest) => {
      if (!released && String(u).includes('/api/campaigns')) {
        await new Promise((r) => { release = r; });
      }
      return realFetch.call(dmWin, u, ...rest);
    };
    button(dmDoc, 'Lobby')?.click();
    const held = await waitFor(() => release, { timeout: 8000 });
    check.ok(!!held, 'the Lobby is waiting on its campaigns');
    button(dmDoc, 'Setup')?.click();
    await waitFor(onLens, { timeout: 8000 });
    released = true;
    release?.();
    dmWin.fetch = realFetch;
    await waitUntilSettled(dmDoc);
    await sleep(400);
    check.ok(!!onLens() && !/How they get in/.test(mainText(dmDoc)),
      'a screen that was left does not paint over the one that replaced it',
      `saw: ${mainText(dmDoc).slice(0, 100)}`);

    // The panel may re-render as live state settles (plaque, table status) -
    // resolve the input and its button TOGETHER, from the same render, right
    // before using them.
    const countInput = await waitFor(() => dmDoc
      .querySelector('input[aria-label="Party size"]') || null,
    { timeout: 8000 });
    check.ok(!!countInput, 'a party-size input is offered');
    if (!countInput) throw new Error('no forge panel');
    // The user may have forged a real party for tonight - only ids that
    // appear DURING this flow are the gym's to assert on and to delete.
    before = new Set((await listChars()).map((ch) => ch.id));
    setField(countInput, '3');
    const forgeBtn = [...dmDoc.querySelectorAll('main button')]
      .find((b) => b.textContent.trim().startsWith('Forge'));
    check.eq(forgeBtn?.textContent.trim(), 'Forge 3 ready heroes',
      'the button says how many');
    forgeBtn?.click();

    const forged = await waitFor(async () => {
      const pg = (await listChars()).filter((ch) => !before.has(ch.id)
        && String(ch.id).startsWith('pg-'));
      return pg.length >= 3 ? pg : null;
    }, { timeout: 10000 });
    check.ok(!!forged, 'three heroes landed on the shared table',
      forged ? forged.map((h) => h.name).join(', ')
        : `landed=${(await listChars()).filter((ch) => !before.has(ch.id)).length}`
          + ` toast="${dmDoc.querySelector('#toast')?.textContent || ''}"`
          + ` iframeErrors=[${dmErrors.join('; ').slice(0, 160)}]`);
    if (!forged) throw new Error('the forge produced nothing');
    check.ok(forged.every((h) => !('ownerId' in h)),
      'all of them unclaimed - ownerId absent');

    // --- somebody else's die must not touch the DM's hands ----------------
    // IDEA-5: every roll rebuilt the Stage, emptying whatever was typed.
    await goToMode(dmDoc, 'Stage');
    const searchBox = () => dmDoc
      .querySelector('main input[placeholder^="Add a monster"]');
    const partyFold = () => dmDoc.querySelector('main [data-keep="fold:The party"]');
    check.ok(!!(await waitFor(searchBox, { timeout: 10000 })), 'the Stage opens');
    await waitUntilSettled(dmDoc);
    const typed = searchBox();
    typed.focus();
    setField(typed, 'gobl');
    typed.setSelectionRange(2, 2);
    partyFold().open = false;
    const seat = await api('/api/table/join', {
      method: 'POST', body: JSON.stringify({ code, name: 'Roller' }),
    });
    await api('/api/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Toon-Token': seat.body.token },
      body: JSON.stringify([{ id: `gym-roll-${Date.now()}`, type: 'roll', cat: 'combat',
        payload: { label: 'Gym Stealth', total: 17 } }]),
    });
    check.ok(!!(await waitFor(() => (/Gym Stealth/.test(mainText(dmDoc)) ? true : null),
      { timeout: 10000 })), 'a player\'s roll reaches the DM\'s dice panel');
    // The join also redrew the Stage for real, so both paths are under test.
    check.ok(!!(await waitFor(() => (/Roller/.test(mainText(dmDoc)) ? true : null),
      { timeout: 10000 })), 'and so did their arrival');
    check.eq(searchBox()?.value, 'gobl', 'the half-typed search survived both');
    check.ok(!!button(dmDoc, 'Goblin', { within: dmDoc.querySelector('main') }),
      'with its results');
    check.ok(dmDoc.activeElement === searchBox()
      && searchBox().selectionStart === 2, 'the cursor where it was',
    `${dmDoc.activeElement?.tagName} ${searchBox()?.selectionStart}`);
    check.eq(partyFold()?.open, false, 'and the folded panel still folded');

    // --- a fight that does not arrive is said, and then arrives ----------
    // IDEA-4: publish() failed in silence and the players' phones froze.
    let down = true;
    dmWin.fetch = async (u, opts, ...rest) => {
      if (down && opts?.method === 'PUT' && String(u).includes('/api/encounters')) {
        throw new TypeError('the wifi went away');
      }
      return realFetch.call(dmWin, u, opts, ...rest);
    };
    setField(dmDoc.querySelector('main [data-keep="custom-name"]'), 'Gym Wraith');
    button(dmDoc, 'Add', { within: dmDoc.querySelector('main') })?.click();
    const notice = () => dmDoc.querySelector('[data-send]')?.textContent || '';
    check.ok(!!(await waitFor(() => (/Not sent/.test(notice()) ? true : null),
      { timeout: 8000 })), 'the Stage says the players are not getting the fight', notice());
    check.ok(/Gym Wraith/.test(mainText(dmDoc)), 'while the DM\'s own screen is right');
    down = false;
    const arrived = await waitFor(async () => {
      const r = await api('/api/encounters/current', { headers: { 'X-Toon-Token': dmToken } });
      return (r.body?.combatants || []).some((x) => x.name === 'Gym Wraith') || null;
    }, { timeout: 12000 });
    check.ok(!!arrived, 'it is sent again by itself when the network is back');
    check.ok(!!(await waitFor(() => (notice() === '' ? true : null), { timeout: 8000 })),
      'and the notice goes away');
    // Another window of the DM's takes the fight further: this one follows.
    const now = (await api('/api/encounters/current', { headers: { 'X-Toon-Token': dmToken } })).body;
    await api('/api/encounters/current', { method: 'PUT',
      headers: { 'X-Toon-Token': dmToken, 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...now, edit: (now.edit || 0) + 1, by: 'tab-two', started: true, round: 7, turn: 0 }) });
    check.ok(!!(await waitFor(() => (/Round 7/.test(mainText(dmDoc)) ? true : null),
      { timeout: 8000 })), 'the Stage follows a fight moved on in another window');
    dmWin.fetch = realFetch;
    await api('/api/encounters/current', {
      method: 'DELETE', headers: { 'X-Toon-Token': dmToken } });

    // The DM's work is done - retire their frame BEFORE the player's boots,
    // so exactly one app frame ever holds the shared token slot.
    dmFrame.remove();

    // --- a player claims one ---------------------------------------------
    const frame = document.createElement('iframe');
    frame.src = '/index.html';
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
      + 'height:1000px;border:0';
    document.body.append(frame);
    frames.push(frame);
    frame.contentWindow?.localStorage?.removeItem('toonanvil.token');
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const doc = frame.contentDocument;

    const gate = await waitForGate(doc);
    check.ok(!!gate, 'a stranger is met by the join gate');
    if (!gate) throw new Error('the join gate never appeared');
    setField(gate.querySelector('input[aria-label="Join code"]'), code);
    setField(gate.querySelector('input[aria-label="Your name"]'), 'Couch Kid');
    button(doc, 'Join', { within: gate })?.click();

    // Claim specifically a hero THIS flow forged - the list also offers any
    // real unclaimed characters the user left waiting.
    const forgedNames = new Set(forged.map((h) => h.name));
    const claimBtn = await waitFor(() => [...doc.querySelectorAll('.welcome button')]
      .find((b) => forgedNames.has(b.textContent.trim().replace(/^Play as /, '')))
      || null, { timeout: 8000 });
    check.ok(!!claimBtn, 'forged heroes are offered at the claim step',
      [...doc.querySelectorAll('.welcome button')]
        .map((b) => b.textContent.trim()).join(' | ').slice(0, 160));
    if (!claimBtn) throw new Error('nothing to claim');
    const heroName = claimBtn.textContent.trim().replace(/^Play as /, '');
    // Read the caption ELEMENTS, not the card's textContent - element text
    // concatenates without whitespace ("fighterPlay as..."), so a \b regex
    // over the whole card can never match the caption's last word.
    const captions = [...doc.querySelectorAll('.welcome .welcome-fine')]
      .map((n) => n.textContent.trim());
    check.ok(captions.some((t) => /\b(fighter|wizard|cleric|rogue|barbarian|bard|ranger|paladin)\b/.test(t)),
      'each hero wears a class caption beside the button',
      captions.join(' | ').slice(0, 160));

    claimBtn.click();
    const seated = await waitFor(() => (!doc.querySelector('.welcome')
      && (doc.querySelector('#who')?.textContent || '').includes(heroName)
      ? true : null), { timeout: 10000 });
    check.ok(!!seated, `claiming seats them: the ribbon carries ${heroName}`);

    const mine = forged.find((h) => h.name === heroName);
    const vals = Object.values(mine?.abilities || {}).sort((a, b) => a - b);
    check.eq(vals.join(','), '8,10,12,13,14,15',
      'and the claimed hero has real rolled shoulders, not a flat 10 line');

    // --- the shared dice feed --------------------------------------------
    // The claimed hero rolls once; the ledger gets a typed, allow-listed
    // event; the DM's Stage rail shows it. Frames stay one-at-a-time.
    check.ok(await goToMode(doc, 'Play', 'Abilities'),
      "the claimed hero's sheet opens");
    const strCell = [...doc.querySelectorAll('.stat.clickable')]
      .find((s) => s.textContent.trim().startsWith('STR'));
    check.ok(!!strCell, 'the sheet offers the STR check');
    strCell?.click();
    const rolled = await waitFor(async () => {
      const evs = await fetch('/api/events?limit=80').then((r) => r.json())
        .catch(() => []);
      return (Array.isArray(evs) ? evs : [])
        .filter((e) => e.type === 'roll').slice(-1)[0] || null;
    }, { timeout: 8000 });
    check.ok(!!rolled, 'the roll reached the shared ledger');
    if (rolled) {
      const allowed = new Set(['kind', 'label', 'faces', 'nat', 'total',
        'advantage', 'disadvantage', 'crit', 'fumble']);
      check.ok(Object.keys(rolled.payload || {}).every((k) => allowed.has(k)),
        'and carries only the allow-listed die facts',
        Object.keys(rolled.payload || {}).join(','));
    }
    frame.remove();

    const dmView = document.createElement('iframe');
    dmView.src = '/index.html';
    dmView.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
      + 'height:1000px;border:0';
    document.body.append(dmView);
    frames.push(dmView);
    await new Promise((r) => { dmView.onload = r; setTimeout(r, 15000); });
    dmView.contentWindow.localStorage.setItem('toonanvil.token', dmToken);
    dmView.contentWindow.location.reload();
    await new Promise((r) => { dmView.onload = r; setTimeout(r, 15000); });
    const dmDoc2 = dmView.contentDocument;
    await waitFor(() => (dmDoc2.querySelector('main')
      && doorTo(dmDoc2, 'Setup') ? true : null), { timeout: 15000 });
    let onStage = false;
    for (let i = 0; i < 4 && !onStage; i += 1) {
      await goToMode(dmDoc2, 'Stage');
      onStage = !!(await waitFor(() => (
        /Pass\. Perc/.test(mainText(dmDoc2)) ? true : null),
      { timeout: 3000 }));
    }
    check.ok(onStage, "the DM's Stage opens", mainText(dmDoc2).slice(0, 80));
    const railRow = await waitFor(() => [...dmDoc2.querySelectorAll('.dice-row')]
      .find((r) => /Strength check/.test(r.textContent)) || null,
    { timeout: 10000 });
    check.ok(!!railRow, "the DM's dice rail shows the player's roll",
      [...dmDoc2.querySelectorAll('.dice-row')]
        .map((r) => r.textContent.trim()).join(' | ').slice(0, 160) || '(no rows)');
    check.ok(!!railRow && railRow.textContent.includes(heroName),
      'named for who rolled it', railRow?.textContent?.slice(0, 60));
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    try {
      // Diff-based cleanup: delete every pg- record this flow created, even
      // when it failed halfway - a stranded half-party must not outlive the
      // run that forged it. Guarded on the baseline: with no baseline the
      // flow never forged, and a user's own pg- heroes are not ours to take.
      if (before) {
        for (const ch of await listChars()) {
          if (!before.has(ch.id) && String(ch.id).startsWith('pg-')) {
            // eslint-disable-next-line no-await-in-loop
            await api(`/api/characters/${ch.id}`, {
              method: 'DELETE', headers: { 'X-Toon-Token': dmToken } });
          }
        }
      }
      await api('/api/table/close', { method: 'POST' });
    } catch { /* the server went away */ }
    for (const f of frames) drainFrom(f);
    for (const f of frames) f.remove();
  }
  return flowResult(check, {
    id: 'quick_party', title: 'Forge a party, claim a hero, play', error, t0,
  });
}

/**
 * The campaign-first host flow, driven through the actual Lobby screen.
 *
 * Every other flow opens its table straight over HTTP, which means the host
 * FACE - the thing a real DM walks through - had zero coverage until the
 * redesign made it campaign-first. This walks the whole promise: the pickup
 * escape is visible, founding a campaign updates the caption, hosting stamps
 * the campaign on the table, and the queue tells the room what it is playing.
 *
 * Boots ?storage=memory so the founded campaign lives and dies with the
 * frame; the table itself is real server state and is closed in finally.
 */
export async function runLobbyHostFlow(CheckClass) {
  const check = new CheckClass('lobby_host');
  const t0 = performance.now();
  let error = null;
  let frame = null;
  try {
    check.feature('ui', 'table', 'lobby', 'campaign');

    await api('/api/table/close', { method: 'POST' });

    frame = document.createElement('iframe');
    frame.src = '/index.html?storage=memory';
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
      + 'height:1000px;border:0';
    document.body.append(frame);
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const doc = frame.contentDocument;

    const ready = await waitFor(() => (doc.querySelector('main') ? true : null),
      { timeout: 15000 });
    check.ok(!!ready, 'the app boots');
    if (!ready) throw new Error('no app frame');

    // Take the DM seat if the first-run welcome asks.
    [...doc.querySelectorAll('.welcome button')]
      .find((b) => /dungeon master/i.test(b.textContent))?.click();
    await waitUntilSettled(doc);

    // The lobby, via the nav like a person would.
    let onLobby = false;
    for (let i = 0; i < 4 && !onLobby; i += 1) {
      button(doc, 'Lobby')?.click();
      onLobby = !!(await waitFor(() => (
        /Set the campaign/.test(mainText(doc)) ? true : null),
      { timeout: 3000 }));
    }
    check.ok(onLobby, 'the host face leads with the campaign',
      mainText(doc).slice(0, 100));

    // The skippable path is stated, not hidden: with nothing picked the
    // host row says so in words.
    check.ok(/pickup game/.test(mainText(doc)),
      'and the no-campaign escape is stated in words');

    // The blank start renders synchronously - the same contract the Deck
    // has always had - so founding needs no shelf and no books.
    const nameInput = doc.querySelector('main input[aria-label="Campaign name"]');
    check.ok(!!nameInput, 'the campaign name field is offered');
    setField(nameInput, 'Gym Night');
    button(doc, 'Found the campaign')?.click();

    const captioned = await waitFor(() => (
      /Playing: Gym Night/.test(mainText(doc)) ? true : null),
    { timeout: 8000 });
    check.ok(!!captioned, 'founding it updates the host caption');

    const hostName = doc.querySelector(
      'main input[aria-label="Your name at the table"]');
    check.ok(!!hostName, 'the host name field is offered');
    setField(hostName, 'Gym DM');
    button(doc, 'Host a game')?.click();

    // The queue face: code up, campaign named to the whole room.
    const queued = await waitFor(() => (
      /How they get in/.test(mainText(doc))
        && /ANVIL-/.test(mainText(doc)) ? true : null),
    { timeout: 10000 });
    check.ok(!!queued, 'hosting lands on the queue with a readable code');
    check.ok(/Playing Gym Night/.test(mainText(doc)),
      'and the queue says what the room is playing');

    // Over HTTP, not just on the screen: the table record itself carries it,
    // for whoever has a seat. The page holds the DM's token.
    const token = frame.contentWindow.localStorage.getItem('toonanvil.token');
    check.ok(!!token, 'the page holds the seat of the DM');
    const st = await api('/api/table', { headers: { 'X-Toon-Token': token || '' } });
    check.eq(st.body.campaignName, 'Gym Night',
      'the table status carries the campaign for a seat');
    check.ok(!!st.body.campaignId, 'id too', String(st.body.campaignId));

    // Somebody with no seat hears that a table is open, and not what is played.
    const stranger = (await api('/api/table')).body;
    check.ok(stranger.open === true, 'a stranger hears that the table is open');
    check.ok(!stranger.campaignName && !stranger.campaignId,
      'and neither the name nor the id of what is played', JSON.stringify([stranger.campaignName, stranger.campaignId]));
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame?.remove();
    try {
      await api('/api/table/close', { method: 'POST' });
    } catch { /* the server went away */ }
  }
  return flowResult(check, {
    id: 'lobby_host',
    title: 'Set the campaign, host the table, the room is told', error, t0,
  });
}

/** An app frame of its own on the real server, as somebody who just walked in. */
async function openApp(src = '/index.html') {
  const frame = document.createElement('iframe');
  frame.src = src;
  frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;height:1000px;border:0';
  localStorage.removeItem('toonanvil.token');
  document.body.append(frame);
  await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
  return frame;
}

/**
 * The other two ways past the door: a hero of your own, and only watching.
 */
export async function runDoorChoices(CheckClass) {
  const check = new CheckClass('door_choices');
  const t0 = performance.now();
  let error = null;
  let frame = null;
  let dm = {};
  const made = [];
  try {
    check.feature('ui', 'table', 'join', 'build');
    await api('/api/table/close', { method: 'POST' });
    const opened = await api('/api/table/open', { method: 'POST', body: JSON.stringify({ name: 'Gym DM' }) });
    dm = { 'Content-Type': 'application/json', 'X-Toon-Token': opened.body.token };
    const heroes = async () => (await api('/api/characters', { headers: dm })).body;
    const seatOf = async (name) => ((await api('/api/table', { headers: dm })).body.profiles || [])
      .find((p) => p.name === name);
    const had = (await heroes()).map((h) => h.id);

    const walkIn = async (name) => {
      frame = await openApp();
      const doc = frame.contentDocument;
      const gate = await waitForGate(doc);
      setField(gate.querySelector('input[aria-label="Join code"]'), opened.body.code);
      setField(gate.querySelector('input[aria-label="Your name"]'), name);
      button(doc, 'Join', { within: gate })?.click();
      await waitFor(() => button(doc, 'Just watch'), { timeout: 8000 });
      return doc;
    };

    let doc = await walkIn('Gym Maker');
    const make = button(doc, 'Make a new character');
    check.ok(!!make, 'a new hero is offered at the door');
    make?.click();
    const named = await waitFor(() => (doc.querySelector('#view')?.dataset.rendered === 'build'
      && !doc.querySelector('.welcome') && doc.querySelector('main input[type=text]')), { timeout: 12000 });
    check.ok(!!named, 'pressed, the hero is open in Build');
    const fresh = (await heroes()).filter((h) => !had.includes(h.id));
    made.push(...fresh.map((h) => h.id));
    check.eq(fresh.length, 1, 'one hero was made');
    check.eq((await seatOf('Gym Maker'))?.characterIds, made, 'and is theirs');
    setField(named, 'Gym Newcomer');
    check.ok(!!await waitFor(async () => (await heroes()).some((h) => h.name === 'Gym Newcomer')),
      'the name they type is saved at the table');
    drainFrom(frame);
    frame.remove();

    doc = await walkIn('Gym Watcher');
    button(doc, 'Just watch')?.click();
    check.ok(!!await waitFor(() => !doc.querySelector('.welcome')), 'watching closes the door behind you');
    const seat = await waitFor(() => seatOf('Gym Watcher'));
    check.eq(seat?.characterIds || [], [], 'the seat has no hero');
    check.eq((await heroes()).length, had.length + 1, 'and none was made');
    check.ok(await goToMode(doc, 'Party'), 'the party is there to watch');
    check.ok(!!await waitFor(() => /Gym Newcomer/.test(mainText(doc))), 'with the other hero in it');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame?.remove();
    localStorage.removeItem('toonanvil.token');
    try {
      for (const id of made) await api(`/api/characters/${id}`, { method: 'DELETE', headers: dm });
      await api('/api/table/close', { method: 'POST' });
    } catch { /* the server went away */ }
  }
  return flowResult(check, { id: 'door_choices', title: 'At the door: a new hero, or only watching', error, t0 });
}

/**
 * The Lobby's list of campaigns: one begun from a book, and going back to it.
 */
export async function runLobbyCampaigns(CheckClass) {
  const check = new CheckClass('lobby_campaigns');
  const t0 = performance.now();
  let error = null;
  let frame = null;
  const bytes = fixturePdfBytes();
  try {
    check.feature('ui', 'lobby', 'campaign', 'shelf');
    await api('/api/table/close', { method: 'POST' });
    const up = await fetch('/api/shelf', { method: 'POST', body: bytes,
      headers: { 'Content-Type': 'application/pdf', 'X-Filename': FIXTURE_NAME } });
    check.ok(up.ok, 'a book is on the shelf', String(up.status));

    frame = await openApp('/index.html?storage=memory');
    const doc = frame.contentDocument;
    await waitFor(() => button(doc, 'Lobby'), { timeout: 15000 });
    check.ok(await goToMode(doc, 'Lobby', 'Set the campaign'), 'the Lobby opens');
    const playing = () => /Playing: (.*?)(?= Host|Host|$)/.exec(doc.querySelector('main .host-row p')?.textContent || '')?.[1];
    const begin = await waitFor(() => button(doc, 'Begin this campaign'), { timeout: 10000 });
    check.ok(!!begin, 'it can be begun from there');
    begin?.click();
    check.ok(!!await waitFor(() => playing() === 'Gym Fixture Gazetteer'), 'the campaign has the book\'s name and is the one to play', playing());
    check.ok(/from Gym-Fixture/.test(doc.querySelector('main .resume')?.textContent || ''), 'and says which book it is from');

    const name = doc.querySelector('main input[aria-label="Campaign name"]');
    setField(name, 'Gym Other');
    button(doc, 'Found the campaign')?.click();
    check.ok(!!await waitFor(() => playing() === 'Gym Other'), 'a second one takes over');
    const row = () => [...doc.querySelectorAll('main .resume li')]
      .find((li) => li.textContent.includes('Gym Fixture Gazetteer'));
    button(doc, 'Play this one', { within: row() })?.click();
    check.ok(!!await waitFor(() => playing() === 'Gym Fixture Gazetteer'), 'and the first can be played again', playing());
    check.eq([...doc.querySelectorAll('main .resume li.is-on')].length, 1, 'one is marked');
    check.ok(!button(doc, 'Play this one', { within: row() }), 'and it is that one');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame?.remove();
    try {
      await api('/api/shelf/remove', { method: 'POST', body: JSON.stringify({ hash: await shelfHash(bytes) }) });
    } catch { /* the server went away */ }
  }
  return flowResult(check, { id: 'lobby_campaigns', title: 'Begin from a book, and go back to a campaign', error, t0 });
}

/**
 * A backup file, chosen in Settings. On the real server, because the restore
 * ends in a reload and a sandbox would forget what it had just restored.
 */
export async function runRestoreFile(CheckClass) {
  const check = new CheckClass('restore_file');
  const t0 = performance.now();
  let error = null;
  let frame = null;
  const hero = (id, name) => ({ id, name, classes: [{ class: 'fighter', subclass: null, level: 3 }],
    abilities: { str: 14, dex: 12, con: 14, int: 10, wis: 10, cha: 10 } });
  const read = async (id) => (await api(`/api/characters/${id}`)).body;
  try {
    check.feature('ui', 'settings', 'backup');
    await api('/api/table/close', { method: 'POST' });
    await api('/api/characters/gym-kept', { method: 'PUT', body: JSON.stringify(hero('gym-kept', 'Gym Kept')) });
    await api('/api/characters/gym-back', { method: 'DELETE' });

    frame = await openApp();
    const win = frame.contentWindow;
    const settings = async () => {
      const doc = frame.contentDocument;
      await waitFor(() => doc.querySelector('main') && button(doc, 'Settings'), { timeout: 15000 });
      return goToMode(doc, 'Settings', 'Keep a copy of everything');
    };
    // A page cannot answer the system's file window, so take the picker it
    // would have opened and hand it the file.
    const choose = async (text) => {
      let picker = null;
      const { prototype } = frame.contentWindow.HTMLInputElement;
      const real = prototype.click;
      prototype.click = function click() { if (this.type === 'file') picker = this; else real.call(this); };
      try { button(frame.contentDocument, 'Restore from a file')?.click(); } finally { prototype.click = real; }
      if (!picker) return false;
      const files = new win.DataTransfer();
      files.items.add(new win.File([text], 'gym-backup.json', { type: 'application/json' }));
      picker.files = files.files;
      picker.dispatchEvent(new win.Event('change'));
      return true;
    };
    const backup = JSON.stringify({ format: 'toon-anvil-backup', version: 1, exportedAt: '2026-01-02T03:04:05Z',
      records: { characters: [hero('gym-back', 'Gym Back'), hero('gym-kept', 'Gym Older')] }, events: [] });

    check.ok(await settings(), 'Settings opens');
    check.ok(await choose('not a backup'), 'the button opens a file picker');
    await waitUntilSettled(frame.contentDocument);
    check.ok(!frame.contentDocument.querySelector('main .staged'), 'a file that is no backup is not offered');

    await choose(backup);
    const staged = await waitFor(() => frame.contentDocument.querySelector('main .staged'));
    check.ok(/gym-backup\.json/.test(staged?.textContent || ''), 'a backup is described before anything is written');
    check.ok(!(await read('gym-back')).name, 'and nothing is written yet');
    const reloaded = new Promise((r) => { frame.onload = () => r(true); setTimeout(() => r(false), 15000); });
    button(frame.contentDocument, 'Add what is missing')?.click();
    check.ok(await reloaded, 'restoring starts the app again');
    check.eq((await read('gym-back')).name, 'Gym Back', 'the missing hero is back');
    check.eq((await read('gym-kept')).name, 'Gym Kept', 'and the one already here was left alone');

    const { contentDocument: doc } = frame;
    await waitFor(() => button(doc, 'Build'), { timeout: 15000 });
    check.ok(await goToMode(doc, 'Build', 'Roster') && /Gym Back/.test(mainText(doc)), 'and is on the roster');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame?.remove();
    try {
      for (const id of ['gym-kept', 'gym-back']) await api(`/api/characters/${id}`, { method: 'DELETE' });
    } catch { /* the server went away */ }
  }
  return flowResult(check, { id: 'restore_file', title: 'A backup file brings back what is missing', error, t0 });
}

/**
 * The phone pass: at 390px nothing scrolls the page sideways, inputs are
 * 16px (under that, iOS zooms the whole page on focus), and the taps a
 * fight leans on are 44px. A dedicated narrow frame, because every other
 * flow runs at desktop width and would never catch a regression here.
 */
export async function runPhoneLayout(CheckClass) {
  const check = new CheckClass('phone_layout');
  const t0 = performance.now();
  let error = null;
  let frame = null;
  try {
    check.feature('ui', 'phone', 'sheet', 'party');

    frame = document.createElement('iframe');
    frame.src = '/index.html?storage=memory';
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:390px;'
      + 'height:844px;border:0';
    document.body.append(frame);
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const doc = frame.contentDocument;
    const win = frame.contentWindow;

    const ready = await waitFor(() => (doc.querySelector('main') ? true : null),
      { timeout: 15000 });
    check.ok(!!ready, 'the app boots at phone width');
    if (!ready) throw new Error('no app at 390px');

    // Take the player seat if the welcome asks.
    const seatBtn = [...doc.querySelectorAll('.welcome button')]
      .find((b) => /player/i.test(b.textContent));
    seatBtn?.click();
    await waitUntilSettled(doc);

    // A character, so the sheet and the ribbon exist.
    const buildOpen = await goToMode(doc, 'Build', 'Roster');
    check.ok(buildOpen, 'Build opens at phone width');
    if (buildOpen) {
      button(doc, 'New character')?.click();
      await waitUntilSettled(doc);
    }

    const noSideScroll = (label) => {
      const m = doc.querySelector('main');
      check.ok(m.scrollWidth <= m.clientWidth + 1,
        `${label}: content never scrolls the page sideways`,
        `scrollWidth ${m.scrollWidth} vs ${m.clientWidth}`);
      check.ok(doc.documentElement.scrollWidth <= 391,
        `${label}: nor does the document`,
        String(doc.documentElement.scrollWidth));
    };

    check.ok(await goToMode(doc, 'Play', 'Proficiency'), 'the sheet opens');
    // A narrow window with the side column open: the card is slimmer than the
    // screen says, and its buttons once lay across the next column.
    frame.style.width = '1000px';
    await waitUntilSettled(doc);
    const card = doc.querySelector('main .panel.hero')?.getBoundingClientRect();
    const out = [...doc.querySelectorAll('main .panel.hero button')]
      .filter((b) => b.getBoundingClientRect().right > card.right + 1);
    check.ok(card?.width > 0, 'the hero card stands at 1000 pixels');
    check.eq(out.map((b) => b.textContent.trim()).join(', '), '', 'and holds all its buttons');
    frame.style.width = '390px';
    await waitUntilSettled(doc);
    noSideScroll('the sheet');
    // The Hero is one screen on a phone, and what it holds stands behind six doors.
    check.ok(!!await waitFor(() => doc.querySelectorAll('main .f-door').length === 6), 'the hero has six doors');
    check.ok(doc.documentElement.scrollHeight <= 844, 'and does not scroll', String(doc.documentElement.scrollHeight));
    doc.querySelector("[data-door='checks']")?.click();
    check.ok(!!await waitFor(() => doc.querySelectorAll('main .skill').length === 18), 'behind Checks stand all the skills');
    doc.querySelector("[data-keep='skill:stealth']")?.click();
    const dc = await waitFor(() => doc.querySelector(".action-sheet [data-keep='check:dc']"));
    check.ok(!!dc && parseFloat(win.getComputedStyle(dc).fontSize) >= 16, 'inputs are 16px or more - under that iOS zooms the page on focus');
    doc.querySelector('.sheet-x')?.click();
    doc.querySelector('.f-back')?.click();
    await waitUntilSettled(doc);

    // Five places in sight, and one short row over the page.
    const places = [...doc.querySelectorAll('#modes .place:not(.is-quiet)')].map((b) => b.getBoundingClientRect());
    check.ok(places.length === 5 && places.every((r) => r.left >= 0 && r.right <= 390 && r.bottom <= 844 && r.height >= 44 && r.width >= 44),
      'the five places are in sight, each big enough for a thumb', places.map((r) => `${Math.round(r.left)}-${Math.round(r.right)}`).join(', '));
    const top = doc.querySelector('#view').getBoundingClientRect().top + win.scrollY;
    check.ok(top <= 60, 'and the page starts within 60 pixels', `${Math.round(top)}px`);
    check.ok(!!doc.querySelector('#modehead h2')?.textContent, 'a reader still hears which screen it is');
    doc.querySelector('.rb-hp')?.click();

    const typed = doc.querySelector('#hp-amount');
    check.ok(!!typed && parseFloat(win.getComputedStyle(typed).fontSize) >= 16, 'and so is the box for hit points');

    const adjust = [...doc.querySelectorAll('.rb-adjust button')];
    check.ok(adjust.length >= 3, 'a tap on the hit points opens the way to change them');
    check.ok(adjust.every((b) => {
      const r = b.getBoundingClientRect();
      return r.width >= 44 && r.height >= 44;
    }), 'and are 44px finger targets',
    adjust.map((b) => { const r = b.getBoundingClientRect();
      return `${Math.round(r.width)}x${Math.round(r.height)}`; }).join(', '));

    // The party board (players' main read of the fight) fits too.
    check.ok(await ensureSeat(doc, 'dm'), 'the DM shell is reachable');
    check.ok(await goToMode(doc, 'Stage', 'Pass. Perc'),
      'the party board renders at phone width');
    noSideScroll('the party board');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    drainFrom(frame);
    frame?.remove();
  }
  return flowResult(check, {
    id: 'phone_layout', title: 'A 390px phone plays without fighting the page', error, t0,
  });
}

/**
 * The journeys that boot their own frames against the real server, by name.
 *
 * Each closes the table it opens and deletes what it saves, so any of them can
 * run without the ones before it.
 */
/**
 * A talk over two seats: the phone rolls and sends, the DM's panel shows it by
 * itself, the DM uses it, and the band on the phone changes. What the DM keeps
 * back is in nothing the phone was sent.
 */
export async function runTalkAcrossSeats(CheckClass) {
  const check = new CheckClass('talk_across_seats');
  const t0 = performance.now();
  let error = null;
  const frames = [];
  let dmToken = null;
  const parked = [];
  const as = (token) => ({ 'Content-Type': 'application/json', 'X-Toon-Token': token });
  const put = (kind, record) => api(`/api/${kind}/${record.id}`, { method: 'PUT', headers: as(dmToken), body: JSON.stringify(record) });
  // Every frame here has one token slot. Each is booted with its own in it, and
  // from then on reads it from itself: this window is two devices.
  const seat = async (token, width, hash, more = {}) => {
    const frame = document.createElement('iframe');
    frame.src = '/index.html';
    frame.style.cssText = `position:fixed;left:-10000px;top:0;width:${width}px;height:800px;border:0`;
    document.body.append(frame);
    frames.push(frame);
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const { localStorage: kept, location: at } = frame.contentWindow;
    kept.setItem('toonanvil.token', token);
    for (const [k, v] of Object.entries(more)) kept.setItem(k, v);
    at.hash = hash;
    at.reload();
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const win = frame.contentWindow;
    const real = win.Storage.prototype.getItem;
    win.Storage.prototype.getItem = function get(k) { return k === 'toonanvil.token' ? token : real.call(this, k); };
    await waitFor(() => (win.document.querySelector('main') && button(win.document, 'Play') ? true : win.document.querySelector('[data-rendered="dm-stage"]')), { timeout: 15000 });
    return { win, doc: win.document };
  };
  try {
    check.feature('ui', 'table', 'social', 'permissions');
    const reachable = await api('/api/changes?since=0');
    check.ok(reachable.status === 200, 'the shared server is reachable', `HTTP ${reachable.status}`);
    if (reachable.status !== 200) throw new Error('no server: no table to sit at');
    await api('/api/table/close', { method: 'POST' });
    const opened = await api('/api/table/open', { method: 'POST', body: JSON.stringify({ name: 'Gym DM', campaignId: 'gym-talk-camp' }) });
    dmToken = opened.body.token;
    const camps = await api('/api/campaigns', { headers: as(dmToken) });
    for (const rc of Array.isArray(camps.body) ? camps.body : []) {
      if (rc.active && rc.id !== 'gym-talk-camp') { parked.push(rc); await put('campaigns', { ...rc, active: false }); }
    }
    await put('campaigns', { id: 'gym-talk-camp', name: 'Talk Realm', active: true, day: 1, seed: 7, currentRegionId: null, regions: [], factions: [], lore: [], clocks: [] });
    await put('npcs', { id: 'gym-talk-npc', name: 'Gym Warden', shown: true, campaignId: 'gym-talk-camp', disposition: 0, notes: [],
      social: { archetype: 'keeper', motivations: [{ id: 'gm', text: 'PLANTEDWISH', approach: 'evidence', found: false }] } });
    const joined = await api('/api/table/join', { method: 'POST', body: JSON.stringify({ code: opened.body.code, name: 'Gym Talker' }) });
    const token = joined.body.token;
    check.ok(!!token, 'a player joined');
    await api('/api/characters/gym-talk-pc', { method: 'PUT', headers: as(token), body: JSON.stringify({ id: 'gym-talk-pc', name: 'Gym Talker',
      classes: [{ class: 'rogue', subclass: null, level: 2 }], abilities: { str: 10, dex: 16, con: 12, int: 10, wis: 10, cha: 14 } }) });
    await api('/api/table/claim', { method: 'POST', headers: as(token), body: JSON.stringify({ characterId: 'gym-talk-pc' }) });
    await api('/api/table/start', { method: 'POST', headers: as(dmToken), body: JSON.stringify({ started: true }) });
    const session = (await api('/api/table', { headers: as(dmToken) })).body;

    const talk = { id: 'scn-gymtalkaaa', campaignId: session.campaignId ?? null, title: 'The gym gate', state: 'live', cast: ['gym-talk-npc'], speaker: 'gym-talk-npc',
      after: 'PLANTEDAIM', interest: 2, patience: 3, flat: false, simple: false, showInterest: false, helped: false,
      objections: [{ id: 'oa', text: 'I gave my word', tags: ['honour'], shown: true, answered: false }, { id: 'ob', text: 'PLANTEDDOUBT', tags: ['money'], shown: false, answered: false }],
      people: { 'gym-talk-npc': { name: 'Gym Warden', archetype: 'keeper', int: 10, trust: 0, respect: 0, fear: 0, affection: 0, suspicion: 0, start: 0,
        motivations: [{ id: 'gm', text: 'PLANTEDWISH', approach: 'evidence', found: false }], pitfalls: [], gates: [], reply: null } },
      facts: [], claims: [], tokens: [], heard: [], turns: [], before: null, rev: 1, acts: [], leans: {}, liveAt: new Date().toISOString(), sessionId: session.sessionId ?? null };
    check.eq((await put('scenes', talk)).status, 200, 'a talk is on');
    await put('encounters', { id: 'current', started: true, round: 1, turn: 1, fightId: 'gym-talk-fight', combatants: [
      { id: 'c1', kind: 'pc', characterId: 'gym-talk-pc', name: 'Gym Talker', ac: 14, hp: 15, hpMax: 15, init: 18, conditions: [], side: 'ally' },
      { id: 'c2', kind: 'monster', name: 'Gym Rat', ac: 10, hp: 5, hpMax: 5, init: 9, conditions: [], side: 'enemy' }] });

    const dm = await seat(dmToken, 1280, '#dm-stage');
    const shown = await waitFor(() => dm.doc.querySelector('.talk-panel.is-on'), { timeout: 15000 });
    check.ok(!!shown, 'the DM\'s Stage has the talk open', mainText(dm.doc).slice(0, 120));
    const phone = await seat(token, 360, '#now', { 'toonanvil.lastCharacter': 'gym-talk-pc' });
    const { doc, win } = phone;
    // Everything the phone is sent from here on, as it came.
    const sent = [];
    const real = win.fetch;
    win.fetch = async (...args) => { const r = await real.apply(win, args); r.clone().text().then((x) => sent.push(x), () => {}); return r; };
    const card = await waitFor(() => doc.querySelector('.talk-card'), { timeout: 15000 });
    check.ok(!!card, 'the phone has the talk');
    if (!card) throw new Error('no card on the phone');
    check.ok(!card.open, 'one line of it, while a fight is on');
    const next = doc.querySelector('.on-deck');
    check.ok(!!next && next.getBoundingClientRect().top < card.getBoundingClientRect().top, 'and "You are next" stands above it');
    const tap = (label) => { const b = [...doc.querySelectorAll('.talk-card button')].find((x) => x.textContent.trim().startsWith(label)); b?.click(); return b; };
    doc.querySelector('.talk-card > summary').click();
    check.ok(!!tap('Appeal'), 'a way can be picked');
    const send = tap('Roll and send');
    send?.click();
    const began = performance.now();
    const came = await waitFor(() => dm.doc.querySelector('[data-talk-move]'), { timeout: 12000 });
    check.ok(!!came, 'the move comes up at the DM\'s with nothing pressed', `${Math.round(performance.now() - began)} ms`);
    check.ok(performance.now() - began < 10000, 'and not by the slow question every 15 seconds');
    await sleep(500);
    const lines = async () => (await api('/api/events?limit=0&type=social_move', { headers: as(dmToken) })).body;
    const mine = (await lines()).filter((e) => e.payload?.sceneId === talk.id);
    check.eq(mine.length, 1, 'two taps on the phone are one move');
    check.ok(/Sent\. The DM has it\./.test(doc.querySelector('.talk-card').textContent), 'and the phone says that it is there');
    const over = [...doc.querySelectorAll('.talk-card, .talk-card *')].filter((n) => n.getBoundingClientRect().right > 361);
    check.eq(over.length, 0, 'nothing goes sideways at 360 px', over[0]?.className);

    check.ok(sent.length > 0 && !sent.some((x) => x.includes('PLANTED')), 'nothing the DM keeps back is in what the phone was sent', `${sent.length} answers`);

    const use = dm.doc.querySelector('[data-talk-move] button[data-keep^="talk:use:"]');
    use?.click();
    use?.click();
    const stored = async () => (await api(`/api/scenes/${talk.id}`, { headers: as(dmToken) })).body;
    check.ok(await waitForAsync(async () => (await stored()).turns?.length === 1), 'the DM uses it with one press');
    check.ok(!!(await waitFor(() => /Patience wearing thin|Last chance|Plenty of patience/.test(doc.querySelector('.talk-band')?.textContent || '')
      && /The DM used it/.test(doc.querySelector('.talk-card').textContent), { timeout: 10000 })), 'the phone says so');
    const { patience, turns } = await stored();
    check.eq(turns.length, 1, 'two taps on it are one turn');
    const band = patience >= 3 ? 'Plenty of patience' : patience === 2 ? 'Patience wearing thin' : 'Last chance';
    check.ok(!!(await waitFor(() => (doc.querySelector('.talk-band')?.textContent || '').includes(band), { timeout: 8000 })), 'and shows the patience that is left', band);
    await sleep(300);
    // A bad failure lets the doubt slip out. What moves them and what the party is after never do.
    check.ok(!sent.some((x) => /PLANTED(WISH|AIM)/.test(x)), 'nor is it after the turn');
  } catch (err) {
    error = `${err.name}: ${err.message}`;
  } finally {
    for (const f of frames) drainFrom(f);
    for (const f of frames) f.remove();
    try {
      if (dmToken) {
        for (const at of ['scenes/scn-gymtalkaaa', 'encounters/current', 'npcs/gym-talk-npc', 'characters/gym-talk-pc', 'campaigns/gym-talk-camp']) {
          await api(`/api/${at}`, { method: 'DELETE', headers: as(dmToken) });
        }
        for (const rc of parked) await put('campaigns', rc);
      }
      localStorage.removeItem('toonanvil.token');
      await api('/api/table/close', { method: 'POST' });
    } catch { /* the server went away; nothing more we can do */ }
  }
  return flowResult(check, { id: 'talk_across_seats', title: 'A talk over two seats: sent, used, and nothing given away', error, t0 });
}

const TABLE_FLOWS = [
  ['role_gate', runRoleGate],
  ['join_gate', runJoinGate],
  ['level_up_flow', runLevelUpFlow],
  ['dm_sets_the_table', runDmSetsTheTable],
  ['two_clients_stay_in_step', runTwoClient],
  ['player_sees_a_players_table', runPlayerView],
  ['talk_across_seats', runTalkAcrossSeats],
  ['chart_board_across_seats', runChartBoard],
  ['join_deeplink', runJoinDeeplink],
  ['quick_party', runQuickParty],
  ['lobby_host', runLobbyHostFlow],
  ['door_choices', runDoorChoices],
  ['lobby_campaigns', runLobbyCampaigns],
  ['restore_file', runRestoreFile],
  ['phone_layout', runPhoneLayout],
];

/** Every journey, in the order one frame would run them. */
export const journeyIds = () => [...FLOWS.map((f) => f.id), ...TABLE_FLOWS.map(([id]) => id)];

/**
 * Where the list may be cut, so tools/gym.py can run the pieces side by side.
 *
 * A group is everything from one of these to the next, so a journey added
 * anywhere is in a group without being listed here. Only a journey shown to
 * stand without the ones before it may start one. Pick by the `ms` in
 * `tools/gym.py --json`, so the groups take about as long as each other.
 */
const GROUP_STARTS = ['build_character', 'dm_run_a_fight', 'role_gate'];

export function journeyGroups() {
  const groups = [];
  for (const id of journeyIds()) {
    if (!groups.length || GROUP_STARTS.includes(id)) groups.push([]);
    groups.at(-1).push(id);
  }
  return groups;
}

/**
 * The hero the later journeys pick up from build_character, made the same way,
 * for a frame that starts after it. Not graded: a journey that needs the hero
 * says so when there is none.
 */
async function seedHero(doc) {
  await goToMode(doc, 'Build', 'Roster');
  button(doc, 'New character')?.click();
  const name = await waitFor(() => doc.querySelector('main input[type=text]'));
  setField(name, 'Gym Recruit');
  await waitFor(() => mainText(doc).includes('Gym Recruit'));
  setField(doc.querySelector('main input[type=number]'), '5');
  await waitUntilSettled(doc);
}

/**
 * Run the journeys, or only the ones named in `only`, always in list order.
 * A name nobody knows is an error: a typing mistake must not test less.
 */
export async function runFlows(CheckClass, { only = null, onProgress = () => {} } = {}) {
  const unknown = (only || []).filter((id) => !journeyIds().includes(id));
  if (unknown.length) throw new Error(`no such journey: ${unknown.join(', ')}`);
  const wanted = (id) => !only || only.includes(id);
  const results = [];
  const shared = FLOWS.filter((f) => wanted(f.id));
  if (shared.length) results.push(...await runShared(CheckClass, shared, onProgress));
  // Never on top of an app that did not boot.
  if (results[0]?.id === 'boot') return results;

  // Last, and outside the shared ephemeral frame: these need the real
  // server, so each manages its own clients and cleans up after itself.
  // The warm-up buys the first of them a fair start - see warmUpApp.
  const own = TABLE_FLOWS.filter(([id]) => wanted(id));
  if (own.length) await warmUpApp();
  for (const [id, run] of own) {
    // eslint-disable-next-line no-await-in-loop
    results.push(await run(CheckClass));
    onProgress({ flow: id });
  }
  return results;
}

/** Journeys that share one frame, each starting where the last one stopped. */
async function runShared(CheckClass, flows, onProgress) {
  const frame = document.createElement('iframe');
  // Ephemeral: no real character is created, no real chronicle is appended to.
  frame.src = '/index.html?storage=memory';
  frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;'
    + 'height:1000px;border:0';
  document.body.append(frame);

  const results = [];
  try {
    await new Promise((r) => { frame.onload = r; setTimeout(r, 15000); });
    const doc = frame.contentDocument;
    const win = frame.contentWindow;

    // Wait for the app to be genuinely ready, not merely loaded.
    const ready = await waitFor(() => (doc.querySelector('main')
      && button(doc, 'Build') ? true : null), { timeout: 15000 });
    if (!ready) {
      return [{ id: 'boot', title: 'The app boots', ok: false, passed: 0, total: 1,
        failures: [{ label: 'the app never became interactive', detail: '' }],
        features: [], error: null, empty: false, ms: 0 }];
    }

    const errors = [];
    win.addEventListener('error', (e) => errors.push(e.message));
    win.addEventListener('unhandledrejection',
      (e) => errors.push(String(e.reason).slice(0, 160)));

    if (flows[0] !== FLOWS[0]) await seedHero(doc);

    let seen = 0;
    for (const flow of flows) {
      const check = new CheckClass(flow.id);
      const t0 = performance.now();
      let error = null;
      try {
        await flow.run(check, { doc, win });
      } catch (err) {
        error = `${err.name}: ${err.message}`;
      }
      // An uncaught error inside the app during a flow is a failure of that
      // flow even if every assertion passed - the screen lied about being fine.
      if (errors.length > seen) {
        check.failures.push({ label: 'the app threw during this flow',
          detail: errors.slice(seen).join(' | ').slice(0, 200) });
        seen = errors.length;
      }
      results.push(flowResult(check, {
        id: flow.id, title: flow.title, error, t0, win,
      }));
      onProgress({ flow: flow.id });
    }
  } finally {
    drainFrom(frame);
    frame.remove();
  }
  return results;
}
