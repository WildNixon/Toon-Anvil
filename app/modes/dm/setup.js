/**
 * SETUP - before the campaign, and the levers that frame it.
 *
 * The forge (whether players can build), a quick party, and the homebrew
 * workshop - which lives here because homebrew is added and accepted by the
 * DM before the start, and stays a DM-only tool after.
 *
 * Hosting itself lives in the LOBBY. This screen used to carry a complete
 * second copy of the host flow - open form, code, join link, QR - and two
 * ways to do one thing is how neither gets learned. What remains here is a
 * checklist that says whether a table is open and points at the one room
 * where it happens, plus Close for disaster recovery.
 */

import { el, toast, getState, setState } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as session from '../../core/session.js';
import { activeCampaign, changeCampaign } from '../../core/campaign.js';
import { go, refreshChrome } from '../../app.js';
import { closeForTonight, endedPanel } from '../lobby/close.js';
import { forgeParty, RECIPES } from '../../core/pregen.js';

let ctx = null;
let hb = null;       // the homebrew workshop, which owns its own part of the screen

export async function render(root, context) {
  ctx = context;
  root.innerHTML = '';
  root.append(...[endedPanel(ctx.redraw), checklist()].filter(Boolean));
  const bench = el('div', {});
  root.append(workshopHead(), bench);
  hb ||= await import('../../homebrew/homebrew-ui.js');
  hb.render(bench);
}

/* ------------------------------------------------------------------ */

/** One thing to have ready: done or not, a line about it, what to press. */
function item(done, name, says, ...controls) {
  return el('li', { class: `check-row${done ? ' is-done' : ''}` },
    el('span', { class: 'check-mark', 'aria-hidden': 'true' }, done ? '✓' : ''),
    el('div', { class: 'check-words' },
      el('strong', {}, name, el('span', { class: 'vh' }, done ? ' (done)' : ' (to do)')),
      el('p', { class: 'muted fine' }, says)),
    el('div', { class: 'btnrow' }, ...controls));
}

const openLobby = () => el('button', { class: 'act ghost small', onClick: () => go('lobby') }, 'Open the Lobby');

/**
 * What an evening needs, in the order it is needed. The code, the link and
 * the QR live in the Lobby - the one room where hosting happens. Close stays
 * here: when the network is on fire the DM should not have to change rooms.
 */
function checklist() {
  const isOpen = session.isOpen();
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'The table'));
  panel.append(el('h3', {}, isOpen ? 'The table is open' : 'Before you play'));
  const list = el('ol', { class: 'checks' });
  panel.append(list);

  // The campaign is read after the page is up, never before it: a slow
  // answer must not keep a whole screen waiting. The line is the same height
  // either way.
  const world = el('div', { class: 'check-slot' });
  const paint = (c) => world.replaceChildren(item(Boolean(c), 'A campaign',
    c === undefined ? 'Looking...' : c ? `${c.name}, day ${c.day}.` : 'The world the evening happens in. Start one on the Deck.',
    el('button', { class: 'act ghost small', onClick: () => ctx.goToLens('deck') }, c ? 'Open the Deck' : 'Start one')));
  paint(undefined);
  activeCampaign().then((c) => { if (!world.isConnected) return; paint(c || null); paintLimits(c || null); }, () => {});

  // In Build a player picks what the rules give and no more. A house rule is the DM's word.
  const limits = el('div', { class: 'check-slot' });
  const paintLimits = (c) => {
    const off = Boolean(c?.looseBuild);
    limits.replaceChildren(item(!off, off ? 'Building has no limits' : 'Building keeps to the rules', !c ? 'Picks lock when the rules\' number is reached. With a campaign you can lift that.'
      : off ? 'Players may pick more skills, spells and scores than the rules give.' : 'When every pick is used, the rest is locked. Lift it for a house rule or a gift.',
    !c ? null : el('button', { class: 'act ghost small', 'data-keep': 'loose-build', onClick: async () => {
      try { paintLimits(await changeCampaign(c, (now) => { now.looseBuild = !off; })); } catch (err) { toast(err.message || String(err), 'bad'); }
    } }, off ? 'Keep to the rules' : 'Lift the limits')));
  };
  paintLimits(null);

  const ready = (getState().characters || []).length;
  list.append(world, limits);
  if (!isOpen) {
    list.append(item(ready > 0, 'Heroes', ready ? `${ready} on the shelf.`
      : 'Once the table is open you can forge a ready party here, or let the players build.'),
    item(false, 'No table open',
      'Host from the Lobby: open the table, and read the code out while you watch everyone arrive.', openLobby()));
    return panel;
  }

  const players = (session.current()?.profiles || []).filter((p) => p.role === 'player');
  const forge = session.forgeOpen();
  list.append(
    item(players.length > 0, 'Players', players.length
      ? `${players.length} player${players.length === 1 ? '' : 's'}: ${players.map((p) => p.name).join(', ')}`
      : 'Nobody has joined yet. The code and the QR square are in the Lobby.', openLobby()),
    item(ready > 0, 'Heroes', `${ready ? `${ready} on the shelf. ` : ''}Forge ready heroes of level 1, and a phone `
      + 'that scanned the code picks one and plays.', ...quickParty()),
    item(!forge, forge ? 'The forge is open' : 'The forge is closed', forge
      ? 'Players create and rebuild characters freely. Close it when the campaign starts: sheets seal, and levels come from you.'
      : 'Sheets are sealed. Grant levels from Combat, or open it again for a rebuild.', forgeButton(forge)),
  );
  panel.append(el('div', { class: 'btnrow' }, el('button', {
    class: 'act ghost small',
    onClick: async () => {
      if (!window.confirm('Close the table? Every player is disconnected '
        + 'and every join token stops working.')) return;
      if (await closeForTonight(await activeCampaign().catch(() => null), 'setup')) ctx.redraw();
    },
  }, 'Close the table')));
  return panel;
}

/* ------------------------------------------------------------------ */

function quickParty() {
  const count = el('input', {
    type: 'number', min: '1', max: String(RECIPES.length), value: '4',
    'aria-label': 'Party size', class: 'is-short', 'data-keep': 'party-size',
  });
  const forgeBtn = el('button', { class: 'act small' }, 'Forge 4 ready heroes');
  count.addEventListener('input', () => {
    const n = Math.max(1, Math.min(RECIPES.length, Number(count.value) || 1));
    forgeBtn.textContent = `Forge ${n} ready heroes`;
  });
  forgeBtn.addEventListener('click', async () => {
    const n = Math.max(1, Math.min(RECIPES.length, Number(count.value) || 1));
    const { compendium } = getState();
    const heroes = forgeParty(n, {
      classes: compendium.classes,
      species: compendium.species,
      backgrounds: compendium.backgrounds,
      spells: compendium.spells,
      equipment: compendium.equipment,
    }, Date.now() >>> 0);
    // A stop mid-loop must never strand a half party silently - name the
    // count and the reason, because "I clicked Forge and got two heroes"
    // is a mystery nobody at a couch can debug.
    let landed = 0;
    try {
      for (const hero of heroes) {
        await db.put('characters', hero);
        landed += 1;
      }
    } catch (err) {
      toast(`Forged only ${landed} of ${heroes.length} - ${err.message}`, 'bad');
      setState({ characters: await db.list('characters') });
      ctx.redraw();
      return;
    }
    setState({ characters: await db.list('characters') });
    toast(`${heroes.length} heroes wait at the join gate`, 'ok');
    count.value = count.defaultValue;
    ctx.redraw();
  });

  return [count, forgeBtn];
}

/* ------------------------------------------------------------------ */

function forgeButton(forge) {
  return el('button', {
    class: `act${forge ? '' : ' ghost'} small`,
    onClick: async () => {
      const out = await session.setForge(!forge);
      if (!out.ok) { toast(out.error || 'The forge did not change. Try again.', 'bad'); return; }
      toast(forge ? 'The forge is closed. The campaign is on.'
        : 'The forge is open - players may build.', 'ok');
      await refreshChrome();
      ctx.redraw();
    },
  }, forge ? 'Close the forge and start the campaign' : 'Reopen the forge');
}

/* ------------------------------------------------------------------ */

function workshopHead() {
  const head = el('div', { class: 'panel rivets' });
  head.append(el('span', { class: 'lvl' }, 'The workshop'));
  head.append(el('h3', {}, 'Homebrew, accepted before it reaches the table'));
  head.append(el('p', { class: 'muted fine' },
    'Ingest a homebrew page, PDF or file; measure it; accept what earns a '
    + 'place. Content you accept here is yours to use across every DM '
    + 'screen - players never see this bench, only what comes off it.'));
  return head;
}
