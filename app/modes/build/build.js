/**
 * Build mode - create and level characters.
 *
 * Homebrew subclasses appear in the same picker as SRD ones. Once ingested,
 * a subclass is just another source; nothing here special-cases it.
 */

import { cap, getState, saveJson, setState, el, sign, sources, toast, keeping, giveBack, whenTyped } from '../../core/store.js';
import { db } from '../../core/db.js';
import { log, newFeatures } from '../../core/events.js';
import { parseStartingEquipment } from '../../core/rules2024.js';
import { openQuestions, rulesBroken } from '../../core/levelup.js';
import { addClass, preview, setClass } from '../../core/moved.js';
import { RECIPES, forgeHero } from '../../core/pregen.js';
import { selectCharacter, go } from '../../app.js';
import * as session from '../../core/session.js';
import { carry } from '../shop/stock.js';
import { CLASSES, classOf, crest, otherClasses } from '../../ui/classes.js';
import {
  asCopy, blankHero, clashFor, newHeroId, readFile, tidyHero,
} from '../../core/transfer.js';
import {
  canTakeBack, changesOf, draw, field, lazyFold, onRedraw, picker, setDraft, takeBack, theDraft, update,
} from './bench.js';
import { choiceField, featsPanel, fileFeats, subclassField } from './choices.js';
import { anotherClass, canClimb, gainsOf, levelPage, startLevel } from './climb.js';
import { numbersBar } from './numbers.js';
import { originPanel } from './origin.js';
import { abilitiesPanel, pointsLeft } from './scores.js';
import { skillsPanel } from './skills.js';
import { spellsPanel } from './spells.js';
import { goTo, layOut, openStep, startOver } from './steps.js';
import { trialPanel } from './trial.js';

export const title = 'Build';

let container = null;

export async function render(root) {
  container = root;
  draw();
}

onRedraw(() => { if (container) keeping(container, paint); });

function paint() {
  const { characters, character, compendium, homebrew } = getState();
  container.innerHTML = '';

  // At a table, a player's Build is THEIR bench: their characters only, and
  // only as editable as the forge and the grants allow. Solo (owned === null)
  // none of this exists.
  const owned = session.ownedCharacterIds();
  const mine = owned === null ? characters
    : characters.filter((c) => owned.has(c.id));
  const active = character && (owned === null || owned.has(character.id))
    ? character : null;

  container.append(rosterPanel(mine, active));
  if (!active) {
    container.append(el('div', { class: 'empty' },
      owned === null
        ? 'Create a character above, or import one, to start building.'
        : 'No character of yours is selected. Claim one at the table, or '
          + 'create one while the forge is open.'));
    return;
  }

  const gate = buildGate(active);
  // A level is being taken. The rest of Build waits: it would be about another hero.
  if (theDraft() && (theDraft().hero.id !== active.id || gate.locked)) stopQuietly();
  if (theDraft()) {
    container.classList.remove('is-stepped');
    container.append(...levelPage(), numbersBar(active));
    return;
  }

  if (gate.banner) container.append(gate.banner);
  const { derived } = getState();
  const open = openQuestions(active, derived, compendium);
  const left = pointsLeft(active);
  const pts = `${left} ${left === 1 ? 'point' : 'points'}`;
  if (left) open.push({ key: 'scores', text: `${pts} to spend`, said: `${pts} left` });
  const up = climb?.id === active.id && climb.top === derived?.level ? climb : null;
  if (up) container.append(guidePanel(open, up));

  const put = (step, ...panels) => {
    for (const p of panels.filter(Boolean)) { p.dataset.step = step; container.append(p); }
  };
  const name = namePanel(active);
  put('class', name, galleryPanel(active, compendium), classesPanel(active, compendium, homebrew, gate));
  // What the species or class asks for. It decides resistances and spells,
  // so an unmade one says so rather than looking finished.
  const asks = (derived?.choices || []).filter((c) => c.panel !== 'feats' && !ofClass(c));
  const species = asks.filter((c) => !/^background/i.test(c.from || ''));
  put('origin', originPanel('species', active, compendium, species.map(choiceField)),
    originPanel('background', active, compendium, asks.filter((c) => !species.includes(c)).map(choiceField)), campaignPanel(active));
  put('scores', abilitiesPanel(active, compendium));
  put('skills', skillsPanel(active, compendium));
  put('feats', featsPanel());
  put('equipment', equipmentPanel(active, compendium));
  put('spells', spellsPanel(active, compendium));
  put('ready', up || !open.length ? null : guidePanel(open), readyPanel(active, compendium, open, gate), trialPanel(active), historyPanel(active, gate));

  if (gate.locked) lockInputs(container);
  layOut(container, name, { id: active.id, owed: gate.locked ? [] : open, fresh: isFresh(active),
    notes: active.startingEquipment ? {} : { equipment: 'not taken' } });
  const bar = numbersBar(active, gate);
  if (bar) container.append(bar);
}

const isFresh = (ch) => totalLevel(ch) === 1 && !ch.species && !ch.background;
/** Asked by a class or a subclass, and not by where they come from. */
const ofClass = (c) => !/^(species|background|feat|custom)/i.test(c.from || '');

/** The hero under a half-taken level is gone, or sealed. Not a draw: one is under way. */
const stopQuietly = () => setDraft(null);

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
    // Reading a spell or the odds changes nothing.
    if (!elmt.closest('[data-reads]')) elmt.disabled = true;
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

  if (mayForge) panel.append(readyHeroes(!characters.length, active?.id));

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

/** The eight ready-made heroes. Everything on one can still be changed. */
function readyHeroes(open, id = '') {
  const { compendium } = getState();
  const named = (list, id) => (list || []).find((x) => x.id === id)?.name || cap(id);
  return el('details', { class: 'fold ready-heroes', 'data-keep': `build:ready-heroes:${id}`, open, 'data-opened': String(open) },
    el('summary', {}, 'Start from a ready hero'),
    el('p', { class: 'fine' }, 'Finished at level 1. Change what you like afterwards.'),
    el('div', { class: 'ready-row' }, RECIPES.map((r) => el('button', { type: 'button', class: 'class-card ready-hero', 'data-class': r.classId,
      onClick: () => startReady(r.id) }, crest(r.classId, { size: 32 }),
    el('span', {}, el('strong', {}, r.label), el('small', {}, `${named(compendium.species, r.speciesId)} ${named(compendium.classes, r.classId).toLowerCase()}`))))));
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
          + 'Armour arrived equipped; the rest is in your inventory on Play.'));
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
  const bg = (compendium.backgrounds || []).find((b) => b.id === ch.background);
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
  await update((c) => {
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
  await log('journal', {
    text: `Starting equipment${isBackground ? ' (background)' : ''}: `
      + `option ${opt.key.toUpperCase()} — ${opt.label}`,
  });
  toast(`Option ${opt.key.toUpperCase()} taken`, 'ok');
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
  .map((x) => `${cap(x.class)} ${x.level}`).join(' / ') || 'Unclassed';

export async function createCharacter() {
  await addHero(blankHero());
  container.querySelector('.gallery')?.scrollIntoView({ block: 'start' });
  await toldMade();
}

async function startReady(recipeId) {
  await addHero(forgeHero(recipeId, { ...sources(), spells: getState().compendium.spells }, newHeroId()));
  openStep(container, 'ready');
  toast(`${getState().character.name} is ready. Change anything you like.`, 'ok');
  await toldMade();
}

const toldMade = () => { const { id, name } = getState().character; return log('journal', { text: `Created ${name}` }, { characterId: id }); };

async function addHero(character) {
  const { id } = character;
  startOver();
  await db.put('characters', character);
  // At a table, claim what you just made. Without this the character sits
  // unowned, and the player's very next save hits the server's "no owner
  // yet" refusal - a trap that used to be unreachable only because no join
  // UI existed.
  if (session.isOpen() && session.me()) await session.claim(id);
  setState({ characters: await db.list('characters') });
  // Draws the new hero. Not once more after the Story line: by then somebody is typing the name.
  await selectCharacter(id);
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
    const classes = (getState().compendium.classes || []).map((c) => c.id);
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
function goodAt(cls) {
  const wears = /heavy/i.test(cls.armorTraining) ? 'any armour'
    : /medium/i.test(cls.armorTraining) ? 'medium armour'
      : /light/i.test(cls.armorTraining) ? 'light armour' : 'no armour';
  const top = Math.max(0, ...(cls.spellList || []).map((x) => x.level || 0));
  const casts = top > 5 ? 'strong magic' : top ? 'some magic' : 'no magic';
  const first = (cls.features || []).filter((f) => f.level === 1
    && !/^(spellcasting|weapon mastery)$/i.test(f.name)).map((f) => f.name);
  return [['Leads with', cls.primaryAbility],
    [`${TOUGH[cls.hitDie] || 'Steady'} (d${cls.hitDie}),`, `${wears}, ${casts}`],
    ['Starts with', first.join(', ')]].filter(([, b]) => b);
}

function galleryPanel(ch, compendium) {
  const rows = ch.classes || [];
  if (gallery.id !== ch.id) gallery = { id: ch.id, open: null, at: 0 };
  const at = Math.min(gallery.at, Math.max(0, rows.length - 1));
  const now = String(rows[at]?.class || '').toLowerCase();
  // A hero who is somebody already has the gallery one tap away.
  const fresh = isFresh(ch);
  const open = gallery.open ?? fresh;

  const panel = el('div', { class: 'panel rivets' });
  const fold = el('details', { class: 'fold gallery', open: open ? 'open' : null });
  fold.append(el('summary', {}, el('h3', {}, fresh ? 'Choose a class' : 'Change class'),
    el('span', { class: 'fold-said' }, open ? '' : classLine(ch))));
  fold.addEventListener('toggle', () => { gallery.open = fold.open; });

  if (rows.length > 1) {
    fold.append(el('div', { class: 'joined gap-below', role: 'group', 'aria-label': 'Which class to change' },
      rows.map((x, i) => el('button', { type: 'button', 'aria-pressed': String(i === at),
        onClick: () => { gallery.at = i; gallery.open = true; draw(); } }, `${cap(x.class)} ${x.level}`))));
  }
  fold.append(el('div', { class: 'gallery-cards' }, (compendium.classes || []).map((cls) => {
    const look = CLASSES[cls.id];
    const mine = cls.id === now;
    return el('button', {
      type: 'button', class: `class-card gallery-card${mine ? ' is-mine' : ''}`,
      ...(look ? { 'data-class': look.id } : {}), 'aria-pressed': String(mine),
      onClick: () => {
        if (mine) return;
        gallery.open = true;
        update((c) => setClass(c, at, cls.id));
      },
    }, look ? crest(look.id, { size: 56 }) : null,
    el('span', { class: 'gallery-name' }, cls.name),
    look ? el('span', { class: 'gallery-voice' }, look.voice) : null,
    el('span', { class: 'gallery-facts' }, goodAt(cls).map(([a, b]) => el('span', {}, el('b', {}, a), ` ${b}`)),
      open && rows.length ? el('span', { class: 'gallery-now', 'data-try': cls.id }) : null),
    mine ? el('span', { class: 'chip accent gallery-mine' }, 'Yours') : null);
  })));
  panel.append(fold);
  if (open && rows.length) later(() => fillGallery(fold, ch, at));
  return panel;
}

const later = (fn) => (window.requestIdleCallback ? requestIdleCallback(fn, { timeout: 400 }) : setTimeout(fn, 60));

/** On each card, this hero as that class. One card at a time, so that a slow phone can scroll meanwhile. */
function fillGallery(fold, ch, at) {
  const slot = fold.isConnected && fold.querySelector('[data-try]:empty');
  if (!slot) return;
  const { after } = preview(ch, (c) => setClass(c, at, slot.dataset.try), sources(), getState().derived);
  const saves = Object.entries(after.saves).sort((a, b) => b[1].mod - a[1].mod).slice(0, 2).map(([a, x]) => `${a.toUpperCase()} ${sign(x.mod)}`);
  slot.replaceChildren(el('b', {}, 'For this hero'), ` ${after.hp.max} hit points, armour class ${after.ac}, best saves ${saves.join(' and ')}`);
  later(() => fillGallery(fold, ch, at));
}

/* ------------------------------------------------------------------ */
/* identity                                                            */
/* ------------------------------------------------------------------ */

function namePanel(ch) {
  const name = el('input', { type: 'text', value: ch.name || '', 'data-keep': `build:name:${ch.id}` });
  whenTyped(name, (typed) => update({ name: typed }, null,
    () => giveBack(name.dataset.keep, typed, ch.name || '')));
  return el('div', { class: 'panel rivets' }, field('Name', name));
}

function campaignPanel(ch) {
  return el('div', { class: 'panel rivets' }, field('Campaign', el('input', {
    type: 'text', value: ch.campaignId || '', placeholder: 'e.g. curse-of-strahd',
    onChange: (e) => update({ campaignId: e.target.value || null }),
  })));
}

function classesPanel(ch, compendium, homebrew, gate) {
  const panel = el('div', { class: 'panel rivets', 'data-choice': 'classes' });
  panel.append(el('h3', {}, (ch.classes || []).length > 1 ? 'Classes and levels' : 'Class and level'));
  for (const [i, entry] of (ch.classes || []).entries()) {
    panel.append(classRow(entry, i, compendium, homebrew));
  }
  const climbs = !gate.locked && canClimb(ch, gate.cap) && (ch.classes || []).length > 0;
  if (climbs) {
    panel.append(el('div', { class: 'btnrow gap-above' }, el('button', { type: 'button', class: 'act',
      onClick: () => { startLevel(0); container.querySelector('#level-page h3')?.focus({ preventScroll: true }); container.querySelector('#level-page')?.scrollIntoView({ block: 'start' }); },
    }, `Level up to ${totalLevel(ch) + 1}`)));
  }
  const asks = (getState().derived?.choices || []).filter((c) => c.panel !== 'feats' && ofClass(c));
  if (asks.length) panel.append(el('h4', { class: 'sub-head' }, 'What the class asks'), el('div', { class: 'grid two' }, asks.map(choiceField)));
  // A class of its own takes a level of its own, so it is offered while one is to be had.
  if (climbs) {
    panel.append(anotherClass(ch, getState().derived, compendium, null, (id) => { climb = null; update((c) => addClass(c, id)); }));
  }
  return panel;
}

function classRow(entry, index, compendium, homebrew) {
  const look = CLASSES[String(entry.class).toLowerCase()]?.id;
  const row = el('div', { class: 'class-card class-row', ...(look ? { 'data-class': look } : {}) });

  row.append(field('Class', picker(compendium.classes || [], String(entry.class).toLowerCase(),
    (v) => update((c) => setClass(c, index, v)))));
  row.append(subclassField(entry, index, compendium, homebrew, tellGains));

  row.append(field('Level', el('input', {
    type: 'number', min: '1', max: '20', value: String(entry.level || 1),
    onChange: (e) => {
      const level = Math.max(1, Math.min(20, parseInt(e.target.value, 10) || 1));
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

  row.append(el('button', {
    class: `act ghost small${(getState().character.classes || []).length < 2 ? ' is-only' : ''}`,
    disabled: (getState().character.classes || []).length < 2,
    onClick: () => { climb = null; update((c) => { c.classes.splice(index, 1); return c; }); },
  }, 'Remove'));

  return row;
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

function guidePanel(open, up = null) {
  const { derived } = getState();
  const panel = el('div', { class: 'panel rivets accent', id: 'level-guide' });
  panel.append(el('span', { class: 'lvl accent' }, up ? 'Level up' : 'Still to choose'));
  if (up) {
    panel.append(el('h3', {}, `Level ${up.was.level} to ${derived.level}`), ...gainsOf(up.was, derived),
      el('h4', { class: 'sub-head' }, 'Still to choose'));
  }
  const old = fileFeats();
  if (old) panel.append(old);
  if (open.length) {
    panel.append(el('div', { class: 'questions' }, ...open.map((q) => el('button', {
      type: 'button', class: 'question', onClick: () => goTo(container, q.key),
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

/* ------------------------------------------------------------------ */
/* ready                                                               */
/* ------------------------------------------------------------------ */

/** What was changed here lately, and the way back for each. */
function historyPanel(ch, gate) {
  const all = changesOf(ch.id);
  if (!all.length || gate.locked) return null;
  return el('div', { class: 'panel rivets' }, lazyFold('build:history', `What you changed (${all.length})`, () => [
    el('p', { class: 'fine' }, 'Kept in this browser, the last 20. Starting equipment, hit points, coin and the pack are play, and are never taken back.'),
    ...all.map((e) => el('div', { class: 'pick-row' }, el('span', { class: 'pick-what is-long' }, e.words),
      canTakeBack(ch, e) ? el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Take back ${e.words}`, onClick: () => takeBack(e) }, 'Take back')
        : el('small', { class: 'muted' }, 'changed again since')))]));
}

function readyPanel(ch, compendium, open, gate) {
  const { derived } = getState();
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Ready'));

  if (!derived) {
    panel.append(el('p', { class: 'muted' }, 'Nothing derived yet.'));
    return panel;
  }

  const broken = rulesBroken(ch, derived, compendium);
  if (!open.length && !broken.length) {
    panel.append(el('p', { class: 'ready-said' }, `Nothing is open and nothing is against the rules. ${ch.name || 'This hero'} is ready.`));
  }
  if (broken.length) {
    panel.append(el('h4', { class: 'sub-head' }, 'Not by the book'),
      el('p', { class: 'fine' }, 'Your DM may allow it. Nothing is changed for you.'),
      el('div', { class: 'questions' }, broken.map((b) => el('button', { type: 'button', class: 'question', onClick: () => goTo(container, b.key) }, b.text))));
  }
  if (open.length && !gate.locked) panel.append(el('p', {}, `${open.length} still to choose, in the list above.`));
  panel.append(el('h4', { class: 'sub-head' }, 'What this build actually gives you'));

  const stats = el('div', { class: 'grid stats' });
  const add = (k, v, sub) => {
    const s = el('div', { class: 'stat' });
    s.append(el('div', { class: 'k' }, k));
    s.append(el('div', { class: 'v' }, String(v)));
    if (sub) s.append(el('div', { class: 'sub' }, sub));
    stats.append(s);
  };
  add('AC', derived.ac, derived.acSource);
  add('Hit points', derived.hp.max);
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

  panel.append(el('div', { class: 'btnrow gap-above', 'data-reads': '' },
    el('button', { class: 'act', onClick: () => go('sheet') }, 'Open the sheet')));
  return panel;
}
