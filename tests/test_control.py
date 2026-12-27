import threading

import pytest

from nba_picks.service import control


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(control, "CHECK_SECONDS", 0.01)


def run_watch(path):
    stopped, finished = threading.Event(), threading.Event()
    result = []
    thread = threading.Thread(
        target=lambda: result.append(control.watch(stopped.set, finished, path))
    )
    thread.start()
    return stopped, finished, thread, result


def test_a_change_closes_the_app(tmp_path):
    path = tmp_path / "control.txt"
    path.write_text("stop 1")  # left over from before, so it must not close a fresh start
    stopped, _, thread, result = run_watch(path)
    assert not stopped.wait(0.1)
    path.write_text("run 2")
    thread.join(5)
    assert stopped.is_set()
    assert result == [True]


def test_a_missing_or_empty_file_changes_nothing(tmp_path):
    path = tmp_path / "control.txt"
    stopped, finished, thread, result = run_watch(path)
    path.write_text("")
    assert not stopped.wait(0.1)
    finished.set()
    thread.join(5)
    assert result == [False]
