"""Read a PDF in a process of its own, and stop it when it asks too much.

A PDF of a few kilobytes can ask for hours and gigabytes. So nothing here opens
one in the server's own process: a second Python does, says after each page how
far it is, and is ended when it goes silent, takes too long for the pages it
has done, or holds too much memory.

    run("book", {...})   the answer of a job, or Heavy, Stopped, Unread
    reading()            what is being read now
    stop(key)            end one of them

Some jobs start a program of their own: the text recognition of this computer
(tools/page_words.py). It ends with them, however they end. What it holds in
memory is not counted here: it gets one picture of a page at a time, and
page_words.WIDEST says how big that may be.

Standard library only. Linux can hold a process to an amount of memory. macOS
and Windows are asked how much it has, several times a second.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

# An honest book does several pages a second, and some hundred megabytes in all.
SILENCE = 60.0          # seconds for one page
START, PER_PAGE = 120.0, 3.0
TOTAL = 1200.0
MEGABYTES = 1500
# Reading pictures of words is slower: (silence, start, for each page, in all).
LIMITS = {"words": (180.0, 120.0, 15.0, 3600.0)}
STARTS_OTHERS = ("words", "sheet")

_now: dict[str, dict] = {}
_lengths: dict[str, int] = {}      # how many pages a book has, once a job said it
_lock = threading.Lock()
# Two at a time, so that one bad file does not keep the others waiting.
_seats = threading.BoundedSemaphore(2)
# Reading the pictures of a whole book takes many minutes. One at a time, and it keeps nobody else waiting.
_words_seat = threading.BoundedSemaphore(1)


class Heavy(Exception):
    """It asked for more time or memory than a book may have."""


class Stopped(Exception):
    """A person ended it."""


class Unread(Exception):
    """The reader failed on it. `kind` is the name of what it raised."""

    def __init__(self, kind, text):
        super().__init__(text)
        self.kind = kind


# --------------------------------------------------------------------------
# how much memory another process holds
# --------------------------------------------------------------------------


def _windows_bytes(proc):
    import ctypes                                              # noqa: PLC0415
    from ctypes import wintypes                                # noqa: PLC0415

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    *[(n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                                                     "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]]
    ask = ctypes.WinDLL("kernel32", use_last_error=True).K32GetProcessMemoryInfo
    ask.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    ask.restype = wintypes.BOOL
    got = Counters(cb=ctypes.sizeof(Counters))
    # Asked for, not only in use: what is swapped out counts too.
    return max(got.PagefileUsage, got.WorkingSetSize) if ask(int(proc._handle), ctypes.byref(got), got.cb) else None


def held(proc) -> int | None:
    """Bytes a running process holds, or None where nobody can say."""
    try:
        if sys.platform == "win32":
            return _windows_bytes(proc)
        if sys.platform.startswith("linux"):
            return int(Path(f"/proc/{proc.pid}/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
        said = subprocess.run(["ps", "-o", "rss=", "-p", str(proc.pid)], capture_output=True, text=True, timeout=5)
        return int(said.stdout) * 1024
    except (OSError, ValueError, IndexError, AttributeError, subprocess.SubprocessError):
        return None


# --------------------------------------------------------------------------
# this side: start, watch, end
# --------------------------------------------------------------------------


def reading() -> list[dict]:
    with _lock:
        return [{"hash": key, "name": r["name"], "page": r["page"], "seconds": round(time.monotonic() - r["since"]),
                 "job": r["job"], "pages": _lengths.get(key)}
                for key, r in _now.items()]


def stop(key: str) -> bool:
    with _lock:
        r = _now.get(key)
        if r:
            r["stopped"] = True
    return bool(r)


def run(job: str, ask: dict, key: str, name: str = ""):
    """The answer of a job of _do(). One file is one key."""
    seats = _words_seat if job == "words" else _seats
    mine = {"name": name, "page": 0, "since": time.monotonic(), "stopped": False, "job": "waits", "key": key}
    with _lock:
        _now[key] = mine
    try:
        while not seats.acquire(timeout=0.2):
            if mine["stopped"]:
                raise Stopped()
        mine["job"] = job
        try:
            return _watched(job, ask, mine)
        finally:
            seats.release()
    finally:
        with _lock:
            for k in [k for k, v in _now.items() if v is mine]:
                del _now[k]


def _start(args, apart=False):
    """Another Python like this one. In a private copy on Windows, python.exe
    only starts the real one, and it is the real one that must be watched.
    `apart`: with a group of its own, so that what it starts can be ended with it."""
    exe, env = sys.executable, None
    base = getattr(sys, "_base_executable", exe)
    if sys.platform == "win32" and base and base != exe:
        exe, env = base, {**os.environ, "__PYVENV_LAUNCHER__": exe}
    flags = [f for f, on in (("-S", sys.flags.no_site), ("-E", sys.flags.ignore_environment)) if on]
    return subprocess.Popen([exe, *flags, str(Path(__file__).resolve()), *args], env=env,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            start_new_session=apart and sys.platform != "win32", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _end_all(pid: int) -> None:
    """End a process of _start(apart=True) and every program it started."""
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
        else:
            os.killpg(pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass                               # it is gone already


def _watched(job, ask, mine):
    silence, start, per_page, total = LIMITS.get(job, (SILENCE, START, PER_PAGE, TOTAL))
    apart = job in STARTS_OTHERS
    with tempfile.TemporaryDirectory(prefix="toon-pdf-") as td:
        put = Path(td) / "answer.json"
        (Path(td) / "ask.json").write_text(json.dumps(ask), encoding="utf-8")
        proc = _start([job, td, str(MEGABYTES)], apart)
        began = time.monotonic()
        heard = {"at": began, "saving": False, "looked": 0.0}

        def listen():
            for line in proc.stdout:
                word, _, page = line.decode("ascii", "replace").strip().partition(" ")
                heard["at"] = time.monotonic()
                heard["saving"] = word == "saving"
                if word == "looking":      # which pages there are to read is not found out yet
                    heard["looked"] = heard["at"] - began
                if word == "pages" and page.isdigit():
                    _lengths[mine["key"]] = int(page)
                elif page.isdigit():
                    mine["page"] = int(page)
        ear = threading.Thread(target=listen, daemon=True)
        ear.start()
        every = 0.1 if sys.platform == "win32" or sys.platform.startswith("linux") else 0.4
        try:
            while True:
                try:
                    proc.wait(every)
                    break
                except subprocess.TimeoutExpired:
                    pass
                now = time.monotonic()
                if mine["stopped"] and not heard["saving"]:
                    raise Stopped()
                if now - heard["at"] > silence or now - began > min(total, start + heard["looked"] + per_page * mine["page"]):
                    raise Heavy("time")
                if not heard["saving"] and (held(proc) or 0) > MEGABYTES * 1024 * 1024:
                    raise Heavy("memory")
        finally:
            if apart and proc.poll() != 0:
                _end_all(proc.pid)
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            ear.join(5)
            proc.stdout.close()
        try:
            said = json.loads(put.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if proc.returncode < 0:                # the system ended it, as it does when memory runs out
                raise Heavy("memory") from None
            raise Unread("NoAnswer", f"the reader ended with {proc.returncode}") from None
    if "answer" in said:
        return said["answer"]
    kind, text = said["kind"], said["text"]
    if kind == "MemoryError":
        raise Heavy("memory")
    if said.get("missing"):
        raise ImportError(text)
    raise Unread(kind, text)


# --------------------------------------------------------------------------
# the other side
# --------------------------------------------------------------------------


def _do(job, ask, tick):
    path = Path(ask["path"])
    if job == "sniff":
        import shelf                                           # noqa: PLC0415
        return shelf.sniff_pdf(path, tick=tick)
    if job == "book":
        import split_pdf                                       # noqa: PLC0415
        return split_pdf.split(path, Path(ask["folder"]), ask["digest"], tick=tick, fifth=bool(ask.get("fifth")))
    if job == "sheet":
        import handin                                          # noqa: PLC0415
        return handin.read_pdf(path, tick)
    if job == "words":
        import page_words                                      # noqa: PLC0415
        return page_words.add_words(path, Path(ask["copy"]), garbled=ask.get("garbled") or (), pictures=ask.get("pictures") or None, tick=tick)
    if job == "text":
        from extras import READ_PDF, require                   # noqa: PLC0415
        require(READ_PDF[:1], "Reading PDFs")
        from pypdf import PdfReader                            # noqa: PLC0415
        pages = []
        with path.open("rb") as fh:            # by its path, all of it would be held in memory
            for n, page in enumerate(PdfReader(fh).pages, start=1):
                pages.append(page.extract_text() or "")
                tick(n)
        return "\n\n".join(pages)
    raise ValueError(job)


def _leave_with(parent, apart) -> None:
    """End this process when the server that started it is gone."""
    if sys.platform == "win32":
        import ctypes                                          # noqa: PLC0415
        kernel = ctypes.WinDLL("kernel32")
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        handle = kernel.OpenProcess(0x00100000, False, parent)     # only to wait for it
        if not handle:
            return
        kernel.WaitForSingleObject(handle, 0xFFFFFFFF)
    else:
        while os.getppid() == parent:
            time.sleep(1)
    if apart:
        _end_all(os.getpid())              # and this one with them
    os._exit(3)


def _child(job, folder, megabytes) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    ask = json.loads((Path(folder) / "ask.json").read_text(encoding="utf-8"))
    threading.Thread(target=_leave_with, args=(os.getppid(), job in STARTS_OTHERS), daemon=True).start()
    try:
        import resource                                        # noqa: PLC0415
        # Room for the program itself on top. For one great bite between two looks.
        most = (int(megabytes) + 700) * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (most, most))
    except (ImportError, ValueError, OSError):
        pass
    # What it lays down on the way goes with the folder of the job, also when it is ended in the middle.
    tempfile.tempdir = folder
    out = sys.stdout.buffer
    sys.stdout = sys.stderr                # what a package prints is no news of ours

    def tick(at):
        out.write(f"{at}\n".encode() if isinstance(at, str) else f"page {at}\n".encode())
        out.flush()
    try:
        said = {"answer": _do(job, ask, tick)}
    except BaseException as exc:                               # noqa: BLE001
        said = {"kind": type(exc).__name__, "text": f"{exc}"[:500] or repr(exc)[:500], "missing": isinstance(exc, ImportError)}
    (Path(folder) / "answer.json").write_text(json.dumps(said), encoding="utf-8")
    os._exit(0)


if __name__ == "__main__":
    _child(*sys.argv[1:4])
