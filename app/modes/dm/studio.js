/**
 * "Art, voices and sounds", on Campaign: one press that has everything made
 * that the campaign can have and lacks. Faces, places, monsters and maps; what
 * the book reads aloud, told by a narrator; lines for its people; the sounds
 * of its scenes, and the app's own lines and sounds that suit it.
 *
 * A model writes the words first (core/studio.js says what it is asked). Then
 * a picture service draws and ElevenLabs speaks, one thing after the other. It
 * only fills what is empty, each thing is saved as it comes, and the next press
 * goes on where this one ended.
 *
 * MONEY. The DM sees the sum and what goes to whom, and says yes once to all of
 * it. Nothing past that sum is asked for, and every request is still held
 * against the limits by the server. WORDS out of the book go to a service only
 * with the DM's switch for books: without it a picture is asked for by name.
 */

import { el, keeping, toast } from '../../core/store.js';
import { authHeaders, changeRecord, serverBase } from '../../core/db.js';
import * as audio from '../../core/audio.js';
import * as sfx from '../../core/sfx.js';
import { addMap, listMaps } from '../../core/campaign.js';
import { changePage, hasPicture } from '../../core/pages.js';
import { chapterOf } from '../../core/screen.js';
import { putPicture, thingsOf } from '../../core/scene-things.js';
import { squared } from '../../core/portraits.js';
import { lookWords } from '../../core/book-voice.js';
import { capabilities, dealFor, dealName, generateImage, generateSound, generateText, goesOut, inCents, lettersIn, onTerms, spendSummary } from '../../core/providers.js';
import { sceneMap } from '../../core/living-map.js';
import { isWhole, layAsk, lookAt, markOfPage, rowsOf } from '../../core/lay.js';
import { GROUPS, LOOK, PICTURES, SPOKEN, aloudId, batches, creditsFor, entriesOf, isOld, jobsOf, lineIdOf, pictureAsk, planned, soundIdOf, studioAsk, studioFrom, sumOf, unwritten } from '../../core/studio.js';
import { measure } from '../settings/sounds.js';
import { linesAre, playLine, playingNow, readLines, soundsLike } from './lines.js';
import { asPlayed, madeAre, openMade, readMade } from './made-here.js';
import { nameOf as likeOf } from './screen-things.js';
import { goTo } from './shared.js';
import { JOB as LAYER, TOKENS as LAY_TOKENS, ideaFrom, putIdea } from './lay-ask.js';
import { openMapRoom } from './map-room.js';
import { area, box, btn, fine, fold, line, pick } from './screen-parts.js';

const WRITER = 'campaign_studio';
const PAGE_EDGE = 768;             // a place is looked at large, a face is not
const count = (n) => n.toLocaleString('en-US');
const many = (n, one, more = `${one}s`) => `${count(n)} ${n === 1 ? one : more}`;

let at = null;                     // what is known of the campaign that is open, see fresh()
let going = null;                  // { at, done, of, stop, now } while it runs. It goes on when another tab is opened
let saving = Promise.resolve(true);  // the words that were typed last, on their way. Nothing is made before they are in
let latest = null;                 // the screen as it was drawn last
let host = null;

const fresh = (id) => ({ id, made: {}, plan: {}, maps: [], caps: null, desk: null, deskWhy: '', speakers: {}, lacking: [], sounds: {}, spend: null, read: false, trouble: '', ended: '',
  scope: 'all', off: new Set(), open: '', done: new Set() });

async function ask(path, body = null) {
  const res = await fetch(`${serverBase()}${path}`, { headers: { 'Content-Type': 'application/json', ...authHeaders() }, ...(body ? { method: 'POST', body: JSON.stringify(body) } : {}) });
  const said = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(said.error || `The server said ${res.status}.`);
  return said;
}

/** What is typed and where the keyboard is stay as they are. */
let pressed = false;               // a button that is drawn anew between down and up is never pressed
let owed = false;
addEventListener('pointerdown', (e) => { pressed = Boolean(host?.contains(e.target)); }, true);
// Not every browser sends the end of a press on a list that opens over the page.
for (const up of ['pointerup', 'pointercancel', 'change', 'blur']) addEventListener(up, () => { pressed = false; if (owed) setTimeout(paint); }, true);
const paint = () => { owed = pressed; if (pressed) return; const old = host; if (old?.isConnected) keeping(old, () => old.replaceChildren(...studioBox(latest, old).childNodes)); };

/* ------------------------------------------------------------------ */
/* what there is                                                       */
/* ------------------------------------------------------------------ */

/** Read all that the sum needs. Nobody is asked to make anything. */
async function look(mine, campaign) {
  mine.trouble = '';
  try {
    const [got, maps, caps, book, prompts, own, spend] = await Promise.all([readMade(mine.id), listMaps(campaign), capabilities({ refresh: true }), readLines(),
      fetch('./data/sound-prompts.json').then((r) => r.json()), ask('/api/sounds'), spendSummary()]);
    Object.assign(mine, { ...got, maps: maps.map((m) => m.name), caps, spend, speakers: Object.fromEntries(Object.entries(book.book.speakers).map(([id, s]) => [id, s.label])) });
    sfx.packIs(own.sounds);
    mine.sounds = Object.fromEntries(Object.entries(prompts.sounds).filter(([id]) => !own.sounds?.[id]));
    await credits(mine);
  } catch (err) { mine.trouble = err.message || String(err); }
  mine.read = true;
  paint();
}

/** The voices and what the DM's plan has left. Without a key there is nothing to ask. */
async function credits(mine) {
  mine.desk = null;
  if (!mine.caps?.providers?.elevenlabs?.configured) { mine.deskWhy = 'This needs an ElevenLabs key.'; return; }
  try {
    mine.desk = await ask('/api/lines/desk');
    mine.lacking = mine.desk.missing || [];
    mine.deskWhy = '';
  } catch (err) { mine.deskWhy = err.message; }
}

const jobOf = (job) => (job.entry?.kind === 'person' ? 'npc_portrait' : job.entry?.kind === 'map' ? 'dm_scene_map' : 'dm_scene_picture');
/** Who does this one, or null. Without a choice it is the program on this computer, and that one may not be running. */
function dealOf(mine, job) {
  if (job.what === 'lay') return dealFor(mine.caps, LAYER);
  if (job.what === 'picture') {
    const d = dealFor(mine.caps, jobOf(job));
    return d && mine.caps?.providers?.[d.service]?.configured !== false ? d : null;
  }
  return dealFor(mine.caps, 'table_sfx', 'make');
}
const writerOf = (mine) => dealFor(mine.caps, WRITER);
const booksOut = (mine) => mine.caps?.booksAway === true;

/** In cents, or null where nobody gives a price. That of a sound goes by its length. */
function priceOf(mine, job) {
  const d = dealOf(mine, job);
  if (!d) return 0;
  if (job.what === 'lay') return typeof d.cents === 'number' ? d.cents * Math.max(1, job.letters / 3 / (mine.caps.capabilities?.find((c) => c.id === LAYER)?.est?.inTokens || 1800)) : d.cents;
  return job.what === 'picture' ? d.cents : d.cents === null ? null : (d.cents / 4) * job.seconds;
}

/** Why none of this kind can be made now, or ''. */
function whyNot(mine, group, jobs) {
  if (group === 'lay') return dealOf(mine, { what: 'lay' }) ? '' : mine.caps?.willDo?.[LAYER]?.refusal || 'Nobody is set up who may read your book. The app has read what it can by itself.';
  if (PICTURES.includes(group)) {
    return jobs.some((j) => dealOf(mine, j)) ? '' : 'Nobody draws yet. Start Stable Diffusion on this computer, or choose a service for pictures in Settings.';
  }
  if (SPOKEN.includes(group) && !mine.desk) return mine.deskWhy;
  if (['sounds', 'app'].includes(group) && !dealOf(mine, { what: 'sound' })) return mine.caps?.willDo?.table_sfx?.make?.refusal || 'This needs an ElevenLabs key.';
  if (['aloud', 'lines', 'sounds'].includes(group) && !booksOut(mine)) return 'These words come out of your campaign, so they stay here until you let a service read parts of your books: Settings, under Helpers.';
  return '';
}

/** What a picture is asked for with, or '' when nothing of it may go. */
function wordsFor(mine, S, job, mood = '') {
  const e = job.entry;
  return pictureAsk(e, mine.plan, { own: mayTell(mine, job), mood, like: e.thing ? likeOf(S, e.thing) : '' });
}
const mayTell = (mine, job) => booksOut(mine) || !goesOut(dealOf(mine, job));

const scopePages = (scope, S) => (scope === 'all' ? null : S.scenes.filter((p) => chapterOf(S.scenes, p.id)?.id === scope));
function scenesOf(scope, S) {
  if (scope === 'all') return null;
  const inside = S.scenes.filter((p) => chapterOf(S.scenes, p.id)?.id === scope);
  return inside.length ? inside.flatMap((p) => [p, ...(p.joined || [])]) : null;
}
/** Each scene with its map: what the app read of it, what waits for the DM, and the question for a model when something is open. */
const mapsRead = new Map();
function mapsOf(S, scope) {
  return (scopePages(scope, S) || S.scenes).map((page) => {
    const key = `${S.campaign.id}/${page.id}`;
    const was = mapsRead.get(key);
    const stamp = `${page.updatedAt || ''}|${page.parts?.length}|${S.people.length}`;
    if (was?.stamp === stamp) return was;
    const map = sceneMap({ page, monsters: new Map((S.ctx?.monsters || []).map((m) => [m.id, m])), people: S.people });
    const ask = layAsk(page, map);
    const rows = rowsOf(page, map);
    const now = { stamp, page, sized: Object.values(lookAt(page, map).rooms).some((r) => r.w !== null && r.h !== null), waits: rows.filter((r) => r.said && (r.kind !== 'room' || isWhole(r))).length,
      fights: map.things.some((t) => t.kind === 'foe'), ask: ask && page.layIdea?.of !== markOfPage(page) ? ask : null };
    mapsRead.set(key, now);
    return now;
  });
}
const layJobs = (S, scope) => mapsOf(S, scope).filter((m) => m.ask).map(({ page, ask: q }) => ({ id: `lay:${page.id}`, group: 'lay', what: 'lay', name: page.name || 'No name', page, letters: lettersIn(q.system + q.prompt), ask: q }));

function listOf(mine, S, scope = mine.scope) {
  const entries = entriesOf({ people: S.people, pages: S.pages, scenes: scenesOf(scope, S) });
  // The maps are first: they cost least, and a press that ends at a limit has done them.
  const jobs = [...layJobs(S, scope), ...jobsOf({ entries, plan: mine.plan, made: mine.made, maps: mine.maps, writes: Boolean(writerOf(mine)), desk: mine.desk, lines: mine.lacking, sounds: mine.sounds,
    soundsLike: (p) => soundsLike({ name: p.name, role: p.role, about: (p.notes || []).slice(0, 4).join(' ') }) })].filter((j) => !mine.done.has(j.id) && (j.what !== 'picture' || wordsFor(mine, S, j)));
  return { entries, jobs, groups: Object.keys(GROUPS).map((id) => ({ id, jobs: jobs.filter((j) => j.group === id) })) };
}
/** What one press would do: what is ticked and can be made. */
const wanted = (mine, { groups }) => groups.filter((g) => g.jobs.length && !mine.off.has(g.id) && !whyNot(mine, g.id, g.jobs)).flatMap((g) => g.jobs.filter((j) => j.what !== 'picture' || dealOf(mine, j)));

/** The entries whose words are still to be written for what is ticked. */
const toWrite = (mine, entries, jobs) => {
  if (!writerOf(mine)) return [];
  const keys = new Set(jobs.filter((j) => j.guess).map((j) => j.entry.key));
  return unwritten(entries, mine.plan).filter((e) => keys.has(e.key));
};

/** { n, credits, cents }, the writing counted in. */
function sumFor(mine, entries, jobs) {
  const sum = sumOf(jobs, (j) => priceOf(mine, j));
  const words = writeSum(mine, toWrite(mine, entries, jobs)).cents;
  return { ...sum, cents: sum.cents === null || words === null ? null : sum.cents + words };
}
/** What the writing costs. The price shown is for words of the usual length, and the server counts a longer one as plan() in tools/connectors.py does. */
function writeSum(mine, writes) {
  const d = writerOf(mine);
  if (!writes.length || d?.cents === 0) return { cents: 0 };
  if (typeof d?.cents !== 'number') return { cents: null };
  const usual = mine.caps.capabilities?.find((c) => c.id === WRITER)?.est?.inTokens || 2500;
  return { cents: batches(writes).reduce((n, b) => { const { system, prompt } = studioAsk(b, { speakers: mine.speakers, about: nameOf(latest) }); return n + d.cents * Math.max(1, lettersIn(system + prompt) / 3 / usual); }, 0) };
}
const nameOf = (S) => S.root?.name || S.campaign.name || '';
/** "about $1.20 and 3,400 ElevenLabs credits" */
const costs = ({ cents, credits: c }) => [cents === 0 && c ? '' : inCents(cents), c ? `${count(c)} ElevenLabs credits` : ''].filter(Boolean).join(' and ');

/** A price is what such a thing usually costs, and words are counted before they are written. So there is some room above the sum, and there it ends. */
const ceiling = (sum) => ({ cents: sum.cents === null ? null : sum.cents ? sum.cents * 1.2 + 1 : 0, credits: Math.ceil(sum.credits * 1.2) });

/* ------------------------------------------------------------------ */
/* making it                                                           */
/* ------------------------------------------------------------------ */

class Stop extends Error {}
const SAID = 'That is all you said yes to. Press again for the rest.';

/**
 * Ask a service for one thing, on what the DM said yes to for the whole run: the
 * same service and model as shown, and no more money. They are not asked again
 * for each, so a dear one is answered for here as well (`twice` in tools/spend.py).
 */
async function buy(run, capability, shown, send, more = {}) {
  let paid = 0;
  let why = '';
  const r = await onTerms(capability, (agreed, deal) => { paid = deal?.cents || 0; return send(agreed && { ...agreed, twice: { cents: agreed.cents } }); }, { ...more, always: true, ask: (deal) => {
    if (deal.service !== shown?.service || deal.model !== shown?.model) why = 'Who does this was changed meanwhile, so it stopped.';
    else if (deal.cents === null ? run.cents !== null : run.cents !== null && run.spent + deal.cents > run.cents + 0.01) why = SAID;
    return !why;
  } });
  if (why) throw new Stop(why);
  // What it really took, where the ledger knows.
  const really = r.spend?.cents;
  run.spent += typeof really === 'number' ? really : r.ok ? paid : 0;
  // A limit, a key that is gone, a price that changed: the next one would hear the same.
  if (!r.ok && (r.status === 402 || r.status === 403 || r.askAgain || r.askTwice)) throw new Stop(r.reason);
  if (!r.ok) throw new Error(r.reason || 'No answer came.');
  return r;
}

async function savePlan(mine, change) {
  // What came was paid for: when another window saved first, its plan is taken and this is put on it.
  for (let i = 0; ; i += 1) {
    const next = change(mine.plan);
    try { mine.plan = (await ask('/api/studio/plan', { campaign: mine.id, plan: next, was: mine.plan.stamp ?? null })).plan; return; } catch (err) {
      if (i) throw err;
      mine.plan = (await readMade(mine.id)).plan;
    }
  }
}

async function write(run, batch) {
  const { mine } = run;
  const { system, prompt, ids } = studioAsk(batch, { speakers: mine.speakers, about: run.name });
  const got = await buy(run, WRITER, writerOf(mine), (agreed) => generateText({ capability: WRITER, prompt, system, agreed, form: 'studio', maxTokens: 2000, temperature: 0.8 }), { letters: lettersIn(system + prompt) });
  const items = studioFrom(got.text, ids, mine.speakers);
  if (!Object.keys(items).length) throw new Error('What was written could not be used.');
  await savePlan(mine, (plan) => ({ ...plan, items: { ...items, ...(plan.items || {}) } }));
}

async function draw(run, job) {
  const { mine } = run;
  const e = job.entry;
  const capability = jobOf(job);
  const deal = dealOf(mine, job);
  const own = mayTell(mine, job);
  const prompt = wordsFor(mine, run.S, job, lookWords(run.voice, capability));
  if (!prompt) throw new Error('without the switch for books there are no words for it that may go.');
  const got = await buy(run, capability, deal, (agreed) => generateImage({ capability, prompt, agreed, book: own || undefined }));
  // Where somebody put a picture meanwhile, theirs stays: only "Draw it again" takes the place of one.
  if (e.kind === 'person') {
    const portrait = await squared(got.image);
    await changeRecord('npcs', e.record, (now) => (now.portrait && !job.again ? now : { ...now, portrait }));
  } else if (e.kind === 'map') {
    const img = new Image();
    img.src = got.image;
    await img.decode();
    await addMap(run.campaign, await listMaps(run.campaign), { name: e.name, image: got.image, w: img.naturalWidth, h: img.naturalHeight, shown: false });
    mine.maps.push(e.name);
  } else if (e.thing) {
    const picture = await squared(got.image);
    await run.write(e.record, (now) => (!job.again && thingsOf(now).find((t) => t.id === e.id)?.picture ? now : putPicture(now, e.id, picture)));
  } else {
    const picture = await squared(got.image, PAGE_EDGE);
    await run.write(e.record, (now) => (hasPicture(now) && !job.again ? now : { ...now, picture, ...(now.pictureWho ? {} : { pictureWho: 'dm' }) }));
  }
}

/** Where the things of one scene stand. It waits there for the DM: nothing on the map moves. */
async function lay(run, job) {
  const { system, prompt, asked } = job.ask;
  const since = Date.now();
  const got = await buy(run, LAYER, dealOf(run.mine, job), (agreed) => generateText({ capability: LAYER, system, prompt, agreed, form: 'lay', maxTokens: LAY_TOKENS, temperature: 0 }), { letters: job.letters });
  const idea = ideaFrom(got, asked, Date.now() - since);
  if (!idea) throw new Error('What was written could not be used.');
  await run.write(job.page, putIdea(idea));
}

const heard = (mine, said) => { mine.made = said.made; madeAre(mine.id, said.made); };
/** A voice out of the DM's ElevenLabs plan. The server reads what is left before each one. */
async function speak(run, job) {
  const { mine } = run;
  const { desk } = mine;
  if (run.used + job.credits > run.credits) throw new Stop(SAID);
  const speaker = job.line?.speaker || job.row.speaker;
  const voice = (desk.cast[speaker] || desk.cast.narrator)?.id;
  const terms = { credits: job.credits, voice, model: desk.model };
  try {
    const said = job.line ? await ask('/api/lines/make', { id: job.line.id, ...terms }) : await ask('/api/studio/say', { campaign: mine.id, id: job.id, row: job.row, ...terms });
    run.used += said.credits;
    desk.left = said.left;
    if (job.line) { linesAre(said.made); mine.lacking = mine.lacking.filter((l) => l.id !== job.line.id); } else heard(mine, said);
  } catch (err) {
    // What was refused here was not sent. Anything else may have been taken from the plan all the same.
    if (!/Nothing was sent|stay on this computer|not in your ElevenLabs/.test(err.message)) run.used += job.credits;
    if (/too few for this|could not be read|no ElevenLabs key/.test(err.message)) throw new Stop(err.message);
    throw err;
  }
}

async function sound(run, job) {
  const { mine } = run;
  const own = job.what === 'own';
  const about = own ? job.about : { ...job.sound, prompt: `${job.sound.words.replace(/[.\s]*$/, '')}. No music, no speech.`, influence: 0.5 };
  const loop = about.loop === true || undefined;
  const got = await buy(run, 'table_sfx', dealOf(mine, job), (agreed) => generateSound({ capability: 'table_sfx', prompt: about.prompt, seconds: job.seconds, influence: about.influence, loop, agreed, book: !own || undefined }), { how: 'make', seconds: job.seconds });
  const buf = await sfx.decode(run.ctx, await (await fetch(got.audio)).arrayBuffer());
  const fits = loop ? { volume: 1 } : measure(buf, own ? about.seconds : buf.duration);
  if (!fits) throw new Error('It came back silent.');
  if (own) {
    const said = await ask('/api/sounds/keep', { name: job.name, audio: got.audio, about: { ...fits, prompt: about.prompt, model: got.model || undefined, asked_seconds: job.seconds, prompt_influence: about.influence } });
    sfx.packIs(said.sounds);
    delete mine.sounds[job.name];
  } else heard(mine, await ask('/api/studio/keep', { campaign: mine.id, id: job.id, row: job.row, audio: got.audio }));
}

const DOES = { lay, picture: draw, say: speak, line: speak, sound, own: sound };
const MOST_BAD = 3;               // so many one after the other are no accident

/** What is asked before the first request. True when the DM says yes. */
function agreedTo(mine, { jobs, sum, writes, only }) {
  const to = new Map();
  const goes = (deal, what) => { if (goesOut(deal)) to.set(dealName(deal), [...(to.get(dealName(deal)) || []), what]); };
  if (writes) goes(writerOf(mine), 'the words of your people, scenes and things');
  if (jobs.some((j) => j.what === 'lay')) goes(dealOf(mine, { what: 'lay' }), 'the words of your scenes, to say where things stand');
  if (jobs.some((j) => j.what === 'picture')) for (const d of new Set(jobs.filter((j) => j.what === 'picture').map((j) => dealOf(mine, j)))) goes(d, booksOut(mine) ? 'what each picture shows' : 'the names for the pictures');
  if (jobs.some((j) => j.credits)) to.set('ElevenLabs', ['what is to be said']);
  if (jobs.some((j) => ['sound', 'own'].includes(j.what))) to.set('ElevenLabs', [...(to.get('ElevenLabs') || []), 'what each sound is']);
  if (!to.size) return true;
  return window.confirm([only ? 'Have the words written?' : `Have ${many(sum.n, 'thing')} made?`, `It costs ${costs(sum)}.${sum.cents === null ? ' One of the services gives no price.' : ` It stops before it comes to more than ${costs(ceiling(sum)).replace('about ', '')}.`}`,
    [...to].map(([who, what]) => `${who} gets ${[...new Set(what)].join(', and ')}.`).join('\n'),
    writes && !only ? 'You do not read the words before they go on to be drawn and said. To read them first, press "Only write the words".' : ''].filter(Boolean).join('\n\n'));
}

let asking = false;
/** `only`: the words alone. `one` gives one thing, from its own button, out of the words as they are then. */
async function start(S, { only = false, one = null } = {}) {
  const mine = at;
  if (going || asking || !mine?.read) return;
  const ctx = audio.unlock();                 // in the press itself, or a browser refuses. It measures the sounds
  asking = true;
  Object.assign(mine, { trouble: '', ended: '' });
  paint();
  try {
    // Who does what, and whether the book may go, as it is now: this page may have stood here for an hour.
    if (!await saving) { saving = Promise.resolve(true); toast('Your last words were not saved, so nothing was made. Change them again.', 'bad'); return; }
    const caps = await capabilities({ refresh: true });
    if (!caps.available) { mine.trouble = 'The app did not answer, so nothing was sent.'; return; }
    mine.caps = caps;
    await make(S, mine, ctx, { only, these: one && [one()].filter(Boolean) });
  } finally { asking = false; paint(); }
}

async function make(S, mine, ctx, { only, these }) {
  const { scope } = mine;                     // another chapter can be looked at meanwhile, and is not what was agreed to
  const { entries, jobs: all } = listOf(mine, S);
  const jobs = these || wanted(mine, listOf(mine, S));
  const writes = these ? [] : toWrite(mine, entries, jobs);
  const sum = only ? { n: 0, credits: 0, ...writeSum(mine, writes) } : sumFor(mine, entries, jobs);
  if (these ? !these.length : !(only ? writes.length : all.length && jobs.length)) return;
  if (!agreedTo(mine, { jobs: only ? [] : jobs, sum, writes: writes.length, only })) return;
  if (toSetUp(S.campaign) && !these) setUpDone(S).catch(() => {});
  const run = { mine, ctx, spent: 0, used: 0, ...ceiling(sum), S, campaign: S.campaign, name: nameOf(S), voice: S.campaign.voice, write: (page, fn) => changePage(page, fn) };
  const parts = batches(writes);
  const picked = new Set(jobs.map((j) => j.group));
  going = { at: mine, done: 0, of: parts.length + (only ? 0 : jobs.length), stop: false, now: '' };
  Object.assign(mine, { trouble: '', ended: '' });
  let made = 0;
  let bad = 0;
  const wrong = [];
  const step = async (words, does) => {
    going.now = words;
    paint();
    try { await does(); made += 1; bad = 0; } catch (err) {
      if (err instanceof Stop) throw err;
      wrong.push(`${words}: ${err.message || err}`);
      bad += 1;
      if (bad === MOST_BAD) throw new Stop(`${MOST_BAD} failed one after the other, so it stopped. The last one: ${err.message || err}`);
    }
    going.done += 1;
  };
  try {
    for (const part of parts) {
      if (going.stop) break;
      // One after the other: each is a purchase, and Stop is heard between them.
      // eslint-disable-next-line no-await-in-loop
      await step(`Writing for ${part.map((e) => e.name).join(', ')}`, () => write(run, part));
    }
    // Now the words are there, the list is a real one and no guess.
    const todo = only ? [] : these || (parts.length ? listOf(mine, S, scope).jobs.filter((j) => picked.has(j.group) && !j.guess && (j.what !== 'picture' || dealOf(mine, j))) : jobs.filter((j) => !j.guess));
    going.of = going.done + todo.length;
    for (const job of todo) {
      if (going.stop) break;
      // eslint-disable-next-line no-await-in-loop
      await step(`${{ lay: 'Reading', picture: 'Drawing', say: 'Recording', line: 'Recording' }[job.what] || 'Making the sound'} ${job.name}`, async () => { await DOES[job.what](run, job); mine.done.add(job.id); });
    }
  } catch (err) { mine.trouble = err.message || String(err); }
  const left = going.stop ? ' You stopped it.' : '';
  mine.ended = `${many(made, 'thing')} made.${left}${wrong.length ? ` ${many(wrong.length, 'did', 'did')} not work: ${wrong.slice(0, 3).join(' ')}${wrong.length > 3 ? ` And ${wrong.length - 3} more.` : ''} The next press tries them again.` : ''}`;
  toast(mine.trouble || mine.ended, mine.trouble ? 'bad' : 'ok');
  // Whatever becomes of the reading, it is over.
  try { await latest?.reread?.(); mine.spend = await spendSummary(); } catch (err) { console.error(err); }
  mine.done.clear();
  going = null;
  paint();
}

/* ------------------------------------------------------------------ */
/* how it is drawn                                                     */
/* ------------------------------------------------------------------ */

const toSettings = (words) => btn(words, () => goTo('settings/keys'), { keep: `studio:settings:${words}` });

/** Who writes the words, or what it takes that somebody does. */
function writerLine(mine) {
  const d = writerOf(mine);
  if (d) {
    const claude = d.service === 'anthropic';
    return fine(`${goesOut(d) ? `${dealName(d)} writes the words` : 'The model on this computer writes the words, for nothing'}: what each picture shows, what people say, and what is heard.${claude || !goesOut(d) && !mine.caps.providers?.anthropic?.configured ? '' : ' For Claude to do it, choose it for "Write what to draw, say and hear" in Settings.'}`);
  }
  const key = mine.caps?.providers?.anthropic?.configured;
  return el('div', { class: 'strip' }, el('span', { class: 'grow' }, !key ? 'For Claude to write the words, add an Anthropic key in Settings and let a service read parts of your books. Without that a picture is asked for by name alone.'
    : booksOut(mine) ? (mine.caps?.willDo?.[WRITER]?.refusal || 'Nobody writes the words yet.') : 'Claude may not read your campaign yet. Settings, under Helpers, has the switch. Without it a picture is asked for by name alone.'), toSettings('Open Settings'));
}

function groupRow(mine, g) {
  const why = whyNot(mine, g.id, g.jobs);
  const sum = sumOf(why ? [] : g.jobs, (j) => priceOf(mine, j));
  const guess = g.jobs.some((j) => j.guess && j.what !== 'picture');
  return el('li', { 'data-group': g.id }, el('label', { class: 'talk-tick grow' },
    el('input', { type: 'checkbox', checked: !why && !mine.off.has(g.id), disabled: Boolean(why || going) || null, 'data-keep': `studio:group:${g.id}`, onChange: (e) => { if (e.target.checked) mine.off.delete(g.id); else mine.off.add(g.id); paint(); } }),
    el('span', {}, el('strong', {}, GROUPS[g.id]), g.id === 'lay' ? ` ${many(g.jobs.length, 'scene')} to ask a model about` : ` ${guess ? 'about ' : ''}${count(g.jobs.length)} to make`, why ? el('span', { class: 'muted fine studio-why' }, why) : `, ${costs(sum)}`)));
}

/** What the app read of the maps by itself, and the maps that wait for the DM to sign off, by chapter. */
function mapsPart(mine, S) {
  const all = mapsOf(S, mine.scope);
  if (!all.length) return null;
  const wait = all.filter((m) => m.waits);
  const [sized, fights] = [all.filter((m) => m.sized).length, all.filter((m) => m.fights).length];
  const by = new Map();
  for (const m of wait) { const c = chapterOf(S.scenes, m.page.id); by.set(c?.id || '', [...(by.get(c?.id || '') || []), m]); }
  const open = (m) => el('li', {}, btn(`${m.page.name || 'No name'} (${m.waits})`, () => openMapRoom(latest, m.page.id, 'lay'), { keep: `studio:map:${m.page.id}`, name: `Look over the map of ${m.page.name || 'a scene'}` }));
  return [fine(`The app reads room sizes by itself, free: it found some in ${count(sized)} of ${many(all.length, 'scene')}.${fights ? ` In ${many(fights, 'scene')} there is a fight, and it starts where the map has each side.` : ''}`),
    wait.length ? fold('studio-maps', `${many(wait.length, 'map waits', 'maps wait')} for you to look over`, [fine('Nothing on a map changes before you keep it there.'),
      ...[...by].map(([id, list]) => el('div', {}, id && by.size > 1 ? el('strong', {}, S.scenes.find((p) => p.id === id)?.name || '') : null, el('ul', { class: 'studio-maps' }, list.map(open))))]) : null];
}

/** The words of one entry, to change, and what was made of them. */
function editor(mine, S, entries) {
  const have = entries.filter((e) => e.kind !== 'map');
  if (!have.length) return null;
  const e = have.find((x) => x.key === mine.open) || null;
  const it = e && planned(mine.plan, e);
  const keep = (fn) => { saving = saving.then(() => savePlan(mine, fn)).then(() => { paint(); return true; }, (err) => { toast(`Not saved: ${err.message}`, 'bad'); return false; }); };
  const change = (patch) => keep((plan) => ({ ...plan, items: { ...(plan.items || {}), [e.key]: { ...((plan.items || {})[e.key] || {}), ...patch } } }));
  // Saved when the field is left: each save is the whole plan.
  const text = (key, label, value, save, long) => { const f = area(`studio:${e.key}:${key}`, label, value, () => {}, long); if (long < 500) f.querySelector('textarea').rows = 2; f.querySelector('textarea').addEventListener('change', (ev) => save(ev.target.value.trim())); return f; };
  /** `now` gives the job again when it is pressed: its words may have been typed a moment ago. */
  const one = (job, words, now = () => job) => btn(words, () => start(S, { one: now }), { off: Boolean(going || asking), keep: `studio:one:${job.id}`, name: `${words}: ${job.name}` });
  const play = (id) => (mine.made[id] ? btn(playingNow() === id ? 'Stop' : 'Play', () => playLine(id, asPlayed(mine.id, id, mine.made[id])), { keep: `studio:hear:${id}`, name: `Play ${mine.made[id].name || ''}` }) : null);
  const out = (id) => (mine.made[id] ? btn('Take it out', async () => {
    try { heard(mine, await ask('/api/studio/drop', { campaign: mine.id, id })); } catch (err) { toast(err.message, 'bad'); }
    paint();
  }, { off: Boolean(going), keep: `studio:out:${id}`, name: `Take out ${mine.made[id].name || 'the recording'}` }) : null);
  const rows = [];
  if (e) {
    const pic = { id: `picture:${e.key}`, group: 'people', what: 'picture', name: e.name, entry: e, again: e.has };
    const deal = dealOf(mine, pic);
    rows.push(isOld(mine.plan, e) ? fine('What stands there has changed since these words were written.') : null,
      text('picture', 'What the picture shows', it?.picture || '', (v) => change({ picture: v }), 900),
      el('div', { class: 'btnrow' }, deal ? one(pic, `${e.has ? 'Draw it again' : 'Draw it'} (${inCents(deal.cents)})`) : fine('Nobody draws yet.')));
    const speech = mine.desk && booksOut(mine);
    const told = (id, row) => ({ id, group: 'lines', what: 'say', name: row.name, entry: e, row, credits: creditsFor(row.text, mine.desk) });
    const say = (id, row, now) => (speech ? one(told(id, row), `${mine.made[id] ? 'Record it again' : 'Record it'} (${creditsFor(row.text, mine.desk)} credits)`, now) : null);
    if (e.kind === 'person') {
      const speaker = it?.speaker || soundsLike({ name: e.name, role: e.record.role, about: (e.record.notes || []).slice(0, 4).join(' ') });
      const lines = it?.lines || [];
      rows.push(pick(`studio:${e.key}:speaker`, 'Whose voice', Object.entries(mine.speakers).filter(([id]) => id !== 'narrator'), speaker, (v) => change({ speaker: v })));
      [...lines, ''].slice(0, 6).forEach((l, i) => {
        const id = lineIdOf(e, l);
        rows.push(text(`line:${i}`, l ? `Line ${i + 1}` : 'Another line', l, (v) => change({ lines: [...lines.slice(0, i), v, ...lines.slice(i + 1)].filter(Boolean) }), 300),
          l ? el('div', { class: 'btnrow' }, play(id), say(id, { text: l, name: e.name, person: e.id, speaker }, () => { const now = planned(mine.plan, e); const t = now?.lines?.length >= lines.length && now.lines[i]; return t ? told(lineIdOf(e, t), { text: t, name: e.name, person: e.id, speaker: now.speaker || speaker }) : null; }), out(id)) : null);
      });
    }
    for (const a of e.aloud || []) {
      const id = aloudId(a);
      rows.push(el('div', { class: 'scr-aloud' }, a.text), el('div', { class: 'btnrow' }, play(id), say(id, { text: a.text, name: e.name, page: e.id, speaker: 'narrator' }), out(id)));
    }
    (it?.sounds || []).forEach((s, i, all) => {
      const id = soundIdOf(e, s);
      const asJob = (x) => ({ id: soundIdOf(e, x), group: 'sounds', what: 'sound', name: x.name, entry: e, seconds: x.seconds, sound: x, row: { text: x.words, name: x.name, page: e.id, loop: x.loop === true } });
      const job = asJob(s);
      const price = priceOf(mine, job);
      rows.push(text(`sound:${i}`, `${s.name}, ${s.seconds} seconds${s.loop ? ', goes on' : ''}`, s.words, (v) => change({ sounds: v ? all.map((x, n) => (n === i ? { ...x, words: v } : x)) : all.filter((x) => x !== s) }), 400),
        el('div', { class: 'btnrow' }, play(id), dealOf(mine, job) && booksOut(mine) ? one(job, `${mine.made[id] ? 'Make it again' : 'Make it'} (${inCents(price)})`, () => { const now = planned(mine.plan, e)?.sounds; const x = now?.length === all.length && now[i]; return x ? asJob(x) : null; }) : null, out(id)));
    });
  }
  const mark = (x) => (planned(mine.plan, x) ? '' : ' (no words yet)');
  return fold('studio-words', 'Read or change the words', [
    (() => { const f = line('studio:look', 'How all pictures look', typeof mine.plan.look === 'string' ? mine.plan.look : LOOK, () => {}, { long: 300 }); f.querySelector('input').addEventListener('change', (ev) => { const look = ev.target.value.trim(); keep((plan) => ({ ...plan, look })); }); return f; })(),
    pick('studio:entry', 'Whose words', [['', 'Pick one'], ...have.map((x) => [x.key, `${x.name}${mark(x)}`])], e?.key || '', (v) => { mine.open = v; paint(); }), ...rows], Boolean(mine.open));
}

/** Was it begun from a book, and the DM has neither had it made nor put it away? */
export const toSetUp = (campaign) => campaign?.screen?.setup === true;
export const setUpDone = (S) => S.save((c) => { const { setup, ...rest } = c.screen || {}; c.screen = rest; });

/** The part of Campaign. `S` is the screen as it stands. */
export function studioBox(S, into = null) {
  latest = S;
  const { campaign } = S;
  if (at?.id !== campaign.id) { at = going?.at.id === campaign.id ? going.at : fresh(campaign.id); openMade(campaign.id); if (!at.read) look(at, campaign); }
  const mine = at;
  const made = box(toSetUp(campaign) ? 'Set up the campaign' : 'Art, voices and sounds', ...inside(mine, S));
  host = into || made;
  made.setAttribute('data-studio', '');
  // Play becomes Stop here as well, when a line begins or ends.
  made.setAttribute('data-lines', '');
  made.paint = paint;
  return made;
}

function inside(mine, S) {
  const intro = fine('Everything your campaign can show and play, made in one go: faces, places, monsters and maps, the book read aloud, lines for its people and the sounds of its scenes. Only what is missing is made, and each thing is saved as it comes.');
  if (!mine.read) return [intro, fine('Counting what there is...')];
  const list = listOf(mine, S);
  const jobs = wanted(mine, list);
  const sum = sumFor(mine, list.entries, jobs);
  const writes = toWrite(mine, list.entries, jobs);
  const tops = [...new Set(S.scenes.map((p) => chapterOf(S.scenes, p.id)).filter(Boolean))];
  const limits = mine.spend?.limits;
  const room = limits ? limits.eveningCents - limits.eveningSpent : Infinity;
  const run = going;
  const all = `(${many(jobs.length, 'thing')}, ${costs(sum)})`;
  const words = `(${inCents(writeSum(mine, writes).cents)})`;
  return [intro, ...(mapsPart(mine, S) || []),
    writerLine(mine),
    tops.length > 1 ? pick('studio:scope', 'For', [['all', 'The whole campaign'], ...tops.map((p) => [p.id, p.name || 'No name'])], mine.scope, (v) => { mine.scope = v; paint(); }) : null,
    list.jobs.length ? el('ul', { class: 'studio-groups', 'aria-label': 'What can be made' }, list.groups.filter((g) => g.jobs.length).map((g) => groupRow(mine, g))) : fine('Nothing is missing.'),
    mine.desk ? fine(`${count(mine.desk.left)} ElevenLabs credits are left in your plan.${sum.credits > mine.desk.left ? ' That is too few for all of it: it stops when they are used up.' : ''}`) : null,
    sum.cents === null ? fine('One of the services gives no price, so the sum is not known.') : sum.cents > room ? el('div', { class: 'strip' }, el('span', { class: 'grow' }, `Your limit for one evening has ${inCents(Math.max(0, room)).replace('about ', '')} left, so it stops there. Settings, under Helpers, can raise it.`), toSettings('Change the limit')) : null,
    run ? el('div', { class: 'strip', role: 'status' }, el('span', { class: 'grow' }, `${Math.min(run.done + 1, run.of)} of ${run.of}. ${run.now}. You can go on, but keep the app open.`), btn(run.stop ? 'Stopping...' : 'Stop', () => { run.stop = true; paint(); }, { off: run.stop, keep: 'studio:stop' }))
      : el('div', { class: 'btnrow' }, btn(jobs.length ? `Make everything ${all}` : 'Nothing to make', () => start(S), { kind: '', off: asking || !jobs.length, keep: 'studio:all' }),
        writes.length ? btn(`Only write the words ${words}`, () => start(S, { only: true }), { off: asking, keep: 'studio:words' }) : null,
        btn('Look again', () => look(mine, S.campaign), { keep: 'studio:look-again' })),
    mine.trouble ? el('div', { class: 'strip is-trouble', role: 'alert' }, mine.trouble) : null,
    mine.ended && !run ? el('p', { class: 'fine', role: 'status' }, mine.ended) : null,
    toSetUp(S.campaign) && !run ? el('div', { class: 'btnrow' }, btn('Not now', () => setUpDone(latest).then(() => latest.redraw?.()), { keep: 'studio:later', name: 'Not now: leave the setup for later' })) : null,
    editor(mine, S, list.entries),
    fine('New pictures of places stay hidden from the players until you show them. A face is seen by whoever may see that person. The recordings lie in data/studio on the computer that runs the app. Do not share that folder: ElevenLabs may not let single files be passed on.')];
}
