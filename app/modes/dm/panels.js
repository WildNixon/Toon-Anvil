/**
 * The treasure and improvisation panels.
 *
 * Split out of dm.js purely for size - that file already carries the encounter
 * budgeter, the bestiary and the rules reference. These two take the same
 * shape as the rest: a small control row, a result, and a chip on every result
 * saying whether it came from the SRD or was written for this tool.
 *
 * That chip matters more than it looks. A DM reading a generated line aloud is
 * entitled to know whether they are quoting the rules or quoting me.
 */

import { getState, el, keeping, toast } from '../../core/store.js';
import { db, notSaved } from '../../core/db.js';
import { rollHoard, applyToCharacter, giveNamed, giveOne, itemGivenEvent, itemOf } from './loot.js';
import { askCover, giftCampaign, giveVeiled, intoPack, mayVeil, saidNo } from './drawer-panel.js';
import { carry, findInCatalog, loadCatalog } from '../shop/stock.js';
import { askMade, smithy } from '../shop/magic.js';
import * as gen from './generators.js';
import { trapCalls } from './callit.js';
import { capabilities, costWords, dealFor, dealName, dealNotes, generateText, goesOut, inCents, onTerms } from '../../core/providers.js';
import { drawPortrait } from '../../core/portraits.js';
import { getContext, logAfter } from '../../core/events.js';
import { activeCampaign, stampDay, writePerson } from '../../core/campaign.js';
import { lookWords } from '../../core/book-voice.js';
import { along, lookLine } from './voice.js';
import { readPacks } from './realm-here.js';
import { toCopper } from '../../core/rules2024.js';
import { CHEST, trade } from '../../core/trade.js';
import { homeOf } from './trades.js';
import { openPack } from './shared.js';

/** Label + control, matching the layout dm.js uses elsewhere. */
function field(label, control) {
  const wrap = el('label', { style: 'display:grid;gap:3px' });
  wrap.append(el('span', { class: 'eyebrow' }, label));
  wrap.append(control);
  return wrap;
}

/** SRD or mine - shown on every generated result. */
function sourceChip(source) {
  return el('span', {
    class: 'chip',
    style: source === 'srd' ? '' : 'background:rgba(154,106,18,.25)',
    title: source === 'srd'
      ? 'From the System Reference Document'
      : 'Written for this tool - not official content',
  }, source === 'srd' ? 'SRD' : 'authored');
}

/* ------------------------------------------------------------------ */
/* treasure                                                            */
/* ------------------------------------------------------------------ */

/**
 * One gift at a time: a second press while the first is being saved is told
 * so. `loot.giving` is kept with the hoard, so a panel drawn again minds it
 * too.
 */
async function oneGift(loot, work) {
  if (loot.giving) { toast('The gift before this one is still being saved. Press again in a moment.', 'warn'); return; }
  loot.giving = true;
  try { await work(); } catch (err) {
    // The hero in hand is saved by saveCharacter, which has said why already.
    if (!err.told) toast(notSaved(err), 'bad');
  } finally { loot.giving = false; }
}

/** One gift to a hero. `work` gets them as they are NOW, not as this list was drawn. */
const handOver = (loot, heroId, work) => oneGift(loot, async () => {
  const now = await db.get('characters', heroId);
  if (!now) { toast('That hero is gone', 'bad'); return; }
  await work(now);
});

/** The gift is in the pack, and now the Story says so. A line that is lost does not undo the gift. */
async function tellGift(hero, names, cp = 0) {
  const camp = await giftCampaign();
  if (names.length) {
    const { type, characterId, payload } = itemGivenEvent(hero.id, names, camp);
    await logAfter(type, payload, { characterId, campaignId: camp?.id });
  }
  if (cp) await logAfter('gold_change', stampDay({ delta: cp }, camp), { characterId: hero.id, campaignId: camp?.id });
}

/**
 * Which hero, and the button that gives. Choosing gives nothing: the arrow keys
 * choose too. `veil`, when there is something to keep back, gives it as its
 * look; `chest` puts the party chest among the ones to give to.
 */
function giveTo(what, chosen, choose, give, { veil = null, chest = false, ...attrs } = {}) {
  const who = el('select', { 'aria-label': `Give ${what} to one hero`, ...attrs, onChange: (e) => choose(e.target.value) },
    el('option', { value: '' }, 'Give to ...'),
    ...(getState().characters || []).map((ch) => el('option', { value: ch.id, selected: ch.id === chosen }, ch.name || 'Unnamed')),
    chest ? el('option', { value: CHEST, selected: chosen === CHEST }, 'The party chest') : null);
  const press = (label, words, then) => el('button', {
    class: 'act ghost', 'aria-label': label,
    onClick: () => {
      if (!who.value) { toast('Choose a hero first', 'warn'); who.focus(); return; }
      then(who.value);
    },
  }, words);
  return el('div', { class: 'loot-give' }, who, press(`Give ${what}`, 'Give', give),
    veil ? press(`Give ${what} veiled`, 'Veiled', veil) : null);
}

/**
 * Give a thing as its look. It goes into the drawer first and out of it from
 * there, so its truth is kept in the one place. `item` is the thing as a pack
 * holds it, and is asked which weapon or armour it is first, so that the hero
 * has something to swing. `kept` runs once the drawer has it.
 */
async function veiledGift(loot, item, to, saveCharacter, kept) {
  const books = await smithy();
  const thing = await askMade(item, books);
  if (!thing) return;
  if (!mayVeil(thing)) { toast(`There is nothing to keep back about ${thing.name}: it is a plain thing`, 'warn'); return; }
  const cover = await askCover(thing, books);
  if (!cover) return;
  await oneGift(loot, async () => {
    const out = await giveVeiled(thing, to, { cover, books, saveCharacter, kept });
    toast(out.say, out.kind);
  });
}

/** One thing from the books by its name, for a gift that is in no hoard. */
function giftByName({ loot, redraw, saveCharacter }) {
  const box = el('div', { class: 'loot-gift', 'data-gift': '' }, el('h3', {}, 'Give a thing by name'));
  if (!(getState().characters || []).length) {
    box.append(el('p', { class: 'muted' }, 'There is no hero here to give it to yet.'));
    return box;
  }
  const names = el('datalist', { id: 'gift-names' });
  loadCatalog({ unpriced: true }).then((all) => names.append(
    ...[...new Set(all.map((i) => i.name))].sort().map((value) => el('option', { value }))), () => {});
  const name = el('input', { type: 'text', autocomplete: 'off', value: loot.gift || '',
    placeholder: 'Rope, Longsword, Cloak of Protection', onInput: (e) => { loot.gift = e.target.value; } });
  name.setAttribute('list', 'gift-names');
  const give = (heroId) => {
    const typed = name.value.trim();
    if (!typed) { toast('Write the name of the thing first', 'warn'); name.focus(); return; }
    handOver(loot, heroId, async (now) => {
      // Read again: the DM may have made it, or given it a rule, a moment ago.
      const thing = findInCatalog(await loadCatalog({ unpriced: true }), typed);
      if (!thing) { toast(`No book here has a thing called "${typed}", so nothing was given`, 'bad'); return; }
      await intoPack(now, (c) => giveNamed(c, thing), saveCharacter);
      if (loot.gift?.trim() === typed) loot.gift = '';
      await tellGift(now, [thing.name]);
      toast(`${thing.name} to ${now.name || 'Unnamed'}`, 'ok');
    }).then(redraw);
  };
  const veil = async (heroId) => {
    const typed = name.value.trim();
    if (!typed) { toast('Write the name of the thing first', 'warn'); name.focus(); return; }
    try {
      const thing = findInCatalog(await loadCatalog({ unpriced: true }), typed);
      if (!thing) { toast(`No book here has a thing called "${typed}", so nothing was given`, 'bad'); return; }
      await veiledGift(loot, carry(thing), heroId, saveCharacter, () => { if (loot.gift?.trim() === typed) loot.gift = ''; });
    } catch (err) { toast(notSaved(err), 'bad'); }
    redraw();
  };
  box.append(el('p', { class: 'muted', style: 'font-size:13px' },
    'One thing out of the books, or one of your own, with no hoard rolled. The name as the book spells it. '
    + 'Veiled, the hero gets what it looks like, and nobody is told what it is until you say so in the drawer.'),
  el('div', { class: 'loot-line' }, field('Its name', name), names,
    giveTo('the thing named', loot.giftTo, (id) => { loot.giftTo = id; }, give, { veil })),
  el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'loot:packs', onClick: () => openPack(loot.giftTo || null) }, 'Open a pack, to take or change things')));
  return box;
}

export function lootPanel(opts) {
  // Drawn again after a gift, the button that was pressed keeps the focus.
  const redraw = () => (panel.parentNode ? keeping(panel.parentNode, opts.redraw) : opts.redraw());
  const panel = hoardPanel({ ...opts, redraw });
  panel.append(giftByName({ ...opts, redraw }));
  return panel;
}

function hoardPanel({ tables, magicItems, loot, redraw, saveCharacter }) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Treasure'));

  if (!tables) {
    panel.append(el('div', { class: 'empty' },
      'dm-tables.json did not load, so treasure is unavailable.'));
    return panel;
  }

  panel.append(el('h3', {}, 'Roll a hoard'));
  panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
    'Coin bands and gems follow the SRD; art objects are written for this tool '
    + 'and labelled so. Rolls are seeded — write the seed down and you can get '
    + 'the same hoard back at the table.'));

  const crIn = el('input', {
    type: 'number', min: '0', max: '30', value: String(loot.cr), style: 'width:80px',
  });
  const seedIn = el('input', {
    type: 'number', value: String(loot.seed), style: 'width:100px',
  });
  const indiv = el('input', { type: 'checkbox' });
  indiv.checked = loot.individual;

  const row = el('div', {
    style: 'display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-bottom:12px',
  });
  row.append(field('Encounter CR', crIn));
  row.append(field('Seed', seedIn));

  const indivWrap = el('label', {
    class: 'loot-one',
    style: 'display:flex;gap:6px;align-items:center;font-size:13px;padding-bottom:6px',
  });
  indivWrap.append(indiv);
  indivWrap.append(el('span', {}, 'One creature, not a hoard'));
  row.append(indivWrap);

  row.append(el('button', {
    class: 'act',
    onClick: () => {
      loot.cr = Number(crIn.value) || 0;
      loot.seed = Number(seedIn.value) || 1;
      loot.individual = indiv.checked;
      loot.result = rollHoard({
        tables, magicItems, cr: loot.cr, seed: loot.seed, individual: loot.individual,
      });
      redraw();
    },
  }, 'Roll'));
  row.append(el('button', {
    class: 'act ghost',
    onClick: () => { seedIn.value = String(Math.floor(Math.random() * 1e6)); },
  }, 'New seed'));
  panel.append(row);

  const h = loot.result;
  if (!h) {
    panel.append(el('div', { class: 'empty' }, 'Nothing rolled yet.'));
    return panel;
  }

  panel.append(el('h3', { style: 'margin-top:12px' },
    `${h.totalGp.toLocaleString()} gp total`));
  if (h.words) {
    panel.append(el('p', {}, el('strong', {}, `The reward of ${h.from || 'a quest'}: `), h.words),
      h.coins.length || h.items.length ? '' : el('p', { class: 'muted' }, h.handedOut ? 'All of it has been handed out.'
        : 'It names no coins and no magic item in the books, so there is nothing here to hand out. Write "200 gp", or an item by its name.'));
  } else panel.append(el('p', { class: 'mono', style: 'font-size:12px;color:var(--muted)' },
    `CR band ${h.band} · seed ${h.seed}${h.individual ? ' · single creature' : ''}`));

  if (h.coins.length) {
    panel.append(el('p', { style: 'font-size:15px' },
      h.coins.map((c) => `${c.amount.toLocaleString()} ${c.unit.toUpperCase()}`)
        .join(' · ')));
  }

  // One thing, to one hero. It leaves the hoard before the save, so nothing
  // can hand it over a second time, and it is put back if the save fails.
  const handOne = (from, thing, heroId) => handOver(loot, heroId, async (now) => {
    const was = loot.result;
    const at = was?.[from]?.indexOf(thing) ?? -1;
    const { given, hoard } = giveOne(was, from, at, now);
    if (!given) return;
    const left = { ...hoard, handedOut: true };
    loot.result = left;
    const put = (c) => giveOne(was, from, at, c).character;
    try { await intoPack(now, put, saveCharacter); } catch (err) {
      // Unless another hoard was rolled while this one was being saved.
      if (loot.result === left) loot.result = was;
      throw err;
    }
    await tellGift(now, [given.name]);
    toast(`${given.name} to ${now.name || 'Unnamed'}`, 'ok');
  }).then(redraw);
  /** The line is gone from the hoard as soon as something else has the thing; and back when nothing has. */
  const outOf = (thing) => {
    const was = loot.result;
    const { given, hoard } = giveOne(was, 'items', was?.items?.indexOf(thing) ?? -1, {});
    if (!given) return null;
    const left = { ...hoard, handedOut: true };
    loot.result = left;
    return () => { if (loot.result === left) loot.result = was; };
  };
  const veilOne = async (thing, to) => {
    const item = itemOf(loot.result, loot.result?.items?.indexOf(thing) ?? -1);
    if (!item) return;
    try { await veiledGift(loot, item, to, saveCharacter, () => outOf(thing)); } catch (err) { toast(notSaved(err), 'bad'); }
    redraw();
  };
  const chestOne = (thing) => oneGift(loot, async () => {
    const item = itemOf(loot.result, loot.result?.items?.indexOf(thing) ?? -1);
    const undo = item && outOf(thing);
    if (!undo) return;
    const { id, ...bare } = item;
    try {
      const home = homeOf(await giftCampaign());
      await trade('loot', { items: [bare], coins: {}, ...(home ? { campaign: home } : {}) });
      toast(`${item.name} into the party chest`, 'ok');
    } catch (err) {
      // Not known if it was done: it stays off the list, or it could be put in twice.
      if (!saidNo(err)) { toast(`It is not known if ${item.name} is in the party chest. Look there.`, 'warn'); return; }
      undo();
      toast(err.message, 'bad');
    }
  }).then(redraw);
  const heroes = getState().characters || [];
  const chosen = loot.chosen || (loot.chosen = new WeakMap());

  for (const [heading, list, from] of [['Gems & art', h.valuables, 'valuables'], ['Magic items', h.items, 'items']]) {
    if (!list.length) continue;
    panel.append(el('h3', { style: 'margin-top:14px;font-size:16px' }, heading));
    for (const [index, v] of list.entries()) {
      const line = el('div', { class: 'loot-line' });
      line.append(el('span', { class: 'loot-name' },
        v.name + (v.rarity ? ` — ${v.rarity}` : '')));
      if (v.gp) line.append(el('span', { class: 'mono' }, `${v.gp} gp`));
      line.append(sourceChip(v.source));
      if (heroes.length) {
        // Who was chosen for the other lines is still chosen when one line goes.
        line.append(giveTo(v.name, chosen.get(v), (id) => chosen.set(v, id),
          (id) => (id === CHEST ? chestOne(v) : handOne(from, v, id)),
          { 'data-give': `${from}:${index}`, ...(from === 'items' ? { chest: true, veil: (id) => veilOne(v, id) } : {}) }));
      }
      panel.append(line);
    }
  }

  const chars = getState().characters || [];
  if (chars.length && (!h.words || h.coins.length || h.items.length)) {
    panel.append(el('h3', { style: 'margin-top:16px;font-size:16px' }, 'Hand it out'));
    const give = el('div', { class: 'btnrow' });
    for (const ch of chars) {
      give.append(el('button', {
        class: 'act ghost small',
        onClick: () => handOver(loot, ch.id, async (now) => {
          await intoPack(now, (c) => applyToCharacter(c, h), saveCharacter);
          await tellGift(now, [...h.items, ...h.valuables].map((x) => x.name),
            toCopper(Object.fromEntries(h.coins.map((x) => [x.unit, x.amount]))));
          toast(`${h.totalGp.toLocaleString()} gp of loot to ${ch.name}`, 'ok');
        }),
      }, `Give to ${ch.name || 'Unnamed'}`));
    }
    give.append(el('button', {
      class: 'act ghost small',
      onClick: () => oneGift(loot, async () => {
        // The things as they would lie in a pack, whole. The chest names them itself.
        const pile = applyToCharacter({}, h);
        const home = homeOf(await giftCampaign());
        try {
          await trade('loot', { items: pile.inventory.map(({ id, ...it }) => it), coins: pile.currency,
            ...(home ? { campaign: home } : {}) });
          toast(`${h.totalGp.toLocaleString()} gp of loot into the party chest`, 'ok');
        } catch (err) { toast(err.message, 'bad'); }
      }),
    }, 'Put in the party chest'));
    panel.append(give);
    if (h.items.length) {
      panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
        'These give all of it as itself. To keep back what a thing is, give it alone with "Veiled" beside it, first.'));
    }
  }
  return panel;
}

/* ------------------------------------------------------------------ */
/* improvisation                                                       */
/* ------------------------------------------------------------------ */

/** Who does which job, as the last answer had it. A key or a choice made in Settings is a new answer. */
let caps = null;
function askWhoDoes(redraw) {
  capabilities().then((c) => { if (c !== caps) { caps = c; redraw(); } });
}

/* Whose book it sounds like: the campaign that is on. Read again when another one is on, and now and then, for it may be changed elsewhere. */
let camp = null;
let campRead = 0;
let campAsked = null;
function askCampaign(redraw) {
  const { campaignId } = getContext();
  if (campAsked || (Date.now() - campRead < 20000 && (campaignId || null) === (camp?.id || null))) return;
  // The pack of its world too: this screen may be the first that was opened.
  campAsked = Promise.all([activeCampaign(), readPacks().catch(() => {})]).then(([c]) => {
    campRead = Date.now();
    const other = JSON.stringify([camp?.id, camp?.voice, camp?.realm]) !== JSON.stringify([c?.id, c?.voice, c?.realm]);
    camp = c;
    if (other) redraw();
  }, () => { campRead = Date.now(); }).finally(() => { campAsked = null; });
}

/** Who would have the words of a job, as shown beside its button, or null when they stay on this computer. */
function sentTo(job) {
  const deal = dealFor(caps, job);
  return goesOut(deal) ? deal : null;
}

/**
 * Two lines and a sentence for somebody the generator made up.
 *
 * The generator gives you {name, trait, want, secret}. That is a slot fill,
 * not a person, and putting a voice on it is the part a DM does at 11pm with
 * four people looking at them. This turns those four facts into two lines of
 * description and one line to read aloud.
 *
 * Three things it deliberately is not:
 *
 *   - not automatic. It costs money on a hosted model, so it happens when
 *     you press it and not before.
 *   - not an authority. It arrives as a DRAFT beside the facts that produced
 *     it, and the facts stay on screen underneath.
 *   - not a rules answer. Nothing here decides anything - it writes.
 *
 * contentClass is 'none' in the catalogue because the four facts came from
 * local tables. With them goes how the campaign's book is written (voice.js),
 * in words of the app's own, and passages of it only where the DM lets them go.
 */
function npcVoice(npc, redraw) {
  askWhoDoes(redraw);
  askCampaign(redraw);
  const goes = along(camp, 'npc_voice', {}, caps?.booksAway === true);
  const box = el('div', { style: 'margin:2px 0 10px' });

  if (npc._voice) {
    const draft = el('div', {
      class: 'note', style: 'margin:6px 0',
    });
    draft.append(el('p', { style: 'margin:0 0 4px;font-size:13px' },
      el('strong', {}, 'A draft, to change however you like')));
    for (const line of String(npc._voice).split(/\n+/).filter(Boolean)) {
      draft.append(el('p', { style: 'margin:3px 0;font-size:14px' }, line));
    }
    if (npc._voiceCost) {
      draft.append(el('p', {
        class: 'mono muted', style: 'margin:6px 0 0;font-size:11px',
      }, npc._voiceCost));
    }
    box.append(draft);
  }

  const who = sentTo('npc_voice');
  const row = el('div', { class: 'btnrow' });
  row.append(el('button', {
    class: 'act ghost small',
    disabled: npc._voiceBusy || undefined,
    onClick: async () => {
      if (npc._voiceBusy) return;
      npc._voiceBusy = true;
      redraw();
      const prompt = `An NPC called ${npc.name}. They are ${npc.trait}. They want `
        + `${npc.want}. Their secret: ${npc.secret}. `
        + 'Write two short lines describing how they look and carry '
        + 'themselves, then one line of dialogue they might open with. '
        + 'Do not mention the secret outright.';
      const r = await onTerms('npc_voice', (agreed, deal) => generateText({
        agreed,
        capability: 'npc_voice',
        maxTokens: 220,
        system: goes.system('You write short, concrete NPC descriptions for a tabletop '
          + 'game master. No rules, no dice, no stat blocks.', prompt),
        samples: goes.samples(deal, prompt),
        prompt,
      }), { shown: who, words: `${prompt}${goes.leaves ? `\n\n(With them goes ${goes.leaves.replace(/^, and /, '')}.)` : ''}` });
      const copied = r.ok ? goes.wrong(r.text, prompt) : '';
      npc._voiceBusy = false;
      if (copied) toast(copied, 'bad');
      else if (r.ok) {
        npc._voice = r.text;
        // What it actually cost, from the ledger row the server just wrote -
        // measured where the provider reports usage, and labelled when it is
        // only an estimate. Shown next to the thing it bought.
        const sp = r.spend;
        if (sp && sp.cents !== null && sp.cents !== undefined) {
          const d = sp.cents / 100;
          npc._voiceCost = sp.cents === 0
            ? `${sp.provider} - no cost`
            : `${sp.provider} - ${d < 0.01 ? `$${d.toFixed(4)}` : `$${d.toFixed(3)}`}`
              + `${sp.centsAreEstimate ? ' (estimated)' : ''}`;
        }
      } else {
        toast(r.reason || 'no answer', 'bad');
      }
      redraw();
    },
  }, npc._voiceBusy ? 'Writing...' : npc._voice ? 'Try again' : 'Give them a voice'));
  box.append(row);
  if (who) {
    box.append(el('p', { class: 'muted', style: 'font-size:13px;margin:6px 0 0' },
      `Sends the rolled name, trait, want and secret above${goes.leaves} to ${dealName(who)}, and nothing else. ${costWords(who)} ${dealNotes(who)}`.trim()));
  }
  return box;
}


/**
 * A picture, and a place in the People list, where they start hidden. Their
 * secret stays here: once shown, every player can read that list.
 */
function npcFace(npc, redraw) {
  const out = sentTo('npc_portrait');
  const look = lookWords(camp?.voice, 'npc_portrait');
  const box = el('div', { style: 'margin:2px 0 10px' });
  if (npc._face) {
    box.append(el('img', {
      src: npc._face, alt: `Portrait of ${npc.name}`, width: '128', height: '128',
      style: 'display:block;border-radius:2px;margin-bottom:8px',
    }));
  }
  box.append(el('div', { class: 'btnrow' },
    el('button', {
      class: 'act ghost small', disabled: Boolean(npc._drawing),
      onClick: async () => {
        if (npc._drawing) return;
        npc._drawing = true;
        redraw();
        const r = await drawPortrait(npc.name, [npc.trait], { rolled: true, shown: out, look });
        npc._drawing = false;
        if (r.ok) npc._face = r.portrait; else toast(r.reason || 'no answer', 'bad');
        redraw();
      },
    }, npc._drawing ? 'Drawing...' : (npc._face ? 'Draw again' : 'Draw a portrait')
      + (out ? ` (${inCents(out.cents)})` : '')),
    el('button', {
      class: 'act ghost small',
      onClick: async () => {
        try {
          await writePerson({ name: npc.name, want: npc.want }, npc._face ? { portrait: npc._face } : {});
        } catch (err) { toast(String(err.message || err), 'bad'); return; }
        toast(`${npc.name} is in People now, hidden from the players and without their secret`, 'ok');
      },
    }, 'Add to People')));
  if (out) {
    box.append(el('p', { class: 'muted', style: 'font-size:13px;margin:6px 0 0' },
      `The portrait is drawn by ${dealName(out)}, from the rolled name and trait.`));
  }
  if (look) box.append(lookLine(camp, 'npc_portrait'));
  return box;
}

export function improvPanel({ tables, monsters, improv, redraw, sendToFight }) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Improvise'));

  if (!tables) {
    panel.append(el('div', { class: 'empty' },
      'dm-tables.json did not load, so the generators are unavailable.'));
    return panel;
  }

  panel.append(el('h3', {}, 'When they ask about something you had not planned'));
  panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
    'Names, traits and rumours are written for this tool — they are not '
    + 'official content. Monsters and their numbers come from the SRD. Terrain '
    + 'is an authored weighting, because the bestiary carries no environment '
    + 'data.'));

  const seedIn = el('input', {
    type: 'number', value: String(improv.seed), style: 'width:100px',
  });
  const lvlIn = el('input', {
    type: 'number', min: '1', max: '20', value: String(improv.level), style: 'width:75px',
  });
  const terrainIn = el('select', {});
  for (const t of gen.TERRAINS) terrainIn.append(el('option', { value: t }, t));
  terrainIn.value = improv.terrain;

  const row = el('div', {
    style: 'display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-bottom:12px',
  });
  row.append(field('Seed', seedIn));
  row.append(field('Party level', lvlIn));
  row.append(field('Terrain', terrainIn));
  row.append(el('button', {
    class: 'act',
    onClick: () => {
      improv.seed = Number(seedIn.value) || 1;
      improv.level = Number(lvlIn.value) || 3;
      improv.terrain = terrainIn.value;
      improv.result = gen.rollAll(tables, monsters, improv);
      redraw();
    },
  }, 'Roll everything'));
  row.append(el('button', {
    class: 'act ghost',
    onClick: () => { seedIn.value = String(Math.floor(Math.random() * 1e6)); },
  }, 'New seed'));
  panel.append(row);

  const r = improv.result;
  if (!r) {
    panel.append(el('div', { class: 'empty' }, 'Nothing rolled yet.'));
    return panel;
  }

  const block = (heading, lines, source) => {
    const head = el('div', {
      style: 'display:flex;gap:8px;align-items:baseline;margin-top:16px',
    });
    head.append(el('h3', { style: 'font-size:16px;margin:0' }, heading));
    head.append(sourceChip(source));
    panel.append(head);
    for (const line of lines.filter(Boolean)) {
      panel.append(el('p', { style: 'margin:3px 0;font-size:14px' }, line));
    }
  };

  block(r.npc.name, [
    r.npc.trait,
    `Wants: ${r.npc.want}`,
    `Secret: ${r.npc.secret}`,
  ], 'authored');
  panel.append(npcVoice(r.npc, redraw));
  panel.append(npcFace(r.npc, redraw));

  block(r.tavern.name, [r.tavern.detail, `Kept by ${r.tavern.keeper}`], 'authored');

  block('Rumour', [
    `"${r.rumour.text}"`,
    r.rumour.true ? 'This one is true.' : 'This one is false.',
  ], 'authored');

  block(`Trap: ${r.trap.name}`, [
    `Triggered by ${r.trap.trigger}`,
    `DC ${r.trap.dc} ${String(r.trap.save).toUpperCase()} save — ${r.trap.effect}`,
    r.trap.damage ? `Damage: ${r.trap.damage}` : null,
  ], 'authored');
  // Its DC is a save's. Disarming it is the tool's own task, from the book.
  const calls = trapCalls(r.trap);
  if (calls) panel.append(calls);

  const e = r.encounter;
  block(`Encounter — ${e.terrain}`,
    e.monsters.length
      ? [`${e.monsters[0].count} × ${e.monsters[0].name} (CR ${e.monsters[0].cr})`,
        `${e.distance} away, ${e.doing}`]
      : [e.note],
    'srd');

  if (e.monsters.length) {
    panel.append(el('button', {
      class: 'act small', style: 'margin-top:10px',
      onClick: () => sendToFight(e.monsters[0]),
    }, 'Send to the fight'));
  }
  return panel;
}
