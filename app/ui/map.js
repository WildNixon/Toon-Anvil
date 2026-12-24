/**
 * The campaign map: an image you hold, pan, zoom and pin.
 *
 * No libraries. A clipping frame holds a transformed layer; the wheel zooms
 * about the cursor, pointer capture drags, and pins are real absolutely-
 * positioned BUTTONS counter-scaled against the zoom so they stay one size -
 * buttons because a pin you can focus, click and read by screen reader is a
 * pin, and a painted dot is not.
 *
 * Pin coordinates are normalized 0..1 so the same record fits any screen.
 * Writes happen on pointerup only - a base64 map record PUT per drag-move
 * would hammer the wire for nothing.
 *
 * Two faces, one component: the Deck mounts it editable; the players' view
 * mounts it read-only over a record the server already redacted (revealed
 * pins only, notes stripped, and a link only to what they may read) -
 * nothing to hide client-side, because the client was never sent it.
 */

import { el, whenTyped, giveBack, bothWordings, settle } from '../core/store.js';
import { db } from '../core/db.js';

export const PIN_KINDS = ['location', 'npc', 'faction', 'quest', 'party'];

const PIN_GLYPH = {
  location: '◆', npc: '●', faction: '▲', quest: '★', party: '⚑',
};

const KIND_WORDS = {
  location: 'Place', npc: 'Person', faction: 'Faction', quest: 'Quest', party: 'The party',
};

/* ---- the picture ---------------------------------------------------- */

// A server sends the record without its picture and says where that is. Each is
// asked for once and kept for every redraw: a src, or the promise of one.
const pictures = new Map();
const KEPT = 6;

/** The src of a map's picture, or a promise of it. */
export function pictureOf(record) {
  const { picture } = record;
  // On this device the record holds it. So does one that names a web address.
  if (record.image || !picture) return record.image || '';
  if (pictures.has(picture.url)) return pictures.get(picture.url);
  const coming = db.picture(picture).then((src) => {
    pictures.set(picture.url, src);
    for (const [url, old] of pictures) {
      if (pictures.size <= KEPT) break;
      if (typeof old !== 'string') continue;
      pictures.delete(url);
      if (old.startsWith('blob:')) URL.revokeObjectURL(old);
    }
    return src;
  }, (err) => { pictures.delete(picture.url); throw err; });
  pictures.set(picture.url, coming);
  return coming;
}

/* ---- what a pin opens ------------------------------------------------ */

const people = new Map();   // the last read of each person a card has named
let cast = null;            // and of everybody the pin editor can offer

async function readCast(campaign) {
  const all = await db.list('npcs');
  cast = all.filter((n) => n.name && !n._error
    && (!n.campaignId || !campaign || n.campaignId === campaign.id))
    .sort((a, b) => a.name.localeCompare(b.name));
  return cast;
}

/** { name, line } of the region or faction a pin opens, or null. */
function placeOf(campaign, { linkKind, linkId }) {
  const list = { region: campaign?.regions, faction: campaign?.factions }[linkKind];
  const it = (list || []).find((x) => x.id === linkId);
  if (!it) return null;
  const n = Number(it.standing) || 0;
  return { name: it.name, line: linkKind === 'region' ? it.terrain
    : `Regard for the party: ${n >= 0 ? '+' : ''}${n}` };
}

// Where each map was left, by the screen that shows it, and which pin was
// open. A redraw builds a new mapView, and one that starts over at zoom 1
// throws the board back to the corner every time a player's hit points move.
const views = new Map();

// Somebody is holding a pin, a token or the map itself. A redraw now would
// take it out of their hand, so the live redraws wait for mapIdle().
let holding = false;
let waiting = [];
function letGo() {
  holding = false;
  const go = waiting;
  waiting = [];
  for (const fn of go) fn();
}
export function mapIdle() {
  return holding ? new Promise((r) => { waiting.push(r); }) : Promise.resolve();
}

export function mapView(host, {
  record,
  // Names this map on this screen, so its zoom and pan outlive a redraw.
  viewKey = null,
  editable = false,
  regions = [],
  // Names the regions and factions a pin can open.
  campaign = null,
  // Told of each change. One that resolves to false was not saved.
  onChange = null,
  onPartyMoved = null,
  // Battle tokens: circular initial-chips in the same counter-scaled layer
  // as the pins. [{id, label, x, y, side?, colour?}], coordinates 0..1.
  // Display state belongs to the caller; a finished drag reports through
  // onTokenMoved(id, x, y) - one call per drop, like pin writes.
  tokens = null,
  tokensEditable = false,
  onTokenMoved = null,
}) {
  // `editing` is the pin whose editor or card is open.
  let { k, px, py, editing } = views.get(viewKey) || { k: 1, px: 0, py: 0, editing: null };

  const frame = el('div', { class: 'map-frame' });
  const layer = el('div', { class: 'map-layer' });
  const img = el('img', {
    class: 'map-img', alt: record.name || 'Campaign map', draggable: 'false',
  });
  layer.append(img);
  frame.append(layer);
  const lost = el('p', { class: 'map-lost', role: 'status', hidden: true });
  host.append(frame, lost);

  function showPicture() {
    lost.hidden = true;
    const src = pictureOf(record);
    if (typeof src === 'string') { if (src) img.src = src; return; }
    // The pins hang on the picture's edges, so its size is held until it comes.
    if (record.w > 0 && record.h > 0) { img.width = record.w; img.height = record.h; }
    img.addEventListener('load', () => {
      img.removeAttribute('width'); img.removeAttribute('height');
    }, { once: true });
    src.then((ready) => { img.src = ready; }, () => {
      lost.replaceChildren('The picture of the map did not load. ', el('button', {
        class: 'act ghost small', onClick: showPicture,
      }, 'Try again'));
      lost.hidden = false;
    });
  }
  showPicture();

  const editor = el('div', { class: 'map-editor', hidden: true,
    'aria-live': editable ? null : 'polite' });
  host.append(editor);

  const keepView = () => { if (viewKey) views.set(viewKey, { k, px, py, editing }); };
  const apply = () => {
    layer.style.transform = `translate(${px}px, ${py}px) scale(${k})`;
    layer.style.setProperty('--k', String(k));
    keepView();
  };

  /* ---- zoom about the cursor -------------------------------------- */
  frame.addEventListener('wheel', (e) => {
    e.preventDefault();
    const rect = frame.getBoundingClientRect();
    const cx = e.clientX - rect.left;
    const cy = e.clientY - rect.top;
    const next = Math.min(8, Math.max(0.2, k * (1.0015 ** -e.deltaY)));
    px = cx - ((cx - px) * (next / k));
    py = cy - ((cy - py) * (next / k));
    k = next;
    apply();
  }, { passive: false });

  /* ---- pan (and pin drag) ------------------------------------------ */
  let drag = null;
  frame.addEventListener('pointerdown', (e) => {
    const tokenBtn = e.target.closest?.('.map-token');
    const pinBtn = e.target.closest?.('.map-pin');
    if (tokenBtn && tokensEditable) {
      drag = { kind: 'token', id: tokenBtn.dataset.id, moved: false };
    } else if (pinBtn && editable) {
      drag = { kind: 'pin', id: pinBtn.dataset.id, moved: false };
    } else {
      drag = { kind: 'pan', x: e.clientX - px, y: e.clientY - py };
    }
    holding = true;
    // On the window: a pointer let go outside the frame, or after the frame
    // left the page, must still count as let go.
    const release = () => {
      window.removeEventListener('pointerup', release);
      window.removeEventListener('pointercancel', release);
      drag = null;
      letGo();
    };
    window.addEventListener('pointerup', release);
    window.addEventListener('pointercancel', release);
    drag.from = { x: e.clientX, y: e.clientY };
  });
  const layerPoint = (e) => {
    const rect = layer.getBoundingClientRect();
    return {
      x: Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width)),
      y: Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height)),
    };
  };
  frame.addEventListener('pointermove', (e) => {
    if (!drag) return;
    if (drag.from) {
      // A tap that trembles is a tap. And the pointer is taken only now: taken
      // at the press, the click went to the frame, and no pin ever opened.
      if (Math.hypot(e.clientX - drag.from.x, e.clientY - drag.from.y) < 4) return;
      drag.from = null;
      // try/catch: synthetic pointer events (the UI tests) have no active
      // pointer to capture, and a throw here would kill the drag machinery.
      try { frame.setPointerCapture(e.pointerId); } catch { /* synthetic */ }
    }
    if (drag.kind === 'pan') {
      px = e.clientX - drag.x;
      py = e.clientY - drag.y;
      apply();
    } else if (drag.kind === 'token') {
      const t = (tokens || []).find((x) => x.id === drag.id);
      if (!t) return;
      const p = layerPoint(e);
      t.x = p.x;
      t.y = p.y;
      drag.moved = true;
      drawTokens();
    } else {
      const pin = (record.pins || []).find((x) => x.id === drag.id);
      if (!pin) return;
      const p = layerPoint(e);
      pin.x = p.x;
      pin.y = p.y;
      drag.moved = true;
      drawPins();
    }
  });
  frame.addEventListener('pointerup', (e) => {
    if (drag?.kind === 'pin' && drag.moved) {
      // One write per drop, not per twitch.
      onChange?.(record);
      const pin = (record.pins || []).find((x) => x.id === drag.id);
      if (pin?.kind === 'party') settleParty(pin);
    }
    if (drag?.kind === 'token' && drag.moved) {
      const t = (tokens || []).find((x) => x.id === drag.id);
      if (t) onTokenMoved?.(t.id, t.x, t.y);
    }
    drag = null;
    letGo();
    try { frame.releasePointerCapture(e.pointerId); } catch { /* gone */ }
  });

  /** The party pin adopts the region of the nearest regioned pin. */
  function settleParty(party) {
    let best = null;
    for (const p of record.pins || []) {
      if (p === party || !p.regionId) continue;
      const d = Math.hypot(p.x - party.x, p.y - party.y);
      if (d < 0.06 && (!best || d < best.d)) best = { d, regionId: p.regionId };
    }
    if (best) onPartyMoved?.(best.regionId);
  }

  /* ---- pins --------------------------------------------------------- */
  function drawPins() {
    for (const old of layer.querySelectorAll('.map-pin')) old.remove();
    for (const pin of record.pins || []) {
      const btn = el('button', {
        class: `map-pin${pin.revealed ? '' : ' hidden-pin'}`,
        'data-id': pin.id,
        'data-kind': pin.kind,
        style: `left:${(pin.x * 100).toFixed(2)}%;top:${(pin.y * 100).toFixed(2)}%`,
        // The note rides the tooltip: hover answers "what is this place"
        // without opening the editor.
        title: pin.note ? `${pin.label} — ${pin.note}` : pin.label,
        'aria-label': `${pin.label} — ${pin.kind}`
          + (pin.revealed ? '' : ' (hidden from players)'),
        onClick: () => {
          if (drag?.moved) return;
          editing = editing === pin.id ? null : pin.id;
          drawEditor(true);
        },
      }, PIN_GLYPH[pin.kind] || '◆');
      layer.append(btn);
    }
  }

  /* ---- the card (read-only face) ------------------------------------ */

  /** `tapped` reads the person again; a redraw shows them as last read. */
  function drawCard(pin, tapped) {
    editor.append(el('strong', {}, pin.label || 'Unnamed pin'),
      el('span', { class: 'map-card-kind' }, KIND_WORDS[pin.kind] || 'Place'));
    if (pin.tell) editor.append(el('p', {}, pin.tell));
    if (pin.linkId && pin.linkKind) {
      const box = el('p', { class: 'map-card-link', hidden: true });
      const show = (it) => {
        box.hidden = !it;
        if (it) box.replaceChildren(el('strong', {}, it.name),
          it.line ? el('span', { class: 'map-card-kind' }, it.line) : '');
      };
      editor.append(box);
      if (pin.linkKind === 'npc') {
        show(people.get(pin.linkId));
        if (tapped || !people.has(pin.linkId)) {
          db.get('npcs', pin.linkId).then((n) => {
            people.set(pin.linkId, n ? { name: n.name, line: n.where } : null);
            show(people.get(pin.linkId));
          }).catch(() => { /* what is on the card stays */ });
        }
      } else show(placeOf(campaign, pin));
    }
    // Only a DM's own record has one: the board on the Stage is this face too.
    if (pin.note) editor.append(el('p', { class: 'map-card-note' }, `Your note: ${pin.note}`));
  }

  /* ---- the pin editor (editable face only) -------------------------- */

  /** A field for words. It keeps what is typed through a redraw or a lost save. */
  function wordsField(pin, key, label, tag, attrs = {}) {
    const keep = `pin:${pin.id}:${key}`;
    const field = tag === 'textarea'
      ? el('textarea', { rows: 2, 'aria-label': label, 'data-keep': keep, ...attrs }, pin[key] || '')
      : el('input', { type: 'text', value: pin[key] || '', 'aria-label': label, 'data-keep': keep, ...attrs });
    whenTyped(field, async (typed, opened) => {
      const was = pin[key] || '';
      pin[key] = tag === 'textarea' ? bothWordings(was, opened, typed.trim()) : typed.trim();
      drawPins();
      if (await onChange?.(record) !== false) {
        settle(keep, typed, pin[key] === typed.trim() ? typed : pin[key] || '');
        return;
      }
      pin[key] = was;
      drawPins();
      giveBack(keep, typed, opened);
    });
    return field;
  }

  /** What the pin opens: one list, so the kind and the name are one choice. */
  function opensField(pin) {
    const now = pin.linkId && pin.linkKind ? `${pin.linkKind}:${pin.linkId}` : '';
    const pick = el('select', { 'aria-label': 'Opens' });
    const fill = (persons) => {
      const groups = [
        ['npc', 'People', persons || []],
        ['region', 'Regions', campaign?.regions || regions],
        ['faction', 'Factions', campaign?.factions || []],
      ];
      const known = groups.some(([kind, , list]) => list.some((x) => `${kind}:${x.id}` === now));
      pick.replaceChildren(el('option', { value: '' }, 'Nothing'));
      if (now && !known) {
        pick.append(el('option', { value: now, selected: true },
          persons ? 'Something that is gone' : 'Loading...'));
      }
      for (const [kind, title, list] of groups) {
        if (!list.length) continue;
        pick.append(el('optgroup', { label: title }, list.map((x) => {
          const unseen = kind === 'npc' ? x.shown === false : kind === 'faction' && !x.public;
          return el('option', { value: `${kind}:${x.id}`, selected: `${kind}:${x.id}` === now },
            `${x.name}${unseen ? ' (hidden from players)' : ''}`);
        })));
      }
    };
    fill(cast);
    readCast(campaign).then((persons) => {
      // Somebody may have chosen while it was read.
      if (pick.isConnected && !pick.dataset.used) fill(persons);
    }).catch(() => { /* regions and factions can still be picked */ });
    pick.addEventListener('change', () => {
      pick.dataset.used = '';
      const cut = pick.value.indexOf(':');
      pin.linkKind = cut < 0 ? null : pick.value.slice(0, cut);
      pin.linkId = cut < 0 ? null : pick.value.slice(cut + 1);
      onChange?.(record);
    });
    return pick;
  }

  function drawEditor(tapped = false) {
    keepView();
    const pin = (record.pins || []).find((x) => x.id === editing);
    if (!pin) { editor.hidden = true; editor.innerHTML = ''; return; }
    editor.hidden = false;
    editor.innerHTML = '';

    if (!editable) { drawCard(pin, tapped); return; }

    editor.append(el('strong', {}, pin.label || 'Unnamed pin'));
    const label = wordsField(pin, 'label', 'Pin label', 'input', { style: 'max-width:200px' });

    const kind = el('select', { 'aria-label': 'Pin kind', style: 'width:auto' });
    for (const kd of PIN_KINDS) {
      kind.append(el('option', { value: kd, selected: kd === pin.kind }, kd));
    }
    kind.addEventListener('change', () => {
      pin.kind = kind.value;
      onChange?.(record);
      drawPins();
    });

    const region = el('select', {
      'aria-label': 'Pin region', style: 'width:auto',
    });
    region.append(el('option', { value: '' }, 'no region'));
    for (const r of regions) {
      region.append(el('option', {
        value: r.id, selected: r.id === pin.regionId,
      }, r.name));
    }
    region.addEventListener('change', () => {
      pin.regionId = region.value || null;
      onChange?.(record);
      if (pin.kind === 'party' && pin.regionId) onPartyMoved?.(pin.regionId);
    });

    const revealed = el('button', {
      class: `act ${pin.revealed ? '' : 'ghost'} small`,
      title: 'Whether players can see this pin at all',
      onClick: () => {
        pin.revealed = !pin.revealed;
        onChange?.(record);
        drawPins();
        drawEditor();
      },
    }, pin.revealed ? 'Revealed' : 'Hidden');

    const del = el('button', {
      class: 'act ghost small',
      onClick: () => {
        record.pins = (record.pins || []).filter((x) => x.id !== pin.id);
        editing = null;
        onChange?.(record);
        drawPins();
        drawEditor();
      },
    }, 'Remove');

    editor.append(label, kind, region, revealed, del, el('div', { class: 'map-fields' },
      el('label', {}, 'Your note', wordsField(pin, 'note', 'Your note', 'textarea')),
      el('label', {}, 'What players read', wordsField(pin, 'tell', 'What players read', 'textarea',
        { placeholder: 'Shown when they tap this pin' })),
      el('label', {}, 'Opens', opensField(pin))));
  }

  /* ---- adding pins (editable face) ---------------------------------- */
  let placing = null;
  function armPlacement(kindName) {
    placing = kindName;
    frame.classList.add('placing');
  }
  frame.addEventListener('click', (e) => {
    if (!placing || e.target.closest?.('.map-pin')) return;
    const rect = layer.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width;
    const y = (e.clientY - rect.top) / rect.height;
    if (x < 0 || x > 1 || y < 0 || y > 1) return;
    const pin = {
      id: `pin-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 5)}`,
      x, y, kind: placing, label: `New ${placing}`, linkId: null, linkKind: null,
      regionId: null, note: '', tell: '', revealed: placing === 'party',
    };
    record.pins = [...(record.pins || []), pin];
    placing = null;
    frame.classList.remove('placing');
    onChange?.(record);
    drawPins();
    editing = pin.id;
    drawEditor();
  });

  /* ---- battle tokens ------------------------------------------------ */
  const initials = (label) => String(label || '?').trim().split(/\s+/)
    .map((w) => w[0]).join('').slice(0, 2).toUpperCase();

  function drawTokens() {
    for (const old of layer.querySelectorAll('.map-token')) old.remove();
    for (const t of tokens || []) {
      layer.append(el('button', {
        class: 'map-token',
        'data-id': t.id,
        'data-side': t.side || 'enemy',
        title: t.label,
        'aria-label': `${t.label} — battle token`,
        style: `left:${(t.x * 100).toFixed(2)}%;top:${(t.y * 100).toFixed(2)}%`
          + (t.colour ? `;background:${t.colour}` : ''),
      }, initials(t.label)));
    }
  }

  apply();
  drawPins();
  if (tokens) drawTokens();
  if (editing) drawEditor();

  return {
    armPlacement,
    redrawPins: drawPins,
    redrawTokens: drawTokens,
    destroy: () => { frame.remove(); editor.remove(); },
  };
}
