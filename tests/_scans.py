"""Scans for the tests: an invented book, printed to pictures, and a stand-in for
the text recognition that knows what is on them.

The stand-in is a real program on the PATH, called tesseract. So the whole way
is walked as it is with the real one: a process, started by a process, that has
to end when it is told to.
"""
from __future__ import annotations

import io
import json
import os
import stat
import sys
from pathlib import Path

import pypdfium2
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Frame, Paragraph

NAME = "Path of the Kiln"
PARTS = [("Level 3: Ember Skin", "While your Rage is active, you have Resistance to Fire damage, and a creature that hits you with a melee attack takes Fire damage equal to your Proficiency Bonus."),
         ("Level 6: Bellows Breath", "As a Bonus Action, you can exhale a 15-foot Cone of heat. Each creature in it makes a Dexterity saving throw, taking 2d8 Fire damage on a failed save or half as much damage on a successful one."),
         ("Level 10: Tempered", "You have Advantage on saving throws you make to avoid or end the Frightened condition. When you succeed on such a save, you gain Temporary Hit Points equal to your Barbarian level."),
         ("Level 14: White Heat", "When you enter your Rage, each creature of your choice within 10 feet of you takes 3d10 Fire damage. The ground there burns until the start of your next turn.")]


def _typed() -> bytes:
    """Two columns, as a book has them."""
    look = {n: ParagraphStyle(n, fontName=f, fontSize=s, leading=s * 1.25) for n, f, s in (("text", "Times-Roman", 10), ("title", "Times-Bold", 20), ("part", "Times-Bold", 13))}
    left = [Paragraph(NAME, look["title"]), Paragraph("A Barbarian Subclass", look["text"]), Paragraph("Those who walk this path carry a fire that does not go out. They were smiths once.", look["text"])]
    for title, words in PARTS:
        left += [Paragraph(title, look["part"]), Paragraph(words, look["text"])]
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=(612, 792), invariant=1)
    Frame(50, 460, 250, 280).addFromList(left, page)
    Frame(315, 460, 250, 280).addFromList(left, page)
    page.save()
    return out.getvalue()


def long(pages: int) -> bytes:
    """Pages of real text, no two alike."""
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=(612, 792), invariant=1)
    for n in range(pages):
        for row in range(30):
            page.drawString(60, 720 - row * 20, f"On day {n * 30 + row} the caravan passed mile {n * 97 + row * 13} and met trader number {n * 7 + row * 31}.")
        page.showPage()
    page.save()
    return out.getvalue()


def scan(pages: int = 1, typed: bytes | None = None, before: bytes | None = None, stamp: str = "") -> bytes:
    """The page as a picture, `pages` times. `stamp`: a line of real text at the foot of each. `before`: a PDF of real text that comes first."""
    from pypdf import PdfReader, PdfWriter                     # noqa: PLC0415
    look = pypdfium2.PdfDocument(typed or _typed())[0]
    shot = look.render(scale=200 / 72).to_pil().convert("L")
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=look.get_size(), invariant=1)
    for _ in range(pages):
        page.drawImage(ImageReader(shot), 0, 0, *look.get_size())
        page.drawString(60, 20, stamp)
        page.showPage()
    page.save()
    if not before:
        return out.getvalue()
    both, end = PdfWriter(), io.BytesIO()
    for part in (io.BytesIO(before), out):
        for one in PdfReader(part).pages:
            both.add_page(one)
    both.write(end)
    return end.getvalue()


def _table(typed: bytes) -> str:
    """What tesseract says of that page: the words of each line with the box of their ink, at 300 dots an inch."""
    page = pypdfium2.PdfDocument(typed)[0]
    text, high = page.get_textpage(), page.get_size()[1]
    rows, line, word = ["level\tpage\tblock\tpar\tline\tword\tleft\ttop\twidth\theight\tconf\ttext"], 1, []

    def put():
        if word:
            x0, y0, x1, y1 = min(b[0] for _, b in word), min(b[1] for _, b in word), max(b[2] for _, b in word), max(b[3] for _, b in word)
            k = 300 / 72
            rows.append("\t".join(map(str, ["5", 1, 1, 1, line, len(rows), round(x0 * k), round((high - y1) * k), round((x1 - x0) * k), round((y1 - y0) * k), 95, "".join(c for c, _ in word)])))
            word.clear()
    for i in range(text.count_chars()):
        c = text.get_text_range(i, 1)
        if c in "\r\n":
            put()
            line += c == "\n"
        elif c == " ":
            put()
        else:
            word.append((c, text.get_charbox(i)))
    put()
    return "\n".join(rows)


def stand_in(folder: Path, typed: bytes | None = None, seconds: float = 0, says: str | None = None) -> dict:
    """Put it into `folder`. The answer is what the environment must have. `seconds`: how long a page takes."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "says.tsv").write_text(_table(typed or _typed()) if says is None else says, encoding="utf-8")
    program = folder / "tesseract"
    program.write_text(f"#!{sys.executable}\nimport os, sys, time\nopen({json.dumps(str(folder / 'began'))}, 'a').write(f'{{os.getpid()}}\\n')\n"
                       f"time.sleep({seconds})\nsys.stdout.write(open({json.dumps(str(folder / 'says.tsv'))}, encoding='utf-8').read())\n", encoding="utf-8")
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}


def began(folder: Path) -> list[int]:
    try:
        return [int(n) for n in (folder / "began").read_text().split()]
    except FileNotFoundError:
        return []


def alive(pid: int) -> bool:
    try:
        # One that has ended and is waited for by nobody is still in the list on Linux.
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z" if Path("/proc").exists() else os.kill(pid, 0) is None
    except (OSError, IndexError):
        return False
