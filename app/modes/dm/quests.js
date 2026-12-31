/**
 * QUESTS on the DM's screens: the board on the Deck, the short list on the
 * Stage, and the fields of a quest in the World book.
 *
 * The record is in core/pages.js and what is done to one in core/quests.js.
 * The panels here repaint themselves, so that a tick in the middle of a fight
 * redraws a short list and not the Stage.
 *
 * What the players wrote down before there were quests is offered here to be
 * made into one. A thread that is a quest already, or that the DM has left, is
 * not offered again.
 */

import { el, toast, bothWordings, inTurn, inWords, getState, plainLinks, repaint, selfPainting } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { changeCampaign } from '../../core/campaign.js';
import { forCampaign, logOf, openThreads, questOfThread } from '../../core/events.js';
import { addPage, changePage, isShownPage, keepPages, longHash, newPage, newPart, pagesOf, shownTo, sorter } from '../../core/pages.js';
import { heroName, hideAgain, tell } from '../../core/reveal.js';
import {
  STATES, stateOf, stepsOf, questIsOver, questStart, newStep, setQuestState, changeStep,
} from '../../core/quests.js';
import { bookLink, openInWorld } from './shared.js';

const kept = keepPages({ kind: 'quest' });
let ready = false;
let hearing = false;
let reading = null;            // the news that is being read
let ends = [];                 // what the players wrote down as over
let givers = new Map();        // id -> name, only of people who gave one
let by = 'region';
let closing = null;            // the quest on the Stage that asks how it ended
const busy = new Set();
const turn = inTurn();
const FEW = 8;

/* ------------------------------------------------------------------ */
/* reading                                                             */
/* ------------------------------------------------------------------ */

/**
 * Read them once, and hear of every change from then on. `again` is for a
 * screen that opens: what the World book saved in this window is not news.
 * Without it, the answer comes when the news being read is in.
 * `from` is allPages(), when that screen reads them for more than this.
 */
export async function readQuests(again = false, from = null) {
  if (!hearing) {
    hearing = true;
    session.onOwnChange(() => { ready = false; });
    live.subscribe(['pages', 'npcs', 'events'], async (news) => {
      if (!ready || !session.isDm()) return;
      const was = said();
      reading = (async () => {
        if (news.gap || news.changes.some((c) => c.kind === 'pages')) await kept.read(news).catch(() => {});
        await nameGivers(news.gap || news.changes.some((c) => c.kind === 'npcs'));
        if (news.gap || news.changes.some((c) => c.kind === 'events' && c.id !== 'check')) await readEnds();
      })();
      await reading;
      // Most pages are no quest, and most people never gave one.
      if (said() !== was) repaintQuests();
    });
  }
  if (ready && !again) { await reading; return; }
  try { await kept.read(null, from); ready = true; } catch { /* the last list stands */ }
  await Promise.all([nameGivers(true), readEnds()]);
}

const said = () => JSON.stringify([kept.all(), [...givers], ends.length]);

// How the players' own side of a thread ends, as the DM reads it beside the quest it is.
const OVER = { quest_complete: 'is done', promise_kept: 'is kept', promise_broken: 'is broken', secret_used: 'is used' };
async function readEnds() { ends = await logOf(Object.keys(OVER)).catch(() => ends); }

async function nameGivers(all) {
  const ids = [...new Set(kept.all().map((q) => q.giverId).filter(Boolean))];
  await Promise.all(ids.filter((id) => all || !givers.has(id)).map(async (id) => {
    try { givers.set(id, (await db.get('npcs', id))?.name || null); } catch { /* keep the name there was */ }
  }));
}

export const questsOf = (campaign) => pagesOf(kept.all(), campaign);

const inOrder = (list) => [...list].sort((a, b) => (stateOf(a) === 'rumour') - (stateOf(b) === 'rumour')
  || sorter.compare(a.name || '', b.name || ''));

/** Open threads for the DM, the newest last: a quest is one, whoever wrote about it. */
export const dmThreads = (events, campaign) => openThreads(events,
  questsOf(campaign).map((q) => ({ ...q, state: stateOf(q) })), { all: true })
  .sort((a, b) => String(a.since || '').localeCompare(String(b.since || '')));

/* ------------------------------------------------------------------ */
/* doing                                                               */
/* ------------------------------------------------------------------ */

const panel = (paint, attrs) => selfPainting('data-quests', paint, attrs);
/** The world that moves reads how quests ended, and is told of it with them. */
export const repaintQuests = () => { repaint('data-quests'); repaint('data-moves'); };

/** `work(quest as last read)` resolves the page as saved. */
async function act(id, work, said = '', what = '') {
  const doing = turn(() => work(kept.get(id)), `${id}:${what}`);
  if (!doing) return;
  try {
    const saved = await doing;
    if (saved) kept.put(saved);
    if (said) toast(said, 'ok');
  } catch (err) {
    toast(err.message || String(err), 'bad');
    if (err.gone || err.status === 404) await kept.read().catch(() => {});
  }
  if (!turn.waiting()) repaintQuests();
}

/** How each change of state is said on its button, and afterwards. */
const NEXT = {
  rumour: [['open', 'Open it']],
  open: [['done', 'Done'], ['failed', 'Failed']],
  done: [['open', 'Open again']],
  failed: [['open', 'Open again']],
};

function stateButtons(q, campaign) {
  return NEXT[stateOf(q)].map(([state, label]) => el('button', {
    class: 'act ghost small', type: 'button', 'aria-label': `${label}: ${q.name}`,
    'data-keep': `quest:${state}:${q.id}`,
    onClick: () => {
      closing = null;
      act(q.id, (now) => setQuestState(now, state, campaign), `${q.name}: ${STATES[state].toLowerCase()}`, 'state');
    },
  }, label));
}

/** What a player wrote down as over while the quest, or that step of it, is open here: the last word of each hero. */
export function saidOver(q, events, campaign) {
  if (questIsOver(q)) return [];
  const which = questOfThread([{ ...q, state: stateOf(q) }]);
  const out = new Map();
  for (const ev of forCampaign(events, campaign.id).events) {
    const it = OVER[ev.type] && ev.payload?.threadKey && which(ev.payload.threadKey);
    if (it && !it.over) out.set(`${ev.characterId} ${it.step?.id || ''}`, { hero: ev.characterId || null, step: it.step?.text || '', over: OVER[ev.type], how: String(ev.payload.how || '').trim() });
  }
  return [...out.values()];
}
const overLines = (q, campaign) => saidOver(q, ends, campaign).map((x) => el('p', { class: 'quest-over', role: 'note' },
  `${x.hero ? heroName(x.hero) : 'A player'} says ${x.step ? `"${plainLinks(x.step)}"` : 'it'} ${x.over}${x.how ? `: ${x.how.replace(/[.\s]+$/, '')}` : ''}.`));

/** Who has the quest, in words: 'Players', or the heroes it is shown to. */
const whoSees = (q) => (shownTo(q) === true ? 'Players' : inWords(shownTo(q).map((id) => heroName(id, q))));

function stepList(q) {
  const steps = stepsOf(q).filter((s) => s.text.trim());
  if (!steps.length) return null;
  return el('div', { class: 'quest-steps' }, steps.map((s) => el('button', {
    type: 'button', class: 'quest-step', 'aria-pressed': String(s.done === true), 'data-keep': `quest:step:${s.id}`,
    onClick: () => act(q.id, (now) => changeStep(now, s.id, { done: s.done !== true }), '', s.id),
  }, el('span', { class: 'quest-tick', 'aria-hidden': 'true' }, s.done === true ? '✓' : ''), el('span', {}, plainLinks(s.text)),
  isShownPage(q) && s.shown === true ? el('small', {}, `${whoSees(q)} see${shownTo(q).length === 1 ? 's' : ''} it`) : null)));
}

/* ------------------------------------------------------------------ */
/* the board on the Deck                                               */
/* ------------------------------------------------------------------ */

/** `events` is asked for at each paint, because a player may have written. */
export function questBoard({ campaign, events, onCampaign }) {
  return panel(() => board(campaign, events(), onCampaign), { class: 'panel rivets quest-board' });
}

function board(campaign, events, onCampaign) {
  const all = questsOf(campaign);
  const open = inOrder(all.filter((q) => !questIsOver(q)));
  const over = inOrder(all.filter(questIsOver));
  const out = [el('span', { class: 'lvl' }, 'Quests')];
  if (!all.length) {
    out.push(el('p', { class: 'muted fine' }, 'What the party could do, who asked, and how far they are. '
      + 'Players see a quest when you show it.'));
  }
  if (open.length > 1) {
    out.push(el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Quests in order of' }, [['region', 'By region'], ['giver', 'By giver']]
      .map(([k, label]) => el('button', { class: 'act ghost small', 'aria-pressed': String(by === k), 'data-keep': `quest:by:${k}`,
        onClick: () => { by = k; repaintQuests(); } }, label))));
  }
  const nameOf = by === 'region'
    ? (q) => (campaign.regions || []).find((r) => r.id === q.regionId)?.name : (q) => givers.get(q.giverId);
  const groups = new Map();
  for (const q of open) {
    const name = nameOf(q) || '';
    groups.set(name, [...(groups.get(name) || []), q]);
  }
  for (const [name, list] of [...groups].sort(([a], [b]) => !a - !b || sorter.compare(a, b))) {
    if (groups.size > 1 || name) out.push(el('h4', { class: 'eyebrow' }, name || (by === 'region' ? 'No region' : 'Nobody named')));
    out.push(...list.map((q) => questRow(q, campaign)));
  }
  if (over.length) {
    out.push(el('details', { class: 'desk-fold', 'data-keep': 'quest:over', 'data-opened': 'false' },
      el('summary', {}, over.length === 1 ? '1 finished' : `${over.length} finished`), over.map((q) => questRow(q, campaign))));
  }
  out.push(adder(campaign), offers(campaign, forCampaign(events, campaign.id).events, open, onCampaign));
  return out;
}

function questRow(q, campaign) {
  if (q._error) return null;
  const shown = isShownPage(q);
  const label = !shown ? 'Show to players' : shownTo(q) === true ? 'Shown to players' : `Shown to ${whoSees(q)}`;
  const where = (campaign.regions || []).find((r) => r.id === q.regionId)?.name;
  const from = givers.get(q.giverId);
  const about = [by === 'region' ? from && `From ${from}` : where && `In ${where}`, ...[['Helps', q.helpsId], ['Crosses', q.crossesId]].map(([word, id]) => {
      const f = id && (campaign.factions || []).find((x) => x.id === id);
      return f && `${word} ${f.name}`;
    }), q.reward && `Reward: ${plainLinks(q.reward)}`].filter(Boolean).join('. ');
  // The players' own line stays open while they may not know that it is over.
  const told = shown && Array.isArray(q.told) && q.told.includes('state');
  const theirs = (Array.isArray(q.threads) ? q.threads : []).some((t) => {
    const step = t?.stepId && stepsOf(q).find((s) => s.id === t.stepId);
    return questIsOver(q) ? !told : step?.done === true && !(told && step.shown === true);
  });
  return el('div', { class: 'quest-row', 'data-quest': q.id },
    el('div', { class: 'quest-head' }, el('strong', { class: 'grow' }, bookLink('pages', q.id, q.name || 'No name'), ' ',
      stateOf(q) === 'open' ? null : el('span', { class: 'chip' }, STATES[stateOf(q)])),
    el('div', { class: 'btnrow' }, stateButtons(q, campaign), el('button', {
      class: 'act ghost small', type: 'button', 'aria-pressed': String(shown), 'data-keep': `quest:show:${q.id}`,
      'aria-label': `${label}: ${q.name}`,
      onClick: () => act(q.id, async (now) => (shown ? hideAgain(now, 'page') : (await tell(now, ['page'], 'party')).page),
        shown ? `${q.name} is hidden from players` : `Players can see ${q.name}`),
    }, label))),
    about ? el('p', { class: 'muted fine' }, about) : null, overLines(q, campaign), stepList(q),
    theirs ? el('p', { class: 'muted fine' }, 'Players are not told, so it is still open on the phone of whoever wrote it down.') : null,
    q.reward && stateOf(q) === 'done' ? el('button', { class: 'act ghost small', type: 'button', 'data-keep': `quest:reward:${q.id}`,
      onClick: () => giveReward(q) }, 'Give the reward') : null);
}

/** The Treasure screen, with the words of the reward made into coins and items. */
export const giveReward = (q) => openInWorld('loot', { id: q.id, name: plainLinks(q.reward), from: q.name });

function adder(campaign) {
  const name = el('input', { type: 'text', maxlength: '120', placeholder: 'New quest name...', 'aria-label': 'New quest name',
    'data-keep': 'quest-name', onKeydown: (e) => { if (e.key === 'Enter') add(); } });
  const add = async () => {
    const said = name.value.trim();
    if (!said) { toast('Name the quest first', 'warn'); return; }
    name.value = '';
    try { kept.put(await addPage({ kind: 'quest', campaignId: campaign.id, name: said, ...questStart() })); } catch (err) {
      const field = document.querySelector('[data-keep="quest-name"]');
      if (field && !field.value) field.value = said;
      toast(err.message || String(err), 'bad');
      return;
    }
    repaintQuests();
  };
  return el('div', { class: 'desk-add' }, name, el('button', { class: 'act ghost', type: 'button', onClick: add }, 'Add quest'));
}

/* ---- what the players wrote down ---- */

const KIND = { quest: 'Quest', promise: 'Promise', secret: 'Secret', rumour: 'Rumour' };

/** Open threads that are no quest yet and that the DM has not left. */
export function offered(events, campaign) {
  const which = questOfThread(questsOf(campaign).map((q) => ({ ...q, state: stateOf(q) })));
  const left = new Set(Array.isArray(campaign.questsLeft) ? campaign.questsLeft : []);
  return openThreads(events).filter((t) => KIND[t.kind] && !left.has(t.key) && !which(t.key));
}

const threadOf = (t, stepId = null) => ({ key: t.key, kind: t.kind,
  ...(t.kind === 'secret' && t.characterId ? { characterId: t.characterId } : {}), ...(stepId ? { stepId } : {}) });

/** A secret its writer did not give to the whole party. */
const isPrivate = (t) => t.kind === 'secret' && Boolean(t.for) && t.for !== 'party';

/** Its name: never the words of a secret that only its writer and the DM read. */
function nameFor(t) {
  if (isPrivate(t)) {
    const hero = (getState().characters || []).find((c) => c.id === t.characterId)?.name;
    return hero ? `A secret of ${hero}` : 'A secret';
  }
  return String(t.payload?.quest || t.payload?.what || t.summary || 'A quest').slice(0, 120);
}

async function adopt(t, campaign) {
  const words = [t.summary, t.kind === 'promise' && t.payload?.to ? `To ${t.payload.to}` : ''].filter(Boolean).join('\n\n');
  const fields = { kind: 'quest', campaignId: campaign.id, name: nameFor(t), ...questStart(), parts: [newPart(words)], threads: [threadOf(t)] };
  // The id comes out of the thread, so that two screens make one quest of it.
  // A secret's has the moment in it too: a guess at the words proves nothing.
  const id = `pg-${longHash([campaign.id, t.key, t.kind === 'secret' ? t.since : ''].join('\n'))}`;
  const { made, record } = await db.add('pages', { ...newPage(fields), id });
  if (made) return record;
  if (record.kind !== 'quest') return addPage(fields);
  // It was one before, and the thread was taken off it since.
  return changePage(record, (now) => ((now.threads || []).some((x) => x?.key === t.key) ? now
    : { ...now, threads: [...(now.threads || []), threadOf(t)] }));
}

function offers(campaign, events, open, onCampaign) {
  const list = offered(events, campaign);
  if (!list.length) return null;
  const quests = list.filter((t) => t.kind === 'quest');
  const others = list.filter((t) => t.kind !== 'quest');
  const run = async (work, said) => {
    if (busy.has('offer')) return;
    busy.add('offer');
    try { await work(); toast(said, 'ok'); } catch (err) { toast(err.message || String(err), 'bad'); }
    busy.delete('offer');
    repaintQuests();
  };
  const row = (t) => {
    const into = open.length ? el('select', { 'aria-label': `Add to a quest: ${t.summary}`, 'data-keep': `quest:into:${t.key}`,
      onChange: (e) => {
        const quest = kept.get(e.target.value);
        if (!quest) return;
        // Their own words are no news to them. A secret told to the DM alone is.
        const step = { ...newStep(nameFor(t)), shown: !isPrivate(t) };
        run(async () => {
          kept.put(await changePage(quest, (now) => ((now.threads || []).some((x) => x?.key === t.key) ? now
            : { ...now, steps: [...(now.steps || []), step], threads: [...(now.threads || []), threadOf(t, step.id)] })));
        }, `A step of ${quest.name} now`);
      } }, el('option', { value: '' }, 'Add to a quest'), open.map((q) => el('option', { value: q.id }, q.name || 'No name'))) : null;
    return el('div', { class: 'quest-offer', 'data-thread': t.key },
      el('span', { class: 'grow' }, el('span', { class: 'chip' }, KIND[t.kind]), ' ', t.summary || '',
        t.for === 'dm' ? el('small', { class: 'muted' }, ' (only they and you can read this)') : null),
      el('div', { class: 'btnrow' },
        el('button', { class: 'act small', type: 'button', 'aria-label': `Make it a quest: ${t.summary}`,
          onClick: () => run(async () => { kept.put(await adopt(t, campaign)); }, 'It is a quest now, hidden from players') }, 'Make it a quest'), into,
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Leave it: ${t.summary}`,
          onClick: () => run(async () => {
            const saved = await changeCampaign(campaign, (c) => { c.questsLeft = [...new Set([...(c.questsLeft || []), t.key])]; });
            campaign.questsLeft = saved.questsLeft;
            onCampaign?.(saved);
          }, 'Left as it is') }, 'Leave it')));
  };
  return el('details', { class: 'desk-fold quest-offers', 'data-keep': 'quest:offers', 'data-opened': 'false' },
    el('summary', {}, `From the players' notes: ${list.length}`),
    quests.map(row), others.length && quests.length ? el('h4', { class: 'eyebrow' },
      others.some((t) => t.kind === 'rumour') ? 'Promises, secrets and rumours' : 'Promises and secrets') : null, others.map(row));
}

/* ------------------------------------------------------------------ */
/* the Stage                                                           */
/* ------------------------------------------------------------------ */

/** Two taps close one: the button here, and how it ended. */
/** `test` keeps to some of them: those of a region, or of a place. */
export function stageQuests(campaign, test = () => true) {
  return panel(() => {
    const open = inOrder(questsOf(campaign).filter((q) => stateOf(q) === 'open' && test(q)));
    const out = [el('span', { class: 'lvl' }, 'Quests')];
    if (!open.length) out.push(el('p', { class: 'muted fine' }, 'No open quest. All of them are on the world, under Quests.'));
    for (const q of open.slice(0, FEW)) {
      const asks = closing === q.id;
      out.push(el('div', { class: 'quest-row', 'data-quest': q.id },
        el('div', { class: 'quest-head' }, el('strong', { class: 'grow' }, bookLink('pages', q.id, q.name || 'No name')),
          el('div', { class: 'btnrow' }, asks ? stateButtons(q, campaign) : null, el('button', {
            class: 'act ghost small', type: 'button', 'data-keep': `quest:close:${q.id}`, 'aria-label': `${asks ? 'Not yet' : 'Close it'}: ${q.name}`,
            onClick: () => { closing = asks ? null : q.id; repaintQuests(); },
          }, asks ? 'Not yet' : 'Close it'))), overLines(q, campaign), stepList(q)));
    }
    if (open.length > FEW) out.push(el('p', { class: 'muted fine' }, `And ${open.length - FEW} more. All of them are on the world, under Quests.`));
    return out;
  }, { class: 'panel rivets quest-board' });
}

export const openQuests = (campaign, test = () => true) => questsOf(campaign).filter((q) => stateOf(q) === 'open' && test(q)).length;

/* ------------------------------------------------------------------ */
/* the World book                                                      */
/* ------------------------------------------------------------------ */

/**
 * The fields of a quest. `tools` are the book's own ways to draw a field, so
 * that typed words are kept there as everywhere: text(field, label, open, more)
 * and pick(id, label, options, now, save, open, said). save(patch) and
 * change(fn) save the page.
 */
export function questFields({ page: q, campaign, people, places, tools: { text, field, pick, save, change, press } }) {
  const open = isShownPage(q);
  const told = (what) => Array.isArray(q.told) && q.told.includes(what);
  const seen = (what) => open && told(what);
  const once = (yes) => [open && shownTo(q) !== true ? `Only ${whoSees(q)} can see this` : undefined, yes ? 'Players can see this once the page is shown' : 'Only you can see this'];
  const tell = (what, label) => el('button', { type: 'button', class: 'act ghost small', 'aria-pressed': String(told(what)),
    'data-keep': `quest:told:${what}`, onClick: () => press(() => save((now) => {
      const had = Array.isArray(now.told) ? now.told : [];
      return { told: told(what) ? had.filter((x) => x !== what) : [...had.filter((x) => x !== what), what] };
    })) }, label);
  const steps = stepsOf(q);
  const setStep = (id, patch) => (now) => ({ steps: (now.steps || []).map((s) => (s?.id === id ? { ...s, ...patch } : s)) });
  return [
    el('div', { class: 'book-field' }, el('span', { class: 'eyebrow' }, 'Players are told'),
      el('div', { class: 'btnrow', role: 'group', 'aria-label': 'What players are told' },
        tell('state', 'How it stands'), tell('giver', 'Who gave it'), tell('where', 'Where'), tell('reward', 'The reward'))),
    pick('state', 'How it stands', Object.entries(STATES), stateOf(q), (state) => change((p) => setQuestState(p, state, campaign)), seen('state'), once(told('state'))),
    pick('giver', 'Who gave it', [['', 'Nobody named'], ...people.map((p) => [p.id, p.name || 'No name'])],
      people.some((p) => p.id === q.giverId) ? q.giverId : '', (id) => save({ giverId: id || null }), seen('giver'), once(told('giver'))),
    pick('region', 'Region', [['', 'None'], ...(campaign?.regions || []).map((r) => [r.id, r.name || 'No name'])],
      q.regionId || '', (id) => save({ regionId: id || null }), seen('where'), once(told('where'))),
    ...[['helpsId', 'Doing it helps'], ['crossesId', 'Doing it crosses']].map(([key, label]) => ((campaign?.factions || []).length
      ? pick(key, label, [['', 'No faction'], ...campaign.factions.map((f) => [f.id, f.name || 'No name'])],
        campaign.factions.some((f) => f.id === q[key]) ? q[key] : '', (id) => save({ [key]: id || null }), false) : null)),
    places.length ? pick('place', 'Place', [['', 'None'], ...places.map((p) => [p.id, p.name || 'No name'])],
      places.some((p) => p.id === q.placeId) ? q.placeId : '', (id) => {
        const at = places.find((p) => p.id === id)?.regionId;
        return save({ placeId: id || null, ...(at ? { regionId: at } : {}) });
      }, seen('where'), once(told('where'))) : null,
    text('reward', 'Reward', seen('reward'), { long: true, said: once(told('reward')), placeholder: '200 gp and a +1 Longsword' }),
    ...steps.map((s, i) => {
      const box = field({ key: `pages:${q.id}:step:${s.id}`, label: `Step ${i + 1}`, value: s.text, open: open && s.shown === true,
        said: once(s.shown === true), placeholder: 'What has to be done',
        save: async (typed, was) => {
          let stored = typed;
          await save((now) => {
            const there = stepsOf(now).find((x) => x.id === s.id);
            stored = there ? bothWordings(there.text, was, typed, true) : typed;
            return there ? setStep(s.id, { text: stored })(now) : { steps: [...(now.steps || []), { ...s, text: typed }] };
          });
          return stored;
        } });
      box.append(el('div', { class: 'btnrow book-part' },
        el('button', { type: 'button', class: 'act ghost small', 'aria-pressed': String(s.done === true), 'aria-label': `Step ${i + 1} is done`,
          onClick: () => press(() => save(setStep(s.id, { done: s.done !== true }))) }, 'Done'),
        el('button', { type: 'button', class: 'act ghost small', 'aria-pressed': String(s.shown === true),
          'aria-label': `Players can see step ${i + 1}`,
          onClick: () => press(() => save(setStep(s.id, { shown: s.shown !== true }))) }, 'Players can see it'),
        el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Remove step ${i + 1}`,
          onClick: () => {
            if (box.savedText().trim() && !window.confirm(`Remove step ${i + 1}?`)) return;
            // A thread that was this step is the players' own again.
            press(() => save((now) => ({ steps: (now.steps || []).filter((x) => x?.id !== s.id),
              threads: (now.threads || []).filter((x) => x?.stepId !== s.id) })));
          } }, 'Remove step')));
      return box;
    }),
    el('div', { class: 'btnrow book-more' }, el('button', { type: 'button', class: 'act ghost small',
      onClick: () => press(() => save((now) => ({ steps: [...(now.steps || []), newStep()] })), 'step') }, 'Add a step'),
    q.reward ? el('button', { type: 'button', class: 'act ghost small', onClick: () => giveReward(q) }, 'Give the reward') : null),
  ].filter(Boolean);
}
