/**
 * Play mode - the live character sheet.
 *
 * Everything clickable rolls, and every roll logs. That is the point: the
 * Chronicle is only rich because the sheet is honest about what happened.
 */

import { getState, setState, esc, el, sign, md, toast, keeping } from '../../core/store.js';
import { log, newFeatures } from '../../core/events.js';
import { carry } from '../shop/stock.js';
import { d20, fmt } from '../../core/dice.js';
import {
  resolveAttack, fireTriggers, applyDamage as engineApplyDamage,
  shortRest as engineShortRest, longRest as engineLongRest,
  useSlot as engineUseSlot, deathSave as engineDeathSave, rollOnTable,
  slotForSpell, pickSlot, pactLeft, useRecovery,
} from '../../core/engine.js';
import {
  ABILITIES, ABILITY_NAMES, SKILLS, fromCopper, CONDITIONS,
} from '../../core/rules2024.js';
import { dataFile } from '../../core/db.js';
import { setChoice } from '../../core/derive.js';
import { saveCharacter, saveWorked, adjustHp as shellAdjustHp, go } from '../../app.js';
import * as session from '../../core/session.js';
import { tabs } from '../../ui/kit.js';
import { cardModel, pushRollCard } from '../../ui/components/rollcard.js';
import { damageKind } from '../../ui/ribbon.js';
import { safeRollPayload } from '../../ui/components/dicerail.js';
import * as live from '../../core/live.js';
import {
  LIVE_KINDS, refreshLive, refreshFeeds, railPanels, isMyTurn, liveRecord,
} from '../../ui/components/liveside.js';

export const title = 'Play';

let container = null;
let unsubscribe = null;
// Which tab is open. Module-level so switching to Combat and back does not
// lose your place; a reload starts at Overview, which is also what the UI
// tests rely on (every frozen string lives there).
let tab = 'overview';

// Armed for the NEXT roll, then spent. Module-level so a redraw mid-fight
// does not disarm what the player just pressed.
let rollMode = null; // null | 'adv' | 'dis'

function syncRollModeBar() {
  const bar = container?.querySelector('#rollmode');
  if (!bar) return;
  for (const b of bar.querySelectorAll('button')) {
    const on = (b.dataset.mode || null) === (rollMode || '') || (!rollMode && !b.dataset.mode);
    b.className = `act small${on ? '' : ' ghost'}`;
    b.setAttribute('aria-pressed', String(on));
  }
}

/** Consume the armed mode - one roll spends it, back to normal. */
function takeRollMode() {
  const armed = rollMode;
  rollMode = null;
  syncRollModeBar();
  return { advantage: armed === 'adv', disadvantage: armed === 'dis' };
}

/**
 * One roll, three audiences: the card for this screen, the journal line for
 * the Chronicle, and a `roll` event for the shared dice rail - allow-listed,
 * because the event stream reaches every seat at the table.
 */
function tellTable(kind, label, r, extra = null, why = null) {
  const card = pushRollCard(cardModel({ label, roll: r, extra, why }));
  const seat = session.colourOf(getState().characterId);
  if (seat) {
    card.dataset.colour = seat;
    // A crit's gold border outranks identity - the moment beats the seat.
    if (!r.isCrit && !r.isFumble) card.style.borderLeftColor = seat;
  }
  log('roll', safeRollPayload({
    kind,
    label,
    faces: r.faces,
    nat: r.nat,
    total: r.total,
    advantage: r.advantage,
    disadvantage: r.disadvantage,
    crit: r.isCrit,
    fumble: r.isFumble,
  }));
}

/**
 * Where a modifier came from, in words.
 *
 * "+7" tells a player nothing they can check. "+7 = +3 DEX +2 prof x2"
 * tells them what to argue with when the DM says a different number, and
 * it costs no taps - which matters on a phone, where a tooltip is not a
 * thing and an extra tap mid-fight is an extra tap mid-fight.
 */
function breakdown(parts) {
  const bits = parts.filter((p) => p && p.n).map((p) => `${sign(p.n)} ${p.what}`);
  return bits.length > 1 ? bits.join(' ') : '';
}

function rollModeBar() {
  const bar = el('div', {
    id: 'rollmode', role: 'group', 'aria-label': 'Roll mode',
    class: 'btnrow', style: 'gap:6px;margin:0 0 10px',
  });
  const mk = (mode, label) => {
    const on = (rollMode || '') === (mode || '');
    return el('button', {
      class: `act small${on ? '' : ' ghost'}`,
      'aria-pressed': String(on),
      dataset: mode ? { mode } : {},
      onClick: () => {
        // Tapping the armed one disarms it.
        rollMode = (rollMode === mode) ? null : mode;
        syncRollModeBar();
      },
    }, label);
  };
  bar.append(mk(null, 'Normal'), mk('adv', 'Advantage'), mk('dis', 'Disadvantage'));
  return bar;
}

let drawn = null;           // the last root render() finished drawing

export async function render(root) {
  container = root;
  // The rail needs the table before it can draw it. Solo play skips the
  // fetch entirely - there is nothing to ask the server about.
  if (session.isOpen() && !session.isDm()) {
    await refreshLive().catch(() => { /* the rail simply stays empty */ });
  }
  draw();
  drawn = root;

  // Redraw when the DM moves the fight on. Drop the previous listener
  // first: this mode is re-rendered on every mode switch, and stacking
  // them paints this screen over whatever replaced it.
  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe(LIVE_KINDS, async (news) => {
    if (container?.dataset.rendered !== 'sheet') {
      unsubscribe?.(); unsubscribe = null; return;
    }
    if (live.onlyEvents(news)) { refreshFeeds(container); return; }
    await refreshLive().catch(() => {});
    // A render still on its way will draw this, and put back what was typed.
    // Drawing first showed the box at its starting 5 for a moment, and a tap
    // in that moment took 5 damage instead of the number typed.
    if (container === drawn) draw();
  });
}

/**
 * The sheet, and beside it the table it is being played at.
 *
 * The character and the fight used to be two screens, so the cause of a
 * thing and its effect were never visible together - you rolled here and
 * walked to Party to find out what it did. The rail fixes that by carrying
 * the live table alongside, the same shape the DM's Stage already uses.
 *
 * The rail is appended AFTER the character, always. The gym reads the first
 * `main input[type=number]` as the damage field and uses "Adjust HP" to
 * know this screen is loaded; putting anything with a number input above
 * the vitals breaks four flows at once. On a phone the fight belongs on top
 * when it is your turn - that is done with CSS `order`, never by moving it
 * up the document.
 */
function draw() { keeping(container, paint); }

function paint() {
  const { character, derived } = getState();
  container.innerHTML = '';
  if (!character || !derived) {
    container.append(el('div', { class: 'empty' },
      'No character selected. Build one first.'));
    container.append(el('div', { class: 'btnrow' },
      el('button', { class: 'act', onClick: () => go('build') }, 'Go to Build')));
    return;
  }

  // The cockpit: the character in the middle, the table beside it. At 980px
  // and below the grid collapses to one column and the rail falls under the
  // sheet, which is the phone case and the common one.
  const cockpit = el('div', { class: 'cockpit' });
  const main = el('div', { class: 'cockpit-main' });
  const rail = el('div', { class: 'cockpit-rail' });
  cockpit.append(main, rail);
  container.append(cockpit);

  // One long page became four short ones. Overview keeps everything a turn
  // needs - vitals, abilities, skills, attacks - so mid-fight play never
  // crosses a tab.
  main.append(tabs({
    items: [
      { id: 'overview', label: 'Overview' },
      { id: 'spells', label: 'Spells' },
      { id: 'features', label: 'Features' },
      { id: 'inventory', label: 'Inventory' },
    ],
    active: tab,
    onSelect: (id) => { tab = id; draw(); },
  }));

  // Armed is armed wherever you are: the act bar and the spells roll from
  // other tabs, and advantage nobody can see is a wrong roll.
  if (tab !== 'overview' && rollMode) main.append(rollModeBar());

  if (tab === 'overview') {
    // A waiting grant is the one piece of DM state a player must not miss.
    const cap = session.isOpen() && !session.isDm()
      ? session.myGrant(character.id) : null;
    if (cap !== null) {
      const banner = el('div', { class: 'panel accent rivets' });
      banner.append(el('span', { class: 'lvl accent' }, 'Level up'));
      banner.append(el('p', { style: 'margin:0 0 8px;font-size:14px' },
        `The DM has granted a level-up - you can reach level ${cap}.`));
      banner.append(el('button', {
        class: 'act', onClick: () => go('build'),
      }, 'To the forge'));
      main.append(banner);
    }
    main.append(rollModeBar());
    main.append(vitalsPanel(derived));
    main.append(...subclassPanels());
    const undecided = choicesPanel(derived);
    if (undecided) main.append(undecided);
    main.append(el('div', { class: 'grid two' },
      abilitiesPanel(derived), skillsPanel(derived)));
    main.append(attacksPanel(derived));
    // After the vitals on purpose: nothing with a number input may come
    // before the damage field. Defences carry none, but the rule is the
    // rule and the next panel added here might.
    const defences = defencesPanel(derived);
    if (defences) main.append(defences);
  } else if (tab === 'spells') {
    if (derived.resources.length || derived.toggles.length) {
      main.append(resourcesPanel(derived));
    }
    if (derived.spellcasting) main.append(spellPanel(derived));
    if (!derived.spellcasting && derived.grantedSpells.length) {
      main.append(grantedPanel(derived));
    } else if (!derived.spellcasting && !derived.resources.length && !derived.toggles.length) {
      main.append(el('div', { class: 'empty' },
        'No spells or limited-use features yet.'));
    }
  } else if (tab === 'features') {
    // What you can DO goes above what you can read. Features was the
    // thinnest tab in the app - prose and nothing else - while the things
    // that prose describes were derived and never rendered.
    const kit = kitPanel(derived);
    if (kit) main.append(kit);
    const ready = readinessPanel(derived);
    if (ready) main.append(ready);
    const made = madeChoicesPanel(derived);
    if (made) main.append(made);
    main.append(featuresPanel(derived));
  } else {
    main.append(inventoryPanel(derived));
  }

  // The rail. Which panels exist is railPanels' business - it omits the
  // table ones when there is no table, so solo play gets the rail for its
  // own roll history rather than nothing. It returns an empty list when it
  // has nothing to say, and an empty rail is a zero-height grid column.
  // The act bar is built HERE because attacks and spells are the sheet's
  // business, and placed by railPanels because where it sits relative to the
  // fight is the rail's. liveside.js must not import this module - it is
  // imported BY it, and a cycle between them is how a rail ends up rendering
  // a half-initialised sheet.
  for (const panel of railPanels(draw, { act: actBar })) rail.append(panel);
  // On a narrow screen the rail paints above the character while the turn
  // is yours - see .cockpit.turn-first. Still after it in the document.
  if (session.isOpen() && !session.isDm() && isMyTurn()) {
    cockpit.classList.add('turn-first');
  }
}

/* ------------------------------------------------------------------ */

/** "Fighter — Champion", resolved to display names where the data has them. */
function classLine(d) {
  const { compendium } = getState();
  return (d.classes || []).map((entry) => {
    const cls = (compendium?.classes || []).find(
      (x) => x.id === String(entry.class).toLowerCase());
    const sub = entry.subclass
      ? (cls?.subclasses || []).find((s) => s.id === entry.subclass)?.name
        || entry.subclass
      : null;
    const base = cls?.name
      || String(entry.class || '').replace(/^./, (m) => m.toUpperCase());
    return sub ? `${base} — ${sub}` : base;
  }).filter(Boolean).join(' / ');
}

function vitalsPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, `Level ${d.level}`));
  panel.append(el('h3', {}, d.name || 'Unnamed'));
  const ch = getState().character || {};
  const line = [classLine(d), ch.pronouns].filter(Boolean).join(' · ');
  if (line) {
    panel.append(el('p', {
      class: 'muted', style: 'margin:-6px 0 10px;font-size:13px',
    }, line));
  }
  if (ch.blurb) {
    panel.append(el('p', {
      class: 'muted', style: 'margin:-4px 0 10px;font-size:13px;font-style:italic',
    }, ch.blurb));
  }

  // At 0 HP the sheet's job changes: the death-save pips ARE the moment.
  if (d.hp.current === 0 && d.hp.max > 0) panel.append(deathPanel(d));

  const stats = el('div', { class: 'grid stats' });
  const add = (k, v, sub, onClick) => {
    const s = el('div', { class: `stat${onClick ? ' clickable' : ''}` }, );
    if (onClick) s.addEventListener('click', onClick);
    s.append(el('div', { class: 'k' }, k));
    s.append(el('div', { class: 'v' }, String(v)));
    if (sub) s.append(el('div', { class: 'sub' }, sub));
    stats.append(s);
  };

  add('AC', d.ac, d.acSource);
  add('HP', `${d.hp.current}${d.hp.temp ? `+${d.hp.temp}` : ''}`, `of ${d.hp.max}`);
  if (!d.hp.derived) {
    // The maximum in force is a table's rolled number, not the rules' -
    // said out loud, since every other figure on this screen is derived.
    const last = stats.lastElementChild;
    last?.append(el('span', { class: 'chip accent', style: 'margin-top:4px' },
      'rolled'));
  }
  add('Initiative', sign(d.initiative), d.initiativeAdvantage ? 'with advantage' : 'click to roll', () => {
    const mode = takeRollMode();
    const r = d20({ mod: d.initiative, ...mode,
      advantage: mode.advantage || d.initiativeAdvantage });
    log('initiative', { total: r.total, nat: r.nat });
    tellTable('initiative', 'Initiative', r);
  });
  add('Speed', `${d.speeds.walk}`, 'feet');
  add('Prof', sign(d.proficiencyBonus));
  add('Passive', d.passivePerception, 'perception');
  panel.append(stats);

  // HP controls
  const hpRow = el('div', { class: 'btnrow', style: 'margin-top:14px;align-items:center' });
  const amount = el('input', {
    type: 'number', value: '5', style: 'width:70px', id: 'hp-amount',
    'data-keep': `${getState().characterId}:amount`,
  });
  // Used is used: the next hit is typed fresh, not repeated by accident.
  const take = () => {
    const n = Math.abs(+amount.value || 0);
    amount.value = '5';
    return n;
  };
  hpRow.append(el('span', { class: 'eyebrow' }, 'Adjust HP'));
  hpRow.append(amount);
  const kind = damageKind(d, `${getState().characterId}:kind`);
  if (kind) hpRow.append(kind);
  hpRow.append(el('button', {
    class: 'act', onClick: () => {
      const type = kind?.value || null;
      if (kind) kind.value = '';
      adjustHp(-take(), type);
    },
  }, 'Damage'));
  hpRow.append(el('button', {
    class: 'act ghost', onClick: () => adjustHp(take()),
  }, 'Heal'));
  hpRow.append(el('button', {
    class: 'act ghost', onClick: () => rest('short'),
  }, 'Short rest'));
  hpRow.append(el('button', {
    class: 'act dark', onClick: () => rest('long'),
  }, 'Long rest'));
  panel.append(hpRow);

  // You have it or you do not: there is never a second one waiting.
  const inspired = Boolean(ch.inspiration);
  panel.append(el('div', { class: 'btnrow', style: 'margin-top:8px;align-items:center' },
    el('span', { class: 'eyebrow' }, 'Heroic Inspiration'),
    inspired ? el('span', { class: 'chip ok' }, 'ready') : null,
    el('button', {
      class: `act small${inspired ? '' : ' ghost'}`, onClick: () => inspire(!inspired),
    }, inspired ? 'Use it' : 'Gain it')));

  // Rolled maximums. hp.override wins inside derive when set; clearing it
  // hands the maximum back to the 2024 fixed-value rule. This row sits
  // BELOW Adjust HP on purpose: the gym (and muscle memory) reach for the
  // first number input on this screen as the damage amount.
  const maxRow = el('div', {
    class: 'btnrow', style: 'margin-top:8px;align-items:center',
  });
  maxRow.append(el('span', { class: 'eyebrow' }, 'Max HP'));
  const maxIn = el('input', {
    type: 'number', min: '1', placeholder: String(d.hp.max),
    'aria-label': 'Max HP override', style: 'width:70px',
    'data-keep': `${getState().characterId}:max`,
  });
  maxRow.append(maxIn);
  maxRow.append(el('button', {
    class: 'act ghost',
    title: 'Your table rolled hit points - use that number as the maximum',
    onClick: async () => {
      const v = Math.max(1, Math.floor(Number(maxIn.value)));
      if (!Number.isFinite(v) || !maxIn.value) {
        return toast('Type the rolled maximum first', 'warn');
      }
      maxIn.value = '';
      await saveCharacter((c) => {
        c.hp = { ...(c.hp || {}), override: v };
        return c;
      });
      toast(`Maximum HP is ${v} now - the rules step aside`, 'ok');
      draw();
      return null;
    },
  }, 'Use rolled maximum'));
  if (!d.hp.derived) {
    maxRow.append(el('button', {
      class: 'act ghost',
      title: 'Drop the override; the fixed-value rule derives the maximum again',
      onClick: async () => {
        await saveCharacter((c) => {
          if (c.hp) delete c.hp.override;
          return c;
        });
        toast('Back to the rules - maximum HP derives again', 'ok');
        draw();
      },
    }, 'Back to the rules'));
  }
  panel.append(maxRow);

  // Cosmetic identity is play, not build: pronouns and a line about them
  // live HERE, deliberately outside the frozen-field list, editable at any
  // table. TEXT inputs on purpose - the number-input order above is what
  // the tests (and muscle memory) reach for.
  const idRow = el('div', {
    class: 'btnrow', style: 'margin-top:8px;align-items:center',
  });
  idRow.append(el('span', { class: 'eyebrow' }, 'Identity'));
  const pron = el('input', {
    type: 'text', value: getState().character?.pronouns || '',
    placeholder: 'pronouns', 'aria-label': 'Pronouns', style: 'width:120px',
    'data-keep': `${getState().characterId}:pronouns`,
  });
  const blurb = el('input', {
    type: 'text', value: getState().character?.blurb || '',
    placeholder: 'a line about them', 'aria-label': 'A line about them',
    'data-keep': `${getState().characterId}:blurb`,
    style: 'flex:1;min-width:150px',
  });
  const saveIdentity = async () => {
    await saveCharacter((c) => {
      c.pronouns = pron.value.trim() || null;
      c.blurb = blurb.value.trim() || null;
      return c;
    });
    draw();
  };
  pron.addEventListener('change', saveIdentity);
  blurb.addEventListener('change', saveIdentity);
  idRow.append(pron, blurb);
  panel.append(idRow);

  // Conditions
  const condRow = el('div', { style: 'margin-top:14px' });
  condRow.append(el('div', { class: 'eyebrow', style: 'margin-bottom:6px' }, 'Conditions'));
  const chips = el('div', { class: 'btnrow' });
  for (const c of CONDITIONS) {
    const on = (d.conditions || []).includes(c);
    chips.append(el('button', {
      class: `chip${on ? ' bad' : ''}`,
      style: 'cursor:pointer;border:0',
      onClick: () => toggleCondition(c),
    }, c));
  }
  condRow.append(chips);
  panel.append(condRow);

  if (d.exhaustion > 0) {
    panel.append(el('p', { class: 'mono', style: 'color:var(--bad-text);margin-top:10px' },
      `Exhaustion ${d.exhaustion} - ${d.d20Penalty} on every d20 test`));
  }
  if (d.concentration) {
    panel.append(el('p', { class: 'mono', style: 'color:var(--accent-2);margin-top:6px' },
      `Concentrating on ${d.concentration}`));
  }
  return panel;
}

// One HP rule for the whole app: the sheet and the hero ribbon call the
// same shell function, so they cannot disagree about what 7 damage does.
async function adjustHp(delta, type = null) {
  await shellAdjustHp(delta, type);
  draw();
}

async function rest(kind) {
  let res;
  const saved = await saveWorked((c, d) => {
    res = (kind === 'long' ? engineLongRest : engineShortRest)(c, d);
    Object.assign(c, res.patch);
    // A Human wakes up inspired.
    if (kind === 'long' && !c.inspiration
        && d.features.some((f) => /gain Heroic Inspiration whenever you finish a Long Rest/i.test(f.text || ''))) {
      c.inspiration = true;
      res.events.push({ type: 'inspiration_gained', payload: {} });
    }
  });
  if (!saved) return;
  for (const ev of res.events) await log(ev.type, ev.payload);
  toast(`${kind === 'long' ? 'Long' : 'Short'} rest taken`, 'ok');
  draw();
}

async function inspire(gain) {
  let moved = false;
  await saveCharacter((c) => {
    moved = Boolean(c.inspiration) !== gain;
    c.inspiration = gain;
    return c;
  });
  if (moved) {
    await log(gain ? 'inspiration_gained' : 'inspiration_spent');
    toast(gain ? 'You have Heroic Inspiration'
      : 'Roll that die again, and keep the new roll', 'ok');
  }
  draw();
}

async function toggleCondition(cond) {
  // As it was on the screen when it was tapped: the DM may mark the same one
  // in the same moment, and two hands marking it must not cancel out.
  const had = (getState().derived?.conditions || []).includes(cond);
  let moved = false;
  await saveCharacter((c) => {
    const set = new Set(c.conditions || []);
    moved = set.has(cond) === had;
    if (had) set.delete(cond); else set.add(cond);
    c.conditions = [...set];
    return c;
  });
  if (moved) await log(had ? 'condition_cleared' : 'condition_gained', { condition: cond });
  draw();
}

/* ------------------------------------------------------------------ */

/**
 * Death saves, on the sheet, at the moment they matter. Three circles a
 * side, filled as they land; the roll goes through the same card path as
 * every other d20, and death_save is a notable event - the Chronicle
 * remembers the night the dice went quiet.
 */
// The pips shown last time, so the one that JUST filled can be marked. A
// redraw for any other reason draws the same pips and animates nothing.
let lastPips = { s: 0, f: 0 };

function deathPanel(d) {
  const ds = d.deathSaves || { successes: 0, failures: 0 };
  const wrap = el('div', { class: 'death-panel', role: 'group',
    'aria-label': 'Death saves' });
  wrap.append(el('div', { class: 'eyebrow' }, 'Death saves'));

  const pips = el('div', { class: 'death-pips' });
  const row = (label, n, cls, before) => {
    const r = el('div', { class: 'death-row' });
    r.append(el('span', { class: 'death-k' }, label));
    for (let i = 0; i < 3; i += 1) {
      const fresh = i < n && i >= before;
      r.append(el('span', {
        class: `pip ${cls}${i < n ? ' filled' : ''}${fresh ? ' just' : ''}`,
        'aria-hidden': 'true',
      }));
    }
    return r;
  };
  pips.append(row('Successes', ds.successes, 'ok', lastPips.s));
  pips.append(row('Failures', ds.failures, 'bad', lastPips.f));
  lastPips = { s: ds.successes, f: ds.failures };
  wrap.append(pips);

  if (ds.failures >= 3) {
    wrap.append(el('p', { class: 'death-word bad' }, 'Fallen.'));
  } else if (ds.successes >= 3) {
    wrap.append(el('p', { class: 'death-word' },
      'Stable - unconscious, but the dice are done with you.'));
  } else {
    wrap.append(el('button', {
      class: 'act', onClick: () => rollDeathSave(),
    }, 'Death save'));
  }
  return wrap;
}

async function rollDeathSave() {
  const res = engineDeathSave();
  tellTable('save', 'Death save', res.roll);
  let counted = false;
  await saveCharacter((c) => {
    // Somebody healed them while the die was rolling. There is nothing left
    // to save from, and a natural 20 must not put them back on 1.
    counted = !(Number(c.hp?.current ?? 1) > 0);
    if (!counted) return c;
    const ds = { ...(c.deathSaves || { successes: 0, failures: 0 }) };
    if (res.outcome === 'revive') {
      // A natural 20: back up on 1 HP, slate wiped.
      c.hp = { ...(c.hp || {}), current: 1 };
      c.deathSaves = { successes: 0, failures: 0 };
      return c;
    }
    ds.successes = Math.min(3, ds.successes + res.successes);
    ds.failures = Math.min(3, ds.failures + res.failures);
    c.deathSaves = ds;
    return c;
  });
  if (counted) for (const ev of res.events) await log(ev.type, ev.payload);
  else toast('Already back up: that death save does not count', 'ok');
  draw();
}

function abilitiesPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Abilities'));
  const grid = el('div', { class: 'grid stats' });
  for (const ab of ABILITIES) {
    const save = d.saves[ab];
    const cell = el('div', { class: 'stat clickable' });
    cell.addEventListener('click', () => {
      // d20Penalty is folded into saves, skills, attacks and initiative by
      // derive(), and NOT into `mods` - so a raw ability check was the one
      // roll exhaustion never touched. Added here rather than in derive
      // because `mods` is the plain ability modifier that everything else
      // is built from, and moving the penalty into it would count it twice.
      const r = d20({
        mod: d.mods[ab] + (d.d20Penalty || 0), ...takeRollMode(),
      });
      log('journal', { text: `${ABILITY_NAMES[ab]} check: ${fmt(r)}` });
      tellTable('check', `${ABILITY_NAMES[ab]} check`, r, null, breakdown([
        { n: d.mods[ab], what: ab.toUpperCase() },
        { n: d.d20Penalty, what: 'exhausted' },
      ]));
    });
    cell.append(el('div', { class: 'k' }, ab.toUpperCase()));
    cell.append(el('div', { class: 'v' }, String(d.abilities[ab])));
    cell.append(el('div', { class: 'sub' }, `${sign(d.mods[ab])} / save ${sign(save.mod)}`));
    // What the save is made of, when it is made of more than one thing.
    const why = breakdown([
      { n: d.mods[ab], what: ab.toUpperCase() },
      { n: save.proficient ? d.proficiencyBonus : 0, what: 'prof' },
      { n: save.bonus, what: 'aura' },
      { n: d.d20Penalty, what: 'exhausted' },
    ]);
    if (why) cell.append(el('div', { class: 'sub muted' }, `save ${why}`));
    grid.append(cell);
  }
  panel.append(grid);

  // Saving throws get their own taps - "roll a WIS save" is said at every
  // table more often than any check, and it had no button.
  panel.append(el('div', { class: 'eyebrow', style: 'margin-top:12px' },
    'Saving throws'));
  const saves = el('div', {
    style: 'display:flex;flex-wrap:wrap;gap:6px;margin-top:6px',
  });
  for (const ab of ABILITIES) {
    saves.append(el('button', {
      class: `act small${d.saves[ab].proficient ? '' : ' ghost'}`,
      'aria-label': `${ABILITY_NAMES[ab]} saving throw`,
      onClick: () => {
        const r = d20({ mod: d.saves[ab].mod, ...takeRollMode() });
        log('journal', { text: `${ABILITY_NAMES[ab]} save: ${fmt(r)}` });
        tellTable('save', `${ab.toUpperCase()} save`, r, null, breakdown([
          { n: d.mods[ab], what: ab.toUpperCase() },
          { n: d.saves[ab].proficient ? d.proficiencyBonus : 0, what: 'prof' },
          { n: d.saves[ab].bonus, what: 'aura' },
          { n: d.d20Penalty, what: 'exhausted' },
        ]));
      },
    }, `${ab.toUpperCase()} ${sign(d.saves[ab].mod)}`));
  }
  panel.append(saves);

  if (Object.keys(d.substitutions).length) {
    panel.append(el('p', { class: 'mono', style: 'margin-top:10px;color:var(--accent-2)' },
      Object.entries(d.substitutions)
        .map(([scope, s]) => `${s.with.toUpperCase()} replaces ${s.replace.toUpperCase()} for ${scope}`)
        .join(' · ')));
  }
  return panel;
}

function skillsPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Skills'));
  const list = el('div', { style: 'max-height:340px;overflow-y:auto' });
  for (const [skill, info] of Object.entries(d.skills)) {
    // The sum, spelled out. An opaque +9 becomes something a player can
    // check against the DM's number without asking anyone. Computed before
    // the row because the roll card wants the same sentence the row shows -
    // one source, so the card can never disagree with the sheet.
    const why = breakdown([
      { n: d.mods[info.ability], what: (info.ability || '').toUpperCase() },
      { n: info.expertise ? d.proficiencyBonus * 2
        : info.proficient ? d.proficiencyBonus : 0,
      what: info.expertise ? 'expertise' : 'prof' },
      { n: info.half, what: 'half prof' },
      { n: info.bonus, what: 'order' },
      { n: d.d20Penalty, what: 'exhausted' },
    ]);
    const row = el('div', {
      style: 'display:flex;gap:8px;align-items:center;padding:3px 4px;cursor:pointer',
      onClick: () => {
        const r = d20({ mod: info.mod, ...takeRollMode() });
        log('journal', { text: `${cap(skill)}: ${fmt(r)}` });
        tellTable('skill', cap(skill), r, null, why);
      },
    });
    row.append(el('span', {
      class: `chip${info.expertise ? ' expert' : info.proficient ? ' prof' : ''}`,
    }, info.expertise ? 'E' : info.proficient ? 'P' : '-'));
    const name = el('span', { style: 'flex:1;font-size:14px' });
    name.append(el('span', {}, cap(skill)));
    if (why) {
      name.append(el('span', {
        class: 'muted', style: 'font-size:11px;margin-left:8px',
      }, why));
    }
    row.append(name);
    row.append(el('span', { class: 'mono' }, sign(info.mod)));
    list.append(row);
  }
  panel.append(list);
  return panel;
}

/* ------------------------------------------------------------------ */

/**
 * What this character shrugs off.
 *
 * derive() has computed resistances, immunities and condition immunities
 * since the beginning, and not one of them has ever been rendered on this
 * sheet - a player literally could not find out what their own character
 * resists. Which is a strange thing to discover right after teaching the
 * DM's fight to honour exactly these fields.
 *
 * Hit dice ride along because they are the other number a player hunts for
 * between fights and the sheet has never shown them either.
 */
function defencesPanel(d) {
  const res = d.resistances || [];
  const imm = d.immunities || [];
  const cimm = d.conditionImmunities || [];
  const dice = d.hitDice || {};
  const hasDice = Number.isFinite(dice.remaining) || dice.die;
  if (!res.length && !imm.length && !cimm.length && !hasDice) return null;

  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Defences'));

  const line = (label, list, kind) => {
    if (!list.length) return;
    panel.append(el('div', { class: 'eyebrow', style: 'margin:8px 0 4px' }, label));
    const row = el('div', { class: 'btnrow' });
    for (const t of list) row.append(el('span', { class: `chip ${kind}` }, t));
    panel.append(row);
  };
  line('Resistant to', res, 'ok');
  line('Immune to', imm, 'accent');
  line('Cannot be', cimm, 'warn');

  if (hasDice) {
    const spent = Number.isFinite(dice.remaining) && Number.isFinite(dice.max)
      ? `${dice.remaining} of ${dice.max}` : String(dice.remaining ?? '—');
    panel.append(el('p', { class: 'muted', style: 'font-size:13px;margin:10px 0 0' },
      `Hit dice ${dice.die || ''} — ${spent} left`.replace(/\s+/g, ' ')));
  }
  return panel;
}

/**
 * What you can do when it is not your turn, and when the dice tilt.
 *
 * Reactions and advantage rules are derived and were shown nowhere. At a
 * table the whole question between your turns is "can I do anything about
 * that", and the answer was buried in feature prose.
 */
function readinessPanel(d) {
  const reactions = d.reactions || [];
  const advantages = d.advantages || [];
  if (!reactions.length && !advantages.length) return null;

  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Readiness'));
  if (reactions.length) {
    panel.append(el('h3', {}, 'Reactions'));
    for (const r of reactions) {
      const row = el('div', { style: 'padding:4px 0;font-size:14px' });
      row.append(el('span', { class: 'chip warn' }, 'reaction'));
      row.append(el('span', { style: 'margin-left:8px' },
        `${r.name || r.trigger || 'Reaction'}${r.from ? ` · ${r.from}` : ''}`));
      if (r.text) {
        row.append(el('div', { class: 'muted', style: 'font-size:13px' }, r.text));
      }
      panel.append(row);
    }
  }
  if (advantages.length) {
    panel.append(el('div', { class: 'eyebrow', style: 'margin:10px 0 4px' },
      'You roll with advantage on'));
    for (const a of advantages) {
      panel.append(el('div', { style: 'font-size:14px;padding:2px 0' },
        `${a.on || a.scope || a.name || 'a roll'}${a.from ? ` · ${a.from}` : ''}`));
    }
  }
  return panel;
}

/**
 * Feature actions, stances and homebrew tables - at the table, not just
 * alone.
 *
 * These have always existed in the solo Combat tracker's quickPanel, and
 * Combat is soloOnly, so sitting down with friends SILENTLY took them away:
 * a homebrew subclass's whole point stopped being reachable the moment a
 * table opened. Same handlers, moved to the screen a player actually has.
 */
function kitPanel(d) {
  const actions = d.actions || [];
  const tables = d.rollTables || [];
  if (!actions.length && !tables.length) return null;

  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Your kit'));

  if (actions.length) {
    panel.append(el('div', { class: 'eyebrow', style: 'margin:0 0 6px' },
      'Feature actions'));
    const row = el('div', { class: 'btnrow' });
    for (const a of actions) {
      const cost = a.cost ? ` (${a.cost.amount} ${a.cost.resource})` : '';
      row.append(el('button', {
        class: 'act ghost small', title: a.text || '',
        onClick: () => useFeatureAction(a, d),
      }, `${a.name}${cost}`));
    }
    panel.append(row);
  }

  if (tables.length) {
    panel.append(el('div', { class: 'eyebrow', style: 'margin:12px 0 6px' },
      'Homebrew tables'));
    const row = el('div', { class: 'btnrow' });
    for (const t of tables) {
      row.append(el('button', {
        class: 'act ghost small', onClick: () => rollHomebrewTable(t),
      }, `Roll ${t.name} (${t.die})`));
    }
    panel.append(row);
  }
  return panel;
}

async function rollHomebrewTable(table) {
  const res = rollOnTable(table);
  for (const ev of res.events) await log(ev.type, ev.payload);
  toast(`${table.name} (${res.n}): ${res.entry?.text}`, 'ok');
}

async function useFeatureAction(a, d) {
  if (a.cost?.resource) {
    const pool = d.resources.find((r) => r.name === a.cost.resource);
    if (pool && pool.current < a.cost.amount) {
      return toast(`Not enough ${a.cost.resource}`, 'bad');
    }
    if (pool) {
      await saveCharacter((c) => {
        const state = { ...(c.resourceState || {}) };
        state[pool.name] = (state[pool.name] ?? pool.max) - a.cost.amount;
        c.resourceState = state;
        return c;
      });
      await log('resource_spent',
        { resource: a.cost.resource, amount: a.cost.amount });
    }
  }
  await log('homebrew_trigger', { feature: a.name, result: 'used' });
  toast(`${a.name} used`);
  draw();
  return null;
}

function attacksPanel(d) {
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Attacks'));
  panel.append(el('h3', {}, 'Attacks & strikes'));

  // derive() has always worked these three out and the sheet has never
  // shown any of them, so a Champion could not see their own crit range
  // and a Rogue could not see that Sneak Attack exists.
  const facts = [];
  if (d.attacksPerAction > 1) facts.push(`${d.attacksPerAction} attacks per action`);
  for (const a of d.attacks) {
    if (a.perAction > d.attacksPerAction) facts.push(`${a.perAction} attacks per action with your ${a.name}`);
  }
  if (d.critRange < 20) facts.push(`crits on ${d.critRange}-20`);
  for (const r of d.damageRiders || []) {
    facts.push(`${r.dice || ''} ${r.source || 'rider'}`.trim());
  }
  if (facts.length) {
    panel.append(el('p', { class: 'muted', style: 'font-size:13px;margin:0 0 10px' },
      facts.join(' · ')));
  }

  const wrap = el('div', { class: 'scroll-x' });
  const table = el('table');
  table.innerHTML = '<tr><th>Attack</th><th>Bonus</th><th>Damage</th>'
    + '<th>Mastery</th><th>Source</th><th></th></tr>';
  for (const atk of d.attacks) {
    const tr = el('tr');
    tr.append(el('td', {}, atk.name + (atk.magical ? ' ✦' : '')));
    tr.append(el('td', { class: 'mono' }, sign(atk.attackBonus)));
    tr.append(el('td', { class: 'mono' },
      `${atk.damage}${atk.damageBonus ? sign(atk.damageBonus) : ''} `
      + `${atk.damageTypes.join('/')}`));
    // The weapon has the property; whether THEY can use it is a choice.
    tr.append(el('td', { class: `mono${atk.mastery && atk.masteryReady ? '' : ' muted'}` },
      atk.mastery ? `${atk.mastery}${atk.masteryReady ? '' : ' (not practised)'}` : '-'));
    tr.append(el('td', { class: 'muted', style: 'font-size:13px' }, atk.source));
    const cell = el('td');
    cell.append(el('button', {
      class: 'act small', onClick: () => rollAttack(atk, d),
    }, 'Roll'));
    tr.append(cell);
    table.append(tr);
  }
  wrap.append(table);
  panel.append(wrap);
  return panel;
}

/**
 * Your turn, and the things you can spend it on.
 *
 * The fight is beside you now, but until this bar the rail was read-only:
 * you could watch the initiative order and then had to scroll back up into
 * the sheet to actually do anything. On a phone that is the whole screen
 * twice, mid-turn, with four people waiting.
 *
 * Everything here is a shortcut to a control that already exists - the same
 * rollAttack and castSpell the sheet calls - so there is one implementation
 * of an attack and one of a cast, and this cannot drift from them.
 *
 * End turn does NOT advance the initiative order. The server refuses a
 * player's write to the shared encounter and this stage does not touch that;
 * it logs an event instead, which is the honest shape of what a player does
 * at a real table: they say they are done, and the DM moves the fight on.
 */
function actBar() {
  const { derived: d, character } = getState();
  if (!d) return null;

  const box = el('div', { class: 'panel accent rivets' });
  box.append(el('span', { class: 'lvl accent' }, 'Your turn'));

  const row = (label) => {
    const wrap = el('div', { class: 'btnrow', style: 'gap:6px;margin-top:6px' });
    box.append(el('div', { class: 'eyebrow', style: 'margin-top:8px' }, label));
    box.append(wrap);
    return wrap;
  };

  // Attacks, with the bonus on the button - the number you are about to
  // roll should be readable before you commit to rolling it.
  const atks = (d.attacks || []).slice(0, 6);
  if (atks.length) {
    const wrap = row(d.attacksPerAction > 1
      ? `Attacks (${d.attacksPerAction} per action)` : 'Attacks');
    for (const atk of atks) {
      wrap.append(el('button', {
        class: 'act small', onClick: () => rollAttack(atk, d),
      }, `${atk.name} ${sign(atk.attackBonus)}`
        + `${atk.perAction > d.attacksPerAction ? `, ${atk.perAction} per action` : ''}`));
    }
  }

  // Spells you could actually cast right now. Cantrips are always here;
  // a levelled spell only appears while a slot IT COULD USE remains - the
  // same upcast rule castSpell applies, asked per spell rather than as a
  // blanket "any slot free". Offering Fireball with only a level 1 slot
  // left would be a button whose whole job is to answer "no".
  const sc = d.spellcasting;
  if (sc) {
    const byId = new Map((getState().compendium?.spells || []).map((s) => [s.id, s]));
    const always = new Set(sc.alwaysPrepared.map((s) => s.name));
    const castable = [...new Set([...[...sc.known, ...sc.prepared].map((id) => byId.get(id)),
      ...[...byId.values()].filter((s) => always.has(s.name))])].filter(Boolean)
      .filter((s) => s.level === 0 || freeCast(d, s.name) || slotForSpell(sc, s.level) !== null)
      .slice(0, 8);
    if (castable.length) {
      const wrap = row('Spells');
      for (const s of castable) {
        wrap.append(el('button', {
          class: 'act ghost small',
          title: s.concentration ? 'Concentration' : null,
          // The free casting first: it is there to save a slot.
          onClick: () => castSpell(s, (s.level && freeCast(d, s.name)) || {}),
        }, s.level === 0 ? s.name : `${s.name} L${s.level}`));
      }
    }
  }

  box.append(el('div', { class: 'rule' }));
  box.append(el('button', {
    class: 'act', style: 'width:100%',
    onClick: async () => {
      const rec = liveRecord();
      await log('turn_done', {
        who: character?.name || d.name || 'A player',
        round: rec?.round || null,
      });
      toast('The table has been told', 'ok');
    },
  }, 'End turn'));
  box.append(el('p', { class: 'muted', style: 'font-size:11px;margin:6px 0 0' },
    'Tells the DM you are done. They move the fight on.'));
  return box;
}

/**
 * Both play surfaces resolve attacks through core/engine.js. They used to have
 * private copies that had drifted apart - this one picked roll-table entries
 * with Math.random() over the entry count instead of rolling the die.
 */
async function rollAttack(atk, d) {
  // critRange has been an option of resolveAttack from the beginning and
  // this call never passed it, so it defaulted to 20 and a Champion's
  // Improved Critical did nothing on the one screen a player rolls from.
  // derive() has known the number all along.
  const res = resolveAttack(atk, {
    attackerName: d.name, critRange: d.critRange || 20, ...takeRollMode(),
  });
  for (const ev of res.events) await log(ev.type, ev.payload);
  // The damage itemisation only earns its space when something other than
  // the weapon contributed - otherwise "9 damage" and "9 slashing" are the
  // same sentence twice.
  const parts = res.damageParts || [];
  const why = [
    attackWhy(atk, d),
    parts.length > 1
      ? parts.map((p) => `${p.amount} ${p.type} (${p.source})`).join(' + ')
      : '',
  ].filter(Boolean).join(' · ');
  tellTable('attack', `${atk.name} to hit`, res.roll, `${res.total} damage`, why);
  if (res.fumble) await fireNatTriggers(d, res.roll.nat);
}

/**
 * What an attack bonus is made of - when we can prove it.
 *
 * derive() computes `attackBonus` through modFor(), which honours
 * substitutions ("WIS replaces STR for attacks"). Rebuilding the sum from
 * `mods[ability]` would then produce a confident sentence that disagrees
 * with the number beside it, so the reconstruction is CHECKED against the
 * real bonus and dropped when it does not add up. A missing breakdown is a
 * gap; a wrong one is a thing a player argues with the DM about.
 */
function attackWhy(atk, d) {
  const parts = [
    { n: d.mods[atk.ability], what: (atk.ability || '').toUpperCase() },
    { n: d.proficiencyBonus, what: 'prof' },
    { n: atk.extraToHit, what: 'bonus' },
    { n: d.d20Penalty, what: 'exhausted' },
  ];
  const sum = parts.reduce((n, p) => n + (p.n || 0), 0);
  return sum === atk.attackBonus ? breakdown(parts) : '';
}

/**
 * Homebrew nat-roll triggers. This is the hook that makes an ingested feature
 * like Fumble Into Fortune actually fire during play rather than sit in prose.
 */
export async function fireNatTriggers(d, nat) {
  const { fired, events } = fireTriggers(d, nat);
  for (const ev of events) await log(ev.type, ev.payload);
  for (const f of fired) {
    if (f.unmapped) { toast(`${f.trigger.from} triggered (no table mapped)`, 'warn'); continue; }
    toast(`${f.table.name} (${f.n}): ${f.entry?.text}`, 'ok');
  }
}

/* ------------------------------------------------------------------ */

/** Spells a lineage gives somebody whose class casts none. */
function grantedPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Spells'));
  panel.append(el('div', { class: 'btnrow' }, ...d.grantedSpells.map((s) => el('span', {
    class: 'chip accent', title: `from ${s.from}` }, s.name))));
  panel.append(el('p', { class: 'muted', style: 'font-size:13px;margin:8px 0 0' },
    'From who they are, not from a class. The Features tab says how often.'));
  return panel;
}

/** One pick, drawn as a list to choose from with its rules text below. */
function choiceField(c, d, onPick) {
  const byId = (id) => c.options.find((o) => o.key === id);
  const pick = el('select', { 'aria-label': c.name, 'data-keep': `choice:${c.key}`,
    style: 'width:100%' },
  el('option', { value: '' }, 'Not chosen yet'),
  ...c.options.map((o) => el('option', { value: o.key }, o.label)));
  pick.value = c.value || '';
  const text = el('div', { class: 'muted', style: 'font-size:13px;margin-top:6px' });
  const explain = () => { text.innerHTML = md(byId(pick.value)?.text || ''); };
  pick.addEventListener('change', () => { explain(); onPick?.(pick.value); });
  explain();
  return { pick, text };
}

/** Choices by group: three weapon masteries are one question, asked thrice. */
function grouped(list) {
  const by = new Map();
  for (const c of list) {
    const k = c.group || c.key;
    by.set(k, [...(by.get(k) || []), c]);
  }
  return [...by.values()];
}

/**
 * Choices the rules ask for and nobody has made. Heroes from before the app
 * recorded them have a blank here, and no resistance until it is filled -
 * which the server allows even with the forge closed.
 *
 * Of a group, only the first open one is shown: a new level 5 warlock has
 * five invocations to pick, and five lists of 28 fill a phone.
 *
 * Build draws its own list, made picks included, and writes them down with
 * the same setChoice.
 */
function choicesPanel(d) {
  const list = (d.choices || []).filter((c) => !c.value);
  if (!list.length) return null;
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Still to choose'));

  for (const mine of grouped(list)) {
    const whole = (d.choices || []).filter((c) => (c.group || c.key) === (mine[0].group || mine[0].key));
    const done = whole.filter((c) => c.value).length;
    const box = el('div', { style: 'margin-top:12px' });
    box.append(el('div', { class: 'eyebrow', style: 'margin-bottom:6px' },
      whole.length > 1 ? `${mine[0].groupName}: ${done} of ${whole.length} chosen` : mine[0].name));
    const [c] = mine;
    const f = choiceField(c, d);
    box.append(f.pick, f.text, el('button', {
      class: 'act', style: 'margin-top:8px',
      onClick: async () => {
        if (!f.pick.value) { toast(`Pick your ${c.name.toLowerCase()} first`, 'bad'); return; }
        const { value } = f.pick;
        await saveCharacter((next) => setChoice(next, c, value));
        draw();
      },
    }, 'Choose'));
    panel.append(box);
  }
  panel.append(el('p', { class: 'muted', style: 'font-size:13px;margin:12px 0 0' },
    'This is part of who they are. Changing it later is done in Build, '
    + 'except what a rest can change: that is on the Features tab.'));
  return panel;
}

/**
 * A subclass that opened at the table, asked where the player is. Only an
 * empty one: with the forge closed the server takes the first answer and no
 * second, so it waits for the button, and a slip of the thumb picks nothing.
 */
function subclassPanels() {
  const { character, compendium, homebrew } = getState();
  return (character.classes || []).flatMap((entry, i) => {
    const id = String(entry.class).toLowerCase();
    const def = (compendium?.classes || []).find((x) => x.id === id);
    const all = [...(def?.subclasses || []), ...(homebrew || []).filter((h) => h.class === id)];
    if (entry.subclass || entry.level < 3 || !all.length) return [];
    const pick = el('select', { 'aria-label': `${def?.name || id} subclass` },
      el('option', { value: '' }, 'Not chosen yet'),
      ...all.map((s) => el('option', { value: s.id }, s.name)));
    return [el('div', { class: 'panel rivets accent' },
      el('span', { class: 'lvl accent' }, `${def?.name || id} subclass`),
      pick,
      el('button', {
        class: 'act', style: 'margin-top:8px',
        onClick: async () => {
          if (!pick.value) { toast('Pick your subclass first', 'bad'); return; }
          const { value } = pick;
          const was = getState().derived;
          await saveCharacter((c) => {
            c.classes[i].subclass = value;
            return c;
          });
          const features = newFeatures(was, getState().derived);
          if (features.length) await log('feature_gained', { features });
          draw();
        },
      }, 'Choose'),
      el('p', { class: 'muted', style: 'font-size:13px;margin:12px 0 0' },
        'This is part of who they are. Changing it later is done in Build.'))];
  });
}

/** What they chose, and the picks a rest lets them change. */
function madeChoicesPanel(d) {
  const made = (d.choices || []).filter((c) => c.value);
  if (!made.length) return null;
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Choices'));
  const label = (c) => c.options.find((o) => o.key === c.value)?.label || c.value;
  for (const group of grouped(made)) {
    const head = group[0].groupName || group[0].name;
    if (!group[0].changes) {
      panel.append(el('p', { style: 'margin:6px 0;font-size:14px' },
        el('strong', {}, `${head}: `), group.map(label).join(', ')));
      continue;
    }
    panel.append(el('div', { class: 'eyebrow', style: 'margin:12px 0 6px' },
      `${head} (can change on a rest)`));
    for (const c of group) {
      const f = choiceField(c, d, async (v) => {
        await saveCharacter((next) => setChoice(next, c, v));
        draw();
      });
      panel.append(el('div', { style: 'margin-bottom:8px' }, f.pick));
    }
  }
  return panel;
}

function resourcesPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Resources'));

  for (const r of d.resources) {
    const row = el('div', {
      style: 'display:flex;gap:10px;align-items:center;margin-bottom:8px',
    });
    const back = r.shortRest ? `${r.shortRest} back on a short rest`
      : r.recharge === 'short' ? 'back on a short rest' : 'back on a long rest';
    row.append(el('span', { style: 'flex:1' }, r.name,
      el('span', { class: 'muted', style: 'display:block;font-size:11px' }, back)));
    row.append(el('span', { class: 'mono' }, `${r.current} / ${r.max}`));
    row.append(el('button', {
      class: 'act ghost small', disabled: r.current <= 0,
      onClick: () => (r.gives ? recover(r) : spendResource(r, 1)),
    }, r.gives ? 'Use' : 'Spend 1'));
    row.append(el('button', {
      class: 'act ghost small', disabled: r.current >= r.max,
      onClick: () => spendResource(r, -1),
    }, '+1'));
    panel.append(row);
  }

  for (const t of d.toggles) {
    const row = el('div', { style: 'margin-top:12px' });
    row.append(el('div', { class: 'eyebrow', style: 'margin-bottom:6px' },
      `${t.name} · ${t.from}`));
    const opts = el('div', { class: 'btnrow' });
    const active = d.toggleState[t.key] ?? t.default;
    for (const o of t.options || []) {
      opts.append(el('button', {
        class: `act ${active === o.key ? '' : 'ghost'} small`,
        onClick: () => setToggle(t.key, o.key),
      }, o.label));
    }
    row.append(opts);
    panel.append(row);
  }
  return panel;
}

async function spendResource(r, amount) {
  await saveCharacter((c) => {
    const state = { ...(c.resourceState || {}) };
    const cur = state[r.name] ?? r.max;
    state[r.name] = Math.max(0, Math.min(r.max, cur - amount));
    c.resourceState = state;
    return c;
  });
  if (amount > 0) await log('resource_spent', { resource: r.name, amount });
  draw();
}

/** Magical Cunning and its kind: use it, and the slots or points are back. */
async function recover(r) {
  let res;
  const saved = await saveWorked((c, d) => {
    res = useRecovery(c, d, r.name);
    if (res.error) throw new Error(res.error);
    Object.assign(c, res.patch);
  });
  if (!saved) return;
  for (const ev of res.events) await log(ev.type, ev.payload);
  toast(`${r.name}: ${res.back} back`, 'ok');
  draw();
}

async function setToggle(key, value) {
  await saveCharacter((c) => {
    c.toggles = { ...(c.toggles || {}), [key]: value };
    return c;
  });
  toast(`${key}: ${value}`);
  draw();
}

/* ------------------------------------------------------------------ */

// spell-mechanics.json, fetched once for the "resolves in the simulator"
// badge. Display only - nothing here feeds a simulated number.
let mechanics = null;
function ensureMechanics() {
  if (mechanics !== null) return;
  mechanics = {};
  dataFile('spell-mechanics.json', { mechanics: {} })
    .then((f) => { mechanics = f.mechanics || {}; draw(); })
    .catch(() => {});
}

function spellPanel(d) {
  const sc = d.spellcasting;
  const { compendium } = getState();
  const byId = new Map((compendium?.spells || []).map((s) => [s.id, s]));
  ensureMechanics();

  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Spellcasting'));
  panel.append(el('h3', {}, `${sc.ability.toUpperCase()} · DC ${sc.saveDc} · ${sign(sc.attackBonus)} to hit`));

  if (sc.slots.length || sc.pact) {
    const slots = el('div', { class: 'grid stats' });
    const tile = (label, left, sub, onClick) => {
      const cell = el('div', { class: 'stat clickable' });
      cell.addEventListener('click', onClick);
      cell.append(el('div', { class: 'k' }, label));
      cell.append(el('div', { class: 'v' }, `${left}`));
      cell.append(el('div', { class: 'sub' }, sub));
      slots.append(cell);
    };
    sc.slots.forEach((max, i) => {
      const lvl = i + 1;
      tile(`Level ${lvl}`, max - (sc.slotState[lvl] || 0), `of ${max}`,
        () => spendSlot(lvl, false));
    });
    if (sc.pact) {
      tile(`Pact, level ${sc.pact.lvl}`, pactLeft(sc), `of ${sc.pact.n}, short rest`,
        () => spendSlot(sc.pact.lvl, true));
    }
    panel.append(slots);
  }

  const spellChips = (s) => {
    const bits = [];
    if (s.concentration) bits.push(el('span', { class: 'chip warn', title: 'Concentration' }, 'C'));
    if (s.ritual) bits.push(el('span', { class: 'chip', title: 'Ritual' }, 'R'));
    if (mechanics?.[s.id]?.executable) {
      bits.push(el('span', { class: 'chip accent',
        title: 'This spell resolves in the campaign simulator' }, 'sim'));
    }
    const plus = (sc.damageBonuses || []).filter((b) => b.spell === s.name
      || (s.level === 0 && (s.classes || []).includes(b.cantripsOf)));
    const n = plus.reduce((sum, b) => sum + b.bonus, 0);
    if (n) bits.push(el('span', { class: 'chip ok', title: plus.map((b) => b.from).join(', ') },
      `${sign(n)} damage`));
    return bits;
  };

  // How it can be cast. A warlock with a second caster class has two kinds of
  // slot and either will do, so when both would the choice is theirs.
  const castButtons = (s, granted) => {
    const add = (label, how) => el('button', {
      class: 'act ghost small', onClick: () => castSpell(s, how),
    }, label);
    if (granted?.atWill && s.level) return [add('Cast free', { free: true })];
    const pool = granted?.pool && d.resources.find((r) => r.name === granted.pool);
    const out = [];
    if (pool && pool.current > 0) out.push(add('Cast free', { pool }));
    const both = s.level && sc.slots.length && pickSlot({ ...sc, slots: [] }, s.level)
      && pickSlot({ ...sc, pact: null }, s.level);
    if (both) out.push(add('Cast', { pact: false }), add('Cast (pact)', { pact: true }));
    else if (!out.length || pickSlot(sc, s.level)) out.push(add('Cast', {}));
    return out;
  };

  const section = (label, list, castable) => {
    if (!list.length) return;
    panel.append(el('div', { class: 'rule' }));
    panel.append(el('div', { class: 'eyebrow', style: 'margin-bottom:6px' }, label));
    for (const s of list) {
      const row = el('div', {
        style: 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;'
          + 'padding:4px 0;border-bottom:1px solid var(--etch)',
      });
      row.append(el('span', { style: 'flex:1;min-width:140px' }, s.name));
      row.append(el('span', { class: 'mono muted', style: 'font-size:11px' },
        s.level === 0 ? 'cantrip' : `L${s.level} · ${s.school}`));
      for (const chip of spellChips(s)) row.append(chip);
      if (castable) {
        for (const b of castButtons(s, castable.get?.(s.name))) row.append(b);
      }
      panel.append(row);
    }
  };
  const named = (ids) => ids.map((id) => byId.get(id)).filter(Boolean);
  const granted = new Map(sc.alwaysPrepared.map((s) => [s.name, s]));
  section('Cantrips', named(sc.known), granted);
  section('Prepared', named(sc.prepared), granted);
  if (!sc.known.length && !sc.prepared.length) {
    panel.append(el('p', { class: 'muted', style: 'font-size:13px;margin-top:8px' },
      'No spells chosen yet - pick them in Build, under Spellbook.'));
  }

  // Prepared by a feature rather than picked. Castable like any other: they
  // were a row of names nobody could cast from.
  const byName = new Map([...byId.values()].map((s) => [s.name, s]));
  section('Always prepared', [...granted.keys()].map((n) => byName.get(n)).filter(Boolean), granted);
  return panel;
}

/** How to cast a granted spell without a slot, or null: at will, or its pool. */
function freeCast(d, name) {
  const granted = d.grantedSpells.find((s) => s.name === name);
  if (granted?.atWill) return { free: true };
  const pool = granted?.pool && d.resources.find((r) => r.name === granted.pool);
  return pool?.current > 0 ? { pool } : null;
}

/** A bare slot tile click: the slot is spent on something unnamed. */
async function spendSlot(level, pact) {
  const saved = await saveWorked((c, d) => {
    const { error, events, ...spent } = engineUseSlot(c, d, level, { pact });
    if (error) throw new Error(error);
    Object.assign(c, spent);
  });
  if (!saved) return;
  await log('spell_cast', { level, slotUsed: true });
  draw();
}

/** Cast a CHOSEN spell: consumes the lowest slot that fits, names the
 *  spell in the chronicle (which used to read "Cast undefined"), and
 *  takes up concentration when the spell asks for it.
 *
 *  `how` is empty for "whatever fits", {pact: true|false} for one kind of
 *  slot, {pool} for a feature's own free casting, {free} for at will. */
async function castSpell(spell, how = {}) {
  let lvl = spell.level;
  const saved = await saveWorked((c, d) => {
    lvl = spell.level;
    if (how.pool) {
      const left = d.resources.find((r) => r.name === how.pool.name)?.current || 0;
      if (left < 1) throw new Error(`${how.pool.name} is used up`);
      c.resourceState = { ...(c.resourceState || {}), [how.pool.name]: left - 1 };
    } else if (spell.level > 0 && !how.free) {
      const slot = pickSlot({ ...d.spellcasting,
        ...(how.pact === true ? { slots: [] } : {}),
        ...(how.pact === false ? { pact: null } : {}) }, spell.level);
      if (!slot) throw new Error('No slot high enough is left');
      lvl = slot.level;
      const { error, events, ...spent } = engineUseSlot(c, d, lvl, { pact: slot.pact });
      if (error) throw new Error(error);
      Object.assign(c, spent);
    }
    if (spell.concentration) c.concentration = spell.name;
  });
  if (!saved) return;
  await log('spell_cast', { spell: spell.name, level: lvl });
  toast(lvl ? `${spell.name} cast at level ${lvl}` : `${spell.name} cast`, 'ok');
  draw();
}

/* ------------------------------------------------------------------ */

function featuresPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Features'));
  panel.append(el('h3', {}, 'Features & traits'));
  if (d.unmappedFeatures) {
    panel.append(el('p', { class: 'muted', style: 'font-size:14px' },
      `${d.unmappedFeatures} of ${d.features.length} features are text-only. `
      + 'They still play - map them in Homebrew to automate them.'));
  }
  for (const f of d.features) {
    const box = el('details', {
      style: 'border-bottom:1px solid var(--etch);padding:8px 0',
    });
    const sum = el('summary', { style: 'cursor:pointer;font-weight:600' });
    sum.append(el('span', { class: 'lvl ghost', style: 'margin:0 8px 0 0' },
      `L${f.level}`));
    sum.append(document.createTextNode(f.name));
    const live = (f.effects || []).filter((e) => e.type !== 'narrative_only').length;
    if (live) sum.append(el('span', { class: 'chip ok', style: 'margin-left:8px' },
      `${live} live`));
    box.append(sum);
    box.append(el('div', { html: md(f.text || ''), style: 'padding-top:8px' }));
    panel.append(box);
  }
  return panel;
}

function inventoryPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Inventory'));
  panel.append(el('h3', {}, fromCopper(d.copper)));
  panel.append(el('p', { class: 'mono muted' },
    `${d.carried} / ${d.capacity} lb · ${d.encumbrance} · `
    + `attuned ${d.attuned}/${d.attunementLimit}`));

  if (!d.inventory.length) {
    panel.append(el('p', { class: 'muted' }, 'Nothing carried. Visit the Market.'));
    panel.append(findRow());
    return panel;
  }
  const wrap = el('div', { class: 'scroll-x' });
  const table = el('table');
  table.innerHTML = '<tr><th>Item</th><th>Qty</th><th>Weight</th><th>Equipped</th><th></th></tr>';
  for (const it of d.inventory) {
    const tr = el('tr');
    tr.append(el('td', {}, it.name));
    tr.append(el('td', { class: 'mono' }, String(it.qty || 1)));
    tr.append(el('td', { class: 'mono muted' }, it.weight || '-'));
    const cell = el('td');
    cell.append(el('input', {
      type: 'checkbox', checked: Boolean(it.equipped), style: 'width:auto',
      onChange: async () => {
        await saveCharacter((c) => {
          const target = c.inventory.find((x) => x.id === it.id);
          if (target) target.equipped = !target.equipped;
          return c;
        });
        draw();
      },
    }));
    tr.append(cell);
    const more = el('div', { class: 'btnrow' });
    if (it.attunement || it.attuned) {
      more.append(el('button', {
        class: `act small${it.attuned ? '' : ' ghost'}`, 'aria-pressed': String(Boolean(it.attuned)),
        onClick: () => attune(it),
      }, it.attuned ? 'Attuned' : 'Attune'));
    }
    more.append(el('button', {
      class: 'act ghost small', 'aria-label': `Drop ${it.name}`, onClick: () => dropItem(it),
    }, 'Drop'));
    tr.append(el('td', {}, more));
    table.append(tr);
  }
  wrap.append(table);
  panel.append(wrap);
  panel.append(findRow());
  return panel;
}

/** Something found, given or looted, that no shop sold. */
function findRow() {
  const what = el('input', {
    type: 'text', placeholder: 'A silver key', 'aria-label': 'Something you found',
    'data-keep': `${getState().characterId}:found`, style: 'flex:1;min-width:140px',
  });
  return el('div', { class: 'btnrow', style: 'margin-top:12px;align-items:center' },
    el('span', { class: 'eyebrow' }, 'Found something'), what,
    el('button', {
      class: 'act ghost small',
      onClick: async () => {
        const name = what.value.trim();
        if (!name) { toast('Say what it is first', 'warn'); return; }
        what.value = '';
        await saveCharacter((c) => {
          c.inventory = [...(c.inventory || []), carry({ name })];
          return c;
        });
        await log('item_gained', { items: [name] });
        draw();
      },
    }, 'Add it'));
}

async function attune(it) {
  const had = Boolean(it.attuned);
  let moved = false;
  const saved = await saveWorked((c, d) => {
    const item = c.inventory.find((x) => x.id === it.id);
    moved = Boolean(item) && Boolean(item.attuned) === had;
    if (!moved) return;
    if (!had && d.attuned >= d.attunementLimit) {
      throw new Error(`Attuned to ${d.attuned} things already. End one first.`);
    }
    item.attuned = !had;
  });
  if (!saved || !moved) return;
  if (!had) await log('attuned', { item: it.name });
  toast(had ? `No longer attuned to ${it.name}` : `Attuned to ${it.name}`, 'ok');
  draw();
}

async function dropItem(it) {
  let gone = false;
  await saveCharacter((c) => {
    const i = c.inventory.findIndex((x) => x.id === it.id);
    gone = i >= 0;
    if (!gone) return c;
    const n = c.inventory[i].qty || 1;
    if (n > 1) c.inventory[i].qty = n - 1; else c.inventory.splice(i, 1);
    return c;
  });
  if (gone) await log('item_lost', { item: it.name });
  draw();
}

const cap = (s) => String(s || '').replace(/^./, (m) => m.toUpperCase());
