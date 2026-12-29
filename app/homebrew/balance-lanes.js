/**
 * Where the campaigns of "Balance all" run: in workers beside the page, and on
 * the page itself where a browser has no such workers, with a breath after each
 * campaign so that a press still counts.
 */

import { CLOSED, STOPPED } from './balance.js';

/** The page draws and hears a press. A hidden tab breathes slowly, and so it measures slowly. */
const breath = () => new Promise((go) => { setTimeout(go, 0); });

/** Runs on the page. */
export function pageLane() {
  let stop = null;
  let closed = false;
  return {
    async measure(brew, sibling, own = null, campaign = null) {
      const { judge } = await import('../sim/judge.js');
      const stopped = new Promise((_, no) => { stop = () => no(new Error(STOPPED)); });
      if (closed) throw new Error(STOPPED);
      const pause = async () => { await breath(); if (closed) throw new Error(STOPPED); };
      const work = judge(brew, { sibling, pause, own, campaign });
      work.catch(() => {});               // when it was stopped, nobody waits for it any more
      return Promise.race([work, stopped]);
    },
    close() { closed = true; stop?.(); },
  };
}

/** Runs in a worker. When that cannot be had, `instead()` gives another lane or null. */
function workerLane(instead) {
  let worker = null;
  let other = null;
  let job = null;
  let closed = false;
  let ready = false;
  const settle = (how, value) => { const j = job; job = null; j?.[how](value); };
  // The modules of a worker wait for their data as they load, and a message that
  // comes meanwhile is lost: so nothing is sent before it says that it is there.
  const send = () => { if (ready && job) worker.postMessage({ brew: job.brew, sibling: job.sibling, own: job.own, campaign: job.campaign }); };
  const broken = () => {
    if (closed || other) return;
    worker?.terminate();
    worker = null;
    other = instead();
    const j = job;
    job = null;
    if (!j) return;
    if (other) other.measure(j.brew, j.sibling, j.own, j.campaign).then(j.ok, j.no); else j.no(new Error(CLOSED));
  };
  try {
    worker = new Worker(new URL('./balance-worker.js', import.meta.url), { type: 'module' });
    worker.onmessage = ({ data }) => {
      if (data.ready) { ready = true; send(); } else if (data.result) settle('ok', data.result);
      else if (data.error) settle('no', new Error(data.error));
    };
    worker.onerror = (e) => { e.preventDefault?.(); broken(); };
    worker.onmessageerror = broken;
  } catch { broken(); }
  return {
    measure(brew, sibling, own = null, campaign = null) {
      if (closed) return Promise.reject(new Error(STOPPED));
      if (!worker && !other) return Promise.reject(new Error(CLOSED));
      if (other) return other.measure(brew, sibling, own, campaign);
      return new Promise((ok, no) => {
        job = { ok, no, brew, sibling, own, campaign };
        send();
      });
    },
    close() {
      closed = true;
      worker?.terminate();
      other?.close();
      settle('no', new Error(STOPPED));
    },
  };
}

/** Two where the computer has cores to spare, so that the page and the server keep theirs. */
export const lanesHere = () => ((navigator.hardwareConcurrency || 1) >= 4 ? 2 : 1);
export function openLanes() {
  let taken = false;
  const instead = () => { if (taken) return null; taken = true; return pageLane(); };
  return Array.from({ length: lanesHere() }, () => workerLane(instead));
}
