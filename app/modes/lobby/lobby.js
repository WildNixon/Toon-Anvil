/**
 * The lobby - where a session starts, and where everyone waits together.
 *
 * Before this, hosting a game was buried: DM shell, Setup lens, scroll past
 * the workshop, open the table, then read a code off a panel while five
 * people ask whether it worked. And a player who had joined had nowhere to
 * BE - they were dropped straight onto a character sheet with no sense that
 * anyone else was there.
 *
 * So this is one screen with three faces, chosen by what is actually true:
 *
 *   nobody hosting   -> host a game, or play on your own
 *   hosting, waiting -> the queue: who is here, what they picked, who is ready
 *   started          -> the session is underway; go to your screen
 *
 * The queue is the point. A lobby you can see other people in is the
 * difference between "did it work?" shouted across a room and a screen that
 * simply shows Kim arriving.
 *
 * Nothing here can write another seat's data. Everything a player does is
 * their own join and their own claim, and the DM's controls are the ones the
 * server already gates on a DM token.
 */

import { getState, el, keeping, toast } from '../../core/store.js';
import * as session from '../../core/session.js';
import * as live from '../../core/live.js';
import { actionSheet } from '../../ui/kit.js';
import { qrSvg } from '../../ui/qr.js';
import { listCampaigns, activeCampaign, setActive } from '../../core/campaign.js';
import { listShelf, uploadPdf, verdictLine } from '../../core/shelf.js';
import { campaignStartBlock, deckBooks } from '../dm/founding.js';
import { log } from '../../core/events.js';
import * as sfx from '../../core/sfx.js';
import { show as showMoment, SESSION_MOMENT } from '../../ui/moments.js';
import { go, newHero, refreshChrome, selectCharacter } from '../../app.js';
import { nextPanel, readAnswers } from '../table/next.js';
import { classOf, crest } from '../../ui/classes.js';
import { seatCard, heroPicks } from '../../ui/welcome.js';

export const title = 'Lobby';

let container = null;
let unsubscribe = null;
let busy = false;
// Held across redraws so a half-typed name survives a player arriving.
const draft = { host: 'DM', join: '', code: '', colour: null };
// The host face is campaign-first, so it needs the campaign list and the
// shelf. Both live here so draw() can stay synchronous.
let campaigns = [];
let activeCamp = null;
let shelfListing = null;
let shelfFetching = false;
// What was carried over when the table was closed just now, in words. Null is
// that no session was closed, and false that the prep sheet was not ended.
let ended = null;
let ending = null;       // { left }: the sheet is ended, for a table that would not close yet
// { name } while a dropped PDF is being read - which can be minutes.
let filing = null;

async function refreshCampaigns() {
  campaigns = await listCampaigns().catch(() => []);
  activeCamp = await activeCampaign(campaigns).catch(() => null);
  await readAnswers(activeCamp);
}

/** One in-flight shelf fetch, however many redraws ask. */
function ensureShelf() {
  if (shelfListing !== null || shelfFetching) return;
  shelfFetching = true;
  listShelf().then((r) => {
    shelfFetching = false;
    shelfListing = r;
    if (container?.dataset.rendered === 'lobby') draw();
  });
}

export async function render(root) {
  container = root;
  // Entering the mode re-reads the shelf: it is server state another surface
  // (the Deck, the workshop drop, the CLI) may have grown since we looked.
  shelfListing = null;
  await session.refresh().catch(() => {});
  await refreshCampaigns();
  draw();

  if (unsubscribe) unsubscribe();
  // The whole screen is other people arriving, so it redraws on the table
  // and on characters - a claim changes a row without changing the table.
  // Campaigns too: the host face lists them, and a founding in another tab
  // should appear here without a reload.
  unsubscribe = live.subscribe(['table', 'characters', 'campaigns', 'pages'], async ({ changes, gap }) => {
    if (container?.dataset.rendered !== 'lobby') {
      unsubscribe?.(); unsubscribe = null; return;
    }
    // Who comes is said as a change of the pages, and players are not told.
    if (!gap && changes.every((c) => c.kind === 'pages')) {
      if (!session.isDm() || !activeCamp?.nextSession) return;
      await readAnswers(activeCamp);
      if (container?.dataset.rendered === 'lobby') draw();
      return;
    }
    const wasStarted = session.started();
    await session.refresh().catch(() => {});
    await refreshCampaigns();
    await refreshChrome().catch(() => {});

    // The DM said go. Leave the queue on our own rather than waiting to be
    // told - that is the whole point of everyone sitting in one room.
    //
    // Deliberately ONLY from this screen. Yanking somebody out of Build
    // mid-edit because a flag flipped elsewhere would be the same feature
    // behaving like a bug.
    if (!wasStarted && session.started()) {
      toast('The session has started', 'ok');
      return go(session.isDm() ? 'dm-stage' : 'sheet');
    }
    draw();
  });
}

function draw() { if (container) keeping(container, paint); }

function paint() {
  container.innerHTML = '';
  const open = session.isOpen();
  const status = session.current() || {};

  if (session.waiting()) return drawWaiting();
  if (!open) return drawHost();
  if (session.needsJoin()) return drawJoin();
  return drawQueue(status);
}

/* ------------------------------------------------------------------ */
/* 1. nobody is hosting                                                */
/* ------------------------------------------------------------------ */

/** On a player's device there is nothing to host, only somebody to wait for. */
function drawWaiting() {
  container.append(el('div', { class: 'panel rivets accent', role: 'status' },
    el('h3', {}, 'Waiting for your DM'),
    el('p', { class: 'muted' }, 'This page changes by itself when the table opens.')));
}

function drawHost() {
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Start a session'));
  panel.append(el('h3', {}, 'Set the campaign, then open the table'));
  panel.append(el('p', { class: 'muted' },
    'Everyone on this network joins with a short code, and you start when '
    + 'the room is ready.'));

  // -- the campaign, first ------------------------------------------------
  if (campaigns.length) {
    panel.append(el('h4', {}, 'Resume a campaign'));
    panel.append(el('ul', { class: 'resume' }, campaigns.map((c) => el('li', { class: activeCamp?.id === c.id ? 'is-on' : '' },
      el('div', {}, el('strong', {}, c.name),
        el('small', {}, `Day ${c.day || 1}${c.sourceName ? `, from ${c.sourceName}` : ''}`)),
      activeCamp?.id === c.id
        ? el('span', { class: 'chip ok' }, 'this one')
        : el('button', {
          class: 'act ghost small',
          onClick: async () => {
            await setActive(c.id);
            await refreshCampaigns();
            draw();
          },
        }, 'Play this one')))));
  }

  // Starting a new one is the rarer wish once there is one to resume.
  const fresh = campaigns.length ? el('details', { class: 'more', 'data-keep': 'lobby:new', 'data-opened': 'false' },
    el('summary', {}, 'Begin a new campaign')) : panel;
  if (fresh !== panel) panel.append(fresh);
  fresh.append(campaignStartBlock({
    hero: true,
    books: deckBooks(shelfListing).filter((b) => b.extractedOk),
    shelfPending: shelfListing === null,
    all: campaigns,
    emptyHint: 'No settings or adventures on the shelf yet. Drop a .pdf '
      + 'below and it files itself; then it appears here.',
    onNeedShelf: ensureShelf,
    // The Lobby founds and stays put - no section filing here. The Deck's
    // book nudge picks that up the next time the DM opens it.
    onFound: async () => { await refreshCampaigns(); draw(); },
  }));
  fresh.append(pdfRow());

  // -- then the table -----------------------------------------------------
  const host = el('div', { class: 'host-row' });
  panel.append(host);
  if (ended !== null) container.append(endedPanel());
  host.append(el('p', {}, activeCamp
    ? `Playing: ${activeCamp.name}`
    : 'No campaign picked - hosting a pickup game'));
  const name = el('input', {
    type: 'text', value: draft.host, 'aria-label': 'Your name at the table',
    onInput: (e) => { draft.host = e.target.value; },
  });
  const row = el('div', { class: 'btnrow' });
  row.append(name);
  row.append(el('button', {
    class: 'act',
    onClick: async () => {
      if (busy) return;
      busy = true;
      let out;
      // finally, not a trailing assignment: anything that throws between
      // here and there would leave busy set and every later press dead.
      try {
        // Resolved at click time, not draw time: the campaign picked ten
        // seconds ago is the one the table should carry.
        const camp = await activeCampaign().catch(() => null);
        out = await session.openTable(draft.host.trim() || 'DM',
          camp ? { campaignId: camp.id, campaignName: camp.name } : {});
      } finally { busy = false; }
      if (out?.error || out?.status === 403) {
        // The server only lets the machine it runs on open a table - a
        // player who could open one could rotate the code and lock the DM out.
        toast(out.error || 'Only the machine running the server can host', 'bad');
        return;
      }
      await session.setLocalRole('dm');
      await refreshChrome().catch(() => {});
      toast('The table is open', 'ok');
      draw();
    },
  }, 'Host a game'));
  host.append(row);
  container.append(panel);
  comingNext();

  const { character } = getState();
  const solo = el('div', { class: 'lobby-solo' });
  solo.append(el('h3', {}, 'Or on your own'));
  solo.append(el('p', { class: 'muted' }, 'No table, no code, nothing to join.'));
  solo.append(el('div', { class: 'seat-cards' },
    seatCard('player', { label: 'Play on my own', hero: character,
      line: character ? `Open ${character.name || 'your hero'}'s book` : 'Your hero\'s own book',
      onClick: async () => { await session.setLocalRole('player'); go('sheet'); } }),
    seatCard('dm', { label: 'Prep as the DM', line: 'The desk: fights, places, the story so far',
      onClick: async () => { await session.setLocalRole('dm'); go('dm-stage'); } })));
  container.append(solo);
}

/** When the table plays again, and who comes. Last on the screen, and gone when it is over. */
function comingNext() {
  const next = nextPanel(activeCamp, draw);
  if (next) container.append(next);
}

/** After a session: what is on the next sheet already, and the recap while it is fresh. */
function endedPanel() {
  return el('div', { class: 'panel rivets', role: 'status' }, el('h3', {}, 'That was tonight'),
    ended ? el('p', {}, `${ended} carried over to the next prep sheet.`) : null,
    ended === false ? el('p', {}, 'Your prep sheet was not ended, so nothing is carried over yet. Press "That session is over" on Prep.') : null,
    el('div', { class: 'btnrow' }, el('button', { class: 'act', onClick: async () => {
      ended = null;
      const [{ openRecap }] = await Promise.all([import('../dm/shared.js'), session.setLocalRole('dm')]);
      openRecap();
    } }, 'Write the recap'),
    el('button', { class: 'act ghost', onClick: () => { ended = null; draw(); } }, 'Not now')));
}

/** Drop a book, watch it file itself, begin from it - without leaving. */
function pdfRow() {
  const box = el('div', { class: 'lobby-pdf' });
  box.append(el('span', { class: 'eyebrow' }, 'Or drop a fresh book'));

  if (filing) {
    // uploadPdf is synchronous by contract: the response IS the finished
    // verdict, so there is no progress to poll - just an honest busy line.
    box.append(el('p', { class: 'muted' },
      `Reading ${filing.name}... a big book takes a minute or two, and the `
      + 'rest of the app keeps working while it grinds.'));
    return box;
  }

  box.append(el('input', {
    type: 'file', accept: '.pdf', 'aria-label': 'Campaign book PDF',
    onChange: async (e) => {
      const f = e.target.files?.[0];
      if (f) await shelveBook(f);
    },
  }));
  box.append(el('p', { class: 'muted' },
    'It goes on the shelf and appears above, ready to begin.'));
  return box;
}

async function shelveBook(f) {
  filing = { name: f.name };
  draw();
  toast(`Reading ${f.name} - a big book takes a minute or two...`, 'ok');
  const res = await uploadPdf(f);
  filing = null;
  // Minutes may have passed. If the DM wandered off to another mode, say
  // what happened in a toast and leave their screen alone.
  toast(verdictLine(res), res.status === 200 ? 'ok' : 'bad');
  if (container?.dataset.rendered !== 'lobby') return;
  shelfListing = null;
  draw();
}

/* ------------------------------------------------------------------ */
/* 2. a table is open and this browser has no seat                     */
/* ------------------------------------------------------------------ */

function drawJoin() {
  // A ?code= arrival prefills the overlay gate - and this face too, read
  // from the same stash, so dismissing the overlay does not throw away the
  // code the link carried. Consumed on read: a code is a per-table fact,
  // not a preference.
  if (!draft.code) {
    try {
      draft.code = sessionStorage.getItem('toonanvil.joincode') || '';
      sessionStorage.removeItem('toonanvil.joincode');
    } catch { /* storage denied - typing it still works */ }
  }

  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Join'));
  panel.append(el('h3', {}, 'A table is open'));
  panel.append(el('p', { class: 'muted' },
    'Type the code the DM read out.'));

  const code = el('input', {
    type: 'text', value: draft.code, 'aria-label': 'Join code',
    placeholder: 'ANVIL-XXXX', class: 'code join-code', autocapitalize: 'characters',
    autocomplete: 'off', spellcheck: 'false',
    onInput: (e) => { draft.code = e.target.value; },
  });
  const who = el('input', {
    type: 'text', value: draft.join, 'aria-label': 'Your name',
    placeholder: 'Your name',
    onInput: (e) => { draft.join = e.target.value; },
  });
  const row = el('div', { class: 'join-row' });
  row.append(code, who);
  row.append(el('button', {
    class: 'act',
    onClick: async () => {
      if (busy) return;
      const c = draft.code.trim().toUpperCase();
      const n = draft.join.trim();
      if (!c || !n) return toast('Both the code and a name are needed', 'warn');
      busy = true;
      let out;
      try { out = await session.join({ code: c, name: n }); }
      finally { busy = false; }
      if (!out?.ok) return toast(out?.error || 'That code was not accepted', 'bad');
      await refreshChrome().catch(() => {});
      toast('You are at the table', 'ok');
      draw();
    },
  }, 'Join the table'));
  panel.append(row);
  container.append(panel);
}

/* ------------------------------------------------------------------ */
/* 3. seated: the queue                                                */
/* ------------------------------------------------------------------ */

function drawQueue(status) {
  const isDm = session.isDm();
  const started = Boolean(status.started);

  // What the room is playing, said to every seat - a player queueing for
  // "Curse of the Amber Throne" should not have to ask. Absent for a pickup
  // game, which names no campaign on purpose.
  if (status.campaignName) {
    container.append(el('p', { class: 'lobby-playing' }, 'Playing ', el('strong', {}, status.campaignName)));
  }
  if (started) container.append(startedBanner(isDm));
  if (isDm) {
    container.append(el('div', { class: 'lobby-dm' }, hostCard(status),
      el('div', {}, rosterCard(status, isDm), dmControls(status, started))));
  } else container.append(pickCard(status), rosterCard(status, isDm));
  comingNext();
}

function startedBanner(isDm) {
  const box = el('div', { class: 'panel accent rivets', role: 'status' });
  box.append(el('span', { class: 'lvl accent' }, 'Underway'));
  box.append(el('h3', {}, 'The session has started'));
  box.append(el('div', { class: 'btnrow' }, el('button', {
    class: 'act',
    onClick: () => go(isDm ? 'dm-stage' : 'sheet'),
  }, isDm ? 'Go to the Stage' : 'Go to my character')));
  return box;
}

/** The code, the link, and the square a phone camera reads. */
function hostCard(status) {
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'How they get in'));
  if (status.code) panel.append(el('div', { class: 'code big-code' }, status.code));
  // The server reports where it actually bound, port drift and all. The
  // link carries the CODE, which is shoutable by design; the join token
  // never rides in a URL.
  const lan = (status.addresses || []).find((a) => !a.includes('127.0.0.1'));
  if (status.lanHint && lan && status.code) {
    const url = `${lan}/?code=${status.code}`;
    panel.append(el('p', { class: 'muted' },
      'Point a phone\'s camera here, or open this address:'));
    panel.append(el('input', {
      type: 'text', readonly: true, value: url, class: 'code join-link',
      'aria-label': 'Join link',
      onFocus: (e) => e.target.select(),
    }));
    panel.append(el('div', {
      class: 'qr', html: qrSvg(url),
    }));
  } else if (status.lanHint === false) {
    panel.append(el('p', { class: 'muted' },
      'This server is bound to this machine only, so phones cannot reach '
      + 'it yet. Restart with "python run.py --lan" to let them in.'));
  }
  return panel;
}

const lineOf = (c) => (c?.classes || []).map((k) => `${String(k.class || '').replace(/^./, (x) => x.toUpperCase())} ${k.level}`).join(' / ');

/** Who is here, what they have picked, and who is still deciding. */
function rosterCard(status, isDm) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'In the lobby'));
  const players = (status.profiles || []).filter((p) => p.role === 'player');
  const chars = getState().characters || [];

  if (!players.length) {
    panel.append(el('h3', {}, 'Waiting for the first player'));
    panel.append(el('p', { class: 'muted' },
      isDm ? 'Read the code out. They appear here as they arrive.'
        : 'Nobody else yet.'));
    return panel;
  }
  const ready = players.filter((p) => (p.characterIds || []).length > 0);
  panel.append(el('h3', {}, ready.length < players.length ? `${ready.length} of ${players.length} ready`
    : players.length === 1 ? 'The one player here is ready' : `All ${players.length} are ready`));
  const myId = session.me()?.id;
  panel.append(el('ul', { class: 'arrivals' }, players.map((p) => arrival(p,
    (p.characterIds || []).map((id) => chars.find((c) => c.id === id) || { id, name: 'A hero' }), p.id === myId))));
  return panel;
}

/** One player at the door: their hero's colours once they have a hero. */
function arrival(p, heroes, me) {
  const first = heroes[0];
  const id = classOf(first);
  const row = el('li', { class: first ? 'class-card arrival is-ready' : 'arrival', 'data-class': id },
    (id && crest(id, { size: 40 })) || el('span', { class: 'arrival-seat', 'aria-hidden': 'true' }),
    el('div', {}, el('strong', {}, first ? heroes.map((h) => h.name || 'Unnamed').join(', ') : p.name),
      el('small', {}, first ? `${me ? 'You' : p.name}${lineOf(first) ? `, ${heroes.map(lineOf).filter(Boolean).join(' and ')}` : ''}`
        // Not a failure - somebody is reading a character sheet. Saying
        // "picking someone" rather than "not ready" matters when it is on
        // a screen the whole room can see.
        : 'picking someone')),
    first ? el('span', { class: 'ready-mark' }, 'Ready') : null);
  if (p.colour) row.style.setProperty('--seat', p.colour);
  return row;
}

let endSaid = false;        // the end of tonight is in the Story already

/** Give the seat up. The hero is free for whoever sits down next. */
const leaveButton = () => el('button', {
  class: 'act ghost',
  onClick: async () => {
    const sure = await actionSheet({ title: 'Leave the table? Your hero is kept, and is free for anyone to pick.',
      actions: [{ id: 'leave', label: 'Leave' }] });
    if (sure !== 'leave') return;
    const out = await session.leave();
    if (out.offline) { toast(out.error, 'bad'); return; }
    await refreshChrome().catch(() => {});
    toast('You have left the table', 'ok');
    draw();
  },
}, 'Leave the table');

/** A player's own business: which character am I? */
function pickCard(status) {
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Your character'));
  const me = session.me() || {};
  const mine = me.characterIds || [];
  const chars = getState().characters || [];

  if (mine.length) {
    const own = mine.map((id) => chars.find((x) => x.id === id)).filter(Boolean);
    panel.append(el('h3', {}, own.length ? own.map((c) => c.name).join(' and ') : 'Claimed'));
    panel.append(el('p', { class: 'muted' },
      'You are ready. The DM starts when the room is.'));
    panel.append(el('div', { class: 'btnrow' }, el('button', {
      class: 'act ghost',
      onClick: async () => { await selectCharacter(mine[0]); go('sheet'); },
    }, 'Look at my sheet'), leaveButton()));
    return panel;
  }

  // Unclaimed only. A character somebody else has taken is not on offer,
  // and the server would refuse the claim anyway - this just avoids
  // offering a button whose whole job is to fail.
  const taken = new Set((status.profiles || [])
    .flatMap((p) => p.characterIds || []));
  const free = chars.filter((c) => !taken.has(c.id));

  if (free.length) {
    panel.append(el('h3', {}, 'Who will you be?'));
    const claim = async (c) => {
      if (busy) return null;
      busy = true;
      let out;
      try { out = await session.claim(c.id); }
      finally { busy = false; }
      if (!out?.ok) {
        toast(out?.error || 'Somebody got there first', 'bad');
        return draw();   // the claim read the table again: they are off the list
      }
      await selectCharacter(c.id);
      await refreshChrome().catch(() => {});
      return draw();
    };
    panel.append(heroPicks(free.slice(0, 12), (c) => c.name || 'Unnamed', claim));
  } else {
    panel.append(el('h3', {}, 'No characters waiting'));
  }

  if (session.forgeOpen()) {
    panel.append(el('div', { class: 'btnrow' }, el('button', {
      class: `act${free.length ? ' ghost' : ''}`, onClick: newHero,
    }, 'Build a character')));
  } else if (!free.length) {
    panel.append(el('p', { class: 'muted' },
      'The forge is shut, so ask the DM to open it or to hand you one.'));
  }
  panel.append(el('div', { class: 'btnrow' }, leaveButton()));
  return panel;
}

function dmControls(status, started) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Your call'));
  const row = el('div', { class: 'btnrow' });

  row.append(el('button', {
    class: started ? 'act ghost' : 'act',
    onClick: async () => {
      if (busy) return;
      busy = true;
      let out;
      try { out = await session.setStarted(!started); }
      finally { busy = false; }
      if (!out?.ok) return toast(out?.error || 'The server said no', 'bad');
      await session.refresh().catch(() => {});
      // Every other seat is watching the same flag and leaves the queue on
      // its own - nobody has to be told to navigate.
      toast(started ? 'Back to the lobby' : 'Session started', 'ok');
      if (!started) {
        // The DM's own write never comes back over the wire, so the moment
        // every other seat gets from the table edge is fired here - and the
        // start goes on the record as a real event, for the Chronicle and
        // for anything that counts sessions.
        showMoment(SESSION_MOMENT);
        sfx.play('session-start');
        const campaignId = session.current()?.campaignId;
        await log('session_start', { at: new Date().toISOString(), via: 'lobby' },
          { characterId: null, ...(campaignId ? { campaignId } : {}) }).catch(() => {});
      }
      draw();
      if (!started) go('dm-stage');
    },
  }, started ? 'Back to the lobby' : 'Start the session'));

  row.append(el('button', {
    class: 'act ghost',
    onClick: async () => {
      const out = await session.setForge(!session.forgeOpen());
      if (!out.ok) { toast(out.error || 'The forge did not change. Try again.', 'bad'); return; }
      await refreshChrome().catch(() => {});
      draw();
    },
  }, session.forgeOpen() ? 'Close the forge' : 'Open the forge'));

  row.append(el('button', {
    class: 'act ghost',
    onClick: async () => {
      // Written while the table is still open, so it belongs to tonight.
      // Once: a table that would not close is closed again a moment later.
      if (started && !endSaid) {
        const campaignId = session.current()?.campaignId;
        endSaid = await log('session_end', { at: new Date().toISOString(), via: 'lobby' },
          { characterId: null, ...(campaignId ? { campaignId } : {}) }).then(() => true, () => false);
      }
      // What was not used goes on the next prep sheet. Before the table closes:
      // after it, a DM on another device than the server has no seat to save from.
      if (started && activeCamp && !ending) {
        ending = await import('../dm/tonight.js')
          .then((m) => m.endPrep(activeCamp, { since: session.current()?.createdAt })).then((left) => ({ left }), () => null);
      }
      const out = await session.closeTable();
      if (!out.ok) { toast(out.error || 'The table is still open. Try again.', 'bad'); return; }
      ended = started && activeCamp ? ending?.left ?? false : null;
      ending = null;
      endSaid = false;
      await refreshChrome().catch(() => {});
      if (ended === false) toast('The table is closed. Your prep sheet was not ended.', 'warn');
      else toast(`The table is closed${ended ? `. ${ended} carried over to the next prep sheet` : ''}`, 'ok');
      draw();
    },
  }, 'Close the table'));

  panel.append(row);
  panel.append(el('p', { class: 'muted host-word' },
    'Starting takes every seat out of the lobby at once. With the forge open, '
    + 'players can build their own heroes.'));
  return panel;
}
