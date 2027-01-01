/** "Ready", for the player: the sheet that asks what sets it off and what they do, the line while it waits, and the press when the DM says now. */

import { el, getState, toast } from '../core/store.js';
import { logAfter } from '../core/events.js';
import { commandsOf } from '../core/commands.js';
import { readiedIn, readyOf, readyOver, readyWords } from '../core/ready.js';
import { isOn } from '../core/tablerules.js';
import { saveWorked } from '../app.js';
import { askSheet } from './kit.js';
import { usedNow, useUp } from './components/fightside.js';

const put = (c, next) => { for (const k of Object.keys(c)) if (!(k in next)) delete c[k]; Object.assign(c, next); };

async function letGo() {
  let events = [];
  const saved = await saveWorked((c) => { const out = readyOver(c); events = out.events; put(c, out.hero); });
  if (saved) for (const ev of events) await logAfter(ev.type, ev.payload);
  return Boolean(saved);
}

/** Ask for it. `does` is the sheet's `hands`. */
export async function askReady(fight, does, redraw) {
  const { derived: d, characterId } = getState();
  const can = commandsOf(d, does.spells(d)).filter((c) => c.time === 'action' && !c.off && ['attack', 'spell', 'act'].includes(c.kind));
  const form = { when: '', key: can[0]?.key || '', own: '' };
  const said = await askSheet('Ready an action', (done) => {
    const wrong = el('p', { class: 'fine', role: 'alert' });
    const note = el('p', { class: 'fine' });
    const own = el('label', {}, 'What you do', el('input', { type: 'text', maxlength: '120', placeholder: 'I pull the lever', 'data-keep': 'ready:own', onInput: (e) => { form.own = e.target.value; } }));
    const pick = el('select', { 'data-keep': 'ready:what', onChange: (e) => { form.key = e.target.value; show(); } },
      can.map((c) => el('option', { value: c.key }, c.kind === 'spell' ? `Cast ${c.name}` : c.kind === 'attack' ? `Attack with ${c.name}` : c.name)),
      el('option', { value: '' }, 'Move, or something else'));
    const show = () => {
      const c = can.find((x) => x.key === form.key);
      own.hidden = Boolean(c);
      note.textContent = c?.kind === 'spell' ? `You cast ${c.name} now and hold it: ${c.spell.level ? 'its slot is spent at once, and ' : ''}you concentrate on it until it goes off.` : '';
    };
    show();
    return [el('div', { class: 'ready-form' },
      el('label', {}, 'What sets it off', el('input', { type: 'text', maxlength: '120', placeholder: 'the ogre comes through the door', 'data-keep': 'ready:when', onInput: (e) => { form.when = e.target.value; } })),
      el('label', {}, 'Then you', pick), own, note, el('p', { class: 'fine' }, 'It takes your action now and your Reaction when it happens. The DM sees it. It is over when your next turn begins.'), wrong,
      el('button', { type: 'button', class: 'act sheet-act', 'data-keep': 'ready:keep', onClick: () => {
        wrong.textContent = !form.when.trim() ? 'Say what sets it off.' : !form.key && !form.own.trim() ? 'Say what you do.' : '';
        if (!wrong.textContent) done(true);
      } }, 'Ready it'))];
  }, 'Not now');
  if (!said) return;
  const c = can.find((x) => x.key === form.key);
  const ready = readyOf(fight, { when: form.when, what: c?.kind === 'spell' ? `casts ${c.name}` : c?.kind === 'attack' ? `attacks with ${c.name}` : c?.name || form.own, cmd: c?.key });
  if (c?.kind === 'spell') {
    if (!await does.hold(c.spell, ready)) return;
  } else if (!await saveWorked((h) => { put(h, { ...readyOver(h).hero, readied: ready }); })) return;
  await logAfter('readied', { when: ready.when, what: ready.what, ...(c?.kind === 'spell' ? { spell: c.name } : {}) });
  useUp(fight, characterId, 'action');
  redraw();
}

/** The press when it happens. */
async function goOff(r, does, redraw) {
  const { derived: d } = getState();
  if (r.spell) {
    const spell = does.spells(d).find((x) => x.id === r.spell.id) || (getState().compendium?.spells || []).find((x) => x.id === r.spell.id);
    if (!spell) { toast(`${r.spell.name} is not in your book any more`, 'bad'); return; }
    await does.cast(spell, { held: true, level: r.spell.level });
  } else {
    const atk = r.cmd?.startsWith('atk:') && d.attacks.find((a) => `atk:${a.name}` === r.cmd);
    if (!await letGo()) return;
    if (atk) await does.rollAttack(atk, d);
  }
  redraw();
}

/** The row: the button on your turn, or what waits. Null when there is nothing to show. */
export function readyPart(fight, { does, mine, redraw }) {
  const { character } = getState();
  if (!character || !fight?.started || !does?.hold) return null;
  const r = readiedIn(character, fight);
  if (!r) {
    if (!mine || !isOn(getState().tableRules, 'ready', true)) return null;
    const used = usedNow(fight, character.id).has('action');
    return el('button', { type: 'button', class: 'f-link ready-ask', 'data-keep': 'ready:ask', 'aria-haspopup': 'dialog', disabled: used, title: used ? 'Your action is used' : null, 'aria-label': 'Ready an action', onClick: () => askReady(fight, does, redraw) }, 'Ready');
  }
  const gone = el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'ready:drop', onClick: async () => { await letGo(); redraw(); } }, r.lost ? 'Put it away' : 'Let it go');
  if (r.lost) return el('div', { class: 'ready-row', role: 'status' }, el('span', {}, `${r.spell.name} is lost: your Concentration broke.`), gone);
  return el('div', { class: `ready-row${r.now ? ' is-now' : ''}`, role: r.now ? 'alert' : 'status' },
    el('span', {}, el('strong', {}, r.now ? 'Now! ' : 'Ready '), readyWords(r)),
    el('span', { class: 'btnrow' }, r.now ? el('button', { type: 'button', class: 'act', 'data-keep': 'ready:now', onClick: () => goOff(r, does, redraw) },
      r.spell ? `Cast ${r.spell.name}` : r.cmd?.startsWith('atk:') ? `Roll ${r.cmd.slice(4)}` : 'Done') : null, gone));
}
