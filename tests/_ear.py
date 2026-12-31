"""What a screen plays, by name. Every sound of the app's list lies in the DM's folder, each a copy of a
free one, so that nothing of anybody's own is in the repo and each name still has a sound to itself."""
import json
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
MP3 = (APP / "assets/sfx/crit.mp3").read_bytes()
NAMES = json.loads((APP / "data/sound-prompts.json").read_text(encoding="utf-8"))["sounds"]

LISTEN = """async (names) => {
  const [s, a] = await Promise.all([import('/core/sfx.js'), import('/core/audio.js')]);
  a.setEnabled(true); a.unlock();
  for (const end = Date.now() + 8000; a.context()?.state !== 'running';) { if (Date.now() > end) throw new Error('no sound here'); await new Promise((r) => setTimeout(r, 30)); }
  await s.pack();
  const of = new Map();
  for (const id of names) { const got = await s.load(id).catch(() => null); if (got) of.set(got.buf, id); }
  window.heard = [];
  if (!window.listening) {
    window.listening = true;
    const start = AudioBufferSourceNode.prototype.start;
    AudioBufferSourceNode.prototype.start = function (...x) { if (window.nameOf.has(this.buffer)) window.heard.push(window.nameOf.get(this.buffer)); return start.apply(this, x); };
  }
  window.nameOf = of;
}"""


def fill(sandbox, *names, body=MP3):
    """These lie in the DM's folder, or all of them. Before a screen is opened."""
    folder = sandbox.data / "sounds"
    folder.mkdir(exist_ok=True)
    for name in names or NAMES:
        (folder / f"{name}.mp3").write_bytes(body)


def listen(page):
    page.evaluate(LISTEN, [n for n, v in NAMES.items() if not v.get("loop")])


def heard(page):
    """What was played since the last time it was asked."""
    return page.evaluate("() => window.heard.splice(0)")
