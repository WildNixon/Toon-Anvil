/**
 * The picture over a talk: whoever is on stage in the middle, and who and what
 * they are tied to around them, one step out or two. It is "Who knows whom"
 * (ui/web.js, core/ties.js) for one person, with the places whose pages name
 * them, and with the word "secret" on what only the DM has written down.
 *
 * A press on a name goes to that one: they stand in the middle, with what the
 * DM can do about them, until the DM goes back or somebody else speaks. The
 * list beside it says the same ties in words, for a keyboard and for a reader
 * of the screen: the picture is hidden from those.
 */

import { el, repaint, selfPainting } from '../../core/store.js';
import { logOf } from '../../core/events.js';
import { isPlace } from '../../core/heights.js';
import { partsOf } from '../../core/pages.js';
import { PARTY, near, otherEnd, readWorld } from '../../core/ties.js';
import { s } from '../../ui/charts/frame.js';
import { FEELING, FROM, KIND, isSecret, openWeb, webKey, webLayer, webStyles } from '../../ui/web.js';
import { btn, fine, fold } from './screen-parts.js';
import { openEntry } from './shared.js';
import { onStage, readyTalkWith } from './social.js';
import { fits } from './desk-fit.js';

const MARK = 'data-talk-web';
const LISTED = 12;
/** Wider and lower than the web of a whole campaign: the talk itself stands under it. */
const SPREAD = { x: 2, y: 0.7 };

let gone = null;             // { from, to }: who the DM went to, while `from` was the one on stage
let steps = 1;
let played = { of: null, events: [] };

/* ---- what is known ---- */

const named = new WeakMap();  // a page -> the people it names. A big book has hundreds of pages, and this is drawn often
function peopleIn(page) {
  if (!named.has(page)) {
    const text = [page.body, ...partsOf(page).map((p) => p.text)].filter((t) => typeof t === 'string').join('\n');
    named.set(page, [...new Set([...text.matchAll(/\]\(people\/([^()[\] \n]+)\)/g)].map((m) => m[1]))]);
  }
  return named.get(page);
}

/** What was played between a hero and somebody is an extra: it comes when it comes. */
function readPlayed(campaign) {
  if (played.of === campaign?.id) return played.events;
  played = { of: campaign?.id, events: [] };
  const mine = played;
  logOf(['npc_relationship']).then((got) => { if (got.length && played === mine) { mine.events = got; repaint(MARK); } }, () => {});
  return played.events;
}

function worldOf(S) {
  const places = S.pages.filter(isPlace).map((p) => ({ id: p.id, name: p.name, people: peopleIn(p), rec: p })).filter((p) => p.people.length);
  return readWorld({ campaign: S.campaign, people: S.people, heroes: S.heroes, events: readPlayed(S.campaign), places });
}

/* ---- the box ---- */

/** What can be done about the one in the middle. */
function doings(it, stage, put, reread) {
  const open = { people: 'Open in the World book', factions: 'Open in the World book', places: 'Open the page', heroes: 'Open the fight' }[it.kind];
  return el('div', { class: 'btnrow' },
    stage && it.key !== stage.key ? btn(`Back to ${stage.name}`, () => put(null), { keep: 'talkweb:back' }) : null,
    it.kind === 'people' && !onStage() ? btn('Get a talk ready', () => readyTalkWith([it.id]), { name: `Get a talk ready with ${it.name}, from the picture`, keep: 'talkweb:talk' }) : null,
    open && it.kind !== 'heroes' ? btn(open, () => openEntry(it.kind === 'places' ? 'pages' : it.kind, it.id), { name: `${open}: ${it.name}`, keep: 'talkweb:open' }) : null,
    btn(steps === 1 ? 'Two steps out' : 'One step out', () => { steps = 3 - steps; repaint(MARK); }, { keep: 'talkweb:steps' }),
    it.kind === 'places' || it.kind === 'party' ? null : btn('Add a tie', () => openWeb({ at: it.key, after: reread }), { name: `Add a tie to ${it.name}`, keep: 'talkweb:add' }));
}

const unseen = (it) => (it.seen ? '' : it.kind === 'places' ? 'Players do not see the page' : 'Players do not know of them');

/** One tie in words, as it looks from the middle. */
function line(world, t, middle, put) {
  const name = (k) => (k === middle ? el('strong', {}, world.nodes.get(k).name)
    : el('button', { type: 'button', class: 'web-name', 'data-keep': `talkweb:${t.key}>${k}`, onClick: () => put(k) }, world.nodes.get(k).name));
  const other = world.nodes.get(otherEnd(t, middle));
  const note = [t.feeling ? FEELING[t.feeling] : null, FROM[t.from], unseen(other)].filter(Boolean).join('. ');
  return el('li', {}, name(t.a), ` ${t.words} `, name(t.b), t.both ? ', and the other way round' : null,
    isSecret(t) ? el('span', { class: 'chip warn' }, 'secret') : null, note ? el('small', {}, note) : null);
}

function drawing(S) {
  const speaker = onStage();
  const first = speaker || S.found.people.find((id) => S.people.some((p) => p.id === id));
  if (!first) return [fine('Nobody is on stage. When a talk begins, or the scene names somebody, whoever they are tied to stands here.')];
  const world = worldOf(S);
  const stage = world.nodes.get(`people/${first}`);
  if (!stage) return [fine('Whoever is on stage is not in the World book any more.')];
  if (gone && (gone.from !== stage.key || !world.nodes.has(gone.to))) gone = null;
  const middle = gone?.to || stage.key;
  const it = world.nodes.get(middle);
  const put = (k) => { gone = k && k !== stage.key ? { from: stage.key, to: k } : null; repaint(MARK); };
  const { steps: who, ties, left } = near(world, middle, { steps, most: steps === 1 ? 8 : 20 });

  const said = el('p', { class: 'web-said', role: 'status' }, 'Press a name to go there, or a line to read it.');
  const tell = (text) => { said.textContent = text; };
  const { layer, shown, w, ...tall } = webLayer({ world, middle, who, ties, dm: true, tell, secret: true, spread: SPREAD });
  // Far out most of it may be on one side, and the talk stands under it.
  const [top, h] = steps === 1 ? [-tall.h / 2, tall.h] : [tall.top, tall.high];
  const frame = el('div', { class: 'talk-web-frame', 'aria-hidden': 'true', onClick: (e) => {
    const k = e.target.closest('.web-node')?.dataset.key;
    const on = e.target.closest('.web-tie');
    if (k && k !== middle) put(k); else if (on) tell(on.dataset.says);
  } }, s('svg', { viewBox: `${-w / 2} ${top} ${w} ${h}`, width: w, height: h }, layer));

  const own = [...(world.of.get(middle) || [])].sort((x, y) => (y.from === 'tie') - (x.from === 'tie'));
  return [el('div', { class: 'talk-web-head' }, el('p', {}, el('strong', {}, it.name), ` ${KIND[it.kind]}${it.key === stage.key ? (speaker ? '. On stage now' : '. In this scene') : ''}${unseen(it) ? `. ${unseen(it)}` : ''}`), doings(it, stage, put, S.reread)),
    el('div', { class: `talk-web${steps === 2 ? ' is-far' : ''}` },
      el('div', {}, frame, said, el('ul', { class: 'web-key', 'aria-hidden': 'true' }, webKey({ world, shown, ties, dm: true, secret: true }))),
      el('div', { class: 'talk-web-words' }, own.length ? el('ul', { 'aria-label': `What ${it.name} is tied to` }, own.slice(0, LISTED).map((t) => line(world, t, middle, put))) : fine(middle === PARTY ? 'Nothing yet.' : `Nobody is tied to ${it.name} yet.`),
        own.length > LISTED ? fine(`${own.length - LISTED} more in "Who knows whom".`) : null,
        left ? fine(`${left} more ${left === 1 ? 'is' : 'are'} not in the picture.`) : null))];
}

/** `S` is the desk as it stands. */
export function talkWeb(S) {
  webStyles();
  const host = selfPainting(MARK, () => drawing(S), { class: 'talk-web-host' });
  return el('section', { class: 'panel rivets scr-box', 'aria-label': 'Who and what is tied to whom' }, fold('talkweb', 'Who and what is tied to whom', host, !(fits(S) && onStage())));
}
