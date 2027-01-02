/**
 * Build mode - create and level characters.
 *
 * Homebrew subclasses appear in the same picker as SRD ones. Once ingested,
 * a subclass is just another source; nothing here special-cases it.
 */

import { tonguesPart } from '../../ui/tongues.js';
import { cap, classNamed, getState, listsHere, NEW_KINDS, notHere, notHereLine, saveJson, setState, el, sign, toast, keeping, giveBack, sources, whenTyped } from '../../core/store.js';
import { db, compendiumWithCustom } from '../../core/db.js';
import { log, newFeatures } from '../../core/events.js';
import {
  ABILITIES, ABILITY_NAMES, SKILLS, abilityMod,
  parseStartingEquipment, pointBuySpend, arrayAssignment,
  POINT_BUY_BUDGET, STANDARD_ARRAY, columnsAt, onLists, spellbookProblems, spellReach, subclassAt, trainingSaid,
} from '../../core/rules2024.js';
import { rollAbilityScores } from '../../core/dice.js';
import { derive, setChoice } from '../../core/derive.js';
import { backgroundGifts, skillRoom } from '../../core/feats.js';
import { activeCampaign, isAway, listCampaigns } from '../../core/campaign.js';
import * as live from '../../core/live.js';
import {
  answer, choiceChanges, levelChanges, openQuestions, pickBackground, pickSpecies,
} from '../../core/levelup.js';
import { askSecondClass, whyNotClass } from './second-class.js';
import { before, lookAhead, remember, stepsView, takenBack, undone, wayOf, wayRow } from './steps.js';
import { isOn, reaches } from '../../core/tablerules.js';
import { saveCharacter, selectCharacter, go } from '../../app.js';
import * as session from '../../core/session.js';
import { carry } from '../shop/stock.js';
import { CLASSES, classOf, crest, otherClasses } from '../../ui/classes.js';
import { art, ownPicture, scene } from '../../ui/art.js';
import { compareButton, subclassCard } from '../../ui/subclass.js';
import {
  asCopy, blankHero, clashFor, readFile, tidyHero,
} from '../../core/transfer.js';

export const title = 'Build';

let container = null;

/**
 * What the rules give is all there is to pick: at the limit the rest is locked
 * until something is taken back. `loose` is the DM's own word, on the campaign
 * (Setup), that this table goes past them.
 */
let loose = false;
/** The campaigns: [{ id, name, away }]. One that is put away is offered only to who is in it. */
let camps = [];
let unsubscribe = null;
async function readLoose() {
  const list = await listCampaigns();
  const now = Boolean((await activeCampaign(list).catch(() => null))?.looseBuild);
  const names = list.filter((c) => c?.id && !c._error).map((c) => ({ id: c.id, name: c.name || 'No name', away: isAway(c) }));
  if (now === loose && JSON.stringify(names) === JSON.stringify(camps)) return;
  loose = now;
  camps = names;
  if (container?.dataset.rendered === 'build') draw();
}
/** A seat of a table that is not the DM's: what the rules do not count is the DM's to give. */
const seated = () => session.ownedCharacterIds() !== null;
/** The highest level this hero may stand at, now. */
const topLevel = (ch) => {
  const upTo = seated() && !session.forgeOpen() ? session.myGrant(ch.id) : null;
  return upTo === null ? 20 : Math.min(20, upTo);
};
const LOCKED = 'All picks are used. Take one back first.';

export async function render(root) {
  container = root;
  draw();
  readLoose();
  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe(['campaigns'], () => {
    if (container.dataset.rendered !== 'build') { unsubscribe?.(); unsubscribe = null; return; }
    readLoose();
  });
  // The DM may have made or changed a spell since the list was read.
  if (spellPool) compendiumWithCustom('spells').then((p) => { spellPool = p; draw(); });
}

function draw() { if (container) keeping(container, paint); }

function paint() {
  const { characters, character, compendium: bundled, homebrew } = getState();
  // The table's own beside the bundled ones, in every panel.
  const compendium = { ...bundled, ...listsHere(), homebrew };
  container.innerHTML = '';

  // At a table, a player's Build is THEIR bench: their characters only, and
  // only as editable as the forge and the grants allow. Solo (owned === null)
  // none of this exists.
  const owned = session.ownedCharacterIds();
  const mine = owned === null ? characters
    : characters.filter((c) => owned.has(c.id));
  const active = character && (owned === null || owned.has(character.id))
    ? character : null;

  const gate = active ? buildGate(active) : null;
  if (active && !gate.locked && wayOf(active, compendium) === 'steps') {
    if (gate.banner) container.append(gate.banner);
    container.append(wayRow(draw), stepsView(active, forSteps(active, compendium, homebrew)), rosterPanel(mine, active));
    return;
  }

  container.append(rosterPanel(mine, active));
  if (!active) {
    container.append(el('div', { class: 'empty' }, scene('empty', 'no-hero'),
      owned === null
        ? 'Create a character above, or import one, to start building.'
        : 'No character of yours is selected. Claim one at the table, or '
          + 'create one while the forge is open.'));
    return;
  }

  if (gate.banner) container.append(gate.banner);
  if (!gate.locked) container.append(wayRow(draw));
  container.append(galleryPanel(active, compendium));
  container.append(identityPanel(active, compendium, homebrew));
  const guide = guidePanel(active, compendium);
  if (guide) container.append(guide);
  container.append(abilitiesPanel(active));
  const feats = featsPanel();
  if (feats) container.append(feats);
  container.append(skillsPanel(active, compendium));
  container.append(equipmentPanel(active, compendium));
  const spells = spellsPanel(active, compendium);
  if (spells) container.append(spells);
  container.append(featuresPanel());
  if (gate.locked) lockInputs(container);
}

/** What steps.js needs of this page: its panels, its lists and its ways to save. */
function forSteps(ch, compendium, homebrew) {
  return {
    compendium, lists: listsHere(), marked, redraw: draw, update,
    className: (c) => classNamed(c.classes?.[0]?.class),
    pickSpecies: (id) => update((c) => pickSpecies(c, id, getState().derived)),
    pickBackground: (id) => update((c) => pickBackground(c, id, listsHere())),
    scoresLeft: (c) => {
      if ((c.abilityMethod || 'pointbuy') !== 'pointbuy') return c.abilityMethod === 'roll' && c.abilityRolls?.length !== 6 && !loose ? 'The dice for the scores' : null;
      const { spent, outOfRange } = pointBuySpend(c.abilities);
      return !outOfRange.length && spent < POINT_BUY_BUDGET ? `${POINT_BUY_BUDGET - spent} points to spend` : null;
    },
    gallery: () => galleryPanel(ch, compendium, true),
    classes: () => el('div', { class: 'panel rivets' }, el('h3', {}, 'Level and subclass'), classesPart(ch, compendium, homebrew)),
    name: () => nameField(ch), tongues: () => tonguesField(ch), scores: () => abilitiesPanel(ch), skills: () => skillsPanel(ch, compendium),
    choiceBoxes, spells: () => spellsPanel(ch, compendium, true), gear: () => equipmentPanel(ch, compendium), features: () => featuresPanel(),
    openSheet: () => go('sheet'),
    undo: () => takeBackLast(ch.id),
  };
}

let takingBack = Promise.resolve();
let saving = Promise.resolve();      // the picks that are on their way
/** One pick back for each press. A press that comes while a pick, or the press before, is being saved waits for it: what is not in yet cannot be taken back, and the pick before it went instead. */
function takeBackLast(id) {
  takingBack = takingBack.then(() => saving).then(async () => {
    const now = getState().character;
    const was = now?.id === id ? before(now) : null;
    if (!was) return;
    await saveCharacter((c) => takenBack(c, was));
    undone(was);
    draw();
  }).catch(() => {});       // saveCharacter() said why
}

/**
 * What may THIS browser do to THIS character right now?
 *
 * Mirrors the server's rule for the screen's sake - the server still refuses
 * regardless. Locked means every identity input renders disabled; a grant
 * unlocks the sheet up to its level cap.
 */
function buildGate(ch) {
  if (session.ownedCharacterIds() === null) return { locked: false, banner: null };
  if (session.forgeOpen()) {
    const banner = el('div', { class: 'panel accent rivets' });
    banner.append(el('span', { class: 'lvl accent' }, 'The forge is open'));
    banner.append(el('p', { class: 'said' },
      'Build freely - name, species, class, everything. The DM closes the '
      + 'forge when the campaign starts.'));
    return { locked: false, banner };
  }
  const grantCap = session.myGrant(ch.id);
  if (grantCap !== null) {
    const banner = el('div', { class: 'panel accent rivets' });
    banner.append(el('span', { class: 'lvl accent' }, 'Level up'));
    banner.append(el('p', { class: 'said' },
      `The DM has granted a level-up: you can reach level ${grantCap}. `
      + 'Raise your class level and take what comes with it.'));
    return { locked: false, cap: grantCap, banner };
  }
  const banner = el('div', { class: 'panel rivets' });
  banner.append(el('span', { class: 'lvl' }, 'Sealed'));
  banner.append(el('p', { class: 'said muted' },
    'Your sheet is set at the forge. Ask the DM to open it, or to grant a '
    + 'level-up - until then this page is read-only.'));
  return { locked: true, banner };
}

/** Disable every control below the roster - the sheet is sealed. */
function lockInputs(root) {
  for (const elmt of root.querySelectorAll(
    '.panel:not(:first-child) input, .panel:not(:first-child) select, '
    + '.panel:not(:first-child) button:not(.tab)',
  )) {
    elmt.disabled = true;
  }
}

/* ------------------------------------------------------------------ */
/* roster                                                              */
/* ------------------------------------------------------------------ */

function rosterPanel(characters, active) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Roster'));

  const row = el('div', { class: 'btnrow gap-below' });
  // Creation and retirement are forge acts at a table; the server refuses
  // them anyway, so offering the buttons would only manufacture error toasts.
  const atTable = session.ownedCharacterIds() !== null;
  const mayForge = !atTable || session.forgeOpen();
  if (mayForge) {
    row.append(el('button', { class: 'act', onClick: createCharacter }, 'New character'));
    row.append(el('button', { class: 'act ghost', onClick: importCharacter }, 'Import JSON'));
  }
  if (db.mode === 'server' && !session.isDm()) row.append(el('button', { class: 'act ghost', onClick: () => go('lobby') }, 'From a PDF'));
  if (active) {
    row.append(el('button', { class: 'act ghost', onClick: exportCharacter }, 'Export'));
    if (mayForge) {
      row.append(el('button', {
        class: 'act ghost',
        onClick: () => deleteCharacter(active),
      }, 'Delete'));
    }
  }
  panel.append(row);
  if (incoming?.clash) {
    panel.append(clashPanel(!atTable || session.isDm()
      || characters.some((c) => c.id === incoming.clash.mine.id)));
  }

  if (!characters.length) {
    panel.append(el('p', { class: 'muted' }, 'No characters yet.'));
    return panel;
  }

  // Each in their own colours, whoever's page this is.
  const list = el('div', { class: 'roster' });
  for (const c of characters) {
    const mine = classOf(c);
    const open = c.id === active?.id;
    list.append(el('button', {
      type: 'button', class: `stat clickable class-card roster-card${open ? ' active' : ''}`,
      ...(mine ? { 'data-class': mine } : {}), ...(open ? { 'aria-current': 'true' } : {}),
      onClick: () => selectCharacter(c.id),              // which draws them
    }, mine ? crest(mine, { size: 40 })
      : el('span', { class: 'roster-initial', 'aria-hidden': 'true' }, (c.name || '?').charAt(0)),
    el('span', { class: 'roster-words' },
      el('strong', { class: 'v' }, c.name || 'Unnamed'),
      el('span', { class: 'k' }, classLine(c), ...otherClasses(c).map((id) => crest(id, { size: 16 }))),
      (c.classes || []).length > 1 ? el('span', { class: 'sub' }, `Level ${totalLevel(c)}`) : null),
    open ? el('span', { class: 'chip roster-open' }, 'Open') : null));
  }
  panel.append(list);
  return panel;
}

/* ------------------------------------------------------------------ */
/* starting equipment                                                  */
/* ------------------------------------------------------------------ */

/**
 * Class (and background) starting gear, chosen once. A new character used
 * to start with nothing and AC 10 until they visited the Market - the
 * README listed it as the app's second-biggest gap. Buttons only: the gym
 * navigates Build by input POSITION, and a stray number input here would
 * hijack the Level field.
 */
function equipmentPanel(ch, compendium) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Starting equipment'));

  const clsId = ch.classes?.[0]?.class;
  const clsDef = (compendium.classes || []).find((c) => c.id === clsId);
  const parsed = parseStartingEquipment(
    clsDef?.startingEquipment, compendium.equipment);
  if (!parsed) {
    panel.append(el('p', { class: 'muted' },
      'This class ships no starting-equipment options.'));
    return panel;
  }

  if (ch.startingEquipment) {
    panel.append(el('p', { class: 'muted' },
      ch.startingEquipment === 'skipped'
        ? 'Kept the 15 GP stake. The Market is open whenever you are.'
        : `Took option ${ch.startingEquipment.toUpperCase()}. `
          + 'Armour arrived equipped; the rest is in your Pack.'));
  } else {
    panel.append(el('p', { class: 'fine' },
      'One package, once - taking it replaces the 15 GP stake with the '
      + "option's own purse, and armour arrives already equipped."));
    for (const opt of withTool(parsed.options, `tool-${clsId}`)) {
      panel.append(optionRow(ch, opt, 'Take option'));
    }
    panel.append(el('div', { class: 'btnrow gap-above' },
      el('button', {
        class: 'act ghost small',
        onClick: () => update({ startingEquipment: 'skipped' }),
      }, 'Keep the 15 GP stake')));
  }

  // The background's package rides the same grammar - additive, since the
  // rules grant class AND background equipment.
  const bg = listsHere().backgrounds.find((b) => b.id === ch.background);
  const bgParsed = parseStartingEquipment(bg?.equipment, compendium.equipment);
  if (bgParsed) {
    panel.append(el('h4', { class: 'sub-head' },
      `From your background (${bg.name})`));
    if (ch.startingEquipmentBg) {
      panel.append(el('p', { class: 'muted' },
        `Took background option ${ch.startingEquipmentBg.toUpperCase()}.`));
    } else {
      for (const opt of withTool(bgParsed.options, `tool-background-${bg.id}`)) {
        panel.append(optionRow(ch, opt, 'Take background option', true));
      }
    }
  }
  return panel;
}

/**
 * "Artisan's Tools or Musical Instrument chosen for the tool proficiency
 * above", or a gaming set "same as above", is the one they chose, once they have.
 */
function withTool(options, group) {
  const { derived, compendium } = getState();
  const c = derived?.choices.find((x) => x.tool && x.group === group && x.value);
  if (!c) return options;
  const name = c.options.find((o) => o.key === c.value).label;
  const ref = compendium.equipment.gear.find((g) => g.name === name) || null;
  const theirs = (i) => /\b(tool proficiency|same as) above\b/i.test(i.name);
  return options.map((o) => ({ ...o,
    label: o.items.filter(theirs).reduce((said, i) => said.replace(i.name, name), o.label),
    items: o.items.map((i) => (theirs(i) ? { ...i, name, ref } : i)) }));
}

function optionRow(ch, opt, verb, isBackground = false) {
  const row = el('div', { class: 'pick-row' });
  row.append(el('strong', { class: 'option-key' }, opt.key.toUpperCase()));
  row.append(el('span', { class: 'pick-what is-long' }, opt.label));
  row.append(el('button', {
    class: 'act small',
    onClick: () => takeOption(ch, opt, isBackground),
  }, `${verb} ${opt.key.toUpperCase()}`));
  return row;
}

async function takeOption(ch, opt, isBackground) {
  let had = false;
  await saveCharacter((c) => {
    // Once. A second press, or another screen, may have been quicker.
    had = Boolean(isBackground ? c.startingEquipmentBg : c.startingEquipment);
    if (had) return c;
    const granted = opt.items.map((it) => packItem(it));
    // Armour goes on as it arrives; a shield is a shield, not body armour.
    for (const g of granted) {
      if (g.kind === 'armor') g.equipped = true;
    }
    c.inventory = [...(c.inventory || []), ...granted];
    if (isBackground) {
      // Background gold is EARNED on top - the class package (or the
      // stake) already set the purse.
      c.currency = { ...(c.currency || {}), gp: (c.currency?.gp || 0) + opt.gp };
      c.startingEquipmentBg = opt.key;
    } else {
      c.currency = { gp: opt.gp };
      c.startingEquipment = opt.key;
    }
    return c;
  });
  if (had) { draw(); return; }
  await log('journal', {
    text: `Starting equipment${isBackground ? ' (background)' : ''}: `
      + `option ${opt.key.toUpperCase()} — ${opt.label}`,
  });
  toast(`Option ${opt.key.toUpperCase()} taken`, 'ok');
  draw();
}

/* ------------------------------------------------------------------ */
/* the spellbook                                                       */
/* ------------------------------------------------------------------ */

// Homebrew spells ride along: compendiumWithCustom is async, so the pool
// loads once and the panel redraws when it lands. Until then the SRD list
// serves.
let spellPool = null;
let spellSearch = '';
let spellLevel = null;         // which level is looked through, or null for the one with something left to pick

/** `browse`: the list itself stands there, by level, for somebody who does not know the names yet. */
function spellsPanel(ch, compendium, browse = false) {
  const spells = spellPool || compendium.spells || [];
  // What a subclass, a lineage or a Book of Shadows brings is on top.
  const granted = new Set((getState().derived?.grantedSpells || []).map((s) => s.name));
  const problems = spellbookProblems(ch, compendium.classes || [], spells, [...granted], compendium.homebrew);
  if (!problems.caster) {
    if (!granted.size) return null;    // nobody who casts nothing sees a spellbook
    // A feat or a species brought these. There is nothing to pick here.
    const given = el('div', { class: 'panel rivets' }, el('h3', {}, 'Spellbook'),
      el('p', {}, [...granted].sort().join(', ')),
      el('p', { class: 'fine' }, `From ${[...new Set(getState().derived.grantedSpells.map((s) => s.from))].join(' and ')}. `
        + 'Cast them on Now, or on Hero under Spells. Those of a feat are picked above, under Feats.'));
    given.dataset.choice = 'spells';
    return given;
  }
  if (spellPool === null) {
    spellPool = compendium.spells || [];
    compendiumWithCustom('spells').then((p) => { spellPool = p; draw(); });
  }

  const known = ch.spells?.known || [];
  const prepared = ch.spells?.prepared || [];
  const { budget, count } = problems;
  const byId = new Map(spells.map((s) => [s.id, s]));

  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Spellbook'));
  panel.dataset.choice = 'spells';
  panel.append(el('h4', {},
    `Cantrips ${count.cantrips} of ${budget.cantrips} · `
    + `Prepared ${count.prepared} of ${budget.prepared}`));
  if (granted.size) {
    panel.append(el('p', { class: 'fine' },
      `Always yours, and not counted: ${[...granted].sort().join(', ')}.`));
  }

  // Honesty about what is already wrong - flagged, never stripped.
  const gripes = [];
  if (problems.overCantrips) gripes.push('more cantrips than the class allows');
  if (problems.overPrepared) gripes.push('more prepared than the class allows');
  if (problems.wrongClass.length) {
    gripes.push(`${problems.wrongClass.length} outside your class lists`);
  }
  if (gripes.length) {
    panel.append(el('p', { class: 'fine is-warn' },
      `Over the book: ${gripes.join('; ')}.`));
  }

  const chosenRow = (id, isCantrip) => {
    const s = byId.get(id);
    const row = el('div', { class: 'pick-row' });
    row.append(el('span', { class: 'pick-what' }, s ? s.name : id));
    if (granted.has(s?.name)) row.append(el('span', { class: 'chip' }, 'not counted'));
    if (s && problems.wrongClass.includes(id)) {
      row.append(el('span', { class: 'chip warn', title: 'Not on your class lists' },
        'off-list'));
    }
    row.append(el('button', {
      class: 'act ghost small',
      onClick: () => update((c) => {
        const key = isCantrip ? 'known' : 'prepared';
        c.spells = c.spells || { prepared: [], known: [] };
        c.spells[key] = (c.spells[key] || []).filter((x) => x !== id);
        return c;
      }),
    }, 'Drop'));
    return row;
  };
  if (known.length) {
    panel.append(el('h4', { class: 'sub-head' }, 'Cantrips'));
    for (const id of known) panel.append(chosenRow(id, true));
  }
  if (prepared.length) {
    panel.append(el('h4', { class: 'sub-head' }, 'Prepared'));
    for (const id of prepared) panel.append(chosenRow(id, false));
  }

  // The picker: class-filtered search over the compendium. The lists come from
  // the check above, so what is offered here is never called off-list there.
  const box = el('input', {
    type: 'text', value: spellSearch,
    placeholder: 'Search your class lists... ("bolt", "L2", a school)',
    'aria-label': 'Search spells', class: 'gap-above',
  });
  const hits = el('div', { class: 'gap-above' });
  const levels = el('div', { class: 'joined build-levels', role: 'group', 'aria-label': 'Which spells to look through' });
  panel.append(box, browse ? levels : '', hits);

  function renderHits() {
    hits.innerHTML = '';
    const q = spellSearch.trim().toLowerCase();
    levels.replaceChildren();
    levels.hidden = q.length >= 2;
    const through = browse && q.length < 2;
    if (through) {
      const theirs = spells.filter((s) => problems.ownList.includes(s.name) || onLists(s, s.level === 0 ? problems.cantripLists : problems.spellLists));
      const open = [...new Set(theirs.filter((s) => s.level === 0 || s.level <= spellReach(ch, compendium.classes || [], s, compendium.homebrew)).map((s) => s.level))].sort((a, b) => a - b);
      const wish = count.cantrips < budget.cantrips ? 0 : Math.max(...open);
      const now = open.includes(spellLevel) ? spellLevel : open.includes(wish) ? wish : open[0];
      levels.append(...open.map((n) => el('button', { type: 'button', 'aria-pressed': String(n === now), 'data-keep': `spells:level:${n}`, onClick: () => { spellLevel = n; renderHits(); } }, n ? `Level ${n}` : 'Cantrips')));
      showHits(theirs.filter((s) => s.level === now).sort((a, b) => a.name.localeCompare(b.name)));
      return;
    }
    if (q.length < 2) {
      hits.append(el('p', { class: 'fine' },
        'Two letters are enough. Only what your class can learn is here.'));
      return;
    }
    const lvlMatch = /^l(\d)$/.exec(q);
    const mine = spells.filter((s) => problems.ownList.includes(s.name)
      || onLists(s, s.level === 0 ? problems.cantripLists : problems.spellLists));
    const list = mine.filter((s) => {
      if (lvlMatch) return s.level === Number(lvlMatch[1]);
      return s.name.toLowerCase().includes(q)
        || s.school?.toLowerCase() === q;
    }).slice(0, 25);
    showHits(list);
  }

  function showHits(list) {
    if (!list.length) {
      hits.append(el('p', { class: 'muted' }, 'No match on your lists.'));
      return;
    }
    const spent = loose ? [] : [count.cantrips >= budget.cantrips && list.some((s) => s.level === 0) && 'cantrips',
      count.prepared >= budget.prepared && list.some((s) => s.level > 0) && 'prepared spells'].filter(Boolean);
    if (spent.length) hits.append(el('p', { class: 'fine is-locked' }, `All your ${spent.join(' and ')} are chosen. Drop one to pick another.`));
    for (const s of list) {
      const isCantrip = s.level === 0;
      const have = isCantrip ? known.includes(s.id) : prepared.includes(s.id);
      const full = !loose && (isCantrip ? count.cantrips >= budget.cantrips : count.prepared >= budget.prepared);
      const far = !loose && !isCantrip && s.level > spellReach(ch, compendium.classes || [], s, compendium.homebrew);
      const row = el('div', { class: 'pick-row' });
      row.append(el('span', { class: 'pick-what' }, s.name, el('small', {},
        `${isCantrip ? 'cantrip' : `level ${s.level}`} · ${s.school || 'no school'}`
        + `${s.custom ? ' · custom' : ''}${far ? ` · needs a level ${s.level} slot` : ''}`),
      browse ? el('small', {}, firstWords(s.text)) : null));
      if (have || granted.has(s.name)) {
        row.append(el('span', { class: 'chip ok' }, have ? 'in the book' : 'always yours'));
      } else {
        const btn = el('button', {
          class: 'act ghost small',
          onClick: () => {
            update((c) => {
              const key = isCantrip ? 'known' : 'prepared';
              c.spells = c.spells || { prepared: [], known: [] };
              const now = spellbookProblems(c, compendium.classes || [], spells, [...granted], compendium.homebrew);
              if (!loose && now.count[isCantrip ? 'cantrips' : 'prepared'] >= now.budget[isCantrip ? 'cantrips' : 'prepared']) return c;
              if (!c.spells[key].includes(s.id)) c.spells[key].push(s.id);
              return c;
            });
          },
        }, isCantrip ? 'Learn' : 'Prepare');
        if (full || far) {
          btn.disabled = true;
          btn.title = far ? 'Too high for your spell slots' : LOCKED;
        }
        row.append(btn);
      }
      hits.append(row);
    }
  }
  box.addEventListener('input', () => { spellSearch = box.value; renderHits(); });
  renderHits();
  return panel;
}

/** How a spell begins, for a list to choose from. */
function firstWords(text) {
  const all = String(text || '').replace(/\*\*|_/g, '').replace(/\s+/g, ' ').trim();
  return all.length <= 130 ? all : `${all.slice(0, all.lastIndexOf(' ', 130))}...`;
}

/** An option item as the same record shape the Market writes. */
function packItem(it) {
  return { ...carry(it.ref || it), qty: it.qty || 1 };
}

/** What a level or a subclass has just given them, for the Story. */
function tellGains(was) {
  const features = newFeatures(was, getState().derived);
  if (features.length) log('feature_gained', { features });
}

const totalLevel = (c) => (c.classes || []).reduce((n, x) => n + (x.level || 0), 0) || 1;
const classLine = (c) => (c.classes || [])
  .map((x) => `${classNamed(x.class)} ${x.level}`).join(' / ') || 'Unclassed';

export async function createCharacter() {
  const character = blankHero();
  const { id } = character;
  await db.put('characters', character);
  // At a table, claim what you just made. Without this the character sits
  // unowned, and the player's very next save hits the server's "no owner
  // yet" refusal - a trap that used to be unreachable only because no join
  // UI existed.
  if (session.isOpen() && session.me()) await session.claim(id);
  setState({ characters: await db.list('characters') });
  // Draws the new hero. Not once more after the Story line: by then somebody is typing the name.
  await selectCharacter(id);
  container.querySelector('.gallery')?.scrollIntoView({ block: 'start' });
  await log('journal', { text: `Created ${character.name}` }, { characterId: id });
}

async function deleteCharacter(c) {
  if (!confirm(`Delete "${c.name}"? This cannot be undone.`)) return;
  await db.del('characters', c.id);
  const characters = await db.list('characters');
  setState({ characters });
  await selectCharacter(characters[0]?.id || null);
  toast(`Deleted ${c.name}`);
  draw();
}

function exportCharacter() {
  const { character } = getState();
  saveJson(`${(character.name || 'character').replace(/\W+/g, '-').toLowerCase()}.json`, character);
  toast('Exported character JSON');
}

/**
 * Heroes from a file, waiting to be added. Each one that is already here stops
 * and asks: an old export written over the current hero is a month of play
 * gone, and it used to happen without a word.
 */
let incoming = null;       // { heroes, extra, added, clash }

function importCharacter() {
  const input = el('input', { type: 'file', accept: '.json,application/json' });
  input.addEventListener('change', async () => {
    const file = input.files?.[0];
    if (!file) return;
    const classes = listsHere().classes.map((c) => c.id);
    const got = readFile(await file.text(), classes.length ? classes : null);
    if (got.error || !got.heroes.length) {
      toast(got.error || 'There are no heroes in that file.', 'bad');
      return;
    }
    const extra = Object.keys(got.records || {}).some((k) => k !== 'characters')
      || got.events.length > 0;
    incoming = { heroes: got.heroes.map(tidyHero), extra, added: [], clash: null };
    await nextIncoming();
  });
  input.click();
}

/** Add heroes until one of them needs an answer, or there are none left. */
async function nextIncoming() {
  const job = incoming;
  try {
    while (job.heroes.length) {
      const [hero] = job.heroes;
      const clash = await clashFor(db, hero);
      if (clash && !clash.same) { job.clash = clash; draw(); return; }
      if (!clash) await addIncoming(hero);
      else job.already = hero;
      job.heroes.shift();
    }
  } catch (err) {
    toast(`${job.heroes[0]?.name || 'That hero'} was not imported: ${err.why || err.message}.`, 'bad');
    incoming = null;
    draw();
    return;
  }
  incoming = null;
  const last = job.added.at(-1);
  const n = job.added.length;
  if (last || job.already) await selectCharacter((last || job.already).id);
  if (n) {
    toast((n === 1 ? `Imported ${last.name}.` : `Imported ${n} heroes.`)
      + (job.extra ? ' The file holds more than heroes: Settings can restore the rest.' : ''), 'ok');
  } else if (job.already) {
    toast(`${job.already.name} is already here, exactly as in the file.`);
  }
  draw();
}

async function addIncoming(hero) {
  await db.put('characters', hero);
  // As with a new character: unowned, the player's next save is refused.
  if (session.isOpen() && session.me()) await session.claim(hero.id);
  setState({ characters: await db.list('characters') });
  incoming.added.push(hero);
}

async function answerIncoming(how) {
  const [hero] = incoming.heroes;
  incoming.clash = null;
  try {
    if (how === 'both') await addIncoming(asCopy(hero));
    if (how === 'replace') await addIncoming(hero);
  } catch (err) {
    toast(`${hero.name} was not imported: ${err.why || err.message}.`, 'bad');
  }
  incoming.heroes.shift();
  await nextIncoming();
}

function clashPanel(mayReplace) {
  const { clash: { mine }, heroes: [theirs] } = incoming;
  const line = (c) => `${c.name || 'Unnamed'}, ${classLine(c)}, ${c.currency?.gp || 0} GP`;
  const box = el('div', { class: 'clash', role: 'group', 'aria-label': 'Already here' });
  box.append(el('p', {},
    el('strong', {}, `${mine.name || 'This hero'} is already here, and the file is different.`)));
  box.append(el('p', { class: 'muted' }, `Here: ${line(mine)}`));
  box.append(el('p', { class: 'muted' }, `In the file: ${line(theirs)}`));
  const row = el('div', { class: 'btnrow' });
  row.append(el('button', { class: 'act small', onClick: () => answerIncoming('both') }, 'Keep both'));
  if (mayReplace) {
    row.append(el('button', { class: 'act ghost small',
      onClick: () => answerIncoming('replace') }, 'Replace with the file'));
  }
  row.append(el('button', { class: 'act ghost small',
    onClick: () => answerIncoming('skip') }, 'Leave mine alone'));
  box.append(row);
  return box;
}

/* ------------------------------------------------------------------ */
/* the twelve                                                          */
/* ------------------------------------------------------------------ */

// Which hero's gallery stands open, and which of their classes it changes.
// On the screen only: a new hero's opens by itself.
let gallery = { id: null, open: null, at: 0 };

const TOUGH = { 6: 'Fragile', 8: 'Steady', 10: 'Tough', 12: 'Very tough' };

/** What a class is good at, in three short facts out of the compendium. */
function goodAt(cls, level, second = false) {
  const { armour } = trainingSaid(cls, second);
  const wears = /heavy/i.test(armour) ? 'any armour'
    : /medium/i.test(armour) ? 'medium armour'
      : /light/i.test(armour) ? 'light armour' : 'no armour';
  const top = Math.max(0, ...(cls.spellList || []).map((x) => x.level || 0));
  const casts = cls.casting?.points ? `magic for ${cls.casting.points.pool}` : cls.custom && !cls.casting?.castsAs && !cls.casting?.slots ? 'no magic' : top > 5 ? 'strong magic' : top ? 'some magic' : 'no magic';
  const first = (cls.features || []).filter((f) => f.level === 1
    && !/^(spellcasting|weapon mastery)$/i.test(f.name)).map((f) => f.name);
  return [['Leads with', cls.primaryAbility],
    [`${TOUGH[cls.hitDie] || 'Steady'} (d${cls.hitDie}),`, `${wears}, ${casts}`],
    ['Starts with', first.join(', ')],
    [`At level ${level}:`, columnsAt(cls.columns, level).map((c) => `${c.name} ${c.value}`).join(', ')]].filter(([, b]) => b);
}

/** Why this class may not stand beside `others`, or ''. Alone, any class may. */
const whyBeside = (cls, others) => (others.length ? whyNotClass(cls, { classes: listsHere().classes, had: [], abilities: getState().derived?.abilities, loose }) : '');

function galleryPanel(ch, compendium, always = false) {
  const rows = ch.classes || [];
  if (gallery.id !== ch.id) gallery = { id: ch.id, open: null, at: 0 };
  const at = Math.min(gallery.at, Math.max(0, rows.length - 1));
  const now = String(rows[at]?.class || '').toLowerCase();
  // A hero who is somebody already has the gallery one tap away.
  const fresh = totalLevel(ch) === 1 && !ch.species && !ch.background;
  const open = always || (gallery.open ?? fresh);

  const panel = el('div', { class: 'panel rivets' });
  const fold = el('details', { class: 'fold gallery', open: open ? 'open' : null });
  fold.append(el('summary', {}, el('h3', {}, fresh || always ? 'Choose a class' : 'Change class'),
    el('span', { class: 'fold-said' }, open ? '' : classLine(ch))));
  fold.addEventListener('toggle', () => { gallery.open = fold.open; });

  if (rows.length > 1) {
    fold.append(el('div', { class: 'joined gap-below', role: 'group', 'aria-label': 'Which class to change' },
      rows.map((x, i) => el('button', { type: 'button', 'aria-pressed': String(i === at),
        onClick: () => { gallery.at = i; gallery.open = true; draw(); } }, `${classNamed(x.class)} ${x.level}`))));
  }
  fold.append(el('div', { class: 'gallery-cards' }, (compendium.classes || []).map((cls) => {
    const look = CLASSES[cls.id] || CLASSES[cls.basedOn];
    const mine = cls.id === now;
    const held = !mine && rows.some((r) => String(r.class).toLowerCase() === cls.id);
    const why = held ? 'You have this class already' : mine ? '' : whyBeside(cls, rows.filter((_, i) => i !== at));
    return el('button', {
      disabled: Boolean(why), title: why || null,
      type: 'button', class: `class-card gallery-card${mine ? ' is-mine' : ''}`,
      ...(look ? { 'data-class': look.id } : {}), 'aria-pressed': String(mine),
      onClick: () => {
        if (mine) return;
        gallery.open = true;
        update((c) => {
          c.classes[at] = { ...c.classes[at], class: cls.id, subclass: null };
          return c;
        });
      },
    }, classPicture(cls),
    el('span', { class: 'gallery-name' }, marked(cls).name),
    look && !cls.custom ? el('span', { class: 'gallery-voice' }, look.voice) : null,
    el('span', { class: 'gallery-facts' }, goodAt(cls, rows[at]?.level || 1, at > 0).map(([a, b]) => el('span', {}, el('b', {}, a), ` ${b}`))),
    mine ? el('span', { class: 'chip accent gallery-mine' }, 'Yours') : null);
  })));
  panel.append(fold);
  return panel;
}

/* ------------------------------------------------------------------ */
/* identity                                                            */
/* ------------------------------------------------------------------ */

/** One of the table's own says so, as a homebrew subclass does. */
const marked = (x) => (NEW_KINDS.includes(x.kind) ? { ...x, name: `${x.name} (homebrew)` } : x);

function nameField(ch) {
  const name = el('input', { type: 'text', value: ch.name || '', 'data-keep': `build:name:${ch.id}` });
  whenTyped(name, (typed) => update({ name: typed }, null,
    () => giveBack(name.dataset.keep, typed, ch.name || '')));
  return field('Name', name, 'name');
}

/** Common, and two more that are chosen. */
const tonguesField = (ch) => field('Languages', tonguesPart(ch, getState().derived?.languages || [], (turn) => update(turn)));

function identityPanel(ch, compendium, homebrew) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Who they are'));

  const lists = listsHere();
  const gone = notHere(ch, lists, homebrew);
  if (gone.length) {
    panel.append(el('p', { class: 'fine is-warn not-here' }, notHereLine(gone)));
  }
  const empty = (what) => (gone.some((x) => x.what === what) ? 'Not chosen yet' : undefined);

  const grid = el('div', { class: 'grid two' });

  grid.append(nameField(ch));

  grid.append(field('Species', picker(
    lists.species.map(marked), ch.species,
    (v) => update((c) => pickSpecies(c, v, getState().derived)), empty('species'),
  ), 'species'));
  // Two faces of one people, and neither is "the" hero.
  const faces = ['female', 'male'].map((x) => art('species', `${ch.species}-${x}`, 96)).filter(Boolean);

  grid.append(field('Background', picker(
    lists.backgrounds.map(marked), ch.background,
    (v) => update((c) => pickBackground(c, v, listsHere())), empty('background'),
  ), 'background'));
  const token = art('backgrounds', ch.background, 64);
  if (faces.length || token) grid.append(el('div', { class: 'who-art', 'aria-hidden': 'true' }, faces, token));

  // What the species or class asks for. It decides resistances and spells,
  // so an unmade one says so rather than looking finished.
  // Feats and the background's gifts have a panel of their own below.
  for (const c of getState().derived?.choices || []) {
    if (c.panel !== 'feats') grid.append(choiceField(c));
  }

  grid.append(tonguesField(ch));

  // By name: what a campaign is called in the files is nobody's to type. One that is not in the list stays as it is.
  const there = camps.some((c) => c.id === ch.campaignId);
  grid.append(field('Campaign', picker([...(ch.campaignId && !there ? [{ id: ch.campaignId, name: 'The one they are in' }] : []),
    ...camps.filter((c) => !c.away || c.id === ch.campaignId).map((c) => ({ id: c.id, name: c.away ? `${c.name} (put away)` : c.name }))], ch.campaignId || '', (campaignId) => update({ campaignId }))));

  panel.append(grid);
  // --- classes
  panel.append(el('h4', { class: 'sub-head' }, 'Classes'), classesPart(ch, compendium, homebrew));
  const later = lookAhead(ch, compendium, draw);
  if (later) panel.append(later);
  return panel;
}

/** Does this table play with a second class? Who has two already keeps both. */
const maySecond = (ch) => { const { tableRules } = getState(); return isOn(tableRules, 'second-class', true) && (!tableRules?.get('second-class') || reaches(tableRules.get('second-class'), ch.id)); };
const classPicture = (cls) => { const look = CLASSES[cls.id] || CLASSES[cls.basedOn]; return ownPicture(cls) || (look ? art('class', look.id, 64) || crest(look.id, { size: 56 }) : null); };

/** Each class with its subclass and level, and the way to another one. */
function classesPart(ch, compendium, homebrew) {
  const panel = el('div', {});
  for (const [i, entry] of (ch.classes || []).entries()) {
    panel.append(classRow(entry, i, compendium, homebrew));
  }
  const most = topLevel(ch);
  const full = totalLevel(ch) >= most;
  if (!maySecond(ch)) {
    panel.append(el('p', { class: 'fine is-locked' }, 'Heroes at this table have one class each. Your DM decides that in Mechanics.'));
    return panel;
  }
  const take = (id) => {
    const was = getState().derived;
    const before = totalLevel(getState().character);
    return update((c) => {
      if (totalLevel(c) < most && !c.classes.some((x) => String(x.class).toLowerCase() === id)) c.classes.push({ class: id, subclass: null, level: 1 });
      return c;
    }, () => noteLevel(was)).then((next) => {
      const after = totalLevel(next);
      if (after > before) { log('level_up', { level: after, class: id }); tellGains(was); }
    });
  };
  panel.append(el('button', {
    class: 'act ghost small gap-above', disabled: full,
    onClick: () => askSecondClass(getState().character, { classes: listsHere().classes, marked, goodAt, loose, take, picture: classPicture,
      spends: seated() && !session.forgeOpen() && totalLevel(getState().character) + 1 >= most }),
  }, '+ Multiclass'));
  if (full) panel.append(el('p', { class: 'fine is-locked' }, most < 20 ? `Level ${most} is as far as the DM has let you go.` : 'Level 20 is the highest there is.'));

  return panel;
}

function classRow(entry, index, compendium, homebrew) {
  const classes = compendium.classes || [];
  const cls = classes.find((c) => c.id === String(entry.class).toLowerCase());
  const look = (CLASSES[cls?.id] || CLASSES[cls?.basedOn])?.id;
  const row = el('div', { class: 'class-card class-row', ...(look ? { 'data-class': look } : {}) });

  const { character } = getState();
  const others = (character.classes || []).filter((_, i) => i !== index);
  row.append(field('Class', picker(classes.filter((c) => !others.some((o) => String(o.class).toLowerCase() === c.id) && (c.id === cls?.id || !whyBeside(c, others))).map(marked), String(entry.class).toLowerCase(),
    (v) => update((c) => { c.classes[index].class = v; c.classes[index].subclass = null; return c; }), cls ? undefined : 'Not chosen yet')));

  // SRD subclasses for this class, plus any ingested homebrew that targets it.
  const srdSubs = (cls?.subclasses || []).map((s) => ({ id: s.id, name: s.name }));
  const brewSubs = (homebrew || [])
    .filter((h) => h.kind === 'subclass'
      && String(h.class || '').toLowerCase() === String(entry.class).toLowerCase())
    .map((h) => ({ id: h.id, name: `${h.name} (homebrew)` }));
  const subs = [...srdSubs, ...brewSubs];

  // Chosen at its level and not before. One that was picked early may be changed or taken back.
  const from = cls ? subclassAt(cls) : 0;
  const early = !loose && !entry.subclass && Number.isFinite(from) && (entry.level || 1) < from;
  const choose = (v) => {
    const was = getState().derived;
    return update((c) => { c.classes[index].subclass = v || null; return c; })
      .then(() => { if (v) tellGains(was); });
  };
  const subclass = field('Subclass', picker(subs, entry.subclass, choose,
    early ? `At level ${from}` : subs.length ? 'Choose...' : 'None available'), `subclass:${index}`);
  subclass.querySelector('select').disabled = early;
  row.append(subclass);

  // All classes together stop at 20, or where the DM's grant does.
  const most = Math.max(entry.level || 1, topLevel(character) - others.reduce((n, x) => n + (x.level || 0), 0));
  row.append(field('Level', el('input', {
    type: 'number', min: '1', max: String(most), value: String(entry.level || 1),
    onChange: (e) => {
      const asked = parseInt(e.target.value, 10) || 1;
      const level = Math.max(1, Math.min(most, asked));
      if (asked > most) {
        toast(`Level ${most} is the most here${others.length ? ', with your other classes' : ''}`, 'warn');
        e.target.value = String(level);
        if (level === (entry.level || 1)) return;
      }
      const before = totalLevel(getState().character);
      const was = getState().derived;
      update((c) => { c.classes[index].level = level; return c; }, () => {
        noteLevel(was);
      }).then((next) => {
        const after = totalLevel(next);
        if (after > before) {
          log('level_up', { level: after, class: entry.class });
          tellGains(was);
        }
      });
    },
  })));

  // What it is, once one is picked, and two of them side by side before or after.
  const whole = [...(cls?.subclasses || []), ...(homebrew || []).filter((h) => subs.some((s) => s.id === h.id))];
  const mine = whole.find((s) => s.id === entry.subclass);
  const compare = compareButton(whole, () => ({ first: entry.subclass, hero: getState().character, index, look,
    onPick: early || row.querySelector('select').disabled ? null : choose }));

  row.append(el('button', {
    class: `act ghost small${(getState().character.classes || []).length < 2 ? ' is-only' : ''}`,
    disabled: (getState().character.classes || []).length < 2,
    onClick: () => { climb = null; update((c) => { c.classes.splice(index, 1); return c; }); },
  }, 'Remove'));
  if (compare) row.append(compare);
  if (mine) row.append(subclassCard(mine, { look, now: entry.level || 1 }));

  return row;
}

/* ------------------------------------------------------------------ */
/* abilities                                                           */
/* ------------------------------------------------------------------ */

/** The highest this score can be bought to with the points that are left. */
function canReach(scores, ab) {
  let top = Math.max(8, Math.min(15, Number(scores?.[ab]) || 8));
  while (top < 15 && !pointBuySpend({ ...scores, [ab]: top + 1 }).over) top += 1;
  return top;
}

function abilitiesPanel(ch) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Ability scores'));

  const method = ch.abilityMethod || 'pointbuy';
  // Rolled once, and then those six are set where they are wanted.
  const rolled = method === 'roll' && ch.abilityRolls?.length === 6 ? ch.abilityRolls : null;
  const mustRoll = method === 'roll' && !rolled && !loose;
  const pool = method === 'array' ? STANDARD_ARRAY : rolled;
  // Dice rolled on the table are typed in by hand, and no 4d6 leaves 3 to 18.
  const [low, high] = method === 'pointbuy' ? [8, 15] : seated() && !loose ? [3, 18] : [1, 30];
  const methods = el('div', { class: 'joined gap-below', role: 'group', 'aria-label': 'How the scores are set' });
  for (const [key, label] of Object.entries({
    pointbuy: 'Point buy', array: 'Standard array', roll: 'Roll 4d6', manual: 'Manual',
  })) {
    methods.append(el('button', {
      type: 'button', 'aria-pressed': String(method === key),
      onClick: () => update({ abilityMethod: key }),
    }, label));
  }
  panel.append(methods);

  if (method === 'pointbuy') {
    const { spent, over, outOfRange } = pointBuySpend(ch.abilities);
    const purse = el('span', { class: `points${over ? ' is-over' : ''}`, 'aria-hidden': 'true' }, el('span', {}));
    purse.firstChild.style.width = `${Math.min(100, (spent / POINT_BUY_BUDGET) * 100)}%`;
    panel.append(el('p', { class: `points-said${over ? ' is-bad' : ''}` },
      `${spent} / ${POINT_BUY_BUDGET} points spent${over ? ' - over budget' : ''}`), purse);
    if (outOfRange.length) {
      // Scores that predate enforcement (rolled, imported, manual). Named,
      // not silently priced at zero - and never auto-rewritten.
      panel.append(el('p', { class: 'fine is-warn' },
        `Outside point buy's 8-15: ${outOfRange.map((a) => a.toUpperCase())
          .join(', ')} - bring them into range, or Manual keeps them.`));
    }
  }

  if (method === 'array') {
    panel.append(el('p', { class: 'muted' },
      `Assign ${STANDARD_ARRAY.join(', ')} across the six abilities.`));
    panel.append(el('div', { class: 'btnrow gap-below' },
      el('button', {
        class: 'act ghost small',
        title: '15 to Strength down through 8 to Charisma - a starting point',
        onClick: () => update((c) => {
          ABILITIES.forEach((a, i) => { c.abilities[a] = STANDARD_ARRAY[i]; });
          return c;
        }),
      }, 'Assign in order')));
  }

  if (rolled) panel.append(el('p', { class: 'muted' }, `You rolled ${rolled.join(', ')}. Set each of them once.`));
  if (method === 'manual' && high === 18) panel.append(el('p', { class: 'muted' }, 'For dice you rolled at the table: 3 to 18.'));
  if (method === 'roll' && (!rolled || loose)) {
    if (mustRoll) panel.append(el('p', { class: 'muted' }, 'You roll once, and then set the six numbers where you want them.'));
    panel.append(el('button', {
      class: 'act ghost small gap-below',
      onClick: () => {
        const rolls = rollAbilityScores().map((r) => r.total);
        update((c) => {
          // A second press finds the first one's numbers.
          if (!loose && c.abilityRolls?.length === 6) return c;
          c.abilityRolls = rolls;
          c.abilities = { ...c.abilities };
          ABILITIES.forEach((a, i) => { c.abilities[a] = rolls[i]; });
          return c;
        }, () => toast(`Rolled: ${getState().character.abilityRolls.join(', ')}`));
      },
    }, 'Roll 4d6 drop lowest'));
  }

  const grid = el('div', { class: 'scores' });
  const assign = pool ? arrayAssignment(ch.abilities, pool) : null;
  for (const ab of ABILITIES) {
    const score = ch.abilities?.[ab] ?? 10;
    // Everything on top of the score itself: background, feats, by hand.
    const total = getState().derived?.abilities?.[ab] ?? score;
    const bonus = total - score;
    const cell = el('div', { class: 'stat' });
    cell.append(el('div', { class: 'k' }, ABILITY_NAMES[ab]));

    if (pool) {
      // The array is a multiset: each value assignable once. The select
      // offers only what remains (plus the current value), so duplicates
      // cannot be CREATED here - pre-existing ones show red, never
      // auto-rewritten. With all six placed nothing remains, so any of them may
      // be asked for, and the two abilities change places.
      const sel = el('select', {
        'aria-label': `${ABILITY_NAMES[ab]} assigned value`,
      });
      const offered = [...new Set([score, ...(assign.complete ? pool : assign.remaining)])]
        .sort((a, b) => b - a);
      for (const v of offered) {
        sel.append(el('option', { value: String(v), selected: v === score },
          String(v)));
      }
      if (assign.duplicates.includes(ab) || assign.unassigned.includes(ab)) {
        sel.classList.add('is-bad');
        sel.title = rolled ? 'Not one of the numbers you rolled' : 'Not available from the standard array';
      }
      sel.addEventListener('change', () => {
        update((c) => {
          const want = Number(sel.value);
          const next = { ...c.abilities };
          if (arrayAssignment(next, pool).complete) {
            const holder = ABILITIES.find((a) => a !== ab && next[a] === want);
            if (holder) next[holder] = next[ab];
          }
          next[ab] = want;
          c.abilities = next;
          return c;
        });
      });
      cell.append(sel);
    } else {
      const isPB = method === 'pointbuy';
      cell.append(el('input', {
        type: 'number', min: String(low), max: String(isPB ? canReach(ch.abilities, ab) : high),
        value: String(score), disabled: mustRoll,
        'aria-label': `${ABILITY_NAMES[ab]} score`,
        onChange: (e) => {
          let v = parseInt(e.target.value, 10);
          if (!Number.isFinite(v)) v = score;
          if (isPB) {
            // Enforce, don't advise: out-of-range and over-budget changes
            // revert. Manual is the named escape hatch. The proposal is
            // computed from the LATEST character, not this input's render
            // closure - rapid sequential edits otherwise judge against a
            // stale set and let a 28th point slip through.
            if (v < 8 || v > 15) {
              toast("Point buy runs 8-15 - Manual keeps anything.", 'warn');
              e.target.value = String(score);
              return;
            }
            const latest = getState().character?.abilities || ch.abilities;
            const check = pointBuySpend({ ...latest, [ab]: v });
            if (check.spent > POINT_BUY_BUDGET) {
              toast(`That would spend ${check.spent} of ${POINT_BUY_BUDGET} points`, 'warn');
              e.target.value = String(score);
              return;
            }
          }
          v = Math.max(low, Math.min(high, v));
          e.target.value = String(v);
          update((c) => { c.abilities[ab] = v; return c; });
        },
      }));
    }

    cell.append(el('div', { class: 'sub' },
      `${sign(abilityMod(total))}${bonus ? ` (${sign(bonus)} bonus)` : ''}`));
    grid.append(cell);
  }
  panel.append(grid);

  // The background's own increase is a choice, in the panel below. This box
  // is for what no rule here accounts for: a DM's gift, a tome, a curse.
  const given = seated() && !loose;
  if (given && !Object.values(ch.abilityBonuses || {}).some(Boolean)) return panel;
  panel.append(el('label', { class: 'field' }, given ? 'Other bonuses. Your DM opens this.'
    : 'Other bonuses, on top of your background and feats (comma list, e.g. dex+2, con+1)'));
  panel.append(el('input', {
    type: 'text', 'aria-label': 'Other bonuses', disabled: given,
    value: Object.entries(ch.abilityBonuses || {})
      .filter(([, v]) => v).map(([k, v]) => `${k}+${v}`).join(', '),
    placeholder: 'dex+2, con+1',
    onChange: (e) => {
      const bonuses = {};
      for (const part of e.target.value.split(/[,;]/)) {
        const m = /([a-z]{3})\s*\+?\s*(-?\d+)/i.exec(part.trim());
        if (m && ABILITIES.includes(m[1].toLowerCase())) {
          bonuses[m[1].toLowerCase()] = parseInt(m[2], 10);
        }
      }
      update({ abilityBonuses: bonuses });
    },
  }));

  return panel;
}

/* ------------------------------------------------------------------ */
/* feats and the background's gifts                                    */
/* ------------------------------------------------------------------ */

/** One question and its answer, wherever on the page it is asked. */
function choiceField(c) {
  const { feats } = listsHere();
  const own = (o) => feats.some((f) => NEW_KINDS.includes(f.kind) && f.id === o.key && f.name === o.label);
  const pick = (v) => {
    let lost = null;
    return update((next) => {
      const held = next.choices?.[c.key];
      const ticked = (list) => (list || []).some((s) => s.toLowerCase() === held);
      const before = ticked(next.skills);
      const out = answer(next, c, v);
      // Given up without a word: a tick from the class, or what another device answered.
      lost = c.ticks && held && held !== v && !c.ticks.given.includes(held) && !ticked(out.skills)
        && (before || held !== c.value) ? held : null;
      return out;
    }, () => lost && toast(`${cap(lost)} is given up.${v ? ` ${c.name}: ${cap(v)}.` : ''}`));
  };
  const box = field(c.name, picker(
    // What a score is today helps in choosing, and misleads once chosen.
    c.options.map((o) => ({ id: o.key,
      name: o.note && o.key !== c.value ? `${o.label} (${o.note})` : own(o) ? `${o.label} (homebrew)` : o.label })),
    c.value, pick, 'Not chosen yet',
  ), c.key);
  box.querySelector('select').setAttribute('aria-label', c.name);
  if (c.problem) {
    box.append(el('p', { class: 'fine is-warn' },
      c.problem));
  }
  if (c.clear) {
    box.append(el('button', { class: 'act ghost small gap-above',
      onClick: () => update({ abilityBonuses: {} }) }, 'Clear the typed bonuses'));
  }
  box.append(...toldOf(c, pick));
  return box;
}

const unfolded = new Map();    // a choice -> whether its other answers are open
const LONGEST = 10;            // more answers than this are not laid out side by side
const bare = (text) => text.replace(/\*\*|_/g, '').replace(/\s*\n+\s*/g, ' ').trim();

/** What the answer does, and under it the others: what each does, and what would go and come with it. */
function toldOf(c, pick) {
  const mine = c.options.find((o) => o.key === c.value);
  const others = c.options.filter((o) => o !== mine);
  const out = mine?.text ? [el('p', { class: 'told-mine' }, bare(mine.text))] : [];
  if (!others.length || c.options.length > LONGEST || !others.every((o) => o.text)) return out;
  const open = unfolded.get(c.key) ?? /^Species/.test(c.from || '');
  const list = el('div', { class: 'told-list' });
  const fill = () => {
    if (list.childElementCount) return;
    const { character, derived } = getState();
    // Opened later on a sheet that is set: as shut as the list above it.
    const shut = list.closest('[data-choice]')?.querySelector('select')?.disabled;
    list.append(...others.map((o) => el('button', { type: 'button', class: 'told-one', disabled: shut || null, onClick: () => pick(o.key).then(() => {
      container?.querySelector(`[data-choice="${CSS.escape(c.key)}"] select`)?.focus({ preventScroll: true });
    }) }, el('b', {}, o.label), el('span', {}, bare(o.text)), mine ? el('span', { class: 'told-swap' }, swapWords(character, derived, c, o)) : null)));
  };
  const fold = el('details', { class: 'fold told', open: open ? 'open' : null }, el('summary', {}, mine ? 'The others, and what would change' : 'What each one does'), list);
  if (open) fill();
  fold.addEventListener('toggle', () => { unfolded.set(c.key, fold.open); if (fold.open) fill(); });
  return [...out, fold];
}

/** "You would lose Stone's Endurance and get Fire's Burn." Worked out on a copy. */
function swapWords(ch, derived, c, o) {
  let d;
  try { d = choiceChanges(derived, derive(answer(structuredClone(ch), c, o.key), sources())); } catch { return null; }
  const said = [d.loses.length ? `lose ${d.loses.join(', ')}` : '', d.gets.length ? `get ${d.gets.join(', ')}` : ''].filter(Boolean).join(' and ');
  return [said ? `You would ${said}.` : '', ...d.rows.map((r) => `${r.name} ${r.from} to ${r.to}.`)].filter(Boolean).join(' ') || null;
}

function featsPanel() {
  const { derived } = getState();
  const { feats } = listsHere();
  const all = (derived?.choices || []).filter((c) => c.panel === 'feats');
  if (!all.length) return null;
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Feats'));
  panel.append(el('p', { class: 'muted' }, 'What your background and levels give.'));

  const old = fileFeats();
  if (old) panel.append(old);
  panel.append(choiceBoxes(all));
  return panel;
}

/** Questions with what they ask in turn, each feat with its words. */
function choiceBoxes(all) {
  const { feats } = listsHere();
  const panel = el('div', {});
  const byId = new Map(feats.map((f) => [f.id, f]));
  const parts = (key) => all.filter((c) => c.parent === key);
  for (const c of all.filter((x) => !x.parent)) {
    const box = el('div', { class: `feat-box${c.value ? '' : ' is-open'}` });
    const grid = el('div', { class: 'grid two' });
    grid.append(c.feat ? featField(c) : choiceField(c));
    for (const p of parts(c.key)) grid.append(choiceField(p));
    box.append(grid);
    const feat = c.feat && byId.get(c.value);
    if (feat) box.append(featText(feat));
    if (c.feat && !c.value && c.blocked.length) {
      box.append(el('p', { class: 'fine' },
        `Not open to you here: ${notOpen(c.blocked, feats)}.`));
    }
    panel.append(box);
  }
  // Questions left by a feat written into the old list by hand.
  const loose = all.filter((c) => c.parent && !all.some((x) => x.key === c.parent));
  if (loose.length) {
    panel.append(el('div', { class: 'grid two gap-above' },
      ...loose.map(choiceField)));
  }
  return panel;
}

/**
 * Feats that came with the hero's file used to be a name and nothing more, so
 * some people typed what they do into the numbers. Nobody can tell which.
 */
function fileFeats() {
  const { character } = getState();
  const { feats } = listsHere();
  const names = [...new Set(character?.feats || [])]
    .map((id) => feats.find((f) => f.id === id)?.name).filter(Boolean);
  return names.length ? el('p', { class: 'fine' },
    `From this hero's file, and now counted: ${names.join(', ')}. `
    + 'If you had typed the bonus into the numbers by hand, take it out there.') : null;
}

/** A feat slot, with its feats under the headings the rules use. */
function featField(c) {
  const box = choiceField(c);
  const sel = box.querySelector('select');
  for (const kind of [...new Set(c.options.map((o) => o.group))]) {
    const group = el('optgroup', { label: `${kind} feats` });
    c.options.forEach((o, i) => { if (o.group === kind) group.append(sel.options[i + 1]); });
    sel.append(group);
  }
  sel.value = c.value || '';
  return box;
}

/** Feats that are closed and why, a whole kind at once where one reason fits. */
function notOpen(blocked, feats) {
  const kind = (b) => feats.find((f) => f.id === b.key).category;
  const out = [];
  for (const k of new Set(blocked.map(kind))) {
    const mine = blocked.filter((b) => kind(b) === k);
    const whole = mine.length === feats.filter((f) => f.category === k).length;
    const reasons = [...new Set(mine.map((b) => b.why))];
    if (whole && mine.length > 1 && reasons.length === 1) out.push(`${k} feats (${reasons[0]})`);
    else out.push(...mine.map((b) => `${b.label} (${b.why})`));
  }
  return out.join(', ');
}

function featText(feat) {
  const fold = el('details', { class: 'fold' });
  fold.append(el('summary', {}, `What ${feat.name} does`));
  for (const para of feat.text.split('\n\n')) {
    fold.append(el('p', { class: 'fine' }, para.replaceAll('_', '')));
  }
  return fold;
}

/* ------------------------------------------------------------------ */
/* the level-up guide                                                  */
/* ------------------------------------------------------------------ */

// The sheet as it was before the climb began, so 4 to 5 to 6 reads as one
// step from 4. Kept on the screen only: what is still to choose is worked out
// from the hero, and survives a reload.
let climb = null;          // { id, was, top }

function noteLevel(was) {
  const now = getState().derived;
  if (!was || now.level <= was.level) { climb = null; return; }
  const going = climb?.id === now.id && climb.top === was.level;
  climb = { id: now.id, was: going ? climb.was : was, top: now.level };
}

function guidePanel(ch, compendium) {
  const { derived } = getState();
  const open = openQuestions(ch, derived, compendium);
  const up = climb?.id === ch.id && climb.top === derived?.level ? climb : null;
  if (!open.length && !up) return null;

  const panel = el('div', { class: 'panel rivets accent', id: 'level-guide' });
  panel.append(el('span', { class: 'lvl accent' }, up ? 'Level up' : 'Still to choose'));
  if (up) {
    const { from, to, rows, features, swaps } = levelChanges(up.was, derived);
    panel.append(el('h3', {}, `Level ${from} to ${to}`));
    const grid = el('div', { class: 'grid stats rises' });
    for (const r of rows) {
      grid.append(el('div', { class: 'stat' }, el('div', { class: 'k' }, r.name),
        el('div', { class: 'v' }, r.to), el('div', { class: 'sub' }, `was ${r.from}`)));
    }
    panel.append(grid);
    if (features.length) {
      panel.append(el('h4', { class: 'sub-head' }, 'New features'));
      for (const f of features) {
        const fold = el('details', { class: 'fold' });
        fold.append(el('summary', {},
          `${f.name} (${f.origin})`));
        fold.append(el('p', { class: 'fold-text' },
          f.text.replace(/\*\*|_/g, '')));
        panel.append(fold);
      }
    }
    for (const name of swaps) panel.append(el('p', { class: 'fine' }, `You may change one ${name} at this level.`));
    panel.append(el('h4', { class: 'sub-head' }, 'Still to choose'));
  }
  const old = fileFeats();
  if (old) panel.append(old);
  if (open.length) {
    panel.append(el('div', { class: 'questions' }, ...open.map((q) => el('button', {
      type: 'button', class: 'question', onClick: () => showQuestion(q.key),
    }, q.text))));
  } else {
    panel.append(el('p', { class: 'muted' }, 'Nothing. This hero is ready.'));
  }
  if (up) {
    panel.append(el('div', { class: 'btnrow gap-above' }, el('button', {
      class: 'act small', onClick: () => { climb = null; draw(); },
    }, 'Close')));
  }
  return panel;
}

/** Take the reader to a question, and put the keyboard there too. */
function showQuestion(key) {
  const at = [...container.querySelectorAll('[data-choice]')].find((n) => n.dataset.choice === key);
  if (!at) return;
  // The control itself, to the middle: the bars stick to the top of the page
  // and would cover a heading scrolled up there.
  const control = at.querySelector(':is(select, input, button):enabled') || at;
  control.scrollIntoView({ block: 'center' });
  control.focus({ preventScroll: true });
}

/* ------------------------------------------------------------------ */
/* skills                                                              */
/* ------------------------------------------------------------------ */

function skillsPanel(ch, compendium) {
  const panel = el('div', { class: 'panel rivets' });
  panel.dataset.choice = 'skills';
  panel.append(el('h3', {}, 'Skills'));

  const cls = (compendium.classes || [])
    .find((c) => c.id === String(ch.classes?.[0]?.class).toLowerCase());
  if (cls?.skillChoices) {
    panel.append(el('p', { class: 'muted' }, cls.skillChoices));
  }
  const bg = listsHere().backgrounds.find((b) => b.id === ch.background);
  const fromBg = backgroundGifts(bg).skills;
  if (fromBg.length) {
    panel.append(el('p', { class: 'muted' }, `${bg.name} gives ${fromBg.join(' and ')}. Pick others for your class.`));
  }
  const species = listsHere().species.find((s) => s.id === ch.species)?.name;

  const chosen = new Set((ch.skills || []).map((s) => s.toLowerCase()));
  const { derived } = getState();
  const { n, held, room, from: open } = loose ? { room: Infinity, from: [] } : skillRoom(ch, derived, compendium.classes);
  if (room !== Infinity) {
    // Before 3.12 the skill that a species lets them choose was one more tick here. It is no tick too many, it only has no name yet.
    const waits = held > n ? (derived?.choices || []).filter((c) => c.ticks && !c.value && !/^brew:/.test(c.key) && c.options.some((o) => chosen.has(o.key))) : [];
    const over = held - n > waits.length;
    panel.append(el('p', { class: `points-said${over ? ' is-bad' : ''}`, role: 'status' }, `${held} of ${n} class skills chosen.${
      room ? '' : held > n ? `${waits.map((c) => ` One of them is your "${c.name}". Choose there which one.`).join('')}${over ? ' Take back what is too many.' : ''}` : ' The rest is locked. Take one back to pick another.'}`));
  }
  const named = new Set((derived?.choices || []).filter((c) => c.ticks).map((c) => c.value));

  const grid = el('div', { class: 'skill-picks' });
  for (const [skill, ab] of Object.entries(SKILLS)) {
    const prof = chosen.has(skill);
    const exp = Boolean(derived?.skills?.[skill]?.expertise);
    // A skill that came with the species, the background, a feat or homebrew is theirs without a tick here.
    const from = derived?.skills?.[skill]?.from;
    const given = (!prof && derived?.skills?.[skill]?.proficient) || (species && from === species) || named.has(skill);
    const mod = derived?.skills?.[skill]?.mod ?? abilityMod(ch.abilities?.[ab] ?? 10);
    const shut = prof || given ? '' : room <= 0 ? LOCKED : open.length && !open.includes(skill) ? 'Not a skill of your class' : '';
    const row = el('label', { class: `skill-pick${prof || given ? ' is-on' : shut ? ' is-shut' : ''}`, title: shut || null });
    row.append(el('input', {
      type: 'checkbox', checked: Boolean(prof || given), disabled: Boolean(given || shut),
      onChange: () => update((c) => {
        const set = new Set((c.skills || []).map((s) => s.toLowerCase()));
        if (set.has(skill)) set.delete(skill);
        // As the hero is now: two quick ticks are two, and the second may be one too many.
        else if (loose || skillRoom(c, getState().derived, compendium.classes).room > 0) set.add(skill);
        c.skills = [...set];
        // Expertise in a skill they do not have is worth nothing.
        if (!set.has(skill)) c.expertise = (c.expertise || []).filter((s) => s.toLowerCase() !== skill);
        return c;
      }),
    }));
    row.append(el('span', { class: 'pick-what' }, cap(skill)));
    if (given) row.append(el('span', { class: 'skill-has' }, from ? `from ${from}` : 'has it'));
    row.append(el('span', { class: 'skill-sum' },
      `${ab.toUpperCase()} ${sign(mod)}`));
    const slots = (derived?.choices || []).filter((x) => /expertise/.test(x.group || ''));
    if ((prof || given) && (exp || loose || slots.length)) {
      const may = exp || loose || slots.some((x) => !x.value && x.options.some((o) => o.key === skill));
      row.append(el('button', {
        disabled: !may,
        class: `act small${exp ? '' : ' ghost'}`, title: may ? 'Expertise' : LOCKED, 'aria-pressed': String(exp),
        'aria-label': `Expertise in ${cap(skill)}`,
        onClick: (e) => {
          e.preventDefault();
          update((c) => toggleExpertise(c, skill, exp));
        },
      }, exp ? 'EXP' : '+'));
    }
    grid.append(row);
  }
  panel.append(grid);
  if (derived?.tools.length) {
    panel.append(el('p', { class: 'fine' }, `Tools: ${derived.tools
      .map((t) => `${t.name} (${t.from.join(', ')})`).join('; ')}.`));
  }
  return panel;
}

/**
 * The same pick as the class's own Expertise question, from the other side.
 * This button used to write the old `expertise` list whatever the question
 * said, so one skill could be answered in two places. The list is now only
 * for expertise no class here gives, such as a DM's gift.
 */
function toggleExpertise(c, skill, has) {
  const asked = (getState().derived?.choices || []).filter((x) => /expertise/.test(x.group || ''));
  const mine = asked.find((x) => (has ? x.value === skill
    : !x.value && x.options.some((o) => o.key === skill)));
  if (mine) return setChoice(c, mine, has ? '' : skill);
  if (!has && !loose) return c;
  const rest = (c.expertise || []).filter((s) => s.toLowerCase() !== skill);
  c.expertise = has ? rest : [...rest, skill];
  return c;
}

/* ------------------------------------------------------------------ */
/* features preview                                                    */
/* ------------------------------------------------------------------ */

function featuresPanel() {
  const { derived } = getState();
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'What this build actually gives you'));

  if (!derived) {
    panel.append(el('p', { class: 'muted' }, 'Nothing derived yet.'));
    return panel;
  }

  const stats = el('div', { class: 'grid stats' });
  const add = (k, v, sub) => {
    const s = el('div', { class: 'stat' });
    s.append(el('div', { class: 'k' }, k));
    s.append(el('div', { class: 'v' }, String(v)));
    if (sub) s.append(el('div', { class: 'sub' }, sub));
    stats.append(s);
  };
  add('AC', derived.ac, derived.acSource);
  add('Initiative', sign(derived.initiative));
  add('Prof', sign(derived.proficiencyBonus));
  add('Passive Perc', derived.passivePerception);
  if (derived.spellcasting) {
    add('Spell DC', derived.spellcasting.saveDc,
      derived.spellcasting.ability.toUpperCase());
  }
  add('Speed', `${derived.speeds.walk} ft`);
  panel.append(stats);

  if (derived.features.length) {
    const list = el('details', { class: 'fold' }, el('summary', {}, `All ${derived.features.length} features`));
    for (const f of derived.features) {
      const mapped = (f.effects || []).some((e) => e.type !== 'narrative_only');
      list.append(el('div', { class: 'pick-row' }, el('span', { class: 'feature-level' }, `Level ${f.level}`),
        el('span', { class: 'pick-what' }, f.name, el('small', {}, f.origin)),
        mapped ? el('span', { class: 'feature-counted' }, 'counted') : null));
    }
    panel.append(list);
  }

  panel.append(el('div', { class: 'btnrow gap-above' },
    el('button', { class: 'act', onClick: () => go('sheet') }, 'Open the sheet')));
  return panel;
}

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

function field(label, control, choice = null) {
  const wrap = el('div', choice ? { 'data-choice': choice } : {});
  wrap.append(el('label', { class: 'field' }, label));
  if (control.matches?.('input, select, textarea') && !control.hasAttribute('aria-label')) control.setAttribute('aria-label', label);
  wrap.append(control);
  return wrap;
}

function picker(items, value, onChange, placeholder = 'None') {
  const sel = el('select', { onChange: (e) => onChange(e.target.value || null) });
  sel.append(el('option', { value: '' }, placeholder));
  for (const it of items) {
    sel.append(el('option', {
      value: it.id, selected: it.id === value,
    }, it.name));
  }
  return sel;
}

/**
 * `after` runs once the save has landed and before the page is redrawn;
 * `failed` when it did not land, to give back what was typed.
 */
async function update(patch, after = null, failed = null) {
  remember(getState().character);
  const save = saveCharacter(patch, { failed });
  saving = Promise.allSettled([saving, save]);
  const next = await save;
  after?.();
  draw();
  return next;
}
