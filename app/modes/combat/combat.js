/**
 * Combat mode - full encounter tracker.
 *
 * Tracks the whole initiative order (PCs, allies, enemies), not just your turn.
 * Concentration prompts automatically on damage, death saves are tracked, and
 * homebrew triggers fire here - a natural 1 on any roll made through this
 * screen runs the ingested Fool's Fortune table without anyone remembering to.
 */

import { getState, setState, el, esc, sign, toast, md } from '../../core/store.js';
import { db, compendium } from '../../core/db.js';
import { log } from '../../core/events.js';
import { d20, fmt } from '../../core/dice.js';
import {
  resolveAttack, fireTriggers, rollOnTable, applyDamage, deathSave,
} from '../../core/engine.js';
import { CONDITIONS } from '../../core/rules2024.js';
import { saveCharacter, go } from '../../app.js';
import { actionSheet, sheetPrompt } from '../../ui/kit.js';
import { classOf, crest } from '../../ui/classes.js';

export const title = 'Combat';

let container = null;
let monsters = null;

export async function render(root) {
  container = root;
  draw();
}

const enc = () => getState().encounter;

function newEncounter() {
  return {
    id: `enc-${Date.now().toString(36)}`,
    name: 'Encounter',
    round: 0,
    turn: 0,
    started: false,
    combatants: [],
  };
}

function draw() {
  container.innerHTML = '';
  container.append(controlPanel());
  if (enc()?.combatants.length) container.append(trackerPanel());
  container.append(addPanel());
  const { derived } = getState();
  if (derived) container.append(quickPanel(derived));
}

/* ------------------------------------------------------------------ */

function controlPanel() {
  const e = enc();
  const active = e?.started ? e.combatants[e.turn] : null;
  const panel = el('div', { class: 'panel rivets accent fight-top' });
  const words = el('div', { class: 'fight-now' },
    el('span', { class: 'lvl accent' }, e?.started ? `Round ${e.round}` : 'Encounter'),
    el('h3', {}, active ? `${active.name} to act`
      : e ? 'Who is in this fight?' : 'No encounter running'));
  if (active && e.combatants.length > 1) {
    const next = e.combatants[(e.turn + 1) % e.combatants.length];
    words.append(el('p', { class: 'fight-next' }, `Then ${next.name}`));
  }
  panel.append(words);

  const row = el('div', { class: 'btnrow' });
  if (!e) {
    row.append(el('button', {
      class: 'act', onClick: () => { setState({ encounter: newEncounter() }); draw(); },
    }, 'New encounter'));
  } else {
    if (!e.started) {
      row.append(el('button', {
        class: 'act', disabled: !e.combatants.length, onClick: startEncounter,
      }, 'Roll initiative & start'));
    } else {
      row.append(el('button', { class: 'act', onClick: nextTurn }, 'Next turn'));
    }
    row.append(el('button', { class: 'act ghost', onClick: endEncounter }, 'End encounter'));
  }
  panel.append(row);
  return panel;
}

async function startEncounter() {
  const e = { ...enc() };
  for (const c of e.combatants) {
    if (c.initiative === null || c.initiative === undefined) {
      const r = d20({ mod: c.initiativeMod || 0 });
      c.initiative = r.total;
    }
  }
  e.combatants.sort((a, b) => b.initiative - a.initiative);
  e.started = true;
  e.round = 1;
  e.turn = 0;
  setState({ encounter: e });
  await log('encounter_start', {
    name: e.name, combatants: e.combatants.map((c) => c.name),
  });
  toast(`Initiative: ${e.combatants.map((c) => `${c.name} ${c.initiative}`).join(', ')}`);
  draw();
}

async function nextTurn() {
  const e = { ...enc() };
  e.turn += 1;
  if (e.turn >= e.combatants.length) { e.turn = 0; e.round += 1; }
  // Tick down timed conditions at the top of each combatant's turn.
  const active = e.combatants[e.turn];
  if (active?.conditions?.length) {
    active.conditions = active.conditions
      .map((c) => (typeof c === 'string' ? { name: c, rounds: null } : c))
      .map((c) => (c.rounds ? { ...c, rounds: c.rounds - 1 } : c))
      .filter((c) => c.rounds === null || c.rounds > 0);
  }
  setState({ encounter: e });
  draw();
}

async function endEncounter() {
  const e = enc();
  const up = (side) => e.combatants.filter((c) => c.side === side && c.hp > 0).length;
  const had = (side) => e.combatants.some((c) => c.side === side);
  let outcome = 'ended';
  if (had('enemy') && !up('enemy')) outcome = 'won';
  else if (had('pc') && !up('pc')) outcome = 'lost';
  if (e.started) await log('encounter_end', {
    name: e.name, rounds: e.round, outcome, standing: up('enemy'),
    survivors: e.combatants.filter((c) => c.hp > 0).map((c) => c.name),
  });
  setState({ encounter: null });
  toast(e.started ? 'Encounter ended and logged' : 'Encounter cleared', 'ok');
  draw();
}

/* ------------------------------------------------------------------ */

/** A bar and its numbers: green, amber from half, red from a quarter. */
function life(c) {
  const left = c.hpMax ? Math.max(0, Math.min(1, c.hp / c.hpMax)) : 0;
  const bar = el('span', { class: `life-bar${left <= 0.25 ? ' is-bad' : left <= 0.5 ? ' is-warn' : ''}`,
    'aria-hidden': 'true' }, el('span', {}));
  bar.firstChild.style.width = `${(left * 100).toFixed(1)}%`;
  return el('div', { class: 'life' }, bar, el('span', { class: 'life-said' },
    el('strong', {}, `${c.hp}/${c.hpMax}`), c.temp ? ` +${c.temp}` : '',
    c.hp <= 0 ? ' Down' : ''));
}

function trackerPanel() {
  const e = enc();
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Initiative'));
  const list = el('ol', { class: 'fighters' });

  for (const [i, c] of e.combatants.entries()) {
    const isActive = e.started && i === e.turn;
    // A hero stands in their own colours; everybody else in the page's.
    const { characters, character } = getState();
    const hero = c.characterId && [character, ...(characters || [])].find((x) => x?.id === c.characterId);
    const look = hero ? classOf(hero) : null;

    const amount = el('input', { type: 'number', value: '', placeholder: '0', 'aria-label': `Hit points for ${c.name}` });
    list.append(el('li', {
      class: `fighter class-card${isActive ? ' is-now' : ''}${c.hp <= 0 ? ' is-down' : ''}${c.side === 'pc' ? ' is-hero' : ''}`,
      ...(look ? { 'data-class': look } : {}), ...(isActive ? { 'aria-current': 'true' } : {}),
    },
    el('span', { class: 'fighter-at', title: 'Initiative' }, c.initiative ?? '-'),
    look ? crest(look, { size: 38 }) : null,
    el('div', { class: 'fighter-who' },
      el('strong', { class: 'fighter-name' }, c.name),
      isActive ? el('span', { class: 'fighter-now' }, 'Acting now') : null,
      el('span', { class: 'fighter-ac' }, `AC ${c.ac}`),
      life(c),
      c.concentrating || c.conditions?.length ? el('div', { class: 'fighter-marks' },
        c.concentrating ? el('span', { class: 'chip accent' }, `Concentrating: ${c.concentrating}`) : null,
        (c.conditions || []).map((cond) => el('span', { class: 'chip bad' },
          cond.rounds ? `${cond.name} ${cond.rounds}r` : cond.name || cond))) : null),
    el('div', { class: 'fighter-hands' }, amount,
      el('button', {
        class: 'act dark small', 'aria-label': `Hit ${c.name}`, onClick: () => damageCombatant(i, -Math.abs(+amount.value || 0)),
      }, 'Hit'),
      el('button', {
        class: 'act ghost small', 'aria-label': `Heal ${c.name}`, onClick: () => damageCombatant(i, Math.abs(+amount.value || 0)),
      }, 'Heal'),
      el('button', {
        class: 'act ghost small', 'aria-label': `More for ${c.name}`, onClick: () => editCombatant(i),
      }, '...'))));
  }
  panel.append(list);
  return panel;
}

async function damageCombatant(index, delta) {
  if (!delta) return;
  const e = { ...enc() };
  const c = { ...e.combatants[index] };

  const res = applyDamage(c, delta, { name: c.name });
  c.hp = res.hp;
  c.temp = res.temp;
  e.combatants[index] = c;
  setState({ encounter: e });

  if (delta < 0) {
    // An enemy losing HP is damage WE dealt; a PC losing HP is damage taken.
    await log(c.side === 'pc' ? 'damage_taken' : 'damage_dealt',
      { target: c.name, amount: -delta });
    if (res.downed) {
      // At 0 HP concentration simply ends - no save, and no second toast
      // overwriting the one that mattered.
      c.concentrating = null;
      if (c.side === 'pc') await log('downed', { name: c.name });
      else await log('kill', { target: c.name });
      toast(`${c.name} is down`, c.side === 'pc' ? 'bad' : 'ok');
    } else if (res.concentrationDc) {
      toast(`${c.name} must make a DC ${res.concentrationDc} Constitution save `
        + `or lose ${c.concentrating}`, 'warn');
    }
  } else {
    await log('healed', { target: c.name, amount: delta });
  }

  // Keep a PC combatant and the real character sheet in sync.
  if (c.characterId) {
    const { character } = getState();
    if (character?.id === c.characterId) {
      await saveCharacter((ch) => {
        ch.hp = { ...ch.hp, current: c.hp, temp: c.temp || 0 };
        return ch;
      });
    }
  }
  draw();
}

async function editCombatant(index) {
  const e = { ...enc() };
  const c = e.combatants[index];
  // Was a numbered window.prompt menu - untappable on a phone and
  // invisible to the UI tests. The action sheet is both.
  const choice = await actionSheet({
    title: c.name,
    actions: [
      { id: 'condition', label: 'Add condition' },
      { id: 'clear', label: 'Clear conditions' },
      { id: 'conc', label: 'Set concentration' },
      { id: 'death', label: 'Death save' },
      { id: 'remove', label: 'Remove from encounter' },
    ],
  });
  if (!choice) return;
  if (choice === 'condition') {
    const name = await actionSheet({
      title: 'Condition',
      actions: CONDITIONS.map((n) => ({ id: n, label: n })),
    });
    if (!name) return;
    const roundsStr = await sheetPrompt({
      title: name, type: 'number',
      label: 'Lasts how many rounds? (blank = until removed)',
    });
    if (roundsStr === null) return;
    const rounds = parseInt(roundsStr, 10);
    c.conditions = [...(c.conditions || []),
      { name, rounds: Number.isFinite(rounds) ? rounds : null }];
    log('condition_gained', { target: c.name, condition: name });
  } else if (choice === 'clear') {
    c.conditions = [];
  } else if (choice === 'conc') {
    const what = await sheetPrompt({
      title: 'Concentration',
      label: 'Concentrating on what? (blank to clear)',
      value: c.concentrating || '',
    });
    if (what === null) return;
    c.concentrating = what || null;
  } else if (choice === 'death') {
    const res = deathSave();
    for (const ev of res.events) log(ev.type, { ...ev.payload, name: c.name });
    toast(`${c.name} death save: ${res.roll.nat} - ${res.outcome}`,
      res.successes ? 'ok' : 'bad');
  } else if (choice === 'remove') {
    e.combatants.splice(index, 1);
    if (e.turn >= e.combatants.length) e.turn = 0;
  }
  setState({ encounter: e });
  draw();
}

/* ------------------------------------------------------------------ */

function addPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('h3', {}, 'Add combatants'));

  const row = el('div', { class: 'btnrow' });
  const { character, derived } = getState();
  if (derived) {
    row.append(el('button', {
      class: 'act', onClick: () => addCombatant({
        name: character.name, side: 'pc', ac: derived.ac,
        hp: derived.hp.current, hpMax: derived.hp.max, temp: derived.hp.temp,
        initiativeMod: derived.initiative, characterId: character.id,
      }),
    }, `Add ${character.name}`));
  }
  row.append(el('button', { class: 'act ghost', onClick: addCustom }, 'Custom combatant'));
  row.append(el('button', { class: 'act ghost', onClick: addFromMonsters }, 'From SRD monsters'));
  panel.append(row);

  const search = el('input', {
    type: 'text', placeholder: 'Search 330 SRD monsters, then press Enter',
    'aria-label': 'Search monsters', class: 'gap-above',
  });
  search.addEventListener('keydown', async (ev) => {
    if (ev.key !== 'Enter') return;
    monsters = monsters || await compendium('monsters');
    const q = search.value.trim().toLowerCase();
    const hits = monsters.filter((m) => m.name.toLowerCase().includes(q)).slice(0, 8);
    if (!hits.length) return toast('No monster matched', 'bad');
    const list = el('div', { class: 'btnrow' });
    for (const m of hits) {
      list.append(el('button', {
        class: 'act ghost small',
        onClick: () => addCombatant({
          name: m.name, side: 'enemy', ac: m.ac || 10,
          hp: m.hp || 10, hpMax: m.hp || 10,
          initiativeMod: m.initiative ?? (m.abilities?.dex?.mod || 0),
          monsterId: m.id,
        }),
      }, m.name, el('small', { class: 'hit-facts' }, ` CR ${m.crText || m.cr}, AC ${m.ac}, ${m.hp} HP`)));
    }
    const old = panel.querySelector('.hits');
    if (old) old.remove();
    list.className = 'btnrow hits gap-above';
    panel.append(list);
  });
  panel.append(search);
  return panel;
}

async function addFromMonsters() {
  monsters = monsters || await compendium('monsters');
  toast(`${monsters.length} SRD monsters loaded - search below`);
}

function addCustom() {
  const name = prompt('Name?', 'Bandit');
  if (!name) return;
  const hp = parseInt(prompt('Hit points?', '11'), 10) || 1;
  const ac = parseInt(prompt('AC?', '12'), 10) || 10;
  addCombatant({ name, side: 'enemy', ac, hp, hpMax: hp, initiativeMod: 0 });
}

function addCombatant(spec) {
  const e = enc() || newEncounter();
  e.combatants = [...e.combatants, {
    id: `c-${Date.now().toString(36)}-${e.combatants.length}`,
    initiative: null, conditions: [], concentrating: null, temp: 0, ...spec,
  }];
  setState({ encounter: { ...e } });
  draw();
}

/* ------------------------------------------------------------------ */

/** Your character's own options, rolled from inside combat so they log. */
function quickPanel(d) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Your turn'));
  panel.append(el('h3', {}, d.name));

  const atk = el('div', { class: 'btnrow' });
  for (const a of d.attacks) {
    atk.append(el('button', {
      class: 'act ghost small', onClick: () => rollAttack(a, d),
    }, `${a.name} ${sign(a.attackBonus)}`));
  }
  panel.append(atk);

  if (d.actions.length) {
    panel.append(el('div', { class: 'eyebrow act-head' },
      'Feature actions'));
    const acts = el('div', { class: 'btnrow' });
    for (const a of d.actions) {
      const label = `${a.name}${a.cost ? ` (${a.cost.amount} ${a.cost.resource})` : ''}`;
      acts.append(el('button', {
        class: 'act ghost small', title: a.text || '',
        onClick: () => useAction(a, d),
      }, label));
    }
    panel.append(acts);
  }

  if (d.toggles.length) {
    panel.append(el('div', { class: 'eyebrow act-head' }, 'Stances'));
    for (const t of d.toggles) {
      const active = d.toggleState[t.key] ?? t.default;
      panel.append(el('div', { class: 'stance' }, el('h4', {}, t.name),
        el('div', { class: 'joined', role: 'group', 'aria-label': t.name },
          (t.options || []).map((o) => el('button', {
            type: 'button', 'aria-pressed': String(active === o.key),
            onClick: async () => {
              await saveCharacter((c) => {
                c.toggles = { ...(c.toggles || {}), [t.key]: o.key };
                return c;
              });
              toast(`${t.name}: ${o.label}`);
              draw();
            },
          }, o.label)))));
    }
  }

  if (d.rollTables.length) {
    panel.append(el('div', { class: 'eyebrow act-head' },
      'Homebrew tables'));
    const tabs = el('div', { class: 'btnrow' });
    for (const t of d.rollTables) {
      tabs.append(el('button', {
        class: 'act ghost small', onClick: () => rollTable(t),
      }, `Roll ${t.name} (${t.die})`));
    }
    panel.append(tabs);
  }
  return panel;
}

async function rollAttack(a, d) {
  const res = resolveAttack(a, { attackerName: d.name });
  for (const ev of res.events) await log(ev.type, ev.payload);
  toast(`${a.name}: ${fmt(res.roll)} to hit · ${res.total} damage`
    + `${res.crit ? ' (CRIT)' : ''}`, res.crit ? 'ok' : 'info');
  if (res.fumble) await runTriggers(d, res.roll.nat);
}

/** Fire any homebrew nat-roll trigger that matches, and surface the results. */
export async function runTriggers(d, nat) {
  const { fired, events } = fireTriggers(d, nat);
  for (const ev of events) await log(ev.type, ev.payload);
  for (const f of fired) {
    if (f.unmapped) { toast(`${f.trigger.from} triggered (no table mapped)`, 'warn'); continue; }
    toast(`${f.table.name} (${f.n}): ${f.entry?.text}`, 'ok');
  }
  return fired;
}

async function rollTable(table, from = null) {
  const res = rollOnTable({ ...table, from: from || table.from });
  for (const ev of res.events) await log(ev.type, ev.payload);
  toast(`${table.name} (${res.n}): ${res.entry?.text}`, 'ok');
}

async function useAction(a, d) {
  if (a.cost?.resource) {
    const res = d.resources.find((r) => r.name === a.cost.resource);
    if (res && res.current < a.cost.amount) {
      return toast(`Not enough ${a.cost.resource}`, 'bad');
    }
    if (res) {
      await saveCharacter((c) => {
        const state = { ...(c.resourceState || {}) };
        state[res.name] = (state[res.name] ?? res.max) - a.cost.amount;
        c.resourceState = state;
        return c;
      });
      await log('resource_spent', { resource: a.cost.resource, amount: a.cost.amount });
    }
  }
  await log('homebrew_trigger', { feature: a.name, result: 'used' });
  toast(`${a.name} used${a.save ? ` - ${a.save.ability.toUpperCase()} save vs DC ${d.spellcasting?.saveDc ?? '?'}` : ''}`);
  draw();
  return null;
}
