/**
 * What a condition does to whoever has it (SRD 5.2.1).
 *
 * derive() asks this once, so that every attack, check, save, speed and
 * initiative follows. What needs somebody's eyes at the table (can you see
 * what you fear?) is applied as it usually is, and the words say when not.
 * Exhaustion is a level and has its own rules: rules2024.js.
 */

const OUT = { idle: true, fails: true, near: 'advantage', far: 'advantage' };

const RULES = {
  Blinded: { attacks: true, near: 'advantage', far: 'advantage', note: 'Checks that need sight fail.' },
  Charmed: { note: 'You cannot attack or harm whoever charmed you.' },
  Deafened: { note: 'Checks that need hearing fail.' },
  Frightened: { attacks: true, checks: true, note: 'Only while you can see what you fear. You cannot move closer to it.' },
  Grappled: { stop: true, note: 'Attacks against anybody but the grappler have disadvantage: choose that before the roll.' },
  Incapacitated: { idle: true },
  Invisible: { attacksUp: true, near: 'disadvantage', far: 'disadvantage', note: 'Not against somebody who can see you.' },
  Paralyzed: { ...OUT, stop: true, crit: true },
  Petrified: { ...OUT, stop: true, stone: true },
  Poisoned: { attacks: true, checks: true },
  Prone: { attacks: true, near: 'advantage', far: 'disadvantage', note: 'You crawl, or spend half your speed to stand up.' },
  Restrained: { attacks: true, dexSave: true, stop: true, near: 'advantage', far: 'advantage' },
  Stunned: { ...OUT },
  Unconscious: { ...OUT, attacks: true, stop: true, crit: true, prone: true, note: 'You are Prone too, and still are when it ends.' },
};

/** How attacks against them go: {near, far} (within 5 feet, and beyond), and whether a near hit is critical. */
export function attacksAgainst(names) {
  const all = (names || []).map((n) => RULES[n]).filter(Boolean);
  const way = (where) => {
    const said = new Set(all.flatMap((r) => [r[where], r.prone && RULES.Prone[where]]).filter(Boolean));
    return said.size > 1 ? '' : [...said][0] || '';
  };
  return { near: way('near'), far: way('far'), crit: all.some((r) => r.crit) };
}

/** The same in words, or ''. */
export function againstWords(names) {
  const { near, far, crit } = attacksAgainst(names);
  const way = near === far ? near && `Attacks against them have ${near}`
    : [near && `Attacks from within 5 feet have ${near}`, far && `${near ? 'from' : 'Attacks from'} farther away ${far}`]
      .filter(Boolean).join(', ');
  return [way, crit && 'a hit from within 5 feet is critical'].filter(Boolean).join('; ');
}

function words(name, r) {
  const down = [r.attacks && 'attacks', r.checks && 'ability checks', r.dexSave && 'Dexterity saves'].filter(Boolean);
  const said = [
    down.length && `Disadvantage on ${down.join(' and ')}`,
    r.attacksUp && 'Advantage on attacks',
    r.idle && 'No actions, bonus actions or reactions',
    r.stop && 'Speed 0',
    r.fails && 'Strength and Dexterity saves fail',
    r.stone && 'Resistance to all damage',
  ].filter(Boolean).map((x) => `${x}.`);
  return { name, text: [...said, r.note].filter(Boolean).join(' ') };
}

/**
 * Every list holds the names of the conditions that do it, for the words
 * beside a roll. `immune` are conditions that cannot touch them.
 */
export function conditionRules(names, immune = []) {
  const no = new Set(immune.map((x) => String(x).toLowerCase()));
  const stone = (names || []).includes('Petrified') && !no.has('petrified');
  const on = [...new Set(names || [])].filter((n) => RULES[n] && !no.has(n.toLowerCase())
    && !(stone && n === 'Poisoned'));
  const those = (key) => on.filter((n) => RULES[n][key]);
  return {
    on, stone,
    attacks: those('attacks'), attacksUp: those('attacksUp'), checks: those('checks'),
    dexSave: those('dexSave'), fails: those('fails'), stop: those('stop'), idle: those('idle'),
    lines: on.map((n) => words(n, RULES[n])),
  };
}
