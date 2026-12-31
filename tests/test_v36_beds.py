"""The ambient sounds on the DM's Stage: each plays, they change over, and nothing is left when they stop.

What they sound like is measured in the gym (six_beds_are_six_sounds).
"""

from __future__ import annotations

import unittest

import tests.test_words as words
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

NAMES = {"rain": "Rain", "wind": "Wind", "tavern": "Tavern murmur", "cave": "Cave drip", "fire": "Fireside", "sea": "Sea"}

# Every source that is started and not over yet, and the timers that are running.
COUNT = """() => {
  window.sources = new Set(); window.timers = new Map();
  const start = AudioScheduledSourceNode.prototype.start;
  const own = AudioBufferSourceNode.prototype.start;
  const seen = (node) => { if (node.buffer && node.buffer.length < 2) return;
    window.sources.add(node); node.addEventListener('ended', () => window.sources.delete(node)); };
  AudioScheduledSourceNode.prototype.start = function (...a) { seen(this); return start.apply(this, a); };
  AudioBufferSourceNode.prototype.start = function (...a) { seen(this); return own.apply(this, a); };
  const set = window.setInterval, clear = window.clearInterval;
  window.setInterval = (fn, ms, ...a) => { const id = set(fn, ms, ...a); if (/beds\\.js/.test(new Error().stack)) window.timers.set(id, ms); return id; };
  window.clearInterval = (id) => { window.timers.delete(id); clear(id); };
  window.level = async () => {
    const audio = await import('/core/audio.js');
    const ctx = audio.context();
    if (!window.ear) { window.ear = ctx.createAnalyser(); audio.master().connect(window.ear); }
    const x = new Float32Array(2048); let most = 0;
    for (let i = 0; i < 12; i += 1) { window.ear.getFloatTimeDomainData(x); for (const v of x) most = Math.max(most, Math.abs(v)); await new Promise((r) => setTimeout(r, 40)); }
    return most;
  };
}"""


class OnTheStage(Screens):
    def stage(self):
        self.host()
        page = self.open("dm-stage", role="dm", token=self.dm)
        page.set_viewport_size({"width": 1300, "height": 900})
        page.evaluate(COUNT)
        return page

    def pressed(self, page, name):
        return page.locator("main button[aria-pressed]", has_text=name).get_attribute("aria-pressed")

    def test_each_plays_and_they_change_over(self):
        page = self.stage()
        for bed, name in NAMES.items():
            self.press(page, name)
            self.until(page, "() => window.timers.size === 1 && window.sources.size > 2")
            self.assertEqual(self.pressed(page, name), "true")
            self.assertEqual(page.evaluate("async () => (await import('/core/providers.js')).nowPlaying()"), bed)
            self.until(page, "async () => await window.level() > 0.002")
        self.press(page, "Quiet")
        self.assertEqual(page.evaluate("() => window.timers.size"), 0)
        self.until(page, "() => window.sources.size === 0")
        self.until(page, "async () => await window.level() < 0.0001")
        self.assertEqual(page.crashed, [])

    def test_two_quick_taps_leave_one_sound(self):
        page = self.stage()
        page.evaluate("""() => { const tap = (name) => [...document.querySelectorAll('main button[aria-pressed]')].find((b) => b.textContent === name).click();
          tap('Rain'); tap('Sea'); tap('Wind'); }""")
        self.until(page, "() => window.timers.size === 1")
        page.wait_for_timeout(600)
        self.assertEqual(page.evaluate("() => window.timers.size"), 1)
        self.assertEqual(self.pressed(page, "Wind"), "true")
        # Taken back before it had come: it must not start afterwards.
        page.evaluate("""() => { const tap = (name) => [...document.querySelectorAll('main button')].find((b) => b.textContent === name).click();
          tap('Quiet'); tap('Rain'); tap('Quiet'); }""")
        self.until(page, "() => window.sources.size === 0 && window.timers.size === 0")

    def test_the_volume_and_a_page_in_the_background(self):
        page = self.stage()
        self.press(page, "Rain")
        self.until(page, "async () => await window.level() > 0.002")
        page.evaluate("async () => (await import('/core/audio.js')).setVolume(0)")
        self.until(page, "async () => await window.level() < 0.0001")
        page.evaluate("async () => (await import('/core/audio.js')).setVolume(0.8)")
        self.until(page, "async () => await window.level() > 0.002")
        page.evaluate("""() => { Object.defineProperty(document, 'hidden', { get: () => window.away, configurable: true });
          window.away = true; document.dispatchEvent(new Event('visibilitychange')); }""")
        self.until(page, "async () => (await import('/core/audio.js')).context().state === 'suspended'")
        page.wait_for_timeout(800)
        before = page.evaluate("() => window.sources.size")
        page.wait_for_timeout(2500)
        self.assertLessEqual(page.evaluate("() => window.sources.size"), before, "nothing piles up behind a hidden page")
        page.evaluate("() => { window.away = false; document.dispatchEvent(new Event('visibilitychange')); }")
        self.until(page, "async () => await window.level() > 0.002")

    def test_a_slow_phone_starts_each_without_a_stall(self):
        page = self.stage()
        page.context.new_cdp_session(page).send("Emulation.setCPUThrottlingRate", {"rate": 4})
        took = page.evaluate("""async (ids) => {
          const { BEDS } = await import('/core/providers.js');
          const { startBed } = await import('/core/beds.js');
          const out = {};
          // Five times, and the best one: this machine may be busy with something else.
          for (const id of [1, 2, 3, 4, 5].flatMap(() => ids)) {
            // A fresh context each time: the first sound of an evening makes the buffers too.
            const ctx = new AudioContext();
            const t = performance.now();
            const stop = startBed(ctx, ctx.destination, id, { gain: BEDS[id].gain });
            out[id] = Math.min(out[id] ?? 1e9, Math.round(performance.now() - t));
            stop();
            await ctx.close();
            await new Promise((r) => setTimeout(r, 200));
          }
          return out;
        }""", list(NAMES))
        print("start on a CPU slowed four times, ms:", took)
        self.assertLess(max(took.values()), 100, took)

    def test_one_that_cannot_be_fetched_says_so(self):
        page = self.stage()
        page.route("**/core/beds.js", lambda route: route.abort())
        self.press(page, "Rain")
        self.shows(page, "Rain could not be played", "body")
        self.assertEqual(self.pressed(page, "Rain"), "false")


if __name__ == "__main__":
    unittest.main()
