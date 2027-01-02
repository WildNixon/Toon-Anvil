/**
 * When the last backup was saved on this device, and how many evenings were played
 * since. It is a reminder and nothing depends on it, so it is kept by the browser.
 */
const KEY = 'toonanvil.backup';
export const EVENINGS = 3;

const read = () => { try { const x = JSON.parse(localStorage.getItem(KEY)); return x && typeof x === 'object' ? x : {}; } catch { return {}; } };
const write = (x) => { try { localStorage.setItem(KEY, JSON.stringify(x)); } catch { /* then nobody is reminded */ } };

export const eveningOver = () => { const x = read(); write({ ...x, evenings: (Number(x.evenings) || 0) + 1 }); };
export const backupSaved = (at = new Date().toISOString()) => write({ at, evenings: 0 });
/** { at, evenings, due }: `at` is null when none was saved here. */
export function backupState() {
  const x = read();
  const evenings = Number(x.evenings) || 0;
  return { at: typeof x.at === 'string' ? x.at : null, evenings, due: evenings >= EVENINGS };
}
