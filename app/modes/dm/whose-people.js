import { el, toast } from '../../core/store.js';
import { notSaved } from '../../core/db.js';
import { place, unplaced } from '../../core/campaign.js';

/**
 * "Which campaign do these people belong to?" Asked once, of the DM, about
 * people saved before each campaign had a cast of its own. Until it is
 * answered they are in every campaign, as they were. Null: nothing to ask.
 */
export function peopleQuestion({ people, campaign, after, inside = false }) {
  const who = unplaced(people);
  if (!campaign || !who.length) return null;
  const names = who.slice(0, 6).map((n) => n.name || n.id).join(', ');
  const buttons = [];
  const answer = (label, look, to) => {
    const b = el('button', { class: `act small ${look}`, onClick: async () => {
      buttons.forEach((x) => { x.disabled = true; });
      try { await place(who, to); } catch (err) { toast(notSaved(err), 'bad'); }
      await after();
    } }, label);
    buttons.push(b);
    return b;
  };
  return el('div', { class: inside ? 'strip book-notice' : 'panel rivets', 'data-whose-people': '' },
    el('h3', {}, 'Which campaign do these people belong to?'),
    el('p', {}, `${names}${who.length > 6 ? ` and ${who.length - 6} more` : ''}. `
      + 'They were saved before each campaign had its own people, so they are in all of them.'),
    el('div', { class: 'btnrow' },
      answer(`All of them to ${campaign.name || 'this campaign'}`, '', campaign.id),
      answer('Leave them in every campaign', 'ghost', null)));
}
