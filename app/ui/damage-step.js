/** The second press of an attack, on the card of its roll to hit: roll the damage, type what real dice showed, or say that it missed. */

import { el, toast } from '../core/store.js';
import { logAfter } from '../core/events.js';
import { blowPayload, typedParts } from '../core/twostep.js';

/**
 * `blow`: { what, parts, written, at }: the name, what it does when it hits,
 * the line that told of the roll (a promise of it), and which of its hits.
 * The card stays until one of them is pressed. `done(parts or null)` hears it.
 */
export function damageStep(card, { what, parts, written = null, at = 0, crit = false, hero }, done = null) {
  const own = el('input', { type: 'text', inputmode: 'numeric', maxlength: '3', autocomplete: 'off', placeholder: 'Real dice', 'aria-label': `Damage of ${what}, from real dice` });
  const box = el('div', { class: 'rc-offers rc-damage', role: 'group', 'aria-label': `${what}: the damage` });
  let pressed = false;
  const end = async (got) => {
    if (pressed) return;
    pressed = true;
    delete card.dataset.asks;
    const total = (got || []).reduce((n, p) => n + p.amount, 0);
    box.replaceWith(el('div', { class: 'rc-extra', role: 'status' }, !got ? 'Missed' : `${total} damage${got.length > 1 ? `: ${got.map((p) => `${p.amount} ${p.type || ''}`.trim() + (p.source ? ` (${p.source})` : '')).join(' + ')}` : got[0]?.type ? `, ${got[0].type}` : ''}${crit ? ', a critical hit' : ''}`));
    done?.(got);
    const line = await written;
    if (line?.id) await logAfter('attack_damage', blowPayload(what, line.id, at, got), { characterId: hero });
  };
  const roll = () => {
    const said = own.value.trim();
    if (said && !/^\d{1,3}$/.test(said)) { toast('The damage is a whole number', 'warn'); own.focus(); return; }
    end(typedParts(parts, said ? Number(said) : null));
  };
  own.addEventListener('input', () => { go.textContent = own.value.trim() ? 'That is the damage' : 'Roll the damage'; });
  own.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); roll(); } });
  const go = el('button', { type: 'button', class: 'act', onClick: roll }, 'Roll the damage');
  box.append(go, own, el('button', { type: 'button', class: 'act ghost', onClick: () => end(null) }, 'It missed'));
  card.dataset.asks = '';
  card.append(box);
}
