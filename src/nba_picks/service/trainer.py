"""Runs the nightly training as its own quiet process, beside the app."""

import logging
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

log = logging.getLogger(__name__)


class Trainer:
    """At most one training at a time. It ends with the app, whatever it was doing."""

    def __init__(self, data_dir: Path) -> None:
        self._log = data_dir / "training" / "training.log"
        self._process: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self, hours: float) -> bool:
        with self._lock:
            if self.running:
                return False
            self._log.parent.mkdir(parents=True, exist_ok=True)
            command = [sys.executable, "-m", "nba_picks.cli", "train", "--hours", f"{hours:.2f}"]
            with self._log.open("wb") as output:
                if sys.platform == "win32":
                    # Anything else on the computer goes first.
                    self._process = subprocess.Popen(
                        command, stdout=output, stderr=output, stdin=subprocess.DEVNULL,
                        creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS,
                    )  # fmt: skip
                else:
                    self._process = subprocess.Popen(
                        command, stdout=output, stderr=output, stdin=subprocess.DEVNULL,
                        start_new_session=True,
                    )  # fmt: skip
        log.info("training started, for up to %.1f hours", hours)
        return True

    def stop(self) -> None:
        """End the training and the helpers it started. Nothing is lost but unfinished tests."""
        with self._lock:
            process = self._process
            if process is None or process.poll() is not None:
                return
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                    capture_output=True, check=False,
                )  # fmt: skip
            else:
                os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
        log.info("training stopped")
