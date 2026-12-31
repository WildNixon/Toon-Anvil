/**
 * THE DM'S SPOKEN NOTE: the microphone while a button is held, and the words
 * back from whisper.cpp on this computer (tools/spoken.py).
 *
 * The microphone is opened when the button goes down and shut when it comes up.
 * The sound is in memory between the two, goes to our own server and from there
 * to the program beside it, and is kept nowhere. It is never the browser's own
 * speech recognition: that one sends the voice to a company.
 */

import { authHeaders, db, serverBase } from './db.js';
import { canListen, openMic } from './speak.js';

export const MOST_MS = 120000;       // as MOST_SECONDS in tools/spoken.py
const RATE = 16000;                  // what whisper hears

/** Can this device record a note at all? */
export const canRecord = () => canListen() && typeof MediaRecorder === 'function' && typeof OfflineAudioContext === 'function';

/** { found, at, elsewhere } as the server says, or null when nobody can say. A player is refused. */
export async function whisperHere({ fresh = false } = {}) {
  if (db.mode !== 'server') return null;
  try {
    const res = await fetch(`${serverBase()}/api/spoken${fresh ? '?fresh=1' : ''}`, { headers: authHeaders() });
    return res.ok ? await res.json() : null;
  } catch { return null; }
}

/** The samples as a WAV file: one voice, 16 bits. */
export function wavOf(samples, rate = RATE) {
  const out = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const word = (at, text) => [...text].forEach((c, i) => out.setUint8(at + i, c.charCodeAt(0)));
  word(0, 'RIFF'); out.setUint32(4, 36 + samples.length * 2, true); word(8, 'WAVEfmt ');
  out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true);
  word(36, 'data'); out.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i += 1) out.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, samples[i])) * 32767), true);
  return new Uint8Array(out.buffer);
}

/** Many voices as one, cut to the two minutes. */
export function oneVoice(channels, most = (MOST_MS / 1000) * RATE) {
  const n = Math.min(most, channels[0]?.length || 0);
  const out = new Float32Array(n);
  for (const c of channels) for (let i = 0; i < n; i += 1) out[i] += c[i] / channels.length;
  return out;
}

async function toWav(blob) {
  // It is read at the rate of the context, so what comes out is what whisper hears.
  const sound = await new OfflineAudioContext(1, RATE, RATE).decodeAudioData(await blob.arrayBuffer());
  return wavOf(oneVoice(Array.from({ length: sound.numberOfChannels }, (_, i) => sound.getChannelData(i))));
}

function base64(bytes) {
  let out = '';
  for (let i = 0; i < bytes.length; i += 32768) out += String.fromCharCode(...bytes.subarray(i, i + 32768));
  return btoa(out);
}

/**
 * Listen until stop(). { ok, stop } or { ok: false, reason }. stop() shuts the
 * microphone and resolves the WAV, or null when there was nothing to hear.
 */
export async function listen() {
  const got = await openMic();
  if (!got.stream) return { ok: false, reason: got.reason };
  const shut = () => got.stream.getTracks().forEach((t) => t.stop());
  let rec;
  const parts = [];
  try {
    rec = new MediaRecorder(got.stream);
    rec.addEventListener('dataavailable', (e) => { if (e.data?.size) parts.push(e.data); });
    rec.start();
  } catch (err) {
    shut();
    return { ok: false, reason: `The microphone could not be recorded: ${err?.message || err}` };
  }
  let done = null;
  const stop = () => {
    done ||= new Promise((resolve) => {
      const end = () => { shut(); resolve(parts.length ? toWav(new Blob(parts, { type: rec.mimeType })).catch(() => null) : null); };
      // Unplugged while it listened: it has stopped by itself.
      if (rec.state === 'inactive') { end(); return; }
      rec.addEventListener('stop', end, { once: true });
      rec.stop();
    });
    return done;
  };
  return { ok: true, stop };
}

/** The words of it: { ok, text } or { ok: false, reason }. */
export async function writeDown(wav) {
  try {
    const res = await fetch(`${serverBase()}/api/spoken`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeaders() }, body: JSON.stringify({ sound: base64(wav) }) });
    const said = await res.json().catch(() => ({}));
    return res.ok && typeof said.text === 'string' ? { ok: true, text: said.text } : { ok: false, reason: said.error || `The server said ${res.status}.` };
  } catch { return { ok: false, reason: 'The server is not answering, so the note was not written down. Say it again.' }; }
}
