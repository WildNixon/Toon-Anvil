"""Words for a PDF whose pages are only pictures.

A scanned book holds no letters, so no reader finds anything in it. This reads
the pictures with what the computer has already, and writes a COPY of the PDF
with the words lying unseen over each page. The copy looks the same, and is read
like any other book. The file that was brought is never changed.

    python tools/page_words.py                     what this computer can use
    python tools/page_words.py scan.pdf copy.pdf   make the copy

It uses the first of these that is there, and nothing leaves the computer:

    tesseract   free, for every system, if somebody installed it
    windows     the text recognition that is in Windows 10 and 11
    macos       the text recognition that is in macOS 10.15 and later

Pages that have letters of their own stay as they are. Rendering the pages is
pypdfium2, which pdfplumber brings, and the words are laid with reportlab.
"""
from __future__ import annotations

import functools
import io
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

NEEDS = ("pypdf", "pdfplumber", "reportlab")
SHARP = 300                 # dots for an inch: what the readers are made for
WIDEST = 3400               # dots of the longer side, so that a poster does not fill the memory
AT_ONCE = 4                 # pages drawn before they are read
FEW = 25                    # letters: a page with fewer, over a picture, has no words of its own
PATIENCE = 90               # seconds for one page
NAMES = {"tesseract": "Tesseract", "windows": "the text recognition of Windows", "macos": "the text recognition of macOS"}


class NoWords(Exception):
    """In words for the screen."""


# ---- what this computer has --------------------------------------------------

def _tesseract() -> str | None:
    found = shutil.which("tesseract")
    if found:
        return found
    # Its installer for Windows does not put it where programs are looked for.
    for base in (os.environ.get(k) for k in ("ProgramFiles", "LOCALAPPDATA")):
        for path in ([Path(base) / "Tesseract-OCR" / "tesseract.exe", Path(base) / "Programs" / "Tesseract-OCR" / "tesseract.exe"] if base else []):
            if path.is_file():
                return str(path)
    return None


def _powershell() -> str | None:
    # The one that came with Windows: the newer one cannot reach the recognition.
    path = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(path) if path.is_file() else None


_most: dict[str, int] = {}


@functools.lru_cache(maxsize=1)
def engine() -> str | None:
    """Which of them can read here, or None. Asked once: it takes a second on Windows."""
    if _tesseract():
        return "tesseract"
    try:
        if sys.platform == "win32" and _powershell():
            said = _run([_powershell(), *_PS, _WINDOWS], "", 40).split()
            if said[:1] == ["ready"]:
                _most["windows"] = int(said[1])                # dots of a side, of the pictures it takes
                return "windows"
            return None
        if sys.platform == "darwin" and shutil.which("osascript"):
            return "macos" if _run(["osascript", "-l", "JavaScript", "-e", _MAC], "", 40).strip() == "ready" else None
    except (NoWords, ValueError, IndexError):
        pass
    return None


def _run(args: list, given: str, wait: float, pictures: str = "") -> str:
    try:
        done = subprocess.run(args, input=given.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=wait,
                              env={**os.environ, "OMP_THREAD_LIMIT": "1", "TOON_PICTURES": pictures}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    except subprocess.TimeoutExpired:
        raise NoWords("Reading a page took too long.") from None
    except OSError as exc:
        raise NoWords(f"The text recognition could not be started ({type(exc).__name__}).") from None
    if done.returncode:
        raise NoWords("The text recognition of this computer stopped with an error.")
    return done.stdout.decode("utf-8", "replace")


# ---- reading pictures: each gives [[(text, x, y, wide, tall)]], the words of each line, in dots ----

def _by_tesseract(picture: Path, wait: float) -> list:
    said = _run([_tesseract(), str(picture), "stdout", "--dpi", str(SHARP), "tsv"], "", wait)
    lines: dict = {}
    for row in said.splitlines()[1:]:
        cell = row.split("\t")
        if len(cell) >= 12 and cell[0] == "5" and cell[11].strip() and float(cell[10]) >= 20:
            lines.setdefault(tuple(cell[1:5]), []).append((cell[11].strip(), *map(float, cell[6:10])))
    return list(lines.values())


_PS = ("-NoProfile", "-NonInteractive", "-Command")
_WINDOWS = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$asTask = ([WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-For($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(); $t.Result }
$english = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Where-Object { $_.LanguageTag -like 'en*' } | Select-Object -First 1
$engine = if ($english) { [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($english) } else { [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $engine) { exit 3 }
$files = @("$env:TOON_PICTURES" -split '\|' | Where-Object { $_ })
if (-not $files.Count) { "ready $([Windows.Media.Ocr.OcrEngine]::MaxImageDimension)"; exit 0 }
foreach ($f in $files) {
  $file = Wait-For ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f)) ([Windows.Storage.StorageFile])
  $stream = Wait-For ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  $decoder = Wait-For ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $bitmap = Wait-For ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $read = Wait-For ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
  'page'
  $n = 0
  foreach ($l in $read.Lines) {
    $n += 1
    foreach ($w in $l.Words) {
      $r = $w.BoundingRect
      [string]::Format([Globalization.CultureInfo]::InvariantCulture, "{0}`t{1}`t{2}`t{3}`t{4}`t{5}", $n, $r.X, $r.Y, $r.Width, $r.Height, $w.Text)
    }
  }
  $stream.Dispose()
}
"""

_MAC = r"""
ObjC.import('Vision'); ObjC.import('AppKit'); ObjC.import('Foundation');
function run() {
  const given = $.NSString.alloc.initWithDataEncoding($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile, $.NSUTF8StringEncoding).js;
  const files = given.split('\n').map((f) => f.trim()).filter(Boolean);
  if (!files.length) return $.VNRecognizeTextRequest.alloc.init ? 'ready' : '';
  return files.map((f) => {
    const url = $.NSURL.fileURLWithPath(f);
    const rep = $.NSBitmapImageRep.imageRepWithContentsOfURL(url);
    const [W, H] = [Number(rep.pixelsWide), Number(rep.pixelsHigh)];
    const ask = $.VNRecognizeTextRequest.alloc.init;
    ask.recognitionLevel = 0; ask.usesLanguageCorrection = true;
    $.VNImageRequestHandler.alloc.initWithURLOptions(url, $()).performRequestsError($([ask]), null);
    const out = [];
    const seen = ask.results;
    for (let i = 0; i < Number(seen.count); i += 1) {
      const one = seen.objectAtIndex(i), box = one.boundingBox;
      out.push([[one.topCandidates(1).objectAtIndex(0).string.js, box.origin.x * W, (1 - box.origin.y - box.size.height) * H, box.size.width * W, box.size.height * H]]);
    }
    return JSON.stringify(out);
  }).join('\n');
}
"""


def _by_windows(pictures: list, wait: float) -> list:
    # The paths go in the environment, which holds every letter of a user's name. "|" is in no path there.
    pages: list = []
    for row in _run([_powershell(), *_PS, _WINDOWS], "", wait * len(pictures), "|".join(map(str, pictures))).splitlines():
        if row == "page":
            pages.append({})
        elif row.count("\t") >= 5 and pages:
            line, x, y, w, h, text = row.split("\t", 5)
            pages[-1].setdefault(line, []).append((text, float(x), float(y), float(w), float(h)))
    if len(pages) != len(pictures):
        raise NoWords("The text recognition of this computer did not answer for every page.")
    return [list(page.values()) for page in pages]


def _by_system(args: list, pictures: list, wait: float) -> list:
    said = [json.loads(row) for row in _run(args, "\n".join(map(str, pictures)), wait * len(pictures)).splitlines() if row.strip()]
    if len(said) != len(pictures):
        raise NoWords("The text recognition of this computer did not answer for every page.")
    return [[[(str(t), float(x), float(y), float(w), float(h)) for t, x, y, w, h in line] for line in page if line] for page in said]


def read_pictures(pictures: list, how: str, tick=lambda _n: None, wait: float = PATIENCE) -> list:
    if how == "tesseract":
        out = []
        with ThreadPoolExecutor(max(1, min(AT_ONCE, (os.cpu_count() or 2) - 1))) as pool:
            for lines in pool.map(functools.partial(_by_tesseract, wait=wait), pictures):
                out.append(lines)
                tick("read")
        return out
    if how == "windows":
        return _by_windows(pictures, wait)
    return _by_system(["osascript", "-l", "JavaScript", "-e", _MAC], pictures, wait)


def _inside(page) -> None:
    """A page is shown no wider than its paper, whatever its other box says."""
    from pypdf.generic import RectangleObject                  # noqa: PLC0415
    paper, shown = page.mediabox, page.cropbox
    box = (max(paper.left, shown.left), max(paper.bottom, shown.bottom), min(paper.right, shown.right), min(paper.top, shown.top))
    if box[0] < box[2] and box[1] < box[3]:
        page.cropbox = RectangleObject([float(x) for x in box])


# ---- the copy ----------------------------------------------------------------

def _measure(line: list) -> tuple:
    """(size of type, where the letters stand) of a line, in dots. The box of a
    word is as high as its letters: "sea" is lower than "Kiln" in the same type.
    So each is measured by the letters in it, and by how wide it is."""
    from reportlab.pdfbase.pdfmetrics import stringWidth       # noqa: PLC0415
    sizes, feet = [], []
    for text, _x, y, wide, tall in line:
        plain = stringWidth(_plain(text), "Times-Roman", 1)
        if not plain or not wide or not tall:
            continue
        up = 0.68 if re.search(r"[A-Zbdfhkl\d(]", text) else 0.6 if re.search(r"[ti]", text) else 0.46
        down = 0.21 if re.search(r"[gjpqy(,;]", text) else 0.0
        size = math.sqrt(tall / (up + down) * wide / plain)
        sizes += [size] * len(text)                            # a long word says more than a short one
        feet += [y + tall - down * size] * len(text)
    return (statistics.median(sizes), statistics.median(feet)) if sizes else (0, 0)


def _apart(line: list) -> list:
    """A line in pieces, where a wide gap is in it. A reader of pictures takes two
    columns for one line when little stands in one of them, and a title would
    then get the size of the text beside it."""
    line = sorted(line, key=lambda w: w[1])
    tall = statistics.median(w[4] for w in line)
    out = [line[:1]]
    for before, word in zip(line, line[1:]):
        if word[1] - before[1] - before[3] > 2.2 * tall:
            out.append([])
        out[-1].append(word)
    return out


def _steps(measured: dict) -> dict:
    """One size for the text of the whole book, and a few for its titles: what is
    measured differs a little from line to line, and a reader takes that for titles."""
    every = [size for lines in measured.values() for line, size, _ in lines for _ in range(sum(len(w[0]) for w in line)) if size]
    if not every:
        return measured
    body = statistics.median(every)

    def step(size):
        far = size / body
        return body if 0.86 < far < 1.15 else body * 1.12 ** round(math.log(far) / math.log(1.12))
    return {n: [(line, step(size), foot) for line, size, foot in lines if size] for n, lines in measured.items()}


def _plain(text: str) -> str:
    return re.sub(r"[^\x20-\x7e\xa0-\xff\u2013\u2014\u2018\u2019\u201c\u201d\u2022\u2026]", "", text)


def _overlay(lines: list, wide: float, high: float, picture=None) -> bytes:
    """One page with the words, unseen, where they are printed. All in points."""
    from reportlab.pdfbase.pdfmetrics import stringWidth       # noqa: PLC0415
    from reportlab.pdfgen import canvas                        # noqa: PLC0415
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=(wide, high))
    if picture:
        from reportlab.lib.utils import ImageReader            # noqa: PLC0415
        page.drawImage(ImageReader(str(picture)), 0, 0, wide, high)
    for line, size, foot in lines:
        size = max(3.0, size)
        words = page.beginText()
        words.setTextRenderMode(3)
        words.setFont("Helvetica", size)
        for i, (text, x, _y, w, _h) in enumerate(line):
            text = _plain(text)
            # The space belongs to the word before it, and ends where the next word begins.
            after = line[i + 1][1] - x if i + 1 < len(line) else 0
            if w < after < w + 1.5 * size:
                text, w = text + " ", after
            plain = stringWidth(text, "Helvetica", size)
            if not plain or not w:
                continue
            words.setHorizScale(max(20, min(300, 100 * w / plain)))
            words.setTextOrigin(x, high - foot)
            words.textOut(text)
        page.drawText(words)
    page.showPage()
    page.save()
    return out.getvalue()


def add_words(path: Path, copy: Path, *, how: str | None = None, garbled=(), pictures=None, most: int | None = None, wait: float = PATIENCE, at_once: int = AT_ONCE, tick=lambda _n: None) -> dict:
    """Write the copy: {pages, read, words, how}. `garbled`: pages, from 1, whose
    letters do not say what they are. They become pictures with words. `pictures`:
    the pages that are only pictures, where somebody knows; else those with next to
    no letters. `most`: read no more pages than that. `wait`: seconds for one page."""
    from extras import require                                 # noqa: PLC0415
    require(NEEDS, "Reading the pictures of a PDF")
    import pypdfium2                                           # noqa: PLC0415
    from pypdf import PdfReader, PdfWriter, Transformation     # noqa: PLC0415
    how = how or engine()
    if not how:
        raise NoWords("This computer has no text recognition that the app can use.")
    with path.open("rb") as fh, tempfile.TemporaryDirectory(prefix="toon-words-") as td:
        reader = PdfReader(fh)
        if reader.is_encrypted and not reader.decrypt(""):
            raise NoWords("This PDF is locked with a password. Save it without one, and bring that.")
        drawn = pypdfium2.PdfDocument(str(path))
        count, bad = len(reader.pages), set(garbled)
        tick(f"pages {count}")

        def bare(n):
            tick("looking")
            try:
                return n + 1 in bad or len(re.sub(r"\s", "", reader.pages[n].extract_text() or "")) < FEW
            except Exception:                                  # noqa: BLE001
                return True

        def draw(n, scale):
            shot = Path(td) / f"{n}.png"
            drawn[n].render(scale=scale).to_pil().convert("L").save(shot)
            return shot
        known = {n for n in {*(pictures or ()), *bad} if 0 < n <= count}
        todo = (sorted(n - 1 for n in known) if known else [n for n in range(count) if bare(n)])[:most]
        measured = {}
        for first in range(0, len(todo), at_once):
            widest = min(WIDEST, _most.get(how, WIDEST))
            shots = [(n, min(SHARP / 72, widest / max(drawn[n].get_size()))) for n in todo[first:first + at_once]]
            files = [draw(n, scale) for n, scale in shots]
            for (n, scale), lines in zip(shots, read_pictures(files, how, tick, wait)):
                points = [[(t, x / scale, y / scale, w / scale, h / scale) for t, x, y, w, h in piece] for line in lines if line for piece in _apart(line)]
                measured[n] = [(line, *_measure(line)) for line in points]
            for file in files:
                file.unlink()
            tick(shots[-1][0] + 1)
        writer = PdfWriter()
        measured, words = _steps(measured), 0
        for n, page in enumerate(reader.pages):
            tick("writing")
            lines = measured.get(n)
            if not lines:
                writer.add_page(page)
                continue
            words += sum(len(line) for line, *_ in lines)
            wide, high = drawn[n].get_size()
            if n + 1 in bad:
                shot = draw(n, min(2.0, WIDEST / max(wide, high)))
                writer.add_page(PdfReader(io.BytesIO(_overlay(lines, wide, high, shot))).pages[0])
                shot.unlink()
                continue
            page = writer.add_page(page)
            _inside(page)
            if page.rotation:
                page.transfer_rotation_to_content()
            over = PdfReader(io.BytesIO(_overlay(lines, wide, high))).pages[0]
            page.merge_transformed_page(over, Transformation().translate(float(page.cropbox.left), float(page.cropbox.bottom)))
        drawn.close()
        # The reader knows by this name that a program read the letters.
        writer.add_metadata({"/Producer": "Toon Anvil, words by OCR"})
        with copy.open("wb") as out:
            writer.write(out)
    return {"pages": count, "read": len(todo), "words": words, "how": how}


def main(argv: list) -> int:
    how = engine()
    if len(argv) != 2:
        print(f"This computer can use {NAMES[how]}." if how else "This computer has no text recognition that the app can use.")
        return 0 if how else 1
    try:
        made = add_words(Path(argv[0]), Path(argv[1]), tick=lambda n: print(f"\r{n}", end="", flush=True) if isinstance(n, int) else None)
    except (NoWords, ImportError) as why:
        print(why)
        return 1
    print(f"\r{made['words']} words on {made['read']} of {made['pages']} pages, by {NAMES[made['how']]}: {argv[1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
