/**
 * Settings: storage, and the optional connectors.
 *
 * The connector half of this screen exists mostly to be honest about what is
 * NOT connected. Every provider is listed whether or not it is configured, so
 * "why can't I generate a portrait" has an answer on the screen rather than in
 * a README.
 *
 * A key is pasted here (keys.js) and never read back: the server keeps it in a
 * gitignored secrets.json and only says that there is one.
 */

import { el, inWords, ownOf, toast, getState, refs, setState, watch } from '../../core/store.js';
import {
  compendium, db, getDataSource, serverBase, setDataSource,
} from '../../core/db.js';
import {
  calledIn, copiesInOrder, countOf, nounOf, planRestore, readFile, restore, restoreQuestion,
} from '../../core/transfer.js';
import {
  capabilities, forget, spendSummary,
  bedsHere, playBed, stopBed, nowPlaying,
} from '../../core/providers.js';
import {
  catalogueSection, serviceSections, spendSection,
} from './connectors-panel.js';
import { helpersPanel } from './helpers.js';
import { eveningPanel, forgetFree, readFree } from './free.js';
import { fresh, keepingFocus, whyNoKeys } from './keys.js';
import { forgetList } from './jobs.js';
import { creditsPanel } from './credits.js';
import { go, startSandbox, refreshChrome, wearLook } from '../../app.js';
import { dmSeatButton } from '../../ui/seats.js';
import * as session from '../../core/session.js';
import * as theme from '../../ui/theme.js';
import { soundButton } from '../../ui/soundtoggle.js';
import * as audio from '../../core/audio.js';
import * as sfx from '../../core/sfx.js';
import { VERSION } from '../../version.js';
import { backupState } from '../../core/backup-due.js';
import { bringRecordings, recordingsHere, saveBackup, saveRecordings, tally } from '../../ui/backup.js';
import { pageLogo } from '../../ui/logo.js';

export const title = 'Settings';

let container = null;
let caps = null;
let spendInfo = null;

export async function render(root) {
  container = root;
  sought = '';
  // A link that is about keys leads to the keys.
  if (part !== 'all' && isPart(getState().part)) part = getState().part;
  odd = [];
  lacking = [];
  recorded = null;
  copies = null;            // they were read for the last visit
  if (!fresh()) forgetList();
  forgetFree();
  draw();
  if (session.isDm()) readFree(() => { if (container?.isConnected) draw(); });
  const done = sessionStorage.getItem('toonanvil.restored');
  if (done) {
    sessionStorage.removeItem('toonanvil.restored');
    toast(done, 'ok');
  }
  // NOT a refresh: arriving at the screen should not re-probe services that
  // were probed a moment ago. Probing a local service that is not running
  // costs a real wait, and this screen used to spend three seconds of it on
  // every single visit. "Check again" below is the button that asks properly.
  // It does ask the server again, which is quick: whether this device may add
  // a key changes when a table opens.
  forget();
  caps = await capabilities();
  draw();
  // Second, and separately: what has actually been spent. Slower and less
  // important than the catalogue, so it must not hold the screen up.
  spendInfo = await spendSummary();
  draw();
}

let sliding = false;        // a finger is on the volume: a redraw would drop it
let behind = false;

function draw() {
  if (sliding) { behind = true; return; }
  keepingFocus(container, drawAll);
}

function drawAll() {
  // The page is drawn again when an answer arrives: what was opened stays open.
  const open = [...container.querySelectorAll('details[id]')].filter((d) => d.open).map((d) => d.id);
  container.innerHTML = '';
  container.append(pageLogo());
  // Wherever the keys and the cap are. At a table the server tells only the DM.
  const all = { device: [appearancePanel(), session.isDm() ? eveningPanel(draw) : null, ambiencePanel(), movedPanel()],
    copies: [storagePanel(), backupPanel()], table: [seatPanel(), rulesPanel()],
    keys: [caps?.rungs ? helpersPanel(context()) : null, connectorPanel()], about: [creditsPanel()] };
  const rows = Object.entries(all).map(([id, panels]) => [id, panels.filter(Boolean)]);
  container.append(partsRow(rows), ...(part === 'all' ? ['copies', 'device', 'table', 'keys', 'about'].flatMap((id) => all[id]).filter(Boolean) : rows.flatMap(([, panels]) => panels)));
  showPart(rows);
  for (const id of open) {
    const fold = container.querySelector(`#${id}`);
    if (fold) fold.open = true;
  }
}

/* ------------------------------------------------------------------ */
/* one part at a time                                                  */
/* ------------------------------------------------------------------ */

// All of it was thirteen windows long on a computer and nine on a phone.
const PARTS = [['device', 'This device'], ['copies', 'Copies'], ['table', 'The table'], ['keys', 'Helpers and keys'], ['about', 'About']];
const PART = 'toonanvil.settings.part';
const isPart = (id) => id === 'all' || PARTS.some(([p]) => p === id);
let part = (() => { try { const was = localStorage.getItem(PART); return isPart(was) ? was : 'device'; } catch { return 'device'; } })();
let sought = '';

// Something on this screen leads to another part of it, as the meter in the menu does.
watch('part', ({ part: to }) => {
  if (!container?.isConnected || container.dataset.rendered !== 'settings' || part === 'all' || to === part || !isPart(to)) return;
  part = to;
  sought = '';
  draw();
  window.scrollTo(0, 0);
});

function partsRow(rows) {
  const pick = (id) => {
    part = id;
    sought = '';
    try { localStorage.setItem(PART, id); } catch { /* until the page is closed */ }
    draw();
    setState({ part: id, deep: null });      // so that a link to the part before leads there again
    window.scrollTo(0, 0);
  };
  const input = el('input', { type: 'search', value: sought, placeholder: 'Find a setting', 'aria-label': 'Find a setting', 'data-keep': 'settings:find',
    onInput: () => { sought = input.value; showPart(rows); } });
  return el('div', { class: 'settings-parts' }, el('nav', { 'aria-label': 'Parts of Settings' }, [...PARTS, ['all', 'All on one page']].map(([id, name]) => el('button', {
    type: 'button', class: 'act ghost small', 'data-part': id, 'aria-current': part === id ? 'page' : null, 'data-keep': `settings:${id}`, onClick: () => pick(id) }, name))), input,
  el('p', { class: 'muted', role: 'status', hidden: true }, 'No setting has that word in it.'));
}

/** What is looked for is looked for in every part. */
function showPart(rows) {
  const words = sought.trim().toLowerCase();
  let n = 0;
  for (const [id, panels] of rows) {
    for (const panel of panels) {
      panel.hidden = words ? !panel.textContent.toLowerCase().includes(words) : part !== 'all' && part !== id;
      if (words && !panel.hidden) n += 1;
      // What was found may stand in something that is shut.
      if (words.length > 2) for (const d of panel.querySelectorAll('details')) if (d.textContent.toLowerCase().includes(words)) d.open = true;
    }
  }
  container.querySelector('.settings-parts [role=status]').hidden = !words || n > 0;
}

/** The menu changed in 3.14, and people know the old one by heart. */
function movedPanel() {
  const moves = session.isDm()
    ? [['The Stage', 'Combat'], ['The Deck', 'Campaign, at The world'], ['Prep, World, World book, Story, Setup, Lobby', 'Workshop, at the foot of the rail'], ['The rules your table plays by', 'Mechanics, in the Workshop']]
    : [['Play', 'Now for your turn, Hero for your numbers'], ['Inventory and Market', 'Pack'], ['Chronicle and Roleplay', 'Story'], ['Build, Lobby and Settings', "behind your hero's name, at the top"]];
  return el('details', { class: 'panel rivets', id: 'moved' }, el('summary', {}, 'Where did the old screens go?'),
    el('ul', {}, moves.map(([was, now]) => el('li', {}, el('strong', {}, `${was}: `), `${now}.`))));
}

function appearancePanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Appearance'));
  panel.append(el('h3', {}, 'Parchment or candlelight'));
  panel.append(el('p', { class: 'muted', style: 'font-size:14px' },
    'Parchment is the daylight look; candlelight is for the evening session. '
    + 'System follows your device.'));

  const stored = theme.stored();
  const row = el('div', { class: 'btnrow' });
  for (const [value, label] of [
    [null, 'System'], ['light', 'Parchment'], ['dark', 'Candlelight'],
  ]) {
    const on = stored === value;
    row.append(el('button', {
      class: `act ${on ? '' : 'ghost'} small`,
      onClick: () => { theme.setTheme(value); draw(); },
    }, label));
  }
  panel.append(row);

  const on = theme.classColours();
  panel.append(el('button', {
    class: 'switch', role: 'switch', 'aria-checked': String(on), style: 'margin-top:12px',
    onClick: () => { theme.setClassColours(!on); wearLook(); draw(); },
  }, 'Wear my class colours'));
  panel.append(el('p', { class: 'muted', style: 'font-size:14px;margin:2px 0 0' },
    'Your screens take the look of your hero\'s class. Off gives every hero the '
    + 'same plain look on this device.'));
  return panel;
}

/* ------------------------------------------------------------------ */

function storagePanel() {
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Storage'));
  panel.append(el('h3', {}, 'Where your work is kept'));
  // The one place the app says which version it is. Mirrored from /VERSION;
  // run.py --check and the gym refuse the mirrors drifting apart.
  panel.append(el('p', { class: 'mono muted', style: 'font-size:11px;margin:0 0 8px' },
    `Toon Anvil ${VERSION}`));

  const { dataSource, ephemeral } = getState();
  panel.append(el('p', { class: 'muted', style: 'font-size:14px' },
    ephemeral
      ? 'This is a sandbox session. Nothing is being saved.'
      : `Currently: ${dataSource === 'server' ? 'the local server, so the '
        + 'installed app and the browser tab share one set of characters'
        : 'this browser only'}.`));

  const row = el('div', { class: 'btnrow' });
  for (const [value, label] of Object.entries({
    auto: 'Automatic', server: 'Shared (local server)', local: 'This browser only',
  })) {
    const on = getDataSource() === value;
    row.append(el('button', {
      class: `act ${on ? '' : 'ghost'} small`,
      onClick: () => {
        setDataSource(value);
        toast('Saved - reload for it to take effect', 'ok');
        draw();
      },
    }, label));
  }
  panel.append(row);
  panel.append(el('p', { class: 'muted', style: 'font-size:13px;margin:10px 0 0' },
    `The server is the one this page came from: ${serverBase()}`));

  if (!ephemeral) {
    panel.append(el('button', {
      class: 'act ghost', style: 'margin-top:10px', onClick: startSandbox,
    }, 'Open a sandbox session'));
  }
  return panel;
}

/* ------------------------------------------------------------------ */

/** A backup that has been read and not yet restored: { name, file, plan }. */
let staged = null;
let busy = '';
/** What the last copy that was saved holds and could not give back as it is. Said on the day it is
 * saved, while the hero is here to be put right, and not on the day the copy is needed. */
let odd = [];

/** Do one slow thing with the buttons off, and say so if it fails. */
async function during(label, fn) {
  busy = label;
  draw();
  try { await fn(); } catch (err) { toast(err.message, 'bad'); }
  busy = '';
  draw();
}

/** Records that could not be read when a backup was asked for, as { kind, id }. */
let lacking = [];
async function save(prefix, without = false) {
  lacking = [];
  try { odd = await saveBackup(prefix, { without }); } catch (err) { lacking = err.missing || []; throw err; }
}

function chooseBackup() {
  const input = el('input', { type: 'file', accept: '.json,application/json' });
  input.addEventListener('change', () => during('Reading the file...', async () => {
    const chosen = input.files?.[0];
    if (!chosen) return;
    const got = readFile(await chosen.text(), [...await compendium('classes'), ...ownOf(getState().homebrew, 'class')].map((c) => c.id));
    if (got.error) throw new Error(got.error);
    if (!got.records) throw new Error('That file is a single hero. Import it in Build.');
    staged = { name: chosen.name, file: got, plan: await planRestore(db, got) };
  }));
  input.click();
}

async function runRestore(replace) {
  const { plan } = staged;
  if (replace) {
    const names = plan.differ.map(([, r]) => r.name || r.id);
    if (!confirm(`Replace ${tally(plan.differ)} with the versions in the file?\n\n`
      + `${names.slice(0, 12).join(', ')}${names.length > 12 ? '...' : ''}\n\n`
      + 'A backup of what you have now is saved first.')) return;
  }
  await during('Restoring...', async () => {
    if (replace) await save('toon-anvil-before-restore');
    let done;
    try { done = await restore(db, plan, { replace }); } catch (err) {
      staged = null;
      throw new Error(`The restore stopped part way: ${err.why || err.message}. Nothing was removed, `
        + 'and restoring the same file again picks up where it stopped.');
    }
    staged = null;
    sessionStorage.setItem('toonanvil.restored',
      `Restored ${done.records} saved items and ${countOf('events', done.events)}.`);
    // Every screen holds something this may have changed.
    location.reload();
  });
}

function backupPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Backup'));
  panel.append(el('h3', {}, 'Keep a copy of everything'));
  const say = (text) => panel.append(el('p', { class: 'muted', style: 'font-size:14px' }, text));
  if (session.isOpen() && !session.isDm()) {
    say("Only the DM can back up the table. Build's Export saves your own hero.");
    return panel;
  }
  say('One file with your heroes, campaigns, homebrew, maps and Story. '
    + 'It includes the DM\'s secrets and what players marked "Only me", so do not hand it to anyone. '
    + 'Books on the shelf, seats at the table and API keys are not in it, and recordings have a file of their own below.');
  const last = backupState();
  if (last.at || last.evenings) {
    say(`${last.at ? `Last saved here on ${new Date(last.at).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })}.` : 'None was saved on this device yet.'}${
      last.evenings ? ` ${last.evenings} ${last.evenings === 1 ? 'evening was' : 'evenings were'} played since.` : ''}`);
  }
  const row = el('div', { class: 'btnrow' });
  row.append(el('button', { class: 'act small', disabled: Boolean(busy),
    onClick: () => during('Saving...', () => save()) }, 'Save a backup'));
  if (!session.isOpen()) {
    row.append(el('button', { class: 'act ghost small', disabled: Boolean(busy),
      onClick: chooseBackup }, 'Restore from a file'));
  }
  panel.append(row);
  if (lacking.length) {
    panel.append(el('div', { class: 'backup-odd', role: 'alert' },
      el('p', {}, el('strong', {}, 'Nothing was saved: this cannot be read.')),
      el('ul', {}, lacking.map((m) => el('li', {}, calledIn(m)))),
      el('p', {}, 'Put back a daily copy below, or save everything else.'),
      el('button', { class: 'act ghost small', disabled: Boolean(busy), onClick: () => during('Saving...', () => save(undefined, true)) },
        lacking.length > 1 ? 'Save without them' : 'Save without it')));
  }
  if (odd.length) {
    panel.append(el('div', { class: 'backup-odd', role: 'status' },
      el('p', {}, el('strong', {}, 'The copy is saved. Put this right now, and save it again:')),
      el('ul', {}, odd.map((line) => el('li', {}, line)))));
  }
  if (session.isOpen()) say('Close the table to restore a backup.');
  if (session.isDm()) {
    const notes = (act) => import('../dm/notes-io.js').then(act).catch((err) => toast(err.message, 'bad'));
    say('Your world can also leave as Markdown notes that Obsidian opens, and come in as notes. Both are in the World book too.');
    panel.append(el('div', { class: 'btnrow' },
      el('button', { class: 'act ghost small', onClick: () => notes((io) => io.takeOut()) }, 'Take the world out as notes'),
      el('button', { class: 'act ghost small', onClick: () => notes((io) => io.bringNotes()) }, 'Bring in notes')));
  }
  if (busy) say(busy);
  if (staged && !busy) panel.append(stagedBox());
  if (db.mode === 'server') panel.append(recordingsBox(), copiesBox());
  return panel;
}

/** What the second file would hold, once the server said. */
let recorded = null;
function recordingsBox() {
  const box = el('div', { class: 'recordings', style: 'margin-top:14px' });
  const say = (text) => box.append(el('p', { class: 'muted', style: 'font-size:14px' }, text));
  box.append(el('h4', {}, 'Recordings'));
  if (!recorded) {
    recorded = {};
    recordingsHere().then((got) => { recorded = got; if (container?.isConnected) draw(); }, () => {});
  }
  const { recordings = 0, fights = 0, bytes = 0 } = recorded;
  const some = [recordings ? `${recordings} ${recordings === 1 ? 'recording' : 'recordings'}` : '', fights ? `${fights} ${fights === 1 ? 'fight' : 'fights'} stopped for the night` : ''].filter(Boolean);
  say(some.length ? `${inWords(some)} on this computer, ${Math.max(1, Math.round(bytes / 1e6))} MB. They are in no backup: save them as a second file, and keep it for yourself.`
    : 'Your own sounds and recorded lines are in no backup. There are none on this computer yet.');
  const bring = () => {
    const input = el('input', { type: 'file', accept: '.zip,application/zip' });
    input.addEventListener('change', () => input.files?.[0] && during('Bringing the recordings in...', async () => {
      const out = await bringRecordings(input.files[0]);
      recorded = null;
      toast(`${out.added} added.${out.kept ? ` ${out.kept} that are different here stayed as they are.` : ''}${out.bad ? ` ${out.bad} in the file ${out.bad === 1 ? 'is' : 'are'} damaged and not added.` : ''}`, out.bad ? 'warn' : 'ok');
    }));
    input.click();
  };
  box.append(el('div', { class: 'btnrow' },
    some.length ? el('button', { class: 'act ghost small', disabled: Boolean(busy), onClick: () => during('Packing the recordings...', saveRecordings) }, 'Save the recordings') : null,
    el('button', { class: 'act ghost small', disabled: Boolean(busy), onClick: bring }, 'Bring recordings in')));
  return box;
}

/** The daily copies the server keeps, once somebody has asked: its rows. */
let copies = null;
let storyDays = [];

async function storyBack(day) {
  const { missing } = await askCopies('/story', { day, look: true });
  if (!missing) { toast(`Nothing is missing: every line of ${dayText(day)} is in the Story.`, 'ok'); return; }
  if (!confirm(`${countOf('events', missing)} of ${dayText(day)} ${missing === 1 ? 'is' : 'are'} not in the Story now. Put ${missing === 1 ? 'it' : 'them'} back? Nothing that is there changes. Lines of a campaign you deleted since come back too.`)) return;
  const { added } = await askCopies('/story', { day });
  sessionStorage.setItem('toonanvil.restored', `${countOf('events', added)} back in the Story.`);
  location.reload();
}

async function askCopies(path = '', body = null) {
  const res = await fetch(`${serverBase()}/api/copies${path}`, {
    method: body ? 'POST' : 'GET',
    headers: { 'Content-Type': 'application/json', ...session.authHeaders() },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  const out = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(out.error || 'The server did not answer. Try again.');
  return out;
}

const dayText = (day) => new Date(`${day}T12:00`).toLocaleDateString(undefined,
  { weekday: 'long', day: 'numeric', month: 'long' });

/** A day's copy, or what a restore, or lore becoming pages, replaced at a time on that day. */
const copyText = ({ day, time }) => dayText(day)
  + (time ? `, ${time.slice(0, 2)}:${time.slice(2, 4)}, before it was replaced` : '');

async function putBack(row, copy) {
  if (!confirm(restoreQuestion(row, copyText(copy), (t) => new Date(t).toLocaleString()))) return;
  await during('Putting the copy back...', async () => {
    await askCopies('/restore', { kind: row.kind, id: row.id, day: copy.day, time: copy.time });
    copies = null;
    sessionStorage.setItem('toonanvil.restored', `${row.name} is back as on ${copyText(copy)}.`);
    location.reload();      // every screen may hold the old one
  });
}

function copiesBox() {
  const box = el('div', { class: 'daily-copies', style: 'margin-top:14px' });
  const say = (text) => box.append(el('p', { class: 'muted', style: 'font-size:14px' }, text));
  box.append(el('h4', {}, 'Daily copies'));
  say('The server keeps a copy of each hero, campaign and other record for each day it '
    + 'changed, for about two weeks, and of the whole Story for the last seven days it was open.');
  if (!copies) {
    box.append(el('button', { class: 'act ghost small', disabled: Boolean(busy),
      onClick: () => during('Looking...', async () => {
        const got = await askCopies();
        copies = copiesInOrder(got.copies);
        storyDays = got.story || [];
      }) }, 'Show daily copies'));
    return box;
  }
  if (storyDays.length) {
    const pick = el('select', { 'aria-label': 'Which day of the Story', style: 'flex:0 1 210px;width:auto' }, storyDays.map((d) => el('option', { value: d }, dayText(d))));
    box.append(el('div', { class: 'btnrow', style: 'align-items:center;margin-bottom:6px' }, el('span', { style: 'flex:1 1 160px;min-width:0' }, el('strong', {}, 'The Story')),
      pick, el('button', { class: 'act ghost small', disabled: Boolean(busy) || session.isOpen(), title: session.isOpen() ? 'Close the table first' : null,
        onClick: () => during('Looking...', () => storyBack(pick.value)) }, 'Look for lost lines')));
  }
  if (!copies.length) say('Nothing else here differs from its copies yet.');
  for (const row of copies) {
    const state = { damaged: 'Damaged', gone: 'Deleted' }[row.now];
    const line = el('div', { class: 'btnrow', style: 'align-items:center;margin-bottom:6px' },
      el('span', { style: 'flex:1 1 160px;min-width:0;overflow-wrap:anywhere' },
        el('strong', {}, row.name), ` ${nounOf(row.kind)}${state ? `. ${state}.` : ''}`));
    if (row.days.length) {
      const pick = el('select', { 'aria-label': `Which day for ${row.name}`,
        style: 'flex:0 1 210px;width:auto' },
      ...row.days.map((d, i) => el('option', { value: String(i) }, copyText(d))));
      line.append(pick, el('button', { class: 'act ghost small', disabled: Boolean(busy),
        'aria-label': `Restore ${row.name}`,
        onClick: () => putBack(row, row.days[Number(pick.value)]) }, 'Restore'));
    } else line.append(el('span', { class: 'muted' }, 'No copy was kept.'));
    box.append(line);
  }
  return box;
}

function stagedBox() {
  const { name, plan, file } = staged;
  const box = el('div', { class: 'staged',
    style: 'border-left:3px solid var(--accent);padding:4px 0 4px 14px;margin-top:14px' });
  const say = (text) => box.append(el('p', { style: 'margin:0 0 8px' }, text));
  box.append(el('p', { style: 'margin:0 0 8px' }, el('strong', {}, name),
    file.exportedAt ? `, saved ${new Date(file.exportedAt).toLocaleString()}` : ''));
  if (plan.add.length) say(`New here: ${tally(plan.add)}.`);
  if (plan.same) say(`Already here and the same: ${plan.same}.`);
  if (plan.differ.length) say(`Already here but different: ${tally(plan.differ)}.`);
  for (const w of file.warnings || []) say(w);
  if (plan.events.length) say(`${countOf('events', plan.events.length)}. Any you already have are skipped.`);
  const row = el('div', { class: 'btnrow' });
  if (plan.add.length || plan.events.length) {
    row.append(el('button', { class: 'act small', onClick: () => runRestore(false) },
      'Add what is missing'));
  }
  if (plan.differ.length) {
    row.append(el('button', { class: 'act ghost small', onClick: () => runRestore(true) },
      'Add, and replace what differs'));
  }
  row.append(el('button', { class: 'act ghost small',
    onClick: () => { staged = null; draw(); } }, 'Cancel'));
  box.append(row);
  return box;
}

/* ------------------------------------------------------------------ */

/** The rules of the table: the DM changes them, a player reads what the DM has shown. */
function rulesPanel() {
  const dm = session.isDm();
  return el('div', { class: 'panel rivets' }, el('span', { class: 'lvl' }, 'The table'),
    el('h3', {}, dm ? 'The rules of your table' : 'House rules at this table'),
    el('p', { class: 'muted', style: 'font-size:14px' }, dm ? 'Every rule the app knows, what is on, and what a change would do.'
      : 'What your DM plays in another way than the book.'),
    el('button', { class: 'act ghost', onClick: async () => (dm ? go('dm-mechanics')
      : (await import('../sheet/houserules.js')).openHouseRules()) }, dm ? 'Open Mechanics' : 'Read the house rules'));
}

function seatPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Seat'));
  panel.append(el('h3', {}, 'Player or Dungeon Master'));

  if (session.isOpen()) {
    // At a table, the table decides; a local switch would be a lie the
    // server ignores.
    panel.append(el('p', { class: 'muted', style: 'font-size:14px' },
      'A table is open - your seat there decides. '
      + `You are ${session.isDm() ? 'the Dungeon Master' : 'a player'}.`));
    const mine = dmSeatButton();
    if (mine) panel.append(mine);
    return panel;
  }

  if (session.waiting()) {
    panel.append(el('p', { class: 'muted', style: 'font-size:14px' },
      'You are a player here. The DM\'s seat is on the computer that runs the game.'));
    return panel;
  }

  const dm = session.isDm();
  panel.append(el('p', { class: 'muted', style: 'font-size:14px' },
    `This device is ${dm ? "in the DM's seat: the whole app is the "
      + "captain's screens - Stage, Screen, Deck, Prep, World, World book, Story, Mechanics, Setup"
      : "in a player's seat: the whole app is about playing"}. `
    + 'The plaque in the top bar switches it too. At a real table the '
    + 'server decides what you may change, whatever the menu shows.'));

  panel.append(el('button', {
    class: 'act' + (dm ? ' ghost' : ''),
    onClick: async () => {
      session.setLocalRole(dm ? 'player' : 'dm');
      toast(dm ? "Back to the player's seat" : "You have the DM's seat", 'ok');
      await refreshChrome();
      draw();
    },
  }, dm ? "Return to the player's seat" : "Take the DM's seat"));
  return panel;
}

/* ------------------------------------------------------------------ */

/** Ask again after a change. An answer that does not come leaves the screen as it is. */
async function recheck() {
  forget();
  const now = await capabilities();
  if (now.available || !caps?.available) caps = now; else forget();
  spendInfo = await spendSummary();
  return caps;
}

const context = () => ({ caps, spend: spendInfo, sandbox: Boolean(getState().ephemeral), redraw: draw, recheck });

function connectorPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Connectors'));
  panel.append(el('h3', {}, 'Optional, and off by default'));
  panel.append(el('p', { class: 'muted', style: 'font-size:14px' },
    'Toon Anvil works completely without any of these. They add writing, '
    + 'pictures and sound - nothing that changes a rule or a number.'));

  const note = el('div', { class: 'note' });
  note.append(el('p', { style: 'margin:0 0 6px' },
    el('strong', {}, 'Your keys, not ours.')));
  note.append(el('p', { style: 'margin:0 0 6px;font-size:14px' },
    'A key is like a password that lets this app use a service in your name. '
    + 'You get it from that company, and what the app uses there costs you '
    + 'money. Set a limit there too, and tell nobody your key.'));
  note.append(el('p', { style: 'margin:0;font-size:14px' },
    'A key you save stays on the computer that runs Toon Anvil, in the file '
    + 'secrets.json in the app\'s folder. No screen shows it again, and it is '
    + 'in no backup.'));
  panel.append(note);

  if (!caps) {
    panel.append(el('p', { class: 'muted' }, 'Checking...'));
    return panel;
  }
  const ctx = context();
  const why = whyNoKeys(ctx);
  if (why) panel.append(el('p', { class: 'keys-why', style: 'margin:12px 0' }, why));
  if (!caps.available) {
    panel.append(el('div', { class: 'empty' },
      'The local server is not running, so connectors are unavailable. Everything else still works.'));
    return panel;
  }

  for (const node of serviceSections(ctx)) panel.append(node);
  for (const node of spendSection(ctx)) panel.append(node);
  for (const node of catalogueSection(caps)) panel.append(node);

  panel.append(el('button', {
    class: 'act ghost', style: 'margin-top:12px',
    onClick: async () => {
      forget();
      caps = await capabilities({ refresh: true });
      spendInfo = await spendSummary();
      draw();
    },
  }, 'Check again'));

  if (!caps.anyConfigured) {
    panel.append(el('p', { class: 'muted', style: 'font-size:13px;margin-top:10px' },
      'Nothing is configured, which is a perfectly good place to stay. The '
      + 'cheapest thing to add is a local model: install Ollama, pull a model, '
      + 'and the writing works with no key and no bill.'));
  }
  return panel;
}
/* ------------------------------------------------------------------ */

let hearSound = null;       // ends the last panel's listening

/** How loud, for this device. `says` is the line beside the switch above it. */
function volumeRow(says) {
  const percent = () => Math.round(audio.volume() * 100);
  const slider = el('input', { type: 'range', id: 'volume', 'data-act': 'volume', min: '0', max: '100', step: '5',
    value: String(percent()), style: 'flex:1 1 160px;max-width:340px;min-height:44px' });
  const figure = el('output', { for: 'volume', style: 'min-width:4ch;font-variant-numeric:tabular-nums' });
  const note = el('p', { class: 'muted', style: 'flex-basis:100%;font-size:13px;margin:0' });
  const paint = () => {
    const now = percent();
    if (document.activeElement !== slider) slider.value = String(now);
    slider.setAttribute('aria-valuetext', now ? `${now} percent` : 'silent');
    figure.textContent = `${now}%`;
    says.textContent = audio.chosen() ? 'Sound effects are on for this device.'
      : 'Sound effects are off on this device. Turn them on here or from the '
        + 'speaker in the ribbon; the choice is remembered on this device only.';
    note.textContent = !now ? 'At 0 you hear nothing from the app.'
      : audio.chosen() ? 'For everything you hear from the app on this device.'
        : 'Sound effects are off. This still sets how loud the ambience and the sounds you play are.';
  };
  slider.addEventListener('input', () => audio.setVolume(slider.value / 100));
  // One sample when it is let go, and not one for each step of a held key.
  let sample = null;
  slider.addEventListener('change', () => {
    clearTimeout(sample);
    if (!audio.enabled() || !audio.volume()) return;
    audio.unlock();
    sample = setTimeout(() => sfx.load('dice').then(() => sfx.play('dice')).catch(() => {}), 200);
  });
  const letGo = () => {
    for (const ev of ['pointerup', 'pointercancel']) window.removeEventListener(ev, letGo, true);
    // After the slider's own change, which comes with the same release.
    setTimeout(() => {
      sliding = false;
      if (behind) { behind = false; if (container.contains(slider)) draw(); }
    }, 0);
  };
  slider.addEventListener('pointerdown', () => {
    sliding = true;
    for (const ev of ['pointerup', 'pointercancel']) window.addEventListener(ev, letGo, true);
  });
  hearSound?.();
  hearSound = audio.onChange(() => { if (slider.isConnected) paint(); });
  paint();
  return el('div', { class: 'btnrow', style: 'align-items:center;margin:0 0 14px' },
    el('label', { for: 'volume', style: 'margin:0' }, 'Volume'), slider, figure, note);
}

let ownList = null;         // its rows keep what is typed while the page is drawn again
function ownSounds() {
  const box = el('details', { class: 'own-sounds', style: 'margin-top:16px', open: Boolean(ownList?.open) }, el('summary', {}, 'Your own sounds'));
  const fill = async () => {
    ownList ||= { open: false, node: null };
    ownList.open = box.open;
    if (!box.open || box.children.length > 1) return;
    try { ownList.node ||= (await import('./sounds.js')).ownSounds(); } catch { toast('The list could not be read. Try again.', 'bad'); return; }
    box.append(ownList.node);
  };
  box.addEventListener('toggle', fill);
  if (box.open) fill();
  return box;
}

let lineList = null;
function spokenLines() {
  const box = el('details', { class: 'own-sounds', style: 'margin-top:16px', open: Boolean(lineList?.open) }, el('summary', {}, 'Spoken lines'));
  const fill = async () => {
    lineList ||= { open: false, node: null };
    lineList.open = box.open;
    if (!box.open || box.children.length > 1) return;
    try { lineList.node ||= (await import('./lines.js')).spokenLines(); } catch { toast('The list could not be read. Try again.', 'bad'); return; }
    box.append(lineList.node);
  };
  box.addEventListener('toggle', fill);
  if (box.open) fill();
  return box;
}

function ambiencePanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Ambience'));
  panel.append(el('h3', {}, 'Sound with no key and no network'));
  panel.append(el('p', { class: 'muted', style: 'font-size:14px' },
    'The beds are synthesised in the browser. The short sound effects - a '
    + 'die landing, a crit, a clock striking - are CC0 recordings bundled '
    + 'with the app (see ATTRIBUTION.md). Everything works offline.'));

  // Sound effects are a choice THIS DEVICE makes: off until tapped on, and
  // remembered here only. Five phones chiming at once is a problem.
  const sfxRow = el('div', { class: 'btnrow', style: 'align-items:center;margin:4px 0 10px' });
  sfxRow.append(soundButton());
  const sfxSays = el('span', { class: 'muted', style: 'font-size:13px;flex:1 1 220px' });
  sfxRow.append(sfxSays);
  panel.append(sfxRow, volumeRow(sfxSays));

  const row = el('div', { class: 'btnrow' });
  const current = nowPlaying();
  for (const [id, bed] of Object.entries(bedsHere())) {
    row.append(el('button', {
      class: `act ${current === id ? '' : 'ghost'} small`,
      onClick: () => {
        if (nowPlaying() === id) stopBed();
        else {
          const r = playBed(id);
          if (!r.ok) toast(r.reason, 'bad');
          r.ready?.then((said) => { if (!said.ok) { toast(said.reason, 'bad'); draw(); } });
        }
        draw();
      },
    }, bed.label));
  }
  panel.append(row);
  if (current) {
    panel.append(el('button', {
      class: 'act', style: 'margin-top:10px',
      onClick: () => { stopBed(); draw(); },
    }, 'Stop'));
  }
  // Each costs the DM money and goes to every phone, so it is the DM's.
  if (refs.seat() === 'dm') panel.append(ownSounds(), spokenLines());
  return panel;
}
