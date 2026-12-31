/**
 * Setup as a top-level mode - the table, the forge, the workshop.
 *
 * Redraws on table changes (players joining, the forge flipping); the
 * homebrew workshop inside owns its own state and survives the redraws.
 */

import { el, keeping } from '../../core/store.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { activeCampaign } from '../../core/campaign.js';
import * as setup from './setup.js';
import { afterPress } from '../../ui/press.js';
import { makeCtx } from './shared.js';

export const title = 'Setup';

let container = null;
let unsubscribe = null;

export async function render(root) {
  container = root;
  const feed = live.fromHere();
  await draw();

  if (unsubscribe) unsubscribe();
  unsubscribe = feed.subscribe(['table'], async () => {
    // #view is always connected; the guard is whether Setup still owns it.
    if (container.dataset.rendered !== 'dm-setup') {
      unsubscribe?.(); unsubscribe = null; return;
    }
    // The shell asks who is here at this same moment, and its answer came after
    // the drawing: "Nobody has joined yet" stood there with a player in.
    await session.refresh().catch(() => {});
    if (container.dataset.rendered === 'dm-setup') await draw(true);
  });
}

/** `news`: nobody here asked for it, so a button that is being pressed is not taken away under the finger. */
async function draw(news = false) {
  const campaign = await activeCampaign().catch(() => null);      // before the screen is emptied
  if (news === true) {
    await new Promise((up) => { afterPress(up); });
    if (container.dataset.rendered !== 'dm-setup') return;
  }
  // render() is done in one go once the workshop is loaded, so what somebody
  // is typing when a player joins is put back in the same breath.
  await keeping(container, () => {
    const box = el('div', {});
    container.replaceChildren(box);
    return setup.render(box, { ...makeCtx({ redraw: draw }), campaign });
  });
}
