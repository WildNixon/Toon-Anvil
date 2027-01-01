/**
 * Optional connectors: an LLM for improvisation, images, and sound.
 *
 * Three rules this module exists to enforce.
 *
 * 1. NOTHING HERE IS REQUIRED. Toon Anvil is an offline tool that happens to
 *    be able to phone out. Every call site must work when nothing is
 *    configured, so every function returns a `{ ok: false, reason }` rather
 *    than throwing, and the UI says what it *would* offer rather than hiding.
 *
 * 2. THE BROWSER NEVER SEES A KEY. Keys live server-side; the page calls the
 *    local server and the server calls the provider. That kills the two usual
 *    failure modes at once - a key sitting in localStorage where any injected
 *    script can read it, and provider CORS refusing a browser-origin request.
 *
 * 3. THE KEY IS ALWAYS THE USER'S. No key ships with this project. One is
 *    pasted in Settings, on the computer that runs the server, and handed over
 *    by saveKey below. It goes one way: from then on this module only learns
 *    WHETHER there is one.
 */

import * as audio from './audio.js';
import { authHeaders, serverBase } from './db.js';
import * as sfx from './sfx.js';
import { refs } from './store.js';

/* ------------------------------------------------------------------ */
/* capability discovery                                                */
/* ------------------------------------------------------------------ */

let cached = null;

/**
 * What is actually available right now.
 *
 * Returns a map of provider id to { configured, label, note }. Never throws:
 * with no server at all, everything is simply unconfigured, which is the same
 * state the UI already has to handle.
 */
export async function capabilities({ refresh = false } = {}) {
  if (cached && !refresh) return cached;
  try {
    // `refresh` means the person asked, so it goes all the way through: the
    // server re-probes the local services rather than answering from its own
    // short-lived cache. Every other call takes the cheap path, because
    // probing a service that is not running costs a real wait.
    // With the seat: the DM's choices are not told to the players.
    const res = await fetch(`${serverBase()}/api/providers${refresh ? '?fresh=1' : ''}`, { headers: authHeaders() });
    if (!res.ok) throw new Error(String(res.status));
    cached = await res.json();
  } catch {
    cached = {
      available: false,
      reason: 'the local server is not running, so connectors are unavailable',
      providers: {},
    };
  }
  return cached;
}

export function forget() { cached = null; }

const hears = new Set();
/** `fn` is called when money was spent, and when a key or a limit was changed here. */
export const onSpent = (fn) => { hears.add(fn); return () => hears.delete(fn); };
const tellSpent = () => hears.forEach((fn) => fn());

const onRung = new WeakMap();      // what capabilities() said -> rung -> what it says of that rung
/** capabilities() with every written job on another rung, for one press. Null when nobody answered. */
export async function capabilitiesOn(rung) {
  const caps = await capabilities();
  if (!caps.available) return null;
  if (!onRung.has(caps)) onRung.set(caps, new Map());
  const known = onRung.get(caps);
  if (!known.has(rung)) {
    known.set(rung, fetch(`${serverBase()}/api/providers?${new URLSearchParams({ rung })}`, { headers: authHeaders() })
      .then((res) => (res.ok ? res.json() : null)).catch(() => null).then((said) => { if (!said) known.delete(rung); return said; }));
  }
  return known.get(rung);
}

/**
 * Money, at the size it actually is.
 *
 * A tenth of a penny printed as "$0.00" reads as free, and free is a claim
 * only a local provider gets to make. So the precision follows the number,
 * and "we cannot say" stays unsayable as a price - null renders as nothing
 * rather than as zero.
 */
export function money(cents) {
  if (cents === null || cents === undefined) return null;
  if (cents === 0) return 'free';
  const d = cents / 100;
  if (d < 0.01) return `$${d.toFixed(4)}`;
  if (d < 1) return `$${d.toFixed(3)}`;
  return `$${d.toFixed(2)}`;
}

/** The same money in the words of somebody deciding: "about 0.2 cents". */
export function inCents(cents) {
  if (cents === null || cents === undefined) return 'price not given';
  if (cents === 0) return 'free';
  if (cents < 0.01) return 'less than 0.01 cents';
  if (cents >= 100) return `about $${(cents / 100).toFixed(2)}`;
  const n = Number(cents.toPrecision(cents < 1 ? 1 : 2));
  return `about ${n} ${n === 1 ? 'cent' : 'cents'}`;
}

/**
 * What the connectors have actually cost so far.
 *
 * Deliberately separate from `capabilities()`: that one quotes an ESTIMATE
 * before you spend, this reports what was really spent afterwards, and
 * collapsing the two would let a guess quietly become a fact. Never throws -
 * with no server the honest answer is "no calls, nothing spent".
 */
export async function spendSummary() {
  try {
    // With the seat: the limits are the DM's own to know.
    const res = await fetch(`${serverBase()}/api/spend`, { headers: authHeaders() });
    if (!res.ok) throw new Error(String(res.status));
    return await res.json();
  } catch {
    return { calls: 0, cents: 0, byCapability: {}, budgetCents: null };
  }
}

/* ------------------------------------------------------------------ */
/* calling                                                             */
/* ------------------------------------------------------------------ */

/**
 * Post to a connector endpoint.
 *
 * A failure is a VALUE, not an exception. Every caller here is a nice-to-have
 * sitting next to something that already works offline, and a thrown error
 * would take the working thing down with it.
 */
async function call(path, body, { timeout = 60000 } = {}) {
  // Only the DM's seat has things made. The trial of a key is Settings' own.
  if (refs.seat() !== 'dm' && !String(body.capability || '').endsWith('_test')) {
    return { ok: false, reason: 'Only the DM can have things made.' };
  }
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeout);
  try {
    const res = await fetch(`${serverBase()}${path}`, {
      method: 'POST',
      // At an open table only the DM may spend, so the server has to know who asks.
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify(body),
      signal: ctl.signal,
    });
    const data = await res.json().catch(() => ({}));
    // An answer nobody could use was paid for too.
    if (data.spend) tellSpent();
    if (!res.ok) {
      return { ok: false, reason: data.error || `server said ${res.status}`, status: res.status, askAgain: data.askAgain,
        askTwice: data.askTwice, waits: data.waits, setup: data.setup, cents: data.cents, terms: data.terms, spend: data.spend };
    }
    return { ok: true, ...data };
  } catch (err) {
    return {
      ok: false,
      reason: err.name === 'AbortError'
        ? `no answer within ${Math.round(timeout / 1000)}s`
        : `could not reach the local server: ${err.message}`,
    };
  } finally {
    clearTimeout(timer);
  }
}

/* ------------------------------------------------------------------ */
/* keys, the cap, and who does which job                               */
/* ------------------------------------------------------------------ */

/** One change to what the server keeps. The answer never holds what was sent. */
async function change(body) {
  const r = await call('/api/keys', body, { timeout: 30000 });
  forget();              // every screen asks again
  tellSpent();
  return r;
}

export const saveKey = (name, value) => change({ name, value });
export const removeKey = (name) => change({ name, remove: true });
/** `service` null is Automatic again. */
export const chooseFor = (job, service = null, model = null) => change({ job, service, model });

/** May a service outside this computer smooth recaps? Off until the DM says so. */
export const letRecapsAway = (on) => change({ recapAway: on });
/** May a service outside this computer read parts of the DM's books? Off until the DM says so. */
export const letBooksAway = (on) => change({ booksAway: on });

/**
 * Several questions about one book, asked one after the other by the server (tools/lots.py), or sent to be done overnight
 * (tools/overnight.py). `body.do` is terms, start, overnight, stop, taken or close, and for what was said of homebrew
 * asked, mark or forget (tools/asked.py). `setup` in a refusal: nobody can do it before something is set up in Settings.
 */
export const askLot = (body) => call('/api/lot', body);
/** How far they are: { lot, nights }, `lot` null for none, or undefined when nobody said. */
export async function lotsNow() {
  try {
    const res = await fetch(`${serverBase()}/api/lot`, { headers: authHeaders() });
    return res.ok ? await res.json() : undefined;
  } catch { return undefined; }
}
export const spentNow = () => tellSpent();

/** Put another model behind a rung. `service` null puts back the one it came with. */
export const chooseRung = (rung, service = null, model = null) => change({ rung, service, model });

/** The models that can do a job at a service: { ok, models } or { ok, reason }. */
export const modelsFor = (job, service) => listOf({ job, service });
/** The same for a rung. */
export const modelsOnRung = (rung, service) => listOf({ rung, service });

async function listOf(asked) {
  try {
    const res = await fetch(`${serverBase()}/api/models?${new URLSearchParams(asked)}`, { headers: authHeaders() });
    const data = await res.json();
    return res.ok ? data : { ok: false, reason: data.error || `server said ${res.status}` };
  } catch { return { ok: false, reason: 'The app did not answer.' }; }
}

/** Who would do a job now, as { service, label, model, name, cents, paid }, or null. `how` is find or make, for sounds. */
export function dealFor(caps, job, how = null) {
  const deal = how ? caps?.willDo?.[job]?.[how] : caps?.willDo?.[job];
  return deal?.service ? deal : null;
}

/** Do the words leave this computer? A paid service has them, and so has an Ollama on another one, which is free. */
export const goesOut = (deal) => Boolean(deal?.paid || deal?.away);

/** "OpenRouter (Ink: Quill One)", "Ollama (quill:7b), on another computer" */
export const dealName = (deal) => `${deal.label}${deal.name ? ` (${deal.name})` : ''}${deal.away ? ', on another computer' : ''}`;

/** Who wrote it, for "Written by ...". */
export const writerName = (deal) => (goesOut(deal) ? dealName(deal) : 'the model on this computer');

/** "It costs: about 0.2 cents.", "It is free." */
export const costWords = (deal) => (deal.cents === 0 ? 'It is free.' : `It costs: ${inCents(deal.cents)}.`);

/** Whoever is sent to by the order of the lists and not by a choice is said so,
 * and so is a company that keeps what is sent. '' when there is neither. */
export const dealNotes = (deal) => [
  deal?.automatic && 'Nobody was chosen for this, so it is Automatic: a service with a key comes before the model on this computer. You can choose in Settings.',
  deal?.paid && deal.keptDays && `The company keeps what is sent for up to ${deal.keptDays} days.`].filter(Boolean).join(' ');

/** How long words are to the server: in UTF-8. */
export const lettersIn = (words) => new TextEncoder().encode(words).length;

const terms = (deal) => deal && { service: deal.service, model: deal.model, cents: deal.cents };
// The same model may answer on another computer since: that is another place to send to.
const same = (a, b) => JSON.stringify(terms(a) || null) === JSON.stringify(terms(b) || null) && Boolean(a?.away) === Boolean(b?.away);

/**
 * Do a job that may be paid for, or whose words may leave this computer, on terms the DM has seen.
 *
 * What a page knows can be hours old, and the choice made on another device
 * since. So it is read anew first, and `send` is given the terms to hand to the
 * server (and after them all that is known of who does it), which refuses when they are not the ones of that moment. The DM is
 * asked when `always`, or when the terms are not those `shown` beside the button. What stays on this computer is
 * never asked about. An Ollama on another one is free, and is asked about all the same: goesOut().
 *
 * `words` are what the DM reads that goes, and `too` what goes along with them: the `leaves` of along() in voice.js.
 * `letters` is how long the words are, for a job whose price goes by that: a number, or a
 * function of what the server says now, where it goes by a switch what is sent. And
 * `seconds` how long a sound is to be. `ask`
 * is another way to ask than the browser's own box, which cuts long words short.
 *
 * `rung` is another rung for this one press: `send` hands the same one to
 * generateText. A press dearer than the DM's limit for one is asked about a
 * second time, when the server says so.
 */
export async function onTerms(job, send, { how = null, shown = null, words = '', too = '', always = false, letters = 0, seconds = 0, rung = null, ask: asking = null } = {}) {
  let ask = always;
  for (let i = 0; i < 4; i += 1) {
    const before = cached;
    forget();
    const caps = await capabilities();
    if (!caps.available) return { ok: false, reason: 'The app did not answer, so nothing was sent.' };
    // The same answer again is the same object, so that no screen is drawn for nothing.
    if (JSON.stringify(before) === JSON.stringify(caps)) cached = before;
    let deal = dealFor(caps, job, how);
    const long = typeof letters === 'function' ? letters(caps) : letters;
    if (rung || (deal?.paid && (long || seconds))) {
      try {
        const query = new URLSearchParams({ ...(long ? { letters: long } : {}), ...(seconds ? { seconds } : {}), ...(rung ? { rung } : {}) });
        const res = await fetch(`${serverBase()}/api/providers?${query}`, { headers: authHeaders() });
        const said = await res.json();
        deal = dealFor(said, job, how);
        if (rung && said.willDo?.[job]?.refusal) return { ok: false, reason: said.willDo[job].refusal };
      } catch { deal = null; }
      if (!deal) return { ok: false, reason: 'The app did not give a price, so nothing was sent.' };
    }
    if (goesOut(deal) && (ask || !same(deal, shown))) {
      const yes = asking ? await asking(deal)
        : window.confirm(`These words go to ${dealName(deal)}:\n\n${words}\n\n${too ? `With them goes ${too.replace(/^, and /, '')}.\n\n` : ''}${costWords(deal)}${dealNotes(deal) ? `\n\n${dealNotes(deal)}\n\n` : ' '}Send them?`);
      if (!yes) {
        return { ok: false, reason: 'Nothing was sent.' };
      }
    }
    let r = await send(terms(deal), deal);
    if (r.askTwice) {
      if (!window.confirm(`${r.reason}\n\nSend it all the same?`)) return { ok: false, reason: 'Nothing was sent.' };
      r = await send({ ...terms(deal), twice: { cents: r.cents ?? null } }, deal);
    }
    if (!r.askAgain) return { ...r, deal };
    ask = true;
  }
  return { ok: false, reason: 'Who does this keeps changing, so nothing was sent.' };
}

/** The smallest use of a key there is. OpenRouter's costs nothing. */
export async function tryKey(service) {
  forget();
  const deal = (await capabilities()).tries?.[service];
  if (deal?.refusal) return { ok: false, reason: deal.refusal };
  const agreed = terms(deal);
  if (service === 'freesound') return searchSounds({ query: 'rain', limit: 1, capability: 'sound_test', agreed });
  if (service === 'elevenlabs') return generateSound({ prompt: 'one short knock on wood', seconds: 0.5, capability: 'sound_test', agreed });
  return generateText({
    agreed, provider: service, maxTokens: 60, capability: 'connector_test',
    prompt: 'In one sentence, describe a rain-soaked harbour town at dusk. Do not mention rules or dice.',
  });
}

/* ------------------------------------------------------------------ */
/* text                                                                */
/* ------------------------------------------------------------------ */

/**
 * Ask for prose.
 *
 * Used for NPC dialogue, room description, and rewriting a generated rumour in
 * a particular voice. Always presented to the DM as a DRAFT to edit - a
 * language model is a fast writer, not an authority on anybody's campaign, and
 * the UI never substitutes its output for a rules answer.
 */
export async function generateText({
  prompt, system = null, provider = null, maxTokens = 400, temperature = 0.9,
  capability = null, agreed = undefined, rung = undefined, form = undefined, samples = undefined,
} = {}) {
  if (!prompt || !String(prompt).trim()) {
    return { ok: false, reason: 'nothing to write about' };
  }
  // `capability` names the catalogue row being bought. The server uses it for
  // two things a caller cannot be trusted to get right on its own: whether
  // this text may leave the machine at all, and what the spend is recorded
  // against. Naming none is allowed - that is a transport probe and carries
  // nothing of the user's. Naming one that is not in the catalogue is refused
  // by the server, because otherwise a typo would pick the privacy policy.
  return call('/api/llm', {
    prompt, system, provider, maxTokens, temperature, capability, agreed, rung, form,
    // Passages of the DM's book, in a field of their own: the server says whether they go.
    samples,
  }, { timeout: 130000 });     // longer than the server waits: an answer is paid for
}

/* ------------------------------------------------------------------ */
/* images                                                              */
/* ------------------------------------------------------------------ */

/**
 * Ask for a picture.
 *
 * Drawn by a LOCAL Stable Diffusion unless the DM chose a paid service for the
 * job in Settings. The server holds to that: an image API is the easiest way
 * to spend real money by accident, so no call can ask for one by itself.
 */
export async function generateImage({
  prompt, provider = null, size = '512x512', capability = null, agreed = undefined, book = undefined,
} = {}) {
  if (!prompt || !String(prompt).trim()) {
    return { ok: false, reason: 'nothing to draw' };
  }
  return call('/api/image', { prompt, provider, size, capability, agreed, book }, { timeout: 180000 });
}

/* ------------------------------------------------------------------ */
/* sound                                                               */
/* ------------------------------------------------------------------ */

/** Search a CC-licensed sound library. Attribution comes back with the result. */
export async function searchSounds({ query, limit = 8, capability = null, agreed = undefined } = {}) {
  if (!query || !String(query).trim()) {
    return { ok: false, reason: 'nothing to search for' };
  }
  return call('/api/sfx/search', { query, limit, capability, agreed }, { timeout: 30000 });
}

/** Generate a sound effect from a description. `book`, here and for a picture: the words came out of the DM's book, and the server lets them out with that switch alone. */
export async function generateSound({ prompt, seconds = 4, influence = undefined, loop = undefined, capability = null, agreed = undefined, book = undefined } = {}) {
  if (!prompt || !String(prompt).trim()) {
    return { ok: false, reason: 'nothing to make a sound of' };
  }
  return call('/api/sfx/generate', { prompt, seconds, influence, loop, capability, agreed, book }, { timeout: 130000 });
}

/* ------------------------------------------------------------------ */
/* local ambience - no key, no network, no provider                    */
/* ------------------------------------------------------------------ */

/**
 * Ambient beds, synthesised in the browser: core/beds.js makes them, and is
 * fetched when the first one is played.
 *
 * Deliberately not a connector: no key, no request, no cost, works on a train.
 * `gain` is what makes them about as loud as each other to the ear.
 */
export const BEDS = {
  rain: { label: 'Rain', gain: 0.24 },
  wind: { label: 'Wind', gain: 0.155 },
  tavern: { label: 'Tavern murmur', gain: 0.4 },
  cave: { label: 'Cave drip', gain: 0.48 },
  fire: { label: 'Fireside', gain: 0.4 },
  sea: { label: 'Sea', gain: 0.22 },
};

/** Beds the browser does not make: there when the DM has a recording (tools/soundpack.py). */
export const OWN_BEDS = {
  forest: { label: 'Forest' }, 'forest-night': { label: 'Forest at night' }, swamp: { label: 'Swamp' }, town: { label: 'Town' },
  underground: { label: 'Underground' }, desert: { label: 'Desert' }, snow: { label: 'Snow' }, graveyard: { label: 'Graveyard' },
  'other-plane': { label: 'Another plane' }, battle: { label: 'Battle' },
  storm: { label: 'Storm' }, ship: { label: 'On a ship' }, temple: { label: 'Temple' }, dungeon: { label: 'Dungeon' },
};
/** The beds there are to choose from here, as { id: { label } }. */
export const bedsHere = () => ({ ...BEDS, ...Object.fromEntries(Object.entries(OWN_BEDS).filter(([id]) => sfx.own(id))) });

let playing = null;

/** `ready` in the answer says later whether it really plays: { ok, reason }. */
export function playBed(id, { volume = 1 } = {}) {
  const bed = BEDS[id] || (sfx.own(id) && OWN_BEDS[id]);
  if (!bed) return { ok: false, reason: `no bed called "${id}"` };
  stopBed();
  // The core owns the context and the master gain. A bed tap is its own
  // user gesture, so this is also the unlock - and beds are deliberately
  // NOT gated by the sound-effects switch: tapping one is the opt-in.
  const ctx = audio.unlock();
  if (!ctx) return { ok: false, reason: 'this browser has no Web Audio' };
  const mine = { id, stop: null };
  playing = mine;
  const made = () => import('./beds.js').then((beds) => {
    // Stopped or changed while it was fetched: only the last one asked for plays.
    if (playing === mine) mine.stop = beds.startBed(ctx, audio.master(), id, { gain: bed.gain * volume });
    return { ok: true };
  });
  // A recording of the DM's own comes first, and one that is broken leaves the made one.
  const recorded = () => import('./ownbeds.js').then((beds) => beds.loadBed(ctx, id)).then((buf) => {
    if (playing === mine) mine.stop = buf.start(audio.master(), volume);
    return { ok: true };
  });
  const ready = (sfx.own(id) ? recorded().catch((err) => { if (!BEDS[id]) throw err; return made(); }) : made()).catch(() => {
    if (playing === mine) playing = null;
    return { ok: false, reason: `${bed.label} could not be played. Try again.` };
  });
  return { ok: true, id, label: bed.label, ready };
}

const LAND_BEDS = { forest: 'forest', swamp: 'swamp', desert: 'desert', arctic: 'snow', urban: 'town', grave: 'graveyard', planar: 'other-plane' };

export function stopBed() {
  const was = playing;
  playing = null;
  was?.stop?.();
}

export function nowPlaying() { return playing?.id || null; }

/**
 * Which bed suits a day's sky, or null when none does. Pure; the Deck's
 * weather is the input (core/weather.js: precip, wind, terrain). OFFERED,
 * never auto-played - the Stage shows one chip and the DM decides.
 */
export function bedForSky(sky, has = sfx.own) {
  if (!sky) return null;
  if (['downpour', 'rain', 'drizzle'].includes(sky.precip)) return 'rain';
  if (sky.wind === 'gale') return 'wind';
  if (sky.terrain === 'coast') return 'sea';
  if (sky.terrain === 'underdark' || sky.terrain === 'cave') return has('underground') && sky.terrain === 'underdark' ? 'underground' : 'cave';
  const own = sky.precip === 'snow' ? 'snow' : LAND_BEDS[sky.terrain];
  return own && has(own) ? own : null;
}
