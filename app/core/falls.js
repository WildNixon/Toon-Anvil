/**
 * Counts that fall by themselves: at a long rest, or with each new day.
 *
 * Only the DM's screen moves them. It reads the Story for the rests, so one
 * that was taken while no DM was here is caught up when the DM is back. What was
 * counted already is in the record beside the counts, and never leaves for a
 * player (redact_rule_counts in tools/table.py builds its answer anew):
 *
 *   heard   { rests: [ids of the last lines], day, by: { <rule>: { falls, night } } }
 *
 * `by` has the rules that were listened for, with how they fall as text. One
 * that is not there, or falls in another way now, pays for nothing that was
 * before. `night` is { day, who: [heroes] } of a count of the whole table: a
 * party rests together, so everybody who rests until somebody rests again is
 * one night, whether or not the DM turns the day. Two days further on it is
 * another night in any case.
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

const falls = (rule) => JSON.stringify(list(rule.lowers).map((x) => [x.at, x.by]));
const knows = (heard, rule) => heard?.by?.[rule.id]?.falls === falls(rule);
/** Is this rest another night than the one written down? */
const another = (night, who, day) => !night || night.day < day - 1 || night.who.includes(who);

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
  const heard = {};
  const move = (rule, hero, n) => {
    const went = n > 0 ? moveIn(record, rule, hero, -n) : null;
    if (went && went.from !== went.to) moved.push({ rule: rule.id, hero, ...went });
  };
  for (const rule of rules) {
    const known = knows(had, rule);
    let night = (known && had.by[rule.id].night) || null;
    const counts = known && rule.state.on;
    if (rule.on === 'table') {
      for (const e of rests) {
        const who = e.characterId || '';
        if (another(night, who, day)) {
          night = { day, who: [who] };
          if (counts) move(rule, null, by(rule, 'long'));
        } else night = { day, who: [...night.who, who] };
      }
      if (counts) move(rule, null, by(rule, 'day') * days);
    } else if (counts) {
      for (const e of rests) if (e.characterId && reaches(rule, e.characterId)) move(rule, e.characterId, by(rule, 'long'));
      if (days) for (const h of heroes) if (reaches(rule, h.id)) move(rule, h.id, by(rule, 'day') * days);
    }
    heard[rule.id] = { falls: falls(rule), ...(night ? { night } : {}) };
  }
  // Twice as many as are looked at: a line that is taken out of the Story brings no older one back.
  record.heard = { rests: [...new Set([...list(had?.rests), ...ids])].slice(-2 * LINES), day: Math.max(day, had?.day || 0), by: heard };
  return moved;
}

let turn = Promise.resolve();
/** Look whether something is to fall, and let it. Silent where nothing falls, and for whoever is not the DM. */
export function letFall() {
  turn = turn.then(look).catch(() => {});       // the next rest, day or visit looks again
  return turn;
}

/** The heroes a new day is for: not one who belongs to another campaign, unless they have a seat here. One without a seat right now counts. */
async function heroesOf(campaign) {
  const others = new Set((await db.list('campaigns')).map((c) => c.id).filter((id) => id !== campaign.id));
  const seated = new Set((session.isOpen() ? session.current()?.profiles || [] : []).flatMap((p) => p.characterIds || []));
  return (getState().characters || []).filter((h) => !others.has(h.campaignId) || seated.has(h.id));
}

async function look() {
  const falling = () => (getState().tableRules?.list || []).filter((r) => isCount(r) && r.lowers?.length);
  if (!session.isDm() || !falling().length) return;
  const here = await activeCampaign();
  const campaign = here && await db.get('campaigns', here.id);
  if (!campaign) return;
  const lines = (await query({ type: 'rest_long' })).filter((e) => !e.campaignId || e.campaignId === campaign.id).slice(-LINES);
  const now = { lines, day: Number.isInteger(campaign.day) ? campaign.day : 1, heroes: null };
  for (const secret of [false, true]) {
    const rules = falling().filter((r) => Boolean(r.secret) === secret);
    if (!rules.length) continue;
    const kind = secret ? 'rules-dm' : 'rule-counts';
    const record = secret ? await db.get(kind, campaign.id) : await countsRecord(campaign.id);
    const news = (r) => !r?.heard || r.heard.day < now.day || rules.some((x) => !knows(r.heard, x)) || lines.some((e) => !list(r.heard.rests).includes(e.id));
    if (!record || !news(record)) continue;
    now.heroes ||= await heroesOf(campaign);
    let moved = [];
    const saved = await changeRecord(kind, record, (r) => { moved = news(r) ? fall(r, rules, now) : []; return r; });
    if (secret) await heardOwnRules(saved); else await heardCounts(saved);
    if (!secret && moved.length) {
      await logAll(moved.map(({ hero, ...m }) => ['rule_step', { ...m, ...(hero ? { hero } : {}), day: now.day }, { campaignId: campaign.id, characterId: hero }]));
    }
  }
}
