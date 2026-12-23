/**
 * WORLD - the prep lens.
 *
 * Everything the DM reaches for between scenes: the bestiary, the encounter
 * budgeter, treasure, the improvisation generators and the rules reference,
 * behind one row of sub-tabs. Nothing here is live state; it is the workshop,
 * so nothing a player does redraws it - a half-typed monster search surviving
 * a die roll matters more than freshness.
 *
 * Each searchable panel owns its own search string. They used to share one,
 * which meant typing "dragon" in the bestiary silently pre-filtered the
 * encounter picker.
 */

import { getState, setState, el, md, sign, toast } from '../../core/store.js';
import { encounterBudget, CR_XP, ABILITIES } from '../../core/rules2024.js';
import { go, saveCharacter } from '../../app.js';
import { tabs, field } from '../../ui/kit.js';
import { addMonsters, bringToFight, budgetGauge } from './runner.js';
import { derive } from '../../core/derive.js';
import { lootPanel, improvPanel } from './panels.js';
import { readShops, shopsPanel } from './shops.js';
import * as session from '../../core/session.js';

let sub = 'bestiary';
// partyLevels null: nobody has typed any, so it is the party's own.
let build = { partyLevels: null, difficulty: 'moderate', picks: [] };
const searches = { picker: '', bestiary: '', reference: '' };
// Loot and generator state: scratch, kept across tab switches so a DM does
// not lose a hoard they liked by glancing at the bestiary.
const loot = { cr: 5, seed: 1, individual: false, result: null };
const improv = { seed: 1, level: 3, terrain: 'forest', result: null };

let box = null;
let ctx = null;

export function render(root, context) {
  box = root;
  ctx = context;
  draw();
  if (sub === 'shops') readShops().then(() => { if (sub === 'shops') draw(); }, () => {});
}

function draw() {
  box.innerHTML = '';
  const bar = el('div', { class: 'world-bar' });
  bar.append(tabs({
    items: Object.entries({
      bestiary: 'Bestiary', encounter: 'Encounter builder', loot: 'Treasure', shops: 'Shops',
      improv: 'Improvise', reference: 'Rules reference',
    }).map(([id, label]) => ({ id, label })),
    active: sub,
    onSelect: async (id) => {
      sub = id;
      if (id === 'shops') await readShops().catch((err) => toast(String(err.message || err), 'bad'));
      if (sub === id) draw();
    },
  }));
  box.append(bar);

  if (sub === 'bestiary') {
    box.append(bestiaryPanel());
  } else if (sub === 'encounter') {
    box.append(el('div', { class: 'desk-pair is-even builder-pair' }, pickerPanel(), budgetPanel()));
  } else if (sub === 'loot') {
    box.append(lootPanel({
      tables: ctx.tables, magicItems: ctx.magicItems, loot,
      redraw: draw, saveCharacter,
    }));
  } else if (sub === 'shops') {
    box.append(shopsPanel(draw));
  } else if (sub === 'improv') {
    box.append(improvPanel({
      tables: ctx.tables, monsters: ctx.monsters, improv, redraw: draw,
      sendToFight: async (entry) => {
        const m = ctx.monsters.find((x) => x.id === entry.id);
        if (!m || !await bringToFight(() => addMonsters(m, entry.count))) return;
        toast(`${entry.count} x ${m.name} added to the fight`, 'ok');
        ctx.goToLens('stage');
      },
    }));
  } else {
    box.append(referencePanel());
  }
}

/* ------------------------------------------------------------------ */

/** What was typed, or the party there is, or four of level three. */
function levels() {
  if (build.partyLevels) return build.partyLevels;
  const own = (getState().characters || []).map((c) => derive(c, ctx.sources()).level).filter(Boolean);
  return own.length ? own : [3, 3, 3, 3];
}

function budgetPanel() {
  const party_ = levels();
  const budget = encounterBudget(party_, build.difficulty);
  const spent = build.picks.reduce(
    (n, p) => n + (CR_XP[p.cr] || p.xp || 0) * p.count, 0,
  );
  const ratio = budget ? spent / budget : 0;

  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Budget'));

  const row = el('div', { class: 'grid two' });
  const party = el('input', {
    type: 'text', value: party_.join(', '), 'data-keep': 'party-levels',
    onChange: (e) => {
      build.partyLevels = e.target.value.split(/[, ]+/)
        .map((n) => parseInt(n, 10)).filter(Number.isFinite);
      draw();
    },
  });
  const diff = el('select', {
    onChange: (e) => { build.difficulty = e.target.value; draw(); },
  });
  for (const d of ['low', 'moderate', 'high']) {
    diff.append(el('option', { value: d, selected: d === build.difficulty },
      d[0].toUpperCase() + d.slice(1)));
  }
  row.append(field('Party levels', party), field('Difficulty', diff));
  panel.append(row);

  const stats = el('div', { class: 'grid stats budget-now' });
  const add = (k, v, sub_) => {
    const c = el('div', { class: 'stat' });
    c.append(el('div', { class: 'k' }, k));
    c.append(el('div', { class: 'v' }, String(v)));
    if (sub_) c.append(el('div', { class: 'sub' }, sub_));
    stats.append(c);
  };
  add('Budget XP', budget.toLocaleString());
  add('Used XP', spent.toLocaleString(),
    `${Math.round(ratio * 100)}% of budget`);
  add('Monsters', build.picks.reduce((n, p) => n + p.count, 0));
  add('Party', party_.length, `avg level ${
    Math.round(party_.reduce((a, b) => a + b, 0) / (party_.length || 1))
  }`);
  panel.append(stats);

  panel.append(budgetGauge({ id: 'world-difficulty', levels: party_, xp: spent }));

  if (build.picks.length) {
    panel.append(el('div', { class: 'rule' }));
    for (const [i, p] of build.picks.entries()) {
      const line = el('div', { class: 'desk-row' });
      line.append(el('strong', { class: 'grow' }, p.name));
      line.append(el('span', { class: 'mono muted' },
        `CR ${p.crText} · ${(CR_XP[p.cr] || 0).toLocaleString()} XP`));
      line.append(el('button', {
        class: 'act ghost small', 'aria-label': `One fewer ${p.name}`, onClick: () => { p.count -= 1; if (p.count <= 0) build.picks.splice(i, 1); draw(); },
      }, '-'));
      line.append(el('span', { class: 'mono pick-count' },
        String(p.count)));
      line.append(el('button', {
        class: 'act ghost small', 'aria-label': `One more ${p.name}`, onClick: () => { p.count += 1; draw(); },
      }, '+'));
      panel.append(line);
    }
    // At a table the shared runner IS the fight, so the picks go there and
    // the lens flips to Stage. Solo keeps the old bridge to the Combat mode,
    // which still exists solo.
    const send = session.isOpen()
      ? el('button', {
        class: 'act',
        onClick: async () => {
          // Taken off the list first, so a second tap cannot send them twice.
          const picks = build.picks;
          build.picks = [];
          let sent = 0;
          const there = await bringToFight(() => {
            sent = 0;
            for (const p of picks) {
              const m = ctx.monsters.find((x) => x.id === p.id);
              if (m) { addMonsters(m, p.count); sent += p.count; }
            }
          });
          if (!there) { build.picks = [...picks, ...build.picks]; draw(); return; }
          toast(`${sent} ${sent === 1 ? 'creature' : 'creatures'} added to the fight`, 'ok');
          ctx.goToLens('stage');
        },
      }, 'Send to the fight')
      : el('button', { class: 'act', onClick: pushToCombat }, 'Send to Combat tracker');
    panel.append(el('div', { class: 'btnrow' },
      send,
      el('button', {
        class: 'act ghost', onClick: () => { build.picks = []; draw(); },
      }, 'Clear')));
  }
  return panel;
}

function pushToCombat() {
  const combatants = [];
  for (const p of build.picks) {
    const m = ctx.monsters.find((x) => x.id === p.id);
    for (let i = 0; i < p.count; i += 1) {
      combatants.push({
        id: `c-${p.id}-${i}`,
        name: p.count > 1 ? `${p.name} ${i + 1}` : p.name,
        side: 'enemy', ac: m?.ac || 10, hp: m?.hp || 10, hpMax: m?.hp || 10,
        temp: 0, initiative: null, conditions: [], concentrating: null,
        initiativeMod: m?.initiative ?? (m?.abilities?.dex?.mod || 0),
        monsterId: p.id,
      });
    }
  }
  setState({
    encounter: {
      id: `enc-${Date.now().toString(36)}`,
      name: `Encounter (${combatants.length})`,
      round: 0, turn: 0, started: false, combatants,
    },
  });
  toast(`${combatants.length} ${combatants.length === 1 ? 'creature' : 'creatures'} sent to Combat`, 'ok');
  go('combat');
}

/* ------------------------------------------------------------------ */

/** One creature on one line, its numbers in the same places on every line. */
function beastRow(m) {
  return el('div', { class: 'beast-row' }, el('strong', {}, m.name),
    el('span', { class: 'muted beast-kind' }, `${m.size} ${m.type}`),
    el('span', { class: 'mono' }, `CR ${m.crText}`), el('span', { class: 'mono' }, `AC ${m.ac}`),
    el('span', { class: 'mono' }, `${m.hp} HP`));
}

function pickerPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Add monsters'));

  const box_ = el('input', {
    type: 'text', value: searches.picker, 'data-keep': 'picker', class: 'desk-search', 'aria-label': 'Search the monsters',
    placeholder: 'Search by name, type, or CR (e.g. "dragon", "cr 5")',
    onInput: (e) => { searches.picker = e.target.value; renderHits(); },
  });
  panel.append(box_);
  const hits = el('div', {});
  panel.append(hits);

  function renderHits() {
    hits.innerHTML = '';
    const q = searches.picker.trim().toLowerCase();
    const crMatch = /^cr\s*([\d/.]+)$/.exec(q);
    let list;
    if (q.length < 2) {
      // Nothing typed: what a party like this one usually meets.
      const mean = levels().reduce((a, b) => a + b, 0) / levels().length;
      list = ctx.monsters.filter((m) => m.cr >= mean / 4 && m.cr <= mean)
        .sort((a, b) => a.cr - b.cr || a.name.localeCompare(b.name));
      hits.append(el('p', { class: 'muted fine' }, 'Around the party\'s level. Type to search them all.'));
    } else if (crMatch) {
      const [a, b] = crMatch[1].split('/');
      const want = b ? Number(a) / Number(b) : parseFloat(crMatch[1]);
      list = ctx.monsters.filter((m) => m.cr === want);
    } else {
      list = ctx.monsters.filter((m) => m.name.toLowerCase().includes(q)
        || (m.type || '').includes(q));
    }
    if (!list.length) {
      hits.append(el('p', { class: 'muted' }, 'No match.'));
      return;
    }
    for (const m of list.slice(0, q.length < 2 ? 12 : 25)) {
      const row = beastRow(m);
      row.append(el('button', {
        class: 'act small',
        onClick: () => {
          const existing = build.picks.find((p) => p.id === m.id);
          if (existing) existing.count += 1;
          else {
            build.picks.push({
              id: m.id, name: m.name, cr: m.cr, crText: m.crText,
              xp: m.xp, count: 1,
            });
          }
          draw();
        },
      }, 'Add'));
      hits.append(row);
    }
  }
  renderHits();
  return panel;
}

/* ------------------------------------------------------------------ */

function bestiaryPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Bestiary'));
  const box_ = el('input', {
    type: 'text', placeholder: 'Look up a monster, a type, or "cr 5"...',
    value: searches.bestiary, 'data-keep': 'bestiary', class: 'desk-search', 'aria-label': 'Search the bestiary',
    onInput: (e) => { searches.bestiary = e.target.value; renderOut(); },
  });
  panel.append(box_);
  const out = el('div', {});
  panel.append(out);

  // Browse rows, not statblocks: 330 statblocks is fifteen thousand DOM
  // nodes; 30 rows with an Open button is a page.
  const browseRow = (m) => {
    const row = beastRow(m);
    row.append(el('button', {
      class: 'act ghost small',
      onClick: () => {
        searches.bestiary = m.name;
        box_.value = m.name;
        renderOut();
      },
    }, 'Open'));
    return row;
  };

  function renderOut() {
    out.innerHTML = '';
    const q = searches.bestiary.trim().toLowerCase();

    // Empty search used to render NOTHING - "the bestiary starts empty"
    // was on the README's limitation list. Browse by default instead.
    if (q.length < 2) {
      const sorted = [...ctx.monsters]
        .sort((a, b) => (a.cr - b.cr) || a.name.localeCompare(b.name));
      out.append(el('p', { class: 'muted fine' },
        `Showing 30 of ${ctx.monsters.length} — type to narrow, or tap a CR.`));
      const chips = el('div', { class: 'btnrow' });
      for (const cr of ['0', '1/2', '1', '2', '5', '10', '15']) {
        chips.append(el('button', {
          class: 'act ghost small',
          onClick: () => {
            searches.bestiary = `cr ${cr}`;
            box_.value = searches.bestiary;
            renderOut();
          },
        }, `CR ${cr}`));
      }
      out.append(chips);
      for (const m of sorted.slice(0, 30)) out.append(browseRow(m));
      return;
    }

    // "cr 5" browses that challenge rating - same syntax the encounter
    // picker honours.
    const crMatch = /^cr\s*([\d/.]+)$/.exec(q);
    if (crMatch) {
      const [a, b] = crMatch[1].split('/');
      const want = b ? Number(a) / Number(b) : parseFloat(crMatch[1]);
      const list = ctx.monsters.filter((m) => m.cr === want)
        .sort((x, y) => x.name.localeCompare(y.name));
      if (!list.length) {
        out.append(el('p', { class: 'muted' }, 'No match.'));
        return;
      }
      out.append(el('p', { class: 'muted fine' },
        `${list.length} at CR ${crMatch[1]}.`));
      for (const m of list.slice(0, 30)) out.append(browseRow(m));
      return;
    }

    const m = ctx.monsters.find((x) => x.name.toLowerCase() === q)
      || ctx.monsters.find((x) => x.name.toLowerCase().includes(q));
    if (!m) {
      const kind = ctx.monsters.filter((x) => (x.type || '').toLowerCase().includes(q));
      if (!kind.length) { out.append(el('p', { class: 'muted' }, 'No match.')); return; }
      out.append(el('p', { class: 'muted fine' }, `${kind.length} of that kind.`));
      for (const x of kind.slice(0, 40)) out.append(browseRow(x));
      return;
    }
    // One name typed may be six creatures: the others are one press away.
    const others = ctx.monsters.filter((x) => x !== m && x.name.toLowerCase().includes(q));
    if (others.length) {
      out.append(el('div', { class: 'btnrow beast-others' }, el('span', { class: 'muted fine' }, 'Also'),
        ...others.slice(0, 10).map((x) => el('button', { class: 'act ghost small',
          onClick: () => { searches.bestiary = x.name; box_.value = x.name; renderOut(); } }, x.name)),
        others.length > 10 ? el('span', { class: 'muted fine' }, `and ${others.length - 10} more`) : null));
    }
    out.append(statBlock(m));
  }
  renderOut();
  return panel;
}

function statBlock(m) {
  const card = el('div', { class: 'statblock' });
  const heading = el('div', { class: 'statblock-name' });
  heading.append(el('h3', {}, m.name));
  // A DM must always be able to tell their own content from the SRD's.
  if (m.custom) {
    heading.append(el('span', {
      class: 'chip warn',
      title: m.source?.document
        ? `Ingested from ${m.source.document}`
        : 'Added by you, not from the SRD',
    }, 'custom'));
  }
  card.append(heading);
  card.append(el('div', { class: 'muted fine' },
    `${m.size} ${m.type}${m.alignment ? `, ${m.alignment}` : ''}`));

  card.append(el('div', { class: 'mono statblock-line' },
    `AC ${m.ac} · HP ${m.hp}${m.hitDice ? ` (${m.hitDice})` : ''} · `
    + `Speed ${m.speed || '30 ft.'} · CR ${m.crText} (${(m.xp || 0).toLocaleString()} XP)`));

  const grid = el('div', { class: 'grid stats' });
  for (const ab of ABILITIES) {
    const a = m.abilities?.[ab];
    if (!a) continue;
    const c = el('div', { class: 'stat' });
    c.append(el('div', { class: 'k' }, ab.toUpperCase()));
    c.append(el('div', { class: 'v' }, String(a.score)));
    c.append(el('div', { class: 'sub' }, `${sign(a.mod)} / save ${sign(a.save)}`));
    grid.append(c);
  }
  card.append(grid);

  for (const [label, value] of [
    ['Skills', m.skills], ['Senses', m.senses], ['Languages', m.languages],
    ['Resistances', m.resistances], ['Immunities', m.immunities],
    ['Vulnerabilities', m.vulnerabilities], ['Gear', m.gear],
  ]) {
    if (value) {
      card.append(el('p', { class: 'statblock-text' },
        el('strong', {}, `${label}: `), value));
    }
  }

  for (const [label, list] of [
    ['Traits', m.traits], ['Actions', m.actions], ['Bonus Actions', m.bonusActions],
    ['Reactions', m.reactions], ['Legendary Actions', m.legendaryActions],
  ]) {
    if (!list?.length) continue;
    card.append(el('div', { class: 'rule' }));
    card.append(el('div', { class: 'eyebrow' }, label));
    for (const entry of list) {
      const p = el('p', { class: 'statblock-text' });
      p.append(el('strong', { class: 'term' }, `${entry.name}. `));
      p.append(document.createTextNode(entry.text));
      card.append(p);
    }
  }
  if (m.abilitiesPatched) {
    card.append(el('p', { class: 'muted fine' },
      'Ability scores hand-verified: this stat block is malformed upstream in the SRD.'));
  }
  return card;
}

/* ------------------------------------------------------------------ */

function referencePanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Reference'));
  const box_ = el('input', {
    type: 'text', placeholder: 'Search conditions, actions, rules terms...',
    value: searches.reference, 'data-keep': 'reference', class: 'desk-search', 'aria-label': 'Search the rules',
    onInput: (e) => { searches.reference = e.target.value; renderOut(); },
  });
  panel.append(box_);
  const out = el('div', {});
  panel.append(out);

  function renderOut() {
    out.innerHTML = '';
    const q = searches.reference.trim().toLowerCase();
    const list = q.length >= 2
      ? ctx.glossary.filter((g) => g.name.toLowerCase().includes(q))
      : ctx.glossary.filter((g) => g.tag === 'Condition');
    out.append(el('p', { class: 'muted fine', role: 'status' }, q.length >= 2
      ? (list.length ? `${list.length} found.` : 'Nothing in the rules by that name.') : `The conditions. Type to search all ${ctx.glossary.length} entries.`));
    if (!list.length) return;
    for (const g of list.slice(0, 30)) {
      const d = el('details', { class: 'rule-row' });
      const s = el('summary', {});
      s.append(el('strong', {}, g.name));
      if (g.tag) s.append(el('span', { class: 'chip' }, g.tag));
      d.append(s);
      d.append(el('div', { class: 'rule-text', html: md(g.text) }));
      out.append(d);
    }
  }
  renderOut();
  return panel;
}

/** Getter for the gym: is anything staged in the builder? */
export function stagedPicks() { return build.picks.length; }
