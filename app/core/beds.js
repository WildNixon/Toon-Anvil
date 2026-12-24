/**
 * The six ambient sounds, made in the browser: no recording, no key, no
 * network. Fetched by providers.js when the first one is played.
 *
 * Every sound is a few layers. A layer is a function that writes its next
 * piece on the audio clock and says when the piece after it is due, so uneven
 * times are uneven to the sample and a busy page is not heard. fill() writes
 * ahead. It is all that needs a timer live, and all that an offline render
 * needs, so what the gym measures is what the table hears.
 *
 * Nothing is a loop: the hiss is cut from one buffer at places chance picks,
 * and the rest is made of single events.
 */

const NOISE_S = 5;      // one buffer of hiss for all of them
const LOBE_S = 0.4;     // how long two cuts of it overlap
const AHEAD_S = 2.5;    // how far ahead a live bed is written
const TICK_MS = 700;

/* ---------- buffers: made once for a context ---------- */

const kept = new WeakMap();

function shared(ctx, name, make) {
  if (!kept.has(ctx)) kept.set(ctx, new Map());
  const mine = kept.get(ctx);
  if (!mine.has(name)) mine.set(name, make());
  return mine.get(name);
}

function filled(ctx, seconds, channels, write) {
  const buf = ctx.createBuffer(channels, Math.ceil(ctx.sampleRate * seconds), ctx.sampleRate);
  for (let c = 0; c < channels; c += 1) write(buf.getChannelData(c), ctx.sampleRate);
  return buf;
}

const hiss = (ctx) => shared(ctx, 'hiss', () => filled(ctx, NOISE_S, 1, (d) => {
  for (let i = 0; i < d.length; i += 1) d[i] = Math.random() * 2 - 1;
}));

/** Hundreds of tiny drops. As nodes they would be hundreds of nodes a second. */
const patter = (ctx) => shared(ctx, 'patter', () => filled(ctx, NOISE_S, 1, (d, rate) => {
  const noise = hiss(ctx).getChannelData(0);
  for (let n = 0; n < NOISE_S * 70; n += 1) {
    const at = Math.floor(Math.random() * (d.length - 400));
    const loud = 0.15 + 0.85 * Math.random() ** 3;
    const fade = Math.exp(-1 / (rate * (0.0008 + 0.0022 * Math.random())));
    let e = loud;
    for (let i = at; i < at + 400; i += 1) { d[i] += e * noise[i]; e *= fade; }
  }
}));

/** The echo of a room: noise that dies away. */
const roomOf = (ctx, seconds) => shared(ctx, `room${seconds}`, () => filled(ctx, seconds, 2, (d, rate) => {
  const fade = Math.exp(-5.5 / (rate * seconds));
  const noise = hiss(ctx).getChannelData(0);
  const from = Math.floor(Math.random() * (noise.length - d.length));
  let e = 1;
  for (let i = 0; i < d.length; i += 1) { d[i] = e * noise[from + i]; e *= fade; }
}));

const RISE = Float32Array.from({ length: 17 }, (_, i) => Math.sin((i / 16) * (Math.PI / 2)));
const FALL = RISE.slice().reverse();

/* ---------- one bed ---------- */

function bench(ctx, out, rng) {
  const live = new Set();
  const layers = [];
  const loops = [];
  const between = (lo, hi) => lo + (hi - lo) * rng();
  const node = (made, set = {}, to = null) => {
    for (const [k, v] of Object.entries(set)) {
      if (made[k] instanceof AudioParam) made[k].value = v; else made[k] = v;
    }
    if (to) made.connect(to);
    return made;
  };
  const gain = (value, to) => node(ctx.createGain(), { gain: value }, to);
  const filter = (type, frequency, Q, to) => node(ctx.createBiquadFilter(), { type, frequency, Q }, to);
  // Older Safari has no panner. It hears all of it in the middle.
  const pan = (where, to) => (ctx.createStereoPanner
    ? node(ctx.createStereoPanner(), { pan: where }, to) : gain(1, to));

  /** Five fixed places from left to right: for each event, one by chance. */
  const places = (to) => {
    const all = [-0.8, -0.4, 0, 0.4, 0.8].map((where) => pan(where, to));
    return () => all[Math.floor(rng() * all.length)];
  };

  /** Start a source, and let go of it and its own nodes when it has ended. */
  const play = (src, from, till, own = [], offset = 0) => {
    live.add(src);
    src.onended = () => { live.delete(src); for (const n of [src, ...own]) n.disconnect(); };
    if (src.buffer) src.start(from, offset); else src.start(from);
    if (till !== null) src.stop(till);
    return src;
  };

  /** One struck thing: `own` are the nodes only it uses, the last nearest the ear. */
  const struck = (t, { loud, fade, attack = 0.001, to }, source, own = []) => {
    const env = gain(0, to);
    env.gain.setValueAtTime(0, t);
    env.gain.linearRampToValueAtTime(loud, t + attack);
    env.gain.setTargetAtTime(0, t + attack, fade);
    (own[0] ? own[own.length - 1] : source).connect(env);
    play(source, t, t + attack + fade * 7, [...own, env], source.buffer ? between(0, NOISE_S - 1) : 0);
  };
  const tone = (t, hz, how, bend = 1, over = 0.03) => {
    const osc = node(ctx.createOscillator(), { frequency: hz });
    osc.frequency.setValueAtTime(hz, t);
    if (bend !== 1) osc.frequency.exponentialRampToValueAtTime(hz * bend, t + over);
    struck(t, how, osc);
  };
  const burst = (t, hz, Q, how) => {
    const f = filter('bandpass', hz, Q);
    const src = node(ctx.createBufferSource(), { buffer: hiss(ctx) }, f);
    struck(t, how, src, [f]);
  };

  /** Noise without end or loop: cuts from chance places, each fading into the next. */
  const stream = (to, buffer = hiss(ctx)) => layers.push({ at: 0, run(t) {
    const s = between(2.2, 4);
    const env = gain(0, to);
    env.gain.setValueCurveAtTime(RISE, t, LOBE_S);
    env.gain.setValueCurveAtTime(FALL, t + s - LOBE_S, LOBE_S);
    const src = node(ctx.createBufferSource(), { buffer, loop: true, playbackRate: between(0.94, 1.06) }, env);
    play(src, t, t + s, [env], between(0, NOISE_S - 1));
    return t + s - LOBE_S;
  } });
  /** Two of them, left and right, so that it is around you. */
  const wide = (to, buffer) => { stream(pan(-0.8, to), buffer); stream(pan(0.8, to), buffer); };

  /** A value that wanders and never stands still. */
  const wander = (param, lo, hi, least, most) => {
    param.value = between(lo, hi);
    layers.push({ at: 0, run(t) {
      const end = t + between(least, most);
      param.linearRampToValueAtTime(between(lo, hi), end);
      return end;
    } });
  };
  /** Something now and then: `run(t)` makes it, and the pause comes from chance. */
  const every = (least, most, run, first = between(0, most)) => layers.push({ at: first,
    run(t) { run(t); return t + between(least, most); } });

  const start = ctx.currentTime + 0.03;
  return {
    ctx, out, rng, between, node, gain, filter, pan, places, play, tone, burst, stream, wide, wander, every,
    layers, live, loops,
    room: (seconds, to) => node(ctx.createConvolver(), { buffer: roomOf(ctx, seconds) }, to),
    /** Write everything that is due before `until`, on the context's clock. */
    fill(until) {
      for (const layer of layers) {
        if (!layer.begun) { layer.begun = true; layer.at += start; }
        // After a long stall it goes on from now. What was missed is not made up for.
        if (layer.at < ctx.currentTime) layer.at = ctx.currentTime + 0.02;
        while (layer.at < until) layer.at = layer.run(layer.at);
      }
    },
  };
}

/* ---------- the six ---------- */

const MAKE = {
  /** Bright hiss that thickens and thins, a patter in it, and single drops on a sill. */
  rain(b) {
    const fall = b.gain(0.2, b.out);
    b.wander(fall.gain, 0.11, 0.3, 3, 7);
    const high = b.filter('highpass', 1700, 0.5, b.filter('lowpass', 7000, 0.4, fall));
    b.wide(high);
    b.wide(b.filter('bandpass', 420, 0.5, b.gain(0.3, b.out)));
    b.wide(b.filter('bandpass', 3600, 0.6, b.gain(0.9, b.out)), patter(b.ctx));
    const sill = b.places(b.out);
    b.every(0.12, 1.1, (t) => {
      const to = sill();
      const loud = b.between(0.1, 0.55);
      const hz = b.between(700, 2300);
      b.tone(t, hz, { loud, fade: b.between(0.01, 0.028), to }, 0.8);
      b.burst(t, hz * 2.4, 1.5, { loud: loud * 1.4, fade: 0.004, to });
    });
  },

  /** Gusts: they rise and fall over seconds, and the whistle climbs with them. */
  wind(b) {
    // Moving air has no hiss in it. That is what the sea has.
    const dark = b.filter('lowpass', 900, 0.5, b.filter('lowpass', 1300, 0.5, b.out));
    const low = b.filter('bandpass', 260, 0.7, b.gain(0.3, dark));
    const body = b.filter('bandpass', 420, 0.9, dark);
    const bodyGain = b.gain(0.1, body);
    b.wide(low);
    b.wide(bodyGain);
    const whistles = [[0.55, 1], [-0.5, 1.52]].map(([where, ratio]) => {
      const loud = b.gain(0, b.pan(where, b.out));
      // Two narrow filters in a row: one alone lets so much by that it hisses.
      const second = b.filter('bandpass', 600, 22, loud);
      const first = b.filter('bandpass', 600, 14, second);
      b.stream(first);
      return { loud, first, second, ratio };
    });
    b.layers.push({ at: 0, run(t) {
      const force = b.between(0.35, 1);
      const top = t + b.between(1.2, 3);
      const end = top + b.between(1.8, 4);
      const to = (param, peak, rest) => {
        param.linearRampToValueAtTime(peak, top);
        param.linearRampToValueAtTime(rest, end);
      };
      to(bodyGain.gain, 0.3 + 1.2 * force, b.between(0.12, 0.3));
      to(body.frequency, 380 + 480 * force, b.between(260, 360));
      for (const w of whistles) {
        const peak = (520 + 620 * force) * w.ratio * b.between(0.94, 1.06);
        const rest = b.between(400, 520) * w.ratio;
        to(w.first.frequency, peak, rest);
        to(w.second.frequency, peak, rest);
        to(w.loud.gain, 13 * force / w.ratio, 0.8);
      }
      return end;
    } });
  },

  /** A low room full of people who say nothing you can follow, and their mugs. */
  tavern(b) {
    const dull = b.filter('lowpass', 3200, 0.5, b.out);
    const echo = b.room(0.5, b.gain(0.11, dull));
    const hall = b.gain(1, dull);
    hall.connect(echo);
    b.wide(b.filter('bandpass', 380, 0.6, b.gain(0.09, b.out)));
    for (let i = 0; i < 10; i += 1) speaker(b, hall, i);
    const things = b.gain(1, b.out);
    things.connect(echo);
    const table = b.places(things);
    b.every(2.5, 8, (t) => (b.rng() < 0.7 ? mug : chair)(b, t, table()), b.between(1, 4));
  },

  /** Almost nothing: deep air, and a drop that the walls give back. */
  cave(b) {
    b.wide(b.filter('lowpass', 130, 0.7, b.gain(0.16, b.out)));
    const air = b.gain(0.02, b.out);
    b.wander(air.gain, 0.03, 0.08, 4, 9);
    b.wide(b.filter('bandpass', 340, 1.2, air));
    const wet = b.room(1.2, b.gain(0.16, b.out));
    const drip = b.gain(1, b.out);
    drip.connect(wet);
    // The same drop again from a far wall, duller each time it comes round.
    const back = b.node(b.ctx.createDelay(1), { delayTime: 0.31 });
    const dull = b.filter('lowpass', 1500, 0.5, b.gain(0.42, back));
    drip.connect(back);
    back.connect(dull);
    back.connect(b.pan(0.6, b.gain(0.5, b.out)));
    back.connect(wet);
    b.loops.push(back);
    const wall = b.places(drip);
    const drop = (t, loud) => {
      const hz = b.between(620, 1500);
      const to = wall();
      b.tone(t, hz * 1.3, { loud: loud * 0.5, fade: 0.004, to }, 0.7, 0.01);
      b.tone(t + 0.018, hz, { loud, fade: b.between(0.02, 0.045), attack: 0.003, to }, b.between(1.25, 1.7), 0.05);
    };
    b.every(1, 5.5, (t) => {
      const loud = b.between(0.25, 0.9);
      drop(t, loud);
      if (b.rng() < 0.3) drop(t + b.between(0.13, 0.4), loud * 0.5);
    }, b.between(0.3, 1.2));
  },

  /** A low roar, crackles that come in fits, a pop, and now and then a log that slips. */
  fire(b) {
    const roar = b.gain(0.4, b.out);
    b.wander(roar.gain, 0.35, 0.8, 0.15, 0.6);
    b.wide(b.filter('lowpass', 210, 0.6, roar));
    const breath = b.gain(0.05, b.out);
    b.wander(breath.gain, 0.12, 0.36, 0.2, 0.9);
    b.wide(b.filter('bandpass', 620, 0.6, breath));
    const hearth = b.places(b.out);
    const crackle = (t, most) => b.burst(t, b.between(1500, 6500), b.between(0.8, 3),
      { loud: 2.7 * most * b.between(0.12, 1) ** 2, fade: b.between(0.0008, 0.005), to: hearth() });
    const fit = (t, count, over, most) => { for (let i = 0; i < count; i += 1) crackle(t + over * b.rng(), most); };
    b.every(0.03, 0.5, (t) => crackle(t, 0.9));
    b.every(0.6, 3.2, (t) => fit(t, 4 + Math.floor(b.rng() * 12), b.between(0.15, 0.7), 1.3));
    b.every(1.2, 5, (t) => {
      const to = hearth();
      b.burst(t, b.between(900, 1900), 1, { loud: b.between(1.6, 2.8), fade: 0.006, to });
      b.tone(t, b.between(240, 420), { loud: b.between(0.4, 0.9), fade: 0.015, to }, 0.6);
    });
    b.every(14, 38, (t) => {
      b.tone(t, 105, { loud: 0.7, fade: 0.07, attack: 0.004, to: b.out }, 0.5, 0.15);
      b.burst(t, 300, 0.8, { loud: 0.9, fade: 0.05, attack: 0.003, to: b.out });
      fit(t + 0.05, 30, 1.1, 1.5);
    }, b.between(6, 15));
  },

  /** Waves: each swells, breaks and draws back in a time and a size of its own. */
  sea(b) {
    const shore = b.gain(2, b.out);
    b.wide(b.filter('lowpass', 480, 0.5, b.gain(0.75, b.out)));
    const wave = (t) => {
      const size = b.between(0.7, 1);
      const swell = b.between(2, 3.4);
      const crash = t + swell;
      const away = b.between(3.2, 5.4);
      const side = b.between(-0.5, 0.5);
      const part = (type, Q, points, freqs) => {
        const env = b.gain(0, shore);
        const p = b.pan(side, env);
        const f = b.filter(type, freqs[0][1], Q, p);
        env.gain.setValueAtTime(0, points[0][0]);
        f.frequency.setValueAtTime(freqs[0][1], points[0][0]);
        for (const [at, v] of points.slice(1)) env.gain.linearRampToValueAtTime(v * size, at);
        for (const [at, v] of freqs.slice(1)) f.frequency.linearRampToValueAtTime(v, at);
        const src = b.node(b.ctx.createBufferSource(),
          { buffer: hiss(b.ctx), loop: true, playbackRate: b.between(0.9, 1.1) }, f);
        b.play(src, points[0][0], points[points.length - 1][0] + 0.05, [f, p, env], b.between(0, NOISE_S - 1));
      };
      part('lowpass', 0.6, [[t, 0], [crash - 0.5, 0.5], [crash + 0.2, 1], [crash + 1, 0.3], [crash + away, 0]],
        [[t, 180], [crash, 620], [crash + 1.5, 420], [crash + away, 200]]);
      part('bandpass', 0.5, [[crash - 1.3, 0], [crash - 0.4, 0.12], [crash + 0.2, 0.5], [crash + 0.7, 0.26], [crash + away * 0.7, 0]],
        [[crash - 1.3, 700], [crash + 0.2, 2200], [crash + away * 0.7, 1000]]);
      // The foam: it stays when the wave is gone, and thins as it runs back.
      part('highpass', 0.5, [[crash - 0.5, 0], [crash + 0.6, 0.2], [crash + away * 0.6, 0.1], [crash + away + 1.2, 0]],
        [[crash - 0.5, 2600], [crash + away + 1.2, 6000]]);
    };
    b.every(6, 10, wave, 0);
  },
};

/* ---------- who sits in the tavern ---------- */

const VOWELS = [[730, 1090, 2440], [530, 1840, 2480], [300, 2200, 2950], [570, 840, 2410], [320, 870, 2240], [500, 1450, 2450]];

/** One guest: a hum through three formants, opened a syllable at a time. */
function speaker(b, to, i) {
  const high = i % 3 === 2;
  const base = high ? b.between(165, 215) : b.between(88, 135);
  const size = high ? 1.16 : 1;
  const near = i < 2 ? 1.3 : b.between(0.3, 0.6);
  const mouth = b.gain(0, b.pan(b.between(-0.85, 0.85), to));
  const formants = [[5, 0.8], [8, 1.1], [9, 0.6]].map(([Q, loud], n) => (
    b.filter('bandpass', VOWELS[5][n] * size, Q, b.gain(loud, mouth))));
  const hum = b.node(b.ctx.createOscillator(), { type: 'sawtooth', frequency: base });
  for (const f of formants) hum.connect(f);
  let begun = false;
  let left = 0;
  let count = 1;
  let laugh = false;
  let mood = 1;
  b.layers.push({ at: b.between(0, 1.5), run(t) {
    if (!begun) { begun = true; b.play(hum, t, null, [mouth, ...formants]); }
    if (left <= 0) {
      laugh = b.rng() < 0.07;
      count = laugh ? 5 + Math.floor(b.rng() * 4) : 3 + Math.floor(b.rng() * 11);
      left = count;
      mood = b.between(0.9, 1.2) * (laugh ? 1.3 : 1);
    }
    left -= 1;
    const dur = laugh ? b.between(0.15, 0.2) : b.between(0.11, 0.29);
    const vowel = laugh ? VOWELS[0] : VOWELS[Math.floor(b.rng() * VOWELS.length)];
    formants.forEach((f, n) => f.frequency.setTargetAtTime(vowel[n] * size, t, 0.03));
    // The voice sinks towards the end of what it says.
    hum.frequency.setTargetAtTime(base * mood * (0.86 + 0.24 * (left / count)) * b.between(0.93, 1.09), t, 0.04);
    mouth.gain.setTargetAtTime(near * b.between(0.45, 1), t, 0.018);
    mouth.gain.setTargetAtTime(left ? near * 0.06 : 0, t + dur * 0.62, laugh ? 0.02 : 0.03);
    return t + dur + (left ? 0 : b.between(0.4, 2.4));
  } });
}

function mug(b, t, side) {
  const hz = b.between(1500, 2300);
  const loud = b.between(0.04, 0.1);
  [1, 1.83, 2.71].forEach((n, i) => b.tone(t, hz * n, { loud: loud / (i + 1), fade: 0.07 / (i + 1), to: side }));
  b.tone(t, 190, { loud: loud * 3, fade: 0.02, to: side }, 0.7);
}

/** Wood over a stone floor: it sticks and slips. */
function chair(b, t, side) {
  const hz = b.between(330, 620);
  let at = t;
  for (let i = 0; i < 14; i += 1) {
    b.burst(at, hz * (1 + i * 0.02), 5, { loud: b.between(0.2, 0.5), fade: 0.012, attack: 0.004, to: side });
    at += b.between(0.018, 0.042);
  }
}

/* ---------- playing ---------- */

/** Build one on any context. Nothing sounds until fill() has written some of it. */
export function buildBed(ctx, to, id, { gain = 1, rng = Math.random } = {}) {
  const out = ctx.createGain();
  out.gain.value = 0;
  out.connect(to);
  const { fill, live, loops, layers, ...b } = bench(ctx, out, rng);
  MAKE[id]({ ...b, layers, loops });
  // It grows from nothing: a bed that starts at full volume is a jump-scare.
  out.gain.setTargetAtTime(gain, ctx.currentTime, 0.5);
  return {
    fill,
    live,
    /** Fade, end every source, and let go of the rest when the fade is over. */
    close() {
      const now = ctx.currentTime;
      layers.length = 0;
      out.gain.cancelScheduledValues(now);
      out.gain.setTargetAtTime(0, now, 0.12);
      for (const src of live) src.stop(now + 1);
      const last = ctx.createOscillator();
      last.onended = () => { for (const n of [out, ...loops]) n.disconnect(); };
      last.start(now);
      last.stop(now + 1.05);
    },
  };
}

/** Play one until the function this returns is called. */
export function startBed(ctx, to, id, how) {
  const bed = buildBed(ctx, to, id, how);
  // The audio clock stands still while the page is in the background, so
  // nothing piles up there.
  const write = () => bed.fill(ctx.currentTime + AHEAD_S);
  write();
  const timer = setInterval(write, TICK_MS);
  return () => { clearInterval(timer); bed.close(); };
}
