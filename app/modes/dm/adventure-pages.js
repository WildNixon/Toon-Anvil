/**
 * An adventure in the World book: what its pages have that others do not. The
 * way from part to part, the contents on the first page, the fight of a scene,
 * and boxes to read aloud, which are shown by themselves. The World book gives
 * `host`: how to save, open and draw there.
 */

import { el, toast } from '../../core/store.js';
import { compendiumWithCustom, db } from '../../core/db.js';
import { changeCampaign } from '../../core/campaign.js';
import { booksShared, boxShown, canMove, correctCampaign, foesOn, joinPages, joinSays, linkAgain, movePage, noteNames, showBox, textsForLacking, textsOfCampaign, tidyStands } from '../../core/adventure.js';
import { hideAgain } from '../../core/reveal.js';
import { changePage, isShownPage, longHash } from '../../core/pages.js';
import { seeOpen, takeItBack } from './adventure.js';
import { framedParts } from '../../core/read-aloud.js';
import { standsFold } from './adventure-stands.js';
import { keepWith } from '../../core/book-answers.js';
import { lackingBox, lackingOf } from './lacking-box.js';
import { checked, namesBlock, rightWords } from './names-check.js';
import { bookProse, turnTo, wayBack } from './crossrefs.js';
import { openAt, openMonster } from './shared.js';
import { go } from '../../app.js';

/** The words of a page of the book, where what they say of other parts can be pressed. */
export const partsDrawn = (page, host) => (text) => bookProse(text, page, host.pages(), turnTo(page, host.open, host.pane));
const isBox = (p) => Boolean(p.boxOf);
const button = (words, onClick, more = {}) => el('button', { type: 'button', class: 'act ghost small', onClick, ...more }, words);

/** Where this part stands, and the way to its neighbours. */
export function adventureTop(page, all, host) {
  if (!all.length) return el('p', { class: 'muted fine' }, 'The adventure this came with was taken out. This page stayed.');
  if (page.id === all[0].id) return el('div', {}, wayBack(page, host.open), el('p', { class: 'muted fine' }, 'An adventure from a book. Its parts stand below, and only you can see them until you show them.'));
  const rows = all.filter((p) => !isBox(p));
  const at = rows.findIndex((p) => p.id === page.id);
  const to = (p, words) => (p ? button(words, () => host.open(p.id), { 'aria-label': `${words}: ${p.name}` }) : null);
  const back = wayBack(page, host.open);
  return el('nav', { class: `btnrow adv-way${back ? ' is-led' : ''}`, 'aria-label': 'The adventure' }, back, button(all[0].name, () => host.open(all[0].id)),
    at > 1 ? to(rows[at - 1], 'Before') : null, at >= 0 ? to(rows[at + 1], 'Next') : null,
    page.bookPage ? el('span', { class: 'muted fine' }, `Page ${page.bookPage} of the book`) : null);
}

export function adventureEnd(page, all, host) {
  if (!all.length) return null;
  return page.id === all[0].id ? contents(page, all, host) : el('div', {}, aloudOffer(page, host), fight(page, host), place(page, all, host));
}

function contents(root, all, host) {
  const rows = all.slice(1).filter((p) => !isBox(p));
  return el('section', { class: 'adv-contents', 'aria-label': 'The parts of the adventure' }, el('h4', {}, 'The parts'),
    rows.length ? el('ul', {}, rows.map((p) => el('li', { style: `--in:${Math.min((p.depth || 1) - 1, 5)}` },
      el('button', { type: 'button', class: 'book-link', onClick: () => host.open(p.id) }, p.name || 'No name'),
      isShownPage(p) ? el('span', { class: 'muted fine' }, ' Players can see this page') : null))) : el('p', { class: 'muted fine' }, 'None are left.'),
    el('div', { class: 'btnrow' }, button('Take it all back', () => host.press(async () => {
      if (await takeItBack(root, host.campaign) !== null) await host.again();
    }, 'take-back'))), standsFold(root, host.campaign, (way) => wayTo(way, root, host)), lackingFold(root, host), namesIn(root, host));
}

function wayTo(way, root, host) {
  if (way === 'gaps') { seeOpen({ root, campaign: host.campaign }, (c) => host.fresh(c)); return; }
  if (way === 'maps') { go('dm-screen/out'); return; }
  if (way === 'again') { openAt('dm-deck', { adventure: { book: root.book, name: root.source || root.name } }); return; }
  const fold = document.querySelector(`[data-keep='adv-lacks:${root.id}']`);
  if (fold) { fold.open = true; fold.scrollIntoView({ block: 'start' }); fold.querySelector('summary').focus(); }
}

/* What is said here is kept with the book too, for the next time it comes in, here or in another campaign. */
const asItWas = new Map();      // the adventure's page -> its answers, as they were last read here
function withTheBook(page) {
  const was = asItWas.get(page.id);
  const now = { book: page.book, name: page.name, spellings: page.spellings || [], twoNames: page.twoNames || [], stands: page.stands || [] };
  asItWas.set(page.id, now);
  if (was && page.book && JSON.stringify(was) !== JSON.stringify(now)) keepWith(was, now).catch(() => {});
}

/** Creatures without a stat block, and "Link again": looked for when the fold is opened. */
let lacks = null;               // { root, rows, beasts, all, undo, said }
function lackingFold(root, host) {
  const mine = () => (lacks?.root === root.id ? lacks : null);
  const box = el('div', { 'data-lacks': root.id });
  const level = () => Number(/\bLevels? (\d+)/.exec(root.parts?.[0]?.text || '')?.[1]) || 3;
  const draw = () => {
    const now = mine();
    if (!now || now.failed) { box.replaceChildren(el('p', { class: 'muted fine', role: 'status' }, now?.failed || 'Looking through the adventure...')); return; }
    box.replaceChildren(...[lackingBox({ rows: now.rows, beasts: now.beasts, stands: tidyStands(now.page.stands), level: level(), campaign: host.campaign, all: now.all, redraw: () => {},
      onAll: () => { now.all = true; draw(); }, onPick: (r, to) => work([{ name: r.name, to }]) }),
    now.said ? el('p', { role: 'status', class: 'fine' }, now.said, ' ', now.undo ? button('Undo', () => undo(), { 'data-keep': 'lack:undo' }) : null) : null,
    el('div', { class: 'btnrow' }, button('Link the creatures again', () => work([]), { 'data-keep': 'lack:again' })),
    el('p', { class: 'muted fine' }, 'For a stat block you added later. It changes no words, only which of them can be pressed.')].filter(Boolean));
  };
  const look = async (more = {}) => {
    try {
      const page = await db.get('pages', root.id) || root;
      withTheBook(page);
      const { texts, beasts } = await textsForLacking(host.campaign, page);
      lacks = { root: root.id, page, rows: lackingOf(texts, beasts), beasts, all: mine()?.all, ...more };
    } catch (err) { lacks = { root: root.id, failed: err.message || String(err) }; }
    draw();
  };
  const work = (stands) => host.press(async () => {
    const was = mine()?.page?.stands || [];
    const did = await linkAgain(host.campaign, mine()?.page || root, stands);
    await look({ undo: did.changed || stands.length ? { ...did, was } : null, said: did.changed ? `${did.links} new ${did.links === 1 ? 'link' : 'links'} on ${did.changed} ${did.changed === 1 ? 'page' : 'pages'}.` : stands.length ? 'Kept. Nothing in the text had to change.' : 'Everything that has a stat block is linked already.' });
    await host.fresh(host.campaign);
  }, 'lack');
  const undo = () => host.press(async () => {
    const { undo: back, was } = mine().undo;
    await back();
    await changePage(await db.get('pages', root.id) || root, (p) => { const { stands, ...rest } = p; return was.length ? { ...rest, stands: was } : { ...rest, stands: [] }; });
    await look({ said: 'It is as it was.' });
    await host.fresh(host.campaign);
  }, 'lack');
  if (mine()) draw();
  const fold = el('details', { class: 'desk-fold', 'data-keep': `adv-lacks:${root.id}`, 'data-opened': 'false' }, el('summary', {}, 'Creatures without a stat block'), box);
  fold.addEventListener('toggle', () => { if (fold.open && !box.dataset.looked) { box.dataset.looked = '1'; if (!mine()) draw(); look(mine() ? { undo: mine().undo, said: mine().said } : {}); } });
  return fold;
}

/** Names in more than one way and words that look wrong, in all of the campaign: looked for when the fold is opened. */
let looked = null;               // { root, at, names, undo, half, said }
/** Two corrections undone as one, the later first. */
const both = (last, first) => (!last || !first ? last || first || null : async (campaign) => {
  const one = await last(campaign);
  const two = await first(one.campaign);
  return { changed: one.changed + two.changed, campaign: two.campaign };
});
function namesIn(root, host) {
  const mine = () => (looked?.root === root.id ? looked : null);
  const box = el('div', { 'data-names': root.id });
  const draw = () => {
    const now = mine();
    box.replaceChildren(!now ? el('p', { class: 'muted fine', role: 'status' }, 'Looking through the campaign...')
      : now.failed ? el('div', {}, el('p', { role: 'alert' }, now.failed), button('Look again', () => look()))
        : namesBlock({ ...now.names, said: now.said, id: `names-${root.id}`, undo: now.undo ? () => work(now.undo, 'The old spelling is back', now.undo) : null,
          onFix: (fixes) => work(() => correctCampaign(host.campaign, root, fixes), 'Put right'),
          onApart: leave, onRight: leave }));
  };
  const leave = (keys) => host.press(async () => { host.put(await noteNames(root, { twoNames: keys })); await look(); }, 'names-apart');
  // A correction can be undone until the next one, also when the list is made anew in between.
  const kept = () => { const m = mine(); return m ? { undo: m.undo, half: m.half, said: m.half ? m.said : '' } : {}; };
  const look = async (more = kept()) => {
    try {
      const [texts, right, fresh, shared] = await Promise.all([textsOfCampaign(host.campaign), rightWords(), db.get('pages', root.id), booksShared(host.campaign)]);
      if (fresh) withTheBook(fresh);
      looked = { root: root.id, at: Date.now(), names: { ...checked(texts, right, fresh?.twoNames), shared }, ...more };
    } catch (err) { looked = { root: root.id, failed: err.message || String(err), ...more }; }
    draw();
  };
  const work = (fn, words, back = null) => host.press(async () => {
    const half = mine()?.half ? mine().undo : null;       // one that broke off before this
    let did = null;
    try { did = await fn(host.campaign); } catch (err) {
      // What was done of it can be undone, and so can an undoing be pressed again.
      const undo = back || both(err.undo, half);
      await look({ undo, half: Boolean(undo), said: undo ? 'Not everything was saved. Press it again to go on, or undo what was done.' : '' });
      throw err;
    }
    host.campaign = did.campaign; // eslint-disable-line no-param-reassign
    const said = `${words} in ${did.changed} ${did.changed === 1 ? 'place' : 'places'}.`;
    await look({ undo: both(did.undo, back ? null : half), said });
    toast(said, 'ok');
    await host.fresh(did.campaign);
  }, 'names-fix');
  if (mine()) draw();
  const fold = el('details', { class: 'desk-fold', 'data-keep': `adv-names:${root.id}`, 'data-opened': 'false' }, el('summary', {}, 'Check the spelling'), box);
  fold.addEventListener('toggle', () => {
    // Opened again after a while, there may be other words in it.
    if (fold.open && !(mine() && Date.now() - mine().at < 60000)) { if (!mine()) draw(); look(); }
  });
  return fold;
}

/** Its first words speak to the players, and no frame was found round them: one press makes them a box to read aloud. */
function aloudOffer(page, host) {
  const id = `pt-aloud-${longHash(page.id)}`;
  const got = page.kind === 'quest' ? null : framedParts(page.parts, id);
  if (!got) return null;
  return el('div', { class: 'strip', 'data-aloud': page.id }, el('span', { class: 'grow fine' }, `\u201c${got.aloud.slice(0, 90)}${got.aloud.length > 90 ? '\u2026' : ''}\u201d speaks to the players.`),
    button('Make it read aloud', () => host.press(async () => { host.put(await changePage(page, (now) => ({ ...now, parts: framedParts(now.parts, id)?.parts || now.parts }))); }, 'adv-aloud')));
}

/** The stat blocks of a scene: read one, or send them all into the fight. */
function fight(page, host) {
  const foes = foesOn(page);
  if (!foes.length) return null;
  const box = el('section', { class: 'adv-fight', 'aria-label': 'Monsters here' }, el('h4', {}, 'Monsters here'), el('p', { class: 'muted fine' }, 'Looking them up...'));
  compendiumWithCustom('monsters').then((beasts) => {
    const found = foes.map((f) => ({ ...f, m: beasts.find((x) => x.id === f.id) })).filter((f) => f.m);
    if (!found.length) { box.remove(); return; }
    const rows = found.map((f) => {
      f.field = el('input', { type: 'number', min: '0', max: '20', value: String(f.named ? 0 : f.count), class: 'is-short', 'data-keep': `adv-count:${page.id}:${f.id}`, 'aria-label': `How many: ${f.m.name}` });
      return el('div', { class: 'desk-row' }, f.field, el('button', { type: 'button', class: 'book-link grow', title: 'Read the stat block', onClick: () => openMonster(f.id) }, f.m.name),
        el('span', { class: 'muted fine' }, `CR ${f.m.crText ?? '?'}${f.dice ? `, the book rolls ${f.dice}` : ''}${f.with ? '. Stands with the party' : f.named ? '. Only named here' : ''}`));
    });
    const chosen = () => found.map((f) => ({ m: f.m, count: Math.max(0, Math.min(20, Math.round(Number(f.field.value)) || 0)) })).filter((f) => f.count);
    const some = () => { const all = chosen(); if (!all.length) toast('Say how many of them', 'warn'); return all; };
    const said = (all) => all.map((f) => `${f.count} ${f.m.name}`).join(', ');
    box.replaceChildren(el('h4', {}, 'Monsters here'), ...rows, el('div', { class: 'btnrow' },
      el('button', { type: 'button', class: 'act small', onClick: () => host.press(async () => {
        const all = some();
        if (!all.length) return;
        const { bringToFight, addMonsters } = await import('./runner.js');
        if (await bringToFight(() => all.forEach((f) => addMonsters(f.m, f.count)))) toast(`In the fight: ${said(all)}`, 'ok');
      }, 'adv-fight') }, 'Put them in the fight'),
      button('Keep as a prepared fight', () => host.press(async () => {
        const all = some();
        if (!all.length) return;
        const id = `tpl-${Date.now().toString(36)}`;
        await changeCampaign(host.campaign, (c) => {
          if ((c.encounterTemplates || []).some((t) => t.id === id)) return;
          c.encounterTemplates = [...(c.encounterTemplates || []), { id, name: page.name.slice(0, 60), monsters: all.map((f) => ({ monsterId: f.m.id, count: f.count })) }];
        });
        toast(`Prepared: ${page.name}`, 'ok');
      }, 'adv-keep')), button('Open Combat', () => go('dm-screen/combat'))));
  }, () => box.replaceChildren(el('p', { class: 'muted fine' }, 'The monsters could not be read. Open the page again.')));
  return box;
}

/** Put a part that the reader got wrong in its place. */
function place(page, all, host) {
  const rows = all.filter((p) => !isBox(p));
  const above = rows[rows.findIndex((p) => p.id === page.id) - 1];
  if (isBox(page)) return null;
  const move = (way) => host.press(async () => { (await movePage(all, page, way)).forEach(host.put); }, 'adv-move');
  return el('details', { class: 'desk-fold', 'data-keep': `adv-place:${page.id}`, 'data-opened': 'false' }, el('summary', {}, 'Its place in the adventure'),
    el('div', { class: 'btnrow' }, button('Move up', () => move(-1), { disabled: !canMove(all, page, -1) }),
      button('Move down', () => move(1), { disabled: !canMove(all, page, 1) }),
      above && above !== all[0] ? button('Join with the one before', () => {
        const says = joinSays(above, page);
        if (!window.confirm(`Put the text of ${page.name} at the end of ${above.name}? This page goes.${says && `\n\n${says}`}`)) return;
        host.press(async () => {
          host.put(await joinPages(above, page));
          host.drop(page.id);
          host.open(above.id);
        }, 'adv-join');
      }) : null));
}

/** Under a box to read aloud: show these words and nothing else. */
export function boxField(page, part, box, more, host) {
  const shown = boxShown(host.pages(), page, part);
  const out = shown && isShownPage(shown);
  return el('div', { class: 'btnrow book-part' },
    el('button', { type: 'button', class: 'act small', onClick: () => host.press(async () => {
      const text = box.savedText();
      if (!text.trim()) { toast('There are no words in it', 'warn'); return; }
      const did = await showBox(page, { ...part, text }, shown);
      host.put(did.page);
      toast('These words are on their phones now', 'ok');
    }, 'adv-box') }, out ? 'Show it again' : 'Show to the players'),
    out ? button('Hide it again', () => host.press(async () => { host.put(await hideAgain(shown, 'page')); toast('Hidden from players', 'ok'); }, 'adv-hide')) : null,
    el('span', { class: 'muted fine' }, out ? 'Players can read these words, and not where they are from.' : 'They get these words only, and not the name of this page.'));
}
