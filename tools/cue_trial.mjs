#!/usr/bin/env node
/**
 * "Say it another way", asked of a real model for a person to read.
 *
 *     node tools/cue_trial.mjs [--server http://127.0.0.1:7801] [--out out/cue-trial]
 *
 * How to run it, once for each model:
 *
 *   1. Start Ollama and pull the model.
 *   2. Choose it in Settings, under Writing, for "Say a person's reaction another way".
 *   3. Start Toon Anvil on this computer, with no table open, and run the line above.
 *
 * For each kind of person and each thing they can do it opens a made-up talk
 * and asks the running app what the DM's button asks: cueAsk() of
 * app/core/social.js, sent to /api/llm as the job `social_cue`. That job goes
 * to Ollama or nowhere. It writes <out>/<model>.md with every answer, how long
 * each took and a count of what is wrong with them. A second run with the same
 * model writes over the first.
 *
 * It asks only an app on this computer. It reads no campaign: the talk is made
 * up here. Whether the words are any good it cannot say. That is for whoever
 * reads the page.
 */

import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { cueAsk, cueFaults, cueFor, cueKept, openScene } from '../app/core/social.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const HERE = ['127.0.0.1', 'localhost', '[::1]'];
const MOST_FAULTY = 4;
const SAID = {
  empty: 'No words', room: 'No words, its room was used up first', number: 'A number in it', long: 'Longer than fits', thinking: "The model's own thoughts in it",
  preface: 'An opening of its own', list: 'A list',
};

const fail = (why) => { console.error(`${why} Nothing was written.`); process.exit(1); };

function argsOf(argv) {
  const out = { server: 'http://127.0.0.1:7801', out: path.join(ROOT, 'out', 'cue-trial') };
  for (let i = 0; i < argv.length; i += 2) {
    const name = argv[i].slice(2);
    if (!argv[i].startsWith('--') || !Object.hasOwn(out, name) || !argv[i + 1]) {
      fail('Use: node tools/cue_trial.mjs [--server http://127.0.0.1:7801] [--out <folder>].');
    }
    out[name] = argv[i + 1];
  }
  let at = null;
  try { at = new URL(out.server); } catch { /* said below */ }
  if (at?.protocol !== 'http:' || !HERE.includes(at.hostname)) fail('The app that is asked has to run on this computer, as http://127.0.0.1:7801 does.');
  return { ...out, server: at.origin };
}

/** The words of a talk: one file, or one for everybody and one for the DM. */
async function wordsOfTalks() {
  const read = async (name) => JSON.parse(await readFile(path.join(ROOT, 'app', 'data', name), 'utf8'));
  return { ...await read('social.json'), ...await read('social-dm.json').catch((err) => { if (err.code === 'ENOENT') return {}; throw err; }) };
}

/** What the button would ask, for every kind of person and every reaction. */
function asksOf(rules) {
  return Object.keys(rules.archetypes).flatMap((kind, k) => {
    // Each kind feels something else, so the asks differ in more than one word.
    const feels = [{ trust: 2 }, { respect: 3, suspicion: 1 }, { fear: -2 }, { affection: 3, trust: 1 }, { respect: -2 }, { fear: 4 }][k % 6];
    const { scene, refused } = openScene({ id: `scn-trial-${kind}`, state: 'ready', title: 'The toll at the bridge', cast: ['npc-trial'] },
      { 'npc-trial': { id: 'npc-trial', name: 'Tamsin Reed', social: { archetype: kind, int: 10, ...feels } } }, rules);
    if (refused) throw new Error(`the made-up talk does not open: ${refused}`);
    return Object.keys(rules.moves).map((move) => {
      const cue = cueFor(scene, 'npc-trial', move, `trial:${kind}:${move}`, rules);
      return { kind: rules.archetypes[kind].name, move: rules.moves[move].name, cue, ask: cueAsk(scene, 'npc-trial', cue, rules) };
    });
  });
}

async function askOne(server, ask) {
  const began = performance.now();
  let res;
  try {
    res = await fetch(`${server}/api/llm`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...ask, capability: 'social_cue' }) });
  } catch { return { gone: true }; }
  const body = await res.json().catch(() => ({}));
  return { status: res.status, body, seconds: (performance.now() - began) / 1000 };
}

/** Why the trial cannot go on, or null. An empty answer is an answer: it is counted. */
function stops({ gone, status, body }) {
  if (gone) return 'No answer from the app. Start Toon Anvil first, then run the trial.';
  if (status === 401 || status === 403) return 'A table is open. Close it, then run the trial.';
  if (body.ok || (body.provider === 'ollama' && body.usage)) return null;
  // With no service named, nobody was asked: the job is Ollama's or nobody's.
  return body.provider ? `The model could not be asked: ${body.error || `the app said ${status}`}`
    : 'No model on this computer answered. Start Ollama and pull a model, then run the trial again.';
}

const quoted = (text) => `> ${String(text).trim().replace(/[<\\]/g, '\\$&').replace(/\r?\n/g, '\n> ') || '(nothing)'}`;

function pageOf(rows, { model, here }) {
  const times = rows.map((r) => r.seconds);
  const faulty = rows.filter((r) => r.faults.length);
  const count = (f) => rows.filter((r) => r.faults.includes(f)).length;
  const cut = rows.filter((r) => r.cut).length;
  const lines = [`# "Say it another way", tried with ${model}`, '',
    `- On ${new Date().toISOString().slice(0, 10)}, with Toon Anvil as it stands in this folder.`,
    `- ${here ? 'Ollama ran on this computer.' : 'Ollama ran on another computer, as OLLAMA_URL says.'}`,
    `- Answers: ${rows.length}. The first took ${times[0].toFixed(1)} seconds, the slowest ${Math.max(...times).toFixed(1)}.`,
    `- With a fault: ${faulty.length} of ${rows.length}. ${faulty.length <= MOST_FAULTY ? 'That is few enough' : 'That is too many'} to name this model `
      + `in the changelog (at most ${MOST_FAULTY})${faulty.length <= MOST_FAULTY ? ', if the words read well too' : ''}.`,
    ...Object.entries(SAID).map(([f, words]) => `  - ${words}: ${count(f)}`),
    `- Stopped in the middle: ${cut}. The DM is told so, and it is not counted as a fault.`, '',
    'The count is a guide. A fair line may have a colon of its own. Read them all: are they lines you would play somebody by?', ''];
  let kind = null;
  for (const r of rows) {
    if (r.kind !== kind) { kind = r.kind; lines.push(`## ${kind}`, ''); }
    const beside = [...r.faults.map((f) => SAID[f].toLowerCase()), r.cut && 'stopped in the middle'].filter(Boolean).join(', ');
    lines.push(`**${r.move}** (${r.seconds.toFixed(1)} seconds)${beside ? `: ${beside}` : ''}`, '', `The app's line: ${r.cue}`, '', quoted(r.text), '');
  }
  lines.push('## What was asked', '', 'Every time first:', '', quoted(rows[0].ask.system), '', 'and then, for each:', '',
    ...rows.map((r) => `- ${r.ask.prompt}`), '');
  return `${lines.join('\n')}`;
}

const args = argsOf(process.argv.slice(2));
let asks;
try { asks = asksOf(await wordsOfTalks()); } catch (err) { fail(`The words for talks could not be used: ${err.message}.`); }
const rows = [];
let first = null;
for (const one of asks) {
  // One after the other: a model on a desk does one thing at a time.
  // eslint-disable-next-line no-await-in-loop
  const got = await askOne(args.server, one.ask);
  const why = stops(got);
  if (why) fail(why);
  first ||= got.body;
  if (got.body.model !== first.model) fail('Another model was chosen while the trial ran.');
  const text = got.body.ok ? got.body.text : '';
  const words = cueKept(text);
  const cut = got.body.cut === true;
  rows.push({ ...one, text, seconds: got.seconds, cut: Boolean(words) && cut, faults: words ? cueFaults(text) : [cut ? 'room' : 'empty'] });
  if (process.stderr.isTTY) process.stderr.write(`\r${rows.length} of ${asks.length}`);
}
if (process.stderr.isTTY) process.stderr.write('\n');
const file = path.join(args.out, `${String(first.model).replace(/[^\w.-]+/g, '-').replace(/^[.-]+/, '') || 'model'}.md`);
await mkdir(args.out, { recursive: true });
await writeFile(file, pageOf(rows, first), 'utf8');
console.log(`${rows.length} answers from ${first.model}, ${rows.filter((r) => r.faults.length).length} with a fault. Read them in ${file}`);
