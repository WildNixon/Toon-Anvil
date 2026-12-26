/**
 * The corpus, read through the real import: adapter, mapping, effects.
 *
 * 107 subclasses by different authors, in a different rules era, none of them
 * written to our conventions. "Rebuild corpus vectors" in sim.html measures
 * them (vectors.js). What does not import is named with its reason.
 */

import { parse } from '../homebrew/adapters.js';
import { suggestAll, acceptSuggestions, mappingStats } from '../homebrew/mapping.js';
import { serverBase } from '../core/db.js';
import { authHeaders } from '../core/session.js';

/** Load the corpus index and every archetype file. */
export async function loadCorpus() {
  const listing = await (await fetch(`${serverBase()}/api/drop?peek=1`, { headers: authHeaders() })).json();
  // Skip the corpus index - it is metadata, not an archetype, and counting it
  // as a failed ingest overstates the failure rate.
  const files = (listing.files || []).filter(
    (f) => f.origin === 'corpus' && !f.name.startsWith('_'),
  );
  const out = [];
  for (const f of files) {
    try {
      const json = await (await fetch(`${serverBase()}${f.url}`, { headers: authHeaders() })).json();
      out.push({ file: f.name, json });
    } catch (err) {
      out.push({ file: f.name, error: err.message });
    }
  }
  return out;
}

/**
 * Ingest + map one archetype.
 * Returns a per-entry record, including for failures - never throws.
 */
export function ingestOne(entry) {
  const base = { file: entry.file };
  if (entry.error) return { ...base, ok: false, stage: 'fetch', error: entry.error };

  let brew;
  try {
    brew = parse('open5e', entry.json);
  } catch (err) {
    return { ...base, ok: false, stage: 'adapter', error: err.message };
  }

  if (!brew.features.length) {
    return {
      ...base, ok: false, stage: 'extract', name: brew.name, class: brew.class,
      error: 'no features extracted',
      descChars: (entry.json.desc || '').length,
    };
  }

  let mapped;
  try {
    mapped = acceptSuggestions(suggestAll(brew));
  } catch (err) {
    return { ...base, ok: false, stage: 'mapping', name: brew.name, error: err.message };
  }

  const stats = mappingStats(mapped);
  const effectTypes = {};
  for (const f of mapped.features) {
    for (const e of f.effects || []) {
      if (e.type !== 'narrative_only') {
        effectTypes[e.type] = (effectTypes[e.type] || 0) + 1;
      }
    }
  }

  return {
    ...base,
    ok: true,
    id: mapped.id,
    name: mapped.name,
    class: mapped.class,
    document: entry.json.source?.document || null,
    licenseUrl: entry.json.source?.licenseUrl || null,
    adapter: mapped.adapter,
    fidelity: mapped.fidelity,
    features: stats.features,
    live: stats.live,
    unmapped: stats.unmapped,
    effects: stats.effects,
    coverage: stats.features ? stats.live / stats.features : 0,
    effectTypes,
    levels: mapped.features.map((f) => f.level),
    brew: mapped,
  };
}
