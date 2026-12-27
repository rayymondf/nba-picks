"""Start everything in one process."""

import threading
import webbrowser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from nba_picks.config import Settings
from nba_picks.schedule import build
from nba_picks.service.api import create_app
from nba_picks.service.live import Live


def serve(settings: Settings, port: int, browser: bool) -> None:
    live = Live(settings)
    scheduler = build(settings, live)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        scheduler.start()
        yield
        scheduler.shutdown(wait=False)

    if browser:
        threading.Timer(1.5, webbrowser.open, [f"http://127.0.0.1:{port}"]).start()
    # Only this computer can connect. Opening it to others is phase 6.
    uvicorn.run(create_app(live, lifespan), host="127.0.0.1", port=port, log_level="warning")
