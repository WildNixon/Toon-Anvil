/**
 * FIND ANYTHING - one box over whatever screen is open.
 *
 * Type, and what fits is listed by kind with the first one already open to
 * read beside it, so that a DM in the middle of a fight reads a person's note
 * and is still on the Stage. Enter goes to the thing itself. On a phone there
 * is room for one of the two: a tap reads, and "Results" goes back.
 *
 * app.js imports this the first time somebody asks for it. What can be found,
 * and by whom, is find-data.js; what fits what was typed is find-index.js.
 */

import { stepsOf } from '../core/quests.js';
import { QUICK_FOES } from '../core/fight.js';
import { captureFields, el, FOCUS, getState, linked, md, plainLinks, refocus, toast, watch } from '../core/store.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { hasPicture, isShownPage } from '../core/pages.js';
import { go, goTo, selectCharacter } from '../app.js';
import { valueSays } from '../core/tablerules.js';
import { ruleSays } from '../modes/sheet/houserules.js';
import { wantOnTable } from '../modes/table/notes.js';
import { fold, around } from './find-index.js';
import { GROUPS, openFinds } from './find-data.js';
import { isWide, putBeside } from './beside.js';
import { loadSheet, tabRound } from './kit.js';

const narrow = window.matchMedia('(max-width: 720px)');

/** The box is not shown before its style sheet is here. */
export const ready = () => loadSheet(new URL('./find.css', import.meta.url).href);

// The DM's own screens, for opening a thing there and for a stat block.
let desk = null;
let deskAsked = null;
function getDesk() {
  deskAsked ??= Promise.all([import('../modes/dm/shared.js'), import('../modes/dm/world.js'), import('../modes/dm/runner.js'),
    import('../modes/dm/callit.js'),      // a check in a text, to put into the Stage's fold
    import('./links.js')])       // which opens a name that is pressed
    .then(([shared, world, runner, callit]) => { desk = { shared, world, runner, callit }; return desk; });
  deskAsked.catch(() => { deskAsked = null; });
  return deskAsked;
}

let box = null;           // everything about the open box, or null

export function open() {
  if (box) { box.input.focus(); return; }
  const from = document.activeElement;
  const app = document.getElementById('app');
  const fields = captureFields(app);
  const mine = {
    from, called: fields.get(FOCUS)?.called, key: [...fields].find(([, f]) => f.focused)?.[0],
    chosen: null, reading: false, all: null, rows: [], shown: null, busy: false,
  };
  box = mine;

  mine.input = el('input', {
    type: 'text', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'find-list', 'aria-autocomplete': 'list',
    'aria-label': 'Find anything', placeholder: session.isDm() ? 'A person, a page, a monster, a rule' : 'A person, a spell, a rule',
    autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', enterkeyhint: 'go', maxlength: '120',
    onInput: () => { mine.chosen = null; mine.reading = false; mine.all = null; paint(); },
  });
  mine.list = el('div', { id: 'find-list', role: 'listbox', 'aria-label': 'What was found', class: 'find-list' });
  mine.preview = el('section', { class: 'find-read', 'aria-label': 'Preview', tabindex: '0' });
  mine.acts = el('div', { class: 'btnrow find-acts' });
  mine.status = el('p', { class: 'find-status', role: 'status' });
  mine.sheet = el('div', { class: 'find', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Find anything' },
    el('div', { class: 'find-top' }, mine.input,
      el('button', { type: 'button', class: 'act ghost', onClick: () => close() }, 'Close')),
    el('div', { class: 'find-body' }, mine.list, el('div', { class: 'find-side' }, mine.preview, mine.acts)),
    mine.status);
  mine.back = el('div', { class: 'find-back', onKeydown: keys,
    onClick: (e) => { if (e.target.closest('.ref')) close(false); },
    onMousedown: (e) => { if (e.target === mine.back) close(); } }, mine.sheet);
  document.body.append(mine.back);
  app.inert = true;
  mine.input.focus();

  mine.finds = openFinds((news) => {
    if (box !== mine) return;
    if (news.gone) { close(); return; }
    // Several reads end in the same moment: one drawing is enough.
    mine.due ??= requestAnimationFrame(() => { mine.due = null; if (box === mine) paint(); });
  });
  mine.stop = watch('mode', () => close(false));
  if (session.isDm()) getDesk().then(() => { if (box === mine) paint(); }, () => {});
  paint();
}

/** `back`: the focus returns to where it was, or to what has replaced it. */
export function close(back = true) {
  const mine = box;
  if (!mine) return;
  box = null;
  cancelAnimationFrame(mine.due);
  clearTimeout(mine.saying);
  mine.stop();
  mine.finds.close();
  mine.back.remove();
  const app = document.getElementById('app');
  app.inert = false;
  if (!back) return;
  const there = mine.from?.isConnected && mine.from !== document.body ? mine.from
    : mine.key && app.querySelector(`[data-keep="${CSS.escape(mine.key)}"]`);
  if (there) there.focus({ preventScroll: true });
  else if (mine.called) refocus(app, mine.called);
}

function keys(e) {
  const mine = box;
  if (!mine || e.isComposing) return;
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); return; }
  if (e.key === 'Tab') { tabRound(e, mine.sheet, 'input, button, [tabindex="0"]'); return; }
  if (e.target !== mine.input) return;
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (!mine.rows.length) return;
    const n = mine.rows.length;
    const at = (mine.at + (e.key === 'ArrowDown' ? 1 : n - 1)) % n;
    choose(mine.rows[at]);
  } else if (e.key === 'PageDown' || e.key === 'PageUp') {
    e.preventDefault();
    mine.preview.scrollBy(0, (e.key === 'PageDown' ? 0.8 : -0.8) * mine.preview.clientHeight);
  } else if (e.key === 'Enter') {
    e.preventDefault();
    const row = mine.rows[mine.at];
    if (!row) return;
    if (row.more) showAll(row.more);
    else if (narrow.matches) read(row);         // it has not been read yet
    else if (!mine.busy) actionsFor(row.e)[0]?.main?.();
  }
}

const keyOf = (e) => `${e.group}:${e.id}`;

function choose(row) {
  box.chosen = row.key;
  mark();
}

function read(row) {
  choose(row);
  box.reading = true;
  box.sheet.classList.add('is-reading');
  if (!narrow.matches) return;
  box.preview.scrollTop = 0;
  scrollToHit();
  (box.acts.querySelector('button') || box.preview).focus({ preventScroll: true });
}

function showAll(group) {
  const was = box.rows.filter((r) => r.e?.group === group).length;
  box.all = group;
  box.chosen = null;
  paint();
  const row = box.rows.filter((r) => r.e?.group === group)[was];
  if (row) choose(row);
  if (!narrow.matches) box.input.focus();
}

/* ------------------------------------------------------------------ */
/* the list                                                            */
/* ------------------------------------------------------------------ */

const hits = (parts) => [parts[0], el('mark', {}, parts[1]), parts[2]];

/** What a row says under its name: the words around the hit, if the name lacks it. */
function aboutLine(e, typed) {
  const plain = [e.about, e.hero, e.ts && dayOf(e.ts)].filter(Boolean).join(', ');
  const inName = typed.split(/\s+/).every((w) => fold(e.name).includes(fold(w)));
  const lines = !inName && e.text ? (typeof e.text === 'function' ? e.text() : e.text).split('\n') : [];
  let text = null;
  for (const line of lines) if ((text = around(line, typed))) break;
  return text ? [plain && !plain.includes(text[1]) ? `${plain}. ` : '', ...hits(text)] : [plain];
}

function paint() {
  const mine = box;
  const typed = mine.input.value.trim();
  const found = mine.finds.finder.search(typed, { all: mine.all });
  mine.sheet.classList.toggle('is-reading', mine.reading);
  mine.rows = [];
  const top = mine.list.scrollTop;
  const parts = [];
  for (const { group, total, hits: list } of found.groups) {
    const id = `find-g-${group}`;
    const part = el('div', { role: 'group', 'aria-labelledby': id }, el('div', { class: 'find-kind', id }, GROUPS[group]));
    for (const e of list) part.append(option({ e, key: keyOf(e) }, 'find-row', el('span', { class: 'find-name' }, nameParts(e, typed)),
      e.hidden ? el('span', { class: 'find-hidden' }, 'Hidden') : null, el('span', { class: 'find-about' }, aboutLine(e, typed))));
    if (total > list.length) {
      if (mine.all === group) part.append(el('p', { class: 'find-about find-rest' }, `The first ${list.length} of ${total}. Type more to narrow them.`));
      else part.append(option({ more: group, key: `more:${group}` }, 'find-row is-more', `Show all ${total} in ${GROUPS[group]}`));
    }
    parts.push(part);
  }
  mine.list.replaceChildren(...parts);
  mine.list.scrollTop = mine.chosen ? top : 0;
  mine.input.setAttribute('aria-expanded', String(mine.rows.length > 0));
  mark();
  say(typed, found.total);
}

function option(row, look, ...inside) {
  const n = box.rows.push(row) - 1;
  row.node = el('div', { role: 'option', id: `find-o-${n}`, class: look, 'aria-selected': 'false',
    onMousedown: (e) => e.preventDefault(),          // the box keeps the focus
    onClick: () => (row.more ? showAll(row.more) : read(row)),
    onDblclick: () => { if (!row.more && !narrow.matches && !box?.busy) actionsFor(row.e)[0]?.main?.(); } }, inside);
  return row.node;
}

const nameParts = (e, typed) => {
  const at = around(e.name, typed, 400);
  return at ? hits(at) : e.name;
};

/** One row is the chosen one, and it is what the preview shows. */
function mark() {
  const mine = box;
  mine.at = Math.max(0, mine.rows.findIndex((r) => r.key === mine.chosen));
  mine.rows.forEach((r, i) => r.node.setAttribute('aria-selected', String(i === mine.at)));
  const row = mine.rows[mine.at];
  if (row) mine.input.setAttribute('aria-activedescendant', row.node.id); else mine.input.removeAttribute('aria-activedescendant');
  if (row && mine.chosen) row.node.scrollIntoView({ block: 'nearest' });
  show(row?.e || null);
}

/** How many, a moment after the typing stops: a reader is not told each letter. */
function say(typed, total) {
  const mine = box;
  const { reading, lost } = mine.finds.state();
  const name = (g) => GROUPS[g].toLowerCase();
  const words = [
    !typed ? '' : total ? `${total} found.` : reading.length ? '' : `Nothing fits "${typed}".`,
    reading.length ? `Still reading: ${reading.slice(0, 3).map(name).join(', ')}.` : '',
    lost.length ? `Could not read: ${lost.map(name).join(', ')}.` : '',
    typed && total && !narrow.matches ? 'Arrow keys choose, Enter opens, Escape closes.' : '',
  ].filter(Boolean).join(' ');
  clearTimeout(mine.saying);
  mine.saying = setTimeout(() => { if (box === mine && mine.status.textContent !== words) mine.status.textContent = words; }, 200);
}

/* ------------------------------------------------------------------ */
/* the preview                                                         */
/* ------------------------------------------------------------------ */

const dayOf = (ts) => {
  const d = new Date(ts);
  return Number.isNaN(d.getTime()) ? 'Undated' : d.toLocaleDateString([], { day: 'numeric', month: 'long', year: 'numeric' });
};
const sum = (label, value) => (value || value === 0 ? el('p', { class: 'find-fact' }, el('strong', {}, `${label}: `), linked(value)) : null);
const prose = (text) => (text && String(text).trim() ? el('div', { class: 'find-text', html: md(text) }) : null);
const plain = (text) => (text && String(text).trim() ? el('p', { class: 'find-text is-plain' }, linked(text)) : null);
/** "Call it" for the checks of a text. The DM's alone: a player's box never has the module that draws them. */
const calls = (text) => (session.isDm() && desk?.callit ? desk.callit.callButtons(text, { then: () => close(false) }) : null);
const chip = (words) => el('span', { class: 'chip' }, words);

function show(e) {
  const mine = box;
  const typed = mine.input.value.trim();
  const record = e && mine.finds.record(e.group, e.id);
  // A spell nobody has written down yet is made from here (World, Spells).
  const none = Boolean(typed && session.isDm() && !mine.rows.length && !mine.finds.state().reading.length);
  const now = [e && keyOf(e), record, typed, desk, none];
  if (mine.shown && now.every((x, i) => x === mine.shown[i])) return;
  const same = mine.shown?.[0] === now[0] && mine.shown?.[2] === typed;
  const at = mine.preview.scrollTop;
  mine.shown = now;
  mine.sheet.classList.toggle('is-help', !e || !record);
  if (!e || !record) {
    mine.preview.replaceChildren(el('p', { class: 'find-help' }, typed ? 'Nothing to read here.'
      : session.isDm() ? 'Type a name, or a word from a text. People, pages, regions, factions, maps, prepared fights, heroes, monsters, spells, magic items, rules, the rules of this table, and everything that happened.'
        : 'Type a name, or a word from a text. People you have met, what the DM has shown you, your own spells and items, the rules, the house rules, and what happened.'));
    mine.acts.classList.toggle('is-none', !none);
    mine.acts.replaceChildren(...(none ? [el('button', { type: 'button', class: 'act', onClick: leaveTo((s) => s.openInWorld('spells', { name: typed, from: 'new' })) },
      `Make a spell called "${typed.slice(0, 60)}"`)] : []));
    return;
  }
  mine.preview.replaceChildren(...(PREVIEW[e.group](record, e) || []).flat(Infinity).filter(Boolean));
  markHits(mine.preview, typed);
  const actions = actionsFor(e);
  mine.acts.classList.toggle('is-none', !actions.length);
  mine.acts.replaceChildren(el('button', { type: 'button', class: 'act ghost find-results', onClick: () => {
    mine.reading = false;
    mine.sheet.classList.remove('is-reading');
    mine.input.focus();
  } }, 'Results'), ...actions.map(({ label, main }, i) => el('button', { type: 'button', class: `act${i ? ' ghost' : ''}`,
    onClick: main }, label)));
  if (same) mine.preview.scrollTop = at; else { mine.preview.scrollTop = 0; scrollToHit(); }
}

/** Mark what was typed in the text, the first forty times. */
function markHits(root, typed) {
  const whole = fold(typed);
  if (whole.length < 2) return;
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walk.nextNode()) nodes.push(walk.currentNode);
  const joined = fold(nodes.map((n) => n.data).join('\n'));
  const wanted = joined.includes(whole) ? [whole] : whole.split(/\s+/).filter((w) => w.length > 1);
  let left = 40;
  for (const first of nodes) {
    let node = first;
    while (left) {
      const low = fold(node.data);
      if (low.length !== node.data.length) break;
      const at = wanted.map((w) => [low.indexOf(w), w.length]).filter(([i]) => i >= 0).sort((a, b) => a[0] - b[0])[0];
      if (!at) break;
      const hit = node.splitText(at[0]);
      node = hit.splitText(at[1]);
      const m = el('mark', {});
      hit.replaceWith(m);
      m.append(hit);
      left -= 1;
    }
  }
}

/** A long page opens at the word that was looked for, unless its name has it. */
function scrollToHit() {
  const { preview } = box;
  if (preview.querySelector('h3 mark')) return;
  const hit = preview.querySelector('mark');
  if (hit) preview.scrollTop = hit.getBoundingClientRect().top - preview.getBoundingClientRect().top - 60;
}

const title = (name, ...chips) => [el('h3', {}, String(name || 'No name')),
  chips.some(Boolean) ? el('div', { class: 'find-chips' }, chips.filter(Boolean).map(chip)) : null];

/** A page's picture. A server hands over its address, and the viewer reads it. */
function pictureHere(p) {
  const box = el('div', {});
  import('./handout.js').then(({ thumb }) => box.append(thumb(p, { class: 'find-picture', alt: '' })), () => {});
  return box;
}

const PREVIEW = {
  people: (p, e) => [title(p.name, e.hidden && 'Hidden from players', p.where),
    sum('Wants', p.want), sum('Feels about the party', p.disposition ? (p.disposition > 0 ? `+${p.disposition}` : p.disposition) : ''),
    (p.notes || []).map(plain), !p.want && !(p.notes || []).length ? el('p', { class: 'muted' }, 'No notes yet.') : null],
  pages: (p, e) => {
    const { heroes } = box.finds.names();
    const who = (w) => (w === 'party' ? 'For the party' : Array.isArray(w) && w.length ? `For ${w.map((h) => heroes.get(h) || 'a hero').join(', ')}` : 'Only you');
    return [title(p.name, e.about, e.hidden && 'Hidden from players', e.some && 'For some heroes only'),
      hasPicture(p) ? pictureHere(p) : null,
      p.reading ? el('p', { class: 'muted' }, 'Reading it...') : null,
      p.parts.map((x) => [session.isDm() && isShownPage(p) ? el('p', { class: 'find-who' }, who(x.who)) : null, prose(x.text), calls(x.text)]),
      p.kind === 'quest' ? [stepsOf(p).map((s) => el('p', { class: 'find-fact' }, `${s.done === true ? 'Done: ' : 'To do: '}${plainLinks(s.text)}`)), sum('Reward', p.reward && plainLinks(p.reward))] : null,
      !p.reading && !p.parts.some((x) => x.text.trim()) && !(p.kind === 'quest' && (p.reward || stepsOf(p).length)) ? el('p', { class: 'muted' }, 'No text yet.') : null];
  },
  places: (r, e) => [title(r.name, e.about), sum('Prices', Number(r.priceMod) && Number(r.priceMod) !== 1 ? `x${r.priceMod}` : ''), plain(r.note)],
  factions: (f, e) => [title(f.name, e.about, e.hidden && 'Hidden from players'), sum('Secret agenda', f.agenda)],
  maps: ({ map, pin }, e) => (pin ? [title(pin.label, e.about, e.hidden && 'Hidden from players'), plain(pin.tell), sum('Your note', pin.note)]
    : [title(map.name || 'The map', 'Map'), sum('Pins', (map.pins || []).length)]),
  fights: (t, e) => [title(t.name, 'Prepared fight'), (e.about || 'No monsters in it.').split(', ').map((line) => el('p', { class: 'find-fact' }, line))],
  heroes: ({ hero }, e) => [title(hero.name, e.about), hero.hp?.max ? sum('Hit points', `${hero.hp.current ?? hero.hp.max} of ${hero.hp.max}`) : null,
    sum('Conditions', (hero.conditions || []).map((c) => c?.name || c).join(', ')), sum('Background', hero.background)],
  monsters: (m) => [desk ? desk.world.statBlock(m) : title(m.name)],
  spells: (s) => [title(s.name, s.level ? `Level ${s.level}` : 'Cantrip', s.school, s.concentration && 'Concentration', s.ritual && 'Ritual'),
    sum('Casting time', s.castingTime), sum('Range', s.range), sum('Components', [s.components, s.material].filter(Boolean).join('. ')),
    sum('Duration', s.duration), prose(s.text), calls(s.text), prose(s.higherLevels)],
  items: (i) => [title(i.name, i.rarity, i.kind && i.kind !== 'magic' && String(i.kind).replace(/^./, (c) => c.toUpperCase()), i.attunement && 'Needs attunement'), sum('Carried', i.qty > 1 ? i.qty : ''), prose(i.text), calls(i.text)],
  house: (r, e) => (r.page ? [title(e.name), plain(`${r.page}.`)] : session.isDm()
    ? [title(r.name, e.about, r.secret && 'Hidden from players'), prose(r.says), r.settings.map((s) => el('p', { class: 'find-fact' }, `${s.says}: ${valueSays(s, s.now)}`))]
    : [title(e.name, e.about), plain(ruleSays(r, box.finds.names().heroes).says)]),
  rules: (g) => [title(g.name, g.tag), prose(g.text), calls(g.text)],
  events: ({ ev, hero, line, cat }) => [title(line, cat), sum('Who', hero), sum('When', `${dayOf(ev.ts)}${ev.payload?.day ? `, day ${ev.payload.day}` : ''}`),
    ev.payload?.text && ev.payload.text !== line ? plain(ev.payload.text) : null,
    session.isDm() && ev.for === 'dm' ? el('p', { class: 'muted' }, 'Only they and you can read this.') : null],
};

/* ------------------------------------------------------------------ */
/* what can be done with it                                            */
/* ------------------------------------------------------------------ */

/** Leave for the thing itself. The box is gone before the screen changes. */
const leaveTo = (way) => async () => {
  const d = await getDesk().catch(() => null);
  if (!d) { toast('That screen did not open. Check the connection, then try again.', 'bad'); return; }
  close(false);
  way(d.shared);
};
const walk = (label, mode) => ({ label, main: () => { close(false); go(mode); } });

const LINKS = { npc: 'people', page: 'pages', region: 'places', faction: 'factions', map: 'maps' };

const openOnTable = (what) => { wantOnTable(what); goTo('table'); };

/** The first is what Enter does. None: all there is to read is here already. */
function actionsFor(e) {
  const record = box.finds.record(e.group, e.id);
  if (!record) return [];
  if (!session.isDm()) return forPlayer(e, record);
  // At the desk what is looked up can stay in sight, and the fight with it.
  const beside = isWide() ? [{ label: 'Keep it beside', main: () => {
    const text = el('div', { class: 'find-read' }, (PREVIEW[e.group](record, e) || []).flat(Infinity).filter(Boolean));
    close();
    putBeside(e.name || record.name || GROUPS[e.group], text);
  } }] : [];
  return [...ofDesk(e, record), ...beside];
}

function ofDesk(e, record) {
  switch (e.group) {
    case 'people': case 'pages': case 'places': case 'factions':
      return [{ label: 'Open in the World book', main: leaveTo((s) => s.openInBook(e.group, e.id)) }];
    case 'monsters':
      return [{ label: 'Open in the bestiary', main: leaveTo((s) => s.openInWorld('bestiary', record)) },
        { label: 'Add to the fight', main: () => toFight([{ monster: record, count: 1 }], record.name) }];
    case 'house': return [{ label: 'Open Mechanics', main: leaveTo((s) => (record.page ? s.goTo('dm-mechanics') : s.openAt('dm-mechanics', record.id))) }];
    case 'rules': return [{ label: 'Open in the rules', main: leaveTo((s) => s.openInWorld('reference', record)) }];
    case 'events': return [{ label: 'Open in the Story', main: leaveTo((s) => s.openInStory(record.ev)) }];
    case 'fights':
      return [walk('Go to Combat', 'dm-screen/combat'), { label: 'Add to the fight', main: () => toFight((record.monsters || [])
        .map((m) => ({ monster: box.finds.record('monsters', m.monsterId) || QUICK_FOES.find((q) => q.id === m.monsterId), count: m.count })), record.name) }];
    case 'heroes': return [{ label: 'Open their page', main: leaveTo((s) => s.openEntry('heroes', e.id)) }, { label: 'Open the pack', main: leaveTo((s) => s.openPack(e.id)) }];
    case 'spells':
      return [{ label: record.custom ? 'Change it' : 'Make one like it',
        main: leaveTo((s) => s.openInWorld('spells', { id: record.shadowed || record.id, name: record.name, from: record.custom ? 'change' : 'copy' })) }];
    case 'maps': {
      const kind = LINKS[record.pin?.linkKind];
      return [{ label: 'Open it on Campaign', main: leaveTo((s) => s.openEntry('maps', e.id)) }, kind && record.pin.linkId
        ? { label: 'Open what it points to', main: leaveTo((s) => s.openEntry(kind, record.pin.linkId)) } : null].filter(Boolean);
    }
    default: return [];
  }
}

function forPlayer(e, record) {
  switch (e.group) {
    case 'people': return [walk('Go to Roleplay', 'rp')];
    case 'spells': return [walk('Go to Hero', 'sheet')];
    case 'items': return [walk('Go to Pack', 'pack')];
    case 'events': return [walk('Go to the Chronicle', 'chronicle')];
    case 'pages': if (record.kind === 'recap') return [walk('Read it in the Chronicle', 'chronicle')]; break;
    case 'heroes':
      if (record.own) {
        return [{ label: 'Open this hero', main: async () => {
          close(false);
          if (getState().characterId !== e.id) await selectCharacter(e.id);
          goTo('sheet');           // Play may be open already, with the other hero on it
        } }];
      }
      break;
    case 'rules': return [];
    case 'house': return [{ label: 'Read the house rules', main: async () => { close(false); (await import('../modes/sheet/houserules.js')).openHouseRules(); } }];
    default:
  }
  if (!session.isOpen()) return [];
  const [map, pin] = e.id.split('/');
  const at = { pages: { page: e.id }, maps: { map, pin } }[e.group];
  return [at ? { label: 'Open it', main: () => { close(false); openOnTable(at); } } : walk('Go to Party', 'table')];
}

/** Added from here, and this stays open: the Stage underneath shows it at once. */
async function toFight(list, name) {
  const mine = box;
  if (mine.busy) return;
  mine.busy = true;
  mine.acts.querySelectorAll('button').forEach((b) => { b.disabled = true; });
  try {
    const { runner } = await getDesk();
    const there = list.filter((x) => x.monster && x.count > 0);
    const add = () => there.forEach((x) => runner.addMonsters(x.monster, x.count));
    if (!there.length) { toast('None of those monsters are in the bestiary any more', 'warn'); return; }
    // Also over the Stage: that it is the screen does not say it has read the fight yet.
    if (!await runner.bringToFight(add)) return;
    if (['dm-stage', 'dm-screen'].includes(getState().mode)) live.wake('encounters');
    toast(`${name} added to the fight`, 'ok');
  } catch (err) {
    toast(String(err.message || err), 'bad');
  } finally {
    mine.busy = false;
    mine.acts.querySelectorAll('button').forEach((b) => { b.disabled = false; });
  }
}
