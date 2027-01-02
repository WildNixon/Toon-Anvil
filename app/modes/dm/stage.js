/**
 * STAGE - the live now.
 *
 * One screen for the moment of play: who is at the table, the fight, and the
 * party's vitals. The strip at the top is also where the DM's levers live -
 * the forge, the level-up grants, assigning characters - because granting a
 * level is something you do while looking at the party, not in a settings
 * page.
 *
 * QUIET RULE: no text or number inputs in the table strip. The gym's runner
 * flow grabs `main input[type=number]` for the damage field and the monster
 * search by position; a stray input above the runner would hijack both.
 * Buttons and selects only.
 */

import { deckDay, dueStrip, somethingDue } from './days.js';
import * as sfx from '../../core/sfx.js';
import { getState, el, toast, keeping, watch } from '../../core/store.js';
import { db } from '../../core/db.js';
import { go } from '../../app.js';
import * as session from '../../core/session.js';
import { waySelect } from './trades.js';
import { freeButton } from '../../ui/seats.js';
import { weatherFor } from '../../core/weather.js';
import { currentRegion } from '../../core/campaign.js';
import { boardOf, buildMetric } from '../../core/chartdata.js';
import { openBoard } from './board.js';
import { draw as drawChart } from '../../ui/charts/index.js';
import {
  runnerPanel, followHeroes, onFightMoved, publish, state as fight, addMonsters, setTokenPosition, standsOn,
  sendTrouble, onSendTrouble, ritualsHeard, ritualSeen, lain, hearCasts, hearSeenTo,
} from './runner.js';
import * as desk from './fightdesk.js';
import { mapIdle, mapView } from '../../ui/map.js';
import { sheetPrompt } from '../../ui/kit.js';
import { partyPanel } from './party.js';
import { hiddenPanel } from './hidden.js';
import { diceRail } from '../../ui/components/dicerail.js';
import { doneStrip } from '../../ui/components/liveside.js';
import { bedsHere, playBed, stopBed, nowPlaying, bedForSky } from '../../core/providers.js';
import { heroTag } from '../../ui/classes.js';
import { soundButton } from '../../ui/soundtoggle.js';
import { soundboard } from './soundboard.js';
import { readyList } from './reveal.js';
import { lookButton } from './look.js';
import * as speak from '../../core/speak.js';
import { openQuests, stageQuests } from './quests.js';
import { hasPrep, stagePrep } from './tonight.js';
import { socialPanel } from './social.js';
import { anyLines } from './lines.js';
import * as live from '../../core/live.js';

let box = null;
let ctx = null;
let campaign = null;
let npcs = [];
let onCampaign = null;
let onSaved = null;
let lateQuests = false;
let onDrawn = null;         // whoever stands round the Stage and goes by the fight
let leversOpen = false;   // forge, grants and seats, on this screen
/** Setup sends the DM to the levels: the box is open when the Screen comes. */
export const showLevers = () => { leversOpen = true; };

export function render(root, context, activeCamp = null, extra = {}) {
  box = root;
  elsewhere = null;
  ctx = context;
  campaign = activeCamp;
  npcs = extra.npcs || [];
  onCampaign = extra.onCampaign || null;
  onSaved = extra.onSaved || null;
  lateQuests = extra.lateQuests || false;
  onDrawn = extra.onDrawn || null;
  draw();
}

/**
 * The quests and the lines of the timeline are here, after the first draw.
 * Nothing the DM may be reaching for moves for them: the sheet and the quests go under the
 * rail, and what is due is said now and stands at the top once the Stage is
 * drawn again.
 */
export function arrived() {
  if (!box?.isConnected || !campaign) return;
  const rail = box.querySelector('.cockpit-rail');
  // One that was drawn since is there already.
  if (hasPrep(campaign) && !rail?.querySelector('[data-prep]')) rail?.append(fold('Prep sheet', stagePrep(campaign, deploy), false));
  if (openQuests(campaign) && !rail?.querySelector('[data-quests]')) rail?.append(fold('Quests', stageQuests(campaign)));
  if (somethingDue(campaign) && !box.querySelector('.due-strip')) toast('A day you planned for has come. Campaign says what it brings.');
}

/**
 * A rail panel the DM can fold away. <details> rather than a button pair:
 * it is the accessible, keyboard-native disclosure, and it adds no new
 * button strings for the UI tests to trip over. Open by default, but for
 * what is only used now and then.
 */
function fold(title, panel, open = true) {
  const wrap = el('details', {
    class: 'rail-fold', open, 'data-keep': `fold:${title}`, 'data-opened': String(open),
  });
  wrap.append(el('summary', {}, title));
  wrap.append(panel);
  return wrap;
}

/**
 * On the DM's other screens a cast is still heard: a fight takes those of the
 * last minutes with it. One ear, whichever of the Stage and the Screen was first.
 */
let ears = null;
let earsAt = null;      // where it was drawn last: each visit has another place, and the first one says nothing of the last
export function hearElsewhere(container) {
  earsAt = container;
  ears ||= live.subscribe(['events', 'encounters'], (news) => {
    if (['dm-stage', 'dm-screen'].includes(earsAt.dataset.rendered)) return;
    const about = (kind) => news.gap || news.changes.some((c) => c.kind === kind);
    if (about('events')) hearCasts();
    if (about('encounters')) hearSeenTo();
  });
}

/**
 * Said for as long as it is true, not once in a toast: the DM looks up from
 * the dice eventually, and the screen has to still be saying it.
 */
export function sendNotice() {
  const host = el('div', { 'data-send': '', role: 'alert' });
  paintSendNotice(host);
  return host;
}

function paintSendNotice(host) {
  const why = sendTrouble();
  host.replaceChildren(...(why ? [el('div', {
    class: 'strip is-trouble',
  }, el('span', { class: 'chip bad' }, 'Not sent'),
  el('span', { class: 'grow' }, `${why}. Trying again every few seconds.`))] : []));
}

onSendTrouble(() => {
  document.querySelectorAll('[data-send]').forEach(paintSendNotice);
});

// Another window's fight took the place of this one's: show it.
onFightMoved(() => { if (box?.isConnected) draw(); });
// A rule switched on or off in another window is on this fight at once, or gone from it. The Screen does so itself.
watch('tableRules', () => mapIdle().then(() => { if (box?.isConnected) draw(); }));

// The DM's one screen has the Stage's tools at its side, and draws itself.
let elsewhere = null;
function draw() { if (elsewhere) elsewhere(); else if (box) keeping(box, paint); }

/** The table's levers, prepared fights, the beds and the voices, for the side of the DM's one screen. */
export function deskTools({ ctx: context, campaign: camp, npcs: people, redraw, onCampaign: change }) {
  [box, ctx, campaign, npcs, onCampaign, elsewhere] = [null, context, camp, people, change, redraw];
  const table = tableStrip();
  // What is about the players stands with the players.
  table.querySelector('.table-levers')?.append(el('div', { class: 'btnrow' }, ...[lookButton(), chartsButton()].filter(Boolean)));
  return { table, ambience: ambiencePanel(), voice: voicePanel(), prepared: camp ? () => preparedPanel() : null };
}

function paint() {
  box.innerHTML = '';
  // First, so what is published below carries the heroes as they are now.
  followHeroes(getState().characters || [], ctx.sources(), ctx.monsters);

  box.append(sendNotice());
  if (campaign && onSaved) box.append(dueStrip(() => ({ campaign, keep: onSaved })));
  box.append(el('div', { class: 'stage-bar' }, tableStrip(), prepButton(), lookButton(), rulesButton(), chartsButton()));

  // Every mutation in the runner ends in a redraw, so publishing here covers
  // all of them without each button having to remember. publish() skips a
  // write that would change nothing, and does nothing at all with no table
  // open - a solo DM never touches the network.
  publish();

  // The cockpit: the fight holds the middle, everything a DM glances at
  // sits in one rail beside it. DOM ORDER IS LOAD-BEARING - the runner
  // comes first so the flows (and muscle memory) still find the damage
  // field as the first number input on the screen; the rail is placed to
  // the right by grid, not by document order.
  const cockpit = el('div', { class: 'cockpit' });
  const main = el('div', { class: 'cockpit-main' });
  const rail = el('div', { class: 'cockpit-rail' });

  main.append(...ritualNotes(draw), runnerPanel({
    characters: getState().characters || [],
    sources: ctx.sources(), monsters: ctx.monsters, redraw: draw, desk,
  }));

  // A talk, below the fight: its fields may not come before the damage field.
  main.append(socialPanel({ campaign }));

  // Between fights the middle of the desk is for the next one.
  const quiet = !fight.combatants.length;
  if (campaign && quiet) main.append(preparedPanel(), pressingPanel());

  if (campaign) rail.append(readyList(campaign));
  if (campaign?.mapId && fight.combatants.length) {
    rail.append(fold('Board', boardPanel()));
  }
  // Who hides, and what each foe makes of it: over the party, fight or none.
  const hidden = hiddenPanel(getState().characters || [], { foes: fight.combatants, statOf: (c) => (c.kind === 'pc' ? null : desk.statOf(c, ctx.monsters)),
    laid: lain, redraw: draw });
  if (hidden) rail.append(hidden);
  rail.append(fold('The party',
    partyPanel(getState().characters || [], ctx.sources(), { packs: true })));
  // The players' rolls, as they land - the DM sees the nat 20 without
  // anyone shouting the number across the couch. Only at a table: solo,
  // there is nobody else rolling.
  if (session.isOpen()) {
    rail.append(fold('Dice', diceRail(getState().characters || [])));
    // Who has called their turn. A player cannot advance the shared fight -
    // the server refuses that and it stays - so End turn is an event, and
    // this is the screen that makes it worth logging. Without it the button
    // would write to a file nobody opens.
    const done = doneStrip(fight.round || 0, fight.fightId);
    if (done) rail.append(fold('Called their turn', done));
  }
  if (campaign && !quiet) rail.append(fold('Prepared', preparedPanel()));
  const prep = campaign && hasPrep(campaign) ? fold('Prep sheet', stagePrep(campaign, deploy), false) : null;
  const quests = campaign && openQuests(campaign) ? fold('Quests', stageQuests(campaign)) : null;
  if (!lateQuests) rail.append(...[prep, quests].filter(Boolean));
  rail.append(fold('Ambience', ambiencePanel()));
  rail.append(fold('Spoken lines', el('div', { class: 'panel rivets' }, anyLines()), false));
  rail.append(fold('Voice', voicePanel(), false));
  if (lateQuests) rail.append(...[prep, quests].filter(Boolean));

  cockpit.append(main, rail);
  box.append(cockpit);
  onDrawn?.();
}

/**
 * A Ritual takes ten minutes that the players may not have, fight or no fight,
 * so it is said until it is pressed away. No clock moves by it: what the time
 * costs is the DM's to say.
 */
export function ritualNotes(redraw) {
  return ritualsHeard().map(({ id, characterId, spell, minutes }) => {
    const who = (getState().characters || []).find((x) => x.id === characterId)?.name || 'A player';
    return el('div', { class: 'strip ritual-note', role: 'status' },
      el('span', { class: 'grow' }, `${who} casts ${spell} as a Ritual. ${minutes} minutes pass.`),
      el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Put away the note about ${spell}`,
        onClick: () => { ritualSeen(id); redraw(); } }, 'Put it away'));
  });
}

/** Between fights: the clocks as they stand. They are moved on Campaign. */
function pressingPanel() {
  const clocks = drawChart(buildMetric('clocks', [], { campaign, seat: 'dm' }), { id: 'stage-clocks' });
  return el('div', { class: 'panel rivets' }, el('span', { class: 'lvl' }, deckDay(campaign, campaign.day)), clocks);
}

/**
 * The ambush drawer. Templates live ON the campaign record - kinds are
 * read-open to seated players, so a separate "templates" kind would have
 * leaked the DM's prep by default; the campaign redactor strips this field
 * instead. Deploying re-rolls hit points through instantiate(), so the same
 * ambush is never the same fight twice.
 */
function preparedPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Prepared'));
  const templates = campaign.encounterTemplates || [];
  const monsterName = (id) => desk.monsterOf(id, ctx.monsters)?.name || id;

  if (!templates.length) {
    panel.append(el('p', { class: 'muted fine' },
      'Nothing prepared yet. Build a fight, then save it here for '
      + 'the moment the party opens the wrong door.'));
  }
  for (const t of templates) {
    const row = el('div', { class: 'desk-row' });
    row.append(el('strong', {}, t.name));
    row.append(el('span', { class: 'muted fine grow' },
      (t.monsters || []).map((m) => `${m.count}× ${monsterName(m.monsterId)}`)
        .join(' · ')));
    row.append(el('button', {
      class: 'act small',
      onClick: () => {
        deploy(t);
      },
    }, 'Deploy'));
    row.append(el('button', {
      class: 'act ghost small', 'aria-label': `Forget ${t.name}`, title: 'Forget this one',
      onClick: async () => {
        await saveTemplates((list) => list.filter((x) => x.id !== t.id));
      },
    }, '×'));
    panel.append(row);
  }

  panel.append(el('div', { class: 'btnrow' },
    el('button', {
      class: 'act ghost small',
      onClick: async () => {
        const inFight = fight.combatants
          .filter((c) => c.kind === 'monster' && c.monsterId);
        if (!inFight.length) {
          toast('No monsters in the fight to save', 'warn');
          return;
        }
        const name = await sheetPrompt({
          title: 'Save as prepared', label: 'Name this encounter',
        });
        if (name === null || !name.trim()) return;
        const groups = {};
        for (const c of inFight) {
          groups[c.monsterId] = (groups[c.monsterId] || 0) + 1;
        }
        const entry = {
          // By the clock: counted, two screens gave two fights one id, and
          // forgetting either forgot both.
          id: `tpl-${Date.now().toString(36)}`,
          name: name.trim().slice(0, 60),
          monsters: Object.entries(groups)
            .map(([monsterId, count]) => ({ monsterId, count })),
        };
        if (await saveTemplates((list) => [...list, entry])) toast(`Prepared: ${entry.name}`, 'ok');
      },
    }, 'Save as prepared')));
  return panel;
}

/** Put a prepared fight on the Stage. True when any of it is there. */
function deploy(t) {
  let landed = 0;
  for (const m of t.monsters || []) {
    const mon = desk.monsterOf(m.monsterId, ctx.monsters);
    if (mon) { addMonsters(mon, m.count); landed += m.count; }
  }
  toast(landed
    ? `${t.name} deployed — fresh hit points rolled`
    : 'None of those monsters are in the bestiary any more', landed ? 'ok' : 'warn');
  draw();
  return landed > 0;
}

/** One tap to the prep sheet: it opens where it stands, beside the fight. */
function prepButton() {
  if (!campaign || !hasPrep(campaign)) return null;
  return el('button', { class: 'act ghost small stage-charts', type: 'button', onClick: () => {
    const sheet = box.querySelector('.prep-stage');
    const fold = sheet?.closest('details');
    if (!fold) return;
    fold.open = true;
    fold.scrollIntoView({ block: 'nearest' });
    fold.querySelector('summary').focus({ preventScroll: true });
  } }, 'Prep sheet');
}

/** `make` gets the list as it is now, not as this screen last saw it. */
const saveTemplates = (make) => onCampaign((c) => {
  c.encounterTemplates = make(c.encounterTemplates || []);
});

/**
 * The battle board: the fight lands on the campaign map. Tokens are the
 * combatants; a drag persists ONE position write per drop and publishes,
 * so the players' Table shows the same board a beat later. Tokens without
 * a position sit on a bench row along the bottom until the DM places them.
 * Deliberately no grid, no fog, no measurement - tokens on a picture is
 * the couch sweet spot; a VTT is out of scope.
 */
export function boardPanel(camp = campaign) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Board'));
  const host = el('div', {});
  panel.append(host);
  db.get('maps', camp.mapId).then((rec) => {
    if (!rec) {
      host.append(el('p', { class: 'muted fine' },
        'The campaign has no map yet. Campaign has a place for one, under Maps.'));
      return;
    }
    const tokens = fight.combatants.map((c, i) => ({
      id: c.id,
      label: c.name,
      x: standsOn(c, rec.id) ? c.x : 0.06 + (i % 10) * 0.09,
      y: standsOn(c, rec.id) ? c.y : 0.94,
      side: c.side,
      colour: c.kind === 'pc' ? session.colourOf(c.characterId) : null,
    }));
    mapView(host, {
      record: rec,
      viewKey: `stage:${camp.mapId}`,
      campaign: camp,
      editable: false,
      tokens,
      tokensEditable: true,
      onTokenMoved: (id, x, y) => {
        setTokenPosition(id, x, y, rec.id);
        publish();
      },
    });
  }).catch(() => {
    host.append(el('p', { class: 'muted fine' },
      'The map could not be loaded.'));
  });
  panel.append(el('p', { class: 'muted fine' },
    'Drag the circles. Fighters not on this map yet wait in the row at the '
    + 'bottom. Players see the ones you have placed, and the foes among them only once you roll initiative.'));
  return panel;
}

/**
 * One tap per mood. The six synth beds shipped for a year with a single
 * call site buried in Settings; the moment of play is HERE. DM speakers
 * only - the room hears the rain, the phones stay silent.
 */
function ambiencePanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Ambience'));
  const row = el('div', { class: 'btnrow' });
  // The DM's speaker first: effects for this machine, beds after it.
  row.append(soundButton());
  const before = Object.keys(bedsHere()).length;
  sfx.pack().then(() => { if (panel.isConnected && Object.keys(bedsHere()).length !== before) draw(); });
  const current = nowPlaying();
  const play = (id) => {
    const failed = ({ ok, reason }) => { if (!ok) { toast(reason, 'bad'); draw(); } };
    const said = playBed(id);
    if (said.ready) said.ready.then(failed); else failed(said);
    draw();
  };
  for (const [id, bed] of Object.entries(bedsHere())) {
    row.append(el('button', {
      class: `act small${current === id ? '' : ' ghost'}`,
      'aria-pressed': String(current === id),
      onClick: () => {
        if (nowPlaying() === id) { stopBed(); draw(); } else play(id);
      },
    }, bed.label));
  }
  row.append(el('button', {
    class: 'act small dark', onClick: () => { stopBed(); draw(); },
  }, 'Quiet'));
  panel.append(row);

  // Today's sky, as one offer. Never auto-played: the Deck computes the
  // weather, this names the bed that fits it, and the DM taps or does not.
  if (campaign) {
    const sky = weatherFor(ctx.tables, {
      seed: campaign.seed, day: campaign.day, region: currentRegion(campaign),
    });
    const fit = bedForSky(sky);
    if (fit && nowPlaying() !== fit) {
      panel.append(el('div', { class: 'btnrow' },
        el('button', {
          class: 'act small ghost',
          title: sky?.summary || 'The bed that fits today in the campaign',
          onClick: () => play(fit),
        }, `${bedsHere()[fit].label} for today's sky`)));
    }
  }
  panel.append(soundboard(() => { if (elsewhere) elsewhere(); else if (box?.isConnected) keeping(box, draw); }));
  panel.append(el('p', { class: 'muted fine' },
    'Plays on this machine\'s speakers only.'));
  return panel;
}

/* ------------------------------------------------------------------ */
/* Voice - the DM speaks as an NPC or a monster, and saves it to them   */
/* ------------------------------------------------------------------ */

/** A saved-timbre ref back to a name the DM will recognise, real case
 *  and all - a combatant in the fight names it best, since the ref itself
 *  is lowercased for stable matching. */
function labelForRef(ref) {
  if (!ref) return ref;
  const inFight = (fight.combatants || []).find((c) => speak.refFor(c) === ref);
  if (inFight?.name) return inFight.name;
  if (ref.startsWith('monster:')) {
    const id = ref.slice(8);
    return (ctx.monsters || []).find((m) => m.id === id)?.name || id;
  }
  if (ref.startsWith('npc:')) {
    const id = ref.slice(4);
    return npcs.find((n) => n.id === id)?.name || id;
  }
  if (ref.startsWith('custom:')) return ref.slice(7);
  return ref;
}

/** The combatants in the current fight that CAN carry a voice, de-duped. */
function voiceableCombatants() {
  const seen = new Set();
  const out = [];
  for (const c of fight.combatants || []) {
    const ref = speak.refFor(c);
    if (!ref || seen.has(ref)) continue;
    seen.add(ref);
    out.push({ ref, name: c.name });
  }
  return out;
}

function voicePanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Voice'));
  const st = speak.status();

  // The gesture. One label, always - a lookup by text must stay stable -
  // and the state rides aria-pressed and a class. Release listeners live on
  // the document, because a player's roll redraws this whole rail and the
  // button can be swapped out from under the DM's finger mid-press.
  const status = el('p', { class: 'muted fine' });
  const paintStatus = () => {
    const s = speak.status();
    status.textContent = s.reason
      || (s.latched ? 'Latched - tap to release'
        : s.speaking ? 'Speaking' : 'Press and hold to speak; double-tap to latch.');
  };
  const hold = el('button', {
    class: 'act speak-hold', type: 'button',
    'aria-label': 'Hold to speak', 'aria-pressed': String(st.speaking),
  }, 'Hold to speak');
  const onUp = async () => {
    document.removeEventListener('pointerup', onUp);
    document.removeEventListener('pointercancel', onUp);
    speak.release();
    hold.setAttribute('aria-pressed', String(speak.status().speaking));
    hold.classList.toggle('latched', speak.status().latched);
    paintStatus();
  };
  hold.addEventListener('pointerdown', async (e) => {
    e.preventDefault();
    document.addEventListener('pointerup', onUp);
    document.addEventListener('pointercancel', onUp);
    await speak.press();
    hold.setAttribute('aria-pressed', String(speak.status().speaking));
    hold.classList.toggle('latched', speak.status().latched);
    paintStatus();
  });
  if (st.latched) hold.classList.add('latched');
  panel.append(hold);
  paintStatus();
  panel.append(status);

  // Speak as: follow the turn, then the presets, then every saved voice -
  // from the campaign AND this machine's fallback, so a voice saved with no
  // campaign open still appears.
  const saved = speak.savedTimbres(campaign);
  const speakAs = el('select', { 'aria-label': 'Speak as' });
  speakAs.append(el('option', { value: 'follow' }, 'Follow the turn'));
  for (const [id, p] of Object.entries(speak.PRESETS)) {
    speakAs.append(el('option', { value: `preset:${id}` }, p.label));
  }
  for (const ref of Object.keys(saved)) {
    speakAs.append(el('option', { value: `ref:${ref}` }, `${labelForRef(ref)} (saved)`));
  }
  speakAs.value = st.choice && (st.choice === 'follow'
    || [...speakAs.options].some((o) => o.value === st.choice)) ? st.choice : 'follow';

  const settingsFor = (choiceKey) => {
    if (choiceKey === 'follow') {
      const active = (fight.combatants || [])[fight.turn || 0];
      const ref = speak.refFor(active);
      return speak.timbreFor(ref, campaign) || speak.PRESETS.plain.settings;
    }
    if (choiceKey.startsWith('preset:')) {
      return speak.PRESETS[choiceKey.slice(7)]?.settings || speak.PRESETS.plain.settings;
    }
    if (choiceKey.startsWith('ref:')) {
      return speak.timbreFor(choiceKey.slice(4), campaign) || speak.PRESETS.plain.settings;
    }
    return speak.PRESETS.plain.settings;
  };

  const pitch = el('input', {
    type: 'range', min: '-12', max: '12', step: '1',
    'aria-label': 'Pitch',
  });
  const cur = speak.normalize(st.settings);
  pitch.value = String(cur.pitch);
  pitch.title = `${cur.pitch} semitones`;

  speakAs.addEventListener('change', () => {
    const s = speak.normalize(settingsFor(speakAs.value));
    speak.choose(speakAs.value, s);
    pitch.value = String(s.pitch);
    pitch.title = `${s.pitch} semitones`;
  });
  pitch.addEventListener('input', () => {
    const s = speak.normalize({ ...speak.status().settings, pitch: Number(pitch.value) });
    speak.choose(speak.status().choice, s);
    pitch.title = `${s.pitch} semitones`;
  });
  panel.append(el('label', { class: 'field' }, 'Speak as'));
  panel.append(speakAs);
  panel.append(el('label', { class: 'field' }, 'Pitch'));
  panel.append(pitch);

  // Save to: the fight's monsters and customs, then the campaign's NPCs.
  const targets = voiceableCombatants();
  for (const n of npcs) targets.push({ ref: `npc:${n.id}`, name: n.name });
  if (targets.length) {
    const saveTo = el('select', { 'aria-label': 'Save to' });
    saveTo.append(el('option', { value: '' }, 'Save this voice to...'));
    const seen = new Set();
    for (const t of targets) {
      if (seen.has(t.ref)) continue;
      seen.add(t.ref);
      saveTo.append(el('option', { value: t.ref }, t.name));
    }
    if (st.choice?.startsWith('ref:')) {
      saveTo.append(el('option', { value: `forget:${st.choice.slice(4)}` }, 'Forget this voice'));
    }
    saveTo.addEventListener('change', () => {
      const v = saveTo.value;
      if (!v) return;
      if (v.startsWith('forget:')) {
        const r = speak.forgetTimbre(v.slice(7), campaign);
        if (r.campaign && onCampaign) onCampaign((c) => speak.forgetTimbre(v.slice(7), c).campaign);
        else { toast('Voice forgotten', 'ok'); draw(); }
        return;
      }
      const { settings } = speak.status();
      const r = speak.saveTimbre(v, settings, campaign);
      toast(`${labelForRef(v)} speaks like this now`, 'ok');
      if (r.campaign && onCampaign) onCampaign((c) => speak.saveTimbre(v, settings, c).campaign);
      else draw();
    });
    panel.append(el('label', { class: 'field' }, 'Save to'));
    panel.append(saveTo);
  }

  if (st.mic === 'open') {
    panel.append(el('div', { class: 'btnrow' },
      el('button', {
        class: 'act ghost small',
        onClick: () => { speak.releaseMic(); draw(); },
      }, 'Release the mic')));
  }

  panel.append(el('p', { class: 'muted fine' },
    'Plays on this machine\'s speakers only - wear headphones or use an '
    + 'external speaker, or the microphone hears itself. Nothing you say '
    + 'leaves this machine.'));
  return panel;
}

/* ------------------------------------------------------------------ */

/** Total level from the raw record - the strip has no derive() context. */
const totalLevel = (ch) => Math.max(1, (ch?.classes || [])
  .reduce((n, c) => n + (Number(c.level) || 0), 0));

/**
 * The players' charts are set out on the Deck. From here it is one press, and
 * how many they can see is said without it.
 */
function rulesButton() {
  return el('button', { class: 'act ghost small stage-charts stage-rules', type: 'button', onClick: () => go('dm-mechanics') }, 'Mechanics');
}

function chartsButton() {
  if (!campaign) return null;
  const n = boardOf(campaign, { seat: 'player' }).length;
  return el('button', {
    class: 'act ghost small stage-charts',
    onClick: () => { openBoard(); ctx.goToLens('deck'); },
  }, 'Charts for the players', el('span', { class: 'chip' }, n ? `${n} shown` : 'none shown'));
}

/** A list of players: choosing one makes the hero theirs. */
function giveTo(ch, players, label, first) {
  const sel = el('select', { 'aria-label': label });
  sel.append(el('option', { value: '' }, first));
  for (const p of players) sel.append(el('option', { value: p.id }, p.name));
  sel.addEventListener('change', async () => {
    const to = players.find((p) => p.id === sel.value);
    if (!to) return;
    const out = await session.claim(ch.id, to.id).catch(() => null);
    if (out?.ok) toast(`${ch.name || 'Unnamed'} now belongs to ${to.name}`, 'ok');
    else toast(out?.error || 'Not changed: the server did not answer', 'bad');
    ctx.redraw();
  });
  return sel;
}

function tableStrip() {
  if (!session.isOpen()) {
    // Solo: one quiet line, not a panel shouting about something that does
    // not exist. The fight below is the point of this screen - unless there
    // is no campaign at all, in which case the most important thing a DM
    // can do is start one, and Stage is where they land first.
    const strip = el('div', { class: 'strip' });
    if (!campaign) {
      strip.append(el('span', { class: 'grow' },
        'No campaign yet. Start one from a book on your shelf.'));
      strip.append(el('button', {
        class: 'act small', onClick: () => ctx.goToLens('deck'),
      }, 'Go to Campaign'));
      return strip;
    }
    strip.append(el('span', { class: 'grow' },
      'Prepping solo. When the players arrive, host from the Lobby.'));
    strip.append(el('button', {
      class: 'act ghost small', onClick: () => go('lobby'),
    }, 'Go to the Lobby'));
    return strip;
  }

  const status = session.current() || {};
  const grants = session.grants();
  const characters = getState().characters || [];
  const byId = new Map(characters.map((c) => [c.id, c]));
  const claimed = new Set((status.profiles || [])
    .flatMap((p) => p.characterIds || []));
  const unclaimed = characters.filter((c) => !claimed.has(c.id));
  const players = (status.profiles || []).filter((p) => p.role === 'player');
  const forge = session.forgeOpen();

  // Who is here is worth a line all evening. Granting and assigning happen a
  // few times a campaign, so they are inside it.
  const panel = el('div', { class: 'table-levers', hidden: !leversOpen });
  const line = el('button', {
    class: 'table-line', type: 'button', 'aria-expanded': String(leversOpen), 'data-keep': 'stage:table',
    onClick: () => {
      leversOpen = !leversOpen;
      panel.hidden = !leversOpen;
      line.setAttribute('aria-expanded', String(leversOpen));
    },
  }, el('strong', {}, 'At the table'),
    el('span', { class: 'grow' }, players.map((p) => p.name).join(', ') || 'Nobody has joined yet'));
  if (forge) line.append(el('span', { class: 'chip warn' }, 'Forge open'));
  if (unclaimed.length && players.length) {
    line.append(el('span', { class: 'chip warn' }, `${unclaimed.length} without a player`));
  }

  // Forge line ---------------------------------------------------------
  const forgeRow = el('div', { class: 'desk-row' });
  forgeRow.append(el('span', { class: `chip ${forge ? 'warn' : ''}` },
    forge ? 'Forge: open' : 'Forge: closed'));
  forgeRow.append(el('span', { class: 'muted fine grow' },
    forge ? 'Players can create and rebuild characters. Close it when the '
      + 'campaign starts.'
      : 'Character sheets are sealed. Level-ups go through grants below.'));
  forgeRow.append(el('button', {
    class: 'act ghost small',
    onClick: async () => {
      const out = await session.setForge(!forge);
      if (!out.ok) toast(out.error || 'The forge did not change. Try again.', 'bad');
      ctx.redraw();
    },
  }, forge ? 'Close the forge' : 'Open the forge'));
  panel.append(forgeRow);

  const trades = el('div', { class: 'desk-row' });
  trades.append(el('span', { class: 'chip' }, 'Trades'),
    el('span', { class: 'muted fine grow' }, 'Between heroes, and with the party chest. The log is on Story.'), waySelect(ctx.redraw));
  panel.append(trades);
  const giving = session.givingOpen();
  panel.append(el('div', { class: 'desk-row' },
    el('span', { class: 'chip' }, giving ? 'Giving effects: on' : 'Giving effects: off'),
    el('span', { class: 'muted fine grow' }, giving ? 'Players can lay Bless and the like on each other.'
      : 'Only you lay effects on the heroes. Players still have their own.'),
    el('button', { class: 'act ghost small', onClick: async () => {
      const out = await session.setGiving(!giving);
      if (!out.ok) toast(out.error || 'That did not change. Try again.', 'bad');
      ctx.redraw();
    } }, giving ? 'Turn it off' : 'Turn it on')));

  const words = session.wordsOpen();
  panel.append(el('div', { class: 'desk-row' },
    el('span', { class: 'chip' }, words ? 'Words between players: on' : 'Words between players: off'),
    el('span', { class: 'muted fine grow' }, words ? 'They can write to each other. You see that they did, and to whom, and not what. The text stands in the log file on this computer, and stays there.' : 'They can still write to you, and you to them.'),
    el('button', { class: 'act ghost small', 'data-keep': 'table:words', 'aria-label': words ? 'Turn off words between players' : 'Turn on words between players', onClick: async () => {
      const out = await session.setWords(!words);
      if (!out.ok) toast(out.error || 'That did not change. Try again.', 'bad');
      ctx.redraw();
    } }, words ? 'Turn it off' : 'Turn it on')));

  // One row per profile ------------------------------------------------
  for (const prof of status.profiles || []) {
    const row = el('div', { class: 'desk-row' });
    row.append(el('span', { class: 'chip' }, prof.role === 'dm' ? 'DM' : 'player'));
    row.append(el('strong', {}, prof.name));

    const owned = (prof.characterIds || [])
      .map((id) => byId.get(id)).filter(Boolean);
    if (!owned.length && prof.role !== 'dm') {
      row.append(el('span', { class: 'muted fine' },
        'no character yet'));
    }
    for (const ch of owned) {
      const lvl = totalLevel(ch);
      const cap = grants[ch.id];
      row.append(heroTag(ch, { size: 18 }), el('span', { class: 'mono muted' }, `level ${lvl}`));
      if (cap !== undefined) {
        row.append(el('span', { class: 'chip accent' }, `granted → L${cap}`));
        row.append(el('button', {
          class: 'act ghost small',
          onClick: async () => {
            await session.grant({ characterId: ch.id, revoke: true });
            ctx.redraw();
          },
        }, 'Revoke'));
      } else {
        row.append(el('button', {
          class: 'act ghost small',
          title: 'Let this character advance one level',
          onClick: async () => {
            const out = await session.grant({ characterId: ch.id });
            if (out.granted && Object.keys(out.granted).length) {
              toast(`${ch.name || 'They'} may reach level ${out.granted[ch.id]}`, 'ok');
            }
            ctx.redraw();
          },
        }, `Grant level ${lvl + 1}`));
      }
      const others = players.filter((p) => p.id !== prof.id);
      if (others.length) row.append(giveTo(ch, others, `Give ${ch.name || 'Unnamed'} to`, 'Give to...'));
    }
    if (prof.role === 'player') row.append(freeButton(prof, ctx.redraw));
    panel.append(row);
  }

  // Unclaimed characters: assign them to somebody -----------------------
  if (unclaimed.length && players.length) {
    const row = el('div', { class: 'desk-row' });
    row.append(el('span', { class: 'eyebrow' }, 'Unclaimed'));
    for (const ch of unclaimed) {
      row.append(giveTo(ch, players, `Assign ${ch.name || 'Unnamed'}`, `${ch.name || 'Unnamed'} → ...`));
    }
    panel.append(row);
  }

  // Party-wide grant ----------------------------------------------------
  const anyClaimed = (status.profiles || [])
    .some((p) => p.role === 'player' && (p.characterIds || []).length);
  if (anyClaimed) {
    panel.append(el('div', { class: 'btnrow' },
      el('button', {
        class: 'act small',
        title: "Every player's character may advance one level",
        onClick: async () => {
          const out = await session.grant({ characterId: 'party' });
          const n = Object.keys(out.granted || {}).length;
          toast(n ? `Level-up granted to ${n} character${n === 1 ? '' : 's'}`
            : 'Nothing to grant', n ? 'ok' : 'warn');
          ctx.redraw();
        },
      }, 'Grant the party a level')));
  }
  return el('div', { class: 'table-fold' }, line, panel);
}
