/**
 * A recorded bed of the DM's own, going round without a gap: its last second is
 * laid over its first, so it does not matter what the MP3 has at its ends.
 */
import { decode, own, ownBytes } from './sfx.js';

const OVER = 1;             // seconds
const LOUD = 0.05;          // about what the made ones come to
const MOST = 6;             // a very quiet one is not blown up beyond this

export function rounded(ctx, buf) {
  const over = Math.floor(Math.min(OVER, buf.duration / 4) * buf.sampleRate);
  const long = buf.length - over;
  const out = ctx.createBuffer(buf.numberOfChannels, long, buf.sampleRate);
  let sum = 0;
  for (let ch = 0; ch < buf.numberOfChannels; ch += 1) {
    const from = buf.getChannelData(ch);
    const to = out.getChannelData(ch);
    to.set(from.subarray(0, long));
    for (let i = 0; i < over; i += 1) {
      const t = i / over;
      to[i] = from[i] * Math.sqrt(t) + from[long + i] * Math.sqrt(1 - t);
    }
    for (let i = 0; i < long; i += 16) sum += to[i] * to[i];
  }
  const rms = Math.sqrt(sum / (buf.numberOfChannels * Math.ceil(long / 16)));
  return { round: out, gain: rms ? Math.min(MOST, LOUD / rms) : 0 };
}

let last = null;            // { key, made }: one is kept, for they are large

export async function loadBed(ctx, id) {
  const row = own(id);
  const key = `${id} ${row?.v}`;
  if (last?.key !== key) last = { key, made: rounded(ctx, await decode(ctx, await ownBytes(id))) };
  const { round, gain } = last.made;
  return { start(out, volume = 1) {
    const src = ctx.createBufferSource();
    src.buffer = round;
    src.loop = true;
    const g = ctx.createGain();
    g.gain.value = 0;
    g.gain.setTargetAtTime(gain * volume * (row?.volume ?? 1), ctx.currentTime, 0.4);
    src.connect(g).connect(out);
    src.start(0);
    return () => { g.gain.cancelScheduledValues(ctx.currentTime); g.gain.setTargetAtTime(0, ctx.currentTime, 0.15); src.stop(ctx.currentTime + 1); };
  } };
}
