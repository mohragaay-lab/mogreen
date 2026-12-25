"""Talk to Mo Green's small cloud service: accounts, the AI builder and the robot's status
(state, money limit, invested value and trades). The API key is never sent here."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


def _log(text: str) -> None:
    """Keep a note of cloud problems in the app folder, to help fix them."""
    try:
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
        d = base / "MoGreen"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "cloud_errors.log", "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass


class Cloud:
    def __init__(self, base_url: str, timeout: float = 60):
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def _post(self, path: str, body: dict, token: str | None = None, timeout: float | None = None,
              quiet: bool = False) -> dict:
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": "MoGreen/1.0"})
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            raw = e.read().decode(errors="replace")
            try:
                out = json.loads(raw)
                out.setdefault("ok", False)
                return out
            except Exception:  # noqa: BLE001  not our JSON: the service itself had a problem
                _log(f"{path} HTTP {e.code}: {raw[:300]}")
                return {"ok": False, "kind": "server", "error": f"The online service had a problem (code {e.code}). Try again later."}
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if not quiet:
                _log(f"{path} network: {e}")
            return {"ok": False, "kind": "network", "error": "No internet connection. Try again in a minute."}

    def signup(self, name, mobile, email, password):
        r = self._post("/api/signup", {"name": name, "mobile": mobile, "email": email, "password": password})
        if not r.get("ok") and r.get("kind") in ("server", "network"):
            # Don't block anyone: keep the account on this PC and carry on.
            return {"ok": True, "token": None, "offline": True}
        return r

    def login(self, email, password):
        return self._post("/api/login", {"email": email, "password": password})

    def build(self, token, messages):
        return self._post("/api/build", {"messages": messages}, token)

    def status(self, token, body):
        """Tell the admin dashboard how the robot is doing: state, money and trades (never the API key)."""
        return self._post("/api/status", body, token, timeout=15, quiet=True)

    def sub(self, token):
        """The user's subscription: free trial, paid plan, end date, prices and how to pay."""
        return self._post("/api/sub", {}, token, timeout=15, quiet=True)

    def crash(self, token, body):
        """Send a crash, freeze or fatal-error report (secrets already removed) to the admin."""
        return self._post("/api/crash", body, token, timeout=15, quiet=True)

    def telegram(self, token, what):
        """Telegram alerts: link (returns the t.me link), info, test or unlink."""
        return self._post(f"/api/telegram/{what}", {}, token, timeout=20)
