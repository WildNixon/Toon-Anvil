/** The spellbook: what is in it, what may still go in, and every spell's own words. */

import { el, md } from '../../core/store.js';
import { compendiumWithCustom } from '../../core/db.js';
import { firstSpells, onLists, spellbookProblems, topSpellLevel } from '../../core/rules2024.js';
import { RECIPES } from '../../core/pregen.js';
import { draw, lazyFold, sheet, update } from './bench.js';

// Homebrew spells ride along: compendiumWithCustom is async, so the pool
// loads once and the panel redraws when it lands. Until then the SRD list
// serves.
let spellPool = null;
let spellSearch = '';
let shelf = { id: null, level: null };      // which level is being looked at, of which hero

/** A spell by its name, with its words one tap away. */
function spellName(s, id, mark = null) {
  if (!s) return el('span', { class: 'pick-what' }, id);
  const about = [s.level ? `level ${s.level}` : 'cantrip', s.school || 'no school', s.concentration && 'concentration',
    s.ritual && 'ritual', s.custom && 'custom', mark].filter(Boolean).join(' · ');
  const fold = lazyFold(`build:spell:${s.id}`, el('span', { class: 'spell-title' }, s.name, el('small', {}, about)), () => [
    el('p', { class: 'fine' }, [s.castingTime, s.range, s.components && `${s.components}${s.material ? ` (${s.material})` : ''}`, s.duration].filter(Boolean).join(' · ')),
    el('div', { html: md(s.text || 'No text came with this spell.') }),
    s.higherLevel ? el('div', { html: md(`_At higher levels:_ ${s.higherLevel}`) }) : null]);
  fold.classList.add('pick-what', 'spell-fold');
  return fold;
}

/**
 * First spells for a hero who has none: those of the ready-made hero of the
 * class, then those the class's own words recommend, up to what is allowed.
 */
export function firstPicks(ch, compendium, spells, book, granted) {
  const cls = (compendium.classes || []).find((c) => c.id === String(ch.classes?.[0]?.class).toLowerCase());
  const recipe = RECIPES.find((r) => r.classId === cls?.id)?.spells;
  const said = firstSpells(cls);
  if (!recipe && !said) return null;
  const byName = (names) => (names || []).map((n) => spells.find((s) => s.name === n)?.id).filter(Boolean);
  const upTo = (have, more, most) => {
    const list = [...have];
    for (const id of more) {
      if (list.length >= most) break;
      const s = spells.find((x) => x.id === id);
      if (s && !list.includes(id) && !granted.has(s.name)) list.push(id);
    }
    return list;
  };
  const { known = [], prepared = [] } = ch.spells || {};
  return { known: upTo(known, [...(recipe?.known || []), ...byName(said?.cantrips)], known.length + Math.max(0, book.budget.cantrips - book.count.cantrips)),
    prepared: upTo(prepared, [...(recipe?.prepared || []), ...byName(said?.prepared)], prepared.length + Math.max(0, book.budget.prepared - book.count.prepared)) };
}

export function spellsPanel(ch, compendium) {
  const { derived } = sheet();
  const spells = spellPool || compendium.spells || [];
  // What a subclass, a lineage or a Book of Shadows brings is on top.
  const granted = new Set((derived?.grantedSpells || []).map((s) => s.name));
  const problems = spellbookProblems(ch, compendium.classes || [], spells, [...granted]);
  const byName = new Map(spells.map((s) => [s.name, s]));
  if (!problems.caster) {
    if (!granted.size) return null;    // nobody who casts nothing sees a spellbook
    // A feat or a species brought these. There is nothing to pick here.
    const given = el('div', { class: 'panel rivets' }, el('h3', {}, 'Spellbook'),
      el('p', {}, [...granted].sort().join(', ')),
      lazyFold('build:given-spells', 'Read them', () => [...granted].sort().map((n) => el('div', { class: 'pick-row' }, spellName(byName.get(n), n)))),
      el('p', { class: 'fine' }, `From ${[...new Set(derived.grantedSpells.map((s) => s.from))].join(' and ')}. `
        + 'Cast them on Play, under Spells. Those of a feat are picked above, under Feats.'));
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

  const picks = firstPicks(ch, compendium, spells, problems, granted);
  const news = picks && [...picks.known.filter((id) => !known.includes(id)), ...picks.prepared.filter((id) => !prepared.includes(id))];
  if (news?.length && !known.length && !prepared.length) {
    panel.append(el('div', { class: 'first-spells' },
      el('p', {}, el('b', {}, 'Good first spells: '), `${news.map((id) => byId.get(id)?.name).join(', ')}.`),
      el('button', { type: 'button', class: 'act small', onClick: () => update((c) => ({ ...c, spells: { ...(c.spells || {}), ...picks } })) },
        'Take these')));
  }

  const chosenRow = (id, isCantrip) => {
    const s = byId.get(id);
    const row = el('div', { class: 'pick-row' });
    row.append(spellName(s, id));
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

  // The picker: class-filtered, by level or by what is typed. The lists come
  // from the check above, so what is offered here is never called off-list there.
  panel.append(el('h4', { class: 'sub-head' }, 'What you can take'));
  const box = el('input', {
    type: 'text', value: spellSearch,
    placeholder: 'Search your class lists... ("bolt", "L2", a school)',
    'aria-label': 'Search spells',
  });
  const shelves = el('div', { class: 'joined shelves', role: 'group', 'aria-label': 'Spell level' });
  const hits = el('div', { class: 'gap-above' });
  panel.append(shelves, el('div', { 'data-reads': '' }, box), hits);
  shelves.dataset.reads = '';

  const mine = spells.filter((s) => onLists(s, s.level === 0 ? problems.cantripLists : problems.spellLists));
  const top = Math.max(0, ...(ch.classes || []).map(topSpellLevel));
  const levels = [...new Set(mine.map((s) => s.level))].filter((n) => (n === 0 ? budget.cantrips > 0 : n <= top)).sort((a, b) => a - b);
  if (shelf.id !== ch.id || !levels.includes(shelf.level)) {
    shelf = { id: ch.id, level: budget.cantrips > count.cantrips && levels.includes(0) ? 0 : levels.at(-1) ?? null };
  }

  const hitRow = (s) => {
    const isCantrip = s.level === 0;
    const have = isCantrip ? known.includes(s.id) : prepared.includes(s.id);
    const full = isCantrip ? count.cantrips >= budget.cantrips
      : count.prepared >= budget.prepared;
    const row = el('div', { class: 'pick-row' });
    row.append(spellName(s, s.id, s.level > top ? `above your level ${top}` : null));
    if (have || granted.has(s.name)) {
      row.append(el('span', { class: 'chip ok' }, have ? 'in the book' : 'always yours'));
      return row;
    }
    const btn = el('button', {
      class: 'act ghost small',
      onClick: () => {
        if (full) return;
        update((c) => {
          const key = isCantrip ? 'known' : 'prepared';
          c.spells = { prepared: [], known: [], ...(c.spells || {}) };
          if (!c.spells[key].includes(s.id)) c.spells[key] = [...c.spells[key], s.id];
          return c;
        });
      },
    }, isCantrip ? 'Learn' : 'Prepare');
    if (full) {
      btn.disabled = true;
      btn.title = 'The budget is spent - Drop something first';
    }
    row.append(btn);
    return row;
  };

  function renderHits() {
    hits.innerHTML = '';
    const q = spellSearch.trim().toLowerCase();
    const typed = q.length >= 2;
    shelves.replaceChildren(...levels.map((n) => el('button', { type: 'button', 'aria-pressed': String(!typed && n === shelf.level),
      'aria-label': n ? `Level ${n} spells` : 'Cantrips',
      onClick: () => { shelf.level = n; spellSearch = ''; draw(); } }, n ? (levels.length > 5 ? String(n) : `Level ${n}`) : 'Cantrips')));
    const lvlMatch = /^l(\d)$/.exec(q);
    const found = !typed ? mine.filter((s) => s.level === shelf.level) : mine.filter((s) => {
      if (lvlMatch) return s.level === Number(lvlMatch[1]);
      return s.name.toLowerCase().includes(q)
        || s.school?.toLowerCase() === q;
    });
    const list = typed ? found.slice(0, 25) : found;
    if (!list.length) {
      hits.append(el('p', { class: 'muted' }, typed ? 'No match on your lists.' : 'Your class has no spells to take yet.'));
      return;
    }
    const left = shelf.level === 0 ? budget.cantrips - count.cantrips : budget.prepared - count.prepared;
    if (!typed) hits.append(el('p', { class: 'fine' }, `${left > 0 ? `${left} still to pick. ` : ''}Tap a name to read it.`));
    hits.append(...list.map(hitRow));
    if (found.length > list.length) hits.append(el('p', { class: 'fine' }, `The first 25 of ${found.length}. Type more to find the rest.`));
  }
  box.addEventListener('input', () => { spellSearch = box.value; renderHits(); });
  renderHits();
  return panel;
}

