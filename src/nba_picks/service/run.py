"""Start everything in one process."""

import socket
import threading
import webbrowser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

import uvicorn
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI

from nba_picks.config import Settings
from nba_picks.service import control
from nba_picks.service.api import create_app
from nba_picks.service.explore import Jobs
from nba_picks.service.live import Live
from nba_picks.service.phone import Phone
from nba_picks.service.schedule import PRICES, SCORES, build
from nba_picks.service.trainer import Trainer

HOURS_ON_REQUEST = 1.0  # when somebody presses "Train now"


def _already_running(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _jobs(scheduler: BackgroundScheduler, trainer: Trainer) -> Jobs:
    """What the Model screen shows and starts."""

    def upcoming() -> list[dict[str, str | datetime]]:
        return [
            {"id": job.id, "name": job.name, "at": job.next_run_time}
            for job in scheduler.get_jobs()
            if job.next_run_time and job.id not in (PRICES, SCORES)  # every minute
        ]

    def start(name: str) -> bool:
        if name == "train":
            return trainer.start(HOURS_ON_REQUEST)
        job = scheduler.get_job("stats") if name == "stats" else None
        if job is None:
            return False
        job.modify(next_run_time=datetime.now(job.next_run_time.tzinfo))
        return True

    return Jobs(upcoming, lambda: trainer.running, start)


def serve(settings: Settings, port: int, browser: bool, phone: bool) -> bool:
    """Run until closed. True if it closed because control.txt changed."""
    address = f"http://127.0.0.1:{port}"
    if _already_running(port):
        # A second copy would use up the odds feed's daily allowance twice as fast.
        print(f"NBA Picks is already running at {address}")
        if browser:
            webbrowser.open(address)
        return False
    control.log_to_file(settings.data_dir)
    control.keep_awake()
    live = Live(settings)
    trainer = Trainer(settings.data_dir)
    scheduler = build(settings, live, trainer)
    jobs = _jobs(scheduler, trainer)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        scheduler.start()
        yield
        scheduler.shutdown(wait=False)
        trainer.stop()

    # Without `phone`, only this computer can connect. Opening it to others is phase 6.
    app = create_app(live, lifespan, Phone.load(settings.data_dir, port) if phone else None, jobs)
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="0.0.0.0" if phone else "127.0.0.1",
            port=port,
            log_level="warning",
            log_config=None,  # use the app's own log
            timeout_graceful_shutdown=5,
        )
    )
    finished, changed = threading.Event(), threading.Event()

    def close() -> None:
        changed.set()
        server.should_exit = True

    threading.Thread(target=control.watch, args=(close, finished), daemon=True).start()
    if browser:
        threading.Timer(1.5, webbrowser.open, [address]).start()
    try:
        server.run()
    finally:
        finished.set()
    return changed.is_set()
