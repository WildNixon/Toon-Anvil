"""The world engine: a made-up world worked year by year, by rule and by seeded chance.

Peoples, harvests, sickness, trade, towns, houses, marriages, wars and battles, each on one yearly turn. Whole numbers
only, no clock and no model, so the same seed gives the same history on any machine. What it makes is a list of
events, each a sentence with its year and its causes; the DM keeps what suits the campaign.

Standard library only. Its numbers are in config/, each marked PROVISIONAL: they are a first guess, not a measure.
tools/world_history.py is how the app asks it for a history."""
from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Asked(argparse.ArgumentParser):
    """A command whose mistakes are raised for it to say in one line. Python 3.9 to 3.11 end the program at an unknown
    word even with exit_on_error=False."""

    def error(self, message):
        raise argparse.ArgumentError(None, message)


def atomic_write(path, text: str) -> None:
    """Write to a new file beside the target, then put it in the target's place: a write that is cut off leaves the
    old file as it was."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
