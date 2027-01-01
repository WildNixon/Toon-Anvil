/**
 * The second press of an attack, on the card of its roll to hit: roll the
 * damage, type what real dice showed, or say that it missed. At a table the
 * DM's screen knows the Armor Class and sends the one word, "Hit" or "Missed"
 * (`hit_told`). Nobody has to wait for it: without it the card asks as before.
 */

import { el, toast } from '../core/store.js';
import { logAfter, query } from '../core/events.js';
import { blowPayload, typedParts } from '../core/twostep.js';
import { subscribe } from '../core/live.js';
import { backAgain } from './components/rollcard.js';

const LISTENS_MS = 3 * 60 * 1000;

/**
 * `blow`: { what, parts, written, at, after }: the name, what it does when it
 * hits, the line that told of the roll (a promise of it), and which of its hits.
 * `after` is what can still be added to a hit: { name, add() }, and add()
 * resolves to { amount, type, source, says } once it is paid for, or to null.
 * The card stays until one of them is pressed. `done(parts or null)` hears it.
 */
export function damageStep(card, { what, parts, written = null, at = 0, crit = false, hero, after = null }, done = null) {
  const own = el('input', { type: 'text', inputmode: 'numeric', maxlength: '3', autocomplete: 'off', placeholder: 'Real dice', 'aria-label': `Damage of ${what}, from real dice` });
  const box = el('div', { class: 'rc-offers rc-damage', role: 'group', 'aria-label': `${what}: the damage` });
  const word = el('div', { class: 'rc-told', role: 'status', hidden: true });
  const added = [];
  let pressed = false;
  let deaf = () => {};
  const end = async (got) => {
    if (pressed) return;
    pressed = true;
    deaf();
    delete card.dataset.asks;
    if (!got) word.remove();
    const total = (got || []).reduce((n, p) => n + p.amount, 0);
    box.replaceWith(el('div', { class: 'rc-extra', role: 'status' }, !got ? 'Missed' : `${total} damage${got.length > 1 ? `: ${got.map((p) => `${p.amount} ${p.type || ''}`.trim() + (p.source ? ` (${p.source})` : '')).join(' + ')}` : got[0]?.type ? `, ${got[0].type}` : ''}${crit ? ', a critical hit' : ''}`));
    done?.(got);
    const line = await written;
    if (line?.id) await logAfter('attack_damage', blowPayload(what, line.id, at, got), { characterId: hero });
  };
  const roll = () => {
    const said = own.value.trim();
    if (said && !/^\d{1,3}$/.test(said)) { toast('The damage is a whole number', 'warn'); own.focus(); return; }
    end(typedParts([...parts, ...added], said ? Number(said) : null));
  };
  own.addEventListener('input', () => { go.textContent = own.value.trim() ? 'That is the damage' : 'Roll the damage'; });
  own.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); roll(); } });
  const go = el('button', { type: 'button', class: 'act', onClick: roll }, 'Roll the damage');
  const no = el('button', { type: 'button', class: 'act ghost', onClick: () => end(null) }, 'It missed');
  const more = after ? el('button', { type: 'button', class: 'act ghost rc-after', onClick: async () => {
    // What is paid for goes with this blow, so the damage waits for the answer.
    more.disabled = true; go.disabled = true; no.disabled = true;
    const got = await after.add().catch((err) => { toast(err.message || String(err), 'bad'); return null; });
    go.disabled = false; no.disabled = false; more.disabled = false;
    if (!got) return;
    added.push(got);
    more.replaceWith(el('span', { class: 'rc-added-on', role: 'status' }, `${got.says} goes with it`));
  } }, after.name) : null;
  box.append(go, own, more || '', no);
  card.dataset.asks = '';
  card.append(word, box);

  /** What the DM's screen said of this roll. The DM may say a moment later that it hits after all. */
  const told = (p) => {
    const on = p.name ? ` ${p.name}` : '';
    word.hidden = false;
    word.className = `rc-told ${p.hit ? 'is-hit' : 'is-miss'}`;
    word.textContent = p.hit ? `Hit${on ? `:${on}` : ''}` : `Missed${on}`;
    no.hidden = p.hit;
    box.hidden = !p.hit;
    if (p.hit) { card.dataset.asks = ''; backAgain(card); } else delete card.dataset.asks;
  };
  const listen = async () => {
    const line = await written;
    if (!line?.id || !line.fightId || pressed) return;
    const mine = [line.id, `${line.id}:${at}`];
    let last = null;
    const read = async () => {
      const [said] = (await query({ type: 'hit_told', limit: 30 }).catch(() => []) || []).filter((ev) => mine.includes(ev.payload?.of)).sort((a, b) => (a.ts < b.ts ? 1 : -1));
      if (!said || said.id === last || pressed) return;
      last = said.id;
      told(said.payload);
    };
    const stop = subscribe(['events'], read);
    const over = setTimeout(stop, LISTENS_MS);
    deaf = () => { clearTimeout(over); stop(); };
    read();
  };
  listen().catch(() => {});
}
