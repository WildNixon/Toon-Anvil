"""What 1-INSTALL-Toon-Anvil.bat does once it has found a Python.

Makes a private place for the packages (.venv, in this folder), installs them,
puts the shortcuts on the desktop and in the Start menu, and checks the app.
Nothing is changed outside this folder but the shortcuts, so deleting the
folder and the shortcuts takes it all away again.

    python tools/setup_app.py              everything, then asks to start
    python tools/setup_app.py --quiet      asks nothing and starts nothing
    python tools/setup_app.py --no-shortcuts

Only the shortcuts need Windows. The packages are for PDFs: without a network
the app is installed all the same, and says what is off.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV = ROOT / ".venv"
WINDOWS = sys.platform == "win32"
RUN = "2-RUN-Toon-Anvil.bat"
SHORTCUTS = (("Toon Anvil", RUN, "Play, prepare and build. Only this computer."),
             ("Toon Anvil with players", "3-RUN-with-players-phones.bat",
              "Host a table that phones on your wifi can join."))

# The paths go in as variables and not as text, so that no name of a folder
# can end a quote. Prints the folder an older shortcut started the app from.
LINKS = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$shell = New-Object -ComObject WScript.Shell
foreach ($place in 'Desktop', 'Programs') {
  $folder = [Environment]::GetFolderPath($place)
  if (-not $folder) { continue }
  $link = $shell.CreateShortcut((Join-Path $folder ($env:TOON_NAME + '.lnk')))
  if ($link.WorkingDirectory) { 'WAS ' + $link.WorkingDirectory }
  $link.TargetPath = $env:TOON_TARGET
  $link.WorkingDirectory = $env:TOON_FOLDER
  $link.IconLocation = $env:TOON_ICON + ',0'
  $link.Description = $env:TOON_WORDS
  $link.Save()
  if ($shell.CreateShortcut($link.FullName).TargetPath -ne $env:TOON_TARGET) {
    Remove-Item -LiteralPath $link.FullName
    throw 'a shortcut cannot hold the name of this folder'
  }
  'MADE ' + $link.FullName
}
"""


def say(text: str = "") -> None:
    print(f"  {text}" if text else "", flush=True)


def python_of(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if WINDOWS else "bin/python")


def works(python: Path) -> bool:
    """A copied or moved folder can hold a .venv whose Python is gone."""
    try:
        return subprocess.run([str(python), "-m", "pip", "--version"], capture_output=True, timeout=120).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def make_venv() -> bool:
    if works(python_of(VENV)):
        return True
    done = subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV)], capture_output=True, text=True, errors="replace")
    if done.returncode == 0 and works(python_of(VENV)):
        return True
    say((done.stderr or done.stdout).strip()[-400:])
    return False


def install_packages() -> bool:
    return subprocess.run([str(python_of(VENV)), "-m", "pip", "install", "--disable-pip-version-check",
                           "--quiet", "-r", str(ROOT / "requirements.txt")], cwd=ROOT).returncode == 0


def make_shortcut(name: str, target: str, words: str) -> tuple[list[str], str]:
    """(the shortcuts made, the folder the older one belonged to)."""
    env = {**os.environ, "TOON_NAME": name, "TOON_TARGET": str(ROOT / target), "TOON_FOLDER": str(ROOT),
           "TOON_ICON": str(ROOT / "app" / "icons" / "toon-anvil.ico"), "TOON_WORDS": words}
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", LINKS],
                          env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
    lines = done.stdout.splitlines()
    if done.returncode:
        raise OSError((done.stderr or "PowerShell refused").strip().splitlines()[0])
    was = [x[4:].strip() for x in lines if x.startswith("WAS ")]
    return [x[5:].strip() for x in lines if x.startswith("MADE ")], was[0] if was else ""


def left_behind(was: str, root: Path = ROOT) -> Path | None:
    """The folder of an older copy that has saves, while this one has none."""
    if not was:
        return None
    old = Path(was)
    try:
        if old.resolve() == root.resolve() or not any((old / "data").rglob("*.json")):
            return None
        return None if (root / "data").exists() else old
    except OSError:
        return None


def bring_along(old: Path, root: Path = ROOT) -> None:
    """Copy the saves, books, inbox and keys of an older copy. The older copy
    keeps its own, and nothing that is here already is written over. The saves
    come last and whole: half of them would look like all of them."""
    for name in ("inbox", "library"):
        for file in (old / name).rglob("*"):
            to = root / name / file.relative_to(old / name)
            if file.is_file() and not to.exists():
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, to)
    if (old / "secrets.json").is_file() and not (root / "secrets.json").exists():
        shutil.copy2(old / "secrets.json", root / "secrets.json")
    part = root / "data.part"
    shutil.rmtree(part, ignore_errors=True)
    shutil.copytree(old / "data", part)
    part.rename(root / "data")


def yes(question: str) -> bool:
    try:
        return not input(f"  {question} Press Enter for yes, or type n: ").strip().lower().startswith("n")
    except (EOFError, KeyboardInterrupt):
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description="Install Toon Anvil in this folder")
    ap.add_argument("--quiet", action="store_true", help="ask nothing, start nothing")
    ap.add_argument("--no-shortcuts", action="store_true")
    args = ap.parse_args()
    quiet = args.quiet or bool(os.environ.get("TOON_QUIET"))
    notes: list[str] = []

    say(f"Python {sys.version_info.major}.{sys.version_info.minor} is here.")
    say()
    say("Step 1 of 3. The packages for reading and saving PDFs, about 60 MB.")
    say("This can take a few minutes...")
    if make_venv() and install_packages():
        say("Done.")
    else:
        notes.append("PDFs are off for now: the packages could not be fetched. All the rest works. "
                     "To try again, run the installer once more.")
        say("That did not work. The app does not need them to start, so this goes on.")

    say()
    say("Step 2 of 3. The shortcuts.")
    old = ""
    if not WINDOWS or args.no_shortcuts:
        say("Skipped.")
    else:
        try:
            for name, target, words in SHORTCUTS:
                made, was = make_shortcut(name, target, words)
                old = old or was
                if not made:
                    raise OSError("no Desktop folder was found")
                say(f"\"{name}\" is on your desktop and in the Start menu.")
        except (OSError, subprocess.TimeoutExpired) as exc:
            notes.append(f"The shortcuts could not be made ({exc}). Start the app with \"{RUN[:-4]}\" in this folder.")
            say("That did not work.")

    say()
    say("Step 3 of 3. A look at the app itself.")
    python = python_of(VENV) if works(python_of(VENV)) else Path(sys.executable)
    if subprocess.run([str(python), str(ROOT / "run.py"), "--check"], cwd=ROOT).returncode:
        say()
        say("Something is missing, see FAIL above. Unpack the ZIP again and run the installer from there.")
        return 1

    behind = left_behind(old)
    if behind:
        say()
        say(f"An older Toon Anvil has your heroes and campaigns: {behind}")
        say("Close it first if it is open. It keeps its own copy of everything.")
        try:
            if quiet or not yes("Copy them into this one?"):
                raise OSError("you can still do it yourself")
            bring_along(behind)
            say("Copied.")
        except OSError as exc:
            notes.append(f"Your heroes were not copied ({exc}). They are safe in the older copy. "
                         f"To bring them along, copy this folder into the new one: {behind / 'data'}")
    say("=" * 60)
    say("TOON ANVIL IS INSTALLED")
    say()
    say("To play:            double-click \"Toon Anvil\" on your desktop.")
    say("With phones:        \"Toon Anvil with players\".")
    say(f"Keep this folder:   {ROOT}")
    say("The app and your heroes live in it.")
    for note in notes:
        say()
        say(f"NOTE: {note}")
    say("=" * 60)
    if quiet:
        return 0
    say()
    if yes("Start it now?"):
        if WINDOWS:
            os.startfile(str(ROOT / RUN))                      # a window of its own
        else:
            return subprocess.call([str(python), str(ROOT / "run.py")], cwd=ROOT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
