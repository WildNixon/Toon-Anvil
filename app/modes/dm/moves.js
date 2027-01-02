/**
 * THE WORLD MOVES, on the Campaign tab: what each faction wants, one turn worked out at
 * a time, and what came of it for the DM to keep or leave. The rules, and what
 * is saved where, are at the top of core/moves.js.
 */

import { el, getState, sources, toast } from '../../core/store.js';
import { partyNow } from '../../core/party.js';
import * as sfx from '../../core/sfx.js';
import { compendiumWithCustom } from '../../core/db.js';
import { changeCampaign, logStanding } from '../../core/campaign.js';
import { calendarOf, dayWords } from '../../core/calendar.js';
import { derive } from '../../core/derive.js';
import { logAfter } from '../../core/events.js';
import { longHash } from '../../core/pages.js';
import {
  AIMS, EVERY, FOLK, SIZES, STRENGTHS, begin, deedsOf, everyOf, fromToday, isOn, keepMove, leaveIn, muster, nextTurn, offersOf,
  powerOf, prepareFight, questFrom, rollAgain, setParty, setPower, sizeOf, undoMove, workOut,
} from '../../core/moves.js';
import { linkedIn } from '../../ui/links.js';
import { dayPanel, once, readEvents, todayOf } from './days.js';
import { questsOf, readQuests, repaintQuests } from './quests.js';
import { bookLink } from './shared.js';

const signed = (n) => `${n > 0 ? '+' : ''}${n}`;
const cap = (s) => s[0].toUpperCase() + s.slice(1);
const factionOf = (c, id) => (c.factions || []).find((f) => f.id === id);
const regionOf = (c, id) => (c.regions || []).find((r) => r.id === id);

/** `desk()` is { campaign, keep(saved) }, asked for at each paint. */
export function movesPanel(desk) {
  return dayPanel(() => {
    const { campaign } = desk();
    if (!campaign) return [];
    const head = el('span', { class: 'lvl' }, 'The world moves');
    return isOn(campaign) ? [head, ...running(campaign, desk)] : [head, ...asleep(campaign, desk)];
  }, { class: 'panel rivets moves-panel', 'data-moves': '' });
}

const press = (label, attrs) => el('button', { class: 'act ghost small', type: 'button', ...attrs }, label);

/** Change the campaign from a button of this panel. */
const change = (desk, key, fn, said = '') => once(`moves:${key}`, async () => {
  desk().keep(await changeCampaign(desk().campaign, (c) => { fn(c); }));
}, said);

function asleep(campaign, desk) {
  const some = (campaign.factions || []).length || (campaign.regions || []).length;
  return [el('p', { class: 'muted fine' }, 'Your factions act while the heroes are busy elsewhere. Each takes one turn a week: a roll, what came of it, '
    + 'a rumour, a hook and a fight that fits the party. Nothing happens until you keep it, and players see none of this.'),
  some ? el('button', { class: 'act', type: 'button', 'data-keep': 'moves:begin',
    onClick: () => {
      const seed = crypto.getRandomValues(new Uint32Array(1))[0];
      change(desk, 'begin', (c) => begin(c, seed, questsOf(c)));
    } }, 'Let them move')
    : el('p', { class: 'fine' }, 'Add a faction or a region first.')];
}

/* ------------------------------------------------------------------ */
/* who wants what                                                      */
/* ------------------------------------------------------------------ */

function select(key, label, options, value, onChange) {
  return el('select', { 'aria-label': label, 'data-keep': `moves:${key}`, onChange: (e) => onChange(e.target.value) },
    options.map(([v, words]) => el('option', { value: String(v), selected: String(v) === String(value) }, words)));
}

function factionLine(campaign, f, desk, deed) {
  const p = powerOf(campaign, f.id);
  const size = sizeOf(campaign);
  const set = (patch) => change(desk, `set:${f.id}:${Object.keys(patch)[0]}:${Object.values(patch)[0]}`, (c) => setPower(c, f.id, patch));
  const field = (label, node) => el('label', { class: 'moves-field' }, el('span', { class: 'fine' }, label), node);
  return el('div', { class: 'desk-row moves-faction' },
    el('div', { class: 'grow' }, el('strong', {}, bookLink('factions', f.id, f.name)),
      el('span', { class: 'fine muted' }, p.aim === 'none' ? ' stays out of it' : ` ${AIMS[p.aim].toLowerCase()} · ${STRENGTHS[p.strength].toLowerCase()} · plan ${p.plan} of ${size}`)),
    p.aim === 'none' ? null : select(`party:${f.id}`, `What the party did to ${f.name} since the last turn`,
      [['', deed?.quests.length ? 'As the quests say' : deed?.stood ? 'As their standing says' : 'The party left them alone'], ['helped', 'The party helped them'], ['crossed', 'The party crossed them']], campaign.moves.party?.[f.id] || '',
      (v) => change(desk, `party:${f.id}:${v}`, (c) => setParty(c, f.id, v))),
    deed?.stood ? el('p', { class: 'fine is-wide' }, `Counts in the next turn: their standing with the party ${deed.stood > 0 ? 'rose' : 'fell'} by ${Math.abs(deed.stood)}.${deed.said ? ' What you chose here goes before it.' : ''}`) : null,
    deed?.quests.length ? el('p', { class: 'fine is-wide' }, `Counts in the next turn: ${deed.quests.map((q) => `"${q.name}" was ${q.failed ? 'not done, which lets them down' : `done, which ${q.did} them`}`).join('; ')}.${
      deed.said ? ' What you chose here goes before it.' : ''}`) : null,
    el('details', { class: 'desk-fold is-wide', 'data-keep': `moves-fold:${f.id}`, 'data-opened': 'false' },
      el('summary', { 'aria-label': `Change what ${f.name} wants` }, 'Change'),
      el('div', { class: 'moves-fields' },
        field('What it wants', select(`aim:${f.id}`, `What ${f.name} wants`, Object.entries(AIMS), p.aim, (v) => set({ aim: v }))),
        field('How strong it is', select(`strength:${f.id}`, `How strong ${f.name} is`, STRENGTHS.map((w, i) => [i, `${i}: ${w}`]), p.strength, (v) => set({ strength: Number(v) }))),
        field('How far its plan is', select(`plan:${f.id}`, `How far the plan of ${f.name} is`, Array.from({ length: size }, (_, i) => [i, `${i} of ${size}`]), p.plan, (v) => set({ plan: Number(v) }))),
        field('Who fights for it', select(`folk:${f.id}`, `Who fights for ${f.name}`, FOLK.map((k) => [k, cap(k)]), p.folk, (v) => set({ folk: v })))),
      f.agenda ? null : el('p', { class: 'muted fine' }, 'Write its agenda under Factions: that is what happens when the plan is done.')));
}

/* ------------------------------------------------------------------ */
/* a turn                                                              */
/* ------------------------------------------------------------------ */

function running(campaign, desk) {
  const cal = calendarOf(campaign);
  const day = (n) => dayWords(cal, n, { short: true });
  const { from, to, come, early } = nextTurn(campaign);
  const { n = 0, span } = campaign.moves;
  const offers = offersOf(campaign);
  const open = offers.filter((o) => o.state === 'open').length;
  const factions = campaign.factions || [];
  const deeds = deedsOf(campaign, questsOf(campaign));
  const days = `${day(from)} to ${day(to)}`;
  const go = el('button', { class: `act${come || !offers.length ? '' : ' ghost'}`, type: 'button', disabled: early, 'data-keep': 'moves:work',
    onClick: () => once('moves:work', async () => {
      let did = false;
      const saved = await changeCampaign(desk().campaign, (c) => { did = workOut(c, n, questsOf(c)) !== false; });
      desk().keep(saved);
      if (did) sfx.play('world-turns'); else toast('Another screen has worked it out already', 'warn');
    }) }, `Work out ${days}`);
  const note = early ? `The next turn is ${days}. It can be worked out from ${day(from - everyOf(campaign) + 1)} on.`
    : [come ? 'These days are over.' : 'These days are still to come: a line you keep reminds you on its day, and its numbers change at once.',
      open ? `${open} ${open === 1 ? 'line' : 'lines'} below you have not answered will be let go.` : ''].filter(Boolean).join(' ');
  return [
    factions.length ? el('div', { class: 'desk-list' }, factions.map((f) => factionLine(campaign, f, desk, deeds.get(f.id))))
      : el('p', { class: 'muted fine' }, 'No factions yet, so only the regions have news.'),
    el('div', { class: 'btnrow moves-go' }, go,
      offers.length && !offers.some((o) => o.state === 'kept') ? press('Roll these days again', { 'data-keep': 'moves:again',
        onClick: () => change(desk, 'again', (c) => rollAgain(c, n, questsOf(c))) }) : null),
    el('p', { class: 'muted fine', role: 'status' }, note),
    offers.length ? el('h3', {}, `What came of ${day(span.from)} to ${day(span.to)}`) : null,
    offers.length ? el('ol', { class: 'moves-offers' }, offers.map((o) => offerRow(campaign, o, desk))) : null,
    el('details', { class: 'desk-fold', 'data-keep': 'moves-rules', 'data-opened': 'false' }, el('summary', {}, 'How it works'),
      el('p', { class: 'muted fine' }, 'Each faction rolls a d20 and adds its strength. Having helped them gives advantage, having crossed them disadvantage. '
        + 'A quest says it for you: choose on the quest whom it helps and whom it crosses. '
        + 'So does a talk, a clock or anything else that moved their standing since the last turn. '
        + 'A faction that wins well takes a region its enemy holds, and one whose plan is done takes one that nobody holds. '
        + 'What you keep stands beside the Screen while the party is there: tell its rumour to every phone, or give the heroes what it does to them. '
        + 'Who is whose enemy comes from the ties in the World book. At most five factions move in one turn; the others go first in the next.'),
      el('div', { class: 'moves-fields' },
        el('label', { class: 'moves-field' }, el('span', { class: 'fine' }, 'Days in a turn'),
          select('every', 'Days in a turn', [...new Set([...EVERY, everyOf(campaign)])].sort((a, b) => a - b).map((d) => [d, `${d} days`]), everyOf(campaign),
            (v) => change(desk, `every:${v}`, (c) => { c.moves.every = Number(v); }))),
        el('label', { class: 'moves-field' }, el('span', { class: 'fine' }, 'Steps in a plan'),
          select('size', 'Steps in a plan', [...new Set([...SIZES, sizeOf(campaign)])].sort((a, b) => a - b).map((d) => [d, `${d} steps`]), sizeOf(campaign),
            (v) => change(desk, `size:${v}`, (c) => { c.moves.size = Number(v); })))),
      el('div', { class: 'btnrow' },
        press(`Count from today, ${day(todayOf(campaign))}`, { 'data-keep': 'moves:today', onClick: () => change(desk, 'today', fromToday, 'The next turn begins today') }),
        press('Stop', { 'data-keep': 'moves:stop', onClick: () => {
          if (window.confirm('Stop the factions? Their strength, plans and this turn are forgotten. What you kept stays.')) change(desk, 'stop', (c) => { delete c.moves; });
        } }))),
  ];
}

/** The roll as it would be said at the table. */
function rollWords(r) {
  if (!r) return '';
  const of = r.dice.length > 1 ? ` (${r.lean > 0 ? 'advantage' : 'disadvantage'}: ${r.dice.join(' and ')})` : '';
  return `d20 ${r.nat}${of} ${r.bonus < 0 ? '-' : '+'} ${Math.abs(r.bonus)} = ${r.total} against ${r.against === undefined ? '' : 'their '}${r.dc}: ${r.ok ? 'it went well' : 'it did not'}`;
}

function effectWords(c, e) {
  if (e.k === 'price') return `prices in ${regionOf(c, e.id)?.name || 'a region that was removed'} ${signed(Math.round(e.by * 100))}%`;
  const name = factionOf(c, e.id)?.name || 'a faction that was removed';
  if (e.k === 'hold') return `${factionOf(c, e.to)?.name || 'a faction that was removed'} holds ${regionOf(c, e.id)?.name || 'a region that was removed'}`;
  if (e.k === 'tie') return `${name} becomes ${e.words} ${factionOf(c, e.to)?.name || 'a faction that was removed'}`;
  if (e.k === 'plan') return e.done ? `the plan of ${name} is done, and it needs a new one` : `the plan of ${name} ${signed(e.by)}`;
  return `${e.k} of ${name} ${signed(e.by)}`;
}

/** Tell the Story and the charts of the numbers they follow. */
async function tell(campaign, done) {
  for (const e of done || []) {
    if (!e.by) continue;
    const f = e.k === 'standing' && factionOf(campaign, e.id);
    const r = e.k === 'price' && regionOf(campaign, e.id);
    // eslint-disable-next-line no-await-in-loop
    if (f) await logStanding(campaign, f, e.value);
    // eslint-disable-next-line no-await-in-loop
    if (r) await logAfter('price_changed', { regionId: r.id, name: r.name, value: e.value, day: campaign.day }, { campaignId: campaign.id });
  }
}

/** The party as it is, or four heroes of level 3 when there is none yet. */
const levels = (campaign) => partyNow(getState().characters, campaign).map((c) => derive(c, sources()).level).filter(Boolean);

function offerRow(campaign, o, desk) {
  const who = factionOf(campaign, o.factionId)?.name || regionOf(campaign, o.regionId)?.name || 'The world';
  const kept = o.state === 'kept';
  const words = (kept ? o.did || [] : o.effects).filter((e) => !kept || e.by !== 0).map((e) => effectWords(campaign, e)).join('; ');
  const about = `${who}, ${dayWords(calendarOf(campaign), o.day, { short: true })}`;
  const button = (key, label, work, said = '', more = {}) => press(label, { 'aria-label': `${label}: ${about}`, 'data-keep': `moves:${key}:${o.id}`,
    onClick: () => once(`moves:${key}:${o.id}`, work, said), ...more });

  const keep = button('keep', 'Keep', async () => {
    const { saved, did } = await keepMove(desk().campaign, o);
    desk().keep(saved);
    if (did) await tell(saved, did);
    await readEvents(true);
  }, 'It happened. It is on the timeline, hidden from players, and beside the Screen when the party is there', { class: 'act small' });
  const undo = button('undo', 'Take it back', async () => {
    const { saved, back, stays } = await undoMove(desk().campaign, o);
    desk().keep(saved);
    if (back) await tell(saved, back);
    if (stays) toast('Its line on the timeline was changed or shown since, so it stays', 'warn');
    await readEvents(true);
  });
  const leave = button('leave', o.state === 'left' ? 'Bring it back' : 'Leave it', async () => {
    desk().keep(await changeCampaign(desk().campaign, (c) => { leaveIn(c, o.id); }));
  });

  const quest = o.questId ? bookLink('pages', o.questId, 'Its quest') : button('quest', 'Write it down as a quest', async () => {
    const { saved, page } = await questFrom(desk().campaign, o, `What is ${who} up to?`.slice(0, 80));
    desk().keep(saved);
    await readQuests(true);
    repaintQuests();
    toast(`"${page.name}" is a quest now, hidden from players`, 'ok');
  });
  const fight = !o.fight ? null : o.fightId && (campaign.encounterTemplates || []).some((t) => t.id === o.fightId)
    ? el('span', { class: 'fine muted' }, 'Its fight is ready on Combat')
    : button('fight', 'Prepare the fight', async () => {
      const party = levels(campaign);
      const got = muster(await compendiumWithCustom('monsters'), { ...o.fight, levels: party, seed: `${campaign.moves.seed}:${o.id}:${longHash(party.join())}` });
      if (!got) { toast(`The bestiary has no ${o.fight.folk} weak enough for this party`, 'warn'); return; }
      desk().keep(await prepareFight(desk().campaign, o, about, got));
      toast(`Ready on Combat: ${got.monsters.map((m) => `${m.count} ${m.name}`).join(', ')}. ${cap(got.difficulty)} for ${
        party.length ? 'this party' : 'four heroes of level 3'}`, 'ok');
    });

  return el('li', { class: `moves-offer is-${o.state}` },
    el('div', { class: 'moves-line' }, el('span', { class: 'timeline-when' }, dayWords(calendarOf(campaign), o.day, { short: true })),
      linkedIn(el('span', { class: 'grow' }), o.line),
      el('div', { class: 'btnrow' }, kept ? [el('strong', { class: 'fine' }, 'It happened'), undo] : o.state === 'left' ? leave : [keep, leave])),
    o.state === 'left' ? null : el('div', { class: 'moves-more' },
      words ? el('p', { class: 'fine' }, el('strong', {}, kept ? 'Changed: ' : 'If you keep it: '), `${words}.`) : null,
      el('p', { class: 'fine' }, el('strong', {}, `People say (${o.rumour.true ? 'true' : 'not true'}): `), linkedIn(el('span', {}), o.rumour.text)),
      el('p', { class: 'fine' }, el('strong', {}, 'For the heroes: '), o.hook),
      o.lay ? el('p', { class: 'fine' }, el('strong', {}, 'You can give them: '), `"${o.lay.name}". ${o.lay.says}`) : null,
      o.roll ? el('p', { class: 'muted fine' }, `${rollWords(o.roll)}${o.why.length ? `. ${cap(o.why.join(', '))}` : ''}.`) : null,
      !o.roll && o.why?.length ? el('p', { class: 'muted fine' }, `${cap(o.why.join(', '))}.`) : null,
      el('div', { class: 'btnrow' }, quest, fight)));
}
