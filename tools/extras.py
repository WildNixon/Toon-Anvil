"""The Python packages Toon Anvil can use, and what each one is for.

None of them is needed to start. The app and its server are plain Python, so a
missing package turns one feature off and nothing else. This is the one list of
which package does what: run.py --check prints from it, the server uses it to
say why a PDF was refused, and a developer tool that cannot run without a
package uses it to say so instead of printing a traceback.

Stdlib only, for the obvious reason.
"""
from __future__ import annotations

import importlib.util
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LIGHT = "requirements.txt"
FULL = "requirements-reports.txt"

READ_PDF = ("pypdf", "pdfplumber")
WRITE_PDF = ("reportlab",)
REPORTS = ("numpy", "matplotlib")

# How a person starts it here. Windows has `py`; elsewhere `python` may be
# missing altogether, or be Python 2.
RUN = "py run.py" if sys.platform == "win32" else "python3 run.py"


class Missing(ImportError):
    """A feature was asked for whose package is not installed."""


def missing(mods) -> list[str]:
    """Which of these cannot be imported. Looks without importing: matplotlib
    alone takes about a second, and this runs at every start."""
    return [m for m in mods if importlib.util.find_spec(m) is None]


def require(mods, feature: str) -> None:
    """Raise Missing, in words a person can act on, if a package is absent."""
    gone = missing(mods)
    if gone:
        raise Missing(f"{feature} is off on this computer, because "
                      f"{' and '.join(gone)} {'is' if len(gone) == 1 else 'are'} "
                      f"not installed. In the Toon Anvil folder, run  "
                      f"{RUN} --check  to see how to turn it on.")


def how_to() -> list[str]:
    """What a person does to get the packages: a sentence, then lines to type."""
    if sys.platform == "win32" and (ROOT / "1-INSTALL-Toon-Anvil.bat").exists():
        return ['Close Toon Anvil, double-click "1-INSTALL-Toon-Anvil" in its folder, and start it again.']
    return ["Close Toon Anvil, type this in its folder, and start it again:", *install_lines()]


def install_lines(requirements: str = LIGHT) -> list[str]:
    """The commands that install a requirements file for THIS Python.

    Names the running interpreter rather than a bare `pip`, which on many
    machines belongs to a different Python. Some systems (Ubuntu, Debian,
    Homebrew) refuse to install into their own Python; there the answer is a
    private copy in .venv, and the app is then started with that one."""
    windows = sys.platform == "win32"
    here = f'"{sys.executable}"' if " " in sys.executable else sys.executable
    in_venv = sys.prefix != sys.base_prefix
    if (in_venv or windows or
            not (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").exists()):
        # PowerShell will not run a quoted path without the ampersand.
        call = "& " if windows and here.startswith('"') else ""
        return [f"{call}{here} -m pip install -r {requirements}"]
    return [f"{here} -m venv .venv",
            f".venv/bin/python -m pip install -r {requirements}",
            "and from then on start the app with:  .venv/bin/python run.py"]


def stop(exc: ImportError, tool: str) -> None:
    """End a command-line tool that cannot run without a package."""
    print(f"{tool} needs the Python package {exc.name}, which is not installed.\n"
          f"The app itself does not need it. To get it, in the Toon Anvil folder:\n  "
          + "\n  ".join(install_lines(FULL)), file=sys.stderr)
    raise SystemExit(1)
