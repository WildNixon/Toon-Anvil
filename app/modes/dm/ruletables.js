/**
 * The tables of the table's rules on the DM's screens: "Tables" beside every
 * tab of the Screen, the offer in a fight when a moment comes (a natural 1, a
 * great wound, a spell that surges), and the part of the page Mechanics where
 * they are read and written.
 *
 * A roll says what came. What the line does to somebody is a button under it,
 * and nothing happens to anybody before that is pressed. What was rolled stands
 * on this screen alone until it is put away. What a table is: core/ruletables.js.
 */

import { el, getState, toast } from '../../core/store.js';
import { dataFile } from '../../core/db.js';
import { logAfter } from '../../core/events.js';
import { newAct } from '../../core/hand.js';
import { cryptoRng } from '../../core/rng.js';
import { campaignHere } from '../../core/campaign.js';
import { heroesHere } from '../../core/session.js';
import { settingsOf } from '../../core/tablerules.js';
import { dieOf, dmRules, doesOf, drawFrom, dropTable, rollOn, rowsFrom, saveTable, shuffle, spanSays, stillIn, tablesOf, TABLE_FILE, textOf } from '../../core/ruletables.js';
import * as sfx from '../../core/sfx.js';
import * as runner from './runner.js';
import { btn, fine, fold } from './screen-parts.js';

let file = null;
let asked = null;
/** The app's tables, read when a rule wants them. Null until they are here, and then `redraw` is called. */
function tables(redraw) {
  if (!file && !asked) asked = dataFile(TABLE_FILE).then((f) => { file = f; redraw(); }, () => {}).finally(() => { asked = null; });
  return file;
}
const last = new Map();         // campaign -> the DM's record as it was read last: it is away for a moment while it is read again
function recordOf(campaign) {
  const now = dmRules(campaign);
  if (now) last.set(campaign.id, now);
  return now || last.get(campaign.id) || null;
}

const hasTable = (r) => Array.isArray(r.hooks) && r.hooks.includes('dm:table');
const inPlay = () => (getState().tableRules?.list || []).filter((r) => r.state.on && hasTable(r));
/** Does a card that was drawn stay out, and may one come upside down? */
const piles = () => { const r = settingsOf(getState().tableRules, 'no-putting-back'); return r?.on ? r : null; };

/* ------------------------------------------------------------------ */
/* a roll                                                              */
/* ------------------------------------------------------------------ */

let rolled = [];                // { id, campaign, rule, name, secret, says, total, dice, lay, hurt, to, who, fight, done: { lay, hurt } }
const KEPT = 6;
let busy = false;

/** Who somebody is: { value, name, hero } of the heroes at the table and of the fight. */
export function people() {
  const rows = runner.state.started ? runner.state.combatants || [] : [];
  const { heroes } = heroesHere(getState().characters || [], rows.map((c) => c.characterId).filter(Boolean));
  return [...heroes.map((h) => ({ value: `hero:${h.id}`, name: h.name || 'Unnamed', hero: h.id })),
    ...rows.filter((c) => !runner.isLinked(c)).map((c) => ({ value: `row:${c.id}`, name: c.name, hero: null }))];
}
const rowOf = (value) => { const [kind, ...id] = String(value || '').split(':'); const at = id.join(':');
  return runner.state.started ? (runner.state.combatants || []).find((c) => (kind === 'hero' ? c.characterId === at : c.id === at)) || null : null; };
const toOf = (value) => { const [kind, ...id] = value.split(':'); return { [kind]: id.join(':') }; };

const CHASE = 20 * 60000;       // the rolls of one chase
let chased = 0;
/** What a roll sounds like. A rule that only the DM knows of is dice like any other: the whole room hears this computer. */
function rollSting(rule, drawn) {
  if (rule.secret) return 'dice';
  if (rule.id === 'chases') {
    const begins = Date.now() - chased > CHASE;
    chased = Date.now();
    return begins ? 'chase' : 'dice';
  }
  return rule.id === 'wild-magic' ? 'wild-magic' : drawn ? 'card-drawn' : 'dice';
}

async function rollFor(campaign, rule, table, { who = '', fight = false } = {}) {
  if (busy) return false;
  busy = true;
  try {
    const rng = cryptoRng('table');
    const rules = piles();
    const got = table.pile && rules ? await drawFrom(campaign, table, rng) : rollOn(table, rng);
    if (!got) { toast('The pile is empty. Shuffle it first.', 'warn'); return false; }
    const row = table.rows[got.i];
    const down = Boolean(table.pile && rules?.reversed && rng.float() < 0.5);
    const { lay, hurt } = down ? {} : doesOf(row, rng);
    const says = !down ? row.says : row.down || `Upside down: ${row.says}`;
    const one = people().find((p) => p.value === who) || null;
    rolled = [{ id: newAct(), campaign: campaign.id, rule: rule.id, name: table.own ? table.name : rule.name, secret: rule.secret, says, total: got.total, dice: got.dice,
      lay: lay || null, hurt: hurt || null, to: one ? who : '', who: one?.name || '', fight, done: {} }, ...rolled].slice(0, KEPT);
    sfx.play(rollSting(rule, Boolean(table.pile && rules)));
    if (!rule.secret) {
      // Players are sent the numbers of a rule they were shown, and never the words: _rule_heard() in tools/table.py.
      await logAfter('rule_roll', { rule: rule.id, dice: got.dice, total: got.total, says: says.slice(0, 300), ...(one?.hero ? { hero: one.hero } : {}), day: campaign.day,
        ...(runner.state.started ? { round: runner.state.round } : {}) }, { campaignId: campaign.id, characterId: one?.hero || null });
    }
    return true;
  } catch (err) { toast(err.message || String(err), 'bad'); return false; } finally { busy = false; }
}

/** What the fight's own offers came to, until it is put away. It waits for the DM as the offer did. */
export const rolledHere = () => rolled.filter((r) => r.fight && r.fight === runner.state.fightId && runner.state.started);

async function doIt(r, what, redraw) {
  if (r.done[what] || !r.to) return;
  r.done[what] = 'On its way';
  redraw();
  try {
    if (what === 'lay') {
      // The same act when it is pressed again after no answer: it counts once.
      r.ask ||= { act: newAct(), own: { name: r.lay.name, says: r.lay.says || '', rules: r.lay.rules || [], ...(r.lay.harm ? { harm: true } : {}) }, time: r.lay.time };
      await runner.layOwn(toOf(r.to), r.ask);
      r.done.lay = `${r.who} has it: ${r.lay.name}`;
      if (r.rule === 'lingering-injuries' && !r.secret) sfx.play('injury');
    } else {
      const c = rowOf(r.to);
      if (!c) throw new Error(`${r.who} is not in the fight.`);
      const res = await runner.blow(c.id, -r.hurt.amount, r.hurt.type, { from: null });
      r.done.hurt = `${res?.landed ?? r.hurt.amount} landed on ${r.who}`;
    }
  } catch (err) { r.done[what] = null; toast(err.message || String(err), 'bad'); }
  redraw();
}

function resultLine(r, redraw) {
  const press = (what, words) => (r.done[what] ? el('span', { class: 'muted fine' }, r.done[what]) : btn(words, () => doIt(r, what, redraw), { kind: 'small', keep: `table:${what}:${r.id}` }));
  const needs = (r.lay && !r.done.lay) || (r.hurt && !r.done.hurt);
  return el('div', { class: 'table-came', role: 'group', 'aria-label': `${r.name}: what came`, 'data-press': `table|${r.id}` },
    el('p', {}, el('strong', {}, `${r.name}${r.who ? `, ${r.who}` : ''}: ${r.total}`), el('span', { class: 'muted fine' }, ` on ${r.dice}`)),
    el('p', { class: 'table-says', role: 'status' }, r.says),
    el('div', { class: 'btnrow' },
      needs && !r.to ? whoPick('Who is it for?', r.to, (v) => { r.to = v; r.who = people().find((p) => p.value === v)?.name || ''; redraw(); }, `table:who:${r.id}`) : null,
      r.lay && r.to ? press('lay', `Give ${r.who} "${r.lay.name}"`) : null,
      r.hurt && r.to && (rowOf(r.to) || r.done.hurt) ? press('hurt', `${r.hurt.amount} ${r.hurt.type} damage to ${r.who}`) : null,
      r.hurt && !(r.to && rowOf(r.to)) && !r.done.hurt ? el('span', { class: 'muted fine' }, `${r.hurt.amount} ${r.hurt.type} damage.${r.to ? ' There is no fight, so take it off on their sheet.' : ''}`) : null,
      btn('Put it away', () => { rolled = rolled.filter((x) => x !== r); redraw(); }, { name: `Put away ${r.name}, ${r.total}`, keep: `table:away:${r.id}` })));
}

const whoPick = (label, value, on, keep) => el('label', { class: 'table-who' }, el('span', {}, label),
  el('select', { 'data-keep': keep, onChange: (e) => on(e.target.value) }, el('option', { value: '' }, 'Nobody by name'),
    people().map((p) => el('option', { value: p.value, selected: p.value === value }, p.name))));

/* ------------------------------------------------------------------ */
/* in a fight                                                          */
/* ------------------------------------------------------------------ */

/** The moments that wait, and what came of those that were rolled. */
export function momentLines(redraw) {
  const campaign = campaignHere();
  const rules = getState().tableRules;
  const file_ = runner.momentsWaiting().length ? tables(redraw) : file;
  const came = rolledHere().map((r) => resultLine(r, redraw));
  if (!campaign || !file_) return came;
  return [...came, ...runner.momentsWaiting().map((m) => {
    const rule = rules.get(m.rule);
    const all = tablesOf(file_, recordOf(campaign), m.rule);
    const c = (runner.state.combatants || []).find((x) => x.id === m.on);
    const who = runner.isLinked(c) ? `hero:${c.characterId}` : `row:${c.id}`;
    return el('div', { class: 'react-call', role: 'group', 'aria-label': `${rule.name}, ${m.name}`, 'data-press': `moment|${m.id}` },
      el('span', {}, el('strong', {}, m.name), ` ${m.why}: ${rule.name}.`),
      el('span', { class: 'btnrow' },
        all.map((t) => btn(all.length > 1 ? `Roll: ${t.name}` : 'Roll on the table', async () => {
          if (await rollFor(campaign, rule, t, { who, fight: runner.state.fightId })) runner.dropMoment(m.id);
          redraw();
        }, { kind: 'small', keep: `moment:${m.id}:${t.id}` })),
        btn('Not this time', () => { runner.dropMoment(m.id); redraw(); }, { name: `Not this time, ${m.name}`, keep: `moment:no:${m.id}` })));
  })];
}

/* ------------------------------------------------------------------ */
/* beside every tab                                                    */
/* ------------------------------------------------------------------ */

const here = { who: '' };

/** "Tables" on the side of the Screen: each rule that is on, with a button for each of its tables. Null while there is none. */
export function tablesFold(campaign, redraw) {
  // Tables of one's own are on by the book, and there are none before the DM writes one: nothing is read for them.
  const rules = campaign ? inPlay().filter((r) => r.id !== 'random-tables' || recordOf(campaign)?.tables?.length) : [];
  if (!rules.length) return null;
  const f = tables(redraw);
  const dm = recordOf(campaign);
  const out = piles();
  if (here.who && !people().some((p) => p.value === here.who)) here.who = '';
  const mine = rules.map((r) => [r, f ? tablesOf(f, dm, r.id) : []]).filter(([, all]) => all.length);
  const parts = !f ? [fine('The tables are on their way.')] : mine.map(([r, all]) => el('div', { class: 'table-rule', 'data-table-rule': r.id },
    el('p', {}, el('strong', {}, r.name), r.secret ? el('span', { class: 'chip warn' }, 'Only you see this') : null),
    el('div', { class: 'btnrow' }, all.map((t) => btn(t.own ? t.name : t.hint || (t.pile ? 'Draw a card' : 'Roll'), async () => { await rollFor(campaign, r, t, { who: here.who }); redraw(); },
      { name: `${t.pile ? 'Draw' : 'Roll'}: ${t.name}`, keep: `table:roll:${t.id}` }))),
    out ? all.filter((t) => t.pile).map((t) => pileLine(campaign, t, dm, redraw)) : null));
  const came = rolled.filter((r) => !r.fight && r.campaign === campaign.id).map((r) => resultLine(r, redraw));
  if (!came.length && f && !mine.length) return null;
  return fold('tables', 'Tables', [came, mine.length ? whoPick('For', here.who, (v) => { here.who = v; }, 'table:for') : null, ...parts].flat(), true);
}

function pileLine(campaign, t, dm, redraw) {
  const left = stillIn(t, dm?.drawn?.[t.id]).length;
  return el('p', { class: 'fine muted table-pile' }, `${t.name}: ${left} of ${t.rows.length} left. `,
    left < t.rows.length ? btn('Shuffle', async () => { try { await shuffle(campaign, t.id); } catch (err) { toast(err.message || String(err), 'bad'); } redraw(); }, { name: `Shuffle ${t.name}`, keep: `table:shuffle:${t.id}` }) : null);
}

/* ------------------------------------------------------------------ */
/* on the page Mechanics                                               */
/* ------------------------------------------------------------------ */

let draft = null;               // { rule, id, name, text, pile }: what is typed, until it is kept or dropped
let going = null;               // the table that is asked about before it goes

/** The tables of a rule, to read and to write. `page` is what mechanics.js lends. Null for a rule that has none. */
export function tablesPart(page, rule) {
  if (!hasTable(rule) || rule.id === 'no-putting-back') return null;
  const { campaign, dm } = page.desk();
  const f = tables(page.redraw);
  if (!f) return page.part('Its tables', fine('The tables are on their way.'));
  const all = tablesOf(f, dm, rule.id);
  const keep = (work, said) => page.act(async () => { await work(); return page.again(); }, said);
  const one = (t) => el('details', { class: 'table-read', 'data-keep': `tab:${t.id}` },
    el('summary', {}, t.name, el('small', {}, ` 1d${dieOf(t)}${t.own ? ', your own' : ''}${t.pile ? ', a pile' : ''}`)),
    el('dl', {}, t.rows.flatMap((r, i) => [el('dt', {}, spanSays(t, i)), el('dd', {}, r.says, r.down ? el('small', {}, r.down) : null)])),
    !t.own ? null : going === t.id ? el('div', { class: 'btnrow' }, el('span', {}, 'Remove this table?'),
      page.small('Remove it for good', () => { going = null; return keep(() => dropTable(campaign, t.id), 'The table is gone.'); }), page.small('Keep it', () => { going = null; page.redraw(); }))
      : el('div', { class: 'btnrow' }, page.small('Change it', () => { draft = { rule: rule.id, id: t.id, name: t.name, text: textOf(t), pile: Boolean(t.pile) }; page.redraw(); }, { 'aria-label': `Change ${t.name}` }),
        page.small('Remove it', () => { going = t.id; page.redraw(); }, { 'aria-label': `Remove ${t.name}` })));
  return page.part('Its tables', ...all.map(one),
    draft?.rule === rule.id ? formOf(page, campaign, keep) : page.small('Write a table of your own', () => { draft = { rule: rule.id, name: '', text: '', pile: false }; page.redraw(); }));
}

function formOf(page, campaign, keep) {
  const wrong = el('p', { class: 'mech-no', role: 'status' });
  const save = () => {
    const { rows, wrong: why } = rowsFrom(draft.text, { pile: draft.pile });
    const no = !draft.name.trim() ? 'Give the table a name.' : why;
    if (no) { wrong.textContent = no; return null; }
    const { rule, id } = draft;
    return keep(async () => { await saveTable(campaign, { id, rule, name: draft.name.trim().slice(0, 80), rows, pile: draft.pile }); draft = null; }, 'The table is kept. Roll it from the box Tables on the Screen.');
  };
  return el('div', { class: 'mech-form table-form' },
    el('label', { class: 'form-field' }, el('span', {}, 'Its name'), el('input', { type: 'text', maxlength: '80', value: draft.name, 'data-keep': 'tab:name', onInput: (e) => { draft.name = e.target.value; } })),
    el('label', { class: 'form-field' }, el('span', {}, 'One line for each thing that can come'),
      el('textarea', { rows: '8', 'data-keep': 'tab:text', placeholder: 'A door slams somewhere\nThe light goes out', onInput: (e) => { draft.text = e.target.value; } }, draft.text),
      el('span', { class: 'fine muted' }, 'Each line is as likely as the next. To make some likelier, begin them all with numbers: 1-3, then 4, then 5-6. Only you see this.')),
    el('label', { class: 'talk-tick' }, el('input', { type: 'checkbox', checked: draft.pile, 'data-keep': 'tab:pile', onChange: (e) => { draft.pile = e.target.checked; page.redraw(); } }),
      el('span', {}, 'It is a pile of cards')),
    draft.pile ? el('p', { class: 'fine muted' }, 'With the rule "Drawing without putting back" on, a card stays out until you shuffle. After " / " you can say what it means upside down.') : null,
    wrong,
    el('div', { class: 'btnrow' }, page.button('Keep the table', save, 'small'), page.small('Leave it', () => { draft = null; page.redraw(); })));
}
