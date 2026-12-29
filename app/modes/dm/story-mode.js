/**
 * Story as a top-level mode - the party's record, live.
 *
 * Redraws when events land or characters change (the name column reads the
 * roster). Read-only by design; the lens module says why.
 */

import * as live from '../../core/live.js';
import * as story from './story.js';

export const title = 'Story';

let container = null;
let unsubscribe = null;
let again = 0;

export async function render(root) {
  container = root;
  const feed = live.fromHere();
  await story.render(root);

  if (unsubscribe) unsubscribe();
  unsubscribe = feed.subscribe(['events', 'characters', 'pages', 'campaigns'], async (news) => {
    // #view is always connected; the guard is whether Story still owns it.
    if (container.dataset.rendered !== 'dm-story') {
      unsubscribe?.(); unsubscribe = null; return;
    }
    // Quests are pages, and a suggestion is told as one (serve.py).
    await story.hear(news);
    // The line that says who was told something comes a moment after the page,
    // and nothing announces it, because that would tell the others.
    if (news.gap || news.changes.some((c) => c.kind !== 'pages')) return;
    clearTimeout(again);
    again = setTimeout(() => { if (container.dataset.rendered === 'dm-story') story.hearLate().catch(() => {}); }, 1500);
  });
}
