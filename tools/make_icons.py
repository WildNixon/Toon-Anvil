"""Make every size of Toon Anvil's icon from one picture.

docs/logo-mark.png is the master: the mark of app/assets/logo/mark-player.svg,
1024 wide, with nothing behind it. Pillow cannot read an SVG, so when the mark
changes, open the SVG in a browser at that size and save it over the master.
A new icon gets new file names here, in app/index.html, app/sim/*.html,
app/manifest.webmanifest, app/sw.js and tools/session.py, because a phone that
has the app keeps a file of the same name. The .ico keeps its name: shortcuts
already on a desktop point at it.

    python tools/make_icons.py
"""
from __future__ import annotations

from pathlib import Path

try:
    from PIL import Image
except ImportError as exc:
    import extras
    extras.stop(exc, "tools/make_icons.py")

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "icons"
CREAM = (255, 244, 214, 255)
BIG = 1024                      # put together on this, then shrunk


def draw_icon(size: int, *, part: float = 1, ground=(0, 0, 0, 0)) -> Image.Image:
    """`part`: how much of the icon's width the mark takes."""
    wide = round(BIG * part)
    with Image.open(ROOT / "docs" / "logo-mark.png") as mark:
        mark = mark.convert("RGBA").resize((wide, wide), Image.Resampling.LANCZOS)
    sheet = Image.new("RGBA", (BIG, BIG), ground)
    sheet.alpha_composite(mark, ((BIG - wide) // 2, (BIG - wide) // 2))
    return sheet.resize((size, size), Image.Resampling.LANCZOS)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    targets = [
        ("helm-32.png", 32, {}),                                         # the tab of a browser
        ("helm-180.png", 180, {"part": .76, "ground": CREAM}),           # an iPhone's home screen
        ("helm-192.png", 192, {"part": .76, "ground": CREAM}),
        ("helm-512.png", 512, {"part": .76, "ground": CREAM}),
        # A launcher cuts this one to a circle, so the art stays well inside.
        ("helm-maskable.png", 512, {"part": .62, "ground": CREAM}),
    ]
    for name, size, how in targets:
        path = OUT / name
        img = draw_icon(size, **how)
        (img.convert("RGB") if "ground" in how else img).save(path, "PNG", optimize=True)
        print(f"  wrote {name:<22} {size}x{size}  {path.stat().st_size:>7,} B")
    # For the Windows shortcuts. Each size is shrunk from the big sheet by itself.
    sizes = [16, 24, 32, 48, 64, 128, 256]
    drawn = [draw_icon(n) for n in sizes]
    ico = OUT / "toon-anvil.ico"
    drawn[-1].save(ico, "ICO", sizes=[(n, n) for n in sizes], append_images=drawn[:-1])
    print(f"  wrote {ico.name:<22} {len(sizes)} sizes  {ico.stat().st_size:>7,} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
