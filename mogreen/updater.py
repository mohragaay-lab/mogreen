"""Keep Mo Green up to date, safely.

- Checks GitHub for a newer MoGreen.exe a few times a day.
- Never installs while the market is open (Sun-Thu 09:45-14:45 Cairo), so the robot is
  never interrupted mid-day. Asked during market hours, it waits and installs after 14:45.
- Settings, accounts and the robot's memory live in %LOCALAPPDATA%\\MoGreen, apart from the
  program file, so they survive the update. After restarting, the robot checks the broker
  first (it always does), so nothing is bought twice.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, time as dtime
from pathlib import Path

from .version import VERSION

REPO = "mohragaay-lab/mogreen"
LATEST_API = f"https://api.github.com/repos/{REPO}/releases/latest"
LATEST_PAGE = f"https://github.com/{REPO}/releases/latest"  # redirects to .../tag/vX.Y.Z
CHECK_EVERY = 900  # every 15 minutes (25 Dec: hourly was too slow, an update could wait almost an hour)


def parse(v: str | None) -> tuple[int, ...] | None:
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def newer(latest: str | None, current: str | None = None) -> bool:
    a, b = parse(latest), parse(current or VERSION)
    return bool(a and b and a > b)


def market_busy(now: datetime) -> bool:
    """True from 09:45 to 14:45 Cairo on trading days (Sunday-Thursday)."""
    if now.weekday() in (4, 5):  # Friday, Saturday
        return False
    return dtime(9, 45) <= now.time() <= dtime(14, 45)


def clean_env() -> dict:
    """Environment for starting the new Mo Green.

    The packaged program sets variables that point to its own temporary folder. If the new version
    inherits them, it looks for Python in the old, already deleted folder and fails with
    "Failed to load Python DLL". So drop them and ask the new copy to start fresh.
    """
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith("_PYI_") or k.startswith("_MEI") or k in ("_MEIPASS2", "TCL_LIBRARY", "TK_LIBRARY"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def is_exe() -> bool:
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


class Updater:
    def __init__(self, folder: Path, clock, fetch=None):
        self.dir = Path(folder)
        self.clock = clock
        self.fetch = fetch or self._fetch
        self.latest: dict | None = None
        self.checked_at = 0.0
        self.wanted = False  # user pressed Install during market hours: do it after 14:45
        self.error: str | None = None
        self.installing = False
        self.check_error: str | None = None

    @staticmethod
    def _fetch(url: str, timeout: float = 15) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": f"MoGreen/{VERSION}",
                                                   "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    def check(self, force: bool = False) -> None:
        if not force and time.time() - self.checked_at < CHECK_EVERY:
            return
        self.checked_at = time.time()
        try:
            rel = json.loads(self.fetch(LATEST_API))
            exe = next((a for a in rel.get("assets", []) if a.get("name") == "MoGreen.exe"), None)
            self.latest = {"version": rel.get("tag_name", "").lstrip("v"), "url": exe and exe.get("browser_download_url"),
                           "size": exe and exe.get("size")}
            self.check_error = None
        except Exception as e:  # noqa: BLE001
            # 23 Dec: one PC never saw an update (the API answer failed there). Try the plain releases page.
            try:
                tag = self._latest_from_page()
                self.latest = {"version": tag, "size": None,
                               "url": f"https://github.com/{REPO}/releases/download/v{tag}/MoGreen.exe"}
                self.check_error = None
            except Exception as e2:  # noqa: BLE001  no internet: try again later
                self.check_error = f"{type(e).__name__}: {e} / {type(e2).__name__}: {e2}"[:300]

    def heard(self, version: str | None) -> None:
        """The Mo Green server says this is the newest version (sent back with every 5-minute report).
        Used when this PC's own check missed it, so the update banner still shows."""
        if not parse(version) or not newer(version):
            return
        if self.latest and parse(self.latest.get("version")) and parse(self.latest["version"]) >= parse(version):
            return
        self.latest = {"version": version, "size": None,
                       "url": f"https://github.com/{REPO}/releases/download/v{version}/MoGreen.exe"}

    def _latest_from_page(self) -> str:
        req = urllib.request.Request(LATEST_PAGE, method="HEAD", headers={"User-Agent": f"MoGreen/{VERSION}"})
        with urllib.request.urlopen(req, timeout=15) as r:
            m = re.search(r"/tag/v?(\d+\.\d+\.\d+)", r.geturl())
        if not m:
            raise ValueError("no version in " + r.geturl())
        return m.group(1)

    def view(self) -> dict:
        lat = self.latest or {}
        return {"current": VERSION, "latest": lat.get("version"), "available": newer(lat.get("version")),
                "can_install": is_exe(), "busy": market_busy(self.clock()), "wanted": self.wanted,
                "installing": self.installing, "error": self.error,
                "check_error": self.check_error}

    def request_install(self, quit_app) -> dict:
        v = self.view()
        if not v["available"]:
            return {"ok": False, "error": "You already have the latest version."}
        if not v["can_install"]:
            return {"ok": False, "error": "Download the new version from the Mo Green website."}
        if v["busy"]:
            self.wanted = True
            return {"ok": True, "later": True}
        return self.install(quit_app)

    def due(self) -> bool:
        """Called by the scheduler: install a wanted update once the market has closed."""
        return self.wanted and not self.installing and not market_busy(self.clock()) and self.view()["available"]

    def install(self, quit_app) -> dict:
        lat = self.latest or {}
        if not lat.get("url"):
            return {"ok": False, "error": "Couldn't find the new version. Try again later."}
        self.installing, self.error = True, None
        try:
            upd = self.dir / "update"
            upd.mkdir(exist_ok=True)
            new = upd / "MoGreen-new.exe"
            data = self.fetch(lat["url"], timeout=600)
            if data[:2] != b"MZ" or len(data) < 5_000_000 or (lat.get("size") and len(data) != lat["size"]):
                raise ValueError("download incomplete")
            new.write_bytes(data)
            old = Path(sys.executable)
            script = Path(tempfile.gettempdir()) / "mogreen_update.cmd"
            # Wait until Mo Green has closed (the old file is free), swap it, start the new one.
            # If the swap never succeeds, the old version simply starts again.
            script.write_text(
                "@echo off\r\nset n=0\r\n:try\r\n"
                f'move /y "{new}" "{old}" >nul 2>&1 && goto start\r\n'
                "set /a n+=1\r\nif %n% geq 90 goto start\r\n"
                "timeout /t 1 /nobreak >nul\r\ngoto try\r\n"
                f':start\r\nstart "" "{old}"\r\n', encoding="utf-8")
            flags = 0x08000000 | 0x00000008  # no window, detached
            subprocess.Popen(["cmd", "/c", str(script)], creationflags=flags, close_fds=True, env=clean_env())
            quit_app()
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            self.installing = False
            self.error = "The download didn't finish. Check your internet and try again."
            return {"ok": False, "error": self.error, "detail": str(e)}
