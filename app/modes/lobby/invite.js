/** The code, the link, and the square a phone camera reads: for the Lobby, and for "Get ready" on the DM's screen. */

import { el } from '../../core/store.js';
import { qrSvg } from '../../ui/qr.js';

/** `status` is the open table, as the server tells it (session.current()). */
export function inviteParts(status) {
  const out = [];
  if (status.code) out.push(el('div', { class: 'code big-code' }, status.code));
  // The server reports where it actually bound, port drift and all. The
  // link carries the CODE, which is shoutable by design; the join token
  // never rides in a URL.
  const lan = (status.addresses || []).find((a) => !a.includes('127.0.0.1'));
  if (status.lanHint && lan && status.code) {
    const url = `${lan}/?code=${status.code}`;
    out.push(el('p', { class: 'muted' },
      'Point a phone\'s camera here, or open this address:'));
    out.push(el('input', {
      type: 'text', readonly: true, value: url, class: 'code join-link',
      'aria-label': 'Join link',
      onFocus: (e) => e.target.select(),
    }));
    out.push(el('div', {
      class: 'qr', html: qrSvg(url),
    }));
  } else if (status.lanHint === false) {
    out.push(el('p', { class: 'muted' },
      'This server is bound to this machine only, so phones cannot reach '
      + 'it yet. Restart with "python run.py --lan" to let them in.'));
  }
  return out;
}
