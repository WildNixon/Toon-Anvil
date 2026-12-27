"""Make every size of Toon Anvil's icon from one picture.

docs/icon-mark.png is the master: the anvil and the die, with nothing
behind them. A new icon gets new file names here, in app/index.html, in
app/manifest.webmanifest and in app/sw.js, because a phone that has the app
keeps a file of the same name.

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
BIG = 1024                      # drawn on this, where a pixel of the picture is whole, then shrunk


def draw_icon(size: int, *, times: int, ground=(0, 0, 0, 0)) -> Image.Image:
    """`times`: how large a pixel of the picture is on the big sheet."""
    with Image.open(ROOT / "docs" / "icon-mark.png") as mark:
        mark = mark.convert("RGBA")
    mark = mark.resize((mark.width * times, mark.height * times), Image.Resampling.NEAREST)
    sheet = Image.new("RGBA", (BIG, BIG), ground)
    sheet.alpha_composite(mark, ((BIG - mark.width) // 2, (BIG - mark.height) // 2))
    # Half of the big sheet keeps every edge sharp. Other sizes need smoothing.
    way = Image.Resampling.NEAREST if size == BIG // 2 else Image.Resampling.LANCZOS
    return sheet.resize((size, size), way)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    targets = [
        ("anvil-32.png", 32, {"times": 10}),                              # the tab of a browser
        ("anvil-180.png", 180, {"times": 8, "ground": CREAM}),            # an iPhone's home screen
        ("anvil-192.png", 192, {"times": 8, "ground": CREAM}),
        ("anvil-512.png", 512, {"times": 8, "ground": CREAM}),
        # A launcher cuts this one to a circle, so the art stays well inside.
        ("anvil-maskable.png", 512, {"times": 6, "ground": CREAM}),
    ]
    for name, size, how in targets:
        path = OUT / name
        img = draw_icon(size, **how)
        (img.convert("RGB") if "ground" in how else img).save(path, "PNG", optimize=True)
        print(f"  wrote {name:<22} {size}x{size}  {path.stat().st_size:>7,} B")
    # For the Windows shortcuts. Each size is shrunk from the big sheet by itself.
    sizes = [16, 24, 32, 48, 64, 128, 256]
    drawn = [draw_icon(n, times=10) for n in sizes]
    ico = OUT / "toon-anvil.ico"
    drawn[-1].save(ico, "ICO", sizes=[(n, n) for n in sizes], append_images=drawn[:-1])
    print(f"  wrote {ico.name:<22} {len(sizes)} sizes  {ico.stat().st_size:>7,} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
