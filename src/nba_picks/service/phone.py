"""Lets the owner's phone open the app over home Wi-Fi, and nobody else on that Wi-Fi.

The first visit uses a private link, shown as a code to scan. It leaves a cookie, so later
visits need only the address. This computer itself never needs the link.
"""

import secrets
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from ipaddress import ip_address
from pathlib import Path

import segno
from fastapi import Request, Response
from fastapi.responses import PlainTextResponse, RedirectResponse

COOKIE = "nba-picks-phone"
YEAR = 365 * 24 * 3600


def _wifi_address() -> str | None:
    """This computer's address on the home network. Nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
        except OSError:
            return None
        address = str(probe.getsockname()[0])
    return None if ip_address(address).is_loopback else address


def _is_this_computer(request: Request) -> bool:
    try:
        return request.client is not None and ip_address(request.client.host).is_loopback
    except ValueError:
        return False


@dataclass(frozen=True)
class Phone:
    key: str
    port: int

    @classmethod
    def load(cls, data_dir: Path, port: int) -> "Phone":
        """The link's key is made once, so a phone stays connected after a restart."""
        path = data_dir / "phone-key.txt"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(secrets.token_urlsafe(24), encoding="utf-8")
        return cls(path.read_text(encoding="utf-8").strip(), port)

    def invite(self) -> dict[str, str] | None:
        """The private link and its code to scan, or nothing without a network."""
        address = _wifi_address()
        if address is None:
            return None
        link = f"http://{address}:{self.port}/?key={self.key}"
        code = segno.make(link, error="m").svg_data_uri(scale=6, border=4, light="white")
        return {"link": link, "code": code}

    async def guard(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if _is_this_computer(request):
            return await call_next(request)
        if self._matches(request.query_params.get("key")):
            welcome = RedirectResponse("/")
            welcome.set_cookie(COOKIE, self.key, max_age=YEAR, httponly=True, samesite="lax")
            return welcome
        if not self._matches(request.cookies.get(COOKIE)):
            return PlainTextResponse(
                "Open Settings in NBA Picks on the computer and scan the code there.", 403
            )
        if request.url.path == "/api/phone":
            return PlainTextResponse("Only the computer can show the code.", 403)
        return await call_next(request)

    def _matches(self, given: str | None) -> bool:
        return given is not None and secrets.compare_digest(given.encode(), self.key.encode())
