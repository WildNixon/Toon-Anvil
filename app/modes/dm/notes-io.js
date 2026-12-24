/**
 * NOTES IN AND OUT - an Obsidian folder, .md files or a zip into the World
 * book, and the whole world out as one zip of notes.
 *
 * core/markdown.js says what a note looks like and what each becomes, and
 * core/zip.js reads and writes the zip. Here is what is asked of the DM, and
 * the saving. Files are read on this device and nothing is fetched.
 *
 * Nothing is saved before the DM has seen what each file becomes. Of an entry
 * that is here already only what was edited in the file changes, and what that
 * is, and what stays because it changed here too, is said beside it
 * (core/notes-merge.js). Every entry
 * is saved by itself under an id worked out from its file, so whoever stops
 * half way starts again and finds what is there.
 */

import { el, keeping, toast } from '../../core/store.js';
import { changeRecord, db, serverBase } from '../../core/db.js';
import { activeCampaign, castOf, changeCampaign, listCampaigns } from '../../core/campaign.js';
import { PAGE_KINDS, loreOf, moveLore } from '../../core/pages.js';
import { authHeaders } from '../../core/session.js';
import { asPicture, fileName, isImage, pathOf, picturesOf, planNotes, readNote, toBase64, topless, worldToFiles } from '../../core/markdown.js';
import { wordsFor } from '../../core/notes-merge.js';
import { makeZip, readZip } from '../../core/zip.js';
import { saved as tellLinks } from '../../ui/links.js';
import { askSheet } from '../../ui/kit.js';

const MB = 1024 * 1024;
export const LIMITS = { files: 50000, notes: 10000, note: 4 * MB, text: 100 * MB, picture: 16 * MB, pictures: 300 * MB };

const many = (n, one, more = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : more}`;
const inWords = (list) => (list.length < 2 ? list.join('') : `${list.slice(0, -1).join(', ')} and ${list.at(-1)}`);
const breath = () => new Promise((r) => { setTimeout(r); });
const say = (text, more = {}) => el('p', { class: 'fine', ...more }, text);
const NAMES = { lore: ['Lore', 'lore page'], place: ['Place', 'place'], quest: ['Quest', 'quest'], handout: ['Handout', 'handout'],
  event: ['Event', 'event'],
  people: ['Person', 'person', 'people'], factions: ['Faction', 'faction'], places: ['Region', 'region'] };

let dressed = null;
/** The sheet is not shown before its style sheet is here. */
const dress = () => {
  dressed ??= new Promise((resolve, reject) => {
    const link = el('link', { rel: 'stylesheet', href: new URL('./notes-io.css', import.meta.url).href, onLoad: resolve,
      onError: () => { link.remove(); dressed = null; reject(new Error('That did not open. Try again.')); } });
    document.head.append(link);
  });
  return dressed;
};

/* ------------------------------------------------------------------ */
/* the world as it is here                                             */
/* ------------------------------------------------------------------ */

async function readWorld() {
  const campaign = await activeCampaign();
  if (!campaign) throw new Error('Begin a campaign on the Deck first. Notes belong to one.');
  const [campaigns, people, pages] = await Promise.all([listCampaigns(), db.list('npcs'), db.list('pages')]);
  return { campaign, campaigns, people, pages };
}

/** A record with its picture in it. A server may hand over an address instead. */
async function whole(rec) {
  let out = rec;
  for (const [k, v] of Object.entries(rec)) {
    if (!v || typeof v !== 'object' || typeof v.url !== 'string' || !v.url.startsWith('/api/')) continue;
    // eslint-disable-next-line no-await-in-loop
    const res = await fetch(serverBase() + v.url, { headers: authHeaders() });
    if (!res.ok) throw new Error(`The picture of ${rec.name || 'an entry'} could not be read. Try again.`);
    // eslint-disable-next-line no-await-in-loop
    out = { ...out, [k]: `data:${v.type};base64,${toBase64(new Uint8Array(await res.arrayBuffer()))}` };
  }
  return out;
}
const wholes = async (list) => { const out = []; for (const r of list) out.push(await whole(r)); return out; }; // eslint-disable-line no-await-in-loop

/* ------------------------------------------------------------------ */
/* out                                                                 */
/* ------------------------------------------------------------------ */

/** { blob, name, count, damaged } */
export async function copyOut() {
  const world = await readWorld();
  if (loreOf(world.campaign).length) {        // from before there were pages
    world.campaign = await moveLore(world.campaign);
    world.pages = await db.list('pages');
  }
  const { campaign } = world;
  const all = [castOf(world.people, campaign), castOf(world.pages, campaign)];
  const damaged = all.flat().filter((r) => r._error).length;
  const [people, pages] = await Promise.all(all.map((l) => wholes(l.filter((r) => !r._error))));
  const heroes = new Map((await db.list('characters')).map((h) => [h.id, h.name || 'Unnamed']));
  const { files, count } = worldToFiles({ campaign, people, pages, heroes });
  return { blob: makeZip(files), count, damaged, name: `${fileName(campaign.name)} ${new Date().toISOString().slice(0, 10)}.zip` };
}

export async function takeOut() {
  await dress();
  await askSheet('Take a copy out', (done) => {
    const status = say('', { role: 'status' });
    const save = el('button', { type: 'button', class: 'act sheet-act', onClick: async () => {
      save.disabled = true;
      status.textContent = 'Writing the notes...';
      try {
        const { blob, name, count, damaged } = await copyOut();
        const a = el('a', { href: URL.createObjectURL(blob), download: name });
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 60000);
        toast(`${many(count, 'note')} saved in ${name}`, 'ok');
        if (!damaged) { done(true); return; }
        status.textContent = `${many(damaged, 'entry is', 'entries are')} damaged and not in it. A daily copy can be put back in Settings.`;
      } catch (err) { status.textContent = err.message || String(err); }
      save.disabled = false;
    } }, 'Save the copy');
    return el('div', { class: 'notes-io' },
      say('One zip of Markdown notes, with a note for each person, page, region and faction. Unpack it and open the folder in Obsidian, or in any text editor.'),
      say('This is the DM\'s copy. It says who may read each text and has every secret in it, so do not hand it to a player. The Story and what players wrote are not in it.'),
      status, save);
  });
}

/* ------------------------------------------------------------------ */
/* in: reading the files                                               */
/* ------------------------------------------------------------------ */

const NOTE = /\.(?:md|markdown)$/i;

function wordsOf(bytes) {
  const wide = bytes[0] === 0xff && bytes[1] === 0xfe ? 'utf-16le' : bytes[0] === 0xfe && bytes[1] === 0xff ? 'utf-16be' : null;
  if (wide) return { text: new TextDecoder(wide).decode(bytes), odd: false };
  try { return { text: new TextDecoder('utf-8', { fatal: true }).decode(bytes), odd: false }; } catch { return { text: new TextDecoder().decode(bytes), odd: true }; }
}

/**
 * Read what was chosen. { notes, left: [{ path, why }], pictures, others }:
 * `pictures` and `others` are how many files were not looked at.
 */
export async function readChosen(files, { tell = () => {}, stopped = () => false } = {}) {
  const left = [];
  let list = [];
  const most = `At most ${LIMITS.files.toLocaleString()} can be looked at. Choose a folder inside it.`;
  if (files.length > LIMITS.files) throw new Error(`That is ${files.length.toLocaleString()} files. ${most}`);
  for (const f of files) {
    const path = f.webkitRelativePath || f.name;
    if (!f.webkitRelativePath && /\.zip$/i.test(f.name)) {
      let inside;
      // eslint-disable-next-line no-await-in-loop
      try { inside = await readZip(f, { most: LIMITS.files }); } catch (err) {
        throw new Error(err.zip ? `${f.name} cannot be read. ${err.message}` : `${f.name} cannot be read. Choose it again.`);
      }
      list.push(...inside);
    } else {
      list.push({ path, size: f.size, read: async (limit) => {
        if (f.size > limit) throw new Error('it is too large');
        return new Uint8Array(await f.arrayBuffer());
      } });
    }
  }
  // Obsidian's own settings, a Mac's shadow files, what was thrown away.
  list = list.map((f) => ({ ...f, names: pathOf(f.path) }))
    .filter((f) => f.names.length && !f.names.some((s) => s.startsWith('.') || s === '__MACOSX'));
  topless(list);
  const notes = [];
  const seen = new Set();
  const isNote = list.filter((f) => NOTE.test(f.path));
  if (isNote.length > LIMITS.notes) {
    throw new Error(`That is ${isNote.length.toLocaleString()} notes, and ${LIMITS.notes.toLocaleString()} is the most at a time. Choose a folder inside it.`);
  }
  let total = 0;
  for (const [i, f] of isNote.entries()) {
    if (stopped()) return null;
    if (i % 40 === 0) { tell(i, isNote.length); await breath(); }       // eslint-disable-line no-await-in-loop
    const path = f.names.join('/');
    try {
      if (seen.has(path)) throw new Error('there are two of it, and the first is taken');
      seen.add(path);
      if (total >= LIMITS.text) throw new Error('that is more text than can come in at a time. Bring in the rest afterwards');
      // eslint-disable-next-line no-await-in-loop
      const bytes = await f.read(LIMITS.note);
      total += bytes.length;
      const { text, odd } = wordsOf(bytes);
      if (text.slice(0, 2000).includes('\u0000')) throw new Error('it is not text');
      const note = readNote(path, text);
      if (odd) note.odd = true;
      notes.push(note);
    } catch (err) { left.push({ path, why: err.message === 'it is too large' ? `it is larger than ${LIMITS.note / MB} MB` : err.message || 'it cannot be read' }); }
  }
  // Pictures only for the notes of ours that hold one.
  const held = new Map(list.filter((f) => f.names[0] === 'Pictures').map((f) => [f.names.join('/'), f]));
  let room = LIMITS.pictures;
  let taken = 0;
  for (const note of notes) {
    for (const [field, path] of picturesOf(note)) {
      if (stopped()) return null;
      const f = held.get(path.normalize('NFC'));
      let data = null;
      try {
        // eslint-disable-next-line no-await-in-loop
        const bytes = f && room > 0 ? await f.read(Math.min(room, LIMITS.picture)) : null;
        if (bytes) { room -= bytes.length; data = asPicture(path, bytes); }
      } catch { /* said below */ }
      if (data) { note.rec[field] = data; taken += 1; } else {
        delete note.rec[field];
        note.noPicture = f ? 'could not be read' : 'was not among the files';
      }
    }
  }
  const pictures = list.filter((f) => isImage(f.path)).length - taken;
  return { notes, left, pictures, others: list.length - isNote.length - pictures - taken };
}

/* ------------------------------------------------------------------ */
/* in: saving                                                          */
/* ------------------------------------------------------------------ */

/** An entry with its pictures in it, when a server gave their addresses and they are the ones that were read. */
function filled(now, listed, whole) {
  const at = Object.keys(now).filter((k) => typeof now[k]?.url === 'string' && now[k].url === listed?.[k]?.url && typeof whole?.[k] === 'string');
  return { ...now, ...Object.fromEntries(at.map((k) => [k, whole[k]])) };
}
/** What `row` makes of it, and a picture that stays goes back as its address. */
function applied(row, now, world) {
  const find = (list) => (list || []).find((r) => r.id === row.had.id);
  const full = filled(now, find(world[row.group]), find(world.seen?.[row.group]));
  const next = row.apply(full);
  for (const k of Object.keys(now)) if (now[k] !== full[k] && next[k] === full[k]) next[k] = now[k];
  return next;
}

/**
 * Save what the plan says. { done: [row], failed: [{ row, why }], stopped }.
 * Stops at the first silence: a server that is gone is not asked a thousand
 * times. One entry that is refused does not stop the others.
 */
export async function bringIn(plan, world, { replace = false, tell = () => {} } = {}) {
  const rows = plan.rows.filter((r) => r.state === 'new' || (replace && r.state === 'changed'));
  const done = [];
  const failed = [];
  let stopped = null;
  const missed = (list, err) => {
    failed.push(...list.map((row) => ({ row, why: err.message || String(err) })));
    if (!err.status) stopped = err;
  };
  const inCampaign = rows.filter((r) => r.group === 'places' || r.group === 'factions');
  if (inCampaign.length) {
    try {
      await changeCampaign(world.campaign, (c) => {
        for (const row of inCampaign) {
          const key = row.group === 'places' ? 'regions' : 'factions';
          const list = Array.isArray(c[key]) ? c[key] : [];
          const id = row.had?.id || row.id;
          c[key] = list.some((x) => x?.id === id) ? (row.state === 'new' ? list : list.map((x) => (x?.id === id ? row.apply(x) : x))) : [...list, row.rec];
          if (key === 'regions' && !c.currentRegionId) c.currentRegionId = id;
        }
      });
      done.push(...inCampaign);
    } catch (err) { missed(inCampaign, err); }
  }
  const rest = rows.filter((r) => !inCampaign.includes(r));
  const KIND = { people: 'npcs', pages: 'pages' };
  const now = new Date().toISOString();
  const one = async (row) => {
    if (stopped) return;
    const kind = KIND[row.group];
    try {
      if (row.state === 'new') await db.add(kind, { ...row.rec, campaignId: world.campaign.id, ...(row.note.own ? {} : { createdAt: now }) });
      else await changeRecord(kind, world[row.group].find((r) => r.id === row.had.id), (now) => applied(row, now, world));
      done.push(row);
    } catch (err) { missed([row], err); }
  };
  // A few at a time: one computer is answering, and there may be thousands.
  for (let i = 0; i < rest.length && !stopped; i += 6) {
    tell(done.length, rows.length);
    // eslint-disable-next-line no-await-in-loop
    await Promise.all(rest.slice(i, i + 6).map(one));
  }
  if (done.length) tellLinks('campaigns', 'npcs', 'pages');
  return { done, failed, stopped, wanted: rows.length };
}

/* ------------------------------------------------------------------ */
/* in: what the DM is shown                                            */
/* ------------------------------------------------------------------ */

const ROWS = 100;

/** `after` runs when something was saved, also after the sheet was closed. */
export async function bringNotes({ after = () => {} } = {}) {
  await dress();
  let open = true;
  await askSheet('Bring in notes', () => {
    const box = el('div', { class: 'notes-io' });
    let world = null;
    let read = null;
    let plan = null;
    let shown = ROWS;
    const as = new Map();
    const pick = { readers: false, replace: false };
    const paint = (...nodes) => box.replaceChildren(...nodes.flat().filter(Boolean));
    const button = (label, onClick, more = {}) => el('button', { type: 'button', class: 'act', onClick, ...more }, label);
    const wait = (words) => paint(say(words, { role: 'status' }));

    function start(why = null) {
      const choose = (folder) => {
        const input = el('input', { type: 'file', multiple: true, ...(folder ? { webkitdirectory: true } : { accept: '.md,.markdown,.zip,text/markdown,application/zip' }) });
        input.addEventListener('change', () => take([...input.files]));
        input.click();
      };
      paint(why && el('p', { class: 'notes-wrong', role: 'alert' }, why),
        say('Choose a folder of Markdown notes, some .md files, or a .zip of them. An Obsidian folder works as it is.'),
        say('You see what each note becomes before anything is saved. Everything comes in hidden from players. The files are read on this device and are not sent anywhere else.'),
        el('div', { class: 'btnrow' },
          'webkitdirectory' in HTMLInputElement.prototype ? button('Choose a folder', () => choose(true)) : null,
          button('Choose files or a zip', () => choose(false))));
    }

    async function take(files) {
      if (!files.length) return;
      try {
        wait('Reading the files...');
        const got = await readChosen(files, { stopped: () => !open || !box.isConnected, tell: (n, of) => wait(`Reading ${n.toLocaleString()} of ${of.toLocaleString()} notes...`) });
        if (!got) return;
        read = got;
        if (!read.notes.length && !read.left.length) { start('There are no Markdown notes in that.'); return; }
        as.clear();
        pick.readers = false;
        pick.replace = false;
        shown = ROWS;
        await look();
      } catch (err) { start(err.message || String(err)); }
    }

    async function look() {
      world = await readWorld();
      if (read.notes.some((n) => n.own && Object.values(n.rec).some((v) => typeof v === 'string' && v.startsWith('data:')))) {
        world.seen = { people: await wholes(world.people), pages: await wholes(world.pages) };
      }
      redo();
    }
    function redo() {
      plan = planNotes(read.notes, { ...world, ...world.seen }, { readers: pick.readers, as });
      keeping(box, preview);
    }

    const tick = (key, label) => el('label', { class: 'notes-tick' }, el('input', { type: 'checkbox', checked: pick[key], 'data-keep': `notes:${key}`,
      onChange: (e) => { pick[key] = e.target.checked; redo(); } }), el('span', {}, label));
    const fold = (key, title, lines) => (lines.length ? el('details', { class: 'desk-fold', 'data-keep': `notes:${key}` }, el('summary', {}, title),
      el('ul', {}, lines.slice(0, 200).map((l) => el('li', {}, l))), lines.length > 200 ? say(`And ${(lines.length - 200).toLocaleString()} more.`) : null) : null);

    function preview() {
      const of = (state) => plan.rows.filter((r) => r.state === state);
      const [fresh, here, changed] = [of('new'), of('same'), of('changed')];
      const left = [...of('left').map((r) => ({ path: r.path, why: r.why, dm: as.get(r.path) === 'skip' })), ...read.left];
      const kinds = Object.entries(NAMES).map(([k, [, one, more]]) => [fresh.filter((r) => r.kind === k).length, one, more]).filter(([n]) => n);
      const coming = fresh.length + (pick.replace ? changed.length : 0);
      // Edited in the file and here too, and nothing of it can be taken.
      const stay = here.filter((r) => r.does && (r.does.kept?.length || r.does.asks?.length));
      const list = [...changed, ...stay, ...fresh, ...plan.rows.filter((r) => as.get(r.path) === 'skip')];
      const odd = read.notes.filter((n) => n.odd || n.badFront);
      const missing = read.pictures + plan.images;
      paint(
        el('p', { class: 'notes-sum', role: 'status' }, fresh.length ? `${inWords(kinds.map((k) => many(...k)))} will come in${pick.readers ? '' : ', hidden from players'}.` : 'Nothing new in these notes.'),
        here.length ? say(`${many(here.length, 'is', 'are')} here already and stay${here.length === 1 ? 's' : ''} as ${here.length === 1 ? 'it is' : 'they are'}.`) : null,
        changed.length ? tick('replace', `Also bring in ${many(changed.length, 'note')} that you have already. Only what was changed in the files changes here, and each one below says what that is.${pick.readers ? '' : ' Words from a file are hidden from players until you show them.'}`) : null,
        here.some((r) => r.note.noPicture) ? say('Pictures that were not among the files stay as they are here.') : null,
        read.notes.some((n) => n.own) ? tick('readers', 'Take who can read what from the files too. Leave this off, and all of it is only yours until you show it.') : null,
        missing ? say(`${many(missing, 'picture is', 'pictures are')} left out. The text says where one was.`) : null,
        read.others ? say(`${many(read.others, 'other file', 'other files')}, not Markdown, ${read.others === 1 ? 'is' : 'are'} left out.`) : null,
        fold('lost', `${many(plan.lost.length, 'name leads', 'names lead')} nowhere and stay${plan.lost.length === 1 ? 's' : ''} as text`, plan.lost.map((l) => `${l.name}, in ${l.in[0]}${l.in.length > 1 ? ` and ${many(l.in.length - 1, 'more')}`.replace('mores', 'more') : ''}`)),
        fold('left', `${many(left.length, 'file')} left out`, left.map((l) => `${l.path}: ${l.why}`)),
        fold('odd', `${many(odd.length, 'note')} to look at`, odd.map((n) => `${n.path}: ${n.odd ? 'some letters could not be read' : 'the lines at the top could not be read, so they are in the text'}`)),
        list.length ? el('div', { class: 'notes-rows' }, list.slice(0, shown).map(rowOf)) : null,
        list.length > shown ? button('Show more', () => { shown += 500; keeping(box, preview); }, { class: 'act ghost small' }) : null,
        el('div', { class: 'btnrow notes-acts' },
          button(coming ? `Bring in ${many(coming, 'note')}` : 'Nothing to bring in', () => save(), { disabled: !coming }),
          button('Choose something else', () => start(), { class: 'act ghost' })));
    }

    /** What the file does to one that is here, and what it cannot do, in words. */
    function doesOf(r) {
      const d = r.does || {};
      const what = (keys) => inWords(wordsFor(keys));
      const old = r.note.own && !r.note.was;
      return [
        d.took?.length ? `Changes ${what(d.took)}.` : null,
        d.gone?.length ? `Removes from ${what(d.gone)} what was taken out in the file.` : null,
        d.both?.length ? `${old ? 'Reads differently here' : 'Changed here too'}: ${what(d.both)}. Both wordings stay.` : null,
        d.kept?.length ? `${old ? 'Different here' : 'Changed here too'}, and stays as it is here: ${what(d.kept)}.` : null,
        d.asks?.length ? `Players see ${what(d.asks)} of every region, so that comes only with who can read what.` : null,
        d.hid && r.state === 'changed' ? 'Players can see it now. What changes is hidden from them.' : null,
        r.note.noPicture && r.state !== 'left' ? `Its picture ${r.note.noPicture}. ${r.had ? 'The one here stays.' : 'It comes in without one.'}` : null,
      ].filter(Boolean);
    }

    function rowOf(r) {
      const note = r.note;
      const kinds = note.own ? [r.kind] : [...PAGE_KINDS.filter((k) => k !== 'recap'), 'people', 'factions'];
      const chosen = as.get(r.path) || (r.state === 'left' ? 'skip' : r.kind);
      const skip = r.state === 'changed' || r.state === 'same' ? null : el('select', { 'aria-label': `What ${r.name} becomes`, 'data-keep': `notes:as:${r.path}`,
        onChange: (e) => { as.set(r.path, e.target.value); redo(); } },
      kinds.map((k) => el('option', { value: note.own ? 'as-it-is' : k, selected: chosen !== 'skip' && k === r.kind }, NAMES[k]?.[0] || 'Page')),
      el('option', { value: 'skip', selected: chosen === 'skip' }, 'Leave out'));
      return el('div', { class: `notes-row${r.state === 'left' ? ' is-left' : ''}` }, el('div', {}, el('strong', {}, r.name),
        el('span', { class: 'notes-from' }, r.path), r.why && r.state !== 'left' ? el('span', { class: 'notes-from' }, r.why) : null,
        doesOf(r).map((words) => el('span', { class: 'notes-does' }, words))),
      skip || el('span', { class: 'notes-from' }, r.state === 'same' ? 'Stays as it is' : 'Here already'));
    }

    async function save() {
      const { readers } = pick;
      let out;
      try {
        out = await bringIn(plan, world, { replace: pick.replace, tell: (n, of) => wait(`Saved ${n.toLocaleString()} of ${of.toLocaleString()}...`) });
      } catch (err) { start(err.message || String(err)); return; }
      const { done, failed, wanted } = out;
      const words = failed.length ? `${done.length.toLocaleString()} of ${many(wanted, 'note')} came in.`
        : `${many(done.length, 'note')} came in${readers ? '' : done.some((r) => r.state !== 'new') ? '. The words from the files are hidden from players' : ', hidden from players'}.`;
      if (done.length) await Promise.resolve(after()).catch(() => {});
      if (!open) { toast(failed.length ? `${words} Bring them in again for the rest.` : words, failed.length ? 'bad' : 'ok'); return; }
      const close = box.parentElement?.lastElementChild;
      if (close) close.textContent = 'Close';
      paint(el('p', { class: 'notes-sum', role: 'status' }, words),
        failed.length ? el('p', { class: 'notes-wrong', role: 'alert' }, `The rest is not saved. ${failed[0].why}`) : null,
        failed.length ? say('What came in is safe. Trying again brings in what is missing and doubles nothing.') : null,
        failed.length ? fold('done', `${many(done.length, 'note')} saved`, done.map((r) => r.name)) : null,
        failed.length ? fold('failed', `${many(wanted - done.length, 'note')} not saved`, plan.rows.filter((r) => (r.state === 'new' || (pick.replace && r.state === 'changed')) && !done.includes(r)).map((r) => r.name)) : null,
        el('div', { class: 'btnrow' }, failed.length ? button('Try again', async () => {
          wait('Looking at what is here...');
          try { await look(); await save(); } catch (err) { start(err.message || String(err)); }
        }) : button('Bring in more', () => start(), { class: 'act ghost' })));
    }

    start();
    return box;
  });
  open = false;
}
