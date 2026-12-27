/**
 * Counts that fall by themselves: at a long rest, or with each new day.
 *
 * Only the DM's screen moves them. It reads the Story for the rests, so one
 * that was taken while no DM was here is caught up when the DM is back. What was
 * counted already is in the record beside the counts, and never leaves for a
 * player (redact_rule_counts in tools/table.py builds its answer anew):
 *
 *   heard   { rests: [ids of the last lines], day, table: { <rule>: day } }
 *
 * The step is worked out in changeRecord() on the record as it is saved, so two
 * screens of the DM that hear the same rest count it once.
 */

import { activeCampaign, countsRecord, heardCounts, heardOwnRules } from './campaign.js';
import { changeRecord, db } from './db.js';
import { logAll, query } from './events.js';
import * as session from './session.js';
import { getState } from './store.js';
import { reaches } from './tablerules.js';
import { isCount, moveIn } from './trackers.js';

const LINES = 50;
const by = (rule, at) => (rule.lowers || []).filter((x) => x.at === at).reduce((n, x) => n + x.by, 0);
const list = (x) => (Array.isArray(x) ? x : []);

/**
 * What the rests in `lines` and the day do to a record's counts. The record is
 * changed, and what moved comes back: [{ rule, hero, from, to }]. The first time
 * nothing falls: what came before the count was made is not its business.
 */
export function fall(record, rules, { lines, day, heroes }) {
  const had = record.heard;
  const ids = lines.map((e) => e.id);
  const rests = had ? lines.filter((e) => !list(had.rests).includes(e.id)) : [];
  const days = had && Number.isInteger(had.day) ? Math.max(0, day - had.day) : 0;
  const moved = [];
  const tables = { ...had?.table };
  const move = (rule, hero, n) => {
    const went = n > 0 ? moveIn(record, rule, hero, -n) : null;
    if (went && went.from !== went.to) moved.push({ rule: rule.id, hero, ...went });
  };
  for (const rule of rules.filter((r) => r.state.on)) {
    if (rule.on === 'table') {
      // A party rests together: four heroes who sleep are one night of the table.
      if (by(rule, 'long') && rests.length && tables[rule.id] !== day) { move(rule, null, by(rule, 'long')); tables[rule.id] = day; }
      move(rule, null, by(rule, 'day') * days);
    } else {
      for (const e of rests) if (e.characterId && reaches(rule, e.characterId)) move(rule, e.characterId, by(rule, 'long'));
      if (days) for (const h of heroes) if (reaches(rule, h.id)) move(rule, h.id, by(rule, 'day') * days);
    }
  }
  // Twice as many as are looked at: a line that is taken out of the Story brings no older one back.
  record.heard = { rests: [...new Set([...list(had?.rests), ...ids])].slice(-2 * LINES), day: Math.max(day, had?.day || 0), table: tables };
  return moved;
}

let turn = Promise.resolve();
/** Look whether something is to fall, and let it. Silent where nothing falls, and for whoever is not the DM. */
export function letFall() {
  turn = turn.then(look).catch(() => {});       // the next rest, day or visit looks again
  return turn;
}

async function look() {
  const falling = () => (getState().tableRules?.list || []).filter((r) => isCount(r) && r.lowers?.length);
  if (!session.isDm() || !falling().length) return;
  const here = await activeCampaign();
  const campaign = here && await db.get('campaigns', here.id);
  if (!campaign) return;
  const lines = (await query({ type: 'rest_long' })).filter((e) => !e.campaignId || e.campaignId === campaign.id).slice(-LINES);
  const now = { lines, day: Number.isInteger(campaign.day) ? campaign.day : 1, heroes: getState().characters || [] };
  const news = (r) => !r?.heard || r.heard.day < now.day || lines.some((e) => !list(r.heard.rests).includes(e.id));
  for (const secret of [false, true]) {
    const rules = falling().filter((r) => Boolean(r.secret) === secret);
    if (!rules.length) continue;
    const kind = secret ? 'rules-dm' : 'rule-counts';
    const record = secret ? await db.get(kind, campaign.id) : await countsRecord(campaign.id);
    if (!record || !news(record)) continue;
    let moved = [];
    const saved = await changeRecord(kind, record, (r) => { moved = news(r) ? fall(r, rules, now) : []; return r; });
    if (secret) await heardOwnRules(saved); else await heardCounts(saved);
    if (!secret && moved.length) {
      await logAll(moved.map(({ hero, ...m }) => ['rule_step', { ...m, ...(hero ? { hero } : {}), day: now.day }, { campaignId: campaign.id, characterId: hero }]));
    }
  }
}
