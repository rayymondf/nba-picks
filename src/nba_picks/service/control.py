"""Lets the app be stopped and restarted by changing one file, `control.txt`.

`Start NBA Picks.bat` reads the file too. When its text changes, the app closes itself.
The .bat file then starts it again, or waits if the text begins with "stop". This is how
an update is put in place when nobody is at the computer. "run 5, train 2026-12-27 until 11"
also searches for better settings that day, until 11 AM.
"""

import logging
import sys
import threading
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path

from nba_picks import VERSION

CONTROL = Path("control.txt")
CHECK_SECONDS = 3.0
CHANGED = 3  # the exit code that tells the .bat file to look at control.txt again

log = logging.getLogger(__name__)


def read(path: Path = CONTROL) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""  # missing, or being written right now


def watch(stop: Callable[[], None], finished: threading.Event, path: Path = CONTROL) -> bool:
    """Call `stop` once the text changes. True if that happened before `finished`."""
    started_with = read(path)
    log.info("started version %s, control: %s", VERSION, started_with or "none")
    while not finished.wait(CHECK_SECONDS):
        now = read(path)
        if now and now != started_with:
            log.info("closing, control: %s", now)
            stop()
            return True
    return False


def log_to_file(folder: Path) -> None:
    """Keep the messages, so that a problem overnight can be looked into later."""
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        folder / "app.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger().addHandler(handler)
    # Two jobs start every minute, which would fill the log.
    logging.getLogger("apscheduler.executors").setLevel(logging.WARNING)


def keep_awake() -> None:
    """Ask Windows not to sleep while the app is open. Closing the app ends the request."""
    if sys.platform == "win32":
        import ctypes

        continuous, system_required = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(continuous | system_required)
