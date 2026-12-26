/** The skills of a hero, and how likely each is to work out. */

import { cap, el, sign } from '../../core/store.js';
import { setChoice } from '../../core/derive.js';
import { backgroundGifts } from '../../core/feats.js';
import { oddsOf } from '../../core/odds.js';
import { SKILLS, abilityMod } from '../../core/rules2024.js';
import { draw, sheet, update } from './bench.js';

/** Which way the odds are worked out. On the screen only. */
let tilt = 'Normal';

export function skillsPanel(ch, compendium) {
  const panel = el('div', { class: 'panel rivets' });
  panel.dataset.choice = 'skills';
  panel.append(el('h3', {}, 'Skills'));

  const cls = (compendium.classes || [])
    .find((c) => c.id === String(ch.classes?.[0]?.class).toLowerCase());
  if (cls?.skillChoices) {
    panel.append(el('p', { class: 'muted' }, cls.skillChoices));
  }
  const bg = (compendium.backgrounds || []).find((b) => b.id === ch.background);
  const fromBg = backgroundGifts(bg).skills;
  if (fromBg.length) {
    panel.append(el('p', { class: 'muted' }, `${bg.name} gives ${fromBg.join(' and ')}. Pick others for your class.`));
  }
  const species = (compendium.species || []).find((s) => s.id === ch.species)?.name;

  const chosen = new Set((ch.skills || []).map((s) => s.toLowerCase()));
  const { derived } = sheet();
  const named = new Set((derived?.choices || []).filter((c) => c.ticks).map((c) => c.value));

  // The bonus alone says little to somebody new. These are the three the rules name.
  panel.append(el('div', { class: 'odds-how', 'data-reads': '' },
    el('p', { class: 'fine' }, 'How often a roll works out, for a task that is easy (10), medium (15) or hard (20).'),
    el('div', { class: 'joined', role: 'group', 'aria-label': 'Work out the odds with' },
      ['Normal', 'Advantage', 'Disadvantage'].map((w) => el('button', { type: 'button', 'aria-pressed': String(tilt === w),
        onClick: () => { tilt = w; draw(); } }, w)))));
  const mode = { advantage: tilt === 'Advantage', disadvantage: tilt === 'Disadvantage' };

  const grid = el('div', { class: 'skill-picks' });
  for (const [skill, ab] of Object.entries(SKILLS)) {
    const prof = chosen.has(skill);
    const exp = Boolean(derived?.skills?.[skill]?.expertise);
    // A skill that came with the species, the background, a feat or homebrew is theirs without a tick here.
    const from = derived?.skills?.[skill]?.from;
    const given = (!prof && derived?.skills?.[skill]?.proficient) || (species && from === species) || named.has(skill);
    const mod = derived?.skills?.[skill]?.mod ?? abilityMod(ch.abilities?.[ab] ?? 10);
    const row = el('label', { class: `skill-pick${prof || given ? ' is-on' : ''}` });
    row.append(el('input', {
      type: 'checkbox', checked: Boolean(prof || given), disabled: Boolean(given),
      onChange: () => update((c) => {
        const set = new Set((c.skills || []).map((s) => s.toLowerCase()));
        if (set.has(skill)) set.delete(skill); else set.add(skill);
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
    row.append(el('span', { class: 'skill-odds' }, oddsOf(derived?.skills?.[skill] || { mod }, mode)
      .map((o) => el('span', {}, `${o.name} `, el('b', {}, o.text)))));
    if (prof || given) {
      row.append(el('button', {
        class: `act small${exp ? '' : ' ghost'}`, title: 'Expertise', 'aria-pressed': String(exp),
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
  const asked = (sheet().derived?.choices || []).filter((x) => /expertise/.test(x.group || ''));
  const mine = asked.find((x) => (has ? x.value === skill
    : !x.value && x.options.some((o) => o.key === skill)));
  if (mine) return setChoice(c, mine, has ? '' : skill);
  const rest = (c.expertise || []).filter((s) => s.toLowerCase() !== skill);
  c.expertise = has ? rest : [...rest, skill];
  return c;
}
