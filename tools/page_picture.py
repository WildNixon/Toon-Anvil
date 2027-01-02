"""One page of a PDF as a picture, for the DM who draws a map again after it.

The server runs this as a program of its own: a PDF that brings the drawing down
does not take the table with it. Nothing is written to the disk.

    python3 tools/page_picture.py FILE PAGE    the picture (JPEG) on stdout
"""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import time
from pathlib import Path

WIDE = 1400          # as wide as a large screen shows it, and a number on it can be read
TALLEST = 4200
PATIENCE = 20         # seconds


class NoPicture(Exception):
    """In words for the DM."""


def draw(path: Path, page: int) -> bytes:
    import pypdfium2                                           # noqa: PLC0415
    pdf = pypdfium2.PdfDocument(str(path))
    if not 1 <= page <= len(pdf):
        raise NoPicture(f"This book has {len(pdf)} pages.")
    w, h = pdf[page - 1].get_size()
    shot = pdf[page - 1].render(scale=min(WIDE / max(w, 1), TALLEST / max(h, 1))).to_pil().convert("RGB")
    out = io.BytesIO()
    shot.save(out, "JPEG", quality=82)
    return out.getvalue()


def picture(path: Path, page: int) -> bytes:
    """The same, in a program of its own."""
    from extras import missing                                 # noqa: PLC0415
    if missing(("pypdfium2", "PIL")):
        raise NoPicture("The packages that read a PDF are not installed on this computer, so its pages cannot be shown.")
    import pdf_guard                                           # noqa: PLC0415
    # Into files and not pipes: nobody reads while it is watched, and a full pipe would stop it.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), str(path), str(page)], stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        try:
            until = time.monotonic() + PATIENCE
            while proc.poll() is None:
                if time.monotonic() > until:
                    raise NoPicture("Drawing that page took too long.")
                if (pdf_guard.held(proc) or 0) > pdf_guard.MEGABYTES * 1_000_000:
                    raise NoPicture("That page asks for more memory than a page may have.")
                time.sleep(0.05)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
        out.seek(0)
        err.seek(0)
        body, said = out.read(), err.read().decode("utf-8", "replace").strip().splitlines()
    if proc.returncode or not body.startswith(b"\xff\xd8"):
        raise NoPicture(said[-1][5:] if said and said[-1].startswith("say: ") else "That page could not be drawn.")
    return body


def main(argv: list[str]) -> int:
    try:
        sys.stdout.buffer.write(draw(Path(argv[1]), int(argv[2])))
        return 0
    except NoPicture as exc:
        print(f"say: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
