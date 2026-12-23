/**
 * Reproductions for defects that are CONFIRMED and NOT YET FIXED.
 *
 * The gym holds the line: every scenario in it passes, and a commit that
 * reddens it does not ship. That is what makes it worth anything, and it
 * is exactly why a known-but-unfixed bug cannot live there - a suite with
 * a permanent red in it stops being a gate within a week.
 *
 * So the reproductions live here instead, and the sign is inverted: a
 * scenario in this file is EXPECTED TO FAIL, and a failure is the bug
 * still being present. When a fix lands, its reproduction turns green,
 * and green here means "promote me into appgym.js and delete me from
 * this file". The to-do list is executable rather than a description.
 *
 * Open /sim/pending.html to run them. Each carries the finding id it
 * belongs to, so the report and the code agree on what is being talked
 * about.
 *
 * These import the modules they need directly rather than taking the
 * gym's ctx, so this file stands alone and does not wait on buildCtx
 * being lifted out of gym.html.
 */

const base = () => location.origin;

async function api(path, opts = {}, token = null) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers['X-Toon-Token'] = token;
  const res = await fetch(base() + path, { headers, ...opts });
  let body = {};
  try { body = await res.json(); } catch { /* empty or not json */ }
  return { status: res.status, body };
}

/** A throwaway table, so a reproduction never leans on what came before. */
async function freshTable(name = 'Pending DM') {
  await api('/api/table/close', { method: 'POST' });
  const out = await api('/api/table/open',
    { method: 'POST', body: JSON.stringify({ name }) });
  return out.body;
}

// Empty since FIGHT-4 and RAIL-1 were fixed. The next confirmed defect that
// is not fixed the same day goes here.
export const PENDING = [
];
