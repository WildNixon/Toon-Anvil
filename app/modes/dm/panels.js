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

import { getState, setState, el, toast } from '../../core/store.js';
import { changeRecord, db } from '../../core/db.js';
import { rollHoard, applyToCharacter, partyHas } from './loot.js';
import * as gen from './generators.js';
import { capabilities, dealFor, dealName, generateText, inCents, onTerms } from '../../core/providers.js';
import { drawPortrait } from '../../core/portraits.js';
import { asInBook, bookEntry } from '../../core/items.js';
import { log } from '../../core/events.js';
import { activeCampaign, stampDay, writePerson } from '../../core/campaign.js';
import { toCopper } from '../../core/rules2024.js';
import { readChest, trade } from '../../core/trade.js';
import { homeOf } from './trades.js';
import * as session from '../../core/session.js';

/** Label + control, matching the layout dm.js uses elsewhere. */
function field(label, control) {
  const wrap = el('label', { style: 'display:grid;gap:3px' });
  wrap.append(el('span', { class: 'eyebrow' }, label));
  wrap.append(control);
  return wrap;
}

/** SRD or mine - shown on every generated result. */
function sourceChip(source) {
  if (source === 'homebrew') return el('span', { class: 'chip', title: 'From your own library' }, 'yours');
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

/** The heroes of a campaign; all of them when it has none yet. */
const heroesOf = (home) => {
  const all = getState().characters || [];
  const own = all.filter((c) => home && c.campaignId === home);
  return own.length ? own : all;
};

/** The campaign loot belongs to. An open table has its own, or none, whatever else is being played. */
async function lootCampaign() {
  const camp = await activeCampaign().catch(() => null);
  if (!session.isOpen()) return camp;
  const id = homeOf(camp);
  return !id ? null : camp?.id === id ? camp : db.get('campaigns', id).catch(() => null);
}

/** What the heroes carry of the book that is cursed, while they do not know it. The one place that says so, and it is the DM's. */
function secretCurses(magicItems, redraw, saveCharacter) {
  const found = (getState().characters || []).flatMap((c) => (c.inventory || []).map((it) => ({ c, it, entry: bookEntry(it, magicItems || []) })))
    .filter(({ it, entry }) => entry?.curse && !String(it.text || '').includes(entry.curse));
  if (!found.length) return '';
  const box = el('div', {}, el('h3', { style: 'margin-top:16px;font-size:16px' }, 'Curses they do not know'),
    el('p', { class: 'muted fine' }, 'Only you see this. When you tell one, its words and rules go on the sheet of the hero.'));
  for (const { c, it, entry } of found) {
    const tell = async () => {
      const over = (x) => ({ ...x, inventory: (x.inventory || []).map((i) => (i.id === it.id ? asInBook(i, entry, { told: true }) : i)) });
      if (getState().characterId === c.id) { if (!await saveCharacter(over)) return; } else {
        const now = await db.get('characters', c.id);
        if (!now) { toast(`${c.name || 'That hero'} is gone`, 'bad'); return; }
        await changeRecord('characters', now, over);
      }
      setState({ characters: await db.list('characters') });
      toast(`${c.name || 'The hero'} knows the curse of ${it.name} now`, 'ok');
      redraw();
    };
    box.append(el('div', { style: 'display:flex;gap:8px;align-items:center;padding:4px 0;border-bottom:1px solid var(--etch)' },
      el('details', { style: 'flex:1;font-size:14px' }, el('summary', {}, `${it.name}, ${c.name || 'Unnamed'}`), el('p', { class: 'fine' }, entry.curse.replace(/^_Curse\._\s*/, '').replace(/[_*]/g, ''))),
      el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Tell ${c.name || 'the hero'} the curse of ${it.name}`, onClick: tell }, 'Tell its curse')));
  }
  return box;
}

export function lootPanel({ tables, magicItems, loot, redraw, saveCharacter }) {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Treasure'));

  if (!tables) {
    panel.append(el('div', { class: 'empty' },
      'dm-tables.json did not load, so treasure is unavailable.'));
    return panel;
  }

  panel.append(el('h3', {}, 'Roll a hoard'));
  panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
    'Magic items are the official ones, and yours. Coins, gems and art objects are written for this tool '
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
    style: 'display:flex;gap:6px;align-items:center;font-size:13px;padding-bottom:6px',
  });
  indivWrap.append(indiv);
  indivWrap.append(el('span', {}, 'One creature, not a hoard'));
  row.append(indivWrap);

  const mine = el('input', { type: 'checkbox' });
  mine.checked = Boolean(loot.party);
  row.append(el('label', { style: 'display:flex;gap:6px;align-items:center;font-size:13px;padding-bottom:6px',
    title: 'Leaves out what the heroes and their chest have, and says when nobody can attune' }, mine, el('span', {}, 'For this party')));

  row.append(el('button', {
    class: 'act',
    onClick: async () => {
      loot.cr = Number(crIn.value) || 0;
      loot.seed = Number(seedIn.value) || 1;
      loot.individual = indiv.checked;
      loot.party = mine.checked;
      const home = loot.party ? homeOf(await lootCampaign()) || null : null;
      const party = loot.party ? partyHas(heroesOf(home), await readChest(home).catch(() => null)) : null;
      loot.result = rollHoard({
        tables, magicItems, cr: loot.cr, seed: loot.seed, individual: loot.individual, party,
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
    panel.append(el('div', { class: 'empty' }, 'Nothing rolled yet.'), secretCurses(magicItems, redraw, saveCharacter));
    return panel;
  }

  panel.append(el('h3', { style: 'margin-top:12px' },
    `${h.totalGp.toLocaleString()} gp total`));
  if (h.words) {
    panel.append(el('p', {}, el('strong', {}, `The reward of ${h.from || 'a quest'}: `), h.words),
      h.coins.length || h.items.length ? '' : el('p', { class: 'muted' },
        'It names no coins and no magic item in the books, so there is nothing here to hand out. Write "200 gp", or an item by its name.'));
  } else panel.append(el('p', { class: 'mono', style: 'font-size:12px;color:var(--muted)' },
    `CR band ${h.band} · seed ${h.seed}${h.individual ? ' · single creature' : ''}`));

  if (h.dry) panel.append(el('p', { class: 'muted fine' }, 'Too few things of this rarity are left that the party does not have, so some may come again.'));

  if (h.coins.length) {
    panel.append(el('p', { style: 'font-size:15px' },
      h.coins.map((c) => `${c.amount.toLocaleString()} ${c.unit.toUpperCase()}`)
        .join(' · ')));
  }

  for (const [heading, list] of [['Gems & art', h.valuables], ['Magic items', h.items]]) {
    if (!list.length) continue;
    panel.append(el('h3', { style: 'margin-top:14px;font-size:16px' }, heading));
    for (const v of list) {
      const line = el('div', {
        style: 'display:flex;gap:8px;align-items:center;padding:4px 0;'
          + 'border-bottom:1px solid var(--etch)',
      });
      line.append(el('span', { style: 'flex:1;font-size:14px' },
        v.name + (v.rarity ? ` — ${v.rarity}` : ''),
        v.nobody ? el('small', { class: 'muted', style: 'display:block' }, 'Nobody in this party can attune to it') : null));
      if (v.gp) line.append(el('span', { class: 'mono' }, `${v.gp} gp`));
      // "Weapon (any sword)": the DM says which, and the hero gets it ready to swing.
      if (v.made) line.append(el('span', { class: 'chip ok' }, v.made.name));
      else if (/^(?:weapon|armou?r)\b/i.test(v.kind || '')) {
        line.append(el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Say what ${v.name} is`, onClick: async () => {
          const { askMade, smithy } = await import('../shop/magic.js');
          const { id, ...thing } = applyToCharacter({}, { coins: [], valuables: [], items: [v] }).inventory[0];
          const made = await askMade(thing, await smithy()).catch(() => null);
          if (made && made !== thing) { v.made = made; redraw(); } else if (made) toast('The books have no weapon or armour to make it from', 'info');
        } }, 'Say which'));
      }
      line.append(sourceChip(v.source));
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
        onClick: async () => {
          // Added to the hero as they are NOW. This list was drawn when the
          // hoard was rolled, and writing that copy back undid every hit
          // they had taken since.
          const now = await db.get('characters', ch.id);
          if (!now) { toast(`${ch.name || 'That hero'} is gone`, 'bad'); return; }
          // The active character goes through saveCharacter so its derived
          // sheet refreshes; anybody else is a plain write.
          if (getState().characterId === ch.id) {
            await saveCharacter((c) => applyToCharacter(c, h));
          } else await changeRecord('characters', now, (c) => applyToCharacter(c, h));
          setState({ characters: await db.list('characters') });
          const got = [...h.items, ...h.valuables].map((x) => x.name);
          const cp = toCopper(Object.fromEntries(h.coins.map((x) => [x.unit, x.amount])));
          const camp = await lootCampaign();
          const whose = { characterId: ch.id, campaignId: camp?.id };
          if (got.length) await log('item_gained', stampDay({ items: got }, camp), whose);
          if (cp) await log('gold_change', stampDay({ delta: cp }, camp), whose);
          toast(`${h.totalGp.toLocaleString()} gp of loot to ${ch.name}`, 'ok');
        },
      }, `Give to ${ch.name || 'Unnamed'}`));
    }
    give.append(el('button', {
      class: 'act ghost small',
      onClick: async (e) => {
        const button = e.currentTarget;
        button.disabled = true;
        const pile = applyToCharacter({}, h);
        const home = homeOf(await lootCampaign());
        try {
          await trade('loot', { items: pile.inventory.map(({ id, ...it }) => it), coins: pile.currency,
            ...(home ? { campaign: home } : {}) });
          toast(`${h.totalGp.toLocaleString()} gp of loot into the party chest`, 'ok');
        } catch (err) { toast(err.message, 'bad'); }
        button.disabled = false;
      },
    }, 'Put in the party chest'));
    panel.append(give);
  }
  panel.append(secretCurses(magicItems, redraw, saveCharacter));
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

/** Who would do a job for money, as shown beside its button, or null. */
function paidFor(job) {
  const deal = dealFor(caps, job);
  return deal?.paid ? deal : null;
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
 * local tables, so pressing this sends nothing of yours anywhere.
 */
function npcVoice(npc, redraw) {
  askWhoDoes(redraw);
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

  const who = paidFor('npc_voice');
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
      const r = await onTerms('npc_voice', (agreed) => generateText({
        agreed,
        capability: 'npc_voice',
        maxTokens: 220,
        system: 'You write short, concrete NPC descriptions for a tabletop '
          + 'game master. No rules, no dice, no stat blocks.',
        prompt,
      }), { shown: who, words: prompt });
      npc._voiceBusy = false;
      if (r.ok) {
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
      `Sends the rolled name, trait, want and secret above to ${dealName(who)}, and nothing you wrote. It costs: ${inCents(who.cents)}.`));
  }
  return box;
}


/**
 * A picture, and a place in the People list, where they start hidden. Their
 * secret stays here: once shown, every player can read that list.
 */
function npcFace(npc, redraw) {
  const paid = paidFor('npc_portrait');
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
        const r = await drawPortrait(npc.name, [npc.trait], { rolled: true, shown: paid });
        npc._drawing = false;
        if (r.ok) npc._face = r.portrait; else toast(r.reason || 'no answer', 'bad');
        redraw();
      },
    }, npc._drawing ? 'Drawing...' : (npc._face ? 'Draw again' : 'Draw a portrait')
      + (paid ? ` (${inCents(paid.cents)})` : '')),
    el('button', {
      class: 'act ghost small',
      onClick: async () => {
        try {
          await writePerson({ name: npc.name, want: npc.want }, npc._face ? { portrait: npc._face } : {});
        } catch (err) { toast(String(err.message || err), 'bad'); return; }
        toast(`${npc.name} is in People now, hidden from the players and without their secret`, 'ok');
      },
    }, 'Add to People')));
  if (paid) {
    box.append(el('p', { class: 'muted', style: 'font-size:13px;margin:6px 0 0' },
      `The portrait is drawn by ${dealName(paid)}, from the rolled name and trait.`));
  }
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
