"""Saving files so that the computer may be switched off at any moment."""

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def replacing(path: Path) -> Iterator[Path]:
    """Gives a draft to write. It takes the place of `path` in one step, once it is complete.

    Whoever reads the file, now or after a power cut, finds the old one or the new one.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(path.name + ".draft")
    yield draft
    with draft.open("rb+") as written:
        os.fsync(written.fileno())
    for wait in (0.1, 0.5, 2.0):
        try:
            draft.replace(path)
            return
        except PermissionError:  # Windows, while another part of the app is reading it
            time.sleep(wait)
    draft.replace(path)
