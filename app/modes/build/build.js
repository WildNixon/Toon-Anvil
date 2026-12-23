/**
 * Build mode - create and level characters.
 *
 * Homebrew subclasses appear in the same picker as SRD ones. Once ingested,
 * a subclass is just another source; nothing here special-cases it.
 */

import { getState, setState, esc, el, sign, toast } from '../../core/store.js';
import { db, compendiumWithCustom } from '../../core/db.js';
import { log, newFeatures } from '../../core/events.js';
import {
  ABILITIES, ABILITY_NAMES, SKILLS, abilityMod,
  parseStartingEquipment, pointBuySpend, arrayAssignment,
  POINT_BUY_BUDGET, STANDARD_ARRAY, spellbookProblems,
} from '../../core/rules2024.js';
import { rollAbilityScores } from '../../core/dice.js';
import { setChoice } from '../../core/derive.js';
import {
  forget, levelChanges, openQuestions, pickBackground,
} from '../../core/feats.js';
import { saveCharacter, selectCharacter, recompute, go } from '../../app.js';
import * as session from '../../core/session.js';
import { carry } from '../shop/stock.js';
import {
  asCopy, blankHero, clashFor, readFile, tidyHero,
} from '../../core/transfer.js';

export const title = 'Build';

let container = null;

export async function render(root) {
  container = root;
  draw();
}

function draw() {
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
  if (gate.banner) container.append(gate.banner);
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
    banner.append(el('p', { style: 'margin:0;font-size:14px' },
      'Build freely - name, species, class, everything. The DM closes the '
      + 'forge when the campaign starts.'));
    return { locked: false, banner };
  }
  const grantCap = session.myGrant(ch.id);
  if (grantCap !== null) {
    const banner = el('div', { class: 'panel accent rivets' });
    banner.append(el('span', { class: 'lvl accent' }, 'Level up'));
    banner.append(el('p', { style: 'margin:0;font-size:14px' },
      `The DM has granted a level-up: you can reach level ${grantCap}. `
      + 'Raise your class level and take what comes with it.'));
    return { locked: false, cap: grantCap, banner };
  }
  const banner = el('div', { class: 'panel rivets' });
  banner.append(el('span', { class: 'lvl' }, 'Sealed'));
  banner.append(el('p', { style: 'margin:0;font-size:14px;color:var(--muted)' },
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
  panel.append(el('span', { class: 'lvl' }, 'Roster'));

  const row = el('div', { class: 'btnrow', style: 'margin-bottom:14px' });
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

  if (!characters.length) {
    panel.append(el('p', { class: 'muted' }, 'No characters yet.'));
    return panel;
  }

  const list = el('div', { class: 'grid three' });
  for (const c of characters) {
    const card = el('div', {
      class: `stat clickable${c.id === active?.id ? ' active' : ''}`,
      style: c.id === active?.id ? 'border-top-color:var(--accent)' : '',
      onClick: async () => { await selectCharacter(c.id); draw(); },
    });
    card.append(el('div', { class: 'k' }, classLine(c)));
    card.append(el('div', { class: 'v', style: 'font-size:17px' }, c.name || 'Unnamed'));
    card.append(el('div', { class: 'sub' }, `Level ${totalLevel(c)}`));
    list.append(card);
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
  panel.append(el('span', { class: 'lvl' }, 'Starting equipment'));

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
    panel.append(el('p', { class: 'muted', style: 'margin:0' },
      ch.startingEquipment === 'skipped'
        ? 'Kept the 15 GP stake. The Market is open whenever you are.'
        : `Took option ${ch.startingEquipment.toUpperCase()}. `
          + 'Armour arrived equipped; the rest is in your inventory on Play.'));
  } else {
    panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
      'One package, once - taking it replaces the 15 GP stake with the '
      + "option's own purse, and armour arrives already equipped."));
    for (const opt of parsed.options) {
      panel.append(optionRow(ch, opt, 'Take option'));
    }
    panel.append(el('div', { class: 'btnrow', style: 'margin-top:8px' },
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
    panel.append(el('div', { class: 'eyebrow', style: 'margin:12px 0 4px' },
      `From your background (${bg.name})`));
    if (ch.startingEquipmentBg) {
      panel.append(el('p', { class: 'muted', style: 'margin:0' },
        `Took background option ${ch.startingEquipmentBg.toUpperCase()}.`));
    } else {
      for (const opt of bgParsed.options) {
        panel.append(optionRow(ch, opt, 'Take background option', true));
      }
    }
  }
  return panel;
}

function optionRow(ch, opt, verb, isBackground = false) {
  const row = el('div', {
    style: 'display:flex;gap:10px;align-items:center;flex-wrap:wrap;'
      + 'padding:6px 0;border-bottom:1px solid var(--etch)',
  });
  row.append(el('span', { class: 'chip' }, opt.key.toUpperCase()));
  row.append(el('span', { style: 'flex:1;min-width:220px;font-size:13px' },
    opt.label));
  row.append(el('button', {
    class: 'act small',
    onClick: () => takeOption(ch, opt, isBackground),
  }, `${verb} ${opt.key.toUpperCase()}`));
  return row;
}

async function takeOption(ch, opt, isBackground) {
  await saveCharacter((c) => {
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

function spellsPanel(ch, compendium) {
  const spells = spellPool || compendium.spells || [];
  // What a subclass, a lineage or a Book of Shadows brings is on top.
  const granted = new Set((getState().derived?.grantedSpells || []).map((s) => s.name));
  const problems = spellbookProblems(ch, compendium.classes || [], spells, [...granted]);
  if (!problems.caster) return null;   // martials: zero DOM change
  if (spellPool === null) {
    spellPool = compendium.spells || [];
    compendiumWithCustom('spells').then((p) => { spellPool = p; draw(); });
  }

  const known = ch.spells?.known || [];
  const prepared = ch.spells?.prepared || [];
  const { budget, count } = problems;
  const byId = new Map(spells.map((s) => [s.id, s]));

  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Spellbook'));
  panel.dataset.choice = 'spells';
  panel.append(el('h3', {},
    `Cantrips ${count.cantrips} of ${budget.cantrips} · `
    + `Prepared ${count.prepared} of ${budget.prepared}`));
  if (granted.size) {
    panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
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
    panel.append(el('p', { class: 'mono', style: 'color:var(--warn);font-size:12px' },
      `Over the book: ${gripes.join('; ')}.`));
  }

  const chosenRow = (id, isCantrip) => {
    const s = byId.get(id);
    const row = el('div', {
      style: 'display:flex;gap:8px;align-items:center;padding:3px 0;'
        + 'border-bottom:1px solid var(--etch)',
    });
    row.append(el('span', { style: 'flex:1' }, s ? s.name : id));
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
    panel.append(el('div', { class: 'eyebrow', style: 'margin:8px 0 2px' }, 'Cantrips'));
    for (const id of known) panel.append(chosenRow(id, true));
  }
  if (prepared.length) {
    panel.append(el('div', { class: 'eyebrow', style: 'margin:8px 0 2px' }, 'Prepared'));
    for (const id of prepared) panel.append(chosenRow(id, false));
  }

  // The picker: class-filtered search over the compendium. The lists come from
  // the check above, so what is offered here is never called off-list there.
  const box = el('input', {
    type: 'text', value: spellSearch,
    placeholder: 'Search your class lists... ("bolt", "L2", a school)',
    'aria-label': 'Search spells', style: 'margin-top:10px',
  });
  const hits = el('div', { style: 'margin-top:8px' });
  panel.append(box, hits);

  function renderHits() {
    hits.innerHTML = '';
    const q = spellSearch.trim().toLowerCase();
    if (q.length < 2) {
      hits.append(el('p', { class: 'muted', style: 'font-size:12px' },
        'Type at least two characters. Your class list only; budgets are '
        + 'hard stops, and Manual-style escape does not exist here - the '
        + 'book is the book.'));
      return;
    }
    const lvlMatch = /^l(\d)$/.exec(q);
    const mine = spells.filter((s) => (s.classes || []).some((n) => (
      s.level === 0 ? problems.cantripLists : problems.spellLists).includes(n)));
    const list = mine.filter((s) => {
      if (lvlMatch) return s.level === Number(lvlMatch[1]);
      return s.name.toLowerCase().includes(q)
        || s.school.toLowerCase() === q;
    }).slice(0, 25);
    if (!list.length) {
      hits.append(el('p', { class: 'muted' }, 'No match on your lists.'));
      return;
    }
    for (const s of list) {
      const isCantrip = s.level === 0;
      const have = isCantrip ? known.includes(s.id) : prepared.includes(s.id);
      const full = isCantrip ? count.cantrips >= budget.cantrips
        : count.prepared >= budget.prepared;
      const row = el('div', {
        style: 'display:flex;gap:8px;align-items:center;padding:3px 0;'
          + 'border-bottom:1px solid var(--etch)',
      });
      row.append(el('span', { style: 'flex:1' }, s.name));
      row.append(el('span', { class: 'mono muted', style: 'font-size:11px' },
        `${isCantrip ? 'cantrip' : `L${s.level}`} · ${s.school}`
        + `${s.custom ? ' · custom' : ''}`));
      if (have || granted.has(s.name)) {
        row.append(el('span', { class: 'chip ok' }, have ? 'in the book' : 'always yours'));
      } else {
        const btn = el('button', {
          class: 'act ghost small',
          onClick: () => {
            if (full) return;
            update((c) => {
              const key = isCantrip ? 'known' : 'prepared';
              c.spells = c.spells || { prepared: [], known: [] };
              if (!c.spells[key].includes(s.id)) c.spells[key].push(s.id);
              return c;
            });
          },
        }, isCantrip ? 'Learn' : 'Prepare');
        if (full) {
          btn.disabled = true;
          btn.title = 'The budget is spent - Drop something first';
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
const cap = (s) => String(s || '').replace(/^./, (m) => m.toUpperCase());
const classLine = (c) => (c.classes || [])
  .map((x) => `${cap(x.class)} ${x.level}`).join(' / ') || 'Unclassed';

async function createCharacter() {
  const character = blankHero();
  const { id } = character;
  await db.put('characters', character);
  // At a table, claim what you just made. Without this the character sits
  // unowned, and the player's very next save hits the server's "no owner
  // yet" refusal - a trap that used to be unreachable only because no join
  // UI existed.
  if (session.isOpen() && session.me()) await session.claim(id);
  setState({ characters: await db.list('characters') });
  await selectCharacter(id);
  await log('journal', { text: `Created ${character.name}` }, { characterId: id });
  draw();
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
  const blob = new Blob([JSON.stringify(character, null, 2)], { type: 'application/json' });
  const a = el('a', {
    href: URL.createObjectURL(blob),
    download: `${(character.name || 'character').replace(/\W+/g, '-').toLowerCase()}.json`,
  });
  a.click();
  URL.revokeObjectURL(a.href);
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
    toast(`${job.heroes[0]?.name || 'That hero'} was not imported: ${err.message}`, 'bad');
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
    toast(`${hero.name} was not imported: ${err.message}`, 'bad');
  }
  incoming.heroes.shift();
  await nextIncoming();
}

function clashPanel(mayReplace) {
  const { clash: { mine }, heroes: [theirs] } = incoming;
  const line = (c) => `${c.name || 'Unnamed'}, ${classLine(c)}, ${c.currency?.gp || 0} GP`;
  const box = el('div', { class: 'clash', role: 'group', 'aria-label': 'Already here',
    style: 'border-left:3px solid var(--accent);padding:4px 0 4px 14px;margin-bottom:14px' });
  box.append(el('p', { style: 'margin:0 0 6px' },
    el('strong', {}, `${mine.name || 'This hero'} is already here, and the file is different.`)));
  box.append(el('p', { class: 'muted', style: 'margin:0' }, `Here: ${line(mine)}`));
  box.append(el('p', { class: 'muted', style: 'margin:0 0 10px' }, `In the file: ${line(theirs)}`));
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
/* identity                                                            */
/* ------------------------------------------------------------------ */

function identityPanel(ch, compendium, homebrew) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Identity'));
  panel.append(el('h3', {}, 'Who they are'));

  const grid = el('div', { class: 'grid two' });

  grid.append(field('Name', el('input', {
    type: 'text', value: ch.name || '',
    onChange: (e) => update({ name: e.target.value }),
  })));

  grid.append(field('Species', picker(
    compendium.species || [], ch.species,
    (v) => update((c) => {
      const next = { ...c, species: v, choices: { ...(c.choices || {}) } };
      delete next.choices['feat:species'];
      forget(next.choices, 'feat:species');
      return next;
    }),
  ), 'species'));

  grid.append(field('Background', picker(
    compendium.backgrounds || [], ch.background,
    (v) => update((c) => pickBackground(c, v, compendium)),
  ), 'background'));

  // What the species or class asks for. It decides resistances and spells,
  // so an unmade one says so rather than looking finished.
  // Feats and the background's gifts have a panel of their own below.
  for (const c of getState().derived?.choices || []) {
    if (c.panel !== 'feats') grid.append(choiceField(c));
  }

  const src = getState().dataSource;
  grid.append(field('Campaign', el('input', {
    type: 'text', value: ch.campaignId || '', placeholder: 'e.g. curse-of-strahd',
    onChange: (e) => update({ campaignId: e.target.value || null }),
  })));

  panel.append(grid);
  panel.append(el('div', { class: 'rule' }));

  // --- classes
  panel.append(el('div', { class: 'eyebrow', style: 'margin-bottom:8px' }, 'Classes'));
  for (const [i, entry] of (ch.classes || []).entries()) {
    panel.append(classRow(entry, i, compendium, homebrew));
  }
  panel.append(el('button', {
    class: 'act ghost small', style: 'margin-top:8px',
    onClick: () => update((c) => {
      c.classes.push({ class: 'fighter', subclass: null, level: 1 });
      return c;
    }),
  }, '+ Multiclass'));

  return panel;
}

function classRow(entry, index, compendium, homebrew) {
  const row = el('div', {
    style: 'display:grid;grid-template-columns:1fr 1fr 90px auto;gap:8px;'
         + 'align-items:end;margin-bottom:8px',
  });

  const classes = compendium.classes || [];
  row.append(field('Class', picker(classes, String(entry.class).toLowerCase(),
    (v) => update((c) => { c.classes[index].class = v; c.classes[index].subclass = null; return c; }))));

  // SRD subclasses for this class, plus any ingested homebrew that targets it.
  const cls = classes.find((c) => c.id === String(entry.class).toLowerCase());
  const srdSubs = (cls?.subclasses || []).map((s) => ({ id: s.id, name: s.name }));
  const brewSubs = (homebrew || [])
    .filter((h) => h.kind === 'subclass'
      && String(h.class || '').toLowerCase() === String(entry.class).toLowerCase())
    .map((h) => ({ id: h.id, name: `${h.name} (homebrew)` }));
  const subs = [...srdSubs, ...brewSubs];

  row.append(field('Subclass', picker(subs, entry.subclass,
    (v) => {
      const was = getState().derived;
      return update((c) => { c.classes[index].subclass = v || null; return c; })
        .then(() => { if (v) tellGains(was); });
    },
    subs.length ? 'Choose...' : 'None available'), `subclass:${index}`));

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
    class: 'act ghost small',
    disabled: (getState().character.classes || []).length < 2,
    onClick: () => { climb = null; update((c) => { c.classes.splice(index, 1); return c; }); },
  }, 'Remove'));

  return row;
}

/* ------------------------------------------------------------------ */
/* abilities                                                           */
/* ------------------------------------------------------------------ */

function abilitiesPanel(ch) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Abilities'));
  panel.append(el('h3', {}, 'Ability scores'));

  const method = ch.abilityMethod || 'pointbuy';
  const methods = el('div', { class: 'btnrow', style: 'margin-bottom:14px' });
  for (const [key, label] of Object.entries({
    pointbuy: 'Point buy', array: 'Standard array', roll: 'Roll 4d6', manual: 'Manual',
  })) {
    methods.append(el('button', {
      class: `act ${method === key ? '' : 'ghost'} small`,
      onClick: () => update({ abilityMethod: key }),
    }, label));
  }
  panel.append(methods);

  if (method === 'pointbuy') {
    const { spent, over, outOfRange } = pointBuySpend(ch.abilities);
    panel.append(el('p', { class: 'mono', style: `color:${over ? 'var(--bad)' : 'var(--muted)'}` },
      `${spent} / ${POINT_BUY_BUDGET} points spent${over ? ' - over budget' : ''}`));
    if (outOfRange.length) {
      // Scores that predate enforcement (rolled, imported, manual). Named,
      // not silently priced at zero - and never auto-rewritten.
      panel.append(el('p', { class: 'mono', style: 'color:var(--warn);font-size:12px' },
        `Outside point buy's 8-15: ${outOfRange.map((a) => a.toUpperCase())
          .join(', ')} - bring them into range, or Manual keeps them.`));
    }
  }

  if (method === 'array') {
    panel.append(el('p', { class: 'muted' },
      `Assign ${STANDARD_ARRAY.join(', ')} across the six abilities.`));
    panel.append(el('div', { class: 'btnrow', style: 'margin-bottom:10px' },
      el('button', {
        class: 'act ghost small',
        title: '15 to Strength down through 8 to Charisma - a starting point',
        onClick: () => update((c) => {
          ABILITIES.forEach((a, i) => { c.abilities[a] = STANDARD_ARRAY[i]; });
          return c;
        }),
      }, 'Assign in order')));
  }

  if (method === 'roll') {
    panel.append(el('button', {
      class: 'act ghost small', style: 'margin-bottom:12px',
      onClick: () => {
        const rolls = rollAbilityScores();
        toast(`Rolled: ${rolls.map((r) => r.total).join(', ')}`);
        update((c) => {
          ABILITIES.forEach((a, i) => { c.abilities[a] = rolls[i].total; });
          return c;
        });
      },
    }, 'Roll 4d6 drop lowest'));
  }

  const grid = el('div', { class: 'grid stats' });
  const assign = method === 'array' ? arrayAssignment(ch.abilities) : null;
  for (const ab of ABILITIES) {
    const score = ch.abilities?.[ab] ?? 10;
    // Everything on top of the score itself: background, feats, by hand.
    const total = getState().derived?.abilities?.[ab] ?? score;
    const bonus = total - score;
    const cell = el('div', { class: 'stat' });
    cell.append(el('div', { class: 'k' }, ABILITY_NAMES[ab]));

    if (method === 'array') {
      // The array is a multiset: each value assignable once. The select
      // offers only what remains (plus the current value), so duplicates
      // cannot be CREATED here - pre-existing ones show red, never
      // auto-rewritten.
      const sel = el('select', {
        'aria-label': `${ABILITY_NAMES[ab]} assigned value`,
        style: 'font-family:var(--display);font-size:20px;text-align:center;'
          + 'padding:4px;width:100%',
      });
      const offered = [...new Set([score, ...assign.remaining])]
        .sort((a, b) => b - a);
      for (const v of offered) {
        sel.append(el('option', { value: String(v), selected: v === score },
          String(v)));
      }
      if (assign.duplicates.includes(ab) || assign.unassigned.includes(ab)) {
        sel.style.color = 'var(--bad)';
        sel.title = 'Not available from the standard array';
      }
      sel.addEventListener('change', () => {
        update((c) => { c.abilities[ab] = Number(sel.value); return c; });
      });
      cell.append(sel);
    } else {
      const isPB = method === 'pointbuy';
      cell.append(el('input', {
        type: 'number', min: isPB ? '8' : '1', max: isPB ? '15' : '30',
        value: String(score),
        'aria-label': `${ABILITY_NAMES[ab]} score`,
        style: 'font-family:var(--display);font-size:22px;text-align:center;padding:4px',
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
          v = Math.max(1, Math.min(30, v));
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
  panel.append(el('label', { class: 'field' },
    'Other bonuses, on top of your background and feats (comma list, e.g. dex+2, con+1)'));
  panel.append(el('input', {
    type: 'text',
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
  const box = field(c.name, picker(
    // What a score is today helps in choosing, and misleads once chosen.
    c.options.map((o) => ({ id: o.key,
      name: o.note && o.key !== c.value ? `${o.label} (${o.note})` : o.label })),
    c.value, (v) => update((next) => answer(next, c, v)), 'Not chosen yet',
  ), c.key);
  box.querySelector('select').setAttribute('aria-label', c.name);
  if (c.problem) {
    box.append(el('p', { class: 'mono', style: 'color:var(--warn);font-size:12px;margin:4px 0 0' },
      c.problem));
  }
  if (c.clear) {
    box.append(el('button', { class: 'act ghost small', style: 'margin-top:6px',
      onClick: () => update({ abilityBonuses: {} }) }, 'Clear the typed bonuses'));
  }
  return box;
}

/**
 * Written down by setChoice, as Play does it: a pick a rest can change goes
 * with the stances, and one that is part of who they are does not.
 */
function answer(next, c, v) {
  setChoice(next, c, v || '');
  if (c.panel !== 'feats') return next;
  next.choices = { ...(next.choices || {}) };
  // Another feat asks other questions, and another spell list has other spells.
  if (c.feat) forget(next.choices, c.key);
  if (c.key.endsWith(':list')) {
    for (const part of ['cantrip-1', 'cantrip-2', 'spell']) {
      delete next.choices[`${c.parent}:${part}`];
    }
  }
  return next;
}

function featsPanel() {
  const { derived, compendium } = getState();
  const all = (derived?.choices || []).filter((c) => c.panel === 'feats');
  if (!all.length) return null;
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Feats'));
  panel.append(el('h3', {}, 'What your background and levels give'));

  const old = fileFeats();
  if (old) panel.append(old);
  const byId = new Map((compendium.feats || []).map((f) => [f.id, f]));
  const parts = (key) => all.filter((c) => c.parent === key);
  for (const c of all.filter((x) => !x.parent)) {
    const box = el('div', { style: 'padding:10px 0;border-bottom:1px solid var(--etch)' });
    const grid = el('div', { class: 'grid two' });
    grid.append(c.feat ? featField(c) : choiceField(c));
    for (const p of parts(c.key)) grid.append(choiceField(p));
    box.append(grid);
    const feat = c.feat && byId.get(c.value);
    if (feat) box.append(featText(feat));
    if (c.feat && !c.value && c.blocked.length) {
      box.append(el('p', { class: 'muted', style: 'font-size:12px;margin:6px 0 0' },
        `Not open to you here: ${notOpen(c.blocked, compendium.feats)}.`));
    }
    panel.append(box);
  }
  // Questions left by a feat written into the old list by hand.
  const loose = all.filter((c) => c.parent && !all.some((x) => x.key === c.parent));
  if (loose.length) {
    panel.append(el('div', { class: 'grid two', style: 'padding-top:10px' },
      ...loose.map(choiceField)));
  }
  return panel;
}

/**
 * Feats that came with the hero's file used to be a name and nothing more, so
 * some people typed what they do into the numbers. Nobody can tell which.
 */
function fileFeats() {
  const { character, compendium } = getState();
  const names = [...new Set(character?.feats || [])]
    .map((id) => (compendium.feats || []).find((f) => f.id === id)?.name).filter(Boolean);
  return names.length ? el('p', { class: 'muted', style: 'font-size:13px;margin:0 0 8px' },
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
  const fold = el('details', { class: 'rail-fold', style: 'margin-top:6px' });
  fold.append(el('summary', { style: 'cursor:pointer;font-size:13px' }, `What ${feat.name} does`));
  for (const para of feat.text.split('\n\n')) {
    fold.append(el('p', { style: 'font-size:13px;margin:6px 0' }, para.replaceAll('_', '')));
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
    const { from, to, rows, features } = levelChanges(up.was, derived);
    panel.append(el('h3', {}, `Level ${from} to ${to}`));
    const grid = el('div', { class: 'grid stats' });
    for (const r of rows) {
      grid.append(el('div', { class: 'stat' }, el('div', { class: 'k' }, r.name),
        el('div', { class: 'v' }, r.to), el('div', { class: 'sub' }, `was ${r.from}`)));
    }
    panel.append(grid);
    if (features.length) {
      panel.append(el('div', { class: 'eyebrow', style: 'margin:12px 0 4px' }, 'New features'));
      for (const f of features) {
        const fold = el('details', { class: 'rail-fold' });
        fold.append(el('summary', { style: 'cursor:pointer;font-size:14px;padding:4px 0' },
          `${f.name} (${f.origin})`));
        fold.append(el('p', { style: 'font-size:13px;margin:4px 0 8px;white-space:pre-wrap' },
          f.text.replace(/\*\*|_/g, '')));
        panel.append(fold);
      }
    }
    panel.append(el('div', { class: 'eyebrow', style: 'margin:12px 0 4px' }, 'Still to choose'));
  }
  const old = fileFeats();
  if (old) panel.append(old);
  if (open.length) {
    panel.append(el('div', { class: 'btnrow' }, ...open.map((q) => el('button', {
      class: 'act ghost small', onClick: () => showQuestion(q.key),
    }, q.text))));
  } else {
    panel.append(el('p', { class: 'muted', style: 'margin:0' }, 'Nothing. This hero is ready.'));
  }
  if (up) {
    panel.append(el('div', { class: 'btnrow', style: 'margin-top:12px' }, el('button', {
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
  const control = at.querySelector('select, input, button') || at;
  control.scrollIntoView({ block: 'center' });
  control.focus({ preventScroll: true });
}

/* ------------------------------------------------------------------ */
/* skills                                                              */
/* ------------------------------------------------------------------ */

function skillsPanel(ch, compendium) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Proficiencies'));
  panel.dataset.choice = 'skills';
  panel.append(el('h3', {}, 'Skills'));

  const cls = (compendium.classes || [])
    .find((c) => c.id === String(ch.classes?.[0]?.class).toLowerCase());
  if (cls?.skillChoices) {
    panel.append(el('p', { class: 'muted' }, cls.skillChoices));
  }

  const chosen = new Set((ch.skills || []).map((s) => s.toLowerCase()));
  const { derived } = getState();

  const grid = el('div', {
    style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:4px',
  });
  for (const [skill, ab] of Object.entries(SKILLS)) {
    const prof = chosen.has(skill);
    const exp = Boolean(derived?.skills?.[skill]?.expertise);
    // A skill that came with a feat is theirs without a tick here.
    const given = !prof && derived?.skills?.[skill]?.proficient;
    const mod = derived?.skills?.[skill]?.mod ?? abilityMod(ch.abilities?.[ab] ?? 10);
    const row = el('label', {
      style: 'display:flex;align-items:center;gap:8px;padding:4px 6px;cursor:pointer',
    });
    row.append(el('input', {
      type: 'checkbox', checked: prof, style: 'width:auto;margin:0',
      onChange: () => update((c) => {
        const set = new Set((c.skills || []).map((s) => s.toLowerCase()));
        if (set.has(skill)) set.delete(skill); else set.add(skill);
        c.skills = [...set];
        // Expertise in a skill they do not have is worth nothing.
        if (!set.has(skill)) c.expertise = (c.expertise || []).filter((s) => s.toLowerCase() !== skill);
        return c;
      }),
    }));
    row.append(el('span', { style: 'flex:1;font-size:14px' }, cap(skill)));
    if (given) row.append(el('span', { class: 'chip ok' }, 'has it'));
    row.append(el('span', { class: 'mono muted', style: 'font-size:11px' },
      `${ab.toUpperCase()} ${sign(mod)}`));
    if (prof || given) {
      row.append(el('button', {
        class: 'act ghost small', style: 'padding:2px 6px;font-size:9px',
        title: 'Toggle expertise',
        onClick: (e) => {
          e.preventDefault();
          update((c) => toggleExpertise(c, skill, exp));
        },
      }, exp ? 'EXP' : '+'));
    }
    grid.append(row);
  }
  panel.append(grid);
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
  const rest = (c.expertise || []).filter((s) => s.toLowerCase() !== skill);
  c.expertise = has ? rest : [...rest, skill];
  return c;
}

/* ------------------------------------------------------------------ */
/* features preview                                                    */
/* ------------------------------------------------------------------ */

function featuresPanel() {
  const { derived } = getState();
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Resolved'));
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
    panel.append(el('div', { class: 'rule' }));
    const list = el('div', { class: 'scroll-x' });
    const table = el('table');
    table.innerHTML = '<tr><th>Level</th><th>Feature</th><th>From</th><th>Mechanics</th></tr>';
    for (const f of derived.features.slice(0, 60)) {
      const mapped = (f.effects || []).filter((e) => e.type !== 'narrative_only').length;
      const tr = el('tr');
      tr.append(el('td', { class: 'mono' }, String(f.level)));
      tr.append(el('td', {}, f.name));
      tr.append(el('td', { class: 'muted', style: 'font-size:13px' }, f.origin));
      tr.append(el('td', {}, mapped
        ? el('span', { class: 'chip ok' }, `${mapped} live`)
        : el('span', { class: 'chip' }, 'text')));
      table.append(tr);
    }
    list.append(table);
    panel.append(list);
  }

  panel.append(el('div', { class: 'btnrow' },
    el('button', { class: 'act', onClick: () => go('sheet') }, 'Open the sheet')));
  return panel;
}

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

function field(label, control, choice = null) {
  const wrap = el('div', choice ? { 'data-choice': choice } : {});
  wrap.append(el('label', { class: 'field' }, label));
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

/** `after` runs once the save has landed and before the page is redrawn. */
async function update(patch, after = null) {
  const next = await saveCharacter(patch);
  after?.();
  draw();
  return next;
}
