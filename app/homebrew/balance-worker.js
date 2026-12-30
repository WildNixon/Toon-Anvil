/**
 * One lane of "Balance all", beside the page: the campaigns run here and the
 * screen stays free. It is told { brew, sibling, own, campaign } and says { result } or
 * { error }, one at a time. The page closes it to stop it.
 */

import { judge } from '../sim/judge.js';

self.onmessage = async ({ data }) => {
  try {
    self.postMessage({ result: await judge(data.brew, { sibling: data.sibling, own: data.own, campaign: data.campaign || null }) });
  } catch (err) {
    self.postMessage({ error: err.message });
  }
};
self.postMessage({ ready: true });
