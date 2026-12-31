/**
 * A FOLDER FOR THE CAMPAIGN'S FILE. The DM picks one, once, and each time the
 * table closes the campaign's own file (campaign-file.js) is written there under
 * a name with the date and the time in it. The last ten of a campaign stay.
 *
 * Only some browsers can do this. Where one cannot, the file is one press and
 * lies with the downloads. Nothing is written before the DM picked the folder,
 * and the browser is asked for its leave again only by a press of theirs.
 *
 * WHAT IS DELETED. A file goes only when both are true: its name is in the list
 * of what this browser wrote there itself, and it is spelled exactly as nameOf()
 * spells the files of that campaign. Everything else in the folder is somebody
 * else's, also an older copy that another browser of the DM's put there.
 *
 * The folder is kept in a small database of its own: the browser's handle for it
 * can be stored nowhere else, and it is this device's and in no backup.
 */

import { longHash } from './pages.js';

export const KEEP = 10;
const STORE = 'kept';
const FOLDER = 'folder';

/** Can this browser write into a folder that is picked? */
export const canFolder = () => typeof globalThis.showDirectoryPicker === 'function' && typeof indexedDB !== 'undefined';

/* ---- what is kept ---- */

function open() {
  return new Promise((resolve, reject) => {
    const ask = indexedDB.open('toonanvil-folder', 1);
    ask.onupgradeneeded = () => ask.result.createObjectStore(STORE);
    ask.onsuccess = () => resolve(ask.result);
    ask.onerror = () => reject(ask.error);
  });
}
/** `work(value)` gives what is to be kept instead, or undefined to leave it. Both in one breath, so that two windows do not lose each other's. */
async function kept(work = () => undefined) {
  const base = await open();
  try {
    return await new Promise((resolve, reject) => {
      const deal = base.transaction(STORE, 'readwrite');
      const store = deal.objectStore(STORE);
      let now = null;
      const read = store.get(FOLDER);
      read.onsuccess = () => {
        now = read.result || null;
        const next = work(now);
        if (next === undefined) return;
        now = next;
        if (next) store.put(next, FOLDER); else store.delete(FOLDER);
      };
      deal.oncomplete = () => resolve(now);
      deal.onabort = deal.onerror = () => reject(deal.error);
    });
  } finally { base.close(); }
}

/** { handle, name, wrote: { campaign id: [file names] } }, or null when none was picked. */
export const folder = () => (canFolder() ? kept().catch(() => null) : Promise.resolve(null));
export const forgetFolder = () => kept(() => null);

/** The DM picks one. Null when they thought better of it. Another folder begins a list of its own. */
export async function pickFolder() {
  let handle;
  try { handle = await globalThis.showDirectoryPicker({ id: 'toonanvil-campaigns', mode: 'readwrite' }); } catch (err) {
    if (err?.name === 'AbortError') return null;
    throw err;
  }
  const was = await folder();
  const same = Boolean(was && await was.handle.isSameEntry?.(handle).catch(() => false));
  return kept((now) => ({ handle, name: handle.name, wrote: (same && now?.wrote) || {} }));
}

/** 'granted', 'prompt' or 'denied': may it be written in now, without a question? */
export const mayWrite = async (at) => { try { return await at.handle.queryPermission({ mode: 'readwrite' }); } catch { return 'prompt'; } };
/** The same, asked. Only a press may. */
export const askLeave = async (at) => { try { return await at.handle.requestPermission({ mode: 'readwrite' }); } catch { return 'denied'; } };

/* ---- the names ---- */

const two = (n) => String(n).padStart(2, '0');
const markOf = (id) => longHash(`file\n${id}`).slice(0, 8);
export function nameOf(campaign, at = new Date()) {
  const plain = String(campaign.name || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'campaign';
  return `${plain}-${markOf(campaign.id)}-campaign-${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())}-${two(at.getHours())}${two(at.getMinutes())}${two(at.getSeconds())}.json`;
}
/** When a file of this campaign was written, by its name, or null: it is not one that nameOf() spells. */
export const writtenAt = (campaign, name) => new RegExp(`^[a-z0-9][a-z0-9-]{0,39}-${markOf(campaign.id)}-campaign-(\\d{4}-\\d{2}-\\d{2}-\\d{6})\\.json$`).exec(String(name))?.[1] || null;

/* ---- writing ---- */

const there = (handle, name) => handle.getFileHandle(name).then(() => true, (err) => { if (err?.name === 'NotFoundError') return false; throw err; });

const WHY = {
  NotFoundError: (name) => `The folder ${name} is not there any more. Choose it again in Settings.`,
  NotAllowedError: (name) => `The browser did not let the app write in the folder ${name}.`,
  QuotaExceededError: () => 'There is no room left on that disk.',
};
const inWords = (err, name) => new Error(WHY[err?.name]?.(name) || `The file could not be written: ${err?.message || err}`);

/**
 * Write `text` there as a new file, look whether all of it arrived, and let the
 * oldest of ours go. Resolves { name, gone }. Throws in words, and then nothing was deleted.
 * `mayStay(name)` is asked once all of it is there. If it says no, the file goes again.
 */
export async function writeThere(at, campaign, text, { now = new Date(), mayStay = () => true } = {}) {
  let name;
  const bytes = new Blob([text], { type: 'application/json' });
  let ours = false;
  try {
    // Two in one second: the second one takes the next second's name.
    // eslint-disable-next-line no-await-in-loop
    for (let more = 0; !name || await there(at.handle, name); more += 1) name = nameOf(campaign, new Date(now.getTime() + more * 1000));
    const file = await at.handle.getFileHandle(name, { create: true });
    ours = true;
    const out = await file.createWritable();
    await out.write(bytes);
    await out.close();
    if ((await file.getFile()).size !== bytes.size) throw new Error('not all of it arrived');
    if (!mayStay(name)) throw new Error('it took too long');
  } catch (err) {
    // What is left of a file that did not get done is no copy.
    if (ours) await at.handle.removeEntry(name).catch(() => {});
    throw inWords(err, at.name);
  }
  const of = (all) => (Array.isArray(all?.wrote?.[campaign.id]) ? all.wrote[campaign.id] : []);
  const list = of(await kept((all) => (all ? { ...all, wrote: { ...all.wrote, [campaign.id]: [...of(all), name] } } : undefined)));
  const gone = await prune(at, campaign, list).catch(() => []);
  if (gone.length) await kept((all) => (all ? { ...all, wrote: { ...all.wrote, [campaign.id]: of(all).filter((n) => !gone.includes(n)) } } : undefined)).catch(() => {});
  return { name, gone };
}

/** The names that went, by our hand or before by somebody else's. */
async function prune(at, campaign, list) {
  const mine = [...new Set(list)].filter((n) => writtenAt(campaign, n)).sort((a, b) => writtenAt(campaign, b).localeCompare(writtenAt(campaign, a)));
  const gone = [];
  let stay = 0;
  for (const name of mine) {
    // eslint-disable-next-line no-await-in-loop
    if (!await there(at.handle, name)) gone.push(name);
    else if (stay < KEEP) stay += 1;
    // eslint-disable-next-line no-await-in-loop
    else if (await at.handle.removeEntry(name).then(() => true, () => false)) gone.push(name);
  }
  return gone;
}
